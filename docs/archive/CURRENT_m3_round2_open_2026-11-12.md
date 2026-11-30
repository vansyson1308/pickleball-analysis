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

## QC verdict — M3 round 1 (`1b70f6c`): ACCEPTED
Reproduced on L from the saved detections; QC-owned paths untouched; ruff clean; no fixture coordinates, clip names or seeds in the code.
| Check | Builder | QC on L |
|---|---|---|
| Full suite | 491 P / 167 S / 1 xfail | 491 P / 167 S / 1 xfail (38 min) |
| AC-3.0a D-SYN | 8 PASS, `second_ball` xfail | same |
| AC-3.0a D-PUB, sample frozen at hand-back (re-aligned, see below) | .987/.004 · .750/.228 | **.992/.000 · .750/.228** |
| Rows on a static place / on boxes > 60 px | .000 / 0 · .001 / 0 | same |
| `players.parquet` before = after (zero-diff separation of identity) | 4 hashes equal | 3 D-PUB hashes equal on L; own1 ledger .705/.812 |
| D-PUB identity / coverage | 129/130, 55/55; .852/.904 | same |
| AC-2.6 | W inconclusive | 75.7–76.5 s raw, factor 1.343 → **56.7 normalised s** (56.6 before) |
| Budgets | ball 14 keys / 141 lines; identity 25 / 1,023 | same |
| **Held-out windows (11 new, 275 frames, never published before this verdict)** | — | Orlando: detector offers .658, track correct **.730**, wrong .036 · Daytona: .689, **.726**, .213 |

The tracker generalises: on the held-out windows it is on the ball at least as often as the detector offers it, in every window
but one (−1 frame). What the held-out windows changed is the picture of the detector and three defects, below.

## Open QC findings
- **QC error, corrected (labels):** four windows of the first ball sample were one frame late (`ffmpeg -ss T` returns frame
  round(T·fps); QC used ceil). Re-aligned and checked window by window against the detections. The round-1 gate result did not
  change sign (0.987 → 0.992). **QC error, corrected (gate):** "no row on a box > 60 px" called the match ball near the lens a
  graphic — 608 detections of 55–80 px in Orlando are the real ball; the rule is now 130 px (F-v2-22).
- **F-v2-23 session length (round 2, part A):** `ball.static_dwell_s` sums the time at a place over the whole clip, so a longer
  recording erases places the real ball visits often. Nine different simulated games on one camera (74 min): recall per game
  0.97–0.99 alone, 0.79–0.85 inside the session (13,199 of 81,761 rows lost). D-PUB repeated ×4: −5 % / −7 % of the rows.
- **F-v2-22 the ball near the lens (round 2, part B):** `ball.max_size_diag: 0.025` (55 px) removes it; with 0.04 the held-out
  Orlando sample goes 0.730 → 0.757, nothing else moves; graphics are 240 px (0.109).
- **F-v2-24 the detector reports the ball faintly (round 2, the hypothesis):** on the held-out frames, same model and image size,
  the ball is offered in 0.67 / 0.70 at confidence 0.25, 0.77 / 0.80 at 0.05 and **0.79 / 0.84 at 0.03**, with 0.9 → 1.7 boxes per
  frame. Image size 1920 does not help (0.72 / 0.55). The first sample over-stated the detector (0.94 on the windows QC had
  picked as clean flights; 0.66 on the fresh grid): pooled it offers the ball in 0.85 / 0.70.
- **F-v2-21 whose ball (round 3):** now two of Daytona's eleven windows (t = 251 s and 386 s, 58 of 300 labels): the track follows
  a ball on a court behind in all 58 — at 386 s the match ball is in flight and detected in 0.75 of the frames, but the other
  court's path lasts longer and "the longest path owns the interval".
- **Interpolation across a hit** (Daytona 494 s: 4 frames 25–37 px off): a straight line over a gap that contains a hit. With the
  events (round 3); faint boxes inside the gap should remove most of it in round 2.
- **F-v2-19** rows inside inserts (now ball 0 / 12 rows; players unchanged) — M4. Carry-over: F-v2-15 throughput, B-1.
- Builder's question 4 (probe): `qc/probes/m2/own_decompose.py` now cuts at the frozen identity activity — L4 reads .638/.749
  and L5 .705/.812 again. Thank you for not editing it.

## Data
`PBA_OWN_DIR` unset; at-spec D-OWN sessions/identity labels still missing. Own1 is **INTERIM**, not AC-2.4 evidence.
Fixed source: `runs/phase0-own1-before/detections.jsonl.gz`, 9,897 frames; never regenerated this round.
SHA256: `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`.
Roster: `qc/fixtures/own/own1_roster.json`, anchors at 457/6214. Round-5 .942/.972 used different detections.

## Builder log
(empty — M3 round 2; the round-1 log is in `archive/CURRENT_m3_round1_2026-11-12.md`)

## Questions - owner/QC
1. Owner decisions D16–D18 stand: v1 is accepted on the three public clips; low/corner cameras are in scope; runtime is reported.
2. **Owner, ~10 minutes:** sign off QC's identity labels on the seven contact sheets sent on 2026-11-11 (`ky-duyet-danh-tinh-*.jpg`).
   With that M2 closes on D-PUB.
3. QC's own work before the round-3 verdict: hit / bounce labels for ≥ 30 rallies of `pirates-orlando-men` (AC-3.5); fresh
   held-out ball windows at every verdict (QC_PROTOCOL §3a) until ≥ 2 000 centres.

## QC log / backlog
2026-11-12: M3 round 1 accepted; AC-3.0c set (ACCEPTANCE M3, SPEC §5.5 v2.5, BUILD_BRIEF §1.4, QC_PROTOCOL §3a); ball fixtures
re-aligned and grown to 347 + 300 centres; `pub_ball.py` reports by window kind and by confidence; two sim tests added.
Backlog: M4 deletes the frozen identity activity; at-spec footage, second camera/audio, PB Vision comparison, wall training.
