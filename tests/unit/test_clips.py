"""Rally clips (SPEC 5.10, AC-7.0, API_CONTRACT write_clips) on a synthetic run whose video encodes each frame's index
in binary along its bottom edge (`coded`), so a clip's frames can be read back as source frames; and the overlay's
drawing on a plain image."""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pickleball_analysis.calib.camera import Camera
from pickleball_analysis.io.writers import write_json, write_table
from pickleball_analysis.report import clips as C
from pickleball_analysis.report import overlay as ov
from pickleball_analysis.report import render_report, write_clips, write_report

FPS, SIZE, N = 20.0, (320, 240), 40
SPANS, BITS = [(0, 33), (6, 39)], 6  # rally 1's span clamped at the video's start, rally 2's at its end
CAM = dict(K=[[300.0, 0, 160], [0, 300.0, 120], [0, 0, 1]], R=[[1, 0, 0], [0, 0, -1], [0, 1, 0]], t=[-3.0, 2.0, 5.0],
           image_size=list(SIZE))  # fmt: skip  # 2 m up at (3, -5), looking along +y: ground (3, y) -> (160, 120 + 600 / (y + 5))
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not on PATH")


def rally_rows() -> pd.DataFrame:
    return pd.DataFrame(
        dict(
            rally_id=[1, 2],
            t_start=[0.3, 1.3],
            t_end=[0.7, 1.6],
            server_id=["A1", None],
            receiver_id=["B1", None],
            n_shots=[3, None],
            winner_team=["B", None],
            end_reason=["out", "unknown"],
            score_before=["0-0-2", "0-1-1"],
            score_after=["0-1-1", None],
            parity_ok=[True, None],
            identity_conf=["{}", "{}"],
            review_flags=['["score_mismatch"]', "[]"],
            clip_path=[None, None],
        )  # fmt: skip
    )


def tables() -> dict[str, pd.DataFrame]:
    """The ball at (100, 60) then (110, 60); a bounce at (3, 3) at frame 12; A1 at (3, 1) at frame 10 only."""
    return {
        "ball": pd.DataFrame(dict(frame=[10, 11], t=[0.5, 0.55], u=[100.0, 110.0], v=[60.0, 60.0], conf=[0.9, 0.9],
                                  source=["det", "det"], segment_id=[0, 0])),
        "players": pd.DataFrame(dict(frame=[10], t=[0.5], player_id=["A1"], team=["A"], u=[150.0], v=[200.0], x=[3.0],
                                     y=[1.0], speed=[0.0], conf=[0.9], interpolated=[False])),
        "events": pd.DataFrame(dict(event_id=[1], type=["bounce"], frame=[12], t=[0.6], x=[3.0], y=[3.0])),
        "shots": pd.DataFrame(dict(shot_id=[1, 2, 3], rally_id=[1, 2, 2], idx=[1, 1, 2], player_id=["A1", "B1", "A1"],
                                   team=["A", "B", "A"], frame=[8, 28, 30], t=[0.4, 1.4, 1.5])),
    }  # fmt: skip


def test_span_pads_the_rally_on_the_frame_grid_within_the_video():
    assert C.span(0.5, 1.2, 20.0, 60) == (0, 43)  # clamped at the start
    assert C.span(1.8, 2.6, 20.0, 60) == (16, 59)  # and at the end
    assert C.span(1.6, 1.9, 20.0, 0) == (12, 57)  # unknown length: unclamped; 46 frames = (1.9 - 1.6 + 2) * 20
    assert C.PADDING_S == 1.0
    fps = 60000 / 1001  # D-PUB's: the padded rally's frame count is (t_end - t_start + 2) * fps rounded (SPEC v2.19)
    k0, k1 = C.span(1000 / fps, 1500 / fps, fps, 0)
    assert (k0, k1 - k0 + 1) == (940, 620) and abs((k1 - k0 + 1) - (500 / fps + 2) * fps) < 0.5


def test_index_entry_follows_the_contract():
    rows = list(rally_rows().itertuples())
    assert C.entry(rows[0], True, {}) == {
        "rally_id": 1, "t_start": 0.3, "t_end": 0.7, "server": "A1", "winner": "B", "shots": 3,
        "flags": ["score_mismatch"], "file": "clips/1.mp4", "overlay": "clips/1_ov.mp4",
    }  # fmt: skip
    second = C.entry(rows[1], False, {2: 2})  # no count in the rally row: the shots table's
    assert second["server"] is None and second["winner"] is None and second["overlay"] is None and second["shots"] == 2


# ---------- the overlay's drawing ----------
def drawn(f: int, rally_id: int = 1) -> np.ndarray:
    t, cam = tables(), Camera.from_dict(CAM)
    sc = ov.scene(t["ball"], t["players"], t["events"], lambda frame: cam)
    row = next(r for r in rally_rows().itertuples() if r.rally_id == rally_id)
    shown = ov.rally_panels(row, SPANS[rally_id - 1], sc, FPS, 14)
    img = np.zeros((SIZE[1], SIZE[0], 3), np.uint8)
    ov.draw(img, f, sc, shown, FPS, ov.Minimap(SIZE[1], SIZE[0]))
    return img


