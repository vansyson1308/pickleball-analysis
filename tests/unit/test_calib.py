"""M1 calibration: Camera, calibrate(), label mirroring, static lock / drift timeline, manual points, calib.json."""

from __future__ import annotations

import json
import logging

import numpy as np
import pytest
from synth_helpers import IMAGE_SIZE, person_box

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.calib import (
    LABEL_PERMS,
    CalibrationError,
    Camera,
    calibrate,
    calibrate_from_points,
    detect_label_mode,
    focal_from_homography,
    load_camera,
    relabel,
    save_camera,
    scale_camera,
)
from pickleball_analysis.calib.solve import homography, kp_mask
from pickleball_analysis.calib.timeline import build_timeline
from pickleball_analysis.calib.tool import (
    CHROME_PX,
    FALLBACK_SCREEN,
    FIT_FRAC,
    View,
    _draw,
    _State,
    fit_scale,
    screen_size,
    solve_points_file,
)
from pickleball_analysis.cli import main
from pickleball_analysis.geometry import CALIB_POINTS_WORLD, COURT_KEYPOINTS_WORLD, COURT_LENGTH_M, COURT_WIDTH_M
from pickleball_analysis.types import FrameDetections


def make_cam(pos=(3.048, -6.0, 5.0), target=(3.048, 6.7, 0.0), focal=1000.0, size=IMAGE_SIZE) -> Camera:
    c = np.asarray(pos, float)
    fwd = np.asarray(target, float) - c
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    down = np.cross(fwd, right)
    R = np.vstack([right, down, fwd])
    K = np.array([[focal, 0, size[0] / 2], [0, focal, size[1] / 2], [0, 0, 1.0]])
    return Camera(K=K, R=R, t=-R @ c, image_size=size)


def kps_of(cam: Camera, noise: float = 0.0, seed: int = 0, conf: float = 0.9) -> np.ndarray:
    uv = cam.project(COURT_KEYPOINTS_WORLD)
    if noise:
        uv = uv + np.random.default_rng(seed).normal(0, noise, uv.shape)
    return np.c_[uv, np.full(14, conf)]


# ------------------------------------------------------------------ labels / camera basics
def test_label_perms_are_world_symmetries() -> None:
    w = COURT_KEYPOINTS_WORLD
    for mode, perm in LABEL_PERMS.items():
        assert sorted(perm.tolist()) == list(range(14))
        assert np.array_equal(perm[perm], np.arange(14)), mode  # involution
    assert np.allclose(w[LABEL_PERMS["lr"], 0], COURT_WIDTH_M - w[:, 0])
    assert np.allclose(w[LABEL_PERMS["tb"], 1], COURT_LENGTH_M - w[:, 1])
    assert LABEL_PERMS["lr"][12] == 13 and LABEL_PERMS["tb"][12] == 12


def test_camera_project_ground_roundtrip_and_nan() -> None:
    cam = make_cam()
    xy = np.array([[0.0, 0.0], [3.0, 5.0], [6.0, 13.0], [-2.0, 15.0]])
    assert np.allclose(cam.image_to_ground(cam.ground_to_image(xy)), xy, atol=1e-9)
    assert np.isnan(cam.project([[3.0, -10.0, 1.0]])).all()  # behind the camera
    sky = cam.project([[3.0, 200.0, 60.0]])  # above the horizon: ray never meets the ground in front
    assert np.isnan(cam.image_to_ground(sky)).all()
    assert np.allclose(cam.center, [3.048, -6.0, 5.0])
    o, d = cam.ray(cam.project([[1.0, 2.0, 0.0]]))
    assert np.allclose(np.linalg.norm(d, axis=1), 1.0) and np.allclose(o, cam.center)


def test_a_point_above_the_floor_meets_its_own_plane_and_the_floor_beyond_it() -> None:
    cam = make_cam()  # behind the near baseline, 5 m up
    ankle = np.array([[2.0, 4.5, 0.08]])
    uv = cam.project(ankle)
    assert np.allclose(cam.image_to_plane(uv, 0.08), ankle[:, :2], atol=1e-9)
    assert cam.image_to_ground(uv)[0, 1] > ankle[0, 1] + 0.1  # on the floor it lands further from the camera


