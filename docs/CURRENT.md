# CURRENT — project state (keep ≤ 2 pages; older entries go to docs/archive/)

Updated: 2026-11-08 (Builder; QC pending). Branch: `v2`. Builder: Codex (`AGENTS.md`). QC: Claude (`docs/QC_PROTOCOL.md`).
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

## Open QC findings (builder: fix these first)
Phase 0 submitted; QC verdict pending. Identity now follows the roster/review reset (SPEC §5.4 v2).

## Backlog (not current gates - ACCEPTANCE P1)
Coach/bystander auto families if at-spec footage warrants; second camera; optional audio timing; QC PB Vision comparison.

## Data
- D-OWN at spec: **not yet recorded** (owner: ≥ 3 sessions × ≥ 20 min, camera ~4 m, 1080p, one court in frame, CAMERA_SETUP v2).
- Interim: own1 (6 m 20 s, 1276×718, 1.48 m camera) with QC labels `qc/fixtures/own/own1_gt.json` (17 rallies, 21 hits, 14 bounces),
  calibration `own1_calib_gt.json`, hand-made roster `own1_roster.json` (frame 457), round-5 coverage reference `own1_ref_9098077.json`.
- D-OWN-GT labels are human-made with `pba label` (BUILD_BRIEF §4).

## Questions (builder → QC/owner)
- QC: 20 setup errors precede builder code: `qc/sim/scenarios.py:49` reads `MatchSim.players`, but
  `qc/sim/rally.py:92` defines `persons`. Reproduce with the AGENTS M2 smoke command; please fix the fixture.
- QC: port `own_loss.py` / `probe_scaling.py` from retired APIs (scaling also imports an archived test and Unix `resource`).
  Builder replay below provides interim coverage. No owner decision blocks Phase 0.

## Builder log
- **Phase 0, 2026-11-08. Hypothesis:** retire the identity stack within budget, preserve M0/M1, expose v2 inputs.
- Deleted seven retired modules, seven dedicated test modules and three direct L2-L4 tests. Retained candidate/cut-foot geometry,
  appearance, Kalman tracklets, interpolation and RTS output; removed obsolete bookkeeping/settings. Gap/jump durations use seconds.
  Invariant tests still require zero violations, checking all four current counters.
- Added `RosterEntry`, `Roster`, `MatchMeta.roster`, `corrections=` and six passing contract/time-unit tests. Roster/nonempty
  corrections raise `NotImplementedError`. Temporary continuous-tracklet output warns that persistent identity is unbuilt.
- **Budget:** 127 -> 25 keys; 3,688 -> 984 counted lines; `qc/probes/m2/keys.py` **OK** (990 allowance).
- **Windows checks:** ruff lint/format PASS. Full pytest: **372 passed, 13 failed, 175 skipped, 20 errors** (25:03).
  M0/M1: 66 passed, 1 OWN skip; comparable non-slow subset **65 -> 65 passed**. M2 smoke: 11 passed, 8 failed, 19 skipped,
  20 fixture errors. Auto IDF1 end-change/crossings: 0.3378/0.3185. Logs: `runs/phase0-final-pytest.log`, `phase0-after-m2-smoke.log`.
- **Real footage (INTERIM): all-4 coverage 0.8281 -> 0.0000** (2250 -> 0 / 2717 rally frames),
  **0.7466 -> 0.0000** (778 -> 0 / 1042). Identity is unusable pending M2a. Both halves pass QC sanity, invariants = 0;
  repeated public-API replay gives 15 byte-identical table/metrics files each. Round-5 target remains **0.942/0.972**.
  Original runs absent: regenerated 9,897 frames at 7.18 fps (GTX 1650 FP32), `../own/own1.mp4`, manual camera, 0-330 s;
  replayed identical detections on `495e8c7`/Phase 0 over 0-200/200-330 s. These are new detections, not the round-5 stream.
  Saved source: `runs/phase0-own1-before`; results: `runs/phase0-coverage-{before,after}`. Reproduce:
  `python scripts/probe_own1_coverage.py RUN OUT [--source BASELINE_CHECKOUT] [--repeat]`.
- **AC (builder, W only):** 0.1/G.1 FAIL (suite); 0.2-0.6, 1.1-1.3/1.5 automated checks PASS;
  0.7 not remeasured; 1.4/2.4 OWN PENDING; 2.1a/b, 2.2 FAIL; 2.3 sanity PASS; 2.5 unbuilt;
  2.6 budget PASS, scale PENDING (probe incompatible); G.3 PASS; G.4 API replay PASS, CLI gate not rerun.
- **Gaps:** 11 identity failures (8 acceptance, 2 future-frame stability, 1 end-change); 20 QC setup errors above.
  Two unchanged cut-foot uncertainty tests also fail on baseline `495e8c7`: 0.9659/0.9747 vs allowed 0.85-0.95.
  M2a/M2b and at-spec footage/ground truth remain outstanding. No QC-owned files changed; stop for QC.

## QC log
- 2026-11-08 QC: v2 setup — merged `m2-redesign` code into `main` docs on branch `v2`; archived STATUS/HANDOVER; wrote DECISIONS, SPEC v2
  edits (§1, §2, §4.1, §4.2, §5.4, §5.7, §5.8, §5.10, §7, §8), ACCEPTANCE v2, API_CONTRACT (Roster, corrections), AGENTS.md, BUILD_BRIEF,
  QC_PROTOCOL, CAMERA_SETUP v2, digest corrections; new `tests/acceptance/test_m2_regression.py` (14 families, roster mode; runs: 2 passed
  in auto mode on ad00b52 code, 18 skipped until `types.Roster` exists); `test_m2.py` runs auto + roster modes; `own1_roster.json`.
