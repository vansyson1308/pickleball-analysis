"""Stage 2 of player tracking: a fixed roster of identities (2 per side, 1 in singles) built from tracklets (SPEC §5.4).

Tracklets are linked to identities in time order by motion continuity and appearance (Hungarian over tracklets that
start together). Identity follows the person, not the court half. Rules:
- after a gap > `link_short_gap_s` only tracklets inside the playing area link (bystanders by the posts look alike);
- after a gap >= `link_long_gap_s` appearance is required on both sides; without it a same-side link is kept but
  reported (`Identity.warnings` -> metrics.json `tracking.warnings`, "identity not verified");
- crossing the net between tracklets (ends change only between games) needs a long gap and a close appearance match;
- a long tracklet blocked by a short fragment just linked to an identity preempts it (the fragment is unlinked and
  any tail it trimmed is restored).
New identities are created by evidence of play, not first come: a tracklet must rank among the free slots of its side
against the concurrent candidates starting within `roster_defer_s` (inside the lines, motion, overlap with rallies,
duration). Afterwards an identity's leading episode with weak evidence that is separated from the rest by a gap is
unlinked (a coach on court before warm-up). Tracklets never linked (referee, spectators, adjacent courts, false
positives) never get a player_id.

Teams: partners = the pair on the same side at the reference frame (first rally start with all players present,
else the first such frame, else the pairing that shares a side most often). Team A = the pair on the near end there;
A1/B1 = the player in the right-hand court from that team's view facing the net (near: larger X, far: smaller X).
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import combinations

import numpy as np
from scipy.optimize import linear_sum_assignment

from ..config import Config
from ..geometry import NET_Y_M, in_court_mask
from .appearance import hellinger
from .candidates import in_play_area
from .tracklets import BIG, Tracklet


def _side(y: float) -> str:
    return "near" if y < NET_Y_M else "far"


@dataclass(eq=False)
class Identity:
    idx: int
    gallery_min: int = 10
    tracklets: list[Tracklet] = field(default_factory=list)
    team: str | None = None
    player_id: str | None = None
    warnings: list[dict] = field(default_factory=list)
    _trims: list[tuple[Tracklet, Tracklet] | None] = field(default_factory=list)  # per add: (trimmed, its tail)

    def add(self, tr: Tracklet, unverified: bool = False) -> None:
        trim = None
        if self.tracklets and tr.start_t <= self.last.end_t:
            tail = self.last.trim_from(tr.start_t)
            trim = None if tail is None else (self.last, tail)
        if unverified and self.tracklets:
            self.warnings.append(
                {"frame_start": int(self.last.frames[-1]), "frame_end": int(tr.frames[0]), "tid": tr.tid}
            )
        self.tracklets.append(tr)
        self._trims.append(trim)

    def pop(self) -> Tracklet:
        """Unlink the last tracklet (preempted by a better continuation); restores a tail it trimmed."""
        tr = self.tracklets.pop()
        trim = self._trims.pop()
        if trim is not None:
            trim[0].restore(trim[1])
        self.warnings = [w for w in self.warnings if w["tid"] != tr.tid]
        return tr

    def unlink_all(self) -> None:
        while self.tracklets:
            self.pop()

    @property
    def last(self) -> Tracklet:
        return self.tracklets[-1]

    @property
    def appearance(self) -> np.ndarray | None:
        sums = [tr.app_sum for tr in self.tracklets if tr.app_sum is not None]
        n = sum(tr.app_n for tr in self.tracklets)
        return np.sum(sums, axis=0) / n if sums and n else None

    def appearance_distance(self, desc: np.ndarray) -> float | None:
        """Nearest-neighbour Hellinger distance to the identity's gallery (overall mean + every linked tracklet's
        mean with >= `gallery_min` descriptors): front/back views and lighting changes each get an entry."""
        gallery = [tr.appearance for tr in self.tracklets if tr.app_n >= self.gallery_min]
        overall = self.appearance
        if overall is not None:
            gallery.append(overall)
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
    gate_k: float
    sigma_k: float
    walk_speed: float
    extrapolate_s: float
    max_cost: float
    short_gap_s: float
    long_gap_s: float
    app_max: float
    app_soft_max: float
    app_weight: float
    app_missing: float
    side_change_app_max: float
    gallery_min: int
    batch_s: float
    probe_s: float
    overlap_s: float
    short_penalty: float
    min_obs: int
    create_min_s: float
    create_inside_frac: float
    play_side_m: float
    play_back_m: float
    inside_window_s: float
    duplicate_dist: float
    duplicate_q: float
    defer_s: float
    lines_side_m: float
    motion_ref_m: float
    evidence_min: float
    static_motion: float
    revalidate_gap_s: float
    revalidate_margin: float
    identity_min_play: float
    validate_rounds: int
    entry_outside_s: float
    entry_inside_s: float
    entry_frac: float
    entry_min_seen: int
    rank_cut_frac: float
    per_side: int
    n_ids: int

    @classmethod
    def from_config(cls, cfg: Config, mode: str) -> LinkParams:
        pc = cfg.players
        per_side = int(pc.per_side_singles if mode == "singles" else pc.per_side_doubles)
        return cls(
            max_speed=float(pc.max_speed_mps),
            gate_noise=float(pc.gate_noise_m),
            gate_k=float(pc.gate_sigma_k),
            sigma_k=float(pc.link_sigma_k),
            walk_speed=float(pc.link_walk_speed_mps),
            extrapolate_s=float(pc.link_extrapolate_s),
            max_cost=float(pc.link_max_cost),
            short_gap_s=float(pc.link_short_gap_s),
            long_gap_s=float(pc.link_long_gap_s),
            app_max=float(pc.link_app_max),
            app_soft_max=float(pc.link_app_soft_max),
            app_weight=float(pc.link_app_weight),
            app_missing=float(pc.link_app_missing),
            side_change_app_max=float(pc.link_side_change_app_max),
            gallery_min=int(pc.gallery_min_samples),
            batch_s=float(pc.link_batch_s),
            probe_s=float(pc.link_probe_s),
            overlap_s=float(pc.link_overlap_s),
            short_penalty=float(pc.link_short_penalty),
            min_obs=int(pc.min_tracklet_obs),
            create_min_s=float(pc.create_min_s),
            create_inside_frac=float(pc.create_min_inside_frac),
            play_side_m=float(pc.play_area_side_m),
            play_back_m=float(pc.margin_back_m),
            inside_window_s=float(pc.inside_window_s),
            duplicate_dist=float(pc.duplicate_dist_m),
            duplicate_q=float(pc.duplicate_quantile),
            defer_s=float(pc.roster_defer_s),
            lines_side_m=float(pc.evidence_lines_side_m),
            motion_ref_m=float(pc.evidence_motion_ref_m),
            evidence_min=float(pc.evidence_min),
            static_motion=float(pc.evidence_static_motion),
            revalidate_gap_s=float(pc.revalidate_gap_s),
            revalidate_margin=float(pc.revalidate_margin),
            identity_min_play=float(pc.identity_min_play),
            validate_rounds=int(pc.identity_validate_rounds),
            entry_outside_s=float(pc.entry_outside_s),
            entry_inside_s=float(pc.entry_inside_s),
            entry_frac=float(pc.entry_frac),
            entry_min_seen=int(pc.entry_min_seen),
            rank_cut_frac=float(pc.rank_cut_frac),
            per_side=per_side,
            n_ids=2 * per_side,
        )


# ------------------------------------------------------------------------------------------------ tracklet features
def _window(tr: Tracklet, prm: LinkParams) -> np.ndarray:
    n = int(np.searchsorted(tr.times, tr.start_t + prm.inside_window_s, side="right"))
    return np.asarray(tr.xy[: max(n, 1)], dtype=float)


def inside_frac(tr: Tracklet, prm: LinkParams) -> float:
    """Fraction of the tracklet's first `inside_window_s` inside the playing area (where it appears matters: a later
    walk round the post at an end change must not disqualify it)."""
    return float(np.mean(in_play_area(_window(tr, prm), prm.play_side_m, prm.play_back_m)))


def evidence_parts(tr: Tracklet, prm: LinkParams, rallies: Sequence[tuple[float, float]] = ()) -> dict[str, float]:
    """Evidence of play over the tracklet's first `inside_window_s`, each part in [0, 1]: `lines` = fraction inside
    the lines (court + `evidence_lines_side_m` sideways, the back margin behind the baselines), `motion` =
    positional spread / `evidence_motion_ref_m` (capped), `rally` = fraction of time inside rallies, `duration` =
    duration / window."""
    xy = _window(tr, prm)
    lines = float(np.mean(in_court_mask(xy, prm.lines_side_m, prm.play_back_m)))
    spread = float(np.sqrt(np.var(xy[:, 0]) + np.var(xy[:, 1]))) if len(xy) > 1 else 0.0
    motion = min(1.0, spread / prm.motion_ref_m) if prm.motion_ref_m > 0 else 0.0
    t = np.asarray(tr.times[: len(xy)])
    in_rally = np.zeros(len(t), dtype=bool)
    for a, b in rallies:
        in_rally |= (t >= a) & (t <= b)
    dur = min(tr.duration, prm.inside_window_s) / prm.inside_window_s if prm.inside_window_s > 0 else 1.0
    return {"lines": lines, "motion": motion, "rally": float(in_rally.mean()), "duration": dur}


def evidence(tr: Tracklet, prm: LinkParams, rallies: Sequence[tuple[float, float]] = ()) -> float:
    """Total evidence of play (0..4), see `evidence_parts`."""
    return float(sum(evidence_parts(tr, prm, rallies).values()))


# ------------------------------------------------------------------------------------------------------- linking
def _reference(ident: Identity, tr: Tracklet, prm: LinkParams):
    """(index of the identity's last sample before `tr` starts, end time, end xy, end state) or None."""
    last = ident.last
    if tr.start_t <= last.start_t:
        return None
    k = len(last) - 1
    if tr.start_t <= last.end_t:  # overlap: allowed briefly, the identity's tail after tr.start_t would be dropped
        if last.end_t - tr.start_t > prm.overlap_s:
            return None
        k = int(np.searchsorted(last.times, tr.start_t, side="left")) - 1
        if k < 0:
            return None
    xy = np.asarray(last.xy[k])
    state = last.end_s if (k == len(last) - 1 and last.end_s is not None) else np.r_[xy, 0.0, 0.0]
    return k, last.times[k], xy, state


def _motion_cost(ident: Identity, tr: Tracklet, prm: LinkParams, ref) -> tuple[float, int]:
    """Best normalised distance over the tracklet's first `link_probe_s` (one bad foot point at a tracklet start
    does not break a link) and the index of that sample; BIG if physically unreachable."""
    k_ref, end_t, end_xy, end_s = ref
    sig_last = ident.last.sigma(k_ref)
    best, best_k = BIG, 0
    for k in range(len(tr)):
        if k and tr.times[k] - tr.start_t > prm.probe_s:
            break
        gap = max(tr.times[k] - end_t, 1e-3)
        z = np.asarray(tr.xy[k])
        sig = max(tr.sigma(k), sig_last)
        if float(np.hypot(*(z - end_xy))) > prm.max_speed * gap + prm.gate_noise + prm.gate_k * sig:
            continue
        p_hat = end_s[:2] + end_s[2:] * min(gap, prm.extrapolate_s)
        c = float(np.hypot(*(z - p_hat))) / (prm.gate_noise + prm.sigma_k * sig + prm.walk_speed * gap)
        if c < best:
            best, best_k = c, k
    return best, best_k


def link_cost(ident: Identity, tr: Tracklet, prm: LinkParams, inside: float) -> float:
    """Cost of continuing `ident` with tracklet `tr` (BIG = not allowed); rules in the module docstring."""
    ref = _reference(ident, tr, prm)
    if ref is None:
        return BIG
    best, best_k = _motion_cost(ident, tr, prm, ref)
    if best >= BIG:
        return BIG
    gap = tr.start_t - ref[1]
    same_side = _side(ref[2][1]) == _side(tr.xy[best_k][1])
    long_gap = gap >= prm.long_gap_s
    app = None if tr.appearance is None else ident.appearance_distance(tr.appearance)
    cost = best
    if not same_side and (not long_gap or app is None or tr.app_n < prm.gallery_min):
        return BIG  # ends change only between games: across the net only after a break with appearance evidence
    if app is not None:
        soft = same_side and not long_gap and inside >= prm.create_inside_frac and tr.duration >= prm.create_min_s
        limit = prm.side_change_app_max if not same_side else (prm.app_soft_max if soft else prm.app_max)
        if app > limit:
            return BIG
        cost += prm.app_weight * app / prm.app_max
    elif ident.appearance is not None:
        cost += prm.app_weight * prm.app_missing  # no evidence: never cheaper than a plausible appearance match
    if gap > prm.short_gap_s and inside < prm.create_inside_frac:
        return BIG  # long gap: only a tracklet inside the playing area (dark-clothed bystanders look alike)
    return cost if cost <= prm.max_cost else BIG


def unverified(ident: Identity, tr: Tracklet, prm: LinkParams) -> bool:
    """A link after a long gap made without appearance on one side (kept, but reported)."""
    gap = tr.start_t - ident.last.end_t
    return gap >= prm.long_gap_s and (tr.appearance is None or ident.appearance is None)


def _is_duplicate(tr: Tracklet, idents: list[Identity], prm: LinkParams) -> bool:
    """`tr` stays on top of an identity (`duplicate_quantile` of common frames within `duplicate_dist_m`)."""
    fr = np.asarray(tr.frames)
    xy = np.asarray(tr.xy)
    for ident in idents:
        for other in ident.tracklets:
            if other.end_t < tr.start_t or other.start_t > tr.end_t:
                continue
            common, ia, ib = np.intersect1d(fr, np.asarray(other.frames), return_indices=True)
            if not len(common):
                continue
            d = np.linalg.norm(xy[ia] - np.asarray(other.xy)[ib], axis=1)
            if float(np.quantile(d, prm.duplicate_q)) < prm.duplicate_dist:
                return True
    return False


@dataclass
class _Pool:
    """Tracklets eligible for linking, with their precomputed features."""

    items: list[Tracklet]
    inside: dict[int, float]
    parts: dict[int, dict[str, float]]
    decided: set[int] = field(default_factory=set)

    def ev(self, tid: int) -> float:
        return float(sum(self.parts[tid].values())) if tid in self.parts else 0.0


def _max_tid(tracklets: list[Tracklet]) -> int:
    return max((tr.tid for tr in tracklets), default=0)


def split_on_entry(tracklets: list[Tracklet], prm: LinkParams, ids) -> list[Tracklet]:
    """Cut a tracklet where the person enters the playing area after waiting outside it: at a sample that is inside
    while >= `entry_frac` of the preceding `entry_outside_s` was outside and >= `entry_frac` of the following
    `entry_inside_s` is inside (tolerates foot-point flicker at the boundary; cut-box pseudo feet do not vote). The part inside is judged on its own (a
    player who waits beside the court and walks in gets an identity as soon as he plays); continuity re-links the
    parts when appropriate."""
    out = []
    for tr in tracklets:
        inside = in_play_area(np.asarray(tr.xy, dtype=float), prm.play_side_m, prm.play_back_m).astype(float)
        seen = ~np.asarray(tr.cuts, dtype=bool)  # cut-box samples are pseudo feet: they do not vote ...
        if not seen.any():
            seen[:] = True  # ... unless there is nothing else
        t = np.asarray(tr.times)
        c_in = np.r_[0.0, np.cumsum(inside * seen)]
        c_n = np.r_[0.0, np.cumsum(seen)]
        cuts: list[int] = []
        k = 1
        while k < len(tr):
            if inside[k] and seen[k] and t[k] - t[0] >= prm.entry_outside_s:
                a = int(np.searchsorted(t, t[k] - prm.entry_outside_s))
                b = int(np.searchsorted(t, t[k] + prm.entry_inside_s, side="right"))
                n_out, n_in = c_n[k] - c_n[a], c_n[b] - c_n[k]
                if min(n_out, n_in) < prm.entry_min_seen:
                    k += 1
                    continue  # not enough visible feet to tell
                out_frac = 1.0 - (c_in[k] - c_in[a]) / n_out
                in_frac = (c_in[b] - c_in[k]) / n_in
                if out_frac >= prm.entry_frac and in_frac >= prm.entry_frac and t[b - 1] - t[k] >= prm.entry_inside_s:
                    cuts.append(k)
                    k = b
                    continue
            k += 1
        pieces = [tr]
        for c in sorted(cuts, reverse=True):
            pieces.insert(1, tr.split_at(c, next(ids)))
        out.extend(pieces)
    return out


class RosterBuilder:
    def __init__(self, prm: LinkParams, rallies: Sequence[tuple[float, float]] = ()) -> None:
        self.prm = prm
        self.rallies = list(rallies)
        self.idents: list[Identity] = []

    # -------------------------------------------------------------- main loop
    def run(self, tracklets: list[Tracklet]) -> list[Identity]:
        """Link, then re-validate: identities without evidence of play are dissolved and the roster is rebuilt
        without their tracklets (their slots go to the players), at most `validate_rounds` times."""
        prm = self.prm
        items = split_on_entry(
            [tr for tr in tracklets if len(tr) >= prm.min_obs], prm, itertools.count(_max_tid(tracklets) + 1)
        )
        items = sorted(items, key=lambda tr: (tr.start_t, tr.tid))
        excluded: set[int] = set()
        for _ in range(prm.validate_rounds + 1):
            for idn in self.idents:  # undo the previous round (restores trimmed tails)
                idn.unlink_all()
            self.idents = []
            pool = self._build(items, excluded)
            bad = [idn for idn in self.idents if self._play(idn, pool) < prm.identity_min_play]
            if not bad:
                break
            for idn in bad:
                excluded.update(tr.tid for tr in idn.tracklets)
        self.idents = [idn for idn in self.idents if self._play(idn, pool) >= prm.identity_min_play]
        for k, idn in enumerate(self.idents):
            idn.idx = k
        return self.idents

    def _build(self, items: list[Tracklet], excluded: set[int]) -> _Pool:
        prm = self.prm
        use = [tr for tr in items if tr.tid not in excluded]
        pool = _Pool(
            use,
            {tr.tid: inside_frac(tr, prm) for tr in use},
            {tr.tid: evidence_parts(tr, prm, self.rallies) for tr in use},
        )
        i = 0
        while i < len(use):
            j = i
            while j < len(use) and use[j].start_t <= use[i].start_t + prm.batch_s:
                j += 1
            batch = use[i:j]
            assigned = self._link_batch(batch, pool) if self.idents else set()
            self._create(batch, assigned, pool, j)
            pool.decided.update(tr.tid for tr in batch)
            i = j
        self._revalidate(pool)
        return pool

    def _play(self, idn: Identity, pool: _Pool) -> float:
        """Evidence of play of an identity: the best (lines + motion + rally) over its tracklets."""
        best = 0.0
        for tr in idn.tracklets:
            p = pool.parts.get(tr.tid)
            if p is not None:
                best = max(best, p["lines"] + p["motion"] + p["rally"])
        return best

    def _add(self, ident: Identity, tr: Tracklet) -> None:
        ident.add(tr, unverified=unverified(ident, tr, self.prm))

    def _link_batch(self, batch: list[Tracklet], pool: _Pool) -> set[int]:
        prm = self.prm
        short = np.array([prm.short_penalty if tr.duration < prm.create_min_s else 0.0 for tr in batch])
        cost = np.array([[link_cost(idn, tr, prm, pool.inside[tr.tid]) for idn in self.idents] for tr in batch])
        assigned: set[int] = set()
        ri, ci = linear_sum_assignment(cost + short[:, None])
        for a, b in zip(ri, ci, strict=True):
            if cost[a, b] < BIG:
                self._add(self.idents[b], batch[a])
                assigned.add(a)
        # second chance (longest first): continue an identity just given a tracklet of this window, overlapping it
        # briefly (the overlapped tail is trimmed), or preempt a short fragment
        for k in sorted((k for k in range(len(batch)) if k not in assigned), key=lambda k: -batch[k].duration):
            tr = batch[k]
            if tr.duration < prm.create_min_s:
                continue
            c2 = [link_cost(idn, tr, prm, pool.inside[tr.tid]) for idn in self.idents]
            b = int(np.argmin(c2))
            if c2[b] < BIG:
                self._add(self.idents[b], tr)
                assigned.add(k)
            elif self._preempt(tr, pool):
                assigned.add(k)
        return assigned

    def _preempt(self, tr: Tracklet, pool: _Pool) -> bool:
        prm = self.prm
        for idn in self.idents:
            frag = idn.last
            if len(idn.tracklets) < 2 or frag.duration >= prm.create_min_s or frag.end_t < tr.start_t:
                continue
            idn.pop()
            if link_cost(idn, tr, prm, pool.inside[tr.tid]) < BIG:
                self._add(idn, tr)
                return True
            self._add(idn, frag)
        return False

    # -------------------------------------------------------------- creation by evidence
    def _eligible(self, tr: Tracklet, pool: _Pool) -> bool:
        prm = self.prm
        return tr.duration >= prm.create_min_s and pool.inside[tr.tid] >= prm.create_inside_frac

    def _rank_key(self, tr: Tracklet, pool: _Pool) -> tuple:
        """Evidence of play first; at equal evidence visible feet beat a mostly cut-box tracklet, then duration."""
        cut_frac = tr.n_cut / max(len(tr), 1)
        return (-round(pool.ev(tr.tid), 6), cut_frac > self.prm.rank_cut_frac, -tr.duration, tr.tid)

    def _free_slots(self, side: str, t: float) -> int:
        return self.prm.per_side - sum(_side(idn.position_at(t)[1]) == side for idn in self.idents)

    def _create(self, batch: list[Tracklet], assigned: set[int], pool: _Pool, next_index: int) -> None:
        prm = self.prm
        rest = [batch[k] for k in range(len(batch)) if k not in assigned and self._eligible(batch[k], pool)]
        rejected: set[int] = set()
        for tr in sorted(rest, key=lambda tr: self._rank_key(tr, pool)):
            side = _side(tr.xy[0][1])
            free = self._free_slots(side, tr.start_t)
            if len(self.idents) >= prm.n_ids or free <= 0 or _is_duplicate(tr, self.idents, prm):
                rejected.add(tr.tid)
                continue
            if self._rivals_ahead(tr, pool, side, rejected) >= free:
                rejected.add(tr.tid)
                continue  # better-evidenced concurrent candidates (now or soon) need the free slots
            idn = Identity(len(self.idents), prm.gallery_min)
            idn.add(tr)
            self.idents.append(idn)

    def _rivals_ahead(self, tr: Tracklet, pool: _Pool, side: str, rejected: set[int]) -> int:
        """Undecided candidates on the same side that are concurrent with `tr`, start within `roster_defer_s` of it,
        rank higher and cannot continue an existing identity (a later continuation of the same person does not overlap
        it and is no rival either)."""
        key = self._rank_key(tr, pool)
        linked = {t.tid for idn in self.idents for t in idn.tracklets}
        n = 0
        for o in pool.items:
            if o.start_t > tr.start_t + self.prm.defer_s:
                break
            if o is tr or o.tid in linked or o.tid in pool.decided or o.tid in rejected:
                continue
            if o.start_t > tr.end_t or o.end_t < tr.start_t or not self._eligible(o, pool):
                continue
            if _side(o.xy[0][1]) != side or self._rank_key(o, pool) >= key:
                continue
            if any(link_cost(idn, o, self.prm, pool.inside[o.tid]) < BIG for idn in self.idents):
                continue  # a continuation of an existing identity does not need a free slot
            n += 1
        return n

    # -------------------------------------------------------------- re-validation
    def _revalidate(self, pool: _Pool) -> None:
        """Unlink an identity's leading episode (tracklets before the first gap > `revalidate_gap_s`) when its
        evidence is below `evidence_min`, or when it is shorter than `roster_defer_s`, static (motion part below
        `evidence_static_motion`) and weaker than the next episode by `revalidate_margin` (e.g. a coach standing on
        court before the players arrive)."""
        prm = self.prm
        for idn in self.idents:
            while len(idn.tracklets) > 1:
                k = self._first_episode_end(idn)
                if k is None:
                    break
                head, rest = idn.tracklets[: k + 1], idn.tracklets[k + 1 :]
                ev_head = max(pool.ev(t.tid) for t in head)
                ev_next = pool.ev(rest[0].tid)
                static = max(pool.parts.get(t.tid, {}).get("motion", 0.0) for t in head) < prm.static_motion
                dur_head = head[-1].end_t - head[0].start_t
                weaker = dur_head < prm.defer_s and static and ev_head < ev_next - prm.revalidate_margin
                weak = ev_head < prm.evidence_min or weaker
                if not weak:
                    break
                trim = idn._trims[k + 1]
                if trim is not None:  # the head is unlinked: give it back the tail the next episode trimmed
                    trim[0].restore(trim[1])
                idn.tracklets = rest
                idn._trims = idn._trims[k + 1 :]
                idn._trims[0] = None
                dropped = {t.tid for t in head} | {rest[0].tid}
                idn.warnings = [w for w in idn.warnings if w["tid"] not in dropped]

    def _first_episode_end(self, idn: Identity) -> int | None:
        for k in range(len(idn.tracklets) - 1):
            if idn.tracklets[k + 1].start_t - idn.tracklets[k].end_t > self.prm.revalidate_gap_s:
                return k
        return None


def link_identities(
    tracklets: list[Tracklet], prm: LinkParams, rallies: Sequence[tuple[float, float]] = ()
) -> list[Identity]:
    """Assign tracklets to a fixed roster of identities (module docstring); unlinked tracklets are not players."""
    return RosterBuilder(prm, rallies).run(tracklets)


# --------------------------------------------------------------------------------------------------------- teams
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


def _side_series(idn: Identity) -> dict[int, str]:
    return {f: _side(xy[1]) for tr in idn.tracklets for f, xy in zip(tr.frames, tr.xy, strict=True)}


def _pairs_by_cooccurrence(idents: list[Identity]) -> list[list[Identity]]:
    """Partners = the pairing whose members share a side of the net most often (no reference frame found)."""
    sides = {idn.idx: _side_series(idn) for idn in idents}

    def together(a: Identity, b: Identity) -> float:
        common = sides[a.idx].keys() & sides[b.idx].keys()
        return sum(sides[a.idx][f] == sides[b.idx][f] for f in common) / len(common) if common else 0.5

    if len(idents) < 4:
        best = max(combinations(idents, 2), key=lambda p: together(*p)) if len(idents) >= 2 else ()
        pairs = [list(best)] if best else []
        pairs += [[i] for i in idents if i not in best]
        return pairs
    a = idents[0]
    options = []
    for b in idents[1:]:
        rest = [i for i in idents if i not in (a, b)]
        options.append((together(a, b) + together(*rest), [[a, b], rest]))
    return max(options, key=lambda o: o[0])[1]


def _first_side(group: list[Identity]) -> str:
    first = min((tr.start_t, tr.xy[0][1]) for idn in group for tr in idn.tracklets[:1])
    return _side(first[1])


def assign_teams(idents: list[Identity], per_side: int, frames: Sequence[int], ref_frames: Sequence[int] = ()) -> None:
    """Name identities A1/A2/B1/B2 (singles A1/B1); convention in the module docstring."""
    if not idents:
        return
    ref = reference_frame(idents, per_side, list(ref_frames)) if ref_frames else None
    if ref is None:
        ref = reference_frame(idents, per_side, frames)
    if ref is not None:
        pos = _positions_at(idents, ref)
        near = [idn for idn in idents if _side(pos[idn.idx][1]) == "near"]
        far = [idn for idn in idents if _side(pos[idn.idx][1]) == "far"]
    else:  # never all present together: pair by co-occurrence, team A = the pair first seen on the near side
        pos = {idn.idx: idn.tracklets[0].xy[0] for idn in idents}
        groups = [g[:per_side] for g in _pairs_by_cooccurrence(idents)] if per_side > 1 else [[i] for i in idents]
        groups.sort(key=lambda g: (_first_side(g) != "near", min(tr.start_t for i in g for tr in i.tracklets[:1])))
        near, far = groups[0], [i for g in groups[1:] for i in g][:per_side]
    near = sorted(near, key=lambda i: -pos[i.idx][0])  # right court of the near team = +X
    far = sorted(far, key=lambda i: pos[i.idx][0])  # right court of the far team = -X
    for team, members in (("A", near), ("B", far)):
        for k, idn in enumerate(members[:per_side]):
            idn.team = team
            idn.player_id = f"{team}{k + 1}"
