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


# ---- added 2026-11-07 (M2 re-review): LOW club camera + players who start outside the lines ----------------------
LW, LH = 1276, 718
_CAL_NAMES = {
    "outer_tl": (0.0, 13.4112, 0.0), "outer_tr": (6.096, 13.4112, 0.0), "outer_br": (6.096, 0.0, 0.0),
    "outer_bl": (0.0, 0.0, 0.0), "nvz_left_top": (0.0, 8.8392, 0.0), "nvz_right_top": (6.096, 8.8392, 0.0),
    "nvz_left_bottom": (0.0, 4.572, 0.0), "nvz_right_bottom": (6.096, 4.572, 0.0),
    "center_top": (3.048, 13.4112, 0.0), "center_bottom": (3.048, 0.0, 0.0),
    "post_top_left": (-0.3048, 6.7056, 0.9144), "post_top_right": (6.4008, 6.7056, 0.9144),
}  # fmt: skip


def _low_camera(bottom_y: float):
    """own1-like camera (1.48 m high, 3.59 m behind the near baseline, hFOV 72.5°, 1276x718) tilted so that the
    bottom image row meets the ground at Y = bottom_y on the centre column."""
    best = None
    for tz in np.linspace(0.0, 3.0, 301):
        c = make_camera(height=1.48, back=3.59, lateral=0.24, hfov=72.5, image_size=(LW, LH), target=(3.048, 6.7, tz))
        g = c.ground_from_pixel([[LW / 2, LH - 1]])[0]
        if best is None or abs(g[1] - bottom_y) < best[0]:
            best = (abs(g[1] - bottom_y), c)
    return best[1]


def _builder_camera(sim_cam):
    """The club calibrates by clicking points: use the contract API on exact projections of visible points."""
    calib = require("pickleball_analysis.calib", "calibrate_from_points")
    pts = []
    for n, xyz in _CAL_NAMES.items():
        uv = sim_cam.project(np.array([xyz]))[0]
        if sim_cam.in_image(uv[None], margin=5)[0]:
            pts.append({"name": n, "u": float(uv[0]), "v": float(uv[1])})
    return calib.calibrate_from_points(pts, (LW, LH))


def _low_paths(n):
    t = np.arange(n) / FPS
    return {
        "A1": np.c_[4.6 + 0.8 * np.sin(2 * np.pi * t / 7.0), 1.3 + 2.5 * np.sin(2 * np.pi * t / 11.0 + 0.5)],
        "A2": np.c_[1.5 + 0.8 * np.sin(2 * np.pi * t / 6.0 + 1), 1.3 + 2.5 * np.sin(2 * np.pi * t / 13.0 + 2.0)],
        "B1": np.c_[1.5 + 0.8 * np.sin(2 * np.pi * t / 8.0), 11.5 + 1.5 * np.sin(2 * np.pi * t / 9.0)],
        "B2": np.c_[4.6 + 0.8 * np.sin(2 * np.pi * t / 7.5 + 2), 11.5 + 1.5 * np.sin(2 * np.pi * t / 10.0 + 1)],
    }


def _low_box(cam, x, y, rng, Box):
    foot = cam.project(np.array([[x, y, 0.0]]))[0]
    head = cam.project(np.array([[x, y, 1.75]]))[0]
    h = foot[1] - head[1]
    w = 0.4 * h
    nz = rng.normal(0, 2.0, 4)
    x1, y1, x2, y2 = foot[0] - w / 2 + nz[0], head[1] + nz[1], foot[0] + w / 2 + nz[2], foot[1] + nz[3]
    if x2 < 0 or x1 > LW - 1 or y1 > LH - 1:
        return None
    return Box(float(max(0, x1)), float(max(0, y1)), float(min(LW - 1, x2)), float(min(LH - 1, y2)), 0.9)


