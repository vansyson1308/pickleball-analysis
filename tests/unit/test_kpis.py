"""Rally and team KPIs (SPEC §7, M5 round 1 B): the cases QC's hand-built match does not reach."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from pickleball_analysis.config import load_config
from pickleball_analysis.metrics import kpis as K
from pickleball_analysis.metrics.layout import empty_metrics

CFG = load_config()
TEAMS = {"A": ["A1", "A2"], "B": ["B1", "B2"]}


class Match:
    def __init__(self, players, shots, rallies):
        self.players, self.shots, self.rallies = players, shots, rallies


def players(y_of, n=31, speed=0.0):
    t = np.arange(n) / 10.0
    rows = [
        pd.DataFrame(dict(frame=np.arange(n), t=t, player_id=p, team=p[0], x=1.0 + i, y=y_of(p, t), speed=speed))
        for i, p in enumerate(["A1", "A2", "B1", "B2"])
    ]
    return pd.concat(rows, ignore_index=True)


def shot(rally, idx, pid, frame, kind="drive", outcome="in_play"):
    return dict(rally_id=rally, idx=idx, player_id=pid, team=pid[0], frame=frame, t=frame / 10.0, shot_type=kind,
                outcome=outcome, landing_x=np.nan, landing_y=np.nan)  # fmt: skip


def rallies(*rows):
    return pd.DataFrame(
        [dict(rally_id=r, t_start=a, t_end=b, winner_team=w, review_flags=json.dumps(f)) for r, a, b, w, f in rows]
    )


def metrics(match):
    out = empty_metrics({}, TEAMS)
    K.rally_kpis(match, TEAMS, CFG, out)
    K.team_kpis(match, TEAMS, CFG, out)
    return out


def test_at_the_line_is_the_band_behind_the_nvz_line_on_either_side():
    nvz, band = CFG.zones.nvz_depth_m, CFG.kitchen.at_line_max_m
    near, far = K.NET_Y_M - nvz, K.NET_Y_M + nvz
    assert K.at_line([near - 0.01, near - band + 0.01, far + 0.3], CFG).all()
    assert not K.at_line([near + 0.01, near - band - 0.01, far - 0.1, 0.0], CFG).any()


def test_inferred_rallies_have_no_frames_of_their_own_and_are_left_out():
    p = players(lambda pid, t: np.where(pid[0] == "A", 1.0, 12.0))
    s = pd.DataFrame([shot(1, 1, "A1", 2), shot(1, 2, "B1", 10), shot(1, 3, "A2", 20, "unknown")])
    r = rallies((1, 0.0, 3.0, "A", []), (2, 2.9, 2.9, "B", ["inferred"]))
    out = metrics(Match(p, s, r))
    assert out["teams"]["A"]["K4_line_first_rate"] == {"value": 0.0, "num": 0, "den": 1}  # nobody reaches the line
    assert out["teams"]["A"]["rally_ids"]["K4_line_first_rate"] == [1]
    k3 = out["players"]["B1"]["K3_kitchen_arrival_s"]  # the returner never reaches the line: NaN, not counted
    assert (
        k3["n"] == 0 and k3["n_never"] == 1 and out["players"]["B1"]["rally_ids"]["K3_kitchen_arrival_s_never"] == [1]
    )
    # SPEC v2.21 (Answer 76): K3's evidence and rallies are its arrivals; the never-arrived moment is its own list,
    # valued by the seconds left in the rally after the contact K3 times from (3.0 - 1.0)
    assert out["players"]["B1"]["evidence"]["K3_kitchen_arrival_s"] == []
    assert out["players"]["B1"]["rally_ids"]["K3_kitchen_arrival_s"] == []
    assert out["players"]["B1"]["evidence"]["K3_kitchen_arrival_s_never"] == [{"rally_id": 1, "t": 1.0, "value": 2.0}]


def test_k3_evidence_lists_the_slowest_arrival_first_the_never_arrived_apart_and_k1_the_shortest_serve_first():
    def y_of(pid, t):  # B1 (the returner) at the line 0.7 s after rally 1's return, 0.4 s after rally 2's, never in 3
        line = ((t >= 1.2) & (t < 1.4)) | ((t >= 2.0) & (t < 2.4))
        return np.where(pid == "B1", np.where(line, 9.0, 12.0), np.where(pid[0] == "A", 1.0, 12.0))

    s = pd.DataFrame([shot(1, 2, "B1", 5), shot(2, 2, "B1", 16), shot(3, 2, "B1", 26)])
    s = pd.concat([s, pd.DataFrame([dict(shot(r, 1, "A1", f, "serve"), landing_x=2.0, landing_y=y)
                                    for r, f, y in ((1, 1, 12.0), (2, 15, 9.0), (3, 25, 13.0))])])  # fmt: skip
    r = rallies((1, 0.0, 1.4, "A", []), (2, 1.5, 2.4, "A", []), (3, 2.5, 3.0, "A", []))
    out = metrics(Match(players(y_of), s, r))
    b1 = out["players"]["B1"]
    ev = b1["evidence"]["K3_kitchen_arrival_s"]
    assert [(e["rally_id"], round(e["value"], 6)) for e in ev] == [(1, 0.7), (2, 0.4)]  # the slowest first
    assert b1["rally_ids"]["K3_kitchen_arrival_s"] == [1, 2] and b1["rally_ids"]["K3_kitchen_arrival_s_never"] == [3]
    never = b1["evidence"]["K3_kitchen_arrival_s_never"]  # SPEC v2.21: t the return, value the 0.4 s left after it
    assert [(e["rally_id"], e["t"], round(e["value"], 6)) for e in never] == [(3, 2.6, 0.4)]
    depths = [(e["rally_id"], round(e["value"], 6)) for e in out["players"]["A1"]["evidence"]["K1_serve_depth_m"]]
    assert depths == [(2, round(K.COURT_LENGTH_M - 9.0, 6)), (1, round(K.COURT_LENGTH_M - 12.0, 6)),
                      (3, round(K.COURT_LENGTH_M - 13.0, 6))]  # fmt: skip  # larger (shorter) first


def test_an_unknown_third_shot_is_counted_but_not_in_the_mix():
    p = players(lambda pid, t: np.where(pid[0] == "A", 1.0, 12.0))
    s = pd.DataFrame([shot(1, 3, "A1", 5, "unknown"), shot(2, 3, "A2", 15, "drop"), shot(3, 3, "A1", 25, "dink")])
    r = rallies((1, 0.0, 1.0, "A", []), (2, 1.0, 2.0, "B", []), (3, 2.0, 3.0, "A", []))
    mix = metrics(Match(p, s, r))["teams"]["A"]["K5_third_shot_mix"]
    assert mix["counts"] == {"drop": 1, "drive": 0, "lob": 0, "other": 1, "unknown": 1}
    assert mix["pct"]["drop"] == 0.5 and mix["pct"]["other"] == 0.5
    assert mix["win_rate"]["drop"] == {"value": 0.0, "num": 0, "den": 1}
    assert mix["win_rate"]["other"] == {"value": 1.0, "num": 1, "den": 1}


def test_opponent_contacts_without_both_partners_are_not_counted():
    p = players(lambda pid, t: np.where(pid == "A1", 1.0, np.where(pid == "A2", 4.0, 12.0)), speed=0.2)
    p = p[~((p.player_id == "A2") & (p.frame >= 15))]  # A2 lost for the second contact
    s = pd.DataFrame([shot(1, 1, "B1", 5), shot(1, 2, "B2", 20)])
    out = metrics(Match(p, s, rallies((1, 0.0, 3.0, "B", []))))
    assert out["teams"]["A"]["K19_split_rate"] == {"value": 1.0, "num": 1, "den": 1}  # |dY| 3.0 m > 2.5 m
    assert out["players"]["A2"]["K20_set_at_contact_rate"] == {"value": 1.0, "num": 1, "den": 1, "n_track": 1}
    assert out["players"]["A1"]["K20_set_at_contact_rate"]["den"] == 2


def test_a_player_never_tracked_leaves_his_kpis_empty():
    p = players(lambda pid, t: np.where(pid[0] == "A", 1.0, 12.0))
    p = p[p.player_id != "A2"]  # A2 never seen (a drill, a lost track)
    s = pd.DataFrame([shot(1, 1, "B1", 5), shot(1, 2, "A1", 15), shot(1, 3, "B2", 25)])
    out = metrics(Match(p, s, rallies((1, 0.0, 3.0, "B", []))))
    assert out["players"]["A2"]["K20_set_at_contact_rate"]["den"] == 0
    assert out["teams"]["A"]["K19_split_rate"]["den"] == 0 and out["teams"]["A"]["K4_line_first_rate"]["den"] == 0


def test_serve_depth_is_to_the_receivers_baseline_and_errors_by_type():
    p = players(lambda pid, t: np.where(pid[0] == "A", -0.3, 13.9))  # B serves from the far end
    s = pd.DataFrame([
        dict(shot(1, 1, "B1", 5), landing_x=2.0, landing_y=1.0),  # lands 1.0 m from A's baseline
        dict(shot(2, 1, "B1", 15), landing_x=2.0, landing_y=12.0),  # on his own half: not in
        dict(shot(3, 1, "B1", 25, outcome="error_out"), landing_x=2.0, landing_y=2.0),  # a fault: not counted
        shot(1, 2, "A1", 8, outcome="fault_two_bounce"), shot(2, 2, "A2", 18, outcome="fault_nvz"),
    ])  # fmt: skip
    r = rallies((1, 0.0, 1.0, "B", []), (2, 1.0, 2.0, "B", []), (3, 2.0, 3.0, "A", []))
    out = metrics(Match(p, s, r))
    k1 = out["players"]["B1"]["K1_serve_depth_m"]
    assert k1["n"] == 1 and k1["mean"] == 1.0 and k1["pct_within_1_5m"] == 1.0
    assert out["players"]["B1"]["rally_ids"]["K1_serve_depth_m"] == [1]
    assert out["players"]["A1"]["K11_error_counts"]["counts"]["two_bounce"] == 1
    assert out["players"]["A2"]["K11_error_counts"]["counts"]["nvz"] == 1


def test_arrival_roles_follow_the_serving_team_and_the_layout_keeps_every_key():
    p = players(lambda pid, t: np.where(pid[0] == "A", 1.0, 12.0))  # nobody reaches the line
    s = pd.DataFrame([shot(1, 1, "A1", 2), shot(1, 2, "A2", 10), shot(1, 3, "B1", 20)])  # shot 2 by the server's team
    r = rallies((1, 0.0, 3.0, "A", [])).assign(server_id="A1")
    out = metrics(Match(p, s, r))
    assert out["players"]["A2"]["K3_kitchen_arrival_s"]["n_never"] == 0  # no return by the receiving team
    assert out["players"]["B1"]["K3_kitchen_arrival_s"]["n_never"] == 0  # no third shot by the serving team
    s = pd.DataFrame([shot(1, 1, "A1", 2), shot(1, 2, "B2", 10), shot(1, 3, "A2", 20)])
    out = metrics(Match(p, s, r))
    assert out["players"]["B2"]["K3_kitchen_arrival_s"]["n_never"] == 1
    assert out["players"]["A1"]["rally_ids"]["K3_kitchen_arrival_s_never"] == [1]

    def keys(d, path=""):
        return {path + "/" + k for k in d} | {
            x for k, v in d.items() if isinstance(v, dict) for x in keys(v, path + "/" + k)
        }

    empty = empty_metrics({}, TEAMS)
    assert keys(empty) == keys(out)


def test_third_shots_are_the_serving_teams_and_a_rally_without_a_winner_is_not_a_loss():
    p = players(lambda pid, t: np.where(pid[0] == "A", 1.0, 12.0), n=91)
    s = pd.DataFrame([shot(1, 1, "A1", 2), shot(1, 2, "B1", 10), shot(1, 3, "A2", 20, "drop"),
                      shot(2, 1, "A1", 32), shot(2, 2, "B1", 40), shot(2, 3, "A2", 50, "drop"),
                      shot(3, 1, "A1", 62), shot(3, 2, "A2", 70), shot(3, 3, "B2", 80, "drop")])  # fmt: skip
    r = rallies((1, 0.0, 3.0, "A", []), (2, 3.0, 6.0, None, []), (3, 6.0, 9.0, "A", [])).assign(server_id="A1")
    players_lost = p[~((p.player_id == "B1") & (p.t > 0.5))]  # the returner is not tracked when he returns
    out = metrics(Match(players_lost, s, r))
    assert out["teams"]["A"]["K5_third_shot_mix"]["win_rate"]["drop"] == {"value": 1.0, "num": 1, "den": 1}
    assert out["teams"]["B"]["K5_third_shot_mix"]["counts"]["drop"] == 0  # rally 3's shot 3 is the receivers'
    assert out["players"]["B1"]["K3_kitchen_arrival_s"]["n_never"] == 0  # untracked: not "never at the line"


def test_third_shots_split_by_receivers_at_line_and_an_unknown_split_is_in_neither():
    p = players(lambda pid, t: np.where(pid[0] == "A", 1.0, 12.0))
    s = pd.DataFrame([dict(shot(1, 3, "A1", 5, "drop"), receivers_at_line=True),
                      dict(shot(2, 3, "A2", 15, "drive"), receivers_at_line=False),
                      dict(shot(3, 3, "A1", 25, "lob"), receivers_at_line=None)])  # fmt: skip
    r = rallies((1, 0.0, 1.0, "A", []), (2, 1.0, 2.0, "B", []), (3, 2.0, 3.0, "A", []))
    by = metrics(Match(p, s, r))["teams"]["A"]["K5_third_shot_mix"]["by_receivers_at_line"]
    assert by["true"]["counts"]["drop"] == 1 and sum(by["true"]["counts"].values()) == 1
    assert by["false"]["counts"]["drive"] == 1 and sum(by["false"]["counts"].values()) == 1
    assert by["true"]["pct"]["drop"] == 1.0 and by["false"]["pct"]["lob"] == 0.0


def test_k20_reads_the_set_checks_foot_speed_the_tracker_only_without_a_row():
    p = players(lambda pid, t: np.where(pid[0] == "A", 1.0, 12.0), speed=0.2)  # the tracker: everyone still
    s = pd.DataFrame([dict(shot(1, 1, "B1", 5), shot_id=1), dict(shot(1, 2, "B2", 15), shot_id=2),
                      dict(shot(1, 3, "B1", 25), shot_id=3)])  # fmt: skip
    match = Match(p, s, rallies((1, 0.0, 3.0, "B", [])))
    match.technique = pd.DataFrame(dict(shot_id=[1, 2], player_id=["A1", "A1"], check=["set_at_opponent_contact"] * 2,
                                        value=[2.0, np.nan]))  # fmt: skip  # SPEC v2.16: the measured foot first
    out = metrics(match)
    # SPEC v2.20 (Answer 73): shot 2's row has no value, so the contact is unseen; shot 3 has no row: the tracker's
    assert out["players"]["A1"]["K20_set_at_contact_rate"] == {"value": 0.5, "num": 1, "den": 2, "n_track": 1}
    assert out["players"]["A1"]["evidence"]["K20_set_at_contact_rate"] == [{"rally_id": 1, "t": 0.5}]  # moving at 1
    assert out["players"]["A2"]["K20_set_at_contact_rate"] == {"value": 1.0, "num": 3, "den": 3, "n_track": 3}
    assert out["players"]["A2"]["evidence"]["K20_set_at_contact_rate"] == []


def test_k20_leaves_a_contact_whose_set_row_no_body_runs_unseen():
    p = players(lambda pid, t: np.where(pid[0] == "A", 1.0, 12.0), speed=0.2)
    s = pd.DataFrame([dict(shot(1, 1, "B1", 5), shot_id=1)])
    match = Match(p, s, rallies((1, 0.0, 3.0, "B", [])))
    match.technique = pd.DataFrame(dict(shot_id=[1], player_id=["A1"], check=["set_at_opponent_contact"], value=[9.5]))
    k = metrics(match)["players"]["A1"]["K20_set_at_contact_rate"]  # above `qc.max_player_speed_mps`: a glitch
    assert k == {"value": None, "num": 0, "den": 0, "n_track": 0}  # not re-read from the tracker (SPEC v2.20)
