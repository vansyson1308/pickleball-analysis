"""The rest of the MVP eight per player (SPEC v2.13 §7, M5 round 2 B): the cases QC's hand-built match does not reach."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from pickleball_analysis.config import load_config
from pickleball_analysis.geometry import COURT_LENGTH_M, NET_Y_M
from pickleball_analysis.metrics import kpis as K
from pickleball_analysis.metrics import shot_kpis as P
from pickleball_analysis.metrics.layout import empty_metrics

CFG = load_config()
TEAMS = {"A": ["A1", "A2"], "B": ["B1", "B2"]}
LINE = CFG.zones.nvz_depth_m + CFG.kitchen.at_line_max_m  # the line zone's far edge, from the net


class Match:
    def __init__(self, players, shots, rallies):
        self.players, self.shots, self.rallies = players, shots, rallies


def players(y_of, n=61):
    t = np.arange(n) / 10.0
    rows = [pd.DataFrame(dict(frame=np.arange(n), t=t, player_id=p, team=p[0], x=1.0 + i, y=y_of(p, t), speed=0.0))
            for i, p in enumerate(["A1", "A2", "B1", "B2"])]  # fmt: skip
    return pd.concat(rows, ignore_index=True)


def shot(rally, idx, pid, frame, kind="drive", outcome="in_play", land=(np.nan, np.nan), cy=np.nan, **extra):
    return dict(dict(rally_id=rally, idx=idx, player_id=pid, team=pid[0], frame=frame, t=frame / 10.0, shot_type=kind,
                     outcome=outcome, landing_x=land[0], landing_y=land[1], contact_y=cy, attack_height=None,
                     popup=None, popup_converted=None), **extra)  # fmt: skip


def rallies(*rows):
    return pd.DataFrame([dict(rally_id=r, t_start=a, t_end=b, winner_team=w, review_flags=json.dumps(f))
                         for r, a, b, w, f in rows])  # fmt: skip


def metrics(match):
    out = empty_metrics({}, TEAMS)
    P.player_kpis(match, TEAMS, CFG, out)
    return out["players"]


def back(pid, t):
    return np.where(pid[0] == "A", -0.5, COURT_LENGTH_M + 0.5)


def test_zones_of_the_kpis_are_line_transition_and_baseline_from_the_net():
    zones = P.zone([NET_Y_M - 0.5, NET_Y_M - LINE, NET_Y_M + LINE + 0.01, NET_Y_M - 5.0, NET_Y_M + 5.01, np.nan], CFG)
    assert zones == ["line", "line", "transition", "transition", "baseline", None]


def test_k6_reads_transition_only_beyond_its_margin_from_both_edges_on_either_side():
    """SPEC v2.21 (Answer 77): 3.23-4.50 m from the net with the 0.5 m margin; K11's zones (`zone`) unchanged."""
    m, far = CFG.metrics.transition_margin_m, CFG.zones.transition_max_m
    near = [LINE + m + 0.01, far - m - 0.01, LINE + m - 0.01, far - m + 0.01, LINE + 0.1, np.nan]
    ys = [NET_Y_M - d for d in near] + [NET_Y_M + d for d in near]
    assert P.in_transition(ys, CFG).tolist() == [True, True, False, False, False, False] * 2
    assert P.zone([NET_Y_M - LINE - 0.1], CFG) == ["transition"]  # inside the margin: still K11's transition


def test_serve_in_rate_counts_known_outcomes_and_the_return_depth_only_returns_in_play_with_a_landing():
    s = pd.DataFrame([
        shot(1, 1, "A1", 1, "serve"), shot(1, 2, "B1", 10, "return", land=(2.0, 3.0)),
        shot(2, 1, "A1", 20, "serve", "error_net"),
        shot(3, 1, "A1", 30, "serve", "unknown"), shot(3, 2, "B1", 40, "return", "error_out", land=(2.0, -1.0)),
        shot(4, 1, "A1", 45, "serve"), shot(4, 2, "B1", 50, "return", "winner", land=(2.0, 0.5)),
    ])  # fmt: skip
    r = rallies((1, 0.0, 1.5, "B", []), (2, 2.0, 2.5, "B", []), (3, 3.0, 4.2, "A", []), (4, 4.5, 5.5, "B", []))
    out = metrics(Match(players(back), s, r))
    # SPEC v2.14 (Answer 50): over the serves with a known outcome; the unknown one is counted apart
    assert out["A1"]["K1_serve_in_rate"] == {"value": 2 / 3, "num": 2, "den": 3, "n_unknown": 1}
    assert out["A1"]["rally_ids"]["K1_serve_in_rate"] == [1, 2, 4]
    k2 = out["B1"]["K2_return_depth_m"]  # far returner: the near baseline (y 0) is the target
    assert k2["n"] == 2 and k2["mean"] == 1.75 and k2["pct_within_1_5m"] == 0.5
    assert out["B1"]["rally_ids"]["K2_return_depth_m"] == [1, 4]
    back_rate = out["A1"]["K1_server_back_at_return_rate"]  # A1 at y -0.5 at each return: behind his baseline
    assert back_rate == {"value": 1.0, "num": 3, "den": 3} and out["A1"]["rally_ids"][
        "K1_server_back_at_return_rate"
    ] == [1, 3, 4]


