"""The report's later sections (SPEC 5.10 v2.19): serve and return depth maps, the error map by zone x type, pop-ups and
speed-ups by height, heatmaps, the rally list, technique keyframes and data quality. Maps are inline SVG top views of
the court drawn from the tables' own points (landings, contacts, the players' ground track)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..geometry import CENTER_X_M, COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M, NVZ_FAR_Y_M, NVZ_NEAR_Y_M
from ..metrics.kpis import ERRORS
from ..metrics.shot_kpis import zone
from ..technique.keyframes import NAMES, VERDICTS, caption
from .html import (
    Run,
    bars,
    clip_link,
    clock,
    detail,
    esc,
    evidence,
    frame,
    missing,
    num,
    pct,
    share,
    stacked,
    table,
    team_of,
    tr,
)
from .sections import corrected, fmt, name

VIEW = (-2.0, -1.5, COURT_LENGTH_M + 4.0, COURT_WIDTH_M + 3.0)  # the court along x (its length), metres
CELL_M = 0.5  # a heatmap cell
MAX_FRAMES = 24  # technique keyframes shown (flagged shots first)
TYPES = {"net": "lưới", "out": "ra ngoài", "two_bounce": "hai lần nảy", "nvz": "vùng bếp"}
TYPE_COLOUR = {"net": "var(--gap)", "out": "var(--bm)", "two_bounce": "var(--a)", "nvz": "var(--ok)"}
ZONES = {"line": "vạch bếp", "transition": "vùng chuyển tiếp", "baseline": "cuối sân"}
END = {"net": "vào lưới", "out": "ra ngoài", "double_bounce": "nảy hai lần", "service_fault": "lỗi giao bóng",
       "fault_nvz": "lỗi vùng bếp", "fault_two_bounce": "lỗi luật hai lần nảy", "winner": "điểm thắng",
       "lost": "mất dấu bóng", "lost_ball": "mất dấu bóng", "clip_end": "hết video", "unknown": "chưa rõ"}  # fmt: skip
FLAGS = {"score_mismatch": "tỉ số không khớp", "low_identity_conf": "nhận diện người chơi yếu",
         "identity_doubt": "nghi nhầm người", "start_from_flight": "bắt đầu suy từ đường bay",
         "uncertain_line_call": "bóng sát vạch", "inferred": "pha suy ra, không thấy trong video",
         "manual_correction": "đã sửa tay", "calibration_unlocked": "camera chưa khoá",
         "server_from_position": "người giao suy từ vị trí"}  # fmt: skip


def court(marks: str, label: str) -> str:
    """A top view of the court (its length across) with `marks` (SVG in court metres: x along the length)."""
    w, length = COURT_WIDTH_M, COURT_LENGTH_M
    lines = [(0, 0, length, 0), (0, w, length, w), (0, 0, 0, w), (length, 0, length, w),
             (NVZ_NEAR_Y_M, 0, NVZ_NEAR_Y_M, w), (NVZ_FAR_Y_M, 0, NVZ_FAR_Y_M, w),
             (0, CENTER_X_M, NVZ_NEAR_Y_M, CENTER_X_M), (NVZ_FAR_Y_M, CENTER_X_M, length, CENTER_X_M)]  # fmt: skip
    drawn = "".join(f'<line x1="{a}" y1="{b}" x2="{c}" y2="{d}"/>' for a, b, c, d in lines)
    return (f'<svg viewBox="{" ".join(map(str, VIEW))}" role="img" aria-label="{esc(label)}">'
            f'<rect x="0" y="0" width="{length}" height="{w}" style="fill:var(--court)"/><g style="stroke:var(--ink)" '
            f'stroke-width="0.04" opacity="0.6">{drawn}</g><line x1="{NET_Y_M}" y1="-0.3" x2="{NET_Y_M}" '
            f'y2="{w + 0.3}" style="stroke:var(--ink)" stroke-width="0.09"/>{marks}</svg>')  # fmt: skip


def dot(x: float, y: float, colour: str, title: str, r: float = 0.16) -> str:
    return (f'<circle cx="{y:.2f}" cy="{x:.2f}" r="{r}" style="fill:{colour}" fill-opacity="0.8"><title>{esc(title)}'
            "</title></circle>")  # fmt: skip


def team_colour(team) -> str:
    return {"A": "var(--a)", "B": "var(--bm)"}.get(team_of(team), "var(--muted)")


def landings(shots: pd.DataFrame, idx: int) -> str:
    s = shots[(shots.idx == idx)].dropna(subset=["landing_x", "landing_y"]) if len(shots) else shots
    return "".join(dot(r.landing_x, r.landing_y, team_colour(r.team), f"Pha {int(r.rally_id)} · {r.player_id}")
                   for r in s.itertuples())  # fmt: skip


def giao_tra(run: Run) -> str:
    k = run.k
    maps = "".join(f'<div class="card"><h3>{t}</h3>{court(landings(run.shots, i), t)}</div>'
                   for i, t in ((1, "Điểm rơi giao bóng"), (2, "Điểm rơi trả giao bóng")))  # fmt: skip
    rows = []
    for pid, b in sorted(run.metrics.get("players", {}).items()):
        serve, ret = b.get("K1_serve_depth_m", {}), b.get("K2_return_depth_m", {})
        served, back = (b.get(x, {}).get("value") for x in ("K1_serve_in_rate", "K1_server_back_at_return_rate"))
        rows.append(tr([esc(pid), f"{fmt('K1_serve_depth_m', serve.get('mean'))} (n = {num(serve.get('n'))})",
                        pct(serve.get("pct_within_1_5m")), fmt("K1_serve_in_rate", served),
                        fmt("K1_server_back_at_return_rate", back),
                        f"{fmt('K2_return_depth_m', ret.get('mean'))} (n = {num(ret.get('n'))})",
                        evidence(b.get("rally_ids", {}).get("K1_serve_depth_m"), run.clips, k)]))  # fmt: skip
    body = (f'<div class="two">{maps}</div><p class="hint">Màu: <span class="a">đội A</span>, <span class="b">đội B'
            "</span>. Độ sâu = khoảng cách từ điểm rơi tới vạch cuối sân bên nhận (càng nhỏ càng sâu). Người giao "
            f"«còn sau vạch cuối» khi chân không vào quá {num(float(run.cfg.metrics.server_back_margin_m), 1, 'm')} "
            "trong vạch (sai số của vị trí chân).</p>")  # fmt: skip
    body += table(["Người chơi", "Độ sâu giao bóng", "Trong 1,5 m", "Giao vào sân", "Còn sau vạch cuối khi trả giao",
                   "Độ sâu trả giao", "Video (giao bóng)"], rows)  # fmt: skip
    return detail("giao-tra", "Giao bóng và trả giao bóng", "điểm rơi và độ sâu giao bóng, trả giao", body)


def loi(run: Run) -> str:
    s, k = run.shots, run.k
    errors = s[s.outcome.isin(list(ERRORS))].assign(kind=lambda e: e.outcome.map(ERRORS)) if len(s) else s
    if len(errors):
        errors = errors.assign(zone=zone(errors.contact_y, run.cfg))
    marks = "".join(dot(r.contact_x, r.contact_y, TYPE_COLOUR[r.kind], f"Pha {int(r.rally_id)} · {r.player_id} · lỗi "
                        f"{TYPES[r.kind]}") for r in errors.itertuples()
                    if not missing(r.contact_x) and not missing(r.contact_y))  # fmt: skip
    legend = " · ".join(f'<span style="color:{TYPE_COLOUR[t]}">●</span> {v}' for t, v in TYPES.items())
    rows, own = [], []
    for pid, b in sorted(run.metrics.get("players", {}).items()):
        mine = errors[errors.player_id == pid] if len(errors) else errors
        for z, zname in ZONES.items():
            here = mine[mine.zone == z] if len(mine) else mine
            rows.append(tr([esc(pid), zname, *[str(int((here.kind == t).sum())) if len(here) else "0" for t in TYPES]]))
        unforced, ids = b.get("K12_unforced_error_rate", {}), b.get("rally_ids", {})
        rate = f"{pct(unforced.get('value'))} ({num(unforced.get('num'))}/{num(unforced.get('den'))})"
        own.append(tr([esc(pid), rate, evidence(ids.get("K11_error_counts"), run.clips, k)]))
    left = (f'<div class="card"><div class="map">{court(marks, "Bản đồ lỗi")}</div><p class="hint">Điểm chạm bóng của '
            f"các cú lỗi: {legend}. Vùng theo vị trí chạm bóng (cú lỗi không rõ vị trí không vào bảng).</p>"
            + table(["Người chơi", "Lỗi tự mắc (sau bóng nhẹ)", "Video (lỗi)"], own) + "</div>")  # fmt: skip
    right = f'<div class="card">{table(["Người chơi", "Vùng", *TYPES.values()], rows)}</div>'
    return detail("loi", "Bản đồ lỗi", "lỗi theo vùng và loại, lỗi tự mắc", f'<div class="two">{left}{right}</div>')


def bong_bong(run: Run) -> str:
    k, rows, players = run.k, [], sorted(run.metrics.get("players", {}).items())
    pops = [(pid, (b.get("K10_popup_rate") or {})) for pid, b in players]
    nets = [((b.get("K14_net_clearance_m") or {}).get("soft") or {}).get("mean") for _, b in players]
    cards = (bars("Bóng bổng / cú nhẹ", [(pid, p.get("value"), f"<b>{pct(p.get('value'))} ({num(p.get('num'))}/"
                                          f"{num(p.get('den'))})</b>", pid[:1]) for pid, p in pops])
             + bars("Qua lưới (cú nhẹ)", [(pid, s, f"<b>{num(v, 2, 'm')}</b>", pid[:1]) for (pid, _), v, s in
                                         zip(players, nets, share(nets), strict=True)]))  # fmt: skip
    for pid, b in players:
        pop, conv, win = (b.get(x, {}) for x in ("K10_popup_rate", "K10_popup_converted_rate", "K8_speedup_win_rate"))
        height = (b.get("K8_speedup_by_height") or {}).get("counts", {})
        clear = b.get("K14_net_clearance_m") or {}
        rows.append(tr([esc(pid), f"{pct(pop.get('value'))} ({num(pop.get('num'))}/{num(pop.get('den'))})",
                        pct(conv.get("value")), evidence(b.get("rally_ids", {}).get("K10_popup_rate"), run.clips, k),
                        num((b.get("K8_speedup_count") or {}).get("count")),
                        f"{num(height.get('above'))} / {num(height.get('below'))}",
                        f"{pct(win.get('value'))} ({num(win.get('num'))}/{num(win.get('den'))})",
                        evidence(b.get("rally_ids", {}).get("K8_speedup_count"), run.clips, k),
                        num((clear.get("soft") or {}).get("mean"), 2, "m")]))  # fmt: skip
    body = f'<div class="two">{cards}</div>' + table(["Người chơi", "Bóng bổng / cú nhẹ", "Bị tấn công thành điểm",
                                                      "Video (bóng bổng)", "Tăng tốc", "Trên / dưới mép lưới",
                                                      "Thắng khi tăng tốc", "Video (tăng tốc)", "Qua lưới (cú nhẹ)"],
                                                     rows)  # fmt: skip
    h, mg = float(run.cfg.shots.popup_height_m), float(run.cfg.shots.popup_margin_m)
    body += ('<p class="hint">Bóng bổng: bóng tới đối thủ đủ cao để tấn công, kể cả cú dink nảy cao (AoP tr. 57, 87): '
             f"cao từ {num(h + mg, 1, 'm')} trên phần sân đối thủ; dưới {num(h - mg, 1, 'm')} là không bổng; ở giữa "
             "là chưa rõ (trong sai số của đường bay) và không tính. Chỉ tăng tốc bóng cao hơn mép lưới (AoP tr. 46, "
             "89).</p>")  # fmt: skip
    return detail("bong-bong-tang-toc", "Bóng bổng và tăng tốc", "bóng bổng, tăng tốc, độ cao qua lưới", body)


def heat(points: np.ndarray, colour: str) -> str:
    """The share of the player's in-rally ground points per CELL_M cell, as cell opacity."""
    xs = np.arange(VIEW[1], VIEW[1] + VIEW[3] + CELL_M, CELL_M)
    ys = np.arange(VIEW[0], VIEW[0] + VIEW[2] + CELL_M, CELL_M)
    counts, _, _ = np.histogram2d(points[:, 0], points[:, 1], bins=[xs, ys])
    top = counts.max() if counts.size else 0
    cells = [f'<rect x="{ys[j]:.2f}" y="{xs[i]:.2f}" width="{CELL_M}" height="{CELL_M}" style="fill:{colour}" '
             f'fill-opacity="{0.9 * counts[i, j] / top:.2f}"/>'
             for i, j in zip(*np.nonzero(counts), strict=True)]  # fmt: skip
    return "".join(cells)


