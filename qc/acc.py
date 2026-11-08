"""Helpers for tests/acceptance (QC-owned). Imported by the acceptance tests as `qc.acc`."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def require(module: str, *attrs: str):
    """importorskip a builder module and skip if any attribute is missing (milestone not built).

    Gate: the root package must already re-export the API contract (`analyze_detections`, M0); before
    that nothing downstream is meaningful (and stale installs can mix old/new submodules)."""
    root = pytest.importorskip("pickleball_analysis")
    if not hasattr(root, "analyze_detections"):
        pytest.skip("pickleball_analysis does not export the API contract yet (M0 not built)")
    mod = pytest.importorskip(module)
    for a in attrs:
        if not hasattr(mod, a):
            pytest.skip(f"{module}.{a} not implemented yet")
    return mod


_ANALYZED: dict = {}


def analyzed(scenario, roster: bool = False):
    """Run the builder's analyze_detections on a QC scenario (cached per scenario name + full config + mode;
    QC fix 2026-11-07: the key used to be the name only, so variants made by `with_noise` collided).

    roster=False: fully automatic mode (no roster given). roster=True: the semi-automatic mode of DECISIONS.md D2 —
    the scenario's players are tagged once each (`Scenario.roster()`); skipped until the builder ships
    `types.Roster` / `types.RosterEntry` (API_CONTRACT)."""
    pa = require("pickleball_analysis", "analyze_detections")
    if roster:
        require("pickleball_analysis.types", "Roster", "RosterEntry")
    key = (scenario.name, repr(scenario.sim), repr(scenario.det), bool(roster))
    if key not in _ANALYZED:
        _ANALYZED[key] = pa.analyze_detections(
            scenario.stream(), scenario.fps, scenario.image_size, None, scenario.match_meta(roster=roster)
        )
    return _ANALYZED[key]


def id_mapping(md, sc):
    """IDF1-optimal mapping builder player_id -> GT player_id (players table, ground plane)."""
    from qc.sim.metrics_eval import idf1

    pred = md.players[["frame", "player_id", "x", "y"]]
    return idf1(sc.gt.players[["frame", "player_id", "x", "y"]], pred)


def team_map(md, sc):
    from qc.sim.metrics_eval import team_mapping

    m = id_mapping(md, sc)["mapping"]
    return team_mapping(m, md.players, sc.gt.players)


def importlib_has(module: str) -> bool:
    try:
        importlib.import_module(module)
        return True
    except Exception:
        return False
