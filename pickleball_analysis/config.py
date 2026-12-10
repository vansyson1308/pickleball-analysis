"""Configuration loading: `config/default.yaml` deep-merged with an optional user file."""

from __future__ import annotations

import copy
import os
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

PACKAGE_ROOT = Path(__file__).resolve().parent


def _home() -> Path:
    """The folder holding config/, models/ and schemas/: $PBA_HOME when set; else the checkout this package runs from
    (editable or in place); else the install folder around the .venv that runs it (install.ps1 installs the package
    non-editable into <folder>/.venv and puts those folders next to it, SPEC v2.24)."""
    if os.environ.get("PBA_HOME"):
        return Path(os.environ["PBA_HOME"]).expanduser().resolve()
    for root in (PACKAGE_ROOT.parent, Path(sys.prefix).resolve().parent):
        if (root / "config" / "default.yaml").is_file():
            return root
    return PACKAGE_ROOT.parent


REPO_ROOT = _home()
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "default.yaml"


class Config(dict):
    """Nested dict with attribute access: ``cfg.players.max_speed_mps == cfg["players"]["max_speed_mps"]``."""

    def __init__(self, data: Mapping[str, Any] | None = None) -> None:
        super().__init__()
        for key, value in (data or {}).items():
            self[key] = _wrap(value)

    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(f"config has no key {name!r}") from exc

    def __setattr__(self, name: str, value: Any) -> None:
        self[name] = _wrap(value)

    def __deepcopy__(self, memo: dict) -> Config:
        return Config(copy.deepcopy(dict(self), memo))

    def to_dict(self) -> dict[str, Any]:
        return {k: (v.to_dict() if isinstance(v, Config) else copy.deepcopy(v)) for k, v in self.items()}


def _wrap(value: Any) -> Any:
    if isinstance(value, Config):
        return value
    if isinstance(value, Mapping):
        return Config(value)
    return value


def deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """Return a new dict: ``override`` merged recursively into ``base``."""
    merged: dict[str, Any] = {k: copy.deepcopy(v) for k, v in base.items()}
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


REPLACED = (("report", "targets"),)  # a user's mapping here replaces the shipped one whole (a coach's own targets)


def _layer(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """``deep_merge``, except the REPLACED paths, which ``override`` replaces whole where it sets them."""
    merged = deep_merge(base, override)
    for section, key in REPLACED:
        if isinstance(override.get(section), Mapping) and key in override[section]:
            merged[section][key] = copy.deepcopy(override[section][key])
    return merged


def _read_yaml(path: Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, Mapping):
        raise ValueError(f"config file {path} must contain a mapping at top level")
    return dict(data)


def _profile(data: Mapping[str, Any]) -> tuple[str, Mapping[str, Any]]:
    """`detect.profile` (SPEC v2.29) and its settings from `profiles:`; an unknown name is refused."""
    name = str((data.get("detect") or {}).get("profile", "quality"))
    profiles = data.get("profiles") or {}
    if name not in profiles:
        raise ValueError(f"detect.profile {name!r} is not one of the config's profiles: {sorted(profiles)}")
    return name, profiles[name] or {}


def load_config(path: str | Path | None = None, overrides: Mapping[str, Any] | None = None) -> Config:
    """Load defaults, then the settings of the named detection profile (`detect.profile`, SPEC v2.29), then deep-merge
    the YAML at ``path`` (if given), then ``overrides`` (REPLACED paths replaced): a key the user sets wins over the
    profile's. The profile's name may come from the user's file or the overrides, and so may the profiles."""
    if not DEFAULT_CONFIG_PATH.exists():
        raise FileNotFoundError(f"default config not found: {DEFAULT_CONFIG_PATH}")
    base = _read_yaml(DEFAULT_CONFIG_PATH)
    layers = ([_read_yaml(Path(path))] if path is not None else []) + ([dict(overrides)] if overrides else [])
    data = base
    for layer in layers:
        data = _layer(data, layer)
    if "profiles" in data:  # again from the defaults: the profile's settings under the user's
        data = _layer(base, _profile(data)[1])
        for layer in layers:
            data = _layer(data, layer)
    return Config(data)


def ensure_config(config: Config | Mapping[str, Any] | None) -> Config:
    """Accept None (defaults), a Config, or a partial mapping (merged over defaults)."""
    if config is None:
        return load_config()
    if isinstance(config, Config):
        return config
    return load_config(overrides=config)