def is_color(img: np.ndarray, uv: tuple[int, int], bgr: tuple[int, int, int]) -> bool:
    """Some pixel within 1 px of uv is that colour (+-60 per channel: anti-aliasing)."""
    u, v = uv
    patch = img[v - 1 : v + 2, u - 1 : u + 2].reshape(-1, 3).astype(int)
    return bool((np.abs(patch - np.array(bgr)).max(axis=1) <= 60).any())


def test_the_overlay_draws_the_tables_where_they_are():
    first, second = drawn(10), drawn(11)
    assert is_color(first, (100, 55), ov.BALL_BGR)  # the ball's circle at its pixel (radius 5)
    assert is_color(second, (108, 60), ov.BALL_BGR) and not is_color(first, (108, 60), ov.BALL_BGR)  # the trail
    ring_a1 = (178, 220)  # A1's ground ring: (3.35, 1) -> (177.5, 220)
    assert is_color(first, ring_a1, ov.TEAM_BGR["A"])
    assert is_color(drawn(12), ring_a1, ov.TEAM_BGR["A"])  # no row at 12: the nearest within PLAYERS_S (2 frames)
    assert not is_color(drawn(13), ring_a1, ov.TEAM_BGR["A"])  # 3 frames away: none
    mark = (167, 195)  # the bounce's ring: (3.18, 3) -> (166.75, 195)
    assert not is_color(drawn(11), mark, ov.MARK_BGR) and is_color(drawn(12), mark, ov.MARK_BGR)  # from its frame on
    top = slice(86, 140), slice(120, 320)  # the panel, right-aligned under the minimap (82 px high at 240)
    during, after = drawn(14)[top], drawn(15)[top]  # rally 1 ends at frame 14 (0.7 s)
    assert during.any() and np.array_equal(during, after)  # "Pha 1" throughout: no estimated score on the video


def test_the_video_shows_a_score_only_where_the_owner_corrected_it():
    """SPEC v2.22: the panel names the rally; "Tỉ số (đã sửa)" after the end of a rally whose score a `score` op set;
    the decoded score, server and winner (estimates) never."""
    t = tables()
    sc = ov.scene(t["ball"], t["players"], t["events"], lambda frame: None)
    row = next(rally_rows().itertuples())
    guess, fixed = ov.rally_panels(row, SPANS[0], sc, FPS, 14), ov.rally_panels(row, SPANS[0], sc, FPS, 14, True)
    name = ov.text_panel(["Pha 1"], 14)
    assert all(np.array_equal(p, name) for p in (guess.during, guess.after, fixed.during))
    assert np.array_equal(fixed.after, ov.text_panel(["Pha 1", "Tỉ số (đã sửa) 0-1-1"], 14))


def test_the_trail_leaves_out_the_trackers_straight_fill_not_a_fitted_flights_points():
    """The 2-D tracker's interpolated rows bridge a gap in a straight line: the trail does not draw them (the first
    customer film, Daytona rally 16: nine rows 45 px apart across the court to a 0.10-confidence detection); a row a
    physics fit replaced (its x, y, z and projected u, v) stays."""
    t = tables()
    filled = pd.DataFrame(dict(frame=[12, 13, 14, 15, 16], t=[0.6, 0.65, 0.7, 0.75, 0.8], u=[138.0, 166.0, 194.0, 222.0, 250.0],
                               v=[60.0] * 5, conf=[None] * 4 + [0.9], source=["interp"] * 4 + ["det"], segment_id=[0] * 5,
                               x=[None] * 5, y=[None] * 5, z=[None] * 5))  # fmt: skip
    sc = ov.scene(pd.concat([t["ball"], filled]), t["players"], t["events"], lambda frame: None)
    assert sorted(sc.ball_uv) == [10, 11, 16]
    assert [(a[0], b[0]) for a, b in ov.trail_joins(sc.ball_uv, 16, FPS)] == [(10, 11)]  # 11 -> 16: a 5-frame gap
    fitted = filled.assign(x=[1.0] * 5, y=[2.0] * 5, z=[0.5] * 5)  # the same rows on a fitted flight
    sc = ov.scene(pd.concat([t["ball"], fitted]), t["players"], t["events"], lambda frame: None)
    assert sorted(sc.ball_uv) == [10, 11, 12, 13, 14, 15, 16]


