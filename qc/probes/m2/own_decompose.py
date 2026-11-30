# ruff: noqa  -- QC probe (QC-owned): where does all-4 coverage on own1 get lost? (ACCEPTANCE v2 P4: decompose, don't design)
"""Usage: python qc/probes/m2/own_decompose.py RUN_DIR [--roster qc/fixtures/own/own1_roster.json|none] [--halves 6000]

RUN_DIR holds detections.jsonl.gz + run.json (manual camera) of the fixed own1 stream. For every in-rally frame
(qc/fixtures/own/own1_gt.json) the probe counts, level by level, how many of the four players survive:
  L0 persons   detector boxes in the frame
  L1 candidates boxes whose foot point maps inside the play area (pipeline.player_candidates)
  L2 tracklets  distinct pure tracklets with a sample in the frame (TrackletBuilder)
  L3 eligible   pieces the assignment considers (anchored or parent duration >= l1_max_coast_s)
  L4 assigned   pieces assigned to a roster id (not "nobody") with a sample in the frame
  L5 rows       rows in the final players table
Prints the share of in-rally frames with >= 4 at each level, per half (frame < --halves and >= --halves), and the
ten in-rally seconds with the largest L1->L5 loss. Everything is the builder's own code, called in its own order.
"""

import json, sys
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import numpy as np

from pickleball_analysis.calib import Camera
from pickleball_analysis.calib.timeline import build_timeline
from pickleball_analysis.config import load_config
from pickleball_analysis.io.detections import DETECTIONS_FILE, load_detections
from pickleball_analysis.pipeline import player_candidates
from pickleball_analysis.track.identity import assign, segment_tracks
from pickleball_analysis.track.tracklets import TrackletBuilder
from pickleball_analysis import analyze_detections
from pickleball_analysis.types import MatchMeta

import importlib.util as _ilu

_spec = _ilu.spec_from_file_location("qc_panel", ROOT / "qc" / "probes" / "m2" / "panel.py")
_panel = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_panel)
load_roster = _panel.load_roster  # QC's own loader (independent of the builder's io/roster.py)

run_dir = Path(sys.argv[1])
roster_arg = (
    sys.argv[sys.argv.index("--roster") + 1]
    if "--roster" in sys.argv
    else str(ROOT / "qc/fixtures/own/own1_roster.json")
)
half = int(sys.argv[sys.argv.index("--halves") + 1]) if "--halves" in sys.argv else 6000
roster = load_roster(roster_arg)
cfg = load_config(None)
run = json.loads((run_dir / "run.json").read_text())
size = tuple(int(v) for v in run["image_size"])
fps = float(run["fps_source"])
manual = Camera.from_dict(run["manual_camera"]) if run.get("manual_camera") else None
frames = sorted(load_detections(run_dir / DETECTIONS_FILE), key=lambda fd: fd.frame)
gt = json.loads((ROOT / "qc/fixtures/own/own1_gt.json").read_text())
in_rally = set()
for r in gt["rallies"]:
    in_rally.update(range(int(r["start_frame"]), int(r["end_frame"]) + 1))
in_rally &= {fd.frame for fd in frames}

timeline = build_timeline(frames, size, cfg, manual=manual)
L = defaultdict(Counter)
cands = []
for fd in frames:
    row = player_candidates(fd, timeline.at(fd.frame), size, cfg)
    cands.append((fd, row))
    if fd.frame in in_rally:
        L["L0"][fd.frame] = len(fd.persons)
        L["L1"][fd.frame] = len(row)
builder = TrackletBuilder(cfg)
for fd, row in cands:
    builder.update(fd.frame, fd.t, row)
tracks, loose = builder.finish()
for tr in tracks + loose:
    for f in tr.frames:
        if f in in_rally:
            L["L2"][f] += 1
# the builder's own segmentation + assignment (same calls as track_players)
md = analyze_detections(iter(frames), fps, size, cfg, MatchMeta(roster=roster), camera=manual)
# The windows the identity stage is cut at: since M3 round 1 (2026-11-12) they are the frozen activity windows
# (pickleball_analysis/events/identity_activity.py), no longer the output `rallies` table (which follows the ball track).
try:
    from pickleball_analysis.events.identity_activity import identity_activity

    rallies = identity_activity(frames, size, cfg)
except ImportError:  # builds before 1b70f6c
    rallies = md.rallies
boundaries = (
    [e.frame / fps for e in (roster.entries if roster else [])] + rallies.t_start.tolist() + rallies.t_end.tolist()
)
pieces = segment_tracks(tracks + loose, cfg.players, boundaries)
if roster is None:  # automatic mode: use the product's own proposal (match.info["roster_proposal"])
    from pickleball_analysis.types import Box, Roster, RosterEntry

    prop = md.info["roster_proposal"]
    roster_used = Roster(
        [
            RosterEntry(e["player_id"], int(e["frame"]), Box(*e["box"], 1.0) if e.get("box") else None)
            for e in prop["entries"]
        ]
    )
    print("auto proposal:", [(e["player_id"], e["frame"]) for e in prop["entries"]])
else:
    roster_used = roster
ids, conf, warnings = assign(pieces, roster_used, timeline, cfg.players)
anch = {tid for tid in ids}
for tr in pieces:
    eligible = tr.tid in ids or tr.parent_duration >= cfg.players.l1_max_coast_s
    assigned = tr.tid in ids and not ids[tr.tid][0].startswith("_")
    for f in tr.frames:
        if f in in_rally:
            if eligible:
                L["L3"][f] += 1
            if assigned and f >= ids[tr.tid][1]:
                L["L4"][f] += 1
pl = md.players.dropna(subset=["player_id"])
for f, n in pl.groupby("frame")["player_id"].nunique().items():
    if f in in_rally:
        L["L5"][f] = int(n)

print(
    f"in-rally frames: {len(in_rally)}; roster: {'none' if roster is None else roster_arg}; warnings: {len(warnings)}"
)
print(f"{'level':10s} {'<' + str(half):>10s} {'>=' + str(half):>10s}   (share of in-rally frames with >= 4)")
for lvl in ["L0", "L1", "L2", "L3", "L4", "L5"]:
    out = []
    for lo, hi in ((0, half), (half, 10**9)):
        fr = [f for f in in_rally if lo <= f < hi]
        out.append(sum(1 for f in fr if L[lvl][f] >= 4) / max(1, len(fr)))
    print(f"{lvl:10s} {out[0]:10.3f} {out[1]:10.3f}")
loss = Counter()
for f in in_rally:
    if L["L1"][f] >= 4 and L["L5"][f] < 4:
        loss[int(f // fps)] += 1
print("worst in-rally seconds (L1>=4 but L5<4): " + ", ".join(f"{s}s:{n}" for s, n in loss.most_common(10)))
reasons = Counter(w.get("reason", "?") for w in warnings)
print("assignment warnings:", dict(reasons))
