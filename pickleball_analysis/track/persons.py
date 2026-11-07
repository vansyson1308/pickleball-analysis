"""L2 of player tracking (SPEC §5.4, docs/design/M2_identity.md): one global, offline person association.

Nodes are the confirmed L1 tracklets (loose detections are not nodes); an edge a -> b means "b continues a".
Hard constraints (an edge exists only if all hold):
- C1 time order: b starts after a ends, gap g <= `l2_max_gap_s` (one person's concurrent tracklets were merged in L1);
- C2 reach: the distance from a's real end sample to b's real start sample (round a net post when they are on
  different sides beyond noise) is <= min(v g + a_max g^2 / 2, v_max g) + noise + k sigma;
- C3 appearance: rejected only above `l2_app_reject_q` of this session's same-person distance distribution;
- C4 blind gap: without appearance on both sides, g <= `l2_blind_gap_s` (admitted beyond only with matching evidence
  on both sides of the solved path).
Cost = one gap-aware likelihood: robust CV states (`track.motion`, S2) fitted on a's last `l2_state_s` and
backwards on b's first `l2_state_s`; cost = the log-LR of the two-regime motion mixture (continue: the 4-D states
compared at mid-gap; new move: a redrawn velocity) against "a new person" (`_meet`) + log(1 + g / `l2_long_gap_s`) + the appearance log-LR
(different / same person, calibrated on this session without labels) + the net prior. The objective sum(c - K) is
minimised exactly by a min-weight full bipartite matching (LAPJVsp). Windows by the successor's start time (W =
`l2_window_s`, step W/2, absolute time), links into the first half frozen (I4). A C3 conflict along a solved path
(evidence X earlier, Y later, nodes without descriptors between) is resolved by re-solving the window once with each
link of that X..Y chain forbidden and keeping the cheapest feasible solution. Afterwards every loose detection goes
to the one person whose trajectory explains it within noise (if exactly one does). Pure function of the tracklets.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import min_weight_full_bipartite_matching

from ..config import Config
from ..geometry import COURT_WIDTH_M, NET_Y_M
from . import kalman as kf
from .appearance import hellinger
from .applr import EmpiricalLR
from .motion import (
    FLIP,
    MotionConfig,
    MotionModel,
    estimate_motion,
    fit_mixture_pairs,
    fit_temperature,
    predict_back,
    robust_fit,
)
from .tracklets import Tracklet


@dataclass(frozen=True)
class L2Params:
    max_speed: float
    max_accel: float
    noise: float
    sigma_k: float
    max_gap: float
    blind_gap: float
    long_gap: float
    app_min_n: int
    reward: float
    cross_p: float
    cross_p_end: float
    window: float
    state_s: float
    head_n: int
    max_edges: int
    post_offset: float
    app_reject_q: float
    app_fallback: float
    speed_sigma: float
    area: float = 70.0
    mcfg: MotionConfig | None = None  # S2: how the session motion model is estimated
    motion: MotionModel | None = None  # S2: the session's two-regime motion model (`estimate_motion`)

    @classmethod
    def from_config(cls, cfg: Config) -> L2Params:
        pc = cfg.players
        return cls(
            max_speed=float(pc.max_speed_mps),
            max_accel=float(pc.l2_max_accel_mps2),
            noise=float(pc.gate_noise_m),
            sigma_k=float(pc.gate_sigma_k),
            max_gap=float(pc.l2_max_gap_s),
            blind_gap=float(pc.l2_blind_gap_s),
            long_gap=float(pc.l2_long_gap_s),
            app_min_n=int(pc.l2_app_min_n),
            reward=float(pc.l2_link_reward),
            cross_p=float(pc.l2_cross_p),
            cross_p_end=float(pc.l2_cross_p_end_change),
            window=float(pc.l2_window_s),
            state_s=float(pc.l2_state_s),
            head_n=int(pc.l2_head_descriptors),
            max_edges=int(pc.l2_max_edges),
            post_offset=float(pc.net_post_offset_m),
            app_reject_q=float(pc.l2_app_reject_q),
            app_fallback=float(pc.l2_app_max),
            speed_sigma=float(pc.init_speed_sigma_mps),
            area=float(pc.l2_side_area_m2),
            mcfg=MotionConfig.from_config(pc),
            motion=MotionConfig.from_config(pc).fallback(),
        )


@dataclass
class Node:
    i: int
    tr: Tracklet
    t0: float
    t1: float
    p0: np.ndarray
    p1: np.ndarray
    s0: float
    s1: float
    end: tuple[np.ndarray, np.ndarray]  # OU state + covariance at t1 (robust forward fit over the last state_s)
    start: tuple[np.ndarray, np.ndarray]  # OU state + covariance at t0 (robust backward fit, forward-time velocity)
    head: np.ndarray | None
    head_n: int


@dataclass
class Person:
    pid: int
    tracklets: list[Tracklet]
    warnings: list[dict] = field(default_factory=list)


@dataclass
class AppModel:
    """Per-session appearance calibration (S3, F-M2-54): the empirical log LR(same / different) of the Hellinger
    distance between descriptor blocks (`track.applr`), fitted on this session's same-person samples (blocks within a
    tracklet, adjacent or >= 10 s apart, and across unambiguous short links) and different-person samples (tracklets
    seen together >= 1 m apart), capped at log of the scarce side's sample count."""

    lr: EmpiricalLR
    reject: float
    n_same: int = 0
    n_diff: int = 0

    def cost(self, h: float) -> float:
        return -self.lr(h)  # -log LR(same / different)


