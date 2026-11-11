"""Sanity checks behind `pba qc DIR` (writes DIR/qc.json).

Checks: table schemas, metrics.json against schemas/metrics.schema.json, detections present (persons/ball in enough
frames; from detections.jsonl.gz or run.json), players table non-empty, player speed <= qc.max_player_speed_mps,
ball speed <= qc.max_ball_speed_mps (ball speeds exist only from the 3-D fit: shot speed_out and `fit` samples),
<= qc.max_players_per_side player ids per side of the net in any frame.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .config import REPO_ROOT, Config, ensure_config
from .geometry import NET_Y_M
from .io.detections import DETECTIONS_FILE, load_detections
from .io.tables import TABLE_SCHEMAS, schema_mismatches

METRICS_SCHEMA_PATH = REPO_ROOT / "schemas" / "metrics.schema.json"


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str
    value: float | int | None = None


def load_metrics_schema() -> dict[str, Any]:
    return json.loads(METRICS_SCHEMA_PATH.read_text(encoding="utf-8"))


def validate_metrics(metrics: dict[str, Any]) -> list[str]:
    """Return a list of schema violations (empty = valid)."""
    import jsonschema

    validator = jsonschema.Draft202012Validator(load_metrics_schema())
    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in validator.iter_errors(metrics)]


def _read_raw_table(out_dir: Path, name: str) -> pd.DataFrame | None:
    pq_path = out_dir / f"{name}.parquet"
    if pq_path.exists():
        return pd.read_parquet(pq_path)
    csv_path = out_dir / f"{name}.csv"
    if csv_path.exists():
        return pd.read_csv(csv_path)
    return None


def check_tables(out_dir: Path) -> tuple[CheckResult, dict[str, pd.DataFrame]]:
    problems: list[str] = []
    tables: dict[str, pd.DataFrame] = {}
    for name in TABLE_SCHEMAS:
        for ext in ("parquet", "csv"):
            if not (out_dir / f"{name}.{ext}").exists():
                problems.append(f"{name}.{ext} missing")
        df = _read_raw_table(out_dir, name)
        if df is None:
            continue
        tables[name] = df
        problems.extend(schema_mismatches(df, name))
    return CheckResult(
        "table_schemas", not problems, "; ".join(problems) or "all 7 tables present with SPEC columns"
    ), tables


def check_metrics(out_dir: Path) -> CheckResult:
    path = out_dir / "metrics.json"
    if not path.exists():
        return CheckResult("metrics_schema", False, "metrics.json missing")
    try:
        metrics = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return CheckResult("metrics_schema", False, f"invalid JSON: {exc}")
    errors = validate_metrics(metrics)
    return CheckResult("metrics_schema", not errors, "; ".join(errors[:10]) or "valid against metrics.schema.json")


def check_player_speed(players: pd.DataFrame | None, limit: float) -> CheckResult:
    if players is None or len(players) == 0:
        return CheckResult("player_speed", False, "no player rows (nothing to check counts as FAIL)", None)
    speeds = pd.to_numeric(players["speed"], errors="coerce").to_numpy(dtype=float)
    finite = speeds[np.isfinite(speeds)]
    vmax = float(finite.max()) if len(finite) else None
    ok = vmax is None or vmax <= limit
    return CheckResult("player_speed", ok, f"max player speed {vmax} m/s (limit {limit})", vmax)


def ball_fit_speeds(ball: pd.DataFrame | None) -> np.ndarray:
    """Speeds between consecutive `fit` samples of the same segment (3-D, m/s)."""
    if ball is None or len(ball) == 0:
        return np.array([])
    fit = ball[ball["source"] == "fit"].sort_values(["segment_id", "frame"])
    speeds: list[np.ndarray] = []
    for _, seg in fit.groupby("segment_id"):
        xyz = seg[["x", "y", "z"]].to_numpy(dtype=float)
        dt = np.diff(seg["t"].to_numpy(dtype=float))
        if len(dt) == 0:
            continue
        with np.errstate(divide="ignore", invalid="ignore"):
            speeds.append(np.linalg.norm(np.diff(xyz, axis=0), axis=1) / dt)
    if not speeds:
        return np.array([])
    out = np.concatenate(speeds)
    return out[np.isfinite(out)]


def check_ball_speed(ball: pd.DataFrame | None, shots: pd.DataFrame | None, limit: float) -> CheckResult:
    values = list(ball_fit_speeds(ball))
    if shots is not None and len(shots):
        s = pd.to_numeric(shots["speed_out"], errors="coerce").to_numpy(dtype=float)
        values.extend(s[np.isfinite(s)])
    if not values:
        return CheckResult("ball_speed", True, "no ball speeds reported (3-D fit not available yet)", None)
    vmax = float(np.max(values))
    return CheckResult("ball_speed", vmax <= limit, f"max ball speed {vmax} m/s (limit {limit})", vmax)


def check_players_per_side(players: pd.DataFrame | None, limit: int) -> CheckResult:
    if players is None or len(players) == 0:
        return CheckResult("players_per_side", False, "no player rows (nothing to check counts as FAIL)", 0)
    df = players.assign(side=np.where(pd.to_numeric(players["y"], errors="coerce") < NET_Y_M, "near", "far"))
    per = df.groupby(["frame", "side"])["player_id"].nunique()
    vmax = int(per.max()) if len(per) else 0
    ids = df.groupby(["frame", "team"])["player_id"].nunique()  # substitutes: ids per team per frame (SPEC §5.4)
    ids_max = int(ids.max()) if len(ids) else 0
    ok = vmax <= limit and ids_max <= limit
    return CheckResult(
        "players_per_side",
        ok,
        f"max {vmax} players on one side in a frame, max {ids_max} ids per team in a frame (limit {limit})",
        vmax,
    )


def detection_stats(out_dir: Path, config: Config | None = None) -> dict[str, Any] | None:
    """Confident ball/presence counts, from saved detections or run.json; faint storage does not inflate QC."""
    cfg = ensure_config(config)
    det_path = out_dir / DETECTIONS_FILE
    if det_path.exists():
        frames = persons = balls = with_p = with_b = 0
        for fd in load_detections(det_path):
            frames += 1
            persons += len(fd.persons)
            confident = sum(b.conf >= cfg.ball.conf for b in fd.balls)
            balls += confident
            with_p += bool(fd.persons)
            with_b += bool(confident)
        n = max(1, frames)
        return {
            "frames": frames,
            "frames_with_persons": with_p,
            "frames_with_balls": with_b,
            "persons": persons,
            "balls": balls,
            "person_frame_frac": with_p / n if frames else 0.0,
            "ball_frame_frac": with_b / n if frames else 0.0,
        }
    run_path = out_dir / "run.json"
    if run_path.exists():
        stats = json.loads(run_path.read_text(encoding="utf-8")).get("detections")
        return stats if isinstance(stats, dict) else None
    return None


def check_detections_present(stats: dict[str, Any] | None, min_person_frac: float, min_ball_frac: float) -> CheckResult:
    """F-M0-2: a run whose detectors saw (almost) nothing must FAIL, never pass vacuously."""
    if stats is None:
        return CheckResult("detections_present", False, f"no {DETECTIONS_FILE} or run.json detection record", None)
    frames = int(stats.get("frames", 0))
    pf = float(stats.get("person_frame_frac", 0.0))
    bf = float(stats.get("ball_frame_frac", 0.0))
    problems = []
    if frames == 0:
        problems.append("0 processed frames")
    if pf < min_person_frac:
        problems.append(f"persons in {pf:.1%} of frames (< {min_person_frac:.0%})")
    if bf < min_ball_frac:
        problems.append(f"ball in {bf:.1%} of frames (< {min_ball_frac:.0%})")
    detail = (
        f"{frames} frames; {stats.get('persons', 0)} person boxes in {pf:.1%} of frames; "
        f"{stats.get('balls', 0)} ball boxes in {bf:.1%} of frames"
    )
    if problems:
        detail = "; ".join(problems) + " — " + detail
    return CheckResult("detections_present", not problems, detail, pf)


def check_players_present(players: pd.DataFrame | None, min_rows: int) -> CheckResult:
    n = 0 if players is None else int(len(players))
    return CheckResult("players_present", n >= min_rows, f"{n} player rows (min {min_rows})", n)


def run_checks(out_dir: str | Path, config: Config | None = None) -> dict[str, Any]:
    cfg = ensure_config(config)
    out = Path(out_dir)
    tables_result, tables = check_tables(out)
    qc = cfg.qc
    results = [
        tables_result,
        check_metrics(out),
        check_detections_present(
            detection_stats(out, cfg), float(qc.min_person_frame_frac), float(qc.min_ball_frame_frac)
        ),
        check_players_present(tables.get("players"), int(qc.min_player_rows)),
        check_player_speed(tables.get("players"), float(cfg.qc.max_player_speed_mps)),
        check_ball_speed(tables.get("ball"), tables.get("shots"), float(cfg.qc.max_ball_speed_mps)),
        check_players_per_side(tables.get("players"), int(cfg.qc.max_players_per_side)),
    ]
    report = {"dir": str(out), "passed": all(r.passed for r in results), "checks": [asdict(r) for r in results]}
    metrics_file = out / "metrics.json"
    if metrics_file.exists():
        try:
            document = json.loads(metrics_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            document = {}
        calibration = document.get("calibration", {}) if isinstance(document, dict) else {}
        calibration = calibration if isinstance(calibration, dict) else {}
        check = CheckResult(
            "calibration",
            calibration.get("status") != "failed",
            f"calibration status: {calibration.get('status', 'legacy')}; failed requires manual points",
        )
        report["checks"].append(asdict(check))
        report["passed"] &= check.passed
    (out / "qc.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
