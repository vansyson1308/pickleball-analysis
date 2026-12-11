"""Vertical clips (SPEC v2.23, API_CONTRACT `write_share`, `follow_x`): the cases QC's test_m7 does not reach — the
window following a moving ball on the rendered clip, the target's rows and fallbacks, the order's ties, the stale
files, the CLI."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pickleball_analysis.io.writers import write_json, write_table
from pickleball_analysis.report import share as S

FPS, W, H = 30.0, 320, 180
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                                  reason="ffmpeg not installed")  # fmt: skip


def dot_clip(path: Path, us: list[float]) -> None:
    """A black clip with a white dot at (u, 90) per frame (H.264)."""
    import cv2

    raw = path.with_suffix(".avi")
    writer = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"MJPG"), FPS, (W, H))
    for u in us:
        img = np.zeros((H, W, 3), np.uint8)
        cv2.circle(img, (int(round(u)), 90), 5, (255, 255, 255), -1)
        writer.write(img)
    writer.release()
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    str(path)], check=True)  # fmt: skip
    raw.unlink()


def run_dir(root: Path, shots: dict[int, float]) -> Path:
    """Rallies 1.0-2.0 s (rally 1), 4.0-5.0 s (rally 2), ... each with a plain clip (padding 1 s, 91 frames) of a dot
    moving right 2 px a frame, and the ball table's det rows on it (no players, no events, no camera)."""
    out = root / "run"
    (out / "clips").mkdir(parents=True)
    write_json({"fps_source": FPS, "image_size": [W, H]}, out / "run.json")
    rallies, balls, entries = [], [], []
    for i, (rid, n) in enumerate(sorted(shots.items())):
        t0 = 1.0 + 3.0 * i
        rallies.append(dict(rally_id=rid, t_start=t0, t_end=t0 + 1.0, n_shots=n))
        us = [60.0 + 2.0 * j for j in range(91)]
        dot_clip(out / "clips" / f"{rid}.mp4", us)
        k0 = round((t0 - 1.0) * FPS)
        balls += [dict(frame=k0 + j, t=(k0 + j) / FPS, u=u, v=90.0, conf=0.9, source="det", x=np.nan, y=np.nan,
                       z=np.nan, segment_id=0) for j, u in enumerate(us)]  # fmt: skip
        entries.append(dict(rally_id=rid, t_start=t0, t_end=t0 + 1.0, file=f"clips/{rid}.mp4", overlay=None))
    write_table(pd.DataFrame(rallies), "rallies", out)
    write_table(pd.DataFrame(balls), "ball", out)
    write_table(
        pd.DataFrame(columns=["frame", "player_id", "team", "u", "v", "x", "y", "interpolated"]), "players", out
    )
    write_table(pd.DataFrame(columns=["event_id", "type", "frame", "t", "player_id", "x", "y", "z", "conf"]), "events",
                out)  # fmt: skip
    write_json({"padding_s": 1.0, "clips": entries}, out / "clips" / "index.json")
    return out


def dot_x(path: Path) -> list[float]:
    """The dot's column in each frame of a 1080 x 1920 clip (its brightest columns' centre, in the dot's rows: y 90 of
    180 is 960 of 1920; the "Pha N" panel's white text sits at the bottom)."""
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"]
    frames = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.uint8).reshape(
        -1, 1920, 1080
    )
    return [float(np.mean(np.nonzero(f[900:1020].max(axis=0) > 128)[0])) for f in frames]


def frame_bgr(path: Path, i: int) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"select=eq(n\\,{i})", "-frames:v", "1", "-f", "rawvideo",
           "-pix_fmt", "bgr24", "pipe:1"]  # fmt: skip
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.uint8).reshape(1920, 1080, 3)


def test_follow_x_holds_a_lost_target_and_centres_without_one():
    x = S.follow_x([np.nan, 500.0, 500.0, np.nan, 1800.0, 1800.0], 1920, 608, 100.0)
    assert list(x) == [196.0, 196.0, 196.0, 196.0, 296.0, 396.0]  # the first target's aim from frame 0; 100 px a frame
    assert S.follow_x([], 1920, 608, 10.0).shape == (0,)
    assert list(S.follow_x([np.nan] * 2, 1920, 608, 10.0)) == [656.0, 656.0] and list(
        S.follow_x([0.0], 1920, 608, 1)
    ) == [0.0]


def test_the_target_is_the_balls_det_or_fitted_rows_smoothed_else_the_players():
    ball = pd.DataFrame(dict(frame=[0, 1, 2, 3, 4], u=[100.0, 104.0, 400.0, 108.0, np.nan],
                             source=["det", "det", "interp", "interp", "det"], x=[np.nan, np.nan, np.nan, 1.0, np.nan]))  # fmt: skip
    players = pd.DataFrame(dict(frame=[4, 4, 5, 5], u=[10.0, 30.0, 50.0, np.nan]))
    u = S.targets(np.arange(7), ball, players, 0.5, 1)
    np.testing.assert_array_equal(u[:5], [50.0, 52.0, np.nan, 54.0, 10.0])  # the tracker's fill out, a fitted row in
    assert u[5] == 25.0 and np.isnan(u[6])  # the players' mean (scaled), else nothing
    smooth = S.targets(np.arange(3), ball.iloc[:2].assign(u=[100.0, 300.0]).reindex([0, 1, 1]).reset_index(drop=True)
                       .assign(frame=[0, 1, 2], u=[100.0, 300.0, 102.0]), players.iloc[:0], 1.0, 3)  # fmt: skip
    assert list(smooth) == [200.0, 102.0, 201.0]  # a centred median over 3 frames (2 at the ends)


