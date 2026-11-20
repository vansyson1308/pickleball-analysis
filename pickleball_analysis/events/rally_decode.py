"""The rally decoder (SPEC 5.6 v2.12, D21b): the rules of pickleball as a sequence model over the contact candidates.
States DEAD, FLY(s, k) (in flight after shot k by side s; k 1 serve, 2 return, 3 later) and BNC(s, k) (bounced on side s)
with the time since the last event; labels none, a hit, a floor contact. A rally opens only where `point.py` allows,
once per setup or contact-free dead-ball period, and ends by the rules: one rally, one end per point, with hindsight
(Viterbi). Costs are log-odds in `gain` units: a start one, a broken rule or a piece of evidence half. Events: the MAP
rallies, inside them the candidates likelier an event than not (forward-backward), and a live tail bounce."""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.special import logsumexp

from ..config import Config
from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M, NVZ_NEAR_Y_M
from ..io.tables import conform
from . import point
from .contacts import critical_value
from .point import SERVE, UNDER_WAY

DEAD, SIDES, SHOTS = 0, (0, 1), (1, 2, 3)  # side 0: the near half (y < net), 1: the far half
FLY = {(s, k): 1 + 3 * s + k - 1 for s in SIDES for k in SHOTS}
BNC = {(s, k): 7 + 3 * s + k - 1 for s in SIDES for k in SHOTS}
SERVED, RETURNED = (FLY[(0, 1)], FLY[(1, 1)]), (FLY[(0, 2)], FLY[(1, 2)])  # the serve, the return in flight
N_STATES, OUT = 13, 2  # bounce "side" 2 = outside the court
NVZ = NET_Y_M - NVZ_NEAR_Y_M  # depth of the non-volley zone


@dataclass(frozen=True)
class Label:
    kind: str  # none | hit | bounce
    side: int = -1
    player: str | None = None
    start: int = 0  # how it may open a rally (`point.start`): 0 never, SERVE, UNSEEN, UNDER_WAY
    deep: bool = True  # a bounce: beyond the non-volley zone (a serve must land there)


def live(state: int) -> bool:
    return state != DEAD


def parts(state: int) -> tuple[str, int, int]:
    if state == DEAD:
        return "dead", -1, 0
    family, index = ("fly", state - 1) if state < 7 else ("bnc", state - 7)
    return family, index // 3, index % 3 + 1


def moves(state: int, label: Label, miss: float, start: float, crossings: int = 2):
    """(next state, cost, end reason) for one label from one state; [] = impossible. From DEAD: the serve (free), the
    bounce or return of an unseen serve (one or two contacts missed), a contact under way (one unit). A contact missed in
    between needs `crossings` of the net in the time since the last event (a tap or a dribble has none)."""
    family, side, shot = parts(state)
    nxt, s = min(shot + 1, 3), label.side
    if label.kind == "none":
        return [(state, 0.0, None)]
    if state == DEAD:
        if s not in SIDES or not label.start:
            return []
        if label.start == UNDER_WAY:
            return [((FLY if label.kind == "hit" else BNC)[(s, 3)], start, None)]
        if label.kind == "hit":
            return [(FLY[(s, 1)], 0.0, None)] if label.start == SERVE else [(FLY[(s, 2)], 2 * miss, None)]
        return [(BNC[(s, 1)], miss, None)] if label.deep else []
    if label.kind == "hit":
        if s not in SIDES:
            return []
        if family == "bnc" and side == s:
            return [(FLY[(s, nxt)], 0.0, None)]  # a groundstroke after the bounce on the hitter's side
        if family == "fly" and side != s:  # a volley: allowed from shot 3 on (two-bounce rule)
            return [(FLY[(s, nxt)], 0.0 if shot == 3 else miss, None)]
        # a contact missed in between (after a serve two: its bounce and the return); back over the net once or twice
        cost = miss * (2 if family == "fly" and shot == 1 else 1)
        return [(FLY[(s, 3)], cost, None)] if crossings >= 1 + (family == "fly") else []
    if s == OUT:  # a serve that lands out is a fault
        return [(DEAD, start if family == "fly" and shot == 1 else 0.0, "out" if family == "fly" else "double_bounce")]
    if family == "fly" and side != s:
        return [(BNC[(s, shot)], miss if shot == 1 and not label.deep else 0.0, None)]
    if family == "bnc" and side == s:
        return [(DEAD, 0.0, "double_bounce")]
    if family == "fly" and side == s:
        # did not cross (a serve that bounces on the server's side is a fault: rare), or a missed contact over there
        if shot == 1:
            return [(DEAD, start, "net")]
        return [(DEAD, 0.0, "net")] + [(BNC[(s, 3)], miss, None)] * (crossings >= 2)
    return [(BNC[(s, 3)], miss, None)] * (crossings >= 1)  # bounced on both sides: a contact missed in between


