"""`pba app` (SPEC v2.24, DECISIONS D38): the library of matches, a new match with its court clicked on one frame, the
run's progress, its outputs. A stdlib server on 127.0.0.1 only: a Host not 127.0.0.1:<port> / localhost:<port>, a
request without the session's token (query `t` on a page or file, else the app's cookie; header X-PBA-Token on the API)
or a path outside the library gets 403; a page or file asked with its `t` answers 303 to the address without it, the
token now the cookie (SPEC v2.26: no address shows the token). `pba run` goes through `runner(argv)` (default:
`default_runner`)."""

from __future__ import annotations

import copy
import json
import logging
import mimetypes
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, unquote, urlencode, urlsplit

from .. import __version__

HERE = Path(__file__).resolve().parent
REPORT = HERE.parent / "report"
VIDEO_TYPES = {".mp4", ".mov", ".mkv", ".avi", ".m4v", ".webm", ".mts", ".m2ts"}
ID_RE = re.compile(r"^[\w.-]{1,120}$")
STEM_CHARS = 80  # a match id: the date, "_", the video's name cut to this
FONT_RE = re.compile(r"open-sans-(latin-ext|latin|vietnamese)-(\d{3})-normal\.woff2")  # /fonts/: the report's Open Sans
LOG = logging.getLogger("pba.app")  # <library>/app.log (`serve`): the tracebacks of failed requests
COOKIE_AGE_S = 30 * 86400  # SPEC v2.27 (Answer 98): Max-Age; the token itself changes at every start
REFUSED_PAGE = (  # SPEC v2.27 (Answer 98): a page or file refused for its token; no token in it
    '<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
    '<title>Pickleball Analysis</title><p style="font:18px/1.5 sans-serif;max-width:32em;margin:3em auto;padding:0 1em">'
    "Phiên làm việc đã hết. Mở lại Pickleball Analysis từ biểu tượng trên màn hình Desktop (hoặc địa chỉ trong cửa sổ "
    "của ứng dụng).</p></html>"
)


def mean_limit(cfg) -> float:
    """The mean click error «Dùng sân này» allows: the run's own `calib.manual_max_mean_px` (SPEC v2.25, Answer 88)."""
    return float(cfg.calib.manual_max_mean_px)


def default_runner(argv: list[str], log: Path | None = None):
    """`python -m pickleball_analysis.cli ARGV` in its own process group with a console of its own that has no window
    (Windows: closing the app's window leaves it be, and its ffmpeg children open no windows), its output to log."""
    flags = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW) if os.name == "nt" else 0
    out = open(log, "ab") if log else subprocess.DEVNULL  # noqa: SIM115 - closed below, the child has its own handle
    try:
        return subprocess.Popen([sys.executable, "-m", "pickleball_analysis.cli", *argv], stdout=out,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=flags,
                                start_new_session=os.name != "nt")  # fmt: skip
    finally:
        if log:
            out.close()


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def epoch(iso) -> float | None:
    try:
        return datetime.fromisoformat(iso).timestamp()
    except (TypeError, ValueError):
        return None


def alive(pid, started) -> bool:
    """The run's process is still there (True when it cannot tell: no pid, a run of an older version, or no psutil);
    a pid Windows has given to a later process is not it."""
    if pid is None:
        return True
    try:
        import psutil

        born = psutil.Process(int(pid)).create_time()
    except ImportError:
        return True
    except psutil.AccessDenied:
        return True
    except (psutil.Error, TypeError, ValueError):
        return False
    t0 = epoch(started)
    return t0 is None or born <= t0 + 5


