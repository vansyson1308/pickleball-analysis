# ruff: noqa  -- QC repro script, not product code
import sys

sys.path.insert(0, "tests/unit")
from synth_helpers import IMAGE_SIZE, camera_matrix, court_kps, make_stream, person_box

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.types import FrameDetections

cfg = load_config()


def run(stream, **kw):
    return analyze_detections(stream, 30.0, IMAGE_SIZE, cfg, **kw).players


def summary(name, df):
    if not len(df):
        print(name, "EMPTY")
        return
    print(
        name,
        sorted(df.player_id.unique()),
        f"maxspeed={df.speed.max():.2f}",
        "rows",
        len(df),
        "max per side/frame",
        df.assign(s=df.y >= 6.7056).groupby(["frame", "s"]).size().max(),
    )


# empty
try:
    summary("empty", run([]))
except Exception as e:
    print("empty EXC", type(e).__name__, e)
# one frame
s, _ = make_stream({"A": [(1.5, 2.0)], "B": [(4.5, 2.0)], "C": [(1.5, 11.0)], "D": [(4.5, 11.0)]}, 1)
try:
    summary("oneframe", run(s))
except Exception as e:
    print("one EXC", type(e).__name__, e)
# camera None (no court kps)
s, _ = make_stream({"A": [(1.5, 2.0)] * 90}, 90)
s2 = [FrameDetections(f.frame, f.t, None, f.persons, f.balls, f.paddles) for f in s]
try:
    summary("nocam", run(s2))
except Exception as e:
    print("nocam EXC", type(e).__name__, e)
# positional backward compat
fd = FrameDetections(0, 0.0, None, [], [], [], None)
print("compat ok", fd.appearance)
n = 300
base = {"A": [(1.5, 2.0)] * n, "B": [(4.5, 2.0)] * n, "C": [(1.5, 11.0)] * n, "D": [(4.5, 11.0)] * n}
# 5 persons near side: 3 extra inside court on near side
s, _ = make_stream(base, n, extra_people=[(3.0, 1.0), (2.0, 4.0), (5.0, 5.5)])
summary("5near", run(s))
# person exactly at net line + spectator outside margin + in margin beyond play area
s, _ = make_stream(base, n, extra_people=[(3.0, 6.7056), (-2.5, 6.0), (-1.2, 3.0), (3.0, -3.0)])
summary("net+spect", run(s))
# warm-up: coach on court for first 2s, players arrive at 3 s
P = camera_matrix()
st = []
for f in range(600):
    ps = []
    if f < 60:
        ps.append(person_box(P, 2.0, 3.0))
    if f >= 90:
        ps += [person_box(P, *xy) for xy in [(1.5, 2.0), (4.5, 2.0), (1.5, 11.0), (4.5, 11.0)]]
    st.append(FrameDetections(f, f / 30, court_kps(P) if f % 60 == 0 else None, ps, [], []))
summary("coach-warmup", run(st))
df = run(st)
print(
    df.groupby("player_id").agg(
        f0=("frame", "min"), f1=("frame", "max"), n=("frame", "size"), x=("x", "median"), y=("y", "median")
    )
)
