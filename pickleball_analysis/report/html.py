"""The match report (SPEC 5.10 v2.19–v2.25 — the coach's page on the owner's design; AC-7.1, API_CONTRACT
`write_report`): one offline `report.html`, Vietnamese. It opens on the cover (`header.cover`: the title, the match,
the film, the table of contents), then the sections in SPEC's order (`sections.FIRST`, `sections_maps.LATER`), each a
`<section id>` with one `<h2>` and every one visible; how far to trust the page (`#trust`) is the summary's first block.
Everything shown is read from the run's tables, `metrics.json` and `clips/index.json` (never recomputed as a KPI; the
heatmaps, the maps and the error map's zones are the tables' own points): the style (`report.css`, the Open Sans
subsets inlined), SVG and two inline scripts (the guided review's and the fonts' loader), no external URL; keyframes
and clips are relative links beside it. A number
from rallies links its clips (DECISIONS D6), the first `report.max_clips` of its sorted rally ids; an item of "3 điều cần
sửa" links its KPI's first `report.max_clips` evidence moments, each at its moment of the clip (SPEC v2.20). Colours and
print pages (960 x 540 pt) are the prototype's, every text at WCAG 2.1 AA contrast (`qc/design/`)."""

from __future__ import annotations

import base64
import functools
import html
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath
from typing import Any

import pandas as pd

from ..config import Config, ensure_config
from ..io.tables import conform
from ..io.writers import read_table
from .clips import PADDING_S, tables_digest

HERE = Path(__file__).resolve().parent
UNICODE = {  # the @fontsource subsets' unicode-range (5.x)
    "latin": "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,"
             "U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD",
    "latin-ext": "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,"
                 "U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF",
    "vietnamese": "U+0102-0103,U+0110-0111,U+0128-0129,U+0168-0169,U+01A0-01A1,U+01AF-01B0,U+0300-0301,U+0303-0304,"
                  "U+0308-0309,U+0323,U+0329,U+1EA0-1EF9,U+20AB",
}  # fmt: skip
TOC = (("tom-tat", "Tóm tắt"), ("can-sua", "3 điều cần sửa"), ("diem-manh", "Điều đang làm tốt"),
       ("cau-thu", "Thẻ cầu thủ"), ("doi-hinh", "Đội hình"), ("cu-danh", "Cú đánh"), ("giao-tra", "Giao và trả giao"),
       ("loi", "Bản đồ lỗi"), ("bong-bong-tang-toc", "Bóng bổng, tăng tốc"), ("ban-do-nhiet", "Bản đồ nhiệt"),
       ("pha-bong", "Pha bóng"), ("ky-thuat", "Kỹ thuật"), ("chat-luong", "Chất lượng dữ liệu"))  # fmt: skip
FONTS = "<script>for(const w of [400,600,700,800])document.fonts.load(w+' 16px \"Open Sans\"','Aa Đđ ạ Ā')</script>"
# every weight's three subsets load at once (screen and print alike), not only those the visible text has reached


@functools.cache
def style(external_fonts: bool = False) -> str:
    """The page's style: Open Sans 400 / 600 / 700 / 800 and Noto Sans Mono (relative `fonts/*.woff2` when written to
    disk for a light first view, SPEC v2.30 AC-8.5; base64 inlined for standalone `render_report()`), then report.css."""
    rules = []
    for f in sorted((HERE / "fonts").glob("*.woff2")):
        m = re.fullmatch(r"(open-sans|noto-sans-mono)-(latin-ext|latin|vietnamese)-(\d+)-normal", f.stem)
        family = "Open Sans" if m[1] == "open-sans" else "Noto Sans Mono"
        if external_fonts:
            src = f"url('fonts/{f.name}')"
        else:
            src = f"url(data:font/woff2;base64,{base64.b64encode(f.read_bytes()).decode()})"
        rules.append(f"@font-face{{font-family:'{family}';font-style:normal;font-weight:{m[3]};font-display:swap;src:"
                     f"{src} format('woff2');unicode-range:{UNICODE[m[2]]}}}")  # fmt: skip
    css = re.sub(r"/\*.*?\*/\n?", "", (HERE / "report.css").read_text(encoding="utf-8"), flags=re.S)  # notes stay home
    return "\n".join(rules) + "\n" + css