def test_camera_k1_roundtrip() -> None:
    cam = make_cam()
    cam.k1 = -0.08
    xy = np.array([[0.5, 1.0], [5.5, 12.0], [3.0, 6.7]])
    assert np.allclose(cam.image_to_ground(cam.ground_to_image(xy)), xy, atol=1e-6)


def test_focal_from_homography_exact() -> None:
    cam = make_cam(pos=(1.5, -4.0, 3.5), focal=850.0)
    k = kps_of(cam)
    assert focal_from_homography(homography(k, kp_mask(k, 0.5)), IMAGE_SIZE) == pytest.approx(850.0, rel=1e-6)


# ------------------------------------------------------------------ calibrate()
def test_calibrate_exact_and_api() -> None:
    cam = make_cam(pos=(2.0, -5.0, 4.0), focal=1200.0)
    est = calibrate([kps_of(cam)] * 3, IMAGE_SIZE)
    assert est.focal == pytest.approx(1200.0, rel=1e-6)
    assert np.allclose(est.center, cam.center, atol=1e-6)
    assert est.reprojection_error(kps_of(cam)) < 1e-6
    assert est.info["n_frames"] == 3 and est.label_mode == "none"


@pytest.mark.parametrize("mode", ["lr", "tb", "both"])
def test_calibrate_corrects_mirrored_labels(mode: str) -> None:
    cam = make_cam(pos=(4.0, -3.0, 3.0), focal=900.0)
    raw = relabel(kps_of(cam, 1.0), mode)
    assert detect_label_mode(raw, IMAGE_SIZE)[0] == mode
    est = calibrate([relabel(kps_of(cam, 1.0, s), mode) for s in range(5)], IMAGE_SIZE)
    assert est.label_mode == mode
    assert np.linalg.norm(est.center - cam.center) < 0.1
    assert est.reprojection_error(raw) < 3.0  # label-symmetric scoring
    assert est.reprojection_error(raw, fix_labels=False) > 20.0


def test_calibrate_ignores_weak_frames_and_outliers() -> None:
    cam = make_cam()
    weak = kps_of(cam)
    weak[:10, 2] = 0.1  # 4 confident kps < court.min_kps
    moved = kps_of(make_cam(pos=(5.0, -2.0, 3.0)))
    seq = [None, weak] + [kps_of(cam, 0.5, s) for s in range(6)] + [moved]
    est = calibrate(seq, IMAGE_SIZE)
    assert est.info["n_frames"] == 7 and est.info["n_frames_used"] == 6
    assert np.linalg.norm(est.center - cam.center) < 0.1
    with pytest.raises(CalibrationError):
        calibrate([None, weak], IMAGE_SIZE)


# ------------------------------------------------------------------ timeline (lock / drift / fallback)
def _stream(cams_by_frame, n=300, every=30, glitch_at=None):
    out = []
    for f in range(n):
        k = None
        if f % every == 0:
            k = kps_of(cams_by_frame(f), 0.3, f)
            if f == glitch_at:
                k = kps_of(make_cam(pos=(5.5, -1.0, 2.0)), 0.3, f)
        out.append(FrameDetections(f, f / 30.0, k, [], [], []))
    return out


def test_timeline_static_lock_and_glitch_rejected() -> None:
    cam = make_cam()
    cfg = load_config()
    tl = build_timeline(_stream(lambda f: cam, glitch_at=150), IMAGE_SIZE, cfg)
    s = tl.summary()
    assert s["locked"] is True and s["n_recalibrations"] == 0 and s["n_segments"] == 1
    assert s["n_drift_rejected"] == 1 and s["lock_t_s"] == pytest.approx(2.0)
    assert tl.at(155) is tl.main_camera()
    assert abs(tl.main_camera().focal - 1000.0) < 5.0


