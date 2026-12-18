"""Scale audit from accidental rulers (MAGE, arXiv:2612.17342; docs/METRIC3D.md).

The court calibration fixes the metric scale from the court lines. The players are independent rulers of roughly
known size: each player's standing height, read through the calibrated camera (the box top on the vertical plane
through his tracked foot point, as `technique.body.plane_heights`), should match a human stature. Each player is one
ruler of the MAGE posterior (Eq. 4, lognormal size), RANSAC drops a player that disagrees (≥ 4 players, App. A.1),
and the MAP ratio true / calibrated metres with its posterior std says whether the calibration's scale is plausible.

Our choices (the paper is silent; config `scale_check`): a player's standing height is a high percentile of his box
heights (players crouch most of the time); stature prior lognormal around `stature_m` with `stature_sigma_log`;
measurement noise 0 (many frames per player). Diagnostic only: it changes no table and no KPI.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

from ..config import Config
from ..metric3d import Ruler, estimate_scale
from .camera import Camera


def heights_on_plane(cam: Camera, uv: np.ndarray, foot_xy: np.ndarray) -> np.ndarray:
    """`technique.body.plane_heights` for one pixel per foot point, vectorised: heights (m) of pixels `uv` (n, 2), each
    on the vertical plane through its own foot point `foot_xy` (n, 2) that faces the camera."""
    c, rays = cam.ray(np.asarray(uv, float).reshape(-1, 2))
    n = np.asarray(foot_xy, float) - c[:2]
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    with np.errstate(divide="ignore", invalid="ignore"):
        s = np.einsum("ij,ij->i", n, foot_xy - c[:2]) / np.einsum("ij,ij->i", rays[:, :2], n)
    return np.where(s > 0, c[2] + s * rays[:, 2], np.nan)


def player_heights(players: pd.DataFrame, boxes: pd.DataFrame, at: Callable[[int], Any]) -> pd.DataFrame:
    """(frame, player_id, height_m) of every boxed row seen by a full camera."""
    rows = boxes.merge(players[["frame", "player_id", "x", "y"]], on=["frame", "player_id"]).dropna(subset=["x", "y"])
    rows = rows.sort_values(["frame", "player_id"]).reset_index(drop=True)
    cams = [at(int(f)) for f in rows.frame]
    keys = np.array([id(c) if isinstance(c, Camera) else 0 for c in cams])
    h = np.full(len(rows), np.nan)
    for key in np.unique(keys[keys != 0]):
        i = np.flatnonzero(keys == key)
        uv = np.c_[0.5 * (rows.x1.to_numpy(float)[i] + rows.x2.to_numpy(float)[i]), rows.y1.to_numpy(float)[i]]
        h[i] = heights_on_plane(cams[i[0]], uv, rows[["x", "y"]].to_numpy(float)[i])
    ok = np.isfinite(h) & (h > 0)
    return pd.DataFrame(
        {"frame": rows.frame.to_numpy()[ok], "player_id": rows.player_id.astype(str).to_numpy()[ok], "height_m": h[ok]}
    )


def scale_check(players: pd.DataFrame, boxes: pd.DataFrame, at: Callable[[int], Any], cfg: Config) -> dict | None:
    """The audit block for `metrics["calibration"]["scale_check"]`; None without a full camera or enough frames."""
    sc = cfg.scale_check
    if not len(players) or boxes is None or not len(boxes):
        return None
    heights = player_heights(players, boxes, at)
    rulers, standing = [], {}
    for pid, g in heights.groupby("player_id", sort=True):
        if len(g) < int(sc.min_boxes):
            continue
        h = float(np.percentile(g.height_m.to_numpy(float), float(sc.percentile)))
        standing[pid] = round(h, 3)
        rulers.append(
            Ruler(pid, h, "distribution", (float(sc.stature_m),), float(sc.stature_sigma_log), meas_noise=0.0)
        )
    if not rulers:
        return None
    est = estimate_scale(rulers)
    ratio = float(est.scale)
    consistent = abs(np.log(ratio)) <= max(float(np.log1p(sc.warn_rel)), 2.0 * est.log_std)
    return {
        "method": "player_stature (MAGE, arXiv:2612.17342)",
        "ratio": round(ratio, 4),
        "rel_std": round(est.rel_uncertainty, 4),
        "n_players": est.n_rulers,
        "outliers": est.outliers,
        "standing_height_m": standing,
        "consistent": bool(consistent),
    }
