"""Trends across matches (AC-7.3, SPEC 5.10 v2.20, API_CONTRACT `write_trends`) and the rolling mean that replaces a
named player's target in "3 điều cần sửa" (`history_targets`, `write_report(..., history)`).

A match dir is a run's output folder: its metrics.json (SPEC 7) and its roster, the names of `roster.json`'s entries,
else of the app's `names.json`, else of `roster_proposal.json`'s (whichever file exists first; a BOM allowed, names compared in Unicode NFC, so the
two ways a Vietnamese keyboard types "Hùng" are one name). A player id without a name is a position on court, not a
person: the trends list it by its id, and it has no history (SPEC v2.20); so is an id whose name another id of the same
match also carries (a typo cannot lend one player's numbers to another). A KPI's value is its block's `value`, else its
`mean`; its n the block's `den`, else its `n` (SPEC v2.19's reading, `sections.block_value`)."""

from __future__ import annotations

import csv
import json
import math
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from .html import esc, missing, report_config, section, style, table, tr
from .sections import block_value, fmt, name

COLUMNS = ("match", "player", "player_id", "kpi", "value", "n", "note")
UNVERIFIED = "chưa kiểm chứng"  # SPEC v2.23: a `verified: false` row's label, in the csv's `note` and on the page
MIN_HISTORY = 3  # SPEC v2.20: a rolling mean needs this many earlier matches with the KPI measured
# a phone: the KPI's name wraps, the line column goes, the values stay in view
TREND_CSS = """.trend th,.trend td:first-child{white-space:normal}.trend td:first-child{min-width:7.5rem}
.trend small{display:block;color:var(--muted)}svg.spark{width:120px;height:24px}.spark polyline{fill:none;stroke:var(--link);stroke-width:1.5}
.spark .full{fill:var(--link)}.spark .hollow{fill:#fff;stroke:var(--link);stroke-width:1.2}
.spark .aim{stroke:var(--gap);stroke-width:1;stroke-dasharray:3 2}
@media (max-width:760px){.trend th:last-child,.trend td:last-child{display:none}}
h1{color:var(--h2);font-weight:800;letter-spacing:-.02em}@page{@top-left{content:"Xu hướng chỉ số"}}
@media print{main>h1+section{break-before:auto}}"""  # printed: the title and the first KPI share page 1


def roster_names(match_dir: str | Path) -> dict[str, str]:
    """Player id -> roster name (a non-empty `name`, NFC) from the dir's roster.json, else the app's names.json
    ({"A1": name, …}, SPEC v2.25, Answer 87), else its roster_proposal.json; a name two ids carry is left out (module
    docstring)."""
    for file in ("roster.json", "names.json", "roster_proposal.json"):
        path = Path(match_dir) / file
        if path.exists():
            doc = json.loads(path.read_text(encoding="utf-8-sig"))
            if file == "names.json":
                doc = {
                    "entries": [{"player_id": k, "name": v} for k, v in doc.items()] if isinstance(doc, dict) else []
                }
            entries = [e for e in (doc.get("entries", []) if isinstance(doc, dict) else []) if isinstance(e, dict)]
            named = {str(e["player_id"]): unicodedata.normalize("NFC", e["name"].strip()) for e in entries
                     if "player_id" in e and isinstance(e.get("name"), str) and e["name"].strip()}  # fmt: skip
            twice = {n for n, k in Counter(named.values()).items() if k > 1}
            return {pid: n for pid, n in named.items() if n not in twice}
    return {}


def players_of(match_dir: str | Path) -> dict[str, dict]:
    """The match's player blocks (metrics.json)."""
    path = Path(match_dir) / "metrics.json"
    if not path.exists():
        raise FileNotFoundError(f"{path}: no metrics.json (run `pba analyze` or `pba reanalyze` first)")
    return json.loads(path.read_text(encoding="utf-8")).get("players") or {}


def trend_rows(match_dirs: list, targets: dict) -> list[dict[str, Any]]:
    """One row per match x player x target KPI, matches in the order given (SPEC v2.20 trends.csv; v2.23: an
    unverified row's `note` UNVERIFIED)."""
    rows = []
    for i, d in enumerate(match_dirs):  # `i`: the match's place (two dirs may share a name), not a csv column
        names, players = roster_names(d), players_of(d)
        for pid in sorted(players):
            for kpi, t in targets.items():
                v, n = block_value(players[pid].get(kpi))
                rows.append(dict(match=Path(d).name, player=names.get(pid, pid), player_id=pid, kpi=kpi,
                                 value=None if missing(v) else float(v), n=n, i=i, named=pid in names,
                                 note=UNVERIFIED if t.get("verified") is False else ""))  # fmt: skip
    return rows


def earlier_matches(history: list, current: str | Path | None) -> list[Path]:
    """The history's dirs, each once and never the current match (SPEC v2.20: earlier matches; a shell glob over a
    season's folders may list the current one or one twice)."""
    seen = {Path(current).resolve()} if current is not None else set()
    out = []
    for d in map(Path, history):
        if d.resolve() not in seen:
            seen.add(d.resolve())
            out.append(d)
    return out


