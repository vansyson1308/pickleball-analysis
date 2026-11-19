"""The rally decoder (SPEC 5.6 v2.11): the rules of pickleball as a sequence model over the contact candidates."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from pickleball_analysis import load_config
from pickleball_analysis.events import rally_decode as R
from pickleball_analysis.io.tables import TABLE_SCHEMAS, conform
from pickleball_analysis.types import Box, FrameDetections

FPS = 60.0
# near pair A, far pair B, standing: A1 set to serve behind his baseline, B2 set deep on the diagonal to receive
PLACES = {"A1": (1.5, -0.5), "A2": (4.5, 4.0), "B1": (1.5, 13.9), "B2": (4.5, 12.0)}
KITCHEN = {"A1": (1.5, 4.0), "A2": (4.5, 4.0), "B1": (1.5, 9.4), "B2": (4.5, 9.4)}  # all four at the kitchen lines


def _players(frames, places=PLACES, speed=0.0) -> pd.DataFrame:
    rows = [
        dict(frame=f, t=f / FPS, player_id=p, team=p[0], x=xy[0], y=xy[1], speed=speed)
        for f in frames
        for p, xy in places.items()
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
    # the same rally served from the kitchen line: a dearer start (fewer formation votes), still the only rally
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


def _seen(t0, t1, px_per_s, height=200.0):
    """Detected ball rows at 60 fps moving `px_per_s` pixels per second along u, and a detection stream with one person
    box `height` pixels tall at the ball."""
    frames = np.arange(int(round(t0 * FPS)), int(round(t1 * FPS)))
    t = frames / FPS
    ball = pd.DataFrame(dict(frame=frames, t=t, u=100.0 + px_per_s * (t - t0), v=300.0, source="det"))
    stream = [
        FrameDetections(int(f), float(f / FPS), None, [Box(u - 20.0, 300.0, u + 20.0, 300.0 + height, 0.9)], [], [])
        for f, u in zip(frames, ball.u, strict=True)
    ]
    return ball, stream


def test_liveness_reads_the_ball_image_speed_in_person_heights():
    cfg = load_config()
    fast, slow = _seen(0.0, 5.0, 800.0), _seen(20.0, 25.0, 100.0)  # 4 and 0.5 heights per second
    ball, stream = pd.concat([fast[0], slow[0]]), fast[1] + slow[1]
    assert R.liveness(ball, stream, np.array([2.0, 22.0, 40.0]), cfg).tolist() == [1, -1, 0]  # play, handling, unseen
    assert R.liveness(None, None, np.array([1.0]), cfg).tolist() == [0]
    # depth-free: the same motion seen twice as large (a nearer player) reads the same
    near = _seen(0.0, 5.0, 1600.0, height=400.0)
    assert R.liveness(near[0], near[1], np.array([2.0]), cfg).tolist() == [1]
    middle = _seen(0.0, 5.0, 300.0)  # 1.5 heights per second: between handling and play, no evidence
    assert R.liveness(middle[0], middle[1], np.array([2.0]), cfg).tolist() == [0]


def test_liveness_without_what_it_reads_is_no_evidence():
    cfg = load_config()
    ball, stream = _seen(0.0, 5.0, 800.0)
    times = np.array([2.0])
    assert R.liveness(ball, None, times, cfg).tolist() == [0]  # no detection stream
    assert R.liveness(ball.assign(source="interp"), stream, times, cfg).tolist() == [0]  # no detected ball
    empty = [FrameDetections(fd.frame, fd.t, None, [], [], []) for fd in stream]  # no person box to scale by
    assert R.liveness(ball, empty, times, cfg).tolist() == [0]


MID = [  # the serve and the return were not seen: the stream starts mid-rally with a volley, all four at the kitchen
    (10.0, "paddle", "B2", {}),
    (10.5, "paddle", "A2", {}),
    (11.3, "floor", (2.5, 11.0), {}),
    (11.7, "paddle", "B1", {}),
    (12.5, "floor", (2.0, 2.5), {}),
    (12.9, "paddle", "A1", {}),
    (13.4, "paddle", "B2", {}),
]


def _mid(seq, ball=None, stream=None):
    contacts = _contacts(seq)
    players = _players(contacts.frame, KITCHEN, speed=3.0)
    return R.decode_events(contacts, conform(None, "events"), players, load_config(), ball, stream)


def test_a_rally_first_seen_after_its_serve_is_picked_up_without_a_server():
    events, rallies = _mid(MID)
    # no serve fits (a serve is not volleyed), the rules hold all along after it: worth the start and two misses
    assert len(events) == len(MID) and len(rallies) == 1
    assert rallies.t_start.iloc[0] == 10.0 and rallies.server_id.isna().all()
    events, rallies = _mid(MID[:3])  # three contacts are not: an unseen serve and return cost more than they explain
    assert events.empty and rallies.empty
    # the ball moving like handling around them costs being live: the same events, less sure; like play, surer
    slow, fast = _mid(MID, *_seen(9.0, 14.0, 100.0))[0], _mid(MID, *_seen(9.0, 14.0, 800.0))[0]
    plain = _mid(MID)[0]
    assert slow.conf.mean() < plain.conf.mean() < fast.conf.mean()


def test_serve_votes_read_the_formation():
    cfg = load_config()
    window = _players(range(540, 601))
    assert R.serve_votes(window, "A1", cfg) == 3  # behind his line, standing; B2 standing deep on the diagonal
    assert R.serve_votes(_players(range(540, 601), KITCHEN), "A1", cfg) == -1  # at the kitchen; nobody set to receive
    assert R.serve_votes(_players(range(540, 601), speed=3.0), "A1", cfg) == -1  # everybody running
    assert R.serve_votes(window[window.player_id != "B2"], "A1", cfg) == 2  # the receiver unseen: no vote against
    assert R.serve_votes(window, "X9", cfg) == 0  # the hitter unseen: no evidence


def test_a_ball_unseen_mid_rally_goes_on_and_a_long_gap_starts_a_new_rally():
    # A serves, B returns; the ball is unseen for 3 s, then lands on A's side and the rally goes on: one rally
    later = [(14.4, "floor", (2.5, 2.0), {}), (14.8, "paddle", "A2", {}), (15.5, "paddle", "B2", {})]
    _, events, rallies = _decode(RALLY[:3] + later + [(16.3, "floor", (3.0, -1.5), {})])
    assert len(events) == 7 and list(rallies.t_start) == [10.0] and rallies.end_reason.iloc[0] == "out"
    # 4.6 s after the return (beyond lost_ball_s + min_dead_s) A2 serves: a new rally, not the lost one going on
    late = [(16.0, "paddle", "A2", {}), (16.8, "floor", (2.0, 10.0), {})]
    _, events, rallies = _decode(RALLY[:3] + late)
    assert list(rallies.t_start) == [10.0, 16.0] and list(rallies.t_end) == [11.4, 16.8]
    assert list(rallies.server_id) == ["A1", "A2"] and list(rallies.end_reason) == ["lost", "lost"]


def test_a_long_dead_stretch_never_resumes_a_rally():
    # a rally ends out; 40 s later a ball in the hand, a floor contact 0.1 s after it, then play seen mid-rally: the old
    # rally stays closed (QC review: the last dead-clock step also stands for long dead and is never recent)
    play = [(6.0, "paddle", "A2", {}), (6.8, "floor", (2.5, 11.0), {}), (7.2, "paddle", "B1", {})]
    play += [(8.0, "floor", (2.0, 2.5), {}), (8.4, "paddle", "A1", {})]
    later = [(t + 40.0, k, w, e) for t, k, w, e in [(5.0, "hand", None, {}), (5.1, "floor", (2.0, 3.0), {})] + play]
    _, events, rallies = _decode(RALLY + later)
    assert rallies.t_start.iloc[0] == 10.0 and rallies.t_end.iloc[0] == 14.3 and rallies.end_reason.iloc[0] == "out"
    inside = sum(int(events.t.between(r.t_start, r.t_end).sum()) for r in rallies.itertuples())
    assert inside == len(events), "an event outside every rally"


def test_a_resumed_rally_is_the_same_rally():
    hit = [R.Label("hit", s, p) for s, p in ((0, "A1"), (1, "B1"), (0, "A2"))]
    labels = [hit[0], R.Label("bounce", 1), hit[1], R.Label("bounce", 1), hit[2]]
    path = [R.FLY[(0, 1)], R.BNC[(1, 1)], R.FLY[(1, 2)], R.DEAD, R.FLY[(0, 3)]]
    why = [None, None, None, "net", "resume"]  # a misread end at 13.0 s; A2 plays on at 13.5 s
    rallies = R.rallies_from_path(np.array([10.0, 11.0, 11.4, 13.0, 13.5]), labels, path, why, lambda side, t: "A")
    assert len(rallies) == 1 and (rallies.t_start.iloc[0], rallies.t_end.iloc[0]) == (10.0, 13.5)
    assert rallies.n_shots.iloc[0] == 3 and rallies.server_id.iloc[0] == "A1"


def test_a_misread_end_is_resumed_within_min_dead_s():
    # after A1's shot two floor contacts on his own side (the ball did not cross: a net end), then A2 and B1 play on
    # within min_dead_s: that end was misread, the rally resumes and stays one rally
    tail = [(13.25, "floor", (2.0, 2.5), {}), (13.6, "floor", (2.0, 2.5), {})]
    events, rallies = _mid(MID[:6] + tail + [(13.95, "paddle", "A2", {}), (14.3, "paddle", "B1", {})])
    assert len(rallies) == 1 and (rallies.t_start.iloc[0], rallies.t_end.iloc[0]) == (10.0, 14.3)
    assert list(events.t[-4:]) == [13.25, 13.6, 13.95, 14.3]  # both floor contacts kept (not dropped to stay live)


def test_a_tap_in_the_formation_is_dead_time():
    # the server taps the ball on his paddle, set in the formation, before he serves: not shots of a rally
    taps = [(8.0, "paddle", "A1", {}), (8.4, "paddle", "A1", {}), (8.8, "paddle", "A1", {})]
    _, events, rallies = _decode(taps + RALLY)
    assert len(rallies) == 1 and rallies.t_start.iloc[0] == 10.0 and events.t.min() == 10.0


def test_a_floor_candidate_is_never_a_hit():
    # B1's return typed floor by the 2-D layer (its nearest player B1): a hit needs a fitted contact point and a shot,
    # so it is not retyped a hit, whatever the rules would prefer (SPEC 5.6)
    seq = RALLY[:2] + [(11.4, "floor", (1.5, 13.0), {})] + RALLY[3:]
    contacts = _contacts(seq)
    contacts.loc[2, "player_id"] = "B1"
    events, _ = R.decode_events(contacts, conform(None, "events"), _players(contacts.frame), load_config())
    assert not ((events.t == 11.4) & (events.type == "hit")).any()


def test_a_paddle_candidate_in_a_hand_where_the_serve_must_bounce_is_the_bounce():
    # typed paddle for B1 when the serve bounces, the pose puts the ball in a hand: not B1's hit (it would volley the
    # serve) but the bounce the return needs, placed on the floor at its ground point
    held = dict(pose_wrist_fl=0.4, pose_wrist_speed=2.0, ground_m=[2.0, 10.0], ground_sigma_m=0.05)
    events = _decode(RALLY[:1] + [(11.0, "paddle", "B1", held)] + RALLY[2:])[1]
    assert list(events.type) == ["hit", "bounce", "hit", "bounce", "hit", "hit", "bounce"]
    assert (events.x.iloc[1], events.y.iloc[1], events.z.iloc[1]) == (2.0, 10.0, 0.0)
    # without the pose against the hit the 2-D type stands (a prior the rules do not overturn for one broken rule)
    plain = dict(ground_m=[2.0, 10.0], ground_sigma_m=0.05)
    events = _decode(RALLY[:1] + [(11.0, "paddle", "B1", plain)] + RALLY[2:])[1]
    assert events.loc[events.t == 11.0, "type"].tolist() == ["hit"]
    # where a hit fits, a paddle candidate with a ground point stays a hit
    grounded = [(t, k, w, dict(e, ground_m=[2.0, 3.0]) if k == "paddle" else e) for t, k, w, e in RALLY]
    assert list(_decode(grounded)[1].type) == ["hit", "bounce", "hit", "bounce", "hit", "hit", "bounce"]
