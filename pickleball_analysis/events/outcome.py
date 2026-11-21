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
  of the centre line); the return or the third shot volleyed (two-bounce rule, 10.A); a later volley with the hitter's
  feet more than `rules.nvz_clear_margin_m` inside the NVZ within `rules.nvz_momentum_s` of contact (11.A) - within
  that margin of the line, or when a shot's bounce cannot be told and the feet are in the NVZ, the shot is `unknown`
  and play goes on.
- Otherwise the ball's last events end the rally: the first bounce after the last hit clearly out (lines are in, an
  uncertain call scores in and is flagged: 8.B, 8.D) or on the hitter's own half (net) loses it for the last hitter;
  two bounces on the far half win it; one bounce in and nothing after wins it too (end reason unknown).
- Winner and score: `ScoreEngine` per game. The next serve reconciles the winner (SPEC 5.7 v2): the same server again
  is a point, the partner is server 2, the other team a side out. The first of the rally's ends that the next serve
  does not contradict is taken (a fault the next serve contradicts was none); when it contradicts them all, the next
  serve decides (it is seen, the end is inferred). Either way the rally is flagged `score_mismatch`. The first server
  is the given one when a roster names the teams, else the first serve's team (DECISIONS D7); a later game's first
  server is the first serve seen in it, else the team that did not serve first in the game before (21.F).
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
from .contacts import critical_value
from .score import TEAMS, ScoreEngine, other_team, parity_side

COLUMNS = ["t", "frame", "kind", "half", "team", "player", "shot", "out", "x", "y", "sigma", "uncertain", "arrived"]
TERMINAL = {"out": "error_out", "net": "error_net", "double_bounce": "winner", "service_fault": "error_out"}
MISMATCH = "score_mismatch"


def _beyond(x: float, y: float) -> float:
    return max(-x, x - COURT_WIDTH_M, -y, y - COURT_LENGTH_M)


def _at(players: pd.DataFrame, t: float) -> pd.DataFrame:
    """The players' rows at the tracked frame nearest to time t."""
    times = np.sort(players.t.unique())
    return players[players.t == times[np.argmin(np.abs(times - t))]] if len(times) else players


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
        x, y = ev.get("ground_m") or (np.nan, np.nan)
        sigma = float(ev.get("ground_sigma_m") or 0.0)
        beyond = _beyond(x, y) if np.isfinite(x) and np.isfinite(y) else -np.inf
        half = int(y >= NET_Y_M) if np.isfinite(y) else -1
        rows.append((e.t, e.frame, "bounce", half, None, None, 0, beyond > critical * sigma, x, y, sigma,
                     0 < beyond <= critical * sigma, False))  # fmt: skip
    return pd.DataFrame(rows, columns=COLUMNS)


