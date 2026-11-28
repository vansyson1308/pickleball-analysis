"""The report's first sections (SPEC 5.10 v2.19): "3 điều cần sửa", the match summary and score, the player cards, team
positioning, shots and outcomes. Each reads metrics.json's blocks (SPEC 7) and the tables as they are."""

from __future__ import annotations

import json

import pandas as pd

from ..technique.keyframes import SHOT_TYPES
from .html import Run, esc, evidence, missing, moment_link, num, pct, section, table, team_of, tr

KPI = {  # a player KPI's Vietnamese name and how its value reads
    "K3_kitchen_arrival_s": ("thời gian lên vạch bếp", "s"),
    "K20_set_at_contact_rate": ("chân đứng yên khi đối thủ chạm bóng", "%"),
    "K12_unforced_error_rate": ("tỉ lệ lỗi tự mắc", "%"),
    "K10_popup_rate": ("tỉ lệ bóng bổng", "%"),
    "K10_popup_converted_rate": ("bóng bổng bị đối thủ tấn công thành điểm", "%"),
    "K8_speedup_win_rate": ("thắng khi tăng tốc", "%"),
    "K1_serve_in_rate": ("giao bóng vào sân", "%"),
    "K1_serve_depth_m": ("độ sâu giao bóng (cách vạch cuối)", "m"),
    "K1_server_back_at_return_rate": ("người giao còn sau vạch cuối khi đối thủ trả giao", "%"),
    "K2_return_depth_m": ("độ sâu trả giao bóng (cách vạch cuối)", "m"),
    "K6_transition_dwell_s": ("thời gian ở vùng chuyển tiếp mỗi pha", "s"),
    "K9_reset_success_rate": ("reset thành công", "%"),
    "K21_center_recovery_m": ("cách tâm phần sân khi đối thủ chạm bóng", "m"),
    "K23_prep_lead_ms": ("chuẩn bị vợt trước khi bóng nảy", "ms"),
}
CARD = ("K3_kitchen_arrival_s", "K20_set_at_contact_rate", "K6_transition_dwell_s", "K12_unforced_error_rate",
        "K10_popup_rate", "K8_speedup_win_rate", "K1_serve_in_rate", "K1_serve_depth_m",
        "K1_server_back_at_return_rate", "K2_return_depth_m", "K23_prep_lead_ms")  # fmt: skip  # SPEC 7's MVP order
MEDIAN = frozenset({"K23_prep_lead_ms"})  # SPEC 7 reads these by their median (the card shows it)
OUTCOMES = {"in_play": "trong sân", "winner": "điểm thắng", "error_net": "lỗi lưới", "error_out": "lỗi ra ngoài",
            "fault_two_bounce": "lỗi hai lần nảy", "fault_nvz": "lỗi vùng bếp",
            "error_double_bounce": "bóng nảy hai lần", "unknown": "chưa rõ"}  # fmt: skip
THIRD = {"drop": "bỏ nhỏ", "drive": "đánh mạnh", "lob": "lốp bóng", "other": "khác"}


def name(key: str) -> str:
    return KPI.get(key, (key, ""))[0]


def fmt(key: str, value) -> str:
    unit = KPI.get(key, ("", ""))[1]
    if unit == "%":
        return pct(value)
    return num(value, 0 if unit == "ms" else 1 if unit == "s" else 2, unit)


def block_value(block) -> tuple:
    """A KPI block's value and n (SPEC v2.19): `value` and `den` of a rate, else `mean` and `n` of a distribution."""
    if not isinstance(block, dict):
        return None, 0
    if "value" in block:
        return block.get("value"), int(block.get("den") or 0)
    if "mean" in block:
        return block.get("mean"), int(block.get("n") or 0)
    return None, 0