def ban_do_nhiet(run: Run) -> str:
    p, r = run.players, run.rallies
    cards = []
    if len(p) and len(r) and {"x", "y"} <= set(p.columns):
        live = np.zeros(len(p), bool)
        t = p.t.to_numpy(float)
        for a, b in zip(r.t_start.astype(float), r.t_end.astype(float), strict=True):
            live |= (t >= a) & (t <= b)
        inside = p[live].dropna(subset=["x", "y"])
        for pid, g in sorted(inside.groupby("player_id")):
            pts = g[["x", "y"]].to_numpy(float)
            team = g.team.iloc[0] if "team" in g else None
            drawn = court(heat(pts, team_colour(team)), f"Bản đồ nhiệt {pid}")
            cards.append(f'<div class="card"><h3>{esc(pid)}</h3>{drawn}'
                         f'<p class="hint">{len(pts)} khung hình trong pha bóng.</p></div>')  # fmt: skip
    body = f'<div class="two">{"".join(cards)}</div>' if cards else '<p class="muted">Không có dữ liệu.</p>'
    return detail("ban-do-nhiet", "Bản đồ nhiệt", "nơi mỗi người đứng trong các pha bóng", body + '<p class="muted">Màu đậm: nơi người chơi đứng nhiều nhất '
                   f"trong các pha bóng (ô {num(CELL_M, 1)} m).</p>")  # fmt: skip


