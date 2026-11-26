"""The rally decoder (SPEC 5.6 v2.12): the rules of pickleball as a sequence model over the contact candidates, a rally
opened only where the point segmentation (`events/point.py`) finds the players set up a serve."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from pickleball_analysis import load_config
from pickleball_analysis.events import point as P
from pickleball_analysis.events import rally_decode as R
from pickleball_analysis.events import scorer as S
from pickleball_analysis.io.tables import TABLE_SCHEMAS, conform

FPS = 60.0
# team A set to serve: A1 behind his baseline on the left, A2 deep on the right; B2 deep on the diagonal to receive,
# B1 at the far kitchen line (partners less than the court width - 2 rally.serve_line_m apart, everybody on the court)
SET = {"A1": (1.5, -0.3), "A2": (4.5, 1.0), "B1": (1.8, 9.0), "B2": (4.5, 13.0)}
SET_B = {"A1": (1.8, 4.4), "A2": (4.5, 0.4), "B1": (1.5, 13.7), "B2": (4.5, 12.4)}  # team B set, A2 receives
KITCHEN = {"A1": (1.5, 4.0), "A2": (4.5, 4.0), "B1": (1.5, 9.4), "B2": (4.5, 9.4)}  # all four at the kitchen lines
OFF = {"A1": (-1.5, 3.0), "A2": (4.5, 3.0), "B1": (7.5, 10.0), "B2": (4.5, 10.0)}  # walking off the court


KIND_TYPE = {"paddle": (0.92, 0.05, 0.03), "floor": (0.03, 0.92, 0.05)}  # P(paddle, floor, none) by the 2-D kind


UNIT = np.log(0.95 / 0.05)  # round 10's hand-set constants: a rally start; a missed contact and an end cost half
RULES = dict(miss=UNIT / 2, start=UNIT, end=UNIT / 2, serve_fault=UNIT, prior=0.0)  # a serve's end: a start
THETA = np.array([1.0, 2.0, 1.0, 2.0])  # miss, start, end, serve fault for the transition tests


@pytest.fixture(autouse=True)
def transparent_scorer(monkeypatch):
    """The rules are tested with transparent emissions: P(type) from the 2-D kind and P(in play) 0.9, both overridable
    per contact (`p_type`, `p_play` in its evidence); the scorer's own formula turns them into costs. The transition
    constants are round 10's hand-set ones: the tests are about the rules, the fitted constants are the model's."""

    def costs(model, rows, players, cfg, ball=None, stream=None):
        ev = [json.loads(e) for e in rows.evidence]
        p_type = np.array(
            [e.get("p_type", KIND_TYPE.get(k, (0.05, 0.05, 0.9))) for e, k in zip(ev, rows.kind, strict=True)]
        )
        return S.costs_from(p_type.reshape(len(ev), 3), np.array([e.get("p_play", 0.9) for e in ev]))

    monkeypatch.setattr(R.scorer, "emission_costs", costs)
    monkeypatch.setattr(R.scorer, "load", lambda cfg: {"transitions": RULES})


def _weights(labels, costs, gap, **kw):
    step = R.transitions(labels, gap, load_config(), **kw)
    return R.weights(step, THETA, np.asarray(costs, dtype=float))[0], step.fix


def _players(script, t_end: float) -> pd.DataFrame:
    """Players' rows at 10 Hz from 0 to t_end + 1 s; `script` = [(from t, places, speed), ...] in time order."""
    rows = []
    for f in range(0, int(round((t_end + 1.0) * FPS)), 6):
        t = f / FPS
        _, places, speed = [s for s in script if s[0] <= t][-1] if t >= script[0][0] else script[0]
        rows += [dict(frame=f, t=t, player_id=p, team=p[0], x=xy[0], y=xy[1], speed=speed) for p, xy in places.items()]
    return pd.DataFrame(rows)


def _contacts(seq) -> pd.DataFrame:
    """seq: (t, kind, player or ground (x, y), extra evidence)."""
    rows = []
    for i, (t, kind, who, extra) in enumerate(seq):
        ev = dict(extra)
        conf = ev.pop("conf", 0.5)  # the candidate layer's confidence
        if kind == "floor":
            ev["ground_m"] = list(who)
        rows.append(
            dict(
                contact_id=i + 1,
                frame=int(round(t * FPS)),
                t=t,
                kind=kind,
                u=0.0,
                v=0.0,
                conf=conf,
                player_id=who if kind == "paddle" else None,
                evidence=json.dumps(ev),
            )
        )
    return conform(pd.DataFrame(rows), "contacts")


def _served(*serves: float) -> list:
    """Set to serve until each serve (team A), playing at the kitchen right after it, walking off 6 s later."""
    script = []
    for s in serves:
        script += [(s - 4.0, SET, 0.0), (s + 0.05, KITCHEN, 3.0), (s + 6.0, OFF, 1.5)]
    return script


def _decode(seq, script=None, cfg=None):
    contacts = _contacts(seq)
    players = _players(script or _served(seq[0][0] if seq[0][2] == "A1" else 10.0), contacts.t.max())
    events, rallies = R.decode_events(contacts, conform(None, "events"), players, cfg or load_config())
    return contacts, events, rallies


