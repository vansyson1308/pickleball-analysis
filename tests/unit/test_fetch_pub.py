"""Approval and destination checks must run without any public media transfer."""

import json

from scripts.fetch_pub import main


def test_fetch_rejects_unapproved_list_before_network(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr("scripts.fetch_pub.subprocess.run", lambda *a, **k: calls.append(a))
    monkeypatch.setenv("PBA_OWN_DIR", str(tmp_path / "footage"))
    path = tmp_path / "list.json"
    path.write_text(json.dumps({"approved": False, "videos": []}))
    assert main([str(path)]) == 1
    assert calls == [] and not (tmp_path / "footage").exists()


def test_approved_dry_run_does_not_fetch_or_create_files(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PBA_OWN_DIR", str(tmp_path / "footage"))
    value = {
        "approved": True,
        "approved_by": "test only",
        "approved_on": "2026-11-09",
        "approval_reference": "unit-test fixture, not real authorization",
        "videos": [{"id": "fixture", "url": "https://www.youtube.com/watch?v=abcdefghijk", "licence": "test only"}],
    }
    path = tmp_path / "list.json"
    path.write_text(json.dumps(value))
    assert main([str(path), "--dry-run"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert "--ignore-config" in plan["download"] and "--recode-video" not in plan["download"]
    assert "height>=1080" in " ".join(plan["download"])
    assert not (tmp_path / "footage").exists()
    value["videos"][0]["id"] = "../escape"
    path.write_text(json.dumps(value))
    assert main([str(path), "--dry-run"]) == 1
    assert not (tmp_path / "footage").exists()
