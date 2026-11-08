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

from dataclasses import dataclass, replace

import numpy as np

from .appearance import hellinger
from .persons import AppModel, L2Params, Person, _solve, link_terms, make_node
from .roles import BIN_S, Roles


@dataclass(frozen=True)
class L4Session:
    """L2's session state for L4 (S6): the same motion, appearance and side terms (`persons.link_terms`) with the
    session's motion model, appearance LR and decided end changes; `join_lr` = the LR a slot join needs (F-M2-49: a
    new slot only when the evidence says "different" by 1 / join_lr)."""

    prm: L2Params
    model: AppModel | None
    ctx: object | None
    join_lr: float = 20.0
    motion_gap: float = 5.0  # the motion LR counts for gaps shorter than this (`l4_motion_gap_s`)
    tie_per_s: float = 1e-3  # tie-break per second of gap (the most recently seen slot first)
    cut_blind: bool = False  # F-M2-57: also cut L2 persons at long blind links (no appearance on a side)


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
    session: L4Session | None = None,
    chains: bool = False,
) -> tuple[dict[int, str], dict[int, set[int]], list[dict]]:
    """({pid: player_id}, {pid: player bins}, warnings). `app_lr(h)` = appearance likelihood ratio same / different
    for a Hellinger distance h (L2's session calibration), None without one.

    Slots first (F-M2-49, SPEC §5.4: one person never has two ids): in order of first play every player-person joins
    the vacant slot (no member seen while he is) whose nearest earlier appearance block matches best (LR >= 1/20); without
    appearance on either side the vacant slot seen last on the same side if the gap <= `l2_blind_gap_s`; else he
    opens a new slot. Then the 2 x per_side slots with the most playing time are A1/A2/B1/B2 (SPEC rule), the
    others substitutes of the team owning their side. With `session` (S6) the slots are a min-cost path cover of the
    player-persons instead (`slot_cover`); with `chains` (F-M2-57) the persons are already the slot chains
    (`chain_persons`) and every player chain is its own slot (L4 only names them)."""
    play = {pid: set(b) for pid, b in roles.player.items() if b}
    if not play:
        return {}, {}, []
    by_pid = {p.pid: p for p in persons}
    side = {pid: dict(zip(roles.bins[pid].b.tolist(), roles.bins[pid].side.tolist(), strict=True)) for pid in play}
    xpos = {pid: dict(zip(roles.bins[pid].b.tolist(), roles.bins[pid].xy[:, 0].tolist(), strict=True)) for pid in play}
    slots: list[list[int]] = []
    slot_of: dict[int, int] = {}
    if chains:  # F-M2-57: one slot per chain (a substitute who comes on is a new chain, a new id)
        slots = [[p] for p in sorted(play, key=lambda p: (min(play[p]), p))]
        slot_of = {mem[0]: k for k, mem in enumerate(slots)}
    elif session is not None:  # S6: team-level path cover with L2's terms
        slots = slot_cover(sorted(play), by_pid, session, head_n, min_n)
        slot_of = {p: k for k, mem in enumerate(slots) for p in mem}
    for p in sorted(play, key=lambda p: (min(play[p]), p)) if session is None and not chains else []:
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


def chain_persons(
    persons: list[Person], ses: L4Session, head_n: int, min_n: int, split_s: float = float("inf")
) -> tuple[list[Person], dict]:
    """F-M2-57: the slot chains before L3. L2 persons are cut at internal gaps >= `split_s` where both sides have
    appearance (L2 decided those links in its window, with motion silent; the cover re-decides them globally with the
    same terms; blind links stay as L2 made them). One S6 path cover (`slot_cover`, L2's `link_terms`) over the
    segments; each chain is a candidate human and becomes one person (pid = its index) for L3 and L4.
    Returns (chain persons, {chain pid: [L2 pids]})."""
    segs: list[Person] = []
    origin: dict[int, int] = {}
    for p in persons:
        trs = sorted(p.tracklets, key=lambda tr: (tr.start_t, tr.tid))
        cur: list = []
        for tr in trs:
            if cur and tr.start_t - max(x.end_t for x in cur) >= split_s:
                _, na = _blocks_of(cur, head_n)
                _, nb = _blocks_of([x for x in trs if x.start_t >= tr.start_t], head_n, first=True)
                if (na >= min_n and nb >= min_n) or ses.cut_blind:
                    segs.append(
                        Person(len(segs), cur, p.warnings if not any(origin[q] == p.pid for q in origin) else [])
                    )
                    origin[segs[-1].pid] = p.pid
                    cur = []
            cur.append(tr)
        segs.append(Person(len(segs), cur, p.warnings if not any(origin[q] == p.pid for q in origin) else []))
        origin[segs[-1].pid] = p.pid
    by_pid = {p.pid: p for p in segs}
    chains = slot_cover(sorted(by_pid), by_pid, ses, head_n, min_n)
    out, members = [], {}
    for k, mem in enumerate(chains):
        trs = sorted((tr for q in mem for tr in by_pid[q].tracklets), key=lambda tr: (tr.start_t, tr.tid))
        out.append(Person(k, trs, [w for q in mem for w in by_pid[q].warnings]))
        members[k] = sorted({origin[q] for q in mem})
    return out, members