RALLY = [  # serve A1 -> bounce far -> return B2 -> bounce near -> third A2 -> volley B1 -> lands out near
    (10.0, "paddle", "A1", {}),
    (11.0, "floor", (2.0, 10.0), {}),
    (11.4, "paddle", "B2", {}),
    (12.4, "floor", (2.5, 2.0), {}),
    (12.8, "paddle", "A2", {}),
    (13.5, "paddle", "B1", {}),
    (14.3, "floor", (3.0, -1.5), {}),
]


def test_a_clean_rally_keeps_every_event_and_ends_out():
    _, events, rallies = _decode(RALLY)
    assert list(events.type) == ["hit", "bounce", "hit", "bounce", "hit", "hit", "bounce"]
    assert list(events.loc[events.type == "hit", "player_id"]) == ["A1", "B2", "A2", "B1"]
    assert len(rallies) == 1 and list(rallies.columns) == list(TABLE_SCHEMAS["rallies"])
    r = rallies.iloc[0]
    assert (r.t_start, r.t_end, r.server_id, r.receiver_id, r.n_shots) == (10.0, 14.3, "A1", "B2", 4)
    assert r.end_reason == "out" and r.winner_team == "A"  # B1's volley landed out on A's side
    assert events.conf.between(0, 1).all() and events.conf.min() > 0.5


def test_a_rally_starts_only_where_the_players_set_up_a_serve():
    # the same contacts with everybody at the kitchen the whole time: no setup, no serve, nothing is an event
    _, events, rallies = _decode(RALLY, [(0.0, KITCHEN, 3.0)])
    assert events.empty and rallies.empty
    # team B set up instead: A1's contact cannot be a serve (A receives); it opens the rally as the return of B's
    # unseen serve, A1 the receiver, no server
    _, events, rallies = _decode(RALLY, [(5.0, SET_B, 0.0), (10.05, KITCHEN, 3.0)])
    assert len(rallies) == 1 and rallies.t_start.iloc[0] == 10.0
    assert rallies.server_id.isna().all() and rallies.receiver_id.iloc[0] == "A1"
    # A's serve unseen: its bounce on B's side opens the rally, B2's return makes B2 the receiver
    _, events, rallies = _decode(RALLY[1:], _served(10.0))
    assert list(rallies.t_start) == [11.0] and rallies.server_id.isna().all() and rallies.receiver_id.iloc[0] == "B2"


def test_point_start_codes():
    cfg, zones, opened = load_config(), [P.Setup(0.0, 5.0, "A", 0)], np.array([0.0])
    assert P.start(4.0, "A", 0, True, zones, opened, cfg) == P.SERVE  # a deep player of the set team in its zone
    assert P.start(4.0, "A", 0, False, zones, opened, cfg) == 0  # the server's partner up at the kitchen: no serve
    assert P.start(4.0, "B", 1, True, zones, opened, cfg) == P.UNSEEN  # the other team: after an unseen serve
    assert P.start(4.0, None, 1, False, zones, opened, cfg) == P.UNSEEN  # a floor contact on the other half
    assert P.start(4.0, None, 0, False, zones, opened, cfg) == 0  # on the server's own half: no
    assert P.start(1.5, "A", 0, True, zones, opened, cfg) == P.SERVE  # a serve outranks the clip's opening
    assert P.start(1.5, "B", 1, True, zones, opened, cfg) == P.UNDER_WAY  # under way after the opening
    assert P.start(9.0, "A", 0, True, zones, opened, cfg) == 0  # long after the setup: never


def test_point_setups_read_the_formation():
    cfg = load_config()
    found = P.setups(_players([(0.0, SET, 0.0)], 3.0), cfg)
    assert [(z.team, z.side) for z in found] == [("A", 0)] and found[0].t0 == 0.0
    assert P.setups(_players([(0.0, KITCHEN, 0.0)], 3.0), cfg) == []  # nobody back
    assert P.setups(_players([(0.0, SET, 3.0)], 3.0), cfg) == []  # everybody running
    up = dict(SET, A2=(4.5, 4.0))  # the server's partner up at the kitchen: not set
    assert P.setups(_players([(0.0, up, 0.0)], 3.0), cfg) == []
    assert P.setups(_players([(0.0, KITCHEN, 3.0), (2.0, SET, 0.0), (2.6, KITCHEN, 3.0)], 4.0), cfg) == []  # too short
    assert P.setups(pd.DataFrame(columns=["t", "player_id", "team", "x", "y", "speed"]), cfg) == []


def test_point_openings_groups_and_relaxed():
    cfg = load_config()
    players = _players([(0.0, SET, 0.0)], 3.0)
    gap = pd.concat([players[players.t < 1.0], players[players.t > 2.5]])  # no players for 1.5 s: an insert, a cut
    assert np.allclose(P.openings(gap, cfg), [0.0, players.t[players.t > 2.5].min()])
    zones = [P.Setup(0.0, 3.0, "A", 0), P.Setup(2.5, 5.0, "B", 1), P.Setup(9.0, 11.0, "A", 0)]
    assert P.groups(np.array([0.5, 1.5, 5.5, 10.5, 13.0]), zones, cfg).tolist() == [-1, 0, 0, 1, -1]
    off = _players([(0.0, OFF, 1.5)], 3.0)
    assert P.relaxed(np.array([1.0]), off, cfg).tolist() == [True]
    assert P.relaxed(np.array([1.0]), _players([(0.0, KITCHEN, 3.0)], 3.0), cfg).tolist() == [False]
    apart = dict(KITCHEN, A2=(6.5, 0.0))  # partners 6 m apart
    assert P.relaxed(np.array([1.0]), _players([(0.0, apart, 1.0)], 3.0), cfg).tolist() == [True]


