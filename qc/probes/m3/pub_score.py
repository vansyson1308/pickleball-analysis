# ruff: noqa: E501  -- QC probe (QC-owned; ACCEPTANCE M3 round 8 on D-PUB): do the decoded rallies end where the score changes?
"""Usage (repo root):
    python qc/probes/m3/pub_score.py RUN_DIR qc/fixtures/pub/<id>_timeline.json qc/fixtures/pub/<id>_score.json [--list]

Label-free referee of rally segmentation (added 2026-11-20, round 7 verdict). The edited videos show the score in an overlay
the editor updates when a rally ends (`qc/tools/score_changes.py` -> `<id>_score.json`, one time per change). A change c
outside intro / inserts / outros / overlays / end changes (+-1 s) marks the end of one true rally; the next true rally starts
with a serve after it. Per clip (pirates-daytona, pirates-women; Orlando's board is a physical one, updated by hand):
  end matched     a decoded rally ends within [c - 3 s, c + 2 s]  (the true end, as the editor saw it);
  one per point   between two consecutive valid changes with no cut / insert / overlay / end change between them, exactly
                  one decoded rally starts (0 = a point missed or merged into its neighbour, >= 2 = a point split or a dead-
                  time stretch decoded as a rally);
  dead after      hit / bounce events in (c + 1 s, c + 4 s): the seconds right after a point are dead time (a serve inside
                  4 s of the score change was not seen on these clips), so every event there is a dead-time event;
  live after      decoded rallies still live at c + 2 s (a rally that runs on into the dead time after the point).
These are referee numbers, not truth for every rally: the editor's update can lag, and an edited cut can hide a point.
The product must never read the score overlay (club footage has none).
QC check of the referee (2026-11-20): at 8 changes (4 Daytona, 4 women) the rally ends 0-2 s before the change and the players
walk or collect the ball 1-4 s after it.
GATE (ACCEPTANCE M3 round 8): pirates-daytona: end matched >= 0.85, one per point >= 0.80, dead after <= 0.10 events per
change; pirates-women reported.

Winner per point (added 2026-11-23, M4 round 1 verdict; ACCEPTANCE M4): the fixture's `states` (QC read the overlay by eye
after every change) give each change's outcome. Side-out scoring: the serving team's score + 1 = it won the rally, a second
server or a side out = it lost; rally scoring: the team whose score went up won. Changes with no state change (graphics) or
more than one point are skipped. The point's decoded rally is the last one ending in (c' + 2 s, c + 2 s], c' the change
before (a split point is judged by its last rally; a point the build inferred without a decoded rally counts like any row):
  winner         its `winner_team` is the overlay's winner, over every point with an outcome (no rally or no winner = wrong);
  winner | ended  the same over the points whose rally was found and given a winner;
  server         (side-out clips with `player_ids`) the first decoded rally starting in the point's window is served by the
                 player the overlay names (states before the change), over the points with a decoded server.
Team letters: `player_ids` (by eye, see the fixture) where the clip has a roster; otherwise (pirates-women, no roster) the
rally-scoring serve rule maps the build's letters to the overlay's teams per run - the winner of a point serves the next one -
by the majority over the decoded servers (printed with its agreement; the winner measure is then reported, never gated)."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

GATES = {"pirates-daytona": (0.85, 0.80, 0.10)}  # pirates-women reported (the hard clip, as for crossings)

run = Path(sys.argv[1])
tl = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
sc = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
vid = sc.get("video_id", run.name)
spans = [
    (e["t0"], e["t1"])
    for e in tl["events"]
    if e["kind"] in ("intro", "insert", "outro", "overlay", "end_change") and e.get("t0") is not None
]
cuts = [e["t"] for e in tl["events"] if e["kind"] == "jump_cut"]


def bad(t):
    return t < 20.0 or any(a - 1.0 <= t <= b + 1.0 for a, b in spans)


def broken(t0, t1):  # an edit between two changes: the points between them are not all on screen
    return any(t0 < c < t1 for c in cuts) or any(a < t1 and b > t0 for a, b in spans)


ra = pd.read_parquet(run / "rallies.parquet")
ev = pd.read_parquet(run / "events.parquet")
ev = ev[ev.type.isin(["hit", "bounce"])]
ch = [c for c in sc["changes_s"] if not bad(c)]
ends, starts = ra.t_end.to_numpy(), ra.t_start.to_numpy()
matched = [bool(((ends >= c - 3.0) & (ends <= c + 2.0)).any()) for c in ch]
dead = [int(((ev.t > c + 1.0) & (ev.t < c + 4.0)).sum()) for c in ch]
live = [bool(((starts < c + 2.0) & (ends > c + 2.0)).any()) for c in ch]
per, rows = [], []
for c0, c1 in zip(ch[:-1], ch[1:], strict=False):
    if broken(c0, c1):
        continue
    k = int(((starts > c0 + 1.0) & (starts < c1 - 1.0)).sum())  # starts within the point's window
    per.append(k)
    rows.append((c0, c1, k))
n = max(len(ch), 1)
one = float(np.mean([k == 1 for k in per])) if per else float("nan")
print(f"{vid}: {len(ch)} score changes outside intro/inserts/outros/overlays/end changes; {len(per)} unbroken points")
print(f"  end matched (decoded rally end within -3/+2 s): {sum(matched)} = {sum(matched) / n:.3f}")
print(
    f"  one rally per point: {sum(k == 1 for k in per)} = {one:.3f}  (none {sum(k == 0 for k in per)}, two or more {sum(k >= 2 for k in per)})"
)
print(
    f"  dead after (events 1-4 s after the change): {sum(dead)} = {sum(dead) / n:.2f} per change; rallies live 2 s after the change: {sum(live)}"
)
if "--list" in sys.argv:
    for c, m, d, lv in zip(ch, matched, dead, live, strict=True):
        print(f"    change {c:7.1f}  end {'ok' if m else '--'}  dead events {d}  {'LIVE after' if lv else ''}")
    for c0, c1, k in rows:
        if k != 1:
            print(f"    point {c0:7.1f} .. {c1:7.1f}: {k} decoded rally starts")
states = sc.get("states")
if states:
    fmt = sc.get("format", {}).get("scoring", "sideout")
    tm = sc["teams"]
    team_of = {n: t for t, ns in tm.items() for n in ns}
    allc = sc["changes_s"]
    outcome = {}  # change time -> overlay winner team (fixture letters)
    for i, c in enumerate(allc):
        s0, s1 = states[i], states[i + 1]
        d = (s1[0] - s0[0], s1[1] - s0[1])
        if fmt == "rally":
            if d in ((1, 0), (0, 1)):
                outcome[c] = "A" if d == (1, 0) else "B"
        elif list(s0) != list(s1):
            serving = team_of[s0[2]]
            other = "B" if serving == "A" else "A"
            gain = d[0] if serving == "A" else d[1]
            outcome[c] = serving if gain == 1 else other
    pts = [c for c in ch if c in outcome]
    ids = sc.get("player_ids")
    if ids:
        letter = {t: {ids[n][0] for n in ns} for t, ns in tm.items()}
        assert all(len(v) == 1 for v in letter.values()), letter
        to_fix = {next(iter(v)): t for t, v in letter.items()}  # build letter -> fixture letter
        how = "roster ids (fixture player_ids)"
    else:  # rally scoring: the winner of the point at change c serves the first rally starting after it
        votes = []
        for c in pts:
            nxt = [c1 for c1 in allc if c1 > c]
            hi = nxt[0] if nxt else np.inf
            q = ra[(ra.t_start > c) & (ra.t_start < hi) & ra.server_id.notna()]
            if len(q):
                votes.append((str(q.iloc[0].server_id)[0], outcome[c]))
        same = sum(b == f for b, f in votes)
        to_fix = {"A": "A", "B": "B"} if same >= len(votes) - same else {"A": "B", "B": "A"}
        how = f"serve rule, {max(same, len(votes) - same)} of {len(votes)} decoded serves agree"
    ok_w, ended, ok_e, srv = 0, 0, 0, []
    wrong = []
    for c in pts:
        i = allc.index(c)
        lo = allc[i - 1] + 2.0 if i else -np.inf
        m = ra[(ra.t_end > lo) & (ra.t_end <= c + 2.0)].sort_values("t_end")
        w = m.iloc[-1].winner_team if len(m) else None
        got = to_fix.get(str(w)) if isinstance(w, str) and w in to_fix else None
        if got is not None:
            ended += 1
            ok_e += got == outcome[c]
        ok_w += got == outcome[c]
        if got != outcome[c]:
            wrong.append((c, outcome[c], got))
        if ids and fmt == "sideout":
            i = allc.index(c)
            lo = allc[i - 1] if i else 0.0
            q = ra[(ra.t_start > lo + 1.0) & (ra.t_start < c - 1.0) & ra.server_id.notna()]
            if len(q) and not broken(lo, c):
                srv.append(str(q.iloc[0].server_id) == ids[states[i][2]])
    npt = max(len(pts), 1)
    print(
        f"  winner per point ({fmt} scoring; team letters by {how}): {ok_w} / {len(pts)} = {ok_w / npt:.3f}; "
        f"given the point's rally ended with a winner: {ok_e} / {ended} = {ok_e / max(ended, 1):.3f}"
    )
    if srv:
        print(
            f"  server named by the overlay serves the point's first decoded rally: {sum(srv)} / {len(srv)} = {np.mean(srv):.3f}"
        )
    if "--list" in sys.argv:
        for c, f, g in wrong:
            print(f"    point ending {c:7.1f}: overlay winner {f}, build {g or 'none'}")
if vid in GATES:
    g = GATES[vid]
    ok = sum(matched) / n >= g[0] and one >= g[1] and sum(dead) / n <= g[2]
    print(
        f"GATE round 8 (end matched >= {g[0]}, one per point >= {g[1]}, dead after <= {g[2]}):",
        "PASS" if ok else "FAIL",
    )
else:
    print("GATE round 8: no threshold for this clip (reported only)")
