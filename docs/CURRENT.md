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
1. **D14 — answered 2026-11-09 (owner, decision delegated to QC):** approved for download at 1080p, internal development only:
   `pirates-women` (ipCL2y3YhXM — highest, most centred camera), `pirates-orlando-men` (sObgiwTUx58 — indoor hall like the club),
   `pirates-daytona` (vTDFmZ6VOJw — outdoor, adjacent courts as a stress case). The other three wait. `approval_reference` =
   "CURRENT.md › Questions 1, 2026-11-09". Licence note per LICENCE.txt: "Standard YouTube licence — internal R&D use at the owner's
   club, not redistributed, delete when at-spec club footage exists". Never commit a frame or clip of them. Download only after
   F-v2-13 is fixed; run `pba analyze` on each on W (GPU) and report the auto-proposal thumbnails + review page for QC.

## QC log / backlog
2026-11-09 QC: **M2b round 1 `74afc05` RETURNED** (F-v2-10…13 above). Reproduced on L: smoke 55 P / 3 S (10:38), own1 L5 .653/.780,
builder unit tests 23/23, full suite 447 P / 159 S (19:30, before R15b was added), scaling 58.5 / 56.3 s; review page tested in Chrome on W (5 clicks, 0:58, roster + tag + downloads +
replay 19.1 s, prefix byte-identical) and headless Chromium on L (swap/unknown/tag/rally/undo/downloads, 0 console errors). Added
QC gate R15b (`test_r15b_correction_order_does_not_matter`, fails on 74afc05), `probe_scaling --corrections K` (AC-2.5 replay cost),
SPEC §5.4 order rule, ACCEPTANCE R15b + AC-2.5 timing method + line cap 1,050, D-PUB approval (3 ids, 1080p). Next hand-back = M2b
round 2: one-pass tags (F-v2-10/11), per-op report (F-v2-12), fetch_pub 1080p + download/analyse the 3 approved videos, runs/ cleanup.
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
