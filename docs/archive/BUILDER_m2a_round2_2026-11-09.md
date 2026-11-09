# Previous builder hand-back and resolved questions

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
