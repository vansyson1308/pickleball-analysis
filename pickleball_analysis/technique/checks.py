"""The technique table (SPEC 5.8, ACCEPTANCE M6): one row per shot x check, verdict ok / flag / uncertain.

Hitter checks at his contact: serve_legality (the serve; a drop serve - a floor candidate within his reach in the
DROP_S before it - is exempt from 7.C: ok), stationary_at_contact, backpedal, contact_in_front (not on an overhead),
knee_vs_waist_bend (a ball below `technique.low_ball_max_m`), early_prep (a groundstroke: a bounce on his half since the
last shot, within PREP_S). Readiness at the opponent's contact, for each player of the other team (none when the
hitter's team is unknown): ready_position (the knees in `technique.ready_knee_*_deg` and the higher wrist at or above the
hips; not within `RECOVERY_S` of his own contact) and set_at_opponent_contact (the foot below
`metrics.set_max_speed_mps`, K20's, and that wrist up). A verdict of two criteria fails when either fails and is uncertain
when either is unseen. Camera-honest limits: the far side gets only ready_position, set_at_opponent_contact and
backpedal (and stroke_side, not built yet); any other check of a far-side player is `uncertain`, with no value. A check
that cannot be read (no pose, no camera, a keypoint below `pose.kp_conf`) is `uncertain`; a check that does not apply
has no row. Keyframes are `keyframes.write_keyframes`' (`pba keyframes`): the analysis links none.

Speeds: the least-squares slope over +- `WINDOW_S` of the measured foot point (the detection box's foot through the
camera), averaged with that of the ankles' midpoint where pose has them (the tracker's smoothed track lags a quick step:
on QC's technique scene a 2.4 m/s backpedal reads 1.6 m/s on it). Knee angles: `body.knee_frame`, the median over
+- `KNEE_S` with a band from their spread (1 deg plus about 1.6 standard errors; within the band of a threshold is
uncertain), unseen when the torso is side-on to the camera or the legs read past HYPER_DEG. Pose is read at `stride`
frames (30 Hz).
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..config import Config
from ..geometry import NET_Y_M
from ..io.tables import conform
from . import body, serve_legality

UNITS = {"ready_position": "deg", "set_at_opponent_contact": "m/s", "early_prep": "ms", "contact_in_front": "m",
         "knee_vs_waist_bend": "deg", "stationary_at_contact": "m/s", "backpedal": "m/s", "serve_legality": None}  # fmt: skip
FAR_SIDE = frozenset({"ready_position", "set_at_opponent_contact", "backpedal"})  # SPEC 5.8 v2 (stroke_side not built)
TEAMS = ("A", "B")
WINDOW_S = 0.14  # a foot speed: +- this around its frame (+- 4 frames at 30 fps)
KNEE_S = 0.25  # a knee angle: the median over +- this
PREP_S = 1.5  # early_prep reads the hitter's wrist this long before the contact; a groundstroke's bounce is within it
SWING_S = (0.4, 0.06)  # the backswing's hold is looked for between these times before the contact
HOLD = 0.15  # the wrist holds its backswing within this many trunk lengths
SEEN = 0.7  # early_prep needs this share of its samples with the core keypoints and the paddle wrist confident
RECOVERY_S = 0.8  # a player is not judged ready this soon after his own contact
PADDLE_S = 0.07  # the serve's paddle box: the box nearest the server's wrist within this time before the contact ...
GRIP = 0.3  # ... that reaches within this many trunk lengths of the wrist (else it is not his paddle)
HYPER_DEG = 190.0  # a knee read past this (10 deg hyperextended) does not fit the leg model in this view: unseen
TURN = 0.75  # a knee is read with the torso within ~40 deg of facing the net (`body.facing_ratio`), scaled by it
DROP_S = 0.8  # a drop serve: its bounce within this time before the contact (a ritual bounce comes earlier)
TECH_SOURCE = "+technique"  # pose rows posed for the technique only: the event code never reads them
VERDICT = {True: "ok", False: "flag", None: "uncertain"}


def event_rows(pose: pd.DataFrame | None) -> pd.DataFrame | None:
    """The pose rows the event code reads: all but the technique's own (`pba pose --technique`)."""
    return None if pose is None else pose[~pose.source.astype(str).str.endswith(TECH_SOURCE)]


