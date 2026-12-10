"""Evaluation harness (`pba eval`, Stage 0 S0-1, DECISIONS D48 & D49).

Two tiers:
- Tier 0 (< 30 s): pure-logic unit tests via pytest.
- Tier 1 (target < 3 min on W): from frozen D-PUB detections + cached players tables, re-run only the
  `events -> rallies -> score` stages through the exact same code path as `pba run` (no event pose),
  unperturbed and under the robustness set (three zero-mean jitter seeds + M8 round 2 real FP16 /
  every-3rd-frame detections where kept). Computes the QC probe metrics, per-clip robustness figures,
  per-stage timings, and the flip list (every rally whose end or winner changes under perturbation).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .calib.camera import Camera
from .calib.manual import calibrate_from_points
from .calib.timeline import build_timeline
from .config import Config, load_config
from .events.hits import track_contacts
from .events.outcome import apply as point_outcomes
from .events.rally import rally_end_events
from .events.rally_decode import decoded
from .geometry import COURT_LENGTH_M, NET_Y_M, NVZ_DEPTH_M
from .io.detections import DETECTIONS_FILE, load_detections
from .io.roster import load_roster, parse_meta
from .physics.flights import reconstruct
from .track import kalman as kf
from .track.ball import track_ball_2d
from .track.candidates import ground_covariances
from .types import Box, FrameDetections, MatchMeta

CLIPS: tuple[str, ...] = ("pirates-orlando-men", "pirates-daytona", "pirates-women")
DEFAULT_SEEDS: tuple[int, ...] = (1, 2, 3)
SIGMA_BALL_PX = 1.0
SIGMA_PERSON_PX = 3.0
SIGMA_CONF = 0.005
END_FLIP_TOL_S = 0.25

# Pure-logic unit tests (no ffmpeg, video decode, torch/YOLO inference, Playwright or HTTP server).
# Tuned to finish well under 30 s on W.
TIER0_TESTS: tuple[str, ...] = (
    "tests/unit/test_ball_paths.py",
    "tests/unit/test_ball_storage.py",
    "tests/unit/test_calib.py",
    "tests/unit/test_config.py",
    "tests/unit/test_contact_handling.py",
    "tests/unit/test_contact_turns.py",
    "tests/unit/test_contact_types.py",
    "tests/unit/test_contacts.py",
    "tests/unit/test_eval.py",
    "tests/unit/test_fill.py",
    "tests/unit/test_geometry.py",
    "tests/unit/test_identity_activity.py",
    "tests/unit/test_identity_outputs.py",
    "tests/unit/test_identity_segments.py",
    "tests/unit/test_interp.py",
    "tests/unit/test_kpis.py",
    "tests/unit/test_last_kpis.py",
    "tests/unit/test_outcome.py",
    "tests/unit/test_players.py",
    "tests/unit/test_profile.py",
    "tests/unit/test_rally_decode.py",
    "tests/unit/test_roster_contract.py",
    "tests/unit/test_row_uncertainty.py",
    "tests/unit/test_score_engine.py",
    "tests/unit/test_scorer.py",
    "tests/unit/test_shot_columns.py",
    "tests/unit/test_shot_kpis.py",
    "tests/unit/test_shot_types.py",
    "tests/unit/test_trends.py",
)

_LOCO_SCORER: dict[str, str] = {
    "pirates-daytona": "tools/scorer_loco/scorer_orlando.json",
    "pirates-orlando-men": "tools/scorer_loco/scorer_daytona.json",
}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------------------------------------- Tier 0
def run_tier0(root: Path | None = None, workers: int | None = None) -> dict[str, Any]:
    """Run pure-logic unit tests (target < 30 s)."""
    base = Path(root) if root is not None else repo_root()
    files = [f for f in TIER0_TESTS if (base / f).is_file()]
    cmd = [sys.executable, "-m", "pytest", "-q", "--no-header"]
    n_workers = min(6, os.cpu_count() or 1) if workers is None else int(workers)
    if n_workers > 1:
        try:
            import xdist  # noqa: F401

            cmd += ["-n", str(n_workers), "--dist", "loadfile"]
        except ImportError:
            pass
    cmd += files
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=base, capture_output=True, text=True, encoding="utf-8", errors="replace")
    elapsed = round(time.perf_counter() - t0, 2)
    summary_line = ""
    for line in reversed(proc.stdout.splitlines()):
        if "passed" in line or "failed" in line or "error" in line:
            summary_line = line.strip()
            break

    def _count(word: str) -> int:
        m = re.search(rf"(\d+)\s+{word}", summary_line)
        return int(m.group(1)) if m else 0

    return {
        "returncode": int(proc.returncode),
        "seconds": elapsed,
        "passed": _count("passed"),
        "failed": _count("failed"),
        "skipped": _count("skipped"),
        "errors": _count("error"),
        "n_files": len(files),
        "summary": summary_line,
        "output": (proc.stdout + proc.stderr)[-4000:] if proc.returncode else "",
    }


# ---------------------------------------------------------------------------------------------------- Perturbation
def _jitter_boxes(boxes: list[Box], rng: np.random.Generator, sigma_px: float, sigma_conf: float) -> list[Box]:
    if not boxes:
        return []
    n = len(boxes)
    dx = rng.normal(0.0, sigma_px, size=n)
    dy = rng.normal(0.0, sigma_px, size=n)
    dc = rng.normal(0.0, sigma_conf, size=n)
    return [
        Box(
            float(b.x1 + dx[i]),
            float(b.y1 + dy[i]),
            float(b.x2 + dx[i]),
            float(b.y2 + dy[i]),
            float(min(1.0, max(0.0, b.conf + dc[i]))),
        )
        for i, b in enumerate(boxes)
    ]


def perturb_frames(
    frames: list[FrameDetections],
    seed: int,
    sigma_ball_px: float = SIGMA_BALL_PX,
    sigma_person_px: float = SIGMA_PERSON_PX,
    sigma_conf: float = SIGMA_CONF,
) -> list[FrameDetections]:
    """Return a copy of `frames` with deterministic zero-mean jitter on balls and persons."""
    rng = np.random.default_rng(int(seed))
    out: list[FrameDetections] = []
    for fd in frames:
        out.append(
            replace(
                fd,
                balls=_jitter_boxes(fd.balls, rng, sigma_ball_px, sigma_conf),
                persons=_jitter_boxes(fd.persons, rng, sigma_person_px, sigma_conf),
            )
        )
    return out


def perturb_players(
    players: pd.DataFrame,
    camera: Camera,
    image_size: tuple[int, int],
    cfg: Config,
    seed: int,
    sigma_person_px: float = SIGMA_PERSON_PX,
    sigma_conf: float = SIGMA_CONF,
) -> pd.DataFrame:
    """Perturb cached players' foot pixels by N(0, sigma_person_px), reproject, and RTS-smooth x/y/speed."""
    if players.empty:
        return players.copy()
    # Independent stream derived from seed so frame and player noise never correlate artificially.
    rng = np.random.default_rng(int(seed) * 1_000_003 + 17)
    df = players.copy()
    w, h = float(image_size[0]), float(image_size[1])
    u = df["u"].to_numpy(dtype=float) + rng.normal(0.0, sigma_person_px, size=len(df))
    v = df["v"].to_numpy(dtype=float) + rng.normal(0.0, sigma_person_px, size=len(df))
    u = np.clip(u, 0.0, max(0.0, w - 1.0))
    v = np.clip(v, 0.0, max(0.0, h - 1.0))
    uv = np.column_stack([u, v])
    xy_raw = camera.image_to_ground(uv)
    orig_xy = df[["x", "y"]].to_numpy(dtype=float)
    bad = ~np.isfinite(xy_raw).all(axis=1)
    xy_raw[bad] = orig_xy[bad]
    sigma_eff = max(float(cfg.players.meas_sigma_px), float(sigma_person_px))
    covs = ground_covariances(camera, uv, sigma_eff, float(cfg.players.meas_sigma_min_m))
    conf = df["conf"].to_numpy(dtype=float)
    finite_c = np.isfinite(conf)
    conf[finite_c] = np.clip(conf[finite_c] + rng.normal(0.0, sigma_conf, size=int(finite_c.sum())), 0.0, 1.0)
    df["u"], df["v"], df["conf"] = u, v, conf

    max_gap = float(cfg.players.max_gap_s)
    smooth_q = float(cfg.players.smooth_q)
    max_speed = float(cfg.players.max_speed_mps)
    init_v = max_speed / float(cfg.players.gate_mahal_sigma)

    x_out = orig_xy[:, 0].copy()
    y_out = orig_xy[:, 1].copy()
    spd_out = df["speed"].to_numpy(dtype=float).copy()

    for _, grp in df.groupby("player_id", sort=False):
        idx = grp.index.to_numpy()
        order = np.argsort(grp["frame"].to_numpy(dtype=np.int64), kind="stable")
        idx = idx[order]
        ts = grp["t"].to_numpy(dtype=float)[order]
        if len(ts) == 0:
            continue
        splits = np.flatnonzero(np.diff(ts) > max_gap) + 1
        for part in np.split(idx, splits):
            if len(part) < 2:
                x_out[part], y_out[part] = xy_raw[part, 0], xy_raw[part, 1]
                continue
            pt = df.loc[part, "t"].to_numpy(dtype=float)
            s, _ = kf.rts_smooth(pt, xy_raw[part], covs[part], smooth_q, init_v)
            x_out[part] = s[:, 0]
            y_out[part] = s[:, 1]
            spd = np.hypot(s[:, 2], s[:, 3])
            spd_out[part] = np.where(spd <= max_speed, spd, np.nan)

    df["x"], df["y"], df["speed"] = x_out, y_out, spd_out
    return df


