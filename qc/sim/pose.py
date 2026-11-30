"""Articulated stick-figure model (COCO-17) and hand/paddle model for the QC simulator.

Posture parameters: knee angle (hip-knee-ankle interior angle, deg; 180 = straight), trunk lean
(deg forward from vertical), dominant (right) wrist position. Hips sit above the ankle midpoint, so
"wrist ahead of hip along the shot direction" is controlled by the foot placement relative to the
ball contact (rally.py) and by the wrist model here.
"""

from __future__ import annotations

import numpy as np

COCO = [
    "nose",
    "l_eye",
    "r_eye",
    "l_ear",
    "r_ear",
    "l_shoulder",
    "r_shoulder",
    "l_elbow",
    "r_elbow",
    "l_wrist",
    "r_wrist",
    "l_hip",
    "r_hip",
    "l_knee",
    "r_knee",
    "l_ankle",
    "r_ankle",
]
THIGH = 0.45
SHIN = 0.45
ANKLE_Z = 0.08
TRUNK = 0.52
HIP_HALF = 0.16
SHOULDER_HALF = 0.2
STANCE_HALF = 0.25
BASE_KNEE = 155.0
BASE_LEAN = 12.0
READY_WRIST = (0.15, 0.35, 1.1)  # (right, forward, z) relative to the foot point
PADDLE_LEN = 0.38


def hip_height(knee_deg) -> np.ndarray:
    k = np.radians(np.asarray(knee_deg, dtype=float))
    return ANKLE_Z + np.sqrt(THIGH**2 + SHIN**2 - 2 * THIGH * SHIN * np.cos(k))


def body_keypoints(foot, fwd, knee_deg, lean_deg, wrist_r, wrist_l=None) -> np.ndarray:
    """World (17,3) COCO keypoints for one person.

    foot: (2,) ground point between the feet; fwd: (2,) unit facing; wrist_r: (3,) world right wrist.
    """
    foot = np.asarray(foot, dtype=float)
    f2 = np.asarray(fwd, dtype=float) / np.linalg.norm(fwd)
    f = np.array([f2[0], f2[1], 0.0])
    up = np.array([0.0, 0.0, 1.0])
    r = np.cross(f, up)  # right
    base = np.array([foot[0], foot[1], 0.0])
    k = np.radians(knee_deg)
    D = float(np.sqrt(THIGH**2 + SHIN**2 - 2 * THIGH * SHIN * np.cos(k)))
    sinb = np.clip(THIGH * np.sin(k) / max(D, 1e-6), -1, 1)
    beta = float(np.arcsin(sinb))  # angle at the ankle between shin and vertical
    kps = np.zeros((17, 3))
    for side, s in (("l", -1.0), ("r", 1.0)):
        ankle = base + s * STANCE_HALF * r + np.array([0, 0, ANKLE_Z])
        knee = ankle + SHIN * (np.sin(beta) * f + np.cos(beta) * up)
        hip = base + s * HIP_HALF * r + np.array([0, 0, ANKLE_Z + D])
        kps[COCO.index(f"{side}_ankle")] = ankle
        kps[COCO.index(f"{side}_knee")] = knee
        kps[COCO.index(f"{side}_hip")] = hip
    hip_c = base + np.array([0, 0, ANKLE_Z + D])
    lean = np.radians(lean_deg)
    tdir = np.sin(lean) * f + np.cos(lean) * up
    sh_c = hip_c + TRUNK * tdir
    kps[COCO.index("l_shoulder")] = sh_c - SHOULDER_HALF * r
    kps[COCO.index("r_shoulder")] = sh_c + SHOULDER_HALF * r
    head = sh_c + 0.2 * tdir
    kps[COCO.index("nose")] = head + 0.1 * f
    kps[COCO.index("l_eye")] = head + 0.08 * f - 0.035 * r + np.array([0, 0, 0.03])
    kps[COCO.index("r_eye")] = head + 0.08 * f + 0.035 * r + np.array([0, 0, 0.03])
    kps[COCO.index("l_ear")] = head - 0.08 * r
    kps[COCO.index("r_ear")] = head + 0.08 * r
    wr = np.asarray(wrist_r, dtype=float)
    if wrist_l is None:
        wrist_l = sh_c - 0.15 * r + 0.35 * f - np.array([0, 0, 0.3])
    wl = np.asarray(wrist_l, dtype=float)
    for side, wrist in (("r", wr), ("l", wl)):
        sh = kps[COCO.index(f"{side}_shoulder")]
        mid = 0.5 * (sh + wrist)
        out = (1.0 if side == "r" else -1.0) * 0.08 * r - np.array([0, 0, 0.08])
        kps[COCO.index(f"{side}_elbow")] = mid + out
        kps[COCO.index(f"{side}_wrist")] = wrist
    return kps


