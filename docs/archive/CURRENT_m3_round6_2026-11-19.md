# CURRENT — project state

Updated: 2026-11-19 (QC: M3 round 5 accepted as the candidate layer; **D20/D21: no manual labels — round 6 = pose + rally decoder + depth fix, measured by QC verification sampling**). Branch `v2`. Owner: Anh Sơn. Builder: Claude Code (local; Codex until round 5). QC: Claude (cloud).
Authority: DECISIONS → SPEC → ACCEPTANCE/API_CONTRACT; plan: `prompts/BUILD_BRIEF.md`.

## Milestones (QC keeps this table; builder edits the Builder log only)
| Milestone | State | Gate status |
|---|---|---|
| M0 Foundation | PASS (2026-11-07) | AC-0.1–0.7 |
| M1 Calibration | PASS (2026-11-07) | AC-1.4 to re-run on at-spec footage |
| M2 Players v2 | CLOSED for v1 on D-PUB (2026-11-12) | AC-1.6, 1.7, 2.1–2.6, R15, R15b, R16 |
| M3 Ball — rounds 1–3: 2-D track, contacts | ACCEPTED (`1b70f6c`, `1c347c5`, `4e4f85c`) | AC-3.0a/b/c, AC-3.1 |
| M3 round 4: depth — the 3-D fit | `e278744` RETURNED; fit kept | AC-3.2 / 3.3 / 3.5a PASS |
| M3 round 4b: recall with depth | **`8f68f74` A ACCEPTED · `db8da2a` B RETURNED (QC 2026-11-16)** | env PASS, runtime PASS, identity unchanged; **crossings .842 / .626 / .531; hit precision 7/13 · 5/10 · 3/5** |
| M3 round 5: candidates, typing, evidence + `pba label --mode contact` | **`676a2b8` C ACCEPTED · `d760dea` A+B ACCEPTED as the candidate layer (QC 2026-11-19)** | crossings .894 / .845 / .679 (new probe); hit precision 8/14 · 10/14 · 2/5; AC-3.5c FAIL → round 6 |
| **M3 round 6: pose as evidence (A), rally decoder (B), depth on D-PUB (C), verify mode (D) — no manual labels (D20, D21)** | **current** | ACCEPTANCE M3 round 6; QC verification sampling (QC_PROTOCOL §3d) |
| M3 closes → M4 (shot types, faults, score; rallies already decoded) → M5 → M6 (reuses pose) → M7 | not started | — |

