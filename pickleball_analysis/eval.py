"""Evaluation harness (`pba eval`, SPEC v2.30, DECISIONS D48-D50).

Two tiers:
- Tier 0 (< 30 s): pure-logic unit tests via pytest.
- Tier 1 (inner loop < 3 min on W via hashed upstream cache; `--full` recomputes everything):
  reads QC's evaluation set (`qc/eval/dpub.json`), re-runs `events -> rallies -> score` through the exact
  same code path as `pba run` (no event pose), unperturbed, under the zero-noise control (must equal
  unperturbed byte-for-byte or exit 3), under the jitter seeds and any real variants. Computes probe
  metrics, per-variant flip rates, per-clip robustness, per-stage timings, and the flip list.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import pickle
import re
import subprocess
import sys
import tempfile
import time
import zlib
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

DEFAULT_SET_REL = Path("qc") / "eval" / "dpub.json"
DEFAULT_CACHE_REL = Path("runs") / "eval_cache"
SIGMA_BALL_PX = 1.0
SIGMA_PERSON_PX = 3.0
SIGMA_CONF = 0.005
END_FLIP_TOL_S = 0.25
CACHE_VERSION = 1

# Pure-logic unit tests (no ffmpeg, video decode, torch/YOLO inference, Playwright or HTTP server).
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

# Config sections that affect the cached upstream stages (timeline -> ball2d -> contacts -> reconstruct).
_UPSTREAM_CONFIG_SECTIONS = ("calib", "court", "players", "ball", "hits", "bounces", "shots", "pose")


class ControlMismatchError(RuntimeError):
    """Raised when the zero-noise control tables differ from the unperturbed run (exit 3)."""


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_eval_set(path: str | Path | None = None) -> dict[str, Any]:
    """Load QC's evaluation set JSON (default `qc/eval/dpub.json`)."""
    target = Path(path) if path is not None else repo_root() / DEFAULT_SET_REL
    if not target.is_file():
        raise FileNotFoundError(f"eval set not found: {target}")
    doc = json.loads(target.read_text(encoding="utf-8"))
    for key in ("clips", "robustness", "flip", "baseline_runs", "fixtures"):
        if key not in doc:
            raise ValueError(f"eval set {target} missing required key {key!r}")
    return doc


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _git_commit(root: Path) -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except OSError:
        pass
    return "unknown"