def test_dead_time_emits_nothing():
    # before the serve: a ball in A1's hand and its drop bounce; after the rally: dribbles (the scorer: not in play)
    held, dead = dict(p_type=(0.3, 0.2, 0.5), p_play=0.15), dict(p_play=0.15)
    pre = [(8.0, "paddle", "A1", held), (8.6, "floor", (1.5, -0.5), dead), (9.3, "paddle", "A1", held)]
    post = [(20.0, "floor", (2.0, 3.0), dead), (20.6, "floor", (2.1, 3.1), dead)]
    _, events, rallies = _decode(pre + RALLY + post, _served(10.0))
    assert len(rallies) == 1 and rallies.t_start.iloc[0] == 10.0 and rallies.t_end.iloc[0] == 14.3
    assert events.t.between(10.0, 14.3).all(), "a dead-time candidate became an event"


def test_a_tap_in_the_formation_is_dead_time_and_one_setup_serves_once():
    # the server taps the ball on his paddle, set in the formation, before he serves: a tap is no serve (nothing lands
    # on the other side), and a tap that falls behind his own baseline does not open a rally worth more than the real one
    taps = [(8.0, "paddle", "A1", {}), (8.4, "paddle", "A1", {}), (8.8, "paddle", "A1", {})]
    _, events, rallies = _decode(taps + RALLY, _served(10.0))
    assert len(rallies) == 1 and rallies.t_start.iloc[0] == 10.0 and events.t.min() == 10.0
    fault = [(9.0, "paddle", "A1", {}), (9.3, "floor", (1.5, -1.6), {})]
    _, events, rallies = _decode(fault + RALLY, _served(10.0))
    assert len(rallies) == 1 and rallies.t_start.iloc[0] == 10.0 and events.t.min() == 10.0


def test_a_missed_contact_needs_time_for_the_ball_to_cross():
    label = R.Label("hit", 0, "A1")
    assert R.moves(R.FLY[(0, 3)], label, 1.0, 2.0, crossings=2) == [(R.FLY[(0, 3)], 1.0, None)]  # B's shot unseen
    assert R.moves(R.FLY[(0, 3)], label, 1.0, 2.0, crossings=1) == []  # the ball cannot have crossed twice
    assert R.moves(R.BNC[(1, 3)], label, 1.0, 2.0, crossings=0) == []  # nor once
    bounce = R.Label("bounce", 0)
    assert R.moves(R.FLY[(0, 3)], bounce, 1.0, 2.0, crossings=1) == [(R.DEAD, 0.0, "net")]  # did not cross: over


def test_the_clock_counts_the_time_passed_and_adds_up_close_candidates():
    labels, costs = [R.Label("none"), R.Label("hit", 0, "A1")], np.zeros(2)
    third = 1 + (R.FLY[(0, 3)] - 1) * R.CLOCK  # A's shot in flight, right after it (clock 0)
    soon = _weights(labels, costs, 0.5)[0]  # A hits again 0.5 s later: B's shot cannot fit
    assert np.isinf(soon[third, 1]).all()
    later = _weights(labels, costs, 0.7)[0]  # 0.7 s later two crossings fit: a missed contact
    assert np.isfinite(later[third, 1]).any()
    # 0.1 s of a 2/7-s step: the clock stays (share .65) or advances (.35); the MAP path follows the likelier for free
    w, fix = _weights(labels, costs, 0.1)
    assert np.isclose(np.exp(w[third, 0, third]), 0.65) and np.isclose(np.exp(w[third, 0, third + 1]), 0.35)
    assert np.isclose(fix[third], -np.log(0.65)) and fix[R.DEAD] == 0.0
    # A2 plays at 12.8 s, nine candidates that are no contact follow every 0.1 s, A1 plays at 13.8 s and the rally goes
    # on: the time adds up to two crossings (B's shot missed in between), so A1's hit stands (a MAP path that never let
    # the clock advance over the nine would have to drop it)
    dense = RALLY[:5] + [(round(12.8 + 0.1 * k, 1), "none", "A2", {}) for k in range(1, 10)]
    dense += [(13.8, "paddle", "A1", {}), (14.6, "paddle", "B2", {}), (15.4, "floor", (3.0, -1.5), {})]
    assert (_decode(dense)[1].t == 13.8).any()


def test_the_players_after_a_contact_price_going_on_once_the_return_is_played():
    labels, costs = [R.Label("none")], np.zeros(1)
    plain = _weights(labels, costs, 0.3)[0]
    after = _weights(labels, costs, 0.3, after=True)[0]
    third, serve = 1 + (R.FLY[(0, 3)] - 1) * R.CLOCK, 1 + (R.FLY[(0, 1)] - 1) * R.CLOCK
    live = np.ones(2 * R.HALF, dtype=bool)
    live[[R.DEAD, R.HALF + R.DEAD]] = False
    assert np.isclose(plain[third, 0, live].max() - after[third, 0, live].max(), 1.0)  # one piece of evidence to go on
    assert np.isclose(plain[serve, 0, live].max(), after[serve, 0, live].max())  # not after the serve or the return
    assert plain[third, 0, R.DEAD] == -1.0 and after[third, 0, R.DEAD] == 0.0  # Q24: free end after the third shot
    assert plain[serve, 0, R.DEAD] == after[serve, 0, R.DEAD]


