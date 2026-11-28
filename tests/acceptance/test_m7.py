"""M7 acceptance (QC-owned, written 2026-11-28 for M7 round 2; DECISIONS D32, SPEC §5.10 v2.19).

AC-7.1 on QC's KPI fixture match (`test_metrics.make_matchdata`): `pba report` writes one offline `report.html`, Vietnamese,
the §5.10 sections in order with fixed ids and titles, "3 điều cần sửa" chosen by SPEC v2.19's rule (QC's reference
implementation below), evidence clips linked from `clips/index.json`, a rally list and a data-quality section with one row
per rally, the score labelled an estimate, and no horizontal scroll at 390 px or 1440 px.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from qc.acc import require

SECTIONS = [  # SPEC §5.10 v2.19: id, exact <h2> title, in this order
    ("can-sua", "3 điều cần sửa"),
    ("tom-tat", "Tóm tắt trận đấu"),
    ("cau-thu", "Thẻ cầu thủ"),
    ("doi-hinh", "Vị trí đội hình"),
    ("cu-danh", "Cú đánh và kết quả"),
    ("giao-tra", "Giao bóng và trả giao bóng"),
    ("loi", "Bản đồ lỗi"),
    ("bong-bong-tang-toc", "Bóng bổng và tăng tốc"),
    ("ban-do-nhiet", "Bản đồ nhiệt"),
    ("pha-bong", "Danh sách pha bóng"),
    ("ky-thuat", "Kỹ thuật"),
    ("chat-luong", "Chất lượng dữ liệu"),
]

# A test config (SPEC v2.19 `report:`): the rule is tested on these, not on the shipped defaults.
CONFIG = {
    "report": {
        "min_n": 2,
        "targets": {
            "K20_set_at_contact_rate": {"target": 0.8, "better": "higher", "scale": 0.2},
            "K3_kitchen_arrival_s": {"target": 1.0, "better": "lower", "scale": 0.5},
            "K10_popup_rate": {"target": 0.1, "better": "lower", "scale": 0.1},
            "K12_unforced_error_rate": {"target": 0.2, "better": "lower", "scale": 0.1},
            "K6_transition_dwell_s": {"target": 0.5, "better": "lower", "scale": 0.5},
        },
    }
}


class _Doc(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict, str | None]] = []
        self.sections: list[str] = []
        self.h2: list[str] = []
        self._in_h2 = False
        self._cur_section: str | None = None
        self.text_by_section: dict[str, str] = {}
        self.lang = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a, self._cur_section))
        if tag == "html":
            self.lang = a.get("lang")
        if tag == "section" and a.get("id"):
            self._cur_section = a["id"]
            self.sections.append(a["id"])
        if tag == "h2":
            self._in_h2 = True
            self.h2.append("")

    def handle_endtag(self, tag):
        if tag == "h2":
            self._in_h2 = False

    def handle_data(self, data):
        if self._in_h2:
            self.h2[-1] += data
        if self._cur_section:
            self.text_by_section[self._cur_section] = self.text_by_section.get(self._cur_section, "") + data


def _block_value(block):
    if not isinstance(block, dict):
        return None, 0
    if "value" in block:
        return block.get("value"), int(block.get("den") or 0)
    if "mean" in block:
        return block.get("mean"), int(block.get("n") or 0)
    return None, 0


def expected_fixes(metrics: dict, cfg: dict) -> list[tuple[str, str]]:
    """SPEC v2.19's rule, QC's reference: for each player block and each target KPI (config order) with a value and
    n >= min_n, d = (target - v) / scale if better is higher else (v - target) / scale; candidates d > 0; the three
    largest d; ties by the KPI's config order, then the player id."""
    rep = cfg["report"]
    order = list(rep["targets"])
    cands = []
    for pid in sorted(metrics["players"]):
        block = metrics["players"][pid]
        for k, t in rep["targets"].items():
            v, n = _block_value(block.get(k))
            if v is None or n < rep["min_n"]:
                continue
            d = (t["target"] - v) / t["scale"] if t["better"] == "higher" else (v - t["target"]) / t["scale"]
            if d > 0:
                cands.append((-round(d, 9), order.index(k), pid, k))
    return [(pid, k) for _, _, pid, k in sorted(cands)[:3]]


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory):
    mod = require("pickleball_analysis.metrics", "compute_metrics")
    rep = require("pickleball_analysis.report", "write_report")
    from test_metrics import make_matchdata

    from pickleball_analysis.io.writers import write_match

    md = make_matchdata()
    md.metrics = mod.compute_metrics(md, None)
    out = tmp_path_factory.mktemp("m7_report")
    write_match(md, out)
    (out / "clips").mkdir()
    clips = [
        {
            "rally_id": int(r.rally_id),
            "t_start": float(r.t_start),
            "t_end": float(r.t_end),
            "server": r.server_id,
            "winner": r.winner_team,
            "shots": int(r.n_shots),
            "flags": [],
            "file": f"clips/{int(r.rally_id)}.mp4",
            "overlay": f"clips/{int(r.rally_id)}_ov.mp4",
        }
        for r in md.rallies.itertuples()
    ]
    (out / "clips" / "index.json").write_text(
        json.dumps({"video": "x.mp4", "fps": 30.0, "padding_s": 1.0, "clips": clips}), encoding="utf-8"
    )
    path = rep.write_report(out, CONFIG)
    return out, Path(path), md


