"""`pba doctor [--library DIR] [--json PATH]` (SPEC v2.24): the machine check, in Vietnamese — Python, the package,
torch and the GPU (none: a warning), its temperature (>= HOT_C: a warning, D37), ffmpeg / ffprobe and an H.264 encoder,
every model of models/MANIFEST.json with its SHA-256, the free disk at the library (< LOW_DISK_GB: a warning). Exit 0
exactly when there is no error."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__
from .config import REPO_ROOT

MANIFEST = REPO_ROOT / "models" / "MANIFEST.json"
HOT_C, LOW_DISK_GB = 85, 20.0  # SPEC v2.24's warnings


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def torch_info() -> dict:
    try:
        import torch
    except Exception as exc:  # noqa: BLE001 - any import failure is the finding
        return {"torch": None, "cuda": False, "gpu": None, "error": str(exc)}
    cuda = bool(torch.cuda.is_available())
    gpu = None
    if cuda:
        p = torch.cuda.get_device_properties(0)
        gpu = f"{p.name} ({p.total_memory / 2**30:.1f} GB)"
    return {"torch": torch.__version__, "cuda": cuda, "gpu": gpu}


def gpu_temp() -> int | None:
    smi = shutil.which("nvidia-smi")
    if smi is None:
        return None
    try:
        out = subprocess.run([smi, "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"], capture_output=True,
                             text=True, timeout=15).stdout.split()  # fmt: skip
        return int(out[0]) if out else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def h264(ffmpeg: str | None) -> bool:
    if ffmpeg is None:
        return False
    try:
        out = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return " libx264 " in out


def models() -> list[dict]:
    from .registry import by_file

    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    reg = by_file()
    found = []
    for rel, want in manifest.items():
        p = REPO_ROOT / rel
        got = sha256(p) if p.is_file() else None
        entry: dict = {"path": rel, "sha256": got, "ok": got == want}
        meta = reg.get(rel)
        if meta:
            for k in ("role", "licence", "source", "input", "precision"):
                if k in meta:
                    entry[k] = meta[k]
        found.append(entry)
    return found


def free_gb(library: Path) -> float:
    p = Path(library).expanduser()
    while not p.exists() and p != p.parent:
        p = p.parent
    return round(shutil.disk_usage(p).free / 1e9, 1)


def check(library: Path) -> tuple[dict, list[str]]:
    """The doctor's JSON (SPEC v2.24, v2.30's keys) and its lines."""
    from .registry import find_last_bench, propose_profile

    t, temp, ff, fp = torch_info(), gpu_temp(), shutil.which("ffmpeg"), shutil.which("ffprobe")
    enc, ms, disk = h264(ff), models(), free_gb(library)
    bench_doc = find_last_bench(library)
    profile, profile_reason = propose_profile(t["gpu"], bench_doc)
    errors, warnings = [], []
    lines = [f"Phiên bản: pba {__version__} · Python {sys.version.split()[0]}"]
    if t["torch"] is None:
        errors.append(f"Không nạp được torch: {t.get('error')}")
    lines.append(f"torch {t['torch'] or '—'} · GPU: {t['gpu'] or 'không có (chạy bằng CPU)'}")
    lines.append(f"Đề xuất cấu hình (detect.profile): {profile} — {profile_reason}")
    if not t["cuda"]:
        warnings.append("Không có GPU CUDA: phân tích chạy bằng CPU, chậm hơn nhiều lần.")
    if temp is not None:
        lines.append(f"Nhiệt độ GPU: {temp} °C")
        if temp >= HOT_C:
            warnings.append(f"GPU đang {temp} °C (≥ {HOT_C} °C): máy cần làm mát tốt hơn, nếu không sẽ chậm.")
    for name, path in (("ffmpeg", ff), ("ffprobe", fp)):
        lines.append(f"{name}: {path or 'không có'}")
        if path is None:
            errors.append(f"Thiếu {name}: cài lại bằng install.ps1 (winget install Gyan.FFmpeg).")
    lines.append(f"Bộ mã H.264 (libx264): {'có' if enc else 'không có'}")
    if ff and not enc:
        errors.append("ffmpeg không có bộ mã H.264 (libx264): clip và phim không xuất được.")
    if not ms:
        errors.append(f"Không đọc được {MANIFEST}.")
    for m in ms:
        role = f" ({m['role']})" if m.get("role") else ""
        lic = f" · giấy phép: {m['licence']}" if m.get("licence") else ""
        lines.append(
            f"Mô hình {m['path']}{role}: "
            f"{'đúng' if m['ok'] else 'thiếu' if m['sha256'] is None else 'sai SHA-256'}{lic}"
        )
        if not m["ok"]:
            errors.append(
                f"Mô hình {m['path']} {'thiếu' if m['sha256'] is None else 'không đúng bản'}: chạy lại install.ps1."
            )
    lines.append(f"Ổ đĩa trống ở thư viện: {disk:.1f} GB")
    if disk < LOW_DISK_GB:
        warnings.append(f"Ổ đĩa chỉ còn {disk:.1f} GB (< {LOW_DISK_GB:.0f} GB): một trận cần vài GB.")
    lines += [f"LỖI: {e}" for e in errors] + [f"Cảnh báo: {w}" for w in warnings]
    lines.append("Kết quả: sẵn sàng." if not errors else f"Kết quả: {len(errors)} lỗi cần sửa trước khi phân tích.")
    doc = {"version": __version__, "python": sys.version.split()[0], "torch": t["torch"], "cuda": t["cuda"],
           "gpu": t["gpu"], "gpu_temp_c": temp, "ffmpeg": ff, "ffprobe": fp, "h264": enc, "models": ms,
           "proposed_profile": profile, "profile_reason": profile_reason,
           "disk_free_gb": disk, "errors": errors, "warnings": warnings}  # fmt: skip
    return doc, lines


def main(library: Path, json_path: str | None = None) -> int:
    doc, lines = check(library)
    for line in lines:
        print(line)
    if json_path:
        Path(json_path).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if not doc["errors"] else 1
