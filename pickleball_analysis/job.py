"""`pba job DIR` (SPEC v2.27, D41): `job.json` -> the ingest -> the court (`court_points`, else the court model + M1
solver, each within `calib.manual_max_mean_px`, else `needs_court` + `court_frame.jpg`) -> `pba run` into `DIR/run` ->
`run/report.pdf` -> `outputs.json`; `status.json` at every step; a failed job resumes at its failed step. AROUND."""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

EXIT = {"done": 0, "needs_court": 2, "failed": 3}  # `pba job`'s exit codes (any other state: 3)
PROGRESS = {"queued": 0.0, "ingesting": 0.02, "calibrating": 0.1, "running": 0.15, "printing": 0.92, "done": 1.0}
RUN_END = 0.9  # the run's stages fill 0.15 .. 0.9 by the share of them done
POLL_S = 1.0  # how often the run's progress is read while it works
MESSAGES = {"queued": "Đang chờ xử lý.", "ingesting": "Đang kiểm tra và chuẩn hoá video.",
            "calibrating": "Đang tìm sân trên video.", "running": "Đang phân tích trận đấu.",
            "printing": "Đang in báo cáo PDF.", "done": "Xong: báo cáo đã sẵn sàng.",
            "needs_court": "Chưa tự tìm được sân: hãy bấm các điểm của sân trên khung hình court_frame.jpg.",
            "stopped": "Việc bị dừng giữa chừng: chạy lại để tiếp tục từ chỗ dừng.",
            "busy": "Trận này đang được phân tích ở một cửa sổ khác: đợi nó xong rồi chạy lại việc này."}  # fmt: skip


class JobFailed(Exception):  # `message` for the coach (Vietnamese); `detail`, the technical reason: error.message only
    def __init__(self, code: str, message: str, detail: str | None = None) -> None:
        super().__init__(message)
        self.code, self.message, self.detail = code, message, f"{message} ({detail})" if detail else message


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def replace_text(text: str, path: Path, tries: int = 10) -> None:  # atomic; ~2 s of retries while a reader holds it
    tmp = path.with_name(path.name + ".tmp")
    for left in range(tries, 0, -1):
        try:
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, path)
            return
        except PermissionError:
            if left == 1:
                raise
            time.sleep(0.2)


def replace_json(doc: dict, path: Path) -> None:
    replace_text(json.dumps(doc, ensure_ascii=False, indent=1), path)


def mtime(path: Path) -> int | None:
    return path.stat().st_mtime_ns if path.is_file() else None


def busy(doc: dict) -> bool:  # {"pid", "started"} of another process that still works (a reused pid is not it)
    from .app.server import alive

    return doc.get("pid") not in (None, os.getpid()) and alive(doc.get("pid"), doc.get("started"))


class Status:  # `DIR/status.json`: progress never goes back, not even across a resumed call
    def __init__(self, job_dir: Path) -> None:
        self.path, self.doc = job_dir / "status.json", read_json(job_dir / "status.json")
        self.floor = float(self.doc.get("progress") or 0.0)

    def write(self, state: str, progress: float | None = None, stage: str | None = None, message: str | None = None,
              error: dict | None = None, court_frame: str | None = None) -> dict:  # fmt: skip
        self.floor = max(self.floor, PROGRESS.get(state, 0.0) if progress is None else progress)
        pkg = self.doc.get("package")
        if pkg is None and state == "done":
            pkg = {"state": "none", "progress": 0.0}
        doc = {"state": state, "stage": stage, "progress": round(self.floor, 3), "message": message or MESSAGES[state],
               "error": error, "updated": datetime.now().astimezone().isoformat(timespec="seconds")}  # fmt: skip
        if pkg is not None:
            doc["package"] = pkg
        self.doc = doc | ({"court_frame": court_frame} if court_frame else {})
        replace_json(self.doc, self.path)
        return self.doc


def read_job(job_dir: Path) -> dict:
    import yaml

    job = read_json(job_dir / "job.json")
    video = job_dir / str(job.get("video") or "")  # an absolute path stays itself
    if not job.get("video") or not video.is_file():
        raise JobFailed("input_rejected", f"Không thấy video của việc này: {job.get('video') or 'job.json không có'}")
    if video.resolve() == (job_dir / "source.mp4").resolve():  # the ingest's own output: it would overwrite the upload
        raise JobFailed("input_rejected", "Video gốc không được tên source.mp4 trong thư mục của việc: hãy đổi tên.")
    if job.get("mode", "auto") not in ("auto", "match", "rally"):
        raise JobFailed("input_rejected", f"Chế độ {job.get('mode')!r} chưa có: dùng auto, match hoặc rally.")
    config = job.get("config")
    if isinstance(config, dict):  # the settings themselves: a YAML file `pba run` reads too
        replace_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), job_dir / "config.yaml")
        config = "config.yaml"
    return job | {"video": str(video), "config": str(job_dir / config) if config else None}


