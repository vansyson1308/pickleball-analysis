"""The report (SPEC 5.10 v2.19, AC-7.1, API_CONTRACT write_report) on small hand-made runs: the "3 điều cần sửa" rule's
edges (QC's own reference and fixture are tests/acceptance/test_m7.py), the config, the clip links, the score's label,
the technique keyframes and the CLI."""

from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd

from pickleball_analysis.config import load_config
from pickleball_analysis.io.writers import write_json, write_table
from pickleball_analysis.report import html as H
from pickleball_analysis.report import render_report, write_report
from pickleball_analysis.report.sections import fixes

# SPEC v2.25: the summary first, then the prototype's pages in order
SECTION_IDS = ["tom-tat", "can-sua", "diem-manh", "cau-thu", "doi-hinh", "cu-danh", "giao-tra", "loi",
               "bong-bong-tang-toc", "ban-do-nhiet", "pha-bong", "ky-thuat", "chat-luong"]  # fmt: skip
OFFLINE = r"""(?:src|href)\s*=\s*["']\s*(?:https?:|//)|url\(\s*["']?\s*(?:https?:|//)|@import|<script[^>]+src"""
TARGETS = {
    "K20_set_at_contact_rate": {"target": 0.8, "better": "higher", "scale": 0.2},
    "K10_popup_rate": {"target": 0.1, "better": "lower", "scale": 0.1},
}


def rate(value, den):
    return {"value": value, "num": None if value is None else round(value * den), "den": den}


def metrics(players: dict) -> dict:
    return {"meta": {"video": "C:/somewhere/match.mp4", "duration_s": 75.0, "mode": "doubles"}, "players": players,
            "teams": {}, "match": {"n_rallies": {"count": 2}}, "score": {"final": [1, 0], "games": [], "progression": []}}  # fmt: skip


def rallies() -> list[dict]:
    return [
        dict(rally_id=1, t_start=1.0, t_end=4.0, server_id="A1", receiver_id="B1", n_shots=3, winner_team="A",
             end_reason="net", score_before="0-0-2", score_after="1-0-2", parity_ok=True,
             identity_conf=json.dumps({"A1": 0.9, "B1": 0.4}), review_flags='["low_identity_conf"]', clip_path=None),
        dict(rally_id=2, t_start=6.0, t_end=9.0, server_id=None, receiver_id=None, n_shots=None, winner_team=None,
             end_reason="unknown", score_before="1-0-2", score_after=None, parity_ok=None, identity_conf="{}",
             review_flags="[]", clip_path=None),
    ]  # fmt: skip


def test_the_rule_ranks_by_deviation_then_config_order_then_player_and_needs_min_n():
    players = {
        "B1": {"K20_set_at_contact_rate": rate(0.4, 10), "K10_popup_rate": rate(0.3, 10)},  # d 2.0 and 2.0
        "A1": {"K20_set_at_contact_rate": rate(0.4, 10), "K10_popup_rate": rate(0.9, 3)},  # d 2.0; n 3 < min_n
        "A2": {"K20_set_at_contact_rate": rate(None, 0), "K10_popup_rate": rate(0.05, 20)},  # no value; d < 0
    }
    got = [(p, k) for _, p, k, *_ in fixes(players, TARGETS, 5)]
    assert got == [("A1", "K20_set_at_contact_rate"), ("B1", "K20_set_at_contact_rate"), ("B1", "K10_popup_rate")]
    assert fixes(players, TARGETS, 11) == []
    dist = {"A1": {"K3_kitchen_arrival_s": {"mean": 3.0, "median": 2.0, "n": 6}}}  # a distribution: mean and n
    assert fixes(dist, {"K3_kitchen_arrival_s": {"target": 2.0, "better": "lower", "scale": 1.0}}, 5)[0][0] == 1.0
    # SPEC v2.20: d rounded to 6 decimals before d > 0, so a value equal to its target in decimal is no gap
    level = {"A1": {"K10_popup_rate": {"value": 0.1 + 0.2, "num": 3, "den": 10}}}  # 0.30000000000000004
    assert fixes(level, {"K10_popup_rate": {"target": 0.3, "better": "lower", "scale": 0.1}}, 5) == []


def test_fewer_than_three_items_say_why_and_link_their_moments():
    """SPEC v2.20: an item links its KPI's evidence moments in their order, each at the moment of its rally's clip."""
    moments = [{"rally_id": 2, "t": 7.25}, {"rally_id": 1, "t": 2.5}]  # the evidence's order, not the rallies'
    players = {"A1": {"K20_set_at_contact_rate": rate(0.4, 10), "rally_ids": {"K20_set_at_contact_rate": [1, 2]},
                      "evidence": {"K20_set_at_contact_rate": moments}}}  # fmt: skip
    clips = {1: {"t_start": 1.0, "t_end": 4.0, "file": "clips/1.mp4", "overlay": None}}
    page = render_report(metrics(players), rallies(), clips, config={"report": {"targets": TARGETS, "min_n": 5}})
    can = page.split('<section id="can-sua">')[1].split("</section>")[0]
    assert can.count('class="fix"') == 1 and 'data-value="0.4"' in can and 'data-n="10"' in can
    assert can.index("pha 2 · 0:07") < can.index('<a href="clips/1.mp4#t=2.5">pha 1 · 0:02</a>')  # clip from 0.0
    assert 'href="clips/2.mp4' not in can and "(2 lần)" in can  # no clip: named, not linked
    assert "Chỉ 1 chỉ số" in can
    none = render_report(metrics(players), rallies(), clips, config={"report": {"targets": {}}})
    assert "Chưa có mục tiêu" in none and 'class="fix"' not in none


def test_an_item_whose_kpi_has_no_evidence_links_its_rallies():
    """A coach's target outside SPEC v2.20's ten, or a metrics.json from before it: the KPI's sorted rally ids, each
    linked at the rally's start (SPEC v2.24, Answer 84 b: t_start minus the clip's start)."""
    players = {"A1": {"K20_set_at_contact_rate": rate(0.4, 10), "rally_ids": {"K20_set_at_contact_rate": [2, 1]}}}
    clips = {1: {"t_start": 1.0, "t_end": 4.0, "file": "clips/1.mp4", "overlay": None}}
    page = render_report(metrics(players), rallies(), clips, config={"report": {"targets": TARGETS, "min_n": 5}})
    can = page.split('<section id="can-sua">')[1].split("</section>")[0]
    assert 'Video: pha <a href="clips/1.mp4#t=1.0">1</a>, 2.' in can  # the clip starts 0.0, the rally at 1.0 s


