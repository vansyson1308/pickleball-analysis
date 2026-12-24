"""Game state v1 (`game_state.json`, SPEC v2.30, API_CONTRACT "game state v1", R2 WP2).

A pure function of a run's tables: columnar tracks for players and ball (with marks `o` observed,
`i` interpolated, `p` predicted from the fitted flight), events with posterior `p` and `why`,
shots, and rallies. Rounded for compactness (metres 0.01, pixels 0.1, seconds 0.001, p 0.01);
no NaN or Infinity (missing values are JSON null).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pandas as pd

from .config import Config, ensure_config
from .geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M, NVZ_FAR_Y_M, NVZ_NEAR_Y_M
from .io.tables import conform
from .io.writers import read_table
from .types import MatchData

STATE_FILE = "game_state.json"
BALL_MARK = {"det": "o", "interp": "i", "fit": "p"}


def _r(val: Any, digits: int) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        x = float(val)
    except (TypeError, ValueError):
        return None
    return round(x, digits) if math.isfinite(x) else None


def _s(val: Any) -> str | None:
    if val is None or (isinstance(val, float) and not math.isfinite(val)):
        return None
    if val is pd.NA:
        return None
    s = str(val)
    return None if not s or s.lower() == "nan" else s


def _parse_attrs(val: Any) -> dict[str, Any]:
    if isinstance(val, dict):
        return val
    if not isinstance(val, str) or not val.strip():
        return {}
    try:
        parsed = json.loads(val)
        return parsed if isinstance(parsed, dict) else {}
    except ValueError:
        return {}


def _roster_names(md: MatchData, names: dict[str, str] | None = None) -> dict[str, str]:
    out: dict[str, str] = {}
    if md.meta and md.meta.roster:
        entries = md.meta.roster.entries
        if isinstance(entries, dict):
            for pid, entry in entries.items():
                nm = getattr(entry, "name", None)
                if nm:
                    out[str(pid)] = str(nm)
        else:
            for entry in entries:
                pid = getattr(entry, "player_id", None)
                nm = getattr(entry, "name", None)
                if pid and nm:
                    out[str(pid)] = str(nm)
    if names:
        for pid, nm in names.items():
            if nm:
                out[str(pid)] = str(nm)
    return out


def _rally_why(r: Any) -> str:
    er = _s(getattr(r, "end_reason", None))
    if er:
        return er
    flags_raw = getattr(r, "review_flags", None)
    if isinstance(flags_raw, str) and flags_raw.strip():
        try:
            fl = json.loads(flags_raw)
            if isinstance(fl, list) and fl:
                return str(fl[0])
        except ValueError:
            pass
    return "unknown"


def _event_why(etype: str, attrs: dict[str, Any], rally_why_by_id: dict[int, str], rid: int | None) -> str:
    w = _s(attrs.get("why"))
    if w:
        return w
    if etype == "rally_end":
        er = _s(attrs.get("end_reason"))
        if er:
            return er
        if rid is not None and rid in rally_why_by_id:
            return rally_why_by_id[rid]
        return "rally_end"
    return etype


def build_game_state(
    md: MatchData,
    config: Config | dict[str, Any] | None = None,
    names: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build the game_state v1 document as a pure function of `md`'s tables and `md.info`."""
    cfg = ensure_config(config)
    info = md.info or {}
    fps = float(info["fps"])
    image_size = [int(info["image_size"][0]), int(info["image_size"][1])]
    n_frames = int(info["n_frames"])
    duration_s = round(float(info["duration_s"]), 3)
    trust_p = round(float(cfg.report.get("trust_p", 0.8)), 2)

    players_df = md.players if md.players is not None else pd.DataFrame()
    ball_df = md.ball if md.ball is not None else pd.DataFrame()
    events_df = md.events if md.events is not None else pd.DataFrame()
    shots_df = md.shots if md.shots is not None else pd.DataFrame()
    rallies_df = md.rallies if md.rallies is not None else pd.DataFrame()

    name_map = _roster_names(md, names)
    player_ids = sorted(str(pid) for pid in players_df["player_id"].dropna().unique()) if len(players_df) else []
    players_list = [{"id": pid, "team": pid[0], "name": name_map.get(pid)} for pid in player_ids]

    tracks: dict[str, dict[str, list[Any]]] = {}
    if len(players_df):
        for pid in player_ids:
            grp = players_df[players_df["player_id"] == pid].sort_values("frame", kind="stable")
            interp = grp["interpolated"].astype(bool).tolist() if "interpolated" in grp.columns else [False] * len(grp)
            tracks[pid] = {
                "frame": [int(f) for f in grp["frame"].tolist()],
                "u": [_r(v, 1) for v in grp["u"].tolist()],
                "v": [_r(v, 1) for v in grp["v"].tolist()],
                "x": [_r(v, 2) for v in grp["x"].tolist()],
                "y": [_r(v, 2) for v in grp["y"].tolist()],
                "mark": ["i" if fl else "o" for fl in interp],
            }

    if len(ball_df):
        b_sorted = ball_df.sort_values("frame", kind="stable")
        ball_obj = {
            "frame": [int(f) for f in b_sorted["frame"].tolist()],
            "u": [_r(v, 1) for v in b_sorted["u"].tolist()],
            "v": [_r(v, 1) for v in b_sorted["v"].tolist()],
            "x": [_r(v, 2) for v in b_sorted["x"].tolist()],
            "y": [_r(v, 2) for v in b_sorted["y"].tolist()],
            "z": [_r(v, 2) for v in b_sorted["z"].tolist()],
            "mark": [BALL_MARK.get(str(s), "o") for s in b_sorted["source"].tolist()],
        }
    else:
        ball_obj = {"frame": [], "u": [], "v": [], "x": [], "y": [], "z": [], "mark": []}

    rallies_list: list[dict[str, Any]] = []
    rally_spans: list[tuple[int, float, float]] = []
    rally_why_by_id: dict[int, str] = {}
    if len(rallies_df):
        for r in rallies_df.itertuples(index=False):
            rid = int(r.rally_id)
            ts = float(r.t_start)
            te = float(r.t_end)
            why_s = _rally_why(r)
            rally_spans.append((rid, ts, te))
            rally_why_by_id[rid] = why_s
            n_sh = getattr(r, "n_shots", 0)
            rallies_list.append(
                {
                    "id": rid,
                    "t_start": round(ts, 3),
                    "t_end": round(te, 3),
                    "server_id": _s(getattr(r, "server_id", None)),
                    "receiver_id": _s(getattr(r, "receiver_id", None)),
                    "winner_team": _s(getattr(r, "winner_team", None)),
                    "end_reason": _s(getattr(r, "end_reason", None)),
                    "why": why_s,
                    "score_before": _s(getattr(r, "score_before", None)),
                    "score_after": _s(getattr(r, "score_after", None)),
                    "n_shots": int(n_sh) if (n_sh is not None and not pd.isna(n_sh)) else 0,
                }
            )

    def _find_rally_id(t_val: float, attrs: dict[str, Any]) -> int | None:
        raw_rid = attrs.get("rally_id")
        if raw_rid is not None and not pd.isna(raw_rid):
            return int(raw_rid)
        for rid, ts, te in rally_spans:
            if ts - 0.01 <= t_val <= te + 0.01:
                return rid
        return None

    events_list: list[dict[str, Any]] = []
    if len(events_df):
        for idx_i, e in enumerate(events_df.itertuples(index=False), start=1):
            attrs = _parse_attrs(getattr(e, "attrs", None))
            etype = str(e.type)
            t_val = float(e.t)
            rid = _find_rally_id(t_val, attrs)
            eid_raw = getattr(e, "event_id", idx_i)
            eid = int(eid_raw) if (eid_raw is not None and not pd.isna(eid_raw)) else idx_i
            p_val = _r(getattr(e, "conf", None), 2)
            if p_val is not None:
                p_val = min(1.0, max(0.0, p_val))
            events_list.append(
                {
                    "id": eid,
                    "type": etype,
                    "frame": int(e.frame),
                    "t": round(t_val, 3),
                    "player_id": _s(getattr(e, "player_id", None)),
                    "x": _r(getattr(e, "x", None), 2),
                    "y": _r(getattr(e, "y", None), 2),
                    "z": _r(getattr(e, "z", None), 2),
                    "p": p_val,
                    "why": _event_why(etype, attrs, rally_why_by_id, rid),
                    "rally_id": rid,
                }
            )

    shots_list: list[dict[str, Any]] = []
    if len(shots_df):
        for s in shots_df.itertuples(index=False):
            lx = _r(getattr(s, "landing_x", None), 2)
            ly = _r(getattr(s, "landing_y", None), 2)
            landing = [lx, ly] if (lx is not None and ly is not None) else None
            p_val = _r(getattr(s, "confidence", None), 2)
            if p_val is not None:
                p_val = min(1.0, max(0.0, p_val))
            shots_list.append(
                {
                    "id": int(s.shot_id),
                    "rally_id": int(s.rally_id),
                    "idx": int(s.idx),
                    "player_id": _s(getattr(s, "player_id", None)),
                    "frame": int(s.frame),
                    "t": round(float(s.t), 3),
                    "type": _s(getattr(s, "shot_type", None)) or "unknown",
                    "speed_mps": _r(getattr(s, "speed_out", None), 1),
                    "apex_m": _r(getattr(s, "apex_z", None), 2),
                    "net_clearance_m": _r(getattr(s, "net_clearance", None), 2),
                    "landing": landing,
                    "p": p_val,
                }
            )

    return {
        "schema": "pba.game_state",
        "version": 1,
        "fps": fps,
        "n_frames": n_frames,
        "duration_s": duration_s,
        "image_size": image_size,
        "court": {
            "width_m": round(COURT_WIDTH_M, 4),
            "length_m": round(COURT_LENGTH_M, 4),
            "net_y_m": round(NET_Y_M, 4),
            "nvz_y_m": [round(NVZ_NEAR_Y_M, 4), round(NVZ_FAR_Y_M, 4)],
        },
        "trust_p": trust_p,
        "players": players_list,
        "tracks": tracks,
        "ball": ball_obj,
        "events": events_list,
        "shots": shots_list,
        "rallies": rallies_list,
    }


