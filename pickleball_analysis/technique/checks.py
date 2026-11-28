"""The technique table (SPEC 5.8, ACCEPTANCE M6): one row per shot x check, verdict ok / flag / uncertain.

Hitter checks at his contact: serve_legality (the serve; a drop serve - a floor candidate within his reach in the
`technique.drop_serve_s` before it - is exempt from 7.C: ok), stationary_at_contact, backpedal, contact_in_front (not on
an overhead), knee_vs_waist_bend (a ball below `technique.low_ball_max_m`: the shot's fitted contact height, else the
physics fit's ball at the contact frame), early_prep (a groundstroke: a bounce on his half since the last shot, within `technique.prep_s`). Readiness at
the opponent's contact, for each player of the other team (none when the hitter's team is unknown): ready_position (the
knees in `technique.ready_knee_*_deg` and the higher wrist at or above the hips; not within `technique.recovery_s` of his
own contact) and set_at_opponent_contact (the foot below `metrics.set_max_speed_mps`, K20's, and that wrist up). A verdict
of two criteria fails when either fails and is uncertain when either is unseen. Camera-honest limits: the far side gets
only ready_position, set_at_opponent_contact and backpedal (and stroke_side, not built yet); any other check of a
far-side player is `uncertain`, with no value; a far-side knee needs the player's legs read on the near half
(`body.Build`), else it is `uncertain`. A check that cannot be read (no pose, no camera, a keypoint below `pose.kp_conf`,
a knee or a facing test without the player's own `body.Build`) is `uncertain`; so is a value outside what a body can
show (SPEC v2.16: REACH_M, KNEE_RANGE, a foot faster than `qc.max_player_speed_mps`), kept in `value`; a check that does
not apply has no row. Keyframes are `keyframes.write_keyframes`' (`pba keyframes`): the analysis links none.

Speeds: the least-squares slope over +- `WINDOW_S` of the measured foot point (the detection box's foot through the
camera), averaged with that of the ankles' midpoint where pose has them (the tracker's smoothed track lags a quick step:
on QC's technique scene a 2.4 m/s backpedal reads 1.6 m/s on it). Knee angles: `body.leg` and `body.knee_deg` with
the player's own build, borne out by the leg's length (LEG_FIT), the median over +- `KNEE_S` (`Seen.knee`'s bands, the
`band` column; within the band of a threshold is uncertain; SPEC v2.17: knee_vs_waist_bend's band covers his straight
legs' scatter, ready_position keeps the window's noise, Question 62), unseen when the torso is side-on to the camera.
contact_in_front has no band: the fit's height error understates its error on D-PUB (Question 63). Depth read from
height (SPEC v2.18) is decided only where the camera looks down at the point at `technique.depth_tan_min` or more (the
knee at KNEE_Z_M for knee_vs_waist_bend's ok and ready_position's knee part, the wrist at the fitted contact height for
contact_in_front both ways), else uncertain with the value kept; a straight leg's flag stands at any depression, a
ready knee deeper than the ready range is unseen there like an ok one (SPEC v2.19, Answer 68). A detection box cut by
the frame's bottom edge (its foot within BOTTOM_CUT of the height of it: the detector ends a cut body's box short of
the edge) measures no foot point, and its frame's ankles give no foot speed (SPEC v2.19, Answer 66); the side edges,
the knee's window and the player's build still read every posed frame (Question 71).
Pose is read at `stride` frames (30 Hz).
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
SWING_S = (0.4, 0.06)  # the backswing's hold is looked for between these times before the contact
HOLD = 0.15  # the wrist holds its backswing within this many trunk lengths (each sample in its own frame's trunk)
SEEN = 0.7  # early_prep needs this share of its samples with the core keypoints and the paddle wrist confident
PADDLE_S = 0.07  # the serve's paddle box: the box nearest the server's wrist within this time before the contact ...
GRIP = 0.3  # ... that reaches within this many trunk lengths of the wrist (else it is not his paddle)
TURN = 0.75  # a knee is read with the torso within ~40 deg of facing the net (`body.facing_ratio`), scaled by it
LEG_FIT = 0.06  # ... and the leg's length within this share of the straight leg of what that knee angle leaves it:
# the ankle's height (+-3 cm moves the plane +-0.3 m at the public cameras' 0.1 depression, +-3 %), the hip keypoint
# (+-2 %) and the longest legs' own excess (+1-2 %)
REACH_M = 1.6  # SPEC v2.16, physical range: the paddle wrist this far ahead of / behind the foot point at most
DIRECTION_M = 0.5  # contact_in_front's direction: towards where the shot goes when that is this far away, else the net
NEAR_S = 0.07  # the physics fit's ball at a contact: its row within this time (2 frames at 30 fps)
KNEE_RANGE = (80.0, 190.0)  # SPEC v2.16: a knee deeper than 80 deg or past the model's 190 (10 deg hyperextended)
KNEE_Z_M = 0.5  # SPEC v2.18: the knee's height where the camera's depression is read
BOTTOM_CUT = 0.013  # Answer 66: a person box ending within this share of the height of the bottom edge is cut there:
# D-PUB's boxes pile up over their last 14 of 1080 rows, ankles seen on about half; wider than the tracker's 4 px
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


def incoming(shots: pd.DataFrame, bounces: pd.DataFrame, k: int, near: bool, prep_s: float) -> float | None:
    """The time of the last bounce on the hitter's half since the rally's previous shot and within `prep_s`
    (`technique.prep_s`: a groundstroke), if any and the shot is not a decoded volley."""
    s = shots.iloc[k]
    if pd.notna(s.is_volley) and bool(s.is_volley):
        return None
    prev = shots.t.iloc[k - 1] if k and shots.rally_id.iloc[k - 1] == s.rally_id else -np.inf
    bt, by = bounces.t.to_numpy(float), bounces.y.to_numpy(float)
    inc = np.flatnonzero((bt > max(prev, s.t - prep_s)) & (bt < s.t) & ((by < NET_Y_M) == near))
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
                 fps: float, ball: pd.DataFrame | None = None, image_size: tuple | None = None):  # fmt: skip
        self.cfg, self.fps, self.camera_at, self.paddles = cfg, fps, camera_at, paddles
        self.cut = np.inf if image_size is None else float(image_size[1]) * (1.0 - BOTTOM_CUT)
        self.conf, self.ankle_z, self.step = float(cfg.pose.kp_conf), float(cfg.pose.ankle_height_m), stride(fps)
        self.fastest = float(cfg.qc.max_player_speed_mps)  # a foot faster than the run check's bound is no body's
        rows = () if pose is None else zip(pose.frame, pose.player_id, pose.kp, strict=True)
        self.kp = {(int(f), str(p)): np.asarray(k, float).reshape(17, 3) for f, p, k in rows}
        self.players = players.dropna(subset=["y"]).sort_values("frame").reset_index(drop=True)
        self.frames = self.players.frame.to_numpy()
        edge = self.players[self.players.v >= self.cut]  # boxes cut by the bottom edge (BOTTOM_CUT)
        self.edge = set(zip(edge.frame.astype(int), edge.player_id.astype(str), strict=True))
        self.track = {pid: g for pid, g in self.players.groupby("player_id")}
        own = {}
        for (f, p), k in sorted(self.kp.items()):
            own.setdefault(p, []).append((self.camera_at(f), k, f))
        half = round(KNEE_S * fps)  # a knee's window: his straight legs' spread is read over windows of its size
        self.builds = {p: body.build(v, self.ankle_z, self.conf, TURN, half) for p, v in sorted(own.items())}
        ball = None if ball is None or "z" not in ball else ball.dropna(subset=["z"])  # the physics fit's rows
        self.ball_z = {} if ball is None else dict(zip(ball.frame.astype(int), ball.z.astype(float), strict=True))

    def at(self, frame: int) -> pd.DataFrame:
        """The players rows of a frame."""
        return self.players.iloc[np.searchsorted(self.frames, frame) : np.searchsorted(self.frames, frame, "right")]

    def foot(self, pid: str, frame: int, half: int):
        """Measured foot ground points (frames, xy) within +- half frames; interpolated rows and boxes cut by the
        frame's bottom edge are not measured."""
        g, cam = self.track.get(pid), self.camera_at(frame)
        if g is None or cam is None:
            return None
        f = g.frame.to_numpy()
        g = g.iloc[np.searchsorted(f, frame - half) : np.searchsorted(f, frame + half, side="right")]
        g = g[~g.interpolated.astype(bool) & (g.v < self.cut)].dropna(subset=["u", "v"])
        xy = cam.image_to_ground(g[["u", "v"]].to_numpy(float)) if len(g) else np.zeros((0, 2))
        ok = np.isfinite(xy).all(axis=1)
        return (g.frame.to_numpy()[ok], xy[ok]) if ok.any() else None

    def ankles(self, pid: str, frame: int, half: int):
        """The ankles' midpoint on the floor (their ray met at `pose.ankle_height_m`) within +- half frames; none of a
        frame whose box is cut by the bottom edge (the feet at or past the edge: its ankles are often guesses)."""
        cam = self.camera_at(frame)
        if not hasattr(cam, "image_to_plane"):
            return None
        got = [(g, self.kp[(g, pid)][list(body.ANKLE)]) for g in range(frame - half, frame + half + 1)
               if (g, pid) in self.kp and (g, pid) not in self.edge
               and (self.kp[(g, pid)][list(body.ANKLE), 2] >= self.conf).all()]  # fmt: skip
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
        """(knee angle, noise band, error band) in deg: the median over +- KNEE_S with his own build; the bands are
        `technique.knee_band`'s floor plus standard errors of the window's noise, and of the larger of that and his
        straight legs' scatter (`body.ratio_band`). None if unseen, without his build or turned more than ~40 deg from
        the net (TURN; within it the reading is scaled by the turn). A median outside KNEE_RANGE, or one the leg's length
        does not bear out (`body.leg_span` within LEG_FIT), has infinite bands: no verdict, the value kept."""
        cam, half, kp, own = (
            self.camera_at(frame),
            round(KNEE_S * self.fps),
            self.pose(pid, frame),
            self.builds.get(pid),
        )
        if not hasattr(cam, "ray") or foot is None or kp is None or own is None or not np.isfinite(own.leg_ratio):
            return None
        turn = body.facing_ratio(cam, kp, foot, body.net_facing(foot[1]), self.conf, own.shoulder_half_m)
        if not turn >= TURN:  # side-on, turned or facing away: the flexion is not where the model reads it
            return None
        legs = [body.leg(cam, self.kp[(g, pid)], self.ankle_z, self.conf)
                for g in range(frame - half, frame + half + 1) if (g, pid) in self.kp]  # fmt: skip
        legs = [g for g in legs if g is not None]
        depth = np.array([t * body.view(cam, a, body.net_facing(a[1]))[1] for _, _, t, a in legs]) * min(turn, 1.0)
        vals = np.array([body.knee_deg(g[0], k, 1.0, True, own.leg_ratio) for g, k in zip(legs, depth, strict=True)])
        ok = np.isfinite(vals)
        if ok.sum() < 3:
            return None
        vals, span = vals[ok], np.median([g[1] for g, o in zip(legs, ok, strict=True) if o]) / own.leg_length_m
        fits = abs(span - body.leg_span(min(np.median(vals), 180.0), own.leg_ratio)) <= LEG_FIT
        if not (KNEE_RANGE[0] <= np.median(vals) <= KNEE_RANGE[1] and fits):
            return float(np.median(vals)), np.inf, np.inf
        vals = np.minimum(vals, 180.0)
        med, (floor, n_se) = float(np.median(vals)), self.cfg.technique.knee_band
        noise = float(n_se) * body.spread(vals) / np.sqrt(len(vals))
        kept = body.ratio_band(med, float(np.median(depth[ok])), float(n_se) * own.leg_ratio_sd)
        return med, float(floor) + noise, float(floor) + max(noise, kept)

    def half(self, pid: str) -> float:
        """The player's own shoulder half-width (m; `body.Build`), NaN without one."""
        own = self.builds.get(pid)
        return np.nan if own is None else own.shoulder_half_m

    def ball_height(self, frame: int) -> float:
        """The physics fit's ball height (m) at the nearest frame within NEAR_S (the ball table's fitted rows): for a
        shot whose own contact height the fit left empty (AGENTS.md: ball 3-D only from the physics fit)."""
        near = [g for d in range(round(NEAR_S * self.fps) + 1) for g in (frame - d, frame + d) if g in self.ball_z]
        return self.ball_z[near[0]] if near else np.nan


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


