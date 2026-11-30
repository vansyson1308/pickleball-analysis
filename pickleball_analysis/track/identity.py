"""Bounded joint roster paths with hard anchors, nobody, and assignment margins."""

from __future__ import annotations

from collections import Counter
from copy import copy
from itertools import groupby

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linear_sum_assignment, milp
from scipy.sparse import coo_matrix

from ..config import Config
from ..geometry import COURT_WIDTH_M, NET_Y_M
from ..types import Roster, RosterEntry
from .appearance import hellinger
from .candidates import in_play_area
from .tracklets import _SAMPLE_FIELDS, Tracklet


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
            piece.segment = int(bins[lo])
            head = copy(tr)
            stop = int(np.searchsorted(tr.times, tr.times[lo] + pc.appearance_window_s, side="right"))
            head.times, head.xy, head.cov = tr.times[lo:stop], tr.xy[lo:stop], tr.cov[lo:stop]
            piece.head = endpoint(head, pc)
            piece.tid = len(pieces)
            for name in _SAMPLE_FIELDS:
                setattr(piece, name, getattr(tr, name)[lo:hi])
            pieces.append(piece)
    return sorted(pieces, key=lambda tr: (tr.start_t, tr.tid))


def local_app(tr, pc, tail=False):
    valid = [k for k, v in enumerate(tr.apps) if v is not None]
    if valid:
        ref = tr.times[valid[-1] if tail else valid[0]]
        return np.mean([tr.apps[k] for k in valid if abs(tr.times[k] - ref) <= pc.appearance_window_s], axis=0)


def endpoint(tr: Tracklet, pc: Config, tail: bool = False) -> tuple[np.ndarray, np.ndarray]:
    if tail:
        return tr.filtered[-1][:2], tr.filtered[-1][2:]
    keep = np.asarray(tr.times) - tr.start_t <= pc.appearance_window_s
    tt, xy = np.asarray(tr.times)[keep], np.asarray(tr.xy)[keep]
    centered = tt - tt.mean()
    # Bayesian linear velocity fit with the same physical prior as L1. Two noisy
    # frames must not masquerade as a precise, superhuman velocity measurement.
    prior = (pc.max_speed_mps / pc.gate_mahal_sigma) ** 2
    precision = (centered @ centered) * np.eye(2) + np.asarray(tr.cov)[keep].mean(axis=0) / prior
    return xy[0], np.linalg.solve(precision, centered @ xy)


def anchor_tracks(tracks: list[Tracklet], roster: Roster, timeline, pc: Config) -> tuple[dict, list]:
    anchors, warnings = {}, []
    for entry in sorted(roster.entries, key=lambda e: (e.frame, e.player_id)):
        uv = entry.foot_uv if entry.foot_uv is not None else entry.box.foot if entry.box else None
        mapper, matches = timeline.at(entry.frame), []
        ground = mapper.image_to_ground(np.array([uv]))[0] if mapper is not None and uv is not None else None
        for tr in tracks:
            if tr.frames[0] > entry.frame + 5 or tr.frames[-1] < entry.frame - 5:
                continue
            k = int(np.argmin(np.abs(np.asarray(tr.frames) - entry.frame)))
            a, b = entry.box, tr.boxes[k]
            distance = np.linalg.norm(ground - tr.xy[k]) if ground is not None else np.inf
            score = (1, distance, tr.tid) if distance <= pc.anchor_distance_m else None
            if a is not None and b is not None and tr.frames[k] == entry.frame:
                area = max(0, min(a.x2, b.x2) - max(a.x1, b.x1)) * max(0, min(a.y2, b.y2) - max(a.y1, b.y1))
                iou = area / max(a.width * a.height + b.width * b.height - area, np.finfo(float).eps)
                if iou >= pc.anchor_iou:
                    score = (0, -iou, tr.tid)
            if score is not None:
                matches.append(score)
        if matches:
            anchors[min(matches)[2]] = (entry.player_id, entry.frame)
        else:
            warnings.append(dict(player_id=entry.player_id, frame_start=entry.frame, reason="roster entry unmatched"))
    return anchors, warnings


