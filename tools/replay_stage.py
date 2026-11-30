"""Replay the ball + event stage on the frozen D-PUB runs (builder tool; not part of the package or its line budget).

Usage (repo root, the project's Python):
    python tools/replay_stage.py TAG [CLIP ...] [--round m3r5] [--no-probes] [--no-cache]

For each clip (default: the three D-PUB clips) the stage runs on the clip's stored detections with its frozen players
table, exactly as `pipeline.analyze_detections` chains it (2-D ball track -> contact candidates -> 3-D fit and typing):
writes `runs/<round>/<TAG>/<clip>/{ball,events,contacts,shots}.parquet` (+ csv), hard-links `players.parquet`,
`detections.jsonl.gz` and `run.json` from `<PUB>/<clip>/run/`, and runs the QC probes into `<probe>.log` next to them
(`pub_crossings --list`, `pub_events` with the ball fixture when there is one, `pub_ball --windows` where QC has labels).

The detections, camera and timeline of a clip are cached in `runs/replay-cache/` (rebuilt when the detections file, the
points fixture, the frozen players, the config, the calibration code or this tool's cache version changes). Numbers from
this tool are harness numbers; a hand-back's final numbers come from `pba reanalyze` (skill d-pub-measure). Event ids here
are the stage's own (no `rally_end` rows), so `contacts.event_id` differs from a `pba reanalyze` run of the same code.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pickle
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PUB = Path(os.environ.get("PBA_PUB_DIR", r"C:/Users/MSI/Documents/Pickleball/own/pub"))
CACHE = ROOT / "runs" / "replay-cache"
CACHE_VERSION = 1
CLIPS = ("pirates-orlando-men", "pirates-daytona", "pirates-women")
LINKED = ("players.parquet", "detections.jsonl.gz", "run.json")


def fixture(clip: str, kind: str) -> Path:
    return ROOT / "qc" / "fixtures" / "pub" / f"{clip}_{kind}.json"


def cache_key(clip: str) -> str:
    """Detections, points fixture, frozen players, config and the calibration/detection-reading code of the cache."""
    run = PUB / clip / "run"
    digest = hashlib.sha256(fixture(clip, "points").read_bytes())
    for path in [ROOT / "config/default.yaml", run / "players.parquet", ROOT / "pickleball_analysis/io/detections.py"]:
        digest.update(path.read_bytes())
    for path in sorted((ROOT / "pickleball_analysis/calib").glob("*.py")):
        digest.update(path.read_bytes())
    stat = (run / "detections.jsonl.gz").stat()
    return f"v{CACHE_VERSION}:{stat.st_size}:{stat.st_mtime_ns}:{digest.hexdigest()}"


def load_inputs(clip: str, use_cache: bool = True) -> dict:
    """Detections stream, camera timeline, frozen players and fps of a clip (cached)."""
    path, key = CACHE / f"stream-{clip}.pkl", cache_key(clip)
    if use_cache and path.exists():
        with path.open("rb") as handle:
            cached = pickle.load(handle)
        if cached.get("key") == key:
            return cached
    from pickleball_analysis.calib.review import camera_for_replay
    from pickleball_analysis.calib.timeline import build_timeline
    from pickleball_analysis.config import load_config
    from pickleball_analysis.io.detections import DETECTIONS_FILE, load_detections

    run_dir = PUB / clip / "run"
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    cfg = load_config()
    size = (int(run["image_size"][0]), int(run["image_size"][1]))
    camera = camera_for_replay(str(fixture(clip, "points")), None, size, cfg)
    stream = sorted(load_detections(run_dir / DETECTIONS_FILE), key=lambda fd: fd.frame)
    data = dict(
        key=key,
        stream=stream,
        timeline=build_timeline(stream, size, cfg, manual=camera),
        players=pd.read_parquet(run_dir / "players.parquet"),
        fps=float(run["fps_source"]),
        size=size,
    )
    CACHE.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        pickle.dump(data, handle)
    return data


def run_stage(
    data: dict, pose: pd.DataFrame | None = None, decoder: bool = True
) -> tuple[dict[str, pd.DataFrame], dict]:
    """The pipeline's ball + event stage on cached inputs; tables keyed by name and the stage info."""
    from pickleball_analysis.config import load_config
    from pickleball_analysis.events.hits import track_contacts
    from pickleball_analysis.events.outcome import apply as point_outcomes
    from pickleball_analysis.events.rally_decode import decoded
    from pickleball_analysis.physics.flights import reconstruct
    from pickleball_analysis.track.ball import track_ball_2d
    from pickleball_analysis.types import MatchMeta

    cfg = load_config()
    frames, size = data["stream"], data["size"]
    started = time.perf_counter()
    initial = track_ball_2d(
        [fd.frame for fd in frames], [fd.t for fd in frames], [fd.balls for fd in frames], size, cfg
    )
    ball, candidates, info = track_contacts(frames, data["players"], data["timeline"], size, cfg, baseline=initial)
    ball, contacts, events, shots, fit_info = reconstruct(
        ball, candidates, data["players"], frames, data["timeline"], cfg, pose=pose
    )
    rallies = None
    if decoder:  # the pipeline's decoder stage (events typed by the rules, rallies)
        events, shots, rallies = decoded(contacts, events, shots, data["players"], cfg, ball, frames)
        shots, rallies, _, _ = point_outcomes(shots, rallies, events, contacts, data["players"], MatchMeta(), cfg)
    info.update(fit_info)
    info["seconds"] = time.perf_counter() - started
    became = {json.loads(a).get("contact_id"): e for e, a in zip(events.event_id, events["attrs"], strict=True)}
    contacts = contacts.copy()
    contacts["event_id"] = pd.array([became.get(c) for c in contacts.contact_id], dtype="Int64")
    tables = dict(ball=ball, events=events, contacts=contacts, shots=shots)
    return tables | ({} if rallies is None else dict(rallies=rallies)), info


