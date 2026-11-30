"""Keyboard/pointer labeling, sparse rally sampling, resume, and undo."""

import json

import numpy as np
import pytest

from pickleball_analysis.label.model import Labels, LabelSession, sample_frames
from pickleball_analysis.label.tool import draw


def test_sparse_samples_stay_inside_rallies():
    assert sample_frames(900, 30, 5, [{"t_start": 2, "t_end": 8}, {"t_start": 15, "t_end": 21}]) == [60, 210, 450, 600]
    with pytest.raises(ValueError):
        sample_frames(900, 30, 0, [])


def test_all_five_modes_resume_without_changing_source_coordinates(tmp_path):
    path = tmp_path / "labels.json"
    labels = Labels("source.mp4", 30, (1920, 1080), 900, path, labeller="Unit-test annotator")
    session = LabelSession(labels, "identity", [60, 210, 450], 1)
    session.key("5")
    session.click(1500.5, 800.25)
    session.key(".")
    assert session.frame == 210
    session.key("[")
    assert session.frame == 209
    session.mode = "ball"
    session.click(1000, 900)
    session.mode = "hit"
    session.key("2")
    session.key("\r")
    session.mode = "bounce"
    session.key("\r")
    session.mode = "rally"
    session.key("s")
    session.key("a")
    session.move(30)
    session.key("e")
    session.key("w")
    result = json.loads(path.read_text())
    assert result["identity"] == [{"frame": 60, "u": 1500.5, "v": 800.25, "origin": "click", "player_id": "A3"}]
    assert result["ball"][0]["u"] == 1000
    assert result["hits"][0]["player_id"] == "A2" and result["bounces"][0]["frame"] == 209
    assert result["rallies"][0]["start_frame"] == 209 and result["rallies"][0]["end_frame"] == 239
    assert result["rallies"][0]["winner_team"] == "A"
    assert result["review_status"] == "draft" and result["reviewed_by"] is None
    assert result["labeller"] == "Unit-test annotator" and result["tool_version"] and result["date"]
    resumed = Labels("source.mp4", 30, (1920, 1080), 900, path)
    assert resumed.data == result
    first = path.read_bytes()
    resumed.save()
    assert path.read_bytes() == first
    with pytest.raises(ValueError, match="different input"):
        Labels("other.mp4", 30, (1920, 1080), 900, path)


def test_replace_undo_and_proposal_acceptance_are_drafts(tmp_path):
    labels = Labels("source.mp4", 30, (640, 360), 90, tmp_path / "labels.json")
    session = LabelSession(labels, "identity", [0], 1)
    session.key("\r", [{"frame": 0, "player_id": "A1", "u": 10, "v": 20}])
    assert labels.data["identity"][0]["origin"] == "proposal"
    session.click(30, 40)
    assert len(labels.data["identity"]) == 1
    session.key("u")
    assert labels.data["identity"][0]["u"] == 10
    session.key("u")
    assert labels.data["identity"] == []
    session.click(-1, 20)
    assert labels.data["identity"] == []
    image, scale = draw(np.zeros((360, 640, 3), np.uint8), session, [])
    assert scale == 1 and image.shape == (532, 640, 3)
    labels.data.update(review_status="approved", reviewed_by="external reviewer")
    labels.save()
    saved = json.loads(labels.path.read_text())
    assert saved["review_status"] == "draft" and saved["reviewed_by"] is None