def test_a_rally_still_live_when_the_next_setup_forms_is_over():
    labels, costs = [R.Label("none")], np.zeros(1)
    third = 1 + (R.FLY[(0, 3)] - 1) * R.CLOCK
    same = _weights(labels, costs, 0.3, fresh=False, zoned=True)[0]
    new = _weights(labels, costs, 0.3, fresh=True, zoned=True)[0]
    assert np.isclose(same[third, 0, 1:].max() - new[third, 0, 1:].max(), 2.0)  # one unit to go on into a new setup
    assert np.isclose(new[third, 0, R.DEAD], 0.0)  # ending there is free


def test_a_formation_resumed_while_its_serve_or_return_is_in_play_ends_no_rally():
    # M5 a4 (Answer 43): the serving team stands set, serves, and stands set again for the return's bounce. One team's
    # zones on one side less than rally.min_dead_s apart are one setup (one index, its serve used once; owners keep their
    # own); coming back into it from outside costs no setup while the rally is at its serve or return.
    cfg = load_config()
    zones = [P.Setup(10.0, 12.0, "A", 0), P.Setup(13.2, 14.8, "A", 0), P.Setup(15.5, 17.0, "B", 1),
             P.Setup(30.0, 32.0, "B", 1), P.Setup(40.0, 41.0, "B", 1), P.Setup(42.5, 44.0, "A", 0)]  # fmt: skip
    times = np.array([11.5, 12.9, 13.1, 14.5, 17.0, 31.5, 41.5, 43.6, 44.5])
    groups = P.groups(times, zones, cfg)
    assert groups.tolist() == [0, 0, -1, 0, 2, 3, 4, 5, 5]  # B's 30.0 and 40.0 are too far apart to be one
    owners = P.groups(times, zones, cfg, through_play=True)
    assert owners[3] != owners[0]  # each formation still owns its point
    labels, costs = [R.Label("none")], np.zeros(1)
    returned, third = 1 + (R.FLY[(1, 2)] - 1) * R.CLOCK, 1 + (R.FLY[(0, 3)] - 1) * R.CLOCK
    plain = _weights(labels, costs, 0.3, fresh=True, zoned=True)[0]
    back = _weights(labels, costs, 0.3, fresh=True, zoned=True, back=True)[0]
    assert np.isclose(back[returned, 0, 1:].max() - plain[returned, 0, 1:].max(), 2.0)  # no setup cost on the return
    assert np.isclose(back[third, 0, 1:].max(), plain[third, 0, 1:].max())  # from the third shot: the next setup
    steps = R.steps_of([(labels, costs)] * len(times), times, cfg, groups)
    size = len(steps[0].fix)

    def built(i, fresh, back):
        s = R.transitions(labels, times[i] - times[i - 1], cfg, fresh, True, size=size, back=back)
        return np.array_equal(steps[i].coef, s.coef) and np.array_equal(steps[i].cell, s.cell)

    assert built(3, True, True) and not built(3, True, False)  # 14.5: back in A's formation after 13.1 outside it
    assert built(4, True, False)  # 17.0: B's own setup
    assert built(8, False, False)  # 44.5: inside its setup


def test_an_unseen_serve_starts_at_the_balls_first_flight_after_the_formation_and_the_last_candidate():
    cfg = load_config()  # Answer 44: link gap 0.4 s, at most rally.lost_ball_s before the rally's first event
    ball = pd.DataFrame(dict(t=[7.0, *np.round(np.arange(8.6, 10.01, 0.2), 2)], source="det"))
    rallies = pd.DataFrame(dict(t_start=[1.0, 10.0], t_end=[3.0, 12.0], server_id=["A1", None]))
    zones = [P.Setup(5.0, 9.5, "B", 1)]
    starts = R.flight_starts(rallies, np.array([1.0, 3.0, 10.0]), zones, ball, cfg)
    assert starts.tolist() == [None, 8.6]  # the seen serve keeps its start; the flight's first sight, not 7.0
    after = R.flight_starts(rallies, np.array([1.0, 3.0, 9.0, 10.0]), zones, ball, cfg)
    assert after.tolist() == [None, 9.2]  # never before the last contact candidate (9.0)
    early = R.flight_starts(rallies, np.array([1.0, 3.0, 10.0]), [P.Setup(9.0, 9.5, "B", 1)], ball, cfg)
    assert early.tolist() == [None, 9.2]  # nor before the formation
    assert R.flight_starts(rallies, np.array([1.0, 3.0, 10.0]), [P.Setup(2.0, 9.5, "B", 1)], ball, cfg).tolist() == [
        None,
        None,
    ]  # no formation of this point: the decoded start stands
    long = pd.DataFrame(dict(t=np.round(np.arange(6.0, 10.01, 0.2), 2), source="det"))
    assert R.flight_starts(rallies, np.array([1.0, 3.0, 10.0]), zones, long, cfg).tolist() == [None, 8.2]
    hidden = ball[ball.t < 9.5]  # the ball not seen within hits.link_gap_s of the first event: no flight of its own
    assert R.flight_starts(rallies, np.array([1.0, 3.0, 10.0]), zones, hidden, cfg).tolist() == [None, None]
    assert R.flight_starts(rallies, np.array([1.0, 3.0, 10.0]), zones, ball.iloc[0:0], cfg).tolist() == [None, None]
    drills = load_config(overrides={"rally": {"points": False}})  # no setups in drills: nothing moves
    assert R.flight_starts(rallies, np.array([1.0, 3.0, 10.0]), zones, ball, drills).tolist() == [None, None]


