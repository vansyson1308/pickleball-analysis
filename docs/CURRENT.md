# CURRENT — project state (keep ≤ 2 pages; older entries go to docs/archive/)

Updated: 2026-11-08 (QC). Branch: `v2`. Builder: Codex (`AGENTS.md`). QC: Claude (`docs/QC_PROTOCOL.md`).
Owner decisions: `docs/DECISIONS.md`. Plan: `docs/prompts/BUILD_BRIEF.md`. Gates: `docs/ACCEPTANCE.md` v2.

## Milestones
| Milestone | State | Gate status |
|---|---|---|
| M0 Foundation | PASS (2026-11-07) | AC-0.1–0.7 |
| M1 Calibration | PASS (2026-11-07) | AC-1.1–1.5; AC-1.4 to re-run on at-spec footage |
| M2 Players (semi-automatic identity, v2) | **current** — Phase 0 + M2a + M2b per BUILD_BRIEF §1 | AC-2.1a/b, 2.2, 2.3, 2.5, 2.6 on sim/D-REG; AC-2.4 [OWN] pending at-spec footage |
| M3 Ball / 3-D / events | not started | — |
| M4 Rallies / shots / rules / score (+ M7-lite clips) | ScoreEngine merged (82/82); rest not started | — |
| M5 Metrics (MVP 8 first) | not started | — |
| M6 Pose & technique | not started | — |
| M7 Report / review / trends | not started | — |

`qc/CURRENT_MILESTONE` = 2.

## What changed on 2026-11-08 (v2 reset)
- The 17-round M2 loop was stopped. Diagnosis and advice: `docs/archive/ADVISOR_REVIEW_2026-11-08.md`. Owner decisions: `docs/DECISIONS.md`.
- Identity is now **semi-automatic** (roster + review + corrections), rally-by-rally assignment; the global L2–L4 design is retired (SPEC §5.4 v2).
- Acceptance v2: frozen per milestone; 14 regression families (`tests/acceptance/test_m2_regression.py`) replace the 30-test robustness suite
  (archived in `qc/archive/`). Real footage at spec is the referee; own1 (1.48 m camera) is a smoke clip.
- `docs/STATUS.md` of rounds 1–17 (QC and builder versions) archived under `docs/archive/`.

## Open QC findings (builder: fix these first)
None open — v2 starts clean. Phase 0 of BUILD_BRIEF §1 is the first hand-back.

## Backlog (candidates for later milestones; NOT gates now — ACCEPTANCE P1)
- Coach/bystander automatic-mode families from 2026-11-07 (archived tests) — revisit only if at-spec footage shows the problem.
- Second camera (side view at the net post) for 3-D and technique.
- Audio onset hit timing (AC-3.6, optional).
- PB Vision baseline run on one club clip (QC, informational).

## Data
- D-OWN at spec: **not yet recorded** (owner: ≥ 3 sessions × ≥ 20 min, camera ~4 m, 1080p, one court in frame, CAMERA_SETUP v2).
- Interim: own1 (6 m 20 s, 1276×718, 1.48 m camera) with QC labels `qc/fixtures/own/own1_gt.json` (17 rallies, 21 hits, 14 bounces),
  calibration `own1_calib_gt.json`, hand-made roster `own1_roster.json` (frame 457), round-5 coverage reference `own1_ref_9098077.json`.
- Labelling tool for D-OWN-GT: `pba label` (builder, BUILD_BRIEF §4). Labels are made by a person.

## Questions (builder → QC/owner)
_(none yet)_

## Builder log
_(Codex appends here at each hand-back: hypothesis, change, before/after numbers (sim + real), AC list, gaps, questions. Keep it short; move
old entries to docs/archive/BUILDER_LOG_v2.md when this file passes 2 pages.)_

## QC log
- 2026-11-08 QC: v2 setup — merged `m2-redesign` code into `main` docs on branch `v2`; archived STATUS/HANDOVER; wrote DECISIONS, SPEC v2
  edits (§1, §2, §4.1, §4.2, §5.4, §5.7, §5.8, §5.10, §7, §8), ACCEPTANCE v2, API_CONTRACT (Roster, corrections), AGENTS.md, BUILD_BRIEF,
  QC_PROTOCOL, CAMERA_SETUP v2, digest corrections; new `tests/acceptance/test_m2_regression.py` (14 families, roster mode; runs: 2 passed
  in auto mode on ad00b52 code, 18 skipped until `types.Roster` exists); `test_m2.py` runs auto + roster modes; `own1_roster.json`.
