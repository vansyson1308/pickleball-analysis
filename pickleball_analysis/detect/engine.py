"""TensorRT engines for the detectors (`engine: tensorrt`, SPEC v2.28-v2.29, D45, Answer 109).

One engine per model, precision (FP16; FP32 for a caller that asks, `half=False`), input shape and batch, built on this
machine from weights that passed `verify_checkpoint` (a copy, in the build's scratch folder) and kept in a per-user
cache outside the repository and `models/` (`%LOCALAPPDATA%\\pba\\engines`, `~/.cache/pba/engines`) with a record of
what it was built from: the weights' SHA-256, TensorRT's and Ultralytics' versions, the GPU and its UUID, the shape,
the precision, the engine's SHA-256. An engine whose record differs (other weights, TensorRT, Ultralytics, GPU, or a
file copied from another machine), or whose bytes do not match the record, is built again: every install of the user
shares the cache. Engines are never shipped, copied or downloaded: a record written by this module is the only thing
trusted before one is loaded."""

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

from ..safety import UnsafeModelError
from .models import load_yolo, precision_kwargs, sha256_of

log = logging.getLogger(__name__)

STRIDE = 32


def cache_dir(windows: bool | None = None) -> Path:
    """The user's engine cache: `%LOCALAPPDATA%\\pba\\engines` on Windows, `$XDG_CACHE_HOME/pba/engines` (default
    `~/.cache/pba/engines`) elsewhere."""
    if (os.name == "nt" if windows is None else windows) and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "pba" / "engines"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache").expanduser() / "pba" / "engines"


def gpu_uuid(device: str) -> str | None:
    """The physical GPU's UUID (an engine built on another machine's GPU of the same model is not this one's); None
    off CUDA, or, logged, when torch gives none (engines are then matched to the GPU by its name only)."""
    if not str(device).startswith("cuda"):
        return None
    try:
        import torch

        index = int(str(device).split(":")[1]) if ":" in str(device) else 0
        uuid, why = str(getattr(torch.cuda.get_device_properties(index), "uuid", "") or ""), "torch gives none"
    except Exception as exc:  # CUDA failing here fails the build or the run later, with its own reason
        uuid, why = "", f"{type(exc).__name__}: {exc}"
    if not uuid:
        log.info("no UUID for %s (%s): engines are matched to the GPU by its name", device, why)
    return uuid or None


def input_shape(imgsz: int, image_hw: tuple[int, int], stride: int = STRIDE) -> tuple[int, int]:
    """(height, width) of the predictor's letterbox for a frame of `image_hw` at `imgsz`: the long side at imgsz, the
    other scaled and padded up to the stride (Ultralytics' rectangular letterbox, which the engine must match)."""
    h, w = image_hw
    r = min(imgsz / h, imgsz / w)
    return math.ceil(round(h * r) / stride) * stride, math.ceil(round(w * r) / stride) * stride


def tensorrt_version() -> str:
    import tensorrt as trt  # ImportError: no TensorRT on this machine

    return str(trt.__version__)


def ultralytics_version() -> str:
    import ultralytics  # its export writes the engine's network: another version, another engine

    return str(ultralytics.__version__)


def engine_path(want: dict[str, Any]) -> Path:
    """The cache's file for an engine of these weights (their name and SHA-256), shape, batch, precision and TensorRT."""
    batch, _, h, w = want["shape"]
    name = f"{Path(want['weights']).stem}.{want['weights_sha256'][:12]}.{h}x{w}.b{batch}.{want['precision']}"
    return cache_dir() / f"{name}.trt{want['tensorrt']}.engine"


def record_of(engine: Path) -> Path:
    return engine.with_name(engine.name + ".json")


def wanted(weights: Path, shape: tuple[int, int], batch: int, trt: str, gpu: str | None, half: bool = True,
           uuid: str | None = None) -> dict[str, Any]:  # fmt: skip
    return {"weights": weights.name, "weights_sha256": sha256_of(weights), "tensorrt": trt,
            "ultralytics": ultralytics_version(), "gpu": gpu, "gpu_uuid": uuid, "shape": [batch, 3, *shape],
            "precision": "fp16" if half else "fp32"}  # fmt: skip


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
    """Export the weights (a copy in this engine's scratch folder in the cache, checked by `load_yolo`) to an engine of
    a fixed shape and the wanted precision; move it and its record into place. Called under the engine's lock, so the
    scratch folder is this build's alone. Nothing is written beside the weights."""
    scratch = engine.with_name(f".trt-build-{engine.name}")
    shutil.rmtree(scratch, ignore_errors=True)  # left by a build that was killed
    scratch.mkdir(parents=True)
    log.warning("building TensorRT engine %s: once per machine and input shape, 10-20 min on a laptop GPU", engine.name)
    start = time.perf_counter()
    try:
        copy = scratch / weights.name
        shutil.copyfile(weights, copy)
        if sha256_of(copy) != want["weights_sha256"]:
            raise UnsafeModelError(f"{weights.name} changed while its engine was being built")
        batch, _, h, w = want["shape"]
        index = int(str(device).split(":")[1]) if ":" in str(device) else 0
        half = want["precision"] == "fp16"
        out = load_yolo(copy).export(format="engine", imgsz=[h, w], batch=batch, dynamic=False, simplify=False,
                                     device=index, verbose=False, **precision_kwargs(half))  # fmt: skip
        os.replace(out, engine)
        rec = {**want, "engine_sha256": sha256_of(engine), "build_s": round(time.perf_counter() - start, 1)}
        tmp = record_of(engine).with_suffix(".tmp")
        tmp.write_text(json.dumps(rec, indent=1), encoding="utf-8")
        os.replace(tmp, record_of(engine))
        log.info("TensorRT engine %s built in %.0f s", engine.name, rec["build_s"])
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def engine_for(
    weights: Path, shape: tuple[int, int], batch: int, device: str, gpu: str | None, *, half: bool = True,
    wait_s: float, retry_s: float,
) -> Path:  # fmt: skip
    """The cached engine for these weights, shape, batch and precision on this machine, built first when missing or
    stale.

    One builder per engine across processes (50 jobs may start at once): an OS file lock, which the OS releases when
    its holder dies, waited for up to `wait_s` (`detect.engine_wait_s`; then `filelock.Timeout`). A failed build is
    recorded beside the engine and not tried again for `retry_s` (`detect.engine_retry_s`) by any process: its error
    is raised at once, and the caller runs PyTorch."""
    trt = tensorrt_version()
    want = wanted(weights, shape, batch, trt, gpu, half, gpu_uuid(device))
    engine = engine_path(want)
    engine.parent.mkdir(parents=True, exist_ok=True)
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
