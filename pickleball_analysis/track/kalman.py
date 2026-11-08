"""Constant-velocity Kalman filter + Rauch–Tung–Striebel smoother on the ground plane (world metres, SPEC §5.4).

State s = (x, y, vx, vy). Process noise: continuous white acceleration with spectral density `q` (m²/s³) per axis.
Measurements are ground positions (x, y) with a per-measurement 2x2 covariance (foot-point pixel noise mapped through
the camera), so far players with coarse ground resolution are weighted accordingly.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

H = np.hstack([np.eye(2), np.zeros((2, 2))])


def transition(dt: float) -> np.ndarray:
    f = np.eye(4)
    f[0, 2] = f[1, 3] = dt
    return f


def process_noise(dt: float, q: float) -> np.ndarray:
    dt = max(float(dt), 0.0)
    a, b, c = dt**3 / 3.0, dt**2 / 2.0, dt
    return q * np.array([[a, 0, b, 0], [0, a, 0, b], [b, 0, c, 0], [0, b, 0, c]], dtype=float)


_FQ: dict[tuple[float, float], tuple[np.ndarray, np.ndarray]] = {}


def _fq(dt: float, q: float) -> tuple[np.ndarray, np.ndarray]:
    """(transition, process noise) for (dt, q), cached (frame steps repeat); never mutated."""
    v = _FQ.get((dt, q))
    if v is None:
        if len(_FQ) > 4096:
            _FQ.clear()
        v = (transition(dt), process_noise(dt, q))
        _FQ[(dt, q)] = v
    return v


def predict(s: np.ndarray, p: np.ndarray, dt: float, q: float) -> tuple[np.ndarray, np.ndarray]:
    f, qn = _fq(float(dt), float(q))
    return f @ s, f @ p @ f.T + qn


def update(s: np.ndarray, p: np.ndarray, z: np.ndarray, r: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    innov = np.asarray(z, float) - s[:2]
    sm = p[:2, :2] + r
    det = sm[0, 0] * sm[1, 1] - sm[0, 1] * sm[1, 0]
    k = p[:, :2] @ (np.array([[sm[1, 1], -sm[0, 1]], [-sm[1, 0], sm[0, 0]]]) / det)
    s2 = s + k @ innov
    p2 = p - k @ p[:2, :]  # (I - K H) P
    return s2, 0.5 * (p2 + p2.T)


def mahalanobis2(s: np.ndarray, p: np.ndarray, z: np.ndarray, r: np.ndarray) -> float:
    innov = np.asarray(z, float) - s[:2]
    sm = p[:2, :2] + r
    return float(innov @ np.linalg.solve(sm, innov))


def initial_state(z: np.ndarray, r: np.ndarray, speed_sigma: float) -> tuple[np.ndarray, np.ndarray]:
    s = np.array([z[0], z[1], 0.0, 0.0], dtype=float)
    p = np.zeros((4, 4))
    p[:2, :2] = r
    p[2, 2] = p[3, 3] = speed_sigma**2
    return s, p


def rts_smooth(
    times: Sequence[float],
    z: np.ndarray,
    r: np.ndarray,
    q: float,
    speed_sigma: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Smooth a sequence; rows of `z` that are NaN are prediction-only steps (missing measurements).

    times (N,), z (N, 2), r (N, 2, 2). The first row must be a measurement. Returns smoothed states (N, 4) and
    covariances (N, 4, 4)."""
    t = np.asarray(times, dtype=float)
    z = np.asarray(z, dtype=float)
    n = len(t)
    s_f = np.zeros((n, 4))
    p_f = np.zeros((n, 4, 4))
    s_p = np.zeros((n, 4))
    p_p = np.zeros((n, 4, 4))
    s, p = initial_state(z[0], r[0], speed_sigma)
    s_p[0], p_p[0] = s, p
    s_f[0], p_f[0] = s, p
    for i in range(1, n):
        s, p = predict(s, p, t[i] - t[i - 1], q)
        s_p[i], p_p[i] = s, p
        if np.isfinite(z[i]).all():
            s, p = update(s, p, z[i], r[i])
        s_f[i], p_f[i] = s, p
    s_s = s_f.copy()
    p_s = p_f.copy()
    for i in range(n - 2, -1, -1):
        f = transition(t[i + 1] - t[i])
        c = p_f[i] @ f.T @ np.linalg.inv(p_p[i + 1])
        s_s[i] = s_f[i] + c @ (s_s[i + 1] - s_p[i + 1])
        p_s[i] = p_f[i] + c @ (p_s[i + 1] - p_p[i + 1]) @ c.T
    return s_s, p_s
