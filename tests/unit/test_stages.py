"""`pba run` (SPEC v2.22): the stages in order, timed into run_summary.json; the stop for the court's points (exit 3,
one Vietnamese message naming the next command); a re-run that redoes only what its inputs changed, never the
detections twice. The stages here are stand-ins that write their outputs (the real ones are each tested elsewhere);
the court's points are a stand-in camera too (solving them is `calib`'s)."""

from __future__ import annotations

import fnmatch
import json
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import pytest

from pickleball_analysis import runner as R
from pickleball_analysis import stages as S

ORDER = ["analyze", "tables", "pose", "reanalyze", "keyframes", "clips", "reel", "report", "qc", "share"]
ROSTER = str(Path(__file__).parents[2] / "qc" / "fixtures" / "pub" / "pirates-daytona_roster.json")


class Cam:
    def __init__(self, source: str) -> None:
        self.source = source

    def to_dict(self) -> dict:
        return {"from": Path(self.source).read_text(encoding="utf-8")}


@pytest.fixture(autouse=True)
def points_camera(monkeypatch):
    monkeypatch.setattr(S, "camera", lambda job, cfg, run: Cam(job.points) if job.points else None)


def video(path: Path) -> Path:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (64, 48))
    for i in range(20):
        writer.write(np.full((48, 64, 3), i * 10, np.uint8))
    writer.release()
    return path


def plan(out: Path, calls: list, calibration: str = "manual", fail: str | None = None) -> list:
    """Stand-in stages: each writes its output; analyze's tables carry `calibration`, the tables stage's "manual"."""

    def step(name: str):
        def run() -> None:
            calls.append(name)
            if name == fail:
                raise OSError(f"{name} broke")
            target = out / S.OUTPUT[name]
            if name == "keyframes":
                target.mkdir(parents=True, exist_ok=True)
                return
            target.parent.mkdir(parents=True, exist_ok=True)
            body = {"qc": {"passed": True}, "reel": {"video": "xem_ca_tran.mp4", "chapters": []}}.get(name, {})
            target.write_text(json.dumps(body), encoding="utf-8")
            if name in ("analyze", "tables"):  # analyze writes the tables too
                (out / S.OUTPUT["tables"]).write_text("{}", encoding="utf-8")
                status = calibration if name == "analyze" else "manual"
                (out / "metrics.json").write_text(json.dumps({"calibration": {"status": status}}), encoding="utf-8")

        return run

    return [(name, step(name)) for name in ORDER]


def summary(out: Path) -> dict:
    return json.loads((out / S.SUMMARY).read_text(encoding="utf-8"))


def test_the_real_stages_are_the_summarys_in_order(tmp_path):
    job = S.Job(tmp_path / "v.mp4", tmp_path / "out")
    assert [name for name, _ in S.steps(job, {}, None)] == ORDER == list(S.OUTPUT)


def test_a_fresh_run_times_every_stage_into_its_summary(tmp_path):
    job, calls = S.Job(video(tmp_path / "v.mp4"), tmp_path / "out"), []
    assert R.run_job(job, plan(job.out, calls)) == 0
    assert calls == [n for n in ORDER if n != "tables"]  # analyze made the tables on these inputs
    s = summary(job.out)
    assert list(s["stages"]) == calls and s["status"] == "done" and s["qc_passed"] is True
    assert s["video_s"] == 2.0 and s["total_s"] == round(sum(s["stages"].values()), 1)
    assert set(s["keys"]) == set(ORDER) and s["reused"] == [] and s["this_run_s"] >= 0


def test_the_run_stops_for_the_courts_points_then_resumes_without_detecting_again(tmp_path, capsys):
    job, calls = S.Job(video(tmp_path / "v.mp4"), tmp_path / "out", roster=ROSTER), []
    assert R.run_job(job, plan(job.out, calls, calibration="failed")) == S.NEEDS_CALIBRATION == 3
    said = capsys.readouterr().out
    assert calls == ["analyze"] and summary(job.out)["status"] == "needs_calibration"
    assert "Chưa khóa được sân" in said and f'pba review "{job.out}"' in said and "0. Sân" in said
    assert f'pba run "{job.video}" --out "{job.out}" --points points.json --roster "{ROSTER}"' in said
    again = []
    assert R.run_job(job, plan(job.out, again, calibration="failed")) == 3 and again == []  # nothing new: same stop
    points = tmp_path / "points.json"
    points.write_text('{"points": []}', encoding="utf-8")
    resumed = S.Job(job.video, job.out, roster=ROSTER, points=str(points))
    assert R.run_job(resumed, plan(job.out, again)) == 0
    assert again == ORDER[1:]  # the tables from the saved detections with the points, then the rest
    s = summary(job.out)
    assert s["reused"] == ["analyze"] and list(s["stages"]) == ORDER and s["status"] == "done"


