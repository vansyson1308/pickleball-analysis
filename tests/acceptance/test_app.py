"""Version 1.0.0 — the app, the machine check and the version (SPEC v2.24, DECISIONS D38; QC-owned).

`pba app`'s server is built with `make_app(library, port=0, token=None, runner=None)` and served in a thread; the run it
starts goes through the injected `runner`, so no analysis runs here. Playwright opens the library page in Chromium."""

from __future__ import annotations

import hashlib
import http.client
import json
import re
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pytest

from qc.acc import require

ROOT = Path(__file__).resolve().parents[2]
TEST_VIDEO = ROOT / "data" / "test.mp4"  # tracked in the repo (640 x 360)
POINTS = ROOT / "qc" / "fixtures" / "pub" / "pirates-daytona_points.json"  # QC's hand-read court points, 1920 x 1080


def _release() -> str:
    """The release: the top entry of CHANGELOG.md ("## 1.1.0 — date")."""
    m = re.search(r"^## (\d+\.\d+\.\d+)\b", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    assert m, "CHANGELOG.md has no release heading"
    return m.group(1)


def test_v2_24_version():
    """SPEC v2.24 (v2.25: the release after 1.0.0 is 1.1.0): one version in pyproject.toml, the package, `pba --version`
    and the top of CHANGELOG.md, at least 1.0.0."""
    import pickleball_analysis

    rel = _release()
    meta = re.search(r'^version\s*=\s*"([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    out = subprocess.run([sys.executable, "-m", "pickleball_analysis.cli", "--version"], capture_output=True, text=True)
    assert (meta and meta.group(1), pickleball_analysis.__version__) == (rel, rel)
    assert (out.stdout + out.stderr).strip() == f"pba {rel}", out
    assert tuple(map(int, rel.split("."))) >= (1, 0, 0), rel


def test_v2_24_doctor(tmp_path):
    """SPEC v2.24 `pba doctor --library DIR --json PATH`: its keys; every model of models/MANIFEST.json reported, ok exactly
    when the file is there with that SHA-256; exit 0 exactly when `errors` is empty; a machine without a GPU only warns."""
    manifest = json.loads((ROOT / "models" / "MANIFEST.json").read_text(encoding="utf-8"))
    assert {"models/ball,person,paddle.pt", "models/court_best.pt"} <= set(manifest), manifest
    out = tmp_path / "doctor.json"
    rc = subprocess.run([sys.executable, "-m", "pickleball_analysis.cli", "doctor", "--library", str(tmp_path), "--json",
                         str(out)], cwd=ROOT, capture_output=True, text=True).returncode  # fmt: skip
    d = json.loads(out.read_text(encoding="utf-8"))
    keys = {"version", "python", "torch", "cuda", "gpu", "gpu_temp_c", "ffmpeg", "ffprobe", "h264", "models",
            "disk_free_gb", "errors", "warnings"}  # fmt: skip
    assert keys <= set(d), sorted(keys - set(d))
    assert d["version"] == _release() and (rc == 0) == (d["errors"] == []), (rc, d["errors"])
    want = {}
    for rel, sha in manifest.items():
        p = ROOT / rel
        want[rel] = p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == sha
    assert {m["path"]: bool(m["ok"]) for m in d["models"]} == want
    assert want["models/ball,person,paddle.pt"] and want["models/court_best.pt"], want  # tracked in the repo
    if not d["cuda"]:
        assert not any("GPU" in e or "CUDA" in e for e in d["errors"]), d["errors"]  # CPU only: a warning


# ---------- the app -------------------------------------------------------------------------------------------------
class _Proc:
    def __init__(self):
        self.running = True

    def poll(self):
        return None if self.running else 0


@pytest.fixture()
def app(tmp_path):
    """A library with a finished match (m1, a pre-1.0 run: run_summary.json only), a running one (m2) and a stray folder;
    the app on a free port with a recording runner."""
    mk = require("pickleball_analysis.app", "make_app").make_app
    lib = tmp_path / "tran"
    m1, m2, stray = lib / "2026-11-30_daytona", lib / "2026-11-30_women", lib / "notes"
    for d in (m1 / "share", m2, stray):
        d.mkdir(parents=True)
    (m1 / "run_summary.json").write_text(json.dumps({"video": str(TEST_VIDEO), "status": "done", "total_s": 12.0}))
    (m1 / "report.html").write_text("<!doctype html><title>r</title><p>báo cáo</p>", encoding="utf-8")
    (m1 / "xem_ca_tran.mp4").write_bytes(bytes(range(256)) * 8)
    (m1 / "share" / "43_9x16.mp4").write_bytes(b"\0" * 64)
    (m1 / "share" / "index.json").write_text(json.dumps({"clips": [{"rally_id": 43, "file": "share/43_9x16.mp4"}]}))
    (m2 / "run_progress.json").write_text(json.dumps({"version": "1.0.0", "status": "running", "stage": "analyze",
                                                      "index": 1, "of": 10, "done": [], "elapsed_s": 5.0}))  # fmt: skip
    (stray / "a.txt").write_text("x")
    (tmp_path / "outside.txt").write_text("secret")
    calls, procs = [], []

    def runner(argv):
        calls.append(list(argv))
        procs.append(_Proc())
        return procs[-1]

    server, url = mk(lib, port=0, token="tok123", runner=runner)
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    yield {"url": url, "lib": lib, "calls": calls, "procs": procs, "port": server.server_address[1]}
    server.shutdown()
    server.server_close()


def _req(app, method, path, body=None, token="tok123", host=None, headers=None, follow=True):
    """One request; with `follow`, a 303 (SPEC v2.26: `?t=` becomes the cookie) is followed once with that cookie and the
    same headers, as a browser does."""
    c = http.client.HTTPConnection("127.0.0.1", app["port"], timeout=20)
    h = {"Host": host or f"127.0.0.1:{app['port']}"} | (headers or {})
    if token is not None and path.startswith("/api/"):
        h["X-PBA-Token"] = token
    data = None if body is None else json.dumps(body).encode()
    if data is not None:
        h["Content-Type"] = "application/json"
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    out = (r.status, r.getheader("Content-Type") or "", r.read())
    loc, cookie = r.getheader("Location"), r.getheader("Set-Cookie")
    c.close()
    if follow and out[0] in (301, 302, 303, 307) and loc and method == "GET":
        jar = {"Cookie": cookie.split(";", 1)[0]} if cookie else {}
        return _req(app, "GET", urlsplit(loc)._replace(scheme="", netloc="").geturl(), None, token, host,
                    (headers or {}) | jar, follow=False)  # fmt: skip
    return out


def test_v2_24_app_url_and_guards(app):
    """SPEC v2.24: the url is http://127.0.0.1:<port>/?t=<token>; a request without the token, with a foreign Host, or for
    a path outside the library is refused (403 / 404), never served."""
    u = urlsplit(app["url"])
    assert (u.scheme, u.hostname, u.port, u.query) == ("http", "127.0.0.1", app["port"], "t=tok123"), app["url"]
    assert _req(app, "GET", "/?t=tok123")[0] == 200
    assert _req(app, "GET", "/")[0] == 403
    assert _req(app, "GET", "/api/matches", token=None)[0] == 403
    assert _req(app, "GET", "/api/matches", token="nope")[0] == 403
    assert _req(app, "GET", "/?t=tok123", host="evil.example:80")[0] == 403
    assert _req(app, "GET", "/?t=tok123", host=f"localhost:{app['port']}")[0] == 200
    for bad in ("/files/../outside.txt?t=tok123", "/files/%2e%2e/outside.txt?t=tok123",
                "/files/2026-11-30_daytona/../../outside.txt?t=tok123"):  # fmt: skip
        st, _, body = _req(app, "GET", bad)
        assert st in (403, 404) and b"secret" not in body, (bad, st)
    assert _req(app, "GET", "/files/2026-11-30_daytona/report.html")[0] == 403  # a file needs the token too


def test_v2_24_app_matches_and_files(app):
    """SPEC v2.24 `GET /api/matches`: one row per folder with run_summary.json or run_progress.json; paths relative to the
    library, null when absent; `GET /files/...` serves them, videos with byte ranges (206)."""
    st, ctype, body = _req(app, "GET", "/api/matches")
    assert st == 200 and "json" in ctype
    rows = {m["id"]: m for m in json.loads(body)["matches"]}
    assert set(rows) == {"2026-11-30_daytona", "2026-11-30_women"}, rows
    m1, m2 = rows["2026-11-30_daytona"], rows["2026-11-30_women"]
    assert (m1["status"], m1["report"], m1["film"]) == ("done", "2026-11-30_daytona/report.html",
                                                        "2026-11-30_daytona/xem_ca_tran.mp4")  # fmt: skip
    assert m1["share"] == ["2026-11-30_daytona/share/43_9x16.mp4"], m1
    assert (m2["status"], m2["report"], m2["film"], m2["share"]) == ("running", None, None, []), m2
    st, ctype, body = _req(app, "GET", "/files/2026-11-30_daytona/report.html?t=tok123")
    assert st == 200 and "text/html" in ctype and "báo cáo".encode() in body
    st, ctype, body = _req(
        app, "GET", "/files/2026-11-30_daytona/xem_ca_tran.mp4?t=tok123", headers={"Range": "bytes=10-109"}
    )
    assert st == 206 and body == (bytes(range(256)) * 8)[10:110], (st, len(body))


def test_v2_24_app_frame(app):
    """SPEC v2.24 `GET /api/frame?video=&t=`: a JPEG of the video at t."""
    from urllib.parse import quote

    import cv2
    import numpy as np

    st, ctype, body = _req(app, "GET", f"/api/frame?video={quote(str(TEST_VIDEO))}&t=10")
    assert st == 200 and "jpeg" in ctype, (st, ctype)
    img = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR)
    assert img is not None and img.shape[:2] == (360, 640), None if img is None else img.shape


def test_v2_24_app_court_and_run(app):
    """SPEC v2.24: `POST /api/court` solves the clicked points and saves `<id>/points.json` in the `--points` format (400
    when it cannot solve); `POST /api/run` starts `pba run VIDEO --out <library>/<id> --points <library>/<id>/points.json`
    through the runner, 409 while that id runs."""
    from pickleball_analysis.calib.tool import load_points_file

    doc = json.loads(POINTS.read_text(encoding="utf-8"))
    pts = [{"name": p["name"], "u": p["u"], "v": p["v"]} for p in doc["points"]]
    body = {
        "id": "2026-12-01_test",
        "video": str(TEST_VIDEO),
        "t": 10.0,
        "image_size": doc["image_size"],
        "points": pts,
    }
    st, _, out = _req(app, "POST", "/api/court", body)
    res = json.loads(out)
    assert st == 200 and res["ok"] is True and res["n"] == len(pts) and res["mean_px"] <= 8.0, res
    saved, size = load_points_file(app["lib"] / "2026-12-01_test" / "points.json")
    assert size == tuple(doc["image_size"]) and [(p["name"], p["u"], p["v"]) for p in saved] == [
        (p["name"], p["u"], p["v"]) for p in pts]  # fmt: skip
    st, _, out = _req(app, "POST", "/api/court", body | {"id": "2026-12-01_bad", "points": pts[:3]})
    assert st == 400 and json.loads(out).get("message"), out
    st, _, _ = _req(app, "POST", "/api/run", {"id": "2026-12-01_test", "video": str(TEST_VIDEO)})
    assert st in (200, 202), st
    lib = app["lib"]
    want = [
        "run",
        str(TEST_VIDEO),
        "--out",
        str(lib / "2026-12-01_test"),
        "--points",
        str(lib / "2026-12-01_test" / "points.json"),
    ]
    assert len(app["calls"]) == 1 and app["calls"][0][:6] == want, app["calls"]
    assert _req(app, "POST", "/api/run", {"id": "2026-12-01_test", "video": str(TEST_VIDEO)})[0] == 409
    app["procs"][0].running = False
    assert _req(app, "POST", "/api/run", {"id": "2026-12-01_test", "video": str(TEST_VIDEO)})[0] in (200, 202)


def test_v2_24_app_page(app):
    """SPEC v2.24: the library page lists the matches in Chromium; "Mở báo cáo" opens the report through /files with the
    token; the page has the "Trận mới" entry."""
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1280, "height": 800})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(app["url"])
        page.wait_for_timeout(1200)
        text = page.inner_text("body")
        hrefs = page.eval_on_selector_all("a", "els => els.map(e => e.getAttribute('href') || '')")
        report = next((h for h in hrefs if "2026-11-30_daytona/report.html" in h), None)
        assert report and "t=" not in report, hrefs  # SPEC v2.26 (Answer 96): no token in a link
        page.goto(urljoin(app["url"], report))
        opened = page.inner_text("body")
        b.close()
    assert (
        "Thư viện trận" in text and "Trận mới" in text and "2026-11-30_daytona" in text and "2026-11-30_women" in text
    )
    assert "báo cáo" in opened and not errors, (opened[:200], errors)