SHOWN = {  # SPEC v2.20: what an item's linked moments show (its KPI's `evidence`, metrics.json)
    "K1_serve_in_rate": "các cú giao hỏng", "K8_speedup_win_rate": "các cú tăng tốc mà đội thua pha",
    "K1_server_back_at_return_rate": "lúc đối thủ trả giao mà người giao đã vào trong vạch cuối",
    "K10_popup_rate": "các bóng bổng", "K12_unforced_error_rate": "các lỗi tự mắc",
    "K20_set_at_contact_rate": "lúc đối thủ chạm bóng mà chân còn di chuyển",
    "K1_serve_depth_m": "các cú giao, nông nhất trước", "K2_return_depth_m": "các cú trả giao, nông nhất trước",
    "K3_kitchen_arrival_s": "các lần lên vạch bếp, không lên rồi chậm nhất trước",
    "K6_transition_dwell_s": "các pha ở vùng chuyển tiếp lâu nhất, từ lúc bắt đầu đoạn dài nhất",
}  # fmt: skip


def fixes(players: dict, targets: dict, min_n: int, trend: dict | None = None) -> list[tuple]:
    """SPEC v2.19's rule: per player block and target KPI (config order) with a value and n >= min_n, the deviation
    d = (target - v) / scale (higher is better) or (v - target) / scale, rounded to 6 decimals (v2.20); the three
    largest d > 0, ties by the KPI's config order, then the player id. `trend`: (player, KPI) -> his rolling mean,
    which replaces the target (SPEC v2.20). (d, player, KPI, value, n, target) each."""
    order, found, trend = list(targets), [], trend or {}
    for pid in sorted(players):
        for key, t in targets.items():
            v, n = block_value(players[pid].get(key))
            if missing(v) or n < min_n:
                continue
            v, goal = float(v), float(trend.get((pid, key), t["target"]))
            d = round((goal - v) / t["scale"] if t["better"] == "higher" else (v - goal) / t["scale"], 6)
            if d > 0:
                found.append((-d, order.index(key), pid, key, v, n, goal))
    return [(-nd, pid, key, v, n, goal) for nd, _, pid, key, v, n, goal in sorted(found)[:3]]


def moments(run: Run, pid: str, key: str) -> str:
    """The item's first `report.max_clips` evidence moments, linked at the moment, and how many there are; a KPI
    without `evidence` (a coach's target outside SPEC v2.20's ten, an older metrics.json) links its rallies instead."""
    block = run.metrics["players"][pid]
    if key not in (block.get("evidence") or {}):
        video = evidence(block.get("rally_ids", {}).get(key), run.clips, run.k)
        return f" Video: {video}." if video else ""
    ev = block["evidence"][key]
    shown = [moment_link(m, run.clips, measured(key, m)) for m in ev[: run.k]]
    return f" Xem {SHOWN.get(key, 'các lần đo')} ({len(ev)} lần): {', '.join(shown)}." if shown else ""


def measured(key: str, m: dict) -> str:
    """A distribution's moment shows its value (K3's never-arrived: its word); a rate's shows none."""
    if "value" not in m:
        return ""
    if m["value"] is None:
        return "không lên vạch" if key == "K3_kitchen_arrival_s" else "—"
    return fmt(key, m["value"])