def slot_cover(pids: list[int], by_pid: dict, ses: L4Session, head_n: int, min_n: int) -> list[list[int]]:
    """S6 (F-M2-55): roster slots as one min-cost path cover of the player-persons, solved exactly (`persons._solve`).
    Fragments that are the same person tracked twice (time overlap, never seen apart, within 1 m) are one fragment.
    An edge P -> Q (P ends before Q starts) is "Q continues P's slot" with cost = L2's terms (`link_terms`, P's last
    tracklet end vs Q's first tracklet start): the motion LR for gaps < `l4_motion_gap_s` (QC: `l2_long_gap_s`; over
    longer gaps motion says nothing; 0 = off, see config), the appearance LR of Q's first block against P's last block, and the side prior under L2's decided end
    changes; C2 / C3 hard, no C1 bound (a player may return after any break), C4: a link without appearance on both
    sides needs gap <= `l2_blind_gap_s`. It exists when cost < log `join_lr`; objective sum(cost - log join_lr) + a
    tie-break per second of gap."""
    frags = _dup_groups(pids, by_pid)
    prm = replace(ses.prm, max_gap=float("inf"))
    k4 = float(np.log(ses.join_lr))
    trs = [sorted((tr for p in f for tr in by_pid[p].tracklets), key=lambda tr: tr.start_t) for f in frags]
    t0 = [tr[0].start_t for tr in trs]
    t1 = [max(x.end_t for x in tr) for tr in trs]
    ends, starts = {}, {}
    edges: dict[tuple[int, int], float] = {}
    for i in range(len(frags)):
        for j in range(len(frags)):
            if i == j or not t0[i] < t0[j] or not t1[i] < t1[j]:
                continue
            if t1[i] >= t0[j]:  # a short overlap without being seen apart: a split with a duplicate end
                c = _overlap_join_cost(frags[i], frags[j], trs[i], trs[j], by_pid, ses, head_n, min_n)
                if c is not None and c < k4:
                    edges[(i, j)] = c - k4
                continue
            if i not in ends:
                last = max(trs[i], key=lambda tr: tr.end_t)
                ends[i] = (make_node(-1, last, prm), _blocks_of(trs[i], head_n))
            if j not in starts:
                b = make_node(-1, trs[j][0], prm)
                b.head, b.head_n = _blocks_of(trs[j], head_n, first=True)
                starts[j] = b
            (a, app), b = ends[i], starts[j]
            t = link_terms(a, b, app, prm, ses.model, ses.ctx)
            if t is None or t.blind:
                continue
            cost = (t.motion if t.g < ses.motion_gap else 0.0) + t.app + t.side  # app = 0 without both blocks
            if cost < k4:
                edges[(i, j)] = cost - k4 + ses.tie_per_s * t.g
    links, _ = _solve(sorted({i for i, _ in edges}), sorted({j for _, j in edges}), edges) if edges else ({}, 0.0)
    nxt = {a: b for b, a in links.items()}
    out = []
    for i in range(len(frags)):
        if i in links:
            continue  # not a path head
        chain, k = [], i
        while k is not None:
            chain += frags[k]
            k = nxt.get(k)
        out.append(sorted(chain))
    return sorted(out, key=lambda mem: min(by_pid[q].tracklets[0].start_t for q in mem))


def _overlap_join_cost(fi, fj, tri, trj, by_pid, ses: L4Session, head_n: int, min_n: int) -> float | None:
    """Cost of Q continuing P when they overlap in time without being seen apart (`_overlap`) and are within 1 m at
    their common frames (or, with none, P's last sample before Q starts is within reach noise of Q's first): the
    appearance LR of Q's first block against P's last block before Q starts (motion says nothing about a split's
    duplicate end); None when they are apart."""
    p = Person(-1, [tr for q in fi for tr in by_pid[q].tracklets])
    q = Person(-1, [tr for r in fj for tr in by_pid[r].tracklets])
    if _overlap(p, q):
        return None
    if not _close_at_common_frames(p, q):
        t0 = trj[0].start_t
        prev = [(t, xy) for tr in tri for t, xy in zip(tr.times, tr.xy, strict=True) if t <= t0]
        if not prev:
            return None
        noise = ses.prm.noise + ses.prm.sigma_k * float(np.hypot(trj[0].sigma(0), 0.0))
        if float(np.hypot(*np.subtract(max(prev)[1], trj[0].xy[0]))) > noise + ses.prm.max_speed * (t0 - max(prev)[0]):
            return None
    a, na = _blocks_of([tr for tr in tri if tr.start_t < trj[0].start_t], head_n)
    b, nb = _blocks_of(trj, head_n, first=True)
    if ses.model is None or a is None or b is None or na < min_n or nb < min_n:
        return 0.0
    h = hellinger(a, b)
    return None if h > ses.model.reject else ses.model.cost(h)


