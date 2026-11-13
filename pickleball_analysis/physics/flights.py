"""Reconstruct contact-separated flights and test contacts in metric depth."""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import chi2

from ..config import Config
from ..geometry import BALL_DIAMETER_M, COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M, net_height_at
from ..io.tables import conform
from .ball3d import Flight, fit_flight


@dataclass
class Arc:
    left: int | None
    right: int | None
    start: float
    end: float
    fit: Flight | None
    valid: bool = False
    outside: bool = False


def selected_sizes(ball: pd.DataFrame, stream) -> np.ndarray:
    by_frame = {fd.frame: fd for fd in stream}
    sizes = np.full(len(ball), np.nan)
    for i, row in enumerate(ball.itertuples()):
        boxes = by_frame[row.frame].balls
        if row.source == "det" and boxes:
            box = min(
                boxes,
                key=lambda b: (np.linalg.norm(np.asarray(b.center) - [row.u, row.v]), -b.conf, b.x1, b.y1, b.x2, b.y2),
            )
            sizes[i] = ((box.x2 - box.x1) + (box.y2 - box.y1)) / 2
    return sizes


def foreign_depth(fit: Flight | None, part: pd.DataFrame, cfg: Config) -> bool:
    """A well-observed free fit cannot be pulled onto our court by a proposed ground contact."""
    if fit is None:
        return False
    sigma = fit.uncertainty((fit.t0 + fit.t1) / 2)
    states = fit.at(part.t.to_numpy())
    depth = (states[:, :3] @ fit.camera.R.T + fit.camera.t)[:, 2]
    diameter = part.size_px.to_numpy() * depth / fit.camera.focal
    if (
        sigma > cfg.hits.max_player_dist_m
        or np.percentile(fit.residual_px, 95) > cfg.ball.fit_max_residual_diag * np.hypot(*fit.camera.image_size)
        or states[:, 2].min() < -cfg.hits.contact_height_m[0]
        or np.linalg.norm(states[:, 3:], axis=1).max() > cfg.ball.max_fit_speed_mps
        or np.nanmedian(diameter) < cfg.hits.min_ball_diameter_m
    ):
        return False
    side, back = cfg.players.row_margin_m
    inside = (states[:, 0] >= -side - sigma) & (states[:, 0] <= COURT_WIDTH_M + side + sigma)
    inside &= (states[:, 1] >= -back - sigma) & (states[:, 1] <= COURT_LENGTH_M + back + sigma)
    return not bool(inside.any())