def test_a_moment_links_from_its_clips_own_start_and_a_distribution_shows_its_value(tmp_path):
    entry = {"rally_id": 1, "t_start": 1.0, "t_end": 4.0, "file": "clips/1.mp4", "overlay": "clips/1_ov.mp4"}
    write_json({"padding_s": 0.5, "clips": [entry]}, tmp_path / "clips" / "index.json")  # the index's own padding
    write_table(pd.DataFrame(rallies()), "rallies", tmp_path)
    k3 = {"mean": 3.0, "median": 3.0, "n": 12, "n_never": 1}
    ev = [{"rally_id": 1, "t": 1.2, "value": 4.6}, {"rally_id": 1, "t": 3.0, "value": 4.25}]
    write_json(metrics({"A1": {"K3_kitchen_arrival_s": k3, "evidence": {"K3_kitchen_arrival_s": ev}}}),
               tmp_path / "metrics.json")  # fmt: skip
    targets = {"K3_kitchen_arrival_s": {"target": 2.0, "better": "lower", "scale": 1.0}}
    page = write_report(tmp_path, {"report": {"targets": targets}}).read_text(encoding="utf-8")
    can = page.split('<section id="can-sua">')[1].split("</section>")[0]
    assert '<a href="clips/1.mp4#t=0.7">pha 1 · 0:01 (4,6 s)</a>' in can  # 1.2 - (1.0 - 0.5)
    assert '<a href="clips/1.mp4#t=2.5">pha 1 · 0:03 (4,2 s)</a>' in can


def test_a_coachs_targets_replace_the_shipped_list_and_the_rest_is_kept(tmp_path):
    cfg = H.report_config({"report": {"targets": TARGETS}, "metrics": {"set_max_speed_mps": 0.4}})
    assert list(cfg.report.targets) == list(TARGETS)  # replaced, not merged with the defaults
    shipped = load_config().report
    assert cfg.report.min_n == shipped.min_n and cfg.report.max_clips == shipped.max_clips == 5
    assert cfg.metrics.set_max_speed_mps == 0.4 and cfg.zones == load_config().zones
    assert set(shipped) == {"min_n", "max_clips", "targets"} and len(shipped.targets) >= 3  # keys.py: 3 keys
    coach = tmp_path / "coach.yaml"  # the CLI's path: a YAML file through load_config, a Config handed on as it is
    coach.write_text("report:\n  targets:\n    K10_popup_rate: {target: 0.1, better: lower, scale: 0.1}\n", "utf-8")
    assert list(H.report_config(load_config(coach)).report.targets) == ["K10_popup_rate"]


def test_an_empty_targets_entry_is_no_target_and_a_list_fails(tmp_path):
    blank = tmp_path / "blank.yaml"
    blank.write_text("report:\n  targets:\n", encoding="utf-8")  # YAML null: the coach cleared the shipped list
    assert dict(H.report_config(load_config(blank)).report.targets) == {}
    assert "Chưa có mục tiêu" in render_report(metrics({}), rallies(), config=load_config(blank))
    listed = tmp_path / "list.yaml"
    listed.write_text("report:\n  targets: [K10_popup_rate]\n", encoding="utf-8")
    try:
        H.report_config(load_config(listed))
    except ValueError as exc:
        assert "report.targets must map" in str(exc)
    else:
        raise AssertionError("a list of targets was accepted")


def test_pba_clips_checks_its_config_first_and_the_report_keeps_it(tmp_path, monkeypatch):
    from pickleball_analysis import report
    from pickleball_analysis.cli import main

    cut = []

    def fake_clips(out, video, overlay=True, config=None):  # the stage's own work is test_clips'; here only what the
        cut.append(out)  # CLI hands on
        assert config.report.targets["K20_set_at_contact_rate"]["target"] == 0.9  # the checked config (trail limits)
        write_json({"clips_seconds": {"clips": 0, "total": 0.0}}, out / "run.json")
        return out / "clips" / "index.json"

    monkeypatch.setattr(report, "write_clips", fake_clips)
    write_json(metrics({"A1": {"K20_set_at_contact_rate": rate(0.2, 30)}}), tmp_path / "metrics.json")
    write_table(pd.DataFrame(rallies()), "rallies", tmp_path)
    (tmp_path / "v.mp4").write_bytes(b"")
    good, bad = tmp_path / "good.yaml", tmp_path / "bad.yaml"
    good.write_text("report:\n  targets:\n    K20_set_at_contact_rate: {target: 0.9, better: higher, scale: 0.1}\n",
                    encoding="utf-8")  # fmt: skip
    bad.write_text("report:\n  targets:\n    K20_set_at_contact_rate: {target: 0.9, better: high, scale: 0.1}\n",
                   encoding="utf-8")  # fmt: skip
    assert main(["clips", str(tmp_path), "--video", str(tmp_path / "v.mp4"), "--config", str(bad)]) != 0
    assert cut == []  # refused (with its message) before any clip is cut
    assert main(["clips", str(tmp_path), "--video", str(tmp_path / "v.mp4"), "--config", str(good)]) == 0
    assert cut and 'data-target="0.9"' in (tmp_path / "report.html").read_text(encoding="utf-8")


def test_keyframes_show_the_flagged_shots_first_then_by_shot_id_among_many():
    ids = list(range(1, 31))
    flagged = {5, 20, 29}
    tech = pd.DataFrame(dict(shot_id=ids, player_id="A1", check="stationary_at_contact", value=0.2, unit="m/s",
                             verdict=["flag" if i in flagged else "ok" for i in ids], band=np.nan,
                             keyframe_path=[f"keyframes/{i}.jpg" for i in ids]))  # fmt: skip
    shots = pd.DataFrame(dict(shot_id=ids, rally_id=1, idx=2, player_id="A1", team="A", frame=[10 * i for i in ids],
                              t=[i / 3 for i in ids], shot_type="drive", outcome="in_play"))  # fmt: skip
    page = render_report(metrics({}), rallies(), tables={"technique": tech, "shots": shots})
    shown = [int(i) for i in re.findall(r'src="keyframes/(\d+)\.jpg"', page)]
    assert shown == [5, 20, 29, *[i for i in ids if i not in flagged][:21]]  # MAX_FRAMES 24


def test_a_mistyped_target_fails_with_its_name():
    for row in ({"target": 0.8, "better": "high", "scale": 0.2}, {"target": 0.8, "better": "higher", "scale": 0},
                {"target": "0.8", "better": "higher", "scale": 0.2}, {"target": 0.8}):  # fmt: skip
        try:
            H.report_config({"report": {"targets": {"K20_set_at_contact_rate": row}}})
        except ValueError as exc:
            assert "report.targets.K20_set_at_contact_rate" in str(exc), row
        else:
            raise AssertionError(f"accepted {row}")


def test_a_target_that_is_no_player_kpi_or_a_bad_count_fails_early():
    row = {"target": 0.8, "better": "higher", "scale": 0.2}
    for bad, word in (({"targets": {"K10_popup": row}}, "K10_popup"), ({"targets": {"K4_line_first_rate": row}},
                      "K4_line_first_rate"), ({"min_n": None}, "min_n"), ({"max_clips": -1}, "max_clips")):  # fmt: skip
        try:
            H.report_config({"report": bad})
        except ValueError as exc:
            assert f"report.{'targets.' if 'targets' in bad else ''}{word}" in str(exc), bad
        else:
            raise AssertionError(f"accepted {bad}")