def _low_run(bottom_y, paths, extra=(), n=1800, seed=0):
    pa = require("pickleball_analysis", "analyze_detections")
    types = require("pickleball_analysis.types", "FrameDetections", "Box")
    sim = _low_camera(bottom_y)
    rng = np.random.default_rng(seed)
    stream = []
    for f in range(n):
        ps = [_low_box(sim, *xy[f], rng, types.Box) for xy in paths.values()]
        ps += [_low_box(sim, *e, rng, types.Box) for e in extra]
        ps = [b for b in ps if b is not None]
        rng.shuffle(ps)
        stream.append(types.FrameDetections(f, f / FPS, None, ps, [], []))
    return pa.analyze_detections(stream, FPS, (LW, LH), camera=_builder_camera(sim)).players


def _identity_owner(df, paths, n):
    """For every output id: which real player it follows (nearest per frame, majority) and median error."""
    out = {}
    for pid, g in df.dropna(subset=["x", "y"]).groupby("player_id"):
        fr = g["frame"].to_numpy(dtype=int)
        xy = g[["x", "y"]].to_numpy(dtype=float)
        d = np.stack([np.linalg.norm(xy - paths[k][fr], axis=1) for k in paths])
        near = np.array(list(paths))[np.argmin(d, axis=0)]
        owner = max(set(near), key=lambda k: int((near == k).sum()))
        out[pid] = {"owner": owner, "share": float(np.mean(near == owner)), "med_err": float(np.median(d.min(axis=0))),
                    "frames": set(fr.tolist())}  # fmt: skip
    return out


@pytest.mark.parametrize("bottom_y", [-0.3, 1.0, 2.0])
def test_low_camera_static_sideline_coach_never_takes_a_slot(bottom_y):
    """Club camera height; near players' feet below the image 25–56 % of the time; a coach stands still 0.5 m
    outside the near right sideline for the whole minute. Both near players must keep an identity."""
    n = 1800
    paths = _low_paths(n)
    df = _low_run(bottom_y, paths, extra=[(6.6, 5.0)], n=n)
    ids = _identity_owner(df, paths, n)
    ghosts = {p: v for p, v in ids.items() if v["med_err"] > 1.0}
    assert not ghosts, (
        f"identity on a non-player: { {p: (round(v['med_err'], 2), len(v['frames'])) for p, v in ghosts.items()} }"
    )
    for k in ("A1", "A2"):
        cov = sum(len(v["frames"]) for v in ids.values() if v["owner"] == k and v["share"] >= 0.9) / n
        assert cov >= 0.9, f"near player {k} covered {cov:.0%} (bottom_y={bottom_y})"


@pytest.mark.parametrize("bottom_y", [-0.3, None])
def test_player_who_starts_outside_the_lines_gets_an_identity_once_he_plays(bottom_y):
    """A near player waits 1.0 m outside the left sideline for 8 s, walks in over 2 s and plays (one unbroken
    detection track). He must be tracked from 1 s after entering the court. bottom_y=None: standard 2.5 m camera."""
    n = 1800
    paths = _low_paths(n)
    p = paths["A2"]
    p[:240] = (-1.0, 2.0)
    p[240:300] = np.linspace((-1.0, 2.0), p[300], 60)
    if bottom_y is None:
        types = require("pickleball_analysis.types", "FrameDetections", "Box")
        pa = require("pickleball_analysis", "analyze_detections")
        cam = make_camera(height=2.5, back=6.0, lateral=0.0, hfov=70, image_size=(W, H))
        rng = np.random.default_rng(5)
        stream = []
        for f in range(n):
            ps = [_box(cam, *xy[f], rng, types.Box) for xy in paths.values()]
            kps = court_kps_px(cam, rng=rng) if f % 30 == 0 else None
            stream.append(types.FrameDetections(f, f / FPS, kps, [b for b in ps if b is not None], [], []))
        df = pa.analyze_detections(stream, FPS, (W, H)).players
    else:
        df = _low_run(bottom_y, paths, n=n)
    ids = _identity_owner(df, paths, n)
    frames = set()
    for v in ids.values():
        if v["owner"] == "A2" and v["share"] >= 0.9:
            frames |= v["frames"]
    need = set(range(330, n))
    cov = len(frames & need) / len(need)
    assert cov >= 0.9, f"player who started outside the lines covered {cov:.0%} after entering"
