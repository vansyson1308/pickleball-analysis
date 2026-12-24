"""Unit tests for WP3: time-range `write_clips_index`, `state_player` helpers, and `pba package DIR`."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pandas as pd

from pickleball_analysis.io.writers import write_json, write_table
from pickleball_analysis.package import package_job
from pickleball_analysis.report.clips import write_clips_index
from pickleball_analysis.report.state_player import video_src, write_state_js


def test_write_clips_index_time_range_no_ffmpeg(tmp_path):
    run_dir = tmp_path / "job" / "run"
    run_dir.mkdir(parents=True)
    source = tmp_path / "job" / "source.mp4"
    source.write_bytes(b"mp4")
    write_json({"fps_source": 30.0}, run_dir / "run.json")
    write_table(
        pd.DataFrame(
            [
                {
                    "rally_id": 1,
                    "t_start": 10.0,
                    "t_end": 16.5,
                    "server_id": "A1",
                    "winner_team": "A",
                    "n_shots": 4,
                    "review_flags": "[]",
                }
            ]
        ),
        "rallies",
        run_dir,
    )
    write_table(
        pd.DataFrame([{"rally_id": 1, "shot_id": 1, "idx": 1, "frame": 300, "t": 10.0, "player_id": "A1"}]),
        "shots",
        run_dir,
    )
    idx_path = write_clips_index(run_dir, source)
    doc = json.loads(idx_path.read_text(encoding="utf-8"))
    assert doc["video"] == "../source.mp4"
    assert doc["fps"] == 30.0
    assert len(doc["clips"]) == 1
    assert doc["clips"][0]["file"] is None and doc["clips"][0]["overlay"] is None
    assert "clips_tables" in json.loads((run_dir / "run.json").read_text(encoding="utf-8"))


def test_state_player_video_src_and_state_js(tmp_path):
    run_dir = tmp_path / "job" / "run"
    run_dir.mkdir(parents=True)
    (tmp_path / "job" / "source.mp4").write_bytes(b"mp4")
    assert video_src(run_dir, {}) == "../source.mp4"
    assert video_src(run_dir, {"video": "source.mp4"}) == "source.mp4"
    (run_dir / "game_state.json").write_text('{"schema":"pba.game_state","version":1}', encoding="utf-8")
    js = write_state_js(run_dir)
    assert js == run_dir / "game_state.js"
    assert js.read_text(encoding="utf-8").startswith("window.__PBA_STATE__=")


def test_package_job_updates_status_outputs_and_zip(tmp_path, monkeypatch):
    import pickleball_analysis.report as rep
    import pickleball_analysis.report.reel as reel_mod
    import pickleball_analysis.report.share as share_mod

    job_dir = tmp_path / "job"
    run_dir = job_dir / "run"
    run_dir.mkdir(parents=True)
    (job_dir / "source.mp4").write_bytes(b"video-bytes")
    (job_dir / "status.json").write_text(
        json.dumps({"state": "done", "progress": 1.0, "package": {"state": "none", "progress": 0.0}}),
        encoding="utf-8",
    )
    (run_dir / "report.html").write_text("<html>report</html>", encoding="utf-8")
    (run_dir / "report.pdf").write_bytes(b"%PDF-1.4")
    (run_dir / "game_state.json").write_text("{}", encoding="utf-8")
    (run_dir / "game_state.js").write_text("window.__PBA_STATE__={};", encoding="utf-8")

    def fake_clips(out, video, overlay=True, config=None):
        (Path(out) / "clips").mkdir(exist_ok=True)
        (Path(out) / "clips" / "index.json").write_text('{"clips":[]}', encoding="utf-8")
        return Path(out) / "clips" / "index.json"

    def fake_reel(out):
        (Path(out) / "xem_ca_tran.mp4").write_bytes(b"reel")
        (Path(out) / "xem_ca_tran.json").write_text('{"chapters":[]}', encoding="utf-8")
        return Path(out) / "xem_ca_tran.mp4"

    def fake_share(out, config=None):
        (Path(out) / "share").mkdir(exist_ok=True)
        (Path(out) / "share" / "1_9x16.mp4").write_bytes(b"share")
        (Path(out) / "share" / "index.json").write_text('{"clips":[{"file":"share/1_9x16.mp4"}]}', encoding="utf-8")
        return [Path(out) / "share" / "1_9x16.mp4"]

    monkeypatch.setattr(rep, "write_clips", fake_clips)
    monkeypatch.setattr(rep, "write_report", lambda out, cfg=None: Path(out) / "report.html")
    monkeypatch.setattr(reel_mod, "write_reel", fake_reel)
    monkeypatch.setattr(share_mod, "write_share", fake_share)

    res = package_job(job_dir)
    assert res["state"] == "done"
    st = json.loads((job_dir / "status.json").read_text(encoding="utf-8"))
    assert st["state"] == "done" and st["package"] == {"state": "done", "progress": 1.0}
    outs = json.loads((job_dir / "outputs.json").read_text(encoding="utf-8"))
    assert outs["package"] == "package.zip" and outs["film"] == "run/xem_ca_tran.mp4"
    assert outs["share"] == ["run/share/1_9x16.mp4"]
    with zipfile.ZipFile(job_dir / "package.zip") as zf:
        names = set(zf.namelist())
    assert {"source.mp4", "run/report.html", "run/report.pdf", "run/game_state.json", "run/xem_ca_tran.mp4"} <= names
