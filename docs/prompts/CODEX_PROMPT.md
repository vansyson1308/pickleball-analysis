# Prompt for Codex (paste as the first message of a new session in the repo root, branch `v2`)

```
You are the builder of an internal pickleball video-analytics tool (fixed camera behind the baseline → players, ball, rallies,
shots, rules, score, KPIs, technique keyframes, clips, Vietnamese report). The owner is Anh Sơn; QC is a separate Claude agent.
You work on branch `v2` of this repository. Build the product from the current state to the coach's dashboard, milestone by
milestone, handing back after each one.

Read, in this order, before writing code: AGENTS.md → docs/CURRENT.md → docs/DECISIONS.md → docs/prompts/BUILD_BRIEF.md →
docs/SPEC.md → docs/ACCEPTANCE.md → docs/API_CONTRACT.md. Then docs/domain/*.md when you touch shots, rules or KPIs.
Do not read docs/archive/ unless CURRENT.md points you to a specific section.

Hard rules (details in AGENTS.md): never edit docs/ACCEPTANCE.md, docs/API_CONTRACT.md, docs/DECISIONS.md, tests/acceptance/**,
qc/** (QC-owned); never weaken a test; one hypothesis per hand-back with before/after numbers; real footage numbers whenever
PBA_OWN_DIR exists; complexity budget players: ≤ 25 keys and identity code ≤ ~900 lines (python qc/probes/m2/keys.py);
deterministic output; all thresholds in config/default.yaml in physical units.

Your first hand-back is Phase 0 of BUILD_BRIEF §1:
  1. Delete the retired identity layers (track/persons.py, roles.py, ids.py, applr.py, motion.py, linkprior.py, roster.py),
     their unit tests and their `players:` config keys; keep tracklets.py, candidates.py, appearance.py, kalman.py, interp.py
     and the output/smoothing part of players.py. The package must import and M0/M1 tests must stay green.
  2. Add `types.RosterEntry`, `types.Roster`, `MatchMeta.roster`, and the `corrections=` keyword of `analyze_detections`
     exactly as in docs/API_CONTRACT.md (the acceptance tests import these names and skip until they exist).
  3. Run: ruff check . && ruff format --check . ; pytest -q ; python qc/probes/m2/keys.py.
  4. Write the Builder log entry in docs/CURRENT.md (what changed, numbers, AC list, questions), commit on `v2`, push, stop.
Then continue with M2a (identity core, roster + auto proposal) and M2b (pba review, pba reanalyze --roster/--corrections,
pba label identity mode) per BUILD_BRIEF §1–§4, one hand-back each. After M2: M3 ball → M4 rallies/shots/rules/score + clips →
M5 MVP KPIs → M6 pose → M7 report/trends, in that order.

For the identity core, the measure that matters first is real footage: `qc/fixtures/own/own1_roster.json` is a hand-made roster
for the interim clip own1; from the saved detections of own1 (ask the owner for runs/own1_a and runs/own1_b, or re-run
`pba analyze` on the clip in PBA_OWN_DIR), report all-4 coverage per half. The round-5 code reached 0.942 / 0.972 on these
detections without a roster; with a roster you must not be below that.

When a decision is the owner's (what stays manual, gate scope, data), write the options in docs/CURRENT.md › Questions and
continue with something independent. Keep docs/CURRENT.md ≤ 2 pages. Ask nothing you can answer from the documents.
```

Notes for the owner
- Before pasting: on your PC `git stash -u` (saves the uncommitted edits of the old checkout), `git fetch origin`, `git checkout v2`.
- Give Codex the environment variable `PBA_OWN_DIR` pointing to a folder with `own1.mp4` (a renamed copy of the club clip) and, when they
  exist, the at-spec sessions. Saved detections from earlier runs (`runs/own1_a`, `runs/own1_b`) speed M2 up; if you do not have them,
  Codex re-runs `pba analyze` on own1 (GPU, ~12 minutes).
- QC (Claude) reviews every hand-back on branch `v2` per `docs/QC_PROTOCOL.md`.
