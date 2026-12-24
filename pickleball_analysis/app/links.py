"""Private download links, expiry window and deletion (SPEC v2.30, AC-8.6, WP6).

Each finished job gets a >= 128-bit random token stored in `<job>/share_link.json`. The link shows ONLY that job
(report, PDF, game_state, source, package), expires after `app.link_hours` (default 72 h), and deletes the whole job
folder on "Tôi đã tải xong" or window expiry, logging one line (time, job id, reason; no names, no token) to app.log."""

from __future__ import annotations

import html
import json
import logging
import secrets
import shutil
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

LINK_FILE = "share_link.json"
LOG = logging.getLogger("pba.app")
ALLOWED_FILES = frozenset({
    "report.html", "report.pdf", "game_state.json", "game_state.js", "three.min.js", "THREE_LICENSE.txt",
    "source.mp4", "package.zip", "xem_ca_tran.mp4", "xem_ca_tran.json",
})  # fmt: skip
ALLOWED_DIRS = frozenset({"fonts", "keyframes", "clips", "share"})
REFUSED_SHARE = (
    '<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
    '<title>Liên kết không hợp lệ</title><body style="font:18px/1.5 sans-serif;max-width:34em;margin:3em auto;padding:0 1em">'
    "<h1>Liên kết không hợp lệ hoặc đã hết hạn</h1>"
    "<p>Liên kết riêng này không tồn tại, đã hết thời hạn tải, hoặc dữ liệu đã được xoá theo yêu cầu bảo mật.</p></body></html>"
)
DELETED_PAGE = (
    '<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
    '<title>Đã xoá dữ liệu</title><body style="font:18px/1.5 sans-serif;max-width:34em;margin:3em auto;padding:0 1em">'
    "<h1>Đã xoá toàn bộ dữ liệu trận đấu</h1>"
    "<p>Video, báo cáo, bảng số liệu và gói tải đã bị xoá khỏi máy chủ. Liên kết này không còn hiệu lực.</p></body></html>"
)


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def delete_job(library: Path, job_dir: Path, reason: str) -> bool:
    """Remove `job_dir` completely and write one privacy-safe line to `app.log` (no names, no token)."""
    from . import app_log

    job_id = job_dir.name
    if not job_dir.exists():
        return False
    shutil.rmtree(job_dir)
    app_log(library).info("delete job=%s reason=%s", job_id, reason)
    return True


def ensure_link(job_dir: Path, link_hours: float = 72.0, now: float | None = None) -> dict:
    """Create `<job_dir>/share_link.json` with a 192-bit token if absent; return its metadata."""
    p = job_dir / LINK_FILE
    doc = _read(p)
    if doc.get("token") and isinstance(doc.get("expires_ts"), int | float):
        return doc
    t0 = time.time() if now is None else float(now)
    exp = t0 + max(0.0, float(link_hours)) * 3600.0
    tz = datetime.now().astimezone().tzinfo
    doc = {
        "token": secrets.token_urlsafe(24),  # 192 bits >= 128 bits
        "created": datetime.fromtimestamp(t0, tz=tz).isoformat(timespec="seconds"),
        "expires": datetime.fromtimestamp(exp, tz=tz).isoformat(timespec="seconds"),
        "expires_ts": exp,
    }
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return doc


def reap_expired(library: Path, now: float | None = None) -> list[str]:
    """Delete every job whose download window ended (or whose link record is corrupt: default delete)."""
    t = time.time() if now is None else float(now)
    deleted: list[str] = []
    if not library.is_dir():
        return deleted
    for d in list(library.iterdir()):
        if not d.is_dir():
            continue
        lp = d / LINK_FILE
        if not lp.exists():
            continue
        doc = _read(lp)
        exp = doc.get("expires_ts")
        if not isinstance(exp, int | float) or t >= float(exp):
            if delete_job(library, d, "expired"):
                deleted.append(d.name)
    return deleted


