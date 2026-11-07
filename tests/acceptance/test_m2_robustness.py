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


def _assert_physical(paths, vmax=8.0):
    """QC self-check: every ground-truth path fed to a scenario is physically possible (no teleport between frames)."""
    for k, v in paths.items():
        v = np.asarray(v, dtype=float)
        step = np.linalg.norm(np.diff(v, axis=0), axis=1) * FPS
        step = step[np.isfinite(step)]
        assert not len(step) or step.max() <= vmax, f"QC scenario error: path {k} moves {step.max():.1f} m/s"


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


# ---------------------------------------------------------------- round 3: end change through a wide lane / the bench
_SHIRTS = {  # BGR (shirt, shorts): white/black, black/black, red/black, blue/white
    "nL": ((235, 235, 235), (25, 25, 25)),
    "nR": ((25, 25, 25), (25, 25, 25)),
    "fL": ((40, 40, 210), (25, 25, 25)),
    "fR": ((200, 90, 30), (235, 235, 235)),
}


def _descriptors(rng, n_var=6):
    """A few appearance descriptors per player, made with the product's own descriptor on a rendered person
    (solid shirt / shorts + pixel noise) — what the video pipeline would hand the tracker."""
    app = require("pickleball_analysis.track.appearance", "person_descriptor")
    types = require("pickleball_analysis.types", "Box")
    out = {}
    for k, (shirt, shorts) in _SHIRTS.items():
        vs = []
        for _ in range(n_var):
            img = np.full((500, 200, 3), (90, 120, 60), np.float64)  # green court behind
            img[90:240, 50:150] = shirt
            img[240:330, 50:150] = shorts
            img = np.clip(img + rng.normal(0, 8, img.shape), 0, 255).astype(np.uint8)
            vs.append(app.person_descriptor(img, types.Box(0, 0, 200, 500, 0.9)))
        out[k] = vs
    return out


def _overlap(b, others):
    a = max((b.x2 - b.x1) * (b.y2 - b.y1), 1.0)
    m = 0.0
    for o in others:
        w = min(b.x2, o.x2) - max(b.x1, o.x1)
        h = min(b.y2, o.y2) - max(b.y1, o.y1)
        if w > 0 and h > 0:
            m = max(m, w * h / a)
    return m


def _end_change_paths(lane_a, lane_b, bench, g=1800, gap=540):
    """Game 1 (g frames) in the halves, an 18 s end change round the LEFT post (team A on lane_a, team B on
    lane_b; with `bench`, team B first stands 6 s at (bench, NET_Y + 1)), game 2 (g frames) at the other ends."""
    t = np.arange(g) / FPS
    p1 = _player_paths(t)
    end = {"nL": p1["fL"], "nR": p1["fR"], "fL": p1["nL"], "fR": p1["nR"]}  # game-2 path of each person
    out = {}
    for k in p1:
        lane = lane_a if k.startswith("n") else lane_b
        a = p1[k][-1]
        b = end[k][0]
        legs = [a, (lane, a[1])]
        if bench is not None and k.startswith("f"):
            legs += [(bench, NET_Y + 1.0), (bench, NET_Y + 1.0)]
        legs += [(lane, b[1]), b]
        # walking speeds <= 1.6 m/s; with the bench: 3 s to the lane, 3 s to the bench, 4 s there, 4 + 4 s back
        durs = [90, 90, 120, 120, 120] if (bench is not None and k.startswith("f")) else [120, 240, 120]
        walk = np.vstack(
            [
                np.linspace(p, q, d, endpoint=False)
                for (p, q), d in zip(zip(legs[:-1], legs[1:], strict=True), durs, strict=True)
            ]
        )
        hold = np.repeat(np.asarray(b, float)[None], gap - len(walk), axis=0)
        out[k] = np.vstack([p1[k], walk, hold, end[k]])
    return out


def _end_change_run(paths, seed=7):
    _assert_physical(paths)
    pa = require("pickleball_analysis", "analyze_detections")
    types = require("pickleball_analysis.types", "FrameDetections", "Box")
    cam = make_camera(height=2.5, back=6.0, lateral=0.0, hfov=70, image_size=(W, H))
    rng = np.random.default_rng(seed)
    desc = _descriptors(rng)
    n = len(next(iter(paths.values())))
    stream = []
    for f in range(n):
        boxes, keys = [], []
        for k, p in paths.items():
            b = _box(cam, p[f, 0], p[f, 1], rng, types.Box)
            if b is not None:
                boxes.append(b)
                keys.append(k)
        app = []
        for i, (b, k) in enumerate(zip(boxes, keys, strict=True)):
            app.append(None if _overlap(b, boxes[:i] + boxes[i + 1 :]) > 0.25 else desc[k][rng.integers(len(desc[k]))])
        kps = court_kps_px(cam, rng=rng) if f % 30 == 0 else None
        stream.append(types.FrameDetections(f, f / FPS, kps, boxes, [], [], appearance=app))
    return pa.analyze_detections(stream, FPS, (W, H)).players


@pytest.mark.parametrize(
    "lane_a,lane_b,bench",
    [(-0.75, -1.75, None), (-1.75, -1.35, None), (-1.0, -2.6, None), (-0.75, -1.35, -3.0)],
    ids=["lanes-0.75/-1.75", "lanes-1.75/-1.35", "lanes-1.0/-2.6", "teamB-via-bench-3m"],
)
def test_end_change_through_a_wide_lane_or_the_bench_keeps_every_identity(lane_a, lane_b, bench):
    """Players change ends walking round the left post; some walk wider than the candidate area or stop at the
    bench 3 m off the sideline. Appearance descriptors are available (distinct shirts). In game 2 every player
    must be followed by the SAME id he had in game 1 for >= 90 % of the game-2 frames."""
    g, gap = 1800, 540
    paths = _end_change_paths(lane_a, lane_b, bench, g, gap)
    df = _end_change_run(paths)
    n = 2 * g + gap
    ids = _identity_owner(df, paths, n)
    g1 = {}
    for pid, v in ids.items():
        fr = np.array(sorted(v["frames"]))
        if (fr < g).sum() > 0.5 * g and v["share"] >= 0.9:
            g1[v["owner"]] = pid
    assert sorted(g1) == sorted(paths), f"game 1 not tracked cleanly: {g1}"
    pl = df.dropna(subset=["x", "y"])
    for k, pid in g1.items():
        rows = pl[(pl["player_id"] == pid) & (pl["frame"] >= g + gap)]
        fr = rows["frame"].to_numpy(dtype=int)
        d = np.linalg.norm(rows[["x", "y"]].to_numpy(dtype=float) - paths[k][fr], axis=1)
        cov = int((d < 0.5).sum()) / g
        assert cov >= 0.9, f"{k} ({pid} in game 1) followed by {pid} in {cov:.0%} of game 2"


