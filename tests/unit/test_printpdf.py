"""`pba print` (SPEC v2.27): what QC's test_m8 does not reach — the browser chosen when Playwright's Chromium is not
installed, the message when none starts, a page printed as print media at the CSS page size with backgrounds, the PDF
written whole or not at all. Playwright is replaced by a fake here; QC's print test prints with the real one."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

from pickleball_analysis.cli import main
from pickleball_analysis.report import printpdf as P


class Refused(Exception):
    pass


class FakeChromium:
    def __init__(self, starts: set, page=None) -> None:
        self.starts, self.page, self.tried = starts, page, []

    def launch(self, channel=None):
        self.tried.append(channel)
        if channel not in self.starts:
            raise Refused(f"Executable doesn't exist for {channel}\nlong install hint")
        return FakeBrowser(self.page)


class FakeBrowser:
    def __init__(self, page) -> None:
        self.page, self.closed = page, False

    def new_page(self):
        self.page.browser = self
        return self.page

    def close(self) -> None:
        self.closed = True


class FakePage:
    def __init__(self) -> None:
        self.calls, self.fail, self.browser = [], False, None

    def goto(self, url):
        self.calls.append(("goto", url))

    def emulate_media(self, media):
        self.calls.append(("media", media))

    def evaluate(self, script):
        self.calls.append(("evaluate", script))

    def pdf(self, path, prefer_css_page_size, print_background):
        self.calls.append(("pdf", prefer_css_page_size, print_background))
        Path(path).write_bytes(b"%PDF-1.7 half")
        if self.fail:
            raise Refused("disk full")
        Path(path).write_bytes(b"%PDF-1.7 whole")


def test_the_first_browser_that_starts_prints_and_none_starting_says_what_to_install():
    edge = FakeChromium({"msedge"}, FakePage())
    assert isinstance(P.launch(edge, Refused), FakeBrowser) and edge.tried == [None, "msedge"]
    none = FakeChromium(set())
    with pytest.raises(P.PrintError) as exc:
        P.launch(none, Refused)
    said = str(exc.value)
    assert none.tried == list(P.CHANNELS) and "Microsoft Edge" in said and "ổ đĩa" in said
    assert "chromium: Executable doesn't exist for None;" in said and "long install hint" not in said


@pytest.fixture()
def fake_page(monkeypatch):
    page = FakePage()
    chromium = FakeChromium({"msedge"}, page)

    class Ctx:
        def __enter__(self):
            return types.SimpleNamespace(chromium=chromium)

        def __exit__(self, *exc):
            return False

    module = types.ModuleType("playwright.sync_api")
    module.Error, module.sync_playwright = Refused, Ctx
    monkeypatch.setitem(sys.modules, "playwright.sync_api", module)
    return page


def test_the_report_is_printed_as_print_media_at_its_page_size_and_written_whole(tmp_path, fake_page, capsys):
    with pytest.raises(P.PrintError, match="report.html"):
        P.print_report(tmp_path)
    (tmp_path / "report.html").write_text("<p>report</p>", encoding="utf-8")
    out = P.print_report(tmp_path)
    assert out == tmp_path / "report.pdf" and out.read_bytes() == b"%PDF-1.7 whole"
    assert fake_page.calls[0] == ("goto", (tmp_path / "report.html").resolve().as_uri())
    assert fake_page.calls[1] == ("media", "print") and fake_page.calls[-1] == ("pdf", True, True)
    assert fake_page.browser.closed and not list(tmp_path.glob("*.part"))
    assert main(["print", str(tmp_path), "--out", str(tmp_path / "copy.pdf")]) == 0
    assert (tmp_path / "copy.pdf").read_bytes() == b"%PDF-1.7 whole" and "copy.pdf" in capsys.readouterr().out
    assert main(["print", str(tmp_path / "nowhere")]) == 1 and "report.html" in capsys.readouterr().err


def test_a_failed_print_says_why_in_vietnamese_and_leaves_the_earlier_pdf(tmp_path, fake_page, monkeypatch, capsys):
    (tmp_path / "report.html").write_text("<p>report</p>", encoding="utf-8")
    (tmp_path / "report.pdf").write_bytes(b"%PDF-1.7 earlier")
    fake_page.fail = True
    with pytest.raises(P.PrintError, match="không in được báo cáo: disk full"):
        P.print_report(tmp_path)
    assert (tmp_path / "report.pdf").read_bytes() == b"%PDF-1.7 earlier" and fake_page.browser.closed
    assert not list(tmp_path.glob("*.part"))
    fake_page.fail = False

    def locked(src, dst):
        raise PermissionError(5, "Access is denied", str(src))

    monkeypatch.setattr(P.os, "replace", locked)  # the earlier PDF open in a reader
    assert main(["print", str(tmp_path)]) == 1
    said = capsys.readouterr().err
    assert "report.pdf: tệp đang mở" in said and ".part" not in said and "Traceback" not in said
    assert (tmp_path / "report.pdf").read_bytes() == b"%PDF-1.7 earlier" and not list(tmp_path.glob("*.part"))
