"""Faint candidates are retained without changing confident activity or unrelated bytes."""

from __future__ import annotations

import gzip
import json

import numpy as np
import pytest

from pickleball_analysis import load_config
from pickleball_analysis.checks import detection_stats
from pickleball_analysis.detect.objects import ObjectDetector
from pickleball_analysis.events.identity_activity import identity_activity
from pickleball_analysis.io.ball_refresh import merge_ball_stream
from pickleball_analysis.io.detections import load_detections, save_detections
from pickleball_analysis.types import Box, FrameDetections


def test_faint_confidence_does_not_round_up_into_qc_or_identity(tmp_path):
    cfg = load_config()
    frames = [
        FrameDetections(
            frame=i, t=i / 30, court_kps=None, persons=[], balls=[Box(i, 0, i + 3, 3, 0.249999)], paddles=[]
        )
        for i in range(30)
    ]
    path = save_detections(frames, tmp_path / "detections.jsonl.gz")
    restored = list(load_detections(path))
    assert restored[0].balls[0].conf == 0.249999
    assert detection_stats(tmp_path, cfg)["ball_frame_frac"] == 0
    assert identity_activity(restored, (640, 360), cfg).empty


def test_merge_keeps_every_other_byte_and_measures_strong_agreement(tmp_path):
    path = tmp_path / "detections.jsonl.gz"
    record = '{ "frame": 4, "t": 0.4, "balls": [[1,2,4,5,0.7]], "persons": [], "pose": {"x": [1.123456789]} }\n'
    with gzip.open(path, "wt", encoding="utf-8", newline="") as handle:
        handle.write(record)
    stats = merge_ball_stream(path, [(4, [Box(1, 2, 4, 5, 0.7), Box(10, 20, 13, 23, 0.04)])], 0.25)
    assert stats["nonball_raw_before"] == stats["nonball_raw_after"]
    assert stats["nonball_before"] == stats["nonball_after"]
    assert stats["old_confident"] == stats["new_confident"] == stats["matched_confident"] == 1
    assert stats["max_shift_px"] == 0
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        updated = handle.read()
    assert updated.endswith(record[record.index(', "persons"') :])
    assert len(json.loads(updated)["balls"]) == 2


@pytest.mark.parametrize("predictions", [[], [(5, [])], [(4, []), (5, [])]])
def test_incomplete_or_misaligned_refresh_leaves_original_untouched(tmp_path, predictions):
    path = tmp_path / "detections.jsonl.gz"
    save_detections([FrameDetections(frame=4, t=0.4, court_kps=None, persons=[], balls=[], paddles=[])], path)
    original = path.read_bytes()
    with pytest.raises(ValueError):
        merge_ball_stream(path, predictions, 0.25)
    assert path.read_bytes() == original
    assert sorted(p.name for p in tmp_path.iterdir()) == [path.name]


def test_object_detector_requests_faint_balls_but_keeps_other_class_floors():
    from types import SimpleNamespace

    detector = ObjectDetector.__new__(ObjectDetector)
    detector.cfg = load_config()
    detector.roles = {"ball": 2, "paddle": 0, "person": 1}
    seen = []

    def predict(images, **kwargs):
        seen.append(kwargs["conf"])
        data = np.array([[1, 2, 4, 5, conf, cls] for cls in range(3) for conf in (0.02, 0.04, 0.4)])
        return [SimpleNamespace(boxes=SimpleNamespace(data=data))]

    detector.predict = predict
    result = detector([np.zeros((8, 8, 3), np.uint8)], with_persons=True)[0]
    assert seen == [0.03]
    assert [b.conf for b in result.balls] == [0.4, 0.04]
    assert [b.conf for b in result.persons] == [0.4]
    assert [b.conf for b in result.paddles] == [0.4]


def test_live_detection_stats_count_confident_boxes_only(monkeypatch):
    from pickleball_analysis.detect.court import CourtSchedule
    from pickleball_analysis.detect.objects import ObjectDetections
    from pickleball_analysis.detect.runner import DetectionRunner, DetectorTimings
    from pickleball_analysis.track.appearance import AppearanceParams

    runner = DetectionRunner.__new__(DetectionRunner)
    runner.cfg = load_config()
    runner.court = runner.persons = None
    runner.schedule = CourtSchedule(runner.cfg)
    runner.appearance = AppearanceParams.from_config(runner.cfg.appearance)
    runner.timings = DetectorTimings()
    faint, strong = Box(1, 2, 4, 5, 0.04), Box(2, 3, 5, 6, 0.7)
    runner.objects = lambda images, **kw: [ObjectDetections(balls=[faint]), ObjectDetections(balls=[faint, strong])]
    monkeypatch.setattr("pickleball_analysis.detect.runner.frame_descriptors", lambda *a, **kw: [])
    frames = runner._run_batch([(i, i / 30, np.zeros((8, 8, 3), np.uint8)) for i in range(2)], 0.0)
    assert [len(fd.balls) for fd in frames] == [1, 2]
    assert runner.timings.detection_stats()["ball_frame_frac"] == 0.5
    assert runner.timings.detection_stats()["balls"] == 1