def test_the_server_inside_his_baseline_or_unseen_at_the_return_is_counted_so_or_not_at_all():
    p = players(lambda pid, t: np.where(pid == "A1", 0.6, 12.0))  # 0.6 m inside: past the 0.5 m margin
    p = p[~((p.player_id == "A1") & (p.frame == 40))]  # not seen at the second return
    s = pd.DataFrame([shot(1, 1, "A1", 1, "serve"), shot(1, 2, "B1", 10, "return"), shot(2, 1, "A1", 30, "serve"),
                      shot(2, 2, "B1", 40, "return")])  # fmt: skip
    out = metrics(Match(p, s, rallies((1, 0.0, 1.5, "A", []), (2, 2.9, 4.5, "A", []))))
    assert out["A1"]["K1_server_back_at_return_rate"] == {"value": 0.0, "num": 0, "den": 1}
    assert out["A1"]["evidence"]["K1_server_back_at_return_rate"] == [{"rally_id": 1, "t": 1.0}]  # at the return


def test_the_server_within_the_margin_of_his_baseline_is_back_on_either_half():
    """SPEC v2.20 (Answer 70): back unless more than `metrics.server_back_margin_m` (0.5 m) inside his baseline."""
    m = CFG.metrics.server_back_margin_m
    assert P.back_at(-0.2, m) and P.back_at(0.0, m) and P.back_at(0.5, m) and not P.back_at(0.51, m)
    far = COURT_LENGTH_M
    assert P.back_at(far + 0.2, m) and P.back_at(far - 0.5, m) and not P.back_at(far - 0.51, m)
    p = players(lambda pid, t: np.where(pid == "A1", 0.4, 12.0))  # on his baseline, read 0.4 m inside
    s = pd.DataFrame([shot(1, 1, "A1", 1, "serve"), shot(1, 2, "B1", 10, "return")])
    out = metrics(Match(p, s, rallies((1, 0.0, 1.5, "A", []))))
    assert out["A1"]["K1_server_back_at_return_rate"] == {"value": 1.0, "num": 1, "den": 1}
    assert out["A1"]["evidence"]["K1_server_back_at_return_rate"] == []


def test_transition_dwell_is_per_rally_seen_zeros_included_and_at_contact_reads_the_feet():
    def y_of(pid, t):
        return np.where(
            pid == "A1", np.where(t < 2.0, NET_Y_M - 4.0, NET_Y_M - 1.0), np.where(pid[0] == "A", -0.5, 12.0)
        )

    s = pd.DataFrame([shot(1, 2, "B1", 5), shot(1, 4, "B1", 25), shot(2, 2, "B1", 45)])
    r = rallies((1, 0.0, 3.0, "B", []), (2, 4.0, 5.0, "B", []), (3, 5.5, 5.5, "B", ["inferred"]))
    out = metrics(Match(players(y_of), s, r))
    k6 = out["A1"]["K6_transition_dwell_s"]  # 2.0 s in transition (20 frames at 0.1 s) in rally 1, 0 in rally 2
    assert k6["n"] == 2 and abs(k6["mean"] - 1.0) < 1e-9 and abs(k6["pct_at_opp_contact"] - 1 / 3) < 1e-9
    assert out["A1"]["rally_ids"]["K6_transition_dwell_s"] == [1, 2]
    assert out["A2"]["K6_transition_dwell_s"]["pct_at_opp_contact"] == 0.0


def test_speedups_popups_and_unforced_errors_read_the_shot_columns():
    s = pd.DataFrame([
        shot(1, 2, "B1", 5, "return"), shot(1, 3, "A1", 10, "dink", popup=True, popup_converted=True),
        shot(1, 4, "B1", 15, "speedup", attack_height="above"), shot(1, 5, "A1", 20, "drive", "error_out", cy=4.5),
        shot(2, 2, "B1", 30, "return"), shot(2, 3, "A1", 35, "dink", "error_net", cy=NET_Y_M - 3.0, popup=False),
        shot(3, 3, "B1", 50, "speedup", attack_height=None), shot(3, 4, "A1", 55, "lob", "error_out", cy=0.5),
    ])  # fmt: skip
    r = rallies((1, 0.0, 2.5, "B", []), (2, 2.8, 4.0, "B", []), (3, 4.5, 6.0, None, []))
    out = metrics(Match(players(back), s, r))
    b1, a1 = out["B1"], out["A1"]
    assert b1["K8_speedup_count"] == {"count": 2} and b1["K8_speedup_win_rate"] == {"value": 1.0, "num": 1, "den": 1}
    assert b1["K8_speedup_by_height"] == {"counts": {"above": 1, "below": 0}}  # an unknown height is not counted
    assert a1["K10_popup_rate"] == {"value": 0.5, "num": 1, "den": 2}
    assert a1["K10_popup_converted_rate"] == {"value": 1.0, "num": 1, "den": 1}
    assert a1["K11_error_by_zone"]["counts"] == {"line": 1, "transition": 1, "baseline": 1}
    assert a1["K11_error_by_shot_type"]["counts"]["dink"] == 1 and a1["K11_error_by_shot_type"]["counts"]["lob"] == 1
    # unforced: the net error after B1's return; the outs after a speedup (rallies 1 and 3) are forced
    assert a1["K12_unforced_error_rate"] == {"value": 1 / 4, "num": 1, "den": 4}
    assert a1["rally_ids"]["K12_unforced_error_rate"] == [1, 2, 3]


