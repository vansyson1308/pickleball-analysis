"""`pba run` (SPEC v2.22, DECISIONS D36): a customer's video to the page and the film in one command.

The stages, in order: analyze (the detections, and the tables made with them) → tables (the tables again from the saved
detections, only when the camera, the roster, the analysis config or the code changed since, e.g. a re-run with the
court's points) → pose --technique → reanalyze → keyframes → clips → reel → report → qc → share (the vertical clips,
SPEC v2.23; last, so the page never waits on them). Each stage's seconds go to
DIR/run_summary.json with a digest of the inputs it ran on (`keys`): a re-run repeats a stage only when its inputs or a
stage it reads changed, or its output is gone, so a video's detections are never made twice (a folder holding another
run's detections is refused, never overwritten). When the court calibration does not lock, the run stops once the
tables are made, with exit code 3 and one Vietnamese message naming the next step. The loop over the stages, the
summary and the progress are `runner.run_job` (outside the tables' code digest, Answer 90); the stages are here.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

SUMMARY = "run_summary.json"
NEEDS_CALIBRATION = 3  # the exit code of a run stopped for the court's points
DETECTION = ("video", "detect", "court", "calib", "persons", "objects", "appearance")  # the config the detections read
AFTER = ("report", "label", "overlay", "share", "app", "ingest")  # the config only the report, the labelling tool, the
# overlay clips, the vertical clips, the app and the ingest read (qc's bounds are the KPIs' too)
AROUND = (
    "ingest.py",
    "job.py",
    "report/printpdf.py",
    "bench.py",
    "package.py",
    "eval.py",
    "registry.py",
    "queue.py",
)  # around `pba run`
SAMPLE = 4 << 20  # the bytes read at each end of the video for its digest (its size is in it too)
OUTPUT = {"analyze": "detections.jsonl.gz", "tables": "rallies.parquet", "pose": "pose.parquet",
          "reanalyze": "technique.parquet", "state": "game_state.json", "keyframes": "keyframes",
          "clips": "clips/index.json", "report": "report.html", "qc": "qc.json"}  # fmt: skip
STAGE_CODE = {
    "state": ("state.py",),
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
        "report/state*",
        "report/replay*",
        "report/three.min.js",
        "report/THREE_LICENSE.txt",
        "report/*.css",
        "report/*.svg",
        "report/fonts/*.woff2",
    ),
}  # fmt: skip  (a pattern owns each file it matches; the tables' code: every other file, a new one too)
NEEDS = {"tables": ("analyze",), "pose": ("tables",), "reanalyze": ("pose",), "state": ("reanalyze",),
         "keyframes": ("reanalyze",), "clips": ("reanalyze",), "report": ("clips", "keyframes", "state"),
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
    mode: str = "auto"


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
    report's own files (STAGE_CODE: the report's modules, its styles, its drawing and the fonts it inlines, by
    pattern, so that a new one is the report's alone); the tables' every other file of the package (identity flags
    and the review page in report/ too) with its model files and the contact scorer's model wherever it is. The
    command line, the run's orchestration (`runner`), the app, the machine check, the keep-awake, the package's root
    `__init__` (its version: a release alone remakes nothing), the desktop GUI, the labelling tool, the ingest, the
    job and the PDF (AROUND) make no output here. An update makes its stage, and those reading it, again."""
    from .events import scorer

    root, h = Path(__file__).parent, hashlib.sha256()
    files = {}
    for q in root.rglob("*"):
        rel = q.relative_to(root)
        outside = {"__pycache__", "gui", "label", "app"} & set(rel.parts)
        if q.suffix in (".py", ".html", ".js", ".css", ".json", ".svg", ".woff2") and not outside:
            files[rel.as_posix()] = q
    for name in ("cli.py", "runner.py", "doctor.py", "awake.py", "__init__.py", *AROUND):
        files.pop(name, None)
    claimed = {
        s: [f for p in pats for f in sorted(files) if fnmatch.fnmatchcase(f, p)] for s, pats in STAGE_CODE.items()
    }
    owned = {f for fs in claimed.values() for f in fs}
    if stage in STAGE_CODE:
        named = [(f, files[f]) for f in claimed[stage]]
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
    overlay's, the report's and the checks' config, the app's names.json for the report) and the keys of the stages
    it reads."""
    from .io.roster import roster_dict

    plain = json.loads(json.dumps(cfg, default=str))
    analysis = {k: v for k, v in plain.items() if k not in AFTER and k != "profiles"}  # the chosen one's are laid in
    camera_used = cam.to_dict() if cam is not None else run.get("manual_camera")  # reanalyze's own fallback
    roster = match_meta(job, cfg, run).roster  # --roster, else the run's
    made_with = (camera_used, roster_dict(roster) if roster is not None else None, run.get("corrections") or [])
    own = {"analyze": (video_digest(job.video), {s: plain.get(s) for s in DETECTION}),
           "tables": (analysis, code_digest(cfg), *made_with),
           "state": (code_digest(cfg, "state"), (plain.get("report") or {}).get("trust_p"),
                     read_json(job.out / "names.json")),
           "clips": (code_digest(cfg, "clips"), plain.get("overlay")),
           "reel": (code_digest(cfg, "reel"),), "share": (plain.get("share"), code_digest(cfg, "share")),
           "report": (plain.get("report"), code_digest(cfg, "report"), read_json(job.out / "names.json")),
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
    from .queue import gpu_detect_lock
    from .report.review import write_review

    with gpu_detect_lock(device=job.device, library=job.out.parent):
        analyze_video(
            job.video,
            job.out,
            cfg,
            match_meta(job, cfg, None),
            device=job.device,
            camera=cam,
            review=False,
            clip_mode=job.mode,
        )
    if calibration_failed(job.out):
        write_review(job.out)


def tables(job: Job, cfg, cam) -> None:
    from .pipeline import reanalyze_dir
    from .report.review import write_review

    reanalyze_dir(
        job.out,
        cfg,
        match_meta(job, cfg, read_json(job.out / "run.json")),
        camera=cam,
        review=False,
        clip_mode=job.mode,
    )
    if calibration_failed(job.out):
        write_review(job.out)


def technique_pose(
    out: Path,
    video: str,
    cfg,
    device: str,
    hw: bool = False,
    fresh: bool = False,
    cache_keyframes: bool = False,
):
    """`pba pose --technique` (SPEC 5.8): only the technique's frames not posed yet, tagged so the event code never
    reads them; `fresh` poses them all again (the technique's earlier rows dropped: tables made again may name other
    players at those frames). Returns the whole pose table and run.json's record of it (both written by the caller)."""
    from .detect.device import resolve_device
    from .detect.pose import player_boxes, run_pose
    from .geometry import NET_Y_M
    from .io.detections import DETECTIONS_FILE, load_detections
    from .io.writers import read_table
    from .technique.checks import TECH_SOURCE, technique_targets

    run = read_json(out / "run.json")
    stream = sorted(load_detections(out / DETECTIONS_FILE), key=lambda fd: fd.frame)
    size, fps = tuple(int(v) for v in run["image_size"]), float(run["fps_source"])
    ball, players, old, events = (read_table(out, t) for t in ("ball", "players", "pose", "events"))
    shots = read_table(out, "shots")
    if fresh:
        old = old[~old.source.astype(str).str.endswith(TECH_SOURCE)].reset_index(drop=True)
    want = technique_targets(shots, players, events[events.type == "bounce"], fps, cfg)
    if players is not None and len(players):
        need_frames = set(want.frame.astype(int).tolist()) if len(want) else set()
        p_sub = players[players.frame.isin(need_frames)] if need_frames else players.iloc[:0]
    else:
        p_sub = players
    want = want.merge(player_boxes(p_sub, stream, cfg), on=["frame", "player_id"])
    have = pd.MultiIndex.from_frame(old[["frame", "player_id"]])
    want = want[~pd.MultiIndex.from_frame(want[["frame", "player_id"]]).isin(have)].reset_index(drop=True)
    save_frames: set[int] | None = None
    cache_dir: Path | None = None
    if cache_keyframes and len(shots):
        side = players.dropna(subset=["y"]).set_index(["frame", "player_id"]).y
        save_frames = {
            int(s.frame)
            for s in shots.itertuples()
            if side.get((int(s.frame), str(s.player_id)), float("inf")) < NET_Y_M
        }
        cache_dir = out / "_frame_cache"
    kwargs = {"save_frames": save_frames, "cache_dir": cache_dir} if cache_keyframes else {}
    new, seconds, backend, targets = run_pose(video, ball, players, stream, fps, size, cfg, resolve_device(device),
                                              hw=hw, targets=want, tag=TECH_SOURCE, **kwargs)  # fmt: skip
    record = dict(pose_technique_seconds=round(seconds, 1), pose_technique_rows=len(new),
                  pose_technique_targets=targets, pose_technique_video_backend=backend)  # fmt: skip
    return pd.concat([old, new], ignore_index=True), record