def test_a_live_rally_does_not_skip_a_floor_contact_for_free():
    labels = [R.Label("none"), R.Label("bounce", 0)]
    costs = S.costs_from(np.array([KIND_TYPE["floor"]]), np.array([0.9]))[0, [0, 2]]  # none in play, bounce
    w = _weights(labels, costs, 0.3)[0]
    free = _weights(labels, costs * [0, 1], 0.3)[0]
    third = 1 + (R.FLY[(1, 3)] - 1) * R.CLOCK  # B's shot in flight: a floor contact on A's side is its bounce
    assert costs[0] > 0 and np.isclose(free[third, 0, 1:].max() - w[third, 0, 1:].max(), costs[0])  # passing it costs
    assert np.isclose(w[R.DEAD, 0, R.DEAD], 0.0)  # in dead time it is free (a dribble)
    assert w[third, 1].max() > w[third, 0].max()  # taking it as the bounce beats passing it
    # B1's volley bounces on A's side and A dribbles the ball: the second bounce ends the rally, nothing after it is
    # an event (the rally does not pass the dribble to go on with A2's tap)
    dribble = [(15.0, "floor", (2.0, 2.0), {}), (15.3, "floor", (2.0, 2.0), {}), (15.6, "floor", (2.0, 2.0), {})]
    _, events, rallies = _decode(RALLY[:6] + dribble + [(16.4, "paddle", "A2", {})], _served(10.0))
    assert len(rallies) == 1 and rallies.end_reason.iloc[0] == "double_bounce" and events.t.max() == 15.3


def test_the_two_bounce_rule_and_a_double_bounce_end():
    seq = [(10.0, "paddle", "A1", {}), (11.0, "floor", (2.0, 10.0), {}), (11.9, "floor", (2.2, 11.5), {})]
    _, events, rallies = _decode(seq)
    assert list(events.type) == ["hit", "bounce", "bounce"]
    assert rallies.end_reason.iloc[0] == "double_bounce" and rallies.winner_team.iloc[0] == "A"


def test_a_lost_ball_ends_the_rally_and_the_next_setup_serves_the_next():
    for pause in (30.0, 60.0):  # a long gap is never bridged: going on unseen costs more the longer it lasts
        later = [(t + pause, k, w, e) for t, k, w, e in RALLY[:3]]
        _, _, rallies = _decode(RALLY[:3] + later, _served(10.0, 10.0 + pause))
        assert len(rallies) == 2 and list(rallies.t_start) == [10.0, 10.0 + pause]
        assert list(rallies.end_reason) == ["lost", "lost"]
    # A serves, B returns, the ball bounces on A's side unreturned; A serves again 30 s later: two rallies
    again = [(t + 30.0, k, w, e) for t, k, w, e in RALLY]
    _, events, rallies = _decode(RALLY[:4] + again, _served(10.0, 40.0))
    assert len(rallies) == 2 and rallies.t_end.iloc[0] < 20.0


def test_the_receiver_of_one_rally_is_not_the_next_rallys():
    # A1 serves out; 30 s later B serves (unseen) and A2 returns: A2 is that rally's receiver, not the last one's
    seq = [(10.0, "paddle", "A1", {}), (11.0, "floor", (2.0, 15.0), dict(ground_sigma_m=0.05))]
    seq += [(40.0, "floor", (4.5, 1.0), {}), (40.4, "paddle", "A2", {}), (41.4, "floor", (2.0, 11.0), {})]
    script = _served(10.0) + [(34.0, SET_B, 0.0), (40.05, KITCHEN, 3.0)]
    _, events, rallies = _decode(seq, script)
    assert len(rallies) == 2 and events.loc[events.t == 40.4, "player_id"].tolist() == ["A2"]
    assert rallies.receiver_id.iloc[1] == "A2" and pd.isna(rallies.server_id.iloc[1])  # pandas 3: NaN, not None


def test_two_candidates_of_one_contact_keep_the_surer_one():
    # B2's return seen twice 0.1 s apart (no time for the ball to cross twice): the scorer's surer one is kept
    sure, unsure = dict(p_type=(0.95, 0.03, 0.02)), dict(p_type=(0.6, 0.05, 0.35))
    twice = RALLY[:2] + [(11.4, "paddle", "B2", sure), (11.5, "paddle", "B2", unsure)] + RALLY[3:]
    events = _decode(twice)[1]
    assert events.loc[events.t.between(11.3, 11.6), "t"].tolist() == [11.4]
    swapped = RALLY[:2] + [(11.4, "paddle", "B2", unsure), (11.5, "paddle", "B2", sure)] + RALLY[3:]
    assert _decode(swapped)[1].loc[lambda e: e.t.between(11.3, 11.6), "t"].tolist() == [11.5]


def test_an_uncertain_line_call_is_in_and_a_clear_one_ends_the_rally():
    long = dict(ground_sigma_m=0.05)
    seq = RALLY[:2] + [(11.4, "paddle", "B2", {}), (12.4, "floor", (2.5, -0.03), long), (12.8, "paddle", "A2", {})]
    _, events, rallies = _decode(seq)  # 3 cm out at sigma 5 cm: in, the rally goes on to A2
    assert len(rallies) == 1 and rallies.t_end.iloc[0] == 12.8
    seq[3] = (12.4, "floor", (2.5, -1.0), long)  # 1 m out: the rally ends there, B wins
    _, events, rallies = _decode(seq[:4])
    assert rallies.end_reason.iloc[0] == "out" and rallies.winner_team.iloc[0] == "A"


