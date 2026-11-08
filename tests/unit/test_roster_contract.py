"""The Phase 0 public input seam; assignment and correction semantics come in M2."""

from dataclasses import asdict
from inspect import signature

import pandas as pd
import pytest
from synth_helpers import IMAGE_SIZE, make_stream

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.track.players import Observation, build_players_table
from pickleball_analysis.types import Box, MatchMeta, Roster, RosterEntry


def test_roster_contract_retains_anchor_and_optional_metadata() -> None:
    box = Box(10, 20, 30, 40, 0.9)
    entry = RosterEntry("A3", 457, box, (20, 40), "Son", "left")
    roster = Roster([entry], "B")
    meta = MatchMeta(roster=roster)
    assert meta.roster is roster
    assert asdict(roster) == {
        "entries": [
            {
                "player_id": "A3",
                "frame": 457,
                "box": {"x1": 10, "y1": 20, "x2": 30, "y2": 40, "conf": 0.9},
                "foot_uv": (20, 40),
                "name": "Son",
                "handedness": "left",
            }
        ],
        "first_server_team": "B",
    }
    assert MatchMeta().roster is None
    assert Roster([]).first_server_team is None
    assert RosterEntry("B1", 0) == RosterEntry("B1", 0, None, None, None, None)
    assert signature(analyze_detections).parameters["corrections"].default is None


def test_empty_corrections_preserve_all_tables_exactly() -> None:
    paths = {"near": [(1.5, 2.0)] * 60, "far": [(4.5, 11.0)] * 60}
    stream, _ = make_stream(paths, 60, 30.0)
    plain = analyze_detections(stream, 30.0, IMAGE_SIZE)
    repeated = analyze_detections(stream, 30.0, IMAGE_SIZE, corrections=[])
    for name in plain.TABLE_NAMES:
        pd.testing.assert_frame_equal(getattr(plain, name), getattr(repeated, name), check_exact=True)
    assert plain.metrics == repeated.metrics


def test_roster_is_never_silently_ignored_in_phase_zero() -> None:
    with pytest.raises(NotImplementedError, match="M2a"):
        analyze_detections([], 30.0, IMAGE_SIZE, match_meta=MatchMeta(roster=Roster([])))


def test_nonempty_corrections_are_never_silently_ignored_in_phase_zero() -> None:
    with pytest.raises(NotImplementedError, match="M2b"):
        analyze_detections([], 30.0, IMAGE_SIZE, corrections=[{"op": "unknown", "player_id": "A1", "t0": 0, "t1": 1}])


@pytest.mark.parametrize("fps", [15, 60])
def test_output_gap_limit_is_one_second_at_different_frame_rates(fps: int) -> None:
    frames = list(range(2 * fps + 1))
    times = [f / fps for f in frames]
    observed = [0, round(0.8 * fps), 2 * fps]
    obs = [Observation(f, f / fps, "A1", 0, 100, 200, 1.0, 2.0, 0.9) for f in observed]
    table = build_players_table(obs, frames, times, load_config())
    assert table.frame.tolist() == list(range(observed[1] + 1)) + [observed[2]]
    assert table.interpolated.sum() == observed[1] - 1