def test_v2_24_install_script_static():
    """SPEC v2.24: install.ps1 is there, within its 200 lines, installs from requirements.lock (torch pinned there never),
    ends with `pba doctor` and makes the desktop shortcut."""
    s = (ROOT / "install.ps1").read_text(encoding="utf-8-sig")
    lines = [ln for ln in s.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
    assert len(lines) <= 200, len(lines)
    assert "requirements.lock" in s and "doctor" in s and "Pickleball Analysis" in s and "nvidia-smi" in s
    pinned = [ln.strip() for ln in lock.splitlines() if ln.strip() and not ln.strip().startswith(("#", "-"))]
    assert pinned and all("==" in ln for ln in pinned), [ln for ln in pinned if "==" not in ln][:5]
    assert not any(ln.lower().startswith(("torch==", "torchvision==")) for ln in pinned)


# ---------- SPEC v2.25 (after M7, round 4; DECISIONS D39) ---------------------------------------------------------------
def test_v2_25_names_not_roster(app):
    """Answer 87: names from the page are saved as `<id>/names.json` ({"A1": name, ...}) and never passed as `--roster`;
    no `roster.json` is written for them."""
    doc = json.loads(POINTS.read_text(encoding="utf-8"))
    pts = [{"name": p["name"], "u": p["u"], "v": p["v"]} for p in doc["points"]]
    body = {
        "id": "2026-12-02_names",
        "video": str(TEST_VIDEO),
        "t": 10.0,
        "image_size": doc["image_size"],
        "points": pts,
    }
    assert _req(app, "POST", "/api/court", body)[0] == 200
    names = {"A1": "Minh", "B2": "Lan"}
    st, _, _ = _req(app, "POST", "/api/run", {"id": "2026-12-02_names", "video": str(TEST_VIDEO), "roster": names})
    assert st in (200, 202), st
    d = app["lib"] / "2026-12-02_names"
    saved = json.loads((d / "names.json").read_text(encoding="utf-8"))
    assert {k: saved[k] for k in names} == names and not (d / "roster.json").exists(), (saved, list(d.iterdir()))
    assert "--roster" not in app["calls"][-1], app["calls"][-1]


def test_v2_25_app_log_and_reuse(tmp_path):
    """Answer 92: `pba app` writes `<library>/app.log` with its start and its url without the token; a second start on
    the same library finds it, says "Ứng dụng đang chạy" and exits 0."""
    import os
    import time

    lib = tmp_path / "tran"
    lib.mkdir()
    env = {**os.environ, "PYTHONUTF8": "1"}
    cmd = [sys.executable, "-m", "pickleball_analysis.cli", "app", "--library", str(lib), "--no-browser", "--port", "0"]
    first = subprocess.Popen(
        cmd, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )  # never read, so never a full pipe
    try:
        for _ in range(100):
            if (lib / ".pba_app.json").exists():
                break
            time.sleep(0.2)
        inst = json.loads((lib / ".pba_app.json").read_text(encoding="utf-8"))
        token = inst["url"].split("t=", 1)[1]
        log = (lib / "app.log").read_text(encoding="utf-8")
        assert inst["url"].split("?")[0] in log and token not in log, log[-400:]
        second = subprocess.run(
            cmd, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", timeout=30
        )  # Answer 94: the child writes UTF-8; read it as UTF-8 on Windows too
        assert second.returncode == 0 and "Ứng dụng đang chạy" in second.stdout, (
            second.returncode,
            second.stdout[-300:],
        )
        assert token not in (lib / "app.log").read_text(encoding="utf-8")
    finally:
        first.terminate()
        first.wait(timeout=20)


def test_v2_25_court_step_and_clip_labels(app):
    """SPEC v2.25 (F-v2-75): the library row labels its share clips "Clip chia sẻ:" then "1" …; after a pasted path
    (`input#video-path`, `button#video-open`) the new match shows one frame picker and the court clicker — no visible
    file box, no review-page wording."""
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1280, "height": 900})
        page.goto(app["url"])
        page.wait_for_timeout(800)
        library = page.inner_text("body")
        share_links = page.eval_on_selector_all(
            "a[href*='2026-11-30_daytona/share/']", "els => els.map(e => e.textContent.trim())"
        )
        page.get_by_text("Trận mới", exact=True).first.click()
        page.fill("input#video-path", str(TEST_VIDEO))
        page.click("button#video-open")
        page.wait_for_timeout(2500)
        files = page.eval_on_selector_all(
            "input[type=file]",
            "els => els.filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden').length",
        )
        text = page.inner_text("body")
        b.close()
    assert "Clip chia sẻ:" in library and share_links == ["1"], share_links
    assert files == 0, files
    for words in ("points.json", "Mở video gốc", "Camera được giải khi chạy lại"):
        assert words not in text, words