def test_timeline_recalibrates_after_camera_move() -> None:
    a, b = make_cam(), make_cam(pos=(2.0, -7.0, 6.0), focal=1100.0)
    tl = build_timeline(_stream(lambda f: a if f < 150 else b), IMAGE_SIZE, load_config())
    s = tl.summary()
    assert s["n_recalibrations"] == 1 and s["n_segments"] == 2
    assert np.linalg.norm(tl.at(100).center - a.center) < 0.05
    assert np.linalg.norm(tl.at(299).center - b.center) < 0.05
    assert s["reproj_err_px"] < 1.0


def test_timeline_fallback_homography_logged(caplog: pytest.LogCaptureFixture) -> None:
    cfg = load_config(overrides={"calib": {"max_focal_frac": 0.3}})  # every pinhole fit is "implausible"
    with caplog.at_level(logging.WARNING):
        tl = build_timeline(_stream(lambda f: make_cam(), n=61), IMAGE_SIZE, cfg)
    s = tl.summary()
    assert s["n_fallback_homography"] == 3 and s["locked"] is False and s["focal_px"] is None
    assert "FALLBACK" in caplog.text
    xy = tl.at(10).image_to_ground(make_cam().ground_to_image([[2.0, 3.0]]))
    assert np.allclose(xy, [[2.0, 3.0]], atol=0.05)


def test_timeline_weak_court_suggests_manual_calibration(caplog: pytest.LogCaptureFixture) -> None:
    k = kps_of(make_cam())
    k[:11, 2] = 0.1  # only centreline-like 3 kps confident (club camera symptom)
    frames = [FrameDetections(f, f / 30, k if f % 30 == 0 else None, [], [], []) for f in range(90)]
    with caplog.at_level(logging.WARNING):
        tl = build_timeline(frames, IMAGE_SIZE, load_config())
    assert tl.at(0) is None and tl.summary()["n_weak_samples"] == 3
    assert "pba calibrate" in caplog.text


def test_timeline_warns_when_no_lock_and_cameras_disagree(caplog: pytest.LogCaptureFixture) -> None:
    cams = [make_cam(pos=(3.0 + 0.3 * i, -5.0 - 0.5 * i, 4.0), focal=900.0 + 120 * i) for i in range(5)]
    frames = [FrameDetections(30 * i, float(i), kps_of(c, 0.3, i), [], [], []) for i, c in enumerate(cams)]
    with caplog.at_level(logging.WARNING):
        tl = build_timeline(frames, IMAGE_SIZE, load_config())
    s = tl.summary()
    assert s["locked"] is False and s["n_unlocked_samples"] == 5
    assert any("pba calibrate" in w for w in s["warnings"]) and "no static-camera lock" in caplog.text


def test_analyze_detections_with_manual_camera() -> None:
    cam = make_cam()
    P = cam.K @ np.c_[cam.R, cam.t]
    frames = [
        FrameDetections(f, f / 30, None, [person_box(P, 1.5, 2.0), person_box(P, 4.5, 11.0)], [], []) for f in range(30)
    ]
    m = analyze_detections(frames, 30.0, IMAGE_SIZE, camera=cam)
    assert m.camera is cam and m.metrics["calibration"]["method"] == "manual"
    assert m.metrics["calibration"]["locked"] is True
    got = m.players[m.players["frame"] == 10][["x", "y"]].to_numpy()
    assert np.allclose(sorted(map(tuple, got)), [(1.5, 2.0), (4.5, 11.0)], atol=0.02)


# ------------------------------------------------------------------ manual points / calib.json
def _points(cam: Camera, names, noise: float = 0.0, seed: int = 0) -> list[dict]:
    rng = np.random.default_rng(seed)
    out = []
    for n in names:
        uv = cam.project(np.array([CALIB_POINTS_WORLD[n]]))[0] + rng.normal(0, noise, 2)
        out.append({"name": n, "u": float(uv[0]), "v": float(uv[1])})
    return out


