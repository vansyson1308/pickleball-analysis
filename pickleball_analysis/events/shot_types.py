"""Shot types (SPEC 5.7; ACCEPTANCE M4 round 3 A): every shot after the serve and the return typed from its own flight
and the court, after the outcome stage has numbered the shots. Nothing else changes: no contact, event or rally.

The flight is the physics fit (SPEC 5.5, `physics.flights.physical_arcs`: gravity and drag) of the ball between the
contact candidates - `physics.flights.reconstruct`'s own fits, reused (Answer 41), from which the shots' `speed_out`
comes; a decoded hit's own candidate gives its outgoing and incoming fit:
- launch: the outgoing fit's vertical velocity at the contact (descending launch < 0);
- apex and landing: the outgoing fit carried forward to the floor (a ball taken before it lands, or leaving the
  picture rising, still has its apex and its landing);
- incoming speed: the incoming fit's speed at the contact; the hitter's feet from the players table.
A shot after the return without a fitted flight is typed from ground evidence (`typed_2d`, M5 round 3, `ground_flight`):
the hitter's feet, its landing (the first bounce's floor point) or, volleyed, the next hitter's feet, and the time in
between, as a drag-free flight from `shots.typed_2d_contact_z_m` (shorter than a drop from there: a high contact);
without that evidence its values stay unknown. The rules are SPEC 5.7's with `shots.*` thresholds, resolved
in the order serve, return, overhead, lob, speedup, reset, dink, drop, drive (QC's reading of the overlaps, ACCEPTANCE
M4 tests). Each rule is true, false or cannot be told from the evidence; the first true rule types the shot, and a rule
that cannot be told before it makes the shot `unknown` (an earlier type might apply).
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..config import Config
from ..geometry import COURT_WIDTH_M, NET_Y_M, NVZ_DEPTH_M, net_height_at
from ..physics.ball3d import GRAVITY

G = float(-GRAVITY[2])


def _tri(terms) -> list:
    return [None if t is None else bool(t) for t in terms]  # numpy booleans are not False by identity


def _and(*terms):
    """Three-valued and: False wins, then None (cannot tell), else True."""
    terms = _tri(terms)
    return False if False in terms else None if None in terms else True


def _or(*terms):
    """Three-valued or: True wins, then None, else False."""
    terms = _tri(terms)
    return True if True in terms else None if None in terms else False


def _cmp(value, test) -> bool | None:
    return None if value is None or not np.isfinite(value) else bool(test(value))


def _in_nvz(side: int, x, y, beyond: float = 0.0) -> bool | None:
    """The point lies in the NVZ of half `side` (0 near, 1 far), up to `beyond` metres past its line."""
    if x is None or not np.isfinite(x):
        return None
    d = NET_Y_M - y if side == 0 else y - NET_Y_M  # metres from the net into that half
    return bool(0.0 <= x <= COURT_WIDTH_M and 0.0 <= d <= NVZ_DEPTH_M + beyond)


def carried(fit, t: float) -> dict:
    """The outgoing fit from the contact at t carried to the floor: launch vertical velocity, apex, landing. The
    search runs to twice the drag-free floor time (drag only shortens the flight)."""
    state = fit.at(np.array([t]))[0]
    vz, z = float(state[5]), max(float(state[2]), 0.0)
    horizon = 2 * (max(vz, 0.0) + np.sqrt(vz**2 + 2 * G * z)) / G
    path = fit.at(t + np.linspace(0.0, horizon, 400))
    down = np.flatnonzero((path[1:, 2] <= 0) & (path[:-1, 2] > 0))
    end = int(down[0]) + 1 if len(down) else len(path)
    land = None
    if len(down):
        a, b = path[end - 1], path[end]
        f = a[2] / (a[2] - b[2])
        land = (float(a[0] + f * (b[0] - a[0])), float(a[1] + f * (b[1] - a[1])))
    over = path[:end][(path[:end, 1] >= NET_Y_M) != (path[0, 1] >= NET_Y_M)]  # past the net: over the opponent's side
    return dict(vz0=vz, apex=float(path[:end, 2].max()), land=land, opp=float(over[:, 2].max()) if len(over) else None)


def fast_in(fl: dict, bound: float | None, limit: float) -> bool | None:
    """The incoming ball at least `limit` m/s: the incoming fit's speed, never above the bounds (the energy bound and the
    speed the ball reached a bounce just before the contact with: a fit above them is not physical). Without a fit the
    bounds can only rule a fast ball out."""
    caps = [b for b in (bound, fl.get("speed_in_max")) if b is not None]
    cap = min(caps) if caps else None
    if fl["speed_in"] is not None:
        return bool(min([fl["speed_in"], *caps]) >= limit)
    return False if cap is not None and cap < limit else None


def energy_bound(before, fl_before: dict) -> float | None:
    """The fastest the previous shot's ball can arrive: its launch speed with the fall from its apex to the floor."""
    if before is None or not np.isfinite(before.speed_out):
        return None
    top = fl_before["apex"] if fl_before["apex"] is not None else before.contact_z
    return None if not np.isfinite(top) else float(np.sqrt(before.speed_out**2 + 2 * G * max(top, 0.0)))


