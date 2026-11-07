# ruff: noqa  -- QC probe (M2 round 4, F-M2-17/F-M2-23): roster cost vs session length.
"""Usage (repo root): python qc/probes/m2/probe_scaling.py N   (e.g. 10800, 21600, 108000)
4 players with appearance (product's person_descriptor), each loses detection 25 of every 90 frames (a tracklet per
3 s), plus a spectator 1.2 m outside the left sideline flickering on/off every 40 frames (adjacent-court people).
Prints analyze_detections time, roster (link_identities) time and peak RSS. Must scale linearly."""

import resource, sys, time

sys.path[:0] = [".", "tests/acceptance"]
import numpy as np
import test_m2_robustness as T
import pickleball_analysis.track.roster as RO
import pickleball_analysis.track.players as PL
from pickleball_analysis import analyze_detections
from pickleball_analysis.types import Box, FrameDetections

n = int(sys.argv[1])
t = np.arange(n) / T.FPS
P = T._player_paths(t)
rng = np.random.default_rng(1)
app = T._descriptors(rng)
app["spec"] = app["nR"]
allp = {**P, "spec": np.tile([[-1.2, 4.0]], (n, 1))}
off = {k: i * 22 for i, k in enumerate(P)}
drop = lambda k, f: (k in off and (f + off[k]) % 90 < 25) or (k == "spec" and (f // 40) % 2 == 0)
cam = T.make_camera(height=2.5, back=6.0, lateral=0.0, hfov=70, image_size=(T.W, T.H))
rng = np.random.default_rng(3)
stream = []
for f in range(n):
    ps, apps = [], []
    for k, p in allp.items():
        if drop(k, f):
            continue
        b = T._box(cam, p[f, 0], p[f, 1], rng, Box)
        if b is not None:
            ps.append(b)
            apps.append(app[k][rng.integers(len(app[k]))])
    kps = T.court_kps_px(cam, rng=rng) if f % 30 == 0 else None
    stream.append(FrameDetections(f, f / T.FPS, kps, ps, [], [], appearance=apps))
orig, rt = RO.link_identities, {}


def timed(*a, **k):
    s = time.perf_counter()
    r = orig(*a, **k)
    rt["s"] = rt.get("s", 0.0) + time.perf_counter() - s
    return r


RO.link_identities = timed
if hasattr(PL, "link_identities"):
    PL.link_identities = timed
t0 = time.perf_counter()
analyze_detections(stream, T.FPS, (T.W, T.H))
print(
    f"{n} frames: analyze {time.perf_counter() - t0:.1f} s, roster {rt.get('s', float('nan')):.1f} s, "
    f"peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB"
)
