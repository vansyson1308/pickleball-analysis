"""Re-run only ball candidates and atomically merge into saved detections (no downloads)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pickleball_analysis.config import load_config
from pickleball_analysis.io.ball_refresh import refresh_balls


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    print(json.dumps(refresh_balls(args.run_dir, load_config(args.config), args.device), indent=2))


if __name__ == "__main__":
    main()
