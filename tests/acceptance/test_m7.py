"""M7 acceptance (QC-owned, written 2026-11-28 for M7 round 2, DECISIONS D32, SPEC §5.10 v2.19; round 3 additions D33,
SPEC v2.20).

AC-7.1 on QC's KPI fixture match (`test_metrics.make_matchdata`): `pba report` writes one offline `report.html`, Vietnamese,
the §5.10 sections in order with fixed ids and titles, "3 điều cần sửa" chosen by SPEC v2.19's rule (QC's reference
implementation below), a rally list and a data-quality section with one row per rally, the score labelled an estimate,
and no horizontal scroll at 390 px or 1440 px.
Round 3 (SPEC v2.20): each fix links the moments of its KPI's `evidence` (metrics.json, the faults themselves, not the
denominator's rallies) as `clips/<id>.mp4#t=<s>`; the evidence of the ten default-target KPIs on the fixture; no value
hidden in an inner scroll (player cards at 390 px, every section at 1440 px); `popup` undecided within
`shots.popup_margin_m` of the line; the server back unless more than `metrics.server_back_margin_m` inside his baseline; AC-7.3 `write_trends`
(trends.csv / trends.html by the players' roster names) and the rolling-mean path of "3 điều cần sửa" (`history`).
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd
import pytest

from qc.acc import require

SECTIONS = [  # SPEC §5.10 v2.19 (+ diem-manh v2.21; v2.25: the owner's design puts the summary first): id, <h2>, in order
    ("tom-tat", "Tóm tắt trận đấu"),
    ("can-sua", "3 điều cần sửa"),
    ("diem-manh", "Điều đang làm tốt"),  # SPEC v2.21 (M7 round 4)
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
        if tag == "li":
            self.tags.append(("/li", {}, self._cur_section))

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
    n >= min_n, d = (target - v) / scale if better is higher else (v - target) / scale, rounded to 6 decimals; candidates d > 0; the three
    largest d; ties by the KPI's config order, then the player id."""
    rep = cfg["report"]
    order = list(rep["targets"])
    cands = []
    for pid in sorted(metrics["players"]):
        block = metrics["players"][pid]
        for k, t in rep["targets"].items():
            v, n = _block_value(block.get(k))
            if (
                v is None or n < rep["min_n"] or t.get("verified") is False
            ):  # SPEC v2.23: an unverified row is never a fix
                continue
            d = (t["target"] - v) / t["scale"] if t["better"] == "higher" else (v - t["target"]) / t["scale"]
            d = round(d, 6)  # SPEC v2.20: d rounded to 6 decimals before d > 0 (a mean equal to the value is no gap)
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


def _fix_links(doc) -> list[tuple[dict, list[str]]]:
    """Each `li.fix` of `can-sua` with the hrefs of the links inside it, in order."""
    out, cur = [], None
    for t, a, s in doc.tags:
        if s != "can-sua":
            continue
        if t == "li" and "fix" in a.get("class", "").split():
            cur = (a, [])
            out.append(cur)
        elif t == "/li":
            cur = None
        elif t == "a" and cur is not None and a.get("href"):
            cur[1].append(a["href"])
    return out


def test_ac_7_1_fix_evidence_clips(run_dir, doc):
    """SPEC v2.20: a fix links its KPI's first `report.max_clips` (5) evidence moments, in the evidence's order, as
    clips/<id>.mp4#t=<s>, s = the moment's time from the clip's start (the index's t_start - padding_s, >= 0)."""
    out, _, md = run_dir
    index = json.loads((out / "clips" / "index.json").read_text(encoding="utf-8"))
    t0 = {c["rally_id"]: max(0.0, c["t_start"] - index["padding_s"]) for c in index["clips"]}
    fixes = _fix_links(doc)
    assert fixes, "no fix items"
    for a, hrefs in fixes:
        ev = md.metrics["players"][a["data-player"]]["evidence"][a["data-kpi"]][:5]
        assert ev, (a, "a fix has at least one evidence moment")
        got = []
        for h in hrefs:
            m = re.fullmatch(r"clips/(\d+)\.mp4#t=(\d+(?:\.\d+)?)", h)
            if m:
                got.append((int(m.group(1)), float(m.group(2))))
        want = [(int(e["rally_id"]), max(0.0, float(e["t"]) - t0[int(e["rally_id"])])) for e in ev]
        assert [g[0] for g in got] == [w[0] for w in want], (a["data-player"], a["data-kpi"], got, want)
        assert all(abs(g[1] - w[1]) <= 0.051 for g, w in zip(got, want, strict=True)), (got, want)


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


@pytest.mark.parametrize("width", [390, 1440])
def test_ac_7_1_values_not_hidden(run_dir, width):
    """SPEC v2.20: nothing is hidden in an inner horizontal scroll (or clipped): at 1440 px in any section, at 390 px in
    `can-sua` and the player cards (`cau-thu`), whose values and targets a coach must see without scrolling sideways."""
    pw = pytest.importorskip("playwright.sync_api")
    _, path, _ = run_dir
    js = """(ids) => { const out = [];
      for (const el of document.querySelectorAll('section *')) {
        const sec = el.closest('section'); if (!sec || (ids && !ids.includes(sec.id))) continue;
        const ox = getComputedStyle(el).overflowX;
        if (['auto', 'scroll', 'hidden', 'clip'].includes(ox) && el.scrollWidth > el.clientWidth + 1)
          out.push(sec.id + ' ' + el.tagName + '.' + el.className + ' ' + el.scrollWidth + '>' + el.clientWidth);
      } return out; }"""
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": width, "height": 900})
        page.goto(path.resolve().as_uri())
        hidden = page.evaluate(js, None if width == 1440 else ["can-sua", "cau-thu"])
        b.close()
    assert not hidden, (width, hidden[:8])


# ---------- SPEC v2.20 evidence (metrics.json) on QC's fixture ----------------------------------------------------
EVIDENCE_KPIS = (
    "K3_kitchen_arrival_s",
    "K20_set_at_contact_rate",
    "K12_unforced_error_rate",
    "K10_popup_rate",
    "K8_speedup_win_rate",
    "K1_serve_in_rate",
    "K1_serve_depth_m",
    "K1_server_back_at_return_rate",
    "K2_return_depth_m",
    "K6_transition_dwell_s",
)
DISTRIBUTIONS = ("K3_kitchen_arrival_s", "K1_serve_depth_m", "K2_return_depth_m", "K6_transition_dwell_s")


@pytest.fixture(scope="module")
def ev_metrics():
    """The fixture match with the servers moved at their returns (SPEC v2.20 server_back margin 0.5 m): A1 0.3 m inside
    his baseline at the return (t 2.0, back), A2 1.2 m inside (t 11.0, not back)."""
    mod = require("pickleball_analysis.metrics", "compute_metrics")
    from test_metrics import make_matchdata

    md = make_matchdata()
    pl = md.players
    pl.loc[(pl.player_id == "A1") & ((pl.t - 2.0).abs() <= 0.1), "y"] = 0.3
    pl.loc[(pl.player_id == "A2") & ((pl.t - 11.0).abs() <= 0.1), "y"] = 1.2
    return mod.compute_metrics(md, None)


def _ev(m, pid, k):
    block = m["players"][pid]
    assert "evidence" in block and k in block["evidence"], (pid, k, sorted(block.get("evidence", {})))
    return [(int(e["rally_id"]), round(float(e["t"]), 3)) for e in block["evidence"][k]]


