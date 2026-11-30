# ruff: noqa  -- QC probe (QC-owned; ACCEPTANCE AC-2.4a on D-PUB): are the four ids present when the detector sees four people?
"""Usage (repo root): python qc/probes/m2/pub_coverage.py RUN_DIR DETECTIONS.jsonl.gz qc/fixtures/pub/<id>_timeline.json

Proxy for AC-2.4(a) until rally labels exist (M4): over the frames outside `insert` / `outro` (timeline fixture), every
6th frame, count the frames in which the detector offers >= 4 people with their foot point in the tracking area (court
+ 2.1 m sides + 3.0 m ends, box height >= 40 px; ground positions from the run's own camera). Reports the share of those
frames in which the run has all four ids (and >= 3). This is a ceiling-relative measure: it does not ask for players
the detector did not see. On a clip with spectators the >= 4 people may include a bystander; read it with that in mind."""

import gzip, json, sys
from pathlib import Path

import numpy as np
import pandas as pd

from pickleball_analysis.calib.camera import Camera

run, det, tl = Path(sys.argv[1]), sys.argv[2], json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
info = json.loads((run / "run.json").read_text(encoding="utf-8"))
cam = Camera.from_dict(info["manual_camera"])
skip = [(e["t0"], e["t1"]) for e in tl["events"] if e["kind"] in ("insert", "outro")]
pl = pd.read_parquet(run / "players.parquet")
n_ids = pl.groupby("frame").player_id.nunique()
frames = offered4 = all4 = three = 0
with gzip.open(det, "rt") as fh:
    for i, line in enumerate(fh):
        if i % 6:
            continue
        d = json.loads(line)
        if any(a <= d["t"] < b for a, b in skip):
            continue
        frames += 1
        b = np.array([q[:4] for q in d["persons"]], float).reshape(-1, 4)
        if len(b) < 4:
            continue
        g = cam.image_to_ground(np.c_[(b[:, 0] + b[:, 2]) / 2, b[:, 3]])
        inside = (g[:, 0] > -2.1) & (g[:, 0] < 8.196) & (g[:, 1] > -3.0) & (g[:, 1] < 16.41) & (b[:, 3] - b[:, 1] >= 40)
        if inside.sum() >= 4:
            offered4 += 1
            k = int(n_ids.get(d["frame"], 0))
            all4 += k == 4
            three += k >= 3
print(
    f"{tl['video_id']}: {frames} sampled frames outside insert/outro; detector offers >= 4 people in the tracking area in "
    f"{offered4} ({offered4 / frames:.3f}); of those: all four ids {all4 / max(offered4, 1):.3f}, >= 3 ids {three / max(offered4, 1):.3f}"
)
