"""The report's first sections (SPEC 5.10 v2.19, v2.21, v2.25 — the owner's design): the match summary (the trust
line first, the score, the rally strip, the teams' bars), "3 điều cần sửa" as cards with "Cách chọn 3 điều này",
"Điều đang làm tốt", the player cards (a status, a bullet graph and a definition per target KPI, then "Cách đo"), team
positioning and shots. Each reads metrics.json's blocks (SPEC 7) and the tables as they are."""

from __future__ import annotations

import json

import pandas as pd

from ..metrics.shot_kpis import SOFT_BEFORE
from ..technique.keyframes import SHOT_TYPES
from . import html, player
from .html import Run, bars, detail, esc, evidence, missing, moment_link, num, pct, section, share, table, team_of, tr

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
WORDS = {  # SPEC v2.21, the KPI in plain words: as a fix, as a strength, what its n counts, the gap's word (lower better)
    "K3_kitchen_arrival_s": ("Lên vạch bếp chậm", "Lên vạch bếp nhanh", "lần", "chậm hơn"),
    "K20_set_at_contact_rate": ("Chưa đứng vững khi đối thủ chạm bóng", "Đứng vững khi đối thủ chạm bóng", "lần", ""),
    "K12_unforced_error_rate": ("Lỗi tự đánh hỏng", "Ít lỗi tự đánh hỏng", "cú", "nhiều hơn"),
    "K10_popup_rate": ("Bóng bổng cho đối thủ đập", "Ít bóng bổng", "cú", "nhiều hơn"),
    "K8_speedup_win_rate": ("Tăng tốc mà thua pha", "Tăng tốc thắng pha", "cú", ""),
    "K1_serve_in_rate": ("Giao bóng hỏng", "Giao bóng vào sân", "cú giao", ""),
    "K1_serve_depth_m": ("Giao bóng nông", "Giao bóng sâu", "cú giao", "xa vạch cuối hơn"),
    "K1_server_back_at_return_rate": ("Giao xong vào sân quá sớm", "Giao xong vẫn ở sau vạch cuối", "lần giao", ""),
    "K2_return_depth_m": ("Trả giao nông", "Trả giao sâu", "cú trả giao", "xa vạch cuối hơn"),
    "K6_transition_dwell_s": ("Đứng lâu ở vùng chuyển tiếp", "Ít đứng ở vùng chuyển tiếp", "pha", "dài hơn"),
}
DEFINE = {  # the KPI's one-line definition (a card row's `title`), with the config's own numbers
    "K3_kitchen_arrival_s": "Từ cú trả giao (người trả giao) hay cú thứ ba của đội (cả hai người) đến lúc chân tới sát "
                            "vạch bếp; pha không lên tới vạch được đếm riêng.",
    "K20_set_at_contact_rate": "Lần đối thủ chạm bóng mà chân đã đứng yên (dưới {set} m/s), trên các lần đo được.",
    "K12_unforced_error_rate": "Cú hỏng sau một cú nhẹ của đối thủ ({soft}), trên mọi cú từ cú trả giao trở đi.",
    "K10_popup_rate": "Cú nhẹ bay qua phần sân đối thủ cao từ {hi} m (đủ để đập); {lo}–{hi} m là chưa rõ, không tính.",
    "K8_speedup_win_rate": "Cú tăng tốc mà đội thắng pha đó, trên các cú tăng tốc ở pha có đội thắng.",
    "K1_serve_in_rate": "Cú giao vào sân, trên các cú giao biết kết quả.",
    "K1_serve_depth_m": "Từ điểm rơi cú giao tới vạch cuối bên nhận: càng nhỏ càng sâu.",
    "K1_server_back_at_return_rate": "Lúc đối thủ trả giao, người giao còn sau vạch cuối (vào trong không quá {back} m).",
    "K2_return_depth_m": "Từ điểm rơi cú trả giao tới vạch cuối bên giao: càng nhỏ càng sâu.",
    "K6_transition_dwell_s": "Giây mỗi pha chân ở giữa vùng chuyển tiếp ({a}–{b} m từ lưới; sát mép, trong sai số, "
                             "không tính).",
}  # fmt: skip
OUTCOMES = {"in_play": "trong sân", "winner": "điểm thắng", "error_net": "lỗi lưới", "error_out": "lỗi ra ngoài",
            "fault_two_bounce": "lỗi hai lần nảy", "fault_nvz": "lỗi vùng bếp",
            "error_double_bounce": "bóng nảy hai lần", "unknown": "chưa rõ"}  # fmt: skip
