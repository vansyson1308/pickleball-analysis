"""Reconstruct contact-separated flights and test contacts in metric depth."""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import chi2

from ..config import Config
from ..events.contacts import EVENT_TYPES, assess, box_scale, critical_value, flight_support, next_bounces
from ..events.hits_cleanup import prune_handling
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


def measured_states(fit: Flight, part: pd.DataFrame, cfg: Config) -> tuple[np.ndarray, bool]:
    """Shared quality checks for free and ground-constrained fits."""
    states = fit.at(part.t.to_numpy())
    depth = (states[:, :3] @ fit.camera.R.T + fit.camera.t)[:, 2]
    diameter = part.size_px.to_numpy() * depth / fit.camera.focal
    valid = (
        np.percentile(fit.residual_px, 95) <= cfg.ball.fit_max_residual_diag * np.hypot(*fit.camera.image_size)
        and states[:, 2].min() >= -cfg.hits.contact_height_m[0]
        and np.linalg.norm(states[:, 3:], axis=1).max() <= cfg.ball.max_fit_speed_mps
        and np.nanmedian(diameter) >= cfg.hits.min_ball_diameter_m
    )
    return states, bool(valid)


def inside_court(points: np.ndarray, cfg: Config, margin: float = 0) -> np.ndarray:
    side, back = np.asarray(cfg.players.row_margin_m) + margin
    lower, upper = [-side, -back], [COURT_WIDTH_M + side, COURT_LENGTH_M + back]
    return np.all((points[..., :2] >= lower) & (points[..., :2] <= upper), axis=-1)


def foreign_depth(fit: Flight | None, part: pd.DataFrame, cfg: Config) -> bool:
    """A well-observed free fit cannot be pulled onto our court by a proposed ground contact."""
    if fit is None:
        return False
    sigma = fit.uncertainty((fit.t0 + fit.t1) / 2)
    states, valid = measured_states(fit, part, cfg)
    return bool(valid and sigma <= cfg.hits.max_player_dist_m and not inside_court(states, cfg, sigma).any())


