"""M2 doubles player tracking with persistent identity (SPEC §5.4).

Pipeline (offline, the whole stream is known):
1. Candidates: persons whose foot point maps inside the court + margins (`filter_candidates`; never clipped, upstream
   bug #2). Each carries a ground covariance from the camera Jacobian (`ground_covariances`) and, from video, an
   appearance descriptor (torso / shorts colour histograms, `track.appearance`).
2. Tracklets (`TrackletBuilder`): constant-velocity Kalman in world metres for *every* candidate, Hungarian
   assignment on Mahalanobis distance (+ appearance), gated by `max_speed_mps` and a chi² gate. Tracklets end when
   a target is unseen for `max_lost_s`.
3. Identities (`link_identities`): a fixed roster of 2 per side (1 in singles). Tracklets are linked to roster
   identities in time order by motion continuity and appearance (Hungarian over tracklets starting together). New
   identities are created only from long tracklets inside the playing area, ≤ 2 per side; tracklets that never
   link (referee, spectators, adjacent courts, false positives) never get a player_id. Identity follows the person,
   not the court half: crossings, stacking, poaches and end changes keep the id; a long gap is re-linked only with
   a matching appearance or a tracklet inside the playing area.
4. Teams (`assign_teams`): partners = the pair sharing a side most of the time; team A = the pair on the near end at
   the reference time (first serve when known, else the first frame with all players present). A1/B1 = the player in
   the right-hand court (from that team's view facing the net) at that time, A2/B2 the partner.
5. Output (`build_players_table`): per identity, segments split at gaps > `max_gap_frames` or physically impossible
   steps; RTS-smoothed positions and speed |v| on every frame of a segment (`interpolated` = no detection that
   frame); distance = sum of smoothed step lengths; ≤ 2 rows per side per frame.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

from ..config import Config
from ..geometry import NET_Y_M, in_court_mask
from ..io.tables import conform
from . import kalman as kf
from .appearance import hellinger
from .interp import interpolate_gaps

MAX_CANDIDATES = 24
GALLERY_MIN_SAMPLES = 10
BIG = 1e9


@dataclass
class Candidate:
    x: float
    y: float
    u: float
    v: float
    conf: float
    cov: np.ndarray | None = None  # (2, 2) ground covariance, m²
    app: np.ndarray | None = None  # appearance descriptor (track.appearance) or None
    cut: bool = False  # feet below the image (box cut by the bottom edge): pseudo foot point


@dataclass
class Observation:
    frame: int
    t: float
    player_id: str
    segment: int
    u: float
    v: float
    x: float
    y: float
    conf: float
    cov: np.ndarray | None = None


# ---------------------------------------------------------------------------------------------------------- 1
def filter_candidates(
    foot_uv: np.ndarray,
    foot_xy: np.ndarray,
    confs: Sequence[float],
    margin_side_m: float,
    margin_back_m: float,
    covs: np.ndarray | None = None,
    apps: Sequence[np.ndarray | None] | None = None,
    cut: np.ndarray | None = None,
) -> list[Candidate]:
    """Keep persons whose foot point maps inside the court expanded by the margins (no clipping)."""
    foot_xy = np.asarray(foot_xy, dtype=float).reshape(-1, 2)
    keep = in_court_mask(foot_xy, margin_side_m, margin_back_m)
    return [
        Candidate(
            float(foot_xy[i, 0]),
            float(foot_xy[i, 1]),
            float(foot_uv[i][0]),
            float(foot_uv[i][1]),
            float(confs[i]),
            None if covs is None else np.asarray(covs[i], float),
            None if apps is None else apps[i],
            False if cut is None else bool(cut[i]),
        )
        for i in np.flatnonzero(keep)
    ]


def ground_covariances(mapper, uv: np.ndarray, sigma_px, min_sigma_m: float, sigma_v_px=None) -> np.ndarray:
    """(N, 2, 2) ground covariance of foot points with pixel noise `sigma_px` in u (and `sigma_v_px` in v, default
    the same; scalars or (N,) arrays), mapped by the camera Jacobian (finite differences of
    `mapper.image_to_ground`), plus an isotropic floor `min_sigma_m`."""
    uv = np.asarray(uv, dtype=float).reshape(-1, 2)
    jac = _ground_jacobian(mapper, uv)
    su = np.broadcast_to(np.asarray(sigma_px, float), (len(uv),))
    sv = su if sigma_v_px is None else np.broadcast_to(np.asarray(sigma_v_px, float), (len(uv),))
    scaled = jac * np.stack([su, sv], axis=1)[:, None, :]
    cov = np.einsum("nij,nkj->nik", scaled, scaled) + min_sigma_m**2 * np.eye(2)[None]
    bad = ~np.isfinite(cov).all(axis=(1, 2))
    cov[bad] = np.eye(2) * 1e6
    return cov


def _ground_jacobian(mapper, uv: np.ndarray) -> np.ndarray:
    g0 = mapper.image_to_ground(uv)
    gu = mapper.image_to_ground(uv + np.array([1.0, 0.0]))
    gv = mapper.image_to_ground(uv + np.array([0.0, 1.0]))
    return np.stack([gu - g0, gv - g0], axis=2)  # (N, 2, 2): columns d/du, d/dv


def foot_observations(
    boxes, mapper, image_size: tuple[int, int], pc
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Foot points of person boxes -> (uv (N,2), ground xy (N,2), cov (N,2,2), cut (N,) bool).

    A box cut by the bottom image edge has its feet below the frame: the observation is the bottom-edge ground point
    moved `cut_offset_m` towards the camera with `cut_sigma_m` uncertainty along that direction (sideways it is as
    good as any foot point). A box cut by the left/right edge has an unreliable horizontal centre: sigma_u = half the
    visible width. Points are never clipped onto the court."""
    w, h = image_size
    uv = np.array([b.foot for b in boxes], dtype=float).reshape(-1, 2)
    x1 = np.array([b.x1 for b in boxes], dtype=float)
    x2 = np.array([b.x2 for b in boxes], dtype=float)
    cut = uv[:, 1] >= float(h) - float(pc.cut_border_px)
    side = (x1 <= float(pc.side_border_px)) | (x2 >= float(w) - 1.0 - float(pc.side_border_px))
    uv[cut, 1] = float(h) - 1.0
    sig = float(pc.meas_sigma_px)
    su = np.where(side, np.maximum(sig, 0.5 * (x2 - x1)), sig)
    xy = mapper.image_to_ground(uv)
    cov = ground_covariances(mapper, uv, su, float(pc.meas_sigma_min_m), sig)
    if cut.any():
        jac = _ground_jacobian(mapper, uv[cut])
        toward = jac[:, :, 1]  # increasing v = towards the camera on the ground
        norm = np.linalg.norm(toward, axis=1, keepdims=True)
        d = np.divide(toward, norm, out=np.zeros_like(toward), where=norm > 0)
        xy[cut] = xy[cut] + float(pc.cut_offset_m) * d
        cov[cut] = cov[cut] + float(pc.cut_sigma_m) ** 2 * np.einsum("ni,nj->nij", d, d)
    return uv, xy, cov, cut


