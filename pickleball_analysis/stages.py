"""`pba run` (SPEC v2.22, DECISIONS D36): a customer's video to the page and the film in one command.

The stages, in order: analyze (the detections, and the tables made with them) → tables (the tables again from the saved
detections, only when the camera, the roster, the analysis config or the code changed since, e.g. a re-run with the
court's points) → pose --technique → reanalyze → keyframes → clips → reel → report → qc → share (the vertical clips,
SPEC v2.23; last, so the page never waits on them). Each stage's seconds go to
DIR/run_summary.json with a digest of the inputs it ran on (`keys`): a re-run repeats a stage only when its inputs or a
stage it reads changed, or its output is gone, so a video's detections are never made twice (a folder holding another
run's detections is refused, never overwritten). When the court calibration does not lock, the run stops once the
tables are made, with exit code 3 and one Vietnamese message naming the next step.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

SUMMARY = "run_summary.json"
PROGRESS = "run_progress.json"  # SPEC v2.24: where the run is (`Progress`)
NEEDS_CALIBRATION = 3  # the exit code of a run stopped for the court's points
DETECTION = ("video", "detect", "court", "calib", "persons", "objects", "appearance")  # the config the detections read
AFTER = ("report", "label", "overlay", "share", "app")  # the config only the report, the labelling tool, the overlay
# clips, the vertical clips and the app read (qc's bounds are the KPIs' too)
SAMPLE = 4 << 20  # the bytes read at each end of the video for its digest (its size is in it too)
OUTPUT = {"analyze": "detections.jsonl.gz", "tables": "rallies.parquet", "pose": "pose.parquet",
          "reanalyze": "technique.parquet", "keyframes": "keyframes", "clips": "clips/index.json",
          "reel": "xem_ca_tran.json", "report": "report.html", "qc": "qc.json", "share": "share/index.json"}  # fmt: skip
STAGE_CODE = {
    "clips": ("report/clips.py", "report/overlay.py"),
    "reel": ("report/reel.py",),
    "share": ("report/share.py",),
    "report": (
        "report/__init__.py",
        "report/html.py",
        "report/sections.py",
        "report/sections_maps.py",
        "report/trends.py",
        "report/player.py",
        "report/player.js",
        "report/player.css",
    ),
}  # fmt: skip  (the tables' code: every other file, a new one too)
NEEDS = {"tables": ("analyze",), "pose": ("tables",), "reanalyze": ("pose",), "keyframes": ("reanalyze",),
         "clips": ("reanalyze",), "reel": ("clips",), "share": ("clips",), "report": ("reel", "keyframes"),
         "qc": ("reanalyze",)}  # fmt: skip


@dataclass(frozen=True)
class Job:
    """`pba run`'s arguments."""

    video: Path
    out: Path
    config: str | None = None
    roster: str | None = None
    points: str | None = None
    calib: str | None = None
    device: str = "auto"


