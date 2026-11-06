"""Upstream defect #8: default device "0" crashed on CPU-only machines."""

from __future__ import annotations

import logging

import pytest

from pickleball_analysis.detect import device as dev


@pytest.fixture
def no_cuda(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dev, "cuda_available", lambda: False)


@pytest.fixture
def with_cuda(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dev, "cuda_available", lambda: True)


@pytest.mark.parametrize("spec", ["auto", None, "", "AUTO"])
def test_auto_falls_back_to_cpu(no_cuda: None, spec: str | None) -> None:
    assert dev.resolve_device(spec) == "cpu"


@pytest.mark.parametrize("spec", ["0", 0, "cuda", "cuda:0", "1"])
def test_cuda_request_on_cpu_machine_falls_back(
    no_cuda: None, spec: str | int, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        assert dev.resolve_device(spec) == "cpu"
    assert "falling back to cpu" in caplog.text


def test_auto_prefers_cuda_when_available(with_cuda: None) -> None:
    assert dev.resolve_device("auto") == "cuda:0"
    assert dev.resolve_device("0") == "cuda:0"
    assert dev.resolve_device("1") == "cuda:1"
    assert dev.resolve_device("cpu") == "cpu"


def test_unknown_device_rejected(no_cuda: None) -> None:
    with pytest.raises(ValueError):
        dev.resolve_device("tpu")


def test_half_only_on_cuda() -> None:
    assert dev.use_half("cuda:0") and not dev.use_half("cpu")


def test_cli_and_config_default_to_auto() -> None:
    from pickleball_analysis import load_config
    from pickleball_analysis.cli import _build_parser

    args = _build_parser().parse_args(["analyze", "x.mp4", "--out", "o"])
    assert args.device == "auto"
    assert load_config().device == "auto"