def test_ac_7_1_evidence_layout(ev_metrics):
    for pid, block in ev_metrics["players"].items():
        for k in EVIDENCE_KPIS:
            for e in block["evidence"][k]:
                assert int(e["rally_id"]) in block["rally_ids"].get(k, []), (pid, k, e)


def test_ac_7_1_evidence_rates(ev_metrics):
    """Rates: the failing measurements in time order, t = the contact the KPI reads."""
    m = ev_metrics
    assert _ev(m, "A1", "K12_unforced_error_rate") == [(0, 5.0)]  # A1's dink into the net
    assert _ev(m, "A2", "K12_unforced_error_rate") == []  # A2's error_out is forced (after a drive)
    assert _ev(m, "A2", "K10_popup_rate") == [(0, 3.0)] and _ev(m, "A1", "K10_popup_rate") == []
    for p in ("A1", "A2"):
        assert _ev(m, p, "K1_serve_in_rate") == [] and _ev(m, p, "K8_speedup_win_rate") == []
        assert _ev(m, p, "K20_set_at_contact_rate") == [(0, 4.0), (1, 13.0)]  # moving at B2's dink, B1's volley
    assert _ev(m, "A1", "K1_server_back_at_return_rate") == []  # 0.3 m inside: back
    assert _ev(m, "A2", "K1_server_back_at_return_rate") == [(1, 11.0)]  # 1.2 m inside at B2's return
    k = m["players"]["A2"]["K1_server_back_at_return_rate"]
    assert (k["num"], k["den"]) == (0, 1) and (m["players"]["A1"]["K1_server_back_at_return_rate"]["num"]) == 1


def test_ac_7_1_evidence_distributions(ev_metrics):
    """Distributions: every measurement, worst first (larger is worse for these four), with its value (SPEC v2.21: K3's
    evidence is its arrivals; the never-arrived have their own list, test_ac_7_1_k3_never)."""
    m = ev_metrics
    assert _ev(m, "A1", "K1_serve_depth_m") == [(0, 1.0)] and _ev(m, "A2", "K1_serve_depth_m") == [(1, 10.0)]
    assert _ev(m, "B1", "K2_return_depth_m") == [(0, 2.0)] and _ev(m, "B2", "K2_return_depth_m") == [(1, 11.0)]
    for pid, block in m["players"].items():
        for k in DISTRIBUTIONS:
            ev, kpi = block["evidence"][k], block.get(k) or {}
            vals = [e.get("value") for e in ev]
            assert len(ev) == int(kpi.get("n") or 0), (pid, k, ev, kpi)  # v2.21: K3's never-arrived are not K3's
            known = [v for v in vals if v is not None]
            assert len(known) == len(vals) and known == sorted(known, reverse=True), (pid, k, vals)
            if known and kpi.get("mean") is not None:
                assert abs(sum(known) / len(known) - kpi["mean"]) < 1e-6, (pid, k, vals, kpi)


# ---------- SPEC v2.20 popup margin (shot_columns, API_CONTRACT) ---------------------------------------------------
def test_ac_7_1_popup_margin():
    """popup True at or over popup_height_m + popup_margin_m over the opponent's side, False under popup_height_m -
    popup_margin_m (or never over his side), null between: a line reading within the fit's error is not decided."""
    st = require("pickleball_analysis.events.shot_types", "shot_columns")
    from pickleball_analysis.config import load_config

    cfg = load_config()
    h, mg = float(cfg.shots.popup_height_m), float(cfg.shots.popup_margin_m)
    opp = {3: h + mg + 0.05, 4: h + mg - 0.05, 5: h - mg + 0.05, 6: h - mg - 0.05, 7: None}
    rows = [
        dict(
            rally_id=1,
            idx=i,
            t=float(i),
            frame=30 * i,
            team="A" if i % 2 else "B",
            shot_type="dink",
            contact_x=3.0,
            contact_z=0.4,
            speed_out=5.0,
            outcome="in_play",
        )
        for i in range(1, 9)
    ]
    shots = pd.DataFrame(rows)
    players = pd.DataFrame(columns=["frame", "player_id", "team", "y"]).astype({"frame": int, "y": float})
    fl = {30 * i: {"apex": 2.0, "opp": o} for i, o in opp.items()}
    out = st.shot_columns(shots, players, fl, cfg)
    got = {i: out.popup.iloc[i - 1] for i in opp}
    assert got == {3: True, 4: None, 5: None, 6: False, 7: False}, got
    assert out.popup_converted.iloc[3] is None and out.popup_converted.iloc[4] is None, out.popup_converted.tolist()


# ---------- AC-7.3 trends and the rolling-mean path (SPEC v2.20) ---------------------------------------------------
NAMES = {"A1": "Minh", "A2": "Lan", "B1": "Hùng", "B2": "Thu"}
K12 = "K12_unforced_error_rate"
HISTORY_K12 = (
    0.1,
    0.2,
    0.3,
)  # Minh's K12 in three earlier matches (n 10 each); the current match's is the fixture's 0.5


def _match_dir(root: Path, name: str, k12: float | None, names: bool = True) -> Path:
    mod = require("pickleball_analysis.metrics", "compute_metrics")
    from test_metrics import make_matchdata

    from pickleball_analysis.io.writers import write_match

    md = make_matchdata()
    md.metrics = mod.compute_metrics(md, None)
    if k12 is not None:
        md.metrics["players"]["A1"][K12] = {"value": k12, "num": round(10 * k12), "den": 10}
    d = root / name
    d.mkdir()
    write_match(md, d)
    if k12 is not None:  # write_match may have written metrics.json from md.metrics; make sure the history's is ours
        (d / "metrics.json").write_text(json.dumps(md.metrics), encoding="utf-8")
    if names:
        entries = [{"player_id": p, "frame": 0, "box": [0, 0, 1, 1], "name": n} for p, n in NAMES.items()]
        (d / "roster.json").write_text(json.dumps({"schema_version": "1.0", "entries": entries}), encoding="utf-8")
    (d / "clips").mkdir()
    clips = [
        {
            "rally_id": int(r.rally_id),
            "t_start": float(r.t_start),
            "t_end": float(r.t_end),
            "file": f"clips/{int(r.rally_id)}.mp4",
        }
        for r in md.rallies.itertuples()
    ]
    (d / "clips" / "index.json").write_text(
        json.dumps({"fps": 30.0, "padding_s": 1.0, "clips": clips}), encoding="utf-8"
    )
    return d


@pytest.fixture(scope="module")
def season(tmp_path_factory):
    root = tmp_path_factory.mktemp("m7_trends")
    earlier = [_match_dir(root, f"m{i + 1}", v) for i, v in enumerate(HISTORY_K12)]
    return root, earlier, _match_dir(root, "m4", None)


def test_ac_7_3_trends_files(season):
    """`write_trends(match_dirs, out_dir, config=None) -> Path` writes trends.html and trends.csv: one row per match x player
    x target KPI, matches in the order given, the player by his roster name (else his id), columns match, player,
    player_id, kpi, value, n."""
    tr = require("pickleball_analysis.report", "write_trends")
    root, earlier, cur = season
    out = root / "trends"
    path = Path(tr.write_trends([*earlier, cur], out, CONFIG))
    assert path.name == "trends.html" and path.exists() and (out / "trends.csv").exists()
    df = pd.read_csv(out / "trends.csv")
    assert {"match", "player", "player_id", "kpi", "value", "n"} <= set(df.columns), df.columns
    minh = df[(df.player == "Minh") & (df.kpi == K12)]
    assert list(minh.match) == ["m1", "m2", "m3", "m4"], minh
    assert [round(v, 6) for v in minh.value] == [*HISTORY_K12, 0.5], minh
    assert set(df.player) == set(NAMES.values()) and set(df.kpi) <= set(CONFIG["report"]["targets"]), set(df.kpi)
    html = path.read_text(encoding="utf-8")
    d = _Doc()
    d.feed(html)
    assert d.lang == "vi" and all(n in html for n in NAMES.values())
    assert not re.findall(r"""(?:src|href|data)\s*=\s*["']\s*(?:https?:|//)""", html, re.I), "offline"


