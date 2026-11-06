"""Turn simulator ground truth into a detector-like stream (SPEC §4.1 FrameDetections).

Everything here is independent numpy; only `to_stream()` touches pickleball_analysis (lazily) to
wrap the raw frames into `Box` / `FrameDetections`.

Raw frame format (dict): frame, t, court_kps (14,3) | None, persons [(x1,y1,x2,y2,conf)],
balls [...], paddles [...], pose {person_index: (17,3)} | None, plus QC-only truth keys:
person_ids (pid or None for false positives, aligned with persons).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import physics as ph
from .camera import SimCamera, court_kps_px, make_camera
from .court import BALL_DIAM
from .pose import BASE_KNEE, BASE_LEAN, body_keypoints, build_hand_models, ready_offset

PERSON_H = 1.75
PERSON_R = 0.28


@dataclass
class DetConfig:
    seed: int = 0
    person_sigma_px: float = 2.0
    person_drop_p: float = 0.03
    person_fp_rate: float = 0.02  # expected false-positive person boxes per frame
    ball_sigma_px: float = 1.0
    ball_drop_p: float = 0.05
    ball_drop_far_p: float = 0.15  # depth > far_depth_m
    far_depth_m: float = 16.0
    ball_drop_near_player_p: float = 0.25
    ball_fp_rate: float = 0.03
    spare_ball_xy: tuple | None = (-1.6, 14.5)  # a ball lying outside the court (static distractor)
    spare_ball_p: float = 0.3
    paddle_p: float = 0.5
    paddle_contact_p: float = 0.9
    kp_sigma_px: float = 1.5
    kp_conf: float = 0.9
    court_every: int = 1  # court kps every N frames (None on the others)
    pose: bool = False
    pose_sigma_px: float = 1.5
    pose_conf: float = 0.85


def camera_for(match) -> SimCamera:
    c = dict(match.cfg.camera)
    return make_camera(
        height=c["height"], back=c["back"], lateral=c.get("lateral", 0.0), hfov=c["hfov"], target=c.get("target")
    )


# --------------------------------------------------------------------------------------------
def ball_truth(match):
    """Per-frame ball centre (N,3) with NaN when no ball is in play / visible, and segment ids."""
    fps = match.fps
    n = match.n_frames
    xyz = np.full((n, 3), np.nan)
    for piece in match.ball_pieces:
        f0 = int(np.ceil(piece["t0"] * fps - 1e-6))
        f1 = int(np.floor(piece["t1"] * fps + 1e-6))
        if f1 < f0:
            continue
        fr = np.arange(max(f0, 0), min(f1, n - 1) + 1)
        t = fr / fps
        if piece["kind"] == "hold":
            xyz[fr] = piece["pos"]
        elif piece["kind"] == "drop":
            h = piece["h"]
            dt = t - piece["t0"]
            z = piece["pos"][2] + h - 0.5 * ph.G * dt**2
            xyz[fr, 0] = piece["pos"][0]
            xyz[fr, 1] = piece["pos"][1]
            xyz[fr, 2] = np.maximum(z, piece["pos"][2])
        else:
            p, _ = ph.sample(piece["flight"], t)
            xyz[fr] = p
    return xyz


def player_truth(match, pids=None):
    """{pid: (pos (N,2), vel (N,2))} at frame times."""
    times = np.arange(match.n_frames) / match.fps
    out = {}
    for pid, tr in match.tracks.items():
        if pids is not None and pid not in pids:
            continue
        out[pid] = tr.eval(times)
    return out


def _cam_right_ground(cam: SimCamera) -> np.ndarray:
    r = cam.R[0].copy()
    r[2] = 0.0
    return r / np.linalg.norm(r)


def person_boxes_true(cam: SimCamera, pos: np.ndarray) -> np.ndarray:
    """(N,4) ideal boxes of an upright cylinder at ground points pos (N,2). Bottom-centre = foot point."""
    n = len(pos)
    rg = _cam_right_ground(cam)
    foot = np.c_[pos, np.zeros(n)]
    head = np.c_[pos, np.full(n, PERSON_H)]
    uf = cam.project(foot)
    uh = cam.project(head)
    hw = np.zeros(n)
    for base in (foot, head):
        for s in (-1, 1):
            q = base + s * PERSON_R * np.r_[rg[:2], 0.0]
            uq = cam.project(q)
            hw = np.maximum(hw, np.abs(uq[:, 0] - uf[:, 0]))
    return np.c_[uf[:, 0] - hw, uh[:, 1], uf[:, 0] + hw, uf[:, 1]]


# --------------------------------------------------------------------------------------------
def render(match, det: DetConfig | None = None, cam: SimCamera | None = None, technique=None) -> dict:
    """Render the raw detection stream. Returns {"frames": [...], "camera": cam, "truth": {...}}."""
    det = det or DetConfig()
    cam = cam or camera_for(match)
    rng = np.random.default_rng(det.seed + 7919 * match.cfg.seed + 13)
    n = match.n_frames
    fps = match.fps
    W, H = cam.image_size
    times = np.arange(n) / fps
    persons = list(match.tracks.keys())
    truth_pos = player_truth(match)
    ideal = {pid: person_boxes_true(cam, truth_pos[pid][0]) for pid in persons}
    ball = ball_truth(match)
    # --- ball pixels
    buv = cam.project(np.nan_to_num(ball, nan=0.0))
    bdepth = cam.depth(np.nan_to_num(ball, nan=0.0))
    bvalid = np.isfinite(ball).all(axis=1) & np.isfinite(buv).all(axis=1) & (bdepth > 0.5)
    bdiam = np.maximum(cam.focal * BALL_DIAM / np.maximum(bdepth, 0.5), 3.0)
    # --- hands / paddles / pose
    technique = technique or {}
    hands = build_hand_models(match, technique.get("prep_cases"), technique.get("serve_cases"))
    players = [p for p in persons if match.persons[p]["kind"] == "player"]
    from .court import facing
    from .rally import _right_vec

    side_at = _side_timeline(match)
    hand_world = {}
    pdir_world = {}
    for pid in players:
        pos = truth_pos[pid][0]
        sides = side_at[pid]
        f2 = np.array([facing(s) for s in sides])
        r2 = np.array([_right_vec(s) for s in sides])
        ro = np.stack([ready_offset(f2[i], r2[i]) for i in range(len(sides))]) if len(sides) else np.zeros((0, 3))
        hm = hands.get(pid)
        off, pdir = (None, None) if hm is None else hm.eval(times)
        if off is None:
            off = ro
            pdir = np.c_[0.35 * f2, np.full(n, 0.94)]
        else:
            # outside contact windows fall back to ready offset (re-oriented with the current side)
            near = np.zeros(n, dtype=bool)
            for w0, w1 in hm.windows:
                near |= (times >= w0) & (times <= w1)
            off = np.where(near[:, None], off, ro)
            pdir = np.where(near[:, None], pdir, np.c_[0.35 * f2, np.full(n, 0.94)])
        hand_world[pid] = np.c_[pos + off[:, :2], off[:, 2]]
        pdir_world[pid] = pdir
    contact_frames = {}
    for c in match.contacts:
        contact_frames.setdefault(c["player_id"], []).append(c["frame"])
    pose_world = None
    if det.pose:
        pose_world = _pose_world(match, truth_pos, hand_world, side_at, technique)
    # --- spare ball distractor
    spare_uv = None
    if det.spare_ball_xy is not None:
        su = cam.project(np.array([[det.spare_ball_xy[0], det.spare_ball_xy[1], 0.0]]))[0]
        if np.isfinite(su).all() and 0 <= su[0] < W and 0 <= su[1] < H:
            spare_uv = (
                su,
                max(cam.focal * BALL_DIAM / cam.depth([[det.spare_ball_xy[0], det.spare_ball_xy[1], 0]])[0], 3.0),
            )
    frames = []
    kp_rng = np.random.default_rng(det.seed + 101)
    for f in range(n):
        t = times[f]
        boxes = []
        ids = []
        pboxes = []
        for pid in persons:
            b = ideal[pid][f]
            if not np.isfinite(b).all():
                continue
            if b[3] < 0 or b[1] > H - 1 or b[2] < 0 or b[0] > W - 1:
                continue
            if rng.random() < det.person_drop_p:
                continue
            nb = b + rng.normal(0.0, det.person_sigma_px, 4)
            nb = np.array([max(nb[0], 0), max(nb[1], 0), min(nb[2], W - 1), min(nb[3], H - 1)])
            boxes.append((float(nb[0]), float(nb[1]), float(nb[2]), float(nb[3]), float(rng.uniform(0.55, 0.95))))
            ids.append(pid)
            pboxes.append(b)
        for _ in range(rng.poisson(det.person_fp_rate)):
            cx, cy = rng.uniform(0, W), rng.uniform(H * 0.15, H)
            h = rng.uniform(40, 220)
            w = h * rng.uniform(0.3, 0.6)
            boxes.append((float(cx - w / 2), float(cy - h), float(cx + w / 2), float(cy), float(rng.uniform(0.3, 0.6))))
            ids.append(None)
        order = rng.permutation(len(boxes))
        boxes = [boxes[i] for i in order]
        ids = [ids[i] for i in order]
        # ball
        balls = []
        if bvalid[f]:
            u, v = buv[f]
            if 0 <= u < W and 0 <= v < H:
                p = det.ball_drop_p
                if bdepth[f] > det.far_depth_m:
                    p = max(p, det.ball_drop_far_p)
                for b in pboxes:
                    if b[0] - 10 <= u <= b[2] + 10 and b[1] - 10 <= v <= b[3] + 10:
                        p = max(p, det.ball_drop_near_player_p)
                        break
                if rng.random() >= p:
                    uu, vv = u + rng.normal(0, det.ball_sigma_px), v + rng.normal(0, det.ball_sigma_px)
                    r = bdiam[f] / 2
                    balls.append(
                        (float(uu - r), float(vv - r), float(uu + r), float(vv + r), float(rng.uniform(0.35, 0.9)))
                    )
        for _ in range(rng.poisson(det.ball_fp_rate)):
            uu, vv = rng.uniform(0, W), rng.uniform(0, H)
            r = rng.uniform(1.5, 4)
            balls.append((float(uu - r), float(vv - r), float(uu + r), float(vv + r), float(rng.uniform(0.25, 0.5))))
        if spare_uv is not None and rng.random() < det.spare_ball_p:
            (uu, vv), d = spare_uv
            balls.append(
                (
                    float(uu - d / 2),
                    float(vv - d / 2),
                    float(uu + d / 2),
                    float(vv + d / 2),
                    float(rng.uniform(0.3, 0.7)),
                )
            )
        # paddles
        paddles = []
        for pid in players:
            near_c = any(abs(f - cf) <= int(0.3 * fps) for cf in contact_frames.get(pid, ()))
            if rng.random() >= (det.paddle_contact_p if near_c else det.paddle_p):
                continue
            pb = paddle_box(cam, hand_world[pid][f], pdir_world[pid][f])
            if pb is None:
                continue
            pb = pb + rng.normal(0, 1.0, 4)
            paddles.append((float(pb[0]), float(pb[1]), float(pb[2]), float(pb[3]), float(rng.uniform(0.4, 0.9))))
        # court kps
        kps = None
        if det.court_every and f % det.court_every == 0:
            kps = court_kps_px(cam, kp_rng, det.kp_sigma_px, det.kp_conf)
        pose = None
        if pose_world is not None:
            pose = {}
            for i, pid in enumerate(ids):
                if pid is None or pid not in pose_world:
                    continue
                kw = pose_world[pid]["kp"][f]
                uv = cam.project(kw) + rng.normal(0, det.pose_sigma_px, (17, 2))
                conf = np.full(17, det.pose_conf) * pose_world[pid]["conf"][f]
                pose[i] = np.c_[uv, conf]
        frames.append(
            {
                "frame": f,
                "t": float(t),
                "court_kps": kps,
                "persons": boxes,
                "balls": balls,
                "paddles": paddles,
                "pose": pose,
                "person_ids": ids,
            }
        )
    return {
        "frames": frames,
        "camera": cam,
        "fps": fps,
        "image_size": cam.image_size,
        "hand_world": hand_world,
        "pose_world": pose_world,
    }


def paddle_box(cam, wrist, pdir):
    tip = wrist + 0.38 * pdir
    perp = np.cross(pdir, [0, 0, 1.0])
    if np.linalg.norm(perp) < 1e-6:
        perp = np.array([1.0, 0, 0])
    perp = perp / np.linalg.norm(perp)
    pts = np.array(
        [
            wrist,
            tip,
            0.5 * (wrist + tip) + 0.1 * perp,
            0.5 * (wrist + tip) - 0.1 * perp,
            tip + 0.1 * perp,
            tip - 0.1 * perp,
        ]
    )
    uv = cam.project(pts)
    if not np.isfinite(uv).all():
        return None
    return np.array([uv[:, 0].min(), uv[:, 1].min(), uv[:, 0].max(), uv[:, 1].max()])


def _side_timeline(match):
    """Per player, the court side ('near'/'far') at each frame (switches during end changes)."""
    n = match.n_frames
    times = np.arange(n) / match.fps
    out = {}
    for pid, info in match.persons.items():
        if info["kind"] != "player":
            continue
        sides = np.empty(n, dtype=object)
        pos = match.tracks[pid].eval(times)[0]
        from .court import NET_Y

        sides[:] = np.where(pos[:, 1] < NET_Y, "near", "far")
        out[pid] = sides
    return out


def _pose_world(match, truth_pos, hand_world, side_at, technique):
    """World COCO-17 keypoints per player per frame, with posture overrides from `technique`."""
    from .court import facing

    n = match.n_frames
    times = np.arange(n) / match.fps
    overrides = technique.get("posture", [])  # list of dicts pid, t0, t1, knee, lean, conf
    out = {}
    for pid, (pos, _vel) in truth_pos.items():
        if match.persons[pid]["kind"] != "player":
            continue
        knee = np.full(n, BASE_KNEE)
        lean = np.full(n, BASE_LEAN)
        conf = np.ones((n, 17))
        for o in overrides:
            if o["pid"] != pid:
                continue
            m = (times >= o["t0"]) & (times <= o["t1"])
            if "knee" in o:
                knee[m] = o["knee"]
            if "lean" in o:
                lean[m] = o["lean"]
            if "conf" in o:
                conf[m] = o["conf"]
        kp = np.zeros((n, 17, 3))
        sides = side_at[pid]
        for f in range(n):
            kp[f] = body_keypoints(pos[f], facing(sides[f]), knee[f], lean[f], hand_world[pid][f])
        out[pid] = {"kp": kp, "conf": conf, "knee": knee, "lean": lean}
    return out


def to_stream(raw: dict):
    """Wrap raw frames as pickleball_analysis.types.FrameDetections (lazy import; thin adapter)."""
    from pickleball_analysis.types import Box, FrameDetections

    out = []
    for fr in raw["frames"]:
        out.append(
            FrameDetections(
                fr["frame"],
                fr["t"],
                None if fr["court_kps"] is None else np.asarray(fr["court_kps"], dtype=float),
                [Box(*b) for b in fr["persons"]],
                [Box(*b) for b in fr["balls"]],
                [Box(*b) for b in fr["paddles"]],
                None if fr["pose"] is None else {int(k): np.asarray(v, dtype=float) for k, v in fr["pose"].items()},
            )
        )
    return out
