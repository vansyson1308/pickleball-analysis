"""`pba label SAMPLE.json --mode verify` (ACCEPTANCE M3 round 6 D, QC_PROTOCOL 3d): Y / N / U, a note, resumable."""

import json

import cv2
import numpy as np
import pandas as pd
import pytest

from pickleball_analysis.label.tool import _read_window, draw_verify, run_verify, verify_image
from pickleball_analysis.label.verify import VerifySession, load_sample, span

FPS, W, H, N = 30.0, 96, 64, 90


@pytest.fixture
def sample(tmp_path):
    video = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), FPS, (W, H))
    for f in range(N):
        image = np.full((H, W, 3), 60, np.uint8)
        cv2.circle(image, (5 + f, 30), 3, (255, 255, 255), -1)
        writer.write(image)
    writer.release()
    run = tmp_path / "run"
    run.mkdir()
    ball = [
        {"frame": f, "t": f / FPS, "u": 5.0 + f, "v": 30.0, "conf": 0.9, "source": "det", "segment_id": 1}
        for f in range(N)
    ]
    pd.DataFrame(ball).to_parquet(run / "ball.parquet")
    pd.DataFrame([{"frame": 0, "t": 0.0, "player_id": "A1", "u": 40.0, "v": 60.0}]).to_parquet(run / "players.parquet")
    items = [
        {"id": "G601", "frame": 20, "u": 25.0, "v": 30.0, "question": "hit by A1?"},
        {"id": "W01", "frame0": 30, "frame1": 80, "question": "every contact found?"},
        {"id": "G602", "frame": 85, "question": "bounce?"},
        {"id": "G603", "frame": 2, "question": "near the clip start"},
    ]
    path = tmp_path / "sample.json"
    path.write_text(json.dumps({"video": str(video), "run": str(run), "items": items}), encoding="utf-8")
    return path


def test_verdicts_notes_and_resume(sample):
    session = VerifySession(sample, labeller="owner", n_frames=N)
    assert session.item["id"] == "G601" and session.frame == 20
    for key in ["]", "]", "t", "p", "a", "d", "\b", "\r", "y"]:  # look 2 frames on, note "pa", judge Y
        assert session.key(key) is None
    assert session.item["id"] == "W01" and span(session.item) == (30, 55, 80)
    session.key("U")
    saved = json.loads((sample.parent / "verify.json").read_text(encoding="utf-8"))
    assert saved["verdicts"] == {"G601": {"verdict": "Y", "note": "pa"}, "W01": {"verdict": "U", "note": ""}}
    resumed = VerifySession(sample, n_frames=N)
    assert resumed.item["id"] == "G602" and resumed.data["labeller"] == "owner"  # starts at the first open item
    resumed.key(",")
    assert resumed.note == ""  # W01's saved (empty) note is loaded, not the one being typed elsewhere
    resumed.key("n")  # re-judge W01: then on to the next unjudged item, G602
    assert json.loads(resumed.path.read_text(encoding="utf-8"))["verdicts"]["W01"]["verdict"] == "N"
    assert resumed.item["id"] == "G602"
    resumed.go(3)
    for _ in range(12):
        resumed.key("[")
    assert resumed.frame == 0  # never before the clip start, and the offset does not run past it
    resumed.key("]")
    assert resumed.frame == 1 and resumed.key("q") == "quit"


def test_another_samples_verdicts_are_never_inherited(sample):
    session = VerifySession(sample)
    session.key("y")
    data = json.loads(sample.read_text(encoding="utf-8"))
    data["items"][0]["frame"] = 30  # same file name and ids, a different event
    sample.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="another sample"):
        VerifySession(sample)


def test_a_sample_without_its_run_is_refused(sample):
    data = json.loads(sample.read_text(encoding="utf-8"))
    sample.write_text(json.dumps({**data, "run": None}), encoding="utf-8")
    with pytest.raises(ValueError, match="no run"):
        run_verify(str(sample))
    sample.write_text(json.dumps({**data, "run": str(sample.parent / "nowhere")}), encoding="utf-8")
    with pytest.raises(ValueError, match="lacks"):
        run_verify(str(sample))


def test_bad_samples_are_refused(tmp_path):
    path = tmp_path / "s.json"
    bad = [[], [{"id": "a"}], [{"id": "a", "frame": 1}, {"id": "a", "frame": 2}], [{"id": "a", "frame": -1}]]
    bad += [[{"id": "w", "frame0": 50, "frame1": 10}], [{"id": "w", "frame0": 0, "frame1": 999}]]
    for items in bad:
        path.write_text(json.dumps({"video": "v.mp4", "items": items}), encoding="utf-8")
        with pytest.raises(ValueError):
            load_sample(path, max_frames=180)


def test_event_and_window_strobes_render(sample):
    session = VerifySession(sample, n_frames=N)
    from pickleball_analysis.label.tool import _tables

    tables = _tables(session.sample["run"])
    capture = cv2.VideoCapture(session.sample["video"])
    for index in (0, 1):
        session.go(index)
        first, centre, last = span(session.item)
        frames = _read_window(capture, centre, N, {}, max(centre - first, last - centre))
        image = verify_image(frames, session, tables)
        assert image.shape == (H, W, 3) and (image != frames[centre]).any()
        if index == 1:  # the window: ball crops pasted along the path, far from the centre ball
            assert image[30, 5 + 35].mean() > 150 and frames[centre][30, 5 + 35].mean() < 150
        assert draw_verify(image, session).shape[0] == H + 76 + 52
    capture.release()
