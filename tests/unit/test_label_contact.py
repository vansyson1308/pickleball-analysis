"""Contact labelling (AC-3.4 round 5): session keys, labels.json 1.1, strobe image, and pba eval-events."""

import json

import cv2
import numpy as np
import pandas as pd
import pytest

from pickleball_analysis.cli import main
from pickleball_analysis.label.eval_events import evaluate_events, match_frames
from pickleball_analysis.label.model import Labels, LabelSession
from pickleball_analysis.label.tool import _read_window, draw, strobe

FPS, W, H, N = 30.0, 96, 64, 60
CANDIDATES = [(10, "paddle"), (20, "hand"), (30, "floor"), (36, "hand"), (40, "paddle"), (50, "paddle"), (58, "none")]


def _ball(frame: int) -> tuple[float, float]:
    return 8 + 1.3 * frame, 20 + 2.0 * (frame % 10)


@pytest.fixture
def fixture(tmp_path):
    video = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), FPS, (W, H))
    for f in range(N):
        image = np.full((H, W, 3), 60, np.uint8)
        cv2.circle(image, tuple(round(c) for c in _ball(f)), 3, (255, 255, 255), -1)
        writer.write(image)
    writer.release()
    run = tmp_path / "run"
    run.mkdir()
    frames = np.arange(N)
    ball = [
        {"frame": f, "t": f / FPS, "u": _ball(f)[0], "v": _ball(f)[1], "conf": 0.9, "source": "det"} for f in frames
    ]
    pd.DataFrame(ball).to_parquet(run / "ball.parquet")
    players = [
        {"frame": f, "t": f / FPS, "player_id": p, "team": p[0], "u": u, "v": v, "conf": 1.0}
        for f in frames
        for p, u, v in (("A1", 20.0, 56.0), ("B1", 70.0, 14.0))
    ]
    pd.DataFrame(players).to_parquet(run / "players.parquet")
    pd.DataFrame([{"rally_id": 0, "t_start": 0.1, "t_end": 1.9}]).to_parquet(run / "rallies.parquet")
    events = [("hit", 2, "A1"), ("hit", 11, "B1"), ("hit", 12, "B1"), ("hit", 25, "A2"), ("hit", 44, "B2")]
    events += [("bounce", 33, None), ("bounce", 47, None)]
    rows = [
        {"event_id": i, "type": k, "frame": f, "t": f / FPS, "player_id": p, "conf": 1.0, "attrs": "{}"}
        for i, (k, f, p) in enumerate(events)
    ]
    pd.DataFrame(rows).to_parquet(run / "events.parquet")
    contacts = pd.DataFrame(
        {
            "contact_id": np.arange(len(CANDIDATES), dtype="int64"),
            "frame": np.array([f for f, _ in CANDIDATES], dtype="int64"),
            "t": [f / FPS for f, _ in CANDIDATES],
            "kind": [k for _, k in CANDIDATES],
            "player_id": [None] * len(CANDIDATES),
            "u": [_ball(f)[0] for f, _ in CANDIDATES],
            "v": [_ball(f)[1] for f, _ in CANDIDATES],
            "conf": [0.5] * len(CANDIDATES),
            "event_id": pd.array([None] * len(CANDIDATES), dtype="Int64"),
            "evidence": ["{}"] * len(CANDIDATES),
        }
    )
    contacts.to_parquet(run / "contacts.parquet")
    return video, run


def _label(video, run, out):
    labels = Labels(str(video), FPS, (W, H), N, out, labeller="unit")
    candidates = pd.read_parquet(run / "contacts.parquet").frame.tolist()
    session = LabelSession(labels, "contact", [], 1, candidates)
    assert session.frame == 10
    # The owner's protocol (docs/LABELS.md): S at the serve contact, then a verdict per candidate; a verdict labels
    # the candidate at the current frame and stays there; "." jumps to the next candidate.
    keys = ["S", "3", ".", "H", ".", "f", ".", ".", "N"]  # serve: B1 paddle at 10; hand 20, floor 30, skip 36, none 40
    keys += ["]", "]", "M", "1"]  # missed paddle contact by A1 added at 42
    keys += [".", "O", ".", "h", "u"]  # other court at 50; hand at 58 then undone
    keys += ["]", "b", "E", "C", "W"]  # rally 10-59 ends, team B wins, every contact labelled
    for key in keys:
        assert session.key(key) is None
    return labels, session


