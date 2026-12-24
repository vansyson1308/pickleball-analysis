"""io.decode (M8 round 2): an AV1 source read through ffmpeg's dav1d gives OpenCV's pixels, frame for frame; any
difference or failure leaves the video to OpenCV. The selection is checked against the pipe's own full read (any
ffmpeg); the pixels against OpenCV's where this ffmpeg converts as OpenCV's FFmpeg does (W), else the pipe is not
chosen, as in the product."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest

from pickleball_analysis.detect.pose import frames_of, open_video
from pickleball_analysis.io import decode as D
from pickleball_analysis.io.reader import iter_frames
from pickleball_analysis.report.review import _images

N = 30
H264 = frozenset({"h264"})  # OpenCV's FOURCC for an H.264 mp4, taken as a slow codec here
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not on PATH")


def encoders() -> str:
    done = subprocess.run(
        ["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, encoding="utf-8", errors="replace"
    )
    return done.stdout


def video(tmp_path: Path, codec: list[str], name: str) -> Path:
    """A moving, colourful clip (every chroma value matters to the conversion), N frames at 320x240."""
    path = tmp_path / name
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=320x240:r=30:d={N / 30}", *codec,
                    "-pix_fmt", "yuv420p", str(path)], check=True)  # fmt: skip
    return path


def opencv_frames(path: Path) -> list[np.ndarray]:
    cap, out = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG), []
    while True:
        ok, image = cap.read()
        if not ok:
            cap.release()
            return out
        out.append(image)


def raw_pipe(path: Path) -> D.PipeFrames:
    return D.PipeFrames(shutil.which("ffmpeg"), str(path), (320, 240))


def chosen_or_skip(path: Path, codecs: frozenset[str]) -> D.PipeFrames:
    pipe = D.pipe_frames(path, codecs=codecs)
    if pipe is None:
        pytest.skip("this ffmpeg's frames differ from OpenCV's here: OpenCV reads them (the product's rule)")
    return pipe


def test_runs_join_consecutive_frames():
    assert D.runs([9, 5, 1, 2, 3, 9]) == [(1, 3), (5, 5), (9, 9)] and D.runs([]) == []


@needs_ffmpeg
def test_the_pipe_gives_the_wanted_frames_in_order(tmp_path):
    """Every frame, a selection with repeats and a gap, every other frame: the full read's frames."""
    pipe = raw_pipe(video(tmp_path, ["-c:v", "libx264", "-g", "7"], "h264.mp4"))
    full = list(pipe.frames())
    assert [i for i, _ in full] == list(range(N))
    for wanted in ([17, 3, 4, 29, 3], range(0, N, 2)):
        got = list(pipe.frames(wanted))
        assert [i for i, _ in got] == sorted(set(wanted))
        assert all(np.array_equal(im, full[i][1]) for i, im in got)


@needs_ffmpeg
def test_the_pipe_gives_opencvs_pixels_where_it_is_chosen(tmp_path):
    path = video(tmp_path, ["-c:v", "libx264", "-g", "7"], "h264.mp4")
    pipe, want = chosen_or_skip(path, H264), opencv_frames(path)
    assert pipe.size == (320, 240) and len(want) == N
    assert all(np.array_equal(im, want[i]) for i, im in pipe.frames())


@needs_ffmpeg
def test_a_video_that_ends_before_a_wanted_frame_is_an_error(tmp_path):
    frames = raw_pipe(video(tmp_path, ["-c:v", "libx264"], "short.mp4")).frames([2, N + 5])
    assert next(frames)[0] == 2
    with pytest.raises(ValueError, match=f"ends before wanted frame {N + 5}"):
        next(frames)


@needs_ffmpeg
def test_a_long_selection_goes_through_a_file_and_picks_the_same_frames(tmp_path, monkeypatch):
    pipe = raw_pipe(video(tmp_path, ["-c:v", "libx264"], "long.mp4"))
    full, seen, real = list(pipe.frames()), [], subprocess.Popen

    def spy(cmd, **kw):
        seen.append(cmd)
        return real(cmd, **kw)

    monkeypatch.setattr(D.subprocess, "Popen", spy)
    wanted, got = list(range(0, N, 2)) + list(range(10_000, 10_800, 2)), []  # 415 runs: over 8,000 characters
    with pytest.raises(ValueError, match="ends before wanted frame 10000"):
        for item in pipe.frames(wanted):
            got.append(item)
    assert [i for i, _ in got] == list(range(0, N, 2)) and all(np.array_equal(im, full[i][1]) for i, im in got)
    option = D.script_option(shutil.which("ffmpeg"))
    assert option in seen[-1] and not Path(seen[-1][seen[-1].index(option) + 1]).exists()  # read, then removed


