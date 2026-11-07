"""Player candidates: foot points on the ground with uncertainty (SPEC §5.4, first step).

A person is a candidate only if its foot point maps inside the court + `margin_back_m` / `margin_side_m`; points
outside are dropped, never clipped onto the court (upstream bug #2). Every candidate carries the 2x2 ground
covariance of its foot point, split into the pixel-noise part (`cov_px`: `meas_sigma_px` mapped through the camera
Jacobian, rescaled if the measured noise is larger, see `players.PlayerTracker`) and fixed parts (floor, cut ray).

Boxes cut by the bottom image edge have their feet below the frame. With a 3-D camera the feet are searched along
the ground ray of the box column below the edge: only positions inside the candidate area where a person of
plausible height (`cut_person_height_m`) would have the head at the visible box top are kept (a bystander between
the camera and the court has none -> no candidate). The first estimate is the head-consistent position nearest the
prior `cut_offset_m` below the frame; `refine_cut_depths` later moves it to the depth implied by the box width and the
person's own width-depth ratio learned from frames where his feet are visible. Without a 3-D camera (homography
fallback) a cut box gets the prior offset and may only continue a tracklet, never start one.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, in_court_mask
from .appearance import sanitize


@dataclass
class CutRay:
    """Where the hidden feet of a bottom-cut box can be: g0 + d * toward, d in [d_min, d_max]; camera depth along
    the ray is z0 + d * dz (for the width-depth refinement). `side_cut`: the box also touches the left/right image
    edge, so its width is only a lower bound of the person's width (depth from width is an upper bound)."""

    g0: np.ndarray
    toward: np.ndarray
    d_min: float
    d_max: float
    z0: float
    dz: float
    side_cut: bool = False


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
    cov_px: np.ndarray | None = None  # pixel-noise part of `cov` (at `meas_sigma_px`)
    width: float = float("nan")  # box width (px)
    depth: float = float("nan")  # camera depth (m) of the foot point (feet visible, 3-D camera)
    ray: CutRay | None = None  # cut boxes with a 3-D camera

    @property
    def sigma(self) -> float:
        """Largest standard deviation of the ground position (m); 0 without a covariance."""
        return 0.0 if self.cov is None else float(np.sqrt(np.max(np.linalg.eigvalsh(self.cov))))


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

    Positions g0 + d * toward (d >= 0, up to `cut_search_m`) inside the candidate area are kept where a person of
    height in `cut_person_height_m` standing there has the head row within `cut_head_tol_px` of the box top (if the
    box top touches the image top, the head must be above the image)."""
    ds = np.arange(0.0, float(pc.cut_search_m) + 1e-9, float(pc.cut_search_step_m))
    pts = g0[None, :] + ds[:, None] * toward[None, :]
    ok = in_court_mask(pts, float(pc.margin_side_m), float(pc.margin_back_m))
    h_lo, h_hi = (float(h) for h in pc.cut_person_height_m)
    v_lo = mapper.project(np.c_[pts, np.full(len(pts), h_lo)])[:, 1]  # shortest person: head lowest in the image
    v_hi = mapper.project(np.c_[pts, np.full(len(pts), h_hi)])[:, 1]  # tallest person: head highest
    tol = float(pc.cut_head_tol_px)
    lo, hi = np.minimum(v_lo, v_hi), np.maximum(v_lo, v_hi)
    if box.y1 <= float(pc.cut_border_px):  # head above the image: only the upper bound is known
        ok &= lo <= box.y1 + tol
    else:
        ok &= (lo - tol <= box.y1) & (box.y1 <= hi + tol)
    ok &= np.isfinite(lo) & np.isfinite(hi)
    if not ok.any():
        return None
    sel = ds[ok]
    z = camera_depth(mapper, np.vstack([g0, g0 + toward]))
    return CutRay(
        np.asarray(g0, float), np.asarray(toward, float), float(sel.min()), float(sel.max()), z[0], z[1] - z[0]
    )


def ray_point(ray: CutRay, d: float) -> np.ndarray:
    return ray.g0 + float(np.clip(d, ray.d_min, ray.d_max)) * ray.toward


class FootObs(NamedTuple):
    uv: np.ndarray  # (N, 2) foot pixels (cut boxes: bottom row)
    xy: np.ndarray  # (N, 2) ground points (NaN = not a candidate)
    cov: np.ndarray  # (N, 2, 2) total covariance
    cut: np.ndarray  # (N,) bool
    cov_px: np.ndarray  # (N, 2, 2) pixel-noise part of cov
    can_start: np.ndarray  # (N,) bool
    depth: np.ndarray  # (N,) camera depth of visible feet (NaN otherwise)
    rays: list  # CutRay | None per box
    side: np.ndarray  # (N,) bool: box touches the left/right image edge (its width is cut)


def foot_observations(boxes, mapper, image_size: tuple[int, int], pc) -> FootObs:
    """Foot points of person boxes (see module docstring). A box touching the left/right edge has an unreliable
    horizontal centre: sigma_u = half the visible width. Points are never clipped onto the court."""
    w, h = image_size
    n = len(boxes)
    uv = np.array([b.foot for b in boxes], dtype=float).reshape(-1, 2)
    x1 = np.array([b.x1 for b in boxes], dtype=float)
    x2 = np.array([b.x2 for b in boxes], dtype=float)
    cut = uv[:, 1] >= float(h) - float(pc.cut_border_px)
    side = (x1 <= float(pc.side_border_px)) | (x2 >= float(w) - 1.0 - float(pc.side_border_px))
    uv[cut, 1] = float(h) - 1.0
    sig = float(pc.meas_sigma_px)
    su = np.where(side, np.maximum(sig, 0.5 * (x2 - x1)), sig)
    xy = mapper.image_to_ground(uv)
    cov_px = ground_covariances(mapper, uv, su, 0.0, sig)
    cov = cov_px + float(pc.meas_sigma_min_m) ** 2 * np.eye(2)[None]
    is3d = hasattr(mapper, "project") and hasattr(mapper, "R")
    depth = np.full(n, np.nan)
    if is3d:
        ok = ~cut & ~side & np.isfinite(xy).all(axis=1)
        if ok.any():
            depth[ok] = camera_depth(mapper, xy[ok])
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
                xy[i] = ray_point(rays[i], float(pc.cut_offset_m))
            else:
                xy[i] = xy[i] + float(pc.cut_offset_m) * d
            cov[i] = cov[i] + float(pc.cut_sigma_m) ** 2 * np.outer(d, d)
    return FootObs(uv, xy, cov, cut, cov_px, can_start, depth, rays, side)


def inside_with_uncertainty(xy: np.ndarray, cov: np.ndarray, pc) -> np.ndarray:
    """Candidate area test that accounts for each foot point's own uncertainty: the point must lie inside the court
    + margins shrunk by `candidate_sigma_k` standard deviations (along x for the sidelines, along y for the
    baselines), so a bystander standing just outside the area does not enter it on foot-point noise. Never clips."""
    xy = np.asarray(xy, dtype=float).reshape(-1, 2)
    k = float(pc.candidate_sigma_k)
    sx = k * np.sqrt(np.maximum(cov[:, 0, 0], 0.0))
    sy = k * np.sqrt(np.maximum(cov[:, 1, 1], 0.0))
    side, back = float(pc.margin_side_m), float(pc.margin_back_m)
    ok = (xy[:, 0] >= -(side - sx)) & (xy[:, 0] <= COURT_WIDTH_M + side - sx)
    ok &= (xy[:, 1] >= -(back - sy)) & (xy[:, 1] <= COURT_LENGTH_M + back - sy)
    return ok & np.isfinite(xy).all(axis=1)


def make_candidates(boxes, mapper, image_size: tuple[int, int], pc, apps=None) -> list[Candidate]:
    """Player candidates of one frame: `foot_observations` inside the candidate area (court + margins). A point that
    is inside only because of its own uncertainty (outside the area shrunk by `candidate_sigma_k` sigma,
    `inside_with_uncertainty`) may continue a tracklet but never start one: a bystander just outside the area does
    not enter it on foot-point noise, and a player walking along the edge of the area keeps his tracklet. Points up to
    `track_margin_m` beyond the area are candidates that may only continue a tracklet: someone walking off stays
    tracked a little longer, so he is still seen while another person walks on (two people, not one)."""
    if mapper is None or not boxes:
        return []
    fo = foot_observations(boxes, mapper, image_size, pc)
    extra = float(pc.track_margin_m)
    keep = in_play_area(fo.xy, float(pc.margin_side_m) + extra, float(pc.margin_back_m) + extra)
    keep &= np.isfinite(fo.xy).all(axis=1)
    sure = inside_with_uncertainty(fo.xy, fo.cov, pc)
    out = []
    for i in np.flatnonzero(keep):
        b = boxes[i]
        out.append(
            Candidate(
                float(fo.xy[i, 0]),
                float(fo.xy[i, 1]),
                float(fo.uv[i, 0]),
                float(fo.uv[i, 1]),
                float(b.conf),
                fo.cov[i],
                None if apps is None or i >= len(apps) else sanitize(apps[i]),
                bool(fo.cut[i]),
                bool(fo.can_start[i] and sure[i]),
                fo.cov_px[i],
                float(b.x2 - b.x1),
                float(fo.depth[i]),
                fo.rays[i],
            )
        )
    return out


def in_play_area(xy: np.ndarray, side_m: float, back_m: float) -> np.ndarray:
    """Where players are: the court + `side_m` beyond the sidelines + `back_m` behind the baselines."""
    return in_court_mask(xy, side_m, back_m)


def refine_cut_depths(tracklets, pc) -> int:
    """Move the cut-box foot points of one person (an identity's tracklets) to the depth implied by the box width.

    Box width ~ focal * body width / camera depth, so width x depth is a per-person constant: learned (median) from
    the person's frames with visible feet (>= `cut_width_min_samples`). For each cut sample with a ray, depth =
    constant / width -> the point on the head-consistent part of the ray at that depth; the uncertainty along the ray
    is `cut_width_rel_sigma` x depth. A box also cut at a side may show only part of the person (its width is then
    too small and the depth too large): if that depth still lies on the head-consistent part of the ray, little is
    cut and it is used as above; if it lies beyond (deeper than any head-consistent position), the width is clearly
    cut: the point stays at `cut_offset_m` along the ray with `cut_side_sigma_m` uncertainty, so neighbouring
    samples and the motion model place it. Returns the number of refined samples (0 without enough visible frames)."""
    k = [
        w * z
        for tr in tracklets
        for w, z, cut in zip(tr.widths, tr.depths, tr.cuts, strict=True)
        if not cut and np.isfinite(w) and np.isfinite(z) and w > 0 and z > 0
    ]
    if len(k) < int(pc.cut_width_min_samples):
        return 0
    k_med = float(np.median(k))
    rel = float(pc.cut_width_rel_sigma)
    floor = float(pc.meas_sigma_min_m) ** 2 * np.eye(2)
    n = 0
    for tr in tracklets:
        for i, (ray, w) in enumerate(zip(tr.rays, tr.widths, strict=True)):
            if ray is None or not np.isfinite(w) or w <= 0 or abs(ray.dz) < 1e-6:
                continue
            z = k_med / w
            d_z = (z - ray.z0) / ray.dz  # position on the ray at depth z (depth = z0 + d * dz)
            z_far = max(ray.z0 + ray.d_min * ray.dz, ray.z0 + ray.d_max * ray.dz)  # deepest head-consistent depth
            if ray.side_cut and z > z_far:  # clearly cut width: depth unknown (only an upper bound)
                tr.xy[i] = tuple(ray_point(ray, float(pc.cut_offset_m)))
                px = tr.covpx[i] if tr.covpx[i] is not None else np.zeros((2, 2))
                tr.cov[i] = px + floor + float(pc.cut_side_sigma_m) ** 2 * np.eye(2)
                n += 1
                continue
            tr.xy[i] = tuple(ray_point(ray, d_z))
            sd = max(rel * z / abs(ray.dz), float(pc.cut_search_step_m))
            px = tr.covpx[i] if tr.covpx[i] is not None else np.zeros((2, 2))
            tr.cov[i] = px + floor + sd**2 * np.outer(ray.toward, ray.toward)
            n += 1
    return n
