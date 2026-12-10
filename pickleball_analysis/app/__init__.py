"""`pba app` (SPEC v2.24–v2.25, API_CONTRACT `make_app`): the local web app (server.py, page.py; page.html, app.js,
app.css). `serve` reuses an instance already serving the library (the shortcut opened twice opens the same app, and
says so for 3 s); it keeps `<library>/app.log` (the start with the url without its token, the stop — closing the window
too — and every traceback; rotated at 1 MB; Answer 92)."""

from __future__ import annotations

import json
import logging
import os
import sys
import time
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .server import make_app

INSTANCE = ".pba_app.json"  # in the library: the serving instance's url (its token) and pid
LOG = "app.log"


def running(library: Path) -> str | None:
    """The url of an app already serving this library, else None."""
    doc = Path(library) / INSTANCE
    try:
        url = json.loads(doc.read_text(encoding="utf-8"))["url"]
        token = url.split("t=", 1)[1]
        req = urllib.request.Request(url.split("?")[0] + "api/matches", headers={"X-PBA-Token": token})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=3) as r:  # noqa: S310 - 127.0.0.1 only
            return url if r.status == 200 else None
    except (OSError, ValueError, KeyError, IndexError):
        return None


def app_log(library: Path) -> logging.Logger:
    """`<library>/app.log`, 1 MB then one old file; the server's tracebacks go here too (logger "pba.app")."""
    log, path = logging.getLogger("pba.app"), str((Path(library) / LOG).resolve())
    for old in [h for h in log.handlers if isinstance(h, RotatingFileHandler)]:
        if old.baseFilename == path:
            return log
        log.removeHandler(old)  # another library in this process (tests): its own log
        old.close()
    handler = RotatingFileHandler(path, maxBytes=1 << 20, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
    return log


def on_window_close(callback):
    """Windows: `callback()` when the console window closes, logs off or shuts down (those end the process without
    running `finally`); a no-op elsewhere. Keep the returned handler alive."""
    if sys.platform != "win32":
        return None
    import ctypes

    def on_event(event: int) -> int:
        if event in (2, 5, 6):  # CTRL_CLOSE_EVENT, CTRL_LOGOFF_EVENT, CTRL_SHUTDOWN_EVENT
            callback()
        return 0  # then Windows' own handler ends the process

    handler = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)(on_event)
    ctypes.windll.kernel32.SetConsoleCtrlHandler(handler, True)
    return handler


def serve(library: Path, port: int = 0, open_browser: bool = True) -> int:
    """Serve the library until stopped; an error is logged (marked `pba_logged`) and raised (the command line keeps
    the console open on it)."""
    from .. import __version__

    library = Path(library).expanduser()
    if (url := running(library)) is not None:
        print(f"Ứng dụng đang chạy: {url}")
        if open_browser:
            webbrowser.open(url)
        time.sleep(3)  # the window says it before it closes
        return 0
    library.mkdir(parents=True, exist_ok=True)
    log = app_log(library)
    try:
        server, url = make_app(library, port)
    except Exception as exc:
        log.exception("start failed")
        exc.pba_logged = True
        raise
    plain, stopped = url.split("?")[0], []  # the url without its token: the log may be read by others

    def stop(how: str = "") -> None:
        if not stopped:
            stopped.append(how)
            (library / INSTANCE).unlink(missing_ok=True)
            log.info("stop %s%s", plain, how)

    log.info("start %s (pba %s, pid %d)", plain, __version__, os.getpid())  # logged before the instance appears
    import threading

    from .links import reap_expired

    stop_reap = threading.Event()

    def _reaper() -> None:
        while not stop_reap.wait(60.0):
            reap_expired(library)

    threading.Thread(target=_reaper, daemon=True).start()
    keep = on_window_close(lambda: (stop_reap.set(), stop(" (window closed)")))
    try:
        tmp = library / (INSTANCE + ".tmp")
        tmp.write_text(json.dumps({"url": url, "pid": os.getpid()}), encoding="utf-8")
        os.replace(tmp, library / INSTANCE)  # a second start never reads half a file
        print(f"Pickleball Analysis: {url}\nThư viện: {library}\nĐóng cửa sổ này để tắt ứng dụng (phân tích đang chạy "
              "vẫn tiếp tục).")  # fmt: skip
        if open_browser:
            webbrowser.open(url)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        log.exception("stopped by an error")
        exc.pba_logged = True
        raise
    finally:
        server.server_close()
        stop()
        del keep
    return 0


__all__ = ["app_log", "make_app", "serve"]