# ------------------------------------------------------------------------------------- Events -> Rallies -> Score
def run_events_stages(
    frames: list[FrameDetections],
    players: pd.DataFrame,
    camera: Camera,
    image_size: tuple[int, int],
    fps: float,
    meta: MatchMeta,
    cfg: Config,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, float]]:
    """Run only events -> rallies -> score through the exact same code path as `pba run` (pose=None)."""
    timings: dict[str, float] = {}
    t0 = time.perf_counter()
    timeline = build_timeline(frames, image_size, cfg, manual=camera)
    timings["timeline"] = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    initial_ball = track_ball_2d(
        [fd.frame for fd in frames], [fd.t for fd in frames], [fd.balls for fd in frames], image_size, cfg
    )
    timings["ball2d"] = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    ball, candidates, _ball_info = track_contacts(
        frames, players, timeline, image_size, cfg, baseline=initial_ball, pose=None
    )
    timings["contacts"] = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    ball, contacts, contact_events, shots, _fit_info = reconstruct(
        ball, candidates, players, frames, timeline, cfg, pose=None, keep_arcs=True
    )
    timings["reconstruct"] = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    contact_events, shots, rallies = decoded(contacts, contact_events, shots, players, cfg, ball, frames)
    timings["decode"] = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    ankle_h = float(cfg.pose.ankle_height_m)

    def ground(frame: int, uv: Any) -> Any:
        cam = timeline.at(frame)
        return cam.image_to_plane(uv, ankle_h) if isinstance(cam, Camera) else None

    def cam_at(frame: int) -> Camera | None:
        cam = timeline.at(frame)
        return cam if isinstance(cam, Camera) else None

    shots, rallies, _score, score_flags = point_outcomes(
        shots, rallies, contact_events, contacts, players, meta, cfg, pose=None, ground=ground, ball=ball, camera=cam_at
    )
    inferred = {rid for rid, flags in score_flags.items() if "inferred" in flags}
    events = (
        pd.concat(
            [contact_events, rally_end_events(rallies[~rallies.rally_id.isin(inferred)], fps, method="decoder")],
            ignore_index=True,
        )
        .sort_values(["frame", "type"])
        .reset_index(drop=True)
    )
    events["event_id"] = range(1, len(events) + 1)
    timings["outcome"] = round(time.perf_counter() - t0, 3)
    return rallies, events, shots, timings