THIRD = {"drop": "bỏ nhỏ", "drive": "đánh mạnh", "lob": "lốp bóng", "other": "khác"}
SHOWN = {  # SPEC v2.20: what an item's linked moments show (its KPI's `evidence`, metrics.json)
    "K1_serve_in_rate": "các cú giao hỏng", "K8_speedup_win_rate": "các cú tăng tốc mà đội thua pha",
    "K1_server_back_at_return_rate": "lúc đối thủ trả giao mà người giao đã vào trong vạch cuối",
    "K10_popup_rate": "các bóng bổng", "K12_unforced_error_rate": "các lỗi tự mắc",
    "K20_set_at_contact_rate": "lúc đối thủ chạm bóng mà chân còn di chuyển",
    "K1_serve_depth_m": "các cú giao, nông nhất trước", "K2_return_depth_m": "các cú trả giao, nông nhất trước",
    "K3_kitchen_arrival_s": "các lần lên vạch bếp, chậm nhất trước",
    "K6_transition_dwell_s": "các pha ở vùng chuyển tiếp lâu nhất, từ lúc bắt đầu đoạn dài nhất",
}  # fmt: skip
METHOD = ("Ba chỉ số xa mục tiêu nhất, so theo thang của từng chỉ số (một mức lệch mà huấn luyện viên sẽ sửa); chỉ "
          "tính chỉ số có từ {min_n} lần đo. Mục tiêu là mốc khởi đầu của dự án theo sách huấn luyện; huấn luyện viên đặt "
          "lại trong <code>report.targets</code>, và với cầu thủ có tên qua ít nhất 3 trận trước, mục tiêu là trung bình "
          "của chính cầu thủ đó. Mỗi nút mở video đúng lúc của lần đo: các lần hỏng, hoặc các lần kém nhất trước. Một số "
          "đo sát vạch, trong sai số, không bị tính là lỗi: bóng bổng sát mốc chiều cao, người giao đứng sát vạch cuối, "
          "chân sát mép vùng chuyển tiếp.")  # fmt: skip


def name(key: str) -> str:
    return KPI.get(key, (key, ""))[0]


def cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def words(key: str) -> tuple:
    """WORDS' row, else the KPI's name for both and "lần" for its n."""
    return WORDS.get(key) or (cap(name(key)), cap(name(key)), "lần", "")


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


def deviation(v: float, goal: float, t: dict) -> float:
    """SPEC v2.19's d, rounded to 6 decimals (v2.20): above 0 short of the target, below 0 better than it."""
    return round((goal - v) / t["scale"] if t["better"] == "higher" else (v - goal) / t["scale"], 6)


def ranked(players: dict, targets: dict, min_n: int, trend: dict | None = None, best: bool = False) -> list[tuple]:
    """SPEC v2.19's rule: per player block and target KPI (config order) with a value and n >= min_n, the three largest
    d > 0 (the fixes) or, `best`, the three most negative d < 0 (v2.21's strengths); ties by the KPI's config order,
    then the player id. `trend`: (player, KPI) -> his rolling mean, which replaces the target (v2.20). (d, player,
    KPI, value, n, target) each."""
    order, found, trend = list(targets), [], trend or {}
    for pid in sorted(players):
        for key, t in targets.items():
            v, n = block_value(players[pid].get(key))
            if missing(v) or n < min_n:
                continue
            goal = float(trend.get((pid, key), t["target"]))
            d = deviation(float(v), goal, t)
            if (d < 0) if best else (d > 0):
                found.append((d if best else -d, order.index(key), pid, key, float(v), n, goal))
    return [(s if best else -s, pid, key, v, n, goal) for s, _, pid, key, v, n, goal in sorted(found)[:3]]


def checked(targets: dict) -> dict:
    """The target rows that may be a fix or a strength: a `verified: false` one never is (SPEC v2.23)."""
    return {k: t for k, t in targets.items() if t.get("verified", True) is not False}


def fixes(players: dict, targets: dict, min_n: int, trend: dict | None = None) -> list[tuple]:
    """The fixes of "3 điều cần sửa" (`ranked` over the `checked` rows)."""
    return ranked(players, checked(targets), min_n, trend)