def test_a_rerun_redoes_only_the_stages_whose_inputs_changed(tmp_path, monkeypatch):
    job, calls = S.Job(video(tmp_path / "v.mp4"), tmp_path / "out"), []
    R.run_job(job, plan(job.out, calls))
    calls.clear()
    assert R.run_job(job, plan(job.out, calls)) == 0 and calls == []  # everything reused
    cfg = tmp_path / "coach.yaml"
    cfg.write_text("report:\n  min_n: 4\n", encoding="utf-8")
    assert R.run_job(S.Job(job.video, job.out, config=str(cfg)), plan(job.out, calls)) == 0
    assert calls == ["report"]  # a report setting: the report only
    (job.out / "clips" / "index.json").unlink()  # an output gone: its stage and those reading it
    calls.clear()
    R.run_job(S.Job(job.video, job.out, config=str(cfg)), plan(job.out, calls))
    assert calls == ["clips", "reel", "report", "share"]
    (job.out / "xem_ca_tran.json").write_text('{"video": "xem_ca_tran.mp4", "chapters": [{"rally_id": 1, "t": 0}]}')
    calls.clear()  # chapters without their film: the reel again
    R.run_job(S.Job(job.video, job.out, config=str(cfg)), plan(job.out, calls))
    assert calls == ["reel", "report"]
    cfg.write_text("report:\n  min_n: 4\noverlay:\n  trail_max_jump_px: 120\n", encoding="utf-8")
    calls.clear()  # the trail's limits (SPEC v2.23): the overlay clips and what reads them, never the tables
    R.run_job(S.Job(job.video, job.out, config=str(cfg)), plan(job.out, calls))
    assert calls == ["clips", "reel", "report", "share"]
    cfg.write_text("report:\n  min_n: 4\noverlay:\n  trail_max_jump_px: 120\nshare:\n  top: 3\n", encoding="utf-8")
    calls.clear()  # the vertical clips' setting: those only
    R.run_job(S.Job(job.video, job.out, config=str(cfg)), plan(job.out, calls))
    assert calls == ["share"]
    cfg.write_text(cfg.read_text(encoding="utf-8") + "ingest:\n  crf: 20\n  court_frames: 6\n", encoding="utf-8")
    calls.clear()  # the ingest's settings (SPEC v2.27): before the run, no stage of it
    R.run_job(S.Job(job.video, job.out, config=str(cfg)), plan(job.out, calls))
    assert calls == []
    cfg.write_text("report:\n  min_n: 4\n", encoding="utf-8")
    R.run_job(S.Job(job.video, job.out, config=str(cfg)), plan(job.out, []))
    versions = dict.fromkeys(("tables", "clips", "reel", "share", "report"), 1)
    monkeypatch.setattr(S, "code_digest", lambda c, stage="tables": versions[stage])
    R.run_job(S.Job(job.video, job.out, config=str(cfg)), plan(job.out, []))
    for changed, redone in (("report", ["report"]), ("reel", ["reel", "report"]), ("share", ["share"]),
                            ("clips", ["clips", "reel", "report", "share"]), ("tables", ORDER[1:])):  # fmt: skip
        versions[changed] += 1
        calls.clear()  # a stage's own code changed: that stage and those reading it
        R.run_job(S.Job(job.video, job.out, config=str(cfg)), plan(job.out, calls))
        assert calls == redone, (changed, calls)
    cfg.write_text("report:\n  min_n: 4\nqc:\n  max_player_speed_mps: 7.0\n", encoding="utf-8")
    calls.clear()  # qc's speed bound is the KPIs' and the technique's too
    R.run_job(S.Job(job.video, job.out, config=str(cfg)), plan(job.out, calls))
    assert calls == ORDER[1:]
    (job.out / "run.json").write_text(json.dumps({"corrections": [{"op": "swap"}]}), encoding="utf-8")
    calls.clear()  # corrections made in `pba review` (run.json's): the tables again
    R.run_job(S.Job(job.video, job.out, config=str(cfg)), plan(job.out, calls))
    assert calls == ORDER[1:]


