"""Trends (AC-7.3, SPEC 5.10 v2.20, API_CONTRACT `write_trends`) and the rolling-mean path of "3 điều cần sửa"
(`write_report(..., history)`) on small hand-made match dirs: the cases QC's test_m7 does not reach (the roster's
fallback, too short a history, too few measurements, two dirs with one name, the CLI)."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from pickleball_analysis.io.writers import write_json, write_table
from pickleball_analysis.report import write_report, write_trends
from pickleball_analysis.report.trends import history_targets, roster_names

K12, K10 = "K12_unforced_error_rate", "K10_popup_rate"
TARGETS = {K12: {"target": 0.2, "better": "lower", "scale": 0.1}, K10: {"target": 0.1, "better": "lower", "scale": 0.1}}
CONFIG = {"report": {"min_n": 5, "targets": TARGETS}}


def rate(value, den):
    return {"value": value, "num": None if value is None else round(value * den), "den": den}


def match(root: Path, name: str, k12: dict, names: dict | None = None, proposal: dict | None = None) -> Path:
    """A match dir: metrics.json with K12 per player (K10 0.5 of 10 for everyone), a rallies table, rosters."""
    d = root / name
    d.mkdir(parents=True)
    players = {pid: {K12: rate(v, n), K10: rate(0.5, 10)} for pid, (v, n) in k12.items()}
    write_json({"meta": {"video": "m.mp4", "mode": "doubles"}, "players": players, "teams": {},
                "match": {"n_rallies": {"count": 0}}, "score": {}}, d / "metrics.json")  # fmt: skip
    write_table(pd.DataFrame(columns=["rally_id", "t_start", "t_end"]), "rallies", d)
    for file, who in (("roster.json", names), ("roster_proposal.json", proposal)):
        if who is not None:
            entries = [{"player_id": p, "frame": 0, "box": [0, 0, 1, 1], "name": n} for p, n in who.items()]
            write_json({"schema_version": "1.0", "entries": entries}, d / file)
    return d


def fixes_of(path: Path) -> list[dict]:
    can = path.read_text(encoding="utf-8").split('<section id="can-sua">')[1].split("</section>")[0]
    return [dict(re.findall(r'data-([a-z]+)="([^"]*)"', a)) for a in re.findall(r'<li class="fix"([^>]*)>', can)]


def test_names_come_from_the_roster_else_the_proposal_and_a_null_name_is_none(tmp_path):
    d = match(tmp_path, "a", {"A1": (0.3, 10)}, names={"A1": " Minh ", "A2": None}, proposal={"A1": "Other"})
    assert roster_names(d) == {"A1": "Minh"}  # roster.json first; a null or blank name is no name
    d = match(tmp_path, "b", {"A1": (0.3, 10)}, proposal={"B2": "Thu", "A1": ""})
    assert roster_names(d) == {"B2": "Thu"} and roster_names(match(tmp_path, "c", {"A1": (0.3, 10)})) == {}


def test_the_csv_has_one_row_per_match_player_and_kpi_in_the_order_given(tmp_path):
    late = match(tmp_path, "z-late", {"A1": (0.4, 10), "B1": (None, 0)}, names={"A1": "Minh"})
    early = match(tmp_path, "a-early", {"A1": (0.3, 8)}, names={"A1": "Minh"})
    path = write_trends([late, early], tmp_path / "out", CONFIG)
    with (tmp_path / "out" / "trends.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert list(rows[0]) == ["match", "player", "player_id", "kpi", "value", "n", "note"]
    assert {r["note"] for r in rows} == {""}
    assert [(r["match"], r["player"], r["kpi"], r["value"], r["n"]) for r in rows] == [
        ("z-late", "Minh", K12, "0.4", "10"), ("z-late", "Minh", K10, "0.5", "10"),
        ("z-late", "B1", K12, "", "0"), ("z-late", "B1", K10, "0.5", "10"),
        ("a-early", "Minh", K12, "0.3", "8"), ("a-early", "Minh", K10, "0.5", "10")]  # fmt: skip
    html = path.read_text(encoding="utf-8")
    assert '<html lang="vi">' in html and html.index("z-late") < html.index("a-early")
    assert "B1 <small>(chưa có tên)</small>" in html and html.index("Minh") < html.index("B1 <small>")  # named first
    offline = r"""(?:src|href)\s*=\s*["']\s*(?:https?:|//)|url\(\s*["']?\s*(?:https?:|//)|@import|<script"""
    assert not re.search(offline, html, re.I) and "font/woff2;base64," in html  # report.css and its fonts (v2.25)


def test_two_dirs_with_one_name_keep_their_own_columns(tmp_path):
    a = match(tmp_path / "x", "run", {"A1": (0.1, 10)})
    b = match(tmp_path / "y", "run", {"A1": (0.9, 10)})
    html = write_trends([a, b], tmp_path / "out", CONFIG).read_text(encoding="utf-8")
    assert "10 %" in html and "90 %" in html  # both matches shown, neither overwritten


def test_history_targets_reads_the_same_name_under_any_id_with_n_at_least_min_n(tmp_path):
    hist = [match(tmp_path, "h1", {"B2": (0.1, 10)}, names={"B2": "Minh"}),  # another id, the same name
            match(tmp_path, "h2", {"A1": (0.2, 10)}, names={"A1": "Minh"}),
            match(tmp_path, "h3", {"A1": (0.6, 4)}, names={"A1": "Minh"}),  # n 4 < min_n 5: not counted
            match(tmp_path, "h4", {"A1": (0.3, 10)}, names={"A1": "Minh"})]  # fmt: skip
    got = history_targets({"A1": "Minh"}, TARGETS, hist, 5)
    assert got[("A1", K12)] == pytest.approx(0.2) and got[("A1", K10)] == pytest.approx(0.5)  # K10: all four, n 10
    short = history_targets({"A1": "Minh"}, TARGETS, hist[1:], 5)
    assert ("A1", K12) not in short and ("A1", K10) in short  # K12: two matches with n >= 5 left, no trend
    assert history_targets({"A2": "Lan"}, TARGETS, hist, 5) == {}  # nobody of that name before


def test_a_match_with_exactly_min_n_counts_and_the_mean_does_not_depend_on_the_order(tmp_path):
    hist = [match(tmp_path, f"h{i}", {"A1": (v, 5)}, names={"A1": "Minh"}) for i, v in enumerate((0.1, 0.2, 0.3))]
    got = history_targets({"A1": "Minh"}, TARGETS, hist, 5)  # n 5 = min_n: each counts
    assert got[("A1", K12)] == history_targets({"A1": "Minh"}, TARGETS, hist[::-1], 5)[("A1", K12)]  # bit for bit
    assert got[("A1", K12)] == pytest.approx(0.2)


def test_the_history_never_counts_the_current_match_or_one_match_twice(tmp_path):
    """SPEC v2.20: earlier matches (a shell glob over a season lists the current one too)."""
    h1, h2 = (match(tmp_path, f"h{i}", {"A1": (v, 10)}, names={"A1": "Minh"}) for i, v in enumerate((0.1, 0.2)))
    cur = match(tmp_path, "now", {"A1": (0.5, 10)}, names={"A1": "Minh"})
    assert history_targets({"A1": "Minh"}, TARGETS, [h1, h2, cur], 5, current=cur) == {}  # two earlier: no trend
    assert history_targets({"A1": "Minh"}, TARGETS, [h1, h1, h1], 5) == {}  # one match, three times
    [fix] = [f for f in fixes_of(write_report(cur, CONFIG, history=[h1, h2, tmp_path / "now"])) if f["kpi"] == K12]
    assert fix["basis"] == "config" and float(fix["d"]) == 3.0  # against the config's 0.2, not a mean with itself


def test_a_bom_and_either_unicode_form_of_a_name_read_alike_and_a_shared_name_is_nobodys(tmp_path):
    composed, decomposed = "Hùng", "Hùng"  # Unikey's precomposed and combining forms
    d = match(tmp_path, "bom", {"A1": (0.3, 10)})
    entries = [{"player_id": "A1", "frame": 0, "box": [0, 0, 1, 1], "name": decomposed}]
    (d / "roster.json").write_text(json.dumps({"entries": entries}), encoding="utf-8-sig")  # Notepad's BOM
    assert roster_names(d) == {"A1": composed}
    twice = match(tmp_path, "typo", {"A1": (0.3, 10)}, names={"A1": "Minh", "B2": "Minh", "B1": "Thu"})
    assert roster_names(twice) == {"B1": "Thu"}  # "Minh" on two ids: neither is Minh in this match
    blank = match(tmp_path, "blank", {"A1": (0.3, 10)}, names={"A1": None}, proposal={"A1": "Minh"})
    assert roster_names(blank) == {}  # roster.json is the dir's roster even without names (SPEC: else the proposal)


def test_the_card_shows_the_mean_a_fix_is_measured_against_and_names_escape_once(tmp_path):
    hist = [match(tmp_path, f"h{i}", {"A1": (v, 10)}, names={"A1": "Minh"}) for i, v in enumerate((0.1, 0.2, 0.3))]
    hist.append(match(tmp_path, "h3", {"A1": (0.9, 4)}, names={"A1": "Minh"}))  # too few: not in the mean
    cur = match(tmp_path, "now", {"A1": (0.5, 10)}, names={"A1": "Minh"})
    page = write_report(cur, CONFIG, history=hist).read_text(encoding="utf-8")
    card = page.split('<section id="cau-thu">')[1].split("</section>")[0]
    assert "≤ 20 % TB<small>" in card  # K12: his mean of 0.1, 0.2, 0.3 (h3's n 4 left out)
    k10 = [f for f in fixes_of(cur / "report.html") if f["kpi"] == K10]
    assert not k10 and "≤ 50 % TB<small>" in card and "«TB»: trung bình" in card  # K10 equals his mean: no item
    html = write_trends([match(tmp_path, "Minh & Lan", {"A1": (0.1, 10)})], tmp_path / "o", CONFIG).read_text("utf-8")
    assert "<th>Minh &amp; Lan</th>" in html and "&amp;amp;" not in html


def test_write_report_uses_the_mean_only_for_named_players_with_a_history(tmp_path):
    hist = [match(tmp_path, f"h{i}", {"A1": (v, 10), "A2": (v, 10)}, names={"A1": "Minh"})
            for i, v in enumerate((0.1, 0.2, 0.3))]  # fmt: skip
    cur = match(tmp_path, "now", {"A1": (0.5, 10), "A2": (0.5, 10)}, names={"A1": "Minh"})
    got = {(f["player"], f["kpi"]): f for f in fixes_of(write_report(cur, CONFIG, history=hist))}
    minh, a2 = got[("A1", K12)], got[("A2", K12)]
    assert minh["basis"] == "trend" and float(minh["target"]) == pytest.approx(0.2) and float(minh["d"]) == 3.0
    assert a2["basis"] == "config" and float(a2["target"]) == 0.2  # A2 has no name: positions have no history
    assert ("A1", K10) not in got and ("A2", K10) in got  # Minh's K10 equals his mean: no gap; A2 against 0.1
    assert "trung bình của Minh" in write_report(cur, CONFIG, history=hist).read_text(encoding="utf-8")
    plain = {(f["player"], f["kpi"]): f["basis"] for f in fixes_of(write_report(cur, CONFIG))}
    assert set(plain.values()) == {"config"}  # no history given: SPEC v2.19's targets


def test_pba_trends_and_pba_report_history(tmp_path):
    from pickleball_analysis.cli import main

    hist = [match(tmp_path, f"h{i}", {"A1": (v, 10)}, names={"A1": "Minh"}) for i, v in enumerate((0.1, 0.2, 0.3))]
    cur = match(tmp_path, "now", {"A1": (0.5, 10)}, names={"A1": "Minh"})
    cfg = tmp_path / "cfg.yaml"
    cfg.write_text("report:\n  min_n: 5\n  targets:\n    K12_unforced_error_rate: {target: 0.2, better: lower, "
                   "scale: 0.1}\n", encoding="utf-8")  # fmt: skip
    assert main(["trends", *map(str, [*hist, cur]), "--out", str(tmp_path / "tr"), "--config", str(cfg)]) == 0
    assert (tmp_path / "tr" / "trends.html").exists() and len(pd.read_csv(tmp_path / "tr" / "trends.csv")) == 4
    assert main(["report", str(cur), "--config", str(cfg), "--history", *map(str, hist)]) == 0
    [fix] = fixes_of(cur / "report.html")
    assert fix["basis"] == "trend" and float(fix["target"]) == pytest.approx(0.2)
    assert main(["trends", str(tmp_path / "missing"), "--out", str(tmp_path / "tr2")]) != 0  # a clear refusal
    assert json.loads((cur / "metrics.json").read_text(encoding="utf-8"))["players"]["A1"][K12]["value"] == 0.5


def test_the_line_leaves_out_values_under_min_n_drawn_hollow_and_draws_the_target_dashed(tmp_path):
    """SPEC v2.21's trends page: n < min_n hollow and not on the line; the target a dashed line on the same scale."""
    from pickleball_analysis.report.trends import spark

    dirs = [match(tmp_path, f"m{i}", {"A1": (v, n)}, names={"A1": "Minh"})
            for i, (v, n) in enumerate(((0.3, 10), (0.6, 2), (0.4, 10), (0.2, 10)))]  # fmt: skip
    html = write_trends(dirs, tmp_path / "out", CONFIG).read_text(encoding="utf-8")
    k12 = re.search(r"tỉ lệ lỗi tự mắc.*?</svg>", html, re.S).group(0)
    assert k12.count('class="full"') == 3 and k12.count('class="hollow"') == 1 and 'class="aim"' in k12
    points = re.search(r'<polyline points="([^"]+)"', k12).group(1).split()
    assert [p.split(",")[0] for p in points] == ["0.0", "66.7", "100.0"]  # the second match (n 2) is not on the line
    one = spark([{"value": 0.5, "n": 1}], 5, 0.2)  # one hollow point: no line, the target still drawn
    assert "polyline" not in one and 'class="hollow"' in one and 'y1="18.0"' in one  # the target at the bottom
    assert spark([None, {"value": None, "n": 0}], 5, 0.2) == ""


def test_an_unverified_target_stays_in_the_trends_labelled(tmp_path):
    """SPEC v2.23 (Answer 80 b): a `verified: false` row is kept in trends.csv (its `note`) and trends.html, labelled
    «chưa kiểm chứng»; the other rows carry no note."""
    d = match(tmp_path, "m1", {"A1": (0.3, 10)}, names={"A1": "Minh"})
    cfg = {"report": {"min_n": 5, "targets": {**TARGETS, K10: {**TARGETS[K10], "verified": False}}}}
    html = write_trends([d], tmp_path / "out", cfg).read_text(encoding="utf-8")
    with (tmp_path / "out" / "trends.csv").open(encoding="utf-8") as fh:
        notes = {r["kpi"]: r["note"] for r in csv.DictReader(fh)}
    assert notes == {K12: "", K10: "chưa kiểm chứng"}
    assert "tỉ lệ bóng bổng <small>(chưa kiểm chứng)</small>" in html and html.count("chưa kiểm chứng") == 1
