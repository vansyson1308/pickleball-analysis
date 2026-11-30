"""Assigned far-court observations lose confidence, not their rows."""

import numpy as np
import pandas as pd

from pickleball_analysis import load_config
from pickleball_analysis.track.players import Observation, build_players_table


def test_noisy_assigned_positions_keep_rows_with_lower_confidence():
    frames = np.arange(90)
    times = frames / 30

    def rows(sigma):
        obs = [
            Observation(int(f), float(t), "B1", 0, 500.0, 200.0, 1.5, 15.4, 0.9, np.eye(2) * sigma**2)
            for f, t in zip(frames, times, strict=True)
        ]
        return build_players_table(obs, frames, times, load_config())

    precise, noisy = rows(0.03), rows(0.5)
    assert noisy.frame.tolist() == precise.frame.tolist() == frames.tolist()
    pd.testing.assert_frame_equal(noisy[["player_id", "x", "y"]], precise[["player_id", "x", "y"]], atol=1e-8)
    assert noisy.conf.between(0, 1).all()
    assert (noisy.conf < precise.conf).all()
