"""Contact candidates are rows with evidence; only the physically unambiguous types are applied (SPEC 5.6 v2.9)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from synth_helpers import IMAGE_SIZE
from test_contacts import _scene

from pickleball_analysis import load_config
from pickleball_analysis.events.contacts import struck_behind
from pickleball_analysis.events.hits import track_contacts
from pickleball_analysis.io.tables import CONTACT_KINDS, TABLE_SCHEMAS, conform
from pickleball_analysis.physics.flights import reconstruct


def _typed(candidates=None, *, fps=60):
    stream, players, timeline = _scene(fps)
    cfg = load_config()
    ball, raw, _ = track_contacts(stream, players, timeline, IMAGE_SIZE, cfg)
    return reconstruct(ball, raw if candidates is None else candidates(raw), players, stream, timeline, cfg), raw


def test_every_candidate_is_a_row_with_its_evidence():
    (_, contacts, events, _, _), raw = _typed()
    assert list(contacts.columns) == list(TABLE_SCHEMAS["contacts"])
    assert len(contacts) == len(raw) and set(contacts.kind) <= set(CONTACT_KINDS)
    assert list(contacts.contact_id) == list(range(1, len(contacts) + 1))
    assert sorted(contacts.kind) == ["floor", "paddle"] and sorted(events.type) == ["bounce", "hit"]
    paddle = json.loads(contacts.loc[contacts.kind == "paddle", "evidence"].iloc[0])
    for key in ("height_m", "speed_in_mps", "speed_out_mps", "dv_px_s", "next_bounce_s", "next_bounce_side"):
        assert paddle[key] is not None, key
    assert "paddle_m" in paddle and "depth_contradicted" in paddle and "size_depth_inside" in paddle
    assert 0.5 < paddle["height_m"] < 1.5 and paddle["next_bounce_side"] == -1  # contact at 1 m; lands near side
    hit = json.loads(events.loc[events.type == "hit", "attrs"].iloc[0])
    assert hit["contact_id"] == int(contacts.loc[contacts.kind == "paddle", "contact_id"].iloc[0])


def test_no_velocity_change_is_typed_none_and_is_not_an_event():
    def smooth(raw):
        raw = raw.copy()
        index = raw.index[raw.type == "hit"][0]
        raw.at[index, "attrs"] = json.dumps(json.loads(raw.at[index, "attrs"]) | {"smooth": True})
        return raw

    (_, contacts, events, shots, _), _ = _typed(smooth)
    assert sorted(contacts.kind) == ["floor", "none"]
    assert list(events.type) == ["bounce"] and shots.empty


def test_a_ground_contact_outside_the_court_volume_is_foreign():
    def far_bounce(raw):
        raw = raw.copy()
        index = raw.index[raw.type == "bounce"][0]
        attrs = json.loads(raw.at[index, "attrs"])
        raw.at[index, "attrs"] = json.dumps(attrs | {"u": attrs["u"] - 900.0})  # far left of the court
        return conform(raw, "events")

    (_, contacts, events, _, _), _ = _typed(far_bounce)
    assert "foreign" in set(contacts.kind) and "bounce" not in set(events.type)
    assert pd.isna(contacts.event_id).all() and np.isfinite(contacts.conf).all()


def test_box_size_tells_a_far_players_contact_from_a_bounce_behind_him():
    """One image point, two places: at the player in reach, or on the floor behind him (a far player's return and a
    floor bounce both turn upward in the image); the box size decides only when it excludes one (no fitted depth)."""
    from synth_helpers import camera_matrix

    from pickleball_analysis.calib.camera import Camera
    from pickleball_analysis.events.contacts import box_ratio, critical_value, place
    from pickleball_analysis.geometry import BALL_DIAMETER_M

    intrinsic = np.array([[1000.0, 0, 640], [0, 1000, 360], [0, 0, 1]])
    extrinsic = np.linalg.solve(intrinsic, camera_matrix())
    camera = Camera(intrinsic, extrinsic[:, :3], extrinsic[:, 3], IMAGE_SIZE)
    cfg, scale = load_config(), (float(np.log(1.4)), 0.1)  # boxes 1.4 x the ball, 10 % scatter
    player, contact = np.array([3.0, 10.0]), np.array([3.0, 10.0, 1.8])
    pixel = camera.project(contact[None])[0]
    ground = np.r_[camera.image_to_ground([pixel])[0], 0.0]

    def box(point):
        return 1.4 * camera.focal * BALL_DIAMETER_M / float(camera.R[2] @ point + camera.t[2])

    critical = critical_value(cfg)
    assert np.isclose(box_ratio(camera, contact, box(contact)), scale[0])
    assert place(camera, player, pixel, box(contact), scale, critical, cfg) == [False, True]  # at him: a contact
    assert place(camera, player, pixel, box(ground), scale, critical, cfg)[0] is True  # on the floor: stays floor
    near = np.r_[camera.image_to_ground([camera.project(np.array([[3.0, 10.0, 0.25]]))[0]])[0], 0.0]
    assert place(camera, player, camera.project(near[None])[0], box(near), scale, critical, cfg) == [True, True]


def test_box_scale_is_calibrated_on_floor_contacts_away_from_players_only():
    from synth_helpers import camera_matrix

    from pickleball_analysis.calib.camera import Camera
    from pickleball_analysis.calib.timeline import CalibrationTimeline
    from pickleball_analysis.events.contacts import box_scale
    from pickleball_analysis.geometry import BALL_DIAMETER_M

    intrinsic = np.array([[1000.0, 0, 640], [0, 1000, 360], [0, 0, 1]])
    extrinsic = np.linalg.solve(intrinsic, camera_matrix())
    camera = Camera(intrinsic, extrinsic[:, :3], extrinsic[:, 3], IMAGE_SIZE)
    timeline = CalibrationTimeline(IMAGE_SIZE)
    timeline.manual = camera
    cfg, rows, balls = load_config(), [], []
    for i, (x, y, near) in enumerate([(1, 3, None), (4, 9, None), (2, 11, None), (3, 6, "A1"), (5, 12, None)]):
        uv = camera.project(np.array([[x, y, 0.0]]))[0]
        size = 1.5 * camera.focal * BALL_DIAMETER_M / float(camera.R[2] @ [x, y, 0] + camera.t[2])
        attrs = json.dumps({"u": uv[0], "v": uv[1], "near": near})
        rows.append(dict(event_id=i, type="bounce", frame=10 * i, t=i / 6, player_id=None, conf=1.0, attrs=attrs))
        size = 4 * size if near else np.nan if i == 4 else size  # a box at a player says nothing; NaN is skipped
        balls.append(dict(frame=10 * i, t=i / 6, u=uv[0], v=uv[1], conf=0.9, source="det", size_px=size))
    events, ball = conform(pd.DataFrame(rows), "events"), pd.DataFrame(balls)
    middle, spread = box_scale(events, ball, timeline, cfg)
    assert np.isclose(middle, np.log(1.5)) and spread < 1e-6  # three clean floor contacts, all 1.5 x the ball
    assert box_scale(events.iloc[:2], ball, timeline, cfg) is None  # too few to calibrate


class Eye:
    """A mapper with a full camera's centre (behind the near baseline, above the court)."""

    center = np.array([3.0, -6.0, 4.0])


def test_a_ball_struck_behind_the_far_baseline_projects_beyond_it_and_is_his():
    cfg = load_config()
    far = np.array([4.5, 13.9])  # behind the far baseline
    assert struck_behind(Eye(), far, np.array([4.1, 16.7]), cfg)  # beyond him, inside the width margin: his ball
    assert not struck_behind(Eye(), far, np.array([11.0, 16.7]), cfg)  # beside the court: another court's ball
    assert not struck_behind(Eye(), np.array([4.5, 12.0]), np.array([4.1, 16.7]), cfg)  # he stands inside the court
    assert not struck_behind(Eye(), far, np.array([4.1, 12.0]), cfg)  # nearer the camera than his feet
    assert not struck_behind(object(), far, np.array([4.1, 16.7]), cfg)  # no full camera: cannot tell
