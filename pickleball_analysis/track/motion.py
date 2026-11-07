"""S2 (F-M2-51): the L2 motion model - what L2 believes about a person between and at the ends of his tracklets.

Human motion over a gap is a two-regime mixture (round 11): the person carries on (or keeps standing), or he starts
a new move. Per gap g:
- "continue", probability 1 - pi(g): the end state of the last `l2_state_s` (a robust constant-velocity fit, white
  acceleration `fit_q`) propagated with the gap process noise `cont_q`;
- "new move", probability pi(g) = 1 - exp(-g / move_t): from the end position with a velocity redrawn from the
  session's move-speed distribution N(0, move_sv^2 I) per axis.
`cont_q`, `move_t` and `move_sv` are the maximum-likelihood values of that mixture over within-tracklet horizons of confirmed
tracklets of the first `l2_window_s` (I4); `sv`, the population velocity sigma (the velocity of "a new person"), is
fitted to the velocity autocovariance at lags where the foot-point noise has decorrelated.

State fits are robust: per-sample covariance `Tracklet.cov`, Student-t IRLS on the one-step innovations (real foot
points are a peaked, heavy-tailed mixture).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import kalman as kf

FLIP = np.diag([1.0, 1.0, -1.0, -1.0])  # time reversal of a (x, y, vx, vy) state
LOG2PI = float(np.log(2.0 * np.pi))


@dataclass(frozen=True)
class MotionModel:
    fit_q: float  # CV white-acceleration density of the state fits (m^2/s^3)
    cont_q: float  # ... of the "continue" regime's gap prediction
    sv: float  # population velocity sigma per axis (m/s): the velocity of "a new person"
    move_sv: float  # velocity sigma per axis of a new move (m/s)
    move_t: float  # s: pi(g) = 1 - exp(-g / move_t)
    nu: float  # Student-t dof of the robust fit
    iters: int  # IRLS passes
    speed_sigma: float  # initial velocity sigma of a fit

    def pi(self, g: float) -> float:
        return float(-np.expm1(-max(g, 0.0) / self.move_t))


def predict_back(s: np.ndarray, p: np.ndarray, dt: float, q: float) -> tuple[np.ndarray, np.ndarray]:
    """A CV state predicted dt backwards in time, in forward-time velocity."""
    sr, pr = kf.predict(FLIP @ s, FLIP @ p @ FLIP, dt, q)
    return FLIP @ sr, FLIP @ pr @ FLIP


def _filter(t: np.ndarray, z: np.ndarray, r: np.ndarray, m: MotionModel, w: np.ndarray):
    """Forward CV Kalman (q = fit_q) with per-sample covariance r[k] / w[k]; (state, cov, one-step NIS)."""
    s, p = kf.initial_state(z[0], r[0] / w[0], m.speed_sigma)
    nis = np.full(len(t), np.nan)
    for k in range(1, len(t)):
        s, p = kf.predict(s, p, abs(t[k] - t[k - 1]), m.fit_q)
        rk = r[k] / w[k]
        e = z[k] - s[:2]
        nis[k] = float(e @ np.linalg.solve(p[:2, :2] + rk, e))
        s, p = kf.update(s, p, z[k], rk)
    return s, p, nis


def robust_fit(t: np.ndarray, z: np.ndarray, cov: np.ndarray, m: MotionModel) -> tuple[np.ndarray, np.ndarray]:
    """State (x, y, vx, vy) and covariance after the last sample (times in fit order, forward or backward):
    Student-t IRLS weights (nu + 2) / (nu + NIS) from the previous pass's one-step innovations."""
    r = np.asarray(cov, float)
    w = np.ones(len(t))
    s, p, nis = _filter(t, z, r, m, w)
    for _ in range(m.iters):
        w = np.where(np.isfinite(nis), (m.nu + 2.0) / (m.nu + np.nan_to_num(nis)), 1.0)
        s, p, nis = _filter(t, z, r, m, w)
    return s, p


