"""Regression tests for the QC M2 round-4 findings F-M2-19 .. F-M2-23 (builder-owned)."""

from __future__ import annotations

import itertools

import numpy as np
from test_players_m2_round3 import _moving, _prm, _tracklet

from pickleball_analysis.track.roster import Identity, RosterBuilder
from pickleball_analysis.track.tracklets import split_on_appearance_change


def _players(t1: float = 60.0) -> list:
    return [
        _tracklet(1, 0.0, _moving(1.5, 2.5, 0.0, t1)),
        _tracklet(3, 0.0, _moving(1.5, 10.9, 0.0, t1, 0.9)),
        _tracklet(4, 0.0, _moving(4.5, 10.9, 0.0, t1, 1.1)),
    ]


def test_f_m2_20_player_back_after_hiding_next_to_a_bystander_keeps_his_identity() -> None:
    """nR's tracklet ends right next to a static bystander (hidden behind him for 1 s), then nR comes back: the
    bystander never ran alongside nR, so he does not take nR's identity; nR's continuation does."""
    nr = _moving(4.5, 2.5, 0.0, 60.0, 1.3)
    nr[29 * 30 : 30 * 30] = np.linspace(nr[29 * 30], (6.25, 3.0), 30)
    coach = np.tile([[6.6, 3.0]], (1800, 1))
    trs = [*_players(), _tracklet(2, 0.0, nr[: 30 * 30]), _tracklet(5, 0.0, coach), _tracklet(6, 31.0, nr[31 * 30 :])]
    idents = RosterBuilder(_prm()).run(trs)
    owners = sorted(tuple(t.tid for t in idn.tracklets) for idn in idents)
    assert owners == [(1,), (2, 6), (3,), (4,)]


def test_f_m2_21_pacing_coach_never_promoted_when_a_player_takes_a_break() -> None:
    """nR walks off for 37 s; a coach paces 0.5 m outside the sideline all along: his slot is free, but the coach
    has no evidence of play in the court and never gets an identity; nR re-links when he is back."""
    nr = _moving(4.5, 2.5, 0.0, 120.0, 1.3)
    t = np.arange(3600) / 30.0
    coach = np.c_[np.full(3600, -0.5), 3.5 + 2.5 * np.sin(2 * np.pi * t / 20.0)]
    off = np.linspace(nr[1799], (7.6, 3.0), 60)  # walks off past the right sideline (last seen outside)
    back = np.linspace((7.6, 3.0), nr[2970], 30)
    trs = [
        *_players(120.0),
        _tracklet(2, 0.0, np.vstack([nr[:1800], off])),
        _tracklet(5, 0.0, coach),
        _tracklet(6, 97.0, np.vstack([back, nr[2970:]])),
    ]
    idents = RosterBuilder(_prm()).run(trs)
    owners = sorted(tuple(t.tid for t in idn.tracklets) for idn in idents)
    assert owners == [(1,), (2, 6), (3,), (4,)]


def test_f_m2_19_switch_without_descriptors_drops_the_ambiguous_stretch() -> None:
    """A tracklet follows a white player, loses descriptors for 3 s (overlapping someone on the same lane) and comes
    out following a red player: the head (white) and tail (red) are split apart and the 3 s in between, where the
    switch happened, belong to nobody."""
    rng = np.random.default_rng(0)
    white, red = rng.dirichlet(np.ones(16)), rng.dirichlet(np.ones(16))
    xy = np.c_[np.full(300, -0.75), np.linspace(2.0, 11.0, 300)]
    tr = _tracklet(1, 0.0, xy)
    tr.apps = [white] * 100 + [None] * 90 + [red] * 110
    pieces = split_on_appearance_change(tr, 20, 0.45, itertools.count(10), gap_s=0.5)
    assert [(p.frames[0], p.frames[-1]) for p in pieces] == [(0, 99), (190, 299)]


def test_f_m2_25_select_never_merges_two_people_and_keeps_the_one_who_plays_on() -> None:
    """Five identities: nR plays 0-60 s and walks off, a look-alike substitute walks on at 58 s and plays to 120 s.
    Both are on the near side with nL during 58-60 s: the one who plays on from then (the substitute) is kept,
    nR's identity is dropped, nothing is merged."""
    rb = RosterBuilder(_prm())
    look = np.random.default_rng(1).dirichlet(np.ones(16))
    trs = [
        *_players(120.0),
        _tracklet(2, 0.0, _moving(4.5, 2.5, 0.0, 60.0, 1.3), look),
        _tracklet(5, 58.0, _moving(4.0, 2.0, 58.0, 120.0, 1.2), look),
    ]
    for tr in trs:
        idn = Identity(len(rb.idents))
        idn.add(tr)
        rb.idents.append(idn)
    rb._select()
    assert sorted(tuple(t.tid for t in idn.tracklets) for idn in rb.idents) == [(1,), (3,), (4,), (5,)]


def test_f_m2_22_creation_order_does_not_depend_on_box_order() -> None:
    """A coach walking about behind the baseline and two near players start together: whichever tracklet id the
    coach gets (detector box order), the players get the near slots."""
    t = np.arange(1800) / 30.0
    coach = np.c_[3.0 + 2.0 * np.sin(2 * np.pi * t / 12.0), -1.2 + 0.3 * np.sin(2 * np.pi * t / 7.0)]
    for coach_tid in (0, 99):
        trs = [*_players(), _tracklet(2, 0.0, _moving(4.5, 2.5, 0.0, 60.0, 1.3)), _tracklet(coach_tid, 0.0, coach)]
        idents = RosterBuilder(_prm()).run(trs)
        assert sorted(idn.tracklets[0].tid for idn in idents) == [1, 2, 3, 4]
