"""Rally and team KPIs of SPEC §7 (ACCEPTANCE M5 round 1 B): K1, K3, K4, K5, K11, K18, K19, K20.

Every rate carries its numerator and denominator (`layout.rate`); every rally-based KPI lists the rallies behind it in
its block's `rally_ids` (KPI key -> rally ids, for clip links: AC-5.2). Rallies are the decoded ones: the score's
inferred rows (`review_flags` "inferred") have no events and no players' frames of their own, so they are left out.
"At the line" (SPEC §3): feet within `kitchen.at_line_max_m` behind the NVZ line, not inside the NVZ. Players' positions
and speeds come from the players table at the contact's exact frame (K20: the set check's foot speed where the
technique table has its row, the contact unseen when that row has no usable value; the tracker's speed only for a
contact without a row, SPEC v2.20). Each player block's `evidence` lists the moments behind its KPIs (`layout.moments`,
SPEC v2.20): here K1's serve depths, K3's arrivals and, apart, its never-arrived rallies (SPEC v2.21: `…_never`, value
the seconds left in the rally), and K20's contacts at which he was not set.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd

from ..config import Config
from ..geometry import COURT_LENGTH_M, NET_Y_M
from .layout import ERROR_TYPES, THIRD_SHOT_KNOWN, THIRD_SHOT_TYPES, counts, dist, mix, moments, rate

ERRORS = {"error_net": "net", "error_out": "out", "fault_two_bounce": "two_bounce", "fault_nvz": "nvz"}
FAULTS = {"error_net", "error_out", "error_double_bounce", "fault_two_bounce", "fault_nvz"}
IN_PLAY = ("in_play", "winner")  # a shot's outcome in play: it landed in (SPEC v2.13 §7, K1 / K2)


def observed(rallies: pd.DataFrame) -> pd.DataFrame:
    """The decoded rallies: the score's inferred rows carry no events of their own."""
    if "review_flags" not in rallies:
        return rallies
    flags = rallies["review_flags"].map(lambda f: json.loads(f) if isinstance(f, str) and f else [])
    return rallies[~flags.map(lambda f: "inferred" in f)]


def at_line(y, cfg: Config) -> np.ndarray:
    d = np.abs(np.asarray(y, dtype=float) - NET_Y_M)
    return (d > cfg.zones.nvz_depth_m) & (d <= cfg.zones.nvz_depth_m + cfg.kitchen.at_line_max_m)


class Positions:
    """Each player's rows: his row at a contact's exact frame, his rows in a time window."""

    def __init__(self, players: pd.DataFrame):
        self.rows = {p: g.sort_values("frame") for p, g in players.groupby("player_id")}
        self.frames = {p: g.drop_duplicates("frame").set_index("frame") for p, g in self.rows.items()}
        self.none = players.iloc[0:0]  # a player without rows

    def at(self, pid: str, frame: int):
        g = self.frames.get(pid)
        return None if g is None or frame not in g.index else g.loc[frame]

    def window(self, pid: str, t0: float, t1: float) -> pd.DataFrame:
        g = self.rows.get(pid)
        return self.none if g is None else g[(g.t >= t0) & (g.t <= t1)]


def landing_depth(shot, pos: Positions) -> float | None:
    """K1 / K2 (SPEC v2.13 §7): a serve's or return's distance from its landing point to the receiving half's baseline,
    when its outcome is in play (the rules' call owns the service court) and it has a landing point on the receiving
    side of the net, the half the hitter does not stand in (his row at the contact, else the contact point; no line is
    judged here). None otherwise."""
    x, y = float(shot.landing_x), float(shot.landing_y)
    row = pos.at(shot.player_id, int(shot.frame))
    end = float(row.y) if row is not None else float(getattr(shot, "contact_y", np.nan))
    if shot.outcome not in IN_PLAY or not (np.isfinite(x) and np.isfinite(y) and np.isfinite(end)):
        return None
    if (y >= NET_Y_M) == (end >= NET_Y_M):  # a landing on the hitter's own side is not this shot's
        return None
    return abs(y) if end >= NET_Y_M else abs(COURT_LENGTH_M - y)


def serve_depth(serves: pd.DataFrame, pos: Positions) -> list[tuple[int, float, float]]:
    """K1's depths: (rally, the serve's time, depth) of each serve that has one."""
    found = [(int(s.rally_id), float(s.t), landing_depth(s, pos)) for s in serves.itertuples()]
    return [(r, t, d) for r, t, d in found if d is not None]


def arrival(pos: Positions, pid: str, t0: float, t_end: float, cfg: Config) -> float | None:
    """K3: from t0 to the first frame at the line before the rally's end; NaN if never; None if he is not tracked then."""
    w = pos.window(pid, t0, t_end)
    if w.empty:
        return None
    hit = at_line(w.y, cfg)
    return float(w.t.iloc[int(np.argmax(hit))] - t0) if hit.any() else np.nan


