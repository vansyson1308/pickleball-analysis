"""Court keypoint detector (upstream YOLO26m-pose, 14 kps) with fixed-camera sampling schedule."""

from __future__ import annotations

from typing import Any

import numpy as np

from ..config import Config
from .models import effective_imgsz, load_yolo
from .parse import best_court_keypoints
from .precision import Predictor


class CourtSchedule:
    """Fixed camera (SPEC 5.2): sample every `sample_every_s_initial` during the first `initial_window_s`,
    then every `sample_every_s_after` as a drift check. Times are relative to the first processed frame.

    Until a usable court has been found (`report(True)`), it searches every `search_every_s` instead, so a clip that
    opens without the court in view (e.g. data/test.mp4 for its first second) still gets calibrated."""

    def __init__(self, cfg: Config) -> None:
        self.initial = float(cfg.court.sample_every_s_initial)
        self.window = float(cfg.court.initial_window_s)
        self.after = float(cfg.court.sample_every_s_after)
        self.search = float(cfg.court.search_every_s)
        self.found = False
        self._next: float | None = None

    def report(self, found: bool) -> None:
        """Feed back whether a sampled frame gave a usable court."""
        self.found = self.found or bool(found)

    def due(self, t_rel: float) -> bool:
        if self._next is None:
            self._next = 0.0
        if t_rel + 1e-9 < self._next:
            return False
        if not self.found:
            step = self.search
        else:
            step = self.initial if t_rel < self.window else self.after
        while self._next <= t_rel + 1e-9:
            self._next += step
        return True


def court_usable(kps: np.ndarray | None, kp_conf: float, min_kps: int) -> bool:
    return kps is not None and int(np.sum(np.asarray(kps)[:, 2] >= kp_conf)) >= int(min_kps)


class CourtDetector:
    def __init__(self, cfg: Config, device: str, image_size: tuple[int, int]) -> None:
        self.cfg = cfg
        self.imgsz = effective_imgsz(cfg.court.imgsz, image_size)
        self.predict = Predictor(load_yolo(cfg.court.weights), "court", device, self.imgsz, cfg)

    def __call__(self, images: list[np.ndarray]) -> list[np.ndarray | None]:
        if not images:
            return []
        results: list[Any] = self.predict(images, conf=float(self.cfg.court.conf))
        return [best_court_keypoints(r, 14, float(self.cfg.court.kp_conf)) for r in results]
