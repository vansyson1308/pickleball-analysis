"""Stage 2 of player tracking: a fixed roster of identities (2 per side, 1 in singles) built from tracklets (SPEC §5.4).

Tracklets are linked to identities in time order by motion continuity and appearance (Hungarian over tracklets that
start together). Identity follows the person, not the court half. Rules:
- after a gap > `link_short_gap_s` only tracklets inside the playing area and the lines (court + `evidence_lines_*`
  margins, best window) link (bystanders by the posts or behind a baseline look alike);
- after a gap >= `link_long_gap_s` appearance is required on both sides; without it a same-side link is kept but
  reported (`Identity.warnings` -> metrics.json `tracking.warnings`, "identity not verified");
- crossing the net between tracklets (ends change only between games) needs a gap long enough to walk round a post
  (>= `link_side_change_gap_s`) and a close appearance match, or a handover between overlapping tracklets;
- a long tracklet blocked by a short fragment just linked to an identity preempts it (the fragment is unlinked and
  any tail it trimmed is restored).
New identities are created by evidence of play, not first come: a tracklet must rank among the free slots of its side
against the concurrent candidates starting within `roster_defer_s` (inside the lines, motion, overlap with rallies,
duration). A slot is held while its identity is present: `slot_hold_s` after it was last seen inside the playing area
(hidden), `slot_exit_hold_s` after it was last seen outside (walked off). A rejected eligible tracklet starts a
pending person who takes part in linking and gets an identity if a slot on his side frees up while he is there (a
warm-up coach who leaves). Rally
overlap and the zone behind the baselines count as evidence only for a person who moves (or stands in the court).
Afterwards an identity's leading episode with weak evidence that is separated from the rest by a gap is unlinked (a
coach on court before warm-up), identities without evidence of play are dissolved and the roster rebuilt, and if more
identities than slots remain, the weakest of those that crowd a side (else the weakest) are dropped. Tracklets never
linked (referee, spectators, adjacent courts, false positives) never get a player_id.

Teams: partners = the pair on the same side at the reference frame (first rally start with all players present,
else the first such frame, else the pairing that shares a side most often). Team A = the pair on the near end there;
A1/B1 = the player in the right-hand court from that team's view facing the net (near: larger X, far: smaller X).
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import combinations

import numpy as np
from scipy.optimize import linear_sum_assignment

from ..config import Config
from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M, in_court_mask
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
    gallery_max: int = 20
    _trims: list[tuple[Tracklet, Tracklet] | None] = field(default_factory=list)  # per add: (trimmed, its tail)
    _cache: tuple | None = None  # (overall appearance, sqrt of the gallery matrix); None = stale
    play_cache: tuple[int, float] = (0, 0.0)  # (tracklets scored, best evidence of play) while pending
    released: bool = False  # gave up its slot after it stopped playing (until it gets a new tracklet)

    def changed(self) -> None:
        """Call after the tracklet list (or a tracklet's samples) changed: drops the cached appearance/gallery."""
        self._cache = None

    def add(self, tr: Tracklet, unverified: bool = False) -> None:
        self._cache = None
        self.released = False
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
        self._cache = None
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

    def _appearance_cache(self) -> tuple:
        if self._cache is None:
            sums = [tr.app_sum for tr in self.tracklets if tr.app_sum is not None]
            n = sum(tr.app_n for tr in self.tracklets)
            overall = np.sum(sums, axis=0) / n if sums and n else None
            gallery = []
            for tr in reversed(self.tracklets):  # the means of the most recent `gallery_max` tracklets
                if len(gallery) >= self.gallery_max:
                    break
                if tr.app_n >= self.gallery_min and tr.app_sum is not None:
                    gallery.append(tr.app_sum / tr.app_n)
            if overall is not None:
                gallery.append(overall)
            g = np.sqrt(np.maximum(np.vstack(gallery), 0.0)) if gallery else None
            self._cache = (overall, g)
        return self._cache

    @property
    def appearance(self) -> np.ndarray | None:
        return self._appearance_cache()[0]

    def appearance_distance(self, desc: np.ndarray) -> float | None:
        """Nearest-neighbour Hellinger distance to the identity's gallery (overall mean + the means of its most recent
        `gallery_max` tracklets with >= `gallery_min` descriptors): front/back views and lighting changes each get an
        entry. Cached until the identity changes, so the cost does not grow with the session length."""
        g = self._appearance_cache()[1]
        if g is None:
            return None
        bc = g @ np.sqrt(np.maximum(np.asarray(desc, dtype=float), 0.0))
        return float(np.sqrt(max(0.0, 1.0 - float(np.max(bc)))))

    def _at(self, t: float) -> Tracklet | None:
        """The last tracklet starting at or before t (tracklets are in time order; searched from the end)."""
        for tr in reversed(self.tracklets):
            if tr.start_t <= t:
                return tr
        return None

    def position_at(self, t: float) -> tuple[float, float]:
        """Last known position at or before t (or the first known one)."""
        tr = self._at(t)
        if tr is None:
            return self.tracklets[0].xy[0]
        k = int(np.searchsorted(tr.times, t, side="right")) - 1
        return tr.xy[max(0, min(k, len(tr) - 1))]

    def present_side(self, t: float, hold_s: float, exit_hold_s: float, side_m: float, back_m: float) -> str | None:
        """Side of the net on which the identity holds a slot at t, else None. The slot is held `hold_s` after the
        identity was last seen inside the playing area (hidden, out of the image), but only `exit_hold_s` after it
        was last seen outside it (walked off: a warm-up coach leaving)."""
        tr = self._at(t)
        if tr is None:
            return None
        if self.released:  # stopped playing and gave up the slot (`RosterBuilder._release_idle`)
            return None
        if t > tr.end_t:
            left = not bool(in_play_area(np.asarray([tr.xy[-1]], dtype=float), side_m, back_m)[0])
            if t > tr.end_t + (exit_hold_s if left else hold_s):
                return None
        return _side(self.position_at(t)[1])


@dataclass
class LinkParams:
    max_speed: float
    max_accel: float
    gate_noise: float
    gate_k: float
    sigma_k: float
    walk_speed: float
    extrapolate_s: float
    max_cost: float
    short_gap_s: float
    long_gap_s: float
    side_change_gap_s: float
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
    lines_back_m: float
    court_tol: float
    near_decay: float
    select_bin_s: float
    duration_ref_s: float
    motion_ref_m: float
    evidence_min: float
    static_motion: float
    revalidate_gap_s: float
    revalidate_margin: float
    identity_min_play: float
    validate_rounds: int
    rank_cut_frac: float
    slot_hold_s: float
    slot_exit_hold_s: float
    slot_idle_s: float
    takeover_dist: float
    takeover_min_overlap_s: float
    takeover_offset_ratio: float
    gallery_max: int
    gap_weight: float
    per_side: int
    n_ids: int

    @classmethod
    def from_config(cls, cfg: Config, mode: str) -> LinkParams:
        pc = cfg.players
        per_side = int(pc.per_side_singles if mode == "singles" else pc.per_side_doubles)
        return cls(
            max_speed=float(pc.max_speed_mps),
            max_accel=float(pc.link_max_accel_mps2),
            gate_noise=float(pc.gate_noise_m),
            gate_k=float(pc.gate_sigma_k),
            sigma_k=float(pc.link_sigma_k),
            walk_speed=float(pc.link_walk_speed_mps),
            extrapolate_s=float(pc.link_extrapolate_s),
            max_cost=float(pc.link_max_cost),
            short_gap_s=float(pc.link_short_gap_s),
            long_gap_s=float(pc.link_long_gap_s),
            side_change_gap_s=float(pc.link_side_change_gap_s),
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
            lines_back_m=float(pc.evidence_lines_back_m),
            court_tol=float(pc.evidence_court_tol_m),
            near_decay=float(pc.evidence_near_decay_m),
            select_bin_s=float(pc.select_bin_s),
            duration_ref_s=float(pc.evidence_duration_ref_s),
            motion_ref_m=float(pc.evidence_motion_ref_m),
            evidence_min=float(pc.evidence_min),
            static_motion=float(pc.evidence_static_motion),
            revalidate_gap_s=float(pc.revalidate_gap_s),
            revalidate_margin=float(pc.revalidate_margin),
            identity_min_play=float(pc.identity_min_play),
            validate_rounds=int(pc.identity_validate_rounds),
            rank_cut_frac=float(pc.rank_cut_frac),
            slot_hold_s=float(pc.slot_hold_s),
            slot_exit_hold_s=float(pc.slot_exit_hold_s),
            slot_idle_s=float(pc.slot_idle_s),
            takeover_dist=float(pc.takeover_dist_m),
            takeover_min_overlap_s=float(pc.takeover_min_overlap_s),
            takeover_offset_ratio=float(pc.takeover_offset_ratio),
            gallery_max=int(pc.gallery_max_entries),
            gap_weight=float(pc.link_gap_weight),
            per_side=per_side,
            n_ids=2 * per_side,
        )


# ------------------------------------------------------------------------------------------------ tracklet features
def _window(tr: Tracklet, prm: LinkParams) -> slice:
    """The tracklet's `inside_window_s` window with the largest fraction inside the playing area (the earliest one
    on ties): a player who waits beside the court and then walks in, or walks round the post at an end change, is
    judged on the part where he plays."""
    t = np.asarray(tr.times)
    inside = in_play_area(np.asarray(tr.xy, dtype=float), prm.play_side_m, prm.play_back_m).astype(float)
    c = np.r_[0.0, np.cumsum(inside)]
    ends = np.searchsorted(t, t + prm.inside_window_s, side="right")
    starts = np.flatnonzero((t + prm.inside_window_s <= t[-1]) | (np.arange(len(t)) == 0))
    frac = (c[ends[starts]] - c[starts]) / (ends[starts] - starts)
    i = int(starts[int(np.argmax(frac))])
    return slice(i, int(ends[i]))


def inside_frac(tr: Tracklet, prm: LinkParams) -> float:
    """Fraction of the tracklet's best `inside_window_s` window (`_window`) inside the playing area."""
    xy = np.asarray(tr.xy, dtype=float)[_window(tr, prm)]
    return float(np.mean(in_play_area(xy, prm.play_side_m, prm.play_back_m)))


def _motion(tr: Tracklet, win: slice, prm: LinkParams, xy: np.ndarray) -> float:
    """Positional spread beyond what the foot-point pixel noise alone produces / `evidence_motion_ref_m` (capped at 1).
    Only the pixel part of the covariance is subtracted: the cut-ray term of a cut box is a bias along its ray, not
    frame-to-frame jitter, and subtracting it would make every mostly-cut near player look static."""
    if len(xy) < 2 or prm.motion_ref_m <= 0:
        return 0.0
    var = float(np.var(xy[:, 0]) + np.var(xy[:, 1]))
    px = [cp if cp is not None else c for cp, c in zip(tr.covpx[win], tr.cov[win], strict=True)]
    noise = float(np.mean([np.trace(c) for c in px]))
    return min(1.0, float(np.sqrt(max(var - noise, 0.0))) / prm.motion_ref_m)


def _near_weight(xy: np.ndarray, prm: LinkParams) -> np.ndarray:
    """Per sample: 1 inside the court (+ `evidence_court_tol_m`), fading linearly to 0 at `evidence_near_decay_m`
    behind a baseline (x within the sidelines + `evidence_lines_side_m`), 0 anywhere else."""
    x, y = xy[:, 0], xy[:, 1]
    behind = np.maximum(-y, y - COURT_LENGTH_M) - prm.court_tol
    in_x = (x >= -prm.lines_side_m) & (x <= COURT_WIDTH_M + prm.lines_side_m)
    w = np.clip(1.0 - np.maximum(behind, 0.0) / max(prm.near_decay, 1e-6), 0.0, 1.0) * in_x
    inc = in_court_mask(xy, prm.court_tol, prm.court_tol)
    return np.where(inc, 1.0, w)


def _window_parts(tr: Tracklet, win: slice, prm: LinkParams, rallies: Sequence[tuple[float, float]]) -> dict:
    xy = np.asarray(tr.xy, dtype=float)[win]
    inc = in_court_mask(xy, prm.court_tol, prm.court_tol)
    court = float(np.mean(inc))
    motion = _motion(tr, win, prm, xy[inc]) * court if inc.sum() >= 2 else 0.0
    t = np.asarray(tr.times)[win]
    in_rally = np.zeros(len(t), dtype=bool)
    for a, b in rallies:
        in_rally |= (t >= a) & (t <= b)
    # second tier (`near`): playing from just behind a baseline (a drive drill, deep returns). Each sample weighs 1 in
    # the court and fades linearly to 0 at `evidence_near_decay_m` behind a baseline (between the sideline
    # extensions + `evidence_lines_side_m`; beside the sidelines it weighs 0: that is where coaches stand and walk);
    # mean weight + weighted rally time, times how active the person is there. Only decides when nobody with court
    # evidence competes for the slot (`RosterBuilder._invalid`).
    w = _near_weight(xy, prm)
    used = w > 0
    m_all = _motion(tr, win, prm, xy[used]) if used.sum() >= 2 else 0.0
    active = min(1.0, m_all / prm.static_motion) if prm.static_motion > 0 else 1.0
    near = (float(np.mean(w)) + float(np.mean(w * in_rally))) * active
    return {"court": court, "motion": motion, "rally": float(np.mean(in_rally & inc)), "near": near}


def _windows(tr: Tracklet, prm: LinkParams) -> list[slice]:
    """The best-inside window (`_window`) and consecutive `inside_window_s` windows covering the whole tracklet."""
    t = np.asarray(tr.times)
    out = [_window(tr, prm)]
    if prm.inside_window_s <= 0:
        return out
    edges = np.searchsorted(t, np.arange(t[0], t[-1] + prm.inside_window_s, prm.inside_window_s), side="left")
    out += [slice(int(a), int(b)) for a, b in zip(edges[:-1], edges[1:], strict=True) if b - a >= 2]
    return out


def evidence_parts(tr: Tracklet, prm: LinkParams, rallies: Sequence[tuple[float, float]] = ()) -> dict[str, float]:
    """Evidence of play of a tracklet, each part in [0, 1], from its window of `inside_window_s` with the most play
    evidence (court + motion + rally; `_windows`): a player who stands still a while is judged where he plays.

    Everything is about time inside the court proper (the lines + `evidence_court_tol_m` for foot-point noise): the
    margins of the playing area and the zone behind the baselines are where coaches, ball-pickers and the next game
    stand and walk, so they earn nothing. `court` = fraction of the window inside the court; `motion` = positional
    spread inside the court beyond the foot-point noise / `evidence_motion_ref_m` (capped) x `court`; `rally` =
    fraction of the window inside the court during rallies; `duration` = whole tracklet duration /
    `evidence_duration_ref_s` (capped)."""
    best = max((_window_parts(tr, w, prm, rallies) for w in _windows(tr, prm)), key=lambda p: sum(p.values()))
    dur = min(tr.duration, prm.duration_ref_s) / prm.duration_ref_s if prm.duration_ref_s > 0 else 1.0
    return {**best, "duration": dur}


def lines_ungated(tr: Tracklet, prm: LinkParams) -> float:
    """Best-window fraction inside the lines incl. the zone behind the baselines, whether or not the person moves (a
    server waiting to serve): for judging an episode already linked to a player, not for making one."""
    xy = np.asarray(tr.xy, dtype=float)
    return max(float(np.mean(in_court_mask(xy[w], prm.lines_side_m, prm.lines_back_m))) for w in _windows(tr, prm))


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


def _speed(tr: Tracklet, k: int, prm: LinkParams, before: bool) -> float:
    """Mean speed over `link_probe_s` ending (before=True) or starting at sample k (displacement / time)."""
    t0 = tr.times[k]
    if before:
        j = int(np.searchsorted(tr.times, t0 - prm.probe_s, side="left"))
        a, b = j, k
    else:
        j = int(np.searchsorted(tr.times, t0 + prm.probe_s, side="right")) - 1
        a, b = k, j
    if b <= a or tr.times[b] - tr.times[a] <= 0:
        return 0.0
    return float(np.hypot(*(np.asarray(tr.xy[b]) - np.asarray(tr.xy[a])))) / (tr.times[b] - tr.times[a])


def _motion_cost(ident: Identity, tr: Tracklet, prm: LinkParams, ref) -> tuple[float, int]:
    """Best normalised distance over the tracklet's first `link_probe_s` (at least half of those samples must be
    reachable at the speed the person had before/after the gap + `link_max_accel_mps2`: one bad foot point at a start
    does not break a link) and the index of that sample; BIG if physically unreachable."""
    k_ref, end_t, end_xy, end_s = ref
    sig_last = ident.last.sigma(k_ref)
    # how fast the person can have moved through the gap: as fast as he moved before or after it, plus what he can
    # gain by accelerating (`link_max_accel_mps2`), never more than `max_speed_mps` (someone who walks off and someone
    # who walks on 2.5 m away are not one person sprinting through a 0.5 s gap)
    v0 = max(_speed(ident.last, k_ref, prm, before=True), _speed(tr, 0, prm, before=False))
    best, best_k = BIG, 0
    n = reachable = 0
    for k in range(len(tr)):
        if k and tr.times[k] - tr.start_t > prm.probe_s:
            break
        n += 1
        gap = max(tr.times[k] - end_t, 1e-3)
        z = np.asarray(tr.xy[k])
        sig = max(tr.sigma(k), sig_last)
        reach = min(v0 * gap + 0.5 * prm.max_accel * gap * gap, prm.max_speed * gap)
        if float(np.hypot(*(z - end_xy))) > reach + prm.gate_noise + prm.gate_k * sig:
            continue
        reachable += 1
        p_hat = end_s[:2] + end_s[2:] * min(gap, prm.extrapolate_s)
        c = float(np.hypot(*(z - p_hat))) / (prm.gate_noise + prm.sigma_k * sig + prm.walk_speed * gap)
        if c < best:
            best, best_k = c, k
    if 2 * reachable < n:  # one bad foot point may be skipped, the tracklet's actual start may not
        return BIG, 0
    return best, best_k


def link_cost(ident: Identity, tr: Tracklet, prm: LinkParams, inside: float) -> float:
    """Cost of continuing `ident` with tracklet `tr` (BIG = not allowed); rules in the module docstring."""
    ref = _reference(ident, tr, prm)
    if ref is None:
        return BIG
    if not _overlap_agreement(ident.last, tr, prm)[1]:
        return BIG  # it overlaps the identity's tail somewhere else: two people in view at once, not a continuation
    best, best_k = _motion_cost(ident, tr, prm, ref)
    if best >= BIG:
        return BIG
    gap = tr.start_t - ref[1]
    same_side = _side(ref[2][1]) == _side(tr.xy[best_k][1])
    long_gap = gap >= prm.long_gap_s
    app = None if tr.appearance is None else ident.appearance_distance(tr.appearance)
    # the motion term is normalised by the distance reachable in the gap, so on its own an identity that left long ago
    # is as cheap as the person who was just here: a longer gap costs more (capped at `link_long_gap_s`)
    cost = best + prm.gap_weight * min(gap / prm.long_gap_s, 1.0) if prm.long_gap_s > 0 else best
    if (
        not same_side
        and not _handover(ident.last, tr, prm)
        and (
            gap < max(prm.side_change_gap_s, _round_post_m(ref[2], tr.xy[best_k], prm) / prm.walk_speed)
            or app is None
            or tr.app_n < prm.gallery_min
        )
    ):
        # ends change only between games: across the net only after a gap long enough to walk round the nearer post
        # (at least `link_side_change_gap_s`) and with clear appearance evidence (`link_side_change_app_max`)
        return BIG
    if app is not None:
        soft = same_side and not long_gap and inside >= prm.create_inside_frac and tr.duration >= prm.create_min_s
        limit = prm.side_change_app_max if not same_side else (prm.app_soft_max if soft else prm.app_max)
        if app > limit:
            return BIG
        cost += prm.app_weight * app / prm.app_max
    elif ident.appearance is not None:
        cost += prm.app_weight * prm.app_missing  # no evidence: never cheaper than a plausible appearance match
    if gap > prm.short_gap_s and inside < prm.create_inside_frac:
        return BIG  # long gap: only a tracklet inside the playing area / lines (dark-clothed bystanders look alike)
    return cost if cost <= prm.max_cost else BIG


def _overlap_agreement(last: Tracklet, tr: Tracklet, prm: LinkParams) -> tuple[int, bool]:
    """(n, agree): on the stretch where `tr` overlaps `last` (samples of `last` from `tr`'s start on), how many samples
    of `last` were compared (a sample of `tr` within `link_probe_s`) and whether they lie within the tracklets' own
    noise (`gate_noise_m` + `link_sigma_k` x combined sigma) on >= `duplicate_quantile` of them, i.e. both followed
    one person. (0, True) when they do not overlap."""
    if not tr.start_t < last.end_t:
        return 0, True
    k0 = int(np.searchsorted(last.times, tr.start_t, side="left"))
    tb = np.asarray(tr.times)
    ok = n = 0
    for j in range(k0, len(last)):
        i = int(np.clip(np.searchsorted(tb, last.times[j]), 1, len(tb) - 1)) if len(tb) > 1 else 0
        if len(tb) > 1 and abs(tb[i - 1] - last.times[j]) < abs(tb[i] - last.times[j]):
            i -= 1
        if abs(tb[i] - last.times[j]) > prm.probe_s:
            continue
        n += 1
        d = float(np.hypot(*(np.asarray(tr.xy[i]) - np.asarray(last.xy[j]))))
        ok += d <= prm.gate_noise + prm.sigma_k * float(np.sqrt(np.trace(tr.cov[i]) + np.trace(last.cov[j])))
    return n, ok >= prm.duplicate_q * max(len(last) - k0, 1)


def _round_post_m(a, b, prm: LinkParams) -> float:
    """Shortest walk from `a` to `b` on the other side of the net round a post (posts `play_area_side_m` outside the
    sidelines)."""
    best = np.inf
    for px in (-prm.play_side_m, COURT_WIDTH_M + prm.play_side_m):
        post = np.array([px, NET_Y_M])
        best = min(best, float(np.hypot(*(np.asarray(a) - post)) + np.hypot(*(np.asarray(b) - post))))
    return best


def _handover(last: Tracklet, tr: Tracklet, prm: LinkParams) -> bool:
    """`tr` takes over from `last` while both follow the same person (`_overlap_agreement` on >= 2 samples). A walk
    round the post split between two tracklets at the net crosses it this way; someone who appears after the player
    was lost never does."""
    n, agree = _overlap_agreement(last, tr, prm)
    return tr.start_t < last.end_t and n >= 2 and agree


def unverified(ident: Identity, tr: Tracklet, prm: LinkParams) -> bool:
    """A link after a long gap made without appearance on one side (kept, but reported)."""
    gap = tr.start_t - ident.last.end_t
    return gap >= prm.long_gap_s and (tr.appearance is None or ident.appearance is None)


def _is_duplicate(tr: Tracklet, idents: list[Identity], prm: LinkParams) -> bool:
    """`tr` stays on top of an identity (`duplicate_quantile` of common frames within `duplicate_dist_m`)."""
    fr = np.asarray(tr.frames)
    xy = np.asarray(tr.xy)
    for ident in idents:
        for other in reversed(ident.tracklets):  # time-ordered: stop at the first one that ended before tr
            if other.end_t < tr.start_t:
                break
            if other.start_t > tr.end_t:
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
    starts: list[float] = field(default_factory=list)
    linkable: dict[int, float] = field(default_factory=dict)  # `inside` for linking (see `_build`)

    def __post_init__(self) -> None:
        self.starts = [tr.start_t for tr in self.items]
        self.linkable = self.linkable or dict(self.inside)

    def ev(self, tid: int) -> float:
        """Evidence of play in the court (court + motion + rally + duration; the `near` tier is separate)."""
        p = self.parts.get(tid)
        return float(sum(v for k, v in p.items() if k != "near")) if p else 0.0

    def near(self, tid: int) -> float:
        p = self.parts.get(tid)
        return float(p.get("near", 0.0)) if p else 0.0


class RosterBuilder:
    def __init__(self, prm: LinkParams, rallies: Sequence[tuple[float, float]] = ()) -> None:
        self.prm = prm
        self.rallies = list(rallies)
        self.idents: list[Identity] = []
        # people without a slot yet: chains started by an eligible tracklet rejected for lack of a free slot; they take
        # part in linking (their own continuations join them, not an identity that left) and get a slot if one frees
        self.pending: list[Identity] = []
        self._splits: list[tuple[Tracklet, Tracklet]] = []  # (head, tail) made by `_takeover`, undone per round
        self._next_tid = 0  # tids for split tails (reset every validation round)
        self.session_s = 0.0

    # -------------------------------------------------------------- main loop
    def run(self, tracklets: list[Tracklet]) -> list[Identity]:
        """Link, then re-validate: identities without evidence of play are dissolved and the roster is rebuilt
        without their tracklets (their slots go to the players), at most `validate_rounds` times. Finally at most
        `n_ids` identities are kept (`_select`)."""
        prm = self.prm
        items = sorted((tr for tr in tracklets if len(tr) >= prm.min_obs), key=lambda tr: (tr.start_t, tr.tid))
        self.session_s = (max(tr.end_t for tr in items) - items[0].start_t) if items else 0.0
        first_tid = max((tr.tid for tr in items), default=0) + 1
        excluded: set[int] = set()
        bad_tids: set[int] = set()
        for _ in range(prm.validate_rounds + 1):
            for idn in self.idents:  # undo the previous round (restores trimmed tails and split tracklets)
                idn.unlink_all()
            source = {tail.tid: head.tid for head, tail in self._splits}  # a split tail stands for its tracklet
            for head, tail in reversed(self._splits):
                head.restore(tail)
            self.idents, self._splits, self._next_tid = [], [], first_tid
            if bad_tids:
                excluded.update(source.get(tid, tid) for tid in bad_tids)
            pool = self._build(items, excluded)
            bad = [idn for idn in self.idents if self._invalid(idn, pool)]
            if not bad:
                break
            bad_tids = {tr.tid for idn in bad for tr in idn.tracklets}
        self.idents = [idn for idn in self.idents if not self._invalid(idn, pool)]
        self._select()
        for k, idn in enumerate(self.idents):
            idn.idx = k
        return self.idents

    def _build(self, items: list[Tracklet], excluded: set[int]) -> _Pool:
        prm = self.prm
        use = [tr for tr in items if tr.tid not in excluded]
        inside = {tr.tid: inside_frac(tr, prm) for tr in use}
        pool = _Pool(
            use,
            inside,
            {tr.tid: evidence_parts(tr, prm, self.rallies) for tr in use},
            # for linking after a gap: inside the playing area AND the lines (court + `evidence_lines_*` margins);
            # spectators a few metres behind a baseline are inside the candidate area but never continue a player
            linkable={tr.tid: min(inside[tr.tid], lines_ungated(tr, prm)) for tr in use},
        )
        self.pending = []
        i = 0
        while i < len(use):
            j = i
            while j < len(use) and use[j].start_t <= use[i].start_t + prm.batch_s:
                j += 1
            batch = use[i:j]
            self._reconsider(use[i].start_t, pool)
            assigned = self._link_batch(batch, pool) if self.idents or self.pending else set()
            self._create(batch, assigned, pool, j)
            self._takeover(use[i].start_t, pool)  # after linking: an identity's own continuation comes first
            pool.decided.update(tr.tid for tr in batch)
            i = j
        self._takeover(float("inf"), pool)
        self._reconsider(float("inf"), pool)  # promotes what it can, forgets (and unlinks) the rest
        self._revalidate(pool)
        return pool

    # -------------------------------------------------------------- slots
    def _person(self, tr: Tracklet) -> Identity:
        idn = Identity(len(self.idents), self.prm.gallery_min, gallery_max=self.prm.gallery_max)
        idn.add(tr)
        return idn

    def _takeover(self, t_now: float, pool: _Pool) -> None:
        """The same person tracked twice: an identity whose tracklet ended before `t_now` without a continuation (run
        after linking, so its own continuation always comes first), while a pending person's current tracklet ran
        alongside it — within `takeover_dist_m` on `duplicate_quantile` of at least `takeover_min_overlap_s` of
        common frames, and at the end — is continued by the rest of that tracklet (split off; the appearance must
        agree when both have one). Someone who was merely near the player at the end (a bystander he ran past) never
        ran alongside him."""
        prm = self.prm
        for idn in self.idents:
            end = idn.last
            # only once the player's own continuation had its chance (`link_long_gap_s`); the split point is where
            # he ended, so waiting loses nothing
            if end.end_t + prm.long_gap_s >= t_now:
                continue
            best = None
            for p in self.pending:
                tr = next((o for o in reversed(p.tracklets) if o.start_t < end.end_t), None)
                if tr is None:
                    continue
                k = int(np.searchsorted(tr.times, end.end_t, side="right"))
                if not (tr.start_t < end.end_t and len(tr) - k >= prm.min_obs and k > 0):
                    continue
                if not self._alongside(tr, end):
                    continue
                d = float(np.hypot(*(np.asarray(tr.xy[k]) - np.asarray(end.xy[-1]))))
                a, b = tr.appearance, idn.appearance
                if d > prm.takeover_dist or (a is not None and b is not None and hellinger(a, b) > prm.app_max):
                    continue
                if best is None or d < best[0]:
                    best = (d, p, tr, k)
            if best is None:
                continue
            _, p, tr, k = best
            tail = tr.split_at(k, self._next_tid)
            self._next_tid += 1
            p.changed()
            self._splits.append((tr, tail))
            pool.inside[tail.tid] = inside_frac(tail, prm)
            pool.parts[tail.tid] = evidence_parts(tail, prm, self.rallies)
            pool.linkable[tail.tid] = min(pool.inside[tail.tid], lines_ungated(tail, prm))
            self._add(idn, tail)

    def _alongside(self, a: Tracklet, b: Tracklet) -> bool:
        """`a` followed the same person as `b` right before `b` ended: over the last `takeover_min_overlap_s` of `b`,
        every sample of `b` has a sample of `a` within `link_probe_s` (two copies of one person often take his
        detection in turns, so they rarely share a frame) and they agree within their own noise (`gate_noise_m` +
        `link_sigma_k` x the combined foot-point sigma) for >= `duplicate_quantile` of `b`'s samples. A bystander the
        player ran up to does not (the player is hidden before his box meets the bystander's)."""
        prm = self.prm
        t0 = b.end_t - prm.takeover_min_overlap_s
        kb = int(np.searchsorted(b.times, t0, side="left"))
        if b.start_t > t0 or len(b) - kb < 2:
            return False
        ta = np.asarray(a.times)
        ok, offsets = 0, []
        for j in range(kb, len(b)):
            i = int(np.clip(np.searchsorted(ta, b.times[j]), 1, len(ta) - 1))
            i = i if abs(ta[i] - b.times[j]) < abs(ta[i - 1] - b.times[j]) else i - 1
            if abs(ta[i] - b.times[j]) > prm.probe_s:
                continue
            dv = np.asarray(a.xy[i], dtype=float) - np.asarray(b.xy[j], dtype=float)
            offsets.append(dv)
            ok += float(np.hypot(*dv)) <= prm.gate_noise + prm.sigma_k * float(
                np.sqrt(np.trace(a.cov[i]) + np.trace(b.cov[j]))
            )
        if ok < prm.duplicate_q * (len(b) - kb) or len(offsets) < 2:
            return False
        # two people standing side by side keep a consistent offset; two copies of one person scatter around each other
        off = np.asarray(offsets)
        spread = float(np.linalg.norm(np.std(off, axis=0)))
        return float(np.linalg.norm(off.mean(axis=0))) <= prm.takeover_offset_ratio * spread

    def _walked_off(self, idn: Identity) -> bool:
        """The identity was last seen outside the playing area (left it, e.g. a coach walking off)."""
        xy = np.asarray([idn.last.xy[-1]], dtype=float)
        return not bool(in_play_area(xy, self.prm.play_side_m, self.prm.play_back_m)[0])

    def _free_slots(self, side: str, t: float) -> int:
        """Slots of `side` not held at t (`Identity.present_side`: a player who walked off, e.g. a warm-up coach,
        frees his slot after `slot_exit_hold_s`, one hidden inside the playing area keeps it `slot_hold_s`; a player
        who comes back re-links to his identity before any creation)."""
        prm = self.prm
        held = (
            idn.present_side(t, prm.slot_hold_s, prm.slot_exit_hold_s, prm.play_side_m, prm.play_back_m)
            for idn in self.idents
        )
        return prm.per_side - sum(s == side for s in held)

    def _reconsider(self, t_now: float, pool: _Pool) -> None:
        """Promote a pending person to an identity (best-ranked first) if he plays (his evidence of play in the court,
        `_play`, reaches `identity_min_play`: a coach pacing beside the court never qualifies) and a slot on his side is
        free now (at `t_now`, or when he was last seen if that is earlier; checked at every batch). A pending person
        not seen for `link_long_gap_s` is forgotten (he left, or reappears as a new candidate), so a pending chain
        only takes continuations after short gaps. Constant work per pending person and batch."""
        self._unrelease(t_now)
        if not self.pending:
            return
        keep = []
        for p in sorted(self.pending, key=lambda p: self._rank_key(p.tracklets[0], pool)):
            t = min(t_now, p.last.end_t)
            plays = self._pending_play(p, pool) >= self.prm.identity_min_play
            if plays and not _is_duplicate(max(p.tracklets, key=lambda tr: tr.duration), self.idents, self.prm):
                side = _side(p.position_at(t)[1])
                free = self._free_slots(side, t) > 0 or self._release_idle(p, side, t)
            else:
                free = False
            if free:
                p.idx = len(self.idents)
                self.idents.append(p)
            elif p.last.end_t + self.prm.long_gap_s >= t_now:
                keep.append(p)
            else:
                p.unlink_all()  # restore any tail it trimmed (tracklets are reused by the next validation round)
        self.pending = keep

    def _last_court_index(self, tr: Tracklet, t0: float, t1: float) -> int | None:
        """Index of the last sample of `tr` in [t0, t1] inside the court proper, or None."""
        prm = self.prm
        lo = int(np.searchsorted(tr.times, t0, side="left"))
        hi = int(np.searchsorted(tr.times, t1, side="right"))
        if hi <= lo:
            return None
        inc = in_court_mask(np.asarray(tr.xy[lo:hi], dtype=float), prm.court_tol, prm.court_tol)
        idx = np.flatnonzero(inc)
        return lo + int(idx[-1]) if len(idx) else None

    def _release_idle(self, p: Identity, side: str, t: float) -> bool:
        """A pending person who plays (and is in the court within the last `slot_idle_s`) waits for a slot on `side`:
        an identity holding a slot there that has not been inside the court for `slot_idle_s` stopped playing (a
        warm-up coach who stays to watch). It gives up the slot (nothing is cut: all its rows stay) and True is
        returned; it takes the slot back as soon as it is in the court again (`_unrelease`, a player back from
        fetching a ball), and `_select` settles who keeps which slot. Bounded work per call (`slot_idle_s` of
        samples per identity on the side)."""
        prm = self.prm
        if self._last_court_index(p.last, t - prm.slot_idle_s, t) is None:
            return False
        for idn in self.idents:
            if (
                idn.released
                or idn.present_side(t, prm.slot_hold_s, prm.slot_exit_hold_s, prm.play_side_m, prm.play_back_m) != side
            ):
                continue
            tr = idn._at(t)
            if tr is None or tr.start_t > t - prm.slot_idle_s:
                continue
            if self._last_court_index(tr, t - prm.slot_idle_s, t) is not None:
                continue  # played in the last `slot_idle_s`
            idn.released = True
            return True
        return False

    def _unrelease(self, t: float) -> None:
        """A released identity seen inside the court again (within the last `slot_idle_s`) holds its slot again."""
        for idn in self.idents:
            if not idn.released:
                continue
            tr = idn._at(t)
            if tr is not None and self._last_court_index(tr, t - self.prm.slot_idle_s, t) is not None:
                idn.released = False

    def _select(self) -> None:
        """Keep at most `n_ids` identities. While there are more: in the earliest `select_bin_s` bin where more than
        `per_side` identities are on one side (crowd), drop the one that plays least in the court proper from that
        bin on (a warm-up coach or a substituted player who left, not the player who plays on); without any crowd,
        drop the one that plays least overall. Identities are never merged: two tracks are two people unless linking
        joined them."""
        prm = self.prm

        def strength(idn: Identity, t0: float) -> int:
            n = 0
            for tr in idn.tracklets:
                if tr.end_t < t0:
                    continue
                k = int(np.searchsorted(tr.times, t0, side="left"))
                n += int(np.sum(in_court_mask(np.asarray(tr.xy[k:], dtype=float), prm.court_tol, prm.court_tol)))
            return n

        while len(self.idents) > prm.n_ids:
            occ: dict[tuple[int, str], list[Identity]] = {}
            for idn in self.idents:
                bins = {
                    (int(t // prm.select_bin_s), _side(y))
                    for tr in idn.tracklets
                    for t, (_, y) in zip(tr.times, tr.xy, strict=True)
                }
                for key in bins:
                    occ.setdefault(key, []).append(idn)
            crowded = sorted(key for key, group in occ.items() if len(group) > prm.per_side)
            if crowded:
                pool, t0 = occ[crowded[0]], crowded[0][0] * prm.select_bin_s
            else:
                pool, t0 = self.idents, -np.inf
            weakest = min(pool, key=lambda i: (strength(i, t0), -i.tracklets[0].start_t))
            weakest.unlink_all()
            self.idents.remove(weakest)

    def _pending_play(self, p: Identity, pool: _Pool) -> float:
        """`_play` of a pending person, updated incrementally (only his new tracklets are scored)."""
        n, best = p.play_cache
        if n > len(p.tracklets):  # tracklets were removed: start over
            n, best = 0, 0.0
        if n < len(p.tracklets):
            best = max(best, self._play_of(p.tracklets[n:], pool))
            p.play_cache = (len(p.tracklets), best)
        return best

    def _invalid(self, idn: Identity, pool: _Pool) -> bool:
        """No player: evidence of play in the court below `identity_min_play`, and either no play close to the court
        either (`near` tier below it: a coach standing beside the court) or someone not placed in the roster, on the
        same side while this identity is there, has evidence of play in the court (he needs the slot). With no such
        competitor, people who play close to the court (a drill from behind the baseline) are the players."""
        prm = self.prm
        if self._play(idn, pool) >= prm.identity_min_play:
            return False
        if max(pool.near(tr.tid) for tr in idn.tracklets) < prm.identity_min_play:
            return True
        placed = {tr.tid for i in self.idents for tr in i.tracklets}
        t0, t1 = idn.tracklets[0].start_t, idn.last.end_t
        side = _side(float(np.median([xy[1] for tr in idn.tracklets for xy in tr.xy])))
        for tr in pool.items:  # sorted by start; O(n) per weak identity (rare)
            if tr.start_t > t1:
                break
            if tr.tid in placed or tr.end_t < t0 or not self._eligible(tr, pool):
                continue
            if _side(tr.xy[len(tr) // 2][1]) == side and self._play_of([tr], pool) >= prm.identity_min_play:
                return True
        return False

    def _play(self, idn: Identity, pool: _Pool) -> float:
        """Evidence of play of an identity: the best (court + motion + rally) over its tracklets. In a session shorter
        than `roster_defer_s` (a clip of a few seconds) nobody can be judged by where he plays: standing in the lines
        or the zone behind a baseline counts as in the court (a server and receiver waiting)."""
        return self._play_of(idn.tracklets, pool)

    def _play_of(self, tracklets: Sequence[Tracklet], pool: _Pool) -> float:
        best = 0.0
        for tr in tracklets:
            p = pool.parts.get(tr.tid)
            if p is not None:
                court = (
                    max(p["court"], lines_ungated(tr, self.prm)) if self.session_s < self.prm.defer_s else p["court"]
                )
                best = max(best, court + p["motion"] + p["rally"])
        return best

    def _add(self, ident: Identity, tr: Tracklet) -> None:
        ident.add(tr, unverified=unverified(ident, tr, self.prm))

    def _link_batch(self, batch: list[Tracklet], pool: _Pool) -> set[int]:
        """Continue identities and pending people with the tracklets of this batch (Hungarian on `link_cost`)."""
        prm = self.prm
        live = self.idents + self.pending
        short = np.array([prm.short_penalty if tr.duration < prm.create_min_s else 0.0 for tr in batch])
        cost = np.array([[link_cost(idn, tr, prm, pool.linkable[tr.tid]) for idn in live] for tr in batch])
        # an identity last seen inside the playing area (tracked now, or hidden there) has priority over pending people
        # (often fragments of the players themselves): a tracklet it can take is not offered to them. Pending people
        # compete only with identities that walked off (a coach who left).
        n_id = len(self.idents)
        last_inside = np.array([not self._walked_off(idn) for idn in self.idents], dtype=bool)
        if len(self.pending) and last_inside.any():
            claimed = (cost[:, :n_id][:, last_inside] < BIG).any(axis=1)
            cost[claimed, n_id:] = BIG
        assigned: set[int] = set()
        ri, ci = linear_sum_assignment(cost + short[:, None])
        for a, b in zip(ri, ci, strict=True):
            if cost[a, b] < BIG:
                self._add(live[b], batch[a])
                assigned.add(a)
        # second chance (longest first): continue an identity just given a tracklet of this window, overlapping it
        # briefly (the overlapped tail is trimmed), or preempt a short fragment
        for k in sorted((k for k in range(len(batch)) if k not in assigned), key=lambda k: -batch[k].duration):
            tr = batch[k]
            if tr.duration < prm.create_min_s:
                continue
            c2 = [link_cost(idn, tr, prm, pool.linkable[tr.tid]) for idn in live]
            if any(c < BIG for c, h in zip(c2[:n_id], last_inside, strict=True) if h):
                c2[n_id:] = [BIG] * len(self.pending)  # same priority as above
            b = int(np.argmin(c2))
            if c2[b] < BIG:
                self._add(live[b], tr)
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
            if link_cost(idn, tr, prm, pool.linkable[tr.tid]) < BIG:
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
        return (
            -round(pool.ev(tr.tid), 6),
            -round(pool.near(tr.tid), 6),
            cut_frac > self.prm.rank_cut_frac,
            -tr.duration,
            tr.tid,
        )

    def _create(self, batch: list[Tracklet], assigned: set[int], pool: _Pool, next_index: int) -> None:
        prm = self.prm
        rest = [batch[k] for k in range(len(batch)) if k not in assigned and self._eligible(batch[k], pool)]
        rejected: set[int] = set()
        for tr in sorted(rest, key=lambda tr: self._rank_key(tr, pool)):
            side = _side(tr.xy[0][1])
            free = self._free_slots(side, tr.start_t)
            if _is_duplicate(tr, self.idents, prm):
                rejected.add(tr.tid)  # a second box on a player: never a slot of its own, but it may carry on
                self.pending.append(self._person(tr))  # for him if his own tracklet breaks off (`_takeover`)
                continue
            if free <= 0 or self._rivals_ahead(tr, pool, side, rejected) >= free:
                rejected.add(tr.tid)  # no free slot now (or better-evidenced concurrent candidates need them) ...
                self.pending.append(self._person(tr))  # ... but one may free up while he is here
                continue
            self.idents.append(self._person(tr))

    def _rivals_ahead(self, tr: Tracklet, pool: _Pool, side: str, rejected: set[int]) -> int:
        """Undecided candidates on the same side that are concurrent with `tr`, start within `roster_defer_s` of it,
        rank higher and cannot continue an existing identity (a later continuation of the same person does not overlap
        it and is no rival either)."""
        key = self._rank_key(tr, pool)
        linked = {t.tid for idn in self.idents for t in idn.tracklets}
        n = 0
        # earlier tracklets were decided (only the current batch, within `link_batch_s`, is not)
        for o in pool.items[bisect_left(pool.starts, tr.start_t - self.prm.batch_s) :]:
            if o.start_t > tr.start_t + self.prm.defer_s:
                break
            if o is tr or o.tid in linked or o.tid in pool.decided or o.tid in rejected:
                continue
            if o.start_t > tr.end_t or o.end_t < tr.start_t or not self._eligible(o, pool):
                continue
            if _side(o.xy[0][1]) != side or self._rank_key(o, pool) >= key:
                continue
            if any(link_cost(idn, o, self.prm, pool.linkable[o.tid]) < BIG for idn in self.idents):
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
                ev_head = max(self._linked_ev(t, pool) for t in head)
                ev_next = pool.ev(rest[0].tid)
                static = max(pool.parts.get(t.tid, {}).get("motion", 0.0) for t in head) < prm.static_motion
                dur_head = head[-1].end_t - head[0].start_t
                weaker = dur_head < prm.defer_s and static and ev_head < ev_next - prm.revalidate_margin
                weak = ev_head < prm.evidence_min or weaker
                if not weak:
                    break
                for trim in reversed(idn._trims[1 : k + 2]):  # the head is unlinked: give back every tail trimmed
                    if trim is not None:  # within it and by the next episode (latest first)
                        trim[0].restore(trim[1])
                idn.tracklets = rest
                idn._trims = idn._trims[k + 1 :]
                idn._trims[0] = None
                idn.changed()
                dropped = {t.tid for t in head} | {rest[0].tid}
                idn.warnings = [w for w in idn.warnings if w["tid"] not in dropped]

    def _linked_ev(self, tr: Tracklet, pool: _Pool) -> float:
        """Evidence of a tracklet already linked to an identity: as `pool.ev`, but standing still in the zone behind
        the baseline counts as in the lines (a server waiting to serve)."""
        parts = pool.parts.get(tr.tid)
        if parts is None:
            return 0.0
        return pool.ev(tr.tid) - parts["court"] + max(parts["court"], lines_ungated(tr, self.prm))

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


def _near_at(idn: Identity, frames: np.ndarray) -> np.ndarray:
    """Per frame: 1 = on the near side, 0 = far, -1 = not present (outside every tracklet span). Vectorised."""
    starts = np.array([tr.frames[0] for tr in idn.tracklets])
    ends = np.array([tr.frames[-1] for tr in idn.tracklets])
    fr = np.concatenate([np.asarray(tr.frames) for tr in idn.tracklets])
    ys = np.concatenate([np.asarray(tr.xy, dtype=float)[:, 1] for tr in idn.tracklets])
    order = np.argsort(fr, kind="stable")
    fr, ys = fr[order], ys[order]
    k = np.searchsorted(starts, frames, side="right") - 1
    present = (k >= 0) & (frames <= ends[np.maximum(k, 0)])
    j = np.clip(np.searchsorted(fr, frames, side="left"), 0, len(fr) - 1)
    return np.where(present, (ys[j] < NET_Y_M).astype(int), -1)


def reference_frame(idents: list[Identity], per_side: int, candidates: Sequence[int]) -> int | None:
    """First frame among `candidates` where every identity is present and the sides split per_side / per_side."""
    frames = np.asarray(list(candidates), dtype=int)
    if not idents or not len(frames):
        return None
    near = np.stack([_near_at(idn, frames) for idn in idents])
    ok = (near >= 0).all(axis=0) & ((near == 1).sum(axis=0) == per_side)
    hit = np.flatnonzero(ok)
    return int(frames[hit[0]]) if len(hit) else None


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
        if _first_side(groups[0]) == "near":
            near, far = groups[0], [i for g in groups[1:] for i in g][:per_side]
        else:  # nobody was ever seen near first: the (only) pair is the far team
            near, far = [], [i for g in groups for i in g][:per_side]
    near = sorted(near, key=lambda i: -pos[i.idx][0])  # right court of the near team = +X
    far = sorted(far, key=lambda i: pos[i.idx][0])  # right court of the far team = -X
    for team, members in (("A", near), ("B", far)):
        for k, idn in enumerate(members[:per_side]):
            idn.team = team
            idn.player_id = f"{team}{k + 1}"