def deep(seen: Seen, cam, xy, z: float) -> bool:
    """SPEC v2.18: the camera sees depth read from height at the point (xy, z): it looks down at it at
    `technique.depth_tan_min` or more."""
    if xy is None or not hasattr(cam, "center") or not np.isfinite(z):
        return False
    return body.depression(cam, xy, z) >= float(seen.cfg.technique.depth_tan_min)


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


def readiness(seen: Seen, pid: str, frame: int, own_recent: bool) -> list[tuple]:
    """set_at_opponent_contact and ready_position of player `pid` at the opponent's contact `frame`: (check, value,
    verdict[, band])."""
    t, foot, v = seen.cfg.technique, seen.position(pid, frame), seen.velocity(pid, frame)
    speed = float(np.hypot(*v)) if v is not None else np.nan
    still = None if not speed <= seen.fastest else speed < float(seen.cfg.metrics.set_max_speed_mps)
    up = wrist_up(seen, pid, frame, foot)
    out = [("set_at_opponent_contact", speed, both(still, up))]  # SPEC 5.8: speed + paddle up
    if not own_recent:  # the window's noise band (round 2's): its error band fails QC's low scene, Question 62
        knee, low, high = seen.knee(pid, frame, foot) or (np.nan,) * 3, t.ready_knee_min_deg, t.ready_knee_max_deg
        legs = None if np.isnan(knee[0]) else between(*knee[:2], float(low), float(high))
        bent = legs or (legs is False and knee[0] < float(low))  # ok or too deep: hips back read as a bend (v2.19)
        legs = None if bent and not deep(seen, seen.camera_at(frame), foot, KNEE_Z_M) else legs  # SPEC v2.18
        out.append(("ready_position", knee[0], both(legs, up), knee[1]))
    return out


