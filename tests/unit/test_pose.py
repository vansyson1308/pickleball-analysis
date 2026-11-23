"""Pose as a frozen input (SPEC 5.6 v2.10, 5.8): which (frame, player) pairs are posed, and the evidence per candidate."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pickleball_analysis import load_config
from pickleball_analysis.detect.pose import crop, frames_of, iou, open_video, player_boxes, pose_targets
from pickleball_analysis.events.contacts import pose_evidence
from pickleball_analysis.types import Box, FrameDetections

FPS = 60.0


def _stream(frames):
    near, far = Box(900, 600, 1000, 900, 0.9), Box(900, 100, 940, 220, 0.9)
    return [FrameDetections(f, f / FPS, None, [near, far], [], []) for f in frames]


def _players(frames):
    rows = [dict(frame=f, player_id="A1", u=950.0, v=900.0) for f in frames]
    rows += [dict(frame=f, player_id="B1", u=920.0, v=220.0) for f in frames]
    return pd.DataFrame(rows)


def test_targets_are_the_players_in_reach_of_the_ball_plus_minus_8_frames():
    cfg, frames = load_config(), range(0, 200)
    boxes = player_boxes(_players(frames), _stream(frames), cfg)
    assert len(boxes) == 400 and set(boxes.player_id) == {"A1", "B1"}
    assert boxes[(boxes.player_id == "A1")].iloc[0][["x1", "y1", "x2", "y2"]].tolist() == [900, 600, 1000, 900]
    ball = pd.DataFrame(dict(frame=[100], u=[1050.0], v=[700.0]))  # beside A1's box, within his reach; far from B1
    targets = pose_targets(ball, boxes, FPS, cfg)
    assert set(targets.player_id) == {"A1"}
    half = max(8, round(cfg.pose.window_s * FPS))
    assert targets.frame.tolist() == list(range(100 - half, 101 + half))
    far = pd.DataFrame(dict(frame=[100], u=[1800.0], v=[100.0]))  # nobody in reach
    assert pose_targets(far, boxes, FPS, cfg).empty


def test_crop_is_square_resized_and_maps_back():
    image = np.zeros((1080, 1920, 3), np.uint8)
    out, origin, side = crop(image, (900, 600, 1000, 900), 320)
    assert out.shape == (320, 320, 3) and side == 375.0  # 1.25 x the longer box side
    assert np.allclose(origin + side / 2, [950, 750], atol=1)  # centred on the box


def _kp(elbow, wrist, conf=0.9):
    points = np.zeros((17, 3))
    points[8] = [*elbow, conf]  # right elbow
    points[10] = [*wrist, conf]  # right wrist
    return points


def test_pose_evidence_in_forearm_lengths():
    cfg = load_config()
    people = pd.DataFrame(dict(player_id=["A1"]))
    kp = {(f, "A1"): _kp((100, 100), (100, 130 + 5 * (f - 50))) for f in (48, 50, 52)}  # wrist moves 5 px/frame
    ev = pose_evidence(kp, 50, people, np.array([100.0, 160.0]), FPS, cfg)
    assert ev["pose_player"] == "A1"
    assert np.isclose(ev["pose_wrist_fl"], 1.0) and np.isclose(ev["pose_beyond_fl"], 1.0)  # a forearm beyond the wrist
    forearm = np.hypot(0, 30)  # at frame 50; the speed is in forearm lengths of that frame per second
    assert np.isclose(ev["pose_wrist_speed"], 20 / forearm * FPS / 4)  # 20 px in 4 frames


def test_unsure_keypoints_give_no_pose_evidence():
    cfg = load_config()
    people = pd.DataFrame(dict(player_id=["A1"]))
    kp = {(50, "A1"): _kp((100, 100), (100, 130), conf=cfg.pose.kp_conf / 2)}
    assert pose_evidence(kp, 50, people, np.array([100.0, 160.0]), FPS, cfg) == dict(pose_player=None)
    assert pose_evidence({}, 50, people, np.array([100.0, 160.0]), FPS, cfg) == dict(pose_player=None)


def test_one_box_is_one_player():
    cfg, frames = load_config(), [0]
    players = pd.DataFrame(
        [
            dict(frame=0, player_id="A1", u=950.0, v=900.0),
            dict(frame=0, player_id="A2", u=951.0, v=899.0),
            dict(frame=0, player_id="B1", u=920.0, v=220.0),
            dict(frame=0, player_id="B2", u=300.0, v=500.0),
        ]
    )
    boxes = player_boxes(players, _stream(frames), cfg)
    # A1 and A2 both claim the near box: it is nobody's; B2 has no box at his foot (interpolated / undetected)
    assert boxes.player_id.tolist() == ["B1"]


class _Capture:
    def __init__(self, n):
        self.n, self.at, self.released = n, 0, False

    def grab(self):
        self.at += 1
        return self.at <= self.n

    def read(self):
        ok = self.grab()
        return ok, np.full((2, 2, 3), self.at - 1, np.uint8)

    def release(self):
        self.released = True


def test_frames_of_yields_the_wanted_frames_and_refuses_a_short_video():
    got = [(f, int(im[0, 0, 0])) for f, im in frames_of(_Capture(10), [7, 2, 2, 5])]
    assert got == [(2, 2), (5, 5), (7, 7)]  # sorted, unique, frame k is the k-th decoded picture
    capture = _Capture(4)
    with pytest.raises(ValueError, match="ends at frame"):
        list(frames_of(capture, [1, 6]))
    assert capture.released


def test_a_video_that_is_not_the_runs_is_refused(tmp_path):
    with pytest.raises(ValueError, match="cannot be read"):
        open_video(str(tmp_path / "missing.mp4"), (1920, 1080))


def test_iou_and_the_mapping_back_through_the_crop():
    assert np.allclose(
        iou(np.array([[0, 0, 10, 10], [5, 0, 15, 10], [20, 20, 30, 30]]), np.array([0, 0, 10, 10])), [1.0, 1 / 3, 0.0]
    )
    image = np.zeros((1080, 1920, 3), np.uint8)
    image[700, 960] = 255  # one bright pixel inside the box
    out, origin, side = crop(image, (900, 600, 1000, 900), 375)  # 375 px crop of a 375 px side: scale 1
    y, x = np.unravel_index(int(np.argmax(out[..., 0])), out.shape[:2])
    assert np.allclose(np.array([x, y]) * side / out.shape[0] + origin, [960, 700], atol=1)


def test_the_reader_stops_when_asked_and_always_ends_the_queue():
    import queue
    import threading

    from pickleball_analysis.detect.pose import crops_of

    targets = pd.DataFrame(dict(frame=[1, 2, 3], player_id="A1", x1=0, y1=0, x2=1, y2=1))
    by_frame = {f: g for f, g in targets.groupby("frame")}
    out, failed, stop = queue.Queue(), [], threading.Event()
    stop.set()
    crops_of(_Capture(5), by_frame, 8, 1, out, failed, stop)
    assert out.get(timeout=5) is None and not failed  # stopped before the first batch, the end marker still sent
    out, failed = queue.Queue(), []
    crops_of(_Capture(2), by_frame, 8, 1, out, failed, threading.Event())  # the video ends before frame 3
    items = [out.get(timeout=5) for _ in range(2)]  # the batch of frame 1, then the end marker
    assert items[-1] is None and isinstance(failed[0], ValueError)


def test_the_streams_own_keypoints_make_the_pose_table_for_the_same_targets():
    from pickleball_analysis.detect.pose import stream_pose  # noqa: PLC0415

    cfg, frames = load_config(), range(0, 200)
    kp = {0: np.full((17, 3), 0.5), 1: np.full((17, 3), 0.7)}  # person 0 is A1's box, person 1 B1's
    stream = [FrameDetections(fd.frame, fd.t, None, fd.persons, [], [], pose=kp) for fd in _stream(frames)]
    ball = pd.DataFrame(dict(frame=[100], u=[1050.0], v=[700.0]))  # in A1's reach only
    pose = stream_pose(stream, _players(frames), ball, FPS, cfg)
    half = max(8, round(cfg.pose.window_s * FPS))
    assert set(pose.player_id) == {"A1"} and pose.frame.tolist() == list(range(100 - half, 101 + half))
    assert np.allclose(pose.kp.iloc[0], 0.5) and set(pose.source) == {"stream"}
    assert stream_pose(_stream(frames), _players(frames), ball, FPS, cfg).empty  # no keypoints in the stream
