"""Appearance descriptors for player re-identification (SPEC §5.4).

A descriptor is a pair of colour histograms of the shirt (torso) and shorts regions of a person box, computed on
the video frame during detection and carried in `FrameDetections.appearance` (aligned with `persons`). The tracker
only ever sees the vectors, so the simulator / test seam works without images (appearance = None).

Histogram per region: hue x saturation bins over chromatic pixels plus a value histogram over achromatic pixels
(white, grey, black shirts have no reliable hue). Each region is L1-normalised and weighted by its share, so the
Hellinger distance between two descriptors is in [0, 1]. All parameters come from the `appearance:` config section.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from ..types import Box


@dataclass(frozen=True)
class AppearanceParams:
    regions: tuple[tuple[float, float], ...] = ((0.18, 0.48), (0.48, 0.66))
    region_weights: tuple[float, ...] = (0.7, 0.3)
    width_frac: float = 0.5
    h_bins: int = 8
    s_bins: int = 3
    v_bins: int = 6
    sat_min: int = 60
    val_min: int = 40
    min_region_px: int = 24
    max_occlusion: float = 0.25

    @classmethod
    def from_config(cls, section: Mapping | None) -> AppearanceParams:
        if section is None:
            return cls()
        return cls(
            regions=tuple((float(a), float(b)) for a, b in section["regions"]),
            region_weights=tuple(float(w) for w in section["region_weights"]),
            width_frac=float(section["width_frac"]),
            h_bins=int(section["h_bins"]),
            s_bins=int(section["s_bins"]),
            v_bins=int(section["v_bins"]),
            sat_min=int(section["sat_min"]),
            val_min=int(section["val_min"]),
            min_region_px=int(section["min_region_px"]),
            max_occlusion=float(section["max_occlusion"]),
        )

    @property
    def region_dim(self) -> int:
        return self.h_bins * self.s_bins + self.v_bins

    @property
    def dim(self) -> int:
        return self.region_dim * len(self.regions)


DEFAULT = AppearanceParams()
DIM = DEFAULT.dim  # descriptor length with the default parameters


def _region_hist(hsv: np.ndarray, prm: AppearanceParams) -> np.ndarray | None:
    """Chromatic H x S histogram + achromatic V histogram of an HSV patch, L1-normalised (None if too small)."""
    px = hsv.reshape(-1, 3).astype(np.int32)
    if len(px) < prm.min_region_px:
        return None
    h, s, v = px[:, 0], px[:, 1], px[:, 2]
    chrom = (s >= prm.sat_min) & (v >= prm.val_min)
    hist = np.zeros(prm.region_dim)
    hb = np.minimum(h[chrom] * prm.h_bins // 180, prm.h_bins - 1)
    sb = np.minimum((s[chrom] - prm.sat_min) * prm.s_bins // (256 - prm.sat_min), prm.s_bins - 1)
    np.add.at(hist, hb * prm.s_bins + sb, 1.0)
    vb = np.minimum(v[~chrom] * prm.v_bins // 256, prm.v_bins - 1)
    np.add.at(hist, prm.h_bins * prm.s_bins + vb, 1.0)
    total = hist.sum()
    return hist / total if total > 0 else None


def occluded_fraction(box: Box, others: Sequence[Box], prm: AppearanceParams = DEFAULT) -> float:
    """Fraction of `box`'s torso area covered by boxes standing in front of it (foot point lower in the image)."""
    t0, t1 = prm.regions[0]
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


def person_descriptor(image_bgr: np.ndarray, box: Box, prm: AppearanceParams = DEFAULT) -> np.ndarray | None:
    """Descriptor (prm.dim,) of one person box on a BGR frame, or None if the box is too small.

    Only the box's torso/shorts strip is converted to HSV (cheap: no full-frame conversion per frame)."""
    import cv2

    hgt, wid = image_bgr.shape[:2]
    cx = 0.5 * (box.x1 + box.x2)
    half = 0.5 * prm.width_frac * box.width
    xa, xb = int(max(0, round(cx - half))), int(min(wid, round(cx + half)))
    top = int(max(0, round(box.y1 + prm.regions[0][0] * box.height)))
    bottom = int(min(hgt, round(box.y1 + prm.regions[-1][1] * box.height)))
    if xb <= xa or bottom <= top:
        return None
    hsv = cv2.cvtColor(np.ascontiguousarray(image_bgr[top:bottom, xa:xb]), cv2.COLOR_BGR2HSV)
    parts = []
    for (a, b), weight in zip(prm.regions, prm.region_weights, strict=True):
        ya = int(max(0, round(box.y1 + a * box.height))) - top
        yb = int(min(hgt, round(box.y1 + b * box.height))) - top
        if yb <= ya:
            return None
        hist = _region_hist(hsv[ya:yb], prm)
        if hist is None:
            return None
        parts.append(weight * hist)
    return np.concatenate(parts)


def frame_descriptors(
    image_bgr: np.ndarray, boxes: Sequence[Box], max_occlusion: float | None = None, prm: AppearanceParams = DEFAULT
) -> list[np.ndarray | None]:
    """Descriptors for all person boxes of one frame; None for boxes whose torso is occluded by a nearer person."""
    limit = prm.max_occlusion if max_occlusion is None else float(max_occlusion)
    out: list[np.ndarray | None] = []
    for b in boxes:
        if occluded_fraction(b, boxes, prm) > limit:
            out.append(None)
        else:
            out.append(person_descriptor(image_bgr, b, prm))
    return out


def sanitize(desc) -> np.ndarray | None:
    """A usable descriptor (finite, non-negative, non-empty) or None."""
    if desc is None:
        return None
    a = np.asarray(desc, dtype=float)
    if a.ndim != 1 or not a.size or not np.isfinite(a).all() or (a < 0).any() or a.sum() <= 0:
        return None
    return a


def hellinger(a: np.ndarray, b: np.ndarray) -> float:
    """Hellinger distance between two non-negative descriptors of equal mass (0 identical, 1 disjoint)."""
    bc = float(np.sum(np.sqrt(np.maximum(a, 0.0) * np.maximum(b, 0.0))))
    return float(np.sqrt(max(0.0, 1.0 - bc)))
