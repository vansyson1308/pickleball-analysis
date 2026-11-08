"""S3 (F-M2-54): an empirical appearance likelihood ratio, calibrated per session without labels.

The Hellinger distance h between two descriptor blocks is turned into log LR(same / different), non-increasing in h,
from the session's same- and different-person distance samples, each class weighted 1 / n so that the fitted share is
the posterior under equal priors, i.e. LR / (1 + LR). The model is smooth and chosen per session (round 15: plain
PAV overfits the scarce class): the candidates are
- logistic in h: llr = a + b h, b <= 0;
- a monotone (non-increasing) piecewise-linear spline in h with 1 .. `knots_max` interior knots at quantiles of the
  pooled sample, flat beyond the sample's range;
- isotonic regression (PAV) with a minimum block weight (each pooled block holds >= that share of the total weight),
  interpolated linearly between the blocks' weighted mean distances;
and, by K-fold cross-validated (class-balanced) log loss on the session's own samples, the simplest one within one
standard error of the best (the one-SE rule; candidates in the order above) is refitted on all of them. The folds are contiguous runs of each class's samples in the order given (samples of one tracklet or
pair are adjacent, so a fold holds out whole tracklets rather than near-copies of the training samples). The log-LR is
capped at what the sample supports: |log LR| <= log of the number of samples on the scarce side.

`pairwise_calibration` is the gate measure (P2 form): for a same-person sample s and a different-person sample d,
x = llr(s) - llr(d) claims log-odds that s (not d) is the same-person pair; symmetrised pairs (x, 1), (-x, 0) are
binned by x and the empirical share is compared with sigmoid(x).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize

BIN_EDGES = (-np.inf, -4.0, -2.0, -1.0, 0.0, 1.0, 2.0, 4.0, np.inf)
GRID = np.linspace(0.0, 1.0, 401)  # Hellinger distances lie in [0, 1]; every model is stored on this grid
# defaults = config/default.yaml players.l2_app_lr_* (the probe API `EmpiricalLR.fit(same, diff)` uses them)
FOLDS = 5
KNOTS_MAX = 4
MIN_BLOCKS = (0.05, 0.1, 0.2)


@dataclass(frozen=True)
class EmpiricalLR:
    h: np.ndarray  # knot distances (ascending)
    llr: np.ndarray  # log LR at the knots (non-increasing)
    cap: float
    kind: str = "isotonic"  # the model the session's cross-validation chose
    cv_loss: dict | None = None  # CV log loss per candidate (reported)

    @classmethod
    def fit(cls, same, diff, folds: int = FOLDS, knots_max: int = KNOTS_MAX, min_blocks=MIN_BLOCKS) -> EmpiricalLR:
        s = np.asarray(same, float)
        d = np.asarray(diff, float)
        if not len(s) or not len(d):
            raise ValueError("EmpiricalLR needs same- and different-person samples")
        cap = float(np.log(min(len(s), len(d))))
        cands = _candidates(knots_max, min_blocks)
        k = min(folds, len(s), len(d))
        folds_loss = {name: _cv_loss(f, s, d, k) for name, f in cands.items()} if k >= 2 else {}
        best = _one_se_choice(folds_loss)
        llr = np.clip(cands[best](s, d), -cap, cap)
        return cls(GRID.copy(), llr, cap, best, {n: round(float(np.mean(v)), 4) for n, v in folds_loss.items()})

    def __call__(self, h: float | np.ndarray) -> float | np.ndarray:
        out = np.interp(h, self.h, self.llr)
        return float(out) if np.ndim(out) == 0 else out


def _candidates(knots_max: int, min_blocks) -> dict:
    """name -> fit(same, diff) returning the log-LR on GRID."""
    out = {"logistic": _fit_logistic}  # in complexity order (the one-SE rule takes the first close enough)
    for m in range(1, int(knots_max) + 1):
        out[f"spline{m}"] = lambda s, d, m=m: _fit_spline(s, d, m)
    for w in sorted(min_blocks, reverse=True):
        out[f"isotonic{w:g}"] = lambda s, d, w=w: _fit_isotonic(s, d, float(w))
    return out


def _weights(s: np.ndarray, d: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x = np.r_[s, d]
    y = np.r_[np.ones(len(s)), np.zeros(len(d))]
    w = np.r_[np.full(len(s), 1.0 / len(s)), np.full(len(d), 1.0 / len(d))]
    return x, y, w


def _balanced_loss(llr_s: np.ndarray, llr_d: np.ndarray) -> float:
    """Class-balanced log loss: mean -log sigmoid(llr) over same + mean -log sigmoid(-llr) over different."""
    return float(np.mean(np.logaddexp(0.0, -llr_s)) + np.mean(np.logaddexp(0.0, llr_d)))


def _one_se_choice(folds_loss: dict) -> str:
    """The simplest candidate (dict order = complexity order) whose mean CV loss is within one standard error of the
    best one's (Breiman's one-standard-error rule): differences inside the folds' noise do not buy flexibility."""
    if not folds_loss:
        return "logistic"
    mean = {n: float(np.mean(v)) for n, v in folds_loss.items()}
    best = min(mean, key=mean.get)
    v = np.asarray(folds_loss[best])
    se = float(np.std(v, ddof=1) / np.sqrt(len(v))) if len(v) > 1 else 0.0
    return next(n for n in folds_loss if mean[n] <= mean[best] + se)


