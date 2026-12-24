"""`persons.every`: the boxes between two frames of the persons model (detect/fill.py)."""

from __future__ import annotations

import numpy as np
import pytest

from pickleball_analysis.config import load_config
from pickleball_analysis.detect.fill import between, iou_matrix, lerp, pairs
from pickleball_analysis.types import Box

IOU = float(load_config().persons.fill_iou)  # 0.3


def box(x: float, y: float = 0.0, w: float = 10.0, h: float = 20.0, conf: float = 0.9) -> Box:
    return Box(x, y, x + w, y + h, conf)


def test_iou_matrix():
    m = iou_matrix([box(0), box(100)], [box(5), box(0)])
    assert m.shape == (2, 2)
    assert m[0, 1] == pytest.approx(1.0)
    assert m[0, 0] == pytest.approx(5 / 15)
    assert m[1].max() == 0.0
    assert iou_matrix([], [box(0)]).shape == (0, 1)
    assert iou_matrix([box(0)], []).shape == (1, 0)


def test_pairs_one_to_one_best_first():
    before, after = [box(0), box(3)], [box(2.5)]  # overlaps both: the nearer (IoU 9.5 / 10.5) takes it
    assert IOU == 0.3 and pairs(before, after, IOU) == [(1, 0)]
    assert pairs([box(0)], [box(100)], IOU) == []  # no overlap: two players, not one
    assert pairs([box(0)], [box(6)], IOU) == []  # IoU 4 / 16 = 0.25 < persons.fill_iou
    assert pairs([box(0)], [box(6)], 0.2) == [(0, 0)]
    assert pairs([], [box(0)], IOU) == [] and pairs([box(0)], [], IOU) == []
    assert pairs([box(0), box(50)], [box(52), box(1)], IOU) == [(0, 1), (1, 0)]


def test_lerp_moves_every_coordinate_and_the_confidence():
    a, b = box(0, 0, conf=0.5), box(10, 20, conf=0.9)
    mid = lerp(a, b, 0.5)
    assert (mid.x1, mid.y1, mid.x2, mid.y2) == pytest.approx((5, 10, 15, 30))
    assert mid.conf == pytest.approx(0.7)
    assert lerp(a, b, 0.25).x1 == pytest.approx(2.5)


def test_between_holds_an_unpaired_box_over_its_nearer_half():
    before = [box(0), box(200)]  # the player at 200 leaves the frame
    after = [box(4), box(400)]  # a player at 400 enters it
    early, late = between(before, after, 1 / 3, IOU), between(before, after, 2 / 3, IOU)
    assert [round(b.x1, 3) for b in early] == [round(4 / 3, 3), 200]
    assert [round(b.x1, 3) for b in late] == [round(8 / 3, 3), 400]
    assert between([], [], 0.5, IOU) == []
    assert [b.x1 for b in between([box(0)], [], 0.4, IOU)] == [0] and between([box(0)], [], 0.6, IOU) == []


def test_between_is_exact_at_rest():
    still = [box(10, 10), box(300, 40)]
    for f in np.linspace(0.1, 0.9, 5):
        assert between(still, still, float(f), IOU) == still