def _config_hash(cfg: Config, sections: tuple[str, ...] | None = None) -> str:
    data = cfg.to_dict()
    if sections is not None:
        data = {k: data[k] for k in sections if k in data}
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _upstream_source_hash(root: Path) -> str:
    """Hash every source file of the cached upstream stages plus the perturbation functions."""
    pkg = root / "pickleball_analysis"
    paths: set[Path] = set()
    for rel in (
        "types.py",
        "geometry.py",
        "io/detections.py",
        "track/candidates.py",
        "track/kalman.py",
    ):
        p = pkg / rel
        if p.is_file():
            paths.add(p)
    for folder, pat in (
        ("calib", "*.py"),
        ("track", "ball*.py"),
        ("physics", "*.py"),
        ("events", "hits*.py"),
        ("events", "bounces*.py"),
        ("events", "contact*.py"),
        ("events", "shot_types*.py"),
    ):
        d = pkg / folder
        if d.is_dir():
            paths.update(p for p in d.glob(pat) if p.is_file())
    h = hashlib.sha256()
    h.update(f"cache_v{CACHE_VERSION}\n".encode())
    for p in sorted(paths):
        h.update(str(p.relative_to(root)).replace("\\", "/").encode("utf-8"))
        h.update(b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    for fn in (_jitter_boxes, perturb_frames, perturb_players):
        h.update(inspect.getsource(fn).encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()


def _df_digest(df: pd.DataFrame) -> str:
    """Deterministic digest of a DataFrame's columns, dtypes, and exact cell values."""
    h = hashlib.sha256()
    h.update(json.dumps(list(df.columns)).encode("utf-8"))
    h.update(b"\0")
    h.update(str(len(df)).encode("utf-8"))
    h.update(b"\0")
    for col in df.columns:
        vals = df[col].tolist()
        parts: list[str] = []
        for v in vals:
            if v is None or (isinstance(v, (float, np.floating)) and np.isnan(v)):
                parts.append("<NA>")
            elif isinstance(v, (float, np.floating)):
                parts.append(f"{float(v):.12g}")
            else:
                parts.append(repr(v))
        h.update(col.encode("utf-8"))
        h.update(b":")
        h.update("\x1f".join(parts).encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()


def _tables_digest(rallies: pd.DataFrame, events: pd.DataFrame, shots: pd.DataFrame) -> str:
    return hashlib.sha256(
        (_df_digest(rallies) + "|" + _df_digest(events) + "|" + _df_digest(shots)).encode("utf-8")
    ).hexdigest()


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
    if sigma_px == 0.0 and sigma_conf == 0.0:
        return list(boxes)
    n = len(boxes)
    dx = rng.normal(0.0, sigma_px, size=n) if sigma_px > 0.0 else np.zeros(n)
    dy = rng.normal(0.0, sigma_px, size=n) if sigma_px > 0.0 else np.zeros(n)
    dc = rng.normal(0.0, sigma_conf, size=n) if sigma_conf > 0.0 else np.zeros(n)
    return [
        Box(
            float(b.x1 + dx[i]) if sigma_px > 0.0 else b.x1,
            float(b.y1 + dy[i]) if sigma_px > 0.0 else b.y1,
            float(b.x2 + dx[i]) if sigma_px > 0.0 else b.x2,
            float(b.y2 + dy[i]) if sigma_px > 0.0 else b.y2,
            float(min(1.0, max(0.0, b.conf + dc[i]))) if sigma_conf > 0.0 else b.conf,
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
    """Return a copy of `frames` with deterministic zero-mean jitter on balls and persons.

    When every sigma is 0, returns an exact copy of `frames` (F-v2-79).
    """
    if sigma_ball_px == 0.0 and sigma_person_px == 0.0 and sigma_conf == 0.0:
        return [replace(fd, balls=list(fd.balls), persons=list(fd.persons)) for fd in frames]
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
    """Perturb cached players' foot pixels by N(0, sigma_person_px) and add the smoothed delta to cached x/y/speed.

    Never re-smooths the cached positions: adds (RTS(noisy) - RTS(clean)) to cached x/y/speed so zero noise is
    strictly the identity (F-v2-79) and non-zero noise has no double-smoothing bias.
    """
    if players.empty or (sigma_person_px == 0.0 and sigma_conf == 0.0):
        return players.copy()

    rng = np.random.default_rng(int(seed) * 1_000_003 + 17)
    orig_index = players.index
    df = players.reset_index(drop=True).copy()
    w, h = float(image_size[0]), float(image_size[1])

    if sigma_person_px > 0.0:
        orig_u = df["u"].to_numpy(dtype=float, copy=True)
        orig_v = df["v"].to_numpy(dtype=float, copy=True)
        u = np.clip(orig_u + rng.normal(0.0, sigma_person_px, size=len(df)), 0.0, max(0.0, w - 1.0))
        v = np.clip(orig_v + rng.normal(0.0, sigma_person_px, size=len(df)), 0.0, max(0.0, h - 1.0))
        orig_uv = np.column_stack([orig_u, orig_v])
        noisy_uv = np.column_stack([u, v])
        orig_xy = df[["x", "y"]].to_numpy(dtype=float, copy=True)

        xy_clean = camera.image_to_ground(orig_uv)
        bad_c = ~np.isfinite(xy_clean).all(axis=1)
        xy_clean[bad_c] = orig_xy[bad_c]

        xy_noisy = camera.image_to_ground(noisy_uv)
        bad_n = ~np.isfinite(xy_noisy).all(axis=1)
        xy_noisy[bad_n] = xy_clean[bad_n]

        sigma_eff = max(float(cfg.players.meas_sigma_px), float(sigma_person_px))
        covs = ground_covariances(camera, orig_uv, sigma_eff, float(cfg.players.meas_sigma_min_m))

        max_gap = float(cfg.players.max_gap_s)
        smooth_q = float(cfg.players.smooth_q)
        max_speed = float(cfg.players.max_speed_mps)
        init_v = max_speed / float(cfg.players.gate_mahal_sigma)

        x_out = orig_xy[:, 0].copy()
        y_out = orig_xy[:, 1].copy()
        orig_spd = df["speed"].to_numpy(dtype=float, copy=True)
        spd_out = orig_spd.copy()
        t_all = df["t"].to_numpy(dtype=float, copy=True)
        f_all = df["frame"].to_numpy(dtype=np.int64, copy=True)

        for _, grp in df.groupby("player_id", sort=False):
            pos = grp.index.to_numpy(dtype=np.int64, copy=True)
            order = np.argsort(f_all[pos], kind="stable")
            pos = pos[order]
            ts = t_all[pos]
            if len(ts) == 0:
                continue
            splits = np.flatnonzero(np.diff(ts) > max_gap) + 1
            for part in np.split(pos, splits):
                if len(part) < 2:
                    x_out[part] = orig_xy[part, 0] + (xy_noisy[part, 0] - xy_clean[part, 0])
                    y_out[part] = orig_xy[part, 1] + (xy_noisy[part, 1] - xy_clean[part, 1])
                    continue
                pt = t_all[part]
                s_clean, _ = kf.rts_smooth(pt, xy_clean[part], covs[part], smooth_q, init_v)
                s_noisy, _ = kf.rts_smooth(pt, xy_noisy[part], covs[part], smooth_q, init_v)
                x_out[part] = orig_xy[part, 0] + (s_noisy[:, 0] - s_clean[:, 0])
                y_out[part] = orig_xy[part, 1] + (s_noisy[:, 1] - s_clean[:, 1])
                d_spd = np.hypot(s_noisy[:, 2], s_noisy[:, 3]) - np.hypot(s_clean[:, 2], s_clean[:, 3])
                finite_s = np.isfinite(orig_spd[part])
                cand_spd = np.maximum(0.0, orig_spd[part] + d_spd)
                spd_out[part] = np.where(finite_s, np.where(cand_spd <= max_speed, cand_spd, np.nan), orig_spd[part])

        df["u"], df["v"], df["x"], df["y"], df["speed"] = u, v, x_out, y_out, spd_out

    if sigma_conf > 0.0:
        conf = df["conf"].to_numpy(dtype=float, copy=True)
        finite_c = np.isfinite(conf)
        conf[finite_c] = np.clip(conf[finite_c] + rng.normal(0.0, sigma_conf, size=int(finite_c.sum())), 0.0, 1.0)
        df["conf"] = conf

    df.index = orig_index
    return df


# ------------------------------------------------------------------------------------- Events -> Rallies -> Score
def _run_upstream_stages(
    frames: list[FrameDetections],
    players: pd.DataFrame,
    camera: Camera,
    image_size: tuple[int, int],
    cfg: Config,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, Any, dict[str, float]]:
    """Run timeline -> ball2d -> contacts -> reconstruct (the cacheable upstream half)."""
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
    return ball, contacts, contact_events, shots, timeline, timings


def _run_downstream_stages(
    ball: pd.DataFrame,
    contacts: pd.DataFrame,
    contact_events: pd.DataFrame,
    shots: pd.DataFrame,
    players: pd.DataFrame,
    frames: list[FrameDetections],
    timeline: Any,
    fps: float,
    meta: MatchMeta,
    cfg: Config,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, float]]:
    """Run decode -> outcome (the fast inner loop)."""
    timings: dict[str, float] = {}
    t0 = time.perf_counter()
    if getattr(cfg.rally, "decoder", "rules") == "soft":
        from .events.soft_decode import decoded as soft_decoded

        dec_events, dec_shots, rallies = soft_decoded(contacts, contact_events, shots, players, cfg, ball, frames)
    else:
        dec_events, dec_shots, rallies = decoded(contacts, contact_events, shots, players, cfg, ball, frames)
    timings["decode"] = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    ankle_h = float(cfg.pose.ankle_height_m)

    def ground(frame: int, uv: Any) -> Any:
        cam = timeline.at(frame)
        return cam.image_to_plane(uv, ankle_h) if isinstance(cam, Camera) else None

    def cam_at(frame: int) -> Camera | None:
        cam = timeline.at(frame)
        return cam if isinstance(cam, Camera) else None

    dec_shots, rallies, _score, score_flags = point_outcomes(
        dec_shots, rallies, dec_events, contacts, players, meta, cfg, pose=None, ground=ground, ball=ball, camera=cam_at
    )
    inferred = {rid for rid, flags in score_flags.items() if "inferred" in flags}
    events = (
        pd.concat(
            [dec_events, rally_end_events(rallies[~rallies.rally_id.isin(inferred)], fps, method="decoder")],
            ignore_index=True,
        )
        .sort_values(["frame", "type"])
        .reset_index(drop=True)
    )
    events["event_id"] = range(1, len(events) + 1)
    timings["outcome"] = round(time.perf_counter() - t0, 3)
    return rallies, events, dec_shots, timings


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
    ball, contacts, contact_events, shots, timeline, t_up = _run_upstream_stages(
        frames, players, camera, image_size, cfg
    )
    rallies, events, dec_shots, t_down = _run_downstream_stages(
        ball, contacts, contact_events, shots, players, frames, timeline, fps, meta, cfg
    )
    return rallies, events, dec_shots, {**t_up, **t_down}


# -------------------------------------------------------------------------------------------------- Upstream Cache
def _slim_frames(frames: list[FrameDetections]) -> list[FrameDetections]:
    """Keep all ball/person/paddle boxes while dropping court_kps (unused by decode/outcome)."""
    return [replace(fd, court_kps=None) for fd in frames]


def _upstream_cache_key(
    run_dir: Path,
    camera: Camera,
    variant: str,
    perturb_spec: dict[str, Any] | None,
    cfg: Config,
    src_hash: str,
) -> str:
    payload = {
        "v": CACHE_VERSION,
        "det_sha": _file_sha256(run_dir / DETECTIONS_FILE),
        "players_sha": _file_sha256(run_dir / "players.parquet"),
        "run_json_sha": _file_sha256(run_dir / "run.json"),
        "camera": camera.to_dict(),
        "variant": variant,
        "perturb": perturb_spec,
        "cfg_up": _config_hash(cfg, _UPSTREAM_CONFIG_SECTIONS),
        "src_up": src_hash,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _save_cache(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    blob = zlib.compress(pickle.dumps(data, protocol=pickle.HIGHEST_PROTOCOL), level=1)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp_eval_", suffix=".zpkl")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(blob)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _load_cache(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        return pickle.loads(zlib.decompress(path.read_bytes()))
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------------------------- QC Probe Metrics (exact parity)
def score_metrics(
    rallies: pd.DataFrame, events: pd.DataFrame, timeline_doc: dict[str, Any], score_doc: dict[str, Any] | None
) -> dict[str, Any]:
    """Exact port of qc/probes/m3/pub_score.py metrics."""
    if score_doc is None:
        return {
            "end_matched": None,
            "n_end_matched": None,
            "n_changes": None,
            "one_per_point": None,
            "n_one_per_point": None,
            "n_points": None,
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
    """Every rally whose end moved by > end_tol_s, split/merged/dropped/added, or whose winner changed (SPEC v2.30)."""
    b_rows = list(base_rallies.sort_values(["t_start", "t_end"]).itertuples(index=False)) if len(base_rallies) else []
    v_rows = list(var_rallies.sort_values(["t_start", "t_end"]).itertuples(index=False)) if len(var_rallies) else []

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
        b_why = _clean_str(getattr(b, "why", None)) or b_reason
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
                    "rally": int(b.rally_id),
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
                    "why": f"{b_why} -> missing",
                }
            )
            continue
        v = v_rows[matched_b[i]]
        v_reason = _clean_str(getattr(v, "end_reason", None)) or "unknown"
        v_why = _clean_str(getattr(v, "why", None)) or v_reason
        v_win = _clean_str(getattr(v, "winner_team", None))
        v_end = round(float(v.t_end), 2)
        v_start = round(float(v.t_start), 2)
        dt_end = round(float(v.t_end) - float(b.t_end), 2)
        end_changed = abs(dt_end) > end_tol_s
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
        else:
            cause = f"winner_flip_same_end:{b_reason}"
        flips.append(
            {
                "clip": clip,
                "variant": variant,
                "rally": int(b.rally_id),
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
                "why": f"{b_why} -> {v_why}",
            }
        )

    for j, v in enumerate(v_rows):
        if j in used_v:
            continue
        v_reason = _clean_str(getattr(v, "end_reason", None)) or "unknown"
        v_why = _clean_str(getattr(v, "why", None)) or v_reason
        v_win = _clean_str(getattr(v, "winner_team", None))
        v_end = round(float(v.t_end), 2)
        v_start = round(float(v.t_start), 2)
        dur = float(v.t_end) - float(v.t_start)
        cause = "added_inferred_point" if dur <= 0.05 else "added_or_split_rally"
        flips.append(
            {
                "clip": clip,
                "variant": variant,
                "rally": int(v.rally_id),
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
                "why": f"missing -> {v_why}",
            }
        )

    flips.sort(key=lambda r: r["t_end_before"] if r["t_end_before"] is not None else r["t_end_after"] or 0.0)
    return flips


# --------------------------------------------------------------------------------------------- Clip Worker & Tier 1
def _deep_merge(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _resolve_clip_config(
    clip_spec: dict[str, Any],
    root: Path,
    base_config_path: str | Path | None,
    decoder_override: str | None,
) -> tuple[Config, str, Path, str | None]:
    """Load config for one clip from QC's set file (no hardcoded clip names or scorer paths)."""
    base_cfg = load_config(base_config_path)
    decoder = decoder_override or getattr(base_cfg.rally, "decoder", "rules")
    scorers = clip_spec.get("scorer", {})
    scorer_rel = scorers.get(decoder) or scorers.get("rules")
    if not scorer_rel:
        raise ValueError(f"clip {clip_spec['id']!r} has no scorer path for decoder {decoder!r}")
    scorer_path = Path(scorer_rel)
    if not scorer_path.is_absolute():
        scorer_path = root / scorer_path
    overrides: dict[str, Any] = dict(clip_spec.get("config") or {})
    overrides = _deep_merge(overrides, {"scorer": {"model": str(scorer_path)}})
    if decoder_override is not None and hasattr(base_cfg.rally, "decoder"):
        overrides = _deep_merge(overrides, {"rally": {"decoder": decoder_override}})
    cfg = load_config(base_config_path, overrides=overrides)
    sha = _file_sha256(scorer_path) if scorer_path.is_file() else None
    return cfg, str(decoder), scorer_path, sha


def _load_clip_meta_and_camera(
    clip_spec: dict[str, Any], run_dir: Path, fixtures_dir: Path, cfg: Config
) -> tuple[float, tuple[int, int], Camera, MatchMeta]:
    clip = clip_spec["id"]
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
    clip_meta = clip_spec.get("meta") or {}
    if clip_meta:
        meta = replace(meta, **clip_meta)
    if meta.roster is None:
        roster_file = fixtures_dir / f"{clip}_roster.json"
        if roster_file.is_file():
            meta = replace(meta, roster=load_roster(roster_file))
    return fps, image_size, cam, meta


def _eval_single_variant(task: dict[str, Any]) -> dict[str, Any]:
    """Run one (clip, variant) evaluation inside a worker process, using hashed upstream cache unless `--full`."""
    clip_spec = task["clip_spec"]
    clip = clip_spec["id"]
    variant = task["variant"]
    run_dir = Path(task["run_dir"])
    fixtures_dir = Path(task["fixtures_dir"])
    root = Path(task["root"])
    cache_dir = Path(task["cache_dir"])
    full = bool(task["full"])
    perturb_spec = task.get("perturb")

    t_all = time.perf_counter()
    cfg, _decoder, scorer_path, scorer_sha = _resolve_clip_config(
        clip_spec, root, task.get("config_path"), task.get("decoder")
    )
    fps, image_size, cam, meta = _load_clip_meta_and_camera(clip_spec, run_dir, fixtures_dir, cfg)
    key = _upstream_cache_key(run_dir, cam, variant, perturb_spec, cfg, task["src_hash"])
    cache_path = cache_dir / f"{key[:24]}.zpkl"

    cached = None if full else _load_cache(cache_path)
    cache_hit = cached is not None
    if cache_hit:
        t_c0 = time.perf_counter()
        ball = cached["ball"]
        contacts = cached["contacts"]
        contact_events = cached["contact_events"]
        shots_up = cached["shots"]
        players = cached["players"]
        frames = cached["frames"]
        timeline = cached["timeline"]
        stage_up = {"cache_load": round(time.perf_counter() - t_c0, 3)}
    else:
        t_load0 = time.perf_counter()
        players = pd.read_parquet(run_dir / "players.parquet")
        frames = sorted(load_detections(run_dir / DETECTIONS_FILE), key=lambda fd: fd.frame)
        t_read = round(time.perf_counter() - t_load0, 3)

        t_pert = 0.0
        if perturb_spec is not None:
            tp0 = time.perf_counter()
            frames = perturb_frames(
                frames,
                seed=int(perturb_spec["seed"]),
                sigma_ball_px=float(perturb_spec["ball_px"]),
                sigma_person_px=float(perturb_spec["persons_px"]),
                sigma_conf=float(perturb_spec["conf"]),
            )
            players = perturb_players(
                players,
                cam,
                image_size,
                cfg,
                seed=int(perturb_spec["seed"]),
                sigma_person_px=float(perturb_spec["persons_px"]),
                sigma_conf=float(perturb_spec["conf"]),
            )
            t_pert = round(time.perf_counter() - tp0, 3)

        ball, contacts, contact_events, shots_up, timeline, t_up = _run_upstream_stages(
            frames, players, cam, image_size, cfg
        )
        frames = _slim_frames(frames)
        stage_up = {"read_det": t_read, "perturb": t_pert, **t_up}
        _save_cache(
            cache_path,
            {
                "ball": ball,
                "contacts": contacts,
                "contact_events": contact_events,
                "shots": shots_up,
                "players": players,
                "frames": frames,
                "timeline": timeline,
            },
        )

    rallies, events, shots, stage_down = _run_downstream_stages(
        ball, contacts, contact_events, shots_up, players, frames, timeline, fps, meta, cfg
    )
    stage_s = {**stage_up, **stage_down}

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
            "why": _clean_str(getattr(r, "why", None)),
        }
        for r in rallies.itertuples(index=False)
    ]
    try:
        scorer_rel = str(scorer_path.resolve().relative_to(root.resolve())).replace("\\", "/")
    except ValueError:
        scorer_rel = str(scorer_path)
    return {
        "clip": clip,
        "variant": variant,
        "metrics": metrics,
        "seconds": round(time.perf_counter() - t_all, 3),
        "stage_seconds": stage_s,
        "rallies": rally_summary,
        "tables_digest": _tables_digest(rallies, events, shots),
        "cache_hit": cache_hit,
        "scorer": {"file": scorer_rel, "sha256": scorer_sha},
        "config_hash": _config_hash(cfg),
    }


def _clip_robustness(base: dict[str, Any], variants: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Primary robustness = max flip_rate across variants; also keeps max |delta| per rate metric."""
    flip_rates = [(vdoc["flip_rate"], vname) for vname, vdoc in variants.items() if vdoc.get("flip_rate") is not None]
    if flip_rates:
        max_fr, worst_fr_var = max(flip_rates, key=lambda x: (x[0], x[1]))
    else:
        max_fr, worst_fr_var = 0.0, None

    keys = ("end_matched", "one_per_point", "crossings", "serve_from_behind")
    deltas: dict[str, float | None] = {}
    worst_delta_var: dict[str, str | None] = {}
    for key in keys:
        bv = base.get(key)
        if bv is None:
            deltas[key] = None
            worst_delta_var[key] = None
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
        worst_delta_var[key] = best_v
    return {
        "flip_rate": round(float(max_fr), 4),
        "worst_variant": worst_fr_var,
        "max_abs_delta_end_matched": deltas["end_matched"],
        "max_abs_delta_one_per_point": deltas["one_per_point"],
        "max_abs_delta_crossings": deltas["crossings"],
        "max_abs_delta_serve_from_behind": deltas["serve_from_behind"],
        "worst_delta_variant": worst_delta_var,
    }


def _ref_rate(val: Any) -> float:
    if isinstance(val, list) and len(val) == 2:
        return float(val[0]) / max(float(val[1]), 1.0)
    return float(val)


def _evaluate_gate(
    eval_set: dict[str, Any],
    clips_doc: dict[str, Any],
    decoder: str,
    baseline_flip_rates: dict[str, float] | None = None,
) -> str | None:
    """Judge go / partial / no_go for `soft` against the set's reference and gates; None for `rules`."""
    if decoder != "soft":
        return None
    gates = eval_set.get("gates") or {}
    ref = eval_set.get("reference") or {}
    go_spec = gates.get("go") or {}
    part_spec = gates.get("partial") or {}
    drop_max = float(go_spec.get("accuracy_drop_max", 0.02))
    win_no_drop = bool(go_spec.get("winner_not_lower", True))

    acc_ok = True
    for cid, cdoc in clips_doc.items():
        cref = ref.get(cid)
        if not isinstance(cref, dict):
            continue
        um = cdoc["unperturbed"]["metrics"]
        for metric in ("end_matched", "one_per_point", "crossings", "serve_from_behind"):
            if metric in cref and um.get(metric) is not None:
                if float(um[metric]) < _ref_rate(cref[metric]) - drop_max - 1e-6:
                    acc_ok = False
        if "winner" in cref and um.get("winner_ok") is not None and win_no_drop:
            want_w = (
                cref["winner"][0]
                if isinstance(cref["winner"], list)
                else int(round(cref["winner"] * um["winner_total"]))
            )
            if int(um["winner_ok"]) < int(want_w):
                acc_ok = False
        if "server" in cref and um.get("server_ok") is not None:
            want_s = (
                cref["server"][0]
                if isinstance(cref["server"], list)
                else int(round(cref["server"] * um["server_total"]))
            )
            if int(um["server_ok"]) < int(want_s) - 1:
                acc_ok = False

    if not acc_ok:
        return "no_go"
    go_fr = float(go_spec.get("flip_rate_max", 0.10))
    if all(cdoc["robustness"]["flip_rate"] <= go_fr + 1e-9 for cdoc in clips_doc.values()):
        return "go"
    if baseline_flip_rates:
        factor = float(part_spec.get("flip_rate_factor_max", 0.5))
        if all(
            cid in baseline_flip_rates and cdoc["robustness"]["flip_rate"] <= factor * baseline_flip_rates[cid] + 1e-9
            for cid, cdoc in clips_doc.items()
        ):
            return "partial"
    return "no_go"


def run_tier1(
    set_path: str | Path | None = None,
    clips: list[str] | tuple[str, ...] | None = None,
    workers: int | None = None,
    full: bool = False,
    cache_dir: str | Path | None = None,
    config_path: str | Path | None = None,
    decoder: str | None = None,
    baseline_flip_rates: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Run Tier 1 across QC's evaluation set: unperturbed, control (sigma 0), jitter seeds, and real variants."""
    root = repo_root()
    spath = Path(set_path) if set_path is not None else root / DEFAULT_SET_REL
    eval_set = load_eval_set(spath)
    rdir = Path(eval_set["baseline_runs"])
    if not rdir.is_absolute():
        rdir = root / rdir
    fdir = Path(eval_set["fixtures"])
    if not fdir.is_absolute():
        fdir = root / fdir
    cdir = Path(cache_dir) if cache_dir is not None else root / DEFAULT_CACHE_REL
    end_tol_s = float(eval_set["flip"]["end_tol_s"])

    base_cfg = load_config(config_path)
    active_decoder = decoder or getattr(base_cfg.rally, "decoder", "rules")
    src_hash = _upstream_source_hash(root)

    clip_specs = eval_set["clips"]
    if clips is not None:
        wanted = set(clips)
        clip_specs = [c for c in clip_specs if c["id"] in wanted]
    if not clip_specs:
        raise ValueError(f"no clips matched selection {clips!r} in {spath}")

    rob_spec = eval_set["robustness"]
    ctrl_spec = rob_spec["control"]
    jit_spec = rob_spec["jitter"]
    real_specs = rob_spec.get("real") or []

    tasks: list[dict[str, Any]] = []
    missing: list[str] = []
    for cspec in clip_specs:
        cid = cspec["id"]
        clip_run = rdir / cid
        if not (clip_run / DETECTIONS_FILE).is_file() or not (clip_run / "players.parquet").is_file():
            missing.append(str(clip_run))
            continue
        common = {
            "clip_spec": cspec,
            "fixtures_dir": str(fdir),
            "root": str(root),
            "cache_dir": str(cdir),
            "full": bool(full),
            "config_path": str(config_path) if config_path is not None else None,
            "decoder": decoder,
            "src_hash": src_hash,
        }
        tasks.append({**common, "variant": "unperturbed", "run_dir": str(clip_run), "perturb": None})
        tasks.append({**common, "variant": "control", "run_dir": str(clip_run), "perturb": dict(ctrl_spec)})
        for s in jit_spec["seeds"]:
            tasks.append(
                {
                    **common,
                    "variant": f"jitter_{int(s)}",
                    "run_dir": str(clip_run),
                    "perturb": {
                        "seed": int(s),
                        "ball_px": float(jit_spec["ball_px"]),
                        "persons_px": float(jit_spec["persons_px"]),
                        "conf": float(jit_spec["conf"]),
                    },
                }
            )
        for rspec in real_specs:
            rpath = Path(rspec["runs"])
            if not rpath.is_absolute():
                rpath = root / rpath
            rcdir = rpath / cid
            if (rcdir / DETECTIONS_FILE).is_file() and (rcdir / "players.parquet").is_file():
                tasks.append({**common, "variant": str(rspec["name"]), "run_dir": str(rcdir), "perturb": None})

    if not tasks:
        raise FileNotFoundError(f"no frozen runs found under {rdir} (missing: {missing})")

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

    cache_hits = sum(1 for r in results.values() if r["cache_hit"])
    cache_misses = len(results) - cache_hits

    clips_doc: dict[str, Any] = {}
    all_flips: list[dict[str, Any]] = []
    stage_totals: Counter[str] = Counter()
    control_failures: list[str] = []

    for cspec in clip_specs:
        cid = cspec["id"]
        if (cid, "unperturbed") not in results:
            continue
        base_res = results[(cid, "unperturbed")]
        ctrl_res = results[(cid, "control")]
        base_df = pd.DataFrame(base_res["rallies"])
        ctrl_df = pd.DataFrame(ctrl_res["rallies"])
        n_base = max(len(base_df), 1)

        ctrl_flips = compute_flips(base_df, ctrl_df, cid, "control", end_tol_s=end_tol_s)
        control_ok = base_res["tables_digest"] == ctrl_res["tables_digest"] and len(ctrl_flips) == 0
        if not control_ok:
            control_failures.append(
                f"{cid}: control tables differ from unperturbed ({len(ctrl_flips)} flips, "
                f"n_rallies {len(base_df)} vs {len(ctrl_df)})"
            )

        for k, v in base_res["stage_seconds"].items():
            stage_totals[k] += float(v)
        for k, v in ctrl_res["stage_seconds"].items():
            stage_totals[k] += float(v)

        v_order = [f"jitter_{int(s)}" for s in jit_spec["seeds"]] + [
            str(r["name"]) for r in real_specs if (cid, str(r["name"])) in results
        ]
        variants_doc: dict[str, Any] = {}
        clip_flips: list[dict[str, Any]] = []
        for vname in v_order:
            vres = results[(cid, vname)]
            vdf = pd.DataFrame(vres["rallies"])
            flips = compute_flips(base_df, vdf, cid, vname, end_tol_s=end_tol_s)
            clip_flips.extend(flips)
            all_flips.extend(flips)
            variants_doc[vname] = {
                "metrics": vres["metrics"],
                "seconds": vres["seconds"],
                "stage_seconds": vres["stage_seconds"],
                "n_flips": len(flips),
                "flip_rate": round(len(flips) / n_base, 4),
            }
            for k, v in vres["stage_seconds"].items():
                stage_totals[k] += float(v)

        clips_doc[cid] = {
            "scorer": base_res["scorer"],
            "config_hash": base_res["config_hash"],
            "unperturbed": {
                "metrics": base_res["metrics"],
                "seconds": base_res["seconds"],
                "stage_seconds": base_res["stage_seconds"],
            },
            "control_identical": control_ok,
            "control": {
                "metrics": ctrl_res["metrics"],
                "seconds": ctrl_res["seconds"],
                "stage_seconds": ctrl_res["stage_seconds"],
                "n_flips": len(ctrl_flips),
                "flip_rate": round(len(ctrl_flips) / n_base, 4),
            },
            "perturbations": variants_doc,
            "robustness": _clip_robustness(base_res["metrics"], variants_doc),
            "n_flips": len(clip_flips),
            "flips": clip_flips,
        }

    if control_failures:
        raise ControlMismatchError("; ".join(control_failures))

    try:
        set_rel = str(spath.resolve().relative_to(root.resolve())).replace("\\", "/")
    except ValueError:
        set_rel = str(spath)

    cause_counts = Counter(f["cause"] for f in all_flips)
    return {
        "schema_version": 2,
        "commit": _git_commit(root),
        "set": set_rel,
        "decoder": active_decoder,
        "full": bool(full),
        "workers": n_workers,
        "wall_seconds": wall_s,
        "stage_cpu_seconds": {k: round(v, 2) for k, v in stage_totals.items()},
        "cache": {"hits": cache_hits, "misses": cache_misses},
        "jitter": dict(jit_spec),
        "clips": clips_doc,
        "total_flips": len(all_flips),
        "flip_causes": [{"cause": c, "count": n} for c, n in cause_counts.most_common()],
        "gate": _evaluate_gate(eval_set, clips_doc, active_decoder, baseline_flip_rates),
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
    jit = doc["jitter"]
    cache = doc.get("cache", {})
    lines = [
        f"pba eval (tier 1, decoder={doc['decoder']}, set={doc['set']}, commit={doc['commit']}): "
        f"wall {doc['wall_seconds']:.1f} s ({doc['workers']} workers, cache {cache.get('hits', 0)}H/{cache.get('misses', 0)}M) · "
        f"jitter ball={jit['ball_px']} px, persons={jit['persons_px']} px, conf={jit['conf']}",
        "",
        f"{'clip':<20} {'variant':<12} {'end_m':>6} {'1/pt':>6} {'winner':>7} {'server':>7} {'cross':>6} {'serveB':>6} "
        f"{'flips':>5} {'frate':>6} {'s':>6}",
        "-" * 100,
    ]
    for clip, cdoc in doc["clips"].items():
        u = cdoc["unperturbed"]
        m = u["metrics"]
        lines.append(
            f"{clip:<20} {'unperturbed':<12} {_fmt_f(m['end_matched']):>6} {_fmt_f(m['one_per_point']):>6} "
            f"{_fmt_frac(m['winner_ok'], m['winner_total']):>7} {_fmt_frac(m['server_ok'], m['server_total']):>7} "
            f"{_fmt_f(m['crossings']):>6} {_fmt_f(m['serve_from_behind']):>6} {'—':>5} {'—':>6} {u['seconds']:6.1f}"
        )
        ctrl = cdoc.get("control")
        if ctrl:
            cm = ctrl["metrics"]
            lines.append(
                f"{'':<20} {'control':<12} {_fmt_f(cm['end_matched']):>6} {_fmt_f(cm['one_per_point']):>6} "
                f"{_fmt_frac(cm['winner_ok'], cm['winner_total']):>7} {_fmt_frac(cm['server_ok'], cm['server_total']):>7} "
                f"{_fmt_f(cm['crossings']):>6} {_fmt_f(cm['serve_from_behind']):>6} "
                f"{ctrl['n_flips']:5d} {ctrl['flip_rate']:6.3f} {ctrl['seconds']:6.1f}"
            )
        for vname, vdoc in cdoc["perturbations"].items():
            vm = vdoc["metrics"]
            lines.append(
                f"{'':<20} {vname:<12} {_fmt_f(vm['end_matched']):>6} {_fmt_f(vm['one_per_point']):>6} "
                f"{_fmt_frac(vm['winner_ok'], vm['winner_total']):>7} "
                f"{_fmt_frac(vm['server_ok'], vm['server_total']):>7} "
                f"{_fmt_f(vm['crossings']):>6} {_fmt_f(vm['serve_from_behind']):>6} "
                f"{vdoc['n_flips']:5d} {vdoc['flip_rate']:6.3f} {vdoc['seconds']:6.1f}"
            )
        rob = cdoc["robustness"]
        fr_lbl = f"max_fr={rob['flip_rate']:.3f}"
        lines.append(
            f"{'':<20} {'ROBUSTNESS':<12} {_fmt_f(rob['max_abs_delta_end_matched']):>6} "
            f"{_fmt_f(rob['max_abs_delta_one_per_point']):>6} "
            f"{fr_lbl:>15} "
            f"{_fmt_f(rob['max_abs_delta_crossings']):>6} "
            f"{_fmt_f(rob['max_abs_delta_serve_from_behind']):>6} {cdoc['n_flips']:5d} "
            f"{rob['flip_rate']:6.3f}"
        )
        lines.append("-" * 100)

    st = doc["stage_cpu_seconds"]
    if st:
        parts = "  ".join(f"{k}={v:.1f}s" for k, v in st.items())
        lines.append(f"stage CPU-s (sum over all variants): {parts}")
    if doc.get("gate") is not None:
        lines.append(f"gate: {doc['gate']}")

    lines.append("")
    lines.append(f"Flip list ({doc['total_flips']} total flips):")
    if doc["flip_causes"]:
        top = ", ".join(f"{c['cause']} ({c['count']})" for c in doc["flip_causes"][:8])
        lines.append(f"  top causes: {top}")
    for clip, cdoc in doc["clips"].items():
        if not cdoc["flips"]:
            continue
        lines.append(f"  [{clip}] ({cdoc['n_flips']} flips, max flip_rate={cdoc['robustness']['flip_rate']:.3f})")
        for f in cdoc["flips"]:
            eb = f"{f['t_end_before']:.2f}s({f['end_reason_before']})" if f["t_end_before"] is not None else "missing"
            ea = f"{f['t_end_after']:.2f}s({f['end_reason_after']})" if f["t_end_after"] is not None else "missing"
            wb = f["winner_before"] or "—"
            wa = f["winner_after"] or "—"
            lines.append(
                f"    {f['variant']:<10} {f['kind']:<14} end: {eb:<24} -> {ea:<24} win: {wb}->{wa}  [{f['cause']}]"
            )
    return "\n".join(lines)