def test_the_trail_joins_rows_at_most_3_frames_and_150_px_apart():
    """SPEC v2.22: a gap in time or in the image starts a new segment (no line drawn across the court)."""
    uv = {10: (0.0, 0.0), 11: (10.0, 0.0), 12: (200.0, 0.0), 13: (210.0, 0.0), 16: (220.0, 0.0), 20: (230.0, 0.0),
          21: (230.0, 149.0)}  # fmt: skip
    joined = [(a[0], b[0]) for a, b in ov.trail_joins(uv, 21, 60.0)]  # the last 0.6 s: 36 frames
    assert joined == [(10, 11), (12, 13), (13, 16), (20, 21)]  # 11 -> 12 is 190 px, 16 -> 20 four frames
    assert ov.trail_joins(uv, 21, 10.0) == [((20, uv[20]), (21, uv[21]))]  # 0.6 s at 10 fps: frames 15-21


def test_the_trails_limits_are_config_counted_in_processed_frames():
    """SPEC v2.23 (Answer 83 b): `overlay.trail_max_gap_frames` x the run's frame stride source frames and
    `overlay.trail_max_jump_px`; at stride 1 the defaults join what v2.22's 3 frames / 150 px joined."""
    from pickleball_analysis.config import load_config
    from pickleball_analysis.report.clips import trail_limits

    cfg = load_config()
    assert trail_limits(cfg, {}) == (3, 150.0, 1) and trail_limits(cfg, {"frame_stride": 4}) == (3, 150.0, 4)
    assert trail_limits(load_config(overrides={"overlay": {"trail_max_jump_px": 90}}), {"frame_stride": 2}) == (
        3,
        90.0,
        2,
    )
    uv = {g: (10.0 * g, 0.0) for g in range(0, 25, 4)}  # a ball read every 4th frame, 40 px apart
    assert ov.trail_joins(uv, 24, 30.0) == [] and len(ov.trail_joins(uv, 24, 30.0, 3, 150.0, 4)) == 4
    assert ov.trail_joins(uv, 24, 30.0, 3, 39.0, 4) == []  # 40 px > 39
    t = tables()
    sc = ov.scene(t["ball"], t["players"], t["events"], lambda frame: None, (3, 150.0, 4))
    assert sc.trail == (3, 150.0, 4) and ov.scene(t["ball"], t["players"], t["events"], None).trail == (3, 150.0, 1)


# ---------- write_clips on a video ----------
def synthetic_run(root: Path) -> tuple[Path, Path]:
    """The run and its video: MPEG-4 Part 2 with one keyframe (frame 0), so no cut but rally 1's is on a keyframe and
    a stream copy would start early (F-v2-69)."""
    import cv2

    video, out, raw = root / "video.mp4", root / "run", root / "raw.mp4"
    writer = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"mp4v"), FPS, SIZE)
    for i in range(N):
        writer.write(coded(i))
    writer.release()
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-c:v", "mpeg4", "-q:v", "2", "-g", "1000",
                    "-bf", "2", str(video)], check=True)  # fmt: skip
    out.mkdir()
    write_json(dict(fps_source=FPS, image_size=list(SIZE), manual_camera=CAM, video=str(video)), out / "run.json")
    write_json({"players": {}}, out / "metrics.json")
    write_table(rally_rows(), "rallies", out)
    for name, table in tables().items():
        write_table(table, name, out)
    return video, out


def coded(i: int) -> np.ndarray:
    """A black frame with its index in binary: BITS white or black 16-px squares along its bottom edge."""
    img = np.zeros((SIZE[1], SIZE[0], 3), np.uint8)
    for j in range(BITS):
        if i >> j & 1:
            img[-16:, 16 * j : 16 * j + 16] = 255
    return img


def frames_of(path: Path) -> list[int]:
    """The source frame index each decoded frame shows (`coded`; away from the overlay's drawings)."""
    import cv2

    cap, got = cv2.VideoCapture(str(path)), []
    while True:
        ok, img = cap.read()
        if not ok:
            break
        got.append(sum(1 << j for j in range(BITS) if img[-12:-4, 16 * j + 4 : 16 * j + 12].mean() > 128))
    cap.release()
    return got


def decoded(path: Path) -> list[int]:
    """`frames_of` under ffmpeg's own decoder (every frame it outputs, one for one), not OpenCV's, ignoring the mp4's
    edit list as a player that does not apply it (QC's ffmpeg 6.1 on AV1, F-v2-69): a stream copy's pre-roll shows."""
    cmd = ["ffmpeg", "-v", "error", "-ignore_editlist", "1", "-i", str(path), "-vsync", "passthrough", "-f", "rawvideo",
           "-pix_fmt", "bgr24", "pipe:1"]  # fmt: skip
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    imgs = np.frombuffer(raw, np.uint8).reshape(-1, SIZE[1], SIZE[0], 3)
    return [sum(1 << j for j in range(BITS) if img[-12:-4, 16 * j + 4 : 16 * j + 12].mean() > 128) for img in imgs]