def test_an_analyze_that_failed_after_its_detections_keeps_them(tmp_path):
    """The detections are whole once run.json is written after them: a failure later in the stage (the review
    page) leaves them reused; the tables stage makes the rest again."""
    job, calls = S.Job(video(tmp_path / "v.mp4"), tmp_path / "out"), []
    stages = plan(job.out, calls)

    def analyze_then_fail() -> None:
        stages[0][1]()
        (job.out / "run.json").write_text("{}", encoding="utf-8")
        raise OSError("the disk is full")

    with pytest.raises(OSError, match="disk is full"):
        R.run_job(job, [("analyze", analyze_then_fail), *stages[1:]])
    calls.clear()
    assert R.run_job(job, plan(job.out, calls)) == 0 and calls == ORDER[1:]
    assert summary(job.out)["reused"] == ["analyze"]


def test_the_pose_stage_poses_afresh(tmp_path, monkeypatch):
    import pickleball_analysis.io.writers as W

    seen = {}
    monkeypatch.setattr(S, "technique_pose", lambda *a, **k: (seen.update(k), (pd.DataFrame(), {}))[1])
    monkeypatch.setattr(W, "write_table", lambda *a: None)
    monkeypatch.setattr(W, "write_json", lambda *a: None)
    S.pose(S.Job(tmp_path / "v.mp4", tmp_path), {})
    assert seen == {"fresh": True}


def test_the_camera_and_roster_a_run_used_count_not_the_arguments_that_named_them(tmp_path):
    """A re-run of the first command after a run with the points reuses the tables made with them (the run keeps its
    manual camera and roster, as `pba reanalyze` does)."""
    points = tmp_path / "points.json"
    points.write_text('{"points": [1]}', encoding="utf-8")
    first, calls = S.Job(video(tmp_path / "v.mp4"), tmp_path / "out", roster=ROSTER, points=str(points)), []
    R.run_job(first, plan(first.out, calls))
    run = {"manual_camera": Cam(str(points)).to_dict(), "match_meta": {"mode": "doubles", "roster": None}}
    from pickleball_analysis.io.roster import load_roster, roster_dict

    run["match_meta"]["roster"] = roster_dict(load_roster(ROSTER))
    (first.out / "run.json").write_text(json.dumps(run), encoding="utf-8")  # what analyze / reanalyze record
    R.run_job(first, plan(first.out, calls))
    calls.clear()
    assert R.run_job(S.Job(first.video, first.out), plan(first.out, calls)) == 0 and calls == []


def test_a_failed_stage_leaves_the_summary_failed_with_the_stages_before(tmp_path):
    job, calls = S.Job(video(tmp_path / "v.mp4"), tmp_path / "out"), []
    with pytest.raises(OSError, match="clips broke"):
        R.run_job(job, plan(job.out, calls, fail="clips"))
    s = summary(job.out)
    assert s["status"] == "failed" and list(s["stages"]) == ["analyze", "pose", "reanalyze", "keyframes"]
    calls.clear()
    assert R.run_job(job, plan(job.out, calls)) == 0 and calls == ["clips", "reel", "report", "qc", "share"]
    calls.clear()  # a stage made again drops the seconds of those after it until they are made again
    (job.out / "pose.parquet").unlink()
    with pytest.raises(OSError, match="keyframes broke"):
        R.run_job(job, plan(job.out, calls, fail="keyframes"))
    assert list(summary(job.out)["stages"]) == ["analyze", "pose", "reanalyze"]


