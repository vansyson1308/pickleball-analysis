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

## Builder log — M2a, 2026-11-09
**One hypothesis:** roster anchors plus bounded motion/local-appearance assignment can recover persistent identities
without the retired whole-session identity layers. **Not established:** regression families pass, but identity,
real coverage and runtime gates remain unmet.

- Added anchors, bounded tracklet pieces, start-time Hungarian assignment with nobody, automatic roster proposal/
  thumbnails, rally confidence/review flags, physical RTS rows, swap/unknown windows. Batched projection and compiled
  Kalman arithmetic; explicit scipy/numba dependencies.
- **Simulation:** auto end-change IDF1 .3378 → .86394; roster unimplemented → .86394.
  Six switches / 43 rallies in both modes; roster A1/A2 swap. Crossings passes both modes.
  M2 smoke: **50 passed, 5 failed, 3 skipped**; all **14 regression families** pass, including R15.
  Log: `runs/m2a-fourth-acceptance.log`. Full suite: **412 passed, 11 failed, 159 skipped** (28:46),
  `runs/m2a-full-pytest.log`; then aligned one stale rally-column expectation to SPEC 4.2:
  `tests/unit/test_tables_writers.py` **13 passed**. Ten failures remain unresolved; production code unchanged afterward.
- **Own1 all-four:** Phase 0 0/0 → **1617/2717 = .59514 / 595/1042 = .57102**, below .942/.972.
  Older `495e8c7` on this same fixed stream was .8281/.7466. Current rows: 18,628/12,025.
  Both halves pass `pba qc`, invariant counters zero. Results: `runs/m2a-own1-final/measurements.json`.
  Reproduce: `python scripts/probe_own1_coverage.py runs/phase0-own1-before OUT --roster qc/fixtures/own/own1_roster.json --repeat`.
- **Determinism:** each roster half repeats 15 table/metrics files byte-for-byte; actual `pba reanalyze` twice
  on the full fixed stream (auto) repeats 20 output files, including proposal/thumbnails.
  Hashes: `runs/m2a-cli-replay/replay-hashes.json`.
- **Budget:** 25 → 25 keys; 984 → 990 counted lines; `keys.py` **OK**. Ruff lint/format PASS (136 files).
  Scale, serial: **114.9 s / 108,000 frames**, 431,950 rows; **FAIL** ≤60 s target (W; L not measured).
  Command: `python qc/probes/m2/probe_scaling.py 108000`; log: `runs/m2a-scale-serial.log`.
  Fresh D-BCAST GPU run: 1,798 frames, **15.75 processed fps**, QC PASS, max player speed 4.58 m/s.
- Deleted three tests of removed unused smoothing/splitting/long-occlusion helpers; retained active end-to-end
  jump, speed, gap and invariant assertions. Replaced Phase-0 stub expectations with roster semantics; added
  proposal/thumbnail/confidence tests and exact v2 rally columns. No QC-owned paths edited or active assertions relaxed.
- **AC (builder, W):** 2.1a FAIL; 2.1b/2.2/2.3 PASS; 2.4 at-spec PENDING, interim target FAIL;
  2.5 M2b PENDING; 2.6 budget PASS, runtime target FAIL; G.1 FAIL, G.3/G.4 PASS.
- **Gaps:** start-time batches do not yet solve whole segments jointly; boundary ambiguity causes persistent swaps.
  Own coverage remains poor. Automatic substitutes and explicit low confidence after blind gaps remain unfinished.
  `tag`/review/CLI roster-corrections/label await M2b; only swap/unknown implemented.
  Four I5 stray-stability cases fail: lost/moved rows 0/276, 0/459, 114/859, 362/940 (match/hidden/bystander/handover).
  I1–I4 pass. Legacy end-change unit fails (195 versus ≥342 rows). M2a is not accepted.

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