def _copy_fonts(out: Path) -> None:
    """Copy WOFF2 font files beside `report.html` (`out/fonts/`) so the page stays light and 100% offline."""
    import shutil

    dst_dir = out / "fonts"
    dst_dir.mkdir(exist_ok=True)
    for f in sorted((HERE / "fonts").glob("*.woff2")):
        dst = dst_dir / f.name
        if not dst.is_file() or dst.stat().st_size != f.stat().st_size:
            shutil.copy2(f, dst)


@dataclass(frozen=True)
class Run:
    """What the report reads: metrics.json, the tables, the clips' index entries by rally, the run's corrections and
    the roster's names (`names`: player -> name); with a history (SPEC v2.20), the named players' rolling means
    (`trend`: (player, KPI) -> mean)."""

    metrics: dict
    rallies: pd.DataFrame
    shots: pd.DataFrame
    players: pd.DataFrame
    technique: pd.DataFrame
    clips: dict
    cfg: Config
    corrections: tuple = ()
    trend: dict = field(default_factory=dict)
    names: dict = field(default_factory=dict)
    film: dict = field(default_factory=dict)  # the reel (SPEC v2.22): {"duration_s", "t": {rally_id: its start}}
    has_state: bool = False
    state_video: str = ""
    external_fonts: bool = False

    @property
    def rep(self) -> dict:
        return self.cfg.report

    @property
    def k(self) -> int:
        """How many of a number's sorted rally ids, or of a fix's evidence moments, are linked (`report.max_clips`)."""
        return int(self.cfg.report.max_clips)


def esc(value: Any) -> str:
    return html.escape(str(value))


def missing(value: Any) -> bool:
    return value is None or (isinstance(value, float) and not math.isfinite(value)) or value is pd.NA


def team_of(value: Any) -> str | None:
    """A table's team cell as "A" / "B", else None (null, NA, unknown)."""
    return value if isinstance(value, str) and value in ("A", "B") else None


def num(value: Any, digits: int = 2, unit: str = "") -> str:
    """A number the Vietnamese way (decimal comma), "—" when missing."""
    if missing(value):
        return "—"
    if isinstance(value, float):
        value = f"{value:.{digits}f}".replace(".", ",")
    return f"{esc(value)}{' ' + unit if unit else ''}"


def pct(value: Any) -> str:
    return "—" if missing(value) else f"{100 * float(value):.0f} %"


def clock(t: Any) -> str:
    return "—" if missing(t) else f"{int(t) // 60}:{int(t) % 60:02d}"


def frame(head: str, body: str) -> str:
    """SPEC v2.26: a layout table whose header row is the title, so that a printed page the body continues on opens
    with that title again (Chromium repeats a `<thead>`, never a CSS header group); on screen plain blocks
    (report.css). Its cells are `<td>`: a heading may not sit in a `<th>`."""
    return (f'<table class="frame" role="presentation"><thead><tr><td>{head}</td></tr></thead>'
            f"<tbody><tr><td>\n{body}\n</td></tr></tbody></table>")  # fmt: skip


def section(sid: str, title: str, body: str, sub: str = "", framed: bool = True, tail: str = "") -> str:
    """A section (SPEC v2.25): its `<h2>` with a green bar and, beside it, a muted subtitle; always shown (a page in
    print). `framed` (v2.26): printed, a page its body continues on opens with its title again; `tail` follows the
    frame (a part with its own page and title)."""
    sub = f'<span class="sub">{esc(sub)}</span>' if sub else ""
    head = f'<div class="head"><h2>{esc(title)}</h2>{sub}</div>'
    inner = frame(head, body) if framed else f"{head}\n{body}\n"
    return f'<section id="{sid}">{inner}{tail}</section>\n'


def detail(sid: str, title: str, hint: str, body: str, framed: bool = True, tail: str = "") -> str:
    """A detail section: since v2.25 as any other (`section`), its hint the subtitle."""
    return section(sid, title, body, hint, framed, tail)


