"""Gap interpolation (fixes upstream defect #9: the old "interpolation" extrapolated `gap * 0.5` past the last point).

Values are filled only *between* two known samples whose source-frame distance leaves at most
`max_gap_frames` missing frames. Nothing is ever produced before the first or after the last known sample.
"""

from __future__ import annotations

import numpy as np


def interpolate_gaps(
    frames: np.ndarray,
    values: np.ndarray,
    query_frames: np.ndarray,
    max_gap_frames: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Linear interpolation of ``values`` (N, D) known at sorted ``frames`` onto ``query_frames``.

    Returns (out (M, D) with NaN where not fillable, interpolated mask (M,)). Known frames are copied as-is.
    """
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
    for qi, (q, p) in enumerate(zip(query, pos, strict=True)):
        if p < len(frames) and frames[p] == q:
            out[qi] = vals[p]
            continue
        if p == 0 or p == len(frames):
            continue  # before first / after last known sample: never extrapolate
        a, b = frames[p - 1], frames[p]
        if b - a - 1 > max_gap_frames:
            continue
        w = (q - a) / float(b - a)
        out[qi] = (1.0 - w) * vals[p - 1] + w * vals[p]
        interp[qi] = True
    return out, interp


def contiguous_runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Half-open [start, end) index runs where ``mask`` is True."""
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for i, ok in enumerate(np.asarray(mask, dtype=bool)):
        if ok and start is None:
            start = i
        elif not ok and start is not None:
            runs.append((start, i))
            start = None
    if start is not None:
        runs.append((start, len(mask)))
    return runs
