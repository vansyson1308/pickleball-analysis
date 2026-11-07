"""S3 (F-M2-54): an empirical appearance likelihood ratio, calibrated per session without labels.

The Hellinger distance h between two descriptor blocks is turned into log LR(same / different) by isotonic
regression (pool adjacent violators, LR non-increasing in h) on the session's same- and different-person distance
samples, each class weighted 1 / n so that the fitted share is the posterior under equal priors, i.e. LR / (1 + LR).
Between the pooled blocks the log-LR is interpolated linearly in h, constant beyond the ends. It is capped at what
the sample supports: |log LR| <= log of the number of samples on the scarce side.

`pairwise_calibration` is the gate measure (P2 form): for a same-person sample s and a different-person sample d,
x = llr(s) - llr(d) claims log-odds that s (not d) is the same-person pair; symmetrised pairs (x, 1), (-x, 0) are
binned by x and the empirical share is compared with sigmoid(x).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

BIN_EDGES = (-np.inf, -4.0, -2.0, -1.0, 0.0, 1.0, 2.0, 4.0, np.inf)


@dataclass(frozen=True)
class EmpiricalLR:
    h: np.ndarray  # knot distances (ascending)
    llr: np.ndarray  # log LR at the knots (non-increasing)
    cap: float

    @classmethod
    def fit(cls, same, diff) -> EmpiricalLR:
        s = np.asarray(same, float)
        d = np.asarray(diff, float)
        if not len(s) or not len(d):
            raise ValueError("EmpiricalLR needs same- and different-person samples")
        cap = float(np.log(min(len(s), len(d))))
        x = np.r_[s, d]
        y = np.r_[np.ones(len(s)), np.zeros(len(d))]
        w = np.r_[np.full(len(s), 1.0 / len(s)), np.full(len(d), 1.0 / len(d))]
        o = np.argsort(x, kind="stable")
        x, y, w = x[o], y[o], w[o]
        p, xc = _pav_decreasing(x, y, w)
        eps = np.exp(-cap) / (1.0 + np.exp(-cap))
        llr = np.log(np.clip(p, eps, 1 - eps) / np.clip(1 - p, eps, 1 - eps))
        return cls(xc, np.clip(llr, -cap, cap), cap)

    def __call__(self, h: float | np.ndarray) -> float | np.ndarray:
        out = np.interp(h, self.h, self.llr)
        return float(out) if np.ndim(out) == 0 else out


def _pav_decreasing(x: np.ndarray, y: np.ndarray, w: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Weighted isotonic (non-increasing in x) fit; per pooled block (value, weighted mean x). Ties in x pool first."""
    blocks: list[list[float]] = []  # [sum w y, sum w, sum w x]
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
    return p, xc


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