def test_the_order_is_shots_then_length_to_the_centisecond_then_id_and_needs_a_plain_clip(tmp_path):
    """SPEC v2.24 (Answer 85 b): chosen among the rallies with a plain clip (an overlay clip is not needed)."""
    rallies = pd.DataFrame(dict(rally_id=[1, 2, 3, 4, 5], t_start=[0.0] * 5, t_end=[4.304, 4.3, 5.0, 9.0, 9.0],
                                n_shots=[5, 5, 5, np.nan, 7]))  # fmt: skip
    (tmp_path / "clips").mkdir()
    for rid in (1, 2, 3, 4):
        (tmp_path / "clips" / f"{rid}.mp4").write_bytes(b"")
    index = {"clips": [{"rally_id": r, "file": f"clips/{r}.mp4" if r != 3 else None, "overlay": None}
                       for r in range(1, 6)]}  # fmt: skip
    got = [(rid, n) for rid, n, _ in S.ranked(rallies, index, tmp_path, 4)]
    assert got == [(1, 5), (2, 5), (4, 0)]  # 5 has no file, 3 no clip; 4.304 and 4.3 tie, the lower id first


@needs_ffmpeg
def test_the_window_follows_the_ball_and_stale_clips_go(tmp_path):
    out = run_dir(tmp_path, {1: 3, 2: 9})
    (out / "share").mkdir()
    (out / "share" / "7_9x16.mp4").write_bytes(b"an earlier run's")
    paths = S.write_share(out, top=1)
    assert [p.name for p in paths] == ["2_9x16.mp4"] and not (out / "share" / "7_9x16.mp4").exists()
    info = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,pix_fmt", "-of",
                           "csv=p=0", str(paths[0])], capture_output=True, text=True).stdout.split()  # fmt: skip
    assert info == ["h264,1080,1920,yuv420p"]
    xs = dot_x(paths[0])
    assert len(xs) == 91 and max(abs(x - 540) for x in xs[8:-8]) < 15, xs[::10]  # the dot in the window's middle
    assert max(abs(x - 540) for x in xs) < 127  # the median's shorter window at the clip's ends: under 12 clip px
    img = frame_bgr(paths[0], 45)
    ring = (img[:, :, 2] > 150) & (img[:, :, 0] < 120) & (img[:, :, 1] < 120)  # the overlay's ball ring and trail: red
    assert ring[900:1020, 470:610].sum() > 200, ring.sum()  # drawn on the plain clip around the ball, on this frame
    panel = img[1920 - S.MARGIN_PX - 90 : 1920 - S.MARGIN_PX, S.MARGIN_PX : S.MARGIN_PX + 260]
    assert (panel.min(axis=2) > 200).sum() > 100  # "Pha 2" in white, bottom left inside the window
    idx = json.loads((out / "share" / "index.json").read_text(encoding="utf-8"))
    assert idx == {"clips": [{"rally_id": 2, "file": "share/2_9x16.mp4", "n_shots": 9, "duration_s": 3.03}]}


@needs_ffmpeg
def test_a_clip_whose_audio_ends_early_keeps_every_frame(tmp_path):
    """The plain clip's audio is the source's: one shorter than the video never cuts the shared clip."""
    out = run_dir(tmp_path, {1: 3})
    clip, silent = out / "clips" / "1.mp4", out / "clips" / "silent.mp4"
    clip.rename(silent)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(silent), "-f", "lavfi", "-i", "sine=duration=2.0",
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", str(clip)], check=True)  # fmt: skip
    paths = S.write_share(out)
    cmd = ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
           "stream=nb_read_frames", "-of", "csv=p=0", str(paths[0])]  # fmt: skip
    assert subprocess.run(cmd, capture_output=True, text=True).stdout.strip() == "91"
    probe = ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(paths[0])]
    assert subprocess.run(probe, capture_output=True, text=True).stdout.split() == ["video", "audio"]


def test_a_negative_top_or_a_still_window_is_refused(tmp_path):
    with pytest.raises(ValueError, match="top >= 0"):
        S.write_share(tmp_path, top=-1)
    with pytest.raises(ValueError, match="pan_px_per_s > 0"):
        S.write_share(tmp_path, config={"share": {"pan_px_per_s": 0}})


def test_a_failed_share_leaves_the_page_and_the_checks_made(tmp_path):
    """SPEC v2.30: vertical share clips are built on demand by `pba package`, never blocking `pba run`'s page or QC."""
    from pickleball_analysis import stages as St

    assert "share" not in St.OUTPUT and list(St.OUTPUT)[-1] == "qc"
    assert "share" not in St.downstream("clips") and not St.downstream("share")


@needs_ffmpeg
def test_pba_share_writes_the_configs_top(tmp_path, capsys):
    from pickleball_analysis.cli import main

    out = run_dir(tmp_path, {1: 3, 2: 9})
    cfg = tmp_path / "c.yaml"
    cfg.write_text("share:\n  top: 2\n", encoding="utf-8")
    assert main(["share", str(out), "--config", str(cfg)]) == 0 and "share: 2 clips" in capsys.readouterr().out
    assert [c["rally_id"] for c in json.loads((out / "share" / "index.json").read_text("utf-8"))["clips"]] == [2, 1]
    assert main(["share", str(out), "--top", "0"]) == 0 and not list((out / "share").glob("*.mp4"))
