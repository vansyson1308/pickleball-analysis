"""`pba` command line (SPEC §8)."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

NO_SCORE = "drills without serves: no point segmentation (sets rally.points false; give it again to reanalyze)"


def _build_parser() -> argparse.ArgumentParser:
    from . import __version__

    parser = argparse.ArgumentParser(prog="pba", description="Pickleball performance analytics")
    parser.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    parser.add_argument("--version", action="version", version=f"pba {__version__}")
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
    a.add_argument("--no-video", action="store_true", help="do not cut the rally clips (clips/, SPEC 5.10)")
    a.add_argument("--no-report", action="store_true", help="do not write report.html")
    a.add_argument("--calib", default=None, help="calib.json from `pba calibrate` (static camera, court model skipped)")
    a.add_argument("--roster", help="confirmed roster.json")
    a.add_argument("--corrections", help="ordered corrections.json")
    a.add_argument("--no-score", action="store_true", help=NO_SCORE)

    rn = sub.add_parser("run", help="one video to report.html and the film xem_ca_tran.mp4: every stage, timed into "
                        "DIR/run_summary.json; a re-run repeats only what changed (SPEC v2.22)")  # fmt: skip
    rn.add_argument("video")
    rn.add_argument("--out", required=True, help="output directory")
    rn.add_argument("--config", default=None, help="YAML file deep-merged over config/default.yaml")
    rn.add_argument("--roster", help="confirmed roster.json")
    rn.add_argument("--device", default="auto", help="auto | cpu | 0 | cuda:0 (default auto)")
    rn.add_argument("--mode", choices=["auto", "match", "rally"], default="auto", help="auto | match | rally (AC-8.8)")
    court = rn.add_mutually_exclusive_group()
    court.add_argument("--points", help="the court's named points.json from `pba review` panel 0. Sân")
    court.add_argument("--calib", help="a confirmed calib.json")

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
    ra.add_argument("--roster", help="confirmed roster.json (otherwise retain the run's roster)")
    ra.add_argument("--corrections", help="corrections.json (otherwise retain the run's operations)")
    ra.add_argument("--no-score", action="store_true", help=NO_SCORE)
    calibration = ra.add_mutually_exclusive_group()
    calibration.add_argument("--points", help="named points.json from review panel 0 (no inference)")
    calibration.add_argument("--calib", help="reuse a confirmed calib.json")

    review = sub.add_parser("review", help="build and open the offline Vietnamese review page")
    review.add_argument("dir")
    review.add_argument("--no-open", action="store_true", help="write the page without opening a browser")

    cl = sub.add_parser("clips", help="cut DIR/clips/<rally_id>.mp4, their overlay variants and clips/index.json")
    cl.add_argument("dir")
    cl.add_argument("--video", help="the video the run was analysed from (default: run.json's)")
    cl.add_argument("--no-overlay", action="store_true", help="the plain clips only (no overlay variants)")
    cl.add_argument("--config", default=None, help="a config YAML for the report it rewrites (its report: targets)")
    sh = sub.add_parser(
        "share", help="DIR/share/<rally_id>_9x16.mp4: vertical clips of the rallies with the most shots"
    )
    sh.add_argument("dir")
    sh.add_argument("--top", type=int, default=None, help="how many (default: the config's share.top)")
    sh.add_argument("--config", default=None, help="a config YAML (its share: keys)")

    r = sub.add_parser("report", help="(re)build report.html from DIR tables")
    r.add_argument("dir")
    r.add_argument("--config", default=None, help="a config YAML (its report: targets, min_n, max_clips)")
    r.add_argument("--history", nargs="+", default=None, metavar="DIR",
                   help="earlier match dirs: a named player's mean replaces his targets (SPEC v2.20)")  # fmt: skip

    st = sub.add_parser("state", help="write DIR/game_state.json from DIR's tables (SPEC v2.30)")
    st.add_argument("dir", help="run directory with parquet tables")
    st.add_argument("--config", default=None, help="optional config YAML (its report.trust_p)")

    t = sub.add_parser("trends", help="trends.csv + trends.html of the report's target KPIs across match dirs (AC-7.3)")
    t.add_argument("dirs", nargs="+", help="match dirs, in the order to show")
    t.add_argument("--out", required=True, help="the folder for trends.csv and trends.html")
    t.add_argument("--config", default=None, help="a config YAML (its report: targets)")

    q = sub.add_parser("qc", help="sanity checks on an output DIR, writes DIR/qc.json")
    q.add_argument("dir")
    q.add_argument("--config", default=None)

    po = sub.add_parser("pose", help="COCO-17 pose of the players near the ball -> DIR/pose.parquet (frozen input)")
    po.add_argument("dir", help="analysis directory (ball, players, detections, run.json)")
    po.add_argument("--video", required=True, help="the video the run was analysed from")
    po.add_argument("--device", default="auto")
    po.add_argument(
        "--hw-decode", action="store_true", help="Media Foundation hardware decoding (Windows; other pixels)"
    )
    po.add_argument("--config")
    po.add_argument(
        "--technique",
        action="store_true",
        help="add the technique checks' frames still missing (SPEC 5.8), from the run's shots, players and bounces",
    )

    kf = sub.add_parser(
        "keyframes",
        help="technique keyframes: DIR/keyframes/<shot_id>.jpg with skeleton and caption, linked from the technique "
        "table (run it after `pba reanalyze`, which links none)",
    )
    kf.add_argument("dir", help="analysis directory with technique, shots and pose tables")
    kf.add_argument("--video", required=True, help="the video the run was analysed from")
    kf.add_argument("--config")

    lab = sub.add_parser("label", help="keyboard-driven ground-truth labelling tool")
    lab.add_argument("video", help="the video; in --mode verify, QC's SAMPLE.json (it names the video)")
    lab.add_argument("--out", default="labels.json")
    lab.add_argument(
        "--mode", choices=["identity", "rally", "hit", "bounce", "ball", "contact", "verify"], default="identity"
    )
    lab.add_argument("--run", help="analysis directory: proposals, rally intervals; contact mode: contact candidates")
    lab.add_argument("--interval", type=float, help="identity sample interval in seconds (default 5)")
    lab.add_argument("--labeller", help="name of the human annotator (never signs off ground truth)")

    ev = sub.add_parser("eval-events", help="score a run's hits/bounces/contact candidates against labels.json")
    ev.add_argument("labels", help="labels.json with rallies and contacts (pba label --mode contact)")
    ev.add_argument("run", help="analysis directory with events.parquet (and contacts.parquet)")
    ev.add_argument("--json", dest="json_out", help="also write the numbers to this JSON file")

    ap = sub.add_parser("app", help="the local app (SPEC v2.24): library of matches, a new match, progress")
    ap.add_argument("--library", default=None, help="the library folder (default: the config's app.library)")
    ap.add_argument("--port", type=int, default=None, help="the port on 127.0.0.1 (default: the config's app.port)")
    ap.add_argument("--no-browser", action="store_true", help="do not open the browser")
    dr = sub.add_parser("doctor", help="check this machine: GPU, ffmpeg, models, disk (exit 0 when no error)")
    dr.add_argument("--library", default=None, help="the library folder whose free disk is checked")
    dr.add_argument("--json", dest="json_out", default=None, help="also write the findings to this JSON file")

    ing = sub.add_parser("ingest", help="any video -> DIR/source.mp4 + DIR/ingest.json with the capture checks (SPEC "
                         "v2.27); exit 3 when the verdict is fail")  # fmt: skip
    ing.add_argument("src", help="the video as the camera or the phone made it")
    ing.add_argument("--out", required=True, help="the folder for source.mp4 and ingest.json")
    ing.add_argument("--config", default=None, help="a config YAML (its ingest: limits)")
    pr = sub.add_parser("print", help="DIR/report.html -> DIR/report.pdf by headless Chromium (the installed Edge)")
    pr.add_argument("dir", help="a run folder with report.html")
    pr.add_argument("--out", default=None, help="the PDF (default: DIR/report.pdf)")
    jb = sub.add_parser("job", help="DIR/job.json -> the ingest, the court, `pba run`, report.pdf, DIR/outputs.json "
                        "(SPEC v2.27); exit 0 done, 2 needs_court, 3 failed")  # fmt: skip
    jb.add_argument("dir", help="the job's folder, with job.json; DIR/status.json says where it is")
    pk = sub.add_parser("package", help="render clips, reel, share clips and offline package.zip for DIR (SPEC v2.30)")
    pk.add_argument("dir", help="a completed job or run directory")
    pk.add_argument("--config", default=None, help="optional config YAML")
    bn = sub.add_parser("bench", help="the detectors at the configured settings timed on one segment of VIDEO -> FILE "
                        "(bench.json, SPEC v2.28)")  # fmt: skip
    bn.add_argument("video", help="the video (e.g. a job's source.mp4)")
    bn.add_argument("--out", required=True, help="bench.json")
    bn.add_argument("--start", type=float, default=None, help="the segment's start in seconds (default: the middle)")
    bn.add_argument("--seconds", type=float, default=60.0, help="the segment's length (default 60)")
    bn.add_argument("--streams", type=int, default=1, help="K copies decoded at once, batched into the one set of "
                    "models (default 1)")  # fmt: skip
    bn.add_argument("--config", default=None, help="a config YAML (the detectors' settings)")

    evh = sub.add_parser("eval", help="Evaluation harness: tier 0 pure-logic tests (< 30 s) and tier 1 "
                         "events->rallies->score + robustness set + flip list -> eval.json (SPEC v2.30)")  # fmt: skip
    evh.add_argument(
        "--tier", choices=["0", "1", "all"], default="1", help="0 (unit), 1 (eval set), or all (default 1)"
    )
    evh.add_argument("--set", dest="eval_set", default=None, help="QC evaluation set JSON (default qc/eval/dpub.json)")
    evh.add_argument("--full", action="store_true", help="recompute everything (ignore upstream cache on read)")
    evh.add_argument("--out", default="eval.json", help="output JSON path for tier 1 / all (default eval.json)")
    evh.add_argument("--clips", nargs="+", default=None, help="subset of clips to evaluate")
    evh.add_argument("--workers", type=int, default=None, help="parallel worker processes")
    evh.add_argument("--config", default=None, help="optional config YAML override")
    evh.add_argument("--decoder", choices=["rules", "soft"], default=None, help="override rally.decoder")
    evh.add_argument("--cache-dir", default=None, help="upstream cache dir (default runs/eval_cache)")

    sub.add_parser("gui", help="launch the optional desktop GUI (legacy, needs the [gui] extra)")
    return parser


def _cmd_ingest(args: argparse.Namespace) -> int:
    from .ingest import IngestError, ingest

    try:
        doc = ingest(args.src, args.out, args.config)
    except IngestError as exc:
        print(f"pba ingest: {exc}", file=sys.stderr)
        return 3
    for c in doc["checks"]:
        print(f"{c['id']:<10} {c['level']:<4} {c['value']!s:<8} {c['message']}".rstrip())
    out = doc["out"]
    how = "chép nguyên" if out["reencoded"] is False else "mã hoá lại" if out["reencoded"] else "không tạo"
    print(f"verdict {doc['verdict']}; source.mp4 {how}; {doc['seconds']} s -> {Path(args.out) / 'ingest.json'}")
    return 3 if doc["verdict"] == "fail" else 0


def _cmd_bench(args: argparse.Namespace) -> int:
    from .bench import bench, table

    doc = bench(args.video, args.start, args.seconds, args.config, args.streams)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(table(doc))
    print(f"-> {out}")
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    from .eval import ControlMismatchError, format_table, run_tier0, run_tier1

    doc: dict = {}
    rc = 0
    if args.tier in ("0", "all"):
        t0 = run_tier0(workers=args.workers)
        doc["tier0"] = {k: v for k, v in t0.items() if k != "output"}
        print(f"pba eval (tier 0): {t0['summary']} in {t0['seconds']:.2f} s ({t0['n_files']} files)")
        if t0["returncode"] != 0:
            if t0["output"]:
                print(t0["output"], file=sys.stderr)
            rc = int(t0["returncode"])
            if args.tier == "0":
                return rc
    if args.tier in ("1", "all"):
        try:
            t1 = run_tier1(
                set_path=args.eval_set,
                clips=args.clips,
                workers=args.workers,
                full=args.full,
                cache_dir=args.cache_dir,
                config_path=args.config,
                decoder=args.decoder,
            )
        except ControlMismatchError as exc:
            print(f"pba eval: REFUSED — zero-noise control mismatch: {exc}", file=sys.stderr)
            return 3
        print(format_table(t1))
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = t1 if args.tier == "1" else {"tier0": doc["tier0"], "tier1": t1}
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"-> {out}")
    return rc


def _cmd_print(args: argparse.Namespace) -> int:
    from .report.printpdf import PrintError, print_report

    try:
        print(print_report(args.dir, args.out))
    except PrintError as exc:
        print(f"pba print: {exc}", file=sys.stderr)
        return 1
    return 0


def _cmd_job(args: argparse.Namespace) -> int:
    from .job import EXIT, run_job

    try:
        st = run_job(args.dir)
    except Exception as exc:  # noqa: BLE001 - not even status.json could be written: still the failed exit
        print(f"failed (internal): {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT["failed"]
    code, state = (st.get("error") or {}).get("code"), st.get("state", "failed")  # another job's: its status as is
    print(f"{state}{f' ({code})' if code else ''}: {st.get('message', '')}")
    return EXIT.get(state, 3)


def _library(arg: str | None) -> Path:
    from .config import load_config

    return Path(arg or load_config().app.library).expanduser()


def _hold() -> None:
    """The console stays open on an error until Enter (EOF-safe: with no console or no stdin it does not wait)."""
    try:
        input("Nhấn Enter để đóng.")
    except (EOFError, OSError, RuntimeError):
        pass


def _cmd_app(args: argparse.Namespace) -> int:
    """`pba app`; an error before or while it serves keeps the console open with its traceback, also written to the
    library's app.log when the library is known (SPEC v2.25, Answer 92)."""
    library = Path(args.library).expanduser() if args.library else None
    try:
        from .app import serve
        from .config import load_config

        cfg = load_config().app
        library = _library(args.library)
        port = int(cfg.port if args.port is None else args.port)
        return serve(library, port, bool(cfg.open_browser) and not args.no_browser)
    except Exception as exc:  # noqa: BLE001 - the coach must see why it did not start
        import traceback

        traceback.print_exc()
        if library is not None and not getattr(exc, "pba_logged", False):
            try:
                from .app import app_log

                library.mkdir(parents=True, exist_ok=True)
                app_log(library).error("start failed", exc_info=exc)
            except Exception:  # noqa: BLE001 - no log possible: the console still shows it
                pass
        print("Pickleball Analysis không khởi động được (chi tiết ở trên và trong app.log của thư viện).")
        _hold()
        return 1


