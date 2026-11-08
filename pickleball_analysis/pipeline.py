"""End-to-end pipeline (SPEC §2, §4).

`analyze_detections` is everything downstream of detection and is driven by the FrameDetections test seam.
`analyze_video` = reader + detectors + `analyze_detections` + writers.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from .calib.camera import Camera
from .calib.timeline import build_timeline
from .config import Config, ensure_config
from .events.rally import rallies_from_ball, rally_end_events
from .io.tables import empty_table
from .metrics import compute_metrics
from .track.ball import track_ball_2d
from .track.candidates import make_candidates
from .track.players import PlayerTracker, invariant_counts
from .types import FrameDetections, MatchData, MatchMeta

log = logging.getLogger(__name__)


def analyze_detections(
    stream: Iterable[FrameDetections],
    fps: float,
    image_size: tuple[int, int],
    config: Config | Mapping[str, Any] | None = None,
    match_meta: MatchMeta | None = None,
    camera: Camera | None = None,
) -> MatchData:
    """Turn a FrameDetections stream into MatchData (tables + metrics). Never touches video or models.

    `camera`: a manual calibration (`pba calibrate`); then the camera is static and court keypoints are only
    checked against it. Otherwise the camera comes from the court keypoints (`calib.timeline`)."""
    cfg = ensure_config(config)
    meta = match_meta or MatchMeta()
    frames = sorted(stream, key=lambda fd: fd.frame)
    timeline = build_timeline(frames, image_size, cfg, manual=camera)

    ball = track_ball_2d(
        [fd.frame for fd in frames], [fd.t for fd in frames], [fd.balls for fd in frames], image_size, cfg
    )
    clip_end_t = frames[-1].t if frames else None
    rallies = rallies_from_ball(ball, cfg, clip_end_t=clip_end_t)
    events = rally_end_events(rallies, fps)

    players, tracking_warnings, margins, sample_inv, l2_report = track_players(
        frames, timeline, image_size, cfg, meta, rallies, fps
    )

    t0 = frames[0].t if frames else 0.0
    match = MatchData(
        players=players,
        ball=ball,
        events=events,
        shots=empty_table("shots"),
        rallies=rallies,
        pose=empty_table("pose"),
        technique=empty_table("technique"),
        camera=timeline.main_camera(),
        meta=meta,
        calib_timeline=timeline,
        info={
            "fps": float(fps),
            "image_size": [int(image_size[0]), int(image_size[1])],
            "n_frames": len(frames),
            "duration_s": float(clip_end_t - t0) if frames else 0.0,
            "calibration": timeline.summary(),
            "calibration_detail": timeline.detail(),
        },
    )
    match.metrics = compute_metrics(match, cfg)
    per_side = int(cfg.players.per_side_singles if meta.mode == "singles" else cfg.players.per_side_doubles)
    match.metrics["tracking"] = {
        "warnings": tracking_warnings,
        "invariants": {
            **invariant_counts(players, float(cfg.players.max_speed_mps), per_side),
            **sample_inv,  # I1 on the linked samples with their covariances, I3 on the L3 solution
        },
        "role_margins": margins,
        "end_changes": l2_report.get("end_changes", []),
        "cut_links": len(l2_report.get("cut_links", [])),
        "link_prior": l2_report.get("link_prior"),
        "loose": l2_report.get("loose"),  # F-M2-56: loose pieces inserted, the session's stray prior
    }
    return match


def player_candidates(fd: FrameDetections, ground, image_size: tuple[int, int], cfg: Config) -> list:
    """Player candidates of one frame: foot points through the camera (cut boxes as pseudo feet), court + margins."""
    return make_candidates(fd.persons, ground, image_size, cfg.players, fd.appearance)


def track_players(frames, timeline, image_size, cfg: Config, meta: MatchMeta, rallies, fps: float):
    """M2 tracker over the whole stream; team reference = first provisional rally start (else first full frame)."""
    tracker = PlayerTracker(cfg, mode=meta.mode)
    for fd in frames:
        tracker.update(fd.frame, fd.t, player_candidates(fd, timeline.at(fd.frame), image_size, cfg), fd.persons)
    ref_frames: list[int] = []
    intervals: list[tuple[float, float]] = []
    if rallies is not None and len(rallies):
        ref_frames = [int(round(t * fps)) for t in rallies["t_start"].to_numpy(dtype=float)]
        starts, ends = rallies["t_start"].to_numpy(dtype=float), rallies["t_end"].to_numpy(dtype=float)
        intervals = list(zip(starts, ends, strict=True))
    tracker.finish(ref_frames, intervals)
    df = tracker.to_frame()
    return df, tracker.warnings(), tracker.role_margins(), tracker.sample_invariants(), dict(tracker.l2_report)


def analyze_video(
    path: str | Path,
    out_dir: str | Path,
    config: Config | Mapping[str, Any] | None = None,
    match_meta: MatchMeta | None = None,
    device: str | int | None = "auto",
    start_s: float | None = None,
    end_s: float | None = None,
    camera: Camera | None = None,
) -> MatchData:
    """Read video, run detectors, analyse, and write all tables + metrics.json (+ run.json) into `out_dir`.

    `camera` (manual calibration, e.g. `calib.load_camera("calib.json")`): static camera, the court model is skipped."""
    from .detect.runner import DetectionRunner
    from .io.detections import DETECTIONS_FILE, save_detections
    from .io.reader import iter_frames, prefetch, probe
    from .io.writers import write_json, write_match

    cfg = ensure_config(config)
    info = probe(path)
    image_size = (info.width, info.height)
    t_start = time.perf_counter()
    if camera is not None:
        from .calib.manual import scale_camera

        camera = scale_camera(camera, image_size)
        log.info("manual calibration (focal %.1f px): court model disabled, camera assumed static", camera.focal)
    runner = DetectionRunner(cfg, image_size, device=device, court=camera is None)
    t_loaded = time.perf_counter()
    frames_iter = prefetch(
        iter_frames(path, start_s, end_s, stride=int(cfg.video.frame_stride)), int(cfg.video.prefetch)
    )
    stream = list(runner.run(frames_iter))
    t_detected = time.perf_counter()
    match = analyze_detections(stream, info.fps, image_size, cfg, match_meta, camera=camera)
    match.info["video"] = str(path)
    match.metrics["meta"]["video"] = str(path)
    t_analyzed = time.perf_counter()
    out = Path(out_dir)
    write_match(match, out)
    save_detections(stream, out / DETECTIONS_FILE)
    t_written = time.perf_counter()
    detect_s = t_detected - t_loaded
    timings = runner.timings
    run_info = {
        "video": str(path),
        "fps_source": info.fps,
        "image_size": list(image_size),
        "start_s": start_s,
        "end_s": end_s,
        "frame_stride": int(cfg.video.frame_stride),
        "frames_processed": timings.frames,
        "court_calls": timings.court_calls,
        "device": timings.extra.get("device"),
        "persons_source": timings.extra.get("persons_source"),
        "imgsz": timings.extra.get("imgsz"),
        "batch": int(cfg.detect.batch),
        "precision": runner.precision(),
        "detections": timings.detection_stats(),
        "seconds": {
            "load_models": t_loaded - t_start,
            "read_and_detect": detect_s,
            "court": timings.court_s,
            "persons": timings.persons_s,
            "objects": timings.objects_s,
            "appearance": timings.appearance_s,
            "analyze": t_analyzed - t_detected,
            "write": t_written - t_analyzed,
            "total": t_written - t_start,
        },
        "processed_fps": timings.frames / detect_s if detect_s > 0 else None,
        "manual_camera": camera.to_dict() if camera is not None else None,
    }
    match.info["run"] = run_info
    write_json(run_info, out / "run.json")
    return match


def reanalyze_dir(
    out_dir: str | Path,
    config: Config | Mapping[str, Any] | None = None,
    match_meta: MatchMeta | None = None,
) -> MatchData:
    """Re-run `analyze_detections` from DIR/detections.jsonl.gz (+ run.json) and rewrite tables + metrics."""
    import json

    from .io.detections import DETECTIONS_FILE, load_detections
    from .io.writers import write_match

    out = Path(out_dir)
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    cfg = ensure_config(config)
    size = (int(run["image_size"][0]), int(run["image_size"][1]))
    manual = Camera.from_dict(run["manual_camera"]) if run.get("manual_camera") else None
    stream = load_detections(out / DETECTIONS_FILE)
    match = analyze_detections(stream, float(run["fps_source"]), size, cfg, match_meta, camera=manual)
    match.info["video"] = run.get("video")
    match.metrics["meta"]["video"] = run.get("video")
    write_match(match, out)
    return match
