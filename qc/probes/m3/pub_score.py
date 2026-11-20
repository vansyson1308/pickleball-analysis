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
change; pirates-women reported."""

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
if vid in GATES:
    g = GATES[vid]
    ok = sum(matched) / n >= g[0] and one >= g[1] and sum(dead) / n <= g[2]
    print(
        f"GATE round 8 (end matched >= {g[0]}, one per point >= {g[1]}, dead after <= {g[2]}):",
        "PASS" if ok else "FAIL",
    )
else:
    print("GATE round 8: no threshold for this clip (reported only)")
