"""The legacy GUI engine (gui/legacy, no tkinter) carries the same upstream fixes as the core."""

from __future__ import annotations

import numpy as np

from pickleball_analysis.gui.legacy.analytics import AnalyticsState
from pickleball_analysis.gui.legacy.court_mapper import CourtMapper
from pickleball_analysis.gui.legacy.tracking import TrajectoryInterpolator


def test_legacy_rally_count_exceeds_one() -> None:  # upstream #4
    state = AnalyticsState(fps=30.0)
    for frame in list(range(0, 60)) + list(range(200, 260)) + list(range(400, 420)):
        state.update_ball((100, 100 + frame % 50), net_y=200.0, frame_index=frame)
    assert state.rally_count == 3


def test_legacy_ball_speed_not_from_ground_projection() -> None:  # upstream #1
    state = AnalyticsState(fps=30.0)
    for frame in range(30):
        state.update_ball((100 + 40 * frame, 100), net_y=200.0, frame_index=frame)
    assert state.ball_speed == 0.0 and state.ball_peak_speed == 0.0


def test_legacy_interpolator_never_extrapolates() -> None:  # upstream #9
    interp = TrajectoryInterpolator(max_gap=8)
    interp.update((0, 0))
    interp.update((10, 0))
    assert interp.update(None) == (None, False)


def test_legacy_projection_rejects_outside_points() -> None:  # upstream #2
    mapper = CourtMapper()
    mapper.last_h = np.eye(3, dtype=np.float32)  # image == minimap template coordinates
    tl, br = mapper.template_points[0], mapper.template_points[2]
    inside = ((tl[0] + br[0]) / 2, (tl[1] + br[1]) / 2)
    assert mapper.project_point(inside) is not None
    far_outside = (br[0] + 50 * mapper.px_per_ft, inside[1])
    assert mapper.project_point(far_outside) is None
    within_margin = (inside[0], br[1] + 5 * mapper.px_per_ft)  # 1.5 m behind the near baseline
    assert mapper.project_point(within_margin) == (round(within_margin[0]), round(within_margin[1]))
