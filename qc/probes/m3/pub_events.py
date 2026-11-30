# ruff: noqa: E501  -- QC probe (QC-owned; ACCEPTANCE AC-3.5 on D-PUB): are the events possible?
"""Usage (repo root):
    python qc/probes/m3/pub_events.py RUN_DIR qc/fixtures/pub/<id>_timeline.json [qc/fixtures/pub/<id>_ball_gt.json]

Label-free checks of the `events` table of a run (no ground truth needed; every clip can be read):
  reach     for every `hit`: the distance, in the image and scaled to metres at the hitter's depth, between the event
            pixel and the hitter's body axis (foot point to 1.8 m above it, both projected with the run's camera).
            A paddle contact is within about 1.5 m of the body axis; "far" = more than 2.0 m, "no row" = the hitter has
            no players row within 2 frames of the event. A far hit is not a contact by that player, whatever else it is.
  depth     for every `hit` with a detection box at the event: box size / the size a 74 mm ball has at the hitter's depth.
            Boxes run large (blur, padding: median 1.4-1.5 on true hits); a ratio below 0.5 means the ball is far behind
            the hitter - another court's ball seen past him, or a far player's contact given to a near player.
  dead      events while the hitter side is not playing cannot be told without rallies; reported instead: hits per minute
            and the share of hits within 1.0 s after a previous hit by the SAME player (ball handling: bouncing the ball
            on the paddle or the floor before a serve).
  inserts   events inside the timeline's `insert` / `outro` intervals (the court is not on screen / not a game).
With a ball fixture: for every kink of QC's own labelled ball path (direction change >= 35 deg) whether the build has an event
within +-3 frames (clean-flight anchors only: the ball is visible on both sides of the contact, so this over-states recall).
GATE (ACCEPTANCE AC-3.5a, M3 round 4): far hits <= 0.02 of the hits, hits without a players row <= 0.02, hits whose ball
is behind the hitter (size ratio < 0.5) <= 0.03 of the hits that have a box, in every clip; no event inside an insert."""

import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from pickleball_analysis.calib.camera import Camera

FAR_M, FAR_MAX, NOROW_MAX, BODY_M = 2.0, 0.02, 0.02, 1.8
BALL_M, BEHIND_RATIO, BEHIND_MAX = 0.074, 0.5, 0.03

run = Path(sys.argv[1])
tl = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
info = json.loads((run / "run.json").read_text(encoding="utf-8"))
cam = Camera.from_dict(info["manual_camera"]) if info.get("manual_camera") else None
ev = pd.read_parquet(run / "events.parquet")
pl = pd.read_parquet(run / "players.parquet")
hits = ev[ev.type == "hit"].reset_index(drop=True)
bounces = ev[ev.type == "bounce"]
by = {pid: g.set_index("frame") for pid, g in pl.groupby("player_id")}
clip_min = float(pl.t.max() - pl.t.min()) / 60.0 if len(pl) else float("nan")


boxes: dict = {}
for h in hits.itertuples():
    for k in range(-2, 3):
        boxes.setdefault(int(h.frame) + k, [])
with gzip.open(run / "detections.jsonl.gz", "rt") as fh:
    for line in fh:
        d = json.loads(line)
        if d["frame"] in boxes:
            boxes[d["frame"]] = d["balls"]


def scale_at(row):
    """Pixels per metre at the player's depth (vertical, from the run's camera)."""
    foot, head = cam.project(np.array([[row.x, row.y, 0.0], [row.x, row.y, BODY_M]]))
    return foot, head, np.hypot(*(head - foot)) / BODY_M


def size_ratio(frame, uv, scale):
    best = None
    for k in (0, -1, 1, -2, 2):
        for q in boxes.get(frame + k, []):
            dd = np.hypot((q[0] + q[2]) / 2 - uv[0], (q[1] + q[3]) / 2 - uv[1])
            if dd <= 25 + 15 * abs(k) and (best is None or dd < best[0]):
                best = (dd, (q[2] - q[0] + q[3] - q[1]) / 2)
    return float("nan") if best is None else best[1] / (scale * BALL_M)


def body_distance_m(uv, row):
    """Image distance from the event pixel to the body axis foot->head of the player, in metres at the player's depth."""
    foot, head, scale = scale_at(row)
    if not np.isfinite(scale) or scale < 1e-6:
        return float("nan")
    ab, ap = head - foot, np.asarray(uv) - foot
    s = float(np.clip(np.dot(ap, ab) / np.dot(ab, ab), 0.0, 1.0))
    return float(np.hypot(*(ap - s * ab)) / scale)


dist, norow, ratio = [], 0, []
for h in hits.itertuples():
    a = json.loads(h.attrs)
    rows = by.get(h.player_id)
    row = None
    if rows is not None:
        for k in (0, -1, 1, -2, 2):
            if h.frame + k in rows.index:
                row = rows.loc[h.frame + k]
                break
    if row is None or cam is None:
        norow += 1
        dist.append(np.nan)
        continue
    dist.append(body_distance_m((a["u"], a["v"]), row))
    ratio.append(size_ratio(int(h.frame), (a["u"], a["v"]), scale_at(row)[2]))
