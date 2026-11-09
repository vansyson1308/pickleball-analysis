# CURRENT — project state

Updated: 2026-11-09 (QC, M2b round 1). Branch `v2`. Owner: Anh Sơn. Builder: Codex. QC: Claude.
Authority: DECISIONS → SPEC → ACCEPTANCE/API_CONTRACT; plan: `prompts/BUILD_BRIEF.md`.

## Milestones (QC keeps this table; builder edits the Builder log only)
| Milestone | State | Gate status |
|---|---|---|
| M0 Foundation | PASS (2026-11-07) | AC-0.1–0.7 |
| M1 Calibration | PASS (2026-11-07) | AC-1.4 to re-run on at-spec footage |
| M2 Players v2 — Phase 0 | ACCEPTED (2026-11-09, `fa9eb32`) | — |
| M2 Players v2 — M2a identity | **round 2 `583bd25` ACCEPTED on sim/D-REG (QC 2026-11-09)** | 2.1a/2.1b/2.2/2.3 PASS; 2.6 budget PASS, 2.6 runtime 67.6 s → fixed in M2b (58.5 s); interim own1 target met; 2.4 [OWN] pending |
| M2 Players v2 — **M2b review/reanalyze/label (+ D14 side task)** | **round 1 `74afc05` RETURNED (QC 2026-11-09)** — see findings | AC-2.5 **partial** (page + roster + swap/unknown/tag + downloads PASS in Chrome on W and headless Chromium on L; R15 PASS; **R15b FAIL**; replay with 3 tags **62.5 s > 60 s on L FAIL**); AC-2.6 runtime **58.5 / 56.3 s PASS** (thin), keys 25 PASS, lines 1,011 accepted with rationale (cap 1,050); D14 list delivered, 3 ids approved |
| M3 → M4 (+clips) → M5 → M6 → M7 | not started (ScoreEngine 82/82 merged) | — |

`qc/CURRENT_MILESTONE` = 2. Earlier state/log: [`archive/CURRENT_phase0_qc_2026-11-09.md`](archive/CURRENT_phase0_qc_2026-11-09.md).

## Open QC findings (builder: fix these first) — M2b round 1 `74afc05` RETURNED
QC reproduced on L: smoke **55 P / 3 S** (10:38); own1 ledger L5 **0.653 / 0.780** (= builder); builder's new unit tests 23/23, JS 2/2;
`probe_scaling 108000`: **58.5 s, 56.3 s** (AC-2.6 PASS, margin < 4 s — do not spend it); review page driven end-to-end in Chrome on the
owner's PC (`runs/m2b-own1`, auto proposal frame 348 named the 4 players correctly) and by headless Chromium on L: 0 console errors,
roster.json / corrections.json downloads valid, `pba reanalyze` replays them (W 19.1 s, L 7.5 s for own1), swap/unknown rows
byte-identical outside their windows, tag changes nothing before its frame. **Manual actions on own1: 5 clicks, 0:58** (confirm roster,
identity tab, select box, tag A1, save) — within the AC-2.5 target. Closed: F-v2-8 (runtime), F-v2-7 (rationale accepted, cap 1,050).
- **F-v2-10 (blocking, R15b).** Corrections are applied in list order and a `tag` re-runs the whole identity stage and splices rows from
  its frame — so a tag recorded *after* a swap/unknown in the same window erases them. Reproduced on own1 (`[unknown B2, tag A1]` →
  B2 keeps 63 rows in the window; `[tag, unknown]` → 0) and on D-SYN (`test_r15b_correction_order_does_not_matter`, QC-owned, now
  FAILS). Contract: SPEC §5.4 "Order [v2.1]" — tags first as anchors in **one** identity pass, then swap/unknown in list order, then
  rally/score.
- **F-v2-11 (blocking, AC-2.5 runtime).** Each tag costs a full identity pass: 20-minute stream on L (`probe_scaling 36000
  --corrections K`): K=0 **19.6 s**, K=1 **33.4 s**, K=3 **62.5 s** (> 60 s). The one-pass fix of F-v2-10 is also the fix here —
  one hypothesis, both gates. Report K=0/1/3 on W and L.
- **F-v2-12 (minor, AC-2.5 feedback).** A tag that matches but produces no new rows (own1 frame 6983: A1's foot is behind the baseline,
  rows start at 7007 under the play-area rule) is silent. `pba reanalyze` must print per op: rows added / removed / relabelled; a tag
  with no matched detection or no row change → `tracking.warnings` + printed line.
- **F-v2-13 (must fix before any download).** `scripts/fetch_pub.py` selects `height>=1080` → it would fetch 2160p. Use exactly 1080p
  (`bestvideo[height<=1080][height>=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]`), fail if nothing ≥ 1080p exists.
- **Housekeeping.** `runs/` on the owner's PC holds ~230 scratch files (0.7 GB) from rounds 1–17 and M2a/M2b. Keep
  `runs/phase0-own1-before/`, `runs/m2b-own1/`, `runs/qc-*/` and the `*-final.log` files; delete the rest (the owner's disk is filling).
- F-v2-9 (M2b scope, informational) stays: auto mode uses the greedy proposal; on own1 the proposal named all four correctly.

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
1. **D14 — answered 2026-11-09 (owner, decision delegated to QC):** approved for download at 1080p, internal development only:
   `pirates-women` (ipCL2y3YhXM — highest, most centred camera), `pirates-orlando-men` (sObgiwTUx58 — indoor hall like the club),
   `pirates-daytona` (vTDFmZ6VOJw — outdoor, adjacent courts as a stress case). The other three wait. `approval_reference` =
   "CURRENT.md › Questions 1, 2026-11-09". Licence note per LICENCE.txt: "Standard YouTube licence — internal R&D use at the owner's
   club, not redistributed, delete when at-spec club footage exists". Never commit a frame or clip of them. Download only after
   F-v2-13 is fixed; run `pba analyze` on each on W (GPU) and report the auto-proposal thumbnails + review page for QC.

## QC log / backlog
Prior QC logs and Builder entry are [archived verbatim](archive/CURRENT_m2b_round1_qc_2026-11-09.md).
Backlog: at-spec footage, coach/bystander auto families if warranted, second camera, optional audio, PB Vision comparison.