def early_prep(seen: Seen, shot, bounce_t: float) -> tuple[float, bool | None]:
    """prep_lead_ms = t_bounce - t_backswing_complete (COACHING_DIGEST 3): the backswing completes when the paddle wrist
    (the wrist that travels most, relative to the hips) arrives at the hold it keeps until the forward swing; ok when
    it is complete by the bounce. Only samples with the core keypoints and that wrist confident are read."""
    fps, pid, f = seen.fps, shot.player_id, int(shot.frame)
    frames = grid(f - round(float(seen.cfg.technique.prep_s) * fps), f, seen.step)
    core = [*body.HIP, *body.SHOULDER]
    trunk = {g: float(np.linalg.norm(k[list(body.SHOULDER), :2].mean(axis=0) - k[list(body.HIP), :2].mean(axis=0)))
             for g in frames if (k := seen.kp.get((g, pid))) is not None and k[core, 2].min() >= seen.conf}  # fmt: skip
    good = [g for g in frames if trunk.get(g, 0.0) > 1.0]
    hands = [w for w in body.WRIST if sum(seen.kp[(g, pid)][w, 2] >= seen.conf for g in good) >= SEEN * len(frames)]
    if not hands:
        return np.nan, None
    paths = {}
    for w in hands:  # the wrist from the hips in trunk lengths of its own frame: a player nearing the camera grows
        used = [g for g in good if seen.kp[(g, pid)][w, 2] >= seen.conf]
        hips = np.array([seen.kp[(g, pid)][list(body.HIP), :2].mean(axis=0) for g in used])
        scale = np.array([trunk[g] for g in used])[:, None]
        paths[w] = (used, (np.array([seen.kp[(g, pid)][w, :2] for g in used]) - hips) / scale)
    used, rel = max(paths.values(), key=lambda p: float(np.linalg.norm(np.diff(p[1], axis=0), axis=1).sum()))
    rel = np.array([np.median(rel[max(0, i - 1) : i + 2], axis=0) for i in range(len(rel))])  # a 3-sample median
    speed = np.r_[np.inf, np.linalg.norm(np.diff(rel, axis=0), axis=1)]
    t = np.asarray(used) / fps
    look = np.flatnonzero((t >= f / fps - SWING_S[0]) & (t <= f / fps - SWING_S[1]))
    if not len(look):
        return np.nan, None
    i = j = int(look[np.argmin(speed[look])])
    while j > 0 and np.linalg.norm(rel[j - 1] - rel[i]) < HOLD:
        j -= 1
    lead = 1000.0 * (bounce_t - (shot.t - (f - used[j]) / fps))
    return lead, lead >= 0.0


