"""Contact candidates: the physically unambiguous types and the evidence for the rest (SPEC 5.6 v2.9).

Each 2-D candidate retains its image and calibration evidence. Floor turns away from the player become bounces;
reach and box size support paddle contacts. The remaining types record unchanged velocity, a foreign ball or
a held ball. Fitted contact depth is supporting evidence (QC F-v2-36).
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import chi2

from ..config import Config
from ..geometry import BALL_DIAMETER_M, COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M
from ..track.candidates import ground_covariances

EVENT_TYPES = {"paddle": "hit", "floor": "bounce"}


def number(value) -> float | None:
    return round(float(value), 4) if value is not None and np.isfinite(value) else None


def critical_value(cfg: Config) -> float:
    return float(np.sqrt(chi2.ppf(cfg.hits.min_contact_conf, 1)))


def flight_support(index: int, t: float, pixel: np.ndarray, neighbours: dict, cfg: Config, critical: float) -> list:
    """Fitted flights that pass through the contact pixel, best determined first; [] when they disagree."""
    support = []
    for arc in neighbours.get(index, []):
        if not arc.valid or arc.outside:
            continue

        def pixel_error(clock, fit=arc.fit):
            return float(np.linalg.norm(fit.camera.project(fit.at(np.array([clock]))[:, :3])[0] - pixel))

        bounds = (t - cfg.hits.separation_s, t + cfg.hits.separation_s)
        clock = minimize_scalar(pixel_error, bounds=bounds, method="bounded").x
        point, sigma = arc.fit.at(np.array([clock]))[0, :3], arc.fit.uncertainty(clock)
        image = cfg.ball.motion_noise_diag * np.hypot(*arc.fit.camera.image_size)
        if pixel_error(clock) <= image and sigma <= cfg.hits.max_player_dist_m:
            support.append((sigma, point, arc, clock))
    support.sort(key=lambda item: item[0])
    if any(np.linalg.norm(p - support[0][1]) > critical * (s + support[0][0]) for s, p, _, _ in support):
        return []  # Disagreeing flight depths cannot establish a contact's depth.
    return support


def size_point(mapper, pixel: np.ndarray, size_px: float, size_model) -> tuple[np.ndarray, float]:
    """Depth from the box size along the pixel's ray, with the box-size scatter measured on fitted flights."""
    if size_model is None or not np.isfinite(size_px) or size_px <= 0 or not hasattr(mapper, "ray"):
        return np.full(3, np.nan), np.inf
    origin, ray = mapper.ray(pixel[None])
    along = mapper.focal * size_model[0] / size_px / (ray[0] @ mapper.R[2])
    return origin + ray[0] * along, along * size_model[1] / size_model[0]


def box_at(ball: pd.DataFrame, t: float, cfg: Config) -> float:
    """Size of the observed ball box nearest in time to a contact (pixels), NaN when none is close."""
    nearby = ball[(ball.source == "det") & ball.t.between(t - cfg.ball.max_gap_s, t + cfg.ball.max_gap_s)]
    return float(nearby.size_px.iloc[np.argmin(abs(nearby.t.to_numpy() - t))]) if len(nearby) else np.nan


def body_axis(mapper, xy: np.ndarray, cfg: Config) -> tuple[np.ndarray, np.ndarray, float]:
    """Foot pixel, image direction of the body axis and pixels per metre at a player's depth (calibration only)."""
    height = cfg.players.cut_height_m[0]
    foot, head = mapper.project([[*xy, 0], [*xy, height]])
    return foot, (head - foot) / np.linalg.norm(head - foot), float(np.linalg.norm(head - foot) / height)


def box_ratio(mapper, point: np.ndarray, size: float) -> float:
    """Log of the box size over the size a ball has at a 3-D point (pinhole; boxes run large: blur, padding)."""
    depth = float(mapper.R[2] @ point + mapper.t[2])
    return float(np.log(size * depth / (mapper.focal * BALL_DIAMETER_M))) if size > 0 and depth > 0 else np.nan


def box_scale(contacts: pd.DataFrame, ball: pd.DataFrame, timeline, cfg: Config):
    """Per-clip box-size calibration from image measures only: median and scatter of the log box ratio at the floor
    contacts away from every player, whose depth is their ground point (no fitted depth involved)."""
    logs = []
    for row in contacts[contacts.type == "bounce"].itertuples():
        attrs = json.loads(row.attrs)
        mapper = timeline.at(int(row.frame))
        if attrs.get("near") is None and hasattr(mapper, "R"):
            ground = np.r_[mapper.image_to_ground([[attrs["u"], attrs["v"]]])[0], 0.0]
            logs.append(box_ratio(mapper, ground, box_at(ball, row.t, cfg)))
    logs = np.asarray([v for v in logs if np.isfinite(v)])
    if len(logs) < 3:
        return None
    middle = float(np.median(logs))
    return middle, max(float(1.4826 * np.median(np.abs(logs - middle))), np.finfo(float).eps)


