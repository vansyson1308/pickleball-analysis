"""Fill bounded gaps strictly between known samples; never extrapolate."""

from __future__ import annotations

import numpy as np


def interpolate_gaps(
    frames: np.ndarray,
    values: np.ndarray,
    query_frames: np.ndarray,
    max_gap_frames: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Return interpolated (M,D) values and a fill mask; preserve measurements and leave unfillable rows NaN."""
    frames = np.asarray(frames, dtype=np.int64)
    vals = np.asarray(values, dtype=np.float64)
    if vals.ndim == 1:
        vals = vals[:, None]
    query = np.asarray(query_frames, dtype=np.int64)
    out = np.full((len(query), vals.shape[1]), np.nan)
    interp = np.zeros(len(query), dtype=bool)
    if len(frames) == 0 or len(query) == 0:
        return out, interp
    if np.any(np.diff(frames) <= 0):
        raise ValueError("frames must be strictly increasing")
    pos = np.searchsorted(frames, query)
    right = np.minimum(pos, len(frames) - 1)
    exact = frames[right] == query
    out[exact] = vals[right[exact]]
    left = np.maximum(0, right - 1)
    valid = (~exact) & (pos > 0) & (pos < len(frames)) & (frames[right] - frames[left] - 1 <= max_gap_frames)
    a, b = left[valid], right[valid]
    weight = ((query[valid] - frames[a]) / (frames[b] - frames[a]))[:, None]
    out[valid] = (1 - weight) * vals[a] + weight * vals[b]
    interp[valid] = True
    return out, interp


def contiguous_runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Half-open [start, end) index runs where ``mask`` is True."""
    edges = np.flatnonzero(np.diff(np.r_[False, np.asarray(mask, dtype=bool), False]))
    return list(zip(edges[::2].tolist(), edges[1::2].tolist(), strict=True))
