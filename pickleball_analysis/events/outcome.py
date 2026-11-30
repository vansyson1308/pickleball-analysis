"""The point's outcome and the score (SPEC 5.7; ACCEPTANCE M4 round 1 B). After the rally decoder, from the events and
the court geometry: each shot gets its index, volley flag and outcome, each rally its end reason and winning team, the
match its score with the serve rotation and parity flags.

- Index: the rally's hits in order, one more for an opponent's contact missed in between (the same half hits twice);
  the first hit keeps the decoder's shot number (1: the serve was seen, 2: the return after an unseen serve).
- Volley: the ball came in one fitted flight (`speed_in_mps` in the contact's evidence) with no bounce in the court on
  the hitter's half since the previous hit and no floor candidate there either. Without the fitted flight, or with a
  floor candidate the decoder did not keep, it is doubt, and doubt is never a fault (RULES_DIGEST §5): `unknown`.
- Faults, each of which ends the rally for the hitter's team: the serve's first bounce clearly outside the diagonal
  service court beyond the NVZ line (USAP 4.A, 8.B; the half is not judged for a server within `rally.serve_line_m`
  of the centre line); the return or the third shot volleyed (two-bounce rule, 10.A); a later volley with one of
  the hitter's pose ankles more than `rules.nvz_clear_margin_m` inside the NVZ within `rules.nvz_momentum_s` of
  contact (11.A, SPEC 5.7; without both ankles seen in that window the shot is `unknown`) - within
  that margin of the line, or when a shot's bounce cannot be told and the feet are in the NVZ, the shot is `unknown`
  and play goes on. A fault after which the hitter's team hits again in the rally was none (play went on).
- Otherwise the ball's last events end the rally: the first bounce after the last hit clearly out (lines are in, an
  uncertain call scores in and is flagged: 8.B, 8.D) or on the hitter's own half (net) loses it for the last hitter;
  two bounces on the far half win it; one bounce in and nothing after wins it too (end reason unknown). With no
  decoded bounce after the last hit, the ball's next floor point (M5 round 3, F-v2-63; `next_floor`) is a floor
  candidate that is the first candidate after the hit, within `rally.lost_ball_s` (a bounce: its ground point through
  the homography, z = 0); it is read as a decoded bounce would be (out, net on the hitter's own half, a serve's fault,
  or in) - except a far-half point read in after a near-side hit: a ball meeting the net shows just past it from a
  camera behind the near baseline, so that one could be a net ball (out and net lose for the hitter either way).
  With neither, the ray bound (SPEC v2.15, M5 Answer 52; `ray_out`): the ball is above the floor and in front of the
  camera, so it lies between the camera's foot and its ray's floor point. A far-half player's ball whose flight is last
  seen (before any contact candidate) bounded on the near half and wholly outside the lines, beyond the floor point's
  uncertainty, crossed the net and cannot land in: `out` for him. Only a bound: no landing, depth, speed or type.
- Winner and score (ACCEPTANCE M4 round 2 B, Answer 34): `ScoreEngine` per game; a point needs a serve, and the next
  serve shows who won it (side out: the same server again is a point, the partner is server 2, the other team a side
  out; rally scoring: the winner serves). The first of the rally's ends the next serve does not contradict is taken
  (a fault the next serve contradicts was none). When it contradicts them all, the winner it shows decides. When it
  contradicts both winners and both serves were seen, one point with no decoded rally is inferred if exactly one fits
  the next serve's team and server (a rally row `inferred`, end reason `unknown`) and someone set up for it: a
  formation after this rally's end and before the next serve's own (M5 round 3, F-v2-62: one formation is one serve;
  of either team, as the engine's server number may have drifted - Question 54). Otherwise the sequence cannot settle
  it: `score_mismatch`, no guess - no point is inferred, and the first end the ball shows stands (one bounce in and
  nothing after is one; a shot's `unknown` never makes one), else no winner. No point is inferred after a serve out of
  step, whose server number the engine assumed.
  `unknown` never decides a winner, and court positions never infer a point: the server's identity comes from seen
  serves, or after an unseen serve from the serve formation (Answer 37 b, flagged `server_from_position`; it decides a
  winner, so the score that follows may differ, but no point is inferred from it), and positions set `parity_ok`. Every inference is flagged `score_mismatch`. The first server
  is the given one when a roster names the teams, else the first serve's team (DECISIONS D7); a later game's first
  server is the first serve seen in it, else the team that did not serve first in the game before (21.F).
- Identity doubt (M5 Answer 45; identity stays frozen): where a seen serve's team's two players came within
  `rules.identity_doubt_m` of each other since that team's last seen serve, the server read from it is in doubt (flagged
  `identity_doubt`): where the sequence infers no missed point, it overrules no decoded fault (two-bounce, kitchen,
  out, net: the sequence reads its team only there). Parity reads every team (Answer 47).
- Landing (SPEC v2.14, K1 / K2 depth): a shot whose fit gives no landing lands at its first decoded bounce on the
  other half before the next hit (the bounce's floor point through the homography), flagged `landing_from_bounce`.
- Parity (5.B.3): each team's starting server, the player most often where the score's parity puts him, stands in the
  right court at an even team score. A team's court is read from its player in the rally - the server's own position,
  the receiver as the player who returns (stacked partners stand anywhere) - and a rally where a team stands otherwise
  is `parity_ok` false and flagged `score_mismatch`.
"""

