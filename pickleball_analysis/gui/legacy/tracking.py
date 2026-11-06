from __future__ import annotations

import numpy as np

from .common import role_from_class_id, to_numpy
from .types import DetectedObject

# Upstream #5: `supervision` was an undeclared optional dependency (tracking silently off) and
# `sv.ByteTrack` was removed in supervision >= 0.26 (crash); IDs were also mapped by list index.
# The legacy GUI no longer tracks IDs; the analysis pipeline has its own tracker (pickleball_analysis.track).
HAS_SUPERVISION = False


class DetectionTracker:
    def __init__(self, class_map: dict[int, str], role_ids: dict[str, int | None]) -> None:
        self.class_map = class_map
        self.role_ids = role_ids
        self.ball_tracker = None
        self.player_tracker = None

    def update_mappings(self, class_map: dict[int, str], role_ids: dict[str, int | None]) -> None:
        self.class_map = class_map
        self.role_ids = role_ids

    def reset(self, frame_rate: float = 30.0) -> None:
        del frame_rate
        self.ball_tracker = None
        self.player_tracker = None

    def extract_detections(self, result: object) -> list[DetectedObject]:
        boxes_data = to_numpy(getattr(getattr(result, "boxes", None), "data", None))
        if boxes_data.size == 0:
            return []
        if boxes_data.ndim == 1:
            boxes_data = np.expand_dims(boxes_data, 0)

        detections: list[DetectedObject] = []
        for row in boxes_data:
            if len(row) < 6:
                continue
            x1, y1, x2, y2 = (int(value) for value in row[:4])
            confidence, class_id = float(row[4]), int(row[5])
            label = self.class_map.get(class_id, f"class_{class_id}")
            role = role_from_class_id(class_id, self.role_ids)
            center_x, center_y = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
            anchor = (center_x, float(y2)) if role == "person" else (center_x, center_y)
            detections.append(
                DetectedObject(
                    class_id=class_id,
                    confidence=confidence,
                    label=label,
                    role=role,
                    box_xyxy=(x1, y1, x2, y2),
                    anchor_xy=anchor,
                )
            )
        detections.sort(key=lambda detection: detection.confidence, reverse=True)
        return detections

    def apply_tracking(self, detections: list[DetectedObject]) -> list[DetectedObject]:
        return detections  # no ID tracking in the legacy GUI (see note above)


class TrajectoryInterpolator:
    def __init__(self, max_gap: int = 8) -> None:
        self.max_gap = max_gap
        self.last_point: tuple[int, int] | None = None
        self.second_last_point: tuple[int, int] | None = None
        self.gap = 0

    def reset(self) -> None:
        self.last_point = None
        self.second_last_point = None
        self.gap = 0

    def update(self, point: tuple[int, int] | None) -> tuple[tuple[int, int] | None, bool]:
        if point is not None:
            self.second_last_point = self.last_point
            self.last_point = point
            self.gap = 0
            return point, False

        # Upstream #9: this used to *extrapolate* (last + delta * gap * 0.5). A real-time view cannot interpolate
        # without future samples, so missing points stay missing. Offline interpolation: track.interp.
        self.gap += 1
        return None, False
