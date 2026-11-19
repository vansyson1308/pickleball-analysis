"""The rally decoder (SPEC 5.6 v2.10, D21b): pickleball rules as a sequence model over the clip's contact candidates.

States: DEAD, FLY(s, k) — the ball in flight after shot k by side s — and BNC(s, k) — it bounced once on side s after shot
k from the other side (k = 1 serve, 2 return, 3 any later shot); live states also carry the time since the rally's last
event. Each candidate is labelled `none`, a hit by its player, or a floor contact on a side (or clearly out). Transitions
are the rules: a rally starts with a serve from DEAD (from behind the baseline, else one broken rule more), the serve and
the return must bounce, shots alternate across the net, a second bounce, a ball out, a ball that does not cross or a ball
not met within `rally.lost_ball_s` ends the rally; dead time is free and emits nothing. A contact the 2-D layer missed is
tolerated at a cost, never created. Costs are log-odds in one unit, `gain` (min_contact_conf against its complement): a
rally start one unit, a broken rule or one piece of evidence half. Evidence: the 2-D type (paddle / floor), the pose (a ball
in the hand), the fitted ball's speed around the candidate (play or handling). Output: the rallies of the MAP path
(Viterbi); inside a rally every candidate typed paddle or floor is an event with its posterior (forward–backward),
and after its last event, while the path is live, a floor contact.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.special import logsumexp

from ..config import Config
from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M
from ..io.tables import conform
from .contacts import critical_value

DEAD, SIDES, SHOTS = 0, (0, 1), (1, 2, 3)  # side 0: the near half (y < net), 1: the far half
FLY = {(s, k): 1 + 3 * s + k - 1 for s in SIDES for k in SHOTS}
BNC = {(s, k): 7 + 3 * s + k - 1 for s in SIDES for k in SHOTS}
N_STATES, OUT = 13, 2  # bounce "side" 2 = outside the court


@dataclass(frozen=True)
class Label:
    kind: str  # none | hit | bounce
    side: int = -1
    player: str | None = None
    serve_ok: bool = True  # a hit: the hitter stands where a server may (behind his baseline)


def live(state: int) -> bool:
    return state != DEAD


def parts(state: int) -> tuple[str, int, int]:
    if state == DEAD:
        return "dead", -1, 0
    family, index = ("fly", state - 1) if state < 7 else ("bnc", state - 7)
    return family, index // 3, index % 3 + 1


def moves(state: int, label: Label, miss: float, start: float) -> list[tuple[int, float, str | None]]:
    """(next state, cost, end reason when the rally ends) for one label from one state; [] = impossible. A rally start
    costs `start` (the background explains dead time for free), a serve from outside the serving area one miss more."""
    family, side, shot = parts(state)
    nxt = min(shot + 1, 3)
    if label.kind == "none":
        return [(state, 0.0, None)]
    if label.kind == "hit":
        s = label.side
        if s not in SIDES:
            return []
        if state == DEAD:
            return [(FLY[(s, 1)], start + (0.0 if label.serve_ok else miss), None)]  # the serve
        if family == "bnc" and side == s:
            return [(FLY[(s, nxt)], 0.0, None)]  # a groundstroke after the bounce on the hitter's side
        if family == "fly" and side != s:  # a volley: allowed from shot 3 on (two-bounce rule)
            return [(FLY[(s, nxt)], 0.0 if shot == 3 else miss, None)]
        return [(FLY[(s, 3)], miss, None)]  # a contact missed in between (a new rally: end, then serve from DEAD)
    s = label.side
    if state == DEAD:
        return []  # dead time emits no floor contact
    if s == OUT:
        return [(DEAD, 0.0, "out" if family == "fly" else "double_bounce")]
    if family == "fly" and side != s:
        return [(BNC[(s, shot)], 0.0, None)]
    if family == "bnc" and side == s:
        return [(DEAD, 0.0, "double_bounce")]
    if family == "fly" and side == s:
        # did not cross (a serve that bounces on the server's side is a fault: rare), or a missed contact over there
        return [(DEAD, start if shot == 1 else 0.0, "net"), (BNC[(s, 3)], miss, None)]
    return [(BNC[(s, 3)], miss, None)]  # bounced on both sides: a contact missed in between


def gain(cfg: Config) -> float:
    """Log-odds of one piece of decisive evidence: min_contact_conf against its complement (19:1 -> 2.94)."""
    return float(np.log(cfg.hits.min_contact_conf / (1 - cfg.hits.min_contact_conf)))


CLOCK = 8  # live states carry the time since the rally's last event, in lost_ball_s / CLOCK steps


def expanded(state: int) -> tuple[int, int]:
    """(rally state, clock step) of an expanded state; 0 is DEAD."""
    return (DEAD, 0) if state == DEAD else (1 + (state - 1) // CLOCK, (state - 1) % CLOCK)


def transitions(labels: list[Label], costs: np.ndarray, gap: float, cfg: Config, miss: float, start: float):
    """Per candidate: log-weight tensor W[prev, label, next] over the expanded states and the end reasons. A live ball
    meets a paddle or the floor within `rally.lost_ball_s` of the rally's last event: past that the rally ends (lost)
    for free and going on costs a broken rule per `lost_ball_s` without an event (a ball unseen that long is rarely in
    play); before it, ending without a reason costs one. Dead time is free."""
    step, size = cfg.rally.lost_ball_s / CLOCK, 1 + (N_STATES - 1) * CLOCK
    weight = np.full((size, len(labels), size), -np.inf)
    reasons: dict[tuple[int, int, int], str] = {}
    for prev in range(size):
        rally, clock = expanded(prev)
        starts = [(DEAD, 0.0, None, 0.0)]
        if live(rally):
            elapsed = (clock + 0.5) * step + gap
            lost = elapsed > cfg.rally.lost_ball_s
            unseen = miss * elapsed / cfg.rally.lost_ball_s if lost else 0.0
            starts = [(rally, unseen, None, elapsed), (DEAD, 0.0 if lost else miss, "lost", 0.0)]
        for mid, c0, why0, elapsed in starts:
            for j, label in enumerate(labels):
                for nxt, c1, why1 in moves(mid, label, miss, start):
                    ticks = 0 if label.kind != "none" else int(min(CLOCK - 1, elapsed / step))
                    index = DEAD if nxt == DEAD else 1 + (nxt - 1) * CLOCK + ticks
                    w = -(c0 + c1 + costs[j])
                    if w > weight[prev, j, index]:
                        weight[prev, j, index] = w
                        reasons[(prev, j, index)] = why1 or why0
    return weight, reasons


def decode(candidates: list[tuple[list[Label], np.ndarray]], times: np.ndarray, cfg: Config, lively=None):
    """MAP label index per candidate (Viterbi), its posterior probability (forward–backward), the state path and the
    end reasons. `candidates[i]` = (labels, emission costs = -log likelihood); `lively` = `liveness` per candidate:
    being dead while the ball moves like play costs one piece of evidence (the fitted speed scale is uncertain:
    F-v2-36, part C; it only keeps play alive, it never removes a rally)."""
    start = gain(cfg)  # a rally start (and a serve fault) against the dead-time background
    miss = start / 2  # a rule broken through an unseen contact: as much as one piece of evidence
    n = len(candidates)
    lively = np.zeros(n, dtype=int) if lively is None else lively
    steps = [
        transitions(labels, costs, float(times[i] - times[i - 1]) if i else np.inf, cfg, miss, start)
        for i, (labels, costs) in enumerate(candidates)
    ]
    for (w, _), sign in zip(steps, lively, strict=True):
        w[:, :, DEAD] -= miss * max(sign, 0)  # play-like ball speed argues against dead time; a slow one vetoes nothing
    size = 1 + (N_STATES - 1) * CLOCK
    start = np.full(size, -np.inf)
    start[DEAD] = 0.0
    alpha, beta = np.zeros((n, size)), np.zeros((n, size))
    prev = start
    for i, (w, _) in enumerate(steps):
        prev = alpha[i] = logsumexp(prev[:, None, None] + w, axis=(0, 1))
    nxt = np.zeros(size)
    for i in range(n - 1, -1, -1):
        beta[i] = nxt
        nxt = logsumexp(steps[i][0] + nxt[None, None, :], axis=(1, 2))
    total = logsumexp(alpha[-1]) if n else 0.0
    posterior = []
    for i, (w, _) in enumerate(steps):
        before = start if i == 0 else alpha[i - 1]
        joint = before[:, None, None] + w + beta[i][None, None, :]
        posterior.append(np.exp(logsumexp(joint, axis=(0, 2)) - total))
    # Viterbi with back-pointers over (state, label)
    score, back = start.copy(), []
    for w, _ in steps:
        cand = score[:, None, None] + w
        flat = cand.reshape(-1, size)
        best = np.argmax(flat, axis=0)
        back.append(best)
        score = flat[best, np.arange(size)]
    state = int(np.argmax(score))
    path, chosen, why = [], [], []
    for i in range(n - 1, -1, -1):
        p, j = divmod(int(back[i][state]), len(candidates[i][0]))
        path.append(state)
        chosen.append(j)
        why.append(steps[i][1].get((p, j, state)))
        state = p
    path, chosen, why = [expanded(s)[0] for s in path[::-1]], chosen[::-1], why[::-1]
    confidence = [float(posterior[i][j]) for i, j in enumerate(chosen)]
    return chosen, confidence, path, why, posterior


def loser(prev: int, label: Label, reason: str | None) -> int | None:
    """The side that lost the point when a rally ends: the shot that went out or into the net, the side bounced twice."""
    family, side, _ = parts(prev)
    return side if reason in ("double_bounce", "out", "net") else None


def rallies_from_path(times: np.ndarray, labels: list[Label], path: list[int], why: list, team_of) -> pd.DataFrame:
    """Rallies from the decoded path: start at the serve contact, end at the rally's last event when the ball is dead."""
    rows, open_rally, prev = [], None, DEAD
    for t, label, state, reason in zip(times, labels, path, why, strict=True):
        serve = label.kind == "hit" and state == FLY[(label.side, 1)] and (prev == DEAD or reason == "lost")
        if open_rally is not None and (serve or state == DEAD):
            lost = None if serve else loser(prev, label, reason)
            if not serve and label.kind != "none":
                open_rally["t_end"] = float(t)
            open_rally.update(end_reason="lost" if serve else reason or "lost")
            open_rally["winner_team"] = None if lost is None else team_of(1 - lost, open_rally["t_end"])
            rows.append(open_rally)
            open_rally = None
        if serve:
            open_rally = dict(t_start=float(t), t_end=float(t), server_id=label.player, receiver_id=None, n_shots=1)
            open_rally["side"] = label.side
        elif open_rally is not None and label.kind != "none":
            open_rally["t_end"] = float(t)
            if label.kind == "hit":
                open_rally["n_shots"] += 1
                if label.side != open_rally["side"] and open_rally["receiver_id"] is None:
                    open_rally["receiver_id"] = label.player
        prev = state
    if open_rally is not None:
        rows.append({**open_rally, "end_reason": "lost", "winner_team": None})
    table = pd.DataFrame(
        rows, columns=["t_start", "t_end", "server_id", "receiver_id", "n_shots", "winner_team", "end_reason"]
    )
    table.insert(0, "rally_id", np.arange(1, len(table) + 1))
    return table


