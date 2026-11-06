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