def test_ac_7_3_rolling_mean_fixes(season):
    """With `history` (>= 3 earlier match dirs where the same roster name has the KPI with n >= min_n), the player's mean
    over them replaces the KPI's target in SPEC v2.19's rule (data-target the mean, data-basis="trend"); a KPI without
    such a history keeps the config's target. Minh's K12: 0.5 against his mean 0.2 -> d 3.0, the only candidate (every
    other KPI equals its history: d 0)."""
    rep = require("pickleball_analysis.report", "write_report")
    _, earlier, cur = season
    path = Path(rep.write_report(cur, CONFIG, history=earlier))
    d = _Doc()
    d.feed(path.read_text(encoding="utf-8"))
    fixes = [a for t, a, s in d.tags if s == "can-sua" and "fix" in a.get("class", "").split()]
    assert [(a["data-player"], a["data-kpi"]) for a in fixes] == [("A1", K12)], fixes
    a = fixes[0]
    assert abs(float(a["data-target"]) - 0.2) < 1e-6 and a.get("data-basis") == "trend", a
    assert abs(float(a["data-d"]) - 3.0) < 1e-6, a


def test_ac_7_3_no_names_no_history(tmp_path, season):
    """Without roster names the ids are positions, not people: no history is used and SPEC v2.19's targets stand."""
    rep = require("pickleball_analysis.report", "write_report")
    from test_metrics import make_matchdata

    _, earlier, _ = season
    cur = _match_dir(tmp_path, "anon", None, names=False)
    path = Path(rep.write_report(cur, CONFIG, history=earlier))
    d = _Doc()
    d.feed(path.read_text(encoding="utf-8"))
    got = [
        (a["data-player"], a["data-kpi"])
        for t, a, s in d.tags
        if s == "can-sua" and "fix" in a.get("class", "").split()
    ]
    md = make_matchdata()
    md.metrics = require("pickleball_analysis.metrics", "compute_metrics").compute_metrics(md, None)
    assert got == expected_fixes(md.metrics, CONFIG), got


# ---------- M7 round 4 (SPEC v2.21, DECISIONS D34): K3's never-arrived, K6's margin ---------------------------------
@pytest.fixture(scope="module")
def never_metrics():
    """The fixture match with A1 kept on his baseline through rally 1 (y -0.3 from 10 s): he never reaches the line
    after A1's third shot (12.0 s; the rally ends at 14.3 s)."""
    mod = require("pickleball_analysis.metrics", "compute_metrics")
    from test_metrics import make_matchdata

    md = make_matchdata()
    pl = md.players
    pl.loc[(pl.player_id == "A1") & (pl.t >= 10.0), "y"] = -0.3
    return mod.compute_metrics(md, None)


def test_ac_7_1_k3_never(never_metrics):
    """Answer 76 (SPEC v2.21): K3's `rally_ids` and `evidence` are its arrivals; the never-arrived rallies are in
    `rally_ids["K3_kitchen_arrival_s_never"]` and `evidence["K3_kitchen_arrival_s_never"]` (t the contact K3 times
    from, value the seconds left in the rally after it, longest first)."""
    b = never_metrics["players"]["A1"]
    k = b["K3_kitchen_arrival_s"]
    assert (k["n"], k["n_never"]) == (1, 1), k
    assert b["rally_ids"]["K3_kitchen_arrival_s"] == [0] and b["rally_ids"]["K3_kitchen_arrival_s_never"] == [1]
    assert [int(e["rally_id"]) for e in b["evidence"]["K3_kitchen_arrival_s"]] == [0]
    nv = b["evidence"]["K3_kitchen_arrival_s_never"]
    assert [(int(e["rally_id"]), round(float(e["t"]), 3)) for e in nv] == [(1, 12.0)], nv
    assert abs(float(nv[0]["value"]) - 2.3) < 0.05, nv


def test_ac_7_1_k6_margin():
    """Answer 77 (SPEC v2.21): a row counts as transition only beyond `metrics.transition_margin_m` (0.5 m) of both
    the line zone's edge (2.73 m from the net) and `zones.transition_max_m` (5.0 m): 3.23-4.50 m. A1 and A2 cross it at
    3.07 m/s in each rally: 1.27 m / 3.07 m/s = 0.41 s a rally (0.74 s without the margin)."""
    mod = require("pickleball_analysis.metrics", "compute_metrics")
    from test_metrics import make_matchdata

    md = make_matchdata()
    m = mod.compute_metrics(md, None)
    for p in ("A1", "A2"):
        k = m["players"][p]["K6_transition_dwell_s"]
        assert k["n"] == 2 and abs(k["mean"] - 1.27 / (4.6 / 1.5)) < 0.05, (p, k)


# ---------- M7 round 4 (SPEC v2.21): the coach's page ----------------------------------------------------------------
DETAIL = (
    "doi-hinh",
    "cu-danh",
    "giao-tra",
    "loi",
    "bong-bong-tang-toc",
    "ban-do-nhiet",
    "pha-bong",
    "ky-thuat",
    "chat-luong",
)


def _d(v, t):
    d = (t["target"] - v) / t["scale"] if t["better"] == "higher" else (v - t["target"]) / t["scale"]
    return round(d, 6)


def expected_strengths(metrics: dict, cfg: dict) -> list[tuple[str, str]]:
    """SPEC v2.21's "Điều đang làm tốt", QC's reference: v2.19's d over the same blocks and targets (n >= min_n);
    candidates d < 0; the three most negative; ties by the KPI's config order, then the player id."""
    rep = cfg["report"]
    order = list(rep["targets"])
    cands = []
    for pid in sorted(metrics["players"]):
        for k, t in rep["targets"].items():
            v, n = _block_value(metrics["players"][pid].get(k))
            if v is None or n < rep["min_n"] or t.get("verified") is False or t.get("strength") is False:
                continue
            d = _d(v, t)
            if d < 0:
                cands.append((d, order.index(k), pid, k))
    return [(pid, k) for _, _, pid, k in sorted(cands)[:3]]


def test_ac_7_1_strengths(run_dir, doc):
    _, _, md = run_dir
    want = expected_strengths(md.metrics, CONFIG)
    assert want, "the fixture has strengths under CONFIG"
    got = [
        (a.get("data-player"), a.get("data-kpi"))
        for t, a, s in doc.tags
        if s == "diem-manh" and "strength" in a.get("class", "").split()
    ]
    assert got == want, (got, want)


def _cards(doc) -> dict[str, dict[str, dict]]:
    """cau-thu: each `[data-player]` card's `tr[data-kpi]` rows, and whether each row holds an `svg.bullet`."""
    cards, cur, row = {}, None, None
    for t, a, s in doc.tags:
        if s != "cau-thu":
            continue
        if a.get("data-player") and "card" in a.get("class", "").split():
            cur = cards.setdefault(a["data-player"], {})
        elif t == "tr" and a.get("data-kpi") and cur is not None:
            row = cur.setdefault(a["data-kpi"], {"attrs": a, "bullet": False})
        elif t == "svg" and "bullet" in a.get("class", "").split() and row is not None:
            row["bullet"] = True
    return cards