def bars(title: str, rows: list[tuple], foot: str = "", target: float | None = None) -> str:
    """A card of horizontal bars (SPEC v2.25, the prototype's pages 2, 6, 10, 17): rows (label, share 0–1 or None,
    the value shown, its team: "B" the B gradient, else A's), the target's red tick at its share."""
    tick = (
        "" if target is None or missing(target) else f'<b class="tgt" style="left:{100 * min(1.0, target):.1f}%"></b>'
    )
    lines = [f'<div class="row"><span class="lbl">{esc(label)}</span><span class="track"><i class="{"b" if team == "B" else "a"}" '
             f'style="width:{0.0 if missing(s) else 100 * max(0.0, min(1.0, float(s))):.1f}%"></i>{tick}</span>'
             f'<span class="val">{value}</span></div>' for label, s, value, team in rows]  # fmt: skip
    note = f'<p class="hint">{foot}</p>' if foot else ""
    return f'<div class="card bars"><h3>{esc(title)}</h3>{"".join(lines)}{note}</div>'


def stacked(title: str, rows: list[tuple]) -> str:
    """A card of stacked bars: rows (label, [three counts], the value shown) as shares of their sum (ok, flag,
    uncertain: `.track i`, `i.s2`, `i.s3`)."""
    out = []
    for label, counts, value in rows:
        total, left, segs = sum(counts) or 1, 0.0, []
        for cls, c in zip(("", "s2", "s3"), counts, strict=True):
            segs.append(f'<i class="{cls}" style="left:{left:.1f}%;width:{100 * c / total:.1f}%"></i>')
            left += 100 * c / total
        out.append(f'<div class="row"><span class="lbl">{esc(label)}</span><span class="track">{"".join(segs)}</span>'
                   f'<span class="val">{value}</span></div>')  # fmt: skip
    return f'<div class="card bars"><h3>{esc(title)}</h3>{"".join(out)}</div>'


def share(values: list, target: float | None = None) -> list:
    """Each value as a share of the scale its bars use: 1.25 x the largest of the values and the target."""
    top = max([float(v) for v in values if not missing(v)] + ([float(target)] if target is not None else []) + [0.0])
    return [None if missing(v) else float(v) / (1.25 * top) for v in values] if top > 0 else [0.0 for _ in values]


def table(head: list[str], rows: list[str]) -> str:
    """A table; `rows` are whole `<tr>` strings. Its cells wrap, so it fits the page at a desktop's width and on a
    printed 960 x 540 pt page (its header repeated on the next); on a phone's screen a wide one scrolls inside its
    scroller (never the page). The player cards' fixed-width `kpi` tables are `sections.cau_thu`'s own."""
    if not rows:
        return '<p class="muted">Không có dữ liệu.</p>'
    th = "".join(f"<th>{esc(h)}</th>" for h in head)
    return f'<div class="scroll"><table><thead><tr>{th}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def tr(cells: list[str], attrs: str = "") -> str:
    return f"<tr{attrs}>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


def clip_link(rid: int, clips: dict, overlay: bool = False, text: str | None = None) -> str:
    """The rally's clip (or its overlay) as a link when the index has it, else a time-range seek link or bare id."""
    c = clips.get(int(rid))
    path = None if c is None else c.get("overlay" if overlay else "file")
    label = esc(text if text is not None else rid)
    if path:
        return f'<a href="{esc(path)}">{label}</a>'
    if c is not None and not overlay and "t_start" in c:
        t0, t1 = float(c["t_start"]), float(c.get("t_end", c["t_start"]))
        return f'<a href="#state-stage" data-seek-t="{max(0.0, t0 - 1.0):.2f}" data-seek-end="{t1 + 1.0:.2f}" data-rally="{int(rid)}">{label}</a>'
    return label


def evidence(ids: Any, clips: dict, k: int, start: bool = False) -> str:
    """The first k of the sorted rally ids, linked to their clips ("pha 3, 7, 12 +4"); `start`: each at its rally's
    start (`rally_start`; a fix without evidence moments, SPEC v2.24 Answer 84 b)."""
    ids = sorted(int(i) for i in (ids or []))
    if not ids:
        return ""
    more = f" +{len(ids) - k}" if len(ids) > k else ""
    return "pha " + ", ".join(rally_start(i, clips) if start else clip_link(i, clips) for i in ids[:k]) + more


