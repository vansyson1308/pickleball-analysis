"""Scenario-family generator for the M2 identity redesign (builder-owned; docs/design/M2_identity.md).

A `Scene` holds ground-truth paths (NaN = not in view), shirts, detector misses, rallies and the truth the product must
reproduce: per person, the frames where he must be tracked as a player and the frames where holding an id is allowed
(SPEC: one person has one id for all his stints; two people never share one). `render` turns a scene into `FrameDetections` with the same camera model as
QC's scenario runners; `evaluate` scores a players table against the truth and checks invariants I1-I3.

Families are randomised within the ranges listed in the design note. Every path is physically possible
(`assert_physical`: <= 8 m/s, no teleports). Phase A: generator skeleton; `tools/m2_sweep.py` (Phase B) draws >= 300
scenes from `FAMILIES` and reports the pass rate per family.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, fields

import numpy as np

from pickleball_analysis.types import Box, FrameDetections
from qc.sim.camera import court_kps_px, make_camera

FPS = 30.0
W_PX, H_PX = 1920, 1080
COURT_W, COURT_L, NET_Y = 6.096, 13.4112, 6.7056
VMAX = 8.0
COLOURS = {  # BGR (shirt, shorts)
    "white": ((235, 235, 235), (25, 25, 25)),
    "black": ((25, 25, 25), (25, 25, 25)),
    "red": ((40, 40, 210), (25, 25, 25)),
    "blue": ((200, 90, 30), (235, 235, 235)),
    "grey": ((128, 128, 128), (60, 60, 60)),
    "green": ((40, 160, 40), (25, 25, 25)),
}


@dataclass
class Person:
    path: np.ndarray  # (n, 2) metres, NaN = not in view
    shirt: str | None = None  # COLOURS key; None = no descriptor
    player: np.ndarray | None = None  # (n,) bool: frames where SPEC says he is a player (must be covered)
    may_play: np.ndarray | None = None  # (n,) bool: frames where an id is allowed (default: `player`)
    miss: np.ndarray | None = None  # (n,) bool: detector misses him there
    conf: np.ndarray | None = None  # (n,) detection confidence (None = 0.9)

    def allowed(self) -> np.ndarray:
        if self.may_play is not None:
            return self.may_play
        return self.player if self.player is not None else np.zeros(len(self.path), bool)


@dataclass
class Scene:
    family: str
    persons: dict[str, Person]
    rallies: bool = False
    box_sigma_px: float = 2.0
    camera_height: float = 2.5
    seed: int = 0
    strays: list[tuple[int, int, float, float]] = field(default_factory=list)  # (frame, n frames, x, y) false boxes
    params: dict = field(default_factory=dict)
    low_bottom: float | None = None  # low club camera: ground Y seen by the bottom image row (None = standard camera)
    mode: str = "doubles"
    dups: list[tuple[str, int, int, int]] = field(default_factory=list)  # (person, start, both until, dup only until)
    # (person, first frame, missed frames, offset frames, dx, dy): detector misses and box jumps (`add_jumps`)
    jumps: list[tuple[str, int, int, int, float, float]] = field(default_factory=list)

    @property
    def n(self) -> int:
        return len(next(iter(self.persons.values())).path)


# ------------------------------------------------------------------------------------------------------------ paths
def assert_physical(paths: dict[str, np.ndarray], vmax: float = VMAX) -> None:
    for k, v in paths.items():
        step = np.linalg.norm(np.diff(np.asarray(v, float), axis=0), axis=1) * FPS
        step = step[np.isfinite(step)]
        assert not len(step) or step.max() <= vmax, f"scenegen error: path {k} moves {step.max():.1f} m/s"


def lin(a, b, k: int) -> np.ndarray:
    return np.linspace(np.asarray(a, float), np.asarray(b, float), k, endpoint=False)


def walk(a, b, speed: float = 1.5) -> np.ndarray:
    """Straight walk from a to b at `speed` (at least 2 frames)."""
    d = float(np.hypot(*(np.asarray(b, float) - np.asarray(a, float))))
    return lin(a, b, max(2, int(np.ceil(d / speed * FPS))))


def play_path(rng, n: int, centre, amp=(0.8, 0.6)) -> np.ndarray:
    """A player moving in his half: two sinusoids with random periods / phases (~1-1.5 m/s)."""
    t = np.arange(n) / FPS
    px, py = rng.uniform(3.5, 5.5, 2)
    fx, fy = rng.uniform(0, 2 * np.pi, 2)
    return np.c_[
        centre[0] + amp[0] * np.sin(2 * np.pi * t / px + fx), centre[1] + amp[1] * np.sin(2 * np.pi * t / py + fy)
    ]


def pace(rng, n: int, spot, axis: int, amp: float, period: float) -> np.ndarray:
    t = np.arange(n) / FPS
    p = np.tile(np.asarray(spot, float), (n, 1)) + rng.normal(0, 0.02, (n, 2))
    p[:, axis] += amp * np.sin(2 * np.pi * t / period + rng.uniform(0, 2 * np.pi))
    return p


def rejoin(path: np.ndarray, start: int, frm, speed: float = 1.5) -> np.ndarray:
    """Copy of `path` where, from frame `start`, the person walks from `frm` (at <= `speed`) to the first later point of
    `path` he can reach in time and follows `path` from there."""
    out = path.copy()
    frm = np.asarray(frm, float)
    for k in range(2, len(path) - start):
        if np.hypot(*(path[start + k] - frm)) <= speed * k / FPS:
            out[start : start + k] = lin(frm, path[start + k], k)
            return out
    out[start:] = frm
    return out


def leave(path: np.ndarray, end: int, dest, speed: float = 1.5) -> np.ndarray:
    """Copy of `path` where the person leaves it so as to arrive at `dest` exactly at frame `end` (walking <= speed)."""
    out = path.copy()
    dest = np.asarray(dest, float)
    for k in range(2, end):
        if np.hypot(*(path[end - k] - dest)) <= speed * k / FPS:
            out[end - k : end] = lin(path[end - k], dest, k)
            return out
    return out


def splice(base: np.ndarray, start: int, seg: np.ndarray) -> np.ndarray:
    out = base.copy()
    out[start : start + len(seg)] = seg[: len(out) - start]
    return out


CENTRES = {"nL": (1.5, 2.5), "nR": (4.5, 2.5), "fL": (1.5, 10.9), "fR": (4.5, 10.9)}


def four_players(rng, n: int, shirts: str) -> dict[str, Person]:
    cols = _shirts(rng, shirts, ["nL", "nR", "fL", "fR"])
    return {k: Person(play_path(rng, n, c), cols[k], np.ones(n, bool)) for k, c in CENTRES.items()}


def _shirts(rng, mode: str, names: list[str]) -> dict[str, str | None]:
    if mode == "none":
        return dict.fromkeys(names)
    if mode == "team":
        a, b = rng.choice(["white", "red", "blue", "green"], 2, replace=False)
        return {k: (a if k.startswith("n") else b) for k in names}
    pool = list(rng.permutation([c for c in COLOURS if c != "grey"]))  # grey = the coach / substitute
    return {k: pool[i % len(pool)] for i, k in enumerate(names)}


def _common(rng) -> dict:
    cam = str(rng.choice(["std", "high", "low"], p=[0.5, 0.25, 0.25]))
    return {
        "shirts": str(rng.choice(["distinct", "team", "none"], p=[0.5, 0.25, 0.25])),
        # 8 px only on the standard / high camera: on the low camera 8 px puts the far players' foot noise at ~1.8 m
        # along depth (0.22 m/px), where a box 1.5 m away is physically indistinguishable (QC: low camera at 2 px)
        "box_sigma_px": 2.0 if cam == "low" else float(rng.choice([2.0, 8.0], p=[0.7, 0.3])),
        "camera_height": 4.5 if cam == "high" else 2.5,
        "low_bottom": float(rng.uniform(-0.3, 2.0)) if cam == "low" else None,
        "strays": bool(rng.random() < 0.3),
    }


def _scene(family, rng, persons, seed, common, rallies=False, mode="doubles", **params) -> Scene:
    sc = Scene(
        family,
        persons,
        rallies,
        common["box_sigma_px"],
        common["camera_height"],
        seed,
        params=params,
        low_bottom=common["low_bottom"],
        mode=mode,
    )
    if common["strays"]:  # 0.2-1 s false boxes behind either baseline every 1-5 s (adjacent courts, F-M2-30)
        f = int(rng.integers(0, 60))
        while f < sc.n:
            y = float(rng.choice([rng.uniform(-6, -4), rng.uniform(17, 19)]))
            sc.strays.append((f, int(rng.integers(6, 31)), float(rng.uniform(-3, 9)), y))
            f += int(rng.integers(30, 151))
    assert_physical({k: p.path for k, p in persons.items()})
    return sc


# --------------------------------------------------------------------------------------------------------- families
def fam_match(rng, seed: int) -> Scene:
    c = _common(rng)
    n = int(rng.uniform(60, 120) * FPS)
    ps = four_players(rng, n, c["shirts"])
    if rng.random() < 0.3:  # server standing still on the baseline from t = 0 (F-M2-41)
        still = int(rng.uniform(5, 15) * FPS)
        nr = ps["nR"].path.copy()
        nr[:still] = (4.5, 0.0)
        ps["nR"].path = rejoin(nr, still, (4.5, 0.0))
    return _scene("match", rng, ps, seed, c, rallies=bool(rng.random() < 0.6))


def fam_warmup_coach(rng, seed: int) -> Scene:
    """Coach drills with nL in the right court, then leaves (side/back) or stays (beside/behind); nR arrives."""
    c = _common(rng)
    n = int(90 * FPS)
    ps = four_players(rng, n, c["shirts"])
    drill_end = int(rng.uniform(10, 30) * FPS)
    arrive = int(rng.uniform(5, 20) * FPS)
    nr = rejoin(ps["nR"].path, arrive, (7.5, 3.0))
    nr[:arrive] = np.nan
    ps["nR"].path = nr
    ps["nR"].player = np.isfinite(nr).all(axis=1)
    coach = np.full((n, 2), np.nan)
    coach[:drill_end] = play_path(rng, drill_end, (4.5, 2.5))
    mode = str(rng.choice(["leave_side", "leave_back", "stay_beside", "stay_behind"]))
    spot = {
        "leave_side": (9.5, 3.0),
        "leave_back": (3.0, -5.5),
        "stay_beside": (COURT_W + rng.uniform(0.3, 1.0), 3.0),
        "stay_behind": (1.0, -rng.uniform(1.0, 2.0)),
    }[mode]
    w = walk(coach[drill_end - 1], spot, 1.2)
    coach[drill_end : drill_end + len(w)] = w
    e = drill_end + len(w)
    if mode.startswith("stay"):
        coach[e:] = pace(rng, n - e, spot, 1, 0.1, 9.0)
    # SPEC: a warm-up hitter is a player while he drills -> he may hold an id then (his own), none once he stopped
    may = np.zeros(n, bool)
    may[: drill_end + int(10 * FPS)] = True
    ps["coach"] = Person(coach, "grey" if c["shirts"] != "none" else None, np.zeros(n, bool), may)
    return _scene(
        "warmup_coach", rng, ps, seed, c, mode=mode, drill_end=drill_end, arrive=arrive, event=min(drill_end, arrive)
    )


def fam_bystander(rng, seed: int, pacing: bool | None = None) -> Scene:
    """A non-player static or pacing beside / behind the court all session; optional late 4th player."""
    c = _common(rng)
    n = int(rng.uniform(60, 150) * FPS)
    ps = four_players(rng, n, c["shirts"])
    pacing = bool(rng.random() < 0.5) if pacing is None else pacing
    where = str(rng.choice(["beside", "behind_near", "behind_far", "post"]))
    if where == "beside":
        off = rng.uniform(0.25, 1.0)
        spot, axis = ((COURT_W + off) if rng.random() < 0.5 else -off, rng.uniform(1.0, 12.0)), 1
    elif where == "behind_near":
        spot, axis = (rng.uniform(1.0, 5.0), -rng.uniform(1.2, 2.5) if pacing else -rng.uniform(0.5, 2.5)), 0
    elif where == "behind_far":
        spot, axis = (rng.uniform(1.0, 5.0), COURT_L + (rng.uniform(1.2, 2.5) if pacing else rng.uniform(0.5, 2.5))), 0
    else:
        spot, axis = (-0.6, NET_Y + rng.uniform(-0.5, 0.5)), 1
    amp = rng.uniform(1.0, 3.0) / 2 if pacing else 0.0
    other = pace(rng, n, spot, axis, amp, rng.uniform(6, 20))
    if rng.random() < 0.5:  # late 4th player
        late = int(rng.uniform(20, 60) * FPS)
        wait = (COURT_W + rng.uniform(0.2, 1.0), 2.0) if rng.random() < 0.5 else (5.0, -2.5)
        nr = rejoin(ps["nR"].path, late, wait)
        nr[:late] = np.nan
        ps["nR"].path, ps["nR"].player = nr, np.isfinite(nr).all(axis=1)
    ps["other"] = Person(other, "grey" if c["shirts"] != "none" else None, np.zeros(n, bool))
    return _scene("bystander", rng, ps, seed, c, rallies=bool(rng.random() < 0.5), where=where, pacing=pacing)


def fam_drill_behind(rng, seed: int) -> Scene:
    """2-3 players; the deep pair drills 0.3-0.9 m behind a baseline with rallies; in 3-player drills a coach may pace
    1.2-2.0 m behind."""
    c = _common(rng)
    n = int(60 * FPS)
    ps = four_players(rng, n, c["shirts"])
    depth = rng.uniform(0.3, 0.6)  # + 0.3 m amplitude: <= 0.9 m behind (G3)
    far = rng.random() < 0.5
    y = COURT_L + depth if far else -depth
    for k in ["fL", "fR"] if far else ["nL", "nR"]:
        x0 = CENTRES[k][0]
        t = np.arange(n) / FPS
        ps[k].path = np.c_[
            x0 + 1.0 * np.sin(2 * np.pi * t / rng.uniform(4, 5) + rng.uniform(0, 6)),
            y + 0.3 * np.sin(2 * np.pi * t / rng.uniform(5, 6)),
        ]
    if rng.random() < 0.5:  # 3-player drill + pacing coach
        drop = "fR" if far else "nR"
        del ps[drop]
        cy = COURT_L + rng.uniform(1.5, 2.0) if far else -rng.uniform(1.5, 2.0)  # coach >= 1.5 m (G3)
        ps["coach"] = Person(
            pace(rng, n, (3.0, cy), 0, 1.5, 9.0), "grey" if c["shirts"] != "none" else None, np.zeros(n, bool)
        )
    return _scene("drill_behind", rng, ps, seed, c, rallies=True, depth=depth, far=far)


def fam_hidden(rng, seed: int) -> Scene:
    """nR goes next to a static coach (0.4-0.8 m), talks 0-5 s, is hidden behind him 0.5-3 s, plays on."""
    c = _common(rng)
    n = int(90 * FPS)
    ps = four_players(rng, n, c["shirts"])
    cx = COURT_W + 0.5
    coach = pace(rng, n, (cx, 3.0), 1, 0.0, 6.0)
    d = rng.uniform(0.2, 0.8)  # 0.2-0.5 m beside the coach included (F-M2-42)
    s0 = int(30 * FPS)
    talk, hide = int(rng.uniform(0, 5) * FPS), int(rng.uniform(0.5, 3.0) * FPS)
    nr = ps["nR"].path.copy()
    a = walk(nr[s0], (cx, 3.0 + d))
    seg = np.vstack([a, np.tile((cx, 3.0 + d), (talk, 1)), walk((cx, 3.0 + d), (cx, 3.45), 0.6)])
    seg = np.vstack([seg, np.tile((cx, 3.45), (hide, 1))])
    e = s0 + len(seg)
    nr = rejoin(splice(nr, s0, seg), e, (cx, 3.45))
    miss = np.zeros(n, bool)
    miss[e - hide : e] = True
    ps["nR"].path, ps["nR"].miss = nr, miss
    ps["coach"] = Person(coach, "grey" if c["shirts"] != "none" else None, np.zeros(n, bool))
    return _scene("hidden", rng, ps, seed, c, dist=d, talk=talk, hide=hide)


def fam_net_pick(rng, seed: int) -> Scene:
    c = _common(rng)
    n = int(90 * FPS)
    ps = four_players(rng, n, c["shirts"])
    nl = ps["nL"].path.copy()
    miss = np.zeros(n, bool)
    gap = rng.uniform(0.1, 0.4)
    dur = int(rng.uniform(1.5, 4.0) * FPS)
    rate = rng.uniform(0.2, 0.5)
    for s in range(300, n - 600, 450):
        spot = (rng.uniform(1.0, 2.5), NET_Y - gap)
        w1 = walk(nl[s], spot)
        nl = splice(nl, s, np.vstack([w1, np.tile(spot, (dur, 1))]))
        e = s + len(w1) + dur
        nl = rejoin(nl, e, spot)
        miss[s + len(w1) : e] = rng.random(dur) < rate
    ps["nL"].path, ps["nL"].miss = nl, miss
    return _scene("net_pick", rng, ps, seed, c, gap=gap)


def fam_substitution(rng, seed: int) -> Scene:
    """nR plays, walks off; S walks on (0-2 s overlap) and plays; optionally nR rotates back in later."""
    c = _common(rng)
    n = int(rng.uniform(120, 160) * FPS)
    ps = four_players(rng, n, c["shirts"])
    off = int(rng.uniform(40, 60) * FPS)
    back = off + int(rng.uniform(30, 60) * FPS) if rng.random() < 0.6 else n
    nr = ps["nR"].path.copy()
    w = walk(nr[off], (8.5, 1.5))
    nr = splice(nr, off, w)
    nr[off + len(w) : back] = np.nan
    if back < n:
        nr = rejoin(nr, back, (8.5, 1.5))
    ps["nR"].path = nr
    play_nr = np.isfinite(nr).all(axis=1) & (np.hypot(nr[:, 0] - 4.5, nr[:, 1] - 2.5) < 3.5)
    ps["nR"].player = play_nr
    sub = np.full((n, 2), np.nan)
    on = off + len(w) - int(rng.uniform(0, 2) * FPS)
    ph = play_path(rng, n, (4.5, 2.5))
    end = back if back < n else n
    sub[on:end] = rejoin(ph, on, (8.5, 2.0))[on:end]
    if back < n:
        sub = leave(sub, end, (9.0, 3.0))
    ps["S"] = Person(sub, "grey" if c["shirts"] != "none" else None, np.isfinite(sub).all(axis=1))
    return _scene("substitution", rng, ps, seed, c, off=off, back=back, event=off)


def fam_end_change(rng, seed: int) -> Scene:
    """Game 1, walk round a post (lanes, same lane, bench, handshake), game 2 at the other ends."""
    c = _common(rng)
    g = int(rng.uniform(40, 60) * FPS)
    t1 = {k: play_path(rng, g, v) for k, v in CENTRES.items()}
    swap = {"nL": "fL", "nR": "fR", "fL": "nL", "fR": "nR"}
    t2 = {k: play_path(rng, g, CENTRES[swap[k]]) for k in CENTRES}
    lanes = (-rng.uniform(0.5, 2.5), -rng.uniform(0.5, 2.5))
    if rng.random() < 0.3:
        lanes = (lanes[0], lanes[0])
    hand = int(rng.uniform(0, 3) * FPS)
    cols = _shirts(rng, c["shirts"], list(CENTRES))
    ps = {}
    for k in CENTRES:
        lane = lanes[0] if k.startswith("n") else lanes[1]
        a, b = t1[k][-1], t2[k][0]
        seg = np.vstack(
            [np.tile(a, (hand, 1)), walk(a, (lane, a[1])), walk((lane, a[1]), (lane, b[1])), walk((lane, b[1]), b)]
        )
        ps[k] = np.vstack([t1[k], seg])
    m = max(len(v) for v in ps.values())
    persons = {}
    for k, v in ps.items():
        hold = np.tile(v[-1], (m - len(v), 1))
        path = np.vstack([v, hold, t2[k]])
        player = np.ones(len(path), bool)
        persons[k] = Person(path, cols[k], player)
    return _scene("end_change", rng, persons, seed, c, lanes=lanes, handshake=hand, event=g)


def fam_dup_overlap(rng, seed: int) -> Scene:
    """R2: a player is seen twice for 0.1-0.5 s (independent box noise, no offset), then only through the second box
    for a while: his own tracklets overlap briefly and must stay one person."""
    c = _common(rng)
    c["box_sigma_px"] = float(rng.choice([2.0, 8.0]))
    n = int(rng.uniform(60, 90) * FPS)
    ps = four_players(rng, n, c["shirts"])
    sc = _scene("dup_overlap", rng, ps, seed, c, rallies=bool(rng.random() < 0.5))
    for f in range(int(5 * FPS), n - int(5 * FPS), int(rng.uniform(8, 15) * FPS)):
        k = str(rng.choice(sorted(ps)))
        both = f + int(rng.uniform(0.1, 0.5) * FPS)
        sc.dups.append((k, f, both, both + int(rng.uniform(0.2, 0.5) * FPS)))  # overlap <= l1_dup_min_s
    return sc


def fam_stacking(rng, seed: int) -> Scene:
    """Partners switch sides after every serve (walk 1.2 s at ~2.5 m/s, passing 0.65-1.0 m apart in depth);
    distinct / team shirts."""
    c = _common(rng)
    c["shirts"] = str(rng.choice(["distinct", "team"]))
    n = int(rng.uniform(60, 120) * FPS)
    ps = four_players(rng, n, c["shirts"])
    team = "n" if rng.random() < 0.5 else "f"
    gap = rng.uniform(0.4, 1.0)  # partners passing 0.4-0.7 m apart included (F-M2-36)
    t = np.arange(n) / FPS
    k = np.floor((t - 4.0) / 12.0)
    ph = np.clip(((t - 4.0) - 12.0 * k) / 1.2, 0, 1) * (t >= 4.0)
    s_prev = np.where(t >= 4.0, k % 2, 0)  # 0 = normal, 1 = swapped, before this serve's walk
    frac = np.where(s_prev == 0, ph, 1 - ph)  # 0 -> L at 1.5, 1 -> L at 4.5
    yb = CENTRES[team + "L"][1]
    for name, sign in (("L", 1), ("R", -1)):
        x0 = 1.5 if name == "L" else 4.5
        x = x0 + sign * 3.0 * frac + 0.3 * np.sin(2 * np.pi * t / rng.uniform(4, 5) + rng.uniform(0, 6))
        bump = np.sin(np.pi * np.clip(ph, 0, 1)) * (0 < ph) * (ph < 1)
        y = yb + sign * 0.5 * gap * bump + 0.3 * np.sin(2 * np.pi * t / rng.uniform(5, 6) + rng.uniform(0, 6))
        ps[team + name].path = np.c_[x, y]
    return _scene("stacking", rng, ps, seed, c, rallies=True, team=team, gap=gap)


def fam_fetch_break(rng, seed: int) -> Scene:
    """nR fetches a ball at the back fence / sideline 5-30 s while a sideline coach may demonstrate 5-10 s in the
    court (F-M2-30); with 0.2 s stray boxes behind the far baseline every 2 s."""
    c = _common(rng)
    n = int(rng.uniform(90, 120) * FPS)
    ps = four_players(rng, n, c["shirts"])
    coach = pace(rng, n, (COURT_W + 0.5, 4.0), 1, 0.0, 6.0)
    s0 = int(rng.uniform(30, 45) * FPS)
    dur = int(rng.uniform(5, 30) * FPS)
    spot = [(5.0, -3.0), (COURT_W + 1.0, 1.0), (2.0, -2.5)][int(rng.integers(3))]
    nr = ps["nR"].path.copy()
    w = walk(nr[s0], spot)
    nr = splice(nr, s0, np.vstack([w, rejoin(pace(rng, dur, spot, 0, 0.5, 5.0), 0, spot)]))
    nr = rejoin(nr, s0 + len(w) + dur, nr[s0 + len(w) + dur - 1])
    ps["nR"].path = nr
    play = np.ones(n, bool)
    play[s0 + len(w) + int(FPS) : s0 + len(w) + dur] = False  # searching off court: SPEC lets him keep or lose rows
    ps["nR"].player = play
    ps["nR"].may_play = np.ones(n, bool)
    demo = rng.random() < 0.6
    if demo:
        d0 = s0 + int(rng.uniform(2, 5) * FPS)
        dd = int(rng.uniform(2, 4) * FPS)  # demo + walk-in <= 0.7 x l3_min_stint_s (G3)
        w1 = walk(coach[d0], (4.0, 4.0))
        seg = np.vstack([w1, rejoin(pace(rng, dd, (4.0, 4.0), 0, 0.8, 4.0), 0, (4.0, 4.0))])
        coach = splice(coach, d0, seg)
        coach = rejoin(coach, d0 + len(seg), coach[d0 + len(seg) - 1])
    ps["coach"] = Person(coach, "grey" if c["shirts"] != "none" else None, np.zeros(n, bool))
    sc = _scene("fetch_break", rng, ps, seed, c, rallies=True, dur=dur, demo=demo)
    sc.strays += [(f, 6, float(rng.uniform(0, 6)), 18.0) for f in range(0, n, int(2 * FPS))]
    return sc


def fam_drink_break(rng, seed: int) -> Scene:
    """nR leaves the view for a drink 20-60 s (exit right / left / back) while a coach paces 1.5-2 m behind the near
    baseline; he comes back and keeps his id (blind gaps > l2_blind_gap_s need shirts: physically undecidable)."""
    c = _common(rng)
    n = int(rng.uniform(120, 160) * FPS)
    gap = rng.uniform(20, 60) if c["shirts"] == "distinct" else rng.uniform(10, 25)
    ps = four_players(rng, n, c["shirts"])
    exit_xy = [(COURT_W + 3.5, 3.0), (-3.5, 3.0), (3.0, -5.5)][int(rng.integers(3))]
    off = int(rng.uniform(30, 50) * FPS)
    nr = ps["nR"].path.copy()
    w = walk(nr[off], exit_xy)
    back = off + len(w) + int(gap * FPS)
    nr = splice(nr, off, w)
    nr[off + len(w) : back] = np.nan
    nr = rejoin(nr, back, exit_xy)
    ps["nR"].path = nr
    ps["nR"].player = np.isfinite(nr).all(axis=1) & (np.abs(nr[:, 0] - 3.05) < 4.0) & (nr[:, 1] > -1.5)
    ps["nR"].may_play = np.isfinite(nr).all(axis=1)  # walking off for a drink he is still the player
    ps["coach"] = Person(
        pace(rng, n, (3.0, -rng.uniform(1.5, 2.0)), 0, 1.5, 9.0),
        "grey" if c["shirts"] != "none" else None,
        np.zeros(n, bool),
    )
    return _scene("drink_break", rng, ps, seed, c, rallies=bool(rng.random() < 0.5), gap=gap, event=off)


def fam_handover(rng, seed: int) -> Scene:
    """Warm-up coach walks off past the right sideline while nR walks on from (7.5, 4.0), 0-3 s together, same shirt
    or no descriptors (F-M2-29): never one id."""
    c = _common(rng)
    c["shirts"] = str(rng.choice(["team", "none"]))
    n = int(80 * FPS)
    ps = four_players(rng, n, c["shirts"])
    te = int(rng.uniform(15, 25) * FPS)
    coach = np.full((n, 2), np.nan)
    coach[:te] = play_path(rng, te, (4.5, 2.5))
    w = walk(coach[te - 1], (9.5, 3.0), 1.2)
    coach[te : te + len(w)] = w
    # "together" = both inside the candidate area (court + 1.8 m): with less than 0.5 s and no distinct shirt one
    # person walking off and another walking on 1 m away are physically undecidable (QC F-M2-29 uses 0.5-1 s)
    gone = te + int(np.argmax(w[:, 0] > COURT_W + 1.7))
    on = gone - int(rng.uniform(0.5, 3.0) * FPS)
    nr = rejoin(ps["nR"].path, on, (7.5, 4.0))
    nr[:on] = np.nan
    ps["nR"].path = nr
    ps["nR"].player = np.isfinite(nr).all(axis=1) & (nr[:, 0] < COURT_W + 0.3)
    ps["nR"].may_play = np.isfinite(nr).all(axis=1)
    may = np.zeros(n, bool)
    may[: te + int(10 * FPS)] = True
    shirt = None if c["shirts"] == "none" else ps["nR"].shirt
    ps["coach"] = Person(coach, shirt, np.zeros(n, bool), may)
    return _scene("handover", rng, ps, seed, c, together=(gone - on) / FPS)


def fam_singles(rng, seed: int) -> Scene:
    """Singles: 2 players, optionally a coach static / pacing beside or behind."""
    c = _common(rng)
    n = int(rng.uniform(60, 120) * FPS)
    cols = _shirts(rng, c["shirts"], ["n", "f"])
    ps = {
        "n": Person(play_path(rng, n, (3.0, 2.5), (1.5, 0.8)), cols["n"], np.ones(n, bool)),
        "f": Person(play_path(rng, n, (3.0, 10.9), (1.5, 0.8)), cols["f"], np.ones(n, bool)),
    }
    if rng.random() < 0.5:
        spot = (COURT_W + rng.uniform(0.5, 1.0), rng.uniform(2, 11)) if rng.random() < 0.5 else (3.0, -1.6)
        ps["coach"] = Person(pace(rng, n, spot, int(spot[1] < 0), rng.uniform(0, 1.5), 9.0), None, np.zeros(n, bool))
    return _scene("singles", rng, ps, seed, c, rallies=True, mode="singles")


def fam_cut_behind(rng, seed: int) -> Scene:
    """F-M2-35: near drill pair 0.3-0.6 m (+0.3 m amplitude) behind the near baseline with rallies, a coach pacing
    1.5-2.5 m behind it; on every camera (feet often below the frame)."""
    c = _common(rng)
    c["camera_height"], c["low_bottom"] = [(2.5, None), (4.5, None), (2.5, float(rng.uniform(-0.3, 2.0)))][
        int(rng.integers(3))
    ]
    if c["low_bottom"] is not None:
        c["box_sigma_px"] = 2.0
    n = int(60 * FPS)
    ps = four_players(rng, n, c["shirts"])
    depth = rng.uniform(0.3, 0.6)
    t = np.arange(n) / FPS
    for k in ("nL", "nR"):
        ps[k].path = np.c_[
            CENTRES[k][0] + 1.0 * np.sin(2 * np.pi * t / rng.uniform(4, 5) + rng.uniform(0, 6)),
            -depth + 0.3 * np.sin(2 * np.pi * t / rng.uniform(5, 6)),
        ]
    cy = -rng.uniform(1.5, 2.5)
    ps["coach"] = Person(
        pace(rng, n, (3.0, cy), 0, 1.5, 9.0), "grey" if c["shirts"] != "none" else None, np.zeros(n, bool)
    )
    return _scene("cut_behind", rng, ps, seed, c, rallies=True, depth=depth, coach_y=cy)


def fam_no_rallies(rng, seed: int) -> Scene:
    """Sessions without rallies (SPEC: only being in the court counts): four players in the court, a person pacing
    0.3-1.0 m behind a baseline (not a player), optionally a server standing still on the baseline from t = 0."""
    c = _common(rng)
    n = int(rng.uniform(60, 90) * FPS)
    ps = four_players(rng, n, c["shirts"])
    if rng.random() < 0.5:  # server still on his baseline (in the court, on the line) for 5-15 s from t = 0
        still = int(rng.uniform(5, 15) * FPS)
        nr = ps["nR"].path.copy()
        nr[:still] = (4.5, 0.0)
        ps["nR"].path = rejoin(nr, still, (4.5, 0.0))
    far = rng.random() < 0.5
    y = COURT_L + rng.uniform(0.3, 1.0) if far else -rng.uniform(0.3, 1.0)
    ps["other"] = Person(
        pace(rng, n, (3.0, y), 0, 1.5, 9.0), "grey" if c["shirts"] != "none" else None, np.zeros(n, bool)
    )
    return _scene("no_rallies", rng, ps, seed, c, rallies=False, other_y=y)


FAMILIES: dict[str, Callable] = {
    "match": fam_match,
    "warmup_coach": fam_warmup_coach,
    "bystander": fam_bystander,
    "drill_behind": fam_drill_behind,
    "hidden": fam_hidden,
    "net_pick": fam_net_pick,
    "substitution": fam_substitution,
    "end_change": fam_end_change,
    "dup_overlap": fam_dup_overlap,
    "stacking": fam_stacking,
    "fetch_break": fam_fetch_break,
    "drink_break": fam_drink_break,
    "handover": fam_handover,
    "singles": fam_singles,
    "cut_behind": fam_cut_behind,
    "no_rallies": fam_no_rallies,
}


def occluded_far(seed: int, hide_s: float = 5.0) -> Scene:
    """F-M2-56 test scene (not a sweep family): fR walks behind nR in the image and is hidden for `hide_s`; the
    detector still sees him intermittently (bursts of 3-9 frames every 0.4-1.2 s, confidence 0.35-0.65, no
    descriptor: the box overlaps the near player's), as on own1 at 49-55 s."""
    rng = np.random.default_rng(seed)
    c = {**_common(rng), "shirts": "distinct", "box_sigma_px": 2.0, "camera_height": 2.5, "low_bottom": None}
    c["strays"] = False
    n = int(60 * FPS)
    ps = four_players(rng, n, c["shirts"])
    s0, k = int(25 * FPS), int(hide_s * FPS)
    miss = np.zeros(n, bool)
    miss[s0 : s0 + k] = True
    conf = np.full(n, 0.9)
    f = s0 + int(rng.integers(6, 18))
    bursts = []
    while f < s0 + k - 9:
        m = int(rng.integers(3, 10))
        miss[f : f + m] = False
        conf[f : f + m] = rng.uniform(0.35, 0.65)
        bursts.append((f, m))
        f += m + int(rng.integers(12, 36))
    ps["fR"].miss, ps["fR"].conf = miss, conf
    return _scene("occluded_far", rng, ps, seed, c, bursts=bursts)


# Detector misses and box jumps at the own1 rate (QC round 16, R16.4; `add_jumps`). Label-free own1 statistics of L1
# splits (a tracklet end followed <= 0.7 s later by the only start within 4 m, unique both ways; scratchpad
# r18/jumps.py): own1_a 45 splits in 692 tracklet-s (0.065 /s), own1_b 26 in 465 s (0.056 /s); jump |d| median 0.46 /
# 0.49 m, 90 % 1.52 / 2.29 m, > 1 m in 22 % / 19 %, mostly along depth (y); gaps median 0.2 / 0.3 s. Rates below were
# set so that scenegen's split statistics (same script) match those (see STATUS round 17, Q1).
MISS_RATE_HZ = 0.06  # short misses (2-15 frames) per second a person is in view
JUMP_RATE_HZ = 0.008  # box jumps per second in view: the foot point is off by (dx, dy) for 0.5-3 s (two splits)
JUMP_SIGMA_M = (0.3, 1.2)  # (x, y) sigma of a jump


def add_jumps(scene: Scene, seed: int) -> Scene:
    """Detector misses and box jumps (partial / cut boxes) for every person, from their own random stream."""
    rng = np.random.default_rng(seed + 6)
    for name in sorted(scene.persons):
        seen = np.flatnonzero(np.isfinite(scene.persons[name].path).all(axis=1))
        if not len(seen):
            continue
        for rate, jump in ((MISS_RATE_HZ, False), (JUMP_RATE_HZ, True)):
            f = int(seen[0])
            while True:
                f += int(rng.exponential(FPS / rate)) + 1
                if f > seen[-1]:
                    break
                if jump:
                    k, off = int(rng.integers(0, 21)), int(rng.uniform(0.5, 3.0) * FPS)
                    dx, dy = rng.normal(0, JUMP_SIGMA_M[0]), rng.normal(0, JUMP_SIGMA_M[1])
                else:
                    k, off, dx, dy = int(rng.integers(2, 16)), 0, 0.0, 0.0
                scene.jumps.append((name, f, k, off, float(dx), float(dy)))
    return scene


def generate(family: str, seed: int, jumps: bool = False) -> Scene:
    """A scene of `family`; `jumps` adds detector misses and box jumps at the own1 rate (derivations, R16.4)."""
    rng = np.random.default_rng(seed)
    sc = FAMILIES[family](rng, seed)
    return add_jumps(sc, seed) if jumps else sc


# ------------------------------------------------------------------------------------------------------------ render
def _descriptors(rng) -> dict[str, list[np.ndarray]] | None:
    """Six noisy descriptors per shirt colour, or None where the build has no appearance API yet (origin/main before
    Phase B: no `track.appearance`, no `FrameDetections.appearance`)."""
    try:
        from pickleball_analysis.track.appearance import person_descriptor
    except ImportError:
        return None
    if "appearance" not in {f.name for f in fields(FrameDetections)}:
        return None
    out = {}
    for name, (shirt, shorts) in COLOURS.items():
        vs = []
        for _ in range(6):
            img = np.full((500, 200, 3), (90, 120, 60), np.float64)
            img[90:240, 50:150] = shirt
            img[240:330, 50:150] = shorts
            img = np.clip(img + rng.normal(0, 8, img.shape), 0, 255).astype(np.uint8)
            vs.append(person_descriptor(img, Box(0, 0, 200, 500, 0.9)))
        out[name] = vs
    return out


def _box(cam, x, y, rng, sigma, size=(W_PX, H_PX)) -> Box | None:
    foot = cam.project(np.array([[x, y, 0.0]]))[0]
    head = cam.project(np.array([[x, y, 1.75]]))[0]
    if not (np.isfinite(foot).all() and np.isfinite(head).all()):
        return None
    h = foot[1] - head[1]
    w = 0.4 * h
    b = np.array([foot[0] - w / 2, head[1], foot[0] + w / 2, foot[1]]) + rng.normal(0, sigma, 4)
    b = np.clip(b, [0, 0, 0, 0], [size[0] - 1, size[1] - 1, size[0] - 1, size[1] - 1])
    if b[2] - b[0] < 4 or b[3] - b[1] < 8:
        return None
    return Box(float(b[0]), float(b[1]), float(b[2]), float(b[3]), 0.9)


def _overlap(b: Box, others: list[Box]) -> float:
    a = max((b.x2 - b.x1) * (b.y2 - b.y1), 1.0)
    m = 0.0
    for o in others:
        w = min(b.x2, o.x2) - max(b.x1, o.x1)
        h = min(b.y2, o.y2) - max(b.y1, o.y1)
        if w > 0 and h > 0:
            m = max(m, w * h / a)
    return m


def _ball(cam, t: float) -> list[Box]:
    if (t % 12.0) >= 8.0:
        return []
    ph = (t % 2.0) / 2.0
    y = 2.0 + 9.4 * (ph * 2 if ph < 0.5 else 2 - ph * 2)
    z = 0.3 + 2.0 * np.sin(np.pi * ((ph * 2) % 1.0))
    c = cam.project(np.array([[3.0, y, z]]))[0]
    return [Box(c[0] - 5, c[1] - 5, c[0] + 5, c[1] + 5, 0.8)]


def scene_camera(scene: Scene):
    """(simulator camera, image size) of a scene: standard / high club camera, or the low club camera."""
    if scene.low_bottom is None:
        return make_camera(height=scene.camera_height, back=6.0, lateral=0.0, hfov=70, image_size=(W_PX, H_PX)), (
            W_PX,
            H_PX,
        )
    size = (1276, 718)
    best = None
    for tz in np.linspace(0, 3.0, 121):
        c = make_camera(height=1.48, back=3.59, lateral=0.24, hfov=72.5, image_size=size, target=(3.048, 6.7, tz))
        g = c.ground_from_pixel([[size[0] / 2, size[1] - 1]])[0]
        if best is None or abs(g[1] - scene.low_bottom) < best[0]:
            best = (abs(g[1] - scene.low_bottom), c)
    return best[1], size


CAL_POINTS = {
    "outer_tl": (0.0, COURT_L, 0.0),
    "outer_tr": (COURT_W, COURT_L, 0.0),
    "outer_br": (COURT_W, 0.0, 0.0),
    "outer_bl": (0.0, 0.0, 0.0),
    "nvz_left_top": (0.0, 8.8392, 0.0),
    "nvz_right_top": (COURT_W, 8.8392, 0.0),
    "nvz_left_bottom": (0.0, 4.572, 0.0),
    "nvz_right_bottom": (COURT_W, 4.572, 0.0),
}


def builder_camera(cam, size):
    """Fixed product camera (R4): calibrated from exact projections of the visible court points, as the club does."""
    from pickleball_analysis.calib import calibrate_from_points

    pts = []
    for name, xyz in CAL_POINTS.items():
        uv = cam.project(np.array([xyz]))[0]
        if cam.in_image(uv[None], margin=5)[0]:
            pts.append({"name": name, "u": float(uv[0]), "v": float(uv[1])})
    return calibrate_from_points(pts, size)


def render(scene: Scene, shuffle: bool = False, extra_strays=()) -> list[FrameDetections]:
    """FrameDetections for the scene. `shuffle` permutes box order inside every frame (I5); `extra_strays` adds
    (frame, n frames, x, y) false boxes (I5). The random stream of the real people does not depend on either."""
    cam, size = scene_camera(scene)
    rng = np.random.default_rng(scene.seed + 1)
    srng = np.random.default_rng(scene.seed + 2)
    order = np.random.default_rng(scene.seed + 3)
    drng = np.random.default_rng(scene.seed + 5)
    desc = _descriptors(np.random.default_rng(scene.seed + 4))
    strays: dict[int, list[tuple[float, float]]] = {}
    for f0, k, x, y in [*scene.strays, *extra_strays]:
        for f in range(int(f0), int(f0) + int(k)):
            strays.setdefault(f, []).append((x, y))
    dup = {}
    for name, f0, both, only in scene.dups:
        for f in range(f0, only):
            dup[(name, f)] = f < both
    gone, shift = set(), {}
    for name, f0, k, off, dx, dy in scene.jumps:
        gone.update((name, f) for f in range(f0, f0 + k))
        shift.update(((name, f), (dx, dy)) for f in range(f0 + k, f0 + k + off))
    out = []
    for f in range(scene.n):
        boxes, apps = [], []
        for name in sorted(scene.persons):
            p = scene.persons[name]
            if not np.isfinite(p.path[f]).all():
                continue
            dx, dy = shift.get((name, f), (0.0, 0.0))
            b = _box(cam, p.path[f, 0] + dx, p.path[f, 1] + dy, rng, scene.box_sigma_px, size)
            k = int(rng.integers(6))
            if (name, f) in gone:
                b = None
            app = None if p.shirt is None or desc is None else desc[p.shirt][k]
            if (name, f) in dup:
                b2 = _box(cam, p.path[f, 0], p.path[f, 1], drng, scene.box_sigma_px, size)
                if b2 is not None:
                    boxes.append(b2)
                    apps.append(app)
                if not dup[(name, f)]:
                    continue
            if b is None or (p.miss is not None and p.miss[f]):
                continue
            if p.conf is not None:
                b = Box(b.x1, b.y1, b.x2, b.y2, float(p.conf[f]))
            boxes.append(b)
            apps.append(app)
        for x, y in strays.get(f, []):  # before the overlap nulling: a stray may hide a player's descriptor (I5)
            b = _box(cam, x, y, srng, scene.box_sigma_px, size)
            if b is not None:
                boxes.append(Box(b.x1, b.y1, b.x2, b.y2, 0.5))
                apps.append(None)
        apps = [
            None if _overlap(b, boxes[:i] + boxes[i + 1 :]) > 0.25 else a
            for i, (b, a) in enumerate(zip(boxes, apps, strict=True))
        ]
        if shuffle and len(boxes) > 1:
            idx = order.permutation(len(boxes))
            boxes, apps = [boxes[i] for i in idx], [apps[i] for i in idx]
        balls = _ball(cam, f / FPS) if scene.rallies else []
        kps = court_kps_px(cam, rng=rng) if f % 30 == 0 else None
        extra = {} if desc is None else {"appearance": apps}
        out.append(FrameDetections(f, f / FPS, kps, boxes, balls, [], **extra))
    return out


def run_match(scene: Scene, shuffle: bool = False, extra_strays=(), n_frames: int | None = None, capture=None):
    """MatchData of the scene through `analyze_detections`, always with the same fixed camera (R4). `capture`: a
    dict that receives the L2-L4 result (persons, roles, ids, bins, warnings) for attribution."""
    from pickleball_analysis import analyze_detections
    from pickleball_analysis.track import players as PL
    from pickleball_analysis.types import MatchMeta

    cam, size = scene_camera(scene)
    stream = render(scene, shuffle, extra_strays)
    if n_frames is not None:
        stream = stream[:n_frames]
    meta = MatchMeta(mode=scene.mode)
    orig = PL.link_identities
    if capture is not None:

        def wrap(*a, **k):
            capture["r"] = orig(*a, **k)
            return capture["r"]

        PL.link_identities = wrap
    try:
        return analyze_detections(stream, FPS, size, match_meta=meta, camera=builder_camera(cam, size))
    finally:
        PL.link_identities = orig


def run(scene: Scene, shuffle: bool = False, extra_strays=(), n_frames: int | None = None):
    return run_match(scene, shuffle, extra_strays, n_frames).players


# ---------------------------------------------------------------------------------------------------------- evaluate
def invariant_violations(df, max_speed: float = VMAX, noise_m: float = 0.5, per_side: int = 2) -> dict[str, int]:
    """I1-I3 on a players table: implied speed between consecutive rows of an id (frames f < g: |dp| <= vmax (g-f)/fps
    + noise), two rows of one id in one frame, more than 2 player ids per side / per team in a frame."""
    out = {"I1_speed": 0, "I2_two_places": 0, "I3_per_side": 0, "I3_per_team": 0}
    if df is None or not len(df):
        return out
    pl = df.dropna(subset=["x", "y"])
    out["I2_two_places"] = int(pl.duplicated(["frame", "player_id"]).sum())
    for _, g in pl.sort_values("frame").groupby("player_id"):
        f = g["frame"].to_numpy(float)
        xy = g[["x", "y"]].to_numpy(float)
        if len(f) < 2:
            continue
        d = np.linalg.norm(np.diff(xy, axis=0), axis=1)
        out["I1_speed"] += int(np.sum(d > max_speed * np.diff(f) / FPS + noise_m))
    side = np.where(pl["y"].to_numpy(float) < NET_Y, 0, 1)
    out["I3_per_side"] = int((pl.assign(_s=side).groupby(["frame", "_s"])["player_id"].nunique() > per_side).sum())
    out["I3_per_team"] = int((pl.groupby(["frame", "team"])["player_id"].nunique() > per_side).sum())
    return out


def decidable(scene: Scene) -> tuple[bool, str]:
    """G2: is the scene decidable from what the detector sees? Not when two people without distinct shirts
    - are seen together < 0.5 s while one hands over to the other within 1.5 m, or
    - stay within 0.15 m of each other (one box or two) for > 0.5 s, or
    - one is out of view longer than l2_blind_gap_s (30 s) and comes back."""
    names = sorted(scene.persons)

    def seen(path):  # inside the candidate area (court + 1.8 m beside / 3.5 m behind)
        ok = np.isfinite(path).all(axis=1)
        x, y = np.nan_to_num(path[:, 0]), np.nan_to_num(path[:, 1])
        return ok & (x > -1.8) & (x < COURT_W + 1.8) & (y > -3.5) & (y < COURT_L + 3.5)

    vis = {k: seen(scene.persons[k].path) for k in names}
    for i, a in enumerate(names):
        pa = scene.persons[a]
        v = vis[a]
        gaps = np.flatnonzero(np.diff(v.astype(int)) == 1)
        offs = np.flatnonzero(np.diff(v.astype(int)) == -1)
        for g in gaps:
            prev = offs[offs < g]
            if len(prev) and (g - prev[-1]) / FPS > 30.0 and pa.shirt is None:
                return False, f"{a} returns after a blind gap > 30 s without a shirt"
        for b in names[i + 1 :]:
            pb = scene.persons[b]
            same = pa.shirt is None or pb.shirt is None or pa.shirt == pb.shirt
            if not same:
                continue
            both = vis[a] & vis[b]
            unseen = ~vis[a] & ~vis[b]
            on = vis[a] | vis[b]
            first, last = np.flatnonzero(on)[[0, -1]] if on.any() else (0, 0)
            if unseen[first:last].sum() > 1.0 * FPS:
                return False, f"{a} and {b} (no distinct shirts) out of view together > 1 s: who is who is unobservable"
            d = np.hypot(*(pa.path[both] - pb.path[both]).T) if both.any() else np.zeros(0)
            if (d < 0.15).sum() > 0.5 * FPS:
                return False, f"{a} and {b} within 0.15 m for > 0.5 s without distinct shirts"
            for x, y in ((a, b), (b, a)):
                px, py = scene.persons[x].path, scene.persons[y].path
                end = np.flatnonzero(vis[x])
                start = np.flatnonzero(vis[y])
                if not len(end) or not len(start):
                    continue
                e, s0 = end[-1], start[0]
                if 0 <= s0 - e <= 1.5 * FPS or (s0 < e and both.sum() < 0.5 * FPS):
                    if s0 < len(px) and np.isfinite(px[min(e, len(px) - 1)]).all() and np.isfinite(py[s0]).all():
                        if np.hypot(*(px[e] - py[s0])) < 1.5 and both.sum() < 0.5 * FPS:
                            return False, f"{x} hands over to {y} with < 0.5 s seen together, no distinct shirts"
    return True, ""


def attribute(scene: Scene, persons, roles, ids, bins) -> str:
    """P1: the first wrong layer of a failing scene - M (foot points off the true path by > 3 sigma on > 10 % of a
    bin), L1 (a tracklet follows two people), L2 (a person holds two people / a player is split), L3 (a pure person
    gets the wrong role), else L4."""
    names = sorted(scene.persons)
    paths = np.stack([scene.persons[k].path for k in names])
    owner_of: dict[int, list[str]] = {}
    for p in persons:
        own = []
        for tr in p.tracklets:
            f = np.asarray(tr.frames)
            f = f[f < paths.shape[1]]
            if not len(f):
                continue
            xy = np.asarray(tr.xy, float)[: len(f)]
            d = np.hypot(paths[:, f, 0] - xy[:, 0], paths[:, f, 1] - xy[:, 1])
            d = np.where(np.isfinite(d), d, np.inf)
            who = np.argmin(d, axis=0)
            err = d[who, np.arange(len(f))]
            sig = np.array([tr.sigma(k) for k in range(len(f))])
            bad = err > 3 * sig + 0.05
            b = np.floor(f / FPS).astype(int)
            for ub in np.unique(b):
                m = b == ub
                if (
                    m.sum() >= 10
                    and bad[m].mean() > 0.1
                    and scene.persons[names[int(np.bincount(who[m]).argmax())]].player is not None
                    and scene.persons[names[int(np.bincount(who[m]).argmax())]].player.any()
                ):
                    return "M"
            cnt = np.bincount(who, minlength=len(names))
            if len(f) >= 3 and np.sort(cnt)[-2] >= 0.1 * len(f):
                return "L1"
            own.extend([names[int(w)] for w in who])
        owner_of[p.pid] = own
    for pid, own in owner_of.items():
        if pid in ids and own:
            u, c = np.unique(own, return_counts=True)
            if len(u) > 1 and np.sort(c)[-2] >= 0.1 * len(own):
                return "L2"
    major = {pid: max(set(o), key=o.count) for pid, o in owner_of.items() if o}
    for k in names:
        p = scene.persons[k]
        if p.player is None or not p.player.any():
            continue
        holders = [pid for pid, m in major.items() if m == k and pid in ids]
        if len(holders) > 1:
            return "L2"
    for pid, k in major.items():
        p = scene.persons[k]
        gt_bins = set(np.flatnonzero(p.player).astype(int) // int(FPS)) if p.player is not None else set()
        may = set(np.flatnonzero(p.allowed()).astype(int) // int(FPS))
        got = set(bins.get(pid, set()))
        present = set(roles.bins[pid].b.tolist()) if pid in roles.bins else set()
        if gt_bins and len((gt_bins & present) - got) > 0.1 * max(len(gt_bins & present), 1):
            return "L3"
        if len(got - may) > 0.02 * scene.n / FPS + 1:
            return "L3"
    return "L4"


def evaluate(scene: Scene, df, edge_s: float = 1.0) -> dict:
    """Pass/fail of a scene:
    - every person is covered >= 90 % inside his player frames (+-edge_s at stint edges excluded);
    - rows that follow a person outside his allowed frames are <= 2 % of the frames;
    - every id follows one person on >= 95 % of its rows;
    - one person has one id (ids holding > 1 % of the frames counted);
    - I1-I3."""
    n = scene.n
    pl = df.dropna(subset=["x", "y"]) if df is not None else None
    report = {"family": scene.family, "seed": scene.seed, "params": scene.params, "failures": []}
    names = sorted(scene.persons)
    paths = np.stack([scene.persons[k].path for k in names])
    by = {int(f): g for f, g in pl.groupby("frame")} if pl is not None and len(pl) else {}
    owner: dict[str, list[str]] = {}
    outside: dict[str, int] = {}
    for f, g in by.items():
        gt = paths[:, f]
        ok = np.isfinite(gt).all(axis=1)
        if not ok.any():
            continue
        for pid, x, y in zip(g["player_id"], g["x"], g["y"], strict=True):
            d = np.where(ok, np.hypot(gt[:, 0] - x, gt[:, 1] - y), np.inf)
            k = names[int(np.argmin(d))]
            owner.setdefault(pid, []).append(k)
            if not scene.persons[k].allowed()[f]:
                outside[k] = outside.get(k, 0) + 1
    for k, c in outside.items():
        if c > 0.02 * n:
            report["failures"].append(f"{k} holds an id in {c} frames where he is not a player")
    top = {}
    for pid, rows in owner.items():
        t = max(set(rows), key=rows.count)
        top[pid] = t
        share = rows.count(t) / len(rows)
        if share < 0.95:
            report["failures"].append(f"{pid} follows {t} only {share:.0%}")
    for k in names:
        ids = [pid for pid, t in top.items() if t == k and len(owner[pid]) > 0.01 * n]
        if len(ids) > 1:
            report["failures"].append(f"{k} has {len(ids)} ids {sorted(ids)}")
    edge = int(edge_s * FPS)
    for k, p in scene.persons.items():
        if p.player is None or not p.player.any():
            continue
        frames = np.flatnonzero(p.player)
        keep = np.ones(len(frames), bool)
        starts = np.r_[0, np.flatnonzero(np.diff(frames) > 1) + 1]
        ends = np.r_[starts[1:] - 1, len(frames) - 1]
        for s0, e0 in zip(starts, ends, strict=True):
            keep[s0 : min(s0 + edge, e0 + 1)] = False
            keep[max(e0 - edge + 1, s0) : e0 + 1] = False
        hit = 0
        for f in frames[keep]:
            g = by.get(int(f))
            if g is None:
                continue
            d = np.hypot(g["x"].to_numpy(float) - p.path[f, 0], g["y"].to_numpy(float) - p.path[f, 1])
            hit += int(d.min() < 0.5)
        cov = hit / max(int(keep.sum()), 1)
        if cov < 0.9:
            report["failures"].append(f"{k} covered {cov:.0%}")
    inv = invariant_violations(df, per_side=1 if scene.mode == "singles" else 2)
    report["invariants"] = inv
    report["failures"] += [f"{k}={v}" for k, v in inv.items() if v]
    report["passed"] = not report["failures"]
    return report


# ------------------------------------------------------------------------------------------------------------- sweep
def sweep(n_per_family: int, seed0: int = 1000, families=None) -> dict[str, list[dict]]:
    """Run `n_per_family` random scenes per family; evaluate() reports + decidability (G2) + the first wrong layer
    of every failing scene (P1) + the weakest stint emission (R8 margin)."""
    out: dict[str, list[dict]] = {}
    for fam in families or sorted(FAMILIES):
        for i in range(n_per_family):
            scene = generate(fam, seed0 + i)
            cap: dict = {}
            m = run_match(scene, capture=cap)
            rep = evaluate(scene, m.players)
            rep["decidable"], rep["why"] = decidable(scene)
            rep["layer"] = attribute(scene, *cap["r"][:4]) if not rep["passed"] and "r" in cap else ""
            margins = [v for v in m.metrics["tracking"].get("role_margins", {}).values() if v["bins"] >= 3]
            worst = min(margins, key=lambda v: v["stint_emission"]) if margins else None
            rep["margin"] = (worst["stint_emission"], worst["stderr"]) if worst else None
            out.setdefault(fam, []).append(rep)
    return out


if __name__ == "__main__":  # PYTHONPATH=. python tests/unit/scenegen.py [scenes per family] [family ...]
    import sys

    k = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    res = sweep(k, families=sys.argv[2:] or None)
    total = ok_all = 0
    layers = ["M", "L1", "L2", "L3", "L4"]
    undec = []
    print(
        f"{'family':14s} pass/decidable  undecidable  " + " ".join(f"{x:>3s}" for x in layers) + "  min stint emission"
    )
    for fam, reps in res.items():
        dec = [r for r in reps if r["decidable"]]
        ok = sum(r["passed"] for r in dec)
        total, ok_all = total + len(dec), ok_all + ok
        cnt = {x: sum(r["layer"] == x for r in dec if not r["passed"]) for x in layers}
        mg = [r["margin"] for r in reps if r["margin"]]
        low = min(mg) if mg else (float("nan"), float("nan"))
        print(
            f"{fam:14s} {ok:3d}/{len(dec):<3d}        {len(reps) - len(dec):3d}      "
            + " ".join(f"{cnt[x]:3d}" for x in layers)
            + f"  {low[0]:+.3f} (se {low[1]:.3f})"
        )
        for r in reps:
            if r["decidable"] and not r["passed"]:
                print(f"    seed {r['seed']} [{r['layer']}] {r['params']}: {'; '.join(r['failures'][:3])}")
            if not r["decidable"]:
                undec.append(f"    {fam} seed {r['seed']}: {r['why']} (passed: {r['passed']})")
    print(f"total {ok_all}/{total} decidable scenes")
    print("undecidable (QC judges):")
    print("\n".join(undec) if undec else "    none")
