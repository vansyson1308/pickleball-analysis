# CURRENT — project state

Updated: 2026-11-11 (QC: M2c round 2 ACCEPTED; **M3 opened, round 1 = the 2-D track is the match ball**). Branch `v2`. Owner: Anh Sơn. Builder: Codex. QC: Claude.
Authority: DECISIONS → SPEC → ACCEPTANCE/API_CONTRACT; plan: `prompts/BUILD_BRIEF.md`.

## Milestones (QC keeps this table; builder edits the Builder log only)
| Milestone | State | Gate status |
|---|---|---|
| M0 Foundation | PASS (2026-11-07) | AC-0.1–0.7 |
| M1 Calibration | PASS (2026-11-07) | AC-1.4 to re-run on at-spec footage |
| M2 Players v2 — Phase 0, M2a, M2b | ACCEPTED (`fa9eb32`, `583bd25`, `0dfe284`) | AC-2.1a/b, 2.2, 2.3, 2.5, 2.6, R15, R15b |
| M2 Players v2 — M2c calibration in the loop | **round 1 `4005df1` + round 2 `c81785c`/`3c85327` ACCEPTED (QC 2026-11-11)** | AC-1.6 5/5, AC-1.7 5/5, R16; full suite 475 P / 159 S on L; AC-2.6 **56.6 normalised s**; replay K=3 25.7 normalised s; keys 25, lines 1,023; own1 .705/.812 |
| **M2 on D-PUB (v1 referee)** | **builder side complete**; closes on the owner's sign-off of QC's identity labels | AC-2.4 D-PUB: identity 129/130, 55/55; all four ids 0.852 / 0.904 (≥ 0.82 / 0.90); ≥ 3 ids 0.988 / 0.995; invariants 0 |
| **M3 Ball — round 1: the 2-D track is the match ball** | **current** | AC-3.0a: 8 sim tests fail on `3c85327`; D-PUB correct 0.458 / 0.316, wrong place 0.542 / 0.669 |
| M3 round 2 (bounces, hits, hitter, whose ball) → round 3 (3-D fit) → M4 (+clips) → M5 → M6 → M7 | not started (ScoreEngine 82/82 merged) | — |

`qc/CURRENT_MILESTONE` = 3. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m2c_round2_2026-11-11.md` = the builder's round-2 log, verbatim).

## QC verdict / open findings
M2c round 2 is ACCEPTED; the complete QC verdict and original M3 findings are [archived verbatim](archive/CURRENT_m3_open_2026-11-11.md).
- F-v2-20: round-1 ball selection measured below; QC verdict pending.
- F-v2-21: another court's moving ball remains for M3 round 2 (expected xfail / Daytona AC-3.0b FAIL).
- F-v2-19: insert/outro rows are reported, gated with rallies in M4; no insert logic added.
- Carry-over: F-v2-15 throughput, B-1 reused calibration/camera motion, automatic lock tolerance. Detector offers the labelled ball in .941/.721; no inference changes.

## Data
`PBA_OWN_DIR` unset; at-spec D-OWN sessions/identity labels still missing. Own1 is **INTERIM**, not AC-2.4 evidence.
Fixed source: `runs/phase0-own1-before/detections.jsonl.gz`, 9,897 frames; never regenerated this round.
SHA256: `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`.
Roster: `qc/fixtures/own/own1_roster.json`, anchors at 457/6214. Round-5 .942/.972 used different detections.

## Builder log - M3 round 1, 2026-11-12
**Hypothesis:** the 2-D track is the match ball. Persistent places, oversized boxes and unsupported fragments are rejected; competing motion paths are selected using whole-clip support. Coordinates and gates use time/image-diagonal units; no event/3-D/ownership logic.

| Ball gates / measurements | Before -> after |
|---|---|
| AC-3.0a D-SYN | 8 FAIL / 1 xfail -> 8 PASS / 1 expected xfail |
| Orlando correct / wrong / missing | .458/.542/.000 -> .987/.004/.008; PASS |
| Daytona correct / wrong / missing | .316/.669/.015 -> .750/.228/.022; PASS |
| Static / oversized det rows | .542/170 -> .000/0; Daytona .224/0 -> .001/0 |
| Row share / rally count | Orlando .848/5 -> .560/44; Daytona .797/5 -> .662/25 |
| Ball-stage seconds (after under concurrent validation load) | 1.547 -> 4.593; 1.537 -> 6.483 |

Owner/QC authorized a zero-diff separation: frozen `3c85327` M0 activity feeds only identity/proposal/tags, outside `track/`, no new settings, delete in M4. Before = after player SHA256: own1 `71b13a7c60294bb330bd7038b3cd6b5b6394668f24bee0178b6010f2a2542f6a`; Orlando `458ae1e7fbf0419f2fc1b4d73e81e25e951c94862d90378c59e7315af875314b`; Daytona `f764a1ce5f65dda2485f5ea27967e5f7d4f4a05db98287046646a83d043c2a9b`; women `04a318c522b816a3b8d82d9690a051cfb95c01ddb92e6bc3c230a2cca624c12a`.

| Kept green | Before -> after |
|---|---|
| Own1 L5 | .705/.812 -> .705/.812 |
| Public identity / coverage | 129/130, 55/55; .852/.904 unchanged; >=3 .988/.995; invariants 0 |
| W 108k | initial 89.9 s; paired reference/current 78.1/98.4 s; reverse order 97.2/94.8 s; 431,950 rows throughout |
| Budgets | ball 14 keys / 141 lines; identity unchanged 25 / 1,023; both OK |
| Full suite / smoke | 475 P / 159 S -> 491 P / 167 S / 1 expected xfail; smoke 57 P / 3 S unchanged (R15/R15b included) |

Ruff PASS; focused units 40 PASS. G.4 PASS: ball CSV/Parquet bytes repeat on both public streams; unique-frame and NaN-world-coordinate checks PASS. Four CLI replays preserve player hashes; four `pba qc` checks and review-data consistency PASS. W wall-time no-slowdown is inconclusive: profiled identity 71.101/71.137 s, added ball/activity cost 0.126 s; L remains QC's measurement. [Full tables, profiles, hashes and gaps](M3_ROUND1_EVIDENCE.md). No QC-owned paths changed, public inference/downloads, or media committed. Browser interaction not verified by builder this round.

## Questions - owner/QC
1. Owner decisions D16–D18 stand: v1 is accepted on the three public clips; low/corner cameras are in scope; runtime is reported.
2. **Owner, ~10 minutes:** sign off QC's identity labels on the two contact sheets QC sent on 2026-11-11 (one tile per labelled
   frame, the four names over the four players). With that M2 closes on D-PUB.
3. QC's own work before the round-2 verdict of M3: hit / bounce labels for ≥ 30 rallies of `pirates-orlando-men` (AC-3.5) and the
   ball-centre sample extended to ≥ 2 000 frames, each with a contact sheet for the owner.

4. QC probe compatibility: `own_decompose.py:80-84` still rebuilds L3/L4 from output rallies, while identity now uses frozen activity. Its L4 first half prints .606; final L5 .705/.812 and all four player hashes prove unchanged identity. The probe needs the new separation reflected; builder did not edit it.

## QC log / backlog
Original QC log [archived verbatim](archive/CURRENT_m3_open_2026-11-11.md); milestone verdicts and owner questions unchanged. Backlog: M4 deletes frozen identity activity; at-spec footage, second camera/audio, PB Vision comparison, wall training.
