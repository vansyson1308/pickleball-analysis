"""`pba` command line (SPEC §8)."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

NOT_IMPLEMENTED_EXIT = 2


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pba", description="Pickleball performance analytics")
    parser.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    sub = parser.add_subparsers(dest="command", required=True)

    a = sub.add_parser("analyze", help="analyse a video into tables + metrics.json")
    a.add_argument("video")
    a.add_argument("--out", required=True, help="output directory")
    a.add_argument("--config", default=None, help="YAML file deep-merged over config/default.yaml")
    a.add_argument("--device", default="auto", help="auto | cpu | 0 | cuda:0 (default auto)")
    a.add_argument("--singles", action="store_true", help="2-player mode")
    a.add_argument("--start", type=float, default=None, help="start time (s)")
    a.add_argument("--end", type=float, default=None, help="end time (s)")
    a.add_argument("--stride", type=int, default=None, help="process every N-th frame (overrides video.frame_stride)")
    a.add_argument("--no-video", action="store_true", help="do not write annotated.mp4 (not produced before M7)")
    a.add_argument("--no-report", action="store_true", help="do not write report.html")
    a.add_argument("--calib", default=None, help="calib.json from `pba calibrate` (static camera, court model skipped)")

    c = sub.add_parser("calibrate", help="one-time manual camera calibration -> calib.json")
    c.add_argument("video")
    c.add_argument("--out", default="calib.json", help="output calib.json (default calib.json)")
    c.add_argument("--frame-s", type=float, default=None, help="time of the frame to click on (default 10 s)")
    c.add_argument("--points", default=None, help="points.json: solve non-interactively (no window)")
    c.add_argument("--config", default=None)

    ra = sub.add_parser("reanalyze", help="re-run analysis from DIR/detections.jsonl.gz without inference")
    ra.add_argument("dir")
    ra.add_argument("--config", default=None)
    ra.add_argument("--singles", action="store_true")

    r = sub.add_parser("report", help="(re)build report.html from DIR tables")
    r.add_argument("dir")

    t = sub.add_parser("trends", help="aggregate metrics across matches (M7)")
    t.add_argument("dirs", nargs="+")
    t.add_argument("--out", default=None)

    q = sub.add_parser("qc", help="sanity checks on an output DIR, writes DIR/qc.json")
    q.add_argument("dir")
    q.add_argument("--config", default=None)

    lab = sub.add_parser("label", help="minimal labelling tool (M3)")
    lab.add_argument("video")
    lab.add_argument("--out", default="labels.json")

    sub.add_parser("gui", help="launch the optional desktop GUI (legacy, needs the [gui] extra)")
    return parser


def _cmd_analyze(args: argparse.Namespace) -> int:
    from .config import load_config
    from .pipeline import analyze_video
    from .report import write_report
    from .types import MatchMeta

    overrides = {"video": {"frame_stride": int(args.stride)}} if args.stride else None
    cfg = load_config(args.config, overrides=overrides)
    meta = MatchMeta(mode="singles" if args.singles else "doubles")
    camera = None
    if args.calib:
        from .calib import load_camera

        camera = load_camera(args.calib, cfg)
    match = analyze_video(
        args.video, args.out, cfg, meta, device=args.device, start_s=args.start, end_s=args.end, camera=camera
    )
    if not args.no_report:
        write_report(args.out)
    run = match.info.get("run", {})
    print(
        f"done: {run.get('frames_processed')} frames on {run.get('device')} "
        f"at {run.get('processed_fps') or 0:.2f} processed fps -> {args.out}"
    )
    return 0


def _cmd_calibrate(args: argparse.Namespace) -> int:
    from .calib.solve import CalibrationError
    from .calib.tool import run_interactive, solve_points_file, summary_lines
    from .config import load_config

    cfg = load_config(args.config)
    try:
        if args.points:
            cam = solve_points_file(args.video, args.points, args.out, cfg)
        else:
            t = float(args.frame_s) if args.frame_s is not None else float(cfg.calib.manual_frame_s)
            cam = run_interactive(args.video, args.out, t, cfg)
            if cam is None:
                print("calibration cancelled (nothing saved)", file=sys.stderr)
                return 1
    except (CalibrationError, ValueError, OSError) as exc:
        print(f"pba calibrate: {exc}", file=sys.stderr)
        return 1
    for line in summary_lines(cam):
        print(line)
    print(f"saved {args.out}")
    return 0


def _cmd_reanalyze(args: argparse.Namespace) -> int:
    from .config import load_config
    from .pipeline import reanalyze_dir
    from .report import write_report
    from .types import MatchMeta

    meta = MatchMeta(mode="singles" if args.singles else "doubles")
    match = reanalyze_dir(args.dir, load_config(args.config), meta)
    write_report(args.dir)
    print(f"re-analysed {match.info.get('n_frames')} frames -> {args.dir}")
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    from .report import write_report

    print(write_report(args.dir))
    return 0


def _cmd_qc(args: argparse.Namespace) -> int:
    from .checks import run_checks
    from .config import load_config

    report = run_checks(args.dir, load_config(args.config))
    for c in report["checks"]:
        print(f"[{'PASS' if c['passed'] else 'FAIL'}] {c['name']}: {c['detail']}")
    print(json.dumps({"passed": report["passed"], "qc_json": str(Path(args.dir) / "qc.json")}))
    return 0 if report["passed"] else 1


def _cmd_not_implemented(name: str) -> int:
    print(f"pba {name}: not implemented in M0", file=sys.stderr)
    return NOT_IMPLEMENTED_EXIT


def _cmd_gui(_args: argparse.Namespace) -> int:
    try:
        from .gui.app import main as gui_main
    except ImportError as exc:
        print(f"GUI unavailable ({exc}). Install with: pip install -e .[gui]", file=sys.stderr)
        return 1
    return int(gui_main([]))


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )
    if args.command == "analyze":
        return _cmd_analyze(args)
    if args.command == "calibrate":
        return _cmd_calibrate(args)
    if args.command == "report":
        return _cmd_report(args)
    if args.command == "reanalyze":
        return _cmd_reanalyze(args)
    if args.command == "qc":
        return _cmd_qc(args)
    if args.command == "gui":
        return _cmd_gui(args)
    return _cmd_not_implemented(args.command)


if __name__ == "__main__":
    raise SystemExit(main())