def floor_points(contacts: pd.DataFrame) -> pd.DataFrame:
    """The floor candidates' times and ground points (t, x, y), decoded or not (a drop serve's bounce is in dead time)."""
    floor = contacts[contacts.kind == "floor"]
    xy = [(json.loads(e).get("ground_m") or [None, None]) for e in floor.evidence]
    xy = np.array([[np.nan if v is None else float(v) for v in p] for p in xy], dtype=float).reshape(-1, 2)
    return pd.DataFrame(dict(t=floor.t.to_numpy(float), x=xy[:, 0], y=xy[:, 1]))


def stride(fps: float) -> int:
    """Pose frames are read every `stride` frames (30 Hz)."""
    return max(1, round(fps / 30.0))


def grid(first: int, last: int, step: int) -> list[int]:
    """The frames of [first, last] on the clip's `stride` grid (multiples of `step`)."""
    return [g for g in range(first, last + 1) if g % step == 0]


def incoming(shots: pd.DataFrame, bounces: pd.DataFrame, k: int, near: bool) -> float | None:
    """The time of the last bounce on the hitter's half since the rally's previous shot and within PREP_S (a
    groundstroke), if any and the shot is not a decoded volley."""
    s = shots.iloc[k]
    if pd.notna(s.is_volley) and bool(s.is_volley):
        return None
    prev = shots.t.iloc[k - 1] if k and shots.rally_id.iloc[k - 1] == s.rally_id else -np.inf
    bt, by = bounces.t.to_numpy(float), bounces.y.to_numpy(float)
    inc = np.flatnonzero((bt > max(prev, s.t - PREP_S)) & (bt < s.t) & ((by < NET_Y_M) == near))
    return float(bt[inc[-1]]) if len(inc) else None


def way(shots: pd.DataFrame, bounces: pd.DataFrame, k: int) -> np.ndarray | None:
    """The ground point the shot goes to: its landing, else its first bounce on the other half before the next shot,
    else the next shot's contact."""
    s = shots.iloc[k]
    if np.isfinite([s.landing_x, s.landing_y]).all():
        return np.array([s.landing_x, s.landing_y], float)
    nxt = shots.iloc[k + 1] if k + 1 < len(shots) and shots.rally_id.iloc[k + 1] == s.rally_id else None
    until = np.inf if nxt is None else float(nxt.t)
    other = (bounces.y < NET_Y_M) != (s.contact_y < NET_Y_M)
    b = bounces[(bounces.t > s.t) & (bounces.t < until) & other]
    if len(b):
        return b[["x", "y"]].to_numpy(float)[0]
    if nxt is not None and np.isfinite([nxt.contact_x, nxt.contact_y]).all():
        return np.array([nxt.contact_x, nxt.contact_y], float)
    return None