class App:
    """The app's state: the library, the token, the runs it started (by match id)."""

    def __init__(
        self, library: Path, token: str, runner, link_hours: float | None = None, workers: int | str | None = None
    ) -> None:
        from ..config import load_config
        from ..queue import JobQueue

        cfg_app = load_config().app
        self.library, self.token, self.runner = Path(library).resolve(), token, runner
        self.link_hours = float(cfg_app.get("link_hours", 72)) if link_hours is None else float(link_hours)
        self.lock = threading.Lock()
        self.library.mkdir(parents=True, exist_ok=True)
        run_fn = (lambda argv, log: runner(argv)) if runner else default_runner
        w = cfg_app.get("workers", 1) if workers is None else workers
        self.queue = JobQueue(self.library, run_fn, workers=w)
        self.procs = self.queue.procs
        self.queue.resume()

    def match_dir(self, mid) -> Path:
        if not isinstance(mid, str) or not ID_RE.match(mid) or mid in (".", ".."):
            raise PermissionError("tên trận không hợp lệ")
        return self.library / mid

    def library_file(self, rel: str) -> tuple[int, Path | None]:
        """(200, the library file a /files path names), 403 when it leaves the library, 404 when it is no file."""
        rel = unquote(rel)
        if rel.startswith(("/", "\\")) or ":" in rel:  # a drive, a share, a stream: never a library file
            return 403, None
        p = (self.library / rel).resolve()
        if p != self.library and self.library not in p.parents:
            return 403, None
        return (200, p) if p.is_file() else (404, None)

    def running(self, name: str, progress: dict) -> bool:
        qst = self.queue.status(name)
        if qst is not None:
            return qst in ("running", "queued")
        return progress.get("status") == "running" and alive(progress.get("pid"), progress.get("started"))

    def foreign(self, out: Path, video: str) -> bool:
        """The folder holds a run of another video: a match's folder is never reused for a new one."""
        was = read_json(out / "run_summary.json").get("video")
        same = lambda a, b: os.path.normcase(str(Path(a).resolve())) == os.path.normcase(str(Path(b).resolve()))  # noqa: E731
        return bool(was) and not same(was, video)

    def matches(self) -> dict:
        from .links import ensure_link, reap_expired

        reap_expired(self.library)
        rows, finished = [], []
        for d in sorted((p for p in self.library.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True):
            summary, progress = read_json(d / "run_summary.json"), read_json(d / "run_progress.json")
            job_st, qst = read_json(d / "status.json"), self.queue.status(d.name)
            if not summary and not progress and not job_st and qst is None:
                continue
            status = (
                "queued"
                if qst == "queued"
                else (progress.get("status") or summary.get("status") or job_st.get("state") or qst or "running")
            )
            status = "needs_court" if status == "needs_calibration" else status
            elapsed = progress.get("elapsed_s", summary.get("total_s"))
            if status == "running" and not self.running(d.name, progress):
                status = "failed"  # the run's process ended without a word
            elif status == "running" and epoch(progress.get("started")) is not None:
                elapsed = round(time.time() - epoch(progress.get("started")), 1)
            root = (d / "run") if (d / "run" / "report.html").is_file() else d
            rel_base = f"{d.name}/run" if root != d else d.name
            share = read_json(root / "share" / "index.json").get("clips", [])
            link = ensure_link(d, self.link_hours) if status == "done" and (root / "report.html").is_file() else None
            rows.append({"id": d.name, "video": summary.get("video"), "status": status,
                         "started": progress.get("started"), "elapsed_s": elapsed,
                         "report": f"{rel_base}/report.html" if (root / "report.html").is_file() else None,
                         "film": f"{rel_base}/xem_ca_tran.mp4" if (root / "xem_ca_tran.mp4").is_file() else None,
                         "share": [f"{rel_base}/{c['file']}" for c in share if (root / c["file"]).is_file()],
                         "share_link": f"/s/{link['token']}/" if link else None,
                         "expires": link["expires"] if link else None,
                         "stage": progress.get("stage"), "index": progress.get("index"), "of": progress.get("of"),
                         "done": progress.get("done", []), "message": progress.get("message"),
                         "video_s": summary.get("video_s")})  # fmt: skip
            if summary.get("status") == "done" and summary.get("video_s"):
                pace = float(summary["total_s"]) / float(summary["video_s"])
                finished.append(((d / "run_summary.json").stat().st_mtime, pace))
        return {"matches": rows, "rate": max(finished)[1] if finished else None, "version": __version__}

    def new_id(self, video: str) -> str:
        stem = re.sub(r"[^\w.-]+", "-", Path(video.replace("\\", "/")).stem)[:STEM_CHARS].strip("-.") or "tran"
        base, n = f"{date.today().isoformat()}_{stem}", 1
        while (self.library / (base if n == 1 else f"{base}-{n}")).exists():
            n += 1
        return base if n == 1 else f"{base}-{n}"

    def court(self, body: dict) -> tuple[int, dict]:
        import numpy as np

        from ..calib.manual import calibrate_from_points, parse_points
        from ..calib.solve import CalibrationError
        from ..config import load_config
        from ..geometry import COURT_KEYPOINTS_WORLD, COURT_LINES
        from ..io.reader import probe

        video, points, size = str(body.get("video") or ""), body.get("points") or [], body.get("image_size")
        mid = body.get("id") or self.new_id(video)
        out, cfg = self.match_dir(mid), load_config()
        if self.foreign(out, video) or self.running(out.name, read_json(out / "run_progress.json")):
            return 409, {"message": "Trận này là của video khác hoặc đang chạy: bấm «Trận mới».", "id": mid}
        solve = copy.deepcopy(cfg)
        solve.calib.manual_max_mean_px = float("inf")  # the lines drawn back for any error; `ok` says what a run takes
        try:
            cam = calibrate_from_points(points, (int(size[0]), int(size[1])), solve)
        except (CalibrationError, ValueError, KeyError, TypeError) as exc:
            return 400, {"message": f"Chưa giải được sân (cần ít nhất 4 điểm đúng tên, không cùng một đường): {exc}",
                         "id": mid}  # fmt: skip
        names, world, image = parse_points(cam.info["points"])
        res = np.linalg.norm(cam.project(world) - image, axis=1)
        mean, worst, n = float(res.mean()), float(res.max()), len(names)
        fps = probe(video).fps if Path(video).is_file() else 30.0
        ok = n >= int(cfg.court.min_kps) and mean <= mean_limit(cfg)
        doc = {"image_size": [int(size[0]), int(size[1])], "frame": int(round(float(body.get("t") or 0) * fps)),
               "points": [{"name": p["name"], "u": float(p["u"]), "v": float(p["v"])} for p in points]}  # fmt: skip
        if ok:  # a court the run would refuse never replaces one it takes
            out.mkdir(parents=True, exist_ok=True)
            (out / "points.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        lines = []
        for a, b in COURT_LINES:
            uv = cam.ground_to_image(np.linspace(COURT_KEYPOINTS_WORLD[a], COURT_KEYPOINTS_WORLD[b], 20)[:, :2])
            if np.isfinite(uv).all():
                lines.append(uv.round(1).tolist())
        return 200, {"ok": ok, "mean_px": round(mean, 2), "max_px": round(worst, 2), "n": n, "id": mid,
                     "warnings": list(cam.info.get("warnings", [])), "lines": lines}  # fmt: skip

    def run(self, body: dict) -> tuple[int, dict]:
        out, video = self.match_dir(body.get("id")), str(body.get("video") or "")
        if not Path(video).is_file():
            return 400, {"message": f"Không thấy video: {video}"}
        if self.foreign(out, video):
            return 409, {"message": "Thư mục trận này là của video khác: bấm «Trận mới»."}
        with self.lock:
            if self.running(out.name, read_json(out / "run_progress.json")):
                return 409, {"message": "Trận này đang chạy."}
            out.mkdir(parents=True, exist_ok=True)
            argv = ["run", video, "--out", str(out)]
            argv += ["--points", str(out / "points.json")] if (out / "points.json").is_file() else []
            names = {k: str(v).strip() for k, v in sorted((body.get("roster") or {}).items())
                     if re.fullmatch(r"[AB][1-9]", str(k)) and str(v or "").strip()}  # fmt: skip
            if names:  # SPEC v2.25 / Answer 87: <id>/names.json, read by the report as a roster's names, never --roster
                (out / "names.json").write_text(json.dumps(names, ensure_ascii=False, indent=1), encoding="utf-8")
            elif "roster" in body:  # the names cleared on the page: the old ones go
                (out / "names.json").unlink(missing_ok=True)
            self.queue.enqueue(out.name, argv, out / "run.log")
        return 202, {"ok": True, "id": out.name}

    def open_folder(self, body: dict) -> tuple[int, dict]:
        d = self.match_dir(body.get("id"))
        if not d.is_dir():
            return 404, {"message": "Không có thư mục này."}
        if os.name == "nt":
            os.startfile(str(d))  # noqa: S606 - the user's own folder in Explorer
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(d)])
        return 200, {"ok": True}


