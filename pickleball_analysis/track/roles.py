"""L3 of player tracking (SPEC §5.4, docs/design/M2_identity.md): who is a player, when.

Per L2 person and 1 s bin, from his own samples only (the bin median, so noise averages out):
  e = (max(p_in, w * a * r) - theta) * cover
- p_in = Phi(s_in / sigma_med): probability that he stands in the court (s_in = signed distance to the outer edge
  of the lines: a person on a line is in the court);
- w = Phi((`l3_back_edge_m` - d_back) / sigma_med) * Phi((`l3_side_edge_m` - d_side) / sigma_med): just behind /
  beside the court, judged with the bin's noise (SPEC: up to 1.2 m behind a baseline, 0.15 m beside a sideline);
- a = activity: bin-to-bin displacement above its noise / `l3_active_mps`, clipped to [0, 1];
- r = 1 inside a (provisional) rally: outside rallies only being in the court counts (the switching cost carries
  players through dead balls).
Side of a bin: that of its median; beside the court within noise of the net (walking round a post) it counts on both.
Roles are solved jointly: one Viterbi over the joint state "which of the persons present are players", at most
`per_side` per side of the net. A person keeps his place in
the state across gaps up to `l3_min_stint_s` (zero emission while unseen: a hidden player keeps his slot). Score =
sum of the players' emissions - switch cost per role change (min(`l3_min_stint_s`, session / 2) * (1 - theta) / 2) -
a tiny tie-break; entering as a player at a person's first bin is free (neutral start) if he stays at least
`l3_min_stint_s` (a passer-by or a stray box pays the entry cost). Decoded in absolute
windows (W = `l2_window_s`, first half frozen: I4). Pure function of the persons and rallies.
"""

from __future__ import annotations

import itertools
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
    active: float
    theta: float
    min_stint: float
    window: float
    per_side: int
    noise: float
    sigma_k: float
    med_k: float
    max_side: int
    tie_per_bin: float = 1e-4
    line_w: float = 0.05
    session_s: float = float("inf")
    floor: float = 0.0  # meas_sigma_min_m: the isotropic floor of every sample covariance (not systematic)

    @classmethod
    def from_config(cls, cfg: Config, per_side: int, session_s: float = float("inf")) -> L3Params:
        pc = cfg.players
        return cls(
            float(pc.l3_back_edge_m),
            float(pc.l3_side_edge_m),
            float(pc.l3_active_mps),
            float(pc.l3_threshold),
            float(pc.l3_min_stint_s),
            float(pc.l2_window_s),
            per_side,
            float(pc.gate_noise_m),
            float(pc.gate_sigma_k),
            float(pc.l3_median_sigma_factor),
            int(pc.l3_max_per_side),
            float(pc.l3_tie_per_bin),
            float(pc.court_line_width_m),
            session_s,
            float(pc.meas_sigma_min_m),
        )

    @property
    def switch(self) -> float:
        # a stint must be worth min(l3_min_stint_s, half the session): short clips still have players
        return min(self.min_stint, self.session_s / 2.0) * (1.0 - self.theta) / 2.0


@dataclass
class Bins:
    """One person's present bins: index, median position, its sigma, emission, side (0 near, 1 far, -1 at the net)."""

    b: np.ndarray
    xy: np.ndarray
    sig: np.ndarray
    e: np.ndarray
    side: np.ndarray