def fit_arc(part, a, b, bounds, events, timeline, cfg, critical, size_model):
    camera = timeline.at(int(part.frame.iloc[len(part) // 2]))
    if not hasattr(camera, "ray"):
        return Arc(bounds[a], bounds[b], a, b, None)
    sizes = part.size_px.to_numpy()
    fit = fit_flight(part.t.to_numpy(), part[["u", "v"]].to_numpy(), camera, cfg, sizes=sizes, size_model=size_model)
    anchors = []
    for t in (a, b):
        index = bounds[t]
        if (
            index is not None
            and events.at[index, "type"] == "bounce"
            and json.loads(events.at[index, "attrs"]).get("ground_anchor", True)
        ):
            if fit is None or abs(fit.at(np.array([t]))[0, 2]) <= max(BALL_DIAMETER_M, critical * fit.uncertainty(t)):
                anchors.append((t, events.loc[index, ["x", "y", "z"]].to_numpy(float)))
    if anchors and not foreign_depth(fit, part, cfg):
        grounded = fit_flight(part.t.to_numpy(), part[["u", "v"]].to_numpy(), camera, cfg, anchors, sizes, size_model)
        if grounded is not None:
            fit = grounded
    arc = Arc(bounds[a], bounds[b], a, b, fit)
    if fit is not None:
        states, valid = measured_states(fit, part, cfg)
        mid = (a + b) / 2
        arc.valid = bool(valid and np.linalg.norm(fit.at([a, b])[:, 3:], axis=1).max() <= cfg.ball.max_fit_speed_mps)
        arc.outside = bool(
            arc.valid and fit.uncertainty(mid) <= cfg.hits.max_player_dist_m and not inside_court(states, cfg).any()
        )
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


def reconstruct(
    ball: pd.DataFrame,
    contacts: pd.DataFrame,
    players: pd.DataFrame,
    stream,
    timeline,
    cfg: Config,
    pose=None,
    keep_arcs: bool = False,
):
    """Fit observed flights, then type every contact candidate from its depth (events.contacts). With `keep_arcs` the
    info also carries the fitted arcs themselves (`arcs`, between the candidate rows), for the shot types to reuse."""
    ball = ball.copy()
    contacts = contacts.reset_index(drop=True).copy()
    if ball.empty:
        info = {"arcs": []} if keep_arcs else {}
        return ball, conform(None, "contacts"), conform(None, "events"), conform(None, "shots"), info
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
        mask = ball.t.between(arc.start, arc.end).to_numpy(copy=True)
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
    critical = critical_value(cfg)
    rows, shots = [], []
    scale = box_scale(contacts, ball, timeline, cfg)
    keypoints = (
        {}
        if pose is None
        else {(f, p): np.reshape(k, (-1, 3)) for f, p, k in zip(pose.frame, pose.player_id, pose.kp, strict=True)}
    )
    # source frames per second (pose rows are keyed by source frame, whatever video.frame_stride)
    fps = (
        float(np.median(np.diff([fd.frame for fd in stream]) / np.diff([fd.t for fd in stream])))
        if len(stream) > 1
        else 0.0
    )
    for index, row in contacts.iterrows():
        attrs = json.loads(row["attrs"])
        support = flight_support(index, row.t, np.array([attrs["u"], attrs["v"]]), neighbours, cfg, critical)
        credible = [arc for arc in neighbours.get(index, []) if arc.valid]
        ctx = dict(critical=critical, inside_court=inside_court, size_model=size_model, credible=credible)
        ctx |= dict(box_scale=scale, pose=keypoints, fps=fps)
        people = by_frame.get(row.frame)
        kind, pid, point, conf, evidence = assess(
            row,
            attrs,
            support,
            ball,
            people,
            timeline.at(int(row.frame)),
            cfg,
            ctx | {"image_size": timeline.image_size},
        )
        rows.append(
            dict(frame=row.frame, t=row.t, kind=kind, player_id=pid, u=attrs["u"], v=attrs["v"], conf=conf)
            | dict(zip(("x", "y", "z"), point, strict=True), evidence=json.dumps(evidence), source=index)
        )
        if kind != "paddle":
            continue
        team = people.loc[people.player_id == pid, "team"] if people is not None else []
        shot = dict(
            shot_id=len(shots) + 1,
            rally_id=0,
            idx=0,
            frame=row.frame,
            t=row.t,
            player_id=pid,
            team=team.iloc[0] if len(team) else None,
            **dict(zip(("contact_x", "contact_y", "contact_z"), point, strict=True)),
            outcome="unknown",
            confidence=conf,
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
    )
    if keep_arcs:
        info["arcs"] = arcs
    columns = ["frame", "t", "kind", "player_id", "u", "v", "conf", "x", "y", "z", "evidence", "source"]
    table = pd.DataFrame(rows, columns=columns)
    held, duplicates = prune_handling(ball, table, players, timeline, cfg)
    table.loc[held, "kind"] = "hand"  # the ball stays attached to the player: the held-ball rule
    # A second estimate of one impulse stays a candidate row: no velocity change of its own (`none`), marked.
    table.loc[duplicates, "kind"] = "none"
    table.loc[duplicates, "evidence"] = [
        json.dumps(json.loads(e) | {"duplicate": True}) for e in table.evidence[duplicates]
    ]
    table = next_bounces(table.reset_index(drop=True), players)
    table["contact_id"] = np.arange(1, len(table) + 1)
    events = table[table.kind.isin(list(EVENT_TYPES))].copy()
    events["type"], events["event_id"] = events.kind.map(EVENT_TYPES), np.arange(1, len(events) + 1)
    events.loc[events.type != "hit", "player_id"] = None
    events["attrs"] = [
        json.dumps(dict(u=r.u, v=r.v, contact_id=int(r.contact_id), evidence=json.loads(r.evidence)))
        for r in events.itertuples()
    ]
    shots = conform(pd.DataFrame(shots), "shots")
    shots = shots[shots.frame.isin(events.loc[events.type == "hit", "frame"])].copy()
    shots["shot_id"] = np.arange(1, len(shots) + 1)
    return conform(ball.loc[~removed], "ball"), conform(table, "contacts"), conform(events, "events"), shots, info
