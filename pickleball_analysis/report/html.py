"""The match report (SPEC 5.10 v2.19, v2.21 — the coach's page; AC-7.1, API_CONTRACT `write_report`): one offline
`report.html`, Vietnamese, its sections in SPEC's order (`sections.FIRST`, `sections_maps.LATER`), each a `<section id>`
with one `<h2>`; how far to trust the page in one line (`#trust`) before them; what to work on, what goes well and the
player cards open, the detail sections in a closed `<details>` each (printing opens them). Everything shown is read
from the run's tables, `metrics.json` and `clips/index.json` (never recomputed as a KPI; the heatmaps, the maps and the
error map's zones are the tables' own points): inline CSS, SVG and one inline script (print), no external URL;
keyframes and clips are relative links beside it. A number from rallies links its clips (DECISIONS D6), the first
`report.max_clips` of its sorted rally ids; an item of "3 điều cần sửa" links its KPI's first `report.max_clips`
evidence moments, each at its moment of the clip (SPEC v2.20). Colours: grays, one accent for a gap, green for ok, the
two team colours, every text at WCAG 2.1 AA contrast on white (QC's reference page, `qc/design/`)."""

from __future__ import annotations

import html
import json
import math
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath
from typing import Any

import pandas as pd

from ..config import Config, ensure_config
from ..io.tables import conform
from ..io.writers import read_table
from .clips import PADDING_S, tables_digest

CSS = """
:root{--ink:#111827;--ink-2:#374151;--muted:#4b5563;--line:#e5e7eb;--panel:#f9fafb;--gap:#b42318;--ok:#15803d;
--a:#1d4ed8;--b:#b45309;--link:#1d4ed8;--band-1:#d1d5db;--band-2:#f3f4f6;--bar:#111827;--court:#e8f1ea}
*{box-sizing:border-box}body{margin:0;background:#fff;color:var(--ink);overflow-wrap:anywhere;
font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
main{max-width:1120px;margin:0 auto;padding:16px 16px 40px}h1{font-size:1.35rem;line-height:1.3;margin:0 0 4px}
h2{font-size:1.15rem;margin:0 0 .6rem}h3{font-size:1rem;margin:.9rem 0 .4rem}section{margin:0 0 26px}
.muted,.hint{color:var(--muted)}.hint{font-size:.87rem}a{color:var(--link)}code{font-size:.9em}
#trust{margin:8px 0 16px;padding:7px 12px;border-left:4px solid var(--muted);background:var(--panel);font-size:.87rem;
color:var(--ink-2)}.note{border-left:3px solid var(--line);padding:4px 10px;background:var(--panel)}
.film{margin:-6px 0 16px;font-size:.87rem}.film a{font-weight:700;margin-right:6px}
.warn{border-left-color:var(--gap)}.a{color:var(--a)}.b{color:var(--b)}.okc{color:var(--ok)}.gapc{color:var(--gap)}
.fixes,.strengths{list-style:none;padding:0;margin:0;display:grid;gap:10px;grid-template-columns:repeat(3,minmax(0,1fr))}
.fix,.strength{border:1px solid var(--line);border-radius:10px;padding:10px 12px;min-width:0}
.fix{border-top:4px solid var(--gap)}.strength{border-top:4px solid var(--ok)}
.who{font-size:.8rem;font-weight:700;letter-spacing:.02em;text-transform:uppercase}.what{font-weight:700;margin:2px 0 4px}
.num{font-size:.9rem;color:var(--ink-2)}.num b{font-size:1.4rem;color:var(--ink);margin-right:4px}
.gaptext{color:var(--gap);font-weight:600}.moments{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;font-size:.8rem}
.moments a,.moments span{border:1px solid #c7d2fe;border-radius:999px;padding:1px 8px;background:#eef2ff;
text-decoration:none}.moments span{border-color:var(--line);background:var(--panel);color:var(--ink-2)}
.fix .hint{margin:6px 0 0;font-size:.8rem}a:focus-visible,summary:focus-visible{outline:2px solid var(--link);
outline-offset:2px}details.method{margin-top:10px;font-size:.87rem;color:var(--ink-2)}
details.method summary{cursor:pointer;color:var(--muted)}
svg{display:block;width:100%;height:auto}svg.bullet{width:120px;height:16px}
.fix svg.bullet{width:100%;max-width:260px;height:14px;margin-top:6px}
.bullet .g1{fill:var(--band-1)}.bullet .g2{fill:var(--band-2)}.bullet .bar{fill:var(--bar)}.bullet .tk{fill:var(--gap)}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr))}
.cards{display:grid;gap:12px;grid-template-columns:repeat(2,minmax(0,1fr))}
.card{border:1px solid var(--line);border-radius:10px;padding:10px 12px;min-width:0}.card h3{margin:0 0 2px}
.scroll{overflow-x:auto;max-width:100%}table{border-collapse:collapse;min-width:100%}
th,td{text-align:left;padding:5px 8px;border-bottom:1px solid var(--line);vertical-align:top}
table.kpi{table-layout:fixed;width:100%;min-width:0;font-size:.9rem}.kpi td{padding:5px 4px;vertical-align:middle}
.kpi col.g{width:128px}.kpi col.v{width:64px}.kpi col.n{width:84px}.kpi small{display:block}
.kpi td.v{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.kpi td.n{text-align:right;color:var(--muted);font-size:.8rem}
.kpi tr[data-status=gap] td.v{color:var(--gap);font-weight:700}.kpi tr[data-status=na] td{color:var(--muted)}
.mark{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;border:1px solid transparent}
tr[data-status=ok] .mark{background:var(--ok)}tr[data-status=gap] .mark{background:var(--gap)}
tr[data-status=na] .mark{border-color:var(--muted)}.kpi tr[data-status=unverified] td{color:var(--muted)}
tr[data-status=unverified] .mark{border-color:var(--muted);border-style:dashed}.kpi .unv{font-size:.8em;font-style:italic}
details.detail{border-top:1px solid var(--line);padding-top:8px}
details.detail>summary{cursor:pointer;list-style:none;display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 10px}
details.detail>summary::-webkit-details-marker{display:none}details.detail>summary::before{content:"▸";color:var(--muted)}
details.detail[open]>summary::before{content:"▾"}details.detail>summary h2{margin:0}details.detail[open]>summary{margin-bottom:8px}
figure{margin:0}figure img{width:100%;height:auto;border-radius:6px}figcaption{font-size:.85rem;color:var(--muted)}
.map{max-width:720px}
@media screen and (max-width:760px){main{padding:12px 12px 32px}th,td{white-space:nowrap}.kpi td{white-space:normal}
.fixes,.strengths,.cards{grid-template-columns:1fr}.kpi col.g{width:76px}.kpi svg.bullet{width:68px}
.kpi col.v{width:60px}.kpi col.n{width:68px}}
@page{size:A4;margin:12mm}
@media print{body{font-size:10pt}main{max-width:none;padding:0}details.detail>summary::before{content:none}
.scroll{overflow:visible}th,td{padding:3px 4px}.cards{grid-template-columns:1fr}a{color:var(--ink)}
.moments a{border:0;padding:0;background:none}.fix,.strength,.card,figure,tr{break-inside:avoid}}
"""
PRINT = (
    '<script>addEventListener("beforeprint",()=>document.querySelectorAll("details").forEach(d=>{d.open=true}));'
    'addEventListener("click",e=>{const a=e.target.closest(\'a[href^="#"]\');'
    'const d=a&&document.querySelector(a.getAttribute("href")+" details");if(d)d.open=true})</script>'
)
# printing opens every detail section (SPEC v2.21); a link to a section (the trust line's) opens it too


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


