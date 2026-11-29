"""The rest of SPEC §7's MVP eight per player (ACCEPTANCE M5 round 2 B, SPEC v2.13 §7 readings): K1's serve in-rate and
the server behind his baseline at the return, K2, K6, K8, K10, K11 by zone and by shot type, and K12 (v2 unforced).

Every rate carries its numerator and denominator; every KPI lists its denominator's rallies in the block's `rally_ids`
and, for SPEC v2.20's default-target KPIs, its moments in `evidence` (a rate's failing measurements in time order, a
distribution's every measurement worst first). The server is back at the return unless his feet stand more than
`metrics.server_back_margin_m` inside his baseline (SPEC v2.20). Rallies are the decoded ones (`kpis.observed`). The
shot columns `popup`, `popup_converted` and `attack_height` are read as the shots table has them (SPEC v2.13 §4.2),
never recomputed. Zones (SPEC v2.13 §3, `zone`): the line up to
`kitchen.at_line_max_m` behind the NVZ line (the NVZ included), transition up to `zones.transition_max_m` from the net,
the baseline beyond — of the contact point for K11; K6 reads the feet in transition only farther than
`metrics.transition_margin_m` from both of its edges (SPEC v2.21).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..config import Config
from ..geometry import COURT_LENGTH_M, NET_Y_M
from .kpis import ERRORS, FAULTS, IN_PLAY, Positions, landing_depth, observed
from .layout import HEIGHTS, SHOT_TYPES, ZONES, counts, dist, moments, rate

SOFT_BEFORE = ("dink", "drop", "return")  # K12: an error on a ball one of these sent is unforced (SPEC §7 v2)


def zone(y, cfg: Config) -> list[str | None]:
    """The KPI zone of each court y (None where unknown)."""
    line, back = cfg.zones.nvz_depth_m + cfg.kitchen.at_line_max_m, cfg.zones.transition_max_m
    d = np.abs(np.asarray(y, dtype=float) - NET_Y_M)
    return [
        None if not np.isfinite(v) else "line" if v <= line else "transition" if v <= back else "baseline" for v in d
    ]


def in_transition(y, cfg: Config) -> np.ndarray:
    """K6's rows in transition: more than `metrics.transition_margin_m` beyond the line zone's edge and no farther
    than `zones.transition_max_m` less that margin from the net (SPEC v2.21, Answer 77: 3.23-4.50 m); a foot point
    within its error of either edge counts as not in transition (it stays in the share's denominator). K11's zones
    unchanged."""
    line, m = cfg.zones.nvz_depth_m + cfg.kitchen.at_line_max_m, float(cfg.metrics.transition_margin_m)
    d = np.abs(np.asarray(y, dtype=float) - NET_Y_M)
    return (d > line + m) & (d <= cfg.zones.transition_max_m - m)


def flag(series: pd.Series) -> pd.Series:
    """A nullable bool column as plain bools (null is False)."""
    return series.astype("boolean").fillna(False).astype(bool)


def back_at(y: float, margin: float) -> bool:
    """Behind his baseline, or no more than `margin` inside it (SPEC v2.20: `metrics.server_back_margin_m`, the foot
    point's error; QC saw a server on his baseline read 0.00-0.15 m inside)."""
    return bool(y <= margin if y < NET_Y_M else y >= COURT_LENGTH_M - margin)


def put(block: dict[str, Any], key: str, value: dict[str, Any], rally_ids, evidence=None, worst_first=False) -> None:
    """A KPI's block, its rallies and, given its items, its evidence moments (`layout.moments`)."""
    block[key] = value
    block["rally_ids"][key] = sorted({int(r) for r in rally_ids})
    if evidence is not None:
        block["evidence"][key] = moments(evidence, worst_first)


def times(shots: pd.DataFrame) -> list[tuple[int, float]]:
    """(rally, t) of each shot: a rate's failing measurements."""
    return list(zip(shots.rally_id.astype(int), shots.t.astype(float), strict=True))


def serve_and_return(block, pid: str, own: pd.DataFrame, shots: pd.DataFrame, pos: Positions, cfg: Config) -> None:
    """K1_serve_in_rate (over serves with a known outcome, with `n_unknown`), K1_server_back_at_return_rate and
    K2_return_depth_m, with their evidence (the serves not in, the returns he was not back at, every return depth)."""
    serves = own[own.idx == 1]
    known = serves[serves.outcome != "unknown"]  # SPEC v2.14: over serves with a known outcome
    value = rate(int(known.outcome.isin(IN_PLAY).sum()), len(known)) | {"n_unknown": len(serves) - len(known)}
    put(block, "K1_serve_in_rate", value, known.rally_id, times(known[~known.outcome.isin(IN_PLAY)]))
    back, seen, inside = 0, [], []
    for s in serves.itertuples():
        ret = shots[(shots.rally_id == s.rally_id) & (shots.idx == 2) & (shots.team != s.team)]
        row = pos.at(pid, int(ret.frame.iloc[0])) if len(ret) else None
        if row is not None and np.isfinite(row.y):
            ok = back_at(float(row.y), float(cfg.metrics.server_back_margin_m))
            back, seen = back + ok, [*seen, s.rally_id]
            inside += [] if ok else [(int(s.rally_id), float(ret.t.iloc[0]))]
    put(block, "K1_server_back_at_return_rate", rate(back, len(seen)), seen, inside)
    returns = [(int(s.rally_id), float(s.t), landing_depth(s, pos)) for s in own[own.idx == 2].itertuples()]
    returns = [(r, t, d) for r, t, d in returns if d is not None]
    depths = [d for _, _, d in returns]
    good = float(np.mean(np.asarray(depths) <= cfg.metrics.serve_depth_good_m)) if depths else None  # "same as K1"
    put(block, "K2_return_depth_m", dist(depths, pct_within_1_5m=good), [r for r, _, _ in returns], returns, True)


def transition(block, pid: str, rallies: pd.DataFrame, against: pd.DataFrame, pos: Positions, cfg: Config) -> None:
    """K6: seconds in transition per rally he is seen in (zeros included; frames counted at his track's frame period)
    and the share of the opponents' contacts at which his feet stand in transition. Its evidence: each rally's
    seconds, worst first, at the start of his longest run of rows in transition (else the rally's start)."""
    rows = pos.rows.get(pid)
    steps = np.diff(rows.drop_duplicates("frame").t.to_numpy(float)) if rows is not None else np.zeros(0)
    period = float(np.median(steps)) if len(steps) else 0.0  # one frame: no period, no dwell
    dwell, ids, found = [], [], []
    for r in rallies.itertuples():
        w = pos.window(pid, float(r.t_start), float(r.t_end)).drop_duplicates("frame")
        if len(w):
            inside = in_transition(w.y, cfg)
            dwell.append(int(inside.sum()) * period)
            ids.append(r.rally_id)
            found.append((int(r.rally_id), longest_run(w.t.to_numpy(float), inside, float(r.t_start)), dwell[-1]))
    at = [pos.at(pid, int(s.frame)) for s in against.itertuples()]
    seen = np.asarray([row.y for row in at if row is not None], dtype=float)
    seen = seen[np.isfinite(seen)]
    share = float(in_transition(seen, cfg).mean()) if len(seen) else None
    put(block, "K6_transition_dwell_s", dist(dwell, pct_at_opp_contact=share), ids, found, True)


def longest_run(t: np.ndarray, inside: np.ndarray, start: float) -> float:
    """The time of the first row of the longest run of consecutive `inside` rows (the earliest of equal runs), else
    `start`."""
    best, best_at, run = 0, start, 0
    for k, flag_ in enumerate(inside):
        run = run + 1 if flag_ else 0
        if run > best:
            best, best_at = run, float(t[k - run + 1])
    return best_at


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
        lost = decided[(decided.rally_id.map(winners) != team).astype(bool)]
        put(block, "K8_speedup_win_rate", rate(len(decided) - len(lost), len(decided)), decided.rally_id, times(lost))
        put(block, "K8_speedup_by_height", counts(HEIGHTS, fast.attack_height.value_counts().to_dict()), fast.rally_id)
        soft = own[own.popup.notna()]  # SPEC v2.20: over the decided ones (null within popup_margin_m of the line)
        pops = soft[flag(soft.popup)]
        put(block, "K10_popup_rate", rate(len(pops), len(soft)), soft.rally_id, times(pops))
        put(block, "K10_popup_converted_rate", rate(int(flag(pops.popup_converted).sum()), len(pops)), pops.rally_id)
        errors = own[own.outcome.isin(list(ERRORS))]
        where = pd.Series(zone(errors.contact_y, cfg), dtype=object).value_counts().to_dict()
        put(block, "K11_error_by_zone", counts(ZONES, where), errors.rally_id)
        kinds = errors.shot_type.where(errors.shot_type.isin(SHOT_TYPES), "unknown").value_counts().to_dict()
        put(block, "K11_error_by_shot_type", counts(SHOT_TYPES, kinds), errors.rally_id)
        after = own[own.idx >= 2]
        incoming = [sent.get((r, i - 1)) for r, i in zip(after.rally_id, after.idx, strict=True)]
        unforced = after.outcome.isin(list(FAULTS)).to_numpy() & np.isin(np.array(incoming, dtype=object), SOFT_BEFORE)
        put(
            block,
            "K12_unforced_error_rate",
            rate(int(unforced.sum()), len(after)),
            after.rally_id,
            times(after[unforced]),
        )
