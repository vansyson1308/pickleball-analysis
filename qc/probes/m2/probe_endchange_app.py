# ruff: noqa  -- QC repro script, not product code
"""QC probe: game-1 positions, 6 s break with nobody visible, ends swapped. Each player has a distinct,
slightly noisy appearance histogram. Correct output: each identity follows its own appearance to the other end."""

import sys

sys.path.insert(0, "tests/unit")
import numpy as np
from pickleball_analysis.track.appearance import DIM
from synth_helpers import IMAGE_SIZE, camera_matrix, court_kps, person_box

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.types import FrameDetections

cfg = load_config()
P = camera_matrix()
rng = np.random.default_rng(0)
base = {}
for k, name in enumerate(["w", "k", "r", "t"]):
    h = np.full(DIM, 0.2 / DIM)
    h[k * 7 : (k * 7) + 5] += 0.8 / 5
    base[name] = h / h.sum()


def app(n):
    h = np.clip(base[n] + rng.normal(0, 0.003, DIM), 0, None)
    return h / h.sum()


pre = {"w": (1.5, 2.5), "k": (4.5, 2.5), "r": (1.5, 10.9), "t": (4.5, 10.9)}
post = {"w": (4.5, 10.9), "k": (1.5, 10.9), "r": (4.5, 2.5), "t": (1.5, 2.5)}
st = []
truth = []
for f in range(1200):
    d = pre if f < 450 else (None if f < 630 else post)
    if d is None:
        st.append(FrameDetections(f, f / 30, court_kps(P) if f % 60 == 0 else None, [], [], []))
        continue
    names = list(d)
    jit = {n: rng.normal(0, 0.05, 2) for n in names}
    ps = [person_box(P, d[n][0] + jit[n][0], d[n][1] + jit[n][1]) for n in names]
    st.append(
        FrameDetections(
            f, f / 30, court_kps(P) if f % 60 == 0 else None, ps, [], [], appearance=[app(n) for n in names]
        )
    )
    truth += [(f, n, *d[n]) for n in names]
df = analyze_detections(st, 30.0, IMAGE_SIZE, cfg).players
import pandas as pd

T = pd.DataFrame(truth, columns=["frame", "who", "x", "y"])
m = df.merge(T, on="frame")
m = m[np.hypot(m.x_x - m.x_y, m.y_x - m.y_y) < 0.5]
print(
    m.assign(phase=np.where(m.frame < 450, "pre", "post"))
    .groupby(["phase", "player_id"])
    .who.agg(lambda s: s.value_counts().to_dict())
)
