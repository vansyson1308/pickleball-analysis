"""L2 of player tracking (SPEC §5.4, docs/design/M2_identity.md): one global, offline person association.

Nodes are L1 tracklets; an edge a -> b means "b continues a". Hard constraints (an edge exists only if all hold):
- C1 time order: b starts after a ends (gap g <= `l2_max_gap_s`), or overlaps it by <= `l1_dup_min_s` with every
  overlapping sample agreeing within noise and no consistent offset (one person seen twice; never two people);
- C2 reach: the distance D from a's real end sample to b's real start sample (round a net post when they are on
  different sides beyond noise) is reachable: D <= min(v g + a_max g^2 / 2, v_max g) + noise + k sigma;
- C3 appearance: when both sides have >= `l2_app_min_n` descriptors, Hellinger <= `l2_app_max`;
- C4 blind gap: without that appearance evidence, g <= `l2_blind_gap_s`.
Cost c = motion^2 (velocity-extrapolated, noise + walking scaled) + velocity change^2 (noise + a_max (g + 0.5 s)
scaled) + log(1 + g / long gap) + appearance + net prior.
The objective sum(c - K) over chosen edges (K = `l2_link_reward`) is minimised exactly by a min-weight full bipartite
matching (LAPJVsp) on the outs x ins graph with dummy nodes: every tracklet is on exactly one path = one person, paths
are disjoint in time (I2) and every link is physically possible (I1). Windows are indexed by the successor's start
time (W = `l2_window_s`, step W/2, aligned to absolute time) and links into tracklets starting in the first half are
frozen, so later frames never change earlier persons (I4). Pure function of the tracklets.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import min_weight_full_bipartite_matching

from ..config import Config
from ..geometry import COURT_WIDTH_M, NET_Y_M
from .appearance import hellinger
from .tracklets import Tracklet

POST_OFFSET_M = 0.3  # net posts stand just outside the sidelines
HEAD_DESCRIPTORS = 40  # a successor is judged by its first descriptors only (causal: I4)
VEL_S = 0.5  # start/end velocities are measured over this long
MAX_EDGES = 8  # cheapest predecessors kept per successor (sparse graph)
MAX_RESOLVE = 20  # rounds of path-level C3 constraints per window


@dataclass(frozen=True)
class L2Params:
    max_speed: float
    max_accel: float
    noise: float
    sigma_k: float
    walk: float
    max_gap: float
    blind_gap: float
    long_gap: float
    app_max: float
    app_min_n: int
    reward: float
    net_cost: float
    window: float
    dup_s: float

    @classmethod
    def from_config(cls, cfg: Config) -> L2Params:
        pc = cfg.players
        return cls(
            max_speed=float(pc.max_speed_mps),
            max_accel=float(pc.l2_max_accel_mps2),
            noise=float(pc.gate_noise_m),
            sigma_k=float(pc.gate_sigma_k),
            walk=float(pc.l2_walk_mps),
            max_gap=float(pc.l2_max_gap_s),
            blind_gap=float(pc.l2_blind_gap_s),
            long_gap=float(pc.l2_long_gap_s),
            app_max=float(pc.l2_app_max),
            app_min_n=int(pc.l2_app_min_n),
            reward=float(pc.l2_link_reward),
            net_cost=float(pc.l2_net_cost),
            window=float(pc.l2_window_s),
            dup_s=float(pc.l1_dup_min_s),
        )


@dataclass
class Node:
    """What L2 uses of a tracklet: its real end samples, velocities, noise and appearance."""

    i: int
    tr: Tracklet
    t0: float
    t1: float
    p0: np.ndarray
    p1: np.ndarray
    v0: np.ndarray
    v1: np.ndarray
    s0: float
    s1: float
    head: np.ndarray | None  # mean of the first HEAD_DESCRIPTORS descriptors
    head_n: int


@dataclass
class Person:
    pid: int
    tracklets: list[Tracklet]
    warnings: list[dict] = field(default_factory=list)


def _velocity(tr: Tracklet, start: bool) -> np.ndarray:
    t = np.asarray(tr.times)
    xy = np.asarray(tr.xy, dtype=float)
    if len(t) < 2:
        return np.zeros(2)
    if start:
        k = min(int(np.searchsorted(t, t[0] + VEL_S)), len(t) - 1)
        dt, d = t[k] - t[0], xy[k] - xy[0]
    else:
        k = max(int(np.searchsorted(t, t[-1] - VEL_S)) - 1, 0)
        dt, d = t[-1] - t[k], xy[-1] - xy[k]
    return d / dt if dt > 0 else np.zeros(2)


def make_node(i: int, tr: Tracklet) -> Node:
    apps = [a for a in tr.apps if a is not None][:HEAD_DESCRIPTORS]
    return Node(
        i,
        tr,
        tr.start_t,
        tr.end_t,
        np.asarray(tr.xy[0], float),
        np.asarray(tr.xy[-1], float),
        _velocity(tr, True),
        _velocity(tr, False),
        tr.sigma(0),
        tr.sigma(len(tr) - 1),
        np.mean(apps, axis=0) if apps else None,
        len(apps),
    )


def walk_distance(a: np.ndarray, b: np.ndarray, sa: float, sb: float, prm: L2Params) -> tuple[float, bool]:
    """Distance a -> b, round a net post when they are on different sides beyond noise; and whether it crosses."""
    da, db = a[1] - NET_Y_M, b[1] - NET_Y_M
    tol_a, tol_b = prm.noise + prm.sigma_k * sa, prm.noise + prm.sigma_k * sb
    if da * db >= 0 or abs(da) <= tol_a or abs(db) <= tol_b:
        return float(np.hypot(*(b - a))), False
    best = np.inf
    for px in (-POST_OFFSET_M, COURT_WIDTH_M + POST_OFFSET_M):
        post = np.array([px, NET_Y_M])
        best = min(best, float(np.hypot(*(a - post)) + np.hypot(*(post - b))))
    return best, True


def _same_person_overlap(a: Node, b: Node, prm: L2Params) -> bool:
    """b starts while a still runs (<= dup_s): every overlapping sample pair agrees within noise and the mean offset is
    small (one person seen twice, not two people side by side)."""
    tb = np.asarray(b.tr.times)
    k = int(np.searchsorted(tb, a.t1, side="right"))
    if k == 0:
        return True
    ta = np.asarray(a.tr.times)
    xa = np.asarray(a.tr.xy, float)
    xb = np.asarray(b.tr.xy, float)[:k]
    pa = np.c_[np.interp(tb[:k], ta, xa[:, 0]), np.interp(tb[:k], ta, xa[:, 1])]
    d = xb - pa
    sig = np.sqrt(a.s1**2 + b.s0**2)
    tol = prm.noise + prm.sigma_k * sig
    return bool(np.all(np.hypot(d[:, 0], d[:, 1]) <= tol) and np.hypot(*d.mean(axis=0)) <= 0.5 * tol)


def edge_cost(a: Node, b: Node, app: tuple[np.ndarray | None, int], prm: L2Params) -> tuple[float, bool, bool] | None:
    """(cost, unverified, blind) of b continuing a, or None when a hard constraint fails. `app` = a's chain
    appearance. A blind edge (gap > `l2_blind_gap_s` without evidence at its ends) is kept only if the solved path
    has matching evidence on both sides of it (`_path_conflicts`)."""
    g = b.t0 - a.t1
    if g > prm.max_gap or b.t0 <= a.t0:
        return None
    if g <= 0:
        if -g > prm.dup_s or not _same_person_overlap(a, b, prm):
            return None
        g = 0.0
    app_a, n_a = app
    have_app = n_a >= prm.app_min_n and b.head_n >= prm.app_min_n
    h = hellinger(app_a, b.head) if app_a is not None and b.head is not None else None
    if have_app and h is not None and h > prm.app_max:
        return None
    blind = not have_app and g > prm.blind_gap  # admitted only if the path around it has matching evidence
    sig = float(np.hypot(a.s1, b.s0))
    tol = prm.noise + prm.sigma_k * sig
    dist, crosses = walk_distance(a.p1, b.p0, a.s1, b.s0, prm)
    v = min(max(float(np.hypot(*a.v1)), float(np.hypot(*b.v0))), prm.max_speed)
    if dist > min(v * g + 0.5 * prm.max_accel * g * g, prm.max_speed * g) + tol:
        return None
    ext = min(g, VEL_S)
    if crosses:
        miss = dist
    else:
        fwd = np.hypot(*(b.p0 - (a.p1 + a.v1 * ext)))
        back = np.hypot(*(a.p1 - (b.p0 - b.v0 * ext)))
        miss = 0.5 * float(fwd + back)
    cost = (miss / (tol + prm.walk * g)) ** 2 + float(np.log1p(g / prm.long_gap))
    if not crosses and a.tr.duration >= VEL_S and b.tr.duration >= VEL_S:  # velocity continuity (crossings)
        dv = float(np.hypot(*(b.v0 - a.v1)))
        cost += (dv / (0.5 + np.sqrt(2.0) * sig / VEL_S + prm.max_accel * (g + VEL_S))) ** 2
    cost += 0.5 if h is None else h / prm.app_max
    beside = min(abs(a.p1[0] - COURT_WIDTH_M / 2), abs(b.p0[0] - COURT_WIDTH_M / 2)) > COURT_WIDTH_M / 2
    if crosses and not beside and g < prm.long_gap:
        cost += prm.net_cost
    return cost, (g >= prm.long_gap and not have_app and not blind), blind


def _solve(rows: list[int], cols: list[int], edges: dict[tuple[int, int], float]) -> dict[int, int]:
    """Min sum(c - K) path-cover links {succ: pred} among `edges` {(pred, succ): c - K} (only negative ones kept)."""
    ri = {a: k for k, a in enumerate(rows)}
    ci = {b: k for k, b in enumerate(cols)}
    na, nb = len(rows), len(cols)
    shift = 1.0 - min([0.0, *edges.values()])
    r, c, w = [], [], []
    for (a, b), val in edges.items():
        r += [ri[a], na + ci[b]]  # real edge; dummy_in(b) -> dummy_out(a) completes the "both unlinked" option
        c += [ci[b], nb + ri[a]]
        w += [val + shift, shift]
    for k in ri.values():  # a without successor
        r.append(k)
        c.append(nb + k)
        w.append(shift)
    for k in ci.values():  # b without predecessor
        r.append(na + k)
        c.append(k)
        w.append(shift)
    m = csr_matrix((w, (r, c)), shape=(na + nb, nb + na))
    row_ind, col_ind = min_weight_full_bipartite_matching(m)
    out = {}
    for r_, c_ in zip(row_ind.tolist(), col_ind.tolist(), strict=True):
        if r_ < na and c_ < nb:
            out[cols[c_]] = rows[r_]
    return out


def associate(tracklets: list[Tracklet], prm: L2Params) -> list[Person]:
    """Persons from tracklets (every tracklet belongs to exactly one person)."""
    order = sorted(range(len(tracklets)), key=lambda k: (tracklets[k].start_t, *tracklets[k].xy[0], tracklets[k].tid))
    nodes = [make_node(i, tracklets[k]) for i, k in enumerate(order)]
    if not nodes:
        return []
    t0s = np.array([n.t0 for n in nodes])
    t1s = np.array([n.t1 for n in nodes])
    p1s = np.array([n.p1 for n in nodes])
    s1s = np.array([n.s1 for n in nodes])
    pred: dict[int, int] = {}
    has_succ = np.zeros(len(nodes), bool)  # nodes that already have a frozen successor
    root: dict[int, int] = {}
    chain_app: dict[int, tuple[np.ndarray | None, int]] = {}
    warn: dict[int, bool] = {}
    step = prm.window / 2
    for k in range(int(np.floor(t0s[0] / step)), int(np.floor(t0s[-1] / step)) + 1):
        lo, hi, freeze = k * step, k * step + prm.window, (k + 1) * step
        cols = [int(c) for c in np.flatnonzero((t0s >= lo) & (t0s < hi))]
        if not cols:
            continue
        cand = np.flatnonzero(~has_succ & (t1s >= t0s[cols[0]] - prm.max_gap) & (t0s < hi))
        edges: dict[tuple[int, int], float] = {}
        info: dict[tuple[int, int], tuple[bool, bool]] = {}
        for b in cols:
            nb = nodes[b]
            g = nb.t0 - t1s[cand]
            reach = prm.max_speed * np.maximum(g, 0.0) + prm.noise + prm.sigma_k * np.hypot(s1s[cand], nb.s0)
            near = np.hypot(p1s[cand, 0] - nb.p0[0], p1s[cand, 1] - nb.p0[1]) <= reach
            ok = (g <= prm.max_gap) & (g >= -prm.dup_s) & (t0s[cand] < nb.t0) & near
            opts = []
            for a in cand[ok]:
                a = int(a)
                app = chain_app[a] if a in root else _own_app(nodes[a])
                res = edge_cost(nodes[a], nb, app, prm)
                if res is not None and res[0] < prm.reward:
                    opts.append((res[0], a, res[1], res[2]))
            for c, a, unv, blind in sorted(opts)[:MAX_EDGES]:
                edges[(a, b)] = c - prm.reward
                info[(a, b)] = (unv, blind)
        rows = sorted({a for a, _ in edges})
        links = _solve(rows, cols, edges) if edges else {}
        for _ in range(MAX_RESOLVE):  # C3 along paths: lazy constraints, re-solve without the offending links
            bad = _path_conflicts(links, nodes, pred, chain_app, root, prm, info)
            if not bad:
                break
            for e in bad:
                edges.pop(e, None)
            rows = sorted({a for a, _ in edges})
            links = _solve(rows, cols, edges) if edges else {}
        for b in cols:
            if t0s[b] >= freeze:
                continue
            a = links.get(b)
            if a is not None:
                pred[b] = a
                has_succ[a] = True
                warn[b] = info[(a, b)][0]
                r = root.setdefault(a, a)
                root[b] = r
                chain_app[b] = _merge_app(chain_app.get(a, _own_app(nodes[a])), _own_app(nodes[b]))
            else:
                root[b] = b
                chain_app[b] = _own_app(nodes[b])
    return _persons(nodes, pred, root, warn)


def _evidence_back(k, nodes, links, pred, chain_app, root, prm: L2Params):
    """Appearance of the nearest node at or before k on its solved path with >= `l2_app_min_n` descriptors (or the
    accumulated appearance of a frozen chain); None if there is none."""
    while k is not None:
        own = _own_app(nodes[k])
        if own[1] >= prm.app_min_n:
            return own
        if k in root:
            app = chain_app.get(k)
            return app if app and app[1] >= prm.app_min_n else None
        k = links.get(k, pred.get(k))
    return None


def _evidence_fwd(k, nodes, fwd, prm: L2Params):
    while k is not None:
        n = nodes[k]
        if n.head_n >= prm.app_min_n:
            return n.head
        k = fwd.get(k)
    return None


def _path_conflicts(links, nodes, pred, chain_app, root, prm: L2Params, info) -> list[tuple[int, int]]:
    """C3/C4 along the whole solved path, not only on single edges (lazy constraints):
    - a link (a, b) where b has evidence and the nearest earlier evidence on the path (across nodes without
      descriptors) is someone else;
    - a blind link (gap > `l2_blind_gap_s`) without matching evidence on both sides of it along the path."""
    fwd = {a: b for b, a in links.items()}
    bad = []
    for b, a in links.items():
        nb = nodes[b]
        if info.get((a, b), (False, False))[1]:
            back = _evidence_back(a, nodes, links, pred, chain_app, root, prm)
            ahead = _evidence_fwd(b, nodes, fwd, prm)
            if back is None or ahead is None or hellinger(back[0], ahead) > prm.app_max:
                bad.append((a, b))
            continue
        if nb.head_n < prm.app_min_n or nodes[a].tr.app_n >= prm.app_min_n:
            continue  # b has no evidence, or a has its own (the edge itself was checked)
        prev = _evidence_back(a, nodes, links, pred, chain_app, root, prm)
        if prev is not None and hellinger(prev[0], nb.head) > prm.app_max:
            bad.append((a, b))
    return bad


def _own_app(n: Node) -> tuple[np.ndarray | None, int]:
    a = n.tr.app_sum
    return (None, 0) if a is None else (a / n.tr.app_n, n.tr.app_n)


def _merge_app(x: tuple, y: tuple) -> tuple[np.ndarray | None, int]:
    (ma, na), (mb, nb) = x, y
    if ma is None:
        return mb, nb
    if mb is None:
        return ma, na
    return (ma * na + mb * nb) / (na + nb), na + nb


def _persons(nodes: list[Node], pred: dict[int, int], root: dict[int, int], warn: dict[int, bool]) -> list[Person]:
    groups: dict[int, list[int]] = {}
    for n in nodes:
        groups.setdefault(root.get(n.i, n.i), []).append(n.i)
    out = []
    for pid, (_, members) in enumerate(sorted(groups.items())):
        members.sort()
        p = Person(pid, [nodes[m].tr for m in members])
        for m in members:
            if warn.get(m) and m in pred:
                a = nodes[pred[m]].tr
                p.warnings.append({"frame_start": int(a.frames[-1]), "frame_end": int(nodes[m].tr.frames[0])})
        out.append(p)
    return out