LOW_NAMES = ["nvz_left_bottom", "nvz_right_bottom", "center_bottom_nvz", "outer_tl", "outer_tr", "net_left",
             "net_right", "net_top_left", "net_top_right", "post_top_left", "post_top_right"]  # fmt: skip


def test_calibrate_from_points_exact_low_camera() -> None:
    cam = make_cam(pos=(3.3, -3.6, 1.45), focal=870.0)
    pts = _points(cam, LOW_NAMES)
    pts.append({"X": -0.3048, "Y": 6.7056, "Z": 0.0, "u": 0.0, "v": 0.0, "label": "post_base_left"})
    pts[-1]["u"], pts[-1]["v"] = map(float, cam.project([[-0.3048, 6.7056, 0.0]])[0])
    est = calibrate_from_points(pts, IMAGE_SIZE)
    assert est.focal == pytest.approx(870.0, rel=1e-4) and np.allclose(est.center, cam.center, atol=1e-3)
    assert est.info["refined_principal_point"] is True and est.info["max_err_px"] < 1e-3
    assert est.info["points"][-1]["name"] == "post_base_left"
    assert est.reprojection_error_points(pts) < 1e-3


def test_calibrate_from_points_noisy_coplanar() -> None:
    cam = make_cam(pos=(2.5, -4.0, 2.5), focal=1000.0)
    names = ["outer_tl", "outer_tr", "nvz_left_bottom", "nvz_right_bottom", "center_bottom_nvz", "net_left"]
    est = calibrate_from_points(_points(cam, names, 0.5, 1), IMAGE_SIZE)
    assert abs(est.focal - 1000.0) / 1000.0 < 0.05
    assert est.info["coplanar"] is True and est.info["refined_principal_point"] is False
    assert any("one plane" in w for w in est.info["warnings"])


def test_calibrate_from_points_rejects_bad_input() -> None:
    cam = make_cam()
    with pytest.raises(CalibrationError):
        calibrate_from_points(_points(cam, ["outer_tl", "outer_tr", "center_top"]), IMAGE_SIZE)  # < 4
    with pytest.raises(CalibrationError):  # all on the far baseline
        calibrate_from_points(_points(cam, ["outer_tl", "outer_tr", "center_top"]) * 2, IMAGE_SIZE)
    with pytest.raises(ValueError):
        calibrate_from_points([{"name": "nope", "u": 1, "v": 2}] * 4, IMAGE_SIZE)


def test_calibrate_from_points_flags_misclick() -> None:
    cam = make_cam(pos=(3.0, -4.0, 2.0))
    pts = _points(cam, LOW_NAMES)
    pts[3]["u"] += 25.0
    est = calibrate_from_points(pts, IMAGE_SIZE)
    worst = max(est.info["points"], key=lambda p: p["residual_px"])
    assert worst["name"] == "outer_tl" and any("outer_tl" in w for w in est.info["warnings"])


def test_calib_json_roundtrip_handwritten_and_scaling(tmp_path) -> None:
    cam = make_cam(pos=(3.0, -4.0, 2.0))
    pts = _points(cam, LOW_NAMES)
    est = calibrate_from_points(pts, IMAGE_SIZE)
    p = save_camera(est, tmp_path / "calib.json")
    doc = json.loads(p.read_text())
    assert set(doc) >= {"image_size", "points", "camera"} and set(doc["camera"]) >= {"K", "R", "t", "dist"}
    back = load_camera(p)
    X = np.random.default_rng(0).uniform(0, 6, (20, 3))
    assert np.allclose(back.project(X), est.project(X), atol=1e-9)
    hand = tmp_path / "hand.json"
    hand.write_text(json.dumps({"image_size": list(IMAGE_SIZE), "points": pts}))
    assert np.allclose(load_camera(hand).project(X), est.project(X), atol=1e-3)
    big = scale_camera(back, (2560, 1440))
    assert np.allclose(big.project(X), 2.0 * back.project(X), atol=1e-6)
    with pytest.raises(CalibrationError):
        scale_camera(back, (1000, 1000))


