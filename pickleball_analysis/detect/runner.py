"""Run all detectors over video frames and emit the FrameDetections stream (the test seam)."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

import numpy as np

from ..config import Config
from ..types import FrameDetections
from .court import CourtDetector, CourtSchedule
from .device import resolve_device, use_half
from .objects import ObjectDetector
from .persons import PersonDetector, build_person_detector

log = logging.getLogger(__name__)


@dataclass
class DetectorTimings:
    court_s: float = 0.0
    persons_s: float = 0.0
    objects_s: float = 0.0
    frames: int = 0
    court_calls: int = 0
    extra: dict[str, str] = field(default_factory=dict)


class DetectionRunner:
    def __init__(self, cfg: Config, image_size: tuple[int, int], device: str | int | None = "auto") -> None:
        self.cfg = cfg
        self.device = resolve_device(device if device is not None else cfg.get("device", "auto"))
        self.half = use_half(self.device)
        self.court = CourtDetector(cfg, self.device, self.half, image_size)
        self.objects = ObjectDetector(cfg, self.device, self.half, image_size)
        self.persons: PersonDetector | None = build_person_detector(cfg, self.device, self.half, image_size)
        self.schedule = CourtSchedule(cfg)
        self.timings = DetectorTimings()
        self.timings.extra["device"] = self.device
        self.timings.extra["persons_source"] = "coco" if self.persons is not None else "object_model"
        self.timings.extra["imgsz"] = (
            f"court={self.court.imgsz} objects={self.objects.imgsz} "
            f"persons={self.persons.imgsz if self.persons is not None else self.objects.imgsz}"
        )

    def run(self, frames: Iterable[tuple[int, float, np.ndarray]]) -> Iterator[FrameDetections]:
        batch_size = max(1, int(self.cfg.detect.batch))
        batch: list[tuple[int, float, np.ndarray]] = []
        t0: float | None = None
        for item in frames:
            if t0 is None:
                t0 = item[1]
            batch.append(item)
            if len(batch) >= batch_size:
                yield from self._run_batch(batch, t0)
                batch = []
        if batch:
            yield from self._run_batch(batch, t0 or 0.0)

    def _run_batch(self, batch: list[tuple[int, float, np.ndarray]], t0: float) -> list[FrameDetections]:
        images = [img for _, _, img in batch]
        due = [self.schedule.due(t - t0) for _, t, _ in batch]
        court_imgs = [img for img, d in zip(images, due, strict=True) if d]

        start = time.perf_counter()
        court_kps = iter(self.court(court_imgs))
        self.timings.court_s += time.perf_counter() - start
        self.timings.court_calls += len(court_imgs)

        start = time.perf_counter()
        objs = self.objects(images, with_persons=self.persons is None)
        self.timings.objects_s += time.perf_counter() - start

        if self.persons is not None:
            start = time.perf_counter()
            persons = self.persons(images)
            self.timings.persons_s += time.perf_counter() - start
        else:
            persons = [o.persons for o in objs]

        out: list[FrameDetections] = []
        for (frame, t, _), is_due, obj, pers in zip(batch, due, objs, persons, strict=True):
            out.append(
                FrameDetections(
                    frame=int(frame),
                    t=float(t),
                    court_kps=next(court_kps) if is_due else None,
                    persons=pers,
                    balls=obj.balls,
                    paddles=obj.paddles,
                )
            )
        self.timings.frames += len(batch)
        return out
