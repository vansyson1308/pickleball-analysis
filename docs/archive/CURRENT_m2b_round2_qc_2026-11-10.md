# CURRENT — project state

Updated: 2026-11-10 (QC, M2b round 2 accepted; M2c opened). Branch `v2`. Owner: Anh Sơn. Builder: Codex. QC: Claude.
Authority: DECISIONS → SPEC → ACCEPTANCE/API_CONTRACT; plan: `prompts/BUILD_BRIEF.md`.

## Milestones (QC keeps this table; builder edits the Builder log only)
| Milestone | State | Gate status |
|---|---|---|
| M0 Foundation | PASS (2026-11-07) | AC-0.1–0.7 |
| M1 Calibration | PASS (2026-11-07) | AC-1.4 to re-run on at-spec footage |
| M2 Players v2 — Phase 0 | ACCEPTED (2026-11-09, `fa9eb32`) | — |
| M2 Players v2 — M2a identity | **round 2 `583bd25` ACCEPTED on sim/D-REG (QC 2026-11-09)** | 2.1a/2.1b/2.2/2.3 PASS; 2.6 budget PASS, 2.6 runtime 67.6 s → fixed in M2b (58.5 s); interim own1 target met; 2.4 [OWN] pending |
| M2 Players v2 — M2b review/reanalyze/label | **round 2 `0dfe284` ACCEPTED (QC 2026-11-10)** | AC-2.5 PASS on sim + own1 (page, roster, swap/unknown/tag, downloads, replay; R15, R15b; replay K=3 **26.0 normalised s**); AC-2.6 **57.7 normalised s** PASS, keys 25, lines 1,019 ≤ 1,050; `pba label` not yet used by QC (first use on D-OWN); **AC-2.4 [OWN] still open → M2 stays open** |
| M2 Players v2 — **M2c calibration in the loop** | **current** (opened by QC 2026-11-10 after D-PUB) | AC-1.6 (`tests/acceptance/test_m2_calibration.py`, 5 tests, fail on `0dfe284`) |
| M3 → M4 (+clips) → M5 → M6 → M7 | not started (ScoreEngine 82/82 merged) | — |

`qc/CURRENT_MILESTONE` = 2. Earlier state/log: [`archive/CURRENT_phase0_qc_2026-11-09.md`](archive/CURRENT_phase0_qc_2026-11-09.md).

## Open QC findings (builder: fix these first) — M2b round 2 `0dfe284` ACCEPTED; M2c opened
**Reproduced on L (2026-11-10).** Ruff PASS; full suite **453 P / 159 S** (28:02); QC-owned paths untouched; own1 fixed SHA `283ac61d…`.
Today's container is 1.38× slower than yesterday's (reference commit 353da93: 76.8 / 79.1 / 82.5 s vs 57.4 s), so L timings are now
**normalised** (ACCEPTANCE "Timing on L", `qc/probes/m2/speed_factor.py`, reference commit 353da93). Paired, alternating runs:

| probe | 353da93 (round 1) | `0dfe284` (round 2) | normalised round 2 | limit |
|---|---|---|---|---|
| `probe_scaling 108000` | 76.8 / 79.1 / 82.5 s | 79.5 / 77.8 / 81.0 s | **57.7 s** | 60 s PASS |
| `36000 --corrections 0` | 25.3 / 26.1 s | 25.4 s | 18.4 s | — |
| `36000 --corrections 3` | 84.8 s | 36.1 / 35.8 s | **26.0 s** | 60 s PASS |

Own1, all six orders of [unknown B2, tag A1@6983, swap A1↔A2]: **identical tables**, B2 rows in the unknown window 0, prefix before
the tag frame byte-identical; per-op report printed (tag with no row at its frame → WARNING; unmatched tag → WARNING + `tracking.warnings`);
swap/unknown outside-window rows identical. F-v2-10/11/12/13 **closed**. Lines 1,019 / keys 25 (probe cap now 1,050).

