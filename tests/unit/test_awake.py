"""Keep-awake while `pba run` works (SPEC v2.24): Windows' SetThreadExecutionState asked and released on every way out,
a no-op elsewhere."""

from __future__ import annotations

import pytest

from pickleball_analysis import awake as A


def test_off_windows_it_is_a_no_op(monkeypatch):
    monkeypatch.setattr(A.sys, "platform", "linux")
    with A.keep_awake() as held:
        assert held is False


def test_on_windows_it_asks_and_releases_even_on_an_error(monkeypatch):
    calls = []

    class Kernel:
        @staticmethod
        def SetThreadExecutionState(flags):  # noqa: N802 - the Win32 name
            calls.append(flags)
            return 1

    class Windll:
        kernel32 = Kernel()

    import ctypes

    monkeypatch.setattr(A.sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "windll", Windll(), raising=False)
    with pytest.raises(RuntimeError), A.keep_awake() as held:
        assert held is True
        raise RuntimeError("a stage broke")
    assert calls == [A.ES_CONTINUOUS | A.ES_SYSTEM_REQUIRED, A.ES_CONTINUOUS]


def test_a_refused_request_is_not_released(monkeypatch):
    import ctypes

    class Kernel:
        @staticmethod
        def SetThreadExecutionState(flags):  # noqa: N802
            return 0

    class Windll:
        kernel32 = Kernel()

    monkeypatch.setattr(A.sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "windll", Windll(), raising=False)
    with A.keep_awake() as held:
        assert held is False