def pick_video() -> str | None:
    """The OS file dialog (tk, in its own process: the server's threads have no window loop); None if cancelled."""
    code = ("import tkinter as t, tkinter.filedialog as f; r = t.Tk(); r.withdraw(); r.attributes('-topmost', True); "
            "print(f.askopenfilename(title='Chọn video trận đấu', filetypes=[('Video', '*.mp4 *.mov *.mkv *.avi "
            "*.m4v *.webm *.mts')]))")  # fmt: skip
    try:
        got = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return got.stdout.strip() or None


def frame_jpeg(video: str, t: float) -> tuple[bytes, dict]:
    import cv2

    from ..calib.tool import read_frame
    from ..io.reader import probe

    info = probe(video)
    ok, buf = cv2.imencode(".jpg", read_frame(video, t), [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        raise OSError("không mã hoá được khung hình")
    return buf.tobytes(), {"X-Fps": f"{info.fps:.6f}", "X-Duration": f"{info.duration_s:.3f}"}


def same_token(given: str, token: str) -> bool:
    return secrets.compare_digest(given.encode("utf-8", "replace"), token.encode("utf-8"))


class Handler(BaseHTTPRequestHandler):
    app: App
    port: int
    server_version = f"pba/{__version__}"

    def log_message(self, fmt, *args):  # quiet: the console is the coach's
        return

    def send(self, code: int, body: bytes, ctype: str, headers: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def json(self, code: int, doc) -> None:
        self.send(code, json.dumps(doc, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def cookie(self) -> str:  # named by port: two apps on one PC keep their own; outlives a browser restart (Answer 98)
        return f"pba_t_{self.port}={self.app.token}; Path=/; Max-Age={COOKIE_AGE_S}; SameSite=Strict; HttpOnly"

    def host_ok(self) -> bool:
        return self.headers.get("Host", "") in (f"127.0.0.1:{self.port}", f"localhost:{self.port}")

    def allowed(self, api: bool) -> bool:
        """Host first; the API by its header only; a page or file by a `?t=` (a wrong one is refused whatever the
        cookie) else by the cookie."""
        if not self.host_ok():
            return False
        if api:
            return same_token(self.headers.get("X-PBA-Token", ""), self.app.token)
        query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
        if "t" in query:
            return same_token(query["t"][0], self.app.token)
        cookie = dict(c.strip().split("=", 1) for c in self.headers.get("Cookie", "").split(";") if "=" in c)
        return same_token(cookie.get(f"pba_t_{self.port}", ""), self.app.token)

    def without_token(self) -> None:
        """SPEC v2.26 (Answer 96): 303 to the same address without `t`, the token now the cookie; never off this host."""
        split = urlsplit(self.path)
        rest = urlencode([(k, v) for k, v in parse_qsl(split.query, keep_blank_values=True) if k != "t"])
        where = "/" + split.path.lstrip("/\\") + (f"?{rest}" if rest else "")  # "/\host" reads as "//host" too
        self.send(303, b"", "text/plain; charset=utf-8", {"Location": where, "Set-Cookie": self.cookie()})

    def share_get(self, rest: str) -> None:
        from .links import REFUSED_SHARE, landing_html, resolve_token, scoped_file

        if not self.host_ok():
            return self.send(403, REFUSED_SHARE.encode("utf-8"), "text/html; charset=utf-8")
        parts = rest.split("/", 1)
        tok, sub = parts[0], (parts[1] if len(parts) > 1 else "")
        hit = resolve_token(self.app.library, tok)
        if hit is None:
            return self.send(403, REFUSED_SHARE.encode("utf-8"), "text/html; charset=utf-8")
        job_dir, doc = hit
        if not sub:
            return self.send(200, landing_html(job_dir, tok, doc), "text/html; charset=utf-8")
        code, p = scoped_file(job_dir, sub)
        if p is None:
            if code == 403:
                return self.send(403, REFUSED_SHARE.encode("utf-8"), "text/html; charset=utf-8")
            return self.send(404, b"Khong thay tep.", "text/plain; charset=utf-8")
        self.stream_file(p)

    def share_post(self, rest: str) -> None:
        from .links import DELETED_PAGE, REFUSED_SHARE, delete_job, resolve_token

        if not self.host_ok():
            return self.send(403, REFUSED_SHARE.encode("utf-8"), "text/html; charset=utf-8")
        parts = rest.split("/", 1)
        tok, sub = parts[0], (parts[1] if len(parts) > 1 else "")
        hit = resolve_token(self.app.library, tok)
        if hit is None or sub != "done":
            return self.send(403, REFUSED_SHARE.encode("utf-8"), "text/html; charset=utf-8")
        delete_job(self.app.library, hit[0], "downloaded")
        return self.send(200, DELETED_PAGE.encode("utf-8"), "text/html; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path
        if path.startswith("/s/"):
            return self.share_get(path[len("/s/") :])
        if not self.allowed(path.startswith("/api/")):  # a page or file: the page that says what to do (Answer 98)
            if path.startswith("/api/"):
                return self.json(403, {"message": "Không được phép."})
            return self.send(403, REFUSED_PAGE.encode("utf-8"), "text/html; charset=utf-8")
        if not path.startswith("/api/") and "t" in parse_qs(urlsplit(self.path).query, keep_blank_values=True):
            return self.without_token()
        try:
            if path == "/":
                return self.page()
            if path == "/api/matches":
                return self.json(200, self.app.matches())
            if path == "/api/frame":
                q = parse_qs(urlsplit(self.path).query)
                video = q.get("video", [""])[0]
                if Path(video).suffix.lower() not in VIDEO_TYPES or not Path(video).is_file():
                    return self.json(404, {"message": f"Không mở được video: {video}"})
                body, headers = frame_jpeg(video, float(q.get("t", ["10"])[0]))
                return self.send(200, body, "image/jpeg", headers)
            if path.startswith("/files/"):
                return self.file(path[len("/files/") :])
            name = path[len("/fonts/") :]  # one file name of report/fonts/, else 404
            if path.startswith("/fonts/") and FONT_RE.fullmatch(name) and (REPORT / "fonts" / name).is_file():
                return self.send(200, (REPORT / "fonts" / name).read_bytes(), "font/woff2")
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return None
        except Exception as exc:  # noqa: BLE001 - one request's failure is its own answer, never the app's
            LOG.exception("GET %s", path)  # the path only: the query (the token) stays out of the log
            return self.json(500, {"message": f"{type(exc).__name__}: {exc}"})
        return self.json(404, {"message": "Không có trang này."})

    def do_POST(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path
        if path.startswith("/s/"):
            return self.share_post(path[len("/s/") :])
        if not self.allowed(True):
            return self.json(403, {"message": "Không được phép."})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            routes = {"/api/court": self.app.court, "/api/run": self.app.run, "/api/open": self.app.open_folder}
            if path == "/api/pick-video":
                return self.json(200, {"video": pick_video()})
            if path in routes:
                return self.json(*routes[path](body if isinstance(body, dict) else {}))
        except PermissionError as exc:
            return self.json(403, {"message": str(exc)})
        except (OSError, ValueError) as exc:
            return self.json(400, {"message": str(exc)})
        except Exception as exc:  # noqa: BLE001
            LOG.exception("POST %s", path)
            return self.json(500, {"message": f"{type(exc).__name__}: {exc}"})
        return self.json(404, {"message": "Không có trang này."})

    def page(self) -> None:
        from .page import render

        self.send(200, render(self.app).encode("utf-8"), "text/html; charset=utf-8", {"Set-Cookie": self.cookie()})

    def file(self, rel: str) -> None:
        """A library file, streamed; `Range: bytes=a-b` its part (206: a video seeks); opened by the page's cookie."""
        code, p = self.app.library_file(rel)
        if p is None:
            return self.json(code, {"message": "Không có tệp này trong thư viện."})
        self.stream_file(p)

    def stream_file(self, p: Path) -> None:
        size, ctype = p.stat().st_size, mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        ctype += "; charset=utf-8" if ctype.startswith("text/") else ""
        m = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", ""))
        a, b, code = 0, size - 1, 200
        if m and (m.group(1) or m.group(2)):
            a = int(m.group(1)) if m.group(1) else max(0, size - int(m.group(2)))
            b, code = min(int(m.group(2)) if m.group(1) and m.group(2) else size - 1, size - 1), 206
            if a > b:
                return self.send(416, b"", ctype, {"Content-Range": f"bytes */{size}"})
        self.send_response(code)
        for k, v in (("Content-Type", ctype), ("Content-Length", str(b - a + 1)), ("Accept-Ranges", "bytes"),
                     ("Cache-Control", "no-store")):  # fmt: skip
            self.send_header(k, v)
        if code == 206:
            self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
        self.end_headers()
        with p.open("rb") as fh:
            fh.seek(a)
            left = b - a + 1
            while left > 0 and (chunk := fh.read(min(1 << 20, left))):
                self.wfile.write(chunk)  # a browser that stops reading (a seek) ends here: do_GET lets it go
                left -= len(chunk)


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address) -> None:  # a request's error outside its handler: app.log
        LOG.exception("request from %s", client_address[0])

    def server_close(self) -> None:
        app = getattr(self.RequestHandlerClass, "app", None)
        if app is not None and hasattr(app, "queue"):
            app.queue.close()
        super().server_close()


def make_app(
    library: Path,
    port: int = 0,
    token: str | None = None,
    runner=None,
    link_hours: float | None = None,
    workers: int | str | None = None,
) -> tuple[ThreadingHTTPServer, str]:
    """The server (not yet serving) and its url, http://127.0.0.1:<port>/?t=<token> (API_CONTRACT); `runner(argv)`
    starts `pba run` (default: `default_runner`, its output to <id>/run.log)."""
    app = App(Path(library), token or secrets.token_urlsafe(18), runner, link_hours=link_hours, workers=workers)
    handler = type("PbaHandler", (Handler,), {"app": app, "port": 0})
    server = Server(("127.0.0.1", int(port)), handler)
    handler.port = server.server_address[1]
    server.daemon_threads = True
    return server, f"http://127.0.0.1:{handler.port}/?t={app.token}"