def test_decoded_numbers_the_shots_of_each_rally():
    seq = RALLY + [(t + 30.0, k, w, e) for t, k, w, e in RALLY]
    contacts = _contacts(seq)
    hits = contacts[contacts.kind == "paddle"]
    frame = pd.DataFrame(
        dict(shot_id=range(1, len(hits) + 1), frame=hits.frame, t=hits.t, player_id=hits.player_id, rally_id=0, idx=0)
    )
    players = _players(_served(10.0, 40.0), contacts.t.max())
    events, shots, rallies = R.decoded(
        contacts, conform(None, "events"), conform(frame, "shots"), players, load_config()
    )
    assert len(rallies) == 2 and list(shots.rally_id) == [1] * 4 + [2] * 4
    assert list(shots.idx) == [1, 2, 3, 4] * 2 and list(shots.shot_id) == list(range(1, 9))
    assert np.isin(shots.frame, events.loc[events.type == "hit", "frame"]).all()


MID = [  # the serve and the return were not seen: the stream starts mid-rally with a volley, all four at the kitchen
    (10.0, "paddle", "B2", {}),
    (10.5, "paddle", "A2", {}),
    (11.3, "floor", (2.5, 11.0), {}),
    (11.7, "paddle", "B1", {}),
    (12.5, "floor", (2.0, 2.5), {}),
    (12.9, "paddle", "A1", {}),
    (13.4, "paddle", "B2", {}),
]


def _mid(seq, first: float, cfg=None, ball=None, stream=None):
    contacts = _contacts(seq)
    players = _players([(first, KITCHEN, 3.0)], contacts.t.max())
    players = players[players.t >= first]  # the clip (or the footage after an insert) opens at `first`
    return R.decode_events(contacts, conform(None, "events"), players, cfg or load_config(), ball, stream)


def test_a_rally_under_way_at_an_opening_and_in_drills_needs_no_serve():
    events, rallies = _mid(MID, first=9.5)  # the clip opens 0.5 s before: a rally under way, no server
    assert len(events) == len(MID) and len(rallies) == 1 and rallies.server_id.isna().all()
    events, rallies = _mid(MID, first=0.0)  # 10 s of footage before it without a setup: no rally (no pickup)
    assert events.empty and rallies.empty
    drills = load_config()
    drills.rally.points = False  # no serves to segment by (D4): a rally may start anywhere for one unit
    events, rallies = _mid(MID, first=0.0, cfg=drills)
    assert len(events) == len(MID) and len(rallies) == 1
    # the scorer less sure the ball is in play: the same events, less sure; surer, surer
    slow = _mid([(t, k, w, dict(e, p_play=0.75)) for t, k, w, e in MID], 9.5)[0]
    fast = _mid([(t, k, w, dict(e, p_play=0.97)) for t, k, w, e in MID], 9.5)[0]
    assert slow.conf.mean() < _mid(MID, 9.5)[0].conf.mean() < fast.conf.mean()


def test_a_ball_unseen_mid_rally_goes_on_and_a_later_setup_serves_a_new_rally():
    # A serves, B returns; the ball is unseen for 3 s, then lands on A's side and the rally goes on: one rally
    later = [(14.4, "floor", (2.5, 2.0), {}), (14.8, "paddle", "A2", {}), (15.5, "paddle", "B1", {})]
    _, events, rallies = _decode(RALLY[:3] + later + [(16.3, "floor", (3.0, -1.5), {})])
    assert len(events) == 7 and list(rallies.t_start) == [10.0] and rallies.end_reason.iloc[0] == "out"
    # 10 s after the return the players set up again and A1 serves: a new rally, not the lost one going on
    late = [(21.4, "paddle", "A1", {}), (22.2, "floor", (2.0, 10.0), {})]
    _, events, rallies = _decode(RALLY[:3] + late, _served(10.0, 21.4))
    assert list(rallies.t_start) == [10.0, 21.4] and list(rallies.t_end) == [11.4, 22.2]
    assert list(rallies.server_id) == ["A1", "A1"] and list(rallies.end_reason) == ["lost", "lost"]


def test_play_without_a_setup_after_a_long_dead_stretch_is_no_rally():
    # a rally ends out; 40 s later a ball in the hand, a floor contact, then contacts like play with nobody set: no
    # rally opens (only a serve the players set up, or an opening, does)
    play = [(6.0, "paddle", "A2", {}), (6.8, "floor", (2.5, 11.0), {}), (7.2, "paddle", "B1", {})]
    play += [(8.0, "floor", (2.0, 2.5), {}), (8.4, "paddle", "A1", {})]
    later = [(t + 40.0, k, w, e) for t, k, w, e in [(5.0, "hand", None, {}), (5.1, "floor", (2.0, 3.0), {})] + play]
    _, events, rallies = _decode(RALLY + later, _served(10.0))
    assert len(rallies) == 1 and rallies.t_end.iloc[0] == 14.3 and rallies.end_reason.iloc[0] == "out"
    assert events.t.max() == 14.3, "an event outside every rally"