def test_contact_session_saves_schema_1_1_and_reloads(fixture, tmp_path):
    video, run = fixture
    out = tmp_path / "labels.json"
    labels, session = _label(video, run, out)
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["schema_version"] == "1.1" and saved["review_status"] == "draft" and saved["reviewed_by"] is None
    assert saved["contacts"] == [
        {"frame": 10, "kind": "paddle", "player_id": "B1", "origin": "candidate"},
        {"frame": 20, "kind": "hand", "player_id": None, "origin": "candidate"},
        {"frame": 30, "kind": "floor", "player_id": None, "origin": "candidate"},
        {"frame": 40, "kind": "none", "player_id": None, "origin": "candidate"},
        {"frame": 42, "kind": "paddle", "player_id": "A1", "origin": "added"},
        {"frame": 50, "kind": "foreign", "player_id": None, "origin": "candidate"},
    ]
    assert saved["rallies"] == [
        {
            "start_frame": 10,
            "end_frame": 59,
            "server_id": "B1",
            "winner_team": "B",
            "origin": "keyboard",
            "contacts_complete": True,
        }
    ]
    first = out.read_bytes()
    resumed = Labels(str(video), FPS, (W, H), N, out)
    assert resumed.data == saved
    resumed.save()
    assert out.read_bytes() == first
    resumed.put("contact", {"frame": 20, "kind": "floor", "player_id": None, "origin": "candidate"})
    assert len(resumed.data["contacts"]) == 6 and resumed.data["contacts"][1]["kind"] == "floor"
    image, _ = draw(np.zeros((H, W, 3), np.uint8), session, [])
    assert image.shape == (H + 96 + 76, W, 3)


def test_schema_1_0_loads_and_upgrades(tmp_path):
    path = tmp_path / "old.json"
    old = Labels("source.mp4", 30, (640, 360), 90, path).data
    old = {**old, "schema_version": "1.0", "hits": [{"frame": 3, "player_id": "A1", "origin": "keyboard"}]}
    del old["contacts"]
    path.write_text(json.dumps(old), encoding="utf-8")
    labels = Labels("source.mp4", 30, (640, 360), 90, path)
    assert labels.data["contacts"] == [] and labels.data["hits"] == old["hits"]
    labels.save()
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["schema_version"] == "1.1" and saved["contacts"] == []
    path.write_text(json.dumps({**saved, "schema_version": "2.0"}), encoding="utf-8")
    with pytest.raises(ValueError, match="schema_version"):
        Labels("source.mp4", 30, (640, 360), 90, path)


def test_contact_mode_keeps_navigation_and_adds_without_candidates(tmp_path):
    labels = Labels("source.mp4", 30, (640, 360), 90, tmp_path / "labels.json")
    session = LabelSession(labels, "contact", [], 1, [30, 10, 20])
    assert session.candidates == [10, 20, 30] and session.frame == 10
    session.key(".")
    session.key(".")
    assert session.frame == 30
    session.key(",")
    assert (session.frame, session.cursor) == (20, 1)
    session.key("]")
    session.key("B")  # winner team B, not a mode switch and not a contact
    assert session.winner == "B" and labels.data["contacts"] == []
    session.key("F")  # verdict still goes to the current candidate (20), not the stepped frame
    assert labels.data["contacts"][-1] == {"frame": 20, "kind": "floor", "player_id": None, "origin": "candidate"}
    session.key("e")  # no rally start: nothing recorded
    assert labels.data["rallies"] == []
    empty = LabelSession(labels, "contact", [], 1, [])
    empty.move(7)
    count = len(labels.data["contacts"])
    empty.key("n")  # no candidate here: a verdict without M writes nothing
    assert len(labels.data["contacts"]) == count and "press M" in empty.message
    empty.key("m")
    empty.key("n")
    assert labels.data["contacts"][-1] == {"frame": 7, "kind": "none", "player_id": None, "origin": "added"}


def test_strobe_pastes_numbered_ball_crops_ring_and_players(fixture):
    video, run = fixture
    capture = cv2.VideoCapture(str(video))
    frames = _read_window(capture, 30, N, {}, 8)
    capture.release()
    assert sorted(frames) == list(range(22, 39))
    ball, players = pd.read_parquet(run / "ball.parquet"), pd.read_parquet(run / "players.parquet")
    base = frames[30]
    plain = strobe(frames, 30, ball.iloc[:0], players.iloc[:0])
    assert np.array_equal(plain, base)
    pasted = strobe(frames, 30, ball, players.iloc[:0])
    assert pasted.shape == base.shape and (pasted != base).any()
    u, v = (round(c) for c in _ball(27))  # the ball blob of frame 27 is pasted in place
    assert pasted[v, u].mean() > 150 and base[v, u].mean() < 150
    ringed = strobe(frames, 30, ball, players, ring=_ball(30))
    assert (ringed != pasted).any()
    assert (ringed[50:, :40] != pasted[50:, :40]).any()  # player id at A1's feet