def test_ac_7_1_cards_status_and_bullets(run_dir, doc):
    """Each player card has one `tr[data-kpi]` per target KPI with `data-status` ok (meets the target) / gap (d > 0) /
    na (no value or n < min_n), a definition (`title` on the row or its name), and an `svg.bullet` (value against
    target) on every ok / gap row."""
    _, _, md = run_dir
    rep = CONFIG["report"]
    cards = _cards(doc)
    assert sorted(cards) == sorted(md.metrics["players"]), sorted(cards)
    for pid, rows in cards.items():
        assert list(rows) == list(rep["targets"]), (pid, list(rows))
        for k, r in rows.items():
            v, n = _block_value(md.metrics["players"][pid].get(k))
            want = "na" if v is None or n < rep["min_n"] else ("gap" if _d(v, rep["targets"][k]) > 0 else "ok")
            want = "unverified" if rep["targets"][k].get("verified") is False else want  # SPEC v2.23
            assert r["attrs"].get("data-status") == want, (pid, k, r["attrs"], v, n)
            assert r["bullet"] == (want in ("ok", "gap")), (pid, k, r)
    titled = [a for t, a, s in doc.tags if s == "cau-thu" and t in ("tr", "abbr", "span", "td") and a.get("title")]
    assert len(titled) >= len(rep["targets"]), "every KPI name carries its one-line definition (title)"


def test_v2_25_every_section_visible(doc):
    """SPEC v2.25 (replaces v2.21's closed detail sections): every section is visible on load — no `<details>` without
    `open` — and "Cách chọn 3 điều này" is shown under the fixes; the page's own words carry no "bậc"."""
    closed = [(s, a) for t, a, s in doc.tags if t == "details" and "open" not in a]
    assert not closed, closed[:5]
    assert "Cách chọn 3 điều này" in doc.text_by_section.get("can-sua", ""), "the method note is shown under the fixes"
    assert "bậc" not in doc.text_by_section.get("can-sua", ""), "say the gap in the KPI's own unit, not in scale steps"


def test_ac_7_1_trust_line(doc):
    """One line says how far to trust the page: `#trust` (reliable rallies, the score an estimate) — SPEC v2.25: the
    first block of the first section, `tom-tat`, before its tables and cards."""
    tags = doc.tags
    trust = [i for i, (t, a, s) in enumerate(tags) if a.get("id") == "trust"]
    assert trust and tags[trust[0]][2] == "tom-tat", trust
    later = [
        i
        for i, (t, a, s) in enumerate(tags)
        if s == "tom-tat" and (t == "table" or "card" in a.get("class", "").split())
    ]
    assert not later or trust[0] < later[0], (trust, later[:1])


def test_v2_25_cover_first(run_dir, doc):
    """SPEC v2.25 (replaces v2.21's fixes on the first screen): the page opens on `header.cover` — the h1 "Báo cáo
    rematch Pick", `.meta` with the format and both teams' players, `nav.toc` linking every section in order — then
    `tom-tat`; on screen the cover is at most 420 px tall at 1440 px wide."""
    pw = pytest.importorskip("playwright.sync_api")
    _, path, md = run_dir
    tags = doc.tags
    first_section = next(i for i, (t, a, s) in enumerate(tags) if t == "section")
    cover = [i for i, (t, a, s) in enumerate(tags) if t == "header" and "cover" in a.get("class", "").split()]
    assert cover and cover[0] < first_section, cover
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1440, "height": 900})
        page.goto(path.resolve().as_uri())
        got = page.evaluate("""() => { const c = document.querySelector('header.cover');
            return {h1: c.querySelector('h1').textContent.replace(/\\s+/g, ' ').trim(), meta: c.querySelector('.meta').textContent,
                    toc: [...c.querySelectorAll('nav.toc a')].map(a => a.getAttribute('href')), height: c.getBoundingClientRect().height}; }""")
        b.close()
    assert got["h1"] == "Báo cáo rematch Pick", got["h1"]
    assert "đánh đôi" in got["meta"] and "Đội A" in got["meta"] and "Đội B" in got["meta"], got["meta"]
    assert got["toc"] == [f"#{sid}" for sid, _ in SECTIONS], got["toc"]
    assert got["height"] <= 420, got["height"]


CONTRAST_JS = """() => {
  const lum = c => { const v = c.map(x => { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); });
                     return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
  const rgba = s => (s.match(/[\\d.]+/g) || []).map(Number);
  const bg = el => { for (let e = el; e; e = e.parentElement) { const c = rgba(getComputedStyle(e).backgroundColor);
                      if (c.length === 3 || (c.length === 4 && c[3] > 0.5)) return c.slice(0, 3); } return [255, 255, 255]; };
  const bad = [];
  for (const el of document.querySelectorAll('body *')) {
    const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (!own || !el.getClientRects().length) continue;
    const cs = getComputedStyle(el); if (cs.visibility === 'hidden') continue;
    const fg = rgba(cs.color).slice(0, 3), b = bg(el), size = parseFloat(cs.fontSize), bold = parseInt(cs.fontWeight) >= 700;
    const L1 = lum(fg), L2 = lum(b), r = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    const need = (size >= 24 || (bold && size >= 18.66)) ? 3 : 4.5;
    if (r < need) bad.push(el.tagName + ' "' + el.textContent.trim().slice(0, 24) + '" ' + r.toFixed(2));
  }
  return bad; }"""


def test_ac_7_1_text_contrast(run_dir):
    """WCAG 2.1 AA: every visible text on the page against its background >= 4.5 : 1 (3 : 1 for large text)."""
    pw = pytest.importorskip("playwright.sync_api")
    _, path, _ = run_dir
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1440, "height": 900})
        page.goto(path.resolve().as_uri())
        page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
        bad = page.evaluate(CONTRAST_JS)
        b.close()
    assert not bad, bad[:10]


# ---------- after M7 (SPEC v2.22, DECISIONS D35/D36): the exit rule's config, the trust line's two numbers ----------
EVENT_DOUBT = {"identity_doubt", "inferred", "calibration_unlocked", "uncertain_line_call"}


def test_ac_7_1_default_targets_after_exit_rule():
    """D35 as Answer 80 (b) words it (SPEC v2.23): K20 stays a row of the default `report.targets` with
    `verified: false` (shown in the cards, labelled, never a fix or a strength) until D-OWN measures it; K12 carries
    `strength: false`."""
    from pickleball_analysis.config import load_config

    tg = load_config().report.targets
    tg = tg if isinstance(tg, dict) else dict(tg)

    def get(row, key):
        return row.get(key) if isinstance(row, dict) else getattr(row, key, None)

    assert get(tg["K20_set_at_contact_rate"], "verified") is False, tg.get("K20_set_at_contact_rate")
    assert get(tg["K12_unforced_error_rate"], "strength") is False, tg["K12_unforced_error_rate"]
    assert all(get(r, "verified") is not False for k, r in tg.items() if k != "K20_set_at_contact_rate"), list(tg)


