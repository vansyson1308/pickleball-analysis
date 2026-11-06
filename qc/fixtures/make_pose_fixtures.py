"""Regenerate qc/fixtures/pose_cases.json (AC-6.1 / AC-6.2 fixtures). Deterministic.

    python qc/fixtures/make_pose_fixtures.py

knee_cases: hand-laid 2-D pixel skeletons (side view) with an exact knee angle at the chosen side.
angle_cases: point triplets (2-D and 3-D) with the exact angle at the middle point.
serve_cases: a near-end server seen by the default scenario camera (5 m high, 5 m behind the
  baseline, hFOV 80) with the ball contact BESIDE the hip (same depth) so image height compares
  with the waist line: OK (contact 0.6 m, paddle head down), FAULT_high (contact 1.3 m > waist),
  FAULT_paddle_up (paddle head above the wrist), UNCERTAIN (OK pose but hip/wrist conf 0.1).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from qc.sim.camera import make_camera  # noqa: E402
from qc.sim.court import CENTER_X  # noqa: E402
from qc.sim.detections import paddle_box  # noqa: E402
from qc.sim.pose import COCO, body_keypoints  # noqa: E402


def knee_case(theta: float, side: str):
    kp = np.zeros((17, 3))
    kp[:, 2] = 0.9
    base = np.array([400.0, 300.0])
    for i in range(17):
        kp[i, :2] = base + np.array([0.0, -120.0 + 5 * i])  # filler upper body
    s = "l" if side == "left" else "r"
    o = "r" if side == "left" else "l"
    hip = np.array([400.0, 400.0])
    knee = np.array([400.0, 500.0])
    a = np.radians(180.0 - theta)  # shin rotated from the thigh direction
    ankle = knee + 100.0 * np.array([np.sin(a), np.cos(a)])
    kp[COCO.index(f"{s}_hip"), :2] = hip
    kp[COCO.index(f"{s}_knee"), :2] = knee
    kp[COCO.index(f"{s}_ankle"), :2] = ankle
    # the other leg is straight (180 deg) so a side mix-up is detected
    kp[COCO.index(f"{o}_hip"), :2] = hip + [30, 0]
    kp[COCO.index(f"{o}_knee"), :2] = knee + [30, 0]
    kp[COCO.index(f"{o}_ankle"), :2] = knee + [30, 100]
    return {"side": side, "expected_deg": theta, "kp17": np.round(kp, 6).tolist()}


def serve_case(name, contact_z, paddle_up, low_conf=False):
    cam = make_camera(5.0, 5.0, 0.0, 80.0, target=(CENTER_X, 3.5, 0.0))
    foot = np.array([4.3, -0.4])
    contact = np.array([foot[0] + 0.45, foot[1], contact_z])
    wrist = contact + np.array([0.0, 0.0, 0.12 if not paddle_up else -0.12])
    kw = body_keypoints(foot, (0.0, 1.0), 155.0, 10.0, wrist)
    uv = cam.project(kw)
    conf = np.full(17, 0.9)
    if low_conf:
        for n in ("l_hip", "r_hip", "l_wrist", "r_wrist"):
            conf[COCO.index(n)] = 0.1
    pdir = np.array([0.0, 0.3, 0.95 if paddle_up else -0.95])
    pdir /= np.linalg.norm(pdir)
    pb = paddle_box(cam, wrist, pdir)
    cuv = cam.project([contact])[0]
    return {
        "name": name,
        "expected": name.split("_")[0],
        "kp17": np.round(np.c_[uv, conf], 4).tolist(),
        "paddle_box": np.round(pb, 3).tolist() + [0.8],
        "contact_uv": np.round(cuv, 3).tolist(),
        "world": {"contact_z": contact_z, "hip_z": float(kw[COCO.index("r_hip"), 2])},
    }


def main():
    knee = [knee_case(t, s) for t in (90.0, 120.0, 145.0, 160.0, 175.0) for s in ("left", "right")]
    angles = [
        {"a": [1, 0], "b": [0, 0], "c": [0, 1], "deg": 90.0},
        {"a": [1, 0], "b": [0, 0], "c": [-1, 0], "deg": 180.0},
        {"a": [1, 0], "b": [0, 0], "c": [1, 1], "deg": 45.0},
        {"a": [2, 2], "b": [1, 1], "c": [2, 1], "deg": 45.0},
        {"a": [1, 0, 0], "b": [0, 0, 0], "c": [0, 0, 1], "deg": 90.0},
        {"a": [1, 1, 0], "b": [0, 0, 0], "c": [0, 0, 5], "deg": 90.0},
        {"a": [1, 0, 0], "b": [0, 0, 0], "c": [0.5, float(np.sqrt(3) / 2), 0], "deg": 60.0},
    ]
    serve = [
        serve_case("OK_legal", 0.6, False),
        serve_case("FAULT_high", 1.3, False),
        serve_case("FAULT_paddle_up", 0.6, True),
        serve_case("UNCERTAIN_lowconf", 0.6, False, low_conf=True),
    ]
    out = {"coco17": COCO, "knee_cases": knee, "angle_cases": angles, "serve_cases": serve}
    (Path(__file__).parent / "pose_cases.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
