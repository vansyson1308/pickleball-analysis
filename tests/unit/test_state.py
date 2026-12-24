"""Unit tests for `game_state.json` (SPEC v2.30, R2 WP2)."""

from __future__ import annotations

import json
import math

import pandas as pd

from pickleball_analysis.cli import main as cli_main
from pickleball_analysis.io.writers import write_match
from pickleball_analysis.state import build_game_state, load_game_state, write_game_state
from pickleball_analysis.types import MatchData, MatchMeta


def _mini_match() -> MatchData:
    players = pd.DataFrame(
        [
            {
                "frame": 10,
                "t": 10 / 30,
                "player_id": "A1",
                "team": "A",
                "u": 100.24,
                "v": 200.76,
                "x": 1.234,
                "y": 2.345,
                "speed": 0.5,
                "conf": 0.9,
                "interpolated": False,
            },
            {
                "frame": 11,
                "t": 11 / 30,
                "player_id": "A1",
                "team": "A",
                "u": 101.0,
                "v": 201.0,
                "x": 1.25,
                "y": 2.36,
                "speed": 0.5,
                "conf": math.nan,
                "interpolated": True,
            },
        ]
    )
    ball = pd.DataFrame(
        [
            {
                "frame": 10,
                "t": 10 / 30,
                "u": 500.12,
                "v": 300.88,
                "conf": 0.8,
                "source": "det",
                "x": 2.0,
                "y": 3.0,
                "z": 1.0,
                "segment_id": 1,
            },
            {
                "frame": 11,
                "t": 11 / 30,
                "u": 505.0,
                "v": 295.0,
                "conf": math.nan,
                "source": "interp",
                "x": math.nan,
                "y": math.nan,
                "z": math.nan,
                "segment_id": 1,
            },
            {
                "frame": 12,
                "t": 12 / 30,
                "u": 510.0,
                "v": 290.0,
                "conf": math.nan,
                "source": "fit",
                "x": 2.2,
                "y": 3.5,
                "z": 1.1,
                "segment_id": 1,
            },
        ]
    )
    events = pd.DataFrame(
        [
            {
                "event_id": 1,
                "type": "hit",
                "frame": 10,
                "t": 10 / 30,
                "player_id": "A1",
                "x": 1.2,
                "y": 2.3,
                "z": 0.9,
                "conf": 0.92,
                "attrs": json.dumps({"why": "serve"}),
            },
            {
                "event_id": 2,
                "type": "rally_end",
                "frame": 12,
                "t": 12 / 30,
                "player_id": None,
                "x": math.nan,
                "y": math.nan,
                "z": math.nan,
                "conf": math.nan,
                "attrs": json.dumps({"rally_id": 1, "end_reason": "out"}),
            },
        ]
    )
    shots = pd.DataFrame(
        [
            {
                "shot_id": 1,
                "rally_id": 1,
                "idx": 1,
                "player_id": "A1",
                "team": "A",
                "frame": 10,
                "t": 10 / 30,
                "contact_x": 1.2,
                "contact_y": 2.3,
                "contact_z": 0.9,
                "is_volley": False,
                "shot_type": "serve",
                "landing_x": 3.0,
                "landing_y": 11.0,
                "landing_zone": "deep",
                "speed_out": 15.23,
                "apex_z": 2.1,
                "net_clearance": 0.45,
                "outcome": "in_play",
                "confidence": 0.92,
                "attack_height": None,
                "popup": pd.NA,
                "popup_converted": pd.NA,
                "receivers_at_line": pd.NA,
            },
        ]
    )
    rallies = pd.DataFrame(
        [
            {
                "rally_id": 1,
                "t_start": 10 / 30,
                "t_end": 12 / 30,
                "server_id": "A1",
                "receiver_id": "B1",
                "n_shots": 1,
                "winner_team": "A",
                "end_reason": "out",
                "score_before": "0-0-2",
                "score_after": "1-0-2",
                "parity_ok": True,
                "identity_conf": "high",
                "review_flags": "[]",
                "clip_path": None,
            },
        ]
    )
    return MatchData(
        players=players,
        ball=ball,
        events=events,
        shots=shots,
        rallies=rallies,
        meta=MatchMeta(),
        info={"fps": 30.0, "image_size": [1920, 1080], "n_frames": 20, "duration_s": 20 / 30},
    )


def test_build_write_load_game_state_and_cli(tmp_path):
    md = _mini_match()
    st = build_game_state(md)
    assert st["schema"] == "pba.game_state" and st["version"] == 1
    assert st["tracks"]["A1"]["mark"] == ["o", "i"]
    assert st["ball"]["mark"] == ["o", "i", "p"]
    assert st["ball"]["x"] == [2.0, None, 2.2]
    assert st["events"][0]["why"] == "serve" and st["events"][1]["why"] == "out" and st["events"][1]["p"] is None
    assert st["rallies"][0]["why"] == "out"

    p = write_game_state(md, tmp_path)
    assert load_game_state(tmp_path) == st == load_game_state(p)
    raw = p.read_text(encoding="utf-8")
    assert "NaN" not in raw and "Infinity" not in raw

    # CLI `pba state RUN`
    run_dir = tmp_path / "run"
    write_match(md, run_dir)
    (run_dir / "run.json").write_text(
        json.dumps({"fps_source": 30.0, "image_size": [1920, 1080], "frames_total": 20, "duration_s": 20 / 30}),
        encoding="utf-8",
    )
    assert cli_main(["state", str(run_dir)]) == 0
    assert (run_dir / "game_state.json").is_file()
    loaded = load_game_state(run_dir)
    assert loaded["schema"] == "pba.game_state" and len(loaded["rallies"]) == 1