def section(sid: str, title: str, body: str) -> str:
    return f'<section id="{sid}"><h2>{esc(title)}</h2>\n{body}\n</section>\n'


def detail(sid: str, title: str, hint: str, body: str) -> str:
    """A detail section (SPEC v2.21): its body in a closed `<details>` whose `<summary>` holds the `<h2>` and a hint."""
    return (f'<section id="{sid}"><details class="detail"><summary><h2>{esc(title)}</h2><span class="hint">{esc(hint)}'
            f"</span></summary>\n{body}\n</details></section>\n")  # fmt: skip


def table(head: list[str], rows: list[str]) -> str:
    """A table; `rows` are whole `<tr>` strings. Its cells wrap, so it fits the page at a desktop's width and on A4;
    on a phone's screen a wide one scrolls inside its scroller (never the page). The player cards' fixed-width `kpi`
    tables are `sections.cau_thu`'s own."""
    if not rows:
        return '<p class="muted">Không có dữ liệu.</p>'
    th = "".join(f"<th>{esc(h)}</th>" for h in head)
    return f'<div class="scroll"><table><thead><tr>{th}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def tr(cells: list[str], attrs: str = "") -> str:
    return f"<tr{attrs}>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


def clip_link(rid: int, clips: dict, overlay: bool = False, text: str | None = None) -> str:
    """The rally's clip (or its overlay) as a link when the index has it, else the bare rally number."""
    c = clips.get(int(rid))
    path = None if c is None else c.get("overlay" if overlay else "file")
    label = esc(text if text is not None else rid)
    return f'<a href="{esc(path)}">{label}</a>' if path else label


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
    if c is None or not c.get("file"):
        return str(int(rid))
    _, clip, s = moment_at({"rally_id": rid, "t": c["t_start"]}, clips)
    return f'<a href="{esc(clip)}#t={s:.1f}">{int(rid)}</a>'