# ---------------------------------------------------------------------------------- QC Probe Metrics (exact parity)
def score_metrics(
    rallies: pd.DataFrame, events: pd.DataFrame, timeline_doc: dict[str, Any], score_doc: dict[str, Any] | None
) -> dict[str, Any]:
    """Exact port of qc/probes/m3/pub_score.py metrics."""
    if score_doc is None:
        return {
            "end_matched": None,
            "one_per_point": None,
            "winner": None,
            "winner_ok": None,
            "winner_total": None,
            "server": None,
            "server_ok": None,
            "server_total": None,
            "dead_after": None,
        }
    spans = [
        (e["t0"], e["t1"])
        for e in timeline_doc["events"]
        if e["kind"] in ("intro", "insert", "outro", "overlay", "end_change") and e.get("t0") is not None
    ]
    cuts = [e["t"] for e in timeline_doc["events"] if e["kind"] == "jump_cut"]

    def bad(t: float) -> bool:
        return t < 20.0 or any(a - 1.0 <= t <= b + 1.0 for a, b in spans)

    def broken(t0: float, t1: float) -> bool:
        return any(t0 < c < t1 for c in cuts) or any(a < t1 and b > t0 for a, b in spans)

    ev = events[events.type.isin(["hit", "bounce"])]
    ch = [c for c in score_doc["changes_s"] if not bad(c)]
    ends = rallies.t_end.to_numpy(dtype=float) if len(rallies) else np.array([], dtype=float)
    starts = rallies.t_start.to_numpy(dtype=float) if len(rallies) else np.array([], dtype=float)
    matched = [bool(((ends >= c - 3.0) & (ends <= c + 2.0)).any()) for c in ch]
    dead = [int(((ev.t > c + 1.0) & (ev.t < c + 4.0)).sum()) for c in ch]
    per = [
        int(((starts > c0 + 1.0) & (starts < c1 - 1.0)).sum())
        for c0, c1 in zip(ch[:-1], ch[1:], strict=False)
        if not broken(c0, c1)
    ]
    n = max(len(ch), 1)
    end_matched = sum(matched) / n
    one_per_point = float(np.mean([k == 1 for k in per])) if per else None
    dead_after = sum(dead) / n

    winner_rate: float | None = None
    winner_ok: int | None = None
    winner_total: int | None = None
    server_rate: float | None = None
    server_ok: int | None = None
    server_total: int | None = None

    states = score_doc.get("states")
    if states:
        fmt = score_doc.get("format", {}).get("scoring", "sideout")
        tm = score_doc["teams"]
        team_of = {name: team for team, names in tm.items() for name in names}
        allc = score_doc["changes_s"]
        outcome: dict[float, str] = {}
        for i, c in enumerate(allc):
            s0, s1 = states[i], states[i + 1]
            d = (s1[0] - s0[0], s1[1] - s0[1])
            if fmt == "rally":
                if d in ((1, 0), (0, 1)):
                    outcome[c] = "A" if d == (1, 0) else "B"
            elif list(s0) != list(s1):
                serving = team_of[s0[2]]
                other = "B" if serving == "A" else "A"
                gain = d[0] if serving == "A" else d[1]
                outcome[c] = serving if gain == 1 else other
        pts = [c for c in ch if c in outcome]
        ids = score_doc.get("player_ids")
        if ids:
            letter = {t: {ids[name][0] for name in ns} for t, ns in tm.items()}
            to_fix = {next(iter(v)): t for t, v in letter.items()}
        else:
            votes = []
            for c in pts:
                nxt = [c1 for c1 in allc if c1 > c]
                hi = nxt[0] if nxt else np.inf
                q = rallies[(rallies.t_start > c) & (rallies.t_start < hi) & rallies.server_id.notna()]
                if len(q):
                    votes.append((str(q.iloc[0].server_id)[0], outcome[c]))
            same = sum(b == f for b, f in votes)
            to_fix = {"A": "A", "B": "B"} if same >= len(votes) - same else {"A": "B", "B": "A"}
        ok_w = 0
        srv: list[bool] = []
        for c in pts:
            i = allc.index(c)
            lo = allc[i - 1] + 2.0 if i else -np.inf
            m = rallies[(rallies.t_end > lo) & (rallies.t_end <= c + 2.0)].sort_values("t_end")
            w = m.iloc[-1].winner_team if len(m) else None
            got = to_fix.get(str(w)) if isinstance(w, str) and w in to_fix else None
            ok_w += int(got == outcome[c])
            if ids and fmt == "sideout":
                lo_s = allc[i - 1] if i else 0.0
                q = rallies[(rallies.t_start > lo_s + 1.0) & (rallies.t_start < c - 1.0) & rallies.server_id.notna()]
                if len(q) and not broken(lo_s, c):
                    srv.append(str(q.iloc[0].server_id) == ids[states[i][2]])
        winner_ok = int(ok_w)
        winner_total = len(pts)
        winner_rate = ok_w / max(len(pts), 1)
        if srv:
            server_ok = int(sum(srv))
            server_total = len(srv)
            server_rate = float(np.mean(srv))

    return {
        "end_matched": round(float(end_matched), 4),
        "n_end_matched": int(sum(matched)),
        "n_changes": len(ch),
        "one_per_point": round(float(one_per_point), 4) if one_per_point is not None else None,
        "n_one_per_point": int(sum(k == 1 for k in per)),
        "n_points": len(per),
        "winner": round(float(winner_rate), 4) if winner_rate is not None else None,
        "winner_ok": winner_ok,
        "winner_total": winner_total,
        "server": round(float(server_rate), 4) if server_rate is not None else None,
        "server_ok": server_ok,
        "server_total": server_total,
        "dead_after": round(float(dead_after), 4),
    }