@needs_ffmpeg
def test_a_selection_ends_ffmpegs_output_at_its_last_wanted_frame(tmp_path, monkeypatch):
    """ffmpeg may hold a selection's last frame until the video ends: a selection of k frames runs `-frames:v k`, so
    the last one is handed over when it is decoded (Daytona: frame 5,000 at 6.3 s, not at the end, 154.9 s; M8 round
    2 evidence). A full read has no such bound."""
    pipe = raw_pipe(video(tmp_path, ["-c:v", "libx264", "-g", "7"], "h264.mp4"))
    full, seen, real = list(pipe.frames()), [], subprocess.Popen

    def spy(cmd, **kw):
        seen.append(cmd)
        return real(cmd, **kw)

    monkeypatch.setattr(D.subprocess, "Popen", spy)
    got = list(pipe.frames([20, 4, 5, 4]))
    assert [i for i, _ in got] == [4, 5, 20] and all(np.array_equal(im, full[i][1]) for i, im in got)
    assert seen[-1][seen[-1].index("-frames:v") + 1] == "3"
    assert len(list(pipe.frames())) == N and "-frames:v" not in seen[-1]


def test_the_graph_file_option_follows_ffmpegs_version(monkeypatch):
    old, new = "-filter_script:v", "-/vf"
    cases = [("ffmpeg version 6.1.1-3ubuntu5 Copyright", old), ("ffmpeg version n5.1.6", old),
             ("ffmpeg version 7.1-full_build-www.gyan.dev", new), ("ffmpeg version N-118000-g1234", new),
             (OSError("no ffmpeg"), new)]  # fmt: skip
    for out, want in cases:
        D.script_option.cache_clear()

        def run(cmd, out=out, **kw):
            if isinstance(out, Exception):
                raise out
            return subprocess.CompletedProcess(cmd, 0, stdout=out)

        monkeypatch.setattr(D.subprocess, "run", run)
        assert D.script_option("ffmpeg") == want, out
    D.script_option.cache_clear()


@needs_ffmpeg
def test_opencv_reads_what_the_pipe_would_not_give_exactly(tmp_path, monkeypatch, caplog):
    path = video(tmp_path, ["-c:v", "libx264"], "other.mp4")
    assert D.pipe_frames(path) is None  # H.264 is fast in OpenCV: not piped
    monkeypatch.setattr(D, "SAME_AS_OPENCV", "scale=in_color_matrix=bt709,format=bgr24")  # other colours
    caplog.set_level("INFO")
    assert D.pipe_frames(path, codecs=H264) is None and "the pipe differs" in caplog.text
    monkeypatch.setattr(D.shutil, "which", lambda _name: None)
    assert D.pipe_frames(path, codecs=H264) is None  # no ffmpeg


@needs_ffmpeg
def test_detection_pose_and_review_read_the_pipe_where_it_is_chosen(tmp_path, monkeypatch):
    """Each stage takes the pipe `pipe_frames` gives (here always, on any ffmpeg) and its frames: the pipe's own."""
    path = video(tmp_path, ["-c:v", "libx264", "-g", "5"], "stages.mp4")
    full = dict(raw_pipe(path).frames())
    monkeypatch.setattr(D, "pipe_frames", lambda p, codecs=None: raw_pipe(Path(p)))
    calls = []
    real = D.PipeFrames.frames
    monkeypatch.setattr(D.PipeFrames, "frames", lambda self, wanted=None: calls.append(
        None if wanted is None else sorted(wanted)) or real(self, wanted))  # fmt: skip
    seen = list(iter_frames(path))
    assert [i for i, _, _ in seen] == list(range(N)) and all(np.array_equal(im, full[i]) for i, _, im in seen)
    capture, backend = open_video(str(path), (320, 240))
    assert backend == "ffmpeg" and isinstance(capture, D.PipeFrames)
    assert [i for i, im in frames_of(capture, [8, 1]) if np.array_equal(im, full[i])] == [1, 8]
    review = tmp_path / "review"
    review.mkdir()
    names = _images(path, [4, 20, N + 3], review)
    assert names[4] and names[20] and names[N + 3] is None  # past the end: no picture
    assert (review / names[20]).read_bytes() == cv2.imencode(".jpg", full[20])[1].tobytes()
    assert calls == [None, [1, 8], [4, 20, N + 3]]  # the stages, one pass each
    assert list(iter_frames(path, start_s=0.5))[0][0] == 15  # a window from a later start: OpenCV's seek, as before


@needs_ffmpeg
def test_av1_where_ffmpeg_can_encode_it_and_opencv_decode_it(tmp_path):
    """The case the pipe exists for. Where this ffmpeg converts as OpenCV's does (its H.264 is piped), AV1 is too."""
    have = encoders()
    codec = next((c for c in (["-c:v", "libsvtav1", "-preset", "12"], ["-c:v", "libaom-av1", "-cpu-used", "8"])
                  if f" {c[1]} " in have), None)  # fmt: skip
    if codec is None:
        pytest.skip("no AV1 encoder in this ffmpeg")
    path = video(tmp_path, codec, "av1.mp4")
    want = opencv_frames(path)
    if not want:
        pytest.skip("this OpenCV does not decode AV1")
    chosen_or_skip(video(tmp_path, ["-c:v", "libx264"], "ref.mp4"), H264)
    pipe = D.pipe_frames(path)
    assert pipe is not None and len(want) == N
    assert all(np.array_equal(im, want[i]) for i, im in pipe.frames())
