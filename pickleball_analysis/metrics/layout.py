"""metrics.json key layout (SPEC §7). Every key is always present; missing data -> null values.

Value shapes:
- distribution: {"mean", "median", "n"} (+ named extras)
- rate:         {"value", "num", "den"}   (value = num/den, null when den = 0)
- count:        {"count"}
- counts:       {"counts": {...}} (K8 by height, K11 by type / zone / shot type)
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
SHOT_TYPES = ("serve", "return", "drive", "drop", "dink", "lob", "overhead", "reset", "speedup", "unknown")
ZONES = ("line", "transition", "baseline")  # SPEC v2.13 §3, for the KPIs (K6, K11)
HEIGHTS = ("above", "below")  # a speedup's attack height (K8)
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
PLAYER_RALLY_KPIS = ("K1_serve_depth_m", "K1_serve_in_rate", "K1_server_back_at_return_rate", "K2_return_depth_m",
                     "K3_kitchen_arrival_s", "K3_kitchen_arrival_s_never", "K6_transition_dwell_s", "K8_speedup_count",
                     "K8_speedup_win_rate", "K8_speedup_by_height", "K10_popup_rate", "K10_popup_converted_rate",
                     "K9_reset_success_rate", "K11_error_counts", "K11_error_by_zone", "K11_error_by_shot_type",
                     "K12_unforced_error_rate", "K13_winners", "K14_net_clearance_m", "K20_set_at_contact_rate",
                     "K21_center_recovery_m")  # fmt: skip
TEAM_RALLY_KPIS = ("K4_line_first_rate", "K5_third_shot_mix", "K7_dinks_per_rally", "K18_partner_distance_m",
                   "K19_split_rate", "K24_points_won_on_serve", "K24_points_won_on_return", "K24_side_outs")  # fmt: skip
MATCH_RALLY_KPIS = ("K7_dinks_per_rally",)
EVIDENCE_KPIS = ("K1_serve_in_rate", "K1_server_back_at_return_rate", "K8_speedup_win_rate", "K10_popup_rate",
                 "K12_unforced_error_rate", "K20_set_at_contact_rate", "K1_serve_depth_m", "K2_return_depth_m",
                 "K3_kitchen_arrival_s", "K6_transition_dwell_s",
                 "K3_kitchen_arrival_s_never")  # fmt: skip  # SPEC v2.20: rates, then distributions; v2.21 K3's never


def moments(items: Iterable[tuple], worst_first: bool = False) -> list[dict[str, Any]]:
    """A KPI's evidence (SPEC v2.20): (rally_id, t) items of a rate's failing measurements, in time order, or
    (rally_id, t, value) items of a distribution, worst first (larger is worse, then by time), each
    {"rally_id", "t"[, "value"]}. Every value is a number (SPEC v2.21: K3's never-arrived have their own list)."""
    items = sorted(items, key=lambda m: (float(m[1]), int(m[0])))
    if worst_first:
        items = sorted(items, key=lambda m: -float(m[2]))  # stable: equal values stay in time order
        return [{"rally_id": int(r), "t": float(t), "value": float(v)} for r, t, v in items]
    return [{"rally_id": int(r), "t": float(t)} for r, t, *_ in items]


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
        "K1_serve_in_rate": rate() | {"n_unknown": None},  # SPEC v2.14: over known outcomes
        "K1_server_back_at_return_rate": rate(),
        "K2_return_depth_m": dist(pct_within_1_5m=None),
        "K3_kitchen_arrival_s": dist(n_never=None),
        "K6_transition_dwell_s": dist(pct_at_opp_contact=None),
        "K8_speedup_count": count(),
        "K8_speedup_win_rate": rate(),
        "K8_speedup_by_height": counts(HEIGHTS),
        "K9_reset_success_rate": rate(),
        "K10_popup_rate": rate(),
        "K10_popup_converted_rate": rate(),
        "K11_error_counts": counts(ERROR_TYPES),
        "K11_error_by_zone": counts(ZONES),
        "K11_error_by_shot_type": counts(SHOT_TYPES),
        "K12_unforced_error_rate": rate(),
        "K13_winners": count(),
        "K14_net_clearance_m": {"soft": dist(), "drive": dist()},
        "K15_distance_m": scalar(),
        "K16_max_speed_mps": scalar(),
        "K17_avg_speed_in_rally_mps": scalar(),
        "K20_set_at_contact_rate": {**rate(), "n_track": None},  # SPEC v2.16: the items read from the tracker
        "K21_center_recovery_m": dist(spacing_mean=None),
        "K22_technique": {
            c: {"counts": {v: None for v in VERDICTS}, "pct": {v: None for v in VERDICTS}} for c in TECHNIQUE_CHECKS
        },
        "K23_prep_lead_ms": dist(),
        "heatmap": {"x_edges": None, "y_edges": None, "counts": None},
        "rally_ids": {k: [] for k in PLAYER_RALLY_KPIS},  # KPI key -> the rallies behind it (clip links, AC-5.2)
        "evidence": {k: [] for k in EVIDENCE_KPIS},  # KPI key -> its moments (`moments`, SPEC v2.20)
    }


def counts(keys: Iterable[str], values: dict[str, int] | None = None) -> dict[str, Any]:
    """{"counts": {key: n}}: null counts until computed."""
    return {"counts": {k: None if values is None else int(values.get(k, 0)) for k in keys}}


def mix(kinds: Iterable[str] | None = None) -> dict[str, Any]:
    """K5's mix of third-shot kinds (`THIRD_SHOT_KEYS`): counts, and pct over the known kinds (`unknown` is counted,
    not computable). Null until computed."""
    if kinds is None:
        return {"counts": {k: None for k in THIRD_SHOT_KEYS}, "pct": {k: None for k in THIRD_SHOT_KNOWN}}
    kinds = list(kinds)
    n = {k: kinds.count(k) for k in THIRD_SHOT_KEYS}
    known = sum(n[k] for k in THIRD_SHOT_KNOWN)
    return {"counts": n, "pct": {k: n[k] / known if known else None for k in THIRD_SHOT_KNOWN}}


def empty_team_block() -> dict[str, Any]:
    third = mix()
    third["win_rate"] = {k: rate() for k in THIRD_SHOT_KNOWN}
    third["by_receivers_at_line"] = {"true": mix(), "false": mix()}  # SPEC v2.13 §7
    return {
        "K4_line_first_rate": rate(),
        "K5_third_shot_mix": third,
        "K7_dinks_per_rally": dist(),
        "K18_partner_distance_m": dist(pct_time_2_4m=None),
        "K19_split_rate": rate(),
        "K24_points_won_on_serve": rate(),
        "K24_points_won_on_return": rate(),
        "K24_side_outs": count(),
        "rally_ids": {k: [] for k in TEAM_RALLY_KPIS},
    }


def empty_match_block() -> dict[str, Any]:
    return {"K7_dinks_per_rally": dist(), "n_rallies": count(), "rally_ids": {k: [] for k in MATCH_RALLY_KPIS}}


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
