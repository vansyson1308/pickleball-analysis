"""S6 (F-M2-55, F-M2-48, AC-2.3 answer): L4 path cover with L2's terms, the overlap invariant, per-frame loose
assignment, crossing bins on both sides."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from pickleball_analysis.config import load_config
from pickleball_analysis.geometry import NET_Y_M
from pickleball_analysis.track import ids as ID
from pickleball_analysis.track import persons as PS
from pickleball_analysis.track.applr import EmpiricalLR
from pickleball_analysis.track.roles import L3Params, emissions
from pickleball_analysis.track.tracklets import Tracklet

FPS = 30.0
RED = np.r_[np.ones(8), np.zeros(8)] / 8
BLUE = np.r_[np.zeros(8), np.ones(8)] / 8


def _tr(tid, t0, t1, xy0, xy1, desc):
    t = np.arange(t0, t1, 1 / FPS)
    tr = Tracklet(tid, np.zeros(4), np.eye(4), float(t[-1]))
    for k, tk in enumerate(t):
        w = k / max(len(t) - 1, 1)
        tr.frames.append(int(round(tk * FPS)))
        tr.times.append(float(tk))
        tr.xy.append(tuple((1 - w) * np.asarray(xy0, float) + w * np.asarray(xy1, float)))
        tr.uv.append((0.0, 0.0))
        tr.conf.append(1.0)
        tr.cov.append(np.eye(2) * 0.01)
        tr.apps.append(desc)
        tr.cuts.append(False)
        tr.widths.append(50.0)
        tr.depths.append(np.nan)
        tr.rays.append(None)
        tr.covpx.append(None)
    apps = [a for a in tr.apps if a is not None]
    tr.app_sum = np.sum(apps, axis=0) if apps else None
    tr.app_n = len(apps)
    return tr


def _session():
    prm = PS.L2Params.from_config(load_config(None))
    rng = np.random.default_rng(0)
    lr = EmpiricalLR.fit(rng.uniform(0.0, 0.2, 400), rng.uniform(0.6, 1.0, 400))
    model = PS.AppModel(lr, 0.5, 400, 400)
    return ID.L4Session(prm, model, PS.SideContext(), 20.0, 5.0)


def test_slot_cover_joins_by_appearance_and_keeps_two_people_apart() -> None:
    ses = _session()
    # red near player in two fragments (40 s apart), blue far player throughout, a blue newcomer far later
    a1 = PS.Person(0, [_tr(1, 0.0, 20.0, (1.0, 2.0), (1.5, 2.5), RED)])
    a2 = PS.Person(1, [_tr(2, 60.0, 80.0, (1.4, 2.4), (1.0, 2.0), RED)])
    b1 = PS.Person(2, [_tr(3, 0.0, 80.0, (4.0, 10.0), (4.0, 11.0), BLUE)])
    by = {p.pid: p for p in (a1, a2, b1)}
    slots = ID.slot_cover([0, 1, 2], by, ses, 40, 10)
    assert sorted(slots) == [[0, 1], [2]]


def test_slot_cover_refuses_a_join_that_crosses_the_net_without_evidence() -> None:
    ses = _session()
    near = PS.Person(0, [_tr(1, 0.0, 20.0, (1.0, 2.0), (1.0, 2.0), None)])
    far = PS.Person(1, [_tr(2, 21.0, 40.0, (1.0, 11.0), (1.0, 11.0), None)])
    by = {0: near, 1: far}
    assert sorted(ID.slot_cover([0, 1], by, ses, 40, 10)) == [[0], [1]]  # side prior 5.3 > log 20
    same = PS.Person(1, [_tr(2, 21.0, 40.0, (1.2, 2.2), (1.0, 2.0), None)])
    assert ID.slot_cover([0, 1], {0: near, 1: same}, ses, 40, 10) == [[0, 1]]  # blind gap 1 s, same side


def test_l4_calls_the_l2_terms_not_a_copy(monkeypatch) -> None:
    ses = _session()
    calls = []
    orig = ID.link_terms

    def spy(*a, **k):
        calls.append(1)
        return orig(*a, **k)

    monkeypatch.setattr(ID, "link_terms", spy)
    a = PS.Person(0, [_tr(1, 0.0, 10.0, (1.0, 2.0), (1.0, 2.0), RED)])
    b = PS.Person(1, [_tr(2, 12.0, 20.0, (1.0, 2.0), (1.0, 2.0), RED)])
    ID.slot_cover([0, 1], {0: a, 1: b}, ses, 40, 10)
    assert calls and PS.link_terms is orig  # one implementation (persons.link_terms), shared with edge_cost


def test_edge_cost_is_the_sum_of_the_shared_terms() -> None:
    prm = PS.L2Params.from_config(load_config(None))
    a = PS.make_node(0, _tr(1, 0.0, 5.0, (1.0, 2.0), (2.0, 2.0), RED), prm)
    b = PS.make_node(1, _tr(2, 5.5, 9.0, (2.3, 2.0), (3.0, 2.0), RED), prm)
    t = PS.link_terms(a, b, PS._tail(a, prm), prm, None, None)
    c = PS.edge_cost(a, b, PS._tail(a, prm), prm, None, None)
    assert c is not None and abs(c[0] - (t.motion + t.gap + t.app + t.side)) < 1e-12


def test_overlap_through_a_short_descriptor_less_fragment_is_detached() -> None:
    ses = _session()
    white = PS.Person(0, [_tr(1, 0.0, 30.0, (1.0, 2.0), (1.0, 2.0), RED)])
    stray = _tr(9, 31.0, 32.0, (7.5, 3.0), (7.5, 3.0), None)  # a box outside the sideline, linked in by mistake
    white2 = PS.Person(
        1, [_tr(2, 30.5, 31.5, (1.0, 2.1), (1.0, 2.1), None), stray, _tr(3, 32.5, 60.0, (1.0, 2.0), (1.0, 2.0), RED)]
    )
    other = PS.Person(2, [_tr(4, 0.0, 60.0, (5.0, 10.0), (5.0, 10.0), BLUE)])
    # white2's stray piece is seen apart from white's first tracklet? no: make white overlap the stray in time
    white.tracklets[0] = _tr(1, 0.0, 32.0, (1.0, 2.0), (1.0, 2.0), RED)
    out, n = ID.detach_overlap_fragments([white, white2, other], ses.model, 40, 10)
    assert n == 1
    assert any(p.tracklets == [stray] for p in out)
    assert not ID._overlap(white, white2)


def test_overlap_through_a_long_fragment_is_left_alone() -> None:
    ses = _session()
    p = PS.Person(0, [_tr(1, 0.0, 30.0, (1.0, 2.0), (1.0, 2.0), RED)])
    q = PS.Person(
        1, [_tr(2, 20.0, 40.0, (4.0, 2.0), (4.0, 2.0), None), _tr(3, 41.0, 60.0, (1.0, 2.0), (1.0, 2.0), RED)]
    )
    out, n = ID.detach_overlap_fragments([p, q], ses.model, 40, 10)
    assert n == 0 and len(out) == 2


def test_loose_box_goes_to_the_person_in_a_gap_with_margin_and_one_per_frame() -> None:
    prm = PS.L2Params.from_config(load_config(None))
    a = PS.Person(0, [_tr(1, 0.0, 5.0, (1.0, 2.0), (1.0, 2.0), None), _tr(2, 6.0, 10.0, (1.0, 2.0), (1.0, 2.0), None)])
    b = PS.Person(1, [_tr(3, 0.0, 10.0, (5.0, 2.0), (5.0, 2.0), None)])
    hole = _tr(7, 5.1, 5.9, (1.05, 2.0), (1.05, 2.0), None)  # in a's gap, near a
    dup = _tr(8, 5.1, 5.9, (1.1, 2.05), (1.1, 2.05), None)  # a second box on a in the same frames
    far = _tr(9, 2.0, 3.0, (3.0, 2.0), (3.0, 2.0), None)  # between the two, where both have own samples
    PS._give_loose([a, b], [hole, dup, far], prm, 20.0)
    got = [tr.tid for tr in a.tracklets]
    assert got.count(7) + got.count(8) == 1  # one box per person per frame
    assert all(tr.tid != 9 for p in (a, b) for tr in p.tracklets)  # persons with their own sample are excluded


def test_a_bin_where_he_crosses_the_net_counts_on_both_sides_and_beside_the_court_is_not_special() -> None:
    prm = L3Params.from_config(load_config(None), 2)
    t = np.arange(0, 3, 1 / FPS)
    y = np.where(t < 1.5, NET_Y_M - 0.3, NET_Y_M + 0.3)
    xy = np.c_[np.full(len(t), -0.4), y]  # beside the court at the net
    bins = emissions(t, xy, np.full(len(t), 0.05), (), 1 / FPS, prm)
    assert bins.side.tolist() == [0, -2, 1]
    xy2 = np.c_[np.full(len(t), -0.4), np.full(len(t), NET_Y_M - 0.1)]
    assert set(emissions(t, xy2, np.full(len(t), 0.05), (), 1 / FPS, prm).side.tolist()) == {0}


def test_replace_keeps_l2_params_usable_for_l4() -> None:
    prm = replace(PS.L2Params.from_config(load_config(None)), max_gap=float("inf"))
    assert prm.max_gap == float("inf") and prm.loose_lr == 20.0
