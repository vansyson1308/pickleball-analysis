"""Contacts as the breaks between flights (docs/FLIGHT_BREAKS.md)."""

from __future__ import annotations

import tracemalloc
from itertools import combinations

import numpy as np
import pandas as pd
import pytest
from synth_helpers import IMAGE_SIZE, camera_matrix

from pickleball_analysis import load_config
from pickleball_analysis.calib.camera import Camera
from pickleball_analysis.calib.timeline import CalibrationTimeline
from pickleball_analysis.events import flight_breaks as fb
from pickleball_analysis.events.hits import track_contacts, turns
from pickleball_analysis.io.tables import conform
from pickleball_analysis.types import Box, FrameDetections

DIAGONAL = float(np.hypot(*IMAGE_SIZE))
BODY = np.array([2.0, 1.0, 1.0])


@pytest.fixture(scope="module")
def cfg():
    return load_config()


@pytest.fixture(scope="module")
def camera():
    k = np.array([[1000, 0, 640], [0, 1000, 360], [0, 0, 1.0]])
    extrinsic = np.linalg.solve(k, camera_matrix())
    return Camera(k, extrinsic[:, :3], extrinsic[:, 3], IMAGE_SIZE)


@pytest.fixture(scope="module")
def prior(camera, cfg):
    return fb.flight_prior(camera, DIAGONAL, cfg)


def rally(camera, fps, noise_px=0.0, seed=0):
    """A dink over the net, its bounce, and the reply: contacts at .5, bounce where z reaches 0, reply .35 s later."""
    dt = 1 / 960
    p, v, t = np.array([2.0, 3.5, 1.0]), np.array([0.2, -5.0, 0.5]), 0.0
    rows, contacts, steps = [], [], {"hit": 0.5}
    while t < 2.2:
        if "hit" in steps and t >= steps["hit"]:
            contacts.append((t, "hit"))
            v = np.array([0.3, 7.5, 3.6])
            del steps["hit"]
        if v[2] < 0 and p[2] <= 0:
            contacts.append((t, "bounce"))
            v = v * [0.75, 0.75, -0.65]
            steps["reply"] = t + 0.35
        if "reply" in steps and t >= steps["reply"]:
            contacts.append((t, "hit"))
            v = np.array([-0.4, -8.0, 3.0])
            del steps["reply"]
        rows.append((t, *p))
        p = p + v * dt + 0.5 * dt**2 * np.array([0, 0, -9.81])
        v = v + dt * np.array([0, 0, -9.81])
        t += dt
    path = np.array(rows)[:: round(960 / fps)]
    uv = camera.project(path[:, 1:]) + np.random.default_rng(seed).normal(0, noise_px, (len(path), 2))
    return np.c_[np.arange(len(path)), path[:, 0], uv / DIAGONAL, np.ones(len(path))], contacts


@pytest.mark.parametrize("fps", [30, 60, 120])
def test_every_contact_is_found_once_at_its_time(camera, prior, cfg, fps):
    values, contacts = rally(camera, fps, noise_px=0.3)
    found = [b for b in fb.find_breaks(values, prior, 0.3 / DIAGONAL, cfg) if b.p > 0.5]
    assert len(contacts) == 3 and len(found) == 3
    np.testing.assert_allclose([b.t for b in found], [t for t, _ in contacts], atol=max(0.012, 0.5 / fps))
    assert min(b.p for b in found) > 0.9


def test_one_smooth_flight_has_no_break(camera, prior, cfg):
    t = np.arange(0, 1.0, 1 / 60)
    xyz = np.c_[2 + 0.3 * t, 2 + 9 * t, 1 + 4.6 * t - 4.905 * t**2]
    for seed in range(5):
        uv = camera.project(xyz) + np.random.default_rng(seed).normal(0, 1, (len(t), 2))
        values = np.c_[np.arange(len(t)), t, uv / DIAGONAL, np.ones(len(t))]
        assert not [b for b in fb.find_breaks(values, prior, 1 / DIAGONAL, cfg) if b.p > 0.5]


def test_a_pixel_of_noise_costs_fewer_contacts_than_the_local_tests(camera, prior, cfg):
    def changes(find):
        lost = extra = 0
        for seed in range(10):
            values, contacts = rally(camera, 60, noise_px=1.0, seed=seed)
            near = abs(np.array([find(values)]).reshape(-1, 1) - [t for t, _ in contacts]) < 0.05
            assert near[:, :2].any(axis=0).all()  # the near hit and the bounce are plain; the far reply is faint
            lost += int((~near.any(axis=0)).sum())
            extra += int((~near.any(axis=1)).sum())
        return lost, extra

    lost, extra = changes(lambda v: [b.t for b in fb.find_breaks(v, prior, 1 / DIAGONAL, cfg) if b.p > 0.5])
    assert lost <= 5 and extra <= 1
    assert lost + extra < sum(changes(lambda v: [c.t for c in turns(v, cfg)]))