def in_play_area(xy: np.ndarray, side_m: float, back_m: float) -> np.ndarray:
    """Where players are: the court + `side_m` beyond the sidelines + `back_m` behind the baselines."""
    return in_court_mask(xy, side_m, back_m)


# ---------------------------------------------------------------------------------------------------------- 2
@dataclass(eq=False)
class Tracklet:
    tid: int
    s: np.ndarray
    p: np.ndarray
    last_t: float
    frames: list[int] = field(default_factory=list)
    times: list[float] = field(default_factory=list)
    xy: list[tuple[float, float]] = field(default_factory=list)
    uv: list[tuple[float, float]] = field(default_factory=list)
    conf: list[float] = field(default_factory=list)
    cov: list[np.ndarray] = field(default_factory=list)
    app_sum: np.ndarray | None = None
    app_n: int = 0
    end_s: np.ndarray | None = None  # filtered state at the last measurement
    n_cut: int = 0  # samples from boxes cut by the bottom image edge
    apps: list = field(default_factory=list)  # per-sample appearance descriptor or None
    cuts: list = field(default_factory=list)  # per-sample cut flag
    dup_count: int = 0  # consecutive frames spent coasting on top of another (updated) tracklet

    def add(self, frame: int, t: float, c: Candidate, r: np.ndarray) -> None:
        self.frames.append(int(frame))
        self.times.append(float(t))
        self.xy.append((c.x, c.y))
        self.uv.append((c.u, c.v))
        self.conf.append(c.conf)
        self.cov.append(r)
        self.n_cut += int(c.cut)
        self.cuts.append(bool(c.cut))
        self.apps.append(None if c.app is None else np.asarray(c.app, float))
        self.last_t = float(t)
        self.end_s = self.s.copy()
        if c.app is not None:
            a = np.asarray(c.app, float)
            self.app_sum = a.copy() if self.app_sum is None else self.app_sum + a
            self.app_n += 1

    @property
    def appearance(self) -> np.ndarray | None:
        return None if self.app_sum is None else self.app_sum / self.app_n

    def truncate(self, t: float) -> None:
        """Drop samples at or after t (the tail overlapped a better continuation of the same identity)."""
        k = max(1, int(np.searchsorted(self.times, t, side="left")))
        if k >= len(self.frames):
            return
        for name in ("frames", "times", "xy", "uv", "conf", "cov", "apps", "cuts"):
            setattr(self, name, getattr(self, name)[:k])
        self.end_s = None
        self._recount()

    def _recount(self) -> None:
        a = [x for x in self.apps if x is not None]
        self.app_sum = np.sum(a, axis=0) if a else None
        self.app_n = len(a)
        self.n_cut = int(sum(self.cuts))

    def split_at(self, k: int, new_tid: int) -> Tracklet:
        """Keep samples [:k] here, return samples [k:] as a new tracklet."""
        tail = Tracklet(new_tid, self.s, self.p, self.last_t)
        for name in ("frames", "times", "xy", "uv", "conf", "cov", "apps", "cuts"):
            setattr(tail, name, getattr(self, name)[k:])
            setattr(self, name, getattr(self, name)[:k])
        tail.end_s = self.end_s
        self.end_s = None
        self.last_t = self.times[-1]
        tail._recount()
        self._recount()
        return tail

    @property
    def start_t(self) -> float:
        return self.times[0]

    @property
    def end_t(self) -> float:
        return self.times[-1]

    @property
    def duration(self) -> float:
        return self.times[-1] - self.times[0]

    def __len__(self) -> int:
        return len(self.frames)