def test_ac_7_1_unverified_row(tmp_path):
    """SPEC v2.23: a target row with `verified: false` is never a fix or a strength; each card shows it with
    data-status "unverified", no bullet, the words "chưa kiểm chứng"."""
    rep = require("pickleball_analysis.report", "write_report")
    cfg = json.loads(json.dumps(CONFIG))
    cfg["report"]["targets"]["K20_set_at_contact_rate"]["verified"] = False
    d = _match_dir(tmp_path, "unverified", None, names=False)
    doc = _Doc()
    doc.feed(Path(rep.write_report(d, cfg)).read_text(encoding="utf-8"))
    md = json.loads((d / "metrics.json").read_text(encoding="utf-8"))
    fixes = [
        (a.get("data-player"), a.get("data-kpi"))
        for t, a, s in doc.tags
        if s == "can-sua" and "fix" in a.get("class", "").split()
    ]
    assert fixes == expected_fixes(md, cfg) and all(k != "K20_set_at_contact_rate" for _, k in fixes), fixes
    for pid, rows in _cards(doc).items():
        r = rows["K20_set_at_contact_rate"]
        assert r["attrs"].get("data-status") == "unverified" and not r["bullet"], (pid, r)
    assert "chưa kiểm chứng" in doc.text_by_section.get("cau-thu", ""), "label the unverified rows"


def test_ac_7_1_strength_flag(tmp_path):
    """SPEC v2.22: a target row with `strength: false` is never a strength (the fixes are unchanged)."""
    rep = require("pickleball_analysis.report", "write_report")
    cfg = json.loads(json.dumps(CONFIG))
    cfg["report"]["targets"]["K12_unforced_error_rate"]["strength"] = False
    d = _match_dir(tmp_path, "flag", None, names=False)
    doc = _Doc()
    doc.feed(Path(rep.write_report(d, cfg)).read_text(encoding="utf-8"))
    got = [
        (a.get("data-player"), a.get("data-kpi"))
        for t, a, s in doc.tags
        if s == "diem-manh" and "strength" in a.get("class", "").split()
    ]
    assert all(k != "K12_unforced_error_rate" for _, k in got), got
    md = json.loads((d / "metrics.json").read_text(encoding="utf-8"))
    flagless = {
        "report": {
            **cfg["report"],
            "targets": {k: v for k, v in cfg["report"]["targets"].items() if k != "K12_unforced_error_rate"},
        }
    }
    assert got == expected_strengths(md, flagless), (got, expected_strengths(md, flagless))
    fixes = [
        (a.get("data-player"), a.get("data-kpi"))
        for t, a, s in doc.tags
        if s == "can-sua" and "fix" in a.get("class", "").split()
    ]
    assert fixes == expected_fixes(md, cfg), fixes


@pytest.mark.parametrize(
    "flags,want",
    [
        ({0: ["low_identity_conf"], 1: ["score_mismatch"]}, ("2", "2", "1")),
        (
            {0: ["low_identity_conf"], 1: ["inferred"]},
            ("2", "1", "0"),
        ),  # Answer 81 (b): an inferred rally is not "sure"
    ],
)
def test_ac_7_1_trust_two_numbers(tmp_path, flags, want):
    """Answer 79 (c) and 81 (b): `#trust` carries data-total, data-clear (rallies with none of identity_doubt, inferred,
    calibration_unlocked, uncertain_line_call) and data-identity (rallies with none of identity_doubt,
    low_identity_conf, inferred), and says both in words."""
    import pandas as pd

    rep = require("pickleball_analysis.report", "write_report")
    d = _match_dir(tmp_path, "trust", None, names=False)
    ra = pd.read_parquet(d / "rallies.parquet")
    ra["review_flags"] = [json.dumps(flags[int(r)]) for r in ra.rally_id]
    ra.to_parquet(d / "rallies.parquet", index=False)
    doc = _Doc()
    doc.feed(Path(rep.write_report(d, CONFIG)).read_text(encoding="utf-8"))
    tr = [a for t, a, s in doc.tags if a.get("id") == "trust"]
    assert tr, "no #trust"
    a = tr[0]
    assert (a.get("data-total"), a.get("data-clear"), a.get("data-identity")) == want, a


# ---------- SPEC v2.22: the reel ("Xem cả trận đã phân tích"), on synthetic clips -----------------------------------
def _synthetic_clip(path: Path, seconds: float) -> None:
    import shutil
    import subprocess

    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size=320x180:rate=30:duration={seconds}",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)],
        check=True,
    )  # fmt: skip


def _duration(path: Path) -> float:
    import subprocess

    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout  # fmt: skip
    return float(out.strip())


@pytest.fixture(scope="module")
def reel_dir(tmp_path_factory):
    rl = require("pickleball_analysis.report.reel", "write_reel")
    d = _match_dir(tmp_path_factory.mktemp("m7_reel"), "reel", None, names=False)
    index = json.loads((d / "clips" / "index.json").read_text(encoding="utf-8"))
    lengths = {0: 1.5, 1: 2.0}
    for c in index["clips"]:
        rid = c["rally_id"]
        c["overlay"] = f"clips/{rid}_ov.mp4"
        _synthetic_clip(d / c["file"], lengths[rid])
        _synthetic_clip(d / c["overlay"], lengths[rid])
    (d / "clips" / "index.json").write_text(json.dumps(index), encoding="utf-8")
    path = Path(rl.write_reel(d))
    return d, path, lengths


def test_v2_22_reel_file_and_chapters(reel_dir):
    d, path, lengths = reel_dir
    assert path == d / "xem_ca_tran.mp4" and path.exists()
    assert abs(_duration(path) - sum(lengths.values())) <= 0.15, _duration(path)
    ch = json.loads((d / "xem_ca_tran.json").read_text(encoding="utf-8"))["chapters"]
    assert [int(c["rally_id"]) for c in ch] == [0, 1], ch
    assert abs(float(ch[0]["t"])) <= 0.05 and abs(float(ch[1]["t"]) - lengths[0]) <= 0.1, ch


def test_v2_22_report_links_the_reel(reel_dir):
    d, _, lengths = reel_dir
    rep = require("pickleball_analysis.report", "write_report")
    doc = _Doc()
    doc.feed(Path(rep.write_report(d, CONFIG)).read_text(encoding="utf-8"))
    first = next(i for i, (t, a, s) in enumerate(doc.tags) if t == "section")
    top = [(i, a) for i, (t, a, s) in enumerate(doc.tags) if a.get("id") == "xem-ca-tran"]
    assert top and top[0][0] < first and top[0][1].get("href") == "xem_ca_tran.mp4", top
    hrefs = [a.get("href", "") for t, a, s in doc.tags if s == "pha-bong" and t == "a"]
    want = {0: 0.0, 1: lengths[0]}
    for rid, t0 in want.items():
        got = [h for h in hrefs if h.startswith("xem_ca_tran.mp4#t=")]
        assert any(abs(float(h.split("=")[1]) - t0) <= 0.1 for h in got), (rid, got)


# ---------- SPEC v2.23 (after M7, round 2; DECISIONS D37) -------------------------------------------------------------
def test_v2_23_trail_limits_in_config():
    """Answer 83 (b): the trail's joins are config, counted in processed frames: overlay.trail_max_gap_frames 3,
    overlay.trail_max_jump_px 150."""
    from pickleball_analysis.config import load_config

    ov = load_config().overlay
    gap = ov.get("trail_max_gap_frames") if isinstance(ov, dict) else getattr(ov, "trail_max_gap_frames", None)
    jump = ov.get("trail_max_jump_px") if isinstance(ov, dict) else getattr(ov, "trail_max_jump_px", None)
    assert (gap, float(jump)) == (3, 150.0), (gap, jump)