def test_probability_is_the_sum_over_every_segmentation():
    rng = np.random.default_rng(3)
    n = 8
    t = np.cumsum(rng.uniform(0.01, 0.04, n))
    log_e = np.where(np.arange(n)[:, None] + np.arange(n) < n, rng.normal(0, 2, (n, n)), -np.inf)
    hazard = fb.Hazard(t, 3.0)
    weights, cuts = [], []
    for k in range(n):
        for inner in combinations(range(1, n), k):
            edges = [0, *inner, n]
            flights = [(a, b - 1) for a, b in zip(edges, edges[1:], strict=False)]
            w = sum(log_e[a, b - a] + hazard.flight(a, b) for a, b in flights) + sum(hazard.cut[j] for j in inner)
            weights.append(w)
            cuts.append([j in inner for j in range(n)])
    weights = np.exp(np.array(weights) - max(weights))
    expected = weights @ np.array(cuts) / weights.sum()
    np.testing.assert_allclose(fb.break_probability(log_e, hazard), expected, atol=1e-9)


def test_noise_is_measured_from_the_track_itself(camera, cfg):
    floor = cfg.hits.noise_diag * DIAGONAL
    for px in (1.0, 2.0):
        paths = [rally(camera, 60, noise_px=px, seed=s)[0] for s in range(4)]
        assert fb.track_noise(paths, cfg) * DIAGONAL == pytest.approx(max(px, floor), rel=0.2)
    assert fb.track_noise([], cfg) == cfg.hits.noise_diag


def _break(camera, xyz, before, after, cfg):
    """The break that a ball at `xyz` with these 3-D velocities shows."""
    j = fb._pixels_per_metre(camera, np.asarray(xyz, float)) / DIAGONAL
    uv = camera.project([xyz])[0] / DIAGONAL
    return fb.Break(0.0, uv, j @ before, j @ after, 1e-3, 1e-3, 1.0, np.zeros((4, 2)))


def test_the_floor_keeps_speed_and_turns_the_fall_around(camera, cfg):
    fall = np.array([0.3, -5.0, -4.0])
    bounce = _break(camera, [2.0, 1.4, 0.0], fall, fall * [0.75, 0.75, -0.65], cfg)
    struck = _break(camera, [2.0, 1.4, 0.9], fall, np.array([-0.5, 9.0, 2.0]), cfg)
    far = np.inf
    assert fb.kind(bounce, camera, DIAGONAL, 0.4, far, BODY, cfg) == "bounce"
    assert fb.kind(struck, camera, DIAGONAL, 0.4, far, BODY, cfg) == "hit"
    assert fb.kind(bounce, camera, DIAGONAL, 5.0, far, BODY, cfg) == "bounce"  # out of everyone's reach


def test_the_net_is_not_a_contact(camera, cfg):
    into, drop = np.array([0.2, 9.0, 0.0]), np.array([0.05, -0.3, -1.0])
    stopped = _break(camera, [3.0, 6.7, 0.6], into, drop, cfg)
    assert fb.stopped_by_net(stopped, camera, DIAGONAL)
    assert fb.kind(stopped, camera, DIAGONAL, 5.0, np.inf, BODY, cfg) is None


def test_an_unlikely_break_needs_a_paddle_at_the_ball(cfg):
    turn = fb.Break(0.0, np.zeros(2), np.zeros(2), np.array([0.1, 0]), 0.01, 0.01, 0.3, np.zeros((4, 2)))
    assert not fb.accepted(turn, np.inf, cfg)
    assert fb.accepted(turn, 0.0, cfg)
    turn.after = np.array([0.01, 0])  # no significant change of velocity
    assert not fb.accepted(turn, 0.0, cfg)


def scene(camera, seconds, xyz_at, noise_px, paddle=None, seed=0, hidden=()):
    """A stream at 60 fps with one tagged player standing at (2, 1)."""
    rng, stream, rows = np.random.default_rng(seed), [], []
    foot = camera.ground_to_image([[2, 1]])[0]
    for frame in range(round(60 * seconds)):
        t = frame / 60
        u, v = camera.project([xyz_at(t)])[0] + rng.normal(0, noise_px, 2)
        balls = [] if frame in hidden else [Box(u - 5, v - 5, u + 5, v + 5, 0.9)]
        paddles = []
        if paddle is not None:
            a, b = camera.project([paddle])[0]
            paddles = [Box(a - 12, b - 12, a + 12, b + 12, 0.9)]
        stream.append(FrameDetections(frame, t, None, [], balls, paddles))
        rows.append(dict(frame=frame, t=t, player_id="p", u=foot[0], v=foot[1], x=2, y=1))
    timeline = CalibrationTimeline(IMAGE_SIZE)
    timeline.manual = camera
    return stream, conform(pd.DataFrame(rows), "players"), timeline


