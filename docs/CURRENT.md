# CURRENT — project state

Updated: 2026-11-19 (QC: **M3 round 6 — pose and verify mode accepted, the decoder's gates FAIL (dead time leaks); round 7 = the serve and the players segment the match**). Branch `v2`. Owner: Anh Sơn. Builder: Claude Code (local; Codex until round 5). QC: Claude (cloud).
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
| M3 round 6: pose (A), rally decoder (B), depth (C), verify mode (D) — no manual labels (D20, D21) | **A, D ACCEPTED · B gates FAIL · C open (QC 2026-11-19)** | hits .55 / .84, bounces 5/9 · 4/10, hitter 11/12 · 19/19, crossings PASS |
| **M3 round 7: serve + players segment the match (A), decoder retypes paddle ↔ floor (B), anchored depth (C), self-training if needed (D)** | **current** | ACCEPTANCE M3 round 7 |
| M3 closes → M4 (shot types, faults, score; rallies already decoded) → M5 → M6 (reuses pose) → M7 | not started | — |

`qc/CURRENT_MILESTONE` = 3. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m3_round5_2026-11-19.md` = the builder's round-5 log and questions, verbatim; evidence `M3_ROUND5_EVIDENCE.md`).

## QC verdict — M3 round 6 (`9113f2e` D, `dfbbd57` + `4effb84` A, `452c1b6` B): A, D ACCEPTED; B gates FAIL; C open
QC paths untouched. L re-ran the clips with the builder's frozen `pose.parquet`: events identical (915 / 774 / 554), rallies
52 / 50 / 46, keys OK, 24 decoder/verify/pose unit tests pass. Audit `qc/audits/m3_round6_events_audit.json`.

| Gate | Builder (own sample, old rule) | QC (fresh, dead-time events false) |
|---|---|---|
| Hit precision (≥ .85) | .69 / .80 | **.55 (12/23) / .84 (21/25)** — tertiles low 2/9 · 5/8, high 6/7 · 8/9 |
| Bounce precision (≥ .90) | .89 / .84 | **5/9 / 4/10** |
| Hitter (≥ .90) | .94 / .95 | 11/12 · 19/19 PASS |
| Crossings (≥ .85 / .85 / .53) | .898 / .882 / .727 | same, PASS |
| Retention (pooled, in-play, ≥ .95) | 79/83 | **91/96 = .948** FAIL by one; 5/6 audited dead-time contacts still emitted |
| Rally structure (`pub_rallies.py`, new) | — | serve from behind .822 / .936 / .622; serve lands .400 / .532 / .178 |
| Pose runtime (now ≤ 2 × clip) | 1,615 / 1,399 / 738 s | 1.66 / 1.50 / 0.81 × PASS |
| Sim AC-3.1 / 3.1b / suite | .893 / .859 / 163 passed | not re-run (unchanged gates; builder's numbers) |

Why: 18 of QC's 30 false events are dead-time handling — dribbles, pickups, balls fed back, rolling balls — inside decoded
"rallies". The decoder starts rallies from the ball alone; the serve (server behind the baseline, receiver diagonal, both
still) and the players' motion are not used, though identity is frozen and reliable. Part C showed the free-flight λ / a_z
degeneracy, but the fit never used the anchors that break it (bounce on z = 0, contact within reach of the posed hitter).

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
- **F-v2-41 dead time leaks into rallies (round 7 A):** 18 of 30 false events in QC's round-6 sample; serve from behind the
  baseline .822 on Orlando; 5 of 6 audited dead-time contacts emitted.
- **F-v2-42 paddle contact typed bounce / floor typed hit (round 7 B):** H636, H680, G501, G534; the decoder never retypes.
- **F-v2-39 ball at rest or rolling makes events (round 6 B → still open, round 7 A):** G538 (hit on a still ball), G539 (bounce on a still ball), G527.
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
**M3 round 7 hand-back (2026-11-20)** — `bcc0589` A, `7624855` B, docs (this commit); evidence
[`M3_ROUND7_EVIDENCE.md`](M3_ROUND7_EVIDENCE.md). Hypothesis: the serve formation and the rules segment the match; dead time
emits nothing. C and D changed no product code (C: bounce-anchored λ .76–.86 on Daytona's D keys, 0/8; D: held-out the
scorer does not beat the decoder's own posterior consistently, not wired).
- **A** (decoder): serve-formation votes from players.parquet price every rally start (free with the full formation, twice
  the cost against it); serve faults; a full-formation shot after the return is pre-serve; depth-free liveness
  (`rally.live_hps`; fitted speed gone); a clock on every state (resume a misread end within min_dead_s; lost ball); pickup
  of a rally seen after its serve. The diff review found two clock-saturation bugs: fixed, with regression tests.
- **B**: ground point of every candidate; a paddle candidate may be the bounce. Floor → hit (no fitted point, no shots row)
  and the floor-height vote (AC-3.1 −1 bounce) measured, not shipped (Q 18): dev set and simulator unchanged, D-PUB +7
  events (1 retyped bounce); H636, H680, G501, G534 stay wrong.
- **Dev set** (audits r3–r6, dead-time events false): dead-time events 38/50 → 19/50 (**FAIL**, must be 0); in-play true
  hits 124/129 → 114/129 = .884 (r3–r5 .948 → .865; **FAIL** ≥ .95); true bounces 58 → 48 of 63.
- **D-PUB** (`pba reanalyze`, idle): crossings .910 / .884 / .778 PASS; serve from behind .937 / .960 (women .721) and 0 events
  outside rallies PASS; AC-3.0b/c, 3.5a PASS; stage 123.5 / 132.4 / 72.7 s PASS; players byte-identical; hits 397 / 398 / 313.
- **Simulator**: AC-3.1b clean P .930 R .959, weak P .889 R .870; AC-3.1 bounce F1 .890 (≥ .89); rallies 43 vs 43.
- **Own sample, new rule** (seeds 20261123 / 20261124): hits .728 / .669 (**FAIL** .85), bounces .618 / .659 (**FAIL** .90),
  hitter .925 / .889 (Daytona **FAIL** by one), miss-check recall .890 / .855 PASS. ⅔ of the false events are dead time.
- Players' motion: off the court / partners apart separate dead time (.57 vs .08), speed and walking do not; as evidence it
  also drops rally-final shots (Q 15). Tests: acceptance 163 passed, 0 failed; unit 464 passed (16 min, -n 4); keys OK (decoder 446/450).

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
8–13. Answered 2026-11-19 in ACCEPTANCE M3 › "Answers (Questions 8–13)": pose ≤ 2 × clip; frame set accepted; dead time emits
   nothing (QC_PROTOCOL 3b amended); fitted speed positive-only until a depth-free liveness replaces it; retention pooled; no
   server-side column.
14. **Retention against dead time is a trade-off the evidence does not remove (product decision).** Per event on the dev set
   every rule that removes dead-time events also removes true play: round 6 124/129 true hits · 58/63 true bounces · 38/50
   dead-time events → shipped 114 · 48 · 19 (the pre-review decoder z11: 116 · 48 · 20; with players apart, z13: 112 · 47 ·
   17). Lost true hits by cause:
   no paddle candidate upstream (F152, E63, E71), typed floor (G211), pose "held" (E11, G505, H601), short stretches whose
   serve is unseen (E16, E18, H626, F176, F182, G249), kept only by the long-dead resume bug (E7, E19). Keep ≥ .95 and accept
   dead-time events, or accept ~.88 for fewer? I shipped the middle and tuned no threshold to either total.
15. **Players' motion drops the winning shot.** ≥ half the players outside the court lines within min_dead_s after a contact:
   true contacts from a rally's 4th event on .08, dead-time .57 (`runs/m3r7/motion.log`). As evidence, on the pre-review
   decoder (z11 → z13): 7 dead-time/false events fewer, 4 true hits + 1 bounce lost, 3 of them a rally's last or
   second-to-last event. Not re-measured on the shipped decoder. Acceptable? Not shipped.
16. **Bounce precision ≥ .90 looks out of reach with this candidate set:** own sample .618 / .659; dribbles and dead-ball
   bounces at rally tails look like play to every evidence the decoder has. A lower interim gate, or report-only until D-OWN?
17. **Part C fails as round 6, with a lead:** with the next bounce pinned on z = 0 the fit no longer collapses, yet λ is
   .76–.86 on every Daytona D key (D11 1.36) — one factor for one camera — while Orlando's anchored flights scatter (.40 to
   1.01). Is a check of Daytona's calibration (focal / k1) in scope for M3, or does depth stay evidence until M4?
18. **Part B's only separating evidence trips AC-3.1.** Ball ≤ `hits.contact_height_m[0]` above the hitter's feet as one vote
   against the hit: dev false hits 21 → 17, dead 19 → 18, but low digs E44, G554 and 2 true bounces lost, and on
   `end_change_match` one weak rally (its hit 0.13 m above the feet) is not started: bounce F1 .890 → .888 (< .89). Shipped
   without it. May it ship with the gate at .888, or stay out?

## QC log / backlog
2026-11-19 (d): M3 round 6 verdict — A, D accepted; B gates fail (dead time); audit `m3_round6_events_audit`; probe
`pub_rallies.py`; QC_PROTOCOL 3b (dead-time events false), 3d (half sample to confirm a FAIL; rallies by probe + owner video);
audits flag `dead_time`; ACCEPTANCE round-6 answers + round 7; SPEC v2.11.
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
