"""Camera calibration (SPEC 5.3): pinhole `Camera` from court keypoints, label-mirror correction, static lock.

`calib.ground` (M0 ground homography) remains only as a logged fallback when pinhole calibration fails.
"""

from __future__ import annotations

from .camera import Camera
from .ground import GroundHomography, GroundTimeline, fit_ground_homography
from .labels import LABEL_PERMS, relabel
from .manual import calibrate_from_points, load_camera, save_camera, scale_camera
from .solve import CalibrationError, calibrate, detect_label_mode, focal_from_homography

__all__ = [
    "LABEL_PERMS",
    "CalibrationError",
    "Camera",
    "GroundHomography",
    "GroundTimeline",
    "calibrate",
    "calibrate_from_points",
    "load_camera",
    "save_camera",
    "scale_camera",
    "detect_label_mode",
    "fit_ground_homography",
    "focal_from_homography",
    "relabel",
]