def _cmd_doctor(args: argparse.Namespace) -> int:
    from .doctor import main as doctor

    return doctor(_library(args.library), args.json_out)


def _cmd_analyze(args: argparse.Namespace) -> int:
    from .config import load_config
    from .io.roster import load_corrections, load_roster
    from .pipeline import analyze_video
    from .report import write_report
    from .report.html import report_config
    from .types import MatchMeta

    overrides = {"video": {"frame_stride": int(args.stride)}} if args.stride else {}
    cfg = report_config(load_config(args.config, overrides=overrides | _no_score(args)))  # its targets checked first
    meta = MatchMeta(
        mode="singles" if args.singles else "doubles", scoring=cfg.score.scoring, game_to=int(cfg.score.game_to)
    )
    if args.roster:
        meta.roster = load_roster(args.roster)
    camera = None
    if args.calib:
        from .calib import load_camera

        camera = load_camera(args.calib, cfg)
    match = analyze_video(
        args.video,
        args.out,
        cfg,
        meta,
        device=args.device,
        start_s=args.start,
        end_s=args.end,
        camera=camera,
        corrections=load_corrections(args.corrections) if args.corrections else None,
    )
    if not args.no_video and match.info.get("calibration", {}).get("status") != "failed":
        _clips(args.out, args.video, cfg)
    if not args.no_report:
        write_report(args.out, cfg)
    if _needs_calibration(match, args.out):
        return 3
    run = match.info.get("run", {})
    print(
        f"done: {run.get('frames_processed')} frames on {run.get('device')} "
        f"at {run.get('processed_fps') or 0:.2f} processed fps -> {args.out}"
    )
    return 0


