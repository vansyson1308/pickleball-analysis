"""Player candidates: foot points on the ground with uncertainty (SPEC §5.4, first step).

A person is a candidate only if its foot point maps inside the court + `margin_back_m` / `margin_side_m`; points
outside are dropped, never clipped onto the court (upstream bug #2). Every candidate carries the 2x2 ground
covariance of its foot point (pixel noise mapped through the camera Jacobian), so far players with a coarse ground
resolution are weighted accordingly, and an optional appearance descriptor.

Boxes cut by the bottom image edge have their feet below the frame. With a 3-D camera the feet are searched along
the ground ray of the box column below the edge: only positions inside the candidate area where a person of
plausible height (`cut_person_height_m`) would have the head at the visible box top are kept; the candidate is the
one nearest to the prior offset below the frame, uncertain along the ray. A bystander between the camera and the court (head far lower/higher than
a person at any allowed position) yields no candidate at all (QC F-M2-1).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ..geometry import in_court_mask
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


def cut_box_foot(mapper, box, g0: np.ndarray, toward: np.ndarray, pc) -> tuple[np.ndarray, np.ndarray] | None:
    """Ground position + covariance of the hidden feet of a bottom-cut box, or None if no position is plausible.

    Positions g0 + d * toward (d >= 0, up to `cut_search_m`) inside the candidate area are kept where a person of
    height in `cut_person_height_m` standing there has the head row within `cut_head_tol_px` of the box top (if the
    box top touches the image top, the head must be above the image). The estimate is the head-consistent position
    nearest to the prior `cut_offset_m` (feet usually just below the frame), uncertain by `cut_sigma_m` along the
    ray: with a low camera the head constrains the depth only loosely, so it validates more than it locates."""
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
    # the feet are usually just below the frame: the prior offset, moved to the nearest head-consistent position
    d = float(sel[np.argmin(np.abs(sel - float(pc.cut_offset_m)))])
    return g0 + d * toward, float(pc.cut_sigma_m) ** 2 * np.outer(toward, toward)


def foot_observations(
    boxes, mapper, image_size: tuple[int, int], pc
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Foot points of person boxes -> (uv (N,2), ground xy (N,2), cov (N,2,2), cut (N,) bool).

    Bottom-cut boxes: see `cut_box_foot` (3-D camera) — implausible ones get NaN ground points and are dropped by the
    candidate filter; with a homography-only fallback the bottom-edge point is moved `cut_offset_m` towards the
    camera with `cut_sigma_m` uncertainty. A box touching the left/right edge has an unreliable horizontal centre:
    sigma_u = half the visible width. Points are never clipped onto the court."""
    w, h = image_size
    uv = np.array([b.foot for b in boxes], dtype=float).reshape(-1, 2)
    x1 = np.array([b.x1 for b in boxes], dtype=float)
    x2 = np.array([b.x2 for b in boxes], dtype=float)
    cut = uv[:, 1] >= float(h) - float(pc.cut_border_px)
    side = (x1 <= float(pc.side_border_px)) | (x2 >= float(w) - 1.0 - float(pc.side_border_px))
    uv[cut, 1] = float(h) - 1.0
    sig = float(pc.meas_sigma_px)
    su = np.where(side, np.maximum(sig, 0.5 * (x2 - x1)), sig)
    xy = mapper.image_to_ground(uv)
    cov = ground_covariances(mapper, uv, su, float(pc.meas_sigma_min_m), sig)
    if not cut.any():
        return uv, xy, cov, cut
    idx = np.flatnonzero(cut)
    toward = _toward_camera(mapper, uv[idx])
    for i, d in zip(idx, toward, strict=True):
        if hasattr(mapper, "project") and np.isfinite(xy[i]).all():
            est = cut_box_foot(mapper, boxes[i], xy[i], d, pc)
            if est is None:
                xy[i] = np.nan  # no plausible standing position: not a player candidate
                continue
            xy[i] = est[0]
            cov[i] = cov[i] + est[1]
        else:
            xy[i] = xy[i] + float(pc.cut_offset_m) * d
            cov[i] = cov[i] + float(pc.cut_sigma_m) ** 2 * np.outer(d, d)
    return uv, xy, cov, cut


def in_play_area(xy: np.ndarray, side_m: float, back_m: float) -> np.ndarray:
    """Where players are: the court + `side_m` beyond the sidelines + `back_m` behind the baselines."""
    return in_court_mask(xy, side_m, back_m)