@pytest.fixture(scope="module")
def doc(run_dir):
    _, path, _ = run_dir
    d = _Doc()
    d.feed(path.read_text(encoding="utf-8"))
    return d


def test_ac_7_1_offline(run_dir):
    _, path, _ = run_dir
    html = path.read_text(encoding="utf-8")
    ext = re.findall(r"""(?:src|href|data)\s*=\s*["']\s*(?:https?:|//)[^"']*""", html, re.I)
    ext += re.findall(r"""url\(\s*["']?\s*(?:https?:|//)""", html, re.I) + re.findall(r"@import", html, re.I)
    assert not ext, ext[:5]
    assert not re.search(r"<script[^>]+src\s*=", html, re.I), "scripts must be inline"


def test_ac_7_1_vietnamese_sections_in_order(doc):
    assert doc.lang == "vi"
    assert doc.sections == [s for s, _ in SECTIONS], doc.sections
    titles = [t.strip() for t in doc.h2]
    for sid, title in SECTIONS:
        assert title in titles, (sid, title, titles)
    assert [t for t in titles if t in dict(SECTIONS).values()] == [t for _, t in SECTIONS]


def test_ac_7_1_three_fixes_rule(run_dir, doc):
    _, _, md = run_dir
    want = expected_fixes(md.metrics, CONFIG)
    assert len(want) == 3, want  # the fixture has at least three candidates under CONFIG
    got = [
        (a.get("data-player"), a.get("data-kpi"))
        for t, a, s in doc.tags
        if s == "can-sua" and "fix" in a.get("class", "").split()
    ]
    assert got == want, (got, want)
    for _t, a, s in doc.tags:
        if s == "can-sua" and "fix" in a.get("class", "").split():
            block = md.metrics["players"][a["data-player"]][a["data-kpi"]]
            v, n = _block_value(block)
            assert abs(float(a["data-value"]) - v) < 1e-6 and int(a["data-n"]) == n, (a, block)
            assert abs(float(a["data-target"]) - CONFIG["report"]["targets"][a["data-kpi"]]["target"]) < 1e-9


def test_ac_7_1_fix_evidence_clips(run_dir, doc):
    _, _, md = run_dir
    fixes = [a for t, a, s in doc.tags if s == "can-sua" and "fix" in a.get("class", "").split()]
    links = [a.get("href") for t, a, s in doc.tags if s == "can-sua" and t == "a"]
    for f in fixes:
        ids = sorted(md.metrics["players"][f["data-player"]]["rally_ids"].get(f["data-kpi"], []))[:5]
        for rid in ids:
            assert f"clips/{rid}.mp4" in links, (f["data-player"], f["data-kpi"], rid, links)


def test_ac_7_1_rally_list_links(run_dir, doc):
    _, _, md = run_dir
    rows = [a.get("data-rally-id") for t, a, s in doc.tags if s == "pha-bong" and t == "tr" and a.get("data-rally-id")]
    assert sorted(map(int, rows)) == sorted(md.rallies.rally_id.astype(int)), rows
    hrefs = {a.get("href") for t, a, s in doc.tags if s == "pha-bong" and t == "a"}
    for rid in md.rallies.rally_id.astype(int):
        assert f"clips/{rid}.mp4" in hrefs and f"clips/{rid}_ov.mp4" in hrefs, (rid, hrefs)


def test_ac_7_1_data_quality(run_dir, doc):
    _, _, md = run_dir
    rows = [
        a.get("data-rally-id") for t, a, s in doc.tags if s == "chat-luong" and t == "tr" and a.get("data-rally-id")
    ]
    assert sorted(map(int, rows)) == sorted(md.rallies.rally_id.astype(int)), rows
    notes = [a for t, a, s in doc.tags if a.get("id") == "score-note"]
    assert notes, "the score must be labelled (SPEC v2.19)"
    assert "ước tính" in doc.text_by_section.get("tom-tat", "") + doc.text_by_section.get("chat-luong", "")


@pytest.mark.parametrize("width", [390, 1440])
def test_ac_7_1_layout(run_dir, width):
    pw = pytest.importorskip("playwright.sync_api")
    _, path, _ = run_dir
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": width, "height": 900})
        page.goto(path.resolve().as_uri())
        sw = page.evaluate("document.documentElement.scrollWidth")
        b.close()
    assert sw <= width + 1, (width, sw)
