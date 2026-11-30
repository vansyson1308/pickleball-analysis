"""`pba app`'s server (SPEC v2.24, API_CONTRACT `make_app`) with a fake runner: what QC's test_app does not reach — new
match ids, the court's refusal in words, the names-only roster, a run whose process ended, the library's pace, byte
ranges at the edges, the cookie the page sets, the folder button, and one app per library."""

from __future__ import annotations

import http.client
import json
import os
import threading
from datetime import date, datetime

import pytest

from pickleball_analysis import app as A
from pickleball_analysis.app.server import App, make_app

TOKEN = "tok-unit"


class Proc:
    def __init__(self, alive: bool = True) -> None:
        self.alive = alive

    def poll(self):
        return None if self.alive else 1


@pytest.fixture()
def served(tmp_path):
    lib, calls, procs = tmp_path / "tran", [], []

    def runner(argv):
        calls.append(list(argv))
        procs.append(Proc())
        return procs[-1]

    server, url = make_app(lib, port=0, token=TOKEN, runner=runner)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield {"lib": lib, "url": url, "port": server.server_address[1], "calls": calls, "procs": procs, "server": server}
    server.shutdown()
    server.server_close()


def req(s, method, path, body=None, headers=None, api_token=TOKEN):
    c = http.client.HTTPConnection("127.0.0.1", s["port"], timeout=20)
    h = {"Host": f"127.0.0.1:{s['port']}"} | (headers or {})
    if path.startswith("/api/") and api_token is not None:
        h["X-PBA-Token"] = api_token
    c.request(method, path, body=None if body is None else json.dumps(body).encode(), headers=h)
    r = c.getresponse()
    out = r.status, dict(r.getheaders()), r.read()
    c.close()
    return out


def test_a_new_match_id_is_the_day_and_the_video_name_and_never_reuses_a_folder(tmp_path):
    app = App(tmp_path, TOKEN, None)
    first = app.new_id(r"C:\clips\Trận CLB 12.mp4")
    assert first == f"{date.today().isoformat()}_Trận-CLB-12"
    (tmp_path / first).mkdir()
    assert app.new_id("/x/Trận CLB 12.mov") == first + "-2"
    (tmp_path / (first + "-2")).mkdir()
    assert app.new_id("Trận CLB 12.mkv") == first + "-3"
    with pytest.raises(PermissionError):
        app.match_dir("../out")
    with pytest.raises(PermissionError):
        app.match_dir("..")


def test_a_court_it_cannot_solve_is_said_in_vietnamese_and_nothing_is_saved(served):
    pts = [{"name": "near_left", "u": 100, "v": 900}, {"name": "near_right", "u": 1800, "v": 900}]
    st, _, body = req(
        served, "POST", "/api/court", {"id": "m1", "video": "", "image_size": [1920, 1080], "points": pts}
    )
    doc = json.loads(body)
    assert st == 400 and doc["message"].startswith("Chưa giải được sân") and doc["id"] == "m1"
    assert not (served["lib"] / "m1" / "points.json").exists()
    st, _, body = req(served, "POST", "/api/court", {"id": "../m1", "points": pts, "image_size": [1920, 1080]})
    assert st == 403


def test_a_court_the_run_would_refuse_is_drawn_back_but_never_saved(served, monkeypatch):
    from pathlib import Path

    from pickleball_analysis.app import server as srv
    from pickleball_analysis.config import load_config

    cfg = load_config()  # the limit is the run's own when it is lower than SPEC's 8 px (Question 88)
    assert srv.mean_limit(cfg) == min(8.0, float(cfg.calib.manual_max_mean_px))
    fixture = Path(__file__).parents[2] / "qc" / "fixtures" / "pub" / "pirates-daytona_points.json"
    doc = json.loads(fixture.read_text(encoding="utf-8"))
    pts = [{k: p[k] for k in ("name", "u", "v")} for p in doc["points"]]
    body = {"id": "m1", "video": "", "t": 1.0, "image_size": doc["image_size"], "points": pts}
    monkeypatch.setattr(srv, "mean_limit", lambda cfg: 0.0)
    res = json.loads(req(served, "POST", "/api/court", body)[2])
    assert res["ok"] is False and res["lines"] and res["mean_px"] > 0 and not (served["lib"] / "m1").exists()
    monkeypatch.setattr(srv, "mean_limit", lambda cfg: 1e9)
    assert json.loads(req(served, "POST", "/api/court", body)[2])["ok"] is True
    assert (served["lib"] / "m1" / "points.json").is_file()


