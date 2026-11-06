"""M0 player tracker: court-gated candidates, up to N slots per side, speed-gated assignment.

Fixes upstream defects:
- #2: foot points outside the court + margins are rejected, never clipped onto the court.
- #3 (partially): up to 2 players per side (doubles) instead of top-most/bottom-most.
- #5: own tracker (no `supervision`); identities follow positions via assignment, never list order.
- #9: gaps are interpolated only between known samples (track.interp).
Full doubles identity handling (side switches, re-ID, Kalman/RTS) is milestone M2.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config import Config
from ..geometry import NET_Y_M, in_court_mask
from ..io.tables import conform
from .interp import contiguous_runs, interpolate_gaps

MAX_CANDIDATES_PER_SIDE = 6


@dataclass
class Candidate:
    x: float
    y: float
    u: float
    v: float
    conf: float


@dataclass(eq=False)
class _Slot:
    player_id: str
    last_xy: np.ndarray | None = None
    last_t: float = -np.inf
    segment: int = -1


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


def filter_candidates(
    foot_uv: np.ndarray, foot_xy: np.ndarray, confs: Sequence[float], margin_side_m: float, margin_back_m: float
) -> list[Candidate]:
    """Keep persons whose foot point maps inside the court expanded by the margins (no clipping)."""
    foot_xy = np.asarray(foot_xy, dtype=float).reshape(-1, 2)
    keep = in_court_mask(foot_xy, margin_side_m, margin_back_m)
    return [
        Candidate(
            float(foot_xy[i, 0]), float(foot_xy[i, 1]), float(foot_uv[i][0]), float(foot_uv[i][1]), float(confs[i])
        )
        for i in np.flatnonzero(keep)
    ]


class SideTracker:
    """Tracks up to len(player_ids) players on one side of the net."""

    def __init__(self, player_ids: Sequence[str], max_speed_mps: float, gate_noise_m: float, max_lost_s: float) -> None:
        self.slots = [_Slot(pid) for pid in player_ids]
        self.max_speed = float(max_speed_mps)
        self.gate_noise = float(gate_noise_m)
        self.max_lost = float(max_lost_s)
        self._segments = itertools.count()

    def _active(self, slot: _Slot, t: float) -> bool:
        return slot.last_xy is not None and (t - slot.last_t) <= self.max_lost

    def update(self, frame: int, t: float, cands: list[Candidate]) -> list[Observation]:
        cands = sorted(cands, key=lambda c: c.conf, reverse=True)[:MAX_CANDIDATES_PER_SIDE]
        pts = np.array([[c.x, c.y] for c in cands], dtype=float).reshape(-1, 2)
        active = [s for s in self.slots if self._active(s, t)]
        assignment = self._assign(active, pts, t)
        used = set(assignment.values())
        out: list[Observation] = []
        for slot, ci in assignment.items():
            out.append(self._commit(slot, cands[ci], frame, t, new_segment=False))
        free = [s for s in self.slots if not self._active(s, t)]
        for ci, cand in enumerate(cands):
            if ci in used or not free:
                continue
            if any(np.hypot(cand.x - o.x, cand.y - o.y) < self.gate_noise for o in out):
                continue  # duplicate box of an already tracked player
            out.append(self._commit(free.pop(0), cand, frame, t, new_segment=True))
        return out

    def _assign(self, active: list[_Slot], pts: np.ndarray, t: float) -> dict[_Slot, int]:
        """Brute-force optimal assignment: maximise matches, then minimise total distance; speed-gated."""
        if not active or len(pts) == 0:
            return {}
        options: list[list[int | None]] = []
        for slot in active:
            assert slot.last_xy is not None
            dt = max(t - slot.last_t, 1e-6)
            gate = self.max_speed * dt + self.gate_noise
            d = np.linalg.norm(pts - slot.last_xy, axis=1)
            options.append([None] + [int(i) for i in np.flatnonzero(d <= gate)])
        best: tuple[int, float] | None = None
        best_combo: tuple[int | None, ...] = ()
        for combo in itertools.product(*options):
            chosen = [c for c in combo if c is not None]
            if len(chosen) != len(set(chosen)):
                continue
            cost = sum(
                float(np.linalg.norm(pts[c] - s.last_xy))
                for s, c in zip(active, combo, strict=True)
                if c is not None  # type: ignore[operator]
            )
            key = (-len(chosen), cost)
            if best is None or key < best:
                best, best_combo = key, combo
        return {s: c for s, c in zip(active, best_combo, strict=True) if c is not None}

    def _commit(self, slot: _Slot, c: Candidate, frame: int, t: float, new_segment: bool) -> Observation:
        if new_segment or slot.segment < 0:
            slot.segment = next(self._segments)
        slot.last_xy = np.array([c.x, c.y])
        slot.last_t = t
        return Observation(frame, t, slot.player_id, slot.segment, c.u, c.v, c.x, c.y, c.conf)


@dataclass
class PlayerTracker:
    cfg: Config
    mode: str = "doubles"
    observations: list[Observation] = field(default_factory=list)
    frames: list[int] = field(default_factory=list)
    times: list[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        pc = self.cfg.players
        n = int(pc.per_side_singles if self.mode == "singles" else pc.per_side_doubles)
        ids_a = [f"A{i + 1}" for i in range(n)]
        ids_b = [f"B{i + 1}" for i in range(n)]
        args = (float(pc.max_speed_mps), float(pc.gate_noise_m), float(pc.max_lost_s))
        # M0 convention: team A starts on the near side (camera end). Proper team-at-first-serve is M2/M4.
        self.near = SideTracker(ids_a, *args)
        self.far = SideTracker(ids_b, *args)

    def update(self, frame: int, t: float, candidates: list[Candidate]) -> None:
        self.frames.append(int(frame))
        self.times.append(float(t))
        near = [c for c in candidates if c.y < NET_Y_M]
        far = [c for c in candidates if c.y >= NET_Y_M]
        self.observations.extend(self.near.update(frame, t, near))
        self.observations.extend(self.far.update(frame, t, far))

    def to_frame(self) -> pd.DataFrame:
        return build_players_table(self.observations, self.frames, self.times, self.cfg)


def build_players_table(
    observations: list[Observation], frames: Sequence[int], times: Sequence[float], cfg: Config
) -> pd.DataFrame:
    """Interpolate short gaps, smooth, and compute speed per player track segment."""
    pc = cfg.players
    max_gap = int(pc.max_gap_frames)
    window = max(1, int(pc.smooth_window))
    all_frames = np.asarray(frames, dtype=np.int64)
    all_times = np.asarray(times, dtype=np.float64)
    order = np.argsort(all_frames, kind="stable")
    all_frames, all_times = all_frames[order], all_times[order]
    rows: list[dict] = []
    by_key: dict[tuple[str, int], list[Observation]] = {}
    for o in observations:
        by_key.setdefault((o.player_id, o.segment), []).append(o)
    max_speed = float(pc.max_speed_mps)
    pieces: list[tuple[str, list[Observation]]] = []
    for (pid, _seg), obs in by_key.items():
        obs.sort(key=lambda o: o.frame)
        pieces.extend((pid, piece) for piece in split_implausible(obs, max_speed))
    for pid, obs in sorted(pieces, key=lambda kv: (kv[0], kv[1][0].frame)):
        f = np.array([o.frame for o in obs], dtype=np.int64)
        vals = np.array([[o.u, o.v, o.x, o.y, o.conf] for o in obs], dtype=float)
        sel = (all_frames >= f[0]) & (all_frames <= f[-1])
        qf, qt = all_frames[sel], all_times[sel]
        filled, interp = interpolate_gaps(f, vals, qf, max_gap)
        ok = np.isfinite(filled[:, 2])
        for a, b in contiguous_runs(ok):
            rows.extend(_run_rows(pid, qf[a:b], qt[a:b], filled[a:b], interp[a:b], window))
    df = pd.DataFrame(rows)
    if len(df):
        df = df.sort_values(["frame", "player_id"], kind="stable")
    return conform(df, "players")


def split_implausible(obs: list[Observation], max_speed_mps: float) -> list[list[Observation]]:
    """Split a frame-sorted track wherever consecutive samples imply a speed above `max_speed_mps`.

    The assignment gate allows `gate_noise_m` of slack for foot-point noise; over a detection gap that slack would
    let interpolation invent physically impossible motion. Pieces are interpolated and smoothed independently, so no
    reported speed is derived from an implausible step (the check stays: speed is never clipped).
    """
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
    vel = np.diff(xy, axis=0) / np.where(dt > 0, dt, np.nan)[:, None]  # vel[j] = step into sample j+1
    k = window // 2
    for i in range(n):
        lo, hi = max(0, i - k), min(n - 1, i + k)
        if hi <= lo:  # window 1: the single step into (or, at the start, out of) sample i
            lo = max(0, i - 1)
            hi = lo + 1
        chunk = vel[lo:hi]
        chunk = chunk[np.isfinite(chunk).all(axis=1)]
        if len(chunk):
            speed[i] = float(np.linalg.norm(chunk.mean(axis=0)))
    return speed


def _run_rows(
    pid: str, frames: np.ndarray, times: np.ndarray, vals: np.ndarray, interp: np.ndarray, window: int
) -> list[dict]:
    xy_s = moving_average(vals[:, 2:4], window)
    speed = smoothed_speed(times, vals[:, 2:4], window)
    team = pid[0]
    return [
        {
            "frame": int(frames[i]),
            "t": float(times[i]),
            "player_id": pid,
            "team": team,
            "u": float(vals[i, 0]),
            "v": float(vals[i, 1]),
            "x": float(xy_s[i, 0]),
            "y": float(xy_s[i, 1]),
            "speed": float(speed[i]),
            "conf": float("nan") if interp[i] else float(vals[i, 4]),
            "interpolated": bool(interp[i]),
        }
        for i in range(len(frames))
    ]
