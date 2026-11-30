"""Contacts belong to tracked people or the ground, including missed contact samples."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from synth_helpers import IMAGE_SIZE, ball_box, camera_matrix

from pickleball_analysis import load_config
from pickleball_analysis.calib.camera import Camera
from pickleball_analysis.calib.timeline import CalibrationTimeline
from pickleball_analysis.events.hits import Contact, Reach, continuous_motion, paddle_contacts, track_contacts
from pickleball_analysis.io.tables import conform
from pickleball_analysis.types import Box, FrameDetections


def _scene(fps: int, missed: bool = False, other: bool = False):
    projection = camera_matrix()
    k = np.array([[1000, 0, 640], [0, 1000, 360], [0, 0, 1.0]])
    extrinsic = np.linalg.solve(k, projection)
    camera = Camera(k, extrinsic[:, :3], extrinsic[:, 3], IMAGE_SIZE)
    timeline = CalibrationTimeline(IMAGE_SIZE)
    timeline.manual = camera
    stream, rows = [], []
    for frame in range(round(1.9 * fps)):
        t = frame / fps
        if t < 0.5:
            xyz = [2, 1 + 4 * (0.5 - t), 1]
        elif t < 1.5:
            u = t - 0.5
            xyz = [2 + 0.5 * u, 1 + 4 * u, 1 + 4 * u - 5 * u**2]
        else:
            u = t - 1.5
            xyz = [2.5 + 0.5 * u, 5 + 4 * u, 3 * u - 5 * u**2]
        balls = [] if missed and abs(t - 0.5) < 0.04 else [ball_box(projection, *xyz)]
        if other:
            balls.append(ball_box(projection, 4 + t, 25 + t, 1 + 0.2 * t, conf=0.99))
        stream.append(FrameDetections(frame, t, None, [], balls, []))
        foot = camera.ground_to_image([[2, 1]])[0]
        rows.append(dict(frame=frame, t=t, player_id="tagged-player", u=foot[0], v=foot[1], x=2, y=1))
    return stream, conform(pd.DataFrame(rows), "players"), timeline


@pytest.mark.parametrize("fps", [30, 60])
@pytest.mark.parametrize("missed", [False, True])
def test_contact_clock_ground_landing_and_literal_hitter(fps, missed):
    stream, players, timeline = _scene(fps, missed)
    ball, events, _ = track_contacts(stream, players, timeline, IMAGE_SIZE, load_config())
    hits = events[events.type == "hit"]
    bounces = events[events.type == "bounce"]
    assert len(hits) == 1 and len(bounces) == 1
    assert abs(hits.frame.iloc[0] - 0.5 * fps) <= 3
    assert hits.player_id.iloc[0] == "tagged-player"
    assert hits[["x", "y", "z"]].isna().all().all()
    assert abs(bounces.frame.iloc[0] - 1.5 * fps) <= 3
    np.testing.assert_allclose(bounces[["x", "y", "z"]].iloc[0], [2.5, 5, 0], atol=0.15)
    assert ball[["x", "y", "z"]].isna().all().all()
    assert not ball.frame.duplicated().any()
    assert set(ball.source) <= {"det", "interp"}


def test_unconnected_competitor_and_detection_order_do_not_change_the_result():
    stream, players, timeline = _scene(60, other=True)
    args = (players, timeline, IMAGE_SIZE, load_config())
    first = track_contacts(stream, *args)
    for frame in stream:
        frame.balls.reverse()
    second = track_contacts(stream, *args)
    pd.testing.assert_frame_equal(first[0], second[0], check_exact=True)
    pd.testing.assert_frame_equal(first[1], second[1], check_exact=True)
    assert first[2]["rows_removed_not_ours"] > 0
    assert first[0].v.min() > 150


def test_no_tracked_player_means_no_owned_path_or_contact():
    stream, players, timeline = _scene(30)
    ball, events, _ = track_contacts(stream, players.iloc[:0], timeline, IMAGE_SIZE, load_config())
    assert ball.empty and events.empty


def test_reaching_arm_is_not_attributed_to_the_overlapping_teammates_torso():
    stream, players, timeline = _scene(60)
    teammate = players.copy()
    teammate["player_id"], teammate["x"] = "teammate", 2.8
    players = pd.concat([players, teammate], ignore_index=True)
    camera = timeline.main_camera()
    feet = camera.ground_to_image([[2, 1], [2.8, 1]])
    heads = camera.project([[2, 1, 1.8], [2.8, 1, 1.8]])
    contact = camera.project([[2.6, 1, 1]])[0]
    stream[30].persons = [
        Box(feet[0, 0] - 30, heads[0, 1], contact[0], feet[0, 1], 0.9),
        Box(feet[1, 0] - 45, heads[1, 1], feet[1, 0] + 45, feet[1, 1], 0.9),
    ]
    reach = Reach(players, timeline, np.array([fd.frame for fd in stream]), load_config(), stream)
    _, nearest = reach.nearest(np.array([30]), contact[None])
    assert reach.ids[nearest[0]] == "teammate"
    assert reach.ids[reach.hitter(30, contact, int(nearest[0]))] == "tagged-player"


@pytest.mark.parametrize("fps", [30, 60, 120])
def test_continuous_acceleration_change_is_not_a_paddle_impulse(fps):
    times = np.arange(-0.2, 0.2 + 0.5 / fps, 1 / fps)
    positive = np.maximum(times, 0)
    points = [0.3, 0.4] + times[:, None] * [0.08, 0.03] + times[:, None] ** 2 * [0.2, -0.1]
    points += positive[:, None] ** 2 * [-0.35, 0.3]
    values = np.c_[np.arange(len(times)), times, points, np.ones(len(times))]
    contact = Contact(0, np.array([0.3, 0.4]), np.zeros(2), np.zeros(2), np.zeros((5, 2)), 0)
    cfg = load_config()
    assert continuous_motion(values, contact, cfg)
    values[:, 2:4] += positive[:, None] * [0.07, -0.02]
    assert not continuous_motion(values, contact, cfg)  # A small same-direction paddle tap still has an impulse.
    sparse = values[np.argsort(abs(times))[:4]]
    assert not continuous_motion(sparse, contact, cfg)  # Sparse evidence does not establish smoothness.


@pytest.mark.parametrize("fps", [30, 60])
@pytest.mark.parametrize("block", [False, True])
def test_stationary_paddle_needs_a_ball_impulse_not_paddle_motion(fps, block):
    times = np.arange(fps + 1) / fps
    offset = times - 0.5
    x = 0.4 + offset * 0.02 - (0.04 if block else 0) * np.maximum(offset, 0)
    values = np.c_[np.arange(len(times)), times, x, np.full(len(times), 0.4), np.ones(len(times))]
    paddles = {i: [(np.array([400.0, 400.0]), 0, 100.0)] for i in range(len(times))}
    contacts = paddle_contacts(values, paddles, 1000.0, load_config(), [], times)
    assert bool(contacts) == block
    if block:
        assert len(contacts) == 1 and contacts[0][1] == 0
        assert abs(contacts[0][0].t - 0.5) < 1 / fps
