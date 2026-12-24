"""Tests for WP7 (AC-8.8): one rally in, a rally report out.

Verifies BOTH:
1. A simulated single rally (no serve set-up required, `clip_mode="auto"`).
2. One D-PUB rally cut from Daytona's stored detections (`runs/m7r4/final/pirates-daytona/detections.jsonl.gz`, no new
   detection run) — skipped cleanly when the local frozen detections file is absent (CI).
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from pickleball_analysis.calib.camera import Camera
from pickleball_analysis.config import load_config
from pickleball_analysis.io.detections import DETECTIONS_FILE, load_detections
from pickleball_analysis.io.writers import read_table, write_match
from pickleball_analysis.pipeline import analyze_detections
from pickleball_analysis.report import write_report
from pickleball_analysis.state import write_game_state

ROOT = Path(__file__).resolve().parents[2]
DAYTONA_FROZEN = ROOT / "runs" / "m7r4" / "final" / "pirates-daytona"


def _check_single_rally_report(md, out: Path, cfg) -> str:
    assert md.metrics["meta"].get("clip_mode") == "rally"
    assert md.metrics["score"]["final"] == [None, None] and md.metrics["score"]["games"] == []
    assert len(md.rallies) == 1
    assert len(md.shots) >= 2 and md.shots.player_id.notna().all()
    assert md.rallies.score_after.isna().all()
    write_match(md, out)
    write_game_state(md, out)
    html_path = write_report(out, cfg)
    html = html_path.read_text(encoding="utf-8")
    assert "một pha bóng" in html.lower()
    assert "Tỉ số cuối" not in html
    assert 'li class="fix"' not in html  # nothing claimed below report.min_n (10)
    assert 'id="state-stage"' in html and 'id="replay"' in html and 'class="replay-btn"' in html
    assert 'id="ky-thuat"' in html
    return html


def test_single_rally_simulated_without_serve_setup(tmp_path):
    """A simulated single rally starting mid-exchange (no serve setup): mode='auto' detects single rally."""
    from qc.sim import scenarios as S

    sc = S.clean(n_rallies=6)
    cfg = load_config()
    stream = sorted(sc.stream(), key=lambda fd: fd.frame)
    # Pick a multi-shot rally and slice AFTER its serve (mid-rally, no serve setup)
    r0 = sc.gt.rallies[sc.gt.rallies.n_shots >= 5].iloc[0]
    cut_t0 = float(r0.t_start) + 0.6
    cut_t1 = float(r0.t_end) + 0.8
    sliced = [
        replace(fd, frame=i, t=round(i / sc.fps, 6))
        for i, fd in enumerate(fd for fd in stream if cut_t0 <= fd.t <= cut_t1)
    ]
    assert len(sliced) >= 90
    md = analyze_detections(sliced, sc.fps, sc.image_size, cfg, clip_mode="auto")
    _check_single_rally_report(md, tmp_path / "sim_rally", cfg)


def test_single_rally_cut_from_dpub_daytona_stored_detections(tmp_path):
    """One D-PUB rally cut from Daytona's stored detections (no new detection run): mode='auto' -> rally report."""
    det_path = DAYTONA_FROZEN / DETECTIONS_FILE
    if not det_path.is_file():
        pytest.skip("local Daytona frozen detections not present")
    cfg = load_config()
    run_info = json.loads((DAYTONA_FROZEN / "run.json").read_text(encoding="utf-8"))
    rallies = read_table(DAYTONA_FROZEN, "rallies")
    # Pick a clean multi-shot rally (e.g., >= 6 shots)
    chosen = rallies[rallies.n_shots >= 6].iloc[0]
    t0, t1 = float(chosen.t_start) - 0.5, float(chosen.t_end) + 1.0
    fps = float(run_info["fps_source"])
    size = (int(run_info["image_size"][0]), int(run_info["image_size"][1]))
    cam = Camera.from_dict(run_info["manual_camera"]) if run_info.get("manual_camera") else None
    stream = [fd for fd in load_detections(det_path) if t0 <= fd.t <= t1]
    assert len(stream) >= 60
    md = analyze_detections(stream, fps, size, cfg, camera=cam, clip_mode="auto")
    html = _check_single_rally_report(md, tmp_path / "daytona_rally", cfg)
    assert "Tóm tắt một pha bóng" in html