def pose(job: Job, cfg) -> None:
    from .io.writers import write_json, write_table

    table, record = technique_pose(job.out, str(job.video), cfg, job.device, fresh=True, cache_keyframes=True)
    write_table(table, "pose", job.out)
    write_json({**read_json(job.out / "run.json"), **record}, job.out / "run.json")


def reanalyze(job: Job, cfg) -> None:
    from .pipeline import reanalyze_dir, reanalyze_technique_dir

    meta = match_meta(job, cfg, read_json(job.out / "run.json"))
    need = ("players", "ball", "events", "contacts", "shots", "rallies", "pose")
    if (job.out / "metrics.json").is_file() and all((job.out / f"{n}.parquet").is_file() for n in need):
        reanalyze_technique_dir(job.out, cfg, meta)
    else:
        reanalyze_dir(job.out, cfg, meta, review=False)


def keyframes(job: Job, cfg) -> None:
    import shutil

    from .io.writers import read_table, write_table
    from .technique.keyframes import write_keyframes

    run = read_json(job.out / "run.json")
    found = {name: read_table(job.out, name) for name in ("technique", "shots", "pose", "players")}
    size, fps = tuple(int(v) for v in run["image_size"]), float(run["fps_source"])
    cache_dir = job.out / "_frame_cache"
    try:
        technique, _, _ = write_keyframes(
            str(job.video), found, job.out, size, fps, cfg, cache_dir=cache_dir if cache_dir.is_dir() else None
        )
    finally:
        if cache_dir.is_dir():
            shutil.rmtree(cache_dir, ignore_errors=True)
    write_table(technique, "technique", job.out)  # keyframe_path of the shots whose keyframe was written


def steps(job: Job, cfg, cam) -> list[tuple[str, Callable[[], object]]]:
    from .checks import run_checks
    from .report import write_report
    from .report.clips import write_clips_index
    from .state import write_game_state_from_dir

    return [("analyze", lambda: analyze(job, cfg, cam)), ("tables", lambda: tables(job, cfg, cam)),
            ("pose", lambda: pose(job, cfg)), ("reanalyze", lambda: reanalyze(job, cfg)),
            ("state", lambda: write_game_state_from_dir(job.out, cfg)),
            ("keyframes", lambda: keyframes(job, cfg)), ("clips", lambda: write_clips_index(job.out, job.video)),
            ("report", lambda: write_report(job.out, cfg)), ("qc", lambda: run_checks(job.out, cfg))]  # fmt: skip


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