def gauss_logpdf(d: np.ndarray, s: np.ndarray) -> np.ndarray:
    """log N(d; 0, s) for (N, 2) d and (N, 2, 2) s."""
    det = s[:, 0, 0] * s[:, 1, 1] - s[:, 0, 1] * s[:, 1, 0]
    q = (s[:, 1, 1] * d[:, 0] ** 2 - 2 * s[:, 0, 1] * d[:, 0] * d[:, 1] + s[:, 0, 0] * d[:, 1] ** 2) / det
    return -0.5 * q - 0.5 * np.log(det) - LOG2PI


def velocity_acov(trs, step: float, lags: np.ndarray, diff_s: float) -> tuple[np.ndarray, float]:
    """Autocovariance per axis of finite-difference velocities (positions resampled on a `step` grid, velocity over
    `diff_s`) at `lags` (s), pooled over the tracklets; and the number of velocity samples."""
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
    return np.divide(acc, cnt, out=np.full(len(lags), np.nan), where=cnt > 0), nv


@dataclass(frozen=True)
class MotionConfig:
    fit_q: float
    cont_q0: float  # fallback of the gap process noise
    sv0: float  # fallbacks
    move_sv0: float
    move_t0: float
    nu: float
    iters: int
    speed_sigma: float
    min_track_s: float
    state_s: float
    lags: tuple[float, float]  # velocity autocovariance lags fitted (s)
    diff_s: float  # finite-difference span of the velocities (s)
    horizons: tuple[float, ...]  # within-tracklet horizons of the mixture fit (s)
    max_tracklets: int
    min_samples: int  # velocity samples / horizon pairs needed to estimate

    @classmethod
    def from_config(cls, pc) -> MotionConfig:
        lo, hi = (float(x) for x in pc.l2_vel_lags_s)
        return cls(
            float(pc.l2_max_accel_mps2) ** 2,
            float(pc.l2_q_fallback),
            float(pc.l2_sigma_v_fallback_mps),
            float(pc.l2_move_sigma_v_fallback_mps),
            float(pc.l2_move_t_fallback_s),
            float(pc.l2_robust_nu),
            int(pc.l2_robust_iters),
            float(pc.init_speed_sigma_mps),
            float(pc.noise_min_track_s),
            float(pc.l2_state_s),
            (lo, hi),
            float(pc.l2_vel_diff_s),
            tuple(float(x) for x in pc.l2_move_horizons_s),
            int(pc.l2_motion_max_tracklets),
            int(pc.l2_motion_min_samples),
        )

    def fallback(self, cont_q: float | None = None) -> MotionModel:
        q = self.cont_q0 if cont_q is None else cont_q
        return MotionModel(self.fit_q, q, self.sv0, self.move_sv0, self.move_t0, self.nu, self.iters, self.speed_sigma)


def horizon_pairs(trs, m: MotionModel, mc: MotionConfig) -> dict[str, np.ndarray]:
    """Within-tracklet prediction pairs: a robust fit over `state_s` ending at t1 (every 0.5 s) -> (dt, fitted
    state s0 (N, 4) and covariance p0 (N, 4, 4), target position z (N, 2) at t1 + g and its covariance r)."""
    rows: dict[str, list] = {"dt": [], "s0": [], "p0": [], "z": [], "r": []}
    for tr in trs:
        t = np.asarray(tr.times, float)
        xy = np.asarray(tr.xy, float)
        cov = np.asarray(tr.cov, float)
        cuts = np.asarray(tr.cuts, bool)
        for t1 in np.arange(t[0] + mc.state_s, t[-1], 0.5):
            i1 = int(np.searchsorted(t, t1, side="right")) - 1
            i0 = int(np.searchsorted(t, t[i1] - mc.state_s))
            if i1 - i0 < 3 or cuts[i1]:
                continue
            s0, p0 = robust_fit(t[i0 : i1 + 1], xy[i0 : i1 + 1], cov[i0 : i1 + 1], m)
            for g in mc.horizons:
                j = int(np.searchsorted(t, t[i1] + g))
                if j >= len(t) or abs(t[j] - (t[i1] + g)) > 0.05 or cuts[j]:
                    continue
                for k, v in (("dt", t[j] - t[i1]), ("s0", s0), ("p0", p0), ("z", xy[j]), ("r", cov[j])):
                    rows[k].append(v)
    return {k: np.asarray(v, float) for k, v in rows.items()}


