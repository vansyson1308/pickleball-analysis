from __future__ import annotations

import numpy as np
import pytest

from pickleball_analysis import geometry as g
from pickleball_analysis.geometry import COURT_KEYPOINTS_WORLD, net_height_at


def test_keypoint_table_matches_spec() -> None:
    assert COURT_KEYPOINTS_WORLD.shape == (14, 3)
    assert np.all(COURT_KEYPOINTS_WORLD[:, 2] == 0)
    expected = {
        0: (0, 13.4112),
        1: (6.096, 13.4112),
        2: (6.096, 0),
        3: (0, 0),
        4: (0, 8.8392),
        5: (6.096, 8.8392),
        6: (0, 4.572),
        7: (6.096, 4.572),
        8: (3.048, 13.4112),
        9: (3.048, 8.8392),
        10: (3.048, 4.572),
        11: (3.048, 0),
        12: (0, 6.7056),
        13: (6.096, 6.7056),
    }
    for idx, (x, y) in expected.items():
        assert COURT_KEYPOINTS_WORLD[idx, 0] == pytest.approx(x)
        assert COURT_KEYPOINTS_WORLD[idx, 1] == pytest.approx(y)
    assert len(g.COURT_KEYPOINT_NAMES) == 14 and g.COURT_KEYPOINT_NAMES[12] == "net_left"


def test_keypoint_table_read_only() -> None:
    with pytest.raises(ValueError):
        COURT_KEYPOINTS_WORLD[0, 0] = 1.0


def test_court_constants() -> None:
    assert g.NVZ_NEAR_Y_M == pytest.approx(4.572)
    assert g.NVZ_FAR_Y_M == pytest.approx(8.8392)
    assert g.CENTER_X_M == pytest.approx(3.048)
    assert g.NET_Y_M * 2 == pytest.approx(g.COURT_LENGTH_M)


def test_net_height() -> None:
    assert net_height_at(0.0) == pytest.approx(0.9144)
    assert net_height_at(6.096) == pytest.approx(0.9144)
    assert net_height_at(3.048) == pytest.approx(0.8636)
    assert net_height_at(1.0) == pytest.approx(net_height_at(6.096 - 1.0))
    xs = np.linspace(0, 3.048, 20)
    assert np.all(np.diff([net_height_at(x) for x in xs]) <= 0)


@pytest.mark.parametrize(
    ("y", "zone"),
    [
        (6.7056, "nvz"),
        (4.6, "nvz"),
        (4.572, "nvz"),
        (4.5, "transition"),
        (2.0, "transition"),
        (1.0, "back"),
        (12.5, "back"),
    ],
)
def test_zone_of(y: float, zone: str) -> None:
    assert g.zone_of(y) == zone


def test_at_line_and_nvz() -> None:
    assert g.is_at_line(4.572 - 0.3)
    assert not g.is_at_line(4.572 + 0.1)  # inside NVZ
    assert not g.is_at_line(4.572 - 0.8)
    assert g.is_at_line(8.8392 + 0.2)
    assert g.in_nvz(3.0, 6.0) and not g.in_nvz(3.0, 3.0) and not g.in_nvz(-0.5, 6.0)


def test_in_court_margins_and_mask() -> None:
    assert g.in_court(3, 6)
    assert not g.in_court(3, -1.0)
    assert g.in_court(3, -1.0, margin_back_m=3.5)
    assert not g.in_court(-2.0, 6, margin_side_m=1.8)
    mask = g.in_court_mask(np.array([[3, 6], [3, -4], [np.nan, 1], [7.5, 6]]), 1.8, 3.5)
    assert mask.tolist() == [True, False, False, True]


def test_side_and_distance() -> None:
    assert g.side_of(1.0) == "near" and g.side_of(10.0) == "far"
    assert g.distance_from_net(4.7056) == pytest.approx(2.0)
    assert np.allclose(g.distance_from_net(np.array([6.7056, 0.0])), [0.0, 6.7056])