@pytest.mark.parametrize("sway", [0.03, 0.1])
def test_a_ball_held_beside_the_paddle_is_not_a_stream_of_hits(camera, cfg, sway):
    def held(t):
        return [2 + sway * np.sin(5.7 * t), 1.0, 1 + 0.6 * sway * np.sin(8.2 * t)]

    for seed in range(3):
        args = scene(camera, 4, held, 0.7, paddle=[2.05, 1, 1], seed=seed)
        assert len(track_contacts(*args, IMAGE_SIZE, cfg)[1]) <= 2


def test_missing_samples_follow_both_sides_of_the_contact(camera, cfg):
    def struck(t):
        return [2.0, 1 + 4 * abs(t - 0.5), 1.0]

    hidden = range(27, 33)
    ball, events, _ = track_contacts(*scene(camera, 1, struck, 0.2, hidden=hidden), IMAGE_SIZE, cfg)
    assert list(events.type) == ["hit"]
    filled = ball[ball.source == "interp"]
    assert set(filled.frame) == set(hidden)
    truth = camera.project([struck(t) for t in filled.t])
    assert np.linalg.norm(filled[["u", "v"]].to_numpy() - truth, axis=1).max() < 3


def test_a_long_track_does_not_need_a_table_of_its_samples_squared(camera, prior, cfg):
    values, contacts = rally(camera, 60, noise_px=0.3)
    turns_, n = 80, len(values)  # three minutes without a gap
    long = np.tile(values, (turns_, 1))
    long[:, 0] = np.arange(len(long))
    long[:, 1] = np.arange(len(long)) / 60
    tracemalloc.start()
    found = fb.clusters(long[:, 1], np.tile(np.eye(1, n, 30)[0], turns_), 0.04, 0.05)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert len(found) == turns_ and peak < 20e6
    assert len(contacts) * 20 <= len(fb.find_breaks(long[: 20 * n], prior, 0.3 / DIAGONAL, cfg))


def test_evidence_is_the_gaussian_density_of_the_samples(camera, prior):
    values, _ = rally(camera, 60, noise_px=0.5)
    t, uv = values[:12, 1], values[:12, 2:4]
    sigma = np.linspace(1, 2, 12) / DIAGONAL
    log_e, _ = fb.evidence(t, uv, sigma, prior, 2.0)
    for i, j in [(0, 11), (3, 9), (5, 5)]:
        x = (t[i : j + 1] - t[i])[:, None] ** fb.POWERS
        expected = 0.0
        for axis in range(2):
            cov = x @ np.linalg.inv(prior.precision[axis]) @ x.T + np.diag(sigma[i : j + 1] ** 2)
            residual = uv[i : j + 1, axis] - x @ prior.mean[axis]
            expected -= 0.5 * (residual @ np.linalg.solve(cov, residual) + np.linalg.slogdet(2 * np.pi * cov)[1])
        assert log_e[i, j - i] == pytest.approx(expected, abs=1e-3)


def test_a_fast_ball_is_measured_less_exactly(cfg):
    t = np.arange(20) / 60
    slow, fast = (np.c_[v * t, 0 * t] for v in (0.0, 3.0))
    assert fb.sample_noise(t, slow, 1e-3, cfg.flights.blur) == pytest.approx(1e-3)
    assert fb.sample_noise(t, fast, 1e-3, cfg.flights.blur) == pytest.approx(np.hypot(1e-3, 0.05 * 3 / 60))


def test_two_breaks_close_together_stay_two():
    t = np.arange(40) / 60
    p = np.zeros(40)
    p[[20, 23]] = 0.95
    found = fb.clusters(t, p, 0.04, 0.05)
    assert [round(m, 2) for _, m in found] == [0.95, 0.95] and len(found) == 2


def test_local_tests_stay_without_a_3d_camera_or_when_asked_for(camera, cfg):
    old = load_config()
    old["flights"]["breaks"] = "local"
    assert fb.segmented(camera, cfg)
    assert not fb.segmented(camera, old)
    assert not fb.segmented(object(), cfg)
    old["flights"]["breaks"] = "Segmented"
    with pytest.raises(ValueError, match="flights.breaks"):
        track_contacts(*scene(camera, 0.2, lambda t: [2, 1, 1], 0.1), IMAGE_SIZE, old)