class TrackletBuilder:
    """Online multi-target tracker over all candidates (players, bystanders, false positives alike)."""

    def __init__(self, cfg: Config) -> None:
        pc = cfg.players
        self.q = float(pc.kalman_q)
        self.speed_sigma = float(pc.init_speed_sigma_mps)
        self.max_speed = float(pc.max_speed_mps)
        self.gate_noise = float(pc.gate_noise_m)
        self.gate_chi2 = float(pc.gate_chi2)
        self.max_lost = float(pc.max_lost_s)
        self.app_w = float(pc.appearance_weight)
        self.confirm_hits = int(pc.tracklet_confirm_hits)
        self.tentative_lost = float(pc.tracklet_tentative_lost_s)
        self.merge_dist = float(pc.tracklet_merge_dist_m)
        self.merge_frames = int(pc.tracklet_merge_frames)
        self.change_window = int(pc.appearance_change_window)
        self.change_max = float(pc.appearance_change_max)
        self.default_r = np.eye(2) * max(float(pc.meas_sigma_min_m), 0.05) ** 2
        self.active: list[Tracklet] = []
        self.done: list[Tracklet] = []
        self._ids = itertools.count()
        self._last_t: float | None = None
        self._step = 0.0  # time between processed frames (frame stride / fps)

    def update(self, frame: int, t: float, cands: list[Candidate]) -> None:
        if self._last_t is not None and t > self._last_t:
            self._step = t - self._last_t if self._step == 0.0 else min(self._step, t - self._last_t)
        self._last_t = t
        # a tentative tracklet may miss at least one processed frame, whatever the frame stride
        tentative_lost = max(self.tentative_lost, 2.5 * self._step)
        keep = []
        for tr in self.active:
            lost = t - tr.last_t
            if len(tr) < self.confirm_hits and lost > tentative_lost:
                continue  # unconfirmed (false positive / noise): dropped
            (keep if lost <= self.max_lost else self.done).append(tr)
        self.active = keep
        cands = sorted(cands, key=lambda c: c.conf, reverse=True)[:MAX_CANDIDATES]
        rs = [self.default_r if c.cov is None else c.cov for c in cands]
        preds = [kf.predict(tr.s, tr.p, t - tr.last_t, self.q) for tr in self.active]
        cost = np.full((len(self.active), len(cands)), BIG)
        for i, (tr, (sp, pp)) in enumerate(zip(self.active, preds, strict=True)):
            dt = max(t - tr.last_t, 1e-6)
            for j, (c, r) in enumerate(zip(cands, rs, strict=True)):
                z = np.array([c.x, c.y])
                eu = float(np.hypot(*(z - sp[:2])))
                sig = float(np.sqrt(np.max(np.linalg.eigvalsh(r))))
                if eu > self.max_speed * dt + self.gate_noise + 3.0 * sig:
                    continue
                d2 = kf.mahalanobis2(sp, pp, z, r)
                if d2 > self.gate_chi2:
                    continue
                a = tr.appearance
                cost[i, j] = d2
                if a is not None and c.app is not None:
                    cost[i, j] += self.app_w * hellinger(a, c.app)
                if len(tr) < self.confirm_hits:
                    cost[i, j] += self.gate_chi2  # established tracklets take precedence
        matched: set[int] = set()
        if cost.size:
            ri, ci = linear_sum_assignment(cost)
            for i, j in zip(ri, ci, strict=True):
                if cost[i, j] >= BIG:
                    continue
                tr = self.active[i]
                sp, pp = preds[i]
                tr.s, tr.p = kf.update(sp, pp, np.array([cands[j].x, cands[j].y]), rs[j])
                tr.add(frame, t, cands[j], rs[j])
                matched.add(j)
        self._drop_duplicates(
            t,
            matched_tracks={id(self.active[i]) for i, j in zip(ri, ci, strict=True) if cost[i, j] < BIG}
            if cost.size
            else set(),
        )
        taken = [(cands[j].x, cands[j].y) for j in matched]
        for j, c in enumerate(cands):
            if j in matched:
                continue
            if any(np.hypot(c.x - x, c.y - y) < self.gate_noise for x, y in taken):
                continue  # second box on an already tracked person
            s, p = kf.initial_state(np.array([c.x, c.y]), rs[j], self.speed_sigma)
            tr = Tracklet(next(self._ids), s, p, t)
            tr.add(frame, t, c, rs[j])
            self.active.append(tr)
            taken.append((c.x, c.y))

    def _drop_duplicates(self, t: float, matched_tracks: set[int]) -> None:
        """End a coasting tracklet that sits on an updated one for `merge_frames` frames (two tracks, one person)."""
        upd = [tr for tr in self.active if id(tr) in matched_tracks]
        keep = []
        for tr in self.active:
            if id(tr) in matched_tracks:
                tr.dup_count = 0
                keep.append(tr)
                continue
            sp, _ = kf.predict(tr.s, tr.p, t - tr.last_t, self.q)
            near = any(np.hypot(*(sp[:2] - o.s[:2])) < self.merge_dist for o in upd)
            tr.dup_count = tr.dup_count + 1 if near else 0
            if tr.dup_count >= self.merge_frames:
                if len(tr) >= self.confirm_hits:
                    self.done.append(tr)
                continue
            keep.append(tr)
        self.active = keep

    def finish(self) -> list[Tracklet]:
        out = self.done + self.active
        self.done, self.active = [], []
        pieces = []
        for tr in out:
            pieces.extend(split_on_appearance_change(tr, self.change_window, self.change_max, self._ids))
        return sorted(pieces, key=lambda tr: (tr.start_t, tr.tid))