def dropped(floors: pd.DataFrame, shot, foot, cfg: Config) -> bool:
    """A drop serve (USAP 7.D): a floor candidate within the server's reach in the `technique.drop_serve_s` before his
    serve."""
    near = (floors.t > shot.t - float(cfg.technique.drop_serve_s)) & (floors.t < shot.t)
    reach = np.hypot(floors.x - foot[0], floors.y - foot[1]) <= float(cfg.hits.max_player_dist_m)
    return bool((near & reach).any())


def serve(seen: Seen, shot, kp, foot, cam, floors: pd.DataFrame) -> bool | None:
    """serve_legality's call on the server's keypoints, the paddle box nearest his paddle wrist (one that reaches
    within GRIP trunk lengths of it), and the contact seen at his depth: the lower of the fitted contact's height above
    his foot point and the ball's own image (the fit's depth on real footage is unverified, F-v2-36, so both must be
    above the waist for a fault); "clearly" is `technique.serve_clear_m` at his depth. 7.C.2's envelope (Answer 56,
    SPEC v2.16): a legal paddle L = `technique.serve_paddle_len_m` long pointing at the net reads up to L tan(depression
    of his wrist) above the wrist, so its fault starts that much higher. A drop serve is OK (7.D: 7.C does not apply).
    True OK, False FAULT, None UNCERTAIN."""
    if kp is None or foot is None or not hasattr(cam, "project"):
        return None
    if dropped(floors, shot, foot, seen.cfg):
        return True
    tc = seen.cfg.technique
    clear = cam.project(np.array([[*foot, 1.0], [*foot, 1.0 + float(tc.serve_clear_m)]]))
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
    gap = [(float(np.hypot(max(b.x1 - kp[w, 0], 0, kp[w, 0] - b.x2), max(b.y1 - kp[w, 1], 0, kp[w, 1] - b.y2))), i, w)
           for i, b in enumerate(boxes) for w in wrists]  # fmt: skip  # the wrist's distance to the box
    box, envelope = (boxes[min(gap)[1]], None) if gap and min(gap)[0] <= GRIP * trunk else (None, None)
    if box is not None:  # the paddle's top over the wrist that holds it, in pixels at his depth
        z = float(body.plane_heights(cam, kp[min(gap)[2], :2].reshape(1, 2), foot)[0])
        rise = float(tc.serve_paddle_len_m) * (cam.center[2] - z) / float(np.linalg.norm(foot - cam.center[:2]))
        ends = cam.project(np.array([[*foot, z], [*foot, z + max(rise, 0.0) + float(tc.serve_clear_m)]]))
        envelope = float(ends[0, 1] - ends[1, 1]) if np.isfinite(z) else np.inf  # unknown envelope: never a fault
    call = serve_legality(kp, box, uv, seen.conf, margin_px=float(clear[0, 1] - clear[1, 1]), paddle_px=envelope)
    return {"OK": True, "FAULT": False}.get(call)


