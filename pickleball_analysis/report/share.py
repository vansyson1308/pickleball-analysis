"""Vertical clips a player shares (SPEC v2.23, DECISIONS D37; API_CONTRACT `write_share`, `follow_x`).

`write_share(out_dir, top=None)` writes `share/<rally_id>_9x16.mp4` (H.264 yuv420p, 1080 x 1920, the clip's audio as
AAC when it has one) for the `share.top` rallies with a plain clip and the most shots (ties: the longer
t_end - t_start rounded to 0.01 s, then the lower rally id), and `share/index.json` {"clips": [{"rally_id", "file",
"n_shots", "duration_s"}]} in that order, last. Each is its plain clip (SPEC v2.24, Answer 85 b) with the overlay's
marks drawn on it by `overlay.draw_marks` (the trail, the rings, the ids, the landing marks: the overlay's Scene, no
minimap), cropped to a 9:16 window (crop width = clip height x 9 / 16, even) that follows the play, and a "Pha N"
panel inside the window, bottom left. The window's target per clip frame is the ball's `u` (rows `det` or fitted, not
the tracker's fill; source pixels scaled to the clip) smoothed by a centred median over `share.smooth_s`, else the mean
`u` of the players seen, else none; `follow_x` moves the window at most `share.pan_px_per_s` (in 1920-wide pixels,
scaled to the clip) a second. Nothing else is drawn. ffmpeg (and ffprobe) on PATH.
"""

from __future__ import annotations

import functools
import json
import logging
import shutil
import subprocess
import tempfile
import time
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from ..io.writers import read_table, write_json
from . import overlay as ov
from .clips import ClipsError, ffmpeg_path, remove, run_camera, trail_limits
from .overlay import FILLED, read_exact, said

log = logging.getLogger(__name__)
OUT_W, OUT_H = 1080, 1920  # the shared clip's size (9:16)
WIDE = 1920.0  # `share.pan_px_per_s` is in pixels of a 1920-wide frame
CRF = "20"  # a second encode after a ~1.8x upscale, a little finer than the overlay clip's 23 (overlay.h264)
PANEL_PX, MARGIN_PX = 46, 32  # the "Pha N" panel's text size and its margin inside the window (output pixels)


def follow_x(target_u, frame_w: int, crop_w: int, max_step: float) -> np.ndarray:
    """The 9:16 window's left edge per frame (SPEC v2.23): its aim clamp(u - crop_w / 2, 0, frame_w - crop_w); each
    frame the edge moves toward the aim by at most `max_step` px; a NaN target keeps the last finite one; before the
    first finite target the edge is at that target's aim; with no finite target the window is centred."""
    u = np.asarray(target_u, dtype=float)
    hi = float(frame_w - crop_w)
    seen = np.isfinite(u)
    if not seen.any():
        return np.full(len(u), hi / 2.0)
    aim = pd.Series(np.where(seen, np.clip(u - crop_w / 2.0, 0.0, hi), np.nan)).ffill().bfill().to_numpy()
    x = np.empty(len(u))
    x[0] = aim[0]
    for i in range(1, len(u)):
        x[i] = x[i - 1] + float(np.clip(aim[i] - x[i - 1], -max_step, max_step))
    return x