ratio = np.array(ratio)
ratio = ratio[np.isfinite(ratio)]
behind = float((ratio < BEHIND_RATIO).mean()) if len(ratio) else 0.0
dist = np.array(dist)
ok = np.isfinite(dist)
far = int((dist[ok] > FAR_M).sum())
n = max(len(hits), 1)

same = 0
last = {}
for h in hits.sort_values("frame").itertuples():
    if h.player_id in last and h.t - last[h.player_id] <= 1.0:
        same += 1
    last[h.player_id] = h.t
skip = [
    (e["kind"], e["t0"], e["t1"]) for e in tl["events"] if e["kind"] in ("insert", "outro") and e.get("t0") is not None
]
tt = ev[ev.type.isin(["hit", "bounce"])].t.to_numpy()
inside = {f"{k} {a:g}-{b:g}s": int(((tt >= a) & (tt < b)).sum()) for k, a, b in skip}

vid = tl.get("video_id", run.name)
print(
    f"{vid}: {len(hits)} hits, {len(bounces)} bounces in {clip_min:.1f} min ({len(hits) / clip_min:.0f} hits per minute)"
)
print(
    f"  hits per player {hits.player_id.value_counts(dropna=False).to_dict()}; without a player id {int(hits.player_id.isna().sum())}"
)
q = np.percentile(dist[ok], [50, 90, 99]) if ok.any() else [np.nan] * 3
print(
    f"  reach: median {q[0]:.2f} m, p90 {q[1]:.2f} m, p99 {q[2]:.2f} m; far (> {FAR_M:g} m) {far} = {far / n:.3f}; "
    f"no players row {norow} = {norow / n:.3f}"
)
print(
    f"  depth: {len(ratio)} hits with a box; size ratio median {np.median(ratio) if len(ratio) else float('nan'):.2f}; "
    f"ball behind the hitter (ratio < {BEHIND_RATIO:g}) {behind:.3f}"
)
print(f"  same player again within 1.0 s: {same} = {same / n:.3f} of the hits")
print(f"  events inside {inside}")

if len(sys.argv) > 3:
    gt = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    C = {int(f): np.array(c) for f, c in gt["centres"].items()}
    evs = ev[ev.type.isin(["hit", "bounce"])]
    found, total, lines = 0, 0, []
    for w in gt["windows"]:
        fs = [f for f in range(w["frame0"], w["frame1"] + 1) if f in C]
        cand = []
        for f in fs:
            pre = [g for g in fs if f - 5 <= g < f]
            post = [g for g in fs if f < g <= f + 5]
            if len(pre) < 3 or len(post) < 3:
                continue

            def vel(gs):
                t = np.array(gs, float)
                P = np.array([C[g] for g in gs])
                return np.linalg.lstsq(np.c_[t - t.mean(), np.ones(len(t))], P, rcond=None)[0][0]

            v0, v1 = vel([*pre, f]), vel([f, *post])
            s0, s1 = np.hypot(*v0), np.hypot(*v1)
            if max(s0, s1) < 2.0:
                continue
            ang = np.degrees(np.arccos(np.clip(np.dot(v0, v1) / (s0 * s1 + 1e-9), -1, 1)))
            dv = np.hypot(*(v1 - v0))
            if ang >= 35 and dv >= 3.0:
                cand.append((dv, f))
        kept = []
        for c in sorted(cand, reverse=True):
            if all(abs(c[1] - k[1]) > 6 for k in kept):
                kept.append(c)
        for _, f in sorted(kept, key=lambda c: c[1]):
            near = evs[(evs.frame - f).abs() <= 3]
            total += 1
            found += len(near) > 0
            lines.append(
                f"    {w['t0']:>4} s {w.get('kind', 'flight'):11s} frame {f}: "
                + (
                    ", ".join(
                        f"{r.type} {r.player_id if r.type == 'hit' else ''} ({int(r.frame) - f:+d})"
                        for r in near.itertuples()
                    )
                    or "no event within 3 frames"
                )
            )
    print(f"  anchors (kinks of QC's labelled ball paths): event within 3 frames for {found} of {total}")
    print("\n".join(lines))

fails = []
if far / n > FAR_MAX:
    fails.append(f"far hits {far / n:.3f} > {FAR_MAX}")
if norow / n > NOROW_MAX:
    fails.append(f"hits without a players row {norow / n:.3f} > {NOROW_MAX}")
if behind > BEHIND_MAX:
    fails.append(f"ball behind the hitter {behind:.3f} > {BEHIND_MAX}")
ins = sum(v for k, v in inside.items() if k.startswith("insert"))
if ins:
    fails.append(f"{ins} events inside an insert")
print("GATE AC-3.5a (possible contacts):", "PASS" if not fails else "FAIL — " + "; ".join(fails))
