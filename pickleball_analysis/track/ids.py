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
) -> tuple[dict[int, str], dict[int, set[int]], list[dict]]:
    """({pid: player_id}, {pid: player bins}, warnings). `app_lr(h)` = appearance likelihood ratio same / different
    for a Hellinger distance h (L2's session calibration), None without one."""
    play = {pid: set(b) for pid, b in roles.player.items() if b}
    if not play:
        return {}, {}, []
    order = sorted(play, key=lambda pid: (-len(play[pid]), pid))
    main = order[: 2 * per_side]
    side = {pid: dict(zip(roles.bins[pid].b.tolist(), roles.bins[pid].side.tolist(), strict=True)) for pid in play}
    xpos = {pid: dict(zip(roles.bins[pid].b.tolist(), roles.bins[pid].xy[:, 0].tolist(), strict=True)) for pid in play}
    common = sorted(set.intersection(*(play[p] for p in main))) if main else []
    starts = [int(np.floor(t / BIN_S)) for t in sorted(rally_starts)]
    ref = next((b for b in starts if b in set(common)), common[0] if common else None)
    if ref is not None:
        near = [p for p in main if side[p][ref] == 0]
        far = [p for p in main if side[p][ref] == 1]
        at = {p: ref for p in main}
    else:
        at = {p: min(play[p]) for p in main}
        near = [p for p in main if side[p][at[p]] == 0]
        far = [p for p in main if side[p][at[p]] == 1]
    ids: dict[int, str] = {}
    for team, members, sign in (("A", near, -1.0), ("B", far, 1.0)):
        for k, p in enumerate(sorted(members, key=lambda p: (sign * xpos[p][at[p]], p))):
            ids[p] = f"{team}{k + 1}"
    owner = _team_side(main, ids, side, play)
    count = {"A": sum(v[0] == "A" for v in ids.values()), "B": sum(v[0] == "B" for v in ids.values())}
    by_pid = {p.pid: p for p in persons}
    warned: set[int] = set()
    for p in sorted((p for p in play if p not in ids), key=lambda p: (min(play[p]), p)):
        b0 = min(play[p])
        team = "A" if side[p][b0] == owner(b0) else "B"
        slot = _slot(p, team, ids, play, by_pid, app_lr, head_n, min_n, blind_gap)
        if slot is None:
            count[team] += 1
            slot = f"{team}{count[team]}"
            warned.add(p)
        ids[p] = slot
    return ids, play, _warnings(persons, ids, play, blind_gap, warned)


def _blocks(p: Person, head_n: int, before: float | None = None, first: bool = False):
    """Mean of the first (first=True) or of the last `head_n` descriptors of a person (before time `before`)."""
    apps = [(t, a) for tr in p.tracklets for t, a in zip(tr.times, tr.apps, strict=True) if a is not None]
    if before is not None:
        apps = [x for x in apps if x[0] < before]
    apps.sort(key=lambda x: x[0])
    sel = apps[:head_n] if first else apps[-head_n:]
    return (np.mean([a for _, a in sel], axis=0), len(sel)) if sel else (None, 0)


def _slot(p, team, ids, play, by_pid, app_lr, head_n, min_n, blind_gap) -> str | None:
    """L4 re-identification (F-M2-49, SPEC §5.4: one person never has two ids): the vacant slot of the team whose
    nearest earlier appearance block matches best (LR >= 1/20); without appearance on either side the vacant slot
    seen last, if the gap is <= `l2_blind_gap_s`. None -> a new id (substitute, or a possible returning player)."""
    from .appearance import hellinger

    t0 = by_pid[p].tracklets[0].start_t
    head, nh = _blocks(by_pid[p], head_n, first=True)
    best, blind = None, None
    for slot in sorted({v for v in ids.values() if v[0] == team}):
        members = [q for q, v in ids.items() if v == slot]
        if any(play[q] & play[p] for q in members):
            continue  # occupied while p plays
        before = [q for q in members if min(play[q]) < min(play[p])]
        if not before:
            continue
        last_t = (
            max(tr.end_t for q in before for tr in by_pid[q].tracklets if tr.start_t < t0)
            if any(tr.start_t < t0 for q in before for tr in by_pid[q].tracklets)
            else -np.inf
        )
        mean, n = (None, 0)
        for q in before:
            m_q, n_q = _blocks(by_pid[q], head_n, before=t0)
            if n_q > n:
                mean, n = m_q, n_q
        if app_lr is not None and head is not None and mean is not None and nh >= min_n and n >= min_n:
            lr = app_lr(hellinger(head, mean))
            if lr >= 1 / 20 and (best is None or lr > best[0]):
                best = (lr, slot)
        elif t0 - last_t <= blind_gap and (blind is None or last_t > blind[0]):
            blind = (last_t, slot)
    if best is not None:
        return best[1]
    return blind[1] if blind is not None else None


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
