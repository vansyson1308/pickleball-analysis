"""L3 of player tracking (SPEC §5.4, docs/design/M2_identity.md): who is a player, when.

Per L2 person and 1 s bin, from his own samples only (the bin median, so noise averages out):
  e = max(p_in, w(d_back, d_side) * a * (1 + r) / 2) - theta, weighted by the part of the bin he is seen in
- p_in = Phi(s_in / sigma_med): probability that he stands inside the court (s_in = signed distance to the lines);
- w = logistic(d_back; `l3_back_edge_m`) * logistic(d_side; `l3_side_edge_m`), scale `l3_edge_scale_m`: graded
  distance beyond the baselines / sidelines (server or drill player behind the baseline -> ~1; coach 1.5 m behind or
  0.5 m beside -> ~0);
- a = activity: bin-to-bin displacement above its noise, / `l3_active_mps`, clipped to [0, 1];
- r = 1 inside a (provisional) rally.
Roles are a two-state Viterbi per person with a switching cost of min(`l3_min_stint_s`, session / 2) * (1 - theta) / 2
per switch (a stint in the court shorter than that is not worth entering and leaving), decoded in absolute windows
(W = `l2_window_s`, bins of the first half frozen: I4). The emission never looks at other people, so a free slot never
makes a non-player a player. Side cap rank (applied per frame to the output rows, `players.cap_per_side`, so a third
person on a side for a moment - walking round a post - loses only those frames): the one whose current stint ends
latest (clipped to the window) keeps the slot, then the larger stint emission, then the smaller pid. Pure function of
the persons and rallies.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import erf, sqrt

import numpy as np

from ..config import Config
from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M
from .persons import Person

BIN_S = 1.0


@dataclass(frozen=True)
class L3Params:
    back_edge: float
    side_edge: float
    scale: float
    active: float
    theta: float
    min_stint: float
    window: float
    per_side: int
    session_s: float = float("inf")

    @classmethod
    def from_config(cls, cfg: Config, per_side: int, session_s: float = float("inf")) -> L3Params:
        pc = cfg.players
        return cls(
            float(pc.l3_back_edge_m),
            float(pc.l3_side_edge_m),
            float(pc.l3_edge_scale_m),
            float(pc.l3_active_mps),
            float(pc.l3_threshold),
            float(pc.l3_min_stint_s),
            float(pc.l2_window_s),
            per_side,
            session_s,
        )

    @property
    def switch(self) -> float:
        # a stint must be worth min(l3_min_stint_s, half the session): short clips still have players
        return min(self.min_stint, self.session_s / 2.0) * (1.0 - self.theta) / 2.0


@dataclass
class Bins:
    """One person's present bins: index, median position, emission, side (0 near / 1 far)."""

    b: np.ndarray
    xy: np.ndarray
    e: np.ndarray
    side: np.ndarray


def samples(p: Person) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(frames, t, xy, sigma) of a person, one sample per frame (the earlier tracklet wins an overlap)."""
    f, t, xy, s = [], [], [], []
    seen: set[int] = set()
    for tr in p.tracklets:
        for k, fr in enumerate(tr.frames):
            if fr in seen:
                continue
            seen.add(fr)
            f.append(fr)
            t.append(tr.times[k])
            xy.append(tr.xy[k])
            s.append(tr.sigma(k))
    o = np.argsort(f, kind="stable")
    return np.asarray(f)[o], np.asarray(t)[o], np.asarray(xy, float).reshape(-1, 2)[o], np.asarray(s)[o]


def _logistic(d: np.ndarray, edge: float, scale: float) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(np.clip((d - edge) / scale, -50, 50)))


def emissions(t: np.ndarray, xy: np.ndarray, sig: np.ndarray, rallies, step: float, prm: L3Params) -> Bins:
    b = np.floor(t / BIN_S).astype(np.int64)
    ub, start = np.unique(b, return_index=True)
    ends = np.r_[start[1:], len(b)]
    med = np.array([np.median(xy[i:j], axis=0) for i, j in zip(start, ends, strict=True)])
    smed = np.array([1.25 * np.median(sig[i:j]) / sqrt(j - i) for i, j in zip(start, ends, strict=True)])
    cover = np.minimum(1.0, (ends - start) * step / BIN_S)
    x, y = med[:, 0], med[:, 1]
    s_in = np.minimum.reduce([x, COURT_WIDTH_M - x, y, COURT_LENGTH_M - y])
    p_in = np.array([0.5 * (1.0 + erf(v / (sqrt(2.0) * max(s, 1e-3)))) for v, s in zip(s_in, smed, strict=True)])
    d_side = np.maximum.reduce([np.zeros_like(x), -x, x - COURT_WIDTH_M])
    d_back = np.maximum.reduce([np.zeros_like(y), -y, y - COURT_LENGTH_M])
    w = _logistic(d_back, prm.back_edge, prm.scale) * _logistic(d_side, prm.side_edge, prm.scale)
    act = np.zeros(len(ub))
    for k in range(len(ub)):
        for j in (k - 1, k + 1):
            if 0 <= j < len(ub) and abs(int(ub[j]) - int(ub[k])) == 1:
                v = float(np.hypot(*(med[j] - med[k]))) - 2.0 * float(np.hypot(smed[j], smed[k]))
                act[k] = max(act[k], min(1.0, max(0.0, v / (prm.active * BIN_S))))
    mid = (ub + 0.5) * BIN_S
    r = np.zeros(len(ub))
    for t0, t1 in rallies:
        r[(mid >= t0) & (mid <= t1)] = 1.0
    e = (np.maximum(p_in, w * act * (1.0 + r) / 2.0) - prm.theta) * cover
    return Bins(ub, med, e, (y >= NET_Y_M).astype(int))


def viterbi(e: np.ndarray, state0: int, switch: float) -> np.ndarray:
    """Two-state (0 = not a player, 1 = player) max-score path: sum(e over player bins) - switch * #switches."""
    n = len(e)
    score = np.array([0.0, -switch]) if state0 == 0 else np.array([-switch, 0.0])
    back = np.zeros((n, 2), dtype=np.int8)
    for k in range(n):
        stay0, from1 = score[0], score[1] - switch
        stay1, from0 = score[1], score[0] - switch
        back[k] = (0 if stay0 >= from1 else 1, 1 if stay1 >= from0 else 0)
        score = np.array([max(stay0, from1), max(stay1, from0) + e[k]])
    out = np.zeros(n, dtype=np.int8)
    s = int(np.argmax(score)) if score[1] > score[0] else 0
    for k in range(n - 1, -1, -1):
        out[k] = s
        s = int(back[k, s])
    return out


