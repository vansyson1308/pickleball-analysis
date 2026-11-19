"""The rally decoder (SPEC 5.6 v2.11, D21b): pickleball rules as a sequence model over the clip's contact candidates.

States: DEAD, FLY(s, k) — the ball in flight after shot k by side s — and BNC(s, k) — it bounced once on side s after shot
k from the other side (k = 1 serve, 2 return, 3 any later shot); every state carries a clock (live: the time since the
rally's last event; dead: since the rally ended). Each candidate is labelled `none`, a hit by its player, or a floor
contact on a side (or clearly out). Transitions are the rules: a rally starts with a serve from DEAD, priced by the serve
formation (players.parquet), or — its serve unseen — at the start and two missed contacts; the serve and the return must
bounce, shots alternate across the net, a second bounce, a ball out, a ball that does not cross or a ball not met within
`rally.lost_ball_s` ends the rally; dead time is free and emits nothing. A contact the 2-D layer missed is tolerated at a
cost, never created. Costs are log-odds in one unit, `gain` (min_contact_conf against its complement): a rally start one
unit, a broken rule or one piece of evidence half. Evidence: the 2-D type (paddle / floor), the pose (a ball in the hand),
the ball's image speed around the candidate in person heights per second (play or handling, depth-free). Output: the
rallies of the MAP path (Viterbi); inside a rally a candidate typed paddle or floor is an event when its posterior
(forward–backward) says more likely than not, and after the rally's last event, while the path is live, a bounce.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.special import logsumexp

from ..config import Config
from ..geometry import CENTER_X_M, COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M, NVZ_NEAR_Y_M
from ..io.tables import conform
from .contacts import critical_value

DEAD, SIDES, SHOTS = 0, (0, 1), (1, 2, 3)  # side 0: the near half (y < net), 1: the far half
FLY = {(s, k): 1 + 3 * s + k - 1 for s in SIDES for k in SHOTS}
BNC = {(s, k): 7 + 3 * s + k - 1 for s in SIDES for k in SHOTS}
N_STATES, OUT = 13, 2  # bounce "side" 2 = outside the court
NVZ = NET_Y_M - NVZ_NEAR_Y_M  # depth of the non-volley zone
DEEP = NVZ + (NET_Y_M - NVZ) / 2  # beyond the middle of a service court: where a receiver waits


@dataclass(frozen=True)
class Label:
    kind: str  # none | hit | bounce
    side: int = -1
    player: str | None = None
    serve: int = 0  # a hit: serve-formation votes (`serve_votes`)
    deep: bool = True  # a bounce: beyond the non-volley zone (a serve must land there)


def live(state: int) -> bool:
    return state != DEAD


def parts(state: int) -> tuple[str, int, int]:
    if state == DEAD:
        return "dead", -1, 0
    family, index = ("fly", state - 1) if state < 7 else ("bnc", state - 7)
    return family, index // 3, index % 3 + 1


def moves(state: int, label: Label, miss: float, start: float, recent: bool = False):
    """(next state, cost, end reason when the rally ends) for one label from one state; [] = impossible. A rally start
    costs `start` (the background explains dead time for free) times 1 - votes / 3 (`serve_votes`: free with the full
    formation, twice as much against it, never a gain over going on); a serve that lands in the non-volley zone
    breaks a rule. Within `rally.min_dead_s` of a decoded end (`recent`) a contact may resume the rally for a rally
    start instead, without a serve: a rally starts with a serve after a dead-ball period (SPEC 5.7), so that end was
    misread. A shot after the return in the full formation (server set behind his line, receiver set deep) is the
    pre-serve phase: one broken rule. A rally first seen after its serve costs the start and the two contacts it missed."""
    family, side, shot = parts(state)
    nxt = min(shot + 1, 3)
    if label.kind == "none":
        return [(state, 0.0, None)]
    if label.kind == "hit":
        s, set_ = label.side, miss * (label.serve >= 3)
        if s not in SIDES:
            return []
        if state == DEAD:  # the serve: free with a full formation
            seen = [(FLY[(s, 1)], start * (1 - label.serve / 3), None), (FLY[(s, 3)], start + 2 * miss + set_, None)]
            return seen + [(FLY[(s, 3)], start + set_, "resume")] * recent
        if family == "bnc" and side == s:
            return [(FLY[(s, nxt)], set_ * (nxt == 3), None)]  # a groundstroke after the bounce on the hitter's side
        if family == "fly" and side != s:  # a volley: allowed from shot 3 on (two-bounce rule)
            return [(FLY[(s, nxt)], set_ * (nxt == 3) if shot == 3 else miss, None)]
        # a contact missed in between (after a serve two: its bounce and the return); a new rally: end, then serve
        return [(FLY[(s, 3)], set_ + miss * (2 if family == "fly" and shot == 1 else 1), None)]
    s = label.side
    if state == DEAD:  # dead time emits no floor contact
        return [(BNC[(s, 3)], start, "resume")] if recent and s in SIDES else []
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
        return [(DEAD, 0.0, "net"), (BNC[(s, 3)], miss, None)]
    return [(BNC[(s, 3)], miss, None)]  # bounced on both sides: a contact missed in between


def gain(cfg: Config) -> float:
    """Log-odds of one piece of decisive evidence: min_contact_conf against its complement (19:1 -> 2.94)."""
    return float(np.log(cfg.hits.min_contact_conf / (1 - cfg.hits.min_contact_conf)))


CLOCK = 8  # every state carries a clock: live, the time since the rally's last event (lost_ball_s / (CLOCK - 1)
#            steps); dead, the time since the rally ended (min_dead_s / CLOCK steps)


def expanded(state: int) -> tuple[int, int]:
    """(rally state, clock step) of an expanded state; states 0 .. CLOCK - 1 are DEAD."""
    return (DEAD, state) if state < CLOCK else (1 + (state - CLOCK) // CLOCK, (state - CLOCK) % CLOCK)


def transitions(labels: list[Label], costs: np.ndarray, gap: float, cfg: Config, miss: float, start: float):
    """Per candidate: log-weight tensor W[prev, label, next] over the expanded states and the end reasons. A live ball
    meets a paddle or the floor within `rally.lost_ball_s` of the rally's last event: past that the rally ends (lost)
    for free and going on costs a broken rule per `lost_ball_s` without an event (a ball unseen that long is rarely in
    play); before it, ending without a reason costs one; a serve not followed by any event is a fault. Dead time is
    free."""
    # live: CLOCK - 1 steps up to lost_ball_s, the last step past it (a ball unseen that long goes on at a cost)
    step, dead_step, size = cfg.rally.lost_ball_s / (CLOCK - 1), cfg.rally.min_dead_s / CLOCK, N_STATES * CLOCK
    weight = np.full((size, len(labels), size), -np.inf)
    reasons: dict[tuple[int, int, int], str] = {}
    for prev in range(size):
        rally, clock = expanded(prev)
        dead = (
            clock + 0.5
        ) * dead_step + gap  # the last step also stands for long dead (the clip's start): never recent
        starts = [(DEAD, 0.0, None, dead, clock < CLOCK - 1 and dead < cfg.rally.min_dead_s)]
        if live(rally):
            elapsed = (clock + 0.5) * step + gap
            lost = elapsed > cfg.rally.lost_ball_s
            unseen = miss * elapsed / cfg.rally.lost_ball_s if lost else 0.0
            fault = start if rally in (FLY[(0, 1)], FLY[(1, 1)]) else 0.0  # a serve is followed by its bounce
            # a lost ball ended its rally lost_ball_s after the last event: the dead clock runs from there
            since = max(0.0, elapsed - cfg.rally.lost_ball_s)
            gone = (
                DEAD,
                fault + (0.0 if lost else miss),
                "lost",
                since,
                clock < CLOCK - 1 and since < cfg.rally.min_dead_s,
            )
            starts = [(rally, unseen, None, elapsed, False), gone]
        for mid, c0, why0, elapsed, recent in starts:
            for j, label in enumerate(labels):
                for nxt, c1, why1 in moves(mid, label, miss, start, recent):
                    if nxt == DEAD:  # the dead clock runs on through dead time; a rally that ends restarts it
                        index = int(min(CLOCK - 1, elapsed / dead_step)) if mid == DEAD and label.kind == "none" else 0
                    else:
                        ticks = 0 if label.kind != "none" else int(min(CLOCK - 1, elapsed / step))
                        index = CLOCK + (nxt - 1) * CLOCK + ticks
                    w = -(c0 + c1 + costs[j])
                    if w > weight[prev, j, index]:
                        weight[prev, j, index] = w
                        reasons[(prev, j, index)] = why1 or why0
    return weight, reasons


def decode(candidates: list[tuple[list[Label], np.ndarray]], times: np.ndarray, cfg: Config, lively=None):
    """MAP label index per candidate (Viterbi), its posterior probability (forward–backward), the state path and the
    end reasons. `candidates[i]` = (labels, emission costs = -log likelihood); `lively` = `liveness` per candidate:
    being dead while the ball moves like play, or live while it moves like handling, costs one piece of evidence."""
    start = gain(cfg)  # a rally start (and a serve fault) against the dead-time background
    miss = start / 2  # a rule broken through an unseen contact: as much as one piece of evidence
    n = len(candidates)
    lively = np.zeros(n, dtype=int) if lively is None else lively
    steps = [
        transitions(labels, costs, float(times[i] - times[i - 1]) if i else np.inf, cfg, miss, start)
        for i, (labels, costs) in enumerate(candidates)
    ]
    for i, ((w, _), sign) in enumerate(zip(steps, lively, strict=True)):
        # evidence of the ball's motion weighs by time, not by how many candidates the 2-D layer made of it
        weight = miss * min(1.0, (times[i] - times[i - 1]) / cfg.rally.lost_ball_s) if i else miss
        w[:, :, :CLOCK] -= weight * max(sign, 0)
        w[:, :, CLOCK:] -= weight * max(-sign, 0)
    size = N_STATES * CLOCK
    start = np.full(size, -np.inf)
    start[CLOCK - 1] = 0.0  # the clip opens in dead time, long dead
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
    """Rallies from the decoded path: start at the serve contact (or the first hit seen), end at the rally's last event
    when the ball is dead."""
    rows, open_rally, prev = [], None, DEAD
    for t, label, state, reason in zip(times, labels, path, why, strict=True):
        # the previous end was misread: the rally goes on (a resume is only `recent` after a decoded end of a rally)
        if reason == "resume" and open_rally is None and rows:
            open_rally = rows.pop()
        serve = label.kind == "hit" and state != DEAD and (prev == DEAD or reason == "lost") and reason != "resume"
        if open_rally is not None and (serve or state == DEAD):
            lost = None if serve else loser(prev, label, reason)
            if not serve and label.kind != "none":
                open_rally["t_end"] = float(t)
            open_rally.update(end_reason="lost" if serve else reason or "lost")
            open_rally["winner_team"] = None if lost is None else team_of(1 - lost, open_rally["t_end"])
            rows.append(open_rally)
            open_rally = None
        if serve:
            server = label.player if state == FLY[(label.side, 1)] else None  # a rally first seen after its serve
            open_rally = dict(t_start=float(t), t_end=float(t), server_id=server, receiver_id=None, n_shots=1)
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
    seen = seen.sort_values("t")
    boxes = {fd.frame: fd.persons for fd in stream}
    clock, uv, frame = seen.t.to_numpy(float), seen[["u", "v"]].to_numpy(float), seen.frame.to_numpy()
    height = np.full(len(seen), np.nan)
    for k, (f, (u, v)) in enumerate(zip(frame, uv, strict=True)):
        people = boxes.get(int(f), [])
        if people:
            near = min(people, key=lambda b: (b.center[0] - u) ** 2 + (b.center[1] - v) ** 2)
            height[k] = max(near.height, MIN_BOX_PX)
    dt = np.diff(clock)
    speed = np.linalg.norm(np.diff(uv, axis=0), axis=1) / np.maximum(dt, 1e-9) / height[1:]
    speed[dt > cfg.ball.max_gap_s] = np.nan  # only consecutive observations
    mid, w = (clock[1:] + clock[:-1]) / 2, cfg.rally.lost_ball_s
    for i, t in enumerate(times):
        near = speed[(mid > t - w) & (mid < t + w)]
        near = near[np.isfinite(near)]
        if len(near):
            slow, fast = cfg.rally.live_hps
            out[i] = 1 if np.median(near) >= fast else -1 if np.median(near) < slow else 0
    return out


def serve_votes(window: pd.DataFrame, pid, cfg: Config) -> int:
    """Serve formation (SPEC 5.6 v2.11) over the window before a paddle contact, +1 / -1 each: the hitter within
    `rally.serve_line_m` of his baseline or behind it; the hitter standing (`technique.stationary_max_speed_mps`); an
    opponent standing deep on the diagonal half (unknown, 0, unless both opponents are tracked). 0 for an unseen hitter."""
    still, own = cfg.technique.stationary_max_speed_mps, window[window.player_id == pid]
    if own.empty:
        return 0
    x, y = float(own.x.iloc[-1]), float(own.y.iloc[-1])
    far = y >= NET_Y_M
    behind = y >= COURT_LENGTH_M - cfg.rally.serve_line_m if far else y <= cfg.rally.serve_line_m
    votes = (1 if behind else -1) + (1 if own.speed.mean() <= still else -1)
    others = [g for _, g in window[window.team != own.team.iloc[-1]].groupby("player_id")]
    ready = any(
        (float(g.x.iloc[-1]) > CENTER_X_M) != (x > CENTER_X_M)
        and abs(float(g.y.iloc[-1]) - NET_Y_M) >= DEEP
        and (float(g.y.iloc[-1]) >= NET_Y_M) != far
        and g.speed.mean() <= still
        for g in others
    )
    return votes + (1 if ready else -1 if len(others) >= 2 else 0)


def options(row, where: pd.DataFrame, cfg: Config, serve) -> tuple[list[Label], np.ndarray]:
    """The labels of one candidate and their emission costs (-log likelihood ratio against the dead-time background);
    `serve(row)` = the serve-formation votes of a paddle candidate's hitter. A paddle candidate may be a bounce at its
    ground point (F-v2-42): the 2-D type is one vote for the hit and one against the bounce, the pose votes on the hit
    (`hit_votes`), the rules decide. A floor candidate is never a hit: it has no fitted contact point and no shot (SPEC
    5.6). Hand, none and foreign candidates are never events."""
    ev, labels, votes = json.loads(row.evidence), [Label("none")], [0]
    if row.kind == "paddle" and (row.frame, row.player_id) in where.index:
        side = int(float(where.at[(row.frame, row.player_id), "y"]) >= NET_Y_M)
        labels.append(Label("hit", side, row.player_id, serve=serve(row)))
        votes.append(hit_votes(ev, cfg))
    x, y = ev.get("ground_m") or (None, None)
    if (row.kind == "floor" or len(labels) > 1) and x is not None and y is not None:
        # out only when clearly beyond a line (lines are in, an uncertain call scores in: USAP 8.B, 8.D)
        beyond = max(-x, x - COURT_WIDTH_M, -y, y - COURT_LENGTH_M)
        side = OUT if beyond > critical_value(cfg) * (ev.get("ground_sigma_m") or 0.0) else int(y >= NET_Y_M)
        labels.append(Label("bounce", side, deep=abs(y - NET_Y_M) > NVZ))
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
    ordered = players.sort_values("t", kind="stable").reset_index(drop=True)
    clock = ordered.t.to_numpy(float)

    def serve(row) -> int:  # the formation is set over the second half of the dead-ball period before the serve
        since = row.t - cfg.rally.min_dead_s / 2
        window = ordered.iloc[np.searchsorted(clock, since) : np.searchsorted(clock, row.t, side="right")]
        return serve_votes(window, row.player_id, cfg)

    candidates = [options(r, where, cfg, serve) for r in rows.itertuples()]
    times = rows.t.to_numpy(float)
    chosen, confidence, path, why, posterior = decode(candidates, times, cfg, liveness(ball, stream, times, cfg))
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
    events["type"] = [labels[i].kind for i in keep]
    events["player_id"] = [labels[i].player for i in keep]
    events["conf"] = [confidence[i] for i in keep]
    events["event_id"] = np.arange(1, len(events) + 1)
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
