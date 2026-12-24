"""`pba package DIR` (SPEC v2.30, WP3): render offline clips, reel (`xem_ca_tran.mp4`), vertical share clips,
rewrite `report.html`, and bundle `package.zip` after `pba job` has reached `done`. Updates `status.json`'s
`package: {state, progress}` and `outputs.json` without ever disturbing the job's `done` state."""

from __future__ import annotations

import json
import logging
import zipfile
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

STORE_EXTS = frozenset({".mp4", ".jpg", ".jpeg", ".png", ".woff2", ".gz", ".zip"})


def _update_pkg_status(job_dir: Path | None, state: str, progress: float, error: str | None = None) -> None:
    if job_dir is None:
        return
    from .job import read_json, replace_json

    status_path = job_dir / "status.json"
    doc = read_json(status_path)
    if not doc:
        return
    pkg: dict[str, Any] = {"state": state, "progress": round(float(progress), 3)}
    if error:
        pkg["error"] = error
    doc["package"] = pkg
    replace_json(doc, status_path)


def _resolve_video(job_dir: Path | None, run_dir: Path) -> Path:
    if job_dir is not None and (job_dir / "source.mp4").is_file():
        return job_dir / "source.mp4"
    run_file = run_dir / "run.json"
    if run_file.is_file():
        raw = json.loads(run_file.read_text(encoding="utf-8")).get("video")
        if raw and Path(raw).is_file():
            return Path(raw)
    if (run_dir / "source.mp4").is_file():
        return run_dir / "source.mp4"
    raise FileNotFoundError(f"Không tìm thấy video nguồn cho gói ngoại tuyến trong {run_dir}")


def _write_zip(zip_path: Path, job_dir: Path | None, run_dir: Path) -> Path:
    """Create offline `package.zip` storing already-compressed media without re-compressing."""
    tmp = zip_path.with_name(zip_path.name + ".part")
    include_files = [
        "report.html",
        "report.pdf",
        "game_state.json",
        "game_state.js",
        "three.min.js",
        "THREE_LICENSE.txt",
        "xem_ca_tran.mp4",
        "xem_ca_tran.json",
    ]
    include_dirs = ["fonts", "keyframes", "clips", "share"]
    try:
        with zipfile.ZipFile(tmp, "w", allowZip64=True) as zf:
            if job_dir is not None and (job_dir / "source.mp4").is_file():
                zf.write(job_dir / "source.mp4", "source.mp4", compress_type=zipfile.ZIP_STORED)
            for name in include_files:
                p = run_dir / name
                if p.is_file():
                    ctype = zipfile.ZIP_STORED if p.suffix.lower() in STORE_EXTS else zipfile.ZIP_DEFLATED
                    zf.write(p, f"run/{name}" if job_dir is not None else name, compress_type=ctype)
            for folder in include_dirs:
                root = run_dir / folder
                if not root.is_dir():
                    continue
                for p in sorted(root.rglob("*")):
                    if not p.is_file():
                        continue
                    rel = p.relative_to(run_dir).as_posix()
                    arc = f"run/{rel}" if job_dir is not None else rel
                    ctype = zipfile.ZIP_STORED if p.suffix.lower() in STORE_EXTS else zipfile.ZIP_DEFLATED
                    zf.write(p, arc, compress_type=ctype)
        tmp.replace(zip_path)
    finally:
        tmp.unlink(missing_ok=True)
    return zip_path


def package_job(dir_path: str | Path, config: Any = None) -> dict[str, Any]:
    """Render clips, reel, share clips and offline `package.zip` for a completed job or run directory."""
    from .config import load_config
    from .job import outputs, replace_json
    from .report import write_clips, write_report
    from .report.reel import write_reel
    from .report.share import write_share

    target = Path(dir_path).resolve()
    if (target / "run").is_dir():
        job_dir, run_dir = target, target / "run"
    else:
        job_dir, run_dir = None, target
    cfg_path = config
    if cfg_path is None and job_dir is not None and (job_dir / "config.yaml").is_file():
        cfg_path = job_dir / "config.yaml"
    cfg = load_config(cfg_path)

    _update_pkg_status(job_dir, "running", 0.05)
    try:
        video = _resolve_video(job_dir, run_dir)
        write_clips(run_dir, video, overlay=True, config=cfg)
        _update_pkg_status(job_dir, "running", 0.5)
        write_reel(run_dir)
        _update_pkg_status(job_dir, "running", 0.7)
        write_share(run_dir, config=cfg)
        _update_pkg_status(job_dir, "running", 0.85)
        write_report(run_dir, cfg)
        _update_pkg_status(job_dir, "running", 0.9)
        zip_path = _write_zip((job_dir or run_dir) / "package.zip", job_dir, run_dir)
        if job_dir is not None:
            replace_json(outputs(job_dir), job_dir / "outputs.json")
        _update_pkg_status(job_dir, "done", 1.0)
        return {"state": "done", "progress": 1.0, "package": str(zip_path)}
    except Exception as exc:  # noqa: BLE001
        log.exception("package %s failed", target)
        _update_pkg_status(job_dir, "failed", 0.0, f"{type(exc).__name__}: {exc}")
        raise


__all__ = ["package_job"]