def hit_votes(ev: dict, cfg: Config) -> int:
    """Evidence for a paddle contact in play, in half-units of `gain`: the 2-D break typed paddle (+1), unless the pose
    puts the ball in a hand (-2): at a wrist that does not swing (`pose.in_hand`: distance, wrist speed). The image speed
    of the ball does not vote: a near player's shot runs along the camera axis and looks slow."""
    fl, speed = ev.get("pose_wrist_fl"), ev.get("pose_wrist_speed")
    held = fl is not None and speed is not None and fl <= cfg.pose.in_hand[0] and speed < cfg.pose.in_hand[1]
    return -1 if held else 1


def liveness(ball: pd.DataFrame | None, times: np.ndarray, cfg: Config) -> np.ndarray:
    """Per candidate: +1 when the fitted ball moves like play around it (median 3-D speed of consecutive fitted rows
    within +-`rally.lost_ball_s` >= `rally.rest_speed_mps`), -1 when it is slower (handled, rolling), 0 when unknown.
    Many rows aggregated: robust where one contact's speed is not (the depth is evidence, never a type)."""
    out = np.zeros(len(times), dtype=int)
    fitted = None if ball is None else ball.dropna(subset=["x", "y", "z"]).sort_values("t")
    if fitted is None or len(fitted) < 2:
        return out
    clock, xyz = fitted.t.to_numpy(float), fitted[["x", "y", "z"]].to_numpy(float)
    dt = np.diff(clock)
    speed = np.linalg.norm(np.diff(xyz, axis=0), axis=1) / np.maximum(dt, 1e-9)
    speed[dt > cfg.ball.max_gap_s] = np.nan  # only consecutive fitted rows
    mid, w = (clock[1:] + clock[:-1]) / 2, cfg.rally.lost_ball_s
    for i, t in enumerate(times):
        near = speed[(mid > t - w) & (mid < t + w)]
        near = near[np.isfinite(near)]
        if len(near):
            out[i] = 1 if np.median(near) >= cfg.rally.rest_speed_mps else -1
    return out


