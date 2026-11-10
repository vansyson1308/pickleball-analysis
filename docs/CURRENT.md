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

## Builder log - M2c, 2026-11-11
**Hypothesis:** calibration is a confirmed input. Failure skips identity, preserves detections, exits 3/fails QC.
Manual replay persists the camera; offline panel 0 adds source-size guided clicks, preview and points export.

- AC-1.6 **5 FAIL -> 5 PASS**; full **465 P/159 S**, smoke **56 P/3 S** (R15/R15b PASS), Ruff/JS PASS.
- Keys **25**, identity **1,019/1,050**, unchanged.
- W 108k warmed pair **79.4 -> 77.0 s**, 431,950 rows. [Timing/residual details](M2C_EVIDENCE.md).
- Own1 L5 **.653/.780 unchanged**, **manual**, QC PASS, G.4 **16/16 byte-identical**.
- D-BCAST **locked** (0-10 s, 6 acceptable samples); **unlocked** (0-2 s, 2 samples).

| D-PUB | Status | Mean / max residual px | Analyze seconds before -> after | Proposal / review-needed |
|---|---|---|---|---|
| pirates-orlando-men | manual | 2.01 / 5.71 | 58.3 -> 42.2 | **4/4 -> 4/4** court players; **5** review |
| pirates-daytona | manual | 3.42 / 14.40 | 2,671.0 -> 37.1 | **3/4 -> 4/4** court players; **5** review |
| pirates-women | failed, exit 3 | no acceptable fit | 2,040.2 -> 2.6 | no proposal or court rows; waits for QC points |

Manual runs QC PASS; women FAIL. No public inference/downloads/deletions; streams unchanged.
Panel numerical checks PASS; own1 overlay inspected: `runs/m2c/own1-calibration-overlay.png` (not a browser screenshot).
Browser interaction **not verified by builder**. Pending: AC-2.5 panel 0 QC interaction, AC-2.4 D-PUB-GT, AC-2.6 normalized L timing.
Logs: `runs/m2c-*-final.log`.

## Questions - owner/QC
1. **Owner decisions 2026-11-10 (DECISIONS D16–D18):** v1 is built and accepted on the downloaded public clips; the app is not
   limited to a 4 m behind-baseline camera; runtime/GPU is not a constraint for v1. Keep all three clips (`pirates-women` = hard
   case, reported not gated); download nothing else for now. The earlier instruction to delete `pirates-women` is withdrawn.
2. D-PUB-GT: QC pre-labels (scoreboard + cuts → rally/score list; sparse identity); the owner signs off contact sheets when QC
   sends them. Club footage is no longer a blocker for v1.

## QC log / backlog
Earlier QC/Builder logs [archived verbatim](archive/CURRENT_m2b_round2_qc_2026-11-10.md).
Backlog: at-spec footage, coach/bystander auto families if warranted, second camera, optional audio, PB Vision comparison.
