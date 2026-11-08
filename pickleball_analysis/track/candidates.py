"""Court-gated foot points with camera-projected noise and head/width priors for cut boxes.

Without a 3-D camera a cut box may continue a tracklet, never start one.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np
from scipy.special import ndtr

from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, in_court_mask
from .appearance import sanitize


@dataclass
class CutRay:
    """Head-consistent ground ray and its depth likelihood for a bottom-cut box."""

    g0: np.ndarray
    toward: np.ndarray
    z0: float
    dz: float
    side_cut: bool = False
    grid: np.ndarray | None = None  # head-consistent positions d on the ray
    loglik_h: np.ndarray | None = None  # log-likelihood of the head row (height prior) at each d
    width_px: float = float("nan")
    focal: float = float("nan")
    d_ml: float = 0.0
    sd: float = 1.0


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
            float(foot_xy[i, 0]),
            float(foot_xy[i, 1]),
            float(foot_uv[i][0]),
            float(foot_uv[i][1]),
            float(confs[i]),
            None if covs is None else np.asarray(covs[i], float),
            None if apps is None else sanitize(apps[i]),
            False if cut is None else bool(cut[i]),
        )
        for i in np.flatnonzero(keep)
    ]


def ground_covariances(mapper, uv: np.ndarray, sigma_px, min_sigma_m: float, sigma_v_px=None) -> np.ndarray:
    """(N, 2, 2) ground covariance of foot points with pixel noise `sigma_px` in u (and `sigma_v_px` in v, default
    the same; scalars or (N,) arrays), mapped by the camera Jacobian (finite differences of
    `mapper.image_to_ground`), plus an isotropic floor `min_sigma_m`."""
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


def camera_depth(mapper, xy: np.ndarray) -> np.ndarray:
    """Depth along the optical axis (m) of ground points (N, 2) for a 3-D camera (needs `R`, `t`)."""
    xy = np.asarray(xy, dtype=float).reshape(-1, 2)
    r3 = np.asarray(mapper.R, float)[2]
    return xy @ r3[:2] + float(np.asarray(mapper.t, float).reshape(3)[2])


def cut_box_ray(mapper, box, g0: np.ndarray, toward: np.ndarray, pc) -> CutRay | None:
    """Head-consistent part of the ground ray below a bottom-cut box, or None if no position is plausible.

    Positions g0 + d * toward inside the candidate area are kept where a person of
    height in `cut_person_height_m` standing there has the head row within `meas_sigma_px` of the box top (if the
    box top touches the image top, the head must be above the image)."""
    corners = np.array(
        [
            [-pc.margin_side_m, -pc.margin_back_m],
            [COURT_WIDTH_M + pc.margin_side_m, -pc.margin_back_m],
            [-pc.margin_side_m, COURT_LENGTH_M + pc.margin_back_m],
            [COURT_WIDTH_M + pc.margin_side_m, COURT_LENGTH_M + pc.margin_back_m],
        ]
    )
    reach = float(np.linalg.norm(corners - g0, axis=1).max())
    ds = np.arange(0.0, reach + float(pc.cut_search_step_m), float(pc.cut_search_step_m))
    pts = g0[None, :] + ds[:, None] * toward[None, :]
    ok = in_court_mask(pts, float(pc.margin_side_m), float(pc.margin_back_m))
    h_lo, h_hi = (float(h) for h in pc.cut_person_height_m)
    v_lo = mapper.project(np.c_[pts, np.full(len(pts), h_lo)])[:, 1]  # shortest person: head lowest in the image
    v_hi = mapper.project(np.c_[pts, np.full(len(pts), h_hi)])[:, 1]  # tallest person: head highest
    tol = float(pc.cut_head_tol_px)
    lo, hi = np.minimum(v_lo, v_hi), np.maximum(v_lo, v_hi)
    if box.y1 <= float(pc.meas_sigma_px):  # head above the image: only the upper bound is known
        ok &= lo <= box.y1 + tol
    else:
        ok &= (lo - tol <= box.y1) & (box.y1 <= hi + tol)
    ok &= np.isfinite(lo) & np.isfinite(hi)
    if not ok.any():
        return None
    sel = ds[ok]
    z = camera_depth(mapper, np.vstack([g0, g0 + toward]))
    mu, sh = float(pc.cut_height_mean_m), float(pc.cut_height_sigma_m)
    dv = v_hi[ok] - v_lo[ok]
    dh_dv = (h_hi - h_lo) / np.where(np.abs(dv) > 1e-9, dv, -1e-9)
    s_eff = np.sqrt(sh**2 + (dh_dv * float(pc.meas_sigma_px)) ** 2)
    if box.y1 <= float(pc.meas_sigma_px):  # head above the image: P(height >= height with the head at row 0)
        h_top = h_lo + (0.0 - v_lo[ok]) * dh_dv
        ll = np.log(np.clip(1.0 - ndtr((h_top - mu) / s_eff), 1e-300, None))
    else:
        h_star = h_lo + (box.y1 - v_lo[ok]) * dh_dv
        ll = -0.5 * ((h_star - mu) / s_eff) ** 2 - np.log(s_eff)
    ray = CutRay(
        np.asarray(g0, float),
        np.asarray(toward, float),
        z[0],
        z[1] - z[0],
        grid=sel,
        loglik_h=ll,
        width_px=float(box.x2 - box.x1),
        focal=float(getattr(mapper, "focal", np.nan)),
    )
    ray.d_ml, ray.sd = ray_estimate(ray, pc)
    return ray


def ray_estimate(ray: CutRay, pc) -> tuple[float, float]:
    """Cut-foot depth from population height and width priors (no identity-specific learned state)."""
    ll = np.array(ray.loglik_h, float)
    zd = ray.z0 + ray.grid * ray.dz
    w = ray.width_px
    if not ray.side_cut and np.isfinite(w) and w > 0:
        if np.isfinite(ray.focal) and ray.focal > 0:
            width_m = w * zd / ray.focal
            ll = ll - 0.5 * ((width_m - float(pc.cut_width_mean_m)) / float(pc.cut_width_sigma_m)) ** 2
    p = np.exp(ll - ll.max())
    p /= p.sum()
    d = float(ray.grid[int(np.argmax(p))])
    sd = float(np.sqrt(np.sum(p * (ray.grid - np.sum(p * ray.grid)) ** 2)))
    return d, max(sd, float(pc.cut_search_step_m))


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
    n = len(boxes)
    uv = np.array([b.foot for b in boxes], dtype=float).reshape(-1, 2)
    x1 = np.array([b.x1 for b in boxes], dtype=float)
    x2 = np.array([b.x2 for b in boxes], dtype=float)
    cut = uv[:, 1] >= float(h) - float(pc.meas_sigma_px)
    side = (x1 <= float(pc.meas_sigma_px)) | (x2 >= float(w) - 1.0 - float(pc.meas_sigma_px))
    uv[cut, 1] = float(h) - 1.0
    sig = float(pc.meas_sigma_px)
    su = np.where(side, np.maximum(sig, 0.5 * (x2 - x1)), sig)
    xy = mapper.image_to_ground(uv)
    cov_px = ground_covariances(mapper, uv, su, 0.0, sig)
    cov = cov_px + float(pc.meas_sigma_min_m) ** 2 * np.eye(2)[None]
    is3d = hasattr(mapper, "project") and hasattr(mapper, "R")
    rays: list = [None] * n
    can_start = ~cut | is3d
    idx = np.flatnonzero(cut)
    if len(idx):
        toward = _toward_camera(mapper, uv[idx])
        for i, d in zip(idx, toward, strict=True):
            if not np.isfinite(xy[i]).all():
                continue
            if is3d:
                rays[i] = cut_box_ray(mapper, boxes[i], xy[i], d, pc)
                if rays[i] is None:
                    xy[i] = np.nan  # no plausible standing position: not a player candidate
                    continue
                rays[i].side_cut = bool(side[i])
                rays[i].d_ml, rays[i].sd = ray_estimate(rays[i], pc)
                xy[i] = rays[i].g0 + rays[i].d_ml * rays[i].toward
                cov[i] = cov[i] + rays[i].sd ** 2 * np.outer(d, d)
            else:
                xy[i] = xy[i] + float(pc.cut_offset_m) * d
                cov[i] = cov[i] + float(pc.cut_sigma_m) ** 2 * np.outer(d, d)
    return FootObs(uv, xy, cov, cut, can_start, side)


def inside_with_uncertainty(xy: np.ndarray, cov: np.ndarray, pc) -> np.ndarray:
    """Candidate area test that accounts for each foot point's own uncertainty: the point must lie inside the court
    + margins shrunk by `gate_sigma_k` standard deviations (along x for the sidelines, along y for the
    baselines), so a bystander standing just outside the area does not enter it on foot-point noise. Never clips."""
    xy = np.asarray(xy, dtype=float).reshape(-1, 2)
    k = float(pc.gate_sigma_k)
    sx = k * np.sqrt(np.maximum(cov[:, 0, 0], 0.0))
    sy = k * np.sqrt(np.maximum(cov[:, 1, 1], 0.0))
    side, back = float(pc.margin_side_m), float(pc.margin_back_m)
    ok = (xy[:, 0] >= -(side - sx)) & (xy[:, 0] <= COURT_WIDTH_M + side - sx)
    ok &= (xy[:, 1] >= -(back - sy)) & (xy[:, 1] <= COURT_LENGTH_M + back - sy)
    return ok & np.isfinite(xy).all(axis=1)


def make_candidates(boxes, mapper, image_size: tuple[int, int], pc, apps=None) -> list[Candidate]:
    """Player candidates of one frame: `foot_observations` inside the candidate area (court + margins). A point that
    is inside only because of its own uncertainty (outside the area shrunk by `gate_sigma_k` sigmas,
    `inside_with_uncertainty`) may continue a tracklet but never start one: a bystander just outside the area does
    not enter it on foot-point noise, and a player walking along the edge of the area keeps his tracklet."""
    if mapper is None or not boxes:
        return []
    fo = foot_observations(boxes, mapper, image_size, pc)
    keep = in_play_area(fo.xy, float(pc.margin_side_m), float(pc.margin_back_m)) & np.isfinite(fo.xy).all(axis=1)
    sure = inside_with_uncertainty(fo.xy, fo.cov, pc)
    # no descriptor from a box cut by any image border: it shows part of a body (F-M2-38)
    border = fo.cut | fo.side | np.array([b.y1 <= float(pc.meas_sigma_px) for b in boxes], dtype=bool)
    descriptors = [None if apps is None or i >= len(apps) or border[i] else apps[i] for i in range(len(boxes))]
    out = filter_candidates(
        fo.uv,
        fo.xy,
        [b.conf for b in boxes],
        float(pc.margin_side_m),
        float(pc.margin_back_m),
        fo.cov,
        descriptors,
        fo.cut,
    )
    for c, i in zip(out, np.flatnonzero(keep), strict=True):
        c.can_start = bool(fo.can_start[i] and sure[i])
    return out


def in_play_area(xy: np.ndarray, side_m: float, back_m: float) -> np.ndarray:
    """Where players are: the court + `side_m` beyond the sidelines + `back_m` behind the baselines."""
    return in_court_mask(xy, side_m, back_m)
