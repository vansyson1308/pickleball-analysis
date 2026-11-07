"""S2 (F-M2-51): the L2 motion model - what L2 believes about a person between and at the ends of his tracklets.

Velocity is an Ornstein-Uhlenbeck process per ground axis (Singer model): dv = -v / tau dt + sqrt(2 sv^2 / tau) dW,
position its integral. Short horizons behave like constant velocity, long ones revert to "somewhere around here,
moving at a typical speed" instead of extrapolating the end velocity. One model serves the tracklet state fits and
the gap prediction. tau and sv are estimated per session from the velocity autocovariance of confirmed tracklets of
the first `l2_window_s` (I4) at lags where the foot-point noise has decorrelated.

State fits are robust: the per-sample covariance is `Tracklet.cov` x one per-session scale, and samples are
down-weighted by Student-t IRLS on their innovations (real foot points are a peaked, heavy-tailed mixture: almost no
error while the feet are planted, jumps when the box changes). The session scale is 1 for now (see the round-11
Builder log: the one-step Student-t ML scale collapses on real footage).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import kalman as kf

FLIP = np.diag([1.0, 1.0, -1.0, -1.0])  # time reversal of a (x, y, vx, vy) state


@dataclass(frozen=True)
class MotionModel:
    tau: float  # s, velocity correlation time
    sv: float  # m/s, stationary velocity sigma per axis
    scale: float  # per-session factor on Tracklet.cov
    nu: float  # Student-t degrees of freedom of the robust fit
    iters: int  # IRLS passes
    speed_sigma: float  # initial velocity sigma of a fit
    kappa: float = 0.0  # velocity diffusion grows with speed: sv_eff^2 = sv^2 + kappa^2 |v|^2

    def sv_at(self, v: np.ndarray) -> float:
        """Velocity sigma that drives the OU noise at velocity v (heteroscedastic: a moving person's next
        velocity is less certain than a standing one's)."""
        return float(np.sqrt(self.sv**2 + self.kappa**2 * float(v[0] ** 2 + v[1] ** 2)))

    @property
    def sv_stationary(self) -> float:
        """Stationary velocity sigma per axis (E[v_x^2] = sv^2 / (1 - 2 kappa^2))."""
        return float(self.sv / np.sqrt(max(1.0 - 2.0 * self.kappa**2, 1e-3)))


def ou_transition(dt: float, tau: float) -> np.ndarray:
    phi = np.exp(-dt / tau)
    f = np.eye(4)
    f[0, 2] = f[1, 3] = tau * (1.0 - phi)
    f[2, 2] = f[3, 3] = phi
    return f


def ou_noise(dt: float, tau: float, sv: float) -> np.ndarray:
    """Process noise of the integrated OU velocity over dt (exact)."""
    dt = max(float(dt), 0.0)
    phi = np.exp(-dt / tau)
    s2 = sv * sv
    qpp = s2 * tau * tau * (2.0 * dt / tau - 3.0 + 4.0 * phi - phi * phi)
    qpv = s2 * tau * (1.0 - phi) ** 2
    qvv = s2 * (1.0 - phi * phi)
    return np.array([[qpp, 0, qpv, 0], [0, qpp, 0, qpv], [qpv, 0, qvv, 0], [0, qpv, 0, qvv]], dtype=float)


def ou_predict(s: np.ndarray, p: np.ndarray, dt: float, m: MotionModel) -> tuple[np.ndarray, np.ndarray]:
    """OU prediction over dt; the noise intensity is taken at the starting velocity."""
    f = ou_transition(dt, m.tau)
    return f @ s, f @ p @ f.T + ou_noise(dt, m.tau, m.sv_at(s[2:]))


def predict_back(s: np.ndarray, p: np.ndarray, dt: float, m: MotionModel) -> tuple[np.ndarray, np.ndarray]:
    """A state predicted dt backwards in time (stationary OU is time-reversible), in forward-time velocity."""
    sr, pr = ou_predict(FLIP @ s, FLIP @ p @ FLIP, dt, m)
    return FLIP @ sr, FLIP @ pr @ FLIP


def _filter(t: np.ndarray, z: np.ndarray, r: np.ndarray, m: MotionModel, w: np.ndarray):
    """Forward OU Kalman with per-sample covariance r[k] / w[k]; (state, cov, one-step NIS (NaN at k=0), S dets)."""
    s, p = kf.initial_state(z[0], r[0] / w[0], m.speed_sigma)
    nis = np.full(len(t), np.nan)
    for k in range(1, len(t)):
        s, p = ou_predict(s, p, abs(t[k] - t[k - 1]), m)
        rk = r[k] / w[k]
        e = z[k] - s[:2]
        sm = p[:2, :2] + rk
        nis[k] = float(e @ np.linalg.solve(sm, e))
        s, p = kf.update(s, p, z[k], rk)
    return s, p, nis


def robust_fit(t: np.ndarray, z: np.ndarray, cov: np.ndarray, m: MotionModel) -> tuple[np.ndarray, np.ndarray]:
    """State (x, y, vx, vy) and covariance after the last sample: OU Kalman, covariances cov x m.scale, Student-t
    IRLS weights (nu + 2) / (nu + NIS) from the previous pass's one-step innovations (the first sample keeps 1)."""
    r = np.asarray(cov, float) * m.scale
    w = np.ones(len(t))
    s, p, nis = _filter(t, z, r, m, w)
    for _ in range(m.iters):
        w = np.where(np.isfinite(nis), (m.nu + 2.0) / (m.nu + np.nan_to_num(nis)), 1.0)
        s, p, nis = _filter(t, z, r, m, w)
    return s, p


def velocity_acov(trs, step: float, lags: np.ndarray, diff_s: float) -> tuple[np.ndarray, np.ndarray, float]:
    """Autocovariance per axis of finite-difference velocities (positions resampled on a `step` grid, velocity over
    `diff_s`) at `lags` (s), pooled over the tracklets; also the number of velocity samples."""
    acc = np.zeros(len(lags))
    cnt = np.zeros(len(lags))
    nv = 0
    h = max(int(round(diff_s / step)), 1)
    for tr in trs:
        t = np.asarray(tr.times, float)
        xy = np.asarray(tr.xy, float)
        cut = np.asarray(tr.cuts, bool)
        if (~cut).sum() < 10:
            continue
        t, xy = t[~cut], xy[~cut]
        g = np.arange(t[0], t[-1], step)
        if len(g) <= h + 1:
            continue
        p = np.c_[np.interp(g, t, xy[:, 0]), np.interp(g, t, xy[:, 1])]
        v = (p[h:] - p[:-h]) / (h * step)
        nv += len(v)
        for i, lag in enumerate(lags):
            k = int(round(lag / step))
            if k < len(v):
                acc[i] += float(np.sum(v[k:] * v[: len(v) - k]))  # both axes
                cnt[i] += 2 * (len(v) - k)
    return np.divide(acc, cnt, out=np.full(len(lags), np.nan), where=cnt > 0), cnt, nv


@dataclass(frozen=True)
class MotionConfig:
    tau0: float  # fallbacks
    sv0: float
    nu: float
    iters: int
    speed_sigma: float
    min_track_s: float
    lags: tuple[float, float]  # velocity autocovariance lags fitted (s)
    diff_s: float  # finite-difference span of the velocities (s)
    max_tracklets: int
    min_samples: int  # velocity samples needed to estimate tau / sv

    @classmethod
    def from_config(cls, pc) -> MotionConfig:
        lo, hi = (float(x) for x in pc.l2_ou_lags_s)
        return cls(
            float(pc.l2_ou_tau_fallback_s),
            float(pc.l2_ou_sigma_v_fallback_mps),
            float(pc.l2_robust_nu),
            int(pc.l2_robust_iters),
            float(pc.init_speed_sigma_mps),
            float(pc.noise_min_track_s),
            (lo, hi),
            float(pc.l2_ou_diff_s),
            int(pc.l2_motion_max_tracklets),
            int(pc.l2_motion_min_samples),
        )

    @property
    def fallback(self) -> MotionModel:
        return MotionModel(self.tau0, self.sv0, 1.0, self.nu, self.iters, self.speed_sigma)


def estimate_motion(trs, mc: MotionConfig, until_t: float) -> MotionModel:
    """Session motion model (module docstring) from confirmed tracklets >= `min_track_s` starting before `until_t`;
    the fallback with fewer than two."""
    base = mc.fallback
    trs = [tr for tr in trs if tr.duration >= mc.min_track_s and tr.start_t < until_t]
    trs = sorted(trs, key=lambda tr: (-tr.duration, tr.start_t))[: mc.max_tracklets]
    if len(trs) < 2:
        return base
    step = 0.05
    lags = np.arange(mc.lags[0], mc.lags[1] + 1e-9, step)
    c, _, nv = velocity_acov(trs, step, lags, mc.diff_s)
    ok = np.isfinite(c) & (c > 0)
    tau, sv = base.tau, base.sv
    if ok.sum() >= 4 and nv >= mc.min_samples:
        slope, icpt = np.polyfit(lags[ok], np.log(c[ok]), 1)  # log C(lag) = log sv^2 - lag / tau
        if slope < 0:
            tau = float(np.clip(-1.0 / slope, 0.05, 30.0))
            sv = float(np.sqrt(np.exp(icpt)))
    # covariance scale 1: the one-step Student-t ML scale shrinks to the peaked bulk (own1: 0.003) and makes every
    # state fit over-confident at the S2 horizons (round 11 log)
    return MotionModel(tau, sv, 1.0, base.nu, base.iters, base.speed_sigma)
