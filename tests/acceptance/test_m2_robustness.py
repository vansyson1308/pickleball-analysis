"""M2 robustness (QC, added 2026-11-07 after the M2 review; part of AC-2.1 / AC-2.2).

Real club footage has people who are not players close to the court: someone standing between the
near baseline and the camera (box cut by the image bottom), a coach standing just outside a sideline
for the whole session. AC-2.1 says such people are never assigned a player_id, and the two real
players of that end must keep their roster slots. D-SYN is also run at twice the default detector box
noise: AC-2.1/2.2 thresholds apply unchanged.
"""

from __future__ import annotations

import numpy as np
import pytest

from qc.acc import analyzed, id_mapping, require
from qc.sim import metrics_eval as me
from qc.sim import scenarios as S
from qc.sim.camera import court_kps_px, make_camera

FPS = 30.0
N = 600
W, H = 1920, 1080
NET_Y = 6.7056


def _player_paths(t):
    """Four players moving inside their halves (~1-1.5 m/s)."""
    return {
        "nL": np.c_[1.5 + 0.8 * np.sin(2 * np.pi * t / 4.0), 2.5 + 0.6 * np.sin(2 * np.pi * t / 5.0 + 1)],
        "nR": np.c_[4.5 + 0.8 * np.sin(2 * np.pi * t / 4.5 + 2), 2.5 + 0.6 * np.sin(2 * np.pi * t / 5.5)],
        "fL": np.c_[1.5 + 0.8 * np.sin(2 * np.pi * t / 4.2 + 3), 10.9 + 0.6 * np.sin(2 * np.pi * t / 5.2)],
        "fR": np.c_[4.5 + 0.8 * np.sin(2 * np.pi * t / 4.8 + 1), 10.9 + 0.6 * np.sin(2 * np.pi * t / 5.8 + 2)],
    }


def _box(cam, x, y, rng, Box, height=1.75, sigma=2.0):
    foot = cam.project(np.array([[x, y, 0.0]]))[0]
    head = cam.project(np.array([[x, y, height]]))[0]
    h = foot[1] - head[1]
    w = 0.4 * h
    b = np.array([foot[0] - w / 2, head[1], foot[0] + w / 2, foot[1]]) + rng.normal(0, sigma, 4)
    b = np.clip(b, [0, 0, 0, 0], [W - 1, H - 1, W - 1, H - 1])
    if b[2] - b[0] < 4 or b[3] - b[1] < 8:
        return None
    return Box(float(b[0]), float(b[1]), float(b[2]), float(b[3]), 0.9)


def _run(extra_person, near_from_frame: int, seed: int):
    """extra_person: (x, y) of a static non-player; near players appear at `near_from_frame`."""
    pa = require("pickleball_analysis", "analyze_detections")
    types = require("pickleball_analysis.types", "FrameDetections", "Box")
    cam = make_camera(height=2.5, back=6.0, lateral=0.0, hfov=70, image_size=(W, H))
    rng = np.random.default_rng(seed)
    t = np.arange(N) / FPS
    paths = _player_paths(t)
    stream = []
    for f in range(N):
        persons = []
        ex = extra_person + rng.normal(0, 0.03, 2)
        b = _box(cam, ex[0], ex[1], rng, types.Box)
        if b is not None:
            persons.append(b)
        for k, p in paths.items():
            if k.startswith("n") and f < near_from_frame:
                continue
            b = _box(cam, p[f, 0], p[f, 1], rng, types.Box)
            if b is not None:
                persons.append(b)
        kps = court_kps_px(cam, rng=rng) if f % 30 == 0 else None
        stream.append(types.FrameDetections(f, f / FPS, kps, persons, [], []))
    md = pa.analyze_detections(stream, FPS, (W, H))
    return md, paths


def _near_checks(md, paths, start: int):
    pl = md.players.dropna(subset=["x", "y"])
    near = pl[pl["y"] < NET_Y]
    f = near["frame"].to_numpy(dtype=int)
    xy = near[["x", "y"]].to_numpy(dtype=float)
    d_pl = np.minimum(np.linalg.norm(xy - paths["nL"][f], axis=1), np.linalg.norm(xy - paths["nR"][f], axis=1))
    d_pl = np.where(f >= start, d_pl, np.inf)  # before the near players appear every near row is a ghost
    ghosts = int((d_pl > 1.0).sum())  # any near-side row that is not on a real near player
    cov = {}
    for k in ("nL", "nR"):
        frames = np.arange(start + 45, N)
        hit = 0
        for fr in frames:
            rows = near[near["frame"] == fr][["x", "y"]].to_numpy(dtype=float)
            hit += int(len(rows) > 0 and np.min(np.linalg.norm(rows - paths[k][fr], axis=1)) < 0.5)
        cov[k] = hit / len(frames)
    ids = near[near["frame"] >= start + 45].groupby("frame")["player_id"].nunique()
    return ghosts, cov, ids


def test_cut_box_bystander_behind_near_baseline_is_never_a_player():
    """A person 4.5 m behind the near baseline (outside the candidate area), only head/shoulders in the
    image, present for the whole clip; the two near players walk on at frame 150."""
    md, paths = _run(np.array([2.4, -4.5]), near_from_frame=150, seed=11)
    ghosts, cov, _ = _near_checks(md, paths, 150)
    assert ghosts == 0, f"{ghosts} player rows on the cut-off bystander"
    assert min(cov.values()) >= 0.9, f"real near players not tracked: {cov}"


def test_static_sideline_person_does_not_take_a_roster_slot():
    """A coach stands still 0.5 m outside the left sideline at the near end for the whole clip while the
    two near players move inside the court from the first frame."""
    md, paths = _run(np.array([-0.5, 3.0]), near_from_frame=0, seed=12)
    ghosts, cov, _ = _near_checks(md, paths, 0)
    assert ghosts == 0, f"{ghosts} player rows on the sideline coach"
    assert min(cov.values()) >= 0.9, f"real near players lost their roster slots: {cov}"


@pytest.fixture(scope="module")
def noisy():
    require("pickleball_analysis", "analyze_detections")
    sc = S.with_noise(S.ALL["crossings"](), person_sigma_px=4.0)
    md = analyzed(sc)
    if md.players is None or len(md.players) == 0:
        pytest.skip("players table empty (M2 not built yet)")
    return sc, md


def test_noise_x2_idf1_and_switches(noisy):
    sc, md = noisy
    assert id_mapping(md, sc)["idf1"] >= 0.95
    sw = me.id_switches(sc.gt.players[["frame", "player_id", "x", "y"]], md.players[["frame", "player_id", "x", "y"]])
    assert sw <= len(sc.gt.rallies) / 10.0


def test_noise_x2_position_and_distance(noisy):
    sc, md = noisy
    mp = id_mapping(md, sc)["mapping"]
    m = me.position_errors(sc.gt.players, md.players, mp)
    assert m["err"].median() <= 0.15
    for pid, gid in mp.items():
        pr = md.players[md.players["player_id"] == pid]
        dist_p = float(np.nansum(pr["speed"].to_numpy(dtype=float)) / sc.fps)
        g = sc.gt.players[sc.gt.players["player_id"] == gid].sort_values("frame")
        dist_g = me.path_length(g[["x", "y"]].to_numpy())
        assert abs(dist_p - dist_g) <= 0.05 * dist_g, (pid, gid, dist_p, dist_g)
