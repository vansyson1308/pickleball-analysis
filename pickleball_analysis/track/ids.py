"""L4 of player tracking (SPEC §5.4, docs/design/M2_identity.md): player ids.

- The 2 x `per_side` persons with the most playing time are the main players. Teams: their sides at the first rally
  start where they all play (else the first bin where they all play, else each one's side when he first plays):
  near = team A, far = team B; the right-hand court of each team = 1 (near: larger X first, far: smaller X first).
- Team side over time = the side where that team's main players are (it flips at end changes).
- Every other person who plays gets the next number of the team that owns his side when he first plays (A3, B3, ...),
  in order of first play. One person keeps one id for all his stints.
- Playing time and every id decision use the L3 joint solution (side cap included); nothing is trimmed afterwards.
- Warnings: L2 links without appearance after a long gap, and new ids that start after a blind gap
  (> `l2_blind_gap_s`) following the end of a player of the same team ("possible returning player").
"""

from __future__ import annotations

import numpy as np

from .persons import Person
from .roles import BIN_S, Roles


def assign_ids(
    persons: list[Person],
    roles: Roles,
    per_side: int,
    rally_starts: list[float],
    blind_gap: float,
    app_lr=None,
    head_n: int = 40,
    min_n: int = 10,
    reach: tuple[float, float, float, float] = (8.0, 0.35, 3.0, 5.0),
) -> tuple[dict[int, str], dict[int, set[int]], list[dict]]:
    """({pid: player_id}, {pid: player bins}, warnings). `app_lr(h)` = appearance likelihood ratio same / different
    for a Hellinger distance h (L2's session calibration), None without one.

    Slots first (F-M2-49, SPEC §5.4: one person never has two ids): in order of first play every player-person joins
    the vacant slot (no member seen while he is) whose nearest earlier appearance block matches best (LR >= 1/20); without
    appearance on either side the vacant slot seen last on the same side if the gap <= `l2_blind_gap_s`; else he
    opens a new slot. Then the 2 x per_side slots with the most playing time are A1/A2/B1/B2 (SPEC rule), the
    others substitutes of the team owning their side."""
    play = {pid: set(b) for pid, b in roles.player.items() if b}
    if not play:
        return {}, {}, []
    by_pid = {p.pid: p for p in persons}
    side = {pid: dict(zip(roles.bins[pid].b.tolist(), roles.bins[pid].side.tolist(), strict=True)) for pid in play}
    xpos = {pid: dict(zip(roles.bins[pid].b.tolist(), roles.bins[pid].xy[:, 0].tolist(), strict=True)) for pid in play}
    slots: list[list[int]] = []
    slot_of: dict[int, int] = {}
    for p in sorted(play, key=lambda p: (min(play[p]), p)):
        k = _join(p, slots, play, side, by_pid, app_lr, head_n, min_n, blind_gap, reach)
        if k is None:
            slots.append([p])
            k = len(slots) - 1
        else:
            slots[k].append(p)
        slot_of[p] = k
    splay = {k: set().union(*(play[q] for q in mem)) for k, mem in enumerate(slots)}
    sside = {k: {b: side[q][b] for q in mem for b in play[q]} for k, mem in enumerate(slots)}
    sx = {k: {b: xpos[q][b] for q in mem for b in play[q]} for k, mem in enumerate(slots)}
    order = sorted(splay, key=lambda k: (-len(splay[k]), k))
    main = order[: 2 * per_side]
    common = sorted(set.intersection(*(splay[k] for k in main))) if main else []
    starts = [int(np.floor(t / BIN_S)) for t in sorted(rally_starts)]
    ref = next((b for b in starts if b in set(common)), common[0] if common else None)
    at = {k: ref for k in main} if ref is not None else {k: min(splay[k]) for k in main}
    near = [k for k in main if sside[k][at[k]] in (0, -2)]
    far = [k for k in main if k not in near]
    name: dict[int, str] = {}
    for team, members, sign in (("A", near, -1.0), ("B", far, 1.0)):
        for i, k in enumerate(sorted(members, key=lambda k: (sign * sx[k][at[k]], k))):
            name[k] = f"{team}{i + 1}"
    owner = _team_side(main, name, sside, splay)
    count = {"A": sum(v[0] == "A" for v in name.values()), "B": sum(v[0] == "B" for v in name.values())}
    for k in sorted((k for k in splay if k not in name), key=lambda k: (min(splay[k]), k)):
        b0 = min(splay[k])
        team = "A" if sside[k][b0] == owner(b0) else "B"
        count[team] += 1
        name[k] = f"{team}{count[team]}"
    ids = {pid: name[k] for pid, k in slot_of.items()}
    new_ids = {slots[k][0] for k in name if k not in main}
    return ids, play, _warnings(persons, ids, play, blind_gap, new_ids)


