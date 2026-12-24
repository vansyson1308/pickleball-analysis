"""`pba job` (SPEC v2.27): what QC's test_m8 does not reach — the court found by the model or asked for
(`needs_court`, `court_frame.jpg`), the run's progress becoming the job's and never going back, a run whose only fault
is its own checks, each failure's code and a resumed job starting at its failed step, the settings and names handed to
`pba run`, `pba job`'s exit codes. The ingest, the court model, the solver, the run and the printer are fakes here; the
job's folder has a Vietnamese name, as a coach's library may."""

from __future__ import annotations

import json
import os
import time
import types
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import pytest
import yaml

from pickleball_analysis import ingest as I
from pickleball_analysis import job as J
from pickleball_analysis.calib import manual, review, solve
from pickleball_analysis.cli import main
from pickleball_analysis.report import printpdf


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class World:
    """The fakes and what they saw."""

    def __init__(self, monkeypatch, tmp_path: Path, err: float | None = 2.0) -> None:
        self.dir, self.err, self.ingests, self.prints, self.argv, self.states = tmp_path / "trận Sơn", err, 0, 0, [], []
        self.dir.mkdir()
        (tmp_path / "phone.mov").write_bytes(b"a phone's video")
        self.job({"video": "../phone.mov", "mode": "auto"})
        self.print_fails, self.status_fails, self.wait = False, 0, 5.0
        monkeypatch.setattr(J, "POLL_S", 0.01)
        monkeypatch.setattr(I, "ingest", self.ingest)
        monkeypatch.setattr(I, "court_samples", self.samples)
        monkeypatch.setattr(solve, "calibrate", self.calibrate)
        monkeypatch.setattr(review, "camera_for_replay", self.points)
        monkeypatch.setattr(manual, "save_camera", lambda cam, path: Path(path).write_text("{}", encoding="utf-8"))
        monkeypatch.setattr(printpdf, "print_report", self.print_report)
        real = J.replace_json

        def seen(doc, path):
            if Path(path).name == "status.json":
                if self.status_fails and doc.get("stage"):
                    self.status_fails -= 1
                    raise OSError(28, "No space left on device")
                self.states.append(doc)
            real(doc, path)

        monkeypatch.setattr(J, "replace_json", seen)

    def job(self, doc: dict) -> None:
        (self.dir / "job.json").write_text(json.dumps(doc), encoding="utf-8")

    def ingest(self, src, out_dir, cfg):
        self.ingests += 1
        (Path(out_dir) / "source.mp4").write_bytes(b"h264")
        doc = {"verdict": "warn", "checks": [], "out": {"frames": 900, "width": 1920, "height": 1080}}
        (Path(out_dir) / "ingest.json").write_text(json.dumps(doc), encoding="utf-8")
        return doc

    def samples(self, video, frames, n, cfg):
        k = np.zeros((14, 3))
        k[:, 2] = 0.9
        weak = k.copy()
        weak[5:, 2] = 0.1
        return [np.full((36, 64, 3), v, np.uint8) for v in (10, 200, 30)], [weak, k, None]

    def calibrate(self, kps, size, cfg):
        assert size == (1920, 1080) and len(kps) == 2
        if self.err is None:
            raise solve.CalibrationError("no frame with enough confident court keypoints")
        return types.SimpleNamespace(info={"mean_err_px": self.err})

    def points(self, points_path, calib_path, size, cfg):
        assert calib_path is None and size == (1920, 1080)
        if len(read(Path(points_path))["points"]) < 4:
            raise solve.CalibrationError("need at least 4 points, got 1")

    def print_report(self, run_dir):
        self.prints += 1
        if self.print_fails:
            raise OSError("no space left on device")
        (Path(run_dir) / "report.pdf").write_bytes(b"%PDF")

    def runner(self, rc: int = 0, writes: bool = True):
        def run(argv: list[str]) -> int:
            self.argv.append(argv)
            out = Path(argv[argv.index("--out") + 1])
            for i, stage in enumerate(("analyze", "report", "film", "share") if writes else ()):
                (out / "run_progress.json").write_text(json.dumps({"status": "running", "stage": stage, "done":
                                                                   ["x"] * i, "of": 4}), encoding="utf-8")  # fmt: skip
                until = time.monotonic() + self.wait
                while time.monotonic() < until and not any(s.get("stage") == stage for s in self.states):
                    time.sleep(0.005)
            if not writes:  # refused before its first stage (a mistyped --config): nothing written
                return rc
            (out / "report.html").write_text("<p>report</p>", encoding="utf-8")
            (out / "share").mkdir(exist_ok=True)
            (out / "share" / "r1.mp4").write_bytes(b"clip")
            (out / "share" / "old.mp4").write_bytes(b"an earlier choice's clip")
            (out / "share" / "index.json").write_text(
                json.dumps({"clips": [{"file": "share/r1.mp4"}]}), encoding="utf-8"
            )
            end = {"status": "failed" if rc > 1 else "done", "message": "OSError: [Errno 28] No space left on device"}
            (out / "run_progress.json").write_text(json.dumps(end), encoding="utf-8")
            (out / "run_summary.json").write_text(json.dumps({"status": "failed" if rc > 1 else "done",
                                                              "qc_passed": rc == 0}), encoding="utf-8")  # fmt: skip
            return rc

        return run