def options(row, where: pd.DataFrame, cfg: Config) -> tuple[list[Label], np.ndarray]:
    """The labels of one candidate and their emission costs (-log likelihood ratio against the dead-time background)."""
    ev, none, per = json.loads(row.evidence), Label("none"), gain(cfg) / 2
    if row.kind == "paddle" and (row.frame, row.player_id) in where.index:
        y = float(where.at[(row.frame, row.player_id), "y"])
        side = int(y >= NET_Y_M)
        serve_ok = (y <= cfg.rally.serve_line_m) if side == 0 else (y >= COURT_LENGTH_M - cfg.rally.serve_line_m)
        return [none, Label("hit", side, row.player_id, bool(serve_ok))], np.array([0.0, -per * hit_votes(ev, cfg)])
    x, y = ev.get("ground_m") or (None, None)
    if row.kind == "floor" and x is not None and y is not None:
        # out only when clearly beyond a line (lines are in, an uncertain call scores in: USAP 8.B, 8.D)
        beyond = max(-x, x - COURT_WIDTH_M, -y, y - COURT_LENGTH_M)
        side = OUT if beyond > critical_value(cfg) * (ev.get("ground_sigma_m") or 0.0) else int(y >= NET_Y_M)
        return [none, Label("bounce", side)], np.array([0.0, -per])  # the 2-D break typed floor
    return [none], np.zeros(1)  # hand, none, foreign: never an event


