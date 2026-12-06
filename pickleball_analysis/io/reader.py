"""Video reading with start/end window and frame stride."""

from __future__ import annotations

import queue
import threading
from collections.abc import Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

import numpy as np

T = TypeVar("T")
_DONE = object()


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

    from .decode import pipe_frames

    info = probe(path)
    first, last = frame_range(info, start_s, end_s)
    stride = max(1, int(stride))
    pipe = pipe_frames(path) if first == 0 and stride == 1 else None  # AV1 from its start: ffmpeg's dav1d, same pixels
    if pipe is not None:
        with closing(pipe.frames()) as frames:
            for index, image in frames:
                if 0 < last <= index:
                    break
                yield index, index / info.fps, image
        return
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


def prefetch(items: Iterable[T], maxsize: int = 16) -> Iterator[T]:
    """Produce ``items`` on a background thread (video decode overlaps inference). maxsize <= 0 disables it."""
    if maxsize <= 0:
        yield from items
        return
    q: queue.Queue[object] = queue.Queue(maxsize=maxsize)
    stop = threading.Event()

    def worker() -> None:
        try:
            for item in items:
                if stop.is_set():
                    return
                q.put(item)
        except BaseException as exc:  # re-raised in the consumer
            q.put(_Raised(exc))
        finally:
            q.put(_DONE)

    thread = threading.Thread(target=worker, name="pba-prefetch", daemon=True)
    thread.start()
    try:
        while True:
            item = q.get()
            if item is _DONE:
                break
            if isinstance(item, _Raised):
                raise item.exc
            yield item  # type: ignore[misc]
    finally:
        stop.set()
        while thread.is_alive():  # unblock a producer waiting on a full queue
            try:
                q.get_nowait()
            except queue.Empty:
                thread.join(timeout=0.05)


@dataclass
class _Raised:
    exc: BaseException