def stream(path: Path) -> tuple[str, str, int]:
    """(codec, pixel format, frames counted by decoding: QC's measure)."""
    cmd = ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
           "stream=codec_name,pix_fmt,nb_read_frames", "-of", "csv=p=0", str(path)]  # fmt: skip
    codec, pix, n = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip().split(",")
    return codec, pix, int(n)


def seconds(path: Path) -> float:
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]
    return float(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)


@needs_ffmpeg
def test_write_clips_hands_the_configs_trail_limits_and_the_runs_stride_to_the_overlay(tmp_path, monkeypatch):
    """SPEC v2.23 (Answer 83 b): the overlay's Scene carries `overlay:`'s limits and run.json's frame_stride."""
    video, out = synthetic_run(tmp_path)
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    write_json({**run, "frame_stride": 2}, out / "run.json")
    seen = []
    monkeypatch.setattr(ov, "render", lambda *a, **k: seen.append(a[5].trail) or 1)
    write_clips(out, video, config={"overlay": {"trail_max_gap_frames": 4, "trail_max_jump_px": 90}})
    write_clips(out, video)
    assert seen[0] == (4, 90.0, 2) and seen[-1] == (3, 150.0, 2), seen


@needs_ffmpeg
def test_write_clips_cuts_every_rally_with_its_overlay_and_index(tmp_path):
    video, out = synthetic_run(tmp_path)
    assert frames_of(video) == list(range(N))  # the code survives the codec
    (out / "clips").mkdir()
    (out / "clips" / "9.mp4").write_bytes(b"stale")  # an earlier run's rally
    index = json.loads(write_clips(out, video).read_text(encoding="utf-8"))
    assert index["fps"] == FPS and index["padding_s"] == 1.0 and Path(index["video"]) == video
    assert [c["rally_id"] for c in index["clips"]] == [1, 2] and not (out / "clips" / "9.mp4").exists()
    assert [c["shots"] for c in index["clips"]] == [3, 2]
    for c, (k0, k1) in zip(index["clips"], SPANS, strict=True):
        for clip in (out / c["file"], out / c["overlay"]):  # exactly the span's frames, whoever decodes them
            assert decoded(clip) == frames_of(clip) == list(range(k0, k1 + 1)), clip.name
            assert stream(clip) == ("h264", "yuv420p", k1 - k0 + 1)
            data = clip.read_bytes()
            assert 0 <= data.find(b"moov") < data.find(b"mdat")  # +faststart: the index before the media
        assert seconds(out / c["file"]) == pytest.approx((k1 - k0 + 1) / FPS, abs=1.5 / FPS)
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert run["clips_seconds"]["clips"] == 2 and run["clips_tables"] == C.tables_digest(out)


@needs_ffmpeg
def test_write_clips_labels_the_score_the_owner_corrected(tmp_path, monkeypatch):
    """A `score` op of run.json's corrections gives that rally's panel its score, "đã sửa" (SPEC v2.22); the others none."""
    video, out = synthetic_run(tmp_path)
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    write_json({**run, "corrections": [{"op": "score", "rally_id": 2, "score_after": [1, 1]}]}, out / "run.json")
    seen, real = {}, ov.rally_panels

    def spy(rally, span, sc, fps, text_px, corrected=False):
        seen[int(rally.rally_id)] = corrected
        return real(rally, span, sc, fps, text_px, corrected)

    monkeypatch.setattr(ov, "rally_panels", spy)
    write_clips(out, video)
    assert seen == {1: False, 2: True}


@needs_ffmpeg
def test_write_clips_without_overlay_and_without_rallies(tmp_path):
    video, out = synthetic_run(tmp_path)
    write_clips(out, video)
    index = json.loads(write_clips(out, video, overlay=False).read_text(encoding="utf-8"))
    assert all(c["overlay"] is None for c in index["clips"]) and not list((out / "clips").glob("*_ov.mp4"))
    write_table(rally_rows().iloc[:0], "rallies", out)
    assert json.loads(write_clips(out, video).read_text(encoding="utf-8"))["clips"] == []
    assert not list((out / "clips").glob("*.mp4"))


@needs_ffmpeg
def test_a_failed_run_leaves_no_index_and_no_partial_file(tmp_path, monkeypatch):
    video, out = synthetic_run(tmp_path)
    write_clips(out, video)
    real = ov.render

    def fails_on_two(ffmpeg, video, span, fps, size, sc, rally, path, offset=0.0, plain=None):
        if path.name == "2_ov.mp4":
            path.write_bytes(b"partial")
            plain.write_bytes(b"partial")
            raise C.ClipsError("encoder died")
        return real(ffmpeg, video, span, fps, size, sc, rally, path, offset, plain)

    monkeypatch.setattr(ov, "render", fails_on_two)
    with pytest.raises(C.ClipsError, match="encoder died"):
        write_clips(out, video)
    assert not (out / "clips" / "index.json").exists()
    assert not (out / "clips" / "2.mp4").exists() and not (out / "clips" / "2_ov.mp4").exists()
    write_report(out)
    assert "clips/1.mp4" not in (out / "report.html").read_text(encoding="utf-8")