def test_names_from_the_page_are_saved_as_a_roster_and_the_run_goes_through_the_runner(served, tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"\0")
    body = {"id": "m1", "video": str(video), "roster": {"A1": " Minh ", "B2": "Lan", "A2": "", "X9": "nobody"}}
    st, _, out = req(served, "POST", "/api/run", body)
    assert st == 202 and json.loads(out) == {"ok": True, "id": "m1"}
    roster = json.loads((served["lib"] / "m1" / "roster.json").read_text(encoding="utf-8"))
    assert roster["schema_version"] == "1.0" and roster["video"] == str(video)
    assert [(e["player_id"], e["name"]) for e in roster["entries"]] == [("A1", "Minh"), ("B2", "Lan")]
    assert "--roster" not in served["calls"][0]  # Question 87: names only, no anchors for the tracker
    assert req(served, "POST", "/api/run", {"id": "m2", "video": str(tmp_path / "none.mp4")})[0] == 400
    assert not (served["lib"] / "m2").exists()


def test_a_run_whose_process_ended_without_a_word_shows_as_failed_and_the_pace_is_the_last_done_run(served, tmp_path):
    lib = served["lib"]
    (lib / "old").mkdir()
    (lib / "old" / "run_summary.json").write_text(json.dumps({"status": "done", "total_s": 600, "video_s": 300}))
    video = tmp_path / "v.mp4"
    video.write_bytes(b"\0")
    assert req(served, "POST", "/api/run", {"id": "new", "video": str(video)})[0] == 202
    (lib / "new" / "run_progress.json").write_text(json.dumps({"status": "running", "stage": "detect", "index": 2,
                                                               "of": 11, "done": ["calibrate"]}))  # fmt: skip
    rows = lambda: {m["id"]: m for m in json.loads(req(served, "GET", "/api/matches")[2])["matches"]}  # noqa: E731
    got = rows()
    assert got["new"]["status"] == "running" and got["new"]["stage"] == "detect" and got["new"]["done"] == ["calibrate"]
    served["procs"][0].alive = False
    assert rows()["new"]["status"] == "failed"
    doc = json.loads(req(served, "GET", "/api/matches")[2])
    assert doc["rate"] == 2.0 and doc["version"]


def test_a_folder_of_another_video_or_a_running_match_is_never_reused(served, tmp_path):
    lib, v1, v2 = served["lib"], tmp_path / "a.mp4", tmp_path / "b.mp4"
    for v in (v1, v2):
        v.write_bytes(b"\0")
    (lib / "m1").mkdir(parents=True)
    (lib / "m1" / "run_summary.json").write_text(json.dumps({"video": str(v1), "status": "done"}))
    court = {"id": "m1", "video": str(v2), "image_size": [1920, 1080], "points": []}
    assert req(served, "POST", "/api/court", court)[0] == 409
    assert req(served, "POST", "/api/run", {"id": "m1", "video": str(v2)})[0] == 409
    assert req(served, "POST", "/api/run", {"id": "m1", "video": str(v1)})[0] == 202  # «Tiếp tục»: the same video
    assert served["calls"][-1] == ["run", str(v1), "--out", str(lib / "m1")]  # no points.json: no --points
    assert req(served, "POST", "/api/court", court | {"video": str(v1)})[0] == 409  # it runs
    served["procs"][-1].alive = False
    (lib / "m1" / "points.json").write_text("{}")
    assert req(served, "POST", "/api/run", {"id": "m1", "video": str(v1)})[0] == 202
    assert served["calls"][-1][-2:] == ["--points", str(lib / "m1" / "points.json")]


def test_a_run_that_died_while_the_app_was_away_shows_as_failed_and_a_live_one_counts_its_time(served):
    psutil = pytest.importorskip("psutil")
    born = psutil.Process().create_time()
    lib = served["lib"]
    for name, started in (
        ("live", datetime.fromtimestamp(born + 1).astimezone()),
        ("dead", datetime(2000, 1, 1).astimezone()),
    ):
        (lib / name).mkdir(parents=True)
        doc = {"status": "running", "stage": "analyze", "started": started.isoformat(timespec="seconds"),
               "elapsed_s": 0.0, "pid": os.getpid()}  # fmt: skip
        (lib / name / "run_progress.json").write_text(json.dumps(doc))
    (lib / "old").mkdir()
    (lib / "old" / "run_summary.json").write_text(json.dumps({"status": "needs_calibration"}))  # a pre-1.0 stop
    rows = {m["id"]: m for m in json.loads(req(served, "GET", "/api/matches")[2])["matches"]}
    assert rows["live"]["status"] == "running" and rows["live"]["elapsed_s"] > 0  # from "started", not frozen
    assert rows["dead"]["status"] == "failed"  # its pid is now a later process: not that run
    assert rows["old"]["status"] == "needs_court"