def pha_bong(run: Run) -> str:
    fixed, rows = corrected(run), []
    for x in run.rallies.itertuples():
        rid = int(x.rally_id)
        if rid in run.clips:
            if run.clips[rid].get("file"):
                video = f"{clip_link(rid, run.clips, text='gốc')} · {clip_link(rid, run.clips, True, 'có lớp phủ')}"
            else:
                video = clip_link(rid, run.clips, text="xem pha")
        else:
            video = "—"
        if rid in run.film.get("t", {}):  # SPEC v2.22: the rally's chapter of the film
            t = run.film["t"][rid]
            video += f' · <a href="xem_ca_tran.mp4#t={t:.1f}">trong phim {clock(t)}</a>'
        if run.has_state:
            sep = " · " if video != "—" else ""
            base = "" if video == "—" else video
            video = f'{base}{sep}<button type="button" class="replay-btn" data-rally="{rid}">2D/3D</button>'
        score = (
            f"{esc(x.score_after) if not missing(x.score_after) else '—'} ({'đã sửa' if rid in fixed else 'ước tính'})"
        )
        rows.append(tr([str(rid), clock(x.t_start), num(float(x.t_end) - float(x.t_start), 1, "s"),
                        esc(x.server_id) if not missing(x.server_id) else "—",
                        "—" if missing(x.n_shots) else str(int(x.n_shots)),
                        "—" if missing(x.winner_team) else esc(x.winner_team),
                        END.get(str(x.end_reason), esc(x.end_reason)), score, video],
                       f' data-rally-id="{rid}"'))  # fmt: skip
    body = table(["#", "Bắt đầu", "Dài", "Giao", "Số cú", "Đội thắng", "Kết thúc", "Tỉ số sau", "Video"], rows)
    return detail("pha-bong", "Danh sách pha bóng", f"{len(rows)} pha, video gốc và video có lớp phủ", body)