# ---------------------------------------------------------------- round 3: non-players that must never hold a slot
def _ball_boxes(cam, t, Box, rally=(8.0, 4.0)):
    """A ball crossing the court once a second each way during `rally[0]` s, then `rally[1]` s dead (so the
    product detects rallies, as on real footage)."""
    per = rally[0] + rally[1]
    if (t % per) >= rally[0]:
        return []
    ph = (t % 2.0) / 2.0
    y = 2.0 + 9.4 * (ph * 2 if ph < 0.5 else 2 - ph * 2)
    z = 0.3 + 2.0 * np.sin(np.pi * ((ph * 2) % 1.0))
    c = cam.project(np.array([[3.0, y, z]]))[0]
    return [Box(c[0] - 5, c[1] - 5, c[0] + 5, c[1] + 5, 0.8)]


def _people_run(paths, balls: bool, seed=3):
    """paths: name -> (n, 2), NaN rows = not in view. Standard 2.5 m camera, court kps every 30 frames."""
    _assert_physical(paths)
    pa = require("pickleball_analysis", "analyze_detections")
    types = require("pickleball_analysis.types", "FrameDetections", "Box")
    cam = make_camera(height=2.5, back=6.0, lateral=0.0, hfov=70, image_size=(W, H))
    rng = np.random.default_rng(seed)
    n = len(next(iter(paths.values())))
    stream = []
    for f in range(n):
        ps = []
        for p in paths.values():
            if np.isfinite(p[f]).all():
                b = _box(cam, p[f, 0], p[f, 1], rng, types.Box)
                if b is not None:
                    ps.append(b)
        bl = _ball_boxes(cam, f / FPS, types.Box) if balls else []
        kps = court_kps_px(cam, rng=rng) if f % 30 == 0 else None
        stream.append(types.FrameDetections(f, f / FPS, kps, ps, bl, []))
    return pa.analyze_detections(stream, FPS, (W, H)).players


def _cover(df, path, frames, tol=0.5):
    """Share of `frames` with an output row within tol of `path`, and {player_id: frames} of those rows."""
    pl = df.dropna(subset=["x", "y"])
    by = {f: g for f, g in pl.groupby("frame")}
    hit, ids = 0, {}
    for f in frames:
        g = by.get(f)
        if g is None or not np.isfinite(path[f]).all():
            continue
        d = np.linalg.norm(g[["x", "y"]].to_numpy(dtype=float) - path[f], axis=1)
        if d.min() < tol:
            hit += 1
            pid = g["player_id"].to_numpy()[int(np.argmin(d))]
            ids[pid] = ids.get(pid, 0) + 1
    return hit / len(frames), ids


@pytest.mark.parametrize("balls", [False, True], ids=["no-ball", "with-rallies"])
@pytest.mark.parametrize("spot", [(6.6, 3.0), (1.0, -1.5)], ids=["sideline-0.5m", "behind-baseline-1.5m"])
def test_static_person_next_to_the_court_never_takes_a_late_players_slot(spot, balls):
    """Session starts with 3 players (far pair + near nL, drilling); someone stands still next to the court for all
    3 minutes (coach at the sideline / ball-picker or next-game player behind the baseline); the 4th player walks
    on at 60 s and plays 2 minutes. Rallies are detected in the with-rallies variant (a ball is in play)."""
    n = 5400
    p = _player_paths(np.arange(n) / FPS)
    nr = p["nR"].copy()
    nr[:1800] = np.nan
    nr[1800:1860] = np.linspace((5.0, -2.0), p["nR"][1860], 60)
    p["nR"] = nr
    still = np.tile([spot], (n, 1)) + np.random.default_rng(0).normal(0, 0.02, (n, 2))
    df = _people_run({**p, "still": still}, balls)
    c_still, ids_still = _cover(df, still, range(n))
    assert c_still <= 0.02, f"static non-player at {spot} holds {ids_still}"
    c, ids = _cover(df, nr, range(1890, n))
    assert c >= 0.9, f"late 4th player covered {c:.0%} ({ids})"


def test_warm_up_coach_who_leaves_does_not_keep_the_slot_or_pass_his_id_on():
    """Session start: a coach drills with nL in the right court; partner nR walks on at 10 s while the coach is
    still there; the coach walks off past the left sideline at 20-26 s; the game runs to 120 s. nR must be tracked
    from 14 s, and no id may follow the coach for a while and then nR (each id >= 95 % one person)."""
    n = 3600
    t = np.arange(n) / FPS
    p = _player_paths(t)
    nr = p["nR"].copy()
    nr[:300] = np.nan
    nr[300:360] = np.linspace((7.5, 3.0), p["nR"][360], 60)
    p["nR"] = nr
    coach = np.full((n, 2), np.nan)
    coach[:600] = np.c_[4.5 + 0.8 * np.sin(2 * np.pi * t[:600] / 4.5), 2.5 + 0.6 * np.sin(2 * np.pi * t[:600] / 5.0)]
    coach[600:780] = np.linspace(coach[599], (-4.0, 4.0), 180)
    people = {**p, "coach": coach}
    df = _people_run(people, balls=False)
    c, ids = _cover(df, nr, range(420, n))
    assert c >= 0.9, f"nR covered {c:.0%} from 14 s ({ids})"
    pl = df.dropna(subset=["x", "y"])
    for pid, g in pl.groupby("player_id"):
        fr = g["frame"].to_numpy(dtype=int)
        xy = g[["x", "y"]].to_numpy(dtype=float)
        d = np.stack([np.where(np.isfinite(v[fr]).all(axis=1), np.linalg.norm(xy - v[fr], axis=1), np.inf)
                      for v in people.values()])  # fmt: skip
        who = np.array(list(people))[np.argmin(d, axis=0)]
        top = max(set(who), key=lambda k: int((who == k).sum()))
        share = float(np.mean(who == top))
        assert share >= 0.95, f"{pid} follows {top} only {share:.0%}: { {k: int((who == k).sum()) for k in set(who)} }"


# ---------------------------------------------------------------- round 4: held-out cases (2026-11-07)
def _ids_per_game(paths, seed, g=1800, gap=540):
    """Run the end-change scenario; return ({person: game-1 id}, {person: share of game-2 frames followed by it})."""
    df = _end_change_run(paths, seed=seed)
    ids = _identity_owner(df, paths, 2 * g + gap)
    g1 = {}
    for pid, v in ids.items():
        fr = np.array(sorted(v["frames"]))
        if (fr < g).sum() > 0.5 * g and v["share"] >= 0.9:
            g1[v["owner"]] = pid
    pl = df.dropna(subset=["x", "y"])
    g2 = {}
    for k, pid in g1.items():
        rows = pl[(pl["player_id"] == pid) & (pl["frame"] >= g + gap)]
        fr = rows["frame"].to_numpy(dtype=int)
        d = np.linalg.norm(rows[["x", "y"]].to_numpy(dtype=float) - paths[k][fr], axis=1)
        g2[k] = int((d < 0.5).sum()) / g
    return g1, g2