def test_v2_23_trail_counts_processed_frames():
    """Answer 83 (b): `trail_joins(ball_uv, f, fps, max_gap_frames=3, max_jump_px=150.0, stride=1)` joins two rows at
    most max_gap_frames x stride source frames and max_jump_px pixels apart: a ball read every 4th frame keeps its
    trail at stride 4, and a 4-processed-frame hole or a 151 px jump still breaks it."""
    ov = require("pickleball_analysis.report.overlay", "trail_joins")
    uv = {g: (100.0 + 10 * g, 200.0) for g in range(0, 33, 4)}  # every 4th source frame, 40 px apart
    assert (
        ov.trail_joins(uv, 32, 30.0, max_gap_frames=3, max_jump_px=150.0, stride=1) == []
    )  # stride 1: 4 frames apart is a gap
    assert (
        len(ov.trail_joins(uv, 32, 30.0, max_gap_frames=3, max_jump_px=150.0, stride=4)) == 4
    )  # stride 4: the last 0.6 s (rows 16..32) joined
    hole = {g: v for g, v in uv.items() if g != 24}  # 16 -> 20 -> 28 -> 32: 28 - 20 = 8 source = 2 processed frames
    assert len(ov.trail_joins(hole, 32, 30.0, max_gap_frames=3, max_jump_px=150.0, stride=4)) == 3
    far = {g: (100.0 + 10 * g, 200.0) for g in (0, 4, 8, 12, 28)}  # 12 -> 28: 16 source = 4 processed frames
    assert ov.trail_joins(far, 28, 30.0, max_gap_frames=3, max_jump_px=150.0, stride=4) == []
    jump = {16: (100.0, 200.0), 20: (251.0, 200.0), 24: (261.0, 200.0)}
    assert (
        len(ov.trail_joins(jump, 24, 30.0, max_gap_frames=3, max_jump_px=150.0, stride=4)) == 1
    )  # 151 px breaks, 10 px joins


@pytest.fixture(scope="module")
def player_dir(tmp_path_factory):
    """The fixture match with a playable 7 s clip per rally (synthetic, H.264) and its report."""
    rep = require("pickleball_analysis.report", "write_report")
    d = _match_dir(tmp_path_factory.mktemp("m7_player"), "player", None, names=False)
    index = json.loads((d / "clips" / "index.json").read_text(encoding="utf-8"))
    for c in index["clips"]:
        c["overlay"] = f"clips/{c['rally_id']}_ov.mp4"
        _synthetic_clip(d / c["file"], 7.0)
        _synthetic_clip(d / c["overlay"], 7.0)
    (d / "clips" / "index.json").write_text(json.dumps(index), encoding="utf-8")
    return d, Path(rep.write_report(d, CONFIG))


def test_v2_23_moments_json(player_dir):
    """SPEC v2.23: `script#moments` (application/json) holds, per fix in page order, its player, KPI and moments
    [{rally_id, clip, s}] — the same clips and offsets as the fix's links."""
    d, path = player_dir
    html = path.read_text(encoding="utf-8")
    m = re.search(r'<script[^>]*id="moments"[^>]*>(.*?)</script>', html, re.S)
    assert m and "application/json" in m.group(0)[:80], "no script#moments"
    data = json.loads(m.group(1))
    doc = _Doc()
    doc.feed(html)
    fixes = _fix_links(doc)
    assert [(f["player"], f["kpi"]) for f in data["fixes"]] == [(a["data-player"], a["data-kpi"]) for a, _ in fixes]
    for f, (_, hrefs) in zip(data["fixes"], fixes, strict=True):
        got = [f"{mo['clip']}#t={float(mo['s']):.1f}" for mo in f["moments"]]
        assert got == hrefs, (got, hrefs)
    index = {
        int(c["rally_id"]): c for c in json.loads((d / "clips" / "index.json").read_text(encoding="utf-8"))["clips"]
    }
    for f in data["fixes"]:  # SPEC v2.24 (F-v2-74): each moment names its overlay clip, null without one
        for mo in f["moments"]:
            assert "overlay" in mo and mo["overlay"] == index[int(mo["rally_id"])].get("overlay"), mo


def test_v2_23_guided_review(player_dir):
    """SPEC v2.23 "Xem lỗi": a fix's `button.review` opens `#review-player` playing its first moment from about 1.5 s
    before it — its overlay clip when the index has one (v2.24) — under a `.title` naming the fix; ArrowRight moves to
    the next moment's clip; Escape closes the player."""
    pw = pytest.importorskip("playwright.sync_api")
    _, path = player_dir
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1440, "height": 900})
        page.goto(path.resolve().as_uri())
        moments = json.loads(page.eval_on_selector("script#moments", "e => e.textContent"))
        k = next(i for i, f in enumerate(moments["fixes"]) if len(f["moments"]) >= 2)
        first, second = moments["fixes"][k]["moments"][:2]
        page.locator("#can-sua li.fix").nth(k).locator("button.review").click()
        page.wait_for_timeout(1500)
        st = page.evaluate("""() => { const v = document.querySelector('#review-player video');
            return v && {src: v.currentSrc || v.src, t: v.currentTime, open: !!document.querySelector('#review-player[open], #review-player.open')}; }""")
        assert st and st["open"] and st["src"].endswith(first.get("overlay") or first["clip"]), st  # v2.24: overlay
        assert float(first["s"]) - 1.7 <= st["t"] <= float(first["s"]) + 1.7, (st, first)
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(1200)
        st2 = page.evaluate(
            "() => { const v = document.querySelector('#review-player video'); return {src: v.currentSrc || v.src, t: v.currentTime}; }"
        )
        assert (
            st2["src"].endswith(second.get("overlay") or second["clip"])
            and float(second["s"]) - 1.7 <= st2["t"] <= float(second["s"]) + 1.7
        ), (st2, second)
        cap = page.evaluate("() => (document.querySelector('#review-player .caption') || {}).textContent || ''")
        title = page.evaluate("() => (document.querySelector('#review-player .title') || {}).textContent || ''")
        fix = page.locator("#can-sua li.fix").nth(k)
        who, what = fix.locator(".who").inner_text().split(" · ")[0].strip(), fix.locator(".what").inner_text().strip()
        assert who in title and what in title, (title, who, what)  # SPEC v2.24 (F-v2-74): the dialog names the fix
        page.locator("#review-player button.slow").click()
        rate = page.evaluate("() => document.querySelector('#review-player video').playbackRate")
        assert cap.strip() and rate == 0.5, (cap, rate)  # a caption per moment; 0.5x on demand
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)
        closed = page.evaluate("() => !document.querySelector('#review-player[open], #review-player.open')")
        b.close()
    assert closed


def test_v2_23_follow_x():
    """SPEC v2.23 share clips: `follow_x(target_u, frame_w, crop_w, max_step)` gives the 9:16 crop's left edge per
    frame. Its aim is clamp(u - crop_w / 2, 0, frame_w - crop_w); each frame the edge moves toward the aim by at most
    max_step px; a NaN target keeps the last finite one; before the first finite target the edge is at that target's
    aim; with no finite target the crop is centred."""
    sh = require("pickleball_analysis.report.share", "follow_x")
    import numpy as np

    tgt = np.r_[np.full(10, np.nan), np.full(60, 900.0), np.linspace(900, 1500, 120), np.full(20, np.nan),
                np.full(40, 1500.0), np.full(70, 100.0)]  # fmt: skip
    x = np.asarray(sh.follow_x(tgt, 1920, 608, 20.0), float)
    assert x.shape == tgt.shape and np.isfinite(x).all()
    assert np.allclose(x[:70], 900 - 304), x[:12]  # framed from the first frame, still while the target is still
    assert (x >= 0).all() and (x <= 1920 - 608).all()
    assert np.abs(np.diff(x)).max() <= 20.0 + 1e-6
    assert np.allclose(x[189:250], 1500 - 304), x[185:195]  # a 5 px/frame pan is followed; NaN holds it
    assert abs(x[250] - (1196 - 20)) < 1e-6 and abs(x[-1] - 0.0) < 1e-6  # a cut is panned at max_step, clamped at 0
    assert np.allclose(np.asarray(sh.follow_x(np.full(5, np.nan), 1920, 608, 20.0), float), (1920 - 608) / 2)