def classify(shot, fl: dict, feet_y: float | None, prev: list[str], cfg: Config, bound: float | None = None) -> str:
    """One shot's SPEC type, or `unknown`. `fl`: launch `vz0`, `apex`, `land` and incoming `speed_in` (None where no
    fit); `prev` are the rally's earlier types, last last; `bound` the energy bound on the incoming speed."""
    if shot.idx == 1:
        return "serve"
    if shot.idx == 2:
        return "return"
    s = cfg.shots
    cy = shot.contact_y if np.isfinite(shot.contact_y) else feet_y
    if cy is None or not np.isfinite(cy):
        return "unknown"
    side = int(cy >= NET_Y_M)
    behind = abs(cy - NET_Y_M) - NVZ_DEPTH_M  # > 0: behind the hitter's own NVZ line
    speed, cz, apex = shot.speed_out, shot.contact_z, fl["apex"]
    landing = fl["land"] or (None, None)
    lands_nvz = _in_nvz(1 - side, *landing)
    lands_near = _in_nvz(1 - side, *landing, beyond=s.drop_landing_beyond_nvz_m)
    soft = _cmp(speed, lambda v: v < s.reset_max_speed_mps)
    at_line = None if feet_y is None else abs(feet_y - NET_Y_M) <= NVZ_DEPTH_M + cfg.kitchen.at_line_max_m
    last = prev[-s.speedup_prev_dinks :]
    dinks = (False if len(last) < s.speedup_prev_dinks or any(p not in ("dink", "unknown") for p in last)
             else True if all(p == "dink" for p in last) else None)  # fmt: skip
    low = _and(_cmp(cz, lambda z: z < s.reset_low_contact_z_m), None if at_line is None else not at_line)
    rules = [
        ("overhead", _and(_cmp(cz, lambda z: z >= s.overhead_min_contact_z_m), _cmp(fl["vz0"], lambda v: v < 0))),
        ("lob", _cmp(apex, lambda a: a >= s.lob_min_apex_m)),
        ("speedup", _and(dinks, _cmp(speed, lambda v: v >= s.speedup_min_speed_mps))),
        ("reset", _and(soft, lands_nvz, _or(fast_in(fl, bound, s.reset_incoming_min_speed_mps), low))),
        ("dink", _and(abs(behind) <= s.dink_contact_max_from_nvz_m, lands_nvz,
                      _cmp(speed, lambda v: v < s.dink_max_speed_mps))),
        ("drop", _and(behind > s.drop_contact_min_behind_nvz_m, lands_near, _cmp(apex, lambda a: a < s.drop_max_apex_m),
                      _cmp(speed, lambda v: v < s.drop_max_speed_mps))),
        ("drive", _and(_cmp(speed, lambda v: v >= s.drive_min_speed_mps), _cmp(apex, lambda a: a < s.drive_max_apex_m))),
    ]  # fmt: skip
    for name, verdict in rules:
        if verdict is None:
            return "unknown"
        if verdict:
            return name
    return "unknown"