**D-PUB — what the three public videos showed (QC inspected frames, detections and timings on W; re-analysed two on L):**
- They are **corner views from 1.7–2.0 m**, edited (captions, cuts, cropped frame), not behind-baseline views. QC approved them from
  thumbnails — QC's mistake; the candidate table's "behind baseline, right offset" was wrong too. By D16/D17 this class of
  footage is now in scope and these clips are the v1 referee; `pirates-women` (a corner outside the frame) is the hard case.
- **F-v2-14 (blocking → M2c, AC-1.6).** The court model returned scattered keypoints on all three; `n_court_ok` = 0, yet the run
  wrote players/rallies/a proposal from 2–4 fallback homographies with exit code 0. Consequences measured: proposals with a
  spectator / a background person; identity stage **2,040 s and 2,671 s** on W (12–14 unfiltered persons per frame) against 58 s for
  the 4-person clip. With 8 hand-read court points (`qc/fixtures/pub/`): status manual, mean residual 2.0 / 3.4 px, and the
  crowded `pirates-daytona` re-analyses in **46 s on L** with four balanced ids (A2 rows 16,244 → 44,554). The blow-up is the missing
  play-area filter, not the solver. Manual calibration works but is not in the review workflow, `pba reanalyze` cannot take it,
  and nothing tells the person it is needed.
- **F-v2-15 (informational, decide in M3).** Detection throughput on W at 1080p: **7.7–8.9 frames/s** (persons 960 px ≈ 50 %,
  objects 1280 px ≈ 45 %, FP32 forced on the GTX 1650) → 3.4× video duration at 30 fps and 8× at 60 fps for detection alone;
  D10's 3× is not met on this GPU. Until M3 fixes the ball model and its cost: `--stride 2` for 50/60 fps sources. M3 must report
  frames/s per stage and propose how AC-7.4 is met (person detection every 2nd frame, smaller ball input, export) or say what
  hardware it needs — an owner decision (P7).
- Note for M1 backlog: a sheared (impossible) court still locks at 7.6 px reprojection error (QC exploration for
  `test_m2_calibration`); the lock tolerance is generous. Not a gate now; revisit with D-OWN (AC-1.4).
- B-1 (backlog, before D-OWN acceptance): detect that a reused `--calib` no longer matches the video (camera moved).

## Data
`PBA_OWN_DIR` unset; at-spec D-OWN sessions/identity labels still missing. Own1 is **INTERIM**, not AC-2.4 evidence.
Fixed source: `runs/phase0-own1-before/detections.jsonl.gz`, 9,897 frames; never regenerated this round.
SHA256: `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`.
Roster: `qc/fixtures/own/own1_roster.json`, anchors at 457/6214. Round-5 .942/.972 used different detections.

## Builder log - M2b round 2, 2026-11-10
**Hypothesis (F-v2-10/11):** solve all tags together on reused tracklets, preserve the baseline prefix, then apply swap/unknown in
recorded order and rally/score last. Added per-op counts/warnings (F-v2-12) and the exact-1080p guard before downloads (F-v2-13).

- R15b **FAIL -> PASS**; R15 PASS. W replay K=0/1/3: **24.7/45.7/87.6 -> 25.4/35.4/36.2 s**. 108k: **81.5 s W**, 431,950 rows;
  L gates await QC (before: 19.6/33.4/62.5 s; 108k 58.5/56.3 s). Zero-tag solver and thresholds unchanged.
- Own1 fixed SHA256 above: L5 **.653/.780 -> .653/.780**, warnings 0. B2 window **63 -> 0**; tag/unknown permutations:
  **7/7 identical tables**, prefix unchanged; G.4 **15/15** files, `pba qc` PASS. Tag 6983 prints its missing-row warning.
- Full **453 PASS / 159 SKIP**, smoke **56 PASS / 3 SKIP**, under GPU load; Ruff PASS.
  **25 keys / 1,019 identity lines**, within 1,050 cap; keys probe exits 1 for its legacy ~900 warning. QC-owned files unchanged.
