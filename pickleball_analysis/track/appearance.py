"""Appearance descriptors for player re-identification (SPEC §5.4).

A descriptor is a pair of colour histograms of the shirt (torso) and shorts regions of a person box, computed on
the video frame during detection and carried in `FrameDetections.appearance` (aligned with `persons`). The tracker
only ever sees the vectors, so the simulator / test seam works without images (appearance = None).

Histogram per region: hue x saturation bins over chromatic pixels plus a value histogram over achromatic pixels
(white, grey, black shirts have no reliable hue). Each region is L1-normalised and weighted by its pixel share, so
the Hellinger distance between two descriptors is in [0, 1].
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from ..types import Box

# (top, bottom) fractions of the box height; central fraction of the width
REGIONS: tuple[tuple[float, float], ...] = ((0.18, 0.48), (0.48, 0.66))
REGION_WEIGHTS: tuple[float, ...] = (0.7, 0.3)
WIDTH_FRAC = 0.5
H_BINS, S_BINS, V_BINS = 8, 3, 6
SAT_MIN = 60  # OpenCV S in [0, 255]; below this a pixel is achromatic
MIN_REGION_PX = 24
REGION_DIM = H_BINS * S_BINS + V_BINS
DIM = REGION_DIM * len(REGIONS)


def _region_hist(hsv: np.ndarray) -> np.ndarray | None:
    """Chromatic H x S histogram + achromatic V histogram of an HSV patch, L1-normalised (None if too small)."""
    px = hsv.reshape(-1, 3).astype(np.int32)
    if len(px) < MIN_REGION_PX:
        return None
    h, s, v = px[:, 0], px[:, 1], px[:, 2]
    chrom = (s >= SAT_MIN) & (v >= 40)
    hist = np.zeros(REGION_DIM)
    hb = np.minimum(h[chrom] * H_BINS // 180, H_BINS - 1)
    sb = np.minimum((s[chrom] - SAT_MIN) * S_BINS // (256 - SAT_MIN), S_BINS - 1)
    np.add.at(hist, hb * S_BINS + sb, 1.0)
    vb = np.minimum(v[~chrom] * V_BINS // 256, V_BINS - 1)
    np.add.at(hist, H_BINS * S_BINS + vb, 1.0)
    total = hist.sum()
    return hist / total if total > 0 else None


def occluded_fraction(box: Box, others: Sequence[Box]) -> float:
    """Fraction of `box`'s torso area covered by boxes standing in front of it (foot point lower in the image)."""
    t0, t1 = REGIONS[0]
    y1 = box.y1 + t0 * box.height
    y2 = box.y1 + t1 * box.height
    area = max(box.width * (y2 - y1), 1e-6)
    covered = 0.0
    for o in others:
        if o is box or o.y2 <= box.y2:
            continue
        w = min(box.x2, o.x2) - max(box.x1, o.x1)
        h = min(y2, o.y2) - max(y1, o.y1)
        if w > 0 and h > 0:
            covered = max(covered, w * h / area)
    return float(min(covered, 1.0))


def person_descriptor(image_bgr: np.ndarray, box: Box) -> np.ndarray | None:
    """Descriptor (DIM,) of one person box on a BGR frame, or None if the box is too small.

    Only the box's torso/shorts strip is converted to HSV (cheap: no full-frame conversion per frame)."""
    import cv2

    hgt, wid = image_bgr.shape[:2]
    cx = 0.5 * (box.x1 + box.x2)
    half = 0.5 * WIDTH_FRAC * box.width
    xa, xb = int(max(0, round(cx - half))), int(min(wid, round(cx + half)))
    top = int(max(0, round(box.y1 + REGIONS[0][0] * box.height)))
    bottom = int(min(hgt, round(box.y1 + REGIONS[-1][1] * box.height)))
    if xb <= xa or bottom <= top:
        return None
    hsv = cv2.cvtColor(np.ascontiguousarray(image_bgr[top:bottom, xa:xb]), cv2.COLOR_BGR2HSV)
    parts = []
    for (a, b), weight in zip(REGIONS, REGION_WEIGHTS, strict=True):
        ya = int(max(0, round(box.y1 + a * box.height))) - top
        yb = int(min(hgt, round(box.y1 + b * box.height))) - top
        if yb <= ya:
            return None
        hist = _region_hist(hsv[ya:yb])
        if hist is None:
            return None
        parts.append(weight * hist)
    return np.concatenate(parts)


def frame_descriptors(image_bgr: np.ndarray, boxes: Sequence[Box], max_occlusion: float) -> list[np.ndarray | None]:
    """Descriptors for all person boxes of one frame; None for boxes whose torso is occluded by a nearer person."""
    out: list[np.ndarray | None] = []
    for b in boxes:
        if occluded_fraction(b, boxes) > max_occlusion:
            out.append(None)
        else:
            out.append(person_descriptor(image_bgr, b))
    return out


def hellinger(a: np.ndarray, b: np.ndarray) -> float:
    """Hellinger distance between two non-negative descriptors of equal mass (0 identical, 1 disjoint)."""
    bc = float(np.sum(np.sqrt(np.maximum(a, 0.0) * np.maximum(b, 0.0))))
    return float(np.sqrt(max(0.0, 1.0 - bc)))
