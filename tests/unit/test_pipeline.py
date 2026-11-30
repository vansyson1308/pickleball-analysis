from __future__ import annotations

import subprocess
import sys

import numpy as np
import pytest
from synth_helpers import IMAGE_SIZE, make_stream

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.checks import run_checks, validate_metrics
from pickleball_analysis.io.detections import DETECTIONS_FILE, save_detections
from pickleball_analysis.io.tables import TABLE_SCHEMAS
from pickleball_analysis.io.writers import write_match
from pickleball_analysis.types import FrameDetections, MatchData, MatchMeta

FPS = 30.0


def _players(n: int) -> dict[str, list[tuple[float, float]]]:
    return {
        "p1": [(1.5, 2.0 + 0.01 * i) for i in range(n)],
        "p2": [(4.5, 2.0)] * n,
        "p3": [(1.5, 11.0)] * n,
        "p4": [(4.5, 11.0 - 0.01 * i) for i in range(n)],
    }


def test_end_to_end_tables_and_metrics() -> None:
    stream, _ = make_stream(_players(150), 150, FPS)
    match = analyze_detections(iter(stream), FPS, IMAGE_SIZE)
    assert isinstance(match, MatchData)
    for name, schema in TABLE_SCHEMAS.items():
        assert list(getattr(match, name).columns) == list(schema), name
    assert len(match.players) == 4 * 150
    assert validate_metrics(match.metrics) == []
    assert match.metrics["meta"]["mode"] == "doubles"
    assert match.metrics["calibration"]["reproj_err_px"] < 0.5
    d = match.metrics["players"]["A1"]["K15_distance_m"]["value"]
    assert d is not None and d >= 0
    assert match.camera is not None and abs(match.camera.focal - 1000.0) < 1.0  # synth camera focal
    assert match.metrics["calibration"]["locked"] is True and match.meta == MatchMeta()


def test_the_technique_knows_the_frames_size(monkeypatch) -> None:
    """Answer 66 (SPEC v2.19): the technique table gets the frame's size, whose bottom edge cuts boxes (without it
    nothing is cut)."""
    from pickleball_analysis import pipeline

    got, real = {}, pipeline.technique_table
    monkeypatch.setattr(pipeline, "technique_table", lambda *a, **kw: got.update(kw) or real(*a, **kw))
    stream, _ = make_stream(_players(60), 60, FPS)
    analyze_detections(stream, FPS, IMAGE_SIZE)
    assert tuple(got["image_size"]) == tuple(IMAGE_SIZE)


def test_foot_positions_recovered_through_camera() -> None:
    stream, _ = make_stream(_players(60), 60, FPS)
    players = analyze_detections(stream, FPS, IMAGE_SIZE).players
    f0 = players[players["frame"] == 30]
    got = sorted(map(tuple, np.round(f0[["x", "y"]].to_numpy(), 2)))
    want = sorted([(1.5, 2.3), (4.5, 2.0), (1.5, 11.0), (4.5, 10.7)])
    assert np.allclose(got, want, atol=0.05)


def test_empty_stream_and_no_court() -> None:
    match = analyze_detections([], FPS, IMAGE_SIZE)
    assert all(len(df) == 0 for df in match.tables().values())
    assert validate_metrics(match.metrics) == []
    no_court = [FrameDetections(i, i / FPS, None, [], [], []) for i in range(10)]
    match = analyze_detections(no_court, FPS, IMAGE_SIZE)
    assert len(match.players) == 0 and match.metrics["calibration"]["reproj_err_px"] is None


def test_singles_mode_two_players() -> None:
    stream, _ = make_stream(_players(60), 60, FPS)
    match = analyze_detections(stream, FPS, IMAGE_SIZE, load_config(), MatchMeta(mode="singles"))
    assert set(match.players["player_id"]) == {"A1", "B1"}
    assert set(match.metrics["players"]) == {"A1", "B1"}
    assert validate_metrics(match.metrics) == []


def test_written_output_passes_qc(tmp_path) -> None:
    stream, _ = make_stream(_players(90), 90, FPS)
    match = analyze_detections(stream, FPS, IMAGE_SIZE)
    write_match(match, tmp_path)
    save_detections(stream, tmp_path / DETECTIONS_FILE)
    report = run_checks(tmp_path)
    assert report["passed"], report
    assert (tmp_path / "qc.json").exists()


def test_qc_flags_bad_values(tmp_path) -> None:
    stream, _ = make_stream(_players(30), 30, FPS)
    match = analyze_detections(stream, FPS, IMAGE_SIZE)
    match.players.loc[0, "speed"] = 12.0
    match.shots = match.shots.reindex(range(1))
    match.shots.loc[0, ["shot_id", "rally_id", "idx", "frame"]] = [1, 1, 1, 0]
    match.shots.loc[0, "speed_out"] = 60.0
    write_match(match, tmp_path)
    checks = {c["name"]: c for c in run_checks(tmp_path)["checks"]}
    assert not checks["player_speed"]["passed"]
    assert not checks["ball_speed"]["passed"]


def test_core_import_is_headless() -> None:
    code = (
        "import sys, pickleball_analysis, pickleball_analysis.pipeline, pickleball_analysis.cli, "
        "pickleball_analysis.detect.runner, pickleball_analysis.checks, pickleball_analysis.report, "
        "pickleball_analysis.gui.legacy; "
        "from pickleball_analysis import analyze_detections, analyze_video, load_config; "
        "bad = [m for m in sys.modules if m.split('.')[0] in ('tkinter', 'customtkinter', '_tkinter')]; "
        "assert not bad, bad"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_config_mapping_override_respected() -> None:
    stream, _ = make_stream(_players(60), 60, FPS)
    match = analyze_detections(stream, FPS, IMAGE_SIZE, {"players": {"margin_back_m": 0.0, "margin_side_m": 0.0}})
    assert len(match.players) > 0


@pytest.mark.parametrize("mode", ["doubles", "singles"])
def test_teams_meta(mode: str) -> None:
    meta = MatchMeta(mode=mode)
    assert all(len(v) == (2 if mode == "doubles" else 1) for v in meta.teams().values())
