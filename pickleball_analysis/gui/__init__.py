"""Optional desktop GUI (legacy, customtkinter). The headless core never imports this package."""

from __future__ import annotations

from typing import Any

__all__ = ["AppController", "DashboardView", "MainWindow"]


def __getattr__(name: str) -> Any:  # lazy: importing pickleball_analysis.gui.legacy must not pull in tkinter
    if name == "AppController":
        from .controller import AppController

        return AppController
    if name == "DashboardView":
        from .dashboard_view import DashboardView

        return DashboardView
    if name == "MainWindow":
        from .main_window import MainWindow

        return MainWindow
    raise AttributeError(name)
