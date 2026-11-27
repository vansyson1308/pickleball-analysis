"""Technique checks on COCO-17 pose (SPEC 5.8): the angle helpers (AC-6.1), the serve's legality (AC-6.2) and the
technique table (`checks.technique_table`, one row per shot x check)."""

from __future__ import annotations

from typing import Literal

import numpy as np

COCO_KP = {
    "nose": 0, "left_eye": 1, "right_eye": 2, "left_ear": 3, "right_ear": 4,
    "left_shoulder": 5, "right_shoulder": 6, "left_elbow": 7, "right_elbow": 8,
    "left_wrist": 9, "right_wrist": 10, "left_hip": 11, "right_hip": 12,
    "left_knee": 13, "right_knee": 14, "left_ankle": 15, "right_ankle": 16,
}  # fmt: skip
# USAP 7.C "clearly": beyond a line by this many trunk lengths (shoulders to hips); the server gets the doubt below it
CLEARLY = 0.25
KP_CONF = 0.3  # `pose.kp_conf`, the default of the checks' keypoint confidence floor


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


def serve_legality(kp17: np.ndarray, paddle_box: object, contact_uv: object, min_conf: float = KP_CONF,
                   margin_px: float | None = None) -> str:  # fmt: skip
    """FAULT / UNCERTAIN / OK for a volley serve from the server's keypoints at contact (USAP 7.C, COACHING_DIGEST 3).

    `contact_uv`: the ball contact as seen at the server's depth (the pipeline places the contact's height above his
    foot point), so image height compares with his waist; `paddle_box`: the paddle at contact (x1, y1, x2, y2[, conf]).
    FAULT only for a clear violation: the contact clearly above the waist (7.C.3; read from the hips' line, the COCO
    hip joints, which sit below the navel: the margin covers the difference) or the paddle's highest
    point clearly above the wrist (7.C.2), "clearly" meaning beyond `margin_px` (the pipeline's `technique.serve_clear_m`
    at the server's depth; else CLEARLY trunk lengths). UNCERTAIN when the hips or shoulders are below `min_conf`, or
    when no violation is seen and a criterion cannot be (no paddle, no contact, no confident wrist). The upward arc
    (7.C.1) and the feet (7.A) are not judged. From a camera behind and above the server a paddle reaching forward also
    rises in the image, so a level paddle pointing at the net can read above the wrist."""
    kp = np.asarray(kp17, dtype=float).reshape(17, 3)
    torso = [COCO_KP[k] for k in ("left_shoulder", "right_shoulder", "left_hip", "right_hip")]
    if (kp[torso, 2] < min_conf).any():
        return "UNCERTAIN"
    hip = kp[torso[2:], :2].mean(axis=0)
    trunk = float(np.linalg.norm(kp[torso[:2], :2].mean(axis=0) - hip))
    if not trunk > 1.0:
        return "UNCERTAIN"
    margin = CLEARLY * trunk if margin_px is None else float(margin_px)
    if contact_uv is not None and float(np.asarray(contact_uv, float)[1]) < hip[1] - margin:
        return "FAULT"
    wrists = [i for i in (COCO_KP["left_wrist"], COCO_KP["right_wrist"]) if kp[i, 2] >= min_conf]
    if paddle_box is not None and wrists:
        x1, y1, x2, y2 = (
            (float(getattr(paddle_box, k)) for k in ("x1", "y1", "x2", "y2"))
            if hasattr(paddle_box, "y1")
            else (float(v) for v in list(paddle_box)[:4])
        )
        centre = np.array([(x1 + x2) / 2, (y1 + y2) / 2])
        wrist = min(wrists, key=lambda i: float(np.linalg.norm(kp[i, :2] - centre)))  # the hand that holds the paddle
        if y1 < kp[wrist, 1] - margin:
            return "FAULT"
    return "OK" if paddle_box is not None and wrists and contact_uv is not None else "UNCERTAIN"


__all__ = ["CLEARLY", "COCO_KP", "KP_CONF", "angle_deg", "knee_angle_deg", "serve_legality"]