class Seen:
    """What the camera saw of the players: keypoints, measured foot points, the camera at a frame."""

    def __init__(self, players: pd.DataFrame, pose: pd.DataFrame | None, camera_at, paddles: dict, cfg: Config,
                 fps: float):  # fmt: skip
        self.cfg, self.fps, self.camera_at, self.paddles = cfg, fps, camera_at, paddles
        self.conf, self.ankle_z, self.step = float(cfg.pose.kp_conf), float(cfg.pose.ankle_height_m), stride(fps)
        rows = () if pose is None else zip(pose.frame, pose.player_id, pose.kp, strict=True)
        self.kp = {(int(f), str(p)): np.asarray(k, float).reshape(17, 3) for f, p, k in rows}
        self.players = players.dropna(subset=["y"]).sort_values("frame").reset_index(drop=True)
        self.frames = self.players.frame.to_numpy()
        self.track = {pid: g for pid, g in self.players.groupby("player_id")}

    def at(self, frame: int) -> pd.DataFrame:
        """The players rows of a frame."""
        return self.players.iloc[np.searchsorted(self.frames, frame) : np.searchsorted(self.frames, frame, "right")]

    def foot(self, pid: str, frame: int, half: int):
        """Measured foot ground points (frames, xy) within +- half frames; interpolated rows are not measured."""
        g, cam = self.track.get(pid), self.camera_at(frame)
        if g is None or cam is None:
            return None
        f = g.frame.to_numpy()
        g = g.iloc[np.searchsorted(f, frame - half) : np.searchsorted(f, frame + half, side="right")]
        g = g[~g.interpolated.astype(bool)].dropna(subset=["u", "v"])
        xy = cam.image_to_ground(g[["u", "v"]].to_numpy(float)) if len(g) else np.zeros((0, 2))
        ok = np.isfinite(xy).all(axis=1)
        return (g.frame.to_numpy()[ok], xy[ok]) if ok.any() else None

    def ankles(self, pid: str, frame: int, half: int):
        """The ankles' midpoint on the floor (their ray met at `pose.ankle_height_m`) within +- half frames."""
        cam = self.camera_at(frame)
        if not hasattr(cam, "image_to_plane"):
            return None
        got = [(g, self.kp[(g, pid)][list(body.ANKLE)]) for g in range(frame - half, frame + half + 1)
               if (g, pid) in self.kp and (self.kp[(g, pid)][list(body.ANKLE), 2] >= self.conf).all()]  # fmt: skip
        if not got:
            return None
        xy = cam.image_to_plane(np.array([a[:, :2].mean(axis=0) for _, a in got]), self.ankle_z)
        ok = np.isfinite(xy).all(axis=1)
        return (np.array([g for g, _ in got])[ok], xy[ok]) if ok.any() else None

    def velocity(self, pid: str, frame: int):
        """The foot's ground velocity (m/s): the mean of the box foot's and the ankles' least-squares slopes."""
        half = round(WINDOW_S * self.fps)
        slopes = []
        for seen in (self.foot(pid, frame, half), self.ankles(pid, frame, half)):
            if seen is not None and len(seen[0]) >= 3 and np.ptp(seen[0]) >= half:
                t = (seen[0] - seen[0].mean()) / self.fps
                slopes.append((t @ (seen[1] - seen[1].mean(axis=0))) / float(t @ t))
        return np.mean(slopes, axis=0) if slopes else None

    def position(self, pid: str, frame: int):
        seen = self.foot(pid, frame, 2)
        return None if seen is None else seen[1][np.argmin(np.abs(seen[0] - frame))]

    def pose(self, pid: str, frame: int):
        """Keypoints at the frame, else at the nearest posed frame within a stride."""
        return pose_near(self.kp, pid, frame, self.step)

    def knee(self, pid: str, frame: int, foot):
        """(knee angle, band) in degrees around `frame`: the median over +- KNEE_S; None if unseen, if the torso is
        turned more than ~40 deg from the net (TURN: the flexion is then partly across the image, not in depth; within
        it the reading is scaled by the turn) or if the median reads past HYPER_DEG (the leg model does not fit)."""
        cam, half, kp = self.camera_at(frame), round(KNEE_S * self.fps), self.pose(pid, frame)
        if not hasattr(cam, "ray") or foot is None or kp is None:
            return None
        turn = body.facing_ratio(cam, kp, foot, body.net_facing(foot[1]), self.conf)
        if not turn >= TURN:  # side-on, turned or facing away: the flexion is not where the model reads it
            return None
        kps = [self.kp[(g, pid)] for g in range(frame - half, frame + half + 1) if (g, pid) in self.kp]
        vals = [body.knee_frame(cam, k, self.ankle_z, self.conf, signed=True, turn=min(turn, 1.0)) for k in kps]
        vals = np.asarray(vals)
        vals = vals[np.isfinite(vals)]
        if len(vals) < 3 or not np.median(vals) <= HYPER_DEG:
            return None
        vals = np.minimum(vals, 180.0)
        med = float(np.median(vals))
        return med, 1.0 + 2.0 * 1.4826 * float(np.median(np.abs(vals - med))) / np.sqrt(len(vals))


def pose_near(kp: dict, pid: str, frame: int, step: int):
    """Keypoints of (frame, player), else of the nearest posed frame within `step`."""
    return next((kp[(g, pid)] for d in range(step + 1) for g in (frame - d, frame + d) if (g, pid) in kp), None)


def between(value: float, band: float, low: float, high: float) -> bool | None:
    """Inside [low, high] (True), outside (False), or within `band` of either end (None)."""
    if min(abs(value - low), abs(value - high)) < band:
        return None
    return bool(low <= value <= high)


def both(a: bool | None, b: bool | None) -> bool | None:
    """Two criteria: either failing fails (False), both passing passes (True), otherwise unknown (None)."""
    return False if False in (a, b) else (None if None in (a, b) else True)


def wrist_up(seen: Seen, pid: str, frame: int, foot) -> bool | None:
    """The higher wrist at or above the hips (the paddle not dropped), on the plane through the foot point."""
    kp, cam = seen.pose(pid, frame), seen.camera_at(frame)
    if kp is None or foot is None or not hasattr(cam, "ray") or (kp[list(body.HIP), 2] < seen.conf).any():
        return None
    wrists = [i for i in body.WRIST if kp[i, 2] >= seen.conf]
    if not wrists:
        return None
    z = body.plane_heights(cam, kp[[*body.HIP, *wrists], :2], foot)
    return bool(np.nanmax(z[2:]) >= np.nanmean(z[:2]))


