"""CLI smoke on a 2-second clip cut from data/test.mp4 (cut at test time; never committed).

Uses only the two shipped models (persons from the object model) so it needs no network.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pickleball_analysis.cli import main
from pickleball_analysis.config import REPO_ROOT
from pickleball_analysis.io.tables import TABLE_SCHEMAS

TEST_VIDEO = REPO_ROOT / "data" / "test.mp4"


@pytest.fixture(scope="module")
def clip_2s(tmp_path_factory: pytest.TempPathFactory) -> Path:
    cv2 = pytest.importorskip("cv2")
    out = tmp_path_factory.mktemp("clip") / "clip_2s.mp4"
    cap = cv2.VideoCapture(str(TEST_VIDEO))
    assert cap.isOpened(), "data/test.mp4 missing"
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    size = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(10 * fps))
    writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    for _ in range(int(round(2 * fps))):
        ok, frame = cap.read()
        if not ok:
            break
        writer.write(frame)
    writer.release()
    cap.release()
    return out


@pytest.fixture(scope="module")
def smoke_config(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("cfg") / "smoke.yaml"
    path.write_text(
        "persons:\n  source: object_model\nobjects:\n  imgsz: 640\nvideo:\n  frame_stride: 3\ndetect:\n  batch: 4\n"
        "  engine: pytorch\n",  # the CLI's flow, not a TensorRT engine of this clip's shape built on a GPU machine
        encoding="utf-8",
    )
    return path


@pytest.mark.video
def test_analyze_qc_report_on_2s_clip(clip_2s: Path, smoke_config: Path, tmp_path: Path) -> None:
    out = tmp_path / "run"
    rc = main(["analyze", str(clip_2s), "--out", str(out), "--config", str(smoke_config), "--device", "auto"])
    assert rc == 0
    for name in TABLE_SCHEMAS:
        assert (out / f"{name}.parquet").exists() and (out / f"{name}.csv").exists()
    assert (out / "metrics.json").exists() and (out / "report.html").exists()
    assert (out / "roster_proposal.json").exists() and (out / "review/index.html").exists()
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert run["frames_processed"] == 20 and run["persons_source"] == "object_model"
    assert main(["qc", str(out)]) == 0
    assert (out / "detections.jsonl.gz").exists()
    assert main(["reanalyze", str(out)]) == 0
    assert main(["qc", str(out)]) == 0
    qc = json.loads((out / "qc.json").read_text(encoding="utf-8"))
    assert qc["passed"] and {c["name"] for c in qc["checks"]} >= {"table_schemas", "metrics_schema", "player_speed"}
    (out / "report.html").unlink()
    assert main(["report", str(out)]) == 0
    html = (out / "report.html").read_text(encoding="utf-8")
    assert 'lang="vi"' in html and "http" not in html.split("<body>")[1]


def test_qc_fails_on_missing_tables(tmp_path: Path) -> None:
    assert main(["qc", str(tmp_path)]) == 1


def test_trends_needs_its_out_folder_and_refuses_a_dir_without_metrics(tmp_path, capsys) -> None:
    """`pba trends` (AC-7.3, M7 round 3) is implemented: its folder is required, a missing match dir is named."""
    with pytest.raises(SystemExit):
        main(["trends", "a", "b"])
    assert main(["trends", str(tmp_path / "a"), "--out", str(tmp_path / "t")]) == 1
    assert "no metrics.json" in capsys.readouterr().err


def test_label_reports_missing_video_without_opening_a_window(capsys):
    assert main(["label", "missing-label-source.mp4"]) == 1
    assert "video not found" in capsys.readouterr().err


def test_no_score_switches_the_point_segmentation_off() -> None:
    from pickleball_analysis.cli import _build_parser, _no_score
    from pickleball_analysis.config import load_config

    parser = _build_parser()
    drill = parser.parse_args(["analyze", "drill.mp4", "--out", "out", "--no-score"])
    assert load_config(overrides=_no_score(drill)).rally.points is False
    assert load_config(overrides=_no_score(parser.parse_args(["reanalyze", "run", "--no-score"]))).rally.points is False
    assert load_config(overrides=_no_score(parser.parse_args(["reanalyze", "run"]))).rally.points is True