def angle_at(a, b, c) -> float:
    """Reference angle (deg) at b (QC implementation for fixtures)."""
    a, b, c = (np.asarray(v, dtype=float) for v in (a, b, c))
    u, v = a - b, c - b
    cs = np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v))
    return float(np.degrees(np.arccos(np.clip(cs, -1, 1))))


class HandModel:
    """Right-wrist offset (relative to the foot point, world axes) keyframed around each contact."""

    def __init__(self):
        self.kf = []  # (t, dx, dy, z, paddle_dir(3,))
        self.windows = []  # (t0, t1) intervals driven by contacts

    def add(self, t, off, pdir):
        if self.kf and t <= self.kf[-1][0] + 1e-3:
            return
        self.kf.append((float(t), np.asarray(off, dtype=float), np.asarray(pdir, dtype=float)))

    def eval(self, times):
        times = np.asarray(times, dtype=float)
        if not self.kf:
            return None, None
        T = np.array([k[0] for k in self.kf])
        offs = np.array([k[1] for k in self.kf])
        Pd = np.array([k[2] for k in self.kf])
        off = np.stack([np.interp(times, T, offs[:, i]) for i in range(3)], axis=1)
        pd = np.stack([np.interp(times, T, Pd[:, i]) for i in range(3)], axis=1)
        pd /= np.linalg.norm(pd, axis=1, keepdims=True) + 1e-12
        return off, pd


def ready_offset(fwd2, right2):
    return np.array(
        [
            READY_WRIST[0] * right2[0] + READY_WRIST[1] * fwd2[0],
            READY_WRIST[0] * right2[1] + READY_WRIST[1] * fwd2[1],
            READY_WRIST[2],
        ]
    )


def build_hand_models(match, prep_cases=None, serve_cases=None):
    """HandModel per player from the match contacts.

    prep_cases: {shot_uid: lead_s} backswing-complete lead before the incoming bounce (+ = early).
    serve_cases: {shot_uid: 'legal'|'legal_level'|'paddle_up'} paddle orientation at serve contact.
    """
    from .court import facing
    from .rally import _right_vec

    prep_cases = prep_cases or {}
    serve_cases = serve_cases or {}
    hands = {}
    by_player = {}
    for c in match.contacts:
        by_player.setdefault(c["player_id"], []).append(c)
    for pid, cs in by_player.items():
        hm = HandModel()
        cs = sorted(cs, key=lambda c: c["t"])
        for c in cs:
            side = c["side"]
            f2 = facing(side)
            r2 = _right_vec(side)
            ro = ready_offset(f2, r2)
            up_fwd = np.array([0.35 * f2[0], 0.35 * f2[1], 0.94])
            tc = c["t"]
            feet = c["feet"]
            contact = c["contact"]
            rel = contact[:2] - feet
            relu = rel / (np.linalg.norm(rel) + 1e-9)
            w_c = np.array([contact[0] - 0.22 * relu[0], contact[1] - 0.22 * relu[1], contact[2] - 0.03])
            off_c = np.array([w_c[0] - feet[0], w_c[1] - feet[1], w_c[2]])
            pdir_c = np.array([relu[0], relu[1], 0.15])
            if c["idx"] == 1:
                case = serve_cases.get(c["uid"], "legal")
                pdir_c = np.array([0.3 * f2[0], 0.3 * f2[1], -0.95 if case == "legal" else 0.95])
                if case == "legal_level":  # M6 Answer 56: legal, the head level with the wrist, pointing at the net
                    pdir_c = np.array([f2[0], f2[1], 0.0])
                off_c = np.array(
                    [w_c[0] - feet[0], w_c[1] - feet[1], contact[2] + (-0.12 if case == "paddle_up" else 0.12)]
                )
            tb = c.get("t_bounce_in")
            lead = prep_cases.get(c["uid"])
            if lead is not None and tb is not None:
                t_bs = tb - lead
            else:
                t_bs = tc - 0.4
            t_bs = min(t_bs, tc - 0.12)
            back = np.array(
                [
                    -0.35 * f2[0] + 0.45 * relu[0] * 0.5,
                    -0.35 * f2[1] + 0.45 * relu[1] * 0.5,
                    max(0.35, contact[2] + 0.15),
                ]
            )
            hm.add(t_bs - 0.35, ro, up_fwd)
            hm.add(t_bs, back, pdir_c)
            hm.add(tc - 0.12 if lead is None else max(t_bs + 0.02, tc - 0.12), back, pdir_c)
            hm.add(tc, off_c, pdir_c)
            hm.add(tc + 0.2, off_c + np.array([0.3 * f2[0], 0.3 * f2[1], 0.3]), up_fwd)
            hm.add(tc + 0.7, ro, up_fwd)
            hm.windows.append((t_bs - 0.35, tc + 0.7))
        hands[pid] = hm
    return hands