def test_every_review_flag_the_analysis_writes_reads_in_vietnamese():
    """SPEC 4.2's flags and those the analysis adds (outcome.py, pipeline.py, rally_decode.py, report/identity.py)."""
    from pickleball_analysis.report.sections_maps import FLAGS

    written = {"low_identity_conf", "uncertain_line_call", "score_mismatch", "manual_correction", "inferred",
               "server_from_position", "identity_doubt", "start_from_flight", "calibration_unlocked"}  # fmt: skip
    assert written <= set(FLAGS)
    flagged = [{**rallies()[0], "review_flags": json.dumps(sorted(written))}]
    part = render_report(metrics({}), flagged).split('<section id="chat-luong">')[1]
    assert not any(f in part for f in written)  # no raw code reaches the page


def test_the_error_map_counts_each_players_errors_by_zone_and_type():
    from pickleball_analysis.geometry import NET_Y_M
    from pickleball_analysis.metrics.shot_kpis import zone

    y = [NET_Y_M - 1.0, 0.3, NET_Y_M - 4.0, NET_Y_M + 1.0, NET_Y_M + 1.5]  # line, baseline, transition, line, line
    shots = pd.DataFrame(dict(shot_id=[1, 2, 3, 4, 5], rally_id=[1, 1, 2, 2, 2], idx=[1, 2, 1, 2, 3],
                              frame=[40, 70, 190, 220, 250], player_id=["A1", "A1", "A1", "B1", "B1"],
                              team=["A", "A", "A", "B", "B"], contact_x=[2.0] * 5, contact_y=y,
                              outcome=["error_net", "error_out", "fault_nvz", "error_net", "fault_two_bounce"]))  # fmt: skip
    assert zone(shots.contact_y, load_config()) == ["line", "baseline", "transition", "line", "line"]
    page = render_report(metrics({"A1": {}, "B1": {}}), rallies(), tables={"shots": shots})
    part = page.split('<section id="loi">')[1].split("</section>")[0]
    assert "<th>Vùng</th><th>lưới</th><th>ra ngoài</th><th>hai lần nảy</th><th>vùng bếp</th>" in part
    cells = r"<tr><td>(A1|B1)</td><td>([^<]+)</td>" + r"<td>(\d+)</td>" * 4 + "</tr>"
    got = {(p, z): tuple(int(c) for c in n) for p, z, *n in re.findall(cells, part)}
    assert got == {("A1", "vạch bếp"): (1, 0, 0, 0), ("A1", "vùng chuyển tiếp"): (0, 0, 0, 1),
                   ("A1", "cuối sân"): (0, 1, 0, 0), ("B1", "vạch bếp"): (1, 0, 1, 0),
                   ("B1", "vùng chuyển tiếp"): (0, 0, 0, 0), ("B1", "cuối sân"): (0, 0, 0, 0)}  # fmt: skip


def test_the_player_cards_fit_their_box_and_other_tables_wrap_at_a_desktops_width():
    """SPEC v2.20 (F-v2-71): a card's value, n and target never sit in an inner scroll; other tables wrap their cells
    on a wide screen and scroll inside their own box only on a phone (only a card's value stays on one line)."""
    page = render_report(metrics({"A1": {"K10_popup_rate": rate(0.4, 10)}}), rallies())
    part = page.split('<section id="cau-thu">')[1].split("</section>")[0]
    assert 'class="scroll"' not in part and part.count('<table class="kpi">') == 1 and "<colgroup>" in part
    assert '<td class="v">40 %</td>' in part  # the default targets' K10 row holds its value
    css = re.sub(r"\s+", " ", re.sub(r"/\*.*?\*/", "", H.style().split("@font-face")[-1], flags=re.S))
    wide, phone = re.split(r"@media screen and \(max-width: ?760px\)", css)

    def nowrap(part: str) -> set[str]:
        return {m.group(1).strip() for m in re.finditer(r"([^{};]+)\{[^}]*white-space: ?nowrap", part)}

    # on a wide screen only a card's value, a bar's value and the score keep one line; no other table cell
    assert nowrap(wide) == {".kpi td.v", ".bars .val", ".score .big"}
    assert "th, td { white-space: nowrap; } .kpi td { white-space: normal; }" in phone
    printed = phone.split("@media print")[1]  # a printed page is no phone: its tables wrap and nothing scrolls away,
    assert ".scroll { overflow: visible; }" in printed and nowrap(printed) == {".cover h1 span", ".kpi td"}  # but a
    # player card's rows, one line each so that the four cards print on one page (SPEC v2.26)


def test_the_technique_section_reads_k23_by_its_median_and_a_card_holds_only_target_kpis():
    """SPEC 7: K23 prep_lead_ms is a median; SPEC v2.21: a card's rows are the `report.targets` KPIs, no other."""
    page = render_report(metrics({"A1": {"K23_prep_lead_ms": {"mean": 300.0, "median": 120.0, "n": 12}}}), rallies())
    part = page.split('<section id="ky-thuat">')[1].split("</section>")[0]
    assert "120 ms" in part and "300 ms" not in part
    card = page.split('<section id="cau-thu">')[1].split("</section>")[0]
    assert re.findall(r'<tr data-kpi="([^"]+)"', card) == list(load_config().report.targets)


def test_a_run_with_no_rally_renders_every_section():
    """The product's empty metrics (a failed calibration, a drill): null counts everywhere, players A1-B2."""
    from pickleball_analysis.metrics.layout import empty_metrics

    empty = empty_metrics({"video": "/data/match.mp4"}, {"A": ["A1", "A2"], "B": ["B1", "B2"]})
    page = render_report(empty, [])
    assert re.findall(r'<section id="([^"]+)">', page) == SECTION_IDS and "None" not in page
    assert "Lỗi: —" in page and "match.mp4" in page and "/data" not in page


def test_every_section_in_order_offline_and_one_row_per_rally_even_with_no_tables():
    page = render_report(metrics({}), rallies())
    assert re.findall(r'<section id="([^"]+)">', page) == SECTION_IDS and '<html lang="vi">' in page
    assert not re.search(OFFLINE, page, re.I)  # the fonts are data: URLs in the page (SPEC v2.25)
    assert page.count("<script>") == 2  # the guided review's and the fonts' loader, inline (SPEC v2.21, v2.25)
    for sid in ("pha-bong", "chat-luong"):
        part = page.split(f'<section id="{sid}">')[1].split("</section>")[0]
        assert re.findall(r'data-rally-id="(\d+)"', part) == ["1", "2"], sid
    assert "match.mp4" in page and "C:/somewhere" not in page  # the video's name, not the owner's folders
    back = render_report({**metrics({}), "meta": {"video": "C:\\Users\\owner\\match.mp4"}}, rallies())
    assert "match.mp4" in back and "owner" not in back  # a Windows path read on any system


def test_the_score_is_labelled_an_estimate_and_an_owners_score_reads_corrected():
    page = render_report(metrics({}), rallies(), corrections=({"op": "score", "rally_id": 1, "score_after": [2, 0]},))
    note = re.search(r'<p id="score-note"[^>]*>(.*?)</p>', page, re.S).group(1)
    assert "ước tính" in note and "1 pha" in note
    assert "Tỉ số (ước tính) sau pha 2: —;" in page  # the course as text too (every 10th rally and the last)
    rally_list = page.split('<section id="pha-bong">')[1]
    assert "1-0-2 (đã sửa)" in rally_list and "— (ước tính)" in rally_list


