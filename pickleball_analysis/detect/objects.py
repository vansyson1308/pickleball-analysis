"""Ball & paddle detector (upstream `ball,person,paddle.pt`, YOLO26n). Its Person class is only a fallback."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..config import Config
from ..types import Box
from .models import effective_imgsz, load_yolo, resolve_path
from .parse import boxes_by_class, class_ids_for_roles
from .precision import Predictor


@dataclass
class ObjectDetections:
    balls: list[Box] = field(default_factory=list)
    paddles: list[Box] = field(default_factory=list)
    persons: list[Box] = field(default_factory=list)


class ObjectDetector:
    def __init__(self, cfg: Config, device: str, image_size: tuple[int, int]) -> None:
        self.cfg = cfg
        model = load_yolo(cfg.objects.weights)
        self.roles = class_ids_for_roles(getattr(model, "names", {}) or {0: "Paddle", 1: "Person", 2: "Pickleball"})
        self.imgsz = effective_imgsz(cfg.objects.imgsz, image_size)
        weights, batch = resolve_path(cfg.objects.weights), int(cfg.detect.batch)
        self.predict = Predictor(model, "objects", device, self.imgsz, cfg, weights=weights, batch=batch,
                                 section="objects")  # fmt: skip

    def __call__(self, images: list[np.ndarray], with_persons: bool = False) -> list[ObjectDetections]:
        if not images:
            return []
        conf = min(
            float(self.cfg.objects.conf), float(self.cfg.objects.ball_store_conf), float(self.cfg.objects.person_conf)
        )
        results = self.predict(images, conf=conf)
        out: list[ObjectDetections] = []
        for r in results:
            out.append(
                ObjectDetections(
                    balls=boxes_by_class(r, self.roles["ball"], float(self.cfg.objects.ball_store_conf)),
                    paddles=boxes_by_class(r, self.roles["paddle"], float(self.cfg.objects.conf)),
                    persons=boxes_by_class(r, self.roles["person"], float(self.cfg.objects.person_conf))
                    if with_persons
                    else [],
                )
            )
        return out
