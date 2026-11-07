"""Regression tests for the QC M2 round-3 findings F-M2-14 .. F-M2-18 and nits (builder-owned)."""

from __future__ import annotations

import numpy as np

from pickleball_analysis import load_config
from pickleball_analysis.track.candidates import CutRay, inside_with_uncertainty, make_candidates, refine_cut_depths
from pickleball_analysis.track.roster import Identity, LinkParams, RosterBuilder, _Pool, evidence_parts
from pickleball_analysis.track.tracklets import Tracklet
from pickleball_analysis.types import Box

FPS = 30.0


class _Shifted:
    """Toy ground mapper: 1 px = 1 cm, x = u / 100 - x0, y = (720 - v) / 100."""

    def __init__(self, x0: float = 3.0) -> None:
        self.x0 = x0

    def image_to_ground(self, uv):
        uv = np.asarray(uv, float).reshape(-1, 2)
        return np.c_[uv[:, 0] / 100.0 - self.x0, (720.0 - uv[:, 1]) / 100.0]


def _tracklet(tid: int, t0: float, xy: np.ndarray, app: np.ndarray | None = None) -> Tracklet:
    tr = Tracklet(tid, np.zeros(4), np.eye(4), 0.0)
    for k, p in enumerate(np.asarray(xy, dtype=float)):
        f = int(round(t0 * FPS)) + k
        tr.frames.append(f)
        tr.times.append(f / FPS)
        tr.xy.append((float(p[0]), float(p[1])))
        tr.uv.append((0.0, 0.0))
        tr.conf.append(0.9)
        tr.cov.append(np.eye(2) * 0.0009)
        tr.apps.append(app)
        tr.cuts.append(False)
        tr.widths.append(float("nan"))
        tr.depths.append(float("nan"))
        tr.rays.append(None)
        tr.covpx.append(np.eye(2) * 0.0004)
        if app is not None:
            tr.app_sum = app.copy() if tr.app_sum is None else tr.app_sum + app
            tr.app_n += 1
    return tr


def _sample(tr: Tracklet, f: int, xy, width: float, depth: float, ray=None) -> None:
    for name, val in (
        ("frames", f),
        ("times", f / FPS),
        ("xy", tuple(xy)),
        ("uv", (0.0, 0.0)),
        ("conf", 0.9),
        ("cov", np.eye(2) * 0.01),
        ("apps", None),
        ("cuts", ray is not None),
        ("widths", width),
        ("depths", depth),
        ("rays", ray),
        ("covpx", np.eye(2) * 0.005),
    ):
        getattr(tr, name).append(val)


def _moving(cx: float, cy: float, t0: float, t1: float, w: float = 1.0) -> np.ndarray:
    t = np.arange(round(t0 * FPS), round(t1 * FPS)) / FPS
    return np.c_[cx + 0.8 * np.sin(w * t), cy + 0.6 * np.sin(0.7 * w * t + 1.0)]


def _prm() -> LinkParams:
    return LinkParams.from_config(load_config(), "doubles")


def test_f_m2_14_point_at_the_edge_of_the_area_continues_but_never_starts_a_tracklet() -> None:
    """Edge of the area (-1.78 m) and just beyond it (-1.95 m, within `track_margin_m`): candidates that may only
    continue a tracklet; inside (-1.25 m): may start one; far beyond (-3.6 m): no candidate."""
    pc = load_config().players
    boxes = [
        Box(97, 300, 147, 600, 0.9),
        Box(150, 300, 200, 600, 0.9),
        Box(80, 300, 130, 600, 0.9),
        Box(-85, 300, -35, 600, 0.9),
    ]
    cands = make_candidates(boxes, _Shifted(), (1280, 720), pc)  # feet at x = -1.78 / -1.25 / -1.95 / -3.6 m
    assert [round(c.x, 2) for c in cands] == [-1.78, -1.25, -1.95]
    edge, inner, beyond = cands
    assert not inside_with_uncertainty(np.array([[edge.x, edge.y]]), edge.cov[None], pc)[0]
    assert not edge.can_start and inner.can_start and not beyond.can_start


