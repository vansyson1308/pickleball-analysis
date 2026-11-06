"""Technique checks on COCO-17 pose (SPEC 5.8). Geometry helpers now; checks are milestone M6."""

from __future__ import annotations

from typing import Literal

import numpy as np

COCO_KP = {
    "nose": 0, "left_eye": 1, "right_eye": 2, "left_ear": 3, "right_ear": 4,
    "left_shoulder": 5, "right_shoulder": 6, "left_elbow": 7, "right_elbow": 8,
    "left_wrist": 9, "right_wrist": 10, "left_hip": 11, "right_hip": 12,
    "left_knee": 13, "right_knee": 14, "left_ankle": 15, "right_ankle": 16,
}  # fmt: skip


def angle_deg(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    """Angle ABC at vertex b, in degrees (2-D or 3-D points). NaN if a segment has zero length."""
    a, b, c = (np.asarray(p, dtype=float).ravel() for p in (a, b, c))
    ba, bc = a - b, c - b
    n = float(np.linalg.norm(ba) * np.linalg.norm(bc))
    if n <= 1e-12 or not np.isfinite(n):
        return float("nan")
    cos = float(np.clip(np.dot(ba, bc) / n, -1.0, 1.0))
    return float(np.degrees(np.arccos(cos)))


def knee_angle_deg(kp17: np.ndarray, side: Literal["left", "right"]) -> float:
    """Hip-knee-ankle angle (180 = straight leg) from a (17, 3) COCO keypoint array (u, v, conf)."""
    kp = np.asarray(kp17, dtype=float)
    hip, knee, ankle = (COCO_KP[f"{side}_{j}"] for j in ("hip", "knee", "ankle"))
    return angle_deg(kp[hip, :2], kp[knee, :2], kp[ankle, :2])


def serve_legality(kp17: np.ndarray, paddle_box: object, contact_uv: object) -> str:
    raise NotImplementedError("serve_legality is milestone M6")


__all__ = ["COCO_KP", "angle_deg", "knee_angle_deg", "serve_legality"]
