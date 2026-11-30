"""Keep the PC awake while `pba run` works (SPEC v2.24): Windows' SetThreadExecutionState, released on every way out;
a no-op elsewhere."""

from __future__ import annotations

import contextlib
import logging
import sys

log = logging.getLogger(__name__)
ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001


def _set(flags: int) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        return bool(ctypes.windll.kernel32.SetThreadExecutionState(flags))
    except (AttributeError, OSError) as exc:
        log.warning("keep-awake unavailable: %s", exc)
        return False


@contextlib.contextmanager
def keep_awake():
    """While inside: the system does not sleep (the display may); on leaving, by any path, the request is released."""
    held = _set(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    try:
        yield held
    finally:
        if held:
            _set(ES_CONTINUOUS)