- D-PUB: three approved IDs; `PBA_OWN_DIR=C:/Users/MSI/Documents/Pickleball/own`. Exact approved provenance saved.
  All frames processed, CUDA:0, stride 1. Wall times exclude download; women overlaps tests. Media stays untracked.

| Video | Duration / fps / resolution | Calibration | Proposal / review-needed | Analyze wall / video |
|---|---|---|---|---|
| pirates-women | 15:08 / 29.97 / 1920x1080 | unlocked; 2 homography fallbacks | **3/4** (A2 background); **15/15** review | **5,314.4 s / 5.85x FAIL** |
| pirates-orlando-men | 16:14 / 59.94 / 1920x1080 | unlocked; 4 homography fallbacks | **4/4**; **5/5** review | **7,801.1 s / 8.01x FAIL** |
| pirates-daytona | 15:32 / 59.94 / 1920x1080 | unlocked; 4 homography fallbacks | **3/4** (A1 spectator); **5/5** review | **10,071.7 s / 10.81x FAIL** |

- `pba review`: **3/3 exit 0**. Inspected all proposal crops/full frames (219/142/234); counts mean main-court people selected,
  not identity accuracy. All lack pinhole lock and exceed D10 3x; calibration/throughput unchanged.
- Pruned **1,038 files / 658,733,129 bytes**, 217 scratch entries (old replays, probes/pickles, non-final logs); required runs/logs kept.
  Automatic approval review blocked `phase0-baseline` deletion: **282 files / 68,862,400 bytes remain**, model-cache junction intact.
- AC: 2.1-2.3, R15/R15b, G.4 PASS; 2.4 at-spec pending; 2.5 replay/2.6 L runtime await QC. No new questions.
  Evidence: `runs/m2b-r2-*-final.log`; own replay `runs/m2b-own1/round2/replay`; public images/review `$PBA_OWN_DIR/pub/<id>/run/`.

## Questions - owner/QC
1. **Owner decisions 2026-11-10 (DECISIONS D16–D18):** v1 is built and accepted on the downloaded public clips; the app is not
   limited to a 4 m behind-baseline camera; runtime/GPU is not a constraint for v1. Keep all three clips (`pirates-women` = hard
   case, reported not gated); download nothing else for now. The earlier instruction to delete `pirates-women` is withdrawn.
2. D-PUB-GT: QC pre-labels (scoreboard + cuts → rally/score list; sparse identity); the owner signs off contact sheets when QC
   sends them. Club footage is no longer a blocker for v1.

## QC log / backlog
2026-11-10 (later) QC: owner decisions D16–D18 recorded — D-PUB is the v1 referee, low/corner cameras are in scope, runtime is
reported not gated; [OWN] criteria are measured on D-PUB-GT relative to the view's ceiling; AC-7.4 demoted; CAMERA_SETUP
"supported vs recommended"; later modes (club re-tune, wall training) noted in DECISIONS. M2c unchanged in substance.
2026-11-10 QC: **M2b round 2 `0dfe284` ACCEPTED** (table above). L timing gates moved to normalised seconds (container 1.38× slower
today; reference commit 353da93). D-PUB inspected: corner views, automatic calibration failed on 3/3, manual calibration
rescues 2/2 (46 s re-analysis of the crowded clip on L), throughput 7.7–8.9 fps on W. Added: AC-1.6 + `test_m2_calibration.py`
(5 tests, fail on 0dfe284), SPEC §5.3 v2.2, `qc/fixtures/pub/*_points.json`, `speed_factor.py`, keys cap 1,050. Next hand-back =
**M2c** (calibration is a confirmed input). After M2c: M3 on `pirates-orlando-men` + own1 until D-OWN exists.
Prior QC logs and Builder entry are [archived verbatim](archive/CURRENT_m2b_round1_qc_2026-11-09.md).
Backlog: at-spec footage, coach/bystander auto families if warranted, second camera, optional audio, PB Vision comparison.