def aim(key: str, goal: float, better: str) -> str:
    return f"{'≥' if better == 'higher' else '≤'} {fmt(key, goal)}"


def gap(key: str, v: float, goal: float, better: str) -> str:
    """How far from the target, in the KPI's own unit (SPEC v2.21: "dài hơn 1,1 s", "thiếu 41 điểm %"); a gap under
    the unit's last shown digit reads "dưới" that digit, never 0."""
    unit = KPI.get(key, ("", ""))[1]
    diff, step = abs(v - goal), {"%": 0.01, "s": 0.1, "ms": 1.0}.get(unit, 0.01)
    shown = f"{100 * max(diff, step):.0f} điểm %" if unit == "%" else fmt(key, max(diff, step))
    amount = shown if diff >= step / 2 else f"dưới {shown}"
    return f"{'thiếu' if better == 'higher' else words(key)[3] or 'nhiều hơn'} {amount}"


def bullet(key: str, v: float, goal: float, better: str) -> str:
    """SPEC v2.21's bullet graph (Few): the value's bar from zero against the target's tick over two gray bands, the
    lighter one the side that meets the target; a rate on 0-100 %, any other KPI from its lowest number (0 unless
    negative) to twice its target, 1.2 x its value or 1.2 x its span, whichever is largest."""
    lo = min(0.0, v, goal)
    hi = 1.0 if KPI.get(key, ("", ""))[1] == "%" else max(2.0 * goal, 1.2 * v, lo + 1.2 * (max(v, goal) - lo))
    hi = hi if hi > lo else lo + 1.0

    def x(u: float) -> float:
        return max(0.0, min(120.0, 120.0 * (u - lo) / (hi - lo)))

    x0, xv, xt = x(0.0), x(v), x(goal)
    left, right = ("g2", "g1") if better == "lower" else ("g1", "g2")
    label = f"{fmt(key, v)}, mục tiêu {'tối thiểu' if better == 'higher' else 'tối đa'} {fmt(key, goal)}"
    return (f'<svg class="bullet" viewBox="0 0 120 16" preserveAspectRatio="none" role="img" aria-label="{label}">'
            f'<rect class="{left}" width="{xt:.1f}" height="16"/><rect class="{right}" x="{xt:.1f}" '
            f'width="{120 - xt:.1f}" height="16"/><rect class="bar" x="{min(x0, xv):.1f}" y="5" '
            f'width="{abs(xv - x0):.1f}" height="6"/><rect class="tk" x="{max(0.0, xt - 1):.1f}" y="1" width="2" '
            'height="14"/></svg>')  # fmt: skip


def side(team) -> str:
    """A team's colour class (`line` for none)."""
    return {"A": "a", "B": "b"}.get(team_of(team), "line")


def who(run: Run, pid: str) -> str:
    """A fix's or a strength's player: his roster name when it has one (SPEC v2.21), his id and his team."""
    team = team_of(pid[:1])
    label = " · ".join(x for x in (run.names.get(pid), pid, f"đội {team}" if team else "") if x)
    return f'<div class="who {side(team)}">{esc(label)}</div>'


def moments(run: Run, pid: str, key: str) -> str:
    """The item's first `report.max_clips` evidence moments as chips linked at the moment, and what they show; a KPI
    without `evidence` (a coach's target outside SPEC v2.20's ten, an older metrics.json) links its rallies instead."""
    block = run.metrics["players"][pid]
    if key not in (block.get("evidence") or {}):
        video = evidence(block.get("rally_ids", {}).get(key), run.clips, run.k, start=True)
        return f'<div class="moments">Video: {video}.</div>' if video else ""
    ev = block["evidence"][key]
    chips = "".join(moment_link(m, run.clips, measured(key, m)) for m in ev[: run.k])
    shown = SHOWN.get(key, "các lần đo")
    return f'<div class="moments">{chips}</div><p class="hint">Video: {shown} ({len(ev)} lần).</p>' if ev else ""


def measured(key: str, m: dict) -> str:
    """A distribution's moment shows its value; a rate's shows none."""
    if "value" not in m:
        return ""
    return "—" if m["value"] is None else fmt(key, m["value"])


