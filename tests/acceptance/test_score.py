"""AC-4.1 — ScoreEngine rule cases (RULES_DIGEST §4; API per docs/API_CONTRACT.md).

Literal readings chosen where the API contract is ambiguous (QC decisions):
- `state()["call"]` is "S-R-n" (serving team score first) for side-out doubles; "S-R" for singles and rally scoring.
- `server_side` is the court the CURRENT server serves from. Side-out doubles: after a side out the
  right-court player is server 1 [5.B.2] (serves from the right); the server switches sides after each
  point; server 2 serves from wherever the partner stands under the parity rule.
- `expected_side(team, "starting")`: RIGHT when that team's score is even, LEFT when odd [5.B.3];
  "partner" is always the opposite court. Holds for serving and receiving team alike.
- Singles: server serves from the right when the server's own score is even, else left.
- Rally scoring: only score/serving team/call/game-over are asserted (server court after a side out is
  not specified by RULES_DIGEST, so it is not tested). The game-winning point scored by the receiving
  team is not tested either.
- `server_number` is only asserted for side-out doubles.
"""

from __future__ import annotations

import numpy as np
import pytest

from qc.acc import require
from qc.sim.score_ref import RefScore


def E(**kw):
    mod = require("pickleball_analysis.events.score", "ScoreEngine")
    base = dict(mode="doubles", scoring="sideout", game_to=11, win_by=2, first_server_team="A")
    base.update(kw)
    return mod.ScoreEngine(**base)


def other(t):
    return "B" if t == "A" else "A"


def point(eng, team):
    """Give `team` one point (side-out: hand the serve over first if needed)."""
    for _ in range(4):
        s = eng.state()
        if s["serving_team"] == team:
            return eng.rally(team)
        eng.rally(team)  # receiving team wins the rally -> server change / side out
    raise AssertionError("could not give a point")


def drive(eng, seq):
    for t in seq:
        point(eng, t)
    return eng.state()


# ---------------- side-out doubles: start & server rotation ----------------------------------
def test_initial_state_0_0_2():
    s = E().state()
    assert s["serving_team"] == "A" and s["server_number"] == 2
    assert s["score"] == {"A": 0, "B": 0} and s["call"] == "0-0-2"
    assert s["server_side"] == "right" and s["game_over"] is False and s["winner"] is None


def test_initial_state_first_server_B():
    s = E(first_server_team="B").state()
    assert s["serving_team"] == "B" and s["call"] == "0-0-2" and s["server_side"] == "right"


def test_first_point_switches_server_side():
    s = E().rally("A")
    assert s["call"] == "1-0-2" and s["server_side"] == "left" and s["server_number"] == 2


def test_two_points_back_to_right():
    e = E()
    e.rally("A")
    s = e.rally("A")
    assert s["call"] == "2-0-2" and s["server_side"] == "right"


def test_first_fault_at_0_0_2_is_side_out():
    s = E().rally("B")
    assert s["serving_team"] == "B" and s["server_number"] == 1 and s["call"] == "0-0-1"
    assert s["score"] == {"A": 0, "B": 0}


def test_side_out_server1_serves_from_right():
    s = E().rally("B")
    assert s["server_side"] == "right"


def test_server1_loses_goes_to_server2_from_left_at_even():
    e = E()
    e.rally("B")  # side out -> B 0-0-1, server 1 in right court
    s = e.rally("A")
    assert s["serving_team"] == "B" and s["server_number"] == 2 and s["call"] == "0-0-2"
    assert s["server_side"] == "left"  # partner of the right-court player


def test_server1_scores_then_loses_server2_from_right():
    e = E()
    e.rally("B")
    e.rally("B")  # B 1-0-1, server 1 now left
    s = e.rally("A")
    assert s["call"] == "1-0-2" and s["server_number"] == 2 and s["server_side"] == "right"


def test_server2_loses_side_out():
    e = E()
    e.rally("B")
    e.rally("A")  # B server 2
    s = e.rally("A")
    assert s["serving_team"] == "A" and s["server_number"] == 1 and s["call"] == "0-0-1"


def test_call_serving_score_first():
    e = E()
    drive(e, ["A", "A", "A", "B"])  # A 3, B 1, B serving after the side out
    s = e.state()
    assert s["serving_team"] == "B" and s["call"].startswith("1-3-")


def test_side_out_odd_score_server1_from_right():
    e = E()
    drive(e, ["A", "A", "A"])  # A 3 serving
    e.rally("B")  # A server 2? (0-0-2 start: A has only one server) -> side out to B
    s = e.state()
    assert s["serving_team"] == "B" and s["server_number"] == 1 and s["server_side"] == "right"
    e.rally("A")  # B server 2
    e.rally("A")  # side out to A with A score 3 (odd)
    s = e.state()
    assert s["serving_team"] == "A" and s["server_number"] == 1 and s["server_side"] == "right"
    assert s["call"] == "3-0-1"


