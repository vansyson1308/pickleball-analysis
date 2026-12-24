"""Regression tests for QC findings F-M0-1 (FP16 self-check), F-M0-2 (qc on empty runs), F-M0-3 (no upscale)."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np
import pytest
from synth_helpers import IMAGE_SIZE, make_stream

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.checks import check_detections_present, run_checks
from pickleball_analysis.detect import precision as prec
from pickleball_analysis.detect.models import effective_imgsz
from pickleball_analysis.io.detections import DETECTIONS_FILE, save_detections
from pickleball_analysis.io.reader import prefetch
from pickleball_analysis.io.writers import write_match
from pickleball_analysis.types import FrameDetections

FPS = 30.0


# ---------------------------------------------------------------- F-M0-1: FP16 only after a self-check
class _Boxes:
    def __init__(self, data: np.ndarray) -> None:
        self.data = data


class _Result:
    def __init__(self, n: int, conf: float) -> None:
        rows = [[10.0 * i, 10.0, 10.0 * i + 5, 30.0, conf, 0.0] for i in range(n)]
        self.boxes = _Boxes(np.asarray(rows, dtype=float).reshape(-1, 6))


class FakeModel:
    """FP32 finds 5 boxes per frame; FP16 behaviour is configurable (GTX 16xx returns none)."""

    def __init__(self, fp16_boxes: int = 0, fp16_conf: float = 0.9, fp16_raises: bool = False) -> None:
        self.fp16_boxes = fp16_boxes
        self.fp16_conf = fp16_conf
        self.fp16_raises = fp16_raises
        self.calls: list[bool] = []

    def predict(self, images, **kwargs):
        half = bool(kwargs.get("half")) or kwargs.get("quantize") == 16
        self.calls.append(half)
        if half and self.fp16_raises:
            raise RuntimeError("cuDNN FP16 kernel missing")
        if half:
            return [_Result(self.fp16_boxes, self.fp16_conf) for _ in images]
        return [_Result(5, 0.9) for _ in images]


def _predictor(model: FakeModel, monkeypatch: pytest.MonkeyPatch, gpu: str | None, device: str = "cuda:0", **detect):
    """A PyTorch predictor with `detect.half: auto` (the user's keys, over any profile's) unless the test sets it."""
    monkeypatch.setattr(prec, "gpu_name", lambda _device: gpu)
    cfg = load_config(overrides={"detect": {"half": "auto", "engine": "pytorch", **detect}})
    return prec.Predictor(model, "persons", device, 640, cfg)


FRAMES = [np.zeros((360, 640, 3), np.uint8)] * 4


def test_gtx16_defaults_to_fp32_without_trying_fp16(monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel(fp16_boxes=0)
    p = _predictor(model, monkeypatch, "NVIDIA GeForce GTX 1650 with Max-Q Design")
    results = p(FRAMES)
    assert p.half is False and all(len(r.boxes.data) == 5 for r in results)
    assert model.calls == [False]  # FP16 never attempted
    assert "fp32" in p.note and "GTX 1650" in p.note


def test_broken_fp16_detected_by_self_check(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    model = FakeModel(fp16_boxes=0)
    p = _predictor(model, monkeypatch, "NVIDIA GeForce GTX 1650", half="true")  # forced: still self-checked
    with caplog.at_level(logging.WARNING):
        first = p(FRAMES)  # one failed check may be chance (`fp16_strikes: 2`): the batch in FP32, checked again
        assert p.half is None and all(len(r.boxes.data) == 5 for r in first)
        results = p(FRAMES)
    assert p.half is False and all(len(r.boxes.data) == 5 for r in results)
    assert "0 boxes" in p.note and "persons" in caplog.text
    assert model.calls == [False, True, False, True]  # each batch in FP32, its check frames in FP16


def test_good_fp16_enabled_after_self_check(monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel(fp16_boxes=5, fp16_conf=0.89)
    p = _predictor(model, monkeypatch, "NVIDIA GeForce RTX 3060")
    p(FRAMES)
    assert p.half is True and model.calls == [False, True]  # the checked batch is FP32's, FP16 from the next
    p(FRAMES)
    assert model.calls[-1] is True and len(model.calls) == 3  # decided once


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"fp16_boxes": 3}, "box count"),
        ({"fp16_conf": 0.5, "fp16_boxes": 5}, "top confidence"),
        ({"fp16_raises": True}, "failed"),
    ],
)
def test_fp16_disagreement_falls_back(monkeypatch: pytest.MonkeyPatch, kwargs: dict, reason: str) -> None:
    p = _predictor(FakeModel(**kwargs), monkeypatch, "NVIDIA GeForce RTX 3060")
    p(FRAMES)
    p(FRAMES)  # two failed checks in a row
    assert p.half is False and reason in p.note


def test_cpu_and_config_false_never_use_fp16(monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel(fp16_boxes=5)
    p = _predictor(model, monkeypatch, None, device="cpu")
    p(FRAMES)
    assert p.half is False and model.calls == [False]
    p = _predictor(FakeModel(fp16_boxes=5), monkeypatch, "NVIDIA GeForce RTX 3060", half="false")
    p(FRAMES)
    assert p.half is False


def test_unverifiable_fp16_stays_fp32() -> None:
    check = prec.compare_fp16([(0, 0.0), (0, 0.0)], [(0, 0.0), (0, 0.0)])
    assert not check.use_fp16 and "cannot be verified" in check.detail
    assert prec.compare_fp16([(5, 0.9)], [(5, 0.88)]).use_fp16


def test_blocklist_matching() -> None:
    assert prec.fp16_blocklisted("NVIDIA GeForce GTX 1660 Ti", ["GTX 16"])
    assert not prec.fp16_blocklisted("NVIDIA GeForce RTX 2060", ["GTX 16"])
    assert not prec.fp16_blocklisted(None, ["GTX 16"])
    fast = load_config(overrides={"detect": {"profile": "fast"}})
    assert fast.detect.half == "auto" and "GTX 16" in load_config().detect.fp16_blocklist


# ---------------------------------------------------------------- F-M0-3: never upscale, batch 8
@pytest.mark.parametrize(
    ("imgsz", "size", "want"),
    [
        (1280, (640, 360), 640),
        (960, (640, 360), 640),
        (1280, (1920, 1080), 1280),
        (640, (1920, 1080), 640),
        (1280, (1000, 500), 1024),
    ],
)
def test_imgsz_never_exceeds_source(imgsz: int, size: tuple[int, int], want: int) -> None:
    assert effective_imgsz(imgsz, size) == want


def test_detectors_use_capped_imgsz(monkeypatch: pytest.MonkeyPatch) -> None:
    from pickleball_analysis.detect import court, objects

    monkeypatch.setattr(objects, "load_yolo", lambda _p: FakeModel())
    monkeypatch.setattr(court, "load_yolo", lambda _p: FakeModel())
    cfg = load_config()
    assert objects.ObjectDetector(cfg, "cpu", (640, 360)).imgsz == 640
    assert court.CourtDetector(cfg, "cpu", (640, 360)).imgsz == 640
    assert objects.ObjectDetector(cfg, "cpu", (1920, 1080)).imgsz == 1280
    assert cfg.detect.batch == 8


def test_prefetch_preserves_order_and_errors() -> None:
    assert list(prefetch(range(100), maxsize=4)) == list(range(100))
    assert list(prefetch(iter([1, 2]), maxsize=0)) == [1, 2]

    def boom():
        yield 1
        raise ValueError("decode failed")

    with pytest.raises(ValueError, match="decode failed"):
        list(prefetch(boom(), maxsize=2))
    gen = prefetch(range(10_000), maxsize=2)
    assert next(gen) == 0
    gen.close()  # early stop must not hang


# ---------------------------------------------------------------- F-M0-2: qc fails on empty runs
def _players(n: int) -> dict[str, list[tuple[float, float]]]:
    return {"p1": [(1.5, 2.0)] * n, "p2": [(4.5, 2.0)] * n, "p3": [(1.5, 11.0)] * n, "p4": [(4.5, 11.0)] * n}


def _write_run(tmp_path: Path, stream: list[FrameDetections]) -> dict:
    match = analyze_detections(stream, FPS, IMAGE_SIZE)
    write_match(match, tmp_path)
    save_detections(stream, tmp_path / DETECTIONS_FILE)
    return run_checks(tmp_path)


def _checks(report: dict) -> dict[str, dict]:
    return {c["name"]: c for c in report["checks"]}


def test_qc_fails_when_detectors_found_nothing(tmp_path: Path) -> None:
    # exactly the W symptom: court found, 0 persons / balls / paddles in every frame
    stream, _ = make_stream(_players(60), 60, FPS)
    for fd in stream:
        fd.persons, fd.balls, fd.paddles = [], [], []
    report = _write_run(tmp_path, stream)
    checks = _checks(report)
    assert not report["passed"]
    assert not checks["detections_present"]["passed"]
    assert not checks["players_present"]["passed"]
    assert not checks["player_speed"]["passed"] and not checks["players_per_side"]["passed"]
    assert not json.loads((tmp_path / "qc.json").read_text())["passed"]


def test_qc_fails_when_persons_in_too_few_frames(tmp_path: Path) -> None:
    stream, _ = make_stream(_players(60), 60, FPS)
    for fd in stream[20:]:
        fd.persons = []  # persons in 33 % of frames
    checks = _checks(_write_run(tmp_path, stream))
    assert not checks["detections_present"]["passed"]
    assert "persons in 33.3% of frames" in checks["detections_present"]["detail"]


def test_qc_fails_without_detection_record(tmp_path: Path) -> None:
    stream, _ = make_stream(_players(30), 30, FPS)
    write_match(analyze_detections(stream, FPS, IMAGE_SIZE), tmp_path)
    assert not _checks(run_checks(tmp_path))["detections_present"]["passed"]


def test_qc_uses_run_json_stats_as_fallback() -> None:
    ok = {"frames": 100, "persons": 400, "balls": 60, "person_frame_frac": 1.0, "ball_frame_frac": 0.6}
    assert check_detections_present(ok, 0.5, 0.05).passed
    no_ball = dict(ok, balls=0, ball_frame_frac=0.0)
    assert not check_detections_present(no_ball, 0.5, 0.05).passed
    assert not check_detections_present({"frames": 0}, 0.5, 0.05).passed


def test_qc_passes_on_healthy_run(tmp_path: Path) -> None:
    stream, _ = make_stream(_players(60), 60, FPS)
    report = _write_run(tmp_path, stream)
    assert report["passed"], report


# ---------------------------------------------------------------- court search until the court is found
def test_court_schedule_searches_until_found() -> None:
    from pickleball_analysis.detect.court import CourtSchedule, court_usable

    sched = CourtSchedule(load_config())
    times = [f / 30.0 for f in range(0, 300)]
    due = []
    for t in times:
        if sched.due(t):
            due.append(round(t, 3))
            sched.report(t >= 1.0)  # court comes into view after 1 s
    early = [t for t in due if t < 1.3]
    assert len(early) >= 5  # searching every 0.25 s
    later = [t for t in due if t > 1.5]
    assert all(b - a >= 1.9 for a, b in zip(later[:-1], later[1:], strict=True))  # normal 2 s cadence after lock
    kps = np.zeros((14, 3))
    assert not court_usable(kps, 0.5, 6) and not court_usable(None, 0.5, 6)
    kps[:8, 2] = 0.9
    assert court_usable(kps, 0.5, 6)
