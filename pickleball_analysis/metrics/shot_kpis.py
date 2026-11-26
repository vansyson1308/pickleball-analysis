"""The rest of SPEC §7's MVP eight per player (ACCEPTANCE M5 round 2 B, SPEC v2.13 §7 readings): K1's serve in-rate and
the server behind his baseline at the return, K2, K6, K8, K10, K11 by zone and by shot type, and K12 (v2 unforced).

Every rate carries its numerator and denominator; every KPI lists its denominator's rallies in the block's `rally_ids`.
Rallies are the decoded ones (`kpis.observed`). The shot columns `popup`, `popup_converted` and `attack_height` are read
as the shots table has them (SPEC v2.13 §4.2), never recomputed. Zones (SPEC v2.13 §3, `zone`): the line up to
`kitchen.at_line_max_m` behind the NVZ line (the NVZ included), transition up to `zones.transition_max_m` from the net,
the baseline beyond — of the feet for K6, of the contact point for K11.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..config import Config
from ..geometry import COURT_LENGTH_M, NET_Y_M
from .kpis import ERRORS, FAULTS, IN_PLAY, Positions, landing_depth, observed
from .layout import HEIGHTS, SHOT_TYPES, ZONES, counts, dist, rate

SOFT_BEFORE = ("dink", "drop", "return")  # K12: an error on a ball one of these sent is unforced (SPEC §7 v2)


def zone(y, cfg: Config) -> list[str | None]:
    """The KPI zone of each court y (None where unknown)."""
    line, back = cfg.zones.nvz_depth_m + cfg.kitchen.at_line_max_m, cfg.zones.transition_max_m
    d = np.abs(np.asarray(y, dtype=float) - NET_Y_M)
    return [
        None if not np.isfinite(v) else "line" if v <= line else "transition" if v <= back else "baseline" for v in d
    ]


def flag(series: pd.Series) -> pd.Series:
    """A nullable bool column as plain bools (null is False)."""
    return series.astype("boolean").fillna(False).astype(bool)


def behind_baseline(y: float) -> bool:
    return bool(y < 0.0 if y < NET_Y_M else y > COURT_LENGTH_M)


def put(block: dict[str, Any], key: str, value: dict[str, Any], rally_ids) -> None:
    block[key] = value
    block["rally_ids"][key] = sorted({int(r) for r in rally_ids})


def serve_and_return(block, pid: str, own: pd.DataFrame, shots: pd.DataFrame, pos: Positions, cfg: Config) -> None:
    """K1_serve_in_rate (over serves with a known outcome, with `n_unknown`), K1_server_back_at_return_rate and
    K2_return_depth_m."""
    serves = own[own.idx == 1]
    known = serves[serves.outcome != "unknown"]  # SPEC v2.14: over serves with a known outcome
    value = rate(int(known.outcome.isin(IN_PLAY).sum()), len(known)) | {"n_unknown": len(serves) - len(known)}
    put(block, "K1_serve_in_rate", value, known.rally_id)
    back, seen = 0, []
    for s in serves.itertuples():
        ret = shots[(shots.rally_id == s.rally_id) & (shots.idx == 2) & (shots.team != s.team)]
        row = pos.at(pid, int(ret.frame.iloc[0])) if len(ret) else None
        if row is not None and np.isfinite(row.y):
            back, seen = back + behind_baseline(float(row.y)), [*seen, s.rally_id]
    put(block, "K1_server_back_at_return_rate", rate(back, len(seen)), seen)
    returns = [(s.rally_id, landing_depth(s, pos)) for s in own[own.idx == 2].itertuples()]
    returns = [(r, d) for r, d in returns if d is not None]
    depths = [d for _, d in returns]
    good = float(np.mean(np.asarray(depths) <= cfg.metrics.serve_depth_good_m)) if depths else None  # "same as K1"
    put(block, "K2_return_depth_m", dist(depths, pct_within_1_5m=good), [r for r, _ in returns])


def transition(block, pid: str, rallies: pd.DataFrame, against: pd.DataFrame, pos: Positions, cfg: Config) -> None:
    """K6: seconds in transition per rally he is seen in (zeros included; frames counted at his track's frame period)
    and the share of the opponents' contacts at which his feet stand in transition."""
    rows = pos.rows.get(pid)
    period = float(np.median(np.diff(rows.drop_duplicates("frame").t))) if rows is not None and len(rows) > 1 else 0.0
    dwell, ids = [], []
    for r in rallies.itertuples():
        w = pos.window(pid, float(r.t_start), float(r.t_end)).drop_duplicates("frame")
        if len(w):
            dwell.append(sum(z == "transition" for z in zone(w.y, cfg)) * period)
            ids.append(r.rally_id)
    at = [pos.at(pid, int(s.frame)) for s in against.itertuples()]
    where = [z for z in zone([row.y for row in at if row is not None], cfg) if z is not None]
    share = sum(z == "transition" for z in where) / len(where) if where else None
    put(block, "K6_transition_dwell_s", dist(dwell, pct_at_opp_contact=share), ids)


def player_kpis(match, teams: dict[str, list[str]], cfg: Config, out: dict[str, Any]) -> None:
    """Fill the per-player KPIs above into `out` (metrics layout)."""
    rallies, shots = observed(match.rallies), match.shots
    shots = shots[shots.rally_id.isin(rallies.rally_id)] if len(shots) else shots
    pos = Positions(match.players)
    team_of = {p: t for t, ids in teams.items() for p in ids}
    winners = dict(zip(rallies.rally_id, rallies.winner_team, strict=True))
    sent = dict(zip(zip(shots.rally_id, shots.idx, strict=True), shots.shot_type, strict=True))
    for pid, block in out["players"].items():
        team, own = team_of.get(pid), shots[shots.player_id == pid]
        serve_and_return(block, pid, own, shots, pos, cfg)
        transition(block, pid, rallies, shots[shots.team.notna() & (shots.team != team)], pos, cfg)
        fast = own[own.shot_type == "speedup"]
        decided = fast[fast.rally_id.map(lambda r: isinstance(winners.get(r), str)).astype(bool)]
        put(block, "K8_speedup_count", {"count": len(fast)}, fast.rally_id)
        won = int(sum(winners[r] == team for r in decided.rally_id))
        put(block, "K8_speedup_win_rate", rate(won, len(decided)), decided.rally_id)
        put(block, "K8_speedup_by_height", counts(HEIGHTS, fast.attack_height.value_counts().to_dict()), fast.rally_id)
        soft = own[own.popup.notna()]
        pops = soft[flag(soft.popup)]
        put(block, "K10_popup_rate", rate(len(pops), len(soft)), soft.rally_id)
        put(block, "K10_popup_converted_rate", rate(int(flag(pops.popup_converted).sum()), len(pops)), pops.rally_id)
        errors = own[own.outcome.isin(list(ERRORS))]
        where = pd.Series(zone(errors.contact_y, cfg), dtype=object).value_counts().to_dict()
        put(block, "K11_error_by_zone", counts(ZONES, where), errors.rally_id)
        kinds = errors.shot_type.where(errors.shot_type.isin(SHOT_TYPES), "unknown").value_counts().to_dict()
        put(block, "K11_error_by_shot_type", counts(SHOT_TYPES, kinds), errors.rally_id)
        after = own[own.idx >= 2]
        incoming = [sent.get((r, i - 1)) for r, i in zip(after.rally_id, after.idx, strict=True)]
        unforced = after.outcome.isin(list(FAULTS)).to_numpy() & np.isin(np.array(incoming, dtype=object), SOFT_BEFORE)
        put(block, "K12_unforced_error_rate", rate(int(unforced.sum()), len(after)), after.rally_id)