def test_a_floor_candidate_is_never_a_hit():
    # B2's return typed floor by the 2-D layer (its nearest player B2): a hit needs a fitted contact point and a shot,
    # so it is not retyped a hit, whatever the rules would prefer (SPEC 5.6)
    seq = RALLY[:2] + [(11.4, "floor", (4.5, 13.0), {})] + RALLY[3:]
    contacts = _contacts(seq)
    contacts.loc[2, "player_id"] = "B2"
    players = _players(_served(10.0), contacts.t.max())
    events, _ = R.decode_events(contacts, conform(None, "events"), players, load_config())
    assert not ((events.t == 11.4) & (events.type == "hit")).any()


def test_a_paddle_candidate_in_a_hand_where_the_serve_must_bounce_is_the_bounce():
    # typed paddle for B2 when the serve bounces, the scorer reads it as no paddle: not B2's hit (it would volley the
    # serve) but the bounce the return needs, placed on the floor at its ground point
    held = dict(p_type=(0.2, 0.7, 0.1), ground_m=[2.0, 10.0], ground_sigma_m=0.05)  # the scorer: unlikely a paddle
    events = _decode(RALLY[:1] + [(11.0, "paddle", "B2", held)] + RALLY[2:])[1]
    assert list(events.type) == ["hit", "bounce", "hit", "bounce", "hit", "hit", "bounce"]
    assert (events.x.iloc[1], events.y.iloc[1], events.z.iloc[1]) == (2.0, 10.0, 0.0)
    # without the pose too: B2 cannot hit at 11.0 and again at 11.4 (no time for the ball to cross twice), so the
    # alternation retypes the first a bounce (F-v2-42: a floor contact typed hit next to the same side's true hit)
    plain = dict(ground_m=[2.0, 10.0], ground_sigma_m=0.05)
    events = _decode(RALLY[:1] + [(11.0, "paddle", "B2", plain)] + RALLY[2:])[1]
    assert events.loc[events.t.isin([11.0, 11.4]), "type"].tolist() == ["bounce", "hit"]
    # where a hit fits, a paddle candidate with a ground point stays a hit
    grounded = [(t, k, w, dict(e, ground_m=[2.0, 3.0]) if k == "paddle" else e) for t, k, w, e in RALLY]
    assert list(_decode(grounded)[1].type) == ["hit", "bounce", "hit", "bounce", "hit", "hit", "bounce"]


def test_missing_serve_first_exchange_after_formation_opens_its_point_once():
    # The formation breaks before the first ball observation, leaving only the exchange at the kitchen.
    seq = [(t + 3, k, p, ev) for t, k, p, ev in MID]
    _, events, rallies = _decode(seq, _served(10.0))
    assert len(rallies) == 1 and rallies.t_start.iloc[0] == seq[0][0]
    assert rallies.server_id.isna().all()
    assert list(events.t) == [r[0] for r in seq]


def test_recovered_exchange_needs_a_setup_and_cannot_reopen_after_ending():
    seq = [(t + 3, k, p, ev) for t, k, p, ev in MID]
    later = [(t + 20, k, p, ev) for t, k, p, ev in MID]
    no_setup = [(0.0, KITCHEN, 3.0)]
    assert _decode(seq, no_setup)[2].empty
    _, events, rallies = _decode(seq + [(17.0, "floor", (3, -1.6), {})] + later, _served(10.0))
    assert len(rallies) == 1 and rallies.t_start.iloc[0] == seq[0][0]
    assert events.t.max() < later[0][0]


def test_observed_second_serve_splits_the_point_at_contact():
    # Opponents can take up a formation before the previous exchange ends.
    second = [(t + 7, k, p, ev) for t, k, p, ev in RALLY]
    script = [(0, SET, 0.0), (10.05, KITCHEN, 3.0), (14.1, SET, 0.0), (17.05, KITCHEN, 3.0)]
    seq = RALLY[:6] + [(14.3, "paddle", "A2", {}), (15.0, "paddle", "B1", {})] + second
    _, events, rallies = _decode(seq, script)
    assert list(rallies.t_start) == [10.0, 17.0]
    assert rallies.t_end.iloc[0] == 15.0 and events.t.is_unique
    for landing in ((2.0, 11.0), (2.0, 15.0)):
        clear = dict(p_type=(0.01, 0.97, 0.02))  # a clear landing, in or out (a fault is rare: it needs evidence)
        unreturned = seq[: -len(second)] + [second[0], (17.8, "floor", landing, clear)]
        _, _, points = _decode(unreturned, script)
        assert points.t_start.tolist() == [10.0, 17.0] and points.t_end.tolist() == [15.0, 17.8]


def test_unused_formation_does_not_open_an_exchange_after_a_long_dead_stretch():
    seq = [(t + 40, k, p, ev) for t, k, p, ev in MID]
    _, events, rallies = _decode(seq, _served(10.0))
    assert rallies.empty and events.empty


def test_receiver_taps_after_an_unused_setup_are_not_an_exchange():
    for kind, location in (("paddle", "B2"), ("floor", (2.0, 11.0))):
        sequence = [(t, kind, location, {}) for t in (13.0, 13.2)]
        _, events, rallies = _decode(sequence, _served(10.0))
        assert events.empty and rallies.empty


