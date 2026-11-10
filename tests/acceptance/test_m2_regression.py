"""M2 regression families (QC-owned, FROZEN 2026-11-08 — ACCEPTANCE v2, AC-2.1b).

These are the club situations the product must survive, run the way the club uses it (docs/DECISIONS.md D2):
the coach tags each player once (a `Roster`), substitutes are tagged when they come on. Nothing here decides
"who is a player" by heuristics — that is the roster's job; what is tested is that the tracker never hands a
tagged id to someone else, never drops a tagged player while he is in view, and keeps ids across breaks,
end changes and stacking.

Frozen set: QC does not add families while M2 is open. New situations seen on club footage go to
docs/CURRENT.md › Backlog and enter this file only when a milestone closes (ACCEPTANCE v2 §Process).
The 2026-11-07 robustness suite (30 tests, mostly automatic-mode coach/bystander cases) is archived in
qc/archive/test_m2_robustness_2026-11-07.py for reference.

Team convention for the roster used here (SPEC §5.4): team A = near end at the start; X1 = the right-hand court
seen from that team facing the net → nR = A1, nL = A2, fL = B1, fR = B2.
"""

from __future__ import annotations

import numpy as np
import pytest

from qc.acc import analyzed, id_mapping, require
from qc.sim import metrics_eval as me
from qc.sim import scenarios as S
from qc.sim.camera import court_kps_px, make_camera

FPS = 30.0
W, H = 1920, 1080
NET_Y = 6.7056
IDS = {"nR": "A1", "nL": "A2", "fL": "B1", "fR": "B2"}

_COLOURS = {  # BGR (shirt, shorts)
    "white": ((235, 235, 235), (25, 25, 25)),
    "black": ((25, 25, 25), (25, 25, 25)),
    "red": ((40, 40, 210), (25, 25, 25)),
    "blue": ((200, 90, 30), (235, 235, 235)),
    "grey": ((128, 128, 128), (60, 60, 60)),
}
_DISTINCT = {"nL": "white", "nR": "black", "fL": "red", "fR": "blue"}


# ------------------------------------------------------------------------------------------------ scene helpers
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


def _camera():
    return make_camera(height=2.5, back=6.0, lateral=0.0, hfov=70, image_size=(W, H))


def _box(cam, x, y, rng, Box, height=1.75, sigma=2.0):
    foot = cam.project(np.array([[x, y, 0.0]]))[0]
    head = cam.project(np.array([[x, y, height]]))[0]
    h = foot[1] - head[1]
    w = 0.4 * h
    b = np.array([foot[0] - w / 2, head[1], foot[0] + w / 2, foot[1]])
    if sigma > 0:
        b = b + rng.normal(0, sigma, 4)
    b = np.clip(b, [0, 0, 0, 0], [W - 1, H - 1, W - 1, H - 1])
    if b[2] - b[0] < 4 or b[3] - b[1] < 8:
        return None
    return Box(float(b[0]), float(b[1]), float(b[2]), float(b[3]), 0.9)


def _overlap(b, others):
    a = max((b.x2 - b.x1) * (b.y2 - b.y1), 1.0)
    m = 0.0
    for o in others:
        w = min(b.x2, o.x2) - max(b.x1, o.x1)
        h = min(b.y2, o.y2) - max(b.y1, o.y1)
        if w > 0 and h > 0:
            m = max(m, w * h / a)
    return m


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


def _types():
    return require("pickleball_analysis.types", "FrameDetections", "Box", "MatchMeta", "Roster", "RosterEntry")


def _roster(cam, paths, ids=IDS, miss=None):
    """Roster entries as the coach would make them: one tag per player on the first frame where his box is in the
    image (and not missed by the detector), with the ideal (noise-free) box of that frame."""
    types = _types()
    entries = []
    for name, pid in ids.items():
        p = np.asarray(paths[name], dtype=float)
        for f in range(len(p)):
            if not np.isfinite(p[f]).all() or (miss and name in miss and miss[name][f]):
                continue
            b = _box(cam, p[f, 0], p[f, 1], None, types.Box, sigma=0.0)
            if b is not None:
                entries.append(types.RosterEntry(player_id=pid, frame=int(f), box=b))
                break
        else:
            raise AssertionError(f"QC scenario error: {name} never visible")
    return types.Roster(entries=entries)


