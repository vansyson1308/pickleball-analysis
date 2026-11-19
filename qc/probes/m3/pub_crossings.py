# ruff: noqa: E501  -- QC probe (QC-owned; ACCEPTANCE AC-3.5b on D-PUB): is every crossing of the net explained by a hit?
"""Usage (repo root):
    python qc/probes/m3/pub_crossings.py RUN_DIR qc/fixtures/pub/<id>_timeline.json [EVENTS_PARQUET] [--list]

Label-free recall check (no ground truth needed). In a rally the ball can only get from one side of the net to the other
by a paddle: after a bounce on side A, the next bounce on side B needs a hit by a player of side A in between. So:
  crossing   two consecutive `bounce` events (no other bounce between) on opposite sides of the net (|y - 6.7056| >= 0.5 m,
             inside the court +- 1 m), at most 4.0 s apart, outside intro (< 20 s), inserts, outros, overlays and
             end changes (+- 1 s), and not across a jump cut;
  explained  a `hit` lies between them, by a player standing on the first bounce's side at that moment;
  wrong side a hit lies between them but only by players of the other side (a hitter id or side error, or a volley that
             is not a crossing);
  unexplained no hit between them: a missed hit (or, less often, a false bounce — bounce precision 15/16 in QC's round-3 audit).
The share of crossings explained is a LOWER bound on hit recall inside rallies wherever bounces are found; it says nothing
about volleys (no bounce) or about precision — read it with QC's audit (QC_PROTOCOL §3b).
Checked: on the simulator's own truth (gt.hits + gt.bounces) every crossing is explained (1.000, both scenarios); on
e278744 QC judged 12 of 12 unexplained crossings of the two roster clips on a strobe: each is a missed paddle contact.
GATE (ACCEPTANCE AC-3.5b): explained >= 0.85 in pirates-orlando-men and pirates-daytona; pirates-women >= 0.53 (no
regression; 0.70 until 2026-11-16, moved to the M3b detector ledger).
A hit may not be emitted BECAUSE two bounces lie on opposite sides: the probe measures, it is not a rule to implement
(QC audits the frame and the hitter of emitted hits). With EVENTS_PARQUET (e.g. an earlier build's
events) the probe reads that file instead of RUN_DIR/events.parquet, for before/after comparisons.
Changed 2026-11-19 (round 5, QC + PM): a crossing the build does not explain is left out of the ratio when a player of the
first bounce's side has no players row in at least half its frames (out of frame at the near corners, or hidden): no contact
of his can be attributed in M3 (identity is frozen, so the build cannot move this). Reported as "hitter side unseen"; the
rally layer (M4) infers those shots, flagged as inferred. An explained crossing is never left out.
Corrected 2026-11-16 (round 4b): the first version excluded inserts and outros only; a promo overlay (pirate card,
orlando 186-194 s) made a ball-coloured blob that the build took for a bounce, so overlays, end changes and pairs across
a jump cut are now left out too (they are not rallies). Gates unchanged."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

NET_Y, SIDE_MIN, GAP_MAX = 6.7056, 0.5, 4.0
GATES = {"pirates-orlando-men": 0.85, "pirates-daytona": 0.85, "pirates-women": 0.53}  # explained >=
# pirates-women: 0.70 until 2026-11-16, now no regression on round 3 (0.559 - 0.03): the match ball is tracked in a median
# 0.47 of the frames between two bounces there (0.99 / 0.86 in the roster clips) — a detector limit, decided by the M3b ledger.

args = [a for a in sys.argv[1:] if not a.startswith("--")]
run = Path(args[0])
tl = json.loads(Path(args[1]).read_text(encoding="utf-8"))
ev = pd.read_parquet(args[2] if len(args) > 2 else run / "events.parquet")
pl = pd.read_parquet(run / "players.parquet")
skip = [
    (e["t0"], e["t1"])
    for e in tl["events"]
    if e["kind"] in ("insert", "outro", "overlay", "end_change") and e.get("t0") is not None
]
cuts = [e["t"] for e in tl["events"] if e["kind"] == "jump_cut" and e.get("t") is not None]


def excluded(t):
    return t < 20.0 or any(a - 1.0 <= t < b + 1.0 for a, b in skip)


pos = {pid: g.set_index("frame")[["y"]] for pid, g in pl.groupby("player_id")}
frames_of = {pid: np.sort(g.frame.to_numpy()) for pid, g in pl.groupby("player_id")}
fps = float(pl.frame.max() / pl.t.max()) if len(pl) and pl.t.max() > 0 else 30.0


def unseen_on_side(side_sign, f0, f1):
    """A player of this side has no players row in at least half the frames between the bounces (out of frame, or hidden):
    his contact cannot be attributed, whatever the build does. His side comes from his nearest rows within 10 s."""
    for pid, fr in frames_of.items():
        inside = int(((fr > f0) & (fr < f1)).sum())
        if inside >= 0.5 * max(f1 - f0 - 1, 1):
            continue
        near = fr[(fr > f0 - 10 * fps) & (fr < f1 + 10 * fps)]
        if not len(near):
            continue
        k = near[np.argmin(np.minimum(abs(near - f0), abs(near - f1)))]
        if np.sign(pos[pid].loc[k, "y"] - NET_Y) == side_sign:
            return True
    return False


def player_side(pid, frame):
    g = pos.get(pid)
    if g is None:
        return 0
    for k in (0, -1, 1, -2, 2, -4, 4):
        if frame + k in g.index:
            return int(np.sign(g.loc[frame + k, "y"] - NET_Y))
    return 0


b = ev[(ev.type == "bounce") & ev.x.between(-1.0, 7.096) & ev.y.between(-1.0, 14.41)].sort_values("frame")
b = b[[not excluded(t) for t in b.t]]
side = np.sign(b.y.to_numpy() - NET_Y) * (np.abs(b.y.to_numpy() - NET_Y) >= SIDE_MIN)
hits = ev[ev.type == "hit"].sort_values("frame")
rows = []
bb = b.reset_index(drop=True)
for i in range(len(bb) - 1):
    r0, r1, s0, s1 = bb.iloc[i], bb.iloc[i + 1], side[i], side[i + 1]
    if s0 == 0 or s1 == 0 or s0 == s1 or r1.t - r0.t > GAP_MAX or any(r0.t <= c < r1.t for c in cuts):
        continue
    h = hits[(hits.frame > r0.frame) & (hits.frame < r1.frame)]
    sides = [player_side(p, int(f)) for p, f in zip(h.player_id, h.frame, strict=True)]
    verdict = "explained" if s0 in sides else ("wrong side" if len(h) else "unexplained")
    if verdict != "explained" and unseen_on_side(s0, int(r0.frame), int(r1.frame)):
        verdict = "hitter side unseen"
    rows.append((int(r0.frame), int(r1.frame), round(float(r0.t), 2), round(float(r1.t - r0.t), 2), verdict))
df = pd.DataFrame(rows, columns=["bounce0", "bounce1", "t0", "dt", "verdict"])
c = df.verdict.value_counts().to_dict()
n = max(len(df) - c.get("hitter side unseen", 0), 1)
vid = tl.get("video_id", run.name)
print(
    f"{vid}: {len(b)} bounces on the court outside intro/inserts/outro; {len(df)} crossings (opposite sides, <= {GAP_MAX:g} s)"
)
print(
    f"  left out (a player of the hitting side has no players row: out of frame or hidden): {c.get('hitter side unseen', 0)}"
)
print(
    f"  explained {c.get('explained', 0)} = {c.get('explained', 0) / n:.3f}; wrong side {c.get('wrong side', 0)} = {c.get('wrong side', 0) / n:.3f}; "
    f"unexplained {c.get('unexplained', 0)} = {c.get('unexplained', 0) / n:.3f}  (of {n})"
)
if "--list" in sys.argv:
    print(df[df.verdict != "explained"].to_string(index=False))
if vid in GATES:
    ok = c.get("explained", 0) / n >= GATES[vid]
    print(f"GATE AC-3.5b (crossings explained >= {GATES[vid]}):", "PASS" if ok else "FAIL")
else:
    print("GATE AC-3.5b: no threshold for this clip (reported only)")