def test_f_m2_18_width_of_a_side_cut_box_only_bounds_the_depth() -> None:
    """Width x depth = 400 px·m. A box cut at the bottom AND a side: its width is only part of the person, so depth
    from it is a maximum. 50 px -> depth <= 8 m: no constraint, the point stays at `cut_offset_m` on the ray (not
    at depth 8 = too deep); 200 px -> depth <= 2 m: the point moves towards the camera (clamped to the ray)."""
    pc = load_config().players
    d0 = float(pc.cut_offset_m)
    for width, want_d in ((50.0, d0), (200.0, 3.0)):
        tr = Tracklet(1, np.zeros(4), np.eye(4), 0.0)
        for f in range(20):
            _sample(tr, f, (3.0, 2.0), 80.0, 5.0)
        ray = CutRay(np.array([3.0, 0.0]), np.array([0.0, -1.0]), 0.0, 3.0, 6.0, -1.0, side_cut=True)
        _sample(tr, 20, (3.0, -d0), width, float("nan"), ray)
        assert refine_cut_depths([tr], pc) == 1
        assert tr.xy[-1] == (3.0, -want_d)


def test_f_m2_15_warm_up_coach_who_leaves_frees_his_slot() -> None:
    """Coach drills with nL (0-26 s, then gone); nR arrives at 10 s while the coach is there: nR gets an identity of
    his own (from 10 s), the coach none in the final roster, nobody has two people."""
    trs = [
        _tracklet(1, 0.0, _moving(1.5, 2.5, 0.0, 120.0)),  # nL
        _tracklet(2, 0.0, _moving(4.5, 2.5, 0.0, 26.0, 1.3)),  # coach
        _tracklet(3, 0.0, _moving(1.5, 10.9, 0.0, 120.0, 0.9)),
        _tracklet(4, 0.0, _moving(4.5, 10.9, 0.0, 120.0, 1.1)),
        _tracklet(5, 10.0, _moving(4.0, 3.0, 10.0, 120.0, 1.2)),  # nR
    ]
    idents = RosterBuilder(_prm()).run(trs)
    owners = sorted(tuple(t.tid for t in idn.tracklets) for idn in idents)
    assert owners == [(1,), (3,), (4,), (5,)]


def test_f_m2_15_late_partner_who_drops_out_briefly_does_not_inherit_the_coachs_identity() -> None:
    """As above, but the coach walks off past the left sideline and nR's detections drop for 1.5 s at 40 s (two
    tracklets): the second one continues nR (the person who was just there), not the coach who walked off 15 s
    earlier; nR's identity holds both, the coach's none."""
    nr = _moving(4.0, 3.0, 10.0, 120.0, 1.2)
    drill = _moving(4.5, 2.5, 0.0, 20.0, 1.3)
    coach = np.vstack([drill, np.linspace(drill[-1], (-1.7, 3.5), 135)])  # walks off: last seen 1.7 m outside
    trs = [
        _tracklet(1, 0.0, _moving(1.5, 2.5, 0.0, 120.0)),
        _tracklet(2, 0.0, coach),
        _tracklet(3, 0.0, _moving(1.5, 10.9, 0.0, 120.0, 0.9)),
        _tracklet(4, 0.0, _moving(4.5, 10.9, 0.0, 120.0, 1.1)),
        _tracklet(5, 10.0, nr[: 30 * 30]),  # nR 10-40 s
        _tracklet(6, 41.5, nr[30 * 30 + 45 :]),  # nR 41.5-120 s
    ]
    idents = RosterBuilder(_prm()).run(trs)
    owners = sorted(tuple(t.tid for t in idn.tracklets) for idn in idents)
    assert owners == [(1,), (3,), (4,), (5, 6)]


def test_identity_whose_tracklet_breaks_off_is_continued_by_the_concurrent_copy() -> None:
    """fL is tracked twice from 30 s (a noisy second tracklet, rejected: both far slots are held); the first copy
    ends at 40 s: the identity continues with the rest of the second one (split at 40 s), nothing is lost."""
    fl = _moving(1.5, 10.9, 0.0, 60.0, 0.9)
    trs = [
        _tracklet(1, 0.0, _moving(1.5, 2.5, 0.0, 60.0)),
        _tracklet(2, 0.0, _moving(4.5, 2.5, 0.0, 60.0, 1.3)),
        _tracklet(3, 0.0, _moving(4.5, 10.9, 0.0, 60.0, 1.1)),
        _tracklet(4, 0.0, fl[: 40 * 30]),
        _tracklet(5, 30.0, fl[30 * 30 :] + np.random.default_rng(2).normal(0, 0.08, (900, 2))),  # a noisy copy
    ]
    idents = RosterBuilder(_prm()).run(trs)
    far_l = next(idn for idn in idents if idn.tracklets[0].tid == 4)
    assert len(far_l.tracklets) == 2 and far_l.tracklets[1].start_t > 40.0 - 1e-6
    assert far_l.tracklets[1].frames[-1] == 1799 and sum(len(t) for t in far_l.tracklets) == 1800


