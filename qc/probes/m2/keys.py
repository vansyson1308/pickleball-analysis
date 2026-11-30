"""QC probe: complexity budget of the identity stage (ACCEPTANCE v2 AC-2.6 / P6).

Prints the number of keys under `players:` in config/default.yaml (budget ≤ 25) and the line count of the identity code
(pickleball_analysis/track/ without ball.py; hard cap 1,050 until M2 closes). Exit code 1 when a budget is exceeded.

    python qc/probes/m2/keys.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
KEY_BUDGET = 25
LINE_BUDGET = 1050  # hard cap until M2 closes (ACCEPTANCE P6, 2026-11-09; rationale docs/IDENTITY_SOLVER.md)


def count_keys(d) -> int:
    """A scalar = 1. A list of <= 2 numbers = 1 (a prior given as mean/sigma or a range is one concept).
    Longer lists count per element (packing parameters into lists is not a way around the budget)."""
    if isinstance(d, dict):
        return sum(count_keys(v) for v in d.values())
    if isinstance(d, (list, tuple)):
        return 1 if len(d) <= 2 else len(d)
    return 1


def main() -> int:
    cfg = yaml.safe_load((ROOT / "config" / "default.yaml").read_text(encoding="utf-8"))
    n_keys = count_keys(cfg.get("players", {}))
    lines = 0
    files = []
    for p in sorted((ROOT / "pickleball_analysis" / "track").glob("*.py")):
        if p.name in ("ball.py", "__init__.py"):
            continue
        n = sum(1 for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#"))
        files.append((p.name, n))
        lines += n
    print(f"players: keys = {n_keys} (budget {KEY_BUDGET})")
    print(f"identity code lines (non-blank, non-comment) = {lines} (cap {LINE_BUDGET})")
    for name, n in files:
        print(f"  {name:20s} {n}")
    ok = n_keys <= KEY_BUDGET and lines <= LINE_BUDGET
    print("OK" if ok else "OVER BUDGET")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