def _scene_run(paths, shirts=None, miss=None, balls=False, seed=7, roster=None, order=None):
    """paths: name -> (n, 2) (NaN = not in view); shirts: name -> _COLOURS key (None: no descriptors at all);
    miss: name -> (n,) bool, frames where the detector misses that person; roster: types.Roster or None (auto mode);
    order: iteration order of `paths` per frame (default: dict order). Standard 2.5 m camera, kps every 30 frames."""
    _assert_physical(paths)
    pa = require("pickleball_analysis", "analyze_detections")
    types = _types()
    cam = _camera()
    rng = np.random.default_rng(seed)
    desc = None
    if shirts:
        app = require("pickleball_analysis.track.appearance", "person_descriptor")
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
    names = list(order) if order else list(paths)
    n = len(next(iter(paths.values())))
    stream = []
    for f in range(n):
        boxes, keys = [], []
        for k in names:
            p = paths[k]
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
    meta = types.MatchMeta(roster=roster) if roster is not None else None
    return pa.analyze_detections(stream, FPS, (W, H), match_meta=meta).players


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


def _top(d):
    return max(d, key=d.get) if d else None


def _lin(a, b, k):
    return np.linspace(np.asarray(a, float), np.asarray(b, float), k, endpoint=False)


def _pacing(spot, axis, amp, period, n):
    t = np.arange(n) / FPS
    p = np.tile([spot], (n, 1)) + np.random.default_rng(0).normal(0, 0.02, (n, 2))
    p[:, axis] += amp * np.sin(2 * np.pi * t / period)
    return p


def _expect(df, paths, frames_of, ids=IDS, min_cov=0.9):
    """Every roster player is covered >= min_cov over his frames AND the id on him is his roster id."""
    bad = {}
    for name, pid in ids.items():
        c, got = _cover(df, paths[name], frames_of(name))
        if c < min_cov or _top(got) != pid:
            bad[name] = f"{c:.0%} {got} (expected {pid})"
    return bad


def _ghost(df, path, frames):
    """Share of `frames` in which some id sits on a non-player path (must be <= 2 %)."""
    return _cover(df, path, frames)


# ============================================================================================ R1/R2: D-SYN at 2x noise
@pytest.fixture(scope="module", params=["auto", "roster"])
def noisy(request):
    require("pickleball_analysis", "analyze_detections")
    sc = S.with_noise(S.ALL["crossings"](), person_sigma_px=4.0)
    md = analyzed(sc, roster=(request.param == "roster"))
    if md.players is None or len(md.players) == 0:
        pytest.skip("players table empty (M2 not built yet)")
    return sc, md


def test_r1_noise_x2_idf1_and_switches(noisy):
    sc, md = noisy
    assert id_mapping(md, sc)["idf1"] >= 0.95
    sw = me.id_switches(sc.gt.players[["frame", "player_id", "x", "y"]], md.players[["frame", "player_id", "x", "y"]])
    assert sw <= len(sc.gt.rallies) / 10.0


def test_r1_noise_x2_position_and_distance(noisy):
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


