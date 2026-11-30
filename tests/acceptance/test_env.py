"""Environment gate (QC-owned, added 2026-11-16): the pipeline runs under pandas copy-on-write.

pandas >= 3.0 always copies on write: `Series.to_numpy()` may return a READ-ONLY view. `pyproject.toml` allows
`pandas>=2.0`, and QC's container has pandas 3.0.5 / numpy 2.3.5 / Python 3.13. On `e278744` every analysis with a
fitted ball flight crashed there ("assignment destination is read-only", physics/flights.py) while it passed on the
builder's pandas 2.3.3. pandas 2.x reproduces the pandas-3 behaviour with the option `mode.copy_on_write`, so this test
turns the option on and runs one complete short analysis: it fails on both machines until the code is copy-on-write safe.
"""

from __future__ import annotations

import warnings

import pandas as pd

from qc.acc import require
from qc.sim import scenarios as S


def test_pipeline_runs_with_pandas_copy_on_write():
    pa = require("pickleball_analysis", "analyze_detections")
    sc = S.high_fps()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # pandas >= 3 warns that the option is always on
        with pd.option_context("mode.copy_on_write", True):
            md = pa.analyze_detections(sc.stream(), sc.fps, sc.image_size, None, sc.match_meta())
    assert md.ball is not None and len(md.ball) > 0
    assert md.events is not None and (md.events["type"] == "hit").any()