def both_at_line(pos: Positions, ids: list[str], t0: float, t1: float, cfg: Config) -> float | None:
    """K4: the first time inside [t0, t1] every player of the team on court stands at the line (at least two); inf if
    never; None when fewer than two of them are tracked (cannot tell)."""
    frames = [pos.window(p, t0, t1)[["frame", "t", "y"]].assign(on=lambda d: at_line(d.y, cfg)) for p in ids]
    frames = [f for f in frames if len(f)]
    if len(frames) < 2:
        return None
    joined = pd.concat(frames).groupby("frame").agg(t=("t", "first"), n=("on", "size"), on=("on", "all"))
    ready = joined[(joined.n >= 2) & joined.on]
    return float(ready.t.iloc[0]) if len(ready) else np.inf


def roles(mine: pd.DataFrame, serving: str | None) -> tuple:
    """K3's contacts: the return (shot 2, by the receiving team) and the third shot (shot 3, by the serving team)."""
    ret, third = mine[mine.idx == 2], mine[mine.idx == 3]
    serving = serving if serving is not None else (third.team.iloc[0] if len(third) else None)
    ret = ret if len(ret) and ret.team.iloc[0] != serving else ret.iloc[0:0]
    third = third if len(third) and third.team.iloc[0] == serving else third.iloc[0:0]
    return ret, third


def rally_kpis(match, teams: dict[str, list[str]], cfg: Config, out: dict[str, Any]) -> None:
    """Fill K1, K3, K4, K5, K11 (rally structure and errors) into `out` (metrics layout)."""
    rallies, shots = observed(match.rallies), match.shots
    shots = shots[shots.rally_id.isin(rallies.rally_id)] if len(shots) else shots
    pos = Positions(match.players)
    team_of = {p: t for t, ids in teams.items() for p in ids}
    k3: dict[str, list[tuple]] = {p: [] for p in team_of}  # (rally, the contact's t, seconds, seconds left)
    line_first = {t: [0, 0, []] for t in teams}
    thirds = []  # the serving team's third shots (K5)
    for r in rallies.itertuples():
        mine = shots[shots.rally_id == r.rally_id].sort_values("idx")
        server = getattr(r, "server_id", None)
        ret, third = roles(mine, team_of.get(server) if isinstance(server, str) else None)
        cases = [(ret.player_id.iloc[0], float(ret.t.iloc[0]))] if len(ret) else []
        if len(third):
            thirds.append(third.iloc[0])
            cases += [(p, float(third.t.iloc[0])) for p in teams.get(third.team.iloc[0], [])]
        for p, t0 in cases:
            value = arrival(pos, p, t0, float(r.t_end), cfg) if p in k3 else None
            if value is not None:  # not tracked in the rally: not counted
                k3[p].append((int(r.rally_id), t0, value, float(r.t_end) - t0))
        first = {t: both_at_line(pos, ids, float(r.t_start), float(r.t_end), cfg) for t, ids in teams.items()}
        if any(v is None for v in first.values()):
            continue  # a team's pair is not tracked in this rally: line first cannot be told
        for t in teams:
            line_first[t][1] += 1
            line_first[t][2].append(int(r.rally_id))
            others = [v for u, v in first.items() if u != t]
            line_first[t][0] += int(np.isfinite(first[t]) and all(first[t] < v for v in others))
    for pid, block in out["players"].items():
        ids, evidence = block["rally_ids"], block["evidence"]
        served = serve_depth(shots[(shots.idx == 1) & (shots.player_id == pid)], pos)
        depths = [d for _, _, d in served]
        good = float(np.mean(np.asarray(depths) <= cfg.metrics.serve_depth_good_m)) if depths else None
        block["K1_serve_depth_m"] = dist(depths, pct_within_1_5m=good)
        ids["K1_serve_depth_m"] = [r for r, _, _ in served]
        evidence["K1_serve_depth_m"] = moments(served, worst_first=True)
        values = k3.get(pid, [])  # SPEC v2.21 (Answer 76): the arrivals are K3 (its n), the never-arrived a list apart
        came = [(r, t, v) for r, t, v, _ in values if np.isfinite(v)]
        never = [(r, t, left) for r, t, v, left in values if not np.isfinite(v)]  # value: the seconds left in the rally
        block["K3_kitchen_arrival_s"] = dist([v for _, _, v in came], n_never=len(never))
        ids["K3_kitchen_arrival_s"] = sorted({r for r, _, _ in came})
        ids["K3_kitchen_arrival_s_never"] = sorted({r for r, _, _ in never})
        evidence["K3_kitchen_arrival_s"] = moments(came, worst_first=True)
        evidence["K3_kitchen_arrival_s_never"] = moments(never, worst_first=True)  # the longest time left first
        own = shots[shots.player_id == pid]
        errors = own[own.outcome.isin(list(ERRORS))]
        block["K11_error_counts"] = counts(ERROR_TYPES, errors.outcome.map(ERRORS).value_counts().to_dict())
        ids["K11_error_counts"] = sorted({int(r) for r in errors.rally_id})
    winners = dict(zip(rallies.rally_id, rallies.winner_team, strict=True))
    for team, block in out["teams"].items():
        ids = block["rally_ids"]
        num, den, rally_list = line_first[team]
        block["K4_line_first_rate"] = rate(num, den)
        ids["K4_line_first_rate"] = rally_list
        third = pd.DataFrame([s for s in thirds if s.team == team], columns=shots.columns)
        kinds = third.shot_type.where(third.shot_type.isin(THIRD_SHOT_TYPES), "other").where(
            third.shot_type != "unknown", "unknown"
        )
        decided = third.rally_id.map(lambda r: isinstance(winners.get(r), str))  # a rally without a winner: not in it
        won = {k: rate(int(sum(winners.get(r) == team for r in third.rally_id[(kinds == k) & decided])),
                       int(((kinds == k) & decided).sum())) for k in THIRD_SHOT_KNOWN}  # fmt: skip
        ready = third.get("receivers_at_line", pd.Series(None, index=third.index, dtype=object)).astype("boolean")
        by = {
            key: mix(kinds[(ready == value).fillna(False).astype(bool)])
            for key, value in (("true", True), ("false", False))
        }
        block["K5_third_shot_mix"] = {**mix(kinds), "win_rate": won, "by_receivers_at_line": by}
        ids["K5_third_shot_mix"] = sorted({int(r) for r in third.rally_id})