def test_the_rally_list_links_both_clips_only_for_its_own_index_entries():
    clips = {1: {"t_start": 1.0, "t_end": 4.0, "file": "clips/1.mp4", "overlay": "clips/1_ov.mp4"},
             2: {"t_start": 5.0, "t_end": 9.0, "file": "clips/2.mp4", "overlay": "clips/2_ov.mp4"}}  # fmt: skip
    part = render_report(metrics({}), rallies(), clips).split('<section id="pha-bong">')[1].split("</section>")[0]
    assert 'href="clips/1.mp4"' in part and 'href="clips/1_ov.mp4"' in part
    assert "clips/2" not in part  # rally 2 starts at 6.0 now: an earlier analysis's clip


def test_technique_keyframes_show_flags_first_with_a_dash_out_of_range_and_link_the_rally():
    tech = pd.DataFrame(dict(shot_id=[7, 7, 8], player_id=["A1", "A1", "A1"],
                             check=["knee_vs_waist_bend", "contact_in_front", "stationary_at_contact"],
                             value=[60.0, 0.3, 0.2], unit=["deg", "m", "m/s"], verdict=["uncertain", "flag", "ok"],
                             keyframe_path=["keyframes/7.jpg", "keyframes/7.jpg", "keyframes/8.jpg"],
                             band=[5.0, np.nan, np.nan]))  # fmt: skip
    shots = pd.DataFrame(dict(shot_id=[7, 8], rally_id=[1, 2], idx=[2, 3], player_id=["A1", "A1"], team=["A", "A"],
                              frame=[60, 200], t=[2.0, 6.7], shot_type=["return", "drive"],
                              outcome=["in_play", "in_play"]))  # fmt: skip
    clips = {1: {"t_start": 1.0, "t_end": 4.0, "file": "clips/1.mp4", "overlay": None}}
    page = render_report(metrics({}), rallies(), clips, tables={"technique": tech, "shots": shots})
    part = page.split('<section id="ky-thuat">')[1].split("</section>")[0]
    assert part.index('src="keyframes/7.jpg"') < part.index('src="keyframes/8.jpg"')  # the flagged shot first
    assert '<a href="clips/1.mp4"><img src="keyframes/7.jpg"' in part
    assert "khuỵu gối, không gập lưng: —" in part  # 60 deg is outside what a knee shows (SPEC v2.17)


def test_pba_report_reads_the_tables_and_its_config(tmp_path):
    from pickleball_analysis.cli import main

    write_json(metrics({"A1": {"K10_popup_rate": rate(0.6, 30)}}), tmp_path / "metrics.json")
    write_table(pd.DataFrame(rallies()), "rallies", tmp_path)
    (tmp_path / "cfg.yaml").write_text("report:\n  targets:\n    K10_popup_rate: {target: 0.3, better: lower, "
                                       "scale: 0.1}\n", encoding="utf-8")  # fmt: skip
    assert main(["report", str(tmp_path), "--config", str(tmp_path / "cfg.yaml")]) == 0
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert 'data-kpi="K10_popup_rate"' in page and 'data-target="0.3"' in page
    assert write_report(tmp_path) == tmp_path / "report.html"  # no config: the shipped targets (K10's 0.15)
    assert 'data-target="0.15"' in (tmp_path / "report.html").read_text(encoding="utf-8")


def test_an_index_under_a_fresh_analysis_links_nothing(tmp_path):
    """A clips/index.json from before: linked only where run.json's `clips_tables` is the tables' digest, or where
    there is no run.json at all; a run.json without it (a fresh analysis) links nothing."""
    from pickleball_analysis.report.clips import tables_digest

    write_json(metrics({}), tmp_path / "metrics.json")
    write_table(pd.DataFrame(rallies()), "rallies", tmp_path)
    entry = {"rally_id": 1, "t_start": 1.0, "t_end": 4.0, "file": "clips/1.mp4", "overlay": "clips/1_ov.mp4"}
    write_json({"clips": [entry]}, tmp_path / "clips" / "index.json")
    for run, linked in ((None, True), ({}, False), ({"clips_tables": "old"}, False),
                        ({"clips_tables": tables_digest(tmp_path)}, True)):  # fmt: skip
        (tmp_path / "run.json").unlink(missing_ok=True)
        if run is not None:
            write_json(run, tmp_path / "run.json")
        assert ('href="clips/1.mp4"' in write_report(tmp_path).read_text(encoding="utf-8")) is linked, run


def test_the_page_links_the_film_and_each_rallys_chapter_only_beside_its_own_clips(tmp_path):
    """SPEC v2.22: `a#xem-ca-tran` with the film's length before the first section; each rally row its chapter."""
    from pickleball_analysis.report.clips import tables_digest
    from pickleball_analysis.report.reel import index_digest

    write_json(metrics({}), tmp_path / "metrics.json")
    write_table(pd.DataFrame(rallies()), "rallies", tmp_path)
    (tmp_path / "clips").mkdir()
    entries = [{"rally_id": r["rally_id"], "t_start": r["t_start"], "t_end": r["t_end"], "file": f"clips/{r['rally_id']}.mp4",
                "overlay": f"clips/{r['rally_id']}_ov.mp4"} for r in rallies()]  # fmt: skip
    write_json({"clips": entries}, tmp_path / "clips" / "index.json")
    write_json({"clips_tables": tables_digest(tmp_path)}, tmp_path / "run.json")
    (tmp_path / "xem_ca_tran.mp4").write_bytes(b"\0")
    film = {"duration_s": 75.0, "clips_index": index_digest(tmp_path),
            "chapters": [{"rally_id": 1, "t": 0.0}, {"rally_id": 2, "t": 5.3}]}  # fmt: skip
    write_json(film, tmp_path / "xem_ca_tran.json")
    page = write_report(tmp_path).read_text(encoding="utf-8")
    top = re.search(r'<p class="film">(.*?)</p>', page, re.S).group(1)
    assert page.index('id="xem-ca-tran"') < page.index("<section") and "1:15" in top and "2 pha" in top
    rows = page.split('<section id="pha-bong">')[1].split("</section>")[0]
    assert 'href="xem_ca_tran.mp4#t=0.0"' in rows and 'href="xem_ca_tran.mp4#t=5.3">trong phim 0:05' in rows
    write_json({**film, "clips_index": "older clips"}, tmp_path / "xem_ca_tran.json")  # joined from other clips
    page = write_report(tmp_path).read_text(encoding="utf-8")
    assert "xem_ca_tran.mp4" not in page and 'href="clips/1.mp4"' in page
    write_json(film, tmp_path / "xem_ca_tran.json")
    (tmp_path / "xem_ca_tran.mp4").unlink()
    assert "xem-ca-tran" not in write_report(tmp_path).read_text(encoding="utf-8")


