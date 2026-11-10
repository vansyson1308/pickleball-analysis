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
