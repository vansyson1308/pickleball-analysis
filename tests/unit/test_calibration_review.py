"""Confirmed calibration: fail closed, saved-input recovery, early feedback and review geometry."""

import json
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from synth_helpers import IMAGE_SIZE, camera_matrix, make_stream, project

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.calib import CalibrationError, calibrate_from_points, save_camera
from pickleball_analysis.calib.monitor import watch_calibration
from pickleball_analysis.calib.review import camera_for_replay
from pickleball_analysis.calib.tool import summary_lines
from pickleball_analysis.cli import main
from pickleball_analysis.geometry import CALIB_POINTS_WORLD
from pickleball_analysis.io.detections import save_detections
from pickleball_analysis.io.writers import read_table, write_json, write_match
from pickleball_analysis.report.review import _images


def points():
    names = [
        "outer_bl",
        "outer_br",
        "nvz_left_bottom",
        "nvz_right_bottom",
        "outer_tl",
        "outer_tr",
        "post_top_right",
        "center_bottom",
    ]
    uv = project(camera_matrix(), [CALIB_POINTS_WORLD[n] for n in names])
    return [dict(name=n, u=float(u), v=float(v)) for n, (u, v) in zip(names, uv, strict=True)]


def failed_run(out):
    frames, _ = make_stream({"a": [(2.0, 2.0)] * 90}, 90)
    for fd in frames:
        fd.court_kps = None
    save_detections(frames, out / "detections.jsonl.gz")
    write_json(dict(video=None, image_size=list(IMAGE_SIZE), fps_source=30, match_meta={}), out / "run.json")
    return frames


def test_failed_never_calls_identity_and_archives_stale_proposal(tmp_path, monkeypatch):
    frames = failed_run(tmp_path)
    monkeypatch.setattr("pickleball_analysis.pipeline.track_players", lambda *a, **k: pytest.fail("identity ran"))
    match = analyze_detections(frames, 30, IMAGE_SIZE)
    assert match.metrics["calibration"]["status"] == "failed"
    assert all(table.empty for table in match.tables().values())
    assert "roster_proposal" not in match.info
    stale = write_json({"entries": ["old"]}, tmp_path / "roster_proposal.json").read_bytes()
    write_match(match, tmp_path)
    assert not (tmp_path / "roster_proposal.json").exists()
    assert (tmp_path / "uncalibrated/roster_proposal-0.json").read_bytes() == stale
    assert main(["qc", str(tmp_path)]) == 1


def test_points_and_calib_replay_persist_camera_without_inference(tmp_path, monkeypatch, capsys):
    failed_run(tmp_path)
    before = (tmp_path / "detections.jsonl.gz").read_bytes()
    monkeypatch.setattr(
        "pickleball_analysis.detect.runner.DetectionRunner", lambda *a, **k: pytest.fail("inference ran")
    )
    path = write_json(dict(image_size=list(IMAGE_SIZE), frame=0, points=points()), tmp_path / "points.json")
    assert main(["reanalyze", str(tmp_path), "--points", str(path)]) == 0
    stdout = capsys.readouterr().out
    assert all(p["name"] in stdout for p in points()) and "residual mean" in stdout
    assert json.loads((tmp_path / "metrics.json").read_text())["calibration"]["status"] == "manual"
    run = json.loads((tmp_path / "run.json").read_text())
    assert run["manual_camera"]["info"]["frame"] == 0 and run["reanalyze_seconds"] > 0
    original = read_table(tmp_path, "players").to_csv(index=False)
    assert main(["reanalyze", str(tmp_path)]) == 0
    assert read_table(tmp_path, "players").to_csv(index=False) == original
    camera = calibrate_from_points(points(), IMAGE_SIZE)
    calib = save_camera(camera, tmp_path / "calib.json")
    assert main(["reanalyze", str(tmp_path), "--calib", str(calib)]) == 0
    assert (tmp_path / "detections.jsonl.gz").read_bytes() == before
    assert read_table(tmp_path, "players").to_csv(index=False) == original
    page = (tmp_path / "review/index.html").read_text(encoding="utf-8")
    assert "__COURT_" not in page and 'id="court-loupe"' in page and "mountCourt(data" in page


