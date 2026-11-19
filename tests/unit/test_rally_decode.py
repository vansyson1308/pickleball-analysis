"""The rally decoder (SPEC 5.6 v2.10): the rules of pickleball as a sequence model over the contact candidates."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from pickleball_analysis import load_config
from pickleball_analysis.events import rally_decode as R
from pickleball_analysis.io.tables import TABLE_SCHEMAS, conform

FPS = 60.0
PLACES = {"A1": (1.5, -0.5), "A2": (4.5, 4.0), "B1": (1.5, 13.9), "B2": (4.5, 9.4)}  # near pair A, far pair B


def _players(frames) -> pd.DataFrame:
    rows = [
        dict(frame=f, t=f / FPS, player_id=p, team=p[0], x=xy[0], y=xy[1]) for f in frames for p, xy in PLACES.items()
    ]
    return pd.DataFrame(rows)


def _contacts(seq) -> pd.DataFrame:
    """seq: (t, kind, player or ground (x, y), extra evidence)."""
    rows = []
    for i, (t, kind, who, extra) in enumerate(seq):
        ev = dict(extra)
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
                conf=0.5,
                player_id=who if kind == "paddle" else None,
                evidence=json.dumps(ev),
            )
        )
    return conform(pd.DataFrame(rows), "contacts")


def _decode(seq):
    contacts = _contacts(seq)
    events, rallies = R.decode_events(contacts, conform(None, "events"), _players(contacts.frame), load_config())
    return contacts, events, rallies


RALLY = [  # serve A1 -> bounce far -> return B1 -> bounce near -> third A2 -> volley B2 -> lands out near
    (10.0, "paddle", "A1", {}),
    (11.0, "floor", (2.0, 10.0), {}),
    (11.4, "paddle", "B1", {}),
    (12.4, "floor", (2.5, 2.0), {}),
    (12.8, "paddle", "A2", {}),
    (13.5, "paddle", "B2", {}),
    (14.3, "floor", (3.0, -1.5), {}),
]


def test_a_clean_rally_keeps_every_event_and_ends_out():
    _, events, rallies = _decode(RALLY)
    assert list(events.type) == ["hit", "bounce", "hit", "bounce", "hit", "hit", "bounce"]
    assert list(events.loc[events.type == "hit", "player_id"]) == ["A1", "B1", "A2", "B2"]
    assert len(rallies) == 1 and list(rallies.columns) == list(TABLE_SCHEMAS["rallies"])
    r = rallies.iloc[0]
    assert (r.t_start, r.t_end, r.server_id, r.receiver_id, r.n_shots) == (10.0, 14.3, "A1", "B1", 4)
    assert r.end_reason == "out" and r.winner_team == "A"  # B2's volley landed out on A's side
    assert events.conf.between(0, 1).all() and events.conf.min() > 0.5


def test_dead_time_emits_nothing():
    # before the serve: a ball in A1's hand (at the wrist, no swing) and its drop bounce; after the rally: dribbles
    held = dict(pose_player="A1", pose_wrist_fl=0.4, pose_beyond_fl=0.3, pose_wrist_speed=2.0)
    pre = [(8.0, "paddle", "A1", held), (8.6, "floor", (1.5, 0.3), {}), (9.3, "paddle", "A1", held)]
    post = [(20.0, "floor", (2.0, 3.0), {}), (20.6, "floor", (2.1, 3.1), {})]
    contacts, events, rallies = _decode(pre + RALLY + post)
    assert len(rallies) == 1 and rallies.t_start.iloc[0] == 10.0 and rallies.t_end.iloc[0] == 14.3
    assert events.t.between(10.0, 14.3).all(), "a dead-time candidate became an event"


def test_the_two_bounce_rule_and_a_double_bounce_end():
    # the return volleyed before the serve bounced is not allowed for free: with the serve's bounce the rally stands
    seq = [(10.0, "paddle", "A1", {}), (11.0, "floor", (2.0, 10.0), {}), (11.9, "floor", (2.2, 11.5), {})]
    _, events, rallies = _decode(seq)
    assert list(events.type) == ["hit", "bounce", "bounce"]
    assert rallies.end_reason.iloc[0] == "double_bounce" and rallies.winner_team.iloc[0] == "A"


def test_a_lost_ball_ends_the_rally_and_a_new_serve_starts_the_next():
    for pause in (30.0, 60.0):  # a long gap is never bridged: going on unseen costs more the longer it lasts
        later = [(t + pause, k, w, e) for t, k, w, e in RALLY[:3]]
        _, _, rallies = _decode(RALLY[:3] + later)
        assert len(rallies) == 2 and list(rallies.t_start) == [10.0, 10.0 + pause]
        assert list(rallies.end_reason) == ["lost", "lost"]
    # A serves, B returns, the ball bounces on A's side unreturned; A serves again 30 s later: two rallies
    first = RALLY[:4]
    again = [(t + 30.0, k, w, e) for t, k, w, e in RALLY]
    _, events, rallies = _decode(first + again)
    assert len(rallies) == 2 and rallies.t_end.iloc[0] < 20.0


def test_shot_counts_agree_with_the_events_and_the_serve_position():
    contacts, events, rallies = _decode(RALLY)
    assert rallies.n_shots.iloc[0] == (events.type == "hit").sum() == 4
    # the same rally served from the kitchen line: one broken rule more, but still the only rally the stream supports
    near = [(10.0, "paddle", "A2", {})] + RALLY[1:]
    _, events, rallies = _decode(near)
    assert len(rallies) == 1 and rallies.server_id.iloc[0] == "A2"


def test_an_uncertain_line_call_is_in_and_a_clear_one_ends_the_rally():
    long = dict(ground_sigma_m=0.05)
    seq = RALLY[:2] + [(11.4, "paddle", "B1", {}), (12.4, "floor", (2.5, -0.03), long), (12.8, "paddle", "A2", {})]
    _, events, rallies = _decode(seq)  # 3 cm out at sigma 5 cm: in, the rally goes on to A2
    assert len(rallies) == 1 and rallies.t_end.iloc[0] == 12.8
    seq[3] = (12.4, "floor", (2.5, -1.0), long)  # 1 m out: the rally ends there, B wins
    _, events, rallies = _decode(seq[:4])
    assert rallies.end_reason.iloc[0] == "out" and rallies.winner_team.iloc[0] == "A"


def test_hit_votes_follow_the_pose():
    cfg = load_config()
    assert R.hit_votes({}, cfg) == 1
    assert R.hit_votes(dict(pose_wrist_fl=0.4, pose_wrist_speed=2.0), cfg) == -1  # in the hand
    assert R.hit_votes(dict(pose_wrist_fl=0.4, pose_wrist_speed=25.0), cfg) == 1  # a swing at the ball
    assert R.hit_votes(dict(pose_wrist_fl=1.5, pose_wrist_speed=2.0), cfg) == 1  # a paddle length away


def test_decoded_numbers_the_shots_of_each_rally():
    contacts = _contacts(RALLY + [(t + 30.0, k, w, e) for t, k, w, e in RALLY])
    hits = contacts[contacts.kind == "paddle"]
    shots = conform(
        pd.DataFrame(
            dict(
                shot_id=range(1, len(hits) + 1), frame=hits.frame, t=hits.t, player_id=hits.player_id, rally_id=0, idx=0
            )
        ),
        "shots",
    )
    events, shots, rallies = R.decoded(
        contacts, conform(None, "events"), shots, _players(contacts.frame), load_config()
    )
    assert len(rallies) == 2 and list(shots.rally_id) == [1] * 4 + [2] * 4
    assert list(shots.idx) == [1, 2, 3, 4] * 2 and list(shots.shot_id) == list(range(1, 9))
    assert np.isin(shots.frame, events.loc[events.type == "hit", "frame"]).all()


def _ball(t0, t1, speed):
    """Fitted ball rows at 60 fps moving at `speed` m/s along x."""
    t = np.arange(t0, t1, 1 / FPS)
    return pd.DataFrame(dict(t=t, x=speed * (t - t0), y=3.0, z=1.0))


def test_liveness_reads_the_fitted_ball_speed_around_each_candidate():
    cfg = load_config()
    ball = pd.concat([_ball(0.0, 5.0, 12.0), _ball(20.0, 25.0, 1.0)])
    lively = R.liveness(ball, np.array([2.0, 22.0, 40.0]), cfg)
    assert lively.tolist() == [1, -1, 0]  # play, handling, nothing fitted
    assert R.liveness(None, np.array([1.0]), cfg).tolist() == [0]


def test_play_like_ball_speed_keeps_contacts_without_a_seen_serve_in_a_rally():
    # the serve and the return were not seen: the stream starts mid-rally away from the baseline
    seq = [
        (10.0, "paddle", "B2", {}),
        (10.8, "floor", (2.5, 2.0), {}),
        (11.2, "paddle", "A2", {}),
        (12.0, "floor", (2.5, 11.0), {}),
        (12.4, "paddle", "B1", {}),
    ]
    contacts = _contacts(seq)
    fast = R.decode_events(
        contacts, conform(None, "events"), _players(contacts.frame), load_config(), _ball(9.0, 13.5, 12.0)
    )
    assert len(fast[1]) == 1 and len(fast[0]) == len(seq)  # the fitted ball moves like play: not dead time
    # a slow ball vetoes nothing: the rules alone decide (here they keep it too)
    slow = R.decode_events(
        contacts, conform(None, "events"), _players(contacts.frame), load_config(), _ball(9.0, 13.5, 1.0)
    )
    none = R.decode_events(contacts, conform(None, "events"), _players(contacts.frame), load_config(), None)
    assert slow[0].equals(none[0]) and slow[1].equals(none[1])
