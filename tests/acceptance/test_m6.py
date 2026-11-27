"""M6 — Pose & technique (AC-6.1, AC-6.2; AC-6.3/6.4 are QC reviews / W timing).

Fixtures: qc/fixtures/pose_cases.json (regenerate with qc/fixtures/make_pose_fixtures.py).
QC readings:
- knee_angle_deg works on the (17,3) pixel array (u, v, conf) as delivered in FrameDetections.pose.
- technique-table verdicts are compared case-insensitively; for serve_legality FAULT/OK/UNCERTAIN are
  equivalent to flag/ok/uncertain. A GT case is matched to a builder row with the same check, the same
  (IDF1-mapped) player and a shot whose frame is within +-3 frames of the GT frame; a missing row counts
  as wrong. GT cases exist only where the situation is far from any plausible threshold
  (qc/sim/technique_gt.py). Readiness checks are evaluated at the opponent's contact.
- M6 Answer 56 (QC 2026-11-27): serve_legality's 7.C.2 truth is camera-aware (`technique_gt._paddle_up_truth`); a
  paddle-up serve the camera cannot tell from a legal level paddle is UNCERTAIN. serve_legality is scored on the serves
  the product found (a hitter's shot within +-3 frames): an unfound serve is AC-4.7's carried F-v2-60, not counted twice.
- M6 round 2 (QC 2026-11-27, DECISIONS D29): `technique_cases_low`, a D-PUB-like camera (1.9 m high, 2.7 m behind,
  2.2 m aside). Per check, on the cases whose shot / opponent contact the product found: agreement >= .85; pooled over
  the checks, confident wrong verdicts (ok <-> flag, OK <-> FAULT) <= .05.
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from qc.acc import ROOT, analyzed, id_mapping, require
from qc.sim import scenarios as S

FIX = json.loads((ROOT / "qc" / "fixtures" / "pose_cases.json").read_text(encoding="utf-8"))
CHECKS = [
    "ready_position",
    "set_at_opponent_contact",
    "early_prep",
    "contact_in_front",
    "knee_vs_waist_bend",
    "stationary_at_contact",
    "backpedal",
    "serve_legality",
]
NORM = {"fault": "flag", "ok": "ok", "uncertain": "uncertain", "flag": "flag", "replay": "uncertain"}


def _tech():
    return require("pickleball_analysis.technique", "angle_deg", "knee_angle_deg", "serve_legality")


@pytest.mark.parametrize("case", FIX["angle_cases"], ids=lambda c: f"{c['deg']}")
def test_ac_6_1_angle_deg(case):
    t = _tech()
    assert t.angle_deg(
        np.array(case["a"], float), np.array(case["b"], float), np.array(case["c"], float)
    ) == pytest.approx(case["deg"], abs=0.05)


@pytest.mark.parametrize("case", FIX["knee_cases"], ids=lambda c: f"{c['side']}-{c['expected_deg']}")
def test_ac_6_1_knee_angle(case):
    t = _tech()
    kp = np.array(case["kp17"], dtype=float)
    assert t.knee_angle_deg(kp, case["side"]) == pytest.approx(case["expected_deg"], abs=0.5)


@pytest.mark.parametrize("case", FIX["serve_cases"], ids=lambda c: c["name"])
def test_ac_6_2_serve_legality_fixtures(case):
    t = _tech()
    from pickleball_analysis.types import Box

    pb = Box(*case["paddle_box"])
    out = t.serve_legality(np.array(case["kp17"], dtype=float), pb, tuple(case["contact_uv"]))
    assert out in ("FAULT", "UNCERTAIN", "OK")
    assert out == case["expected"], (case["name"], out)


def test_ac_6_2_serve_legality_low_conf_everything():
    t = _tech()
    kp = np.array(FIX["serve_cases"][0]["kp17"], dtype=float)
    kp[:, 2] = 0.05
    assert t.serve_legality(kp, None, tuple(FIX["serve_cases"][0]["contact_uv"])) == "UNCERTAIN"


@pytest.fixture(scope="module")
def tech_run():
    require("pickleball_analysis", "analyze_detections")
    sc = S.technique_cases()
    md = analyzed(sc)
    if md.technique is None or len(md.technique) == 0:
        pytest.skip("technique table empty (M6 not built yet)")
    return sc, md


def _score(sc, md, check, found_only=False):
    """[(truth, read)] per GT case; read None = no row. found_only keeps cases whose shot (the hitter's for hitter
    checks and the serve, any shot at that frame for readiness checks) the product found."""
    gt = sc.gt.technique
    gt = gt[gt["check"] == check]
    inv = {g: p for p, g in id_mapping(md, sc)["mapping"].items()}
    tech = md.technique.merge(md.shots[["shot_id", "frame"]], on="shot_id", how="left")
    tech = tech[tech["check"] == check]
    out = []
    for _, r in gt.iterrows():
        pid = inv.get(r["player_id"])
        if found_only:
            near = md.shots[(md.shots["frame"] - r["frame"]).abs() <= 3]
            if check not in ("ready_position", "set_at_opponent_contact"):
                near = near[near["player_id"] == pid]
            if len(near) == 0:
                continue
        cand = tech[(tech["player_id"] == pid) & ((tech["frame"] - r["frame"]).abs() <= 3)]
        read = None if len(cand) == 0 else NORM.get(str(cand.iloc[0]["verdict"]).lower(), "?")
        out.append((NORM[str(r["verdict"]).lower()], read))
    return out


@pytest.mark.parametrize("check", CHECKS)
def test_ac_6_2_checks_on_sim(tech_run, check):
    sc, md = tech_run
    n_gt = int((sc.gt.technique["check"] == check).sum())
    assert n_gt >= 5, f"QC scenario has too few {check} cases"
    pairs = _score(sc, md, check, found_only=check == "serve_legality")
    assert len(pairs) >= 5, (check, "too few found cases", len(pairs))
    ok = [t == r for t, r in pairs]
    assert np.mean(ok) >= 0.90, (check, float(np.mean(ok)), len(ok))


@pytest.fixture(scope="module")
def tech_run_low():
    require("pickleball_analysis", "analyze_detections")
    sc = S.technique_cases_low()
    md = analyzed(sc)
    if md.technique is None or len(md.technique) == 0:
        pytest.skip("technique table empty (M6 not built yet)")
    return sc, md


@pytest.mark.parametrize("check", CHECKS)
def test_m6r2_low_camera_checks(tech_run_low, check):
    sc, md = tech_run_low
    pairs = _score(sc, md, check, found_only=True)
    assert len(pairs) >= 5, (check, "too few found cases", len(pairs))
    ok = [t == r for t, r in pairs]
    assert np.mean(ok) >= 0.85, (check, float(np.mean(ok)), len(ok))


def test_m6r2_low_camera_confident_wrong(tech_run_low):
    sc, md = tech_run_low
    pairs = [p for c in CHECKS for p in _score(sc, md, c, found_only=True)]
    wrong = sum(t in ("ok", "flag") and r in ("ok", "flag") and t != r for t, r in pairs)
    assert wrong / max(len(pairs), 1) <= 0.05, (wrong, len(pairs))


def test_ac_6_2_serve_verdicts_vocabulary(tech_run):
    sc, md = tech_run
    v = md.technique[md.technique["check"] == "serve_legality"]["verdict"].astype(str).str.lower()
    assert set(v) <= {"fault", "uncertain", "ok", "flag"}


@pytest.mark.own
def test_ac_6_3_keyframes_own():
    pytest.skip("AC-6.3 is a QC keyframe review on D-OWN")