def test_match_frames_is_one_to_one_by_increasing_distance():
    assert match_frames([11, 12, 44], [10, 42]) == [(0, 0), (2, 1)]
    assert match_frames([5], [2, 8]) == [(0, 0)]  # tie: lower label frame wins
    assert match_frames([2, 8], [5]) == [(0, 0)]  # tie: lower emitted frame wins
    assert match_frames([0], [4]) == []


def test_eval_events_numbers_function_and_cli(fixture, tmp_path, capsys):
    video, run = fixture
    out = tmp_path / "labels.json"
    _label(video, run, out)
    labels = json.loads(out.read_text(encoding="utf-8"))
    result = evaluate_events(labels, run)
    assert result["hits"] == {
        "emitted": 4,
        "labelled": 2,
        "matched": 2,
        "precision": 0.5,
        "hitter_correct": 1,
        "hitter_share": 0.5,
        "without_verdict": 2,  # hits at 12 and 25: no label within 3 frames
        "recall": {"emitted": 4, "labelled": 2, "matched": 2, "recall": 1.0},
    }
    assert result["bounces"] == {"recall": {"emitted": 2, "labelled": 1, "matched": 1, "recall": 1.0}}
    assert (result["rallies"], result["complete_rallies"], result["complete_frames"]) == (1, 1, 50)
    assert result["run_candidates"] == 7
    nonzero = {(r, c): n for r, cells in result["confusion"].items() for c, n in cells.items() if n}
    assert nonzero == {
        ("paddle", "paddle"): 1,
        ("hand", "hand"): 1,
        ("floor", "floor"): 1,
        ("paddle", "none"): 1,
        ("paddle", "foreign"): 1,
        ("hand", "unlabelled"): 1,  # 36 skipped
        ("none", "unlabelled"): 1,  # 58 undone
        ("no candidate", "paddle"): 1,
    }
    report = tmp_path / "eval.json"
    assert main(["eval-events", str(out), str(run), "--json", str(report)]) == 0
    text = capsys.readouterr().out
    assert "Hit precision:  2/4 = 0.500  [1 labelled rallies, 50 frames]" in text and "no candidate" in text
    assert json.loads(report.read_text(encoding="utf-8")) == json.loads(json.dumps(result))
    (run / "contacts.parquet").unlink()
    assert main(["eval-events", str(out), str(run)]) == 0
    assert "Confusion table unavailable" in capsys.readouterr().out
    out.write_text(json.dumps({**labels, "rallies": []}), encoding="utf-8")
    assert main(["eval-events", str(out), str(run)]) == 1
    assert "no rallies" in capsys.readouterr().err


def test_recall_counts_only_complete_rallies(fixture, tmp_path):
    video, run = fixture
    _label(video, run, tmp_path / "labels.json")
    labels = json.loads((tmp_path / "labels.json").read_text(encoding="utf-8"))
    base = {"server_id": None, "winner_team": None, "origin": "keyboard"}
    labels["rallies"] = [
        {"start_frame": 5, "end_frame": 30, **base, "contacts_complete": True},
        {"start_frame": 31, "end_frame": 55, **base, "contacts_complete": False},
    ]
    result = evaluate_events(labels, run)
    assert (result["hits"]["matched"], result["hits"]["emitted"], result["hits"]["precision"]) == (2, 4, 0.5)
    assert result["hits"]["recall"] == {"emitted": 4, "labelled": 1, "matched": 1, "recall": 1.0}  # 42 is open
    assert result["bounces"]["recall"] == {"emitted": 1, "labelled": 1, "matched": 1, "recall": 1.0}
    assert (result["complete_rallies"], result["complete_frames"], result["rally_frames"]) == (1, 26, 51)
    labels["rallies"] = [{**r, "contacts_complete": False} for r in labels["rallies"]]
    open_only = evaluate_events(labels, run)
    assert open_only["hits"]["recall"]["recall"] is None and open_only["hits"]["precision"] == 0.5
    from pickleball_analysis.label.eval_events import format_report

    text = format_report(open_only)
    assert "Hit recall:     0/0 = n/a  [0 complete rallies, 0 frames]" in text and "key C" in text


