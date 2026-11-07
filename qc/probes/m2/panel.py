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


def sim(name: str, px: float | None) -> dict:
    sc = S.ALL[name]()
    if px is not None:
        sc = S.with_noise(sc, person_sigma_px=float(px))
    t0 = time.time()
    md = pa.analyze_detections(sc.stream(), sc.fps, sc.image_size, None, sc.match_meta())
    el = time.time() - t0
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


def own(run_dir: str) -> dict:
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
        match = reanalyze_dir(str(d), load_config(None), MatchMeta(mode="doubles"))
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
    a = ap.parse_args()
    cases = [("crossings", 8), ("end_change_match", 8)]
    if not a.fast:
        cases = [("crossings", None), ("end_change_match", None), ("singles_game", None)] + cases
    out = {}
    for name, px in cases:
        key = f"{name}@{px}" if px else name
        out[key] = sim(name, px)
        print(key, out[key], flush=True)
    for d in a.own:
        out[Path(d).name] = own(d)
        print(Path(d).name, out[Path(d).name], flush=True)
    import subprocess

    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    out["code"] = {"package": str(Path(pa.__file__).parent), "head": head.stdout.strip()}
    print("PANEL", json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    main()