# ============================================================================= R3/R4: a non-player next to the court
def test_r3_cut_box_bystander_behind_near_baseline_never_gets_an_id():
    """A person 4.5 m behind the near baseline (only head/shoulders in the image) for the whole clip; the near pair
    walks on at frame 150 and is tagged there. The bystander never holds an id; both near players are covered."""
    n = 600
    p = _player_paths(np.arange(n) / FPS)
    for k in ("nL", "nR"):
        p[k][:150] = np.nan
    still = np.tile([(2.4, -4.5)], (n, 1)) + np.random.default_rng(11).normal(0, 0.03, (n, 2))
    people = {"still": still, **p}
    df = _scene_run(people, seed=11, roster=_roster(_camera(), p))
    g, ids_g = _ghost(df, still, range(n))
    assert g <= 0.02, f"cut-off bystander holds an id in {g:.1%} of frames {ids_g}"
    bad = _expect(df, p, lambda k: range(195, n) if k.startswith("n") else range(45, n))
    assert not bad, f"players not covered under their roster id: {bad}"


def test_r4_static_sideline_coach_never_gets_an_id():
    """A coach stands still 0.5 m outside the left sideline at the near end for the whole clip while the four
    players (tagged at frame 0) play."""
    n = 600
    p = _player_paths(np.arange(n) / FPS)
    coach = np.tile([(-0.5, 3.0)], (n, 1)) + np.random.default_rng(12).normal(0, 0.03, (n, 2))
    df = _scene_run({"coach": coach, **p}, seed=12, roster=_roster(_camera(), p))
    g, ids_g = _ghost(df, coach, range(n))
    assert g <= 0.02, f"sideline coach holds an id in {g:.1%} of frames {ids_g}"
    bad = _expect(df, p, lambda k: range(45, n))
    assert not bad, f"players not covered under their roster id: {bad}"


# ====================================================================================== R5/R6: end change between games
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


def _end_change_check(df, paths, g=1800, gap=540):
    n = 2 * g + gap
    bad = _expect(df, paths, lambda k: range(45, g))
    bad2 = _expect(df, paths, lambda k: range(g + gap, n))
    assert not bad and not bad2, f"game 1: {bad}; game 2 (same ids expected): {bad2}"


@pytest.mark.parametrize(
    "lane_a,lane_b,bench",
    [(-1.0, -2.6, None), (-0.75, -1.35, -3.0)],
    ids=["lanes-1.0/-2.6", "teamB-via-bench-3m"],
)
def test_r5_end_change_through_a_wide_lane_or_the_bench_keeps_every_id(lane_a, lane_b, bench):
    """Players change ends walking round the left post; some walk wider than the candidate area or stop at the
    bench 3 m off the sideline. Distinct shirts. Every player keeps his roster id in game 2 (>= 90 % of frames)."""
    paths = _end_change_paths(lane_a, lane_b, bench)
    df = _scene_run(paths, _DISTINCT, seed=7, roster=_roster(_camera(), paths))
    _end_change_check(df, paths)


def test_r6_end_change_with_both_teams_on_the_same_lane_keeps_every_id():
    """Both teams walk round the left post on the SAME lane (-1.75 m) and pass each other on it (boxes overlap; no
    appearance while they do; distinct shirts otherwise)."""
    paths = _end_change_paths(-1.75, -1.75, None)
    df = _scene_run(paths, _DISTINCT, seed=21, roster=_roster(_camera(), paths))
    _end_change_check(df, paths)


def test_r13_quick_end_change_without_a_break_keeps_every_id():
    """Game 1 (60 s), then the teams walk round the left post on lanes -0.75 m (near team) and -1.75 m (far team)
    straight to the other end (~11 s, no break, distinct shirts) and play game 2 (60 s)."""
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
    df = _scene_run(paths, _DISTINCT, seed=7, roster=_roster(_camera(), paths))
    bad = _expect(df, paths, lambda k: range(45, g))
    bad2 = _expect(df, paths, lambda k: range(n - g, n))
    assert not bad and not bad2, f"game 1: {bad}; game 2 (same ids expected): {bad2}"


