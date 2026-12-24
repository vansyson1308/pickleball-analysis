"""COCO person detector (default Ultralytics yolo26s.pt), safety-gated download, configurable weights."""

from __future__ import annotations

import logging

import numpy as np

from ..config import Config
from ..types import Box
from .models import effective_imgsz, ensure_pretrained, load_yolo
from .parse import boxes_by_class
from .precision import Predictor

log = logging.getLogger(__name__)


def persons_batch(batch: int, every: int) -> int:
    """The persons model's batch (its TensorRT engine's): the persons frames of one video's batch of `batch` frames
    when it sees every `every`-th. Longer calls (several videos) are split, shorter padded, by the predictor."""
    return -(-max(1, batch) // max(1, every))


class PersonDetector:
    def __init__(self, cfg: Config, device: str, image_size: tuple[int, int]) -> None:
        pc = cfg.persons
        path = ensure_pretrained(
            str(pc.weights),
            cache_dir=str(pc.cache_dir),
            url_template=str(pc.download_url),
            sha256=pc.get("sha256"),
            allow_download=bool(pc.allow_download),
        )
        self.weights_path = path
        self.class_id = int(pc.coco_person_class)
        self.conf = float(pc.conf)
        self.imgsz = effective_imgsz(pc.imgsz, image_size)
        batch = persons_batch(int(cfg.detect.batch), int(pc.get("every", 1)))
        self.predict = Predictor(load_yolo(path), "persons", device, self.imgsz, cfg, weights=path, batch=batch,
                                 section="persons")  # fmt: skip

    def __call__(self, images: list[np.ndarray]) -> list[list[Box]]:
        if not images:
            return []
        results = self.predict(images, conf=self.conf, classes=[self.class_id])
        return [boxes_by_class(r, self.class_id, self.conf) for r in results]


def build_person_detector(cfg: Config, device: str, image_size: tuple[int, int]) -> PersonDetector | None:
    """Return a COCO PersonDetector, or None meaning "use the object model's Person class".

    None is returned when `persons.source == object_model`, or when the COCO weights cannot be obtained
    (offline, checksum/scan refusal) and `persons.fallback_to_object_model` is true.
    """
    if str(cfg.persons.source) == "object_model":
        return None
    try:
        return PersonDetector(cfg, device, image_size)
    except Exception as exc:
        if not bool(cfg.persons.fallback_to_object_model):
            raise
        log.warning("COCO person detector unavailable (%s); falling back to object-model Person class", exc)
        return None