def decode(bins: Bins, prm: L3Params) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Windowed Viterbi: (state, stint end bin clipped to the window, stint emission) per present bin."""
    n = len(bins.b)
    state = np.zeros(n, dtype=np.int8)
    end = np.full(n, -1, dtype=np.int64)
    emis = np.zeros(n)
    if not n:
        return state, end, emis
    step = int(round(prm.window / 2 / BIN_S))
    win = 2 * step
    prev = 0
    for k in range(int(bins.b[0]) // step, int(bins.b[-1]) // step + 1):
        lo, freeze, hi = k * step, (k + 1) * step, k * step + win
        sel = np.flatnonzero((bins.b >= lo) & (bins.b < hi))
        if not len(sel):
            continue
        st = viterbi(bins.e[sel], prev, prm.switch)
        run_end, run_e = _runs(st, bins.b[sel], bins.e[sel])
        keep = bins.b[sel] < freeze
        state[sel[keep]] = st[keep]
        end[sel[keep]] = run_end[keep]
        emis[sel[keep]] = run_e[keep]
        if keep.any():
            prev = int(st[keep][-1])
    return state, end, emis


def _runs(st: np.ndarray, b: np.ndarray, e: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    end = np.full(len(st), -1, dtype=np.int64)
    tot = np.zeros(len(st))
    k = 0
    while k < len(st):
        if not st[k]:
            k += 1
            continue
        j = k
        while j + 1 < len(st) and st[j + 1]:
            j += 1
        end[k : j + 1] = b[j]
        tot[k : j + 1] = e[k : j + 1].sum()
        k = j + 1
    return end, tot


@dataclass
class Roles:
    """Per person: present bins and, for player bins, the cap rank key (higher keeps the slot)."""

    bins: dict[int, Bins]
    player: dict[int, dict[int, tuple[float, float, int]]]


def assign_roles(persons: list[Person], rallies, step: float, prm: L3Params) -> Roles:
    all_bins: dict[int, Bins] = {}
    player: dict[int, dict[int, tuple[float, float, int]]] = {}
    by_bin: dict[tuple[int, int], list[tuple[tuple[float, float, int], int]]] = {}
    for p in persons:
        _, t, xy, sig = samples(p)
        if not len(t):
            continue
        bins = emissions(t, xy, sig, rallies, step, prm)
        all_bins[p.pid] = bins
        state, end, emis = decode(bins, prm)
        for k in np.flatnonzero(state):
            key = (float(end[k]), float(emis[k]), -p.pid)
            by_bin.setdefault((int(bins.b[k]), int(bins.side[k])), []).append((key, p.pid))
    for (b, _), members in by_bin.items():
        for key, pid in members:  # the side cap acts per frame on the output rows, by this rank (players.cap_per_side)
            player.setdefault(pid, {})[b] = key
    return Roles(all_bins, player)


def margins(roles: Roles) -> dict[int, float]:
    """Per player person: the smallest mean emission over his stints (how far above threshold he plays)."""
    out = {}
    for pid, pb in roles.player.items():
        bins = roles.bins[pid]
        e = dict(zip(bins.b.tolist(), bins.e.tolist(), strict=True))
        out[pid] = float(np.mean([e[b] for b in pb])) if pb else 0.0
    return out
