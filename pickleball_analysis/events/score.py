"""Pure score engine (SPEC 5.7, RULES_DIGEST §4) — milestone M4.

No CV here: the engine takes rally outcomes ("which team won the rally") and keeps the official state.

Side-out scoring (default) [4.A, 5]:
- only the serving team scores; doubles starts at 0-0-2 (first serving team has one server) [5.B, 6.B.2];
- after a side out the player in the right court is server 1 [5.B.2]; the server switches sides on each
  point won; a lost rally passes the serve to server 2, then side out [5.B.5, 5.B.6];
- position parity [5.B.3]: each team's *starting server* is in the RIGHT court when that team's score is
  even, LEFT when odd; the partner is opposite. Holds for serving and receiving team.
Rally scoring [14.A]: rally winner scores; one server per side out (server = right-court player).
Singles: server serves from the right when the server's own score is even, else left; a loss is a side out.
Ends [21.B]: in a single-game match or deciding game teams switch ends when the leading score first reaches
6 (game to 11), 8 (to 15) or 11 (to 21), i.e. ``(game_to + 1) // 2``.
"""

from __future__ import annotations

from typing import Any

TEAMS = ("A", "B")
MODES = ("doubles", "singles")
SCORINGS = ("sideout", "rally")
ROLES = ("starting", "partner")


def other_team(team: str) -> str:
    return "B" if team == "A" else "A"


def parity_side(team_score: int, role: str = "starting") -> str:
    """Court ("right"/"left") of a team's starting server (or partner) for a team score [5.B.3]."""
    even = team_score % 2 == 0
    is_start = role == "starting"
    return "right" if even == is_start else "left"


def _check_team(team: str) -> str:
    if team not in TEAMS:
        raise ValueError(f"team must be one of {TEAMS}, got {team!r}")
    return team


class ScoreEngine:
    """Rules engine for one game. ``rally(winner)`` / ``replay()`` return the new ``state()``."""

    def __init__(
        self,
        mode: str = "doubles",
        scoring: str = "sideout",
        game_to: int = 11,
        win_by: int = 2,
        first_server_team: str = "A",
        end_change: bool = True,
    ) -> None:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}, got {mode!r}")
        if scoring not in SCORINGS:
            raise ValueError(f"scoring must be one of {SCORINGS}, got {scoring!r}")
        if int(game_to) < 1 or int(win_by) < 1:
            raise ValueError("game_to and win_by must be >= 1")
        self.mode = mode
        self.scoring = scoring
        self.game_to = int(game_to)
        self.win_by = int(win_by)
        self.first_server_team = _check_team(first_server_team)
        # end_change: this game switches ends mid-game (single-game match or deciding game) [21.B]
        self.end_change_at: int | None = (self.game_to + 1) // 2 if end_change else None

        self.score = {"A": 0, "B": 0}
        self.serving_team = self.first_server_team
        self.server_number = 2 if self._is_sideout_doubles else 1
        self.server_role = "starting"  # right-court player at 0 = the team's starting server
        self.game_over = False
        self.winner: str | None = None
        self.ends_switched = False
        self.n_rallies = 0
        self.n_replays = 0

    # ---- derived -------------------------------------------------------------------------------
    @property
    def _is_sideout_doubles(self) -> bool:
        return self.mode == "doubles" and self.scoring == "sideout"

    @property
    def server_side(self) -> str:
        """Court the current server serves from."""
        team_score = self.score[self.serving_team]
        if self.mode == "singles":
            return parity_side(team_score, "starting")
        return parity_side(team_score, self.server_role)

    def call(self) -> str:
        s, r = self.score[self.serving_team], self.score[other_team(self.serving_team)]
        if self._is_sideout_doubles:
            return f"{s}-{r}-{self.server_number}"
        return f"{s}-{r}"

    def state(self) -> dict[str, Any]:
        return {
            "serving_team": self.serving_team,
            "server_number": self.server_number,
            "score": dict(self.score),
            "call": self.call(),
            "server_side": self.server_side,
            "game_over": self.game_over,
            "winner": self.winner,
            "server_role": self.server_role if self.mode == "doubles" else None,
            "ends_switched": self.ends_switched,
        }

    def expected_side(self, team: str, player: str) -> str:
        """Position parity [5.B.3]: court of a team's ``"starting"`` server or its ``"partner"``."""
        _check_team(team)
        if player not in ROLES:
            raise ValueError(f"player must be one of {ROLES}, got {player!r}")
        if self.mode == "singles" and player == "partner":
            raise ValueError("singles has no partner")
        return parity_side(self.score[team], player)

    @staticmethod
    def parity_check(team_score: int, starting_server_side: str) -> bool:
        """True when the observed court of a team's starting server matches its score parity [5.B.3]."""
        return starting_server_side == parity_side(team_score, "starting")

    def parity_ok(self, team: str, starting_server_side: str) -> bool:
        return self.parity_check(self.score[_check_team(team)], starting_server_side)

    # ---- transitions ---------------------------------------------------------------------------
    def rally(self, winner_team: str) -> dict[str, Any]:
        """Apply one rally outcome. After the game is over further rallies are ignored."""
        _check_team(winner_team)
        if self.game_over:
            return self.state()
        self.n_rallies += 1
        serving = self.serving_team
        if self.scoring == "rally":
            self._add_point(winner_team)
            if winner_team != serving:
                self._side_out()
        elif winner_team == serving:
            self._add_point(serving)
        elif self.mode == "doubles" and self.server_number == 1:
            self.server_number = 2
            self.server_role = "partner" if self.server_role == "starting" else "starting"
        else:
            self._side_out()
        self._update_game_over()
        return self.state()

    def replay(self) -> dict[str, Any]:
        """Replayed rally: no point, no server change [RULES_DIGEST §4]."""
        self.n_replays += 1
        return self.state()

    def _add_point(self, team: str) -> None:
        self.score[team] += 1
        at = self.end_change_at
        if at is not None and not self.ends_switched and self.score[team] >= at:
            self.ends_switched = True

    def _side_out(self) -> None:
        """Serve passes to the other team; its right-court player is server 1 [5.B.2]."""
        self.serving_team = other_team(self.serving_team)
        self.server_number = 1
        self.server_role = "starting" if self.score[self.serving_team] % 2 == 0 else "partner"

    def _update_game_over(self) -> None:
        for t in TEAMS:
            lead = self.score[t] - self.score[other_team(t)]
            if self.score[t] >= self.game_to and lead >= self.win_by:
                self.game_over = True
                self.winner = t
                return
