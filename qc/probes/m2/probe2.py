# ruff: noqa  -- QC repro script, not product code
import sys

sys.path.insert(0, "tests/unit")
from synth_helpers import IMAGE_SIZE, make_stream

from pickleball_analysis import analyze_detections, load_config

cfg = load_config()
n = 300
base = {"A": [(1.5, 2.0)] * n, "B": [(4.5, 2.0)] * n, "C": [(1.5, 11.0)] * n, "D": [(4.5, 11.0)] * n}
for extra in ([(3.0, 1.0), (2.0, 4.0), (5.0, 5.5)], [(3.0, 6.7056)], [(3.0, 6.70)], [(-0.5, 3.0)]):
    s, _ = make_stream(base, n, extra_people=extra)
    df = analyze_detections(s, 30.0, IMAGE_SIZE, cfg).players
    print(extra, df.groupby("player_id")[["x", "y"]].median().round(2).to_dict("index"))