from __future__ import annotations

import copy
import json

import numpy as np
import pandas as pd

from ..config import Config
from ..geometry import CENTER_X_M, COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M, NVZ_DEPTH_M
from ..io.tables import conform
from ..track.candidates import ground_covariances
from .contacts import critical_value
from .point import setups as point_setups
from .score import TEAMS, ScoreEngine, other_team, parity_side

COLUMNS = ["t", "frame", "kind", "half", "team", "player", "shot", "out", "x", "y", "sigma", "uncertain", "arrived"]
TERMINAL = {"out": "error_out", "net": "error_net", "double_bounce": "winner", "service_fault": "error_out"}
MISMATCH = "score_mismatch"
FAULT_ENDS = ("fault_two_bounce", "fault_nvz", "out", "net", "service_fault")  # an identity in doubt overrules none


def _beyond(x: float, y: float) -> float:
    return max(-x, x - COURT_WIDTH_M, -y, y - COURT_LENGTH_M)


def _at(players: pd.DataFrame, t: float) -> pd.DataFrame:
    """The players' rows at the tracked frame nearest to time t."""
    times = np.sort(players.t.unique())
    return players[players.t == times[np.argmin(np.abs(times - t))]] if len(times) else players


def _bounce(t: float, frame: int, ev: dict, critical: float) -> tuple:
    """A bounce's row (`COLUMNS`) from its evidence: the ground point, its clear out call and whether it is uncertain."""
    x, y = ev.get("ground_m") or (np.nan, np.nan)
    x, y, sigma = float(x if x is not None else np.nan), float(y if y is not None else np.nan), ev.get("ground_sigma_m")
    sigma = float(sigma or 0.0)
    beyond = _beyond(x, y) if np.isfinite(x) and np.isfinite(y) else -np.inf
    half = int(y >= NET_Y_M) if np.isfinite(y) else -1
    return (t, frame, "bounce", half, None, None, 0, beyond > critical * sigma, x, y, sigma,
            0 < beyond <= critical * sigma, False)  # fmt: skip


