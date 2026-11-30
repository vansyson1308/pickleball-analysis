"""KPIs (SPEC §7). Movement (K15–K17) and the rally count since M0; M5 round 1 adds K1, K3, K4, K5, K11, K18, K19 and
K20 (`kpis.py`), round 2 the rest of the MVP eight (`shot_kpis.py`: K1 rates, K2, K6, K8, K10, K11 splits,
K12), round 3 K7, K9, K13, K14, K21 and K24 (`last_kpis.py`); M6 round 1 K22 / K23 from the technique table
(`technique_kpis.py`), null where no technique table was made."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..config import Config, ensure_config
from ..types import MatchData
from . import last_kpis, technique_kpis
from .kpis import rally_kpis, team_kpis
from .layout import empty_metrics, scalar
from .shot_kpis import player_kpis

__all__ = ["compute_metrics", "player_distance_m"]


def player_distance_m(track: pd.DataFrame, max_speed_mps: float, max_gap_frames: int) -> float:
    """Sum of smoothed step lengths; steps across track breaks (long gaps / gating jumps) are not counted."""
    if len(track) < 2:
        return 0.0
    tr = track.sort_values("frame")
    xy = tr[["x", "y"]].to_numpy(dtype=float)
    f = tr["frame"].to_numpy()
    t = tr["t"].to_numpy(dtype=float)
    step = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    dt = np.diff(t)
    ok = (np.diff(f) <= max_gap_frames + 1) & (dt > 0) & np.isfinite(step)
    ok &= step <= max_speed_mps * np.where(dt > 0, dt, 0.0) + 1e-9
    return float(step[ok].sum())


def _teams(match: MatchData) -> dict[str, list[str]]:
    """Team rosters: the configured ids plus every substitute id (A3, B3, ...) present in the players table."""
    teams = {k: list(v) for k, v in match.meta.teams().items()}
    players = match.players
    if players is not None and len(players):
        for pid in sorted(set(players["player_id"].astype(str)), key=lambda p: (p[0], int(p[1:]))):
            if pid[0] in teams and pid not in teams[pid[0]]:
                teams[pid[0]].append(pid)
    return teams


def _meta_block(match: MatchData) -> dict[str, Any]:
    info = match.info
    return {
        "video": info.get("video"),
        "fps": info.get("fps"),
        "duration_s": info.get("duration_s"),
        "mode": match.meta.mode,
        "teams": _teams(match),
        "team_names": match.meta.team_names,
        "first_server_team": match.meta.first_server_team,
        "scoring": match.meta.scoring,
        "game_to": match.meta.game_to,
        "milestone": "M1",
    }


def compute_metrics(match: MatchData, config: Config | None = None) -> dict[str, Any]:
    cfg = ensure_config(config)
    out = empty_metrics(_meta_block(match), _teams(match))
    calib = match.info.get("calibration")
    if isinstance(calib, dict):
        out["calibration"].update(calib)
    rallies = match.rallies
    out["match"]["n_rallies"]["count"] = int(len(rallies))
    players = match.players
    for pid, block in out["players"].items():
        track = players[players["player_id"] == pid] if len(players) else players
        if len(track) == 0:
            continue
        speeds = track["speed"].to_numpy(dtype=float)
        finite = speeds[np.isfinite(speeds)]
        block["K15_distance_m"] = scalar(
            player_distance_m(
                track,
                float(cfg.players.max_speed_mps),
                int(round(float(cfg.players.max_gap_s) * float(match.info.get("fps") or 0.0))),
            )
        )
        block["K16_max_speed_mps"] = scalar(float(finite.max()) if len(finite) else None)
        if len(rallies):
            t = track["t"].to_numpy(dtype=float)
            in_rally = np.zeros(len(track), dtype=bool)
            for r in rallies.itertuples(index=False):
                in_rally |= (t >= float(r.t_start)) & (t <= float(r.t_end))
            sel = speeds[in_rally & np.isfinite(speeds)]
            block["K17_avg_speed_in_rally_mps"] = scalar(float(sel.mean()) if len(sel) else None)
    if len(rallies):
        teams = _teams(match)
        rally_kpis(match, teams, cfg, out)
        team_kpis(match, teams, cfg, out)
        player_kpis(match, teams, cfg, out)
        last_kpis.fill(match, teams, cfg, out)
    technique_kpis.fill(match.technique, out)
    return out