def probe_clip(path: Path) -> tuple[int, int, float, bool]:
    """(width, height, frames per second, has audio) of a clip, from ffprobe (ClipsError without it)."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        raise ClipsError("ffprobe not found on PATH: the vertical clips need it (it ships with ffmpeg)")
    cmd = [ffprobe, "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate", "-of", "json",
           str(path)]  # fmt: skip
    streams = json.loads(subprocess.run(cmd, capture_output=True, encoding="utf-8").stdout or "{}").get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        raise ClipsError(f"{path.name}: no video stream")
    fps = float(Fraction(video.get("r_frame_rate") or "30/1"))
    return int(video["width"]), int(video["height"]), fps, any(s.get("codec_type") == "audio" for s in streams)


def targets(frames: np.ndarray, ball: pd.DataFrame, players: pd.DataFrame, scale: float, smooth: int) -> np.ndarray:
    """Per clip frame (its source frame in `frames`) the window's target `u` in clip pixels: the ball's (`det` or
    fitted rows), centred median over `smooth` frames, else the mean of the players seen (not interpolated), else NaN."""
    seen = ball.dropna(subset=["u"])
    if "source" in seen.columns:
        fit = seen.x.notna() if "x" in seen.columns else pd.Series(False, index=seen.index)
        seen = seen[(seen.source.astype(str) != FILLED) | fit]
    by_ball = seen.groupby("frame").u.mean()
    u = pd.Series(by_ball.reindex(frames).to_numpy(dtype=float) * scale)
    u = u.rolling(max(1, smooth), center=True, min_periods=1).median().to_numpy()
    if len(players) and "u" in players.columns:
        seen_p = players.dropna(subset=["u"])
        if "interpolated" in seen_p.columns:
            seen_p = seen_p[~seen_p.interpolated.fillna(False).astype(bool)]
        mean = seen_p.groupby("frame").u.mean().reindex(frames).to_numpy(dtype=float) * scale
        u = np.where(np.isfinite(u), u, mean)
    return u


def ranked(rallies: pd.DataFrame, index: dict, out: Path, top: int) -> list:
    """The rallies with a plain clip on disk, most shots first (a rally without `n_shots`: its index entry's count,
    as clips/index.json), then the longer (rounded to 0.01 s), then the lower id; the first `top`."""
    entries = {int(c["rally_id"]): c for c in index.get("clips", []) if c.get("file")}
    rows = []
    for r in rallies.itertuples():
        c = entries.get(int(r.rally_id))
        if c is not None and (out / c["file"]).is_file():
            shots = int(c.get("shots") or 0) if pd.isna(r.n_shots) else int(r.n_shots)
            rows.append((-shots, -round(float(r.t_end) - float(r.t_start), 2), int(r.rally_id), shots, c))
    return [(rid, shots, c) for _, _, rid, shots, c in sorted(rows)[:top]]


def render(ffmpeg: str, clip: Path, x: np.ndarray, size: tuple[int, int, float], crop_w: int, audio: bool,
           path: Path, marks=None, panel: np.ndarray | None = None) -> int:  # fmt: skip
    """The clip's frames (`size`: width, height, fps), `marks(img, i)` drawn on frame i, cropped at x per frame, scaled
    to OUT_W x OUT_H, `panel` (BGRA) pasted bottom left -> `path` (H.264, the clip's whole audio as AAC); the frames
    written. ClipsError (no file left) when the encoder fails."""
    w, h, fps = size
    with tempfile.TemporaryFile(dir=path.parent) as dec_log, tempfile.TemporaryFile(dir=path.parent) as enc_log:
        dec = subprocess.Popen([ffmpeg, "-v", "error", "-i", str(clip), "-an", "-f", "rawvideo", "-pix_fmt", "bgr24",
                                "pipe:1"], stdout=subprocess.PIPE, stderr=dec_log)  # fmt: skip
        enc = subprocess.Popen([ffmpeg, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s",
                                f"{OUT_W}x{OUT_H}", "-r", str(Fraction(fps).limit_denominator(10000)), "-i", "pipe:0",
                                "-i", str(clip), "-map", "0:v", *(["-map", "1:a", "-c:a", "aac", "-b:a", "128k"]
                                if audio else []), *ov.h264(ffmpeg, CRF), "-pix_fmt",
                                "yuv420p", "-movflags", "+faststart", str(path)],
                               stdin=subprocess.PIPE, stderr=enc_log)  # fmt: skip
        done, broken = 0, None
        try:
            while (buf := read_exact(dec.stdout, w * h * 3)) is not None:
                img = np.frombuffer(buf, np.uint8).reshape(h, w, 3)  # a bytearray: writable
                if marks is not None:
                    marks(img, done)
                left = int(round(x[min(done, len(x) - 1)]))
                out = cv2.resize(img[:, left : left + crop_w], (OUT_W, OUT_H), interpolation=cv2.INTER_CUBIC)
                if panel is not None:
                    ov.paste(out, panel, MARGIN_PX, OUT_H - panel.shape[0] - MARGIN_PX)
                enc.stdin.write(out.tobytes())
                done += 1
        except OSError as exc:
            broken = exc
        finally:
            for pipe in (enc.stdin, dec.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass
            codes = dec.wait(), enc.wait()
        if broken is not None or codes[1] != 0 or done == 0:
            path.unlink(missing_ok=True)
            raise ClipsError(f"ffmpeg could not write {path.name}: {said(enc_log) or said(dec_log)}")
        if codes[0] != 0 or done < len(x) - 1:  # a clip can end a frame early (the container's count)
            log.warning("share %s: %d of %d frames decoded %s", path.name, done, len(x), said(dec_log))
    return done


def write_share(out_dir: str | Path, top: int | None = None, config=None) -> list[Path]:
    """share/<rally_id>_9x16.mp4 for the `top` (else `share.top`) rallies with the most shots and share/index.json,
    last (module docstring); the paths in the index's order. ClipsError when ffmpeg fails (no index left)."""
    from ..config import ensure_config

    out, full, started = Path(out_dir), ensure_config(config), time.perf_counter()
    cfg = full.share
    top = int(cfg.top if top is None else top)
    if top < 0 or float(cfg.pan_px_per_s) <= 0 or float(cfg.smooth_s) < 0:
        raise ValueError(f"share: top >= 0, pan_px_per_s > 0 and smooth_s >= 0, got {top}, {cfg.pan_px_per_s}, "
                         f"{cfg.smooth_s}")  # fmt: skip
    folder = out / "share"
    folder.mkdir(exist_ok=True)
    (folder / "index.json").unlink(missing_ok=True)
    index_file = out / "clips" / "index.json"
    index = json.loads(index_file.read_text(encoding="utf-8")) if index_file.exists() else {}
    run = json.loads((out / "run.json").read_text(encoding="utf-8")) if (out / "run.json").exists() else {}
    rallies = read_table(out, "rallies")
    chosen = ranked(rallies, index, out, top)
    ball, players = (read_table(out, t) if chosen else pd.DataFrame() for t in ("ball", "players"))
    try:
        events = read_table(out, "events") if chosen else None
    except FileNotFoundError:  # a hand-made folder: no landing marks
        events = pd.DataFrame(columns=["type", "frame", "x", "y"])
    pad, ffmpeg, entries, paths = float(index.get("padding_s", 1.0)), ffmpeg_path() if chosen else "", [], []
    camera = run_camera(out, run) if run.get("image_size") else (lambda frame: None)
    sc = ov.scene(ball, players, events, camera, trail_limits(full, run)) if chosen else None
    rows = {int(r.rally_id): r for r in rallies.itertuples()}
    for rid, shots, c in chosen:
        clip = out / c["file"]
        w, h, fps, audio = probe_clip(clip)
        src_fps = float(run.get("fps_source") or fps)
        src_w = float((run.get("image_size") or [w])[0])
        crop_w = min(w, int(round(h * 9 / 16 / 2)) * 2)
        n = int(round((float(c["t_end"]) - float(c["t_start"]) + 2 * pad) * fps))  # the clip's frames (clips.span)
        k0 = max(0, round((float(c["t_start"]) - pad) * src_fps))
        frames = k0 + np.round(np.arange(n) * src_fps / fps).astype(int)
        u = targets(frames, ball, players, w / src_w, int(round(float(cfg.smooth_s) * fps)) | 1)  # odd: centred
        x = follow_x(u, w, crop_w, float(cfg.pan_px_per_s) * w / WIDE / fps)
        path = folder / f"{rid}_9x16.mp4"
        rally = ov.rally_panels(rows[rid], (int(frames[0]), int(frames[-1])), sc, src_fps, PANEL_PX)  # marks, "Pha N"

        def marks(img, i, frames=frames, rally=rally, fps_src=src_fps):
            ov.draw_marks(img, int(frames[min(i, len(frames) - 1)]), sc, rally, fps_src)

        try:
            encode = functools.partial(render, ffmpeg, clip, x, (w, h, fps), crop_w, audio, path, marks, rally.during)
            done = ov.with_fallback(ffmpeg, encode)
        except BaseException:  # an interrupted clip is no clip (a player browsing share/ never finds half a rally)
            remove(path)
            raise
        entries.append({"rally_id": rid, "file": f"share/{path.name}", "n_shots": shots,
                        "duration_s": round(done / fps, 2)})  # fmt: skip
        paths.append(path)
    keep = {p.name for p in paths}
    remove(*(p for p in folder.glob("*_9x16.mp4") if p.name not in keep))
    write_json({"clips": entries}, folder / "index.json")
    log.info("share: %d clips in %.0f s -> %s", len(paths), time.perf_counter() - started, folder)
    return paths


__all__ = ["follow_x", "write_share"]
