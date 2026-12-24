"""Rally clips (SPEC 5.10, AC-7.0; API_CONTRACT `write_clips`): `clips/<rally_id>.mp4` for every rally, the video's
frames from PADDING_S before the rally to PADDING_S after it re-encoded to H.264 (yuv420p, +faststart; ACCEPTANCE M7
round 2 A0, F-v2-69: a stream copy starts at the keyframe before the cut and leaves the trim to an edit list that not
every decoder applies, and many players cannot decode the public videos' AV1; a copy is never used), its overlay variant
`clips/<rally_id>_ov.mp4` (`overlay.render`, DECISIONS D15) and `clips/index.json`, one entry per rally of
rallies.parquet in its order. A clip's span is on the frame grid (frames numbered from the video stream's first, as the
analysis numbers them): round((t_start - PADDING_S) * fps) and the round((t_end - t_start + 2 PADDING_S) * fps)
frames from it, clamped to the video. ffmpeg seeks in the container's time, so the video stream's own start offset is
added (`video_timing`), and decodes from the keyframe before, dropping the frames ahead of the seek: both clips hold
exactly the span's frames. A variable frame rate is warned about: the analysis numbers frames at a constant rate.
ffmpeg must be on PATH (ffprobe, which ships with it, gives the start offset; without it the offset is taken as 0 and
logged).

The index is the last thing written: a run that fails leaves no index (the report then links nothing) and no partial
file. run.json keeps the stage's seconds (`clips_seconds`) and a digest of the values of the tables the clips were
drawn from (`clips_tables`): after a reanalysis that changed them the report links nothing until `pba clips` runs again.
"""

from __future__ import annotations

import functools
import hashlib
import json
import logging
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from ..io.writers import read_table, write_json
from . import overlay as ov
from .overlay import ClipsError, seek

log = logging.getLogger(__name__)
PADDING_S = 1.0  # SPEC 5.10: each clip's padding before the rally's start and after its end
WORKERS = 2  # rallies cut at once: W's fastest, its CPU then full (8 Daytona rallies, 1-4: 46 / 42 / 43 / 44 s)
CLIP_FILE = re.compile(r"^\d+(_ov)?\.mp4$")
DRAWN_FROM = ("rallies", "shots", "ball", "players", "events")  # the index's and the overlay's tables


def ffmpeg_path() -> str:
    """The ffmpeg executable on PATH."""
    found = shutil.which("ffmpeg")
    if found is None:
        raise FileNotFoundError("ffmpeg not found on PATH: rally clips need it (SPEC 5.10)")
    return found