def test_long_gap_link_needs_the_lines_not_just_the_candidate_area() -> None:
    """A spectator 3 m behind the far baseline (inside the candidate area) appears 6 s after a player was last seen:
    he does not continue the player."""
    prm = _prm()
    idn = Identity(0)
    idn.add(_tracklet(1, 0.0, _moving(2.0, 12.5, 0.0, 10.0)))
    spec = _tracklet(2, 16.0, np.tile([[2.0, 16.4]], (60, 1)))
    rb = RosterBuilder(prm)
    rb.idents = [idn]
    pool = _Pool([spec], {2: 1.0}, {2: {"court": 0.0}})
    pool.linkable[2] = 0.0  # what `_build` computes for him: outside the lines
    assert rb._link_batch([spec], pool) == set()


def test_f_m2_16_22_only_time_in_the_court_proper_is_evidence() -> None:
    """Standing still or walking beside the court (margin, zone behind the baseline) earns nothing, with or without
    rallies; standing still in the court is full evidence."""
    prm = _prm()
    rallies = [(0.0, 300.0)]
    still = np.tile([[1.0, -1.5]], (900, 1))  # 1.5 m behind the near baseline, 30 s
    side = np.tile([[6.6, 3.0]], (900, 1))  # 0.5 m outside the sideline
    margin = np.tile([[6.4, 3.0]], (900, 1))  # 0.3 m outside the sideline (inside the playing-area margin)
    pacing = _moving(3.0, -1.2, 0.0, 30.0)  # walking about behind the baseline
    for xy in (still, side, margin, pacing):
        p = evidence_parts(_tracklet(1, 0.0, xy), prm, rallies)
        assert p["court"] == 0.0 and p["rally"] == 0.0 and p["motion"] == 0.0
    receiver = np.tile([[1.5, 2.0]], (900, 1))  # standing still in the court
    p = evidence_parts(_tracklet(3, 0.0, receiver), prm, rallies)
    assert p["court"] == 1.0 and p["rally"] == 1.0


def test_short_clip_server_waiting_behind_the_baseline_is_a_player() -> None:
    """A 2 s clip: the server stands still 0.3 m behind the baseline the whole time: too short to call him static."""
    trs = [
        _tracklet(1, 0.0, np.tile([[1.5, -0.3]], (60, 1))),
        _tracklet(2, 0.0, np.tile([[4.5, 13.7]], (60, 1))),
    ]
    idents = RosterBuilder(_prm()).run(trs)
    assert sorted(idn.tracklets[0].tid for idn in idents) == [1, 2]


def test_f_m2_17_gallery_is_capped_and_cached() -> None:
    rng = np.random.default_rng(0)
    idn = Identity(0, gallery_min=10, gallery_max=5)
    apps = []
    for k in range(40):
        a = rng.dirichlet(np.ones(16))
        apps.append(a)
        idn.add(_tracklet(k, 2.0 * k, np.tile([[2.0, 2.0]], (12, 1)), a))
    q = rng.dirichlet(np.ones(16))
    overall = np.mean(apps, axis=0)
    gallery = [*apps[-5:], overall]
    want = min(float(np.sqrt(max(0.0, 1.0 - np.sum(np.sqrt(g * q))))) for g in gallery)
    assert abs(idn.appearance_distance(q) - want) < 1e-9
    assert idn._appearance_cache()[1].shape[0] == 6
    idn.add(_tracklet(99, 100.0, np.tile([[2.0, 2.0]], (12, 1)), q))  # the cache follows the identity
    assert idn.appearance_distance(q) < 1e-6


def test_revalidate_restores_every_tail_trimmed_inside_the_dropped_head() -> None:
    prm = _prm()
    a = _tracklet(1, 0.0, np.tile([[-2.5, 2.0]], (51, 1)))  # outside the lines: weak head
    b = _tracklet(2, 1.5, np.tile([[-2.5, 2.0]], (15, 1)))  # starts at frame 45: trims a's tail
    c = _tracklet(3, 10.0, _moving(2.0, 2.0, 10.0, 60.0))  # after a gap: the real player
    idn = Identity(0)
    for tr in (a, b, c):
        idn.add(tr)
    assert a.frames[-1] == 44
    rb = RosterBuilder(prm)
    rb.idents = [idn]
    pool = _Pool([a, b, c], {1: 1.0, 2: 1.0, 3: 1.0}, {1: {"court": 0.1}, 2: {"court": 0.1}, 3: {"court": 3.0}})
    rb._revalidate(pool)
    assert idn.tracklets == [c]
    assert a.frames[-1] == 50 and len(a) == 51
