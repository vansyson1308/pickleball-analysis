"""Technique (SPEC 5.8, M6 round 1 A): body geometry from one camera, the serve's legality, the technique table,
its pose targets, K22 / K23, keyframe captions."""

from __future__ import annotations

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


def figure(foot, knee_deg=155.0, facing=(0.0, 1.0), wrist_z=1.1, conf=0.9) -> np.ndarray:
    """World (17, 3) keypoints of a test figure: hips over the ankles, equal bones, knees flexed forward."""
    f = np.r_[np.asarray(facing, float) / np.linalg.norm(facing), 0.0]
    r = np.cross(f, [0.0, 0.0, 1.0])
    b = np.radians((180.0 - knee_deg) / 2)  # shin tilt; the thigh tilts back by as much
    kp = np.zeros((17, 3))
    for side, s in ((0, -1.0), (1, 1.0)):
        ankle = np.r_[foot, ANKLE_Z] + s * 0.2 * r
        knee = ankle + SHIN * (np.sin(b) * f + np.cos(b) * np.array([0, 0, 1.0]))
        hip = knee + THIGH * (-np.sin(b) * f + np.cos(b) * np.array([0, 0, 1.0]))
        kp[body.ANKLE[side]], kp[body.KNEE[side]], kp[body.HIP[side]] = ankle, knee, hip
        kp[body.SHOULDER[side]] = hip + np.array([0, 0, 0.5])
        kp[body.WRIST[side]] = np.r_[foot, wrist_z] + s * 0.2 * r + 0.3 * f
    kp[0] = kp[list(body.SHOULDER)].mean(axis=0) + np.array([0, 0, 0.2])
    return kp


def pixels(cam: Camera, world: np.ndarray, conf: float = 0.9) -> np.ndarray:
    return np.c_[cam.project(world), np.full(len(world), conf)]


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
    assert body.knee_frame(cam, kp, ANKLE_Z, 0.3) == pytest.approx(deg, abs=0.6)


def test_knee_frame_from_the_front_and_low_confidence():
    cam = camera()
    far = pixels(cam, figure(np.array([3.0, 11.0]), 150.0, facing=(0.0, -1.0)))
    assert body.knee_frame(cam, far, ANKLE_Z, 0.3) == pytest.approx(150.0, abs=1.0)
    weak = far.copy()
    weak[list(body.KNEE), 2] = 0.1
    assert np.isnan(body.knee_frame(cam, weak, ANKLE_Z, 0.3))


def test_knee_deg_is_straight_for_a_straight_or_side_view():
    assert body.knee_deg(0.5, 0.5, 1.0) == pytest.approx(180.0)
    assert body.knee_deg(0.45, 0.5, 1.0) == pytest.approx(180.0)  # hyperextended reads straight
    assert np.isnan(body.knee_deg(0.6, 0.5, 0.0))  # seen side-on: no depth to read


def test_facing_sign_from_the_shoulders_order():
    cam, foot = camera(), np.array([3.0, 3.0])
    kp = pixels(cam, figure(foot))
    assert body.facing_sign(cam, kp, foot, (0.0, 1.0), 0.3) == 1.0
    turned = pixels(cam, figure(foot, facing=(0.0, -1.0)))
    assert body.facing_sign(cam, turned, foot, (0.0, 1.0), 0.3) == -1.0
    turned[list(body.SHOULDER), 2] = 0.1
    assert np.isnan(body.facing_sign(cam, turned, foot, (0.0, 1.0), 0.3))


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
def match(near_speed=0.0, far_y=11.0, contact_z=0.5, groundstroke=True, knee=120.0):
    """A two-shot rally: B1 (far) serves, A1 (near) returns after a bounce on his half; A2 near, B2 far."""
    cam = camera()
    frames = np.arange(0, 120)
    rows, pose = [], []
    spots = {"A1": (2.0, 2.0), "A2": (4.5, 3.5), "B1": (2.0, far_y), "B2": (4.5, 10.0)}
    for f in frames:
        for pid, (x, y) in spots.items():
            x = x + (near_speed * f / FPS if pid == "A1" else 0.0)
            uv = cam.project(np.array([[x, y, 0.0]]))[0]
            rows.append(dict(frame=f, t=f / FPS, player_id=pid, team=pid[0], u=uv[0], v=uv[1], x=x, y=y, speed=0.0,
                             conf=0.9, interpolated=False))  # fmt: skip
            facing = (0.0, 1.0) if y < 6.7 else (0.0, -1.0)
            kd = knee if pid == "A1" and f >= 70 else 160.0
            kp = pixels(cam, figure(np.array([x, y]), kd, facing=facing))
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
    t = table()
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