def _no_score(args: argparse.Namespace) -> dict:
    """`--no-score` (SPEC 8, drills without serves): no point segmentation, the decoder types the whole clip."""
    return {"rally": {"points": False}} if args.no_score else {}


def _needs_calibration(match, directory: str) -> bool:
    if match.info.get("calibration", {}).get("status") != "failed":
        return False
    print(
        f'Calibration failed: run `pba review "{directory}"`, save points.json in panel 0. San, '
        f'then `pba reanalyze "{directory}" --points points.json` (detections saved).'
    )
    return True


def _cmd_run(args: argparse.Namespace) -> int:
    from .report.clips import ClipsError
    from .runner import run_job
    from .stages import Job

    try:
        return run_job(Job(Path(args.video), Path(args.out), args.config, args.roster, args.points, args.calib,
                           args.device, args.mode))  # fmt: skip
    except ClipsError as exc:  # ffmpeg's own words; the summary says "failed", a re-run resumes there
        print(f"pba run: {exc}", file=sys.stderr)
        return 1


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
    from .calib.review import camera_for_replay
    from .config import load_config
    from .io.roster import load_corrections, load_roster, parse_meta
    from .pipeline import reanalyze_dir, with_config_format
    from .report import write_report
    from .report.html import report_config

    run = json.loads((Path(args.dir) / "run.json").read_text(encoding="utf-8"))
    meta = parse_meta(run.get("match_meta", {}))
    if args.singles:
        meta.mode = "singles"
    if args.roster:
        meta.roster = load_roster(args.roster)
    cfg = report_config(load_config(args.config, overrides=_no_score(args)))  # its targets checked first
    meta = with_config_format(meta, cfg)  # the match format comes from the config, as for `analyze`
    camera = camera_for_replay(args.points, args.calib, tuple(run["image_size"]), cfg)
    match = reanalyze_dir(
        args.dir,
        cfg,
        meta,
        corrections=load_corrections(args.corrections) if args.corrections else None,
        camera=camera,
    )
    write_report(args.dir, cfg)
    if _needs_calibration(match, args.dir):
        return 3
    for report in match.metrics["tracking"].get("corrections", []):
        target = f" {report['player_id']} at frame {report['frame']}" if report["op"] == "tag" else ""
        counts = ", ".join(f"{key}={report[key]}" for key in ("added", "removed", "relabelled", "updated"))
        detail = f"; rallies updated={report['rallies_updated']}" if "rallies_updated" in report else ""
        warning = f"; WARNING: {report['warning']}" if "warning" in report else ""
        print(f"op {report['index'] + 1} {report['op']}{target}: rows {counts}{detail}{warning}")
    print(f"re-analysed {match.info.get('n_frames')} frames -> {args.dir}")
    return 0


