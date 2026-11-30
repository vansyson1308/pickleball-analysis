"""Court-gated foot points with camera-projected noise and head/width priors for cut boxes.

A clipped bottom edge is not a measured foot: search its ground ray for a standing
height and width consistent with the visible head. The posterior depth uncertainty
is along that ray; pixel uncertainty is transverse, avoiding counting depth twice.
Without a 3-D camera a cut box may continue a tracklet, never start one.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import groupby
from typing import NamedTuple

import numpy as np
from scipy.special import ndtr

from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, in_court_mask
from .appearance import sanitize


@dataclass
class Candidate:
    x: float
    y: float
    u: float
    v: float
    conf: float
    cov: np.ndarray | None = None  # (2, 2) ground covariance, m²
    app: np.ndarray | None = None  # appearance descriptor (track.appearance) or None
    cut: bool = False  # feet below the image (box cut by the bottom edge): pseudo foot point
    box: object = None  # original detection for roster anchors
    can_start: bool = True  # False: may only continue a tracklet (cut box without a 3-D camera)


def filter_candidates(
    foot_uv: np.ndarray,
    foot_xy: np.ndarray,
    confs: Sequence[float],
    margin_side_m: float,
    margin_back_m: float,
    covs: np.ndarray | None = None,
    apps: Sequence[np.ndarray | None] | None = None,
    cut: np.ndarray | None = None,
) -> list[Candidate]:
    """Keep persons whose foot point maps inside the court expanded by the margins (no clipping)."""
    foot_xy = np.asarray(foot_xy, dtype=float).reshape(-1, 2)
    keep = in_court_mask(foot_xy, margin_side_m, margin_back_m)
    return [
        Candidate(
            *foot_xy[i],
            *foot_uv[i],
            float(confs[i]),
            None if covs is None else np.asarray(covs[i], float),
            None if apps is None else sanitize(apps[i]),
            False if cut is None else bool(cut[i]),
        )
        for i in np.flatnonzero(keep)
    ]


def ground_covariances(mapper, uv: np.ndarray, sigma_px, min_sigma_m: float, sigma_v_px=None) -> np.ndarray:
    """Propagate independent u/v pixel variances through the ground Jacobian, then add a model floor."""
    uv = np.asarray(uv, dtype=float).reshape(-1, 2)
    jac = ground_jacobian(mapper, uv)
    su = np.broadcast_to(np.asarray(sigma_px, float), (len(uv),))
    sv = su if sigma_v_px is None else np.broadcast_to(np.asarray(sigma_v_px, float), (len(uv),))
    scaled = jac * np.stack([su, sv], axis=1)[:, None, :]
    cov = np.einsum("nij,nkj->nik", scaled, scaled) + min_sigma_m**2 * np.eye(2)[None]
    bad = ~np.isfinite(cov).all(axis=(1, 2))
    cov[bad] = np.eye(2) * 1e6
    return cov


def ground_jacobian(mapper, uv: np.ndarray) -> np.ndarray:
    """(N, 2, 2) d(ground XY)/d(u, v) by finite differences (columns d/du, d/dv)."""
    g0 = mapper.image_to_ground(uv)
    gu = mapper.image_to_ground(uv + np.array([1.0, 0.0]))
    gv = mapper.image_to_ground(uv + np.array([0.0, 1.0]))
    return np.stack([gu - g0, gv - g0], axis=2)


def _toward_camera(mapper, uv: np.ndarray) -> np.ndarray:
    """Unit ground directions in which feet move when the image row increases (towards the camera)."""
    toward = ground_jacobian(mapper, uv)[:, :, 1]
    norm = np.linalg.norm(toward, axis=1, keepdims=True)
    return np.divide(toward, norm, out=np.zeros_like(toward), where=norm > 0)


def _candidate_margins(pc) -> np.ndarray:
    """Search covers the row area while retaining the existing identity continuation buffer."""
    return np.maximum([pc.margin_side_m, pc.margin_back_m], pc.row_margin_m)


def cut_box_point(mapper, box, g0: np.ndarray, toward: np.ndarray, pc, side_cut: bool):
    """Posterior depth on a truncated box's ground ray, from visible head and body-width priors.

    Depth is the single unknown. Integrating its likelihood gives a mean and variance;
    this avoids MAP bias on a shallow ray. A hidden head contributes a tail probability.
    Height is a soft likelihood, not a hard standing-height gate: athletes crouch.
    """
    side, back = _candidate_margins(pc)
    corners = np.array([[-side, -back], [COURT_WIDTH_M + side, COURT_LENGTH_M + back]])
    step = pc.meas_sigma_min_m  # grid finer than the minimum reported spatial uncertainty
    ds = np.arange(0.0, np.linalg.norm(corners - g0, axis=1).max() + step, step)
    pts = g0 + ds[:, None] * toward
    mu, sh = pc.cut_height_m
    h_lo, h_hi = mu - pc.gate_mahal_sigma * sh, mu + pc.gate_mahal_sigma * sh
    v_lo = mapper.project(np.c_[pts, np.full(len(pts), h_lo)])[:, 1]
    v_hi = mapper.project(np.c_[pts, np.full(len(pts), h_hi)])[:, 1]
    ok = in_court_mask(pts, side, back) & np.isfinite(v_lo + v_hi)
    if not ok.any():
        return None
    ds, pts, v_lo, v_hi = ds[ok], pts[ok], v_lo[ok], v_hi[ok]
    dh_dv = (h_hi - h_lo) / np.where(abs(v_hi - v_lo) > 1e-9, v_hi - v_lo, -1e-9)
    sigma = np.sqrt(sh**2 + (dh_dv * pc.meas_sigma_px) ** 2)
    height = h_lo + (box.y1 - v_lo) * dh_dv
    ll = -0.5 * ((height - mu) / sigma) ** 2 - np.log(sigma)
    if box.y1 <= pc.meas_sigma_px:
        ll = np.log(np.clip(1 - ndtr((h_lo - v_lo * dh_dv - mu) / sigma), 1e-300, None))
    if not side_cut:
        depth = pts @ mapper.R[2, :2] + np.asarray(mapper.t).reshape(3)[2]
        width = (box.x2 - box.x1) * depth / mapper.focal
        mean, sd = pc.cut_width_m
        ll -= 0.5 * ((width - mean) / sd) ** 2
    probability = np.exp(ll - ll.max())
    probability /= probability.sum()
    mean = float(probability @ ds)
    return mean, max(step, float(np.sqrt(probability @ (ds - mean) ** 2)))


class FootObs(NamedTuple):
    uv: np.ndarray  # (N, 2) foot pixels (cut boxes: bottom row)
    xy: np.ndarray  # (N, 2) ground points (NaN = not a candidate)
    cov: np.ndarray  # (N, 2, 2) total covariance
    cut: np.ndarray  # (N,) bool
    can_start: np.ndarray  # (N,) bool
    side: np.ndarray  # (N,) bool: box touches the left/right image edge (its width is cut)


def foot_observations(boxes, mapper, image_size: tuple[int, int], pc) -> FootObs:
    """Foot points of person boxes (see module docstring). A box touching the left/right edge has an unreliable
    horizontal centre: sigma_u = half the visible width. Points are never clipped onto the court."""
    w, h = image_size
    uv = np.array([b.foot for b in boxes], dtype=float).reshape(-1, 2)
    x1 = np.array([b.x1 for b in boxes], dtype=float)
    x2 = np.array([b.x2 for b in boxes], dtype=float)
    cut = uv[:, 1] >= float(h) - float(pc.meas_sigma_px)
    side = (x1 <= float(pc.meas_sigma_px)) | (x2 >= float(w) - 1.0 - float(pc.meas_sigma_px))
    uv[cut, 1] = float(h) - 1.0
    sig = float(pc.meas_sigma_px)
    # Bottom centre averages two independently noisy box edges: Var(u) = sigma_px^2 / 2.
    su = np.where(side, np.maximum(sig, 0.5 * (x2 - x1)), sig / np.sqrt(2))
    xy = mapper.image_to_ground(uv)
    cov_px = ground_covariances(mapper, uv, su, 0.0, sig)
    cov = cov_px + float(pc.meas_sigma_min_m) ** 2 * np.eye(2)[None]
    is3d = hasattr(mapper, "project") and hasattr(mapper, "R")
    can_start = ~cut | is3d
    idx = np.flatnonzero(cut)
    if len(idx):
        toward = _toward_camera(mapper, uv[idx])
        for i, d in zip(idx, toward, strict=True):
            if not np.isfinite(xy[i]).all():
                continue
            if is3d:
                estimate = cut_box_point(mapper, boxes[i], xy[i], d, pc, bool(side[i]))
                if estimate is None:
                    xy[i] = np.nan
                    continue
                depth, sigma = estimate
                xy[i] += depth * d
                transverse = np.eye(2) - np.outer(d, d)
                cov[i] = transverse @ cov_px[i] @ transverse + sigma**2 * np.outer(d, d)
                cov[i] += pc.meas_sigma_min_m**2 * np.eye(2)
            else:
                xy[i] = xy[i] + float(pc.cut_ground_m[0]) * d
                cov[i] = cov[i] + float(pc.cut_ground_m[1]) ** 2 * np.outer(d, d)
    return FootObs(uv, xy, cov, cut, can_start, side)


def inside_with_uncertainty(xy: np.ndarray, cov: np.ndarray, pc) -> np.ndarray:
    """Shrink the candidate area by each point's uncertainty: noise must not admit an outside bystander."""
    shrink = pc.gate_sigma_k * np.sqrt(np.maximum(np.diagonal(cov, axis1=1, axis2=2), 0))
    side, back = _candidate_margins(pc)
    return in_court_mask(xy, side - shrink[:, 0], back - shrink[:, 1])


