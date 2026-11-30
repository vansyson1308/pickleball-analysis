# ruff: noqa: E501  -- QC probe (QC-owned; added 2026-11-30, after-M7 round 1 verdict)
"""Usage (repo root):
    python qc/probes/m3/pub_winner_causes.py RUN_DIR qc/fixtures/pub/pirates-daytona_timeline.json qc/fixtures/pub/pirates-daytona_score.json

Why a point's winner is wrong. Same points, same rally per point and same team letters as `pub_score.py` (side-out clips with
`player_ids` only); for each point it prints the decoded rally, its `end_reason`, the last shot, and the ball after the last shot:
  seen_after   ball rows with source `det` in (last shot, last shot + 2.5 s]: the detector saw the ball fly on;
  end_gap      rally t_end - last shot t: 0 means the rally was cut at the last contact (its last flight never judged).
Each wrong point gets one cause, the first that applies:
  no_rally      no decoded rally ends in the point's window (segmentation);
  inferred      the point's rally is `inferred` (no video behind it);
  last_flight   end_reason `unknown`, end_gap < 0.05 s and >= 15 `det` rows after the last shot (the flight was seen, not judged);
  ball_lost     end_reason `unknown` and < 15 `det` rows after the last shot (the detector lost the ball);
  end_call      an end_reason other than `unknown` gave the wrong team (net / out / double_bounce / service_fault called wrong,
                or a missed contact made the right call credit the wrong team);
  other         the rest (an `unknown` end with a winner from elsewhere, e.g. the score sequence).
A cause is QC's reading of the tables, not of the frames: the builder confirms each on the frames."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

run = Path(sys.argv[1])
tl = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
sc = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
spans = [(e["t0"], e["t1"]) for e in tl["events"]
         if e["kind"] in ("intro", "insert", "outro", "overlay", "end_change") and e.get("t0") is not None]  # fmt: skip


def bad(t):  # as pub_score.py
    return t < 20.0 or any(a - 1.0 <= t <= b + 1.0 for a, b in spans)


assert sc.get("format", {}).get("scoring", "sideout") == "sideout" and sc.get("player_ids"), (
    "side-out clips with player_ids only"
)
ra = pd.read_parquet(run / "rallies.parquet")
sh = pd.read_parquet(run / "shots.parquet")
ball = pd.read_parquet(run / "ball.parquet")
det = ball[ball.source.astype(str) == "det"].t.to_numpy()
tm, states, allc, ids = sc["teams"], sc["states"], sc["changes_s"], sc["player_ids"]
team_of = {n: t for t, ns in tm.items() for n in ns}
to_fix = {next(iter({ids[n][0] for n in ns})): t for t, ns in tm.items()}  # build letter -> fixture letter


def flags(v):
    return list(json.loads(v)) if isinstance(v, str) else list(v if v is not None else [])


rows = []
for i, c in enumerate(allc):
    if bad(c) or list(states[i]) == list(states[i + 1]):
        continue
    s0, s1 = states[i], states[i + 1]
    serving = team_of[s0[2]]
    gain = (s1[0] - s0[0]) if serving == "A" else (s1[1] - s0[1])
    truth = serving if gain == 1 else ("B" if serving == "A" else "A")
    lo = allc[i - 1] + 2.0 if i else -np.inf
    m = ra[(ra.t_end > lo) & (ra.t_end <= c + 2.0)].sort_values("t_end")
    row = {"point": round(c, 1), "truth": truth}
    if not len(m):
        rows.append(row | {"cause": "no_rally"})
        continue
    r = m.iloc[-1]
    s = sh[sh.rally_id == r.rally_id].sort_values("idx")
    got = to_fix.get(r.winner_team) if isinstance(r.winner_team, str) else None
    t_last = float(s.t.iloc[-1]) if len(s) else float(r.t_end)
    seen = int(((det > t_last) & (det <= t_last + 2.5)).sum())
    gap = round(float(r.t_end) - t_last, 2)
    fl = flags(r.review_flags)
    row |= {"rally": int(r.rally_id), "build": got or "none", "end": r.end_reason, "shots": int(r.n_shots),
            "last_team": to_fix.get(str(s.team.iloc[-1])) if len(s) else None, "end_gap": gap, "seen_after": seen,
            "flags": ",".join(f for f in fl if f != "score_mismatch")}  # fmt: skip
    if got == truth:
        row["cause"] = ""
    elif "inferred" in fl:
        row["cause"] = "inferred"
    elif r.end_reason == "unknown" and gap < 0.05 and seen >= 15:
        row["cause"] = "last_flight"
    elif r.end_reason == "unknown" and seen < 15:
        row["cause"] = "ball_lost"
    elif r.end_reason != "unknown":
        row["cause"] = "end_call"
    else:
        row["cause"] = "other"
    rows.append(row)
df = pd.DataFrame(rows)
pd.set_option("display.width", 250)
print(df.to_string(index=False))
wrong = df[df.cause != ""]
print(
    f"\nwinner right {int((df.cause == '').sum())} / {len(df)}; wrong by cause: {wrong.cause.value_counts().to_dict()}"
)
print(
    "by end_reason (right / points):",
    {k: f"{int((g.cause == '').sum())}/{len(g)}" for k, g in df.groupby(df.end.fillna("no rally"))},
)