def test_a_folder_with_other_detections_is_refused_never_overwritten(tmp_path, capsys):
    from pickleball_analysis.cli import main

    out = tmp_path / "out"
    out.mkdir()
    (out / "detections.jsonl.gz").write_bytes(b"an earlier pba analyze")
    job = S.Job(video(tmp_path / "v.mp4"), out)
    with pytest.raises(ValueError, match="đã có phần phát hiện"):
        R.run_job(job, plan(out, []))
    assert (out / "detections.jsonl.gz").read_bytes() == b"an earlier pba analyze"
    assert main(["run", str(job.video), "--out", str(out)]) == 1 and "--out mới" in capsys.readouterr().err


def test_pba_run_refuses_a_mistyped_target_before_any_stage(tmp_path, capsys):
    from pickleball_analysis.cli import main

    cfg = tmp_path / "bad.yaml"
    cfg.write_text("report:\n  targets:\n    K10_popup_rate: {target: 0.1, better: high, scale: 0.1}\n", "utf-8")
    assert main(["run", str(video(tmp_path / "v.mp4")), "--out", str(tmp_path / "o"), "--config", str(cfg)]) == 1
    assert "report.targets.K10_popup_rate" in capsys.readouterr().err and not (tmp_path / "o").exists()


def test_each_file_of_the_package_counts_in_the_digest_of_the_stage_that_runs_it(monkeypatch):
    """The real split: identity flags and the review page (report/) are the tables' code, overlay.py the clips', the
    page's sections the report's; the command line counts nowhere; line ends never count."""
    from pickleball_analysis.config import load_config

    cfg, real = load_config(), Path.read_bytes
    before = {s: S.code_digest(cfg, s) for s in ("tables", "clips", "reel", "share", "report")}
    for name, moved in (("identity.py", {"tables"}), ("review.py", {"tables"}), ("overlay.py", {"clips"}),
                        ("reel.py", {"reel"}), ("sections.py", {"report"}), ("kpis.py", {"tables"}), ("cli.py", set()),
                        ("pickleball_analysis/runner.py", set()),  # Answer 90 (detect/runner.py is the tables')
                        ("pickleball_analysis/ingest.py", set()),  # SPEC v2.27: before the run, none of its output
                        ("printpdf.py", set()),  # SPEC v2.27: the report's PDF, after the run (not the report's look)
                        ("pickleball_analysis/job.py", set()),  # SPEC v2.27: the whole job around `pba run`
                        ("pickleball_analysis/bench.py", set()),  # SPEC v2.28: the detectors timed, no run output
                        ("player.py", {"report"}), ("player.js", {"report"}), ("player.css", {"report"}),
                        ("report.css", {"report"}), ("cover.svg", {"report"}),  # SPEC v2.25: the page's look
                        ("open-sans-vietnamese-700-normal.woff2", {"report"}), ("court.js", {"tables"}),
                        ("share.py", {"share"})):  # fmt: skip
        hit = (lambda p, n=name: p.as_posix().endswith("/" + n)) if "/" in name else (lambda p, n=name: p.name == n)
        monkeypatch.setattr(Path, "read_bytes", lambda p, h=hit: real(p) + (b"#" if h(p) else b""))
        after = {s: S.code_digest(cfg, s) for s in before}
        assert {s for s in before if after[s] != before[s]} == moved, name
    monkeypatch.setattr(Path, "read_bytes", lambda p: real(p).replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert {s: S.code_digest(cfg, s) for s in before} == before
    pkg = Path(S.__file__).parent  # every entry of STAGE_CODE names a file that is there
    for pattern in (p for pats in S.STAGE_CODE.values() for p in pats):
        assert any(f.relative_to(pkg).as_posix() == pattern or fnmatch.fnmatchcase(f.relative_to(pkg).as_posix(), pattern)
                   for f in pkg.rglob("*") if f.is_file()), pattern  # fmt: skip


def test_a_stage_made_again_makes_again_what_reads_it():
    assert S.downstream("clips") == {"reel", "share", "report"} and S.downstream("pose") == set(ORDER[3:])
    assert S.downstream("share") == set()
    assert S.downstream("keyframes") == {"report"} and S.downstream("qc") == set()


def test_pba_runs_pose_stage_poses_the_technique_frames_again_where_pba_pose_adds_only_the_missing(
    tmp_path, monkeypatch
):
    """Tables made again may name another player at a frame: `pba run` poses the technique's frames afresh (its old
    rows dropped, the plain pose's kept); `pba pose --technique` adds only the frames not posed yet."""
    import pickleball_analysis.detect.pose as P
    import pickleball_analysis.io.detections as D
    import pickleball_analysis.io.writers as W
    import pickleball_analysis.technique.checks as T

    tag = T.TECH_SOURCE
    (tmp_path / "run.json").write_text(json.dumps({"image_size": [64, 48], "fps_source": 10.0}), encoding="utf-8")
    old = pd.DataFrame({"frame": [10, 11], "player_id": ["A1", "A1"], "source": ["yolo" + tag, "yolo"]})
    tables = {"pose": old, "events": pd.DataFrame({"type": ["bounce"]}), "ball": None, "players": None, "shots": None}
    asked = []
    monkeypatch.setattr(W, "read_table", lambda out, name: tables[name])
    monkeypatch.setattr(D, "load_detections", lambda path: [])
    monkeypatch.setattr(T, "technique_targets", lambda *a: pd.DataFrame({"frame": [10, 12], "player_id": ["A1"] * 2}))
    monkeypatch.setattr(P, "player_boxes", lambda *a: pd.DataFrame({"frame": [10, 12], "player_id": ["A1"] * 2}))

    def run_pose(video, ball, players, stream, fps, size, cfg, device, hw, targets, tag):
        asked.append(list(targets.frame))
        return targets.assign(source="yolo" + tag), 1.0, "ffmpeg", len(targets)

    monkeypatch.setattr(P, "run_pose", run_pose)
    added, _ = S.technique_pose(tmp_path, "v.mp4", {}, "cpu")
    fresh, record = S.technique_pose(tmp_path, "v.mp4", {}, "cpu", fresh=True)
    assert asked == [[12], [10, 12]] and len(added) == 3 and record["pose_technique_targets"] == 2
    rows = sorted(zip(fresh.frame, fresh.source, strict=True))
    assert rows == [(10, "yolo" + tag), (11, "yolo"), (12, "yolo" + tag)]


def progress(out: Path) -> dict:
    return json.loads((out / R.PROGRESS).read_text(encoding="utf-8"))


def test_the_progress_file_follows_every_stage_and_the_version_is_recorded(tmp_path, monkeypatch):
    """SPEC v2.24: run_progress.json at every stage's start and end (replaced whole, never half written), "done" at the
    end; run_summary.json and run_progress.json carry the package's version; the summary exists from the start."""
    import pickleball_analysis

    job, calls, seen = S.Job(video(tmp_path / "v.mp4"), tmp_path / "out"), [], []
    stages = plan(job.out, calls)

    def spy(name, step):
        def run():
            seen.append((name, progress(job.out), json.loads((job.out / S.SUMMARY).read_text(encoding="utf-8"))))
            step()

        return name, run

    assert R.run_job(job, [spy(n, s) for n, s in stages]) == 0
    first_name, first, first_summary = seen[0]
    assert first_name == "analyze" and (first["status"], first["stage"], first["index"], first["of"]) == (
        "running", "analyze", 1, len(ORDER)) and first["done"] == []  # fmt: skip
    assert first_summary["status"] == "running" and first_summary["video"] == str(job.video.resolve())
    name, mid, _ = seen[3]
    assert (mid["stage"], mid["index"], mid["done"]) == (name, ORDER.index(name) + 1, ORDER[: ORDER.index(name)])
    end = progress(job.out)
    assert (end["status"], end["done"], end["version"]) == ("done", ORDER, pickleball_analysis.__version__)
    keys = {"version", "status", "stage", "index", "of", "done", "started", "elapsed_s", "message", "pid"}
    assert set(end) == keys and end["started"][-6] in "+-"  # an ISO time with its offset (Question 88: "pid")
    assert summary(job.out)["version"] == pickleball_analysis.__version__
    assert not list(job.out.glob("*.tmp"))


def test_a_failed_stage_and_a_stop_for_the_court_say_so_in_the_progress(tmp_path):
    job = S.Job(video(tmp_path / "v.mp4"), tmp_path / "out")
    with pytest.raises(OSError, match="clips broke"):
        R.run_job(job, plan(job.out, [], fail="clips"))
    p = progress(job.out)
    assert (p["status"], p["stage"]) == ("failed", "clips") and "clips broke" in p["message"]
    stop = S.Job(video(tmp_path / "w.mp4"), tmp_path / "court")
    assert R.run_job(stop, plan(stop.out, [], calibration="failed")) == S.NEEDS_CALIBRATION
    p = progress(stop.out)
    assert p["status"] == "needs_court" and "Chưa khóa được sân" in p["message"] and p["done"] == ["analyze", "tables"]


def test_a_failure_before_the_first_stage_is_in_the_progress(tmp_path, monkeypatch):
    def unreadable(job, cfg, run):
        raise ValueError("points.json unreadable")

    monkeypatch.setattr(S, "camera", unreadable)
    job = S.Job(video(tmp_path / "v.mp4"), tmp_path / "new")
    job.out.mkdir()  # as the app makes it before the run
    with pytest.raises(ValueError, match="unreadable"):
        R.run_job(job, plan(job.out, []))
    p = progress(job.out)  # a new match's folder shows in the library, failed, with «Tiếp tục»
    assert (p["status"], p["stage"]) == ("failed", None) and "unreadable" in p["message"]


def test_another_videos_folder_is_refused_and_its_progress_left_as_it_was(tmp_path):
    job = S.Job(video(tmp_path / "v.mp4"), tmp_path / "out")
    assert R.run_job(job, plan(job.out, [])) == 0
    other = tmp_path / "w.mp4"
    other.write_bytes(job.video.read_bytes() + b"\0")  # another video: another digest
    with pytest.raises(R.ForeignOutput):
        R.run_job(S.Job(other, job.out), plan(job.out, []))
    assert progress(job.out)["status"] == "done"
    bad = tmp_path / "bad.yaml"  # a mistyped --config on a finished match: refused, the match still done
    bad.write_text("report:\n  targets:\n    K10_popup_rate: {target: 0.1, better: high, scale: 0.1}\n", "utf-8")
    with pytest.raises(ValueError, match="K10_popup_rate"):
        R.run_job(S.Job(job.video, job.out, config=str(bad)), plan(job.out, []))
    assert progress(job.out)["status"] == "done"
    job.video.write_bytes(job.video.read_bytes() + b"\0")  # this match's own video, re-saved: its failure, said
    with pytest.raises(R.ForeignOutput) as refused:
        R.run_job(job, plan(job.out, []))
    p = progress(job.out)
    assert refused.value.same_video and p["status"] == "failed" and "phần phát hiện" in p["message"]


def test_a_progress_line_the_disk_refuses_never_stops_the_run(tmp_path, monkeypatch, caplog):
    real, tries = R.os.replace, []

    def held(src, dst):  # Windows refuses the replace while the app reads the file
        tries.append(dst)
        if len(tries) < 3:
            raise PermissionError("held by a reader")
        real(src, dst)

    monkeypatch.setattr(R.os, "replace", held)
    monkeypatch.setattr(R.time, "sleep", lambda s: None)
    p = R.Progress(tmp_path)
    p.write("running", "analyze", 1)
    assert len(tries) == 3 and progress(tmp_path)["stage"] == "analyze"
    tries.clear()
    monkeypatch.setattr(
        R.os, "replace", lambda src, dst: (tries.append(dst), (_ for _ in ()).throw(OSError("full")))[1]
    )
    p.write("running", "tables", 2)  # no exception: the line is skipped, the run goes on
    assert len(tries) == R.Progress.TRIES and progress(tmp_path)["stage"] == "analyze" and "not written" in caplog.text


def test_the_run_keeps_the_pc_awake_and_lets_go_on_every_way_out(tmp_path, monkeypatch):
    import contextlib

    import pickleball_analysis.awake as A

    held = []

    @contextlib.contextmanager
    def fake():
        held.append("on")
        try:
            yield True
        finally:
            held.append("off")

    monkeypatch.setattr(A, "keep_awake", fake)
    job = S.Job(video(tmp_path / "v.mp4"), tmp_path / "out")
    R.run_job(job, plan(job.out, []))
    with pytest.raises(OSError):
        R.run_job(S.Job(job.video, tmp_path / "bad"), plan(tmp_path / "bad", [], fail="reel"))
    assert held == ["on", "off", "on", "off"]