def fit_arc(part, a, b, bounds, events, timeline, cfg, critical, size_model):
    camera = timeline.at(int(part.frame.iloc[len(part) // 2]))
    if not hasattr(camera, "ray"):
        return Arc(bounds[a], bounds[b], a, b, None)
    sizes = part.size_px.to_numpy()
    fit = fit_flight(part.t.to_numpy(), part[["u", "v"]].to_numpy(), camera, cfg, sizes=sizes, size_model=size_model)
    anchors = []
    for t in (a, b):
        index = bounds[t]
        if index is not None and events.at[index, "type"] == "bounce":
            if fit is None or abs(fit.at(np.array([t]))[0, 2]) <= max(BALL_DIAMETER_M, critical * fit.uncertainty(t)):
                anchors.append((t, events.loc[index, ["x", "y", "z"]].to_numpy(float)))
    if anchors and not foreign_depth(fit, part, cfg):
        grounded = fit_flight(part.t.to_numpy(), part[["u", "v"]].to_numpy(), camera, cfg, anchors, sizes, size_model)
        if grounded is not None:
            fit = grounded
    arc = Arc(bounds[a], bounds[b], a, b, fit)
    if fit is not None:
        states = fit.at(part.t.to_numpy())
        mid = (a + b) / 2
        tolerance = cfg.ball.fit_max_residual_diag * np.hypot(*camera.image_size)
        depth = (states[:, :3] @ camera.R.T + camera.t)[:, 2]
        diameter = part["size_px"].to_numpy() * depth / camera.focal
        arc.valid = bool(
            np.percentile(fit.residual_px, 95) <= tolerance
            and np.linalg.norm(states[:, 3:], axis=1).max() <= cfg.ball.max_fit_speed_mps
            and np.linalg.norm(fit.at(np.array([a, b]))[:, 3:], axis=1).max() <= cfg.ball.max_fit_speed_mps
            and states[:, 2].min() >= -cfg.hits.contact_height_m[0]
            and np.nanmedian(diameter) >= cfg.hits.min_ball_diameter_m
        )
        side, back = cfg.players.row_margin_m
        inside = (states[:, 0] >= -side) & (states[:, 0] <= COURT_WIDTH_M + side)
        inside &= (states[:, 1] >= -back) & (states[:, 1] <= COURT_LENGTH_M + back)
        arc.outside = bool(arc.valid and fit.uncertainty(mid) <= cfg.hits.max_player_dist_m and not inside.any())
    return arc


def physical_arcs(ball: pd.DataFrame, events: pd.DataFrame, timeline, cfg: Config, size_model=None) -> list[Arc]:
    observations = ball[ball.source == "det"]
    arcs = []
    critical = np.sqrt(chi2.ppf(cfg.hits.min_contact_conf, 1))
    for indices in np.split(
        np.arange(len(observations)), np.flatnonzero(np.diff(observations.t) > cfg.hits.link_gap_s) + 1
    ):
        if len(indices) < 4:
            continue
        group = observations.iloc[indices]
        start, end = float(group.t.iloc[0]), float(group.t.iloc[-1])
        nearby = events[events.t.between(start - cfg.ball.max_gap_s, end + cfg.ball.max_gap_s)]
        bounds = {float(row.t): int(i) for i, row in nearby.iterrows()}
        bounds.setdefault(min(start, nearby.t.min()) if len(nearby) else start, None)
        bounds.setdefault(max(end, nearby.t.max()) if len(nearby) else end, None)
        for a, b in zip(group.t.to_numpy(), group.t.to_numpy()[1:], strict=False):
            if b - a > cfg.ball.max_gap_s and not any(a <= t <= b for t in bounds):
                bounds[(a + b) / 2] = None
        cuts = sorted(bounds)
        for a, b in zip(cuts, cuts[1:], strict=False):
            part = group[group.t.between(a, b)]
            if len(part) < 2:
                continue
            inner = part[part.t.between(a + cfg.hits.separation_s, b - cfg.hits.separation_s)]
            if len(inner) >= 4:
                part = inner
            arcs.append(fit_arc(part, a, b, bounds, events, timeline, cfg, critical, size_model))
    # A missed contact inside a long interval invalidates that interval, not its two local flights.
    for arc in list(arcs):
        if arc.valid:
            continue
        for left in (True, False):
            index = arc.left if left else arc.right
            if index is None:
                continue
            a, b = (
                (arc.start, min(arc.end, arc.start + cfg.hits.link_gap_s))
                if left
                else (max(arc.start, arc.end - cfg.hits.link_gap_s), arc.end)
            )
            if a == arc.start and b == arc.end:
                continue
            part = observations[observations.t.between(a + cfg.hits.separation_s, b - cfg.hits.separation_s)]
            if len(part) < 4:
                continue
            bounds = {a: index if left else None, b: None if left else index}
            local = fit_arc(part, a, b, bounds, events, timeline, cfg, critical, size_model)
            if local.valid:
                arcs.append(local)
    return arcs


def shot_values(arc: Arc, t: float) -> dict:
    fit = arc.fit
    times = np.linspace(t, arc.end, 101)
    states = fit.at(times)
    xyz, velocity = states[:, :3], states[:, 3:]
    result = {"speed_out": float(np.linalg.norm(velocity[0]))}
    if arc.right is not None or velocity[-1, 2] <= 0:
        result["apex_z"] = float(xyz[:, 2].max())
    crossings = np.flatnonzero((xyz[:-1, 1] - NET_Y_M) * (xyz[1:, 1] - NET_Y_M) <= 0)
    if len(crossings):
        i = crossings[0]
        fraction = (NET_Y_M - xyz[i, 1]) / (xyz[i + 1, 1] - xyz[i, 1])
        point = xyz[i] + fraction * (xyz[i + 1] - xyz[i])
        result["net_clearance"] = float(point[2] - net_height_at(point[0]))
    return result


def reconstruct(ball: pd.DataFrame, contacts: pd.DataFrame, players: pd.DataFrame, stream, timeline, cfg: Config):
    """Fit observed flights; keep unobservable 2-D rows, reject demonstrated foreign depth."""
    ball = ball.copy()
    contacts = contacts.reset_index(drop=True).copy()
    if ball.empty:
        return ball, contacts, conform(pd.DataFrame(), "shots"), {}
    ball["size_px"] = selected_sizes(ball, stream)
    arcs = physical_arcs(ball, contacts, timeline, cfg)
    diameters = []
    for arc in arcs:
        if not arc.valid:
            continue
        sample = ball[(ball.source == "det") & ball.t.between(arc.fit.t0, arc.fit.t1)]
        states = arc.fit.at(sample.t.to_numpy())
        depth = (states[:, :3] @ arc.fit.camera.R.T + arc.fit.camera.t)[:, 2]
        observed = np.array([arc.fit.uncertainty(t) <= cfg.hits.max_player_dist_m for t in sample.t])
        diameters.extend((sample.size_px.to_numpy() * depth / arc.fit.camera.focal)[observed])
    size_model = None
    if diameters:
        diameter = float(np.median(diameters))
        scatter = float(np.median(np.abs(np.asarray(diameters) - diameter)) * 1.4826)
        size_model = (diameter, scatter)
        arcs = physical_arcs(ball, contacts, timeline, cfg, size_model)
    neighbours: dict[int, list[Arc]] = {}
    removed = np.zeros(len(ball), dtype=bool)
    residuals = []
    for arc in arcs:
        for index in (arc.left, arc.right):
            if index is not None:
                neighbours.setdefault(index, []).append(arc)
        if not arc.valid:
            continue
        mask = ball.t.between(arc.start, arc.end).to_numpy()
        if arc.outside:
            removed |= mask
            continue
        clocks = ball.t.to_numpy()
        observed = np.array([arc.fit.uncertainty(t) <= cfg.hits.max_player_dist_m for t in clocks[mask]])
        mask[np.flatnonzero(mask)[~observed]] = False
        points = arc.fit.at(ball.loc[mask, "t"].to_numpy())[:, :3]
        ball.loc[mask, ["x", "y", "z"]] = points
        interp = ball.loc[mask, "source"].to_numpy() == "interp"
        rows = ball.index[mask][interp]
        ball.loc[rows, ["u", "v"]] = arc.fit.camera.project(points[interp])
        residuals.extend(arc.fit.residual_px.tolist())
    by_frame = {f: g for f, g in players.groupby("frame")}
    events, shots, decisions = [], [], []
    critical = np.sqrt(chi2.ppf(cfg.hits.min_contact_conf, 1))
    for index, row in contacts.iterrows():
        support = []
        attrs = json.loads(row["attrs"])
        pixel = np.array([attrs["u"], attrs["v"]])
        for arc in neighbours.get(index, []):
            if not arc.valid or arc.outside:
                continue

            def pixel_error(t, fit=arc.fit, pixel=pixel):
                point = fit.at(np.array([t]))[0, :3]
                return float(np.linalg.norm(fit.camera.project(point[None])[0] - pixel))

            clock = minimize_scalar(
                pixel_error, bounds=(row.t - cfg.hits.separation_s, row.t + cfg.hits.separation_s), method="bounded"
            ).x
            point = arc.fit.at(np.array([clock]))[0, :3]
            error = np.linalg.norm(arc.fit.camera.project(point[None])[0] - pixel)
            if (
                error <= cfg.ball.motion_noise_diag * np.hypot(*arc.fit.camera.image_size)
                and arc.fit.uncertainty(clock) <= cfg.hits.max_player_dist_m
            ):
                support.append((arc.fit.uncertainty(clock), point, arc, clock))
        if not support:
            decisions.append({"frame": int(row.frame), "before": row.type, "reason": "no supported metric flight"})
            continue
        support.sort(key=lambda item: item[0])
        sigma, point, best, clock = support[0]
        height_sigma = best.fit.uncertainty(clock, axis=2)
        people = by_frame.get(row.frame)
        kind, pid = row.type, row.player_id
        if point[2] + critical * height_sigma < cfg.hits.contact_height_m[0]:
            kind, pid = "bounce", None
            point = np.r_[best.fit.camera.image_to_ground([pixel])[0], 0.0]
        elif kind == "hit" and point[2] < cfg.hits.contact_height_m[0]:
            decisions.append({"frame": int(row.frame), "before": row.type, "reason": "ambiguous ground contact height"})
            continue
        elif kind == "bounce" and point[2] - critical * height_sigma > cfg.hits.contact_height_m[0]:
            if people is None or people.empty:
                continue
            distance = np.linalg.norm(people[["x", "y"]].to_numpy() - point[:2], axis=1)
            nearest = int(np.argmin(distance))
            if distance[nearest] > cfg.hits.max_player_dist_m:
                continue
            kind, pid = "hit", people.player_id.iloc[nearest]
        if kind == "bounce":
            point = np.r_[best.fit.camera.image_to_ground([pixel])[0], 0.0]
        side, back = cfg.players.row_margin_m
        if not (-side <= point[0] <= COURT_WIDTH_M + side and -back <= point[1] <= COURT_LENGTH_M + back):
            decisions.append({"frame": int(row.frame), "before": row.type, "reason": "contact outside court volume"})
            continue
        depth_error = 0.0
        if kind == "hit":
            actor = people[people.player_id == pid] if people is not None else pd.DataFrame()
            if actor.empty:
                decisions.append({"frame": int(row.frame), "before": row.type, "reason": "no tracked hitter"})
                continue
            xy = actor[["x", "y"]].iloc[0].to_numpy(float)
            height = np.clip(point[2], *cfg.hits.contact_height_m)
            depth_error = float(np.linalg.norm(point - np.r_[xy, height]))
            if depth_error > cfg.hits.max_player_dist_m:
                decisions.append({"frame": int(row.frame), "before": row.type, "reason": "flight outside hitter reach"})
                continue
            nearby = ball[ball.t.between(row.t - cfg.hits.separation_s, row.t + cfg.hits.separation_s)]
            if len(nearby):
                foot, head = best.fit.camera.project([[*xy, 0], [*xy, cfg.players.cut_height_m[0]]])
                scale = np.linalg.norm(head - foot) / cfg.players.cut_height_m[0]
                if nearby.size_px.notna().any() and np.nanmedian(nearby.size_px) / scale < cfg.hits.min_ball_diameter_m:
                    decisions.append(
                        {"frame": int(row.frame), "before": row.type, "reason": "box inconsistent with hitter depth"}
                    )
                    continue
        residual = float(np.median(best.fit.residual_px))
        noise = cfg.hits.noise_diag * np.hypot(*best.fit.camera.image_size)
        confidence = float(
            np.exp(-0.5 * (residual / noise) ** 2)
            / (1 + (sigma / cfg.hits.max_player_dist_m) ** 2)
            * np.exp(-0.5 * (depth_error / cfg.hits.max_player_dist_m) ** 2)
        )
        attrs.update(fit_residual_px=residual, position_sigma_m=sigma, depth_error_m=depth_error)
        event = row.to_dict()
        event.update(
            type=kind, player_id=pid, x=point[0], y=point[1], z=point[2], conf=confidence, attrs=json.dumps(attrs)
        )
        events.append(event)
        decisions.append(
            {"frame": int(row.frame), "before": row.type, "after": kind, "reason": "supported metric contact"}
        )
        if kind != "hit":
            continue
        shot = dict(
            shot_id=len(shots) + 1,
            rally_id=0,
            idx=0,
            frame=row.frame,
            t=row.t,
            player_id=pid,
            team=people.loc[people.player_id == pid, "team"].iloc[0],
            contact_x=point[0],
            contact_y=point[1],
            contact_z=point[2],
            outcome="unknown",
            confidence=confidence,
        )
        outgoing = [arc for _, _, arc, _ in support if arc.left == index]
        if outgoing:
            shot.update(shot_values(outgoing[0], row.t))
            if outgoing[0].right is not None:
                landing = outgoing[0].fit.at(np.array([outgoing[0].end]))[0, :3]
                height_error = critical * outgoing[0].fit.uncertainty(outgoing[0].end, axis=2)
                ground = contacts.at[outgoing[0].right, "type"] == "bounce"
                ground |= landing[2] + height_error < cfg.hits.contact_height_m[0]
                if ground and abs(landing[2]) <= cfg.hits.contact_height_m[0]:
                    shot.update(landing_x=landing[0], landing_y=landing[1])
        shots.append(shot)
    info = dict(
        effective_box_diameter_m=size_model,
        flights=len(arcs),
        fitted_flights=sum(a.valid and not a.outside for a in arcs),
        rows_removed_outside=int(removed.sum()),
        residual_median_px=float(np.median(residuals)) if residuals else None,
        residual_p95_px=float(np.percentile(residuals, 95)) if residuals else None,
        contact_decisions=decisions,
    )
    return (
        conform(ball.loc[~removed], "ball"),
        conform(pd.DataFrame(events), "events"),
        conform(pd.DataFrame(shots), "shots"),
        info,
    )
