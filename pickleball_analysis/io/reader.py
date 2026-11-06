"""Video reading with start/end window and frame stride."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class VideoInfo:
    path: str
    fps: float
    width: int
    height: int
    n_frames: int

    @property
    def duration_s(self) -> float:
        return self.n_frames / self.fps if self.fps > 0 else 0.0


def probe(path: str | Path) -> VideoInfo:
    import cv2

    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise RuntimeError(f"cannot open video: {path}")
        fps = float(cap.get(cv2.CAP_PROP_FPS)) or 0.0
        if fps <= 1e-3:
            fps = 30.0
        return VideoInfo(
            path=str(path),
            fps=fps,
            width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            n_frames=int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
        )
    finally:
        cap.release()


def frame_range(info: VideoInfo, start_s: float | None, end_s: float | None) -> tuple[int, int]:
    """Half-open [first, last) source-frame range for the requested time window."""
    first = max(0, int(round((start_s or 0.0) * info.fps)))
    last = info.n_frames if end_s is None else min(info.n_frames, int(round(end_s * info.fps)))
    if info.n_frames <= 0 and end_s is not None:  # unknown length (some containers)
        last = int(round(end_s * info.fps))
    return first, max(first, last)


def iter_frames(
    path: str | Path, start_s: float | None = None, end_s: float | None = None, stride: int = 1
) -> Iterator[tuple[int, float, np.ndarray]]:
    """Yield (frame_index, t_seconds, BGR image) for every ``stride``-th frame in the window."""
    import cv2

    info = probe(path)
    first, last = frame_range(info, start_s, end_s)
    stride = max(1, int(stride))
    cap = cv2.VideoCapture(str(path))
    try:
        if first > 0:
            cap.set(cv2.CAP_PROP_POS_FRAMES, first)
        index = first
        while last <= 0 or index < last:
            if (index - first) % stride == 0:
                ok, image = cap.read()
                if not ok:
                    break
                yield index, index / info.fps, image
            elif not cap.grab():
                break
            index += 1
    finally:
        cap.release()
