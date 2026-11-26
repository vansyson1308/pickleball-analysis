"""Learned contact scorer (DECISIONS D23, ACCEPTANCE M3 round 10): for every contact candidate two calibrated
probabilities from evidence the pipeline already computes — its contact type (paddle / floor / none) and whether the ball
is in play (vs dead time). Boosted depth-2 trees (or logistic regressions) over standardised features, read from a JSON
file that `tools/train_contact_scorer.py` writes from the verified corpus (QC audits, the builder's judged samples and
miss-check windows). Missing evidence (no pose, no depth fit, no ball nearby) is imputed with the training median and
flagged. Image rates are in nearest-person heights per second, so they do not depend on the resolution or the depth.
The same file holds the decoder's transition constants and a correction of the in-play prior for the corpus's selection,
fitted by maximum likelihood on the corpus (ACCEPTANCE M4 round 1 A), and the configuration they were fitted with."""

from __future__ import annotations

import json
from functools import reduce
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import Config
from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M
from . import point

TYPES = ("paddle", "floor", "none")
FEATURES = (
    "kind_paddle", "kind_floor", "kind_none", "kind_other", "conf", "turn", "smooth", "one_sided", "on_ground",
    "ground_inside", "flights_outside", "size_depth_inside", "paddle_m", "wrist_fl", "beyond_fl", "wrist_speed",
    "pose_missing", "next_bounce_s", "next_same_side", "next_other_side", "height_m", "reach_m", "speed_in", "speed_out",
    "depth_contradicted", "depth_missing", "ground_sigma", "beyond_line", "from_net", "duplicate", "reassigned",
    "ball_speed", "ball_missing", "in_setup",
)  # fmt: skip
# Part of the features' definition (a model records them and is refused with others): caps in m, s, m/s.
CAPS = dict(paddle_m=3.0, next_bounce_s=3.0, height_m=4.0, reach_m=6.0, speed_mps=40.0, beyond_line_m=3.0, from_net_m=7.0,
            sigma_floor_m=0.01)  # fmt: skip
# Every configuration value the features and the decoder read: the model was fitted with them and is refused with others.
CONFIG = ("ball.max_gap_s", "hits.min_contact_conf", "rally.cross_s", "rally.lost_ball_s", "rally.min_dead_s",
          "rally.serve_line_m", "technique.stationary_max_speed_mps")  # fmt: skip
# Drill-exempt (Answer 36): read too and recorded; the model names them (`config_exempt`) and is not refused when they
# differ (drills, `--no-score`, run the match model); run.json records an exemption used.
MODES = ("rally.points",)
# log-odds costs: a contact missed in between, a rally start, an unexplained end, a serve's own end (a one-shot serve
# fault, M5 Answer 48: fitted on its own, the others held at their values in use)
TRANSITIONS = ("miss", "start", "end", "serve_fault")
POSE = ("wrist_fl", "beyond_fl", "wrist_speed")
CLIP_P = 1e-4  # no label is certain: a probability never reaches 0 or 1
MIN_BOX_PX = 1.0  # a degenerate person box never divides by zero


def _num(value, cap: float | None = None) -> float:
    if value is None or isinstance(value, (list, dict)):
        return np.nan
    x = float(value)
    return np.nan if not np.isfinite(x) else min(x, cap) if cap is not None else x


def _signed_log(x: float) -> float:
    return float(np.sign(x) * np.log1p(abs(x)))


def _flag(value) -> float:
    return np.nan if value is None else float(bool(value))