def _clips(directory: str, video: str, cfg=None) -> None:
    """`analyze`'s clips (SPEC 8: unless --no-video). Without ffmpeg, or when it fails, the analysis and its report
    stand and the log says why (`write_clips` leaves no index, so the report links no clip)."""
    from .report import write_clips
    from .report.clips import ClipsError

    try:
        write_clips(directory, video, config=cfg)
    except (OSError, ClipsError) as exc:
        logging.getLogger(__name__).warning("no clips: %s (then `pba clips %s`)", exc, directory)


def _cmd_clips(args: argparse.Namespace) -> int:
    from .config import load_config
    from .report import write_clips, write_report
    from .report.clips import ClipsError
    from .report.html import report_config

    out, cfg = Path(args.dir), report_config(load_config(args.config) if args.config else None)  # checked first
    video = args.video or json.loads((out / "run.json").read_text(encoding="utf-8")).get("video")
    if not video or not Path(video).is_file():
        raise FileNotFoundError(f"video not found: {video} (give --video)")
    try:
        index = write_clips(out, video, overlay=not args.no_overlay, config=cfg)
    except ClipsError as exc:
        print(f"pba clips: {exc}", file=sys.stderr)
        return 1
    write_report(out, cfg)  # its rally list links the clips
    took = json.loads((out / "run.json").read_text(encoding="utf-8"))["clips_seconds"]
    print(f"clips: {took['clips']} rallies in {took['total']:.0f} s -> {index}")
    return 0


