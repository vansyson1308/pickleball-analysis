"""`pba run`'s orchestration (SPEC v2.24–v2.25, Answer 90): the stages in order with their keys (`stages`), the summary,
`run_progress.json`, the keep-awake. It lives outside the tables' code digest (`stages.code_digest`), so a change here —
progress, packaging — never remakes a match's tables; what makes an output is in `stages` and the modules it calls.
The stage helpers are looked up on `stages` at run time (`S.camera`, `S.steps`, …)."""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime
from pathlib import Path

from . import stages as S

PROGRESS = "run_progress.json"  # SPEC v2.24: where the run is (`Progress`)


class ForeignOutput(ValueError):
    """--out holds detections the run cannot reuse: of another video (the folder is left as it is), or of this video
    with other detection inputs (`same_video`: this match's failure, written in its progress)."""

    def __init__(self, message: str, same_video: bool = False) -> None:
        super().__init__(message)
        self.same_video = same_video


class Progress:
    """`run_progress.json` (SPEC v2.24), replaced atomically at every stage's start and end: {"version", "status"
    (running / done / failed / needs_court), "stage", "index", "of", "done" (the stages finished or reused),
    "started" (ISO time with its offset), "elapsed_s", "message", "pid" (the run's process, so the app tells a run
    that died from one that works; Answer 89)} — what `pba app` shows while the run works."""

    TRIES = 10  # Windows refuses the replace while a reader holds the file: ~2 s of retries, then the line is skipped

    def __init__(self, out: Path, of: int = 0) -> None:
        self.path, self.of, self.done, self.stage, self.index = out / PROGRESS, of, [], None, None
        self.live = False  # the run's config has loaded: from then on a failure is this folder's
        self.started, self.t0 = datetime.now().astimezone().isoformat(timespec="seconds"), time.perf_counter()

    def write(self, status: str, stage: str | None = None, index: int | None = None, message: str | None = None):
        """Never raises: a file the app holds past the retries, or a full disk, costs one progress line, not the run."""
        from . import __version__

        self.stage, self.index = stage, index
        doc = {"version": __version__, "status": status, "stage": stage, "index": index, "of": self.of,
               "done": list(self.done), "started": self.started, "elapsed_s": round(time.perf_counter() - self.t0, 1),
               "message": message, "pid": os.getpid()}  # fmt: skip
        tmp = self.path.with_name(self.path.name + ".tmp")
        for _ in range(self.TRIES):
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, self.path)  # a reader never sees half a file
                return
            except OSError:
                time.sleep(0.2)
        logging.getLogger(__name__).warning("%s not written (status %s)", self.path, status)


def run_job(job: S.Job, plan: list | None = None) -> int:
    """`pba run`: 0 when every stage is done and the checks pass, 1 when they fail, NEEDS_CALIBRATION when the court
    did not lock (the message printed); an error leaves the summary's status "failed" and is raised. `plan`: the
    stages (tests), else `stages.steps`. While it runs the PC does not sleep (`awake.keep_awake`, released on every
    way out) and `run_progress.json` says where it is — "failed" with the error on any way out but a refused folder."""
    from .awake import keep_awake

    progress = Progress(job.out)
    with keep_awake():
        try:
            return _run_job(job, plan, progress)
        except BaseException as exc:
            other = isinstance(exc, ForeignOutput) and not exc.same_video  # another match's folder: not ours to mark
            if progress.live and job.out.is_dir() and not other:  # a mistyped --config marks nothing, makes nothing
                progress.write("failed", progress.stage, progress.index, f"{type(exc).__name__}: {exc}"[:500])
            raise


def _run_job(job: S.Job, plan: list | None, progress: Progress) -> int:
    from . import __version__
    from .config import load_config
    from .io.reader import probe
    from .io.writers import write_json
    from .report.html import report_config

    started = time.perf_counter()
    cfg = report_config(load_config(job.config))  # a mistyped target refuses the run before 2 h of detection
    progress.live = True
    old, run = S.read_json(job.out / S.SUMMARY), S.read_json(job.out / "run.json")
    cam = S.camera(job, cfg, run)
    keys = S.stage_keys(job, cfg, cam, run)
    done, seconds = dict(old.get("keys", {})), dict(old.get("stages", {}))
    if (job.out / S.OUTPUT["analyze"]).exists() and done.get("analyze") != keys["analyze"]:
        why = (
            "của video khác hoặc cài đặt nhận diện khác"
            if done.get("analyze")
            else "từ một lệnh khác (không có run_summary.json)"
        )
        raise ForeignOutput(f"{job.out} đã có phần phát hiện {why}: chọn --out mới, hoặc xoá {S.OUTPUT['analyze']} "
                            "trong đó để nhận diện lại", old.get("video") == str(Path(job.video).resolve()))  # fmt: skip
    job.out.mkdir(parents=True, exist_ok=True)
    summary = {"version": __version__, "video": str(Path(job.video).resolve()), "stages": seconds, "total_s": 0.0,
               "video_s": round(probe(job.video).duration_s, 1), "status": "running", "this_run_s": 0.0,
               "profile": cfg.detect.get("profile"), "keys": done, "reused": []}  # fmt: skip

    def save(status: str) -> None:
        summary.update(status=status, total_s=round(sum(seconds.values()), 1),
                       this_run_s=round(time.perf_counter() - started, 1))  # fmt: skip
        write_json(summary, job.out / S.SUMMARY)

    stages = plan if plan is not None else S.steps(job, cfg, cam)
    progress.of = len(stages)
    save("running")  # from the start: the app's library shows the run and its video
    ran: set[str] = set()
    for index, (name, step) in enumerate(stages, start=1):
        progress.write("running", name, index)
        if done.get(name) == keys[name] and S.made(job.out, name):
            if not (name == "tables" and "analyze" in ran):  # the tables analyze has just made are no reuse
                summary["reused"].append(name)
                print(f"run: {name} reused")
        else:
            done.pop(name, None)  # until it has run to its end
            seconds.pop(name, None)
            t0, wall = time.perf_counter(), time.time()
            try:
                step()
            except BaseException:
                if name == "analyze" and S.detected(job.out, wall):  # the detections are whole: never made again
                    done["analyze"] = keys["analyze"]
                save("failed")
                raise  # run_job writes "failed" in the progress
            ran.add(name)
            seconds[name] = round(time.perf_counter() - t0, 1)
            done[name] = keys[name]
            for later in S.downstream(name):  # made again: what reads it is made again too
                done.pop(later, None)
                seconds.pop(later, None)
            if name == "analyze":  # its tables were made on this run's inputs
                done["tables"] = keys["tables"]
            print(f"run: {name} {seconds[name]:.0f} s")
            save("running")
        progress.done.append(name)
        progress.write("running", name, index)
        if name == "tables" and S.calibration_failed(job.out):
            save("needs_calibration")
            progress.write("needs_court", name, index, S.needs_points(job))
            print(S.needs_points(job))
            return S.NEEDS_CALIBRATION
    passed = bool(S.read_json(job.out / "qc.json").get("passed"))
    summary["qc_passed"] = passed
    save("done")
    progress.write("done", None, len(stages))
    print(f"run: done; stages {summary['total_s']:.0f} s for {summary['video_s']:.0f} s of video, this run "
          f"{summary['this_run_s']:.0f} s -> {job.out / 'report.html'}")  # fmt: skip
    return 0 if passed else 1