def _evidence(row, ev: dict, height_px: float) -> list[float]:
    """Features of one candidate from its own evidence (`contacts.parquet`) and the nearest person's box height."""
    c, side, nxt = CAPS, ev.get("player_side"), ev.get("next_bounce_side")
    x, y = (_num(v) for v in (ev.get("ground_m") or (None, None)))
    beyond = max(-x, x - COURT_WIDTH_M, -y, y - COURT_LENGTH_M) if np.isfinite(x) and np.isfinite(y) else np.nan
    pose = [_signed_log(_num(ev.get(k))) for k in ("pose_wrist_fl", "pose_beyond_fl", "pose_wrist_speed")]
    turn = _num(ev.get("dv_px_s")) / height_px  # the path's change of velocity in person heights per second
    return [
        float(row.kind == "paddle"), float(row.kind == "floor"), float(row.kind == "none"),
        float(row.kind not in ("paddle", "floor", "none")), _num(row.conf), np.log1p(turn) if turn >= 0 else np.nan,
        _flag(ev.get("smooth")), _flag(ev.get("one_sided")), _flag(ev.get("on_ground")), _flag(ev.get("ground_inside")),
        _flag(ev.get("flights_outside")), _flag(ev.get("size_depth_inside")), _num(ev.get("paddle_m"), c["paddle_m"]),
        *pose, float(np.isnan(pose).all()), _num(ev.get("next_bounce_s"), c["next_bounce_s"]),
        float(nxt is not None and side is not None and nxt == side),
        float(nxt is not None and side is not None and nxt == 1 - side), _num(ev.get("height_m"), c["height_m"]),
        _num(ev.get("reach_m"), c["reach_m"]), _num(ev.get("speed_in_mps"), c["speed_mps"]),
        _num(ev.get("speed_out_mps"), c["speed_mps"]), _flag(ev.get("depth_contradicted")),
        float(ev.get("height_m") is None), np.log(_num(ev.get("ground_sigma_m")) + c["sigma_floor_m"]),
        float(np.clip(beyond, -c["beyond_line_m"], c["beyond_line_m"])) if np.isfinite(beyond) else np.nan,
        min(abs(y - NET_Y_M), c["from_net_m"]) if np.isfinite(y) else np.nan, _flag(ev.get("duplicate", False)),
        float("reassigned_from" in ev),
    ]  # fmt: skip


def _height(boxes: dict, frame, u: float, v: float) -> float:
    """Height in pixels of the detected person nearest to (u, v) in that frame (NaN: none)."""
    if not (np.isfinite(u) and np.isfinite(v)):
        return np.nan
    near = min(boxes.get(int(frame), []), key=lambda b: (b.center[0] - u) ** 2 + (b.center[1] - v) ** 2, default=None)
    return np.nan if near is None else max(near.height, MIN_BOX_PX)


def ball_speed(ball: pd.DataFrame | None, stream, times: np.ndarray, cfg: Config) -> np.ndarray:
    """Ball image speed in nearest-person heights/s, median over the lost-ball window around each time (NaN: none seen)."""
    out = np.full(len(times), np.nan)
    seen = None if ball is None or stream is None else ball[ball.source == "det"].dropna(subset=["u", "v"])
    if seen is None or len(seen) < 2:
        return out
    seen, boxes = seen.sort_values("t"), {fd.frame: fd.persons for fd in stream}
    clock, uv = seen.t.to_numpy(float), seen[["u", "v"]].to_numpy(float)
    dt, h = np.diff(clock), np.array([_height(boxes, f, u, v) for f, (u, v) in zip(seen.frame, uv, strict=True)])
    speed = np.linalg.norm(np.diff(uv, axis=0), axis=1) / np.maximum(dt, 1e-9) / h[1:]
    speed[dt > cfg.ball.max_gap_s] = np.nan  # only consecutive observations
    mid, w = (clock[1:] + clock[:-1]) / 2, cfg.rally.lost_ball_s
    for i, t in enumerate(times):
        near = speed[(mid > t - w) & (mid < t + w) & np.isfinite(speed)]
        out[i] = np.median(near) if len(near) else np.nan
    return out


def features(rows: pd.DataFrame, players: pd.DataFrame, cfg: Config, ball=None, stream=None) -> np.ndarray:
    """The scorer's feature matrix for candidates sorted by time (`FEATURES` order; NaN where evidence is missing)."""
    if rows.empty:
        return np.zeros((0, len(FEATURES)))
    times, boxes = rows.t.to_numpy(float), {fd.frame: fd.persons for fd in stream or []}
    own = np.array(
        [_evidence(r, json.loads(r.evidence), _height(boxes, r.frame, r.u, r.v)) for r in rows.itertuples()],
        dtype=float,
    )
    speed = ball_speed(ball, stream, times, cfg)
    zones = point.setups(players, cfg)
    context = np.column_stack(
        [np.log1p(speed), np.isnan(speed).astype(float), (point.groups(times, zones, cfg) >= 0).astype(float)]
    )
    return np.hstack([own, context])


def config_values(cfg: Config, names=CONFIG + MODES) -> dict:
    return {name: reduce(getattr, name.split("."), cfg) for name in names}


