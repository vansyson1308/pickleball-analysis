"""Monocular ballistic reconstruction with gravity and quadratic aerodynamic drag."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

from ..calib.camera import Camera
from ..config import Config

GRAVITY = np.array([0.0, 0.0, -9.81])


def _integrate(state: np.ndarray, end: float, drag: float):
    def derivative(t, value):
        velocity = value[3:]
        return np.r_[velocity, GRAVITY - drag * np.linalg.norm(velocity) * velocity]

    return solve_ivp(derivative, (0.0, end), state, method="DOP853", rtol=1e-6, atol=1e-8, dense_output=True).sol


def trajectory(state: np.ndarray, times: np.ndarray, drag: float) -> np.ndarray:
    """Integrate position and velocity at arbitrary times relative to the initial state."""
    times = np.asarray(times, dtype=float)
    if not len(times):
        return np.empty((0, 6))

    result = np.tile(state, (len(times), 1))
    for positive in (False, True):
        use = times > 0 if positive else times < 0
        if not use.any():
            continue
        end = times[use].max() if positive else times[use].min()
        result[use] = _integrate(state, end, drag)(times[use]).T
    return result


@dataclass
class Flight:
    t0: float
    t1: float
    state: np.ndarray
    camera: Camera
    drag: float
    residual_px: np.ndarray
    covariance: np.ndarray
    padding_s: float
    solutions: tuple = field(init=False, repr=False)

    def __post_init__(self):
        self.solutions = (
            _integrate(self.state, -self.padding_s, self.drag),
            _integrate(self.state, self.t1 - self.t0 + self.padding_s, self.drag),
        )

    def at(self, times: np.ndarray) -> np.ndarray:
        dt = np.asarray(times) - self.t0
        result = np.tile(self.state, (len(dt), 1))
        for positive in (False, True):
            use = dt > 0 if positive else dt < 0
            if use.any():
                result[use] = self.solutions[int(positive)](dt[use]).T
        outside = (dt < -self.padding_s) | (dt > self.t1 - self.t0 + self.padding_s)
        result[outside] = trajectory(self.state, dt[outside], self.drag)
        return result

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
    design = np.concatenate([projectors, projectors * dt[:, None, None]], axis=2).reshape(-1, 6)
    target = np.einsum("nij,nj->ni", projectors, origin - GRAVITY * dt[:, None] ** 2 / 2).ravel()
    anchor_times = np.array([t for t, xyz in anchors], float)
    anchor_xyz = np.array([xyz for t, xyz in anchors], float).reshape(-1, 3)
    if len(anchors):
        anchor_dt = anchor_times - times[0]
        design = np.r_[
            design,
            np.concatenate(
                [np.tile(np.eye(3), (len(anchors), 1, 1)), np.eye(3)[None] * anchor_dt[:, None, None]], axis=2
            ).reshape(-1, 6),
        ]
        target = np.r_[target, (anchor_xyz - GRAVITY * anchor_dt[:, None] ** 2 / 2).ravel()]
    initial = np.linalg.lstsq(design, target, rcond=None)[0]
    if size_model is not None:
        depths = camera.focal * size_model[0] / sizes
        points = origin + rays * (depths / (rays @ camera.R[2]))[:, None]
        initial = np.linalg.lstsq(np.c_[np.ones(len(dt)), dt], points - GRAVITY * dt[:, None] ** 2 / 2, rcond=None)[
            0
        ].ravel()
    diagonal = np.hypot(*camera.image_size)
    noise = cfg.hits.noise_diag * diagonal

    def residual(state):
        points = trajectory(state, np.r_[dt, anchor_times - times[0]], cfg.ball.drag_k)[:, :3]
        pc = points[: len(dt)] @ camera.R.T + camera.t
        depth = np.maximum(pc[:, 2], np.finfo(float).eps)
        xy = pc[:, :2] / depth[:, None]
        xy *= 1 + camera.k1 * np.sum(xy**2, axis=1, keepdims=True)
        errors = ((xy * camera.focal + camera.K[:2, 2]) - uv).ravel()
        if len(anchors):
            scale = camera.focal / np.maximum((anchor_xyz @ camera.R.T + camera.t)[:, 2], 1)
            errors = np.r_[errors, ((points[len(dt) : len(dt) + len(anchors)] - anchor_xyz) * scale[:, None]).ravel()]
        if size_model is not None:
            diameter, scatter = size_model
            relative_noise = max(scatter / diameter, noise / np.median(sizes))
            errors = np.r_[errors, np.log(depth * sizes / (camera.focal * diameter)) / relative_noise * noise]
        return errors

    if np.any((trajectory(initial, dt, 0)[:, :3] @ camera.R.T + camera.t)[:, 2] <= 0):
        return None
    speed = cfg.ball.max_fit_speed_mps
    initial[3:] = np.clip(initial[3:], -speed, speed)
    bounds = (np.r_[np.full(3, -np.inf), np.full(3, -speed)], np.r_[np.full(3, np.inf), np.full(3, speed)])
    solution = least_squares(
        residual, initial, bounds=bounds, loss="soft_l1", f_scale=noise, max_nfev=50, x_scale="jac"
    )
    states = trajectory(solution.x, dt, cfg.ball.drag_k)
    error = np.linalg.norm(camera.project(states[:, :3]) - uv, axis=1)
    if not np.isfinite(error).all():
        return None
    variance = max(noise**2, float(np.median(error**2)))
    covariance = np.linalg.pinv(solution.jac.T @ solution.jac) * variance
    return Flight(
        float(times[0]), float(times[-1]), solution.x, camera, cfg.ball.drag_k, error, covariance, cfg.hits.fit_window_s
    )
