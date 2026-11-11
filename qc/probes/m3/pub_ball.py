# ruff: noqa: E501  -- QC probe (QC-owned; ACCEPTANCE AC-3.0 on D-PUB): is the `ball` table the match ball?
"""Usage (repo root):
    python qc/probes/m3/pub_ball.py RUN_DIR qc/fixtures/pub/<id>_ball_gt.json qc/fixtures/pub/<id>_timeline.json [--windows]

Ledger on the labelled frames (radius R = fixture `radius_px`, source pixels):
  B1 detector   the saved detections offer a ball candidate within R of the label — at confidence >= 0.25 (what the
                detector reported until M3 round 1) and at any stored confidence (round 2 stores the faint ones too);
  ceiling       B1 (any confidence) plus labelled frames between two B1 frames <= 8 frames apart whose linear
                interpolation is within R;
  B2 track      the run's `ball` table has a row within R (correct) / a row farther than R (wrong place) / no row.
The ledger is printed by window kind: `flight` (the match ball in play), `near_camera` (the match ball within ~1.6 m of
the lens or at a player's legs next to the camera: the detector rarely sees it — a detector limit, reported), `second_ball`
(the match ball is visible while another court's ball is in flight: AC-3.0b, round 3), and for all windows.
Hazards over the whole clip:
  static        share of `ball` rows within R of a fixture `static_candidates` place (a fixture, never the match ball);
  insert/outro  `ball` rows inside the timeline's `insert` and `outro` intervals — reported, gated with the rallies (M4);
  size          `det` rows on a detection box larger than 130 px. (Corrected 2026-11-12: the first version said 60 px;
                the match ball near the lens is 55-80 px in 608 detections of `pirates-orlando-men`. Graphics are 240 px.)
GATE lines (ACCEPTANCE AC-3.0 on D-PUB):
  AC-3.0c  `flight` windows       orlando correct >= 0.92, wrong <= 0.03; daytona correct >= 0.93, wrong <= 0.04;
                                  in both, correct >= B1(any confidence) - 0.02 (the track loses nothing the detector offers)
  AC-3.0b  `flight` + `second_ball` (round 3)   orlando as AC-3.0c; daytona correct >= 0.90, wrong <= 0.05
  all: rows on a static place <= 0.01, no det row on a box > 130 px.
(AC-3.0a, all windows, was the round-1 gate on the sample of that day; from 2026-11-12 the sample is read by kind.)"""

import gzip
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

GATES = {  # video_id: {gate: (correct >=, wrong place <=)}
    "pirates-orlando-men": {"c": (0.92, 0.03), "b": (0.92, 0.03)},
    "pirates-daytona": {"c": (0.93, 0.04), "b": (0.90, 0.05)},
}
STATIC_MAX, BIG_PX, GAP, CONFIDENT = 0.01, 130.0, 8, 0.25

args = [a for a in sys.argv[1:] if not a.startswith("--")]
run = Path(args[0])
gt = json.loads(Path(args[1]).read_text(encoding="utf-8"))
tl = json.loads(Path(args[2]).read_text(encoding="utf-8"))
R = float(gt["radius_px"])
lab = {int(f): c for f, c in gt["centres"].items()}
ball = pd.read_parquet(run / "ball.parquet").dropna(subset=["u", "v"])
assert not ball.frame.duplicated().any(), "ball table: more than one row per frame"
row = {int(r.frame): (r.u, r.v, r.source) for r in ball.itertuples()}

det, big_frames, n_boxes, n_frames_det = {}, set(), 0, 0
with gzip.open(run / "detections.jsonl.gz", "rt") as fh:
    for line in fh:
        d = json.loads(line)
        f = d["frame"]
        n_frames_det += 1
        n_boxes += len(d["balls"])
        if f in lab:
            det[f] = [((q[0] + q[2]) / 2, (q[1] + q[3]) / 2, q[4]) for q in d["balls"]]
        r = row.get(f)
        if r is not None and r[2] == "det":
            for q in d["balls"]:
                if (
                    max(q[2] - q[0], q[3] - q[1]) > BIG_PX
                    and math.hypot((q[0] + q[2]) / 2 - r[0], (q[1] + q[3]) / 2 - r[1]) <= 2.0
                ):
                    big_frames.add(f)

b1, b1_conf = {}, set()
for f, (u, v) in lab.items():
    dd = [(math.hypot(a - u, b - v), (a, b), c) for a, b, c in det.get(f, [])]
    near = [x for x in dd if x[0] <= R]
    if near:
        b1[f] = min(near)[1]
        if max(x[2] for x in near) >= CONFIDENT:
            b1_conf.add(f)
