"""Manual calibration inputs for saved-detection replay; no video/model inference."""

from __future__ import annotations

import json
from pathlib import Path

from ..config import Config
from ..geometry import NET_Y_M
from .camera import Camera
from .manual import calibrate_from_points, load_camera, scale_camera, validate_manual_camera
from .tool import load_points_file, scale_points, summary_lines


def camera_for_replay(
    points_path: str | None, calib_path: str | None, size: tuple[int, int], cfg: Config
) -> Camera | None:
    if points_path:
        points, source_size = load_points_file(points_path)
        if len(points) < int(cfg.court.min_kps):
            raise ValueError(f"review calibration needs at least {cfg.court.min_kps} named points")
        if source_size:
            if source_size[0] * size[1] != source_size[1] * size[0]:
                raise ValueError("points image has a different aspect ratio from the saved video")
            points = scale_points(points, source_size, size)
        camera = calibrate_from_points(points, size, cfg)
        doc = json.loads(Path(points_path).read_text(encoding="utf-8"))
        if isinstance(doc, dict):
            camera.info["frame"] = doc.get("frame", doc.get("read_from_frame"))
            camera.info["near_baseline"] = doc.get("near_baseline")
    elif calib_path:
        camera = scale_camera(load_camera(calib_path, cfg), size)
    else:
        return None
    if camera.center[1] > NET_Y_M:
        raise ValueError(
            "chosen near baseline is on the opposite end from the camera; "
            "swap near/far AND left/right together (180 degrees) in panel 0"
        )
    validate_manual_camera(camera, cfg)
    for line in summary_lines(camera):
        print(line)
    return camera