def make_candidates(boxes, mapper, image_size: tuple[int, int], pc, apps=None) -> list[Candidate]:
    """Project candidates; uncertain edge points may continue a tracklet but cannot start one.
    Border-cut boxes have no descriptor because their body bands are incomplete."""
    if mapper is None or not boxes:
        return []
    fo = foot_observations(boxes, mapper, image_size, pc)
    keep = in_play_area(fo.xy, *_candidate_margins(pc)) & np.isfinite(fo.xy).all(axis=1)
    sure = inside_with_uncertainty(fo.xy, fo.cov, pc)
    # no descriptor from a box cut by any image border: it shows part of a body (F-M2-38)
    border = fo.cut | fo.side | np.array([b.y1 <= float(pc.meas_sigma_px) for b in boxes], dtype=bool)
    out = []
    for i in np.flatnonzero(keep):
        app = None if border[i] or apps is None or i >= len(apps) else sanitize(apps[i])
        c = Candidate(*fo.xy[i], *fo.uv[i], boxes[i].conf, fo.cov[i], app, bool(fo.cut[i]), boxes[i])
        c.index = int(i)
        c.can_start = bool(fo.can_start[i] and sure[i])
        out.append(c)
    return out


def in_play_area(xy: np.ndarray, side_m: float, back_m: float) -> np.ndarray:
    """Where players are: the court + `side_m` beyond the sidelines + `back_m` behind the baselines."""
    return in_court_mask(xy, side_m, back_m)


def candidate_frames(frames, timeline, image_size, pc):
    """Batch independent projections for one camera/segment, retaining detection order."""
    for _, group in groupby(frames, key=lambda f: (id(timeline.at(f.frame)), int(f.t // pc.segment_s))):
        chunk = list(group)
        boxes = [b for fd in chunk for b in fd.persons]
        apps = [a for fd in chunk for a in (fd.appearance or [None] * len(fd.persons))]
        candidates = make_candidates(boxes, timeline.at(chunk[0].frame), image_size, pc, apps)
        ends = np.cumsum([len(fd.persons) for fd in chunk])
        rows = [[] for _ in chunk]
        for c in candidates:
            rows[int(np.searchsorted(ends, c.index, side="right"))].append(c)
        yield from zip(chunk, rows, strict=True)
