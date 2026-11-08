"""Whole-segment exclusivity, future evidence, nobody and confidence."""

import numpy as np
import pytest

from pickleball_analysis.track.identity import _flow


def test_future_pieces_resolve_earlier_ambiguous_starts():
    # Greedy sources prefer 0->A and 1->B. The later anchored pieces
    # require the opposite paths; both starts belong to the same segment.
    costs = np.full((2, 6, 5), np.inf)
    costs[0, 0, :2], costs[1, 0, :2] = [-5, -4], [-4, -5]
    costs[0, 2, 2], costs[1, 1, 3] = -10, -10
    costs[:, 0, 4] = 1  # leaving this false piece as nobody is cheaper
    labels, confidence = _flow(costs, {2, 3}, 2)
    assert labels == {0: 1, 1: 0, 2: 0, 3: 1}
    assert confidence == 1.0


def test_joint_margin_uses_the_next_feasible_identity_assignment():
    costs = np.full((2, 2, 1), np.inf)
    costs[:, 0, 0] = [-4, -3]
    labels, confidence = _flow(costs, set(), 2)
    assert labels == {0: 0}
    assert confidence == pytest.approx(1 - np.exp(-0.5))
    repeated = _flow(costs.copy(), set(), 2)
    assert repeated == (labels, confidence)


def test_one_source_cannot_explain_overlapping_pieces_twice():
    costs = np.full((1, 3, 2), np.inf)
    costs[0, 0] = [-4, -3]
    labels, _ = _flow(costs, set(), 1)
    assert labels == {0: 0}
    with pytest.raises(ValueError, match="no feasible segment assignment"):
        _flow(costs, {0, 1}, 1)


def test_segment_boundary_keeps_local_velocity_evidence():
    from pickleball_analysis import load_config
    from pickleball_analysis.track.candidates import Candidate
    from pickleball_analysis.track.identity import segment_tracks
    from pickleball_analysis.track.tracklets import Tracklet

    pc = load_config().players
    tr = Tracklet(0, np.array([1.0, 2.0, 1.0, 0.0]), np.eye(4), 0)
    for frame in range(299, 331):
        t = frame / 30
        tr.add(frame, t, Candidate(t, 2.0, 0.0, 0.0, 0.9), np.eye(2) * 0.001)
    pieces = segment_tracks([tr], pc)
    assert pieces[0].frames == [299]
    assert pieces[0].head[1][0] > 0.9
    assert sum((piece.frames for piece in pieces), []) == tr.frames
    assert len({piece.segment for piece in pieces}) == 2


def test_short_noisy_piece_does_not_claim_a_precise_extreme_velocity():
    from types import SimpleNamespace

    from pickleball_analysis import load_config
    from pickleball_analysis.track.identity import endpoint

    pc = load_config().players
    tr = SimpleNamespace(times=[0.0, 1 / 30], start_t=0.0, xy=[(2.0, 12.4), (2.0, 11.5)], cov=[np.eye(2)] * 2)
    _, velocity = endpoint(tr, pc)
    assert np.linalg.norm(velocity) < pc.max_speed_mps
