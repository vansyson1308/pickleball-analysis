"""F-M2-35: a person whose feet are below the frame is placed on the ground ray at the maximum-likelihood depth under
the height prior (+ box-width prior): unbiased within 0.15 m, p90 error <= 0.4 m, for the standard, high and low
cameras."""

from __future__ import annotations

import numpy as np
import pytest
from scenegen import Scene, builder_camera, scene_camera

from pickleball_analysis import load_config
from pickleball_analysis.track.candidates import make_candidates
from pickleball_analysis.types import Box


def _cams():
    return {
        "standard": Scene("x", {}, camera_height=2.5),
        "high": Scene("x", {}, camera_height=4.5),
        "low": Scene("x", {}, low_bottom=1.0),
    }


@pytest.mark.parametrize("cam_name", ["standard", "high", "low"])
def test_cut_box_foot_point_is_unbiased_on_every_camera(cam_name: str) -> None:
    sim, size = scene_camera(_cams()[cam_name])
    cam = builder_camera(sim, size)
    pc = load_config().players
    rng = np.random.default_rng(3)
    err = []
    for _ in range(400):
        x, y = rng.uniform(0.5, 5.5), rng.uniform(-3.0, 1.0)
        h = rng.normal(1.75, 0.08)
        foot = sim.project(np.array([[x, y, 0.0]]))[0]
        head = sim.project(np.array([[x, y, h]]))[0]
        if not (np.isfinite(foot).all() and foot[1] > size[1] + 5 and 0 < head[1] < size[1] - 40):
            continue  # only boxes cut by the bottom edge with the head visible
        w = 0.4 * (foot[1] - head[1])
        b = np.array([foot[0] - w / 2, head[1], foot[0] + w / 2, foot[1]]) + rng.normal(0, 2.0, 4)
        b = np.clip(b, 0, [size[0] - 1, size[1] - 1, size[0] - 1, size[1] - 1])
        if b[0] <= 5 or b[2] >= size[0] - 6:
            continue  # also cut at a side: no width information
        cands = make_candidates([Box(*b, 0.9)], cam, size, pc, None)
        if cands:
            err.append(np.hypot(cands[0].x - x, cands[0].y - y) * np.sign(cands[0].y - y))
    err = np.asarray(err)
    assert len(err) >= 40, f"too few cut boxes on the {cam_name} camera ({len(err)})"
    assert abs(np.mean(err)) <= 0.15, f"bias {np.mean(err):+.2f} m on the {cam_name} camera"
    assert np.quantile(np.abs(err), 0.9) <= 0.4, f"p90 {np.quantile(np.abs(err), 0.9):.2f} m"