def can_sua(run: Run) -> str:
    rep, players = run.rep, run.metrics.get("players", {})
    targets, min_n = dict(rep.targets), int(rep.min_n)
    items = []
    for d, pid, key, v, n, goal in fixes(players, targets, min_n, run.trend):
        sign = "≥" if targets[key]["better"] == "higher" else "≤"
        basis = "trend" if (pid, key) in run.trend else "config"
        whose = f" (trung bình của {esc(run.names.get(pid, pid))} ở các trận trước)" if basis == "trend" else ""
        items.append(
            f'<li class="fix" data-player="{esc(pid)}" data-kpi="{esc(key)}" data-value="{v!r}" data-target="{goal!r}" '
            f'data-basis="{basis}" data-n="{n}" data-d="{d!r}"><strong>{esc(pid)}: {esc(name(key))}</strong> '
            f"{fmt(key, v)} — mục tiêu {sign} {fmt(key, goal)}{whose} (n = {n}, lệch {num(d, 1)} bậc)."
            f"{moments(run, pid, key)}</li>"
        )
    why = ""
    if not targets:
        why = "Chưa có mục tiêu nào (cấu hình <code>report.targets</code>)."
    elif len(items) < 3:
        why = (f"Chỉ {len(items)} chỉ số lệch khỏi mục tiêu với ít nhất {min_n} lần đo: các chỉ số khác đạt mục tiêu "
               "hoặc có quá ít lần đo trong trận này.")  # fmt: skip
    body = f'<ol class="fixes">{"".join(items)}</ol>' if items else ""
    body += f'<p class="muted">{why}</p>' if why else ""
    body += ('<p class="note">Ba chỉ số lệch xa mục tiêu nhất (độ lệch tính theo bậc của từng chỉ số). Mục tiêu là mốc '
             "khởi đầu của dự án, theo hướng của sách huấn luyện; huấn luyện viên đặt lại trong "
             "<code>report.targets</code>; với cầu thủ có tên và ít nhất 3 trận trước, mục tiêu là trung bình của "
             "chính cầu thủ đó. Mỗi mục mở video đúng lúc của lần đo: các lần hỏng, hoặc các lần kém nhất "
             "trước. Một số đo sát vạch trong sai số của nó không bị tính là lỗi: bóng bổng sát mốc chiều cao là chưa "
             "rõ và không tính; người giao đứng sát vạch cuối được tính là còn sau vạch.</p>")  # fmt: skip
    return section("can-sua", "3 điều cần sửa", body)


def side(team) -> str:
    """A team's colour variable (`line` grey for none)."""
    return {"A": "a", "B": "b"}.get(team_of(team), "line")


def corrected(run: Run) -> set[int]:
    return {int(op["rally_id"]) for op in run.corrections if op.get("op") == "score"}


def tom_tat(run: Run) -> str:
    score, match = run.metrics.get("score", {}), run.metrics.get("match", {})
    final = score.get("final") or [None, None]
    r = run.rallies
    flags = [json.loads(f) if isinstance(f, str) else [] for f in r.get("review_flags", pd.Series(dtype=object))]
    mismatch = sum("score_mismatch" in f for f in flags)
    fixed = corrected(run)
    body = (f'<p>Số pha bóng: <strong>{num((match.get("n_rallies") or {}).get("count"))}</strong> · Tỉ số cuối '
            f'(ước tính): <strong><span class="a">A {num(final[0])}</span> – <span class="b">{num(final[1])} B'
            "</span></strong></p>")  # fmt: skip
    body += (f'<p id="score-note" class="note warn">Tỉ số là <strong>ước tính</strong> từ video, chưa phải tỉ số chính '
             f"thức: nó có thể lệch bảng điểm thật; {mismatch} / {len(r)} pha bị đánh dấu tỉ số không khớp. Pha có tỉ "
             f"số đã sửa tay ghi «đã sửa» ({len(fixed)} pha).</p>")  # fmt: skip
    if len(r):
        w, n = 100.0 / len(r), len(r)
        cells = "".join(
            f'<rect x="{i * w:.3f}" y="0" width="{w * 0.9:.3f}" height="10" style="fill:var(--{side(x.winner_team)})">'
            f"<title>Pha {int(x.rally_id)}: tỉ số sau {'—' if missing(x.score_after) else esc(x.score_after)} "
            f"({'đã sửa' if int(x.rally_id) in fixed else 'ước tính'})</title></rect>"
            for i, x in enumerate(r.itertuples())
        )
        body += (f'<h3>Diễn biến ({n} pha; màu = đội thắng pha, xám = chưa rõ)</h3><svg viewBox="0 0 100 10" '
                 'preserveAspectRatio="none" style="height:24px" role="img" aria-label="Đội thắng từng pha">'
                 f"{cells}</svg>")  # fmt: skip
        steps = [x for i, x in enumerate(r.itertuples()) if (i + 1) % 10 == 0 or i == n - 1]  # every 10th, the last
        body += ('<p class="muted">Tỉ số (ước tính) sau pha ' + " · ".join(f"{int(x.rally_id)}: "
                 f"{'—' if missing(x.score_after) else esc(x.score_after)}" for x in steps)
                 + '; từng pha ở <a href="#pha-bong">Danh sách pha bóng</a>.</p>')  # fmt: skip
    games = [tr([str(i + 1), f"{num(g['final'].get('A'))} – {num(g['final'].get('B'))}",
                 "xong" if g.get("complete") else "chưa xong", esc(g.get("winner") or "—")])
             for i, g in enumerate(score.get("games") or [])]  # fmt: skip
    body += table(["Ván", "Tỉ số (ước tính)", "Trạng thái", "Đội thắng"], games)
    rows = [tr([f"Đội {esc(t)}", pct(b.get("K24_points_won_on_serve", {}).get("value")),
                pct(b.get("K24_points_won_on_return", {}).get("value")), num(b.get("K24_side_outs", {}).get("count")),
                num(b.get("K7_dinks_per_rally", {}).get("mean"), 1)])
            for t, b in run.metrics.get("teams", {}).items()]  # fmt: skip
    body += "<h3>Theo đội</h3>" + table(["Đội", "Thắng điểm khi giao", "Thắng điểm khi trả giao", "Mất giao",
                                          "Dink mỗi pha"], rows)  # fmt: skip
    return section("tom-tat", "Tóm tắt trận đấu", body)