def probe_commands(clip: str, out: Path) -> list[tuple[str, list[str]]]:
    timeline, ball_gt = str(fixture(clip, "timeline")), fixture(clip, "ball_gt")
    commands = [("pub_crossings", [timeline, "--list"]), ("pub_events", [timeline])]
    if ball_gt.exists():
        commands[1][1].append(str(ball_gt))
        commands.append(("pub_ball", [str(ball_gt), timeline, "--windows"]))
    return [
        (name, [sys.executable, str(ROOT / "qc/probes/m3" / f"{name}.py"), str(out), *args]) for name, args in commands
    ]


def replay(
    clip: str, out: Path, probes: bool, use_cache: bool, pose_dir: str | None = None, decoder: bool = True
) -> None:
    from pickleball_analysis.io.writers import write_table
    from pickleball_analysis.technique.checks import event_rows

    out.mkdir(parents=True, exist_ok=True)
    for name in LINKED:
        if not (out / name).exists():
            os.link(PUB / clip / "run" / name, out / name)
    pose_file = Path(pose_dir) / clip / "pose.parquet" if pose_dir else None
    pose = pd.read_parquet(pose_file) if pose_file is not None and pose_file.exists() else None
    pose = event_rows(pose)  # the event code never reads the technique's own rows (M6 round 1)
    tables, info = run_stage(load_inputs(clip, use_cache), pose, decoder)
    for name, table in tables.items():
        write_table(table, name, out)
    events, contacts, shots = tables["events"], tables["contacts"], tables["shots"]
    kinds = contacts.kind.value_counts().to_dict()
    print(
        f"{clip}: stage {info['seconds']:.1f} s (harness); hits {int((events.type == 'hit').sum())} "
        f"bounces {int((events.type == 'bounce').sum())}; contacts {kinds}; "
        f"shots with a speed {int(shots.speed_out.notna().sum())}",
        flush=True,
    )
    if not probes:
        return
    for name, command in probe_commands(clip, out):
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        (out / f"{name}.log").write_text(result.stdout + result.stderr, encoding="utf-8")
        gates = [line for line in result.stdout.splitlines() if "GATE" in line or "explained" in line]
        print("\n".join(f"  {line.strip()}" for line in gates), flush=True)
        if result.returncode:
            print(f"  {name} exited {result.returncode}: {result.stderr.strip()[-400:]}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tag", help="output folder name under runs/<round>/")
    parser.add_argument("clips", nargs="*", default=list(CLIPS))
    parser.add_argument("--round", default="m3r5", help="runs/<round>/ (default m3r5)")
    parser.add_argument("--no-probes", dest="probes", action="store_false", help="write the tables only")
    parser.add_argument("--no-cache", dest="cache", action="store_false", help="rebuild detections + timeline")
    parser.add_argument("--pose-dir", help="folder with <clip>/pose.parquet (pba pose) to read as evidence")
    parser.add_argument("--no-decoder", dest="decoder", action="store_false", help="events from the typed kinds")
    args = parser.parse_args(argv)
    unknown = sorted(set(args.clips) - set(CLIPS))
    if unknown:
        parser.error(f"unknown clip(s) {unknown}; choose from {list(CLIPS)}")
    for clip in args.clips:
        replay(clip, ROOT / "runs" / args.round / args.tag / clip, args.probes, args.cache, args.pose_dir, args.decoder)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