def rally_start(rid: int, clips: dict) -> str:
    """The rally's clip linked at the rally's start (`#t=` t_start minus the clip's start, as `moment_at`)."""
    c = clips.get(int(rid))
    if c is None:
        return str(int(rid))
    if not c.get("file"):
        return f'<a href="#state-stage" data-seek-t="{float(c["t_start"]):.2f}" data-rally="{int(rid)}">{int(rid)}</a>'
    _, clip, s = moment_at({"rally_id": rid, "t": c["t_start"]}, clips)
    return f'<a href="{esc(clip)}#t={s:.1f}">{int(rid)}</a>'


def moment_at(m: dict, clips: dict, value: str = "") -> tuple[str, str | None, float]:
    """An evidence moment (SPEC v2.20): its label (its rally and video time), its rally's clip (None where the index
    has none) and its time from the clip's start (the index's t_start - padding_s, >= 0), to one decimal."""
    rid, t = int(m["rally_id"]), float(m["t"])
    label, c = f"pha {rid} · {clock(t)}{f' ({value})' if value else ''}", clips.get(rid)
    if c is None or not c.get("file"):
        return label, None, float(f"{t:.1f}")
    s = max(0.0, t - c.get("clip_start", max(0.0, float(c["t_start"]) - PADDING_S)))
    return label, c["file"], float(f"{s:.1f}")


def moment_link(m: dict, clips: dict, value: str = "") -> str:
    """A moment (`moment_at`) linked to its rally's clip at the moment (`clips/<id>.mp4#t=<s>`); a chip (SPEC v2.21),
    a seek link when time-range indexed, or a plain chip where the index has no clip."""
    label, clip, s = moment_at(m, clips, value)
    if clip:
        return f'<a href="{esc(clip)}#t={s:.1f}">{label}</a>'
    if int(m["rally_id"]) in clips:
        return f'<a href="#state-stage" data-seek-t="{s:.1f}" data-rally="{int(m["rally_id"])}">{label}</a>'
    return f"<span>{label}</span>"


def report_config(config: Any) -> Config:
    """`config` (None, a Config or a partial mapping over the defaults: a coach's `report.targets` replaces the shipped
    list, `config.REPLACED`) checked: each target a player KPI of metrics.json with a number, `better` higher or lower
    and a positive scale (else a mistyped row would rank the wrong way, or never, without a word), `min_n` and
    `max_clips` whole numbers >= 0; an empty `targets:` is no target. The CLI checks it first."""
    from ..metrics.layout import empty_player_block

    cfg = ensure_config(config)
    targets = {} if cfg.report.get("targets") is None else cfg.report.targets
    if not isinstance(targets, dict):
        raise ValueError(f"report.targets must map each KPI to its target, got {type(targets).__name__}")
    cfg = Config({**cfg, "report": {**cfg.report, "targets": targets}})  # a copy: the caller's Config is not changed
    for key in ("min_n", "max_clips"):
        if not (isinstance(v := cfg.report.get(key), int) and not isinstance(v, bool) and v >= 0):
            raise ValueError(f"report.{key} must be a whole number >= 0, got {v!r}")
    for key in set(targets) - set(empty_player_block()):
        raise ValueError(f"report.targets.{key} is not a player KPI of metrics.json (SPEC 7)")
    for key, t in targets.items():
        nums = [t.get(k) if isinstance(t, dict) else None for k in ("target", "scale")]
        if not (all(isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) for v in nums)
                and nums[1] > 0 and t.get("better") in ("higher", "lower")):  # fmt: skip
            raise ValueError(f"report.targets.{key} needs target (a number), better (higher / lower), scale > 0: {t}")
        if extra := set(t) - {"target", "better", "scale", "strength", "verified"}:  # a mistyped key: no silent default
            raise ValueError(f"report.targets.{key} has unknown keys {sorted(extra)}: target, better, scale, strength, "
                             "verified")  # fmt: skip
        for flag in ("strength", "verified"):  # SPEC v2.22 / v2.23: false = never a strength / never a fix nor strength
            if not isinstance(t.get(flag, True), bool):
                raise ValueError(f"report.targets.{key}.{flag} must be true or false, got {t[flag]!r}")
    return cfg


