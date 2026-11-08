# CURRENT — project state

Updated: 2026-11-09. Branch `v2`. Owner: Anh Sơn. Builder: Codex. QC: Claude.
Authority: DECISIONS → SPEC → ACCEPTANCE/API_CONTRACT; plan: `prompts/BUILD_BRIEF.md`.

## Milestones (QC keeps this table; builder edits the Builder log only)
| Milestone | State | Gate status |
|---|---|---|
| M0 Foundation | PASS (2026-11-07) | AC-0.1–0.7 |
| M1 Calibration | PASS (2026-11-07) | AC-1.4 to re-run on at-spec footage |
| M2 Players v2 — Phase 0 | ACCEPTED (2026-11-09, `fa9eb32`) | — |
| M2 Players v2 — **M2a identity** | **current; round 1 `cf7d07c` RETURNED (QC 2026-11-09)** | 2.1b/2.2/2.3 PASS; **2.1a FAIL, 2.6 runtime FAIL**; 2.4 [OWN] pending; interim own1 FAIL |
| M2 Players v2 — M2b review/reanalyze/label | not started | AC-2.5 |
| M3 → M4 (+clips) → M5 → M6 → M7 | not started (ScoreEngine 82/82 merged) | — |

`qc/CURRENT_MILESTONE` = 2. Earlier state/log: [`archive/CURRENT_phase0_qc_2026-11-09.md`](archive/CURRENT_phase0_qc_2026-11-09.md).

## Open QC findings (builder: fix these first) — M2a round 1 `cf7d07c` RETURNED
QC reproduced the builder's numbers: own1 all-4 0.595 / 0.571 on the fixed stream (sha256 283ac61d…); M2 smoke on L **5 failed, 50 passed,
3 skipped** in 10 min 23 s — the 5 are end_change_match IDF1 / switches (both modes) and roster-ids-verbatim; all 14 regression
families and crossings pass in both modes. Verdict: **not accepted**, as the
builder itself stated. Closed: F-v2-1 (1-D quantile derivation is right; accepted), F-v2-2 (rationale restored; accepted).

- **F-v2-3 (blocking, AC-2.1a).** Identity is still decided greedily per *start-time batch* (`identity.assign`: Hungarian over the
  pieces that start in the same frame, states carried forward) — the builder's own gap note says so. SPEC §5.4 v2 asks for a joint
  assignment per segment (rally / 10 s window) so that a boundary ambiguity is resolved by the whole segment, not by the first frame.
  Evidence: end_change_match IDF1 0.864 in **both** modes with 6 switches / 43 rallies and an A1↔A2 swap that the roster anchors do
  not undo; `test_ac_2_1_roster_ids_are_kept_verbatim[end_change_match-roster]` fails. QC located it
  (`python qc/probes/m2/switch_map.py end_change_match`): the A1↔A2 swap happens in the **dead time before rally 2 (t ≈ 26 s, game 0)**
  while the partners re-position, and then persists for the whole match; B1↔B2 swap at rallies 24–25 (t ≈ 342–371 s) and are restored
  at the end change. D-SYN streams carry **no appearance** — identity there is motion continuity alone, and the round-3 code held IDF1
  ≥ 0.95 on the same scenario, so the crossing is decidable from motion when the pieces around it are solved together. One hypothesis for round 2: *solve each segment
  jointly* (all pieces overlapping the segment × ids + nobody, continuity from the previous segment's end states, anchors as hard
  constraints) and measure IDF1/switches before and after on the two D-SYN scenarios and the 14 families.
- **F-v2-4 (blocking, interim own1).** QC's ledger `python qc/probes/m2/own_decompose.py RUN [--roster none]` on the fixed stream:

  | level (share of in-rally frames with ≥ 4) | 0–200 s | 200–330 s |
  |---|---|---|
  | L0 detector boxes | 1.000 | 1.000 |
  | L1 candidates in play area | 0.681 | 0.771 |
  | L2 tracklet samples | 0.668 | 0.768 |
  | L3 pieces eligible for assignment | 0.658 | 0.753 |
  | L4 assigned to roster ids | 0.594 | 0.535 |
  | L5 rows (final) | 0.595 | 0.571 |

  L1 is identical on `495e8c7` (QC measured: 0.681 / 0.771) — the 1.48 m camera's ceiling, **not** a regression and not the
  builder's job (at-spec footage will have L1 ≈ 1). The builder's loss is **L3 → L4: −6 points in the first half, −22 in the second**,
  concentrated in a few episodes (worst seconds: 16–18, 34, 211–213, 224, 326–328 s). Round-2 interim target on this stream:
  **L5 ≥ L1 − 0.03 per half** (≈ 0.65 / 0.74), reported with the ledger. The 0.942 / 0.972 reference stays the long-run target on
  at-spec footage, not on own1.
- **F-v2-5 (informational, AC-2.6 PASS on L).** QC: `probe_scaling.py 108000` → **52.7 s**, 431 950 rows, peak RSS 1.04 GB on the 2-CPU
  container (the gate machine); W 114.9 s is slower hardware, not a gate. Watch it: the M2 smoke set now takes 10 min on L (was 4);
  a joint per-segment solve must not make this worse — profile before optimising.
- **F-v2-6 (blocking, SPEC hard rule "no box-order dependence").** Four I5 stray-stability unit tests fail (`tests/unit/test_m2_invariants.py`,
  rows change with box order / strays: 0/276, 0/459, 114/859, 362/940). The builder's own invariant; it must hold before M2a closes.
- **F-v2-7 (nit).** `cut_width_m`/`cut_ground_m` pack mean+sigma into one key — accepted as one prior each; `qc/probes/m2/keys.py` now
  counts a list of ≤ 2 as one key and longer lists per element, so this cannot grow further. 990 lines vs ~900: acceptable while M2a is
  open, not after.
- **Answers to the builder's questions.** Q1 (own1 denominator / anchors): the gate definition and targets do not change; use the ledger
  above — the camera-limited ceiling is L1, your number is L1→L5. No manual occlusion data, no change to the ≤ 1 s interpolation rule
  (SPEC §5.4) without an owner decision. Q2 (legacy end-change unit test expecting rows off court): SPEC §5.4 emits rows only in the play
  area → that builder-owned test is wrong; replace it with in-play coverage + ids after the walk (say so in the log).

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
2026-11-09 QC: **M2a round 1 `cf7d07c` RETURNED** (findings F-v2-3…7 above). Reproduced own1 0.595/0.571 and the smoke set
(5 F / 50 P / 3 S, 10:23 on L); scaling 52.7 s on L (AC-2.6 PASS); ledger probe `own_decompose.py` and switch locator `switch_map.py`
added (QC-owned); `panel.py` loader fixed (`load_roster` was missing); `keys.py` counts list keys. Next hand-back = M2a round 2 with
one hypothesis (F-v2-3), then M2b.
2026-11-09: Phase 0 accepted; M2a awaits independent QC. Prior verdict is in the linked archive.
Backlog: at-spec footage, coach/bystander auto families if warranted, second camera, optional audio, PB Vision comparison.