def flights(events: pd.DataFrame, candidates: pd.DataFrame, arcs) -> dict:
    """Per decoded hit frame: the physics fit's launch, apex, landing and incoming speed. `arcs` are `reconstruct`'s
    own fits (`keep_arcs`) between its input candidates `candidates` (rows in order: `contact_id` - 1; Answer 41).
    Only the fits reconstruct keeps (valid, not off the court); the bounce cap only after a decoded bounce."""
    cands = candidates.reset_index(drop=True)
    out_fit, in_fit, ending = {}, {}, {}
    for arc in arcs:
        if arc.right is not None:
            ending[arc.right] = arc
        if arc.fit is None or not arc.valid or arc.outside:  # reconstruct's own filter: no off-court flight
            continue
        if arc.left is not None:
            out_fit[arc.left] = arc.fit
        if arc.right is not None:
            in_fit[arc.right] = arc.fit
    bounces = {json.loads(a)["contact_id"] - 1 for a in events.loc[events.type == "bounce", "attrs"]}  # decoded
    result = {}
    for e in events[events.type == "hit"].itertuples():
        i = json.loads(e.attrs)["contact_id"] - 1
        fl = dict(vz0=None, apex=None, land=None, speed_in=None, speed_in_max=None)
        if i in out_fit:
            fl |= carried(out_fit[i], float(e.t))
        if i in in_fit:
            fl["speed_in"] = float(np.linalg.norm(in_fit[i].at(np.array([float(e.t)]))[0, 3:]))
        b = ending[i].left if i in ending else None  # a bounce candidate just before the contact
        if b is not None and b in bounces and b in in_fit:
            fl["speed_in_max"] = float(np.linalg.norm(in_fit[b].at(np.array([float(cands.t[b])]))[0, 3:]))
        result[int(e.frame)] = fl
    return result


def ground_flight(shot, nxt, xy: pd.DataFrame, z0: float, speed_in) -> tuple[dict, float] | None:
    """typed_2d: a shot's launch, apex and speed from its ground evidence (module docstring), or None without it."""
    seen, bounced = lambda s: (s.frame, s.player_id) in xy.index, np.isfinite(shot.bounce_t)  # noqa: E731
    volley = nxt is not None and seen(nxt) and nxt.idx == shot.idx + 1 and nxt.team != shot.team  # taken next, in order
    if not seen(shot) or not (bounced or volley and nxt.get("is_volley") is not False):  # bounced before it: unknown
        return None
    end, z1 = ((shot.bounce_x, shot.bounce_y), 0.0) if bounced else (tuple(xy.loc[(nxt.frame, nxt.player_id)]), z0)
    dt = (shot.bounce_t if bounced else nxt.t) - shot.t
    if not dt > 0:
        return None
    vz, (fx, fy) = (z1 - z0 + G * dt**2 / 2) / dt, xy.loc[(shot.frame, shot.player_id)]
    fl = dict(vz0=vz, apex=z0 + max(vz, 0.0) ** 2 / (2 * G), land=end if bounced else None, speed_in=speed_in)
    return fl, float(np.hypot(np.hypot(end[0] - fx, end[1] - fy) / dt, vz))


def shot_types(shots: pd.DataFrame, players: pd.DataFrame, fl_by_frame: dict, cfg: Config, flags: bool = False):
    """The shots' `shot_type` column: every rally in shot order (serve and return by index); shots outside a rally keep
    theirs. `fl_by_frame`: `flights()` per hit frame. With `flags`, also the shots typed from ground evidence (a type,
    not `unknown`)."""
    s, xy = cfg.shots, players.drop_duplicates(["frame", "player_id"]).set_index(["frame", "player_id"])[["x", "y"]]
    empty = dict(vz0=None, apex=None, land=None, speed_in=None)
    shots = shots.assign(**{c: shots.get(c, np.nan) for c in ("bounce_x", "bounce_y", "bounce_t")})  # outcome stage
    types, flat = pd.Series("unknown", index=shots.index, dtype=object), pd.Series(False, index=shots.index)
    for _, rally in shots[shots.rally_id > 0].sort_values(["rally_id", "idx", "t"]).groupby("rally_id", sort=False):
        prev, rows, (before, fl_before, speed_in) = [], list(rally.iterrows()), (None, empty, None)
        for k, (i, shot) in enumerate(rows):
            fy = None if (v := xy.y.get((shot.frame, shot.player_id))) is None or not np.isfinite(v) else float(v)
            fl = fl_by_frame.get(int(shot.frame), empty)
            bound = energy_bound(before, fl_before) if before is not None and shot.idx == before.idx + 1 else None
            fitted = np.isfinite(shot.speed_out) and not s.withhold_fits  # the switch: a test-only config
            fl = fl if fitted else empty  # reconstruct gave this shot no fitted flight
            own = (shot if fitted else pd.Series({**shot, "speed_out": np.nan}, name=i), fl)  # its bound: fitted only
            nxt = rows[k + 1][1] if k + 1 < len(rows) else None
            ground = None if fitted else ground_flight(shot, nxt, xy, s.typed_2d_contact_z_m, speed_in)
            if ground is not None and shot.idx >= 3:  # the serve's and the return's give the next one's speed in
                fl, flat[i] = ground[0], True  # a flight shorter than a drop from the assumed height: from above it
                cz = s.overhead_min_contact_z_m if fl["vz0"] < 0 else s.typed_2d_contact_z_m
                shot = pd.Series({**shot, "speed_out": ground[1], "contact_y": np.nan, "contact_z": cz}, name=i)
            types[i] = classify(shot, fl, fy, prev, cfg, bound)
            prev.append(types[i])
            before, fl_before = own
            speed_in = float(shot.speed_out) if fitted else ground[1] if ground is not None else None
    types = types.where(shots.rally_id > 0, shots.shot_type.where(shots.rally_id <= 0))
    return (types, flat & (types != "unknown")) if flags else types