def current_clips(out: Path) -> dict[int, dict]:
    """`pba clips`' index entries by rally (SPEC 5.10), only while the tables they were drawn from are the run's
    (run.json `clips_tables`: a run.json without it, as a fresh analysis writes, links nothing; a folder without any
    run.json takes the index as it is) and only for an entry with its rally's own start and end."""
    index, run_file = out / "clips" / "index.json", out / "run.json"
    if not index.exists():
        return {}
    if run_file.exists() and json.loads(run_file.read_text(encoding="utf-8")).get("clips_tables") != tables_digest(out):
        return {}
    doc = json.loads(index.read_text(encoding="utf-8"))
    pad = float(doc.get("padding_s", PADDING_S))  # each entry with its clip's start (a moment's link)
    return {int(c["rally_id"]): {**c, "clip_start": max(0.0, float(c["t_start"]) - pad)} for c in doc["clips"]}


def current_film(out: Path, clips: dict) -> dict:
    """`write_reel`'s film and chapters (SPEC v2.22) while the clips it was joined from are the linked ones (the
    digest of their index is the film's); {} without one. `render_report` keeps the chapters of the linked rallies."""
    from .reel import CHAPTERS, REEL, index_digest

    doc = out / CHAPTERS
    if not clips or not doc.exists() or not (out / REEL).exists():
        return {}
    film = json.loads(doc.read_text(encoding="utf-8"))
    if film.get("clips_index") != index_digest(out) or not film.get("chapters"):
        return {}
    return {"duration_s": float(film["duration_s"]), "t": {int(c["rally_id"]): float(c["t"]) for c in film["chapters"]}}


def film_link(run: Run) -> str:
    """`a#xem-ca-tran` on the cover: the reel and its length, else a jump to the live state stage."""
    if run.film:
        return (f'<p class="film"><a id="xem-ca-tran" href="xem_ca_tran.mp4">▶ Xem cả trận</a> '
                f'<span class="muted">{clock(run.film["duration_s"])} · {len(run.film["t"])} pha nối liền, có lớp phủ; '
                "mỗi pha ở «Danh sách pha bóng» mở phim đúng chỗ</span></p>")  # fmt: skip
    if run.has_state:
        return (
            '<p class="film"><a id="xem-phim-tran" href="#state-stage">▶ Xem phim có lớp phủ trực tiếp</a> '
            '<span class="muted">phát một video nguồn với lớp phủ từ game_state.json</span></p>'
        )
    return ""


@functools.cache
def drawing() -> str:
    """report/cover.svg inline: HTML needs no namespace, and the page's body names no address."""
    return (HERE / "cover.svg").read_text(encoding="utf-8").replace(' xmlns="http://www.w3.org/2000/svg"', "", 1)


def is_rally_report(run: Run) -> bool:
    """SPEC v2.30 (AC-8.8): single-rally clip report (no match score, says 'một pha bóng')."""
    return (run.metrics.get("meta") or {}).get("clip_mode") == "rally"


def cover(run: Run) -> str:
    """`header.cover` (SPEC v2.25, the prototype's page 1): the title, the subtitle, `.meta` (the video, its length,
    the format, both teams' players by their roster names), the film, the court drawing, `nav.toc`."""
    meta = run.metrics.get("meta", {})
    video = PureWindowsPath(str(meta.get("video") or "")).name or "—"  # a Windows or a POSIX path, on any system
    teams = " — ".join(f'Đội <b class="{t.lower()}">{t}</b>: ' + ", ".join(esc(run.names.get(p, p)) for p in ids)
                       for t, ids in sorted((meta.get("teams") or {}).items()) if t in ("A", "B") and ids)  # fmt: skip
    toc = "".join(f'<a href="#{sid}">{esc(t)}</a>' for sid, t in TOC)
    subtitle = "Báo cáo một pha bóng pickleball" if is_rally_report(run) else "Báo cáo trận đấu pickleball"
    return (f'<header class="cover"><div><h1><span>Báo cáo</span> <span>rematch <em>Pick</em></span></h1>'
            f'<p class="subtitle">{subtitle}</p><p class="meta">Video: {esc(video)} · Thời lượng: '
            f'{clock(meta.get("duration_s"))} · {"đánh đôi" if meta.get("mode") == "doubles" else "đánh đơn"}'
            f'{" · " + teams if teams else ""}</p>{film_link(run)}</div><div class="art" aria-hidden="true">'
            f'{drawing()}</div><nav class="toc" aria-label="Mục lục">{toc}</nav>'
            "</header>")  # fmt: skip


