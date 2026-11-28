"""Minimal offline report.html (M0 stub; the full Vietnamese report is milestone M7)."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from ..io.writers import read_table

_CSS = """
:root { --bg:#ffffff; --fg:#1d2433; --muted:#5b6475; --line:#d9dee7; --accent:#1f7a4d; }
@media (prefers-color-scheme: dark) { :root { --bg:#12161d; --fg:#e7ebf2; --muted:#9aa3b2; --line:#2a313d; --accent:#4cc38a; } }
body { margin:0; padding:16px; background:var(--bg); color:var(--fg); font:15px/1.5 system-ui, sans-serif; }
main { max-width: 960px; margin: 0 auto; }
h1 { font-size: 1.4rem; } h2 { font-size: 1.1rem; margin-top: 1.6rem; border-bottom:1px solid var(--line); }
table { border-collapse: collapse; width: 100%; overflow-x: auto; display: block; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line); white-space: nowrap; }
.muted { color: var(--muted); } .note { border-left: 3px solid var(--accent); padding: 4px 10px; }
"""


def _fmt(value: Any, digits: int = 2) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return html.escape(str(value))


def _clip_links(rally: dict[str, Any], clips: dict[int, dict]) -> str:
    """The rally's clip links (SPEC 5.10), only from an index entry of this rally (the same start and end: an index
    written before a reanalysis that moved the rally links nothing)."""
    c = clips.get(int(rally["rally_id"]))
    if (
        c is None
        or abs(c["t_start"] - float(rally["t_start"])) > 1e-6
        or abs(c["t_end"] - float(rally["t_end"])) > 1e-6
    ):
        return "—"
    links = [f'<a href="{html.escape(c["file"])}">gốc</a>']
    if c.get("overlay"):
        links.append(f'<a href="{html.escape(c["overlay"])}">có lớp phủ</a>')
    return " · ".join(links)


def render_report(
    metrics: dict[str, Any], rallies_rows: list[dict[str, Any]], clips: dict[int, dict] | None = None
) -> str:
    meta = metrics.get("meta", {})
    players = metrics.get("players", {})
    rows = "".join(
        f"<tr><td>{html.escape(pid)}</td><td>{_fmt(b['K15_distance_m']['value'], 1)}</td>"
        f"<td>{_fmt(b['K16_max_speed_mps']['value'])}</td><td>{_fmt(b['K17_avg_speed_in_rally_mps']['value'])}</td></tr>"
        for pid, b in players.items()
    )
    rally_rows = "".join(
        f"<tr><td>{int(r['rally_id'])}</td><td>{_fmt(r['t_start'], 1)}</td><td>{_fmt(r['t_end'], 1)}</td>"
        f"<td>{_fmt(r['end_reason'])}</td><td>{_clip_links(r, clips or {})}</td></tr>"
        for r in rallies_rows
    )
    n_rallies = metrics.get("match", {}).get("n_rallies", {}).get("count")
    return f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Báo cáo trận đấu</title><style>{_CSS}</style></head>
<body><main>
<h1>Báo cáo trận đấu pickleball</h1>
<p class="muted">Video: {_fmt(meta.get("video"))} · Thời lượng: {_fmt(meta.get("duration_s"), 1)} giây ·
Chế độ: {"đánh đôi" if meta.get("mode") == "doubles" else "đánh đơn"}</p>
<p class="note">Bản báo cáo tối giản của mốc M0. Điểm số, cú đánh và kỹ thuật sẽ có ở các mốc sau.</p>
<h2>Tóm tắt</h2>
<p>Số pha bóng (ước lượng theo hoạt động của bóng): <strong>{_fmt(n_rallies)}</strong></p>
<h2>Vận động của người chơi</h2>
<table><thead><tr><th>Người chơi</th><th>Quãng đường (m)</th><th>Tốc độ tối đa (m/s)</th>
<th>Tốc độ TB trong pha bóng (m/s)</th></tr></thead><tbody>{rows}</tbody></table>
<h2>Danh sách pha bóng</h2>
<table><thead><tr><th>#</th><th>Bắt đầu (s)</th><th>Kết thúc (s)</th><th>Lý do kết thúc</th><th>Video</th></tr></thead>
<tbody>{rally_rows}</tbody></table>
</main></body></html>
"""


def write_report(out_dir: str | Path) -> Path:
    out = Path(out_dir)
    metrics = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    try:
        rallies = read_table(out, "rallies").to_dict("records")
    except FileNotFoundError:
        rallies = []
    path = out / "report.html"
    path.write_text(render_report(metrics, rallies, current_clips(out)), encoding="utf-8")
    return path


def current_clips(out: Path) -> dict[int, dict]:
    """`pba clips`' index entries by rally (SPEC 5.10), only while the tables they were drawn from are the run's
    (run.json `clips_tables`): a reanalysis that changed an id, a score or a rally links nothing until `pba clips`."""
    from .clips import tables_digest

    index, run_file = out / "clips" / "index.json", out / "run.json"
    if not index.exists() or not run_file.exists():
        return {}
    drawn = json.loads(run_file.read_text(encoding="utf-8")).get("clips_tables")
    if drawn != tables_digest(out):
        return {}
    return {int(c["rally_id"]): c for c in json.loads(index.read_text(encoding="utf-8"))["clips"]}
