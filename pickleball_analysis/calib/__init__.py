"""Camera calibration (SPEC 5.3). Full pinhole calibration is milestone M1.

M0 provides only the ground-plane homography (`calib.ground`) used for foot points.
"""

from __future__ import annotations

import numpy as np

from .ground import GroundHomography, GroundTimeline, fit_ground_homography


class Camera:
    """Pinhole camera (K, R, t). Implemented in M1."""

    K: np.ndarray
    R: np.ndarray
    t: np.ndarray
    focal: float

    def __init__(self, *args: object, **kwargs: object) -> None:
        raise NotImplementedError("Camera is milestone M1")

    def project(self, xyz: np.ndarray) -> np.ndarray:
        raise NotImplementedError("Camera.project is milestone M1")

    def image_to_ground(self, uv: np.ndarray) -> np.ndarray:
        raise NotImplementedError("Camera.image_to_ground is milestone M1")

    def reprojection_error(self, kps: np.ndarray) -> float:
        raise NotImplementedError("Camera.reprojection_error is milestone M1")


def calibrate(kps_seq: list[np.ndarray], image_size: tuple[int, int]) -> Camera:
    raise NotImplementedError("calibrate() is milestone M1")


__all__ = ["Camera", "GroundHomography", "GroundTimeline", "calibrate", "fit_ground_homography"]
