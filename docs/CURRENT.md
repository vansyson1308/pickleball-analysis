# CURRENT — project state

Updated: 2026-11-09. Branch `v2`. Owner: Anh Sơn. Builder: Codex. QC: Claude.
Authority: DECISIONS → SPEC → ACCEPTANCE/API_CONTRACT; plan: `prompts/BUILD_BRIEF.md`.

## Milestones (QC keeps this table; builder edits the Builder log only)
| Milestone | State | Gate status |
|---|---|---|
| M0 Foundation | PASS (2026-11-07) | AC-0.1–0.7 |
| M1 Calibration | PASS (2026-11-07) | AC-1.4 to re-run on at-spec footage |
| M2 Players v2 — Phase 0 | ACCEPTED (2026-11-09, `fa9eb32`) | — |
| M2 Players v2 — M2a identity | **round 2 `583bd25` ACCEPTED on sim/D-REG (QC 2026-11-09)** | 2.1a/2.1b/2.2/2.3 PASS; 2.6 budget PASS, **2.6 runtime FAIL (67.6 s on L)** → fix inside M2b; interim own1 target met; 2.4 [OWN] pending |
| M2 Players v2 — **M2b review/reanalyze/label (+ D14 side task)** | **current** | AC-2.5, R15 |
| M3 → M4 (+clips) → M5 → M6 → M7 | not started (ScoreEngine 82/82 merged) | — |

`qc/CURRENT_MILESTONE` = 2. Earlier state/log: [`archive/CURRENT_phase0_qc_2026-11-09.md`](archive/CURRENT_phase0_qc_2026-11-09.md).

## Open QC findings (builder: fix these first) — M2a round 2 `583bd25` ACCEPTED (sim/D-REG)
QC reproduced everything on L: smoke **55 passed, 3 skipped** (11:15); own1 ledger on the fixed stream L5 **0.653 / 0.780** (= builder),
L4 0.638 / 0.749, L1 unchanged 0.681 / 0.771 → both halves ≥ L1 − 0.03; `switch_map end_change_match` and scaling: see QC log.
Closed: F-v2-3 (joint per-segment MILP), F-v2-4 (interim target met), F-v2-6 (I5 4/4), F-v2-5 (informational). Carry-overs:
- **F-v2-7 (nit, still open).** 990 identity lines vs ~900; `identity.py` is dense (one-letter names, `_flow` undocumented beyond one
  line). Before M2 closes: either trim to ≤ 900 or write the rationale paragraph for `_flow`/`assign` (what the MILP variables and
  constraints are) — readability is a hard rule in AGENTS.
- **F-v2-8 (blocking for M2 closure, AC-2.6 runtime).** `probe_scaling.py 108000` on L: **67.6 s** (round 1: 52.7 s; gate ≤ 60 s),
  peak RSS 997 MB; the smoke set takes 11 min on L. The joint MILP per segment is the new cost. Fix inside the M2b hand-back as its own
  small hypothesis (profile first — cProfile top 10 in the Builder log — then change one thing); M4 will add rally boundaries, i.e. more
  segments, so the margin must be real, not 59 s.
- **F-v2-9 (M2b scope).** Automatic mode still uses the greedy path (`assign` with an empty roster, then `propose`); acceptable because
  the proposal feeds the joint solve, but the proposal's own quality is what AC-2.4(auto, informational) will measure on at-spec footage.
- New owner decisions **D14** (public footage as a development set, side task in BUILD_BRIEF §7) and **D15** (overlay clips in M7-lite)
  — read `docs/DECISIONS.md`; ACCEPTANCE datasets gained **D-PUB** (development only, never a gate); AC-7.0 gained the overlay clips.

## Data
`PBA_OWN_DIR` unset; at-spec D-OWN sessions/identity labels still missing. Own1 is **INTERIM**, not AC-2.4 evidence.
Fixed source: `runs/phase0-own1-before/detections.jsonl.gz`, 9,897 frames; never regenerated this round.
SHA256: `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`.
Roster: `qc/fixtures/own/own1_roster.json`, anchors at 457/6214. Round-5 .942/.972 used different detections.

## Builder log - M2a round 2, 2026-11-09 (ready for QC)
**Hypothesis:** solving all pieces jointly within each bounded segment resolves ambiguous starts using subsequent motion.
Replaced start-time batches with exclusive labelled paths + nobody, previous end-state continuity and hard anchors.
Gap costs use both endpoint velocities and the existing L1 velocity prior; detector confidence separates strays.
Second-best margin, appearance and coverage feed rally confidence. No config/geometry changes; one-second cap unchanged.

- **End-change:** IDF1 .86394 → **.99045**, switches 6 → **4/43**, roster names verbatim (saved D-SYN stream).
  QC `switch_map.py end_change_match`: **4 → 2** map changes; rally-2 swap removed; temporary A swap at rally 34, restored at 35.
  Logs: `runs/m2a-r2-end-final.log`, `runs/m2a-r2-switch-{before,final}.log`.
