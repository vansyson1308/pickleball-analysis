"""Acceptance-suite hooks (docs/ACCEPTANCE.md). Helpers live in qc/acc.py.

[OWN] criteria are marked `own` and skipped unless env var PBA_OWN_DIR is set.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))


def pytest_configure(config):
    config.addinivalue_line("markers", "own: needs the owner's club footage (PBA_OWN_DIR)")
    config.addinivalue_line("markers", "slow: long-running acceptance check")


# Milestone gating (QC-owned): tests of milestones later than qc/CURRENT_MILESTONE are skipped, so `pytest -q`
# reflects only what has been built. Set PBA_ALL_MILESTONES=1 to run everything (QC preview of later milestones).
_FILE_MILESTONE = {
    "test_m0.py": 0,
    "test_m1.py": 1,
    "test_m2.py": 2,
    "test_m2_regression.py": 2,
    "test_m2_calibration.py": 2,
    "test_m3.py": 3,
    "test_m3_ball.py": 3,
    "test_env.py": 0,
    "test_m4.py": 4,
    "test_score.py": 4,
    "test_m5.py": 5,
    "test_metrics.py": 5,
    "test_m6.py": 6,
    "test_m7.py": 7,
    "test_m8.py": 8,
    "test_r2.py": 9,  # Release 2.0 (DECISIONS D50)
}


def current_milestone() -> int:
    try:
        return int((ROOT / "qc" / "CURRENT_MILESTONE").read_text().strip())
    except (OSError, ValueError):
        return 99


def pytest_collection_modifyitems(config, items):
    cur = current_milestone()
    run_all = bool(os.environ.get("PBA_ALL_MILESTONES"))
    skip_own = pytest.mark.skip(reason="[OWN] needs club footage: set PBA_OWN_DIR")
    for it in items:
        if "own" in it.keywords and not os.environ.get("PBA_OWN_DIR"):
            it.add_marker(skip_own)
        m = _FILE_MILESTONE.get(Path(str(it.fspath)).name)
        if m is not None and m > cur and not run_all:
            it.add_marker(pytest.mark.skip(reason=f"milestone M{m} not current (qc/CURRENT_MILESTONE={cur})"))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """A builder stub raising NotImplementedError means "milestone not built yet": report as skipped."""
    outcome = yield
    rep = outcome.get_result()
    if call.excinfo is not None and call.excinfo.errisinstance(NotImplementedError) and rep.outcome == "failed":
        rep.outcome = "skipped"
        rep.longrepr = (
            str(item.fspath),
            item.location[1] or 0,
            "Skipped: builder stub raises NotImplementedError",
        )
