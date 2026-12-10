"""Jitter-invariant continuous-feature contact scorer for `rally.decoder: soft` (SPEC v2.30, WP1 Attempt 2).

Removes all 3-D fit residual/sigma/`conf` features (which had p95 |dz| = 2.2-3.1 sigma under 1 px ball jitter)
and all `row.kind`-gated features that flipped between value and NaN when upstream 2-D rules changed `kind`.
Every feature is computed from continuous 2-D geometry (`players`, `ground_m`, raw `stream` detections,
and continuous `setup`/`relax` fields) with bounded linear L2-regularized logistic regression (Lipschitz continuous).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import Config
from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M
from . import scorer as base_scorer
from . import soft_point

TYPES = ("paddle", "floor", "none")

SOFT_FEATURES = (
    "log_turn",
    "paddle_m",
    "ground_sigma",
    "beyond_line",
    "from_net",
    "next_cand_s",
    "next_same_side",
    "next_other_side",
    "rel_foot_dist",
    "rel_above_foot",
    "rel_lateral",
    "nearest_player_y_net",
    "v_in_2d",
    "v_out_2d",
    "dv_y_2d",
    "raw_ball_speed",
    "raw_ball_density_1s",
    "raw_ball_density_2s",
    "setup_score",
    "relax_score",
    "wrist_fl",
    "beyond_fl",
    "wrist_speed",
    "pose_missing",
)

CAPS = dict(
    paddle_m=3.0,
    next_cand_s=3.0,
    beyond_line_m=3.0,
    from_net_m=7.0,
    sigma_floor_m=0.01,
)

POSE_COLS = ("wrist_fl", "beyond_fl", "wrist_speed")
CLIP_P = 1e-4
MIN_BOX_PX = 1.0


def _num(value, cap: float | None = None, lo: float | None = None) -> float:
    if value is None or isinstance(value, (list, dict)):
        return np.nan
    x = float(value)
    if not np.isfinite(x):
        return np.nan
    if cap is not None:
        x = min(x, cap)
    if lo is not None:
        x = max(x, lo)
    return x


def _signed_log(x: float) -> float:
    return float(np.sign(x) * np.log1p(abs(x))) if np.isfinite(x) else np.nan


def _nearest_person_geom(
    frame: int, u: float, v: float, players_by_frame: dict[int, list[tuple[str, float, float, float]]], boxes: dict
) -> tuple[float, float, float, float, float]:
    """Continuous body-relative geometry for ANY candidate (independent of row.kind)."""
    h_px = base_scorer._height(boxes, frame, u, v)
    ppl = players_by_frame.get(frame)
    if not ppl or not (np.isfinite(u) and np.isfinite(v)):
        return h_px, np.nan, np.nan, np.nan, np.nan
    scale = h_px if (np.isfinite(h_px) and h_px >= MIN_BOX_PX) else 120.0
    best = None
    for _pid, pu, pv, py in ppl:
        if not (np.isfinite(pu) and np.isfinite(pv)):
            continue
        du = (u - pu) / scale
        dv = (pv - v) / scale
        dist = float(np.hypot(du, dv - 0.5))
        if best is None or dist < best[0]:
            best = (dist, abs(du), dv, abs(py - NET_Y_M) if np.isfinite(py) else np.nan)
    if best is None:
        return h_px, np.nan, np.nan, np.nan, np.nan
    return h_px, min(best[0], 6.0), float(np.clip(best[2], -2.0, 4.0)), min(best[1], 6.0), min(best[3], 7.0)


def _raw_ball_series(
    stream, ball: pd.DataFrame | None, conf_min: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Extract sorted (t, frame, u, v) of raw confident ball detections directly from stream (or ball fallback)."""
    ts, fs, us, vs = [], [], [], []
    if stream:
        for fd in stream:
            if not fd.balls:
                continue
            b = max(fd.balls, key=lambda x: x.conf)
            if b.conf >= conf_min:
                ts.append(float(fd.t))
                fs.append(int(fd.frame))
                us.append(float(b.center[0]))
                vs.append(float(b.center[1]))
    elif ball is not None and not ball.empty:
        seen = ball[ball.source == "det"].dropna(subset=["u", "v"]).sort_values("t")
        ts = seen["t"].to_numpy(dtype=float).tolist()
        fs = seen["frame"].to_numpy(dtype=int).tolist()
        us = seen["u"].to_numpy(dtype=float).tolist()
        vs = seen["v"].to_numpy(dtype=float).tolist()
    if not ts:
        z = np.zeros(0, dtype=float)
        return z, np.zeros(0, dtype=int), z, z
    order = np.argsort(ts)
    return (
        np.asarray(ts, dtype=float)[order],
        np.asarray(fs, dtype=int)[order],
        np.asarray(us, dtype=float)[order],
        np.asarray(vs, dtype=float)[order],
    )


