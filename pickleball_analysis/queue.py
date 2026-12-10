"""Job queue and GPU detection lock for `pba app` and `pba run` (SPEC v2.30, WP9).

- Persistent FIFO queue in `<library>/.pba_queue.json`: accepts new jobs while one runs,
  starts queued jobs strictly in FIFO order, caps concurrency at `app.workers` (default 1;
  `"auto"` reads the last `pba bench` `--streams` result).
- Failing jobs never hold up subsequent queued jobs.
- On restart (`resume()`), any interrupted/dead `running` jobs (unless already `done` on disk)
  and all `queued` jobs resume in their original FIFO order.
- Per-GPU file lock (`gpu_detect_lock`) serializes detection across processes (1 slot per GPU
  unless the last bench proves `--streams > 1` raises `aggregate_fps > product_fps`).
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import threading
import time
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

from filelock import FileLock, Timeout

from .registry import cache_dir, find_last_bench

QUEUE_FILE = ".pba_queue.json"
LOG = logging.getLogger("pba.queue")


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _read_json(path: Path) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def _pid_alive(pid: Any, started: Any) -> bool:
    if pid is None:
        return False
    try:
        import psutil

        born = psutil.Process(int(pid)).create_time()
    except ImportError:
        return False
    except Exception:
        return False
    try:
        t0 = datetime.fromisoformat(str(started)).timestamp() if started else None
    except ValueError:
        t0 = None
    return t0 is None or born <= t0 + 5


def gpu_slots_for(library: Path | None = None, bench_doc: dict[str, Any] | None = None) -> int:
    """How many concurrent GPU detections this machine's last `pba bench` justifies (default 1)."""
    doc = bench_doc if bench_doc is not None else find_last_bench(library)
    if not isinstance(doc, dict):
        return 1
    try:
        streams = int(doc.get("streams") or 1)
        prod = float(doc.get("product_fps") or 0.0)
        agg = float(doc.get("aggregate_fps") or 0.0)
    except (TypeError, ValueError):
        return 1
    if streams > 1 and prod > 0 and agg > prod:
        return streams
    return 1


def resolve_workers(
    spec: int | str | None, library: Path | None = None, bench_doc: dict[str, Any] | None = None
) -> int:
    """Resolve `app.workers` (`1` | positive int | `'auto'` reading the last bench)."""
    if spec is None:
        return 1
    if isinstance(spec, str) and spec.strip().lower() == "auto":
        return gpu_slots_for(library, bench_doc)
    try:
        return max(1, int(spec))
    except (TypeError, ValueError):
        return 1


@contextlib.contextmanager
def gpu_detect_lock(
    device: str = "auto",
    slots: int | None = None,
    lock_dir: Path | None = None,
    timeout: float = 7200.0,
    library: Path | None = None,
) -> Iterator[int | None]:
    """Serialize GPU detection across processes via `filelock.FileLock`.

    Yields the acquired slot index (`0..n-1`), or `None` when running on CPU (no lock needed).
    """
    if str(device).strip().lower() == "cpu":
        yield None
        return
    n = max(1, int(slots)) if slots is not None else gpu_slots_for(library)
    base = Path(lock_dir) if lock_dir is not None else (cache_dir() / "locks")
    base.mkdir(parents=True, exist_ok=True)
    if n == 1:
        lock = FileLock(str(base / "gpu_detect_0.lock"), timeout=timeout)
        with lock:
            yield 0
        return
    deadline = time.monotonic() + float(timeout)
    locks = [FileLock(str(base / f"gpu_detect_{i}.lock")) for i in range(n)]
    acquired: tuple[int, FileLock] | None = None
    while acquired is None:
        for i, lk in enumerate(locks):
            try:
                lk.acquire(timeout=0.0)
                acquired = (i, lk)
                break
            except Timeout:
                continue
        if acquired is None:
            if time.monotonic() >= deadline:
                raise Timeout(str(base / "gpu_detect_0.lock"))
            time.sleep(0.05)
    idx, lk = acquired
    try:
        yield idx
    finally:
        lk.release()


