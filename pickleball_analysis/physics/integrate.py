"""Compiled DOP853 stepping/dense evaluation for the six-state gravity/drag ODE.

Uses SciPy's DOP853 tableau and its error controller, with the existing numerical
tolerances. Compiling the repeated small-array operations avoids Python callbacks.
"""

import numpy as np
from numba import njit
from scipy.integrate._ivp import dop853_coefficients as coefficients

A, B, E3, E5, D = coefficients.A, coefficients.B, coefficients.E3, coefficients.E5, coefficients.D


@njit(cache=True)
def _derivative(state: np.ndarray, drag: float) -> np.ndarray:
    velocity = state[3:6]
    result = np.empty(len(state))
    result[:3] = velocity
    result[3:6] = -drag * np.linalg.norm(velocity) * velocity
    result[5] -= 9.81
    # Optional 6 x 6 variational state supplies the optimizer Jacobian in one solve.
    if len(state) > 6:
        sensitivity = state[6:].reshape(6, 6)
        speed = np.linalg.norm(velocity)
        acceleration = -drag * (speed * np.eye(3) + np.outer(velocity, velocity) / max(speed, np.finfo(np.float64).eps))
        result[6:24] = sensitivity[3:].flatten()
        result[24:] = (acceleration @ sensitivity[3:]).flatten()
    return result


@njit(cache=True)
def trajectory(state: np.ndarray, times: np.ndarray, drag: float) -> np.ndarray:
    result = np.empty((len(times), len(state)))
    result[:] = state
    for direction in (-1.0, 1.0):
        end = np.max(times * direction) if len(times) else 0.0
        if end <= 0:
            continue
        t, y = 0.0, state.copy()
        f = _derivative(y, drag)
        scale = 1e-8 + np.abs(y) * 1e-6
        d0, d1 = np.linalg.norm(y[:6] / scale[:6]) / np.sqrt(6.0), np.linalg.norm(f[:6] / scale[:6]) / np.sqrt(6.0)
        h0 = min(1e-6 if min(d0, d1) < 1e-5 else 0.01 * d0 / d1, end)
        d2 = np.linalg.norm((_derivative(y + direction * h0 * f, drag)[:6] - f[:6]) / scale[:6]) / (h0 * np.sqrt(6.0))
        h1 = max(1e-6, h0 * 1e-3) if max(d1, d2) <= 1e-15 else (0.01 / max(d1, d2)) ** (1 / 8)
        step = min(100 * h0, h1, end)
        k = np.empty((16, len(state)))
        while direction * t < end:
            rejected = False
            while True:
                if step < 10 * abs(np.nextafter(t, direction * np.inf) - t):
                    return np.full((len(times), len(state)), np.nan)
                h = min(step, end - direction * t) * direction
                k[0] = f
                for s in range(1, 12):
                    k[s] = _derivative(y + h * (A[s, :s] @ k[:s]), drag)
                next_y = y + h * (B @ k[:12])
                k[12] = _derivative(next_y, drag)
                scale = 1e-8 + np.maximum(np.abs(y), np.abs(next_y)) * 1e-6
                err5, err3 = (E5 @ k[:13]) / scale, (E3 @ k[:13]) / scale
                e5, e3 = err5[:6] @ err5[:6], err3[:6] @ err3[:6]
                error = abs(h) * e5 / np.sqrt((e5 + 0.01 * e3) * 6) if e5 + e3 > 0 else 0.0
                if error < 1:
                    factor = min(10.0, 0.9 * error ** (-1 / 8)) if error > 0 else 10.0
                    step = abs(h) * min(1.0 if rejected else 10.0, factor)
                    break
                step = abs(h) * max(0.2, 0.9 * error ** (-1 / 8))
                rejected = True
            for s in range(13, 16):
                k[s] = _derivative(y + h * (A[s, :s] @ k[:s]), drag)
            dense = np.empty((7, len(state)))
            dense[0] = next_y - y
            dense[1] = h * f - dense[0]
            dense[2] = 2 * dense[0] - h * (k[12] + f)
            dense[3:] = h * (D @ k)
            for i in range(len(times)):
                if direction * t < direction * times[i] <= direction * (t + h):
                    x = (times[i] - t) / h
                    value = np.zeros(len(state))
                    for j in range(7):
                        value = (value + dense[6 - j]) * (x if j % 2 == 0 else 1 - x)
                    result[i] = value + y
            t, y, f = t + h, next_y, k[12].copy()
    return result
