"""Doubles (and singles) match generator for the QC simulator.

Produces continuous ground truth: person paths (Hermite keyframes), ball flights (drag physics with
bounces / net), hits, bounces, shots (with SPEC §5.7 types and outcomes) and rallies with score from
the QC reference score engine. Everything is deterministic for a given SimConfig (seed).

Realism rules implemented (COACHING_DIGEST §2, RULES_DIGEST §2-4):
- serve from behind the baseline in the court given by position parity, diagonal to the receiver;
  serving team stays back after the serve; receiving partner starts at the NVZ line; receiver
  advances to the line after the return; serving team advances after a good third-shot drop
  (one-up-one-back split rallies keep one player back); partners ~3 m apart.
- two-bounce rule (shots 2 and 3 off the bounce) unless a fault is injected; volleys only by players
  outside the NVZ unless an NVZ fault is injected; occasional stacking switch and poach (partners cross).
- dead-ball gaps between rallies; teams change ends between games (walking round the net post).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from . import physics as ph
from .court import (
    CENTER_X,
    COURT_W,
    NET_Y,
    NVZ_DEPTH,
    court_side_x,
    dist_from_net,
    facing,
    in_court,
    net_height,
    service_box,
    y_at_dist,
)
from .motion import MotionTrack
from .score_ref import RefScore, other
from .shot_ref import classify

BASE_D = NET_Y  # distance net -> baseline (6.7056)
LINE_D = (2.22, 2.42)  # NVZ-line stance: feet 0.09-0.29 m behind the NVZ line (inside "at the line")
REACH_SPEED = 3.6  # m/s average a player can cover to reach a ball
WINNER_REACH_SPEED = 4.3  # a ball is a clean winner only if nobody could reach it at this speed
REACTION_S = 0.12


@dataclass
class SimConfig:
    seed: int = 0
    fps: float = 30.0
    mode: str = "doubles"  # doubles | singles
    scoring: str = "sideout"  # sideout | rally
    game_to: int = 11
    win_by: int = 2
    n_games: int = 1
    max_rallies: int | None = None  # stop the match after this many rallies (game may be unfinished)
    rally_caps: tuple | None = None  # optional per-game rally cap, e.g. (None, 8) = full game 1, 8 rallies of game 2
    first_server_team: str = "A"
    dead_ball_s: tuple = (3.0, 8.0)
    end_change_gap_s: float = 18.0
    lead_in_s: float = 2.0
    tail_s: float = 2.0
    p_stack: float = 0.08
    p_poach: float = 0.15
    p_split: float = 0.08
    p_parity_error: float = 0.0
    p_two_bounce_fault: float = 0.03
    p_nvz_fault: float = 0.02
    p_serve_error: float = 0.05
    third_shot_mix: tuple = (("drop", 0.5), ("drive", 0.4), ("lob", 0.1))
    hazard_scale: float = 1.0
    max_shots: int = 22
    spectators: bool = True
    referee: bool = True
    referee_xy: tuple = (7.6, NET_Y)
    spectator_xy: tuple = ((2.2, 17.6), (-2.7, 3.2))
    technique: bool = False  # attach clear-cut posture cases for M6 scenarios
    camera: dict = field(
        default_factory=lambda: {
            "height": 5.0,
            "back": 5.0,
            "lateral": 0.0,
            "hfov": 80.0,
            "target": (CENTER_X, 3.5, 0.0),
        }
    )


@dataclass
class MatchSim:
    cfg: SimConfig
    duration: float
    tracks: dict  # pid -> MotionTrack
    persons: dict  # pid -> {"kind", "team"}
    shots: list
    bounces: list
    rallies: list
    games: list
    ball_pieces: list  # dicts {t0, t1, kind: flight|hold|drop, flight|pos}
    contacts: list  # per hit: dict for pose / technique
    net_hits: list
    technique_gt: list = field(default_factory=list)
    posture_events: list = field(default_factory=list)

    @property
    def fps(self) -> float:
        return self.cfg.fps

    @property
    def n_frames(self) -> int:
        return int(round(self.duration * self.cfg.fps)) + 1


# --------------------------------------------------------------------------------------------
# shot geometry helpers
# --------------------------------------------------------------------------------------------


def _right_vec(side: str) -> np.ndarray:
    return np.array([1.0, 0.0]) if side == "near" else np.array([-1.0, 0.0])


def _z_at_net(p0, v0, bp=ph.DEFAULT_BP):
    p = tuple(map(float, p0))
    v = tuple(map(float, v0))
    dt = 1.0 / 120.0
    for _ in range(1200):
        pn, vn = ph._rk4(p, v, dt, bp.k, bp.g)
        if (p[1] - NET_Y) * (pn[1] - NET_Y) <= 0 and p[1] != pn[1]:
            f = (NET_Y - p[1]) / (pn[1] - p[1])
            return p[0] + f * (pn[0] - p[0]), p[2] + f * (pn[2] - p[2])
        p, v = pn, vn
        if p[2] < -2:
            break
    return None


def solve_by_clearance(p0, target, clearance: float, bp=ph.DEFAULT_BP):
    """Launch velocity landing at target (x, y, 0) whose centre crosses the net `clearance` above it."""
    p0 = np.asarray(p0, dtype=float)
    L = np.array([target[0], target[1]])
    f = (NET_Y - p0[1]) / (L[1] - p0[1])
    if not (0.02 < f < 0.98):
        return None
    xn = p0[0] + f * (L[0] - p0[0])
    zt = clearance + float(net_height(xn))
    T2 = 2.0 * (zt - p0[2] * (1 - f)) / (ph.G * f * (1 - f))
    T = math.sqrt(max(T2, 0.04))
    v = None
    for _ in range(5):
        v = ph.solve_launch(p0, L, T, bp, iters=8, tol=2e-3)
        zn = _z_at_net(p0, v, bp)
        if zn is None:
            return None
        c = zn[1] - float(net_height(zn[0]))
        err = clearance - c
        if abs(err) < 0.01:
            break
        T = max(0.15, T + err / max(ph.G * T * f * (1 - f), 0.5))
    return v


# Per-type target sampling: (d_from_net on the opponent side range, clearance range or None, T range or None)
TYPE_SPECS = {
    "serve": dict(d=(BASE_D - 2.2, BASE_D - 0.35), c=(0.35, 1.1)),
    "return": dict(d=(BASE_D - 3.4, BASE_D - 0.9), c=(0.6, 1.8)),
    "drop": dict(d=(1.0, 1.9), c=(0.1, 0.45)),
    "dink": dict(d=(1.0, 1.9), c=(0.08, 0.35)),
    "reset": dict(d=(1.0, 1.9), c=(0.08, 0.3)),
    "drive": dict(d=(3.2, 6.3), c=(0.12, 0.6)),
    "speedup": dict(d=(2.6, 5.5), c=(0.15, 0.7)),
    "lob": dict(d=(BASE_D - 2.4, BASE_D - 0.6), T=(1.5, 2.0)),
    "overhead": dict(d=(2.6, 5.8), T=(0.32, 0.5)),
}

# constraint margins (keep generated labels unambiguous w.r.t. SPEC thresholds)
TYPE_CHECKS = {
    "serve": lambda s: s["speed_out"] < 16 and s["apex_z"] < 3.5,
    "return": lambda s: s["speed_out"] <= 16.0 and s["apex_z"] >= 1.7,
    "drop": lambda s: s["speed_out"] < 10.5 and s["apex_z"] < 2.3,
    "dink": lambda s: s["speed_out"] < 6.8,
    "reset": lambda s: s["speed_out"] < 7.0,
    "drive": lambda s: 13.0 <= s["speed_out"] <= 22.0 and s["apex_z"] < 1.9,
    "speedup": lambda s: 10.6 <= s["speed_out"] <= 14.0 and s["apex_z"] < 2.0,
    "lob": lambda s: 3.5 <= s["apex_z"] <= 6.0,
    "overhead": lambda s: s["vz0"] < -0.5 and s["speed_out"] <= 24.0,
}

HAZARD = {  # P(shot is terminal) and outcome weights (winner, error_net, error_out)
    "serve": (0.0, (0, 0.5, 0.5)),
    "return": (0.04, (0, 0.5, 0.5)),
    "drop": (0.08, (0.15, 0.7, 0.15)),
    "dink": (0.05, (0.15, 0.75, 0.1)),
    "reset": (0.1, (0.2, 0.7, 0.1)),
    "drive": (0.18, (0.4, 0.3, 0.3)),
    "speedup": (0.35, (0.55, 0.2, 0.25)),
    "lob": (0.25, (0.45, 0.0, 0.55)),
    "overhead": (0.55, (0.75, 0.15, 0.1)),
}


class MatchGenerator:
    def __init__(self, cfg: SimConfig):
        self.cfg = cfg
        self.rng = np.random.default_rng(cfg.seed)
        self.fps = float(cfg.fps)
        doubles = cfg.mode == "doubles"
        self.players = {"A": ["A1", "A2"], "B": ["B1", "B2"]} if doubles else {"A": ["A1"], "B": ["B1"]}
        self.team_of = {p: t for t, ps in self.players.items() for p in ps}
        self.tracks: dict = {}
        self.persons: dict = {}
        self.shots: list = []
        self.bounces: list = []
        self.rallies: list = []
        self.games: list = []
        self.ball_pieces: list = []
        self.contacts: list = []
        self.net_hits: list = []
        self.technique_gt: list = []
        self.posture_events: list = []
        self.near_team = "A"
        self.state: dict = {}
        self.next_ahead: dict = {}

    # ---------------------------------------------------------------------------------------
    def q(self, t: float) -> float:
        return round(t * self.fps) / self.fps

    def side_of(self, pid: str) -> str:
        return "near" if self.team_of[pid] == self.near_team else "far"

    def team_side(self, team: str) -> str:
        return "near" if team == self.near_team else "far"

    def u(self, a, b):
        return float(self.rng.uniform(a, b))

    # ---------------------------------------------------------------------------------------
    def run(self) -> MatchSim:
        cfg = self.cfg
        rng = self.rng
        t = cfg.lead_in_s
        # initial positions (game 1 serve positions are set by the first rally)
        for team, ps in self.players.items():
            side = self.team_side(team)
            for i, p in enumerate(ps):
                x = court_side_x(side, "right" if i == 0 else "left", 0.5)
                y = y_at_dist(side, BASE_D + 0.4)
                self.tracks[p] = MotionTrack(x, y, 0.0)
                self.persons[p] = {"kind": "player", "team": team}
        self._add_bystanders()
        n_rallies = 0
        first = cfg.first_server_team
        for g in range(cfg.n_games):
            self.near_team = "A" if g % 2 == 0 else "B"
            server_team = first if g % 2 == 0 else other(first)
            if g == 0 or cfg.mode == "singles":
                starting = {tm: ps[0] for tm, ps in self.players.items()}
            else:
                starting = {tm: ps[int(rng.integers(0, len(ps)))] for tm, ps in self.players.items()}
            eng = RefScore(
                mode=cfg.mode,
                scoring=cfg.scoring,
                game_to=cfg.game_to,
                win_by=cfg.win_by,
                first_server_team=server_team,
                players=self.players,
                starting=starting,
            )
            game = {
                "game": g,
                "t_start": None,
                "near_team": self.near_team,
                "starting": dict(starting),
                "first_server_team": server_team,
                "rally_ids": [],
            }
            if g > 0:
                t = self._end_change(t)
            cap = cfg.rally_caps[g] if (cfg.rally_caps is not None and g < len(cfg.rally_caps)) else None
            while not eng.game_over:
                if cfg.max_rallies is not None and n_rallies >= cfg.max_rallies:
                    break
                if cap is not None and len(game["rally_ids"]) >= cap:
                    break
                t_serve = self.q(t)
                rally = self._play_rally(eng, t_serve, len(self.rallies), g)
                if game["t_start"] is None:
                    game["t_start"] = rally["t_start"]
                game["rally_ids"].append(rally["rally_id"])
                n_rallies += 1
                gap = self.u(*cfg.dead_ball_s)
                t = rally["t_end"] + gap
            game["final"] = dict(eng.score)
            game["complete"] = bool(eng.game_over)
            game["winner"] = eng.winner
            game["t_end"] = self.rallies[-1]["t_end"] if self.rallies else t
            self.games.append(game)
            if cfg.max_rallies is not None and n_rallies >= cfg.max_rallies:
                break
        duration = self.q(self.rallies[-1]["t_end"] + cfg.tail_s + 1.0)
        for _p, tr in self.tracks.items():
            if tr.last_t() < duration:
                tr.add(duration, *tr.last_xy(), set_=True)
            tr.finalize()
        return MatchSim(
            cfg=cfg,
            duration=duration,
            tracks=self.tracks,
            persons=self.persons,
            shots=self.shots,
            bounces=self.bounces,
            rallies=self.rallies,
            games=self.games,
            ball_pieces=self.ball_pieces,
            contacts=self.contacts,
            net_hits=self.net_hits,
            technique_gt=self.technique_gt,
            posture_events=self.posture_events,
        )

    def _add_bystanders(self):
        cfg = self.cfg
        horizon = 3600.0
        if cfg.referee:
            x, y = cfg.referee_xy
            tr = MotionTrack(x, y, 0.0)
            t = 0.0
            while t < horizon:
                t += self.u(4.0, 9.0)
                tr.add(t, x + self.u(-0.25, 0.25), y + self.u(-0.3, 0.3), set_=True)
            self.tracks["REF"] = tr
            self.persons["REF"] = {"kind": "referee", "team": None}
        if cfg.spectators:
            for i, (x, y) in enumerate(cfg.spectator_xy):
                tr = MotionTrack(x, y, 0.0)
                t = 0.0
                while t < horizon:
                    t += self.u(3.0, 10.0)
                    tr.add(t, x + self.u(-0.6, 0.6), y + self.u(-0.4, 0.4), set_=True)
                pid = f"SPEC{i + 1}"
                self.tracks[pid] = tr
                self.persons[pid] = {"kind": "spectator", "team": None}

    # ---------------------------------------------------------------------------------------
    def _walk(self, pid, t_arrive, xy, t_depart=None, vmax=1.8):
        tr = self.tracks[pid]
        t0 = tr.last_t() if t_depart is None else max(t_depart, tr.last_t())
        if t_depart is not None and t_depart > tr.last_t() + 1e-6:
            tr.add(t_depart, *tr.last_xy(), set_=True)
        tr.add(max(t_arrive, t0 + 0.2), xy[0], xy[1], set_=True)

    def _end_change(self, t):
        """Teams swap ends walking round the left net post (outside the sideline)."""
        t0 = t
        for team, ps in self.players.items():
            new_side = self.team_side(team)  # already flipped
            old_side = "far" if new_side == "near" else "near"
            lane = -0.75 if team == "A" else -1.35
            for k, p in enumerate(ps):
                stagger = 0.8 * k
                y_old = y_at_dist(old_side, 1.2)
                y_new = y_at_dist(new_side, 1.2)
                self._walk(p, t0 + 4.0 + stagger, (lane, y_old), t_depart=t0 + stagger)
                self._walk(p, t0 + 7.0 + stagger, (lane, y_new))
                self._walk(
                    p,
                    t0 + 11.0 + stagger,
                    (court_side_x(new_side, "right" if k == 0 else "left", 0.5), y_at_dist(new_side, BASE_D + 0.3)),
                )
        return t0 + self.cfg.end_change_gap_s

    # ---------------------------------------------------------------------------------------
    def _serve_positions(self, eng, parity_error_team):
        pos = {}
        courts = {}
        for team, ps in self.players.items():
            side = self.team_side(team)
            if len(ps) == 1:
                courts[ps[0]] = eng.server_side
                continue
            rp = eng.right_player(team)
            lp = [p for p in ps if p != rp][0]
            if team == parity_error_team:
                rp, lp = lp, rp
            courts[rp] = "right"
            courts[lp] = "left"
        st = eng.serving_team
        server = eng.server
        srv_court = courts[server]
        rt = other(st)
        receiver = (
            [p for p in self.players[rt] if courts[p] == srv_court][0]
            if len(self.players[rt]) > 1
            else self.players[rt][0]
        )
        for p in self.team_players_all():
            side = self.side_of(p)
            team = self.team_of[p]
            court = courts[p]
            if team == st:
                d = BASE_D + self.u(0.25, 0.6)
                frac = self.u(0.35, 0.65) if p == server else self.u(0.4, 0.7)
            elif p == receiver:
                d = BASE_D + self.u(0.0, 0.6)
                frac = self.u(0.35, 0.65)
            else:
                d = self.u(*LINE_D)
                frac = self.u(0.35, 0.6)
            pos[p] = np.array([court_side_x(side, court, frac), y_at_dist(side, d)])
        return pos, courts, server, receiver

    def team_players_all(self):
        return [p for ps in self.players.values() for p in ps]

    # ---------------------------------------------------------------------------------------
    def _play_rally(self, eng, t1, rally_id, game):
        cfg = self.cfg
        rng = self.rng
        st = eng.serving_team
        parity_err = None
        if cfg.mode == "doubles" and cfg.scoring == "sideout" and rng.random() < cfg.p_parity_error:
            parity_err = st if rng.random() < 0.5 else other(st)
        pos, courts, server, receiver = self._serve_positions(eng, parity_err)
        score_before = eng.call()
        # walk to serve positions (dead ball), stand still >= 1.2 s before the serve
        need = max(np.linalg.norm(self.tracks[p].last_xy() - pos[p]) for p in pos)
        t_ready = max(t1 - 1.2, max(self.tracks[p].last_t() for p in pos) + need / 1.6 + 0.5)
        if t_ready > t1 - 1.2:
            t1 = self.q(t_ready + 1.2)
        for p in pos:
            self._walk(p, t_ready, pos[p])
            self.tracks[p].add(t1, *pos[p], set_=True)
        # rally state
        self.state = {
            "slot": dict(courts),
            "role": {p: ("back" if (self.team_of[p] == st or p == receiver) else "line") for p in pos},
            "split": None,
            "rally_id": rally_id,
            "serving_team": st,
        }
        if cfg.mode == "doubles" and rng.random() < cfg.p_split:
            self.state["split"] = self.players[st][int(rng.integers(0, 2))]
        stack = cfg.mode == "doubles" and rng.random() < cfg.p_stack
        shots = []
        # ---- serve
        side = self.side_of(server)
        fwd = facing(side)
        cz = self.u(0.55, 0.8)
        lat = self.u(0.35, 0.55)
        # technique scenarios: contact beside the hip (same depth) so image height is comparable to the waist
        cxy = pos[server] + lat * _right_vec(side) + (0.0 if cfg.technique else 0.3) * fwd
        contact = np.array([cxy[0], cxy[1], cz])
        serve_err = rng.random() < cfg.p_serve_error
        outcome = None
        if serve_err:
            outcome = "error_net" if rng.random() < 0.5 else "error_out"
        shot = self._make_shot(
            1,
            server,
            t1,
            contact,
            False,
            "serve",
            outcome,
            ctx={"courts": courts, "receiver": receiver, "incoming": None, "prev": []},
        )
        # pre-serve ball: held then released
        self.ball_pieces.append(
            {"t0": self.q(t1 - 0.9), "t1": t1 - 0.25, "kind": "hold", "pos": contact + np.array([0.0, 0.0, 0.3])}
        )
        self.ball_pieces.append({"t0": t1 - 0.25, "t1": t1, "kind": "drop", "pos": contact.copy(), "h": 0.3})
        shots.append(shot)
        if stack:
            a, b = self.players[st]
            self.state["slot"][a], self.state["slot"][b] = self.state["slot"][b], self.state["slot"][a]
        end = None
        while end is None:
            cur = shots[-1]
            if cur["outcome"] is not None:  # terminal shot
                end = self._finish_terminal(cur)
                break
            nxt = self._next_contact(cur, shots)
            if nxt is None:
                # nobody can reach it -> winner (if it lands in) else out
                lands_in = cur["landing_ok"]
                cur["outcome"] = "winner" if lands_in else "error_out"
                end = self._finish_terminal(cur)
                break
            # truncate current flight piece at the next contact
            cur["t_next"] = nxt["t"]
            shots.append(nxt)
            self._after_hit_roles(nxt, shots)
        # ---- record rally
        last = shots[-1]
        winner_team = last["team"] if last["outcome"] == "winner" else other(last["team"])
        eng.rally(winner_team)
        rally = {
            "rally_id": rally_id,
            "game": game,
            "t_start": t1,
            "t_end": end["t_end"],
            "server_id": server,
            "receiver_id": receiver,
            "n_shots": len(shots),
            "winner_team": winner_team,
            "end_reason": end["reason"],
            "score_before": score_before,
            "score_after": eng.call(),
            "parity_ok": (parity_err is None) if (cfg.mode == "doubles" and cfg.scoring == "sideout") else None,
            "parity_error_team": parity_err,
            "near_team": self.near_team,
            "serving_team": st,
            "score_after_A": eng.score["A"],
            "score_after_B": eng.score["B"],
            "stack": stack,
            "split_player": self.state["split"],
        }
        self.rallies.append(rally)
        # ball pieces of the rally
        for _i, s in enumerate(shots):
            t_b = s.get("t_next", s["flight"].t[-1])
            self.ball_pieces.append({"t0": s["t"], "t1": t_b, "kind": "flight", "flight": s["flight"]})
        # bounces (only those before the next contact / end of flight)
        for s in shots:
            t_b = s.get("t_next", s["flight"].t[-1])
            for tb, xb, yb in s["flight"].bounces:
                if tb < t_b - 1e-9:
                    self.bounces.append(
                        {
                            "t": tb,
                            "x": xb,
                            "y": yb,
                            "rally_id": rally_id,
                            "shot_uid": s["uid"],
                            "in": bool(in_court(xb, yb)),
                        }
                    )
            if s["flight"].net_hit is not None and s["flight"].net_hit[0] < t_b:
                self.net_hits.append({"t": s["flight"].net_hit[0], "rally_id": rally_id, "shot_uid": s["uid"]})
        # players settle after the rally
        t_stop = end["t_end"] + 0.7
        for p in self.team_players_all():
            tr = self.tracks[p]
            if tr.last_t() < t_stop:
                tr.add(t_stop, *tr.last_xy(), set_=True)
        for s in shots:
            s["rally_id"] = rally_id
            self.shots.append(s)
        return rally

    # ---------------------------------------------------------------------------------------
    def _shot_metrics(self, contact, v0, flight, t_next=None):
        t_lim = flight.t[-1] if t_next is None else t_next
        m = flight.t <= t_lim + 1e-9
        b = [bb for bb in flight.bounces if bb[0] <= t_lim]
        pre = flight.t <= (flight.bounces[0][0] if flight.bounces else flight.t[-1])
        apex_proj = float(flight.p[pre, 2].max())
        seg = m & pre
        apex = float(flight.p[seg, 2].max()) if seg.any() else float(contact[2])
        nc = ph.net_crossing(flight)
        if flight.net_hit is not None:
            clearance = float(flight.net_hit[2] - net_height(flight.net_hit[1]))
        elif nc is not None:
            clearance = float(nc[2] - net_height(nc[1]))
        else:
            clearance = float("nan")
        proj = flight.bounces[0][1:] if flight.bounces else (float("nan"), float("nan"))
        landing = b[0][1:] if b else (float("nan"), float("nan"))
        return {
            "speed_out": float(np.linalg.norm(v0)),
            "apex_z": apex,
            "apex_proj": apex_proj,
            "net_clearance": clearance,
            "vz0": float(v0[2]),
            "proj_landing": (float(proj[0]), float(proj[1])),
            "landing": (float(landing[0]), float(landing[1])),
        }

    def _launch(self, contact, target, spec, outcome, t):
        """Solve a launch; returns (v0, flight) or None."""
        if outcome == "error_net":
            c = self.u(-0.35, -0.1)
            v0 = solve_by_clearance(contact, target, c)
        elif "c" in spec:
            v0 = solve_by_clearance(contact, target, self.u(*spec["c"]))
        else:
            v0 = ph.solve_launch(contact, target, self.u(*spec["T"]), iters=10, tol=2e-3)
        if v0 is None or not np.all(np.isfinite(v0)):
            return None
        fl = ph.simulate(
            contact, v0, t, t + 4.5, dt=1.0 / 240.0, max_bounces=2, stop_after_bounces=2, tail_after_stop=0.4
        )
        return v0, fl

    def _sample_target(self, stype, side, outcome, ctx, hitter_contact):
        osd = "far" if side == "near" else "near"
        spec = TYPE_SPECS[stype]
        rng = self.rng
        if outcome == "error_out":
            if rng.random() < 0.6:
                d = BASE_D + self.u(0.3, 1.2)
                x = self.u(0.4, COURT_W - 0.4)
            else:
                d = self.u(max(2.6, spec["d"][0]), BASE_D - 0.5)
                x = -self.u(0.3, 0.9) if rng.random() < 0.5 else COURT_W + self.u(0.3, 0.9)
            return np.array([x, y_at_dist(osd, d)])
        if stype == "serve":
            xmin, xmax, ymin, ymax = service_box(osd, ctx["srv_court"])
            x = self.u(xmin + 0.3, xmax - 0.3)
            d = self.u(*spec["d"]) if outcome != "error_net" else self.u(3.0, 6.0)
            return np.array([x, y_at_dist(osd, d)])
        d = self.u(*spec["d"])
        if outcome == "error_net":
            d = self.u(0.4, 3.0)
        aim = ctx.get("aim_x")
        if aim is not None:
            x = float(np.clip(aim + self.u(-1.0, 1.0), 0.35, COURT_W - 0.35))
        else:
            x = self.u(0.35, COURT_W - 0.35)
        return np.array([x, y_at_dist(osd, d)])

    def _make_shot(self, idx, pid, t, contact, is_volley, stype, outcome, ctx, feet=None):
        """Create a shot of (intended) type; resamples targets until checks pass. Falls back to other types."""
        side = self.side_of(pid)
        self.team_of[pid]
        if feet is None:
            feet = self.tracks[pid].last_xy()
        feet_d = float(dist_from_net(feet[1]))
        ctx.get("incoming")
        prev = ctx.get("prev", [])
        order = [stype] + [x for x in ctx.get("fallback", []) if x != stype]
        if stype not in ("serve", "return"):
            order += [x for x in ("lob", "drive") if x not in order]
        tries_per = 14
        for ty in order:
            spec = TYPE_SPECS[ty]
            for _ in range(tries_per):
                c2 = dict(ctx)
                if ty == "serve":
                    c2["srv_court"] = self._court_of_contact(side, contact)
                tgt = self._sample_target(ty, side, outcome, c2, contact)
                res = self._launch(contact, tgt, spec, outcome, t)
                if res is None:
                    continue
                v0, fl = res
                met = self._shot_metrics(contact, v0, fl)
                lx, ly = met["proj_landing"]
                if outcome is None or outcome == "winner":
                    if fl.net_hit is not None or not np.isfinite(lx):
                        continue
                    if not in_court(lx, ly, margin=0.15):
                        continue
                    if not np.isfinite(met["net_clearance"]) or met["net_clearance"] < 0.05:
                        continue
                    if ty == "serve":
                        xmin, xmax, ymin, ymax = service_box(
                            "far" if side == "near" else "near", self._court_of_contact(side, contact)
                        )
                        if not (xmin + 0.1 <= lx <= xmax - 0.1 and ymin + 0.25 <= ly <= ymax - 0.1):
                            continue
                elif outcome == "error_net":
                    if fl.net_hit is None:
                        continue
                elif outcome == "error_out":
                    if fl.net_hit is not None or not np.isfinite(lx) or in_court(lx, ly, margin=-0.25):
                        continue
                    if not np.isfinite(met["net_clearance"]) or met["net_clearance"] < 0.05:
                        continue
                elif outcome in ("fault_two_bounce", "fault_nvz"):
                    if fl.net_hit is not None or not np.isfinite(lx) or not in_court(lx, ly, margin=0.1):
                        continue
                if not ctx.get("no_checks") and not TYPE_CHECKS[ty](met):
                    continue
                label = classify(
                    idx,
                    side,
                    contact,
                    feet_d,
                    met["speed_out"],
                    met["apex_proj"],
                    met["vz0"],
                    met["proj_landing"],
                    ctx.get("incoming_v"),
                    [s["shot_type"] for s in prev],
                )
                if outcome in (None, "winner", "fault_two_bounce", "fault_nvz") and label != ty:
                    continue
                return self._shot_record(idx, pid, t, contact, is_volley, ty, outcome, v0, fl, met, feet, ctx)
            if outcome == "error_net" or outcome == "error_out":
                continue
        # last resort: put it in the net
        if outcome != "error_net":
            return self._make_shot(idx, pid, t, contact, is_volley, stype, "error_net", ctx, feet)
        if not ctx.get("no_checks"):
            return self._make_shot(idx, pid, t, contact, is_volley, stype, "error_net", dict(ctx, no_checks=True), feet)
        raise RuntimeError("could not generate a shot")

    def _court_of_contact(self, side, contact):
        x = contact[0]
        right = (x > CENTER_X) if side == "near" else (x < CENTER_X)
        return "right" if right else "left"

    def _shot_record(self, idx, pid, t, contact, is_volley, ty, outcome, v0, fl, met, feet, ctx):
        side = self.side_of(pid)
        rec = {
            "uid": f"{self.state.get('rally_id', 0)}-{idx}",
            "idx": idx,
            "player_id": pid,
            "team": self.team_of[pid],
            "side": side,
            "t": float(t),
            "frame": int(round(t * self.fps)),
            "contact": np.asarray(contact, dtype=float),
            "feet": np.asarray(feet, dtype=float),
            "is_volley": bool(is_volley),
            "shot_type": ty,
            "outcome": outcome,
            "v0": np.asarray(v0, dtype=float),
            "flight": fl,
            "incoming_speed": ctx.get("incoming_v"),
            "t_bounce_in": ctx.get("t_bounce_in"),
            "incoming_shot_speed": None if ctx.get("incoming") is None else ctx["incoming"]["speed_out"],
            "landing_ok": bool(
                np.isfinite(met["proj_landing"][0]) and in_court(*met["proj_landing"]) and fl.net_hit is None
            ),
        }
        rec.update(met)
        vel = None
        if self.cfg.technique and side == "near" and idx > 1:
            # M6 cases: hitting on the run (lateral) or backpedalling at contact
            r = self.rng.random()
            if r < 0.25:
                vel = 2.4 * _right_vec(side) * (1 if self.rng.random() < 0.5 else -1)
            elif r < 0.45:
                vel = -2.4 * facing(side)
        if self.cfg.technique:
            self.next_ahead[pid] = [0.45, -0.3, None][int(self.rng.integers(0, 3))]
        self.contacts.append(rec)
        # hitter keyframe at contact
        if vel is not None:
            self.tracks[pid].add(t, feet[0], feet[1], set_=False, vel=vel)
        else:
            self.tracks[pid].add(t, feet[0], feet[1], set_=ctx.get("hitter_set", True))
        return rec

    # ---------------------------------------------------------------------------------------
    def _goal(self, p, t):
        side = self.side_of(p)
        role = self.state["role"][p]
        slot = self.state["slot"].get(p, "right")
        if self.cfg.mode == "singles":
            frac = 0.0
        else:
            frac = 0.5
        x = court_side_x(side, slot, frac)
        if role == "line":
            d = 2.32
        elif role == "transition":
            d = 4.3
        else:
            d = BASE_D + 0.35
        return np.array([x, y_at_dist(side, d)])

    def _place_others(self, t, hitter, ball_x=None):
        """Keyframes at time t for every player except the hitter (role goals, speed-limited)."""
        for p in self.team_players_all():
            if p == hitter:
                continue
            tr = self.tracks[p]
            dt = t - tr.last_t()
            if dt <= 1e-6:
                continue
            goal = self._goal(p, t)
            if ball_x is not None and self.cfg.mode == "doubles":
                goal[0] += 0.2 * (ball_x - CENTER_X)
            role = self.state["role"][p]
            vcap = 3.1 if role == "line" else 2.6
            cur = tr.last_xy()
            delta = goal - cur
            dist = float(np.linalg.norm(delta))
            if dist <= vcap * dt:
                tr.add(t, goal[0], goal[1], set_=True)
            else:
                npos = cur + delta / dist * vcap * dt * 0.95
                tr.add(t, npos[0], npos[1], set_=False)

    def _after_hit_roles(self, shot, shots):
        st = self.state
        p = shot["player_id"]
        team = shot["team"]
        idx = shot["idx"]
        ty = shot["shot_type"]
        if self.cfg.mode == "singles":
            if ty in ("drop", "dink", "reset") or idx == 2:
                st["role"][p] = "line" if ty != "return" else "transition"
            return
        if idx == 2:
            st["role"][p] = "line"  # receiver advances after the return
        elif idx == 3:
            if ty == "drop":
                for q in self.players[team]:
                    if q != st["split"]:
                        st["role"][q] = "line"
            elif ty == "drive":
                for q in self.players[team]:
                    if q != st["split"]:
                        st["role"][q] = "transition"
        else:
            if ty in ("drop", "reset", "dink", "overhead"):
                for q in self.players[team]:
                    if q != st["split"]:
                        st["role"][q] = "line"

    # ---------------------------------------------------------------------------------------
    def _contact_candidates(self, shot, recv_mode):
        """Ball states after `shot` at frame times where the next player could make contact."""
        fl = shot["flight"]
        osd = "far" if shot["side"] == "near" else "near"
        t0 = shot["t"]
        b = fl.bounces
        tb1 = b[0][0] if b else fl.t[-1]
        tb2 = b[1][0] if len(b) > 1 else fl.t[-1]
        times = np.arange(self.q(t0) + 0.3, min(tb2, fl.t[-1]) - 0.03, 1.0 / self.fps)
        times = np.round(times * self.fps) / self.fps
        if len(times) == 0:
            return []
        P, V = ph.sample(fl, times)
        out = []
        if fl.net_hit is not None:
            return []
        for t, p, v in zip(times, P, V, strict=False):
            d = float(dist_from_net(p[1]))
            on_side = (p[1] > NET_Y) == (osd == "far")
            if not on_side:
                continue
            if t < tb1:
                if recv_mode in ("volley", "any") and d >= 0.9 and (0.35 <= p[2] <= 1.8 or 2.2 <= p[2] <= 2.9):
                    out.append((float(t), p, v, "volley"))
            else:
                if recv_mode in ("bounce", "any") and t >= tb1 + 0.05 and 0.12 <= p[2] <= 1.5 and d >= 1.3:
                    out.append((float(t), p, v, "bounce"))
        return out

    def _feet_for(self, pid, contact, overhead=False, ahead=None):
        side = self.side_of(pid)
        f = facing(side)
        r = _right_vec(side)
        cur = self.tracks[pid].last_xy()
        if overhead:
            lat, fw = 0.25, 0.25
        else:
            lat, fw = self.u(0.5, 0.75), self.u(0.15, 0.35)
        if ahead is None and self.cfg.technique and side == "near" and not overhead:
            ahead = self.next_ahead.get(pid)
        if ahead is not None:
            fw = ahead
        cands = [contact[:2] - lat * r - fw * f, contact[:2] + lat * r - fw * f]
        return min(cands, key=lambda c: np.linalg.norm(c - cur))

    def _feasible(self, pid, t_now, t_c, feet, speed):
        tr = self.tracks[pid]
        cur = tr.position_at(t_now)
        max(t_now, tr.last_t()) if tr.last_t() <= t_c else t_now
        start = tr.last_xy() if tr.last_t() <= t_c else cur
        dt = t_c - max(t_now, tr.last_t()) - REACTION_S
        if dt <= 0.05:
            return False
        side = self.side_of(pid)
        own = (feet[1] < NET_Y - 0.3) if side == "near" else (feet[1] > NET_Y + 0.3)
        if not own or feet[0] < -1.3 or feet[0] > COURT_W + 1.3:
            return False
        if dist_from_net(feet[1]) > BASE_D + 3.0:
            return False
        return float(np.linalg.norm(feet - start)) / dt <= speed

    def _next_contact(self, shot, shots):
        """Pick the next hitter and contact on `shot`'s flight, then create that shot. None = unreachable."""
        cfg = self.cfg
        rng = self.rng
        idx = shot["idx"] + 1
        rt = other(shot["team"])
        recv = self.players[rt]
        fault = None
        if idx in (2, 3):
            mode = "bounce"
            if rng.random() < cfg.p_two_bounce_fault:
                mode = "volley"
                fault = "fault_two_bounce"
        else:
            mode = "any"
        cands = self._contact_candidates(shot, mode)
        if fault and not cands:
            fault = None
            cands = self._contact_candidates(shot, "bounce")
        if not cands:
            return None
        # preferred contact per mode
        options = []
        nvz_opts = []
        tb1 = shot["flight"].bounces[0][0] if shot["flight"].bounces else None
        for p in recv:
            self.state["role"][p]
            for t_c, bp, bv, m in cands:
                overhead = m == "volley" and bp[2] >= 2.2
                if overhead and shot["shot_type"] not in ("lob",):
                    continue
                feet = self._feet_for(p, bp, overhead)
                if m == "volley" and idx > 3 and fault is None and not overhead:
                    fd = float(dist_from_net(feet[1]))
                    cdv = float(dist_from_net(bp[1]))
                    if fd < NVZ_DEPTH + 0.08:
                        # candidate for an injected NVZ volley fault: feet clearly inside the kitchen
                        nfd = cdv + 0.12
                        if 0.6 <= cdv and nfd <= NVZ_DEPTH - 0.4 and 0.4 <= bp[2] <= 1.3:
                            nf = np.array([feet[0], y_at_dist(self.side_of(p), nfd)])
                            if self._feasible(p, shot["t"], t_c, nf, REACH_SPEED + 0.4):
                                nvz_opts.append((abs(bp[2] - 0.8), p, t_c, bp, bv, m, nf, False))
                        continue
                if not self._feasible(p, shot["t"], t_c, feet, REACH_SPEED):
                    continue
                # preference score: bounce -> near the post-bounce apex; volley -> waist-chest height in front
                if m == "bounce":
                    t_apex = tb1 + (
                        shot["flight"].v[np.searchsorted(shot["flight"].t, tb1) + 1, 2] / ph.G if tb1 is not None else 0
                    )
                    pref = abs(t_c - (t_apex + 0.06))
                else:
                    pref = abs(bp[2] - 0.95) + 0.3 * abs(float(dist_from_net(feet[1])) - 2.35)
                    if overhead:
                        pref = abs(bp[2] - 2.45)
                dist = float(np.linalg.norm(feet - self.tracks[p].last_xy()))
                options.append((pref + (0.5 if m == "bounce" else 0.15) * dist, p, t_c, bp, bv, m, feet, overhead))
        if not options:
            if fault:
                cfg_cands = self._contact_candidates(shot, "bounce")
                if cfg_cands:
                    fault = None
                    saved = self.cfg.p_two_bounce_fault
                    self.cfg.p_two_bounce_fault = 0.0
                    try:
                        return self._next_contact(shot, shots)
                    finally:
                        self.cfg.p_two_bounce_fault = saved
            return None
        # volley vs bounce choice for net players: prefer volleys sometimes
        options.sort(key=lambda o: o[0])
        best = options[0]
        vol = [o for o in options if o[5] == "volley"]
        bnc = [o for o in options if o[5] == "bounce"]
        if mode == "any" and vol and bnc:
            incoming_type = shot["shot_type"]
            p_vol = {
                "dink": 0.2,
                "drop": 0.3,
                "reset": 0.25,
                "drive": 0.75,
                "speedup": 0.95,
                "lob": 0.6,
                "overhead": 0.5,
            }.get(incoming_type, 0.5)
            best = vol[0] if rng.random() < p_vol else bnc[0]
        # poach: the other partner takes it when both are at the line
        if cfg.mode == "doubles" and idx > 3 and rng.random() < cfg.p_poach:
            alt = [o for o in options if o[1] != best[1] and o[5] == best[5]]
            if alt and all(self.state["role"][q] == "line" for q in recv):
                best = alt[0]
                a, b = recv
                self.state["slot"][a], self.state["slot"][b] = self.state["slot"][b], self.state["slot"][a]
        _, p, t_c, bp, bv, m, feet, overhead = best
        # NVZ fault injection: a volley taken with the feet clearly inside the NVZ
        if fault is None and nvz_opts and idx > 3 and rng.random() < cfg.p_nvz_fault:
            nvz_opts.sort(key=lambda o: o[0])
            _, p, t_c, bp, bv, m, feet, overhead = nvz_opts[0]
            fault = "fault_nvz"
        # other players' keyframes at t_c; the hitter's partner must not crowd the contact point
        self._place_others(t_c, p, ball_x=bp[0])
        self._clear_partner(p, t_c, bp, feet)
        return self._make_next_shot(
            idx, p, t_c, bp, m == "volley", fault, shot, shots, feet, overhead, float(np.linalg.norm(bv))
        )

    def _clear_partner(self, p, t_c, contact, feet):
        team = self.team_of[p]
        for q in self.players[team]:
            if q == p:
                continue
            tr = self.tracks[q]
            if abs(tr.last_t() - t_c) > 1e-6:
                continue
            qxy = tr.last_xy()
            need = max(1.5, float(np.linalg.norm(feet - contact[:2])) + 0.7)
            dist = float(np.linalg.norm(qxy - contact[:2]))
            if dist >= need:
                continue
            sgn = 1.0 if qxy[0] >= contact[0] else -1.0
            dx = math.sqrt(max(need**2 - (qxy[1] - contact[1]) ** 2, 0.0))
            nx = contact[0] + sgn * dx
            if not (-1.0 <= nx <= COURT_W + 1.0):
                nx = contact[0] - sgn * dx
            tr.kf[-1][1] = nx

    def _make_next_shot(self, idx, p, t_c, contact, is_volley, fault, incoming, shots, feet, overhead, vin):
        rng = self.rng
        cfg = self.cfg
        self.side_of(p)
        feet_d = float(dist_from_net(feet[1]))
        cd = float(dist_from_net(contact[1]))
        cz = float(contact[2])
        prev = [s for s in shots]
        prev_types = [s["shot_type"] for s in prev]
        opp_team = other(self.team_of[p])
        opp_players = self.players[opp_team]
        opp_line = all(self.state["role"][q] == "line" for q in opp_players)
        fallback = []
        if idx == 2:
            ty = "return"
        elif overhead:
            ty = "overhead"
        elif idx == 3:
            names = [n for n, _ in cfg.third_shot_mix]
            w = np.array([x for _, x in cfg.third_shot_mix], dtype=float)
            ty = names[int(rng.choice(len(names), p=w / w.sum()))]
            if ty == "drop" and not (cd > NVZ_DEPTH + 1.8 and cz >= 0.55 and vin < 8.5):
                ty = "drive"
            fallback = ["drive", "lob"]
        else:
            at_line = feet_d <= NVZ_DEPTH + 0.6
            two_dinks = len(prev_types) >= 2 and prev_types[-1] == "dink" and prev_types[-2] == "dink"
            fast_in = vin >= 11.5
            mid_in = 8.5 <= vin < 11.5
            r = rng.random()
            if at_line and NVZ_DEPTH - 1.0 + 0.15 <= cd <= NVZ_DEPTH + 0.85:
                if two_dinks:
                    ty = "speedup" if r < 0.25 else ("lob" if r < 0.2 else ("dink" if not mid_in else "lob"))
                    if fast_in and ty == "dink":
                        ty = "reset"
                elif fast_in:
                    ty = "drive" if r < 0.5 else "reset"
                elif mid_in:
                    ty = "drive" if r < 0.7 else "lob"
                elif opp_line:
                    ty = "dink" if r < 0.88 else ("lob" if r < 0.93 else "drive")
                else:
                    ty = "drive" if r < 0.45 else "dink"
                fallback = ["lob", "drive"] if (fast_in or mid_in) else ["dink", "lob", "drive"]
            elif not at_line and feet_d >= 3.5 and cd >= 3.4:
                if fast_in:
                    ty = "reset" if r < 0.7 else ("drive" if r < 0.9 else "lob")
                elif mid_in:
                    ty = "drive" if r < 0.6 else "lob"
                elif cz < 0.45:
                    ty = "reset" if r < 0.7 else "lob"
                elif cd > NVZ_DEPTH + 1.8 and cz >= 0.55:
                    ty = "drop" if r < 0.6 else ("drive" if r < 0.9 else "lob")
                else:
                    ty = "drive" if r < 0.6 else "lob"
                fallback = ["drive", "lob"]
            else:
                ty = "drive" if r < 0.75 else "lob"
                fallback = ["lob", "drive"]
            if two_dinks and ty == "drive":
                ty = "speedup" if at_line else "lob"
        if ty == "drive" and len(prev_types) >= 2 and prev_types[-1] == "dink" and prev_types[-2] == "dink":
            ty = "lob"
        outcome = fault
        if outcome is None:
            pend, w = HAZARD[ty]
            pend = min(0.95, pend * cfg.hazard_scale)
            if len(shots) + 1 >= cfg.max_shots:
                pend = 1.0
            if rng.random() < pend:
                w = np.array(w, dtype=float)
                outcome = ["winner", "error_net", "error_out"][int(rng.choice(3, p=w / w.sum()))]
        # aim: near an opponent for in-play, away from them for winners
        aims = [self.tracks[q].last_xy()[0] for q in opp_players]
        if outcome == "winner":
            aim = None
        else:
            aim = float(aims[int(rng.integers(0, len(aims)))])
        tb_in = incoming["flight"].bounces[0][0] if (not is_volley and incoming["flight"].bounces) else None
        ctx = {
            "incoming": incoming,
            "incoming_v": vin,
            "t_bounce_in": tb_in,
            "prev": prev,
            "aim_x": aim,
            "fallback": fallback,
            "hitter_set": bool(rng.random() < 0.7),
        }
        if outcome == "winner":
            s = self._make_winner(idx, p, t_c, contact, is_volley, ty, ctx, feet)
            if s is not None:
                return s
            outcome = "error_net" if rng.random() < 0.5 else "error_out"
        return self._make_shot(idx, p, t_c, contact, is_volley, ty, outcome, ctx, feet)

    def _make_winner(self, idx, p, t_c, contact, is_volley, ty, ctx, feet):
        """Try to produce an in-court shot nobody on the other team can reach."""
        opp = self.players[other(self.team_of[p])]
        snapshot = {q: len(self.tracks[q].kf) for q in [p]}
        for _ in range(10):
            s = self._make_shot(idx, p, t_c, contact, is_volley, ty, "winner", dict(ctx, aim_x=None), feet)
            if s["outcome"] != "winner":
                self._undo_shot(s, p, snapshot)
                return None
            reach = False
            for t, bp, _bv, _m in self._contact_candidates(s, "any"):
                for q in opp:
                    f = self._feet_for(q, bp, bp[2] >= 2.2)
                    if self._feasible(q, s["t"], t, f, WINNER_REACH_SPEED):
                        reach = True
                        break
                if reach:
                    break
            if not reach:
                return s
            self._undo_shot(s, p, snapshot)
        return None

    def _undo_shot(self, s, p, snapshot):
        self.contacts.remove(s)
        tr = self.tracks[p]
        del tr.kf[snapshot[p] :]

    def _finish_terminal(self, shot):
        fl = shot["flight"]
        oc = shot["outcome"]
        b = fl.bounces
        if oc == "winner":
            t_end = b[1][0] if len(b) > 1 else fl.t[-1]
            reason = "double_bounce"
        elif oc == "error_out":
            t_end = b[0][0] if b else fl.t[-1]
            reason = "out"
        elif oc == "error_net":
            t_end = b[0][0] if b else (fl.net_hit[0] + 0.3 if fl.net_hit else fl.t[-1])
            reason = "net"
        else:
            t_end = shot["t"]
            reason = oc
        # truncate the flight tail: ball vanishes 0.4 s after the ending event (or after its next bounce)
        t_cut = t_end + 0.4
        if oc in ("fault_two_bounce", "fault_nvz"):
            t_cut = (b[0][0] + 0.4) if b else fl.t[-1]
        shot["t_next"] = min(t_cut, fl.t[-1])
        # opponents react / everybody stops
        for q in self.team_players_all():
            if q == shot["player_id"]:
                continue
            tr = self.tracks[q]
            tq = self.q(max(t_end, tr.last_t() + 0.3))
            if tq > tr.last_t():
                self._place_others_one(q, tq)
        return {"t_end": float(t_end), "reason": reason}

    def _place_others_one(self, q, t):
        tr = self.tracks[q]
        dt = t - tr.last_t()
        goal = self._goal(q, t)
        cur = tr.last_xy()
        delta = goal - cur
        dist = float(np.linalg.norm(delta))
        if dist <= 2.4 * dt:
            tr.add(t, goal[0], goal[1], set_=True)
        else:
            npos = cur + delta / dist * 2.4 * dt * 0.9
            tr.add(t, npos[0], npos[1], set_=True)


def generate(cfg: SimConfig) -> MatchSim:
    return MatchGenerator(cfg).run()
