"""One early, bounded calibration check while detections are still arriving."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Iterator

from ..config import Config
from ..types import FrameDetections
from .camera import Camera
from .timeline import build_timeline

log = logging.getLogger(__name__)


def watch_calibration(
    stream: Iterable[FrameDetections], size: tuple[int, int], cfg: Config, *, manual: Camera | None = None
) -> Iterator[FrameDetections]:
    samples, start, checked = [], None, manual is not None
    for fd in stream:
        if start is None:
            start = fd.t
        if not checked:
            if fd.court_kps is not None:
                samples.append(fd)
            if fd.t - start >= float(cfg.court.initial_window_s):
                checked = True
                if build_timeline(samples, size, cfg).status != "locked":
                    log.warning(
                        "Calibration window passed without a lock; detections will be saved. "
                        "Open `pba review DIR`, use panel 0. San, then `pba reanalyze DIR --points points.json`."
                    )
                samples.clear()
        yield fd
