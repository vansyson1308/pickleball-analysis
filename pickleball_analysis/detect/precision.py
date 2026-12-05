"""FP16 is opt-in only after a startup self-check (QC finding F-M0-1).

On GTX 16xx (Turing TU116/TU117) Ultralytics FP16 predict returns zero boxes where FP32 finds them. So:
- CPU: always FP32.
- `detect.half: false` -> FP32. `auto` -> FP32 on GPUs matching `detect.fp16_blocklist`, otherwise self-check.
  `true` -> self-check even on blocklisted GPUs (still falls back to FP32 if the check fails).
- Self-check: run the first frames in FP32 and FP16 and compare box counts / top confidences. FP16 is used
  only if FP32 found boxes and FP16 agrees; anything else -> FP32, logged.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from ..config import Config
from .models import precision_kwargs
from .parse import to_numpy

log = logging.getLogger(__name__)


def gpu_name(device: str) -> str | None:
    if not str(device).startswith("cuda"):
        return None
    try:
        import torch

        index = int(str(device).split(":")[1]) if ":" in str(device) else 0
        return str(torch.cuda.get_device_name(index))
    except Exception:
        return None


def fp16_blocklisted(name: str | None, patterns: Sequence[str]) -> bool:
    if not name:
        return False
    low = name.lower()
    return any(str(p).lower() in low for p in patterns)


def needs_self_check(mode: object, device: str, name: str | None, blocklist: Sequence[str]) -> bool:
    """True if FP16 should be tried (via self-check); False means FP32 without trying."""
    if not str(device).startswith("cuda"):
        return False
    text = str(mode).strip().lower()
    if text in ("false", "0", "no", "off", "fp32"):
        return False
    if text in ("true", "1", "yes", "on", "fp16"):
        return True
    return not fp16_blocklisted(name, blocklist)  # auto


def summarize(results: Sequence[Any]) -> list[tuple[int, float]]:
    """(number of boxes, max confidence) per Ultralytics result."""
    out: list[tuple[int, float]] = []
    for r in results:
        data = to_numpy(getattr(getattr(r, "boxes", None), "data", None))
        if data.size == 0:
            out.append((0, 0.0))
            continue
        data = data.reshape(-1, data.shape[-1])
        out.append((int(len(data)), float(np.max(data[:, 4]))))
    return out


@dataclass(frozen=True)
class SelfCheck:
    use_fp16: bool
    detail: str


def compare_fp16(
    fp32: Sequence[tuple[int, float]],
    fp16: Sequence[tuple[int, float]],
    max_count_diff_ratio: float = 0.2,
    max_conf_diff: float = 0.1,
) -> SelfCheck:
    if len(fp32) != len(fp16) or not fp32:
        return SelfCheck(False, "self-check got no comparable frames")
    if sum(n for n, _ in fp32) == 0:
        return SelfCheck(False, "FP32 found no boxes on the check frames; FP16 cannot be verified")
    for i, ((n32, c32), (n16, c16)) in enumerate(zip(fp32, fp16, strict=True)):
        allowed = max(1, int(round(max_count_diff_ratio * n32)))
        if n32 > 0 and n16 == 0:
            return SelfCheck(False, f"frame {i}: FP16 returned 0 boxes, FP32 {n32}")
        if abs(n32 - n16) > allowed:
            return SelfCheck(False, f"frame {i}: box count FP16 {n16} vs FP32 {n32}")
        if n32 > 0 and abs(c32 - c16) > max_conf_diff:
            return SelfCheck(False, f"frame {i}: top confidence FP16 {c16:.3f} vs FP32 {c32:.3f}")
    return SelfCheck(True, "FP16 matches FP32 on the check frames")


class Predictor:
    """Wraps `model.predict` and settles FP16/FP32 on the first call."""

    def __init__(self, model: Any, name: str, device: str, imgsz: int, cfg: Config) -> None:
        self.model = model
        self.name = name
        self.device = device
        self.imgsz = int(imgsz)
        dc = cfg.detect
        self.gpu = gpu_name(device)
        self._try_fp16 = needs_self_check(dc.get("half", "auto"), device, self.gpu, dc.get("fp16_blocklist", []))
        self._check_frames = max(1, int(dc.get("fp16_check_frames", 2)))
        self._max_count_diff = float(dc.get("fp16_max_count_diff_ratio", 0.2))
        self._max_conf_diff = float(dc.get("fp16_max_conf_diff", 0.1))
        self.half: bool | None = None if self._try_fp16 else False
        self.engine = "pytorch"  # what runs the model (`pba bench` reports it)
        self.note = "fp32" if not self._try_fp16 else "undecided"
        if not self._try_fp16 and str(device).startswith("cuda"):
            self.note = f"fp32 (FP16 disabled for {self.gpu or 'this GPU'} by config/blocklist)"

    def _raw(self, images: list[np.ndarray], half: bool, **kwargs: Any) -> list[Any]:
        return list(
            self.model.predict(
                images, imgsz=self.imgsz, device=self.device, verbose=False, **precision_kwargs(half), **kwargs
            )
        )

    def _decide(self, images: list[np.ndarray], **kwargs: Any) -> None:
        sample = images[: self._check_frames]
        try:
            r32 = summarize(self._raw(sample, False, **kwargs))
            r16 = summarize(self._raw(sample, True, **kwargs))
            check = compare_fp16(r32, r16, self._max_count_diff, self._max_conf_diff)
        except Exception as exc:  # FP16 path crashed -> FP32
            check = SelfCheck(False, f"FP16 predict failed: {exc}")
        self.half = check.use_fp16
        self.note = f"{'fp16' if check.use_fp16 else 'fp32'} ({check.detail})"
        level = logging.INFO if check.use_fp16 else logging.WARNING
        log.log(level, "%s on %s (%s): %s", self.name, self.device, self.gpu, self.note)

    def __call__(self, images: list[np.ndarray], **kwargs: Any) -> list[Any]:
        if not images:
            return []
        if self.half is None:
            self._decide(images, **kwargs)
        return self._raw(images, bool(self.half), **kwargs)
