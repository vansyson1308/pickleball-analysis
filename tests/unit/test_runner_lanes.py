"""The runner's lanes (D46): several videos share one model call, each keeps its own court schedule and start."""

from __future__ import annotations

import math

import numpy as np

from pickleball_analysis.config import load_config
from pickleball_analysis.detect.objects import ObjectDetections
from pickleball_analysis.detect.runner import DetectionRunner, DetectorTimings
from pickleball_analysis.track.appearance import AppearanceParams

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


def frame(court: bool) -> np.ndarray:
    img = np.zeros((4, 4, 3), np.uint8)
    img[0, 0, 0] = int(court)
    return img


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