def crossings_metrics(events: pd.DataFrame, players: pd.DataFrame, timeline_doc: dict[str, Any]) -> dict[str, Any]:
    """Exact port of qc/probes/m3/pub_crossings.py."""
    side_min, gap_max = 0.5, 4.0
    skip = [
        (e["t0"], e["t1"])
        for e in timeline_doc["events"]
        if e["kind"] in ("insert", "outro", "overlay", "end_change") and e.get("t0") is not None
    ]
    cuts = [e["t"] for e in timeline_doc["events"] if e["kind"] == "jump_cut" and e.get("t") is not None]

    def excluded(t: float) -> bool:
        return t < 20.0 or any(a - 1.0 <= t < b + 1.0 for a, b in skip)

    pos = {pid: g.set_index("frame")[["y"]] for pid, g in players.groupby("player_id")}
    frames_of = {pid: np.sort(g.frame.to_numpy()) for pid, g in players.groupby("player_id")}
    fps = float(players.frame.max() / players.t.max()) if len(players) and players.t.max() > 0 else 30.0

    def unseen_on_side(side_sign: float, f0: int, f1: int) -> bool:
        for pid, fr in frames_of.items():
            inside = int(((fr > f0) & (fr < f1)).sum())
            if inside >= 0.5 * max(f1 - f0 - 1, 1):
                continue
            near = fr[(fr > f0 - 10 * fps) & (fr < f1 + 10 * fps)]
            if not len(near):
                continue
            k = near[int(np.argmin(np.minimum(np.abs(near - f0), np.abs(near - f1))))]
            if np.sign(pos[pid].loc[k, "y"] - NET_Y_M) == side_sign:
                return True
        return False

    def player_side(pid: Any, frame: int) -> int:
        g = pos.get(pid)
        if g is None:
            return 0
        for k in (0, -1, 1, -2, 2, -4, 4):
            if frame + k in g.index:
                return int(np.sign(g.loc[frame + k, "y"] - NET_Y_M))
        return 0

    b = events[(events.type == "bounce") & events.x.between(-1.0, 7.096) & events.y.between(-1.0, 14.41)].sort_values(
        "frame"
    )
    b = b[[not excluded(float(t)) for t in b.t]].reset_index(drop=True)
    side = np.sign(b.y.to_numpy(dtype=float) - NET_Y_M) * (np.abs(b.y.to_numpy(dtype=float) - NET_Y_M) >= side_min)
    hits = events[events.type == "hit"].sort_values("frame")
    counts: Counter[str] = Counter()
    total = 0
    for i in range(len(b) - 1):
        r0, r1, s0, s1 = b.iloc[i], b.iloc[i + 1], side[i], side[i + 1]
        if s0 == 0 or s1 == 0 or s0 == s1 or r1.t - r0.t > gap_max or any(r0.t <= c < r1.t for c in cuts):
            continue
        total += 1
        h = hits[(hits.frame > r0.frame) & (hits.frame < r1.frame)]
        sides = [player_side(p, int(f)) for p, f in zip(h.player_id, h.frame, strict=True)]
        verdict = "explained" if s0 in sides else ("wrong side" if len(h) else "unexplained")
        if verdict != "explained" and unseen_on_side(float(s0), int(r0.frame), int(r1.frame)):
            verdict = "hitter side unseen"
        counts[verdict] += 1
    denom = max(total - counts["hitter side unseen"], 1)
    return {
        "crossings": round(counts["explained"] / denom, 4),
        "crossings_explained": int(counts["explained"]),
        "crossings_total": int(denom),
    }