# ========================================================================= R7/R8: occlusion and a break during play
def test_r7_player_hidden_behind_a_static_bystander_gets_his_own_id_back():
    """A coach stands still 0.5 m outside the near right sideline for 90 s. At 30 s nR chases a wide ball to 0.35 m
    from him and is not detected while they overlap (~1 s), then runs back and plays on. nR keeps A1 after he is
    back (>= 90 % from 35 s); the coach never holds an id (<= 2 %)."""
    n = 2700
    p = _player_paths(np.arange(n) / FPS)
    nr = p["nR"].copy()
    nr[900:960] = np.linspace(nr[900], (6.25, 3.0), 60)
    nr[960:975] = (6.25, 3.0)
    nr[975:1035] = np.linspace((6.25, 3.0), p["nR"][1035], 60)
    coach = _pacing((6.6, 3.0), 1, 0.0, 6.0, n)
    seen = nr.copy()
    seen[np.linalg.norm(nr - coach, axis=1) < 0.6] = np.nan  # hidden behind the coach
    people = {**p, "nR": seen, "coach": coach}
    df = _scene_run(people, seed=3, roster=_roster(_camera(), people))
    c, ids = _cover(df, nr, range(1050, n))
    g, ids_c = _ghost(df, coach, range(n))
    assert c >= 0.9 and _top(ids) == "A1" and g <= 0.02, (
        f"nR after his return {c:.0%} {ids}; coach holds {g:.1%} {ids_c}"
    )


def test_r8_player_back_from_a_drink_break_keeps_his_id_despite_a_pacing_coach():
    """Rallies for 150 s. A coach walks up and down 0.5 m outside the near left sideline the whole time (never in the
    court). nR walks off to the right at 60 s, is away 37 s and walks back at 100 s. nR is A1 before (>= 90 % of
    0-60 s) and after his break (>= 90 % from 104 s) — no new id; the coach never holds an id (<= 2 %)."""
    n = 4500
    t = np.arange(n) / FPS
    p = _player_paths(t)
    nr = p["nR"].copy()
    nr[1800:1890] = np.linspace(p["nR"][1800], (8.5, 3.0), 90)
    nr[1890:3000] = np.nan
    nr[3000:3090] = np.linspace((8.5, 3.0), p["nR"][3090], 90)
    p["nR"] = nr
    coach = np.c_[np.full(n, -0.5), 3.5 + 2.5 * np.sin(2 * np.pi * t / 20.0)]
    df = _scene_run({**p, "coach": coach}, balls=True, seed=3, roster=_roster(_camera(), p))
    c0, ids0 = _cover(df, nr, range(0, 1800))
    c1, ids1 = _cover(df, nr, range(3120, n))
    g, ids_c = _ghost(df, coach, range(n))
    assert c0 >= 0.9 and c1 >= 0.9 and _top(ids0) == "A1" and _top(ids1) == "A1" and g <= 0.02, (
        f"nR before {c0:.0%} {ids0}, after {c1:.0%} {ids1}; coach holds {g:.1%} {ids_c}"
    )


# ============================================================================ R9: the box order carries no meaning (I5)
@pytest.mark.parametrize("coach_first", [True, False], ids=["coach-box-first", "coach-box-last"])
def test_r9_moving_coach_behind_the_baseline_never_gets_an_id_whatever_the_box_order(coach_first):
    """All 4 players play 120 s with rallies; a coach walks around 1-1.5 m behind the near baseline the whole time and
    never steps into the court. In both detector box orders every player keeps his id (>= 90 % from 5 s) and the
    coach never holds one (<= 2 %)."""
    n = 3600
    t = np.arange(n) / FPS
    p = _player_paths(t)
    coach = np.c_[3.0 + 2.0 * np.sin(2 * np.pi * t / 12.0), -1.2 + 0.3 * np.sin(2 * np.pi * t / 7.0)]
    people = {**p, "coach": coach}
    order = ["coach", *p] if coach_first else [*p, "coach"]
    df = _scene_run(people, balls=True, seed=3, roster=_roster(_camera(), p), order=order)
    bad = _expect(df, p, lambda k: range(150, n))
    g, ids_c = _ghost(df, coach, range(n))
    assert not bad and g <= 0.02, f"players: {bad}; coach holds {g:.1%} {ids_c}"