def _floors(contacts: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Times and halves of the floor candidates (decoded or not)."""
    floor = contacts[contacts.kind == "floor"]
    y = np.array([(json.loads(e).get("ground_m") or [np.nan, np.nan])[1] for e in floor.evidence], dtype=float)
    return floor.t.to_numpy(float), np.where(np.isfinite(y), (y >= NET_Y_M).astype(int), -1)


def _nvz_inside(players: pd.DataFrame, player, t: float, cfg: Config) -> float:
    """How far (m) the hitter's feet come inside the NVZ from contact for `rules.nvz_momentum_s` (< 0: outside)."""
    mine = players[(players.player_id == player) & players.t.between(t, t + cfg.rules.nvz_momentum_s)]
    return float(NVZ_DEPTH_M - (mine.y - NET_Y_M).abs().min()) if len(mine) else -np.inf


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


def play(seq: pd.DataFrame, floors, players: pd.DataFrame, server_x: float, cfg: Config):
    """One rally's hits (index, volley flag, outcome) and its possible ends in order: (winner, reason, hit position)."""
    hits: list[dict] = []
    for e in seq.to_dict("records"):
        if e["kind"] == "bounce":
            if hits:
                hits[-1]["after"].append(e)
            continue
        hits.append(_hit(e, hits[-1] if hits else None, floors))
    ends, margin = [], cfg.rules.nvz_clear_margin_m
    for pos, h in enumerate(hits):
        if h["team"] not in TEAMS:
            continue
        if h["idx"] == 1 and h["after"] and _serve_out(h["after"][0], server_x, cfg):
            ends.append((other_team(h["team"]), "service_fault", pos))
        if h["volley"] and h["idx"] in (2, 3):
            h["outcome"] = "fault_two_bounce"
        elif h["volley"] is not False and h["idx"] > 3:  # a volley, or a shot whose bounce cannot be told
            inside = _nvz_inside(players, h["player"], h["t"], cfg)
            fault = h["volley"] and inside > margin
            h["outcome"] = "fault_nvz" if fault else "unknown" if inside >= -margin else "in_play"
        if h["outcome"].startswith("fault"):
            ends.append((other_team(h["team"]), h["outcome"], pos))
    if hits and hits[-1]["team"] in TEAMS and hits[-1]["after"]:
        last, after = hits[-1], hits[-1]["after"]
        first, again = after[0], any(b["half"] == after[0]["half"] and not b["out"] for b in after[1:])
        if first["out"] or first["half"] == last["half"]:
            ends.append((other_team(last["team"]), "out" if first["out"] else "net", len(hits) - 1))
        else:
            ends.append((last["team"], "double_bounce" if again else "unknown", len(hits) - 1))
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


def serves(rallies: pd.DataFrame, plays: list, players: pd.DataFrame) -> list[tuple]:
    """Per rally (serving team, server, the teams' known courts): the seen serve's hitter in his own court and the
    returner in the same court name (the diagonal); after an unseen serve the returner's opponent in that court."""
    out = []
    for r, (hits, _) in zip(rallies.itertuples(), plays, strict=True):
        first = hits[0] if hits else None
        if first is None or first["team"] not in TEAMS or first["idx"] > 2:
            out.append((None, None, {}))
            continue
        here = _at(players, r.t_start).set_index("player_id")
        if first["idx"] == 1:
            court = _court(here.loc[first["player"]]) if first["player"] in here.index else None
            ret = next((h for h in hits[1:2] if h["idx"] == 2 and h["team"] == other_team(first["team"])), None)
            known = {first["team"]: (first["player"], court)} if court else {}
            if ret is not None and court:
                known[ret["team"]] = (ret["player"], court)
            out.append((first["team"], first["player"], known))
            continue
        team = other_team(first["team"])
        court = _court(here.loc[first["player"]]) if first["player"] in here.index else None
        mates = here[here.team == team]
        same = [p for p, row in mates.iterrows() if court and _court(row) == court]
        known = {first["team"]: (first["player"], court)} if court else {}
        out.append((team, same[0] if len(same) == 1 else None, known))
    return out


def _agreement(engine: ScoreEngine, winner: str, server, nxt) -> int:
    """How well the next serve agrees with this winner: 2 team and server, 1 team, 0 cannot tell, -1 contradicts."""
    if nxt is None or nxt[0] is None:
        return 0
    sim = copy.deepcopy(engine)
    sim.rally(winner)
    if sim.game_over:
        return 0
    if sim.serving_team != nxt[0]:
        return -1
    if engine.serving_team != nxt[0] or None in (server, nxt[1]):
        return 1
    return 2 if (nxt[1] == server) == (winner == engine.serving_team) else -1


def _choose(ends: list, rate: dict) -> tuple[tuple | None, str | None]:
    """The rally's end: the first the next serve does not contradict, else the winner the next serve shows."""
    chosen = next((end for end in ends if rate[end[0]] >= 0), None)
    if chosen is not None:
        return chosen, None if chosen == ends[0] else "end contradicted by the next serve"
    agree = [w for w in TEAMS if rate[w] >= 0]
    best = max(agree, key=lambda w: rate[w], default=None)
    if best is not None and (len(agree) == 1 or rate[best] > min(rate[w] for w in agree)):
        return (best, "unknown", None), "winner from the next serve"
    return None, "no winner"


def _resync(engine: ScoreEngine, team: str) -> None:
    """Follow a serve the engine did not expect (a rally not seen): that team serves, server 1 (5.B.2)."""
    engine.serving_team, engine.server_number = team, 1
    engine.server_role = "starting" if engine.score[team] % 2 == 0 else "partner"


def score(rallies: pd.DataFrame, plays: list, players: pd.DataFrame, meta, cfg: Config):
    """Per rally: the chosen end (winner, reason, hit position), calls before and after, team scores, notes; the games;
    the serves."""
    seen_serves = serves(rallies, plays, players)
    given = meta.first_server_team if meta.roster is not None else None  # names are the product's own without a roster
    first = given or next((s[0] for s in seen_serves if s[0] is not None), None) or "A"
    rules = dict(mode=meta.mode, scoring=meta.scoring or cfg.score.scoring, game_to=meta.game_to or cfg.score.game_to,
                 win_by=cfg.score.win_by)  # fmt: skip
    engine, games, rows = ScoreEngine(first_server_team=first, **rules), [dict(first_server_team=first, rallies=[])], []
    for i, ((_, ends), r) in enumerate(zip(plays, rallies.itertuples(), strict=True)):
        notes = []
        if seen_serves[i][0] not in (None, engine.serving_team):
            _resync(engine, seen_serves[i][0])
            notes.append("serve out of step (a rally not seen)")
        nxt = seen_serves[i + 1][:2] if i + 1 < len(seen_serves) else None
        chosen, note = _choose(ends, {w: _agreement(engine, w, seen_serves[i][1], nxt) for w in TEAMS})
        notes += [note] if note else []
        before, team_scores = engine.call(), dict(engine.score)
        if chosen is not None:
            engine.rally(chosen[0])
        rows.append(dict(rally_id=int(r.rally_id), before=before, after=engine.call(), end=chosen, notes=notes,
                         scores=team_scores))  # fmt: skip
        games[-1]["rallies"].append(int(r.rally_id))
        if engine.game_over:
            games[-1].update(final=dict(engine.score), complete=True, winner=engine.winner)
            if i + 1 < len(rallies):
                start = seen_serves[i + 1][0] or other_team(games[-1]["first_server_team"])
                engine = ScoreEngine(first_server_team=start, **rules)
                games.append(dict(first_server_team=start, rallies=[]))
    games[-1].setdefault("final", dict(engine.score))
    games[-1].setdefault("complete", False)
    games[-1].setdefault("winner", None)
    return rows, games, seen_serves


def parity(rallies: pd.DataFrame, rows: list, games: list, players: pd.DataFrame, seen_serves: list, mode: str) -> list:
    """parity_ok per rally: every team's starting server (by majority over its game) in the right court at an even team
    score, his partner at an odd one; None where no team's courts are seen. Singles is not checked here."""
    if mode != "doubles":
        return [None] * len(rows)
    by_id, out = {row["rally_id"]: row for row in rows}, {}
    known = {r.rally_id: (r.t_start, s[2]) for r, s in zip(rallies.itertuples(), seen_serves, strict=True)}
    for game in games:
        here = {rid: courts(players, *known[rid]) for rid in game["rallies"]}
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
    outcome at it, unknown after it (play went on)."""
    cut = end[2] if end is not None else None
    out = []
    for pos, h in enumerate(hits):
        fault = h["outcome"].startswith("fault")
        if cut is None:
            out.append("unknown" if end is not None and pos == len(hits) - 1 else "in_play" if fault else h["outcome"])
        elif pos < cut:
            out.append("in_play" if fault else h["outcome"])
        else:
            out.append(TERMINAL.get(end[1], end[1]) if pos == cut else "unknown")
    return out


def apply(shots: pd.DataFrame, rallies: pd.DataFrame, events, contacts, players, meta, cfg: Config):
    """Shots and rallies with the outcome stage's columns, the metrics' score block and the review flags per rally."""
    shots, rallies = shots.copy(), rallies.copy()
    empty = {"final": None, "games": [], "progression": [], "parity_violations": None}
    if rallies.empty or players.empty or not cfg.rally.points:  # drills (`--no-score`): no serves, no score
        return shots, rallies, empty, {}
    events_seen, floors, plays, uncertain = seen(events, players, cfg), _floors(contacts), [], []
    for r, until in zip(rallies.itertuples(), np.r_[rallies.t_start.to_numpy()[1:], np.inf], strict=True):
        seq = events_seen[(events_seen.t >= r.t_start) & (events_seen.t < until)]
        serve = seq[seq.kind == "hit"].head(1)
        x = _at(players, r.t_start).set_index("player_id").x.get(serve.player.iloc[0], np.nan) if len(serve) else np.nan
        plays.append(play(seq, floors, players, x, cfg))
        uncertain.append(bool(seq.uncertain.any()))
    rows, games, seen_serves = score(rallies, plays, players, meta, cfg)
    ok = parity(rallies, rows, games, players, seen_serves, meta.mode)
    by_frame = {}
    for (hits, _), row in zip(plays, rows, strict=True):
        for h, outcome in zip(hits, _outcomes(hits, row["end"]), strict=True):
            by_frame[h["frame"]] = (h["idx"], h["volley"], outcome)
    known = [by_frame.get(f) for f in shots.frame]
    shots["idx"] = [k[0] if k else old for k, old in zip(known, shots.idx, strict=True)]
    shots["is_volley"] = pd.array([k[1] if k else None for k in known], dtype="boolean")
    shots["outcome"] = [k[2] if k else old for k, old in zip(known, shots.outcome, strict=True)]
    shots["shot_type"] = [
        {1: "serve", 2: "return"}.get(k, old) for k, old in zip(shots.idx, shots.shot_type, strict=True)
    ]
    rallies["server_id"] = [s[1] or old for s, old in zip(seen_serves, rallies.server_id, strict=True)]
    rallies["winner_team"] = [row["end"][0] if row["end"] else None for row in rows]
    rallies["end_reason"] = [row["end"][1] if row["end"] else "unknown" for row in rows]
    rallies["score_before"], rallies["score_after"] = [row["before"] for row in rows], [row["after"] for row in rows]
    rallies["parity_ok"] = pd.array(ok, dtype="boolean")
    rallies["n_shots"] = [max((h["idx"] for h in hits), default=0) for hits, _ in plays]
    final = games[-1]["final"]
    progression = [dict(rally_id=row["rally_id"], score_after=row["after"], notes=row["notes"] + ["parity"] * (v is False))
                   for row, v in zip(rows, ok, strict=True)]  # fmt: skip
    summary = dict(final=[final.get("A", 0), final.get("B", 0)], games=games, progression=progression,
                   parity_violations=int(sum(v is False for v in ok)))  # fmt: skip
    flags = {
        p["rally_id"]: [MISMATCH] * bool(p["notes"]) + ["uncertain_line_call"] * u
        for p, u in zip(progression, uncertain, strict=True)
    }
    return shots, rallies, summary, flags
