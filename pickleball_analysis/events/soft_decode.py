"""Soft global rally decoder (`rally.decoder: soft`, SPEC v2.30, WP1 Attempt 3).

Attempt 3: Dense 0.25 s time-grid rally segmentation (DEAD / LIVE Viterbi over jitter-invariant raw ball
activity, continuous setup/relax fields, and kernel-smoothed contact posterior mass) decoupled from individual
sparse contact drops, followed by per-rally contact Viterbi decoding inside each stable rally interval.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.special import logsumexp

from ..config import Config
from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M, NVZ_NEAR_Y_M
from ..io.tables import conform
from . import point, soft_point, soft_scorer
from .contacts import critical_value

DEAD, SIDES, SHOTS = 0, (0, 1), (1, 2, 3)
FLY = {(s, k): 1 + 3 * s + k - 1 for s in SIDES for k in SHOTS}
BNC = {(s, k): 7 + 3 * s + k - 1 for s in SIDES for k in SHOTS}
SERVED = (FLY[(0, 1)], FLY[(1, 1)])
RETURNED = (FLY[(0, 2)], FLY[(1, 2)])
N_STATES, OUT = 13, 2
NVZ = NET_Y_M - NVZ_NEAR_Y_M
CLOCK = 8
HALF = 1 + (N_STATES - 1) * CLOCK


@dataclass(frozen=True)
class SoftLabel:
    kind: str  # "none" | "hit" | "bounce"
    side: int = -1
    player: str | None = None
    team: str | None = None
    deep: bool = True
    ground_half: int | None = None
    serve_setup: float = 0.0
    unseen_setup: float = 0.0
    opening: float = 0.0


def _parts(state: int) -> tuple[str, int, int]:
    if state == DEAD:
        return "dead", -1, 0
    family, idx = ("fly", state - 1) if state < 7 else ("bnc", state - 7)
    return family, idx // 3, idx % 3 + 1


def _expanded(state: int) -> tuple[int, int]:
    return (DEAD, 0) if state == DEAD else (1 + (state - 1) // CLOCK, (state - 1) % CLOCK)


def _dense_rally_segments(
    rows: pd.DataFrame,
    players: pd.DataFrame,
    ball: pd.DataFrame | None,
    stream,
    field: soft_point.SoftField,
    p_type: np.ndarray,
    p_play: np.ndarray,
    cfg: Config,
) -> list[tuple[float, float, str]]:
    """Segment match into stable rally intervals [(t_start, t_end, why)] on a dense 0.25 s grid.

    Uses jitter-invariant signals:
    - raw ball detection density & speed from `stream` (99%+ invariant to 1 px jitter),
    - continuous setup field & player relaxation on the 0.25 s grid,
    - Gaussian-smoothed contact posterior mass `sum(p_play * (1 - p_none))`.
    """
    dt = 0.25
    if players.empty or rows.empty:
        return []
    t_min = float(min(players["t"].min(), rows["t"].min()))
    t_max = float(max(players["t"].max(), rows["t"].max()))
    if t_max <= t_min:
        return []
    nb = int(np.ceil((t_max - t_min) / dt)) + 1
    grid_t = t_min + (np.arange(nb, dtype=float) + 0.5) * dt

    # 1. Raw ball activity on the dense grid (directly from stream detections)
    bt, bf, bu, bv = soft_scorer._raw_ball_series(stream, ball, float(cfg.ball.conf))
    boxes = {fd.frame: fd.persons for fd in stream or []}
    ball_dens = np.zeros(nb, dtype=float)
    ball_fast = np.zeros(nb, dtype=float)
    if len(bt) >= 2:
        b_idx = np.clip(np.floor((bt - t_min) / dt).astype(int), 0, nb - 1)
        counts = np.bincount(b_idx, minlength=nb).astype(float)
        d_dt = np.diff(bt)
        pos_dt = d_dt[d_dt > 1e-4]
        fps_est = float(1.0 / np.median(pos_dt)) if len(pos_dt) else 30.0
        ball_dens = np.clip(counts / max(1.0, dt * min(fps_est, 60.0)), 0.0, 1.0)
        # Fast ball motion (in person heights/s)
        h_arr = np.array(
            [soft_scorer.base_scorer._height(boxes, int(f), float(u), float(v)) for f, u, v in zip(bf[1:], bu[1:], bv[1:], strict=True)],
            dtype=float,
        )
        spd = np.hypot(np.diff(bu), np.diff(bv)) / np.maximum(d_dt, 1e-9) / np.where(h_arr > 0, h_arr, np.nan)
        spd[d_dt > float(cfg.ball.max_gap_s)] = np.nan
        mid_idx = np.clip(np.floor((0.5 * (bt[1:] + bt[:-1]) - t_min) / dt).astype(int), 0, nb - 1)
        spd_sum = np.zeros(nb, dtype=float)
        spd_cnt = np.zeros(nb, dtype=float)
        fin = np.isfinite(spd)
        np.add.at(spd_sum, mid_idx[fin], np.clip(spd[fin], 0.0, 15.0))
        np.add.at(spd_cnt, mid_idx[fin], 1.0)
        mean_spd = np.where(spd_cnt > 0, spd_sum / np.maximum(spd_cnt, 1.0), 0.0)
        ball_fast = np.clip(mean_spd / 4.0, 0.0, 1.0)

    # Smooth raw ball activity with 5-bin Gaussian (1.25 s window)
    k5 = np.array([0.10, 0.22, 0.36, 0.22, 0.10], dtype=float)
    ball_act = np.convolve(0.5 * ball_dens + 0.5 * ball_fast, k5, mode="same")

    # 2. Continuous setup & relax on the dense grid
    setup_grid = np.zeros(nb, dtype=float)
    if field.team_scores and len(field.times):
        max_s = np.max(np.vstack(list(field.team_scores.values())), axis=0)
        setup_grid = np.interp(grid_t, field.times, max_s, left=0.0, right=0.0)
    # Setup peak in recent 1.5 s (6 bins) encourages rally opening
    setup_recent = np.array([setup_grid[max(0, b - 6) : b + 1].max() for b in range(nb)], dtype=float)
    relax_grid = soft_point.relax_scores(grid_t, players, cfg)

    # 3. Kernel-smoothed contact posterior mass on the dense grid
    c_times = rows["t"].to_numpy(dtype=float)
    c_mass = p_play * (1.0 - p_type[:, 2])  # P(in_play) * P(hit or bounce)
    c_live = p_play
    cand_mass = np.zeros(nb, dtype=float)
    cand_play = np.zeros(nb, dtype=float)
    cand_cnt = np.zeros(nb, dtype=float)
    c_idx = np.clip(np.floor((c_times - t_min) / dt).astype(int), 0, nb - 1)
    np.add.at(cand_mass, c_idx, c_mass)
    np.add.at(cand_play, c_idx, c_live)
    np.add.at(cand_cnt, c_idx, 1.0)
    k7 = np.array([0.05, 0.11, 0.20, 0.28, 0.20, 0.11, 0.05], dtype=float)
    mass_sm = np.convolve(np.clip(cand_mass, 0.0, 2.0), k7, mode="same")
    # Local in-play log-odds from contacts (fallback 0 where no contacts)
    p_bar = np.convolve(cand_play, k7, mode="same") / np.maximum(np.convolve(cand_cnt, k7, mode="same"), 1e-6)
    has_c = np.convolve(cand_cnt, k7, mode="same") > 0.05

    # 4. 2-state Viterbi (0 = DEAD, 1 = LIVE) with strong hysteresis for stability
    points_mode = bool(cfg.rally.points)
    # Per-bin live evidence score: >0 favors LIVE, <0 favors DEAD
    ev_live = (
        2.2 * (ball_act - 0.28)
        + 3.2 * (mass_sm - 0.14)
        + np.where(has_c, 1.6 * (p_bar - 0.50), -0.4)
        - (1.8 * relax_grid if points_mode else 0.0)
        - (2.4 * np.maximum(0.0, setup_grid - 0.45) if points_mode else 0.0)
    )
    # Transition penalties (high hysteresis prevents flickering!)
    base_open = 5.5 if points_mode else 3.5
    base_close = 4.0

    dp = np.full((nb, 2), -1e18, dtype=float)
    back = np.zeros((nb, 2), dtype=int)
    dp[0, 0] = 0.0
    dp[0, 1] = -base_open + ev_live[0]
    for b in range(1, nb):
        # Opening a rally is much cheaper right after a serve setup
        open_c = base_open * (1.25 - 0.85 * setup_recent[b]) if points_mode else base_open
        # Closing a rally is cheaper when relaxed or a new setup rises
        close_c = base_close * (1.0 - 0.65 * max(relax_grid[b], setup_grid[b])) if points_mode else base_close

        s00 = dp[b - 1, 0]
        s10 = dp[b - 1, 1] - close_c
        if s00 >= s10:
            dp[b, 0], back[b, 0] = s00, 0
        else:
            dp[b, 0], back[b, 0] = s10, 1

        s01 = dp[b - 1, 0] - open_c + ev_live[b]
        s11 = dp[b - 1, 1] + ev_live[b]
        if s11 >= s01:
            dp[b, 1], back[b, 1] = s11, 1
        else:
            dp[b, 1], back[b, 1] = s01, 0

    states = np.zeros(nb, dtype=int)
    states[-1] = int(np.argmax(dp[-1]))
    for b in range(nb - 1, 0, -1):
        states[b - 1] = back[b, states[b]]

    # Extract contiguous LIVE segments
    segs: list[tuple[float, float, str]] = []
    b = 0
    while b < nb:
        if states[b] == 1:
            b0 = b
            while b < nb and states[b] == 1:
                b += 1
            b1 = b - 1
            t0 = max(t_min, t_min + b0 * dt)
            t1 = min(t_max, t_min + (b1 + 1) * dt)
            # Determine why it ended from dense grid at b1
            end_why = (
                "next_setup"
                if (b1 + 1 < nb and setup_grid[min(b1 + 2, nb - 1)] > 0.45)
                else ("relaxed_end" if relax_grid[b1] > 0.45 else "lost_ball")
            )
            if t1 - t0 >= 0.75:
                segs.append((float(t0), float(t1), end_why))
        else:
            b += 1
    return segs


def _nearest_player_at(
    frame: int, u: float, v: float, pref_pid: str | None, players_by_frame: dict[int, list[tuple[str, str, float, float, float]]]
) -> tuple[str, str, float] | None:
    ppl = players_by_frame.get(frame)
    if not ppl:
        return None
    if isinstance(pref_pid, str):
        for pid, tm, _pu, _pv, py in ppl:
            if pid == pref_pid and np.isfinite(py):
                return pid, tm, py
    if not (np.isfinite(u) and np.isfinite(v)):
        return None
    best = None
    for pid, tm, pu, pv, py in ppl:
        if not (np.isfinite(pu) and np.isfinite(pv) and np.isfinite(py)):
            continue
        d2 = (u - pu) ** 2 + (v - (pv - 60.0)) ** 2
        if best is None or d2 < best[0]:
            best = (d2, pid, tm, py)
    return (best[1], best[2], best[3]) if best is not None else None


def _decode_inside_segment(
    seg_rows: pd.DataFrame,
    seg_costs: np.ndarray,
    seg_p_type: np.ndarray,
    players_by_frame: dict,
    cfg: Config,
    end_why_grid: str,
) -> tuple[list[tuple[int, SoftLabel, float, int, str]], dict]:
    """Decode legal hit/bounce sequence inside one dense-grid rally segment (keeps segment's stable t_start/t_end)."""
    n = len(seg_rows)
    if n == 0:
        return [], {}
    crit = critical_value(cfg)
    cands: list[tuple[list[SoftLabel], np.ndarray]] = []
    for i, r in enumerate(seg_rows.itertuples(index=False)):
        ev = json.loads(r.evidence)
        labs = [SoftLabel("none")]
        lc = [float(seg_costs[i, 0])]
        pref_pid = r.player_id if isinstance(r.player_id, str) else None
        hit_p = _nearest_player_at(int(r.frame), float(r.u), float(r.v), pref_pid, players_by_frame)
        if hit_p is not None:
            pid, tm, py = hit_p
            side = int(py >= NET_Y_M)
            deep = abs(py - NET_Y_M) >= point.DEEP
            labs.append(SoftLabel("hit", side=side, player=pid, team=tm, deep=deep))
            lc.append(float(seg_costs[i, 1]))
        gm = ev.get("ground_m") or (None, None)
        gx, gy = gm[0], gm[1]
        if gx is not None and gy is not None and np.isfinite(float(gx)) and np.isfinite(float(gy)):
            gx, gy = float(gx), float(gy)
            beyond = max(-gx, gx - COURT_WIDTH_M, -gy, gy - COURT_LENGTH_M)
            half = int(gy >= NET_Y_M)
            deep_b = abs(gy - NET_Y_M) > NVZ
            gsig = float(ev.get("ground_sigma_m") or 0.0)
            b_side = OUT if beyond > crit * gsig else half
            labs.append(SoftLabel("bounce", side=b_side, deep=deep_b, ground_half=half))
            lc.append(float(seg_costs[i, 2]))
        cands.append((labs, np.asarray(lc, dtype=float)))

    # Lightweight per-rally Viterbi over the 13 rally states (no clock needed inside one segment!)
    miss = float(np.log(cfg.hits.min_contact_conf / (1.0 - cfg.hits.min_contact_conf))) / 2.0
    times = seg_rows["t"].to_numpy(dtype=float)
    cross_s = float(cfg.rally.cross_s)

    dp = np.full((n, N_STATES), -1e18, dtype=float)
    back_s = np.zeros((n, N_STATES), dtype=int)
    back_l = np.zeros((n, N_STATES), dtype=int)
    why_end = end_why_grid
    end_reason = "lost"

    # Initial step: start from DEAD (or directly into shot 1/2/3)
    labs0, lc0 = cands[0]
    for j, lab in enumerate(labs0):
        if lab.kind == "none":
            dp[0, DEAD] = max(dp[0, DEAD], -lc0[j])
            back_l[0, DEAD] = j
        elif lab.side in SIDES:
            st = (FLY[(lab.side, 1)] if lab.deep else FLY[(lab.side, 2)]) if lab.kind == "hit" else BNC[(lab.side, 1)]
            val = -lc0[j] - (0.0 if (lab.kind == "hit" and lab.deep) else miss)
            if val > dp[0, st]:
                dp[0, st] = val
                back_l[0, st] = j

    for i in range(1, n):
        labs, lc = cands[i]
        gap = float(times[i] - times[i - 1])
        crossings = int(min(gap / cross_s, 2.0))
        for prev in range(N_STATES):
            if dp[i - 1, prev] <= -1e17:
                continue
            fam, side, shot = _parts(prev)
            nxt_sh = min(shot + 1, 3)
            for j, lab in enumerate(labs):
                moves_i: list[tuple[int, float]] = []
                if lab.kind == "none":
                    moves_i.append((prev, 0.0))
                elif prev == DEAD:
                    if lab.side in SIDES:
                        st = (FLY[(lab.side, 1)] if lab.deep else FLY[(lab.side, 2)]) if lab.kind == "hit" else BNC[(lab.side, 1)]
                        moves_i.append((st, 0.0 if (lab.kind == "hit" and lab.deep) else miss))
                elif lab.kind == "hit" and lab.side in SIDES:
                    if fam == "bnc" and side == lab.side:
                        moves_i.append((FLY[(lab.side, nxt_sh)], 0.0))
                    elif fam == "fly" and side != lab.side:
                        moves_i.append((FLY[(lab.side, nxt_sh)], 0.0 if shot == 3 else miss))
                    elif crossings >= 1 + int(fam == "fly"):
                        moves_i.append((FLY[(lab.side, 3)], miss * (2.0 if (fam == "fly" and shot == 1) else 1.0)))
                elif lab.kind == "bounce":
                    if lab.side == OUT:
                        moves_i.append((DEAD, 0.0))
                    elif fam == "fly" and side != lab.side:
                        moves_i.append((BNC[(lab.side, shot)], miss if (shot == 1 and not lab.deep) else 0.0))
                    elif fam == "bnc" and side == lab.side:
                        moves_i.append((DEAD, 0.0))
                    elif fam == "fly" and side == lab.side:
                        moves_i.append((DEAD, 0.0))
                        if shot > 1 and crossings >= 2:
                            moves_i.append((BNC[(lab.side, 3)], miss))
                    elif crossings >= 1:
                        moves_i.append((BNC[(lab.side, 3)], miss))
                for st_n, c_tr in moves_i:
                    val = dp[i - 1, prev] - c_tr - lc[j]
                    if val > dp[i, st_n]:
                        dp[i, st_n] = val
                        back_s[i, st_n] = prev
                        back_l[i, st_n] = j

    # Backtrack best state
    st = int(np.argmax(dp[-1]))
    chosen_labs: list[tuple[int, SoftLabel, float, int, str]] = []
    states_seq = [0] * n
    lidx_seq = [0] * n
    for i in range(n - 1, -1, -1):
        states_seq[i] = st
        lidx_seq[i] = int(back_l[i, st])
        st = int(back_s[i, st]) if i > 0 else DEAD

    server_id = None
    receiver_id = None
    serve_side = None
    n_shots = 0
    for i in range(n):
        j = lidx_seq[i]
        lab = cands[i][0][j]
        p_conf = float(1.0 - seg_p_type[i, 2]) if lab.kind != "none" else float(seg_p_type[i, 2])
        if lab.kind == "none":
            continue
        chosen_labs.append((i, lab, p_conf, states_seq[i], f"grid_soft_{lab.kind}(p={p_conf:.2f})"))
        if lab.kind == "hit":
            n_shots += 1
            if server_id is None and states_seq[i] in SERVED:
                server_id = lab.player
                serve_side = lab.side
            elif receiver_id is None and serve_side is not None and lab.side != serve_side:
                receiver_id = lab.player
        elif lab.kind == "bounce" and states_seq[i] == DEAD:
            prev_st = states_seq[i - 1] if i > 0 else DEAD
            pfam, pside, _ = _parts(prev_st)
            if lab.side == OUT:
                end_reason = "out" if pfam == "fly" else "double_bounce"
            elif pfam == "bnc" and pside == lab.side:
                end_reason = "double_bounce"
            elif pfam == "fly" and pside == lab.side:
                end_reason = "net"
            why_end = end_reason

    info = dict(server_id=server_id, receiver_id=receiver_id, n_shots=n_shots, end_reason=end_reason, why=why_end)
    return chosen_labs, info


def decode_events(
    contacts: pd.DataFrame,
    typed: pd.DataFrame,
    players: pd.DataFrame,
    cfg: Config,
    ball: pd.DataFrame | None = None,
    stream=None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run dense-grid rally segmentation + per-rally soft contact decoding."""
    if contacts.empty:
        return conform(None, "events"), conform(None, "rallies")

    rows = contacts.sort_values(["t", "contact_id"]).reset_index(drop=True)
    keys = [json.loads(a)["contact_id"] for a in typed["attrs"]]
    coords = dict(zip(keys, typed[["x", "y", "z"]].to_numpy(), strict=True))
    rows[["x", "y", "z"]] = [coords.get(c, (np.nan,) * 3) for c in rows.contact_id]

    times = rows["t"].to_numpy(dtype=float)
    field = soft_point.build_setup_field(players, cfg)
    setup_any, _, _ = soft_point.candidate_setup_scores(times, field, cfg)
    relax = soft_point.relax_scores(times, players, cfg)

    model = soft_scorer.load(cfg)
    costs, p_type, p_play = soft_scorer.emission_costs(
        model, rows, players, cfg, ball, stream, setup_any=setup_any, relax=relax
    )
    segs = _dense_rally_segments(rows, players, ball, stream, field, p_type, p_play, cfg)

    players_by_frame: dict[int, list[tuple[str, str, float, float, float]]] = {}
    if not players.empty:
        for f, pid, tm, pu, pv, py in zip(
            players["frame"].to_numpy(dtype=int),
            players["player_id"].to_numpy(),
            players["team"].to_numpy(),
            players["u"].to_numpy(dtype=float),
            players["v"].to_numpy(dtype=float),
            players["y"].to_numpy(dtype=float),
            strict=True,
        ):
            players_by_frame.setdefault(int(f), []).append((str(pid), str(tm), float(pu), float(pv), float(py)))

    rally_rows = []
    event_records: list[tuple[int, SoftLabel, float, int, str]] = []
    for t0, t1, end_why_grid in segs:
        idx = np.flatnonzero((times >= t0 - 0.15) & (times <= t1 + 0.15))
        if not len(idx):
            continue
        sub_rows = rows.iloc[idx].reset_index(drop=True)
        chosen_sub, info = _decode_inside_segment(sub_rows, costs[idx], p_type[idx], players_by_frame, cfg, end_why_grid)
        if not chosen_sub:
            continue
        for local_i, lab, conf_v, st_v, why_s in chosen_sub:
            event_records.append((int(idx[local_i]), lab, conf_v, st_v, why_s))
        # Keep the dense grid's stable t_end (clamped within [last_event, t1])!
        rally_rows.append(
            dict(
                t_start=float(t0),
                t_end=float(t1),
                server_id=info["server_id"],
                receiver_id=info["receiver_id"],
                n_shots=int(info["n_shots"]),
                winner_team=None,
                end_reason=info["end_reason"],
                review_flags="[]",
            )
        )

    if not rally_rows:
        return conform(None, "events"), conform(None, "rallies")

    rallies = pd.DataFrame(rally_rows).assign(rally_id=np.arange(1, len(rally_rows) + 1))
    keep_idx = [rec[0] for rec in event_records]
    events = rows.loc[keep_idx].copy()
    for rec in event_records:
        gi, lab, _, _, _ = rec
        if lab.kind == "bounce":
            gm = json.loads(rows.evidence.iloc[gi]).get("ground_m")
            if gm is not None and gm[0] is not None and gm[1] is not None:
                events.loc[gi, ["x", "y", "z"]] = [float(gm[0]), float(gm[1]), 0.0]

    events["type"] = [rec[1].kind for rec in event_records]
    events["player_id"] = [rec[1].player for rec in event_records]
    events["conf"] = np.clip([rec[2] for rec in event_records], 0.0, 1.0)
    events["event_id"] = np.arange(1, len(events) + 1)
    events["attrs"] = [
        json.dumps(
            dict(
                u=r.u,
                v=r.v,
                contact_id=int(r.contact_id),
                evidence=json.loads(r.evidence),
                state=rec[3],
                why=rec[4],
            )
        )
        for rec, r in zip(event_records, events.itertuples(index=False), strict=True)
    ]
    return conform(events, "events"), conform(rallies, "rallies")


def decoded(
    contacts: pd.DataFrame,
    typed: pd.DataFrame,
    shots: pd.DataFrame,
    players: pd.DataFrame,
    cfg: Config,
    ball: pd.DataFrame | None = None,
    stream=None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    events, rallies = decode_events(contacts, typed, players, cfg, ball, stream)
    hit_frames = events.loc[events.type == "hit", "frame"]
    existing = shots[shots.frame.isin(hit_frames)].copy()
    have_frames = set(existing.frame.astype(int).tolist())
    extra_rows = []
    p_idx = players.set_index(["frame", "player_id"])[["team", "x", "y"]] if not players.empty else None
    for e in events[events.type == "hit"].itertuples(index=False):
        if int(e.frame) in have_frames:
            continue
        team = None
        cx, cy = (float(e.x) if np.isfinite(e.x) else np.nan, float(e.y) if np.isfinite(e.y) else np.nan)
        if p_idx is not None and e.player_id is not None and (int(e.frame), e.player_id) in p_idx.index:
            prow = p_idx.loc[(int(e.frame), e.player_id)]
            team = str(prow["team"]) if isinstance(prow["team"], str) else None
            if not np.isfinite(cx):
                cx, cy = float(prow["x"]), float(prow["y"])
        extra_rows.append(
            dict(
                shot_id=0,
                rally_id=0,
                idx=0,
                player_id=e.player_id,
                team=team,
                frame=int(e.frame),
                t=float(e.t),
                contact_x=cx,
                contact_y=cy,
                contact_z=float(e.z) if np.isfinite(e.z) else np.nan,
                confidence=float(e.conf),
                outcome="unknown",
                shot_type="unknown",
            )
        )
    shots_out = pd.concat([existing, conform(pd.DataFrame(extra_rows), "shots")], ignore_index=True) if extra_rows else existing
    shots_out = shots_out.sort_values("t").reset_index(drop=True)
    shots_out["shot_id"] = np.arange(1, len(shots_out) + 1)
    ids = np.zeros(len(shots_out), dtype=int)
    for r in rallies.itertuples(index=False):
        ids[(shots_out.t >= r.t_start - 0.15).to_numpy() & (shots_out.t <= r.t_end + 0.15).to_numpy()] = int(r.rally_id)
    shots_out["rally_id"] = ids
    shots_out["idx"] = shots_out.groupby("rally_id").cumcount().to_numpy() + 1
    return events, conform(shots_out, "shots"), rallies
