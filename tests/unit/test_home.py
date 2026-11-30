"""Where the package finds config/, models/ and schemas/ (SPEC v2.24 packaging): $PBA_HOME when set, else the checkout
it runs from, else the install folder around the .venv that runs it (install.ps1 installs it non-editable)."""

from __future__ import annotations

from pickleball_analysis import config as C


def test_in_the_checkout_the_checkout_is_home(monkeypatch):
    monkeypatch.delenv("PBA_HOME", raising=False)
    assert C._home() == C.PACKAGE_ROOT.parent == C.REPO_ROOT
    assert (C.REPO_ROOT / "config" / "default.yaml").is_file()


def test_an_installed_package_finds_the_folder_around_its_venv(tmp_path, monkeypatch):
    monkeypatch.delenv("PBA_HOME", raising=False)
    site = tmp_path / "inst" / ".venv" / "Lib" / "site-packages" / "pickleball_analysis"
    site.mkdir(parents=True)
    (tmp_path / "inst" / "config").mkdir()
    (tmp_path / "inst" / "config" / "default.yaml").write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(C, "PACKAGE_ROOT", site)
    monkeypatch.setattr(C.sys, "prefix", str(tmp_path / "inst" / ".venv"))
    assert C._home() == (tmp_path / "inst").resolve()


def test_pba_home_comes_first(tmp_path, monkeypatch):
    monkeypatch.setenv("PBA_HOME", str(tmp_path))
    assert C._home() == tmp_path.resolve()
