"""Replay own1's two reference windows without inference or changes to the source run.

    python scripts/probe_own1_coverage.py RUN_DIR OUT_DIR [--source OLD_CHECKOUT] [--repeat]

Requires detections.jsonl.gz and run.json with a manual camera. Numbers are INTERIM:
new detections are not directly comparable with the round-5 saved-detection reference.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--roster", type=Path)
    parser.add_argument("--repeat", action="store_true", help="verify byte-identical tables and metrics on replay")
    args = parser.parse_args()
    root, run_dir, out = args.source.resolve(), args.run.resolve(), args.output.resolve()
    if out == run_dir or run_dir.is_relative_to(out) or out.is_relative_to(run_dir):
        parser.error("output must be separate from the source run and its ancestors/descendants")
    sys.path.insert(0, str(root))
    from pickleball_analysis import analyze_detections
    from pickleball_analysis.calib import Camera
    from pickleball_analysis.checks import run_checks
    from pickleball_analysis.io.detections import load_detections, save_detections
    from pickleball_analysis.io.writers import write_json, write_match

    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    frames = list(load_detections(run_dir / "detections.jsonl.gz"))
    gt = json.loads((root / "qc/fixtures/own/own1_gt.json").read_text(encoding="utf-8"))
    meta = None
    if args.roster:
        from pickleball_analysis.types import Box, MatchMeta, Roster, RosterEntry

        data = json.loads(args.roster.read_text(encoding="utf-8"))
        entries = [RosterEntry(**{**e, "box": Box(*e["box"], 1.0) if e.get("box") else None}) for e in data["entries"]]
        meta = MatchMeta(roster=Roster(entries, data.get("first_server_team")))
    print("detections_sha256", hashlib.sha256((run_dir / "detections.jsonl.gz").read_bytes()).hexdigest(), flush=True)
    report = {}
    for name, start, end in [("own1_a", 0, 200), ("own1_b", 200, 330)]:
        chunk = [fd for fd in frames if start <= fd.t < end]
        if not chunk:
            parser.error(f"source run has no frames in {name}")
        md = analyze_detections(
            chunk,
            run["fps_source"],
            tuple(run["image_size"]),
            camera=Camera.from_dict(run["manual_camera"]),
            match_meta=meta,
        )
        dest = out / name
        md.info["video"] = md.metrics["meta"]["video"] = run["video"]
        write_match(md, dest)
        save_detections(chunk, dest / "detections.jsonl.gz")
        write_json({**run, "start_s": start, "end_s": end, "frames_processed": len(chunk)}, dest / "run.json")
        wanted = [
            f
            for r in gt["rallies"]
            if r["start_frame"] >= chunk[0].frame and r["end_frame"] <= chunk[-1].frame
            for f in range(r["start_frame"], r["end_frame"] + 1)
        ]
        if not wanted:
            parser.error(f"source run has no complete labelled rallies in {name}")
        counts = md.players.groupby("frame")["player_id"].nunique()
        covered = sum(counts.get(f, 0) >= 4 for f in wanted)
        entry = {
            "all4": float(covered / len(wanted)),
            "covered": int(covered),
            "rally_frames": len(wanted),
            "player_rows": len(md.players),
            "ids": sorted(md.players.player_id.unique().tolist()),
            "invariants": md.metrics["tracking"]["invariants"],
            "qc_passed": run_checks(dest)["passed"],
        }
        if args.repeat:
            paths = [dest / (table + ext) for table in md.TABLE_NAMES for ext in (".csv", ".parquet")]
            paths.append(dest / "metrics.json")
            hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
            other = analyze_detections(
                chunk,
                run["fps_source"],
                tuple(run["image_size"]),
                camera=Camera.from_dict(run["manual_camera"]),
                match_meta=meta,
            )
            other.info["video"] = other.metrics["meta"]["video"] = run["video"]
            write_match(other, dest / "repeat")
            entry["byte_identical"] = all(
                hashlib.sha256((dest / "repeat" / p.name).read_bytes()).hexdigest() == h
                for p, h in zip(paths, hashes, strict=True)
            )
        report[name] = entry
        print(name, json.dumps(entry), flush=True)
    write_json(report, out / "measurements.json")


if __name__ == "__main__":
    main()