def own_clips(rallies: pd.DataFrame, clips: dict) -> dict[int, dict]:
    """The index entries whose start and end are their rally's."""
    keep = {}
    for r in rallies.itertuples():
        c = clips.get(int(r.rally_id))
        if c is not None and abs(c["t_start"] - float(r.t_start)) <= 1e-6 and abs(c["t_end"] - float(r.t_end)) <= 1e-6:
            keep[int(r.rally_id)] = c
    return keep


def _table(out: Path, name: str) -> pd.DataFrame:
    try:
        return read_table(out, name)
    except FileNotFoundError:
        return pd.DataFrame()


def render(run: Run) -> str:
    """The whole page: the cover, the live state stage, the sections, the player, the replay."""
    from . import player, replay, sections, sections_maps, state_player

    built = [build(run) for build in (*sections.FIRST, *sections_maps.LATER)]
    i = sections.FIRST.index(sections.can_sua)  # SPEC v2.26: the fixes and, after them, the strengths on one printed
    built[i : i + 2] = [f'<div class="p3">{built[i]}{built[i + 1]}</div>\n']  # page (report.css orders it there)
    body = state_player.stage(run) + "".join(built)
    return f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Báo cáo rematch Pick</title><style>{style(run.external_fonts)}</style></head>
<body>{cover(run)}<main>
{body}</main>{player.page(run)}{state_player.assets(run)}{replay.page(run)}{FONTS}</body></html>
"""


def render_report(metrics: dict[str, Any], rallies_rows: list[dict[str, Any]], clips: dict[int, dict] | None = None,
                  tables: dict | None = None, config: Any = None, corrections: tuple = (), trend: dict | None = None,
                  names: dict | None = None, film: dict | None = None, has_state: bool = False,
                  state_video: str = "", external_fonts: bool = False) -> str:  # fmt: skip
    """The page from metrics.json, the rallies (rows) and the other tables (`tables`: shots, players, technique);
    `trend`, `names` and `film` as `Run`'s."""
    tables = tables or {}
    rallies = conform(pd.DataFrame(rallies_rows), "rallies")  # every schema column (SPEC 4.2), missing ones null
    frames = {k: conform(tables.get(k), k) for k in ("shots", "players", "technique")}
    own = own_clips(rallies, clips or {})
    film = {**film, "t": {r: t for r, t in film["t"].items() if r in own}} if film else {}
    run = Run(metrics, rallies, clips=own, cfg=report_config(config), corrections=tuple(corrections),
              trend=trend or {}, names=names or {}, film=film if film.get("t") else {},
              has_state=has_state, state_video=state_video, external_fonts=external_fonts, **frames)  # fmt: skip
    return render(run)


def write_report(out_dir: str | Path, config: Any = None, history: list | None = None) -> Path:
    """out_dir/report.html from the run's tables, metrics.json and clips/index.json; `config` a Config or a partial
    mapping over the defaults (`report:` replaced key by key, `report_config`); `history` earlier match dirs, whose
    named players' means replace their targets in "3 điều cần sửa" (SPEC v2.20, `trends.history_targets`); the
    roster's names name the players on the page (SPEC v2.21). Returns its path."""
    from . import replay, state_player
    from .trends import history_targets, roster_names

    out, cfg = Path(out_dir), report_config(config)
    metrics = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    run_file = out / "run.json"
    ops = (json.loads(run_file.read_text(encoding="utf-8")).get("corrections") or []) if run_file.exists() else []
    tables = {name: _table(out, name) for name in ("shots", "players", "technique")}
    rallies = _table(out, "rallies")
    names = roster_names(out)
    targets, min_n = dict(cfg.report.targets), int(cfg.report.min_n)
    trend = history_targets(names, targets, list(history), min_n, current=out) if history else {}
    clips = current_clips(out)
    _copy_fonts(out)
    has_state = (out / "game_state.json").is_file()
    if has_state:
        state_player.write_state_js(out)
        replay.copy_three(out)
    svideo = state_player.video_src(out, state_player.read_clips_doc(out)) if has_state else ""
    page = render_report(metrics, rallies.to_dict("records"), clips, tables, cfg, tuple(ops), trend, names,
                         current_film(out, clips), has_state=has_state, state_video=svideo, external_fonts=True)  # fmt: skip
    path = out / "report.html"
    path.write_text(page, encoding="utf-8")
    return path
