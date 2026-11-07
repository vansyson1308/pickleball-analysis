"""L4 of player tracking (SPEC §5.4, docs/design/M2_identity.md): player ids.

- The 2 x `per_side` persons with the most playing time are the main players. Teams: their sides at the first rally
  start where they all play (else the first bin where they all play, else each one's side when he first plays):
  near = team A, far = team B; the right-hand court of each team = 1 (near: larger X first, far: smaller X first).
- Team side over time = the side where that team's main players are (it flips at end changes).
- Every other person who plays gets the next number of the team that owns his side when he first plays (A3, B3, ...),
  in order of first play. One person keeps one id for all his stints.
- Per team at most `per_side` players per bin (rank as the side cap).
- Warnings: L2 links without appearance after a long gap, and new ids that start after a blind gap
  (> `l2_blind_gap_s`) following the end of a player of the same team ("possible returning player").
"""

from __future__ import annotations

import numpy as np

from .persons import Person
from .roles import BIN_S, Roles


def assign_ids(
    persons: list[Person], roles: Roles, per_side: int, rally_starts: list[float], blind_gap: float
) -> tuple[dict[int, str], dict[int, set[int]], list[dict]]:
    """({pid: player_id}, {pid: player bins}, warnings)."""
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
    for p in sorted((p for p in play if p not in ids), key=lambda p: (min(play[p]), p)):
        b0 = min(play[p])
        a_side = owner(b0)
        team = "A" if side[p][b0] == a_side else "B"
        count[team] += 1
        ids[p] = f"{team}{count[team]}"
    bins = _team_cap(play, ids, roles, per_side)
    return ids, bins, _warnings(persons, ids, bins, blind_gap)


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


def _team_cap(play, ids, roles: Roles, per_side: int) -> dict[int, set[int]]:
    by: dict[tuple[int, str], list[tuple[tuple, int]]] = {}
    for p, bs in play.items():
        for k in bs:
            by.setdefault((k, ids[p][0]), []).append((roles.player[p][k], p))
    out: dict[int, set[int]] = {}
    for (k, _), members in by.items():
        for _, p in sorted(members, reverse=True)[:per_side]:
            out.setdefault(p, set()).add(k)
    return out


def _warnings(persons: list[Person], ids, bins, blind_gap: float) -> list[dict]:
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
        if int(pl[1:]) <= 2 or pid not in first:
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