- **Fixed own1 ledger** (`own_decompose.py runs/phase0-own1-before`; `runs/m2a-r2-ledger-{before,final}.log`):

  | Level | Before | After |
  |---|---|---|
  | L0 | 1.000 / 1.000 | 1.000 / 1.000 |
  | L1 | .681 / .771 | .681 / .771 |
  | L2 | .668 / .768 | .668 / .768 |
  | L3 | .658 / .753 | .664 / .761 |
  | L4 | .594 / .535 | .638 / .749 |
  | L5 | .595 / .571 | **.653 / .780** |

  L5 = **1773/2717 / 813/1042**; both ≥ L1−.03. Source SHA256 remains
  `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`. `pba qc` PASS; I1-I3 counters zero.
- **Tests:** I5 **0/4 → 4/4 PASS**. Smoke **50 P / 5 F / 3 S → 55 P / 0 F / 3 S** (17:07 W); both modes/all 14 families PASS.
  Full rerun **428 P / 159 S** (30:37 W); Ruff check/format PASS. Logs: `runs/m2a-r2-{smoke,full}-final.log`.
  First full run found an implausible-gap regression: recovered ids now persist while impossible missing rows stay unfilled.
  Added five joint-assignment/uncertainty tests. QC's Q2: legacy walk test checks in-play coverage + each id's destination.
  No active tolerance weakened; no QC-owned path edited.
- **G.4 PASS:** actual CLI auto replay **20/20** files byte-identical; full-stream roster replay **15/15**.
  Evidence: `runs/m2a-r2-{cli,roster}-replay/` and corresponding `*-final.log` files.
- **Budget:** **25 keys / 990 lines**, `keys.py` OK (unchanged count); F-v2-7's ~900-line nit remains for QC.
  W serial scaling **114.9 → 122.9 s**, 431,950 rows (informational); L previously 52.7 s, new L measurement belongs to QC.
- **AC:** 2.1a/b, 2.2, interim own1, G.1/G.4 PASS; 2.3 carries QC PASS; 2.6 budget OK, new L runtime pending QC;
  2.4 at-spec pending; 2.5/M2b pending. Existing automatic-substitute/tag/review gaps remain outside this one hypothesis.
  **Questions:** none new; applied Q1's fixed stream/denominator and Q2's in-play rule. Stop after this hand-back for QC.
  Prior builder entry: [round 1](archive/BUILDER_m2a_round1_2026-11-09.md).

## Questions — owner/QC
1. **Own1 input/denominator:** first anchor follows the 107-frame first rally; ≤1 eligible far detection at
   1478–1514 and 1545–1630 (100 frames inside rallies). Frame 1550 hides the far player behind the near one.
   Options: assess anchored/visible identity plus separate missing coverage; or add earlier anchors/manual occlusion
   data and explicitly decide any change to one-second interpolation. Targets remain unchanged;
   these gaps do not explain all assignment losses.
2. **Legacy unit versus SPEC 5.4:** end-change unit expects ≥342/360 rows including x=−.3 to −1.75 m off-court.
   Options: judge in-play coverage plus IDs after the walk, or change the product's off-court row rule.
   The failing assertion is untouched.

## QC log / backlog
2026-11-09 QC: **M2a round 2 `583bd25` ACCEPTED (sim/D-REG); AC-2.6 runtime FAIL carried into M2b.** Reproduced on L: smoke 55 P / 3 S
(11:15); own1 ledger L5 0.653 / 0.780 (L1 0.681 / 0.771, L4 0.638 / 0.749); `switch_map end_change_match`: 2 map changes / 43 rallies
(A1↔A2 at rally 34, restored at 35; rally-2 swap gone); `probe_scaling 108000`: 67.6 s. Docs: D14/D15 recorded, D-PUB dataset and
overlay clips added (ACCEPTANCE, BUILD_BRIEF §7). Next: M2b (+ D14 candidate list, + AC-2.6 runtime).
2026-11-09 QC: **M2a round 1 `cf7d07c` RETURNED** (findings F-v2-3…7 above). Reproduced own1 0.595/0.571 and the smoke set
(5 F / 50 P / 3 S, 10:23 on L); scaling 52.7 s on L (AC-2.6 PASS); ledger probe `own_decompose.py` and switch locator `switch_map.py`
added (QC-owned); `panel.py` loader fixed (`load_roster` was missing); `keys.py` counts list keys. Next hand-back = M2a round 2 with
one hypothesis (F-v2-3), then M2b.
2026-11-09: Phase 0 accepted; M2a awaits independent QC. Prior verdict is in the linked archive.
Backlog: at-spec footage, coach/bystander auto families if warranted, second camera, optional audio, PB Vision comparison.