def readiness(seen: Seen, pid: str, frame: int, own_recent: bool) -> list[tuple[str, float, bool | None]]:
    """set_at_opponent_contact and ready_position of player `pid` at the opponent's contact `frame`."""
    t, foot, v = seen.cfg.technique, seen.position(pid, frame), seen.velocity(pid, frame)
    speed = float(np.hypot(*v)) if v is not None else np.nan
    still = None if v is None else speed < float(seen.cfg.metrics.set_max_speed_mps)
    up = wrist_up(seen, pid, frame, foot)
    out = [("set_at_opponent_contact", speed, both(still, up))]  # SPEC 5.8: speed + paddle up
    if not own_recent:
        knee = seen.knee(pid, frame, foot)
        legs = None if knee is None else between(*knee, float(t.ready_knee_min_deg), float(t.ready_knee_max_deg))
        out.append(("ready_position", np.nan if knee is None else knee[0], both(legs, up)))
    return out


def early_prep(seen: Seen, shot, bounce_t: float) -> tuple[float, bool | None]:
    """prep_lead_ms = t_bounce - t_backswing_complete (COACHING_DIGEST 3): the backswing completes when the paddle wrist
    (the wrist that travels most, relative to the hips) arrives at the hold it keeps until the forward swing; ok when
    it is complete by the bounce. Only samples with the core keypoints and that wrist confident are read."""
    fps, pid, f = seen.fps, shot.player_id, int(shot.frame)
    frames = grid(f - round(PREP_S * fps), f, seen.step)
    core = [*body.HIP, *body.SHOULDER]
    good = [g for g in frames if (g, pid) in seen.kp and seen.kp[(g, pid)][core, 2].min() >= seen.conf]
    hands = [w for w in body.WRIST if sum(seen.kp[(g, pid)][w, 2] >= seen.conf for g in good) >= SEEN * len(frames)]
    if not hands:
        return np.nan, None
    paths = {}
    for w in hands:
        used = [g for g in good if seen.kp[(g, pid)][w, 2] >= seen.conf]
        hips = np.array([seen.kp[(g, pid)][list(body.HIP), :2].mean(axis=0) for g in used])
        paths[w] = (used, np.array([seen.kp[(g, pid)][w, :2] for g in used]) - hips, hips)
    used, rel, hips = max(paths.values(), key=lambda p: float(np.linalg.norm(np.diff(p[1], axis=0), axis=1).sum()))
    trunk = float(np.median([np.linalg.norm(seen.kp[(g, pid)][list(body.SHOULDER), :2].mean(axis=0) - h)
                             for g, h in zip(used, hips, strict=True)]))  # fmt: skip
    rel = np.array([np.median(rel[max(0, i - 1) : i + 2], axis=0) for i in range(len(rel))])  # a 3-sample median
    speed = np.r_[np.inf, np.linalg.norm(np.diff(rel, axis=0), axis=1)]
    t = np.asarray(used) / fps
    look = np.flatnonzero((t >= f / fps - SWING_S[0]) & (t <= f / fps - SWING_S[1]))
    if not len(look) or not trunk > 0:
        return np.nan, None
    i = j = int(look[np.argmin(speed[look])])
    while j > 0 and np.linalg.norm(rel[j - 1] - rel[i]) < HOLD * trunk:
        j -= 1
    lead = 1000.0 * (bounce_t - (shot.t - (f - used[j]) / fps))
    return lead, lead >= 0.0


def dropped(floors: pd.DataFrame, shot, foot, cfg: Config) -> bool:
    """A drop serve (USAP 7.D): a floor candidate within the server's reach in the DROP_S before his serve."""
    near = (floors.t > shot.t - DROP_S) & (floors.t < shot.t)
    reach = np.hypot(floors.x - foot[0], floors.y - foot[1]) <= float(cfg.hits.max_player_dist_m)
    return bool((near & reach).any())