def ingest_step(job_dir: Path, job: dict, cfg, status: Status) -> dict:
    from .ingest import IngestError, ingest

    doc = read_json(job_dir / "ingest.json")
    if doc.get("verdict") in ("ok", "warn") and (job_dir / "source.mp4").is_file():
        return doc  # done before: a resumed job never ingests twice
    status.write("ingesting")
    try:
        doc = ingest(job["video"], job_dir, cfg)
    except IngestError as exc:
        raise JobFailed("input_rejected", str(exc)) from exc
    if doc["verdict"] == "fail":
        raise JobFailed("input_rejected", " ".join(c["message"] for c in doc["checks"] if c["level"] == "fail"))
    return doc


def court_step(job_dir: Path, job: dict, cfg, doc: dict, status: Status) -> list[str] | None:
    """`--points` / `--calib` for the run, or None: `needs_court`, `court_frame.jpg` written."""
    from .calib.manual import save_camera
    from .calib.review import camera_for_replay
    from .calib.solve import CalibrationError, calibrate
    from .ingest import court_samples

    size, limit = (int(doc["out"]["width"]), int(doc["out"]["height"])), float(cfg.calib.manual_max_mean_px)
    if job.get("court_points"):
        replace_json(job["court_points"], points := job_dir / "points.json")
        try:
            camera_for_replay(str(points), None, size, cfg)  # what `pba run --points` solves, refused here instead
            return ["--points", str(points)]
        except (CalibrationError, ValueError, KeyError, TypeError, AttributeError) as exc:
            log.warning("job %s: court_points refused: %s", job_dir, exc)
            why = "Các điểm sân đã gửi không khớp với sân trên video"
    elif (job_dir / "calib.json").is_file():
        return ["--calib", str(job_dir / "calib.json")]
    status.write("calibrating")
    images, kps = court_samples(job_dir / "source.mp4", doc["out"]["frames"], int(cfg.ingest.court_frames), cfg)
    if not job.get("court_points"):
        try:
            cam = calibrate([k for k in kps if k is not None], size, cfg)
            if (err := cam.info.get("mean_err_px")) is not None and err <= limit:
                save_camera(cam, job_dir / "calib.json.part")
                os.replace(job_dir / "calib.json.part", job_dir / "calib.json")  # trusted on every resume
                return ["--calib", str(job_dir / "calib.json")]
            why = f"Tự tìm sân: sai số trung bình {err:.1f} px > {limit:g} px" if err is not None else "Tự tìm sân"
        except CalibrationError as exc:
            log.warning("job %s: no camera from the court model: %s", job_dir, exc)
            why = "Tự tìm sân: không tính được camera từ các điểm sân tìm thấy"
    frame = court_frame(job_dir, images, kps, cfg)
    status.write("needs_court", message=f"{MESSAGES['needs_court']} ({why}.)", court_frame=frame)
    return None


def court_frame(job_dir: Path, images: list, kps: list, cfg) -> str:
    """The sample with the most keypoints seen (imencode: cv2.imwrite fails silently on a Vietnamese folder name)."""
    import cv2
    import numpy as np

    seen = [int(np.sum(k[:, 2] >= float(cfg.court.kp_conf))) if k is not None else -1 for k in kps]
    best = images[int(np.argmax(seen))] if images else None
    ok, jpg = cv2.imencode(".jpg", best, [cv2.IMWRITE_JPEG_QUALITY, 92]) if best is not None else (False, None)
    if not ok:
        raise JobFailed("internal", "Không lấy được khung hình của sân từ video đã chuẩn hoá.")
    (job_dir / "court_frame.jpg").write_bytes(jpg.tobytes())
    return "court_frame.jpg"


def default_runner(log_path: Path) -> Callable[[list[str]], int]:
    def run(argv: list[str]) -> int:  # `pba run` as a child process, its console in run.log
        with open(log_path, "ab") as out:
            cmd = [sys.executable, "-m", "pickleball_analysis.cli", *argv]
            return subprocess.run(cmd, stdout=out, stderr=subprocess.STDOUT).returncode

    return run


def run_step(job_dir: Path, job: dict, court: list[str], runner, status: Status) -> None:
    run_dir = job_dir / "run"
    run_dir.mkdir(exist_ok=True)
    progress = read_json(run_dir / "run_progress.json")
    if progress.get("status") == "running" and busy(progress):  # a run its killed job left working: never two
        raise JobFailed("run_failed", MESSAGES["busy"])
    names = {k: str(v).strip() for k, v in sorted((job.get("names") or {}).items())
             if re.fullmatch(r"[AB][1-9]", str(k)) and str(v or "").strip()}  # fmt: skip
    if names:  # the app's names.json (SPEC v2.25, Answer 87): the report reads it; a resume without names drops it
        replace_json(names, run_dir / "names.json")
    else:
        (run_dir / "names.json").unlink(missing_ok=True)
    argv = ["run", str(job_dir / "source.mp4"), "--out", str(run_dir), *court]
    argv += ["--config", job["config"]] if job.get("config") else []
    argv += ["--mode", "rally"] if job.get("mode") == "rally" else []
    before = {n: mtime(run_dir / n) for n in ("run_summary.json", "run_progress.json")}
    status.write("running")
    rc = watched(argv, runner or default_runner(job_dir / "run.log"), run_dir, status)
    fresh = {n: mtime(run_dir / n) != t for n, t in before.items()}  # written by this run, not left by an older one
    summary = read_json(run_dir / "run_summary.json") if fresh["run_summary.json"] else {}
    if rc == 0 or (rc == 1 and summary.get("status") == "done" and summary.get("qc_passed") is False
                   and (run_dir / "report.html").is_file()):  # fmt: skip
        return  # 1: every stage done, only the run's own checks (qc.json) failed
    why = read_json(run_dir / "run_progress.json").get("message") if fresh["run_progress.json"] else None
    raise JobFailed("run_failed", "Phân tích trận dừng lại: chạy lại việc này để tiếp tục từ chỗ dừng.",
                    why or f"pba run: mã thoát {rc}")  # fmt: skip


