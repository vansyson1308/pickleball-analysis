"""TensorRT engines for the detectors (`detect.engine: tensorrt`, SPEC v2.28, D45).

One FP16 engine per model, input shape and batch, built once per machine from the weights (a copy, so nothing is
written beside them but the engine) and cached beside them with a record of what it was built from: the weights'
SHA-256, TensorRT's version, the GPU, the shape. An engine whose record differs, or whose bytes do not match the
record, is built again. Engines are not portable: a record is the only thing trusted before one is loaded."""

from __future__ import annotations

import json
import logging
import math
import os
import shutil
import time
from pathlib import Path
from typing import Any

from filelock import FileLock

from .models import load_yolo, precision_kwargs, sha256_of

log = logging.getLogger(__name__)

STRIDE = 32


def input_shape(imgsz: int, image_hw: tuple[int, int], stride: int = STRIDE) -> tuple[int, int]:
    """(height, width) of the predictor's letterbox for a frame of `image_hw` at `imgsz`: the long side at imgsz, the
    other scaled and padded up to the stride (Ultralytics' rectangular letterbox, which the engine must match)."""
    h, w = image_hw
    r = min(imgsz / h, imgsz / w)
    return math.ceil(round(h * r) / stride) * stride, math.ceil(round(w * r) / stride) * stride


def tensorrt_version() -> str:
    import tensorrt as trt  # ImportError: no TensorRT on this machine

    return str(trt.__version__)


def engine_path(weights: Path, shape: tuple[int, int], batch: int, trt: str) -> Path:
    return weights.with_name(f"{weights.stem}.{shape[0]}x{shape[1]}.b{batch}.fp16.trt{trt}.engine")


def record_of(engine: Path) -> Path:
    return engine.with_name(engine.name + ".json")


def wanted(weights: Path, shape: tuple[int, int], batch: int, trt: str, gpu: str | None) -> dict[str, Any]:
    return {"weights": weights.name, "weights_sha256": sha256_of(weights), "tensorrt": trt, "gpu": gpu,
            "shape": [batch, 3, *shape], "precision": "fp16"}  # fmt: skip


def current(engine: Path, want: dict[str, Any]) -> bool:
    """The cached engine was built from these weights, TensorRT and GPU at this shape, and is intact."""
    try:
        rec = json.loads(record_of(engine).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    same = all(rec.get(k) == v for k, v in want.items())
    return same and engine.is_file() and rec.get("engine_sha256") == sha256_of(engine)


def failure_of(engine: Path) -> Path:
    return engine.with_name(engine.name + ".failed.json")


def failed_recently(engine: Path, want: dict[str, Any], retry_s: float) -> str | None:
    """The error of the last build of this engine when it failed, from the same weights, TensorRT, GPU and shape, less
    than `retry_s` ago; None otherwise."""
    try:
        rec = json.loads(failure_of(engine).read_text(encoding="utf-8"))
        age = time.time() - float(rec["time"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    same = all(rec.get(k) == v for k, v in want.items())
    return str(rec.get("error")) if same and 0 <= age < retry_s else None


def build(weights: Path, engine: Path, want: dict[str, Any], device: str) -> None:
    """Export the weights (a copy in this engine's scratch folder beside them) to an FP16 engine of a fixed shape; move
    it and its record into place. Called under the engine's lock, so the scratch folder is this build's alone."""
    scratch = weights.with_name(f".trt-build-{engine.name}")
    shutil.rmtree(scratch, ignore_errors=True)  # left by a build that was killed
    scratch.mkdir()
    log.warning("building TensorRT engine %s: once per machine and input shape, 10-20 min on a laptop GPU", engine.name)
    start = time.perf_counter()
    try:
        copy = scratch / weights.name
        shutil.copyfile(weights, copy)
        batch, _, h, w = want["shape"]
        index = int(str(device).split(":")[1]) if ":" in str(device) else 0
        out = load_yolo(copy).export(format="engine", imgsz=[h, w], batch=batch, dynamic=False, simplify=False,
                                     device=index, verbose=False, **precision_kwargs(True))  # fmt: skip
        os.replace(out, engine)
        rec = {**want, "engine_sha256": sha256_of(engine), "build_s": round(time.perf_counter() - start, 1)}
        tmp = record_of(engine).with_suffix(".tmp")
        tmp.write_text(json.dumps(rec, indent=1), encoding="utf-8")
        os.replace(tmp, record_of(engine))
        log.info("TensorRT engine %s built in %.0f s", engine.name, rec["build_s"])
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def engine_for(
    weights: Path, shape: tuple[int, int], batch: int, device: str, gpu: str | None, *, wait_s: float, retry_s: float
) -> Path:
    """The cached engine for these weights, shape and batch on this machine, built first when missing or stale.

    One builder per engine across processes (50 jobs may start at once): an OS file lock, which the OS releases when
    its holder dies, waited for up to `wait_s` (`detect.engine_wait_s`; then `filelock.Timeout`). A failed build is
    recorded beside the engine and not tried again for `retry_s` (`detect.engine_retry_s`) by any process: its error
    is raised at once, and the caller runs PyTorch."""
    trt = tensorrt_version()
    engine = engine_path(weights, shape, batch, trt)
    want = wanted(weights, shape, batch, trt, gpu)
    if current(engine, want):
        return engine
    with FileLock(str(engine.with_name(engine.name + ".lock")), timeout=wait_s):
        if current(engine, want):  # built by another process while this one waited
            return engine
        if (error := failed_recently(engine, want, retry_s)) is not None:
            raise RuntimeError(f"the last build of {engine.name} failed ({error}); delete {failure_of(engine).name} to "
                               f"try again before {retry_s / 3600:.0f} h have passed")  # fmt: skip
        try:
            build(weights, engine, want, device)
        except Exception as exc:
            rec = {**want, "time": time.time(), "error": f"{type(exc).__name__}: {exc}"[:500]}
            failure_of(engine).write_text(json.dumps(rec, indent=1), encoding="utf-8")
            raise
        failure_of(engine).unlink(missing_ok=True)
    return engine


def load_engine(engine: Path) -> Any:
    """An engine this module built (its record vouches for its bytes) as an Ultralytics model."""
    from ultralytics import YOLO

    return YOLO(str(engine), task="detect")
