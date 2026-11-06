"""Player tracker: upstream defects #2 (clipping), #3 (2 players only), #5 (supervision / list-index IDs)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from synth_helpers import IMAGE_SIZE, linear_path, make_stream

import pickleball_analysis
from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.geometry import NET_Y_M
from pickleball_analysis.track.players import filter_candidates, moving_average, smoothed_speed

N = 90
FPS = 30.0


def _static(x: float, y: float, n: int = N) -> list[tuple[float, float]]:
    return [(x, y)] * n


def _four_players(n: int = N) -> dict[str, list[tuple[float, float]]]:
    return {
        "p1": _static(1.5, 2.0, n),
        "p2": _static(4.5, 2.0, n),
        "p3": _static(1.5, 11.0, n),
        "p4": _static(4.5, 11.0, n),
    }


def _analyze(stream):
    return analyze_detections(stream, FPS, IMAGE_SIZE, load_config())


def test_spectators_outside_court_never_become_players() -> None:
    spectators = [(-3.0, 6.0), (3.0, -5.0), (9.0, 6.7), (3.0, 18.0)]  # beyond side/back margins
    stream, _ = make_stream(_four_players(), N, FPS, extra_people=spectators)
    players = _analyze(stream).players
    assert sorted(players["player_id"].unique()) == ["A1", "A2", "B1", "B2"]
    xy = players[["x", "y"]].to_numpy()
    for sx, sy in spectators:
        assert np.min(np.hypot(xy[:, 0] - sx, xy[:, 1] - sy)) > 1.0
    # the old behaviour clipped outside points onto the court; nothing may sit on the border here
    assert np.all((xy[:, 0] > 0.5) & (xy[:, 0] < 5.6))


def test_filter_candidates_rejects_without_clipping() -> None:
    xy = np.array([[3.0, 6.0], [-1.0, 6.0], [-2.0, 6.0], [3.0, -3.4], [3.0, -3.6], [3.0, 16.8], [3.0, 17.0]])
    uv = np.zeros((len(xy), 2))
    kept = filter_candidates(uv, xy, [0.9] * len(xy), margin_side_m=1.8, margin_back_m=3.5)
    assert [(c.x, c.y) for c in kept] == [(3.0, 6.0), (-1.0, 6.0), (3.0, -3.4), (3.0, 16.8)]


def test_at_most_two_players_per_side() -> None:
    trajs = _four_players()
    trajs["p5"] = _static(3.0, 4.0)  # a third person inside the near half
    stream, _ = make_stream(trajs, N, FPS)
    players = _analyze(stream).players
    side = np.where(players["y"] < NET_Y_M, "near", "far")
    per_frame = players.assign(side=side).groupby(["frame", "side"])["player_id"].nunique()
    assert per_frame.max() <= 2
    assert players.groupby("team")["player_id"].nunique().max() <= 2


def test_ids_follow_positions_not_detection_order() -> None:
    trajs = {
        "a": linear_path((1.0, 2.0), (5.0, 2.6), N),
        "b": linear_path((5.0, 3.2), (1.0, 2.6 + 0.6), N),
        "c": _static(1.5, 11.0),
        "d": _static(4.5, 11.0),
    }
    stream, _ = make_stream(trajs, N, FPS, shuffle_seed=123)  # list order shuffled every frame
    players = _analyze(stream).players
    near = players[players["team"] == "A"]
    for pid, grp in near.groupby("player_id"):
        grp = grp.sort_values("frame")
        start, end = grp.iloc[0], grp.iloc[-1]
        assert len(grp) == N, pid
        # whoever starts at x=1 must end at x=5 and vice versa (identity follows motion)
        if start["x"] < 3:
            assert end["x"] > 4.0, pid
        else:
            assert end["x"] < 2.0, pid
        steps = np.hypot(np.diff(grp["x"]), np.diff(grp["y"]))
        assert steps.max() < 0.2, pid  # no ID swap jumps


def test_no_supervision_dependency() -> None:
    root = Path(pickleball_analysis.__file__).parent
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "import supervision" not in text and "sv.ByteTrack(" not in text, path
    assert "supervision" not in (root.parent / "pyproject.toml").read_text(encoding="utf-8")


def test_speed_estimates_constant_motion() -> None:
    v = 3.0
    path = [(1.0, 0.5 + v * f / FPS) for f in range(60)] + [(1.0, 0.5 + v * 59 / FPS)] * (N - 60)
    trajs = {"mover": path, "p2": _static(4.5, 2.0), "p3": _static(1.5, 11.0), "p4": _static(4.5, 11.0)}
    stream, _ = make_stream(trajs, N, FPS)
    players = _analyze(stream).players
    mover = players[players["frame"].between(10, 45) & (players["x"] < 2.5) & (players["team"] == "A")]
    assert len(mover) > 20
    assert np.median(mover["speed"]) == pytest.approx(v, rel=0.05)
    static = players[players["team"] == "B"]
    assert static["speed"].max() < 0.05


def test_teleport_is_gated_not_reported_as_speed() -> None:
    path = _static(1.0, 2.0, 45) + _static(5.0, 3.5, N - 45)  # 4.3 m jump in one frame (= 128 m/s)
    trajs = {"jumper": path, "p3": _static(1.5, 11.0), "p4": _static(4.5, 11.0)}
    stream, _ = make_stream(trajs, N, FPS)
    players = _analyze(stream).players
    assert players["speed"].max() <= load_config().players.max_speed_mps


def test_short_dropouts_interpolated_and_flagged() -> None:
    stream, _ = make_stream(_four_players(), N, FPS, shuffle_seed=None)
    # drop the first person (p1) for frames 30..34
    for fd in stream[30:35]:
        fd.persons = fd.persons[1:]
    players = _analyze(stream).players
    a = players[(players["team"] == "A") & (players["x"] < 3)].sort_values("frame")
    assert a["frame"].tolist() == list(range(N))
    assert a["interpolated"].sum() == 5
    assert a.loc[a["interpolated"], "conf"].isna().all()


def test_smoothing_helpers() -> None:
    t = np.arange(10) / 10.0
    xy = np.stack([t * 2.0, np.zeros(10)], axis=1)
    assert np.allclose(smoothed_speed(t, xy, 5), 2.0)
    assert np.allclose(moving_average(xy, 3)[1:-1], xy[1:-1])
    assert np.isnan(smoothed_speed(t[:1], xy[:1], 5)).all()
    assert isinstance(pd.DataFrame(), pd.DataFrame)


def test_split_implausible_breaks_tracks_at_impossible_steps() -> None:
    from pickleball_analysis.track.players import Observation, split_implausible

    obs = [Observation(f, f / FPS, "A1", 0, 0, 0, 1.0 + 0.05 * f, 2.0, 0.9) for f in range(10)]
    obs += [Observation(15, 15 / FPS, "A1", 0, 0, 0, 3.5, 2.0, 0.9)]  # 3 m in 6 frames = 15 m/s
    pieces = split_implausible(obs, 8.0)
    assert [len(p) for p in pieces] == [10, 1]
    assert split_implausible([], 8.0) == []


def test_gap_with_implausible_jump_is_not_interpolated() -> None:
    path = _static(1.0, 2.0, 40) + _static(2.9, 2.0, N - 40)  # 1.9 m in 0.2 s (9.5 m/s) across a dropout
    trajs = {"p1": path, "p3": _static(1.5, 11.0), "p4": _static(4.5, 11.0)}
    stream, _ = make_stream(trajs, N, FPS, shuffle_seed=None)
    for fd in stream[35:40]:
        fd.persons = fd.persons[1:]  # p1 missing for 5 frames; the gate (8 m/s * 6/30 s + 0.35 m) re-acquires it
    players = _analyze(stream).players
    near = players[players["team"] == "A"]
    assert not near["frame"].between(35, 39).any()  # no invented motion during the gap
    assert near["speed"].max() <= 8.0


def test_box_cut_by_bottom_edge_is_not_a_candidate() -> None:
    from pickleball_analysis.types import Box

    stream, _ = make_stream(_four_players(30), 30, FPS)
    h = float(IMAGE_SIZE[1])
    for fd in stream:
        fd.persons.append(Box(600.0, h - 150.0, 660.0, h, 0.99))  # feet below the image
    players = _analyze(stream).players
    assert players["v"].max() < h - 2