@needs_ffmpeg
def test_one_decode_writes_both_clips_and_a_plain_clip_it_cannot_write_leaves_neither(tmp_path):
    """With the overlay, the span is decoded once for both clips (M8 round 2): their frames are the span's (the test
    above); when the plain clip cannot be written, neither file stays and ClipsError is raised."""
    video, _ = synthetic_run(tmp_path)
    t, cam = tables(), Camera.from_dict(CAM)
    sc = ov.scene(t["ball"], t["players"], t["events"], lambda frame: cam)
    shown = ov.rally_panels(next(rally_rows().itertuples()), SPANS[0], sc, FPS, 14)
    over, plain = tmp_path / "1_ov.mp4", tmp_path / "missing" / "1.mp4"
    with pytest.raises(C.ClipsError, match="1_ov.mp4"):
        ov.render(shutil.which("ffmpeg"), str(video), SPANS[0], FPS, SIZE, sc, shown, over, 0.0, plain)
    assert not over.exists() and not plain.exists()
    assert ov.render(shutil.which("ffmpeg"), str(video), SPANS[0], FPS, SIZE, sc, shown, over, 0.0, tmp_path / "1.mp4")
    assert decoded(tmp_path / "1.mp4") == decoded(over) == list(range(SPANS[0][0], SPANS[0][1] + 1))


def test_analyze_keeps_its_analysis_when_the_clips_fail(tmp_path, monkeypatch, caplog):
    from pickleball_analysis import cli

    def broken(directory, video, config=None):
        raise C.ClipsError("ffmpeg could not cut 1.mp4: no encoder")

    monkeypatch.setattr("pickleball_analysis.report.write_clips", broken)
    with caplog.at_level(logging.WARNING):
        cli._clips(str(tmp_path), "video.mp4")  # no exception: the analysis and its report stand
    assert "no clips: ffmpeg could not cut" in caplog.text


@needs_ffmpeg
def test_a_video_stream_that_starts_after_its_container_is_cut_on_its_own_frames(tmp_path):
    """Phones often start the video after the audio: ffmpeg seeks in the container's time, the analysis numbers frames
    from the video's first, so the clips add the video stream's own start."""
    video, out = synthetic_run(tmp_path)
    late = tmp_path / "late.mp4"
    run = ["ffmpeg", "-y", "-v", "error"]
    subprocess.run([*run, "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "2.5", "-c:a", "aac",
                    str(tmp_path / "a.m4a")], check=True)  # fmt: skip
    subprocess.run([*run, "-itsoffset", "0.2", "-i", str(video), "-i", str(tmp_path / "a.m4a"), "-map", "0:v",
                    "-map", "1:a", "-c:v", "copy", "-c:a", "aac", str(late)], check=True)  # fmt: skip
    assert C.video_timing(str(late))[0] == pytest.approx(0.2, abs=0.02) and frames_of(late) == list(range(N))
    index = json.loads(write_clips(out, late).read_text(encoding="utf-8"))
    for c, (k0, k1) in zip(index["clips"], SPANS, strict=True):
        assert decoded(out / c["overlay"]) == list(range(k0, k1 + 1))
        assert decoded(out / c["file"]) == frames_of(out / c["file"]) == list(range(k0, k1 + 1))


def test_the_gpu_encoder_only_where_a_test_frame_goes_through(monkeypatch):
    """SPEC v2.28: h264_nvenc where ffmpeg lists it and it encodes (builds list it on machines without the GPU), else
    libx264; asked once per ffmpeg."""

    def fake(listed: bool, rc: int, calls: list):
        def run(cmd, **kw):
            calls.append(cmd)
            if "-encoders" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=" V....D h264_nvenc  NVENC\n" if listed else "")
            return subprocess.CompletedProcess(cmd, rc)

        return run

    monkeypatch.setattr(ov, "NVENC_OFF", set())
    try:
        for listed, rc, want in ((True, 0, "h264_nvenc"), (True, 1, "libx264"), (False, 0, "libx264")):
            ov.has_nvenc.cache_clear()
            calls = []
            monkeypatch.setattr(ov.subprocess, "run", fake(listed, rc, calls))
            at, value = (9, "30") if want == "h264_nvenc" else (-1, "20")  # -cq = -crf + 10: libx264's SSIM on Daytona
            assert ov.h264("ffmpeg")[:2] == ["-c:v", want] and ov.h264("ffmpeg", "20")[at] == value
            assert len(calls) == (2 if listed else 1)  # the second call was cached
            if listed:  # the test encode is a 1080p frame through the clips' own arguments
                test = " ".join(calls[1])
                assert "s=1920x1080" in test and " ".join(ov.nvenc(ov.CRF)) in test and "-pix_fmt yuv420p" in test
        for broken in (OSError("no ffmpeg"), subprocess.TimeoutExpired("ffmpeg", 60)):
            ov.has_nvenc.cache_clear()
            monkeypatch.setattr(ov.subprocess, "run", lambda *a, broken=broken, **k: (_ for _ in ()).throw(broken))
            assert ov.h264("ffmpeg")[1] == "libx264"
    finally:
        ov.has_nvenc.cache_clear()