# ========================================================================================= R10: drill from behind
def test_r10_drill_from_behind_the_far_baseline_tracks_all_four():
    """A 60 s drive/volley drill with rallies: the near pair volleys at the kitchen line, the far pair hits drives from
    0.6 m behind their baseline (moving 1 m sideways, +-0.3 m in depth). Training sessions matter as much as matches
    (DECISIONS D4): every tagged player is tracked (>= 90 % from 5 s)."""
    n = 1800
    t = np.arange(n) / FPS
    far_y = 14.0
    p = {
        "nL": np.c_[1.5 + 0.8 * np.sin(2 * np.pi * t / 4.0), 4.0 + 0.3 * np.sin(2 * np.pi * t / 5.0 + 1)],
        "nR": np.c_[4.5 + 0.8 * np.sin(2 * np.pi * t / 4.5 + 2), 4.0 + 0.3 * np.sin(2 * np.pi * t / 5.5)],
        "fL": np.c_[1.5 + 1.0 * np.sin(2 * np.pi * t / 4.2 + 3), far_y + 0.3 * np.sin(2 * np.pi * t / 5.2)],
        "fR": np.c_[4.5 + 1.0 * np.sin(2 * np.pi * t / 4.8 + 1), far_y + 0.3 * np.sin(2 * np.pi * t / 5.8 + 2)],
    }
    df = _scene_run(p, balls=True, seed=3, roster=_roster(_camera(), p))
    bad = _expect(df, p, lambda k: range(150, n))
    assert not bad, f"players under 90 % or under a wrong id: {bad}"


# ============================================================================== R11: substitutes (owner decision)
def test_r11_substitute_tagged_when_he_comes_on_gets_his_own_id_and_the_returning_player_keeps_his():
    """150 s, distinct shirts. nR (A1, black) plays 0-50 s and walks off past the right sideline; a substitute S
    (grey) walks on from 51.5 s, is tagged A3 when visible, plays for team A to 100 s and walks off; nR walks back
    on from 101.5 s and plays to the end. SPEC §5.4: A3 follows only S, A1 follows only nR in both stints, every id
    follows one person (>= 95 %), and no team ever has more than 2 player ids in a frame."""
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
    roster = _roster(_camera(), people, ids={**IDS, "S": "A3"})
    df = _scene_run(people, {**_DISTINCT, "S": "grey"}, seed=7, roster=roster)
    mixed = {pid: f"{who} {s:.0%}" for pid, (who, s) in _purity(df, people).items() if s < 0.95}
    c1, ids1 = _cover(df, nr, range(0, 1500))
    c2, ids2 = _cover(df, nr, range(3150, n))
    cs, ids_s = _cover(df, sub, range(1650, 2950))
    assert not mixed, f"ids mixing two people: {mixed}"
    assert c1 >= 0.9 and c2 >= 0.9 and _top(ids1) == "A1" and _top(ids2) == "A1", (
        f"nR first stint {c1:.0%} {ids1}, second {c2:.0%} {ids2}"
    )
    assert cs >= 0.9 and _top(ids_s) == "A3", f"substitute {cs:.0%} {ids_s}"
    pl = df.dropna(subset=["x", "y"])
    per = pl.groupby(["frame", "team"])["player_id"].nunique()
    assert int(per.max()) <= 2, f"{int(per.max())} player ids of one team in a frame"