def resolve_token(library: Path, token: str, now: float | None = None) -> tuple[Path, dict] | None:
    """Find the single job matching `token` (constant-time compare) after reaping expired jobs."""
    reap_expired(library, now=now)
    if not token or len(token) < 16 or not library.is_dir():
        return None
    for d in library.iterdir():
        if not d.is_dir() or not (d / LINK_FILE).is_file():
            continue
        doc = _read(d / LINK_FILE)
        tok = str(doc.get("token") or "")
        if tok and secrets.compare_digest(tok.encode("utf-8"), token.encode("utf-8", "replace")):
            return d, doc
    return None


def scoped_file(job_dir: Path, rel: str) -> tuple[int, Path | None]:
    """Resolve `rel` strictly within `job_dir`'s allowed student outputs (never escapes `job_dir`)."""
    rel = unquote(rel).lstrip("/")
    if not rel or rel.startswith("\\") or ":" in rel or ".." in Path(rel).parts:
        return 403, None
    root = (job_dir / "run") if (job_dir / "run" / "report.html").is_file() else job_dir
    parts = Path(rel).parts
    if parts[0] == "run" and len(parts) > 1 and (job_dir / "run").is_dir():
        parts = parts[1:]
    if len(parts) == 1 and parts[0] in ALLOWED_FILES:
        candidates = [root / parts[0], job_dir / parts[0]]
    elif len(parts) >= 2 and parts[0] in ALLOWED_DIRS:
        candidates = [root.joinpath(*parts)]
    else:
        return 403, None
    for cand in candidates:
        res = cand.resolve()
        if job_dir.resolve() in res.parents and res.is_file():
            return 200, res
    return 404, None


def landing_html(job_dir: Path, token: str, doc: dict) -> bytes:
    """Vietnamese landing page for a single student job: links + "Tôi đã tải xong" delete button."""
    root = (job_dir / "run") if (job_dir / "run" / "report.html").is_file() else job_dir
    base = f"/s/{html.escape(token)}"
    items = []
    if (root / "report.html").is_file():
        items.append(f'<a class="btn primary" href="{base}/report.html">Mở báo cáo trực tuyến</a>')
    if (root / "report.pdf").is_file():
        items.append(f'<a class="btn" href="{base}/report.pdf" download>Tải báo cáo PDF</a>')
    if (job_dir / "package.zip").is_file() or (root / "package.zip").is_file():
        items.append(f'<a class="btn" href="{base}/package.zip" download>Tải gói ngoại tuyến (ZIP)</a>')
    if (root / "xem_ca_tran.mp4").is_file():
        items.append(f'<a class="btn" href="{base}/xem_ca_tran.mp4">Xem phim cả trận</a>')
    exp = html.escape(str(doc.get("expires") or ""))
    page = (
        '<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>Tải báo cáo trận đấu</title><style>"
        "body{font:16px/1.5 'Open Sans',sans-serif;max-width:38em;margin:2.5em auto;padding:0 1em;color:#172747;background:#fbfdff}"
        ".links{display:flex;flex-wrap:wrap;gap:10px;margin:1.2em 0}"
        ".btn,button{min-height:44px;min-width:44px;padding:10px 16px;border-radius:8px;border:1px solid #cbd5e1;"
        "background:#f8faff;color:#172747;text-decoration:none;font:600 15px/1.2 inherit;cursor:pointer;display:inline-flex;align-items:center}"
        ".primary{background:#1b3cbc;color:#fff;border-color:#1b3cbc}"
        ".danger{background:#b42318;color:#fff;border-color:#b42318;margin-top:1.2em}"
        ".note{color:#52637f;font-size:14px}</style><body>"
        f'<h1>Báo cáo trận đấu</h1><p class="note">Liên kết riêng chỉ mở trận này · tự động xoá sau: <b>{exp}</b></p>'
        f'<div class="links">{"".join(items)}</div>'
        f'<form method="post" action="{base}/done"><button type="submit" class="danger">Tôi đã tải xong</button></form>'
        '<p class="note">Bấm «Tôi đã tải xong» để xoá ngay video, báo cáo và toàn bộ tệp của trận này khỏi máy.</p>'
        "</body></html>"
    )
    return page.encode("utf-8")


__all__ = ["ALLOWED_DIRS", "ALLOWED_FILES", "DELETED_PAGE", "LINK_FILE", "REFUSED_SHARE",
           "delete_job", "ensure_link", "landing_html", "reap_expired", "resolve_token", "scoped_file"]  # fmt: skip