def test_v2_23_share_clips(player_dir, tmp_path):
    """SPEC v2.23: `write_share(out_dir, top=None) -> list[Path]` writes `share/<rally_id>_9x16.mp4` (H.264, 1080 x 1920)
    for the `share.top` rallies (default 5) with the most shots (ties: longer first by t_end - t_start rounded to 0.01 s, then the lower rally id), cut from
    the overlay clips, in that order, and `share/index.json` listing them in the same order."""
    import shutil
    import subprocess

    import pandas as pd

    sh = require("pickleball_analysis.report.share", "write_share")
    d = tmp_path / "run"
    shutil.copytree(player_dir[0], d)
    ra = pd.read_parquet(d / "rallies.parquet")
    assert (
        ra.n_shots.tolist() == [5, 5] and (ra.t_end - ra.t_start).round(2).nunique() == 1
    )  # a tie (4.3 s vs 4.300000000000001 s)
    assert [p.name for p in map(Path, sh.write_share(d, top=1))] == ["0_9x16.mp4"]  # a tie goes to the lower id
    ra.loc[ra.rally_id == 1, "n_shots"] = 7
    ra.to_parquet(d / "rallies.parquet", index=False)
    shutil.rmtree(d / "share")
    paths = [Path(p) for p in sh.write_share(d)]
    assert [p.name for p in paths] == ["1_9x16.mp4", "0_9x16.mp4"], paths
    for p in paths:
        info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                               "stream=codec_name,width,height", "-of", "csv=p=0", str(p)],
                              capture_output=True, text=True).stdout.strip()  # fmt: skip
        assert info == "h264,1080,1920", (p, info)
    idx = json.loads((d / "share" / "index.json").read_text(encoding="utf-8"))
    assert [int(c["rally_id"]) for c in idx["clips"]] == [1, 0], idx
    # SPEC v2.24 (Answer 85 b): drawn from the plain clip, so a run without overlay clips still shares
    ci = json.loads((d / "clips" / "index.json").read_text(encoding="utf-8"))
    for c in ci["clips"]:
        (d / c["overlay"]).unlink()
        c["overlay"] = None
    (d / "clips" / "index.json").write_text(json.dumps(ci), encoding="utf-8")
    shutil.rmtree(d / "share")
    assert [p.name for p in map(Path, sh.write_share(d))] == ["1_9x16.mp4", "0_9x16.mp4"]


# ---------- SPEC v2.24 (after M7, round 3; DECISIONS D38) -------------------------------------------------------------
def test_v2_24_fix_without_evidence(tmp_path):
    """Answer 84 (b): a fix whose KPI has no evidence moments (K21, a coach's target) links each of its first
    `max_clips` rallies' clips at the rally's start — t_start minus the clip's start, one decimal — and its moments are
    those links."""
    rep = require("pickleball_analysis.report", "write_report")
    d = _match_dir(tmp_path, "noev", None, names=False)
    cfg = {
        "report": {"min_n": 1, "targets": {"K21_center_recovery_m": {"target": 0.0, "better": "lower", "scale": 0.1}}}
    }
    html = Path(rep.write_report(d, cfg)).read_text(encoding="utf-8")
    doc = _Doc()
    doc.feed(html)
    fixes = _fix_links(doc)
    md = json.loads((d / "metrics.json").read_text(encoding="utf-8"))
    index = {
        int(c["rally_id"]): c for c in json.loads((d / "clips" / "index.json").read_text(encoding="utf-8"))["clips"]
    }
    assert fixes and all(a["data-kpi"] == "K21_center_recovery_m" for a, _ in fixes)
    for a, hrefs in fixes:
        rids = sorted(md["players"][a["data-player"]]["rally_ids"]["K21_center_recovery_m"])[:5]
        want = []
        for r in rids:
            c = index[r]
            start = c.get("clip_start", max(0.0, float(c["t_start"]) - 1.0))
            want.append(f"{c['file']}#t={float(c['t_start']) - start:.1f}")
        assert hrefs == want, (a["data-player"], hrefs, want)
    m = re.search(r'<script[^>]*id="moments"[^>]*>(.*?)</script>', html, re.S)
    for f, (_, hrefs) in zip(json.loads(m.group(1))["fixes"], fixes, strict=True):
        assert [f"{mo['clip']}#t={float(mo['s']):.1f}" for mo in f["moments"]] == hrefs


# ---------- SPEC v2.25 (after M7, round 4; DECISIONS D39): the owner's design -------------------------------------------
TOKENS_JS = """async () => {
  await document.fonts.ready;
  const st = (sel, prop) => { const e = document.querySelector(sel); return e ? getComputedStyle(e)[prop] : null; };
  return {
    font: getComputedStyle(document.body).fontFamily,
    loaded: ['400 16px "Open Sans"', '600 16px "Open Sans"', '700 16px "Open Sans"', '800 48px "Open Sans"']
      .map(f => document.fonts.check(f, 'Đội ạ')),
    faces: [...document.fonts].filter(f => /open sans/i.test(f.family) && f.status === 'loaded').map(f => f.weight),
    body: getComputedStyle(document.body).color, bg: getComputedStyle(document.body).backgroundColor,
    h2: st('section h2', 'color'), fixTop: st('#can-sua li.fix', 'borderTopColor'),
    strengthTop: st('#diem-manh .strength', 'borderTopColor'), teamA: st('.a', 'color'), teamB: st('.b', 'color'),
    miss: st('.gaptext', 'color'),
  };
}"""


def test_v2_25_tokens_and_font_offline(run_dir):
    """SPEC v2.25: Open Sans 400 / 600 / 700 / 800 embedded in the page (no request leaves the file, yet every weight
    loads, with the Vietnamese letters), and the prototype's colours: text #172747 on #fbfdff, section titles #1b3cbc,
    fix cards topped #3d67eb, strengths #008001, team A #2346d8, team B's text #006d8c, misses #b42318."""
    pw = pytest.importorskip("playwright.sync_api")
    _, path, _ = run_dir
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1440, "height": 900})
        outside = []
        page.route(
            "**/*",
            lambda r: (
                (outside.append(r.request.url), r.abort())
                if not r.request.url.startswith(("file:", "data:"))
                else r.continue_()
            ),
        )
        page.goto(path.resolve().as_uri())
        got = page.evaluate(TOKENS_JS)
        b.close()
    assert not outside, outside[:3]
    assert got["font"].strip().strip("'\"").lower().startswith("open sans"), got["font"]
    assert all(got["loaded"]) and {"400", "600", "700", "800"} <= set(got["faces"]), (got["loaded"], got["faces"])
    want = {"body": "rgb(23, 39, 71)", "bg": "rgb(251, 253, 255)", "h2": "rgb(27, 60, 188)", "fixTop": "rgb(61, 103, 235)",
            "strengthTop": "rgb(0, 128, 1)", "teamA": "rgb(35, 70, 216)", "teamB": "rgb(0, 109, 140)", "miss": "rgb(180, 35, 24)"}  # fmt: skip
    assert {k: got[k] for k in want} == want, {k: got[k] for k in want}