def _local_2d_kinematics(
    t: float, h_px: float, bt: np.ndarray, bu: np.ndarray, bv: np.ndarray, win_s: float = 0.16
) -> tuple[float, float, float]:
    """Compute smooth 2-D pre/post velocity magnitudes and vertical turn (dv_y) in person-heights/s from raw ball."""
    if len(bt) < 3 or not (np.isfinite(h_px) and h_px >= MIN_BOX_PX):
        return np.nan, np.nan, np.nan
    i_mid = int(np.searchsorted(bt, t))
    i0 = int(np.searchsorted(bt, t - win_s, side="left"))
    i1 = int(np.searchsorted(bt, t + win_s, side="right"))
    pre = slice(i0, min(i_mid + 1, len(bt)))
    post = slice(max(i_mid, 0), i1)

    def _vel(sl: slice) -> tuple[float, float] | None:
        tt, uu, vv = bt[sl], bu[sl], bv[sl]
        if len(tt) < 2 or tt[-1] - tt[0] < 1e-3:
            return None
        tc = tt - tt.mean()
        denom = float(np.dot(tc, tc))
        if denom < 1e-8:
            return None
        return float(np.dot(tc, uu - uu.mean()) / denom), float(np.dot(tc, vv - vv.mean()) / denom)

    v_in = _vel(pre)
    v_out = _vel(post)
    s_in = float(np.log1p(np.hypot(*v_in) / h_px)) if v_in is not None else np.nan
    s_out = float(np.log1p(np.hypot(*v_out) / h_px)) if v_out is not None else np.nan
    dv_y = _signed_log((v_out[1] - v_in[1]) / h_px) if (v_in is not None and v_out is not None) else np.nan
    return s_in, s_out, dv_y


