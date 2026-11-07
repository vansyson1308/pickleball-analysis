"""L1 of player tracking (SPEC §5.4, docs/design/M2_identity.md): short, pure tracklets for every candidate.

Constant-velocity Kalman in world metres per target, Hungarian assignment on the Mahalanobis distance (+ appearance),
gated by `max_speed_mps` and a chi² gate, over candidates in a canonical order (-conf, x, y: box order never matters).
New tracklets are tentative until `tracklet_confirm_hits` detections (false positives never compete with established
tracks). A tracklet ends
- after a coast longer than `l1_max_coast_s` (at least two processed frames, whatever the frame stride);
- at an ambiguity: two confirmed tracklets whose swapped assignment costs less than `l1_ambiguity_chi2` more than the
  chosen one (people crossing / passing without separating appearance) - L2 re-joins the pieces globally;
- where its appearance changes (it switched people): split, no sample dropped.
The only identity decision here is the duplicate merge: a second box near a tracked person never starts a tracklet,
and a coasting tracklet sitting on an updated one is a duplicate and ends. No net, court or role rules.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment

from ..config import Config
from . import kalman as kf
from .appearance import hellinger
from .candidates import Candidate
from .footnoise import FootNoise

BIG = 1e9
_SAMPLE_FIELDS = (
    "frames",
    "times",
    "xy",
    "uv",
    "conf",
    "cov",
    "apps",
    "cuts",
    "widths",
    "depths",
    "rays",
    "covpx",
    "meas",
)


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
    apps: list = field(default_factory=list)  # per-sample appearance descriptor or None
    cuts: list = field(default_factory=list)  # per-sample cut flag (feet below the image)
    widths: list = field(default_factory=list)  # per-sample box width (px)
    depths: list = field(default_factory=list)  # per-sample camera depth of visible feet (NaN otherwise)
    rays: list = field(default_factory=list)  # per-sample CutRay of cut boxes (3-D camera) or None
    covpx: list = field(default_factory=list)  # per-sample pixel-noise part of the covariance (or None)
    meas: list = field(default_factory=list)  # per-sample (jac, half_w, cov_cut) of the candidate (S1 replay)
    app_sum: np.ndarray | None = None
    app_n: int = 0
    n_cut: int = 0
    end_s: np.ndarray | None = None  # filtered state at the last measurement (None once trimmed / split)
    dup_count: int = 0  # consecutive frames spent coasting on top of another (updated) tracklet

    def add(self, frame: int, t: float, c: Candidate, r: np.ndarray) -> None:
        self.frames.append(int(frame))
        self.times.append(float(t))
        self.xy.append((c.x, c.y))
        self.uv.append((c.u, c.v))
        self.conf.append(c.conf)
        self.cov.append(r)
        self.cuts.append(bool(c.cut))
        self.widths.append(c.width)
        self.depths.append(c.depth)
        self.rays.append(c.ray)
        self.covpx.append(c.cov_px)
        self.meas.append((c.jac, c.half_w, c.cov_cut))
        self.apps.append(c.app)
        self.n_cut += int(c.cut)
        self.last_t = float(t)
        self.end_s = self.s.copy()
        if c.app is not None:
            self.app_sum = c.app.copy() if self.app_sum is None else self.app_sum + c.app
            self.app_n += 1

    @property
    def appearance(self) -> np.ndarray | None:
        return None if self.app_sum is None else self.app_sum / self.app_n

    def _recount(self) -> None:
        a = [x for x in self.apps if x is not None]
        self.app_sum = np.sum(a, axis=0) if a else None
        self.app_n = len(a)
        self.n_cut = int(sum(self.cuts))

    def split_at(self, k: int, new_tid: int) -> Tracklet:
        """Keep samples [:k] here, return samples [k:] as a new tracklet."""
        tail = Tracklet(new_tid, self.s, self.p, self.last_t)
        for name in _SAMPLE_FIELDS:
            setattr(tail, name, getattr(self, name)[k:])
            setattr(self, name, getattr(self, name)[:k])
        tail.end_s = self.end_s
        self.end_s = None
        self.last_t = self.times[-1]
        tail._recount()
        self._recount()
        return tail

    def trim_from(self, t: float) -> Tracklet | None:
        """Drop samples at or after t (always keeping the first); returns the removed tail (for `restore`)."""
        k = max(1, int(np.searchsorted(self.times, t, side="left")))
        if k >= len(self.frames):
            return None
        return self.split_at(k, -1)

    def restore(self, tail: Tracklet) -> None:
        """Re-attach a tail removed by `trim_from`."""
        for name in _SAMPLE_FIELDS:
            setattr(self, name, getattr(self, name) + getattr(tail, name))
        self.end_s = tail.end_s
        self.last_t = self.times[-1]
        self._recount()

    @property
    def start_t(self) -> float:
        return self.times[0]

    @property
    def end_t(self) -> float:
        return self.times[-1]

    @property
    def duration(self) -> float:
        return self.times[-1] - self.times[0]

    def sigma(self, k: int) -> float:
        return float(np.sqrt(np.max(np.linalg.eigvalsh(self.cov[k]))))

    def __len__(self) -> int:
        return len(self.frames)


class TrackletBuilder:
    """Online multi-target tracker over all candidates (players, bystanders, false positives alike)."""

    def __init__(self, cfg: Config, noise: FootNoise | None = None) -> None:
        pc = cfg.players
        self.noise = FootNoise.from_config(pc) if noise is None else noise  # S1 measurement model
        self.q = self.noise.q_of(None)  # (per tracklet: `_q`, the q at its filtered speed)
        self.speed_sigma = float(pc.init_speed_sigma_mps)
        self.max_speed = float(pc.max_speed_mps)
        self.gate_noise = float(pc.gate_noise_m)
        self.gate_k = float(pc.gate_sigma_k)
        self.gate_chi2 = float(pc.gate_chi2)
        self.max_coast = float(pc.l1_max_coast_s)
        self.amb_chi2 = float(pc.l1_ambiguity_chi2)
        self.amb_near = float(pc.l1_ambiguity_dist_m)
        self.second_chi2 = float(pc.l1_second_box_chi2)
        self.px_sigma = self.noise.px_sigma if self.noise.fitted else float(pc.meas_sigma_px)
        self.confirm_s = float(pc.l1_confirm_s)
        self.dup_s = float(pc.l1_dup_min_s)
        self.noise_min_s = float(pc.noise_min_track_s)
        self.max_cands = int(pc.max_candidates)
        self.app_w = float(pc.appearance_weight)
        self.confirm_hits = int(pc.tracklet_confirm_hits)
        self.tentative_lost = float(pc.tracklet_tentative_lost_s)
        self.tentative_frames = float(pc.tracklet_tentative_lost_frames)
        self.merge_dist = float(pc.tracklet_merge_dist_m)
        self.merge_frames = int(pc.tracklet_merge_frames)
        self.change_window = int(pc.appearance_change_window)
        self.change_max = float(pc.appearance_change_max)
        self.default_r = np.eye(2) * float(pc.default_meas_sigma_m) ** 2
        self.active: list[Tracklet] = []
        self.done: list[Tracklet] = []
        self.amb: list[Tracklet] = []  # ended at an ambiguity within l1_confirm_s
        self.loose: list[Tracklet] = []  # ambiguity-time boxes (loose detections)
        self._ids = itertools.count()
        self._rcache: dict = {}
        self._last_t: float | None = None
        self._step = 0.0  # time between processed frames (frame stride / fps)

    def _expire(self, t: float) -> None:
        # a tentative tracklet may miss at least one processed frame, whatever the frame stride
        tentative_lost = max(self.tentative_lost, self.tentative_frames * self._step)
        keep = []
        for tr in self.active:
            lost = t - tr.last_t
            if len(tr) < self.confirm_hits and lost > tentative_lost:
                continue  # unconfirmed (false positive / noise): dropped
            (keep if lost <= max(self.max_coast, 2.0 * self._step) else self.done).append(tr)
        self.active = keep

    def _speed(self, tr: Tracklet) -> float | None:
        """A tracklet's filtered (causal) speed; None while it has no speed yet."""
        if len(tr) < self.confirm_hits:
            return None
        return float(np.hypot(tr.s[2], tr.s[3]))

    def _q(self, tr: Tracklet) -> float:
        return self.noise.q_of(self._speed(tr))

    def _r(self, c: Candidate, tr: Tracklet | None) -> np.ndarray:
        """R of candidate c for tracklet tr (None: no tracklet), per pair (S1)."""
        key = (id(c), None if tr is None else id(tr))
        r = self._rcache.get(key)
        if r is None:
            sp, pw = (None, float("nan")) if tr is None else (self._speed(tr), tr.widths[-1])
            r = self._rcache[key] = self.noise.r(c, sp, self.default_r, pw)
        return r

    def _sig_bound(self, c: Candidate, r: np.ndarray) -> float:
        """Largest ground sigma of c over all speeds (and a box-shape change of its whole width): pre-gate."""
        s2 = float(np.max(np.linalg.eigvalsh(r)))
        if not self.noise.fitted or c.jac is None:
            return float(np.sqrt(s2))
        n = self.noise
        f = n.size(c.width)
        ju, jv = float(np.sum(c.jac[:, 0] ** 2)), float(np.sum(c.jac[:, 1] ** 2))
        dw = c.width if np.isfinite(c.width) else 0.0
        su2 = max(max(n.su) ** 2 * f[0], c.half_w**2) + (n.ku * dw) ** 2
        sv2 = max(n.sv) ** 2 * f[1] + (n.kv * dw) ** 2
        extra = 0.0 if c.cov_cut is None else float(np.trace(c.cov_cut))
        return float(np.sqrt(su2 * ju + sv2 * jv + n.floor**2 + extra))

    def _costs(self, t: float, cands: list[Candidate], rs: list[np.ndarray], preds) -> np.ndarray:
        sig = [self._sig_bound(c, r) for c, r in zip(cands, rs, strict=True)]  # per candidate, once
        zs = [np.array([c.x, c.y]) for c in cands]
        cost = np.full((len(self.active), len(cands)), BIG)
        for i, (tr, (sp, pp)) in enumerate(zip(self.active, preds, strict=True)):
            reach = self.max_speed * max(t - tr.last_t, 1e-6) + self.gate_noise
            a = tr.appearance
            for j, c in enumerate(cands):
                if float(np.hypot(*(zs[j] - sp[:2]))) > reach + self.gate_k * sig[j]:
                    continue
                d2 = kf.mahalanobis2(sp, pp, zs[j], self._r(c, tr))
                if not d2 <= self.gate_chi2:
                    continue
                cost[i, j] = d2
                if a is not None and c.app is not None:
                    cost[i, j] += self.app_w * hellinger(a, c.app)
                if len(tr) < self.confirm_hits:
                    cost[i, j] += self.gate_chi2  # established tracklets take precedence
        return cost

    def update(self, frame: int, t: float, cands: list[Candidate]) -> None:
        if self._last_t is not None and t > self._last_t:
            self._step = t - self._last_t if self._step == 0.0 else min(self._step, t - self._last_t)
        self._last_t = t
        self._expire(t)
        cands = [c for c in cands if np.isfinite(c.x) and np.isfinite(c.y)]
        cands = sorted(cands, key=lambda c: (-c.conf, c.x, c.y))[: self.max_cands]
        self._rcache: dict = {}
        rs = [self._r(c, None) for c in cands]  # without a tracklet (start, loose, second box): the mixture
        preds = [kf.predict(tr.s, tr.p, t - tr.last_t, self._q(tr)) for tr in self.active]
        cost = self._costs(t, cands, rs, preds)
        matched: set[int] = set()
        updated: set[int] = set()
        taken_r: dict[int, np.ndarray] = {}
        if cost.size:
            ri, ci = linear_sum_assignment(cost)
            pairs = [(int(i), int(j)) for i, j in zip(ri, ci, strict=True) if cost[i, j] < BIG]
            ended = self._ambiguous(pairs, cost)
            for i, j in pairs:
                if i in ended:
                    continue
                tr = self.active[i]
                sp, pp = preds[i]
                r = self._r(cands[j], tr)  # the pair's own R (speed and box before this update)
                tr.s, tr.p = kf.update(sp, pp, np.array([cands[j].x, cands[j].y]), r)
                tr.add(frame, t, cands[j], r)
                matched.add(j)
                updated.add(id(tr))
                taken_r[j] = r
        if cost.size and ended:
            self.done.extend(self.active[i] for i in sorted(ended))
            self.amb.extend(self.active[i] for i in sorted(ended))
            self.active = [tr for i, tr in enumerate(self.active) if i not in ended]
        self._drop_duplicates(t, updated)
        self.amb = [tr for tr in self.amb if t - tr.last_t <= self.confirm_s]
        taken = [(np.array([cands[j].x, cands[j].y]), taken_r[j], cands[j]) for j in matched]
        for j, c in enumerate(cands):
            if j in matched:
                continue
            if self._ambiguous_box(t, c, rs[j]):  # who this is can only be told afterwards: a loose detection
                lt = Tracklet(next(self._ids), *kf.initial_state(np.array([c.x, c.y]), rs[j], self.speed_sigma), t)
                lt.add(frame, t, c, rs[j])
                self.loose.append(lt)
                continue
            z = np.array([c.x, c.y])
            if not c.can_start or any(self._second_box(z, rs[j], c, zt, rt, ct) for zt, rt, ct in taken):
                continue  # may only continue a tracklet (cut box, no 3-D camera) / second box on a tracked person
            s, p = kf.initial_state(np.array([c.x, c.y]), rs[j], self.speed_sigma)
            tr = Tracklet(next(self._ids), s, p, t)
            tr.add(frame, t, c, rs[j])
            self.active.append(tr)
            taken.append((z, rs[j], c))

    def _second_box(self, z, r, c: Candidate, zt, rt, ct: Candidate) -> bool:
        """A second box of a person taken this frame starts nothing: foot points within `gate_noise_m`, or boxes that
        overlap almost completely (foot pixels and widths within a quarter box width) with foot points within
        `l1_second_box_chi2` (both covariances). People side by side keep apart boxes (F-M2-42)."""
        d = z - zt
        if np.hypot(*d) < self.gate_noise:
            return True
        w = max(min(c.width, ct.width), 1.0)
        tol = 0.25 * w + 3.0 * np.sqrt(2.0) * self.px_sigma  # a quarter box width beyond the pixel noise
        overlap = abs(c.u - ct.u) <= tol and abs(c.v - ct.v) <= tol and abs(c.width - ct.width) <= tol
        return bool(overlap and float(d @ np.linalg.solve(r + rt, d)) <= self.second_chi2)

    def _ambiguous_box(self, t: float, c: Candidate, r: np.ndarray) -> bool:
        """A box that two tracklets ended at an ambiguity (within `l1_confirm_s`) both gate."""
        if len(self.amb) < 2:
            return False
        z = np.array([c.x, c.y])
        n = 0
        for tr in self.amb:
            sp, pp = kf.predict(tr.s, tr.p, t - tr.last_t, self._q(tr))
            n += kf.mahalanobis2(sp, pp, z, r) <= self.gate_chi2
        return n >= 2

    def _ambiguous(self, pairs: list[tuple[int, int]], cost: np.ndarray) -> set[int]:
        """Rows of confirmed tracklets within 2 x `gate_noise_m` of each other whose assignment could be swapped for
        less than `l1_ambiguity_chi2` (cost includes the appearance term, so distinct shirts are not ambiguous)."""
        conf = [(i, j) for i, j in pairs if len(self.active[i]) >= self.confirm_hits]
        out: set[int] = set()
        for (i, j), (k, m) in itertools.combinations(conf, 2):
            if np.hypot(*(self.active[i].s[:2] - self.active[k].s[:2])) > self.amb_near:
                continue  # only people who are actually close (crossing / passing), not noise alone
            swap = cost[i, m] + cost[k, j]
            if swap < BIG and swap - cost[i, j] - cost[k, m] < self.amb_chi2:
                out.update((i, k))
        return out

    def _drop_duplicates(self, t: float, updated: set[int]) -> None:
        """End a coasting tracklet that sits on an updated one (within `tracklet_merge_dist_m` + k sigma) for
        `merge_frames` frames: two tracks, one person (at high foot noise they would otherwise alternate on his box)."""
        upd = [tr for tr in self.active if id(tr) in updated]
        keep = []
        for tr in self.active:
            if id(tr) in updated:
                tr.dup_count = 0
                keep.append(tr)
                continue
            sp, pp = kf.predict(tr.s, tr.p, t - tr.last_t, self._q(tr))
            # noise-aware: within merge distance + k sigma (prediction and the other's last measurement)
            near = any(
                np.hypot(*(sp[:2] - o.s[:2]))
                < self.merge_dist + self.gate_k * float(np.sqrt(0.5 * (np.trace(pp[:2, :2]) + np.trace(o.cov[-1]))))
                for o in upd
            )
            tr.dup_count = tr.dup_count + 1 if near else 0
            if tr.dup_count >= self.merge_frames:
                if len(tr) >= self.confirm_hits:
                    self.done.append(tr)
                continue
            keep.append(tr)
        self.active = keep

    def current(self) -> list[Tracklet]:
        """All tracklets so far (finished and active), without finishing."""
        return self.done + self.active

    def finish(self) -> tuple[list[Tracklet], list[Tracklet]]:
        """(confirmed tracklets, loose detections). Pieces shorter than `l1_confirm_s` (ambiguity fragments, strays)
        are loose detections: they are no L2 nodes; L2 gives them afterwards to the one person who explains them.
        Concurrent confirmed tracklets of one person (box split, restart before expiry) are merged here
        (`same_person`), nowhere else."""
        out = self.done + self.active
        self.done, self.active = [], []
        pieces = []
        for tr in out:
            pieces.extend(split_on_appearance_change(tr, self.change_window, self.change_max, self._ids))
        pieces.sort(key=lambda tr: (tr.start_t, tr.tid))
        conf = [tr for tr in pieces if tr.duration >= self.confirm_s]
        loose = [tr for tr in pieces if tr.duration < self.confirm_s] + self.loose
        self.loose = []
        return self._merge_same_person(conf), loose

    def _merge_same_person(self, trs: list[Tracklet]) -> list[Tracklet]:
        """b starts while a runs (overlap <= `l1_dup_min_s`) and follows the same person: a takes b's samples after
        its own end (the overlapping ones are the same person seen twice)."""
        out: list[Tracklet] = []
        for b in trs:
            host = next((a for a in reversed(out) if same_person(a, b, self.dup_s, self.gate_noise, self.gate_k)), None)
            if host is None:
                out.append(b)
                continue
            k = int(np.searchsorted(b.times, host.end_t, side="right"))
            if k < len(b):
                host.restore(b.split_at(k, -1))
        return out