def test_strengths_are_the_three_most_negative_deviations_with_the_fixes_rules():
    """SPEC v2.21 "Điều đang làm tốt": d < 0 over the same blocks, targets and min_n; ties by config order, then id."""
    from pickleball_analysis.report.sections import ranked

    players = {
        "B1": {"K20_set_at_contact_rate": rate(1.0, 10), "K10_popup_rate": rate(0.0, 10)},  # d -1.0 and -1.0
        "A1": {"K20_set_at_contact_rate": rate(1.0, 10), "K10_popup_rate": rate(0.0, 3)},  # d -1.0; n 3 < min_n
        "A2": {"K20_set_at_contact_rate": rate(0.8, 20), "K10_popup_rate": rate(0.05, 20)},  # d 0: neither; -0.5
    }
    got = [(p, k, d) for d, p, k, *_ in ranked(players, TARGETS, 5, best=True)]
    assert got == [("A1", "K20_set_at_contact_rate", -1.0), ("B1", "K20_set_at_contact_rate", -1.0),
                   ("B1", "K10_popup_rate", -1.0)]  # fmt: skip
    page = render_report(metrics(players), rallies(), config={"report": {"targets": TARGETS, "min_n": 5}})
    part = page.split('<section id="diem-manh">')[1].split("</section>")[0]
    assert part.count('class="strength"') == 3 and 'data-d="-1.0"' in part and "Đứng vững khi đối thủ chạm bóng" in part
    none = render_report(metrics({"A1": {"K20_set_at_contact_rate": rate(0.4, 10)}}), rallies(),
                         config={"report": {"targets": TARGETS, "min_n": 5}})  # fmt: skip
    assert "Chưa có chỉ số nào vượt mục tiêu với ít nhất 5 lần đo." in none


def test_a_gap_under_the_shown_digit_never_reads_zero_and_a_negative_value_draws_its_bar_from_zero():
    from pickleball_analysis.report.sections import bullet, gap

    assert gap("K10_popup_rate", 0.203, 0.2, "lower") == "nhiều hơn dưới 1 điểm %"
    assert gap("K3_kitchen_arrival_s", 2.04, 2.0, "lower") == "chậm hơn dưới 0,1 s"
    assert gap("K3_kitchen_arrival_s", 2.06, 2.0, "lower") == "chậm hơn 0,1 s"
    neg = bullet("K23_prep_lead_ms", -50.0, 100.0, "higher")  # -50 to 200 ms: 0 at 24, the target at 72
    assert 'class="bar" x="0.0" y="5" width="24.0"' in neg and 'class="tk" x="71.0"' in neg  # the bar left of 0


def test_a_fix_says_its_gap_in_the_kpis_own_unit_with_its_bullet_and_the_players_name(tmp_path):
    """SPEC v2.21: value large, target, the gap in the KPI's unit (never "bậc"), n, an svg.bullet; the roster's name."""
    players = {"A2": {"K20_set_at_contact_rate": rate(0.39, 119), "K6_transition_dwell_s": {"mean": 2.1, "n": 58}}}
    write_json(metrics(players), tmp_path / "metrics.json")
    write_table(pd.DataFrame(rallies()), "rallies", tmp_path)
    write_json({"entries": [{"player_id": "A2", "name": "Lan"}]}, tmp_path / "roster.json")
    targets = {"K20_set_at_contact_rate": {"target": 0.8, "better": "higher", "scale": 0.2},
               "K6_transition_dwell_s": {"target": 1.0, "better": "lower", "scale": 0.5}}  # fmt: skip
    page = write_report(tmp_path, {"report": {"targets": targets}}).read_text(encoding="utf-8")
    can = page.split('<section id="can-sua">')[1].split("</section>")[0]
    assert "thiếu 41 điểm %" in can and "dài hơn 1,1 s" in can and "bậc" not in can
    assert "<b>39 %</b> mục tiêu ≥ 80 %" in can and "119 lần" in can and "58 pha" in can
    assert can.count('<svg class="bullet"') == 2 and "Lan · A2 · đội A" in can
    k6 = re.search(r'data-kpi="K6_transition_dwell_s".*?</svg>', can, re.S).group(0)  # 2.1 s on 0-2.1 x 1.2 = 2.52
    assert 'class="g2" width="47.6"' in k6 and 'class="bar" x="0.0" y="5" width="100.0"' in k6  # 1.0, 2.1 / 2.52
    k20 = re.search(r'data-kpi="K20_set_at_contact_rate".*?</svg>', can, re.S).group(0)  # higher: the dark band left
    assert 'class="g1" width="96.0"' in k20 and 'class="bar" x="0.0" y="5" width="46.8"' in k20  # 0-100 %: .8, .39
    assert '<div class="card method"><h3>Cách chọn 3 điều này</h3>' in can and "<details" not in can  # SPEC v2.25


def test_the_cards_hold_one_row_per_target_with_its_status_and_a_dash_under_min_n():
    targets = {**TARGETS, "K3_kitchen_arrival_s": {"target": 2.0, "better": "lower", "scale": 1.0}}
    players = {"A1": {"K20_set_at_contact_rate": rate(0.9, 10), "K10_popup_rate": rate(0.3, 3),
                      "K3_kitchen_arrival_s": {"mean": 2.5, "n": 12}, "K23_prep_lead_ms": {"mean": 3.0, "n": 9}}}  # fmt: skip
    page = render_report(metrics(players), rallies(), config={"report": {"targets": targets, "min_n": 5}})
    part = page.split('<section id="cau-thu">')[1].split("</section>")[0]
    rows = re.findall(r'<tr data-kpi="([^"]+)" data-status="([^"]+)" title="([^"]+)">(.*?)</tr>', part)
    assert [(k, s) for k, s, *_ in rows] == [("K20_set_at_contact_rate", "ok"), ("K10_popup_rate", "na"),
                                            ("K3_kitchen_arrival_s", "gap")]  # fmt: skip
    cells = {k: c for k, _, _, c in rows}
    assert '<td class="v">—</td>' in cells["K10_popup_rate"] and "bullet" not in cells["K10_popup_rate"]
    assert "bullet" in cells["K20_set_at_contact_rate"] and '<td class="v">2,5 s</td>' in cells["K3_kitchen_arrival_s"]
    assert "1,3 m" in dict((k, t) for k, _, t, _ in rows)["K10_popup_rate"]  # the definition with the config's numbers
    assert "clips/" not in part and "K23" not in part  # no rally links, no KPI outside the targets


