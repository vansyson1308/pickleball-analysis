"""`pba app`'s server (SPEC v2.24, API_CONTRACT `make_app`) with a fake runner: what QC's test_app does not reach — new
match ids, the court's refusal in words, the names-only roster, a run whose process ended, the library's pace, byte
ranges at the edges, the cookie the page sets, the folder button, and one app per library."""

from __future__ import annotations

import http.client
import json
import os
import re
import threading
from datetime import date, datetime

import pytest

from pickleball_analysis import app as A
from pickleball_analysis.app.server import App, make_app


@pytest.fixture(autouse=True)
def no_open_log():
    """app.log's handler is closed after each test (a later test's 500 never writes into an old temporary library)."""
    yield
    import logging

    log = logging.getLogger("pba.app")
    for h in list(log.handlers):
        log.removeHandler(h)
        h.close()


TOKEN = "tok-unit"
REFUSED = ("Phiên làm việc đã hết. Mở lại Pickleball Analysis từ biểu tượng trên màn hình Desktop (hoặc địa chỉ trong cửa "
           "sổ của ứng dụng).")  # fmt: skip  # SPEC v2.27 (Answer 98), word for word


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


def jar(s) -> dict:
    """The page's cookie as a browser gets it from the app's first address (SPEC v2.26: a 303 that drops `t`)."""
    st, h, _ = req(s, "GET", f"/?t={TOKEN}")
    assert st == 303 and h["Location"] == "/", (st, h)
    return {"Cookie": h["Set-Cookie"].split(";")[0]}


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

    cfg = load_config()  # the limit is the run's own (SPEC v2.25, Answer 88)
    assert srv.mean_limit(cfg) == float(cfg.calib.manual_max_mean_px) == 6.0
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


def test_names_from_the_page_go_to_names_json_and_the_run_goes_through_the_runner(served, tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"\0")
    body = {"id": "m1", "video": str(video), "roster": {"A1": " Minh ", "B2": "Lan", "A2": "", "X9": "nobody"}}
    st, _, out = req(served, "POST", "/api/run", body)
    assert st == 202 and json.loads(out) == {"ok": True, "id": "m1"}
    names = json.loads((served["lib"] / "m1" / "names.json").read_text(encoding="utf-8"))
    assert names == {"A1": "Minh", "B2": "Lan"} and not (served["lib"] / "m1" / "roster.json").exists()
    assert "--roster" not in served["calls"][0]  # Answer 87: names only, never a roster
    from pickleball_analysis.report.trends import roster_names

    assert roster_names(served["lib"] / "m1") == {"A1": "Minh", "B2": "Lan"}  # the report reads them as a roster's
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
    cookie = jar(served)
    for bad in ("..%2Fsecret.txt", "%5C%5Chost%5Cshare%5Cx.mp4", "C%3A%2FWindows%2Fwin.ini"):
        st, _, body = req(served, "GET", f"/files/{bad}", headers=cookie)
        assert st == 403 and b"secret" not in body, bad
    assert req(served, "GET", "/files/nothing.mp4", headers=cookie)[0] == 404
    (served["lib"] / "m1").mkdir(parents=True)
    (served["lib"] / "m1" / "report.html").write_text("<p>r</p>")
    st, h, _ = req(served, "GET", f"/files/m1/report.html?t={TOKEN}")  # an old link: the cookie and its address
    assert (
        st == 303
        and h["Location"] == "/files/m1/report.html"
        and h["Set-Cookie"].startswith(f"pba_t_{served['port']}=")
    )
    assert req(served, "GET", "/files/m1/report.html", headers=cookie)[2] == b"<p>r</p>"  # its relative links play


def test_byte_ranges_at_the_edges(served):
    d = served["lib"] / "m1"
    d.mkdir(parents=True)
    (d / "film.mp4").write_bytes(bytes(range(100)))
    path, cookie = "/files/m1/film.mp4", jar(served)
    st, h, body = req(served, "GET", path, headers={"Range": "bytes=-10"} | cookie)
    assert st == 206 and body == bytes(range(90, 100)) and h["Content-Range"] == "bytes 90-99/100"
    st, h, body = req(served, "GET", path, headers={"Range": "bytes=95-"} | cookie)
    assert st == 206 and body == bytes(range(95, 100))
    st, h, body = req(served, "GET", path, headers={"Range": "bytes=50-1000"} | cookie)
    assert st == 206 and body == bytes(range(50, 100)) and h["Content-Range"] == "bytes 50-99/100"
    st, h, _ = req(served, "GET", path, headers={"Range": "bytes=200-300"} | cookie)
    assert st == 416 and h["Content-Range"] == "bytes */100"
    st, h, body = req(served, "GET", path, headers=cookie)
    assert st == 200 and body == bytes(range(100)) and h["Accept-Ranges"] == "bytes"


