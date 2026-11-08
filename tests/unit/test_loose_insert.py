"""F-M2-56: loose pieces are optional L2 nodes (persons.insert_loose, persons.estimate_stray)."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest
from scenegen import FPS, evaluate, occluded_far, run_match

from pickleball_analysis.config import load_config
from pickleball_analysis.track import persons as PS
from pickleball_analysis.track.tracklets import Tracklet

RED = np.r_[np.ones(8), np.zeros(8)] / 8


def _tr(tid, t0, t1, xy0, xy1, desc, rng=None):
    t = np.arange(t0, t1, 1 / FPS)
    tr = Tracklet(tid, np.zeros(4), np.eye(4), float(t[-1]))
    for k, tk in enumerate(t):
        w = k / max(len(t) - 1, 1)
        xy = (1 - w) * np.asarray(xy0, float) + w * np.asarray(xy1, float)
        if rng is not None:
            xy = xy + rng.normal(0, 0.05, 2)
        tr.frames.append(int(round(tk * FPS)))
        tr.times.append(float(tk))
        tr.xy.append(tuple(xy))
        for name, v in (("uv", (0.0, 0.0)), ("conf", 0.9), ("cov", np.eye(2) * 0.01), ("apps", desc)):
            getattr(tr, name).append(v)
        for name, v in (("cuts", False), ("widths", 50.0), ("depths", np.nan), ("rays", None), ("covpx", None)):
            getattr(tr, name).append(v)
    apps = [a for a in tr.apps if a is not None]
    tr.app_sum = np.sum(apps, axis=0) if apps else None
    tr.app_n = len(apps)
    return tr


@pytest.mark.parametrize("seed", [11, 23, 3141])  # two builder seeds and QC's (3141: placeholder until QC names one)
def test_far_player_hidden_behind_near_one_keeps_his_intermittent_boxes(seed: int) -> None:
    scene = occluded_far(seed)
    md = run_match(scene)
    df = md.players.dropna(subset=["x", "y"])
    path = scene.persons["fR"].path
    hit = tot = 0
    for f0, m in scene.params["bursts"]:
        for f in range(f0, f0 + m):
            g = df[df.frame == f]
            tot += 1
            hit += int(len(g) and np.hypot(g.x - path[f, 0], g.y - path[f, 1]).min() < 0.5)
    assert tot and hit / tot >= 0.8, (hit, tot, md.metrics["tracking"]["loose"])
    rep = evaluate(scene, md.players)
    assert rep["passed"], rep["failures"]


def test_insertion_is_the_l2_rule_and_a_stray_is_left_alone() -> None:
    prm = PS.L2Params.from_config(load_config(None))
    rng = np.random.default_rng(5)
    a = _tr(1, 0.0, 20.0, (4.5, 10.5), (4.4, 10.8), RED, rng)
    b = _tr(2, 25.0, 45.0, (4.0, 10.9), (4.5, 10.5), RED, rng)
    p = PS.Person(0, [a, b])
    hole = _tr(7, 21.0, 21.2, (4.35, 10.82), (4.3, 10.84), None)  # on his way through the gap
    stray = _tr(8, 22.0, 22.2, (1.0, 12.5), (1.0, 12.5), None)  # far from his path
    sp = PS.StrayPrior.from_share(0.1)
    n = PS.insert_loose([p], [hole, stray], prm, None, PS.SideContext(), sp)
    assert n == 1 and [tr.tid for tr in p.tracklets] == [1, 7, 2]
    # the decision is posterior odds > 1: with P(stray) -> 1 the same piece is left alone
    q = PS.Person(0, [a, b])
    assert PS.insert_loose([q], [hole], prm, None, PS.SideContext(), PS.StrayPrior.from_share(0.999)) == 0


def test_stray_share_is_the_stray_rate_over_the_loose_rate() -> None:
    prm = replace(PS.L2Params.from_config(load_config(None)), per_side=1)
    near = _tr(1, 0.0, 30.0, (3.0, 3.0), (3.0, 3.0), None)
    far = _tr(2, 0.0, 15.0, (3.0, 10.0), (3.0, 10.0), None)  # visible 0-15 s, hidden 15-30 s
    loose = [_tr(10 + k, 15.0 + k, 15.3 + k, (3.0, 10.0), (3.0, 10.0), None) for k in range(10)]  # his boxes
    loose.append(_tr(30, 5.0, 5.3, (0.5, 12.0), (0.5, 12.0), None))  # one stray while both are visible
    sp = PS.estimate_stray([near, far], loose, [], prm)
    n_his, n_stray = sum(len(tr) for tr in loose[:-1]), len(loose[-1])
    assert sp.n_frames == 450 and sp.n_boxes == n_his + n_stray  # all-visible frames: 0-15 s; all: 0-30 s
    assert sp.share == pytest.approx(((n_stray + 0.5) / 450) / ((n_his + n_stray + 0.5) / 900), rel=1e-6)


def test_end_jump_mixture_is_exact_without_jumps_and_tolerates_a_jump() -> None:
    """Q1: the end error mixture (weight 0 = one Gaussian component, exactly the old model)."""
    prm = PS.L2Params.from_config(load_config(None))
    m0 = prm.motion
    assert m0.end_combos() == [(0.0, 2.0 * m0.end_sigma**2)]
    mj = replace(m0, out_w=0.05, out_sigma=1.0)
    w = np.exp([c[0] for c in mj.end_combos()])
    assert w.sum() == pytest.approx(1.0)
    a = PS.make_node(0, _tr(1, 0.0, 3.0, (2.0, 10.0), (2.0, 10.0), None), prm)
    b = PS.make_node(1, _tr(2, 3.05, 6.0, (2.0, 12.0), (2.0, 12.0), None), prm)  # a 2 m box jump at a split
    c0 = PS._meet(a, b, b.t0 - a.t1, prm)
    cj = PS._meet(a, b, b.t0 - a.t1, replace(prm, motion=mj))
    assert cj < c0 - 5.0  # the jump component explains what the Gaussian cannot


def test_scenegen_jumps_leave_the_scene_and_add_misses_and_offsets() -> None:
    from scenegen import generate

    plain, jumped = generate("match", 4242), generate("match", 4242, jumps=True)
    assert not plain.jumps and jumped.jumps
    for k in plain.persons:
        assert np.array_equal(plain.persons[k].path, jumped.persons[k].path, equal_nan=True)
    assert any(off > 0 for _, _, _, off, _, _ in jumped.jumps) and any(k > 0 for _, _, k, _, _, _ in jumped.jumps)


def test_cut_box_ray_error_does_not_average_in_a_bin() -> None:
    """probe_lowcam -0.3 m: a server standing 0.3 m behind the baseline seen only through bottom-cut boxes. The
    height-prior error of his ground ray is the same in every frame, so the bin median keeps it (no / sqrt n)."""
    from pickleball_analysis.track import roles as RL

    prm = RL.L3Params.from_config(load_config(None), 2)
    tr = _tr(1, 0.0, 1.0, (4.6, -0.3), (4.6, -0.3), None)
    ray = np.diag([0.0, 0.3**2])
    tr.cov = [np.eye(2) * 0.03**2 + np.eye(2) * 0.01**2 + ray for _ in tr.frames]
    tr.covpx = [np.eye(2) * 0.01**2 for _ in tr.frames]
    tr.cuts = [True for _ in tr.frames]
    _, t, xy, sig, sy = RL.samples(PS.Person(0, [tr]), prm.floor)
    assert np.allclose(sy, 0.3)
    e_sys = RL.emissions(t, xy, sig, [], 1 / FPS, prm, sy).e[0]
    e_old = RL.emissions(t, xy, sig, [], 1 / FPS, prm).e[0]
    assert e_old < -0.29 and e_sys > -0.15  # in-court probability ~0.2 instead of ~0