def split_on_appearance_change(tr: Tracklet, window: int, threshold: float, ids) -> list[Tracklet]:
    """Split a tracklet where the mean appearance of the `window` descriptors before a sample and of the `window`
    after it differ by more than `threshold` (Hellinger): the tracklet switched people (e.g. partners crossing while
    one hid the other). Window means are compared, not single noisy descriptors; the strongest change points first,
    at least `window` descriptors apart."""
    if window <= 0:
        return [tr]
    idx = [k for k, a in enumerate(tr.apps) if a is not None]
    if len(idx) < 2 * window:
        return [tr]
    a = np.array([tr.apps[k] for k in idx])
    csum = np.vstack([np.zeros(a.shape[1]), np.cumsum(a, axis=0)])
    score = np.zeros(len(idx))
    for j in range(window, len(idx) - window + 1):
        before = (csum[j] - csum[j - window]) / window
        after = (csum[j + window] - csum[j]) / window
        score[j] = hellinger(before, after)
    cuts: list[int] = []
    order = np.argsort(-score)
    for j in order:
        if score[j] <= threshold:
            break
        if all(abs(j - c) >= window for c in cuts):
            cuts.append(int(j))
    if not cuts:
        return [tr]
    pieces = [tr]
    for j in sorted(cuts, reverse=True):  # split from the end so earlier indices stay valid
        k = idx[j]
        if 0 < k < len(pieces[0]):
            pieces.insert(1, pieces[0].split_at(k, next(ids)))
    return pieces


# ---------------------------------------------------------------------------------------------------------- 3
@dataclass(eq=False)
class Identity:
    idx: int
    tracklets: list[Tracklet] = field(default_factory=list)
    app_sum: np.ndarray | None = None
    app_n: int = 0
    team: str | None = None
    player_id: str | None = None

    def add(self, tr: Tracklet) -> None:
        if self.tracklets and tr.start_t <= self.last.end_t:
            self.last.truncate(tr.start_t)
        self.tracklets.append(tr)
        if tr.app_sum is not None:
            self.app_sum = tr.app_sum.copy() if self.app_sum is None else self.app_sum + tr.app_sum
            self.app_n += tr.app_n

    def pop(self) -> Tracklet:
        """Unlink the last tracklet (preempted by a better continuation)."""
        tr = self.tracklets.pop()
        if tr.app_sum is not None and self.app_sum is not None:
            self.app_sum = self.app_sum - tr.app_sum
            self.app_n -= tr.app_n
            if self.app_n <= 0:
                self.app_sum, self.app_n = None, 0
        return tr

    @property
    def last(self) -> Tracklet:
        return self.tracklets[-1]

    @property
    def appearance(self) -> np.ndarray | None:
        return None if self.app_sum is None else self.app_sum / self.app_n

    def appearance_distance(self, desc: np.ndarray) -> float | None:
        """Nearest-neighbour Hellinger distance to the identity's gallery (overall mean + every linked tracklet's
        mean with >= GALLERY_MIN_SAMPLES descriptors): front/back views and lighting changes each get an entry."""
        gallery = [tr.appearance for tr in self.tracklets if tr.app_n >= GALLERY_MIN_SAMPLES]
        if self.appearance is not None:
            gallery.append(self.appearance)
        gallery = [g for g in gallery if g is not None]
        return min(hellinger(g, desc) for g in gallery) if gallery else None

    def position_at(self, t: float) -> tuple[float, float]:
        """Last known position at or before t (or the first known one)."""
        best = self.tracklets[0].xy[0]
        for tr in self.tracklets:
            if tr.start_t > t:
                break
            k = int(np.searchsorted(tr.times, t, side="right")) - 1
            best = tr.xy[max(0, min(k, len(tr) - 1))]
        return best


@dataclass
class LinkParams:
    max_speed: float
    gate_noise: float
    walk_speed: float
    max_cost: float
    short_gap_s: float
    app_max: float
    app_weight: float
    batch_s: float
    probe_s: float
    overlap_s: float
    app_missing: float
    app_soft_max: float
    side_change_gap_s: float
    side_change_app_max: float
    short_penalty: float
    min_obs: int
    create_min_s: float
    create_inside_frac: float
    play_side_m: float
    inside_window_s: float
    play_back_m: float
    per_side: int
    n_ids: int

    @classmethod
    def from_config(cls, cfg: Config, mode: str) -> LinkParams:
        pc = cfg.players
        per_side = int(pc.per_side_singles if mode == "singles" else pc.per_side_doubles)
        return cls(
            max_speed=float(pc.max_speed_mps),
            gate_noise=float(pc.gate_noise_m),
            walk_speed=float(pc.link_walk_speed_mps),
            max_cost=float(pc.link_max_cost),
            short_gap_s=float(pc.link_short_gap_s),
            app_max=float(pc.link_app_max),
            app_weight=float(pc.link_app_weight),
            batch_s=float(pc.link_batch_s),
            probe_s=float(pc.link_probe_s),
            overlap_s=float(pc.link_overlap_s),
            app_missing=float(pc.link_app_missing),
            app_soft_max=float(pc.link_app_soft_max),
            side_change_gap_s=float(pc.link_side_change_gap_s),
            side_change_app_max=float(pc.link_side_change_app_max),
            short_penalty=float(pc.link_short_penalty),
            min_obs=int(pc.min_tracklet_obs),
            create_min_s=float(pc.create_min_s),
            create_inside_frac=float(pc.create_min_inside_frac),
            play_side_m=float(pc.play_area_side_m),
            inside_window_s=float(pc.inside_window_s),
            play_back_m=float(pc.margin_back_m),
            per_side=per_side,
            n_ids=2 * per_side,
        )


