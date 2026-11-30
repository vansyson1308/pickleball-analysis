"""The app's one page (SPEC v2.24): page.html with app.css and app.js, the review page's court clicker
(report/court.html, report/court.js: `mountCourt`) and the data the script starts from (the token, the stages, the
court's named points and lines)."""

from __future__ import annotations

import json

from .. import __version__
from ..config import load_config
from ..geometry import CALIB_POINTS_WORLD, COURT_KEYPOINTS_WORLD, COURT_LINES
from ..report.court import LABELS
from ..stages import OUTPUT
from .server import HERE, REPORT, mean_limit


def render(app) -> str:
    cfg = load_config()
    court = {"names": [dict(name=n, label=label, xyz=list(xyz))
                       for (n, xyz), label in zip(CALIB_POINTS_WORLD.items(), LABELS, strict=True)],
             "lines": [[COURT_KEYPOINTS_WORLD[a].tolist(), COURT_KEYPOINTS_WORLD[b].tolist()] for a, b in COURT_LINES],
             "min_points": int(cfg.court.min_kps), "point_warn_px": float(cfg.calib.manual_point_warn_px)}  # fmt: skip
    data = {"token": app.token, "library": str(app.library), "stages": list(OUTPUT), "version": __version__,
            "court": court, "max_mean_px": mean_limit(cfg)}  # fmt: skip
    read = lambda p: p.read_text(encoding="utf-8")  # noqa: E731
    return (read(HERE / "page.html").replace("__STYLE__", read(HERE / "app.css"))
            .replace("__COURT__", read(REPORT / "court.html"))
            .replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))
            .replace("__SCRIPT__", read(REPORT / "court.js") + "\n" + read(HERE / "app.js")))  # fmt: skip
