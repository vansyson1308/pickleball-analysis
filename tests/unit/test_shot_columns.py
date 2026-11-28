"""SPEC v2.13 §4.2 shot columns (M5 round 2 B): attack_height, popup, popup_converted, receivers_at_line."""

from __future__ import annotations

import numpy as np
import pandas as pd

from pickleball_analysis.config import load_config
from pickleball_analysis.events import shot_types as T
from pickleball_analysis.geometry import NET_Y_M, NVZ_DEPTH_M, net_height_at

CFG = load_config()
FAR_LINE = NET_Y_M + NVZ_DEPTH_M  # the far NVZ line


def shot(idx, pid, frame, kind="dink", speed=5.0, outcome="in_play", cz=0.5, rally=1):
    return dict(rally_id=rally, idx=idx, player_id=pid, team=pid[0], frame=frame, t=frame / 30.0, shot_type=kind,
                speed_out=speed, outcome=outcome, contact_x=3.0, contact_z=cz)  # fmt: skip


def players(frame=90, ys=(FAR_LINE + 0.3, FAR_LINE + 0.5)):
    return pd.DataFrame(dict(frame=[frame] * 4, player_id=["A1", "A2", "B1", "B2"], team=list("AABB"),
                             y=[1.0, 1.5, *ys]))  # fmt: skip


def columns(shots, flown=None, seen=None):
    return T.shot_columns(pd.DataFrame(shots), players() if seen is None else seen, flown or {}, CFG)


def test_carried_reads_the_flight_over_the_opponents_side():
    class Fit:  # a straight lob from the near half: up over the net, highest beyond it
        def at(self, times):
            tau = np.asarray(times) - 10.0
            return np.column_stack([np.full_like(tau, 3.0), 5.0 + 4.0 * tau, 1.0 + 6.0 * tau - 4.9 * tau**2,
                                    np.zeros_like(tau), np.full_like(tau, 4.0), 6.0 - 9.8 * tau])  # fmt: skip

    out = T.carried(Fit(), 10.0)
    assert abs(out["apex"] - (1.0 + 36 / 19.6)) < 0.02 and abs(out["opp"] - out["apex"]) < 0.02
    assert (
        T.carried(Fit(), 10.0 + 2.0)["opp"] is None
    )  # from beyond the net down to the floor: never over the other side


def test_the_serve_and_the_return_are_never_popups():
    # SPEC v2.14 §7 (Answer 50): the two-bounce rule makes neither attackable in the air
    flown = {30: dict(apex=1.6, opp=1.4), 60: dict(apex=1.6, opp=1.4), 75: dict(apex=1.6, opp=1.4)}
    out = columns([shot(1, "A1", 30, kind="serve"), shot(2, "B1", 60, kind="return"), shot(3, "A2", 75)], flown)
    assert out.popup.tolist() == [None, None, True]


def test_a_soft_shot_high_over_the_opponents_side_is_a_popup_wherever_it_lands():
    rows = [shot(4, "A1", 30), shot(5, "B1", 60, kind="drive", speed=15.0), shot(6, "A2", 75, speed=4.0),
            shot(7, "B2", 80, speed=12.0)]  # fmt: skip
    flown = {30: dict(apex=1.6, opp=1.4), 75: dict(apex=1.6, opp=None), 80: dict(apex=2.0, opp=2.0)}
    out = columns(rows, flown)
    assert out.popup.tolist() == [True, None, False, None]  # not soft (15, 12 m/s): null; a fit never over: no pop-up
    assert out.popup_converted.tolist()[0] is False  # the drive answered it but neither won nor drew an error
    assert columns(rows[:1] + [shot(5, "B1", 60, kind="drive", speed=15.0, outcome="winner")], flown).popup_converted[0]
    lost = rows[:2] + [shot(6, "A2", 75, outcome="error_net")]
    assert columns(lost, flown).popup_converted[0] is True  # the pop-up's team answered the attack into the net
    assert columns([shot(4, "A1", 30)], {30: dict(apex=None)}).popup[0] is None  # no fitted flight: cannot tell


