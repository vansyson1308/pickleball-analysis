"""The last non-technique KPIs (SPEC §7, M5 round 3 B): the cases QC's hand-built match does not reach."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from pickleball_analysis.config import load_config
from pickleball_analysis.metrics import last_kpis as L
from pickleball_analysis.metrics.layout import empty_metrics

CFG = load_config()


class Match:
    def __init__(self, players, shots, rallies):
        self.players, self.shots, self.rallies = players, shots, rallies


def players(where, n=61):
    """Every frame (10 fps) each player at where[player] = (x, y)."""
    t = np.arange(n) / 10.0
    return pd.concat([pd.DataFrame(dict(frame=np.arange(n), t=t, player_id=p, team=p[0], x=x, y=y, speed=0.0))
                      for p, (x, y) in where.items()], ignore_index=True)  # fmt: skip


def shot(rally, idx, pid, frame, kind="drive", outcome="in_play", speed=12.0, clearance=0.3):
    return dict(rally_id=rally, idx=idx, player_id=pid, team=pid[0], frame=frame, t=frame / 10.0, shot_type=kind,
                outcome=outcome, speed_out=speed, net_clearance=clearance)  # fmt: skip


def rallies(*rows):
    names = ["rally_id", "t_start", "t_end", "server_id", "winner_team", "score_before", "review_flags"]
    return pd.DataFrame([dict(zip(names, (*r, json.dumps(f)), strict=True)) for *r, f in rows])


HOME = {"A1": (4.5, 1.0), "A2": (1.5, 1.0), "B1": (1.5, 12.0), "B2": (4.5, 12.0)}


def run(match, teams=None):
    teams = teams or {"A": ["A1", "A2"], "B": ["B1", "B2"]}
    out = empty_metrics({}, teams)
    L.fill(match, teams, CFG, out)
    return out


def test_side_outs_on_the_second_server_or_in_rally_scoring_and_points_won_on_serve_and_return():
    r = rallies((1, 0.0, 1.0, "A1", "B", "0-0-2", []), (2, 1.5, 2.5, "B1", "B", "0-0-1", []),
                (3, 3.0, 4.0, "B2", "A", "1-0-2", []), (4, 4.5, 5.0, None, "A", "0-1-1", []),
                (5, 5.5, 6.0, "A1", "A", None, ["inferred"]))  # fmt: skip
    s = pd.DataFrame([shot(1, 1, "A1", 1)])
    out = run(Match(players(HOME), s, r))["teams"]
    assert out["B"]["K24_side_outs"]["count"] == 1  # rally 1: A's second server (0-0-2) loses the serve
    assert out["A"]["K24_side_outs"]["count"] == 1  # rally 3: B's second server; rally 4's server is unknown
    assert out["A"]["K24_points_won_on_serve"] == {"value": 0.0, "num": 0, "den": 1}  # the inferred row is not read
    assert out["B"]["K24_points_won_on_serve"] == {"value": 0.5, "num": 1, "den": 2}
    assert out["A"]["K24_points_won_on_return"] == {"value": 0.5, "num": 1, "den": 2}
    assert out["A"]["rally_ids"]["K24_side_outs"] == [3]
    rally_scoring = rallies((1, 0.0, 1.0, "A1", "B", "3-4", []), (2, 1.5, 2.5, "B1", "B", "5-3", []))
    out = run(Match(players(HOME), s, rally_scoring))["teams"]
    assert out["B"]["K24_side_outs"]["count"] == 1  # without a server number every receiving win takes the serve


def test_center_recovery_reads_the_pair_on_court_and_resets_need_two_more_shots():
    where = HOME | {"A3": (3.0, 3.0)}  # a substitute: three of A's ids, two of them seen at each contact
    seen = players(where)
    seen = seen[~((seen.player_id == "A3") & (seen.frame < 30)) & ~((seen.player_id == "A2") & (seen.frame >= 30))]
    s = pd.DataFrame([shot(1, 1, "B1", 10), shot(1, 2, "A1", 15), shot(1, 3, "B2", 20, "reset", speed=5.0),
                      shot(1, 4, "A1", 25), shot(1, 5, "B1", 40, "reset", speed=5.0), shot(1, 6, "A3", 45, "dink",
                      "winner", speed=4.0, clearance=0.1)])  # fmt: skip
    r = rallies((1, 0.0, 5.0, "B1", "A", "0-0-1", []))
    out = run(Match(seen, s, r), {"A": ["A1", "A2", "A3"], "B": ["B1", "B2"]})
    k21 = out["players"]["A1"]["K21_center_recovery_m"]
    # B's contacts at frames 10, 20 (A1 + A2: midpoint (3, 1)) and 40 (A1 + A3: midpoint (3.75, 2))
    near = np.hypot(3.0 - 3.048, 1.0 - 3.3528)
    assert k21["n"] == 3 and abs(k21["mean"] - (2 * near + np.hypot(3.75 - 3.048, 2.0 - 3.3528)) / 3) < 1e-9
    assert abs(k21["spacing_mean"] - (2 * 3.0 + np.hypot(1.5, 2.0)) / 3) < 1e-9
    assert out["players"]["B2"]["K9_reset_success_rate"] == {"value": 1.0, "num": 1, "den": 1}  # shots 4, 5 follow
    assert out["players"]["B1"]["K9_reset_success_rate"] == {"value": 0.0, "num": 0, "den": 1}  # one shot follows
    assert out["players"]["A3"]["K13_winners"] == {"count": 1}
    assert out["players"]["A3"]["K14_net_clearance_m"]["soft"]["mean"] == 0.1
    assert out["players"]["A1"]["K14_net_clearance_m"]["drive"]["n"] == 1  # the return (shot 2) is neither
    assert out["match"]["K7_dinks_per_rally"] == {"mean": 1.0, "median": 1.0, "n": 1}
    assert out["teams"]["B"]["K7_dinks_per_rally"]["mean"] == 0.0


def test_no_side_out_without_a_call_and_k14_lists_only_rallies_with_a_clearance():
    r = rallies((1, 0.0, 1.0, "A1", "B", None, []), (2, 1.5, 2.5, "A1", "B", "0-0-2", []))
    s = pd.DataFrame([shot(1, 3, "A2", 5, "drive"), shot(2, 3, "A2", 20, "drive", clearance=np.nan)])
    out = run(Match(players(HOME), s, r))
    assert out["teams"]["B"]["K24_side_outs"] == {"count": 1}  # rally 1 has no call: not one
    k14 = out["players"]["A2"]["K14_net_clearance_m"]["drive"]
    assert k14["n"] == 1 and out["players"]["A2"]["rally_ids"]["K14_net_clearance_m"] == [1]