def serve(seen: Seen, shot, kp, foot, cam, floors: pd.DataFrame) -> bool | None:
    """serve_legality's call on the server's keypoints, the paddle box nearest his paddle wrist (one that reaches
    within GRIP trunk lengths of it), and the contact seen at his depth: the lower of the fitted contact's height above
    his foot point and the ball's own image (the fit's depth on real footage is unverified, F-v2-36, so both must be
    above the waist for a fault); "clearly" is `technique.serve_clear_m` at his depth. A drop serve is OK (7.D: 7.C
    does not apply). True OK, False FAULT, None UNCERTAIN."""
    if kp is None or foot is None or not hasattr(cam, "project"):
        return None
    if dropped(floors, shot, foot, seen.cfg):
        return True
    clear = cam.project(np.array([[*foot, 1.0], [*foot, 1.0 + float(seen.cfg.technique.serve_clear_m)]]))
    uv = None
    if np.isfinite(shot.contact_z):
        at_foot, ball = cam.project(
            np.array([[*foot, shot.contact_z], [shot.contact_x, shot.contact_y, shot.contact_z]])
        )
        uv = at_foot if at_foot[1] >= ball[1] else np.array([at_foot[0], ball[1]])
    wrists = [i for i in body.WRIST if kp[i, 2] >= seen.conf]
    trunk = float(np.linalg.norm(kp[list(body.SHOULDER), :2].mean(axis=0) - kp[list(body.HIP), :2].mean(axis=0)))
    f = int(shot.frame)
    boxes = [b for g in range(f - round(PADDLE_S * seen.fps), f + 1) for b in seen.paddles.get(g, ())]
    gap = [(float(np.hypot(max(b.x1 - kp[w, 0], 0, kp[w, 0] - b.x2), max(b.y1 - kp[w, 1], 0, kp[w, 1] - b.y2))), i)
           for i, b in enumerate(boxes) for w in wrists]  # fmt: skip  # the wrist's distance to the box
    box = boxes[min(gap)[1]] if gap and min(gap)[0] <= GRIP * trunk else None
    call = serve_legality(kp, box, uv, seen.conf, margin_px=float(clear[0, 1] - clear[1, 1]))
    return {"OK": True, "FAULT": False}.get(call)


def in_front(seen: Seen, shot, kp, foot, cam, to) -> float:
    """How far (m) the paddle wrist is ahead of the foot point along the shot (towards `to`, else the net), the wrist
    met at the ball's fitted contact height (the hand holds the paddle at the ball: an assumed height)."""
    if kp is None or foot is None or not hasattr(cam, "ray") or not np.isfinite(shot.contact_z):
        return np.nan
    contact = np.array([shot.contact_x, shot.contact_y, shot.contact_z], float)
    wrists = [i for i in body.WRIST if kp[i, 2] >= seen.conf]
    if not wrists:
        return np.nan
    ball = cam.project(contact.reshape(1, 3))[0]
    hand = min(wrists, key=lambda i: float(np.linalg.norm(kp[i, :2] - ball)))
    d = None if to is None else to - contact[:2]
    d = d / np.linalg.norm(d) if d is not None and np.linalg.norm(d) > 0.5 else body.net_facing(foot[1])
    return float((body.wrist_ground(cam, kp[hand, :2], shot.contact_z) - foot) @ d)


def hitter(seen: Seen, shot, near: bool, bounce_t: float | None, to, floors) -> list[tuple[str, float, bool | None]]:
    """The hitter's checks at his contact (the serve: its legality only); a far-side hitter's checks outside FAR_SIDE
    are not read (no value, uncertain)."""
    tc, f, pid = seen.cfg.technique, int(shot.frame), shot.player_id
    foot, cam, kp = seen.position(pid, f), seen.camera_at(f), seen.pose(pid, f)
    if shot.idx == 1:
        return [("serve_legality", np.nan, serve(seen, shot, kp, foot, cam, floors) if near else None)]
    low = np.isfinite(shot.contact_z) and shot.contact_z < float(tc.low_ball_max_m)
    if not near:
        out = [("stationary_at_contact", np.nan, None)]
        out += [("contact_in_front", np.nan, None)] if shot.shot_type != "overhead" else []
        out += [("knee_vs_waist_bend", np.nan, None)] if low else []
        out += [("early_prep", np.nan, None)] if bounce_t is not None else []
    v = seen.velocity(pid, f)
    speed = float(np.hypot(*v)) if v is not None else np.nan
    if near:
        out = [("stationary_at_contact", speed, None if v is None else speed < float(tc.stationary_max_speed_mps))]
    back = np.nan if v is None or foot is None else float(-(v @ body.net_facing(foot[1])))
    if np.isfinite(back) and back > float(tc.backpedal_min_speed_mps):
        faces = (
            np.nan
            if kp is None or not hasattr(cam, "project")
            else body.facing_sign(cam, kp, foot, body.net_facing(foot[1]), seen.conf)
        )
        out.append(("backpedal", back, None if not np.isfinite(faces) else bool(faces < 0)))  # turned away: none
    else:
        out.append(("backpedal", back, None if not np.isfinite(back) else True))
    if not near:
        return out
    if shot.shot_type != "overhead":
        ahead = in_front(seen, shot, kp, foot, cam, to)
        ok = None if not np.isfinite(ahead) else ahead >= float(tc.contact_front_min_m)
        out.append(("contact_in_front", ahead, ok))
    if low:
        knee, limit = seen.knee(pid, f, foot), float(tc.low_ball_knee_max_deg)
        ok = None if knee is None or abs(knee[0] - limit) < knee[1] else bool(knee[0] <= limit)
        out.append(("knee_vs_waist_bend", np.nan if knee is None else knee[0], ok))
    if bounce_t is not None:
        out.append(("early_prep", *early_prep(seen, shot, bounce_t)))
    return out


