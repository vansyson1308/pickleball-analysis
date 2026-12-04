"""`pba print DIR` (SPEC v2.27, DECISIONS D41): `DIR/report.html` printed to `DIR/report.pdf` by headless Chromium
through Playwright — print media, the page size of the CSS, backgrounds — as QC's print test prints it, so SPEC v2.26's
print rules hold on it. Playwright's own Chromium when it is installed, else the installed Microsoft Edge (every Windows
10 / 11 has it), else Chrome: the club's PC downloads no browser. Outside every stage's code digest (`stages.AROUND`)."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

CHANNELS = (None, "msedge", "chrome")  # Playwright's Chromium, then the installed Edge, then the installed Chrome


class PrintError(RuntimeError):
    """No report to print, no browser that starts, or a print that failed (a Vietnamese message)."""


def first_line(exc: BaseException) -> str:
    return (str(exc).strip().splitlines() or [type(exc).__name__])[0][:160]


def launch(chromium: Any, error: type[Exception]) -> Any:
    """The first browser of CHANNELS that starts (Playwright's `Browser`)."""
    tried = []
    for channel in CHANNELS:
        try:
            browser = chromium.launch(channel=channel) if channel else chromium.launch()
        except error as exc:
            tried.append(f"{channel or 'chromium'}: {first_line(exc)}")
            continue
        log.info("printing with %s", channel or "Playwright's Chromium")
        return browser
    raise PrintError("Không mở được trình duyệt để in PDF (" + "; ".join(tried) + "). Kiểm tra Microsoft Edge (có sẵn "
                     "trên Windows 10 / 11) và chỗ trống trên ổ đĩa, rồi in lại.")  # fmt: skip


def print_report(run_dir: str | Path, out: str | Path | None = None) -> Path:
    """`run_dir/report.html` -> `out` (default `run_dir/report.pdf`), written whole or not at all."""
    html = Path(run_dir) / "report.html"
    if not html.is_file():
        raise PrintError(f"Không có báo cáo để in: {html}")
    out = Path(out) if out is not None else Path(run_dir) / "report.pdf"
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError as exc:
        raise PrintError("Thiếu Playwright để in PDF: cài lại Pickleball Analysis (install.ps1).") from exc
    part = out.with_name(f"{out.name}.{os.getpid()}.part")  # its own: two prints of one folder never share it
    try:
        with sync_playwright() as p:
            browser = launch(p.chromium, Error)
            try:
                page = browser.new_page()
                page.goto(html.resolve().as_uri())
                page.emulate_media(media="print")
                page.evaluate("document.fonts.ready.then(() => true)")  # the report's fonts are inlined (SPEC v2.25)
                page.pdf(path=str(part), prefer_css_page_size=True, print_background=True)
            finally:
                browser.close()
        os.replace(part, out)
    except Error as exc:  # a page that does not load or crashes while printing
        raise PrintError(f"Trình duyệt không in được báo cáo: {first_line(exc)}") from exc
    except PermissionError as exc:  # Windows: the earlier PDF open in a reader
        raise PrintError(f"Không ghi được {out.name}: tệp đang mở trong một chương trình khác, hãy đóng nó rồi in lại.") \
            from exc  # fmt: skip
    finally:
        part.unlink(missing_ok=True)  # a print cut short leaves no half file (and the earlier PDF as it was)
    return out
