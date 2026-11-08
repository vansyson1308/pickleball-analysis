"""Roster-constrained assignment of pure tracklets in bounded temporal segments.

Anchors name detections, never court slots. Continuity carries an identity across
short breaks; a local appearance gallery permits a return after a long absence.
Overlapping pieces cannot share an id. Each start-time batch is a joint assignment
with a nobody alternative, so detector ordering never acts as identity evidence.
"""

from __future__ import annotations

from copy import copy
from itertools import groupby

import numpy as np
from scipy.optimize import linear_sum_assignment

from ..geometry import COURT_WIDTH_M, NET_Y_M
from ..types import Roster, RosterEntry
from .appearance import hellinger
from .candidates import in_play_area
from .tracklets import _SAMPLE_FIELDS


def segment_tracks(tracks, pc, boundaries=()):
    pieces = []
    for tr in tracks:
        bins = np.floor(np.asarray(tr.times) / pc.segment_s).astype(int) + np.searchsorted(
            sorted(boundaries), tr.times, side="right"
        )
        cuts = np.r_[0, np.flatnonzero(np.diff(bins)) + 1, len(tr)]
        for lo, hi in zip(cuts[:-1], cuts[1:], strict=True):
            piece = copy(tr)
            piece.parent_tid = tr.tid
            piece.parent_duration = tr.duration
            piece.tid = len(pieces)
            for name in _SAMPLE_FIELDS:
                setattr(piece, name, getattr(tr, name)[lo:hi])
            pieces.append(piece)
    return sorted(pieces, key=lambda tr: (tr.start_t, tr.tid))


def local_app(tr, pc, tail=False):
    valid = [k for k, v in enumerate(tr.apps) if v is not None]
    if not valid:
        return None
    ref = tr.times[valid[-1] if tail else valid[0]]
    return np.mean([tr.apps[k] for k in valid if abs(tr.times[k] - ref) <= pc.appearance_window_s], axis=0)


def endpoint(tr, pc, tail=False):
    t = np.asarray(tr.times)
    ref = t[-1] if tail else t[0]
    keep = np.abs(t - ref) <= pc.appearance_window_s
    tt, xy = t[keep] - ref, np.asarray(tr.xy)[keep]
    centered = tt - tt.mean()
    velocity = centered @ xy / (centered @ centered) if len(tt) > 1 else np.zeros(2)
    if tail and len(tr.filtered):
        return tr.filtered[-1][:2], tr.filtered[-1][2:]
    return xy[-1] if tail else xy[0], velocity


def anchor_tracks(tracks, roster, timeline, pc):
    anchors, warnings = {}, []
    for entry in sorted(roster.entries, key=lambda e: (e.frame, e.player_id)):
        best = None
        for tr in tracks:
            if tr.frames[0] > entry.frame + 5 or tr.frames[-1] < entry.frame - 5:
                continue
            k = int(np.argmin(np.abs(np.asarray(tr.frames) - entry.frame)))
            b = tr.boxes[k]
            score = None
            if entry.box is not None and b is not None and tr.frames[k] == entry.frame:
                a = entry.box
                area = max(0, min(a.x2, b.x2) - max(a.x1, b.x1)) * max(0, min(a.y2, b.y2) - max(a.y1, b.y1))
                iou = area / max(a.width * a.height + b.width * b.height - area, 1e-9)
                if iou >= pc.anchor_iou:
                    score = (0, -iou, tr.tid)
            if score is None:
                uv = entry.foot_uv if entry.foot_uv is not None else entry.box.foot if entry.box else None
                mapper = timeline.at(entry.frame)
                if uv is None or mapper is None:
                    continue
                ground_d = np.linalg.norm(mapper.image_to_ground(np.array([uv]))[0] - tr.xy[k])
                if not np.isfinite(ground_d) or ground_d > pc.anchor_distance_m:
                    continue
                score = (1, ground_d, tr.tid)
            if best is None or score < best[0]:
                best = score, tr, k
        if best is None:
            warnings.append(
                {"player_id": entry.player_id, "frame_start": entry.frame, "reason": "roster entry unmatched"}
            )
        else:
            anchors[best[1].tid] = (entry.player_id, entry.frame)
    return anchors, warnings


