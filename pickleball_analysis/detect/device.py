"""Device selection (fixes upstream defect #8: default device "0" crashed on CPU-only machines)."""

from __future__ import annotations

import logging

log = logging.getLogger(__name__)


def cuda_available() -> bool:
    try:
        import torch
    except Exception:  # torch missing or broken -> CPU
        return False
    try:
        return bool(torch.cuda.is_available())
    except Exception:
        return False


def resolve_device(device: str | int | None = "auto") -> str:
    """Map a user device spec to a torch device string.

    ``auto``/None/"" -> ``cuda:0`` if CUDA is available else ``cpu``. A CUDA request ("0", 0, "cuda", "cuda:1")
    on a machine without CUDA falls back to ``cpu`` with a warning instead of crashing.
    """
    spec = "auto" if device is None else str(device).strip().lower()
    if spec in ("", "auto"):
        return "cuda:0" if cuda_available() else "cpu"
    if spec in ("cpu", "mps"):
        return spec
    if spec.isdigit():
        spec = f"cuda:{spec}"
    elif spec == "cuda":
        spec = "cuda:0"
    if spec.startswith("cuda"):
        if not cuda_available():
            log.warning("device %r requested but CUDA is not available; falling back to cpu", device)
            return "cpu"
        return spec
    raise ValueError(f"unknown device {device!r} (use auto, cpu, 0, cuda:0)")


def use_half(device: str) -> bool:
    """FP16 is possible only on CUDA; whether it is used is decided by detect.precision (self-check)."""
    return str(device).startswith("cuda")
