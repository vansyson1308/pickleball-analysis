"""WP9 tests (`pickleball_analysis/queue.py` + `pba app` queue integration):
- 5 jobs with fake runner: all complete (except 1 made to fail), never > workers running,
  strict FIFO start order, failing job does not block others, restart in the middle resumes.
- `app.workers: auto` and `gpu_slots_for` read the last `bench.json`.
- `gpu_detect_lock` serializes per-GPU detection via filelock.
"""

from __future__ import annotations

import http.client
import json
import threading
import time
from pathlib import Path

from pickleball_analysis.app.server import make_app
from pickleball_analysis.queue import JobQueue, gpu_detect_lock, gpu_slots_for, resolve_workers


class FakeProc:
    def __init__(self, job_id: str, exit_code: int = 0, duration_s: float = 0.08, on_start=None, on_end=None) -> None:
        self.job_id = job_id
        self.pid = None
        self._rc: int | None = None
        self._exit_code = exit_code
        self._done = threading.Event()
        self._on_end = on_end
        if on_start:
            on_start(job_id)

        def _work() -> None:
            time.sleep(duration_s)
            self._rc = self._exit_code
            self._done.set()
            if self._on_end:
                self._on_end(job_id)

        threading.Thread(target=_work, daemon=True).start()

    def poll(self) -> int | None:
        return self._rc


def _wait_until(pred, timeout: float = 8.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(0.02)
    return False


def _req(port: int, token: str, method: str, path: str, body=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    h = {"Host": f"127.0.0.1:{port}", "X-PBA-Token": token}
    c.request(method, path, body=None if body is None else json.dumps(body).encode(), headers=h)
    r = c.getresponse()
    out = r.status, r.read()
    c.close()
    return out


def test_five_jobs_fifo_bounded_workers_failure_and_restart(tmp_path):
    """WP9 exit: 5 jobs through fake runner — workers cap, strict FIFO, 1 failure doesn't block, restart resumes."""
    lib = tmp_path / "tran"
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"\0")

    started_order: list[str] = []
    active_lock = threading.Lock()
    active_now = 0
    max_active = 0
    j3_started = threading.Event()
    gate_j3 = threading.Event()

    def make_runner(phase: int):
        def runner(argv: list[str]):
            out_dir = Path(argv[argv.index("--out") + 1])
            mid = out_dir.name

            def on_start(jid: str) -> None:
                nonlocal active_now, max_active
                with active_lock:
                    started_order.append(jid)
                    active_now += 1
                    max_active = max(max_active, active_now)

            def on_end(jid: str) -> None:
                nonlocal active_now
                with active_lock:
                    active_now = max(0, active_now - 1)
                if jid != "j2":
                    (out_dir / "run_summary.json").write_text(
                        json.dumps({"status": "done", "video": str(video), "total_s": 1.0, "video_s": 10.0}),
                        encoding="utf-8",
                    )

            if phase == 1 and mid == "j3":
                # Keep j3 running until we simulate app restart in the middle.
                on_start(mid)
                j3_started.set()

                class StuckProc:
                    pid = None

                    def poll(self):
                        return None if not gate_j3.is_set() else 0

                return StuckProc()

            rc = 1 if mid == "j2" else 0
            return FakeProc(mid, exit_code=rc, duration_s=0.06, on_start=on_start, on_end=on_end)

        return runner

    # Phase 1: submit 5 jobs while workers=1; app accepts all 5 immediately.
    srv1, _ = make_app(lib, port=0, token="tok1", runner=make_runner(1), workers=1)
    port1 = srv1.server_address[1]
    t1 = threading.Thread(target=srv1.serve_forever, daemon=True)
    t1.start()
    try:
        for i in range(1, 6):
            st, _ = _req(port1, "tok1", "POST", "/api/run", {"id": f"j{i}", "video": str(video)})
            assert st == 202
        # While j1 runs, later jobs are visible as queued.
        st, raw = _req(port1, "tok1", "GET", "/api/matches")
        assert st == 200
        rows = {m["id"]: m["status"] for m in json.loads(raw)["matches"]}
        assert rows["j5"] == "queued"

        # Wait until j1 finished, j2 failed without holding up j3, and j3 started.
        assert j3_started.wait(timeout=5.0), f"j3 never started; started={started_order}"
        assert started_order == ["j1", "j2", "j3"]
        assert max_active == 1
    finally:
        # Simulate app restart in the middle while j3 is running and j4, j5 are queued!
        srv1.shutdown()
        srv1.server_close()
        with active_lock:
            active_now = 0

    # Phase 2: restart app on the same library — j3 (re-queued), j4, j5 must resume FIFO and finish!
    srv2, _ = make_app(lib, port=0, token="tok2", runner=make_runner(2), workers=1)
    port2 = srv2.server_address[1]
    t2 = threading.Thread(target=srv2.serve_forever, daemon=True)
    t2.start()
    try:

        def all_finished() -> bool:
            st, raw = _req(port2, "tok2", "GET", "/api/matches")
            if st != 200:
                return False
            by = {m["id"]: m["status"] for m in json.loads(raw)["matches"]}
            return (
                by.get("j1") == "done"
                and by.get("j2") == "failed"
                and all(by.get(f"j{k}") == "done" for k in (3, 4, 5))
            )

        assert _wait_until(all_finished, timeout=8.0)
        assert max_active == 1
        # Strict FIFO across both phases: j1 -> j2 (fail) -> j3 (interrupted) -> j3 (resumed) -> j4 -> j5
        assert started_order == ["j1", "j2", "j3", "j3", "j4", "j5"]
    finally:
        gate_j3.set()
        srv2.shutdown()
        srv2.server_close()


def test_workers_two_and_runner_exception_does_not_block(tmp_path):
    """With workers=2, up to 2 jobs run concurrently (never > 2), and a runner raising on start does not block."""
    lib = tmp_path / "tran"
    started: list[str] = []
    lock = threading.Lock()
    active = 0
    peak = 0

    def runner(argv: list[str], _log):
        nonlocal active, peak
        jid = argv[0]
        with lock:
            started.append(jid)
        if jid == "j2":
            raise OSError("boom on start")

        def on_start(_):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)

        def on_end(_):
            nonlocal active
            with lock:
                active = max(0, active - 1)

        return FakeProc(jid, exit_code=0, duration_s=0.1, on_start=on_start, on_end=on_end)

    q = JobQueue(lib, runner, workers=2, poll_s=0.02)
    try:
        for i in range(1, 6):
            q.enqueue(f"j{i}", [f"j{i}"])
        assert _wait_until(lambda: all(q.status(f"j{i}") in ("done", "failed") for i in range(1, 6)))
        assert started == ["j1", "j2", "j3", "j4", "j5"]
        assert peak == 2
        assert q.status("j2") == "failed"
        assert all(q.status(f"j{i}") == "done" for i in (1, 3, 4, 5))
    finally:
        q.close()