def load(cfg: Config) -> dict:
    """The scorer's model: `scorer.model`, a path relative to this package unless absolute."""
    path = Path(cfg.scorer.model)
    path = path if path.is_absolute() else Path(__file__).resolve().parent / path
    model = json.loads(path.read_text(encoding="utf-8"))
    if tuple(model["features"]) != FEATURES or model.get("caps") != CAPS:
        raise ValueError(f"scorer model {path} was trained on other features")
    if tuple(model.get("config_exempt", ())) != MODES:
        raise ValueError(f"scorer model {path} names other drill-exempt fields: {model.get('config_exempt')}")
    differ = {k: (v, model.get("config", {}).get(k)) for k, v in config_values(cfg, CONFIG).items()}
    differ = {k: v for k, v in differ.items() if v[0] != v[1]}
    if differ or set(model.get("transitions", ())) != {*TRANSITIONS, "prior"}:
        raise ValueError(f"scorer model {path} was fitted with another configuration (now, model): {differ}")
    return model


def exemptions(cfg: Config) -> dict:
    """The drill-exempt fields on which this configuration differs from the model's: name -> {run, model}."""
    recorded = load(cfg)["config"]
    return {k: dict(run=v, model=recorded.get(k)) for k, v in config_values(cfg, MODES).items() if v != recorded.get(k)}


def transition_costs(model: dict) -> np.ndarray:
    return np.array([model["transitions"][k] for k in TRANSITIONS], dtype=float)


def standardise(model: dict, x: np.ndarray) -> np.ndarray:
    filled = np.where(np.isnan(x), np.asarray(model["impute"], dtype=float), x)
    return (filled - np.asarray(model["mean"], dtype=float)) / np.asarray(model["scale"], dtype=float)


def boosted(head: dict, z: np.ndarray) -> np.ndarray:
    """Log-odds of a boosted ensemble of depth-2 trees: each [feature, threshold, left, right], a side being
    [feature, threshold, value at or below, value above] (feature -1: a leaf)."""
    out = np.full(len(z), float(head["base"]))
    for j, q, *sides in head["trees"]:
        low = z[:, int(j)] <= q
        for mask, (j2, q2, a, b) in zip((low, ~low), sides, strict=True):
            out[mask] += head["rate"] * (a if j2 < 0 else np.where(z[mask, int(j2)] <= q2, a, b))
    return out


def probabilities(model: dict, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """P(type) per candidate (columns `TYPES`) and P(in play): boosted trees (one vs rest), or logistic regressions."""
    z = standardise(model, x)
    if "heads" in model["type"]:
        logits = np.column_stack([boosted(h, z) for h in model["type"]["heads"]])
        p_type = 1.0 / (1.0 + np.exp(-logits))
        p_type /= p_type.sum(axis=1, keepdims=True)
        play = boosted(model["play"], z)
    else:
        logits = z @ np.asarray(model["type"]["coef"], dtype=float).T + np.asarray(model["type"]["intercept"])
        logits -= logits.max(axis=1, keepdims=True)
        p_type = np.exp(logits) / np.exp(logits).sum(axis=1, keepdims=True)
        play = z @ np.asarray(model["play"]["coef"], dtype=float) + model["play"]["intercept"]
    p_play = 1.0 / (1.0 + np.exp(-play))
    return np.clip(p_type, CLIP_P, 1 - CLIP_P), np.clip(p_play, CLIP_P, 1 - CLIP_P)


def emission_costs(model: dict, rows, players, cfg: Config, ball=None, stream=None) -> np.ndarray:
    """Per candidate, -log of the decoder's emissions relative to dead time (dead + none = 0): P(in play) speaks to the
    state, P(type) to the label. Columns: live + none (an in-play candidate that is no contact), hit, bounce."""
    p_type, p_play = probabilities(model, features(rows, players, cfg, ball, stream))
    return costs_from(p_type, p_play, model["transitions"]["prior"])


def costs_from(p_type: np.ndarray, p_play: np.ndarray, prior: float = 0.0) -> np.ndarray:
    """-log(P(play) P(none / paddle / floor)) against dead time's -log(1 - P(play)); `prior` corrects the in-play
    log-odds for the corpus's selection."""
    return -(np.log(p_play / (1.0 - p_play))[:, None] + prior + np.log(p_type[:, [2, 0, 1]]))