def moment_at(m: dict, clips: dict, value: str = "") -> tuple[str, str | None, float]:
    """An evidence moment (SPEC v2.20): its label (its rally and video time), its rally's clip (None where the index
    has none) and its time from the clip's start (the index's t_start - padding_s, >= 0), to one decimal."""
    rid, t = int(m["rally_id"]), float(m["t"])
    label, c = f"pha {rid} · {clock(t)}{f' ({value})' if value else ''}", clips.get(rid)
    if c is None or not c.get("file"):
        return label, None, 0.0
    s = max(0.0, t - c.get("clip_start", max(0.0, float(c["t_start"]) - PADDING_S)))
    return label, c["file"], float(f"{s:.1f}")


def moment_link(m: dict, clips: dict, value: str = "") -> str:
    """A moment (`moment_at`) linked to its rally's clip at the moment (`clips/<id>.mp4#t=<s>`); a chip (SPEC v2.21),
    a plain one where the index has no clip."""
    label, clip, s = moment_at(m, clips, value)
    return f'<a href="{esc(clip)}#t={s:.1f}">{label}</a>' if clip else f"<span>{label}</span>"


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
    """`a#xem-ca-tran` before the first section: the reel and its length."""
    if not run.film:
        return ""
    return (f'<p class="film"><a id="xem-ca-tran" href="xem_ca_tran.mp4">▶ Xem cả trận đã phân tích</a> '
            f'<span class="muted">{clock(run.film["duration_s"])} · {len(run.film["t"])} pha nối liền, có lớp phủ; '
            "mỗi pha ở «Danh sách pha bóng» mở phim đúng chỗ</span></p>")  # fmt: skip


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
    """The whole page: the header with the teams (roster names where given) and the trust line (SPEC v2.21), the
    sections, the print script."""
    from . import player, sections, sections_maps

    meta = run.metrics.get("meta", {})
    body = "".join(build(run) for build in (*sections.FIRST, *sections_maps.LATER))
    video = PureWindowsPath(str(meta.get("video") or "")).name or "—"  # a Windows or a POSIX path, on any system
    teams = " — ".join(f'Đội <b class="{t.lower()}">{t}</b>: ' + ", ".join(esc(run.names.get(p, p)) for p in ids)
                       for t, ids in sorted((meta.get("teams") or {}).items()) if t in ("A", "B") and ids)  # fmt: skip
    return f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Báo cáo trận đấu</title><style>{CSS}</style></head>
<body><main><header>
<h1>Báo cáo trận đấu pickleball</h1>
<p class="muted">Video: {esc(video)} · Thời lượng: {clock(meta.get("duration_s"))} ·
{"đánh đôi" if meta.get("mode") == "doubles" else "đánh đơn"}{" · " + teams if teams else ""}</p>
{sections_maps.trust(run)}{film_link(run)}</header>
{body}</main>{player.page(run)}{PRINT}</body></html>
"""


def render_report(metrics: dict[str, Any], rallies_rows: list[dict[str, Any]], clips: dict[int, dict] | None = None,
                  tables: dict | None = None, config: Any = None, corrections: tuple = (), trend: dict | None = None,
                  names: dict | None = None, film: dict | None = None) -> str:  # fmt: skip
    """The page from metrics.json, the rallies (rows) and the other tables (`tables`: shots, players, technique);
    `trend`, `names` and `film` as `Run`'s."""
    tables = tables or {}
    rallies = conform(pd.DataFrame(rallies_rows), "rallies")  # every schema column (SPEC 4.2), missing ones null
    frames = {k: conform(tables.get(k), k) for k in ("shots", "players", "technique")}
    own = own_clips(rallies, clips or {})
    film = {**film, "t": {r: t for r, t in film["t"].items() if r in own}} if film else {}
    run = Run(metrics, rallies, clips=own, cfg=report_config(config), corrections=tuple(corrections),
              trend=trend or {}, names=names or {}, film=film if film.get("t") else {}, **frames)  # fmt: skip
    return render(run)


def write_report(out_dir: str | Path, config: Any = None, history: list | None = None) -> Path:
    """out_dir/report.html from the run's tables, metrics.json and clips/index.json; `config` a Config or a partial
    mapping over the defaults (`report:` replaced key by key, `report_config`); `history` earlier match dirs, whose
    named players' means replace their targets in "3 điều cần sửa" (SPEC v2.20, `trends.history_targets`); the
    roster's names name the players on the page (SPEC v2.21). Returns its path."""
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
    page = render_report(metrics, rallies.to_dict("records"), clips, tables, cfg, tuple(ops), trend, names,
                         current_film(out, clips))  # fmt: skip
    path = out / "report.html"
    path.write_text(page, encoding="utf-8")
    return path
