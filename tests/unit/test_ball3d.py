"""Metric reconstruction must explain the image without grounding an airborne ball."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from synth_helpers import IMAGE_SIZE, camera_matrix

from pickleball_analysis.calib.camera import Camera
from pickleball_analysis.calib.timeline import CalibrationTimeline
from pickleball_analysis.config import load_config
from pickleball_analysis.geometry import BALL_DIAMETER_M
from pickleball_analysis.io.tables import conform
from pickleball_analysis.physics.ball3d import fit_flight, trajectory
from pickleball_analysis.physics.flights import physical_arcs, reconstruct, selected_sizes
from pickleball_analysis.types import Box, FrameDetections


def _camera(cropped: bool) -> Camera:
    intrinsics = np.array([[1000.0, 0, 640], [0, 1000, 360], [0, 0, 1]])
    extrinsics = np.linalg.solve(intrinsics, camera_matrix())
    if cropped:
        intrinsics[:2, 2] += [-200, 100]
    return Camera(intrinsics, extrinsics[:, :3], extrinsics[:, 3], IMAGE_SIZE)


@pytest.mark.parametrize("fps", [30, 60])
@pytest.mark.parametrize("cropped", [False, True])
def test_gravity_recovers_metric_depth_with_missing_observations(fps, cropped):
    camera = _camera(cropped)
    times = np.arange(0, 0.8, 1 / fps)
    times = times[~((times > 0.3) & (times < 0.4))]
    position, velocity = np.array([2.0, 2.4, 1.1]), np.array([2.2, 8.5, 4.0])
    truth = position + times[:, None] * velocity + times[:, None] ** 2 * [0, 0, -9.81 / 2]
    uv = camera.project(truth) + np.random.default_rng(12).normal(0, 0.3, (len(times), 2))
    fit = fit_flight(times, uv, camera, load_config(overrides={"ball": {"drag_k": 0}}))
    assert fit is not None
    np.testing.assert_allclose(fit.state[:3], position, atol=0.04)
    velocity_sigma = np.sqrt(np.diag(fit.covariance)[3:])
    assert np.all(np.abs(fit.state[3:] - velocity) < 3 * velocity_sigma)
    assert abs(np.linalg.norm(fit.state[3:]) / np.linalg.norm(velocity) - 1) < 0.03
    errors = np.linalg.norm(fit.at(times)[:, :3] - truth, axis=1)
    assert np.all(errors < 3 * np.array([fit.uncertainty(t) for t in times]))
    assert np.median(errors) < 0.15
    ground = camera.image_to_ground(uv)
    assert np.median(np.linalg.norm(ground - truth[:, :2], axis=1)) > 0.5
    assert np.median(fit.residual_px) < 1
    assert fit.uncertainty(times.mean()) > 0


def test_quadratic_drag_dissipates_mechanical_energy_and_zero_drag_matches_analytic_motion():
    state = np.array([2.0, 3.0, 1.0, 2.0, 8.0, 5.0])
    times = np.linspace(0, 0.8, 81)
    gravity_only = trajectory(state, times, 0)
    expected = state[:3] + times[:, None] * state[3:] + times[:, None] ** 2 * [0, 0, -9.81 / 2]
    np.testing.assert_allclose(gravity_only[:, :3], expected, atol=1e-8)
    with_drag = trajectory(state, times, 0.012)
    energy = np.sum(with_drag[:, 3:] ** 2, axis=1) / 2 + 9.81 * with_drag[:, 2]
    assert np.all(np.diff(energy) < 0)
    assert with_drag[-1, 1] < gravity_only[-1, 1]


def test_three_pixels_do_not_claim_an_observable_metric_flight():
    camera = _camera(False)
    assert (
        fit_flight(np.array([0, 0.1, 0.2]), np.array([[500, 400], [510, 390], [520, 400]]), camera, load_config())
        is None
    )


def test_a_hitter_prior_cannot_pull_another_courts_observed_flight_onto_ours():
    camera = _camera(False)
    times = np.arange(0, 0.8, 1 / 30)
    xyz = [14, 22, 1] + times[:, None] * [-1, -4, 3] + times[:, None] ** 2 * [0, 0, -9.81 / 2]
    pixels = camera.project(xyz)
    depths = (xyz @ camera.R.T + camera.t)[:, 2]
    stream, balls, people = [], [], []
    for f, (t, uv, depth) in enumerate(zip(times, pixels, depths, strict=True)):
        radius = camera.focal * BALL_DIAMETER_M / depth / 2
        box = Box(uv[0] - radius, uv[1] - radius, uv[0] + radius, uv[1] + radius, 0.9)
        stream.append(FrameDetections(f, t, None, [], [box], []))
        balls.append(dict(frame=f, t=t, u=uv[0], v=uv[1], conf=0.9, source="det", segment_id=1))
        people.append(dict(frame=f, t=t, player_id="A1", team="A", x=4, y=5))
    event = dict(
        event_id=1,
        frame=0,
        t=0,
        type="hit",
        player_id="A1",
        conf=1,
        attrs=json.dumps(dict(u=pixels[0, 0], v=pixels[0, 1])),
    )
    timeline = CalibrationTimeline(IMAGE_SIZE)
    timeline.manual = camera
    ball, contacts, events, shots, info = reconstruct(
        conform(pd.DataFrame(balls), "ball"),
        conform(pd.DataFrame([event]), "events"),
        conform(pd.DataFrame(people), "players"),
        stream,
        timeline,
        load_config(overrides={"ball": {"drag_k": 0}}),
    )
    assert ball.empty and events.empty and shots.empty
    assert list(contacts.kind) == ["foreign"]  # kept as a candidate; foreign by its box size (SPEC 5.6 v2.9)
    assert info["rows_removed_outside"] == len(times)


@pytest.mark.parametrize("end_kind", ["bounce", "hit"])
def test_fitted_contact_and_shot_share_the_same_metric_flight(end_kind):
    camera = _camera(False)
    times = np.arange(0, 0.8 + 1 / 60, 1 / 30)
    state = np.array([2.0, 2.0, 1.0, 1.0, 8.0, (9.81 * 0.8**2 / 2 - 1) / 0.8])
    states = trajectory(state, times, 0)
    pixels = camera.project(states[:, :3])
    stream, balls, people = [], [], []
    for frame, (t, point, pixel) in enumerate(zip(times, states[:, :3], pixels, strict=True)):
        depth = (camera.R @ point + camera.t)[2]
        radius = camera.focal * BALL_DIAMETER_M / depth / 2
        stream.append(FrameDetections(frame, t, None, [], [Box(*np.r_[pixel - radius, pixel + radius], 0.9)], []))
        balls.append(dict(frame=frame, t=t, u=pixel[0], v=pixel[1], conf=0.9, source="det", segment_id=1))
        people.append(dict(frame=frame, t=t, player_id="A1", team="A", x=2, y=2))
    contacts = []
    for index, kind in [(0, "hit"), (len(times) - 1, end_kind)]:
        contacts.append(
            dict(
                event_id=len(contacts) + 1,
                frame=index,
                t=times[index],
                type=kind,
                player_id="A1" if kind == "hit" else None,
                x=states[index, 0],
                y=states[index, 1],
                z=states[index, 2],
                conf=1,
                attrs=json.dumps(dict(u=pixels[index, 0], v=pixels[index, 1])),
            )
        )
    timeline = CalibrationTimeline(IMAGE_SIZE)
    timeline.manual = camera
    inputs = (
        conform(pd.DataFrame(balls), "ball"),
        conform(pd.DataFrame(contacts), "events"),
        conform(pd.DataFrame(people), "players"),
        stream,
        timeline,
        load_config(overrides={"ball": {"drag_k": 0}}),
    )
    ball, table, events, shots, info = reconstruct(*inputs)
    kept = reconstruct(*inputs, keep_arcs=True)[4]  # Answer 41: the same fits, handed back for the shot types
    arcs = kept.pop("arcs")
    assert "arcs" not in info and kept == info
    sized = inputs[0].assign(size_px=selected_sizes(inputs[0], stream))  # the refit the shot types used to make
    refit = physical_arcs(
        sized, inputs[1].reset_index(drop=True), timeline, inputs[5], info["effective_box_diameter_m"]
    )
    shape = [(a.left, a.right, a.start, a.end, a.valid, a.outside, a.fit is None) for a in arcs]
    assert shape == [(a.left, a.right, a.start, a.end, a.valid, a.outside, a.fit is None) for a in refit]
    for mine, theirs in zip(arcs, refit, strict=True):
        if mine.fit is not None:
            clock = np.linspace(mine.start, mine.end, 5)
            np.testing.assert_allclose(mine.fit.at(clock), theirs.fit.at(clock))
    # The fitted depth is evidence only (QC F-v2-36): a 2-D hit whose fitted point lies on the ground stays a hit.
    assert list(events.type) == ["hit", {"bounce": "bounce", "hit": "hit"}[end_kind]]
    assert json.loads(table.evidence.iloc[-1])["on_ground"] is True
    assert len(shots) == (end_kind == "hit") + 1 and shots.player_id.iloc[0] == "A1"
    np.testing.assert_allclose(ball[["x", "y", "z"]], states[:, :3], atol=0.02)
    np.testing.assert_allclose(shots[["contact_x", "contact_y", "contact_z"]].iloc[0], state[:3], atol=0.02)
    assert abs(shots.speed_out.iloc[0] - np.linalg.norm(state[3:])) < 0.05
    np.testing.assert_allclose(shots[["landing_x", "landing_y"]].iloc[0], states[-1, :2], atol=0.02)
    assert np.isfinite(shots.net_clearance.iloc[0])
    if end_kind == "bounce":
        assert events.loc[events.type == "bounce", "z"].iloc[0] == 0
    assert events.conf.between(0, 1, inclusive="both").all()
    assert events.conf.nunique() > 1
    assert info["fitted_flights"] == 1
    kinds = ["paddle", "floor" if end_kind == "bounce" else "paddle"]
    assert list(table.kind) == kinds and list(table.event_id.isna()) == [True, True]


def test_a_player_prior_does_not_turn_ambiguous_depth_into_an_observed_hit():
    intrinsics = np.array([[1000.0, 0, 640], [0, 1000, 360], [0, 0, 1]])
    extrinsics = np.linalg.solve(intrinsics, camera_matrix(cam_pos=(-4, -6, 1.8)))
    camera = Camera(intrinsics, extrinsics[:, :3], extrinsics[:, 3], IMAGE_SIZE)
    times = np.arange(0, 0.21, 1 / 30)
    state = np.array([10.0, 5.0, 0.3, 3.0, -4.0, 4.0])
    points = trajectory(state, times, 0)[:, :3]
    pixels = camera.project(points) + np.random.default_rng(4).normal(0, 0.25, (len(times), 2))
    origin, ray = camera.ray(pixels[:1])
    actor = origin + (0.9 - origin[2]) / ray[0, 2] * ray[0]
    stream, balls, people = [], [], []
    for frame, (t, xyz, pixel) in enumerate(zip(times, points, pixels, strict=True)):
        depth = (camera.R @ xyz + camera.t)[2]
        radius = camera.focal * BALL_DIAMETER_M / depth  # padded detector box, a coarse depth cue only
        stream.append(FrameDetections(frame, t, None, [], [Box(*np.r_[pixel - radius, pixel + radius], 0.9)], []))
        balls.append(dict(frame=frame, t=t, u=pixel[0], v=pixel[1], conf=0.9, source="det", segment_id=1))
        people.append(dict(frame=frame, t=t, player_id="A1", team="A", x=actor[0], y=actor[1]))
    contact = dict(
        event_id=1,
        frame=0,
        t=0,
        type="hit",
        player_id="A1",
        conf=1,
        attrs=json.dumps(dict(u=pixels[0, 0], v=pixels[0, 1])),
    )
    timeline = CalibrationTimeline(IMAGE_SIZE)
    timeline.manual = camera
    ball, table, events, shots, _ = reconstruct(
        conform(pd.DataFrame(balls), "ball"),
        conform(pd.DataFrame([contact]), "events"),
        conform(pd.DataFrame(people), "players"),
        stream,
        timeline,
        load_config(overrides={"ball": {"drag_k": 0}}),
    )
    assert events.empty and shots.empty and list(table.kind) == ["none"]  # one side unobserved
    assert ball[["x", "y", "z"]].isna().all().all()


def test_supported_two_sided_contact_survives_an_unobservable_metric_flight():
    camera = _camera(False)
    timeline = CalibrationTimeline(IMAGE_SIZE)
    timeline.manual = camera
    frames, balls, people = [], [], []
    foot = camera.ground_to_image([[2.0, 2.0]])[0]
    for frame in range(7):
        t = frame / 120
        offset = t - 3 / 120
        point = np.array([2.0, 2.0 + (-4 if offset < 0 else 8) * offset, 1.0])
        pixel = camera.project([point])[0]
        depth = (camera.R @ point + camera.t)[2]
        radius = camera.focal * BALL_DIAMETER_M / depth / 2
        frames.append(FrameDetections(frame, t, None, [], [Box(*np.r_[pixel - radius, pixel + radius], 0.9)], []))
        balls.append(dict(frame=frame, t=t, u=pixel[0], v=pixel[1], source="det", conf=0.9, segment_id=1))
        people.append(dict(frame=frame, t=t, player_id="tagged", team="A", x=2, y=2, u=foot[0], v=foot[1]))
    pixel = camera.project([[2.0, 2.0, 1.0]])[0]
    contact = dict(
        event_id=1,
        frame=3,
        t=3 / 120,
        type="hit",
        player_id="tagged",
        conf=1,
        attrs=json.dumps(dict(u=pixel[0], v=pixel[1])),
    )
    ball, _, events, shots, _ = reconstruct(
        conform(pd.DataFrame(balls), "ball"),
        conform(pd.DataFrame([contact]), "events"),
        conform(pd.DataFrame(people), "players"),
        frames,
        timeline,
        load_config(),
    )
    assert list(events.type) == ["hit"] and events.player_id.iloc[0] == "tagged"
    assert 0 < events.conf.iloc[0] < 1
    assert events[["x", "y", "z"]].isna().all().all()
    assert ball[["x", "y", "z"]].isna().all().all()
    assert len(shots) == 1 and shots.player_id.iloc[0] == "tagged"
    assert shots[["contact_x", "contact_y", "contact_z", "speed_out", "apex_z", "net_clearance"]].isna().all().all()


def test_observed_depth_resolves_overlapping_players_without_moving_their_tracks():
    camera = _camera(False)
    times = np.arange(0, 0.9, 1 / 30)
    state = np.array([3.0, 10.0, 1.0, 0.5, -7.0, 4.0])
    states = trajectory(state, times, 0)
    pixels = camera.project(states[:, :3])
    stream, balls, people = [], [], []
    for frame, (t, point, pixel) in enumerate(zip(times, states[:, :3], pixels, strict=True)):
        radius = camera.focal * BALL_DIAMETER_M / (camera.R @ point + camera.t)[2] / 2
        stream.append(FrameDetections(frame, t, None, [], [Box(*np.r_[pixel - radius, pixel + radius], 0.9)], []))
        balls.append(dict(frame=frame, t=t, u=pixel[0], v=pixel[1], conf=0.9, source="det", segment_id=1))
        for pid, y in [("A1", 3.0), ("B1", 10.0)]:
            foot = camera.project([[3.0, y, 0]])[0]
            people.append(dict(frame=frame, t=t, player_id=pid, team=pid[0], x=3.0, y=y, u=foot[0], v=foot[1]))
    contact = dict(
        event_id=1,
        frame=0,
        t=0,
        type="hit",
        player_id="A1",
        conf=1,
        attrs=json.dumps(dict(u=pixels[0, 0], v=pixels[0, 1])),
    )
    timeline = CalibrationTimeline(IMAGE_SIZE)
    timeline.manual = camera
    players = conform(pd.DataFrame(people), "players")
    unchanged = players.copy(deep=True)
    _, _, events, shots, _ = reconstruct(
        conform(pd.DataFrame(balls), "ball"),
        conform(pd.DataFrame([contact]), "events"),
        players,
        stream,
        timeline,
        load_config(overrides={"ball": {"drag_k": 0}}),
    )
    assert list(events.player_id) == ["B1"]
    assert list(shots.player_id) == ["B1"]
    pd.testing.assert_frame_equal(players, unchanged)


def test_reconstruct_without_a_ball_keeps_no_arcs():
    def run(**kw):
        return reconstruct(conform(None, "ball"), conform(None, "events"), conform(None, "players"), [], None,
                           load_config(), **kw)[4]  # fmt: skip

    assert run(keep_arcs=True) == {"arcs": []} and run() == {}