def can_sua(run: Run) -> str:
    targets, min_n, items = dict(run.rep.targets), int(run.rep.min_n), []
    for d, pid, key, v, n, goal in fixes(run.metrics.get("players", {}), targets, min_n, run.trend):
        better, basis = targets[key]["better"], "trend" if (pid, key) in run.trend else "config"
        whose = f" (trung bình của {esc(run.names.get(pid, pid))} ở các trận trước)" if basis == "trend" else ""
        items.append(
            f'<li class="fix" data-player="{esc(pid)}" data-kpi="{esc(key)}" data-value="{v!r}" data-target="{goal!r}" '
            f'data-basis="{basis}" data-n="{n}" data-d="{d!r}">{who(run, pid)}<div class="what">{esc(words(key)[0])}'
            f'</div><div class="num"><b>{fmt(key, v)}</b> mục tiêu {aim(key, goal, better)}{whose} · '
            f'<span class="gaptext">{gap(key, v, goal, better)}</span> · {n} {words(key)[2]}</div>'
            f"{bullet(key, v, goal, better)}{moments(run, pid, key)}{player.button(run, pid, key)}</li>"
        )
    why = ""
    if not targets:
        why = "Chưa có mục tiêu nào (cấu hình <code>report.targets</code>)."
    elif len(items) < 3:  # which of the two reasons, counted per player and target KPI
        blocks = [block_value(b.get(k)) for b in run.metrics.get("players", {}).values() for k in checked(targets)]
        enough = sum(not missing(v) and n >= min_n for v, n in blocks)
        lead = "Không có chỉ số nào" if not items else f"Chỉ {len(items)} chỉ số"
        why = (f"{lead} lệch khỏi mục tiêu với ít nhất {min_n} lần đo. Theo từng cầu thủ: {enough - len(items)} chỉ số "
               f"đạt mục tiêu, {len(blocks) - enough} chỉ số có dưới {min_n} lần đo trong trận này (chưa đủ để kết luận).")  # fmt: skip
    body = f'<ol class="fixes">{"".join(items)}</ol>' if items else ""
    body += f'<p class="hint">{why}</p>' if why else ""
    body += f'<div class="card method"><h3>Cách chọn 3 điều này</h3><p>{METHOD.format(min_n=min_n)}</p></div>'
    return section("can-sua", "3 điều cần sửa", body, framed=False)  # printed on one page with the strengths


def diem_manh(run: Run) -> str:
    """SPEC v2.21: the three most negative d (better than the target: his rolling mean where he has one, as in the
    fixes), over the fixes' blocks, targets and n; a row with `strength: false` (v2.22) or `verified: false` (v2.23)
    is never one."""
    targets, min_n, items = dict(run.rep.targets), int(run.rep.min_n), []
    able = {k: t for k, t in checked(targets).items() if t.get("strength", True) is not False}
    for d, pid, key, v, n, goal in ranked(run.metrics.get("players", {}), able, min_n, run.trend, True):
        mean = " (TB các trận trước)" if (pid, key) in run.trend else ""
        items.append(
            f'<li class="strength" data-player="{esc(pid)}" data-kpi="{esc(key)}" data-value="{v!r}" '
            f'data-target="{goal!r}" data-basis="{"trend" if mean else "config"}" data-n="{n}" data-d="{d!r}">'
            f'{who(run, pid)}<div class="what">{esc(words(key)[1])}</div><div class="num"><b>{fmt(key, v)}</b> mục '
            f"tiêu {aim(key, goal, targets[key]['better'])}{mean} · {n} {words(key)[2]}</div></li>"
        )
    none = f"Chưa có chỉ số nào vượt mục tiêu với ít nhất {min_n} lần đo." if targets else "Chưa có mục tiêu nào."
    body = f'<ul class="strengths">{"".join(items)}</ul>' if items else f'<p class="hint">{none}</p>'
    return section("diem-manh", "Điều đang làm tốt", body, framed=False)


def corrected(run: Run) -> set[int]:
    return {int(op["rally_id"]) for op in run.corrections if op.get("op") == "score"}