bridged, okf = set(b1), sorted(b1)
for a, b in zip(okf[:-1], okf[1:], strict=True):
    if 1 < b - a <= GAP + 1:
        for f in range(a + 1, b):
            if f in lab:
                t = (f - a) / (b - a)
                p = (b1[a][0] + t * (b1[b][0] - b1[a][0]), b1[a][1] + t * (b1[b][1] - b1[a][1]))
                if math.hypot(p[0] - lab[f][0], p[1] - lab[f][1]) <= R:
                    bridged.add(f)

res = []
for w in gt["windows"]:
    for f in range(w["frame0"], w["frame1"] + 1):
        if f not in lab:
            continue
        r = row.get(f)
        d = math.hypot(r[0] - lab[f][0], r[1] - lab[f][1]) if r else float("nan")
        res.append((w["t0"], w.get("kind", "flight"), f, f in b1_conf, f in b1, f in bridged, d))
res = pd.DataFrame(res, columns=["window_t0", "kind", "frame", "b1_conf", "b1", "ceiling", "track_px"])


def ledger(df):
    return {
        "n": len(df),
        "b1_conf": df.b1_conf.mean(),
        "b1": df.b1.mean(),
        "ceiling": df.ceiling.mean(),
        "correct": (df.track_px <= R).mean(),
        "wrong": (df.track_px > R).mean(),
        "missing": df.track_px.isna().mean(),
    }


uv = ball[["u", "v"]].to_numpy()
static = np.zeros(len(ball), bool)
for s in gt.get("static_candidates", []):
    static |= np.hypot(uv[:, 0] - s["u"], uv[:, 1] - s["v"]) <= R
t = ball.t.to_numpy()
skip = [(e["kind"], e["t0"], e["t1"]) for e in tl["events"] if e["kind"] in ("insert", "outro")]
inside = {f"{k} {a:g}-{b:g}s": int(((t >= a) & (t < b)).sum()) for k, a, b in skip}

vid = gt["video_id"]
parts = {
    "flight": res[res.kind == "flight"],
    "near_camera": res[res.kind == "near_camera"],
    "second_ball": res[res.kind == "second_ball"],
    "flight+second": res[res.kind.isin(["flight", "second_ball"])],
    "all windows": res,
}
print(
    f"{vid}: {len(res)} labelled frames in {len(gt['windows'])} windows, R = {R:g} px; stored ball boxes per frame {n_boxes / max(n_frames_det, 1):.2f}"
)
L = {}
for name, df in parts.items():
    if not len(df):
        continue
    L[name] = x = ledger(df)
    print(
        f"  {name:14s} n {x['n']:3d} | B1 conf>=0.25 {x['b1_conf']:.3f}, any {x['b1']:.3f}, ceiling {x['ceiling']:.3f}"
        f" | track correct {x['correct']:.3f}  wrong place {x['wrong']:.3f}  missing {x['missing']:.3f}"
    )
print(
    f"  ball rows {len(ball)} ({ball.frame.nunique() / max(n_frames_det, 1):.3f} of the clip); source {ball.source.value_counts().to_dict()}; segments {ball.segment_id.nunique()}"
)
print(
    f"  hazards: rows on a static place {static.mean():.3f}; rows inside {inside} (reported); det rows on a box > {BIG_PX:g} px: {len(big_frames)}"
)
if "--windows" in sys.argv:
    g = res.groupby(["window_t0", "kind"]).agg(
        n=("frame", "size"),
        b1_conf=("b1_conf", "mean"),
        b1=("b1", "mean"),
        correct=("track_px", lambda s: (s <= R).mean()),
        wrong=("track_px", lambda s: (s > R).mean()),
    )
    print(g.round(2).to_string())
if vid in GATES:
    common = []
    if static.mean() > STATIC_MAX:
        common.append(f"static {static.mean():.3f} > {STATIC_MAX}")
    if big_frames:
        common.append(f"{len(big_frames)} rows on a box > {BIG_PX:g} px")
    for gate, part in (("c", "flight"), ("b", "flight+second")):
        c_min, w_max = GATES[vid][gate]
        x, fails = L[part], list(common)
        if x["correct"] < c_min:
            fails.append(f"correct {x['correct']:.3f} < {c_min}")
        if x["wrong"] > w_max:
            fails.append(f"wrong place {x['wrong']:.3f} > {w_max}")
        if gate == "c" and x["correct"] < x["b1"] - 0.02:
            fails.append(f"correct {x['correct']:.3f} < B1 {x['b1']:.3f} - 0.02")
        print(f"GATE AC-3.0{gate} ({part}):", "PASS" if not fails else "FAIL — " + "; ".join(fails))
else:
    print("GATE AC-3.0 (D-PUB): no thresholds for this clip (hazards reported only)")