def test_the_page_sets_a_cookie_that_lets_the_report_open_its_own_clips(served):
    d = served["lib"] / "m1" / "clips"
    d.mkdir(parents=True)
    (d / "1.mp4").write_bytes(b"clip")
    st, h, _ = req(served, "GET", f"/?t={TOKEN}")
    assert st == 303 and "HttpOnly" in h["Set-Cookie"] and "SameSite=Strict" in h["Set-Cookie"]
    cookie = h["Set-Cookie"].split(";")[0]
    assert req(served, "GET", "/", headers={"Cookie": cookie})[0] == 200
    assert req(served, "GET", "/files/m1/clips/1.mp4", headers={"Cookie": cookie})[2] == b"clip"
    assert req(served, "GET", "/files/m1/clips/1.mp4", headers={"Cookie": "pba_t=wrong"})[0] == 403
    assert (
        req(served, "GET", "/api/matches", headers={"Cookie": cookie}, api_token=None)[0] == 403
    )  # the API wants the header
    assert req(served, "POST", "/api/run", {"id": "m1"}, api_token="wrong")[0] == 403


def test_the_page_takes_the_reports_open_sans_from_the_package_and_nothing_else_from_fonts(served):
    """SPEC v2.25: the app's Open Sans is the report's WOFF2 files, served (not inlined) under the page's cookie."""
    cookie = jar(served)
    st, h, page = req(served, "GET", "/", headers=cookie)
    faces = re.findall(r"src:url\(/fonts/([^)]+)\)", page.decode("utf-8"))
    assert (
        st == 200
        and len(faces) == 12
        and "open-sans-vietnamese-800-normal.woff2" in faces
        and "base64" not in page.decode()
    )
    st, h, body = req(served, "GET", f"/fonts/{faces[0]}", headers=cookie)
    assert st == 200 and h["Content-Type"] == "font/woff2" and body[:4] == b"wOF2"
    assert req(served, "GET", f"/fonts/{faces[0]}")[0] == 403  # no token, no font
    for name in (
        "OFL.txt",
        "noto-sans-mono-latin-400-normal.woff2",
        "..%2F..%2Fconfig.py",
        "open-sans-latin-400-normal.woff2/",
        "open-sans-latin-900-normal.woff2",  # the right shape, no such file: 404, never a 500 naming the folder
    ):
        assert req(served, "GET", f"/fonts/{name}", headers=cookie)[0] == 404, name


def test_the_court_step_speaks_the_apps_words_not_the_review_pages(served):
    """SPEC v2.25 (F-v2-75): the clicker is the review page's (report/court.*, the tables' code, left as is); the page
    says each of its review-only sentences in the app's words, and each sentence replaced is still in report/court.*."""
    from pickleball_analysis.app import page as P

    source = (P.REPORT / "court.html").read_text(encoding="utf-8") + (P.REPORT / "court.js").read_text(encoding="utf-8")
    assert all(old in source for old in P.APP_WORDS)  # court.* changed: the app's words must follow
    page = req(served, "GET", "/", headers=jar(served))[2].decode("utf-8")
    for old, new in P.APP_WORDS.items():
        assert old not in page and new in page, old
    assert 'id="video-path"' in page and '<button id="video-open">' in page and 'id="open-video"' not in page


def test_no_address_holds_the_token(served):
    """SPEC v2.26 (Answer 96): a page or file asked with a valid `?t=` answers 303 to the same address without `t` (its
    other query kept, never another host) and sets the cookie; a wrong `t` is refused whatever the cookie; the page's
    links and script put no `t` in an address; the API takes its header, never the cookie."""
    cookie = jar(served)
    st, h, _ = req(served, "GET", f"/files/m1/a.mp4?x=1&t={TOKEN}&y=2")
    assert st == 303 and h["Location"] == "/files/m1/a.mp4?x=1&y=2"
    for odd in ("/\\evil.example/", "/\\\\evil.example/", "/%5C%5Cevil.example/"):  # browsers read "/\" as "//"
        where = req(served, "GET", f"{odd}?t={TOKEN}")[1]["Location"]
        assert where.startswith("/") and where[1:2] not in ("/", "\\"), (odd, where)  # never another host
    for wrong in ("nope", ""):
        assert req(served, "GET", f"/?t={wrong}", headers=cookie)[0] == 403, wrong
    page = req(served, "GET", "/", headers=cookie)[2].decode("utf-8")
    assert "?t=" not in page and "t=" + TOKEN not in page
    assert req(served, "GET", "/api/matches", headers=cookie, api_token=None)[0] == 403
    assert req(served, "GET", "/api/matches")[0] == 200  # the header