def _cmd_share(args: argparse.Namespace) -> int:
    """`pba share DIR [--top N]` (SPEC v2.23, v2.24): the vertical clips from the run's plain clips, the overlay's
    marks drawn on them."""
    from .config import load_config
    from .report.clips import ClipsError
    from .report.share import write_share

    if args.top is not None and args.top < 0:
        raise ValueError(f"--top must be a whole number >= 0, got {args.top}")
    try:
        paths = write_share(args.dir, args.top, load_config(args.config))
    except ClipsError as exc:
        print(f"pba share: {exc}", file=sys.stderr)
        return 1
    print(f"share: {len(paths)} clips -> {Path(args.dir) / 'share'}")
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    from .config import load_config
    from .report import write_report
    from .report.html import report_config

    cfg = report_config(load_config(args.config) if args.config else None)
    print(write_report(args.dir, cfg, history=args.history))
    return 0


def _cmd_state(args: argparse.Namespace) -> int:
    from .config import load_config
    from .state import write_game_state_from_dir

    cfg = load_config(args.config) if args.config else None
    path = write_game_state_from_dir(args.dir, cfg)
    print(f"state: {path.stat().st_size} bytes -> {path}")
    return 0


def _cmd_trends(args: argparse.Namespace) -> int:
    from .config import load_config
    from .report import write_trends
    from .report.html import report_config

    cfg = report_config(load_config(args.config) if args.config else None)  # its targets checked first
    print(write_trends(args.dirs, args.out, cfg))
    return 0