@pytest.mark.parametrize(
    "lane,seed",
    [(-0.75, 7), (-1.0, 21), (-1.3, 21), (-1.75, 21), (-1.75, 3)],
    ids=["lane-0.75-s7", "lane-1.0-s21", "lane-1.3-s21", "lane-1.75-s21", "lane-1.75-s3"],
)
def test_end_change_with_both_teams_on_the_same_lane_keeps_every_identity(lane, seed):
    """Both teams walk round the left post on the SAME lane and pass each other on it (boxes overlap; no appearance
    while they do; distinct shirts otherwise). Every player must be tracked in game 1 (>= 50 % of the frames, one id
    >= 90 % one person) and keep that id for >= 90 % of game 2. Several noise seeds: the result must not depend on
    them."""
    paths = _end_change_paths(lane, lane, None)
    g1, g2 = _ids_per_game(paths, seed)
    assert sorted(g1) == sorted(paths), f"game 1 not tracked cleanly: {g1}"
    bad = {k: f"{v:.0%}" for k, v in g2.items() if v < 0.9}
    assert not bad, f"game 2 followed by the game-1 id only in {bad}"


def _pacing(spot, axis, amp, period, n):
    t = np.arange(n) / FPS
    p = np.tile([spot], (n, 1)) + np.random.default_rng(0).normal(0, 0.02, (n, 2))
    p[:, axis] += amp * np.sin(2 * np.pi * t / period)
    return p


@pytest.mark.parametrize("balls", [False, True], ids=["no-ball", "with-rallies"])
@pytest.mark.parametrize(
    "who",
    ["static-sideline-0.3m", "pacing-behind-baseline-1.5m"],
)
def test_non_player_close_to_the_court_never_beats_a_late_player_who_plays(who, balls):
    """As the round-3 static-person test, with (a) someone standing still 0.3 m outside the right sideline and (b) a
    coach / ball-picker walking 3 m back and forth 1.5 m behind the near baseline for all 3 minutes (never inside the
    lines). The 4th player walks on at 60 s and plays in the court: he must be tracked (>= 90 % from 63 s) and the
    non-player may hold an id in <= 2 % of the frames."""
    n = 5400
    p = _player_paths(np.arange(n) / FPS)
    nr = p["nR"].copy()
    nr[:1800] = np.nan
    nr[1800:1860] = np.linspace((5.0, -2.0), p["nR"][1860], 60)
    p["nR"] = nr
    if who == "static-sideline-0.3m":
        other = _pacing((6.4, 3.0), 1, 0.0, 6.0, n)
    else:
        other = _pacing((3.0, -1.5), 0, 1.5, 6.0, n)
    df = _people_run({**p, "other": other}, balls)
    c_o, ids_o = _cover(df, other, range(n))
    c, ids = _cover(df, nr, range(1890, n))
    assert c >= 0.9 and c_o <= 0.02, f"4th player covered {c:.0%} ({ids}); non-player holds {c_o:.1%} {ids_o}"


def test_player_hidden_behind_a_static_bystander_gets_his_own_id_back():
    """A coach stands still 0.5 m outside the near right sideline for 90 s. At 30 s nR chases a wide ball to 0.35 m
    from him and is not detected while they overlap (~1 s), then runs back and plays on. nR must keep being tracked
    after he is back (>= 90 % from 35 s) and the coach may hold an id in <= 2 % of the frames."""
    n = 2700
    p = _player_paths(np.arange(n) / FPS)
    nr = p["nR"].copy()
    nr[900:960] = np.linspace(nr[900], (6.25, 3.0), 60)
    nr[960:975] = (6.25, 3.0)
    nr[975:1035] = np.linspace((6.25, 3.0), p["nR"][1035], 60)
    coach = _pacing((6.6, 3.0), 1, 0.0, 6.0, n)
    seen = nr.copy()
    seen[np.linalg.norm(nr - coach, axis=1) < 0.6] = np.nan  # hidden behind the coach
    df = _people_run({**p, "nR": seen, "coach": coach}, balls=False)
    c, ids = _cover(df, nr, range(1050, n))
    c_c, ids_c = _cover(df, coach, range(n))
    assert c >= 0.9 and c_c <= 0.02, f"nR after his return {c:.0%} ({ids}); coach holds {c_c:.1%} {ids_c}"


def test_player_back_from_a_drink_break_is_not_replaced_by_a_pacing_coach():
    """Rallies are played for 150 s. A coach walks up and down 0.5 m outside the near left sideline the whole time
    (never in the court). nR walks off to the right at 60 s, is away 37 s and walks back at 100 s. nR must be tracked
    before (>= 90 % of 0-60 s) and after his break (>= 90 % from 104 s); the coach may hold an id in <= 2 %."""
    n = 4500
    t = np.arange(n) / FPS
    p = _player_paths(t)
    nr = p["nR"].copy()
    nr[1800:1890] = np.linspace(p["nR"][1800], (8.5, 3.0), 90)
    nr[1890:3000] = np.nan
    nr[3000:3090] = np.linspace((8.5, 3.0), p["nR"][3090], 90)
    p["nR"] = nr
    coach = np.c_[np.full(n, -0.5), 3.5 + 2.5 * np.sin(2 * np.pi * t / 20.0)]
    df = _people_run({**p, "coach": coach}, balls=True)
    c0, ids0 = _cover(df, nr, range(0, 1800))
    c1, ids1 = _cover(df, nr, range(3120, n))
    c_c, ids_c = _cover(df, coach, range(n))
    assert c0 >= 0.9 and c1 >= 0.9 and c_c <= 0.02, (
        f"nR before {c0:.0%} {ids0}, after {c1:.0%} {ids1}; coach holds {c_c:.1%} {ids_c}"
    )


@pytest.mark.parametrize("coach_first", [True, False], ids=["coach-box-first", "coach-box-last"])
def test_moving_coach_behind_the_baseline_is_never_a_player_whatever_the_box_order(coach_first):
    """All 4 players play 120 s with rallies; a coach walks around 1-1.5 m behind the near baseline the whole time and
    never steps into the court. The detector's box order carries no meaning: in both orders every player is tracked
    (>= 90 % from 5 s) and the coach may hold an id in <= 2 % of the frames."""
    n = 3600
    t = np.arange(n) / FPS
    p = _player_paths(t)
    coach = np.c_[3.0 + 2.0 * np.sin(2 * np.pi * t / 12.0), -1.2 + 0.3 * np.sin(2 * np.pi * t / 7.0)]
    people = {"coach": coach, **p} if coach_first else {**p, "coach": coach}
    df = _people_run(people, balls=True)
    cov = {k: _cover(df, v, range(150, n)) for k, v in p.items()}
    c_c, ids_c = _cover(df, coach, range(n))
    bad = {k: f"{c:.0%} {ids}" for k, (c, ids) in cov.items() if c < 0.9}
    assert not bad and c_c <= 0.02, f"players under 90 %: {bad}; coach holds {c_c:.1%} {ids_c}"


# ---------------------------------------------------------------------------------------------------------------------
# Round 5 (2026-11-07): held-out cases from the round-5 QC review of the round-4 fixes.