def ky_thuat(run: Run) -> str:
    t, rows, players = run.technique, [], sorted(run.metrics.get("players", {}).items())
    for pid, b in players:
        checks = b.get("K22_technique") or {}
        counts = [(checks.get(x) or {}).get("counts") or {} for x in NAMES]  # null counts: no technique table
        cells = [" / ".join(num(c.get(v)) for v in VERDICTS) for c in counts]
        rows.append(tr([esc(pid), *cells, fmt("K23_prep_lead_ms", (b.get("K23_prep_lead_ms") or {}).get("median"))]))
    raw = {x: [((b.get("K22_technique") or {}).get(x) or {}).get("counts") or {} for _, b in players] for x in NAMES}
    known = [x for x in NAMES if any(c.get(v) is not None for c in raw[x] for v in VERDICTS)]  # null: no chart
    got = {x: [[int(c.get(v) or 0) for v in VERDICTS] for c in raw[x]] for x in known}
    top = sorted(known, key=lambda x: -sum(c[0] + c[1] for c in got[x]))[:2]  # the two most decided checks
    charts = "".join(stacked(NAMES[x], [(pid, c, f"<b>{' / '.join(map(str, c))}</b>") for (pid, _), c in
                                        zip(players, got[x], strict=True)]) for x in top)  # fmt: skip
    legend = "".join(
        f'<span><i class="{c}"></i>{esc(v)}</span>'
        for c, v in zip(("ok", "flag", "s3"), VERDICTS.values(), strict=True)
    )
    body = f'<div class="two">{charts}</div><p class="legend">{legend}</p>' if charts else ""
    body += (table(["Người chơi", *NAMES.values(), name("K23_prep_lead_ms")], rows)
             + f'<p class="hint">Mỗi ô: {" / ".join(VERDICTS.values())} (số cú).</p>')  # fmt: skip
    shown = t.dropna(subset=["keyframe_path"]) if len(t) and "keyframe_path" in t else t.iloc[:0]
    figures = []
    if len(shown) and len(run.shots):
        shots = run.shots.set_index("shot_id")
        flagged = shown.groupby("shot_id").verdict.apply(lambda v: (v == "flag").any())  # by shot id
        order = flagged.sort_values(ascending=False, kind="stable")  # flagged first, then by shot id
        fastest = float(run.cfg.qc.max_player_speed_mps)
        for sid in list(order.index)[:MAX_FRAMES]:
            rows_of, shot = shown[shown.shot_id == sid], shots.loc[sid] if sid in shots.index else None
            lines = caption(int(sid), str(rows_of.player_id.iloc[0]), str(getattr(shot, "shot_type", "unknown")),
                            rows_of, fastest)  # fmt: skip
            img = f'<img src="{esc(rows_of.keyframe_path.iloc[0])}" loading="lazy" alt="{esc(lines[0])}">'
            rid = None if shot is None or missing(shot.rally_id) else int(shot.rally_id)
            if rid is None or rid not in run.clips:
                link = img
            elif run.clips[rid].get("file"):
                link = f'<a href="{esc(run.clips[rid]["file"])}">{img}</a>'
            else:
                link = f'<a href="#state-stage" data-seek-t="{float(shot.t):.2f}" data-rally="{rid}">{img}</a>'
            figures.append(f'<figure class="card">{link}<figcaption><b>{esc(lines[0])}</b>'
                           f"{'<br>'.join(esc(x) for x in lines[1:])}</figcaption></figure>")  # fmt: skip
    body += ('<p class="hint">«chưa rõ»: camera không thấy đủ để kết luận (ví dụ góc camera thấp không đọc được độ '
             "gập gối); «—»: giá trị ngoài khoảng cơ thể làm được.</p>")  # fmt: skip
    title = f'<h3 class="title">Khung hình kỹ thuật ({len(figures)} cú; cú cần sửa trước)</h3>'
    grid = '<div class="grid">' + "".join(figures) + "</div>"  # printed: its own pages, its title on each (v2.26)
    part = f'<div class="part">{frame(title, grid)}</div>' if figures else ""
    body += "" if figures else '<p class="muted">Chưa có khung hình (<code>pba keyframes</code>).</p>'
    return detail("ky-thuat", "Kỹ thuật", f"kiểm tra kỹ thuật từng người, {len(figures)} khung hình", body, tail=part)