def _cmd_review(args: argparse.Namespace) -> int:
    import webbrowser

    from .report.review import write_review

    page = write_review(Path(args.dir))
    print(page)
    if not args.no_open:
        webbrowser.open(page.resolve().as_uri())
    return 0


def _cmd_label(args: argparse.Namespace) -> int:
    from .label.tool import run_label, run_verify

    if args.mode == "verify":  # the positional argument is QC's SAMPLE.json
        return run_verify(args.video, labeller=args.labeller)

    return run_label(
        args.video, args.out, mode=args.mode, run_dir=args.run, interval_s=args.interval, labeller=args.labeller
    )


def _cmd_pose(args: argparse.Namespace) -> int:
    import pandas as pd

    from .config import load_config
    from .detect.device import resolve_device
    from .detect.pose import run_pose
    from .io.detections import DETECTIONS_FILE, load_detections
    from .io.writers import read_table, write_json, write_table

    out = Path(args.dir)
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    cfg, device = load_config(args.config), resolve_device(args.device)
    if args.technique:  # SPEC 5.8: only the technique's frames not posed yet, tagged so the event code never reads them
        from .stages import technique_pose

        pose, record = technique_pose(out, args.video, cfg, device, hw=args.hw_decode)
        run.update(record)
        seconds, backend, targets = (record[f"pose_technique_{k}"] for k in ("seconds", "video_backend", "targets"))
    else:
        stream = sorted(load_detections(out / DETECTIONS_FILE), key=lambda fd: fd.frame)
        size, fps = tuple(int(v) for v in run["image_size"]), float(run["fps_source"])
        ball, players = read_table(out, "ball"), read_table(out, "players")
        pose, seconds, backend, targets = run_pose(args.video, ball, players, stream, fps, size, cfg, device,
                                                   hw=args.hw_decode)  # fmt: skip
        run.update(pose_seconds=round(seconds, 1), pose_rows=len(pose), pose_targets=targets, pose_device=device)
        run["pose_video_backend"] = backend
        if (out / "pose.parquet").exists():  # the technique's own rows stay (`--technique` added them)
            from .technique.checks import TECH_SOURCE

            old = read_table(out, "pose")
            old = old[old.source.astype(str).str.endswith(TECH_SOURCE)]
            fresh = pd.MultiIndex.from_frame(pose[["frame", "player_id"]])
            pose = pd.concat([pose, old[~pd.MultiIndex.from_frame(old[["frame", "player_id"]]).isin(fresh)]],
                             ignore_index=True)  # fmt: skip
    write_table(pose, "pose", out)
    write_json(run, out / "run.json")
    print(f"pose: {len(pose)} rows; posed {targets} player-frames in {seconds:.0f} s on {device} ({backend})"
          f" -> {out / 'pose.parquet'}")  # fmt: skip
    return 0