def write_game_state(
    md: MatchData,
    out_dir: str | Path,
    config: Config | dict[str, Any] | None = None,
    names: dict[str, str] | None = None,
) -> Path:
    """Write `out_dir/game_state.json` (UTF-8, compact, allow_nan=False) and return its path."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    doc = build_game_state(md, config=config, names=names)
    path = out / STATE_FILE
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    return path


def load_game_state(path_or_run_dir: str | Path) -> dict[str, Any]:
    """Load `game_state.json` from a file path or a run directory."""
    p = Path(path_or_run_dir)
    target = p / STATE_FILE if p.is_dir() else p
    return json.loads(target.read_text(encoding="utf-8"))


def _read_optional_table(run_dir: Path, name: str) -> pd.DataFrame:
    try:
        return read_table(run_dir, name)
    except FileNotFoundError:
        return conform(None, name)


def write_game_state_from_dir(run_dir: str | Path, config: Config | dict[str, Any] | None = None) -> Path:
    """Reconstruct `MatchData` from a run directory's tables + `run.json`/`metrics.json` and write `game_state.json`."""
    from .io.roster import parse_meta
    from .report.trends import roster_names

    out = Path(run_dir)
    run_meta = json.loads((out / "run.json").read_text(encoding="utf-8")) if (out / "run.json").is_file() else {}
    metrics = json.loads((out / "metrics.json").read_text(encoding="utf-8")) if (out / "metrics.json").is_file() else {}
    players = _read_optional_table(out, "players")
    ball = _read_optional_table(out, "ball")
    events = _read_optional_table(out, "events")
    shots = _read_optional_table(out, "shots")
    rallies = _read_optional_table(out, "rallies")

    fps = float(run_meta.get("fps_source") or (metrics.get("meta") or {}).get("fps") or 30.0)
    img_sz = run_meta.get("image_size") or [1920, 1080]
    n_frames = int(
        run_meta.get("frames_total")
        or run_meta.get("n_frames")
        or (int(players["frame"].max()) + 1 if len(players) else 0)
    )
    dur_s = float(
        run_meta.get("duration_s") or (metrics.get("meta") or {}).get("duration_s") or (n_frames / max(fps, 1e-6))
    )
    meta = parse_meta(run_meta.get("match_meta") or {})
    md = MatchData(
        players=players,
        ball=ball,
        events=events,
        shots=shots,
        rallies=rallies,
        meta=meta,
        info={"fps": fps, "image_size": [int(img_sz[0]), int(img_sz[1])], "n_frames": n_frames, "duration_s": dur_s},
    )
    names = roster_names(out)
    return write_game_state(md, out, config=config, names=names)