def technique_targets(shots: pd.DataFrame, players: pd.DataFrame, bounces: pd.DataFrame, fps: float) -> pd.DataFrame:
    """(frame, player_id) pairs the checks read, every `stride` frames: the hitter and the other team's players within
    +- KNEE_S of each contact, and the near-side hitter's PREP_S before a groundstroke. `pba pose --technique` poses
    the ones still missing."""
    w, p, st = round(KNEE_S * fps), round(PREP_S * fps), stride(fps)
    ps = players.dropna(subset=["y"]).sort_values("frame")
    frames = ps.frame.to_numpy()
    shots = shots.sort_values("frame").reset_index(drop=True)
    wanted = set()
    for k, s in enumerate(shots.itertuples()):
        here = ps.iloc[np.searchsorted(frames, s.frame) : np.searchsorted(frames, s.frame, "right")]
        mine = here[here.player_id == s.player_id]
        near = bool(len(mine)) and float(mine.y.iloc[0]) < NET_Y_M
        start = s.frame - p if near and incoming(shots, bounces, k, near) is not None else s.frame - w
        wanted |= {(f, s.player_id) for f in [*grid(start, s.frame + w, st), s.frame]}  # and the contact itself
        for q in here.player_id[here.team != s.team] if s.team in TEAMS else ():
            wanted |= {(f, q) for f in grid(s.frame - w, s.frame + w, st)}
    return pd.DataFrame(sorted(wanted), columns=["frame", "player_id"])


def technique_table(shots: pd.DataFrame, players: pd.DataFrame, pose: pd.DataFrame | None, bounces: pd.DataFrame,
                    floors: pd.DataFrame, camera_at, paddles: dict, cfg: Config, fps: float) -> pd.DataFrame:  # fmt: skip
    """The `technique` table of SPEC 4.2 from the final shots, the players, the pose table (event and technique rows),
    the bounce events and the floor candidates (t, x, y), the camera of a frame and the paddle boxes per frame."""
    if not len(shots) or not len(players):
        return conform(None, "technique")
    seen = Seen(players, pose, camera_at, paddles, cfg, fps)
    rows, shots = [], shots.sort_values("frame").reset_index(drop=True)
    last = {}  # player -> the time of his last contact
    for k, s in enumerate(shots.itertuples()):
        here = seen.at(int(s.frame))
        mine = here[here.player_id == s.player_id]
        near = bool(len(mine)) and float(mine.y.iloc[0]) < NET_Y_M
        checks = (
            hitter(seen, s, near, incoming(shots, bounces, k, near), way(shots, bounces, k), floors)
            if len(mine)
            else ()
        )
        rows += [(s.shot_id, s.player_id, check, value, UNITS[check], VERDICT[ok], None) for check, value, ok in checks]
        other = here[here.team != s.team] if s.team in TEAMS else here.iloc[:0]
        for q in other.player_id:  # both readiness checks are far-side checks too
            for check, value, ok in readiness(seen, q, int(s.frame), s.t - last.get(q, -np.inf) < RECOVERY_S):
                rows.append((s.shot_id, q, check, value, UNITS[check], VERDICT[ok], None))
        last[s.player_id] = s.t
    cols = ["shot_id", "player_id", "check", "value", "unit", "verdict", "keyframe_path"]
    return conform(pd.DataFrame(rows, columns=cols), "technique")


__all__ = ["TECH_SOURCE", "UNITS", "event_rows", "pose_near", "stride", "technique_table", "technique_targets"]
