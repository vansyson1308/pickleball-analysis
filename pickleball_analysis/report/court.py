"""Source-resolution calibration frames and projections of the camera actually in use."""

from __future__ import annotations

import numpy as np

from ..calib.camera import Camera
from ..calib.timeline import build_timeline
from ..config import load_config
from ..geometry import CALIB_POINTS_WORLD, COURT_KEYPOINT_NAMES, COURT_KEYPOINTS_WORLD, COURT_LINES

LABELS = [
    "Góc xa trái",
    "Góc xa phải",
    "Góc gần phải",
    "Góc gần trái",
    "Bếp xa trái",
    "Bếp xa phải",
    "Bếp gần trái",
    "Bếp gần phải",
    "Giữa cuối sân xa",
    "Giữa bếp xa",
    "Giữa bếp gần",
    "Giữa cuối sân gần",
    "Chân lưới trái",
    "Chân lưới phải",
    "Đỉnh lưới trái",
    "Đỉnh lưới phải",
    "Đỉnh lưới giữa",
    "Đỉnh cột trái",
    "Đỉnh cột phải",
    "Chân cột trái",
    "Chân cột phải",
]


def court_data(run, detections, source, review, match, images):
    cfg = load_config(overrides=run.get("calibration_config"))
    size = tuple(run["image_size"])
    manual = Camera.from_dict(run["manual_camera"]) if run.get("manual_camera") else None
    timeline = match.calib_timeline if match is not None else build_timeline(detections, size, cfg, manual=manual)
    pool = [fd.frame for fd in detections if fd.court_kps is not None] or [fd.frame for fd in detections]
    chosen = {pool[int(i)] for i in np.linspace(0, len(pool) - 1, min(9, len(pool)))} if pool else set()
    target = manual.info.get("frame") if manual else None
    if target is None:
        target = float(cfg.calib.manual_frame_s) * float(run["fps_source"])
    initial = min(pool, key=lambda f: abs(f - target)) if pool else 0
    chosen.add(initial)
    if manual and manual.info.get("frame") is not None:
        chosen.add(int(manual.info["frame"]))
        initial = int(manual.info["frame"])
    media = images(source, sorted(chosen), review, full_size=True)
    by_frame = {fd.frame: fd for fd in detections}
    frames = []

    def projected(frame):
        mapper = timeline.at(frame) if timeline.status != "failed" else None
        lines = []
        if mapper is not None:
            for a, b in COURT_LINES:
                xyz = np.linspace(COURT_KEYPOINTS_WORLD[a], COURT_KEYPOINTS_WORLD[b], 20)
                uv = mapper.ground_to_image(xyz[:, :2])
                if np.isfinite(uv).all():
                    lines.append(uv.tolist())
        return lines

    for frame in sorted(chosen):
        fd = by_frame.get(frame)
        auto = []
        if fd is not None and fd.court_kps is not None:
            auto = [
                dict(name=name, u=float(k[0]), v=float(k[1]))
                for name, k in zip(COURT_KEYPOINT_NAMES, fd.court_kps, strict=True)
                if k[2] >= float(cfg.court.kp_conf) and np.isfinite(k[:2]).all()
            ]
        frames.append(dict(frame=frame, image=media[frame], lines=projected(frame), auto_points=auto))
    points = manual.info.get("points", []) if manual else []
    points = [p for p in points if p.get("name") in CALIB_POINTS_WORLD]
    if points:
        projected_points = manual.project(np.array([CALIB_POINTS_WORLD[p["name"]] for p in points]))
        points = [
            {**p, "residual_px": float(np.linalg.norm(uv - [p["u"], p["v"]]))}
            for p, uv in zip(points, projected_points, strict=True)
        ]
    camera = timeline.main_camera()
    result = None
    if camera is not None:
        result = dict(
            principal_point=camera.K[:2, 2].tolist(),
            mean_px=float(np.mean([p["residual_px"] for p in points]))
            if points
            else timeline.summary()["reproj_err_px"],
            max_px=max((p["residual_px"] for p in points), default=timeline.summary()["reproj_err_max_px"]),
            points=points,
        )
    return {
        "status": timeline.status,
        "summary": timeline.summary(),
        "camera_result": result,
        "frames": frames,
        "initial": initial,
        "points": points,
        "points_frame": initial,
        "near_baseline": manual.info.get("near_baseline") if manual else None,
        "projection_frames": [dict(frame=f, lines=projected(f)) for f in sorted({initial, *timeline._frames})],
        "min_points": int(cfg.court.min_kps),
        "point_warn_px": float(cfg.calib.manual_point_warn_px),
        "names": [
            dict(name=name, label=label, xyz=list(xyz))
            for (name, xyz), label in zip(CALIB_POINTS_WORLD.items(), LABELS, strict=True)
        ],
        "lines": [[COURT_KEYPOINTS_WORLD[a].tolist(), COURT_KEYPOINTS_WORLD[b].tolist()] for a, b in COURT_LINES],
    }
