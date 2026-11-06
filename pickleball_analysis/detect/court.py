"""Court keypoint detector (upstream YOLO26m-pose, 14 kps) with fixed-camera sampling schedule."""

from __future__ import annotations

from typing import Any

import numpy as np

from ..config import Config
from .models import effective_imgsz, load_yolo, precision_kwargs
from .parse import best_court_keypoints


class CourtSchedule:
    """Fixed camera (SPEC 5.2): sample every `sample_every_s_initial` during the first `initial_window_s`,
    then every `sample_every_s_after` as a drift check. Times are relative to the first processed frame."""

    def __init__(self, cfg: Config) -> None:
        self.initial = float(cfg.court.sample_every_s_initial)
        self.window = float(cfg.court.initial_window_s)
        self.after = float(cfg.court.sample_every_s_after)
        self._next: float | None = None

    def due(self, t_rel: float) -> bool:
        if self._next is None:
            self._next = 0.0
        if t_rel + 1e-9 < self._next:
            return False
        step = self.initial if t_rel < self.window else self.after
        while self._next <= t_rel + 1e-9:
            self._next += step
        return True


class CourtDetector:
    def __init__(self, cfg: Config, device: str, half: bool, image_size: tuple[int, int]) -> None:
        self.cfg = cfg
        self.model = load_yolo(cfg.court.weights)
        self.device = device
        self.half = half
        self.imgsz = effective_imgsz(cfg.court.imgsz, image_size, cfg.court.max_upscale)

    def __call__(self, images: list[np.ndarray]) -> list[np.ndarray | None]:
        if not images:
            return []
        results: list[Any] = self.model.predict(
            images,
            imgsz=self.imgsz,
            conf=float(self.cfg.court.conf),
            device=self.device,
            **precision_kwargs(self.half),
            verbose=False,
        )
        return [best_court_keypoints(r, 14, float(self.cfg.court.kp_conf)) for r in results]