_COLOURS = {  # BGR (shirt, shorts)
    "white": ((235, 235, 235), (25, 25, 25)),
    "black": ((25, 25, 25), (25, 25, 25)),
    "red": ((40, 40, 210), (25, 25, 25)),
    "blue": ((200, 90, 30), (235, 235, 235)),
    "grey": ((128, 128, 128), (60, 60, 60)),
}


def _shirt_run(paths, shirts, seed=7):
    """paths: name -> (n, 2) (NaN = not in view); shirts: name -> _COLOURS key. Standard 2.5 m camera; descriptors
    made with the product's own person_descriptor (none while a box overlaps another)."""
    _assert_physical(paths)
    pa = require("pickleball_analysis", "analyze_detections")
    types = require("pickleball_analysis.types", "FrameDetections", "Box")
    app = require("pickleball_analysis.track.appearance", "person_descriptor")
    cam = make_camera(height=2.5, back=6.0, lateral=0.0, hfov=70, image_size=(W, H))
    rng = np.random.default_rng(seed)
    desc = {}
    for c in set(shirts.values()):
        shirt, shorts = _COLOURS[c]
        vs = []
        for _ in range(6):
            img = np.full((500, 200, 3), (90, 120, 60), np.float64)
            img[90:240, 50:150] = shirt
            img[240:330, 50:150] = shorts
            img = np.clip(img + rng.normal(0, 8, img.shape), 0, 255).astype(np.uint8)
            vs.append(app.person_descriptor(img, types.Box(0, 0, 200, 500, 0.9)))
        desc[c] = vs
    n = len(next(iter(paths.values())))
    stream = []
    for f in range(n):
        boxes, keys = [], []
        for k, p in paths.items():
            if np.isfinite(p[f]).all():
                b = _box(cam, p[f, 0], p[f, 1], rng, types.Box)
                if b is not None:
                    boxes.append(b)
                    keys.append(k)
        apps = []
        for i, (b, k) in enumerate(zip(boxes, keys, strict=True)):
            d = desc[shirts[k]]
            apps.append(None if _overlap(b, boxes[:i] + boxes[i + 1 :]) > 0.25 else d[rng.integers(len(d))])
        kps = court_kps_px(cam, rng=rng) if f % 30 == 0 else None
        stream.append(types.FrameDetections(f, f / FPS, kps, boxes, [], [], appearance=apps))
    return pa.analyze_detections(stream, FPS, (W, H)).players


def _purity(df, people):
    """{player_id: (person it follows most, share of its rows)}; a row belongs to the nearest person in view."""
    pl = df.dropna(subset=["x", "y"])
    out = {}
    names = np.array(list(people))
    for pid, g in pl.groupby("player_id"):
        fr = g["frame"].to_numpy(dtype=int)
        xy = g[["x", "y"]].to_numpy(dtype=float)
        d = np.stack(
            [
                np.where(np.isfinite(v[fr]).all(axis=1), np.linalg.norm(xy - v[fr], axis=1), np.inf)
                for v in people.values()
            ]
        )
        who = names[np.argmin(d, axis=0)]
        top = max(set(who), key=lambda k: int((who == k).sum()))
        out[pid] = (str(top), float(np.mean(who == top)))
    return out


@pytest.mark.parametrize("far_y", [14.0, 13.8], ids=["0.6m-behind", "0.4m-behind"])
def test_drill_from_behind_the_far_baseline_tracks_all_four(far_y):
    """A 60 s drive/volley drill with rallies and only these 4 people on and around the court: the near pair volleys
    at the kitchen line, the far pair hits drives from just behind their baseline (moving 1 m sideways, +-0.3 m in
    depth, never more than 0.9 m behind it). Nobody else competes for a slot: all 4 are players and every one must be
    tracked (>= 90 % from 5 s). Telling a player from a coach must not rest on a hard position threshold alone."""
    n = 1800
    t = np.arange(n) / FPS
    p = {
        "nL": np.c_[1.5 + 0.8 * np.sin(2 * np.pi * t / 4.0), 4.0 + 0.3 * np.sin(2 * np.pi * t / 5.0 + 1)],
        "nR": np.c_[4.5 + 0.8 * np.sin(2 * np.pi * t / 4.5 + 2), 4.0 + 0.3 * np.sin(2 * np.pi * t / 5.5)],
        "fL": np.c_[1.5 + 1.0 * np.sin(2 * np.pi * t / 4.2 + 3), far_y + 0.3 * np.sin(2 * np.pi * t / 5.2)],
        "fR": np.c_[4.5 + 1.0 * np.sin(2 * np.pi * t / 4.8 + 1), far_y + 0.3 * np.sin(2 * np.pi * t / 5.8 + 2)],
    }
    df = _people_run(p, balls=True)
    cov = {k: _cover(df, v, range(150, n)) for k, v in p.items()}
    bad = {k: f"{c:.0%} {ids}" for k, (c, ids) in cov.items() if c < 0.9}
    assert not bad, f"players under 90 %: {bad}"


@pytest.mark.parametrize("case", ["coach-leaves-as-player-arrives", "substitute"])
def test_two_people_seen_apart_at_the_same_time_never_share_an_id(case):
    """Same shirt colour, two different people, both in view at the same moment for >= 1 s in different places:
    (a) a warm-up coach (black) drills 0-20 s and walks off past the right sideline 20-24 s while nR (black) walks on
    from 22.5 s; (b) nR (black) walks off at 60-64 s while a substitute (black) walks on from 62.5 s and plays on.
    One person cannot be in two places at once: every id must follow one person (>= 95 % of its rows), and the
    player who plays on is tracked (>= 90 %)."""
    t = np.arange(2700 if case.startswith("coach") else 3600) / FPS
    n = len(t)
    p = _player_paths(t)
    shirts = {"nL": "white", "nR": "black", "fL": "red", "fR": "blue"}
    if case.startswith("coach"):
        nr = p["nR"].copy()
        nr[:675] = np.nan
        nr[675:735] = np.linspace((7.5, 3.0), p["nR"][735], 60)
        p["nR"] = nr
        other = np.full((n, 2), np.nan)
        other[:600] = np.c_[
            4.5 + 0.8 * np.sin(2 * np.pi * t[:600] / 4.5), 2.5 + 0.6 * np.sin(2 * np.pi * t[:600] / 5.0)
        ]
        other[600:720] = np.linspace(other[599], (8.5, 1.5), 120)
        plays, frames = nr, range(780, n)
    else:
        nr = p["nR"].copy()
        nr[1800:1920] = np.linspace(p["nR"][1800], (8.5, 1.5), 120)
        nr[1920:] = np.nan
        p["nR"] = nr
        other = np.full((n, 2), np.nan)
        ph = _player_paths(t + 3.0)["nR"]
        other[1875:1935] = np.linspace((7.5, 2.0), ph[1935], 60)
        other[1935:] = ph[1935:]
        plays, frames = other, range(1980, n)
    people = {**p, "other": other}
    df = _shirt_run(people, {**shirts, "other": "black"})
    mixed = {pid: f"{who} {s:.0%}" for pid, (who, s) in _purity(df, people).items() if s < 0.95}
    c, ids = _cover(df, plays, frames)
    assert not mixed and c >= 0.9, f"ids mixing two people: {mixed}; the player who plays on covered {c:.0%} {ids}"
    if not case.startswith("coach"):  # SPEC §5.4: a substitute gets his own id; the substituted player keeps his rows
        c0, ids0 = _cover(df, nr, range(0, 1800))
        assert c0 >= 0.9 and set(ids0).isdisjoint(ids), f"nR 0-60 s {c0:.0%} {ids0}; substitute {ids}"