# ---------- SPEC v2.26 (after M7, round 5; DECISIONS D40) ---------------------------------------------------------------
def test_v2_26_no_token_in_addresses(app):
    """Answer 96: a page or file asked with `?t=` answers 303 to the same address without `t`, setting the cookie
    `pba_t_<port>` (HttpOnly, SameSite=Strict); that address then opens by the cookie; the library page's links carry no
    `t`; the API still wants its header."""
    for path in ("/?t=tok123", "/files/2026-11-30_daytona/report.html?t=tok123"):
        c = http.client.HTTPConnection("127.0.0.1", app["port"], timeout=20)
        c.request("GET", path, headers={"Host": f"127.0.0.1:{app['port']}"})
        r = c.getresponse()
        r.read()
        loc, cookie = r.getheader("Location") or "", r.getheader("Set-Cookie") or ""
        c.close()
        assert r.status == 303 and "t=" not in loc and loc.endswith(path.split("?")[0]), (path, r.status, loc)
        flags = [f.strip().lower() for f in cookie.split(";")]
        assert (
            cookie.startswith(f"pba_t_{app['port']}=tok123") and "httponly" in flags and "samesite=strict" in flags
        ), cookie
        st, _, body = _req(app, "GET", path.split("?")[0], headers={"Cookie": cookie.split(";", 1)[0]}, follow=False)
        assert st == 200 and body, (path, st)
    st, _, page = _req(app, "GET", "/?t=tok123")
    assert st == 200 and b"t=tok123" not in page.replace(b"X-PBA-Token", b""), "the page itself shows no ?t= link"
    assert _req(app, "GET", "/api/matches", token=None, headers={"Cookie": f"pba_t_{app['port']}=tok123"})[0] == 403


