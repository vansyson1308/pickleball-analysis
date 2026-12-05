"""Safety-gated model loading and pretrained-weight download."""

from __future__ import annotations

import hashlib
import logging
import math
import urllib.request
from pathlib import Path
from typing import Any

from ..config import REPO_ROOT
from ..safety import UnsafeModelError, verify_checkpoint

log = logging.getLogger(__name__)


def resolve_path(path: str | Path) -> Path:
    """Resolve a config path: as given (cwd-relative or absolute) first, else relative to the repo root."""
    p = Path(path).expanduser()
    if p.is_absolute() or p.exists():
        return p
    return REPO_ROOT / p


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_pretrained(
    name: str,
    cache_dir: str | Path,
    url_template: str,
    sha256: str | None = None,
    allow_download: bool = True,
    timeout_s: float = 60.0,
) -> Path:
    """Return a local, verified path for pretrained weights ``name``; download into ``cache_dir`` if needed.

    The file is checked against ``sha256`` (when given) and the static pickle scan before it is returned.
    """
    direct = resolve_path(name)
    if direct.is_file():
        target = direct
    else:
        target = resolve_path(cache_dir) / Path(name).name
        if not target.is_file():
            if not allow_download:
                raise FileNotFoundError(f"pretrained weights {name!r} not found and download disabled")
            _download(url_template.format(name=Path(name).name), target, timeout_s)
    if sha256:
        got = sha256_of(target)
        if got.lower() != str(sha256).lower():
            raise UnsafeModelError(f"{target}: sha256 {got} does not match pinned {sha256}")
    verify_checkpoint(target)
    return target


def _download(url: str, target: Path, timeout_s: float) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + ".part")
    log.info("downloading %s -> %s", url, target)
    with urllib.request.urlopen(url, timeout=timeout_s) as response, partial.open("wb") as handle:  # noqa: S310
        while True:
            chunk = response.read(1 << 20)
            if not chunk:
                break
            handle.write(chunk)
    partial.replace(target)


def load_yolo(path: str | Path) -> Any:
    """Verify then load an Ultralytics checkpoint. Every checkpoint load in the project goes through here; the
    TensorRT engines built from them (no pickle) load through `engine.load_engine`, vouched for by their record."""
    p = resolve_path(path)
    verify_checkpoint(p)
    from ultralytics import YOLO

    return YOLO(str(p))


def precision_kwargs(half: bool) -> dict[str, Any]:
    """Predict kwargs for FP16 across Ultralytics 8.4.x (`half` was replaced by `quantize`); {} means FP32."""
    if not half:
        return {}
    try:
        from ultralytics.cfg import DEFAULT_CFG_DICT
    except Exception:
        return {"half": True}
    return {"quantize": 16} if "quantize" in DEFAULT_CFG_DICT else {"half": True}


def effective_imgsz(imgsz: int, image_size: tuple[int, int]) -> int:
    """Never upscale beyond the source (F-M0-3): min(imgsz, longest side rounded up to a multiple of 32)."""
    longest = max(int(image_size[0]), int(image_size[1]))
    cap = int(math.ceil(longest / 32.0) * 32)
    size = min(int(imgsz), cap) if cap > 0 else int(imgsz)
    return max(32, int(math.ceil(size / 32.0) * 32))
