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

## Open QC findings - M2c round 2 (QC verdict pending)
QC's complete round-1 verdict, measurements and panel-0 notes are [preserved verbatim](archive/CURRENT_m2c_round1_qc_2026-11-11.md).
- **F-v2-16 / part A / AC-1.7:** cropped manual cameras must explain the clicks; refuse a bad fit before rewriting tables.
- **F-v2-18 / part B / R16 + AC-2.4 on D-PUB:** separate the proposal band from rows of an assigned id; retain players waiting behind a baseline or chasing wide balls.
- **Panel 0:** controls beside the magnifier at 1536 x 680; distinct elevated markers; actual solved-camera residuals.
- Carry-over: F-v2-15 throughput (M3), B-1 reused calibration vs moved camera, generous automatic lock tolerance on a sheared court.
- D-PUB cuts/inserts and emoji/promo/outro hazards are recorded in `qc/fixtures/pub/*_timeline.json` for M3/M4. No new mechanism is ordered here.

## Data
`PBA_OWN_DIR` unset; at-spec D-OWN sessions/identity labels still missing. Own1 is **INTERIM**, not AC-2.4 evidence.
Fixed source: `runs/phase0-own1-before/detections.jsonl.gz`, 9,897 frames; never regenerated this round.
SHA256: `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`.
Roster: `qc/fixtures/own/own1_roster.json`, anchors at 457/6214. Round-5 .942/.972 used different detections.

## Builder log - M2c round 2, 2026-11-11
QC's two-part exception: A committed as `c81785c`; B has separate identity/config changes.
**A hypothesis:** a manual camera must explain the clicks. Supported crop refinement; > 6 px mean refuses both CLI paths before writes; compact panel controls and separate preview/solved diagnostics.

| Part A | Before -> after |
|---|---|
| AC-1.7 | 2 FAIL / 3 PASS -> 5 PASS; focused calibration 52 PASS |
| Cropped 7-point residual; near/far error | 12.35 -> .79 px; .85/3.20 -> .034/.098 m |
| Orlando mean/max px | 2.01/5.71 -> 2.01/5.71; manual |
| Daytona mean/max px | 3.42/14.40 -> 3.42/14.40; manual |
| Women mean/max px | 23.42/71.00 -> 3.25/11.42; manual |

**B hypothesis:** rows follow identity. Proposal band unchanged; rows use 2.1/3.0 m margins, positional uncertainty lowers confidence.

| Part B | Before -> after |
|---|---|
| R16 | FAIL (0% behind-baseline rows) -> PASS |
| Orlando / Daytona identity correct-wrong-missing | 128-1-1 / 51-0-4 -> 129-1-0 / 55-0-0 |
| All four ids / at least three | .594/.937 -> .852/.988; .690/.947 -> .904/.995 |
| Own1 L5 | .653/.780 -> .705/.812 |
| W 108k | paired 85.3 -> 84.8 s; earlier baseline 81.9 s; 431,950 rows unchanged |
| Keys / identity lines | 25/1,019 -> 25/1,023 |

Public/own1 QC PASS, invariants 0; G.4 16/16 byte-identical. Women: unchanged 4/4 court-player proposal, 15 review-needed.
Full suite **475 PASS / 159 SKIP**; smoke **57 PASS / 3 SKIP** (auto/roster, R15/R15b/R16). Ruff PASS, JS 7/7. AC-1.7 numerics, AC-2.1a/b, AC-2.2/2.3, D-PUB AC-2.4 measurements and G.4 PASS. No QC-owned paths edited, public inference/downloads, or media committed.
[Principal points, per-point residuals, per-id gap seconds, hashes and logs](M2C_ROUND2_EVIDENCE.md).
Browser layout/interaction **not verified by builder**; numerical diagram/magnifier checks PASS. QC verifies normalized L timing and owner label sign-off remains pending.

## Questions - owner/QC
1. Owner decisions D16–D18 stand: v1 is accepted on the three public clips; low/corner cameras are in scope; runtime is reported.
2. D-PUB-GT sign-off: QC will send the owner contact sheets of the identity labels when the round-2 build is measured.
3. After round 2: **M3 (ball)**. QC prepares, before the M3 prompt: a review of the M3 sim gates for roster mode, ball-centre labels
   on `pirates-orlando-men`, and the M3 hazards from the timeline fixtures (emoji, promo cards, advertisement, outro).

## QC log / backlog
Round-1 QC/Builder logs [archived verbatim](archive/CURRENT_m2c_round1_qc_2026-11-11.md); the milestone verdicts and owner questions above are unchanged.
Backlog: at-spec footage, coach/bystander auto families if warranted, second camera, optional audio, PB Vision comparison.