def test_the_trust_line_counts_events_read_clearly_and_identity_sure_first_in_the_summary():
    """SPEC v2.22 `#trust` (Answer 79 c): events read clearly = none of identity_doubt, inferred, calibration_unlocked,
    uncertain_line_call; identity sure = none of identity_doubt, low_identity_conf, inferred (Answer 81 b: nobody saw
    an inferred rally); both numbers in words; SPEC v2.25: the first block of `tom-tat`, the first section."""
    flags = ['["score_mismatch"]', "[]", '["identity_doubt"]', '["low_identity_conf", "start_from_flight"]',
             '["inferred"]', '["uncertain_line_call", "manual_correction"]', '["calibration_unlocked"]']  # fmt: skip
    flagged = [{**rallies()[1], "rally_id": i + 1, "review_flags": f} for i, f in enumerate(flags)]
    page = render_report(metrics({}), flagged)
    trust = re.search(r'<p id="trust"([^>]*)>(.*?)</p>', page, re.S)
    assert 'data-total="7" data-clear="3" data-identity="4"' in trust.group(1)
    assert "3 / 7 pha đọc rõ sự kiện" in trust.group(2) and "nhận diện người chắc ở 4 / 7 pha" in trust.group(2)
    summary = page.split('<section id="tom-tat">')[1]
    assert page.index('<section id="tom-tat">') == page.index("<section") and "ước tính" in trust.group(2)
    assert re.match(r'<div class="head"><h2>Tóm tắt trận đấu</h2>(?:<span class="sub">[^<]*</span>)?</div>\s*<p id="trust"',
                    summary)  # fmt: skip
    part = page.split('<section id="chat-luong">')[1].split("</section>")[0]  # the same two rules, rally by rally
    assert (
        part.count("<td>rõ</td>") == 3 and part.count("<td>chắc</td>") == 4 and part.count("<td>cần xem lại</td>") == 7
    )


def test_a_target_with_strength_false_is_never_a_strength_but_still_a_fix():
    """SPEC v2.22 (D35): K12's row carries `strength: false`; K20 is in the default targets unverified (v2.23)."""
    targets = {**TARGETS, "K10_popup_rate": {**TARGETS["K10_popup_rate"], "strength": False}}
    players = {"A1": {"K20_set_at_contact_rate": rate(1.0, 10), "K10_popup_rate": rate(0.0, 10)},
               "B1": {"K10_popup_rate": rate(0.4, 10)}}  # fmt: skip
    page = render_report(metrics(players), rallies(), config={"report": {"targets": targets, "min_n": 5}})
    strengths = page.split('<section id="diem-manh">')[1].split("</section>")[0]
    assert 'data-kpi="K20_set_at_contact_rate"' in strengths and "K10_popup_rate" not in strengths
    fixes_part = page.split('<section id="can-sua">')[1].split("</section>")[0]
    assert 'data-player="B1" data-kpi="K10_popup_rate"' in fixes_part
    default = load_config().report.targets
    assert (
        default["K20_set_at_contact_rate"]["verified"] is False
        and default["K12_unforced_error_rate"]["strength"] is False
    )
    assert [k for k, t in default.items() if t.get("verified") is False] == ["K20_set_at_contact_rate"]
    for row, said in (({"strength": "no"}, "strength must be true or false"), ({"strenght": False}, "unknown keys"),
                      ({"verified": 0}, "verified must be true or false"), ({"verified": None}, "verified must be")):  # fmt: skip
        try:
            H.report_config({"report": {"targets": {"K10_popup_rate": {**TARGETS["K10_popup_rate"], **row}}}})
            raise AssertionError(f"{row} must be refused")
        except ValueError as exc:
            assert said in str(exc), exc


def test_an_empty_or_short_fix_list_says_which_reason_holds():
    """Fewer than three fixes: how many player KPIs met their target and how many had too few measurements."""
    players = {"A1": {"K20_set_at_contact_rate": rate(0.9, 10), "K10_popup_rate": rate(0.3, 3)},
               "B1": {"K20_set_at_contact_rate": rate(None, 0), "K10_popup_rate": rate(0.05, 12)}}  # fmt: skip
    page = render_report(metrics(players), rallies(), config={"report": {"targets": TARGETS, "min_n": 5}})
    can = page.split('<section id="can-sua">')[1].split("</section>")[0]
    assert 'class="fix"' not in can and "Không có chỉ số nào lệch khỏi mục tiêu với ít nhất 5 lần đo" in can
    assert "2 chỉ số đạt mục tiêu, 2 chỉ số có dưới 5 lần đo" in can
    one = render_report(metrics({**players, "A2": {"K10_popup_rate": rate(0.5, 8)}}), rallies(),
                        config={"report": {"targets": TARGETS, "min_n": 5}})  # fmt: skip
    assert "Chỉ 1 chỉ số lệch khỏi mục tiêu" in one and "2 chỉ số đạt mục tiêu, 3 chỉ số có dưới 5 lần đo" in one


def test_every_section_is_open_under_its_title_bar_and_prints_from_a_new_960_by_540_page():
    """SPEC v2.25 (it replaces v2.21's closed details): every section visible on load, its title in `.head`; printed,
    960 x 540 pt pages, each section from a new page (v2.26: but the strengths, on the fixes' page), the running header
    and its two-digit page number."""
    page = render_report(metrics({}), rallies())
    frame = '<table class="frame" role="presentation"><thead><tr><td>'  # v2.26: a printed page it goes on, titled
    for sid in SECTION_IDS:
        start = "" if sid in ("tom-tat", "can-sua", "diem-manh") else frame  # #trust first; page 3's grid
        assert page.split(f'<section id="{sid}">')[1].startswith(start + '<div class="head"><h2>'), sid
    assert "<details" not in page and "beforeprint" not in page
    css = re.sub(r"\s+", " ", H.style())
    assert "@page { size: 960pt 540pt;" in css and "counter(page, decimal-leading-zero)" in css
    assert 'content: "Báo cáo rematch Pick"' in css and "section { margin: 0; break-before: page; }" in css
    assert page.count("font/woff2;base64,") == 13 and "@media print" in page  # the fonts and the print rules inline
    # Chrome's dialog: colours (the foot, the page tint) print with "Đồ họa nền" off; its own header stays off the cover
    assert (
        "html, body { background: var(--page); -webkit-print-color-adjust: exact; print-color-adjust: exact; }" in css
    )
    assert '@page :first { @top-left { content: ""; border: 0; } @top-right { content: ""; border: 0; } }' in css


