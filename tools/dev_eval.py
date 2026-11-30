"""Measure contact retention on QC's published event audits (M3 rounds 3 through 9; round 9 holds re-judges only).

Run from any directory: python tools/dev_eval.py RUN_ROOT [--csv per-key.csv].
RUN_ROOT contains one directory per audited video, each with events.parquet.
The blind rejudgements of earlier builder samples are not extra QC sample events.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

AUDITS = Path(__file__).resolve().parents[1] / "qc" / "audits"
ROUNDS = ("3", "4", "4b", "5", "6", "7", "8", "9")
# Earlier audit notes explicitly corrected the emitted ID or could not identify the hitter.
HITTER = {
    "E41": None,
    "E71": None,
    "G503": None,
    "G505": "A2",
    "G508": "B2",
    "G529": None,
    "H618": "B1",
    "H641": None,
    "J7O06": "A1",
    "J7O14": "B2",
    "J7O40": "A2",
    "J7D48": "A2",
    "K8O31": "B2",
    "K8D07": "B2",
    "K8D34": "A2",
}
# Retain the round-8 builder count for legacy verdicts where only the note identifies handling.
LEGACY_DEAD = (
    "dead time",
    "dribble",
    "pre-serve",
    "rolling",
    "picks",
    "picked",
    "scooped",
    "tossed",
    "dropped",
    "fed back",
    "walking",
    "caught",
    "carried",
)


def evaluate(run_root: Path) -> pd.DataFrame:
    """Return one row per QC audit key; missing video directories are errors."""
    rows = []
    tables = {}
    for number in ROUNDS:
        audit = json.loads((AUDITS / f"m3_round{number}_events_audit.json").read_text(encoding="utf-8"))
        for item in audit.get("events", []):  # round 9: no fresh QC events
            clip = item["video_id"]
            if clip not in tables:
                events = pd.read_parquet(run_root / clip / "events.parquet", columns=["frame", "type", "player_id"])
                tables[clip] = events[events.type.isin(["hit", "bounce"])]
            near = tables[clip][(tables[clip].frame - item["frame"]).abs() <= 3]
            same = near[near.type == item["type"]]
            verdict = item["verdict"]
            note = item.get("note", "").lower()
            legacy = number in ("3", "4", "4b", "5", "6", "7") and any(word in note for word in LEGACY_DEAD)
            dead = item.get("dead_time", False) or (verdict == "false" and legacy)
            label = "dead" if dead and verdict != "unclear" else verdict
            expected = HITTER.get(item["key"], item.get("player_id"))
            rows.append(
                dict(
                    audit=number,
                    key=item["key"],
                    video=clip,
                    frame=item["frame"],
                    type=item["type"],
                    label=label,
                    qc_dead=bool(item.get("dead_time")) and verdict != "unclear",
                    expected_player=expected,
                    emitted=not same.empty,
                    any_event=not near.empty,
                    hitter=(same.player_id == expected).any() if expected and not same.empty else None,
                    matched=" ".join(f"{r.frame}/{r.type}/{r.player_id}" for r in near.itertuples()),
                )
            )
    return pd.DataFrame(rows)


def report(rows: pd.DataFrame) -> None:
    hits = rows[(rows.label == "correct") & (rows.type == "hit")]
    for name, group in [*hits.groupby("audit", sort=False), ("pooled", hits)]:
        print(f"{name}: retained hits {group.emitted.sum()}/{len(group)} = {group.emitted.mean():.4f}")
    bounces = rows[(rows.label == "correct") & (rows.type == "bounce")]
    dead = rows[rows.label == "dead"]
    explicit = rows[rows.qc_dead]
    false = rows[rows.label == "false"]
    actors = hits.hitter.dropna().astype(bool)
    print(f"true bounces retained {bounces.emitted.sum()}/{len(bounces)}")
    print(f"retained true hits with a decidable player: correct {actors.sum()}/{len(actors)}")
    print(f"dead-time contacts emitted as any event {dead.any_event.sum()}/{len(dead)}")
    print(f"of the explicitly flagged QC dead-time contacts: {explicit.any_event.sum()}/{len(explicit)}")
    print(f"other false events still emitted as their type {false.emitted.sum()}/{len(false)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_root", type=Path)
    parser.add_argument("--csv", type=Path, help="write all keys and their matching events")
    args = parser.parse_args()
    result = evaluate(args.run_root)
    report(result)
    if args.csv:
        result.to_csv(args.csv, index=False)
