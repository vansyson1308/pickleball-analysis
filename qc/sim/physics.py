"""Ball physics for the QC simulator: projectile with quadratic drag, ground bounce, net hit.

Point-ball model: ground contact at z = 0 (ball centre), consistent with SPEC §5.5 "bounce endpoints z = 0".
a = -g e_z - k |v| v, with k = drag coefficient in 1/m (SPEC `ball.drag_k`).
Bounce: v_z' = -e v_z (e = restitution); Coulomb friction on the horizontal velocity:
|v_h'| = max(0, |v_h| - mu (1 + e) |v_z|).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .court import COURT_W, NET_Y, net_height

G = 9.81
K_DRAG = 0.012
RESTITUTION = 0.7
FRICTION = 0.22


@dataclass
class BallParams:
    k: float = K_DRAG
    e: float = RESTITUTION
    mu: float = FRICTION
    g: float = G


DEFAULT_BP = BallParams()


def _acc(vx, vy, vz, k, g):
    s = math.sqrt(vx * vx + vy * vy + vz * vz)
    return -k * s * vx, -k * s * vy, -g - k * s * vz


def _rk4(p, v, dt, k, g):
    x, y, z = p
    vx, vy, vz = v
    a1 = _acc(vx, vy, vz, k, g)
    v2 = (vx + 0.5 * dt * a1[0], vy + 0.5 * dt * a1[1], vz + 0.5 * dt * a1[2])
    a2 = _acc(*v2, k, g)
    v3 = (vx + 0.5 * dt * a2[0], vy + 0.5 * dt * a2[1], vz + 0.5 * dt * a2[2])
    a3 = _acc(*v3, k, g)
    v4 = (vx + dt * a3[0], vy + dt * a3[1], vz + dt * a3[2])
    a4 = _acc(*v4, k, g)
    nx = x + dt / 6.0 * (vx + 2 * v2[0] + 2 * v3[0] + v4[0])
    ny = y + dt / 6.0 * (vy + 2 * v2[1] + 2 * v3[1] + v4[1])
    nz = z + dt / 6.0 * (vz + 2 * v2[2] + 2 * v3[2] + v4[2])
    nvx = vx + dt / 6.0 * (a1[0] + 2 * a2[0] + 2 * a3[0] + a4[0])
    nvy = vy + dt / 6.0 * (a1[1] + 2 * a2[1] + 2 * a3[1] + a4[1])
    nvz = vz + dt / 6.0 * (a1[2] + 2 * a2[2] + 2 * a3[2] + a4[2])
    return (nx, ny, nz), (nvx, nvy, nvz)


def fly_free(p0, v0, T, bp: BallParams = DEFAULT_BP, dt: float = 1.0 / 120.0):
    """Integrate a drag flight (no ground) for exactly T seconds; returns (p, v) at T."""
    p = tuple(map(float, p0))
    v = tuple(map(float, v0))
    n = max(1, int(math.ceil(T / dt)))
    h = T / n
    for _ in range(n):
        p, v = _rk4(p, v, h, bp.k, bp.g)
    return p, v


def solve_launch(p0, target_xy, T, bp: BallParams = DEFAULT_BP, iters: int = 12, tol: float = 1e-4):
    """Initial velocity so that the drag flight from p0 reaches (target_x, target_y, 0) after T seconds."""
    p0 = np.asarray(p0, dtype=float)
    tgt = np.array([target_xy[0], target_xy[1], 0.0])
    v = (tgt - p0) / T
    v[2] = (tgt[2] - p0[2] + 0.5 * bp.g * T * T) / T
    for _ in range(iters):
        p, _ = fly_free(p0, v, T, bp)
        err = np.asarray(p) - tgt
        if np.abs(err).max() < tol:
            break
        v = v - err / T
    return v


@dataclass
class Flight:
    """Dense flight samples from a contact until the ball is stopped/caught or a time limit.

    t: absolute times (s); p: (N,3); v: (N,3).
    bounces: list of (t, x, y) ground contacts; net_hit: (t, x, z) or None.
    """

    t: np.ndarray
    p: np.ndarray
    v: np.ndarray
    bounces: list
    net_hit: tuple | None


def simulate(
    p0,
    v0,
    t0: float,
    t_max: float,
    bp: BallParams = DEFAULT_BP,
    dt: float = 1.0 / 480.0,
    max_bounces: int = 3,
    net: bool = True,
    stop_after_bounces: int | None = None,
    tail_after_stop: float = 0.0,
) -> Flight:
    """Integrate with ground bounces and (optionally) net collision until t_max.

    Net collision: when the ball centre crosses the net plane (Y = NET_Y) within the court width
    with z < net height, the horizontal velocity is killed (|vy| *= -0.1, vx *= 0.2) and the ball drops.
    `stop_after_bounces`: once that many bounces happened, integration continues `tail_after_stop`
    seconds then ends.
    """
    ts = [t0]
    ps = [tuple(map(float, p0))]
    vs = [tuple(map(float, v0))]
    bounces = []
    net_hit = None
    p = ps[0]
    v = vs[0]
    t = t0
    t_end = t_max
    while t < t_end - 1e-12:
        h = min(dt, t_end - t)
        pn, vn = _rk4(p, v, h, bp.k, bp.g)
        # Net plane crossing
        if net and net_hit is None and (p[1] - NET_Y) * (pn[1] - NET_Y) < 0:
            f = (NET_Y - p[1]) / (pn[1] - p[1])
            xc = p[0] + f * (pn[0] - p[0])
            zc = p[2] + f * (pn[2] - p[2])
            if 0.0 <= xc <= COURT_W and zc < float(net_height(xc)):
                tc = t + f * h
                net_hit = (tc, xc, zc)
                vx, vy, vz = (v[0] + f * (vn[0] - v[0]), v[1] + f * (vn[1] - v[1]), v[2] + f * (vn[2] - v[2]))
                back = -0.08 if vy > 0 else 0.08  # rebounds slightly towards the hitter
                pn = (xc, NET_Y - math.copysign(0.02, vy), zc)
                vn = (0.2 * vx, back * abs(vy), min(vz, 0.0) * 0.3)
                t = tc
                ts.append(t)
                ps.append(pn)
                vs.append(vn)
                p, v = pn, vn
                continue
        if pn[2] < 0.0 and v[2] < 0.0:
            f = p[2] / (p[2] - pn[2])
            tb = t + f * h
            xb = p[0] + f * (pn[0] - p[0])
            yb = p[1] + f * (pn[1] - p[1])
            vb = (v[0] + f * (vn[0] - v[0]), v[1] + f * (vn[1] - v[1]), v[2] + f * (vn[2] - v[2]))
            bounces.append((tb, xb, yb))
            vh = math.hypot(vb[0], vb[1])
            dv = bp.mu * (1.0 + bp.e) * abs(vb[2])
            scale = max(0.0, vh - dv) / vh if vh > 1e-9 else 0.0
            vz_out = -bp.e * vb[2]
            if vz_out < 0.25:  # ball is rolling: keep it on the ground
                vz_out = 0.0
            v_after = (vb[0] * scale, vb[1] * scale, vz_out)
            # exact ground-contact samples (z = 0) with incoming / outgoing velocity
            ts.append(tb)
            ps.append((xb, yb, 0.0))
            vs.append(vb)
            ts.append(tb + 1e-7)
            ps.append((xb, yb, 0.0))
            vs.append(v_after)
            # finish the remainder of the step from the bounce point
            rem = h - f * h
            p, v = (xb, yb, 0.0), v_after
            if rem > 1e-12 and vz_out > 0:
                p, v = _rk4(p, v, rem, bp.k, bp.g)
                p = (p[0], p[1], max(p[2], 0.0))
            t = t + h
            ts.append(t)
            ps.append(p)
            vs.append(v)
            if stop_after_bounces is not None and len(bounces) >= stop_after_bounces:
                t_end = min(t_end, tb + tail_after_stop)
            if len(bounces) >= max_bounces and stop_after_bounces is None:
                t_end = min(t_end, tb + tail_after_stop)
            continue
        if v[2] == 0.0 and p[2] == 0.0:
            # rolling: ground friction deceleration
            vh = math.hypot(v[0], v[1])
            dec = 1.5 * h
            sc = max(0.0, vh - dec) / vh if vh > 1e-9 else 0.0
            v = (v[0] * sc, v[1] * sc, 0.0)
            pn = (p[0] + v[0] * h, p[1] + v[1] * h, 0.0)
            vn = v
        t = t + h
        ts.append(t)
        ps.append(pn)
        vs.append(vn)
        p, v = pn, vn
    return Flight(np.array(ts), np.array(ps), np.array(vs), bounces, net_hit)


def sample(flight: Flight, times) -> tuple:
    """Linear interpolation of flight positions/velocities at the given absolute times."""
    times = np.asarray(times, dtype=float)
    p = np.stack([np.interp(times, flight.t, flight.p[:, i]) for i in range(3)], axis=1)
    v = np.stack([np.interp(times, flight.t, flight.v[:, i]) for i in range(3)], axis=1)
    return p, v


def net_crossing(flight: Flight):
    """(t, x, z) where the ball centre crosses the net plane the first time, or None."""
    y = flight.p[:, 1] - NET_Y
    idx = np.nonzero(np.sign(y[:-1]) * np.sign(y[1:]) < 0)[0]
    if len(idx) == 0:
        return None
    i = int(idx[0])
    f = y[i] / (y[i] - y[i + 1])
    t = flight.t[i] + f * (flight.t[i + 1] - flight.t[i])
    x = flight.p[i, 0] + f * (flight.p[i + 1, 0] - flight.p[i, 0])
    z = flight.p[i, 2] + f * (flight.p[i + 1, 2] - flight.p[i, 2])
    return float(t), float(x), float(z)