def tom_tat(run: Run) -> str:
    """SPEC v2.25 (the prototype's page 2): the trust line first, the score card and the rally strip, by team;
    AC-8.8 single-rally clip: says 'một pha bóng', lists shots & hitters, omits match score."""
    from .html import is_rally_report
    from .sections_maps import END, trust

    if is_rally_report(run):
        r = run.rallies
        n_shots = len(run.shots)
        dur = (
            float(r.t_end.iloc[0] - r.t_start.iloc[0])
            if len(r)
            else float((run.metrics.get("meta") or {}).get("duration_s") or 0.0)
        )
        end_txt = END.get(str(r.end_reason.iloc[0]), str(r.end_reason.iloc[0])) if len(r) else "—"
        rid = int(r.rally_id.iloc[0]) if len(r) else 1
        replay_btn = (
            f' <button type="button" class="replay-btn" data-rally="{rid}">Phát lại 2D/3D</button>'
            if run.has_state
            else ""
        )
        card = (
            f'<div class="card"><h3>Tóm tắt một pha bóng</h3>'
            f"<p>Đoạn clip này là <strong>một pha bóng</strong> (không tính tỉ số trận đấu): "
            f"<strong>{n_shots}</strong> cú đánh · thời lượng <strong>{num(dur, 1, 's')}</strong> · "
            f"kết thúc: {esc(end_txt)}.{replay_btn}</p>"
            '<p class="hint">Các chỉ số cần ít nhất '
            f"{int(run.rep.min_n)} lần đo sẽ để trống («—») và không vào «3 điều cần sửa».</p></div>"
        )
        srows = [
            tr(
                [
                    str(int(s.idx)),
                    f"{num(float(s.t), 2, 's')}",
                    esc(run.names.get(str(s.player_id), str(s.player_id))),
                    esc(SHOT_TYPES.get(str(s.shot_type), str(s.shot_type))),
                    num(s.speed_out, 1, "m/s") if not missing(getattr(s, "speed_out", None)) else "—",
                    num(s.net_clearance_m, 2, "m") if not missing(getattr(s, "net_clearance_m", None)) else "—",
                ]
            )
            for s in run.shots.itertuples()
        ]
        shots_tbl = table(["Cú", "Thời điểm", "Người đánh", "Loại cú", "Tốc độ", "Qua lưới"], srows)
        return section("tom-tat", "Tóm tắt một pha bóng", f"{trust(run)}{card}{shots_tbl}", framed=False)

    score, match = run.metrics.get("score", {}), run.metrics.get("match", {})
    final = score.get("final") or [None, None]
    r = run.rallies.sort_values("t_start", kind="stable") if len(run.rallies) else run.rallies
    flags = [json.loads(f) if isinstance(f, str) else [] for f in r.get("review_flags", pd.Series(dtype=object))]
    mismatch, fixed = sum("score_mismatch" in f for f in flags), corrected(run)
    games = [tr([str(i + 1), f"{num(g['final'].get('A'))} – {num(g['final'].get('B'))}",
                 "xong" if g.get("complete") else "chưa xong", esc(g.get("winner") or "—")])
             for i, g in enumerate(score.get("games") or [])]  # fmt: skip
    left = (f'<div class="card"><p class="score">Số pha bóng: <strong>{num((match.get("n_rallies") or {}).get("count"))}'
            f'</strong> · Tỉ số cuối (ước tính): <span class="big"><span class="a">A {num(final[0])}</span> – <span '
            f'class="b">{num(final[1])} B</span></span></p><p id="score-note" class="note warn">Tỉ số là <strong>ước '
            f"tính</strong> từ video, chưa phải tỉ số chính thức: nó có thể lệch bảng điểm thật; {mismatch} / {len(r)} "
            f"pha bị đánh dấu tỉ số không khớp. Pha có tỉ số đã sửa tay ghi «đã sửa» ({len(fixed)} pha).</p>"
            + table(["Ván", "Tỉ số (ước tính)", "Trạng thái", "Đội thắng"], games) + "</div>")  # fmt: skip
    right = ""
    if len(r):
        cells = "".join(f'<span data-winner="{team_of(x.winner_team) or "none"}" data-rally-id="{int(x.rally_id)}" '
                        f'data-t-start="{float(x.t_start):.2f}" data-t-end="{float(x.t_end):.2f}" '
                        f'title="Pha {int(x.rally_id)}"></span>' for x in r.itertuples())  # fmt: skip
        steps = [
            x for i, x in enumerate(r.itertuples()) if (i + 1) % 10 == 0 or i == len(r) - 1
        ]  # every 10th, the last
        right = (f'<div class="card"><h3>Diễn biến ({len(r)} pha; màu = đội thắng pha, xám = chưa rõ)</h3><div '
                 f'class="strip" role="img" aria-label="Đội thắng từng pha">{cells}</div><p class="legend"><span><i '
                 'class="a"></i>Đội A</span><span><i class="b"></i>Đội B</span><span><i></i>chưa rõ</span></p><p '
                 'class="hint">Tỉ số (ước tính) sau pha ' + " · ".join(f"{int(x.rally_id)}: "
                 f"{'—' if missing(x.score_after) else esc(x.score_after)}" for x in steps)
                 + '; từng pha ở <a href="#pha-bong">Danh sách pha bóng</a>.</p></div>')  # fmt: skip
    teams = sorted(run.metrics.get("teams", {}).items())
    rows = [tr([f"Đội {esc(t)}", pct(b.get("K24_points_won_on_serve", {}).get("value")),
                pct(b.get("K24_points_won_on_return", {}).get("value")), num(b.get("K24_side_outs", {}).get("count")),
                num(b.get("K7_dinks_per_rally", {}).get("mean"), 1)]) for t, b in teams]  # fmt: skip
    won = [bars(title, [(f"Đội {t}", (b.get(key) or {}).get("value"), pct((b.get(key) or {}).get("value")), t)
                        for t, b in teams]) for title, key in (("Thắng điểm khi giao", "K24_points_won_on_serve"),
                                                                ("Thắng điểm khi trả giao", "K24_points_won_on_return"))]  # fmt: skip
    body = (f'{trust(run)}<div class="two">{left}{right}</div><h3>Theo đội</h3><div class="two">{"".join(won)}</div>'
            + table(["Đội", "Thắng điểm khi giao", "Thắng điểm khi trả giao", "Mất giao", "Dink mỗi pha"], rows))  # fmt: skip
    return section("tom-tat", "Tóm tắt trận đấu", body, framed=False)  # #trust before any table (SPEC v2.25)