def _inside_frac(tr: Tracklet, prm: LinkParams) -> float:
    """Fraction of the tracklet's first `inside_window_s` spent inside the playing area (where it appears matters:
    a later walk round the post at an end change must not disqualify it)."""
    n = int(np.searchsorted(tr.times, tr.start_t + prm.inside_window_s, side="right"))
    return float(np.mean(in_play_area(np.asarray(tr.xy[: max(n, 1)]), prm.play_side_m, prm.play_back_m)))


def _sigma(tr: Tracklet, k: int) -> float:
    return float(np.sqrt(np.max(np.linalg.eigvalsh(tr.cov[k]))))


def link_cost(ident: Identity, tr: Tracklet, prm: LinkParams, inside: float) -> float:
    """Cost of continuing `ident` with tracklet `tr` (BIG = not allowed).

    Motion: distance from the identity's (briefly extrapolated) last state to the tracklet's first samples (best of
    the first `link_probe_s`, so one bad foot point at a tracklet start does not break the link), normalised by
    noise + `link_walk_speed_mps` x gap. Appearance (when both have it): Hellinger distance, hard limit
    `link_app_max` (relaxed to `link_app_soft_max` for a long same-side tracklet inside the playing area). A link
    that changes the side of the net needs a gap >= `link_side_change_gap_s` and a close appearance match
    (<= `link_side_change_app_max`) from >= 10
    descriptors (players change ends only between games); after a gap > `link_short_gap_s` only tracklets inside
    the playing area can be linked."""
    last = ident.last
    if tr.start_t <= last.start_t:
        return BIG
    k_ref = len(last) - 1
    if tr.start_t <= last.end_t:  # overlap: allowed briefly, the identity's tail after tr.start_t would be dropped
        if last.end_t - tr.start_t > prm.overlap_s:
            return BIG
        k_ref = int(np.searchsorted(last.times, tr.start_t, side="left")) - 1
        if k_ref < 0:
            return BIG
    end_t = last.times[k_ref]
    end_xy = np.asarray(last.xy[k_ref])
    end_s = last.end_s if (k_ref == len(last) - 1 and last.end_s is not None) else np.r_[end_xy, 0.0, 0.0]
    sig_last = _sigma(last, k_ref)
    best = BIG
    best_k = 0
    for k in range(len(tr)):
        gap = max(tr.times[k] - end_t, 1e-3)
        if k and tr.times[k] - tr.start_t > prm.probe_s:
            break
        z = np.asarray(tr.xy[k])
        sig = max(_sigma(tr, k), sig_last)
        if float(np.hypot(*(z - end_xy))) > prm.max_speed * gap + prm.gate_noise + 3.0 * sig:
            continue  # physically unreachable
        p_hat = end_s[:2] + end_s[2:] * min(gap, 0.3)
        c = float(np.hypot(*(z - p_hat))) / (prm.gate_noise + 2.0 * sig + prm.walk_speed * gap)
        if c < best:
            best, best_k = c, k
    if best >= BIG:
        return BIG
    gap = tr.start_t - end_t
    a, b = ident.appearance, tr.appearance
    app = None if b is None else ident.appearance_distance(b)
    same_side = _side(end_xy[1]) == _side(tr.xy[best_k][1])
    cost = best
    if app is not None:
        # hard limit; on the same side of the net a long player-like tracklet may differ more (view / light changes)
        soft = same_side and inside >= prm.create_inside_frac and tr.duration >= prm.create_min_s
        if app > (prm.app_soft_max if soft else prm.app_max):
            return BIG
        cost += prm.app_weight * app / prm.app_max
    elif a is not None:
        cost += prm.app_weight * prm.app_missing  # no evidence: never cheaper than a plausible appearance match
    if not same_side and (
        app is None or app > prm.side_change_app_max or tr.app_n < GALLERY_MIN_SAMPLES or gap < prm.side_change_gap_s
    ):
        return BIG  # ends change only between games: a net crossing across a gap needs a long break + appearance
    if gap > prm.short_gap_s and inside < prm.create_inside_frac:
        return BIG  # long gap: only a tracklet inside the playing area (dark-clothed bystanders look alike)
    return cost if cost <= prm.max_cost else BIG


def _side(y: float) -> str:
    return "near" if y < NET_Y_M else "far"


def _is_duplicate(tr: Tracklet, idents: list[Identity], gate: float) -> bool:
    """`tr` stays on top of an identity (90 % of common frames within `gate`): a second box on the same person."""
    fr = np.asarray(tr.frames)
    xy = np.asarray(tr.xy)
    for ident in idents:
        for other in ident.tracklets:
            if other.end_t < tr.start_t or other.start_t > tr.end_t:
                continue
            common, ia, ib = np.intersect1d(fr, np.asarray(other.frames), return_indices=True)
            if (
                len(common)
                and float(np.percentile(np.linalg.norm(xy[ia] - np.asarray(other.xy)[ib], axis=1), 90)) < gate
            ):
                return True
    return False