def propose(tracks: list[Tracklet], pc: Config, per_side: int, rallies, timeline) -> Roster:
    """Rank linked playing time, then name the first complete co-visible roster."""
    linked, _, _ = assign(tracks, Roster([]), timeline, pc)
    margins = (pc.play_side_m, pc.play_back_m) if len(rallies) else (0, 0)
    playing, best = Counter(), []
    for tr in tracks:
        playing[linked[tr.tid][0]] += int(in_play_area(np.asarray(tr.xy), *margins).sum())
    for frame in sorted({tr.frames[0] for tr in tracks}):
        entries, active = [], []
        for tr in tracks:
            if tr.frames[0] <= frame <= tr.frames[-1] and tr.parent_duration >= pc.l1_max_coast_s:
                k = int(np.searchsorted(tr.frames, frame))
                if in_play_area(np.array([tr.xy[k]]), *margins)[0]:
                    active.append((tr, k))
        for side, team in enumerate(("A", "B")):
            possible = [(tr, k) for tr, k in active if (tr.xy[k][1] >= NET_Y_M) == bool(side)]
            chosen = sorted(possible, key=lambda p: (-playing[linked[p[0].tid][0]], p[0].tid))[:per_side]
            chosen.sort(key=lambda p: ((1 if side else -1) * p[0].xy[p[1]][0], p[0].tid))
            entries += [
                RosterEntry(f"{team}{i + 1}", tr.frames[k], tr.boxes[k], tr.uv[k]) for i, (tr, k) in enumerate(chosen)
            ]
        if len(entries) > len(best):
            best = entries
        if len(entries) == 2 * per_side:
            break
    return Roster(best)


def warning(pid, frames, reason):
    return dict(player_id=pid, frame_start=frames[0], frame_end=frames[-1], reason=reason)


def _flow(cost: np.ndarray, forced: set[int], named: int) -> tuple[dict[int, int], float]:
    """Solve exclusive labelled paths; see docs/IDENTITY_SOLVER.md for the formulation."""
    id_count, _, node_count = cost.shape
    identity, source, target = np.where(np.isfinite(cost))
    edge_count = len(identity)
    if not edge_count:
        return {}, 0.0
    # Three row blocks: node exclusivity, outflow <= inflow, one path source per id.
    flow_start, source_start = node_count, node_count + id_count * node_count
    rows = np.r_[
        target,
        flow_start + identity * node_count + target,
        np.where(source == 0, source_start + identity, flow_start + identity * node_count + source - 1),
    ]
    matrix = coo_matrix(
        (
            np.r_[np.ones(edge_count), -np.ones(edge_count), np.ones(edge_count)],
            (rows, np.tile(np.arange(edge_count), 3)),
        ),
        shape=(source_start + id_count, edge_count),
    ).tocsc()
    low = np.full(source_start + id_count, -np.inf)
    high = np.r_[np.ones(node_count), np.zeros(id_count * node_count), np.ones(id_count)]
    low[list(forced)] = 1
    values, base = cost[identity, source, target], LinearConstraint(matrix, low, high)
    options = dict(integrality=np.ones(edge_count), bounds=Bounds(0, 1), options={"mip_rel_gap": 0.0})

    def solve(extra=()):
        return milp(values, constraints=[base, *extra], **options)

    result = solve()
    if not result.success:
        raise ValueError(f"Roster constraints have no feasible segment assignment: {result.message}")
    labels = {int(t): int(q) for q, t in zip(identity[result.x > 0.5], target[result.x > 0.5], strict=True)}
    # Exclude this named node/id assignment to obtain a conservative whole-segment margin.
    alternative = np.array([labels.get(int(t)) == int(q) and q < named for q, t in zip(identity, target, strict=True)])
    count = sum(q < named for q in labels.values())
    second = solve([LinearConstraint(alternative.astype(float), -np.inf, count - 1)]) if count else result
    margin = max(0.0, float(second.fun - result.fun)) if second.success else np.inf
    return labels, float(1 - np.exp(-margin / 2))


