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
        )
        for i in np.flatnonzero(keep)
    ]


def ground_covariances(mapper, uv: np.ndarray, sigma_px: float, min_sigma_m: float) -> np.ndarray:
    """(N, 2, 2) ground covariance of foot points with isotropic pixel noise `sigma_px` (camera Jacobian by finite
    differences of `mapper.image_to_ground`), plus an isotropic floor `min_sigma_m`."""
    uv = np.asarray(uv, dtype=float).reshape(-1, 2)
    g0 = mapper.image_to_ground(uv)
    gu = mapper.image_to_ground(uv + np.array([1.0, 0.0]))
    gv = mapper.image_to_ground(uv + np.array([0.0, 1.0]))
    jac = np.stack([gu - g0, gv - g0], axis=2)  # (N, 2, 2): columns d/du, d/dv
    cov = sigma_px**2 * np.einsum("nij,nkj->nik", jac, jac) + min_sigma_m**2 * np.eye(2)[None]
    bad = ~np.isfinite(cov).all(axis=(1, 2))
    cov[bad] = np.eye(2) * 1e6
    return cov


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
    dup_count: int = 0  # consecutive frames spent coasting on top of another (updated) tracklet

    def add(self, frame: int, t: float, c: Candidate, r: np.ndarray) -> None:
        self.frames.append(int(frame))
        self.times.append(float(t))
        self.xy.append((c.x, c.y))
        self.uv.append((c.u, c.v))
        self.conf.append(c.conf)
        self.cov.append(r)
        self.last_t = float(t)
        self.end_s = self.s.copy()
        if c.app is not None:
            a = np.asarray(c.app, float)
            self.app_sum = a.copy() if self.app_sum is None else self.app_sum + a
            self.app_n += 1

    @property
    def appearance(self) -> np.ndarray | None:
        return None if self.app_sum is None else self.app_sum / self.app_n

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
        self.default_r = np.eye(2) * max(float(pc.meas_sigma_min_m), 0.05) ** 2
        self.active: list[Tracklet] = []
        self.done: list[Tracklet] = []
        self._ids = itertools.count()

    def update(self, frame: int, t: float, cands: list[Candidate]) -> None:
        keep = []
        for tr in self.active:
            lost = t - tr.last_t
            if len(tr) < self.confirm_hits and lost > self.tentative_lost:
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
                cost[i, j] = d2 + (self.app_w * hellinger(a, c.app) if a is not None and c.app is not None else 0.0)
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
        return sorted(out, key=lambda tr: (tr.start_t, tr.tid))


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
        self.tracklets.append(tr)
        if tr.app_sum is not None:
            self.app_sum = tr.app_sum.copy() if self.app_sum is None else self.app_sum + tr.app_sum
            self.app_n += tr.app_n

    @property
    def last(self) -> Tracklet:
        return self.tracklets[-1]

    @property
    def appearance(self) -> np.ndarray | None:
        return None if self.app_sum is None else self.app_sum / self.app_n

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
    min_obs: int
    create_min_s: float
    create_inside_frac: float
    play_side_m: float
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
            min_obs=int(pc.min_tracklet_obs),
            create_min_s=float(pc.create_min_s),
            create_inside_frac=float(pc.create_min_inside_frac),
            play_side_m=float(pc.play_area_side_m),
            play_back_m=float(pc.margin_back_m),
            per_side=per_side,
            n_ids=2 * per_side,
        )


def _inside_frac(tr: Tracklet, prm: LinkParams) -> float:
    return float(np.mean(in_play_area(np.asarray(tr.xy), prm.play_side_m, prm.play_back_m)))


def _sigma(tr: Tracklet, k: int) -> float:
    return float(np.sqrt(np.max(np.linalg.eigvalsh(tr.cov[k]))))


def link_cost(ident: Identity, tr: Tracklet, prm: LinkParams, inside: float) -> float:
    """Cost of continuing `ident` with tracklet `tr` (BIG = not allowed)."""
    last = ident.last
    gap = tr.start_t - last.end_t
    if gap <= 0:
        return BIG  # overlapping in time: a different person (or a duplicate box)
    end_s = last.end_s if last.end_s is not None else np.r_[last.xy[-1], 0.0, 0.0]
    p_hat = end_s[:2] + end_s[2:] * min(gap, 0.3)
    start = np.asarray(tr.xy[0])
    d = float(np.hypot(*(start - p_hat)))
    d0 = float(np.hypot(*(start - np.asarray(last.xy[-1]))))
    sig = max(_sigma(tr, 0), _sigma(last, -1))
    if d0 > prm.max_speed * gap + prm.gate_noise + 3.0 * sig:
        return BIG  # physically unreachable
    cost = d / (prm.gate_noise + 2.0 * sig + prm.walk_speed * gap)
    a, b = ident.appearance, tr.appearance
    app = None if a is None or b is None else hellinger(a, b)
    if app is not None:
        if app > prm.app_max:
            return BIG
        cost += prm.app_weight * app / prm.app_max
    if gap > prm.short_gap_s and inside < prm.create_inside_frac and app is None:
        return BIG  # long gap: only a player-like tracklet or a matching appearance can be the same person
    return cost if cost <= prm.max_cost else BIG


def _side(y: float) -> str:
    return "near" if y < NET_Y_M else "far"


