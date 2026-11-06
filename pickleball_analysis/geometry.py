"""Court geometry in the world frame of SPEC §3 (metres, camera end = near end, Z up)."""

from __future__ import annotations

from typing import Literal

import numpy as np

COURT_WIDTH_M = 6.096  # 20 ft, X axis
COURT_LENGTH_M = 13.4112  # 44 ft, Y axis
NET_Y_M = 6.7056
NVZ_DEPTH_M = 2.1336  # 7 ft
NVZ_NEAR_Y_M = NET_Y_M - NVZ_DEPTH_M  # 4.572
NVZ_FAR_Y_M = NET_Y_M + NVZ_DEPTH_M  # 8.8392
CENTER_X_M = COURT_WIDTH_M / 2.0  # 3.048
LINE_WIDTH_M = 0.0508
NET_HEIGHT_SIDELINE_M = 0.9144  # 36 in
NET_HEIGHT_CENTER_M = 0.8636  # 34 in
BALL_DIAMETER_M = 0.0737
TRANSITION_MAX_M = 5.0  # default; config zones.transition_max_m

COURT_KEYPOINT_NAMES: tuple[str, ...] = (
    "outer_tl",
    "outer_tr",
    "outer_br",
    "outer_bl",
    "nvz_left_top",
    "nvz_right_top",
    "nvz_left_bottom",
    "nvz_right_bottom",
    "center_top",
    "center_top_nvz",
    "center_bottom_nvz",
    "center_bottom",
    "net_left",
    "net_right",
)

# (14, 3) world X, Y, Z for each court keypoint, order = COURT_KEYPOINT_NAMES (SPEC §3 table).
COURT_KEYPOINTS_WORLD: np.ndarray = np.array(
    [
        [0.0, COURT_LENGTH_M, 0.0],
        [COURT_WIDTH_M, COURT_LENGTH_M, 0.0],
        [COURT_WIDTH_M, 0.0, 0.0],
        [0.0, 0.0, 0.0],
        [0.0, NVZ_FAR_Y_M, 0.0],
        [COURT_WIDTH_M, NVZ_FAR_Y_M, 0.0],
        [0.0, NVZ_NEAR_Y_M, 0.0],
        [COURT_WIDTH_M, NVZ_NEAR_Y_M, 0.0],
        [CENTER_X_M, COURT_LENGTH_M, 0.0],
        [CENTER_X_M, NVZ_FAR_Y_M, 0.0],
        [CENTER_X_M, NVZ_NEAR_Y_M, 0.0],
        [CENTER_X_M, 0.0, 0.0],
        [0.0, NET_Y_M, 0.0],
        [COURT_WIDTH_M, NET_Y_M, 0.0],
    ],
    dtype=np.float64,
)
COURT_KEYPOINTS_WORLD.setflags(write=False)

# Line segments between keypoint indices (for drawing).
COURT_LINES: tuple[tuple[int, int], ...] = (
    (0, 1),
    (1, 2),
    (2, 3),
    (3, 0),
    (4, 5),
    (6, 7),
    (8, 9),
    (10, 11),
    (12, 13),
)

NET_POST_OFFSET_M = 0.3048  # posts 12 in outside each sideline

# Named world points for manual calibration (`pba calibrate`): the 14 court keypoints (SPEC §3 names) plus
# non-planar net points, which make focal/pose well conditioned for low cameras.
CALIB_POINTS_WORLD: dict[str, tuple[float, float, float]] = {
    **{name: tuple(float(v) for v in COURT_KEYPOINTS_WORLD[i]) for i, name in enumerate(COURT_KEYPOINT_NAMES)},
    "net_top_left": (0.0, NET_Y_M, NET_HEIGHT_SIDELINE_M),
    "net_top_right": (COURT_WIDTH_M, NET_Y_M, NET_HEIGHT_SIDELINE_M),
    "net_top_center": (CENTER_X_M, NET_Y_M, NET_HEIGHT_CENTER_M),
    "post_top_left": (-NET_POST_OFFSET_M, NET_Y_M, NET_HEIGHT_SIDELINE_M),
    "post_top_right": (COURT_WIDTH_M + NET_POST_OFFSET_M, NET_Y_M, NET_HEIGHT_SIDELINE_M),
    "post_base_left": (-NET_POST_OFFSET_M, NET_Y_M, 0.0),
    "post_base_right": (COURT_WIDTH_M + NET_POST_OFFSET_M, NET_Y_M, 0.0),
}

Side = Literal["near", "far"]
Zone = Literal["nvz", "transition", "back"]


def net_height_at(x: float) -> float:
    """Net height (m) at court position x (RULES_DIGEST §1 sag model; 0.9144 m at sidelines, 0.8636 m at centre)."""
    u = (float(x) - CENTER_X_M) / CENTER_X_M
    return NET_HEIGHT_CENTER_M + (NET_HEIGHT_SIDELINE_M - NET_HEIGHT_CENTER_M) * u * u


def distance_from_net(y: float | np.ndarray) -> float | np.ndarray:
    """|Y - net| in metres (vectorised for arrays)."""
    if isinstance(y, np.ndarray):
        return np.abs(y.astype(float) - NET_Y_M)
    return abs(float(y) - NET_Y_M)


def side_of(y: float) -> Side:
    """Near side (camera end) is Y < net."""
    return "near" if float(y) < NET_Y_M else "far"


def zone_of(y: float, transition_max_m: float = TRANSITION_MAX_M) -> Zone:
    d = abs(float(y) - NET_Y_M)
    if d <= NVZ_DEPTH_M:
        return "nvz"
    if d <= transition_max_m:
        return "transition"
    return "back"


def in_nvz(x: float, y: float) -> bool:
    """Inside the 2-D non-volley zone (lines belong to the NVZ)."""
    return 0.0 <= float(x) <= COURT_WIDTH_M and abs(float(y) - NET_Y_M) <= NVZ_DEPTH_M


def is_at_line(y: float, at_line_max_m: float = 0.6) -> bool:
    """Feet within `at_line_max_m` behind the own NVZ line and not inside the NVZ (SPEC §3)."""
    d = abs(float(y) - NET_Y_M)
    return NVZ_DEPTH_M < d <= NVZ_DEPTH_M + at_line_max_m


def in_court(x: float, y: float, margin_side_m: float = 0.0, margin_back_m: float = 0.0) -> bool:
    """Point inside the court rectangle expanded by side/back margins (no clipping, ever)."""
    return (
        -margin_side_m <= float(x) <= COURT_WIDTH_M + margin_side_m
        and -margin_back_m <= float(y) <= COURT_LENGTH_M + margin_back_m
    )


def in_court_mask(xy: np.ndarray, margin_side_m: float = 0.0, margin_back_m: float = 0.0) -> np.ndarray:
    xy = np.asarray(xy, dtype=float).reshape(-1, 2)
    ok_x = (xy[:, 0] >= -margin_side_m) & (xy[:, 0] <= COURT_WIDTH_M + margin_side_m)
    ok_y = (xy[:, 1] >= -margin_back_m) & (xy[:, 1] <= COURT_LENGTH_M + margin_back_m)
    return ok_x & ok_y & np.isfinite(xy).all(axis=1)


def half_center(side: Side) -> tuple[float, float]:
    """Centre of a team's own half (for recovery metrics)."""
    return (CENTER_X_M, NET_Y_M / 2.0) if side == "near" else (CENTER_X_M, NET_Y_M + NET_Y_M / 2.0)