def test_the_print_has_the_prototypes_type_and_pages():
    """SPEC v2.26 (F-v2-76): printed, the prototype's sizes — cover title 66 pt, subtitle 18.8, section titles 24, the
    running header 8.2, the long tables 9.4, the cards' rows 8.6 regular; the fixes, the strengths and then the method
    on one page (the method stays in can-sua's own text); a long section and the keyframes' part repeat their title on
    a continued page (a table frame, plain blocks on screen); "Cách đo" titled as a section."""
    page = render_report(metrics({}), rallies())
    css = re.sub(r"\s+", " ", H.style())
    printed = css.split("@media print {")[1]
    for rule in (".cover h1 { font-size: 66pt;", ".cover .subtitle { font-size: 18.8pt;", "h2, .part h3.title { font-size: 24pt; }",
                 "#pha-bong .scroll table, #chat-luong .scroll table { font-size: 9.4pt;", "table.kpi { font-size: 8.6pt;",
                 ".kpi td:first-child { font-weight: 400;", "#chat-luong .scroll { break-before: page; }"):  # fmt: skip
        assert rule in printed, rule
    assert css.count("font: 700 8.2pt") == 2  # the running header and its page number
    assert "@media screen { table.frame, table.frame > thead, table.frame > tbody" in css  # blocks on screen
    pair = page.split('<div class="p3">')[1].split("</div>\n<section")[0]
    assert pair.index('<section id="can-sua">') < pair.index('<section id="diem-manh">')
    can = pair.split('<section id="can-sua">')[1].split("</section>")[0]
    assert "Cách chọn 3 điều này" in can and "#can-sua > .method { grid-row: 6; order: 6; }" in printed
    head = '<div class="part"><table class="frame" role="presentation"><thead><tr><td><h3 class="title">'
    cards = page.split('<section id="cau-thu">')[1].split("</section>")[0]
    end = "\n</td></tr></tbody></table>"  # a frame's end
    assert (head + 'Cách đo<span class="sub">Thẻ cầu thủ</span></h3>') in cards.split(end, 1)[1]  # after the cards'
    # frame (its own page, its own title), never inside it
    assert "<th><div" not in page and "<th><h" not in page  # a heading never in a <th>
    rows = {f"{s} {r}": int(o) for s, r, o in re.findall(r"#(can-sua|diem-manh) > (\.head)[^{]*\{ grid-row: \d; order: (\d)",
                                                         printed)}  # fmt: skip
    assert rows == {"can-sua .head": 1, "diem-manh .head": 2}  # both titles read first (Question 97); shown in place
    tech = pd.DataFrame(dict(shot_id=[1], player_id="A1", check="stationary_at_contact", value=0.2, unit="m/s",
                             verdict="flag", band=np.nan, keyframe_path="keyframes/1.jpg"))  # fmt: skip
    shots = pd.DataFrame(dict(shot_id=[1], rally_id=1, idx=2, player_id="A1", team="A", frame=10, t=0.3,
                              shot_type="drive", outcome="in_play"))  # fmt: skip
    frames = render_report(metrics({}), rallies(), tables={"shots": shots, "technique": tech})
    part = frames.split('<section id="ky-thuat">')[1].split("</section>")[0]
    assert (head + "Khung hình") in part.split(end, 1)[1]  # after the section's frame


def test_the_bars_clip_to_their_track_mark_the_target_and_share_one_scale():
    """SPEC v2.25's bar charts: a share 0-1 clipped to the track (none: an empty bar), B's gradient for team B, the
    target's red tick; stacked bars as shares of their sum; `share` puts the values and the target on one scale."""
    card = H.bars("Lên vạch bếp", [("A1", 0.5, "<b>2,5 s</b>", "A"), ("B1", 1.7, "<b>9 s</b>", "B"),
                                    ("B2", None, "—", "B")], foot="Mục tiêu ≤ 2,0 s", target=0.4)  # fmt: skip
    rows = re.findall(r'<i class="(a|b)" style="width:([\d.]+)%"></i><b class="tgt" style="left:([\d.]+)%"></b>', card)
    assert rows == [("a", "50.0", "40.0"), ("b", "100.0", "40.0"), ("b", "0.0", "40.0")]
    assert card.startswith('<div class="card bars"><h3>Lên vạch bếp</h3>') and "Mục tiêu ≤ 2,0 s</p></div>" in card
    assert "tgt" not in H.bars("x", [("A1", 0.2, "1", "A")]) and "hint" not in H.bars("x", [("A1", 0.2, "1", "A")])
    stack = H.stacked("Đứng vững", [("A1", [3, 1, 0], "<b>3 / 1 / 0</b>"), ("A2", [0, 0, 0], "<b>0 / 0 / 0</b>")])
    assert re.findall(r'<i class="(s2|s3|)" style="left:([\d.]+)%;width:([\d.]+)%"></i>', stack) == [
        ("", "0.0", "75.0"), ("s2", "75.0", "25.0"), ("s3", "100.0", "0.0"),
        ("", "0.0", "0.0"), ("s2", "0.0", "0.0"), ("s3", "0.0", "0.0")]  # fmt: skip
    assert H.share([2.0, None, 4.0], target=1.0) == [0.4, None, 0.8] and H.share([1.0], target=8.0) == [0.1]
    assert H.share([None]) == [0.0]  # nothing to scale: an empty bar, never a division by zero


def test_the_cover_names_the_video_and_the_players_and_links_every_section_in_order(tmp_path):
    """SPEC v2.25 page 1: the title ("Pick" in the green), the subtitle, the video's name and length, the format, both
    teams by the names the app saved (names.json, Answer 87), no film link without the film, the drawing inline."""
    meta = {"video": "C:\\Users\\owner\\tran 1.mp4", "duration_s": 932.0, "mode": "doubles",
            "teams": {"A": ["A1", "A2"], "B": ["B1", "B2"]}}  # fmt: skip
    write_json({**metrics({}), "meta": meta}, tmp_path / "metrics.json")
    write_table(pd.DataFrame(rallies()), "rallies", tmp_path)
    write_json({"A1": "Minh", "B2": "Lan"}, tmp_path / "names.json")
    page = write_report(tmp_path, {}).read_text(encoding="utf-8")
    cover = page.split('<header class="cover">')[1].split("</header>")[0]
    assert "<h1><span>Báo cáo</span> <span>rematch <em>Pick</em></span></h1>" in cover and "subtitle" in cover
    assert ('Video: tran 1.mp4 · Thời lượng: 15:32 · đánh đôi · Đội <b class="a">A</b>: Minh, A2 — Đội <b class="b">B'
            "</b>: B1, Lan") in cover and "owner" not in cover  # fmt: skip
    assert re.findall(r'<a href="#([^"]+)">', cover.split('<nav class="toc"')[1]) == SECTION_IDS
    assert 'id="xem-ca-tran"' not in cover and "<svg viewBox" in cover and "xmlns" not in cover


def test_the_technique_charts_show_only_checks_someone_was_measured_on():
    """A check whose counts are null for every player (no technique table) gets no chart, only its table's «—»;
    the two most decided checks are charted, the legend's third dot the bars' third colour."""
    from pickleball_analysis.technique.keyframes import NAMES, VERDICTS

    first, second = list(NAMES)[:2]
    counts = dict(zip(VERDICTS, (3, 1, 2), strict=True))
    players = {"A1": {"K22_technique": {first: {"counts": counts}, second: {"counts": None}}}, "B1": {}}
    part = render_report(metrics(players), rallies()).split('<section id="ky-thuat">')[1].split("</section>")[0]
    assert re.findall(r'<div class="card bars"><h3>([^<]+)</h3>', part) == [NAMES[first]]
    assert '<i class="s3"></i>' in part and "<b>0 / 0 / 0</b>" in part  # B1 measured on nothing: its empty bar
    none = render_report(metrics({"A1": {}, "B1": {}}), rallies()).split('<section id="ky-thuat">')[1]
    assert 'class="card bars"' not in none.split("</section>")[0]


