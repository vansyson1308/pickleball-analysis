"""Contacts as the breaks between flights (docs/FLIGHT_BREAKS.md)."""

from __future__ import annotations

from itertools import combinations

import numpy as np
import pytest
from synth_helpers import IMAGE_SIZE, camera_matrix

from pickleball_analysis import load_config
from pickleball_analysis.calib.camera import Camera
from pickleball_analysis.events import flight_breaks as fb
from pickleball_analysis.events.hits import turns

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


def test_a_weak_break_needs_a_paddle_at_the_ball(cfg):
    weak = fb.Break(0.0, np.zeros(2), np.zeros(2), np.array([0.01, 0]), 0.01, 0.01, 0.3, np.zeros((4, 2)))
    assert not fb.accepted(weak, np.inf, cfg)
    assert fb.accepted(weak, 0.0, cfg)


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
