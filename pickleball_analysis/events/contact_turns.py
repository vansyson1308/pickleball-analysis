"""Resolve a floor/paddle pair from two hinges, or a shallow net stroke from the observed forearm."""

import numpy as np
from scipy.stats import chi2

from ..geometry import NET_Y_M, NVZ_DEPTH_M
from .contacts import ARMS, wrist
from .hits import Contact, classify, regression


def paddle_faces(pose, reach, cfg):
    faces = {}
    for row in () if pose is None else pose.itertuples():
        i = np.searchsorted(reach.frames, row.frame)
        if i == len(reach.frames) or reach.frames[i] != row.frame or row.player_id not in reach.ids:
            continue
        pid = reach.ids.index(row.player_id)
        if abs(reach.centers[i, pid, 1] - NET_Y_M) <= NVZ_DEPTH_M + cfg.hits.max_player_dist_m:
            points = {row.frame: np.reshape(row.kp, (-1, 3))}
            for arm in ARMS:
                if (face := wrist(points, row.frame, arm, cfg)) is not None:
                    faces.setdefault(i, []).append((pid, *face))
    return faces


def paddle(pixel, faces, scale, cfg):
    choices = []
    for pid, hand, arm in faces:
        offset = pixel - hand
        # A paddle extends roughly one forearm beyond the wrist, with a face of the configured radius.
        radius = cfg.hits.paddle_dist_m * scale[pid]
        beyond = np.clip((offset - arm) @ arm / np.linalg.norm(arm), -radius, radius)
        gap = np.linalg.norm(offset - arm * (1 + beyond / np.linalg.norm(arm)))
        if gap <= radius and offset @ arm > 0:
            choices.append((gap / np.linalg.norm(arm), pid))
    return min(choices, default=None)


def fit_break(clock, offset, t, uv, floor, cfg):
    window = cfg.hits.fit_window_s
    center = clock if floor or offset is None else clock + offset / 2
    lo, hi = np.searchsorted(t, [center - window, center + window])
    dt, points = t[lo:hi] - clock, uv[lo:hi]
    if len(dt) < 7 or min(sum(dt < 0), sum(dt > 0)) < 2:
        return None
    basis = np.column_stack((np.ones_like(dt), dt, dt**2))

    def model(x):
        return np.column_stack((basis, np.maximum(0, dt - x))) if x is not None else basis

    if offset is not None and not np.any((dt > min(0, offset)) & (dt < max(0, offset))):
        return None
    step = np.median(np.diff(dt)) / 2
    alternatives = (offset - step, offset, offset + step) if offset is not None and not floor else (offset,)
    reference = min(regression(model(x), points)[1] for x in alternatives)
    coef, residual = regression(np.column_stack((model(offset), np.maximum(0, dt))), points)
    variance = max(cfg.hits.noise_diag**2, residual * len(dt) / (points.size - coef.size))
    gain = (reference - residual) * len(dt) / variance
    if np.linalg.norm(coef[-1]) * window < cfg.hits.min_turn_diag:
        return None
    pixel, vin, dv = coef[0], coef[1], coef[-1]
    if offset is not None and offset < 0:
        pixel, vin = pixel - offset * coef[3], vin + coef[3]

    bend = Contact(clock, pixel, vin, vin + dv, np.array([pixel, vin, coef[2], dv, [0, 0]]), np.sqrt(variance) / window)
    return gain, bend


def local_breaks(part, known, reach, times, frames, diagonal, cfg, faces):
    if len(part) < 7 or not reach.ids:
        return []
    ix, t, uv = part[:, 0].astype(int), part[:, 1], part[:, 2:4]
    at = np.arange(ix[0], ix[-1] + 1)
    pixels = np.column_stack([np.interp(times[at], t, axis) for axis in uv.T]) * diagonal
    distance, _ = reach.nearest(at, pixels)
    priors = np.array([c.t for c, *_ in known])
    window = cfg.hits.fit_window_s
    critical, fits = chi2.ppf(cfg.hits.min_contact_conf, 2), []
    for j in np.flatnonzero(distance <= cfg.hits.max_player_dist_m):
        i, clock = at[j], times[at[j]]
        old = known[np.argmin(abs(priors - clock))] if len(priors) else None
        offset = old[0].t - clock if old else np.inf
        if abs(offset) < cfg.hits.separation_s:
            continue
        paired = abs(offset) <= window
        floor = paired and old[1] == "hit"
        if (paired and floor != (offset > 0)) or (floor and i not in ix) or (not floor and i not in faces):
            continue
        fit = fit_break(clock, offset if paired else None, t, uv, floor, cfg)
        if fit is None or fit[0] <= critical:
            continue
        score, bend = fit
        if floor:
            mapper, pid = reach.timeline.at(int(frames[i])), old[2]
            ground = mapper.image_to_ground([bend.uv * diagonal])[0]
            up = mapper.project([[*ground, 1]])[0] - bend.uv * diagonal
            travel = np.linalg.norm(old[0].velocity_before) * diagonal * offset / reach.scale[i, pid]
            within = np.linalg.norm(ground - reach.centers[i, pid, :2]) <= cfg.hits.max_player_dist_m + travel
            descending = bend.velocity_before @ up < 0
            if not (within and descending and classify(bend, mapper, diagonal, np.inf, cfg) == "bounce"):
                continue
        else:
            cue = paddle(bend.uv * diagonal, faces[i], reach.scale[i], cfg)
            if cue is None:
                continue
            error, pid = cue
            after = np.linalg.norm(uv[(clock < t) & (t <= clock + window)] - bend.uv, axis=1)
            if not np.any(after * diagonal > cfg.hits.paddle_dist_m * reach.scale[i, pid]):
                continue
            bend.player_hint = pid
            score = np.sqrt(score) / (1 + error**2)
        fits.append((score, bend, "bounce" if floor else "hit", int(pid), int(i)))
    result = []
    for _, bend, kind, pid, i in sorted(fits, key=lambda row: (-row[0], row[1].t)):
        if all(abs(bend.t - c.t) > window / 2 for c, *_ in result):
            result.append((bend, kind, pid, i))
    return result