def rallies_metrics(
    rallies: pd.DataFrame, events: pd.DataFrame, players: pd.DataFrame, timeline_doc: dict[str, Any]
) -> dict[str, Any]:
    """Exact port of qc/probes/m3/pub_rallies.py."""
    skip = [
        (e["t0"], e["t1"])
        for e in timeline_doc["events"]
        if e["kind"] in ("insert", "outro", "overlay", "end_change") and e.get("t0") is not None
    ]

    def excluded(t: float) -> bool:
        return t < 20.0 or any(a - 1.0 <= t < b + 1.0 for a, b in skip)

    ev = events[events.type.isin(["hit", "bounce"])].sort_values("frame")
    by = {p: g.set_index("frame") for p, g in players.groupby("player_id")}

    def y_of(pid: Any, frame: int) -> float:
        g = by.get(pid)
        if g is None or not len(g):
            return float("nan")
        idx = g.index.to_numpy()
        k = idx[int(np.argmin(np.abs(idx - frame)))]
        return float(g.loc[k, "y"]) if abs(k - frame) <= 10 else float("nan")

    n = behind = lands = 0
    for r in rallies.itertuples():
        m = (ev.t >= r.t_start - 1e-6).to_numpy() & (ev.t <= r.t_end + 1e-6).to_numpy()
        if excluded(float(r.t_start)):
            continue
        e = ev[m]
        if not len(e):
            continue
        n += 1
        f = e.iloc[0]
        if f.type != "hit":
            continue
        y = y_of(f.player_id, int(f.frame))
        if not np.isfinite(y) or not (y < 0.5 or y > COURT_LENGTH_M - 0.5):
            continue
        behind += 1
        rest = e.iloc[1:]
        nxt = rest.iloc[0] if len(rest) else None
        if (
            nxt is not None
            and nxt.type == "bounce"
            and np.sign(nxt.y - NET_Y_M) == -np.sign(y - NET_Y_M)
            and abs(nxt.y - NET_Y_M) > NVZ_DEPTH_M
        ):
            lands += 1
    denom = max(n, 1)
    return {
        "serve_from_behind": round(behind / denom, 4),
        "serve_behind_ok": int(behind),
        "serve_behind_total": int(n),
        "serve_lands": round(lands / denom, 4),
    }


# ------------------------------------------------------------------------------------------------------- Flip list
def _clean_str(val: Any) -> str | None:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    s = str(val).strip()
    return s if s and s.lower() != "nan" else None


def compute_flips(
    base_rallies: pd.DataFrame,
    var_rallies: pd.DataFrame,
    clip: str,
    variant: str,
    end_tol_s: float = END_FLIP_TOL_S,
) -> list[dict[str, Any]]:
    """Every rally whose end or winner changes under a perturbation, with end time and end_reason before/after."""
    b_rows = list(base_rallies.sort_values(["t_start", "t_end"]).itertuples(index=False))
    v_rows = list(var_rallies.sort_values(["t_start", "t_end"]).itertuples(index=False))

    # Pair rallies 1-to-1 by strongest temporal overlap (or start/end proximity for zero-length/inferred rallies).
    pairs: list[tuple[float, int, int]] = []
    for i, b in enumerate(b_rows):
        for j, v in enumerate(v_rows):
            ov = min(float(b.t_end), float(v.t_end)) - max(float(b.t_start), float(v.t_start))
            if ov > 0.0:
                pairs.append((ov + 10.0, i, j))
            elif abs(float(b.t_start) - float(v.t_start)) <= 2.5 and abs(float(b.t_end) - float(v.t_end)) <= 2.5:
                dist = abs(float(b.t_start) - float(v.t_start)) + abs(float(b.t_end) - float(v.t_end))
                pairs.append((5.0 - dist, i, j))
    pairs.sort(key=lambda x: x[0], reverse=True)
    matched_b: dict[int, int] = {}
    used_v: set[int] = set()
    for _, i, j in pairs:
        if i not in matched_b and j not in used_v:
            matched_b[i] = j
            used_v.add(j)

    flips: list[dict[str, Any]] = []
    for i, b in enumerate(b_rows):
        b_reason = _clean_str(getattr(b, "end_reason", None)) or "unknown"
        b_win = _clean_str(getattr(b, "winner_team", None))
        b_end = round(float(b.t_end), 2)
        b_start = round(float(b.t_start), 2)
        if i not in matched_b:
            dur = float(b.t_end) - float(b.t_start)
            cause = (
                "dropped_inferred_point" if dur <= 0.05 else ("dropped_short_rally" if dur <= 4.0 else "dropped_rally")
            )
            flips.append(
                {
                    "clip": clip,
                    "variant": variant,
                    "kind": "dropped",
                    "cause": cause,
                    "rally_id_before": int(b.rally_id),
                    "rally_id_after": None,
                    "t_start_before": b_start,
                    "t_end_before": b_end,
                    "end_reason_before": b_reason,
                    "winner_before": b_win,
                    "t_start_after": None,
                    "t_end_after": None,
                    "end_reason_after": "missing",
                    "winner_after": None,
                    "delta_end_s": None,
                }
            )
            continue
        v = v_rows[matched_b[i]]
        v_reason = _clean_str(getattr(v, "end_reason", None)) or "unknown"
        v_win = _clean_str(getattr(v, "winner_team", None))
        v_end = round(float(v.t_end), 2)
        v_start = round(float(v.t_start), 2)
        dt_end = round(float(v.t_end) - float(b.t_end), 2)
        end_changed = abs(dt_end) > end_tol_s or (b_reason != v_reason and abs(dt_end) > 0.05)
        win_changed = b_win != v_win
        if not end_changed and not win_changed:
            continue
        if end_changed and win_changed:
            kind = "end_and_winner"
        elif end_changed:
            kind = "end_moved"
        else:
            kind = "winner_changed"
        if dt_end < -end_tol_s:
            cause = f"ended_early:{b_reason}->{v_reason}"
        elif dt_end > end_tol_s:
            cause = f"ran_on_past_end:{b_reason}->{v_reason}"
        elif b_reason != v_reason:
            cause = f"end_reason_flip:{b_reason}->{v_reason}"
        else:
            cause = f"winner_flip_same_end:{b_reason}"
        flips.append(
            {
                "clip": clip,
                "variant": variant,
                "kind": kind,
                "cause": cause,
                "rally_id_before": int(b.rally_id),
                "rally_id_after": int(v.rally_id),
                "t_start_before": b_start,
                "t_end_before": b_end,
                "end_reason_before": b_reason,
                "winner_before": b_win,
                "t_start_after": v_start,
                "t_end_after": v_end,
                "end_reason_after": v_reason,
                "winner_after": v_win,
                "delta_end_s": dt_end,
            }
        )

    for j, v in enumerate(v_rows):
        if j in used_v:
            continue
        v_reason = _clean_str(getattr(v, "end_reason", None)) or "unknown"
        v_win = _clean_str(getattr(v, "winner_team", None))
        v_end = round(float(v.t_end), 2)
        v_start = round(float(v.t_start), 2)
        dur = float(v.t_end) - float(v.t_start)
        cause = "added_inferred_point" if dur <= 0.05 else "added_or_split_rally"
        flips.append(
            {
                "clip": clip,
                "variant": variant,
                "kind": "added",
                "cause": cause,
                "rally_id_before": None,
                "rally_id_after": int(v.rally_id),
                "t_start_before": None,
                "t_end_before": None,
                "end_reason_before": "missing",
                "winner_before": None,
                "t_start_after": v_start,
                "t_end_after": v_end,
                "end_reason_after": v_reason,
                "winner_after": v_win,
                "delta_end_s": None,
            }
        )

    flips.sort(key=lambda r: (r["t_end_before"] if r["t_end_before"] is not None else r["t_end_after"] or 0.0))
    return flips


