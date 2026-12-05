"""The runner's lanes (D46): several videos share one model call, each keeps its own court schedule and start."""

from __future__ import annotations

import math

import numpy as np

from pickleball_analysis.config import load_config
from pickleball_analysis.detect.objects import ObjectDetections
from pickleball_analysis.detect.runner import DetectionRunner, DetectorTimings
from pickleball_analysis.track.appearance import AppearanceParams
from pickleball_analysis.types import Box

FPS = 30.0


def stub_runner(monkeypatch) -> DetectionRunner:
    """Models replaced: the court model finds a court in a frame whose first pixel is 1, none otherwise."""
    runner = DetectionRunner.__new__(DetectionRunner)
    runner.cfg = load_config()
    runner.persons = None
    runner.appearance = AppearanceParams.from_config(runner.cfg.appearance)
    runner.timings = DetectorTimings()
    runner.court = lambda images: [
        np.column_stack([np.zeros((14, 2)), np.full(14, float(im[0, 0, 0]))]) for im in images
    ]
    runner.objects = lambda images, **kw: [ObjectDetections() for _ in images]
    monkeypatch.setattr("pickleball_analysis.detect.runner.frame_descriptors", lambda *a, **kw: [])
    return runner


def frame(court: bool, index: int = 0) -> np.ndarray:
    img = np.zeros((4, 4, 3), np.uint8)
    img[0, 0, 0], img[0, 0, 1] = int(court), index
    return img


class MovingPlayer:
    """A persons 'model': one player moving 10 px a frame (the frame's index is in its second pixel)."""

    def __init__(self) -> None:
        self.calls: list[list[int]] = []

    def __call__(self, images):
        idx = [int(im[0, 0, 1]) for im in images]
        self.calls.append(idx)
        return [[Box(10.0 * i, 0.0, 10.0 * i + 200.0, 400.0, 0.9)] for i in idx]


def with_persons(monkeypatch, every: int) -> tuple[DetectionRunner, MovingPlayer]:
    runner, player = stub_runner(monkeypatch), MovingPlayer()
    runner.court, runner.persons, runner.every = None, player, every
    runner.fill_iou = float(runner.cfg.persons.fill_iou)
    return runner, player


def test_persons_every_3_frames_interpolates_between_and_flushes_the_end(monkeypatch):
    runner, player = with_persons(monkeypatch, 3)
    fds = list(runner.run((i, i / FPS, frame(False, i)) for i in range(11)))
    assert [fd.frame for fd in fds] == list(range(11))  # a row set per frame, in order
    assert player.calls == [[0, 3, 6], [9], [10]]  # batch 1, batch 2, then the end (flush)
    assert [fd.persons[0].x1 for fd in fds] == [10.0 * i for i in range(11)]  # exact for a steady move
    assert runner.timings.frames == 11


def test_persons_every_1_runs_on_every_frame_of_the_batch(monkeypatch):
    runner, player = with_persons(monkeypatch, 1)
    fds = list(runner.run((i, i / FPS, frame(False, i)) for i in range(10)))
    assert player.calls == [list(range(8)), [8, 9]] and [fd.frame for fd in fds] == list(range(10))


def test_each_lane_counts_its_own_frames_for_every(monkeypatch):
    runner, player = with_persons(monkeypatch, 2)
    a, b = runner.new_lane(), runner.new_lane()
    items = [(lane, i, i / FPS, frame(False, i + (100 if lane is b else 0))) for i in range(5) for lane in (a, b)]
    out = runner.detect(items[:8]) + runner.detect(items[8:])
    out += runner.flush(a) + runner.flush(b)
    assert player.calls == [[0, 100, 2, 102], [4, 104]]  # each lane's frames 0, 2, 4; nothing left to flush
    for lane, base in ((a, 0), (b, 100)):
        assert [fd.frame for ln, fd in out if ln is lane] == list(range(5))
        assert [fd.persons[0].x1 for ln, fd in out if ln is lane] == [10.0 * (base + i) for i in range(5)]
    assert runner.flush(a) == []


def sampled(out, lane) -> list[int]:
    return [fd.frame for ln, fd in out if ln is lane and fd.court_kps is not None]


def test_one_video_searches_then_samples_every_2_s(monkeypatch):
    runner = stub_runner(monkeypatch)
    fds = list(runner.run((i, i / FPS, frame(True)) for i in range(150)))
    assert [fd.frame for fd in fds] == list(range(150))
    # found at frame 0 (reported after its batch of 8), the next search time 0.25 s gives frame 8, then 2 s steps
    assert [fd.frame for fd in fds if fd.court_kps is not None] == [0, 8, 68, 128]


def test_lanes_in_one_batch_keep_their_own_schedule_and_start(monkeypatch):
    runner = stub_runner(monkeypatch)
    a, b = runner.new_lane(), runner.new_lane()
    items = []
    for i in range(150):  # a: a court from its first frame; b: no court, and its video starts at 10 s
        items += [(a, i, i / FPS, frame(True)), (b, i, 10.0 + i / FPS, frame(False))]
    out = [pair for k in range(0, len(items), 8) for pair in runner.detect(items[k : k + 8])]
    assert [fd.frame for ln, fd in out if ln is a] == list(range(150))
    assert [fd.frame for ln, fd in out if ln is b] == list(range(150))
    assert sampled(out, a) == [0, 8, 68, 128]  # as alone: b's frames in the batches change nothing
    assert a.schedule.found and not b.schedule.found and (a.t0, b.t0) == (0.0, 10.0)
    assert sampled(out, b) == [math.ceil(k * 0.25 * FPS) for k in range(20)]  # still searching, on its own clock
