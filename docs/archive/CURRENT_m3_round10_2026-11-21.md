# CURRENT — project state

Updated: 2026-11-21 (QC: **M3 round 9 — D22 gates still short (recall, in-play hits, retention); round 10 = M3's last round: a learned contact scorer judged leave-one-clip-out, then M3 closes (D23)**). Branch `v2`. Owner: Anh Sơn. Builder: Claude Code (local; Codex until round 5). QC: Claude (cloud).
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
| M3 round 7: serve + players segment the match (A), paddle ↔ floor (B), anchored depth (C), self-training (D) | **A, B ACCEPTED as steps · gates FAIL · C, D not shipped (QC 2026-11-20)** | hits .70 / .75, bounces 4/9 · 6/9, hitter 18/21 · 20/21, retention .884, dead 19/50 |
| M3 round 8: point segmentation serve to serve (A), typing inside the point (B) | **A, B ACCEPTED as steps · gates FAIL (QC 2026-11-21)** | hits .67 / .90 (in play .83 / .96), bounces 9/10 · 5/8, recall .82 / .81, retention .830, `pub_score` Daytona PASS |
| M3 round 9 (D22): one rally per point (A), a candidate for every contact (B) | **A, B ACCEPTED · D22 gates FAIL (QC 2026-11-21)** | recall .80 / .69, in-play hits .85 / .80, bounces .94 / 1.00, hitter .98 / .91, retention .866 |
| **M3 round 10 — last (D23): learned contact scorer on the verified corpus, leave-one-clip-out; then M3 closes** | **current** | ACCEPTANCE M3 round 10; shortfalls → M4 AC-4.6 |
| M3 closes → M4 (shot types, faults, score; rallies already decoded) → M5 → M6 (reuses pose) → M7 | not started | — |

`qc/CURRENT_MILESTONE` = 3. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m3_round9_2026-11-21.md` = the builder's round-9 log, verbatim; evidence `M3_ROUND9_EVIDENCE.md`, sample `M3_ROUND9_AUDIT.jsonl`).

## QC verdict — M3 round 9 (`a8d707b` A, `56224b6` B): A, B ACCEPTED; D22 gates FAIL → round 10 (D23)
QC paths untouched. L re-ran the clips: events and rallies identical; probes, keys and dev set identical. Audit
`qc/audits/m3_round9_events_audit.json` (blind re-judge of 24 builder items: 19/20 agree → the builder's sample is the measurement).

| Gate (D22) | Orlando | Daytona | Target |
|---|---|---|---|
| Recall, miss-check windows | **.803** (61/76) | **.687** (57/83) | .85 |
| In-play hit precision | .853 | **.804** | .85 |
| In-play bounce precision | .938 | 1.000 | .90 |
| Hitter | .978 | .911 | .90 |
| Retention (dev, rounds 3–8) | **.866** (188/217) | | .95 |
| `pub_score` Daytona / crossings / AC tests / budgets | | PASS (.927/.818/.07) | budgets at cap |
| M4 AC-4.5 baseline (dead time false): hits / bounces; dead-time contacts | .768 / .791 | .750 / .901 | 33/81 |

Why round 10 is a learned scorer: 25 of the 29 lost audit hits had the right candidate within 3 frames (17 outside a decoded
rally, 8 inside) — the decoder's choice, not the evidence, is what remains, and every hand-tuned budget is at its cap.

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
- **F-v2-38 QC fixture gap, closed 2026-11-19, corrected 2026-11-20:** 9 promo overlays were missing (one made a false bounce);
  added from a 1-frame-per-3-s scan that ended ~2 s early: 8 overlay ends corrected and Daytona 187.5–195.5 added at a 1-fps
  rescan (the builder found it, and Orlando's 186–194 → 197.5). Probe numbers barely move (crossings .910 → .909).
- **F-v2-41 dead time at a rally's edges (rounds 7–8 → round 9 A, then M4 AC-4.5):** dev 38 → 19 → 22 of 68; `pub_score`
  0.90 → 0.56 → 0.05 per point; still 12 of QC's 17 false events (rally's last 5, inside 5).
- **F-v2-46 whole points lost (round 8 → round 9 A):** with no pickup, 39 of 51 lost true events of the audits sit in points
  where a setup was found but no rally opened (`runs/m3r8/lostwhy_final.txt`); retention .912 → .830.
- **F-v2-48 the decoder drops offered candidates (round 9 → round 10):** 25 of 29 lost audit hits have a paddle candidate within
  3 frames (17 outside a rally, 8 inside); hand-tuned emission costs at their budget caps.
- **F-v2-47 no candidate for the contact (round 8 → round 9 B, partly; rest → AC-4.6 if short):** 12 of Daytona's 16 window misses; 3 more are a bounce and
  a hit 2–5 frames apart given as one floor candidate.
- **F-v2-42 paddle contact typed bounce / floor typed hit (round 7 B → open):** B ships the paddle → bounce path; H636, H680,
  G501, G534 still wrong (pose does not show them); fresh floor-typed hits J7O03, J7O19, J7D03, J7D42.
- **F-v2-43 hitter (round 7 → round 8 B):** serve returns typed to the receiver's partner in front of him (J7O40; the builder's
  OR035 = J7O48), partner (J7O06), across the net (J7O14, J7D48).
- **F-v2-44 per-camera depth scale on Daytona (round 7 C):** bounce-anchored λ .76–.86 on D05–D12 — calibration (focal / k1)
  suspected; checked at M5 with a net-tape reprojection probe.
- **F-v2-45 confidence no longer ranks hits on Orlando (round 7):** tertiles 6/10 · 8/10 · 7/10 (round 6: 2/9 · 4/7 · 6/7).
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
**M3 round 10, builder hand-back (D23). The scorer cuts dead time by a third and false events by half; retention and recall fall short.** [Evidence](M3_ROUND10_EVIDENCE.md) · [Sample, 237 items](M3_ROUND10_AUDIT.jsonl)
- **A** (`ceef487`): a learned contact scorer, `events/scorer.py` (137 counted lines, 1 key). P(paddle / floor / none) and
  P(in play) come from boosted depth-2 trees in plain JSON (42.7 kB), trained on QC audits rounds 3–9 and my samples of
  rounds 7–9 (~900 labelled candidates). Decoder emission costs = −log of the probabilities. Removed: `hit_votes`, `TIE`,
  `liveness`, the floor term, `rally.live_hps`, `pose.in_hand`.
- **Fix** (`9a07a5f`): two corpus-label bugs found by the review. I decided v10 would ship before seeing its numbers.
  Retraining reproduces every model byte for byte.
- **Measured leave one clip out** (Orlando ← Daytona's model, Daytona ← Orlando's, women ← the shipped one). I compared
  variants v1–v10 on these LOCO numbers before shipping (evidence, "Iterations"). Dev set, rounds 3–9: retention **173/217 = .797** (round 9 .866; gate .95); dead-time contacts emitted **22/81** (33/81; M4 ≤ 5);
  other false 13/52 (26/52); true bounces 53/87 (64/87); hitter 162/169.
- Own sample, Orlando / Daytona (raw; weighted): in-play hit **.964; .986 / .914; .858**, bounce **1.000 / .895; .900**,
  hitter **.963; .985 / .925; .887**, recall **.766 / .778** (gate .85). AC-4.5: hits .965 / .818, bounces .952 / .849
  (Daytona's .849 is below round 9's .901; a different draw).
- Other gates: `pub_score` Daytona PASS (.902 / .818 / .02), women .297 / .600 / .03; crossings .946 / .881 / .727; 0 events
  outside rallies; AC-3.0b/c and AC-3.5a PASS; players byte-identical; budgets OK (1,500 / 1,500; decoder 500 / 520).
- Simulator: AC-3.1 PASS; **AC-3.1b FAIL**, hit recall .901 / .765 against .92 / .80 (precision .989 / .966).
- Per event, against round 9: 5 hits gained, 20 lost. 13 of the lost are outside a decoded rally: a twin candidate, a short
  rally never opened, a last hit dropped. The scorer judges "is this play" better; the decoder's transition costs were sized
  with the old emissions (Question 28). The hypothesis holds for dead time, not for retention.
- Ball + event stage, final run on a loaded machine: 173 / 215 / 146 s, **women FAIL** (over its 132 s budget). Idle,
  women 70–74 s; round 9's code 72 s. Unit 490 passed; acceptance 161 passed / 151 skipped / 2 failed (AC-3.1b) in 30 min; ruff clean.
- Trial folders are removed; one obsolete run was stopped by its process IDs (`runs/m3r10/pids.log`). Questions 26–32 below.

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
14–18. Answered 2026-11-20 in ACCEPTANCE M3 › "Answers (Questions 14–18)": both gates stay (decide per point, not per contact);
   players' motion prices going on past a contact, never the contact; bounce precision stays 0.90 (its misses are dead time);
   depth stays evidence, Daytona's scale checked at M5 (F-v2-44); the floor-height vote stays out, AC-3.1 stays 0.89.
19–25. Answered 2026-11-21 in ACCEPTANCE M3 › "Answers (Questions 19–25)": a rally may start without a found serve once per
   setup group; E11 false; women's factor not tuned; constants as is, documented; 2-D hitter for serve and return (roles in
   M4); the end is free when the players relax; round 9 = A then B, M3's last round (DECISIONS D22).
26. **AC-3.1b on the simulator (round 10, a domain gap).**
    - The facts: with the scorer, hit recall on `end_change_match` is .901 on `clean` (gate .92) and .765 on `weak_detector`
      (gate .80); precision is .989 / .966.
    - Why: a scorer trained on D-PUB is conservative on the simulator, which has sparse candidates, still players and no
      pose (median P(play) of true hits .85 against .95 on Daytona). I did not tune to it.
    - Which do you want: the shortfall goes to AC-4.6 unchanged; M4 adds simulator truth as its own corpus; or QC
      re-baselines the gate?
27. **Retention against dead time (a product trade-off).**
    - The facts: LOCO retention is .797 (round 9 .866, gate .95). Audited dead-time contacts emitted fell from 33/81 to
      22/81, and other false events from 26/52 to 13/52.
    - Why: the scorer cuts true hits at the rally edges. 13 of the 20 newly lost hits are outside a decoded rally.
    - Which side should M4 favour when the two conflict?
28. **The decoder's transition costs.** With calibrated emissions, the transition costs dominate at the rally edges
    (examples in the evidence: E3, J7O26, E20). The costs are a missed contact and a rally's start and end, and they were
    sized with the old emissions. Retuning them by hand is the global-threshold tuning AGENTS.md forbids. May M4 fit these
    few constants on the corpus (maximum likelihood, LOCO), or is that a second learned component to be gated on its own?
29. **Scorer constants.**
    - The eight feature caps (m, s, m/s) live in the model file and are checked when it loads; they are not config keys.
      My view: they are part of the features' definition. As config keys they would break the model without a retrain,
      and eight keys exceed the `scorer:` budget of 4.
    - The config values that shape the features (`rally.lost_ball_s`, `ball.max_gap_s`, …) are not recorded in the model.
    - Breach, or as is?
30. **Corpus conflicts.**
    - (a) Orlando 48504: QC's round-7 re-judgement says dead time; QC's round-8 event says correct. The trainer keeps
      round 8. Which holds?
    - (b) `rejudged()` keys QC's re-judgements by clip and frame. QC's N on sample 7DA012 at Daytona 10241 ("bounce at the
      far kitchen") replaces my round-8 dead verdict there. That makes one wrong in-play label, which I did not retrain for.
    - (c) R9O07, "builder stricter, its verdict stands": I keep the builder's verdict.
    - (d) Four QC false events of rounds 3–5 have no dead-time field: Orlando 23156 and 4953, Daytona 47889 and 36897.
      Their notes name a real contact or a ball in flight, so they are labelled in play. Is that right?
31. **The sample pool ran out.**
    - Hits: at 15 frames from every earlier QC and builder item, the fresh pool has 45 (Orlando) and 42 (Daytona) hits,
      below the 60 asked for. I judged the fresh pool whole and drew the other 15 / 18 hits from events clear of QC's audits
      that lie near my earlier samples (two strata, weighted back).
    - Windows: Daytona has only 27 disjoint windows inside its shorter rallies, below 30.
    - How should QC's milestone sample and M4's rounds draw?
32. **Raw posteriors.** The decoder uses P(play) as it comes. The corpus is 80 % in play and was chosen by earlier decoders,
    so P(play) is calibrated only on audited candidates. Should M4 correct for the prior?

## QC log / backlog
2026-11-21: M3 round 9 verdict — A, B accepted, D22 gates fail; audit `m3_round9_events_audit` (24 builder items blind,
19/20); DECISIONS D23 (round 10 = learned scorer, LOCO, then M3 closes; builder's sample = measurement while agreement ≥ 85 %);
ACCEPTANCE round-9 verdict, round 10, AC-4.6; QC_PROTOCOL 3d; `keys.py` scorer budget; BUILD_BRIEF.
2026-11-21: M3 round 8 verdict — A, B accepted as steps, gates fail; audit `m3_round8_events_audit` (80 events + 20 blind);
E11 re-judged false (dead time); DECISIONS D22 (M3 closes on the contact layer, the rally's edges move to M4 AC-4.5);
ACCEPTANCE round-8 verdict, answers 19–25, round 9, AC-4.5; QC_PROTOCOL 3d (15-frame exclusion, context strips, in-play
precision); BUILD_BRIEF.
2026-11-20: M3 round 7 verdict — A, B accepted as steps, gates fail; audit `m3_round7_events_audit` (80 events + 20 blind
re-judged builder verdicts); new referee `qc/probes/m3/pub_score.py` + `qc/tools/score_changes.py` + `<clip>_score.json`
(Daytona, women); timelines: 8 overlay ends corrected, Daytona 187.5–195.5 added; `keys.py` round 8 (520 lines with
`events/point*.py`, `rally:` ≤ 8); ACCEPTANCE round-7 verdict, answers 14–18, round 8; SPEC v2.12; QC_PROTOCOL 3d.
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
