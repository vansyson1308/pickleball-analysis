"""Offline rally decoder. A setup admits one serve or a supported exchange after an unseen serve.
The live state records flight or bounce, court side, shot number and elapsed time. Viterbi chooses point boundaries
and forward-backward gives the contact probabilities within them. The learned component (`scorer.py`, one model file)
gives a candidate's emission costs, its P(in-play hit / bounce), and the transitions' constants in log-odds."""

from __future__ import annotations

import json
from collections import namedtuple
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
from scipy.special import logsumexp

from ..config import Config
from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M, NVZ_NEAR_Y_M
from ..io.tables import conform
from . import point, scorer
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
    ground_half: int | None = None  # retains which half an out ball landed beyond


def live(state: int) -> bool:
    return state != DEAD


def parts(state: int) -> tuple[str, int, int]:
    if state == DEAD:
        return "dead", -1, 0
    family, index = ("fly", state - 1) if state < 7 else ("bnc", state - 7)
    return family, index // 3, index % 3 + 1


def moves(state: int, label: Label, miss: float, start: float, crossings: int = 2, fault=None):
    """Legal transitions and missed-contact costs, subject to the available time to cross the net. A serve that ends
    its rally (lands out, or bounces on the server's side) costs `fault` (M5 Answer 48; `start` when not given)."""
    fault = start if fault is None else fault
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
        return [(BNC[(s, 1)], start, None)] if label.deep else []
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
        return [(DEAD, fault if family == "fly" and shot == 1 else 0.0, "out" if family == "fly" else "double_bounce")]
    if family == "fly" and side != s:
        return [(BNC[(s, shot)], miss if shot == 1 and not label.deep else 0.0, None)]
    if family == "bnc" and side == s:
        return [(DEAD, 0.0, "double_bounce")]
    if family == "fly" and side == s:
        # did not cross (a serve that bounces on the server's side is a fault: rare), or a missed contact over there
        if shot == 1:
            return [(DEAD, fault, "net")]
        return [(DEAD, 0.0, "net")] + [(BNC[(s, 3)], miss, None)] * (crossings >= 2)
    return [(BNC[(s, 3)], miss, None)] * (crossings >= 1)  # bounced on both sides: a contact missed in between


CLOCK = 8  # live states carry the time since the rally's last event: lost_ball_s / (CLOCK - 1) steps, the last past it
HALF = 1 + (N_STATES - 1) * CLOCK  # the states once while the current setup's serve is unused, once when it is used
# a transition's cost in the learned constants (scorer model): missed contact, rally start, end, a serve's own end (a
# one-shot serve fault: M5 Answer 48)
M, S, E, F = np.eye(4)


# One observation's transitions: flat (prev, label, next) cell, label, log clock share, cost coefficients of (M, S, E, F),
# whether the emission is in play (not none in dead time), end reason; and the MAP clock-rounding cost per prev.
Step = namedtuple("Step", "cell label base coef play why fix")