def test_a_long_video_name_still_makes_a_valid_id_and_files_outside_the_library_are_refused(served, tmp_path):
    app = App(tmp_path / "lib", TOKEN, None)
    mid = app.new_id("x" * 200 + ".mp4")
    assert len(mid) <= 120 and app.match_dir(mid) and not app.new_id("trận..mp4").endswith(".")
    (tmp_path / "secret.txt").write_text("secret")
    for bad in ("..%2Fsecret.txt", "%5C%5Chost%5Cshare%5Cx.mp4", "C%3A%2FWindows%2Fwin.ini"):
        st, _, body = req(served, "GET", f"/files/{bad}?t={TOKEN}")
        assert st == 403 and b"secret" not in body, bad
    assert req(served, "GET", f"/files/nothing.mp4?t={TOKEN}")[0] == 404
    (served["lib"] / "m1").mkdir(parents=True)
    (served["lib"] / "m1" / "report.html").write_text("<p>r</p>")
    st, h, _ = req(served, "GET", f"/files/m1/report.html?t={TOKEN}")
    assert st == 200 and h["Set-Cookie"].startswith(f"pba_t_{served['port']}=")  # its relative clip links play


def test_byte_ranges_at_the_edges(served):
    d = served["lib"] / "m1"
    d.mkdir(parents=True)
    (d / "film.mp4").write_bytes(bytes(range(100)))
    path = f"/files/m1/film.mp4?t={TOKEN}"
    st, h, body = req(served, "GET", path, headers={"Range": "bytes=-10"})
    assert st == 206 and body == bytes(range(90, 100)) and h["Content-Range"] == "bytes 90-99/100"
    st, h, body = req(served, "GET", path, headers={"Range": "bytes=95-"})
    assert st == 206 and body == bytes(range(95, 100))
    st, h, body = req(served, "GET", path, headers={"Range": "bytes=50-1000"})
    assert st == 206 and body == bytes(range(50, 100)) and h["Content-Range"] == "bytes 50-99/100"
    st, h, _ = req(served, "GET", path, headers={"Range": "bytes=200-300"})
    assert st == 416 and h["Content-Range"] == "bytes */100"
    st, h, body = req(served, "GET", path)
    assert st == 200 and body == bytes(range(100)) and h["Accept-Ranges"] == "bytes"


def test_the_page_sets_a_cookie_that_lets_the_report_open_its_own_clips(served):
    d = served["lib"] / "m1" / "clips"
    d.mkdir(parents=True)
    (d / "1.mp4").write_bytes(b"clip")
    st, h, _ = req(served, "GET", f"/?t={TOKEN}")
    assert st == 200 and "HttpOnly" in h["Set-Cookie"] and "SameSite=Strict" in h["Set-Cookie"]
    cookie = h["Set-Cookie"].split(";")[0]
    assert req(served, "GET", "/files/m1/clips/1.mp4", headers={"Cookie": cookie})[2] == b"clip"
    assert req(served, "GET", "/files/m1/clips/1.mp4", headers={"Cookie": "pba_t=wrong"})[0] == 403
    assert (
        req(served, "GET", "/api/matches", headers={"Cookie": cookie}, api_token=None)[0] == 403
    )  # the API wants the header
    assert req(served, "POST", "/api/run", {"id": "m1"}, api_token="wrong")[0] == 403


def test_the_folder_button_and_the_frame_refuse_what_is_not_there(served, tmp_path):
    assert req(served, "POST", "/api/open", {"id": "nope"})[0] == 404
    assert req(served, "POST", "/api/open", {"id": "../x"})[0] == 403
    text = tmp_path / "a.txt"
    text.write_text("x")
    assert req(served, "GET", f"/api/frame?video={text}&t=1")[0] == 404
    assert req(served, "GET", "/api/nothing")[0] == 404
    assert req(served, "POST", "/api/nothing", {})[0] == 404


def test_the_shortcut_opened_twice_finds_the_app_already_serving_the_library(served, monkeypatch):
    lib = served["lib"]
    assert A.running(lib) is None  # no instance file
    (lib / A.INSTANCE).write_text(json.dumps({"url": served["url"], "pid": 1}), encoding="utf-8")
    assert A.running(lib) == served["url"]
    (lib / A.INSTANCE).write_text(json.dumps({"url": "http://127.0.0.1:9/?t=x", "pid": 1}), encoding="utf-8")
    assert A.running(lib) is None  # a stale file from an app that is gone
    (lib / A.INSTANCE).write_text(json.dumps({"url": served["url"], "pid": 1}), encoding="utf-8")
    opened = []
    monkeypatch.setattr(A.webbrowser, "open", opened.append)
    assert A.serve(lib, open_browser=True) == 0  # returns at once: no second server
    assert opened == [served["url"]]
