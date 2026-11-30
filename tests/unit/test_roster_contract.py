"""Roster anchors, exact correction windows and physical output units."""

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


def test_explicit_empty_roster_never_creates_players() -> None:
    stream, _ = make_stream({"near": [(1.5, 2.0)] * 60, "far": [(4.5, 11.0)] * 60}, 60, 30.0)
    result = analyze_detections(stream, 30.0, IMAGE_SIZE, match_meta=MatchMeta(roster=Roster([])))
    assert result.players.empty
    assert "roster_proposal" not in result.info


def test_roster_ids_are_verbatim_and_unknown_preserves_other_rows() -> None:
    stream, _ = make_stream({"near": [(1.5, 2.0)] * 90, "far": [(4.5, 11.0)] * 90}, 90, 30.0, shuffle_seed=None)
    meta = MatchMeta(
        roster=Roster([RosterEntry("A7", 0, stream[0].persons[0]), RosterEntry("B9", 0, stream[0].persons[1])])
    )
    base = analyze_detections(stream, 30.0, IMAGE_SIZE, match_meta=meta)
    assert set(base.players.player_id) == {"A7", "B9"}
    ops = [{"op": "unknown", "player_id": "A7", "t0": 1, "t1": 2}]
    result = analyze_detections(stream, 30.0, IMAGE_SIZE, match_meta=meta, corrections=ops)
    keep = ~((base.players.player_id == "A7") & (base.players.t >= 1) & (base.players.t < 2))
    pd.testing.assert_frame_equal(result.players, base.players[keep].reset_index(drop=True), check_exact=True)


def test_missing_roster_anchor_warns_without_inventing_an_id() -> None:
    stream, _ = make_stream({"near": [(1.5, 2.0)] * 60}, 60, 30.0)
    meta = MatchMeta(roster=Roster([RosterEntry("A7", 0, Box(-500, -500, -490, -490, 1.0))]))
    result = analyze_detections(stream, 30.0, IMAGE_SIZE, match_meta=meta)
    assert result.players.empty
    assert result.metrics["tracking"]["warnings"] == [
        {"player_id": "A7", "frame_start": 0, "reason": "roster entry unmatched"}
    ]


def test_foot_anchor_fallback_matches_nearby_frame() -> None:
    stream, _ = make_stream({"near": [(1.5, 2.0)] * 60}, 60, 30.0, shuffle_seed=None)
    foot = stream[2].persons[0].foot
    stream[2].persons = []
    result = analyze_detections(
        stream, 30.0, IMAGE_SIZE, match_meta=MatchMeta(roster=Roster([RosterEntry("A7", 2, foot_uv=foot)]))
    )
    assert set(result.players.player_id) == {"A7"}
    assert result.players.frame.min() >= 2
    assert len(result.players) >= 55


@pytest.mark.parametrize("fps", [15, 60])
def test_output_gap_limit_is_one_second_at_different_frame_rates(fps: int) -> None:
    frames = list(range(2 * fps + 1))
    times = [f / fps for f in frames]
    observed = [0, round(0.8 * fps), 2 * fps]
    obs = [Observation(f, f / fps, "A1", 0, 100, 200, 1.0, 2.0, 0.9) for f in observed]
    table = build_players_table(obs, frames, times, load_config())
    assert table.frame.tolist() == list(range(observed[1] + 1)) + [observed[2]]
    assert table.interpolated.sum() == observed[1] - 1