def expanded(state: int) -> tuple[int, int]:
    # 0 and HALF both represent DEAD, with no elapsed clock.
    state %= HALF
    return (DEAD, 0) if state == DEAD else (1 + (state - 1) // CLOCK, (state - 1) % CLOCK)


def transitions(labels, gap, cfg: Config, fresh=True, zoned=False, after=0, size=2 * HALF, back=False) -> Step:
    """Expanded-state transitions of one observation. A used setup cannot start twice. After the third shot the relaxed
    cue makes ending free. The two adjacent clock steps share probability according to elapsed time; MAP cancels the
    cost of choosing the more likely step."""
    step, out = cfg.rally.lost_ball_s / (CLOCK - 1), []  # dead -> none -> dead is always an entry
    fix = np.zeros(size, dtype=np.float32)
    for prev in range(size):
        rally, clock = expanded(prev)
        used = prev >= HALF and not fresh
        starts = [(DEAD, 0 * M, None, 0.0)]
        relax = after and parts(rally)[2] == 3
        if live(rally) and gap == np.inf:  # nothing is live before a decode's first candidate
            continue
        if live(rally):
            elapsed = clock * step + gap  # the clock, rounded by chance, stands for clock steps
            lost = elapsed > cfg.rally.lost_ball_s
            unseen = M * elapsed / cfg.rally.lost_ball_s if lost else 0 * M
            fault = F * (rally in SERVED)  # a serve is followed by its bounce
            # the players set up the next serve: the rally is over (a start's cost to go on) - unless they come back
            # (`back`) into the formation their serve broke while its serve or return is in play (M5 a4)
            setup = fresh and zoned and not (back and parts(rally)[2] < 3)
            going = (rally, unseen + S * setup + M * relax, None, elapsed)
            starts = [going, (DEAD, fault + E * (not (lost or setup or relax)), "lost", 0.0)]
        for mid, c0, why0, elapsed in starts:
            x = min(CLOCK - 1.0, elapsed / step)
            ticks = [(int(x), 1 - x % 1), (int(x) + 1, x % 1)] if x < CLOCK - 1 else [(CLOCK - 1, 1.0)]
            fix[prev] = -np.log(max(s for _, s in ticks)) if mid != DEAD else fix[prev]
            for j, label in enumerate(labels):
                for nxt, c1, why1 in moves(mid, label, M, S, int(min(elapsed / cfg.rally.cross_s, 2)), F):
                    if relax and live(mid) and nxt == DEAD:
                        c1 = c1 - M  # observing the terminal fault also ends the rally
                    opened = mid == DEAD and nxt != DEAD
                    for tick, share in ticks if nxt != DEAD and label.kind == "none" else [(0, 1.0)]:
                        if (opened and used) or share <= 0:
                            continue
                        index = (DEAD if nxt == DEAD else 1 + (nxt - 1) * CLOCK + tick) + HALF * (
                            used or opened and zoned
                        )
                        play = nxt != DEAD or label.kind != "none"
                        out.append(
                            ((prev * len(labels) + j) * size + index, j, np.log(share), c0 + c1, play, why1 or why0)
                        )
    cell, label, base, coef, play, why = zip(*out, strict=True)
    return Step(np.array(cell), np.array(label), np.array(base), np.array(coef), np.array(play, dtype=bool), why, fix)


def weights(step: Step, theta: np.ndarray, costs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Log weights (prev, label, next) at the learned constants `theta` and the candidate's emission costs (none in dead
    time is the reference: 0 unless forbidden); of several ways into a cell the likeliest counts, the first among equals.
    Also returns the entry that fills each cell, in cell order."""
    size, emit = len(step.fix), costs[step.label]
    value = step.base - step.coef @ theta - np.where(step.play | ~np.isfinite(emit), emit, 0.0)
    order = np.lexsort((-value, step.cell))
    first = order[np.r_[True, step.cell[order][1:] != step.cell[order][:-1]]]
    w = np.full(size * len(costs) * size, -np.inf, dtype=np.float32)
    w[step.cell[first]] = value[first]
    return w.reshape(size, len(costs), size), first


def steps_of(candidates, times: np.ndarray, cfg: Config, groups=None, relaxed=None) -> list[Step]:
    n = len(candidates)
    groups = np.full(n, -1) if groups is None else groups
    size = 2 * HALF if (groups >= 0).any() else HALF
    after = np.r_[False, np.zeros(n - 1, dtype=bool) if relaxed is None else relaxed[:-1]][:n]
    gaps = np.r_[np.inf, np.diff(times)][:n]
    fresh = (np.r_[-2, groups[:-1]][:n] != groups) | (gaps >= cfg.rally.min_dead_s)
    seen = np.maximum.accumulate(np.where(groups >= 0, np.arange(n), -1))  # the last candidate in a formation, up to i
    back = (groups >= 0) & (np.r_[-1, seen[:-1]][:n] >= 0) & (groups[np.r_[0, seen[:-1]][:n].clip(0)] == groups)
    back &= np.r_[-2, groups[:-1]][:n] != groups  # back into it from outside: a formation the serve broke
    return [
        transitions(c[0], gaps[i], cfg, fresh[i], groups[i] >= 0, after[i], size, back[i])
        for i, c in enumerate(candidates)
    ]


def decode(candidates, times: np.ndarray, cfg: Config, theta: np.ndarray, groups=None, relaxed=None):
    # Forward-backward gives label probabilities; Viterbi chooses a single path.
    if not (n := len(candidates)):
        return [], [], [], [], []
    steps = steps_of(candidates, times, cfg, groups, relaxed)
    filled = [weights(s, theta, c[1]) for s, c in zip(steps, candidates, strict=True)]
    size = len(steps[0].fix)
    dead = np.arange(size) % HALF == DEAD
    init = np.where(np.arange(size) == DEAD, 0.0, -np.inf)  # the clip opens in dead time
    alpha, beta, prev, nxt = np.zeros((n, size)), np.zeros((n, size)), init, np.zeros(size)
    for i, (w, _) in enumerate(filled):
        prev = alpha[i] = logsumexp(prev[:, None, None] + w, axis=(0, 1))
    for i in range(n - 1, -1, -1):
        beta[i], nxt = nxt, logsumexp(filled[i][0] + nxt[None, None, :], axis=(1, 2))
    total, before = logsumexp(alpha[-1]), np.vstack([init, alpha[:-1]])
    joint = (before[i][:, None, None] + w + beta[i][None, None, :] for i, (w, _) in enumerate(filled))  # one at a time
    posterior = [np.exp(logsumexp(x, axis=(0, 2)) - total) for x in joint]
    score, back = init.copy(), []  # Viterbi with back-pointers over (state, label)
    for (w, _), s in zip(filled, steps, strict=True):
        flat = score[:, None, None] + w
        flat[:, 0, ~dead] += s.fix[:, None]  # label 0 is `none`: the clock's likelier rounding is free on the MAP path
        flat = flat.reshape(-1, size)
        back.append(np.argmax(flat, axis=0))
        score = flat[back[-1], np.arange(size)]
    state, path, chosen, why = int(np.argmax(score)), [], [], []
    for i in range(n - 1, -1, -1):
        p, j = divmod(int(back[i][state]), len(candidates[i][0]))
        path.append(state)
        chosen.append(j)
        cells, first = steps[i].cell, filled[i][1]
        k = first[min(np.searchsorted(cells[first], (p * len(candidates[i][0]) + j) * size + state), len(first) - 1)]
        why.append(steps[i].why[k] if cells[k] == (p * len(candidates[i][0]) + j) * size + state else None)
        state = p
    path, chosen, why = [expanded(s)[0] for s in path[::-1]], chosen[::-1], why[::-1]
    confidence = [float(posterior[i][j]) for i, j in enumerate(chosen)]
    return chosen, confidence, path, why, posterior


def rallies_from_path(times: np.ndarray, labels: list[Label], path: list[int], why: list, team_of) -> pd.DataFrame:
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


def options(row, where: pd.DataFrame, cfg: Config, begin, cost: np.ndarray) -> tuple[list[Label], np.ndarray]:
    """Candidate labels and emission costs (`scorer.emission_costs`: none in a live rally, hit, bounce; none in dead
    time costs 0). A paddle with a ground point may be a bounce; a floor is never a hit."""
    ev, labels, costs = json.loads(row.evidence), [Label("none")], [cost[0]]
    if row.kind == "paddle" and (row.frame, row.player_id) in where.index:
        y, team = where.at[(row.frame, row.player_id), "y"], where.at[(row.frame, row.player_id), "team"]
        side = int(float(y) >= NET_Y_M)
        deep = abs(float(y) - NET_Y_M) >= point.DEEP  # a server stands deep (his feet are seen inside the far line)
        labels.append(Label("hit", side, row.player_id, deep=deep, start=begin(row.t, team, side, deep)))
        costs.append(cost[1])
    x, y = ev.get("ground_m") or (None, None)
    if (row.kind == "floor" or len(labels) > 1) and x is not None and y is not None:
        # out only when clearly beyond a line (lines are in, an uncertain call scores in: USAP 8.B, 8.D)
        beyond = max(-x, x - COURT_WIDTH_M, -y, y - COURT_LENGTH_M)
        half, deep = int(y >= NET_Y_M), abs(y - NET_Y_M) > NVZ
        side = OUT if beyond > critical_value(cfg) * (ev.get("ground_sigma_m") or 0.0) else half
        labels.append(Label("bounce", side, deep=deep, start=begin(row.t, None, side, False), ground_half=half))
        costs.append(cost[2])
    return labels, np.array(costs, dtype=float)


def point_anchors(candidates, times, owners, zones, chosen, path, why, cfg):
    """Confirm a serve or the first supported return/bounce/exchange in an otherwise unopened point."""
    primary = [ls[1] if len(ls) > 1 and costs[1] < 0 else Label("none") for ls, costs in candidates]
    starts = [
        i for i, j in enumerate(chosen) if j and live(path[i]) and (not i or not live(path[i - 1]) or why[i] == "lost")
    ]
    for i in starts:  # the decoder's own serve is observed whatever its emission: its landing confirms it (M5 a1)
        primary[i] = candidates[i][0][chosen[i]] if path[i] in SERVED else primary[i]
    changes = {}
    for group in np.unique(owners[owners >= 0]):
        observed = [i for i in np.flatnonzero(owners == group) if primary[i].kind != "none"]
        old = next((i for i in starts if owners[i] == group), len(times))
        fallback = None
        for pos, (i, j) in enumerate(zip(observed, observed[1:], strict=False)):
            a, b = primary[i], primary[j]
            if a.side not in SIDES or times[j] - times[i] > cfg.rally.lost_ball_s:
                continue
            setup = max((z for z in zones if z.t0 <= times[i]), key=lambda z: z.t0)
            if times[i] > setup.t1 + cfg.rally.min_dead_s / 2 + cfg.rally.lost_ball_s:
                continue
            k = observed[min(pos + 2, len(observed) - 1)]
            third = primary[k] if k != j and times[k] - times[j] <= cfg.rally.lost_ball_s else Label("none")
            serve = a.start == SERVE or (a.deep and a.kind == "hit" and a.side == setup.side and times[i] <= setup.t1)
            reset = i == 0 or times[i] - times[i - 1] >= cfg.rally.min_dead_s
            return_seen = third.kind == "hit" and b.side == third.side
            landing = b.kind == "bounce" and a.side != b.ground_half and (b.deep or b.side == OUT)
            if serve and landing and (reset or return_seen):
                fallback = i, SERVE
                break
            if i == old and path[i] in SERVED and landing:  # the decoder's own serve crossed and landed: point opened
                break
            if fallback is None and i < old and not (i and live(path[i - 1]) and live(path[i])):
                returned = a.kind == "hit" and b.side in SIDES and a.side != b.side
                landed = a.kind == "bounce" and a.deep and b.kind == "hit" and a.side == b.side
                if a.side != setup.side and (returned or landed):
                    fallback = i, point.UNSEEN
                elif b.side in SIDES and a.side != b.side and third.side == a.side:
                    fallback = i, UNDER_WAY
        if not fallback:
            continue
        i, code = fallback
        if code != SERVE and old < len(times) and path[old] in SERVED:
            continue
        changes[i] = code
        starts = [k for k in starts if owners[k] != group] + [i]
    return sorted(starts), changes


def flight_starts(rallies: pd.DataFrame, times: np.ndarray, zones, ball, cfg: Config) -> pd.Series:
    """Answer 44 (SPEC v2.13): a rally opened without its serve (no server) starts at the ball's first observed flight
    that leads to its first event (observations linked back over gaps <= `hits.link_gap_s`), after the formation of its
    point (the last setup since the previous rally), never before the last contact candidate nor more than
    `rally.lost_ball_s` before. None where it does not move."""
    seen = np.sort(ball.t[ball.source == "det"].to_numpy(float)) if ball is not None else np.zeros(0)
    seen, zones = (seen if len(seen) else np.array([np.inf])), (zones if cfg.rally.points else [])  # drills: no setups
    out, before = [], np.r_[-np.inf, rallies.t_end.to_numpy(float)][: len(rallies)]
    for start, prev, server in zip(rallies.t_start.to_numpy(float), before, rallies.server_id, strict=True):
        formed = max((z.t0 for z in zones if prev <= z.t0 < start), default=None)
        floor = max(
            np.inf if formed is None else formed,
            prev,
            start - cfg.rally.lost_ball_s,
            times[times < start].max(initial=-np.inf),
        )
        i = int(np.searchsorted(seen, start, side="right")) - 1
        linked = i >= 0 and start - seen[i] <= cfg.hits.link_gap_s  # the first event's own flight was seen
        while 0 < i and seen[i] - seen[i - 1] <= cfg.hits.link_gap_s and seen[i - 1] > floor:
            i -= 1
        stay = isinstance(server, str) or formed is None or not linked or not floor < seen[max(i, 0)] < start
        out.append(None if stay else float(seen[i]))
    return pd.Series(out, index=rallies.index, dtype=object)


def prepared(rows: pd.DataFrame, players: pd.DataFrame, cfg: Config, costs: np.ndarray):
    """The decoder's inputs for candidates sorted by time: label options with emission costs, times, setups, setup
    groups and the relaxed cue after each candidate."""
    where = players.set_index(["frame", "player_id"])[["y", "team"]]
    zones, opened = point.setups(players, cfg), point.openings(players, cfg)
    begin = lambda *a: point.start(*a, zones, opened, cfg)  # noqa: E731
    candidates = [options(r, where, cfg, begin, c) for r, c in zip(rows.itertuples(), costs, strict=True)]
    times = rows.t.to_numpy(float)
    return candidates, times, zones, point.groups(times, zones, cfg), point.relaxed(times, players, cfg)


def decode_events(
    contacts, typed: pd.DataFrame, players: pd.DataFrame, cfg: Config, ball: pd.DataFrame | None = None, stream=None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if contacts.empty:
        return conform(None, "events"), conform(None, "rallies")
    rows = contacts.sort_values(["t", "contact_id"]).reset_index(drop=True)
    keys = [json.loads(a)["contact_id"] for a in typed["attrs"]]
    coords = dict(zip(keys, typed[["x", "y", "z"]].to_numpy(), strict=True))
    rows[["x", "y", "z"]] = [coords.get(c, (np.nan,) * 3) for c in rows.contact_id]
    model = scorer.load(cfg)
    candidates, times, zones, groups, relaxed = prepared(
        rows, players, cfg, scorer.emission_costs(model, rows, players, cfg, ball, stream)
    )
    theta = scorer.transition_costs(model)
    chosen, confidence, path, why, posterior = decode(candidates, times, cfg, theta, groups, relaxed)
    owners = point.groups(times, zones, cfg, through_play=True)
    boundaries, changes = point_anchors(candidates, times, owners, zones, chosen, path, why, cfg)
    for i, end in zip(boundaries, [*boundaries[1:], len(rows)], strict=False):
        if i not in changes and end not in changes:
            continue
        block = [([replace(label, start=0) for label in labs], costs.copy()) for labs, costs in candidates[i:end]]
        j = 1 if i in changes else chosen[i]
        block[0][0][j] = replace(block[0][0][j], start=changes.get(i, candidates[i][0][j].start))
        if changes.get(i, SERVE) == SERVE:
            block[0][1][0] = np.inf
        local = decode(block, times[i:end], cfg, theta, relaxed=relaxed[i:end])
        for dest, values in zip((chosen, confidence, path, why, posterior), local, strict=True):
            dest[i:end] = values
        why[i] = "lost"
    for i in boundaries:  # every boundary opens its rally, however the block before it ended
        if i and live(path[i]) and live(path[i - 1]):
            why[i] = "lost"
    prefix = min(boundaries, default=len(rows))
    chosen[:prefix], path[:prefix] = [0] * prefix, [DEAD] * prefix
    labels = [c[0][j] for c, j in zip(candidates, chosen, strict=True)]
    frames = np.sort(players.frame.unique())

    def team_of(side: int, t: float) -> str | None:
        frame = frames[np.argmin(np.abs(frames - rows.frame.iloc[np.argmin(np.abs(rows.t - t))]))]
        here = players[(players.frame == frame) & ((players.y >= NET_Y_M) == bool(side))].team.dropna()
        return here.mode().iloc[0] if len(here) else None

    rallies = rallies_from_path(rows.t.to_numpy(float), labels, path, why, team_of)
    # The rules find the rallies; inside one a candidate typed paddle or floor whose event is more likely than not is an
    # event even off the MAP path (the 2-D layer misses contacts, so a rule the stream seems to break is no reason to drop
    # one). After the rally's last event, while the path is still live, only a bounce: the last one.
    group = np.searchsorted(rallies.t_start, times, side="right")
    inside = times <= np.r_[-np.inf, rallies.t_end][group]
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
    flown = flight_starts(rallies, times, zones, ball, cfg)  # an unseen serve: the ball's first flight (Answer 44)
    rallies["t_start"] = flown.where(flown.notna(), rallies.t_start).astype(float)
    rallies["review_flags"] = [json.dumps(["start_from_flight"] if f is not None else []) for f in flown]
    events = rows.loc[keep].copy()
    for i in keep:  # a paddle candidate retyped a bounce is on the floor at its ground point
        if labels[i].kind == "bounce" and rows.kind.iloc[i] == "paddle":
            events.loc[i, ["x", "y", "z"]] = [*json.loads(rows.evidence.iloc[i])["ground_m"], 0.0]
    events["type"], events["player_id"] = [labels[i].kind for i in keep], [labels[i].player for i in keep]
    events["conf"], events["event_id"] = np.clip(np.asarray(confidence)[keep], 0, 1), np.arange(1, len(events) + 1)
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
