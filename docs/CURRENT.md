# CURRENT — project state

Updated: 2026-11-11 (QC: M2c round 1 — AC-1.6 accepted; round 2 opened for AC-1.7 and R16). Branch `v2`. Owner: Anh Sơn. Builder: Codex. QC: Claude.
Authority: DECISIONS → SPEC → ACCEPTANCE/API_CONTRACT; plan: `prompts/BUILD_BRIEF.md`.

## Milestones (QC keeps this table; builder edits the Builder log only)
| Milestone | State | Gate status |
|---|---|---|
| M0 Foundation | PASS (2026-11-07) | AC-0.1–0.7 |
| M1 Calibration | PASS (2026-11-07) | AC-1.4 to re-run on at-spec footage |
| M2 Players v2 — Phase 0 | ACCEPTED (2026-11-09, `fa9eb32`) | — |
| M2 Players v2 — M2a identity | **round 2 `583bd25` ACCEPTED on sim/D-REG (QC 2026-11-09)** | 2.1a/2.1b/2.2/2.3 PASS; 2.6 budget PASS, 2.6 runtime 67.6 s → fixed in M2b (58.5 s); interim own1 target met; 2.4 [OWN] pending |
| M2 Players v2 — M2b review/reanalyze/label | **round 2 `0dfe284` ACCEPTED (QC 2026-11-10)** | AC-2.5 PASS on sim + own1 (page, roster, swap/unknown/tag, downloads, replay; R15, R15b; replay K=3 **26.0 normalised s**); AC-2.6 **57.7 normalised s** PASS, keys 25, lines 1,019 ≤ 1,050; `pba label` not yet used by QC (first use on D-OWN); **AC-2.4 [OWN] still open → M2 stays open** |
| M2 Players v2 — M2c calibration in the loop | **round 1 `4005df1`: AC-1.6 ACCEPTED (QC 2026-11-11)**; panel 0 works in Chrome | 5/5 gate tests, full suite 465 P / 159 S on L, AC-2.6 57.1 normalised s, own1 .653/.780, QC-owned paths untouched |
| M2 Players v2 — **M2c round 2 (two parts)** | **current** | **A** AC-1.7 manual camera explains the clicks (2 tests fail on `4005df1`) · **B** rows follow the identity: R16 + AC-2.4 on D-PUB (coverage 0.599 / 0.740 → ≥ 0.82 / 0.90) |
| M3 → M4 (+clips) → M5 → M6 → M7 | not started (ScoreEngine 82/82 merged) | — |

`qc/CURRENT_MILESTONE` = 2. Earlier state/log: [`archive/CURRENT_phase0_qc_2026-11-09.md`](archive/CURRENT_phase0_qc_2026-11-09.md).

## Open QC findings (builder: fix these first) — M2c round 1 `4005df1`: AC-1.6 ACCEPTED; round 2 = parts A and B
**Reproduced on L (2026-11-11).** Ruff PASS; full suite **465 P / 159 S** (23:23); the 5 AC-1.6 tests PASS; `speed_factor.py`:
HEAD 64.7 / 64.3 s → **57.1 normalised s** (AC-2.6 PASS); keys 25, lines 1,019; own1 L5 **.653 / .780**; QC-owned paths untouched.
**Panel 0 in Chrome on the owner's PC** (women's clip, the hard case): 7 points placed through canvas → magnifier, court-line
preview drawn from 4 points on, `points.json` downloaded, 17 actions, no console error; on `pirates-orlando-men` the lines of the
camera in use are drawn over the frame and follow the court. Failed run → exit 3, `pba qc` FAIL, 2.6 s instead of 2,040 s.

**What the public clips are** (QC survey, `qc/fixtures/pub/<id>_timeline.json`): one fixed corner camera each, 15–16 minutes of
almost continuous play; one 4–4.5 s full-frame advertisement preceded by a flying ball emoji; intro captions (0–18 s) and promo
cards burned over live play; 1–2 jump cuts in dead time; an outro with a presenter composited over the court; a burned-in
scoreboard; `pirates-daytona` changes ends at 6. **Cuts and inserts do not break identity**: ids are correct in the first frame
after every jump cut and advertisement in which the players are back in view. They are hazards for the ball / rally stages
(the emoji is "a ball" up to 240 px wide; ball detections in 3–25 % of advertisement frames, 99 % in one outro) and are therefore
written down as fixtures that M3 / M4 must respect — no separate mechanism is ordered now (P5: no mechanism without a number).

