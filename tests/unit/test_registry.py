"""Unit tests for WP8: model registry, device profile proposal, and doctor licence reporting."""

from __future__ import annotations

import json

from pickleball_analysis import doctor
from pickleball_analysis.registry import by_file, load_registry, propose_profile


def test_registry_matches_manifest_and_propose_profile():
    reg = load_registry()
    assert reg["version"] == 1 and len(reg["models"]) == 4
    mapped = by_file()
    assert set(mapped) == {
        "models/court_best.pt",
        "models/ball,person,paddle.pt",
        "models/pretrained/yolo26s.pt",
        "models/pretrained/yolo26s-pose.pt",
    }
    # Quality is always proposed unless a bench on THIS GPU proves fast passed guards
    prof, why = propose_profile(None, None)
    assert prof == "quality" and "CPU" in why
    prof, _ = propose_profile("NVIDIA GeForce GTX 1650 (4.0 GB)", None)
    assert prof == "quality"
    prof, _ = propose_profile(
        "NVIDIA GeForce GTX 1650 (4.0 GB)",
        {"machine": {"gpu": "NVIDIA GeForce GTX 1650"}, "profile": "fast", "guards_passed": False},
    )
    assert prof == "quality"
    prof, _ = propose_profile(
        "NVIDIA GeForce GTX 1650 (4.0 GB)",
        {"machine": {"gpu": "NVIDIA GeForce RTX 4090"}, "profile": "fast", "guards_passed": True},
    )
    assert prof == "quality"
    prof, why = propose_profile(
        "NVIDIA GeForce GTX 1650 (4.0 GB)",
        {"machine": {"gpu": "NVIDIA GeForce GTX 1650"}, "profile": "fast", "guards_passed": True, "product_fps": 36.9},
    )
    assert prof == "fast" and "36.9" in why


def test_doctor_lists_licences_and_proposed_profile(tmp_path):
    doc, lines = doctor.check(tmp_path)
    assert doc["proposed_profile"] == "quality"
    assert all(m.get("licence") and m.get("role") for m in doc["models"])
    joined = "\n".join(lines)
    assert "detect.profile" in joined and "AGPL-3.0" in joined
    out_json = tmp_path / "doc.json"
    doctor.main(tmp_path, str(out_json))
    saved = json.loads(out_json.read_text(encoding="utf-8"))
    assert saved["proposed_profile"] == "quality"
