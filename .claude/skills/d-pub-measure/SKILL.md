---
name: d-pub-measure
description: Measure a change on the three D-PUB clips (pirates-orlando-men, pirates-daytona, pirates-women) with QC's probes, before and after. Use after any change to the ball, contact or event code, and before every hand-back.
---

# Measure on D-PUB (builder, owner's Windows PC)

Paths (owner's PC): repo `C:\Users\MSI\Documents\Pickleball\pickleball-analysis`; clips and their frozen runs
`C:\Users\MSI\Documents\Pickleball\own\pub\<clip>\run\` (`detections.jsonl.gz`, `players.parquet`, `run.json`). Python is the system
Python 3.10 on PATH (numpy 2.2, pandas 2.3); QC re-runs on Linux with pandas 3 — keep code copy-on-write safe.

## 1. Run the stage
- Fast loop (stage only, frozen players, minutes): `python tools/replay_stage.py <tag> [clip ...]` writes
  `runs/<round>/<tag>/<clip>/{ball,events,contacts,shots}.parquet` and hard-links `players.parquet`, `detections.jsonl.gz`, `run.json`.
  (Until that tool exists, `runs/m3r5/trial.py` + `harness.py` do the same; promote them, do not fork a third copy.)
- Final numbers for a hand-back come from the product command, never from the harness:
  `pba reanalyze runs/<round>/final/<clip> --points qc/fixtures/pub/<clip>_points.json [--roster qc/fixtures/pub/<clip>_roster.json]`
  (`pirates-women` has no roster: auto ids). Run the three clips **one after another on an idle machine** when you report time;
  parallel runs make `ball_events_seconds` useless (round 5: 352 s under load).

## 2. Run every probe, every clip
```powershell
$c = "pirates-orlando-men"; $r = "runs/<round>/<tag>/$c"
python qc/probes/m3/pub_crossings.py $r qc/fixtures/pub/${c}_timeline.json --list
python qc/probes/m3/pub_events.py    $r qc/fixtures/pub/${c}_timeline.json qc/fixtures/pub/${c}_ball_gt.json
python qc/probes/m3/pub_ball.py      $r qc/fixtures/pub/${c}_ball_gt.json qc/fixtures/pub/${c}_timeline.json --windows   # not women
python qc/probes/m3/pub_rallies.py   $r qc/fixtures/pub/${c}_timeline.json
python qc/probes/m3/pub_score.py     $r qc/fixtures/pub/${c}_timeline.json qc/fixtures/pub/${c}_score.json --list   # Daytona, women
python qc/probes/m3/keys.py
```
`pub_events.py` and `pub_crossings.py` read an optional earlier `events.parquet` for before/after (see their docstrings).

## 3. Retention against QC's audits (dev set)
`qc/audits/m3_round{3,4,4b,5,6,7}_events_audit.json` hold verified events (`verdict` correct / false / unclear, `note` says
why, `dead_time: true` for dead-time contacts — false under QC_PROTOCOL 3b since 2026-11-19). Report: verified true hits still emitted as `hit` (any player and right
player), verified true bounces still `bounce`, false events still emitted, by key. These audits are a **dev set**: tune on them,
but QC judges every round on a fresh, held-out audit you cannot see. Never key a rule to an audited frame.

## 4. Report (paste into the evidence doc)
One table per clip, columns `before → after`: hits, bounces, crossings explained / wrong side / unexplained, AC-3.5a lines, AC-3.0b/c
lines, contacts by kind, shots with a speed, stage seconds (idle machine), players.parquet sha256 (must not change).
State what was not run. A number from a run under load or from the harness is labelled as such.
