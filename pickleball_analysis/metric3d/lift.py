"""WildTrack3D (arXiv:2612.12963) §2.4 — depth-anchored metric 3-D centre.

Eq. 4:   log z_t = log z̄_t + δ_t,    c_t = z_t K_t⁻¹ [u_t, v_t, 1]ᵀ

z̄_t is the median metric depth inside the object's mask eroded by one pixel, δ_t a small log-depth correction
(the paper's network predicts it; here it is an input, default 0 = the visible surface), (u_t, v_t) the projected
centre. The paper's depth comes from LingBot-Depth (not released); ``plane_depth`` gives the metric depth of a
calibrated ground plane instead, exact for points on that plane (feet, ball bounces, court lines).
"""

from __future__ import annotations

import numpy as np


def erode_mask(mask: np.ndarray, iterations: int = 1) -> np.ndarray:
    """4-neighbour binary erosion (pure numpy)."""
    m = np.asarray(mask, bool)
    for _ in range(iterations):
        p = np.pad(m, 1, constant_values=False)
        m = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return m


def unproject(K: np.ndarray, uv, z) -> np.ndarray:
    """z · K⁻¹ [u, v, 1]ᵀ for (..., 2) pixels and (...) depths → (..., 3) camera-frame points."""
    uv = np.asarray(uv, float)
    h = np.concatenate([uv, np.ones((*uv.shape[:-1], 1))], axis=-1)
    return (h @ np.linalg.inv(K).T) * np.asarray(z, float)[..., None]


def depth_anchor_center(
    depth: np.ndarray, mask: np.ndarray, K: np.ndarray, uv, delta: float = 0.0, erode: int = 1
) -> tuple[np.ndarray, float] | None:
    """Eq. 4. Returns (centre in camera frame (3,), z) or None when the eroded mask has no valid depth."""
    m = erode_mask(mask, erode) if erode else np.asarray(mask, bool)
    d = np.asarray(depth, float)[m]
    d = d[np.isfinite(d) & (d > 0)]
    if not len(d):
        return None
    z = float(np.exp(np.log(np.median(d)) + delta))
    return unproject(K, np.asarray(uv, float), z), z


def plane_depth(K: np.ndarray, R: np.ndarray, t: np.ndarray, uv, normal=(0.0, 0.0, 1.0), offset: float = 0.0):
    """Metric camera-frame depth z of the pixel rays hitting the world plane n·X = offset (camera: x_c = R X + t).
    Rays parallel to or pointing away from the plane → nan."""
    uv = np.asarray(uv, float)
    rays = unproject(K, uv, np.ones(uv.shape[:-1]))  # camera frame, z = 1
    n_c = R @ np.asarray(normal, float)  # plane normal in the camera frame
    d_c = offset + n_c @ t  # n_c · x_c = n·X + n_c·t
    den = rays @ n_c
    with np.errstate(divide="ignore", invalid="ignore"):
        z = d_c / den
    return np.where((np.abs(den) > 1e-12) & (z > 0), z, np.nan)
