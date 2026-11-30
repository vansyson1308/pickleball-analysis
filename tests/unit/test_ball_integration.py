"""The compiled numerical kernel retains the reference ODE and dense-output accuracy."""

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from pickleball_analysis.physics.ball3d import _residual, trajectory


@pytest.mark.parametrize("drag", [0.0, 0.012, 0.1])
@pytest.mark.parametrize("velocity", [[0.0, 0.0, 0.0], [2.0, 8.0, 5.0], [-12.0, -20.0, -3.0]])
def test_compiled_trajectory_agrees_with_reference_dop853(drag, velocity):
    state = np.r_[[2.0, 3.0, 1.0], velocity]
    times = np.array([0.7, -0.15, 0.0, 0.03, 1.1, 0.7, -0.07])

    def derivative(t, state):
        v = state[3:]
        return np.r_[v, [0.0, 0.0, -9.81] - drag * np.linalg.norm(v) * v]

    expected = np.tile(state, (len(times), 1))
    for sign in [-1, 1]:
        mask = times * sign > 0
        end = times[mask].min() if sign < 0 else times[mask].max()
        reference = solve_ivp(derivative, (0, end), state, method="DOP853", rtol=1e-6, atol=1e-8, dense_output=True)
        expected[mask] = reference.sol(times[mask]).T
    times.setflags(write=False)
    state.setflags(write=False)
    np.testing.assert_allclose(trajectory(state, times, drag), expected, rtol=2e-8, atol=2e-8)
    assert trajectory(state, np.array([], dtype=float), drag).shape == (0, 6)


@pytest.mark.parametrize("radial", [0.0, -0.07])
@pytest.mark.parametrize("common_weight", [3.0, 0.25])
def test_integrated_sensitivities_match_independent_central_differences(radial, common_weight):
    state = np.array([2.0, 3.0, 1.0, 2.0, 8.0, 5.0])
    times = np.array([-0.1, 0.0, 0.15, 0.35, 0.6, 0.7])
    arguments = (
        times,
        np.zeros((5, 2)),
        (np.eye(3), np.array([0.0, 0.0, 10.0]), np.array([640.0, 360.0]), 1000.0, radial),
        0.012,
        np.array([[3.0, 5.0, 0.0]]),
        np.array([50.0]),
        np.full(5, 0.08),
        (3.0, common_weight),
    )
    residual, jacobian = _residual(state, *arguments)
    numeric = np.empty_like(jacobian)
    for i in range(6):
        step = np.zeros(6)
        step[i] = 1e-4
        plus, _ = _residual(state + step, *arguments)
        minus, _ = _residual(state - step, *arguments)
        numeric[:, i] = (plus - minus) / (2 * step[i])
    assert residual.shape == (18,)
    np.testing.assert_allclose(jacobian, numeric, rtol=2e-5, atol=2e-5)
