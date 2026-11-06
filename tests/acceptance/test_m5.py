"""M5 — Metrics on D-SYN (AC-5.3; AC-5.1/5.2 numerics live in test_metrics.py).

QC readings: K3 error = |builder per-player median - GT per-player median| (GT from qc/sim/metrics_eval.py
with the K3 reading of test_metrics.py), median over the 4 players <= 0.2 s. K18 error per team =
|builder mean - GT mean| <= 0.15 m, where the GT mean is taken over in-rally frames or over all frames,
whichever is closer (SPEC does not say which frames K18 covers).
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from qc.acc import ROOT, analyzed, id_mapping, require, team_map
from qc.sim import metrics_eval as me
from qc.sim import scenarios as S


@pytest.fixture(scope="module")
def run():
    require("pickleball_analysis", "analyze_detections")
    sc = S.end_change_match()
    md = analyzed(sc)
    if not md.metrics or "players" not in md.metrics:
        pytest.skip("metrics not computed yet (M5)")
    return sc, md


def test_ac_5_3_kitchen_arrival(run):
    sc, md = run
    gt = me.kitchen_arrival_gt(sc.gt)
    mp = id_mapping(md, sc)["mapping"]
    errs = []
    for pid, gid in mp.items():
        k = md.metrics["players"][pid]["K3_kitchen_arrival_s"]
        g = gt[gt["player_id"] == gid]["k3"].dropna()
        if len(g) == 0 or k.get("median") is None:
            continue
        errs.append(abs(k["median"] - float(g.median())))
    assert len(errs) == 4
    assert np.median(errs) <= 0.2, errs


def test_ac_5_3_partner_distance(run):
    sc, md = run
    tm = team_map(md, sc)
    g_in = me.partner_distance_gt(sc.gt, in_rally_only=True)
    g_all = me.partner_distance_gt(sc.gt, in_rally_only=False)
    for bt, gt_team in tm.items():
        v = md.metrics["teams"][bt]["K18_partner_distance_m"]["mean"]
        err = min(abs(v - g_in[gt_team]), abs(v - g_all[gt_team]))
        assert err <= 0.15, (bt, v, g_in[gt_team], g_all[gt_team])


def test_ac_5_2_schema_on_sim(run):
    sc, md = run
    schema = ROOT / "schemas" / "metrics.schema.json"
    assert schema.exists()
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.validate(
        json.loads(json.dumps(md.metrics, default=float)), json.loads(schema.read_text(encoding="utf-8"))
    )


def test_compute_metrics_matches_pipeline(run):
    sc, md = run
    mod = require("pickleball_analysis.metrics", "compute_metrics")
    m2 = mod.compute_metrics(md, None)
    assert set(m2["players"]) == set(md.metrics["players"])
