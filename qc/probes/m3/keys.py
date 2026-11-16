"""QC probe: complexity budget of the ball stage (ACCEPTANCE P6, re-set with M3 on 2026-11-11).

Counts the keys under `ball:`, `hits:` and `bounces:` in config/default.yaml (budget 28 from round 4, 24 before;
`ball:` <= 14) and the non-blank, non-comment lines of the ball/event code: pickleball_analysis/track/ball*.py,
pickleball_analysis/physics/, pickleball_analysis/events/{hits,bounces,contact}*.py (cap 1,350 for the whole of M3 from
round 5 — 1,200 until 2026-11-16, +150 for the contact evidence/typing of round 5 and nothing else; the 2-D tracker of
round 1 <= 350). Exit code 1 when a budget is exceeded.

    python qc/probes/m3/keys.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
KEY_BUDGET, BALL_KEY_BUDGET = 28, 14  # 24 until 2026-11-13; +4 for the 3-D fit of round 4, nothing else
LINE_BUDGET, TRACK_LINE_BUDGET = 1350, 350  # 1200 until 2026-11-16 (round 5: +150 for contact typing)


def count_keys(d) -> int:
    """A scalar = 1. A list of <= 2 numbers = 1 (a mean/sigma or a range is one concept); longer lists count per element."""
    if isinstance(d, dict):
        return sum(count_keys(v) for v in d.values())
    if isinstance(d, (list, tuple)):
        return 1 if len(d) <= 2 else len(d)
    return 1


def code_lines(p: Path) -> int:
    return sum(1 for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#"))


def main() -> int:
    cfg = yaml.safe_load((ROOT / "config" / "default.yaml").read_text(encoding="utf-8"))
    keys = {k: count_keys(cfg.get(k, {})) for k in ("ball", "hits", "bounces")}
    pkg = ROOT / "pickleball_analysis"
    track = sorted((pkg / "track").glob("ball*.py"))
    rest = sorted((pkg / "physics").glob("*.py")) if (pkg / "physics").is_dir() else []
    rest += sorted((pkg / "events").glob("hits*.py")) + sorted((pkg / "events").glob("bounces*.py"))
    rest += sorted((pkg / "events").glob("contact*.py"))
    n_track = sum(code_lines(p) for p in track)
    n_all = n_track + sum(code_lines(p) for p in rest if p.name != "__init__.py")
    print(f"keys: {keys} = {sum(keys.values())} (budget {KEY_BUDGET}; ball <= {BALL_KEY_BUDGET})")
    print(f"2-D tracker lines (track/ball*.py) = {n_track} (cap {TRACK_LINE_BUDGET})")
    print(f"ball + event code lines = {n_all} (cap {LINE_BUDGET})")
    for p in track + rest:
        print(f"  {p.relative_to(pkg)!s:28s} {code_lines(p)}")
    ok = (
        sum(keys.values()) <= KEY_BUDGET
        and keys["ball"] <= BALL_KEY_BUDGET
        and n_track <= TRACK_LINE_BUDGET
        and n_all <= LINE_BUDGET
    )
    print("OK" if ok else "OVER BUDGET")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
