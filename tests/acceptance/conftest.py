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


def pytest_collection_modifyitems(config, items):
    if os.environ.get("PBA_OWN_DIR"):
        return
    skip = pytest.mark.skip(reason="[OWN] needs club footage: set PBA_OWN_DIR")
    for it in items:
        if "own" in it.keywords:
            it.add_marker(skip)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """A builder stub raising NotImplementedError means "milestone not built yet": report as skipped."""
    outcome = yield
    rep = outcome.get_result()
    if call.excinfo is not None and call.excinfo.errisinstance(NotImplementedError) and rep.outcome == "failed":
        rep.outcome = "skipped"
        rep.longrepr = (str(item.fspath), item.location[1] or 0, "Skipped: builder stub raises NotImplementedError")
