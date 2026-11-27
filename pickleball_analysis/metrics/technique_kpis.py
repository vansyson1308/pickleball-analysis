"""K22 / K23 from the technique table (SPEC §7, ACCEPTANCE AC-6.5): per player and check, the counts of ok / flag /
uncertain and their shares of that check's rows (uncertain included); early_prep's prep_lead_ms, whatever its verdict."""

from __future__ import annotations

from typing import Any

import pandas as pd

from .layout import TECHNIQUE_CHECKS, VERDICTS, dist


def fill(technique: pd.DataFrame | None, out: dict[str, Any]) -> None:
    """Fill K22 and K23 of every player block; left null when the technique table is empty (no pose)."""
    if technique is None or not len(technique):
        return
    for pid, block in out["players"].items():
        mine = technique[technique.player_id.astype(str) == pid]
        for check in TECHNIQUE_CHECKS:
            verdicts = mine.verdict[mine.check == check].astype(str).str.lower()
            n = len(verdicts)
            block["K22_technique"][check] = {
                "counts": {v: int((verdicts == v).sum()) for v in VERDICTS},
                "pct": {v: float((verdicts == v).sum()) / n if n else None for v in VERDICTS},
            }
        block["K23_prep_lead_ms"] = dist(pd.to_numeric(mine.value[mine.check == "early_prep"], errors="coerce"))