def place(mapper, xy: np.ndarray, pixel: np.ndarray, size: float, scale, critical: float, cfg: Config) -> list:
    """One image point is two places: on the floor under it, or at a player's depth (within his reach). Returns
    [the box size allows the floor, it allows the player]; a far player's return and a bounce both turn upward."""
    ground = np.r_[mapper.image_to_ground([pixel])[0], 0.0]
    origin, ray = mapper.ray(pixel[None])
    at_body = origin + ray[0] * ((np.r_[xy, 0.0] - origin) @ mapper.R[2]) / (ray[0] @ mapper.R[2])
    reach = cfg.hits.max_player_dist_m / float(mapper.R[2] @ at_body + mapper.t[2])  # relative depth spread
    if not size > 0:
        return [True, True]
    spread = np.hypot(scale[1], 1 / size)  # a box edge is known to about a pixel (the unit of the measurement)
    on_floor, at_him = box_ratio(mapper, ground, size) - scale[0], box_ratio(mapper, at_body, size) - scale[0]
    if not abs(on_floor - at_him) > critical * np.hypot(spread, reach):
        return [True, True]  # the two places are too close in depth for the box size to tell them apart
    return [bool(abs(on_floor) <= critical * spread), bool(abs(at_him) <= critical * np.hypot(spread, reach))]


ARMS = ((7, 9), (8, 10))  # COCO-17 (elbow, wrist): left, right


def wrist(kp: dict, key: tuple, arm: tuple[int, int], cfg: Config):
    """(wrist pixel, elbow->wrist vector) of one arm at (frame, player), or None if either joint is unsure."""
    points = kp.get(key)
    if points is None or not np.all(points[list(arm), 2] >= cfg.pose.kp_conf):
        return None
    forearm = points[arm[1], :2] - points[arm[0], :2]
    return (points[arm[1], :2], forearm) if np.linalg.norm(forearm) > 0 else None


def pose_evidence(kp: dict, frame: int, people, pixel: np.ndarray, fps: float, cfg: Config) -> dict:
    """The ball against the players' wrists (SPEC 5.6 v2.10), in forearm lengths, for the nearest wrist: its distance,
    the offset beyond it along the forearm (a paddle face sits 0.25-0.5 m beyond it, a ball in the hand at it), its
    speed over +-1/30 s (per second) and its player, the one whose wrist explains the contact."""
    best, step = None, max(1, round(fps / 30))
    for pid in [] if people is None else people.player_id:
        for arm in ARMS:
            here = wrist(kp, (frame, pid), arm, cfg)
            if here is None:
                continue
            (point, forearm), length = here, float(np.linalg.norm(here[1]))
            fl = np.linalg.norm(pixel - point) / length
            if best is None or fl < best[0]:
                beyond = float((pixel - point) @ forearm) / length**2
                ends = [wrist(kp, (frame + d, pid), arm, cfg) for d in (-step, step)]
                speed = np.linalg.norm(ends[1][0] - ends[0][0]) / length * fps / (2 * step) if all(ends) else None
                best = (fl, pid, beyond, speed)
    if best is None:
        return dict(pose_player=None)
    fl, pid, beyond, speed = best
    return dict(
        pose_player=pid, pose_wrist_fl=number(fl), pose_beyond_fl=number(beyond), pose_wrist_speed=number(speed)
    )


def body(mapper, xy: np.ndarray, pixel: np.ndarray, attrs: dict, cfg: Config) -> dict:
    """The ball against the player's body axis, in metres at his depth (image measures, no airborne projection)."""
    foot, axis, scale = body_axis(mapper, xy, cfg)
    along = float((pixel - foot) @ axis)
    v_in, v_out = (np.asarray(attrs.get(k, [np.nan] * 2), float) for k in ("v_in", "v_out"))
    return dict(
        height_m=number(along / scale),
        reach_m=number(np.sqrt(max(0.0, float(np.sum((pixel - foot) ** 2)) - along**2)) / scale),
        speed_in_mps=number(np.linalg.norm(v_in) / scale),
        speed_out_mps=number(np.linalg.norm(v_out) / scale),
        scale=float(scale),
    )


