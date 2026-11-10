# ruff: noqa  -- QC probe (QC-owned; ACCEPTANCE AC-2.4b on D-PUB): identity correctness against QC's sparse labels.
"""Usage (repo root): python qc/probes/m2/pub_identity.py RUN_DIR qc/fixtures/pub/<id>_identity_gt.json [--radius 60]

A label is "this player stands here" (foot point in pixels, frame). For every label the probe looks at the run's rows in
that frame within `radius` px: correct = the labelled id is there; wrong id = another id is there instead; missing = no
row there. Identity correctness = correct / (correct + wrong id); missing rows are reported separately (coverage is not
what these labels measure). Prints the frames with a wrong id."""

import json, sys
from pathlib import Path

import numpy as np
import pandas as pd

run, gt = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
radius = float(sys.argv[sys.argv.index("--radius") + 1]) if "--radius" in sys.argv else 60.0
pl = pd.read_parquet(run / "players.parquet")
by_frame = {f: g for f, g in pl[pl.frame.isin({l["frame"] for l in gt["labels"]})].groupby("frame")}
ok = wrong = missing = 0
bad = []
for l in gt["labels"]:
    g = by_frame.get(l["frame"])
    near = g[np.hypot(g.u - l["u"], g.v - l["v"]) <= radius] if g is not None else None
    if near is None or not len(near):
        missing += 1
    elif (near.player_id == l["player_id"]).any():
        ok += 1
    else:
        wrong += 1
        bad.append((l["frame"], l["t"], l["player_id"], sorted(near.player_id)))
n = ok + wrong
print(
    f"{gt['video_id']}: {len(gt['labels'])} labels in {gt['n_frames']} frames -> correct {ok}, wrong id {wrong}, "
    f"no row {missing}; identity correctness {ok / n:.3f}"
    if n
    else "no label matched a row"
)
for f, t, want, got in bad:
    print(f"   frame {f} (t={t:.1f} s): {want} expected, {got} found")
