"""Convert Ultralytics results into project types (no torch/ultralytics import needed)."""

from __future__ import annotations

import numpy as np

from ..types import Box

ROLE_ALIASES: dict[str, tuple[str, ...]] = {
    "paddle": ("paddle", "racket"),
    "person": ("person", "player", "human"),
    "ball": ("pickleball", "ball"),
}


def to_numpy(value: object) -> np.ndarray:
    if value is None:
        return np.empty((0,))
    if hasattr(value, "cpu"):
        value = value.cpu()
    if hasattr(value, "numpy"):
        return np.asarray(value.numpy())
    return np.asarray(value)


def class_ids_for_roles(names: dict[int, str] | list[str]) -> dict[str, int | None]:
    """Find the class id of each role by name alias (case-insensitive); exact alias match wins."""
    items = names.items() if isinstance(names, dict) else enumerate(names)
    table = {int(k): str(v).lower() for k, v in items}
    out: dict[str, int | None] = {}
    for role, aliases in ROLE_ALIASES.items():
        exact = [cid for cid, n in table.items() if n in aliases]
        partial = [cid for cid, n in table.items() if any(a in n for a in aliases)]
        out[role] = (exact or partial or [None])[0]
    return out


def boxes_by_class(result: object, class_id: int | None, min_conf: float) -> list[Box]:
    """Boxes of one class with conf >= min_conf, sorted by confidence (desc)."""
    if class_id is None:
        return []
    data = to_numpy(getattr(getattr(result, "boxes", None), "data", None))
    if data.size == 0:
        return []
    data = data.reshape(-1, data.shape[-1])
    boxes = [
        Box(float(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]))
        for r in data
        if len(r) >= 6 and int(r[5]) == int(class_id) and float(r[4]) >= min_conf
    ]
    boxes.sort(key=lambda b: b.conf, reverse=True)
    return boxes


def best_court_keypoints(result: object, n_kps: int = 14, kp_conf: float = 0.3) -> np.ndarray | None:
    """Pick the court instance with most confident keypoints (+ box conf); returns (n_kps, 3) u, v, conf."""
    kps = to_numpy(getattr(getattr(result, "keypoints", None), "data", None))
    if kps.size == 0:
        return None
    if kps.ndim == 2:
        kps = kps[None]
    boxes = to_numpy(getattr(getattr(result, "boxes", None), "data", None))
    boxes = boxes.reshape(-1, boxes.shape[-1]) if boxes.size else np.zeros((0, 6))
    best, best_score = None, -1.0
    for i, inst in enumerate(kps):
        if inst.shape[0] != n_kps:
            continue
        conf = inst[:, 2] if inst.shape[1] >= 3 else np.ones(n_kps)
        box_conf = float(boxes[i, 4]) if i < len(boxes) else 0.0
        score = float(np.sum(conf >= kp_conf)) + 0.9 * box_conf
        if score > best_score:
            best, best_score = i, score
    if best is None:
        return None
    inst = kps[best]
    out = np.zeros((n_kps, 3), dtype=np.float64)
    out[:, :2] = inst[:, :2]
    out[:, 2] = inst[:, 2] if inst.shape[1] >= 3 else 1.0
    return out