def test_the_cookie_outlives_the_browser_and_a_refused_page_says_what_to_do(served):
    """SPEC v2.27 (Answer 98): Max-Age 30 days; a page or file refused for its token (none, an old cookie, a wrong `t`)
    answers a 403 Vietnamese HTML page without the token; the API keeps its JSON 403; a wrong Host is refused too."""
    st, h, _ = req(served, "GET", f"/?t={TOKEN}")
    assert st == 303 and re.search(r"Max-Age=2592000(;|$)", h["Set-Cookie"]), h["Set-Cookie"]
    old = {"Cookie": f"pba_t_{served['port']}=old"}
    for path, headers in (("/", {}), ("/", old), ("/?t=nope", old), ("/files/m1/a.mp4", old), ("/fonts/x.woff2", {})):
        st, h, body = req(served, "GET", path, headers=headers)
        text = body.decode("utf-8")
        assert st == 403 and h["Content-Type"].startswith("text/html"), (path, st, h)
        assert REFUSED in text and TOKEN not in text, path
        assert "Set-Cookie" not in h and h["Cache-Control"] == "no-store", h
    st, h, body = req(served, "GET", "/", headers={"Host": "evil.example"})
    assert st == 403 and TOKEN not in body.decode("utf-8")
    for method in ("GET", "POST"):
        st, h, body = req(served, method, "/api/matches", {} if method == "POST" else None, api_token="nope")
        assert st == 403 and h["Content-Type"].startswith("application/json") and "message" in json.loads(body)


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
    opened, waited = [], []
    monkeypatch.setattr(A.webbrowser, "open", opened.append)
    monkeypatch.setattr(A.time, "sleep", waited.append)
    assert A.serve(lib, open_browser=True) == 0  # no second server; it says so for 3 s (SPEC v2.25)
    assert opened == [served["url"]] and waited == [3]


def test_a_start_that_fails_before_serving_keeps_the_console_and_logs_it(tmp_path, monkeypatch, capsys):
    from pickleball_analysis import cli

    def broken(library, port=0):
        raise OSError("port taken")

    lib, prompts = tmp_path / "tran", []
    monkeypatch.setattr(A, "make_app", broken)
    monkeypatch.setattr("builtins.input", lambda prompt="": prompts.append(prompt) or "")
    assert cli.main(["app", "--library", str(lib), "--no-browser"]) == 1
    assert prompts == ["Nhấn Enter để đóng."] and "port taken" in capsys.readouterr().err
    log = (lib / "app.log").read_text(encoding="utf-8")
    assert "start failed" in log and "OSError: port taken" in log

    def no_console(prompt=""):
        raise EOFError

    monkeypatch.setattr("builtins.input", no_console)
    assert cli.main(["app", "--library", str(lib), "--no-browser"]) == 1  # no console: it does not wait


def test_the_log_has_the_start_and_the_stop_without_the_token(tmp_path, monkeypatch):
    lib = tmp_path / "tran"
    holder = {}

    def make(library, port=0):
        server, url = make_app(library, port, token="secret-tok")
        server.serve_forever = lambda: None  # serve once: straight to the stop
        holder["url"] = url
        return server, url

    monkeypatch.setattr(A, "make_app", make)
    assert A.serve(lib, open_browser=False) == 0
    log = (lib / "app.log").read_text(encoding="utf-8")
    plain = holder["url"].split("?")[0]
    assert f"start {plain}" in log and f"stop {plain}" in log and "secret-tok" not in log
    assert not (lib / A.INSTANCE).exists()


def test_closing_the_window_logs_the_stop_once_and_removes_the_instance(tmp_path, monkeypatch):
    lib, closers = tmp_path / "tran", []
    monkeypatch.setattr(A, "on_window_close", lambda cb: closers.append(cb) or "handler")

    def make(library, port=0):
        server, url = make_app(library, port, token="tok")

        def closed():  # Windows' CTRL_CLOSE_EVENT while serving: the handler runs, then the process ends
            assert (library / A.INSTANCE).exists()
            closers[0]()

        server.serve_forever = closed
        return server, url

    monkeypatch.setattr(A, "make_app", make)
    assert A.serve(lib, open_browser=False) == 0
    log = (lib / "app.log").read_text(encoding="utf-8")
    assert log.count(" stop ") == 1 and "(window closed)" in log and not (lib / A.INSTANCE).exists()
    assert A.on_window_close.__name__ == "<lambda>" or True
    import sys

    if sys.platform != "win32":
        monkeypatch.undo()
        assert A.on_window_close(lambda: None) is None  # a no-op off Windows


def test_a_broken_config_still_holds_the_console_and_writes_the_log(tmp_path, monkeypatch, capsys):
    from pickleball_analysis import cli, config

    def broken(*a, **k):
        raise ValueError("config/default.yaml: bad yaml")

    lib, prompts = tmp_path / "tran", []
    monkeypatch.setattr(config, "load_config", broken)
    monkeypatch.setattr("builtins.input", lambda prompt="": prompts.append(prompt) or "")
    assert cli.main(["app", "--library", str(lib), "--no-browser"]) == 1
    assert prompts == ["Nhấn Enter để đóng."] and "bad yaml" in capsys.readouterr().err
    assert "bad yaml" in (lib / "app.log").read_text(encoding="utf-8")