def test_auto_workers_and_gpu_detect_lock(tmp_path):
    """`workers: auto` and `gpu_slots_for` read bench.json; `gpu_detect_lock` enforces per-GPU slot count."""
    assert resolve_workers("auto", tmp_path, bench_doc=None) == 1
    assert gpu_slots_for(tmp_path, bench_doc={"streams": 2, "product_fps": 20.0, "aggregate_fps": 19.5}) == 1
    assert resolve_workers("auto", tmp_path, bench_doc={"streams": 2, "product_fps": 20.0, "aggregate_fps": 31.0}) == 2

    # Verify filelock serializes GPU detection when slots=1
    lock_dir = tmp_path / "locks"
    in_cs = 0
    max_cs = 0
    m = threading.Lock()

    def worker(slots: int) -> None:
        nonlocal in_cs, max_cs
        with gpu_detect_lock(device="cuda:0", slots=slots, lock_dir=lock_dir, timeout=5.0):
            with m:
                in_cs += 1
                max_cs = max(max_cs, in_cs)
            time.sleep(0.08)
            with m:
                in_cs -= 1

    threads = [threading.Thread(target=worker, args=(1,)) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert max_cs == 1

    # CPU bypasses lock (returns None)
    with gpu_detect_lock(device="cpu", slots=1, lock_dir=lock_dir) as slot:
        assert slot is None
