"""FP16 is opt-in only after a startup self-check (QC finding F-M0-1).

On GTX 16xx (Turing TU116/TU117) Ultralytics FP16 predict returns zero boxes where FP32 finds them. So:
- CPU: always FP32.
- `detect.half: false` -> FP32. `auto` -> FP32 on GPUs matching `detect.fp16_blocklist`, otherwise self-check.
  `true` -> self-check even on blocklisted GPUs (still falls back to FP32 if the check fails).
- Self-check: run a batch in FP32 and its first frames in FP16 too and compare box counts / top confidences. FP16
  is used from the next batch only if FP32 found boxes and FP16 agrees; `fp16_strikes` (2) disagreements in a row
  -> FP32, logged (one alone may be chance: 0.7 % of 2-frame samples on Daytona, M8 round 2). While FP32 finds
  nothing on the check frames (an empty court, a title card) the check waits for a later batch.
- `engine: tensorrt` (SPEC v2.28): a TensorRT engine, through the same check: FP16, or FP32 with `half: false` (SPEC
  v2.29's `quality` candidates). `fp16_blocklist` is PyTorch's (its FP16 on GTX 16 returns no boxes; the engine's does
  not, M8 round 2).
- Each model reads `engine` and `half` from its own section (`persons:`, `objects:`; `detect.profile` sets them, SPEC
  v2.29), else from `detect:`.
- FP16 of either kind, and an engine, is checked again on every `detect.fp16_audit_frames` frames; `fp16_strikes`
  failed checks in a row, or an engine error, is FP32 PyTorch for the rest of the run, logged in the note.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from ..config import Config
from .models import precision_kwargs
from .parse import to_numpy

log = logging.getLogger(__name__)

FP32_WORDS = ("false", "0", "no", "off", "fp32")  # `detect.half` values that mean FP32 only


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
    if text in FP32_WORDS:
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


def model_setting(cfg: Config, section: str | None, key: str, default: str) -> str:
    """A model's `engine` / `half`: its own section's (`persons:`, `objects:`), else `detect:`'s."""
    own = cfg.get(section) or {} if section else {}
    return str(own.get(key, cfg.detect.get(key, default))).strip().lower()


