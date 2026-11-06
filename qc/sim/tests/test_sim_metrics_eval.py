"""QC matching helpers and the reference score engine."""

import numpy as np
import pandas as pd
import pytest

from qc.sim import metrics_eval as me
from qc.sim.score_ref import RefScore


def test_event_f1_tolerance():
    r = me.match_events([10, 20, 30, 40], [11, 23, 34, 100], tol=3)
    assert r["tp"] == 2 and r["fp"] == 2 and r["fn"] == 2
    assert r["f1"] == pytest.approx(0.5)
    r = me.match_events([10, 11], [10], tol=3)
    assert r["tp"] == 1 and r["fn"] == 1
    assert me.match_events([], [], 3)["f1"] == 0.0 or me.match_events([], [], 3)["recall"] == 1.0


def _traj(ids, n=100):
    rows = []
    for f in range(n):
        for k, i in enumerate(ids):
            rows.append({"frame": f, "player_id": i, "x": float(k * 3), "y": 0.01 * f})
    return pd.DataFrame(rows)


def test_idf1_perfect_and_renamed():
    gt = _traj(["A1", "A2"])
    pred = _traj(["p7", "p9"])
    r = me.idf1(gt, pred)
    assert r["idf1"] == pytest.approx(1.0)
    assert r["mapping"] == {"p7": "A1", "p9": "A2"}
    assert me.id_switches(gt, pred) == 0


def test_idf1_half_swap():
    gt = _traj(["A1", "A2"], 100)
    pred = gt.copy()
    m = pred["frame"] >= 50
    pred.loc[m, "player_id"] = pred.loc[m, "player_id"].map({"A1": "A2", "A2": "A1"})
    r = me.idf1(gt, pred)
    assert r["idf1"] == pytest.approx(0.5)
    assert me.id_switches(gt, pred) == 2


def test_idf1_distance_threshold():
    gt = _traj(["A1"], 10)
    pred = gt.copy()
    pred["x"] += 0.6
    assert me.idf1(gt, pred, thr=0.5)["idf1"] == 0.0
    assert me.idf1(gt, pred, thr=0.7)["idf1"] == 1.0


def test_ref_score_basic_sequence():
    e = RefScore()
    assert e.call() == "0-0-2" and e.server == "A1" and e.server_side == "right"
    e.rally("A")
    assert e.call() == "1-0-2" and e.server_side == "left"
    e.rally("B")
    assert e.call() == "0-1-1" and e.serving_team == "B" and e.server == "B1" and e.server_side == "right"
    e.rally("A")
    assert e.call() == "0-1-2" and e.server == "B2" and e.server_side == "left"
    e.rally("B")
    assert e.call() == "1-1-2" and e.server_side == "right"


def test_ref_score_parity_invariant_random():
    rng = np.random.default_rng(0)
    for _ in range(50):
        e = RefScore()
        while not e.game_over:
            for t in ("A", "B"):
                rp = e.right_player(t)
                assert (rp == e.starting[t]) == (e.score[t] % 2 == 0)
            # server stands in the court named by server_side
            assert e.side_of_player(e.serving_team, e.server) == e.server_side
            e.rally("A" if rng.random() < 0.5 else "B")
        a, b = e.score["A"], e.score["B"]
        assert max(a, b) >= 11 and abs(a - b) >= 2 and e.winner == ("A" if a > b else "B")
