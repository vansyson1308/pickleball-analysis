"""Clip-wide 2-D ball selection: recurring places, motion paths, then exclusive rows.

Every viable detection can start a path. A path competes for output only after its
whole temporal support is known; a confident isolated box cannot steal the ball.
No court/player ownership or physics is inferred here. World x/y/z remain NaN.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

from ..config import Config
from ..io.tables import conform
from ..types import Box


def _candidates(
    times: np.ndarray, balls: Sequence[Sequence[Box]], diagonal: float, bc: Config, floor: float
) -> np.ndarray:
    """Rows are input index, seconds, normalized u/v, confidence; recurring places are removed."""
    obs = np.array(
        [
            [i, t, *b.center, b.conf]
            for i, (t, row) in enumerate(zip(times, balls, strict=True))
            for b in sorted(row, key=lambda b: (*b.center, b.width, b.height, -b.conf))
            if b.conf >= floor and 0 < min(b.width, b.height) <= max(b.width, b.height) <= bc.max_size_diag * diagonal
        ],
        dtype=float,
    ).reshape(-1, 5)
    obs = obs[np.isfinite(obs).all(axis=1)]
    if not len(obs):
        return obs
    obs[:, 2:4] /= diagonal
    cells = np.floor(obs[:, 2:4] / bc.static_radius_diag).astype(int)
    # One vote per input frame and cell; neighbouring cells avoid bin-edge blindness.
    # Require a fraction of session time as well as enough evidence in short clips.
    # Repeating/concatenating games must not turn frequently visited flight positions into fixtures.
    step = float(np.median(np.diff(times))) if len(times) > 1 else 0.0
    dwell = max(bc.static_dwell_s, bc.static_fraction * (times[-1] - times[0] + step))
    counts = Counter(map(tuple, np.unique(np.c_[obs[:, 0].astype(int), cells], axis=0)[:, 1:]))
    persistent = {
        cell
        for cell in counts
        if sum(counts.get((cell[0] + x, cell[1] + y), 0) for x in (-1, 0, 1) for y in (-1, 0, 1)) * step >= dwell
    }
    return obs[np.array([tuple(cell) not in persistent for cell in cells])]


def _paths(obs: np.ndarray, bc: Config) -> list[list[int]]:
    """Keep concurrent motion hypotheses; gaps and prediction errors split paths, never force a choice."""
    paths: list[list[int]] = []
    active: list[int] = []
    for ids in np.split(np.arange(len(obs)), np.flatnonzero(np.diff(obs[:, 0])) + 1):
        if not len(ids):
            continue
        t = obs[ids[0], 1]
        active = [k for k in active if t - obs[paths[k][-1], 1] <= bc.max_gap_s]
        used: set[int] = set()
        if active:
            last = np.array([paths[k][-1] for k in active])
            dt = t - obs[last, 1]
            predicted = obs[last, 2:4].copy()
            gate = bc.max_speed_diag_per_s * dt + bc.motion_noise_diag
            for j, k in enumerate(active):
                if len(paths[k]) > 1:
                    left, right = paths[k][-2:]
                    predicted[j] += (obs[right, 2:4] - obs[left, 2:4]) / (obs[right, 1] - obs[left, 1]) * dt[j]
                    gate[j] = bc.motion_noise_diag + 0.5 * bc.max_accel_diag_per_s2 * dt[j] ** 2
            cost = np.linalg.norm(predicted[:, None, :] - obs[ids, 2:4], axis=2) / gate[:, None]
            distance = np.linalg.norm(obs[last, None, 2:4] - obs[ids, 2:4], axis=2)
            reachable = distance <= (bc.max_speed_diag_per_s * dt + bc.motion_noise_diag)[:, None]
            cost[~reachable] = np.inf
            # A private unmatched option for every path avoids forcing a bad link.
            cost = np.c_[cost, np.ones((len(active), len(active)))]
            for r, c in zip(*linear_sum_assignment(cost), strict=True):
                if c < len(ids) and cost[r, c] <= 1:
                    paths[active[r]].append(int(ids[c]))
                    used.add(int(ids[c]))
        for i in ids:
            if int(i) not in used:
                active.append(len(paths))
                paths.append([int(i)])
    return paths


def _select(
    obs: np.ndarray, paths: list[list[int]], frames: np.ndarray, times: np.ndarray, diagonal: float, bc: Config
) -> pd.DataFrame:
    """Confident observed time wins; faint extensions cannot outrank a better-supported flight."""
    step = float(np.median(np.diff(times))) if len(times) > 1 else 0.0
    paths.sort(
        key=lambda p: (
            -np.count_nonzero(obs[p, 4] >= bc.conf) * step,
            -(obs[p[-1], 1] - obs[p[0], 1]),
            -len(p),
            -obs[p, 4].mean(),
            *obs[p[0], [0, 2, 3]],
        )
    )
    occupied = np.zeros(len(frames), dtype=bool)
    rows: list[tuple] = []
    segment = 0
    for path in paths:
        if obs[path[-1], 1] - obs[path[0], 1] < bc.min_track_s:
            continue
        if np.linalg.norm(np.ptp(obs[path, 2:4], axis=0)) < bc.min_travel_diag:
            continue
        path = np.asarray(path)
        path = path[~occupied[obs[path, 0].astype(int)]]
        if not len(path):
            continue
        # Split wherever a stronger path owns intervening frames. Never interpolate across it.
        crossed = np.diff(np.cumsum(occupied)[obs[path, 0].astype(int)]) > 0
        cuts = np.flatnonzero((np.diff(obs[path, 1]) > bc.max_gap_s) | crossed) + 1
        for part in np.split(path, cuts):
            if not len(part) or obs[part[-1], 1] - obs[part[0], 1] < bc.min_track_s:
                continue
            values = obs[part]
            # Confidence must support motion over time, not just one accidental noise box.
            strong = values[values[:, 4] >= bc.conf]
            if not len(strong) or strong[-1, 1] - strong[0, 1] < bc.min_track_s:
                continue
            idx = np.arange(int(values[0, 0]), int(values[-1, 0]) + 1)
            u = np.interp(times[idx], values[:, 1], values[:, 2]) * diagonal
            v = np.interp(times[idx], values[:, 1], values[:, 3]) * diagonal
            detected = np.isin(idx, values[:, 0])
            conf = np.interp(times[idx], values[:, 1], values[:, 4])
            rows.extend(
                zip(
                    frames[idx],
                    times[idx],
                    u,
                    v,
                    np.where(detected, conf, np.nan),
                    np.where(detected, "det", "interp"),
                    np.full(len(idx), segment),
                    strict=True,
                )
            )
            occupied[idx] = True
            segment += 1
    return conform(
        pd.DataFrame(rows, columns=["frame", "t", "u", "v", "conf", "source", "segment_id"]).sort_values("frame"),
        "ball",
    )


def track_ball_2d(
    frames: Sequence[int],
    times: Sequence[float],
    balls: Sequence[Sequence[Box]],
    image_size: tuple[int, int],
    cfg: Config,
) -> pd.DataFrame:
    """Select one 2-D match-ball hypothesis per frame, using all of the clip's detection evidence."""
    times = np.asarray(times, dtype=float)
    frames = np.asarray(frames, dtype=np.int64)
    diagonal = float(np.hypot(*image_size))
    obs = _candidates(times, balls, diagonal, cfg.ball, cfg.objects.ball_store_conf)
    if not len(obs):
        return conform(pd.DataFrame(), "ball")
    return _select(obs, _paths(obs, cfg.ball), frames, times, diagonal, cfg.ball)