def test_failed_analyze_exit_saves_stream_and_review(tmp_path, monkeypatch, capsys):
    from pickleball_analysis.detect.runner import DetectorTimings
    from pickleball_analysis.io.reader import VideoInfo

    frames = failed_run(tmp_path / "seed")
    runner = SimpleNamespace(
        run=lambda _: iter(frames), precision=lambda: {}, every=1, timings=DetectorTimings(frames=len(frames))
    )
    monkeypatch.setattr("pickleball_analysis.detect.runner.DetectionRunner", lambda *a, **k: runner)
    monkeypatch.setattr(
        "pickleball_analysis.io.reader.probe", lambda _: VideoInfo("missing", 30, *IMAGE_SIZE, len(frames))
    )
    monkeypatch.setattr("pickleball_analysis.io.reader.iter_frames", lambda *a, **k: iter(()))
    out = tmp_path / "failed"
    assert main(["analyze", "missing.mp4", "--out", str(out)]) == 3
    text = capsys.readouterr().out
    assert text.count("Calibration failed:") == 1 and "--points points.json" in text
    assert (out / "detections.jsonl.gz").exists() and (out / "review/index.html").exists()
    assert not (out / "roster_proposal.json").exists()
    assert read_table(out, "players").empty and main(["qc", str(out)]) == 1


def test_warning_arrives_once_at_window_while_stream_is_running(caplog):
    frames, _ = make_stream({}, 25, fps=1)
    for fd in frames:
        fd.court_kps = None
    cfg = load_config()

    def source():
        for fd in frames:
            if fd.t > cfg.court.initial_window_s:
                assert "Calibration window passed" in caplog.text
            yield fd

    assert list(watch_calibration(source(), IMAGE_SIZE, cfg)) == frames
    assert caplog.text.count("Calibration window passed") == 1
    caplog.clear()
    list(watch_calibration(frames, IMAGE_SIZE, cfg, manual=calibrate_from_points(points(), IMAGE_SIZE)))
    assert "Calibration window passed" not in caplog.text


def test_mirrored_manual_points_rejected_and_missing_corner_allowed():
    pts = points()
    mirrored = [{**p, "u": IMAGE_SIZE[0] - p["u"]} for p in pts]
    with pytest.raises(CalibrationError, match="mirrored"):
        calibrate_from_points(mirrored, IMAGE_SIZE)
    camera = calibrate_from_points(pts[2:], IMAGE_SIZE)
    assert camera.reprojection_error_points(pts[2:]) < 0.1
    assert any("residual" in line for line in summary_lines(camera))


def test_review_court_images_keep_source_resolution_and_cache_separately(tmp_path):
    video = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 30, IMAGE_SIZE)
    writer.write(np.zeros((IMAGE_SIZE[1], IMAGE_SIZE[0], 3), np.uint8))
    writer.release()
    review = tmp_path / "review"
    review.mkdir()
    thumb = _images(video, [0], review)[0]
    full = _images(video, [0], review, full_size=True)[0]
    assert cv2.imread(str(review / thumb)).shape[1] == 960
    assert cv2.imread(str(review / full)).shape[:2] == (IMAGE_SIZE[1], IMAGE_SIZE[0])


def test_opposite_near_baseline_reports_how_to_fix_the_assignment(tmp_path):
    renamed = []
    for point in points():
        x, y, z = CALIB_POINTS_WORLD[point["name"]]
        opposite = next(
            name for name, xyz in CALIB_POINTS_WORLD.items() if np.allclose(xyz, [6.096 - x, 13.4112 - y, z])
        )
        renamed.append({**point, "name": opposite})
    path = write_json(dict(points=renamed, image_size=list(IMAGE_SIZE)), tmp_path / "opposite.json")
    with pytest.raises(ValueError, match="near baseline.*opposite"):
        camera_for_replay(str(path), None, IMAGE_SIZE, load_config())


@pytest.mark.parametrize("kind", ["points", "calib"])
def test_refused_manual_input_leaves_saved_run_byte_identical(tmp_path, capsys, kind):
    failed_run(tmp_path)
    assert main(["reanalyze", str(tmp_path)]) == 3
    valid = points()
    bad = [dict(p) for p in valid]
    bad[3]["u"] += 150
    if kind == "points":
        path = write_json(dict(image_size=list(IMAGE_SIZE), points=bad), tmp_path / "bad.json")
    else:
        # A saved file can contain a misleading old summary; validate its actual camera and clicks.
        path = save_camera(calibrate_from_points(valid, IMAGE_SIZE), tmp_path / "bad.json", points=bad)
    before = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    assert main(["reanalyze", str(tmp_path), f"--{kind}", str(path)]) == 1
    assert "nvz_right_bottom" in capsys.readouterr().err
    assert before == {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


def test_scaled_calibration_reports_residuals_in_the_replay_resolution(tmp_path):
    valid = points()
    valid[3]["u"] += 5
    camera = calibrate_from_points(valid, IMAGE_SIZE)
    path = save_camera(camera, tmp_path / "camera.json")
    size = (IMAGE_SIZE[0] // 2, IMAGE_SIZE[1] // 2)
    scaled = camera_for_replay(None, str(path), size, load_config())
    assert scaled.info["mean_err_px"] == pytest.approx(camera.info["mean_err_px"] / 2)
    for original, resized in zip(camera.info["points"], scaled.info["points"], strict=True):
        assert resized["residual_px"] == pytest.approx(original["residual_px"] / 2)