def _fit(tr: Tracklet, prm: L2Params, at_end: bool) -> tuple[np.ndarray, np.ndarray]:
    t = np.asarray(tr.times)
    if at_end:
        idx = np.flatnonzero(t >= t[-1] - prm.state_s)
    else:
        idx = np.flatnonzero(t <= t[0] + prm.state_s)[::-1]
    xy = np.asarray(tr.xy, float)[idx]
    cov = np.asarray(tr.cov, float)[idx]
    s, p = robust_fit(t[idx], xy, cov, prm.motion)  # S2: CV (fit_q) over the last state_s, Student-t IRLS
    if not at_end:
        s, p = FLIP @ s, FLIP @ p @ FLIP  # backward fit: velocity back to forward time
    return s, p


def make_node(i: int, tr: Tracklet, prm: L2Params) -> Node:
    apps = [a for a in tr.apps if a is not None][: prm.head_n]
    return Node(
        i,
        tr,
        tr.start_t,
        tr.end_t,
        np.asarray(tr.xy[0], float),
        np.asarray(tr.xy[-1], float),
        tr.sigma(0),
        tr.sigma(len(tr) - 1),
        _fit(tr, prm, True),
        _fit(tr, prm, False),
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
    for px in (-prm.post_offset, COURT_WIDTH_M + prm.post_offset):
        post = np.array([px, NET_Y_M])
        best = min(best, float(np.hypot(*(a - post)) + np.hypot(*(post - b))))
    return best, True


def _meet(a: Node, b: Node, g: float, prm: L2Params, walk: float | None = None) -> float:
    """Motion cost = -log [p(b | a) / p_new(b)] (S2, F-M2-51), p(b | a) the two-regime mixture of `track.motion`:
    - "continue" (1 - pi(g)): a's end state predicted forward and b's start state backward to mid-gap (CV, q =
      `cont_q`), Delta = their difference, S = the sum of their covariances (no extra gate noise). Position:
      Delta_p ~ N(0, S_pp) with S_pp's eigenvalues capped at A / (2 pi), against p_new = 1 / A. Velocity (straight
      paths only): Delta_v | Delta_p ~ N(S_vp S_pp^-1 Delta_p, S_vv - S_vp S_pp^-1 S_pv) against "a new person"
      N(v_b; 0, sv^2 I + P_b,vv), the conditional covariance capped at that H0 covariance.
    - "new move" (pi(g)): b's start position = a's end position + v g with v ~ N(0, move_sv^2 I) (capped likewise);
      its velocity is a new person's, so that factor of the LR is 1.
    `walk` (round a post): |Delta_p| = walk distance - predicted travel along it (continue), = walk distance (new
    move); no velocity factor. The log-LR is scaled by the session temperature of the gap class."""
    m = prm.motion
    log_c, log_n = _meet_parts(a, b, g, prm, walk, m.cont_q, m.move_sv)
    pi = m.pi(g)
    lr = np.logaddexp(np.log1p(-pi) + log_c if pi < 1.0 else -np.inf, np.log(pi) + log_n if pi > 0.0 else -np.inf)
    return -m.temp(g) * float(lr)


def _meet_parts(
    a: Node, b: Node, g: float, prm: L2Params, walk, cont_q: float, move_sv: float, end_sigma: float | None = None
) -> tuple[float, float]:
    """(continue, new move) log-LRs against a new person (`_meet`); a's end and b's start positions each carry the
    extra error `end_sigma` (`l2_end_pos_sigma_m`)."""
    m = prm.motion
    e2 = 2.0 * (m.end_sigma if end_sigma is None else end_sigma) ** 2 * np.eye(2)
    cap = prm.area / (2 * np.pi)
    sa, pa = kf.predict(a.end[0], a.end[1], g / 2, cont_q)
    sb, pb = predict_back(b.start[0], b.start[1], g / 2, cont_q)
    s4 = pa + pb
    s4[:2, :2] += e2
    spp, v = _capped(s4[:2, :2], cap)
    if walk is None:
        d = sa[:2] - sb[:2]
    else:
        travel = 0.5 * (np.hypot(*a.end[0][2:]) + np.hypot(*b.start[0][2:])) * g
        d = v[:, -1] * max(walk - travel, 0.0)  # along the loosest axis
    log_c = -_nll(d, spp) + float(np.log(prm.area))
    if walk is None:
        log_c -= _velocity_cost(sa - sb, s4, sb[2:], pb[2:, 2:], m.sv)
    sn, vn = _capped(a.end[1][:2, :2] + b.start[1][:2, :2] + e2 + (move_sv * g) ** 2 * np.eye(2), cap)
    dn = b.p0 - a.p1 if walk is None else vn[:, -1] * walk
    log_n = -_nll(dn, sn) + float(np.log(prm.area))
    return log_c, log_n


def _capped(s: np.ndarray, cap: float) -> tuple[np.ndarray, np.ndarray]:
    """s with its eigenvalues capped at `cap`, and its eigenvectors (columns, ascending)."""
    w, v = np.linalg.eigh(s)
    return (v * np.minimum(w, cap)) @ v.T, v


def _nll(d: np.ndarray, s: np.ndarray) -> float:
    return 0.5 * float(d @ np.linalg.solve(s, d)) + 0.5 * float(np.log(np.linalg.det(2 * np.pi * s)))


def _velocity_cost(delta: np.ndarray, s4: np.ndarray, vb: np.ndarray, pbvv: np.ndarray, sv: float) -> float:
    """-log [N(Delta_v; conditional) / N(v_b; 0, sv^2 I + P_b,vv)] with the conditional covariance capped at H0's."""
    k = s4[2:, :2] @ np.linalg.inv(s4[:2, :2])
    mu = k @ delta[:2]
    sc = s4[2:, 2:] - k @ s4[:2, 2:]
    h0 = sv * sv * np.eye(2) + pbvv
    lo = np.linalg.cholesky(h0)
    li = np.linalg.inv(lo)
    w, v = np.linalg.eigh(li @ sc @ li.T)
    sc = lo @ ((v * np.clip(w, 1e-9, 1.0)) @ v.T) @ lo.T
    return _nll(delta[2:] - mu, sc) - _nll(vb, h0)


class SideContext:
    """Dead-ball context for the side-of-net prior (F-M2-46): where confirmed tracklets cross the net, and when each
    side of the net is occupied by somebody."""

    def __init__(self, tracklets: list[Tracklet], prm: L2Params) -> None:
        self.cross: list[tuple[float, float]] = []
        occ: dict[int, list[tuple[float, float]]] = {0: [], 1: []}
        for tr in tracklets:
            y = np.asarray(tr.xy, float)[:, 1]
            t = np.asarray(tr.times)
            sig = np.array([tr.sigma(k) for k in range(len(tr))])
            sure = np.abs(y - NET_Y_M) > prm.noise + prm.sigma_k * sig
            side = (y >= NET_Y_M).astype(int)
            if sure.any() and len(set(side[sure].tolist())) == 2:
                self.cross.append((tr.start_t, tr.end_t))
            k = 0
            while k < len(t):
                j = k
                while j + 1 < len(t) and side[j + 1] == side[k]:
                    j += 1
                occ[int(side[k])].append((t[k], t[j]))
                k = j + 1
        self.occ = {sd: _merge(iv) for sd, iv in occ.items()}

    def p_cross(self, a: Node, b: Node, prm: L2Params) -> float:
        """P(a person changes side between a's end and b's start): end-change dead ball (>= 2 confirmed tracklets
        cross the net inside it, or a's side is emptied during it) -> `l2_cross_p_end_change`, else `l2_cross_p`."""
        t1, t0 = a.t1, b.t0
        n = sum(1 for s0, s1 in self.cross if s1 >= t1 and s0 <= t0)
        if n >= 2:
            return prm.cross_p_end
        side = int(a.p1[1] >= NET_Y_M)
        covered = t1
        for s0, s1 in self.occ[side]:
            if s1 < covered:
                continue
            if s0 > covered + 0.5:
                break
            covered = max(covered, s1)
            if covered >= t0:
                break
        return prm.cross_p_end if covered < t0 else prm.cross_p


def _merge(iv: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for s0, s1 in sorted(iv):
        if out and s0 <= out[-1][1] + 0.5:
            out[-1] = (out[-1][0], max(out[-1][1], s1))
        else:
            out.append((s0, s1))
    return out


def edge_cost(
    a: Node, b: Node, app: tuple[np.ndarray | None, int], prm: L2Params, model: AppModel | None, ctx=None
) -> tuple[float, bool, bool] | None:
    """(cost, unverified, blind) of b continuing a, or None when a hard constraint fails. `app` = a's chain
    appearance."""
    g = b.t0 - a.t1
    if g <= 0 or g > prm.max_gap:
        return None
    app_a, n_a = app
    have_app = n_a >= prm.app_min_n and b.head_n >= prm.app_min_n
    h = hellinger(app_a, b.head) if app_a is not None and b.head is not None else None
    reject = model.reject if model is not None else prm.app_fallback
    if have_app and h is not None and h > reject:
        return None
    blind = not have_app and g > prm.blind_gap
    ok, dist, crosses = reach_ok(a, b, g, prm)
    if not ok:
        return None
    cost = _meet(a, b, g, prm, dist if crosses else None)
    cost += float(np.log1p(g / prm.long_gap))
    if have_app and h is not None and model is not None:
        cost += model.cost(h)
    if crosses:  # side-of-net prior from the dead ball between the sightings (F-M2-46)
        cost += -float(np.log(ctx.p_cross(a, b, prm) if ctx is not None else prm.cross_p))
    return cost, (g >= prm.long_gap and not have_app and not blind), blind


def reach_ok(a: Node, b: Node, g: float, prm: L2Params) -> tuple[bool, float, bool]:
    """C2 reach (module docstring): (ok, walk distance, crosses the net)."""
    tol = prm.noise + prm.sigma_k * float(np.hypot(a.s1, b.s0))
    dist, crosses = walk_distance(a.p1, b.p0, a.s1, b.s0, prm)
    v = min(max(float(np.hypot(*a.end[0][2:])), float(np.hypot(*b.start[0][2:]))), prm.max_speed)
    return dist <= min(v * g + 0.5 * prm.max_accel * g * g, prm.max_speed * g) + tol, dist, crosses


def gap_pairs(nodes: list[Node], prm: L2Params, model: AppModel | None, until_t: float):
    """Label-free cross-gap pairs of the first window (S2 fit), chosen without the motion term: (a, b) is
    unambiguous when b is the first tracklet to start within C2 reach of a on the same side of the net after a ends,
    a is the only tracklet whose first such successor is b, and the appearance LR is >= the configured minimum where
    both sides have descriptors. Negatives: tracklets seen together with a at its end (someone else) that also reach
    b. Returns [(a, b, g, [negatives])]."""
    mc = prm.mcfg
    first: dict[int, Node] = {}  # a.i -> its first reachable successor
    for a in nodes:
        for b in sorted((n for n in nodes if a.t1 < n.t0 <= a.t1 + prm.max_gap), key=lambda n: (n.t0, n.i)):
            ok, _, crosses = reach_ok(a, b, b.t0 - a.t1, prm)
            if ok and not crosses:
                first[a.i] = b
                break
    claim: dict[int, list[Node]] = {}
    by_i = {n.i: n for n in nodes}
    for ai, b in first.items():
        claim.setdefault(b.i, []).append(by_i[ai])
    out = []
    for bi, al in claim.items():
        b = by_i[bi]
        if len(al) != 1 or b.t0 >= until_t:
            continue
        a = al[0]
        if model is not None and a.head_n >= prm.app_min_n and b.head_n >= prm.app_min_n:
            ta = _own_app(a)
            if ta[0] is None or float(np.exp(-model.cost(hellinger(ta[0], b.head)))) < mc.app_lr_min:
                continue
        neg = []
        for o in nodes:
            if o is a or not (o.t0 <= a.t1 - 0.5 and o.t1 >= a.t1):  # seen together with a: someone else
                continue
            go = b.t0 - o.t1
            if 0.0 < go <= prm.max_gap and reach_ok(o, b, go, prm)[0]:
                neg.append(o)
        out.append((a, b, b.t0 - a.t1, neg))
    return out


def fit_gap_motion(nodes: list[Node], prm: L2Params, model: AppModel | None, until_t: float) -> MotionModel:
    """S2: the gap mixture (cont_q, move_sv, move_t) by ML on the first window's unambiguous cross-gap pairs, then one
    temperature per gap class on the pairwise log-LR difference against the negatives. Fallbacks when too few."""
    m, mc = prm.motion, prm.mcfg
    pairs = gap_pairs(nodes, prm, model, until_t)
    if len(pairs) < mc.min_pairs:
        return m
    gq = [0.25 * 2.0**k for k in range(0, 9)]
    gs = [m.sv * 2.0**k for k in np.arange(-1.0, 2.01, 0.25)]
    g = np.array([p[2] for p in pairs])
    lc = {q: np.array([_meet_parts(a, b, gg, prm, None, q, gs[0])[0] for a, b, gg, _ in pairs]) for q in gq}
    ln = {sv: np.array([_meet_parts(a, b, gg, prm, None, gq[0], sv)[1] for a, b, gg, _ in pairs]) for sv in gs}
    q, sv, mt = fit_mixture_pairs(lc, ln, g, 0.25 * 2.0 ** np.arange(0, 10.01, 0.25))
    best = (-np.inf, m.end_sigma)  # then the end / start position error, the mixture held
    for es in (0.0, 0.05, 0.1, 0.2, 0.35, 0.5, 0.75):
        parts = [_meet_parts(a, b, gg, prm, None, q, sv, es) for a, b, gg, _ in pairs]
        pi = -np.expm1(-g / mt)
        ll = float(np.sum(np.logaddexp(np.log1p(-pi) + [x[0] for x in parts], np.log(pi) + [x[1] for x in parts])))
        best = max(best, (ll, es))
    m = replace(
        m, cont_q=float(q), move_sv=float(sv), move_t=float(mt), end_sigma=float(best[1]), temps=(1.0, 1.0, 1.0)
    )
    p2 = replace(prm, motion=m)
    d: dict[int, list[float]] = {0: [], 1: [], 2: []}
    for a, b, gg, neg in pairs:
        ct = _meet(a, b, gg, p2)
        for o in neg:
            d[m.gap_class(gg)].append(_meet(o, b, b.t0 - o.t1, p2) - ct)
    temps = tuple(fit_temperature(d[c]) if len(d[c]) >= mc.min_pairs else 1.0 for c in range(3))
    return replace(m, temps=temps)


def calibrate_appearance(tracklets: list[Tracklet], prm: L2Params) -> AppModel | None:
    """The session's appearance model (S3) from `appearance_samples`; None with too few pairs (fixed fallback)."""
    same, diff = appearance_samples(tracklets, prm)
    if len(same) < 10 or len(diff) < 3:
        return None
    s = np.asarray(same)
    reject = float(np.quantile(s, prm.app_reject_q)) if len(s) >= 100 else float(np.mean(s) + 3.1 * np.std(s))
    return AppModel(
        EmpiricalLR.fit(same, diff), max(reject, float(np.mean(s) + 3.1 * max(np.std(s), 0.02))), len(same), len(diff)
    )


def appearance_samples(tracklets: list[Tracklet], prm: L2Params) -> tuple[list[float], list[float]]:
    """Label-free Hellinger distance samples between `head_n`-descriptor blocks. Same person: blocks of one confirmed
    tracklet (adjacent, or >= 10 s apart), and a's last block against b's first block across an unambiguous short link
    (b is the only tracklet starting < 1 s after a ends within reach of a, and a the only one ending < 1 s before b
    within reach of b). Different people: the first blocks of tracklets visible at the same time >= 1 m apart."""
    same, diff = [], []
    same += _short_link_samples(tracklets, prm)
    blocks = []
    for tr in tracklets:
        idx = [k for k, a in enumerate(tr.apps) if a is not None]
        n = prm.head_n
        bl = [
            (tr.times[idx[i]], np.mean([tr.apps[k] for k in idx[i : i + n]], axis=0))
            for i in range(0, len(idx) - n + 1, n)
        ]
        for i in range(len(bl)):
            for j in range(i + 1, len(bl)):
                if j == i + 1 or bl[j][0] - bl[i][0] >= 10.0:  # adjacent blocks (local) and >= 10 s apart
                    same.append(hellinger(bl[i][1], bl[j][1]))
        if bl:
            blocks.append((tr, bl))
    for x in range(len(blocks)):
        for y in range(x + 1, len(blocks)):
            a, ba = blocks[x]
            b, bb = blocks[y]
            if a.end_t < b.start_t or b.end_t < a.start_t:
                continue
            t = max(a.start_t, b.start_t)
            ia, ib = int(np.searchsorted(a.times, t)), int(np.searchsorted(b.times, t))
            for (ta, ma), (tb, mb) in _concurrent_blocks(ba, bb, max(a.start_t, b.start_t), min(a.end_t, b.end_t)):
                ia, ib = int(np.searchsorted(a.times, ta)), int(np.searchsorted(b.times, tb))
                if ia < len(a) and ib < len(b) and np.hypot(*(np.subtract(a.xy[ia], b.xy[ib]))) >= 1.0:
                    diff.append(hellinger(ma, mb))
    return same, diff


def _concurrent_blocks(ba: list, bb: list, t0: float, t1: float) -> list:
    """Block pairs of two tracklets seen together: for each block of a starting in [t0, t1], b's block nearest in
    time; each block of b used once (independent samples)."""
    out, used = [], set()
    for ta, ma in ba:
        if not t0 <= ta <= t1:
            continue
        j = int(np.argmin([abs(tb - ta) for tb, _ in bb]))
        if j not in used and abs(bb[j][0] - ta) <= 2.0:
            used.add(j)
            out.append(((ta, ma), bb[j]))
    if not out and ba and bb:
        out.append((ba[0], bb[0]))  # the first blocks (descriptors may start before the overlap)
    return out


def _short_link_samples(tracklets: list[Tracklet], prm: L2Params, max_gap: float = 1.0) -> list[float]:
    """Same-person distances across unambiguous short links (`appearance_samples`)."""
    ends = []
    for tr in tracklets:
        ends.append((tr, np.asarray(tr.xy[-1], float), np.asarray(tr.xy[0], float), tr.sigma(len(tr) - 1), tr.sigma(0)))

    def reach(a, b) -> bool:
        g = b[0].start_t - a[0].end_t
        if not 0.0 < g < max_gap:
            return False
        tol = prm.noise + prm.sigma_k * float(np.hypot(a[3], b[4]))
        return float(np.hypot(*(b[2] - a[1]))) <= prm.max_speed * g + tol

    succ = {id(a[0]): [b for b in ends if b is not a and reach(a, b)] for a in ends}
    pred: dict[int, list] = {}
    for a in ends:
        for b in succ[id(a[0])]:
            pred.setdefault(id(b[0]), []).append(a)
    out = []
    for a in ends:
        bs = succ[id(a[0])]
        if len(bs) != 1 or len(pred.get(id(bs[0][0]), [])) != 1:
            continue
        ta = [x for x in a[0].apps if x is not None][-prm.head_n :]
        tb = [x for x in bs[0][0].apps if x is not None][: prm.head_n]
        if len(ta) >= prm.app_min_n and len(tb) >= prm.app_min_n:
            out.append(hellinger(np.mean(ta, axis=0), np.mean(tb, axis=0)))
    return out


def _solve(rows: list[int], cols: list[int], edges: dict[tuple[int, int], float]) -> tuple[dict[int, int], float]:
    """Min sum(c - K) path-cover links {succ: pred} and the objective."""
    if not edges:
        return {}, 0.0
    ri = {a: k for k, a in enumerate(rows)}
    ci = {b: k for k, b in enumerate(cols)}
    na, nb = len(rows), len(cols)
    shift = 1.0 - min([0.0, *edges.values()])
    r, c, w = [], [], []
    for (a, b), val in edges.items():
        r += [ri[a], na + ci[b]]
        c += [ci[b], nb + ri[a]]
        w += [val + shift, shift]
    for k in ri.values():
        r.append(k)
        c.append(nb + k)
        w.append(shift)
    for k in ci.values():
        r.append(na + k)
        c.append(k)
        w.append(shift)
    m = csr_matrix((w, (r, c)), shape=(na + nb, nb + na))
    row_ind, col_ind = min_weight_full_bipartite_matching(m)
    out = {}
    for r_, c_ in zip(row_ind.tolist(), col_ind.tolist(), strict=True):
        if r_ < na and c_ < nb:
            out[cols[c_]] = rows[r_]
    return out, float(sum(edges[(a, b)] for b, a in out.items()))


def associate(tracklets: list[Tracklet], prm: L2Params, loose: list[Tracklet] = ()) -> list[Person]:
    """Persons from confirmed tracklets (each belongs to exactly one person) + loose detections given to the one
    person who explains them."""
    order = sorted(range(len(tracklets)), key=lambda k: (tracklets[k].start_t, *tracklets[k].xy[0], tracklets[k].tid))
    if tracklets:
        t_first = min(tr.start_t for tr in tracklets)
        if prm.mcfg is not None:  # S2: the session's two-regime motion model (I4: first window)
            prm = replace(prm, motion=estimate_motion(tracklets, prm.mcfg, t_first + prm.window))
    nodes = [make_node(i, tracklets[k], prm) for i, k in enumerate(order)]
    if not nodes:
        return []
    model = calibrate_appearance([n.tr for n in nodes], prm)
    if prm.mcfg is not None:  # S2: gap mixture + temperatures from the first window's unambiguous cross-gap pairs
        prm = replace(prm, motion=fit_gap_motion(nodes, prm, model, t_first + prm.window))
    ctx = SideContext([n.tr for n in nodes], prm)
    t0s = np.array([n.t0 for n in nodes])
    t1s = np.array([n.t1 for n in nodes])
    p1s = np.array([n.p1 for n in nodes])
    s1s = np.array([n.s1 for n in nodes])
    pred: dict[int, int] = {}
    has_succ = np.zeros(len(nodes), bool)
    root: dict[int, int] = {}
    chain_app: dict[int, tuple[np.ndarray | None, int]] = {}
    warn: dict[int, bool] = {}
    unresolved: list[tuple[int, int]] = []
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
            ok = (g > 0) & (g <= prm.max_gap) & near
            opts = []
            for a in cand[ok]:
                a = int(a)
                app = chain_app[a] if a in root else _tail(nodes[a], prm)
                res = edge_cost(nodes[a], nb, app, prm, model, ctx)
                if res is not None and res[0] < prm.reward:
                    opts.append((res[0], a, res[1], res[2]))
            for c, a, unv, blind in sorted(opts)[: prm.max_edges]:
                edges[(a, b)] = c - prm.reward
                info[(a, b)] = (unv, blind)
        links = _resolve(cols, edges, info, nodes, pred, chain_app, root, prm, model, unresolved)
        for b in cols:
            if t0s[b] >= freeze:
                continue
            a = links.get(b)
            if a is not None:
                pred[b] = a
                has_succ[a] = True
                warn[b] = info[(a, b)][0]
                root[b] = root.setdefault(a, a)
                own = _tail(nodes[b], prm)  # nearest-in-time block on the path (F-M2-47), never a chain mean
                chain_app[b] = own if own[1] >= prm.app_min_n else chain_app.get(a, _tail(nodes[a], prm))
            else:
                root[b] = b
                chain_app[b] = _tail(nodes[b], prm)
    persons = _persons(nodes, pred, root, warn, unresolved)
    _give_loose(persons, list(loose), prm)
    return persons


def _resolve(cols, edges, info, nodes, pred, chain_app, root, prm, model, unresolved) -> dict[int, int]:
    """Solve the window; for each C3 conflict along a solved path re-solve once per link of its X..Y chain with that
    link forbidden and keep the cheapest conflict-free solution (F-M2-37)."""
    forbidden: set[tuple[int, int]] = set()
    for _ in range(4):
        e = {k: v for k, v in edges.items() if k not in forbidden}
        links, _ = _solve(sorted({a for a, _ in e}), cols, e)
        conflicts = _path_conflicts(links, nodes, pred, chain_app, root, prm, info, model)
        if not conflicts:
            return links
        chain = conflicts[0]
        best = None
        for link in chain:
            e2 = {k: v for k, v in e.items() if k != link}
            l2, obj = _solve(sorted({a for a, _ in e2}), cols, e2)
            n_bad = len(_path_conflicts(l2, nodes, pred, chain_app, root, prm, info, model))
            key = (n_bad, obj)
            if best is None or key < best[0]:
                best = (key, link)
        forbidden.add(best[1])
    e = {k: v for k, v in edges.items() if k not in forbidden}
    links, _ = _solve(sorted({a for a, _ in e}), cols, e)
    for chain in _path_conflicts(links, nodes, pred, chain_app, root, prm, info, model):
        unresolved.append(chain[-1])
    return links


def _path_conflicts(links, nodes, pred, chain_app, root, prm, info, model) -> list[list[tuple[int, int]]]:
    """Chains of links (X..Y) between appearance evidence that disagrees (C3 along the path) or a blind link without
    matching evidence on both sides."""
    reject = model.reject if model is not None else prm.app_fallback
    fwd = {a: b for b, a in links.items()}
    out = []
    for b, a in links.items():
        blind = info.get((a, b), (False, False))[1]
        if not blind and (nodes[b].head_n < prm.app_min_n or nodes[a].tr.app_n >= prm.app_min_n):
            continue
        chain, k, back = [(a, b)], a, None
        while k is not None:
            own = _tail(nodes[k], prm)
            if own[1] >= prm.app_min_n:
                back = own
                break
            if k in root:
                app = chain_app.get(k)
                back = app if app and app[1] >= prm.app_min_n else None
                break
            p = links.get(k)
            if p is None:
                break
            chain.insert(0, (p, k))
            k = p
        ahead, k = None, b
        while k is not None:
            if nodes[k].head_n >= prm.app_min_n:
                ahead = nodes[k].head
                break
            nxt = fwd.get(k)
            if nxt is not None:
                chain.append((k, nxt))
            k = nxt
        if blind and (back is None or ahead is None):
            out.append(chain)
        elif back is not None and ahead is not None and hellinger(back[0], ahead) > reject:
            out.append(chain)
    return out


def _tail(n: Node, prm: L2Params) -> tuple[np.ndarray | None, int]:
    """Mean of a node's last `l2_head_descriptors` descriptors (the block nearest in time to its successor)."""
    apps = [a for a in n.tr.apps if a is not None][-prm.head_n :]
    return (np.mean(apps, axis=0), len(apps)) if apps else (None, 0)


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


def _persons(nodes, pred, root, warn, unresolved) -> list[Person]:
    groups: dict[int, list[int]] = {}
    for n in nodes:
        groups.setdefault(root.get(n.i, n.i), []).append(n.i)
    bad = {b for _, b in unresolved}
    out = []
    for pid, (_, members) in enumerate(sorted(groups.items())):
        members.sort()
        p = Person(pid, [nodes[m].tr for m in members])
        for m in members:
            if m in pred and (warn.get(m) or m in bad):
                a = nodes[pred[m]].tr
                reason = "appearance conflict not resolved" if m in bad else None
                w = {"frame_start": int(a.frames[-1]), "frame_end": int(nodes[m].tr.frames[0])}
                if reason:
                    w["reason"] = reason
                p.warnings.append(w)
        out.append(p)
    return out


def _give_loose(persons: list[Person], loose: list[Tracklet], prm: L2Params) -> None:
    """A loose detection (ambiguity fragment, short piece) goes to the person whose trajectory explains all of its
    samples within noise (interpolated between his samples around it, <= 1 s away), if exactly one does."""
    if not loose:
        return
    tracks = []
    for p in persons:
        t = np.concatenate([np.asarray(tr.times) for tr in p.tracklets])
        xy = np.concatenate([np.asarray(tr.xy, float) for tr in p.tracklets])
        o = np.argsort(t, kind="stable")
        tracks.append((p, t[o], xy[o]))
    for lt in loose:
        tl = np.asarray(lt.times)
        xl = np.asarray(lt.xy, float)
        sig = np.array([lt.sigma(k) for k in range(len(lt))])
        hits = []
        for p, t, xy in tracks:
            i0 = int(np.searchsorted(t, tl[0])) - 1
            i1 = int(np.searchsorted(t, tl[-1], side="right"))
            if i0 < 0 or i1 >= len(t) or tl[0] - t[i0] > 1.0 or t[i1] - tl[-1] > 1.0:
                continue
            px = np.interp(tl, t, xy[:, 0])
            py = np.interp(tl, t, xy[:, 1])
            j = np.clip(np.searchsorted(t, tl), 1, len(t) - 1)
            gap = np.minimum(np.abs(tl - t[j - 1]), np.abs(t[j] - tl))  # time to his nearest own sample
            tol = prm.noise + prm.sigma_k * sig + 0.5 * prm.max_accel * gap**2  # off a straight walk
            if np.all(np.hypot(xl[:, 0] - px, xl[:, 1] - py) <= tol):
                hits.append(p)
        if len(hits) == 1:
            hits[0].tracklets.append(lt)
            hits[0].tracklets.sort(key=lambda tr: tr.start_t)