def video_timing(video: str) -> tuple[float, bool]:
    """(the video stream's start after the container's, in s; whether its frame rate is constant) from ffprobe; (0, True)
    when ffprobe or a field is missing."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        log.warning("ffprobe not found: clips assume the video stream starts with its container")
        return 0.0, True
    cmd = [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
           "stream=start_time,r_frame_rate,avg_frame_rate:format=start_time", "-of", "json", str(video)]  # fmt: skip
    got = json.loads(subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace").stdout or "{}")
    stream, fmt = (got.get("streams") or [{}])[0], got.get("format", {})
    try:
        offset = float(stream["start_time"]) - float(fmt["start_time"])
    except (KeyError, ValueError):
        offset = 0.0
    return max(offset, 0.0), stream.get("r_frame_rate") == stream.get("avg_frame_rate")


def tables_digest(out: Path) -> str:
    """A digest of the values of the tables the clips are drawn from (not their files' bytes, which carry the writing
    library's version)."""
    import pyarrow.parquet as pq

    h = hashlib.sha256()
    for name in DRAWN_FROM:
        path = Path(out) / f"{name}.parquet"
        values = pq.read_table(path).to_pydict() if path.exists() else None
        h.update(name.encode() + json.dumps(values, default=str).encode())
    return h.hexdigest()


def span(t_start: float, t_end: float, fps: float, n_frames: int) -> tuple[int, int]:
    """The clip's first and last source frame: the rally's with PADDING_S either side, as many frames as the padded
    rally lasts ((t_end - t_start + 2 PADDING_S) * fps, rounded), within the video."""
    last = n_frames - 1 if n_frames > 0 else np.iinfo(np.int64).max
    first = round((t_start - PADDING_S) * fps)
    return max(0, first), min(last, first + round((t_end - t_start + 2 * PADDING_S) * fps) - 1)


def cut(ffmpeg: str, video: str, frames: tuple[int, int], fps: float, path: Path, offset: float = 0.0) -> None:
    """Re-encode the frames' span of the video (H.264, its audio AAC) to `path`, frame for frame (an odd size cropped
    by a pixel for H.264); ClipsError (no file left) on failure."""
    cmd = [ffmpeg, "-y", "-v", "error", "-ss", f"{seek(frames[0], fps, offset):.6f}", "-i", str(video),
           *ov.plain_args(ffmpeg, frames[1] - frames[0] + 1, fps, path)]  # fmt: skip
    done = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    if done.returncode != 0 or not path.exists():
        path.unlink(missing_ok=True)
        raise ClipsError(f"ffmpeg could not cut {path.name}: {done.stderr.strip()[-300:]}")


def entry(rally, with_overlay: bool, counted: dict) -> dict:
    """A rally's `clips/index.json` entry (API_CONTRACT); `shots` from the shots table where the rally has no count."""
    rid = int(rally.rally_id)
    server, winner = rally.server_id, rally.winner_team
    return {
        "rally_id": rid,
        "t_start": float(rally.t_start),
        "t_end": float(rally.t_end),
        "server": None if pd.isna(server) else str(server),
        "winner": winner if winner in ("A", "B") else None,
        "shots": int(rally.n_shots) if pd.notna(rally.n_shots) else int(counted.get(rid, 0)),
        "flags": [str(f) for f in json.loads(rally.review_flags or "[]")],
        "file": f"clips/{rid}.mp4",
        "overlay": f"clips/{rid}_ov.mp4" if with_overlay else None,
    }


def run_camera(out: Path, run: dict):
    """A frame's ground-to-image mapping for the overlay: the run's manual camera, else its calibration timeline rebuilt
    from the saved detections (as `pba reanalyze` builds it): a full camera or the ground homography it falls back to
    (rings and landing marks are on the ground); None where it has neither."""
    from ..calib.camera import Camera

    if run.get("manual_camera"):
        cam = Camera.from_dict(run["manual_camera"])
        return lambda frame: cam
    from ..calib.timeline import build_timeline
    from ..config import load_config
    from ..io.detections import DETECTIONS_FILE, load_detections

    if not (out / DETECTIONS_FILE).exists():
        return lambda frame: None
    cfg = load_config(overrides=run.get("calibration_config"))
    return build_timeline(list(load_detections(out / DETECTIONS_FILE)), tuple(run["image_size"]), cfg).at


def remove(*paths: Path) -> None:
    """Remove files, leaving one a player holds open (Windows) in place: the error being raised says what failed."""
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            log.warning("could not remove %s", path)


def trail_limits(cfg, run: dict) -> tuple[int, float, int]:
    """The overlay trail's (max_gap_frames, max_jump_px, stride): the `overlay:` config's limits (SPEC v2.23) and the
    frame stride the run's tables were made at (run.json, else `video.frame_stride`)."""
    stride = run.get("frame_stride", cfg.video.frame_stride)
    return int(cfg.overlay.trail_max_gap_frames), float(cfg.overlay.trail_max_jump_px), max(1, int(stride))


def cut_all(ffmpeg: str, video: str, info, fps: float, offset: float, folder: Path, sc, rallies: pd.DataFrame,
            counted: dict, fixed: set) -> tuple[dict, list[dict], set[str]]:  # fmt: skip
    """Every rally's clip and, with a scene `sc`, its overlay variant from the same decode, `WORKERS` rallies at once:
    (seconds cutting / drawing summed over the rallies, with the overlay all under "overlay"; the index's entries; the
    files written). No partial file of a rally is left behind; a failure stops the rest."""

    def one(rally) -> tuple[float, float]:
        rid, frames = int(rally.rally_id), span(float(rally.t_start), float(rally.t_end), fps, info.n_frames)
        plain, over = folder / f"{rid}.mp4", folder / f"{rid}_ov.mp4"
        t0 = time.perf_counter()
        try:
            if sc is None:
                cut(ffmpeg, video, frames, fps, plain, offset)
            else:
                shown = ov.rally_panels(rally, frames, sc, fps, max(14, round(26 * info.height / 1080)), rid in fixed)
                ov.render(ffmpeg, video, frames, fps, (info.width, info.height), sc, shown, over, offset, plain)
        except BaseException:
            remove(plain, over)
            raise
        took = time.perf_counter() - t0
        return (took, 0.0) if sc is None else (0.0, took)

    rows = list(rallies.itertuples())
    with ThreadPoolExecutor(WORKERS) as pool:
        jobs = [pool.submit(one, rally) for rally in rows]
        try:
            took = [job.result() for job in jobs]
        except BaseException:
            pool.shutdown(cancel_futures=True)
            raise
    seconds = {"cut": sum(c for c, _ in took), "overlay": sum(o for _, o in took)}
    names = {f"{int(r.rally_id)}{kind}.mp4" for r in rows for kind in ("", "_ov")[: 1 + (sc is not None)]}
    return seconds, [entry(rally, sc is not None, counted) for rally in rows], names


def write_clips(out_dir: str | Path, video_path: str | Path, overlay: bool = True, config=None) -> Path:
    """Write out_dir/clips/ (a clip and, with `overlay`, its overlay variant for every rally) and its index.json, last;
    the stage's seconds and the tables' digest go to run.json. Returns the index's path. FileNotFoundError without
    ffmpeg (nothing touched), ClipsError when ffmpeg fails (no index left). `config`: the trail's `overlay:` limits
    (None: the defaults)."""
    from ..config import ensure_config
    from ..io.reader import probe

    out, video, started = Path(out_dir), Path(video_path), time.perf_counter()
    run_file = out / "run.json"
    run = json.loads(run_file.read_text(encoding="utf-8"))
    fps, info = float(run["fps_source"]), probe(video)
    rallies, shots = read_table(out, "rallies"), read_table(out, "shots")
    ffmpeg = ffmpeg_path() if len(rallies) else ""
    offset, constant = video_timing(str(video)) if len(rallies) else (0.0, True)
    if not constant:
        log.warning("%s has a variable frame rate: clips may sit frames off the analysis's constant-rate frames", video)
    folder = out / "clips"
    folder.mkdir(exist_ok=True)
    (folder / "index.json").unlink(missing_ok=True)  # until this run's index is written, the report links nothing
    sc = None
    if overlay and len(rallies):
        tables = {name: read_table(out, name) for name in ("ball", "players", "events")}
        limits = trail_limits(ensure_config(config), run)
        sc = ov.scene(tables["ball"], tables["players"], tables["events"], run_camera(out, run), limits)
    counted = shots.groupby("rally_id").size().to_dict() if len(shots) else {}
    fixed = {op["rally_id"] for op in run.get("corrections") or [] if op.get("op") == "score"}  # the owner's scores
    clip_all = functools.partial(cut_all, ffmpeg, str(video), info, fps, offset, folder, sc)
    seconds, entries, written = ov.with_fallback(ffmpeg, lambda: clip_all(rallies, counted, fixed))  # one encoder
    remove(*(old for old in folder.iterdir() if CLIP_FILE.match(old.name) and old.name not in written))
    index = {"video": str(video), "fps": fps, "padding_s": PADDING_S, "clips": entries}
    run["clips_seconds"] = {**{k: round(v, 1) for k, v in seconds.items()}, "total": round(time.perf_counter() - started,
                            1), "clips": len(entries), "encoder": ov.h264(ffmpeg)[1] if ffmpeg else None}  # fmt: skip
    run["clips_tables"] = tables_digest(out)
    write_json(run, run_file)
    path = write_json(index, folder / "index.json")
    log.info("clips: %d rallies -> %s", len(entries), folder)
    return path


def write_clips_index(out_dir: str | Path, video_path: str | Path) -> Path:
    """SPEC v2.30: lightweight time-range `clips/index.json` (`file` and `overlay` null; zero ffmpeg rendering)."""
    import os

    out, video = Path(out_dir), Path(video_path)
    run_file = out / "run.json"
    run = json.loads(run_file.read_text(encoding="utf-8"))
    fps = float(run["fps_source"])
    rallies, shots = read_table(out, "rallies"), read_table(out, "shots")
    counted = shots.groupby("rally_id").size().to_dict() if len(shots) else {}
    entries = [{**entry(r, False, counted), "file": None, "overlay": None} for r in rallies.itertuples()]
    try:
        rel_video = os.path.relpath(video.resolve(), out.resolve()).replace("\\", "/")
    except ValueError:
        rel_video = str(video)
    folder = out / "clips"
    folder.mkdir(exist_ok=True)
    run["clips_tables"] = tables_digest(out)
    write_json(run, run_file)
    return write_json({"video": rel_video, "fps": fps, "padding_s": PADDING_S, "clips": entries}, folder / "index.json")


__all__ = ["PADDING_S", "ClipsError", "tables_digest", "write_clips", "write_clips_index"]
