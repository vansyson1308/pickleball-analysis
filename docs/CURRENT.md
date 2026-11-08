# CURRENT — project state

Updated: 2026-11-09. Branch `v2`. Owner: Anh Sơn. Builder: Codex. QC: Claude.
Authority: DECISIONS → SPEC → ACCEPTANCE/API_CONTRACT; plan: `prompts/BUILD_BRIEF.md`.

## Milestones
M0/M1 accepted (M1 OWN recheck pending). **M2a: candidate FAIL, not complete; handed back for QC.**
Phase 0 accepted; M2b not started. Then M3 → M4 + clips → M5 MVP KPIs → M6 → M7.
ScoreEngine already merged. `qc/CURRENT_MILESTONE` = 2. Earlier state/log:
[`archive/CURRENT_phase0_qc_2026-11-09.md`](archive/CURRENT_phase0_qc_2026-11-09.md).

## Open QC findings
- **Phase 0 `fa9eb32` ACCEPTED.** Pulled QC `7e1bcfd`, `4175314`: fixture, probes, frame-6214 anchors.
- **F-v2-1 builder addressed, awaiting QC:** cut-foot posterior mean and covariance; test derives the scalar
  cut-ray marginal's 90% quantile, 1.64485 (old statistic incorrectly used 2-D 2.146).
  The 0.85–0.95 coverage band, bias and position-error limits are unchanged.
  Standard/high/low coverage: .9432/.9444/.9018; bias: −.0815/+.0089/−.0968 m.
  Standard/high single-frame p90: .3709/.1946 m; low-camera tracked p90 test passes.
- **F-v2-2 builder addressed, awaiting QC:** restored candidate/tracklet rationale paragraphs.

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
2026-11-09: Phase 0 accepted; M2a awaits independent QC. Prior verdict is in the linked archive.
Backlog: at-spec footage, coach/bystander auto families if warranted, second camera, optional audio, PB Vision comparison.
