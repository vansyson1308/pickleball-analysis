"""Player-table assembly: pure tracklets, temporary foundation output, and RTS smoothing.

Phase 0 deliberately has no persistent identity solver. The foundation fallback names only
one continuous tracklet per slot; it never joins people across a break. M2a replaces it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config import Config, load_config
from ..geometry import NET_Y_M
from ..io.tables import conform
from . import kalman as kf
from .candidates import Candidate, filter_candidates, foot_observations, ground_covariances, in_play_area
from .interp import interpolate_gaps
from .tracklets import Tracklet, TrackletBuilder, split_on_appearance_change

__all__ = [
    "Candidate",
    "Observation",
    "PlayerTracker",
    "Tracklet",
    "TrackletBuilder",
    "build_players_table",
    "filter_candidates",
    "foot_observations",
    "ground_covariances",
    "in_play_area",
    "invariant_counts",
    "split_on_appearance_change",
]


@dataclass
class Observation:
    frame: int
    t: float
    player_id: str
    segment: int
    u: float
    v: float
    x: float
    y: float
    conf: float
    cov: np.ndarray | None = None


@dataclass
class PlayerTracker:
    """Foundation fallback only: two longest continuous tracklets per starting end."""

    cfg: Config
    mode: str = "doubles"
    frames: list[int] = field(default_factory=list)
    times: list[float] = field(default_factory=list)
    tracklets: list[Tracklet] = field(default_factory=list)
    loose: list[Tracklet] = field(default_factory=list)
    ids: dict[int, str] = field(default_factory=dict)
    _finished: bool = False

    def __post_init__(self) -> None:
        self.builder = TrackletBuilder(self.cfg)

    @property
    def per_side(self) -> int:
        return 1 if self.mode == "singles" else 2

    def update(self, frame: int, t: float, candidates: list[Candidate], persons: Sequence | None = None) -> None:
        self.frames.append(int(frame))
        self.times.append(float(t))
        self.builder.update(frame, t, candidates)

    def finish(self, ref_frames: Sequence[int] = (), rallies: Sequence[tuple[float, float]] = ()) -> None:
        if self._finished:
            return
        self._finished = True
        self.tracklets, self.loose = self.builder.finish()
        for side, team in enumerate(("A", "B")):
            tracks = [
                tr
                for tr in self.tracklets
                if (tr.xy[0][1] >= NET_Y_M) == bool(side) and in_play_area(np.array([tr.xy[0]]), 0.0, 0.0)[0]
            ]
            tracks.sort(key=lambda tr: (-len(tr), tr.start_t, tr.tid))
            chosen = sorted(tracks[: self.per_side], key=lambda tr: ((-1 if side == 0 else 1) * tr.xy[0][0], tr.tid))
            self.ids.update({tr.tid: f"{team}{i + 1}" for i, tr in enumerate(chosen)})

    def observations(self) -> list[Observation]:
        out = []
        for tr in self.tracklets:
            pid = self.ids.get(tr.tid)
            if pid is None:
                continue
            for k, frame in enumerate(tr.frames):
                x, y = tr.xy[k]
                # This fallback cannot follow end changes; never put a team on both ends.
                if (y >= NET_Y_M) != (pid[0] == "B"):
                    continue
                u, v = tr.uv[k]
                out.append(Observation(frame, tr.times[k], pid, tr.tid, u, v, x, y, tr.conf[k], tr.cov[k]))
        return out

    def to_frame(self, ref_frames: Sequence[int] = ()) -> pd.DataFrame:
        self.finish(ref_frames)
        return build_players_table(self.observations(), self.frames, self.times, self.cfg).reset_index(drop=True)


def invariant_counts(df: pd.DataFrame, max_speed: float, per_side: int, noise_m: float | None = None) -> dict[str, int]:
    """I1-I3 on a players table (SPEC §5.4): implied speed between consecutive rows of an id above max_speed * dt +
    `players.gate_noise_m`; an id twice in one frame; more than `per_side` ids per side or per team in a frame."""
    noise_m = float(load_config().players.gate_noise_m) if noise_m is None else noise_m
    out = {"I1_speed": 0, "I2_two_places": 0, "I3_per_side": 0, "I3_per_team": 0}
    if df is None or not len(df):
        return out
    pl = df.dropna(subset=["x", "y"])
    out["I2_two_places"] = int(pl.duplicated(["frame", "player_id"]).sum())
    for _, g in pl.sort_values("frame", kind="stable").groupby("player_id"):
        t = g["t"].to_numpy(float)
        xy = g[["x", "y"]].to_numpy(float)
        if len(t) > 1:
            d = np.hypot(*np.diff(xy, axis=0).T)
            out["I1_speed"] += int((d > max_speed * np.diff(t) + noise_m).sum())
    side = (pl["y"].to_numpy(float) >= NET_Y_M).astype(int)
    out["I3_per_side"] = int((pl.assign(_s=side).groupby(["frame", "_s"]).size() > per_side).sum())
    team = pl["player_id"].astype(str).str[0]
    out["I3_per_team"] = int((pl.assign(_t=team).groupby(["frame", "_t"]).size() > per_side).sum())
    return out


# ------------------------------------------------------------------------------------------------- output table
def build_players_table(
    observations: list[Observation],
    frames: Sequence[int],
    times: Sequence[float],
    cfg: Config,
    boxes: dict[int, np.ndarray] | None = None,
) -> pd.DataFrame:
    """Per player: segments (innovation-gated), RTS-smooth every frame of each segment, speed = |v| (never > max)."""
    sp = cfg.players
    all_frames = np.asarray(frames, dtype=np.int64)
    all_times = np.asarray(times, dtype=np.float64)
    order = np.argsort(all_frames, kind="stable")
    all_frames, all_times = all_frames[order], all_times[order]
    by_pid: dict[tuple[str, int], list[Observation]] = {}
    for o in observations:
        by_pid.setdefault((o.player_id, o.segment), []).append(o)
    parts: list[pd.DataFrame] = []  # column arrays per segment (no per-row Python objects: long sessions)
    for (pid, _), obs in sorted(by_pid.items()):
        obs.sort(key=lambda o: o.frame)
        for piece in plan_segments(obs, sp):
            parts.append(_plausible_rows(pid, piece, all_frames, all_times, sp))
    df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    if len(df):
        df = df.sort_values(["frame", "player_id"], kind="stable")
    return conform(df, "players")


def _r(o: Observation, sp: Config) -> np.ndarray:
    return np.eye(2) * float(sp.meas_sigma_min_m) ** 2 if o.cov is None else o.cov


def plan_segments(obs: list[Observation], sp: Config) -> list[list[Observation]]:
    """Split at long gaps or persistent innovation failures; drop isolated outliers."""
    if not obs:
        return []
    segments: list[list[Observation]] = []
    cur: list[Observation] = []
    pending: list[Observation] = []
    s = p = None

    def start(o: Observation):
        return kf.initial_state(np.array([o.x, o.y]), _r(o, sp), sp.init_speed_sigma_mps)

    for o in obs:
        last = cur[-1] if cur else None
        if last is None:
            cur, pending = [o], []
            s, p = start(o)
            continue
        ref = pending[-1] if pending else last
        if o.t - ref.t > sp.max_gap_s:
            segments.append(cur)
            for q in pending:  # held-back observations before a long gap: their own short segment
                segments.append([q])
            cur, pending = [o], []
            s, p = start(o)
            continue
        if o.t <= last.t:
            continue
        sp_, pp_ = kf.predict(s, p, o.t - last.t, sp.kalman_q)
        d2 = kf.mahalanobis2(sp_, pp_, np.array([o.x, o.y]), _r(o, sp))
        if d2 <= sp.gate_mahal_sigma**2:
            s, p = kf.update(sp_, pp_, np.array([o.x, o.y]), _r(o, sp))
            cur.append(o)
            pending = []  # isolated outliers: dropped
            continue
        pending.append(o)
        if o.t - pending[0].t + (o.t - ref.t) >= sp.jump_s:
            segments.append(cur)
            cur = [pending[0]]
            s, p = start(pending[0])
            for q in pending[1:]:
                sq, pq = kf.predict(s, p, q.t - cur[-1].t, sp.kalman_q)
                s, p = kf.update(sq, pq, np.array([q.x, q.y]), _r(q, sp))
                cur.append(q)
            pending = []
    segments.append(cur)
    return [seg for seg in segments if seg]


def _occlusion_bridge(boxes: dict[int, np.ndarray], max_gap_s: float, min_frac: float, margin_px: float = 2.0):
    """Gap test: the player was hidden behind someone nearer the camera. True when, on >= `min_frac` of the gap's
    frames, the linearly interpolated foot pixel lies inside a person box, at least `margin_px` above its bottom."""

    def bridge(prev: Observation, cur: Observation) -> bool:
        if cur.t - prev.t > max_gap_s:
            return False
        fr = np.arange(prev.frame + 1, cur.frame)
        if not len(fr):
            return True
        w = (fr - prev.frame) / float(cur.frame - prev.frame)
        u = prev.u + w * (cur.u - prev.u)
        v = prev.v + w * (cur.v - prev.v)
        hidden = 0
        for f, uu, vv in zip(fr, u, v, strict=True):
            b = boxes.get(int(f))
            if b is not None and len(b):
                inside = (b[:, 0] <= uu) & (uu <= b[:, 2]) & (b[:, 1] <= vv) & (vv < b[:, 3] - margin_px)
                hidden += bool(inside.any())
        return hidden >= min_frac * len(fr)

    return bridge


def _plausible_rows(
    pid: str, obs: list[Observation], all_frames: np.ndarray, all_times: np.ndarray, sp: Config
) -> pd.DataFrame:
    """Smoothed rows of one segment. Where the smoothed speed exceeds `max_speed_mps`, the segment is split at the
    observation gap containing the peak and each part is smoothed on its own (iteratively, parts always shrink).
    Speed is never clipped; a row that would still exceed the limit gets NaN speed (absolute guarantee)."""
    out: list[dict[str, np.ndarray]] = []
    stack = [obs]
    while stack:
        part = stack.pop()
        cols = _segment_rows(pid, part, all_frames, all_times, sp)
        i = int(np.nanargmax(cols["speed"])) if np.isfinite(cols["speed"]).any() else 0
        if not cols["speed"][i] > sp.max_speed_mps or len(part) < 2:
            out.append(cols)
            continue
        frames = np.array([o.frame for o in part])
        k = int(np.searchsorted(frames, cols["frame"][i], side="right"))
        k = min(max(k, 1), len(part) - 1)
        stack.extend([part[k:], part[:k]])
    df = pd.DataFrame({key: np.concatenate([c[key] for c in out]) for key in out[0]})
    speed = df["speed"].to_numpy(dtype=float)
    df["speed"] = np.where(speed <= sp.max_speed_mps, speed, np.nan)
    return df


def _segment_rows(
    pid: str, obs: list[Observation], all_frames: np.ndarray, all_times: np.ndarray, sp: Config
) -> dict[str, np.ndarray]:
    f = np.array([o.frame for o in obs], dtype=np.int64)
    sel = (all_frames >= f[0]) & (all_frames <= f[-1])
    qf, qt = all_frames[sel], all_times[sel]
    idx = np.searchsorted(qf, f)
    z = np.full((len(qf), 2), np.nan)
    r = np.zeros((len(qf), 2, 2))  # only measured rows are used by the Kalman update
    z[idx] = [[o.x, o.y] for o in obs]
    r[idx] = [_r(o, sp) for o in obs]
    s, _ = kf.rts_smooth(qt, z, r, sp.smooth_q, sp.init_speed_sigma_mps)
    uvc = np.array([[o.u, o.v, o.conf] for o in obs], dtype=float)
    filled, interp = interpolate_gaps(f, uvc, qf, len(qf))
    speed = np.hypot(s[:, 2], s[:, 3])  # |v| of the smoothed state; distance = sum(speed) * dt
    n = len(qf)
    interp = np.asarray(interp, dtype=bool)
    return {
        "frame": qf.astype(np.int64),
        "t": qt.astype(float),
        "player_id": np.full(n, pid, dtype=object),
        "team": np.full(n, pid[0], dtype=object),
        "u": filled[:, 0].astype(float),
        "v": filled[:, 1].astype(float),
        "x": s[:, 0].astype(float),
        "y": s[:, 1].astype(float),
        "speed": speed.astype(float),
        "conf": np.where(interp, np.nan, filled[:, 2]).astype(float),
        "interpolated": interp,
    }


def split_implausible(obs: list[Observation], max_speed_mps: float) -> list[list[Observation]]:
    """Split a frame-sorted track wherever consecutive samples imply a speed above `max_speed_mps` (no noise slack)."""
    if not obs:
        return []
    pieces: list[list[Observation]] = [[obs[0]]]
    for prev, cur in zip(obs[:-1], obs[1:], strict=True):
        dt = cur.t - prev.t
        dist = float(np.hypot(cur.x - prev.x, cur.y - prev.y))
        if dt <= 0 or dist > max_speed_mps * dt:
            pieces.append([cur])
        else:
            pieces[-1].append(cur)
    return pieces


def moving_average(values: np.ndarray, window: int) -> np.ndarray:
    """Centred moving average along axis 0 with truncated windows at the edges."""
    values = np.asarray(values, dtype=float)
    n = len(values)
    k = window // 2
    out = np.empty_like(values)
    for i in range(n):
        out[i] = values[max(0, i - k) : min(n, i + k + 1)].mean(axis=0)
    return out


def smoothed_speed(t: np.ndarray, xy: np.ndarray, window: int) -> np.ndarray:
    """|centred mean of step velocities| — never exceeds the largest raw step speed in the window."""
    n = len(t)
    speed = np.full(n, np.nan)
    if n < 2:
        return speed
    dt = np.diff(t)
    vel = np.diff(xy, axis=0) / np.where(dt > 0, dt, np.nan)[:, None]
    k = window // 2
    for i in range(n):
        lo, hi = max(0, i - k), min(n - 1, i + k)
        if hi <= lo:
            lo = max(0, i - 1)
            hi = lo + 1
        chunk = vel[lo:hi]
        chunk = chunk[np.isfinite(chunk).all(axis=1)]
        if len(chunk):
            speed[i] = float(np.linalg.norm(chunk.mean(axis=0)))
    return speed
