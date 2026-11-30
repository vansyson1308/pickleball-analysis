# Frozen 3c85327 compatibility path, ONLY for identity activity. Delete when M4 supplies real rallies.
"""M0 2-D ball tracker: one track, pixel-speed gating, short-gap interpolation.

x, y, z stay NaN: the ball's 3-D position and speed come only from the physics fit (M3, SPEC 5.5). The ground
homography is never applied to an airborne ball (upstream defect #1).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import Config
from ..io.tables import conform
from ..track.interp import interpolate_gaps
from ..types import Box


@dataclass
class _BallObs:
    frame: int
    t: float
    u: float
    v: float
    conf: float
    segment: int


def track_ball_2d(
    frames: Sequence[int],
    times: Sequence[float],
    balls: Sequence[Sequence[Box]],
    image_size: tuple[int, int],
    cfg: Config,
) -> pd.DataFrame:
    bc = cfg.ball
    diag = float(np.hypot(*image_size))
    max_px_per_s = float(bc.max_speed_diag_per_s) * diag
    slack_px = 0.02 * diag
    max_gap = int(bc.max_gap_frames)
    obs: list[_BallObs] = []
    last: _BallObs | None = None
    segment = -1
    for frame, t, dets in zip(frames, times, balls, strict=True):
        cands = [b for b in dets if b.conf >= float(bc.conf)]
        if not cands:
            continue
        lost = last is None or (frame - last.frame - 1) > max_gap
        if lost:
            best = max(cands, key=lambda b: b.conf)
            segment += 1
        else:
            assert last is not None
            gate = max_px_per_s * max(t - last.t, 1e-6) + slack_px
            dists = [float(np.hypot(b.center[0] - last.u, b.center[1] - last.v)) for b in cands]
            i = int(np.argmin(dists))
            if dists[i] > gate:
                continue
            best = cands[i]
        last = _BallObs(int(frame), float(t), best.center[0], best.center[1], best.conf, segment)
        obs.append(last)
    return _build_table(obs, np.asarray(frames, dtype=np.int64), np.asarray(times, dtype=float), max_gap)


def _build_table(obs: list[_BallObs], all_frames: np.ndarray, all_times: np.ndarray, max_gap: int) -> pd.DataFrame:
    rows: list[dict] = []
    for seg in sorted({o.segment for o in obs}):
        s_obs = [o for o in obs if o.segment == seg]
        f = np.array([o.frame for o in s_obs], dtype=np.int64)
        vals = np.array([[o.u, o.v, o.conf] for o in s_obs], dtype=float)
        sel = (all_frames >= f[0]) & (all_frames <= f[-1])
        filled, interp = interpolate_gaps(f, vals, all_frames[sel], max_gap)
        for fr, t, val, is_interp in zip(all_frames[sel], all_times[sel], filled, interp, strict=True):
            if not np.isfinite(val[0]):
                continue
            rows.append(
                {
                    "frame": int(fr),
                    "t": float(t),
                    "u": float(val[0]),
                    "v": float(val[1]),
                    "conf": float("nan") if is_interp else float(val[2]),
                    "source": "interp" if is_interp else "det",
                    "x": np.nan,
                    "y": np.nan,
                    "z": np.nan,
                    "segment_id": int(seg),
                }
            )
    return conform(pd.DataFrame(rows), "ball")


def identity_activity(frames, image_size: tuple[int, int], cfg: Config) -> pd.DataFrame:
    """Keep identity independent of the new match-ball table; frozen M0 defaults, no new settings."""
    from .rally import rallies_from_ball

    frozen = Config({"ball": {"conf": 0.25, "max_gap_frames": 8, "max_speed_diag_per_s": 2.5}})
    ball = track_ball_2d(
        [fd.frame for fd in frames], [fd.t for fd in frames], [fd.balls for fd in frames], image_size, frozen
    )
    return rallies_from_ball(ball, cfg, clip_end_t=frames[-1].t if frames else None)