def test_r11b_two_people_in_the_same_shirt_seen_apart_never_share_an_id():
    """Same shirt colour, two different people, both in view at the same moment for >= 1 s in different places:
    nR (A1, black) walks off at 60-64 s while a substitute (black, tagged A3) walks on from 62.5 s and plays on.
    One person cannot be in two places at once: every id follows one person (>= 95 %)."""
    n = 3600
    t = np.arange(n) / FPS
    p = _player_paths(t)
    nr = p["nR"].copy()
    nr[1800:1920] = np.linspace(p["nR"][1800], (8.5, 1.5), 120)
    nr[1920:] = np.nan
    p["nR"] = nr
    other = np.full((n, 2), np.nan)
    ph = _player_paths(t + 3.0)["nR"]
    other[1875:1935] = np.linspace((7.5, 2.0), ph[1935], 60)
    other[1935:] = ph[1935:]
    people = {**p, "other": other}
    roster = _roster(_camera(), people, ids={**IDS, "other": "A3"})
    df = _scene_run(people, {**_DISTINCT, "other": "black"}, seed=7, roster=roster)
    mixed = {pid: f"{who} {s:.0%}" for pid, (who, s) in _purity(df, people).items() if s < 0.95}
    c, ids = _cover(df, other, range(1980, n))
    c0, ids0 = _cover(df, nr, range(0, 1800))
    assert not mixed, f"ids mixing two people: {mixed}"
    assert c >= 0.9 and _top(ids) == "A3", f"substitute covered {c:.0%} {ids}"
    assert c0 >= 0.9 and _top(ids0) == "A1", f"nR 0-60 s {c0:.0%} {ids0}"


# ============================================================================ R12: no jump across the net (I1 / physics)
def test_r12_track_does_not_jump_across_the_net_to_someone_who_appears_at_the_post():
    """At 30 s nL walks out beside the left post for a ball and is not detected for 1 s while he bends down; meanwhile
    a ball-picker walks in from between the courts on the OTHER side of the net to (-1.0, 7.3), waits 3 s and walks
    back out. nL keeps A2 for the whole session (>= 90 % of 0-30 s and from 36 s); the ball-picker never gets an id."""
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
    people = {**p, "nL": seen, "walker": w}
    df = _scene_run(people, seed=3, roster=_roster(_camera(), people))
    c0, ids0 = _cover(df, nl, range(0, 900))
    c1, ids1 = _cover(df, nl, range(1080, n))
    g, ids_w = _ghost(df, w, range(n))
    assert c0 >= 0.9 and c1 >= 0.9 and _top(ids0) == "A2" and _top(ids1) == "A2" and g <= 0.02, (
        f"nL 0-30 s {c0:.0%} {ids0}, from 36 s {c1:.0%} {ids1}; ball-picker holds {g:.1%} {ids_w}"
    )


# ======================================================================================== R14: stacking, team shirts
def test_r14_stacking_partners_in_the_same_team_shirt_keep_their_ids():
    """90 s, rallies every 12 s (4 s dead time, 8 s rally); team shirts (near pair both white, far pair both red). In
    every dead time the near pair walks into a stack on the right: nR walks (1 s) to serve from (4.4, 0.3), nL follows
    (from 0.5 s, 1 s walk) and waits 0.7 m in front of and beside him at (4.75, 0.9); at the serve nL runs (1.5 s) to
    the left half, nR moves off 0.33 s later, and both play on. All movement is continuous (<= 4 m/s) and the two are
    never closer than 0.65 m: every id follows one person (>= 95 %) and each player keeps his roster id (>= 90 %)."""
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
    df = _scene_run(
        p, {"nL": "white", "nR": "white", "fL": "red", "fR": "red"}, balls=True, roster=_roster(_camera(), p)
    )
    mixed = {pid: f"{who} {s:.0%}" for pid, (who, s) in _purity(df, p).items() if s < 0.95}
    bad = _expect(df, p, lambda k: range(n))
    assert not mixed and not bad, f"ids mixing two people: {mixed}; players: {bad}"