def assign(tracks: list[Tracklet], roster: Roster, timeline, pc: Config) -> tuple[dict, dict, list]:
    """Joint assignment of every piece in a segment, with previous end states as its sources."""
    anchors, warnings = anchor_tracks(tracks, roster, timeline, pc)
    names = sorted({p for p, _ in anchors.values()})
    first = {p: min(f for q, f in anchors.values() if q == p) for p in names}
    named = {t.parent_tid for t in tracks if t.tid in anchors}
    background = {t.parent_tid for t in tracks if min(first.values(), default=-1) in t.frames} - named
    states, gallery, assigned, confidence = {}, {}, {}, {}
    features = {t.tid: (t.head, endpoint(t, pc, True), local_app(t, pc), local_app(t, pc, True)) for t in tracks}

    def cost(tr: Tracklet, prev: Tracklet, apps: list) -> float:
        if prev.end_t >= tr.start_t:
            return np.inf
        if prev.parent_tid == tr.parent_tid:
            return 0.0
        (z, v), _, a, _ = features[tr.tid]
        _, (old, vel), _, _ = features[prev.tid]
        dt, cov = tr.start_t - prev.end_t, prev.cov[-1] + tr.cov[0]
        slack = pc.gate_noise_m + pc.gate_sigma_k * np.sqrt(np.linalg.eigvalsh(cov).max())
        unreachable = dt < pc.blind_gap_s and np.linalg.norm(z - old) > pc.max_speed_mps * dt + slack
        h = min((hellinger(a, b) for b in apps), default=0) if a is not None else 0
        if unreachable or h > pc.appearance_sigma:
            return np.inf
        # Conditional integrated velocity noise: bridge mean (v0+v1)dt/2, variance q*dt^3/12.
        motion = np.linalg.norm(z - old - (vel + v) * dt / 2) ** 2 / (
            pc.gate_noise_m**2 + np.trace(cov) + pc.kalman_q * dt**3 / 12
        )
        turn = np.linalg.norm(v - vel) ** 2 / (pc.kalman_q * (dt + pc.appearance_window_s))
        across = (z[1] >= NET_Y_M) != (old[1] >= NET_Y_M)
        post = min(np.linalg.norm(old - [x, NET_Y_M]) + np.linalg.norm(z - [x, NET_Y_M]) for x in (0, COURT_WIDTH_M))
        outside = min(z[0], old[0]) < 0 or max(z[0], old[0]) > COURT_WIDTH_M
        side = pc.gate_sigma_k**2 if across and not outside and post > pc.max_speed_mps * dt else 0
        return (0 if dt > pc.blind_gap_s else motion + turn) + (h / pc.appearance_sigma) ** 2 + side

    for _, group in groupby(tracks, key=lambda t: t.segment):
        batch = list(group)
        states = {p: t for p, t in states.items() if p in names or batch[0].start_t - t.end_t <= pc.blind_gap_s}
        if not roster.entries:
            ids = sorted(states)
            prev = [states[p] for p in ids] + batch
            costs = [[cost(t, s, []) for s in prev] + [pc.gate_sigma_k**2] * len(batch) for t in batch]
            _, cols = linear_sum_assignment(costs)
            labels = {}
            for i, j in enumerate(cols):
                labels[i] = ids[j] if j < len(ids) else labels[j - len(ids)] if j < len(prev) else f"_{batch[i].tid}"
            certainty = 1.0
        else:
            # A later hard tag takes ownership from this segment onward. Release
            # the tagged id's old parent; keep both galleries for later returns.
            owners = {s.parent_tid: p for p, s in sorted(states.items(), key=lambda item: item[1].end_t)}
            reanchored = {anchors[t.tid][0]: t.parent_tid for t in batch if t.tid in anchors}
            owners = {parent: pid for parent, pid in owners.items() if reanchored.get(pid, parent) == parent}
            newbg = {f"_{t.tid}": i for i, t in enumerate(batch) if t.parent_tid in background - owners.keys()}
            ids = names + sorted((set(states) | set(newbg)) - set(names))
            costs, forced = np.full((len(ids), len(batch) + 1, len(batch)), np.inf), set()
            for i, tr in enumerate(batch):
                anchor = anchors.get(tr.tid)
                owner = anchor[0] if anchor else owners.get(tr.parent_tid)
                if owner is not None:
                    forced.add(i)
                prob = np.clip(np.mean(tr.conf), np.finfo(float).eps, 1 - np.finfo(float).eps)
                reward = pc.gate_sigma_k**2 * (1 + tr.duration / pc.appearance_window_s) + 2 * np.log(prob / (1 - prob))
                for p, pid in enumerate(ids):
                    if (owner is not None and owner != pid) or (tr.frames[-1] < first.get(pid, -1) and not anchor):
                        continue
                    apps = gallery.get(pid, [])
                    for j, old in [(-1, states.get(pid))] + list(enumerate(batch[:i])):
                        if j < 0:
                            c = 0.0 if anchor or newbg.get(pid) == i else cost(tr, old, apps) if old else np.inf
                        else:
                            a = features[old.tid][3]
                            c = cost(tr, old, apps + ([] if a is None else [a]))
                        costs[p, j + 1, i] = c - reward
            selected, certainty = _flow(costs, forced, len(names))
            labels = {i: ids[p] for i, p in selected.items()}
        for i, tr in enumerate(batch):
            if i not in labels:
                continue
            pid = labels[i]
            a, tail = features[tr.tid][2:]
            apps = gallery.get(pid, [])
            agreement = min((hellinger(a, b) for b in apps), default=0) if a is not None else 0
            blind = pid in states and tr.start_t - states[pid].end_t > pc.blind_gap_s and (a is None or not apps)
            confidence[tr.tid] = 0.0 if blind else certainty * np.exp(-((agreement / pc.appearance_sigma) ** 2))
            if blind:
                warnings.append(warning(pid, tr.frames, "long gap without appearance"))
            assigned[tr.tid], states[pid] = (pid, first.get(pid, tr.frames[0])), tr
            if tail is not None:
                gallery[pid] = apps[:1] + (apps[1:] + [tail])[-max(1, int(pc.blind_gap_s / pc.segment_s)) :]
    return assigned, confidence, warnings
