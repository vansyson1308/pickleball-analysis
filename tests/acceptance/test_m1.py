"""M1 — Calibration (AC-1.1 .. AC-1.4).

QC readings: AC-1.1 "ground back-projection error at court points <= 0.10 m" is evaluated like the two
other AC-1.1 quantities, i.e. as the MEDIAN over cameras of the per-camera mean error at the 14 court
keypoints (true pixels back-projected through the estimated camera). Each camera gets 10 frames of
keypoints with sigma = 1.5 px noise and conf 0.9. All 14 keypoints are visible in every sampled pose.
"""

from __future__ import annotations

import numpy as np
import pytest

from qc.acc import require
from qc.sim.camera import IMAGE_SIZE, kps_sequence, mirror_kps, random_cameras, sample_points_3d
from qc.sim.court import COURT_KPS_WORLD

N_CAMS = 60
N_FRAMES = 10


def _calib():
    return require("pickleball_analysis.calib", "calibrate", "Camera")


@pytest.fixture(scope="module")
def results():
    calib = _calib()
    cams = random_cameras(N_CAMS, seed=2026)
    pts3 = sample_points_3d(300, seed=5)
    out = []
    for i, cam in enumerate(cams):
        seq = kps_sequence(cam, N_FRAMES, seed=100 + i, sigma=1.5, conf=0.9)
        est = calib.calibrate(seq, IMAGE_SIZE)
        f_err = abs(float(est.focal) - cam.focal) / cam.focal
        rep = np.linalg.norm(np.asarray(est.project(pts3)) - cam.project(pts3), axis=1)
        g = np.asarray(est.image_to_ground(cam.project(COURT_KPS_WORLD)))
        gerr = np.linalg.norm(g - COURT_KPS_WORLD[:, :2], axis=1)
        out.append(
            {
                "cam": cam,
                "est": est,
                "seq": seq,
                "f_err": f_err,
                "rep": float(np.mean(rep)),
                "gerr": float(np.mean(gerr)),
            }
        )
    return out


def test_ac_1_1_focal(results):
    assert np.median([r["f_err"] for r in results]) <= 0.03


def test_ac_1_1_reprojection_3d(results):
    assert np.median([r["rep"] for r in results]) <= 3.0


def test_ac_1_1_ground_backprojection(results):
    assert np.median([r["gerr"] for r in results]) <= 0.10


def test_camera_api_shapes(results):
    est = results[0]["est"]
    assert np.asarray(est.K).shape == (3, 3) and np.asarray(est.R).shape == (3, 3)
    assert np.asarray(est.t).reshape(-1).shape == (3,)
    R = np.asarray(est.R, dtype=float)
    assert np.allclose(R @ R.T, np.eye(3), atol=1e-6)
    uv = np.asarray(est.project(np.zeros((5, 3))))
    assert uv.shape == (5, 2)


def test_reprojection_error_method(results):
    errs = [float(r["est"].reprojection_error(r["seq"][0])) for r in results]
    assert np.median(errs) <= 3.0
    assert all(np.isfinite(errs))


@pytest.mark.parametrize("mode", ["lr", "tb", "both"])
def test_ac_1_2_mirrored_kps_corrected(mode):
    """Keypoints with mirrored labels must yield the same (correct) camera: centre within 0.3 m and
    court points back-projected within 0.10 m (median over 10 cameras)."""
    calib = _calib()
    cams = random_cameras(10, seed=77)
    cerr, gerr = [], []
    for i, cam in enumerate(cams):
        seq = [mirror_kps(k, mode) for k in kps_sequence(cam, N_FRAMES, seed=300 + i)]
        est = calib.calibrate(seq, IMAGE_SIZE)
        R = np.asarray(est.R, dtype=float)
        C = -R.T @ np.asarray(est.t, dtype=float).reshape(3)
        cerr.append(np.linalg.norm(C - cam.center))
        g = np.asarray(est.image_to_ground(cam.project(COURT_KPS_WORLD)))
        gerr.append(np.mean(np.linalg.norm(g - COURT_KPS_WORLD[:, :2], axis=1)))
    assert np.median(cerr) <= 0.3, cerr
    assert np.median(gerr) <= 0.10, gerr


