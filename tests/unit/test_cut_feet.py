"""F-M2-35 (criteria per QC round-7 answer): a person whose feet are below the frame is placed on the ground ray at
the posterior mean depth under the height + box-width priors. Every camera: |bias| <= 0.15 m and the reported
sigma is calibrated (85-95 % of |err| <= 1.645 sigma); standard and high cameras: single-frame p90 <= 0.4 m; low
camera: tracked rows p90 <= 0.4 m (single frames cannot reach it: the head ray is almost flat)."""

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
    err, sig = [], []
    for _ in range(400):
        x, y = rng.uniform(0.5, 5.5), rng.uniform(-3.0, 1.0)
        h = rng.normal(1.75, 0.08)
        foot = sim.project(np.array([[x, y, 0.0]]))[0]
        head = sim.project(np.array([[x, y, h]]))[0]
        if not (np.isfinite(foot).all() and foot[1] > size[1] + 5 and 0 < head[1] < size[1] - 40):
            continue  # only boxes cut by the bottom edge with the head visible
        w = rng.normal(0.7, 0.10) / h * (foot[1] - head[1])  # box width drawn from the width prior
        b = np.array([foot[0] - w / 2, head[1], foot[0] + w / 2, foot[1]]) + rng.normal(
            0, 4.0, 4
        )  # = meas_sigma_px (calibration)
        b = np.clip(b, 0, [size[0] - 1, size[1] - 1, size[0] - 1, size[1] - 1])
        if b[0] <= 5 or b[2] >= size[0] - 6:
            continue  # also cut at a side: no width information
        cands = make_candidates([Box(*b, 0.9)], cam, size, pc, None)
        if cands:
            c = cands[0]
            d = np.array([c.x - x, c.y - y])
            err.append(np.hypot(*d) * np.sign(d[1]))
            # The unknown cut-foot depth is a scalar along the ground ray. Test its
            # marginal coverage, not chi2_2 coverage: the transverse covariance
            # includes a conservative model floor absent from this ideal-camera fixture.
            base = cam.image_to_ground(np.array([[c.u, c.v]]))[0]
            ray = np.array([c.x, c.y]) - base
            ray /= np.linalg.norm(ray)
            sig.append(abs(float(d @ ray)) / np.sqrt(float(ray @ c.cov @ ray)))
    err, sig = np.asarray(err), np.asarray(sig)
    assert len(err) >= 40, f"too few cut boxes on the {cam_name} camera ({len(err)})"
    assert abs(np.mean(err)) <= 0.15, f"bias {np.mean(err):+.2f} m on the {cam_name} camera"
    # For one Gaussian depth, P(|Z| <= Phi^-1(0.95)) = 0.90.
    # sqrt(chi2_1(0.90)) = 1.64485; the original 2.146 was a two-dimensional quantile.
    inside = float(np.mean(sig <= 1.6448536269514722))
    assert 0.85 <= inside <= 0.95, f"sigma not calibrated on the {cam_name} camera: {inside:.0%} within 1.645"
    if cam_name != "low":
        assert np.quantile(np.abs(err), 0.9) <= 0.4, f"p90 {np.quantile(np.abs(err), 0.9):.2f} m"


def test_low_camera_tracked_rows_p90_within_04_m() -> None:
    """Low camera: tracked near players (feet often below the frame) are within 0.4 m (p90) of their true path."""
    import scenegen as G

    sc = G.generate("match", 5)
    sc.low_bottom, sc.box_sigma_px = 1.0, 2.0
    df = G.run(sc)
    errs = []
    for k in ("nL", "nR"):
        path = sc.persons[k].path
        own = [
            pid
            for pid, g in df.groupby("player_id")
            if np.median(np.hypot(*(g[["x", "y"]].to_numpy() - path[g["frame"].to_numpy()]).T)) < 0.5
        ]
        for pid in own:
            g = df[df["player_id"] == pid]
            errs.extend(np.hypot(*(g[["x", "y"]].to_numpy() - path[g["frame"].to_numpy()]).T).tolist())
    assert errs and np.quantile(errs, 0.9) <= 0.4, f"tracked p90 {np.quantile(errs, 0.9):.2f} m"
