"""Smooth person motion from keyframes (cubic Hermite in world metres)."""

from __future__ import annotations

import numpy as np


class MotionTrack:
    """Piecewise cubic Hermite path through keyframes (t, x, y) with per-keyframe velocity.

    Keyframes flagged `set=True` have zero velocity (player stopped / split-stepped). Others get a
    Catmull-Rom velocity from their neighbours at `finalize()`; velocities are then scaled down
    where needed so the peak speed of every segment stays <= vmax.
    """

    def __init__(self, x0: float, y0: float, t0: float = 0.0):
        self.kf = [[float(t0), float(x0), float(y0), 0.0, 0.0, True]]
        self._final = None

    @property
    def last(self):
        return self.kf[-1]

    def last_t(self) -> float:
        return self.kf[-1][0]

    def last_xy(self) -> np.ndarray:
        return np.array(self.kf[-1][1:3])

    def add(self, t: float, x: float, y: float, set_: bool = True, vel=None):
        t = float(t)
        if t <= self.kf[-1][0] + 1e-6:
            # replace a keyframe at the same time
            if abs(t - self.kf[-1][0]) <= 1e-6 and len(self.kf) > 1:
                self.kf[-1] = [t, float(x), float(y), 0.0, 0.0, bool(set_)]
                if vel is not None:
                    self.kf[-1][3:5] = [float(vel[0]), float(vel[1])]
                    self.kf[-1].append("fixed")
            return
        row = [t, float(x), float(y), 0.0, 0.0, bool(set_)]
        if vel is not None:
            row[3:5] = [float(vel[0]), float(vel[1])]
            row.append("fixed")
        self.kf.append(row)
        self._final = None

    def position_at(self, t: float) -> np.ndarray:
        """Position at t assuming linear motion between keyframes (planning-time estimate)."""
        kf = self.kf
        if t >= kf[-1][0]:
            return np.array(kf[-1][1:3])
        ts = [k[0] for k in kf]
        i = int(np.searchsorted(ts, t) - 1)
        i = max(0, min(i, len(kf) - 2))
        a, b = kf[i], kf[i + 1]
        f = (t - a[0]) / (b[0] - a[0])
        return np.array([a[1] + f * (b[1] - a[1]), a[2] + f * (b[2] - a[2])])

    def finalize(self, vmax: float = 6.5):
        kf = self.kf
        n = len(kf)
        T = np.array([k[0] for k in kf])
        P = np.array([[k[1], k[2]] for k in kf])
        V = np.zeros((n, 2))
        for i in range(n):
            if len(kf[i]) > 6:
                V[i] = kf[i][3:5]
            elif not kf[i][5] and 0 < i < n - 1:
                V[i] = (P[i + 1] - P[i - 1]) / (T[i + 1] - T[i - 1])
        # limit peak speed per segment by scaling the endpoint velocities
        for _ in range(4):
            changed = False
            for i in range(n - 1):
                dt = T[i + 1] - T[i]
                s = np.linspace(0, 1, 21)
                vel = _hermite_vel(P[i], P[i + 1], V[i], V[i + 1], dt, s)
                vm = np.linalg.norm(vel, axis=1).max()
                if vm > vmax:
                    V[i] *= 0.7
                    V[i + 1] *= 0.7
                    changed = True
            if not changed:
                break
        self._final = (T, P, V)
        return self

    def eval(self, times):
        if self._final is None:
            self.finalize()
        T, P, V = self._final
        times = np.asarray(times, dtype=float)
        pos = np.empty((len(times), 2))
        vel = np.empty((len(times), 2))
        idx = np.clip(np.searchsorted(T, times, side="right") - 1, 0, len(T) - 1)
        before = times <= T[0]
        after = times >= T[-1]
        for i in np.unique(idx):
            m = (idx == i) & ~before & ~after
            if not m.any() or i >= len(T) - 1:
                continue
            dt = T[i + 1] - T[i]
            s = (times[m] - T[i]) / dt
            pos[m] = _hermite_pos(P[i], P[i + 1], V[i], V[i + 1], dt, s)
            vel[m] = _hermite_vel(P[i], P[i + 1], V[i], V[i + 1], dt, s)
        pos[before] = P[0]
        vel[before] = 0.0
        pos[after] = P[-1]
        vel[after] = 0.0
        return pos, vel


def _hermite_pos(p0, p1, v0, v1, dt, s):
    s = s[:, None]
    h00 = 2 * s**3 - 3 * s**2 + 1
    h10 = s**3 - 2 * s**2 + s
    h01 = -2 * s**3 + 3 * s**2
    h11 = s**3 - s**2
    return h00 * p0 + h10 * dt * v0 + h01 * p1 + h11 * dt * v1


def _hermite_vel(p0, p1, v0, v1, dt, s):
    s = s[:, None]
    d00 = 6 * s**2 - 6 * s
    d10 = 3 * s**2 - 4 * s + 1
    d01 = -6 * s**2 + 6 * s
    d11 = 3 * s**2 - 2 * s
    return (d00 * p0 + d01 * p1) / dt + d10 * v0 + d11 * v1
