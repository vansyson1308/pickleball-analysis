from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd
import pytest

from pickleball_analysis.checks import validate_metrics
from pickleball_analysis.io.tables import TABLE_SCHEMAS, conform, empty_table, schema_mismatches
from pickleball_analysis.io.writers import read_table, sanitize_json, write_json, write_match
from pickleball_analysis.metrics.layout import PLAYER_KPI_KEYS, TEAM_KPI_KEYS, empty_metrics
from pickleball_analysis.types import MatchData, MatchMeta

SPEC_COLUMNS = {
    "players": "frame t player_id team u v x y speed conf interpolated",
    "ball": "frame t u v conf source x y z segment_id",
    "events": "event_id type frame t player_id x y z conf attrs",
    "shots": (
        "shot_id rally_id idx player_id team frame t contact_x contact_y contact_z is_volley shot_type landing_x "
        "landing_y landing_zone speed_out apex_z net_clearance outcome confidence attack_height popup popup_converted "
        "receivers_at_line"
    ),
    "rallies": (
        "rally_id t_start t_end server_id receiver_id n_shots winner_team end_reason score_before score_after parity_ok "
        "identity_conf review_flags clip_path"
    ),
    "pose": "frame player_id kp source",
    "technique": "shot_id player_id check value unit verdict keyframe_path band",  # SPEC v2.16: band
}


@pytest.mark.parametrize("name", list(SPEC_COLUMNS))
def test_schema_columns_match_spec(name: str) -> None:
    assert list(TABLE_SCHEMAS[name]) == SPEC_COLUMNS[name].split()
    df = empty_table(name)
    assert list(df.columns) == SPEC_COLUMNS[name].split() and len(df) == 0
    assert schema_mismatches(df, name) == []


def test_conform_adds_missing_and_orders() -> None:
    df = conform(pd.DataFrame({"speed": [1.0], "frame": [3], "player_id": ["A1"]}), "players")
    assert list(df.columns) == list(TABLE_SCHEMAS["players"])
    assert df.loc[0, "frame"] == 3 and math.isnan(df.loc[0, "x"]) and df.loc[0, "interpolated"] is np.False_
    assert schema_mismatches(pd.DataFrame({"a": [1]}), "players")


def test_write_match_roundtrip(tmp_path) -> None:
    meta = MatchMeta()
    match = MatchData(
        meta=meta,
        metrics=empty_metrics(
            {"video": None, "fps": 30.0, "duration_s": 0.0, "mode": "doubles", "teams": meta.teams()}, meta.teams()
        ),
    )
    for name in TABLE_SCHEMAS:
        setattr(match, name, empty_table(name))
    match.players = conform(
        pd.DataFrame(
            [
                {
                    "frame": 0,
                    "t": 0.0,
                    "player_id": "A1",
                    "team": "A",
                    "x": 1.0,
                    "y": 2.0,
                    "speed": np.nan,
                    "interpolated": False,
                }
            ]
        ),
        "players",
    )
    match.pose = conform(
        pd.DataFrame([{"frame": 0, "player_id": "A1", "kp": list(range(51)), "source": "test"}]), "pose"
    )
    paths = write_match(match, tmp_path)
    for name in TABLE_SCHEMAS:
        assert (tmp_path / f"{name}.parquet").exists() and (tmp_path / f"{name}.csv").exists()
        back = read_table(tmp_path, name)
        assert list(back.columns) == list(TABLE_SCHEMAS[name])
        assert pd.read_csv(tmp_path / f"{name}.csv").columns.tolist() == list(TABLE_SCHEMAS[name])
    assert read_table(tmp_path, "players").loc[0, "player_id"] == "A1"
    assert len(read_table(tmp_path, "pose").loc[0, "kp"]) == 51
    metrics = json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8"))
    assert validate_metrics(metrics) == []
    assert len(paths) == 2 * len(TABLE_SCHEMAS) + 1


def test_empty_metrics_layout_valid_for_doubles_and_singles() -> None:
    for mode in ("doubles", "singles"):
        meta = MatchMeta(mode=mode)
        m = empty_metrics(
            {"video": None, "fps": 30.0, "duration_s": 1.0, "mode": mode, "teams": meta.teams()}, meta.teams()
        )
        assert validate_metrics(m) == []
        assert set(m["players"]) == set(meta.player_ids())
        for block in m["players"].values():
            assert all(k in block for k in PLAYER_KPI_KEYS)
        for block in m["teams"].values():
            assert all(k in block for k in TEAM_KPI_KEYS)
        assert m["schema_version"] == "1.0"


def test_schema_rejects_missing_kpi_and_bad_rate() -> None:
    meta = MatchMeta()
    m = empty_metrics(
        {"video": None, "fps": 30.0, "duration_s": 1.0, "mode": "doubles", "teams": meta.teams()}, meta.teams()
    )
    del m["players"]["A1"]["K3_kitchen_arrival_s"]
    m["teams"]["A"]["K4_line_first_rate"] = {"value": 0.5}
    errors = validate_metrics(m)
    assert any("K3_kitchen_arrival_s" in e for e in errors)
    assert any("K4_line_first_rate" in e for e in errors)


def test_json_sanitizes_nan(tmp_path) -> None:
    obj = {"a": float("nan"), "b": [np.float64("inf"), np.int64(3)], "c": np.bool_(True)}
    assert sanitize_json(obj) == {"a": None, "b": [None, 3], "c": True}
    path = write_json(obj, tmp_path / "x.json")
    assert json.loads(path.read_text()) == {"a": None, "b": [None, 3], "c": True}


def test_detections_roundtrip(tmp_path) -> None:
    from pickleball_analysis.io.detections import load_detections, save_detections
    from pickleball_analysis.types import Box, FrameDetections

    kps = np.arange(42, dtype=float).reshape(14, 3)
    stream = [
        FrameDetections(0, 0.0, kps, [Box(1, 2, 3, 4, 0.9)], [], [Box(5, 6, 7, 8, 0.5)]),
        FrameDetections(3, 0.1, None, [], [Box(9, 9, 10, 10, 0.3)], [], pose={0: np.zeros((17, 3))}),
    ]
    path = save_detections(stream, tmp_path / "d.jsonl.gz")
    back = list(load_detections(path))
    assert [fd.frame for fd in back] == [0, 3]
    assert np.allclose(back[0].court_kps, kps) and back[1].court_kps is None
    assert back[0].persons[0] == Box(1, 2, 3, 4, 0.9) and back[1].balls[0].conf == 0.3
    assert back[1].pose is not None and back[1].pose[0].shape == (17, 3)