def test_v2_25_rally_strip(run_dir, doc):
    """SPEC v2.25 "Diễn biến": `.strip` in `tom-tat`, one cell per rally in time order, `data-winner` the rally's
    winning team (A / B) or none, titled "Pha N" with the rally's number as the page shows it."""
    _, _, md = run_dir
    ra = md.rallies.sort_values("t_start")
    cells, inside = [], False
    for _t, a, s in doc.tags:
        if s == "tom-tat" and "strip" in a.get("class", "").split():
            inside = True
        elif inside and s == "tom-tat" and "data-winner" in a:
            cells.append(a)
    want = [w if w in ("A", "B") else "none" for w in ra.winner_team]
    assert [c["data-winner"] for c in cells] == want, ([c["data-winner"] for c in cells], want)
    assert all(re.fullmatch(r"Pha \d+", c.get("title", "")) for c in cells), [c.get("title") for c in cells]


def test_v2_25_print_pages(run_dir, tmp_path):
    """SPEC v2.25 print: Chromium's PDF of the page has 960 x 540 pt pages, the cover first; every later page carries the
    running header "Báo cáo rematch Pick" and its two-digit number; each section starts a page (its title among the
    first lines under the header)."""
    pw = pytest.importorskip("playwright.sync_api")
    pypdf = pytest.importorskip("pypdf")
    _, path, _ = run_dir
    out = tmp_path / "report.pdf"
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        page.goto(path.resolve().as_uri())
        page.emulate_media(media="print")
        page.pdf(path=str(out), prefer_css_page_size=True, print_background=True)
        b.close()
    pages = pypdf.PdfReader(str(out)).pages
    assert len(pages) >= len(SECTIONS) + 1, len(pages)
    for i, pg in enumerate(pages):
        assert (round(float(pg.mediabox.width)), round(float(pg.mediabox.height))) == (960, 540), (i, pg.mediabox)
    import unicodedata

    def bare(x: str) -> str:  # pypdf splits Vietnamese letters with spaces: compare without any whitespace
        return re.sub(r"\s+", "", unicodedata.normalize("NFC", x))

    lines = [[bare(ln) for ln in pg.extract_text().splitlines() if ln.strip()] for pg in pages]
    head = bare("Báo cáo rematch Pick")
    assert head in "".join(lines[0]), lines[0][:3]
    for i, ls in enumerate(lines[1:], start=2):
        top = "\n".join(ls[:2])  # the running header: the brand and the page's two-digit number
        assert head in top and re.search(rf"(?<!\d){i:02d}(?!\d)", top.replace(head, " ")), (i, ls[:2])
    shares = {"diem-manh": "can-sua"}  # SPEC v2.26 (Answer 97): the strengths print under the fixes, on the fixes' page
    titles = dict(SECTIONS)

    def starts(ls, title):
        return any(re.sub(r"^\W+", "", ln).startswith(bare(title)) for ln in ls[:5])

    for sid, title in SECTIONS:
        if sid in shares:  # its title on the page its host starts, after the host's title in reading order
            host = bare(titles[shares[sid]])
            assert any(
                starts(ls, titles[shares[sid]]) and bare(title) in "".join(ls).split(host, 1)[-1] for ls in lines[1:]
            ), title
            continue
        assert any(starts(ls, title) for ls in lines[1:]), title


# ---------- SPEC v2.26 (after M7, round 5; DECISIONS D40): the print as the prototype ---------------------------------
PROTO_PT = {"cover_title": 66.0, "cover_subtitle": 18.8, "section_title": 24.0, "running_header": 8.2, "table": 9.4}


def _pdf_pages(pdf_path):
    """Per page: its lines (whitespace removed, NFC) and its text spans with their printed size in pt (pypdf)."""
    import math
    import unicodedata

    pypdf = pytest.importorskip("pypdf")
    pages = []
    for pg in pypdf.PdfReader(str(pdf_path)).pages:
        spans = []

        def visit(text, cm, tm, _fd, fs, spans=spans):
            if text.strip():
                spans.append((text, round(fs * math.hypot(tm[0], tm[1]) * math.hypot(cm[0], cm[1]), 1)))

        raw = pg.extract_text(visitor_text=visit)
        lines = [re.sub(r"\s+", "", unicodedata.normalize("NFC", ln)) for ln in raw.splitlines() if ln.strip()]
        pages.append((lines, spans))
    return pages


def check_print_like_prototype(pdf_path):
    """SPEC v2.26's print rules on one PDF; returns the list of failures (empty when it prints as the prototype)."""
    from collections import Counter

    bad, pages = [], _pdf_pages(pdf_path)
    sizes1 = sorted({s for _, s in pages[0][1]}, reverse=True)
    if abs(sizes1[0] - PROTO_PT["cover_title"]) > 0.6:
        bad.append(f"cover title {sizes1[0]} pt")
    if not any(abs(s - PROTO_PT["cover_subtitle"]) <= 0.5 for s in sizes1[1:3]):
        bad.append(f"cover subtitle {sizes1[1:3]} pt")
    titles = [re.sub(r"\s+", "", t) for _, t in SECTIONS] + ["Cáchđo", "Khunghìnhkỹthuật"]
    for i, (lines, spans) in enumerate(pages[1:], start=2):
        head = [s for t, s in spans if "rematch" in t]
        if not head or abs(head[0] - PROTO_PT["running_header"]) > 0.3:
            bad.append(f"page {i}: running header {head[:1]} pt")
        if not any(any(re.sub(r"^\W+", "", ln).startswith(t) for t in titles) for ln in lines[:5]):
            bad.append(f"page {i}: no section title on top ({lines[:3]})")
        if max(s for _, s in spans) < PROTO_PT["section_title"] - 0.5 or max(s for _, s in spans) > 26:
            bad.append(f"page {i}: largest type {max(s for _, s in spans)} pt, the section title is 24")
    find = lambda title: [i for i, (ls, _) in enumerate(pages) if any(ln.startswith(title) for ln in ls[:5])]  # noqa: E731
    fixes = find("3điềucầnsửa")
    if not fixes or not any(ln.startswith("Điềuđanglàmtốt") for ln in pages[fixes[0]][0]):
        bad.append("the strengths are not on the fixes' page")
    cards = find("Thẻcầuthủ")
    if not cards or not {"A1", "A2", "B1", "B2"} <= {ln[:2] for ln in pages[cards[0]][0] if len(ln) <= 30}:
        bad.append("the four player cards are not on one page")
    rallies = find("Danhsáchphabóng")
    if rallies:
        common = Counter(s for _, s in pages[rallies[0]][1]).most_common(1)[0][0]
        if abs(common - PROTO_PT["table"]) > 0.3:
            bad.append(f"rally table {common} pt")
    return bad


def test_v2_26_print_like_prototype(tmp_path):
    """SPEC v2.26 (F-v2-76): printed with the default targets, the report has the prototype's type — cover title 66 pt,
    subtitle 18.8, section titles 24, running header 8.2, tables 9.4 — the strengths on the fixes' page, the four
    player cards on one page, and every page under the cover opening with its section's title (repeated on a continued
    page). QC checked this function against the prototype's own PDF first: it passes there."""
    pw = pytest.importorskip("playwright.sync_api")
    rep = require("pickleball_analysis.report", "write_report")
    d = _match_dir(tmp_path, "print", None, names=False)
    path = Path(rep.write_report(d))
    out = tmp_path / "report.pdf"
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        page.goto(path.resolve().as_uri())
        page.emulate_media(media="print")
        page.pdf(path=str(out), prefer_css_page_size=True, print_background=True)
        b.close()
    bad = check_print_like_prototype(out)
    assert not bad, bad