@pytest.mark.parametrize("n", [1, 2, 3, 4, 5])
def test_server_alternates_sides_on_points(n):
    e = E()
    sides = [e.state()["server_side"]]
    for _ in range(n):
        sides.append(e.rally("A")["server_side"])
    assert all(a != b for a, b in zip(sides, sides[1:], strict=False))


def test_receiving_team_never_scores_in_sideout():
    e = E()
    drive(e, ["A", "A"])  # A 2-0 serving, server 2 of the 0-0-2 turn
    s = e.rally("B")  # receiving team wins: no point, side out
    assert s["score"] == {"A": 2, "B": 0} and s["serving_team"] == "B"
    s = e.rally("A")  # receiving team (A) wins: no point, B server 2
    assert s["score"] == {"A": 2, "B": 0} and s["server_number"] == 2
    e2 = E()
    s = e2.rally("B")
    assert s["score"] == {"A": 0, "B": 0}


def test_replay_changes_nothing():
    e = E()
    drive(e, ["A", "B", "B"])
    before = e.state()
    after = e.replay()
    assert after == before and e.state() == before


def test_replay_at_start_keeps_0_0_2():
    e = E()
    e.replay()
    assert e.state()["call"] == "0-0-2"


# ---------------- parity ---------------------------------------------------------------------
@pytest.mark.parametrize("seq", [[], ["A"], ["A", "A"], ["B"], ["B", "B", "B"], ["A", "B", "A", "B", "B"]])
def test_expected_side_parity(seq):
    e = E()
    s = drive(e, seq)
    for t in ("A", "B"):
        exp = "right" if s["score"][t] % 2 == 0 else "left"
        assert e.expected_side(t, "starting") == exp
        assert e.expected_side(t, "partner") == ("left" if exp == "right" else "right")


def test_side_out_does_not_change_expected_sides():
    e = E()
    drive(e, ["A"])
    a, b = e.expected_side("A", "starting"), e.expected_side("B", "starting")
    e.rally("B")  # side out (A had one server)
    assert e.expected_side("A", "starting") == a and e.expected_side("B", "starting") == b


def test_point_flips_only_serving_team_sides():
    e = E()
    b0 = e.expected_side("B", "starting")
    a0 = e.expected_side("A", "starting")
    e.rally("A")
    assert e.expected_side("A", "starting") != a0 and e.expected_side("B", "starting") == b0


# ---------------- game end ---------------------------------------------------------------------
def test_game_to_11():
    e = E()
    s = drive(e, ["A"] * 10)
    assert not s["game_over"]
    s = point(e, "A")
    assert s["game_over"] and s["winner"] == "A" and s["score"] == {"A": 11, "B": 0}


def test_11_9_wins():
    s = drive(E(), ["A"] * 9 + ["B"] * 9 + ["A", "A"])
    assert s["game_over"] and s["winner"] == "A" and s["score"] == {"A": 11, "B": 9}


def test_win_by_two_at_10_10():
    e = E()
    s = drive(e, ["A"] * 10 + ["B"] * 10)
    assert s["score"] == {"A": 10, "B": 10} and not s["game_over"]
    s = point(e, "A")
    assert s["score"]["A"] == 11 and not s["game_over"]
    s = point(e, "A")
    assert s["game_over"] and s["winner"] == "A" and s["score"] == {"A": 12, "B": 10}


def test_extended_deuce_b_wins():
    e = E()
    drive(e, ["A"] * 10 + ["B"] * 10 + ["A", "B", "A", "B"])  # 12-12
    s = e.state()
    assert s["score"] == {"A": 12, "B": 12} and not s["game_over"]
    s = drive(e, ["B", "B"])
    assert s["game_over"] and s["winner"] == "B" and s["score"] == {"A": 12, "B": 14}


def test_winner_none_until_over():
    e = E()
    for t in ["A"] * 5 + ["B"] * 3:
        s = point(e, t)
        assert s["winner"] is None and s["game_over"] is False


@pytest.mark.parametrize("game_to", [15, 21])
def test_game_to_15_and_21(game_to):
    e = E(game_to=game_to)
    s = drive(e, ["A"] * (game_to - 1))
    assert not s["game_over"]
    if game_to > 11:
        assert s["score"]["A"] >= 11  # no hidden cap at 11
    s = point(e, "A")
    assert s["game_over"] and s["winner"] == "A"