def digest(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def video_digest(path: Path) -> str:
    """The video's size and its first and last SAMPLE bytes (reading the whole file would take as long as a copy)."""
    size = path.stat().st_size
    h = hashlib.sha256(str(size).encode("ascii"))
    with path.open("rb") as f:
        h.update(f.read(SAMPLE))
        f.seek(max(0, size - SAMPLE))
        h.update(f.read(SAMPLE))
    return h.hexdigest()


def code_digest(cfg, stage: str = "tables") -> str:
    """The code a stage runs (line ends read as "\\n": a checkout's CRLF is no change): the clips', the reel's and the
    report's own modules (STAGE_CODE); the tables' every other file of the package (identity flags and the review page
    in report/ too) with its model files and the contact scorer's model wherever it is. The command line, the app,
    the machine check, the keep-awake, the package's root `__init__` (its version: a release alone remakes nothing),
    the desktop GUI and the labelling tool make no output here. An update makes its stage, and those reading it,
    again."""
    from .events import scorer

    root, h = Path(__file__).parent, hashlib.sha256()
    files = {}
    for q in root.rglob("*"):
        rel = q.relative_to(root)
        outside = {"__pycache__", "gui", "label", "app"} & set(rel.parts)
        if q.suffix in (".py", ".html", ".js", ".css", ".json") and not outside:
            files[rel.as_posix()] = q
    for name in ("cli.py", "doctor.py", "awake.py", "__init__.py"):
        files.pop(name, None)
    owned = {f for fs in STAGE_CODE.values() for f in fs}
    if stage in STAGE_CODE:
        named = [(f, files[f]) for f in STAGE_CODE[stage]]
    else:
        named = [(f, p) for f, p in sorted(files.items()) if f not in owned]
        model = Path(cfg.scorer.model) if cfg.get("scorer", {}).get("model") else None
        model = model if model is None or model.is_absolute() else Path(scorer.__file__).resolve().parent / model
        named += [("scorer.model", model)] if model is not None and model.is_file() else []
    for name, p in named:
        h.update(name.encode("utf-8") + b"\0" + p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


def stage_keys(job: Job, cfg, cam, run: dict) -> dict[str, str]:
    """Each stage's inputs: its own (the video and the detection config; the analysis config, the code, the camera, the
    roster and the corrections the tables are made with; the clips', the reel's and the report's own code, the
    overlay's, the report's and the checks' config) and the keys of the stages it reads."""
    from .io.roster import roster_dict

    plain = json.loads(json.dumps(cfg, default=str))
    analysis = {k: v for k, v in plain.items() if k not in AFTER}
    camera_used = cam.to_dict() if cam is not None else run.get("manual_camera")  # reanalyze's own fallback
    roster = match_meta(job, cfg, run).roster  # --roster, else the run's
    made_with = (camera_used, roster_dict(roster) if roster is not None else None, run.get("corrections") or [])
    own = {"analyze": (video_digest(job.video), {s: plain.get(s) for s in DETECTION}),
           "tables": (analysis, code_digest(cfg), *made_with), "clips": (code_digest(cfg, "clips"), plain.get("overlay")),
           "reel": (code_digest(cfg, "reel"),), "share": (plain.get("share"), code_digest(cfg, "share")),
           "report": (plain.get("report"), code_digest(cfg, "report")),
           "qc": (plain.get("qc"),)}  # fmt: skip
    k: dict[str, str] = {}
    for name in OUTPUT:
        k[name] = digest(name, *(k[d] for d in NEEDS.get(name, ())), *own.get(name, ()))
    return k


def downstream(name: str) -> set[str]:
    """The stages that read `name`'s output, directly or through others."""
    found = {s for s, needs in NEEDS.items() if name in needs}
    return found.union(*(downstream(s) for s in found))


def needs_points(job: Job) -> str:
    """The stop's message (Vietnamese): what to do, and the next command with this run's own arguments."""
    again = f'pba run "{job.video}" --out "{job.out}" --points points.json'
    again += "".join(f' --{k} "{v}"' for k, v in (("roster", job.roster), ("config", job.config)) if v)
    return (f"Chưa khóa được sân: phần mềm chưa tự nhận ra các vạch sân trong video. Phần phát hiện đã lưu, lần chạy "
            f'sau không phải làm lại. Bước tiếp: chạy pba review "{job.out}", mở mục "0. Sân", bấm các điểm của sân, '
            f"lưu points.json, rồi chạy: {again}")  # fmt: skip


def match_meta(job: Job, cfg, run: dict | None):
    """The match format from the config (as `pba analyze`), the roster from --roster, else the run's."""
    from .io.roster import load_roster, parse_meta
    from .pipeline import with_config_format
    from .types import MatchMeta

    meta = parse_meta(run.get("match_meta", {})) if run else MatchMeta(mode="doubles")
    if job.roster:
        meta.roster = load_roster(job.roster)
    return with_config_format(meta, cfg)


def camera(job: Job, cfg, run: dict):
    """The camera from --points / --calib (solved once per run), else None (the run's own manual camera, if any)."""
    from .calib.review import camera_for_replay
    from .io.reader import probe

    if not (job.points or job.calib):
        return None
    info = None if run.get("image_size") else probe(job.video)
    size = tuple(int(v) for v in run["image_size"]) if info is None else (info.width, info.height)
    return camera_for_replay(job.points, job.calib, size, cfg)


def analyze(job: Job, cfg, cam) -> None:
    from .pipeline import analyze_video

    analyze_video(job.video, job.out, cfg, match_meta(job, cfg, None), device=job.device, camera=cam)


def tables(job: Job, cfg, cam) -> None:
    from .pipeline import reanalyze_dir

    reanalyze_dir(job.out, cfg, match_meta(job, cfg, read_json(job.out / "run.json")), camera=cam)


def technique_pose(out: Path, video: str, cfg, device: str, hw: bool = False, fresh: bool = False):
    """`pba pose --technique` (SPEC 5.8): only the technique's frames not posed yet, tagged so the event code never
    reads them; `fresh` poses them all again (the technique's earlier rows dropped: tables made again may name other
    players at those frames). Returns the whole pose table and run.json's record of it (both written by the caller)."""
    from .detect.device import resolve_device
    from .detect.pose import player_boxes, run_pose
    from .io.detections import DETECTIONS_FILE, load_detections
    from .io.writers import read_table
    from .technique.checks import TECH_SOURCE, technique_targets

    run = read_json(out / "run.json")
    stream = sorted(load_detections(out / DETECTIONS_FILE), key=lambda fd: fd.frame)
    size, fps = tuple(int(v) for v in run["image_size"]), float(run["fps_source"])
    ball, players, old, events = (read_table(out, t) for t in ("ball", "players", "pose", "events"))
    if fresh:
        old = old[~old.source.astype(str).str.endswith(TECH_SOURCE)].reset_index(drop=True)
    want = technique_targets(read_table(out, "shots"), players, events[events.type == "bounce"], fps, cfg)
    want = want.merge(player_boxes(players, stream, cfg), on=["frame", "player_id"])
    have = pd.MultiIndex.from_frame(old[["frame", "player_id"]])
    want = want[~pd.MultiIndex.from_frame(want[["frame", "player_id"]]).isin(have)].reset_index(drop=True)
    new, seconds, backend, targets = run_pose(video, ball, players, stream, fps, size, cfg, resolve_device(device),
                                              hw=hw, targets=want, tag=TECH_SOURCE)  # fmt: skip
    record = dict(pose_technique_seconds=round(seconds, 1), pose_technique_rows=len(new),
                  pose_technique_targets=targets, pose_technique_video_backend=backend)  # fmt: skip
    return pd.concat([old, new], ignore_index=True), record


def pose(job: Job, cfg) -> None:
    from .io.writers import write_json, write_table

    table, record = technique_pose(job.out, str(job.video), cfg, job.device, fresh=True)
    write_table(table, "pose", job.out)
    write_json({**read_json(job.out / "run.json"), **record}, job.out / "run.json")


def reanalyze(job: Job, cfg) -> None:
    from .pipeline import reanalyze_dir

    reanalyze_dir(job.out, cfg, match_meta(job, cfg, read_json(job.out / "run.json")))


def keyframes(job: Job, cfg) -> None:
    from .io.writers import read_table, write_table
    from .technique.keyframes import write_keyframes

    run = read_json(job.out / "run.json")
    found = {name: read_table(job.out, name) for name in ("technique", "shots", "pose", "players")}
    size, fps = tuple(int(v) for v in run["image_size"]), float(run["fps_source"])
    technique, _, _ = write_keyframes(str(job.video), found, job.out, size, fps, cfg)
    write_table(technique, "technique", job.out)  # keyframe_path of the shots whose keyframe was written


def steps(job: Job, cfg, cam) -> list[tuple[str, Callable[[], object]]]:
    from .checks import run_checks
    from .report import write_clips, write_report
    from .report.reel import write_reel
    from .report.share import write_share

    return [("analyze", lambda: analyze(job, cfg, cam)), ("tables", lambda: tables(job, cfg, cam)),
            ("pose", lambda: pose(job, cfg)), ("reanalyze", lambda: reanalyze(job, cfg)),
            ("keyframes", lambda: keyframes(job, cfg)), ("clips", lambda: write_clips(job.out, job.video, config=cfg)),
            ("reel", lambda: write_reel(job.out)), ("report", lambda: write_report(job.out, cfg)),
            ("qc", lambda: run_checks(job.out, cfg)), ("share", lambda: write_share(job.out, config=cfg))]  # fmt: skip


# the vertical clips last: the coach's page and the checks never wait on them, nor fail with them (SPEC v2.23: after the reel)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def made(out: Path, name: str) -> bool:
    """The stage's output is there (the reel: its chapters, and its film when it has any)."""
    if name == "reel":
        film = read_json(out / OUTPUT[name])
        return bool(film) and (not film.get("chapters") or (out / film.get("video", "")).is_file())
    return (out / OUTPUT[name]).exists()


def detected(out: Path, since: float) -> bool:
    """A failed analyze got past its detections: `analyze_video` writes run.json after them, so a run.json newer than
    the stage's start says they are whole (what failed after them, e.g. the review page, the tables stage redoes)."""
    run = out / "run.json"  # (a file's time ticks coarser than the clock: 2 s of slack, against hours of detection)
    return (out / OUTPUT["analyze"]).is_file() and run.is_file() and run.stat().st_mtime >= since - 2.0


def calibration_failed(out: Path) -> bool:
    return read_json(out / "metrics.json").get("calibration", {}).get("status") == "failed"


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
    that died from one that works)} — what `pba app` shows while the run works."""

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


def run_job(job: Job, plan: list | None = None) -> int:
    """`pba run`: 0 when every stage is done and the checks pass, 1 when they fail, NEEDS_CALIBRATION when the court
    did not lock (the message printed); an error leaves the summary's status "failed" and is raised. `plan`: the
    stages (tests), else `steps`. While it runs the PC does not sleep (`awake.keep_awake`, released on every way out)
    and `run_progress.json` says where it is — "failed" with the error on any way out but a refused folder."""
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


def _run_job(job: Job, plan: list | None, progress: Progress) -> int:
    from . import __version__
    from .config import load_config
    from .io.reader import probe
    from .io.writers import write_json
    from .report.html import report_config

    started = time.perf_counter()
    cfg = report_config(load_config(job.config))  # a mistyped target refuses the run before 2 h of detection
    progress.live = True
    old, run = read_json(job.out / SUMMARY), read_json(job.out / "run.json")
    cam = camera(job, cfg, run)
    keys = stage_keys(job, cfg, cam, run)
    done, seconds = dict(old.get("keys", {})), dict(old.get("stages", {}))
    if (job.out / OUTPUT["analyze"]).exists() and done.get("analyze") != keys["analyze"]:
        why = (
            "của video khác hoặc cài đặt nhận diện khác"
            if done.get("analyze")
            else "từ một lệnh khác (không có run_summary.json)"
        )
        raise ForeignOutput(f"{job.out} đã có phần phát hiện {why}: chọn --out mới, hoặc xoá {OUTPUT['analyze']} "
                            "trong đó để nhận diện lại", old.get("video") == str(Path(job.video).resolve()))  # fmt: skip
    job.out.mkdir(parents=True, exist_ok=True)
    summary = {"version": __version__, "video": str(Path(job.video).resolve()), "stages": seconds, "total_s": 0.0,
               "video_s": round(probe(job.video).duration_s, 1), "status": "running", "this_run_s": 0.0,
               "keys": done, "reused": []}  # fmt: skip

    def save(status: str) -> None:
        summary.update(status=status, total_s=round(sum(seconds.values()), 1),
                       this_run_s=round(time.perf_counter() - started, 1))  # fmt: skip
        write_json(summary, job.out / SUMMARY)

    stages = plan if plan is not None else steps(job, cfg, cam)
    progress.of = len(stages)
    save("running")  # from the start: the app's library shows the run and its video
    ran: set[str] = set()
    for index, (name, step) in enumerate(stages, start=1):
        progress.write("running", name, index)
        if done.get(name) == keys[name] and made(job.out, name):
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
                if name == "analyze" and detected(job.out, wall):  # the detections are whole: never made again
                    done["analyze"] = keys["analyze"]
                save("failed")
                raise  # run_job writes "failed" in the progress
            ran.add(name)
            seconds[name] = round(time.perf_counter() - t0, 1)
            done[name] = keys[name]
            for later in downstream(name):  # made again: what reads it is made again too
                done.pop(later, None)
                seconds.pop(later, None)
            if name == "analyze":  # its tables were made on this run's inputs
                done["tables"] = keys["tables"]
            print(f"run: {name} {seconds[name]:.0f} s")
            save("running")
        progress.done.append(name)
        progress.write("running", name, index)
        if name == "tables" and calibration_failed(job.out):
            save("needs_calibration")
            progress.write("needs_court", name, index, needs_points(job))
            print(needs_points(job))
            return NEEDS_CALIBRATION
    passed = bool(read_json(job.out / "qc.json").get("passed"))
    summary["qc_passed"] = passed
    save("done")
    progress.write("done", None, len(stages))
    print(f"run: done; stages {summary['total_s']:.0f} s for {summary['video_s']:.0f} s of video, this run "
          f"{summary['this_run_s']:.0f} s -> {job.out / 'report.html'}")  # fmt: skip
    return 0 if passed else 1