def _cv_loss(fit, s: np.ndarray, d: np.ndarray, k: int) -> list[float]:
    """Per-fold held-out class-balanced log loss (contiguous folds of each class)."""
    fs, fd = np.array_split(np.arange(len(s)), k), np.array_split(np.arange(len(d)), k)
    out = []
    for i in range(k):
        ms, md = np.ones(len(s), bool), np.ones(len(d), bool)
        ms[fs[i]] = False
        md[fd[i]] = False
        llr = fit(s[ms], d[md])
        cap = float(np.log(min(ms.sum(), md.sum())))
        g = np.clip(llr, -cap, cap)
        out.append(_balanced_loss(np.interp(s[fs[i]], GRID, g), np.interp(d[fd[i]], GRID, g)))
    return out


def _fit_linear_basis(basis_x: np.ndarray, x, y, w, n_free: int) -> np.ndarray:
    """Weighted logistic fit of llr = B theta; theta[:n_free] free, the rest <= 0 (decrements). Convex."""

    def f(th):
        z = basis_x @ th
        sgn = 2 * y - 1
        loss = float(np.sum(w * np.logaddexp(0.0, -sgn * z)))
        grad = basis_x.T @ (w * (-sgn) * np.exp(-np.logaddexp(0.0, sgn * z)))
        return loss, grad

    nb = basis_x.shape[1]
    bounds = [(None, None)] * n_free + [(None, 0.0)] * (nb - n_free)
    res = minimize(f, np.zeros(nb), jac=True, method="L-BFGS-B", bounds=bounds)
    return res.x


def _fit_logistic(s: np.ndarray, d: np.ndarray) -> np.ndarray:
    x, y, w = _weights(s, d)
    th = _fit_linear_basis(np.c_[np.ones(len(x)), x], x, y, w, 1)
    return th[0] + th[1] * GRID


def _ramp_basis(x: np.ndarray, knots: np.ndarray) -> np.ndarray:
    """Columns: 1, then for each segment [k_j, k_j+1] the share of it below x (0 .. 1): llr = a + sum theta_j r_j."""
    cols = [np.ones(len(x))]
    for k0, k1 in zip(knots[:-1], knots[1:], strict=True):
        cols.append(np.clip((x - k0) / max(k1 - k0, 1e-9), 0.0, 1.0))
    return np.column_stack(cols)


def _fit_spline(s: np.ndarray, d: np.ndarray, m: int) -> np.ndarray:
    x, y, w = _weights(s, d)
    knots = np.unique(np.quantile(x, np.linspace(0.0, 1.0, m + 2)))
    if len(knots) < 2:
        return _fit_logistic(s, d)
    th = _fit_linear_basis(_ramp_basis(x, knots), x, y, w, 1)
    return _ramp_basis(GRID, knots) @ th