def test_without_rallies_or_shots_every_new_kpi_has_zero_denominators():
    out = metrics(Match(players(back), pd.DataFrame([shot(1, 1, "A1", 1)]).iloc[0:0], rallies((1, 0.0, 1.0, "A", []))))
    a1 = out["A1"]
    assert a1["K1_serve_in_rate"] == {"value": None, "num": 0, "den": 0, "n_unknown": 0}
    assert a1["K6_transition_dwell_s"]["n"] == 1 and a1["K6_transition_dwell_s"]["pct_at_opp_contact"] is None
    assert a1["K12_unforced_error_rate"]["den"] == 0 and sum(a1["K11_error_by_zone"]["counts"].values()) == 0


def test_k1_reads_the_rules_call_not_the_landing_geometry():
    s = pd.DataFrame([shot(1, 1, "A1", 1, "serve", land=(5.5, COURT_LENGTH_M + 0.03)),  # called in by the rules
                      shot(2, 1, "A1", 20, "serve", "error_out", land=(2.0, 12.0))])  # fmt: skip
    [(rally, t, depth)] = K.serve_depth(s, K.Positions(players(back)))
    assert (rally, t) == (1, 0.1) and abs(depth - 0.03) < 1e-9


def test_rates_evidence_lists_the_failing_measurements_in_time_order():
    """SPEC v2.20: the serves not in, the speedups that lost, the pop-ups and the unforced errors, each at its shot."""
    s = pd.DataFrame([
        shot(1, 1, "A1", 1, "serve", "error_net"), shot(2, 1, "A1", 20, "serve"),
        shot(2, 2, "B1", 25, "return"), shot(2, 3, "A1", 30, "dink", "error_net", popup=False),
        shot(3, 3, "A1", 45, "speedup", popup=True), shot(3, 4, "B1", 50, "dink", popup=None),
        shot(4, 3, "A1", 55, "speedup"),
    ])  # fmt: skip
    r = rallies((1, 0.0, 1.0, "B", []), (2, 1.5, 3.2, "B", []), (3, 4.0, 5.2, "B", []), (4, 5.3, 6.0, "A", []))
    a1 = metrics(Match(players(back), s, r))["A1"]
    assert a1["evidence"]["K1_serve_in_rate"] == [{"rally_id": 1, "t": 0.1}]
    assert a1["evidence"]["K12_unforced_error_rate"] == [{"rally_id": 2, "t": 3.0}]  # after B1's return
    assert a1["evidence"]["K10_popup_rate"] == [{"rally_id": 3, "t": 4.5}] and a1["K10_popup_rate"]["den"] == 2
    assert a1["evidence"]["K8_speedup_win_rate"] == [{"rally_id": 3, "t": 4.5}]  # rally 4's was won
    assert a1["K8_speedup_win_rate"] == {"value": 0.5, "num": 1, "den": 2}


def test_k6_of_a_track_with_one_frame_is_zero_not_a_gap_in_its_evidence():
    """A track whose rows share one frame has no frame period: its dwell is 0 s, counted (n = evidence's length)."""
    one = players(lambda pid, t: np.full(len(t), NET_Y_M - 4.0), n=1)
    one = pd.concat([one, one], ignore_index=True)  # two rows of frame 0
    a1 = metrics(Match(one, pd.DataFrame([shot(1, 2, "B1", 0)]), rallies((1, 0.0, 1.0, "B", []))))["A1"]
    assert a1["K6_transition_dwell_s"]["n"] == 1 and a1["evidence"]["K6_transition_dwell_s"][0]["value"] == 0.0


def test_k6_evidence_is_every_rally_worst_first_at_the_start_of_the_longest_stretch():
    def y_of(pid, t):  # A1 in transition 0.2-0.4 s and 0.6-1.1 s of rally 1 (the second the longer), never in rally 2
        inside = ((t >= 0.2) & (t < 0.4)) | ((t >= 0.6) & (t < 1.1))
        return np.where(
            pid == "A1", np.where(inside, NET_Y_M - 4.0, NET_Y_M - 1.0), np.where(pid[0] == "A", -0.5, 12.0)
        )

    r = rallies((1, 0.0, 2.0, "B", []), (2, 3.0, 4.0, "B", []))
    a1 = metrics(Match(players(y_of), pd.DataFrame([shot(1, 2, "B1", 5)]), r))["A1"]
    ev = [(e["rally_id"], round(e["t"], 6), round(e["value"], 6)) for e in a1["evidence"]["K6_transition_dwell_s"]]
    assert ev == [(1, 0.6, 0.7), (2, 3.0, 0.0)]  # 7 frames at 0.1 s; rally 2: zero, at its start