def continue_logpdf(hp: dict[str, np.ndarray], q: float) -> np.ndarray:
    """log density of the targets under "continue" (CV prediction of the fitted state with process noise q)."""
    dt = hp["dt"]
    s0, p0 = hp["s0"], hp["p0"]
    mean = s0[:, :2] + dt[:, None] * s0[:, 2:]
    pxx, pxv, pvv = p0[:, :2, :2], p0[:, :2, 2:], p0[:, 2:, 2:]
    d1 = dt[:, None, None]
    cov = pxx + d1 * (pxv + np.swapaxes(pxv, 1, 2)) + d1**2 * pvv + (q * d1**3 / 3.0) * np.eye(2)[None]
    return gauss_logpdf(hp["z"] - mean, cov + hp["r"])


def fit_mixture(hp: dict[str, np.ndarray], grid_q, grid_sv, grid_t) -> tuple[float, float, float]:
    """ML (cont_q, move_sv, move_t) of the two-regime mixture on within-tracklet pairs (grid search)."""
    g = hp["dt"]
    base = hp["p0"][:, :2, :2] + hp["r"]
    d = hp["z"] - hp["s0"][:, :2]
    eye = np.eye(2)[None]
    lns = [gauss_logpdf(d, base + (msv * g)[:, None, None] ** 2 * eye) for msv in grid_sv]
    pis = [-np.expm1(-g / mt) for mt in grid_t]
    best = (-np.inf, float(grid_q[0]), float(grid_sv[0]), float(grid_t[0]))
    for q in grid_q:
        lc = continue_logpdf(hp, float(q))
        for msv, ln in zip(grid_sv, lns, strict=True):
            for mt, pi in zip(grid_t, pis, strict=True):
                ll = float(np.sum(np.logaddexp(np.log1p(-pi) + lc, np.log(pi) + ln)))
                if ll > best[0]:
                    best = (ll, float(q), float(msv), float(mt))
    return best[1], best[2], best[3]


def estimate_motion(trs, mc: MotionConfig, until_t: float) -> MotionModel:
    """Session motion model (module docstring) from confirmed tracklets >= `min_track_s` starting before `until_t`;
    the fallbacks where the session gives too little."""
    m = mc.fallback()
    trs = [tr for tr in trs if tr.duration >= mc.min_track_s and tr.start_t < until_t]
    trs = sorted(trs, key=lambda tr: (-tr.duration, tr.start_t))[: mc.max_tracklets]
    if len(trs) < 2:
        return m
    step = 0.05
    lags = np.arange(mc.lags[0], mc.lags[1] + 1e-9, step)
    c, nv = velocity_acov(trs, step, lags, mc.diff_s)
    ok = np.isfinite(c) & (c > 0)
    sv = m.sv
    if ok.sum() >= 4 and nv >= mc.min_samples:
        slope, icpt = np.polyfit(lags[ok], np.log(c[ok]), 1)  # log C(lag) = log sv^2 - lag / tau
        if slope < 0:
            sv = float(np.sqrt(np.exp(icpt)))
    hp = horizon_pairs(trs, m, mc)
    q, move_sv, move_t = m.cont_q, m.move_sv, m.move_t
    if len(hp["dt"]) >= mc.min_samples:
        q, move_sv, move_t = fit_mixture(
            hp,
            0.25 * 2.0 ** np.arange(0, 8.01, 0.5),
            0.125 * 2.0 ** np.arange(0, 5.01, 0.25),
            0.125 * 2.0 ** np.arange(0, 11.01, 0.25),
        )
    return MotionModel(m.fit_q, q, sv, move_sv, move_t, m.nu, m.iters, m.speed_sigma)