def history_targets(names: dict[str, str], targets: dict, history: list, min_n: int,
                    current: str | Path | None = None) -> dict[tuple[str, str], float]:  # fmt: skip
    """SPEC v2.20's rolling mean: (player id, KPI) -> the mean of the KPI's values over the earlier matches
    (`earlier_matches`) where a player of the same roster name has it with n >= min_n, when at least MIN_HISTORY of
    them do; named players only."""
    earlier = [({who: pid for pid, who in roster_names(d).items()}, players_of(d))
               for d in earlier_matches(history, current)]  # fmt: skip
    out = {}
    for pid, who in names.items():
        for kpi in targets:
            values = []
            for by_name, players in earlier:
                v, n = block_value(players.get(by_name.get(who), {}).get(kpi))
                if not missing(v) and n >= min_n:
                    values.append(float(v))
            if len(values) >= MIN_HISTORY:
                out[(pid, kpi)] = math.fsum(values) / len(values)  # exact: the history's order changes nothing
    return out


def spark(cells: list, min_n: int, goal: float | None) -> str:
    """A KPI's values across the matches (gaps where it has none), SPEC v2.21: a value from fewer than `min_n`
    measurements drawn hollow and left out of the line; the target a dashed line."""
    known = [(i, c["value"], c["n"] >= min_n) for i, c in enumerate(cells) if c is not None and c["value"] is not None]
    if not known:
        return ""
    lo, hi = min(v for _, v, _ in known), max(v for _, v, _ in known)
    lo, hi = (lo, hi) if goal is None else (min(lo, goal), max(hi, goal))
    span, step = (hi - lo) or 1.0, 100.0 / max(len(cells) - 1, 1)

    def y(v: float) -> str:
        return f"{18 - 16 * (v - lo) / span:.1f}"

    pts = [f"{i * step:.1f},{y(v)}" for i, v, full in known if full]
    line = f'<polyline points="{" ".join(pts)}"/>' if len(pts) >= 2 else ""
    aim = "" if goal is None else f'<line class="aim" x1="0" x2="100" y1="{y(goal)}" y2="{y(goal)}"/>'
    dots = "".join(f'<circle class="{"full" if full else "hollow"}" cx="{i * step:.1f}" cy="{y(v)}" r="2.4"/>'
                   for i, v, full in known)  # fmt: skip
    return f'<svg class="spark" viewBox="-4 -1 108 22" role="img" aria-label="xu hướng">{aim}{line}{dots}</svg>'


def page(rows: list[dict], matches: list[str], targets: dict, min_n: int) -> str:
    """trends.html: per player (his roster name, else his id) a table of the target KPIs across the matches, each
    with its line (`spark`)."""
    people: dict[tuple, dict] = {}  # (unnamed, label) -> KPI -> the match's place -> its row
    for r in rows:
        people.setdefault((not r["named"], r["player"]), {}).setdefault(r["kpi"], {})[r["i"]] = r
    cards = []
    for unnamed, who in sorted(people):  # the named players first
        body = []
        for kpi in targets:
            cells = [people[(unnamed, who)].get(kpi, {}).get(i) for i in range(len(matches))]
            shown = ["—" if c is None or c["value"] is None else f"{fmt(kpi, c['value'])} <small>(n = {c['n']})</small>"
                     for c in cells]  # fmt: skip
            unverified = targets[kpi].get("verified") is False
            kpi_name = esc(name(kpi)) + (f" <small>({UNVERIFIED})</small>" if unverified else "")
            body.append(tr([kpi_name, *shown, spark(cells, min_n, float(targets[kpi]["target"]))]))
        label = f"{esc(who)} <small>(chưa có tên)</small>" if unnamed else esc(who)
        head = ["Chỉ số", *matches, "Xu hướng"]  # `table` escapes the header
        cards.append(f'<div class="card trend"><h3>{label}</h3>' + table(head, body) + "</div>")
    note = ('<p class="note">Mỗi cột là một trận, theo thứ tự đã cho; mỗi ô là giá trị của chỉ số và số lần đo. Người '
            "chơi chưa có tên (A1, B2…) là một vị trí trên sân chứ không phải một người: cùng mã ở hai trận có thể là "
            "hai người khác nhau; đặt tên trong <code>roster.json</code> của mỗi trận để theo dõi từng người (một tên "
            "đặt cho hai mã trong cùng trận không được tính là ai). Xu hướng: chấm đặc từ "
            f"{min_n} lần đo, nối thành đường; chấm rỗng dưới {min_n} lần đo (chưa đủ để kết luận), không nối; vạch "
            "đỏ đứt là mục tiêu.</p>")  # fmt: skip
    body = section("xu-huong", "Xu hướng qua các trận", note + "".join(cards))
    return f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Xu hướng qua các trận</title><style>{style()}{TREND_CSS}</style></head>
<body><main>
<h1>Xu hướng chỉ số qua {len(matches)} trận</h1>
{body}</main></body></html>
"""


def write_trends(match_dirs: list, out_dir: str | Path, config: Any = None) -> Path:
    """out_dir/trends.csv and out_dir/trends.html over the match dirs, in the order given, for the `report.targets`
    KPIs (`config` as `write_report`'s). Returns the html's path."""
    dirs = list(match_dirs)
    if not dirs:
        raise ValueError("write_trends needs at least one match dir")
    rep = report_config(config).report
    targets = dict(rep.targets)
    rows = trend_rows(dirs, targets)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "trends.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows({**r, "value": "" if r["value"] is None else repr(r["value"])} for r in rows)
    path = out / "trends.html"
    path.write_text(page(rows, [Path(d).name for d in dirs], targets, int(rep.min_n)), encoding="utf-8")
    return path


__all__ = ["earlier_matches", "history_targets", "roster_names", "write_trends"]