def in_front(seen: Seen, shot, kp, foot, cam, to) -> tuple[float, np.ndarray | None]:
    """How far (m) the paddle wrist is ahead of the foot point along the shot (towards `to`, else the net), the wrist
    met at the ball's fitted contact height (the hand holds the paddle at the ball: an assumed height); and the
    wrist's ground point."""
    if kp is None or foot is None or not hasattr(cam, "ray") or not np.isfinite(shot.contact_z):
        return np.nan, None
    contact = np.array([shot.contact_x, shot.contact_y, shot.contact_z], float)
    wrists = [i for i in body.WRIST if kp[i, 2] >= seen.conf]
    if not wrists:
        return np.nan, None
    ball = cam.project(contact.reshape(1, 3))[0]
    hand = min(wrists, key=lambda i: float(np.linalg.norm(kp[i, :2] - ball)))
    d = None if to is None else to - contact[:2]
    d = d / np.linalg.norm(d) if d is not None and np.linalg.norm(d) > DIRECTION_M else body.net_facing(foot[1])
    wrist = body.wrist_ground(cam, kp[hand, :2], shot.contact_z)
    return float((wrist - foot) @ d), wrist


def hitter(seen: Seen, shot, near: bool, bounce_t: float | None, to, floors) -> list[tuple]:
    """The hitter's checks at his contact (the serve: its legality only), (check, value, verdict[, band]); a far-side
    hitter's checks outside FAR_SIDE are not read (no value, uncertain)."""
    tc, f, pid = seen.cfg.technique, int(shot.frame), shot.player_id
    foot, cam, kp = seen.position(pid, f), seen.camera_at(f), seen.pose(pid, f)
    if shot.idx == 1:
        return [("serve_legality", np.nan, serve(seen, shot, kp, foot, cam, floors) if near else None)]
    z = shot.contact_z if np.isfinite(shot.contact_z) else seen.ball_height(f)  # the shot's fit, else the ball's
    low = bool(z < float(tc.low_ball_max_m))
    if not near:
        out = [("stationary_at_contact", np.nan, None)]
        out += [("contact_in_front", np.nan, None)] if shot.shot_type != "overhead" else []
        out += [("knee_vs_waist_bend", np.nan, None)] if low else []
        out += [("early_prep", np.nan, None)] if bounce_t is not None else []
    v = seen.velocity(pid, f)
    speed = float(np.hypot(*v)) if v is not None else np.nan
    real = speed <= seen.fastest  # a foot faster than any body: the value kept, no verdict (False for NaN too)
    if near:
        out = [("stationary_at_contact", speed, speed < float(tc.stationary_max_speed_mps) if real else None)]
    back = np.nan if v is None or foot is None else float(-(v @ body.net_facing(foot[1])))
    if real and back > float(tc.backpedal_min_speed_mps):
        faces = (
            np.nan
            if kp is None or not hasattr(cam, "project")
            else body.facing_sign(cam, kp, foot, body.net_facing(foot[1]), seen.conf, seen.half(pid))
        )
        out.append(("backpedal", back, None if not np.isfinite(faces) else bool(faces < 0)))  # turned away: none
    else:
        out.append(("backpedal", back, True if real and np.isfinite(back) else None))
    if not near:
        return out
    if shot.shot_type != "overhead":
        ahead, wrist = in_front(seen, shot, kp, foot, cam, to)
        ok = None if not abs(ahead) <= REACH_M else ahead >= float(tc.contact_front_min_m)  # beyond reach: no call
        out.append(("contact_in_front", ahead, ok if deep(seen, cam, wrist, shot.contact_z) else None))  # v2.18
    if low:  # clear of the limit by the reading's error band (SPEC v2.17)
        knee, limit = seen.knee(pid, f, foot) or (np.nan,) * 3, float(tc.low_ball_knee_max_deg)
        ok = None if not abs(knee[0] - limit) >= knee[2] else bool(knee[0] <= limit)
        ok = None if ok and not deep(seen, cam, foot, KNEE_Z_M) else ok  # SPEC v2.18: a straight leg's flag stands
        out.append(("knee_vs_waist_bend", knee[0], ok, knee[2]))
    if bounce_t is not None:
        out.append(("early_prep", *early_prep(seen, shot, bounce_t)))
    return out


