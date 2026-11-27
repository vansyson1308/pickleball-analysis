"""Column schemas for the SPEC §4.2 output tables."""

from __future__ import annotations

import pandas as pd

# dtype vocabulary: "int64", "Int64" (nullable int), "float64", "bool", "boolean" (nullable bool),
# "str" (object of str/None), "list" (object holding a flat list of floats)
TABLE_SCHEMAS: dict[str, dict[str, str]] = {
    "players": {
        "frame": "int64",
        "t": "float64",
        "player_id": "str",
        "team": "str",
        "u": "float64",
        "v": "float64",
        "x": "float64",
        "y": "float64",
        "speed": "float64",
        "conf": "float64",
        "interpolated": "bool",
    },
    "ball": {
        "frame": "int64",
        "t": "float64",
        "u": "float64",
        "v": "float64",
        "conf": "float64",
        "source": "str",
        "x": "float64",
        "y": "float64",
        "z": "float64",
        "segment_id": "int64",
    },
    "events": {
        "event_id": "int64",
        "type": "str",
        "frame": "int64",
        "t": "float64",
        "player_id": "str",
        "x": "float64",
        "y": "float64",
        "z": "float64",
        "conf": "float64",
        "attrs": "str",
    },
    "contacts": {
        "contact_id": "int64",
        "frame": "int64",
        "t": "float64",
        "kind": "str",
        "player_id": "str",
        "u": "float64",
        "v": "float64",
        "conf": "float64",
        "event_id": "Int64",
        "evidence": "str",
    },
    "shots": {
        "shot_id": "int64",
        "rally_id": "int64",
        "idx": "int64",
        "player_id": "str",
        "team": "str",
        "frame": "int64",
        "t": "float64",
        "contact_x": "float64",
        "contact_y": "float64",
        "contact_z": "float64",
        "is_volley": "boolean",
        "shot_type": "str",
        "landing_x": "float64",
        "landing_y": "float64",
        "landing_zone": "str",
        "speed_out": "float64",
        "apex_z": "float64",
        "net_clearance": "float64",
        "outcome": "str",
        "confidence": "float64",
        "attack_height": "str",
        "popup": "boolean",
        "popup_converted": "boolean",
        "receivers_at_line": "boolean",
    },
    "rallies": {
        "rally_id": "int64",
        "t_start": "float64",
        "t_end": "float64",
        "server_id": "str",
        "receiver_id": "str",
        "n_shots": "Int64",
        "winner_team": "str",
        "end_reason": "str",
        "score_before": "str",
        "score_after": "str",
        "parity_ok": "boolean",
        "identity_conf": "str",
        "review_flags": "str",
        "clip_path": "str",
    },
    "pose": {
        "frame": "int64",
        "player_id": "str",
        "kp": "list",
        "source": "str",
    },
    "technique": {
        "shot_id": "int64",
        "player_id": "str",
        "check": "str",
        "value": "float64",
        "unit": "str",
        "verdict": "str",
        "keyframe_path": "str",
        "band": "float64",  # SPEC v2.16: the +- on value (same unit), null where the check gives none
    },
}

TABLE_NAMES: tuple[str, ...] = tuple(TABLE_SCHEMAS)

EVENT_TYPES = ("hit", "bounce", "net_cross", "serve", "rally_end")
CONTACT_KINDS = ("paddle", "hand", "floor", "none", "foreign")
BALL_SOURCES = ("det", "interp", "fit")
SHOT_OUTCOMES = (
    "in_play",
    "winner",
    "error_net",
    "error_out",
    "error_double_bounce",
    "fault_two_bounce",
    "fault_nvz",
    "unknown",
)
TECHNIQUE_VERDICTS = ("ok", "flag", "uncertain")


def _pandas_dtype(kind: str) -> str:
    return "object" if kind in ("str", "list") else kind


def empty_table(name: str) -> pd.DataFrame:
    """Zero-row DataFrame with the exact columns and dtypes of table ``name``."""
    schema = TABLE_SCHEMAS[name]
    return pd.DataFrame({col: pd.Series([], dtype=_pandas_dtype(kind)) for col, kind in schema.items()})


def conform(df: pd.DataFrame | None, name: str) -> pd.DataFrame:
    """Return ``df`` with exactly the schema's columns (missing ones added as null) in schema order and dtypes."""
    schema = TABLE_SCHEMAS[name]
    if df is None or len(df) == 0:
        return empty_table(name)
    out = pd.DataFrame(index=range(len(df)))
    src = df.reset_index(drop=True)
    for col, kind in schema.items():
        if col in src.columns:
            series = src[col]
        else:
            series = pd.Series([None] * len(src))
        out[col] = _coerce(series, kind)
    return out


def _coerce(series: pd.Series, kind: str) -> pd.Series:
    if kind == "float64":
        return pd.to_numeric(series, errors="coerce").astype("float64")
    if kind == "int64":
        return pd.to_numeric(series, errors="raise").astype("int64")
    if kind == "Int64":
        return pd.to_numeric(series, errors="coerce").astype("Int64")
    if kind == "bool":
        return series.map(lambda v: False if pd.isna(v) else bool(v)).astype(bool)
    if kind == "boolean":
        return series.astype("boolean")
    if kind == "str":
        return series.astype(object).where(series.notna(), None).map(lambda v: v if v is None else str(v))
    return series.astype(object)


def schema_mismatches(df: pd.DataFrame, name: str) -> list[str]:
    """Human-readable list of column differences between ``df`` and the schema (empty = OK)."""
    expected = list(TABLE_SCHEMAS[name])
    got = list(df.columns)
    problems: list[str] = []
    missing = [c for c in expected if c not in got]
    extra = [c for c in got if c not in expected]
    if missing:
        problems.append(f"{name}: missing columns {missing}")
    if extra:
        problems.append(f"{name}: unexpected columns {extra}")
    if not missing and not extra and got != expected:
        problems.append(f"{name}: column order {got} != {expected}")
    return problems