def test_complete_flag_toggles_undoes_survives_end_and_loads_by_default(tmp_path):
    path = tmp_path / "labels.json"
    labels = Labels("source.mp4", 30, (640, 360), 90, path)
    session = LabelSession(labels, "contact", [], 1, [12, 40])
    session.key("c")  # no rally yet
    assert labels.data["rallies"] == [] and "S ... E" in session.message
    for key in ["["] * 12 + ["S"] + ["]"] * 50 + ["E"]:
        session.key(key)
    assert labels.data["rallies"][0]["contacts_complete"] is False
    session.key("[")
    session.key("C")
    assert labels.data["rallies"][0]["contacts_complete"] is True
    session.rally_start = 0
    session.key("e")  # re-ending the same rally keeps its flag
    assert labels.data["rallies"][0]["contacts_complete"] is True and labels.data["rallies"][0]["end_frame"] == 49
    session.key("u")
    session.key("u")
    assert labels.data["rallies"][0]["contacts_complete"] is False
    labels.save()
    old = json.loads(path.read_text(encoding="utf-8"))
    del old["rallies"][0]["contacts_complete"]  # a 1.1 file written before the flag existed
    path.write_text(json.dumps(old), encoding="utf-8")
    assert Labels("source.mp4", 30, (640, 360), 90, path).data["rallies"][0]["contacts_complete"] is False


def test_playback_pauses_on_candidates_and_verdicts_need_a_near_candidate(tmp_path):
    labels = Labels("source.mp4", 30, (640, 360), 30, tmp_path / "labels.json")
    session = LabelSession(labels, "contact", [], 1, [5, 9])
    session.go_candidate(0)
    session.move(-5)
    session.key(" ")
    while session.playing:
        session.tick()
    assert session.frame == 5 and session.cursor == 0
    session.key(" ")
    session.tick()
    session.tick()  # frame 7: candidate 5 and 9 are both within 3 frames; the nearer (tie: earlier) one is labelled
    session.key("f")
    assert labels.data["contacts"][-1]["frame"] == 5 and session.frame == 7
    while session.playing:
        session.tick()
    assert session.frame == 9
    session.move(20)
    session.key(" ")
    session.tick()
    assert session.frame == 29 and not session.playing  # end of the video stops playback
    session.key("2")
    assert labels.data["contacts"][-1]["frame"] == 5 and "press M" in session.message


def test_a_labelled_candidate_nearby_is_not_overwritten_and_the_server_is_the_first_paddle(tmp_path):
    labels = Labels("source.mp4", 30, (640, 360), 90, tmp_path / "labels.json")
    session = LabelSession(labels, "contact", [], 1, [10, 36])
    session.key("S")
    session.key("3")  # B1 serves at 10
    session.go_candidate(1)
    session.key("h")  # 36: hand
    session.move(2)
    session.key("2")  # 38 shows a missed contact: without M it must not turn 36 into a paddle
    assert [c["kind"] for c in labels.data["contacts"]] == ["paddle", "hand"] and "press M" in session.message
    session.key("m")
    session.key("2")
    assert labels.data["contacts"][-1] == {"frame": 38, "kind": "paddle", "player_id": "A2", "origin": "added"}
    session.move(10)
    session.key("e")
    assert labels.data["rallies"][0]["server_id"] == "B1" and labels.data["rallies"][0]["winner_team"] is None


def test_eval_merges_overlapping_rallies_and_refuses_another_videos_labels(fixture, tmp_path):
    video, run = fixture
    _label(video, run, tmp_path / "labels.json")
    labels = json.loads((tmp_path / "labels.json").read_text(encoding="utf-8"))
    base = {"server_id": None, "winner_team": None, "origin": "keyboard", "contacts_complete": True}
    labels["rallies"] = [{"start_frame": 8, "end_frame": 59, **base}, {"start_frame": 10, "end_frame": 59, **base}]
    result = evaluate_events(labels, run)  # a rally re-started with S: two records, one interval
    assert (result["rallies"], result["rally_frames"], result["hits"]["recall"]["labelled"]) == (1, 52, 2)
    (run / "run.json").write_text(json.dumps({"fps_source": 25.0}), encoding="utf-8")
    with pytest.raises(ValueError, match="fps"):
        evaluate_events(labels, run)
    (tmp_path / "bad.json").write_text(json.dumps({**labels, "schema_version": "9"}), encoding="utf-8")
    from pickleball_analysis.label.eval_events import load_labels

    with pytest.raises(ValueError, match="schema_version"):
        load_labels(tmp_path / "bad.json")
