"""The frames of an AV1 source through the system ffmpeg (dav1d), pixel for pixel what OpenCV gives (M8 round 2).

OpenCV's wheels decode AV1 with libaom: 85-110 frames/s on W and 1.5-2 s per seek, where ffmpeg's dav1d decodes 767
frames/s. Since the ingest copies AV1 sources (SPEC v2.28), every stage that reads frames (detection, the review's
thumbnails, pose, keyframes) went through libaom. AV1 decoding is bit-exact, and ffmpeg converts YUV to BGR as OpenCV's
FFmpeg back end does (swscale bicubic, BT.601 limited range: `SAME_AS_OPENCV`), so the pipe gives the same pixels. Each
video's first frame is compared before the pipe is used; on a difference or failure there OpenCV reads it, as before.
A later failure is the caller's, as OpenCV's would be (pose raises, the review leaves those frames without a picture)."""

from __future__ import annotations

import bisect
import functools
import logging
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterable, Iterator
from contextlib import suppress
from itertools import count
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)
SAME_AS_OPENCV = "scale=flags=bicubic:in_color_matrix=bt601:in_range=tv,format=bgr24"
SLOW_IN_OPENCV = frozenset({"av01"})  # the FOURCCs whose OpenCV decoder is slow (libaom)


def runs(frames: Iterable[int]) -> list[tuple[int, int]]:
    """The wanted frames as inclusive runs, in order."""
    out: list[tuple[int, int]] = []
    for f in sorted(set(frames)):
        if out and f == out[-1][1] + 1:
            out[-1] = (out[-1][0], f)
        else:
            out.append((f, f))
    return out


def step_runs(frames: Iterable[int]) -> list[tuple[int, int, int]]:
    """Collapse sorted unique frames into `(start, end, step)` runs with step 1 or 2 (exact same frame set, ~13x fewer
    ffmpeg select terms on stride-2 pose targets)."""
    vals = sorted(set(frames))
    out: list[tuple[int, int, int]] = []
    i, n = 0, len(vals)
    while i < n:
        a = vals[i]
        if i + 1 < n and vals[i + 1] - a in (1, 2):
            d = vals[i + 1] - a
            j = i + 1
            while j + 1 < n and vals[j + 1] - vals[j] == d:
                j += 1
            out.append((a, vals[j], d))
            i = j + 1
        else:
            out.append((a, a, 1))
            i += 1
    return out


def read_exact(stream, n: int, buf: bytearray | None = None) -> bytearray | None:
    """n bytes from a pipe (into `buf` when given: a caller done with each frame saves a fresh 6 MB per 1080p frame),
    None at its end."""
    buf, got = bytearray(n) if buf is None else buf, 0
    view = memoryview(buf)
    while got < n:
        k = stream.readinto(view[got:])
        if not k:
            return None
        got += k
    return buf


