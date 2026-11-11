"""The 2-D decision uses temporal support and preserves units and determinism."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pickleball_analysis import load_config
from pickleball_analysis.track.ball import track_ball_2d
from pickleball_analysis.types import Box


def _scene(fps: int, width: int, stride: int = 1):
    size = (width, width * 9 // 16)
    diagonal = np.hypot(*size)
    frames = np.arange(8 * fps)[::stride]
    times = frames / fps
    rows, truth = [], {}

    def box(u, v, side=0.004, confidence=0.6):
        u, v, half = u * diagonal, v * diagonal, side * diagonal / 2
        return Box(u - half, v - half, u + half, v + half, confidence)

    for f, t in zip(frames, times, strict=True):
        row = [box(0.7, 0.08, confidence=0.99)]  # persistent fixture
        if 1 <= t < 3 or 4 <= t < 6:
            uv = (0.15 + 0.025 * t, 0.3 + 0.01 * t)
            truth[int(f)] = np.array(uv) * diagonal
            if not 1.5 <= t < 1.57:
                row.append(box(*uv))
        if 4.5 <= t < 5.5:
            row.append(box(0.1 + t / 12, 0.2, side=0.1, confidence=0.99))  # graphic
        if 2 <= t < 2.1:
            row.append(box(0.5 + t / 10, 0.45, confidence=0.99))  # confident short fragment
        rows.append(row)
    return frames, times, rows, size, truth


@pytest.mark.parametrize("fps,stride,width", [(30, 1, 640), (60, 1, 1920), (60, 2, 1280)])
def test_full_clip_support_rejects_fixtures_graphics_and_blips(fps, stride, width):
    frames, times, rows, size, truth = _scene(fps, width, stride)
    result = track_ball_2d(frames, times, rows, size, load_config())
    assert result.frame.tolist() == sorted(truth)
    np.testing.assert_allclose(result[["u", "v"]], [truth[f] for f in result.frame], atol=1e-9)
    assert result.loc[result.t.between(1.5, 1.56), "source"].eq("interp").all()
    assert result[["x", "y", "z"]].isna().all().all()
    assert not result.frame.duplicated().any()


def test_box_permutations_and_replays_are_byte_identical():
    frames, times, rows, size, _ = _scene(60, 1280)
    a = track_ball_2d(frames, times, rows, size, load_config())
    b = track_ball_2d(frames, times, [list(reversed(row)) for row in rows], size, load_config())
    pd.testing.assert_frame_equal(a, b, check_exact=True)
    assert a.to_csv(index=False).encode() == b.to_csv(index=False).encode()


def test_long_gaps_are_not_bridged_and_resolution_only_scales_pixels():
    outputs = []
    for width in (640, 1920):
        frames, times, rows, size, _ = _scene(60, width)
        rows = [[] if 2 <= t < 2.3 else row for t, row in zip(times, rows, strict=True)]
        result = track_ball_2d(frames, times, rows, size, load_config())
        assert not result.t.between(2, 2.29).any()
        result[["u", "v"]] /= np.hypot(*size)
        outputs.append(result)
    pd.testing.assert_frame_equal(*outputs, atol=1e-12, rtol=0)


def test_empty_or_unsupported_detections_produce_empty_typed_tables():
    cfg = load_config()
    for rows in ([], [[], [], []], [[Box(1, 1, 4, 4, 0.9)], [], []]):
        result = track_ball_2d(range(len(rows)), np.arange(len(rows)) / 30, rows, (640, 360), cfg)
        assert result.empty
        assert set(result.columns) >= {"frame", "u", "v", "source", "x", "y", "z", "segment_id"}


def test_a_flight_is_not_erased_when_a_fifteen_minute_session_is_repeated():
    fps, seconds = 10, 900
    diagonal = np.hypot(640, 360)
    fixture = Box(500, 40, 506, 46, 0.9)
    game = []
    for frame in range(fps * seconds):
        t = frame / fps
        row = [fixture]
        if 2 <= t < 4:
            u, v = (0.15 + 0.005 * t) * diagonal, 0.3 * diagonal
            row.append(Box(u - 2, v - 2, u + 2, v + 2, 0.7))
        game.append(row)
    expected = None
    for copies in (1, 5):
        frames = np.arange(len(game) * copies)
        result = track_ball_2d(frames, frames / fps, game * copies, (640, 360), load_config())
        assert len(result) == 20 * copies
        for index in range(copies):
            part = result[result.frame.between(index * len(game), (index + 1) * len(game) - 1)].copy()
            part.frame -= index * len(game)
            values = part[["frame", "u", "v"]].to_numpy()
            if expected is None:
                expected = values
            np.testing.assert_allclose(values, expected, atol=1e-9, rtol=0)


@pytest.mark.parametrize("width", [960, 1920])
def test_near_lens_ball_survives_but_a_large_graphic_does_not(width):
    size = (width, width * 9 // 16)
    diagonal = np.hypot(*size)
    frames = np.arange(90)
    times = frames / 30
    rows, expected = [], []
    for t in times:
        u, v = (0.2 + 0.1 * t) * diagonal, 0.3 * diagonal
        half = 0.035 * diagonal / 2  # 77 px wide at 1080p; the match ball can be this close.
        graphic = 0.109 * diagonal / 2
        rows.append(
            [
                Box(u - half, v - half, u + half, v + half, 0.6),
                Box(u - graphic, v - 0.1 * diagonal - graphic, u + graphic, v - 0.1 * diagonal + graphic, 0.99),
            ]
        )
        expected.append([u, v])
    result = track_ball_2d(frames, times, rows, size, load_config())
    assert result.frame.tolist() == frames.tolist()
    np.testing.assert_allclose(result[["u", "v"]], expected, atol=1e-9)
    assert result.source.eq("det").all()
