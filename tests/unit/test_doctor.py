"""`pba doctor` (SPEC v2.24): what is an error (no ffmpeg, no H.264 encoder, a model missing or not the manifest's),
what is a warning (no CUDA GPU, a GPU at 85 °C or more, under 20 GB free), the JSON keys, the exit code."""

from __future__ import annotations

import hashlib
import json

import pytest

from pickleball_analysis import doctor as D

KEYS = {"version", "python", "torch", "cuda", "gpu", "gpu_temp_c", "ffmpeg", "ffprobe", "h264", "models",
        "disk_free_gb", "errors", "warnings"}  # fmt: skip


@pytest.fixture()
def machine(tmp_path, monkeypatch):
    """A healthy machine: a GPU at 60 °C, ffmpeg with libx264, one model matching its manifest, 100 GB free."""
    (tmp_path / "models").mkdir()
    model = tmp_path / "models" / "m.pt"
    model.write_bytes(b"weights")
    manifest = tmp_path / "models" / "MANIFEST.json"
    manifest.write_text(json.dumps({"models/m.pt": hashlib.sha256(b"weights").hexdigest()}), encoding="utf-8")
    monkeypatch.setattr(D, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(D, "MANIFEST", manifest)
    state = {"torch": {"torch": "2.6.0", "cuda": True, "gpu": "GPU X (8.0 GB)"}, "temp": 60, "free": 100.0,
             "which": {"ffmpeg": "/bin/ffmpeg", "ffprobe": "/bin/ffprobe"}, "h264": True}  # fmt: skip
    monkeypatch.setattr(D, "torch_info", lambda: state["torch"])
    monkeypatch.setattr(D, "gpu_temp", lambda: state["temp"])
    monkeypatch.setattr(D, "free_gb", lambda library: state["free"])
    monkeypatch.setattr(D, "h264", lambda ff: state["h264"] and ff is not None)
    monkeypatch.setattr(D.shutil, "which", lambda name: state["which"].get(name))
    return state, model


def test_a_healthy_machine_has_no_error_and_exits_0(machine, tmp_path, capsys):
    out = tmp_path / "d.json"
    assert D.main(tmp_path, str(out)) == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert KEYS <= set(doc) and doc["errors"] == [] and doc["warnings"] == []
    assert doc["models"] == [{"path": "models/m.pt", "sha256": hashlib.sha256(b"weights").hexdigest(), "ok": True}]
    said = capsys.readouterr().out
    assert "Kết quả: sẵn sàng." in said and "GPU X (8.0 GB)" in said and "Mô hình models/m.pt: đúng" in said


def test_no_gpu_a_hot_gpu_and_a_full_disk_are_warnings(machine, tmp_path):
    state, _ = machine
    state.update(torch={"torch": "2.6.0", "cuda": False, "gpu": None}, temp=90, free=12.5)
    doc, _ = D.check(tmp_path)
    assert doc["errors"] == [] and len(doc["warnings"]) == 3
    assert any("CPU" in w for w in doc["warnings"]) and any("90 °C" in w for w in doc["warnings"])
    assert any("12.5 GB" in w for w in doc["warnings"])


def test_no_ffmpeg_no_encoder_and_a_wrong_model_are_errors(machine, tmp_path):
    state, model = machine
    model.write_bytes(b"other weights")
    state["which"] = {"ffprobe": "/bin/ffprobe"}
    doc, lines = D.check(tmp_path)
    assert doc["ffmpeg"] is None and doc["h264"] is False and doc["models"][0]["ok"] is False
    assert len(doc["errors"]) == 2 and any("ffmpeg" in e for e in doc["errors"])  # no ffmpeg; the model
    assert D.main(tmp_path, None) == 1 and lines[-1].startswith("Kết quả: 2 lỗi")
    model.unlink()
    doc, _ = D.check(tmp_path)
    assert doc["models"][0]["sha256"] is None and any("thiếu" in e for e in doc["errors"])
    state["which"] = {"ffmpeg": "/bin/ffmpeg", "ffprobe": "/bin/ffprobe"}
    state["h264"] = False
    assert any("libx264" in e for e in D.check(tmp_path)[0]["errors"])


def test_the_free_disk_is_read_at_the_nearest_folder_that_exists(tmp_path):
    assert D.free_gb(tmp_path / "not" / "yet") > 0
