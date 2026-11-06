"""QC reference reading of the SPEC §5.7 shot-type rules (numeric defaults).

The SPEC definitions overlap; QC resolves them with this precedence (documented in qc/README.md):
    idx 1 -> serve, idx 2 -> return, then overhead > lob > speedup > reset > dink > drop > drive.
Reset clause "contact_z < 0.5 m in transition/back" is read with the hitter's FEET not "at the line"
(SPEC §3 "at the line" is a separate band; otherwise every low dink would be a reset).
The simulator only generates shots whose label under this reading is unambiguous, i.e. it keeps
margins from every threshold (see rally.py TYPE_SPECS).
"""

from __future__ import annotations

import numpy as np

from .court import AT_LINE_MAX_M, NET_Y, NVZ_DEPTH, in_court, in_nvz_of

# SPEC §5.7 numeric defaults
DINK_CONTACT_MAX_FROM_NVZ = 1.0
DINK_SPEED_MAX = 8.0
DROP_CONTACT_MIN_BEHIND_NVZ = 1.5
DROP_LANDING_BEYOND_NVZ = 1.0
DROP_APEX_MAX = 2.5
DROP_SPEED_MAX = 12.0
DRIVE_SPEED_MIN = 12.0
DRIVE_APEX_MAX = 2.2
LOB_APEX_MIN = 3.0
OVERHEAD_CONTACT_Z_MIN = 2.0
RESET_SPEED_MAX = 8.0
RESET_INCOMING_MIN = 10.0
RESET_LOW_CONTACT = 0.5
SPEEDUP_SPEED_MIN = 10.0
POPUP_CLEARANCE = 0.6


def opp(side: str) -> str:
    return "far" if side == "near" else "near"


def lands_in_opp_nvz(side: str, lx: float, ly: float) -> bool:
    return bool(np.isfinite(lx) and in_nvz_of(opp(side), lx, ly))


def lands_near_opp_nvz(side: str, lx: float, ly: float, beyond: float) -> bool:
    if not np.isfinite(lx):
        return False
    if not (0.0 <= lx <= 6.096):
        return False
    d = ly - NET_Y if side == "near" else NET_Y - ly
    return 0.0 <= d <= NVZ_DEPTH + beyond


def classify(
    idx: int,
    side: str,
    contact,
    feet_d: float,
    speed_out: float,
    apex_z: float,
    vz0: float,
    landing,
    incoming_speed: float | None,
    prev_types: list,
) -> str:
    """Return the shot type under the QC reading, or 'unclassified'."""
    if idx == 1:
        return "serve"
    if idx == 2:
        return "return"
    cx, cy, cz = contact
    lx, ly = landing
    cd = abs(cy - NET_Y)  # contact distance from net
    behind_nvz = cd - NVZ_DEPTH  # >0 behind own NVZ line
    at_line_feet = feet_d <= NVZ_DEPTH + AT_LINE_MAX_M
    soft_to_nvz = lands_in_opp_nvz(side, lx, ly)
    if cz >= OVERHEAD_CONTACT_Z_MIN and vz0 < 0:
        return "overhead"
    if apex_z >= LOB_APEX_MIN:
        return "lob"
    if (
        len(prev_types) >= 2
        and prev_types[-1] == "dink"
        and prev_types[-2] == "dink"
        and speed_out >= SPEEDUP_SPEED_MIN
    ):
        return "speedup"
    if speed_out < RESET_SPEED_MAX and soft_to_nvz:
        fast_in = incoming_speed is not None and incoming_speed >= RESET_INCOMING_MIN  # ball speed just before contact
        low_back = cz < RESET_LOW_CONTACT and not at_line_feet
        if fast_in or low_back:
            return "reset"
    if abs(behind_nvz) <= DINK_CONTACT_MAX_FROM_NVZ and soft_to_nvz and speed_out < DINK_SPEED_MAX:
        return "dink"
    if (
        behind_nvz > DROP_CONTACT_MIN_BEHIND_NVZ
        and lands_near_opp_nvz(side, lx, ly, DROP_LANDING_BEYOND_NVZ)
        and apex_z < DROP_APEX_MAX
        and speed_out < DROP_SPEED_MAX
    ):
        return "drop"
    if speed_out >= DRIVE_SPEED_MIN and apex_z < DRIVE_APEX_MAX:
        return "drive"
    return "unclassified"


def is_popup(shot_type: str, speed_out: float, net_clearance: float, side: str, landing) -> bool:
    soft = speed_out < RESET_SPEED_MAX
    lx, ly = landing
    return bool(
        soft
        and np.isfinite(net_clearance)
        and net_clearance >= POPUP_CLEARANCE
        and not lands_in_opp_nvz(side, lx, ly)
        and np.isfinite(lx)
        and in_court(lx, ly)
    )
