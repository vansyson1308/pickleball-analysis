# ruff: noqa  -- QC repro script, not product code
import sys

sys.path.insert(0, "tests/unit")
from synth_helpers import IMAGE_SIZE, camera_matrix, court_kps, person_box

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.types import Box, FrameDetections

cfg = load_config()
P = camera_matrix()
W, H = IMAGE_SIZE
for y in (-3.0, -4.0, -5.0):
    b = person_box(P, 3.0, y)
    print("spectator y", y, "foot v", round(b.y2, 1))


def clipbox(b):
    return Box(max(0, b.x1), max(0, b.y1), min(W - 1, b.x2), min(H - 1, b.y2), b.conf)


st = []
for f in range(600):
    ps = [clipbox(person_box(P, 3.0, -4.5))]  # bystander 4.5 m behind near baseline, feet below image
    ps += [person_box(P, *xy) for xy in [(1.5, 10.9), (4.5, 10.9)]]
    if f >= 300:
        ps += [person_box(P, *xy) for xy in [(1.5, 2.5), (4.5, 2.5)]]
    st.append(FrameDetections(f, f / 30, court_kps(P) if f % 60 == 0 else None, ps, [], []))
md = analyze_detections(st, 30.0, IMAGE_SIZE, cfg)
df = md.players
print(df.groupby("player_id").agg(f0=("frame", "min"), f1=("frame", "max"), x=("x", "median"), y=("y", "median")))