def propose(tracks, pc, per_side, rallies, timeline):
    """Choose the strongest playing pieces in the first complete reference segment."""
    if not tracks:
        return Roster([])
    linked, _, _ = assign(tracks, Roster([]), timeline, pc)
    playing = {}
    for tr in tracks:
        if tr.tid in linked:
            pid = linked[tr.tid][0]
            inside = in_play_area(
                np.asarray(tr.xy), pc.play_side_m if len(rallies) else 0, pc.play_back_m if len(rallies) else 0
            )
            playing[pid] = playing.get(pid, 0) + int(inside.sum())
    best = []
    for frame in sorted({tr.frames[0] for tr in tracks}):
        entries = []
        active = [
            (tr, int(np.searchsorted(tr.frames, frame)))
            for tr in tracks
            if tr.frames[0] <= frame <= tr.frames[-1] and tr.parent_duration >= pc.l1_max_coast_s
        ]
        for side, team in enumerate(("A", "B")):
            possible = [
                (tr, k)
                for tr, k in active
                if (tr.xy[k][1] >= NET_Y_M) == bool(side)
                and in_play_area(
                    np.array([tr.xy[k]]), pc.play_side_m if len(rallies) else 0, pc.play_back_m if len(rallies) else 0
                )[0]
            ]
            chosen = sorted(possible, key=lambda p: (-playing.get(linked.get(p[0].tid, (None,))[0], 0), p[0].tid))[
                :per_side
            ]
            for i, (tr, k) in enumerate(
                sorted(chosen, key=lambda p: ((1 if side else -1) * p[0].xy[p[1]][0], p[0].tid))
            ):
                entries.append(RosterEntry(f"{team}{i + 1}", tr.frames[k], tr.boxes[k], tr.uv[k]))
        if len(entries) > len(best):
            best = entries
        if len(entries) == 2 * per_side:
            break
    return Roster(best)


def pair_cost(tr, prev, gallery, pc):
    """Motion and local appearance likelihood, with physical reach and non-overlap gates."""
    if set(tr.frames).intersection(prev.frames):
        return 1e9
    dt = max(0.0, tr.start_t - prev.end_t)
    z, velocity = endpoint(tr, pc)
    old, vel = endpoint(prev, pc, tail=True)
    cov = prev.cov[-1] + tr.cov[0]
    noise = pc.gate_noise_m + pc.gate_sigma_k * np.sqrt(np.linalg.eigvalsh(cov).max())
    if dt < pc.blind_gap_s and np.linalg.norm(z - old) > pc.max_speed_mps * dt + noise:
        return 1e9
    app = local_app(tr, pc)
    h = min((hellinger(app, b) for b in gallery), default=0) if app is not None else 0
    if h > pc.appearance_sigma:
        return 1e9
    motion = np.linalg.norm(z - old - vel * dt) ** 2 / (pc.gate_noise_m**2 + np.trace(cov) + pc.kalman_q * dt**3 / 3)
    turning = np.linalg.norm(velocity - vel) ** 2 / (pc.kalman_q * (dt + pc.appearance_window_s))
    across = (z[1] >= NET_Y_M) != (old[1] >= NET_Y_M)
    post = min(np.linalg.norm(old - [x, NET_Y_M]) + np.linalg.norm(z - [x, NET_Y_M]) for x in (0, COURT_WIDTH_M))
    outside = min(z[0], old[0]) < 0 or max(z[0], old[0]) > COURT_WIDTH_M
    side = pc.gate_sigma_k**2 if across and not outside and post > pc.max_speed_mps * dt else 0
    return (0 if dt > pc.blind_gap_s else motion + turning) + (h / pc.appearance_sigma) ** 2 + side