def seen(events: pd.DataFrame, players: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """The decoded hits and bounces in time order with their half (0 near, 1 far), the hitter's team, the decoder's shot
    number (from its state), whether a fitted flight came into the contact, and a bounce's ground point with its clear
    out call and whether it is uncertain (beyond a line by less than its uncertainty: in)."""
    rows, critical = [], critical_value(cfg)
    where = players.set_index(["frame", "player_id"])[["y", "team"]]
    for e in events[events.type.isin(["hit", "bounce"])].sort_values("t").itertuples():
        attrs = json.loads(e.attrs)
        ev = attrs.get("evidence", {})
        if e.type == "hit":
            y, team = where.loc[(e.frame, e.player_id)] if (e.frame, e.player_id) in where.index else (np.nan, None)
            state = attrs.get("state", 0)
            shot = (state - 1) % 3 + 1 if 0 < state < 7 else 3  # rally_decode.FLY: 1 + 3 * side + shot - 1
            arrived = ev.get("speed_in_mps") is not None
            rows.append((e.t, e.frame, "hit", int(y >= NET_Y_M), team, e.player_id, shot, False, np.nan, np.nan, 0.0,
                         False, arrived))  # fmt: skip
            continue
        rows.append(_bounce(e.t, e.frame, ev, critical))
    return pd.DataFrame(rows, columns=COLUMNS)


def next_floor(contacts: pd.DataFrame, after: float, until: float, half: int, cfg: Config) -> dict | None:
    """The ball's next floor point after a rally's last hit at `after` (by a player on `half`) when no decoded bounce
    follows it: the first candidate after it, before `until` and within `rally.lost_ball_s`, if a floor one with a
    ground point (a bounce row, `COLUMNS`); None otherwise, and for a far-half point read in after a near-side hit."""
    later = contacts[(contacts.t > after) & (contacts.t < min(until, after + cfg.rally.lost_ball_s))]
    first = later.sort_values("t").head(1)
    if first.empty or first.kind.iloc[0] != "floor":
        return None
    row = dict(zip(COLUMNS, _bounce(float(first.t.iloc[0]), int(first.frame.iloc[0]),
                                    json.loads(first.evidence.iloc[0]), critical_value(cfg)), strict=True))  # fmt: skip
    seen_over_net = half == 0 and row["half"] == 1 and not row["out"]  # a ball at the net shows there too
    return dict(row, candidate=True) if row["half"] >= 0 and not seen_over_net else None  # not a decoded event


def _outside(a: np.ndarray, b: np.ndarray, m: float) -> bool:
    """The segment a -> b misses the court grown by m on every side (Liang-Barsky clipping)."""
    d, t0, t1 = b - a, 0.0, 1.0
    for p, q in (
        (-d[0], a[0] + m),
        (d[0], COURT_WIDTH_M + m - a[0]),
        (-d[1], a[1] + m),
        (d[1], COURT_LENGTH_M + m - a[1]),
    ):
        if p == 0 and q < 0:  # parallel to this edge and beyond it
            return True
        t0, t1 = (max(t0, q / p), t1) if p < 0 else (t0, min(t1, q / p)) if p > 0 else (t0, t1)
        if t0 > t1:
            return True
    return False


def ray_out(ball: pd.DataFrame | None, camera, marks: np.ndarray, last: dict, until: float, cfg: Config) -> bool:
    """The ray bound's `out` (module docstring) after a far-half hit `last`: its flight's last detection (linked within
    `hits.link_gap_s`, before `until`, `rally.lost_ball_s` and the next contact candidate `marks`) bounded outside."""
    cam = camera(int(last["frame"])) if camera is not None and ball is not None and last["half"] == 1 else None
    stop = min(until, last["t"] + cfg.rally.lost_ball_s, marks[marks > last["t"]].min(initial=np.inf))
    w = ball[(ball.t > last["t"]) & (ball.t < stop)] if cam else ball.iloc[:0] if ball is not None else None
    linked = np.diff(np.r_[last["t"], w.t.to_numpy(float)]) <= cfg.hits.link_gap_s if w is not None else []
    if w is None or not len(w) or not linked[0]:
        return False
    uv = w[["u", "v"]].to_numpy(float)[len(w) - 1 if linked.all() else int(np.argmin(linked)) - 1][None]
    floor = cam.image_to_ground(uv)[0]  # NaN where the ray does not meet the floor ahead: no bound
    cov = ground_covariances(cam, uv, cfg.hits.noise_diag * np.hypot(*cam.image_size), cfg.players.meas_sigma_min_m)
    margin = critical_value(cfg) * float(np.sqrt(np.linalg.eigvalsh(cov[0]).max()))
    near = np.isfinite(floor).all() and floor[1] < NET_Y_M  # the bound on the near half: the ball crossed the net
    return bool(near and _outside(cam.center[:2], floor, margin))


def _floors(contacts: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Times and halves of the floor candidates (decoded or not)."""
    floor = contacts[contacts.kind == "floor"]
    y = np.array([(json.loads(e).get("ground_m") or [np.nan, np.nan])[1] for e in floor.evidence], dtype=float)
    return floor.t.to_numpy(float), np.where(np.isfinite(y), (y >= NET_Y_M).astype(int), -1)


ANKLES = (15, 16)  # COCO-17 left and right ankle


def ankles(pose: pd.DataFrame | None, ground, cfg: Config) -> pd.DataFrame:
    """Per (frame, player) where pose sees both ankles (confidence >= `pose.kp_conf`): how far (m) the deeper one stands
    inside the NVZ (< 0: outside), the ankles taken to the ground through the frame's camera (`ground(frame, uv)`: the
    ground point under an ankle, its ray met at `pose.ankle_height_m`, not at the floor)."""
    rows = []
    for r in pose.itertuples() if pose is not None and ground is not None else []:
        kp = np.reshape(np.asarray(r.kp, dtype=float), (-1, 3))
        if len(kp) <= max(ANKLES) or (kp[list(ANKLES), 2] < cfg.pose.kp_conf).any():
            continue
        xy = ground(int(r.frame), kp[list(ANKLES), :2])
        if xy is not None and np.isfinite(xy).all():
            rows.append((int(r.frame), r.player_id, float(NVZ_DEPTH_M - np.abs(np.asarray(xy)[:, 1] - NET_Y_M).min())))
    return pd.DataFrame(rows, columns=["frame", "player_id", "inside"])


def _nvz_inside(feet: pd.DataFrame, player, frame: int, fps: float, cfg: Config) -> tuple[float | None, float]:
    """How far (m) the hitter's ankles come inside the NVZ from contact for `rules.nvz_momentum_s` (None unseen), and
    the share of that window's frames that see both ankles (Answer 38: one seen inside calls the fault)."""
    n = round(cfg.rules.nvz_momentum_s * fps)
    mine = feet[(feet.player_id == player) & feet.frame.between(frame, frame + n)]
    return (float(mine.inside.max()) if len(mine) else None), mine.frame.nunique() / (n + 1)


def _serve_out(bounce: dict, server_x: float, cfg: Config) -> bool:
    """The serve's first bounce clearly outside the diagonal service court beyond the NVZ line (its line is out); the
    half is not judged when the server stands within the line tolerance of the centre line."""
    if not np.isfinite(bounce["x"]):
        return False
    judged = np.isfinite(server_x) and abs(server_x - CENTER_X_M) > cfg.rally.serve_line_m
    wrong_half = (
        (CENTER_X_M - bounce["x"] if server_x < CENTER_X_M else bounce["x"] - CENTER_X_M) if judged else -np.inf
    )
    short = NVZ_DEPTH_M - abs(bounce["y"] - NET_Y_M)
    return max(wrong_half, short, _beyond(bounce["x"], bounce["y"])) > critical_value(cfg) * bounce["sigma"]


def _hit(e: dict, prev: dict | None, floors) -> dict:
    """A hit with its index and volley flag (True, False, or None: unknown) after the previous hit of the rally."""
    if prev is None:
        return dict(e, idx=e["shot"], volley=None, outcome="in_play", after=[])
    landed = any(b["half"] == e["half"] and not b["out"] for b in prev["after"])
    doubt = ((floors[0] > prev["t"]) & (floors[0] < e["t"]) & (floors[1] == e["half"])).any()
    missed = e["half"] == prev["half"]  # an opponent's contact missed in between: how the ball came is unknown
    volley = None if missed or (not landed and (doubt or not e["arrived"])) else not landed
    k = prev["idx"] + 1 + missed
    unsure = not missed and volley is None and k in (2, 3)  # a two-bounce fault cannot be told
    return dict(e, idx=k, volley=volley, outcome="unknown" if unsure else "in_play", after=[])


def play(seq: pd.DataFrame, floors, feet: pd.DataFrame, fps: float, server_x: float, cfg: Config, floor=None,
         out: bool = False):  # fmt: skip
    """One rally's hits (index, volley flag, outcome) and its possible ends in order: (winner, reason, hit position);
    `floor`: the ball's next floor point after the last hit (`next_floor`), its first bounce when none was decoded;
    `out`: the ray bound's out after the last hit (`ray_out`), when nothing follows it."""
    hits: list[dict] = []
    for e in seq.to_dict("records"):
        if e["kind"] == "bounce":
            if hits:
                hits[-1]["after"].append(e)
            continue
        hits.append(_hit(e, hits[-1] if hits else None, floors))
    if hits and not hits[-1]["after"] and floor is not None:
        hits[-1]["after"].append(floor)
    ends, margin = [], cfg.rules.nvz_clear_margin_m
    for pos, h in enumerate(hits):
        if h["team"] not in TEAMS:
            continue
        on = any(later["team"] == h["team"] for later in hits[pos + 1 :])  # his team plays on: no fault ended it
        if h["idx"] == 1 and h["after"] and _serve_out(h["after"][0], server_x, cfg) and not on:
            ends.append((other_team(h["team"]), "service_fault", pos))
        if h["volley"] and h["idx"] in (2, 3):
            h["outcome"] = "fault_two_bounce"
        elif h["volley"] is not False and h["idx"] > 3:  # a volley, or a shot whose bounce cannot be told
            inside, h["nvz_seen_frac"] = _nvz_inside(feet, h["player"], h["frame"], fps, cfg)
            fault = h["volley"] and inside is not None and inside > margin
            h["outcome"] = "fault_nvz" if fault else "in_play" if inside is not None and inside < -margin else "unknown"
        if h["outcome"].startswith("fault") and not on:
            ends.append((other_team(h["team"]), h["outcome"], pos))
    if hits and hits[-1]["team"] in TEAMS and hits[-1]["after"]:
        last, after = hits[-1], hits[-1]["after"]
        first, again = after[0], any(b["half"] == after[0]["half"] and not b["out"] for b in after[1:])
        if first["out"] or first["half"] == last["half"]:
            ends.append((other_team(last["team"]), "out" if first["out"] else "net", len(hits) - 1))
        else:
            ends.append((last["team"], "double_bounce" if again else "unknown", len(hits) - 1))
    elif hits and hits[-1]["team"] in TEAMS and out:
        ends.append((other_team(hits[-1]["team"]), "out", len(hits) - 1))
    return hits, ends


def _court(row) -> str:
    """The court a player stands in, as his team faces the net."""
    right = row.x < CENTER_X_M if row.y >= NET_Y_M else row.x > CENTER_X_M
    return "right" if right else "left"


def courts(players: pd.DataFrame, t: float, known: dict | None = None) -> dict:
    """team -> (its player in the right court, its players) at time t. A team's court is read from its known player
    (team -> (player, court)) when given, else from the player further right."""
    out = {}
    for team, rows in _at(players, t).groupby("team"):
        ids = sorted(rows.player_id)
        player, court = (known or {}).get(team, (None, None))
        if player in ids and len(ids) == 2:
            out[team] = (player if court == "right" else next(p for p in ids if p != player), ids)
            continue
        rightness = np.where(rows.y >= NET_Y_M, CENTER_X_M - rows.x, rows.x - CENTER_X_M)
        out[team] = (rows.player_id.iloc[int(np.argmax(rightness))], ids)
    return out


def formation_server(players: pd.DataFrame, setups: list, team: str, t: float, cfg: Config):
    """Answer 37 (b): the serving team's one player behind its baseline in the team's last setup before t (the rally's
    first contact), his partner in front of it by at least `rally.serve_line_m` (the line tolerance: no foot-point
    noise names the partner). None where the formation cannot tell (both or neither behind). Positions only."""
    setup = next((s for s in reversed(setups) if s.team == team and s.t0 < t), None)
    if setup is None:
        return None
    here = players[(players.team == team) & players.t.between(setup.t0, min(setup.t1, t))]
    back = here.groupby("player_id").y.median()  # metres behind the baseline (> 0 behind it)
    back = -back if setup.side == 0 else back - COURT_LENGTH_M
    behind, front = back[back >= 0], back[back <= -cfg.rally.serve_line_m]
    return behind.index[0] if len(back) == 2 and len(behind) == 1 and len(front) == 1 else None


def serves(rallies: pd.DataFrame, plays: list, players: pd.DataFrame, setups: list, cfg: Config) -> list[tuple]:
    """Per rally (serving team, server, the teams' known courts, how the server is known): the seen serve's hitter
    in his own court and the returner in the same court name (the diagonal); after an unseen serve the returner's
    opponents, the server named from their serve formation (`position`) or unknown. A server named from positions
    decides a winner; no point is inferred from him (Answer 37 b), and he does not enter the courts parity reads."""
    out = []
    for r, (hits, _) in zip(rallies.itertuples(), plays, strict=True):
        first = hits[0] if hits else None
        if first is None or first["team"] not in TEAMS or first["idx"] > 2:
            out.append((None, None, {}, None))
            continue
        here = _at(players, r.t_start).set_index("player_id")
        if first["idx"] == 1:
            court = _court(here.loc[first["player"]]) if first["player"] in here.index else None
            ret = next((h for h in hits[1:2] if h["idx"] == 2 and h["team"] == other_team(first["team"])), None)
            known = {first["team"]: (first["player"], court)} if court else {}
            if ret is not None and court:
                known[ret["team"]] = (ret["player"], court)
            out.append((first["team"], first["player"], known, "seen"))
            continue
        court = _court(here.loc[first["player"]]) if first["player"] in here.index else None
        team = other_team(first["team"])
        named = formation_server(players, setups, team, first["t"], cfg)
        out.append((team, named, {first["team"]: (first["player"], court)} if court else {}, named and "position"))
    return out


def doubts(rallies: pd.DataFrame, seen_serves: list, players: pd.DataFrame, cfg: Config) -> list[bool]:
    """Per rally: its seen serve's server read is in doubt (Answer 45): his team's two players came within
    `rules.identity_doubt_m` of each other between that team's last seen serve and this one."""
    out, last = [], {}
    for r, (team, server, _, how) in zip(rallies.itertuples(), seen_serves, strict=True):
        since, here = last.get(team, np.inf), how == "seen" and server is not None
        mine = players[(players.team == team) & players.t.between(since, r.t_start)]  # empty before its first serve
        g = mine[mine.groupby("frame").frame.transform("size") == 2].groupby("frame")
        near = np.hypot(g.x.max() - g.x.min(), g.y.max() - g.y.min()) < cfg.rules.identity_doubt_m
        out.append(here and bool(near.any()))
        last[team] = r.t_start if here else since
    return out


def _path(engine: ScoreEngine, winners) -> tuple[ScoreEngine, bool | None]:
    """The engine after these rallies' winners, and whether the same player serves then (False: his partner; None:
    the serve left his team on the way, so his identity tells nothing)."""
    sim, same = copy.deepcopy(engine), True
    for w in winners:
        team, number = sim.serving_team, sim.server_number
        sim.rally(w)
        same = None if same is None or sim.serving_team != team else same and sim.server_number == number
    return sim, same


def _fits(sim: ScoreEngine, same, server, nxt) -> int:
    """2 the next serve's team and server, 1 its team (the server unknown), -1 a contradiction."""
    if sim.serving_team != nxt[0]:
        return -1
    return 1 if same is None or None in (server, nxt[1]) else 2 if (nxt[1] == server) == same else -1


def _agreement(engine: ScoreEngine, winner: str, server, nxt) -> int:
    """How well the next serve agrees with this winner: 2 team and server, 1 team, 0 cannot tell, -1 contradicts."""
    if nxt is None or nxt[0] is None:
        return 0
    sim, same = _path(engine, [winner])
    return 0 if sim.game_over else _fits(sim, same, server, nxt)


def _choose(ends: list, rate: dict) -> tuple[tuple | None, str | None]:
    """The rally's end: the first the next serve does not contradict, else the winner the next serve shows; when it
    contradicts both winners it shows none, and the first end the ball shows stands, flagged."""
    chosen = next((end for end in ends if rate[end[0]] >= 0), None)
    if chosen is not None:
        return chosen, None if chosen == ends[0] else "end contradicted by the next serve"
    agree = [w for w in TEAMS if rate[w] >= 0]
    best = max(agree, key=lambda w: rate[w], default=None)
    if best is not None and (len(agree) == 1 or rate[best] > min(rate[w] for w in agree)):
        return (best, "unknown", None), "winner from the next serve"
    if ends and not agree:  # the ball's own end: a shot's `unknown` (kitchen) never makes one
        return ends[0], "the next serve contradicts both winners: the sequence cannot settle it"
    return None, "no winner"


def formations(setups: list, cfg: Config) -> list[tuple]:
    """(t0, t1, team) of each formation: one team's setups on one side less than `rally.min_dead_s` apart are one (a
    formation broken for a moment; like `point.groups`' merge, though across another team's setup and per team)."""
    out: list[list] = []
    for s in sorted(setups, key=lambda s: s.t0):
        same = [f for f in out if f[2:] == [s.team, s.side] and s.t0 - f[1] < cfg.rally.min_dead_s]
        if same:
            same[-1][1] = max(same[-1][1], s.t1)
        else:
            out.append([s.t0, s.t1, s.team, s.side])
    return [tuple(f[:3]) for f in out]


def formed(forms: list, after: float, serve: float, nxt_team) -> set:
    """The teams that set up after `after` (a rally's end) and before the next serve's own formation (the last of its
    team, `nxt_team`, begun before the serve at `serve`): the teams that may have served a point missed in between."""
    own = max((t0 for t0, _, team in forms if team == nxt_team and t0 < serve), default=serve)
    return {team for t0, t1, team in forms if t0 >= after and t1 <= own}


def _missed(engine: ScoreEngine, ends: list, server, nxt, formations: set) -> tuple[str, str] | None:
    """When no outcome of this rally alone reaches the next serve and both serves were seen (each server named): (this
    rally's winner, the one missed point's winner) if exactly one pair reaches its team and server (the same player or
    his partner) - this rally's winner the first end's the ball shows, when there is one - and a team set up for it
    (`formations` not empty: a condition, never a choice between fits). An unseen serve, or
    one out of step (its server number assumed), leaves the engine's state to earlier choices, so the serves alone
    cannot require a point there."""
    if nxt is None or None in (nxt[0], nxt[1], server):
        return None
    fits = []
    for w1 in [ends[0][0]] if ends else list(TEAMS):
        for w2 in TEAMS:
            once, _ = _path(engine, [w1])
            twice, same = _path(engine, [w1, w2])
            if not (once.game_over or twice.game_over) and _fits(twice, same, server, nxt) > 0:
                fits.append((w1, w2))
    return fits[0] if len(fits) == 1 and formations else None  # a formation for it (Question 54: either team)


def _resync(engine: ScoreEngine, team: str) -> None:
    """Follow a serve the engine did not expect (a rally not seen): that team serves, server 1 (5.B.2)."""
    engine.serving_team, engine.server_number = team, 1
    engine.server_role = "starting" if engine.score[team] % 2 == 0 else "partner"


def score(rallies: pd.DataFrame, plays: list, players: pd.DataFrame, meta, cfg: Config):
    """Per rally: the chosen end (winner, reason, hit position), calls before and after, team scores, notes; the games;
    the serves."""
    setups = point_setups(players, cfg)
    seen_serves, forms = serves(rallies, plays, players, setups, cfg), formations(setups, cfg)
    doubt = doubts(rallies, seen_serves, players, cfg)
    by_serve = [s[1] if s[3] == "seen" else None for s in seen_serves]  # only a seen serve may require a point
    given = meta.first_server_team if meta.roster is not None else None  # names are the product's own without a roster
    first = given or next((s[0] for s in seen_serves if s[0] is not None), None) or "A"
    rules = dict(mode=meta.mode, scoring=meta.scoring or cfg.score.scoring, game_to=meta.game_to or cfg.score.game_to,
                 win_by=cfg.score.win_by)  # fmt: skip
    engine, games, rows = ScoreEngine(first_server_team=first, **rules), [dict(first_server_team=first, rallies=[])], []
    for i, ((_, ends), r) in enumerate(zip(plays, rallies.itertuples(), strict=True)):
        notes, resynced = [], seen_serves[i][0] not in (None, engine.serving_team)
        if resynced:
            _resync(engine, seen_serves[i][0])
            notes.append("serve out of step: the sequence cannot settle it")
        nxt = seen_serves[i + 1][:2] if i + 1 < len(seen_serves) else None
        rate = {w: _agreement(engine, w, seen_serves[i][1], nxt) for w in TEAMS}
        seen_next = (nxt[0], by_serve[i + 1]) if nxt is not None else None
        missed = None
        if max(rate.values()) < 0 and not resynced and nxt is not None:
            at = plays[i + 1][0][0]["t"] if plays[i + 1][0] else rallies.t_start.iloc[i + 1]  # the next serve
            missed = _missed(engine, ends, by_serve[i], seen_next, formed(forms, r.t_end, at, nxt[0]))
        if missed is None and nxt is not None and doubt[i + 1] and ends and ends[0][1] in FAULT_ENDS:  # Answer 45
            rate = {w: _agreement(engine, w, seen_serves[i][1], (nxt[0], None)) for w in TEAMS}
        chosen, note = _choose(ends, rate) if missed is None else (next((e for e in ends if e[0] == missed[0]),
                                                                        (missed[0], "unknown", None)), None)  # fmt: skip
        notes += [note] if note else []
        before, team_scores = engine.call(), dict(engine.score)
        if chosen is not None:
            engine.rally(chosen[0])
        rows.append(dict(rally_id=int(r.rally_id), before=before, after=engine.call(), end=chosen, notes=notes,
                         scores=team_scores, game=len(games) - 1))  # fmt: skip
        if missed is not None and not engine.game_over:  # the point the serves require: inferred, no decoded rally
            before, team_scores = engine.call(), dict(engine.score)
            engine.rally(missed[1])
            rows.append(dict(rally_id=None, before=before, after=engine.call(), end=(missed[1], "unknown", None),
                             notes=["inferred from the serve sequence"], scores=team_scores, after_index=i,
                             game=len(games) - 1))  # fmt: skip
        if engine.game_over:
            games[-1].update(final=dict(engine.score), complete=True, winner=engine.winner, rallies=[])
            if i + 1 < len(rallies):
                start = seen_serves[i + 1][0] or other_team(games[-1]["first_server_team"])
                engine = ScoreEngine(first_server_team=start, **rules)
                games.append(dict(first_server_team=start, rallies=[]))
    games[-1].setdefault("final", dict(engine.score))
    games[-1].setdefault("complete", False)
    games[-1].setdefault("winner", None)
    return rows, games, seen_serves, doubt


def parity(rallies, rows: list, games: list, players: pd.DataFrame, seen_serves: list, mode: str) -> list:
    """parity_ok per rally: every team's starting server (by majority over its game) in the right court at an even team
    score, his partner at an odd one; None where no team's courts are seen. Singles is not checked here."""
    if mode != "doubles":
        return [None] * len(rows)
    by_id, out = {row["rally_id"]: row for row in rows if row["rally_id"] is not None}, {}
    known = {r.rally_id: (r.t_start, s[2]) for r, s in zip(rallies.itertuples(), seen_serves, strict=True)}
    for g in range(len(games)):
        here = {r["rally_id"]: courts(players, *known[r["rally_id"]]) for r in rows if r["game"] == g and r["rally_id"]}
        starting = {}
        for team in TEAMS:
            votes: dict[str, int] = {}
            for rid, teams in here.items():
                right, ids = teams.get(team, (None, []))
                if len(ids) == 2:
                    vote = right if by_id[rid]["scores"][team] % 2 == 0 else next(p for p in ids if p != right)
                    votes[vote] = votes.get(vote, 0) + 1
            starting[team] = max(sorted(votes), key=lambda p: votes[p]) if votes else None
        for rid, teams in here.items():
            checks = [
                (right == starting[team]) == (parity_side(by_id[rid]["scores"][team], "starting") == "right")
                for team, (right, ids) in teams.items()
                if team in TEAMS and len(ids) == 2 and starting.get(team) in ids
            ]
            out[rid] = all(checks) if checks else None
    return [out.get(row["rally_id"]) for row in rows]


def _outcomes(hits: list, end) -> list[str]:
    """Each hit's outcome given the rally's chosen end: before it in play (a fault not taken was none), the end's own
    outcome at it - unless the hit's own check is unknown (a fault at contact cannot be excluded: it would come before
    the ball's end) - and unknown after it (play went on)."""
    cut = end[2] if end is not None else None
    out = []
    for pos, h in enumerate(hits):
        fault = h["outcome"].startswith("fault")
        if cut is None:
            out.append("unknown" if end is not None and pos == len(hits) - 1 else "in_play" if fault else h["outcome"])
        elif pos < cut:
            out.append("in_play" if fault else h["outcome"])
        else:
            own = "unknown" if h["outcome"] == "unknown" else TERMINAL.get(end[1], end[1])
            out.append(own if pos == cut else "unknown")
    return out


def apply(shots: pd.DataFrame, rallies: pd.DataFrame, events, contacts, players, meta, cfg: Config, pose=None,
          ground=None, ball=None, camera=None):  # fmt: skip
    """Shots and rallies with the outcome stage's columns, the metrics' score block and the review flags per rally.
    `pose` (the pose table) and `ground(frame, uv) -> xy` give the hitter's ankles for the kitchen rule; `ball` (its
    detections) and `camera(frame) -> Camera | None` the ray bound after a rally's last hit."""
    shots, rallies = shots.copy(), rallies.copy()
    empty = {"final": None, "games": [], "progression": [], "parity_violations": None}
    if rallies.empty or players.empty or not cfg.rally.points:  # drills (`--no-score`): no serves, no score
        return shots, rallies, empty, {}
    events_seen, floors, plays, uncertain = seen(events, players, cfg), _floors(contacts), [], []
    feet, span = ankles(pose, ground, cfg), players.drop_duplicates("frame").sort_values("frame")
    det, marks = (
        None if ball is None else ball[ball.source == "det"].sort_values("t"),
        np.sort(contacts.t.to_numpy(float)),
    )
    fps = float((span.frame.iloc[-1] - span.frame.iloc[0]) / max(span.t.iloc[-1] - span.t.iloc[0], 1e-9))
    for r, until in zip(rallies.itertuples(), np.r_[rallies.t_start.to_numpy()[1:], np.inf], strict=True):
        seq = events_seen[(events_seen.t >= r.t_start) & (events_seen.t < until)]
        serve = seq[seq.kind == "hit"].head(1)
        x = _at(players, r.t_start).set_index("player_id").x.get(serve.player.iloc[0], np.nan) if len(serve) else np.nan
        hit = seq[seq.kind == "hit"].tail(1)
        bounced = len(hit) and (seq.loc[seq.t > hit.t.iloc[0], "kind"] == "bounce").any()
        floor = (
            next_floor(contacts, float(hit.t.iloc[0]), until, int(hit.half.iloc[0]), cfg)
            if len(hit) and not bounced
            else None
        )
        out = bool(len(hit)) and not bounced and floor is None and ray_out(det, camera, marks, hit.iloc[0], until, cfg)
        plays.append(play(seq, floors, feet, fps, x, cfg, floor, out))
        uncertain.append(bool(seq.uncertain.any()) or bool(floor is not None and floor["uncertain"]))
    rows, games, seen_serves, doubt = score(rallies, plays, players, meta, cfg)
    doubted = {int(r.rally_id): s[0] for r, s, d in zip(rallies.itertuples(), seen_serves, doubt, strict=True) if d}
    ok = parity(rallies, rows, games, players, seen_serves, meta.mode)
    decoded = [row for row in rows if row["rally_id"] is not None]
    by_frame = {}
    for (hits, _), row in zip(plays, decoded, strict=True):
        for h, outcome in zip(hits, _outcomes(hits, row["end"]), strict=True):
            land = next(((b["x"], b["y"], b["t"]) for b in h["after"] if b["half"] == 1 - h["half"] and not
                         b.get("candidate")), None)  # fmt: skip
            by_frame[h["frame"]] = (h["idx"], h["volley"], outcome, h.get("nvz_seen_frac"), land)
    known = [by_frame.get(f) for f in shots.frame]
    shots["idx"] = [k[0] if k else old for k, old in zip(known, shots.idx, strict=True)]
    shots["is_volley"] = pd.array([k[1] if k else None for k in known], dtype="boolean")
    shots["outcome"] = [k[2] if k else old for k, old in zip(known, shots.outcome, strict=True)]
    shots["nvz_seen_frac"] = [np.nan if k is None or k[3] is None else k[3] for k in known]  # Answer 38, to attrs
    for n, col in enumerate(("bounce_x", "bounce_y", "bounce_t")):  # each hit's first bounce there (shot types)
        shots[col] = [k[4][n] if k is not None and k[4] is not None else np.nan for k in known]
    landed = np.isfinite(shots.bounce_x.to_numpy(float)) & ~np.isfinite(shots.landing_x.to_numpy(float))
    shots["landing_x"], shots["landing_y"] = (
        shots[c].where(~landed, shots[f"bounce_{c[-1]}"]) for c in ("landing_x", "landing_y")
    )
    shots["landing_from_bounce"] = landed  # to the hit's attrs
    shots["shot_type"] = [
        {1: "serve", 2: "return"}.get(k, old) for k, old in zip(shots.idx, shots.shot_type, strict=True)
    ]
    rallies["server_id"] = [s[1] or old for s, old in zip(seen_serves, rallies.server_id, strict=True)]
    rallies["winner_team"] = [row["end"][0] if row["end"] else None for row in decoded]
    rallies["end_reason"] = [row["end"][1] if row["end"] else "unknown" for row in decoded]
    rallies["score_before"], rallies["score_after"] = [r["before"] for r in decoded], [r["after"] for r in decoded]
    rallies["parity_ok"] = pd.array([v for row, v in zip(rows, ok, strict=True) if row["rally_id"] is not None],
                                    dtype="boolean")  # fmt: skip
    rallies["n_shots"] = [max((h["idx"] for h in hits), default=0) for hits, _ in plays]
    placed = {int(r.rally_id) for r, s in zip(rallies.itertuples(), seen_serves, strict=True) if s[3] == "position"}
    rallies, ids = _with_inferred(rallies, rows, contacts, cfg)
    for g, game in enumerate(games):
        game["rallies"] = [ids[n] for n, row in enumerate(rows) if row["game"] == g]
    final = games[-1]["final"]
    lines = {row["rally_id"]: u for row, u in zip(decoded, uncertain, strict=True)}
    progression, flags = [], {}
    for n, (row, v) in enumerate(zip(rows, ok, strict=True)):
        notes = row["notes"] + ["parity"] * (v is False)
        progression.append(dict(rally_id=ids[n], score_after=row["after"], notes=notes))
        flags[ids[n]] = ([MISMATCH] * bool(notes) + ["inferred"] * (row["rally_id"] is None)
                         + ["uncertain_line_call"] * lines.get(row["rally_id"], False)
                         + ["server_from_position"] * (row["rally_id"] in placed)
                         + ["identity_doubt"] * (row["rally_id"] in doubted))  # fmt: skip
    summary = dict(final=[final.get("A", 0), final.get("B", 0)], games=games, progression=progression,
                   parity_violations=int(sum(v is False for v in ok)))  # fmt: skip
    return shots, rallies, summary, flags


def _with_inferred(rallies: pd.DataFrame, rows: list, contacts: pd.DataFrame, cfg: Config):
    """The rallies with a row per inferred point, sorted by time; the id of every score row. Decoded rallies keep their
    ids (corrections and shots refer to them); inferred points take the next ones. An inferred point is placed at the
    first paddle candidate in the gap between the decoded rallies around it (outside both, so not kept: its likely
    serve), else in the middle of the gap. Its next serve was seen, so the rally after it exists."""
    paddles = np.sort(contacts.loc[contacts.kind == "paddle", "t"].to_numpy(float))
    ids, extra, half, top = [], [], cfg.rally.min_dead_s / 2, int(rallies.rally_id.max())
    for row in rows:
        if row["rally_id"] is not None:
            ids.append(row["rally_id"])
            continue
        i = row["after_index"]
        t0, t1 = float(rallies.t_end.iloc[i]), float(rallies.t_start.iloc[i + 1])
        gap = paddles[(paddles > t0 + half) & (paddles < t1 - half)]
        t = float(gap[0]) if len(gap) else (t0 + t1) / 2
        ids.append(top + len(extra) + 1)
        extra.append(dict(rally_id=ids[-1], t_start=t, t_end=t, n_shots=0, winner_team=row["end"][0],
                          end_reason="unknown", score_before=row["before"], score_after=row["after"]))  # fmt: skip
    table = conform(pd.concat([rallies, pd.DataFrame(extra)], ignore_index=True), "rallies") if extra else rallies
    return table.sort_values("t_start", kind="stable").reset_index(drop=True), ids
