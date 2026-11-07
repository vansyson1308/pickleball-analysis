"""Regression tests for the QC M2 round-5 findings F-M2-24 .. F-M2-28 (builder-owned)."""

from __future__ import annotations

import numpy as np
from test_players_m2_round3 import _moving, _prm, _tracklet

from pickleball_analysis import load_config
from pickleball_analysis.track.candidates import Candidate
from pickleball_analysis.track.roster import Identity, RosterBuilder, link_cost
from pickleball_analysis.track.tracklets import TrackletBuilder

FPS = 30.0


def _owners(idents) -> list[tuple[int, ...]]:
    return sorted(tuple(t.tid for t in idn.tracklets) for idn in idents)


def _near_pair(t1: float = 60.0) -> list:
    return [_tracklet(1, 0.0, _moving(1.5, 2.5, 0.0, t1)), _tracklet(2, 0.0, _moving(4.5, 2.5, 0.0, t1, 1.3))]


def test_f_m2_24_players_drilling_behind_the_baseline_are_players_when_nobody_competes() -> None:
    far = [_tracklet(3, 0.0, _moving(1.5, 14.3, 0.0, 60.0, 0.9)), _tracklet(4, 0.0, _moving(4.5, 14.3, 0.0, 60.0, 1.1))]
    idents = RosterBuilder(_prm()).run([*_near_pair(), *far])
    assert _owners(idents) == [(1,), (2,), (3,), (4,)]


def test_f_m2_24_but_someone_playing_in_the_court_takes_the_slot() -> None:
    """The same far pair behind the baseline, and a third far person playing in the court from 10 s: he is the
    player, the weaker of the two behind the baseline (no court evidence, a competitor exists) is not."""
    far = [_tracklet(3, 0.0, _moving(1.5, 10.9, 0.0, 60.0, 0.9)), _tracklet(4, 0.0, _moving(4.5, 14.3, 0.0, 60.0, 1.1))]
    late = _tracklet(5, 10.0, _moving(4.0, 10.5, 10.0, 60.0, 1.2))
    idents = RosterBuilder(_prm()).run([*_near_pair(), *far, late])
    assert _owners(idents) == [(1,), (2,), (3,), (5,)]


def test_f_m2_26_people_side_by_side_are_not_one_person() -> None:
    """A static coach 0.4 m beside nR for nR's last second: a consistent offset, so not a copy of nR; a noisy copy of
    nR (zero-mean scatter) is."""
    rb = RosterBuilder(_prm())
    rng = np.random.default_rng(0)
    nr = np.tile([[6.6, 3.4]], (60, 1)) + rng.normal(0, 0.03, (60, 2))
    player = _tracklet(1, 0.0, nr)
    coach = _tracklet(2, 0.0, np.tile([[6.6, 3.0]], (90, 1)) + rng.normal(0, 0.03, (90, 2)))
    copy = _tracklet(3, 0.0, np.vstack([nr, nr[-1:].repeat(30, 0)]) + rng.normal(0, 0.08, (90, 2)))
    assert not rb._alongside(coach, player)
    assert rb._alongside(copy, player)


def test_f_m2_27_coach_who_stays_to_watch_gives_up_the_slot() -> None:
    """The coach drills in the right court 0-20 s, then stands 0.4 m outside the sideline to watch; nR plays from
    10 s. The coach's identity ends where he stopped playing; nR holds the slot; the coach's standing part is no one's."""
    drill = _moving(4.5, 2.5, 0.0, 20.0, 1.3)
    walk = np.linspace(drill[-1], (6.5, 3.0), 90)
    stand = np.tile([[6.5, 3.0]], (3600 - 690, 1))
    coach = _tracklet(9, 0.0, np.vstack([drill, walk, stand]))
    nr = _tracklet(2, 10.0, _moving(4.0, 2.0, 10.0, 120.0, 1.2))
    far = [
        _tracklet(3, 0.0, _moving(1.5, 10.9, 0.0, 120.0, 0.9)),
        _tracklet(4, 0.0, _moving(4.5, 10.9, 0.0, 120.0, 1.1)),
    ]
    trs = [_tracklet(1, 0.0, _moving(1.5, 2.5, 0.0, 120.0)), coach, nr, *far]
    idents = RosterBuilder(_prm()).run(trs)
    assert _owners(idents) == [(1,), (2,), (3,), (4,)]


def test_f_m2_28_coasting_track_never_resumes_across_the_net() -> None:
    b = TrackletBuilder(load_config())
    for f in range(30):  # a player walking to the post, near side
        b.update(f, f / FPS, [Candidate(-0.6, 5.0 + 0.04 * f, 0.0, 0.0, 0.9, np.eye(2) * 0.001)])
    for f in range(30, 36):  # he is hidden; someone appears just across the net
        b.update(f, f / FPS, [] if f < 33 else [Candidate(-0.9, 7.0, 0.0, 0.0, 0.9, np.eye(2) * 0.001)])
    for f in range(36, 50):
        b.update(f, f / FPS, [Candidate(-0.9, 7.0, 0.0, 0.0, 0.9, np.eye(2) * 0.001)])
    trs = b.finish()
    assert len(trs) == 2 and all(
        (np.asarray(t.xy)[:, 1] < 6.7056).all() or (np.asarray(t.xy)[:, 1] > 6.7056).all() for t in trs
    )


def test_net_crossing_only_as_a_handover_between_overlapping_tracklets() -> None:
    """Walking round the post, one tracklet hands over to another while both follow him (overlap): the link across the
    net is allowed; the same jump after the first tracklet ended (someone else appearing there) is not."""
    prm = _prm()
    walk = np.c_[np.full(120, -0.75), np.linspace(5.5, 8.0, 120)]
    idn = Identity(0)
    idn.add(_tracklet(1, 0.0, walk[:55]))  # near side (the net is crossed at sample ~58)
    handover = _tracklet(2, 45 / FPS, walk[45:])
    assert link_cost(idn, handover, prm, 1.0) < 1e9
    after = _tracklet(3, 60 / FPS, walk[60:])
    assert link_cost(idn, after, prm, 1.0) >= 1e9
