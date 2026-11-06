"""Court geometry for the QC simulator (independent of pickleball_analysis).

World frame exactly as docs/SPEC.md §3: origin at the near-left outer corner (as seen from the
camera behind the NEAR baseline), X across 0..6.096, Y along 0..13.4112, Z up, net plane
Y = 6.7056.
"""

from __future__ import annotations

import numpy as np

COURT_W = 6.096
COURT_L = 13.4112
NET_Y = 6.7056
NVZ_DEPTH = 2.1336
NVZ_NEAR_Y = NET_Y - NVZ_DEPTH  # 4.572
NVZ_FAR_Y = NET_Y + NVZ_DEPTH  # 8.8392
CENTER_X = COURT_W / 2.0  # 3.048
NET_H_SIDE = 0.9144
NET_H_CENTER = 0.8636
AT_LINE_MAX_M = 0.6  # SPEC kitchen.at_line_max_m default
TRANSITION_MAX = 5.0  # SPEC zones: transition 2.1336..5.0 from the net
BALL_DIAM = 0.074
BALL_R = BALL_DIAM / 2.0
LINE_W = 0.0508

KP_NAMES = [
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
]

# SPEC §3 table, idx order fixed.
COURT_KPS_WORLD = np.array(
    [
        [0.0, COURT_L, 0.0],
        [COURT_W, COURT_L, 0.0],
        [COURT_W, 0.0, 0.0],
        [0.0, 0.0, 0.0],
        [0.0, NVZ_FAR_Y, 0.0],
        [COURT_W, NVZ_FAR_Y, 0.0],
        [0.0, NVZ_NEAR_Y, 0.0],
        [COURT_W, NVZ_NEAR_Y, 0.0],
        [CENTER_X, COURT_L, 0.0],
        [CENTER_X, NVZ_FAR_Y, 0.0],
        [CENTER_X, NVZ_NEAR_Y, 0.0],
        [CENTER_X, 0.0, 0.0],
        [0.0, NET_Y, 0.0],
        [COURT_W, NET_Y, 0.0],
    ],
    dtype=float,
)

# Label permutations for mirrored / flipped keypoint sets (AC-1.2).
# "lr": the detector swapped left/right (reflection X -> W - X).
# "tb": the detector swapped top/bottom = far/near (reflection Y -> L - Y).
# "both": 180 deg rotation of the labelling (proper rotation; resolved by "camera end = near end").
_LR = [1, 0, 3, 2, 5, 4, 7, 6, 8, 9, 10, 11, 13, 12]
_TB = [3, 2, 1, 0, 6, 7, 4, 5, 11, 10, 9, 8, 12, 13]
MIRROR_PERMS = {
    "lr": np.array(_LR),
    "tb": np.array(_TB),
    "both": np.array(_TB)[np.array(_LR)],
}


def net_height(x):
    """Net height (m) at court X; sag model from RULES_DIGEST §1 (clamped to the court width)."""
    x = np.clip(np.asarray(x, dtype=float), 0.0, COURT_W)
    return NET_H_CENTER + 0.0508 * ((x - CENTER_X) / CENTER_X) ** 2


def dist_from_net(y):
    return np.abs(np.asarray(y, dtype=float) - NET_Y)


def side_of(y) -> str:
    """'near' if y < net else 'far'."""
    return "near" if float(y) < NET_Y else "far"


def zone_of(y) -> str:
    d = float(dist_from_net(y))
    if d <= NVZ_DEPTH:
        return "nvz"
    if d <= TRANSITION_MAX:
        return "transition"
    return "back"


def at_line(y) -> np.ndarray:
    """SPEC §3: feet within at_line_max_m behind the NVZ line and not inside the NVZ."""
    d = dist_from_net(y)
    return (d > NVZ_DEPTH) & (d <= NVZ_DEPTH + AT_LINE_MAX_M)


def in_court(x, y, margin: float = 0.0) -> bool:
    """Point inside the court rectangle shrunk by `margin` (lines are in)."""
    return (margin <= x <= COURT_W - margin) and (margin <= y <= COURT_L - margin)


def in_nvz_of(side: str, x, y) -> bool:
    if not (0.0 <= x <= COURT_W):
        return False
    if side == "near":
        return NVZ_NEAR_Y <= y <= NET_Y
    return NET_Y <= y <= NVZ_FAR_Y


def landing_zone(x, y, hitter_side: str) -> str:
    """Zone label for a landing point relative to the hitter: 'out', 'own_side', 'nvz', 'transition', 'back'."""
    if not (np.isfinite(x) and np.isfinite(y)):
        return "none"
    if not in_court(x, y):
        return "out"
    if side_of(y) == hitter_side:
        return "own_side"
    return zone_of(y)


def service_box(receiving_side: str, receiver_court: str):
    """(xmin, xmax, ymin, ymax) of the service court ('right'/'left' as seen by the receiving team).

    Near team faces +Y, its right is +X. Far team faces -Y, its right is -X.
    """
    if receiving_side == "near":
        ymin, ymax = 0.0, NVZ_NEAR_Y
        right = receiver_court == "right"
        xmin, xmax = (CENTER_X, COURT_W) if right else (0.0, CENTER_X)
    else:
        ymin, ymax = NVZ_FAR_Y, COURT_L
        right = receiver_court == "right"
        xmin, xmax = (0.0, CENTER_X) if right else (CENTER_X, COURT_W)
    return xmin, xmax, ymin, ymax


def court_side_x(side: str, court: str, frac: float = 0.5) -> float:
    """X coordinate of a lateral position: `frac` 0..1 across the half (0 = centreline, 1 = sideline)."""
    if (side == "near") == (court == "right"):
        return CENTER_X + frac * CENTER_X
    return CENTER_X - frac * CENTER_X


def facing(side: str) -> np.ndarray:
    """Unit ground vector a player on `side` faces (towards the net)."""
    return np.array([0.0, 1.0]) if side == "near" else np.array([0.0, -1.0])


def baseline_y(side: str) -> float:
    return 0.0 if side == "near" else COURT_L


def toward_net(side: str) -> float:
    """+1 if moving towards the net is +Y for this side, else -1."""
    return 1.0 if side == "near" else -1.0


def y_at_dist(side: str, d: float) -> float:
    """Y of a point at distance d from the net on `side`."""
    return NET_Y - d if side == "near" else NET_Y + d
