"""Extra image-plane contacts require both a separate impulse and a physically consistent contact pixel."""

from types import SimpleNamespace

import numpy as np
import pytest

from pickleball_analysis import load_config
from pickleball_analysis.events.contact_turns import fit_break, local_breaks


@pytest.mark.parametrize(("paddle_x", "expected"), [(420.0, 0), (390.0, 1)])
def test_occluded_turn_uses_the_fitted_ball_at_the_paddle(paddle_x, expected):
    frames = np.arange(37)
    times = frames / 60
    contact = 18
    dt = times - times[contact]
    seen = np.flatnonzero(np.abs(frames - contact) >= 6)
    # On either side of the gap the ball is to the right. At the reversal it is 30 px left
    # of the connecting chord, wider than the paddle-face tolerance at this player's depth.
    points = np.c_[0.4 + 0.3 * np.abs(dt[seen]), np.full(len(seen), 0.4)]
    part = np.c_[seen, times[seen], points, np.ones(len(seen))]
    reach = SimpleNamespace(
        ids=["net-player"],
        nearest=lambda i, uv: (np.zeros(len(i)), np.zeros(len(i), dtype=int)),
        scale=np.full((len(times), 1), 50.0),
    )
    faces = {contact: [(0, np.array([paddle_x, 400.0]), np.array([10.0, 0.0]))]}
    candidates = local_breaks(part, [], reach, times, frames, 1000.0, load_config(), faces)
    assert len(candidates) == expected
    if expected:
        bend, kind, who, i = candidates[0]
        assert (kind, who, i) == ("hit", 0, contact)
        np.testing.assert_allclose(bend.uv * 1000, [400, 400], atol=0.01)


def test_simultaneous_fit_recovers_floor_before_paddle_only_when_the_path_turns_twice():
    cfg = load_config()
    t = np.arange(-15, 16) / 60
    paddle_clock = 4 / 60
    base = [0.41, 0.52] + t[:, None] * [0.12, 0.65] + t[:, None] ** 2 * [-0.08, 0.22]
    paddle_only = base + np.maximum(0, t - paddle_clock)[:, None] * [-0.86, -0.27]
    with_floor = paddle_only + np.maximum(0, t)[:, None] * [0.0, -0.77]

    assert fit_break(0.0, paddle_clock, t, paddle_only, True, cfg) is None
    gain, turn = fit_break(0.0, paddle_clock, t, with_floor, True, cfg)
    assert gain > 0
    np.testing.assert_allclose(turn.uv, [0.41, 0.52], atol=1e-9)
    np.testing.assert_allclose(turn.velocity_before, [0.12, 0.65], atol=1e-9)
    np.testing.assert_allclose(turn.velocity_after, [0.12, -0.12], atol=1e-9)


@pytest.mark.parametrize(("fps", "gap"), [(30, 5), (60, 4)])
def test_candidate_window_includes_floor_several_frames_before_hit(fps, gap):
    # Orthographic side view, with one metre = 100 px in each horizontal direction.
    def project(xyz):
        x, y, z = np.asarray(xyz).T
        return np.column_stack((100 * x, 100 * (y - z)))

    mapper = SimpleNamespace(image_to_ground=lambda uv: np.asarray(uv) / 100, project=project)
    frames = np.arange(fps + 1)
    t = (frames - fps // 2) / fps
    floor, paddle = fps // 2, fps // 2 + gap
    player = np.array([4.1, 5.2, 1.0])
    reach = SimpleNamespace(
        ids=["receiver"],
        nearest=lambda i, uv: (np.zeros(len(i)), np.zeros(len(i), dtype=int)),
        timeline=SimpleNamespace(at=lambda frame: mapper),
        centers=np.tile(player, (len(t), 1, 1)),
        scale=np.full((len(t), 1), 100.0),
    )
    points = [0.41, 0.52] + t[:, None] * [0.12, 0.65] + np.maximum(0, t)[:, None] * [0.0, -0.77]
    points += np.maximum(0, t - t[paddle])[:, None] * [-0.86, -0.27]
    part = np.c_[frames, t, points, np.ones(len(t))]
    known_hit = SimpleNamespace(t=t[paddle], velocity_before=np.array([0.12, -0.12]))
    candidates = local_breaks(part, [(known_hit, "hit", 0, paddle)], reach, t, frames, 1000.0, load_config(), {})
    assert [(kind, i) for _, kind, _, i in candidates] == [("bounce", floor)]


def test_small_turn_that_stays_on_the_paddle_is_not_a_departing_ball():
    cfg = load_config()
    frames = np.arange(37)
    contact = len(frames) // 2
    times = (frames - contact) / 60
    points = np.c_[0.4 + 0.05 * np.abs(times), np.full(len(times), 0.4)]
    part = np.c_[frames, times, points, np.ones(len(times))]
    reach = SimpleNamespace(
        ids=["net-player"],
        nearest=lambda i, uv: (np.zeros(len(i)), np.zeros(len(i), dtype=int)),
        scale=np.full((len(times), 1), 100.0),
    )
    faces = {contact: [(0, np.array([390.0, 400.0]), np.array([10.0, 0.0]))]}
    # A measurable reversal on the hand can belong to a carried ball. The seen ball
    # travels 10 px during the fit window, inside a 15 px paddle face.
    assert fit_break(0.0, None, times, points, False, cfg) is not None
    assert local_breaks(part, [], reach, times, frames, 1000.0, cfg, faces) == []
