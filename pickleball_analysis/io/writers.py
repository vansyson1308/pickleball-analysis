"""Write MatchData tables (Parquet + CSV) and metrics.json into an output directory."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from ..types import MatchData
from .tables import TABLE_SCHEMAS, conform

_ARROW_TYPES: dict[str, pa.DataType] = {
    "int64": pa.int64(),
    "Int64": pa.int64(),
    "float64": pa.float64(),
    "bool": pa.bool_(),
    "boolean": pa.bool_(),
    "str": pa.string(),
    "list": pa.list_(pa.float64()),
}


def arrow_schema(name: str) -> pa.Schema:
    return pa.schema([(col, _ARROW_TYPES[kind]) for col, kind in TABLE_SCHEMAS[name].items()])


def write_table(df: pd.DataFrame, name: str, out_dir: Path) -> tuple[Path, Path]:
    """Write one table as ``<name>.parquet`` and ``<name>.csv``; returns both paths."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    table_df = conform(df, name)
    arrow_df = table_df.copy()
    for col, kind in TABLE_SCHEMAS[name].items():
        if kind == "list":
            arrow_df[col] = arrow_df[col].map(lambda v: None if v is None else [float(x) for x in np.ravel(v)])
    table = pa.Table.from_pandas(arrow_df, schema=arrow_schema(name), preserve_index=False)
    pq_path = out_dir / f"{name}.parquet"
    pq.write_table(table, pq_path)
    csv_df = table_df.copy()
    for col, kind in TABLE_SCHEMAS[name].items():
        if kind == "list":
            csv_df[col] = csv_df[col].map(lambda v: None if v is None else json.dumps([float(x) for x in np.ravel(v)]))
    csv_path = out_dir / f"{name}.csv"
    csv_df.to_csv(csv_path, index=False)
    return pq_path, csv_path


def read_table(out_dir: Path, name: str) -> pd.DataFrame:
    """Read a table back (Parquet preferred) with schema dtypes."""
    pq_path = Path(out_dir) / f"{name}.parquet"
    if pq_path.exists():
        return conform(pq.read_table(pq_path).to_pandas(), name)
    return conform(pd.read_csv(Path(out_dir) / f"{name}.csv"), name)


def _json_default(value: Any) -> Any:
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return None if not np.isfinite(value) else float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"not JSON serializable: {type(value)!r}")


def sanitize_json(value: Any) -> Any:
    """Replace NaN/inf with None recursively (metrics.json must be strict JSON)."""
    if isinstance(value, dict):
        return {str(k): sanitize_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_json(v) for v in value]
    if isinstance(value, (float, np.floating)):
        return None if not math.isfinite(float(value)) else float(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def write_json(obj: Any, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(sanitize_json(obj), indent=2, ensure_ascii=False, default=_json_default, allow_nan=False),
        encoding="utf-8",
    )
    return path


def write_match(match: MatchData, out_dir: str | Path) -> list[Path]:
    """Write every SPEC §4.2 table + metrics.json. Returns the written paths."""
    out = Path(out_dir)
    written: list[Path] = []
    for name in TABLE_SCHEMAS:
        written.extend(write_table(getattr(match, name), name, out))
    written.append(write_json(match.metrics, out / "metrics.json"))
    detail = match.info.get("calibration_detail")
    if isinstance(detail, dict):  # per-sample reprojection diagnostics + cameras (SPEC 5.3)
        written.append(write_json(detail, out / "calibration.json"))
    from .roster import write_proposal

    proposal = write_proposal(match, out)
    if proposal is not None:
        written.append(proposal)
    return written