def samples(p: Person, floor: float = 0.0) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(frames, t, xy, sigma, systematic sigma) of a person, one sample per frame (the earlier tracklet wins an
    overlap). Systematic = the part of a cut box's covariance from its ground ray (height / width priors: the same
    error in every frame of a person), i.e. cov - pixel part - the `floor`^2 isotropic floor; 0 for other boxes."""
    f, t, xy, s, sy = [], [], [], [], []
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
            cp = tr.covpx[k] if k < len(tr.covpx) else None
            ray = 0.0
            if cp is not None and tr.cuts[k]:
                ray = float(np.max(np.linalg.eigvalsh(np.asarray(tr.cov[k]) - np.asarray(cp)))) - floor**2
            sy.append(np.sqrt(max(ray, 0.0)))
    o = np.argsort(f, kind="stable")
    return (
        np.asarray(f)[o],
        np.asarray(t)[o],
        np.asarray(xy, float).reshape(-1, 2)[o],
        np.asarray(s)[o],
        np.asarray(sy, float)[o],
    )


def _phi(z: np.ndarray) -> np.ndarray:
    return np.array([0.5 * (1.0 + erf(v / sqrt(2.0))) for v in np.atleast_1d(z)])


def emissions(
    t: np.ndarray,
    xy: np.ndarray,
    sig: np.ndarray,
    rallies,
    step: float,
    prm: L3Params,
    sys_sig: np.ndarray | None = None,
) -> Bins:
    """Per 1 s bin: median position and its sigma; the independent part of the sample noise averages over the bin
    (/ sqrt n), the systematic part of cut boxes (`samples`) does not."""
    b = np.floor(t / BIN_S).astype(np.int64)
    ub, start = np.unique(b, return_index=True)
    ends = np.r_[start[1:], len(b)]
    med = np.array([np.median(xy[i:j], axis=0) for i, j in zip(start, ends, strict=True)])
    sy = np.zeros(len(sig)) if sys_sig is None else np.asarray(sys_sig, float)
    ind = np.sqrt(np.maximum(np.asarray(sig, float) ** 2 - sy**2, 0.0))
    smed = np.array(
        [
            np.hypot(prm.med_k * np.median(ind[i:j]) / sqrt(j - i), np.median(sy[i:j]))
            for i, j in zip(start, ends, strict=True)
        ]
    )
    smed = np.maximum(smed, 1e-3)
    cover = np.minimum(1.0, (ends - start) * step / BIN_S)
    x, y = med[:, 0], med[:, 1]
    s_in = np.minimum.reduce([x, COURT_WIDTH_M - x, y, COURT_LENGTH_M - y]) + prm.line_w  # on a line = in
    p_in = _phi(s_in / smed)
    d_side = np.maximum.reduce([np.zeros_like(x), -x, x - COURT_WIDTH_M])
    d_back = np.maximum.reduce([np.zeros_like(y), -y, y - COURT_LENGTH_M])
    w = _phi((prm.back_edge - d_back) / smed) * _phi((prm.side_edge - d_side) / smed)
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
    e = (np.maximum(p_in, w * act * r) - prm.theta) * cover
    # side of the bin median; beside the court within noise of the net (walking round a post): both sides (-2)
    tol = prm.noise + prm.sigma_k * smed
    beside = (x < 0.0) | (x > COURT_WIDTH_M)
    side = np.where(beside & (np.abs(y - NET_Y_M) <= tol), -2, (y >= NET_Y_M).astype(int))
    return Bins(ub, med, smed, e, side)


@dataclass
class Roles:
    """Per person: present bins; player bins (from the joint solution)."""

    bins: dict[int, Bins]
    player: dict[int, set[int]]
    over_cap: int = 0  # bins where a side has more than per_side players in the solution (I3, must be 0)


def _states(present: list[tuple[int, int, float]], per_side: int, max_side: int) -> list[int]:
    """Bitmasks (over the positions in `present`) of the allowed player sets: <= per_side per side; a person at a
    post (side -2) counts on both sides; per side only the `max_side` best emissions may play."""
    near = [k for k, (_, s, _) in enumerate(present) if s in (0, -2)]
    far = [k for k, (_, s, _) in enumerate(present) if s in (1, -2)]
    near = sorted(near, key=lambda k: -present[k][2])[:max_side]
    far = sorted(far, key=lambda k: -present[k][2])[:max_side]
    pool = sorted(set(near) | set(far))
    out = set()
    for n in range(2 * per_side + 1):
        for c in itertools.combinations(pool, n):
            if sum(k in near for k in c) <= per_side and sum(k in far for k in c) <= per_side:
                out.add(sum(1 << k for k in c))
    return sorted(out)


def _popcount(x: np.ndarray) -> np.ndarray:
    x = x - ((x >> 1) & 0x5555555555555555)
    x = (x & 0x3333333333333333) + ((x >> 2) & 0x3333333333333333)
    x = (x + (x >> 4)) & 0x0F0F0F0F0F0F0F0F
    return (x * 0x0101010101010101) >> 56


def _remap(mask_prev: np.ndarray, prev_ids: list[int], cur_ids: list[int]) -> np.ndarray:
    """Masks over prev_ids re-expressed over cur_ids (persons not in cur_ids dropped)."""
    out = np.zeros_like(mask_prev)
    pos = {p: k for k, p in enumerate(cur_ids)}
    for k, p in enumerate(prev_ids):
        if p in pos:
            out |= ((mask_prev >> k) & 1) << pos[p]
    return out


def _decode(timeline: list[tuple[int, list[tuple[int, int, float]]]], init, first_bin, prm: L3Params, tie):
    """Viterbi over [(bin, [(pid, side, e)])]: list of player masks (over each bin's pids). `init` = (pids, mask)."""
    sw = prm.switch
    prev_ids, prev_masks, prev_score = init[0], np.array([init[1]], dtype=np.int64), np.zeros(1)
    backs, all_states, all_ids = [], [], []
    for b, present in timeline:
        ids = [p for p, _, _ in present]
        states = np.array(_states(present, prm.per_side, prm.max_side), dtype=np.int64)
        e = np.array([v for _, _, v in present]) - np.array([tie.get(p, 0.0) for p in ids])
        bits = ((states[:, None] >> np.arange(len(ids))[None, :]) & 1).astype(float)
        gain = bits @ e
        new = np.array([1 << k for k, p in enumerate(ids) if p not in prev_ids and first_bin.get(p) != b] or [0])
        new_mask = int(np.bitwise_or.reduce(new)) if len(new) else 0
        pm = _remap(prev_masks, prev_ids, ids)
        common = np.int64(sum(1 << k for k, p in enumerate(ids) if p in prev_ids))
        diff = _popcount((pm[:, None] ^ states[None, :]) & common)
        entry = _popcount(states & np.int64(new_mask))
        tot = prev_score[:, None] - sw * diff - sw * entry[None, :]
        arg = np.argmax(tot, axis=0)
        prev_score = tot[arg, np.arange(len(states))] + gain
        backs.append(arg)
        all_states.append(states)
        all_ids.append(ids)
        prev_ids, prev_masks = ids, states
    out = [0] * len(timeline)
    if not timeline:
        return out
    k = int(np.argmax(prev_score))
    for i in range(len(timeline) - 1, -1, -1):
        out[i] = int(all_states[i][k])
        k = int(backs[i][k])
    return out


def assign_roles(persons: list[Person], rallies, step: float, prm: L3Params) -> Roles:
    all_bins: dict[int, Bins] = {}
    per_bin: dict[int, list[tuple[int, int, float]]] = {}
    first_bin: dict[int, int] = {}
    carry = int(round(prm.min_stint / BIN_S))
    for p in persons:
        _, t, xy, sig, sy = samples(p, prm.floor)
        if not len(t):
            continue
        bins = emissions(t, xy, sig, rallies, step, prm, sy)
        all_bins[p.pid] = bins
        if bins.b[-1] - bins.b[0] + 1 >= prm.min_stint / BIN_S:  # neutral start only for persons who stay
            first_bin[p.pid] = int(bins.b[0])
        bl, sl, el = bins.b.tolist(), bins.side.tolist(), bins.e.tolist()
        for k, b in enumerate(bl):
            per_bin.setdefault(b, []).append((p.pid, sl[k], el[k]))
            if k + 1 < len(bl) and 1 < bl[k + 1] - b <= carry:  # unseen for a moment: keeps his place, no emission
                for g in range(b + 1, bl[k + 1]):
                    per_bin.setdefault(g, []).append((p.pid, sl[k], 0.0))
    order = sorted(per_bin)
    player: dict[int, set[int]] = {}
    if not order:
        return Roles(all_bins, player)
    eps = float(prm.tie_per_bin)
    step_b = int(round(prm.window / 2 / BIN_S))
    init: tuple[list[int], int] = ([], 0)
    for k in range(order[0] // step_b, order[-1] // step_b + 1):
        lo, freeze, hi = k * step_b, (k + 1) * step_b, k * step_b + 2 * step_b
        tl = [(b, sorted(per_bin[b])) for b in order if lo <= b < hi]
        if not tl:
            continue
        # tie-break (R6): the person seen latest within the window keeps a contested slot, then the smaller pid
        last = {pid: b for b, present in tl for pid, _, e in present if e != 0.0}
        tie = {pid: eps * (hi - last.get(pid, lo)) + 1e-9 * pid for _, present in tl for pid, _, _ in present}
        masks = _decode(tl, init, first_bin, prm, tie)
        for (b, present), m in zip(tl, masks, strict=True):
            if b >= freeze:
                break
            for i, (pid, _, _) in enumerate(present):
                if (m >> i) & 1:
                    player.setdefault(pid, set()).add(b)
            init = ([pid for pid, _, _ in present], m)
    present_bins = {pid: set(bins.b.tolist()) for pid, bins in all_bins.items()}
    player = {pid: bs & present_bins[pid] for pid, bs in player.items()}
    return Roles(all_bins, {pid: bs for pid, bs in player.items() if bs}, _over_cap(player, per_bin, prm.per_side))


def _over_cap(player: dict[int, set[int]], per_bin, per_side: int) -> int:
    """I3 on the L3 solution: bins where one side has more than per_side players."""
    n = 0
    for b, present in per_bin.items():
        cnt = {0: 0, 1: 0}
        for pid, side, _ in present:
            if b in player.get(pid, ()):
                for sd in (0, 1) if side == -2 else (side,):
                    cnt[sd] += 1
        n += int(max(cnt.values()) > per_side)
    return n


def margins(roles: Roles) -> dict[int, float]:
    """Per player person: the mean emission over his player bins."""
    out = {}
    for pid, pb in roles.player.items():
        bins = roles.bins[pid]
        e = dict(zip(bins.b.tolist(), bins.e.tolist(), strict=True))
        out[pid] = float(np.mean([e[b] for b in pb])) if pb else 0.0
    return out