def define(run: Run, key: str) -> str:
    """The KPI's one-line definition with the config's numbers (DEFINE), else its name."""
    c, m = run.cfg, float(run.cfg.metrics.transition_margin_m)
    h, mg = float(c.shots.popup_height_m), float(c.shots.popup_margin_m)
    line = float(c.zones.nvz_depth_m) + float(c.kitchen.at_line_max_m)
    marks = dict(hi=num(h + mg, 1), lo=num(h - mg, 1), set=num(float(c.metrics.set_max_speed_mps), 1),
                 soft=", ".join(SHOT_TYPES.get(k, k) for k in SOFT_BEFORE),
                 back=num(float(c.metrics.server_back_margin_m), 1), a=num(line + m, 1),
                 b=num(float(c.zones.transition_max_m) - m, 1))  # fmt: skip
    return DEFINE.get(key, cap(name(key))).format(**marks)


def card_row(run: Run, pid: str, key: str, t: dict, block: dict) -> str:
    """SPEC v2.21: a target KPI's row — ok (meets the target), gap (d > 0), na (no value or n < min_n, shown "—"),
    unverified (v2.23: a `verified: false` row, "chưa kiểm chứng" where the graph goes) — with its mark, a bullet graph
    on ok and gap rows, the value, the target and n, the definition as its title."""
    v, n = block_value(block.get(key))
    goal = float(run.trend.get((pid, key), t["target"]))
    na = missing(v) or n < int(run.rep.min_n)
    status = "na" if na else "gap" if deviation(float(v), goal, t) > 0 else "ok"
    status = "unverified" if t.get("verified") is False else status
    graph = bullet(key, float(v), goal, t["better"]) if status in ("ok", "gap") else ""
    graph = '<span class="unv">chưa kiểm chứng</span>' if status == "unverified" else graph
    mean = " TB" if (pid, key) in run.trend else ""
    return (f'<tr data-kpi="{esc(key)}" data-status="{status}" title="{esc(define(run, key))}"><td><span class="mark">'
            f'</span>{esc(cap(name(key)))}</td><td class="g">{graph}</td><td class="v">{"—" if na else fmt(key, v)}</td>'
            f'<td class="n">{aim(key, goal, t["better"])}{mean}<small>{n} {words(key)[2]}</small></td></tr>')  # fmt: skip