def chat_luong(run: Run) -> str:
    m, t, fixed = run.metrics, run.technique, corrected(run)
    cal = m.get("calibration") or {}
    unclear = (t.verdict == "uncertain").mean() if len(t) else float("nan")
    per = t.groupby("check").verdict.apply(lambda v: (v == "uncertain").mean()) if len(t) else pd.Series(dtype=float)
    ops = pd.Series([op.get("op") for op in run.corrections], dtype=object).value_counts().to_dict()
    applied = ", ".join(f"{esc(k)} {v}" for k, v in ops.items()) or "không có"
    unseen = ", ".join(f"{esc(NAMES.get(c, c))} {pct(v)}" for c, v in per.items())
    body = (f"<p>Hiệu chỉnh camera: {esc(cal.get('status') or '—')} (sai số {num(cal.get('reproj_err_px'), 1, 'px')})"
            f" · Sửa tay đã áp dụng: {applied} · Kỹ thuật «chưa rõ»: {pct(unclear)} ({unseen})</p>")  # fmt: skip
    body += ('<p class="note warn">Tỉ số ở mọi nơi trong báo cáo là ước tính (xem phần Tóm tắt). Pha có cột «Sự kiện» '
             "hoặc «Người» là «cần xem lại» nên xem lại video trước khi dùng số liệu của pha đó: sự kiện (chạm bóng, "
             "nảy, lỗi) đọc chưa chắc, hoặc chưa chắc ai là ai.</p>")  # fmt: skip
    if len(per):
        body += ('<div class="two">' + bars("Kỹ thuật «chưa rõ»", [(NAMES.get(c, c), v, f"<b>{pct(v)}</b>", "A")
                                                                for c, v in per.items()]) + "</div>")  # fmt: skip
    rows = []
    for x in run.rallies.itertuples():
        rid = int(x.rally_id)
        conf = json.loads(x.identity_conf or "{}") if isinstance(getattr(x, "identity_conf", None), str) else {}
        low = min(conf.items(), key=lambda kv: kv[1]) if conf else None
        flags = flags_of(x)
        rows.append(tr([str(rid), "rõ" if read_clearly(x) else "cần xem lại", "chắc" if identity_sure(x) else "cần xem lại",
                        "—" if low is None else f"{num(float(low[1]), 2)} ({esc(low[0])})",
                        ", ".join(FLAGS.get(f, esc(f)) for f in flags) or "—",
                        "có" if rid in fixed or "manual_correction" in flags else "—"],
                       f' data-rally-id="{rid}"'))  # fmt: skip
    body += table(["Pha", "Sự kiện", "Người", "Độ tin nhận diện thấp nhất", "Đánh dấu", "Đã sửa tay"], rows)
    return detail("chat-luong", "Chất lượng dữ liệu", "từng pha: sự kiện đọc rõ? ai là ai chắc chắn?", body)


