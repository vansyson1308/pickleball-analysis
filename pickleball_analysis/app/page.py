"""The app's one page (SPEC v2.24, v2.25): page.html with app.css (the report's tokens, Open Sans from /fonts/) and
app.js, the review page's court clicker (report/court.html, report/court.js: `mountCourt`) and the data the script
starts from (the token, the stages, the court's named points and lines)."""

from __future__ import annotations

import json

from .. import __version__
from ..config import load_config
from ..geometry import CALIB_POINTS_WORLD, COURT_KEYPOINTS_WORLD, COURT_LINES
from ..report.court import LABELS
from ..report.html import UNICODE
from ..stages import OUTPUT
from .server import FONT_RE, HERE, REPORT, mean_limit

# the review page's clicker (report/court.*, the tables' code: left as is) in the app's words; the app solves the court
APP_WORDS = {
    "Camera được giải khi chạy lại.": "Bấm «Giải sân» để giải camera.",
    "Mở video gốc để chọn khung.": "Chọn khung khác bằng thanh trượt.",
    "; không thể lưu.": "; chưa giải sân được.",
    ">Lưu points.json</button>": ">Giải sân</button>",
}


def clicker(name: str) -> str:
    text = (REPORT / name).read_text(encoding="utf-8")
    for old, new in APP_WORDS.items():
        text = text.replace(old, new)
    return text


def fonts() -> str:
    """The report's Open Sans 400 / 600 / 700 / 800, served by the app from report/fonts/ (not inlined)."""
    return "".join(f"@font-face{{font-family:'Open Sans';font-weight:{m[2]};font-display:swap;src:url(/fonts/{m[0]}) "
                   f"format('woff2');unicode-range:{UNICODE[m[1]]}}}\n"
                   for f in sorted((REPORT / "fonts").iterdir()) if (m := FONT_RE.fullmatch(f.name)))  # fmt: skip


def render(app) -> str:
    cfg = load_config()
    court = {"names": [dict(name=n, label=label, xyz=list(xyz))
                       for (n, xyz), label in zip(CALIB_POINTS_WORLD.items(), LABELS, strict=True)],
             "lines": [[COURT_KEYPOINTS_WORLD[a].tolist(), COURT_KEYPOINTS_WORLD[b].tolist()] for a, b in COURT_LINES],
             "min_points": int(cfg.court.min_kps), "point_warn_px": float(cfg.calib.manual_point_warn_px)}  # fmt: skip
    data = {"token": app.token, "library": str(app.library), "stages": list(OUTPUT), "version": __version__,
            "court": court, "max_mean_px": mean_limit(cfg)}  # fmt: skip
    read = lambda p: p.read_text(encoding="utf-8")  # noqa: E731
    return (read(HERE / "page.html").replace("__STYLE__", fonts() + read(HERE / "app.css"))
            .replace("__COURT__", clicker("court.html"))
            .replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))
            .replace("__SCRIPT__", clicker("court.js") + "\n" + read(HERE / "app.js")))  # fmt: skip