def cau_thu(run: Run) -> str:
    targets, cards = dict(run.rep.targets), []
    for pid, b in sorted(run.metrics.get("players", {}).items()):
        rows = "".join(card_row(run, pid, key, t, b) for key, t in targets.items())
        known = [v for v in ((b.get("K11_error_counts") or {}).get("counts") or {}).values() if v is not None]
        errors = num(sum(known) if known else None)  # null counts: no rally was decoded
        head = (f'<span class="{side(pid[:1])}">{esc(run.names[pid])}</span> · {esc(pid)}' if pid in run.names
                else esc(pid))  # fmt: skip
        grid = ('<table class="kpi"><colgroup><col><col class="g"><col class="v"><col class="n"></colgroup>'
                f"<tbody>{rows}</tbody></table>" if rows else '<p class="hint">Chưa có mục tiêu nào.</p>')  # fmt: skip
        cards.append(f'<div class="card" data-player="{esc(pid)}"><h3>{head}</h3><p class="hint">Lỗi: {errors} · '
                     f'Điểm thắng trực tiếp: {num((b.get("K13_winners") or {}).get("count"))}</p>{grid}</div>')  # fmt: skip
    trend = " «TB»: trung bình của chính cầu thủ ở các trận trước." if run.trend else ""
    if len(checked(targets)) < len(targets):  # SPEC v2.23: an unverified row, said once
        trend += " «chưa kiểm chứng»: cách đo chưa được đối chiếu trên video, không tính vào điều cần sửa hay làm tốt."
    legend = (f'<p class="hint"><span class="okc">●</span> đạt mục tiêu · <span class="gapc">●</span> chưa đạt · ○ chưa '
              f"đủ {int(run.rep.min_n)} lần đo («—»). Thanh: vạch đỏ là mục tiêu, thanh đen là số của trận; cột phải: "
              f"mục tiêu và số lần đo.{trend}</p>")  # fmt: skip
    defs = "".join(f'<div class="card"><h4>{esc(cap(name(k)))}</h4><p>{esc(define(run, k))}</p></div>' for k in targets)
    title, grid = (
        '<h3 class="title">Cách đo<span class="sub">Thẻ cầu thủ</span></h3>',
        f'<div class="defs">{defs}</div>',
    )
    how = f'<div class="part">{html.frame(title, grid)}</div>' if defs else ""  # its own page, titled if it goes on
    return section("cau-thu", "Thẻ cầu thủ", legend + f'<div class="cards">{"".join(cards)}</div>', tail=how)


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
    players, cards = sorted(run.metrics.get("players", {}).items()), []
    for key, title in (
        ("K3_kitchen_arrival_s", "Lên vạch bếp"),
        ("K6_transition_dwell_s", "Ở vùng chuyển tiếp mỗi pha"),
    ):
        t = dict(run.rep.targets).get(key)
        vals = [(b.get(key) or {}).get("mean") for _, b in players]
        goal = None if t is None else float(t["target"])
        scaled = share(vals, goal)
        tick = None if goal is None else share([*vals, goal], goal)[-1]  # the target on its bars' own scale
        cards.append(bars(title, [(pid, s, f"<b>{fmt(key, v)}</b>", pid[:1]) for (pid, _), v, s in
                                  zip(players, vals, scaled, strict=True)],
                          f"Mục tiêu {aim(key, goal, t['better'])}" if t else "", tick))  # fmt: skip
    hint = "lên vạch bếp trước đối thủ, khoảng cách đồng đội, vùng chuyển tiếp"
    return detail("doi-hinh", "Vị trí đội hình", hint, f'<div class="two">{"".join(cards)}</div>' + body)


def mix(block: dict) -> str:
    """A third-shot mix: each known type's share and count."""
    counts, part = block.get("counts", {}), block.get("pct", {})
    shown = [f"{THIRD[t]} {pct(part.get(t))} ({num(counts.get(t, 0))})" for t in THIRD if counts.get(t)]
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
    return detail("cu-danh", "Cú đánh và kết quả", "loại cú đánh, kết quả, cú thứ ba", body)


FIRST = (tom_tat, can_sua, diem_manh, cau_thu, doi_hinh, cu_danh)  # SPEC v2.25: the summary first