EVENT_DOUBT = frozenset({"identity_doubt", "inferred", "calibration_unlocked", "uncertain_line_call"})  # Answer 79
IDENTITY_DOUBT = frozenset({"identity_doubt", "low_identity_conf", "inferred"})  # Answer 81 (b): nobody saw it


def flags_of(x) -> list[str]:
    """A rally row's review flags."""
    f = getattr(x, "review_flags", None)
    return json.loads(f or "[]") if isinstance(f, str) else []


def read_clearly(x) -> bool:
    """Answer 79 (c): a rally's events read clearly with no flag of EVENT_DOUBT."""
    return not set(flags_of(x)) & EVENT_DOUBT


def identity_sure(x) -> bool:
    """Answers 79 (c), 81 (b): who is who is sure in a rally with no flag of IDENTITY_DOUBT (an inferred one too)."""
    return not set(flags_of(x)) & IDENTITY_DOUBT


def trust(run: Run) -> str:
    """`#trust` (SPEC v2.22, Answer 79 c): the rallies whose events read clearly and those whose identity is sure, of
    all (data-total, data-clear, data-identity), the score an estimate, a card's value under min_n "—"."""
    r = run.rallies
    clear, sure = (sum(ok(x) for x in r.itertuples()) for ok in (read_clearly, identity_sure))
    return (f'<p id="trust" data-total="{len(r)}" data-clear="{clear}" data-identity="{sure}"><b>Độ tin cậy:</b> '
            f"{clear} / {len(r)} pha đọc rõ sự kiện · nhận diện người chắc ở {sure} / {len(r)} pha (từng pha ở "
            '<a href="#chat-luong">Chất lượng dữ liệu</a>) · tỉ số là <b>ước tính</b> · trên thẻ cầu thủ, chỉ số '
            f"dưới {int(run.rep.min_n)} lần đo để «—» (chưa đủ để kết luận).</p>")  # fmt: skip


LATER = (giao_tra, loi, bong_bong, ban_do_nhiet, pha_bong, ky_thuat, chat_luong)
