"""Point segmentation (SPEC 5.6 v2.12): where a rally may start and where the players end a point, from the players alone.
A serve is set up: every tracked player of the serving team stands still deep in his half, one within
`rally.serve_line_m` of his baseline or behind it, for half a dead-ball period (`rally.min_dead_s`, read in eighths of
it); its zone lasts half a period after the formation breaks. A rally under way may also open at the clip start or
after a stretch without players (an insert, a cut). Without segmentation (`rally.points` off: drills) none of it holds.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import Config
from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M, NVZ_NEAR_Y_M

DEEP = (NET_Y_M - NVZ_NEAR_Y_M + NET_Y_M) / 2  # beyond the middle of a service court, from the net
SERVE, UNSEEN, UNDER_WAY = 1, 2, 3  # how a label may open a rally: its serve, after an unseen serve, under way


@dataclass(frozen=True)
class Setup:
    t0: float  # the formation holds from here (the serve comes half a dead-ball period later at the earliest) ...
    t1: float  # ... to here; the zone ends half a period later
    team: str
    side: int  # the half it serves from (0 near, 1 far)


def setups(players: pd.DataFrame, cfg: Config) -> list[Setup]:
    """The serve setups of the clip, in time order (gaps of two bins bridged)."""
    if players.empty:
        return []
    size = cfg.rally.min_dead_s / 8
    g = players.assign(b=np.floor(players.t / size).astype(int))
    g = (
        g.groupby(["b", "player_id"])
        .agg(y=("y", "median"), speed=("speed", "mean"), team=("team", "first"))
        .reset_index()
    )
    line, g["far"] = cfg.rally.serve_line_m, g.y >= NET_Y_M
    g["still"] = g.speed <= cfg.technique.stationary_max_speed_mps
    g["back"] = np.where(g.far, g.y >= COURT_LENGTH_M - line, g.y <= line) & g.still
    g["deep"] = (g.y - NET_Y_M).abs() >= DEEP
    agg = dict(deep=("deep", "all"), back=("back", "any"), still=("still", "all"), far=("far", "mean"))
    teams = g.groupby(["b", "team"]).agg(**agg).reset_index()
    teams, out = teams[teams.deep & teams.back & teams.still], []
    for team, part in teams.groupby("team"):
        bins = np.sort(part.b.to_numpy())
        cut = np.flatnonzero(np.diff(bins) > 3)
        for a, z in zip(np.r_[0, cut + 1], np.r_[cut, len(bins) - 1], strict=True):
            if bins[z] - bins[a] + 1 >= 4:
                far = part.far[part.b.between(bins[a], bins[z])].mean() >= 0.5
                out.append(Setup(float(bins[a] * size), float((bins[z] + 1) * size), str(team), int(far)))
    return sorted(out, key=lambda s: s.t0)


def openings(players: pd.DataFrame, cfg: Config) -> np.ndarray:
    """The clip start and the end of every stretch without players' rows longer than half a dead-ball period."""
    t = np.sort(players.t.unique()) if len(players) else np.zeros(0)
    return np.r_[t[0], t[np.flatnonzero(np.diff(t) > cfg.rally.min_dead_s / 2) + 1]] if len(t) else t


def start(t: float, team, side: int, deep: bool, zones: list[Setup], opened: np.ndarray, cfg: Config) -> int:
    """How a label at t may open a rally: the serve, by a deep player of the set team in its zone; under way after an
    opening (or always without segmentation: drills); after a serve unseen, the other team's contact or a floor contact
    on the other half (`team` None); else never (0)."""
    hold = cfg.rally.min_dead_s / 2
    zoned = [z for z in zones if z.t0 + hold <= t <= z.t1 + hold] if cfg.rally.points else []
    if team is not None and deep and any(z.team == team for z in zoned):
        return SERVE
    if not cfg.rally.points or ((opened <= t) & (opened > t - cfg.rally.lost_ball_s)).any():
        return UNDER_WAY
    return UNSEEN if any(z.team != team if team is not None else z.side != side for z in zoned) else 0


def groups(times: np.ndarray, zones: list[Setup], cfg: Config) -> np.ndarray:
    """Per candidate time: the index of the setup it is in (overlapping serve zones of both teams are one), -1 none."""
    spans: list[list[float]] = []
    for z in sorted(zones if cfg.rally.points else [], key=lambda z: z.t0):  # drills: no setups
        a, b = z.t0 + cfg.rally.min_dead_s / 2, z.t1 + cfg.rally.min_dead_s / 2
        if spans and a <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], b)
        else:
            spans.append([a, b])
    out = np.full(len(times), -1)
    for k, (a, b) in enumerate(spans):
        out[(times >= a) & (times <= b)] = k
    return out


def relaxed(times: np.ndarray, players: pd.DataFrame, cfg: Config) -> np.ndarray:
    """Per candidate time: the players say the point is over within half a dead-ball period after it — one of them
    beyond a sideline by more than the line tolerance (`rally.serve_line_m`), or two partners farther apart than the
    court is wide less that tolerance at both lines (partners in play cover one half each). Not in drills."""
    out, ordered = np.zeros(len(times), dtype=bool), players.sort_values("t", kind="stable")
    clock, line = ordered.t.to_numpy(float), cfg.rally.serve_line_m
    for i, t in enumerate(times if cfg.rally.points else []):
        w = ordered.iloc[np.searchsorted(clock, t, side="right") : np.searchsorted(clock, t + cfg.rally.min_dead_s / 2)]
        last = w.groupby("player_id").tail(1)
        off = ((last.x < -line) | (last.x > COURT_WIDTH_M + line)).any()
        pairs = [g[["x", "y"]].to_numpy(float) for _, g in last.groupby("team") if len(g) == 2]
        out[i] = bool(off) or max((np.hypot(*(a - b)) for a, b in pairs), default=0.0) >= COURT_WIDTH_M - 2 * line
    return out
