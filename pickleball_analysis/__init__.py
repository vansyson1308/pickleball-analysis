"""Pickleball performance analytics — headless core.

Public API (docs/API_CONTRACT.md): ``analyze_detections``, ``analyze_video``, ``load_config``.
The core never imports tkinter/customtkinter; the desktop GUI lives in ``pickleball_analysis.gui``.
"""

from __future__ import annotations

from typing import Any

__version__ = "1.1.0"

__all__ = ["analyze_detections", "analyze_video", "load_config", "__version__"]


def __getattr__(name: str) -> Any:  # PEP 562 lazy re-exports keep `import pickleball_analysis` light
    if name in ("analyze_detections", "analyze_video"):
        from . import pipeline

        return getattr(pipeline, name)
    if name == "load_config":
        from .config import load_config

        return load_config
    raise AttributeError(f"module 'pickleball_analysis' has no attribute {name!r}")