def warning(pid, frames, reason):
    return dict(player_id=pid, frame_start=frames[0], frame_end=frames[-1], reason=reason)


def assign(tracks, roster, timeline, pc):
    anchors, warnings = anchor_tracks(tracks, roster, timeline, pc)
    roster_ids = sorted({pid for pid, _ in anchors.values()})
    first = {pid: min(f for p, f in anchors.values() if p == pid) for pid in roster_ids}
    owners = {}
    named_parents = {tr.parent_tid for tr in tracks if tr.tid in anchors}
    reference = min(first.values(), default=-1)
    background = {tr.parent_tid for tr in tracks if reference in tr.frames} - named_parents
    states, gallery, assigned, confidence = {}, {pid: [] for pid in roster_ids}, {}, {}
    for _, batch in groupby(tracks, key=lambda tr: tr.frames[0]):
        batch = [tr for tr in batch if tr.tid in anchors or tr.parent_duration >= pc.l1_max_coast_s]
        if not batch:
            continue
        for pid in list(states):
            if pid.startswith("_") and batch[0].start_t - states[pid].end_t > pc.blind_gap_s:
                del states[pid]
        ids = sorted(set(roster_ids) | set(states))
        costs = np.full((len(batch), len(ids) + len(batch)), pc.gate_sigma_k**2)
        for i, tr in enumerate(batch):
            for j, pid in enumerate(ids):
                if tr.frames[-1] < first.get(pid, -1) and tr.tid not in anchors:
                    costs[i, j] = 1e9
                    continue
                if tr.tid in anchors:
                    costs[i, j] = -1e6 if anchors[tr.tid][0] == pid else 1e9
                    continue
                if tr.parent_tid in owners:
                    costs[i, j] = -1e5 if owners[tr.parent_tid] == pid else 1e9
                    continue
                prev = states.get(pid)
                if prev is None:
                    costs[i, j] = 1e9
                    continue
                costs[i, j] = pair_cost(tr, prev, gallery[pid] if roster.entries else [], pc)
        rows, cols = linear_sum_assignment(costs)
        for i, j in zip(rows, cols, strict=True):
            tr = batch[i]
            pid = ids[j] if j < len(ids) and costs[i, j] < pc.gate_sigma_k**2 else f"_{tr.tid}"
            new = j >= len(ids) or costs[i, j] >= pc.gate_sigma_k**2
            if new and roster.entries and tr.parent_tid not in background:
                continue
            gallery.setdefault(pid, [])
            if tr.tid in anchors:
                for old_pid in list(states):
                    if states[old_pid].parent_tid == tr.parent_tid and old_pid != pid:
                        del states[old_pid]
                owners.update({key: None for key, value in owners.items() if value == pid})
            assigned[tr.tid] = (pid, first.get(pid, tr.frames[0]))
            owners[tr.parent_tid] = pid
            a = local_app(tr, pc)
            agreement = min((hellinger(a, b) for b in gallery[pid]), default=0) if a is not None else 0
            other = np.delete(costs[i], j).min() if costs.shape[1] > 1 else costs[i, j]
            confidence[tr.tid] = float(np.clip(1 - np.exp(-max(0, other - costs[i, j])), 0, 1))
            confidence[tr.tid] *= np.exp(-((agreement / pc.appearance_sigma) ** 2))
            blind = pid in states and tr.start_t - states[pid].end_t > pc.blind_gap_s
            if blind and (a is None or not gallery[pid]):
                warnings.append(warning(pid, tr.frames, "long gap without appearance"))
            states[pid] = tr
            a = local_app(tr, pc, tail=True)
            if a is not None:
                gallery[pid] = (
                    gallery[pid][:1] + (gallery[pid][1:] + [a])[-max(1, int(pc.blind_gap_s / pc.segment_s)) :]
                )
    return assigned, confidence, warnings