def test_a_failed_gpu_encode_falls_back_to_the_cpu_for_the_rest_of_the_process(monkeypatch, caplog):
    """An h264_nvenc encode can fail where its test passed (another job's models fill the GPU's memory, the driver
    allows fewer sessions than the run's workers open): on NVENC's own error, or when the encoder fails its test now
    too, that work is encoded again on libx264, which stays; another failure the encoder passes its test after (a
    full disk) is raised at once; a libx264 failure is raised."""
    monkeypatch.setattr(ov, "NVENC_OFF", set())
    monkeypatch.setattr(ov, "has_nvenc", lambda ffmpeg: True)
    works, tries, said = [True], [], ["Conversion failed! No space left on device"]
    monkeypatch.setattr(ov, "nvenc_works", lambda ffmpeg: works[0])

    def encode():
        tries.append(ov.h264("ffmpeg")[1])
        if tries[-1] == "h264_nvenc":
            raise ov.ClipsError(said[0])
        return len(tries)

    with pytest.raises(ov.ClipsError, match="No space"):  # the encoder still works: not the GPU's failure
        ov.with_fallback("ffmpeg", encode)
    assert tries == ["h264_nvenc"] and not ov.NVENC_OFF
    works[0] = False
    with caplog.at_level(logging.WARNING):
        assert ov.with_fallback("ffmpeg", encode) == 3
    assert tries == ["h264_nvenc", "h264_nvenc", "libx264"] and "libx264 from here on" in caplog.text
    assert ov.h264("ffmpeg")[1] == "libx264" and ov.h264("other")[1] == "h264_nvenc"  # per ffmpeg, for the process
    ov.NVENC_OFF.clear()
    works[0], said[0] = True, "[h264_nvenc @ 0x1] OpenEncodeSessionEx failed: incompatible client key (21)"
    assert ov.with_fallback("ffmpeg", encode) == 5 and tries[3:] == ["h264_nvenc", "libx264"]  # NVENC's own error

    def fails():
        raise ov.ClipsError("libx264: disk full")

    with pytest.raises(ov.ClipsError, match="disk full"):
        ov.with_fallback("ffmpeg", fails)


@needs_ffmpeg
def test_a_gpu_failure_cuts_every_clip_again_on_one_encoder(tmp_path, monkeypatch):
    """The reel joins the clips as they are (a stream copy): after an h264_nvenc failure at rally 2 the clips already cut
    on the GPU are cut again on libx264, so one run never mixes encoders."""
    video, out = synthetic_run(tmp_path)
    monkeypatch.setattr(ov, "NVENC_OFF", set())
    monkeypatch.setattr(ov, "has_nvenc", lambda ffmpeg: True)
    monkeypatch.setattr(ov, "nvenc_works", lambda ffmpeg: False)  # the GPU's encoder fails its test after it
    used, real = [], C.cut

    def flaky(ffmpeg, video, frames, fps, path, offset=0.0):
        used.append((path.name, ov.h264(ffmpeg)[1]))
        if used[-1][1] == "libx264":
            return real(ffmpeg, video, frames, fps, path, offset)
        if path.name == "2.mp4":
            raise C.ClipsError("ffmpeg could not cut 2.mp4: OpenEncodeSessionEx failed: out of memory")
        path.write_bytes(b"cut on the GPU")

    monkeypatch.setattr(C, "cut", flaky)
    index = json.loads(write_clips(out, video, overlay=False).read_text(encoding="utf-8"))
    assert sorted(used[:2]) == [("1.mp4", "h264_nvenc"), ("2.mp4", "h264_nvenc")]  # the rallies run at once
    assert sorted(used[2:]) == [("1.mp4", "libx264"), ("2.mp4", "libx264")]
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert run["clips_seconds"]["encoder"] == "libx264"  # the run's record of the encoder that made its clips
    for c, (k0, k1) in zip(index["clips"], SPANS, strict=True):
        assert decoded(out / c["file"]) == list(range(k0, k1 + 1))