# --------------------------------------------------------------------------------------------- Clip Worker & Tier 1
def _load_clip_config(clip: str, run_dir: Path, root: Path) -> Config:
    scorer_yaml = run_dir / "scorer.yaml"
    overrides: dict[str, Any] = {}
    if clip == "pirates-women":
        overrides["score"] = {"scoring": "rally", "game_to": 21, "win_by": 1}
    if scorer_yaml.is_file():
        cfg = load_config(scorer_yaml, overrides=overrides or None)
        model_path = Path(str(cfg.scorer.model))
        if not model_path.is_file() and clip in _LOCO_SCORER:
            fallback = root / _LOCO_SCORER[clip]
            if fallback.is_file():
                overrides["scorer"] = {"model": str(fallback)}
                cfg = load_config(scorer_yaml, overrides=overrides)
        return cfg
    if clip in _LOCO_SCORER:
        loco = root / _LOCO_SCORER[clip]
        if loco.is_file():
            overrides["scorer"] = {"model": str(loco)}
    return load_config(overrides=overrides or None)


def _load_clip_meta_and_camera(
    clip: str, run_dir: Path, fixtures_dir: Path, cfg: Config
) -> tuple[float, tuple[int, int], Camera, MatchMeta]:
    run_meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    fps = float(run_meta["fps_source"])
    image_size = (int(run_meta["image_size"][0]), int(run_meta["image_size"][1]))
    if run_meta.get("manual_camera"):
        cam = Camera.from_dict(run_meta["manual_camera"])
    else:
        pts_file = fixtures_dir / f"{clip}_points.json"
        pts = json.loads(pts_file.read_text(encoding="utf-8"))
        cam = calibrate_from_points(pts, image_size, cfg)
    meta = parse_meta(run_meta.get("match_meta"))
    if clip == "pirates-women":
        meta = replace(meta, scoring="rally", game_to=21)
    elif meta.roster is None:
        roster_file = fixtures_dir / f"{clip}_roster.json"
        if roster_file.is_file():
            meta = replace(meta, roster=load_roster(roster_file))
    return fps, image_size, cam, meta


def _eval_single_variant(task: dict[str, Any]) -> dict[str, Any]:
    """Run one (clip, variant) evaluation inside a worker process."""
    clip = task["clip"]
    variant = task["variant"]
    run_dir = Path(task["run_dir"])
    fixtures_dir = Path(task["fixtures_dir"])
    root = Path(task["root"])
    seed = task.get("seed")

    t_all = time.perf_counter()
    cfg = _load_clip_config(clip, run_dir, root)
    fps, image_size, cam, meta = _load_clip_meta_and_camera(clip, run_dir, fixtures_dir, cfg)
    t_load0 = time.perf_counter()
    players = pd.read_parquet(run_dir / "players.parquet")
    frames = sorted(load_detections(run_dir / DETECTIONS_FILE), key=lambda fd: fd.frame)
    t_read = round(time.perf_counter() - t_load0, 3)

    t_pert = 0.0
    if seed is not None:
        tp0 = time.perf_counter()
        frames = perturb_frames(
            frames,
            seed=int(seed),
            sigma_ball_px=float(task["sigma_ball_px"]),
            sigma_person_px=float(task["sigma_person_px"]),
            sigma_conf=float(task["sigma_conf"]),
        )
        players = perturb_players(
            players,
            cam,
            image_size,
            cfg,
            seed=int(seed),
            sigma_person_px=float(task["sigma_person_px"]),
            sigma_conf=float(task["sigma_conf"]),
        )
        t_pert = round(time.perf_counter() - tp0, 3)

    rallies, events, shots, stage_s = run_events_stages(frames, players, cam, image_size, fps, meta, cfg)
    stage_s = {"read_det": t_read, "perturb": t_pert, **stage_s}

    tl_doc = json.loads((fixtures_dir / f"{clip}_timeline.json").read_text(encoding="utf-8"))
    sc_path = fixtures_dir / f"{clip}_score.json"
    sc_doc = json.loads(sc_path.read_text(encoding="utf-8")) if sc_path.is_file() else None

    metrics = {
        **score_metrics(rallies, events, tl_doc, sc_doc),
        **crossings_metrics(events, players, tl_doc),
        **rallies_metrics(rallies, events, players, tl_doc),
        "n_rallies": int(len(rallies)),
        "n_shots": int(len(shots)),
    }
    rally_summary = [
        {
            "rally_id": int(r.rally_id),
            "t_start": float(r.t_start),
            "t_end": float(r.t_end),
            "end_reason": _clean_str(getattr(r, "end_reason", None)),
            "winner_team": _clean_str(getattr(r, "winner_team", None)),
        }
        for r in rallies.itertuples(index=False)
    ]
    return {
        "clip": clip,
        "variant": variant,
        "metrics": metrics,
        "seconds": round(time.perf_counter() - t_all, 3),
        "stage_seconds": stage_s,
        "rallies": rally_summary,
    }