def gain(cfg: Config) -> float:
    """Log-odds of one piece of decisive evidence: min_contact_conf against its complement (19:1 -> 2.94)."""
    return float(np.log(cfg.hits.min_contact_conf / (1 - cfg.hits.min_contact_conf)))


CLOCK = 8  # live states carry the time since the rally's last event: lost_ball_s / (CLOCK - 1) steps, the last past it
HALF = 1 + (N_STATES - 1) * CLOCK  # the states once while the current setup's serve is unused, once when it is used


def expanded(state: int) -> tuple[int, int]:
    """(rally state, clock step) of an expanded state; 0 and HALF are DEAD."""
    state %= HALF
    return (DEAD, 0) if state == DEAD else (1 + (state - 1) // CLOCK, (state - 1) % CLOCK)


def transitions(labels, costs, gap, cfg: Config, miss: float, start: float, fresh=True, zoned=False, after=0, floor=0):
    """Per candidate: log-weight tensor W[prev, label, next] over the expanded states, and the end reasons. Past
    `rally.lost_ball_s` without an event the rally ends for free and going on costs a broken rule per lost_ball_s;
    before it ending costs one; a serve followed by nothing is a fault. A rally started in a setup (`zoned`) uses it
    until the candidates are in another (`fresh`), and one still live there is over (one unit to go on); the players
    off the court or apart after the previous candidate (`after`) price going on from the third shot on (QC, Question
    15); a live rally passing a floor contact (`floor`) without its bounce pays that piece of evidence (dead time
    explains it free). The clock rounds the time to its two nearest steps by chance, so that close candidates add up
    (forward-backward); `fix` lets the MAP path follow the likelier rounding for free, the other at the ratio."""
    step, size = cfg.rally.lost_ball_s / (CLOCK - 1), 2 * HALF
    weight = np.full((size, len(labels), size), -np.inf, dtype=np.float32)
    reasons: dict[tuple[int, int, int], str] = {}
    fix = np.zeros(size, dtype=np.float32)
    for prev in range(size):
        rally, clock = expanded(prev)
        used = prev >= HALF and not fresh
        starts = [(DEAD, 0.0, None, 0.0)]
        if live(rally):
            elapsed = clock * step + gap  # the clock, rounded by chance, stands for clock steps
            lost = elapsed > cfg.rally.lost_ball_s
            unseen = miss * elapsed / cfg.rally.lost_ball_s if lost else 0.0
            fault = start if rally in SERVED else 0.0  # a serve is followed by its bounce
            setup = fresh and zoned  # the players set up the next serve: the rally is over (one unit to go on)
            going = (rally, unseen + start * setup + miss * (after and parts(rally)[2] == 3), None, elapsed)
            starts = [going, (DEAD, fault + (0.0 if lost or setup else miss), "lost", 0.0)]
        for mid, c0, why0, elapsed in starts:
            x = min(CLOCK - 1.0, elapsed / step)
            ticks = [(int(x), 1 - x % 1), (int(x) + 1, x % 1)] if x < CLOCK - 1 else [(CLOCK - 1, 1.0)]
            fix[prev] = -np.log(max(s for _, s in ticks)) if mid != DEAD else fix[prev]
            for j, label in enumerate(labels):
                for nxt, c1, why1 in moves(mid, label, miss, start, int(min(elapsed / cfg.rally.cross_s, 2))):
                    opened = mid == DEAD and nxt != DEAD
                    for tick, share in ticks if nxt != DEAD and label.kind == "none" else [(0, 1.0)]:
                        if (opened and used) or share <= 0:
                            continue
                        index = (DEAD if nxt == DEAD else 1 + (nxt - 1) * CLOCK + tick) + HALF * (
                            used or opened and zoned
                        )
                        w = np.log(share) - (c0 + c1 + costs[j] + miss * (floor and label.kind == "none" and live(mid)))
                        if w > weight[prev, j, index]:
                            weight[prev, j, index], reasons[(prev, j, index)] = w, why1 or why0
    return weight, reasons, fix


def decode(candidates, times: np.ndarray, cfg: Config, lively=None, groups=None, relaxed=None, floors=None):
    """MAP label index per candidate (Viterbi), its posterior (forward-backward), the state path and the end reasons.
    `candidates[i]` = (labels, emission costs); `lively` (`liveness`): dead while the ball moves like play, or live while
    it moves like handling, costs one piece of evidence; `groups` (`point.groups`): the setup of each candidate, a
    dead-ball period without any candidate separating two as well (SPEC 5.7); `relaxed` (`point.relaxed`)."""
    start = gain(cfg)  # a rally start (and a serve fault) against the dead-time background
    miss, n = start / 2, len(candidates)  # a rule broken through an unseen contact: one piece of evidence
    if not n:
        return [], [], [], [], []
    lively = np.zeros(n, dtype=int) if lively is None else lively
    groups, floors = np.full(n, -1) if groups is None else groups, np.zeros(n) if floors is None else floors
    after = np.r_[False, np.zeros(n - 1, dtype=bool) if relaxed is None else relaxed[:-1]][:n]
    gaps = np.r_[np.inf, np.diff(times)][:n]
    fresh = (np.r_[-2, groups[:-1]][:n] != groups) | (gaps >= cfg.rally.min_dead_s)
    steps = [
        transitions(*c, gaps[i], cfg, miss, start, fresh[i], groups[i] >= 0, after[i], floors[i])
        for i, c in enumerate(candidates)
    ]
    dead = np.zeros(2 * HALF, dtype=bool)
    dead[[DEAD, HALF + DEAD]] = True
    for i, ((w, *_), sign) in enumerate(zip(steps, lively, strict=True)):
        weight = miss * min(1.0, gaps[i] / cfg.rally.lost_ball_s)  # the ball's motion weighs by time, not by candidates
        w[:, :, dead] -= weight * max(sign, 0)
        w[:, :, ~dead] -= weight * max(-sign, 0)
    size = 2 * HALF
    init = np.where(np.arange(size) == DEAD, 0.0, -np.inf)  # the clip opens in dead time
    alpha, beta, prev, nxt = np.zeros((n, size)), np.zeros((n, size)), init, np.zeros(size)
    for i, (w, *_) in enumerate(steps):
        prev = alpha[i] = logsumexp(prev[:, None, None] + w, axis=(0, 1))
    for i in range(n - 1, -1, -1):
        beta[i], nxt = nxt, logsumexp(steps[i][0] + nxt[None, None, :], axis=(1, 2))
    total, before = logsumexp(alpha[-1]), np.vstack([init, alpha[:-1]])
    joint = (before[i][:, None, None] + w + beta[i][None, None, :] for i, (w, *_) in enumerate(steps))  # one at a time
    posterior = [np.exp(logsumexp(x, axis=(0, 2)) - total) for x in joint]
    score, back = init.copy(), []  # Viterbi with back-pointers over (state, label)
    for w, _, fix in steps:
        flat = score[:, None, None] + w
        flat[:, 0, ~dead] += fix[:, None]  # label 0 is `none`: the clock's likelier rounding is free on the MAP path
        flat = flat.reshape(-1, size)
        back.append(np.argmax(flat, axis=0))
        score = flat[back[-1], np.arange(size)]
    state, path, chosen, why = int(np.argmax(score)), [], [], []
    for i in range(n - 1, -1, -1):
        p, j = divmod(int(back[i][state]), len(candidates[i][0]))
        path.append(state)
        chosen.append(j)
        why.append(steps[i][1].get((p, j, state)))
        state = p
    path, chosen, why = [expanded(s)[0] for s in path[::-1]], chosen[::-1], why[::-1]
    confidence = [float(posterior[i][j]) for i, j in enumerate(chosen)]
    return chosen, confidence, path, why, posterior


def rallies_from_path(times: np.ndarray, labels: list[Label], path: list[int], why: list, team_of) -> pd.DataFrame:
    """Rallies from the decoded path: start at the serve, or at the first contact seen of a rally whose serve was unseen
    or that was under way (a return or a bounce), end at the rally's last event when the ball is dead."""
    rows, open_rally, prev = [], None, DEAD
    for t, label, state, reason in zip(times, labels, path, why, strict=True):
        serve = label.kind != "none" and state != DEAD and (prev == DEAD or reason == "lost")
        if open_rally is not None and (serve or state == DEAD):
            lost = None if serve or reason not in ("double_bounce", "out", "net") else parts(prev)[1]  # who lost
            if not serve and label.kind != "none":
                open_rally["t_end"] = float(t)
            open_rally.update(end_reason="lost" if serve else reason or "lost")
            open_rally["winner_team"] = None if lost is None else team_of(1 - lost, open_rally["t_end"])
            rows.append(open_rally)
            open_rally = None
        if serve:  # the server is known when the serve is seen; an unseen serve came from the other half
            server, receiver = label.player if state in SERVED else None, label.player if state in RETURNED else None
            side = label.side if state in SERVED else 1 - label.side if parts(state)[2] < 3 else None
            shots = int(label.kind == "hit")
            open_rally = dict(t_start=float(t), t_end=float(t), server_id=server, receiver_id=receiver, n_shots=shots)
            open_rally["side"] = side
        elif open_rally is not None and label.kind != "none":
            open_rally["t_end"] = float(t)
            if label.kind == "hit":
                open_rally["n_shots"] += 1
                if open_rally["side"] not in (None, label.side) and open_rally["receiver_id"] is None:
                    open_rally["receiver_id"] = label.player
        prev = state
    if open_rally is not None:
        rows.append({**open_rally, "end_reason": "lost", "winner_team": None})
    names = ["t_start", "t_end", "server_id", "receiver_id", "n_shots", "winner_team", "end_reason"]
    return pd.DataFrame(rows, columns=names).assign(rally_id=np.arange(1, len(rows) + 1))[["rally_id", *names]]


TIE = 0.1  # a tenth of a vote: the candidate layer's confidence orders two candidates of one contact


def hit_votes(ev: dict, cfg: Config) -> int:
    """Evidence for a paddle contact in play, in half-units of `gain`: the 2-D break typed paddle (+1), unless the pose
    puts the ball in a hand (-2: at a wrist that does not swing, `pose.in_hand`). The ball's image speed does not vote."""
    fl, speed = ev.get("pose_wrist_fl"), ev.get("pose_wrist_speed")
    held = fl is not None and speed is not None and fl <= cfg.pose.in_hand[0] and speed < cfg.pose.in_hand[1]
    return -1 if held else 1


MIN_BOX_PX = 1.0  # a degenerate person box never divides by zero


def liveness(ball: pd.DataFrame | None, stream, times: np.ndarray, cfg: Config) -> np.ndarray:
    """Per candidate: +1 when the ball moves like play around it, -1 like handling, 0 unknown. Depth-free (F-v2-36): the
    median over +-`rally.lost_ball_s` of the ball's image speed in heights per second of the person box nearest it (a
    detected person: the players' rows carry no box), against `rally.live_hps`, neutral between its two values. Many
    observations aggregated: steadier than one contact's speed."""
    out = np.zeros(len(times), dtype=int)
    seen = None if ball is None or stream is None else ball[ball.source == "det"].dropna(subset=["u", "v"])
    if seen is None or len(seen) < 2:
        return out
    seen, boxes = seen.sort_values("t"), {fd.frame: fd.persons for fd in stream}
    clock, uv = seen.t.to_numpy(float), seen[["u", "v"]].to_numpy(float)

    def height(f, u: float, v: float) -> float:  # of the nearest detected person's box
        near = min(boxes.get(int(f), []), key=lambda b: (b.center[0] - u) ** 2 + (b.center[1] - v) ** 2, default=None)
        return np.nan if near is None else max(near.height, MIN_BOX_PX)

    dt, h = np.diff(clock), np.array([height(f, u, v) for f, (u, v) in zip(seen.frame, uv, strict=True)])
    speed = np.linalg.norm(np.diff(uv, axis=0), axis=1) / np.maximum(dt, 1e-9) / h[1:]
    speed[dt > cfg.ball.max_gap_s] = np.nan  # only consecutive observations
    mid, w, (slow, fast) = (clock[1:] + clock[:-1]) / 2, cfg.rally.lost_ball_s, cfg.rally.live_hps
    for i, t in enumerate(times):
        near = speed[(mid > t - w) & (mid < t + w) & np.isfinite(speed)]
        if len(near):
            out[i] = 1 if np.median(near) >= fast else -1 if np.median(near) < slow else 0
    return out


def options(row, where: pd.DataFrame, cfg: Config, begin) -> tuple[list[Label], np.ndarray]:
    """The labels of one candidate and their emission costs (-log likelihood ratio against dead time); `begin(t, team,
    side, deep)` = `point.start`. A paddle candidate may be a bounce at its ground point (F-v2-42): its 2-D type votes
    for the hit and against the bounce, the pose on the hit (`hit_votes`). A floor candidate is never a hit (no fitted
    contact point, no shot: SPEC 5.6); hand, none and foreign candidates are never events."""
    ev, labels, votes = json.loads(row.evidence), [Label("none")], [0]
    if row.kind == "paddle" and (row.frame, row.player_id) in where.index:
        y, team = where.at[(row.frame, row.player_id), "y"], where.at[(row.frame, row.player_id), "team"]
        side = int(float(y) >= NET_Y_M)
        deep = abs(float(y) - NET_Y_M) >= point.DEEP  # a server stands deep (his feet are seen inside the far line)
        labels.append(Label("hit", side, row.player_id, start=begin(row.t, team, side, deep)))
        votes.append(hit_votes(ev, cfg) + TIE * float(np.nan_to_num(row.conf)))
    x, y = ev.get("ground_m") or (None, None)
    if (row.kind == "floor" or len(labels) > 1) and x is not None and y is not None:
        # out only when clearly beyond a line (lines are in, an uncertain call scores in: USAP 8.B, 8.D)
        beyond = max(-x, x - COURT_WIDTH_M, -y, y - COURT_LENGTH_M)
        side = OUT if beyond > critical_value(cfg) * (ev.get("ground_sigma_m") or 0.0) else int(y >= NET_Y_M)
        labels.append(Label("bounce", side, deep=abs(y - NET_Y_M) > NVZ, start=begin(row.t, None, side, False)))
        votes.append(1 if row.kind == "floor" else -1)
    return labels, -gain(cfg) / 2 * np.array(votes, dtype=float)


def decode_events(
    contacts, typed: pd.DataFrame, players: pd.DataFrame, cfg: Config, ball: pd.DataFrame | None = None, stream=None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The clip's typed events (a posterior confidence each) and its rallies, decoded from the contact candidates;
    `typed` = the events of the typed kinds of the same stage, whose x, y, z the events keep."""
    points = {
        json.loads(a)["contact_id"]: (x, y, z)
        for a, x, y, z in zip(typed["attrs"], typed.x, typed.y, typed.z, strict=True)
    }
    rows = contacts.sort_values(["t", "contact_id"]).reset_index(drop=True)
    rows[["x", "y", "z"]] = [points.get(c, (np.nan,) * 3) for c in rows.contact_id] if len(rows) else np.empty((0, 3))
    if rows.empty:
        return conform(None, "events"), conform(None, "rallies")
    where = players.set_index(["frame", "player_id"])[["y", "team"]]
    zones, opened = point.setups(players, cfg), point.openings(players, cfg)
    candidates = [options(r, where, cfg, lambda *a: point.start(*a, zones, opened, cfg)) for r in rows.itertuples()]
    times = rows.t.to_numpy(float)
    found = liveness(ball, stream, times, cfg), point.groups(times, zones, cfg), point.relaxed(times, players, cfg)
    floors = [r.kind == "floor" and len(c[0]) > 1 for r, c in zip(rows.itertuples(), candidates, strict=True)]
    chosen, confidence, path, why, posterior = decode(candidates, times, cfg, *found, floors)
    labels = [c[0][j] for c, j in zip(candidates, chosen, strict=True)]
    frames = np.sort(players.frame.unique())

    def team_of(side: int, t: float) -> str | None:
        """The team on one half at a clock (players' rows of the nearest frame)."""
        frame = frames[np.argmin(np.abs(frames - rows.frame.iloc[np.argmin(np.abs(rows.t - t))]))]
        here = players[(players.frame == frame) & ((players.y >= NET_Y_M) == bool(side))].team.dropna()
        return here.mode().iloc[0] if len(here) else None

    rallies = rallies_from_path(rows.t.to_numpy(float), labels, path, why, team_of)
    # The rules find the rallies; inside one a candidate typed paddle or floor whose event is more likely than not is an
    # event even off the MAP path (the 2-D layer misses contacts, so a rule the stream seems to break is no reason to drop
    # one). After the rally's last event, while the path is still live, only a bounce: the last one.
    inside = np.zeros(len(rows), dtype=bool)
    for r in rallies.itertuples():
        inside |= rows.t.between(r.t_start, r.t_end).to_numpy()
    for i, (options_i, _) in enumerate(candidates):
        j = 1 + int(np.argmax(posterior[i][1:])) if len(options_i) > 1 else 0  # the likelier event
        tail = live(path[i]) and options_i[j].kind == "bounce"
        if labels[i].kind == "none" and j and (inside[i] or tail) and 1 - posterior[i][0] >= 0.5:  # an event, likely
            labels[i], confidence[i] = options_i[j], float(posterior[i][j])
    keep = [i for i, label in enumerate(labels) if label.kind != "none"]
    clock, kinds = rows.t.to_numpy()[keep], np.array([labels[i].kind for i in keep])
    following = np.r_[rallies.t_start.to_numpy()[1:], np.inf][: len(rallies)]
    for k, (begin, until) in enumerate(zip(rallies.t_start, following, strict=True)):  # a rally ends at its last event
        mine = (clock >= begin) & (clock < until)
        rallies.loc[k, "t_end"] = max(float(rallies.t_end.iloc[k]), float(clock[mine].max()) if mine.any() else 0.0)
        rallies.loc[k, "n_shots"] = int((mine & (kinds == "hit")).sum())
    events = rows.loc[keep].copy()
    for i in keep:  # a paddle candidate retyped a bounce is on the floor at its ground point
        if labels[i].kind == "bounce" and rows.kind.iloc[i] == "paddle":
            events.loc[i, ["x", "y", "z"]] = [*json.loads(rows.evidence.iloc[i])["ground_m"], 0.0]
    events["type"], events["player_id"] = [labels[i].kind for i in keep], [labels[i].player for i in keep]
    events["conf"], events["event_id"] = [confidence[i] for i in keep], np.arange(1, len(events) + 1)
    events["attrs"] = [
        json.dumps(dict(u=r.u, v=r.v, contact_id=int(r.contact_id), evidence=json.loads(r.evidence), state=path[i]))
        for i, r in zip(keep, events.itertuples(), strict=True)
    ]
    return conform(events, "events"), conform(rallies, "rallies")


def decoded(contacts, typed, shots: pd.DataFrame, players: pd.DataFrame, cfg: Config, ball=None, stream=None):
    """The decoder stage of the pipeline: events, the shots of its hits (rally id, index in the rally) and rallies."""
    events, rallies = decode_events(contacts, typed, players, cfg, ball, stream)
    shots = shots[shots.frame.isin(events.loc[events.type == "hit", "frame"])].sort_values("t").copy()
    shots["shot_id"], ids = np.arange(1, len(shots) + 1), np.zeros(len(shots), dtype=int)
    for r in rallies.itertuples():
        ids[(shots.t >= r.t_start).to_numpy() & (shots.t <= r.t_end).to_numpy()] = r.rally_id
    shots["rally_id"] = ids
    shots["idx"] = shots.groupby("rally_id").cumcount().to_numpy() + 1
    return events, conform(shots, "shots"), rallies
