"""`pba app` (SPEC v2.24, API_CONTRACT `make_app`): the local web app (server.py, page.py; page.html, app.js,
app.css). `serve` reuses an instance already serving the library (the shortcut opened twice opens the same app)."""

from __future__ import annotations

import json
import os
import urllib.request
import webbrowser
from pathlib import Path

from .server import make_app

INSTANCE = ".pba_app.json"  # in the library: the serving instance's url (its token) and pid


def running(library: Path) -> str | None:
    """The url of an app already serving this library, else None."""
    doc = Path(library) / INSTANCE
    try:
        url = json.loads(doc.read_text(encoding="utf-8"))["url"]
        token = url.split("t=", 1)[1]
        req = urllib.request.Request(url.split("?")[0] + "api/matches", headers={"X-PBA-Token": token})
        with urllib.request.urlopen(req, timeout=3) as r:  # noqa: S310 - 127.0.0.1 only
            return url if r.status == 200 else None
    except (OSError, ValueError, KeyError, IndexError):
        return None


def serve(library: Path, port: int = 0, open_browser: bool = True) -> int:
    library = Path(library).expanduser()
    if (url := running(library)) is not None:
        print(f"Ứng dụng đang chạy: {url}")
        if open_browser:
            webbrowser.open(url)
        return 0
    server, url = make_app(library, port)
    (library / INSTANCE).write_text(json.dumps({"url": url, "pid": os.getpid()}), encoding="utf-8")
    print(
        f"Pickleball Analysis: {url}\nThư viện: {library}\nĐóng cửa sổ này để tắt ứng dụng (phân tích đang chạy vẫn tiếp tục)."
    )
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        (library / INSTANCE).unlink(missing_ok=True)
    return 0


__all__ = ["make_app", "serve"]
