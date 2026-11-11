# CURRENT — project state

Updated: 2026-11-12 (QC: M3 round 1 ACCEPTED; **round 2 = the track sees the whole flight, AC-3.0c**). Branch `v2`. Owner: Anh Sơn. Builder: Codex. QC: Claude.
Authority: DECISIONS → SPEC → ACCEPTANCE/API_CONTRACT; plan: `prompts/BUILD_BRIEF.md`.

## Milestones (QC keeps this table; builder edits the Builder log only)
| Milestone | State | Gate status |
|---|---|---|
| M0 Foundation | PASS (2026-11-07) | AC-0.1–0.7 |
| M1 Calibration | PASS (2026-11-07) | AC-1.4 to re-run on at-spec footage |
| M2 Players v2 — Phase 0, M2a, M2b, M2c | ACCEPTED (`fa9eb32`, `583bd25`, `0dfe284`, `4005df1`, `c81785c`/`3c85327`) | AC-1.6, 1.7, 2.1a/b, 2.2, 2.3, 2.5, 2.6, R15, R15b, R16 |
| **M2 on D-PUB (v1 referee)** | **builder side complete**; closes on the owner's sign-off of QC's identity labels | AC-2.4 D-PUB: identity 129/130, 55/55; all four ids 0.852 / 0.904; ≥ 3 ids 0.988 / 0.995; invariants 0 |
| M3 Ball — round 1: the 2-D track is the match ball | **`1b70f6c` ACCEPTED (QC 2026-11-12)** | AC-3.0a: 8/8 sim tests; D-PUB on the sample frozen at hand-back 0.992 / 0.000 and 0.750 / 0.228; players tables byte-identical |
| **M3 round 2: the track sees the whole flight** | **current** | AC-3.0c: 2 sim tests fail on `1b70f6c` (long session 0.79–0.85; faint detections 0.58); D-PUB not-second_ball windows 0.908 / 0.913 (need ≥ 0.92 / 0.93) |
| M3 round 3 (bounces, hits, hitter, whose ball) → round 4 (3-D fit) → M4 (+clips) → M5 → M6 → M7 | not started (ScoreEngine 82/82 merged) | — |

`qc/CURRENT_MILESTONE` = 3. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m3_round1_2026-11-12.md` = the builder's round-1 log, verbatim; evidence `M3_ROUND1_EVIDENCE.md`).

## QC verdict / open findings
M3 round 1 is ACCEPTED. [Complete QC verdict and round-2 findings, verbatim](archive/CURRENT_m3_round2_open_2026-11-12.md).
- F-v2-23: session-length correction A measured below.
- F-v2-22: near-camera 55–80 px balls; 130 px QC graphic limit. Part B follows A.
- F-v2-24: faint candidates at storage floor .03, with confident-only identity/QC counts. Part C follows B.
- Deferred: F-v2-21 whose ball (round 3), interpolation across hits (round 3), F-v2-19 inserts (M4); F-v2-15 throughput, B-1.
- QC's own1 probe now uses frozen activity; L4 .638/.749, L5 .705/.812. Round-1 AC-2.6 on L: 56.7 normalized seconds.

## Data
`PBA_OWN_DIR` unset; at-spec D-OWN sessions/identity labels still missing. Own1 is **INTERIM**, not AC-2.4 evidence.
Fixed source: `runs/phase0-own1-before/detections.jsonl.gz`, 9,897 frames; never regenerated this round.
SHA256: `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`.
Roster: `qc/fixtures/own/own1_roster.json`, anchors at 457/6214. Round-5 .942/.972 used different detections.

## Builder log — M3 round 2, 2026-11-12 (in progress)
QC explicitly authorized three parts/commits: A/B correct round 1; C tests whether faint detections support a whole flight without creating one from noise.

| Part | Before -> after | Validation |
|---|---|---|
| A: session-relative persistence | Nine-game recall range .786–.847 -> .972–.987; 68,562 -> 81,761 rows; max wrong .00875 -> .00710; stray .00037 -> .00030 | 9 acceptance PASS / 1 expected xfail (faint deferred to C); 33 units PASS |
| A: public clips | Orlando .908/.012, Daytona non-second-ball .913/.033 unchanged; static .000/.001; oversized rows 0 | Completeness still awaits B/C |
| A: public streams repeated x4 | Row retention .948/.931 -> 1.000/1.000 | All four copies preserve standalone row counts |
| B: near lens | Orlando correct/wrong .908/.012 -> .916/.009; Daytona .913/.033 unchanged; rows +521/+0 | Graphic acceptance PASS; 9 ball units PASS; oversized rows 0 |
| C: faint evidence | Baseline recall .58435, wrong .01543, stray .00530 (FAIL) | Separate final commit |

A requires at least .006 of session time and 5 s of evidence before rejecting a persistent place. It replaces unused future 3-D `radius_m` with `static_fraction`: 14 ball keys / 141 lines. No identity change or inference in A. The 15-minute/75-minute repeat unit preserves every flight row. [Per-game numbers, full public outputs, hashes and runtimes](M3_ROUND2_EVIDENCE.md). Original detection/player files are backed up; own1 is fixed. Final C will record full suite, smoke, replays, four player hashes and G.4. Fresh held-out windows remain QC's work (QC_PROTOCOL §3a).

## Questions - owner/QC
1. Owner decisions D16–D18 stand: v1 is accepted on the three public clips; low/corner cameras are in scope; runtime is reported.
2. **Owner, ~10 minutes:** sign off QC's identity labels on the seven contact sheets sent on 2026-11-11 (`ky-duyet-danh-tinh-*.jpg`).
   With that M2 closes on D-PUB.
3. QC's own work before the round-3 verdict: hit / bounce labels for ≥ 30 rallies of `pirates-orlando-men` (AC-3.5); fresh
   held-out ball windows at every verdict (QC_PROTOCOL §3a) until ≥ 2 000 centres.

## QC log / backlog
Original QC log is preserved in the linked archive. M4 deletes frozen identity activity; at-spec footage and later modes remain backlog.