def _cmd_keyframes(args: argparse.Namespace) -> int:
    from .config import load_config
    from .io.writers import read_table, write_table
    from .technique.keyframes import write_keyframes

    out = Path(args.dir)
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    tables = {name: read_table(out, name) for name in ("technique", "shots", "pose", "players")}
    size, fps = tuple(int(v) for v in run["image_size"]), float(run["fps_source"])
    technique, n, seconds = write_keyframes(args.video, tables, out, size, fps, load_config(args.config))
    write_table(technique, "technique", out)  # keyframe_path of the shots whose keyframe was written
    print(f"keyframes: {n} in {seconds:.0f} s -> {out / 'keyframes'}")
    return 0


def _cmd_eval_events(args: argparse.Namespace) -> int:
    from .io.writers import write_json
    from .label.eval_events import evaluate_events, format_report, load_labels

    result = evaluate_events(load_labels(args.labels), args.run)
    print(format_report(result))
    if args.json_out:
        print(write_json(result, Path(args.json_out)))
    return 0


def _cmd_qc(args: argparse.Namespace) -> int:
    from .checks import run_checks
    from .config import load_config

    report = run_checks(args.dir, load_config(args.config))
    for c in report["checks"]:
        print(f"[{'PASS' if c['passed'] else 'FAIL'}] {c['name']}: {c['detail']}")
    print(json.dumps({"passed": report["passed"], "qc_json": str(Path(args.dir) / "qc.json")}))
    return 0 if report["passed"] else 1


def _cmd_package(args: argparse.Namespace) -> int:
    from .package import package_job

    res = package_job(args.dir, config=args.config)
    print(f"package: {res['state']} -> {res['package']}")
    return 0


def _cmd_gui(_args: argparse.Namespace) -> int:
    try:
        from .gui.app import main as gui_main
    except ImportError as exc:
        print(f"GUI unavailable ({exc}). Install with: pip install -e .[gui]", file=sys.stderr)
        return 1
    return int(gui_main([]))


def _dispatch(args: argparse.Namespace) -> int:
    if args.command == "analyze":
        return _cmd_analyze(args)
    if args.command == "run":
        return _cmd_run(args)
    if args.command == "calibrate":
        return _cmd_calibrate(args)
    if args.command == "report":
        return _cmd_report(args)
    if args.command == "state":
        return _cmd_state(args)
    if args.command == "clips":
        return _cmd_clips(args)
    if args.command == "share":
        return _cmd_share(args)
    if args.command == "reanalyze":
        return _cmd_reanalyze(args)
    if args.command == "qc":
        return _cmd_qc(args)
    if args.command == "gui":
        return _cmd_gui(args)
    if args.command == "review":
        return _cmd_review(args)
    if args.command == "label":
        return _cmd_label(args)
    if args.command == "pose":
        return _cmd_pose(args)
    if args.command == "keyframes":
        return _cmd_keyframes(args)
    if args.command == "eval-events":
        return _cmd_eval_events(args)
    if args.command == "trends":
        return _cmd_trends(args)
    if args.command == "app":
        return _cmd_app(args)
    if args.command == "doctor":
        return _cmd_doctor(args)
    if args.command == "ingest":
        return _cmd_ingest(args)
    if args.command == "print":
        return _cmd_print(args)
    if args.command == "job":
        return _cmd_job(args)
    if args.command == "package":
        return _cmd_package(args)
    if args.command == "bench":
        return _cmd_bench(args)
    if args.command == "eval":
        return _cmd_eval(args)
    raise NotImplementedError(f"no handler for {args.command!r}")  # every subcommand has one (argparse refuses others)


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Vietnamese on a Windows pipe (a cp1252 code page) never raises
        if stream is not None and (getattr(stream, "encoding", "") or "").lower().replace("-", "") != "utf8":
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError):
                pass
    args = _build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )
    if args.command == "app":  # before any engine import: its own errors keep the console open (Answer 92)
        return _cmd_app(args)
    from .calib.solve import CalibrationError

    try:
        return _dispatch(args)
    except (CalibrationError, ValueError, KeyError, OSError, NotImplementedError) as exc:
        print(f"pba {args.command}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
