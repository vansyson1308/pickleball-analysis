"""`detect.engine: tensorrt` (detect/engine.py, detect/precision.py): the engine's input shape is the predictor's
letterbox; an engine is built once and rebuilt when what it was built from changes, by one builder at a time, and a
failed build is remembered; FP16 runs only while it agrees with FP32. No TensorRT needed."""

from __future__ import annotations

import json
import logging
import threading
import time

import numpy as np
import pytest
from filelock import FileLock, Timeout

from pickleball_analysis.config import load_config
from pickleball_analysis.detect import engine as E
from pickleball_analysis.detect import precision as P
from pickleball_analysis.detect.persons import persons_batch
from pickleball_analysis.detect.precision import Predictor

WAIT = {"wait_s": 30.0, "retry_s": 3600.0}
SHAPE = (736, 1280)


class Model:
    """A stand-in model: `boxes` boxes of confidence `conf` per frame; records each call's number of frames."""

    def __init__(self, boxes: int = 3, conf: float = 0.9) -> None:
        self.calls: list[int] = []
        self.set(boxes, conf)

    def set(self, boxes: int = 3, conf: float = 0.9) -> None:
        self.rows = np.array([[0, 0, 5, 5, conf, 0]] * boxes, float).reshape(-1, 6)

    def predict(self, images, **kw):
        self.calls.append(len(images))
        return [type("R", (), {"boxes": type("B", (), {"data": self.rows})()})() for _ in images]


def broken(images, **kw):
    raise RuntimeError("CUDA out of memory")


def predictor(monkeypatch, engine_model=None, fail=None, device="cuda:0", weights="w.pt", **detect) -> Predictor:
    def engine_for(*a, **k):
        if fail:
            raise fail
        return E.Path("w.736x1280.b8.fp16.trt10.engine")

    monkeypatch.setattr(E, "engine_for", engine_for)
    monkeypatch.setattr(E, "load_engine", lambda path: engine_model)
    monkeypatch.setattr(P, "gpu_name", lambda device: "NVIDIA GeForce GTX 1650")  # PyTorch FP16 blocklisted, as on W
    cfg = load_config(overrides={"detect": {"engine": "tensorrt", "half": "auto", "fp16_audit_frames": 0, **detect}})
    return Predictor(Model(), "objects", device, 1280, cfg, weights=weights, batch=8)


def frames(n: int = 4) -> list[np.ndarray]:
    return [np.zeros((1080, 1920, 3), np.uint8)] * n


def test_an_agreeing_engine_runs_the_model_in_calls_of_its_batch(monkeypatch):
    trt = Model()
    p = predictor(monkeypatch, engine_model=trt)
    assert len(p(frames(4))) == 4 and len(p(frames(11))) == 11
    assert (p.engine, p.half) == ("tensorrt", True) and "tensorrt fp16" in p.note
    assert p.model.calls == [4] and trt.calls == [8, 8, 8]  # the first batch FP32's, its check frames padded; 8 + 3