def _blocks_of(trs, head_n: int, first: bool = False):
    apps = [(t, a) for tr in trs for t, a in zip(tr.times, tr.apps, strict=True) if a is not None]
    apps.sort(key=lambda x: x[0])
    sel = apps[:head_n] if first else apps[-head_n:]
    return (np.mean([a for _, a in sel], axis=0), len(sel)) if sel else (None, 0)


def _dup_groups(pids: list[int], by_pid: dict) -> list[list[int]]:
    """Union of persons that are one person tracked twice: overlapping in time, never seen apart (`_overlap`), and
    within 1 m on average at their common frames."""
    parent = {p: p for p in pids}

    def find(x):
        while parent[x] != x:
            x = parent[x]
        return x

    for i, p in enumerate(pids):
        for q in pids[i + 1 :]:
            a, b = by_pid[p], by_pid[q]
            if _span(a)[0] > _span(b)[1] or _span(b)[0] > _span(a)[1] or _overlap(a, b):
                continue
            if _close_at_common_frames(a, b):
                parent[find(q)] = find(p)
    groups: dict[int, list[int]] = {}
    for p in pids:
        groups.setdefault(find(p), []).append(p)
    return list(groups.values())


def _span(p: Person) -> tuple[float, float]:
    return p.tracklets[0].start_t, max(tr.end_t for tr in p.tracklets)


def _close_at_common_frames(a: Person, b: Person) -> bool:
    fa = {f: xy for tr in a.tracklets for f, xy in zip(tr.frames, tr.xy, strict=True)}
    d = [
        np.hypot(*(np.subtract(fa[f], xy)))
        for tr in b.tracklets
        for f, xy in zip(tr.frames, tr.xy, strict=True)
        if f in fa
    ]
    return bool(d) and float(np.mean(d)) <= 1.0


def detach_overlap_fragments(
    persons: list[Person], model: AppModel | None, head_n: int, min_n: int, max_s: float = 2.0
):
    """S6 invariant: two persons whose appearance says "same" (LR >= 20) but who are seen apart at the same time
    only through descriptor-less fragments <= `max_s` long are one person with a wrong fragment linked in: each such
    fragment is detached into a person of its own (no veto of the slot). Returns (persons, detached count)."""
    if model is None:
        return persons, 0
    nxt = max((p.pid for p in persons), default=-1) + 1
    out = list(persons)
    n = 0
    for p in persons:
        for q in persons:
            if p.pid >= q.pid or p not in out or q not in out:
                continue
            bad = _apart_pairs(p, q)
            if not bad:
                continue
            frag = set()
            for x, y in bad:
                cand = [z for z in (x, y) if z.app_n < min_n and z.end_t - z.start_t <= max_s]
                if not cand:
                    frag = None
                    break
                frag.add(id(cand[0]))
            if not frag:
                continue
            mp, np_ = _blocks_of([t for t in p.tracklets if id(t) not in frag], head_n)
            mq, nq = _blocks_of([t for t in q.tracklets if id(t) not in frag], head_n)
            if mp is None or mq is None or np_ < min_n or nq < min_n or model.cost(hellinger(mp, mq)) > -np.log(20.0):
                continue
            for owner in (p, q):
                keep = [t for t in owner.tracklets if id(t) not in frag]
                for t in owner.tracklets:
                    if id(t) in frag:
                        out.append(Person(nxt, [t]))
                        nxt += 1
                        n += 1
                owner.tracklets[:] = keep
    return [p for p in out if p.tracklets], n


def _time_pairs(a: Person, b: Person):
    """Tracklet pairs (x of a, y of b) that overlap in time, found by a sweep over start times."""
    ys = sorted(b.tracklets, key=lambda tr: tr.start_t)
    st = np.array([tr.start_t for tr in ys])
    me = np.maximum.accumulate([tr.end_t for tr in ys]) if ys else np.array([])
    for x in a.tracklets:
        hi = int(np.searchsorted(st, x.end_t, side="right"))
        lo = int(np.searchsorted(me, x.start_t, side="left"))  # every y before lo ends before x starts
        for y in ys[lo:hi]:
            if x.start_t <= y.end_t and y.start_t <= x.end_t:
                yield x, y


def _apart_pairs(a: Person, b: Person) -> list:
    """Tracklet pairs (x of a, y of b) seen apart at the same time (`_overlap`'s rule)."""
    out = []
    for x, y in _time_pairs(a, b):
        fx = {f: k for k, f in enumerate(x.frames)}
        d = [np.hypot(*(np.subtract(x.xy[fx[f]], y.xy[k]))) for k, f in enumerate(y.frames) if f in fx]
        if len(d) >= 9 and float(np.mean(d)) > 1.0:
            out.append((x, y))
    return out


def _join(p, slots, play, side, by_pid, app_lr, head_n, min_n, blind_gap, reach=(8.0, 0.35, 3.0, 5.0)) -> int | None:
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
    for x, y in _time_pairs(a, b):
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
