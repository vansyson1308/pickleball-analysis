"""AC-1.6 (QC-owned, added 2026-11-10 with M2c): calibration is a confirmed input, like the roster.

Found on D-PUB (three public corner-view videos): the court-keypoint model returned scattered points, no frame gave an
acceptable court fit (`n_court_ok` = 0), and the run still wrote players / rallies / a roster proposal from a fallback
homography — wrong tables, exit code 0, and an identity stage 40× slower because nobody was filtered by the play area.
With eight hand-clicked court points the same detections lock (2 px) and analyse in 46 s.

Contract (SPEC §5.3 v2.2): `metrics["calibration"]["status"]` is one of "locked" | "manual" | "unlocked" | "failed".
"failed" = no manual camera and not one sample with an acceptable court fit; then no table that needs court coordinates
is emitted (players, events, shots, rallies are empty) — the person calibrates by hand and re-analyses.
"""

from __future__ import annotations

import numpy as np
import pytest
import test_m2_regression as T

from qc.acc import require
from qc.sim.camera import court_kps_px

N = 600


def _stream(types, cam, kps_of):
    p = T._player_paths(np.arange(N) / T.FPS)
    rng = np.random.default_rng(11)
    stream = []
    for f in range(N):
        boxes = [b for b in (T._box(cam, *p[k][f], rng, types.Box) for k in p) if b is not None]
        stream.append(types.FrameDetections(f, f / T.FPS, kps_of(f, rng), boxes, [], []))
    return p, stream


def _garbage_kps(kind, cam):
    """Confident keypoints that no camera could produce (what the model gives on an unseen view).
    "scattered": static random points. "fallback_only": the true court under an image shear — a ground homography
    still fits (the D-PUB failure: `n_fallback_homography` > 0, `n_court_ok` = 0), a pinhole camera does not."""
    fixed = np.random.default_rng(3).uniform([100, 250], [T.W - 100, T.H - 50], (14, 2))

    def kps_of(f, rng):
        if f % 30:
            return None
        if kind == "scattered":
            return np.c_[fixed + rng.normal(0, 2.0, fixed.shape), np.full(14, 0.9)]
        k = court_kps_px(cam, rng=rng).copy()
        k[:, 0] += 1.0 * (k[:, 1] - T.H / 2)
        return k

    return kps_of


KINDS = ["scattered", "fallback_only"]


@pytest.mark.parametrize("kind", KINDS)
def test_ac_1_6_failed_calibration_emits_no_court_tables(kind):
    pa = require("pickleball_analysis", "analyze_detections")
    types = T._types()
    cam = T._camera()
    _, stream = _stream(types, cam, _garbage_kps(kind, cam))
    md = pa.analyze_detections(stream, T.FPS, (T.W, T.H))
    cal = md.metrics["calibration"]
    assert cal.get("status") == "failed", f"calibration status must be 'failed' on an impossible court: {cal}"
    assert md.players is None or len(md.players) == 0, f"{len(md.players)} player rows emitted without a calibration"
    assert md.rallies is None or len(md.rallies) == 0, "rallies emitted without a calibration"


@pytest.mark.parametrize("kind", KINDS)
def test_ac_1_6_manual_camera_rescues_the_same_stream(kind):
    pa = require("pickleball_analysis", "analyze_detections")
    calib = require("pickleball_analysis.calib", "calibrate_from_points")
    geometry = require("pickleball_analysis.geometry", "COURT_KEYPOINTS_WORLD")
    types = T._types()
    cam = T._camera()
    names = ("outer_tl", "outer_tr", "outer_br", "outer_bl", "nvz_left_bottom", "nvz_right_bottom", "center_bottom")
    world = {
        "outer_tl": 0,
        "outer_tr": 1,
        "outer_br": 2,
        "outer_bl": 3,
        "nvz_left_bottom": 6,
        "nvz_right_bottom": 7,
        "center_bottom": 11,
    }
    click = np.random.default_rng(4)
    uv = cam.project(geometry.COURT_KEYPOINTS_WORLD[[world[n] for n in names]]) + click.normal(0, 1.5, (len(names), 2))
    points = [{"name": n, "u": float(u), "v": float(v)} for n, (u, v) in zip(names, uv, strict=True)]
    manual = calib.calibrate_from_points(points, (T.W, T.H))
    p, stream = _stream(types, cam, _garbage_kps(kind, cam))
    meta = types.MatchMeta(roster=T._roster(cam, p))
    md = pa.analyze_detections(stream, T.FPS, (T.W, T.H), match_meta=meta, camera=manual)
    assert md.metrics["calibration"].get("status") == "manual", md.metrics["calibration"]
    for name, pid in T.IDS.items():
        c, ids = T._cover(md.players, p[name], range(N))
        assert c >= 0.9 and T._top(ids) == pid, f"{pid}: coverage {c:.2f}, ids {ids}"