def same_person(a: Tracklet, b: Tracklet, max_overlap: float, noise: float, k_sigma: float) -> bool:
    """One person seen by two concurrent tracklets: b starts after a and before a ends, the overlap is <=
    `max_overlap`, every overlapping sample of b is within noise + k sigma of a (interpolated), and the mean offset
    is within 2 standard errors of zero (people side by side keep a consistent offset, F-M2-42)."""
    if not (a.start_t < b.start_t <= a.end_t) or a.end_t - b.start_t > max_overlap:
        return False
    tb = np.asarray(b.times)
    m = tb <= a.end_t
    if m.sum() < 1:
        return False
    ta = np.asarray(a.times)
    xa = np.asarray(a.xy, float)
    xb = np.asarray(b.xy, float)[m]
    d = xb - np.c_[np.interp(tb[m], ta, xa[:, 0]), np.interp(tb[m], ta, xa[:, 1])]
    sig = np.hypot(a.sigma(len(a) - 1), b.sigma(0))
    if np.any(np.hypot(d[:, 0], d[:, 1]) > noise + k_sigma * sig):
        return False
    se = sig / np.sqrt(len(d))
    return bool(np.hypot(*d.mean(axis=0)) <= 2.0 * se)


def foot_noise_px(
    tracklets: list[Tracklet], min_samples: int, until_t: float = float("inf"), min_track_s: float = 2.0
) -> float | None:
    """Robust estimate of the foot-point pixel noise (image rows) from second differences over consecutive frames:
    for smooth motion v[k+1] - 2 v[k] + v[k-1] is almost pure noise with variance 6 sigma² ->
    sigma = 1.4826 * MAD / sqrt(6). Samples from boxes cut by the image bottom are skipped. None with fewer than
    `min_samples` triples. Only samples before `until_t` count (the noise is measured on the session start, so later
    frames never change it: I4)."""
    vals = []
    for tr in tracklets:
        if tr.duration < min_track_s:
            continue  # short tracklets (stray boxes) never change the measured noise (I5)
        keep = int(np.searchsorted(tr.times, until_t, side="left"))
        f = np.asarray(tr.frames[:keep])
        if len(f) < 3:
            continue
        v = np.asarray(tr.uv[:keep], dtype=float)[:, 1]
        cut = np.asarray(tr.cuts[:keep], dtype=bool)
        ok = (f[2:] - f[1:-1] == 1) & (f[1:-1] - f[:-2] == 1) & ~(cut[2:] | cut[1:-1] | cut[:-2])
        vals.append((v[2:] - 2.0 * v[1:-1] + v[:-2])[ok])
    d2 = np.concatenate(vals) if vals else np.zeros(0)
    if len(d2) < min_samples:
        return None
    return float(1.4826 * np.median(np.abs(d2 - np.median(d2))) / np.sqrt(6.0))


def split_on_appearance_change(tr: Tracklet, window: int, threshold: float, ids) -> list[Tracklet]:
    """Split a tracklet where the mean appearance of the `window` descriptors before a sample and of the `window`
    after it differ by more than `threshold` (Hellinger): the tracklet switched people (e.g. partners crossing while
    one hid the other). Window means are compared, not single noisy descriptors; the strongest change points first,
    at least `window` descriptors apart. Every sample is kept (L2 decides whom the pieces belong to)."""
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
    for j in np.argsort(-score, kind="stable"):
        if score[j] <= threshold:
            break
        if all(abs(j - c) >= window for c in cuts):
            cuts.append(int(j))
    pieces = [tr]
    for j in sorted(cuts, reverse=True):  # split from the end so earlier indices stay valid
        k = idx[j]
        if 0 < k < len(pieces[0]):
            pieces.insert(1, pieces[0].split_at(k, next(ids)))
    return pieces
