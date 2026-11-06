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


def _close_pass(n=60, swap_at=None):
    """Two players cross paths 1 cm apart at frame n//2. Pred ids are correct (optionally exchanged from
    ``swap_at`` on). At the crossing frame pred noise makes the CROSSED assignment cheaper than the
    correct one, which a from-scratch per-frame Hungarian would count as two switches."""
    rows_g, rows_p = [], []
    mid = n // 2
    for f in range(n):
        s = f / (n - 1)
        g = {"A1": (3.0 * s, 1.0), "A2": (3.0 * (1 - s), 1.01)}
        if f == mid:
            g = {"A1": (1.5, 1.00), "A2": (1.5, 1.01)}
            p = {"A1": (1.5, 1.012), "A2": (1.5, 0.998)}
        else:
            p = dict(g)
        for i in ("A1", "A2"):
            rows_g.append({"frame": f, "player_id": i, "x": g[i][0], "y": g[i][1]})
            pi = i if swap_at is None or f < swap_at else {"A1": "A2", "A2": "A1"}[i]
            rows_p.append({"frame": f, "player_id": pi, "x": p[i][0], "y": p[i][1]})
    return pd.DataFrame(rows_g), pd.DataFrame(rows_p)


def test_id_switches_no_phantom_when_players_touch():
    gt, pred = _close_pass()
    assert me.id_switches(gt, pred) == 0


def test_id_switches_real_swap_at_crossing_is_counted():
    gt, pred = _close_pass(swap_at=31)  # ids exchanged right after they meet, then they separate
    assert me.id_switches(gt, pred) == 2