def test_ac_1_6_good_keypoints_still_lock():
    pa = require("pickleball_analysis", "analyze_detections")
    types = T._types()
    cam = T._camera()
    _, stream = _stream(types, cam, lambda f, rng: court_kps_px(cam, rng=rng) if f % 30 == 0 else None)
    md = pa.analyze_detections(stream, T.FPS, (T.W, T.H))
    assert md.metrics["calibration"].get("status") == "locked", md.metrics["calibration"]
    assert len(md.players) > 0


# ------------------------------------------------------------------------------------------------ AC-1.7
# Found on D-PUB 2026-11-11: the public clips are cropped/re-framed, so the principal point is far from the image
# centre (≈ (1194, 731), (1168, 682), (1062, 549) at 1920×1080). With 7 hand-clicked points — consistent with a
# ground homography to ≤ 1.5 px — `calibrate_from_points` kept the principal point at the centre and returned a
# camera with a 24 px mean residual (71 px worst) plus a "re-click outer_br" warning; `pba reanalyze --points`
# accepted it. On the synthetic twin below that is 0.85 m of position error on the near half and 3.2 m on the far
# half, where a pinhole with a free principal point gives 0.04 / 0.12 m from the same clicks.

_NAMES9 = [
    "outer_bl",
    "outer_br",
    "nvz_left_bottom",
    "nvz_right_bottom",
    "center_bottom_nvz",
    "center_bottom",
    "post_top_left",
    "post_top_right",
    "outer_tr",
]
_SETS = {"7pts": _NAMES9[:5] + _NAMES9[6:8], "9pts": _NAMES9}
_GRID = np.array([[x, y, 0.0] for x in (0, 3.048, 6.096) for y in (0, 2.3, 4.572, 6.7, 8.84, 11.1, 13.41)])


def _corner_view(shift):
    """A 1.9 m corner camera (like the D-PUB clips); `shift` moves the principal point = a cropped frame."""
    from qc.sim.camera import make_camera

    cam = make_camera(height=1.9, back=3.2, lateral=-4.6, hfov=84.0, image_size=(1920, 1080), target=(3.3, 4.6, 0.2))
    cam.K = cam.K.copy()
    cam.K[0, 2] += shift[0]
    cam.K[1, 2] += shift[1]
    return cam


def _clicks(cam, names, seed, world):
    uv = cam.project(np.array([world[n] for n in names])) + np.random.default_rng(seed).normal(0, 1.0, (len(names), 2))
    return [{"name": n, "u": float(u), "v": float(v)} for n, (u, v) in zip(names, uv, strict=True)]


@pytest.mark.parametrize("shift", [(0, 0), (200, 170)], ids=["centred", "cropped"])
@pytest.mark.parametrize("which", list(_SETS))
def test_ac_1_7_manual_calibration_explains_the_clicks(which, shift):
    calib = require("pickleball_analysis.calib", "calibrate_from_points")
    geometry = require("pickleball_analysis.geometry", "CALIB_POINTS_WORLD")
    cam = _corner_view(shift)
    near = _GRID[:, 1] <= 6.7
    res, e_near, e_far = [], [], []
    for seed in range(8):
        got = calib.calibrate_from_points(_clicks(cam, _SETS[which], seed, geometry.CALIB_POINTS_WORLD), (1920, 1080))
        err = np.linalg.norm(got.image_to_ground(cam.project(_GRID)) - _GRID[:, :2], axis=1)
        res.append(got.info["mean_err_px"])
        e_near.append(err[near].max())
        e_far.append(err[~near].max())
    report = (
        f"{which} {shift}: residual {np.mean(res):.1f} px, near {np.mean(e_near):.2f} m (worst {max(e_near):.2f}), "
        f"far {np.mean(e_far):.2f} m (worst {max(e_far):.2f})"
    )
    assert np.mean(res) <= 2.0, report
    assert np.mean(e_near) <= 0.08 and max(e_near) <= 0.15, report
    assert np.mean(e_far) <= 0.25 and max(e_far) <= 0.45, report


def test_ac_1_7_a_camera_that_does_not_explain_the_clicks_is_refused():
    """One ground click 150 px off: no camera is returned (CalibrationError naming the worst point) — a warning next
    to a 20 px camera is how the women's clip got a wrong calibration accepted."""
    calib = require("pickleball_analysis.calib", "calibrate_from_points")
    geometry = require("pickleball_analysis.geometry", "CALIB_POINTS_WORLD")
    cam = _corner_view((0, 0))
    points = _clicks(cam, _SETS["9pts"], 0, geometry.CALIB_POINTS_WORLD)
    bad = next(p for p in points if p["name"] == "nvz_right_bottom")
    bad["u"] += 150.0
    with pytest.raises(Exception) as caught:
        calib.calibrate_from_points(points, (1920, 1080))
    assert type(caught.value).__name__ == "CalibrationError", repr(caught.value)
    assert "nvz_right_bottom" in str(caught.value), f"the message must name the worst point: {caught.value}"