ATTACKS = ("speedup", "overhead", "drive")  # an answer that converts a pop-up
ERRORS = ("error_net", "error_out", "error_double_bounce", "fault_two_bounce", "fault_nvz")


def shot_columns(shots: pd.DataFrame, players: pd.DataFrame, fl_by_frame: dict, cfg: Config) -> pd.DataFrame:
    """SPEC v2.13 §4.2 columns of the typed shots (null where they do not apply or cannot be told; v2.14 readings):
    - attack_height: a speedup's contact above or below the net's height there;
    - popup: a soft shot (speed_out < shots.popup_max_speed_mps) from the third shot on whose fitted flight stands at
      least shots.popup_height_m + shots.popup_margin_m high over the opponent's side, wherever it lands; False under
      popup_height_m - popup_margin_m or never over his side; null between (SPEC v2.20, Answer 70: within the fit's
      error of the line), and when not soft, the serve or the return, or without a fit;
    - popup_converted: the opponent's next shot of a pop-up is a speedup / overhead / drive that won (its outcome) or drew
      an error (the reply's outcome); an answer of no known team is no opponent's;
    - receivers_at_line: on shot 3, both opponents' feet in §3's line zone at the contact: within kitchen.at_line_max_m
      behind their NVZ line, the NVZ included (null unless two of them are seen at that frame)."""
    s, line, h, mg = cfg.shots, cfg.kitchen.at_line_max_m, cfg.shots.popup_height_m, cfg.shots.popup_margin_m
    lo, hi = round(h - mg, 9), round(h + mg, 9)  # the bounds as written (0.9, 1.3 m), not their binary sums
    names = ("attack_height", "popup", "popup_converted", "receivers_at_line")
    out = pd.DataFrame({c: pd.Series([None] * len(shots), index=shots.index, dtype=object) for c in names})
    seen = players.set_index("frame")[["player_id", "team", "y"]]
    for _, rally in shots[shots.rally_id > 0].sort_values(["rally_id", "idx", "t"]).groupby("rally_id", sort=False):
        rows = list(rally.itertuples())
        for k, shot in enumerate(rows):
            i, fl = shot.Index, fl_by_frame.get(int(shot.frame), {})
            if shot.shot_type == "speedup" and np.isfinite(shot.contact_z) and np.isfinite(shot.contact_x):
                out.at[i, "attack_height"] = "above" if shot.contact_z > net_height_at(shot.contact_x) else "below"
            soft = np.isfinite(shot.speed_out) and shot.speed_out < s.popup_max_speed_mps and shot.idx >= 3
            if soft and fl.get("apex") is not None:  # o: the flight's height over the opponent's side
                o = fl["opp"]
                out.at[i, "popup"] = False if o is None or o < lo else True if o >= hi else None
            if out.at[i, "popup"] is True:
                nxt, reply = (rows[k + j] if k + j < len(rows) else None for j in (1, 2))
                theirs = nxt is not None and isinstance(nxt.team, str) and nxt.team != shot.team  # F-v2-64: NaN
                attack = theirs and nxt.shot_type in ATTACKS
                drew = reply is not None and reply.outcome in ERRORS
                out.at[i, "popup_converted"] = bool(attack and (nxt.outcome == "winner" or drew))
            third = shot.idx == 3 and isinstance(shot.team, str) and shot.frame in seen.index  # its receivers known
            here = seen.loc[[shot.frame]] if third else seen.iloc[0:0]
            ys = here[here.team.notna() & (here.team != shot.team)].drop_duplicates("player_id").y.to_numpy(float)
            if len(ys) >= 2:
                out.at[i, "receivers_at_line"] = bool((np.abs(ys - NET_Y_M) <= NVZ_DEPTH_M + line).all())
    return out
