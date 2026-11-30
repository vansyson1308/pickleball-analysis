"""The reel, "Xem cả trận đã phân tích" (SPEC v2.22): the rallies' overlay clips in rally order joined into one film
without re-encoding the video (+faststart), DIR/xem_ca_tran.mp4, and its chapters, DIR/xem_ca_tran.json: each rally's
start in the film, the sum of the clips before it from their own durations (ffprobe), which the join is told to use.

Each clip is read from its time 0 (`inpoint 0`): a clip's audio, copied from the source, starts with up to a second of
packets before 0 that its player skips, and the join would otherwise shift that clip's video by as much. Those packets
cannot be copied into the middle of a film (their times run back), so the audio alone is re-encoded (AAC).
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from ..io.writers import write_json
from .clips import ClipsError, ffmpeg_path

REEL, CHAPTERS = "xem_ca_tran.mp4", "xem_ca_tran.json"


def seconds_of(ffprobe: str, path: Path) -> float:
    """A clip's own duration (the container's), in s."""
    cmd = [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]
    got = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    try:
        return float(got.stdout.strip())
    except ValueError:
        raise ClipsError(f"ffprobe could not read the duration of {path}: {got.stderr.strip()[-300:]}") from None


def index_digest(out: Path) -> str:
    """The clips' index as written and its overlay clips' sizes and times (`pba clips` rewrites them all)."""
    raw = (out / "clips" / "index.json").read_bytes()
    h = hashlib.sha256(raw)
    for c in json.loads(raw.decode("utf-8"))["clips"]:
        p = out / c["overlay"] if c.get("overlay") else None
        if p is not None and p.is_file():
            h.update(f"{c['overlay']} {p.stat().st_size} {p.stat().st_mtime_ns}".encode())
    return h.hexdigest()


def write_reel(out_dir: str | Path) -> Path:
    """DIR/xem_ca_tran.mp4 from clips/index.json's overlay clips, in rally order, and DIR/xem_ca_tran.json
    {"video", "chapters": [{"rally_id", "t"}], "duration_s", "clips_index"} (the index's digest, so the report links
    a film only beside the clips it was joined from). Without an overlay clip (no rally found, or `--no-overlay`):
    no film, an older one removed, and no chapters. Returns the film's path (which then does not exist)."""
    out = Path(out_dir)
    index = json.loads((out / "clips" / "index.json").read_text(encoding="utf-8"))
    clips = sorted((c for c in index["clips"] if c.get("overlay")), key=lambda c: int(c["rally_id"]))
    files = [(int(c["rally_id"]), out / c["overlay"]) for c in clips]
    if not files:
        (out / REEL).unlink(missing_ok=True)
        write_json({"video": REEL, "duration_s": 0.0, "clips_index": index_digest(out), "chapters": []}, out / CHAPTERS)
        return out / REEL
    if absent := [str(p) for _, p in files if not p.is_file()]:
        raise FileNotFoundError(f"overlay clips missing: {', '.join(absent[:3])}")
    ffmpeg = ffmpeg_path()
    ffprobe = shutil.which("ffprobe") or str(Path(ffmpeg).with_name("ffprobe" + Path(ffmpeg).suffix))
    lengths = [seconds_of(ffprobe, p) for _, p in files]
    listing = out / "clips" / "_reel.ffconcat"  # paths in it are relative to it
    listing.write_text("ffconcat version 1.0\n" + "".join(
        f"file '{p.relative_to(listing.parent).as_posix()}'\ninpoint 0\nduration {s:.6f}\n"
        for (_, p), s in zip(files, lengths, strict=True)
    ), encoding="utf-8")  # fmt: skip
    part, reel = out / f"{REEL}.part", out / REEL
    cmd = [ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-map", "0:v", "-map", "0:a?",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-f", "mp4", str(part)]  # fmt: skip
    done = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    listing.unlink(missing_ok=True)
    if done.returncode != 0 or not part.is_file():
        part.unlink(missing_ok=True)
        raise ClipsError(f"ffmpeg could not join the reel: {done.stderr.strip()[-300:]}")
    try:
        part.replace(reel)
    except OSError as exc:  # e.g. the film open in a player (Windows)
        part.unlink(missing_ok=True)
        raise ClipsError(f"{reel} could not be replaced (is it open in a player?): {exc}") from None
    starts = [sum(lengths[:i]) for i in range(len(lengths))]
    write_json({"video": REEL, "duration_s": round(sum(lengths), 3), "clips_index": index_digest(out),
                "chapters": [{"rally_id": rid, "t": round(t, 3)} for (rid, _), t in zip(files, starts, strict=True)]},
               out / CHAPTERS)  # fmt: skip
    return reel
