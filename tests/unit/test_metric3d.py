"""metric3d (MAGE rulers, WildTrack3D lift / RTS smoother / temporal metrics) on synthetic data with known truth,
and the players' stature scale audit (calib.scale_check) on the synthetic pipeline."""

from __future__ import annotations

import numpy as np
import pytest
from synth_helpers import IMAGE_SIZE, make_stream

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.calib.scale_check import heights_on_plane, scale_check
from pickleball_analysis.detect.pose import player_boxes
from pickleball_analysis.metric3d import (
    Ruler,
    center_jitter,
    depth_anchor_center,
    estimate_scale,
    plane_depth,
    relative_motion_error,
    rts_smooth,
    sample_stats,
    segment_spans_object,
)
from pickleball_analysis.technique.body import plane_heights

FPS = 30.0


def test_eq5_sample_stats() -> None:
    mu, lam2, nu = sample_stats([1.0, np.e, np.e**2])
    assert mu == pytest.approx(1.0) and nu == 2.0 and lam2 == pytest.approx(4 / 6 * 2.0)


def test_rulers_reject_outlier_and_shrink_uncertainty() -> None:
    rng = np.random.default_rng(0)
    s_true = 0.004
    lengths = [1.22, 0.9, 1.5, 2.0, 0.6, 1.1]
    rs = [Ruler(f"r{i}", L / s_true * np.exp(rng.normal(0, 0.02)), "known", (L,)) for i, L in enumerate(lengths)]
    rs.append(Ruler("wrong", 1.0 / s_true * 1.6, "known", (1.0,)))
    est = estimate_scale(rs)
    assert est.outliers == ["wrong"]
    assert est.scale == pytest.approx(s_true, rel=0.03)
    assert est.log_std < estimate_scale(rs[:1]).log_std / 2


def test_fewer_than_four_rulers_keep_all() -> None:
    est = estimate_scale([Ruler("a", 100.0, "known", (1.0,)), Ruler("b", 100.0, "known", (1.1,))])
    assert est.outliers == [] and est.scale == pytest.approx(np.sqrt(0.01 * 0.011), rel=1e-4)


def test_s1_segment_spans() -> None:
    pts = np.array([[0.0, 0.0], [10.0, 1.0], [5.0, -1.0]])
    assert segment_spans_object(pts, np.array([0.0, 0.0]), np.array([10.0, 0.0]))
    assert not segment_spans_object(pts, np.array([0.0, 0.0]), np.array([5.0, 0.0]))


K = np.array([[1000.0, 0, 640], [0, 1000.0, 360], [0, 0, 1]])


def test_eq4_depth_anchor_recovers_centre() -> None:
    c_true = np.array([0.4, -0.2, 6.0])
    uv = (K @ c_true)[:2] / c_true[2]
    depth = np.full((720, 1280), np.nan)
    mask = np.zeros((720, 1280), bool)
    mask[300:420, 600:760] = True
    depth[mask] = 6.0
    depth[300, 600:760] = 50.0  # background bleed on the mask's edge: eroded away
    c, z = depth_anchor_center(depth, mask, K, uv)
    assert z == pytest.approx(6.0) and np.allclose(c, c_true)


def test_plane_depth_ground_points() -> None:
    rm = np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]])
    t = -rm @ np.array([0.0, -10.0, 1.5])
    xw = np.array([[1.0, 2.0, 0.0], [-2.0, 5.0, 0.0]])
    xc = xw @ rm.T + t
    uv = (xc @ K.T)[:, :2] / xc[:, 2:]
    assert np.allclose(plane_depth(K, rm, t, uv), xc[:, 2])


def _track(seed: int):
    rng = np.random.default_rng(seed)
    t = np.arange(120) / FPS
    truth = np.stack([2.0 * t + 0.5 * np.sin(1.3 * t), 0.3 * t**2], 1)
    return t, truth, truth + rng.normal(0, 0.05, truth.shape)


def test_rts_robust_inflation_beats_plain_with_outliers() -> None:
    t, truth, z = _track(3)
    z[[20, 50, 51, 90]] += np.array([1.5, -1.2])
    plain = rts_smooth(z, t, 0.05**2, 1.0, robust=False)
    robust = rts_smooth(z, t, 0.05**2, 1.0)
    rmse = lambda x: np.sqrt(np.mean((x - truth) ** 2))  # noqa: E731
    assert robust.inflated.sum() >= 4 and rmse(robust.x) < 0.7 * rmse(plain.x)
    assert center_jitter(robust.x, 1.0) < 0.2 * center_jitter(z, 1.0)
    assert relative_motion_error(robust.x, truth) < 0.5 * relative_motion_error(z, truth)


def test_eq6_and_jitter_invariances() -> None:
    p = np.cumsum(np.ones((10, 3)), 0)
    assert relative_motion_error(p + 5.0, p) == 0.0
    assert center_jitter(p, 2.0) == pytest.approx(0.0)


def _players(n: int) -> dict[str, list[tuple[float, float]]]:
    return {
        "p1": [(1.5, 2.0 + 0.01 * i) for i in range(n)],
        "p2": [(4.5, 2.0)] * n,
        "p3": [(1.5, 11.0)] * n,
        "p4": [(4.5, 11.0 - 0.01 * i) for i in range(n)],
    }


@pytest.fixture(scope="module")
def match():
    stream, _ = make_stream(_players(120), 120, FPS)
    return analyze_detections(iter(stream), FPS, IMAGE_SIZE), stream


def test_vectorised_heights_match_plane_heights(match) -> None:
    m, _ = match
    cam = m.camera
    feet = np.array([[1.5, 2.0], [4.5, 11.0]])
    uv = cam.project(np.c_[feet, [1.75, 1.75]])
    assert np.allclose(
        heights_on_plane(cam, uv, feet), [plane_heights(cam, uv[i : i + 1], feet[i])[0] for i in range(2)]
    )


def test_scale_check_on_synthetic_players(match) -> None:
    m, stream = match
    sc = m.metrics["calibration"]["scale_check"]
    # the synthetic players are 1.75 m boxes: ratio = prior 1.72 / 1.75, with a std near 0.06 / sqrt(4)
    assert sc["n_players"] == 4 and sc["outliers"] == [] and sc["consistent"] is True
    assert sc["ratio"] == pytest.approx(1.72 / 1.75, rel=0.01)
    assert 0.02 < sc["rel_std"] < 0.04
    assert all(h == pytest.approx(1.75, abs=0.02) for h in sc["standing_height_m"].values())


def test_scale_check_flags_a_wrong_scale(match) -> None:
    """Boxes 30 % taller than the calibrated camera allows = a camera whose metres are 30 % short."""
    m, stream = match
    cfg = load_config()
    boxes = player_boxes(m.players, list(stream), cfg)
    boxes["y1"] = boxes.y2 - 1.3 * (boxes.y2 - boxes.y1)
    sc = scale_check(m.players, boxes, m.calib_timeline.at, cfg)
    assert sc["consistent"] is False and sc["ratio"] == pytest.approx(1.72 / (1.3 * 1.75), rel=0.03)


def test_scale_check_needs_frames(match) -> None:
    m, stream = match
    cfg = load_config()
    cfg.scale_check.min_boxes = 10_000
    assert scale_check(m.players, player_boxes(m.players, list(stream), cfg), m.calib_timeline.at, cfg) is None