def technique_targets(shots: pd.DataFrame, players: pd.DataFrame, bounces: pd.DataFrame, fps: float,
                      cfg: Config) -> pd.DataFrame:  # fmt: skip
    """(frame, player_id) pairs the checks read, every `stride` frames: the hitter and the other team's players within
    +- KNEE_S of each contact, and the near-side hitter's `technique.prep_s` before a groundstroke. `pba pose
    --technique` poses the ones still missing."""
    prep = float(cfg.technique.prep_s)
    w, p, st = round(KNEE_S * fps), round(prep * fps), stride(fps)
    ps = players.dropna(subset=["y"]).sort_values("frame")
    frames = ps.frame.to_numpy()
    shots = shots.sort_values("frame").reset_index(drop=True)
    wanted = set()
    for k, s in enumerate(shots.itertuples()):
        here = ps.iloc[np.searchsorted(frames, s.frame) : np.searchsorted(frames, s.frame, "right")]
        mine = here[here.player_id == s.player_id]
        near = bool(len(mine)) and float(mine.y.iloc[0]) < NET_Y_M
        start = s.frame - p if near and incoming(shots, bounces, k, near, prep) is not None else s.frame - w
        wanted |= {(f, s.player_id) for f in [*grid(start, s.frame + w, st), s.frame]}  # and the contact itself
        for q in here.player_id[here.team != s.team] if s.team in TEAMS else ():
            wanted |= {(f, q) for f in grid(s.frame - w, s.frame + w, st)}
    return pd.DataFrame(sorted(wanted), columns=["frame", "player_id"])