# =============================================================================== R15: corrections (review tool contract)
def test_r15_corrections_swap_and_unknown_are_applied_exactly():
    """The review tool (SPEC §5.4 v2, §8) writes corrections that `analyze_detections(..., corrections=)` applies
    after tracking: `swap` exchanges two ids inside a time window, `unknown` removes an id's rows in a window.
    Nothing else may change (rows outside the windows are identical)."""
    pa = require("pickleball_analysis", "analyze_detections")
    types = _types()
    import inspect

    if "corrections" not in inspect.signature(pa.analyze_detections).parameters:
        pytest.skip("analyze_detections(corrections=) not implemented yet")
    n = 900
    p = _player_paths(np.arange(n) / FPS)
    cam = _camera()
    rng = np.random.default_rng(5)
    stream = []
    for f in range(n):
        boxes = [b for b in (_box(cam, *p[k][f], rng, types.Box) for k in p) if b is not None]
        kps = court_kps_px(cam, rng=rng) if f % 30 == 0 else None
        stream.append(types.FrameDetections(f, f / FPS, kps, boxes, [], []))
    meta = types.MatchMeta(roster=_roster(cam, p))
    base = pa.analyze_detections(stream, FPS, (W, H), match_meta=meta).players
    corr = [
        {"op": "swap", "ids": ["A1", "A2"], "t0": 10.0, "t1": 15.0},
        {"op": "unknown", "player_id": "B1", "t0": 20.0, "t1": 22.0},
    ]
    out = pa.analyze_detections(stream, FPS, (W, H), match_meta=meta, corrections=corr).players
    # swap window: the rows on nR's path carry A2 and the rows on nL's path carry A1
    c, ids = _cover(out, p["nR"], range(300, 450))
    assert c >= 0.9 and _top(ids) == "A2", f"swap not applied on nR: {ids}"
    c, ids = _cover(out, p["nL"], range(300, 450))
    assert c >= 0.9 and _top(ids) == "A1", f"swap not applied on nL: {ids}"
    # unknown window: no B1 rows at all
    win = out[(out["t"] >= 20.0) & (out["t"] < 22.0)]
    assert not (win["player_id"] == "B1").any(), "B1 rows survive inside the unknown window"
    # untouched elsewhere
    cols = ["frame", "player_id", "x", "y"]

    def outside(df):
        return df[(df["t"] < 10.0) | ((df["t"] >= 15.0) & (df["t"] < 20.0)) | (df["t"] >= 22.0)]

    a = outside(base)[cols].sort_values(cols).reset_index(drop=True)
    b = outside(out)[cols].sort_values(cols).reset_index(drop=True)
    assert a.equals(b), "rows outside the correction windows changed"


def test_r15b_correction_order_does_not_matter():
    """R15b (ACCEPTANCE v2, 2026-11-09): the person records ops in any order; the pipeline applies tags (anchors) first,
    then swap/unknown. `[unknown, tag]` must give the same rows as `[tag, unknown]`, and the unknown window must be empty
    of that id in both — a later tag may not erase an earlier swap/unknown (QC found it did in 74afc05)."""
    pa = require("pickleball_analysis", "analyze_detections")
    types = _types()
    import inspect

    if "corrections" not in inspect.signature(pa.analyze_detections).parameters:
        pytest.skip("analyze_detections(corrections=) not implemented yet")
    n = 900
    p = _player_paths(np.arange(n) / FPS)
    cam = _camera()
    rng = np.random.default_rng(5)
    stream = []
    for f in range(n):
        boxes = [b for b in (_box(cam, *p[k][f], rng, types.Box) for k in p) if b is not None]
        kps = court_kps_px(cam, rng=rng) if f % 30 == 0 else None
        stream.append(types.FrameDetections(f, f / FPS, kps, boxes, [], []))
    meta = types.MatchMeta(roster=_roster(cam, p))
    # a tag of A1 on his own true box at frame 450 (inside the unknown/swap windows 14–16 s)
    tag_box = _box(cam, *p["nR"][450], None, types.Box, sigma=0.0)
    tag = {"op": "tag", "player_id": "A1", "frame": 450, "box": [tag_box.x1, tag_box.y1, tag_box.x2, tag_box.y2]}
    unk = {"op": "unknown", "player_id": "B1", "t0": 14.0, "t1": 16.0}
    swp = {"op": "swap", "ids": ["B1", "B2"], "t0": 17.0, "t1": 18.0}
    cols = ["frame", "player_id", "x", "y"]

    def rows(corr):
        out = pa.analyze_detections(stream, FPS, (W, H), match_meta=meta, corrections=corr).players
        return out, out[cols].sort_values(cols).reset_index(drop=True)

    out_a, a = rows([unk, swp, tag])
    out_b, b = rows([tag, unk, swp])
    for name, out in (("[unknown, swap, tag]", out_a), ("[tag, unknown, swap]", out_b)):
        win = out[(out["t"] >= 14.0) & (out["t"] < 16.0)]
        assert not (win["player_id"] == "B1").any(), f"{name}: B1 rows survive inside the unknown window"
        c, ids = _cover(out, p["fL"], range(510, 540))
        assert c >= 0.9 and _top(ids) == "B2", f"{name}: swap not applied on fL: {ids}"
    assert a.equals(b), "the result depends on the order in which the ops were recorded"


