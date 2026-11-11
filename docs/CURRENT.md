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

## Builder log - M3 round 2, 2026-11-12
QC authorized three parts/commits. A/B correct round 1; C tests whether faint observations complete a confidently supported flight without creating one from noise.

| Part | Before -> after | Gate |
|---|---|---|
| A: session-relative persistence | Nine-game recall .786-.847 -> .972-.987; max wrong .00875 -> .00710; stray .00037 -> .00030 | Long-session/static PASS; public x4 row retention .948/.931 -> 1/1 |
| B: near lens | Orlando correct/wrong .908/.012 -> .916/.009 (+521 rows); Daytona .913/.033 unchanged | Graphic PASS; oversized det rows 0 |
| C: faint motion support | Sim recall/wrong/stray .58435/.01543/.00530 -> .96168/.02555/.00428 | New AC-3.0c gates: 2 FAIL -> 2 PASS |
| C: D-PUB, excluding second-ball windows | Orlando .916/.009 -> .942/.006; Daytona .913/.033 -> .959/.021 | AC-3.0a/c PASS; static .000/.001; oversized 0 |

| Clip | Stored boxes/frame before -> C | Rallies before/A/B/C | Ball-only GPU s | Ball-stage W s (C) |
|---|---|---|---|---|
| Orlando | 1.104 -> 1.677 | 44/44/45/39 | 5479.1 | 2.958 |
| Daytona | 1.184 -> 2.223 | 25/25/25/20 | 5134.2 | 4.405 |
| Women | .620 -> 1.223 | 45/45/45/41 | 2138.7 | 1.693 |

Storage floor is `objects.ball_store_conf=.03`; confident activity/QC stays .25. All 147,521 confident boxes match (centre/edge shift 0 px); exact non-ball bytes and canonical hashes are unchanged on all three streams. Own1 detections were not regenerated. All four player hashes match baseline; 14 table files/run are identical on repeat (G.4); all four `pba qc` checks PASS.

Controls unchanged: own1 L5 .705/.812 (zero warnings); public identity 129/130 and 55/55; all-four coverage .852/.904, at-least-three .988/.995. Accepted round-1 suite: 491 PASS/167 skipped/1 xfail; final suite: 507 PASS/167 skipped/1 expected xfail (3767.99 s); smoke 57 PASS/3 existing skips (included in full suite), R15/R15b PASS. Dedicated M3: 10 PASS/1 expected xfail (eight AC-3.0a plus two AC-3.0c); ruff/format PASS; ball 14 keys/148 lines, identity 25/1023.

[Full per-part probes, hashes, per-game scores and W timing comparisons](M3_ROUND2_EVIDENCE.md). Runtime is reported; rallies were not tuned. Fresh QC-held-out windows and women's ball accuracy: **not verified by builder**. Daytona AC-3.0b remains the expected round-3 failure. No builder edits to QC-owned files; round 3 not started.

## Questions - owner/QC
1. Owner decisions D16–D18 stand: v1 is accepted on the three public clips; low/corner cameras are in scope; runtime is reported.
2. **Resolved:** owner signed off the D-PUB identity labels on 2026-11-12 (QC `21c1c06`, ACCEPTANCE AC-2.4). M2 is closed for v1; expanding labels to >= 200 player-frames/clip remains QC/M4 work.
3. QC's own work before the round-3 verdict: hit / bounce labels for ≥ 30 rallies of `pirates-orlando-men` (AC-3.5); fresh
   held-out ball windows at every verdict (QC_PROTOCOL §3a) until ≥ 2 000 centres.

## QC log / backlog
Original QC log is preserved in the linked archive. M4 deletes frozen identity activity; at-spec footage and later modes remain backlog.
