"""Upstream defect #9: "interpolation" extrapolated `gap * 0.5` beyond the last point."""

from __future__ import annotations

import numpy as np
import pytest

from pickleball_analysis.track.interp import contiguous_runs, interpolate_gaps


def test_linear_between_known_points() -> None:
    out, interp = interpolate_gaps(
        np.array([0, 4]), np.array([[0.0, 10.0], [4.0, 30.0]]), np.arange(5), max_gap_frames=8
    )
    assert np.allclose(out[:, 0], [0, 1, 2, 3, 4])
    assert np.allclose(out[:, 1], [10, 15, 20, 25, 30])
    assert interp.tolist() == [False, True, True, True, False]


def test_never_extrapolates_past_ends() -> None:
    out, interp = interpolate_gaps(np.array([2, 3]), np.array([[2.0], [3.0]]), np.arange(0, 8), max_gap_frames=8)
    assert np.isnan(out[[0, 1, 4, 5, 6, 7], 0]).all()
    assert np.allclose(out[[2, 3], 0], [2.0, 3.0])
    assert not interp.any()


def test_gap_longer_than_max_not_filled() -> None:
    out, interp = interpolate_gaps(np.array([0, 10]), np.array([[0.0], [10.0]]), np.arange(11), max_gap_frames=8)
    assert np.isnan(out[1:10, 0]).all() and not interp.any()
    out, interp = interpolate_gaps(np.array([0, 9]), np.array([[0.0], [9.0]]), np.arange(10), max_gap_frames=8)
    assert np.allclose(out[:, 0], np.arange(10)) and interp.sum() == 8


def test_strided_query_frames() -> None:
    out, interp = interpolate_gaps(np.array([0, 6]), np.array([[0.0], [6.0]]), np.array([0, 3, 6]), max_gap_frames=8)
    assert np.allclose(out[:, 0], [0, 3, 6]) and interp.tolist() == [False, True, False]


def test_requires_increasing_frames() -> None:
    with pytest.raises(ValueError):
        interpolate_gaps(np.array([3, 1]), np.array([[0.0], [1.0]]), np.arange(4), 8)


def test_contiguous_runs() -> None:
    assert contiguous_runs(np.array([1, 1, 0, 1, 0, 0, 1, 1, 1], bool)) == [(0, 2), (3, 4), (6, 9)]
    assert contiguous_runs(np.array([], bool)) == []
