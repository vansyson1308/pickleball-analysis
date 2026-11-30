"""Rally segmentation.

M0 provides a segmentation by ball activity: a rally is a period with ball detections, separated from the next by a
dead-ball period of at least `rally.min_dead_s`. It replaced the upstream counter `rally_count = max(1, ...)` which
could never exceed 1 (defect #4). From M3 round 6 the output rallies are the rally decoder's (`rally_decode`,
serve-based, SPEC 5.6 v2.10); this segmentation stays for identity (`identity_activity`) until M4 retires it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import Config
from ..io.tables import conform

M0_METHOD = "m0_ball_activity"


@dataclass(frozen=True)
class ActivitySegment:
    t_start: float
    t_end: float
    n_dets: int
    end_reason: str  # lost_ball | clip_end


def segment_by_activity(
    det_times: np.ndarray,
    min_dead_s: float,
    min_active_s: float = 0.0,
    min_dets: int = 1,
    clip_end_t: float | None = None,
) -> list[ActivitySegment]:
    """Split sorted ball-detection times wherever the gap is >= `min_dead_s`."""
    t = np.sort(np.asarray(det_times, dtype=float))
    t = t[np.isfinite(t)]
    if len(t) == 0:
        return []
    cut = np.flatnonzero(np.diff(t) >= float(min_dead_s)) + 1
    groups = np.split(t, cut)
    out: list[ActivitySegment] = []
    for g in groups:
        if len(g) < int(min_dets) or (g[-1] - g[0]) < float(min_active_s):
            continue
        at_end = clip_end_t is not None and (float(clip_end_t) - g[-1]) < float(min_dead_s)
        out.append(ActivitySegment(float(g[0]), float(g[-1]), int(len(g)), "clip_end" if at_end else "lost_ball"))
    return out


def rallies_from_ball(ball: pd.DataFrame, cfg: Config, clip_end_t: float | None = None) -> pd.DataFrame:
    """Rallies table from the 2-D ball table (detections only, interpolated samples ignored)."""
    rc = cfg.rally
    det_t = ball.loc[ball["source"] == "det", "t"].to_numpy() if len(ball) else np.array([])
    segs = segment_by_activity(det_t, rc.min_dead_s, rc.min_active_s, rc.min_ball_dets, clip_end_t)
    rows = [
        {
            "rally_id": i + 1,
            "t_start": s.t_start,
            "t_end": s.t_end,
            "server_id": None,
            "receiver_id": None,
            "n_shots": None,
            "winner_team": None,
            "end_reason": s.end_reason,
            "score_before": None,
            "score_after": None,
            "parity_ok": None,
        }
        for i, s in enumerate(segs)
    ]
    return conform(pd.DataFrame(rows), "rallies")


def rally_end_events(
    rallies: pd.DataFrame, fps: float, first_event_id: int = 1, method: str = M0_METHOD
) -> pd.DataFrame:
    rows = [
        {
            "event_id": first_event_id + i,
            "type": "rally_end",
            "frame": int(round(float(r.t_end) * fps)),
            "t": float(r.t_end),
            "player_id": None,
            "x": np.nan,
            "y": np.nan,
            "z": np.nan,
            "conf": np.nan,
            "attrs": json.dumps({"rally_id": int(r.rally_id), "reason": r.end_reason, "method": method}),
        }
        for i, r in enumerate(rallies.itertuples(index=False))
    ]
    return conform(pd.DataFrame(rows), "events")