def test_one_failed_check_is_chance_two_in_a_row_are_not(monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    trt = Model(boxes=0)
    p = predictor(monkeypatch, engine_model=trt)
    p(frames())
    assert (p.engine, p.trt) == ("pytorch", trt) and "FP16 check failed" in caplog.text  # checked again
    trt.set(boxes=3)
    p(frames())
    assert p.engine == "tensorrt" and p._strikes == 0  # the second check agreed


@pytest.mark.parametrize(
    ("kw", "why"),
    [({"engine_model": Model(boxes=0)}, "0 boxes"), ({"engine_model": Model(conf=0.5)}, "top confidence"),
     ({"fail": ImportError("No module named 'tensorrt'")}, "TensorRT unavailable"),
     ({"engine_model": type("Broken", (), {"predict": staticmethod(broken)})()}, "CUDA out of memory")],
)  # fmt: skip
def test_no_engine_or_a_disagreeing_one_leaves_pytorch(monkeypatch, caplog, kw, why):
    p = predictor(monkeypatch, **kw)
    p(frames())
    p(frames())  # two checks failed in a row
    assert (p.engine, p.half, p.trt) == ("pytorch", False, None) and p.model.calls[-1] == 4
    assert why in caplog.text and why in p.note  # the reason is logged and recorded


def test_no_engine_without_cuda_or_weights_or_with_half_false(monkeypatch):
    for kw in ({"device": "cpu"}, {"weights": None}, {"half": False}):
        p = predictor(monkeypatch, engine_model=Model(), fail=RuntimeError("must not be called"), **kw)
        p(frames())
        assert p.engine == "pytorch" and p.model.calls == [4] and "TensorRT" not in p.note


def test_an_empty_opening_postpones_the_check(monkeypatch):
    """A title card or an empty court first: nothing to compare, FP32 runs and the check waits for a later batch."""
    trt = Model()
    p = predictor(monkeypatch, engine_model=trt)
    p.model.set(boxes=0)
    p(frames())
    p(frames())
    assert p.engine == "pytorch" and trt.calls == [] and p.model.calls == [4, 4]
    p.model.set(boxes=3)
    p(frames())
    assert p.engine == "tensorrt" and trt.calls == [8] and p.model.calls == [4, 4, 4]


def test_fp16_is_audited_and_left_when_it_stops_agreeing(monkeypatch, caplog):
    trt = Model()
    p = predictor(monkeypatch, engine_model=trt, fp16_audit_frames=8)
    p(frames())  # checked: FP32's batch
    p(frames())
    p(frames())  # 8 engine frames: the audit agrees
    assert p.engine == "tensorrt" and p.model.calls == [4, 2] and p.summary().endswith("; audits 1, failed 0")
    trt.set(boxes=0)  # the engine goes wrong mid-run
    p(frames())  # not audited yet
    first = p(frames())  # audited: one failure, this batch FP32's, the next audited
    out = p(frames())  # the second in a row: left
    assert all(len(r.boxes.data) == 3 for r in first + out)
    assert (p.engine, p.half, p.trt) == ("pytorch", False, None) and "FP16 left after 24 frames" in p.note
    assert p.model.calls == [4, 2, 2, 4, 2, 4] and "0 boxes" in caplog.text
    assert p.summary().endswith("; audits 3, failed 2")  # the run's record (run_info precision)


def test_an_engine_error_mid_run_is_fp32_for_the_rest(monkeypatch):
    trt = Model()
    p = predictor(monkeypatch, engine_model=trt)
    p(frames())
    trt.predict = broken
    out = p(frames())
    assert len(out) == 4 and (p.engine, p.trt) == ("pytorch", None) and "CUDA out of memory" in p.note
    assert p.model.calls[-1] == 4


def test_the_persons_engine_batch():
    assert [persons_batch(8, k) for k in (1, 2, 3, 4)] == [8, 4, 3, 2] and persons_batch(1, 3) == 1


@pytest.mark.parametrize(
    ("hw", "imgsz"),
    [((1080, 1920), 1280), ((1080, 1920), 960), ((720, 1280), 1280), ((1920, 1080), 1280), ((1080, 1440), 960),
     ((360, 640), 640), ((1088, 1920), 768)],
)  # fmt: skip
def test_the_shape_is_ultralytics_rect_letterbox(hw, imgsz):
    from ultralytics.data.augment import LetterBox

    padded = LetterBox((imgsz, imgsz), auto=True, stride=32)(image=np.zeros((*hw, 3), np.uint8))
    assert E.input_shape(imgsz, hw) == padded.shape[:2]


def test_the_1080p_shapes():
    assert E.input_shape(1280, (1080, 1920)) == SHAPE and E.input_shape(960, (1080, 1920)) == (544, 960)


@pytest.fixture
def weights(tmp_path):
    w = tmp_path / "m.pt"
    w.write_bytes(b"weights v1")
    return w


def fake_build(calls, fail=None, sleep=0.0):
    def build(weights, engine, want, device):
        calls.append(engine.name)
        time.sleep(sleep)
        if fail is not None:
            raise fail
        engine.write_bytes(b"engine " + want["weights_sha256"].encode())
        rec = {**want, "engine_sha256": E.sha256_of(engine)}
        E.record_of(engine).write_text(json.dumps(rec), encoding="utf-8")

    return build


@pytest.fixture
def trt10(monkeypatch):
    monkeypatch.setattr(E, "tensorrt_version", lambda: "10.9.0")


def test_built_once_then_reused_and_rebuilt_when_its_source_changes(weights, monkeypatch, trt10):
    calls = []
    monkeypatch.setattr(E, "build", fake_build(calls))
    path = E.engine_for(weights, SHAPE, 8, "cuda:0", "GPU A", **WAIT)
    assert path.name == "m.736x1280.b8.fp16.trt10.9.0.engine" and path.parent == weights.parent
    assert E.engine_for(weights, SHAPE, 8, "cuda:0", "GPU A", **WAIT) == path and len(calls) == 1
    weights.write_bytes(b"weights v2")  # new weights
    E.engine_for(weights, SHAPE, 8, "cuda:0", "GPU A", **WAIT)
    E.engine_for(weights, SHAPE, 8, "cuda:0", "GPU B", **WAIT)  # the disk moved to another GPU
    assert len(calls) == 3
    E.engine_for(weights, (544, 960), 4, "cuda:0", "GPU B", **WAIT)  # another shape: its own engine
    assert len(calls) == 4 and len(list(weights.parent.glob("*.engine"))) == 2
    monkeypatch.setattr(E, "tensorrt_version", lambda: "10.13.3")  # TensorRT upgraded: a new file
    E.engine_for(weights, (544, 960), 4, "cuda:0", "GPU B", **WAIT)
    assert len(calls) == 5 and not list(weights.parent.glob("*.failed.json"))


def test_a_damaged_engine_is_not_trusted(weights, monkeypatch, trt10):
    calls = []
    monkeypatch.setattr(E, "build", fake_build(calls))
    path = E.engine_for(weights, SHAPE, 8, "cuda:0", None, **WAIT)
    path.write_bytes(b"something else")
    want = E.wanted(weights, SHAPE, 8, "10.9.0", None)
    assert not E.current(path, want)
    E.engine_for(weights, SHAPE, 8, "cuda:0", None, **WAIT)
    assert len(calls) == 2 and E.current(path, want)
    E.record_of(path).write_text("{not json", encoding="utf-8")
    assert not E.current(path, want)


def test_one_builder_while_the_others_wait(weights, monkeypatch, trt10):
    """Threads stand in for 50 jobs starting at once: one builds, the others wait on its lock and find it built."""
    calls, paths = [], []
    monkeypatch.setattr(E, "build", fake_build(calls, sleep=0.5))

    def job():
        paths.append(E.engine_for(weights, SHAPE, 8, "cuda:0", "GPU", **WAIT))

    threads = [threading.Thread(target=job) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(calls) == 1 and len(paths) == 4 and len(set(paths)) == 1


def test_a_dead_builders_lock_file_does_not_block_and_a_live_one_is_waited_for(weights, monkeypatch, trt10):
    calls = []
    monkeypatch.setattr(E, "build", fake_build(calls))
    engine = E.engine_path(weights, SHAPE, 8, "10.9.0")
    lock = engine.with_name(engine.name + ".lock")
    lock.write_text("4242")  # left by a process that died: the OS holds no lock on it
    E.engine_for(weights, SHAPE, 8, "cuda:0", "GPU A", **WAIT)
    assert len(calls) == 1
    held, done = threading.Event(), threading.Event()

    def holder():
        with FileLock(str(lock)):
            held.set()
            done.wait(5)

    t = threading.Thread(target=holder)
    t.start()
    held.wait(5)
    try:
        with pytest.raises(Timeout):  # another GPU's build is due; the lock is held: give up after wait_s
            E.engine_for(weights, SHAPE, 8, "cuda:0", "GPU B", wait_s=0.2, retry_s=3600.0)
    finally:
        done.set()
        t.join()
    assert len(calls) == 1


def test_a_failed_build_is_remembered_then_tried_again(weights, monkeypatch, trt10):
    calls = []
    monkeypatch.setattr(E, "build", fake_build(calls, fail=RuntimeError("out of memory")))
    args = (weights, SHAPE, 8, "cuda:0", "GPU A")
    with pytest.raises(RuntimeError, match="out of memory"):
        E.engine_for(*args, **WAIT)
    with pytest.raises(RuntimeError, match="the last build of .* failed"):  # at once, no second build
        E.engine_for(*args, **WAIT)
    assert len(calls) == 1
    with pytest.raises(RuntimeError, match="out of memory"):  # another GPU: another try
        E.engine_for(weights, SHAPE, 8, "cuda:0", "GPU B", **WAIT)
    assert len(calls) == 2
    monkeypatch.setattr(E, "build", fake_build(calls))
    E.engine_for(*args, wait_s=30.0, retry_s=0.0)  # the retry time has passed
    assert len(calls) == 3 and not list(weights.parent.glob("*.failed.json"))


class Yolo:
    """A stand-in for Ultralytics' export: writes an engine beside the weights it was given."""

    seen: list = []

    def __init__(self, path) -> None:
        self.path = E.Path(path)

    def export(self, **kw):
        Yolo.seen.append((self.path.parent.name, kw["format"], kw["imgsz"], kw["batch"]))
        if kw["batch"] == 99:
            raise RuntimeError("export failed")
        out = self.path.with_suffix(".engine")
        out.write_bytes(b"engine bytes")
        return str(out)


def test_a_build_exports_a_copy_in_its_own_scratch_folder_and_removes_it(weights, monkeypatch):
    monkeypatch.setattr(E, "load_yolo", Yolo)
    Yolo.seen = []
    engine = E.engine_path(weights, SHAPE, 8, "10.9.0")
    scratch = weights.with_name(f".trt-build-{engine.name}")
    scratch.mkdir()
    (scratch / "junk").write_bytes(b"left by a killed build")
    want = E.wanted(weights, SHAPE, 8, "10.9.0", "GPU")
    E.build(weights, engine, want, "cuda:0")
    assert Yolo.seen == [(scratch.name, "engine", [736, 1280], 8)] and not scratch.exists()
    assert E.current(engine, want) and weights.read_bytes() == b"weights v1"
    with pytest.raises(RuntimeError, match="export failed"):
        E.build(weights, E.engine_path(weights, SHAPE, 99, "10.9.0"), {**want, "shape": [99, 3, *SHAPE]}, "cuda:0")
    assert not list(weights.parent.glob(".trt-build-*"))