def watched(argv: list[str], runner, run_dir: Path, status: Status) -> int:
    """`runner(argv)` in a thread, its `run_progress.json` the job's; never left while the run works (lines skipped)."""
    box: dict = {}

    def work() -> None:
        try:
            box["rc"] = int(runner(argv))
        except BaseException as exc:  # noqa: BLE001 - the run's failure (an argparse exit too), said in the status
            box["exc"] = exc

    thread, seen = threading.Thread(target=work, daemon=True), None
    thread.start()
    while thread.is_alive():
        thread.join(POLL_S)
        p = read_json(run_dir / "run_progress.json")
        if p.get("status") == "running" and (now := (p.get("stage"), len(p.get("done") or []))) != seen:
            seen, share = now, now[1] / max(1, int(p.get("of") or 1))
            try:
                status.write("running", PROGRESS["running"] + share * (RUN_END - PROGRESS["running"]), stage=now[0])
            except OSError as exc:  # a full disk, a reader holding status.json: this line only
                log.warning("status.json not written: %s", exc)
    if "exc" in box:
        raise JobFailed("run_failed", "Không chạy được phân tích trận.", f"{type(box['exc']).__name__}: {box['exc']}")
    return box["rc"]


def outputs(job_dir: Path) -> dict:
    run = job_dir / "run"

    def rel(p: Path) -> str | None:
        return p.relative_to(job_dir).as_posix() if p.is_file() else None

    clips = read_json(run / "share" / "index.json").get("clips") or []  # the app's list: never an older choice's file
    return {"report_html": rel(run / "report.html"), "report_pdf": rel(run / "report.pdf"),
            "game_state": rel(run / "game_state.json"), "source": rel(job_dir / "source.mp4"),
            "package": rel(job_dir / "package.zip"),
            "film": rel(run / "xem_ca_tran.mp4"), "clips": rel(run / "clips" / "index.json"),
            "share": [p for p in (rel(run / str(c.get("file", ""))) for c in clips) if p]}  # fmt: skip


def run_job(job_dir: str | Path, runner: Callable[[list[str]], int] | None = None) -> dict:
    """The final status (`DIR/status.json`); another live `pba job` on DIR (`job.lock`): its status, untouched."""
    job_dir = Path(job_dir)
    status, lock = Status(job_dir), job_dir / "job.lock"
    if status.doc.get("state") == "done" or busy(read_json(lock)):
        return status.doc
    try:
        replace_json({"pid": os.getpid(), "started": datetime.now().astimezone().isoformat(timespec="seconds")}, lock)
        return steps(job_dir, runner, status)
    finally:
        lock.unlink(missing_ok=True)


def steps(job_dir: Path, runner, status: Status) -> dict:
    from .ingest import as_config
    from .report.printpdf import print_report

    try:
        if not status.doc:
            status.write("queued")
        job = read_job(job_dir)
        cfg = as_config(job["config"])
        doc = ingest_step(job_dir, job, cfg, status)
        court = court_step(job_dir, job, cfg, doc, status)
        if court is None:
            return status.doc
        run_step(job_dir, job, court, runner, status)
        status.write("printing")
        try:
            print_report(job_dir / "run")
        except Exception as exc:  # noqa: BLE001 - no browser, a full disk: the job says so and resumes here
            raise JobFailed("print_failed", f"Không in được báo cáo PDF: {exc}") from exc  # PrintError: Vietnamese
        replace_json(outputs(job_dir), job_dir / "outputs.json")
        return status.write("done")
    except JobFailed as exc:
        return status.write("failed", message=exc.message, error={"code": exc.code, "message": exc.detail})
    except KeyboardInterrupt:  # Ctrl+C: the console's run stops with it; status.json must not say running forever
        status.write("failed", message=MESSAGES["stopped"], error={"code": "internal", "message": MESSAGES["stopped"]})
        raise
    except Exception as exc:  # noqa: BLE001 - the job's own fault: said, logged, never a traceback for the coach
        log.exception("job %s", job_dir)
        say = f"Lỗi nội bộ: {type(exc).__name__}: {exc}"
        return status.write("failed", message=say, error={"code": "internal", "message": say})
