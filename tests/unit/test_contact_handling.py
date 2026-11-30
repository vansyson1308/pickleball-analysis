"""Hand attachment and duplicate impulses are distinct from slow paddle contacts."""

import numpy as np
import pandas as pd
import pytest
from synth_helpers import IMAGE_SIZE, camera_matrix

from pickleball_analysis.calib.camera import Camera
from pickleball_analysis.calib.timeline import CalibrationTimeline
from pickleball_analysis.config import load_config
from pickleball_analysis.events.hits_cleanup import prune_handling
from pickleball_analysis.io.tables import conform


def scene(fps, y, positions, clocks):
    intrinsic = np.array([[1000.0, 0, 640], [0, 1000, 360], [0, 0, 1]])
    extrinsic = np.linalg.solve(intrinsic, camera_matrix())
    timeline = CalibrationTimeline(IMAGE_SIZE)
    timeline.manual = Camera(intrinsic, extrinsic[:, :3], extrinsic[:, 3], IMAGE_SIZE)
    times = np.arange(len(positions)) / fps
    uv = timeline.manual.project(positions)
    ball = conform(
        pd.DataFrame(dict(frame=np.arange(len(times)), t=times, u=uv[:, 0], v=uv[:, 1], source="det", segment_id=1)),
        "ball",
    )
    players = conform(pd.DataFrame(dict(frame=np.arange(len(times)), t=times, player_id="tagged", x=2, y=y)), "players")
    table = pd.DataFrame([dict(frame=round(t * fps), t=t, kind="paddle", player_id="tagged") for t in clocks])
    return ball, table, players, timeline, load_config()


@pytest.mark.parametrize("fps", [30, 60])
@pytest.mark.parametrize("y", [2.0, 12.0])
@pytest.mark.parametrize("catch", [False, True])
def test_ball_attached_to_player_is_not_a_slow_paddle_hit(fps, y, catch):
    times = np.arange(round(fps * 0.9)) / fps - 0.4
    velocity = np.where(times < 0, -4.0, 0.0 if catch else 2.6)
    positions = np.c_[2 + velocity * times, np.full(len(times), y), np.ones(len(times))]
    held, duplicates = prune_handling(*scene(fps, y, positions, [0.4]))
    assert bool(held) == catch and not duplicates  # held: typed `hand`, a candidate row all the same


@pytest.mark.parametrize("two_impulses", [False, True])
def test_repeated_estimates_need_evidence_for_a_second_impulse(two_impulses):
    fps = 60
    times = np.arange(61) / fps
    x = 2 + 4 * times - 8 * np.maximum(times - 0.5, 0)
    if two_impulses:
        x += 6 * np.maximum(times - 0.4, 0)
    positions = np.c_[x, np.full(len(times), 2.0), np.ones(len(times))]
    args = scene(fps, 2.0, positions, [0.4, 0.5])
    held, duplicates = prune_handling(*args)
    assert not held and list(args[1].drop(index=duplicates).frame) == ([24, 30] if two_impulses else [30])


@pytest.mark.parametrize("two_impulses", [False, True])
def test_one_impulse_is_one_contact_whoever_each_estimate_names(two_impulses):
    """Duplicates are decided by the 2-D path, not the player ids (depth may rename one copy: QC weak_detector FPs)."""
    fps = 60
    times = np.arange(61) / fps
    x = 2 + 4 * times - 8 * np.maximum(times - 0.5, 0)
    if two_impulses:
        x += 6 * np.maximum(times - 0.4, 0)
    positions = np.c_[x, np.full(len(times), 2.0), np.ones(len(times))]
    args = scene(fps, 2.0, positions, [0.4, 0.5])
    args[1].loc[0, "player_id"] = "teammate"
    held, duplicates = prune_handling(*args)
    assert not held and list(args[1].drop(index=duplicates).frame) == ([24, 30] if two_impulses else [30])