def test_pba_calibrate_points_cli(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    cam = make_cam(pos=(3.0, -4.0, 2.0))
    pf = tmp_path / "points.json"
    pf.write_text(json.dumps({"image_size": list(IMAGE_SIZE), "points": _points(cam, LOW_NAMES, 0.5)}))
    out = tmp_path / "calib.json"
    assert main(["calibrate", str(tmp_path / "missing.mp4"), "--points", str(pf), "--out", str(out)]) == 0
    assert "focal" in capsys.readouterr().out
    assert abs(load_camera(out).focal - 1000.0) < 20.0
    half = solve_points_file(None, pf, tmp_path / "c2.json", image_size=(640, 360))
    assert half.focal == pytest.approx(load_camera(out).focal / 2.0, rel=1e-3)
    assert main(["calibrate", "x.mp4", "--points", str(tmp_path / "nope.json"), "--out", str(out)]) == 1


def test_interactive_state_logic_headless() -> None:
    cam = make_cam(pos=(3.0, -4.0, 2.0))
    frame = np.zeros((IMAGE_SIZE[1], IMAGE_SIZE[0], 3), np.uint8)
    st = _State(frame, None)
    for p in _points(cam, LOW_NAMES):
        st.sel = list(CALIB_POINTS_WORLD).index(p["name"])
        st.place((p["u"], p["v"]))
    assert st.cam is not None and abs(st.cam.focal - 1000.0) < 1.0
    st.undo()
    assert len(st.points) == len(LOW_NAMES) - 1
    x, y = st.to_view(np.array([[100.0, 50.0]]))[0]
    assert st.to_img(x, y) == pytest.approx((100.0, 50.0), abs=1.0)
    img = _draw(st)
    assert img.ndim == 3 and img.shape[1] > IMAGE_SIZE[0] * st.scale


# ------------------------------------------------------------------ F-M1-1 display fit / mapping, F-M1-2 post bases
OWN1 = (1276, 718)


@pytest.mark.parametrize("screen", [(1920, 1080), (1366, 768), (1280, 720), (3840, 2160)])
def test_window_fits_screen(screen: tuple[int, int]) -> None:
    st = _State(np.zeros((OWN1[1], OWN1[0], 3), np.uint8), None, screen)
    w, h = st.view.out
    assert w + CHROME_PX[0] <= FIT_FRAC * screen[0] + 1 and h + CHROME_PX[1] <= FIT_FRAC * screen[1] + 1
    assert st.view.base <= 1.0
    if screen == (3840, 2160):
        assert st.view.base == 1.0  # never upscaled
    assert fit_scale((100, 100), screen) == 1.0


def test_view_mapping_roundtrip_and_zoom_anchor() -> None:
    v = View(OWN1, 191, 0.78)
    uv = np.array([[0.0, 0.0], [-74.4, 668.7], [1275.0, 717.0], [637.3, 395.1]])
    for _ in range(2):
        d = v.to_display(uv)
        assert np.allclose([v.to_native(*p) for p in d], uv, atol=1e-9)
        v.zoom_at(500.0, 400.0, 3.0)
    assert v.zoom == pytest.approx(9.0)
    v2 = View(OWN1, 191, 0.78)
    before = v2.to_native(321.0, 654.0)
    v2.zoom_at(321.0, 654.0, 4.0)
    assert v2.to_native(321.0, 654.0) == pytest.approx(before, abs=1e-9)  # point under the cursor stays put
    v2.zoom_at(321.0, 654.0, 0.01)
    assert v2.zoom == 1.0 and np.allclose(v2.origin, 0.0)  # clamped back to the full view


def test_view_clamps_inside_canvas() -> None:
    v = View(OWN1, 191, 0.78)
    v.zoom_at(0.0, 0.0, 5.0)
    v.pan(-1e6, -1e6)
    assert np.allclose(v.origin, 0.0)
    v.pan(1e6, 1e6)
    far = v.to_native(*v.out)
    assert far == pytest.approx((OWN1[0] + 191, OWN1[1] + 191), abs=1e-6)  # bottom-right canvas corner


def test_render_pixel_matches_mapping() -> None:
    frame = np.zeros((OWN1[1], OWN1[0], 3), np.uint8)
    u0, v0 = 900, 650  # near the bottom of the frame (near baseline area)
    frame[v0, u0] = 255
    st = _State(frame, None, (1920, 1080))
    for zoom in (1.0, 4.0):
        if zoom > 1:
            x, y = st.to_view(np.array([[u0, v0]]))[0]
            st.view.zoom_at(x, y, zoom)
        img = st.view.render(st.canvas)
        assert img.shape[:2] == (st.view.out[1], st.view.out[0])
        x, y = st.to_view(np.array([[u0, v0]]))[0]
        assert img[int(round(y)), int(round(x))].max() > 0
    # sub-pixel clicks when zoomed: one display px = 1 / (base * zoom) native px
    a, b = st.to_img(100.0, 100.0), st.to_img(101.0, 100.0)
    assert b[0] - a[0] == pytest.approx(1.0 / st.scale) and 1.0 / st.scale < 0.5


def test_click_mapping_places_native_points_and_keys() -> None:
    cam = make_cam(pos=(3.3, -3.6, 1.45), focal=870.0, size=OWN1)
    st = _State(np.zeros((OWN1[1], OWN1[0], 3), np.uint8), None, (1920, 1080))
    names = LOW_NAMES + ["post_base_left", "post_base_right", "center_bottom"]
    for p in _points(cam, names):
        st.sel = list(CALIB_POINTS_WORLD).index(p["name"])
        x, y = st.to_view(np.array([[p["u"], p["v"]]]))[0]
        assert 0 <= x < st.view.out[0] and 0 <= y < st.view.out[1], p["name"]  # clickable on screen
        st.handle_mouse("left", x, y)
        assert st.points[p["name"]] == pytest.approx((p["u"], p["v"]), abs=1e-6)
    assert st.cam is not None and st.cam.focal == pytest.approx(870.0, rel=1e-3)
    st.handle_mouse("move", 400, 300)
    assert st.handle_key(ord("z")) is None and st.view.zoom == pytest.approx(3.0)
    o = st.view.origin.copy()
    st.handle_key(ord("l"))
    assert st.view.origin[0] > o[0]
    st.handle_key(ord("z"))
    assert st.view.zoom == 1.0
    st.handle_mouse("wheel", 400, 300, wheel=120)
    assert st.view.zoom > 1.0
    st.handle_key(ord("0"))
    assert st.view.zoom == 1.0
    sel = st.sel
    st.handle_key(ord("n"))
    assert st.sel == (sel + 1) % len(CALIB_POINTS_WORLD)
    assert st.handle_key(ord("s")) == "save" and st.handle_key(27) == "quit"
    assert _draw(st).shape[:2] == (st.view.out[1], st.view.out[0])


def test_screen_size_env_override_and_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PBA_SCREEN", "1920x1080")
    assert screen_size() == (1920, 1080)
    monkeypatch.setenv("PBA_SCREEN", "bogus")
    monkeypatch.setattr("sys.platform", "darwin")
    assert screen_size() == FALLBACK_SCREEN


def test_post_base_points() -> None:
    assert CALIB_POINTS_WORLD["post_base_left"] == pytest.approx((-0.3048, 6.7056, 0.0))
    assert CALIB_POINTS_WORLD["post_base_right"] == pytest.approx((6.4008, 6.7056, 0.0))
    cam = make_cam(pos=(3.0, -4.0, 2.0))
    names = ["post_base_left", "post_base_right", "post_top_left", "post_top_right", "nvz_left_bottom", "outer_tl"]
    est = calibrate_from_points(_points(cam, names), IMAGE_SIZE)
    assert est.focal == pytest.approx(1000.0, rel=1e-4)
    assert {p["name"] for p in est.info["points"]} == set(names)
