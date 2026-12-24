"""Model registry and device preset proposal (SPEC v2.30, WP8).

Reads `models/registry.json` (matching `models/MANIFEST.json` SHA-256 hashes) and proposes `detect.profile` for
`pba doctor`: always `quality` unless a `bench.json` recorded on this machine shows `fast` inside accuracy guards."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .config import REPO_ROOT

REGISTRY_PATH = REPO_ROOT / "models" / "registry.json"


def load_registry(path: str | Path | None = None) -> dict[str, Any]:
    p = Path(path) if path is not None else REGISTRY_PATH
    return json.loads(p.read_text(encoding="utf-8"))


def by_file(path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    try:
        reg = load_registry(path)
    except (OSError, ValueError):
        return {}
    return {str(m["file"]): m for m in reg.get("models") or [] if isinstance(m, dict) and m.get("file")}


def cache_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return base / "pba"
    return Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache")) / "pba"


def find_last_bench(library: Path | None = None) -> dict[str, Any] | None:
    """Return the newest valid `bench.json` from library, user cache, or repo root, else None."""
    candidates: list[Path] = []
    if library is not None:
        candidates.append(Path(library).expanduser() / "bench.json")
    candidates.append(cache_dir() / "bench.json")
    candidates.append(REPO_ROOT / "bench.json")
    existing = [p for p in candidates if p.is_file()]
    if not existing:
        return None
    newest = max(existing, key=lambda p: p.stat().st_mtime)
    try:
        doc = json.loads(newest.read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else None
    except (OSError, ValueError):
        return None


def propose_profile(gpu_name: str | None, last_bench: dict[str, Any] | None = None) -> tuple[str, str]:
    """Propose `detect.profile` (`quality` | `fast`) and a short Vietnamese rationale."""
    if not gpu_name:
        return "quality", "chưa có GPU CUDA: giữ quality (FP32 CPU, ưu tiên độ chính xác)"
    if isinstance(last_bench, dict):
        bench_gpu = str((last_bench.get("machine") or {}).get("gpu") or "")
        same_gpu = bool(bench_gpu) and (bench_gpu in gpu_name or gpu_name.split(" (")[0] in bench_gpu)
        if same_gpu and last_bench.get("profile") == "fast" and last_bench.get("guards_passed") is True:
            fps = last_bench.get("product_fps")
            note = f" ({fps:.1f} khung/giây)" if isinstance(fps, int | float) else ""
            return "fast", f"pba bench trên máy này xác nhận fast đạt chuẩn kiểm tra{note}"
    return "quality", "mặc định ưu tiên độ chính xác (chỉ đề xuất fast khi pba bench trên máy này đạt chuẩn kiểm tra)"


__all__ = ["REGISTRY_PATH", "by_file", "cache_dir", "find_last_bench", "load_registry", "propose_profile"]
