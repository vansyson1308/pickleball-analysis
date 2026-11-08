"""S5 (F-M2-52): the link prior odds and gap term are likelihoods with their parameters recoverable from data."""

import numpy as np
import pytest

from pickleball_analysis.track.linkprior import LinkPrior, fit_gap, prior_odds


def test_gap_density_is_a_normalised_log_normal() -> None:
    lp = LinkPrior(2.0, np.log(0.6), 0.9, np.log(0.5))
    g = np.linspace(1e-3, 200.0, 400_001)
    dens = np.exp([lp.gap_logpdf(x) for x in g[::100]])
    assert np.trapezoid(dens, g[::100]) == pytest.approx(1.0, abs=0.01)
    assert lp.gap_cost(0.6) == pytest.approx(-lp.gap_logpdf(0.6) + np.log(0.5))
    assert lp.gap_cost(30.0) > lp.gap_cost(0.6) + 5.0  # long gaps are rarer for a continuation


def test_gap_mixture_is_normalised_and_gives_long_gaps_a_broad_tail() -> None:
    lp = LinkPrior(2.0, np.log(0.6), 0.9, np.log(0.5), tail_w=0.1, tail_lo=5.0, tail_hi=120.0)
    body = LinkPrior(2.0, np.log(0.6), 0.9, np.log(0.5))
    g = np.linspace(1e-3, 200.0, 2_000_001)[::100]
    dens = np.exp([lp.gap_logpdf(x) for x in g])
    assert np.trapezoid(dens, g) == pytest.approx(1.0, abs=0.01)
    assert lp.gap_logpdf(30.0) == pytest.approx(
        np.log(0.1 / (30.0 * np.log(24.0))), abs=5e-3
    )  # tail on [5, 120]  # + the body's tiny mass
    assert lp.gap_cost(30.0) < body.gap_cost(30.0) - 6.0  # the tail keeps a long true link possible
    assert lp.gap_logpdf(0.6) == pytest.approx(np.log(0.9) + body.gap_logpdf(0.6))


def test_fit_recovers_parameters_and_respects_the_floor() -> None:
    rng = np.random.default_rng(1)
    g = np.exp(rng.normal(np.log(0.8), 1.1, 4000))
    mu, sd = fit_gap(g, 0.3)
    assert mu == pytest.approx(np.log(0.8), abs=0.06) and sd == pytest.approx(1.1, abs=0.05)
    assert fit_gap([0.5, 0.5, 0.5], 0.3)[1] == 0.3


def test_prior_odds_laplace() -> None:
    assert prior_odds(40, 4) == pytest.approx(np.log(37 / 5))
    assert prior_odds(0, 0) == 0.0


def test_ambiguity_rule_cuts_links_that_do_not_beat_their_alternatives_by_lr_20() -> None:
    from dataclasses import replace

    from pickleball_analysis.config import load_config
    from pickleball_analysis.track import persons as PS

    prm = replace(PS.L2Params.from_config(load_config(None)), ambiguity_lr=20.0)

    class N:
        def __init__(self, i):
            self.tr = type("T", (), {"frames": [i]})()

    nodes = [N(i) for i in range(4)]
    t0s = np.array([0.0, 0.0, 1.0, 1.0])
    # b=2 from a=0 (-8) vs a=1 (-6.5): margin 1.5 < log 20 -> cut; b=3 from a=1 (-12) vs a=1 -> 2 (-6.5) and new person: stands
    edges = {(0, 2): -8.0, (1, 2): -6.5, (1, 3): -12.0}
    cut = []
    out = PS._ambiguity_cut({2: 0, 3: 1}, edges, nodes, [2, 3], 30.0, t0s, prm, cut)
    assert out == {3: 1} and len(cut) == 1 and cut[0]["margin"] == pytest.approx(1.5)
    # a's other successor counts too: a=1 -> 3 at -9 vs a=1 -> 2 at -6.5: margin 2.5 < 3.0 -> cut as well
    edges2 = {(1, 3): -9.0, (1, 2): -6.5}
    assert PS._ambiguity_cut({3: 1}, edges2, nodes, [2, 3], 30.0, t0s, prm, []) == {}
