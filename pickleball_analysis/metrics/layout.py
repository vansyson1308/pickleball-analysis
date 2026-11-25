"""metrics.json key layout (SPEC §7). Every key is always present; missing data -> null values.

Value shapes:
- distribution: {"mean", "median", "n"} (+ named extras)
- rate:         {"value", "num", "den"}   (value = num/den, null when den = 0)
- count:        {"count"}
- mix:          {"counts": {...}, "pct": {...}} (K5)
- scalar:       {"value"}
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import numpy as np

SCHEMA_VERSION = "1.0"

ERROR_TYPES = ("net", "out", "two_bounce", "nvz")
THIRD_SHOT_TYPES = ("drop", "drive", "lob")
THIRD_SHOT_KNOWN = (*THIRD_SHOT_TYPES, "other")  # other: a known type outside the three
THIRD_SHOT_KEYS = (*THIRD_SHOT_KNOWN, "unknown")  # unknown: counted, not in the mix (not computable)
TECHNIQUE_CHECKS = (
    "ready_position",
    "set_at_opponent_contact",
    "early_prep",
    "contact_in_front",
    "knee_vs_waist_bend",
    "stationary_at_contact",
    "backpedal",
    "serve_legality",
)
VERDICTS = ("ok", "flag", "uncertain")
PLAYER_RALLY_KPIS = ("K1_serve_depth_m", "K3_kitchen_arrival_s", "K3_kitchen_arrival_s_never", "K11_error_counts",
                     "K20_set_at_contact_rate")  # fmt: skip
TEAM_RALLY_KPIS = ("K4_line_first_rate", "K5_third_shot_mix", "K18_partner_distance_m", "K19_split_rate")


def dist(values: Iterable[float] | None = None, **extras: Any) -> dict[str, Any]:
    arr = np.asarray([] if values is None else list(values), dtype=float)
    arr = arr[np.isfinite(arr)]
    out: dict[str, Any] = {
        "mean": float(arr.mean()) if len(arr) else None,
        "median": float(np.median(arr)) if len(arr) else None,
        "n": int(len(arr)),
    }
    out.update(extras)
    return out


def rate(num: int | float = 0, den: int | float = 0) -> dict[str, Any]:
    return {"value": (float(num) / float(den)) if den else None, "num": num, "den": den}


def count(n: int | None = None) -> dict[str, Any]:
    return {"count": n}


def scalar(value: float | None = None) -> dict[str, Any]:
    return {"value": None if value is None or not np.isfinite(value) else float(value)}


def empty_player_block() -> dict[str, Any]:
    return {
        "K1_serve_depth_m": dist(pct_within_1_5m=None),
        "K2_return_depth_m": dist(pct_within_1_5m=None),
        "K3_kitchen_arrival_s": dist(n_never=None),
        "K6_transition_dwell_s": dist(pct_at_opp_contact=None),
        "K8_speedup_count": count(),
        "K8_speedup_win_rate": rate(),
        "K9_reset_success_rate": rate(),
        "K10_popup_rate": rate(),
        "K11_error_counts": {"counts": {t: None for t in ERROR_TYPES}},
        "K12_unforced_error_rate": rate(),
        "K13_winners": count(),
        "K14_net_clearance_m": {"soft": dist(), "drive": dist()},
        "K15_distance_m": scalar(),
        "K16_max_speed_mps": scalar(),
        "K17_avg_speed_in_rally_mps": scalar(),
        "K20_set_at_contact_rate": rate(),
        "K21_center_recovery_m": dist(),
        "K22_technique": {
            c: {"counts": {v: None for v in VERDICTS}, "pct": {v: None for v in VERDICTS}} for c in TECHNIQUE_CHECKS
        },
        "K23_prep_lead_ms": dist(),
        "heatmap": {"x_edges": None, "y_edges": None, "counts": None},
        "rally_ids": {k: [] for k in PLAYER_RALLY_KPIS},  # KPI key -> the rallies behind it (clip links, AC-5.2)
    }


def empty_team_block() -> dict[str, Any]:
    third = {"counts": {k: None for k in THIRD_SHOT_KEYS}, "pct": {k: None for k in THIRD_SHOT_KNOWN}}
    third["win_rate"] = {k: rate() for k in THIRD_SHOT_KNOWN}
    return {
        "K4_line_first_rate": rate(),
        "K5_third_shot_mix": third,
        "K7_dinks_per_rally": dist(),
        "K18_partner_distance_m": dist(pct_time_2_4m=None),
        "K19_split_rate": rate(),
        "K24_points_won_on_serve": count(),
        "K24_points_won_on_return": count(),
        "K24_side_outs": count(),
        "rally_ids": {k: [] for k in TEAM_RALLY_KPIS},
    }


def empty_match_block() -> dict[str, Any]:
    return {"K7_dinks_per_rally": dist(), "n_rallies": count()}


def empty_metrics(meta: dict[str, Any], teams: dict[str, list[str]]) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "meta": meta,
        "calibration": {"focal_px": None, "reproj_err_px": None, "locked": None},
        "match": empty_match_block(),
        "teams": {team: empty_team_block() for team in teams},
        "players": {pid: empty_player_block() for ids in teams.values() for pid in ids},
        "score": {"final": None, "games": [], "progression": [], "parity_violations": None},
    }


PLAYER_KPI_KEYS = tuple(k for k in empty_player_block() if k.startswith("K"))
TEAM_KPI_KEYS = tuple(empty_team_block())
MATCH_KPI_KEYS = tuple(k for k in empty_match_block() if k.startswith("K"))