def _fit_isotonic(s: np.ndarray, d: np.ndarray, min_block: float) -> np.ndarray:
    x, y, w = _weights(s, d)
    o = np.argsort(x, kind="stable")
    p, xc, wb = _pav_decreasing(x[o], y[o], w[o])
    p, xc = _merge_small(p, xc, wb, min_block * float(w.sum()))
    eps = 1e-9
    llr = np.log(np.clip(p, eps, 1 - eps) / np.clip(1 - p, eps, 1 - eps))
    return np.interp(GRID, xc, llr)


def _merge_small(p: np.ndarray, xc: np.ndarray, wb: np.ndarray, wmin: float) -> tuple[np.ndarray, np.ndarray]:
    """Merge the lightest block into its lighter neighbour until every block weighs >= wmin (stays monotone)."""
    p, xc, wb = list(p), list(xc), list(wb)
    while len(wb) > 1 and min(wb) < wmin:
        i = int(np.argmin(wb))
        j = i - 1 if i == len(wb) - 1 or (i > 0 and wb[i - 1] <= wb[i + 1]) else i + 1
        a, b = min(i, j), max(i, j)
        wt = wb[a] + wb[b]
        p[a] = (p[a] * wb[a] + p[b] * wb[b]) / wt
        xc[a] = (xc[a] * wb[a] + xc[b] * wb[b]) / wt
        wb[a] = wt
        del p[b], xc[b], wb[b]
    return np.array(p), np.array(xc)


def _pav_decreasing(x: np.ndarray, y: np.ndarray, w: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Weighted isotonic (non-increasing in x) fit; per pooled block (value, weighted mean x, weight). Ties pool."""
    blocks: list[list[float]] = []  # [sum w y, sum w, sum w x, last x]
    for xi, yi, wi in zip(x, y, w, strict=True):
        if blocks and blocks[-1][3] == xi:
            b = blocks[-1]
            b[0] += wi * yi
            b[1] += wi
            b[2] += wi * xi
        else:
            blocks.append([wi * yi, wi, wi * xi, xi])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] <= blocks[-1][0] / blocks[-1][1]:
            b = blocks.pop()
            a = blocks[-1]
            a[0] += b[0]
            a[1] += b[1]
            a[2] += b[2]
            a[3] = b[3]
    p = np.array([b[0] / b[1] for b in blocks])
    xc = np.array([b[2] / b[1] for b in blocks])
    wb = np.array([b[1] for b in blocks])
    return p, xc, wb


def pairwise_calibration(llr_same, llr_diff, max_pairs: int = 200_000, seed: int = 0) -> dict:
    """Max |empirical - sigmoid| over bins with >= 10 symmetrised pairs, the bins, and the number of pairs."""
    s = np.asarray(llr_same, float)
    d = np.asarray(llr_diff, float)
    if not len(s) or not len(d):
        return {"pairs": 0, "max_err": 0.0, "bins": []}
    if len(s) * len(d) <= max_pairs:
        x = (s[:, None] - d[None, :]).ravel()
    else:
        rng = np.random.default_rng(seed)
        x = s[rng.integers(0, len(s), max_pairs)] - d[rng.integers(0, len(d), max_pairs)]
    xx = np.r_[x, -x]
    yy = np.r_[np.ones(len(x)), np.zeros(len(x))]
    bins = []
    for lo, hi in zip(BIN_EDGES, BIN_EDGES[1:], strict=False):
        m = (xx >= lo) & (xx < hi)
        if m.sum() >= 10:
            pred = float(np.mean(1.0 / (1.0 + np.exp(-xx[m]))))
            bins.append(
                {"bin": [lo, hi], "n": int(m.sum()), "pred": round(pred, 3), "emp": round(float(yy[m].mean()), 3)}
            )
    err = max((abs(b["pred"] - b["emp"]) for b in bins), default=0.0)
    return {"pairs": len(x), "max_err": round(float(err), 3), "bins": bins}