def link_identities(tracklets: list[Tracklet], prm: LinkParams) -> list[Identity]:
    """Assign tracklets to a fixed roster of identities (see module docstring); unlinked = not players."""
    pool = sorted((tr for tr in tracklets if len(tr) >= prm.min_obs), key=lambda tr: (tr.start_t, tr.tid))
    inside = {tr.tid: _inside_frac(tr, prm) for tr in pool}
    idents: list[Identity] = []
    i = 0
    while i < len(pool):
        t0 = pool[i].start_t
        j = i
        while j < len(pool) and pool[j].start_t <= t0 + prm.batch_s:
            j += 1
        batch = pool[i:j]
        i = j
        assigned: set[int] = set()
        if idents:
            # short fragments pay a penalty so a long continuation starting in the same window wins the identity
            short = np.array([prm.short_penalty if tr.duration < prm.create_min_s else 0.0 for tr in batch])
            cost = np.array([[link_cost(idn, tr, prm, inside[tr.tid]) for idn in idents] for tr in batch])
            ri, ci = linear_sum_assignment(cost + short[:, None])
            for a, b in zip(ri, ci, strict=True):
                if cost[a, b] < BIG:
                    idents[b].add(batch[a])
                    assigned.add(a)
            # second chance (longest first): continue an identity just given a tracklet of this window, overlapping
            # it briefly (the overlapped tail is trimmed)
            for k in sorted((k for k in range(len(batch)) if k not in assigned), key=lambda k: -batch[k].duration):
                tr = batch[k]
                if tr.duration < prm.create_min_s:
                    continue
                c2 = [link_cost(idn, tr, prm, inside[tr.tid]) for idn in idents]
                b = int(np.argmin(c2))
                if c2[b] < BIG:
                    idents[b].add(tr)
                    assigned.add(k)
                    continue
                # preemption: a short fragment just linked to an identity blocks this long tracklet -> replace it
                for idn in idents:
                    frag = idn.last
                    if len(idn.tracklets) < 2 or frag.duration >= prm.create_min_s or frag.end_t < tr.start_t:
                        continue
                    idn.pop()
                    if link_cost(idn, tr, prm, inside[tr.tid]) < BIG:
                        idn.add(tr)
                        assigned.add(k)
                        break
                    idn.add(frag)
        # creation order: tracklets with visible feet first, then the longest
        rest = sorted(
            (k for k in range(len(batch)) if k not in assigned),
            key=lambda k: (batch[k].n_cut > 0.5 * len(batch[k]), -batch[k].duration),
        )
        for k in rest:
            tr = batch[k]
            if len(idents) >= prm.n_ids:
                break
            if tr.duration < prm.create_min_s or inside[tr.tid] < prm.create_inside_frac:
                continue
            side = _side(tr.xy[0][1])
            n_side = sum(_side(idn.position_at(tr.start_t)[1]) == side for idn in idents)
            if n_side >= prm.per_side or _is_duplicate(tr, idents, prm.gate_noise):
                continue
            idn = Identity(len(idents))
            idn.add(tr)
            idents.append(idn)
    return idents


# ---------------------------------------------------------------------------------------------------------- 4
def _positions_at(idents: list[Identity], frame: int) -> dict[int, tuple[float, float]]:
    out = {}
    for idn in idents:
        for tr in idn.tracklets:
            if tr.frames[0] <= frame <= tr.frames[-1]:
                k = int(np.searchsorted(tr.frames, frame))
                out[idn.idx] = tr.xy[min(k, len(tr) - 1)]
                break
    return out


def reference_frame(idents: list[Identity], per_side: int, candidates: Sequence[int]) -> int | None:
    """First frame among `candidates` where every identity is present and the sides split per_side / per_side."""
    n = len(idents)
    for f in candidates:
        pos = _positions_at(idents, f)
        if len(pos) == n and sum(_side(y) == "near" for _, y in pos.values()) == per_side:
            return int(f)
    return None


def assign_teams(idents: list[Identity], per_side: int, frames: Sequence[int], ref_frames: Sequence[int] = ()) -> None:
    """Name identities A1/A2/B1/B2 (singles A1/B1). See module docstring for the convention."""
    if not idents:
        return
    ref = reference_frame(idents, per_side, list(ref_frames)) if ref_frames else None
    if ref is None:
        ref = reference_frame(idents, per_side, frames)
    if ref is not None:
        pos = _positions_at(idents, ref)
    else:  # never all present together: use each identity's first position
        pos = {idn.idx: idn.tracklets[0].xy[0] for idn in idents}
    near = sorted((i for i in pos if _side(pos[i][1]) == "near"), key=lambda i: -pos[i][0])  # right court = +X
    far = sorted((i for i in pos if _side(pos[i][1]) == "far"), key=lambda i: pos[i][0])  # right court = -X
    near_ids, far_ids = near[:per_side], far[:per_side]
    rest = [idn.idx for idn in idents if idn.idx not in near_ids + far_ids]
    for i in rest:  # more than per_side on one side at the reference time: fill the other team
        (near_ids if len(near_ids) < per_side else far_ids).append(i)
    by_idx = {idn.idx: idn for idn in idents}
    for team, ids in (("A", near_ids), ("B", far_ids)):
        for k, i in enumerate(ids):
            by_idx[i].team = team
            by_idx[i].player_id = f"{team}{k + 1}"