@pytest.mark.parametrize("dist", [0.4, 0.6], ids=["0.4m", "0.6m"])
def test_player_who_talks_to_a_coach_and_is_briefly_hidden_keeps_his_id(dist):
    """A coach stands still 0.5 m outside the near right sideline for 90 s. At 30 s nR walks over, stands beside him
    (`dist` m, both visible) talking for 3 s, steps behind him (not detected for 1.5 s), then walks back and plays on.
    While nR is hidden the detector fires once for 0.2 s behind the far baseline (a false box / ball-picker). Two
    people seen side by side are not one person: nR must be tracked after his return (>= 90 % from 41 s) and the coach
    may hold an id in <= 2 % of the frames after it."""
    n = 2700
    p = _player_paths(np.arange(n) / FPS)
    nr = p["nR"].copy()
    coach = _pacing((6.6, 3.0), 1, 0.0, 6.0, n)
    side, behind = (6.6, 3.0 + dist), (6.6, 3.45)
    nr[900:960] = np.linspace(p["nR"][900], side, 60)
    nr[960:1050] = side
    nr[1050:1095] = np.linspace(side, behind, 45)
    nr[1095:1140] = behind
    nr[1140:1200] = np.linspace(behind, p["nR"][1200], 60)
    seen = nr.copy()
    seen[1050:1140] = np.nan
    flicker = np.full((n, 2), np.nan)
    flicker[1100:1106] = (3.0, 15.5)
    df = _people_run({**p, "nR": seen, "coach": coach, "flicker": flicker}, balls=False)
    c, ids = _cover(df, nr, range(1230, n))
    c_c, ids_c = _cover(df, coach, range(1230, n))
    assert c >= 0.9 and c_c <= 0.02, f"nR after his return {c:.0%} ({ids}); coach holds {c_c:.1%} {ids_c}"


@pytest.mark.parametrize("spot", [(6.5, 3.0), (1.0, -1.5)], ids=["beside-sideline", "behind-baseline"])
def test_warm_up_coach_who_stays_to_watch_does_not_keep_the_slot(spot):
    """As the warm-up coach test, but after drilling with nL (0-20 s) the coach walks to `spot` next to the court and
    stands watching for the rest of the 120 s instead of leaving; nR walks on at 10 s and plays to the end. From 40 s
    (16 s after the coach stopped playing) nR must be tracked (>= 90 %) and the coach may hold an id in <= 2 %."""
    n = 3600
    t = np.arange(n) / FPS
    p = _player_paths(t)
    nr = p["nR"].copy()
    nr[:300] = np.nan
    nr[300:360] = np.linspace((7.5, 3.0), p["nR"][360], 60)
    p["nR"] = nr
    coach = np.full((n, 2), np.nan)
    coach[:600] = np.c_[4.5 + 0.8 * np.sin(2 * np.pi * t[:600] / 4.5), 2.5 + 0.6 * np.sin(2 * np.pi * t[:600] / 5.0)]
    coach[600:720] = np.linspace(coach[599], spot, 120)
    coach[720:] = (
        np.asarray(spot) + np.c_[0.05 * np.sin(2 * np.pi * t[720:] / 7.0), 0.1 * np.sin(2 * np.pi * t[720:] / 9.0)]
    )
    df = _people_run({**p, "coach": coach}, balls=False)
    c, ids = _cover(df, nr, range(1200, n))
    c_c, ids_c = _cover(df, coach, range(1200, n))
    assert c >= 0.9 and c_c <= 0.02, f"nR from 40 s {c:.0%} ({ids}); coach holds {c_c:.1%} {ids_c}"


def test_track_does_not_jump_across_the_net_to_someone_who_appears_at_the_post():
    """At 30 s nL walks out beside the left post for a ball and is not detected for 1 s while he bends down; meanwhile
    a ball-picker walks in from between the courts on the OTHER side of the net to (-1.0, 7.3), waits 3 s and walks
    back out. nL keeps his id for the whole session (>= 90 % of 0-30 s and from 36 s); the ball-picker never gets
    one (<= 2 %)."""
    n = 2700
    p = _player_paths(np.arange(n) / FPS)
    nl = p["nL"].copy()
    spot = (-0.6, 6.3)
    nl[900:960] = np.linspace(p["nL"][900], spot, 60)
    nl[960:1000] = spot
    nl[1000:1060] = np.linspace(spot, p["nL"][1060], 60)
    seen = nl.copy()
    seen[960:990] = np.nan
    w = np.full((n, 2), np.nan)
    w[930:990] = np.linspace((-3.0, 7.3), (-1.0, 7.3), 60)
    w[990:1080] = (-1.0, 7.3)
    w[1080:1140] = np.linspace((-1.0, 7.3), (-3.0, 7.3), 60)
    df = _people_run({**p, "nL": seen, "walker": w}, balls=False)
    c0, ids0 = _cover(df, nl, range(0, 900))
    c1, ids1 = _cover(df, nl, range(1080, n))
    c_w, ids_w = _cover(df, w, range(n))
    assert c0 >= 0.9 and c1 >= 0.9 and c_w <= 0.02, (
        f"nL 0-30 s {c0:.0%} {ids0}, from 36 s {c1:.0%} {ids1}; ball-picker holds {c_w:.1%} {ids_w}"
    )


# ---------------------------------------------------------------------------------------------------------------------
# Round 6 (2026-11-07): held-out cases from the round-6 QC review of the round-5 fixes.