def test_r16_a_roster_player_keeps_his_rows_behind_the_baseline_and_outside_the_sideline():
    """R16 (ACCEPTANCE v2, 2026-11-11; SPEC §5.4 "Rows [v2.3]"). Real play leaves the lines: a returner waits 2 m
    behind the baseline, a player chases a wide ball 1.5 m past the sideline. On the public clips the build dropped
    every row more than 1.2 m behind a baseline or 0.15 m beyond a sideline, so all four tagged players were present
    in only 60 % / 74 % of the frames in which the detector saw all four. In roster mode identity comes from the
    roster: an id's rows follow his tracklets anywhere in the tracking area (court + 2.1 m sides + 3.0 m ends)."""
    n = 1500
    t = np.arange(n) / FPS
    p = _player_paths(t)

    def leg(base, way):  # piecewise-linear excursion (walking speed) added to the usual small motion
        frames, pts = zip(*way, strict=True)
        return (
            np.c_[
                np.interp(np.arange(n), frames, [q[0] for q in pts]),
                np.interp(np.arange(n), frames, [q[1] for q in pts]),
            ]
            + (base - base.mean(axis=0)) * 0.3
        )

    # nR: returns from 2.0 m behind the near baseline (frames 300-600), later 1.5 m outside the right sideline (900-1150)
    p["nR"] = leg(
        p["nR"],
        [
            (0, (4.5, 2.5)),
            (210, (4.5, 2.5)),
            (300, (4.5, -2.0)),
            (600, (4.5, -2.0)),
            (700, (4.5, 2.5)),
            (820, (4.5, 2.5)),
            (900, (7.6, 3.5)),
            (1150, (7.6, 3.5)),
            (1250, (4.5, 2.5)),
            (n - 1, (4.5, 2.5)),
        ],
    )
    # fL: waits 2.5 m behind the far baseline (frames 300-600)
    p["fL"] = leg(
        p["fL"],
        [
            (0, (1.5, 10.9)),
            (180, (1.5, 10.9)),
            (300, (1.5, 15.9)),
            (600, (1.5, 15.9)),
            (720, (1.5, 10.9)),
            (n - 1, (1.5, 10.9)),
        ],
    )
    df = _scene_run(p, shirts=dict(_DISTINCT), seed=21, roster=_roster(_camera(), p))
    for name, frames, where in (
        ("nR", range(320, 580), "2.0 m behind the near baseline"),
        ("fL", range(320, 580), "2.5 m behind the far baseline"),
        ("nR", range(920, 1130), "1.5 m outside the right sideline"),
    ):
        c, ids = _cover(df, p[name], frames, tol=0.6)
        assert c >= 0.9 and _top(ids) == IDS[name], f"{IDS[name]} {where}: rows in {c:.0%} of frames, ids {ids}"
    pure = _purity(df, p)
    for name, pid in IDS.items():
        assert pure[pid][0] == name and pure[pid][1] >= 0.98, f"{pid} follows {pure[pid]}"
