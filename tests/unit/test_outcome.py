"""The point's outcome and the score after the decoder (SPEC 5.7, ACCEPTANCE M4 round 1 B): shot index, volley and
faults from the events and the court, the winner reconciled with the next serve, the score and parity."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from pickleball_analysis import load_config
from pickleball_analysis.events import outcome as O
from pickleball_analysis.io.tables import conform
from pickleball_analysis.types import MatchMeta

FPS = 30.0
# A1 near right (x > centre), A2 near left, B1 far right (x < centre as B faces the net), B2 far left
HOME = {"A1": (4.5, 1.0), "A2": (1.5, 1.0), "B1": (1.5, 12.4), "B2": (4.5, 12.4)}


def _players(t_end: float, moves=None) -> pd.DataFrame:
    """Every frame; `moves` = {player: [(from t, x, y), ...]} overrides the home court."""
    rows = []
    for f in range(int(t_end * FPS) + 1):
        t = f / FPS
        for p, (x, y) in HOME.items():
            for t0, x1, y1 in (moves or {}).get(p, []):
                if t >= t0:
                    x, y = x1, y1
            rows.append(dict(frame=f, t=t, player_id=p, team=p[0], x=x, y=y, speed=0.0))
    return pd.DataFrame(rows)


def _state(player: str, shot: int) -> int:
    side = int(HOME[player][1] > 6.7056)
    return 1 + 3 * side + min(shot, 3) - 1


def _events(seq) -> pd.DataFrame:
    """seq: (t, "hit", player, shot) or (t, "bounce", (x, y))."""
    rows = []
    for t, kind, what, *rest in seq:
        ev = {"speed_in_mps": 10.0, **(rest[1] if len(rest) > 1 else {})} if kind == "hit" else {}
        ev = ev if kind == "hit" else {"ground_m": list(what), "ground_sigma_m": 0.05}
        state = _state(what, rest[0]) if kind == "hit" else 0
        rows.append(dict(event_id=len(rows) + 1, type=kind, frame=int(round(t * FPS)), t=t,
                         player_id=what if kind == "hit" else None, x=np.nan, y=np.nan, z=np.nan, conf=0.9,
                         attrs=json.dumps(dict(evidence=ev, state=state))))  # fmt: skip
    return conform(pd.DataFrame(rows), "events")


def _shots(events: pd.DataFrame) -> pd.DataFrame:
    hits = events[events.type == "hit"]
    rows = [dict(shot_id=i + 1, rally_id=1, idx=i + 1, player_id=h.player_id, team=h.player_id[0], frame=h.frame, t=h.t,
                 outcome="unknown", confidence=0.9) for i, h in enumerate(hits.itertuples())]  # fmt: skip
    return conform(pd.DataFrame(rows), "shots")


def _rallies(starts, ends) -> pd.DataFrame:
    rows = [
        dict(rally_id=i + 1, t_start=a, t_end=b, n_shots=0, end_reason="lost")
        for i, (a, b) in enumerate(zip(starts, ends, strict=True))
    ]
    return conform(pd.DataFrame(rows), "rallies")


def _floors(*items) -> pd.DataFrame:
    return pd.DataFrame([dict(t=t, kind="floor", evidence=json.dumps(dict(ground_m=list(g)))) for t, g in items],
                        columns=["t", "kind", "evidence"])  # fmt: skip


def _pose(player: str, frames, y: float, x: float = 4.5) -> pd.DataFrame:
    """Pose rows with both ankles at court (x, y): the tests' ground projector maps a keypoint's (u, v) to (x, y)."""
    kp = np.zeros((17, 3))
    kp[[15, 16]] = [[x - 0.1, y, 0.9], [x + 0.1, y, 0.9]]
    return pd.DataFrame([dict(frame=f, player_id=player, kp=kp.ravel(), source="test") for f in frames])


def _run(seq, starts, ends, floors=None, moves=None, t_end=None, pose=None):
    events = _events(seq)
    players = _players(t_end or max(ends) + 2.0, moves)
    contacts = floors if floors is not None else _floors()
    ground = lambda f, uv: np.asarray(uv, dtype=float)  # noqa: E731
    return O.apply(_shots(events), _rallies(starts, ends), events, contacts, players, MatchMeta(), load_config(),
                   pose=pose, ground=ground)  # fmt: skip


RALLY = [(10.0, "hit", "A1", 1), (10.7, "bounce", (1.5, 11.0)), (11.2, "hit", "B1", 2), (11.9, "bounce", (2.0, 2.0)),
         (12.3, "hit", "A2", 3), (13.0, "bounce", (3.0, 14.5))]  # fmt: skip


def test_a_rally_numbers_its_shots_and_an_out_ball_loses_it():
    shots, rallies, summary, flags = _run(RALLY, [10.0], [13.0])
    assert shots.idx.tolist() == [1, 2, 3] and shots.outcome.tolist() == ["in_play", "in_play", "error_out"]
    assert shots.shot_type.tolist()[:2] == ["serve", "return"] and shots.is_volley.tolist()[1:] == [False, False]
    assert rallies.winner_team.tolist() == ["B"] and rallies.end_reason.tolist() == ["out"]
    assert rallies.score_before.tolist() == ["0-0-2"] and rallies.score_after.tolist() == ["0-0-1"]  # side out
    assert summary["final"] == [0, 0] and rallies.server_id.tolist() == ["A1"]


def test_the_return_volleyed_is_a_two_bounce_fault_unless_a_floor_candidate_leaves_doubt():
    volley = [(10.0, "hit", "A1", 1), (10.6, "hit", "B1", 2), (11.3, "bounce", (2.0, 2.0))]
    shots, rallies, _, _ = _run(volley, [10.0], [11.3])
    assert shots.outcome.tolist() == ["in_play", "fault_two_bounce"] and shots.is_volley.iloc[1]
    assert rallies.winner_team.tolist() == ["A"] and rallies.end_reason.tolist() == ["fault_two_bounce"]
    doubt = _floors((10.4, (1.5, 11.0)))  # an undecoded floor candidate on the receiver's half
    shots, rallies, _, _ = _run(volley, [10.0], [11.3], floors=doubt)
    assert shots.outcome.tolist()[1] != "fault_two_bounce" and rallies.end_reason.tolist() != ["fault_two_bounce"]


def test_a_volley_with_an_ankle_inside_the_kitchen_is_a_fault_at_the_line_or_unseen_unknown():
    seq = RALLY[:5] + [(12.9, "hit", "B2", 4)] + [(13.5, "bounce", (3.0, 2.0))]
    frames = range(387, 391)  # B2's volley at 12.9 s (30 fps) and the frames after it
    inside = _pose("B2", frames, 6.7056 + 2.1336 - 0.5)  # an ankle 0.5 m inside the far NVZ
    shots, rallies, _, _ = _run(seq, [10.0], [13.5], pose=inside)
    assert shots.outcome.iloc[3] == "fault_nvz" and rallies.winner_team.tolist() == ["A"]
    at_line = _pose("B2", frames, 6.7056 + 2.1336 - 0.05)
    shots, rallies, _, _ = _run(seq, [10.0], [13.5], pose=at_line)
    assert shots.outcome.iloc[3] == "unknown" and rallies.winner_team.tolist() == ["B"]  # play goes on: B's ball lands
    # the tracker's foot point deep inside the kitchen, but no pose: unknown, and it decides nothing
    deep_feet = {"B2": [(12.5, 4.5, 6.7056 + 2.1336 - 0.5)]}
    shots, rallies, _, _ = _run(seq, [10.0], [13.5], moves=deep_feet)
    assert shots.outcome.iloc[3] == "unknown" and rallies.winner_team.tolist() == ["B"]
    behind = _pose("B2", frames, 6.7056 + 2.1336 + 0.5)  # both ankles behind the line: a legal volley
    shots, rallies, _, _ = _run(seq, [10.0], [13.5], pose=behind)
    assert rallies.end_reason.tolist() == ["unknown"] and rallies.winner_team.tolist() == ["B"]  # no fault: B's ball


def test_a_serve_into_the_wrong_court_is_a_service_fault():
    seq = [(10.0, "hit", "A1", 1), (10.7, "bounce", (4.5, 11.0)), (11.2, "hit", "B2", 2)]  # A1 right: must go x < c
    shots, rallies, _, _ = _run(seq, [10.0], [11.2])
    assert rallies.end_reason.tolist() == ["service_fault"] and rallies.winner_team.tolist() == ["B"]
    assert shots.outcome.tolist() == ["error_out", "unknown"]


def test_a_contact_missed_in_between_counts_in_the_index():
    seq = [(10.0, "hit", "A1", 1), (10.7, "bounce", (1.5, 11.0)), (11.2, "hit", "B1", 2), (12.3, "hit", "B2", 3)]
    shots, _, _, _ = _run(seq, [10.0], [12.3])
    assert shots.idx.tolist() == [1, 2, 4]  # A's third shot was not seen


def test_the_next_serve_reconciles_the_winner_and_the_score_follows():
    # rally 1: A1 serves, the events say A lost (net) but A1 serves again: A won the point (the net ball was none)
    first = [(10.0, "hit", "A1", 1), (10.7, "bounce", (1.5, 11.0)), (11.2, "hit", "B1", 2), (11.9, "bounce", (2.0, 2.0)),
             (12.3, "hit", "A2", 3), (12.8, "bounce", (2.0, 3.0))]  # fmt: skip
    second = [(20.0, "hit", "A1", 1), (20.7, "bounce", (4.5, 11.0))]
    moves = {"A1": [(15.0, 1.5, 1.0)], "A2": [(15.0, 4.5, 1.0)]}  # after the point A1 serves from the left court
    shots, rallies, summary, flags = _run(first + second, [10.0, 20.0], [12.8, 20.7], moves=moves)
    assert rallies.winner_team.tolist()[0] == "A" and flags[1] == ["score_mismatch"]
    assert summary["progression"][0]["notes"] == ["winner from the next serve"]
    assert rallies.score_after.tolist()[0] == "1-0-2" and rallies.score_before.tolist()[1] == "1-0-2"
    assert rallies.parity_ok.tolist() == [True, True]


def test_parity_flags_a_team_standing_in_swapped_courts():
    rally = [(10.0, "hit", "A1", 1), (10.7, "bounce", (1.5, 11.0)), (11.2, "hit", "B1", 2), (11.9, "bounce", (2.0, 2.0)),
             (12.2, "bounce", (2.5, 2.5))]  # B wins: side out  # fmt: skip
    nxt = [(20.0, "hit", "B1", 1), (20.7, "bounce", (4.5, 2.0)), (21.2, "hit", "A1", 2), (21.6, "bounce", (2.0, 3.0))]
    third = [(30.0, "hit", "B1", 1), (30.7, "bounce", (1.5, 2.0)), (31.2, "hit", "A1", 2), (31.9, "bounce", (2.0, 12.0)),
             (32.2, "bounce", (2.5, 12.5))]  # fmt: skip
    # B serves at 0-0-1, wins (A's return into its own half), B1 serves again at 1-0-1 from the left (B1 and B2
    # switch); at 30 s A stands in swapped courts
    moves = {"B1": [(25.0, 4.5, 12.4)], "B2": [(25.0, 1.5, 12.4)], "A1": [(29.0, 1.5, 1.0)], "A2": [(29.0, 4.5, 1.0)]}
    _, rallies, summary, flags = _run(rally + nxt + third, [10.0, 20.0, 30.0], [12.2, 21.6, 32.2], moves=moves)
    assert rallies.score_before.tolist() == ["0-0-2", "0-0-1", "1-0-1"]
    assert rallies.parity_ok.tolist() == [True, True, False] and summary["parity_violations"] == 1
    assert flags[3] == ["score_mismatch"] and summary["progression"][2]["notes"] == ["parity"]


def test_a_return_without_a_fitted_incoming_flight_is_doubt_not_a_fault():
    volley = [(10.0, "hit", "A1", 1), (10.6, "hit", "B1", 2, {"speed_in_mps": None}), (11.3, "bounce", (2.0, 2.0))]
    shots, rallies, _, _ = _run(volley, [10.0], [11.3])
    assert shots.outcome.tolist() == ["in_play", "unknown"] and pd.isna(shots.is_volley.iloc[1])
    assert rallies.end_reason.tolist() != ["fault_two_bounce"]


def test_a_serve_from_near_the_centre_line_is_not_judged_for_its_half_and_a_line_call_is_flagged():
    seq = [(10.0, "hit", "A1", 1), (10.7, "bounce", (4.5, 11.0)), (11.2, "hit", "B2", 2), (11.9, "bounce", (2.0, 2.0)),
           (12.3, "hit", "A2", 3), (13.0, "bounce", (6.12, 12.0))]  # fmt: skip
    near_centre = {"A1": [(0.0, 3.3, 1.0)]}  # 0.25 m right of the centre line
    _, rallies, _, flags = _run(seq, [10.0], [13.0], moves=near_centre)
    assert rallies.end_reason.tolist() != ["service_fault"]
    assert "uncertain_line_call" in flags[1]  # 2.4 cm beyond the sideline with 5 cm uncertainty: in, flagged


def test_a_game_won_starts_the_next_with_a_fresh_score():
    seq, starts, ends = [], [], []
    for k in range(11):  # A1 serves and wins eleven points (0-0-2 start: A's only server)
        t = 10.0 + 10 * k
        seq += [
            (t, "hit", "A1", 1),
            (t + 0.7, "bounce", (1.5 if k % 2 == 0 else 4.5, 11.0)),
            (t + 1.2, "hit", "B1" if k % 2 == 0 else "B2", 2),
            (t + 1.6, "bounce", (2.0, 11.0)),
        ]  # B's net
        starts.append(t)
        ends.append(t + 1.6)
    moves = {p: [(10.0 + 10 * k + 5, *(HOME[p] if k % 2 else HOME[q])) for k in range(11)] for p, q in
             (("A1", "A2"), ("A2", "A1"))}  # fmt: skip
    _, rallies, summary, _ = _run(seq + [(130.0, "hit", "B1", 1), (130.7, "bounce", (4.5, 2.0))], [*starts, 130.0],
                                  [*ends, 130.7], moves=moves)  # fmt: skip
    assert rallies.score_after.tolist()[10] == "11-0-2" and summary["games"][0]["winner"] == "A"
    assert rallies.score_before.tolist()[11] == "0-0-2" and summary["games"][1]["first_server_team"] == "B"
    assert summary["final"] == [0, 1]  # game 2: B's serve lands in and nothing comes back


def test_drills_get_no_score():
    events = _events(RALLY)
    drills = load_config(overrides={"rally": {"points": False}})
    rallies = _rallies([10.0], [13.0])
    shots, out, summary, flags = O.apply(
        _shots(events), rallies, events, _floors(), _players(15.0), MatchMeta(), drills
    )
    assert summary["final"] is None and summary["games"] == [] and flags == {}
    assert out.equals(rallies) and shots.outcome.tolist() == ["unknown"] * 3


def test_a_point_the_serves_require_is_inferred_and_one_they_cannot_settle_is_not_guessed():
    # A1 serves at 0-0-2 and A nets (side out); B1 serves and B's ball goes out (B2 serves next); then A serves.
    # B2's serve was not decoded: the serves require one lost point of B's in between (inferred).
    r1 = [(10.0, "hit", "A1", 1), (10.7, "bounce", (1.5, 11.0)), (11.2, "hit", "B1", 2), (11.9, "bounce", (2.0, 2.0)),
          (12.3, "hit", "A2", 3), (12.8, "bounce", (2.0, 3.0))]  # fmt: skip
    r2 = [(20.0, "hit", "B1", 1), (20.7, "bounce", (4.5, 2.0)), (21.2, "hit", "A1", 2), (21.9, "bounce", (2.0, 11.0)),
          (22.3, "hit", "B2", 3), (23.0, "bounce", (3.0, -1.0))]  # fmt: skip
    r3 = [(40.0, "hit", "A1", 1), (40.7, "bounce", (1.5, 11.0)), (41.2, "hit", "B1", 2), (41.9, "bounce", (2.0, 2.0)),
          (42.3, "hit", "A2", 3), (43.0, "bounce", (2.0, 12.0)), (43.4, "bounce", (2.5, 12.5))]  # fmt: skip
    # B set up for it (B2 behind the far baseline, 26-28 s), and A for its own serve (A1 behind the near one, 36-39.5 s)
    a_set, b_set = {"A1": [(36.0, 4.5, 0.2), (39.5, 4.5, 1.0)]}, {"B2": [(26.0, 4.5, 13.2), (28.0, 4.5, 12.4)]}
    _, rallies, summary, flags = _run(r1 + r2 + r3, [10.0, 20.0, 40.0], [12.8, 23.0, 43.4], moves=a_set | b_set)
    assert len(rallies) == 4 and rallies.rally_id.tolist() == [1, 2, 4, 3]  # decoded ids kept; the inferred one next
    assert rallies.score_before.tolist() == ["0-0-2", "0-0-1", "0-0-2", "0-0-1"]
    assert rallies.winner_team.tolist() == ["B", "A", "A", "A"] and rallies.end_reason.iloc[2] == "unknown"
    assert 23.0 < rallies.t_start.iloc[2] < 40.0 and "inferred" in flags[4] and "score_mismatch" in flags[4]
    # one formation only, the next serve's own (F-v2-62): nobody set up for a point in between, none is inferred
    for moves in (a_set, None):
        _, rallies, _, flags = _run(r1 + r2 + r3, [10.0, 20.0, 40.0], [12.8, 23.0, 43.4], moves=moves)
        assert len(rallies) == 3 and "score_mismatch" in flags[3] and "inferred" not in flags[3]
    # a formation of the other team counts too (Question 54: the engine's server number may have drifted)
    other = {"A2": [(26.0, 1.5, 0.2), (28.0, 1.5, 1.0)]}
    _, rallies, _, flags = _run(r1 + r2 + r3, [10.0, 20.0, 40.0], [12.8, 23.0, 43.4], moves=a_set | other)
    assert len(rallies) == 4 and "inferred" in flags[4]
    # B's formation before B's own rally ended (dead time inside it) is not one for the point after it
    early = {"B2": [(21.0, 4.5, 13.2), (22.5, 4.5, 12.4)]}
    _, rallies, _, _ = _run(r1 + r2 + r3, [10.0, 20.0, 40.0], [12.8, 23.0, 43.4], moves=a_set | early)
    assert len(rallies) == 3
    # with B's ball in at 23 s (B wins), the next serve A needs two points B lost: no single point fits, no guess
    won = r2[:-1] + [(23.0, "bounce", (3.0, 2.0)), (23.4, "bounce", (3.5, 2.5))]
    _, rallies, _, flags = _run(r1 + won + r3, [10.0, 20.0, 40.0], [12.8, 23.4, 43.4], moves=a_set | b_set)
    assert len(rallies) == 3 and "score_mismatch" in flags[2] and "inferred" not in flags[2]
    # B1's serve not decoded (the rally starts at the return): the serves alone cannot require a point, no guess
    _, rallies, _, flags = _run(r1 + r2[2:] + r3, [10.0, 21.2, 40.0], [12.8, 23.0, 43.4], moves=a_set | b_set)
    assert len(rallies) == 3 and not any("inferred" in f for f in flags.values())


def test_no_point_is_inferred_when_the_next_serves_player_fits_no_single_missed_point():
    # B2 serves first (0-0-2) and B wins (A's ball lands long): B2 serves again. The next serve is read as B1's (a third
    # shot taken for a serve): one more point of B's keeps B2, one of A's is a side out - no single point fits, no guess.
    r1 = [(10.0, "hit", "B2", 1), (10.7, "bounce", (4.5, 2.0)), (11.2, "hit", "A1", 2), (11.9, "bounce", (2.0, 11.0)),
          (12.3, "hit", "B1", 3), (12.8, "bounce", (2.0, 3.0)), (13.3, "hit", "A2", 4), (14.0, "bounce", (3.0, 14.5))]  # fmt: skip
    r2 = [(20.0, "hit", "B1", 1), (20.7, "bounce", (1.5, 2.0)), (21.2, "hit", "A2", 2), (21.9, "bounce", (2.0, 11.0)),
          (22.3, "hit", "B2", 3), (23.0, "bounce", (3.0, -1.0))]  # fmt: skip
    _, rallies, _, flags = _run(r1 + r2, [10.0, 20.0], [14.0, 23.0])
    assert len(rallies) == 2 and not any("inferred" in f for f in flags.values()) and "score_mismatch" in flags[1]


def test_a_kitchen_fault_after_which_the_hitters_team_plays_on_was_none():
    seq = RALLY[:5] + [(12.9, "hit", "B2", 4), (13.3, "bounce", (2.0, 4.0)), (13.6, "hit", "A1", 5),
                       (14.0, "bounce", (2.0, 9.5)), (14.3, "hit", "B1", 6), (15.0, "bounce", (3.0, 2.0)),
                       (15.4, "bounce", (3.5, 2.5))]  # fmt: skip
    inside = _pose("B2", range(387, 391), 6.7056 + 2.1336 - 0.5)  # B2 volleys from inside the kitchen ...
    shots, rallies, _, _ = _run(seq, [10.0], [15.4], pose=inside)  # ... and B1 plays on: no fault ended the rally
    assert shots.outcome.iloc[3] == "in_play" and rallies.winner_team.tolist() == ["B"]
    assert rallies.end_reason.tolist() == ["double_bounce"]


def test_the_balls_end_stands_against_a_serve_no_winner_gives_and_a_resynced_serve_infers_nothing():
    # A1 serves at 0-0-2 and A2's ball lands once in (A wins, end `unknown`); A2 serves next - neither winner gives
    # that serve, no single missed point does either: the ball's end stands, flagged
    r1 = [(10.0, "hit", "A1", 1), (10.7, "bounce", (1.5, 11.0)), (11.2, "hit", "B1", 2), (11.9, "bounce", (2.0, 2.0)),
          (12.3, "hit", "A2", 3), (13.0, "bounce", (3.0, 11.0))]  # fmt: skip
    r2 = [(20.0, "hit", "A2", 1), (20.7, "bounce", (4.5, 11.0)), (21.2, "hit", "B2", 2), (21.9, "bounce", (2.0, 2.0)),
          (22.3, "hit", "A1", 3), (23.0, "bounce", (3.0, 14.5))]  # fmt: skip
    _, rallies, _, flags = _run(r1 + r2, [10.0, 20.0], [13.0, 23.0])
    assert rallies.winner_team.iloc[0] == "A" and "score_mismatch" in flags[1] and len(rallies) == 2
    # A1 serves and B wins; A2 serves out of step (the engine assumes server 1) and B wins; B1 serves: nothing inferred
    long = r1[:-1] + [(13.0, "bounce", (3.0, 14.5))]
    r3 = [(40.0, "hit", "B1", 1), (40.7, "bounce", (1.5, 2.0)), (41.2, "hit", "A1", 2), (41.9, "bounce", (2.0, 11.0)),
          (42.3, "hit", "B2", 3), (43.0, "bounce", (2.0, 3.0)), (43.4, "bounce", (2.5, 2.5))]  # fmt: skip
    _, rallies, _, flags = _run(long + r2 + r3, [10.0, 20.0, 40.0], [13.0, 23.0, 43.4])
    assert len(rallies) == 3 and not any("inferred" in f for f in flags.values())


def test_a_volley_that_cannot_be_judged_stays_unknown_when_its_ball_ends_the_rally_and_its_window_share_is_kept():
    # B2 volleys at 12.9 s without ankles seen and the ball goes into the net: the rally is A's ("net"), but whether
    # B2 had faulted at contact cannot be told, so the shot is unknown rather than an error
    seq = RALLY[:5] + [(12.9, "hit", "B2", 4), (13.2, "bounce", (3.0, 9.0))]
    shots, rallies, _, _ = _run(seq, [10.0], [13.2])
    assert rallies.end_reason.tolist() == ["net"] and rallies.winner_team.tolist() == ["A"]
    assert shots.outcome.iloc[3] == "unknown" and shots.nvz_seen_frac.iloc[3] == 0.0
    # with both ankles seen on 4 of the window's frames: the seen share is recorded (Answer 38)
    frames = range(387, 391)
    shots, _, _, _ = _run(seq, [10.0], [13.2], pose=_pose("B2", frames, 6.7056 + 2.1336 + 0.5))
    n = round(load_config().rules.nvz_momentum_s * 30)
    assert abs(shots.nvz_seen_frac.iloc[3] - 4 / (n + 1)) < 1e-9 and np.isnan(shots.nvz_seen_frac.iloc[0])


def test_the_formation_names_the_one_serving_player_behind_the_baseline_and_nobody_else():
    from pickleball_analysis.events.point import Setup  # noqa: PLC0415

    cfg = load_config()

    def at(*rows):
        return pd.DataFrame([dict(t=t, **r) for t in (1.0, 1.5, 2.0) for r in rows])

    a1, a2 = dict(team="A", player_id="A1", x=4.5, y=-0.4), dict(team="A", player_id="A2", x=1.5, y=0.8)
    setups = [Setup(0.5, 2.5, "A", 0)]
    assert O.formation_server(at(a1, a2), setups, "A", 3.0, cfg) == "A1"
    assert O.formation_server(at(a1, dict(a2, y=-0.3)), setups, "A", 3.0, cfg) is None  # both behind: cannot tell
    assert O.formation_server(at(a1, dict(a2, y=0.2)), setups, "A", 3.0, cfg) is None  # partner within the tolerance
    assert O.formation_server(at(a1, a2), setups, "B", 3.0, cfg) is None  # no setup of the serving team
    far = [Setup(0.5, 2.5, "B", 1)]
    b1, b2 = dict(team="B", player_id="B1", x=1.5, y=13.9), dict(team="B", player_id="B2", x=4.5, y=12.5)
    assert O.formation_server(at(b1, b2), far, "B", 3.0, cfg) == "B1"


def test_a_server_read_after_the_partners_crossed_is_doubt_and_overrules_no_decoded_fault():
    # Answer 45: B serves at 0-0-1; A1 volleys the serve (two-bounce fault: B wins) and B1 serves again, but the next serve
    # reads B2 - the partner, which would mean B lost. Read through a swap of the tracks it is doubt: the fault stands.
    first = [(10.0, "hit", "A1", 1), (10.7, "bounce", (1.5, 11.0)), (11.2, "hit", "B1", 2), (11.9, "bounce", (2.0, 2.0)),
             (12.3, "hit", "A2", 3), (12.6, "bounce", (2.0, 3.0))]  # A into its own half: side out  # fmt: skip
    second = [(20.0, "hit", "B1", 1), (21.0, "hit", "A1", 2)]  # the serve volleyed
    third = [(30.0, "hit", "B2", 1), (30.7, "bounce", (1.5, 2.0))]
    seq, starts, ends = first + second + third, [10.0, 20.0, 30.0], [12.6, 21.0, 30.7]
    _, rallies, _, flags = _run(seq, starts, ends)
    assert rallies.winner_team.tolist()[1] == "A" and "identity_doubt" not in flags[3]  # the partner overrules it
    crossed = {"B1": [(24.0, 3.0, 12.4), (26.0, 1.5, 12.4)], "B2": [(24.0, 3.6, 12.4), (26.0, 4.5, 12.4)]}
    _, rallies, _, flags = _run(seq, starts, ends, moves=crossed)
    assert rallies.winner_team.tolist()[1] == "B" and rallies.end_reason.tolist()[1] == "fault_two_bounce"
    assert "identity_doubt" in flags[3] and "identity_doubt" not in flags[2]
    assert rallies.parity_ok.tolist()[2] is False  # parity reads every team (Answer 47): the read is flagged for review


def _candidates(*items) -> pd.DataFrame:
    """Contact candidates (t, kind, ground point) with their frame."""
    rows = [dict(t=t, frame=round(t * FPS), kind=k, evidence=json.dumps(dict(ground_m=list(g), ground_sigma_m=0.05)))
            for t, k, g in items]  # fmt: skip
    return pd.DataFrame(rows, columns=["t", "frame", "kind", "evidence"])


def test_with_no_decoded_bounce_after_the_last_hit_the_next_floor_candidate_is_its_floor_point():
    # M5 round 3 (F-v2-63): B1's ball (shot 4) has no decoded bounce; the first candidate after it, a floor one within
    # the lost-ball time, is its floor point (a bounce, z = 0): beyond the near baseline it is out (A wins), on B's own
    # half it is net (A wins), inside A's half it is in (B wins, unknown).
    served = RALLY[:4] + [(12.3, "hit", "A2", 3), (13.0, "bounce", (2.0, 11.0)), (13.4, "hit", "B1", 4)]

    def end(*items, seq=served, flags=False):
        events = _events(seq)
        out = O.apply(_shots(events), _rallies([10.0], [seq[-1][0]]), events, _candidates(*items), _players(17.0),
                      MatchMeta(), load_config())  # fmt: skip
        return out[3][1] if flags else (out[1].end_reason.iloc[0], out[1].winner_team.iloc[0])

    assert end((14.3, "floor", (3.0, -1.0))) == ("out", "A")
    assert end((14.0, "floor", (3.0, 9.0))) == ("net", "A")
    assert end((14.1, "floor", (3.0, 4.0))) == ("unknown", "B")
    none = ("unknown", None)  # no floor point and no next serve: no winner
    assert end((13.9, "paddle", (3.0, 2.0)), (14.3, "floor", (3.0, -1.0))) == none  # a contact first: not its floor
    assert end((13.8, "foreign", (9.0, 2.0)), (14.3, "floor", (3.0, -1.0))) == none  # a far-out landing, perhaps
    assert end((13.4 + load_config().rally.lost_ball_s + 0.1, "floor", (3.0, -1.0))) == none  # lost by then
    assert end((14.3, "floor", (np.nan, np.nan))) == none  # no ground point
    assert "uncertain_line_call" in end((14.3, "floor", (3.0, -0.04)), flags=True)  # in by less than its sigma
    near = RALLY[:4] + [(12.3, "hit", "A2", 3)]  # A2 hits from the near half (the camera's)
    assert end((13.0, "floor", (3.0, 6.8)), seq=near) == none  # past the net, read in: a ball at the net shows there
    assert end((13.0, "floor", (3.0, 5.0)), seq=near) == ("net", "B")  # back on his own half
    assert end((13.0, "floor", (3.0, 14.0)), seq=near) == ("out", "B")
    bounced = _events(served + [(14.2, "bounce", (3.0, 4.0))])  # a decoded bounce stands
    rallies = O.apply(_shots(bounced), _rallies([10.0], [14.2]), bounced, _candidates((14.4, "floor", (3.0, -1.0))),
                      _players(17.0), MatchMeta(), load_config())[1]  # fmt: skip
    assert rallies.winner_team.iloc[0] == "B"
    serve = _events(RALLY[:1])  # A1's serve with no decoded bounce, its floor candidate long (beyond the far baseline)
    rallies = O.apply(_shots(serve), _rallies([10.0], [10.0]), serve, _candidates((10.7, "floor", (1.5, 14.2))),
                      _players(14.0), MatchMeta(), load_config())[1]  # fmt: skip
    assert rallies.end_reason.iloc[0] == "service_fault" and rallies.winner_team.iloc[0] == "B"


def test_a_formation_broken_for_a_moment_is_one_and_the_next_serves_own_is_not_a_missed_points():
    # diff review: one team's setups on one side less than rally.min_dead_s apart are one formation (as point.groups)
    from pickleball_analysis.events.point import Setup  # noqa: PLC0415

    split = [Setup(36.0, 37.0, "A", 0), Setup(38.0, 39.5, "A", 0), Setup(26.0, 28.0, "B", 1)]
    forms = O.formations(split, load_config())
    assert forms == [(26.0, 28.0, "B"), (36.0, 39.5, "A")]
    assert O.formed(forms, 23.0, 40.0, "A") == {"B"}  # A's one formation is its next serve's own
    assert O.formed(forms, 23.0, 40.0, "B") == set()  # B's is the next serve's own


def test_a_shot_without_its_fits_landing_lands_at_its_first_bounce_on_the_other_half():
    # SPEC v2.14 (b1): the first decoded bounce on the other half before the next hit, at its floor point; a fitted
    # landing stays. RALLY: A1's serve lands at (1.5, 11.0), B1's return at (2.0, 2.0), A2's ball out at (3.0, 14.5).
    events = _events(RALLY)
    shots = _shots(events)
    shots.loc[1, ["landing_x", "landing_y"]] = [2.5, 2.5]  # B1's return has its fit's landing
    out, _, _, _ = O.apply(
        shots, _rallies([10.0], [13.0]), events, _floors(), _players(15.0), MatchMeta(), load_config()
    )
    assert out.landing_from_bounce.tolist() == [True, False, True]
    assert out.landing_x.tolist() == [1.5, 2.5, 3.0] and out.landing_y.tolist() == [11.0, 2.5, 14.5]
    assert out.bounce_t.tolist() == [10.7, 11.9, 13.0]  # every hit's first bounce over there, for the shot types


def test_a_floor_candidate_read_after_the_last_hit_ends_the_rally_but_is_not_its_landing():
    # b1 reads decoded bounce events only (SPEC v2.14); the floor point `next_floor` adds after a last hit (A) is not one
    seq = RALLY[:5]  # A2's ball at 12.3 s with no decoded bounce after it
    events = _events(seq)
    out, rallies, _, _ = O.apply(_shots(events), _rallies([10.0], [12.3]), events, _candidates((13.0, "floor", (3.0, 14.5))),
                                 _players(16.0), MatchMeta(), load_config())  # fmt: skip
    assert (
        rallies.end_reason.tolist() == ["out"]
        and np.isnan(out.landing_x.iloc[2])
        and not out.landing_from_bounce.iloc[2]
    )


# ---------- M6 round 1 B: out ends from the ray bound (SPEC v2.15, M5 Answer 52) ----------
def _camera(height=5.0, back=5.0, x=3.048):
    """A camera `height` m high, `back` m behind the near baseline at court x `x`, looking at the court's centre."""
    from pickleball_analysis.calib.camera import Camera

    c, target, size = np.array([x, -back, height]), np.array([3.048, 6.7, 0.0]), (1920, 1080)
    fwd = (target - c) / np.linalg.norm(target - c)
    right = np.cross(fwd, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    R = np.vstack([right, np.cross(fwd, right), fwd])
    K = np.array([[1100.0, 0, size[0] / 2], [0, 1100.0, size[1] / 2], [0, 0, 1.0]])
    return Camera(K=K, R=R, t=-R @ c, image_size=size)


def _flight(cam, t0, a, b, seconds, upto=None) -> pd.DataFrame:
    """The ball's detections every frame on a straight flight from a to b (x, y, z) over `seconds` after t0, those
    with y above `upto` only (the ball lost from view there)."""
    k = np.arange(1, int(seconds * FPS) + 1)
    xyz = np.asarray(a, float) + (k / k[-1])[:, None] * (np.asarray(b, float) - np.asarray(a, float))
    keep = np.ones(len(k), bool) if upto is None else xyz[:, 1] > upto
    uv = cam.project(xyz[keep])
    t = t0 + k[keep] / FPS
    return pd.DataFrame(dict(frame=np.round(t * FPS).astype(int), t=t, u=uv[:, 0], v=uv[:, 1], source="det"))


def _ended(seq, ball, cam, contacts=None):
    events = _events(seq)
    _, rallies, _, _ = O.apply(_shots(events), _rallies([10.0], [12.5]), events, _floors() if contacts is None else
                               contacts, _players(14.0), MatchMeta(), load_config(), ball=ball, camera=cam)  # fmt: skip
    return rallies.end_reason.tolist(), rallies.winner_team.tolist()


def test_the_ray_bound_is_wholly_outside_only_beyond_the_lines_and_their_margin():
    foot = np.array([3.048, -5.0])
    assert O._outside(foot, np.array([3.0, -1.0]), 0.1)  # behind the near baseline
    assert not O._outside(foot, np.array([3.0, -0.05]), 0.1)  # within the margin of the line
    assert not O._outside(foot, np.array([-1.0, 3.0]), 0.1)  # wide, but the segment crosses the court's corner
    assert O._outside(np.array([-3.0, -5.0]), np.array([-1.5, 3.0]), 0.1)  # wide all the way


FAR_HIT = [(10.0, "hit", "A1", 1), (10.7, "bounce", (1.5, 11.0)), (11.2, "hit", "B1", 2)]


def test_a_far_players_ball_last_seen_wholly_behind_the_near_baseline_ends_the_rally_out():
    cam = _camera()
    long = _flight(cam, 11.2, (1.5, 12.0, 1.2), (2.0, -2.0, 0.4), 1.2)  # across the court, past the near baseline
    assert _ended(FAR_HIT, long, lambda f: cam) == (["out"], ["A"])
    short = _flight(cam, 11.2, (1.5, 12.0, 1.2), (2.0, -2.0, 0.4), 1.2, upto=1.0)  # lost from view over the court
    assert _ended(FAR_HIT, short, lambda f: cam)[0] != ["out"]
    volley = pd.DataFrame(dict(t=[12.0], kind=["paddle"], evidence=[json.dumps({})]))  # a candidate before the baseline
    assert _ended(FAR_HIT, long, lambda f: cam, volley)[0] != ["out"]
    assert _ended(FAR_HIT, long, lambda f: None)[0] != ["out"]  # no full camera: no bound


def test_only_a_far_players_ball_bounded_outside_on_the_near_half_is_out():
    cam, cfg = _camera(), load_config()
    low = _flight(cam, 11.2, (4.5, -1.5, 0.5), (4.5, -0.8, 0.6), 0.3)  # seen only behind the near baseline
    hit = dict(t=11.2, frame=336, half=1)
    assert O.ray_out(low, lambda f: cam, np.array([]), hit, 13.0, cfg)  # a far player's ball there: out
    assert not O.ray_out(low, lambda f: cam, np.array([]), dict(hit, half=0), 13.0, cfg)  # his own: may still go in
    wide = _flight(cam, 11.2, (-1.5, 12.0, 1.0), (-1.0, 10.5, 1.2), 0.15)  # crosscourt, lost beyond the far sideline
    assert not O.ray_out(wide, lambda f: cam, np.array([]), hit, 13.0, cfg)  # the bound reaches the far half


def test_a_decoded_bounce_after_the_last_hit_decides_before_the_ray_bound():
    cam = _camera()
    seq = [*FAR_HIT, (11.9, "bounce", (2.0, 2.0))]
    behind = _flight(cam, 11.95, (2.0, 1.5, 0.6), (2.0, -2.5, 0.4), 0.8)
    assert _ended(seq, behind, lambda f: cam) == (["unknown"], ["B"])  # in, then nothing: B wins, as before
