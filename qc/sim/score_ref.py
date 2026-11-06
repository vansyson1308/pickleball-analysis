"""QC reference score engine (RULES_DIGEST §4), independent of pickleball_analysis.

Tracks player identities so the simulator can place players and pick the server:
- Each team has a *starting server* (the player in the right court when that team's score is 0
  at the start of the game) and a partner.
- Position parity [5.B.3]: starting server in the RIGHT court when the team score is even, LEFT when odd.
  (Side-out scoring: holds by construction because only the serving team scores and it switches
  sides on each point; rally scoring: kept by convention for both teams.)
- Side-out doubles: game starts 0-0-2; after a side out the player in the right court is server 1
  [5.B.2]; the server switches sides after each point won; first lost rally -> server 2; second -> side out.
- Rally scoring doubles [14.A]: rally winner scores; one server per side out; server after side
  out is the right-court player.
- Singles: server serves from right when own score even, left when odd; loss = side out.
"""

from __future__ import annotations

from dataclasses import dataclass, field


def other(team: str) -> str:
    return "B" if team == "A" else "A"


@dataclass
class RefScore:
    mode: str = "doubles"  # doubles | singles
    scoring: str = "sideout"  # sideout | rally
    game_to: int = 11
    win_by: int = 2
    first_server_team: str = "A"
    players: dict = field(default_factory=lambda: {"A": ["A1", "A2"], "B": ["B1", "B2"]})
    starting: dict | None = None  # team -> starting-server player id

    def __post_init__(self):
        if self.starting is None:
            self.starting = {t: self.players[t][0] for t in ("A", "B")}
        self.score = {"A": 0, "B": 0}
        self.serving_team = self.first_server_team
        self.game_over = False
        self.winner = None
        if self.mode == "doubles" and self.scoring == "sideout":
            self.server_number = 2
        else:
            self.server_number = 1
        self.server = self.right_player(self.serving_team)

    # ---- positions -------------------------------------------------------------------------
    def partner_of(self, team: str, pid: str) -> str:
        a, b = self.players[team]
        return b if pid == a else a

    def expected_side(self, team: str, player: str) -> str:
        """player: 'starting' | 'partner' | a player id."""
        st = self.starting[team]
        if player == "starting":
            is_start = True
        elif player == "partner":
            is_start = False
        else:
            is_start = player == st
        even = self.score[team] % 2 == 0
        if self.mode == "singles":
            return "right" if even else "left"
        return "right" if (even == is_start) else "left"

    def right_player(self, team: str) -> str:
        if self.mode == "singles":
            return self.players[team][0]
        st = self.starting[team]
        return st if self.score[team] % 2 == 0 else self.partner_of(team, st)

    def side_of_player(self, team: str, pid: str) -> str:
        return "right" if self.right_player(team) == pid else "left"

    @property
    def server_side(self) -> str:
        if self.mode == "singles":
            return "right" if self.score[self.serving_team] % 2 == 0 else "left"
        return self.side_of_player(self.serving_team, self.server)

    @property
    def receiver(self) -> str:
        """Receiving player: diagonal court = the receiving team's player on the same named side."""
        rt = other(self.serving_team)
        if self.mode == "singles":
            return self.players[rt][0]
        side = self.server_side
        rp = self.right_player(rt)
        return rp if side == "right" else self.partner_of(rt, rp)

    # ---- state -----------------------------------------------------------------------------
    def call(self) -> str:
        s, r = self.score[self.serving_team], self.score[other(self.serving_team)]
        if self.mode == "doubles" and self.scoring == "sideout":
            return f"{s}-{r}-{self.server_number}"
        return f"{s}-{r}"

    def state(self) -> dict:
        return {
            "serving_team": self.serving_team,
            "server_number": self.server_number,
            "score": dict(self.score),
            "call": self.call(),
            "server_side": self.server_side,
            "game_over": self.game_over,
            "winner": self.winner,
            "server": self.server,
            "receiver": self.receiver,
        }

    def _check_over(self):
        for t in ("A", "B"):
            if self.score[t] >= self.game_to and self.score[t] - self.score[other(t)] >= self.win_by:
                self.game_over = True
                self.winner = t

    def _side_out(self):
        self.serving_team = other(self.serving_team)
        self.server_number = 1
        self.server = self.right_player(self.serving_team)

    def rally(self, winner_team: str) -> dict:
        if self.game_over:
            return self.state()
        st = self.serving_team
        if self.scoring == "rally":
            self.score[winner_team] += 1
            if winner_team != st:
                self._side_out()
            self._check_over()
            return self.state()
        if winner_team == st:
            self.score[st] += 1
            self._check_over()
            return self.state()
        # serving team lost the rally
        if self.mode == "singles":
            self._side_out()
        elif self.server_number == 1:
            self.server_number = 2
            self.server = self.partner_of(st, self.server)
        else:
            self._side_out()
        return self.state()

    def replay(self) -> dict:
        return self.state()

    def parity_ok(self, team: str, starting_side: str) -> bool:
        """Position parity check [5.B.3]: is the team's starting server on the expected side?"""
        return starting_side == self.expected_side(team, "starting")
