"""Legacy entry point for the desktop GUI. Prefer `pba gui` (GUI) or `pba analyze` (headless analysis)."""

from __future__ import annotations

import sys

from pickleball_analysis.gui.app import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
