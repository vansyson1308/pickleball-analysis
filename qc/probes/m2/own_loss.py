# ruff: noqa -- QC probe (QC-owned, round 16): where own1's all-4 coverage is lost, by first wrong layer (P1).
"""Decompose the own1 all-4 coverage loss of the code under test.

Usage (repo root of the checkout under test):
    python qc/probes/m2/own_loss.py RUN_DIR [RUN_DIR ...] [--window T0 T1]
  RUN_DIR: a run dir with detections.jsonl.gz + calibration.json + run.json (own1 0-200 s / 200-330 s); copied to a
           temp dir and re-analysed (originals untouched).
  --window: also list every L2 person alive in [T0, T1] s with its id and per-bin emission / side / player flag.

Output per run:
1. all-4 coverage in GT rallies (panel definition) and the frames the round-5 reference covers but this code does
   not (`qc/fixtures/own/own1_ref_9098077.json`, 9098077 = 0.942 / 0.972 on the same detections), as segments.
2. Every in-court box (-0.5 < x < 6.6, -1.5 < y < 14.9 m, foot point through the manual camera) in a GT-rally frame
   that no output row explains (no row of any id within 0.6 m in that frame), bucketed by the FIRST layer that drops it:
     M   not a stage-1 candidate                    L1  candidate in no tracklet
     L1-loose  in a loose detection (no L2 node) that F-M2-48 did not give to anyone
     L3  in a person with an id, but not in one of his player bins / in a person who is never a player (no id)
     OUT in a player bin of a person with an id, but no output row (table)
   Near (y < 6.7) and far are counted apart. Lost boxes are not all player boxes (duplicates, partial boxes of near
   players cut by the image edge are mostly M); read the buckets together with the reference segments.
"""

import argparse, gzip, json, shutil, sys, tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import pickleball_analysis.track.players as PL  # noqa: E402
from pickleball_analysis.calib.camera import Camera  # noqa: E402
from pickleball_analysis.config import load_config  # noqa: E402
from pickleball_analysis.pipeline import reanalyze_dir  # noqa: E402
from pickleball_analysis.track.roles import BIN_S  # noqa: E402
from pickleball_analysis.types import MatchMeta  # noqa: E402

GT = json.loads((ROOT / "qc/fixtures/own/own1_gt.json").read_text(encoding="utf-8"))
REF = json.loads((ROOT / "qc/fixtures/own/own1_ref_9098077.json").read_text(encoding="utf-8"))
CAP: dict = {}


def _capture() -> None:
    li, upd = PL.link_identities, PL.PlayerTracker.update

    def link(tracklets, cfg, per_side, rallies, step, session_s=None, loose=(), report=None):
        CAP.update(tr=list(tracklets), loose=list(loose))
        CAP["r"] = li(tracklets, cfg, per_side, rallies, step, session_s, loose, report)
        return CAP["r"]

    def update(self, frame, t, candidates, persons=None):
        CAP.setdefault("cand", {})[int(frame)] = [(c.x, c.y) for c in candidates]
        return upd(self, frame, t, candidates, persons)

    PL.link_identities, PL.PlayerTracker.update = link, update


def _near(pts, x, y, r=0.6):
    return any(np.hypot(px - x, py - y) < r for px, py, *_ in pts)