@pytest.mark.parametrize("appearance", [True, False], ids=["same-shirt", "no-appearance"])
@pytest.mark.parametrize("overlap_s", [0.5, 1.0], ids=["0.5s-together", "1.0s-together"])
def test_coach_walking_off_as_the_player_walks_on_never_hands_him_his_id(overlap_s, appearance):
    """A warm-up coach drills with nL 0-20 s and walks off past the right sideline (20-24 s, to (8.5, 1.0)); nR walks
    on from (7.5, 4.0) `overlap_s` before the coach has gone, so both are in view at the same time ~2.5 m apart. With
    the same shirt (or no descriptors at all) one person still cannot be in two places at once: every id follows one
    person (>= 95 % of its rows) and nR is tracked (>= 90 % from 4 s after he walked on)."""
    n = 2700
    t = np.arange(n) / FPS
    p = _player_paths(t)
    start = int((24.0 - overlap_s) * FPS)
    nr = p["nR"].copy()
    nr[:start] = np.nan
    nr[start : start + 60] = np.linspace((7.5, 4.0), p["nR"][start + 60], 60)
    p["nR"] = nr
    coach = np.full((n, 2), np.nan)
    coach[:600] = np.c_[4.5 + 0.8 * np.sin(2 * np.pi * t[:600] / 4.5), 2.5 + 0.6 * np.sin(2 * np.pi * t[:600] / 5.0)]
    coach[600:720] = np.linspace(coach[599], (8.5, 1.0), 120)
    people = {**p, "coach": coach}
    if appearance:
        df = _shirt_run(people, {"nL": "white", "nR": "black", "fL": "red", "fR": "blue", "coach": "black"})
    else:
        df = _people_run(people, balls=False)
    mixed = {pid: f"{who} {s:.0%}" for pid, (who, s) in _purity(df, people).items() if s < 0.95}
    c, ids = _cover(df, nr, range(start + 120, n))
    assert not mixed and c >= 0.9, f"ids mixing two people: {mixed}; nR covered {c:.0%} {ids}"


def _scene_run(paths, shirts=None, miss=None, balls=False, seed=7):
    """paths: name -> (n, 2) (NaN = not in view); shirts: name -> _COLOURS key (None: no descriptors at all);
    miss: name -> (n,) bool, frames where the detector misses that person. Standard 2.5 m camera."""
    _assert_physical(paths)
    pa = require("pickleball_analysis", "analyze_detections")
    types = require("pickleball_analysis.types", "FrameDetections", "Box")
    app = require("pickleball_analysis.track.appearance", "person_descriptor")
    cam = make_camera(height=2.5, back=6.0, lateral=0.0, hfov=70, image_size=(W, H))
    rng = np.random.default_rng(seed)
    desc = None
    if shirts:
        desc = {}
        for c in sorted(set(shirts.values())):
            shirt, shorts = _COLOURS[c]
            vs = []
            for _ in range(6):
                img = np.full((500, 200, 3), (90, 120, 60), np.float64)
                img[90:240, 50:150] = shirt
                img[240:330, 50:150] = shorts
                img = np.clip(img + rng.normal(0, 8, img.shape), 0, 255).astype(np.uint8)
                vs.append(app.person_descriptor(img, types.Box(0, 0, 200, 500, 0.9)))
            desc[c] = vs
    n = len(next(iter(paths.values())))
    stream = []
    for f in range(n):
        boxes, keys = [], []
        for k, p in paths.items():
            if not np.isfinite(p[f]).all():
                continue
            b = _box(cam, p[f, 0], p[f, 1], rng, types.Box)
            if b is not None and not (miss and k in miss and miss[k][f]):
                boxes.append(b)
                keys.append(k)
        kw = {}
        if desc is not None:
            kw["appearance"] = [
                None if _overlap(b, boxes[:i] + boxes[i + 1 :]) > 0.25 else desc[shirts[k]][rng.integers(6)]
                for i, (b, k) in enumerate(zip(boxes, keys, strict=True))
            ]
        bl = _ball_boxes(cam, f / FPS, types.Box) if balls else []
        kps = court_kps_px(cam, rng=rng) if f % 30 == 0 else None
        stream.append(types.FrameDetections(f, f / FPS, kps, boxes, bl, [], **kw))
    return pa.analyze_detections(stream, FPS, (W, H)).players


def _lin(a, b, k):
    return np.linspace(np.asarray(a, float), np.asarray(b, float), k, endpoint=False)


_DISTINCT = {"nL": "white", "nR": "black", "fL": "red", "fR": "blue"}


def test_player_fetching_a_ball_while_the_coach_demonstrates_keeps_his_id():
    """120 s game, distinct shirts; a coach (grey) stands 0.8 m outside the near right sideline. At 40 s nR walks to
    the back fence (5, -3) and searches for a ball 14 s; meanwhile (45-53 s) the coach steps into the near right court
    to shadow strokes for nL, then goes back to his spot; nR walks back and plays on. The detector also gives a
    stray 0.2 s box behind the far baseline every 2 s (real detectors keep starting tracklets). nR keeps being
    tracked after his return (>= 90 % of 60-120 s) and the coach may hold an id in <= 2 % of the frames."""
    n = 3600
    t = np.arange(n) / FPS
    p = _player_paths(t)
    nr = p["nR"].copy()
    far = (5.0, -3.0)
    nr[1200:1290] = _lin(p["nR"][1200], far, 90)
    k = 1710 - 1290
    nr[1290:1710] = (
        np.asarray(far) + np.c_[0.5 * np.sin(2 * np.pi * t[:k] / 3.0), 0.3 * np.sin(2 * np.pi * t[:k] / 4.0)]
    )
    nr[1710:1800] = _lin(nr[1709], p["nR"][1800], 90)
    p["nR"] = nr
    coach = _pacing((6.9, 3.0), 1, 0.0, 6.0, n)
    demo = np.c_[4.0 + 0.6 * np.sin(2 * np.pi * t[:300] / 2.5), 3.0 + 0.4 * np.sin(2 * np.pi * t[:300] / 3.5)]
    coach[1290:1350] = _lin(coach[1289], demo[0], 60)
    coach[1350:1590] = demo[:240]
    coach[1590:1650] = _lin(demo[239], (6.9, 3.0), 60)
    stray = np.full((n, 2), np.nan)
    for s in range(15, n, 60):
        stray[s : s + 6] = (-1.5, 16.0)
    people = {**p, "coach": coach, "stray": stray}
    df = _scene_run(people, {**_DISTINCT, "coach": "grey", "stray": "grey"})
    c, ids = _cover(df, nr, range(1800, n))
    c_c, ids_c = _cover(df, coach, range(n))
    assert c >= 0.9 and c_c <= 0.02, f"nR after his return {c:.0%} ({ids}); coach holds {c_c:.1%} {ids_c}"


@pytest.mark.parametrize("seed", [1, 7])
def test_player_picking_balls_out_of_the_net_keeps_his_id(seed):
    """90 s, no descriptors. Every 15 s nL walks to (2.0, 6.55), 0.16 m from the net, to pick a ball out of it, bends
    there 2.5 s (the detector misses 40 % of his boxes while he bends) and walks back. Being close to the net is not
    being across it: nL keeps one id (>= 90 % of all frames)."""
    n = 2700
    p = _player_paths(np.arange(n) / FPS)
    nl = p["nL"].copy()
    rng = np.random.default_rng(5)
    miss = np.zeros(n, bool)
    spot = (2.0, 6.55)
    for s in range(300, n - 300, 450):
        nl[s : s + 45] = _lin(p["nL"][s], spot, 45)
        nl[s + 45 : s + 120] = spot
        nl[s + 120 : s + 165] = _lin(spot, p["nL"][s + 165], 45)
        miss[s + 45 : s + 120] = rng.random(75) < 0.4
    p["nL"] = nl
    df = _scene_run(p, None, miss={"nL": miss}, seed=seed)
    cov = {k: _cover(df, v, range(n)) for k, v in p.items()}
    bad = {k: f"{c:.0%} {ids}" for k, (c, ids) in cov.items() if c < 0.9}
    assert not bad, f"players under 90 %: {bad}"


