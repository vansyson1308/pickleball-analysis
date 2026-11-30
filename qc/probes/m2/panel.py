# ruff: noqa  -- QC regression panel (QC-owned): run on every commit that touches pickleball_analysis/track/
"""M2 regression panel. Every number here may only stay or improve from one commit to the next (P3).

Usage (repo root of the checkout under test):
    python qc/probes/m2/panel.py [--fast] [--own DIR ...]
  --fast   sim scenarios only at 8 px (the sensitive ones), ~3 min on 2 CPUs
  --own    run dirs with detections.jsonl.gz (+ calibration.json, run.json) from `pba analyze`, e.g. own1 0-200 s and
           200-330 s; they are copied to a temp dir and re-analysed (the originals are never touched)
Output: one line per check, then a `PANEL` line to paste into STATUS › Builder log.
"""

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import pickleball_analysis as pa  # noqa: E402
from qc.sim import metrics_eval as me  # noqa: E402
from qc.sim import scenarios as S  # noqa: E402

GT_OWN1 = ROOT / "qc" / "fixtures" / "own" / "own1_gt.json"
ROSTER_OWN1 = ROOT / "qc" / "fixtures" / "own" / "own1_roster.json"


def load_roster(path):
    """roster.json (SPEC §8 v2) -> types.Roster, or None for the automatic mode. QC's own loader."""
    from pickleball_analysis.types import Box, Roster, RosterEntry

    if path is None or str(path).lower() == "none":
        return None
    r = json.loads(Path(path).read_text(encoding="utf-8"))
    entries = []
    for e in r["entries"]:
        box = Box(*e["box"], 1.0) if e.get("box") else None
        foot = tuple(e["foot_uv"]) if e.get("foot_uv") else None
        entries.append(RosterEntry(e["player_id"], int(e["frame"]), box, foot, e.get("name"), e.get("handedness")))
    return Roster(entries=entries, first_server_team=r.get("first_server_team"))


def sim(name: str, px: float | None, roster: bool = False) -> dict:
    sc = S.ALL[name]()
    if px is not None:
        sc = S.with_noise(sc, person_sigma_px=float(px))
    t0 = time.time()
    try:
        md = pa.analyze_detections(sc.stream(), sc.fps, sc.image_size, None, sc.match_meta(roster=roster))
    except NotImplementedError as e:
        return {"not_implemented": str(e)[:60]}
    el = time.time() - t0
    if md.players is None or len(md.players) == 0:
        return {"idf1": 0.0, "switches": None, "coverage": 0.0, "ids": 0, "maxside": 0, "t_s": round(el, 1)}
    pl, gt = md.players, sc.gt.players
    cols = ["frame", "player_id", "x", "y"]
    r = me.idf1(gt[cols], pl[cols])
    sw = me.id_switches(gt[cols], pl[cols])
    m = me.position_errors(gt, pl, r["mapping"])
    side = np.where(pl.dropna(subset=["y"])["y"] < 6.7056, "near", "far")
    maxside = pl.dropna(subset=["y"]).assign(side=side).groupby(["frame", "side"]).size().max()
    return {
        "idf1": round(float(r["idf1"]), 4),
        "switches": int(sw),
        "coverage": round(len(m) / len(gt), 3),
        "ids": len(pl["player_id"].dropna().unique()),
        "maxside": int(maxside),
        "t_s": round(el, 1),
    }


def own(run_dir: str, roster_path=None) -> dict:
    from pickleball_analysis.config import load_config
    from pickleball_analysis.pipeline import reanalyze_dir
    from pickleball_analysis.types import MatchMeta

    gt = json.loads(GT_OWN1.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp) / "run"
        d.mkdir()
        for f in ("detections.jsonl.gz", "calibration.json", "run.json"):
            if (Path(run_dir) / f).exists():
                shutil.copy(Path(run_dir) / f, d / f)
        try:
            match = reanalyze_dir(str(d), load_config(None), MatchMeta(mode="doubles", roster=load_roster(roster_path)))
        except NotImplementedError as e:
            return {"not_implemented": str(e)[:60]}
        pl = pd.read_csv(d / "players.csv").dropna(subset=["player_id"])
        info = json.loads((d / "run.json").read_text()) if (d / "run.json").exists() else {}
        start = int(round(float(info.get("start_s", 0.0)) * float(gt["fps"])))
    n = int(match.info.get("n_frames"))
    per = pl.groupby("frame")["player_id"].nunique()
    tot = ok = 0
    for r in gt["rallies"]:
        a, b = r["start_frame"], r["end_frame"]  # players.csv frames are absolute video frames
        if a < start or b >= start + n:
            continue  # rally outside the analysed range
        fr = range(a, b + 1)
        tot += len(fr)
        ok += sum(int(per.get(f, 0) >= 4) for f in fr)
    return {"ids": len(pl["player_id"].unique()), "all4_in_rally": round(ok / tot, 3) if tot else None, "frames": n}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--own", nargs="*", default=[])
    ap.add_argument("--roster", default=str(ROSTER_OWN1), help='roster.json for --own dirs, or "none"')
    a = ap.parse_args()
    cases = [("crossings", 8), ("end_change_match", 8)]
    if not a.fast:
        cases = [("crossings", None), ("end_change_match", None), ("singles_game", None)] + cases
    out = {}
    for name, px in cases:
        for roster in (False, True):
            if roster and name == "singles_game":
                continue
            key = (f"{name}@{px}" if px else name) + ("+roster" if roster else "")
            out[key] = sim(name, px, roster)
            print(key, out[key], flush=True)
    for d in a.own:
        key = Path(d).name + ("" if str(a.roster).lower() == "none" else "+roster")
        out[key] = own(d, None if str(a.roster).lower() == "none" else a.roster)
        print(key, out[key], flush=True)
    import subprocess

    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    out["code"] = {"package": str(Path(pa.__file__).parent), "head": head.stdout.strip()}
    print("PANEL", json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    main()
