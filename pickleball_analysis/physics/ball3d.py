"""Monocular ballistic reconstruction with gravity and quadratic aerodynamic drag."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from numba import njit
from scipy.optimize import least_squares

from ..calib.camera import Camera
from ..config import Config
from .integrate import trajectory as trajectory

GRAVITY = np.array([0.0, 0.0, -9.81])


@njit(cache=True)
def _residual(state, clocks, uv, projection, drag, anchors, anchor_scale, sizes, size_weights):
    rotation, translation, center, focal, k1 = projection
    weight, common_weight = size_weights
    values = trajectory(np.concatenate((state, np.eye(6).ravel())), clocks, drag)
    n = len(uv)
    pc = values[:n, :3].copy() @ rotation.T + translation
    depth = np.maximum(pc[:, 2], np.finfo(np.float64).eps)
    xy = pc[:, :2] / depth.reshape(-1, 1)
    radial = 1 + k1 * np.sum(xy**2, axis=1)
    errors = np.empty(n * 2 + len(anchors) * 3 + len(sizes))
    jac = np.empty((len(errors), 6))
    errors[: n * 2] = (xy * radial.reshape(-1, 1) * focal + center - uv).ravel()
    for i in range(n):
        camera_j = rotation @ values[i, 6:].copy().reshape(6, 6)[:3].copy()
        camera_j[2] *= pc[i, 2] > np.finfo(np.float64).eps
        planar = (camera_j[:2] - xy[i].reshape(2, 1) * camera_j[2].reshape(1, 6)) / depth[i]
        jac[2 * i : 2 * i + 2] = focal * (radial[i] * np.eye(2) + 2 * k1 * np.outer(xy[i], xy[i])) @ planar
        if len(sizes):
            jac[-n + i] = weight * camera_j[2] / depth[i]
    if len(anchors):
        errors[n * 2 : n * 2 + len(anchors) * 3] = ((values[n:, :3] - anchors) * anchor_scale.reshape(-1, 1)).ravel()
        for i in range(len(anchors)):
            jac[n * 2 + i * 3 : n * 2 + i * 3 + 3] = values[n + i, 6:].copy().reshape(6, 6)[:3] * anchor_scale[i]
    if len(sizes):
        errors[-n:] = np.log(depth * sizes) * weight
        errors[-n:] += np.mean(errors[-n:]) * (common_weight / weight - 1)
        common = np.sum(jac[-n:], axis=0) / n
        jac[-n:] += common * (common_weight / weight - 1)
    return errors, jac


@dataclass
class Flight:
    t0: float
    t1: float
    state: np.ndarray
    camera: Camera
    drag: float
    residual_px: np.ndarray
    covariance: np.ndarray

    def at(self, times: np.ndarray) -> np.ndarray:
        return trajectory(self.state, np.asarray(times) - self.t0, self.drag)

    def uncertainty(self, t: float, axis: int | None = None) -> float:
        design = np.c_[np.eye(3), np.eye(3) * (t - self.t0)]
        covariance = design @ self.covariance @ design.T
        return float(np.sqrt(max(0, np.trace(covariance) if axis is None else covariance[axis, axis])))


def fit_flight(
    times: np.ndarray, uv: np.ndarray, camera: Camera, cfg: Config, anchors=(), sizes=None, size_model=None
) -> Flight | None:
    """Fit six initial-state components; anchors are observed ground contact points, never airborne projections."""
    times, uv = np.asarray(times, float), np.asarray(uv, float)
    minimum = 2 if len(anchors) else 3 if size_model is not None else 4
    if (
        len(times) < minimum
        or (size_model is not None and (sizes is None or not np.all(np.isfinite(sizes) & (np.asarray(sizes) > 0))))
        or times[-1] <= times[0]
        or (not len(anchors) and times[-1] - times[0] < cfg.hits.separation_s)
    ):
        return None
    dt = times - times[0]
    origin, rays = camera.ray(uv)
    projectors = np.eye(3)[None] - rays[:, :, None] * rays[:, None, :]
    anchor_times = np.array([t for t, xyz in anchors], float)
    anchor_xyz = np.array([xyz for t, xyz in anchors], float).reshape(-1, 3)
    clocks = np.r_[dt, anchor_times - times[0]]
    projectors = np.concatenate((projectors, np.tile(np.eye(3), (len(anchors), 1, 1))))
    targets = np.vstack((np.broadcast_to(origin, (len(times), 3)), anchor_xyz))
    design = np.concatenate([projectors, projectors * clocks[:, None, None]], axis=2).reshape(-1, 6)
    target = np.einsum("nij,nj->ni", projectors, targets - GRAVITY * clocks[:, None] ** 2 / 2).ravel()
    initial = np.linalg.lstsq(design, target, rcond=None)[0]
    if size_model is not None:
        depths = camera.focal * size_model[0] / sizes
        points = origin + rays * (depths / (rays @ camera.R[2]))[:, None]
        initial = np.linalg.lstsq(np.c_[np.ones(len(dt)), dt], points - GRAVITY * dt[:, None] ** 2 / 2, rcond=None)[
            0
        ].ravel()
    diagonal = np.hypot(*camera.image_size)
    noise = cfg.hits.noise_diag * diagonal
    anchor_scale = camera.focal / np.maximum((anchor_xyz @ camera.R.T + camera.t)[:, 2], 1)
    weight = float(np.median(sizes)) if size_model is not None else 0.0
    common_weight = (
        noise / np.hypot(noise / weight, np.sqrt(len(sizes)) * size_model[1] / size_model[0])
        if size_model is not None
        else 0.0
    )
    size_depth = sizes / (camera.focal * size_model[0]) if size_model is not None else np.empty(0)
    arguments = (
        clocks,
        uv,
        (np.ascontiguousarray(camera.R), camera.t, camera.K[:2, 2], camera.focal, camera.k1),
        cfg.ball.drag_k,
        anchor_xyz,
        anchor_scale,
        size_depth,
        (weight, common_weight),
    )
    if np.any((trajectory(initial, dt, 0)[:, :3] @ camera.R.T + camera.t)[:, 2] <= 0):
        return None
    speed = cfg.ball.max_fit_speed_mps
    initial[3:] = np.clip(initial[3:], -speed, speed)
    bounds = (np.r_[np.full(3, -np.inf), np.full(3, -speed)], np.r_[np.full(3, np.inf), np.full(3, speed)])

    @lru_cache(maxsize=1)
    def evaluate(*state):
        return _residual(np.asarray(state), *arguments)

    solution = least_squares(
        lambda state: evaluate(*state)[0].copy(),
        initial,
        jac=lambda state: evaluate(*state)[1].copy(),
        bounds=bounds,
        loss="soft_l1",
        f_scale=noise,
        max_nfev=50,
        x_scale="jac",
    )
    states = trajectory(solution.x, dt, cfg.ball.drag_k)
    error = np.linalg.norm(camera.project(states[:, :3]) - uv, axis=1)
    if not np.isfinite(error).all():
        return None
    variance = max(noise**2, float(np.median(error**2)))
    covariance = np.linalg.pinv(solution.jac.T @ solution.jac) * variance
    return Flight(float(times[0]), float(times[-1]), solution.x, camera, cfg.ball.drag_k, error, covariance)
