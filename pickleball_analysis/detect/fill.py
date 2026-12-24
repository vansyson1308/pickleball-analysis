"""Persons on every k-th frame (`persons.every`, SPEC v2.28): the boxes of the frames between two of the persons
model's frames, by interpolation of each player's box from one of those frames to the next (paired one-to-one by
IoU), so the detections keep a row set per frame."""

from __future__ import annotations

import numpy as np

from ..types import Box


def iou_matrix(a: list[Box], b: list[Box]) -> np.ndarray:
    if not a or not b:
        return np.zeros((len(a), len(b)))
    p = np.array([[x.x1, x.y1, x.x2, x.y2] for x in a], float)
    q = np.array([[x.x1, x.y1, x.x2, x.y2] for x in b], float)
    w = np.clip(np.minimum(p[:, None, 2], q[None, :, 2]) - np.maximum(p[:, None, 0], q[None, :, 0]), 0, None)
    h = np.clip(np.minimum(p[:, None, 3], q[None, :, 3]) - np.maximum(p[:, None, 1], q[None, :, 1]), 0, None)
    area_p, area_q = (p[:, 2] - p[:, 0]) * (p[:, 3] - p[:, 1]), (q[:, 2] - q[:, 0]) * (q[:, 3] - q[:, 1])
    return w * h / np.maximum(area_p[:, None] + area_q[None, :] - w * h, 1e-9)


def pairs(before: list[Box], after: list[Box], min_iou: float) -> list[tuple[int, int]]:
    """One-to-one pairs (index in `before`, index in `after`) at IoU >= `min_iou` (`persons.fill_iou`: one player k
    frames apart), the highest first, in `before`'s order."""
    m, out, used_a, used_b = iou_matrix(before, after), [], set(), set()
    for flat in np.argsort(-m, axis=None, kind="stable"):
        i, j = divmod(int(flat), max(1, len(after)))
        if m[i, j] < min_iou:
            break
        if i not in used_a and j not in used_b:
            used_a.add(i)
            used_b.add(j)
            out.append((i, j))
    return sorted(out)


def lerp(a: Box, b: Box, f: float) -> Box:
    return Box(*(float(x + (y - x) * f) for x, y in zip(
        (a.x1, a.y1, a.x2, a.y2, a.conf), (b.x1, b.y1, b.x2, b.y2, b.conf), strict=True)))  # fmt: skip


def between(before: list[Box], after: list[Box], f: float, min_iou: float) -> list[Box]:
    """The boxes at fraction `f` (0 < f < 1) of the way from one model frame to the next: a paired box moved
    linearly; a box of one side only held over that side's nearer half."""
    ps = pairs(before, after, min_iou)
    out = [lerp(before[i], after[j], f) for i, j in ps]
    if f < 0.5:
        return out + [b for i, b in enumerate(before) if i not in {p[0] for p in ps}]
    return out + [b for j, b in enumerate(after) if j not in {p[1] for p in ps}]
