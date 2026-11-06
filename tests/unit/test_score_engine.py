"""Unit tests for the pure ScoreEngine (SPEC 5.7, RULES_DIGEST §4)."""

from __future__ import annotations

import pytest

from pickleball_analysis.events.score import ScoreEngine, other_team, parity_side


def seq(eng: ScoreEngine, winners: str) -> dict:
    s = eng.state()
    for w in winners:
        s = eng.rally(w)
    return s


# ---- construction / validation ---------------------------------------------------------------
@pytest.mark.parametrize(
    "kw",
    [
        {"mode": "triples"},
        {"scoring": "golden"},
        {"game_to": 0},
        {"win_by": 0},
        {"first_server_team": "C"},
    ],
)
def test_invalid_arguments_raise(kw):
    with pytest.raises(ValueError):
        ScoreEngine(**kw)


def test_invalid_team_and_role_raise():
    e = ScoreEngine()
    with pytest.raises(ValueError):
        e.rally("C")
    with pytest.raises(ValueError):
        e.expected_side("A", "server")
    with pytest.raises(ValueError):
        ScoreEngine(mode="singles").expected_side("A", "partner")


def test_helpers():
    assert other_team("A") == "B" and other_team("B") == "A"
    assert parity_side(0) == "right" and parity_side(3) == "left"
    assert parity_side(0, "partner") == "left" and parity_side(3, "partner") == "right"


# ---- side-out doubles ------------------------------------------------------------------------
def test_full_service_cycle_sideout_doubles():
    e = ScoreEngine()
    assert e.state()["call"] == "0-0-2"
    s = seq(e, "AA")  # A scores twice with its only server
    assert s["call"] == "2-0-2" and s["server_side"] == "right"
    s = e.rally("B")  # side out -> B server 1 (right court, B even)
    assert (s["serving_team"], s["server_number"], s["call"], s["server_side"]) == ("B", 1, "0-2-1", "right")
    assert s["server_role"] == "starting"
    s = e.rally("B")  # B 1, server 1 now left
    assert s["call"] == "1-2-1" and s["server_side"] == "left"
    s = e.rally("A")  # server 2 = partner, who is in the right court at odd score
    assert s["call"] == "1-2-2" and s["server_side"] == "right" and s["server_role"] == "partner"
    s = e.rally("A")  # side out to A at 2 (even): starting server in right court
    assert s["call"] == "2-1-1" and s["server_side"] == "right" and s["serving_team"] == "A"


def test_side_out_at_odd_score_server1_is_partner_in_right_court():
    e = ScoreEngine()
    seq(e, "A")  # A 1
    s = e.rally("B")  # side out to B
    s = seq(e, "AA")  # B server 2 then side out to A with A = 1 (odd)
    assert s["serving_team"] == "A" and s["server_number"] == 1
    assert s["server_side"] == "right" and s["server_role"] == "partner"
    assert e.expected_side("A", "starting") == "left"


def test_receiving_team_cannot_score_sideout():
    e = ScoreEngine()
    for w in "BABABA":
        e.rally(w)
    assert sum(e.state()["score"].values()) <= 3


def test_server_number_only_two_values():
    e = ScoreEngine()
    for w in "ABBAABABBBAAAB" * 3:
        assert e.rally(w)["server_number"] in (1, 2)


# ---- parity ----------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "score,side,ok", [(0, "right", True), (0, "left", False), (5, "left", True), (4, "left", False)]
)
def test_parity_check(score, side, ok):
    assert ScoreEngine.parity_check(score, side) is ok


def test_parity_ok_uses_team_score():
    e = ScoreEngine()
    seq(e, "A")
    assert e.parity_ok("A", "left") and e.parity_ok("B", "right")
    assert not e.parity_ok("A", "right")


def test_server_side_consistent_with_parity_for_doubles():
    e = ScoreEngine()
    for w in "AABABBBAABBABAAABBAB":
        s = e.rally(w)
        t = s["serving_team"]
        assert s["server_side"] == e.expected_side(t, s["server_role"])


# ---- game end --------------------------------------------------------------------------------
def test_rallies_after_game_over_are_ignored():
    e = ScoreEngine(scoring="rally")
    s = seq(e, "A" * 11)
    assert s["game_over"] and s["winner"] == "A"
    assert e.rally("B") == s and e.n_rallies == 11


def test_win_by_one():
    e = ScoreEngine(scoring="rally", win_by=1)
    seq(e, "A" * 10 + "B" * 10)
    s = e.rally("B")
    assert s["game_over"] and s["winner"] == "B" and s["score"] == {"A": 10, "B": 11}


def test_rally_scoring_receiving_team_winning_point_ends_game():
    e = ScoreEngine(scoring="rally")
    seq(e, "B" * 10)  # B serving at 10-0
    seq(e, "A")  # A wins: point + serve
    s = seq(e, "B")  # receiving team B wins game point
    assert s["game_over"] and s["winner"] == "B" and s["score"] == {"A": 1, "B": 11}


def test_replay_counts_but_changes_no_state():
    e = ScoreEngine()
    s0 = seq(e, "AB")
    assert e.replay() == s0 and e.n_replays == 1 and e.n_rallies == 2


# ---- singles / rally -------------------------------------------------------------------------
def test_singles_rally_scoring():
    e = ScoreEngine(mode="singles", scoring="rally")
    s = e.rally("B")
    assert s["call"] == "1-0" and s["serving_team"] == "B" and s["server_side"] == "left"
    assert s["server_number"] == 1 and s["server_role"] is None


def test_rally_scoring_doubles_one_server():
    e = ScoreEngine(scoring="rally")
    for w in "ABBAAB":
        assert e.rally(w)["server_number"] == 1


# ---- end change [21.B] -----------------------------------------------------------------------
@pytest.mark.parametrize("game_to,at", [(11, 6), (15, 8), (21, 11)])
def test_end_change_trigger(game_to, at):
    e = ScoreEngine(scoring="rally", game_to=game_to)
    assert e.end_change_at == at
    s = seq(e, "A" * (at - 1) + "B" * (at - 1))
    assert not s["ends_switched"]
    s = e.rally("B")
    assert s["ends_switched"] and s["score"]["B"] == at
    s = seq(e, "AAB")
    assert s["ends_switched"]  # stays switched, triggers once


def test_end_change_sideout_waits_for_score_not_rallies():
    e = ScoreEngine()
    s = seq(e, "AAAAA" + "B" * 5)  # A 5, rest are lost rallies / side outs
    assert not s["ends_switched"]
    s = seq(e, "AA")
    assert s["ends_switched"] == (max(s["score"].values()) >= 6)


def test_no_end_change_when_disabled():
    e = ScoreEngine(scoring="rally", end_change=False)
    assert e.end_change_at is None
    assert not seq(e, "A" * 11)["ends_switched"]
