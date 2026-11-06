# ruff: noqa  -- QC repro script, not product code
import sys

sys.path.insert(0, "tests/unit")
from synth_helpers import IMAGE_SIZE, camera_matrix, court_kps, person_box

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.types import FrameDetections

cfg = load_config()
P = camera_matrix()
pre = [(1.5, 2.5), (4.5, 2.5), (1.5, 10.9), (4.5, 10.9)]
post = [(4.5, 10.9), (1.5, 10.9), (4.5, 2.5), (1.5, 2.5)]  # ends swapped
st = []
for f in range(900):
    t = f / 30
    if f < 300:
        ps = [person_box(P, *xy) for xy in pre]
    elif f < 480:
        ps = []  # 6 s break off-camera
    else:
        ps = [person_box(P, *xy) for xy in post]
    st.append(FrameDetections(f, t, court_kps(P) if f % 60 == 0 else None, ps, [], []))
df = analyze_detections(st, 30.0, IMAGE_SIZE, cfg).players
print(
    df.groupby("player_id").agg(
        f0=("frame", "min"), f1=("frame", "max"), n=("frame", "size"), ymin=("y", "min"), ymax=("y", "max")
    )
)