@functools.cache
def keyframe_index(path: str) -> tuple[int, tuple[tuple[int, float], ...]] | None:
    """`(n_packets, ((frame_idx, pts_time), ...))` from ffprobe packet headers (zero decoding), or None if unavailable
    or timestamps are not strictly monotonic in display order."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        return None
    try:
        done = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "packet=pts_time,flags",
                "-of",
                "csv=p=0",
                path,
            ],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0:
        return None
    pkts: list[tuple[float, bool]] = []
    for line in done.stdout.splitlines():
        parts = line.split(",")
        if len(parts) < 2:
            continue
        try:
            pts = float(parts[0])
        except ValueError:
            return None
        pkts.append((pts, "K" in parts[1]))
    if len(pkts) < 500:
        return None
    pkts.sort(key=lambda x: x[0])
    for a, b in zip(pkts, pkts[1:], strict=False):
        if b[0] <= a[0]:
            return None
    kfs = tuple((i, pts) for i, (pts, is_kf) in enumerate(pkts) if is_kf)
    if not kfs or kfs[0][0] != 0:
        return None
    return len(pkts), kfs


def keyframe_clusters(
    targets: list[int], kfs: tuple[tuple[int, float], ...], merge_gap: int = 120
) -> list[tuple[int, float, list[int]]]:
    """Partition sorted unique `targets` into `(kf_frame, kf_pts, cluster_frames)` seeks."""
    kf_frames = [k[0] for k in kfs]
    clusters: list[tuple[int, float, list[int]]] = []
    for f in targets:
        ki = max(0, bisect.bisect_right(kf_frames, f) - 1)
        kf_idx, kf_pts = kfs[ki]
        if clusters and kf_idx <= clusters[-1][2][-1] + merge_gap:
            clusters[-1][2].append(f)
        else:
            clusters.append((kf_idx, kf_pts, [f]))
    return clusters


class PipeFrames:
    """A video's frames from ffmpeg. `frames(wanted)` yields (index, BGR image) for the wanted frames in order (None:
    every frame to the end); a video that ends before a wanted frame raises ValueError."""

    def __init__(self, ffmpeg: str, path: str, size: tuple[int, int]) -> None:
        self.ffmpeg, self.path, self.size = ffmpeg, path, size

    def _run_pipe(
        self,
        targets: list[int] | None,
        ss_s: float | None = None,
        offset: int = 0,
        use_step: bool = False,
    ) -> Iterator[tuple[int, np.ndarray]]:
        (w, h), missing = self.size, None
        rel = None if targets is None else [f - offset for f in targets]
        if rel:
            if use_step:
                pick = "+".join(
                    f"between(n\\,{a}\\,{b})" if d == 1 else f"between(n\\,{a}\\,{b})*not(mod(n-{a}\\,{d}))"
                    for a, b, d in step_runs(rel)
                )
            else:
                pick = "+".join(f"between(n\\,{a}\\,{b})" for a, b in runs(rel))
        else:
            pick = ""
        graph = (f"select='{pick}'," if pick else "") + SAME_AS_OPENCV
        stop = ["-frames:v", str(len(rel))] if rel else []
        script = None
        if len(graph) > 8000:  # a long selection (pose's frames) goes in a file: Windows' command line ends at 32 K
            with tempfile.NamedTemporaryFile("w", suffix=".vf", delete=False, encoding="ascii") as handle:
                handle.write(graph)
            script = Path(handle.name)
        vf = [script_option(self.ffmpeg), str(script)] if script else ["-vf", graph]
        seek = ["-ss", f"{max(0.0, ss_s - 0.001):.6f}"] if ss_s is not None and ss_s > 0.001 else []
        with tempfile.TemporaryFile() as errors:
            proc = subprocess.Popen([self.ffmpeg, "-v", "error", "-nostdin", *seek, "-i", self.path, "-map", "0:v:0",
                                     "-an", "-sn", "-dn", *vf, "-fps_mode", "passthrough", *stop, "-f", "rawvideo",
                                     "-flush_packets", "1", "-"],  # each frame whole at once
                                    stdout=subprocess.PIPE, stderr=errors)  # fmt: skip
            try:
                for index in count() if targets is None else targets:
                    buf = read_exact(proc.stdout, w * h * 3)
                    if buf is None:
                        missing = index
                        break
                    yield index, np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            finally:
                if missing is None and proc.poll() is None:  # closed early or every wanted frame read; at the
                    proc.kill()  # video's end ffmpeg is exiting on its own
                code = proc.wait()
                proc.stdout.close()
                if script:
                    with suppress(OSError):  # a scanner may hold it a moment: a few bytes in the temp folder
                        script.unlink(missing_ok=True)
            errors.seek(0)
            tail = errors.read().decode("utf-8", "replace").strip()[-300:]
        if targets is not None and missing is not None:
            raise ValueError(f"{self.path} ends before wanted frame {missing}" + (f" (ffmpeg: {tail})" if code else ""))
        if targets is None and code != 0:
            raise RuntimeError(f"ffmpeg could not decode {self.path} (exit {code}): {tail}")

    def frames(self, wanted: Iterable[int] | None = None) -> Iterator[tuple[int, np.ndarray]]:
        targets = None if wanted is None else sorted(set(wanted))
        if targets == []:
            return
        if targets is not None:
            indexed = keyframe_index(self.path)
            if indexed is not None:
                n_pkts, kfs = indexed
                if targets[-1] < n_pkts:
                    clusters = keyframe_clusters(targets, kfs)
                    decoded = sum(c[2][-1] - c[0] + 1 for c in clusters)
                    if decoded < 0.75 * (targets[-1] + 1) and (len(clusters) >= 2 or clusters[0][0] > 120):
                        for kf_idx, kf_pts, sub in clusters:
                            yield from self._run_pipe(sub, ss_s=kf_pts, offset=kf_idx, use_step=True)
                        return
                    yield from self._run_pipe(targets, use_step=True)
                    return
        yield from self._run_pipe(targets)


@functools.cache
def script_option(ffmpeg: str) -> str:
    """The option that reads -vf's graph from a file: `-/vf` from ffmpeg 7 (`-filter_script` is deprecated there),
    `-filter_script:v` before (a git build's "N-..." version is taken as current)."""
    try:
        done = subprocess.run([ffmpeg, "-version"], capture_output=True, encoding="utf-8", errors="replace", timeout=30)
        major = re.match(r"ffmpeg version n?(\d+)\.", done.stdout)
    except (OSError, subprocess.TimeoutExpired):
        major = None
    return "-filter_script:v" if major and int(major.group(1)) < 7 else "-/vf"


def pipe_frames(path: str | Path, codecs: frozenset[str] | None = None) -> PipeFrames | None:
    """The pipe for `path` when its codec is one of `codecs` (`SLOW_IN_OPENCV`), ffmpeg is on PATH and the pipe's first
    frame is OpenCV's, pixel for pixel; else None (OpenCV reads it)."""
    import cv2

    ffmpeg, codecs = shutil.which("ffmpeg"), SLOW_IN_OPENCV if codecs is None else codecs
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    try:
        code = int(cap.get(cv2.CAP_PROP_FOURCC)) & 0xFFFFFFFF  # -1 when it did not open
        fourcc = code.to_bytes(4, "little").decode("ascii", "replace").lower()
        ok, first = cap.read() if ffmpeg and cap.isOpened() and fourcc in codecs else (False, None)
    finally:
        cap.release()
    if not ok:
        return None
    pipe = PipeFrames(ffmpeg, str(path), (first.shape[1], first.shape[0]))
    one = pipe.frames([0])
    try:
        same = np.array_equal(next(one)[1], first)
    except (OSError, ValueError, RuntimeError, StopIteration):
        same = False
    finally:
        one.close()  # ends its ffmpeg
    log.info("%s: %s decodes its frames", path, "ffmpeg" if same else f"OpenCV ({fourcc}: the pipe differs)")
    return pipe if same else None


__all__ = ["SAME_AS_OPENCV", "SLOW_IN_OPENCV", "PipeFrames", "pipe_frames", "runs"]
