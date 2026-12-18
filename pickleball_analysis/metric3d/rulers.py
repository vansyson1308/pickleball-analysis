"""MAGE (arXiv:2612.17342) — metric scale from "accidental rulers".

Model (§3): a measurement ``y_i`` of a ruler in relative units (px, or relative depth) relates to its metric length
``x_i`` by one global scale, ``x_i = s · y_i``, no shift. With θ = log s the posterior is (Eq. 1)

    p(θ | Y) ∝ p0(θ) · Π_i q_i(θ + log y_i)

where ``q_i`` is the density of log x_i. The estimate is the MAP (Eq. 2, S2), p0 uniform.

Size models (§3.1):
* known size        (Eq. 3)  log x ~ Student-t(log L, λ0², ν0); several variants → equal-weight mixture.
* known distribution (Eq. 4) log x ~ N(log L, σ²).
* sample-based      (Eq. 5)  μ = mean(log L_j), ν = M − 1, λ² = (M + 1) / (M (M − 1)) · Σ (log L_j − μ)².

Measurement noise (App. A.1): 0.08 (log units) in quadrature, plus endpoint noise √2 · σ_px / ℓ with σ_px = 1 px and
ℓ the segment length in px. Fusion: one proposal c_i per ruler (log L − log y, or μ − log y); RANSAC over the
proposals with an inlier ratio of 1.1 when there are ≥ 4 measurements, otherwise all are kept; repeated
measurements of one track are combined by geometric mean; the objective is maximised by a grid of 6,001 log-spaced
points, then golden-section refinement. The posterior variance of θ is the quality measure (§4, Fig. 7).

Not stated in the paper, chosen here (docs/METRIC3D.md): λ0 = 0.01 and ν0 = 3 for a known size; the noise added in
quadrature to the scale of each density; "inlier ratio 1.1" read as max(c_i / c_j) ≤ 1.1 in linear scale, i.e.
|c_i − c_j| ≤ log 1.1; RANSAC hypotheses = every proposal (deterministic, N is small); the grid spans 6 decades
centred on the median proposal (the paper's 10⁻³…10³ is for relative depth ≈ 1, our px units are not).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.special import gammaln

LAMBDA0 = 0.01  # known-size Student-t scale (log units) — our choice
NU0 = 3.0  # known-size Student-t degrees of freedom — our choice
MEAS_NOISE = 0.08  # App. A.1
SIGMA_PX = 1.0  # App. A.1
INLIER_RATIO = 1.1  # App. A.1
RANSAC_MIN = 4  # App. A.1: fewer measurements → keep all
GRID_N = 6001  # App. A.1
GRID_DECADES = 3.0  # ± decades around the median proposal (paper: 1e-3 … 1e3)
KINDS = ("known", "distribution", "samples")


@dataclass
class Ruler:
    """One measured ruler.

    measured: length in relative units (px for an image segment), > 0.
    kind: "known" (lengths = one or several exact variants, Eq. 3), "distribution" (length, sigma_log, Eq. 4) or
    "samples" (samples = ≥ 2 retrieved lengths, Eq. 5).
    segment_px: the segment length in image px, for the endpoint noise √2·σ_px/ℓ (None → no endpoint term).
    track: measurements sharing a track id are combined by geometric mean (one object seen in many frames).
    meas_noise / sigma_px: the measurement noise terms of App. A.1, per ruler (a user-clicked segment has no model
    error, only click error — our extension; the paper's values are the defaults).
    """

    name: str
    measured: float
    kind: str = "known"
    lengths: tuple[float, ...] = ()
    sigma_log: float = 0.0
    samples: tuple[float, ...] = ()
    segment_px: float | None = None
    track: str | None = None
    meas_noise: float = MEAS_NOISE  # App. A.1 (0.08, for a model's estimate); 0 for a hand-placed segment
    sigma_px: float = SIGMA_PX  # endpoint error per end in px (App. A.1: 1 px)

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}")
        if not (self.measured > 0):
            raise ValueError("measured must be > 0")
        if self.kind in ("known", "distribution") and (not self.lengths or min(self.lengths) <= 0):
            raise ValueError("known/distribution rulers need lengths > 0")
        if self.kind == "samples" and (len(self.samples) < 2 or min(self.samples) <= 0):
            raise ValueError("sample-based rulers need ≥ 2 samples > 0 (App. A.1: at least two per dimension)")


def sample_stats(samples) -> tuple[float, float, float]:
    """Eq. 5 → (μ, λ², ν)."""
    ls = np.log(np.asarray(samples, float))
    m = len(ls)
    mu = float(ls.mean())
    lam2 = float((m + 1) / (m * (m - 1)) * np.sum((ls - mu) ** 2))
    return mu, lam2, float(m - 1)


def _noise2(r: Ruler) -> float:
    n2 = r.meas_noise**2
    if r.segment_px:
        n2 += (np.sqrt(2.0) * r.sigma_px / r.segment_px) ** 2
    return n2


def _t_logpdf(x, mu, scale, nu):
    z = (x - mu) / scale
    return (
        gammaln((nu + 1) / 2)
        - gammaln(nu / 2)
        - 0.5 * np.log(nu * np.pi)
        - np.log(scale)
        - (nu + 1) / 2 * np.log1p(z * z / nu)
    )


def log_q(r: Ruler, log_x: np.ndarray) -> np.ndarray:
    """log q̃_i(log x): the ruler's size density with the measurement noise in quadrature."""
    n2 = _noise2(r)
    if r.kind == "known":
        sc = np.sqrt(LAMBDA0**2 + n2)
        comps = np.stack([_t_logpdf(log_x, np.log(L), sc, NU0) for L in r.lengths])
        return np.logaddexp.reduce(comps, axis=0) - np.log(len(r.lengths))
    if r.kind == "distribution":
        sd = np.sqrt(r.sigma_log**2 + n2)
        return -0.5 * ((log_x - np.log(r.lengths[0])) / sd) ** 2 - np.log(sd * np.sqrt(2 * np.pi))
    mu, lam2, nu = sample_stats(r.samples)
    return _t_logpdf(log_x, mu, np.sqrt(lam2 + n2), nu)


def proposal(r: Ruler) -> float:
    """c_i (App. A.1): log L − log y (known: geometric mean of the variants), or μ − log y."""
    if r.kind == "samples":
        return sample_stats(r.samples)[0] - np.log(r.measured)
    return float(np.mean(np.log(r.lengths)) - np.log(r.measured))


def merge_tracks(rulers: list[Ruler]) -> list[Ruler]:
    """Repeated measurements of one track → one ruler, measured = geometric mean (App. A.1)."""
    out, groups = [], {}
    for r in rulers:
        if r.track is None:
            out.append(r)
        else:
            groups.setdefault(r.track, []).append(r)
    for key in sorted(groups):
        g = groups[key]
        y = float(np.exp(np.mean(np.log([r.measured for r in g]))))
        seg = [r.segment_px for r in g if r.segment_px]
        out.append(
            Ruler(
                g[0].name,
                y,
                g[0].kind,
                g[0].lengths,
                g[0].sigma_log,
                g[0].samples,
                float(np.exp(np.mean(np.log(seg)))) if seg else None,
                key,
                g[0].meas_noise,
                g[0].sigma_px,
            )
        )
    return out


def ransac_inliers(c: np.ndarray, ratio: float = INLIER_RATIO) -> np.ndarray:
    """Hypothesis = each proposal; inlier if |c_i − c_j| ≤ log(ratio); most inliers wins (ties: smallest spread)."""
    n = len(c)
    if n < RANSAC_MIN:
        return np.ones(n, bool)
    tol = np.log(ratio)
    best, best_key = None, None
    for j in range(n):
        inl = np.abs(c - c[j]) <= tol + 1e-12
        key = (-int(inl.sum()), float(np.sum(np.abs(c[inl] - c[j]))), j)
        if best_key is None or key < best_key:
            best, best_key = inl, key
    return best


@dataclass
class ScaleEstimate:
    scale: float  # s* = exp(θ*): metres per relative unit
    log_std: float  # posterior std of θ (≈ relative std of s)
    n_rulers: int
    inliers: list[str]
    outliers: list[str]
    proposals: dict = field(default_factory=dict)

    @property
    def rel_uncertainty(self) -> float:
        return float(np.expm1(self.log_std))

    def to_dict(self) -> dict:
        return {
            "scale": self.scale,
            "log_std": round(self.log_std, 5),
            "rel_uncertainty": round(self.rel_uncertainty, 5),
            "n_rulers": self.n_rulers,
            "inliers": self.inliers,
            "outliers": self.outliers,
            "proposals": {k: round(v, 6) for k, v in self.proposals.items()},
        }


def _objective(rs: list[Ruler], theta: np.ndarray) -> np.ndarray:
    return np.sum([log_q(r, theta + np.log(r.measured)) for r in rs], axis=0)


def _golden(f, a: float, b: float, tol: float = 1e-9) -> float:
    g = (np.sqrt(5) - 1) / 2
    c, d = b - g * (b - a), a + g * (b - a)
    fc, fd = f(c), f(d)
    while b - a > tol:
        if fc > fd:
            b, d, fd = d, c, fc
            c = b - g * (b - a)
            fc = f(c)
        else:
            a, c, fc = c, d, fd
            d = a + g * (b - a)
            fd = f(d)
    return (a + b) / 2


def estimate_scale(rulers: list[Ruler]) -> ScaleEstimate | None:
    """MAP of the global log-scale (Eq. S2) over the RANSAC inliers, with its posterior std."""
    rs = merge_tracks(list(rulers))
    if not rs:
        return None
    c = np.array([proposal(r) for r in rs])
    inl = ransac_inliers(c)
    keep = [r for r, k in zip(rs, inl, strict=True) if k]
    centre = float(np.median(c[inl]))
    half = GRID_DECADES * np.log(10)
    grid = np.linspace(centre - half, centre + half, GRID_N)
    obj = _objective(keep, grid)
    i = int(np.argmax(obj))
    lo, hi = grid[max(i - 1, 0)], grid[min(i + 1, GRID_N - 1)]
    theta = _golden(lambda t: float(_objective(keep, np.array([t]))[0]), lo, hi)
    # posterior std of θ on a fine local grid (± 8 widths of the widest density)
    w = max(np.sqrt(LAMBDA0**2 + _noise2(r) + r.sigma_log**2) for r in keep) * 8
    if any(r.kind == "samples" for r in keep):
        w = max(w, 8 * max(np.sqrt(sample_stats(r.samples)[1]) for r in keep if r.kind == "samples"))
    fine = np.linspace(theta - w, theta + w, 4001)
    lp = _objective(keep, fine)
    p = np.exp(lp - lp.max())
    p /= p.sum()
    mean = float(np.sum(p * fine))
    std = float(np.sqrt(np.sum(p * (fine - mean) ** 2)))
    return ScaleEstimate(
        float(np.exp(theta)),
        std,
        len(rs),
        [r.name for r in keep],
        [r.name for r, k in zip(rs, inl, strict=True) if not k],
        {r.name: float(v) for r, v in zip(rs, c, strict=True)},
    )


def segment_spans_object(
    points: np.ndarray, start: np.ndarray, end: np.ndarray, lo: float = -0.15, hi: float = 1.15
) -> bool:
    """Eq. S1: every object point projects onto the segment within [−0.15 y, 1.15 y] (the segment spans the
    object). points (n, d), start/end (d,), same units."""
    y = float(np.linalg.norm(end - start))
    if y <= 0:
        return False
    u = (end - start) / y
    proj = (np.asarray(points, float) - start) @ u
    return bool(np.all(proj >= lo * y) and np.all(proj <= hi * y))
