"""Legacy desktop GUI launcher (`pba gui`, or `python main.py`). Needs the [gui] extra (customtkinter).

LEGACY: this GUI still runs the upstream real-time engine in `gui/legacy/` (2-D minimap, no physics), with the
M0 safety/device/court-gating fixes applied. It is not the analysis pipeline; use `pba analyze` for data.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from .legacy.common import is_probable_url, resolve_default_court_model
from .legacy.constants import APP_TITLE, DEFAULT_OBJECT_MODEL, DEFAULT_OUTPUT_PATH, DEFAULT_VIDEO_PATH
from .legacy.types import AppConfig


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pickleball analysis desktop app (legacy GUI).")
    parser.add_argument("--court-model", type=Path, default=resolve_default_court_model())
    parser.add_argument("--object-model", type=Path, default=DEFAULT_OBJECT_MODEL)
    parser.add_argument("--source", type=str, default=str(DEFAULT_VIDEO_PATH))
    parser.add_argument("--video", type=str, default=None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--source-kind", choices=("file", "youtube"), default=None)
    parser.add_argument("--device", type=str, default="auto")
    parser.add_argument("--imgsz", type=int, default=960)
    parser.add_argument("--court-conf", type=float, default=0.25)
    parser.add_argument("--object-conf", type=float, default=0.25)
    parser.add_argument("--kp-conf", type=float, default=0.35)
    parser.add_argument("--frame-skip", type=int, default=1)
    parser.add_argument("--no-save-video", action="store_true")
    parser.add_argument("--heatmap", action="store_true")
    parser.add_argument("--no-export-data", action="store_true")
    parser.add_argument("--no-infer-missing-keypoints", action="store_true")
    parser.add_argument("--lock-static-court", action="store_true")
    parser.add_argument("--auto-load-models", action="store_true", default=True)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    import customtkinter as ctk

    from .controller import AppController
    from .main_window import MainWindow

    args = parse_args(argv)
    source_value = args.video if args.video is not None else args.source
    app_config = AppConfig(
        court_model_default=args.court_model,
        object_model_default=args.object_model,
        source_default=source_value,
        output_default=args.output,
        app_title=APP_TITLE,
    )
    root = ctk.CTk()
    window = MainWindow(root, app_config)
    panel = window.control_panel
    if args.source_kind is not None:
        panel.source_kind_var.set(args.source_kind)
    elif is_probable_url(source_value):
        panel.source_kind_var.set("youtube")
    panel.device_var.set(args.device)
    panel.imgsz_var.set(args.imgsz)
    panel.court_conf_var.set(args.court_conf)
    panel.object_conf_var.set(args.object_conf)
    panel.kp_conf_var.set(args.kp_conf)
    panel.frame_skip_var.set(args.frame_skip)
    panel.save_video_var.set(not args.no_save_video)
    panel.heatmap_var.set(args.heatmap)
    panel.export_data_var.set(not args.no_export_data)
    panel.infer_missing_keypoints_var.set(not args.no_infer_missing_keypoints)
    panel.lock_static_court_var.set(args.lock_static_court)

    controller = AppController(window)

    def _shutdown() -> None:
        controller.stop_analysis()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", _shutdown)
    if args.auto_load_models and args.court_model.exists() and args.object_model.exists():
        controller.load_models()
    root.mainloop()
    return 0
