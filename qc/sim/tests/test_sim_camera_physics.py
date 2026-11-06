"""Sanity of the QC camera model and ball physics."""

import numpy as np
import pytest

from qc.sim import physics as ph
from qc.sim.camera import (
    BACK_RANGE,
    HEIGHT_RANGE,
    HFOV_RANGE,
    LATERAL_RANGE,
    court_kps_px,
    kps_visible,
    make_camera,
    mirror_kps,
    random_cameras,
    sample_points_3d,
)
from qc.sim.court import CENTER_X, COURT_KPS_WORLD, COURT_L, COURT_W, MIRROR_PERMS, NET_Y, net_height


def test_keypoint_table_matches_spec():
    assert COURT_KPS_WORLD.shape == (14, 3)
    assert np.allclose(COURT_KPS_WORLD[0], [0, 13.4112, 0])
    assert np.allclose(COURT_KPS_WORLD[2], [6.096, 0, 0])
    assert np.allclose(COURT_KPS_WORLD[9], [3.048, 8.8392, 0])
    assert np.allclose(COURT_KPS_WORLD[13], [6.096, 6.7056, 0])
    assert np.allclose(COURT_KPS_WORLD[:, 2], 0)


def test_net_height_model():
    assert net_height(CENTER_X) == pytest.approx(0.8636)
    assert net_height(0.0) == pytest.approx(0.9144)
    assert net_height(COURT_W) == pytest.approx(0.9144)


def test_random_cameras_in_ranges_and_see_court():
    cams = random_cameras(60, seed=0)
    for c in cams:
        p = c.params
        assert HEIGHT_RANGE[0] <= p["height"] <= HEIGHT_RANGE[1]
        assert BACK_RANGE[0] <= p["back"] <= BACK_RANGE[1]
        assert LATERAL_RANGE[0] <= p["lateral"] <= LATERAL_RANGE[1]
        assert HFOV_RANGE[0] <= p["hfov"] <= HFOV_RANGE[1]
        C = c.center
        assert C[1] == pytest.approx(-p["back"])
        assert C[2] == pytest.approx(p["height"])
        assert C[0] == pytest.approx(CENTER_X + p["lateral"])
        # square pixels, principal point at the centre, rotation orthonormal
        assert c.K[0, 0] == pytest.approx(c.K[1, 1])
        assert c.K[0, 2] == pytest.approx(960) and c.K[1, 2] == pytest.approx(540)
        assert np.allclose(c.R @ c.R.T, np.eye(3), atol=1e-9)
        assert np.linalg.det(c.R) == pytest.approx(1.0)
        # looking at the court centre
        uv = c.project([[CENTER_X, NET_Y, 0.0]])[0]
        assert np.allclose(uv, [960, 540], atol=1e-6)
        assert kps_visible(c).all()
    # the hfov range is actually covered
    hf = [c.params["hfov"] for c in cams]
    assert min(hf) < 62 and max(hf) > 85


def test_projection_round_trip_ground():
    c = make_camera(4.0, 3.0, 1.0, 75.0)
    rng = np.random.default_rng(1)
    pts = np.c_[rng.uniform(0, COURT_W, 50), rng.uniform(0, COURT_L, 50)]
    uv = c.project(np.c_[pts, np.zeros(50)])
    back = c.ground_from_pixel(uv)
    assert np.abs(back - pts).max() < 1e-7


def test_projection_depth_and_behind_camera():
    c = make_camera()
    pts = sample_points_3d(20, seed=2)
    assert (c.depth(pts) > 0).all()
    behind = c.center + np.array([0, -5.0, 0])
    assert np.isnan(c.project([behind])).all()


def test_kp_noise_and_conf():
    c = make_camera(5.0, 5.0, 0.0, 80.0, target=(CENTER_X, 3.5, 0.0))  # default scenario camera
    rng = np.random.default_rng(0)
    kps = np.stack([court_kps_px(c, rng, 1.5, 0.9) for _ in range(400)])
    ideal = c.project(COURT_KPS_WORLD)
    err = kps[:, :, :2] - ideal[None]
    assert np.std(err) == pytest.approx(1.5, rel=0.1)
    assert np.allclose(kps[:, :, 2], 0.9)


def test_mirror_permutations():
    for _name, perm in MIRROR_PERMS.items():
        assert sorted(perm.tolist()) == list(range(14))
    lr, tb, both = MIRROR_PERMS["lr"], MIRROR_PERMS["tb"], MIRROR_PERMS["both"]
    assert (lr[lr] == np.arange(14)).all() and (tb[tb] == np.arange(14)).all()
    W = COURT_KPS_WORLD
    # lr relabelling = reflection X -> W - X; tb = Y -> L - Y; both = 180 deg rotation about the centre
    assert np.allclose(W[lr], np.c_[COURT_W - W[:, 0], W[:, 1], W[:, 2]])
    assert np.allclose(W[tb], np.c_[W[:, 0], COURT_L - W[:, 1], W[:, 2]])
    assert np.allclose(W[both], np.c_[COURT_W - W[:, 0], COURT_L - W[:, 1], W[:, 2]])
    k = np.arange(42, dtype=float).reshape(14, 3)
    assert np.allclose(mirror_kps(k, "lr")[0], k[1])


def test_solve_launch_hits_target_with_drag():
    for T in (0.6, 1.0, 1.8):
        v = ph.solve_launch((3.0, -0.3, 0.7), (1.5, 11.0), T)
        p, _ = ph.fly_free((3.0, -0.3, 0.7), v, T)
        assert np.allclose(p, [1.5, 11.0, 0.0], atol=5e-3)


def test_bounce_restitution_and_friction():
    fl = ph.simulate((1.0, 1.0, 1.0), (0.0, 5.0, 0.0), 0.0, 3.0, max_bounces=2, stop_after_bounces=2)
    assert len(fl.bounces) >= 2
    tb = fl.bounces[0][0]
    i = int(np.searchsorted(fl.t, tb))  # exact contact sample (incoming velocity), next = outgoing
    vz_in = fl.v[i, 2]
    vz_out = fl.v[i + 1, 2]
    assert vz_out == pytest.approx(-ph.RESTITUTION * vz_in, rel=1e-6)
    assert np.hypot(*fl.v[i + 1, :2]) < np.hypot(*fl.v[i, :2])  # friction
    assert fl.p[:, 2].min() >= -1e-9
    # ground contact at z = 0
    z_at_b = np.interp(tb, fl.t, fl.p[:, 2])
    assert abs(z_at_b) < 1e-9


def test_drag_slows_ball():
    fl = ph.simulate((3.0, 1.0, 1.0), (0.0, 20.0, 3.0), 0.0, 0.4, net=False)
    sp = np.linalg.norm(fl.v, axis=1)
    # with gravity the speed can rise on the way down, but horizontal speed decays monotonically
    h = np.hypot(fl.v[:, 0], fl.v[:, 1])
    assert (np.diff(h) <= 1e-9).all()
    assert sp[-1] < sp[0]


def test_net_collision():
    v = ph.solve_launch((3.0, 2.0, 0.5), (3.0, 9.0), 0.45)
    fl = ph.simulate((3.0, 2.0, 0.5), v, 0.0, 3.0)
    assert fl.net_hit is not None
    assert fl.p[-1, 1] < NET_Y  # dropped on the hitter's side
