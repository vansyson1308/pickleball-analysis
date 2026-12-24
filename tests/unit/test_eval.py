"""Unit tests for the R2 evaluation harness (`pickleball_analysis/eval.py`)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from pickleball_analysis import eval as E
from pickleball_analysis.calib.camera import Camera
from pickleball_analysis.config import load_config
from pickleball_analysis.types import Box, FrameDetections


def _dummy_camera() -> Camera:
    k = np.array([[1000.0, 0.0, 960.0], [0.0, 1000.0, 540.0], [0.0, 0.0, 1.0]])
    c = np.array([3.048, -5.0, 4.5])
    z = np.array([3.048, 6.7056, 0.0]) - c
    z /= np.linalg.norm(z)
    x = np.cross(z, np.array([0.0, 0.0, 1.0]))
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    r = np.vstack([x, y, z])
    t = -r @ c
    return Camera(K=k, R=r, t=t, image_size=(1920, 1080))


def _dummy_players(cam: Camera, n: int = 120) -> pd.DataFrame:
    pts_w = np.column_stack([np.full(n, 2.0), np.linspace(1.0, 2.5, n), np.zeros(n)])
    uv = cam.project(pts_w)
    return pd.DataFrame(
        {
            "frame": np.arange(n, dtype=np.int64),
            "t": np.arange(n, dtype=float) / 60.0,
            "player_id": ["A1"] * n,
            "team": ["A"] * n,
            "u": uv[:, 0],
            "v": uv[:, 1],
            "x": pts_w[:, 0],
            "y": pts_w[:, 1],
            "speed": np.full(n, 0.75),
            "conf": np.where(np.arange(n) % 10 == 0, np.nan, 0.9),
            "interpolated": (np.arange(n) % 10 == 0),
        }
    )


def test_perturb_frames_is_deterministic_bounded_and_identity_at_zero():
    frames = [
        FrameDetections(
            frame=i,
            t=i / 60.0,
            court_kps=None,
            persons=[Box(100.0, 200.0, 180.0, 420.0, 0.999)],
            balls=[Box(500.0, 300.0, 512.0, 312.0, 0.002)],
            paddles=[Box(150.0, 250.0, 170.0, 280.0, 0.8)],
        )
        for i in range(400)
    ]
    zero = E.perturb_frames(frames, seed=1, sigma_ball_px=0.0, sigma_person_px=0.0, sigma_conf=0.0)
    assert [(f.balls, f.persons, f.paddles) for f in zero] == [(f.balls, f.persons, f.paddles) for f in frames]

    a1 = E.perturb_frames(frames, seed=1)
    a2 = E.perturb_frames(frames, seed=1)
    b = E.perturb_frames(frames, seed=2)
    assert [(f.balls[0].x1, f.persons[0].y1) for f in a1] == [(f.balls[0].x1, f.persons[0].y1) for f in a2]
    assert a1[0].balls[0].x1 != b[0].balls[0].x1
    assert a1[0].paddles == frames[0].paddles
    b_dx = np.array([f.balls[0].x1 - 500.0 for f in a1])
    p_dx = np.array([f.persons[0].x1 - 100.0 for f in a1])
    assert 0.7 < float(b_dx.std()) < 1.3 and abs(float(b_dx.mean())) < 0.25
    assert 2.2 < float(p_dx.std()) < 3.8 and abs(float(p_dx.mean())) < 0.6
    assert all(0.0 <= f.balls[0].conf <= 1.0 and 0.0 <= f.persons[0].conf <= 1.0 for f in a1)


def test_perturb_players_zero_identity_delta_smooth_and_readonly_safe():
    cam = _dummy_camera()
    cfg = load_config()
    players = _dummy_players(cam)
    # Simulate pandas 3 copy-on-write read-only backing buffers (F-v2-80).
    for col in ("u", "v", "x", "y", "speed", "conf"):
        arr = players[col].to_numpy()
        arr.setflags(write=False)

    same = E.perturb_players(players, cam, (1920, 1080), cfg, seed=1, sigma_person_px=0.0, sigma_conf=0.0)
    pd.testing.assert_frame_equal(same, players)

    p1 = E.perturb_players(players, cam, (1920, 1080), cfg, seed=1)
    p2 = E.perturb_players(players, cam, (1920, 1080), cfg, seed=1)
    assert p1.equals(p2)
    assert np.isnan(p1.loc[0, "conf"]) and np.isfinite(p1.loc[1, "conf"])
    assert float(p1["speed"].dropna().median()) < 3.0
    assert float(np.nanmax(np.abs(p1[["x", "y"]].to_numpy() - players[["x", "y"]].to_numpy()))) < 0.5


def test_compute_flips_detects_all_flip_kinds():
    base = pd.DataFrame(
        [
            {"rally_id": 1, "t_start": 10.0, "t_end": 18.0, "end_reason": "out", "winner_team": "A"},
            {"rally_id": 2, "t_start": 25.0, "t_end": 34.0, "end_reason": "unknown", "winner_team": "B"},
            {"rally_id": 3, "t_start": 40.0, "t_end": 43.0, "end_reason": "net", "winner_team": "A"},
            {"rally_id": 4, "t_start": 50.0, "t_end": 60.0, "end_reason": "double_bounce", "winner_team": "B"},
        ]
    )
    var = pd.DataFrame(
        [
            {"rally_id": 1, "t_start": 10.0, "t_end": 18.05, "end_reason": "out", "winner_team": "A"},
            {"rally_id": 2, "t_start": 25.0, "t_end": 38.5, "end_reason": "net", "winner_team": "A"},
            {"rally_id": 3, "t_start": 50.0, "t_end": 60.0, "end_reason": "double_bounce", "winner_team": "A"},
            {"rally_id": 4, "t_start": 70.0, "t_end": 76.0, "end_reason": "unknown", "winner_team": "B"},
        ]
    )
    flips = E.compute_flips(base, var, "clip", "jitter_1")
    by_kind = {f["kind"]: f for f in flips}
    assert set(by_kind) == {"end_and_winner", "dropped", "winner_changed", "added"}
    assert by_kind["end_and_winner"]["rally"] == 2
    assert by_kind["end_and_winner"]["t_end_before"] == 34.0 and by_kind["end_and_winner"]["t_end_after"] == 38.5
    assert by_kind["end_and_winner"]["end_reason_before"] == "unknown"
    assert by_kind["end_and_winner"]["end_reason_after"] == "net"
    assert by_kind["dropped"]["cause"] == "dropped_short_rally" and by_kind["dropped"]["end_reason_after"] == "missing"
    assert by_kind["added"]["end_reason_before"] == "missing"
    assert all(isinstance(f["why"], str) and f["why"] for f in flips)


def test_load_eval_set_and_metrics_and_formatting(tmp_path):
    doc_set = E.load_eval_set()
    assert len(doc_set["clips"]) == 3 and "control" in doc_set["robustness"]

    tl = {"events": []}
    sc = {
        "changes_s": [30.0, 50.0],
        "states": [[0, 0, "P1", 2], [1, 0, "P1", 2], [1, 0, "P3", 1]],
        "teams": {"A": ["P1", "P2"], "B": ["P3", "P4"]},
        "player_ids": {"P1": "A1", "P2": "A2", "P3": "B1", "P4": "B2"},
        "format": {"scoring": "sideout"},
    }
    rallies = pd.DataFrame(
        [
            {"rally_id": 1, "t_start": 22.0, "t_end": 29.0, "server_id": "A1", "winner_team": "A", "end_reason": "out"},
            {"rally_id": 2, "t_start": 35.0, "t_end": 49.0, "server_id": "A1", "winner_team": "B", "end_reason": "net"},
        ]
    )
    events = pd.DataFrame(
        [
            {"frame": 660, "t": 22.0, "type": "hit", "player_id": "A1", "x": 2.0, "y": 0.2},
            {"frame": 720, "t": 24.0, "type": "bounce", "player_id": None, "x": 2.5, "y": 11.0},
            {"frame": 750, "t": 25.0, "type": "hit", "player_id": "B1", "x": 2.5, "y": 12.5},
            {"frame": 810, "t": 27.0, "type": "bounce", "player_id": None, "x": 2.5, "y": 2.0},
        ]
    )
    players = pd.DataFrame(
        [{"frame": f, "t": f / 30.0, "player_id": "A1", "y": 0.2} for f in range(600, 900)]
        + [{"frame": f, "t": f / 30.0, "player_id": "B1", "y": 12.5} for f in range(600, 900)]
    )
    sm = E.score_metrics(rallies, events, tl, sc)
    cm = E.crossings_metrics(events, players, tl)
    rm = E.rallies_metrics(rallies, events, players, tl)
    assert sm["end_matched"] == 1.0 and sm["one_per_point"] == 1.0
    assert (sm["winner_ok"], sm["winner_total"]) == (2, 2)
    assert (sm["server_ok"], sm["server_total"]) == (2, 2)
    assert cm["crossings"] == 1.0 and rm["serve_from_behind"] == 1.0

    base = {**sm, **cm, **rm}
    var = {**base, "end_matched": 0.75, "one_per_point": 0.9}
    rob = E._clip_robustness(base, {"jitter_1": {"metrics": var, "flip_rate": 0.5}})
    assert rob["max_abs_delta_end_matched"] == 0.25 and rob["flip_rate"] == 0.5 and rob["worst_variant"] == "jitter_1"

    p = tmp_path / "entry.zpkl"
    E._save_cache(p, {"a": 1, "b": [2, 3]})
    assert E._load_cache(p) == {"a": 1, "b": [2, 3]}

    doc = {
        "schema_version": 2,
        "commit": "abc1234",
        "set": "qc/eval/dpub.json",
        "decoder": "rules",
        "wall_seconds": 12.3,
        "workers": 2,
        "cache": {"hits": 2, "misses": 0},
        "jitter": {"ball_px": 1.0, "persons_px": 3.0, "conf": 0.005, "seeds": [1]},
        "stage_cpu_seconds": {"decode": 2.0, "outcome": 0.5},
        "clips": {
            "clip": {
                "unperturbed": {"metrics": base, "seconds": 5.0},
                "control": {"metrics": base, "seconds": 5.0, "n_flips": 0, "flip_rate": 0.0},
                "perturbations": {"jitter_1": {"metrics": var, "seconds": 5.1, "n_flips": 1, "flip_rate": 0.5}},
                "robustness": rob,
                "n_flips": 1,
                "flips": [],
            }
        },
        "total_flips": 1,
        "flip_causes": [],
        "gate": None,
    }
    text = E.format_table(doc)
    assert "ROBUSTNESS" in text and "max_fr=0.500" in text