def test_a_height_within_the_margin_of_the_line_is_not_decided():
    """SPEC v2.20 (Answer 70): True at or over popup_height_m + popup_margin_m, False under popup_height_m - margin or
    never over his side, null between; the bounds are 1.3 m and 0.9 m as written, not their binary sums."""
    heights = [1.3, 1.29, 1.1, 0.9, 0.89, None]
    rows = [shot(3 + i, "A1" if i % 2 == 0 else "B1", 30 * (i + 1)) for i in range(len(heights))]
    flown = {30 * (i + 1): dict(apex=2.0, opp=o) for i, o in enumerate(heights)}
    out = columns(rows, flown)
    assert out.popup.tolist() == [True, None, None, None, False, False]
    assert out.popup_converted.tolist()[1:4] == [None, None, None]  # null with an undecided pop-up
    sharp = load_config(None, {"shots": {"popup_margin_m": 0.0}})  # no margin: round 2's line
    assert T.shot_columns(pd.DataFrame(rows), players(), flown, sharp).popup.tolist() == [True] * 3 + [False] * 3


def test_a_popup_answered_by_a_dink_or_by_its_own_team_is_not_converted():
    flown = {30: dict(apex=1.6, opp=1.4)}
    assert columns([shot(4, "A1", 30), shot(5, "B1", 60, kind="dink"), shot(6, "A2", 75, outcome="error_out")],
                   flown).popup_converted[0] is False  # fmt: skip
    assert (
        columns([shot(4, "A1", 30), shot(5, "A2", 60, kind="drive", outcome="winner")], flown).popup_converted[0]
        is False
    )


def test_a_speedups_attack_height_is_its_contact_against_the_net_there():
    net = net_height_at(3.0)
    out = columns([shot(4, "A1", 30, kind="speedup", speed=12.0, cz=net + 0.1),
                   shot(5, "B1", 60, kind="speedup", speed=12.0, cz=net - 0.1), shot(6, "A2", 75, cz=1.5)])  # fmt: skip
    assert out.attack_height.tolist() == ["above", "below", None]


def test_receivers_at_line_on_the_third_shot_only_and_only_when_both_are_seen():
    third = [shot(3, "A1", 90, kind="drop", speed=9.0)]
    assert columns(third).receivers_at_line[0] is True
    assert columns(third, seen=players(ys=(FAR_LINE + 0.3, FAR_LINE + 1.0))).receivers_at_line[0] is False
    inside = players(ys=(FAR_LINE - 0.3, FAR_LINE + 0.2))  # within at_line_max_m of the line, either side of it
    assert columns(third, seen=inside).receivers_at_line[0] is True
    deep = players(ys=(NET_Y_M + 1.0, FAR_LINE + 0.5))  # §3's line zone: the NVZ included (Answer 50)
    assert columns(third, seen=deep).receivers_at_line[0] is True
    assert columns(third, seen=players(ys=(NET_Y_M + 1.0, FAR_LINE + 0.7))).receivers_at_line[0] is False
    assert columns(third, seen=players().iloc[:3]).receivers_at_line[0] is None  # one receiver not seen
    assert columns([shot(4, "A1", 90)]).receivers_at_line[0] is None


def test_shots_outside_a_rally_or_without_a_team_get_null_columns():
    flown = {30: dict(apex=1.6, opp=1.4), 90: dict(apex=1.6, opp=1.4)}
    out = columns([shot(3, "A1", 30, rally=0), dict(shot(3, "A1", 90), team=None)], flown)
    assert out.popup.tolist()[0] is None and out.receivers_at_line.tolist() == [None, None]
    for none in (None, np.nan):  # F-v2-64: pandas 3 stores a missing team as NaN
        lone = columns([shot(4, "A1", 30), dict(shot(5, "B1", 60, kind="drive", outcome="winner"), team=none)], flown)
        assert lone.popup_converted[0] is False  # an answer of no known team converts nothing