def test_rallies_are_cut_a_few_at_once_and_a_failure_stops_the_rest(tmp_path, monkeypatch):
    """`WORKERS` rallies at once, the index in the rallies' order; after a failure the rallies not started are not."""
    monkeypatch.setattr(C, "WORKERS", 2)
    monkeypatch.setattr(ov, "has_nvenc", lambda ffmpeg: False)
    started, running, most, gate = [], [0], [0], threading.Lock()

    def slow(ffmpeg, video, frames, fps, path, offset=0.0):
        with gate:
            started.append(path.name)
            running[0] += 1
            most[0] = max(most[0], running[0])
        path.write_bytes(b"clip")
        if path.name == "3.mp4":  # at once, while rally 4 runs: 300 ms for the failure to stop rallies 6-8
            with gate:
                running[0] -= 1
            raise C.ClipsError("ffmpeg could not cut 3.mp4: disk full")
        time.sleep(0.3)
        with gate:
            running[0] -= 1

    monkeypatch.setattr(C, "cut", slow)
    info = type("Info", (), {"n_frames": 400, "width": 320, "height": 240})()
    rallies = pd.DataFrame(
        {"rally_id": [1, 2], "t_start": [0.3, 1.3], "t_end": [0.7, 1.6], "n_shots": [3, 2], "server_id": ["A1", "B1"],
         "winner_team": ["A", "B"], "review_flags": ["[]", "[]"]}
    )  # fmt: skip
    seconds, entries, names = C.cut_all("ffmpeg", "v.mp4", info, 20.0, 0.0, tmp_path, None, rallies, {}, set())
    assert most[0] == 2 and [e["rally_id"] for e in entries] == [1, 2] and names == {"1.mp4", "2.mp4"}
    assert seconds["cut"] >= 0.5 and seconds["overlay"] == 0.0  # each rally's seconds, summed
    started.clear()
    many = pd.concat([rallies.assign(rally_id=[k, k + 1]) for k in (1, 3, 5, 7)], ignore_index=True)
    with pytest.raises(C.ClipsError, match="disk full"):
        C.cut_all("ffmpeg", "v.mp4", info, 20.0, 0.0, tmp_path, None, many, {}, set())
    assert not {"6.mp4", "7.mp4", "8.mp4"} & set(started) and not (tmp_path / "3.mp4").exists()


def test_the_gpu_encoders_command_keeps_the_frame_range(tmp_path, monkeypatch):
    """With h264_nvenc only the encoder's arguments change: the seek, the frame count and passthrough timing stay."""
    monkeypatch.setattr(ov, "NVENC_OFF", set())
    monkeypatch.setattr(ov, "has_nvenc", lambda ffmpeg: True)
    seen = []

    def run(cmd, **kw):
        seen.append(cmd)
        Path(cmd[-1]).write_bytes(b"clip")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(C.subprocess, "run", run)
    C.cut("ffmpeg", "v.mp4", (12, 31), 20.0, tmp_path / "1.mp4", 0.5)
    cmd = " ".join(seen[0])
    assert f"-ss {ov.seek(12, 20.0, 0.5):.6f} -i v.mp4" in cmd and "-frames:v 20 -t 1.000000 -vsync passthrough" in cmd
    assert f"{' '.join(ov.nvenc(ov.CRF))} -pix_fmt yuv420p" in cmd


@needs_ffmpeg
def test_on_a_machine_with_the_gpu_encoder_its_clips_hold_the_spans_frames(tmp_path, monkeypatch):
    """Where h264_nvenc works (the owner's PC), the clips and overlay clips it encodes hold exactly the span's frames,
    and the reel joining its overlay clips holds them one after another."""
    from pickleball_analysis.report.reel import write_reel

    ffmpeg = shutil.which("ffmpeg")
    monkeypatch.setattr(ov, "NVENC_OFF", set())
    if not ov.has_nvenc(ffmpeg):
        pytest.skip("no working h264_nvenc here (QC's Linux machine has no GPU)")
    video, out = synthetic_run(tmp_path)
    index = json.loads(write_clips(out, video).read_text(encoding="utf-8"))
    for c, (k0, k1) in zip(index["clips"], SPANS, strict=True):
        for clip in (out / c["file"], out / c["overlay"]):
            assert decoded(clip) == frames_of(clip) == list(range(k0, k1 + 1)), clip.name
            assert stream(clip) == ("h264", "yuv420p", k1 - k0 + 1)
    assert decoded(write_reel(out)) == [f for k0, k1 in SPANS for f in range(k0, k1 + 1)]
    if ov.NVENC_OFF:  # the GPU was busy with other work (its sessions or memory): the CPU's clips were checked
        pytest.skip("h264_nvenc fell back to libx264 during this test")
    assert json.loads((out / "run.json").read_text(encoding="utf-8"))["clips_seconds"]["encoder"] == "h264_nvenc"