def _join(p, slots, play, side, by_pid, app_lr, head_n, min_n, blind_gap, reach=(8.0, 0.35, 3.0, 5.0)) -> int | None:
    from .appearance import hellinger

    t0 = by_pid[p].tracklets[0].start_t
    head, nh = _blocks(by_pid[p], head_n, first=True)
    b_first = min(play[p])
    best, blind = None, None
    for k, members in enumerate(slots):
        if any(_overlap(by_pid[q], by_pid[p]) for q in members):
            continue  # a member is seen while p is: two people (one person is never in two places)
        if not _reachable(members, p, by_pid, reach):
            continue  # the slot's last sighting cannot reach p's first one (C2)
        mean, n, last_t, last_b = None, 0, -np.inf, None
        for q in members:
            m_q, n_q = _blocks(by_pid[q], head_n, before=t0)
            if n_q > n:
                mean, n = m_q, n_q
            ends = [tr.end_t for tr in by_pid[q].tracklets if tr.start_t < t0]
            if ends and max(ends) > last_t:
                last_t = max(ends)
                prior = [b for b in play[q] if b < b_first]
                last_b = (q, max(prior)) if prior else None
        if app_lr is not None and head is not None and mean is not None and nh >= min_n and n >= min_n:
            lr = app_lr(hellinger(head, mean))
            if lr >= 1 / 20 and (best is None or lr > best[0]):
                best = (lr, k)
        elif t0 - last_t <= blind_gap and last_b is not None:
            s_end, s_new = side[last_b[0]][last_b[1]], side[p][b_first]
            if (s_end == s_new or -2 in (s_end, s_new)) and (blind is None or last_t > blind[0]):
                blind = (last_t, k)
    if best is not None:
        return best[1]
    return blind[1] if blind is not None else None


def _reachable(members, p, by_pid, reach) -> bool:
    """p's first sample is within max_speed x gap + noise + k sigma of the slot's last sample before it."""
    vmax, noise, k, long_gap = reach
    first = by_pid[p].tracklets[0]
    prior = [tr for q in members for tr in by_pid[q].tracklets if tr.end_t < first.start_t]
    if not prior:
        return False
    last = max(prior, key=lambda tr: tr.end_t)
    g = first.start_t - last.end_t
    if g >= long_gap:
        return True  # over a long gap motion says nothing (F-M2-49: motion only below l2_long_gap_s)
    d = float(np.hypot(*(np.subtract(first.xy[0], last.xy[-1]))))
    return d <= vmax * g + noise + k * float(np.hypot(first.sigma(0), last.sigma(len(last) - 1)))


def _overlap(a: Person, b: Person) -> bool:
    """a and b are seen apart at the same time (mean distance > 1 m at their common frames): two people. Two
    persons on the same spot at once are one person tracked twice (an L1 duplicate), which does not block."""
    for x in a.tracklets:
        for y in b.tracklets:
            if x.start_t <= y.end_t and y.start_t <= x.end_t:
                fx = {f: k for k, f in enumerate(x.frames)}
                d = [np.hypot(*(np.subtract(x.xy[fx[f]], y.xy[k]))) for k, f in enumerate(y.frames) if f in fx]
                if len(d) >= 9 and float(np.mean(d)) > 1.0:  # seen apart together >= 0.3 s (30 fps)
                    return True
    return False


def _blocks(p: Person, head_n: int, before: float | None = None, first: bool = False):
    """Mean of the first (first=True) or of the last `head_n` descriptors of a person (before time `before`)."""
    apps = [(t, a) for tr in p.tracklets for t, a in zip(tr.times, tr.apps, strict=True) if a is not None]
    if before is not None:
        apps = [x for x in apps if x[0] < before]
    apps.sort(key=lambda x: x[0])
    sel = apps[:head_n] if first else apps[-head_n:]
    return (np.mean([a for _, a in sel], axis=0), len(sel)) if sel else (None, 0)


def _team_side(main, ids, side, play):
    """Bin -> side (0/1) where team A's main players are (carried over bins where none of them plays)."""
    a = [p for p in main if ids.get(p, " ")[0] == "A"]
    b = [p for p in main if ids.get(p, " ")[0] == "B"]
    marks: dict[int, int] = {}
    for p in a:
        for k in play[p]:
            marks.setdefault(k, side[p][k])
    for p in b:
        for k in play[p]:
            marks.setdefault(k, 1 - side[p][k])
    keys = np.array(sorted(marks))
    vals = np.array([marks[k] for k in keys])

    def owner(k: int) -> int:
        if not len(keys):
            return 0
        i = int(np.searchsorted(keys, k, side="right")) - 1
        return int(vals[max(i, 0)])

    return owner


def _warnings(persons: list[Person], ids, bins, blind_gap: float, new_ids=frozenset()) -> list[dict]:
    out = []
    by_pid = {p.pid: p for p in persons}
    for pid, pl in ids.items():
        for w in by_pid[pid].warnings:
            out.append(
                {"player_id": pl, **w, "reason": "identity not verified: re-linked after a long gap without appearance"}
            )
    first = {pid: min(b) for pid, b in bins.items() if b}
    last = {pid: max(b) for pid, b in bins.items() if b}
    for pid, pl in ids.items():
        if pid not in new_ids or pid not in first:
            continue
        for q, ql in ids.items():
            if q != pid and ql[0] == pl[0] and q in last and (first[pid] - last[q]) * BIN_S > blind_gap:
                p0 = by_pid[pid].tracklets[0]
                out.append(
                    {
                        "player_id": pl,
                        "frame_start": int(by_pid[q].tracklets[-1].frames[-1]),
                        "frame_end": int(p0.frames[0]),
                        "reason": f"possible returning player: {pl} starts > l2_blind_gap_s after {ql} left",
                    }
                )
                break
    return sorted(out, key=lambda w: (w["frame_end"], w["player_id"]))