@pytest.mark.parametrize("seed", [7, 17])
def test_quick_end_change_without_a_break_keeps_every_identity(seed):
    """Game 1 (60 s), then the teams walk round the left post on lanes -0.75 m (near team) and -1.75 m (far team)
    straight to the other end (~11 s, no break, distinct shirts) and play game 2 (60 s). Every player is tracked in
    both games (>= 90 %) under the same id."""
    g = 1800
    p1 = _player_paths(np.arange(g) / FPS)
    end = {"nL": p1["fL"], "nR": p1["fR"], "fL": p1["nL"], "fR": p1["nR"]}
    paths = {}
    for k in p1:
        lane = -0.75 if k.startswith("n") else -1.75
        a = p1[k][-1]
        legs = [a, (lane, a[1]), (lane, end[k][0][1]), end[k][0]]
        walk = np.vstack(
            [_lin(u, v, d) for (u, v), d in zip(zip(legs[:-1], legs[1:], strict=True), [90, 150, 90], strict=True)]
        )
        paths[k] = np.vstack([p1[k], walk, end[k]])
    n = len(paths["nL"])
    df = _scene_run(paths, _DISTINCT, seed=seed)
    bad = {}
    for k, v in paths.items():
        c1, ids1 = _cover(df, v, range(0, g))
        c2, ids2 = _cover(df, v, range(n - g, n))
        top1 = max(ids1, key=ids1.get) if ids1 else None
        if c1 < 0.9 or c2 < 0.9 or ids2.get(top1, 0) < 0.9 * g:
            bad[k] = f"game 1 {c1:.0%} {ids1}, game 2 {c2:.0%} {ids2}"
    assert not bad, f"not tracked under one id in both games: {bad}"


def test_coach_pacing_behind_the_baseline_in_a_three_player_drill_is_not_a_player():
    """90 s three-player drill with rallies (nL, nR, fL; nobody in the far right court). A coach walks 3 m back and
    forth 1.5 m behind the far baseline watching, never stepping into the court — the round-4 non-player case, but
    no 4th player ever arrives. Whether someone is a player in the first minute cannot depend on who arrives later:
    the coach may hold an id in <= 2 % of the frames; the three players are tracked (>= 90 %)."""
    n = 2700
    p = _player_paths(np.arange(n) / FPS)
    del p["fR"]
    coach = _pacing((3.0, 13.41 + 1.5), 0, 1.5, 9.0, n)
    df = _scene_run({**p, "coach": coach}, {"nL": "white", "nR": "black", "fL": "red", "coach": "grey"}, balls=True)
    cov = {k: _cover(df, v, range(150, n)) for k, v in p.items()}
    bad = {k: f"{c:.0%} {ids}" for k, (c, ids) in cov.items() if c < 0.9}
    c_c, ids_c = _cover(df, coach, range(n))
    assert not bad and c_c <= 0.02, f"players under 90 %: {bad}; coach holds {c_c:.1%} {ids_c}"


def test_stacking_partners_in_the_same_team_shirt_keep_their_ids():
    """90 s, rallies every 12 s (4 s dead time, 8 s rally); team shirts (near pair both white, far pair both red). In
    every dead time the near pair walks into a stack on the right: nR walks (1 s) to serve from (4.4, 0.3), nL follows
    (from 0.5 s, 1 s walk) and waits 0.7 m in front of and beside him at (4.75, 0.9); at the serve nL runs (1.5 s) to
    the left half, nR moves off 0.33 s later, and both play on. All movement is continuous (<= 4 m/s) and the two are
    never closer than 0.65 m: every id follows one person (>= 95 % of its rows) and each player is tracked (>= 90 %)."""
    n = 2700
    t = np.arange(n) / FPS
    base = _player_paths(t)
    nl, nr = base["nL"].copy(), base["nR"].copy()
    sway = 0.05 * np.sin(2 * np.pi * t[:75] / 2.0)
    for c0 in range(0, n - 165, 360):
        nr[c0 : c0 + 30] = _lin(base["nR"][c0], (4.4, 0.3), 30)
        nr[c0 + 30 : c0 + 45] = (4.4, 0.3)
        nl[c0 : c0 + 15] = base["nL"][c0]
        nl[c0 + 15 : c0 + 45] = _lin(base["nL"][c0], (4.75, 0.9), 30)
        nr[c0 + 45 : c0 + 120] = np.c_[4.4 + sway, np.full(75, 0.3)]
        nl[c0 + 45 : c0 + 120] = np.c_[4.75 - sway, np.full(75, 0.9)]
        nl[c0 + 120 : c0 + 165] = _lin(nl[c0 + 119], base["nL"][c0 + 165], 45)
        nr[c0 + 120 : c0 + 130] = nr[c0 + 119]
        nr[c0 + 130 : c0 + 165] = _lin(nr[c0 + 119], base["nR"][c0 + 165], 35)
    p = {**base, "nL": nl, "nR": nr}
    df = _scene_run(p, {"nL": "white", "nR": "white", "fL": "red", "fR": "red"}, balls=True)
    mixed = {pid: f"{who} {s:.0%}" for pid, (who, s) in _purity(df, p).items() if s < 0.95}
    cov = {k: _cover(df, v, range(n))[0] for k, v in p.items()}
    bad = {k: f"{c:.0%}" for k, c in cov.items() if c < 0.9}
    assert not mixed and not bad, f"ids mixing two people: {mixed}; players under 90 %: {bad}"


def _top(d):
    return max(d, key=d.get) if d else None