def test_a_side_on_torso_leaves_the_knee_unseen():
    cam = camera()
    shots, players, pose, bounces, _ = match()
    seen = Seen(players, pose, lambda f: cam, {}, CFG, FPS)
    assert seen.knee("A1", 85, seen.position("A1", 85)) is not None
    side = pose.copy()
    side["kp"] = [pixels(cam, figure(np.array([2.0, 2.0]), 120.0, facing=(1.0, 0.0))).ravel().tolist()
                  if p == "A1" else k for p, k in zip(side.player_id, side.kp, strict=True)]  # fmt: skip
    seen = Seen(players, side, lambda f: cam, {}, CFG, FPS)
    assert seen.knee("A1", 85, seen.position("A1", 85)) is None
    half = np.array([np.sin(np.radians(30)), np.cos(np.radians(30))])  # turned 30 deg: read, the turn scaled out
    turned = pose.copy()
    turned["kp"] = [pixels(cam, figure(np.array([2.0, 2.0]), 130.0, facing=half)).ravel().tolist()
                    if p == "A1" else k for p, k in zip(turned.player_id, turned.kp, strict=True)]  # fmt: skip
    seen = Seen(players, turned, lambda f: cam, {}, CFG, FPS)
    assert seen.knee("A1", 85, seen.position("A1", 85))[0] == pytest.approx(130.0, abs=4.0)


def test_incoming_bounce_and_stride():
    shots, players, pose, bounces, cam = match()
    assert incoming(shots, bounces, 1, True) == pytest.approx(70 / FPS)
    assert incoming(shots, bounces, 1, False) is None  # the bounce is on the near half
    old = pd.DataFrame(dict(t=[80 / FPS - 2.0], x=[2.2], y=[3.0]))
    assert incoming(shots.iloc[1:].reset_index(drop=True), old, 0, True) is None  # beyond PREP_S: not this shot's
    assert stride(29.97) == 1 and stride(59.94) == 2


def test_targets_cover_the_checks_and_the_prep_window():
    shots, players, pose, bounces, cam = match()
    want = technique_targets(shots, players, bounces, 60.0)
    a1 = want[want.player_id == "A1"].frame
    assert a1.min() == 80 - 90 and (a1 % 2 == 0).all()  # PREP_S before, on the 30 Hz grid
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
    rows = pd.DataFrame(dict(check=["contact_in_front", "serve_legality"], value=[0.31, np.nan], unit=["m", None],
                             verdict=["ok", "uncertain"]))  # fmt: skip
    lines = caption(7, "A1", "drive", rows)
    assert lines[0] == "Cú #7 · A1 · đánh mạnh" and "0,31 m" in lines[1] and lines[2].endswith("chưa rõ")
    cam = camera()
    kp = pixels(cam, figure(np.array([3.0, 3.0])))
    img = render(np.zeros((1080, 1920, 3), np.uint8), kp, lines, 0.3)
    assert img.ndim == 3 and img.shape[0] > 420


def test_keyframe_jobs_are_the_near_side_shots_with_pose():
    shots, players, pose, bounces, cam = match()
    tech = table()
    todo = jobs(dict(technique=tech, shots=shots, pose=pose, players=players), FPS)
    assert list(todo) == [80] and todo[80][0][:2] == ("keyframes/2.jpg", 2)  # A1's return; B1's serve is far
