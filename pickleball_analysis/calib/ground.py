"""Ground-plane homography from court keypoints.

Valid ONLY for points on the ground (z = 0): player foot points and ball bounce points. Never use it for an
airborne ball (upstream defect #1); ball 3-D comes from the physics fit (M3).
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass

import numpy as np

from ..geometry import COURT_KEYPOINTS_WORLD


@dataclass
class GroundHomography:
    H_world_to_img: np.ndarray  # 3x3, world XY (m) -> pixels
    H_img_to_world: np.ndarray  # 3x3, pixels -> world XY (m)
    reproj_err_px: float
    n_kps: int
    frame: int = -1

    def image_to_ground(self, uv: np.ndarray) -> np.ndarray:
        return _apply(self.H_img_to_world, uv)

    def ground_to_image(self, xy: np.ndarray) -> np.ndarray:
        return _apply(self.H_world_to_img, xy)


def _apply(H: np.ndarray, pts: np.ndarray) -> np.ndarray:
    pts = np.asarray(pts, dtype=np.float64).reshape(-1, 2)
    homog = np.hstack([pts, np.ones((len(pts), 1))]) @ H.T
    w = homog[:, 2:3]
    with np.errstate(divide="ignore", invalid="ignore"):
        out = homog[:, :2] / w
    out[~np.isfinite(out).all(axis=1) | (np.abs(w[:, 0]) < 1e-12)] = np.nan
    return out


def fit_ground_homography(
    kps: np.ndarray | None,
    kp_conf: float = 0.5,
    min_kps: int = 6,
    ransac_px: float = 3.0,
    max_err_px: float = 10.0,
    frame: int = -1,
) -> GroundHomography | None:
    """Fit world->image homography on confident keypoints; None if too few points or error too large."""
    if kps is None:
        return None
    import cv2

    kps = np.asarray(kps, dtype=np.float64)
    if kps.shape != (14, 3):
        return None
    mask = (kps[:, 2] >= kp_conf) & np.isfinite(kps[:, :2]).all(axis=1)
    if int(mask.sum()) < max(4, int(min_kps)):
        return None
    world = COURT_KEYPOINTS_WORLD[mask, :2].astype(np.float64)
    image = kps[mask, :2].astype(np.float64)
    H, inliers = cv2.findHomography(world, image, cv2.RANSAC, float(ransac_px))
    if H is None or not np.isfinite(H).all():
        return None
    inl = inliers.ravel().astype(bool) if inliers is not None else np.ones(len(world), bool)
    if int(inl.sum()) < max(4, int(min_kps)):
        return None
    proj = _apply(H, world[inl])
    err = float(np.mean(np.linalg.norm(proj - image[inl], axis=1)))
    if not np.isfinite(err) or err > max_err_px:
        return None
    try:
        H_inv = np.linalg.inv(H)
    except np.linalg.LinAlgError:
        return None
    return GroundHomography(H, H_inv, err, int(inl.sum()), frame)


class GroundTimeline:
    """Homographies estimated at sampled frames; `at(frame)` returns the latest one at or before `frame`
    (or the first one if `frame` precedes every sample)."""

    def __init__(self) -> None:
        self._frames: list[int] = []
        self._items: list[GroundHomography] = []

    def add(self, gh: GroundHomography) -> None:
        i = bisect.bisect_right(self._frames, gh.frame)
        self._frames.insert(i, gh.frame)
        self._items.insert(i, gh)

    def __len__(self) -> int:
        return len(self._items)

    def at(self, frame: int) -> GroundHomography | None:
        if not self._items:
            return None
        i = bisect.bisect_right(self._frames, frame) - 1
        return self._items[max(0, i)]

    @property
    def items(self) -> list[GroundHomography]:
        return list(self._items)