@pytest.mark.slow
def test_ac_1_3_broadcast_reprojection(tmp_path):
    """AC-1.3: `pba analyze` on the first 10 s of D-BCAST reports a calibration reprojection error <= 3 px."""
    import json
    import subprocess
    import sys

    require("pickleball_analysis.cli", "main")
    from qc.acc import ROOT

    out = tmp_path / "bcast"
    code = "import sys; from pickleball_analysis.cli import main; sys.argv=['pba']+sys.argv[1:]; sys.exit(main())"
    r = subprocess.run(
        [
            sys.executable,
            "-c",
            code,
            "analyze",
            str(ROOT / "data" / "test.mp4"),
            "--out",
            str(out),
            "--start",
            "0",
            "--end",
            "10",
            "--no-video",
            "--device",
            "auto",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=1800,
    )
    assert r.returncode == 0, r.stderr[-3000:]
    m = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    err = m["calibration"]["reproj_err_px"]
    assert err is not None and err <= 3.0


@pytest.mark.own
def test_ac_1_4_own_footage():
    pytest.skip("AC-1.4 is evaluated by QC on D-OWN footage (manual run of pba analyze + pba qc)")


# ---- AC-1.5 manual / point calibration (added 2026-11-07 after first club footage) -------------------------
# Low fixed phone cameras (1.2–1.6 m) see only part of the court; the club calibrates once by clicking points.
_NAMED_EXTRA = {
    "net_top_left": (0.0, 6.7056, 0.9144),
    "net_top_right": (6.096, 6.7056, 0.9144),
    "net_top_center": (3.048, 6.7056, 0.8636),
    "post_top_left": (-0.3048, 6.7056, 0.9144),
    "post_top_right": (6.4008, 6.7056, 0.9144),
}
_KP_NAMES = [
    "outer_tl", "outer_tr", "outer_br", "outer_bl", "nvz_left_top", "nvz_right_top", "nvz_left_bottom",
    "nvz_right_bottom", "center_top", "center_top_nvz", "center_bottom_nvz", "center_bottom", "net_left", "net_right",
]  # fmt: skip


def _low_camera_points(seed: int):
    """A low camera with partial visibility; returns (cam, points) using only points inside the image."""
    from qc.sim.camera import make_camera

    rng = np.random.default_rng(seed)
    cam = make_camera(
        height=float(rng.uniform(1.2, 1.6)),
        back=float(rng.uniform(1.5, 4.0)),
        lateral=float(rng.uniform(-0.8, 0.8)),
        hfov=float(rng.uniform(60, 80)),
        image_size=(1280, 720),
    )
    world = {n: tuple(COURT_KPS_WORLD[i]) for i, n in enumerate(_KP_NAMES)} | _NAMED_EXTRA
    pts = []
    for n, xyz in world.items():
        uv = cam.project(np.array([xyz]))[0]
        if cam.in_image(uv[None], margin=5)[0] and cam.depth(np.array([xyz]))[0] > 0:
            uv = uv + rng.normal(0, 1.0, 2)
            pts.append({"name": n, "u": float(uv[0]), "v": float(uv[1])})
    # arbitrary XYZ entries (e.g. post bases) are also allowed
    for xyz in [(-0.3048, 6.7056, 0.0), (6.4008, 6.7056, 0.0)]:
        uv = cam.project(np.array([xyz]))[0] + rng.normal(0, 1.0, 2)
        if cam.in_image(uv[None], margin=5)[0]:
            pts.append({"X": xyz[0], "Y": xyz[1], "Z": xyz[2], "u": float(uv[0]), "v": float(uv[1])})
    return cam, pts


@pytest.mark.parametrize("seed", range(20))
def test_ac_1_5_calibrate_from_points_low_cameras(seed):
    calib = require("pickleball_analysis.calib", "calibrate_from_points")
    cam, pts = _low_camera_points(seed)
    assert len(pts) >= 6, "scenario must give the solver enough points"
    est = calib.calibrate_from_points(pts, (1280, 720))
    assert abs(float(est.focal) - cam.focal) / cam.focal <= 0.03
    court_ground = sample_points_3d(200, seed=seed)
    court_ground = court_ground[court_ground[:, 1] < 6.7]  # near half: the part a low camera measures well
    court_ground[:, 2] = 0.0
    g = np.asarray(est.image_to_ground(cam.project(court_ground)))
    assert np.median(np.linalg.norm(g - court_ground[:, :2], axis=1)) <= 0.10
    rep = np.linalg.norm(np.asarray(est.project(court_ground)) - cam.project(court_ground), axis=1)
    assert np.median(rep) <= 3.0


def test_ac_1_5_calib_file_roundtrip(tmp_path):
    calib = require("pickleball_analysis.calib", "calibrate_from_points", "save_camera", "load_camera")
    cam, pts = _low_camera_points(3)
    est = calib.calibrate_from_points(pts, (1280, 720))
    p = tmp_path / "calib.json"
    calib.save_camera(est, p, points=pts)
    back = calib.load_camera(p)
    X = sample_points_3d(50, seed=1)
    assert np.allclose(np.asarray(back.project(X)), np.asarray(est.project(X)), atol=1e-6)


def test_ac_1_4_own1_manual_calibration():
    """AC-1.4 (interim, own1): calibrating from QC's hand-measured points reproduces QC's camera.

    QC's own solution (independent OpenCV solvePnP + focal scan) has mean residual 2.50 px.
    """
    import json

    from qc.acc import ROOT
    from qc.sim.camera import project

    calib = require("pickleball_analysis.calib", "calibrate_from_points")
    gt = json.loads((ROOT / "qc/fixtures/own/own1_calib_gt.json").read_text())
    est = calib.calibrate_from_points(gt["points"], tuple(gt["image_size"]))
    qc = gt["qc_camera"]
    K, R, t = (np.array(qc[k], dtype=float) for k in ("K", "R", "t"))
    # court + net points over the visible court
    X = np.array([[x, y, 0.0] for x in np.linspace(0, 6.096, 7) for y in np.linspace(0, 13.4112, 9)])
    X = np.vstack([X, [[x, 6.7056, 0.9] for x in np.linspace(0, 6.096, 5)]])
    d = np.linalg.norm(np.asarray(est.project(X)) - project(K, R, t, X), axis=1)
    assert np.mean(d) <= 3.0, f"mean disagreement with QC camera {np.mean(d):.2f}px"
    assert abs(float(est.focal) - K[0, 0]) / K[0, 0] <= 0.05
    # residual on the clicked points
    assert est.reprojection_error_points(gt["points"]) <= 4.0
