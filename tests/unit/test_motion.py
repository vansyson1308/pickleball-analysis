"""S2 motion model (track/motion.py): OU prediction, robust state fit, session estimate."""

from __future__ import annotations

import numpy as np

from pickleball_analysis.config import load_config
from pickleball_analysis.track.motion import (
    FLIP,
    MotionConfig,
    MotionModel,
    estimate_motion,
    ou_noise,
    ou_predict,
    predict_back,
    robust_fit,
)
from pickleball_analysis.track.tracklets import Tracklet

M = MotionModel(tau=1.0, sv=1.0, scale=1.0, nu=4.0, iters=2, speed_sigma=2.0)


def _ou_paths(rng, n_paths: int, n: int, dt: float, tau: float, sv: float) -> np.ndarray:
    """(n_paths, n, 4) exact OU-velocity paths started from the stationary distribution."""
    out = np.zeros((n_paths, n, 4))
    out[:, 0, 2:] = rng.normal(0, sv, (n_paths, 2))
    phi = np.exp(-dt / tau)
    q = ou_noise(dt, tau, sv)
    lq = np.linalg.cholesky(q + 1e-15 * np.eye(4))
    f = np.eye(4)
    f[0, 2] = f[1, 3] = tau * (1 - phi)
    f[2, 2] = f[3, 3] = phi
    for k in range(1, n):
        out[:, k] = out[:, k - 1] @ f.T + rng.normal(size=(n_paths, 4)) @ lq.T
    return out


def test_ou_noise_limits() -> None:
    # short horizon: white-acceleration CV with q = 2 sv^2 / tau; long horizon: diffusion 2 sv^2 tau g, v stationary
    dt, tau, sv = 1e-3, 1.0, 1.0
    q = ou_noise(dt, tau, sv)
    assert np.isclose(q[2, 2], 2 * sv**2 / tau * dt, rtol=1e-2)
    assert np.isclose(q[0, 0], 2 * sv**2 / tau * dt**3 / 3, rtol=2e-2)
    g = 200.0
    q = ou_noise(g, tau, sv)
    assert np.isclose(q[2, 2], sv**2, rtol=1e-6)
    assert np.isclose(q[0, 0], 2 * sv**2 * tau * g, rtol=0.02)


def test_ou_predict_matches_simulated_ou() -> None:
    rng = np.random.default_rng(0)
    paths = _ou_paths(rng, 4000, 41, 0.05, 0.8, 1.1)
    m = MotionModel(0.8, 1.1, 1.0, 4.0, 2, 2.0)
    s0 = np.zeros(4)
    p0 = np.zeros((4, 4))
    p0[2:, 2:] = np.eye(2) * 1.1**2
    _, p = ou_predict(s0, p0, 2.0, m)
    emp = np.cov((paths[:, 40] - paths[:, 0]).T)
    emp[2:, 2:] = np.cov(paths[:, 40, 2:].T)  # the velocity itself, not its change
    assert np.allclose(np.diag(p)[:2], np.diag(emp)[:2], rtol=0.1)
    assert np.allclose(np.diag(p)[2:], np.diag(emp)[2:], rtol=0.1)


def test_predict_back_is_time_reversal() -> None:
    s = np.array([1.0, 2.0, 0.5, -0.3])
    p = np.eye(4) * 0.01
    sb, pb = predict_back(s, p, 0.4, M)
    sf, pf = ou_predict(FLIP @ s, FLIP @ p @ FLIP, 0.4, M)
    assert np.allclose(sb, FLIP @ sf) and np.allclose(pb, FLIP @ pf @ FLIP)
    assert sb[0] < s[0] and sb[1] > s[1]  # backwards along the velocity


def test_robust_fit_resists_an_outlier() -> None:
    t = np.arange(30) / 30.0
    z = np.c_[1.0 * t, np.zeros(30)]
    cov = np.repeat((np.eye(2) * 0.02**2)[None], 30, axis=0)
    zo = z.copy()
    zo[-3] += [0.0, 1.0]  # a 1 m box jump three samples before the end
    s_clean, _ = robust_fit(t, z, cov, M)
    s_rob, _ = robust_fit(t, zo, cov, M)
    s_plain, _ = robust_fit(t, zo, cov, MotionModel(1.0, 1.0, 1.0, 4.0, 0, 2.0))
    assert abs(s_rob[1] - s_clean[1]) < 0.5 * abs(s_plain[1] - s_clean[1])


def _tracklet(tid: int, t: np.ndarray, xy: np.ndarray, sigma: float) -> Tracklet:
    tr = Tracklet(tid, np.zeros(4), np.eye(4), float(t[-1]))
    tr.frames = list(range(len(t)))
    tr.times = list(map(float, t))
    tr.xy = [tuple(p) for p in xy]
    tr.cov = [np.eye(2) * sigma**2] * len(t)
    tr.cuts = [False] * len(t)
    return tr


def test_estimate_motion_recovers_tau_and_sigma_v() -> None:
    rng = np.random.default_rng(1)
    dt, tau, sv = 1 / 30, 0.8, 1.0
    n = 900  # 30 s each: the autocovariance at lags up to 2.5 tau needs this much to pin tau within 30 %
    paths = _ou_paths(rng, 20, n, dt, tau, sv)
    t = np.arange(n) * dt
    trs = [_tracklet(i, t, p[:, :2] + rng.normal(0, 0.03, (n, 2)), 0.03) for i, p in enumerate(paths)]
    mc = MotionConfig.from_config(load_config(None).players)
    m = estimate_motion(trs, mc, 60.0)
    assert 0.6 < m.tau < 1.05, m
    assert 0.8 < m.sv < 1.2, m


def test_estimate_motion_falls_back_without_tracklets() -> None:
    mc = MotionConfig.from_config(load_config(None).players)
    assert estimate_motion([], mc, 60.0) == mc.fallback