class JobQueue:
    """Persistent FIFO job queue with bounded concurrency and restart recovery."""

    def __init__(
        self,
        library: Path,
        runner: Callable[[list[str], Path | None], Any],
        workers: int | str = 1,
        poll_s: float = 0.05,
        bench_doc: dict[str, Any] | None = None,
    ) -> None:
        self.library = Path(library).resolve()
        self.library.mkdir(parents=True, exist_ok=True)
        self.path = self.library / QUEUE_FILE
        self.runner = runner
        self.max_workers = resolve_workers(workers, self.library, bench_doc=bench_doc)
        self.poll_s = float(poll_s)
        self.procs: dict[str, Any] = {}
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._items: list[dict[str, Any]] = []
        self._load()
        self._thread = threading.Thread(target=self._loop, name="pba-queue", daemon=True)
        self._thread.start()

    def _load(self) -> None:
        doc = _read_json(self.path)
        items = doc.get("items")
        if isinstance(items, list):
            self._items = [
                dict(x) for x in items if isinstance(x, dict) and x.get("id") and isinstance(x.get("argv"), list)
            ]

    def _save_locked(self) -> None:
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"items": self._items}, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._wake.wait(self.poll_s)
            self._wake.clear()
            if self._stop.is_set():
                break
            try:
                self.tick()
            except Exception:
                LOG.exception("queue tick failed")

    def close(self) -> None:
        self._stop.set()
        self._wake.set()
        self._thread.join(timeout=2.0)

    def _reap_locked(self) -> bool:
        changed = False
        for item in self._items:
            if item.get("status") != "running":
                continue
            mid = item["id"]
            proc = self.procs.get(mid)
            if proc is not None:
                rc = proc.poll()
                if rc is not None:
                    self.procs.pop(mid, None)
                    item["status"] = "done" if rc == 0 else "failed"
                    if rc != 0:
                        item["error"] = f"exit {rc}"
                    changed = True
            else:
                if not _pid_alive(item.get("pid"), item.get("started")):
                    summary = _read_json(self.library / mid / "run_summary.json")
                    item["status"] = "done" if summary.get("status") == "done" else "failed"
                    changed = True
        return changed

    def _start_item_locked(self, item: dict[str, Any]) -> bool:
        mid = item["id"]
        log = Path(item["log"]) if item.get("log") else None
        try:
            proc = self.runner(list(item["argv"]), log)
        except Exception as exc:
            item["status"] = "failed"
            item["error"] = str(exc)
            LOG.exception("failed to start queued job %s", mid)
            return False
        self.procs[mid] = proc
        item["status"] = "running"
        item["error"] = None
        item["pid"] = getattr(proc, "pid", None)
        item["started"] = _now_iso()
        return True

    def _dispatch_locked(self) -> bool:
        changed = self._reap_locked()
        active = sum(1 for x in self._items if x.get("status") == "running")
        while active < self.max_workers:
            nxt = next((x for x in self._items if x.get("status") == "queued"), None)
            if nxt is None:
                break
            changed = True
            if self._start_item_locked(nxt):
                active += 1
        if changed:
            self._save_locked()
        return changed

    def tick(self) -> None:
        with self._lock:
            self._dispatch_locked()

    def resume(self) -> None:
        """Recover after an app restart: re-queue any interrupted jobs in FIFO order and dispatch."""
        with self._lock:
            changed = False
            for item in self._items:
                if item.get("status") != "running":
                    continue
                mid = item["id"]
                if mid in self.procs and self.procs[mid].poll() is None:
                    continue
                if _pid_alive(item.get("pid"), item.get("started")):
                    continue
                summary = _read_json(self.library / mid / "run_summary.json")
                if summary.get("status") == "done":
                    item["status"] = "done"
                else:
                    item["status"] = "queued"
                    item["pid"] = None
                    item["started"] = None
                changed = True
            if self._dispatch_locked() or changed:
                self._save_locked()
        self._wake.set()

    def enqueue(self, job_id: str, argv: list[str], log: Path | None = None) -> str:
        """Add `job_id` to the FIFO queue; starts immediately if a worker slot is free."""
        with self._lock:
            self._reap_locked()
            for item in self._items:
                if item["id"] == job_id and item["status"] in ("queued", "running"):
                    raise RuntimeError("Trận này đang chạy hoặc đang chờ.")
            self._items = [x for x in self._items if x["id"] != job_id]
            entry: dict[str, Any] = {
                "id": job_id,
                "argv": list(argv),
                "log": str(log) if log else None,
                "status": "queued",
                "error": None,
                "pid": None,
                "started": None,
            }
            self._items.append(entry)
            self._dispatch_locked()
            self._save_locked()
            st = str(entry["status"])
        self._wake.set()
        return st

    def status(self, job_id: str) -> str | None:
        with self._lock:
            self._dispatch_locked()
            for item in self._items:
                if item["id"] == job_id:
                    return str(item["status"])
            return None

    def is_active(self, job_id: str) -> bool:
        return self.status(job_id) in ("queued", "running")

    def queued_ids(self) -> list[str]:
        with self._lock:
            self._dispatch_locked()
            return [x["id"] for x in self._items if x["status"] == "queued"]

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            self._dispatch_locked()
            return [dict(x) for x in self._items]


__all__ = ["QUEUE_FILE", "JobQueue", "gpu_detect_lock", "gpu_slots_for", "resolve_workers"]
