"""Calibration audit from a metric depth model (calib.depth_check, docs/METRIC3D.md §5). No weights: the depth model
is replaced by an exact rendering of the court plane, read 30 % too large (MoGe-2's metric scale error)."""

from __future__ import annotations

import copy

import numpy as np
import pytest
from synth_helpers import IMAGE_SIZE, make_stream

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.calib.depth_check import (
    calibrated_pitch_deg,
    court_grid,
    court_rulers,
    depth_check,
    fit_plane,
    measure,
    pick_frame,
)
from pickleball_analysis.metric3d.depth import DepthResult, postprocess, view_plane_uv

FPS = 30.0
DOWN = 8  # the fake depth map is 1/8 of the image


@pytest.fixture(scope="module")
def match():
    players = {"p1": [(1.5, 2.0)] * 60, "p2": [(4.5, 2.0)] * 60, "p3": [(1.5, 11.0)] * 60, "p4": [(4.5, 11.0)] * 60}
    stream, _ = make_stream(players, 60, FPS)
    return analyze_detections(iter(stream), FPS, IMAGE_SIZE)


def render_ground(cam, k: float = 1.3) -> DepthResult:
    """The ground plane z = 0 seen by `cam`, as a depth model would return it, every length × k."""
    w, h = IMAGE_SIZE[0] // DOWN, IMAGE_SIZE[1] // DOWN
    u, v = np.meshgrid(np.arange(w) * DOWN, np.arange(h) * DOWN)
    c, rays = cam.ray(np.c_[u.ravel(), v.ravel()].astype(float))
    with np.errstate(divide="ignore", invalid="ignore"):
        s = -c[2] / rays[:, 2]
    ok = s > 0
    xw = c + s[:, None] * rays
    pc = xw @ cam.R.T + cam.t
    pc[~ok] = np.nan
    pts = (pc * k).reshape(h, w, 3)
    K = cam.K.copy()
    K[:2] /= DOWN
    mask = ok.reshape(h, w)
    return DepthResult(pts, pts[..., 2].copy(), mask, K, k, 1.0)


class FakeModel:
    def __init__(self, res: DepthResult) -> None:
        self.res = res

    def __call__(self, rgb):
        return self.res


def test_rulers_and_grid_are_inside_the_image(match) -> None:
    cam = match.camera
    rs = court_rulers(cam)
    assert len(rs) >= 6
    assert all(L > 0 and np.isfinite(seg).all() for _, seg, L in rs)
    assert len(court_grid(cam)) >= 40


def test_plane_fit_drops_outliers() -> None:
    rng = np.random.default_rng(0)
    p = np.c_[rng.uniform(-5, 5, (200, 2)), np.full(200, 3.0)]
    p[:10, 2] += 5.0
    n, d = fit_plane(p)
    assert abs(n[2]) == pytest.approx(1.0, abs=1e-6) and abs(d) == pytest.approx(3.0, abs=1e-6)


def test_depth_model_agrees_with_a_correct_calibration(match) -> None:
    cam, cfg = match.camera, load_config()
    out = measure(np.zeros((IMAGE_SIZE[1], IMAGE_SIZE[0], 3), np.uint8), cam, FakeModel(render_ground(cam)), cfg)
    assert out["ok"] and out["consistent"] and out["off"] == []
    assert out["depth_correction_s"] == pytest.approx(1 / 1.3, rel=0.02)
    assert out["depth"]["camera_height_m"] == pytest.approx(cam.center[2], rel=0.03)
    assert out["depth"]["focal_px"] == pytest.approx(cam.focal, rel=1e-6)
    assert out["depth"]["pitch_deg"] == pytest.approx(calibrated_pitch_deg(cam), abs=0.5)


def test_depth_model_flags_a_wrong_focal(match) -> None:
    cam, cfg = match.camera, load_config()
    wrong = copy.deepcopy(cam)
    wrong.K[0, 0] = wrong.K[1, 1] = cam.focal * 1.25
    out = measure(np.zeros((IMAGE_SIZE[1], IMAGE_SIZE[0], 3), np.uint8), wrong, FakeModel(render_ground(cam)), cfg)
    assert out["ok"] and out["consistent"] is False and "focal_px" in out["off"]


def test_depth_check_is_opt_in_and_reports_failures(match, tmp_path) -> None:
    import cv2

    cfg = load_config()
    assert depth_check("x.mp4", match.camera, 0, cfg) is None  # off by default
    cfg.depth_check.enabled = True
    assert depth_check("x.mp4", None, 0, cfg)["ok"] is False
    cfg.depth_check.model_path = str(tmp_path / "missing.onnx")
    out = depth_check("x.mp4", match.camera, 0, cfg)
    assert out["ok"] is False and "depth model" in out["reason"]
    video = tmp_path / "v.mp4"
    vw = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), FPS, IMAGE_SIZE)
    for _ in range(3):
        vw.write(np.zeros((IMAGE_SIZE[1], IMAGE_SIZE[0], 3), np.uint8))
    vw.release()
    out = depth_check(video, match.camera, 1, cfg, model=FakeModel(render_ground(match.camera)))
    assert out["ok"] and out["frame"] == 1 and out["consistent"]
    assert pick_frame(match.calib_timeline) is not None


def test_moge_postprocess_roundtrip() -> None:
    """The numpy port of MoGe-2's post-processing recovers depth and focal from its affine output."""
    w, h, f = 96, 64, 1.4
    uv = view_plane_uv(w, h)
    z = 8.0 + 0.04 * np.arange(h)[:, None] + np.zeros((1, w))
    xyz = np.stack([uv[..., 0] / f * z, uv[..., 1] / f * z, z], axis=-1)
    aff = xyz / 2.0
    aff[..., 2] -= 0.9
    res = postprocess(aff, None, 2.0)
    assert res.focal_rel == pytest.approx(f, rel=1e-3)
    assert np.nanmax(np.abs(res.depth - z) / z) < 2e-3
