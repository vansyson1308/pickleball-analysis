"""Pure short tracklets: Kalman/Hungarian in metres, split at ambiguous assignments.

No player selection, global links or team decisions belong here. Appearance is local;
ambiguous or short fragments remain available to roster assignment. A tracklet ends
when its coast expires or two nearby tracks have an indistinguishable swapped
assignment. A second box inside the measurement noise radius is a duplicate, not
a new person; suppress it before creating a tracklet.
"""

from __future__ import annotations

import itertools
from bisect import bisect_left

import numpy as np
from scipy.optimize import linear_sum_assignment

from ..config import Config
from . import kalman as kf
from .candidates import Candidate

BIG = 1e9
_SAMPLE_FIELDS = ("frames", "times", "xy", "uv", "conf", "cov", "apps", "cuts", "boxes", "filtered")


class Tracklet:
    """One Kalman state and an aligned column store; splitting slices every sample column together."""

    def __init__(self, tid: int, s: np.ndarray, p: np.ndarray, last_t: float):
        self.tid, self.s, self.p, self.last_t = tid, s, p, last_t
        for name in _SAMPLE_FIELDS:
            setattr(self, name, [])

    def add(self, frame: int, t: float, c: Candidate, r: np.ndarray) -> None:
        values = (int(frame), float(t), (c.x, c.y), (c.u, c.v), c.conf, r, c.app, c.cut, c.box, self.s.copy())
        for name, value in zip(_SAMPLE_FIELDS, values, strict=True):
            getattr(self, name).append(value)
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
        if not preds or not cands:
            return np.empty((len(preds), len(cands)))
        pc = self.pc
        z = np.array([[c.x, c.y] for c in cands])
        state, cov = np.array([p[0] for p in preds]), np.array([p[1] for p in preds])
        rs = np.asarray(rs)
        delta = z[None] - state[:, None, :2]
        sm = cov[:, None, :2, :2] + rs[None]
        det = sm[..., 0, 0] * sm[..., 1, 1] - sm[..., 0, 1] * sm[..., 1, 0]
        cost = (
            sm[..., 1, 1] * delta[..., 0] ** 2
            + sm[..., 0, 0] * delta[..., 1] ** 2
            - 2 * sm[..., 0, 1] * delta[..., 0] * delta[..., 1]
        ) / det
        sigma = np.sqrt(np.linalg.eigvalsh(rs)[:, -1])
        reach = pc.max_speed_mps * (t - np.array([tr.last_t for tr in self.active])) + pc.gate_noise_m
        invalid = (np.linalg.norm(delta, axis=2) > reach[:, None] + pc.gate_sigma_k * sigma) | (
            cost > pc.gate_mahal_sigma**2
        )
        for i, tr in enumerate(self.active):
            start = bisect_left(tr.times, t - pc.appearance_window_s)
            recent = [a for a in tr.apps[start:] if a is not None]
            if recent:
                app = np.sqrt(np.maximum(np.mean(recent, axis=0), 0))
                for j, c in enumerate(cands):
                    if c.app is not None:
                        cost[i, j] += max(0, 1 - app @ np.sqrt(np.maximum(c.app, 0))) / pc.appearance_sigma**2
        return np.where(invalid, BIG, cost)

    def _ambiguous(self, pairs: list[tuple[int, int]], cost: np.ndarray) -> set[int]:
        out: set[int] = set()
        # A single shared box can be ambiguous too: never let an occlusion splice two people.
        for i, j in pairs:
            for k, tr in enumerate(self.active):
                # The pair cannot be ambiguous if the alternate detection cost
                # already fails. Avoid its eigensolve/distance in that case.
                if k == i or not cost[k, j] < self.pc.gate_mahal_sigma**2:
                    continue
                radius = self.pc.gate_noise_m + self.pc.gate_sigma_k * np.sqrt(
                    np.linalg.eigvalsh(tr.p[:2, :2] + self.active[i].p[:2, :2]).max()
                )
                if np.linalg.norm(tr.s[:2] - self.active[i].s[:2]) <= radius:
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
            state, cov = kf.initial_state(
                np.array([c.x, c.y]), rs[j], float(self.pc.max_speed_mps / self.pc.gate_mahal_sigma)
            )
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
    j = np.arange(window, len(idx) - window + 1)
    before, after = (csum[j] - csum[j - window]) / window, (csum[j + window] - csum[j]) / window
    score[j] = np.sqrt(np.maximum(0, 1 - np.sqrt(np.maximum(before, 0) * np.maximum(after, 0)).sum(axis=1)))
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
