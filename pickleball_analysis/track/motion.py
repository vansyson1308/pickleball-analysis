"""S2 (F-M2-51): the L2 motion model - what L2 believes about a person between and at the ends of his tracklets.

Human motion over a gap is a two-regime mixture (round 11): the person carries on (or keeps standing), or he starts
a new move. Per gap g:
- "continue", probability 1 - pi(g): the end state of the last `l2_state_s` (a robust constant-velocity fit, white
  acceleration `fit_q`) propagated with the gap process noise `cont_q`;
- "new move", probability pi(g) = 1 - exp(-g / move_t): from the end position with a velocity redrawn from the
  session's move-speed distribution N(0, move_sv^2 I) per axis.
`sv`, the population velocity sigma (the velocity of "a new person"), is fitted to the velocity autocovariance of the
first-window tracklets at lags where the foot-point noise has decorrelated (`estimate_motion`). `cont_q`, `move_sv`,
`move_t`, the end-position error and one temperature per gap class on the motion log-LR are derived fallbacks (config,
labelled scenegen scenes with unseen seeds): a per-session fit on the first window's unambiguous pairs is selected on
the very quantity being estimated and collapses (rule R15, QC round 15). `fit_temperature` is the derivation tool.

State fits are robust: per-sample covariance `Tracklet.cov`, Student-t IRLS on the one-step innovations (real foot
points are a peaked, heavy-tailed mixture).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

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
    temps: tuple[float, float, float] = (1.0, 1.0, 1.0)  # motion log-LR temperature per gap class (short/mid/long)
    end_sigma: float = 0.0  # m: extra position error of a tracklet's end / start state (Gaussian part), per end
    out_w: float = 0.0  # Q1: P(an end / start position is a box jump) per end (broad component of the end error)
    out_sigma: float = 0.0  # Q1: m, per-axis sigma of a box jump
    class_edges: tuple[float, float] = (1.0, 5.0)  # s: short < 1 <= mid < 5 <= long

    def pi(self, g: float) -> float:
        return float(-np.expm1(-max(g, 0.0) / self.move_t))

    def gap_class(self, g: float) -> int:
        return int(np.searchsorted(self.class_edges, g, side="right"))

    def temp(self, g: float) -> float:
        return self.temps[self.gap_class(g)]

    def end_combos(self) -> list[tuple[float, float]]:
        """(log weight, extra position variance per axis) of the two ends' errors (Q1): each end is a box jump with
        probability `out_w` (sigma `out_sigma`), else Gaussian (`end_sigma`); without jumps one exact component."""
        e0, e1 = self.end_sigma**2, self.out_sigma**2
        w = self.out_w
        if w <= 0.0:
            return [(0.0, 2.0 * e0)]
        return [
            (2.0 * float(np.log1p(-w)), 2.0 * e0),
            (float(np.log(2.0 * w * (1.0 - w))), e0 + e1),
            (2.0 * float(np.log(w)), 2.0 * e1),
        ]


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
    end_sigma0: float
    out_w0: float
    out_sigma0: float
    nu: float
    iters: int
    speed_sigma: float
    min_track_s: float
    state_s: float
    lags: tuple[float, float]  # velocity autocovariance lags fitted (s)
    diff_s: float  # finite-difference span of the velocities (s)
    max_tracklets: int
    min_samples: int  # velocity samples needed to estimate sv
    min_pairs: int  # unambiguous cross-gap pairs needed to fit the S5 gap body
    app_lr_min: float  # an unambiguous pair's appearance LR (where both sides have descriptors)
    class_edges: tuple[float, float]
    temps0: tuple[float, float, float] = (1.0, 1.0, 1.0)  # fallback temperatures per gap class (S5)

    @classmethod
    def from_config(cls, pc) -> MotionConfig:
        lo, hi = (float(x) for x in pc.l2_vel_lags_s)
        return cls(
            float(pc.l2_max_accel_mps2) ** 2,
            float(pc.l2_q_fallback),
            float(pc.l2_sigma_v_fallback_mps),
            float(pc.l2_move_sigma_v_fallback_mps),
            float(pc.l2_move_t_fallback_s),
            float(pc.l2_end_pos_sigma_m),
            float(pc.l2_end_jump_weight),
            float(pc.l2_end_jump_sigma_m),
            float(pc.l2_robust_nu),
            int(pc.l2_robust_iters),
            float(pc.init_speed_sigma_mps),
            float(pc.noise_min_track_s),
            float(pc.l2_state_s),
            (lo, hi),
            float(pc.l2_vel_diff_s),
            int(pc.l2_motion_max_tracklets),
            int(pc.l2_motion_min_samples),
            int(pc.l2_motion_min_pairs),
            float(pc.l2_motion_pair_app_lr),
            (1.0, float(pc.l2_long_gap_s)),
            tuple(float(x) for x in pc.l2_motion_temp_fallback),
        )

    def fallback(self, cont_q: float | None = None) -> MotionModel:
        q = self.cont_q0 if cont_q is None else cont_q
        return MotionModel(
            self.fit_q,
            q,
            self.sv0,
            self.move_sv0,
            self.move_t0,
            self.nu,
            self.iters,
            self.speed_sigma,
            class_edges=self.class_edges,
            end_sigma=self.end_sigma0,
            out_w=self.out_w0,
            out_sigma=self.out_sigma0,
            temps=self.temps0,
        )


def estimate_motion(trs, mc: MotionConfig, until_t: float) -> MotionModel:
    """The fallback model with the session's population velocity sigma from confirmed tracklets >= `min_track_s`
    starting before `until_t` (every other parameter is a derived fallback, R15)."""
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
    return replace(m, sv=sv)


def fit_temperature(d: np.ndarray, grid=None) -> float:
    """Temperature T maximising sum log sigmoid(T d) over pairwise log-LR differences d = cost(other) - cost(true)."""
    grid = 2.0 ** np.arange(-4, 2.01, 0.125) if grid is None else grid
    d = np.clip(np.asarray(d, float), -60, 60)
    ll = [float(-np.sum(np.logaddexp(0.0, -t * d))) for t in grid]
    return float(grid[int(np.argmax(ll))])
