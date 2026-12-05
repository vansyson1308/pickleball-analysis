"""Run all detectors over video frames and emit the FrameDetections stream (the test seam).

One runner holds one instance of each model; a `Lane` is one video's place in it (its court schedule and start), so
frames of several videos can share a model call (`detect`, DECISIONS D46: one model process fed by many decoders)."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

import numpy as np

from ..config import Config
from ..track.appearance import AppearanceParams, frame_descriptors
from ..types import Box, FrameDetections
from .court import CourtDetector, CourtSchedule, court_usable
from .device import resolve_device
from .fill import between
from .objects import ObjectDetections, ObjectDetector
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


@dataclass
class Pending:
    """A frame whose models ran but whose persons wait for the lane's next persons frame (`persons.every`)."""

    frame: int
    t: float
    image: np.ndarray
    court_kps: np.ndarray | None
    objects: ObjectDetections


@dataclass
class Lane:
    """One video in the runner: its court schedule, its first frame's time, and (`persons.every` k > 1) the frames
    seen, the last persons frame's boxes and the frames waiting for the next one."""

    schedule: CourtSchedule
    t0: float | None = None
    seen: int = 0
    key: list[Box] = field(default_factory=list)
    pending: list[Pending] = field(default_factory=list)


Item = tuple[Lane, int, float, np.ndarray]  # (lane, frame, t, BGR image)
Ready = tuple[Lane, Pending, list[Box]]  # a frame and its persons, complete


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
        self.every = max(1, int(cfg.persons.get("every", 1))) if self.persons is not None else 1
        self.fill_iou = float(cfg.persons.get("fill_iou", 0.3))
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
        out = {"court": self.court.predict.summary() if self.court is not None else "off (manual calibration)"}
        out["objects"] = self.objects.predict.summary()
        if self.persons is not None:
            out["persons"] = self.persons.predict.summary()
        return out

    def new_lane(self) -> Lane:
        return Lane(CourtSchedule(self.cfg))

    def run(self, frames: Iterable[tuple[int, float, np.ndarray]]) -> Iterator[FrameDetections]:
        """One video: batches of `detect.batch` frames, in order."""
        batch_size, lane = max(1, int(self.cfg.detect.batch)), self.new_lane()
        batch: list[Item] = []
        for item in frames:
            batch.append((lane, *item))
            if len(batch) >= batch_size:
                yield from (fd for _, fd in self.detect(batch))
                batch = []
        if batch:
            yield from (fd for _, fd in self.detect(batch))
        yield from (fd for _, fd in self.flush(lane))

    def detect(self, batch: list[Item]) -> list[tuple[Lane, FrameDetections]]:
        """One call of each model on the batch's frames, whatever lane (video) each comes from; the frames that are
        complete, each lane's in its order. With `persons.every` k > 1 the persons model sees a lane's every k-th frame
        and a frame between waits for the next one (its boxes interpolated, `fill`): `flush(lane)` ends a lane."""
        for lane, _, t, _ in batch:
            lane.t0 = t if lane.t0 is None else lane.t0
        images = [img for *_, img in batch]
        due = [self.court is not None and lane.schedule.due(t - lane.t0) for lane, _, t, _ in batch]
        court_kps = iter(self._court(batch, images, due))

        start = time.perf_counter()
        objs = self.objects(images, with_persons=self.persons is None)
        self.timings.objects_s += time.perf_counter() - start

        keys = [self._key(lane) for lane, *_ in batch] if self.persons is not None else [False] * len(batch)
        found = iter(self._persons([img for img, k in zip(images, keys, strict=True) if k]))
        ready: list[Ready] = []
        for (lane, frame, t, img), is_due, obj, key in zip(batch, due, objs, keys, strict=True):
            p = Pending(int(frame), float(t), img, next(court_kps) if is_due else None, obj)
            if self.persons is None:
                ready.append((lane, p, obj.persons))
            elif key:
                ready += self._resolve(lane, p, next(found))
            else:
                lane.pending.append(p)
        return self._emit(ready)

    def flush(self, lane: Lane) -> list[tuple[Lane, FrameDetections]]:
        """The frames of a lane still waiting for a persons frame (its video ended): the last becomes one."""
        if not lane.pending:
            return []
        last = lane.pending.pop()
        return self._emit(self._resolve(lane, last, self._persons([last.image])[0]))

    def _court(self, batch: list[Item], images: list[np.ndarray], due: list[bool]) -> list[np.ndarray | None]:
        """The court model on the due frames; each lane of the batch hears whether one of its frames showed a court."""
        court_imgs = [img for img, d in zip(images, due, strict=True) if d]
        start = time.perf_counter()
        court_list = self.court(court_imgs) if self.court is not None else []
        cc = self.cfg.court
        usable = iter([court_usable(k, float(cc.kp_conf), int(cc.min_kps)) for k in court_list])
        found: dict[int, tuple[Lane, bool]] = {}
        for (lane, *_), d in zip(batch, due, strict=True):
            hit = next(usable) if d else False
            found[id(lane)] = (lane, found.get(id(lane), (lane, False))[1] or hit)
        for lane, hit in found.values():
            lane.schedule.report(hit)
        self.timings.court_s += time.perf_counter() - start
        self.timings.court_calls += len(court_imgs)
        return court_list

    def _key(self, lane: Lane) -> bool:
        """This frame of the lane goes to the persons model (its first, then every `every`-th)."""
        key, lane.seen = lane.seen % self.every == 0, lane.seen + 1
        return key

    def _persons(self, images: list[np.ndarray]) -> list[list[Box]]:
        start = time.perf_counter()
        out = self.persons(images) if images and self.persons is not None else []
        self.timings.persons_s += time.perf_counter() - start
        return out

    def _resolve(self, lane: Lane, p: Pending, boxes: list[Box]) -> list[Ready]:
        """A persons frame: the lane's waiting frames get boxes interpolated from its last persons frame to this one."""
        n = len(lane.pending)
        out = [
            (lane, q, between(lane.key, boxes, (i + 1) / (n + 1), self.fill_iou)) for i, q in enumerate(lane.pending)
        ]
        lane.pending, lane.key = [], boxes
        return [*out, (lane, p, boxes)]

    def _emit(self, ready: list[Ready]) -> list[tuple[Lane, FrameDetections]]:
        start = time.perf_counter()
        appear = [frame_descriptors(p.image, boxes, prm=self.appearance) for _, p, boxes in ready]
        self.timings.appearance_s += time.perf_counter() - start
        out = [(lane, FrameDetections(frame=p.frame, t=p.t, court_kps=p.court_kps, persons=boxes, balls=p.objects.balls,
                                      paddles=p.objects.paddles, appearance=app))
               for (lane, p, boxes), app in zip(ready, appear, strict=True)]  # fmt: skip
        self.timings.frames += len(out)
        for _, fd in out:
            confident = sum(b.conf >= self.cfg.ball.conf for b in fd.balls)
            self.timings.frames_with_persons += bool(fd.persons)
            self.timings.frames_with_balls += bool(confident)
            self.timings.n_persons += len(fd.persons)
            self.timings.n_balls += confident
        return out