def team_kpis(match, teams: dict[str, list[str]], cfg: Config, out: dict[str, Any]) -> None:
    """Fill K18, K19, K20 (partners and opponent contacts) into `out`; contacts read the players' rows at their frame,
    K20 the set check's foot speed where the technique table has its row (SPEC v2.16, v2.20)."""
    rallies, shots, players = observed(match.rallies), match.shots, match.players
    shots = shots[shots.rally_id.isin(rallies.rally_id)] if len(shots) else shots
    pos = Positions(players)
    m = cfg.metrics
    clock = players.t.to_numpy(float)
    owner = np.full(len(players), -1)
    for r in rallies.itertuples():
        owner[(clock >= float(r.t_start)) & (clock <= float(r.t_end))] = int(r.rally_id)
    live = players.assign(rally=owner)[owner >= 0]
    for team, block in out["teams"].items():
        ids = block["rally_ids"]
        mine = live[live.team == team]
        both = mine[mine.groupby("frame").frame.transform("size") == 2]
        span = both.groupby("frame").agg(x1=("x", "max"), y1=("y", "max"), x0=("x", "min"), y0=("y", "min"))
        gaps = np.hypot(span.x1 - span.x0, span.y1 - span.y0).to_numpy()
        share = float(np.mean((gaps >= m.partner_dist_min_m) & (gaps <= m.partner_dist_max_m))) if len(gaps) else None
        block["K18_partner_distance_m"] = dist(gaps, pct_time_2_4m=share)
        ids["K18_partner_distance_m"] = sorted({int(r) for r in both.rally})
        against = shots[shots.team.notna() & (shots.team != team)]
        split, seen, rally_list = 0, 0, set()
        for s in against.itertuples():
            ys = [row.y for p in teams[team] if (row := pos.at(p, int(s.frame))) is not None]
            if len(ys) == 2:
                seen += 1
                split += int(abs(ys[0] - ys[1]) > m.split_dy_m)
                rally_list.add(int(s.rally_id))
        block["K19_split_rate"] = rate(split, seen)
        ids["K19_split_rate"] = sorted(rally_list)
    team_of = {p: t for t, ids in teams.items() for p in ids}
    tech = getattr(match, "technique", None)
    tech = tech if tech is not None and len(tech) else pd.DataFrame(columns=["shot_id", "player_id", "check", "value"])
    sets = tech[tech.check == "set_at_opponent_contact"]
    keys = list(zip(sets.shot_id.astype(int), sets.player_id.astype(str), strict=True))
    usable = sets.value.astype(float).where(sets.value.astype(float) <= float(cfg.qc.max_player_speed_mps))
    measured = dict(zip(keys, usable, strict=True))  # SPEC v2.20 (Answer 73): NaN = a set row with no usable value
    for pid, block in out["players"].items():
        ids = block["rally_ids"]
        against = shots[shots.team.notna() & (shots.team != team_of.get(pid))]
        still, seen, tracked, rally_list, moving = 0, 0, 0, set(), []
        for s in against.itertuples():  # SPEC v2.16 / v2.20: the set check's foot speed; the tracker's without a row
            speed = measured.get((int(getattr(s, "shot_id", -1)), pid))
            if speed is None:
                row = pos.at(pid, int(s.frame))
                if row is None or not np.isfinite(row.speed):
                    continue
                speed, tracked = float(row.speed), tracked + 1
            if not np.isfinite(speed):  # a set row the better sensor could not read: unseen, not re-read
                continue
            seen += 1
            still += int(speed < m.set_max_speed_mps)
            rally_list.add(int(s.rally_id))
            moving += [] if speed < m.set_max_speed_mps else [(int(s.rally_id), float(s.t))]
        block["K20_set_at_contact_rate"] = {**rate(still, seen), "n_track": tracked}
        ids["K20_set_at_contact_rate"] = sorted(rally_list)
        block["evidence"]["K20_set_at_contact_rate"] = moments(moving)  # the contacts at which he was not set
