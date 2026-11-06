"""Pure score engine (SPEC 5.7, RULES_DIGEST §4) — milestone M4."""

from __future__ import annotations


class ScoreEngine:
    def __init__(
        self,
        mode: str = "doubles",
        scoring: str = "sideout",
        game_to: int = 11,
        win_by: int = 2,
        first_server_team: str = "A",
    ) -> None:
        raise NotImplementedError("ScoreEngine is milestone M4")
