"""Team setups and end cues. Sample at min_dead_s/8: bridge two missing bins, require four for a half-period hold.
A server is within serve_line_m of the baseline; all tracked partners are still beyond mid-service-court depth.
Relaxed partners span court width less two line tolerances. A clip opening can expose a rally already under way."""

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
    """Admit a set team's deep serve, a receiving-side contact, or play already under way at a clip opening."""
    hold = cfg.rally.min_dead_s / 2
    zoned = [z for z in zones if z.t0 + hold <= t <= z.t1 + hold] if cfg.rally.points else []
    if team is not None and deep and any(z.team == team for z in zoned):
        return SERVE
    if not cfg.rally.points or ((opened <= t) & (opened > t - cfg.rally.lost_ball_s)).any():
        return UNDER_WAY
    return UNSEEN if any(z.team != team if team is not None else z.side != side for z in zoned) else 0


def groups(times: np.ndarray, zones: list[Setup], cfg: Config, through_play: bool = False) -> np.ndarray:
    """Per candidate time: the index of the setup it is in (overlapping serve zones of both teams are one), -1 none.
    One team's zones on one side less than `rally.min_dead_s` apart (a formation its serve broke) share the index, so
    candidates across them are one setup (its serve used once) unless `through_play` (owners keep their own)."""
    spans: list[list] = []
    for z in sorted(zones if cfg.rally.points else [], key=lambda z: z.t0):  # drills: no setups
        a, b = z.t0 + cfg.rally.min_dead_s / 2, z.t1 + cfg.rally.min_dead_s / 2
        if spans and a <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], b)
        else:
            held = spans and spans[-1][2] == (z.team, z.side) and a - spans[-1][1] < cfg.rally.min_dead_s
            spans.append([a, b, (z.team, z.side), spans[-1][3] if held and not through_play else len(spans)])
    out = np.full(len(times), -1)
    for a, b, _, k in spans:
        out[(times >= a) & (times <= b)] = k
    if through_play and spans:
        # Each formation owns the point through the beginning of the next formation.
        # A further complete setup during a contact-free interval can serve a new point.
        starts = np.array([s[0] for s in spans]) - cfg.rally.min_dead_s / 2
        owner = np.searchsorted(starts, times, side="right") - 1
        new_setup = np.r_[False, np.diff(times) >= cfg.rally.min_dead_s] & (out >= 0)
        out = np.where(owner >= 0, owner + np.cumsum(new_setup), -1)
    return out


def relaxed(times: np.ndarray, players: pd.DataFrame, cfg: Config) -> np.ndarray:
    """Check whether the players spread apart or leave the court in the half-period following each contact."""
    out, ordered = np.zeros(len(times), dtype=bool), players.sort_values("t", kind="stable")
    clock, line = ordered.t.to_numpy(float), cfg.rally.serve_line_m
    for i, t in enumerate(times if cfg.rally.points else []):
        w = ordered.iloc[np.searchsorted(clock, t, side="right") : np.searchsorted(clock, t + cfg.rally.min_dead_s / 2)]
        last = w.groupby("player_id").tail(1)
        off = ((last.x < -line) | (last.x > COURT_WIDTH_M + line)).any()
        pairs = [g[["x", "y"]].to_numpy(float) for _, g in last.groupby("team") if len(g) == 2]
        out[i] = bool(off) or max((np.hypot(*(a - b)) for a, b in pairs), default=0.0) >= COURT_WIDTH_M - 2 * line
    return out