def test_game_to_15_deuce():
    e = E(game_to=15)
    s = drive(e, ["A"] * 14 + ["B"] * 14 + ["A"])
    assert not s["game_over"]
    s = point(e, "A")
    assert s["game_over"] and s["score"] == {"A": 16, "B": 14}


# ---------------- rally scoring --------------------------------------------------------------
def R(**kw):
    return E(scoring="rally", **kw)


def test_rally_initial_call_two_numbers():
    s = R().state()
    assert s["call"] == "0-0" and s["serving_team"] == "A" and s["server_side"] == "right"


def test_rally_serving_team_wins_scores():
    s = R().rally("A")
    assert s["score"] == {"A": 1, "B": 0} and s["serving_team"] == "A" and s["call"] == "1-0"


def test_rally_receiving_team_wins_point_and_serve():
    s = R().rally("B")
    assert s["score"] == {"A": 0, "B": 1} and s["serving_team"] == "B" and s["call"] == "1-0"


def test_rally_one_server_per_side_out():
    e = R()
    e.rally("B")  # B serves
    s = e.rally("A")  # A wins -> point + serve back immediately (no second server)
    assert s["serving_team"] == "A" and s["score"] == {"A": 1, "B": 1}


def test_rally_game_to_21_win_by_2():
    e = R(game_to=21)
    for _ in range(20):
        e.rally("A")
    s = e.state()
    assert s["score"]["A"] == 20 and not s["game_over"]
    s = e.rally("A")
    assert s["game_over"] and s["winner"] == "A"


def test_rally_deuce_serving_team_closes():
    e = R(game_to=11)
    for t in ["A"] * 10 + ["B"] * 10:
        e.rally(t)
    s = e.state()
    assert s["score"] == {"A": 10, "B": 10} and s["serving_team"] == "B" and not s["game_over"]
    s = e.rally("B")
    assert s["score"]["B"] == 11 and not s["game_over"]
    s = e.rally("B")
    assert s["game_over"] and s["winner"] == "B"


# ---------------- singles --------------------------------------------------------------------
def Sg(**kw):
    return E(mode="singles", **kw)


def test_singles_initial():
    s = Sg().state()
    assert s["call"] == "0-0" and s["server_side"] == "right" and s["serving_team"] == "A"


def test_singles_point_switches_side():
    s = Sg().rally("A")
    assert s["call"] == "1-0" and s["server_side"] == "left"


def test_singles_loss_is_side_out():
    s = Sg().rally("B")
    assert s["serving_team"] == "B" and s["call"] == "0-0" and s["server_side"] == "right"


def test_singles_server_side_by_own_score():
    e = Sg()
    e.rally("A")  # A 1
    e.rally("B")  # side out, B 0 -> right
    assert e.state()["server_side"] == "right"
    e.rally("B")  # B 1 -> left
    assert e.state()["server_side"] == "left"
    e.rally("A")  # side out to A with A = 1 (odd) -> left
    s = e.state()
    assert s["serving_team"] == "A" and s["server_side"] == "left" and s["call"] == "1-1"


def test_singles_game_over():
    e = Sg()
    for _ in range(11):
        s = e.rally("A")
    assert s["game_over"] and s["winner"] == "A" and s["call"].startswith("11-0")


# ---------------- randomized cross-check against the QC reference engine ----------------------
@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize("mode,scoring", [("doubles", "sideout"), ("singles", "sideout"), ("doubles", "rally")])
def test_matches_reference_engine(seed, mode, scoring):
    rng = np.random.default_rng(seed)
    first = "A" if seed % 2 == 0 else "B"
    eng = E(mode=mode, scoring=scoring, first_server_team=first)
    ref = RefScore(
        mode=mode,
        scoring=scoring,
        first_server_team=first,
        players={"A": ["A1", "A2"], "B": ["B1", "B2"]} if mode == "doubles" else {"A": ["A1"], "B": ["B1"]},
    )
    for _ in range(400):
        if ref.game_over:
            break
        w = "A" if rng.random() < 0.5 else "B"
        if rng.random() < 0.05:
            s = eng.replay()
            r = ref.replay()
        else:
            s = eng.rally(w)
            r = ref.rally(w)
        assert s["score"] == r["score"] and s["serving_team"] == r["serving_team"]
        assert s["call"] == r["call"] and s["game_over"] == r["game_over"] and s["winner"] == r["winner"]
        if scoring == "sideout":
            assert s["server_side"] == r["server_side"]
            if mode == "doubles":
                assert s["server_number"] == r["server_number"]
                for t in ("A", "B"):
                    assert eng.expected_side(t, "starting") == ref.expected_side(t, "starting")
    assert ref.game_over
