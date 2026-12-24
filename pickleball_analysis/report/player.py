"""The guided review of a fix, «Xem lỗi» (SPEC v2.23, DECISIONS D37): the coach confirms or rejects each fix of
"3 điều cần sửa" by watching its moments before the session.

Each `li.fix` gets `button.review` with its count of moments. The page carries `script#moments` (application/json):
{"fixes": [{"player", "kpi", "moments": [{"rally_id", "clip", "s", "caption", "overlay"}]}]}, one entry per fix in page
order, each moment the clip and offset its link opens (`clip#t=s`, s to one decimal: `html.moment_at`), what the link
says and the rally's overlay clip (the index's, else null; v2.24, F-v2-74); a KPI without evidence moments links its
rallies' clips at the rally's start (`html.rally_start`, Answer 84 b). `dialog#review-player` (player.js, player.css)
plays a fix's moments in one `<video>` — the overlay clip when there is one (the same span, so the same offset), so the
coach sees who is who — under a `.title` naming the fix (its player and what its card says): from LEAD_S before each to
LEAD_S after it, that window twice, then the next, stopping after the last; previous / next, 0.5x and close buttons,
keys ←, →, space, Esc. Offline (the clips' relative paths, the script and style inline), hidden in print.
"""

from __future__ import annotations

import json
from pathlib import Path

from .html import Run, moment_at

HERE = Path(__file__).resolve().parent
LEAD_S = 1.5  # a moment plays from this long before it to this long after it (SPEC v2.23); the dialog's data-lead-s


def fix_moments(run: Run, pid: str, key: str) -> list[dict]:
    """The moments a fix's links open, in their order (`sections.moments`' links): its first `report.max_clips`
    evidence moments with a clip, else its first rallies with a clip, each at the rally's start; with its overlay."""
    from .sections import measured

    block, found = run.metrics["players"][pid], []
    if key not in (block.get("evidence") or {}):
        ids = sorted(int(i) for i in (block.get("rally_ids", {}).get(key) or []))[: run.k]
        shown = [({"rally_id": i, "t": run.clips[i]["t_start"]}, f"pha {i}") for i in ids if i in run.clips]
    else:
        shown = [(m, None) for m in block["evidence"][key][: run.k]]
    for m, words in shown:
        caption, clip, s = moment_at(m, run.clips, "" if words else measured(key, m))
        rid = int(m["rally_id"])
        if clip:
            overlay = run.clips[rid].get("overlay") or None
            found.append({"rally_id": rid, "clip": clip, "s": s, "caption": words or caption, "overlay": overlay})
        elif rid in run.clips and run.state_video:
            found.append({"rally_id": rid, "clip": run.state_video, "s": s, "caption": words or caption,
                          "overlay": None, "state_overlay": True})  # fmt: skip
    return found


def button(run: Run, pid: str, key: str) -> str:
    """A fix's `button.review` with its count of moments (disabled without one)."""
    n = len(fix_moments(run, pid, key))
    return (f'<button type="button" class="review"{"" if n else " disabled"} aria-haspopup="dialog">▶ Xem lỗi · {n} '
            "lần</button>")  # fmt: skip


def moments(run: Run) -> dict:
    """`script#moments`' document: per fix of "3 điều cần sửa", in page order, its player, KPI and moments."""
    from .sections import fixes

    found = fixes(run.metrics.get("players", {}), dict(run.rep.targets), int(run.rep.min_n), run.trend)
    return {"fixes": [{"player": pid, "kpi": key, "moments": fix_moments(run, pid, key)} for _, pid, key, *_ in found]}


DIALOG = f"""<dialog id="review-player" aria-label="Xem lỗi" data-lead-s="{LEAD_S}">
<p class="title"></p>
<div class="review-stage"><video controls playsinline preload="auto"></video><canvas class="review-ov"></canvas></div>
<p class="caption" aria-live="polite"></p>
<div class="ctl"><button type="button" class="prev">◀ Trước</button><button type="button" class="next">Sau ▶</button>
<button type="button" class="slow" aria-pressed="false">Chậm 0,5×</button><button type="button" class="close">Đóng</button>
</div><p class="keys">Mỗi lần xem chạy hai lượt, từ 1,5 s trước đến 1,5 s sau, rồi sang lần sau · phím ← → chuyển lần,
phím cách dừng / chạy, Esc đóng.</p></dialog>"""


def page(run: Run) -> str:
    """The moments' JSON, the dialog, its style and its script, for the end of the page's body."""
    data = json.dumps(moments(run), ensure_ascii=False).replace("<", "\\u003c")  # no tag can open or close in it
    style, script = ((HERE / f"player.{ext}").read_text(encoding="utf-8") for ext in ("css", "js"))
    return (f'<script type="application/json" id="moments">{data}</script>\n{DIALOG}\n<style>{style}</style>\n'
            f"<script>{script}</script>\n")  # fmt: skip


__all__ = ["LEAD_S", "button", "fix_moments", "moments", "page"]
