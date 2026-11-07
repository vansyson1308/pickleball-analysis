"""S2 motion model (track/motion.py): robust CV fit, time reversal, two-regime mixture fit, fallback."""

from __future__ import annotations

import numpy as np

from pickleball_analysis.config import load_config
from pickleball_analysis.track import kalman as kf
from pickleball_analysis.track.motion import (
    FLIP,
    MotionConfig,
    MotionModel,
    estimate_motion,
    fit_mixture_pairs,
    fit_temperature,
    predict_back,
    robust_fit,
)

M = MotionModel(fit_q=25.0, cont_q=2.0, sv=1.0, move_sv=1.5, move_t=4.0, nu=4.0, iters=2, speed_sigma=2.0)


def test_pi_grows_with_the_gap() -> None:
    assert M.pi(0.0) == 0.0 and 0.0 < M.pi(1.0) < M.pi(10.0) < 1.0


def test_predict_back_is_time_reversal() -> None:
    s = np.array([1.0, 2.0, 0.5, -0.3])
    p = np.eye(4) * 0.01
    sb, pb = predict_back(s, p, 0.4, 2.0)
    sf, pf = kf.predict(FLIP @ s, FLIP @ p @ FLIP, 0.4, 2.0)
    assert np.allclose(sb, FLIP @ sf) and np.allclose(pb, FLIP @ pf @ FLIP)
    assert sb[0] < s[0] and sb[1] > s[1]  # backwards along the velocity


def test_robust_fit_resists_an_outlier() -> None:
    t = np.arange(30) / 30.0
    z = np.c_[1.0 * t, np.zeros(30)]
    cov = np.repeat((np.eye(2) * 0.02**2)[None], 30, axis=0)
    zo = z.copy()
    zo[-1] += [0.0, 1.0]  # a 1 m box jump on the last sample
    s_clean, _ = robust_fit(t, z, cov, M)
    s_rob, _ = robust_fit(t, zo, cov, M)
    s_plain, _ = robust_fit(t, zo, cov, MotionModel(25.0, 2.0, 1.0, 1.5, 4.0, 4.0, 0, 2.0))
    assert abs(s_rob[1] - s_clean[1]) < 0.5 * abs(s_plain[1] - s_clean[1])


def test_fit_mixture_pairs_recovers_the_move_rate() -> None:
    # per-pair log-LRs from the model itself: continue fits only the pairs that did not move
    rng = np.random.default_rng(0)
    g = rng.choice([0.5, 2.0, 8.0, 30.0], 3000)
    true_t = 4.0
    move = rng.random(len(g)) < -np.expm1(-g / true_t)
    base = np.where(move, -8.0, 2.0) + 0.1 * rng.normal(size=len(g))
    lc = {1.0: base, 2.0: base - 0.5}  # q = 2 explains every pair worse
    ln = {1.0: np.full(len(g), -1.0)}
    q, sv, mt = fit_mixture_pairs(lc, ln, g, 2.0 ** np.arange(-1, 6.01, 0.25))
    assert q == 1.0 and sv == 1.0
    assert 2.8 < mt < 5.7, mt


def test_fit_temperature_recovers_the_scale() -> None:
    # claimed log-odds d are half the real scale (under-confident): the fitted temperature is about 2
    rng = np.random.default_rng(1)
    true = rng.normal(2.0, 2.0, 5000)
    y = rng.random(5000) < 1 / (1 + np.exp(-true))
    d = np.where(y, true, -true) / 2.0  # claimed log-odds for "true is the right one", half the real scale
    t = fit_temperature(d)
    assert 1.6 < t < 2.5, t


def test_estimate_motion_falls_back_without_tracklets() -> None:
    mc = MotionConfig.from_config(load_config(None).players)
    assert estimate_motion([], mc, 60.0) == mc.fallback()