# ---------- SPEC v2.27 (M8 round 1, DECISIONS D41): Answer 98 ------------------------------------------------------
def test_v2_27_cookie_lifetime_and_403_page(app):
    """Answer 98: the cookie outlives a browser restart (Max-Age >= 7 days; the token changes at every start); a page or
    file refused for its token answers 403 with a short Vietnamese HTML page that says to reopen the app from the Desktop
    icon, and shows no token; the API keeps its JSON 403."""
    c = http.client.HTTPConnection("127.0.0.1", app["port"], timeout=20)
    c.request("GET", "/?t=tok123", headers={"Host": f"127.0.0.1:{app['port']}"})
    r = c.getresponse()
    r.read()
    cookie = r.getheader("Set-Cookie") or ""
    c.close()
    age = re.search(r"(?i)max-age=(\d+)", cookie)
    assert age and int(age.group(1)) >= 7 * 86400, cookie
    for path in ("/", "/?t=nope", "/files/2026-11-30_daytona/report.html", "/files/2026-11-30_daytona/report.html?t=x"):
        st, ctype, body = _req(app, "GET", path, follow=False, headers={"Cookie": f"pba_t_{app['port']}=old"})
        text = body.decode("utf-8", "replace")
        assert st == 403 and "text/html" in ctype, (path, st, ctype)
        assert "Desktop" in text and "Pickleball Analysis" in text and "tok123" not in text, (path, text[:300])
    st, ctype, body = _req(app, "GET", "/api/matches", token="nope")
    assert st == 403 and "json" in ctype and "message" in json.loads(body), (st, ctype)
