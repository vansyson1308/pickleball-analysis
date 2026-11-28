"""The match report (SPEC 5.10 v2.19, AC-7.1, API_CONTRACT `write_report`): one offline `report.html`, Vietnamese, its
sections in SPEC's order (`sections.FIRST`, `sections_maps.LATER`), each a `<section id>` with one `<h2>`. Everything
shown is read from the run's tables, `metrics.json` and `clips/index.json` (never recomputed as a KPI; the heatmaps,
the maps and the error map's zones are the tables' own points): inline CSS and SVG, no script, no external URL;
keyframes and clips are relative links beside it. A number from rallies links its clips (DECISIONS D6), the first
`report.max_clips` of its sorted rally ids; an item of "3 điều cần sửa" links its KPI's first `report.max_clips`
evidence moments, each at its moment of the clip (SPEC v2.20)."""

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
:root{--bg:#fff;--fg:#1d2433;--muted:#5b6475;--line:#d9dee7;--card:#f6f8fb;--accent:#1f7a4d;--warn:#b5471b;
--a:#1e88e5;--b:#f57c00;--court:#e8f1ea}
@media (prefers-color-scheme:dark){:root{--bg:#12161d;--fg:#e7ebf2;--muted:#9aa3b2;--line:#2a313d;--card:#1a2029;
--accent:#4cc38a;--warn:#ff8a5c;--a:#64b5f6;--b:#ffb74d;--court:#1d2a22}}
*{box-sizing:border-box}body{margin:0;padding:16px;background:var(--bg);color:var(--fg);
font:15px/1.5 system-ui,sans-serif;overflow-wrap:anywhere}
main{max-width:1100px;margin:0 auto}h1{font-size:1.4rem;margin:.2rem 0}h2{font-size:1.15rem;margin:1.8rem 0 .6rem;
border-bottom:1px solid var(--line);padding-bottom:.2rem}h3{font-size:1rem;margin:1rem 0 .4rem}
.muted{color:var(--muted)}.note{border-left:3px solid var(--accent);padding:4px 10px;background:var(--card)}
.warn{border-left-color:var(--warn)}.scroll{overflow-x:auto;max-width:100%}
table{border-collapse:collapse;min-width:100%}th,td{text-align:left;padding:5px 8px;border-bottom:1px solid var(--line);
vertical-align:top}@media (max-width:760px){th,td{white-space:nowrap}}
table.kpi{table-layout:fixed;width:100%;min-width:0}.kpi th,.kpi td{white-space:normal;padding:4px 5px}
.kpi col.v{width:22%}.kpi col.n{width:11%}.kpi col.t{width:24%}.kpi small{display:block;color:var(--muted)}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px;min-width:0}
ol.fixes{padding-left:1.4rem}li.fix{margin:.5rem 0}a{color:var(--accent)}svg{display:block;width:100%;height:auto}
figure{margin:0}figure img{width:100%;height:auto;border-radius:6px}figcaption{font-size:.85rem;color:var(--muted)}
.a{color:var(--a)}.b{color:var(--b)}.map{max-width:720px}
"""


@dataclass(frozen=True)
class Run:
    """What the report reads: metrics.json, the tables, the clips' index entries by rally and the run's corrections;
    with a history (SPEC v2.20), the named players' rolling means (`trend`: (player, KPI) -> mean) and their names."""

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


def table(head: list[str], rows: list[str], cols: str = "") -> str:
    """A table; `rows` are whole `<tr>` strings. Its cells wrap, so it fits the page at a desktop's width; on a phone
    a wide one scrolls inside its scroller (never the page). With `cols` (`<col>` elements) it is a fixed-width `kpi`
    table instead, with no scroller: it fits its box at any width (SPEC v2.20, the player cards)."""
    if not rows:
        return '<p class="muted">Không có dữ liệu.</p>'
    th = "".join(f"<th>{esc(h)}</th>" for h in head)
    inner = f"<thead><tr>{th}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    return (
        f'<table class="kpi"><colgroup>{cols}</colgroup>{inner}'
        if cols
        else f'<div class="scroll"><table>{inner}</div>'
    )


def tr(cells: list[str], attrs: str = "") -> str:
    return f"<tr{attrs}>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


def clip_link(rid: int, clips: dict, overlay: bool = False, text: str | None = None) -> str:
    """The rally's clip (or its overlay) as a link when the index has it, else the bare rally number."""
    c = clips.get(int(rid))
    path = None if c is None else c.get("overlay" if overlay else "file")
    label = esc(text if text is not None else rid)
    return f'<a href="{esc(path)}">{label}</a>' if path else label


def evidence(ids: Any, clips: dict, k: int) -> str:
    """The first k of the sorted rally ids, linked to their clips ("pha 3, 7, 12 +4")."""
    ids = sorted(int(i) for i in (ids or []))
    if not ids:
        return ""
    more = f" +{len(ids) - k}" if len(ids) > k else ""
    return "pha " + ", ".join(clip_link(i, clips) for i in ids[:k]) + more


def moment_link(m: dict, clips: dict, value: str = "") -> str:
    """An evidence moment (SPEC v2.20) named by its rally and video time, linked to its rally's clip at the moment
    (`clips/<id>.mp4#t=<s>`, s from the clip's start: the index's t_start - padding_s, >= 0, one decimal)."""
    rid, t = int(m["rally_id"]), float(m["t"])
    label = f"pha {rid} · {clock(t)}{f' ({value})' if value else ''}"
    c = clips.get(rid)
    if c is None or not c.get("file"):
        return label
    s = max(0.0, t - c.get("clip_start", max(0.0, float(c["t_start"]) - PADDING_S)))
    return f'<a href="{esc(c["file"])}#t={s:.1f}">{label}</a>'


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
    """The whole page."""
    from . import sections, sections_maps

    meta = run.metrics.get("meta", {})
    body = "".join(build(run) for build in (*sections.FIRST, *sections_maps.LATER))
    video = PureWindowsPath(str(meta.get("video") or "")).name or "—"  # a Windows or a POSIX path, on any system
    return f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Báo cáo trận đấu</title><style>{CSS}</style></head>
<body><main>
<h1>Báo cáo trận đấu pickleball</h1>
<p class="muted">Video: {esc(video)} · Thời lượng: {clock(meta.get("duration_s"))} ·
{"đánh đôi" if meta.get("mode") == "doubles" else "đánh đơn"}</p>
{body}</main></body></html>
"""


def render_report(metrics: dict[str, Any], rallies_rows: list[dict[str, Any]], clips: dict[int, dict] | None = None,
                  tables: dict | None = None, config: Any = None, corrections: tuple = (), trend: dict | None = None,
                  names: dict | None = None) -> str:  # fmt: skip
    """The page from metrics.json, the rallies (rows) and the other tables (`tables`: shots, players, technique);
    `trend` and `names` as `Run`'s."""
    tables = tables or {}
    rallies = conform(pd.DataFrame(rallies_rows), "rallies")  # every schema column (SPEC 4.2), missing ones null
    frames = {k: conform(tables.get(k), k) for k in ("shots", "players", "technique")}
    run = Run(metrics, rallies, clips=own_clips(rallies, clips or {}), cfg=report_config(config),
              corrections=tuple(corrections), trend=trend or {}, names=names or {}, **frames)  # fmt: skip
    return render(run)


def write_report(out_dir: str | Path, config: Any = None, history: list | None = None) -> Path:
    """out_dir/report.html from the run's tables, metrics.json and clips/index.json; `config` a Config or a partial
    mapping over the defaults (`report:` replaced key by key, `report_config`); `history` earlier match dirs, whose
    named players' means replace their targets in "3 điều cần sửa" (SPEC v2.20, `trends.history_targets`). Returns
    its path."""
    from .trends import history_targets, roster_names

    out, cfg = Path(out_dir), report_config(config)
    metrics = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    run_file = out / "run.json"
    ops = (json.loads(run_file.read_text(encoding="utf-8")).get("corrections") or []) if run_file.exists() else []
    tables = {name: _table(out, name) for name in ("shots", "players", "technique")}
    rallies = _table(out, "rallies")
    names = roster_names(out) if history else {}
    targets, min_n = dict(cfg.report.targets), int(cfg.report.min_n)
    trend = history_targets(names, targets, list(history), min_n, current=out) if history else {}
    page = render_report(metrics, rallies.to_dict("records"), current_clips(out), tables, cfg, tuple(ops), trend, names)
    path = out / "report.html"
    path.write_text(page, encoding="utf-8")
    return path
