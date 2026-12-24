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
    selector = plan["download"][plan["download"].index("--format") + 1]
    assert selector.count("height>=1080") == selector.count("height<=1080") == 2
    assert not (tmp_path / "footage").exists()
    value["videos"][0]["id"] = "../escape"
    path.write_text(json.dumps(value))
    assert main([str(path), "--dry-run"]) == 1
    assert not (tmp_path / "footage").exists()


def test_fetch_stops_before_analysis_when_exact_format_is_unavailable(tmp_path, monkeypatch):
    import subprocess

    import pytest

    from scripts.fetch_pub import fetch

    calls = []

    def unavailable(command, **kwargs):
        calls.append(command)
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr("scripts.fetch_pub.subprocess.run", unavailable)
    manifest = {
        "approved_by": "test",
        "approved_on": "2026-11-09",
        "approval_reference": "fixture",
        "videos": [{"id": "test", "url": "https://www.youtube.com/watch?v=abcdefghijk", "licence": "test"}],
    }
    with pytest.raises(ValueError, match="exactly 1080p MP4 is required"):
        fetch(manifest, tmp_path, dry_run=False, device="auto")
    assert len(calls) == 1


def test_existing_4k_file_is_never_sent_to_analysis(tmp_path, monkeypatch):
    from types import SimpleNamespace

    import pytest

    from scripts.fetch_pub import fetch

    calls = []

    def download(command, **kwargs):
        calls.append(command)
        (tmp_path / "pub/test/source.mp4").write_bytes(b"placeholder")

    monkeypatch.setattr("scripts.fetch_pub.subprocess.run", download)
    monkeypatch.setattr("cv2.VideoCapture", lambda path: SimpleNamespace(get=lambda key: 2160, release=lambda: None))
    manifest = {
        "approved_by": "test",
        "approved_on": "2026-11-09",
        "approval_reference": "fixture",
        "videos": [{"id": "test", "url": "https://www.youtube.com/watch?v=abcdefghijk", "licence": "test"}],
    }
    with pytest.raises(ValueError, match="source is 2160p, expected exactly 1080p"):
        fetch(manifest, tmp_path, dry_run=False, device="auto")
    assert len(calls) == 1


def _one_1080p_video(tmp_path, monkeypatch) -> tuple[str, list]:
    """An approved one-video manifest whose download (mocked) gives a 1080p file; the commands run are recorded."""
    from types import SimpleNamespace

    calls = []

    def download(command, **kwargs):
        calls.append(command)
        (tmp_path / "footage/pub/test/source.mp4").write_bytes(b"placeholder")

    monkeypatch.setattr("scripts.fetch_pub.subprocess.run", download)
    monkeypatch.setattr("cv2.VideoCapture", lambda path: SimpleNamespace(get=lambda key: 1080, release=lambda: None))
    monkeypatch.setenv("PBA_OWN_DIR", str(tmp_path / "footage"))
    value = {
        "approved": True,
        "approved_by": "test only",
        "approved_on": "2026-11-09",
        "approval_reference": "unit-test fixture, not real authorization",
        "videos": [{"id": "test", "url": "https://www.youtube.com/watch?v=abcdefghijk", "licence": "test only"}],
    }
    path = tmp_path / "list.json"
    path.write_text(json.dumps(value))
    return str(path), calls


def test_default_downloads_then_analyses(tmp_path, monkeypatch, capsys):
    """Without `--no-analyze` the fetch still runs `pba analyze` after the 1080p download (the default is unchanged)."""
    path, calls = _one_1080p_video(tmp_path, monkeypatch)
    assert main([path]) == 0
    assert len(calls) == 2 and "analyze" not in calls[0] and "analyze" in calls[1]
    assert main([path, "--dry-run"]) == 0
    assert "analyze" in json.loads(capsys.readouterr().out.splitlines()[-1])["analyze"]


def test_no_analyze_downloads_only(tmp_path, monkeypatch, capsys):
    """M8 round 1 (D43): `--no-analyze` fetches the 1080p file and its licence, never `pba analyze`."""
    path, calls = _one_1080p_video(tmp_path, monkeypatch)
    assert main([path, "--no-analyze"]) == 0
    assert len(calls) == 1 and "analyze" not in calls[0]
    assert "test: 0.0 MB, not analysed" in capsys.readouterr().out
    assert (tmp_path / "footage/pub/test/LICENCE.txt").is_file()
    assert main([path, "--dry-run", "--no-analyze"]) == 0
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["analyze"] is None
