"""WildTrack3D (arXiv:2612.12963) §3, pseudo-label smoothing: Kalman filter with a Rauch–Tung–Striebel backward
pass; constant-velocity model for the centre, size in log space (pass log size as extra dimensions); a measurement
whose squared Mahalanobis distance d² > 16 has its noise scaled by d²/16 instead of being rejected.

Not stated in the paper (our choices, docs/METRIC3D.md): the process noise is white acceleration with spectral
density ``q`` per dimension (piecewise-continuous, Bar-Shalom), every dimension is filtered independently, and the
initial state is the first measurement with zero velocity and a wide velocity prior.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

GATE_D2 = 16.0


@dataclass
class SmoothResult:
    x: np.ndarray  # (n, d) smoothed positions
    v: np.ndarray  # (n, d) smoothed velocities (units / s)
    var: np.ndarray  # (n, d) smoothed position variances
    inflated: np.ndarray  # (n,) number of dimensions whose measurement noise was inflated (d² > 16)


def _cv(dt: float, q: float) -> tuple[np.ndarray, np.ndarray]:
    F = np.array([[1.0, dt], [0.0, 1.0]])
    Q = q * np.array([[dt**3 / 3, dt**2 / 2], [dt**2 / 2, dt]])
    return F, Q


def rts_smooth(
    z: np.ndarray,
    t: np.ndarray,
    r: float | np.ndarray,
    q: float | np.ndarray,
    gate_d2: float = GATE_D2,
    robust: bool = True,
    v0_var: float = 1e4,
) -> SmoothResult:
    """z (n, d) measurements (nan = missing), t (n,) seconds (strictly increasing), r measurement variance and q
    process spectral density (scalars or (d,))."""
    z = np.asarray(z, float)
    if z.ndim == 1:
        z = z[:, None]
    t = np.asarray(t, float)
    n, dim = z.shape
    r = np.broadcast_to(np.asarray(r, float), (dim,))
    q = np.broadcast_to(np.asarray(q, float), (dim,))
    X = np.full((n, dim), np.nan)
    V = np.full((n, dim), np.nan)
    P = np.full((n, dim), np.nan)
    inflated = np.zeros(n, int)
    for k in range(dim):
        xf = np.zeros((n, 2))
        Pf = np.zeros((n, 2, 2))
        xp = np.zeros((n, 2))
        Pp = np.zeros((n, 2, 2))
        Fs = [None] * n
        first = int(np.argmax(np.isfinite(z[:, k]))) if np.isfinite(z[:, k]).any() else None
        if first is None:
            continue
        x = np.array([z[first, k], 0.0])
        Pk = np.diag([r[k], v0_var])
        for i in range(n):
            if i > 0:
                F, Q = _cv(t[i] - t[i - 1], q[k])
                Fs[i] = F
                x = F @ x
                Pk = F @ Pk @ F.T + Q
            xp[i], Pp[i] = x, Pk
            if i >= first and np.isfinite(z[i, k]):
                innov = z[i, k] - x[0]
                Rk = r[k]
                S = Pk[0, 0] + Rk
                d2 = innov * innov / S
                if robust and d2 > gate_d2 and i > first:
                    Rk = Rk * d2 / gate_d2
                    S = Pk[0, 0] + Rk
                    inflated[i] += 1
                Kg = Pk[:, 0] / S
                x = x + Kg * innov
                Pk = Pk - np.outer(Kg, Pk[0])
            xf[i], Pf[i] = x, Pk
        xs, Ps = xf.copy(), Pf.copy()
        for i in range(n - 2, first - 1, -1):
            F = Fs[i + 1]
            C = Pf[i] @ F.T @ np.linalg.inv(Pp[i + 1])
            xs[i] = xf[i] + C @ (xs[i + 1] - xp[i + 1])
            Ps[i] = Pf[i] + C @ (Ps[i + 1] - Pp[i + 1]) @ C.T
        X[first:, k], V[first:, k], P[first:, k] = xs[first:, 0], xs[first:, 1], Ps[first:, 0, 0]
    return SmoothResult(X, V, P, inflated)