def decode_events(
    contacts, typed: pd.DataFrame, players: pd.DataFrame, cfg: Config, ball: pd.DataFrame | None = None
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
    candidates = [options(r, where, cfg) for r in rows.itertuples()]
    times = rows.t.to_numpy(float)
    chosen, confidence, path, why, posterior = decode(candidates, times, cfg, liveness(ball, times, cfg))
    labels = [c[0][j] for c, j in zip(candidates, chosen, strict=True)]
    frames = np.sort(players.frame.unique())

    def team_of(side: int, t: float) -> str | None:
        """The team on one half at a clock (players' rows of the nearest frame)."""
        frame = frames[np.argmin(np.abs(frames - rows.frame.iloc[np.argmin(np.abs(rows.t - t))]))]
        here = players[(players.frame == frame) & ((players.y >= NET_Y_M) == bool(side))].team.dropna()
        return here.mode().iloc[0] if len(here) else None

    rallies = rallies_from_path(rows.t.to_numpy(float), labels, path, why, team_of)
    # The rules find the rallies; inside one every candidate typed paddle or floor is an event (the 2-D layer misses
    # contacts, so a rule the stream seems to break is no reason to drop one), with its posterior. After the rally's last
    # event, while the path is still live (ending "lost"), only a floor contact: the ball's last bounce, not its handling.
    inside = np.zeros(len(rows), dtype=bool)
    for r in rallies.itertuples():
        inside |= rows.t.between(r.t_start, r.t_end).to_numpy()
    for i, (options_i, _) in enumerate(candidates):
        tail = live(path[i]) and options_i[-1].kind == "bounce"
        if labels[i].kind == "none" and (inside[i] or tail) and len(options_i) > 1:
            labels[i], confidence[i] = options_i[1], float(posterior[i][1])
    keep = [i for i, label in enumerate(labels) if label.kind != "none"]
    clock, kinds = rows.t.to_numpy()[keep], np.array([labels[i].kind for i in keep])
    following = np.r_[rallies.t_start.to_numpy()[1:], np.inf][: len(rallies)]
    for k, (begin, until) in enumerate(zip(rallies.t_start, following, strict=True)):  # a rally ends at its last event
        mine = (clock >= begin) & (clock < until)
        rallies.loc[k, "t_end"] = max(float(rallies.t_end.iloc[k]), float(clock[mine].max()) if mine.any() else 0.0)
        rallies.loc[k, "n_shots"] = int((mine & (kinds == "hit")).sum())
    events = rows.loc[keep].copy()
    events["type"] = [labels[i].kind for i in keep]
    events["player_id"] = [labels[i].player for i in keep]
    events["conf"] = [confidence[i] for i in keep]
    events["event_id"] = np.arange(1, len(events) + 1)
    events["attrs"] = [
        json.dumps(dict(u=r.u, v=r.v, contact_id=int(r.contact_id), evidence=json.loads(r.evidence), state=path[i]))
        for i, r in zip(keep, events.itertuples(), strict=True)
    ]
    return conform(events, "events"), conform(rallies, "rallies")


def decoded(contacts, typed: pd.DataFrame, shots: pd.DataFrame, players: pd.DataFrame, cfg: Config, ball=None):
    """The decoder stage of the pipeline: events, the shots of its hits (rally id, index in the rally) and rallies."""
    events, rallies = decode_events(contacts, typed, players, cfg, ball)
    shots = shots[shots.frame.isin(events.loc[events.type == "hit", "frame"])].sort_values("t").copy()
    shots["shot_id"], ids = np.arange(1, len(shots) + 1), np.zeros(len(shots), dtype=int)
    for r in rallies.itertuples():
        ids[(shots.t >= r.t_start).to_numpy() & (shots.t <= r.t_end).to_numpy()] = r.rally_id
    shots["rally_id"] = ids
    shots["idx"] = shots.groupby("rally_id").cumcount().to_numpy() + 1
    return events, conform(shots, "shots"), rallies
