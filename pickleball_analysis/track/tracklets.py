"""Pure short tracklets: Kalman/Hungarian in metres, split at ambiguous assignments.

No player selection, global links or team decisions belong here. Appearance is local;
ambiguous or short fragments remain available to the future roster assignment stage.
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

BIG = 1e9
_SAMPLE_FIELDS = ("frames", "times", "xy", "uv", "conf", "cov", "apps", "cuts")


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
    apps: list[np.ndarray | None] = field(default_factory=list)
    cuts: list[bool] = field(default_factory=list)

    def add(self, frame: int, t: float, c: Candidate, r: np.ndarray) -> None:
        self.frames.append(int(frame))
        self.times.append(float(t))
        self.xy.append((c.x, c.y))
        self.uv.append((c.u, c.v))
        self.conf.append(c.conf)
        self.cov.append(r)
        self.apps.append(c.app)
        self.cuts.append(c.cut)
        self.last_t = float(t)

    @property
    def appearance(self) -> np.ndarray | None:
        a = [x for x in self.apps if x is not None]
        return np.mean(a, axis=0) if a else None

    def split_at(self, k: int, new_tid: int) -> Tracklet:
        tail = Tracklet(new_tid, self.s.copy(), self.p.copy(), self.last_t)
        for name in _SAMPLE_FIELDS:
            setattr(tail, name, getattr(self, name)[k:])
            setattr(self, name, getattr(self, name)[:k])
        self.last_t = self.times[-1]
        return tail

    @property
    def start_t(self) -> float:
        return self.times[0]

    @property
    def end_t(self) -> float:
        return self.times[-1]

    @property
    def duration(self) -> float:
        return self.end_t - self.start_t

    def __len__(self) -> int:
        return len(self.frames)


class TrackletBuilder:
    """Frame-to-frame association of candidates; finished pieces carry no identity."""

    def __init__(self, cfg: Config) -> None:
        self.pc = cfg.players
        self.active: list[Tracklet] = []
        self.done: list[Tracklet] = []
        self._ids = itertools.count()
        self._last_t: float | None = None
        self._step = 0.0
        self.default_r = np.eye(2) * float(self.pc.meas_sigma_min_m) ** 2

    def _costs(self, t: float, cands: list[Candidate], rs: list[np.ndarray], preds: list) -> np.ndarray:
        pc = self.pc
        cost = np.full((len(self.active), len(cands)), BIG)
        for i, (tr, (sp, pp)) in enumerate(zip(self.active, preds, strict=True)):
            start = len(tr)
            while start > 0 and tr.times[start - 1] >= t - pc.appearance_window_s:
                start -= 1
            recent = [a for a in tr.apps[start:] if a is not None]
            app = np.mean(recent, axis=0) if recent else None
            reach = pc.max_speed_mps * (t - tr.last_t) + pc.gate_noise_m
            for j, c in enumerate(cands):
                z = np.array([c.x, c.y])
                sigma = float(np.sqrt(np.max(np.linalg.eigvalsh(rs[j]))))
                if np.linalg.norm(z - sp[:2]) > reach + pc.gate_sigma_k * sigma:
                    continue
                d2 = kf.mahalanobis2(sp, pp, z, rs[j])
                if d2 > pc.gate_mahal_sigma**2:
                    continue
                cost[i, j] = d2
                if app is not None and c.app is not None:
                    cost[i, j] += (hellinger(app, c.app) / pc.appearance_sigma) ** 2
        return cost

    def _ambiguous(self, pairs: list[tuple[int, int]], cost: np.ndarray) -> set[int]:
        out: set[int] = set()
        for (i, j), (k, m) in itertools.combinations(pairs, 2):
            if np.linalg.norm(self.active[i].s[:2] - self.active[k].s[:2]) > 2 * self.pc.gate_noise_m:
                continue
            swap = cost[i, m] + cost[k, j]
            if swap < BIG and swap - cost[i, j] - cost[k, m] < self.pc.gate_sigma_k**2:
                out.update((i, k))
        return out

    def update(self, frame: int, t: float, cands: list[Candidate]) -> None:
        if self._last_t is not None and t > self._last_t:
            self._step = t - self._last_t if self._step == 0 else min(self._step, t - self._last_t)
        self._last_t = t
        coast = max(float(self.pc.l1_max_coast_s), 2 * self._step)
        expired = [tr for tr in self.active if t - tr.last_t > coast + 1e-9]
        self.done.extend(expired)
        self.active = [tr for tr in self.active if t - tr.last_t <= coast + 1e-9]
        cands = sorted((c for c in cands if np.isfinite([c.x, c.y]).all()), key=lambda c: (-c.conf, c.x, c.y))
        rs = [self.default_r if c.cov is None else c.cov for c in cands]
        preds = [kf.predict(tr.s, tr.p, t - tr.last_t, float(self.pc.kalman_q)) for tr in self.active]
        cost = self._costs(t, cands, rs, preds)
        pairs = []
        if cost.size:
            ri, ci = linear_sum_assignment(cost)
            pairs = [(int(i), int(j)) for i, j in zip(ri, ci, strict=True) if cost[i, j] < BIG]
        ended = self._ambiguous(pairs, cost)
        matched: set[int] = set()
        for i, j in pairs:
            if i in ended:
                continue
            tr = self.active[i]
            tr.s, tr.p = kf.update(*preds[i], np.array([cands[j].x, cands[j].y]), rs[j])
            tr.add(frame, t, cands[j], rs[j])
            matched.add(j)
        self.done.extend(tr for i, tr in enumerate(self.active) if i in ended)
        self.active = [tr for i, tr in enumerate(self.active) if i not in ended]
        taken = [cands[j] for j in sorted(matched)]
        for j, c in enumerate(cands):
            if j in matched or not c.can_start:
                continue
            # Merge duplicate boxes before starting a second tracklet for one person.
            if any(np.hypot(c.x - other.x, c.y - other.y) < self.pc.gate_noise_m for other in taken):
                continue
            state, cov = kf.initial_state(np.array([c.x, c.y]), rs[j], float(self.pc.init_speed_sigma_mps))
            tr = Tracklet(next(self._ids), state, cov, t)
            tr.add(frame, t, c, rs[j])
            self.active.append(tr)
            taken.append(c)

    def finish(self) -> tuple[list[Tracklet], list[Tracklet]]:
        pieces = []
        for tr in self.done + self.active:
            step = self._step if self._step > 0 else float(self.pc.appearance_window_s)
            window = max(1, int(round(float(self.pc.appearance_window_s) / step)))
            pieces.extend(split_on_appearance_change(tr, window, float(self.pc.appearance_sigma), self._ids))
        self.done, self.active = [], []
        pieces.sort(key=lambda tr: (tr.start_t, tr.tid))
        return (
            [tr for tr in pieces if tr.duration >= self.pc.l1_max_coast_s],
            [tr for tr in pieces if tr.duration < self.pc.l1_max_coast_s],
        )


def split_on_appearance_change(tr: Tracklet, window: int, threshold: float, ids) -> list[Tracklet]:
    """Split a tracklet where the mean appearance of the `window` descriptors before a sample and of the `window`
    after it differ by more than `threshold` (Hellinger): the tracklet switched people (e.g. partners crossing while
    one hid the other). Window means are compared, not single noisy descriptors; the strongest change points first,
    at least `window` descriptors apart. Every sample is kept for the identity stage."""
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
