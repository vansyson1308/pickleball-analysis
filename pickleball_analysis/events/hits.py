"""Image-plane contacts and player-connected flight selection, before any 3-D fit."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass

import cv2
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from scipy.signal import find_peaks
from scipy.stats import chi2

from ..config import Config
from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_HEIGHT_CENTER_M, NET_HEIGHT_SIDELINE_M, NET_Y_M
from ..io.tables import conform
from ..track.ball import _candidates, _paths, _select
from ..types import Box, FrameDetections


class Reach:
    """A tracked player's reachable vertical volume projected by the calibrated camera."""

    def __init__(
        self, players: pd.DataFrame, timeline, frames: np.ndarray, cfg: Config, stream: Sequence[FrameDetections]
    ):
        self.ids = sorted(players.player_id.unique())
        self.frames = frames
        self.cfg = cfg
        self.timeline = timeline
        self.stream = stream
        self.boxes: dict[int, dict[int, Box]] = {}
        self.centers = np.full((len(frames), len(self.ids), 3), np.nan)
        self.feet = np.full((len(frames), len(self.ids), 2), np.nan)
        self.tops = self.feet.copy()
        self.scale = np.full((len(frames), len(self.ids)), np.nan)
        for j, pid in enumerate(self.ids):
            part = players[players.player_id == pid]
            idx = np.searchsorted(frames, part.frame.to_numpy())
            self.centers[idx, j, :2] = part[["x", "y"]].to_numpy()
            self.centers[idx, j, 2] = cfg.hits.reach_center_height_m
            for mapper in {id(timeline.at(int(f))): timeline.at(int(f)) for f in part.frame}.values():
                if not hasattr(mapper, "project"):
                    continue
                use = np.array([timeline.at(int(f)) is mapper for f in part.frame])
                xy = part.loc[use, ["x", "y"]].to_numpy()
                xyz = np.c_[xy, np.zeros(len(xy))]
                foot = mapper.project(xyz)
                side = mapper.project(xyz + [1, 0, 0]) - foot
                depth = mapper.project(xyz + [0, 1, 0]) - foot
                xyz[:, 2] = cfg.hits.reach_center_height_m
                top = mapper.project(xyz)
                # Local image scale of a metre, in both court directions.
                self.feet[idx[use], j] = foot
                self.tops[idx[use], j] = top
                self.scale[idx[use], j] = np.maximum(np.linalg.norm(side, axis=1), np.linalg.norm(depth, axis=1))

    def nearest(self, indices: np.ndarray, uv: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        if not self.ids:
            return np.full(len(indices), np.inf), np.full(len(indices), -1)
        distance = np.full((len(indices), len(self.ids)), np.inf)
        mappers = [self.timeline.at(int(self.frames[i])) for i in indices]
        for mapper in {id(m): m for m in mappers}.values():
            if not hasattr(mapper, "ray"):
                continue
            use = np.array([m is mapper for m in mappers])
            origin, direction = mapper.ray(uv[use])
            delta = self.centers[indices[use]] - origin
            along = np.maximum(np.sum(delta * direction[:, None, :], axis=2), 0)
            distance[use] = np.linalg.norm(delta - along[:, :, None] * direction[:, None, :], axis=2)
        distance = np.nan_to_num(distance, nan=np.inf)
        player = np.argmin(distance, axis=1)
        return distance[np.arange(len(indices)), player], player

    def hitter(self, index: int, uv: np.ndarray, nearest: int) -> int:
        """Use an observed reaching arm's outline to resolve overlapping teammates, not another court side."""
        mapper = self.timeline.at(int(self.frames[index]))
        if index not in self.boxes:
            boxes = sorted(self.stream[index].persons, key=lambda b: (b.x1, b.y1, b.x2, b.y2, -b.conf))
            ids = np.flatnonzero(np.isfinite(self.centers[index]).all(axis=1))
            matches = {}
            if boxes and len(ids):
                feet = mapper.image_to_ground([b.foot for b in boxes])
                cost = np.linalg.norm(self.centers[index, ids, None, :2] - feet[None], axis=2)
                cost = np.nan_to_num(cost, nan=np.finfo(float).max)
                rows, cols = linear_sum_assignment(cost)
                matches = {
                    int(ids[i]): boxes[j]
                    for i, j in zip(rows, cols, strict=True)
                    if cost[i, j] <= self.cfg.hits.max_player_dist_m
                }
            self.boxes[index] = matches
        if nearest not in self.boxes[index]:
            return nearest
        origin, direction = mapper.ray(uv[None])
        delta = self.centers[index] - origin
        along = np.maximum(delta @ direction[0], 0)
        distance = np.linalg.norm(delta - along[:, None] * direction, axis=1)
        half = self.centers[index, nearest, 1] >= NET_Y_M
        choices = []
        for pid, box in self.boxes[index].items():
            if distance[pid] > self.cfg.hits.max_player_dist_m or (self.centers[index, pid, 1] >= NET_Y_M) != half:
                continue
            outline = np.array([[box.x1, box.y1], [box.x2, box.y1], [box.x2, box.y2], [box.x1, box.y2]], np.float32)
            edge = abs(cv2.pointPolygonTest(outline, (float(uv[0]), float(uv[1])), True))
            scale = self.scale[index, pid]
            if scale > 0:
                choices.append((edge / scale, pid))
        return min(choices)[1] if choices else nearest

    def paddles(self, stream: Sequence[FrameDetections]) -> dict:
        observations = [(i, b.center) for i, fd in enumerate(stream) for b in fd.paddles]
        if not observations:
            return {}
        idx = np.array([i for i, uv in observations])
        uv = np.array([uv for i, uv in observations])
        distance, who = self.nearest(idx, uv)
        result = {}
        for k, (i, xy) in enumerate(observations):
            if distance[k] <= self.cfg.hits.max_player_dist_m:
                pid = int(who[k])
                result.setdefault(i, []).append((np.array(xy), pid, self.scale[i, pid]))
        for pid in range(len(self.ids)):
            samples = []
            for i in sorted(result):
                choices = [item for item in result[i] if item[1] == pid]
                if choices:
                    samples.append((i, min(choices, key=lambda item: np.linalg.norm(item[0] - self.feet[i, pid]))))
            for (a, first), (b, last) in zip(samples, samples[1:], strict=False):
                if stream[b].t - stream[a].t > self.cfg.hits.fit_window_s:
                    continue
                for i in range(a + 1, b):
                    fraction = (stream[i].t - stream[a].t) / (stream[b].t - stream[a].t)
                    center = first[0] * (1 - fraction) + last[0] * fraction
                    result.setdefault(i, []).append((center, pid, self.scale[i, pid]))
        return result


def paddle_at(paddles: dict, index: int, uv: np.ndarray) -> tuple[float, int]:
    options = [(np.linalg.norm(uv - xy) / scale, pid) for xy, pid, scale in paddles.get(index, []) if scale > 0]
    return min(options, default=(np.inf, -1))


@dataclass
class Contact:
    t: float
    uv: np.ndarray
    velocity_before: np.ndarray
    velocity_after: np.ndarray
    coefficients: np.ndarray
    strength: float
    noise: float
    player_hint: int | None = None


def _model(dt: np.ndarray) -> np.ndarray:
    positive = np.maximum(dt, 0)
    return np.c_[np.ones(len(dt)), dt, dt**2, positive, positive**2]


def gap_turns(values: np.ndarray, cfg: Config, known: list[Contact]) -> list[tuple[Contact, float, float]]:
    """Intersect the two observed flight curves across a missed contact, with fit uncertainty."""
    times, uv = values[:, 1], values[:, 2:4]
    step = float(np.median(np.diff(times)))
    found = []
    critical = chi2.ppf(cfg.hits.min_contact_conf, 2)
    for k in np.flatnonzero(np.diff(times) > step + np.finfo(float).eps * max(1, times[-1]) * 8):
        left, right = times[k], times[k + 1]
        if not cfg.hits.fit_window_s / 2 < right - left <= cfg.hits.link_gap_s:
            continue
        # Short holes refine existing hinges; gaps wider than the local window need
        # the two separately observed flight curves to supply the contact evidence.
        if right - left <= cfg.hits.fit_window_s and not any(
            left - cfg.hits.separation_s <= c.t <= right + cfg.hits.separation_s for c in known
        ):
            continue
        previous = max((c.t for c in known if c.t < left - cfg.hits.separation_s), default=-np.inf)
        following = min((c.t for c in known if c.t > right + cfg.hits.separation_s), default=np.inf)
        lo = min(np.searchsorted(times, max(previous, left - cfg.hits.link_gap_s)), k - 1)
        hi = max(np.searchsorted(times, min(following, right + cfg.hits.link_gap_s), side="right"), k + 3)
        if lo < 0 or hi > len(times):
            continue
        fits = []
        for indices, origin in ((slice(lo, k + 1), left), (slice(k + 1, hi), right)):
            dt, points = times[indices] - origin, uv[indices]
            degree = min(2, len(dt) - 1)
            design = np.vander(dt, degree + 1, increasing=True)
            coef = np.linalg.lstsq(design, points, rcond=None)[0]
            variance = max(cfg.hits.noise_diag**2, float(np.mean((points - design @ coef) ** 2)))
            fits.append((np.pad(coef, ((0, 3 - len(coef)), (0, 0))), np.linalg.pinv(design.T @ design) * variance))
        grid = np.linspace(left, right, max(2, int(np.ceil((right - left) / step * 8)) + 1))
        a, b = fits[0][0], fits[1][0]
        before = np.polynomial.polynomial.polyval(grid - left, a).T
        after = np.polynomial.polynomial.polyval(grid - right, b).T
        index = int(np.argmin(np.linalg.norm(before - after, axis=1)))
        if index in (0, len(grid) - 1):
            continue
        t = float(grid[index])
        if np.linalg.norm(before[index] - after[index]) > np.sqrt(critical) * cfg.hits.noise_diag:
            continue
        dt = times[lo:hi] - t
        joint = _model(dt)
        joint_coef = np.linalg.lstsq(joint, uv[lo:hi], rcond=None)[0]
        smooth = np.c_[np.ones(len(dt)), dt, dt**2, dt**3]
        smooth_coef = np.linalg.lstsq(smooth, uv[lo:hi], rcond=None)[0]
        gain = np.mean(np.sum((uv[lo:hi] - smooth @ smooth_coef) ** 2, axis=1)) - np.mean(
            np.sum((uv[lo:hi] - joint @ joint_coef) ** 2, axis=1)
        )
        if gain <= cfg.hits.noise_diag**2:
            continue
        va, vb = a[1] + 2 * a[2] * (t - left), b[1] + 2 * b[2] * (t - right)
        uncertainty = 0.0
        for (_, covariance), origin in zip(fits, (left, right), strict=True):
            derivative = np.array([0, 1, 2 * (t - origin)])[: len(covariance)]
            uncertainty += float(derivative @ covariance @ derivative)
        delta = vb - va
        if (
            np.linalg.norm(delta) * cfg.hits.fit_window_s < cfg.hits.min_turn_diag
            or delta @ delta <= critical * uncertainty
        ):
            continue
        point = (before[index] + after[index]) / 2
        coef = np.array([point, va, a[2], delta, b[2] - a[2]])
        found.append((Contact(t, point, va, vb, coef, float(delta @ delta), np.sqrt(max(0, uncertainty))), left, right))
    return found


def turns(values: np.ndarray, cfg: Config) -> list[Contact]:
    """Test continuous hinge times, including frames without a ball observation."""
    times, uv = values[:, 1], values[:, 2:4]
    if len(times) < 6:
        return []
    window = cfg.hits.fit_window_s
    step = np.median(np.diff(times))
    grid = np.arange(times[1], times[-2] + step / 2, step / 2)
    scores = np.zeros(len(grid))
    supports = {}
    for i, t in enumerate(grid):
        k = np.searchsorted(times, t)
        lo = min(np.searchsorted(times, t - window), max(0, k - 2))
        hi = max(np.searchsorted(times, t + window, side="right"), min(len(times), k + 2))
        dt, points = times[lo:hi] - t, uv[lo:hi]
        if (dt <= step / 8).sum() < 2 or (dt >= -step / 8).sum() < 2 or len(dt) < 4:
            continue
        design = _model(dt)[:, [0, 1, 3]]
        coef = np.linalg.lstsq(design, points, rcond=None)[0]
        smooth_design = np.c_[np.ones(len(dt)), dt, dt**2]
        smooth = np.linalg.lstsq(smooth_design, points, rcond=None)[0]
        residual = np.mean(np.sum((points - design @ coef) ** 2, axis=1))
        gain = np.mean(np.sum((points - smooth_design @ smooth) ** 2, axis=1)) - residual
        change = np.linalg.norm(coef[2]) * window
        variance = max(cfg.hits.noise_diag**2, residual) * max(0, np.linalg.pinv(design.T @ design)[2, 2])
        significant = np.dot(coef[2], coef[2]) > chi2.ppf(cfg.hits.min_contact_conf, 2) * variance
        if significant and change >= cfg.hits.min_turn_diag and gain > cfg.hits.noise_diag**2:
            scores[i] = gain
            supports[i] = (lo, hi)
    peaks, _ = find_peaks(scores)
    selected = []
    for i in sorted(peaks, key=lambda k: (-scores[k], grid[k])):
        if any(abs(grid[i] - c.t) < cfg.hits.separation_s for c in selected):
            continue
        lo, hi = supports[i]
        left = [c.t for c in selected if c.t < grid[i]]
        right = [c.t for c in selected if c.t > grid[i]]
        if left:
            lo = max(lo, np.searchsorted(times, max(left)))
        if right:
            hi = min(hi, np.searchsorted(times, min(right), side="right"))
        dt = times[lo:hi] - grid[i]
        if len(dt) < 4 or (dt <= step / 8).sum() < 2 or (dt >= -step / 8).sum() < 2:
            continue
        design = _model(dt)[:, [0, 1, 3]]
        coef = np.linalg.lstsq(design, uv[lo:hi], rcond=None)[0]
        smooth_design = np.c_[np.ones(len(dt)), dt, dt**2]
        smooth = np.linalg.lstsq(smooth_design, uv[lo:hi], rcond=None)[0]
        gain = np.mean(np.sum((uv[lo:hi] - smooth_design @ smooth) ** 2, axis=1)) - np.mean(
            np.sum((uv[lo:hi] - design @ coef) ** 2, axis=1)
        )
        if gain <= cfg.hits.noise_diag**2:
            continue
        best = None
        search = np.arange(times[lo + 1], times[hi - 2] + step / 8, step / 8)
        for t in search:
            design = _model(times[lo:hi] - t)[:, [0, 1, 3]]
            coef = np.linalg.lstsq(design, uv[lo:hi], rcond=None)[0]
            loss = np.mean(np.sum((uv[lo:hi] - design @ coef) ** 2, axis=1))
            if best is None or loss < best[0]:
                best = loss, t, coef, design
        _, t, coef, design = best
        if any(abs(t - c.t) < cfg.hits.separation_s for c in selected):
            continue
        if (times[lo:hi] < t).sum() >= 3 and (times[lo:hi] > t).sum() >= 3:
            design = _model(times[lo:hi] - t)
            coef = np.linalg.lstsq(design, uv[lo:hi], rcond=None)[0]
            dt = times[lo:hi] - t
            smooth_design = np.c_[np.ones(len(dt)), dt, dt**2, dt**3]
            smooth_coef = np.linalg.lstsq(smooth_design, uv[lo:hi], rcond=None)[0]
            gain = np.mean(np.sum((uv[lo:hi] - smooth_design @ smooth_coef) ** 2, axis=1)) - np.mean(
                np.sum((uv[lo:hi] - design @ coef) ** 2, axis=1)
            )
            if gain <= cfg.hits.noise_diag**2:
                continue
            uncertainty = np.sqrt(max(0, np.linalg.pinv(design.T @ design)[3, 3])) * cfg.hits.noise_diag
        else:
            uncertainty = np.sqrt(max(0, np.linalg.pinv(design.T @ design)[2, 2])) * cfg.hits.noise_diag
            coef = np.array([coef[0], coef[1], np.zeros(2), coef[2], np.zeros(2)])
        selected.append(Contact(t, coef[0], coef[1], coef[1] + coef[3], coef, scores[i], uncertainty))
    for contact, left, right in gap_turns(values, cfg, selected):
        selected = [c for c in selected if not left - cfg.hits.separation_s <= c.t <= right + cfg.hits.separation_s]
        selected.append(contact)
    return sorted(selected, key=lambda c: c.t)


def classify(c: Contact, mapper, diagonal: float, distance: float, cfg: Config) -> str | None:
    ground = mapper.image_to_ground([c.uv * diagonal])[0]
    # Ownership has already selected the flight: out-of-bounds landings are contacts too.
    if np.isfinite(ground).all() and hasattr(mapper, "project"):
        up = mapper.project([[*ground, 1]])[0] - c.uv * diagonal
        up /= max(np.linalg.norm(up), np.finfo(float).eps)
        change = c.velocity_after - c.velocity_before
        fraction = np.dot(change, up) / max(np.linalg.norm(change), np.finfo(float).eps)
        tangent = np.array([-up[1], up[0]])
        before, after = np.dot(c.velocity_before, tangent), np.dot(c.velocity_after, tangent)
        noise = c.noise
        net = mapper.project(
            [
                [0, NET_Y_M, 0],
                [COURT_WIDTH_M, NET_Y_M, 0],
                [COURT_WIDTH_M, NET_Y_M, NET_HEIGHT_SIDELINE_M],
                [COURT_WIDTH_M / 2, NET_Y_M, NET_HEIGHT_CENTER_M],
                [0, NET_Y_M, NET_HEIGHT_SIDELINE_M],
            ]
        ).astype(np.float32)
        on_net = cv2.pointPolygonTest(net, tuple(c.uv * diagonal), True) >= -cfg.hits.noise_diag * diagonal
        if (
            on_net
            and np.dot(c.velocity_after, up) < 0
            and abs(after) < cfg.bounces.min_tangent_fraction * abs(before) + noise
        ):
            return None
        loses_tangent = before * after >= -(noise**2) and abs(after) <= abs(before) + noise
        if fraction >= cfg.bounces.vertical_turn_fraction and loses_tangent:
            return "bounce"
    return "hit" if distance <= cfg.hits.max_player_dist_m else None


def join_paths(obs: np.ndarray, paths: list[list[int]], cfg: Config) -> list[list[int]]:
    """Join fragments whose extrapolated image curves meet during a short unobserved break."""
    paths = [list(p) for p in paths if len(p) >= 2]
    paths.sort(key=lambda p: (obs[p[0], 1], obs[p[0], 2], obs[p[0], 3]))
    result: list[list[int]] = []
    for path in paths:
        start = obs[path[0], 1]
        best = None
        for j in range(len(result) - 1, -1, -1):
            prev = result[j]
            end = obs[prev[-1], 1]
            if not 0 < start - end <= cfg.hits.link_gap_s:
                continue
            a, b = obs[prev], obs[path]
            a = a[a[:, 1] >= end - cfg.hits.fit_window_s]
            b = b[b[:, 1] <= start + cfg.hits.fit_window_s]
            if len(a) < 2 or len(b) < 2:
                continue
            grid = np.linspace(end, start, 9)
            pa = np.polynomial.polynomial.polyfit(a[:, 1] - end, a[:, 2:4], min(2, len(a) - 1))
            pb = np.polynomial.polynomial.polyfit(b[:, 1] - start, b[:, 2:4], min(2, len(b) - 1))
            ua = np.polynomial.polynomial.polyval(grid - end, pa).T
            ub = np.polynomial.polynomial.polyval(grid - start, pb).T
            error = np.linalg.norm(ua - ub, axis=1).min()
            if error <= cfg.ball.motion_noise_diag and (best is None or error < best[0]):
                best = error, j
        if best is None:
            result.append(path)
        else:
            result[best[1]].extend(path)
    return result


def court_pixels(mapper, uv: np.ndarray, cfg: Config) -> np.ndarray:
    """Image footprint used for ownership evidence, never an airborne world position."""
    side, back = cfg.players.row_margin_m
    polygon = mapper.ground_to_image(
        np.array(
            [
                [-side, -back],
                [COURT_WIDTH_M + side, -back],
                [COURT_WIDTH_M + side, COURT_LENGTH_M + back],
                [-side, COURT_LENGTH_M + back],
            ]
        )
    ).astype(np.float32)
    if not np.isfinite(polygon).all():
        return np.ones(len(uv), dtype=bool)
    return np.array([cv2.pointPolygonTest(polygon, (float(u), float(v)), False) >= 0 for u, v in uv])


def paddle_contacts(
    values: np.ndarray, paddles: dict, diagonal: float, cfg: Config, known: list, reach: Reach, times: np.ndarray
) -> list[tuple[Contact, int]]:
    candidates = []
    for v in values:
        distance, pid = paddle_at(paddles, int(v[0]), v[2:4] * diagonal)
        if distance <= cfg.hits.paddle_dist_m:
            candidates.append((v, distance, pid))
    result = []
    for pid in sorted({pid for v, distance, pid in candidates}):
        items = [(v, distance) for v, distance, p in candidates if p == pid]
        cuts = np.flatnonzero(np.diff([v[1] for v, distance in items]) > cfg.hits.link_gap_s) + 1
        for group in np.split(np.arange(len(items)), cuts):
            v, distance = min((items[int(k)] for k in group), key=lambda item: (item[1], item[0][1]))
            t = v[1]
            motion = []
            for index in range(
                np.searchsorted(times, t - cfg.hits.fit_window_s),
                np.searchsorted(times, t + cfg.hits.fit_window_s, side="right"),
            ):
                for xy, p, scale in paddles.get(index, []):
                    if p == pid and scale > 0:
                        motion.append((times[index], (xy - reach.tops[index, pid]) / scale))
            before = [row for row in motion if row[0] < t]
            after = [row for row in motion if row[0] > t]
            if not before or not after:
                continue
            center = min(motion, key=lambda row: abs(row[0] - t))[1]
            speed = max(
                np.linalg.norm(center - before[0][1]) / (t - before[0][0]),
                np.linalg.norm(after[-1][1] - center) / (after[-1][0] - t),
            )
            if speed < cfg.hits.min_paddle_speed_mps:
                continue
            left = [c.t for c, kind, p, i in known if c.t < t - cfg.hits.separation_s]
            right = [c.t for c, kind, p, i in known if c.t > t + cfg.hits.separation_s]
            lo = max(t - cfg.hits.link_gap_s, max(left, default=-np.inf))
            hi = min(t + cfg.hits.link_gap_s, min(right, default=np.inf))
            use = (values[:, 1] > lo) & (values[:, 1] < hi)
            dt = values[use, 1] - t
            if (dt < 0).sum() < 2 or (dt > 0).sum() < 2 or len(dt) < 6:
                continue
            design = _model(dt)
            coef = np.linalg.lstsq(design, values[use, 2:4], rcond=None)[0]
            smooth = np.c_[design[:, :3], dt**3]
            other = np.linalg.lstsq(smooth, values[use, 2:4], rcond=None)[0]
            residual = np.mean(np.sum((values[use, 2:4] - design @ coef) ** 2, axis=1))
            gain = np.mean(np.sum((values[use, 2:4] - smooth @ other) ** 2, axis=1)) - residual
            change = max(
                np.linalg.norm(coef[3]) * cfg.hits.fit_window_s, np.linalg.norm(coef[4]) * cfg.hits.fit_window_s**2
            )
            if change <= cfg.hits.noise_diag:
                continue
            uncertainty = np.sqrt(max(0, np.linalg.pinv(design.T @ design)[3, 3])) * cfg.hits.noise_diag
            result.append((Contact(t, coef[0], coef[1], coef[1] + coef[3], coef, gain, uncertainty), pid))
    return result


def track_contacts(
    stream: Sequence[FrameDetections],
    players: pd.DataFrame,
    timeline,
    image_size: tuple[int, int],
    cfg: Config,
    *,
    baseline: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Keep observed flights connected to a tracked player; classify their image-plane breaks."""
    if baseline is not None and baseline.empty:
        return baseline.copy(), conform(pd.DataFrame(), "events"), {"rows_removed_not_ours": 0}
    frames = np.asarray([fd.frame for fd in stream], dtype=np.int64)
    times = np.asarray([fd.t for fd in stream])
    diagonal = float(np.hypot(*image_size))
    obs = _candidates(times, [fd.balls for fd in stream], diagonal, cfg.ball, cfg.objects.ball_store_conf)
    if not len(obs):
        return conform(pd.DataFrame(), "ball"), conform(pd.DataFrame(), "events"), {"rows_removed_not_ours": 0}
    reach = Reach(players, timeline, frames, cfg, stream)
    paddles = reach.paddles(stream)
    distance, who = reach.nearest(obs[:, 0].astype(int), obs[:, 2:4] * diagonal)
    raw_paths = _paths(obs, cfg.ball)
    paths = join_paths(obs, raw_paths, cfg)
    on_court = court_pixels(timeline.main_camera(), obs[:, 2:4] * diagonal, cfg)
    accepted, contacts = [], []
    for path in paths:
        values = obs[path]
        if values[-1, 1] - values[0, 1] < cfg.ball.min_track_s:
            continue
        close = distance[path] <= cfg.hits.max_player_dist_m
        # A fragment can end at a contact even when the velocity change split the tracker path.
        ends = (values[:, 1] - values[0, 1] <= cfg.hits.fit_window_s) | (
            values[-1, 1] - values[:, 1] <= cfg.hits.fit_window_s
        )
        touched = bool(np.any(close & ends) and np.any(on_court[path]))
        for c in [] if touched else turns(values, cfg):
            i = int(np.argmin(np.abs(times - c.t)))
            d, pid = reach.nearest(np.array([i]), c.uv[None, :] * diagonal)
            kind = classify(c, timeline.at(int(frames[i])), diagonal, d[0], cfg)
            if kind == "hit":
                touched |= bool(np.any(on_court[path]))
            elif kind is None:
                continue
        if touched:
            accepted.append(path)
    owned = {i for p in accepted for i in p}
    selected_paths = [p for p in raw_paths if p[0] in owned]
    ball = _select(obs, selected_paths, frames, times, diagonal, cfg.ball)
    if baseline is None:
        baseline = _select(obs, raw_paths, frames, times, diagonal, cfg.ball)
    old_rows = pd.MultiIndex.from_frame(baseline[["frame", "u", "v"]])
    kept_rows = pd.MultiIndex.from_frame(ball[["frame", "u", "v"]])
    removed = int((~old_rows.isin(kept_rows)).sum())
    # A change of velocity commonly starts a new tracker fragment. Fit the two observed
    # sides together, including gaps, rather than losing exactly those contacts.
    selected = ball[ball.source == "det"]
    values = np.c_[
        np.searchsorted(frames, selected.frame), selected.t, selected[["u", "v"]].to_numpy() / diagonal, selected.conf
    ]
    contacts = []
    for part in np.split(values, np.flatnonzero(np.diff(values[:, 1]) > cfg.hits.link_gap_s) + 1):
        for c in turns(part, cfg):
            i = int(np.argmin(abs(times - c.t)))
            d, pid = reach.nearest(np.array([i]), c.uv[None] * diagonal)
            kind = classify(c, timeline.at(int(frames[i])), diagonal, d[0], cfg)
            pdist, pwho = paddle_at(paddles, i, c.uv * diagonal)
            if kind == "hit" and pdist <= cfg.hits.paddle_dist_m:
                pid[0] = pwho
                c.player_hint = pwho
            if kind is not None:
                contacts.append((c, kind, int(pid[0]), i))
        for c, pid in paddle_contacts(part, paddles, diagonal, cfg, contacts, reach, times):
            c.player_hint = pid
            i = int(np.argmin(abs(times - c.t)))
            contacts = [
                event
                for event in contacts
                if not (
                    abs(event[0].t - c.t) < cfg.hits.separation_s
                    or (event[1] == "hit" and event[2] == pid and abs(event[0].t - c.t) < cfg.hits.link_gap_s)
                )
            ]
            i = int(np.argmin(abs(times - c.t)))
            contacts.append((c, "hit", pid, i))
    rows = []
    for c, kind, pid, i in sorted(contacts, key=lambda item: (item[0].t, item[1])):
        nearby = ball[ball.t.between(c.t - cfg.hits.fit_window_s, c.t + cfg.hits.fit_window_s)]
        if (
            nearby.empty
            or np.linalg.norm(nearby[["u", "v"]].to_numpy() - c.uv * diagonal, axis=1).min()
            > cfg.ball.max_speed_diag_per_s * cfg.hits.fit_window_s * diagonal
        ):
            continue
        xyz = np.full(3, np.nan)
        if kind == "hit":
            pid = c.player_hint if c.player_hint is not None else reach.hitter(i, c.uv * diagonal, pid)
        if kind == "bounce":
            mapper = timeline.at(int(frames[i]))
            xyz[:2] = mapper.image_to_ground([c.uv * diagonal])[0]
            xyz[2] = 0
        rows.append(
            dict(
                event_id=len(rows) + 1,
                type=kind,
                frame=int(frames[i]),
                t=float(times[i]),
                player_id=reach.ids[pid] if kind == "hit" else None,
                x=xyz[0],
                y=xyz[1],
                z=xyz[2],
                conf=1.0,
                attrs=json.dumps({"u": float(c.uv[0] * diagonal), "v": float(c.uv[1] * diagonal)}),
            )
        )
        # Interpolation must follow each side of the hinge, not the chord joining its endpoints.
        left = ball[(ball.t < c.t) & (ball.source == "det")].tail(1)
        right = ball[(ball.t >= c.t) & (ball.source == "det")].head(1)
        if len(left) and len(right):
            mask = (ball.t > left.t.iloc[0]) & (ball.t < right.t.iloc[0]) & (ball.source == "interp")
            ball.loc[mask, ["u", "v"]] = _model(ball.loc[mask, "t"].to_numpy() - c.t) @ c.coefficients * diagonal
    return ball, conform(pd.DataFrame(rows), "events"), {"rows_removed_not_ours": removed}
