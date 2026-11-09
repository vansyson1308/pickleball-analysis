"""End-to-end pipeline (SPEC §2, §4).

`analyze_detections` is everything downstream of detection and is driven by the FrameDetections test seam.
`analyze_video` = reader + detectors + `analyze_detections` + writers.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

import pandas as pd

from .calib.camera import Camera
from .calib.timeline import build_timeline
from .config import Config, ensure_config
from .events.rally import rallies_from_ball, rally_end_events
from .io.roster import meta_dict, parse_meta, roster_dict, roster_entry, validate_corrections
from .io.tables import empty_table
from .metrics import compute_metrics
from .report.identity import annotate_identity
from .track.ball import track_ball_2d
from .track.candidates import candidate_frames, make_candidates
from .track.players import invariant_counts, track_players
from .types import FrameDetections, MatchData, MatchMeta, Roster

log = logging.getLogger(__name__)


def analyze_detections(
    stream: Iterable[FrameDetections],
    fps: float,
    image_size: tuple[int, int],
    config: Config | Mapping[str, Any] | None = None,
    match_meta: MatchMeta | None = None,
    camera: Camera | None = None,
    corrections: list[dict] | None = None,
) -> MatchData:
    """Turn a FrameDetections stream into MatchData (tables + metrics). Never touches video or models.

    `camera`: a manual calibration (`pba calibrate`); then the camera is static and court keypoints are only
    checked against it. Otherwise the camera comes from the court keypoints (`calib.timeline`)."""
    cfg = ensure_config(config)
    if corrections is not None:
        validate_corrections(corrections)
    meta = match_meta or MatchMeta()
    frames = sorted(stream, key=lambda fd: fd.frame)
    timeline = build_timeline(frames, image_size, cfg, manual=camera)

    ball = track_ball_2d(
        [fd.frame for fd in frames], [fd.t for fd in frames], [fd.balls for fd in frames], image_size, cfg
    )
    clip_end_t = frames[-1].t if frames else None
    rallies = rallies_from_ball(ball, cfg, clip_end_t=clip_end_t)

    players, tracker = track_players(
        frames,
        candidate_frames(frames, timeline, image_size, cfg.players),
        cfg,
        meta.roster,
        meta.mode,
        fps,
        timeline,
        rallies,
    )

    manual_warnings = []
    tag_frames = {}

    def retag(op: dict) -> pd.DataFrame | None:
        nonlocal tracker
        from .track.identity import anchor_tracks

        entry = roster_entry(op)
        matched, warnings = anchor_tracks(tracker.tracklets, Roster([entry]), timeline, cfg.players)
        if not matched:
            manual_warnings.extend(warnings)
            return None
        roster = Roster([*tracker.proposal.entries, entry], tracker.proposal.first_server_team)
        tag_frames[entry.player_id] = sorted({*tag_frames.get(entry.player_id, ()), entry.frame})
        corrected, tracker = track_players(
            frames,
            candidate_frames(frames, timeline, image_size, cfg.players),
            cfg,
            roster,
            meta.mode,
            fps,
            timeline,
            rallies,
            resets=tag_frames,
        )
        return corrected

    if corrections:
        players = apply_corrections(players, corrections, retag=retag, rallies=rallies)
    tracker.warnings.extend(manual_warnings)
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
            "corrections": corrections or [],
        },
    )
    if meta.roster is None:
        match.info["roster_proposal"] = {**roster_dict(tracker.proposal), "proposed": True}
    review_needed = annotate_identity(rallies, players, tracker, fps)
    for index, rally in rallies.iterrows():
        touched = any(
            op.get("rally_id") == rally.rally_id
            if op["op"] in ("rally", "score")
            else (
                op["frame"] / fps < rally.t_end
                if op["op"] == "tag"
                else op["t0"] < rally.t_end and op["t1"] > rally.t_start
            )
            for op in corrections or []
        )
        if touched:
            flags = json.loads(rally.review_flags)
            rallies.at[index, "review_flags"] = json.dumps([*flags, "manual_correction"])
    match.metrics = compute_metrics(match, cfg)
    per_side = 1 if meta.mode == "singles" else 2
    match.metrics["tracking"] = {
        "warnings": tracker.warnings,
        "review_needed": review_needed,
        "invariants": invariant_counts(
            players, float(cfg.players.max_speed_mps), per_side, float(cfg.players.gate_noise_m)
        ),
    }
    return match


def player_candidates(fd: FrameDetections, ground, image_size: tuple[int, int], cfg: Config) -> list:
    """Player candidates of one frame: foot points through the camera (cut boxes as pseudo feet), court + margins."""
    return make_candidates(fd.persons, ground, image_size, cfg.players, fd.appearance)


def apply_corrections(
    players: pd.DataFrame,
    corrections: list[dict],
    *,
    retag: Callable[[dict], pd.DataFrame | None] | None = None,
    rallies: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Ordered, exact row edits. A tag replaces only the suffix beginning at its frame.

    Smoothing runs on each identity solution before splicing: a manual window
    must never perturb a previously emitted row on either side of that window.
    """
    players = players.copy()
    for op in corrections:
        if op["op"] == "tag":
            if retag is None:
                raise ValueError("tag requires the saved detection stream")
            corrected = retag(op)
            if corrected is not None:
                players = pd.concat([players[players.frame < op["frame"]], corrected[corrected.frame >= op["frame"]]])
            continue
        if op["op"] in ("rally", "score"):
            if rallies is None or not (rallies.rally_id == op["rally_id"]).any():
                raise ValueError(f"unknown rally_id: {op['rally_id']}")
            mask = rallies.rally_id == op["rally_id"]
            if op["op"] == "rally":
                rallies.loc[mask, ["t_start", "t_end", "winner_team"]] = [
                    op["t_start"],
                    op["t_end"],
                    op.get("winner_team"),
                ]
            else:
                rallies.loc[mask, "score_after"] = json.dumps(op["score_after"])
            continue
        mask = (players.t >= op["t0"]) & (players.t < op["t1"])
        if op["op"] == "swap":
            a, b = op["ids"]
            players.loc[mask, "player_id"] = players.loc[mask, "player_id"].replace({a: b, b: a})
        elif op["op"] == "unknown":
            players = players[~(mask & (players.player_id == op["player_id"]))]
        else:
            raise NotImplementedError(op["op"])
    return players.sort_values(["frame", "player_id"]).reset_index(drop=True)


