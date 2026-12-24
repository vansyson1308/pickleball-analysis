"""End-to-end pipeline (SPEC §2, §4).

`analyze_detections` is everything downstream of detection and is driven by the FrameDetections test seam.
`analyze_video` = reader + detectors + `analyze_detections` + writers.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pandas as pd

from .calib.camera import Camera
from .calib.scale_check import scale_check
from .calib.timeline import build_timeline
from .config import Config, ensure_config
from .detect.pose import player_boxes, stream_pose, stream_rows
from .events import scorer
from .events.hits import track_contacts
from .events.identity_activity import identity_activity
from .events.outcome import apply as point_outcomes
from .events.rally import rally_end_events
from .events.rally_decode import decoded
from .events.shot_types import flights as shot_flights
from .events.shot_types import shot_columns, shot_types
from .io.roster import meta_dict, parse_meta, roster_dict, roster_entry, validate_corrections
from .io.tables import conform, empty_table
from .metrics import compute_metrics
from .physics.flights import reconstruct
from .report.identity import annotate_identity
from .technique.checks import TECH_SOURCE, event_rows, floor_points, technique_table, technique_targets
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
    pose: pd.DataFrame | None = None,
    clip_mode: str = "match",
) -> MatchData:
    """Turn a FrameDetections stream into MatchData (tables + metrics). Never touches video or models.

    `pose`: the frozen `pose.parquet` of `pba pose` (SPEC 5.6 v2.10), passed through unchanged and read as evidence.

    `camera`: a manual calibration (`pba calibrate`); then the camera is static and court keypoints are only
    checked against it. Otherwise the camera comes from the court keypoints (`calib.timeline`)."""
    cfg = ensure_config(config)
    if corrections is not None:
        validate_corrections(corrections)
    meta = match_meta or MatchMeta()
    frames = sorted(stream, key=lambda fd: fd.frame)
    timeline = build_timeline(frames, image_size, cfg, manual=camera)
    if timeline.status == "failed":
        match = MatchData(
            **{name: empty_table(name) for name in MatchData.TABLE_NAMES},
            meta=meta,
            calib_timeline=timeline,
            info={
                "fps": float(fps),
                "image_size": list(image_size),
                "n_frames": len(frames),
                "duration_s": frames[-1].t - frames[0].t if frames else 0.0,
                "calibration": timeline.summary(),
                "calibration_detail": timeline.detail(),
                "corrections": corrections or [],
            },
        )
        match.metrics = compute_metrics(match, cfg)
        match.metrics["tracking"] = {
            "warnings": ["calibration failed; identity not run"],
            "review_needed": [],
            "corrections": [],
            "invariants": {},
        }
        return match

    clip_end_t = frames[-1].t if frames else None
    activity = identity_activity(frames, image_size, cfg)

    players, tracker = track_players(
        frames,
        candidate_frames(frames, timeline, image_size, cfg.players),
        cfg,
        meta.roster,
        meta.mode,
        fps,
        timeline,
        activity,
    )

    correction_report = []
    if corrections:
        players, tracker = apply_tags(
            players, tracker, corrections, frames, cfg, meta.mode, fps, timeline, activity, correction_report
        )
        players = apply_corrections(players, corrections, reports=correction_report, kinds={"swap", "unknown"})
    ball_start = time.perf_counter()
    initial_ball = track_ball_2d(
        [fd.frame for fd in frames], [fd.t for fd in frames], [fd.balls for fd in frames], image_size, cfg
    )
    streamed = pose is None and any(
        fd.pose for fd in frames
    )  # the stream's own keypoints, where no frozen pose is given
    boxes = player_boxes(players, frames, cfg) if streamed else None
    if streamed:
        pose = stream_pose(frames, players, initial_ball, fps, cfg, boxes)
    seen = event_rows(pose)  # the event code never reads the technique's own pose rows
    ball, candidates, ball_info = track_contacts(
        frames, players, timeline, image_size, cfg, baseline=initial_ball, pose=seen
    )
    ball, contacts, contact_events, shots, fit_info = reconstruct(
        ball, candidates, players, frames, timeline, cfg, pose=seen, keep_arcs=True
    )
    arcs = fit_info.pop("arcs")  # reconstruct's own fits: the shot types reuse them (Answer 41)
    dec_mode = getattr(cfg.rally, "decoder", "rules")
    if dec_mode != "rules":
        raise ValueError(f"rally.decoder={dec_mode!r} is not shipped (WP1 no-go; only 'rules' is available)")
    t0_clip = frames[0].t if frames else 0.0
    duration_clip = float(clip_end_t - t0_clip) if frames else 0.0
    if clip_mode == "rally":
        rcfg = Config({**cfg, "rally": {**cfg.rally, "points": False}})
        contact_events, shots, rallies = decoded(contacts, contact_events, shots, players, rcfg, ball, frames)
        effective_mode = "rally"
    else:
        contact_events, shots, rallies = decoded(
            contacts, contact_events, shots, players, cfg, ball, frames
        )  # the rally decoder (SPEC 5.6 v2.12); the detection stream scales the scorer's ball image speed
        effective_mode = "match"
        if clip_mode == "auto" and duration_clip <= 60.0:
            gaps = (
                (rallies.t_start.to_numpy(float)[1:] - rallies.t_end.to_numpy(float)[:-1]) if len(rallies) > 1 else []
            )
            short_no_pause = duration_clip <= 30.0 and len(rallies) > 1 and all(g < 3.0 for g in gaps)
            if len(rallies) == 0 or short_no_pause:
                rcfg = Config({**cfg, "rally": {**cfg.rally, "points": False}})
                contact_events, shots, rallies = decoded(contacts, contact_events, shots, players, rcfg, ball, frames)
                effective_mode = "rally"
            elif len(rallies) == 1:
                effective_mode = "rally"
    if effective_mode == "rally" and len(rallies) > 1:
        merged = rallies.iloc[[0]].copy()
        merged.iloc[0, merged.columns.get_loc("rally_id")] = 1
        merged.iloc[0, merged.columns.get_loc("t_start")] = float(rallies.t_start.min())
        merged.iloc[0, merged.columns.get_loc("t_end")] = float(rallies.t_end.max())
        merged.iloc[0, merged.columns.get_loc("end_reason")] = rallies.end_reason.iloc[-1]
        merged.iloc[0, merged.columns.get_loc("n_shots")] = int(len(shots))
        rallies = conform(merged, "rallies")
        if len(shots):
            shots = shots.sort_values("t").copy()
            shots["rally_id"] = 1
            shots["idx"] = range(1, len(shots) + 1)
            shots = conform(shots, "shots")
    decoder_flags = {int(r.rally_id): json.loads(r.review_flags or "[]") for r in rallies.itertuples()}  # Answer 44
    # the point's outcome, the winner and the score (SPEC 5.7); manual rally / score corrections still override it
    h = float(cfg.pose.ankle_height_m)  # an ankle's ray meets the plane at its height, not the floor

    def ground(frame: int, uv):  # ankles only through a full camera: a fallback homography knows no height
        cam = timeline.at(frame)
        return cam.image_to_plane(uv, h) if isinstance(cam, Camera) else None

    def camera(frame: int):  # the ray bound of an out end (SPEC v2.15) needs the camera's foot: a full camera only
        cam = timeline.at(frame)
        return cam if isinstance(cam, Camera) else None

    shots, rallies, score, score_flags = point_outcomes(
        shots, rallies, contact_events, contacts, players, meta, cfg, pose=seen, ground=ground, ball=ball, camera=camera
    )  # kitchen faults from the hitter's pose ankles (SPEC 5.7); out ends from the ray bound (B)
    if effective_mode == "rally":
        score = {"final": [None, None], "games": [], "progression": []}
        score_flags = {}
        if len(rallies):
            rallies["score_before"] = None
            rallies["score_after"] = None
    extra_attrs: dict[int, dict] = {}  # a hit event's attrs from the shot's later stages
    if "nvz_seen_frac" in shots:  # Answer 38: a kitchen candidate's seen share of the momentum window, in its attrs
        seen_frac = shots.pop("nvz_seen_frac")
        for f, v in zip(shots.frame, seen_frac, strict=True):
            if pd.notna(v):
                extra_attrs.setdefault(int(f), {})["nvz_seen_frac"] = round(float(v), 3)
    if "landing_from_bounce" in shots:  # SPEC v2.14: a landing at the first bounce's floor point, in the hit's attrs
        for f in shots.frame[shots.pop("landing_from_bounce").astype(bool)]:
            extra_attrs.setdefault(int(f), {})["landing_from_bounce"] = True
    flown = shot_flights(contact_events, candidates, arcs)
    shots["shot_type"], flat = shot_types(shots, players, flown, cfg, flags=True)  # SPEC 5.7, from the physics fit
    for f in shots.frame[flat]:  # else from ground evidence (M5 round 3 b2), flagged in the hit's attrs
        extra_attrs.setdefault(int(f), {})["typed_2d"] = True
    shots = shots.drop(columns=["bounce_x", "bounce_y", "bounce_t"], errors="ignore")
    contact_events["attrs"] = [
        json.dumps(json.loads(a) | extra_attrs[int(f)]) if k == "hit" and int(f) in extra_attrs else a
        for a, k, f in zip(contact_events["attrs"], contact_events.type, contact_events.frame, strict=True)
    ]
    extra = shot_columns(shots, players, flown, cfg)  # SPEC v2.13 §4.2: attack height, pop-ups, receivers at the line
    shots = conform(shots.assign(**{c: extra[c] for c in extra}), "shots")
    inferred = {rid for rid, flags in score_flags.items() if "inferred" in flags}  # points with no decoded rally
    ball_info.update(fit_info)
    ball_info["rows_removed_not_ours"] += fit_info.get("rows_removed_outside", 0)
    ball_seconds = time.perf_counter() - ball_start
    tech_start = time.perf_counter()  # the technique checks (SPEC 5.8): the stream's keypoints of their targets
    bounces = contact_events[contact_events.type == "bounce"]
    if streamed:
        want = technique_targets(shots, players, bounces, fps, cfg).merge(boxes, on=["frame", "player_id"])
        have = pd.MultiIndex.from_frame(pose[["frame", "player_id"]])
        want = want[~pd.MultiIndex.from_frame(want[["frame", "player_id"]]).isin(have)]
        pose = pd.concat([pose, stream_rows(frames, want, "stream" + TECH_SOURCE)], ignore_index=True)
    tech_report: dict = {}  # each player's own body proportions (SPEC v2.16): what they read, from how many frames
    technique = technique_table(shots, players, pose, bounces, floor_points(contacts), timeline.at,
                                {fd.frame: fd.paddles for fd in frames}, cfg, fps, ball=ball, report=tech_report,
                                image_size=image_size)  # fmt: skip
    tech_seconds = time.perf_counter() - tech_start
    if corrections:
        apply_corrections(players, corrections, rallies=rallies, reports=correction_report, kinds={"rally", "score"})
    events = (
        pd.concat(
            [contact_events, rally_end_events(rallies[~rallies.rally_id.isin(inferred)], fps, method="decoder")],
            ignore_index=True,
        )
        .sort_values(["frame", "type"])
        .reset_index(drop=True)
    )
    events["event_id"] = range(1, len(events) + 1)
    became = {json.loads(a).get("contact_id"): e for e, a in zip(events.event_id, events["attrs"], strict=True)}
    contacts["event_id"] = pd.array([became.get(c) for c in contacts.contact_id], dtype="Int64")

    t0 = frames[0].t if frames else 0.0
    match = MatchData(
        players=players,
        ball=ball,
        events=events,
        contacts=contacts,
        shots=shots,
        rallies=rallies,
        pose=pose if pose is not None else empty_table("pose"),
        technique=technique,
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
            "ball_events_seconds": ball_seconds,
            "technique_seconds": tech_seconds,
            "technique_builds": tech_report.get("builds", {}),
            "scorer_config_exempt": scorer.exemptions(cfg),  # Answer 36: drills run the match model
            "clip_mode": effective_mode,
        },
    )
    if meta.roster is None:
        match.info["roster_proposal"] = {**roster_dict(tracker.proposal), "proposed": True}
    review_needed = [r for r in annotate_identity(rallies, players, tracker, fps) if r not in inferred]
    for index, rally in rallies.iterrows():
        own = [] if int(rally.rally_id) in inferred else json.loads(rally.review_flags)  # no players to check there
        flags = own + decoder_flags.get(int(rally.rally_id), []) + score_flags.get(int(rally.rally_id), [])
        if timeline.status == "unlocked":
            flags.append("calibration_unlocked")
        rallies.at[index, "review_flags"] = json.dumps(flags)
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
            flags = json.loads(rallies.at[index, "review_flags"])
            rallies.at[index, "review_flags"] = json.dumps([*flags, "manual_correction"])
    # diagnostic (docs/METRIC3D.md): the players' standing heights as rulers of the calibration's metric scale
    match.info["calibration"]["scale_check"] = scale_check(
        players, boxes if boxes is not None else player_boxes(players, frames, cfg), timeline.at, cfg
    )
    match.metrics = compute_metrics(match, cfg)
    match.metrics["meta"]["clip_mode"] = effective_mode
    match.metrics["score"] = score
    match.metrics["ball_tracking"] = ball_info
    per_side = 1 if meta.mode == "singles" else 2
    match.metrics["tracking"] = {
        "warnings": tracker.warnings,
        "review_needed": review_needed,
        "corrections": sorted(correction_report, key=lambda report: report["index"]),
        "invariants": invariant_counts(
            players, float(cfg.players.max_speed_mps), per_side, float(cfg.players.gate_noise_m)
        ),
    }
    return match


def player_candidates(fd: FrameDetections, ground, image_size: tuple[int, int], cfg: Config) -> list:
    """Player candidates of one frame: foot points through the camera (cut boxes as pseudo feet), court + margins."""
    return make_candidates(fd.persons, ground, image_size, cfg.players, fd.appearance)


def tag_row_changes(before: pd.DataFrame, after: pd.DataFrame, player_id: str) -> dict[str, int]:
    """Observed joint-tag delta for one id; match rows by source frame and pixel foot.

    Shared observations whose id changed count as relabelled, not add/remove.
    Other field changes (including smoothing) are reported separately as updated.
    """
    keys = ["frame", "u", "v"]
    rows = before.merge(after, on=keys, how="outer", suffixes=("_before", "_after"), indicator=True)
    rows = rows[(rows.player_id_before == player_id) | (rows.player_id_after == player_id)]
    shared = rows["_merge"] == "both"
    relabelled = rows.player_id_before != rows.player_id_after
    updated = pd.Series(False, index=rows.index)
    for column in before.columns.difference([*keys, "player_id", "team"]):
        a, b = rows[column + "_before"], rows[column + "_after"]
        updated |= a.ne(b) & ~(a.isna() & b.isna())
    return dict(
        added=int((rows["_merge"] == "right_only").sum()),
        removed=int((rows["_merge"] == "left_only").sum()),
        relabelled=int((shared & relabelled).sum()),
        updated=int((shared & ~relabelled & updated).sum()),
    )


def apply_tags(
    players: pd.DataFrame,
    tracker: Any,
    corrections: list[dict],
    frames: list[FrameDetections],
    cfg: Config,
    mode: str,
    fps: float,
    timeline: Any,
    rallies: pd.DataFrame,
    reports: list[dict],
) -> tuple[pd.DataFrame, Any]:
    """One solve for all matched tags, reusing pure tracklets; preserve the original prefix."""
    from .track.identity import anchor_tracks

    tags, warnings, resets = [], [], {}
    for index, op in enumerate(corrections):
        if op["op"] != "tag":
            continue
        entry = roster_entry(op)
        matched, unmatched = anchor_tracks(tracker.tracklets, Roster([entry]), timeline, cfg.players)
        report = dict(
            index=index,
            op="tag",
            player_id=entry.player_id,
            frame=entry.frame,
            added=0,
            removed=0,
            relabelled=0,
            updated=0,
        )
        reports.append(report)
        if not matched:
            warnings.extend(unmatched)
            report["warning"] = "roster entry unmatched"
            continue
        tags.append((entry, report))
        resets.setdefault(entry.player_id, set()).add(entry.frame)
    if tags:
        entries = sorted((entry for entry, _ in tags), key=lambda e: (e.frame, e.player_id))
        roster = Roster([*tracker.proposal.entries, *entries], tracker.proposal.first_server_team)
        corrected, tracker = track_players(
            frames,
            (),
            cfg,
            roster,
            mode,
            fps,
            timeline,
            rallies,
            resets={pid: sorted(values) for pid, values in resets.items()},
            source_tracks=tracker.source_tracks,
        )
        first = entries[0].frame
        original = players
        players = pd.concat([original[original.frame < first], corrected[corrected.frame >= first]])
        for entry, report in tags:
            stop = min((f for f in resets[entry.player_id] if f > entry.frame), default=frames[-1].frame + 1)
            before = original[original.frame.between(entry.frame, stop - 1)]
            after = players[players.frame.between(entry.frame, stop - 1)]
            report.update(tag_row_changes(before, after, entry.player_id))
            if not any(report[k] for k in ("added", "removed", "relabelled", "updated")):
                report["warning"] = "tag changed no rows"
            elif not ((after.frame == entry.frame) & (after.player_id == entry.player_id)).any():
                report["warning"] = "tag frame has no emitted row (play-area or availability rule)"
            if "warning" in report:
                warnings.append(
                    dict(
                        player_id=entry.player_id, frame_start=entry.frame, frame_end=stop - 1, reason=report["warning"]
                    )
                )
    tracker.warnings.extend(warnings)
    return players, tracker


def apply_corrections(
    players: pd.DataFrame,
    corrections: list[dict],
    *,
    rallies: pd.DataFrame | None = None,
    reports: list[dict] | None = None,
    kinds: set[str] | None = None,
) -> pd.DataFrame:
    """Row edits in recorded order after joint tags, then rally/score metadata."""
    players = players.copy()
    ordered = [(i, op) for i, op in enumerate(corrections) if op["op"] in ("swap", "unknown")]
    ordered += [(i, op) for i, op in enumerate(corrections) if op["op"] in ("rally", "score")]
    for index, op in ordered:
        if kinds is not None and op["op"] not in kinds:
            continue
        report = dict(index=index, op=op["op"], added=0, removed=0, relabelled=0, updated=0)
        if reports is not None:
            reports.append(report)
        if op["op"] in ("rally", "score"):
            if rallies is None or not (rallies.rally_id == op["rally_id"]).any():
                raise ValueError(f"unknown rally_id: {op['rally_id']}")
            mask = rallies.rally_id == op["rally_id"]
            before = rallies.loc[mask].copy()
            if op["op"] == "rally":
                rallies.loc[mask, ["t_start", "t_end", "winner_team"]] = [
                    op["t_start"],
                    op["t_end"],
                    op.get("winner_team"),
                ]
            else:
                rallies.loc[mask, "score_after"] = json.dumps(op["score_after"])
            after = rallies.loc[mask]
            report["rallies_updated"] = int((before.ne(after) & ~(before.isna() & after.isna())).any(axis=1).sum())
            continue
        mask = (players.t >= op["t0"]) & (players.t < op["t1"])
        if op["op"] == "swap":
            a, b = op["ids"]
            report["relabelled"] = int((mask & players.player_id.isin([a, b])).sum())
            players.loc[mask, "player_id"] = players.loc[mask, "player_id"].replace({a: b, b: a})
        elif op["op"] == "unknown":
            report["removed"] = int((mask & (players.player_id == op["player_id"])).sum())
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
    *,
    review: bool = True,
    clip_mode: str = "match",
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
    from .calib.monitor import watch_calibration

    stream = list(watch_calibration(runner.run(frames_iter), image_size, cfg, manual=camera))
    t_detected = time.perf_counter()
    match = analyze_detections(
        stream, info.fps, image_size, cfg, match_meta, camera=camera, corrections=corrections, clip_mode=clip_mode
    )
    if cfg.depth_check.enabled:  # diagnostic (docs/METRIC3D.md §5): a metric depth model audits the camera
        from .calib.depth_check import depth_check, pick_frame

        tl = match.calib_timeline
        match.metrics["calibration"]["depth_check"] = depth_check(path, tl.main_camera(), pick_frame(tl), cfg)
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
        "profile": cfg.detect.get("profile"),  # SPEC v2.29
        "persons_every": runner.every,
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
        "calibration_config": {"court": dict(cfg.court), "calib": dict(cfg.calib)},
        "scorer_config_exempt": match.info.get("scorer_config_exempt", {}),
        "technique_builds": match.info.get("technique_builds", {}),  # SPEC v2.16: each player's own proportions
    }
    match.info["run"] = run_info
    write_json(run_info, out / "run.json")
    if review:
        from .report.review import write_review

        write_review(out, frames=stream, match=match)
    return match


def with_config_format(meta: MatchMeta, cfg: Config) -> MatchMeta:
    """A CLI run's match format comes from the config (`score.scoring`, `score.game_to`; `score.win_by` is read by the
    score itself): e.g. rally scoring to 21 for pirates-women."""
    return replace(meta, scoring=cfg.score.scoring, game_to=int(cfg.score.game_to))


def reanalyze_dir(
    out_dir: str | Path,
    config: Config | Mapping[str, Any] | None = None,
    match_meta: MatchMeta | None = None,
    corrections: list[dict] | None = None,
    *,
    camera: Camera | None = None,
    review: bool = True,
    clip_mode: str | None = None,
) -> MatchData:
    """Re-run `analyze_detections` from DIR/detections.jsonl.gz (+ run.json) and rewrite tables + metrics."""
    import json

    from .io.detections import DETECTIONS_FILE, load_detections
    from .io.writers import read_table, write_json, write_match
    from .report.review import write_review

    out = Path(out_dir)
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    cfg = ensure_config(config)
    size = (int(run["image_size"][0]), int(run["image_size"][1]))
    manual = (
        camera if camera is not None else Camera.from_dict(run["manual_camera"]) if run.get("manual_camera") else None
    )
    meta = match_meta if match_meta is not None else with_config_format(parse_meta(run.get("match_meta", {})), cfg)
    ops = corrections if corrections is not None else run.get("corrections", [])
    stream = list(load_detections(out / DETECTIONS_FILE))
    started = time.perf_counter()
    pose = read_table(out, "pose") if (out / "pose.parquet").exists() else None  # frozen input of `pba pose`
    mode_use = clip_mode if clip_mode is not None else str(run.get("clip_mode") or "match")
    match = analyze_detections(
        stream, float(run["fps_source"]), size, cfg, meta, camera=manual, corrections=ops, pose=pose, clip_mode=mode_use
    )
    elapsed = time.perf_counter() - started
    match.info["video"] = run.get("video")
    match.metrics["meta"]["video"] = run.get("video")
    write_match(match, out)
    run.update(match_meta=meta_dict(meta), corrections=ops, manual_camera=manual.to_dict() if manual else None)
    run["reanalyze_seconds"] = elapsed
    run["ball_events_seconds"] = match.info.get("ball_events_seconds", 0.0)
    run["technique_seconds"] = match.info.get("technique_seconds", 0.0)  # AC-6.4: the stage with and without it
    run["technique_builds"] = match.info.get("technique_builds", {})  # SPEC v2.16: each player's own proportions
    run["calibration_config"] = {"court": dict(cfg.court), "calib": dict(cfg.calib)}
    run["scorer_config_exempt"] = match.info.get("scorer_config_exempt", {})
    write_json(run, out / "run.json")
    if review:
        write_review(out, frames=stream, match=match)
    return match


def reanalyze_technique_dir(
    out_dir: str | Path,
    config: Config | Mapping[str, Any] | None = None,
    match_meta: MatchMeta | None = None,
) -> MatchData:
    """Fast post-pose stage for `pba run`: when `pose` only added TECH_SOURCE rows (never read by events), recompute
    only `technique.parquet` and `metrics.json`, keeping all upstream tables byte-identical."""
    from .io.detections import DETECTIONS_FILE, load_detections
    from .io.writers import read_table, write_json, write_table

    out = Path(out_dir)
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    old_metrics = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    cfg = ensure_config(config)
    size = (int(run["image_size"][0]), int(run["image_size"][1]))
    fps = float(run["fps_source"])
    meta = match_meta if match_meta is not None else with_config_format(parse_meta(run.get("match_meta", {})), cfg)
    manual = Camera.from_dict(run["manual_camera"]) if run.get("manual_camera") else None
    stream = list(load_detections(out / DETECTIONS_FILE))
    timeline = build_timeline(stream, size, cfg, manual=manual)
    tables = {n: read_table(out, n) for n in ("players", "ball", "events", "contacts", "shots", "rallies", "pose")}
    bounces = tables["events"][tables["events"].type == "bounce"]
    started = time.perf_counter()
    tech_report: dict = {}
    technique = technique_table(
        tables["shots"],
        tables["players"],
        tables["pose"],
        bounces,
        floor_points(tables["contacts"]),
        timeline.at,
        {fd.frame: fd.paddles for fd in stream},
        cfg,
        fps,
        ball=tables["ball"],
        report=tech_report,
        image_size=size,
    )
    tech_s = time.perf_counter() - started
    t0 = stream[0].t if stream else 0.0
    duration_s = float(stream[-1].t - t0) if stream else float(old_metrics.get("meta", {}).get("duration_s") or 0.0)
    match = MatchData(
        players=tables["players"],
        ball=tables["ball"],
        events=tables["events"],
        contacts=tables["contacts"],
        shots=tables["shots"],
        rallies=tables["rallies"],
        pose=tables["pose"],
        technique=technique,
        camera=timeline.main_camera(),
        meta=meta,
        calib_timeline=timeline,
        info={
            "video": run.get("video"),
            "fps": fps,
            "image_size": [size[0], size[1]],
            "n_frames": len(stream),
            "duration_s": duration_s,
            "calibration": timeline.summary(),
            "calibration_detail": timeline.detail(),
            "corrections": run.get("corrections") or [],
            "technique_seconds": tech_s,
            "technique_builds": tech_report.get("builds", {}),
        },
    )
    match.metrics = compute_metrics(match, cfg)
    match.metrics["meta"]["video"] = run.get("video")
    for k in ("score", "ball_tracking", "tracking"):
        if k in old_metrics:
            match.metrics[k] = old_metrics[k]
    write_table(technique, "technique", out)
    write_json(match.metrics, out / "metrics.json")
    run["technique_seconds"] = tech_s
    run["technique_builds"] = tech_report.get("builds", {})
    write_json(run, out / "run.json")
    return match
