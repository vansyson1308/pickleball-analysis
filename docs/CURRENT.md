# CURRENT — project state

Updated: 2026-11-21 (QC: **M3 CLOSED after round 10 (D23); M4 round 1 current: the decoder learns its transitions (A), the point's outcome and the score (B)**). Branch `v2`. Owner: Anh Sơn. Builder: Claude Code (local; Codex until round 5). QC: Claude (cloud).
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
| M3 round 10 (D23): learned contact scorer, leave-one-clip-out | **ACCEPTED · M3 CLOSED (QC 2026-11-21)** | in-play hits .99 / .86, bounces 1.00 / .90; short → AC-4.6: recall .77 / .78, hitter Daytona .89, retention .80, sim recall .90 / .77 |
| **M4 round 1: learned transitions (A), outcome and score (B)** | **current** | ACCEPTANCE M4 round 1; AC-4.5, AC-4.6 reported every round |
| M3 closes → M4 (shot types, faults, score; rallies already decoded) → M5 → M6 (reuses pose) → M7 | not started | — |

`qc/CURRENT_MILESTONE` = 3. Earlier state/logs: [`archive/`](archive/) (`CURRENT_m3_round10_2026-11-21.md` = the builder's round-10 log and questions 26–32, verbatim; evidence `M3_ROUND10_EVIDENCE.md`, sample `M3_ROUND10_AUDIT.jsonl`).

## QC verdict — M3 round 10 (`ceef487`, `9a07a5f`): ACCEPTED; M3 CLOSED (D23)
L reproduces the hand-back exactly with the committed LOCO models; L-trained models decode identically; blind re-judge 24/24;
stage runtime on L idle 116.7 / 117.7 / 70.0 s (PASS). Audit `qc/audits/m3_round10_events_audit.json`.

| M3 closing number (LOCO) | Orlando | Daytona | Gate | Status |
|---|---|---|---|---|
| In-play hit / bounce precision | .986 / 1.000 | .858 / .900 | .85 / .90 | PASS |
| Hitter | .985 | **.887** | .90 | → AC-4.6 |
| Recall (miss-check windows) | **.766** | **.778** | .85 | → AC-4.6 |
| Retention (dev, rounds 3–8) | **.797** | | .95 | → AC-4.6 |
| AC-3.1b simulator hit recall | **.901 / .765** (clean / weak) | | .92 / .80 | → AC-4.6 |
| AC-4.5 baseline: hits / bounces dead time false; dead-time contacts | .965 / .952 | .818 / .849 | .85 / .90; ≤ 5 | 22/81 |
| `pub_score` Daytona, crossings, AC-3.0b/c, 3.1, 3.5a, players, budgets, runtime | | | | PASS |

Demo for the owner's client built from these LOCO runs (video of 3 Orlando rallies + a private summary page), 2026-11-21.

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
- **F-v2-49 rally-edge transitions sized for the old emissions (round 10 → M4 round 1 A):** 13 of 20 newly lost hits lie
  outside a decoded rally with a confident candidate (E3, J7O26, E20).
- **F-v2-48 the decoder drops offered candidates (round 9 → round 10, partly; rest F-v2-49):** 25 of 29 lost audit hits have a paddle candidate within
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
### M4 round 1 (builder, 2026-11-21) — [`M4_ROUND1_EVIDENCE.md`](M4_ROUND1_EVIDENCE.md), sample `M4_ROUND1_AUDIT.jsonl`
- **A `2287211`:** the decoder's transitions are constants of the learned component (miss, start, end, prior) in the
  model file, with the config record (refused on mismatch; `rally.points` recorded only, Q36) and re-judgements keyed by
  item id (Q30 b).
  - The ML fit (LOCO, out-of-fold emissions) is recorded but **not used**; round 10's constants ship. No variant meets
    every guard (Q33): free fits drive `end` → 0 and a positive prior; A4 meets the dev guards but fails the referee.
- **B `09a68dc`:** `events/outcome.py`: shot index / volley / outcome, end reason, winner reconciled with the next serve,
  score per game, parity from the server's and receiver's courts, `metrics.score`.
  - `point_anchors` keeps the decoder's own serve when it crossed and landed (D-PUB unchanged). `16f636a`: drills
    get no score.
- **LOCO final run:** retention 172/216 = .796 (Orlando 69/92, Daytona 93/105), dead 22/81, other false 13/52.
  `pub_score` Daytona .902 / .818 / .02 PASS; crossings .946 / .881 / .750; 0 events outside rallies.
- **Own sample, O / D** (blind subagent judges; AC-4.6, AC-4.5):
  - in-play hits .917 / .933, bounces 1.000 / .850; hitter .964 / .928 (Daytona now ≥ .90); recall .831 / .812;
  - dead time false (AC-4.5): hits .917 / .933, bounces .950 / .802. **Orlando hits read worse** by the 3d rule
    (upper .964 < .965).
- **D-SYN (before → after):**
  - rallies 41 → 42 of 43; winner 24 → 33/43; shot idx .807 → .885; type 0 → .222;
  - two-bounce 0 → 7/18; NVZ 8 → 7/9; finals none → 10–8, 8–1, 9–8 (2–3 rallies missed per game);
  - parity 4/4 flagged, 2/12 false alarms;
  - AC-4.6 .901 / .765 → .894 / .761: worse on both, all from the refit heads (round 10's heads give .901 / .765, Q34).
- AC-4.1 82/82. Unit 506 passed; acceptance 244 passed, 11 failed (the 8 M4 gates, AC-4.6 ×2, AC-3.1b clean floor).
  Runtime idle 119.2 / 129.3 / 73.5 s.
- **Not done:** shot types beyond serve/return; kitchen faults from pose ankles (D-PUB fires 5/12/2, implausible);
  D-PUB winners (Q35); the simulator domain (Q33 b).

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
26–32. Answered 2026-11-21 in ACCEPTANCE M3 › "Answers (Questions 26–32)": AC-3.1b → AC-4.6, simulator corpus from
   other streams allowed; favour retention; transitions + prior fitted by ML, LOCO, inside the model; caps as is + record
   feature config; corpus conflicts settled (48504 unclear, 10241 dead, item-id keys, four in-play); sampling from M4.
33. **Part A: the candidate corpus does not identify the rally-boundary constants (Questions 28, 32).**
    - The ML fit (LOCO, out-of-fold emissions, label noise fitted) moves `end` to its bound 0 whenever it is free (A3,
      A4) and lowers `start` (1.1–2.9). The fitted prior is positive (+0.39 to +0.68), not the negative selection
      correction Question 32 expected.
    - A4 (prior at 0) meets the dev guards (174/216, 22/81, 13/52) and fails only `pub_score` one per point (.727).
    - Dev set across the variants: retention .806–.829 (round 10 .796), dead-time contacts 22–28/81, Daytona
      `pub_score` one per point .727–.848, dead after .10–.24.
    - Per event: the gains are 2–7 true events. The costs are points merged across the gap between them (prior > 0:
      every unlabelled candidate there leans in play) or split inside a point (a low start). The corpus labels
      candidates, not where a rally begins and ends.
    - Shipped: the fit is recorded in every model; round 10's constants stay in use. The pooled dev numbers do not move;
      paired per-clip counts move by one item with the refit heads.
    - Options:
      - (a) use a fitted variant and accept its regressions;
      - (b) give the fit rally-boundary evidence: simulator truth as its own domain (fully labelled points, scenarios
        and seeds outside every gate) with shared transition constants and a per-domain prior, or a labelled sample
        of between-point windows on D-PUB;
      - (c) keep round 10's constants.
    - Builder's proposal: (b), the simulator domain.
34. **Part B: the D-SYN gates are bound by the decoder's rally recall on the simulator.**
    - The outcome stage is right where the rallies are (unit tests; the gate scenario flags 4/4 injected parity errors
      and finds the two-bounce fault on 7 of the 10 decoded fault shots).
    - Short: rallies decoded late or not at all (one-shot serve faults, serve P(play) .30–.35 in the simulator's
      formation). Every later score and parity follows one missed rally.
    - Same root as AC-4.6. The heads refit on the Q30 b corpus move AC-4.6 / AC-3.1b to .887 / .761, and .894 / .761
      with Part B. That is worse on both, and clean is below `test_m3.py`'s .90 floor. Part A's code with round 10's
      heads gives .901 / .765 exactly. For this round, QC decide:
      - (a) accept the breach as the cost of the required corpus fix;
      - (b) ship round 10's heads with the new model fields until the simulator domain exists. The Q30 b fix would then
        reach only the fit.
    - Proposal: the simulator domain of Q33 (b) next round.
    - Inferring a missed rally from the serve sequence alone is ambiguous with injected parity errors (a team in
      swapped courts looks like a missed point). QC decide whether the score may infer a rally it did not decode.
35. **D-PUB winner per point and the kitchen rule:** `qc/fixtures/pub/<clip>_score.json` holds change times only.
    - Will QC add the overlay states, so the decoded winners in each run's `rallies.parquet` can be refereed?
    - The kitchen rule reads tracker foot points, not the pose ankles SPEC 5.7 asks for. It fires 5 / 12 / 2 times on
      D-PUB, implausibly, and those faults decide winners unless the next serve contradicts them.
    - QC decide for M4 round 2: (a) ankles first and kitchen faults `unknown` until then, or (b) keep the foot point
      and measure it against the overlay.
36. **Drills and the config record (Question 29):** `rally.points` (false under `--no-score`) shapes the `in_setup`
    feature, but refusing the model would make drills fail outright. To keep drills running, I record it in the model
    without refusing it (a departure from Answer 29), so drills decode with the match model; since `16f636a` they get no
    score. QC decide: keep this, or train a drills model.

## QC log / backlog
2026-11-21: M3 round 10 verdict — accepted, **M3 closed (D23)**; audit `m3_round10_events_audit` (24/24 blind); corpus fixes
(Question 30) in rounds 4b/5/7/8 audits; AC-3.1b recall floors at round 10, gate → `test_m4.py::test_ac_4_6_sim_hit_recall`;
`qc/CURRENT_MILESTONE` = 4; ACCEPTANCE verdict r10, answers 26–32, M4 round 1; QC_PROTOCOL sampling + "never worse";
BUILD_BRIEF. Demo (video + page) built from L's LOCO runs; nothing of it committed (public footage).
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
