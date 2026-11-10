"""Roster identity followed by uncertainty-aware RTS output and physical invariants."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from types import SimpleNamespace

import numpy as np
import pandas as pd

from ..config import Config, load_config
from ..geometry import NET_Y_M
from ..io.tables import conform
from . import kalman as kf
from .candidates import Candidate as Candidate
from .candidates import filter_candidates as filter_candidates
from .candidates import foot_observations as foot_observations
from .candidates import ground_covariances as ground_covariances
from .candidates import in_play_area
from .identity import warning
from .interp import interpolate_gaps
from .tracklets import TrackletBuilder
from .tracklets import split_on_appearance_change as split_on_appearance_change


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


def track_players(frames, candidates, cfg, roster, mode, fps, timeline, rallies, *, resets=None, source_tracks=None):
    """The three stages: pure tracklets, bounded roster assignment, and physical rows."""
    from .identity import assign, propose, segment_tracks

    if source_tracks is None:
        builder = TrackletBuilder(cfg)
        for fd, row in candidates:
            builder.update(fd.frame, fd.t, row)
        tracks, loose = builder.finish()
        source_tracks = tracks + loose
    proposal = roster or propose(
        segment_tracks(source_tracks, cfg.players), cfg.players, 1 if mode == "singles" else 2, rallies, timeline
    )
    boundaries = [f / fps for e in proposal.entries for f in (e.frame,)]
    boundaries += rallies.t_start.tolist() + rallies.t_end.tolist()
    tracks = segment_tracks(source_tracks, cfg.players, boundaries)
    ids, confidence, warnings = assign(tracks, proposal, timeline, cfg.players)
    # Only an explicit correction may break an already emitted trajectory.
    # Repeated roster confirmations retain the ordinary physical continuity.
    resets = resets or {}
    observations = [
        Observation(
            f,
            tr.times[k],
            ids[tr.tid][0],
            bisect_right(resets.get(ids[tr.tid][0], ()), f),
            *tr.uv[k],
            *tr.xy[k],
            tr.conf[k],
            tr.cov[k],
        )
        for tr in tracks
        if tr.tid in ids and not ids[tr.tid][0].startswith("_")
        for k, f in enumerate(tr.frames)
        if f >= ids[tr.tid][1]
    ]
    df = build_players_table(observations, [f.frame for f in frames], [f.t for f in frames], cfg)
    if len(df):
        keep = in_play_area(df[["x", "y"]].to_numpy(), *cfg.players.row_margin_m)
        df = df[keep].assign(_side=lambda d: d.y >= NET_Y_M)
        per_side = 1 if mode == "singles" else 2
        df = df.sort_values(["frame", "conf", "player_id"], ascending=[True, False, True])
        df = df.groupby(["frame", "team"], sort=False).head(per_side)
        df = df.groupby(["frame", "_side"], sort=False).head(per_side).drop(columns="_side")
    for pid, group in df.sort_values("frame").groupby("player_id"):
        # A hard re-anchor is an explicit identity boundary, not an automatic
        # motion link. Keep its rows; invariant_counts still reports any jump.
        for _, part in group.groupby(np.searchsorted(resets.get(pid, ()), group.frame, side="right")):
            valid = kf.reachable(
                part[["t", "x", "y"]].to_numpy(float), cfg.players.max_speed_mps, cfg.players.gate_noise_m
            )
            if not valid.all():
                bad = part[~valid]
                warnings.append(warning(pid, bad.frame.tolist(), "physically inconsistent rows rejected"))
                df = df.drop(index=bad.index)
    tracker = SimpleNamespace(
        cfg=cfg,
        proposal=proposal,
        tracklets=tracks,
        ids=ids,
        confidence=confidence,
        warnings=warnings,
        source_tracks=source_tracks,
    )
    return df.sort_values(["frame", "player_id"]).reset_index(drop=True), tracker


def invariant_counts(df: pd.DataFrame, max_speed: float, per_side: int, noise_m: float | None = None) -> dict[str, int]:
    """I1-I3 on a players table (SPEC §5.4): implied speed between consecutive rows of an id above max_speed * dt +
    `players.gate_noise_m`; an id twice in one frame; more than `per_side` ids per side or per team in a frame."""
    noise_m = float(load_config().players.gate_noise_m) if noise_m is None else noise_m
    out = {"I1_speed": 0, "I2_two_places": 0, "I3_per_side": 0, "I3_per_team": 0}
    if df is None or not len(df):
        return out
    pl = df.dropna(subset=["x", "y"])
    out["I2_two_places"] = int(pl.duplicated(["frame", "player_id"]).sum())
    steps = pl.sort_values("frame", kind="stable").groupby("player_id")[["t", "x", "y"]].diff()
    out["I1_speed"] = int((np.hypot(steps.x, steps.y) > max_speed * steps.t + noise_m).sum())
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
) -> pd.DataFrame:
    """Per player: segments (innovation-gated), RTS-smooth every frame of each segment, speed = |v| (never > max)."""
    all_frames = np.asarray(frames, dtype=np.int64)
    all_times = np.asarray(times, dtype=np.float64)
    order = np.argsort(all_frames, kind="stable")
    all_frames, all_times = all_frames[order], all_times[order]
    by_pid: dict[tuple[str, int], list[Observation]] = {}
    for o in observations:
        by_pid.setdefault((o.player_id, o.segment), []).append(o)
    parts: list[pd.DataFrame] = []  # column arrays per segment (no per-row Python objects: long sessions)
    for (pid, _), obs in sorted(by_pid.items()):
        unique = {}
        for o in sorted(obs, key=lambda o: (o.frame, -o.conf)):
            unique.setdefault(o.frame, o)
        obs = list(unique.values())
        for piece in plan_segments(obs, cfg.players, all_frames):
            parts.append(_plausible_rows(pid, piece, all_frames, all_times, cfg.players))
    df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    if len(df):
        df = df.sort_values(["frame", "player_id"], kind="stable")
    return conform(df, "players")


def _r(o: Observation, sp: Config) -> np.ndarray:
    return np.eye(2) * float(sp.meas_sigma_min_m) ** 2 if o.cov is None else o.cov


def plan_segments(obs: list[Observation], sp: Config, frames: np.ndarray) -> list[list[Observation]]:
    """Split long gaps and jumps outside the measurement uncertainty envelope."""
    if not obs:
        return []
    # L1 already rejects isolated measurement outliers. Re-check physical reach
    # between identity-linked pieces here; never smooth across an impossible jump.
    pieces = [[obs[0]]]
    gaps = np.diff(np.searchsorted(frames, [o.frame for o in obs])) > 1
    for previous, current, gap in zip(obs[:-1], obs[1:], gaps, strict=True):
        dt = current.t - previous.t
        distance = np.hypot(current.x - previous.x, current.y - previous.y)
        noise = sp.gate_noise_m + sp.gate_sigma_k * np.sqrt(
            np.linalg.eigvalsh(_r(previous, sp) + _r(current, sp)).max()
        )
        # No measurement exists inside a gap: uncertainty can re-link an id,
        # but must not justify inventing motion above the configured speed limit.
        noise = 0.0 if gap else noise
        if dt > sp.max_gap_s or distance > sp.max_speed_mps * dt + noise:
            pieces.append([])
        if dt > 0:
            pieces[-1].append(current)
    return pieces


def _plausible_rows(
    pid: str, obs: list[Observation], all_frames: np.ndarray, all_times: np.ndarray, sp: Config
) -> pd.DataFrame:
    """Split and re-smooth at excessive velocity peaks; residual excessive speeds are unknown, never clipped."""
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
    s, _ = kf.rts_smooth(qt, z, r, sp.smooth_q, (sp.max_speed_mps / sp.gate_mahal_sigma))
    uvc = np.array([[o.u, o.v, o.conf] for o in obs], dtype=float)
    # Ground uncertainty lowers the confidence of an assigned observation, never its row coverage.
    uvc[:, 2] *= sp.gate_noise_m**2 / (sp.gate_noise_m**2 + np.linalg.eigvalsh(r[idx])[:, -1])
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