`qc/CURRENT_MILESTONE` = 3. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m3_round5_2026-11-19.md` = the builder's round-5 log and questions, verbatim; evidence `M3_ROUND5_EVIDENCE.md`).

## QC verdict — M3 round 5 (`676a2b8` C, `d760dea` A+B): C ACCEPTED, A+B ACCEPTED as the candidate layer
QC paths untouched by the builder. L re-ran the three clips: identical to the hand-back (hits 600 / 499 / 416, crossings .828 /
.777 / .594 on the old probe), players hashes unchanged, stage 77.6 / 82.9 / 49.7 s ≤ 116 / 187 / 64. Audit
`qc/audits/m3_round5_events_audit.json` (58 fresh events).

| Gate | Result |
|---|---|
| AC-3.4 labelling + `pba eval-events` | **PASS** — eval reproduces QC's own counts on a labelled sample (precision 8/14, hitter 6/8, confusion) |
| AC-3.5b crossings (unseen-hitter crossings left out, Question 6) | **.894 PASS / .845 FAIL (1 crossing) / .679 PASS**; `db8da2a` .902 / .683 / .654 |
| AC-3.5c fresh audit | **FAIL** — precision 8/14 · 10/14 · 2/5; floor / no-contact / at-rest among hits 4 · 4; without hand .67 / .71; hitter 5/7 · 8/8 |
| AC-3.1 bounce F1 `end_change_match` | .898 — gate 0.89 until the depth fix (Question 5) |
| AC-3.1b, AC-3.5a, AC-3.0b/c, retention 78/82, true bounces 44/45, budgets 27 / 1,349 | PASS |

Why: the candidate layer now finds what the 2-D path offers (Daytona +17 crossings explained on the same probe); what remains
false — a ring with no contact, a ball at rest or rolling, a floor bounce typed hit, a ball in the hand — the builder measured as
not separable by the 2-D evidence available, and QC's sample agrees. That is what the owner's labels are for (round 6 C). The
3-D depth (F-v2-36) is the other open root cause; its fix is round 6 A. Question 7: the box-size lift stays (no false hit of
the sample is a lift). QC excluded one cause of F-v2-36: the clips are true 59.94p (no duplicated frames).

## Open QC findings
- **F-v2-32 dead-time handling (round 5 → 6):** 8 of 13 false hits, 10 of 11 round-4 hand hits still emitted. Not separable by one
  number (height above the feet: hand median 1.17 m, true 0.71, true p90 1.22; speed out overlaps); the next-bounce side and the
  rally around the contact are the evidence; fitted on labels in round 6.
- F-v2-33 Daytona regression — closed in round 5 (11 of 16 explained, 4 pairs changed, 1 wrong side).
- **F-v2-34 unambiguous mistypes (round 5):** floor bounce typed hit (G209, G236), ring without contact (G238, G253), another
  court's ball back (round-3 keys E37, E38, E46, E49, E50 and others).
- **F-v2-36 3-D contact depth overconfident on D-PUB (round 5 → 3-D on real):** at true contacts the fit puts the ball 2–6 m from
  the hitter with σ 0.05–0.5 m (Daytona D05–D12, 8 of 8 strobe-checked; audits 3/56), while on the simulator the same test only
  removes false hits. Until fixed, depth may not veto or retype a contact; AC-3.1b `weak_detector` precision 0.85 (0.90 returns
  with the fix). Speeds and landing points use the same fit: their accuracy on real footage is unverified (M4/M5 risk).
- **F-v2-37 missed far-side contacts at the net (round 5):** 17 of 32 judged unexplained crossings (audit `m3_round5_wip`,
  X401–X416 + the round-4b keys still open); 2 more are contacts typed floor (X412, X414).
- **F-v2-38 QC fixture gap, closed 2026-11-19:** 9 promo overlays were missing from the three timelines (one made a false bounce);
  added from a 1-frame-per-3-s scan. Every probe number before 2026-11-19 used the older timelines.
- **F-v2-39 ball at rest or rolling makes events (round 6 B):** G538 (hit on a still ball), G539 (bounce on a still ball), G527.
- **F-v2-40 hitter on Orlando (round 6 C, labels):** fresh sample 5/7 decidable right (G505 same side, G508 across the net);
  dev audits 77/78. Measured on the owner's labels.
- **F-v2-35 false bounces at the net (round 5, reported):** 4 of 24 judged crossings start or end on a "bounce" at the net
  (ball into the net / net cord). Bounce precision on the fresh sample 3/5 · 2/3 · 2/2.
- **F-v2-25 near the lens**, **hitter after Daytona's end change**, **`landing` for few shots**, **net clearance < 0** — reported.
- F-v2-19 inserts (0 events inside), K20 / K22 contact KPIs empty (M5). Closed: F-v2-28 (copy-on-write), F-v2-31 (runtime).

## Data
`PBA_OWN_DIR` unset; at-spec D-OWN sessions/identity labels still missing. Own1 is **INTERIM**, not AC-2.4 evidence.
Fixed source: `runs/phase0-own1-before/detections.jsonl.gz`, 9,897 frames; never regenerated this round.
SHA256: `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`.
Roster: `qc/fixtures/own/own1_roster.json`, anchors at 457/6214. Round-5 .942/.972 used different detections.

## Builder log
**M3 round 6 hand-back (2026-11-19, Claude Code)** — evidence [`M3_ROUND6_EVIDENCE.md`](M3_ROUND6_EVIDENCE.md). Commits `9113f2e` D,
`dfbbd57` + `4effb84` A, `452c1b6` B, docs. Part C: no product code (gate not met).
- **A pose:** `pba pose RUN --video VIDEO [--hw-decode]` → frozen `pose.parquet` (yolo26s-pose, sha256 pinned; one box per
  player by the tracked foot; posed person by IoU ≥ 0.5; loud failures; deterministic per back-end). Posed 99.6 / 99.7 / 99.5 %
  of 77,306 / 64,025 / 29,203 targets. **Runtime ≤ 20 min missed:** orlando 1,615 s idle, daytona 1,399 s, women 738 s (both
  under load) — Q8. Pose player = audited hitter on 76/81 dev true hits; in-hand test fires on 16/24 near hand hits, 4/81 true.
- **B decoder** (`events/rally_decode.py`): Viterbi + forward–backward over the candidates (DEAD, FLY/BNC by side and shot, an
  event clock); evidence: 2-D type, in-hand pose, fitted-speed liveness (positive only, Q11). Rallies from the MAP path; inside a
  rally every typed candidate is an event with its posterior. Dev (orlando + daytona): true hits 79/83 (round 5 81/83), in-hand
  false hits 14/27 (26/27), true bounces 40/45; retention r3 27/27 · r4 25/26 · r4b 11/12 · r5 16/18 — **≥ 95 % missed** (Q12).
- **D-PUB final** (`pba reanalyze`, idle): crossings **.898 / .882 / .727** (round 5 .894 / .845 / .679; gates .85 / .85 / .53);
  hits 527 / 452 / 355, bounces 336 / 272 / 153, rallies 52 / 50 / 46; AC-3.5a, AC-3.0b/c PASS; `ball_events_seconds` 107.9 /
  127.8 / 72.2 s; players.parquet byte-identical (3 hashes).
- **Simulator:** AC-3.1b clean .927 / .959, weak .859 / .874 PASS; AC-3.1 bounce F1 `end_change_match` .893 PASS (≥ .89, was
  .898: 3 bounces outside decoded rallies, sim-diagnose); decoded rallies 41 vs 43 (38 starts ≤ 1 s); acceptance suite 163 passed, 151 skipped, 0 failed.
- **C depth: not met** (dev within 10 % .41–.42 vs .80; D05–D12 1/8 vs 6/8): depth and vertical acceleration are exactly
  degenerate from one camera (rms flat over a_z −3…+8 m/s² while depth ×0.50…×1.31). Depth stays evidence; gates stay .89 / .85.
- **Own sample** (seed 20261121, 60 + 20 per roster clip, tertile-weighted): hit precision **.69 / .80** (gate .85, missed),
  hitter **.94 / .95**, bounce precision **.89 / .84** (gate .90, missed); women .41 / 9/10 / 9/9. False hits left: rings with no
  contact, floor bounces typed hit, hand before a serve; women: other courts. Miss-check windows, rallies, dead stretches: not
  sampled. QC's fresh sample decides.
- **D verify mode:** `pba label SAMPLE.json --mode verify` (Y / N / U + note, resumable, fingerprinted); LABELS.md.
- Trial folders deleted (kept `runs/m3r6/final/`); my processes ended (PIDs in the evidence).

## Questions - owner/QC
1. Owner decisions D16–D19 stand.
2. ~~Owner labels 30 rallies per clip~~ — cancelled 2026-11-19 (D20). The owner's only task: once per milestone, re-judge 20 of
   QC's verdicts with `pba label --mode verify` (~10 min) when QC sends the sample.
3. ~~D20 learned classifier~~ — decided under D21 (c): allowed, trained only on the decoder's confident events of the other clip.
4. QC's own work: fresh audit + crossings strobes at every verdict; roster and ball labels for `pirates-women`; identity labels.
5. ~~Bounce F1 gate~~ — answered 2026-11-19: `end_change_match` ≥ 0.89 until round 6 A; then 0.90.
6. ~~Out-of-frame hitters~~ — answered: option (a), in `pub_crossings.py` (≥ half the frames without a players row); M4 infers
   those shots (`inferred`). Hits for unseen players are not emitted in M3.
7. ~~Box-size lift~~ — answered: kept (no false hit of QC's fresh sample is a lift); re-measured on the labels.
8. **Pose runtime (round 6 A, ≤ 20 min per clip): not met.** With `--hw-decode`: orlando 1,615 s (idle), daytona 1,399 s, women
   738 s (both under load); the default FFmpeg path is ~1.65× slower (window). Decode + crop ≈ GPU (8 ms per crop on the GTX
   1650; FP16 4× slower) and they overlap badly on 6 cores. Options: (a) accept ~30 min per clip once (frozen like the
   detections); (b) pose ± 8 frames around 2-D breaks of the ball path only (needs a definition not keyed to the event code);
   (c) `pose.imgsz` 256. Not chosen by me.
9. **Frame-set coverage (A):** the frame set is the run's ball path in reach ± 8 frames; on orlando 5 of 933 player-attributed
   candidates fall outside it, against "every 2-D break". Adding every raw ball detection closes most of it for +48 % crops.
10. **Dead-time contacts in the round-6 sampling:** QC_PROTOCOL §3b counts a paddle contact in dead time as right, and the miss-
    check windows outside the build's rallies count every visible paddle / floor contact; SPEC §5.6 v2.10 says dead time emits
    nothing. The decoder follows the SPEC (dead-time practice hits and dribbles are not events). Which rule holds?
11. **Fitted-speed liveness vs F-v2-36:** being "dead" while the median fitted 3-D ball speed within ± `lost_ball_s` ≥ 4 m/s
    costs half a unit (positive only: a slow ball vetoes no rally). Part C shows the depth scale (so the speed) is not pinned
    (×0.5–1.45); 4 m/s was chosen on dev totals (3 / 4 / 5). Without it (dev, orlando + daytona): true hits 68/83, in-hand false
    hits 6/27, true bounces 31/45; with it 79/83, 14/27, 40/45. Allowed as evidence?
12. **Retention ≥ 95 % in every audit: not met** (r3 27/27, r4 25/26, r4b 11/12, r5 16/18). G211 is typed floor by the candidate
    layer (lost in round 5 too); G505, G512, F152 lie in stretches decoded dead (serve or the other side's contacts not
    candidates). Not traded against the in-hand removal; a QC/owner trade-off.
13. **Server side** (ACCEPTANCE B) has no column in API_CONTRACT `rallies`; it is implied by `server_id` (team, half at the serve).

## QC log / backlog
2026-11-19 (c): DECISIONS D20 (verify, don't annotate) and D21 (pose + rally decoder + self-training); SPEC §5.6 v2.10, §5.8;
QC_PROTOCOL §3d (verification sampling); ACCEPTANCE round 6 rewritten; keys.py cap 1,500 + decoder 450 / rally 6 / pose 6.
2026-11-19 (b): M3 round 5 verdict — C accepted, A+B accepted as the candidate layer; audit `m3_round5_events_audit` (58 events);
`pub_crossings.py` leaves out unseen-hitter crossings (Q6); AC-3.1 bounce F1 `end_change_match` 0.89 (Q5); ACCEPTANCE round 6.
2026-11-19: round-5 work in progress (owner's PC, uncommitted) staged and re-run on L — identical; audit `m3_round5_wip` (16 crossings,
12 Daytona contacts); 9 overlays added to the timelines; AC-3.1b weak precision 0.85 (F-v2-36); AC-3.4 `contacts_complete`;
DECISIONS D19 recorded; `CLAUDE.md` role split, `.claude/skills` + `.claude/agents` for the Claude Code builder.
2026-11-16 (b): M3 round 4b — A accepted, B returned; audit of 58 events + 24 crossings + Daytona's 16 lost hits + paddle
evidence; `pub_crossings.py` corrected (overlays, end changes, jump cuts; women ≥ 0.53); `keys.py` cap 1,350 with
`events/contact*.py`; SPEC §4.2 `contacts`, §5.6 v2.9; ACCEPTANCE round 5 / round 6; API_CONTRACT; QC_PROTOCOL §3c; BUILD_BRIEF §1.
2026-11-16: M3 round 4 returned; audit of 78 events + 16 crossings; `pub_crossings.py` (label-free recall, validated on sim
truth and by strobe); `test_env.py` (copy-on-write); runtime budget; ACCEPTANCE M3 (AC-3.5b, round 4b), SPEC §5.6 v2.8,
QC_PROTOCOL §3c, BUILD_BRIEF §1.4.
Backlog: M4 deletes the frozen identity activity; at-spec footage, second camera, PB Vision comparison, wall training.