def test_a_players_id_stays_inside_the_frame():
    shape = (240, 320, 3)
    assert ov.label_at(100, 150, 140, shape, 1) == (88, 170)  # under his ring
    x, y = ov.label_at(100, 239, 228, shape, 1)  # a player at the lens: his ring reaches the bottom
    assert 20 <= y <= 236 and y < 228 and x == 88  # over the ring, inside the frame
    assert ov.label_at(3, 150, 140, shape, 1)[0] == 0 and ov.label_at(318, 150, 140, shape, 1)[0] == 280  # the sides
    near = tables()["players"].assign(y=[0.2])  # A1 at (3, 0.2): his ring's bottom is below the 240-px frame
    t, cam = tables(), Camera.from_dict(CAM)
    sc = ov.scene(t["ball"], near, t["events"], lambda frame: cam)
    img = np.zeros((SIZE[1], SIZE[0], 3), np.uint8)
    ov.draw(img, 10, sc, ov.rally_panels(next(rally_rows().itertuples()), SPANS[0], sc, FPS, 14), FPS,
            ov.Minimap(SIZE[1], SIZE[0]))  # fmt: skip
    label = img[195:224, 140:180].reshape(-1, 3).astype(int)  # "A1" written over his ring (its top at v 228)
    assert (np.abs(label - np.array(ov.TEAM_BGR["A"])).max(axis=1) <= 60).any()


def test_the_overlay_draws_on_the_ground_through_a_homography():
    """A run whose calibration fell back to the ground homography still rings its players and its landing marks."""
    from pickleball_analysis.calib.ground import GroundHomography

    cam = Camera.from_dict(CAM)
    H = (cam.K @ np.c_[cam.R, cam.t])[:, [0, 1, 3]]  # the floor plane's homography
    gh = GroundHomography(H_world_to_img=H, H_img_to_world=np.linalg.inv(H), reproj_err_px=0.0, n_kps=14)
    t = tables()
    sc = ov.scene(t["ball"], t["players"], t["events"], lambda frame: gh)
    img = np.zeros((SIZE[1], SIZE[0], 3), np.uint8)
    ov.draw(img, 12, sc, ov.rally_panels(next(rally_rows().itertuples()), SPANS[0], sc, FPS, 14), FPS,
            ov.Minimap(SIZE[1], SIZE[0]))  # fmt: skip
    assert is_color(img, (178, 220), ov.TEAM_BGR["A"]) and is_color(img, (167, 195), ov.MARK_BGR)


@needs_ffmpeg
def test_the_report_links_the_clips_only_while_the_tables_are_theirs(tmp_path):
    video, out = synthetic_run(tmp_path)
    write_clips(out, video)
    write_report(out)
    page = (out / "report.html").read_text(encoding="utf-8")
    assert 'href="clips/1.mp4"' in page and 'href="clips/2_ov.mp4"' in page
    players = tables()["players"].assign(player_id=["A2"])  # a reanalysis relabelled him: the overlay shows A1
    write_table(players, "players", out)
    write_report(out)
    assert "clips/1.mp4" not in (out / "report.html").read_text(encoding="utf-8")


def test_pba_clips_needs_the_video(tmp_path, capsys):
    from pickleball_analysis.cli import main

    write_json({"fps_source": FPS, "video": str(tmp_path / "gone.mp4")}, tmp_path / "run.json")
    assert main(["clips", str(tmp_path)]) == 1
    assert "video not found" in capsys.readouterr().err


@needs_ffmpeg
def test_pba_clips_writes_the_clips_and_the_report_links_them(tmp_path):
    from pickleball_analysis.cli import main

    video, out = synthetic_run(tmp_path)
    assert main(["clips", str(out), "--no-overlay"]) == 0  # the video from run.json
    page = (out / "report.html").read_text(encoding="utf-8")
    assert 'href="clips/1.mp4"' in page and 'href="clips/2.mp4"' in page and "_ov.mp4" not in page


def test_the_report_links_a_rally_to_its_clips_only_when_the_index_is_its():
    rallies = rally_rows().to_dict("records")
    clips = {1: C.entry(next(rally_rows().iloc[[0]].itertuples()), True, {})}
    page = render_report({"players": {}}, rallies, clips=clips)
    assert 'href="clips/1.mp4"' in page and 'href="clips/1_ov.mp4"' in page and "clips/2.mp4" not in page
    moved = {1: {**clips[1], "t_end": 1.4}}  # the index of an earlier analysis: no link
    assert "clips/1.mp4" not in render_report({"players": {}}, rallies, clips=moved)


def test_a_run_without_a_camera_or_detections_draws_ids_at_the_foot_pixel(tmp_path):
    camera_at = C.run_camera(tmp_path, {"image_size": list(SIZE)})  # no manual camera, no detections
    t = tables()
    sc = ov.scene(t["ball"], t["players"], t["events"], camera_at)
    img = np.zeros((SIZE[1], SIZE[0], 3), np.uint8)
    shown = ov.rally_panels(next(rally_rows().itertuples()), SPANS[0], sc, FPS, 14)
    ov.draw(img, 10, sc, shown, FPS, ov.Minimap(SIZE[1], SIZE[0]))
    label = img[200:224, 130:175].reshape(-1, 3).astype(int)  # "A1" written under his foot pixel (150, 200)
    assert camera_at(10) is None and (np.abs(label - np.array(ov.TEAM_BGR["A"])).max(axis=1) <= 60).any()
