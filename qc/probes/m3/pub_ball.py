# ruff: noqa  -- QC probe (QC-owned; ACCEPTANCE AC-3.0 on D-PUB): is the `ball` table the match ball?
"""Usage (repo root):
    python qc/probes/m3/pub_ball.py RUN_DIR qc/fixtures/pub/<id>_ball_gt.json qc/fixtures/pub/<id>_timeline.json [--windows]

Ledger on the labelled frames (radius R = fixture `radius_px`, source pixels):
  B1 detector   the saved detections offer a ball candidate within R of the label (what any tracker can use directly);
  ceiling       B1 plus labelled frames between two B1 frames <= `ball.max_gap_frames` apart whose linear interpolation is within R;
  B2 track      the run's `ball` table has a row within R  (correct) / a row farther than R (wrong place) / no row (missing).
Hazards over the whole clip:
  static        share of `ball` rows within R of a fixture `static_candidates` place (a fixture, never the match ball);
  insert/outro  `ball` rows inside the timeline's `insert` and `outro` intervals (the court is not on screen / not a game) — reported;
  size          `det` rows whose detection box is larger than 60 px (graphics; a ball this close to the lens is not in play).
Prints the GATE lines: PASS / FAIL against ACCEPTANCE AC-3.0a (round 1) and AC-3.0b (from round 2) on D-PUB."""

import gzip, json, math, sys
from pathlib import Path

import numpy as np
import pandas as pd

GATES = {  # video_id: AC-3.0a (round 1) and AC-3.0b (from round 2): (correct >=, wrong place <=) at R
    "pirates-orlando-men": {"a": (0.92, 0.03), "b": (0.92, 0.03)},
    "pirates-daytona": {
        "a": (0.70, 0.25),
        "b": (0.75, 0.05),
    },  # a: one window (22 % of the labels) is a second-ball case
}
STATIC_MAX, BIG_PX = 0.01, 60.0

args = [a for a in sys.argv[1:] if not a.startswith("--")]
run, gt, tl = (
    Path(args[0]),
    json.loads(Path(args[1]).read_text(encoding="utf-8")),
    json.loads(Path(args[2]).read_text(encoding="utf-8")),
)
R = float(gt["radius_px"])
lab = {int(f): c for f, c in gt["centres"].items()}
ball = pd.read_parquet(run / "ball.parquet").dropna(subset=["u", "v"])
assert not ball.frame.duplicated().any(), "ball table: more than one row per frame"
row = {int(r.frame): (r.u, r.v, r.source) for r in ball.itertuples()}
try:
    import yaml

    max_gap = int(
        yaml.safe_load((Path("config") / "default.yaml").read_text(encoding="utf-8"))["ball"]["max_gap_frames"]
    )
except Exception:
    max_gap = 8

det, big_frames = {}, set()
with gzip.open(run / "detections.jsonl.gz", "rt") as fh:
    for line in fh:
        d = json.loads(line)
        f = d["frame"]
        if f in lab:
            det[f] = [((q[0] + q[2]) / 2, (q[1] + q[3]) / 2) for q in d["balls"]]
        r = row.get(f)
        if r is not None and r[2] == "det":
            for q in d["balls"]:
                if (
                    max(q[2] - q[0], q[3] - q[1]) > BIG_PX
                    and math.hypot((q[0] + q[2]) / 2 - r[0], (q[1] + q[3]) / 2 - r[1]) <= 2.0
                ):
                    big_frames.add(f)

b1 = {}
for f, (u, v) in lab.items():
    c = det.get(f) or []
    dd = [(math.hypot(a - u, b - v), (a, b)) for a, b in c]
    if dd and min(dd)[0] <= R:
        b1[f] = min(dd)[1]
ceil_n, okf = len(b1), sorted(b1)
for a, b in zip(okf[:-1], okf[1:]):
    if 1 < b - a <= max_gap + 1:
        for f in range(a + 1, b):
            if f in lab:
                t = (f - a) / (b - a)
                p = (b1[a][0] + t * (b1[b][0] - b1[a][0]), b1[a][1] + t * (b1[b][1] - b1[a][1]))
                ceil_n += math.hypot(p[0] - lab[f][0], p[1] - lab[f][1]) <= R

res = []
for w in gt["windows"]:
    for f in range(w["frame0"], w["frame1"] + 1):
        if f not in lab:
            continue
        r = row.get(f)
        d = math.hypot(r[0] - lab[f][0], r[1] - lab[f][1]) if r else float("nan")
        res.append((w["t0"], f, f in b1, d))
res = pd.DataFrame(res, columns=["window_t0", "frame", "b1", "track_px"])
n = len(res)
correct, wrong, missing = (res.track_px <= R).mean(), (res.track_px > R).mean(), res.track_px.isna().mean()

uv = ball[["u", "v"]].to_numpy()
static = np.zeros(len(ball), bool)
for s in gt.get("static_candidates", []):
    static |= np.hypot(uv[:, 0] - s["u"], uv[:, 1] - s["v"]) <= R
t = ball.t.to_numpy()
skip = [(e["kind"], e["t0"], e["t1"]) for e in tl["events"] if e["kind"] in ("insert", "outro")]
inside = {f"{k} {a:g}-{b:g}s": int(((t >= a) & (t < b)).sum()) for k, a, b in skip}
n_frames = int(json.loads((run / "run.json").read_text(encoding="utf-8")).get("frames_processed", 0)) or int(
    ball.frame.max() + 1
)

vid = gt["video_id"]
print(f"{vid}: {n} labelled frames in {len(gt['windows'])} windows, R = {R:g} px")
print(
    f"  B1 detector offers the ball      {res.b1.mean():.3f}   (ceiling with gaps <= {max_gap} interpolated: {ceil_n / n:.3f})"
)
print(f"  B2 track  correct {correct:.3f}   wrong place {wrong:.3f}   missing {missing:.3f}")
print(
    f"  ball rows {len(ball)} over {ball.frame.nunique()} frames ({ball.frame.nunique() / max(n_frames, 1):.3f} of the clip); "
    f"source: {ball.source.value_counts().to_dict()}; segments {ball.segment_id.nunique()}"
)
print(
    f"  hazards: rows on a static candidate {static.mean():.3f}; rows inside {inside}; det rows on a box > {BIG_PX:g} px: {len(big_frames)}"
)
if "--windows" in sys.argv:
    g = res.groupby("window_t0").agg(
        n=("frame", "size"),
        b1=("b1", "mean"),
        correct=("track_px", lambda s: (s <= R).mean()),
        wrong=("track_px", lambda s: (s > R).mean()),
    )
    print(g.round(2).to_string())
if vid in GATES:
    for name, (c_min, w_max) in GATES[vid].items():
        fails = []
        if correct < c_min:
            fails.append(f"correct {correct:.3f} < {c_min}")
        if wrong > w_max:
            fails.append(f"wrong place {wrong:.3f} > {w_max}")
        if static.mean() > STATIC_MAX:
            fails.append(f"static {static.mean():.3f} > {STATIC_MAX}")
        if big_frames:
            fails.append(f"{len(big_frames)} rows on a box > {BIG_PX:g} px")
        print(f"GATE AC-3.0{name} (D-PUB):", "PASS" if not fails else "FAIL — " + "; ".join(fails))
    print("  (rows inside insert/outro are reported, gated with the rallies: AC-4.x)")
else:
    print("GATE AC-3.0 (D-PUB): no thresholds for this clip (hazards reported only)")