def test_an_unverified_target_is_never_a_fix_nor_a_strength_and_its_card_row_says_so():
    """SPEC v2.23 (Answer 80 b): a `verified: false` row is shown in each card with its value, data-status
    "unverified", no bullet and "chưa kiểm chứng"; it never enters the fixes, the strengths or their counts."""
    targets = {**TARGETS, "K20_set_at_contact_rate": {**TARGETS["K20_set_at_contact_rate"], "verified": False}}
    players = {
        "A1": {"K20_set_at_contact_rate": rate(0.1, 10), "K10_popup_rate": rate(0.3, 10)},  # K20 d 3.5
        "B1": {"K20_set_at_contact_rate": rate(1.0, 10), "K10_popup_rate": rate(0.2, 3)},
    }  # K20 d -1.0; fmt: skip
    page = render_report(metrics(players), rallies(), config={"report": {"targets": targets, "min_n": 5}})
    can = page.split('<section id="can-sua">')[1].split("</section>")[0]
    assert re.findall(r'<li class="fix" data-player="(\w+)" data-kpi="(\w+)"', can) == [("A1", "K10_popup_rate")]
    assert "Chỉ 1 chỉ số lệch khỏi mục tiêu" in can and "0 chỉ số đạt mục tiêu, 1 chỉ số có dưới 5 lần đo" in can
    assert "K20" not in page.split('<section id="diem-manh">')[1].split("</section>")[0]
    cards = page.split('<section id="cau-thu">')[1].split("</section>")[0]
    rows = re.findall(r'<tr data-kpi="K20_set_at_contact_rate" data-status="(\w+)"[^>]*>(.*?)</tr>', cards)
    assert [s for s, _ in rows] == ["unverified", "unverified"] and all("bullet" not in r for _, r in rows)
    assert all("chưa kiểm chứng" in r for _, r in rows) and '<td class="v">10 %</td>' in rows[0][1]
    assert "«chưa kiểm chứng»" in cards  # the legend says it once
    assert "«chưa kiểm chứng»" not in render_report(
        metrics(players), rallies(), config={"report": {"targets": TARGETS}}
    )


def player_page(clips: dict) -> str:
    moments = [{"rally_id": 2, "t": 7.25, "value": 4.0}, {"rally_id": 1, "t": 1.5, "value": 3.0},
               {"rally_id": 3, "t": 20.0, "value": 3.5}]  # fmt: skip
    k3 = {"K3_kitchen_arrival_s": {"target": 2.0, "better": "lower", "scale": 1.0}}
    players = {"A1": {"K3_kitchen_arrival_s": {"mean": 3.5, "n": 12}, "evidence": {"K3_kitchen_arrival_s": moments}},
               "B1": {"K20_set_at_contact_rate": rate(0.4, 10), "rally_ids": {"K20_set_at_contact_rate": [2, 1]}},
               "B2": {"K20_set_at_contact_rate": rate(0.5, 10)}}  # fmt: skip
    return render_report(metrics(players), rallies(), clips, config={"report": {"targets": {**TARGETS, **k3},
                                                                                "min_n": 5}})  # fmt: skip


def test_the_moments_json_is_each_fixs_links_in_page_order_and_its_button_counts_them():
    """SPEC v2.23 «Xem lỗi»: `script#moments` per fix (page order) holds the clip and offset of each of its links and
    what the link says (v2.24: and the rally's overlay clip, else null); a KPI without evidence its rallies' clips at
    the rally's start; a moment without a clip is not one."""
    clips = {1: {"t_start": 1.0, "t_end": 4.0, "file": "clips/1.mp4", "overlay": None},
             2: {"t_start": 6.0, "t_end": 9.0, "file": "clips/2.mp4", "overlay": "clips/2_ov.mp4"}}  # fmt: skip
    page = player_page(clips)
    data = json.loads(re.search(r'<script type="application/json" id="moments">(.*?)</script>', page, re.S).group(1))
    lis = re.findall(r'<li class="fix" data-player="(\w+)" data-kpi="(\w+)".*?</li>', page, re.S)
    assert [(f["player"], f["kpi"]) for f in data["fixes"]] == lis == [
        ("B1", "K20_set_at_contact_rate"), ("B2", "K20_set_at_contact_rate"), ("A1", "K3_kitchen_arrival_s")]  # fmt: skip
    b1, b2, a1 = data["fixes"]
    assert b1["moments"] == [{"rally_id": 1, "clip": "clips/1.mp4", "s": 1.0, "caption": "pha 1", "overlay": None},
                             {"rally_id": 2, "clip": "clips/2.mp4", "s": 1.0, "caption": "pha 2",
                              "overlay": "clips/2_ov.mp4"}]  # fmt: skip
    assert a1["moments"] == [{"rally_id": 2, "clip": "clips/2.mp4", "s": 2.2, "caption": "pha 2 · 0:07 (4,0 s)",
                              "overlay": "clips/2_ov.mp4"},
                             {"rally_id": 1, "clip": "clips/1.mp4", "s": 1.5, "caption": "pha 1 · 0:01 (3,0 s)",
                              "overlay": None}]  # fmt: skip
    b1_hrefs = re.findall(r'href="([^"]+)"', dict(re.findall(r'<li class="fix" data-player="(\w+)"(.*?)</li>', page,
                                                             re.S))["B1"])  # fmt: skip
    assert b1_hrefs == ["clips/1.mp4#t=1.0", "clips/2.mp4#t=1.0"]  # Answer 84 (b): the links are the moments
    assert b2["moments"] == []  # no rally ids: nothing to play
    fix = dict(re.findall(r'<li class="fix" data-player="(\w+)"(.*?)</li>', page, re.S))
    hrefs = re.findall(r'href="([^"]+)"', fix["A1"])
    assert hrefs == [f"{m['clip']}#t={m['s']:.1f}" for m in a1["moments"]]  # the links the moments are
    assert '<button type="button" class="review" aria-haspopup="dialog">▶ Xem lỗi · 2 lần</button>' in fix["A1"]
    assert 'class="review" disabled' in fix["B2"] and "· 0 lần" in fix["B2"]


def test_the_player_is_offline_hidden_in_print_and_its_json_never_closes_its_script():
    clips = {1: {"t_start": 1.0, "t_end": 4.0, "file": "clips/1.mp4</script><b>", "overlay": None}}
    page = player_page(clips)
    raw = re.search(r'<script type="application/json" id="moments">(.*?)</script>', page, re.S).group(1)
    assert "<" not in raw and json.loads(raw)["fixes"][0]["moments"][0]["clip"] == "clips/1.mp4</script><b>"
    dialog = re.search(r'<dialog id="review-player".*?</dialog>', page, re.S).group(0)
    assert dialog.count("<video") == 1
    assert all(f'class="{c}"' in dialog for c in ("title", "caption", "prev", "next", "slow", "close"))
    assert "m.overlay || m.clip" in page and 'querySelector(".what")' in page  # v2.24: the overlay clip, the fix named
    assert "@media print{#review-player,button.review{display:none!important}}" in page
    assert not re.findall(r"""(?:src|href)\s*=\s*["']\s*(?:https?:|//)""", page, re.I), "offline"
    for key in ("ArrowRight", "ArrowLeft", '" "', "Escape", 'data-lead-s="1.5"', "dataset.leadS", "!video.ended",
                "defaultPlaybackRate"):  # fmt: skip
        assert key in page, key