def frame(path: Path) -> np.ndarray:
    return cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)


def test_a_court_the_model_finds_runs_to_done_and_the_progress_never_goes_back(monkeypatch, tmp_path):
    w = World(monkeypatch, tmp_path)
    w.job({"video": "../phone.mov", "mode": "auto", "config": {"report": {"lang": "vi"}, "hits": {"noise_diag": 5e-05}},
           "names": {"A1": " Lan ", "B2": "", "C1": "x"}})  # fmt: skip
    st = J.run_job(w.dir, w.runner())
    assert st["state"] == "done" and st["error"] is None and st["progress"] == 1.0, st
    states = [s["state"] for s in w.states]
    assert states[:4] == ["queued", "ingesting", "calibrating", "running"] and states[-2:] == ["printing", "done"]
    progress = [s["progress"] for s in w.states]
    assert progress == sorted(progress) and len({s["stage"] for s in w.states if s["state"] == "running"}) == 5
    assert w.argv == [["run", str(w.dir / "source.mp4"), "--out", str(w.dir / "run"), "--calib",
                       str(w.dir / "calib.json"), "--config", str(w.dir / "config.yaml")]]  # fmt: skip
    config = yaml.safe_load((w.dir / "config.yaml").read_text(encoding="utf-8"))  # YAML 1.1 reads 5e-05 as a string
    assert config == {"report": {"lang": "vi"}, "hits": {"noise_diag": 5e-05}}, config
    assert read(w.dir / "run" / "names.json") == {"A1": "Lan"} and not (w.dir / "calib.json.part").exists()
    assert read(w.dir / "outputs.json") == {"report_html": "run/report.html", "report_pdf": "run/report.pdf",
                                            "game_state": None, "source": "source.mp4", "package": None,
                                            "film": None, "clips": None, "share": ["run/share/r1.mp4"]}  # fmt: skip
    assert J.run_job(w.dir, w.runner()) == read(w.dir / "status.json") and len(w.argv) == 1  # done: nothing more


