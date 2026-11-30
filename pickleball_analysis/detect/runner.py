"""Run all detectors over video frames and emit the FrameDetections stream (the test seam)."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

import numpy as np

from ..config import Config
from ..track.appearance import AppearanceParams, frame_descriptors
from ..types import FrameDetections
from .court import CourtDetector, CourtSchedule, court_usable
from .device import resolve_device
from .objects import ObjectDetector
from .persons import PersonDetector, build_person_detector

log = logging.getLogger(__name__)


@dataclass
class DetectorTimings:
    court_s: float = 0.0
    persons_s: float = 0.0
    objects_s: float = 0.0
    appearance_s: float = 0.0
    frames: int = 0
    court_calls: int = 0
    frames_with_persons: int = 0
    frames_with_balls: int = 0
    n_persons: int = 0
    n_balls: int = 0
    extra: dict[str, str] = field(default_factory=dict)

    def detection_stats(self) -> dict[str, float | int]:
        n = max(1, self.frames)
        return {
            "frames": self.frames,
            "frames_with_persons": self.frames_with_persons,
            "frames_with_balls": self.frames_with_balls,
            "persons": self.n_persons,
            "balls": self.n_balls,
            "person_frame_frac": self.frames_with_persons / n if self.frames else 0.0,
            "ball_frame_frac": self.frames_with_balls / n if self.frames else 0.0,
        }


class DetectionRunner:
    def __init__(
        self, cfg: Config, image_size: tuple[int, int], device: str | int | None = "auto", court: bool = True
    ) -> None:
        """`court=False` (manual calibration, static camera): the court model is never loaded or run."""
        self.cfg = cfg
        self.device = resolve_device(device if device is not None else cfg.get("device", "auto"))
        self.court: CourtDetector | None = CourtDetector(cfg, self.device, image_size) if court else None
        self.objects = ObjectDetector(cfg, self.device, image_size)
        self.persons: PersonDetector | None = build_person_detector(cfg, self.device, image_size)
        self.schedule = CourtSchedule(cfg)
        self.appearance = AppearanceParams.from_config(cfg.get("appearance"))
        self.timings = DetectorTimings()
        self.timings.extra["device"] = self.device
        self.timings.extra["persons_source"] = "coco" if self.persons is not None else "object_model"
        self.timings.extra["imgsz"] = (
            f"court={self.court.imgsz if self.court is not None else 'off'} objects={self.objects.imgsz} "
            f"persons={self.persons.imgsz if self.persons is not None else self.objects.imgsz}"
        )

    def precision(self) -> dict[str, str]:
        """Per-model precision decision (fp16/fp32 + reason); 'undecided' until the model first ran."""
        out = {"court": self.court.predict.note if self.court is not None else "off (manual calibration)"}
        out["objects"] = self.objects.predict.note
        if self.persons is not None:
            out["persons"] = self.persons.predict.note
        return out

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
        due = [self.court is not None and self.schedule.due(t - t0) for _, t, _ in batch]
        court_imgs = [img for img, d in zip(images, due, strict=True) if d]

        start = time.perf_counter()
        court_list = self.court(court_imgs) if self.court is not None else []
        cc = self.cfg.court
        self.schedule.report(any(court_usable(k, float(cc.kp_conf), int(cc.min_kps)) for k in court_list))
        court_kps = iter(court_list)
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

        start = time.perf_counter()
        prm = self.appearance
        appear = [frame_descriptors(img, pers, prm=prm) for img, pers in zip(images, persons, strict=True)]
        self.timings.appearance_s += time.perf_counter() - start

        out: list[FrameDetections] = []
        for (frame, t, _), is_due, obj, pers, app in zip(batch, due, objs, persons, appear, strict=True):
            out.append(
                FrameDetections(
                    frame=int(frame),
                    t=float(t),
                    court_kps=next(court_kps) if is_due else None,
                    persons=pers,
                    balls=obj.balls,
                    paddles=obj.paddles,
                    appearance=app,
                )
            )
        self.timings.frames += len(batch)
        for fd in out:
            confident = sum(b.conf >= self.cfg.ball.conf for b in fd.balls)
            self.timings.frames_with_persons += bool(fd.persons)
            self.timings.frames_with_balls += bool(confident)
            self.timings.n_persons += len(fd.persons)
            self.timings.n_balls += confident
        return out