def _is_duplicate(tr: Tracklet, idents: list[Identity], gate: float) -> bool:
    """`tr` runs alongside an identity at (almost) the same place: a second box on the same person."""
    fr = np.asarray(tr.frames)
    xy = np.asarray(tr.xy)
    for ident in idents:
        for other in ident.tracklets:
            if other.end_t < tr.start_t or other.start_t > tr.end_t:
                continue
            common, ia, ib = np.intersect1d(fr, np.asarray(other.frames), return_indices=True)
            if len(common) and float(np.median(np.linalg.norm(xy[ia] - np.asarray(other.xy)[ib], axis=1))) < gate:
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
            cost = np.array([[link_cost(idn, tr, prm, inside[tr.tid]) for idn in idents] for tr in batch])
            ri, ci = linear_sum_assignment(cost)
            for a, b in zip(ri, ci, strict=True):
                if cost[a, b] < BIG:
                    idents[b].add(batch[a])
                    assigned.add(a)
        rest = sorted((k for k in range(len(batch)) if k not in assigned), key=lambda k: -batch[k].duration)
        for k in rest:
            tr = batch[k]
            if len(idents) >= prm.n_ids:
                break
            if tr.duration < prm.create_min_s or inside[tr.tid] < prm.create_inside_frac:
                continue
            side = _side(tr.xy[0][1])
            n_side = sum(_side(idn.position_at(tr.start_t)[1]) == side for idn in idents)
            if n_side >= prm.per_side or _is_duplicate(tr, idents, 2.0 * prm.gate_noise):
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

    def __post_init__(self) -> None:
        self.builder = TrackletBuilder(self.cfg)

    def update(self, frame: int, t: float, candidates: list[Candidate]) -> None:
        self.frames.append(int(frame))
        self.times.append(float(t))
        self.builder.update(frame, t, candidates)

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
        df = build_players_table(self.observations(), self.frames, self.times, self.cfg)
        return cap_per_side(df, per_side)


def build_players_table(
    observations: list[Observation], frames: Sequence[int], times: Sequence[float], cfg: Config
) -> pd.DataFrame:
    """Per player: split into plausible segments, RTS-smooth every frame of each segment, speed = |v|."""
    pc = cfg.players
    max_gap = int(pc.max_gap_frames)
    q = float(pc.smooth_q)
    debias = bool(pc.speed_debias)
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
        for piece in split_segments(obs, float(pc.max_speed_mps), max_gap, float(pc.gate_noise_m)):
            rows.extend(_segment_rows(pid, piece, all_frames, all_times, q, speed_sigma, default_r, debias))
    df = pd.DataFrame(rows)
    if len(df):
        df = df.sort_values(["frame", "player_id"], kind="stable")
    return conform(df, "players")


def _obs_sigma(o: Observation) -> float:
    return 0.0 if o.cov is None else float(np.sqrt(np.max(np.linalg.eigvalsh(o.cov))))


def split_segments(obs: list[Observation], max_speed_mps: float, max_gap_frames: int, noise_m: float = 0.0):
    """Split a frame-sorted track at gaps > max_gap_frames missing frames or steps faster than max_speed_mps
    (allowing 2 sigma of foot-point noise of both samples)."""
    if not obs:
        return []
    pieces: list[list[Observation]] = [[obs[0]]]
    for prev, cur in zip(obs[:-1], obs[1:], strict=True):
        dt = cur.t - prev.t
        dist = float(np.hypot(cur.x - prev.x, cur.y - prev.y))
        slack = 2.0 * float(np.hypot(_obs_sigma(prev), _obs_sigma(cur)))
        if dt <= 0 or cur.frame - prev.frame - 1 > max_gap_frames or dist > max_speed_mps * dt + slack:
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


def _segment_rows(
    pid: str,
    obs: list[Observation],
    all_frames: np.ndarray,
    all_times: np.ndarray,
    q: float,
    speed_sigma: float,
    default_r: np.ndarray,
    debias: bool = True,
) -> list[dict]:
    f = np.array([o.frame for o in obs], dtype=np.int64)
    sel = (all_frames >= f[0]) & (all_frames <= f[-1])
    qf, qt = all_frames[sel], all_times[sel]
    idx = np.searchsorted(qf, f)
    z = np.full((len(qf), 2), np.nan)
    r = np.repeat(default_r[None], len(qf), axis=0)
    z[idx] = [[o.x, o.y] for o in obs]
    r[idx] = [default_r if o.cov is None else o.cov for o in obs]
    s, p = kf.rts_smooth(qt, z, r, q, speed_sigma)
    uvc = np.array([[o.u, o.v, o.conf] for o in obs], dtype=float)
    filled, interp = interpolate_gaps(f, uvc, qf, len(qf))
    speed = smoothed_speed_from_states(s, p, debias)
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


def smoothed_speed_from_states(s: np.ndarray, p: np.ndarray, debias: bool) -> np.ndarray:
    """|v| of smoothed states; with `debias`, E|v_hat|^2 = |v|^2 + tr(P_v) is corrected (noise at standstill would
    otherwise add distance): speed = sqrt(max(|v_hat|^2 - tr(P_v), 0))."""
    v2 = s[:, 2] ** 2 + s[:, 3] ** 2
    if debias:
        v2 = np.maximum(v2 - (p[:, 2, 2] + p[:, 3, 3]), 0.0)
    return np.sqrt(v2)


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
