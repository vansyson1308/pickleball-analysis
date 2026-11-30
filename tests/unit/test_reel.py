"""The reel (SPEC v2.22, `write_reel`): the overlay clips joined in rally order, the video not re-encoded, chapters
from the clips' own durations, on clips cut as `overlay.render` cuts them (the source's audio copied from a seek, so
it starts with packets before 0, which a plain join turns into a shifted, overlapping video)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from pickleball_analysis.report.reel import index_digest, write_reel

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not on PATH")
CUTS = {3: (1.3, 1.5), 7: (3.1, 2.0)}  # rally id: (start in the source, length), s


def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def probe(path: Path, entries: str, stream: str | None = None) -> list[str]:
    sel = ["-select_streams", stream] if stream else []
    out = subprocess.run(["ffprobe", "-v", "error", *sel, "-show_entries", entries, "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout  # fmt: skip
    return [line.strip(",") for line in out.split() if line.strip(",")]


def run_dir(root: Path) -> Path:
    src, out = root / "src.mp4", root / "run"
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=6", "-f", "lavfi", "-i",
           "sine=frequency=440:sample_rate=44100:duration=6", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
           "-shortest", str(src))  # fmt: skip
    (out / "clips").mkdir(parents=True)
    entries = []
    for rid, (start, length) in CUTS.items():  # listed out of order: the reel sorts by rally
        clip = out / "clips" / f"{rid}_ov.mp4"
        ffmpeg("-ss", f"{start}", "-t", f"{length}", "-i", str(src), "-map", "0:v", "-map", "0:a", "-c:v", "libx264",
               "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(clip))  # fmt: skip
        entries.append({"rally_id": rid, "file": f"clips/{rid}.mp4", "overlay": f"clips/{rid}_ov.mp4"})
    (out / "clips" / "index.json").write_text(json.dumps({"clips": entries[::-1]}), encoding="utf-8")
    return out


def test_the_reel_joins_clips_whose_audio_starts_before_zero_without_shifting_their_video(tmp_path):
    out = run_dir(tmp_path)
    assert float(probe(out / "clips" / "7_ov.mp4", "packet=pts_time", "a:0")[0]) < -0.5  # the case: copied pre-roll
    reel = write_reel(out)
    assert reel == out / "xem_ca_tran.mp4" and not list(out.glob("*.part")) and not list(out.glob("clips/*.ffconcat"))
    lengths = [float(probe(out / "clips" / f"{rid}_ov.mp4", "format=duration")[0]) for rid in sorted(CUTS)]
    doc = json.loads((out / "xem_ca_tran.json").read_text(encoding="utf-8"))
    assert [c["rally_id"] for c in doc["chapters"]] == [3, 7] and doc["clips_index"] == index_digest(out)
    (out / "clips" / "7_ov.mp4").write_bytes((out / "clips" / "7_ov.mp4").read_bytes() + b"\0")  # an overlay redone
    assert index_digest(out) != doc["clips_index"]  # the index's bytes alone are no proof the film is the clips'
    assert doc["chapters"][0]["t"] == 0 and abs(doc["chapters"][1]["t"] - lengths[0]) < 1e-3
    assert abs(doc["duration_s"] - sum(lengths)) < 1e-3
    assert probe(reel, "stream=codec_name", "v:0") == ["h264"]  # the video copied
    pts = sorted(float(p) for p in probe(reel, "packet=pts_time", "v:0"))
    steps = [b - a for a, b in zip(pts, pts[1:], strict=False)]
    assert pts[0] <= 0.1 and max(steps) < 2.5 / 30 and min(steps) > 0.5 / 30  # no shift, no overlap, no hole
    second = min(p for p in pts if p >= doc["chapters"][1]["t"] - 0.01)  # the second clip starts at its chapter
    assert second - doc["chapters"][1]["t"] < 0.1
    assert abs(float(probe(reel, "format=duration")[0]) - sum(lengths)) <= 0.15


def test_without_an_overlay_clip_there_is_no_film_and_no_chapter(tmp_path):
    """A video with no rally found (or clips cut without overlays): the stage succeeds, an older film goes."""
    out = run_dir(tmp_path)
    write_reel(out)
    (out / "clips" / "index.json").write_text(json.dumps({"clips": []}), encoding="utf-8")
    assert write_reel(out) == out / "xem_ca_tran.mp4" and not (out / "xem_ca_tran.mp4").exists()
    doc = json.loads((out / "xem_ca_tran.json").read_text(encoding="utf-8"))
    assert doc["chapters"] == [] and doc["duration_s"] == 0