# ---------------------------------------------------------------------------------------------------------- 5
@dataclass
class PlayerTracker:
    cfg: Config
    mode: str = "doubles"
    frames: list[int] = field(default_factory=list)
    times: list[float] = field(default_factory=list)
    identities: list[Identity] = field(default_factory=list)
    tracklets: list[Tracklet] = field(default_factory=list)
    boxes: dict[int, np.ndarray] = field(default_factory=dict)  # frame -> (n, 4) person boxes (occluders)

    def __post_init__(self) -> None:
        self.builder = TrackletBuilder(self.cfg)

    def update(self, frame: int, t: float, candidates: list[Candidate], persons: Sequence | None = None) -> None:
        self.frames.append(int(frame))
        self.times.append(float(t))
        self.builder.update(frame, t, candidates)
        if persons:
            self.boxes[int(frame)] = np.array([[b.x1, b.y1, b.x2, b.y2] for b in persons], dtype=float)

    def finish(self, ref_frames: Sequence[int] = ()) -> None:
        self.tracklets = self.builder.finish()
        prm = LinkParams.from_config(self.cfg, self.mode)
        self.identities = link_identities(self.tracklets, prm)
        assign_teams(self.identities, prm.per_side, sorted(self.frames), ref_frames)

    def observations(self) -> list[Observation]:
        out = []
        for idn in self.identities:
            if idn.player_id is None:
                continue
            for tr in idn.tracklets:
                for k in range(len(tr)):
                    out.append(
                        Observation(
                            tr.frames[k],
                            tr.times[k],
                            idn.player_id,
                            0,
                            tr.uv[k][0],
                            tr.uv[k][1],
                            tr.xy[k][0],
                            tr.xy[k][1],
                            tr.conf[k],
                            tr.cov[k],
                        )
                    )
        return out

    def to_frame(self, ref_frames: Sequence[int] = ()) -> pd.DataFrame:
        if not self.identities and self.frames:
            self.finish(ref_frames)
        per_side = int(
            self.cfg.players.per_side_singles if self.mode == "singles" else self.cfg.players.per_side_doubles
        )
        df = build_players_table(self.observations(), self.frames, self.times, self.cfg, self.boxes)
        return cap_per_side(df, per_side)


def build_players_table(
    observations: list[Observation],
    frames: Sequence[int],
    times: Sequence[float],
    cfg: Config,
    boxes: dict[int, np.ndarray] | None = None,
) -> pd.DataFrame:
    """Per player: split into plausible segments, RTS-smooth every frame of each segment, speed = |v|."""
    pc = cfg.players
    max_gap = int(pc.max_gap_frames)
    q = float(pc.smooth_q)
    speed_sigma = float(pc.init_speed_sigma_mps)
    default_r = np.eye(2) * max(float(pc.meas_sigma_min_m), 0.05) ** 2
    all_frames = np.asarray(frames, dtype=np.int64)
    all_times = np.asarray(times, dtype=np.float64)
    order = np.argsort(all_frames, kind="stable")
    all_frames, all_times = all_frames[order], all_times[order]
    by_pid: dict[str, list[Observation]] = {}
    for o in observations:
        by_pid.setdefault(o.player_id, []).append(o)
    rows: list[dict] = []
    for pid, obs in sorted(by_pid.items()):
        obs.sort(key=lambda o: o.frame)
        bridge = _occlusion_bridge(boxes, float(pc.max_occluded_gap_s), float(pc.occluded_frac)) if boxes else None
        for piece in split_segments(obs, float(pc.max_speed_mps), max_gap, float(pc.gate_noise_m), bridge):
            rows.extend(
                _plausible_rows(pid, piece, all_frames, all_times, q, speed_sigma, default_r, float(pc.max_speed_mps))
            )
    df = pd.DataFrame(rows)
    if len(df):
        df = df.sort_values(["frame", "player_id"], kind="stable")
    return conform(df, "players")


def _obs_sigma(o: Observation) -> float:
    return 0.0 if o.cov is None else float(np.sqrt(np.max(np.linalg.eigvalsh(o.cov))))


def _occlusion_bridge(boxes: dict[int, np.ndarray], max_gap_s: float, min_frac: float):
    """Gap test: the player was hidden behind someone nearer the camera. True when, on >= `min_frac` of the gap's
    frames, the linearly interpolated foot pixel lies inside a person box whose bottom is lower in the image."""

    def bridge(prev: Observation, cur: Observation) -> bool:
        if cur.t - prev.t > max_gap_s:
            return False
        fr = np.arange(prev.frame + 1, cur.frame)
        if not len(fr):
            return True
        w = (fr - prev.frame) / float(cur.frame - prev.frame)
        u = prev.u + w * (cur.u - prev.u)
        v = prev.v + w * (cur.v - prev.v)
        hidden = 0
        for f, uu, vv in zip(fr, u, v, strict=True):
            b = boxes.get(int(f))
            if b is not None and len(b):
                inside = (b[:, 0] <= uu) & (uu <= b[:, 2]) & (b[:, 1] <= vv) & (vv < b[:, 3] - 2.0)
                hidden += bool(inside.any())
        return hidden >= min_frac * len(fr)

    return bridge


def split_segments(
    obs: list[Observation], max_speed_mps: float, max_gap_frames: int, noise_m: float = 0.0, bridge=None
):
    """Split a frame-sorted track at gaps > max_gap_frames missing frames (unless `bridge(prev, cur)` says the
    player was occluded meanwhile) or steps faster than max_speed_mps (allowing 2 sigma of foot-point noise)."""
    if not obs:
        return []
    pieces: list[list[Observation]] = [[obs[0]]]
    for prev, cur in zip(obs[:-1], obs[1:], strict=True):
        dt = cur.t - prev.t
        dist = float(np.hypot(cur.x - prev.x, cur.y - prev.y))
        slack = 2.0 * float(np.hypot(_obs_sigma(prev), _obs_sigma(cur)))
        long_gap = cur.frame - prev.frame - 1 > max_gap_frames and not (bridge is not None and bridge(prev, cur))
        if dt <= 0 or long_gap or dist > max_speed_mps * dt + slack:
            pieces.append([cur])
        else:
            pieces[-1].append(cur)
    return pieces