def _clip_robustness(base: dict[str, Any], variants: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Largest |delta| of end_matched and one_per_point (plus crossings / serve_from_behind) over the robustness set."""
    keys = ("end_matched", "one_per_point", "crossings", "serve_from_behind")
    deltas: dict[str, float | None] = {}
    worst_var: dict[str, str | None] = {}
    for key in keys:
        bv = base.get(key)
        if bv is None:
            deltas[key] = None
            worst_var[key] = None
            continue
        best_d, best_v = 0.0, None
        for vname, vdoc in variants.items():
            vv = vdoc["metrics"].get(key)
            if vv is None:
                continue
            d = abs(float(vv) - float(bv))
            if best_v is None or d > best_d:
                best_d, best_v = d, vname
        deltas[key] = round(best_d, 4) if best_v is not None else None
        worst_var[key] = best_v
    primary = [d for d in (deltas["end_matched"], deltas["one_per_point"]) if d is not None]
    return {
        "max_abs_delta_end_matched": deltas["end_matched"],
        "max_abs_delta_one_per_point": deltas["one_per_point"],
        "robustness": round(max(primary), 4) if primary else None,
        "max_abs_delta_crossings": deltas["crossings"],
        "max_abs_delta_serve_from_behind": deltas["serve_from_behind"],
        "worst_variant": worst_var,
    }


def run_tier1(
    runs_dir: str | Path | None = None,
    m8r2_dir: str | Path | None = None,
    fixtures_dir: str | Path | None = None,
    clips: tuple[str, ...] | list[str] = CLIPS,
    seeds: tuple[int, ...] | list[int] = DEFAULT_SEEDS,
    workers: int | None = None,
    include_m8r2: bool = True,
    sigma_ball_px: float = SIGMA_BALL_PX,
    sigma_person_px: float = SIGMA_PERSON_PX,
    sigma_conf: float = SIGMA_CONF,
) -> dict[str, Any]:
    """Run Tier 1 across D-PUB clips: unperturbed + jitter seeds + M8r2 fast detections (where kept)."""
    root = repo_root()
    rdir = Path(runs_dir) if runs_dir is not None else root / "runs" / "m7r4" / "final"
    mdir = Path(m8r2_dir) if m8r2_dir is not None else root / "runs" / "m8r2" / "final"
    fdir = Path(fixtures_dir) if fixtures_dir is not None else root / "qc" / "fixtures" / "pub"

    tasks: list[dict[str, Any]] = []
    missing: list[str] = []
    for clip in clips:
        cdir = rdir / clip
        if not (cdir / DETECTIONS_FILE).is_file() or not (cdir / "players.parquet").is_file():
            missing.append(str(cdir))
            continue
        common = {
            "clip": clip,
            "fixtures_dir": str(fdir),
            "root": str(root),
            "sigma_ball_px": sigma_ball_px,
            "sigma_person_px": sigma_person_px,
            "sigma_conf": sigma_conf,
        }
        tasks.append({**common, "variant": "unperturbed", "run_dir": str(cdir), "seed": None})
        for s in seeds:
            tasks.append({**common, "variant": f"jitter_{s}", "run_dir": str(cdir), "seed": int(s)})
        if include_m8r2:
            mcdir = mdir / clip
            if (mcdir / DETECTIONS_FILE).is_file() and (mcdir / "players.parquet").is_file():
                tasks.append({**common, "variant": "m8r2_fast", "run_dir": str(mcdir), "seed": None})

    if not tasks:
        raise FileNotFoundError(f"no frozen D-PUB runs found under {rdir} (missing: {missing})")

    t0 = time.perf_counter()
    n_workers = min(len(tasks), min(6, os.cpu_count() or 1)) if workers is None else max(1, int(workers))
    results: dict[tuple[str, str], dict[str, Any]] = {}
    if n_workers == 1:
        for task in tasks:
            res = _eval_single_variant(task)
            results[(res["clip"], res["variant"])] = res
    else:
        with ProcessPoolExecutor(max_workers=n_workers) as pool:
            futs = [pool.submit(_eval_single_variant, task) for task in tasks]
            for fut in as_completed(futs):
                res = fut.result()
                results[(res["clip"], res["variant"])] = res
    wall_s = round(time.perf_counter() - t0, 2)

    clips_doc: dict[str, Any] = {}
    all_flips: list[dict[str, Any]] = []
    stage_totals: Counter[str] = Counter()
    for clip in clips:
        if (clip, "unperturbed") not in results:
            continue
        base_res = results[(clip, "unperturbed")]
        base_df = pd.DataFrame(base_res["rallies"])
        variants_doc: dict[str, Any] = {}
        clip_flips: list[dict[str, Any]] = []
        v_order = [f"jitter_{s}" for s in seeds] + (["m8r2_fast"] if (clip, "m8r2_fast") in results else [])
        for k, v in base_res["stage_seconds"].items():
            stage_totals[k] += float(v)
        for vname in v_order:
            vres = results[(clip, vname)]
            vdf = pd.DataFrame(vres["rallies"])
            flips = compute_flips(base_df, vdf, clip, vname)
            clip_flips.extend(flips)
            all_flips.extend(flips)
            variants_doc[vname] = {
                "metrics": vres["metrics"],
                "seconds": vres["seconds"],
                "stage_seconds": vres["stage_seconds"],
                "n_flips": len(flips),
            }
            for k, v in vres["stage_seconds"].items():
                stage_totals[k] += float(v)
        clips_doc[clip] = {
            "unperturbed": {
                "metrics": base_res["metrics"],
                "seconds": base_res["seconds"],
                "stage_seconds": base_res["stage_seconds"],
            },
            "perturbations": variants_doc,
            "robustness": _clip_robustness(base_res["metrics"], variants_doc),
            "n_flips": len(clip_flips),
            "flips": clip_flips,
        }

    cause_counts = Counter(f["cause"] for f in all_flips)
    return {
        "schema_version": 1,
        "runs_dir": str(rdir),
        "m8r2_dir": str(mdir) if include_m8r2 and mdir.is_dir() else None,
        "jitter": {"ball_px": sigma_ball_px, "persons_px": sigma_person_px, "conf": sigma_conf, "seeds": list(seeds)},
        "workers": n_workers,
        "wall_seconds": wall_s,
        "stage_cpu_seconds": {k: round(v, 2) for k, v in stage_totals.items()},
        "clips": clips_doc,
        "total_flips": len(all_flips),
        "flip_causes": [{"cause": c, "count": n} for c, n in cause_counts.most_common()],
    }


# ------------------------------------------------------------------------------------------------------ Formatting
def _fmt_f(val: float | None) -> str:
    return "  —  " if val is None else f"{val:5.3f}"


def _fmt_frac(ok: int | None, tot: int | None) -> str:
    if ok is None or tot is None:
        return "   —   "
    return f"{ok:>2}/{tot:<2}  "


def format_table(doc: dict[str, Any]) -> str:
    """Format the Tier 1 summary table, per-stage timings, and flip list."""
    lines = [
        f"pba eval (tier 1): wall {doc['wall_seconds']:.1f} s ({doc['workers']} workers) · "
        f"jitter ball={doc['jitter']['ball_px']} px, persons={doc['jitter']['persons_px']} px, "
        f"conf={doc['jitter']['conf']}",
        "",
        f"{'clip':<20} {'variant':<12} {'end_m':>6} {'1/pt':>6} {'winner':>7} {'server':>7} {'cross':>6} {'serveB':>6} "
        f"{'flips':>5} {'s':>6}",
        "-" * 92,
    ]
    for clip, cdoc in doc["clips"].items():
        u = cdoc["unperturbed"]
        m = u["metrics"]
        lines.append(
            f"{clip:<20} {'unperturbed':<12} {_fmt_f(m['end_matched']):>6} {_fmt_f(m['one_per_point']):>6} "
            f"{_fmt_frac(m['winner_ok'], m['winner_total']):>7} {_fmt_frac(m['server_ok'], m['server_total']):>7} "
            f"{_fmt_f(m['crossings']):>6} {_fmt_f(m['serve_from_behind']):>6} {'—':>5} {u['seconds']:6.1f}"
        )
        for vname, vdoc in cdoc["perturbations"].items():
            vm = vdoc["metrics"]
            lines.append(
                f"{'':<20} {vname:<12} {_fmt_f(vm['end_matched']):>6} {_fmt_f(vm['one_per_point']):>6} "
                f"{_fmt_frac(vm['winner_ok'], vm['winner_total']):>7} "
                f"{_fmt_frac(vm['server_ok'], vm['server_total']):>7} "
                f"{_fmt_f(vm['crossings']):>6} {_fmt_f(vm['serve_from_behind']):>6} "
                f"{vdoc['n_flips']:5d} {vdoc['seconds']:6.1f}"
            )
        rob = cdoc["robustness"]
        rob_val = f"rob={rob['robustness']:.3f}" if rob["robustness"] is not None else "rob=—"
        lines.append(
            f"{'':<20} {'MAX |delta|':<12} {_fmt_f(rob['max_abs_delta_end_matched']):>6} "
            f"{_fmt_f(rob['max_abs_delta_one_per_point']):>6} "
            f"{rob_val:>15} "
            f"{_fmt_f(rob['max_abs_delta_crossings']):>6} "
            f"{_fmt_f(rob['max_abs_delta_serve_from_behind']):>6} {cdoc['n_flips']:5d}"
        )
        lines.append("-" * 92)

    st = doc["stage_cpu_seconds"]
    if st:
        parts = "  ".join(f"{k}={v:.1f}s" for k, v in st.items())
        lines.append(f"stage CPU-s (sum over all variants): {parts}")

    lines.append("")
    lines.append(f"Flip list ({doc['total_flips']} total flips):")
    if doc["flip_causes"]:
        top = ", ".join(f"{c['cause']} ({c['count']})" for c in doc["flip_causes"][:8])
        lines.append(f"  top causes: {top}")
    for clip, cdoc in doc["clips"].items():
        if not cdoc["flips"]:
            continue
        lines.append(f"  [{clip}] ({cdoc['n_flips']} flips)")
        for f in cdoc["flips"]:
            eb = f"{f['t_end_before']:.2f}s({f['end_reason_before']})" if f["t_end_before"] is not None else "missing"
            ea = f"{f['t_end_after']:.2f}s({f['end_reason_after']})" if f["t_end_after"] is not None else "missing"
            wb = f["winner_before"] or "—"
            wa = f["winner_after"] or "—"
            lines.append(
                f"    {f['variant']:<10} {f['kind']:<14} end: {eb:<24} -> {ea:<24} win: {wb}->{wa}  [{f['cause']}]"
            )
    return "\n".join(lines)
