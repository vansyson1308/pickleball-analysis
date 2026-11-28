"""Technique (SPEC 5.8, M6 rounds 1-3): body geometry from one camera, each player's own build, the serve's legality
and its paddle envelope, the technique table and its physical range, its pose targets, K22 / K23, keyframe captions."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from pickleball_analysis.calib.camera import Camera
from pickleball_analysis.config import load_config
from pickleball_analysis.metrics.layout import empty_metrics
from pickleball_analysis.metrics.technique_kpis import fill
from pickleball_analysis.technique import body, serve_legality
from pickleball_analysis.technique.checks import (
    TECH_SOURCE,
    Seen,
    between,
    event_rows,
    incoming,
    stride,
    technique_table,
    technique_targets,
)
from pickleball_analysis.technique.keyframes import caption, jobs, render
from pickleball_analysis.types import Box

CFG = load_config(None)
FPS = 30.0
SHIN = THIGH = 0.45
ANKLE_Z = 0.09


def camera(pos=(3.048, -5.0, 5.0), target=(3.048, 6.7, 0.0), focal=1100.0, size=(1920, 1080)) -> Camera:
    c = np.asarray(pos, float)
    fwd = np.asarray(target, float) - c
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    R = np.vstack([right, np.cross(fwd, right), fwd])
    K = np.array([[focal, 0, size[0] / 2], [0, focal, size[1] / 2], [0, 0, 1.0]])
    return Camera(K=K, R=R, t=-R @ c, image_size=size)


def figure(foot, knee_deg=155.0, facing=(0.0, 1.0), wrist_z=1.1, conf=0.9, knee_up=0.0) -> np.ndarray:
    """World (17, 3) keypoints of a test figure: hips over the ankles, equal bones, knees flexed forward; `knee_up`
    lifts the knee keypoints (a pose model's own proportions)."""
    f = np.r_[np.asarray(facing, float) / np.linalg.norm(facing), 0.0]
    r = np.cross(f, [0.0, 0.0, 1.0])
    b = np.radians((180.0 - knee_deg) / 2)  # shin tilt; the thigh tilts back by as much
    kp = np.zeros((17, 3))
    for side, s in ((0, -1.0), (1, 1.0)):
        ankle = np.r_[foot, ANKLE_Z] + s * 0.2 * r
        knee = ankle + SHIN * (np.sin(b) * f + np.cos(b) * np.array([0, 0, 1.0]))
        hip = knee + THIGH * (-np.sin(b) * f + np.cos(b) * np.array([0, 0, 1.0]))
        kp[body.ANKLE[side]], kp[body.KNEE[side]], kp[body.HIP[side]] = ankle, knee + [0, 0, knee_up], hip
        kp[body.SHOULDER[side]] = hip + np.array([0, 0, 0.5])
        kp[body.WRIST[side]] = np.r_[foot, wrist_z] + s * 0.2 * r + 0.3 * f
    kp[0] = kp[list(body.SHOULDER)].mean(axis=0) + np.array([0, 0, 0.2])
    return kp


def pixels(cam: Camera, world: np.ndarray, conf: float = 0.9) -> np.ndarray:
    return np.c_[cam.project(world), np.full(len(world), conf)]


def knee_frame(cam, kp, ankle_z, min_conf, rho0=0.5):
    """One frame's knee angle from `body.leg` and `body.knee_deg` (as `checks.Seen.knee` reads each frame, without
    its readings past straight and its turn)."""
    seen = body.leg(cam, kp, ankle_z, min_conf)
    if seen is None:
        return float("nan")
    rho, _, tan_dep, foot = seen
    return body.knee_deg(rho, tan_dep, body.view(cam, foot, body.net_facing(foot[1]))[1], False, rho0)


# ---------- body geometry ----------
def test_plane_heights_are_exact_on_the_plane():
    cam, foot = camera(), np.array([2.0, 3.0])
    pts = np.array([[2.0, 3.0, 0.5], [2.3, 3.0, 1.2]])  # on the plane through the foot? the second is beside it
    z = body.plane_heights(cam, cam.project(pts), foot)
    assert z[0] == pytest.approx(0.5, abs=1e-6)
    assert abs(z[1] - 1.2) < 0.05  # off the plane by its depth share only


@pytest.mark.parametrize("deg", [115.0, 140.0, 155.0, 170.0, 178.0])
def test_knee_frame_recovers_the_knee_angle_from_behind(deg):
    cam = camera()
    kp = pixels(cam, figure(np.array([2.5, 3.5]), deg))
    assert knee_frame(cam, kp, ANKLE_Z, 0.3) == pytest.approx(deg, abs=0.6)


def test_knee_frame_from_the_front_and_low_confidence():
    cam = camera()
    far = pixels(cam, figure(np.array([3.0, 11.0]), 150.0, facing=(0.0, -1.0)))
    assert knee_frame(cam, far, ANKLE_Z, 0.3) == pytest.approx(150.0, abs=1.0)
    weak = far.copy()
    weak[list(body.KNEE), 2] = 0.1
    assert np.isnan(knee_frame(cam, weak, ANKLE_Z, 0.3))


def test_knee_deg_is_straight_for_a_straight_or_side_view():
    assert body.knee_deg(0.5, 0.5, 1.0) == pytest.approx(180.0)
    assert body.knee_deg(0.45, 0.5, 1.0) == pytest.approx(180.0)  # hyperextended reads straight
    assert np.isnan(body.knee_deg(0.6, 0.5, 0.0))  # seen side-on: no depth to read


def test_facing_sign_from_the_shoulders_order():
    cam, foot = camera(), np.array([3.0, 3.0])
    kp = pixels(cam, figure(foot))
    assert body.facing_sign(cam, kp, foot, (0.0, 1.0), 0.3, 0.2) == 1.0
    assert body.facing_ratio(cam, kp, foot, (0.0, 1.0), 0.3, 0.2) == pytest.approx(1.0, abs=0.02)
    assert np.isnan(body.facing_ratio(cam, kp, foot, (0.0, 1.0), 0.3, np.nan))  # no width of his own: unseen
    turned = pixels(cam, figure(foot, facing=(0.0, -1.0)))
    assert body.facing_sign(cam, turned, foot, (0.0, 1.0), 0.3, 0.2) == -1.0
    turned[list(body.SHOULDER), 2] = 0.1
    assert np.isnan(body.facing_sign(cam, turned, foot, (0.0, 1.0), 0.3, 0.2))


def test_build_reads_a_players_own_proportions_and_the_knee_with_them():
    cam, foot = camera(), np.array([2.5, 3.0])
    frames = [(cam, pixels(cam, figure(foot + [0.01 * i, 0.0], 180.0 if i < 40 else 150.0, knee_up=0.03)))
              for i in range(200)]  # fmt: skip  # straight between points, bent in play; his knees read 3 cm high
    own = body.build(frames, ANKLE_Z, 0.3, 0.75)
    assert own.shoulder_half_m == pytest.approx(0.2, abs=0.01) and own.shoulder_frames == 200
    assert own.leg_ratio > 0.52 and own.leg_frames >= 10 and own.leg_length_m == pytest.approx(0.9, abs=0.02)
    bent = pixels(cam, figure(foot, 150.0, knee_up=0.03))
    assert knee_frame(cam, bent, ANKLE_Z, 0.3, rho0=own.leg_ratio) == pytest.approx(150.0, abs=2.0)
    assert knee_frame(cam, bent, ANKLE_Z, 0.3) < 140.0  # the textbook ratio misreads his legs
    assert body.leg_span(180.0, 0.5) == pytest.approx(1.0) and body.leg_span(120.0, 0.5) == pytest.approx(
        0.866, abs=1e-3
    )
    few = body.build(frames[:5], ANKLE_Z, 0.3, 0.75)
    assert np.isnan(few.leg_ratio) and few.leg_frames == 0  # too few frames: no build, his knees unseen


def test_the_straight_legs_scatter_read_over_windows_and_its_knee_band():
    cam, rng = camera(), np.random.default_rng(3)
    shaky = [(cam, pixels(cam, figure(np.array([2.5, 3.0]), 180.0, knee_up=rng.normal(0.0, 0.01))), i)
             for i in range(200)]  # fmt: skip  # every frame's knee keypoint off by its own 1 cm
    white = body.build(shaky, ANKLE_Z, 0.3, 0.75, window=7)  # a window's median averages it
    single = body.build([(c, k) for c, k, _ in shaky], ANKLE_Z, 0.3, 0.75)  # no frame numbers: the frames' own spread
    assert white.leg_ratio_sd < 0.5 * single.leg_ratio_sd
    assert body.ratio_band(150.0, 0.5, 0.0) == pytest.approx(0.0)
    assert body.ratio_band(150.0, 0.1, 0.01) > 3 * body.ratio_band(150.0, 0.5, 0.01)  # a lower camera: a wider band
    assert body.ratio_band(180.0, 0.1, 0.01) == pytest.approx(180.0 - body.knee_deg(0.51, 0.1, 1.0, rho0=0.5))
    assert np.isinf(body.ratio_band(150.0, 0.5, np.nan)) and np.isinf(body.ratio_band(150.0, 0.0, 0.01))


def test_the_straight_legs_scatter_takes_one_sample_per_window_of_the_longest_stances(monkeypatch):
    """Stances of a window's size, each with its own ratio error (1 cm in 0.5 m, kept by a window's median) and its
    own leg length: the build picks the longest stances, one sample each, so the spread is the stances' error."""
    cam, rng, per = camera(), np.random.default_rng(5), 15
    err, length = rng.normal(0.0, 0.01, 300), 0.9 + rng.normal(0.0, 0.02, 300)
    noise = rng.normal(0.0, [0.004, 0.005], (300 * per, 2))
    rows = {}
    monkeypatch.setattr(body, "leg", lambda cam, kp, *_: (*rows[int(kp[0, 0])], 0.1, np.array([2.0, 3.0])))
    monkeypatch.setattr(body, "facing_ratio", lambda *_: 1.0)
    frames = [(cam, np.full((17, 3), float(i)), i) for i in range(300 * per)]
    for scale in (1.0, 0.0):
        rows.update({i: (0.5 + scale * err[i // per] + n[0], length[i // per] + n[1]) for i, n in enumerate(noise)})
        got = body.build(frames[::-1], ANKLE_Z, 0.3, 0.75, window=7).leg_ratio_sd  # out of time order: it sorts them
        if scale:  # the stances' error, though one window's frames scatter by 0.004
            assert 0.6 * 0.01 < got < 1.6 * 0.01
        else:  # no stance error: a window's median leaves the frames' noise over sqrt(15)
            assert got < 0.3 * 0.01


def test_a_few_stances_do_not_shrink_the_straight_legs_scatter(monkeypatch):
    """30 stances of 17 frames apart from each other: the longest 5 % of overlapping windows came from two or three
    stances and read the scatter 2-5x too small; the build's spread is that of a knee window's median (median over
    seeds)."""
    rows, ratios = {}, []
    monkeypatch.setattr(body, "leg", lambda cam, kp, *_: (*rows[int(kp[0, 0])], 0.1, np.array([2.0, 3.0])))
    monkeypatch.setattr(body, "facing_ratio", lambda *_: 1.0)
    for seed in range(8):
        rng, frames = np.random.default_rng(seed), []
        for s in range(30):
            err, length = rng.normal(0.0, 0.01), 0.9 + rng.normal(0.0, 0.02)
            for i in range(17):
                rows[len(frames)] = (0.5 + err + rng.normal(0.0, 0.004), length + rng.normal(0.0, 0.01))
                frames.append((camera(), np.full((17, 3), float(len(frames))), 57 * s + i))
        f, rho = np.array([x[2] for x in frames], float), np.array([rows[i][0] for i in range(len(frames))])
        lo, hi = np.searchsorted(f, f - 8), np.searchsorted(f, f + 8, side="right")
        true = body.spread(np.array([np.median(rho[a:b]) for a, b in zip(lo, hi, strict=True)]))
        ratios.append(body.build(frames, ANKLE_Z, 0.3, 0.75, window=8).leg_ratio_sd / true)
    assert 0.6 < np.median(ratios) < 1.6


def test_wrist_ground_at_a_known_height():
    cam = camera()
    uv = cam.project(np.array([[2.2, 3.1, 0.8]]))[0]
    assert body.wrist_ground(cam, uv, 0.8) == pytest.approx([2.2, 3.1], abs=1e-6)


# ---------- serve legality ----------
def serve_case(cam, contact_z=0.6, paddle_up=False, conf=0.9):
    foot = np.array([4.3, -0.4])
    kp = pixels(cam, figure(foot, 155.0, wrist_z=contact_z + (-0.12 if paddle_up else 0.12)), conf)
    wrist = kp[body.WRIST[1], :2]
    tip = cam.project(np.array([[*figure(foot)[body.WRIST[1], :2], contact_z + (0.24 if paddle_up else -0.36)]]))[0]
    box = Box(min(wrist[0], tip[0]) - 10, min(wrist[1], tip[1]), max(wrist[0], tip[0]) + 10, max(wrist[1], tip[1]), 0.8)
    return kp, box, cam.project(np.array([[*foot, contact_z]]))[0]


def test_serve_paddle_envelope_and_an_accusation_needs_the_paddle():
    cam = camera()
    up_kp, up_box, uv = serve_case(cam, paddle_up=True)
    rise = up_kp[body.WRIST[1], 1] - up_box.y1  # the paddle's top over the wrist, px
    assert serve_legality(up_kp, up_box, uv, margin_px=rise / 2, paddle_px=rise * 2) == "UNCERTAIN"  # in the envelope
    assert serve_legality(up_kp, up_box, uv, margin_px=rise / 2, paddle_px=rise * 0.9) == "FAULT"  # beyond it
    kp, box, _ = serve_case(cam)
    high = cam.project(np.array([[4.3, -0.4, 1.35]]))[0]
    assert serve_legality(kp, None, high) == "UNCERTAIN"  # above the waist, but no paddle seen at the contact


def test_serve_legality_calls():
    cam = camera()
    assert serve_legality(*serve_case(cam)) == "OK"
    assert serve_legality(*serve_case(cam, contact_z=1.35)) == "FAULT"  # clearly above the waist
    assert serve_legality(*serve_case(cam, paddle_up=True)) == "FAULT"  # paddle head clearly above the wrist
    kp, box, uv = serve_case(cam)
    assert serve_legality(kp, None, uv) == "UNCERTAIN"  # the paddle unseen
    assert serve_legality(kp, box, None) == "UNCERTAIN"  # the contact unseen
    low = kp.copy()
    low[list(body.HIP), 2] = 0.1
    assert serve_legality(low, box, uv) == "UNCERTAIN"
    assert serve_legality(kp, tuple(np.r_[box.x1, box.y1, box.x2, box.y2]), uv) == "OK"  # a plain tuple box
    up_kp, up_box, _ = serve_case(cam, paddle_up=True)
    assert serve_legality(up_kp, up_box, None) == "FAULT"  # a visible paddle fault needs no contact height
    assert serve_legality(up_kp, up_box, uv, margin_px=1000.0) == "OK"  # nothing is clearly beyond a huge margin


def test_between_band():
    assert between(155.0, 2.0, 140.0, 170.0) is True
    assert between(175.0, 2.0, 140.0, 170.0) is False
    assert between(169.0, 2.0, 140.0, 170.0) is None


# ---------- the table ----------
def match(near_speed=0.0, far_y=11.0, contact_z=0.5, groundstroke=True, knee=120.0, cam=None, ready_knee=160.0,
          wrist_z=1.1):  # fmt: skip
    """A two-shot rally: B1 (far) serves, A1 (near) returns after a bounce on his half; A2 near, B2 far. After it
    (frames 120-239) everyone stands straight between points: the frames each player's build reads. Before frame 70
    everyone's knees are at `ready_knee`; every wrist is `wrist_z` up."""
    cam = camera() if cam is None else cam
    frames = np.arange(0, 240)
    rows, pose = [], []
    spots = {"A1": (2.0, 2.0), "A2": (4.5, 3.5), "B1": (2.0, far_y), "B2": (4.5, 10.0)}
    for f in frames:
        for pid, (x, y) in spots.items():
            x = x + (near_speed * min(f, 119) / FPS if pid == "A1" else 0.0)
            uv = cam.project(np.array([[x, y, 0.0]]))[0]
            rows.append(dict(frame=f, t=f / FPS, player_id=pid, team=pid[0], u=uv[0], v=uv[1], x=x, y=y, speed=0.0,
                             conf=0.9, interpolated=False))  # fmt: skip
            facing = (0.0, 1.0) if y < 6.7 else (0.0, -1.0)
            kd = 180.0 if f >= 120 else knee if pid == "A1" and f >= 70 else ready_knee if f < 70 else 160.0
            kp = pixels(cam, figure(np.array([x, y]), kd, facing=facing, wrist_z=wrist_z))
            pose.append(dict(frame=f, player_id=pid, kp=kp.ravel().tolist(), source="stream"))
    players, pose = pd.DataFrame(rows), pd.DataFrame(pose)
    shots = pd.DataFrame(
        [
            dict(shot_id=1, rally_id=0, idx=1, player_id="B1", team="B", frame=40, t=40 / FPS, contact_x=2.0,
                 contact_y=far_y, contact_z=0.6, is_volley=pd.NA, shot_type="serve", landing_x=np.nan, landing_y=np.nan),
            dict(shot_id=2, rally_id=0, idx=2, player_id="A1", team="A", frame=80, t=80 / FPS, contact_x=2.3,
                 contact_y=2.5, contact_z=contact_z, is_volley=not groundstroke, shot_type="return", landing_x=2.0,
                 landing_y=11.0),
        ]
    )  # fmt: skip
    shots["is_volley"] = shots.is_volley.astype("boolean")
    bounces = pd.DataFrame(dict(t=[70 / FPS], x=[2.2], y=[3.0]))
    return shots, players, pose, bounces, cam


NO_FLOORS = pd.DataFrame(dict(t=[], x=[], y=[]))


def table(floors=NO_FLOORS, shots=None, **kw):
    made, players, pose, bounces, cam = match(**kw)
    return technique_table(
        made if shots is None else shots, players, pose, bounces, floors, lambda f: cam, {}, CFG, FPS
    )


def test_table_rows_units_and_camera_honest_limits():
    report = {}
    made, players, pose, bounces, cam = match()
    t = technique_table(made, players, pose, bounces, NO_FLOORS, lambda f: cam, {}, CFG, FPS, report=report)
    assert report["builds"]["A1"]["leg_frames"] >= 10 and report["builds"]["B1"]["leg_frames"] == 0  # B: far only
    assert "band" in t.columns and t[t.check == "knee_vs_waist_bend"].band.notna().all()
    assert set(t.verdict) <= {"ok", "flag", "uncertain"}
    a1 = t[(t.shot_id == 2) & (t.player_id == "A1")].set_index("check")
    assert {"stationary_at_contact", "backpedal", "contact_in_front", "knee_vs_waist_bend", "early_prep"} <= set(
        a1.index
    )
    assert a1.loc["stationary_at_contact", "unit"] == "m/s" and a1.loc["stationary_at_contact", "verdict"] == "ok"
    assert a1.loc["knee_vs_waist_bend", "verdict"] == "ok"  # 120 deg on a low ball
    assert t.keyframe_path.isna().all()  # keyframes link their rows when `pba keyframes` writes them
    serve = t[(t.shot_id == 1) & (t.check == "serve_legality")]
    assert list(serve.verdict) == ["uncertain"]  # a far-side server
    assert serve.value.isna().all()
    readiness = t[(t.shot_id == 1) & t.player_id.isin(["A1", "A2"])]
    assert set(readiness.check) == {"ready_position", "set_at_opponent_contact"}
    far = t[(t.shot_id == 2) & t.player_id.isin(["B1", "B2"])]
    assert set(far.check) == {"ready_position", "set_at_opponent_contact"}  # B1 served 1.3 s ago: both judged
    assert (far[far.check == "set_at_opponent_contact"].verdict == "ok").all()
    assert len(far[far.check == "ready_position"]) == 2


def test_table_flags_and_checks_that_do_not_apply():
    t = table(near_speed=2.0, knee=175.0).set_index(["shot_id", "player_id", "check"])
    assert t.loc[(2, "A1", "stationary_at_contact"), "verdict"] == "flag"
    assert t.loc[(2, "A1", "stationary_at_contact"), "value"] == pytest.approx(2.0, abs=0.05)
    assert t.loc[(2, "A1", "knee_vs_waist_bend"), "verdict"] == "flag"
    high = table(contact_z=1.1)
    assert "knee_vs_waist_bend" not in set(high.check)
    volley = table(groundstroke=False)
    assert "early_prep" not in set(volley.check)


def test_a_far_player_gets_his_shoulder_width_but_no_legs():
    shots, players, pose, bounces, cam = match()
    seen = Seen(players, pose, lambda f: cam, {}, CFG, FPS)
    b1 = seen.builds["B1"]
    assert b1.shoulder_half_m == pytest.approx(0.2, abs=0.02) and np.isnan(b1.leg_ratio)  # the facing test, no knee
    foot = seen.position("B1", 80)
    assert body.facing_sign(cam, seen.pose("B1", 80), foot, body.net_facing(foot[1]), 0.3, seen.half("B1")) == 1.0


def test_a_foot_faster_than_any_body_keeps_its_value_without_a_verdict():
    t = table(near_speed=9.0).set_index(["shot_id", "player_id", "check"])  # beyond `qc.max_player_speed_mps`
    row = t.loc[(2, "A1", "stationary_at_contact")]
    assert row.value == pytest.approx(9.0, abs=0.2) and row.verdict == "uncertain"
    assert t.loc[(2, "A1", "backpedal"), "verdict"] == "uncertain"


def test_the_serve_near_side_and_a_drop_serve_is_exempt():
    shots, *_ = match()
    near = shots.assign(player_id=["A1", "A2"], team=["A", "A"], contact_x=[2.4, 4.5], contact_y=[2.0, 3.5])
    t = table(shots=near.iloc[:1])
    serve = t[t.check == "serve_legality"]
    assert list(serve.verdict) == ["uncertain"]  # no paddle box seen in the test stream
    dropped = table(shots=near.iloc[:1], floors=pd.DataFrame(dict(t=[40 / FPS - 0.5], x=[2.3], y=[2.2])))
    assert list(dropped[dropped.check == "serve_legality"].verdict) == ["ok"]  # 7.D: the 7.C criteria do not apply
    ritual = table(shots=near.iloc[:1], floors=pd.DataFrame(dict(t=[40 / FPS - 1.2], x=[2.3], y=[2.2])))
    assert list(ritual[ritual.check == "serve_legality"].verdict) == ["uncertain"]  # a bounce long before: no drop


def test_a_ground_homography_frame_reads_speeds_but_no_geometry():
    from pickleball_analysis.calib.ground import GroundHomography

    shots, players, pose, bounces, cam = match(near_speed=2.0)
    H = (cam.K @ np.c_[cam.R, cam.t])[:, [0, 1, 3]]  # the floor plane's homography
    gh = GroundHomography(H_world_to_img=H, H_img_to_world=np.linalg.inv(H), reproj_err_px=0.0, n_kps=14)
    t = technique_table(shots, players, pose, bounces, NO_FLOORS, lambda f: gh, {}, CFG, FPS)
    a1 = t[(t.shot_id == 2) & (t.player_id == "A1")].set_index("check")
    assert a1.loc["stationary_at_contact", "verdict"] == "flag"  # the foot through the homography
    assert (a1.loc[["contact_in_front", "knee_vs_waist_bend"], "verdict"] == "uncertain").all()  # need a camera
    assert a1.loc["early_prep", "verdict"] == "ok"  # read in the image: the wrist relative to the hips


def test_an_unknown_hitters_team_judges_nobody_ready_and_far_values_are_not_read():
    shots, *_ = match()
    t = table(shots=shots.assign(team=["B", None]))
    assert not len(t[(t.shot_id == 2) & (t.player_id != "A1")])
    far = table(shots=shots.assign(player_id=["B1", "B2"], team=["B", "B"], contact_y=[11.0, 10.0], idx=[1, 2]))
    b2 = far[(far.shot_id == 2) & (far.player_id == "B2")].set_index("check")
    assert b2.loc["stationary_at_contact", "verdict"] == "uncertain" and np.isnan(
        b2.loc["stationary_at_contact", "value"]
    )
    assert b2.loc["backpedal", "verdict"] == "ok"  # a far-side check


def replaced(pose, pid, kp, before=120):
    """The pose table with `pid`'s keypoints replaced by `kp` before frame `before` (his straight frames kept)."""
    out = pose.copy()
    out["kp"] = [kp.ravel().tolist() if p == pid and f < before else k
                 for f, p, k in zip(out.frame, out.player_id, out.kp, strict=True)]  # fmt: skip
    return out


def test_a_side_on_torso_leaves_the_knee_unseen():
    cam = camera()
    shots, players, pose, bounces, _ = match()
    seen = Seen(players, pose, lambda f: cam, {}, CFG, FPS)
    assert seen.knee("A1", 85, seen.position("A1", 85))[0] == pytest.approx(120.0, abs=1.0)
    assert seen.builds["A1"].leg_ratio == pytest.approx(0.5, abs=0.005)  # his straight frames
    side = replaced(pose, "A1", pixels(cam, figure(np.array([2.0, 2.0]), 120.0, facing=(1.0, 0.0))))
    seen = Seen(players, side, lambda f: cam, {}, CFG, FPS)
    assert seen.knee("A1", 85, seen.position("A1", 85)) is None
    half = np.array([np.sin(np.radians(30)), np.cos(np.radians(30))])  # turned 30 deg: read, the turn scaled out
    turned = replaced(pose, "A1", pixels(cam, figure(np.array([2.0, 2.0]), 130.0, facing=half)))
    seen = Seen(players, turned, lambda f: cam, {}, CFG, FPS)
    assert seen.knee("A1", 85, seen.position("A1", 85))[0] == pytest.approx(130.0, abs=4.0)


def test_a_knee_without_a_build_or_outside_the_body_is_uncertain_with_its_value():
    cam = camera()
    shots, players, pose, bounces, _ = match(knee=120.0)
    alone = pose[(pose.player_id != "A1") | pose.frame.between(78, 86)]  # 9 frames of A1: too few for a build
    t = technique_table(shots, players, alone, bounces, NO_FLOORS, lambda f: cam, {}, CFG, FPS).set_index(
        ["shot_id", "player_id", "check"]
    )
    assert t.loc[(2, "A1", "knee_vs_waist_bend"), "verdict"] == "uncertain"
    misplaced = pose.copy()  # his knees read at his hips: a deep "knee" his legs' length does not bear out
    kp = pixels(cam, figure(np.array([2.0, 2.0]), 175.0, knee_up=0.35))
    seen = Seen(players, replaced(misplaced, "A1", kp), lambda f: cam, {}, CFG, FPS)
    value, noise, band = seen.knee("A1", 85, seen.position("A1", 85))
    assert value < 120.0 and np.isinf(noise) and np.isinf(band)  # kept, no verdict
    far = table(shots=shots.assign(contact_z=[0.6, 0.0])).set_index(["shot_id", "player_id", "check"])  # wrist 1.1 m up
    reach = far.loc[(2, "A1", "contact_in_front")]
    assert reach.value > 1.6 and reach.verdict == "uncertain"  # beyond reach (SPEC v2.16): no call, value kept


def test_knee_vs_waist_decides_by_the_straight_legs_scatter_and_ready_by_the_noise(monkeypatch):
    shots, players, pose, bounces, cam = match(knee=140.0)
    run = lambda: technique_table(shots, players, pose, bounces, NO_FLOORS, lambda f: cam, {}, CFG, FPS)  # noqa: E731
    steady = run().set_index(["shot_id", "player_id", "check"])
    built = body.build
    monkeypatch.setattr(body, "build", lambda *a, **k: replace(built(*a, **k), leg_ratio_sd=0.03))  # D-PUB-like scatter
    shaky = run().set_index(["shot_id", "player_id", "check"])
    knee, ready = (2, "A1", "knee_vs_waist_bend"), (1, "A1", "ready_position")
    assert steady.loc[knee, "verdict"] == "ok" and shaky.loc[knee, "verdict"] == "uncertain"  # 140 deg within its band
    assert (
        shaky.loc[knee, "band"] > 10.0 * steady.loc[knee, "band"]
        and shaky.loc[knee, "value"] == steady.loc[knee, "value"]
    )
    assert shaky.loc[ready, "band"] == steady.loc[ready, "band"]  # ready_position: the window's noise (Question 62)
    assert np.isnan(shaky.loc[(2, "A1", "contact_in_front"), "band"])  # no band (Question 63)


LOW_CAMERA = dict(pos=(3.048, -3.0, 2.0), target=(3.048, 6.7, 0.5))  # tan 0.29 at A1's knee (D-PUB's #27 / #107)


def test_depth_read_from_height_is_decided_only_where_the_camera_looks_down_enough():
    """SPEC v2.18: below `technique.depth_tan_min` at the point, knee_vs_waist_bend's ok, ready_position's knee part
    and contact_in_front (both ways) are uncertain with their values kept; a straight leg's flag stands."""
    low = camera(**LOW_CAMERA)
    run = lambda **kw: technique_table(*match(**kw)[:4], NO_FLOORS, lambda f: kw["cam"], {}, CFG, FPS).set_index(  # noqa: E731
        ["shot_id", "player_id", "check"]
    )
    high, under = run(cam=camera()), run(cam=low)
    knee, front, ready = (2, "A1", "knee_vs_waist_bend"), (2, "A1", "contact_in_front"), (1, "A1", "ready_position")
    assert high.loc[knee, "verdict"] == "ok" and under.loc[knee, "verdict"] == "uncertain"
    assert under.loc[knee, "value"] == pytest.approx(120.0, abs=3.0) and np.isfinite(under.loc[knee, "band"])
    assert high.loc[ready, "verdict"] == "ok" and under.loc[ready, "verdict"] == "uncertain"
    assert under.loc[ready, "value"] == pytest.approx(160.0, abs=3.0)
    stationary = (2, "A1", "stationary_at_contact")
    assert under.loc[stationary, "verdict"] == high.loc[stationary, "verdict"] == "ok"  # no depth in a foot speed
    straight = run(cam=low, knee=175.0)
    assert straight.loc[knee, "verdict"] == "flag"  # a straight leg is not ambiguous at any depression
    high_front = run(cam=camera(), contact_z=1.1).loc[front]  # the ball at the wrist's own height: 0.3 m ahead
    low_front = run(cam=low, contact_z=1.1).loc[front]
    assert high_front.verdict == "ok" and low_front.verdict == "uncertain"
    assert low_front.value == pytest.approx(high_front.value, abs=0.05) == pytest.approx(0.3, abs=0.05)  # kept


def test_below_the_bound_a_flag_read_from_depth_goes_and_the_others_stand():
    """contact_in_front's flag is read from depth too ("both ways"); ready_position's flags from a knee outside the
    ready range or a dropped wrist are not read from depth and stand."""
    low = camera(**LOW_CAMERA)

    def run(cam, shots=None, **kw):
        made, players, pose, bounces, _ = match(cam=cam, **kw)
        table = technique_table(made if shots is None else shots, players, pose, bounces, NO_FLOORS, lambda f: cam, {},
                                CFG, FPS)  # fmt: skip
        return table.set_index(["shot_id", "player_id", "check"])

    back = match(contact_z=1.1)[0].assign(landing_y=[np.nan, -5.0])  # the shot goes back past him: the wrist behind
    front, ready = (2, "A1", "contact_in_front"), (1, "A1", "ready_position")
    assert run(camera(), back, contact_z=1.1).loc[front, "verdict"] == "flag"
    assert run(low, back, contact_z=1.1).loc[front, "verdict"] == "uncertain"
    for kw in (dict(ready_knee=176.0), dict(wrist_z=0.6)):  # a straight knee; the paddle dropped below the hips
        assert run(camera(), **kw).loc[ready, "verdict"] == "flag"
        assert run(low, **kw).loc[ready, "verdict"] == "flag", kw


@pytest.mark.parametrize(("step", "verdict"), [(-1e-9, "ok"), (1e-9, "uncertain")])
def test_the_depth_bound_is_the_config_key(step, verdict):
    cam = camera()
    tan = body.depression(cam, np.array([2.0, 2.0]), 0.5)  # 0.64 at A1's knee: the camera 4.5 m above it
    cfg = load_config(overrides={"technique": {"depth_tan_min": tan + step}})
    shots, players, pose, bounces, _ = match(cam=cam)
    t = technique_table(shots, players, pose, bounces, NO_FLOORS, lambda f: cam, {}, cfg, FPS)
    assert t.set_index(["shot_id", "player_id", "check"]).loc[(2, "A1", "knee_vs_waist_bend"), "verdict"] == verdict


def test_a_too_deep_ready_knee_is_unseen_below_the_bound_and_a_too_straight_one_stands():
    """SPEC v2.19 (Answer 68): a ready knee under `ready_knee_min_deg` reads like an ok one (hips back read as a bend)."""
    ready = (1, "A1", "ready_position")

    def verdict(cam, knee):
        t = technique_table(*match(cam=cam, ready_knee=knee)[:4], NO_FLOORS, lambda f: cam, {}, CFG, FPS)
        return t.set_index(["shot_id", "player_id", "check"]).loc[ready]

    high, low = camera(), camera(**LOW_CAMERA)
    deep_high, deep_low = verdict(high, 120.0), verdict(low, 120.0)  # 20 deg deeper than the 140 deg floor
    assert deep_high.verdict == "flag" and deep_low.verdict == "uncertain"
    assert deep_low.value == pytest.approx(120.0, abs=4.0)  # the value kept
    assert verdict(high, 176.0).verdict == verdict(low, 176.0).verdict == "flag"  # too straight: not ambiguous


def test_a_foot_point_from_a_box_cut_by_the_frames_bottom_edge_is_not_measured():
    """SPEC v2.19 (Answer 66): A1's box cut by the bottom edge (his foot pixel on the last row, the tracker's clamp, or
    where the detector ends a cut body's box, 10 rows above it) measures no foot point and no ankles, so the checks
    that read them are uncertain, his foot speed too; nobody else moves; without the frame's size nothing is cut. Only
    the cut frames go: cut around his contact, it is unseen; cut after the rally, nothing of his contacts moves."""
    shots, players, pose, bounces, cam = match()
    a1 = players.player_id == "A1"

    def run(rows, size):
        t = technique_table(shots, rows, pose, bounces, NO_FLOORS, lambda f: cam, {}, CFG, FPS, image_size=size)
        return t.set_index(["shot_id", "player_id", "check"])

    kept = run(players, (1920, 1080))
    cuts = {name: players.assign(v=players.v.where(~a1, v)) for name, v in (("bottom row", 1079.0), ("band", 1070.0))}
    for name, rows in cuts.items():
        seen = run(rows, (1920, 1080))
        for check in ("contact_in_front", "knee_vs_waist_bend"):
            key = (2, "A1", check)
            assert kept.loc[key, "verdict"] in ("ok", "flag") and seen.loc[key, "verdict"] == "uncertain", (name, check)
        assert np.isnan(seen.loc[(2, "A1", "contact_in_front"), "value"]), name  # no foot point: nothing from it
        still = (2, "A1", "stationary_at_contact")  # the ankles of a cut box are guesses too: no foot speed at all
        assert kept.loc[still, "verdict"] == "ok" and seen.loc[still, "verdict"] == "uncertain", name
        assert np.isnan(seen.loc[still, "value"]), name
        others = [i for i in kept.index if i[1] != "A1"]
        assert seen.loc[others, "verdict"].tolist() == kept.loc[others, "verdict"].tolist(), name
    unknown = run(cuts["bottom row"], None)
    assert np.isfinite(unknown.loc[(2, "A1", "contact_in_front"), "value"])  # no frame size: no edge, all measured
    near, after = (a1 & players.frame.between(*span) for span in ((76, 84), (100, 239)))  # part of his track cut
    seen = run(players.assign(v=players.v.where(~near, 1070.0)), (1920, 1080))  # his contact's frames (80 +- 4)
    assert seen.loc[(2, "A1", "contact_in_front"), "verdict"] == "uncertain"
    seen = run(players.assign(v=players.v.where(~after, 1070.0)), (1920, 1080))  # after the rally: his contacts whole
    assert seen.verdict.tolist() == kept.verdict.tolist()
    assert np.allclose(seen.value.to_numpy(float), kept.value.to_numpy(float), equal_nan=True)


def test_the_bottom_edges_band_is_a_share_of_the_frames_height():
    """`technique.edge_cut_frac` 0.013: of 1080 rows a foot at 1066 is cut and one at 1065 is not; of 720 rows, 710.7
    and 710."""
    shots, players, pose, bounces, cam = match()
    a1 = players.player_id == "A1"
    for size, v, cut in (((1920, 1080), 1065.0, False), ((1920, 1080), 1066.0, True), ((1280, 720), 710.0, False),
                         ((1280, 720), 710.7, True)):  # fmt: skip
        seen = Seen(players.assign(v=players.v.where(~a1, v)), pose, lambda f: cam, {}, CFG, FPS, image_size=size)
        assert ((0, "A1") in seen.edge) is cut, (size, v)
        assert seen.edge == ({(f, "A1") for f in range(240)} if cut else set()), (size, v)
    wider = load_config(None, overrides={"technique": {"edge_cut_frac": 0.02}})  # SPEC v2.20: the band is config
    seen = Seen(
        players.assign(v=players.v.where(~a1, 1059.0)), pose, lambda f: cam, {}, wider, FPS, image_size=(1920, 1080)
    )
    assert (0, "A1") in seen.edge  # 1059 >= 1080 x 0.98 = 1058.4


def test_a_low_ball_without_the_shots_fitted_height_reads_the_fits_ball():
    shots, players, pose, bounces, cam = match()
    unfit = shots.assign(contact_z=[0.6, np.nan])
    ball = pd.DataFrame(dict(frame=[78, 79], u=[900.0, 905.0], v=[600.0, 602.0], z=[np.nan, 0.4]))  # fitted at 79
    t = technique_table(unfit, players, pose, bounces, NO_FLOORS, lambda f: cam, {}, CFG, FPS, ball=ball)
    assert "knee_vs_waist_bend" in set(t[t.shot_id == 2].check)
    t = technique_table(
        unfit, players, pose, bounces, NO_FLOORS, lambda f: cam, {}, CFG, FPS, ball=ball.assign(z=np.nan)
    )
    assert "knee_vs_waist_bend" not in set(t[t.shot_id == 2].check)  # no fitted height at all: no low ball


def test_incoming_bounce_and_stride():
    shots, players, pose, bounces, cam = match()
    prep = float(CFG.technique.prep_s)
    assert incoming(shots, bounces, 1, True, prep) == pytest.approx(70 / FPS)
    assert incoming(shots, bounces, 1, False, prep) is None  # the bounce is on the near half
    old = pd.DataFrame(dict(t=[80 / FPS - 2.0], x=[2.2], y=[3.0]))
    assert incoming(shots.iloc[1:].reset_index(drop=True), old, 0, True, prep) is None  # beyond prep_s
    assert stride(29.97) == 1 and stride(59.94) == 2


def test_targets_cover_the_checks_and_the_prep_window():
    shots, players, pose, bounces, cam = match()
    want = technique_targets(shots, players, bounces, 60.0, CFG)
    a1 = want[want.player_id == "A1"].frame
    assert a1.min() == 80 - 90 and (a1 % 2 == 0).all()  # prep_s before, on the 30 Hz grid
    b2 = set(want[want.player_id == "B2"].frame)
    assert b2 == set(range(80 - 14, 80 + 16, 2))  # +- KNEE_S at A1's contact only (B1, his partner, served)
    assert set(want.player_id) == {"A1", "A2", "B1", "B2"}


def test_seen_velocity_is_the_foot_slope():
    shots, players, pose, bounces, cam = match(near_speed=1.5)
    seen = Seen(players, pose, lambda f: cam, {}, CFG, FPS)
    assert seen.velocity("A1", 60) == pytest.approx([1.5, 0.0], abs=0.02)
    assert seen.velocity("ZZ", 60) is None


def test_event_rows_drop_the_technique_pose():
    pose = pd.DataFrame(dict(frame=[1, 2], player_id=["A1", "A1"], kp=[[0.0] * 51] * 2,
                             source=["yolo26s-pose.pt", "yolo26s-pose.pt" + TECH_SOURCE]))  # fmt: skip
    assert list(event_rows(pose).frame) == [1]
    assert event_rows(None) is None


# ---------- K22 / K23 and keyframes ----------
def test_k22_k23_from_the_table():
    out = empty_metrics({}, {"A": ["A1", "A2"], "B": ["B1", "B2"]})
    tech = pd.DataFrame(dict(shot_id=[1, 2, 3], player_id=["A1", "A1", "A1"], check=["early_prep"] * 2 + ["backpedal"],
                             value=[300.0, -100.0, 0.2], unit=["ms", "ms", "m/s"], verdict=["ok", "flag", "uncertain"],
                             keyframe_path=[None] * 3))  # fmt: skip
    fill(tech, out)
    k = out["players"]["A1"]["K22_technique"]
    assert k["early_prep"]["counts"] == {"ok": 1, "flag": 1, "uncertain": 0}
    assert k["early_prep"]["pct"]["ok"] == pytest.approx(0.5)
    assert k["ready_position"]["pct"]["ok"] is None and k["ready_position"]["counts"]["ok"] == 0
    assert out["players"]["A1"]["K23_prep_lead_ms"]["median"] == pytest.approx(100.0)
    assert out["players"]["B1"]["K23_prep_lead_ms"]["n"] == 0
    empty = empty_metrics({}, {"A": ["A1"], "B": ["B1"]})
    fill(tech.iloc[:0], empty)
    assert empty["players"]["A1"]["K22_technique"]["early_prep"]["counts"]["ok"] is None  # no table: null


def test_keyframe_caption_and_render():
    rows = pd.DataFrame(dict(check=["contact_in_front", "serve_legality", "knee_vs_waist_bend"], value=[0.31, np.nan, 131.4],
                             unit=["m", None, "deg"], verdict=["ok", "uncertain", "ok"], band=[np.nan, np.nan, 6.2]))  # fmt: skip
    lines = caption(7, "A1", "drive", rows)
    assert lines[0] == "Cú #7 · A1 · đánh mạnh" and "0,31 m" in lines[1] and lines[2].endswith("chưa rõ")
    assert "131 ± 6 deg" in lines[3]  # SPEC v2.16: value ± band
    wild = rows.assign(value=[-3.84, np.nan, 255.0], verdict="uncertain")  # outside what a body shows (SPEC v2.17)
    shown = caption(7, "A1", "drive", wild, fastest=8.0)
    assert shown[1].endswith(": — — chưa rõ") and shown[3].endswith(": — — chưa rõ") and "3,84" not in "".join(shown)
    fast = pd.DataFrame(dict(check=["stationary_at_contact"], value=[8.18], unit=["m/s"], verdict=["uncertain"]))
    assert ": —" in caption(7, "A1", "drive", fast, fastest=8.0)[1] and "8,18" in caption(7, "A1", "drive", fast)[1]
    cam = camera()
    kp = pixels(cam, figure(np.array([3.0, 3.0])))
    img = render(np.zeros((1080, 1920, 3), np.uint8), kp, lines, 0.3)
    assert img.ndim == 3 and img.shape[0] > 420


def test_keyframe_jobs_are_the_near_side_shots_with_pose():
    shots, players, pose, bounces, cam = match()
    tech = table()
    todo = jobs(dict(technique=tech, shots=shots, pose=pose, players=players), FPS)
    assert list(todo) == [80] and todo[80][0][:2] == ("keyframes/2.jpg", 2)  # A1's return; B1's serve is far
