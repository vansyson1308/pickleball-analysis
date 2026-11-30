"""Data contracts (SPEC §4): the FrameDetections test seam and the MatchData result."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal

import numpy as np
import pandas as pd

Mode = Literal["doubles", "singles"]
Scoring = Literal["sideout", "rally"]


@dataclass
class Box:
    """Axis-aligned box in pixel coordinates."""

    x1: float
    y1: float
    x2: float
    y2: float
    conf: float

    @property
    def foot(self) -> tuple[float, float]:
        """Bottom-centre point (foot point for persons)."""
        return (0.5 * (self.x1 + self.x2), float(self.y2))

    @property
    def center(self) -> tuple[float, float]:
        return (0.5 * (self.x1 + self.x2), 0.5 * (self.y1 + self.y2))

    @property
    def width(self) -> float:
        return float(self.x2 - self.x1)

    @property
    def height(self) -> float:
        return float(self.y2 - self.y1)


@dataclass
class FrameDetections:
    """Everything the detectors saw in one frame (SPEC §4.1). The simulator emits the same stream."""

    frame: int
    t: float
    court_kps: np.ndarray | None
    persons: list[Box]
    balls: list[Box]
    paddles: list[Box]
    pose: dict[int, np.ndarray] | None = None
    # optional appearance descriptors aligned with `persons` (track.appearance; None per occluded/tiny box)
    appearance: list[np.ndarray | None] | None = None


@dataclass
class RosterEntry:
    """A human identity anchored to a detection box or a clicked foot point."""

    player_id: str
    frame: int
    box: Box | None = None
    foot_uv: tuple[float, float] | None = None
    name: str | None = None
    handedness: Literal["right", "left"] | None = None


@dataclass
class Roster:
    entries: list[RosterEntry]
    first_server_team: Literal["A", "B"] | None = None


@dataclass
class MatchMeta:
    mode: Mode = "doubles"
    first_server_team: Literal["A", "B"] | None = None
    scoring: Scoring = "sideout"
    game_to: int = 11
    team_names: dict[str, str] | None = None
    roster: Roster | None = None

    def teams(self) -> dict[str, list[str]]:
        if self.mode == "singles":
            return {"A": ["A1"], "B": ["B1"]}
        return {"A": ["A1", "A2"], "B": ["B1", "B2"]}

    def player_ids(self) -> list[str]:
        return [pid for ids in self.teams().values() for pid in ids]


def _empty_df() -> pd.DataFrame:
    return pd.DataFrame()


@dataclass
class MatchData:
    """All output tables (pandas, columns per SPEC §4.2) plus camera, metrics and meta."""

    players: pd.DataFrame = field(default_factory=_empty_df)
    ball: pd.DataFrame = field(default_factory=_empty_df)
    events: pd.DataFrame = field(default_factory=_empty_df)
    contacts: pd.DataFrame = field(default_factory=_empty_df)  # contact candidates, SPEC 4.2 / 5.6 v2.9
    shots: pd.DataFrame = field(default_factory=_empty_df)
    rallies: pd.DataFrame = field(default_factory=_empty_df)
    pose: pd.DataFrame = field(default_factory=_empty_df)
    technique: pd.DataFrame = field(default_factory=_empty_df)
    camera: Any = None  # calib.Camera (main static camera) or None
    calib_timeline: Any = None  # calib.timeline.CalibrationTimeline: per-frame ground mapper `at(frame)`
    metrics: dict[str, Any] = field(default_factory=dict)
    meta: MatchMeta = field(default_factory=MatchMeta)
    info: dict[str, Any] = field(default_factory=dict)  # fps, image_size, n_frames, timings, ...

    TABLE_NAMES: ClassVar[tuple[str, ...]] = (
        "players",
        "ball",
        "events",
        "contacts",
        "shots",
        "rallies",
        "pose",
        "technique",
    )

    def tables(self) -> dict[str, pd.DataFrame]:
        return {name: getattr(self, name) for name in self.TABLE_NAMES}