def test_rotation_substitute_gets_his_own_id_and_the_player_who_returns_keeps_his():
    """150 s, distinct shirts. nR (black) plays 0-50 s and walks off past the right sideline (3 s); a substitute S
    (grey) walks on from 51.5 s and plays for team A to 100 s, walks off the same way; nR walks back on from 101.5 s and
    plays to the end. SPEC §5.4: S gets his own team-A id (A3), nR keeps his id for both stints (>= 90 % each), every
    id follows one person (>= 95 %), and no team ever has more than 2 player ids in a frame."""
    n = 4500
    t = np.arange(n) / FPS
    p = _player_paths(t)
    nr = p["nR"].copy()
    nr[1500:1590] = _lin(p["nR"][1500], (8.5, 1.5), 90)
    nr[1590:3045] = np.nan
    nr[3045:3105] = _lin((7.5, 2.0), p["nR"][3105], 60)
    p["nR"] = nr
    ph = _player_paths(t + 5.0)["nR"]
    sub = np.full((n, 2), np.nan)
    sub[1545:1605] = _lin((7.5, 2.0), ph[1605], 60)
    sub[1605:3000] = ph[1605:3000]
    sub[3000:3090] = _lin(ph[2999], (8.5, 1.5), 90)
    people = {**p, "S": sub}
    df = _shirt_run(people, {**_DISTINCT, "S": "grey"})
    mixed = {pid: f"{who} {s:.0%}" for pid, (who, s) in _purity(df, people).items() if s < 0.95}
    c1, ids1 = _cover(df, nr, range(0, 1500))
    c2, ids2 = _cover(df, nr, range(3150, n))
    cs, ids_s = _cover(df, sub, range(1650, 2950))
    assert not mixed, f"ids mixing two people: {mixed}"
    assert c1 >= 0.9 and c2 >= 0.9 and _top(ids1) == _top(ids2), (
        f"nR first stint {c1:.0%} {ids1}, second {c2:.0%} {ids2}"
    )
    assert cs >= 0.9 and _top(ids_s) not in (None, _top(ids1)) and str(_top(ids_s)).startswith("A"), (
        f"substitute {cs:.0%} {ids_s} (nR is {_top(ids1)})"
    )
    pl = df.dropna(subset=["x", "y"])
    per = pl.groupby(["frame", "team"])["player_id"].nunique()
    assert int(per.max()) <= 2, f"{int(per.max())} player ids of one team in a frame"


# ---------------------------------------------------------------------------------------------------------------
# Round 7 (QC, 2026-11-07, Phase B review of the identity redesign): F-M2-35, -36, -40, -41.


@pytest.mark.parametrize("bottom_y", [1.0, 2.0])
def test_low_camera_coach_behind_the_near_baseline_with_feet_below_the_frame_is_not_a_player(bottom_y):
    """Club camera height, bottom image row inside the court (Y = bottom_y). The near players play in their court
    (Y 1.5-4.5); a coach walks 3 m back and forth 1.8 m behind the near baseline for the whole minute and his feet are
    never in the image. He is not a player (SPEC §5.4: a coach 1.5 m behind is not), so the four players are A1/A2/B1/B2,
    each followed by one id for >= 90 % of the minute, and the coach holds an id in <= 2 % of the frames."""
    n = 1800
    t = np.arange(n) / FPS
    paths = _low_paths(n)
    paths["A1"] = np.c_[4.6 + 0.8 * np.sin(2 * np.pi * t / 7.0), 3.0 + 1.5 * np.sin(2 * np.pi * t / 11.0 + 0.5)]
    paths["A2"] = np.c_[1.5 + 0.8 * np.sin(2 * np.pi * t / 6.0 + 1), 3.0 + 1.5 * np.sin(2 * np.pi * t / 13.0 + 2.0)]
    people = {**paths, "coach": _pacing((3.0, -1.8), 0, 1.5, 9.0, n)}
    _assert_physical(people)
    df = _low_run(bottom_y, people, n=n)
    own = _identity_owner(df, people, n)
    got = {k: [p for p, v in own.items() if v["owner"] == k and v["share"] >= 0.9 and len(v["frames"]) >= 0.9 * n]
           for k in paths}  # fmt: skip
    coach = sum(len(v["frames"]) for v in own.values() if v["owner"] == "coach") / n
    assert coach <= 0.02, f"coach behind the baseline holds {coach:.1%} (bottom_y={bottom_y})"
    assert sorted(i for ids in got.values() for i in ids) == ["A1", "A2", "B1", "B2"] and all(
        len(v) == 1 for v in got.values()
    ), f"players' ids {got} (bottom_y={bottom_y}; all ids {sorted(own)})"


@pytest.mark.parametrize("bottom_y", [-0.3, 1.0])
def test_player_waiting_still_on_the_baseline_from_the_start_is_tracked_from_the_start(bottom_y):
    """Club camera. A1 stands still on the near baseline (ready to serve) for the first 10 s, then walks 2 s into his
    path and plays. Standing on the line he is in the court (SPEC §5.4), so he must be tracked from the start:
    >= 90 % of 0-10 s and of the whole minute."""
    n = 1800
    paths = _low_paths(n)
    p = paths["A1"]
    p[:300] = (4.6, 0.02)
    p[300:360] = np.linspace((4.6, 0.02), p[360], 60)
    _assert_physical(paths)
    df = _low_run(bottom_y, paths, n=n)
    c0, ids0 = _cover(df, p, range(0, 300))
    c, ids = _cover(df, p, range(n))
    assert c0 >= 0.9 and c >= 0.9, f"A1 first 10 s {c0:.0%} {ids0}, whole minute {c:.0%} {ids} (bottom_y={bottom_y})"


@pytest.mark.parametrize("seed", [17, 5])
def test_person_pacing_just_behind_the_baseline_without_rallies_is_not_a_player(seed):
    """No ball, no rallies. Someone walks 2 m back and forth 0.6 m behind the near baseline for 3 minutes; nR walks on
    at 60 s and plays in the court. Behind the baseline counts as play only during rallies (SPEC §5.4), so the walker
    may hold an id in <= 2 % of the frames, and nR (one of the four who play most) is tracked >= 90 % from 63 s under
    A1 or A2."""
    n = 5400
    p = _player_paths(np.arange(n) / FPS)
    nr = p["nR"].copy()
    nr[:1800] = np.nan
    nr[1800:1860] = np.linspace((5.0, -2.0), p["nR"][1860], 60)
    p["nR"] = nr
    other = _pacing((1.0, -0.6), 0, 1.0, 7.0, n)
    df = _people_run({**p, "other": other}, False, seed=seed)
    c_o, ids_o = _cover(df, other, range(n))
    c, ids = _cover(df, nr, range(1890, n))
    assert c_o <= 0.02, f"walker behind the baseline holds {c_o:.1%} {ids_o}"
    assert c >= 0.9 and _top(ids) in ("A1", "A2"), f"nR covered {c:.0%} {ids}"


@pytest.mark.parametrize(
    "lane_a,lane_b,bench,seed",
    [(-1.3, -1.75, None, 11), (-0.75, -1.0, -2.0, 13), (-1.75, -1.75, None, 42)],
    ids=["lanes-1.3/-1.75-s11", "lanes-0.75/-1.0-bench-2m-s13", "same-lane-1.75-s42"],
)
def test_end_change_keeps_every_identity_whatever_the_noise_seed(lane_a, lane_b, bench, seed):
    """Distinct shirts; end change round the left post on two lanes (or one shared lane, or team B via a bench 2 m
    off the sideline). These geometries pass with other seeds; the noise seed must not decide the ids. Every player
    keeps his game-1 id for >= 90 % of game 2."""
    paths = _end_change_paths(lane_a, lane_b, bench)
    g1, g2 = _ids_per_game(paths, seed)
    assert sorted(g1) == sorted(paths), f"game 1 not tracked cleanly: {g1}"
    bad = {k: f"{v:.0%}" for k, v in g2.items() if v < 0.9}
    assert not bad, f"game 2 followed by the game-1 id only in {bad}"
