"""Matching / scoring helpers used by the acceptance tests (QC-owned, independent of the builder)."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

BIG = 1e9


def match_events(gt_frames, pred_frames, tol: int = 3):
    """One-to-one matching of event frames with |delta| <= tol (Hungarian on |delta|).

    Returns dict tp, fp, fn, precision, recall, f1, pairs [(gt_index, pred_index)].
    """
    g = np.asarray(list(gt_frames), dtype=float)
    p = np.asarray(list(pred_frames), dtype=float)
    pairs = []
    if len(g) and len(p):
        # banded: only compare within tol to keep it sparse
        cost = np.abs(g[:, None] - p[None, :])
        cost = np.where(cost <= tol, cost, BIG)
        ok_rows = (cost < BIG).any(axis=1)
        ok_cols = (cost < BIG).any(axis=0)
        ri = np.nonzero(ok_rows)[0]
        ci = np.nonzero(ok_cols)[0]
        if len(ri) and len(ci):
            sub = cost[np.ix_(ri, ci)]
            r, c = linear_sum_assignment(sub)
            for a, b in zip(r, c, strict=False):
                if sub[a, b] < BIG:
                    pairs.append((int(ri[a]), int(ci[b])))
    tp = len(pairs)
    fp = len(p) - tp
    fn = len(g) - tp
    prec = tp / len(p) if len(p) else (1.0 if not len(g) else 0.0)
    rec = tp / len(g) if len(g) else 1.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "precision": prec, "recall": rec, "f1": f1, "pairs": pairs}


def _per_frame(df, id_col):
    out = {}
    for f, grp in df.groupby("frame"):
        out[int(f)] = (grp[id_col].to_numpy(), grp[["x", "y"]].to_numpy(dtype=float))
    return out


def idf1(gt: pd.DataFrame, pred: pd.DataFrame, thr: float = 0.5, gt_id="player_id", pred_id="player_id"):
    """Identity F1 (Ristani et al. 2016, as in motmetrics): per-frame candidate matches are pairs with
    ground-plane distance <= thr; the GT-trajectory <-> predicted-trajectory assignment maximising the
    number of identity true positives (IDTP) is found with the Hungarian algorithm;
    IDF1 = 2 IDTP / (num GT detections + num predicted detections).

    gt/pred: DataFrames with columns frame, <id>, x, y (rows with NaN x/y are ignored).
    Returns dict idf1, idtp, n_gt, n_pred, mapping {pred_id: gt_id}.
    """
    gt = gt.dropna(subset=["x", "y"])
    pred = pred.dropna(subset=["x", "y"])
    gids = sorted(gt[gt_id].unique())
    pids = sorted(pred[pred_id].unique())
    gi = {g: i for i, g in enumerate(gids)}
    pi = {p: i for i, p in enumerate(pids)}
    counts = np.zeros((len(gids), len(pids)))
    G = _per_frame(gt, gt_id)
    P = _per_frame(pred, pred_id)
    for f, (gid, gxy) in G.items():
        if f not in P:
            continue
        pid, pxy = P[f]
        d = np.linalg.norm(gxy[:, None, :] - pxy[None, :, :], axis=2)
        a, b = np.nonzero(d <= thr)
        for x, y in zip(a, b, strict=False):
            counts[gi[gid[x]], pi[pid[y]]] += 1
    mapping = {}
    idtp = 0.0
    if counts.size:
        r, c = linear_sum_assignment(-counts)
        for a, b in zip(r, c, strict=False):
            if counts[a, b] > 0:
                mapping[pids[b]] = gids[a]
                idtp += counts[a, b]
    n_gt, n_pred = len(gt), len(pred)
    val = 2 * idtp / (n_gt + n_pred) if (n_gt + n_pred) else 1.0
    return {"idf1": val, "idtp": idtp, "n_gt": n_gt, "n_pred": n_pred, "mapping": mapping}


def id_switches(gt: pd.DataFrame, pred: pd.DataFrame, thr: float = 0.5, gt_id="player_id", pred_id="player_id"):
    """CLEAR-MOT identity switches (Bernardin & Stiefelhagen 2008).

    Per frame: a GT identity keeps its previous predicted id if that id is present and still within
    ``thr``; the remaining GT/pred are matched by Hungarian (distance <= thr). A switch is counted when a
    GT identity is matched to a different predicted id than at its previous match. (QC fix 2026-11-07:
    the earlier version re-matched from scratch every frame and could count phantom switches when two
    players pass within centimetres; raised by the M2 builder.)
    """
    gt = gt.dropna(subset=["x", "y"])
    pred = pred.dropna(subset=["x", "y"])
    G = _per_frame(gt, gt_id)
    P = _per_frame(pred, pred_id)
    last: dict = {}
    switches = 0
    for f in sorted(G):
        if f not in P:
            continue
        gid, gxy = G[f]
        pid, pxy = P[f]
        d = np.linalg.norm(gxy[:, None, :] - pxy[None, :, :], axis=2)
        pidx = {p: j for j, p in enumerate(pid)}
        kept_g, kept_p = set(), set()
        for i, g in enumerate(gid):
            j = pidx.get(last.get(g))
            if j is not None and j not in kept_p and d[i, j] <= thr:
                kept_g.add(i)
                kept_p.add(j)
        rest_g = [i for i in range(len(gid)) if i not in kept_g]
        rest_p = [j for j in range(len(pid)) if j not in kept_p]
        if rest_g and rest_p:
            sub = d[np.ix_(rest_g, rest_p)]
            cost = np.where(sub <= thr, sub, BIG)
            r, c = linear_sum_assignment(cost)
            for a, b in zip(r, c, strict=False):
                if cost[a, b] >= BIG:
                    continue
                g, p = gid[rest_g[a]], pid[rest_p[b]]
                if g in last and last[g] != p:
                    switches += 1
                last[g] = p
    return switches


def position_errors(
    gt: pd.DataFrame, pred: pd.DataFrame, mapping: dict, cols=("x", "y"), gt_id="player_id", pred_id="player_id"
) -> pd.DataFrame:
    """Join predicted rows (mapped to GT ids) with GT on (frame, id); returns merged frame with 'err' (m)."""
    p = pred[pred[pred_id].isin(mapping)].copy()
    p["gid"] = p[pred_id].map(mapping)
    m = p.merge(gt, left_on=["frame", "gid"], right_on=["frame", gt_id], suffixes=("_p", "_g"))
    m["err"] = np.hypot(m[f"{cols[0]}_p"] - m[f"{cols[0]}_g"], m[f"{cols[1]}_p"] - m[f"{cols[1]}_g"])
    return m


def path_length(xy: np.ndarray) -> float:
    xy = np.asarray(xy, dtype=float)
    xy = xy[np.isfinite(xy).all(axis=1)]
    if len(xy) < 2:
        return 0.0
    return float(np.linalg.norm(np.diff(xy, axis=0), axis=1).sum())


def team_mapping(id_mapping: dict, pred_players: pd.DataFrame, gt_players: pd.DataFrame) -> dict:
    """Map predicted team labels to GT team labels by majority over mapped player ids."""
    pt = pred_players.drop_duplicates("player_id").set_index("player_id")["team"].to_dict()
    gtm = gt_players.drop_duplicates("player_id").set_index("player_id")["team"].to_dict()
    votes = {}
    for p, g in id_mapping.items():
        if p in pt and g in gtm:
            votes.setdefault(pt[p], []).append(gtm[g])
    out = {}
    for k, v in votes.items():
        vals, cnt = np.unique(v, return_counts=True)
        out[k] = vals[int(np.argmax(cnt))]
    return out


def match_by_time(gt_t, pred_t, tol_s: float):
    """One-to-one matching of time stamps (seconds) with |delta| <= tol_s."""
    g = np.asarray(gt_t, dtype=float)
    p = np.asarray(pred_t, dtype=float)
    return match_events(g * 1000.0, p * 1000.0, tol=tol_s * 1000.0)


# ----- QC reference KPIs (computed from GT tables) --------------------------------------------


def at_line_mask(y) -> np.ndarray:
    from .court import at_line

    return at_line(np.asarray(y, dtype=float))


def kitchen_arrival_gt(gt) -> pd.DataFrame:
    """K3 per (rally, player) from ground truth: receiver from own return contact, serving players
    from own team's third-shot contact, to first frame at the line; NaN if not before the rally end."""
    rows = []
    pl = gt.players.set_index(["player_id", "frame"]).sort_index()
    fps = gt.fps
    for _, r in gt.rallies.iterrows():
        rs = gt.shots[gt.shots["rally_id"] == r["rally_id"]]
        end_f = int(round(r["t_end"] * fps))
        ret = rs[rs["idx"] == 2]
        third = rs[rs["idx"] == 3]
        cases = []
        if len(ret):
            cases.append((ret.iloc[0]["player_id"], int(ret.iloc[0]["frame"])))
        if len(third):
            team = third.iloc[0]["team"]
            for p in gt.players[gt.players["team"] == team]["player_id"].unique():
                cases.append((p, int(third.iloc[0]["frame"])))
        for p, f0 in cases:
            ys = pl.loc[p]["y"]
            seg = ys.loc[f0:end_f]
            m = at_line_mask(seg.to_numpy())
            if m.any():
                f1 = int(seg.index[np.argmax(m)])
                val = (f1 - f0) / fps
            else:
                val = np.nan
            rows.append({"rally_id": r["rally_id"], "player_id": p, "k3": val})
    return pd.DataFrame(rows)


def partner_distance_gt(gt, in_rally_only: bool = True) -> dict:
    """K18 mean partner distance per team from ground truth."""
    fps = gt.fps
    P = gt.players
    mask = np.zeros(P["frame"].max() + 1, dtype=bool)
    if in_rally_only:
        for _, r in gt.rallies.iterrows():
            mask[int(round(r["t_start"] * fps)) : int(round(r["t_end"] * fps)) + 1] = True
    else:
        mask[:] = True
    out = {}
    for team, grp in P.groupby("team"):
        ids = sorted(grp["player_id"].unique())
        if len(ids) != 2:
            continue
        a = grp[grp["player_id"] == ids[0]].set_index("frame")
        b = grp[grp["player_id"] == ids[1]].set_index("frame")
        d = np.hypot(a["x"] - b["x"], a["y"] - b["y"])
        d = d[mask[d.index.to_numpy()]]
        out[team] = float(d.mean())
    return out