class Predictor:
    """Wraps `model.predict`: FP32 PyTorch, FP16 PyTorch or a TensorRT engine (`engine: tensorrt`, given the weights;
    FP16, or FP32 with `half: false`), FP16 and engines only while they agree with FP32 (the module's docstring)."""

    def __init__(
        self, model: Any, name: str, device: str, imgsz: int, cfg: Config, weights: Path | None = None, batch: int = 1,
        section: str | None = None,
    ) -> None:  # fmt: skip
        self.model = model
        self.name = name
        self.device = device
        self.imgsz = int(imgsz)
        dc = cfg.detect
        half_mode, engine_mode = model_setting(cfg, section, "half", "auto"), model_setting(cfg, section, "engine", "")
        self.gpu = gpu_name(device)
        self._try_fp16 = needs_self_check(half_mode, device, self.gpu, dc.get("fp16_blocklist", []))
        self._check_frames = max(1, int(dc.get("fp16_check_frames", 2)))
        self._max_count_diff = float(dc.get("fp16_max_count_diff_ratio", 0.2))
        self._max_conf_diff = float(dc.get("fp16_max_conf_diff", 0.1))
        self._audit_every = max(0, int(dc.get("fp16_audit_frames", 500)))  # 0: never again after the first check
        self._strikes_to_leave = max(1, int(dc.get("fp16_strikes", 2)))
        self._since_audit = self._frames = self._strikes = 0
        self.audits = self.audit_fails = 0  # FP16's checks after the first, and those that failed
        self.half: bool | None = None if self._try_fp16 else False
        self.engine = "pytorch"  # what runs the model (`pba bench` reports it)
        cuda = str(device).startswith("cuda")
        self._trt_from = Path(weights) if engine_mode == "tensorrt" and cuda and weights is not None else None
        self._trt_half = half_mode not in FP32_WORDS  # `half: false`: an FP32 engine
        self._trt_wait = float(dc.get("engine_wait_s", 3600)), float(dc.get("engine_retry_s", 86400))
        self._trt_batch, self._trt_name, self._trt_note = max(1, int(batch)), "", ""
        self.trt: Any = None  # the engine, from its loading (its first check to come) until it is left
        self.note = "fp32" if not self._try_fp16 else "undecided"
        if not self._try_fp16 and cuda:
            self.note = f"fp32 (FP16 disabled for {self.gpu or 'this GPU'} by config/blocklist)"

    def _raw(self, images: list[np.ndarray], half: bool, **kwargs: Any) -> list[Any]:
        return list(
            self.model.predict(
                images, imgsz=self.imgsz, device=self.device, verbose=False, **precision_kwargs(half), **kwargs
            )
        )

    def _torch16(self, images: list[np.ndarray], **kwargs: Any) -> list[Any]:
        return self._raw(images, True, **kwargs)

    def _trt_run(self, images: list[np.ndarray], **kwargs: Any) -> list[Any]:
        """The engine in calls of exactly its batch: a short one padded with its last frame, whose results are dropped;
        a long one split."""
        b, out = self._trt_batch, []
        for i in range(0, len(images), b):
            part = images[i : i + b]
            out += list(self.trt.predict(part + [part[-1]] * (b - len(part)), device=self.device, verbose=False,
                                         **kwargs))[: len(part)]  # fmt: skip
        return out

    def _compare(self, r32: list[Any], r16: list[Any]) -> SelfCheck:
        return compare_fp16(summarize(r32), summarize(r16), self._max_count_diff, self._max_conf_diff)

    def _strike(self, check: SelfCheck) -> bool:
        """A failed check; True once `fp16_strikes` have failed in a row (one alone may be chance: a faint box near
        the threshold on one side only), when FP16 is left."""
        self._strikes += 1
        if self._strikes < self._strikes_to_leave:
            log.info(
                "%s: an FP16 check failed (%s); FP32 for this batch, the next one checked", self.name, check.detail
            )
            return False
        self._strikes = 0
        return True

    def _load_engine(self, images: list[np.ndarray]) -> None:
        """Build (once per machine) or load the cached TensorRT engine for these frames' shape, its first check to
        come; no TensorRT here or a failed build leaves PyTorch (its own FP16 check per `half`), logged."""
        from .engine import engine_for, input_shape, load_engine

        weights, self._trt_from = self._trt_from, None
        try:
            path = engine_for(weights, input_shape(self.imgsz, images[0].shape[:2]), self._trt_batch, self.device,
                              self.gpu, half=self._trt_half, wait_s=self._trt_wait[0],
                              retry_s=self._trt_wait[1])  # fmt: skip
            self.trt, self._trt_name = load_engine(path), path.name
        except Exception as exc:  # no TensorRT here, or the build / load failed -> PyTorch
            self._trt_note = f"; TensorRT unavailable: {type(exc).__name__}: {exc}"
            self.note += self._trt_note
            log.warning("%s TensorRT unavailable: %s: %s", self.name, type(exc).__name__, exc)

    def _settle(self, images: list[np.ndarray], **kwargs: Any) -> list[Any]:
        """The batch in FP32 and its first check frames also in FP16 (the engine when one is loaded, else PyTorch's):
        FP16 from the next batch on when they agree. While FP32 finds nothing there, nothing is decided."""
        out, k, engine = self._raw(images, False, **kwargs), self._check_frames, self.trt is not None
        if not any(n for n, _ in summarize(out[:k])):
            return out
        try:
            check = self._compare(out[:k], (self._trt_run if engine else self._torch16)(images[:k], **kwargs))
        except Exception as exc:  # the FP16 path crashed
            check = SelfCheck(False, f"FP16 predict failed: {type(exc).__name__}: {exc}")
        if not check.use_fp16 and not self._strike(check):
            return out
        self._strikes = 0
        if not engine:
            self.half = check.use_fp16
            self.note = f"{'fp16' if check.use_fp16 else 'fp32'} ({check.detail}){self._trt_note}"
        elif check.use_fp16:
            self.engine, self.half = "tensorrt", self._trt_half
            word = "fp16" if self._trt_half else "fp32"
            self.note = f"tensorrt {word} {self._trt_name} ({check.detail.replace('FP16', 'the engine')})"
        else:
            self.trt, self.half, self.note = None, False, f"fp32 (TensorRT {self._trt_name}: {check.detail})"
        log.log(logging.INFO if check.use_fp16 else logging.WARNING, "%s on %s (%s): %s", self.name, self.device,
                self.gpu, self.note)  # fmt: skip
        return out

    def _fp16(self, images: list[np.ndarray], **kwargs: Any) -> list[Any]:
        """FP16 (the engine or PyTorch's), its first check frames compared with FP32 again every `fp16_audit_frames`
        frames; `fp16_strikes` failed checks in a row, or an error, -> FP32 PyTorch for the rest of the run, logged."""
        self._since_audit += len(images)
        try:
            out = (self._trt_run if self.engine == "tensorrt" else self._torch16)(images, **kwargs)
        except Exception as exc:
            return self._leave(images, f"FP16 predict failed: {type(exc).__name__}: {exc}", **kwargs)
        if not self._audit_every or self._since_audit < self._audit_every:
            return out
        k = self._check_frames
        r32 = self._raw(images[:k], False, **kwargs)
        if not any(n for n, _ in summarize(r32)):
            return out  # nothing to compare here: the next batch is checked
        check = self._compare(r32, out[:k])
        self.audits += 1
        if check.use_fp16:
            self._since_audit = self._strikes = 0
            return out
        self.audit_fails += 1
        if self._strike(check):
            return self._leave(images, check.detail, **kwargs)
        return self._raw(images, False, **kwargs)

    def summary(self) -> str:
        """The note, with FP16's audits so far when there were any (the run's record)."""
        return self.note + (f"; audits {self.audits}, failed {self.audit_fails}" if self.audits else "")

    def _leave(self, images: list[np.ndarray], why: str, **kwargs: Any) -> list[Any]:
        what = "FP16" if self.half else "the FP32 engine"
        self.trt, self.engine, self.half = None, "pytorch", False
        self.note = f"fp32 ({what} left after {self._frames} frames: {why})"
        log.warning("%s on %s (%s): %s", self.name, self.device, self.gpu, self.note)
        return self._raw(images, False, **kwargs)

    def __call__(self, images: list[np.ndarray], **kwargs: Any) -> list[Any]:
        if not images:
            return []
        self._frames += len(images)
        if self._trt_from is not None:
            self._load_engine(images)
        if (self.trt is not None and self.engine == "pytorch") or self.half is None:
            return self._settle(images, **kwargs)
        if self.engine == "tensorrt" or self.half:
            return self._fp16(images, **kwargs)
        return self._raw(images, False, **kwargs)