**Identity on real video (first measurement, QC's reference calibration, roster = confirmed proposal).** 57 frames checked by eye
on contact sheets → `qc/fixtures/pub/<id>_identity_gt.json`; `qc/probes/m2/pub_identity.py`: `pirates-orlando-men` **129 / 130**
(the one error: dead time at 101.5 s, a near-team player walking on the far side takes B2's id while B2 is hidden behind him),
`pirates-daytona` **55 / 55** — including the unannounced end change at 6 and a dozen spectators who never get an id.

- **F-v2-16 (blocking, part A, AC-1.7).** All three clips are cropped: the principal point is ≈ 200 px off-centre. With 7 clean
  clicks (ground homography ≤ 1.5 px) `calibrate_from_points` keeps the principal point at the centre and returns a camera with
  **23.8 px mean / 71 px max** residual plus "re-click outer_br"; `pba reanalyze --points` accepts it (women's clip, exit 0, status
  manual). Synthetic twin: 12.4 px, **0.85 m near / 3.2 m far** position error; a free-principal-point pinhole on the same clicks:
  0.8 px, 0.04 / 0.12 m. The page's preview showed 2.0 px (ground homography) for the same points. Contract: SPEC §5.3 "[v2.3]
  A manual camera must explain the clicks". Gates: `test_ac_1_7_*` (2 of 5 fail). The women's run on W was restored to `failed`.
- **F-v2-18 (blocking, part B, R16 + AC-2.4 on D-PUB) — a defect of the spec, found by real footage.** Rows were emitted only inside
  the 1.2 m / 0.15 m band (SPEC §5.4, written for the automatic proposal). Real players wait 1–2 m behind the baseline and chase
  wide balls: each id loses 154–218 s of 955 s; all four ids are present in only **0.599** (`orlando`) / **0.740** (`daytona`) of
  the frames in which the detector offers four people in the tracking area. QC experiment (config only: `play_side_m` 2.1,
  `play_back_m` 3.0, roster mode): **0.846 / 0.919**, ≥ 3 ids 0.988 / 0.995, identity labels unchanged, invariants 0, own1 L5
  .653/.780 → **.705/.812**; all roster-mode gates stay green, 10 **auto-mode** gates fail — the same two keys also decide who
  is a player in the automatic proposal. The rule is now split (SPEC §5.4 "Rows [v2.3]"): the band belongs to the proposal, the
  rows follow the assigned tracklets in the tracking area. Gates: `test_r16_…` (fails on `4005df1`: 0 % of frames 2 m behind the
  baseline), `pub_coverage.py` ≥ 0.82 / 0.90, `pub_identity.py` ≥ 0.99, invariants 0, all 56 smoke tests green.
- **Panel 0, minor (part A):** on a 1536 × 680 viewport the controls (next point, skip, undo, save) scroll away while the canvas
  is in view; the plan-view diagram stacks off-ground points on their ground twins (clicking "Đỉnh cột trái" selected
  "Chân cột trái"); the page should say that the camera is solved at re-analysis and show that result when it exists.
- Informational: in automatic mode the names A1/A2 swapped between two runs that differed only in the row area (the proposal chose
  another reference frame). Names are stable only with a roster — QC measures D-PUB in roster mode (`<id>_roster.json`).
- F-v2-15 (throughput, decide in M3), B-1 (reused calibration vs moved camera), the 7.6 px lock on a sheared court: unchanged.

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
1. Owner decisions D16–D18 stand: v1 is accepted on the three public clips; low/corner cameras are in scope; runtime is reported.
2. D-PUB-GT sign-off: QC will send the owner contact sheets of the identity labels when the round-2 build is measured.
3. After round 2: **M3 (ball)**. QC prepares, before the M3 prompt: a review of the M3 sim gates for roster mode, ball-centre labels
   on `pirates-orlando-men`, and the M3 hazards from the timeline fixtures (emoji, promo cards, advertisement, outro).

## QC log / backlog
2026-11-11 QC: **M2c round 1 `4005df1`: AC-1.6 ACCEPTED**, panel 0 exercised in Chrome on W; round 2 opened with two independent
parts (A: AC-1.7 / F-v2-16, calibration code; B: R16 + AC-2.4 on D-PUB / F-v2-18, row emission) — two hypotheses in one
hand-back by QC's explicit exception to P3: disjoint code, disjoint gates, separate commits and before/after tables.
Added: `test_ac_1_7_*`, `test_r16_…`, `qc/fixtures/pub/` (points ×3, timeline ×3, roster ×2, identity labels ×2),
`qc/probes/m2/pub_identity.py`, `pub_coverage.py`; SPEC §5.3/§5.4 v2.3; ACCEPTANCE AC-1.7, AC-2.4 on D-PUB.
Earlier QC/Builder logs [archived verbatim](archive/CURRENT_m2b_round2_qc_2026-11-10.md).
Backlog: at-spec footage, coach/bystander auto families if warranted, second camera, optional audio, PB Vision comparison.
