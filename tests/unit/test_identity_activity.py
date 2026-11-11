"""Temporary M2 input compatibility: output ball/rallies cannot change player identities."""

from __future__ import annotations

import pandas as pd
import pytest
from synth_helpers import IMAGE_SIZE, make_stream

from pickleball_analysis import analyze_detections, pipeline
from pickleball_analysis.io.tables import empty_table
from pickleball_analysis.types import MatchMeta, Roster, RosterEntry


@pytest.mark.parametrize("roster_mode", [False, True])
def test_identity_is_independent_of_output_ball_and_rally_tables(monkeypatch, roster_mode):
    paths = {p: [xy] * 120 for p, xy in zip(("A1", "A2", "B1", "B2"), [(4, 2), (2, 2), (2, 11), (4, 11)], strict=True)}
    frames, _ = make_stream(paths, 120, 30, shuffle_seed=None)
    roster = Roster([RosterEntry(p, 0, box) for p, box in zip(paths, frames[0].persons, strict=True)])
    meta = MatchMeta(roster=roster if roster_mode else None)
    before = analyze_detections(frames, 30, IMAGE_SIZE, match_meta=meta)
    assert len(before.ball) and len(before.rallies) and len(before.players)
    monkeypatch.setattr(pipeline, "track_ball_2d", lambda *args: empty_table("ball"))
    after = analyze_detections(frames, 30, IMAGE_SIZE, match_meta=meta)
    assert after.ball.empty and after.rallies.empty
    pd.testing.assert_frame_equal(before.players, after.players, check_exact=True)
    assert before.info.get("roster_proposal") == after.info.get("roster_proposal")