def analyse(run_dir: Path, window=None) -> None:
    CAP.clear()
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp) / "run"
        d.mkdir()
        for f in ("detections.jsonl.gz", "calibration.json", "run.json"):
            shutil.copy(run_dir / f, d / f)
        reanalyze_dir(str(d), load_config(None), MatchMeta(mode="doubles"))
        pl = pd.read_csv(d / "players.csv").dropna(subset=["player_id"])
        run = json.loads((d / "run.json").read_text())
        with gzip.open(d / "detections.jsonl.gz", "rt") as fh:
            boxes = [np.array(json.loads(l)["persons"] or [], float).reshape(-1, 5) for l in fh]
    fps = GT["fps"]
    start, n = int(round(run["start_s"] * fps)), len(boxes)
    rally = [
        f
        for g in GT["rallies"]
        if g["start_frame"] >= start and g["end_frame"] < start + n
        for f in range(g["start_frame"], g["end_frame"] + 1)
    ]
    per = pl.groupby("frame")["player_id"].nunique()
    ok = {f for f in rally if per.get(f, 0) >= 4}
    name = next((k for k in ("own1_a", "own1_b") if abs(run["start_s"] - (0.0 if k == "own1_a" else 200.0)) < 1), None)
    print(
        f"{run_dir.name}: all-4 {len(ok) / len(rally):.3f} ({len(ok)}/{len(rally)}), ids {sorted(pl.player_id.unique())}"
    )
    if name:
        ref = {f for a, b in REF[name]["ranges"] for f in range(a, b + 1)}
        miss = sorted(ref - ok)
        segs, cur = [], []
        for f in miss:
            if cur and f != cur[-1] + 1:
                segs.append(cur)
                cur = []
            cur.append(f)
        if cur:
            segs.append(cur)
        print(
            f"  reference 9098077 covers, this code not: {len(miss)} frames;"
            f" segments (start s, dur s): {[(round(s[0] / fps, 1), round(len(s) / fps, 1)) for s in segs if len(s) >= 5]}"
        )
    persons, roles, ids, play, _ = CAP["r"]
    pidx: dict = {}
    for p in persons:
        for tr in p.tracklets:
            for fr, (x, y), t in zip(tr.frames, tr.xy, tr.times):
                pidx.setdefault(fr, []).append((x, y, p.pid, t))
    tidx: dict = {}
    for tr in CAP["tr"]:
        for fr, (x, y) in zip(tr.frames, tr.xy):
            tidx.setdefault(fr, []).append((x, y))
    lidx: dict = {}
    for tr in CAP["loose"]:
        for fr, (x, y) in zip(tr.frames, tr.xy):
            lidx.setdefault(fr, []).append((x, y))
    cam = Camera.from_dict(run["manual_camera"])
    rows = {f: g[["x", "y"]].to_numpy() for f, g in pl.groupby("frame")}
    rs, out = set(rally), []
    for i, B in enumerate(boxes):
        fr = start + i
        if fr not in rs or not len(B):
            continue
        xy = cam.image_to_ground(np.c_[(B[:, 0] + B[:, 2]) / 2, B[:, 3]])
        for (x, y), c in zip(xy, B[:, 4]):
            if not (-0.5 < x < 6.6 and -1.5 < y < 14.9) or _near(rows.get(fr, []), x, y):
                continue
            own = [z for z in pidx.get(fr, []) if np.hypot(z[0] - x, z[1] - y) < 0.6]
            if own:
                _, _, pid, t = min(own, key=lambda z: np.hypot(z[0] - x, z[1] - y))
                why = "L3" if pid not in ids or int(np.floor(t / BIN_S)) not in play.get(pid, set()) else "OUT"
            elif _near(lidx.get(fr, []), x, y):
                why = "L1-loose"
            elif _near(tidx.get(fr, []), x, y):
                why = "L2 (tracklet, no person)"
            elif _near(CAP["cand"].get(fr, []), x, y):
                why = "L1"
            else:
                why = "M"
            out.append((fr, why, "far" if y >= 6.7 else "near", c))
    L = pd.DataFrame(out, columns=["frame", "why", "side", "conf"])
    print(f"  unexplained in-court rally boxes: {len(L)}")
    if len(L):
        print("  " + L.groupby(["why", "side"]).size().unstack(fill_value=0).to_string().replace("\n", "\n  "))
    if window:
        t0, t1 = window
        for p in persons:
            T = np.concatenate([tr.times for tr in p.tracklets])
            if T.max() < t0 or T.min() > t1:
                continue
            b = roles.bins.get(p.pid)
            em = (
                {}
                if b is None
                else {
                    int(k): (round(float(e), 2), int(s), int(k) in play.get(p.pid, set()))
                    for k, e, s in zip(b.b, b.e, b.side)
                    if t0 <= k * BIN_S <= t1
                }
            )
            print(f"  pid {p.pid} id {ids.get(p.pid)} {T.min():.1f}-{T.max():.1f} s: bins {em}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--window", nargs=2, type=float)
    a = ap.parse_args()
    _capture()
    for r in a.runs:
        analyse(Path(r), a.window)


if __name__ == "__main__":
    main()