@pytest.mark.parametrize("err", [None, 9.5])
def test_a_court_not_found_asks_for_the_points_on_the_frame_with_the_most_of_it(monkeypatch, tmp_path, capsys, err):
    w = World(monkeypatch, tmp_path, err)
    st = J.run_job(w.dir, w.runner())
    assert (st["state"], st["court_frame"], st["error"], w.argv) == ("needs_court", "court_frame.jpg", None, [])
    assert ("9.5 px > 6 px" if err else "không tính được camera") in st["message"] and "court_frame.jpg" in st[
        "message"
    ]
    assert frame(w.dir / "court_frame.jpg").mean() == pytest.approx(200, abs=2)  # the sample with 14 points
    assert main(["job", str(w.dir)]) == 2 and "needs_court" in capsys.readouterr().out
    (w.dir / "court_frame.jpg").unlink()
    bad = {"image_size": [1920, 1080], "points": [{"name": "a", "u": 1, "v": 2}]}
    w.job({"video": "../phone.mov", "court_points": bad})  # clicks that do not solve: asked again, never a failed run
    st = J.run_job(w.dir, w.runner())
    assert (st["state"], st["court_frame"], w.argv) == ("needs_court", "court_frame.jpg", []), st
    assert "không khớp" in st["message"] and frame(w.dir / "court_frame.jpg").mean() == pytest.approx(200, abs=2)
    points = {"image_size": [1920, 1080], "points": [{"name": n, "u": 1, "v": 2} for n in "abcd"]}
    w.job({"video": "../phone.mov", "court_points": points})
    st = J.run_job(w.dir, w.runner())
    assert st["state"] == "done" and w.argv[0][4:] == ["--points", str(w.dir / "points.json")] and w.ingests == 1
    assert read(w.dir / "points.json") == points


def test_each_failure_says_its_code_and_a_new_call_starts_at_the_failed_step(monkeypatch, tmp_path, capsys):
    w = World(monkeypatch, tmp_path)
    st = J.run_job(w.dir, w.runner(rc=1))  # every stage done, only the run's own checks failed: done
    assert st["state"] == "done", st
    (w.dir / "status.json").unlink()
    start = len(w.states)
    st = J.run_job(w.dir, w.runner(rc=2))
    assert (st["state"], st["error"]["code"]) == ("failed", "run_failed") and "chạy lại" in st["message"]
    assert "No space left on device" in st["error"]["message"] and "Errno" not in st["message"], st
    monkeypatch.setattr(J, "default_runner", lambda log_path: w.runner(rc=2))
    assert main(["job", str(w.dir)]) == 3 and "run_failed" in capsys.readouterr().out

    def broken(argv):
        raise OSError("python not found")

    st = J.run_job(w.dir, broken)
    assert st["error"]["code"] == "run_failed" and "python not found" in st["error"]["message"]
    st = J.run_job(w.dir, lambda argv: (_ for _ in ()).throw(SystemExit(2)))  # argparse refusing the argv
    assert st["error"]["code"] == "run_failed" and "SystemExit" in st["error"]["message"]
    w.print_fails = True
    st = J.run_job(w.dir, w.runner())
    assert st["error"]["code"] == "print_failed" and "no space left" in st["message"]
    w.print_fails = False
    st = J.run_job(w.dir, w.runner())
    assert st["state"] == "done" and w.ingests == 1 and w.prints == 3  # ingest and court kept; the run's cache resumes
    progress = [s["progress"] for s in w.states[start:]]
    assert progress == sorted(progress) and progress[0] == 0.0 and progress[-1] == 1.0


def test_an_old_summary_never_makes_a_refused_run_done(monkeypatch, tmp_path):
    w = World(monkeypatch, tmp_path)
    w.print_fails = True
    assert J.run_job(w.dir, w.runner())["error"]["code"] == "print_failed"
    w.print_fails = False  # the resumed run is refused before its first stage: exit 1, nothing rewritten
    st = J.run_job(w.dir, w.runner(rc=1, writes=False))
    assert (st["state"], st["error"]["code"]) == ("failed", "run_failed"), st
    assert "mã thoát 1" in st["error"]["message"] and "No space" not in st["error"]["message"]  # not the old message


def test_a_status_line_it_cannot_write_never_leaves_the_run_working(monkeypatch, tmp_path):
    w = World(monkeypatch, tmp_path)
    w.status_fails, w.wait = 2, 0.3  # a full disk, a reader holding status.json: two of the run's lines are lost
    st = J.run_job(w.dir, w.runner())
    assert st["state"] == "done" and len(w.argv) == 1, st