def cau_thu(run: Run) -> str:
    targets, k = dict(run.rep.targets), run.k
    cards = []
    for pid, b in sorted(run.metrics.get("players", {}).items()):
        rows = []
        for key in CARD:
            v, n = block_value(b.get(key))
            v = (b.get(key) or {}).get("median") if key in MEDIAN else v
            t, mean = targets.get(key), run.trend.get((pid, key))  # SPEC 5.10: his rolling mean, where he has one
            aim = None if t is None else t["target"] if mean is None else mean
            goal = "" if t is None else f"{'≥' if t['better'] == 'higher' else '≤'} {fmt(key, aim)}"
            goal += "" if mean is None or t is None else "<small>TB các trận trước</small>"
            video = evidence(b.get("rally_ids", {}).get(key), run.clips, k)
            rows.append(tr([esc(name(key)) + (f"<small>{video}</small>" if video else ""), fmt(key, v), str(n), goal]))
        known = [v for v in ((b.get("K11_error_counts") or {}).get("counts") or {}).values() if v is not None]
        errors = num(sum(known) if known else None)  # null counts: no rally was decoded
        cols = '<col><col class="v"><col class="n"><col class="t">'  # SPEC v2.20: value, n and target always seen
        cards.append(f'<div class="card"><h3>{esc(pid)}</h3><p class="muted">Lỗi: {errors} · Điểm thắng trực tiếp: '
                     f'{num((b.get("K13_winners") or {}).get("count"))}</p>'
                     + table(["Chỉ số (video)", "Giá trị", "n", "Mục tiêu"], rows, cols) + "</div>")  # fmt: skip
    return section("cau-thu", "Thẻ cầu thủ", f'<div class="grid">{"".join(cards)}</div>')


def doi_hinh(run: Run) -> str:
    k, teams = run.k, run.metrics.get("teams", {})
    rows = []
    for t, b in sorted(teams.items()):
        line, split, apart = (
            b.get("K4_line_first_rate", {}),
            b.get("K19_split_rate", {}),
            b.get("K18_partner_distance_m", {}),
        )
        ids = b.get("rally_ids", {})
        rows.append(tr([f"Đội {esc(t)}", f"{pct(line.get('value'))} ({num(line.get('num'))}/{num(line.get('den'))})",
                        num(apart.get("mean"), 2, "m"), pct(apart.get("pct_time_2_4m")),
                        f"{pct(split.get('value'))} ({num(split.get('num'))}/{num(split.get('den'))})",
                        evidence(ids.get("K19_split_rate"), run.clips, k)]))  # fmt: skip
    body = table(["Đội", "Lên vạch bếp trước đối thủ", "Khoảng cách đồng đội", "Thời gian cách 2–4 m",
                  "Lệch hàng khi đối thủ chạm bóng", "Video (lệch hàng)"], rows)  # fmt: skip
    rows = []
    for pid, b in sorted(run.metrics.get("players", {}).items()):
        arrive, dwell, centre = (
            b.get("K3_kitchen_arrival_s", {}),
            b.get("K6_transition_dwell_s", {}),
            b.get("K21_center_recovery_m", {}),
        )
        rows.append(tr([esc(pid), f"{num(arrive.get('mean'), 1, 's')} (n = {num(arrive.get('n'))}, không lên: "
                        f"{num(arrive.get('n_never'))})", num(dwell.get("mean"), 1, "s"),
                        pct(dwell.get("pct_at_opp_contact")), pct(b.get("K20_set_at_contact_rate", {}).get("value")),
                        num(centre.get("mean"), 2, "m"), evidence(b.get("rally_ids", {}).get("K3_kitchen_arrival_s"),
                                                                  run.clips, k)]))  # fmt: skip
    body += "<h3>Từng người chơi</h3>" + table(["Người chơi", "Lên vạch bếp", "Ở vùng chuyển tiếp mỗi pha",
                                                 "Ở vùng chuyển tiếp khi đối thủ chạm bóng", "Chân đứng yên",
                                                 "Cách tâm phần sân", "Video (lên vạch)"], rows)  # fmt: skip
    return section("doi-hinh", "Vị trí đội hình", body)