def analyze_video(
    path: str | Path,
    out_dir: str | Path,
    config: Config | Mapping[str, Any] | None = None,
    match_meta: MatchMeta | None = None,
    device: str | int | None = "auto",
    start_s: float | None = None,
    end_s: float | None = None,
    camera: Camera | None = None,
    corrections: list[dict] | None = None,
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
    match = analyze_detections(stream, info.fps, image_size, cfg, match_meta, camera=camera, corrections=corrections)
    match.info["video"] = str(Path(path).resolve())
    match.metrics["meta"]["video"] = match.info["video"]
    t_analyzed = time.perf_counter()
    out = Path(out_dir)
    write_match(match, out)
    save_detections(stream, out / DETECTIONS_FILE)
    t_written = time.perf_counter()
    detect_s = t_detected - t_loaded
    timings = runner.timings
    run_info = {
        "video": match.info["video"],
        "match_meta": meta_dict(match.meta),
        "corrections": corrections or [],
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
    from .report.review import write_review

    write_review(out, frames=stream, match=match)
    return match


def reanalyze_dir(
    out_dir: str | Path,
    config: Config | Mapping[str, Any] | None = None,
    match_meta: MatchMeta | None = None,
    corrections: list[dict] | None = None,
) -> MatchData:
    """Re-run `analyze_detections` from DIR/detections.jsonl.gz (+ run.json) and rewrite tables + metrics."""
    import json

    from .io.detections import DETECTIONS_FILE, load_detections
    from .io.writers import write_json, write_match
    from .report.review import write_review

    out = Path(out_dir)
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    cfg = ensure_config(config)
    size = (int(run["image_size"][0]), int(run["image_size"][1]))
    manual = Camera.from_dict(run["manual_camera"]) if run.get("manual_camera") else None
    meta = match_meta if match_meta is not None else parse_meta(run.get("match_meta", {}))
    ops = corrections if corrections is not None else run.get("corrections", [])
    stream = list(load_detections(out / DETECTIONS_FILE))
    match = analyze_detections(stream, float(run["fps_source"]), size, cfg, meta, camera=manual, corrections=ops)
    match.info["video"] = run.get("video")
    match.metrics["meta"]["video"] = run.get("video")
    write_match(match, out)
    run.update(match_meta=meta_dict(meta), corrections=ops)
    write_json(run, out / "run.json")
    write_review(out, frames=stream, match=match)
    return match