def test_a_run_still_working_elsewhere_is_never_started_twice(monkeypatch, tmp_path):
    w = World(monkeypatch, tmp_path)
    (w.dir / "run").mkdir()
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    (w.dir / "run" / "run_progress.json").write_text(json.dumps({"status": "running", "pid": os.getppid(),
                                                                 "started": started}), encoding="utf-8")  # fmt: skip
    st = J.run_job(w.dir, w.runner())
    assert (st["error"]["code"], w.argv) == ("run_failed", []) and "cửa sổ khác" in st["message"], st
    (w.dir / "run" / "run_progress.json").write_text(json.dumps({"status": "running", "pid": 2**22 + 7,
                                                                 "started": started}), encoding="utf-8")  # fmt: skip
    assert J.run_job(w.dir, w.runner())["state"] == "done"  # a run that died: started again


def test_a_second_pba_job_on_a_working_job_leaves_its_status_alone(monkeypatch, tmp_path, capsys):
    w = World(monkeypatch, tmp_path)
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    (w.dir / "job.lock").write_text(json.dumps({"pid": os.getppid(), "started": started}), encoding="utf-8")
    working = json.dumps({"state": "running", "stage": "analyze", "progress": 0.3, "message": "…", "error": None})
    (w.dir / "status.json").write_text(working, encoding="utf-8")
    assert J.run_job(w.dir, w.runner())["state"] == "running" and (w.argv, w.ingests) == ([], 0)
    assert (w.dir / "status.json").read_text(encoding="utf-8") == working and (w.dir / "job.lock").is_file()
    assert main(["job", str(w.dir)]) == 3 and "running" in capsys.readouterr().out
    (w.dir / "job.lock").write_text(json.dumps({"pid": 2**22 + 7, "started": started}), encoding="utf-8")
    assert J.run_job(w.dir, w.runner())["state"] == "done" and not (w.dir / "job.lock").exists()  # its job died


def test_names_removed_on_a_resume_without_them(monkeypatch, tmp_path):
    w = World(monkeypatch, tmp_path)
    w.job({"video": "../phone.mov", "names": {"A1": "Lan"}})
    w.print_fails = True
    J.run_job(w.dir, w.runner())
    assert (w.dir / "run" / "names.json").is_file()
    w.print_fails = False
    w.job({"video": "../phone.mov"})
    assert J.run_job(w.dir, w.runner())["state"] == "done" and not (w.dir / "run" / "names.json").exists()


def test_a_job_that_cannot_start_says_why(monkeypatch, tmp_path, capsys):
    w = World(monkeypatch, tmp_path)
    w.job({"video": "missing.mp4"})
    st = J.run_job(w.dir, w.runner())
    assert (st["state"], st["error"]["code"]) == ("failed", "input_rejected") and "missing.mp4" in st["message"]
    w.job({"video": "../phone.mov", "mode": "drill"})
    assert "drill" in J.run_job(w.dir, w.runner())["message"]
    (w.dir / "source.mp4").write_bytes(b"the upload")
    w.job({"video": "source.mp4"})  # the ingest's own output: never overwritten by it
    st = J.run_job(w.dir, w.runner())
    assert st["error"]["code"] == "input_rejected" and (w.dir / "source.mp4").read_bytes() == b"the upload"
    (w.dir / "source.mp4").unlink()
    w.job({"video": "../phone.mov"})

    def rejected(src, out_dir, cfg):
        raise I.IngestError("không đọc được video")

    monkeypatch.setattr(I, "ingest", rejected)
    st = J.run_job(w.dir, w.runner())
    assert st["error"] == {"code": "input_rejected", "message": "không đọc được video"} and w.argv == []
    monkeypatch.setattr(I, "as_config", lambda config: 1 / 0)
    st = J.run_job(w.dir, w.runner())
    assert st["error"]["code"] == "internal" and "ZeroDivisionError" in st["message"]
    monkeypatch.setattr(J, "run_job", lambda job_dir: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    assert main(["job", str(w.dir)]) == 3 and "internal" in capsys.readouterr().err  # not even status.json


def test_ctrl_c_leaves_the_job_failed_not_running(monkeypatch, tmp_path):
    w = World(monkeypatch, tmp_path)

    def interrupted(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(J, "court_step", interrupted)
    with pytest.raises(KeyboardInterrupt):
        J.run_job(w.dir, w.runner())
    st = read(w.dir / "status.json")
    assert (st["state"], st["error"]["code"]) == ("failed", "internal") and "chạy lại" in st["message"], st
