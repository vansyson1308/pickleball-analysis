# ruff: noqa  -- QC probe (QC-owned; ACCEPTANCE v2 AC-2.6): identity cost vs session length, public API only.
"""Usage (repo root): python qc/probes/m2/probe_scaling.py N [--auto] [--corrections K]   (e.g. 10800, 21600, 108000)

A players-only stream (no ball): 4 players with appearance descriptors (the product's own person_descriptor), each
loses detection 25 of every 90 frames (a tracklet per 3 s), plus a spectator 1.2 m outside the left sideline who
flickers on/off every 40 frames (adjacent-court people). Default: roster mode (the four players tagged at their first
visible frame, SPEC §5.4 v2); --auto: no roster. Prints the analyze_detections wall time (= the identity stage on this
stream), the number of output rows and ids, and peak RSS where the platform reports it. AC-2.6: ≤ 60 s at 108 000
frames on the 2-CPU QC container; the three sizes must scale about linearly.
--corrections K (AC-2.5 replay cost): K tag ops (A1 re-tagged at its true box, spread over the session) + K swap + K unknown
ops are passed to analyze_detections; AC-2.5 asks ≤ 60 s for a 20-minute match (36 000 frames at 30 fps) on L."""

import sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "acceptance")]
import numpy as np

import test_m2_regression as T  # QC-owned scene helpers (frozen regression file)
from pickleball_analysis import analyze_detections
from pickleball_analysis.track.appearance import person_descriptor
from pickleball_analysis.types import Box, FrameDetections, MatchMeta, Roster, RosterEntry

n = int(sys.argv[1])
auto = "--auto" in sys.argv[2:]
n_corr = int(sys.argv[sys.argv.index("--corrections") + 1]) if "--corrections" in sys.argv else 0
t = np.arange(n) / T.FPS
P = T._player_paths(t)
rng = np.random.default_rng(1)
desc = {}
for k, c in T._DISTINCT.items():
    shirt, shorts = T._COLOURS[c]
    vs = []
    for _ in range(6):
        img = np.full((500, 200, 3), (90, 120, 60), np.float64)
        img[90:240, 50:150] = shirt
        img[240:330, 50:150] = shorts
        img = np.clip(img + rng.normal(0, 8, img.shape), 0, 255).astype(np.uint8)
        vs.append(person_descriptor(img, Box(0, 0, 200, 500, 0.9)))
    desc[k] = vs
desc["spec"] = desc["nR"]
allp = {**P, "spec": np.tile([[-1.2, 4.0]], (n, 1))}
off = {k: i * 22 for i, k in enumerate(P)}
drop = lambda k, f: (k in off and (f + off[k]) % 90 < 25) or (k == "spec" and (f // 40) % 2 == 0)
cam = T._camera()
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
            apps.append(desc[k][rng.integers(len(desc[k]))])
    kps = T.court_kps_px(cam, rng=rng) if f % 30 == 0 else None
    stream.append(FrameDetections(f, f / T.FPS, kps, ps, [], [], appearance=apps))

meta = None
if not auto:
    entries = []
    for name, pid in T.IDS.items():
        for f in range(n):
            if drop(name, f):
                continue
            b = T._box(cam, P[name][f, 0], P[name][f, 1], None, Box, sigma=0.0)
            if b is not None:
                entries.append(RosterEntry(player_id=pid, frame=f, box=b))
                break
    meta = MatchMeta(roster=Roster(entries=entries))

corrections = None
if n_corr:
    corrections = []
    for i in range(n_corr):
        f = int(n * (i + 1) / (n_corr + 1))
        while drop("nR", f):
            f += 1
        b = T._box(cam, P["nR"][f, 0], P["nR"][f, 1], None, Box, sigma=0.0)
        corrections.append({"op": "tag", "player_id": "A1", "frame": f, "box": [b.x1, b.y1, b.x2, b.y2]})
        t_a = (f + 300) / T.FPS
        corrections.append({"op": "swap", "ids": ["B1", "B2"], "t0": t_a, "t1": t_a + 5.0})
        corrections.append({"op": "unknown", "player_id": "A2", "t0": t_a + 10.0, "t1": t_a + 15.0})
t0 = time.perf_counter()
md = analyze_detections(stream, T.FPS, (T.W, T.H), match_meta=meta, corrections=corrections)
dt = time.perf_counter() - t0
rss = ""
try:
    import resource

    rss = f", peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB"
except Exception:
    pass
pl = md.players
ids = sorted(pl["player_id"].dropna().unique()) if pl is not None and len(pl) else []
print(
    f"{n} frames ({'auto' if auto else 'roster'}{f', {n_corr} tag+swap+unknown' if n_corr else ''}): analyze {dt:.1f} s, rows {0 if pl is None else len(pl)}, ids {ids}{rss}"
)