def mix(block: dict) -> str:
    """A third-shot mix: each known type's share and count."""
    counts, share = block.get("counts", {}), block.get("pct", {})
    shown = [f"{THIRD[t]} {pct(share.get(t))} ({num(counts.get(t, 0))})" for t in THIRD if counts.get(t)]
    unknown = counts.get("unknown", 0)
    return ", ".join(shown) + (f"; chưa rõ {num(unknown)}" if unknown else "") if shown or unknown else "—"


def cu_danh(run: Run) -> str:
    s, k = run.shots, run.k
    body = ""
    if len(s) and "player_id" in s:
        kinds = pd.crosstab(s.player_id, s.shot_type.fillna("unknown"))
        cols = [c for c in SHOT_TYPES if c in kinds.columns]
        rows = [tr([esc(p), *[str(int(kinds.at[p, c])) for c in cols]]) for p in kinds.index]
        body += "<h3>Loại cú đánh</h3>" + table(["Người chơi", *[SHOT_TYPES[c] for c in cols]], rows)
        ends = pd.crosstab(s.player_id, s.outcome.fillna("unknown"))
        cols = [c for c in OUTCOMES if c in ends.columns]
        rows = [tr([esc(p), *[str(int(ends.at[p, c])) for c in cols]]) for p in ends.index]
        body += "<h3>Kết quả cú đánh</h3>" + table(["Người chơi", *[OUTCOMES[c] for c in cols]], rows)
    rows = []
    for t, b in sorted(run.metrics.get("teams", {}).items()):
        third = b.get("K5_third_shot_mix") or {}
        line = third.get("by_receivers_at_line") or {}
        wins = ", ".join(f"{THIRD[x]} {pct(w.get('value'))} ({num(w.get('num', 0))}/{num(w.get('den', 0))})"
                         for x, w in (third.get("win_rate") or {}).items() if x in THIRD and w.get("den"))  # fmt: skip
        video = evidence(b.get("rally_ids", {}).get("K5_third_shot_mix"), run.clips, k)
        rows.append(tr([f"Đội {esc(t)}", mix(third), mix(line.get("false") or {}), mix(line.get("true") or {}),
                        wins or "—", video]))  # fmt: skip
    head = ["Đội", "Tất cả", "Đối thủ còn ở cuối sân", "Đối thủ đã lên vạch bếp", "Thắng pha theo loại", "Video"]
    body += ("<h3>Cú thứ ba (đội giao bóng)</h3>" + table(head, rows)
             + '<p class="muted">Sách khuyên: đối thủ còn ở cuối sân thì ưu tiên đánh mạnh; cả hai đã lên vạch bếp '
             "thì ưu tiên bỏ nhỏ (AoP tr. 102–106).</p>")  # fmt: skip
    return section("cu-danh", "Cú đánh và kết quả", body)


FIRST = (can_sua, tom_tat, cau_thu, doi_hinh, cu_danh)
