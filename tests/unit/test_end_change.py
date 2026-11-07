"""S4 (F-M2-53): the end change is a latent hypothesis per dead ball, taken when it explains the side changes."""

import os
import sys

import numpy as np
import pytest

from pickleball_analysis.config import load_config
from pickleball_analysis.geometry import NET_Y_M
from pickleball_analysis.track import persons as PS

sys.path.insert(0, os.path.dirname(__file__))


def _prm():
    return PS.L2Params.from_config(load_config(None))


def _node(i, t0, t1, y0, y1, prm):
    from pickleball_analysis.track.tracklets import Tracklet

    t = np.arange(t0, t1, 1 / 30)
    tr = Tracklet(i, np.zeros(4), np.eye(4), t[-1])
    y = np.linspace(y0, y1, len(t))
    for k, tk in enumerate(t):
        tr.frames.append(int(round(tk * 30)))
        tr.times.append(float(tk))
        tr.xy.append((1.0, float(y[k])))
        tr.uv.append((0.0, 0.0))
        tr.conf.append(1.0)
        tr.cov.append(np.eye(2) * 0.01)
        tr.apps.append(None)
        tr.cuts.append(False)
        tr.widths.append(50.0)
        tr.depths.append(np.nan)
        tr.rays.append(None)
        tr.covpx.append(None)
    return PS.make_node(i, tr, prm)


def test_crossing_tracklets_are_found_from_their_robust_end_states() -> None:
    prm = _prm()
    walk = _node(0, 10.0, 18.0, NET_Y_M - 3.0, NET_Y_M + 3.0, prm)  # walks round the post
    stay = _node(1, 10.0, 18.0, NET_Y_M - 3.0, NET_Y_M - 2.5, prm)
    ctx = PS.SideContext.build([walk, stay], prm)
    assert [i for i, _ in ctx.cross] == [0]
    assert 13.0 < ctx.cross[0][1] < 15.0  # the moving average passes the net half way


def test_side_cost_follows_the_hypothesis() -> None:
    prm = _prm()
    a = _node(0, 0.0, 10.0, 2.0, 2.0, prm)
    b = _node(1, 14.0, 20.0, 11.0, 11.0, prm)
    none = PS.SideContext()
    ec = none.with_ec([(9.0, 19.0)])
    assert none.side_cost(a, b, True, prm) == pytest.approx(-np.log(prm.cross_p))
    assert ec.side_cost(a, b, True, prm) == pytest.approx(-np.log(prm.cross_p_end))
    assert ec.side_cost(a, b, False, prm) == 0.0  # several links per person in an end change, one crosses


def test_a_person_seen_on_one_side_all_through_the_interval_argues_against_it() -> None:
    prm = _prm()
    stay = _node(0, 0.0, 30.0, 2.0, 2.5, prm)
    walk = _node(1, 10.0, 18.0, NET_Y_M - 3.0, NET_Y_M + 3.0, prm)
    ctx = PS.SideContext.build([stay, walk], prm)
    e = (9.0, 19.0)
    v = PS.end_change_terms([stay, walk], ctx, e, prm)
    lone = np.log1p(-prm.cross_p) - np.log1p(-prm.cross_p_end)
    crossed = np.log(prm.cross_p) - np.log(prm.cross_p_end)
    assert v == pytest.approx(lone + crossed)


def test_prior_is_local_and_from_the_game_length() -> None:
    prm = _prm()
    c_none = PS._ec_prior_cost((10.0, 20.0), 0.0, 60.0, [], prm)
    p = (60.0 / prm.game_s) / (60.0 / (2 * prm.ec_half))
    assert c_none == pytest.approx(-np.log(p / (1 - p)))
    rallies = [(0.0, 10.0), (15.0, 30.0), (35.0, 50.0)]
    p2 = (60.0 / prm.game_s) / 4
    assert PS._ec_prior_cost((30.0, 35.0), 0.0, 60.0, rallies, prm) == pytest.approx(-np.log(p2 / (1 - p2)))


@pytest.mark.parametrize(
    ("family", "seed", "px"), [("end_change", 3001, None), ("end_change", 3002, 8.0), ("match", 3003, None)]
)
def test_end_changes_found_and_none_invented(family, seed, px) -> None:
    import scenegen as G

    sc = G.generate(family, seed)
    if px is not None and sc.low_bottom is None:
        sc.box_sigma_px = px
    m = G.run_match(sc)
    ec = m.metrics["tracking"]["end_changes"]
    if family == "end_change":
        t = sc.params["event"] / G.FPS
        assert len(ec) == 1 and t - 5.0 <= ec[0]["t_start"] <= t + 20.0
    else:
        assert ec == []
