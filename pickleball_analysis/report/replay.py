"""2-D and 3-D rally replay dialog for report.html (SPEC v2.30, WP4).

Draws the court to scale, the four players, the ball's flights and contacts from `game_state.json` alone.
2-D canvas always; 3-D view uses vendored local `three.min.js` (MIT) loaded dynamically ONLY when opened."""

from __future__ import annotations

import shutil
from pathlib import Path

from .html import Run

HERE = Path(__file__).resolve().parent

DIALOG = """<dialog id="replay" aria-label="Phát lại pha bóng 2D / 3D" data-view="2d">
<div class="rp-head">
  <h3 class="rp-title">Phát lại pha bóng</h3>
  <button type="button" id="rp-close">Đóng</button>
</div>
<div class="rp-stage">
  <canvas id="replay-2d" width="640" height="380" aria-label="Sân 2D theo tỉ lệ"></canvas>
  <canvas id="replay-3d" width="640" height="380" aria-label="Sân 3D Three.js"></canvas>
</div>
<div class="rp-scrub">
  <input type="range" id="rp-scrub" min="0" max="1" value="0" aria-label="Tua khung hình">
  <span class="rp-time">0,0 / 0,0 s</span>
</div>
<div class="rp-ctl">
  <button type="button" id="rp-play">▶ Phát</button>
  <button type="button" data-rp-speed="0.5" aria-pressed="false">0,5×</button>
  <button type="button" data-rp-speed="1" aria-pressed="true">1×</button>
  <button type="button" data-rp-speed="2" aria-pressed="false">2×</button>
  <button type="button" id="rp-view-2d" aria-pressed="true">2D</button>
  <button type="button" id="rp-view-3d" aria-pressed="false">3D</button>
  <span class="rp-cam">
    <button type="button" data-rp-cam="near" aria-pressed="true">Cuối sân gần</button>
    <button type="button" data-rp-cam="far" aria-pressed="false">Cuối sân xa</button>
    <button type="button" data-rp-cam="top" aria-pressed="false">Từ trên cao</button>
  </span>
</div>
<p class="rp-caption" aria-live="polite"></p>
</dialog>
"""


def copy_three(out: Path) -> None:
    """Copy local vendored Three.js (MIT) + licence beside `report.html` (never statically `<script src>`-ed)."""
    for name in ("three.min.js", "THREE_LICENSE.txt"):
        src = HERE / name
        if src.is_file():
            dst = out / name
            if not dst.is_file() or dst.stat().st_size != src.stat().st_size:
                shutil.copy2(src, dst)


def page(run: Run) -> str:
    """Dialog HTML + inline CSS + inline JS (loaded dynamically when replay opens; zero static three.js tag)."""
    del run
    css = (HERE / "replay.css").read_text(encoding="utf-8")
    js = (HERE / "replay.js").read_text(encoding="utf-8")
    return f"{DIALOG}<style>{css}</style>\n<script>{js}</script>\n"


__all__ = ["DIALOG", "copy_three", "page"]
