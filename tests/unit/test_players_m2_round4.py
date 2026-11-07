"""Regression tests for the QC M2 round-4 findings F-M2-19 .. F-M2-23 (builder-owned)."""

from __future__ import annotations

import numpy as np
from test_players_m2_round3 import _moving, _prm, _tracklet

from pickleball_analysis.track.roster import Identity, RosterBuilder, link_cost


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


def test_f_m2_19_walk_round_the_post_crosses_the_net_without_a_break() -> None:
    """A tracklet that breaks off where a player walks round the post (outside the sideline) is continued across
    the net by the next one; the same jump between two points in the court is refused (ends change only between
    games)."""
    prm = _prm()
    idn = Identity(0)
    idn.add(_tracklet(1, 0.0, np.c_[np.full(60, -0.75), np.linspace(4.0, 6.6, 60)]))
    after = _tracklet(2, 2.1, np.c_[np.full(60, -0.75), np.linspace(6.8, 9.4, 60)])
    assert link_cost(idn, after, prm, 1.0) < 1e9
    inside = Identity(1)
    inside.add(_tracklet(3, 0.0, np.c_[np.full(60, 3.0), np.linspace(4.0, 6.6, 60)]))
    over = _tracklet(4, 2.1, np.c_[np.full(60, 3.0), np.linspace(6.8, 9.4, 60)])
    assert link_cost(inside, over, prm, 1.0) >= 1e9


def test_f_m2_19_identities_mixed_up_at_a_crossing_are_merged_by_appearance_not_dropped() -> None:
    """Six identities where only four people play (two players' tracklets were mixed up at a crossing and could not
    be linked by motion): the two game-2 identities that look like the two game-1 ones are merged into them; nothing
    with a minute in the court is dropped."""
    rng = np.random.default_rng(0)
    looks = [rng.dirichlet(np.ones(16)) for _ in range(4)]
    rb = RosterBuilder(_prm())
    game1 = [
        _tracklet(10 + k, 0.0, _moving(1.5 + 3 * (k % 2), 2.5 + 8.4 * (k // 2), 0.0, 60.0), looks[k]) for k in range(4)
    ]
    game2 = [
        _tracklet(20 + k, 61.0, _moving(1.5 + 3 * (k % 2), 10.9 - 8.4 * (k // 2), 61.0, 120.0), looks[k])
        for k in range(2)
    ]
    for tr in game1:
        idn = Identity(len(rb.idents))
        idn.add(tr)
        rb.idents.append(idn)
    rb.idents[2].add(_tracklet(30, 61.0, _moving(1.5, 2.5, 61.0, 120.0), looks[2]))
    rb.idents[3].add(_tracklet(31, 61.0, _moving(4.5, 2.5, 61.0, 120.0), looks[3]))
    for tr in game2:
        idn = Identity(len(rb.idents))
        idn.add(tr)
        rb.idents.append(idn)
    rb._select()
    owners = sorted(tuple(t.tid for t in idn.tracklets) for idn in rb.idents)
    assert owners == [(10, 20), (11, 21), (12, 30), (13, 31)]


def test_f_m2_22_creation_order_does_not_depend_on_box_order() -> None:
    """A coach walking about behind the baseline and two near players start together: whichever tracklet id the
    coach gets (detector box order), the players get the near slots."""
    t = np.arange(1800) / 30.0
    coach = np.c_[3.0 + 2.0 * np.sin(2 * np.pi * t / 12.0), -1.2 + 0.3 * np.sin(2 * np.pi * t / 7.0)]
    for coach_tid in (0, 99):
        trs = [*_players(), _tracklet(2, 0.0, _moving(4.5, 2.5, 0.0, 60.0, 1.3)), _tracklet(coach_tid, 0.0, coach)]
        idents = RosterBuilder(_prm()).run(trs)
        assert sorted(idn.tracklets[0].tid for idn in idents) == [1, 2, 3, 4]
