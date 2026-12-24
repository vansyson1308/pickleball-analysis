"""Live state player for report.html (SPEC v2.30, WP3): plays one film (`source.mp4`) and draws players, ball,
trail, contacts and minimap on a canvas from `game_state.json` / `game_state.js`, offline (`file://`) and in the app."""

from __future__ import annotations

import json
import os
from pathlib import Path

from .html import Run, esc

HERE = Path(__file__).resolve().parent


def video_src(out: Path, clips_doc: dict | None = None) -> str:
    """Relative URL of the single source film as seen from `out/report.html`."""
    raw = (clips_doc or {}).get("video")
    if isinstance(raw, str) and raw.strip():
        p = Path(raw)
        if not p.is_absolute():
            return raw.replace("\\", "/")
        try:
            rel = os.path.relpath(p.resolve(), out.resolve()).replace("\\", "/")
            if not rel.startswith("../../../"):
                return rel
        except ValueError:
            pass
    for candidate, rel in ((out / "source.mp4", "source.mp4"), (out.parent / "source.mp4", "../source.mp4")):
        if candidate.is_file():
            return rel
    return "source.mp4"


def write_state_js(out: Path) -> Path | None:
    """Write `out/game_state.js` (`window.__PBA_STATE__=...`) beside `game_state.json` so `file://` loads without CORS."""
    src = out / "game_state.json"
    if not src.is_file():
        return None
    dst = out / "game_state.js"
    payload = src.read_text(encoding="utf-8").strip()
    dst.write_text(f"window.__PBA_STATE__={payload};\n", encoding="utf-8")
    return dst


def stage(run: Run) -> str:
    """Interactive film + overlay canvas stage (`<div id="state-stage">`, never `<section>`, hidden in print)."""
    src = esc(run.state_video or "source.mp4")
    has = "1" if run.has_state else "0"
    empty = "" if run.has_state else ' data-empty="1"'
    return (
        f'<div id="state-stage" data-has-state="{has}"{empty}>'
        '<div class="sp-head"><h3>Phim trận đấu và lớp phủ trực tiếp</h3>'
        '<span class="sp-status" aria-live="polite">Đang tải dữ liệu…</span></div>'
        '<div class="stage-wrap">'
        f'<video id="match-video" src="{src}" playsinline preload="metadata" controls></video>'
        '<canvas id="overlay-canvas" aria-label="Lớp phủ cầu thủ và bóng"></canvas>'
        "</div>"
        '<div class="sp-ctl">'
        '<button type="button" id="sp-play">▶ Phát</button>'
        '<button type="button" id="sp-back">−5 s</button>'
        '<button type="button" id="sp-fwd">+5 s</button>'
        '<button type="button" id="sp-speed">Tốc độ 1×</button>'
        '<select id="sp-rally" aria-label="Chọn pha bóng"><option value="">Chọn pha bóng…</option></select>'
        '<button type="button" id="trusted-only" aria-pressed="true">Chỉ sự kiện tin cậy</button>'
        '<button type="button" id="sp-overlay-toggle" aria-pressed="true">Lớp phủ</button>'
        '<button type="button" id="sp-map-toggle" aria-pressed="true">Sân thu nhỏ</button>'
        '<button type="button" id="sp-fs">Toàn màn hình</button>'
        "</div>"
        '<div id="mark-legend" aria-label="Chú giải dấu">'
        '<span data-mark="o"><i class="swatch" aria-hidden="true"></i>Quan sát (phát hiện)</span>'
        '<span data-mark="p"><i class="swatch" aria-hidden="true"></i>Dự đoán (đường bay)</span>'
        '<span data-mark="i"><i class="swatch" aria-hidden="true"></i>Nội suy</span>'
        "</div>"
        '<div class="sp-evbar" aria-live="polite"></div>'
        "</div>\n"
    )


def assets(run: Run) -> str:
    """Inline CSS and JS for the state player (zero external requests, passes AC-7.1 offline)."""
    del run
    css = (HERE / "state_player.css").read_text(encoding="utf-8")
    js = (HERE / "state_player.js").read_text(encoding="utf-8")
    return f"<style>{css}</style>\n<script>{js}</script>\n"


def read_clips_doc(out: Path) -> dict:
    p = out / "clips" / "index.json"
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


__all__ = ["assets", "read_clips_doc", "stage", "video_src", "write_state_js"]
