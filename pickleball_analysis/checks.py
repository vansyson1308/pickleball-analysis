"""Sanity checks behind `pba qc DIR` (writes DIR/qc.json).

Checks: table schemas, metrics.json against schemas/metrics.schema.json, player speed <= qc.max_player_speed_mps,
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
        return CheckResult("player_speed", True, "no player rows", None)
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
        return CheckResult("players_per_side", True, "no player rows", 0)
    df = players.assign(side=np.where(pd.to_numeric(players["y"], errors="coerce") < NET_Y_M, "near", "far"))
    per = df.groupby(["frame", "side"])["player_id"].nunique()
    vmax = int(per.max()) if len(per) else 0
    ids = df.groupby("team")["player_id"].nunique()
    ids_max = int(ids.max()) if len(ids) else 0
    ok = vmax <= limit and ids_max <= limit
    return CheckResult(
        "players_per_side",
        ok,
        f"max {vmax} players on one side in a frame, max {ids_max} ids per team (limit {limit})",
        vmax,
    )


def run_checks(out_dir: str | Path, config: Config | None = None) -> dict[str, Any]:
    cfg = ensure_config(config)
    out = Path(out_dir)
    tables_result, tables = check_tables(out)
    results = [
        tables_result,
        check_metrics(out),
        check_player_speed(tables.get("players"), float(cfg.qc.max_player_speed_mps)),
        check_ball_speed(tables.get("ball"), tables.get("shots"), float(cfg.qc.max_ball_speed_mps)),
        check_players_per_side(tables.get("players"), int(cfg.qc.max_players_per_side)),
    ]
    report = {"dir": str(out), "passed": all(r.passed for r in results), "checks": [asdict(r) for r in results]}
    (out / "qc.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