def test_weights_take_the_likeliest_way_into_a_cell_and_the_constants_enter_linearly():
    cfg, labels = load_config(), [R.Label("none"), R.Label("hit", 0, "A1")]
    step = R.transitions(labels, 0.7, cfg)  # time for two crossings
    assert step.coef.shape == (len(step.cell), 4) and len(step.why) == len(step.cell)
    w1, first = R.weights(step, THETA, np.zeros(2))
    w2, _ = R.weights(step, THETA + [0.5, 0.0, 0.0, 0.0], np.zeros(2))
    third = 1 + (R.FLY[(0, 3)] - 1) * R.CLOCK  # A's shot in flight: A again needs B's shot missed in between
    assert np.isclose(w1[third, 1].max() - w2[third, 1].max(), 0.5)  # one missed contact: its cost once
    assert np.all(np.diff(step.cell[first]) > 0)  # one entry per cell, in cell order
    values = step.base - step.coef @ THETA
    for k in first[:50]:  # the entry kept is the likeliest of its cell
        assert values[k] >= values[step.cell == step.cell[k]].max() - 1e-9
    # none in dead time is the reference: free, unless the label is forbidden
    assert (
        w1[R.DEAD, 0, R.DEAD] == 0.0
        and R.weights(step, THETA, np.array([np.inf, 0.0]))[0][R.DEAD, 0, R.DEAD] == -np.inf
    )


def test_the_decoders_own_serve_that_crossed_and_landed_opens_the_point():
    # A ball in A1's hand just before the serve (no fresh start) and a weak return: the old confirmation fails at the
    # serve, while A2's deep third shot in the still-held formation passes it. The serve crossed and landed: it opens.
    seq = [(9.8, "none", "A1", {}), (10.0, "paddle", "A1", {}), (10.8, "floor", (2.0, 11.5), {}),
           (11.3, "paddle", "B1", {"p_type": (0.1, 0.2, 0.7)}), (12.0, "floor", (2.5, 2.0), {}),
           (12.4, "paddle", "A2", {}), (13.1, "floor", (2.0, 11.0), {}), (13.5, "paddle", "B2", {}),
           (14.3, "floor", (3.0, -1.5), {})]  # fmt: skip
    _, events, rallies = _decode(seq, [(6.0, SET, 0.0), (13.5, KITCHEN, 3.0)])
    assert len(rallies) == 1 and rallies.t_start.iloc[0] == 10.0 and rallies.server_id.iloc[0] == "A1"


def test_the_decoders_own_serve_is_not_replaced_by_a_later_serve_in_its_formation():
    # M5 a1: A1's serve (an unsure emission) opened the point; the serving team's third shot from behind its baseline,
    # in the same formation, with its landing and a return, looks like a serve too but does not replace it
    hit = lambda side, who, start=0: R.Label("hit", side, who, start=start)  # noqa: E731
    land = R.Label("bounce", 1, deep=True, ground_half=1)
    cands = [([R.Label("none"), hit(0, "A1", P.SERVE)], np.array([0.0, 0.5])),
             ([R.Label("none"), land], np.array([0.0, -1.0])),
             ([R.Label("none"), hit(0, "A2", P.SERVE)], np.array([0.0, -2.0])),
             ([R.Label("none"), land], np.array([0.0, -1.0])),
             ([R.Label("none"), hit(1, "B1")], np.array([0.0, -2.0]))]  # fmt: skip
    times = np.array([10.0, 11.0, 12.2, 13.0, 13.4])
    path = [R.FLY[(0, 1)], R.BNC[(1, 1)], R.FLY[(0, 3)], R.BNC[(1, 3)], R.FLY[(1, 3)]]
    starts, _ = R.point_anchors(cands, times, np.zeros(5, dtype=int), [P.Setup(8.0, 12.5, "A", 0)], [1] * 5, path,
                                [None] * 5, load_config())  # fmt: skip
    assert list(starts) == [0]


def test_a_serves_own_end_costs_the_serve_fault_constant_and_nothing_else_does():
    # M5 Answer 48: a serve that lands out (or ends its rally before its bounce) pays F, not the start constant S
    cfg = load_config()
    labels, costs = [R.Label("none"), R.Label("bounce", R.OUT)], np.array([0.0, -1.0])
    step = R.transitions(labels, 0.5, cfg)
    served = 1 + (R.FLY[(0, 1)] - 1) * R.CLOCK  # the near serve in flight, clock 0
    theta = np.array([1.0, 2.0, 1.0, 2.0])
    base = R.weights(step, theta, costs)[0]
    fault = R.weights(step, theta + [0, 0, 0, 3.0], costs)[0]
    start = R.weights(step, theta + [0, 3.0, 0, 0], costs)[0]
    assert np.isclose(base[served, 1, R.DEAD] - fault[served, 1, R.DEAD], 3.0)  # the serve out: F
    assert np.isclose(base[served, 1, R.DEAD], start[served, 1, R.DEAD])  # S does not price it
    assert np.isclose(base[served, 0, R.DEAD] - fault[served, 0, R.DEAD], 3.0)  # its rally lost before the bounce: F
    own = R.transitions([R.Label("none"), R.Label("bounce", 0)], 0.5, cfg)  # the serve bounces on the server's side
    base_own, fault_own = (R.weights(own, th, costs)[0] for th in (theta, theta + [0, 0, 0, 3.0]))
    assert np.isclose(base_own[served, 1, R.DEAD] - fault_own[served, 1, R.DEAD], 3.0)
    rally = 1 + (R.FLY[(0, 3)] - 1) * R.CLOCK  # a third shot in flight: its out ball pays neither
    assert np.isclose(base[rally, 1, R.DEAD], fault[rally, 1, R.DEAD])
