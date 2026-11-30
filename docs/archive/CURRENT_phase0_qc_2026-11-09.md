# CURRENT — project state (keep ≤ 2 pages; older entries go to docs/archive/)

Updated: 2026-11-09 (QC verdict on Phase 0). Branch: `v2`. Builder: Codex (`AGENTS.md`). QC: Claude (`docs/QC_PROTOCOL.md`).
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
**Phase 0 (`fa9eb32`): ACCEPTED by QC (2026-11-09).** Scope matched BUILD_BRIEF §1.1 exactly; no QC-owned path touched; ruff clean;
API_CONTRACT names present with the contracted signatures; `players:` 25 keys, identity 984 lines (probe OK); M0/M1 green; roster and
non-empty corrections raise `NotImplementedError` (acceptance reports them as skipped, as intended). Next hand-back = **M2a**
(BUILD_BRIEF §2). Findings to carry into M2a:
- **F-v2-1 (builder, minor).** `tests/unit/test_cut_feet.py::test_cut_box_foot_point_is_unbiased_on_every_camera[standard|high]`
  fail on `495e8c7` and on Phase 0 (0.9659 / 0.9747 outside the test's own 0.85–0.95 band). Builder-owned test: fix the cut-foot bias
  or re-derive the band with the derivation written in the test — never just widen it. Cut-foot points feed AC-2.2.
- **F-v2-2 (builder, nit).** The rewrite stripped the "why" docstrings from `candidates.py` / `tracklets.py` (rationale of the cut-ray
  search, when a tracklet ends, what the duplicate test is). Put the rationale back in one paragraph each; AGENTS "keep code readable".
- **Fixed by QC (was the builder's Q1):** `qc/sim/scenarios.py::Scenario.player_ids` read `MatchSim.players` (does not exist) → 20
  setup errors in roster mode. Now derived from `MatchSim.persons` (kind == "player").
- **Done by QC (was Q2):** `qc/probes/m2/probe_scaling.py` rewritten on the public API only (roster mode by default, `--auto`), no
  archived imports, `resource` optional; `own_loss.py`, `p2_terms.py`, `s3_null.py` archived (they decomposed the retired L2–L4 layers);
  `panel.py` now runs every sim case in auto **and** roster mode and `--own` dirs in roster mode (`--roster own1_roster.json` default,
  `none` for auto). `own1_roster.json` has 4 more entries at frame 6214 so the 200–330 s half can be re-anchored on its own.
- **Data rule for M2 (QC):** the detections Codex regenerated on W (`runs/phase0-own1-before`, 9 897 frames, GTX 1650 FP32) are the
  fixed input for every M2 own1 comparison; record their sha256 in the Builder log once and never regenerate them mid-milestone.
  The round-5 reference 0.942 / 0.972 was measured on *different* detections — comparable in spirit, not byte for byte.

## Backlog (not current gates - ACCEPTANCE P1)
Coach/bystander auto families if at-spec footage warrants; second camera; optional audio timing; QC PB Vision comparison.

## Data
- D-OWN at spec: **not yet recorded** (owner: ≥ 3 sessions × ≥ 20 min, camera ~4 m, 1080p, one court in frame, CAMERA_SETUP v2).
- Interim: own1 (6 m 20 s, 1276×718, 1.48 m camera) with QC labels `qc/fixtures/own/own1_gt.json` (17 rallies, 21 hits, 14 bounces),
  calibration `own1_calib_gt.json`, hand-made roster `own1_roster.json` (frame 457), round-5 coverage reference `own1_ref_9098077.json`.
- D-OWN-GT labels are human-made with `pba label` (BUILD_BRIEF §4).

## Questions (builder → QC/owner)
_(Phase 0 questions answered in Open QC findings above: fixture fixed, probes ported/archived. None open.)_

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
- 2026-11-09 QC: **Phase 0 `fa9eb32` ACCEPTED.** Static: QC-owned paths untouched, ruff clean, API names/signatures per contract,
  budget probe OK (25 keys / 984 lines). M2 smoke on L with the fixed fixture: **8 failed, 11 passed, 39 skipped, 0 errors** —
  the 8 are the auto-mode identity tests (IDF1 / position / distance) that must fail until M2a; roster mode skips on the builder's
  `NotImplementedError`. QC fixes: `Scenario.player_ids` (persons, not players); `probe_scaling.py` API-only + roster mode;
  `panel.py` auto+roster and `--roster`; `own_loss/p2_terms/s3_null` archived; `own1_roster.json` +4 entries at frame 6214.
  Findings F-v2-1 (cut-foot tests), F-v2-2 (docstrings) carried into M2a. Full suite on L not re-run (builder's W numbers are
  consistent with the smoke set; QC runs the full suite at the M2a hand-back).
- 2026-11-08 QC: v2 setup — merged `m2-redesign` code into `main` docs on branch `v2`; archived STATUS/HANDOVER; wrote DECISIONS, SPEC v2
  edits (§1, §2, §4.1, §4.2, §5.4, §5.7, §5.8, §5.10, §7, §8), ACCEPTANCE v2, API_CONTRACT (Roster, corrections), AGENTS.md, BUILD_BRIEF,
  QC_PROTOCOL, CAMERA_SETUP v2, digest corrections; new `tests/acceptance/test_m2_regression.py` (14 families, roster mode; runs: 2 passed
  in auto mode on ad00b52 code, 18 skipped until `types.Roster` exists); `test_m2.py` runs auto + roster modes; `own1_roster.json`.
