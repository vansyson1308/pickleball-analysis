"""Contact evidence after depth classification: held balls and repeated fits of one impulse."""

import numpy as np
import pandas as pd
from scipy.stats import chi2
from scipy.stats import f as f_distribution

from ..config import Config
from .hits import _model, regression


def prune_handling(ball: pd.DataFrame, table: pd.DataFrame, players: pd.DataFrame, timeline, cfg: Config):
    """Paddle candidates the ball stays attached to (held: the hand rule) and duplicate estimates of one impulse.

    `table` has columns kind, player_id, t, frame; returns (held, duplicates) as index labels of `table`."""
    actors = {pid: part.set_index("frame")[["x", "y"]] for pid, part in players.groupby("player_id")}
    noise = cfg.hits.noise_diag * np.hypot(*timeline.image_size)
    observed = ball[ball.source == "det"]
    held = []
    for index, row in table[(table.kind == "paddle") & table.player_id.isin(actors)].iterrows():
        for sign in (-1, 1):
            elapsed = (observed.t - row.t) * sign
            part = observed[elapsed.between(cfg.hits.separation_s, cfg.hits.link_gap_s)]
            actor = actors[row.player_id].reindex(part.frame)
            valid = actor.notna().all(axis=1).to_numpy()
            if valid.sum() < 6:
                continue
            feet = timeline.at(int(row.frame)).ground_to_image(actor.to_numpy()[valid])
            relative = part[["u", "v"]].to_numpy()[valid] - feet
            residual = np.sum((relative - relative.mean(axis=0)) ** 2)
            if residual <= chi2.ppf(cfg.hits.min_contact_conf, relative.size - 2) * noise**2:
                held.append(index)
                break
    events = table[table.kind.isin(["paddle", "floor"]) & ~table.index.isin(held)]
    keep, duplicates = list(events.sort_values("t").index), []
    i = 0
    while i + 1 < len(keep):
        a, b = events.loc[keep[i]], events.loc[keep[i + 1]]
        # One impulse estimated twice is one contact whoever each copy names (depth may have renamed one): the
        # 2-D path decides whether there were two impulses, not the player ids.
        if a.kind != "paddle" or b.kind != "paddle" or b.t - a.t > cfg.hits.fit_window_s:
            i += 1
            continue
        lo = max(a.t - cfg.hits.fit_window_s, events.loc[keep[i - 1], "t"] if i else -np.inf)
        hi = min(b.t + cfg.hits.fit_window_s, events.loc[keep[i + 2], "t"] if i + 2 < len(keep) else np.inf)
        part = observed[observed.t.between(lo, hi)]
        if len(part) <= 7:
            i += 1
            continue
        dt, uv = part.t.to_numpy() - a.t, part[["u", "v"]].to_numpy()
        second = np.maximum(dt - (b.t - a.t), 0)
        full = np.c_[_model(dt), second, second**2]
        residual = regression(full, uv)[1]
        single = [regression(_model(part.t.to_numpy() - clock), uv)[1] for clock in (a.t, b.t)]
        dof = uv.size - 2 * full.shape[1]
        gain = max(0, min(single) - residual) / 4 / max(residual / dof, np.finfo(float).tiny)
        if gain > f_distribution.ppf(cfg.hits.min_contact_conf, 4, dof):
            i += 1
            continue
        duplicates.append(keep.pop(i + int(single[1] > single[0])))
        i = max(0, i - 1)
    return held, duplicates