def _raw_ball_context(
    times: np.ndarray, bt: np.ndarray, bf: np.ndarray, bu: np.ndarray, bv: np.ndarray, boxes: dict, cfg: Config
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Smooth ball image speed + 1s/2s detection densities from raw detections (jitter-invariant)."""
    n = len(times)
    spd_out = np.full(n, np.nan, dtype=float)
    d1_out = np.zeros(n, dtype=float)
    d2_out = np.zeros(n, dtype=float)
    if n == 0 or len(bt) < 2:
        return spd_out, d1_out, d2_out

    dt = np.diff(bt)
    pos_dt = dt[dt > 1e-4]
    fps_est = float(1.0 / np.median(pos_dt)) if len(pos_dt) else 30.0
    max_1 = max(1.0, 2.0 * 1.0 * min(fps_est, 60.0))
    max_2 = max(1.0, 2.0 * 2.0 * min(fps_est, 60.0))

    h_arr = np.array(
        [base_scorer._height(boxes, int(f), float(u), float(v)) for f, u, v in zip(bf[1:], bu[1:], bv[1:], strict=True)],
        dtype=float,
    )
    seg_spd = np.hypot(np.diff(bu), np.diff(bv)) / np.maximum(dt, 1e-9) / np.where(h_arr > 0, h_arr, np.nan)
    seg_spd[dt > float(cfg.ball.max_gap_s)] = np.nan
    mid = 0.5 * (bt[1:] + bt[:-1])
    w = float(cfg.rally.lost_ball_s)

    for i, t in enumerate(times):
        d1_out[i] = min(1.0, (np.searchsorted(bt, t + 1.0, side="right") - np.searchsorted(bt, t - 1.0, side="left")) / max_1)
        d2_out[i] = min(1.0, (np.searchsorted(bt, t + 2.0, side="right") - np.searchsorted(bt, t - 2.0, side="left")) / max_2)
        lo = int(np.searchsorted(mid, t - w, side="left"))
        hi = int(np.searchsorted(mid, t + w, side="right"))
        if hi > lo:
            sub = seg_spd[lo:hi]
            fin = sub[np.isfinite(sub)]
            if len(fin):
                spd_out[i] = float(np.log1p(np.median(fin)))
    return spd_out, d1_out, d2_out


def features(
    rows: pd.DataFrame,
    players: pd.DataFrame,
    cfg: Config,
    ball: pd.DataFrame | None = None,
    stream=None,
    setup_any: np.ndarray | None = None,
    relax: np.ndarray | None = None,
) -> np.ndarray:
    """Extract the jitter-invariant continuous feature matrix (`SOFT_FEATURES` order)."""
    n = len(rows)
    if n == 0:
        return np.zeros((0, len(SOFT_FEATURES)), dtype=float)

    times = rows["t"].to_numpy(dtype=float)
    boxes = {fd.frame: fd.persons for fd in stream or []}

    players_by_frame: dict[int, list[tuple[str, float, float, float]]] = {}
    if not players.empty:
        for f, pid, pu, pv, py in zip(
            players["frame"].to_numpy(dtype=int),
            players["player_id"].to_numpy(),
            players["u"].to_numpy(dtype=float),
            players["v"].to_numpy(dtype=float),
            players["y"].to_numpy(dtype=float),
            strict=True,
        ):
            players_by_frame.setdefault(int(f), []).append((str(pid), float(pu), float(pv), float(py)))

    evs = [json.loads(e) for e in rows["evidence"]]
    ground_y = np.array([_num((ev.get("ground_m") or (None, None))[1]) for ev in evs], dtype=float)
    cand_side = np.where(np.isfinite(ground_y), (ground_y >= NET_Y_M).astype(float), np.nan)

    bt, bf, bu, bv = _raw_ball_series(stream, ball, float(cfg.ball.conf))
    b_spd, b_d1, b_d2 = _raw_ball_context(times, bt, bf, bu, bv, boxes, cfg)

    if setup_any is None:
        field = soft_point.build_setup_field(players, cfg)
        setup_any, _, _ = soft_point.candidate_setup_scores(times, field, cfg)
    if relax is None:
        relax = soft_point.relax_scores(times, players, cfg)

    c = CAPS
    mat = np.full((n, len(SOFT_FEATURES)), np.nan, dtype=float)
    for i, r in enumerate(rows.itertuples(index=False)):
        ev = evs[i]
        h_px, rel_d, rel_h, rel_lat, p_ynet = _nearest_person_geom(
            int(r.frame), float(r.u), float(r.v), players_by_frame, boxes
        )
        turn_raw = _num(ev.get("dv_px_s")) / h_px if np.isfinite(h_px) and h_px > 0 else np.nan
        log_turn = np.log1p(turn_raw) if (np.isfinite(turn_raw) and turn_raw >= 0.0) else np.nan

        x, y = (_num(v) for v in (ev.get("ground_m") or (None, None)))
        beyond = (
            float(np.clip(max(-x, x - COURT_WIDTH_M, -y, y - COURT_LENGTH_M), -c["beyond_line_m"], c["beyond_line_m"]))
            if (np.isfinite(x) and np.isfinite(y))
            else np.nan
        )
        from_net = min(abs(y - NET_Y_M), c["from_net_m"]) if np.isfinite(y) else np.nan
        gsig = _num(ev.get("ground_sigma_m"))
        gsig_log = float(np.log(gsig + c["sigma_floor_m"])) if np.isfinite(gsig) else np.nan

        nxt_s, nxt_same, nxt_other = np.nan, 0.0, 0.0
        if i + 1 < n:
            dt_nxt = float(times[i + 1] - times[i])
            if 0.0 < dt_nxt <= c["next_cand_s"]:
                nxt_s = dt_nxt
                if np.isfinite(cand_side[i]) and np.isfinite(cand_side[i + 1]):
                    nxt_same = float(cand_side[i] == cand_side[i + 1])
                    nxt_other = float(cand_side[i] != cand_side[i + 1])

        v_in_2d, v_out_2d, dv_y_2d = _local_2d_kinematics(float(r.t), h_px, bt, bu, bv)
        pose = [_signed_log(_num(ev.get(k))) for k in ("pose_wrist_fl", "pose_beyond_fl", "pose_wrist_speed")]
        pose_miss = float(all(np.isnan(v) for v in pose))

        mat[i] = [
            log_turn,
            _num(ev.get("paddle_m"), c["paddle_m"]),
            gsig_log,
            beyond,
            from_net,
            nxt_s,
            nxt_same,
            nxt_other,
            rel_d,
            rel_h,
            rel_lat,
            p_ynet,
            v_in_2d,
            v_out_2d,
            dv_y_2d,
            b_spd[i],
            b_d1[i],
            b_d2[i],
            float(setup_any[i]),
            float(relax[i]),
            *pose,
            pose_miss,
        ]
    return mat


def _expand(z: np.ndarray, poly2: bool) -> np.ndarray:
    zc = np.clip(z, -5.0, 5.0)
    return np.hstack([zc, zc * zc]) if poly2 else zc


def standardise(model: dict, x: np.ndarray) -> np.ndarray:
    imp = np.asarray(model["impute"], dtype=float)
    mean = np.asarray(model["mean"], dtype=float)
    scale = np.asarray(model["scale"], dtype=float)
    filled = np.where(np.isnan(x), imp, x)
    return (filled - mean) / scale


def resolve_model_path(cfg: Config) -> Path:
    raw = str(cfg.scorer.model)
    if raw == "scorer_model.json":
        return Path(__file__).resolve().parent / "scorer_soft.json"
    p = Path(raw)
    return p if p.is_absolute() else Path(__file__).resolve().parent / p


def load(cfg: Config) -> dict:
    path = resolve_model_path(cfg)
    model = json.loads(path.read_text(encoding="utf-8"))
    if tuple(model["features"]) != SOFT_FEATURES:
        raise ValueError(f"soft scorer model {path} features mismatch")
    return model


def probabilities(model: dict, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if len(x) == 0:
        return np.zeros((0, 3), dtype=float), np.zeros(0, dtype=float)
    z = standardise(model, x)
    poly2 = bool(model.get("poly2", False))
    temp = float(model.get("temperature", 1.0))

    if model.get("kind") == "trees":
        logits = np.column_stack([base_scorer.boosted(h, z) for h in model["type"]["heads"]]) / temp
        p_type = 1.0 / (1.0 + np.exp(-np.clip(logits, -30.0, 30.0)))
        p_type /= p_type.sum(axis=1, keepdims=True)
        play_logit = base_scorer.boosted(model["play"], z) / temp
    else:
        zf = _expand(z, poly2)
        logits = (zf @ np.asarray(model["type"]["coef"], dtype=float).T + np.asarray(model["type"]["intercept"])) / temp
        logits -= logits.max(axis=1, keepdims=True)
        e = np.exp(np.clip(logits, -30.0, 0.0))
        p_type = e / e.sum(axis=1, keepdims=True)
        play_logit = (zf @ np.asarray(model["play"]["coef"], dtype=float) + float(model["play"]["intercept"])) / temp

    p_play = 1.0 / (1.0 + np.exp(-np.clip(play_logit, -30.0, 30.0)))
    return np.clip(p_type, CLIP_P, 1.0 - CLIP_P), np.clip(p_play, CLIP_P, 1.0 - CLIP_P)


def emission_costs(
    model: dict,
    rows: pd.DataFrame,
    players: pd.DataFrame,
    cfg: Config,
    ball: pd.DataFrame | None = None,
    stream=None,
    setup_any: np.ndarray | None = None,
    relax: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x = features(rows, players, cfg, ball, stream, setup_any=setup_any, relax=relax)
    p_type, p_play = probabilities(model, x)
    prior = float(model["transitions"].get("prior", 0.0))
    costs = -(np.log(p_play / (1.0 - p_play))[:, None] + prior + np.log(p_type[:, [2, 0, 1]]))
    return costs, p_type, p_play
