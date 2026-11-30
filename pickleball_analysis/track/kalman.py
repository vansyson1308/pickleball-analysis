"""Ground-plane Kalman/RTS: state (x, y, vx, vy), acceleration density q (m^2/s^3).
Camera-projected measurement covariance gives coarse far-player positions less weight.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numba import njit


@njit(cache=True)
def transition(dt: float) -> np.ndarray:
    f = np.eye(4)
    f[0, 2] = f[1, 3] = dt
    return f


@njit(cache=True)
def process_noise(dt: float, q: float) -> np.ndarray:
    dt = max(float(dt), 0.0)
    a, b, c = dt**3 / 3.0, dt**2 / 2.0, dt
    return q * np.array([[a, 0, b, 0], [0, a, 0, b], [b, 0, c, 0], [0, b, 0, c]], dtype=np.float64)


@njit(cache=True)
def predict(s: np.ndarray, p: np.ndarray, dt: float, q: float) -> tuple[np.ndarray, np.ndarray]:
    f, qn = transition(dt), process_noise(dt, q)
    return f @ s, f @ p @ f.T + qn


@njit(cache=True)
def update(s: np.ndarray, p: np.ndarray, z: np.ndarray, r: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    innov = np.asarray(z, np.float64) - s[:2]
    sm = p[:2, :2] + r
    det = sm[0, 0] * sm[1, 1] - sm[0, 1] * sm[1, 0]
    k = p[:, :2] @ (np.array([[sm[1, 1], -sm[0, 1]], [-sm[1, 0], sm[0, 0]]]) / det)
    s2 = s + k @ innov
    p2 = p - k @ p[:2, :]  # (I - K H) P
    return s2, 0.5 * (p2 + p2.T)


@njit(cache=True)
def mahalanobis2(s: np.ndarray, p: np.ndarray, z: np.ndarray, r: np.ndarray) -> float:
    innov = np.asarray(z, np.float64) - s[:2]
    sm = p[:2, :2] + r
    det = sm[0, 0] * sm[1, 1] - sm[0, 1] * sm[1, 0]
    return float(
        (sm[1, 1] * innov[0] ** 2 + sm[0, 0] * innov[1] ** 2 - (sm[0, 1] + sm[1, 0]) * innov[0] * innov[1]) / det
    )


@njit(cache=True)
def initial_state(z: np.ndarray, r: np.ndarray, speed_sigma: float) -> tuple[np.ndarray, np.ndarray]:
    s = np.array([z[0], z[1], 0.0, 0.0], dtype=np.float64)
    p = np.zeros((4, 4))
    p[:2, :2] = r
    p[2, 2] = p[3, 3] = speed_sigma**2
    return s, p


@njit(cache=True)
def rts_smooth(
    times: Sequence[float],
    z: np.ndarray,
    r: np.ndarray,
    q: float,
    speed_sigma: float,
) -> tuple[np.ndarray, np.ndarray]:
    """RTS states (N,4) and covariances (N,4,4); NaN measurements mean prediction-only steps.
    The first sample must be measured; measurement covariance r is (N,2,2)."""
    t = np.asarray(times, dtype=np.float64)
    z = np.asarray(z, dtype=np.float64)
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


@njit(cache=True)
def reachable(rows: np.ndarray, max_speed: float, noise: float) -> np.ndarray:
    """Reject a row outside physical reach of the last accepted row; never alter coordinates."""
    valid = np.ones(len(rows), dtype=np.bool_)
    last = 0
    for i in range(1, len(rows)):
        valid[i] = np.linalg.norm(rows[i, 1:] - rows[last, 1:]) <= max_speed * (rows[i, 0] - rows[last, 0]) + noise
        if valid[i]:
            last = i
    return valid
