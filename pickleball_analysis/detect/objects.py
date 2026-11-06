"""Ball & paddle detector (upstream `ball,person,paddle.pt`, YOLO26n). Its Person class is only a fallback."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..config import Config
from ..types import Box
from .models import effective_imgsz, load_yolo, precision_kwargs
from .parse import boxes_by_class, class_ids_for_roles


@dataclass
class ObjectDetections:
    balls: list[Box] = field(default_factory=list)
    paddles: list[Box] = field(default_factory=list)
    persons: list[Box] = field(default_factory=list)


class ObjectDetector:
    def __init__(self, cfg: Config, device: str, half: bool, image_size: tuple[int, int]) -> None:
        self.cfg = cfg
        self.model = load_yolo(cfg.objects.weights)
        self.roles = class_ids_for_roles(
            getattr(self.model, "names", {}) or {0: "Paddle", 1: "Person", 2: "Pickleball"}
        )
        self.device = device
        self.half = half
        self.imgsz = effective_imgsz(cfg.objects.imgsz, image_size, cfg.objects.max_upscale)

    def __call__(self, images: list[np.ndarray], with_persons: bool = False) -> list[ObjectDetections]:
        if not images:
            return []
        conf = min(float(self.cfg.objects.conf), float(self.cfg.ball.conf), float(self.cfg.objects.person_conf))
        results = self.model.predict(
            images, imgsz=self.imgsz, conf=conf, device=self.device, **precision_kwargs(self.half), verbose=False
        )
        out: list[ObjectDetections] = []
        for r in results:
            out.append(
                ObjectDetections(
                    balls=boxes_by_class(r, self.roles["ball"], float(self.cfg.ball.conf)),
                    paddles=boxes_by_class(r, self.roles["paddle"], float(self.cfg.objects.conf)),
                    persons=boxes_by_class(r, self.roles["person"], float(self.cfg.objects.person_conf))
                    if with_persons
                    else [],
                )
            )
        return out
