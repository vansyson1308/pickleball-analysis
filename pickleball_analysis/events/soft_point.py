"""Continuous serve-setup and end-relaxation fields for `rally.decoder: soft` (SPEC v2.30, WP1).

Replaces the hard boolean gates of `events/point.py` (`all(deep) & any(back) & all(still)` over 4 bins,
and boolean `relaxed`) with smooth sigmoid scores and temporal averaging so 3 px player jitter causes
tiny continuous cost changes rather than binary flips.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import Config
from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M, NVZ_NEAR_Y_M

DEEP = (NET_Y_M - NVZ_NEAR_Y_M + NET_Y_M) / 2.0

# Soft transition widths (SI: metres, m/s)
SIGMA_LINE_M = 0.40
SIGMA_DEEP_M = 0.50
SIGMA_SPEED_MPS = 0.40
SIGMA_SPREAD_M = 0.50


def _sigmoid(x: np.ndarray | float) -> np.ndarray | float:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30.0, 30.0)))


@dataclass(frozen=True)
class SoftField:
    """Continuous setup score on a regular time grid per team."""

    bin_size: float
    b0: int
    times: np.ndarray  # bin center times
    team_scores: dict[str, np.ndarray]  # team -> smoothed setup score in [0, 1]
    team_side: dict[str, np.ndarray]  # team -> continuous far-side probability in [0, 1]


def build_setup_field(players: pd.DataFrame, cfg: Config) -> SoftField:
    """Compute smooth per-team setup scores over time."""
    size = float(cfg.rally.min_dead_s) / 8.0
    if players.empty:
        return SoftField(size, 0, np.zeros(0), {}, {})

    df = players[["t", "player_id", "team", "y", "speed"]].copy()
    df["b"] = np.floor(df["t"].to_numpy(dtype=float) / size).astype(int)
    g = (
        df.groupby(["b", "player_id"], sort=False)
        .agg(y=("y", "median"), speed=("speed", "mean"), team=("team", "first"))
        .reset_index()
    )
    y = g["y"].to_numpy(dtype=float)
    spd = np.nan_to_num(g["speed"].to_numpy(dtype=float), nan=0.0)
    line = float(cfg.rally.serve_line_m)
    v_max = float(cfg.technique.stationary_max_speed_mps)

    far_p = _sigmoid((y - NET_Y_M) / 0.50)
    # Distance behind baseline margin: >0 means within serve_line_m of baseline or behind it
    near_margin = line - y
    far_margin = y - (COURT_LENGTH_M - line)
    back_margin = np.where(y >= NET_Y_M, far_margin, near_margin)
    s_still = _sigmoid((v_max - spd) / SIGMA_SPEED_MPS)
    s_back = _sigmoid(back_margin / SIGMA_LINE_M) * s_still
    s_deep = _sigmoid((np.abs(y - NET_Y_M) - DEEP) / SIGMA_DEEP_M)

    g["s_deep"] = s_deep
    g["s_still"] = s_still
    g["s_back"] = s_back
    g["far_p"] = far_p

    b0, b1 = int(g["b"].min()), int(g["b"].max())
    nb = b1 - b0 + 1
    times = (np.arange(b0, b1 + 1, dtype=float) + 0.5) * size

    # Gaussian-like 5-bin kernel (~1.25 s support) for smooth temporal hold
    kernel = np.array([0.10, 0.22, 0.36, 0.22, 0.10], dtype=float)
    team_scores: dict[str, np.ndarray] = {}
    team_side: dict[str, np.ndarray] = {}
    for team, part in g.groupby("team", sort=False):
        if not isinstance(team, str):
            continue
        agg = part.groupby("b", sort=False).agg(
            deep=("s_deep", "min"),
            still=("s_still", "min"),
            back=("s_back", "max"),
            far=("far_p", "mean"),
        )
        raw = np.zeros(nb, dtype=float)
        side = np.full(nb, np.nan, dtype=float)
        idx = agg.index.to_numpy(dtype=int) - b0
        # Geometric-like product keeps score in [0, 1] and smooth wrt every player's x/y/speed
        raw[idx] = agg["deep"].to_numpy(float) * agg["still"].to_numpy(float) * agg["back"].to_numpy(float)
        side[idx] = agg["far"].to_numpy(float)
        # Forward/backward fill missing side values
        valid = np.flatnonzero(np.isfinite(side))
        if len(valid):
            side = np.interp(np.arange(nb), valid, side[valid])
        else:
            side = np.full(nb, 0.5)
        smooth = np.convolve(raw, kernel, mode="same")
        team_scores[team] = np.clip(smooth, 0.0, 1.0)
        team_side[team] = np.clip(side, 0.0, 1.0)

    return SoftField(size, b0, times, team_scores, team_side)


def candidate_setup_scores(
    times: np.ndarray, field: SoftField, cfg: Config
) -> tuple[np.ndarray, dict[str, np.ndarray], np.ndarray]:
    """Per candidate time:
    - setup_any[i] in [0, 1]: max smoothed setup score over the hold window [t - hold, t]
    - setup_by_team[team][i] in [0, 1]: team-specific setup score
    - setup_side_p[i] in [0, 1]: probability the setting-up team is on the far side (1)
    """
    n = len(times)
    if n == 0 or not field.team_scores or not cfg.rally.points:
        return np.zeros(n, dtype=float), {}, np.full(n, 0.5, dtype=float)

    hold = float(cfg.rally.min_dead_s) / 2.0
    size = field.bin_size
    nb = len(field.times)
    by_team: dict[str, np.ndarray] = {}

    for team, arr in field.team_scores.items():
        # Rolling max over the hold window (~4 bins) so a serve shortly after holding setup scores high
        win = max(1, int(round(hold / size)))
        # Pad and take smooth soft-max (logsumexp / max over causal window [t - hold, t])
        scores = np.zeros(n, dtype=float)
        for i, t in enumerate(times):
            hi = int(np.floor(t / size)) - field.b0
            lo = max(0, hi - win)
            hi_c = min(nb - 1, hi)
            if hi_c >= lo:
                scores[i] = float(arr[lo : hi_c + 1].max())
        by_team[team] = scores

    teams = sorted(by_team)
    stack = np.vstack([by_team[tm] for tm in teams])
    best_idx = np.argmax(stack, axis=0)
    setup_any = stack[best_idx, np.arange(n)]

    side_p = np.full(n, 0.5, dtype=float)
    for i, t in enumerate(times):
        b = int(np.clip(int(np.floor(t / size)) - field.b0, 0, nb - 1))
        tm = teams[int(best_idx[i])]
        side_p[i] = float(field.team_side[tm][b])

    return setup_any, by_team, side_p


def relax_scores(times: np.ndarray, players: pd.DataFrame, cfg: Config) -> np.ndarray:
    """Continuous post-contact relaxation score in [0, 1] (replaces boolean `point.relaxed`)."""
    n = len(times)
    if n == 0 or players.empty or not cfg.rally.points:
        return np.zeros(n, dtype=float)

    ordered = players.sort_values("t", kind="stable")
    clock = ordered["t"].to_numpy(dtype=float)
    x_arr = ordered["x"].to_numpy(dtype=float)
    y_arr = ordered["y"].to_numpy(dtype=float)
    pid_arr = ordered["player_id"].to_numpy()
    team_arr = ordered["team"].to_numpy()

    line = float(cfg.rally.serve_line_m)
    hold = float(cfg.rally.min_dead_s) / 2.0
    spread_thr = COURT_WIDTH_M - 2.0 * line
    out = np.zeros(n, dtype=float)

    for i, t in enumerate(times):
        i0 = int(np.searchsorted(clock, t, side="right"))
        i1 = int(np.searchsorted(clock, t + hold, side="right"))
        if i1 <= i0:
            continue
        # Last observation of each player in (t, t + hold]
        last_pos: dict[str, tuple[str, float, float]] = {}
        for k in range(i0, i1):
            pid = pid_arr[k]
            tm = team_arr[k]
            xk, yk = x_arr[k], y_arr[k]
            if np.isfinite(xk) and np.isfinite(yk):
                last_pos[str(pid)] = (str(tm), float(xk), float(yk))
        if not last_pos:
            continue
        max_off = max(max(-x - line, x - (COURT_WIDTH_M + line)) for _, x, _ in last_pos.values())
        off_s = float(_sigmoid(max_off / SIGMA_LINE_M))
        by_tm: dict[str, list[tuple[float, float]]] = {}
        for tm, x, y in last_pos.values():
            by_tm.setdefault(tm, []).append((x, y))
        max_sp = 0.0
        for pts in by_tm.values():
            if len(pts) == 2:
                d = float(np.hypot(pts[0][0] - pts[1][0], pts[0][1] - pts[1][1]))
                if d > max_sp:
                    max_sp = d
        sp_s = float(_sigmoid((max_sp - spread_thr) / SIGMA_SPREAD_M)) if max_sp > 0.0 else 0.0
        out[i] = max(off_s, sp_s)
    return out
