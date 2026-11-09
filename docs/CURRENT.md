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

## Builder log - M2b, 2026-11-09
**Hypothesis:** offline roster confirmation and exact corrections can replay saved detections without changing unedited rows.
Missing review/label/tag workflows → implemented; [usage/schema](LABELS.md).

- **Tests:** focused **31/31**, I5 **4/4**, R15, JS unit **2/2**, imports and Ruff PASS. Smoke **55 P/3 S → 55 P/3 S**;
  full **428 P/159 S → 447 P/159 S** (34:23 W). Logs `runs/m2b-{full,smoke}-final.log`.
- **Own1:** L5 **.653/.780 → .653/.780** (1773/2717; 813/1042), accepted M2a players byte-identical, I1–I3=0, `pba qc` PASS.
  L0–L4 unchanged; fixed SHA256 above. Evidence: `runs/m2b-ledger-final.log`.
- **F-v2-8 authorized runtime hypothesis:** reject impossible alternate costs before covariance/distance work. Paired W **125.8→101.2 s**
  (-19.5%), 7/7 tables identical; standalone 108k **102.0 s W**, informational. L: **67.6 s → QC pending**.
  Before profile top 10 (cumulative seconds): analyze 154.8; track_players 126.5; update 73.6; _ambiguous 31.2; assign 28.6;
  build_timeline 27.3; _costs 27.1; calibrate 24.2; identity.cost 23.7; eigvalsh 23.2.
- **Review saved-file checks PASS:** 4 proposals/7 boxes, 8 confidence-sorted rallies/49 JPEGs; swap/unknown/tag; **6,671 unedited rows
  byte-identical**; all 8 hand-drawn anchors remain editable in presentation logic. Confirm/corrected replay **20.8/34.1 s W** (concurrent tests). G.4: auto **74/74**, roster/corrected **15/15** each.
- `pba review runs/m2b-own1` opened. Browser console/rendering/downloads/screenshot: **not verified by builder**; security policy blocked
  file access and alternate routes. `runs/m2b-own1/review/selftest.png` **not created**. Label keyboard save/quit PASS;
  native layout/pointer **not verified by builder** (capture timeout). Manual clicks/minutes belong to QC_PROTOCOL §4.
- **Budget:** 25 keys; **990→1,011 lines**, probe OVER BUDGET; [written rationale](IDENTITY_SOLVER.md). No QC-owned edits or weakened tests.
- **AC:** R15/G.4 PASS; 2.1–2.3 regression confirmation running; 2.4 at-spec pending; 2.5 browser/L timing pending;
  2.6 keys PASS, line rationale submitted, L runtime pending. [Detailed evidence](archive/BUILDER_m2b_2026-11-09.md).

## Questions - owner/QC
1. **D14:** approve all [six candidates](DATA_PUB_CANDIDATES.md), name a subset, or require permission/CC alternatives first.
   `scripts/fetch_pub.py` requires approval. No public video downloaded; no approved manifest created. D15 stays with M4/M7-lite.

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
