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

import numpy as np

from .calib.ground import GroundTimeline, fit_ground_homography
from .config import Config, ensure_config
from .events.rally import rallies_from_ball, rally_end_events
from .io.tables import empty_table
from .metrics import compute_metrics
from .track.ball import track_ball_2d
from .track.players import PlayerTracker, filter_candidates
from .types import FrameDetections, MatchData, MatchMeta

log = logging.getLogger(__name__)


def _ground_timeline(frames: list[FrameDetections], cfg: Config) -> GroundTimeline:
    cc = cfg.court
    timeline = GroundTimeline()
    for fd in frames:
        if fd.court_kps is None:
            continue
        gh = fit_ground_homography(
            fd.court_kps, cc.kp_conf, cc.min_kps, cc.ransac_px, cc.max_homography_err_px, frame=fd.frame
        )
        if gh is not None:
            timeline.add(gh)
    return timeline


def _calibration_summary(timeline: GroundTimeline, n_court_frames: int) -> dict[str, Any]:
    errs = [gh.reproj_err_px for gh in timeline.items]
    return {
        "focal_px": None,  # pinhole calibration is M1
        "reproj_err_px": float(np.median(errs)) if errs else None,
        "locked": False,
        "method": "ground_homography_m0",
        "n_court_samples": int(n_court_frames),
        "n_valid_samples": len(errs),
    }


def analyze_detections(
    stream: Iterable[FrameDetections],
    fps: float,
    image_size: tuple[int, int],
    config: Config | Mapping[str, Any] | None = None,
    match_meta: MatchMeta | None = None,
) -> MatchData:
    """Turn a FrameDetections stream into MatchData (tables + metrics). Never touches video or models."""
    cfg = ensure_config(config)
    meta = match_meta or MatchMeta()
    frames = sorted(stream, key=lambda fd: fd.frame)
    timeline = _ground_timeline(frames, cfg)

    tracker = PlayerTracker(cfg, mode=meta.mode)
    pc = cfg.players
    bottom_limit = float(image_size[1]) - float(pc.bottom_border_px)
    for fd in frames:
        gh = timeline.at(fd.frame)
        cands = []
        # a box touching the bottom image edge has no visible foot point -> not a ground observation
        persons = [b for b in fd.persons if b.y2 < bottom_limit]
        if gh is not None and persons:
            uv = np.array([b.foot for b in persons], dtype=float)
            cands = filter_candidates(
                uv, gh.image_to_ground(uv), [b.conf for b in persons], pc.margin_side_m, pc.margin_back_m
            )
        tracker.update(fd.frame, fd.t, cands)
    players = tracker.to_frame()

    ball = track_ball_2d(
        [fd.frame for fd in frames], [fd.t for fd in frames], [fd.balls for fd in frames], image_size, cfg
    )
    clip_end_t = frames[-1].t if frames else None
    rallies = rallies_from_ball(ball, cfg, clip_end_t=clip_end_t)
    events = rally_end_events(rallies, fps)

    t0 = frames[0].t if frames else 0.0
    match = MatchData(
        players=players,
        ball=ball,
        events=events,
        shots=empty_table("shots"),
        rallies=rallies,
        pose=empty_table("pose"),
        technique=empty_table("technique"),
        camera=None,
        meta=meta,
        info={
            "fps": float(fps),
            "image_size": [int(image_size[0]), int(image_size[1])],
            "n_frames": len(frames),
            "duration_s": float(clip_end_t - t0) if frames else 0.0,
            "calibration": _calibration_summary(timeline, sum(fd.court_kps is not None for fd in frames)),
        },
    )
    match.metrics = compute_metrics(match, cfg)
    return match


def analyze_video(
    path: str | Path,
    out_dir: str | Path,
    config: Config | Mapping[str, Any] | None = None,
    match_meta: MatchMeta | None = None,
    device: str | int | None = "auto",
    start_s: float | None = None,
    end_s: float | None = None,
) -> MatchData:
    """Read video, run detectors, analyse, and write all tables + metrics.json (+ run.json) into `out_dir`."""
    from .detect.runner import DetectionRunner
    from .io.detections import DETECTIONS_FILE, save_detections
    from .io.reader import iter_frames, prefetch, probe
    from .io.writers import write_json, write_match

    cfg = ensure_config(config)
    info = probe(path)
    image_size = (info.width, info.height)
    t_start = time.perf_counter()
    runner = DetectionRunner(cfg, image_size, device=device)
    t_loaded = time.perf_counter()
    frames_iter = prefetch(
        iter_frames(path, start_s, end_s, stride=int(cfg.video.frame_stride)), int(cfg.video.prefetch)
    )
    stream = list(runner.run(frames_iter))
    t_detected = time.perf_counter()
    match = analyze_detections(stream, info.fps, image_size, cfg, match_meta)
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
            "analyze": t_analyzed - t_detected,
            "write": t_written - t_analyzed,
            "total": t_written - t_start,
        },
        "processed_fps": timings.frames / detect_s if detect_s > 0 else None,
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
    match = analyze_detections(load_detections(out / DETECTIONS_FILE), float(run["fps_source"]), size, cfg, match_meta)
    match.info["video"] = run.get("video")
    match.metrics["meta"]["video"] = run.get("video")
    write_match(match, out)
    return match
