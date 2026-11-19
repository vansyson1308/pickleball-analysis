# ruff: noqa: E501  -- QC probe (QC-owned; ACCEPTANCE M3 round 7 on D-PUB): do the decoded rallies obey the serve rules?
"""Usage (repo root):
    python qc/probes/m3/pub_rallies.py RUN_DIR qc/fixtures/pub/<id>_timeline.json

Label-free structure checks of `rallies.parquet` + `events.parquet` (added 2026-11-19, round 6 verdict). A pickleball rally
starts with a serve: a paddle contact by a player behind his own baseline (USAP 4.A), and the served ball must land beyond the
non-volley zone of the diagonal service court on the other side before anyone hits it (USAP 4.M, 7.A two-bounce rule).
Per rally outside intro / inserts / outros / overlays / end changes:
  serve from behind  the rally's first event is a `hit` whose hitter stands within 0.5 m of, or behind, his baseline;
  serve lands        the first `bounce` after it is on the other side, beyond the NVZ (|y - net| > 2.1336 m), before any
                     other hit (a missed far bounce makes this fail too: read it as a lower bound);
  events outside     `hit` / `bounce` events outside every rally (SPEC v2.10: dead time emits nothing — must be 0);
  duration           p50 / p90 / max of the rally durations; dead share = 1 - (time in rallies / clip time after intro).
These measure rule consistency, not truth: a rally that starts at a dead-time feed shot from the baseline passes the first check.
GATE (ACCEPTANCE M3 round 7): serve from behind >= 0.90 of the rallies in pirates-orlando-men and pirates-daytona; events
outside rallies = 0; serve lands reported."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

L, NET, NVZ = 13.4112, 6.7056, 2.1336
GATES = {"pirates-orlando-men": 0.90, "pirates-daytona": 0.90}

run = Path(sys.argv[1])
tl = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
skip = [
    (e["t0"], e["t1"])
    for e in tl["events"]
    if e["kind"] in ("insert", "outro", "overlay", "end_change") and e.get("t0") is not None
]


def excluded(t):
    return t < 20.0 or any(a - 1.0 <= t < b + 1.0 for a, b in skip)


ra = pd.read_parquet(run / "rallies.parquet")
ev = pd.read_parquet(run / "events.parquet").sort_values("frame")
ev = ev[ev.type.isin(["hit", "bounce"])]
pl = pd.read_parquet(run / "players.parquet")
by = {p: g.set_index("frame") for p, g in pl.groupby("player_id")}


def y_of(pid, frame):
    g = by.get(pid)
    if g is None or not len(g):
        return np.nan
    k = g.index[np.argmin(np.abs(g.index.to_numpy() - frame))]
    return float(g.loc[k, "y"]) if abs(k - frame) <= 10 else np.nan


inside = np.zeros(len(ev), bool)
n = behind = lands = 0
dur = []
for r in ra.itertuples():
    m = (ev.t >= r.t_start - 1e-6).to_numpy() & (ev.t <= r.t_end + 1e-6).to_numpy()
    inside |= m
    if excluded(r.t_start):
        continue
    e = ev[m]
    if not len(e):
        continue
    n += 1
    dur.append(r.t_end - r.t_start)
    f = e.iloc[0]
    if f.type != "hit":
        continue
    y = y_of(f.player_id, int(f.frame))
    if not np.isfinite(y) or not (y < 0.5 or y > L - 0.5):
        continue
    behind += 1
    rest = e.iloc[1:]
    nxt = rest.iloc[0] if len(rest) else None
    if (
        nxt is not None
        and nxt.type == "bounce"
        and np.sign(nxt.y - NET) == -np.sign(y - NET)
        and abs(nxt.y - NET) > NVZ
    ):
        lands += 1
out = int((~inside).sum())
t_all = float(pl.t.max() - 20.0) if len(pl) else float("nan")
t_in = float(sum(r.t_end - r.t_start for r in ra.itertuples() if not excluded(r.t_start)))
vid = tl.get("video_id", run.name)
nn = max(n, 1)
q = np.percentile(dur, [50, 90, 100]) if dur else [np.nan] * 3
print(f"{vid}: {n} rallies (of {len(ra)}) outside intro/inserts/outros/overlays/end changes")
print(
    f"  serve from behind the baseline {behind} = {behind / nn:.3f}; serve lands beyond the NVZ on the other side {lands} = {lands / nn:.3f}"
)
print(
    f"  hit/bounce events outside every rally: {out}; duration p50 {q[0]:.1f} s, p90 {q[1]:.1f} s, max {q[2]:.1f} s; dead share {1 - t_in / t_all:.2f}"
)
if vid in GATES:
    ok = behind / nn >= GATES[vid] and out == 0
    print(f"GATE round 7 (serve from behind >= {GATES[vid]}, no event outside a rally):", "PASS" if ok else "FAIL")
else:
    print("GATE round 7: no threshold for this clip (reported only)")
