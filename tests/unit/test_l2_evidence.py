"""P2 (QC round 7): the L2 motion term is a log-likelihood ratio that orders labelled pairs. Synthetic people moving
at up to 3 m/s with 2 px- and 8 px-like foot noise (sigma 0.05 / 0.25 m); after a short gap (< 1 s) the true
continuation must be cheaper than another person's tracklet starting 1-3 m away in >= 99 % of the cases."""

from __future__ import annotations

import itertools

import numpy as np
import pytest

from pickleball_analysis import load_config
from pickleball_analysis.track.candidates import Candidate
from pickleball_analysis.track.persons import L2Params, _meet, make_node
from pickleball_analysis.track.tracklets import Tracklet

FPS = 30.0


def _tracklet(tid: int, t0: float, xy: np.ndarray, sigma: float, rng) -> Tracklet:
    tr = Tracklet(tid, np.zeros(4), np.eye(4), t0)
    r = np.eye(2) * sigma**2
    for k, p in enumerate(xy):
        z = p + rng.normal(0, sigma, 2)
        tr.add(k, t0 + k / FPS, Candidate(float(z[0]), float(z[1]), 0.0, 0.0, 0.9, r, None), r)
    return tr


def _person(rng, n: int) -> np.ndarray:
    v = rng.uniform(-3, 3, 2)
    acc = rng.normal(0, 1.0, (n, 2)) / FPS
    vel = v + np.cumsum(acc, axis=0)
    return rng.uniform([0.5, 0.5], [5.5, 6.0]) + np.cumsum(vel, axis=0) / FPS


@pytest.mark.parametrize("sigma", [0.05, 0.25])
def test_motion_lr_orders_the_true_continuation_first(sigma: float) -> None:
    prm = L2Params.from_config(load_config())
    rng = np.random.default_rng(7)
    wins, n = 0, 0
    ids = itertools.count()
    for _ in range(300):
        gap = int(rng.uniform(0.1, 1.0) * FPS)
        path = _person(rng, 60 + gap + 60)
        a = make_node(0, _tracklet(next(ids), 0.0, path[:60], sigma, rng), prm)
        b = make_node(1, _tracklet(next(ids), (60 + gap) / FPS, path[60 + gap :], sigma, rng), prm)
        ang, r = rng.uniform(0, 2 * np.pi), rng.uniform(1.0, 3.0)
        o = _person(rng, 60)  # one other person, starting 1-3 m from the true continuation's start
        other = o - o[0] + path[60 + gap] + r * np.array([np.cos(ang), np.sin(ang)])
        c = make_node(2, _tracklet(next(ids), (60 + gap) / FPS, other, sigma, rng), prm)
        g = (60 + gap) / FPS - a.t1
        wins += _meet(a, b, g, prm) < _meet(a, c, g, prm)
        n += 1
    assert wins / n >= 0.99, f"true continuation cheaper in only {wins / n:.1%} of {n} pairs (sigma {sigma})"