def struck_behind(mapper, feet: np.ndarray, ground: np.ndarray, cfg: Config) -> bool:
    """A player behind his own baseline and a 2-D ground point beyond the court, farther from the camera than his feet
    and inside the court's width: the projection of an airborne ball at his paddle, a ball he strikes behind the line
    (a far serve hit toward the camera turns vertically in the image, like a bounce). Needs a full camera."""
    if not hasattr(mapper, "center") or not np.isfinite(ground[:2]).all():
        return False
    behind = feet[1] < 0 or feet[1] > COURT_LENGTH_M
    wide = cfg.players.row_margin_m[0]
    eye = np.asarray(mapper.center, float)[:2]
    farther = np.linalg.norm(ground[:2] - eye) > np.linalg.norm(feet - eye)
    return bool(behind and farther and -wide <= ground[0] <= COURT_WIDTH_M + wide)


def assess(row, attrs: dict, support: list, ball: pd.DataFrame, people, mapper, cfg: Config, ctx: dict):
    """Type one candidate from its 2-D break and its depth; returns kind, player, point, conf and evidence."""
    critical, inside_court, credible = ctx["critical"], ctx["inside_court"], ctx["credible"]
    pixel = np.array([attrs["u"], attrs["v"]])
    sigma, point, best, clock = support[0] if support else (np.inf, np.full(3, np.nan), None, row.t)
    observed = ball[(ball.source == "det") & ball.t.between(row.t - cfg.hits.link_gap_s, row.t + cfg.hits.link_gap_s)]
    size = box_at(ball, row.t, cfg)
    by_size, size_sigma = size_point(mapper, pixel, size, ctx["size_model"])
    z_sigma = best.fit.uncertainty(clock, axis=2) if best else np.inf
    # The fitted contact depth is evidence only: on D-PUB it is 2-6 m off at sigma 0.05-0.5 m (QC F-v2-36), so it
    # never vetoes or retypes a candidate; the 2-D type stands.
    on_ground = bool(point[2] + critical * z_sigma < cfg.hits.contact_height_m[0])
    kind, pid = ("paddle", row.player_id) if row.type == "hit" else ("floor", None)
    known = people is not None and not people.empty
    ground = np.r_[mapper.image_to_ground([pixel])[0], 0.0]
    sized = None  # a 2-D break in a player's reach: the box size decides floor vs player only when it excludes one
    who = attrs.get("near") if kind == "floor" else pid
    if known and who in set(people.player_id) and ctx.get("box_scale") and hasattr(mapper, "ray"):
        xy = people.loc[people.player_id == who, ["x", "y"]].to_numpy(float)[0]
        foot, axis, scale = body_axis(mapper, xy, cfg)
        sized = place(mapper, xy, pixel, size, ctx["box_scale"], critical, cfg)
        # Lifted only: the reverse (a 2-D hit the size puts on the floor) turned real hits into floor on D-PUB.
        if kind == "floor" and sized == [False, True] and (pixel - foot) @ axis / scale >= cfg.hits.contact_height_m[0]:
            kind, pid = "paddle", who
        # Off this court behind a player behind his baseline: the ball he strikes there, not a foreign ball (M5 a1).
        off = not inside_court(ground, cfg, critical * sigma if best else 0)
        if kind == "floor" and off and struck_behind(mapper, xy, ground, cfg):
            kind, pid = "paddle", who
    evidence = dict(
        fit_z_m=number(point[2]) if best else None,
        fit_z_sigma_m=number(z_sigma) if best else None,
        fit_sigma_m=number(sigma) if best else None,
        fit_residual_px=number(np.median(best.fit.residual_px)) if best else None,
        on_ground=on_ground if best else None,
        flights_outside=bool(not support and credible and all(arc.outside for arc in credible)),
        size_depth_inside=bool(inside_court(by_size, cfg, size_sigma)) if np.isfinite(by_size).all() else None,
        size_depth_sigma_m=number(size_sigma),
        ground_inside=bool(inside_court(ground, cfg, critical * sigma if best else 0)),
        dv_px_s=number(np.linalg.norm(np.subtract(attrs.get("v_out", np.nan), attrs.get("v_in", np.nan)))),
        paddle_m=attrs.get("paddle_m"),
        smooth=bool(attrs.get("smooth")),
        one_sided=not ((observed.t < row.t).any() and (observed.t > row.t).any()),
    )
    if kind == "paddle" and known and pid in set(people.player_id):
        actor = int(np.flatnonzero(people.player_id.to_numpy() == pid)[0])
        positions = people[["x", "y"]].to_numpy(float)
        height = np.clip(point[2], *cfg.hits.contact_height_m)
        distances = np.sqrt(np.sum((positions - point[:2]) ** 2, axis=1) + (point[2] - height) ** 2)
        covariance = ground_covariances(
            mapper, people[["u", "v"]].to_numpy(), cfg.players.meas_sigma_px, cfg.players.meas_sigma_min_m
        )
        # Only a fitted flight measures depth well enough to name a player; box size cannot (far hits).
        uncertainty = critical * np.sqrt(sigma**2 + np.trace(covariance, axis1=1, axis2=2))
        contradicted = np.nan_to_num(distances - uncertainty, nan=-np.inf) > cfg.hits.max_player_dist_m
        nearest = int(np.nanargmin(distances)) if np.isfinite(distances).any() else actor
        if contradicted[actor] and not contradicted[nearest]:
            evidence["reassigned_from"] = pid
            actor, pid = nearest, people.player_id.iloc[nearest]  # the depth names another player
        evidence.update(
            depth_error_m=number(distances[actor]) if best else None,
            depth_uncertainty_m=number(uncertainty[actor]) if best else None,
            depth_contradicted=bool(contradicted[actor]) if best else None,
        )
        evidence.update(body(mapper, positions[actor], pixel, attrs, cfg))
        evidence["size_ratio"] = number(size / evidence.pop("scale") / BALL_DIAMETER_M)
    evidence["size_floor_player"] = sized
    # The 2-D ground point of every candidate: a floor contact's side and in/out for the decoder, and where a
    # paddle-typed one bounced if the decoder retypes it (SPEC 5.6 v2.11); its uncertainty: 2-D noise through the ground.
    evidence["ground_m"] = [number(ground[0]), number(ground[1])]
    noise = cfg.hits.noise_diag * np.hypot(*ctx["image_size"])
    cov = ground_covariances(mapper, pixel[None], noise, cfg.players.meas_sigma_min_m)[0]
    evidence["ground_sigma_m"] = number(np.sqrt(np.linalg.eigvalsh(cov).max()))
    if ctx.get("pose"):
        evidence.update(pose_evidence(ctx["pose"], int(row.frame), people, pixel, ctx["fps"], cfg))
    foreign = kind == "floor" and not evidence["ground_inside"]  # a floor contact off this court (2-D ground point)
    # Without a flight, the box size: its depth outside the court volume, or a box less than half the ball's size
    # at the hitter's depth (the ball of a court behind him; QC round-3 audit E37, E38, E49).
    behind = (evidence.get("size_ratio") or np.inf) * BALL_DIAMETER_M < cfg.hits.min_ball_diameter_m
    foreign |= kind == "paddle" and not best and (evidence["size_depth_inside"] is False or behind)
    # No observed velocity change: smooth through the pixel, or one side unobserved and no flight through it.
    unseen = (evidence["smooth"] and kind == "paddle") or (evidence["one_sided"] and not best)
    kind = "foreign" if foreign else "none" if unseen else kind
    if kind != "paddle":
        pid = attrs.get("near")
    if kind == "floor":
        point = ground
    conf = 1 - cfg.hits.min_contact_conf
    if best:
        noise = cfg.hits.noise_diag * np.hypot(*ctx["image_size"])
        error = (evidence.get("depth_error_m") or 0.0) / cfg.hits.max_player_dist_m
        conf = float(np.exp(-0.5 * ((evidence["fit_residual_px"] / noise) ** 2 + error**2)))
        conf /= 1 + (sigma / cfg.hits.max_player_dist_m) ** 2
    return kind, pid, point, conf, evidence


def next_bounces(table: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    """Evidence: the side of the next floor contact, the time to it, and the candidate player's side."""
    floor = table[table.kind == "floor"].sort_values("t")
    places = players.set_index(["frame", "player_id"]).y
    for index, row in table.iterrows():
        after = floor[floor.t > row.t]
        evidence = json.loads(row.evidence)
        evidence.update(next_bounce_s=None, next_bounce_side=None, player_side=None)
        if len(after):
            evidence["next_bounce_s"] = number(after.t.iloc[0] - row.t)
            evidence["next_bounce_side"] = int(np.sign(after.y.iloc[0] - NET_Y_M))
        if row.player_id is not None and (row.frame, row.player_id) in places.index:
            evidence["player_side"] = int(np.sign(places.loc[(row.frame, row.player_id)] - NET_Y_M))
        table.at[index, "evidence"] = json.dumps(evidence)
    return table
