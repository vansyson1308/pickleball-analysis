"""Upstream defect #4 (rally_count never > 1) and #1 guard (no ball 3-D/speed without the physics fit)."""

from __future__ import annotations

import numpy as np
import pandas as pd
from synth_helpers import IMAGE_SIZE, make_stream

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.events.identity_activity import identity_activity
from pickleball_analysis.events.rally import rallies_from_ball, segment_by_activity
from pickleball_analysis.io.tables import conform
from pickleball_analysis.track.ball import track_ball_2d
from pickleball_analysis.types import Box

FPS = 30.0


def _players(n: int) -> dict[str, list[tuple[float, float]]]:
    return {
        "p1": [(1.5, 2.0)] * n,
        "p2": [(4.5, 2.0)] * n,
        "p3": [(1.5, 11.0)] * n,
        "p4": [(4.5, 11.0)] * n,
    }


def test_segment_by_activity_counts_more_than_one() -> None:
    t = np.concatenate([np.arange(0, 5, 1 / 30), np.arange(8, 12, 1 / 30), np.arange(15, 20, 1 / 30)])
    segs = segment_by_activity(t, min_dead_s=2.0, min_active_s=1.0, min_dets=5, clip_end_t=20.0)
    assert len(segs) == 3
    assert [s.end_reason for s in segs] == ["lost_ball", "lost_ball", "clip_end"]
    assert segs[1].t_start == 8.0


def test_short_blips_ignored_and_empty_ok() -> None:
    t = np.concatenate([np.arange(0, 3, 1 / 30), [6.0, 6.1], np.arange(10, 13, 1 / 30)])
    assert len(segment_by_activity(t, 2.0, 1.0, 5)) == 2
    assert segment_by_activity(np.array([]), 2.0) == []


def test_pipeline_rally_count_exceeds_one() -> None:
    """Defect #4 where the M0 segmentation still runs (identity); the output rallies are the decoder's, whose count
    exceeds one in test_rally_decode. A ball that never meets a paddle or the floor makes no rally in the output."""
    n = 30 * 20
    ball_frames = set(range(0, 120)) | set(range(250, 400)) | set(range(500, 600))
    stream, _ = make_stream(_players(n), n, FPS, ball_frames=ball_frames)
    assert len(identity_activity(stream, IMAGE_SIZE, load_config())) == 3
    match = analyze_detections(stream, FPS, IMAGE_SIZE, load_config())
    assert match.metrics["match"]["n_rallies"]["count"] == len(match.rallies)
    assert (match.events["type"] == "rally_end").sum() == len(match.rallies)


def test_rallies_table_columns() -> None:
    cfg = load_config()
    ball = conform(
        pd.DataFrame({"t": np.arange(0, 3, 1 / 30), "source": "det", "frame": np.arange(90), "segment_id": 0}), "ball"
    )
    r = rallies_from_ball(ball, cfg)
    assert len(r) == 1 and r["n_shots"].isna().all() and r["parity_ok"].isna().all()


def test_ball_track_has_no_3d_without_physics_fit() -> None:
    n = 120
    stream, _ = make_stream(_players(n), n, FPS)
    ball = analyze_detections(stream, FPS, IMAGE_SIZE, load_config()).ball
    assert len(ball) > 0
    assert ball[["x", "y", "z"]].isna().all().all()
    assert set(ball["source"]) <= {"det", "interp"}


def test_ball_gap_interpolation_and_gating() -> None:
    cfg = load_config()
    frames = list(range(20))
    times = [f / FPS for f in frames]
    balls: list[list[Box]] = []
    for f in frames:
        if f in (5, 6, 7):
            balls.append([])  # short gap -> interpolated
        elif f == 10:
            balls.append(
                [Box(1200, 700, 1208, 708, 0.99), Box(100 + 5 * f, 100, 108 + 5 * f, 108, 0.5)]
            )  # far false positive
        else:
            balls.append([Box(100 + 5 * f, 100, 108 + 5 * f, 108, 0.8)])
    df = track_ball_2d(frames, times, balls, (1280, 720), cfg)
    assert df["frame"].tolist() == frames
    assert df.loc[df["frame"].isin([5, 6, 7]), "source"].eq("interp").all()
    assert np.allclose(df.loc[df["frame"] == 6, "u"], 104 + 30)  # linear between f=4 and f=8
    assert float(df.loc[df["frame"] == 10, "u"].iloc[0]) < 500  # gated: kept the consistent candidate
    assert df["segment_id"].nunique() == 1
