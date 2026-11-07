"""S1 (F-M2-50): the L1 measurement model of foot points, fitted per session.

The pixel noise of a foot point is not one isotropic constant: it depends on the axis (u is the box centre, v the box
bottom) and on how fast the person moves. Per session, sigma_u and sigma_v are fitted per speed bin (the tracklet's
filtered, causal ground speed; bins `l1_noise_speed_edges_mps`), jointly with L1's own white-acceleration density q
(also per speed bin: a still person and a running one do not accelerate alike), by maximum likelihood on the L1
filter's one-step innovations over confirmed tracklets >= `noise_min_track_s` of the first `l2_window_s` (I4), with
a continuous search on the log parameters (L-BFGS-B; the finite-difference gradient is one batched replay of all
perturbed models). The configured isotropic floor `meas_sigma_min_m` is kept only if it improves the held-out
log-likelihood (fit on every other segment, tested on the rest) by >= `l1_noise_floor_nats`.

R of a tracklet-candidate pair = J diag(su(b)^2, sv(b)^2) J^T + floor^2 I (+ the cut-ray term of a cut box, its own
model), J the camera Jacobian at the foot pixel, b the tracklet's speed bin; a box touching a side edge keeps
su >= half its visible width. A tracklet with fewer than `tracklet_confirm_hits` samples (no speed yet) and a box
without a tracklet use the sample-share mixture of the bins (variances and q).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import minimize

from .candidates import Candidate

LOG2PI = float(np.log(2.0 * np.pi))


@dataclass(frozen=True)
class FootNoise:
    su: tuple[float, ...]  # px, per speed bin
    sv: tuple[float, ...]
    floor: float  # m
    q: tuple[float, ...]  # L1 white-acceleration spectral density per speed bin (m^2/s^3)
    edges: tuple[float, ...]  # speed-bin edges (m/s); the bins blend over `soft` m/s (a smooth fit of speed)
    share: tuple[float, ...]  # sample share per bin (mixture for a sample without a speed)
    fitted: bool = False
    gu: float = 0.0  # sigma_u grows as (box width / w_ref)^gu (detector error scales with the box)
    gv: float = 0.0
    w_ref: float = 1.0  # px: median box width of the fit samples
    ku: float = 0.0  # variance + (ku * dw)^2 px^2, dw = |box-width change| from the tracklet's last box (px)
    kv: float = 0.0
    soft: float = 0.1  # m/s: logistic width of the bin transitions

    def size(self, width: float) -> tuple[float, float]:
        """Variance factors (u, v) of a box of this width."""
        f = width / self.w_ref if np.isfinite(width) and width > 0 else 1.0
        return f ** (2 * self.gu), f ** (2 * self.gv)

    @classmethod
    def from_config(cls, pc) -> FootNoise:
        edges = tuple(float(e) for e in pc.l1_noise_speed_edges_mps)
        nb = len(edges) + 1
        s, q = float(pc.meas_sigma_px), float(pc.kalman_q)
        return cls(
            (s,) * nb,
            (s,) * nb,
            float(pc.meas_sigma_min_m),
            (q,) * nb,
            edges,
            (1.0 / nb,) * nb,
            soft=float(pc.l1_noise_speed_soft_mps),
        )

    def weights(self, speed: float | None) -> np.ndarray:
        """Blend weights of the speed bins at this speed (None: the sample shares)."""
        if speed is None:
            return np.asarray(self.share, float)
        return bin_weights(np.asarray([float(speed)]), self.edges, self.soft)[0]

    def variances(self, speed: float | None) -> tuple[float, float]:
        """(su^2, sv^2) at this filtered speed; None = the share-weighted mixture."""
        w = self.weights(speed)
        return float(w @ np.square(self.su)), float(w @ np.square(self.sv))

    def q_of(self, speed: float | None) -> float:
        return float(self.weights(speed) @ np.asarray(self.q, float))

    @property
    def px_sigma(self) -> float:
        """A single pixel sigma for pixel tolerances (the larger mixture axis)."""
        return float(np.sqrt(max(self.variances(None))))

    def r(self, c: Candidate, speed: float | None, default_r: np.ndarray, prev_w: float = float("nan")) -> np.ndarray:
        """Measurement covariance of candidate c for a tracklet at this filtered speed (None: no speed known) whose
        last box was `prev_w` px wide (NaN: none)."""
        if not self.fitted or c.jac is None:
            return default_r if c.cov is None else c.cov  # the configured model: the candidate's own covariance
        su2, sv2 = self.variances(speed)
        fu, fv = self.size(c.width)
        su2, sv2 = su2 * fu, sv2 * fv
        dw = shape_change(prev_w, c.width)
        su2, sv2 = su2 + (self.ku * dw) ** 2, sv2 + (self.kv * dw) ** 2
        if c.half_w > 0.0:
            su2 = max(su2, c.half_w**2)
        j = c.jac
        cov = su2 * np.outer(j[:, 0], j[:, 0]) + sv2 * np.outer(j[:, 1], j[:, 1]) + self.floor**2 * np.eye(2)
        if c.cov_cut is not None:
            cov = cov + c.cov_cut
        return cov if np.isfinite(cov).all() else np.eye(2) * 1e6

    def describe(self) -> dict:
        return {
            "su_px": [round(float(x), 3) for x in self.su],
            "sv_px": [round(float(x), 3) for x in self.sv],
            "q": [round(float(x), 3) for x in self.q],
            "floor_m": round(self.floor, 4),
            "size_exp_uv": [round(self.gu, 3), round(self.gv, 3)],
            "w_ref_px": round(self.w_ref, 1),
            "shape_k_uv": [round(self.ku, 3), round(self.kv, 3)],
            "share": [round(x, 3) for x in self.share],
            "edges_mps": list(self.edges),
        }


def bin_weights(speed: np.ndarray, edges, soft: float) -> np.ndarray:
    """(N, nb) logistic blend of the speed bins (rows sum to 1)."""
    e = np.asarray(edges, float)
    up = 1.0 / (1.0 + np.exp(-(np.asarray(speed, float)[:, None] - e[None, :]) / max(soft, 1e-6)))  # past edge i
    lo = np.concatenate([np.ones((len(up), 1)), up], axis=1)
    hi = np.concatenate([up, np.zeros((len(up), 1))], axis=1)
    return lo - hi


def shape_change(prev_w: float, w: float) -> float:
    """Box-width change |w - prev_w| in px (0 when either is unknown)."""
    if not (np.isfinite(prev_w) and np.isfinite(w) and w > 0 and prev_w > 0):
        return 0.0
    return abs(w - prev_w)


# --------------------------------------------------------------------------------------------- batched replay
@dataclass
class Samples:
    """Padded (T, B) arrays of tracklet segments for the batched replay of the L1 filter."""

    dt: np.ndarray  # (T, B) time since the previous sample (0 at k = 0)
    z: np.ndarray  # (T, B, 2)
    au: np.ndarray  # (T, B, 2, 2) outer(J_u, J_u)
    av: np.ndarray  # (T, B, 2, 2)
    extra: np.ndarray  # (T, B, 2, 2) cut-ray term
    hw2: np.ndarray  # (T, B) side-box sigma_u floor^2 (px^2)
    width: np.ndarray  # (T, B) box width (px)
    dw: np.ndarray  # (T, B) relative width change from the previous sample (`shape_change`)
    valid: np.ndarray  # (T, B) sample exists
    clean: np.ndarray  # (T, B) full box (not cut, not side): counts in the likelihood and the gate
    gap: np.ndarray  # (T, B) the previous sample is the previous processed frame (for autocorrelation)

    def select(self, cols: np.ndarray) -> Samples:
        return Samples(*(getattr(self, f)[:, cols] for f in Samples.__dataclass_fields__))

    def tile(self, m: int) -> Samples:
        return Samples(*(np.concatenate([getattr(self, f)] * m, axis=1) for f in Samples.__dataclass_fields__))


def samples(trs, max_len: int, step: float) -> Samples | None:
    """Segments of at most `max_len` samples of the tracklets (each segment restarts the filter)."""
    segs = []
    for tr in trs:
        meas = getattr(tr, "meas", None)
        if not meas or len(meas) != len(tr) or any(m is None or m[0] is None for m in meas):
            continue
        for k0 in range(0, len(tr), max_len):
            k1 = min(k0 + max_len, len(tr))
            if k1 - k0 >= 10:
                segs.append((tr, k0, k1))
    if not segs:
        return None
    t_n, b_n = max(k1 - k0 for _, k0, k1 in segs), len(segs)
    dt = np.zeros((t_n, b_n))
    z = np.zeros((t_n, b_n, 2))
    au = np.zeros((t_n, b_n, 2, 2))
    av = np.zeros((t_n, b_n, 2, 2))
    extra = np.zeros((t_n, b_n, 2, 2))
    hw2 = np.zeros((t_n, b_n))
    width = np.ones((t_n, b_n))
    dw = np.zeros((t_n, b_n))
    valid = np.zeros((t_n, b_n), bool)
    clean = np.zeros((t_n, b_n), bool)
    gap = np.zeros((t_n, b_n), bool)
    for i, (tr, k0, k1) in enumerate(segs):
        n = k1 - k0
        t = np.asarray(tr.times[k0:k1], float)
        dt[1:n, i] = np.diff(t)
        z[:n, i] = np.asarray(tr.xy[k0:k1], float)
        for k in range(n):
            j, hw, cc = tr.meas[k0 + k]
            au[k, i] = np.outer(j[:, 0], j[:, 0])
            av[k, i] = np.outer(j[:, 1], j[:, 1])
            if cc is not None:
                extra[k, i] = cc
            hw2[k, i] = hw**2
        wd = np.asarray(tr.widths[k0:k1], float)
        width[:n, i] = np.where(np.isfinite(wd) & (wd > 0), wd, np.nan)
        prev = np.r_[np.nan, wd[:-1]] if k0 == 0 else np.asarray(tr.widths[k0 - 1 : k1 - 1], float)
        dw[:n, i] = [shape_change(a, b) for a, b in zip(prev, wd, strict=True)]
        valid[:n, i] = True
        cuts = np.asarray(tr.cuts[k0:k1], bool)
        clean[:n, i] = ~cuts & (hw2[:n, i] == 0.0)
        gap[1:n, i] = np.diff(t) <= 1.5 * step
    return Samples(dt, z, au, av, extra, hw2, width, dw, valid, clean, gap)


@dataclass
class Replay:
    loglik: np.ndarray  # (T, B) per-sample innovation log-likelihood (0 where not counted)
    nis: np.ndarray  # (T, B)
    speed: np.ndarray  # (T, B) filtered speed used for the bin
    white: np.ndarray  # (T, B, 2) whitened innovation
    counted: np.ndarray  # (T, B) clean samples after the first `confirm_hits`


def _params(models: list[FootNoise], b_n: int) -> tuple[np.ndarray, ...]:
    """Per batch column (models x segments): su^2, sv^2, q per bin (C, nb), mixture (C, 3), floor^2 (C,)."""
    su2 = np.repeat(np.square([m.su for m in models]), b_n, axis=0)
    sv2 = np.repeat(np.square([m.sv for m in models]), b_n, axis=0)
    q = np.repeat(np.asarray([m.q for m in models], float), b_n, axis=0)
    mix = np.repeat(np.asarray([(*m.variances(None), m.q_of(None)) for m in models]), b_n, axis=0)
    fl2 = np.repeat(np.square([m.floor for m in models]), b_n)
    size = np.repeat(np.asarray([(m.gu, m.gv, m.w_ref, m.ku, m.kv) for m in models], float), b_n, axis=0)
    # one soft width per call (all models share it)
    return su2, sv2, q, mix, fl2, size


def replay_many(sm: Samples, models: list[FootNoise], speed_sigma: float, confirm_hits: int) -> Replay:
    """The L1 filter (CV Kalman; per pair R and q of the tracklet's speed bin, as in `TrackletBuilder`) run over
    the samples for every model at once: columns are (model, segment), model-major."""
    b0 = sm.z.shape[1]
    sm = sm.tile(len(models)) if len(models) > 1 else sm
    t_n, b_n = sm.dt.shape
    su2, sv2, qb, mix, fl2, size = _params(models, b0)
    ratio = np.where(np.isfinite(sm.width), sm.width, size[None, :, 2]) / size[None, :, 2]
    fu_all = ratio ** (2 * size[None, :, 0])  # (T, C) variance factors of the box size
    fv_all = ratio ** (2 * size[None, :, 1])
    au_all = (size[None, :, 3] * sm.dw) ** 2  # (T, C) additive variance of the box-shape change
    av_all = (size[None, :, 4] * sm.dw) ** 2
    edges = np.asarray(models[0].edges, float)
    soft = models[0].soft
    eye = np.eye(2)
    s = np.zeros((b_n, 4))
    pxx = np.zeros((b_n, 2, 2))
    pxv = np.zeros((b_n, 2, 2))
    pvv = np.zeros((b_n, 2, 2))
    out_ll = np.zeros((t_n, b_n))
    out_nis = np.zeros((t_n, b_n))
    out_sp = np.zeros((t_n, b_n))
    out_w = np.zeros((t_n, b_n, 2))
    for k in range(t_n):
        v = sm.valid[k]
        sp = np.hypot(s[:, 2], s[:, 3])
        if k < confirm_hits:
            u2, w2, q = mix[:, 0], mix[:, 1], mix[:, 2]
        else:
            wb = bin_weights(sp, edges, soft)
            u2, w2, q = np.sum(wb * su2, axis=1), np.sum(wb * sv2, axis=1), np.sum(wb * qb, axis=1)
        u2, w2 = u2 * fu_all[k] + au_all[k], w2 * fv_all[k] + av_all[k]
        u2 = np.maximum(u2, sm.hw2[k])
        r = u2[:, None, None] * sm.au[k] + w2[:, None, None] * sm.av[k] + fl2[:, None, None] * eye + sm.extra[k]
        if k == 0:
            s[:, :2] = sm.z[0]
            s[:, 2:] = 0.0
            pxx = r.copy()
            pvv = np.broadcast_to(eye * speed_sigma**2, (b_n, 2, 2)).copy()
            continue
        dt = np.where(v, sm.dt[k], 0.0)
        d1 = dt[:, None, None]
        qd = q[:, None, None]
        s[:, :2] += dt[:, None] * s[:, 2:]  # predict (CV, white acceleration q)
        pxx = pxx + d1 * (pxv + np.swapaxes(pxv, 1, 2)) + d1**2 * pvv + (qd * d1**3 / 3.0) * eye
        pxv = pxv + d1 * pvv + (qd * d1**2 / 2.0) * eye
        pvv = pvv + (qd * d1) * eye
        sm_ = pxx + r  # update
        det = sm_[:, 0, 0] * sm_[:, 1, 1] - sm_[:, 0, 1] * sm_[:, 1, 0]
        inv = np.empty_like(sm_)
        inv[:, 0, 0], inv[:, 1, 1] = sm_[:, 1, 1] / det, sm_[:, 0, 0] / det
        inv[:, 0, 1], inv[:, 1, 0] = -sm_[:, 0, 1] / det, -sm_[:, 1, 0] / det
        e = sm.z[k] - s[:, :2]
        nis = np.einsum("bi,bij,bj->b", e, inv, e)
        l11 = np.sqrt(sm_[:, 0, 0])  # whitened innovation (Cholesky of S)
        l21 = sm_[:, 1, 0] / l11
        l22 = np.sqrt(np.maximum(sm_[:, 1, 1] - l21**2, 1e-18))
        out_w[k, :, 0] = e[:, 0] / l11
        out_w[k, :, 1] = (e[:, 1] - l21 * out_w[k, :, 0]) / l22
        out_nis[k] = nis
        out_sp[k] = sp
        out_ll[k] = -0.5 * (nis + np.log(det) + 2 * LOG2PI)
        kx = pxx @ inv  # gain, position rows
        kv = np.swapaxes(pxv, 1, 2) @ inv  # gain, velocity rows
        upd = v[:, None]
        s[:, :2] = np.where(upd, s[:, :2] + np.einsum("bij,bj->bi", kx, e), s[:, :2])
        s[:, 2:] = np.where(upd, s[:, 2:] + np.einsum("bij,bj->bi", kv, e), s[:, 2:])
        m = upd[:, :, None]
        pxx_n = pxx - kx @ pxx
        pxv_n = pxv - kx @ pxv
        pvv_n = pvv - kv @ pxv
        pxx = np.where(m, 0.5 * (pxx_n + np.swapaxes(pxx_n, 1, 2)), pxx)
        pxv = np.where(m, pxv_n, pxv)
        pvv = np.where(m, 0.5 * (pvv_n + np.swapaxes(pvv_n, 1, 2)), pvv)
    counted = sm.valid & sm.clean & (np.arange(t_n)[:, None] >= confirm_hits)
    return Replay(np.where(counted, out_ll, 0.0), out_nis, out_sp, out_w, counted)


def replay(sm: Samples, model: FootNoise, speed_sigma: float, confirm_hits: int) -> Replay:
    return replay_many(sm, [model], speed_sigma, confirm_hits)


def loglik(sm: Samples, model: FootNoise, speed_sigma: float, hits: int) -> float:
    return float(np.sum(replay(sm, model, speed_sigma, hits).loglik))


# --------------------------------------------------------------------------------------------- fit
def _ties(speeds: np.ndarray, edges: tuple[float, ...], min_n: int) -> tuple[list[int], tuple[float, ...]]:
    """Free-parameter index of each bin (a bin with < min_n samples shares its nearest populated bin) and the
    sample share per bin."""
    b = np.searchsorted(np.asarray(edges, float), speeds, side="right")
    nb = len(edges) + 1
    cnt = np.bincount(b, minlength=nb)
    pop = [i for i in range(nb) if cnt[i] >= min_n] or [int(np.argmax(cnt))]
    tie = [pop.index(min(pop, key=lambda p: (abs(p - i), p))) for i in range(nb)]
    share = tuple(float(x) for x in cnt / max(cnt.sum(), 1))
    return tie, share


N_EXTRA = 4  # size exponents (gu, gv), shape-change factors (ku, kv)


def _model(theta: np.ndarray, base: FootNoise, tie: list[int], floor: float) -> FootNoise:
    """theta = (log su, log sv, log q) per free bin, then the size exponents (gu, gv), then (ku, kv)."""
    n = (len(theta) - N_EXTRA) // 3
    t = np.asarray(tie)
    ex = np.exp(theta[: 3 * n])
    su, sv, q = tuple(ex[:n][t]), tuple(ex[n : 2 * n][t]), tuple(ex[2 * n :][t])
    gu, gv = float(theta[3 * n]), float(theta[3 * n + 1])
    ku, kv = abs(float(theta[3 * n + 2])), abs(float(theta[3 * n + 3]))
    return FootNoise(su, sv, floor, q, base.edges, base.share, True, gu, gv, base.w_ref, ku, kv, base.soft)


def _fit_one(sm: Samples, x0: np.ndarray, base: FootNoise, tie, floor: float, ssig: float, hits: int, iters: int):
    """ML theta (log su, log sv, log q per free bin) for a fixed floor; returns (theta, model)."""
    b_n = sm.z.shape[1]
    n = max(int(np.sum(replay(sm, base, ssig, hits).counted)), 1)
    h = 1e-4

    def fg(theta: np.ndarray) -> tuple[float, np.ndarray]:
        thetas = [theta] + [theta + h * e for e in np.eye(len(theta))]
        rp = replay_many(sm, [_model(t, base, tie, floor) for t in thetas], ssig, hits)
        ll = rp.loglik.reshape(rp.loglik.shape[0], len(thetas), b_n).sum(axis=(0, 2))
        f = -ll / n
        if not np.isfinite(f).all():
            return 1e9, np.zeros_like(theta)
        return float(f[0]), (f[1:] - f[0]) / h

    bounds = [(-7.0, 7.0)] * (len(x0) - N_EXTRA) + [(-1.0, 2.0)] * 2 + [(0.0, 5.0)] * 2
    res = minimize(fg, x0, jac=True, method="L-BFGS-B", bounds=bounds, options={"maxiter": iters})
    return res.x, _model(res.x, base, tie, floor)


def fit_foot_noise(trs, pc, step: float) -> FootNoise | None:
    """Session measurement model (module docstring); None with fewer than two usable segments."""
    base = FootNoise.from_config(pc)
    hits = int(pc.tracklet_confirm_hits)
    ssig = float(pc.init_speed_sigma_mps)
    trs = sorted(trs, key=lambda tr: (-len(tr), tr.start_t))[: int(pc.l1_noise_max_tracklets)]
    sm = samples(trs, int(pc.l1_noise_max_samples), step)
    if sm is None or sm.z.shape[1] < 2:
        return None
    rp = replay(sm, base, ssig, hits)
    tie, share = _ties(rp.speed[rp.counted], base.edges, int(pc.l1_noise_min_bin_samples))
    w_ref = float(np.nanmedian(np.where(rp.counted, sm.width, np.nan)))
    base = FootNoise(base.su, base.sv, base.floor, base.q, base.edges, share, True, 0.0, 0.0, w_ref, soft=base.soft)
    n_free = max(tie) + 1
    x0 = np.r_[
        np.log(np.r_[np.full(n_free, base.su[0]), np.full(n_free, base.sv[0]), np.full(n_free, base.q[0])]),
        0,
        0,
        0.3,
        0.3,
    ]
    iters = int(pc.l1_noise_fit_iters)
    cols = np.arange(sm.z.shape[1])
    half_a, half_b = sm.select(cols % 2 == 0), sm.select(cols % 2 == 1)
    floor = 0.0
    th0, m0 = _fit_one(half_a, x0, base, tie, 0.0, ssig, hits, iters)
    th1, m1 = _fit_one(half_a, th0, base, tie, base.floor, ssig, hits, iters)
    gain = loglik(half_b, m1, ssig, hits) - loglik(half_b, m0, ssig, hits)
    if gain >= float(pc.l1_noise_floor_nats):
        floor, x0 = base.floor, th1
    else:
        x0 = th0
    _, model = _fit_one(sm, x0, base, tie, floor, ssig, hits, iters)
    rp = replay(sm, model, ssig, hits)  # the shares of the fitted model's own speeds (mixture without a speed)
    share = _ties(rp.speed[rp.counted], base.edges, 1)[1]
    return replace(model, share=share)
