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
link of that X..Y chain forbidden and keeping the cheapest feasible solution. Afterwards the loose pieces (L1 tracklets
too short to be nodes) are optional nodes: inserted into a person's gap when the same terms beat the stray hypothesis
(`insert_loose`, F-M2-56). Pure function of the tracklets.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import min_weight_full_bipartite_matching

from ..config import Config
from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M
from . import kalman as kf
from .appearance import hellinger
from .applr import EmpiricalLR
from .linkprior import LinkPrior, fit_gap, prior_odds
from .motion import (
    FLIP,
    MotionConfig,
    MotionModel,
    estimate_motion,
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
    app_lr: tuple = (5, 4, (0.05, 0.1, 0.2))  # S3: (folds, knots_max, min block shares) of the LR model choice
    ec_half: float = 5.0  # S4: half-length of an end-change interval (s)
    ec_max_hyp: int = 6  # S4: end-change hypotheses tested per window
    game_s: float = 900.0  # S4: mean length of a game (s): the end-change prior
    rally_max: float = 60.0  # S4: a provisional rally longer than this is a detector merge, not a rally
    link: LinkPrior | None = None  # S5: prior odds and gap term (`estimate_link_prior`); None = old reward + log1p
    gap_sigma_min: float = 0.5  # S5: floor of the fitted log-gap sigma
    ambiguity_lr: float = 20.0  # S5: a link stands only if it beats every alternative by this LR
    # F-M2-56: (duplicate dist, side margin, back margin (m), min frames, share fallback) of the stray prior
    stray: tuple = (1.5, 0.5, 1.5, 300, 0.5)
    loose_insert: bool = False  # F-M2-56: loose pieces are optional nodes (False: dropped)
    loose_ends: bool = False  # F-M2-56: pieces may also extend a person before his first / after his last tracklet
    per_side: int = 2  # F-M2-56: players per side (the "all players visible" frames of the stray rate)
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
            app_lr=(
                int(pc.l2_app_lr_folds),
                int(pc.l2_app_lr_knots_max),
                tuple(float(x) for x in pc.l2_app_lr_min_block),
            ),
            ec_half=float(pc.l2_end_change_half_s),
            ec_max_hyp=int(pc.l2_end_change_max_hyp),
            game_s=float(pc.l2_game_s),
            rally_max=float(pc.l2_rally_max_s),
            link=LinkPrior(
                float(pc.l2_link_reward),
                float(np.log(pc.l2_gap_median_fallback_s)),
                float(pc.l2_gap_sigma_fallback),
                float(np.log(pc.l2_end_rate_fallback_hz)),
                tail_w=float(pc.l2_gap_tail_weight),
                tail_lo=float(pc.l2_gap_tail_min_s),
                tail_hi=float(pc.l2_max_gap_s),
            ),
            gap_sigma_min=float(pc.l2_gap_sigma_min),
            ambiguity_lr=float(pc.l2_ambiguity_lr),
            stray=(
                float(pc.l2_stray_dist_m),
                float(pc.l2_stray_side_m),
                float(pc.l2_stray_back_m),
                int(pc.l2_stray_min_frames),
                float(pc.l2_stray_share_fallback),
            ),
            loose_insert=bool(pc.l2_loose_insert),
            loose_ends=bool(pc.l2_loose_ends),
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
    distance between descriptor blocks (`track.applr`, a smooth monotone model chosen by CV), fitted on this session's
    same-person samples (blocks within a tracklet: next and >= 10 s later, and across unambiguous short links) and different-person samples (tracklets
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
    """(continue, new move) log-LRs against a new person (`_meet`). a's end and b's start positions each carry an
    extra error: Gaussian (`l2_end_pos_sigma_m`, or `end_sigma`) or, with probability `l2_end_jump_weight` per end, a
    box jump (`l2_end_jump_sigma_m`, Q1): the likelihoods are the mixture over the two ends' error components."""
    m = prm.motion
    combos = [(0.0, 2.0 * end_sigma**2)] if end_sigma is not None else m.end_combos()
    pred = _meet_pred(a, b, g, cont_q)
    lc, ln = [], []
    for lw, e2 in combos:
        c, n = _meet_parts_e2(a, b, g, prm, walk, cont_q, move_sv, e2, pred)
        lc.append(lw + c)
        ln.append(lw + n)
    if len(combos) == 1:
        return lc[0], ln[0]
    return float(np.logaddexp.reduce(lc)), float(np.logaddexp.reduce(ln))


def _meet_pred(a: Node, b: Node, g: float, cont_q: float):
    """a's end state predicted forward and b's start state backward to mid-gap (shared by the error components)."""
    sa, pa = kf.predict(a.end[0], a.end[1], g / 2, cont_q)
    sb, pb = predict_back(b.start[0], b.start[1], g / 2, cont_q)
    return sa, pa, sb, pb


def _meet_parts_e2(
    a: Node, b: Node, g: float, prm: L2Params, walk, cont_q: float, move_sv: float, e2v: float, pred=None
):
    """`_meet_parts` for one end-error component: extra position variance `e2v` per axis (both ends together)."""
    m = prm.motion
    e2 = e2v * np.eye(2)
    cap = prm.area / (2 * np.pi)
    sa, pa, sb, pb = _meet_pred(a, b, g, cont_q) if pred is None else pred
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
    """s (2 x 2 symmetric) with its eigenvalues capped at `cap`, and its eigenvectors (columns, ascending)."""
    w, v = _eigh2(s)
    return (v * np.minimum(w, cap)) @ v.T, v


def _eigh2(s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Eigen-decomposition of a symmetric 2 x 2 matrix in closed form (ascending, as numpy.linalg.eigh)."""
    a, b, c = float(s[0, 0]), 0.5 * float(s[0, 1] + s[1, 0]), float(s[1, 1])
    m, r = 0.5 * (a + c), float(np.hypot(0.5 * (a - c), b))
    if r < 1e-15 * max(abs(m), 1e-300):
        return np.array([m, m]), np.eye(2)
    th = 0.5 * float(np.arctan2(2.0 * b, a - c))  # angle of the larger eigenvalue's eigenvector
    co, si = float(np.cos(th)), float(np.sin(th))
    return np.array([m - r, m + r]), np.array([[-si, co], [co, si]])


def _inv2(s: np.ndarray) -> np.ndarray:
    det = s[0, 0] * s[1, 1] - s[0, 1] * s[1, 0]
    return np.array([[s[1, 1], -s[0, 1]], [-s[1, 0], s[0, 0]]]) / det


def _nll(d: np.ndarray, s: np.ndarray) -> float:
    """-log N(d; 0, s) for a 2-vector (closed form)."""
    det = float(s[0, 0] * s[1, 1] - s[0, 1] * s[1, 0])
    q = float(s[1, 1] * d[0] ** 2 - (s[0, 1] + s[1, 0]) * d[0] * d[1] + s[0, 0] * d[1] ** 2) / det
    return 0.5 * q + 0.5 * float(np.log((2 * np.pi) ** 2 * det))


def _velocity_cost(delta: np.ndarray, s4: np.ndarray, vb: np.ndarray, pbvv: np.ndarray, sv: float) -> float:
    """-log [N(Delta_v; conditional) / N(v_b; 0, sv^2 I + P_b,vv)] with the conditional covariance capped at H0's."""
    k = s4[2:, :2] @ _inv2(s4[:2, :2])
    mu = k @ delta[:2]
    sc = s4[2:, 2:] - k @ s4[:2, 2:]
    h0 = sv * sv * np.eye(2) + pbvv
    lo = np.linalg.cholesky(h0)
    li = _inv2(lo)
    w, v = _eigh2(li @ sc @ li.T)
    sc = lo @ ((v * np.clip(w, 1e-9, 1.0)) @ v.T) @ lo.T
    return _nll(delta[2:] - mu, sc) - _nll(vb, h0)


@dataclass(frozen=True)
class SideContext:
    """Side-of-net prior under one end-change hypothesis (S4, F-M2-53). `ec` = the end-change intervals E of the
    hypothesis: a link whose gap meets an E changes side with P = `l2_cross_p_end_change` (everybody present changes
    side), any other link with P = `l2_cross_p`. `cross` = (tracklet index, time) where a confirmed tracklet is
    first seen surely on the other side of the net (noise-aware, as `walk_distance`)."""

    ec: tuple[tuple[float, float], ...] = ()
    cross: tuple[tuple[int, float], ...] = ()

    @classmethod
    def build(cls, nodes: list[Node], prm: L2Params) -> SideContext:
        """A tracklet crosses when its robust start and end states (`l2_state_s` fits) lie on different sides of the
        net, each by more than `gate_sigma_k` of its own y sigma; the crossing time is where its 1-s moving average of
        y last leaves the start side."""
        cross = []
        for n in nodes:
            (s0, p0), (s1, p1) = n.start, n.end
            d0, d1 = s0[1] - NET_Y_M, s1[1] - NET_Y_M
            if d0 * d1 >= 0 or abs(d0) <= prm.sigma_k * np.sqrt(p0[1, 1]) or abs(d1) <= prm.sigma_k * np.sqrt(p1[1, 1]):
                continue
            t = np.asarray(n.tr.times, float)
            y = np.asarray(n.tr.xy, float)[:, 1]
            k = max(int(round(1.0 / max(float(np.median(np.diff(t))), 1e-3))), 1) if len(t) > 1 else 1
            ma = np.convolve(y, np.ones(k) / k, mode="valid") if len(y) >= k else y
            j = np.flatnonzero(np.sign(ma - NET_Y_M) == np.sign(d0))  # last moment on the start side
            tc = float(t[min(int(j[-1]) + 1 + k // 2, len(t) - 1)]) if len(j) else 0.5 * (n.t0 + n.t1)
            cross.append((n.i, tc))
        return cls((), tuple(cross))

    def with_ec(self, ec) -> SideContext:
        return replace(self, ec=tuple(sorted(ec)))

    def in_ec(self, t1: float, t0: float) -> bool:
        return any(e0 <= t0 and t1 <= e1 for e0, e1 in self.ec)

    def p_cross(self, a: Node, b: Node, prm: L2Params) -> float:
        """P(a person changes side between a's end and b's start) under this hypothesis."""
        return prm.cross_p_end if self.in_ec(a.t1, b.t0) else prm.cross_p

    def side_cost(self, a: Node, b: Node, crosses: bool, prm: L2Params) -> float:
        """-log P(the side change a -> b shows) for a link across the net. A link that stays on its side costs nothing
        under either hypothesis: in an end change a person makes several links and only one of them crosses, so
        "this link does not cross" is no evidence against it; a person seen on one side all through E is
        (`end_change_terms`). Outside an end change -log(1 - cross_p) ~ 0.005 is left out."""
        return -float(np.log(self.p_cross(a, b, prm))) if crosses else 0.0


def end_change_terms(nodes: list[Node], ctx: SideContext, e: tuple[float, float], prm: L2Params) -> float:
    """Tracklet part of the cost of an end change in E = e, relative to none (S4): a tracklet first seen surely across
    the net inside E changes side as the hypothesis says (-log P_ec + log cross_p); one seen on one side all through E
    does not (-log(1 - P_ec) + log(1 - cross_p))."""
    e0, e1 = e
    crossed = {i for i, t in ctx.cross if e0 <= t <= e1}
    out = len(crossed) * float(np.log(prm.cross_p) - np.log(prm.cross_p_end))
    lone = float(np.log1p(-prm.cross_p) - np.log1p(-prm.cross_p_end))
    for n in nodes:
        if n.i not in crossed and n.t0 <= e0 and n.t1 >= e1:
            out += lone
    return out


@dataclass(frozen=True)
class LinkTerms:
    """The evidence terms of "b continues a" (costs = -log LR), shared by L2 (`edge_cost`) and L4 (`ids`): one motion
    LR, one gap term, one appearance LR and one side prior, each computed once here."""

    g: float
    motion: float
    gap: float
    app: float
    side: float
    have_app: bool
    blind: bool
    crosses: bool


def link_terms(
    a: Node, b: Node, app: tuple[np.ndarray | None, int], prm: L2Params, model: AppModel | None, ctx=None
) -> LinkTerms | None:
    """The terms of b continuing a, or None when a hard constraint (C1-C3) fails. `app` = a's chain appearance."""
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
    motion = _meet(a, b, g, prm, dist if crosses else None)
    gap = prm.link.gap_cost(g) if prm.link is not None else float(np.log1p(g / prm.long_gap))  # S5
    app_c = model.cost(h) if have_app and h is not None and model is not None else 0.0
    # side-of-net prior under the end-change hypothesis (S4)
    side_ch = crosses or changes_side(a, b, prm)
    side = ctx.side_cost(a, b, side_ch, prm) if ctx is not None else (-float(np.log(prm.cross_p)) if side_ch else 0.0)
    return LinkTerms(g, motion, gap, app_c, side, have_app, blind, side_ch)


def edge_cost(
    a: Node, b: Node, app: tuple[np.ndarray | None, int], prm: L2Params, model: AppModel | None, ctx=None
) -> tuple[float, bool, bool] | None:
    """(cost, unverified, blind) of b continuing a, or None when a hard constraint fails. `app` = a's chain
    appearance. Cost = the sum of `link_terms`."""
    t = link_terms(a, b, app, prm, model, ctx)
    if t is None:
        return None
    cost = t.motion + t.gap + t.app + t.side
    return cost, (t.g >= prm.long_gap and not t.have_app and not t.blind), t.blind


def changes_side(a: Node, b: Node, prm: L2Params) -> bool:
    """a's robust end state and b's robust start state lie on different sides of the net, each by more than
    `gate_sigma_k` of its own y sigma (S4): the person changed side even when the raw end samples are near the net."""
    (sa, pa), (sb, pb) = a.end, b.start
    da, db = sa[1] - NET_Y_M, sb[1] - NET_Y_M
    k = prm.sigma_k
    return bool(da * db < 0 and abs(da) > k * np.sqrt(pa[1, 1]) and abs(db) > k * np.sqrt(pb[1, 1]))


def reach_ok(a: Node, b: Node, g: float, prm: L2Params) -> tuple[bool, float, bool]:
    """C2 reach (module docstring): (ok, walk distance, crosses the net)."""
    tol = prm.noise + prm.sigma_k * float(np.hypot(a.s1, b.s0))
    dist, crosses = walk_distance(a.p1, b.p0, a.s1, b.s0, prm)
    v = min(max(float(np.hypot(*a.end[0][2:])), float(np.hypot(*b.start[0][2:]))), prm.max_speed)
    return dist <= min(v * g + 0.5 * prm.max_accel * g * g, prm.max_speed * g) + tol, dist, crosses


def gap_pairs(nodes: list[Node], prm: L2Params, model: AppModel | None, until_t: float):
    """Label-free cross-gap pairs of the first window (S5 gap-body fit), chosen without the motion term: (a, b) is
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


def calibrate_appearance(tracklets: list[Tracklet], prm: L2Params) -> AppModel | None:
    """The session's appearance model (S3) from `appearance_samples`; None with too few pairs (fixed fallback)."""
    same, diff = appearance_samples(tracklets, prm)
    if len(same) < 10 or len(diff) < 3:
        return None
    s = np.asarray(same)
    # the empirical q-quantile needs >= 1 / (1 - q) samples (else it is the sample maximum: one contaminated block
    # sets C3); below that the Gaussian equivalent mean + 3.1 sd (round 16)
    enough = len(s) >= 1.0 / max(1.0 - prm.app_reject_q, 1e-9)
    reject = float(np.quantile(s, prm.app_reject_q)) if enough else float(np.mean(s) + 3.1 * np.std(s))
    folds, knots, blocks = prm.app_lr
    return AppModel(
        EmpiricalLR.fit(same, diff, folds, knots, blocks),
        max(reject, float(np.mean(s) + 3.1 * max(np.std(s), 0.02))),
        len(same),
        len(diff),
    )


def appearance_samples(tracklets: list[Tracklet], prm: L2Params) -> tuple[list[float], list[float]]:
    """Label-free Hellinger distance samples between `head_n`-descriptor blocks. Same person: blocks of one confirmed
    tracklet (each block once with the next and once with the first block >= 10 s later: linear in the tracklet's
    length, so one long tracklet does not dominate), and a's last block against b's first block across an unambiguous
    short link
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
        for i in range(len(bl) - 1):  # each block once with the next one, once with the first >= 10 s later
            same.append(hellinger(bl[i][1], bl[i + 1][1]))
            far = next((j for j in range(i + 2, len(bl)) if bl[j][0] - bl[i][0] >= 10.0), None)
            if far is not None:
                same.append(hellinger(bl[i][1], bl[far][1]))
        if bl:
            blocks.append((tr, bl))
    blocks.sort(key=lambda b: b[0].start_t)  # sweep over start times: only tracklets that overlap in time
    for x in range(len(blocks)):
        for y in range(x + 1, len(blocks)):
            a, ba = blocks[x]
            b, bb = blocks[y]
            if b.start_t > a.end_t:
                break
            if a.end_t < b.start_t or b.end_t < a.start_t:
                continue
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

    by_start = sorted(ends, key=lambda e: e[0].start_t)
    st = np.array([e[0].start_t for e in by_start])

    def after(a):  # starts within (end, end + max_gap): the only ones `reach` can accept
        lo, hi = np.searchsorted(st, a[0].end_t, side="right"), np.searchsorted(st, a[0].end_t + max_gap, side="left")
        return by_start[lo:hi]

    succ = {id(a[0]): [b for b in after(a) if b is not a and reach(a, b)] for a in ends}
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


def associate(
    tracklets: list[Tracklet], prm: L2Params, loose: list[Tracklet] = (), rallies=(), report: dict | None = None
) -> list[Person]:
    """Persons from confirmed tracklets (each belongs to exactly one person) + loose detections given to the one
    person who explains them. `rallies` = (t_start, t_end) intervals (end changes happen in dead balls); `report`
    receives "end_changes": the end-change intervals taken (S4)."""
    order = sorted(range(len(tracklets)), key=lambda k: (tracklets[k].start_t, *tracklets[k].xy[0], tracklets[k].tid))
    if tracklets:
        t_first = min(tr.start_t for tr in tracklets)
        if prm.mcfg is not None:  # S2: the session's two-regime motion model (I4: first window)
            prm = replace(prm, motion=estimate_motion(tracklets, prm.mcfg, t_first + prm.window))
    nodes = [make_node(i, tracklets[k], prm) for i, k in enumerate(order)]
    if not nodes:
        return []
    model = calibrate_appearance([n.tr for n in nodes], prm)
    # S2 gap mixture (cont_q, move_sv, move_t, end_sigma) and the motion temperatures: derived fallbacks only (R15,
    # round 15 Q2): the first window's unambiguous pairs are selected on the very quantity being estimated
    if prm.link is not None:  # S5: link prior odds (the reward) and gap term from the first pass
        prm = replace(prm, link=estimate_link_prior(nodes, prm, model, t_first + prm.window))
        prm = replace(prm, reward=prm.link.log_odds)
    cut: list[dict] = []
    ctx0 = SideContext.build(nodes, prm)
    decided: list[tuple[float, float]] = []  # end-change intervals taken (S4)
    rl = sorted((float(a), float(b)) for a, b in rallies if float(b) - float(a) <= prm.rally_max)  # else a merge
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
        ctx = ctx0.with_ec(decided)
        slack = float(np.log(prm.cross_p_end / prm.cross_p))  # how much cheaper a crossing can get under an end change
        opts: list[tuple[float, int, int, bool, bool, bool]] = []  # (cost under ctx, a, b, unverified, blind, crosses)
        for b in cols:
            nb = nodes[b]
            g = nb.t0 - t1s[cand]
            reach = prm.max_speed * np.maximum(g, 0.0) + prm.noise + prm.sigma_k * np.hypot(s1s[cand], nb.s0)
            near = np.hypot(p1s[cand, 0] - nb.p0[0], p1s[cand, 1] - nb.p0[1]) <= reach
            ok = (g > 0) & (g <= prm.max_gap) & near
            for a in cand[ok]:
                a = int(a)
                app = chain_app[a] if a in root else _tail(nodes[a], prm)
                res = edge_cost(nodes[a], nb, app, prm, model, ctx)
                if res is None:
                    continue
                crosses = walk_distance(nodes[a].p1, nb.p0, nodes[a].s1, nb.s0, prm)[1]
                crosses = crosses or changes_side(nodes[a], nb, prm)  # the side term's notion (edge_cost)
                if res[0] < prm.reward + (slack if crosses else 0.0):
                    opts.append((res[0], a, b, res[1], res[2], crosses))
        sides = {(a, b): cr for _, a, b, _, _, cr in opts}
        best = None
        for hyp in [None, *_ec_candidates(opts, nodes, ctx0, decided, lo, hi, rl, prm)]:
            ctx_h = ctx if hyp is None else ctx0.with_ec([*decided, hyp])
            edges, info = _hyp_edges(opts, nodes, ctx, ctx_h, prm)
            unres: list[tuple[int, int]] = []
            links = _resolve(cols, edges, info, nodes, pred, chain_app, root, prm, model, unres)
            obj = sum(edges[(a, b)] for b, a in links.items())
            obj += _chain_side_cost(links, nodes, pred, ctx_h, sides, prm)
            if hyp is not None:
                obj += end_change_terms(nodes, ctx0, hyp, prm) + _ec_prior_cost(hyp, lo, hi, rl, prm)
            if best is None or obj < best[0] - 1e-9:
                best = (obj, hyp, links, info, unres, edges)
        _, hyp, links, info, unres, _ = best
        unresolved += unres
        if prm.link is not None and prm.ambiguity_lr > 0:  # S5: ambiguity rule (after the global solve)
            links = _ambiguity_cut(links, best[5], nodes, cols, freeze, t0s, prm, cut)
        if hyp is not None:  # decided on this window's data (I4: nothing later changes it)
            decided.append(hyp)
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
    ctx_f = ctx0.with_ec(decided)
    stray = estimate_stray([n.tr for n in nodes], list(loose), rl, prm)
    pieces = list(loose) if prm.loose_insert else []
    n_ins = insert_loose(persons, pieces, prm, model, ctx_f, stray, {id(n.tr): n for n in nodes})
    if report is not None:
        report["_session"] = (prm, model, ctx_f, stray)  # L4 uses the same terms (not serialised)
        report["loose"] = {
            "pieces": len(loose),
            "inserted": n_ins,
            "stray_share": round(stray.share, 4),
            "stray_log_odds": round(stray.log_odds, 3),
            "stray_rate": round(stray.rate, 5),
            "frames_all_visible": stray.n_frames,
        }
        report["end_changes"] = [{"t_start": round(e0, 2), "t_end": round(e1, 2)} for e0, e1 in decided]
        report["cut_links"] = cut
        if prm.link is not None:
            lk = prm.link
            report["link_prior"] = {
                "log_odds": round(lk.log_odds, 3),
                "gap_median_s": round(float(np.exp(lk.gap_mu)), 3),
                "gap_sigma": round(lk.gap_sigma, 3),
                "gap_tail_weight": round(lk.tail_w, 4),
                "end_rate_hz": round(float(np.exp(lk.log_rate)), 3),
                "pairs": lk.n_pairs,
                "starts": lk.n_starts,
                "marginal_odds": round(lk.marginal_odds, 3),
            }
    return persons


def estimate_link_prior(nodes: list[Node], prm: L2Params, model: AppModel | None, until_t: float) -> LinkPrior:
    """S5 first pass (first window, I4): the log-normal body of the continuation gap from the unambiguous cross-gap
    pairs (`gap_pairs`, >= `l2_motion_min_pairs` of them, else the fallback; the derived tail is kept) and the rate of tracklet ends (fallback with
    none). The prior odds a link decision needs are those of a start that has a feasible predecessor: a start with none
    is new for sure and never a link candidate. Among the feasible starts the new persons cannot be told without
    labels, so the odds are the configured value (derived on labelled scenes); the session's marginal odds over all
    starts (Laplace, starts with no feasible predecessor = new) are reported only (`n_starts`, `marginal_odds`)."""
    lk = prm.link
    t_first = min(n.t0 for n in nodes)
    pairs = gap_pairs(nodes, prm, model, until_t)
    mu, sd, n_pairs = lk.gap_mu, lk.gap_sigma, 0
    body = [p[2] for p in pairs if p[2] < lk.tail_lo]  # the body: gaps below the tail (the tail is derived)
    if prm.mcfg is not None and len(body) >= prm.mcfg.min_pairs:
        mu, sd = fit_gap(body, prm.gap_sigma_min)
        n_pairs = len(body)
    starts = [b for b in nodes if b.t0 < until_t]
    n_new = 0
    for b in starts:
        feasible = False
        for a in nodes:
            g = b.t0 - a.t1
            if 0.0 < g <= prm.max_gap and reach_ok(a, b, g, prm)[0]:
                feasible = True
                break
        n_new += not feasible
    ends = sum(1 for n in nodes if n.t1 < until_t)
    span = min(until_t, max(n.t1 for n in nodes)) - t_first
    log_rate = float(np.log(ends / span)) if ends and span > 0 else lk.log_rate
    return replace(
        lk,
        gap_mu=mu,
        gap_sigma=sd,
        log_rate=log_rate,
        n_pairs=n_pairs,
        n_starts=len(starts),
        marginal_odds=prior_odds(len(starts), n_new),
    )


def _ambiguity_cut(links, edges, nodes, cols, freeze, t0s, prm: L2Params, cut: list) -> dict[int, int]:
    """S5: a solved link a -> b stands only if it beats b's best alternative (another predecessor, or a new person)
    and a's (another successor, or the end) by >= log `l2_ambiguity_lr`; otherwise it is cut and reported (L4
    decides with appearance). Links into the frozen half only (the rest is decided in the next window)."""
    need = float(np.log(prm.ambiguity_lr))
    out = {}
    for b, a in links.items():
        e = edges[(a, b)]
        alt_b = min([0.0, *(v for (x, y), v in edges.items() if y == b and x != a)])
        alt_a = min([0.0, *(v for (x, y), v in edges.items() if x == a and y != b)])
        if t0s[b] < freeze and min(alt_b, alt_a) - e < need:
            cut.append(
                {
                    "frame_start": int(nodes[a].tr.frames[-1]),
                    "frame_end": int(nodes[b].tr.frames[0]),
                    "margin": round(float(min(alt_b, alt_a) - e), 2),
                }
            )
            continue
        out[b] = a
    return out


def _hyp_edges(opts, nodes, ctx, ctx_h, prm: L2Params):
    """The window's edges {(a, b): cost - reward} under hypothesis ctx_h (costs were evaluated under ctx): the side
    term swapped, cost < reward, the `l2_max_edges` cheapest per successor."""
    per_b: dict[int, list] = {}
    for c, a, b, unv, blind, crosses in opts:
        if ctx_h is not ctx:
            na, nb = nodes[a], nodes[b]
            c += ctx_h.side_cost(na, nb, crosses, prm) - ctx.side_cost(na, nb, crosses, prm)
        if c < prm.reward:
            per_b.setdefault(b, []).append((c, a, unv, blind))
    edges: dict[tuple[int, int], float] = {}
    info: dict[tuple[int, int], tuple[bool, bool]] = {}
    for b, lst in per_b.items():
        for c, a, unv, blind in sorted(lst)[: prm.max_edges]:
            edges[(a, b)] = c - prm.reward
            info[(a, b)] = (unv, blind)
    return edges, info


def _sure_side(s: np.ndarray, p: np.ndarray, prm: L2Params) -> int | None:
    d = s[1] - NET_Y_M
    return None if abs(d) <= prm.sigma_k * np.sqrt(p[1, 1]) else int(d > 0)


def _chain_side_cost(links, nodes, pred, ctx: SideContext, sides, prm: L2Params) -> float:
    """Side changes the window's links make without any single link (or tracklet) showing it surely (S4): along each
    solved path, the last sure side before a link and the first sure side after it differ although no link or
    tracklet on that stretch crosses surely. Each costs -log P(cross) of the hypothesis (the stretch meets an end
    change or not). Used to compare hypotheses; the per-link side term already charges the sure crossings."""
    fwd = {a: b for b, a in links.items()}
    crossing = {i for i, _ in ctx.cross}
    seen, out = set(), 0.0
    for b, a in links.items():
        if sides.get((a, b)):
            continue
        k, back = a, None  # last sure side at or before a's end
        while k is not None:
            n = nodes[k]
            if k in crossing:
                break
            sd = _sure_side(*n.end, prm)
            if sd is None:
                sd = _sure_side(*n.start, prm)
            if sd is not None:
                back = (sd, n.t1, k)
                break
            p = links.get(k, pred.get(k))
            if p is not None and sides.get((p, k)):
                break
            k = p
        k, ahead = b, None
        while k is not None:
            n = nodes[k]
            if k in crossing:
                break
            sd = _sure_side(*n.start, prm)
            if sd is None:
                sd = _sure_side(*n.end, prm)
            if sd is not None:
                ahead = (sd, n.t0, k)
                break
            q = fwd.get(k)
            if q is not None and sides.get((k, q)):
                break
            k = q
        if back is None or ahead is None or back[0] == ahead[0] or (back[2], ahead[2]) in seen:
            continue
        seen.add((back[2], ahead[2]))
        p_c = prm.cross_p_end if ctx.in_ec(back[1], ahead[1]) else prm.cross_p
        out -= float(np.log(p_c))
    return out


def _ec_candidates(opts, nodes, ctx0: SideContext, decided, lo: float, hi: float, rallies, prm: L2Params) -> list:
    """End-change intervals E = [tau - d, tau + d] (d = `l2_end_change_half_s`) to test in this window (S4). Evidence
    elements: candidate links across the net with a gap <= 4 d, and confirmed tracklets first seen across the net.
    tau = an element's midpoint in [lo, hi), in a dead ball (not inside a rally), >= 2 d from a decided end change,
    met by elements of >= 2 different successors / tracklets (an end change moves everybody); at most
    `l2_end_change_max_hyp` per window, most supported first, >= d apart."""
    d = prm.ec_half
    els = [
        ((nodes[a].t1, nodes[b].t0), ("b", b))
        for _, a, b, _, _, cr in opts
        if cr and nodes[b].t0 - nodes[a].t1 <= 4 * d
    ]
    els += [((t, t), ("t", i)) for i, t in ctx0.cross if lo - d <= t < hi + d]
    out = []
    for (t1, t0), _ in els:
        tau = 0.5 * (t1 + t0)
        if not lo <= tau < hi or any(abs(tau - 0.5 * (e0 + e1)) < 2 * d for e0, e1 in decided):
            continue
        if any(r0 < tau < r1 for r0, r1 in rallies):
            continue
        who = {k for (s1, s0), k in els if s1 <= tau + d and s0 >= tau - d}
        if len(who) >= 2:
            out.append((-len(who), tau))
    keep: list[float] = []
    for _, tau in sorted(out):
        if all(abs(tau - k) >= d for k in keep):
            keep.append(tau)
        if len(keep) >= prm.ec_max_hyp:
            break
    return [(tau - d, tau + d) for tau in keep]


def _ec_prior_cost(e, lo: float, hi: float, rallies, prm: L2Params) -> float:
    """-log [p / (1 - p)] of an end change in E, p = expected games in the window / end-change slots in it: the dead
    balls in the window when rallies are known, else windows of the end-change length 2 d (local: I4)."""
    games = (hi - lo) / prm.game_s
    if rallies:
        slots = 1 + sum(1 for r0, r1 in rallies if lo <= r1 < hi)
    else:
        slots = max((hi - lo) / (2 * prm.ec_half), 1.0)
    p = min(games / slots, 0.5)
    return -float(np.log(p) - np.log1p(-p))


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


@dataclass(frozen=True)
class StrayPrior:
    """F-M2-56: the prior of the stray hypothesis for a loose piece. A loose detection is either a continuation of a
    person hidden in a gap (or just before / after his samples) or a stray (a false box, someone passing), spatially
    uniform (density 1 / A, as "a new person" in `_meet`). `share` = P(stray) of a loose box: the stray rate (in-court
    loose boxes > `dist` from every confirmed sample, per rally frame in which every player is visible) over the same
    rate in all rally frames; label-free (counts by frame type, nothing selected on a link), so fitted per session (R15).
    `log_odds` = log [(1 - share) / share], the K of a loose piece's link (posterior odds > 1 = the L2 rule). Counts
    carry the Jeffreys 0.5 (a session with no stray seen has a small rate, not none)."""

    log_odds: float
    share: float
    rate: float = 0.0  # stray boxes per all-visible rally frame
    n_frames: int = 0  # all-visible rally frames (0 = fallback)
    n_boxes: int = 0  # non-duplicate in-court loose boxes in rally frames

    @classmethod
    def from_share(cls, share: float, **kw) -> StrayPrior:
        sh = float(np.clip(share, 1e-3, 1.0 - 1e-3))
        return cls(float(np.log((1.0 - sh) / sh)), sh, **kw)


def _in_court(xy: np.ndarray, side_m: float, back_m: float) -> np.ndarray:
    x, y = xy[:, 0], xy[:, 1]
    return (x >= -side_m) & (x <= COURT_WIDTH_M + side_m) & (y >= -back_m) & (y <= COURT_LENGTH_M + back_m)


def estimate_stray(tracklets: list[Tracklet], loose: list[Tracklet], rallies, prm: L2Params) -> StrayPrior:
    """The session's stray prior (`StrayPrior`). Players visible = >= `per_side` in-court confirmed samples on each
    side of the net in that frame (the L2 proxy for "all four players have own samples"); rally frames = samples
    inside a (provisional) rally, all frames without rallies. Fallback share below `min frames` all-visible frames."""
    dist, side_m, back_m, min_frames, fallback = prm.stray
    conf: dict[int, list] = {}
    when: dict[int, float] = {}
    for tr in tracklets:
        for f, t, xy in zip(tr.frames, tr.times, tr.xy, strict=True):
            conf.setdefault(f, []).append(xy)
            when[f] = t
    lz: dict[int, list] = {}
    for tr in loose:
        for f, t, xy in zip(tr.frames, tr.times, tr.xy, strict=True):
            lz.setdefault(f, []).append(xy)
            when[f] = t
    rl = [(float(a), float(b)) for a, b in rallies]
    n_all = n_vis = f_all = f_vis = 0
    for f, t in when.items():
        if rl and not any(a <= t <= b for a, b in rl):
            continue
        c = np.asarray(conf.get(f, []), float).reshape(-1, 2)
        ci = c[_in_court(c, side_m, back_m)] if len(c) else c
        vis = len(ci) and (ci[:, 1] < NET_Y_M).sum() >= prm.per_side and (ci[:, 1] >= NET_Y_M).sum() >= prm.per_side
        z = np.asarray(lz.get(f, []), float).reshape(-1, 2)
        z = z[_in_court(z, side_m, back_m)] if len(z) else z
        if len(z) and len(c):
            z = z[np.min(np.hypot(z[:, None, 0] - c[None, :, 0], z[:, None, 1] - c[None, :, 1]), axis=1) > dist]
        f_all += 1
        n_all += len(z)
        if vis:
            f_vis += 1
            n_vis += len(z)
    if f_vis < min_frames or n_all == 0:
        return StrayPrior.from_share(fallback, n_boxes=n_all)
    rate = (n_vis + 0.5) / f_vis  # Jeffreys: no stray seen in f_vis frames is not a zero rate
    return StrayPrior.from_share(rate / ((n_all + 0.5) / f_all), rate=rate, n_frames=f_vis, n_boxes=n_all)


def insert_loose(
    persons: list[Person],
    loose: list[Tracklet],
    prm: L2Params,
    model: AppModel | None,
    ctx,
    stray: StrayPrior,
    nodes: dict[int, Node] | None = None,
) -> int:
    """F-M2-56: loose pieces (L1 tracklets too short to be nodes) as optional nodes of L2's path cover. A piece L
    inserted into a gap a -> b of a person (or after his last / before his first tracklet) replaces the link
    a -> b by a -> L -> b; costs = the shared `link_terms` (motion, gap, appearance, side), each link minus its prior
    log odds (K = `l2_link_reward` into a tracklet, K_L = `StrayPrior.log_odds` into a piece), so the change is
    c(a, L) + c(L, b) - c(a, b) - K_L: posterior odds > 1 against the stray hypothesis, the L2 rule, no margin. Per gap
    the best set of pieces is a shortest path through the pieces in time order (no two share a frame); a piece wanted by
    several gaps goes to the one that loses most without it, the others are re-solved without it. Pieces are
    inserted whole. `nodes`: L2's nodes by id(tracklet) (reused, not re-fitted). Returns the number inserted."""
    if not loose or not persons:
        return 0
    pieces = [make_node(i, tr, prm) for i, tr in enumerate(loose)]
    order = sorted(range(len(pieces)), key=lambda i: (pieces[i].t0, i))
    t0s = np.array([pieces[i].t0 for i in order])
    gaps = []  # (person index, a, b, chain appearance at a): a / b = Node or None (before first / after last)
    for pi, p in enumerate(persons):
        trs = sorted(p.tracklets, key=lambda tr: (tr.start_t, tr.tid))
        seq = [None, *((nodes or {}).get(id(tr)) or make_node(-1, tr, prm) for tr in trs), None]
        app: tuple[np.ndarray | None, int] = (None, 0)
        for a, b in zip(seq[:-1], seq[1:], strict=True):
            if a is not None:  # L2's chain appearance (F-M2-47): the last block on the path with enough descriptors
                own = _tail(a, prm)
                app = own if own[1] >= prm.app_min_n or app[1] < prm.app_min_n else app
            if prm.loose_ends or (a is not None and b is not None):
                gaps.append((pi, a, b, app))
    memo: dict[tuple[int, int, int], tuple[float, bool] | None] = {}

    def cost(x: Node, y: Node, app, end_gap: bool) -> float | None:
        """Sum of the link terms of y continuing x (x's chain appearance `app`, as L2: a piece without enough
        descriptors passes the block before it on); None when a hard constraint fails, or for a blind link (C4) at a
        person's end (inside a linked gap the evidence on both sides is the link L2 already made)."""
        own = _tail(x, prm)
        use = own if own[1] >= prm.app_min_n or app[1] < prm.app_min_n else app
        key = (id(x), id(y), id(use[0]))
        if key not in memo:
            t = link_terms(x, y, use, prm, model, ctx)
            memo[key] = None if t is None else (t.motion + t.gap + t.app + t.side, t.blind)
        r = memo[key]
        return None if r is None or (r[1] and end_gap) else r[0]

    def solve(gi: int, banned: set[int]) -> tuple[float, list[int]]:
        _, a, b, app = gaps[gi]
        lo = a.t1 if a is not None else (b.t0 - prm.max_gap)
        hi = b.t0 if b is not None else (a.t1 + prm.max_gap)
        k0, k1 = int(np.searchsorted(t0s, lo, side="right")), int(np.searchsorted(t0s, hi, side="left"))
        cand = [order[k] for k in range(k0, k1) if order[k] not in banned and pieces[order[k]].t1 < hi]
        if not cand:
            return 0.0, []
        K, KL = prm.reward, stray.log_odds
        eg = a is None or b is None
        base = 0.0
        if not eg:
            c_ab = cost(a, b, app, False)
            base = (K if c_ab is None else c_ab) - K  # L2 linked a -> b; without its terms, neutral
        # DAG shortest path: best[i] = cheapest cost of a path from the source ending at piece i
        best: dict[int, tuple[float, int | None]] = {}
        for i in cand:
            L = pieces[i]
            opts = []
            if a is None:
                opts.append((0.0, None))
            else:
                c = cost(a, L, app, eg)
                if c is not None:
                    opts.append((c - KL, None))
            for j, (cj, _) in best.items():
                if pieces[j].t1 < L.t0:
                    c = cost(pieces[j], L, app, eg)
                    if c is not None:
                        opts.append((cj + c - KL, j))
            if opts:
                best[i] = min(opts, key=lambda o: o[0])
        end = None
        for i, (ci, _) in best.items():
            if b is None:
                tot = ci
            else:
                c = cost(pieces[i], b, app, eg)
                if c is None:
                    continue
                tot = ci + c - (KL if a is None else K)
            if end is None or tot < end[0]:
                end = (tot, i)
        if end is None or end[0] - base >= 0.0:
            return 0.0, []
        path, k = [], end[1]
        while k is not None:
            path.append(k)
            k = best[k][1]
        return end[0] - base, path[::-1]

    banned: dict[int, set[int]] = {gi: set() for gi in range(len(gaps))}
    sol = {gi: solve(gi, banned[gi]) for gi in range(len(gaps))}
    for _ in range(4 * len(pieces) + 1):
        claim: dict[int, list[int]] = {}
        for gi, (_, path) in sol.items():
            for i in path:
                claim.setdefault(i, []).append(gi)
        bad = sorted(i for i, g in claim.items() if len(g) > 1)
        if not bad:
            break
        i = bad[0]
        loss = {gi: solve(gi, banned[gi] | {i})[0] - sol[gi][0] for gi in claim[i]}
        keep = max(claim[i], key=lambda gi: (loss[gi], -gi))
        for gi in claim[i]:
            if gi != keep:
                banned[gi].add(i)
                sol[gi] = solve(gi, banned[gi])
    n = 0
    for gi, (_, path) in sorted(sol.items()):
        if path:
            p = persons[gaps[gi][0]]
            p.tracklets.extend(loose[i] for i in path)
            p.tracklets.sort(key=lambda tr: tr.start_t)
            n += len(path)
    return n


def slice_tracklet(tr: Tracklet, idx: list[int]) -> Tracklet:
    """A tracklet holding only the samples `idx` of `tr` (same tid; no filtered end state)."""
    out = Tracklet(tr.tid, tr.s, tr.p, tr.times[idx[-1]])
    for name in ("frames", "times", "xy", "uv", "conf", "cov", "apps", "cuts", "widths", "depths", "rays", "covpx"):
        src = getattr(tr, name)
        if len(src) == len(tr.frames):
            setattr(out, name, [src[k] for k in idx])
    apps = [a for a in out.apps if a is not None]
    out.app_sum = np.sum(apps, axis=0) if apps else None
    out.app_n = len(apps)
    out.n_cut = int(sum(bool(c) for c in out.cuts))
    return out