def technique_table(shots: pd.DataFrame, players: pd.DataFrame, pose: pd.DataFrame | None, bounces: pd.DataFrame,
                    floors: pd.DataFrame, camera_at, paddles: dict, cfg: Config, fps: float,
                    ball: pd.DataFrame | None = None, report: dict | None = None,
                    image_size: tuple | None = None) -> pd.DataFrame:  # fmt: skip
    """The `technique` table of SPEC 4.2 from the final shots, the players, the pose table (event and technique rows),
    the bounce events and the floor candidates (t, x, y), the camera of a frame, the paddle boxes per frame and the
    ball table (its physics-fit `z`, for a low ball); `report["builds"]` gets each player's `body.Build` (SPEC
    v2.16) as a dict. `image_size` (w, h): the frame's, whose bottom edge cuts boxes (SPEC v2.19, BOTTOM_CUT)."""
    if not len(shots) or not len(players):
        return conform(None, "technique")
    seen = Seen(players, pose, camera_at, paddles, cfg, fps, ball, image_size)
    if report is not None:
        report["builds"] = {p: {k: (round(v, 4) if v == v else None) if isinstance(v, float) else v
                                for k, v in vars(b).items()} for p, b in seen.builds.items()}  # fmt: skip
    rows, shots = [], shots.sort_values("frame").reset_index(drop=True)
    last, prep, recovery = {}, float(cfg.technique.prep_s), float(cfg.technique.recovery_s)  # player -> last contact
    for k, s in enumerate(shots.itertuples()):
        here = seen.at(int(s.frame))
        mine = here[here.player_id == s.player_id]
        near = bool(len(mine)) and float(mine.y.iloc[0]) < NET_Y_M
        checks = (
            hitter(seen, s, near, incoming(shots, bounces, k, near, prep), way(shots, bounces, k), floors)
            if len(mine)
            else ()
        )
        rows += [(s.shot_id, s.player_id, *row(c)) for c in checks]
        other = here[here.team != s.team] if s.team in TEAMS else here.iloc[:0]
        for q in other.player_id:  # both readiness checks are far-side checks too
            rows += [
                (s.shot_id, q, *row(c)) for c in readiness(seen, q, int(s.frame), s.t - last.get(q, -np.inf) < recovery)
            ]
        last[s.player_id] = s.t
    cols = ["shot_id", "player_id", "check", "value", "unit", "verdict", "keyframe_path", "band"]
    return conform(pd.DataFrame(rows, columns=cols), "technique")


def physical(check: str, value: float, fastest: float) -> bool:
    """Inside what a body can show (SPEC v2.16-v2.17: REACH_M, KNEE_RANGE, a foot up to `fastest` m/s); a caption shows
    "—" for a value outside, the table keeps it."""
    unit, knee = UNITS.get(check), KNEE_RANGE[0] <= value <= KNEE_RANGE[1]
    reach = abs(value) <= (REACH_M if check == "contact_in_front" else fastest if unit == "m/s" else np.inf)
    return bool(reach and (knee or unit != "deg"))


def row(check: tuple) -> tuple:
    """A check's (name, value, unit, verdict, keyframe_path, band) from (name, value, ok[, band]); a band only where
    finite (an out-of-range knee has none)."""
    name, value, ok, *band = check
    band = float(band[0]) if band and np.isfinite(band[0]) else np.nan
    return name, value, UNITS[name], VERDICT[ok], None, band


__all__ = ["TECH_SOURCE", "UNITS", "event_rows", "physical", "pose_near", "stride", "technique_table",
           "technique_targets"]  # fmt: skip
