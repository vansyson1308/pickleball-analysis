"""The last non-technique KPIs of SPEC §7 (ACCEPTANCE M5 round 3 B, QC's fixtures): K7 dinks per rally (match and team),
K9 reset success, K13 winners, K14 net clearance, K21 centre recovery (v2: the pair midpoint) and K24 serve and return.

Rallies are the decoded ones (`kpis.observed`); every KPI lists its denominator's rallies in its block's `rally_ids`.
- K7: a rally's dinks (shot type), its mean over the rallies; a team's, over the same rallies.
- K9: of a player's resets, those after which the rally goes on for two more shots or more (the opponent did not win on
  the next shot).
- K13: a player's shots whose outcome is `winner`.
- K14: net clearance of a player's soft shots (speed_out < `shots.popup_max_speed_mps`) and drives (`drive`, `speedup`),
  from the third shot on (the serve and the return are neither) with a clearance (a fitted flight); net errors included.
- K21: at each opponents' contact (the serve included) where both partners are seen, the distance of the pair's midpoint
  from the centre of the half they stand in, the same for both partners; `spacing_mean` = the partners' mean distance
  there.
- K24: decoded rallies won while serving / while receiving (the server's team, where the serve's player is known;
  rallies with a winner; the score's inferred points are not among them, so the counts need not reconcile with the
  progression), and side-outs: a receiving team's win that takes the serve (rally scoring and singles: every one;
  side-out doubles: on the second server, the call's third number 2; none without a call).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..config import Config
from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M
from .kpis import Positions, observed
from .layout import dist, rate
from .shot_kpis import put

DRIVES = ("drive", "speedup")  # K14's drives


def dinks(match, teams: dict[str, list[str]], out: dict[str, Any]) -> None:
    """K7 for the match and each team."""
    rallies, shots = observed(match.rallies), match.shots
    ids = [int(r) for r in rallies.rally_id]
    dinked = shots[(shots.shot_type == "dink") & shots.rally_id.isin(ids)] if len(shots) else shots
    per = dinked.groupby("rally_id").size()
    put(out["match"], "K7_dinks_per_rally", dist([int(per.get(r, 0)) for r in ids]), ids)
    for team, block in out["teams"].items():
        mine = dinked[dinked.team == team].groupby("rally_id").size()
        put(block, "K7_dinks_per_rally", dist([int(mine.get(r, 0)) for r in ids]), ids)


def serve_and_return(match, teams: dict[str, list[str]], out: dict[str, Any]) -> None:
    """K24 per team."""
    rallies = observed(match.rallies)
    team_of = {p: t for t, members in teams.items() for p in members}
    serving = rallies.server_id.map(lambda p: team_of.get(p) if isinstance(p, str) else None)
    decided = rallies[serving.notna() & rallies.winner_team.map(lambda w: isinstance(w, str))]
    by = serving[decided.index]
    for team, block in out["teams"].items():
        mine, theirs = decided[by == team], decided[(by != team) & by.isin(list(teams))]
        put(block, "K24_points_won_on_serve", rate(int((mine.winner_team == team).sum()), len(mine)), mine.rally_id)
        put(block, "K24_points_won_on_return", rate(int((theirs.winner_team == team).sum()), len(theirs)),
            theirs.rally_id)  # fmt: skip
        won = theirs[theirs.winner_team == team]
        second = won.score_before.map(lambda c: isinstance(c, str) and (c.count("-") < 2 or c.endswith("-2")))
        took = won[second.astype(bool)]
        put(block, "K24_side_outs", {"count": len(took)}, took.rally_id)


def centre(y: float) -> tuple[float, float]:
    """The centre of the half a court y lies in."""
    return COURT_WIDTH_M / 2, COURT_LENGTH_M / 4 if y < NET_Y_M else 3 * COURT_LENGTH_M / 4


def player_more(match, teams: dict[str, list[str]], cfg: Config, out: dict[str, Any]) -> None:
    """K9, K13, K14 and K21 per player."""
    rallies, shots = observed(match.rallies), match.shots
    shots = shots[shots.rally_id.isin(rallies.rally_id)] if len(shots) else shots
    pos, team_of = Positions(match.players), {p: t for t, members in teams.items() for p in members}
    last = shots.groupby("rally_id").idx.max().to_dict() if len(shots) else {}
    recovery = {}
    for team, members in teams.items():
        rows = []
        for s in shots[shots.team.notna() & (shots.team != team)].itertuples():
            seen = [row for p in members if (row := pos.at(p, int(s.frame))) is not None]  # the pair on court
            if len(seen) == 2 and all(np.isfinite([r.x for r in seen] + [r.y for r in seen])):
                mx, my = np.mean([r.x for r in seen]), np.mean([r.y for r in seen])
                cx, cy = centre(my)
                gap = np.hypot(seen[0].x - seen[1].x, seen[0].y - seen[1].y)
                rows.append((int(s.rally_id), float(np.hypot(mx - cx, my - cy)), float(gap)))
        recovery[team] = rows
    for pid, block in out["players"].items():
        own = shots[shots.player_id == pid]
        resets = own[own.shot_type == "reset"]
        kept = resets[[last.get(r, 0) >= i + 2 for r, i in zip(resets.rally_id, resets.idx, strict=True)]]
        put(block, "K9_reset_success_rate", rate(len(kept), len(resets)), resets.rally_id)
        winners = own[own.outcome == "winner"]
        block["K13_winners"] = {"count": len(winners)}
        block["rally_ids"]["K13_winners"] = sorted({int(r) for r in winners.rally_id})
        later = own[(own.idx >= 3) & np.isfinite(own.net_clearance.astype(float))]  # its denominator's shots
        soft = later[later.speed_out < cfg.shots.popup_max_speed_mps]
        drive = later[later.shot_type.isin(DRIVES)]
        block["K14_net_clearance_m"] = {"soft": dist(soft.net_clearance), "drive": dist(drive.net_clearance)}
        block["rally_ids"]["K14_net_clearance_m"] = sorted({int(r) for r in pd.concat([soft, drive]).rally_id})
        rows = recovery.get(team_of.get(pid), [])
        spacing = float(np.mean([g for _, _, g in rows])) if rows else None
        put(
            block, "K21_center_recovery_m", dist([d for _, d, _ in rows], spacing_mean=spacing), [r for r, _, _ in rows]
        )


def fill(match, teams: dict[str, list[str]], cfg: Config, out: dict[str, Any]) -> None:
    """Fill K7, K9, K13, K14, K21 and K24 into `out` (metrics layout)."""
    dinks(match, teams, out)
    serve_and_return(match, teams, out)
    player_more(match, teams, cfg, out)