def split_implausible(obs: list[Observation], max_speed_mps: float) -> list[list[Observation]]:
    """Split a frame-sorted track wherever consecutive samples imply a speed above `max_speed_mps` (no noise slack)."""
    if not obs:
        return []
    pieces: list[list[Observation]] = [[obs[0]]]
    for prev, cur in zip(obs[:-1], obs[1:], strict=True):
        dt = cur.t - prev.t
        dist = float(np.hypot(cur.x - prev.x, cur.y - prev.y))
        if dt <= 0 or dist > max_speed_mps * dt:
            pieces.append([cur])
        else:
            pieces[-1].append(cur)
    return pieces


def _plausible_rows(
    pid: str,
    obs: list[Observation],
    all_frames: np.ndarray,
    all_times: np.ndarray,
    q: float,
    speed_sigma: float,
    default_r: np.ndarray,
    max_speed: float,
    depth: int = 0,
) -> list[dict]:
    """Smoothed rows of one segment; if the smoothed speed anywhere exceeds `max_speed` (noisy foot points bridging a
    gap), the segment is split at the observation gap containing the peak and each part is smoothed on its own. Speed
    is never clipped: an impossible value means the segment was wrong, not that the player was slow."""
    rows = _segment_rows(pid, obs, all_frames, all_times, q, speed_sigma, default_r)
    peak = max(rows, key=lambda r: r["speed"]) if rows else None
    if peak is None or peak["speed"] <= max_speed or len(obs) < 2 or depth > 32:
        return rows
    frames = np.array([o.frame for o in obs])
    k = int(np.searchsorted(frames, peak["frame"], side="right"))
    k = min(max(k, 1), len(obs) - 1)
    args = (all_frames, all_times, q, speed_sigma, default_r, max_speed, depth + 1)
    return _plausible_rows(pid, obs[:k], *args) + _plausible_rows(pid, obs[k:], *args)


def _segment_rows(
    pid: str,
    obs: list[Observation],
    all_frames: np.ndarray,
    all_times: np.ndarray,
    q: float,
    speed_sigma: float,
    default_r: np.ndarray,
) -> list[dict]:
    f = np.array([o.frame for o in obs], dtype=np.int64)
    sel = (all_frames >= f[0]) & (all_frames <= f[-1])
    qf, qt = all_frames[sel], all_times[sel]
    idx = np.searchsorted(qf, f)
    z = np.full((len(qf), 2), np.nan)
    r = np.repeat(default_r[None], len(qf), axis=0)
    z[idx] = [[o.x, o.y] for o in obs]
    r[idx] = [default_r if o.cov is None else o.cov for o in obs]
    s, _ = kf.rts_smooth(qt, z, r, q, speed_sigma)
    uvc = np.array([[o.u, o.v, o.conf] for o in obs], dtype=float)
    filled, interp = interpolate_gaps(f, uvc, qf, len(qf))
    speed = np.hypot(s[:, 2], s[:, 3])  # |v| of the smoothed state; distance = sum(speed) * dt
    team = pid[0]
    return [
        {
            "frame": int(qf[i]),
            "t": float(qt[i]),
            "player_id": pid,
            "team": team,
            "u": float(filled[i, 0]),
            "v": float(filled[i, 1]),
            "x": float(s[i, 0]),
            "y": float(s[i, 1]),
            "speed": float(speed[i]),
            "conf": float("nan") if interp[i] else float(filled[i, 2]),
            "interpolated": bool(interp[i]),
        }
        for i in range(len(qf))
    ]


def cap_per_side(df: pd.DataFrame, per_side: int) -> pd.DataFrame:
    """At most `per_side` rows per frame and side of the net: while crossing the net (end change) a third player can
    be momentarily on one side; the row(s) closest to the net are dropped."""
    if not len(df):
        return df
    side = np.where(df["y"].to_numpy(dtype=float) < NET_Y_M, 0, 1)
    tmp = df.assign(_side=side, _dnet=np.abs(df["y"].to_numpy(dtype=float) - NET_Y_M))
    tmp = tmp.sort_values(["frame", "_side", "_dnet"], ascending=[True, True, False], kind="stable")
    rank = tmp.groupby(["frame", "_side"]).cumcount()
    keep = tmp[rank < per_side].drop(columns=["_side", "_dnet"])
    return keep.sort_values(["frame", "player_id"], kind="stable").reset_index(drop=True)


# ---------------------------------------------------------------- legacy helpers (M0, still used by tests / tools)
def moving_average(values: np.ndarray, window: int) -> np.ndarray:
    """Centred moving average along axis 0 with truncated windows at the edges."""
    values = np.asarray(values, dtype=float)
    n = len(values)
    k = window // 2
    out = np.empty_like(values)
    for i in range(n):
        out[i] = values[max(0, i - k) : min(n, i + k + 1)].mean(axis=0)
    return out


def smoothed_speed(t: np.ndarray, xy: np.ndarray, window: int) -> np.ndarray:
    """|centred mean of step velocities| — never exceeds the largest raw step speed in the window."""
    n = len(t)
    speed = np.full(n, np.nan)
    if n < 2:
        return speed
    dt = np.diff(t)
    vel = np.diff(xy, axis=0) / np.where(dt > 0, dt, np.nan)[:, None]
    k = window // 2
    for i in range(n):
        lo, hi = max(0, i - k), min(n - 1, i + k)
        if hi <= lo:
            lo = max(0, i - 1)
            hi = lo + 1
        chunk = vel[lo:hi]
        chunk = chunk[np.isfinite(chunk).all(axis=1)]
        if len(chunk):
            speed[i] = float(np.linalg.norm(chunk.mean(axis=0)))
    return speed
