# STATUS

Current milestone: **M2 — Players (doubles)**

| Milestone | State | QC verdict |
|---|---|---|
| M0 Foundation | done (merged 2026-11-07) | **PASS** AC-0.1–0.7 |
| M1 Calibration | done (merged 2026-11-07) | **PASS** AC-1.1–1.5 (AC-1.4 interim on own1); F-M1-1/2 fixed |
| M2 Players | **round 17 (m2-redesign @ ad00b52): RETURN; work paused by the owner (2026-11-08) for a new builder — start at `docs/HANDOVER_M2.md`.** Default identical to round 16 (own1 0.821 / 0.747, end_change@8 0.7447 / 5 sw); F-M2-56 / F-M2-57 built but off | **not passed** |
| M3 Ball / 3-D / events | todo | — |
| M4 Rallies / shots / rules / score | ScoreEngine merged early (82/82 test_score) | — |
| M5 Metrics | todo | — |
| M6 Pose & technique | todo | — |
| M7 Report / video / trends | todo | — |
| M8 Broadcast/YouTube mode (low priority) | backlog | — |

D-OWN interim footage received 2026-11-07 (see `qc/fixtures/own/MANIFEST.md`): own1 = 6 m 20 s fixed phone camera 1.48 m high. Court model fails on it → manual point calibration added to M1 (AC-1.4 interim, AC-1.5). Proper footage (camera ≥ 2.5 m, 1080p) to follow later; [OWN] results on own1 are interim.

## Open QC findings (builder: fix these first)
**2026-11-08 — Round 17 review (m2-redesign @ ad00b52): RETURN. The owner has paused this builder; a new builder starts from `docs/HANDOVER_M2.md` (state, root causes, stuck problems, options). The round-16 findings below stay open.**

QC re-ran on ad00b52 (qcwt):
- QC-owned files unchanged against main; ruff check and format clean.
- PANEL at the default, identical to round 16 in every number: crossings 1.0 / 0; crossings@8 0.9997 / 0; end_change 2 px 0.9979 / 0; end_change@8 **0.7447 / 5 switches**; singles 1.0; maxside 2; own1_a 4 ids / **0.821**; own1_b 4 ids / **0.747**.
- One factor on own1 (QC):
  - `l2_loose_insert: true`: 0.891 / 0.862, 4 / 4 ids;
  - plus `l3_chains: true`: 0.905 / 0.862, **7 / 7 ids**.
  - The builder's numbers reproduce.
- Sweep spot-check, hidden seeds 1002, 1014 and 1030:
  - all pass at the default;
  - all fail with `l2_loose_insert: true` ("coach holds an id in 116 / 78 / 77 frames").
  - This confirms why F-M2-56 is switched off.
- Full pytest (qcwt, 15.5 min): **6 failed**, 478 passed, 157 skipped. They are the same six as round 16: same-lane-1.75-s42, cut_feet standard / high, l2_evidence 0.05 / 0.25, test_identity_follows_players_through_an_end_change. I5 hidden-12 passes with F-M2-56 off.
- probe_scaling 108k (idle CPU): roster **58.5 s** (≤ 60 s, met by a small margin), analyze 143.5 s, RSS 961 MB.
- Not re-run: the full sweep (the builder's 598 / 616 is the round-16 table) and P2 / S3 / S4 (the code at the default is result-identical to round 16; the panel and own1 confirm it).
- Not run: the Windows run and the identity visual review. There is no change at the default to review.
- Verdict:
  - F-M2-56 (gate met, but it breaks hidden / I5) and F-M2-57 (7 ids) stay open.
  - Q1 is not met. Q3 and Q4 are not started.
  - probe_scaling is met.
  - The builder's questions Q5–Q10 are open for the next builder and QC (handover §5).

**2026-11-08 — Round 16 review (m2-redesign @ 2be43ae, code 134af83): RETURN. Your numbers reproduce exactly. The own1 coverage loss is decomposed below: it sits in two mechanisms that no step of rounds 12–16 touched. Fix those first (F-M2-56, F-M2-57), under the new rule R16.**

QC re-ran on 2be43ae (qcwt):
- QC-owned files unchanged; ruff clean.
- PANEL reproduced exactly: crossings 1.0 / 0; crossings@8 0.9997 / 0; end_change 2 px 0.9979 / 0; end_change@8 **0.7447 / 5 switches / 4 ids**; singles 1.0; maxside 2; own1_a 4 ids / **0.821**; own1_b 4 ids / **0.747**.
- P2 reproduced exactly: end_change@8 long total 0.160 / 0.255 (pass), motion **0.379 / 0.246** (fail), ordering **0.733**. That ordering is 11 of 15 b with a choice: a term that is right 90 % of the time scores ≤ 11 / 15 with p = 0.056, so the number alone is weak; the mechanism is not (round 15: in every wrongly ordered pair the gap term overrules correct motion). Report the binomial p next to every ordering gate from now on.
- S3 null table reproduced exactly on fresh captures of 134af83 (`s3_null.py`): all 8 splits pass. Note that own1_b's null_p95 is 0.25–0.48: on own1_b the S3 gate has almost no power. The one-SE rule was picked on the gate data (disclosed); it is accepted as a fixed rule from now on. The broadcast run has no different-person samples, so there is no second real clip to check S3 on yet.
- Acceptance list: not met (your list is correct): own1 coverage, end_change@8, P2 long motion / ordering, 6 failing tests, sweep 97.1 %, probe_lowcam, probe_scaling (113.8 s > 60 s, round 9: 46 s).

**Where own1's coverage is lost (QC, new probe `qc/probes/m2/own_loss.py`, reference `qc/fixtures/own/own1_ref_9098077.json`).**
- The target is reachable from these detections: round-5 code 9098077 re-analysed on the same saved detections gives **0.942 / 0.972 with 4 ids**. QC compared it frame by frame with 134af83.
- own1_a: 328 rally frames that 9098077 covers and 134af83 does not (segments 6.7 s 0.7 s, 45.9 s 1.7 s, **49.3 s 4.3 s**, 151.6 s 2.8 s, 182.1 s 1.0 s). own1_b: 235 frames, in two segments: **259.3 s 4.0 s** and **325.3 s 3.8 s**.
- Every unexplained in-court box in a rally frame, by the first layer that drops it (far / near):

  | bucket | own1_a | own1_b |
  |---|---|---|
  | M: not a stage-1 candidate (mostly partial / cut boxes of near players) | 0 / 252 | 0 / 56 |
  | L1: candidate in no tracklet | 6 / 7 | 3 / 3 |
  | **L1-loose: in a loose detection that F-M2-48 gave to nobody** | **32** / 0 | **16** / 3 |
  | **L3: in a person who is not a player in that bin (with or without an id)** | 36 / **101** | **109** / **89** |
  | OUT: in a player bin, no output row (mostly a second box of the same person) | 109 / 6 | 16 / 2 |

**F-M2-56 (blocker, F-M2-48 never fires; first wrong layer L2-loose).**
- Example, own1_a 49.3–54.9 s: B2 (far, behind a near player) has loose boxes at 50.5–51.5 s (3.8, 9.1 m, conf ≈ 0.63) right on his path. 9098077 used them; then its occlusion bridge (≤ 4 s) closed the gap. 134af83 gives them to nobody, the gap stays 5.7 s, and 4.3 s of rally lose B2. Same at own1_a 45.9 s and own1_b 261.2–262.8 s.
- Cause, measured: the rule needs LR ≥ 20 against "nobody" with LR 1, and LR = A · N(x; pred, S) can never reach that. With A = 70 m², end σ 0.35, σv 1.2: the maximum LR is 78 at 0 s from his nearest own sample, 22 at 0.5 s, **7.0 at 1 s**, 1.9 at 2 s (far boxes, σ 0.3: 37 / 17 / 6.4 / 1.8). A box deeper than ~0.5 s inside an occlusion gap is never given, so the mechanism is off exactly where it was built for.
- One factor: `l2_loose_margin_lr` 20 → 1 gives **own1_a 0.821 → 0.891** (4 ids); own1_b unchanged. This is a diagnosis, not the fix.
- Also: when the person's next own sample is far away, the prediction interpolates over the whole gap and the box is never his. own1_b 259.3 s: B2 is pid 5 up to 259.25 s and pid 18 from 268.0 s (two persons, both B2); pid 5's next own sample is at 325 s. Here F-M2-56 needs F-M2-57's chains, which is why margin 1 does not move own1_b.
- The P2 view: "margin 20 against LR 1" is a threshold, not a calibrated log-LR. In round 16 you reported "F-M2-48 moved no panel number" and kept it. A mechanism built to recover frames that recovers none is a finding, not a neutral result.
- **How to fix:**
  - Score a loose detection as an **insertion into a gap** of a person: the shared `link_terms` (motion, gap, appearance, side) for a → loose → b against a → b, plus the stray hypothesis. No second implementation.
  - The stray hypothesis gets a prior, not LR 1. The stray rate (in-court boxes in rally frames, > 1.5 m from every player, in frames where all four players have own samples) is label-free and not selected on the link quantity, so it may be fitted per session (R15). Density 1 / A.
  - Decide by the same rule as L2 (posterior odds > 1 inside the global solve, or the L2 cost with the loose piece as an optional node), not by an extra margin.
  - Gate: the own_loss L1-loose far bucket on own1 goes to ≤ 5 boxes in each run; no panel, sweep or P2 number gets worse; unit test with a far player behind a near one for 5 s with intermittent low-confidence boxes (both seeds of your choice and one QC seed).

**F-M2-57 (blocker, L3 drops short fragments of main players; first wrong layer L3).**
- Example, own1_b 325.3–329.1 s (115 rally frames). L2 left B2 as two persons (pid 18 to 322.3 s, pid 5 again from 325 s) and A2 as several (pids 15 and 19 with the A2 id, 20 and 21 without one). L3 makes neither pid 5 (emission 0.70 in bins 327–329) nor pid 21 (0.68–0.70) a player, so A2 and B2 are both missing. Same at own1_a 6.7 s (pid 0), 182 s (pid 4), 46.8 s and 152.7 s (pid 6).
- Cause: L3 charges every L2 person the flat entry cost `min(l3_min_stint_s, session / 2) · (1 − θ) / 2` = 3.5. A 3-s fragment earns 3 × 0.7 = 2.1, so it is refused. The cost exists against strays and passers-by; a fragment of the player whose slot is vacant pays it too. L4, which could join the fragments, runs after L3 has already dropped them. So every fragment L2 leaves becomes lost coverage before any later layer can repair it.
- This is why own1 moves by ±1 id and ±0.05 with every L2 change in rounds 12–16: each change moves which fragments exist, and L3 drops the short ones.
- **How to fix (ordering, not a threshold):**
  - Build the slot chains **before** L3: the S6 path cover over L2 persons with the shared `link_terms` (after the Q1 fix below, so splits are scored right), producing chains = candidate humans.
  - Run L3 on chains. The flat entry cost then applies to a human (a chain), and a fragment of a chain pays the chain's link evidence, not an entry.
  - L4 names the chains (ids, substitute = new chain as decided on 07/11: a new id).
  - Do not lower `l3_min_stint_s` (QC: 3 s → own1_b 6 ids; 0 s → own1_a 0.706).
  - Gate: the own_loss L3 bucket on own1 holds only persons that are not one of the four players (list them); own1 ids stay 4 / 4; the sweep families with substitutes and coaches do not lose a case.

**Root cause of "fixing one place breaks another" (rounds 12–16), and rule R16.**
- Five rounds of L2 calibration (S2–S5) were each judged by their own gate and by panel deltas. Nobody, QC included, decomposed the failing acceptance number into the layer where it is lost. own1's coverage is lost at F-M2-48 and L3, which those steps never touched. Meanwhile own1's ids swung with each L2 change by luck: the 4 / 4 ids of round 15 rested on a degenerate fit (round-15 finding), so its correct removal looked like a regression.
- **R16, from now on:**
  1. Before each step, run `own_loss.py` on own1_a / own1_b and name the bucket the step targets, with the expected change.
  2. A step is accepted only if its target bucket shrinks, no other bucket grows, and the panel / P2 / sweep do not get worse.
  3. A mechanism that moves no number is investigated before it is kept (why did it not fire?).
  4. A parameter derived on scenegen (R15) is valid only for detector behaviour scenegen reproduces. Before deriving one, check its label-free inputs against own1 (here: position jumps at L1 splits; loose boxes during occlusion). Where scenegen lacks a behaviour, add it to scenegen first.
- Put the own_loss table of both runs in every builder log entry.

**Answers to your six questions:**
1. **Short temperature 3.67 against real splits: an end-position outlier component.** Mixture of the Gaussian end error and a broad component. Its weight and scale are noise parameters: estimate them per session from within-tracklet innovations (the same jump process occurs inside tracklets; label-free and not selected on links, R15). Add box jumps at splits to scenegen at the own1 rate, then re-derive 3.67 on unseen seeds (≥ 100 pairs). Gate: P2 short on all three scenes, and the own1 L1-split joins you listed (own1_a 1→5, 4→7, 7→11) get a positive total log-LR.
2. **Path cover vs greedy: neither as now.** The chain cover moves before L3 (F-M2-57). It uses the shared terms with the Q1 fix. Keep greedy as the default until the chain cover beats it on the own_loss table and the panel.
3. **S5 long-gap ordering: condition the gap model on how the predecessor ended.** The end type (hidden behind a nearer box, as the occlusion bridge tests; at the image edge; in open view) is label-free at the end of a. Derive a gap density per end type on scenegen (≥ 100 pairs each, unseen seeds). Not (a): the gap term is real evidence between candidates. Not (b): a temperature cannot fix a density that is wrong for one subset. Gate as round 15, with the binomial p.
4. **Prior odds: not accepted on 52.** Add a scenegen family with strays and passers-by near players (builder-owned generator) and derive with ≥ 100 new persons (R15).
5. **Sub-bins: closed.** AC-2.3 maxside is 2 on every panel scene and no test fails; reopen only on a failing case.
6. **C3 sample-size rule: accepted.** Mean + 3.1 sd is the normal 0.999 point; keep the rule documented in the config comment.

**Next, in this order (commit and log each step with its own_loss table):**
1. F-M2-56 (loose insertion).
2. Q1 (end-position outlier component; scenegen box jumps; 3.67 re-derived).
3. F-M2-57 (chains before L3).
4. Q3 (gap by end type), Q4 (prior odds with ≥ 100 new persons).
5. The six failing tests, probe_lowcam, probe_scaling (≤ 60 s: the S3 fit runs twice, `_meet` and the robust state fits are 73 % of roster time).
6. Hand-back against the full acceptance list, sweep sharded.

**2026-11-08 — Round 15 review (m2-redesign @ 0e0e5d6): RETURN, continue the series. S4 accepted. S3 and S5 fail their gates, each for one measured cause. Answers to the four questions below. Then S6.**

QC re-ran on 0e0e5d6 (qcwt):
- QC-owned files unchanged.
- PANEL reproduced exactly: crossings 1.0 / 0; crossings@8 0.9997 / 0; end_change 2 px 0.9979 / 0; end_change@8 **0.7352 / 6 switches, 5 ids**; singles 1.0; own1_a 4 ids / 0.886; own1_b 4 ids / **0.747**.
- P2 reproduced exactly (`P2` lines in `/tmp/claude-0/-home-claude/97084937-0916-5f55-b742-fbc5acdf83ca/scratchpad/r16/p2.txt`).

**QC gate correction (my error, the fourth gate of mine that was wrong): "≤ 0.1 in every bin with ≥ 10 pairs" is under-powered.**
- With 10–30 pairs per bin, a perfectly calibrated term exceeds 0.1 by chance. Measured: the null 95 % point is 0.215 for end_change@8 short-gap total cost, and 0.176 for own1_b S3 fold 1 (a perfect LR fails there 28 % of the time).
- New gate, for P2 and S3: **max_err ≤ max(0.1, null_p95)**. null_p95 is the 95 % point of the same measure with labels drawn from the term's own claimed probabilities (what a calibrated term scores at this sample size).
  - Where the sample is large, null_p95 < 0.1 and the 0.1 stays.
  - `qc/probes/m2/p2_terms.py` now prints `cal_total_null_p95` / `cal_motion_null_p95` (main).
  - For S3, `qc/probes/m2/s3_null.py` does the same on your owncap pickles (parity folds and time halves). Report both next to every gate number.
- Under the corrected gate, every round-15 failure that remains is real:

| gate | measured | null_p95 | verdict |
|---|---|---|---|
| S3 own1_a parity fold 0 | 0.149 | 0.079 | **fails** (a calibrated LR exceeds 0.1 here 1 % of the time) |
| S3 own1_a parity 1, time halves | 0.092, 0.031, 0.082 | 0.103, 0.135, 0.080 | pass |
| S3 own1_b parity 0, 1, time halves | 0.100, 0.102, 0.025, 0.177 | 0.177, 0.170, 0.085, 0.194 | pass |
| P2 end_change@8 short, total / motion | 0.113 / 0.125 | 0.215 / 0.165 | pass |
| P2 end_change@8 mid, motion | 0.206 | 0.211 | pass |
| P2 end_change@8 long, total | 0.445 | 0.111 | **fails** |
| P2 end_change@8 long, motion | 0.351 | 0.226 | **fails** (under-confident: right in 100 %, claims ~0.65) |
| P2 crossings@8, end_change 2 px | ≤ 0.059 | — | pass |

**S3: one cause, overfitting.**
- In own1_a fold 0 the sign flips near zero: claimed 0.39 → observed 0.54, claimed 0.61 → observed 0.47.
- PAV on 71 different-person samples makes many small steps, and the steps around the crossing point do not carry over to the other half. The old clipped Gaussian scored 0.091 on the same fold. On the other seven splits the new LR is better: 0.025–0.177 against 0.106–0.382 for the old one.
- How to fix: a smooth monotone LR, with the model chosen per session by K-fold cross-validated log loss on the session's own label-free samples (this is a procedure, not tuning to own1). Candidates:
  - isotonic with a minimum block weight;
  - logistic in h;
  - a monotone spline with ≤ 4 knots.
- Keep the cap.
- Gate: all four parity folds and both time halves at ≤ max(0.1, null_p95).

**S5: one cause, the gap term at long gaps.**
- QC decomposed the 88 end_change@8 long-gap pairs, true gap ≥ 5 s (`r16/decomp.py`):
  - motion favours the true link in **100 %** of them;
  - the gap term favours the other in 64 %;
  - appearance is 0 (no shirts in this scene).
- In all 28 pairs where the total picks the other, the gap term is −5.26 nats against motion +1.69. So the log-normal fitted to short unambiguous gaps overrules correct motion.

**S4: accepted** on your gate numbers: own1 0 end changes; end_change_match found at 2 px and 8 px; sweep seeds 1000–1039 found 36/40, including all 28 decidable scenes. QC re-runs the sweep at hand-back.

**Root cause behind this round's regressions (the same mechanism as round 8, one level up).**
- Every per-session label-free fit that broke (S2 cont_q 64 / move_t 0.35 s and 0.25 / 0.25; S5 gap σ) is fitted on "unambiguous" first-window pairs.
- Those pairs are unambiguous *because* they are short and easy. They are selected on the very quantity being estimated, so long gaps, new moves and new persons are missing from them by construction, and the fit is degenerate or too sharp.
- **Rule R15 (applies to every term from now on):**
  - A parameter may be fitted per session only if label-free samples identify it without that selection. That holds for appearance distances, noise scales, and the body of the gap distribution at short gaps.
  - Everything else is derived on labelled scenegen scenes with unseen seeds, with the seeds and the method written in the config comment:
    - motion regime parameters and temperatures;
    - the prior odds;
    - the long-gap tail.
  - A derived value needs **≥ 100 labelled pairs** per class. The long-gap temperature 3.08 came from 22 pairs: re-derive it with more seeds.

**Answers to your questions:**
1. **Ambiguity cut vs L4: (a).**
   - Build S6 with the cut off. L4 must use the same term implementations as L2: one motion LR, one appearance LR, one side prior, called from both layers. Not a second copy.
   - Then judge the cut on vs off on the acceptance list. Keep it on if both meet acceptance; keep the one that meets it if only one does; report the cut count either way.
2. **S2 session fit: (b).** Fallbacks only. Remove the label-free ML of cont_q, move_t and the motion temperatures (R15). Report the P2 and panel effect.
3. **Prior odds: accepted.** The derived constant P(continuation | a feasible predecessor) is right; your argument holds. Keep reporting the session marginal odds. Re-derive it with ≥ 100 new persons if 19 is all you have (R15).
4. **Gap model: a two-part mixture.**
   - Body: log-normal fitted per session on the short unambiguous pairs (identifiable: the hole / cut process), fallback as now.
   - Tail: a derived broad component (log-uniform on [`l2_long_gap_s`, `max_gap`], or a log-normal fitted on scenegen continuation gaps ≥ 5 s), with its weight derived on unseen scenegen seeds.
   - Gate: end_change@8 long-gap total calibration ≤ max(0.1, null_p95), and long-gap total ordering ≥ 0.9 (motion alone is 1.0 there).

**Clarification of the acceptance list:** "2 px: IDF1 ≥ 0.998" was the 7752fa6 value 0.9979 rounded, and the list also says "nothing worse than 7752fa6". So **≥ 0.9979** is met by 0.9979; anything below it fails.

**Next, in this order, with each step committed and logged as you finish it (so a budget stop loses nothing):**
1. S3 fix.
2. Q2: fallbacks only.
3. S5 gap mixture, plus the long-gap temperature re-derived.
4. S6 as specified (round 8), including F-M2-48 and the side sub-bins.
5. The cut, on vs off.
6. Hand-back: acceptance list, every gate with its null_p95, full pytest, ruff, the sweep, probe_lowcam and probe_scaling.
   - The sweep timed out at about 450 of 640 scenes. Run it sharded by family as parallel background jobs, and merge the tables.
   - P1-attribute every panel move, one factor at a time, as before.

**2026-11-08 — Round 14 note (m2-redesign @ 0c764b0): continue S3 → S6. One correction.**
- QC-owned files are unchanged. The `l2_end_pos_sigma_m` rename and the per-session fit are as asked.
- **Fallback derivations must not use the gate or panel scenes.** `l2_q_fallback` 8 and `l2_move_t_fallback_s` 8 were chosen on the P2 edges of end_change@8, crossings@8 and end_change: the scenes that judge S2. That is tuning to the test, even with a 2 × 2 grid.
  - Re-derive both on scenes from `tests/unit/scenegen.py` with seeds that are not in any test (record the seeds).
  - Keep the value if it comes out the same; if not, take the new one and report the P2 effect.
  - `l2_end_pos_sigma_m` 0.35 is the pre-existing 7752fa6 value, not newly tuned: accepted as a fallback.
  - QC's held-out battery checks generalisation at hand-back.

**2026-11-08 — Round 13 answer (m2-redesign @ 287c988, S2 merged): S2 accepted as a step. Answer to the gate_noise question below. Continue S3 → S6.**

- **QC reproduced on 287c988** (panel from qcwt):
  - 2 px 1.000 / 0.998 / 1.000, 0 switches; crossings@8 0.9997, 0 switches;
  - end_change@8 0.744, 5 switches;
  - own1_a 7 ids 0.814; own1_b 6 ids 0.857.
  - Your gate_noise variant: own1_a **4 ids, 0.882**, end_change@8 unchanged. **But own1_b drops 0.857 → 0.807** (still 6 ids). Your report left this out; report every panel number for each variant.
  - QC-owned files are unchanged.
- **gate_noise answer:** keep it, but as what it really is: end-point error.
  - Rename it to an explicit end/start-position error term (`l2_end_pos_sigma_m`, 0.35 m fallback). Apply it to the end state of a and the start state of b, the samples where boxes are cut, occluded or jumping.
  - Document its derivation in config.
  - Fit it on the S2 cross-gap pairs when a session has ≥ 8 of them; otherwise use the fallback.
  - The own1_b side effect (0.857 → 0.807) goes into the S3–S6 attribution: it is the compensation pattern again, and S3 (appearance) and S5 (decision rule) are the next suspects.
- **First-window pairs are scarce** (0–5 per scene), so every S2 parameter currently runs on its fallback.
  - That is accepted, because a whole-session fit would break I4.
  - But give each fallback (cont_q 8, move_sv 1.2, move_t 8 s, temperature 1) a one-line derivation in config: data, method, value.
- Next: S3 → S4 → S5 → S6 in one go, to acceptance (process as in round 11).

**2026-11-08 — Round 12 answer (m2-redesign @ 8a87b95 = 7752fa6 code; S2 attempt m2-s2-wip @ ba3188a): RETURN. Answer: (b) plus (c). After this, do not stop at S2 again.**

- **QC checked:** QC-owned files are unchanged, and m2-redesign's code still equals 7752fa6.
- **Why the free ML collapses.** Within-tracklet horizons are the wrong sample for gap behaviour.
  - A gap exists because detection was lost: an occlusion, a crossing, a dead ball, an end change or someone leaving.
  - Continuous visible motion is mostly slow and standing, so ML turns "new move" into "stand".
  - The motion model must be fitted on what L2 actually scores: pairs across real gaps.
- **S2 final form:**
  - Keep your fixed-meaning mixture: continue, plus a new move at the session's population σv. Its ordering meets or beats 7752fa6 in every class, and long gaps go 0.067 → 1.000.
  - **(b)** Fit its parameters per session on L2-like pairs: unambiguous cross-gap links from a first pass.
    - Unambiguous means the only candidate within C2 reach on that side, with appearance LR ≥ 20 where descriptors exist.
    - No simulator labels.
    - Fit: the continue process noise, π(g) or move_t, and the move-speed distribution. Then one temperature (scale on the motion log-LR) per gap class, on the same pairs.
    - Keep them in config only as fallbacks, with their derivation.
  - A three-regime predictive (continue / stop / new move) is allowed if it improves the fit on those pairs; it is not required.
  - **(c)** S2's gate is now: ordering ≥ 7752fa6 in every class, measured by QC's P2 probe, plus motion calibration reported. If motion calibration is still > 0.1 after the temperature, record it and go on to S3. The remainder is caught by the total-cost calibration (S5) and by the acceptance list at hand-back, which stay strict.
- **Process (round 11, restated):**
  - Work S2 → S6 in one go, and hand back at acceptance.
  - Stop early only for a question whose answer changes what you build.
  - A failed intermediate number is logged, not a reason to hand back.

**2026-11-08 — Round 11 answer (m2-redesign @ d2d6af0 = 7752fa6 code; S2 attempt m2-s2-wip @ e12ada0): RETURN. Answer: (b) for the gate and (a) for the model. From now on the only gates are decision-level ones.**

- **QC checked:**
  - QC-owned files are unchanged.
  - QC reproduced your P2 lines on e12ada0 exactly (end_change@8 short 0.633 / 0.236, long 0.75 / 0.208; crossings@8 short 0.808 / 0.310).
  - Your feasibility search is convincing: even fitted on the test data, no single Gaussian or Student-t predictive reaches the coverage gate. Human motion over gaps is a two-regime mixture: carry on or stand, against start a new move.
  - QC's round-10 coverage gate asked a single model's marginal predictive to be calibrated, which is stronger than identity linking needs and is not achievable. It is withdrawn. That is the third intermediate gate QC got wrong (round-8 S1 NIS, round-9 per-sample NIS, round-10 coverage).
- **Gate for S2 = (b):** the P2 probe only, on the quantity L2 decides with.
  - Motion-term calibration error ≤ 0.1 in every gap class and bin with ≥ 10 pairs, on end_change_match@8, crossings@8 and end_change_match.
  - Motion ordering not worse than 7752fa6 in any class (short 0.875 / 0.885 / 0.981).
- **Model = (a), recommended:**
  - a two-regime predictive per edge: "continue" (the end state of the recent samples, propagated) with probability 1 − π(g), and "new move" (velocity redrawn from the session's move-speed distribution) with probability π(g);
  - π(g) and the move-speed distribution estimated per session from confirmed tracklets (the same first-window data);
  - the LR is the mixture's density ratio, which stays a proper likelihood.
  - With π(g) → 0 for short gaps, this reproduces the CV behaviour that short gaps need. Do not keep a separate "old CV fit for short gaps" rule: it should come out of π(g).
  - The continue component's end state should come from the last ~1 s (or the robust fit's posterior there), not a whole-tracklet average: round 9 showed a stiff state fit is the end_change@8 failure.
  - Keep from e12ada0 what helps P2: the 4-D velocity LR, capped at the new-person covariance; the robust fit; and `gate_noise` removed.
- **Process from now on (replaces the per-step gates of rounds 8–10):**
  - The gates are only the decision-level probes and the acceptance list:
    - P2 per term (motion, total) for S2 and S5;
    - own1 cross-validated pairwise appearance calibration for S3;
    - the end-change list for S4;
    - own1 ids for S6.
  - Work S2 → S6 without stopping for a QC round between steps.
  - Hand back when the acceptance list is met, or when you hit a genuine question. Ask it in STATUS › Questions and hand back at once, rather than spending the round on a gate you think is wrong.
  - P3 as before: attribute any panel drop one factor at a time and log it.

**2026-11-08 — Round 10 answer (m2-redesign @ 327bbe2 = 8e7d4c9 code; S1 attempt m2-s1b-wip @ 9e7b474): RETURN. Answer to your question: option (b). S1 is closed with no L1 change, and S2 is next.**

- QC checked:
  - QC-owned files are unchanged.
  - m2-redesign product code equals 7752fa6 (only the two repaired unit tests differ).
  - Your own1 finding agrees with QC's round-9 measurement (one-step NIS median 0.24 against χ²₂'s 1.39, while the share above 9 matched χ²). The foot-point error on real footage is a peaked, heavy-tailed mixture: almost no error while the feet are planted, jumps when the box changes. No Gaussian per-sample model fits it, so a Gaussian ML on it shrinks R and fragments L1. QC's round-9 S1 gate (Gaussian NIS quantiles per sample) was the wrong target. QC error, not yours.
- **Decision (b): L1 stays exactly as on 7752fa6.**
  - Gating covariances, the up-only rule, `kalman_q` and `gate_noise_m` in L1 are all unchanged.
  - L1 is not what fails acceptance: round 8 attributed own1's extra ids and the end_change@8 swaps to L2 / L4 terms.
  - Do not merge m2-s1b-wip. Its additions are not adopted for L1:
    - q per speed bin: the still-player q of 0.001–0.05 gives the same stiff-fit failure as round 9's `_fit` q 0.25;
    - the box-size and width-change terms and the soft bins.
  - Those covariates may be used in S2's robust state fit only if they improve S2's held-out gate.
- **S2 (now also covers what L2 receives; round-8 S2 text plus the round-9 changes still apply):**
  - Model: one OU velocity model for the L2 state fits (`_fit`) and the gap prediction (`_meet`), with τ and σv per session. Remove `gate_noise_m` from `_meet`.
  - Robust state fit: down-weight measurement outliers. Use a Student-t or Huber IRLS on the per-sample innovations, with the per-sample covariance taken from `Tracklet.cov` times one per-session scale.
  - Velocity term: the 4-D state LR as in round 8.
  - **Gate on a probability scale, not NIS means.** On held-out tracklets (parameters as used in production) of end_change at 2 and 8 px and own1_a / own1_b, at horizons g = 0.25, 0.5, 1, 2 and 4 s:
    - the share of measurements at t + g inside the predictive 50 % ellipse (χ²₂ 1.386) must be in [45, 55] %;
    - the share inside the 90 % ellipse (χ²₂ 4.605) must be in [85, 95] %.
    - g = 1/30 is not gated, because it is measurement-dominated and heavy-tailed.
  - Plus the P2 motion calibration (≤ 0.1, already on a probability scale) and ordering not worse than baseline.
  - This replaces the round-9 multi-horizon NIS [1.6, 2.4] gate. The acceptance list's S1 item becomes "S1 closed: L1 = 7752fa6".
- Then S3 → S6 as specified. The P3 rule and its round-9 addition stand: if a step passes its own gate and the panel drops, attribute the drop one factor at a time, log it, and continue.

**2026-11-08 — Round 9 review (m2-redesign @ 33ff7ad, S1 attempt on m2-s1-wip @ 3b488cb): RETURN. S1 is re-specified below. QC's round-8 S1 text was wrong in four places: the shared q, the single α, the `gate_noise_m` removal (now in S2) and the gate. S2–S6 from round 8 stay, with the changes listed under "Changes to round 8".**

QC checked the hand-back:
- QC-owned files are unchanged.
- Product code and config on 33ff7ad are identical to 7752fa6, so its panel is round 8's reproduced panel: end_change@8 0.818 / 9 sw; own1_a 6 ids 0.881; own1_b 6 ids 0.857.
- The two test repairs (e5263aa) are correct and strict. QC reproduced the failures on 33ff7ad: `test_cut_feet[standard]`, `[high]`, `test_l2_evidence[0.05]` and `[0.25]`. They stay failing until the code is fixed.
- The report is honest and complete, and not merging S1 was the right call.
- probe_scaling: roster 46.1 s at 108k, within the ≤ 60 s criterion (roster time). It was 10.8–13.8 s in rounds 5–6; say why if it grows again.

**Why S1 made the panel collapse.** QC attribution on 3b488cb, one factor at a time, everything else at 7752fa6 (`r9/s1_flags.diff`, `r9/s1run.py`). Control: all flags back to 7752fa6 on own1_a and own1_b reproduces 6 / 0.881 and 6 / 0.857 exactly.

end_change@8 (session fit α = 2, q = 0.25; `estimate_q` on these tracklets = 4):

| variant | L1 noise scale | `_fit` q | gap q | `gate_noise` in S | IDF1 / switches / coverage / ids |
|---|---|---|---|---|---|
| 7752fa6 | up-only ×4 on cov_px | 25 | 4 | yes | 0.818 / 9 / 0.995 / 4 |
| S1 as built (A) | ×2 on all non-cut cov | 0.25 | 0.25 | no | 0.596 / 23 / 0.983 / 5 |
| scale forced 1 (B) | none | 0.25 | 0.25 | no | 0.569 / 23 / 0.707 / 11 |
| no scaling at all, rest old (D) | none | 25 | 4 | yes | 0.602 / 25 / 0.659 / 13 |
| ML scale, rest old (C) | ×2 on all non-cut cov | 25 | 4 | yes | 0.886 / 12 / 0.995 / 4 |
| C − gate_noise (E) | ×2 | 25 | 4 | no | **0.923 / 10** / 0.995 / 4 |
| E with gap q 0.25 (P) | ×2 | 25 | 0.25 | no | **0.923 / 10** / 0.995 / 4 |
| C with q 0.25 everywhere (F) | ×2 | 0.25 | 0.25 | yes | 0.753 / 18 / 0.995 / 4 |

own1_a (session fit α = 0.022 ≈ 1/45, q = 11.3):

| variant | ids / all-4 | tracklets passed to L2 (≤ 1 s / ≥ 10 s) |
|---|---|---|
| 7752fa6 (= control; the up-only rule does not trigger on own1) | 6 / 0.881 | 82 (11 / 23); own1_b 82 (13 / 13) |
| S1 as built (H) | 8 / **0.410** | **143** (30 / 20) |
| scale 1, S1 q in L2 (I) | 7 / 0.838 | 82 (11 / 23) |
| scale 1, L2 as 7752fa6, no gate_noise (K) | 7 / 0.820 | — |
| as K, with pixel σu 2 / σv 1 px instead of 4 / 4 (L; values picked by hand) | 5 / 0.835 | — |

Causes:

1. **q 0.25 in the L2 state fits (`_fit`) causes the end_change@8 collapse; the gap q does not matter.**
   - P and E differ only in the gap q (0.25 against 4): both give 0.923 / 10.
   - A differs from P only in the `_fit` q: 0.923 → 0.596.
   - Multi-horizon predictive NIS on end_change@8 (`r9/horizon_nis2.py`: fit 2 s, predict g ahead; calibrated = 2 at every g):

     | `_fit` q / predict q | g = 1/30 | 0.25 | 0.5 | 1 | 2 | 4 s |
     |---|---|---|---|---|---|---|
     | 0.25 / 0.25 | 2.63 | 3.26 | 3.85 | **4.19** | 3.43 | 2.27 |
     | 25 / 0.25 | 1.90 | 1.06 | 0.95 | 0.94 | 0.97 | 0.95 |
     | 25 / 4 | 1.89 | 0.96 | 0.76 | 0.61 | 0.47 | 0.32 |
     | 25 / 25 | 1.85 | 0.64 | 0.37 | 0.22 | 0.12 | 0.07 |

   - A one-step ML q (fitted at 33 ms) used in the state fit gives a stiff fit. Its end velocity is close to the tracklet average, and its covariance says that velocity is precise. The fit is over-confident at every horizon, whatever the prediction q.
   - With q 25 in the fit, no prediction q is calibrated at more than one horizon: a white-acceleration (CV) model cannot describe players who turn back.
   - The state-fit model and the gap model are therefore one problem, and it belongs to S2 (OU velocity, `_fit` and `_meet` together). It must not be done in S1. QC's round-8 instruction "use the same q in the state fits and the gap prediction" was wrong for a CV model.
2. **A single isotropic scale under a white-Gaussian model is not the right measurement model.** QC told you "apply α to every candidate covariance".
   - own1 (`r9/speedbins.py`, `r9/tails.py`): the foot-point error, as the residual about a 1-s quadratic in px (u / v), depends on speed and axis:
     - still (< 0.2 m/s, 27 % of samples): 0.91 / 0.23;
     - 0.2–0.7 m/s: 1.64 / 0.47;
     - 0.7–1.5 m/s: 2.03 / 0.77;
     - ≥ 1.5 m/s (3 %): 1.35 / 0.68, so it is not monotone;
     - the config uses 4 / 4.
   - own1 error is also coloured: detrended residual autocorrelation is **0.73** at lag 1, 0.12 at lag 3 and −0.39 at lag 10 (oscillating, likely gait).
   - The simulator's noise is white (lag 1 −0.09) and speed-independent, but anisotropic too: the foot u is the box centre, so σu ≈ σ/√2. At 8 px, u / v = 5.3 / 7.4 px.
   - On ec8 the true variance ratios are therefore about 2 (u) and 4 (v). The isotropic ML scale ×2 on all non-cut covariances lies between them, and it beats the up-only ×4 on cov_px: IDF1 0.818 → 0.886, but switches get worse, 9 → 12.
   - On own1 the ML scale is 1/45. It is likely dominated by the still and correlated samples; this was not tested separately. It shrinks the measurement part of every candidate covariance 6.7× in σ. Result: tracklets 82 → 143, short ones 11 → 30, all-4 0.838 → 0.410.
   - Hand-picked anisotropic pixel noise (L) gives 5 ids / 0.835 against K's 7 / 0.820: direct support for the per-axis model, not a tuned value.
3. **`gate_noise_m` removal belongs to S2.**
   - Removed alone, it helps end_change@8 (C → E: 0.886 / 12 → 0.923 / 10) and hurts own1_a (control → K: 6 / 0.881 → 7 / 0.820).
   - The mechanism on own1 is not explained. The CV fit is not over-confident there: at α 1 and q 2, NIS is 0.27–0.85 at every horizon.
   - Remove it together with the S2 motion model, and attribute the effect.
4. **QC's gate.**
   - The round-8 gate did not say which parameters to test.
   - Your refit-on-half NIS on own1 (1.87) passed. The parameters actually used, fitted on the first window and tested on the rest, gave 0.93 on own1 and 2.38 / 2.82 on the sim, which fail; you reported this.
   - A one-step NIS gate also cannot see L1 fragmentation. The new gate below names the parameters, adds a robust NIS and checks L1 directly.
5. Minor:
   - Use a continuous search (golden section or Brent on log parameters), not a √2 grid.
   - Note that the sim's one-step NIS already has heavy tails under a plain CV filter: P(NIS > 9) is 0.055 at 2 px and 0.040 at 8 px, against 0.011 for χ²₂. Means are inflated by a few samples, hence the trimmed gate below.
   - On the α bases: QC's round-8 table (ec8 1/2, own1 1/32) was fitted on covariances that the old rule had already scaled. Your 2 and 1/45 are on unscaled covariances. They are consistent.

**S1 (re-specified) = F-M2-50: L1 measurement model only.** Nothing in L2 changes in this step: `l2_*`, `_fit` q, `estimate_q` and `gate_noise_m` stay exactly as on 7752fa6.
- **Pixel noise per session:**
  - σu and σv separately, each a function of the tracklet's **filtered** (causal) ground speed. Piecewise-constant over the four speed bins below, or any smooth fit (it need not be monotone);
  - so R is computed per tracklet–candidate pair at gating and update, not once per candidate. `ground_covariances` already takes per-axis σu / σv arrays;
  - cut-ray and side-cut terms keep their own model;
  - keep the `meas_sigma_min_m` floor only if it improves the held-out log-likelihood by ≥ 2 nats.
- **Correlated part:** model it in the L1 filter (state augmentation with a measurement-error state, first or second order: the lag-10 −0.39 needs second order to be reproduced), or show by the gate that it is not needed.
- **L1's own `kalman_q` (8):** fit it jointly with the noise parameters, so that a fixed wrong q is not absorbed into R.
- **Fit:** ML on the L1 filter's own innovations with a continuous search, using confirmed tracklets ≥ 2 s from the first `l2_window_s`.
- **What L2 receives:** `Tracklet.cov[k]` = the total measurement covariance of sample k (white part plus the stationary variance of the correlated part), with the same meaning as today. S2 decides how L2 treats correlation.
- Remove the up-only rule (as you did).
- **Gate S1:**
  - Parameters: the first-window session parameters, exactly as used in production.
  - Test data: the remaining tracklets of the session (not used in the fit).
  - Scenes: end_change at 2 and 8 px, own1_a and own1_b.
  - Criteria, on the L1 filter's own one-step innovations:
    - mean of NIS over samples with NIS ≤ 16 in [1.8, 2.2] in each speed bin with ≥ 200 samples (< 0.2, 0.2–0.7, 0.7–1.5, ≥ 1.5 m/s);
    - NIS median in [1.1, 1.7] (χ²₂: 1.39);
    - P(NIS > 9) ≤ 0.03 (χ²₂: 0.011);
    - innovation autocorrelation |ρ| ≤ 0.15 at lag 1 and lag 3 (lag 10 reported only).
  - L1 no-regression:
    - own1_a tracklets passed to L2 ≤ 86 (82 now), of which ≤ 13 are ≤ 1 s (11 now);
    - own1_b ≤ 86, of which ≤ 15 are ≤ 1 s (82 / 13 now);
    - no new L1 layer failures in the sweep (round 9: L1 7).
  - Report the fitted parameters per scene, and the panel and P2 lines as information.
- **QC's scripts** (`r9/tails.py`, `r9/speedbins.py`, `r9/horizon_nis.py`, `r9/horizon_nis2.py`) read a pickled `(tracklets, q)` from the `S1_DUMP` hook in `r9/s1_flags.diff`. Your gate numbers must come from your own L1 filter's innovations, because QC's scripts use a plain CV filter.

**Changes to round 8:**
- **S2:**
  - The line "τ and σv estimated per session …, plus the S1 α and q" now reads: τ and σv estimated per session (velocity autocorrelation and spread) on tracklets built with the S1 measurement model.
  - S2 now owns `_fit` q / the state-fit model and the gap prediction, as one OU model, plus the removal of `gate_noise_m`.
  - Extra gate: multi-horizon predictive NIS of your fit-plus-prediction in [1.6, 2.4] at g = 1/30, 0.25, 0.5, 1, 2 and 4 s, on held-out tracklets of end_change at 2 and 8 px and own1. Same method as `r9/horizon_nis2.py`, with your model.
- **Acceptance list:** "S1 NIS in [1.8, 2.2], with α and q reported" is replaced by the S1 gate above plus the S2 multi-horizon gate.
- **P3:** the round-8 rule stays: a step is kept when its own gate passes and its P2 numbers improve, and no earlier step's gate or P2 numbers get worse; the panel is information within the series and acceptance at the hand-back. Addition: if a step passes its gate and the panel drops, attribute the drop one factor at a time as in the tables above, record it in the Builder log, and continue with the next step instead of stopping.

**(Still valid except S1, which round 9 above replaces) 2026-11-08 — Round 8 review (m2-redesign @ 7752fa6): RETURN. Work the calibration series S1–S6 below, in order. P2 is now measured by a QC probe, and P3 is revised.**

QC reproduced the builder's numbers:
- ruff is clean; QC-owned files are unchanged;
- pytest: 439 passed, 157 skipped, 4 failed (the same 4);
- panel, identical to the builder's:
  - 2 px: 1.000 / 0.998 / 1.000, 0 switches;
  - crossings@8: 0.9997, 0 switches;
  - end_change@8: 0.818, 9 switches;
  - own1_a 6 ids, 0.881; own1_b 6 ids, 0.857.

What is right and stays:
- the LR form of the motion term, with the cap;
- the side prior as a cost (−log P);
- the nearest-block appearance comparison;
- L4 slots before the main-four choice;
- your vacancy definition (accepted, see answers);
- PANEL lines in the commits, and honest reporting of the regressions.

**Root cause of "fixing one place breaks another" (measured this round).** The L2 decision is a sum of terms compared with a constant (`l2_link_reward` 4). Most terms are not calibrated (S1–S5 below), and today they partly compensate for each other. A change to one term therefore moves decisions that the other, still-wrong terms had been holding in place. QC hit the same pattern four times with its own single-change patches on 7752fa6: each one fixed what it targeted and broke something else.

| QC patch, alone | what it fixed | what got worse |
|---|---|---|
| velocity in the motion LR, with session-q state fits | end_change@8 0.818 / 9 sw → **0.877 / 4 sw**; own1_b 6 → 4 ids; crossings@8 short-gap motion calibration error 0.20 → 0.13 | end_change at 2 px: 0 → 2 switches; own1_a 6 → 7 ids, 0.881 → 0.847; own1_b 0.857 → 0.774 |
| session q in the state fits only | own1_b 6 → 4 ids | end_change@8 0.818 → 0.743; own1_a 0.881 → 0.847; own1_b 0.857 → 0.807 |
| appearance LR clipped at ±6 instead of [−2, +4] | own1_b 6 → 5 ids | own1_b 0.857 → 0.747 |
| OU velocity in every prediction (gap and state fits; fits then fall back to q 2) | end_change@8 long gaps, true continuation cheaper 45 % → 90 % | crossings@8 short-gap calibration error 0.20 → 0.33; end_change@8 0.818 → 0.683, 5 ids |
| velocity + OU gap prediction + session-q fits together | end_change@8 0.818 / 9 → 0.876 / 5; crossings@8 short ordering 0.885 → 1.000 | end_change at 2 px 0 → 2 switches, end_change@8 coverage 0.995 → 0.947; own1_a 7 ids, 0.833; own1_b 5 ids, 0.774 |

So the panel cannot judge one term's fix while the others are still wrong, and my P3 rule (no panel number may get worse on any commit) blocks the real fix; it is revised below. The way out is to calibrate bottom-up, in a fixed order, with each step judged by its own measurement, and only then derive the decision rule.

- **P2 (now measured by QC).** Use `python qc/probes/m2/p2_terms.py end_change_match@8 crossings@8 end_change_match` (QC-owned, on main). It records every L2 edge you evaluate and labels it from the simulator ground truth. For each gap class (short < 1 s, mid 1–5 s, long ≥ 5 s) it reports:
  - ordering: the true immediate predecessor is the cheapest;
  - pairwise calibration of the total cost and of the motion term as log-LRs. For each b, d = cost(other person's a) − cost(true a) is the claimed log-odds; the empirical share must be within 0.1 of sigmoid(d) in every bin with ≥ 10 pairs.
  - Baseline 7752fa6, motion term:
    - short gaps: under-confident. Pairs it calls 60 : 40 are right in 79–98 %. Calibration error 0.20 (crossings@8), 0.26 (end_change@8), 0.41 (end_change at 2 px).
    - long gaps (end_change@8): wrong in direction. Of the pairs where it claims ≥ 55 : 1 for the other person, the true one is right in 80 %. Overall the true continuation is cheaper in only **45 %** of pairs, worse than chance.
  - Your `test_l2_evidence.py` has a bug: `other = _person(rng, 60) - _person(rng, 60)[0] + ...` draws two different people, so the alternative is not 1–3 m away. The bug made the test easier: placed correctly, ordering is 97.3 % at σ 0.05 and 92.7 % at σ 0.25, so both cases fail. Replace the test with assertions on the probe output, or fix it.
- **P3 (revised).**
  - Every commit that touches `track/` still carries its PANEL line (record only).
  - Within the series, a step is kept when its own P2 numbers improve and no earlier step's P2 numbers get worse.
  - At the hand-back the panel must meet the acceptance list and be no worse than 7752fa6 on any number.
  - Run the panel from the checkout under test: its PANEL line now names the package path and HEAD. QC ran it once from main by mistake and got crossings 0.63.

**Calibration series S1–S6 (do in this order; one or more commits per step):**

- **S1 = F-M2-50 (M layer: foot covariances and q are not calibrated).**
  - Evidence: QC jointly fitted, by maximum likelihood, the process noise q and a scale α on the candidate covariances, over confirmed tracklets ≥ 2 s (`/tmp/claude-0/-home-claude/97084937-0916-5f55-b742-fbc5acdf83ca/scratchpad/r9/qr_ml.py`):

    | scene | ML α | ML q (m²/s³) | used now |
    |---|---|---|---|
    | end_change at 2 px | 1/8 | 0.5 | — |
    | end_change at 8 px | 1/2 | 1 | — |
    | own1 | **1/32** | **16** | α = 1, q fallback 2; at α = 1 the NIS is 0.1–0.8 for every q from 0.25 to 64, which is why `estimate_q` falls back |

  - Causes:
    - `meas_sigma_px` 4 plus the floor is a fixed prior;
    - the noise adaptation scales covariances up but never down;
    - `_meet` adds `gate_noise_m`² (0.35 m) to S;
    - the state fits use q = `l2_max_accel_mps2`² = 25. That is a bound used as a spectral density (the same P2 violation fixed in `_meet` last round). It inflates the reported velocity σ to 1.4 / 2.0 m/s (x / y), while the actual rms error at the 12 tracklet ends of the end_change@8 swaps is 0.6 / 1.0 m/s.
  - How to fix:
    - per session, fit (α, q) jointly by ML on confirmed tracklets ≥ 2 s, with α in both directions and separate α for cut and full boxes if their fits differ;
    - apply α to every candidate covariance; use the same q in the state fits and in the gap prediction;
    - remove the up-only rule, and remove the additive `gate_noise_m` from S unless its value is itself fitted.
  - Gate: mean NIS on held-out tracklets (fit on half, test on the other half) in [1.8, 2.2] on end_change at 2 and 8 px and on own1. Report α and q.
- **S2 = F-M2-51 (L2 motion: compare the full state, with mean reversion over long gaps).**
  - Evidence, end_change@8, P1 (`r9/sim_links.py`, `r9/swap_states.py`):
    - 12 wrong links. 6 of them are 3 partner swaps of B1/B2 across 0.53 s gaps at 37.0, 56.6 and 92.5 s. In total cost the swapped pair beats the correct pair by only 0.08, 0.03 and 0.16 nats. Δ is position-only, and the partners are at the same spot at mid-gap.
    - Their velocities differ clearly: at 37.0 s, B1 vx +1.03 and B2 −1.69 (ground truth +0.99 / −1.08).
    - The other 6 are in the end-change walk at 484–489 s near the post, including 2 cross-team links. One of them (+1.44) was taken by the global solve against a −1.72 alternative; attribute these after S1–S4.
    - Over long gaps the 1-s end velocity is extrapolated for g/2 each way while S is capped. The mean drifts away and the capped S makes the miss look certain: that is the 80 % above.
    - own1: white's true link (138→73), 2 m in 2.4 s, gets motion 7.25 and loses.
  - How to fix:
    - Use one motion model for the state fits and for the gap prediction: velocity as an Ornstein–Uhlenbeck process (Singer model), with τ and σv estimated per session from the confirmed tracklets (velocity autocorrelation and spread), plus the S1 α and q.
    - Compare the full 4-D state at mid-gap. The position part stays as now (cap A/(2π)). The velocity part is the conditional N(Δv; S_vp S_pp⁻¹ Δp, S_vv − S_vp S_pp⁻¹ S_pv) against H0 N(v_b; 0, σv² I + P_b,vv), with the conditional covariance capped at the H0 covariance, so long gaps go to LR = 1.
    - QC's patches (`r9/vel_patch.py` + `r9/vel_ou.py`) only approximate this. They use CV state fits with q fallback 2, OU in the gap prediction, and fixed τ 1 s and σv 1.2 m/s. Even so:
      - crossings@8 short gaps: ordering 0.885 → 1.000, calibration error 0.20 → 0.05 total and 0.16 motion;
      - end_change@8 long gaps: motion ordering 0.067 → 0.938.
    - Their panel is mixed (last row of the table) until S3–S5 are done.
  - Gate: P2 probe motion calibration error ≤ 0.1 in every class and scene, and ordering not worse than baseline in any class.
- **S3 = F-M2-54 (L2/L4 appearance LR is clipped and not calibrated).**
  - Evidence: `AppModel.cost` = Gaussian log-ratio clipped to [−2, +4] nats.
    - own1 white: true (138→73) has h = 0.257. Clipped, it earns −2; the session's own Gaussian fit (same 0.285 ± 0.116, different 0.687 ± 0.152) gives −4.25.
    - It loses to a descriptor-less fragment (72→73): 1.66 against 5.65. Tracklets 71 and 72 are a person outside the right sideline (x 7.4–7.7 m). Even unclipped it would cost 3.40 and still lose: the motion term (7.25, S2) decides it, so S3 alone does not fix this case.
    - In L4 the LR saturates at 7.39 for every h ≤ 0.3, so ties go to the first slot.
  - How to fix:
    - an empirical LR from the session's same / different distance samples (as now: same = blocks within a tracklet and across unambiguous short links; different = concurrent tracklets ≥ 1 m apart), for example isotonic or a smoothed histogram on log-odds;
    - cap only at what the sample supports (about log of the number of pairs on the scarce side).
  - Gate: own1 cross-validated calibration (calibrate on half the tracklets, test pairwise on the other half) error ≤ 0.1.
- **S4 = F-M2-53 (side prior: the end-change context is wrong in both directions).**
  - Evidence (`r9/own1_side.py`, `r9/sim_side.py`):
    - own1, which has no end change: a 0.5 s far-side detection hole at 26.0 s counts as "side emptied". So P = 0.5 for any link whose a ends on that side and that spans it. Red's (30→49) link then crosses the net over 28 s with no motion or appearance evidence, cost 2.59 < reward.
    - end_change@8: SideContext finds 0 crossing tracklets and 0 holes. The real end changes are therefore never recognised at 8 px (P = 1/200 on every true end-change link).
    - QC's round-7 wording "everyone gone from his side" was ambiguous; a detection hole is not an emptied side.
  - How to fix: treat the end change as a latent hypothesis per dead ball.
    - Solve the window twice: under H_ec (every present person may change side, P(cross) ≈ 1) and under H_no (P(cross) = `l2_cross_p`).
    - Take the hypothesis with the lower total cost plus −log prior. Prior = expected games per session ÷ dead balls, in config with its derivation.
    - Report the dead balls taken as end changes.
  - Gate: own1 0 end changes; every simulator end change found at 2 and 8 px (end_change_match and the end_change sweep family).
- **S5 = F-M2-52 (L2 decision: the reward and the gap cost are not likelihoods, and ambiguous links are made).**
  - Evidence, own1 (30→49): 13 candidate predecessors from 3 different people (red, tank, black) lie within 0.61 nats (2.25–2.86). The solver takes red's at 2.59, against no evidence for any of them.
  - Cause:
    - `l2_link_reward` 4 is constant prior odds of e⁴ for "continuation" over "new person";
    - `log1p(g/5)` is not derived from anything.
  - How to fix:
    - First pass with only unambiguous links. From it, estimate per session (1) the log prior odds that a tracklet start continues someone rather than being a new person, and (2) the gap distribution of continuations. These replace the reward and log1p.
    - Ambiguity rule after the global solve: a link stands only if it beats the best alternative for b (another predecessor, or new person) and for a (another successor, or end) by ≥ log 20. Otherwise it is cut and reported, and L4 decides with appearance.
  - Gate: P2 probe total-cost calibration error ≤ 0.1 in every class; number of cut links reported.
- **S6 = F-M2-55 (L4) + F-M2-48 + side sub-bins.**
  - Evidence (`r9/own1_ids.py`, `r9/own1_overlap.py`, `r9/own1_edges.py`): own1_a has 6 ids because of two overlap vetoes, each caused by one wrong L2 fragment.
    - White = pid 2 (0–98.8 s) + pid 7 (96.5–199 s), h = 0.07. The veto comes from tid 71 (x 7.55, 39 samples, 0 descriptors), linked into pid 7 at 96.5–97.7 s.
    - Red = pid 1 + pid 4 + pid 8, h 0.09–0.12. The veto comes from tid 49 (near side, y −0.67, 1 s, 0 descriptors), linked into red's pid 1 by the S4 error.
  - How to fix:
    - S2–S5 remove both causes (white: the S2 motion over-confidence plus the missing ambiguity rule; red: the S4 false end change).
    - In addition, a person pair with appearance LR ≥ 20 that overlaps only through descriptor-less fragments ≤ 2 s is an invariant violation (report it in `tracking.invariants`, and test it). Detach the fragment; do not veto the slot.
    - L4 slot joining must also use the side prior and the motion LR for short gaps, and the team-level path cover as specified, not greedy with first-slot ties.
  - F-M2-48 (per-frame loose assignment with LR margin 20) and the side-pure sub-bins with side −2 deleted (AC-2.3 answer, round 7) are still open.
  - Gate: own1_a and own1_b 4 ids.

**Other findings:**
- **test_cut_feet calibration check was weakened (CLAUDE.md hard rule).**
  - The criterion is "85–95 % of |err| ≤ 1.645 σ".
  - In 2-D, that is Mahalanobis length ≤ √χ²₂(0.90) = 2.146 in 85–95 % of cases. The test uses ≤ 1.645·√2 = 2.326 with a band of 0.80–0.99. Restore it.
- **Standard-camera p90 0.45 m: 0.4 is reachable.**
  - A simple Bayes estimator gives p90 **0.34 m** (standard), 0.21 m (high) and 0.67 m (low, single frame) (`r9/cut_oracle.py`). It uses the test's seed, filter, height and width priors and 4 px noise, a flat location prior and the posterior mean.
  - Yours is about 32 % above it. That estimator uses the top, centre and width of the box plus the constraint that the feet are below the frame (a truncation). Check that yours uses all of them.
  - The criterion stays.
- **QC corrections (my errors):**
  - (1) **The low-camera "A1 still at the baseline" probe teleported A1 3.9 m in one frame** at 12 s, and the reach constraint C2 rightly refused the link. I fixed the probe (a 2 s walk). A1 now has 1768/1800 rows, the same as in the probe's normal scene (1768/1800). This item is closed; it was never a builder defect.
  - (2) P3 as written blocked correct fixes (revised above).
  - (3) Round-7 F-M2-45 left velocity out because the panel coverage dropped. That was the wrong criterion: the drop was the compensation effect.
  - (4) The F-M2-46 wording was ambiguous (S4).
  - (5) The F-M2-49 rule "vacant = no time overlap" broke acceptance. Your definition is accepted.

**Answers to the builder's questions:**
- F-M2-45 against the ratchet: keeping it was right; P3 is revised.
- F-M2-49 vacancy: accepted. Vacancy = "no member seen ≥ 0.3 s apart (> 1 m) at the same time", plus the reach constraint C2 for gaps < `l2_long_gap_s`.
- test_cut_feet standard camera: 0.4 stays (oracle 0.34). Restore the calibration check.
- P2 at 8 px, 97.7 %: the test is wrong, and the bug made it easier (see P2). Over long gaps motion can order once the gap prediction mean-reverts: in QC's patch the motion ordering at long gaps (end_change@8) goes 0.067 → 0.938.

**Acceptance for the next hand-back** (on the final commit):
- full pytest and ruff pass;
- P2 probe on end_change_match@8, crossings@8 and end_change_match: total and motion calibration max error ≤ 0.1 in every class with ≥ 10 pairs; paste the `P2` lines in STATUS;
- S1 NIS in [1.8, 2.2], with α and q reported for end_change at 2 and 8 px and own1; S3 own1 appearance calibration error ≤ 0.1; S4 end-change list;
- panel:
  - 2 px: IDF1 ≥ 0.998, 0 switches;
  - crossings@8: IDF1 ≥ 0.99, 0 switches;
  - end_change@8: ≤ 4 switches, IDF1 ≥ 0.891;
  - maxside ≤ 2;
  - own1_a and own1_b: 4 ids each, all-4 coverage ≥ 0.942 / 0.972;
  - nothing worse than 7752fa6;
- sweep (≥ 40 per family): 100 % of decidable scenes, with the layer table;
- probe_lowcam (fixed): no case below the normal scene's rows; probe_scaling ≤ 60 s;
- still open from round 7: I5 handover-14 (now passes, keep it); held-out END −1.8/−0.5 s9, COACH leave 450/600, SAMELANE −1.75 s42 (= the failing acceptance test);
- QC experiment scripts are under `/tmp/claude-0/-home-claude/97084937-0916-5f55-b742-fbc5acdf83ca/scratchpad/r9/` (readable from your worktree, not in the repo).

(History) **2026-11-07 — Round 7 review (m2-redesign @ 085e0d1): RETURN. Fix F-M2-45..49 with the method given. Process rules P2 and P3 apply from the first commit.**

QC reproduced the builder's numbers:
- pytest: 436 passed, 157 skipped, 4 failed (the same 4); ruff is clean.
- crossings@8: IDF1 0.822, 3 switches. end_change_match@8: IDF1 0.682, 14 switches, and **maxside = 3 (AC-2.3 broken at 8 px)**.
- own1_a: 7 ids; all 4 present in 0.663 of rally frames.
- QC held-out battery: 65/69 pass (Phase B: 62/69).

What is right and stays:
- the four Phase-B mechanisms are gone;
- positions are final in L1;
- the joint L3 solve and per-session appearance calibration;
- loose detections are not L2 nodes;
- P1 attribution and the sweep layer table;
- 2 px is perfect (crossings 1.000, end_change 0.998, singles 1.000).

**Root cause of "fixed one place, broke another" (this round):** the deleted mechanisms were replaced by terms that are not proper evidence. Information they carried was lost without anyone measuring the loss:
- (1) The motion cost is not a likelihood.
- (2) The net-side prior vanishes after 5 s.
- (3) Appearance is compared against a chain mean that absorbs every wrong link.
- (4) Cut boxes lost their descriptors. QC's own F-M2-38 wording ("no descriptors from border-cut boxes") was too absolute; this is corrected below.
- (5) L4 gives every unlinked fragment a new id.

8 px and own1 were measured only at the end, and the sweep at an intermediate commit, so nothing showed the losses while they were made. P2 and P3 close both gaps.

- **P2 (evidence terms).** Every cost or score term is a calibrated log-likelihood ratio against an explicit alternative. Bounds (max speed, max acceleration) live only in hard constraints, never as the scale of a cost. Each term gets a unit test on labelled simulator pairs at 2 px and 8 px, with short (< 1 s) and long (5–60 s) gaps:
  - (i) the true continuation is cheaper than every alternative in ≥ 99 % of cases;
  - (ii) calibration: per LR bin, the empirical same-person fraction is within ±0.1 of LR/(1+LR).
- **P3 (ratchet).** Before every commit that touches `pickleball_analysis/track/`, run `python qc/probes/m2/panel.py --own runs/own1_a runs/own1_b` (QC-owned, on main). Paste its `PANEL` line into the commit message body. A commit that makes any panel number worse is not kept: fix it or revert it before the next change. The final sweep runs on the hand-back commit.

- **F-M2-45 (blocker, L2 motion likelihood).**
  - Evidence: crossings@8 wrong links at 42.9 s and 64.1 s.
    - A 21.6 s gap gets meet = 0.07–0.28, while the true 0.53 s continuation gets 2.0–3.1 and loses.
    - end_change@8 shows the same pattern: wrong 0.00–0.07, right 0.5–1.3.
    - own1: a near player at Y −1.2 m is linked to a far player at Y 10 m across a 2.8 s gap, cost −0.42.
  - Cause (`persons._meet` / `edge_cost`), three errors:
    - the cost is ½ Mahalanobis² with no ½·log det(2πS) term, so a vaguer prediction is always cheaper;
    - q = `l2_max_accel_mps2`² = 25 m²/s³ uses a bound as a spectral density, so S grows as ~25·g³;
    - the crossing branch is normalised by `max_speed`·g, so any reachable crossing is almost free.
  - How to fix:
    - Motion cost = −log[p(b | a) / p_new(b)].
      - p(b | a) = N(Δ; 0, S) with Δ and S as now at mid-gap.
      - S's eigenvalues are capped at A/(2π): a link is never more likely than "anywhere in the play area" (A ≈ 70 m² per side).
      - p_new = 1/A.
    - Estimate q per session from confirmed tracklets ≥ 2 s: choose q so that their mean NIS = 2. Fallback 2 m²/s³, in config.
    - The crossing branch uses the same formula on the walk path round the post (Δ = walk distance − predicted travel along it).
    - C2 keeps the bounds unchanged.
  - QC experiment (this patch only, persons._meet replaced):
    - crossings@8: 0.822 / 3 sw → **0.9997 / 0 sw, coverage 1.000**, identical at q = 1, 2, 4;
    - crossings at 2 px: 1.000; end_change_match at 2 px: 0.998 (no regression);
    - end_change@8: 0.682 / 14 → 0.759 / 10, maxside 2;
    - own1_a: 0.663 → 0.694.
    - Patch: `/tmp/claude-0/-home-claude/97084937-0916-5f55-b742-fbc5acdf83ca/scratchpad/r8/lr_exp.py` (readable from your worktree; not in the repo).
  - QC also tried velocity as a separate independent LR term: switches 10 → 6, but coverage 0.995 → 0.935. Not prescribed. If velocity goes in, use the joint 4-D Gaussian with cross-covariance and keep it only if the panel improves.
- **F-M2-46 (blocker, L2 side-of-net prior).**
  - Evidence: own1 has no end change, yet after the F-M2-45 patch there are still 12 cross-net links (gaps 5–65 s).
  - Cause: `l2_net_cost` is added only when g < `l2_long_gap_s`, so crossing the net is free after 5 s.
  - How to fix: a prior −log P(person changes side between two sightings), from the context of the dead ball between them.
    - **End-change dead ball:** ≥ 2 confirmed tracklets cross the net inside it, or every person seen on both sides before it is gone from his side during it. P(cross) = 0.5.
    - **Otherwise:** P(cross) = 1/200 (cost ≈ 5.3), in config with its derivation.
  - QC experiment (F-M2-45 + a flat 3.0 for cross-net links with g ≥ 5 s + F-M2-47 local appearance): own1_a 0.694 → **0.870**. The end-change context is needed so that the end_change families stay at 100 %.
- **F-M2-47 (blocker, L2 appearance).**
  - Evidence on own1, distances on local 40-descriptor blocks for the session:
    - same person: median 0.32, p90 0.46;
    - different people across the net: median 0.75, p1 0.33.
    - On the wrong cross-net links, the chain mean gives h = 0.23–0.31 where local blocks give 0.29–0.49 (e.g. 0.233 vs 0.461, 0.274 vs 0.494).
    - Near players have no descriptor in 18–24 % of samples (border-cut boxes).
  - Cause: `chain_app` is a running mean over the whole path. After one wrong link it is a blend that resembles everybody. And cut boxes have no descriptor at all.
  - How to fix:
    - Compare b's head block with the **nearest-in-time block on the path** (the predecessor's last `l2_head_descriptors`), never the chain mean.
    - Calibrate same / different on local blocks:
      - same = across short unambiguous gaps (< 1 s, motion LR strong) plus within-tracklet blocks;
      - different = concurrent tracklets ≥ 1 m apart.
    - QC correction to F-M2-38: give a cut box a descriptor of what is visible, as **body bands placed from the head row** (head + torso, legs). Compare only bands present in both boxes, and calibrate per band set.
    - QC tested putting whole-box descriptors back on cut boxes: no gain (0.870 → 0.851). The band descriptor is therefore not proven yet. Keep it only if the panel shows it helps.
- **F-M2-48 (L2 loose detections).**
  - Evidence: wrong person's samples given out — 39 at crossings@8 and 131 at end_change@8. Switching the assignment off changes IDF1 by < 0.001. The cost is wrong rows, not identity.
  - Cause: `_give_loose` only considers persons with samples ≤ 1 s on both sides; the person in the gap is not a candidate. Nothing stops a person taking a second box in a frame where he already has one.
  - How to fix:
    - Per frame, an assignment between loose boxes and every person alive, predicted from his path with covariance (including persons in a gap).
    - ≤ 1 box per person per frame; a person who already has his own box in that frame is excluded.
    - Accept only if the best hypothesis beats the second-best and "nobody" by LR ≥ 20; otherwise drop the box.
- **F-M2-49 (blocker, L4: one person has two ids; SPEC §5.4).**
  - Evidence: own1 after the F-M2-45/46/47 patch has 8 ids (A1–A4, B1–B4) for 4 people, and descriptors are present on 70–85 % of their samples.
  - SPEC §5.4 says: "A player who leaves and comes back keeps his id … one person never has two." Owner decision (07/11): a substitute gets his own id and metrics.
  - Cause: `assign_ids` gives every person beyond the main 4 the next number. There is no re-identification of a team's fragments.
  - How to fix: L4 assigns each player-person fragment of a team to a roster slot, with the same min-cost path-cover solver at team level.
    - A fragment may join slot s only while s is vacant (no time overlap).
    - Cost = −LR(appearance: fragment's head block vs the slot's nearest block, F-M2-47), + motion LR when the gap is < `l2_long_gap_s`.
    - A **new slot (substitute)** is made only when appearance says "different" (LR < 1/20) or both slots are occupied.
    - Without appearance on either side: join the vacant slot if the gap ≤ `l2_blind_gap_s`; otherwise new id + "possible returning player" warning (C4 unchanged).
    - The substitution acceptance tests (`test_rotation_substitute_gets_his_own_id_and_the_player_who_returns_keeps_his` and the substitute case at line 727) must keep passing.

**Answers to the builder's questions:**
- **AC-2.3 stays as written.** It counts output rows per side by their reported y, which is what the user sees, and it already fails at 8 px (maxside 3).
  - Delete the "beside the court at the net counts on both sides" rule (side −2). It can take a slot away from a real player on the other side.
  - Instead, split a person's 1 s bin into side-pure sub-bins at the frame where his reported y crosses the net. Each output row inherits its sub-bin's side, so the cap in the joint solve and the test use the same definition.
- **Cut-box p90.** Single-frame p90 ≤ 0.4 m is not physically reachable on the low camera.
  - The head ray of a 1.48 m camera is almost parallel to the ground, so the height prior carries almost no depth information. The width prior alone gives ~14 % relative depth error (0.10 / 0.7), about 0.45–0.55 m p90 at 3–4 m.
  - New criteria for `test_cut_feet`:
    - every camera: |bias| ≤ 0.15 m, and the reported σ is calibrated (85–95 % of |err| ≤ 1.645 σ);
    - standard and high cameras: single-frame p90 ≤ 0.4 m;
    - low camera: tracked rows p90 ≤ 0.4 m.
  - Do not narrow the width prior to make it pass.

**Still open after the fixes (attribute with P1 once F-M2-45..49 are in):**
- I5 `handover-14`;
- the low-camera "A1 still at baseline" probe (1440/1800 rows);
- the 20 sweep failures. For the 10 "L4" ones, add the `plan_segments` row-drop check you proposed.
- held-out: END −1.8/−0.5 seed 9 (nL 0 %); COACH leave 450 / 600 (worst id purity 82 % / 76 %); SAMELANE −1.75 seed 42 (= the failing Round-7 test).

**Acceptance for the next hand-back:**
- full pytest and ruff pass;
- panel on the hand-back commit:
  - 2 px: all IDF1 ≥ 0.998, 0 switches;
  - crossings@8: IDF1 ≥ 0.99, 0 switches;
  - end_change@8: ≤ 4 switches and IDF1 ≥ 0.891;
  - maxside ≤ 2 everywhere;
  - own1_a and own1_b: 4 ids each, all-4 coverage ≥ 0.942 / 0.972;
- sweep (≥ 40 per family) at 100 % of decidable scenes, with the layer table, on the final commit;
- low-camera probe 1800/1800 rows; probe_scaling ≤ 60 s;
- the P2 unit tests for every evidence term;
- the panel line of every commit in its message.

(History) **2026-11-07 — Phase B review (m2-redesign @ 9cbc20c): RETURN. Fix F-M2-35..40 and G1–G3 at the layer named, with the method given; follow the process rule P1 first.**
What is right and stays:
- the L1–L4 split, the global path cover, hard C1/C2, per-person emission + Viterbi, ids by playing time, `tracking.invariants`;
- the roster is deleted, there are 25 keys, the identity step takes 8.8 s at 108k frames;
- QC acceptance passes, and 41 of QC's 47 held-out cases pass, including the families of F-M2-29..33 and the 1 s same-shirt handover that failed in round 6.

Why it is not done:
- the sweep is 502/560;
- 8 px and own1 are worse than round 5;
- 6 QC held-out cases that passed on 4dbe77d now fail. QC moved them, plus the low-camera cases, into 9 new acceptance tests (Round 7 section of `test_m2_robustness.py`). **All 9 pass on round-6 code 4dbe77d, so they are achievable;** 7 fail on 9cbc20c.

QC attributed the failing scenes layer by layer, asking for each one:
- Is each L2 person pure?
- Given pure persons, are the L3 roles right?
- Are the L4 ids consistent with the roles?
- Is the measured position right?

None of the failures is the "rule tuned to one geometry" kind. Each has one cause at one layer:

- **P1 (process — do this before any fix): first-wrong-layer attribution in the sweep.** For every failing scene, `sweep` must print the first layer that is wrong:
  - **M** measurement: a person's foot points are off his true path by more than 3σ for > 10 % of a bin;
  - **L1** a tracklet follows two people;
  - **L2** a person holds two people's tracklets, or one person is split although a feasible link existed;
  - **L3** a pure person gets the wrong role;
  - **L4** the roles are right but the ids are wrong.

  Fix only at that layer. Never compensate downstream: no L3 rule for an M error, no L2 rule for an L1 error. Report the per-family table of first-wrong-layer counts with every hand-back. Four mechanisms in Phase B were added to make numbers pass without this attribution:
  - the ambiguity hold and resume;
  - path-level re-solve by dropping the last link;
  - the velocity-continuity term;
  - the per-frame output cap.

  F-M2-36, -37 and -39 below replace them. Delete each one when its replacement lands.
- **F-M2-35 (blocker, layer M; drink_break, drill_behind; repro `test_low_camera_coach_behind_the_near_baseline_with_feet_below_the_frame_is_not_a_player[1.0]`: the coach's pseudo-feet in the court make him player-like and push the real A2 to **A3**).** A box cut by the image bottom gets a foot point that is 0.3–2.5 m too far into the court.
  - In `candidates.py`, `cut_box_ray` (~131) and `ray_point` (~159), the estimate is `clip(cut_offset_m, d_min, d_max)`. That is a fixed 0.4 m below the frame, or the near end of the head-consistent range, i.e. a person 2.05 m tall (`cut_person_height_m` [1.35, 2.05]).
  - `refine_cut_depths` only helps people who also show their feet on ≥ 15 frames, and a coach behind the baseline never does.
  - Measured on the sweep's own scenes:
    - high camera (bottom row at Y −0.81): a coach pacing at Y −1.51 is measured at −1.21, which makes him a drill player: drill_behind 1001, drink_break 1018;
    - low camera (bottom row at Y 1.25): a coach at −1.88 is measured at +0.17, inside the court: drink_break 1013 (he gets A1, nR becomes A3), drill_behind 1013;
    - the near drill pair 0.4–0.7 m behind the baseline is measured 1.2–1.6 m into the court (drill_behind 1028/1013: "covered 0 %").
  - L2 was pure in all of these cases. **How to fix:**
    - The point estimate is the maximum-likelihood position on the ray under a height prior (adult players: mean 1.75 m, σ 0.08 m; new keys in m and σ). The along-ray covariance comes from that prior (not a fixed 0.6 m), fused with a box-width prior (population shoulder-width mean and σ) when the person has no visible-feet frames. The per-person width constant replaces the population prior only once it is learned.
    - L3 must use these covariances. A cut sample with σ 1 m is weak evidence; it is not a point at the frame bottom.
    - Unit test for the standard, high and low cameras: a person standing at Y −3…+1, cut at the bottom → bias ≤ 0.15 m, p90 error ≤ 0.4 m.
    - Generator family `cut_behind`: a coach 1.5–2.5 m behind and drill players 0.3–0.9 m behind the near baseline, on all three cameras.
- **F-M2-36 (blocker, layers L1/L2; end_change, crossings@8, dup_overlap@8; repro `test_end_change_keeps_every_identity_whatever_the_noise_seed[*]`, 3 cases, all with distinct shirts; a duplicate box 0.2 m off fR also splits him into B2 + B3).** Fragments of 1–30 frames that L1 produces at an ambiguity are mandatory L2 chain nodes, with a constant reward for every link. A chain that ends on such a fragment continues from the fragment's mixed, noisy endpoint, so the true continuation fails C2 or costs more than K.
  - Example, END −1.3/−1.75 seed 11: nL's person ends with tracklets 9 and 10, which are 1–21 frames of mixed nL/nR samples. His game-2 tracklet (2.3 s later) is never linked and becomes A3, so nL has 2 ids and 0 % in game 2.
  - The hold makes it worse (reviewer `l1_probe`, reproduced: two people standing 0.6 m apart at σ 0.15 m → both covered 66 % of frames; 0.5 m → 29 %; 0.3 m at σ 0.10 → 15 %; the hold re-triggers after every restart): while two people are within 0.7 m, nothing new starts for up to 1 s. That throws away exactly the frames that show there are two people (substitution 1007: visible together 1.7 s at 0.42 m, still merged).
  - At 8 px the same mechanism chains junk boxes into a real person (builder's own crossings@8 analysis).
  - **How to fix:**
    - (a) L1 confirms a tracklet only after `l1_confirm_s` (seconds, config). Unconfirmed fragments and ambiguity-time boxes are kept as *loose detections*, not L2 nodes.
    - (b) L2 links confirmed tracklets only. Edges may bridge over any number of loose detections.
    - (c) The edge cost is one gap-aware likelihood: run the CV Kalman forward from a's filtered end state (over its last ≥ 1 s, with its covariance) and backward from b's start state, using process noise from `l2_max_accel_mps2`. The cost is the Mahalanobis distance where the two meet, plus log1p(gap) and the appearance term. This replaces the miss/walk/velocity terms and their constants.
    - (d) After L2, each loose detection goes to the person whose smoothed trajectory explains it within noise, if exactly one does; otherwise to no one, and it outputs no row.
    - Then delete the hold/resume and the velocity term.
    - Families: end changes in the same lane / lanes 1–2.5 m with no shirts; partners passing 0.4–0.7 m apart; 8 px with stray boxes.
- **F-M2-37 (blocker, layer L2; part of substitution).** The path-level C3 check removes the link where the conflict shows (`_path_conflicts` → `(a, b)` at b), not the wrong one. A conflict between evidence X (earlier) and Y (at b) means one of the links on the chain between X and Y is wrong, often the walk-on link several nodes back. **How to fix:**
  - For each conflict, re-solve the window once for each link on that X…Y chain with that link forbidden, and keep the cheapest feasible solution. This is exact for one conflict, and the chains are short. Alternatively, solve the window as an ILP with a no-good cut over the chain.
  - Test: S grey and nR shirted, S walking on 0–2 s before nR has gone, through descriptor-less frames where their boxes overlap.
- **F-M2-38 (blocker, layer L2/appearance; own1 6 ids, coverage 0.919 / 0.858 vs 0.942 / 0.972 in round 5; reproduced by QC from the saved detections).**
  - Within one game with no other group in view, A2 is split into A3 at 101–143 s: A2 ends at frame 2964 at (5.49, −0.21), with its box at the bottom-right image corner; A3 starts at 3036 at (6.14, 1.17) and ends at 4288 at (3.94, 4.32); A2 resumes at 4300 at (4.18, 4.79). Both short links were refused, and A2 was instead linked over 44 s.
  - The same happens for B1 → B3 (frames 5369–5992), for A1 → A3 and for B1 → B3 in part b.
  - Cause: `person_descriptor` is computed on boxes cut by the image border (the shirt/shorts layout of a half-body), and C3 is a hard Hellinger threshold. `l2_app_max` was raised to 0.5 by hand because the same person differed by up to 0.45 on own1.
  - **How to fix:**
    - No descriptor from a box cut by any image border (as for overlapping boxes).
    - Calibrate appearance per session without labels: the same-person distribution from descriptor pairs within long confirmed tracklets ≥ 10 s apart, and the different-person distribution from pairs of tracklets visible at the same time.
    - C3 rejects only above a high quantile of the same-person distribution (e.g. 99.9 %). Elsewhere appearance is a log-likelihood-ratio cost.
    - Remove the 0.5 hand-tuning. Target on own1: 4 ids in 0–330 s and coverage ≥ round 5.
- **F-M2-39 (blocker, layers L3/L4; repro `test_person_pacing_just_behind_the_baseline_without_rallies_is_not_a_player[*]` and the coach test above; drink_break 1013).** The side cap is not part of the L3 solution:
  - each person's Viterbi runs alone;
  - `assign_ids` picks the main four by *uncapped* player bins;
  - `_team_cap` and the per-frame output cap then trim rows.

  So someone who is player-like all session but loses the slot can outrank the real player. LATE noball: "other" (0.6 m behind, no rallies) gets A2 and the arriving nR gets A3. DRINK: the coach gets A2 and nL comes back as A4. This also breaks rule 4 of the brief ("nothing may cut rows after the solver"). **How to fix:**
  - Solve roles per side jointly: one Viterbi per side over the joint state "which ≤ 2 of the persons present on that side are players" (≤ 16 states with 5 present).
  - Score = Σ emissions − switch costs, with the R6 rank as a tiny tie-break cost, and side per bin, so walking round a post is handled.
  - L4 counts the capped roles. Delete `_team_cap` and `cap_per_side` on output rows.
  - Independent reviewer, reproduced by QC:
    - (i) `cap_per_side` decides the side from the smoothed y against the net line with no noise. end_change seed 5: 45 rows (1.5 s) of A2 are deleted while he is 2.8 m past the net, because A1's y is 6.739, 3 cm over the line.
    - (ii) warmup_coach seed 5: A3 has 16 L3 player bins, 0 after `_team_cap` and 0 rows, but still holds an id.
    - (iii) the rank key's stint end is clipped to the window, so with three people playing on for 180 s the person who loses the slot changes at window boundaries: bins 0–29, 30–119, 120–179. The rows switch on and off in 30 s blocks.
  - The joint per-side solve removes all three. The side per bin must be noise-aware, using the same test as `walk_distance`.
  - I3 must be counted on the L3 solution. Counted after an output cap it is 0 by construction.
- **F-M2-40 (blocker, layer L3, against SPEC §5.4).** Two defects in the emission:
  - (a) It credits behind/beside play during dead balls: (1 + r)/2 gives +0.19 for an active person 0.3–1.1 m behind with no rally. SPEC says just behind/beside counts *during rallies*. Use e = max(p_in, w·a·r) − θ; the switching cost carries players through dead balls. With no rallies at all, only in-court presence makes a player (held-out LATE noball).
  - (b) R8 is not implemented: w uses sharp logistic edges (0.05 m) on the bin median and ignores σ. Use w = Φ((edge − d)/σ_med), the same way as p_in.
  - SPEC gap: SPEC names 0.3–0.9 m (player) and 1.5 m (coach). QC fixes the boundary at **1.2 m behind** and **0.15 m beside** (SPEC amended). QC's held-out DRINK coach at 1.3 m is a boundary case and is not counted against you.
- **F-M2-41 (blocker, layer L3; regression from round 6; repro `test_player_waiting_still_on_the_baseline_from_the_start_is_tracked_from_the_start[1.0]` (A1 7 % of the first 10 s) and `qc/probes/m2/probe_lowcam.py`).** Players who are on court from t = 0 but do not move at first get no rows until they do.
  - Low camera, A1 standing still at the baseline for the first 12 s: rows 1440/1800, starting at frame 360, at bottom_y −0.3, 1.0 and 2.0 (round 6: 1800/1800). A2 waiting outside the sideline for 8 s: 1448/1800.
  - Cause: `viterbi(e, state0=0, …)` makes the first stint at the session start pay a switch cost (3.5). A server standing on the baseline has p_in ≈ 0.5, i.e. +0.2 per bin, and only pays that back after ~18 s.
  - **How to fix:** a neutral start (no switch cost into the first state of the session or of a person's first bin). Include "server still on the baseline from t = 0" in the generator.
- **F-M2-42 (blocker, layer L1/L2; reviewer, reproduced by QC; R2 not as specified).** `_same_person_overlap` (`persons.py` ~147-162) accepts an overlap ≤ 1.0 s when every pair is within noise + kσ and the mean offset ≤ 0.5 tol. There is no consistent-offset test, and the merge lives in L2 although the brief puts it in L1 only.
  - A coach standing still with a player 0.20 / 0.25 / 0.30 m beside him for 0.9 s (σ 0.08 m) → **one person**; at 0.35 m → two.
  - With σ 0.08 m over 27 frames, the standard error of a mean offset is 0.015 m, so 0.2 m is ≥ 10 SE: clearly two people. The generator's exclusion "player < 0.35 m from a coach" is your own threshold, not a physical limit.
  - **How to fix:** one same-person test, in L1: the mean offset must be within 2 SE of zero, not only within the noise band. Drop the L2 overlap path. Generator: player 0.2–0.5 m beside a static or pacing coach for 0.3–3 s, at 2 px and 8 px.
- **F-M2-43 (blocker, layer M/L2 order; reviewer).** `refine_cut_depths` runs after `associate` (`players.py` ~69-70). It moves foot points in place, using a median over the person's whole session.
  - Early positions therefore depend on frames arbitrarily far later, so I4 has no horizon.
  - C2/I1 were checked on the old positions.
  - L2+L3 mutate their input, so they are not pure.
  - **How to fix:** do the cut-box depth (F-M2-35) in L1, causally: the width constant is learned from that tracklet/person up to that time, else the population prior. Nothing changes positions after L2.
- **F-M2-44 (major, tests; reviewer, reproduced by reading the tests).** The I1–I5 tests cannot fail for the defects above:
  - **I4** (`test_m2_invariants.py` ~45-49) cuts at n − 20 s and compares t < cut − 60 s. In all four scenes the event is either entirely in both runs or outside the compared rows (substitution compares < 52 s, walk-off at 52.2 s; end_change < 44 s, change at 61–63 s; warmup_coach < 10 s, coach leaves at 35 s; drink_break: the whole break is in both runs).
  - **I5** strays last ≤ 1 s, are always ≥ 1.5 m from everyone, and are added after the descriptor-overlap nulling (`scenegen.py` ~684 vs ~687), so they never touch a player's descriptor. The shuffle check is trivial because L1 sorts candidates.
  - **I1** allowance is a fixed 0.5 m: per frame 8/30 + 0.5 = 0.77 m (23 m/s), so a swap between two people 0.7 m apart passes.
  - **How to fix:**
    - I4: sweep the cut through every event (event start ± 0, 5, 30, 59 s) and compare t < T − 60 s.
    - I5: render strays before the overlap nulling, and also inside the court, beside players, and lasting 2–5 s. Fill `max_candidates` with strays.
    - I1: allowance k·√(σ_a² + σ_b²) from the rows' own covariances.
  - Also:
    - move the code constants to config: `POST_OFFSET_M`, `HEAD_DESCRIPTORS`, `VEL_S`, `MAX_EDGES`, `MAX_RESOLVE`, `SUSPEND_S`, `NOISE_MIN_TRACK_S`, the 2 × `gate_noise` factor, and the literals 0.5 m/s, 0.5 and 1.25;
    - after the last re-solve, report any C3 still violated in `tracking.warnings`;
    - `plan_segments` must not silently drop observations.
- **G1–G3 generator errors (fix in `scenegen.py`; each makes the sweep count undecidable scenes as failures, or count right answers as wrong):**
  - **G1:** in `fam_substitution`, S gets no descriptor while the four players have shirts, and in "none" mode the four sometimes get shirts. All 11 failing substitution seeds have S without a descriptor, and 8 of them are visible together with nR for ≤ 0.6 s (1005: 0.1 s; 1017/1029/1033: 0 s), which is physically undecidable. The shirt mode applies to everyone.
  - **G2:** decide decidability per scene from the scene itself, not per family:
    - visible-together time;
    - minimum separation;
    - shirts;
    - blind-gap length;
    - distance to the decision boundaries.

    List undecidable scenes separately with the reason. QC judges them; they never silently drop out.
  - **G3:** ranges must stay ≥ 2σ from a decision boundary:
    - drill depth + amplitude ≤ 0.9 m (now up to 1.2 m) and coach ≥ 1.5 m (now from 1.2 m);
    - the coach's in-court demo plus walk-in ≤ 0.7 × `l3_min_stint_s` or ≥ 1.5 × it (now 5–10 s + walk ≈ the 10 s boundary; fetch_break 7/40);
    - new families: `cut_behind` (F-M2-35) and sessions with no rallies.

**Acceptance for the next hand-back:**
- full pytest + ruff, and all acceptance cases;
- sweep ≥ 40 per family including the new families, 100 % of decidable scenes, plus the first-wrong-layer table;
- 8 px back to round 5: crossings@8 IDF1 ≥ 0.99 with 0 switches, end_change_match@8 ≤ 4 switches;
- lowcam: p90 not worse and rows back to round 6 (A1 1800/1800 when still at the baseline);
- own1 from saved detections: 4 ids and coverage ≥ 0.942 / 0.972;
- all Round 7 acceptance tests pass; QC adds new held-out cases.

(History) **2026-11-07 — Phase A design review (m2-redesign @ ffd942a): APPROVED with the changes R1–R9 below. Go to Phase B.** The design (four layers, global path cover with hard physical constraints, per-person role score + Viterbi + side cap, invariants, generator) answers the root causes.
- **R1 Base branch.** Do not port piecewise from `m2-wip-r6` (not QC-reviewed). Merge `origin/m2` (4dbe77d, the QC-reviewed state of candidates / cut-box feet / appearance / Kalman / smoothing / bridging / team convention) into `m2-redesign`, then delete `roster.py`, the stage-1 net rule and the appearance-gap sample dropping (L1 has no semantic rules), and their config keys and unit tests. From `m2-wip-r6` take only what the design names (kinematic reach, net-noise test), as code you re-review.
- **R2 Short same-person overlap (C1).** A person's own tracklets often overlap by a few frames (a box split, a re-start before the old track expired). "Overlap ⇒ two people" would split him into two persons → a new id. Allow an overlap ≤ `l1_dup_min_s` only when every overlapping sample pair agrees within noise (no consistent offset) — merged in L1 or linked in L2 — and never otherwise (F-M2-29: two people seen apart at once). Add a generator family for it.
- **R3 Coast limit in processed frames.** `l1_max_coast_s` must be at least 2 processed-frame intervals at any `frame_stride` (as `tracklet_tentative_lost_frames` is now).
- **R4 I4 test exactness.** Pass the same fixed `camera=` to both runs so calibration is identical and compare positions exactly (or ≤ 1e-6); the 5 cm tolerance hides real changes.
- **R5 I5 strays.** Single-frame strays never start a tracklet, so the test proves little. Use stray boxes of 0.2–1 s (6–30 frames), as in F-M2-30, at ≥ 4 m from everybody, plus strays 1.5–3 m from players.
- **R6 Side-cap ranking.** Write it unambiguously: the person whose current stint ends **latest** (clipped to the window) keeps the slot; then total stint emission; then canonical pid.
- **R7 Ids (SPEC §5.4 amended).** A1/A2/B1/B2 = the four persons with the most total playing time (two per side whenever all four play); the reference frame for teams is the first rally start where these four all play. Otherwise a warm-up hitter at t = 0 would be A1 and the real partner A3. Blind re-entries beyond `l2_blind_gap_s` that become new ids get a `tracking.warnings` entry "possible returning player".
- **R8 Margins.** Drill at 0.9 m behind has a mean emission of +0.08 against a threshold, with σ_y 0.15 m. QC will test the far side at 2.5 / 4.5 m and on the low camera (σ_y 0.3–0.6 m at the far baseline). The sweep must cover those and report the minimum stint emission per family; no family may pass by less than its noise.
- **R9 Verification.** In the Phase B sweep also include every QC acceptance scene geometry as a family member (randomised around it), and run the whole `tests/acceptance` suite. Report the per-family pass rates (≥ 40 scenes per family, ≥ 300 total; expected 100 %), I1–I5, probe_scaling, 8 px, lowcam, own1 coverage from saved detections.

**2026-11-07 — redesign ordered (QC root-cause review after round 6).** Do not patch the findings below one by one. Read `docs/prompts/M2_identity.md` (why six rounds kept regressing, the target four-layer design, invariants I1–I5, the verification you must run) and SPEC §5.4 (rewritten). Phase A: design note + scenario generator + invariant tests on branch `m2-redesign`, hand back for QC design review; Phase B: implementation. The findings below and every earlier robustness test are acceptance cases the new design must pass by construction.
- **Owner decision 2026-11-07 — substitutes get their own id** (SPEC §4.2/§5.4/§7): anyone who plays besides the four players at the reference frame gets the next number of his team (`A3`, `B3`, …); a player who leaves and comes back keeps his id; ≤ 2 player ids per team in any frame. Also update `schemas/metrics.schema.json` (`player_id` pattern `^[AB][0-9]+$`), `checks.py › check_players_per_side` (ids per team **per frame**), `meta.teams` / `players` in metrics.json. New / changed tests: `test_rotation_substitute_gets_his_own_id_and_the_player_who_returns_keeps_his`, `test_two_people_seen_apart_at_the_same_time_never_share_an_id[substitute]` (now also requires nR's 0-60 s under his own id).
- **F-M2-34 withdrawn — QC scenario error.** The builder was right: the stacking test's paths jumped 2.7–3.9 m in one frame into the stack (84–117 m/s), so motion could not give the ids. QC rewrote the scene (walk in 1 s, partner 0.65 m away at the closest, ≤ 4 m/s); it now passes on 4dbe77d and stays as a regression test. QC added `_assert_physical` to every scenario runner in `test_m2_robustness.py` (any path > 8 m/s fails as "QC scenario error"); all 51 + 2 cases checked.
- **F-M2-29 (blocker, AC-2.1; F-M2-25 fixed only for >= `link_overlap_s` of overlap)** Two people in view at the same moment ~2.5 m apart still share an id when they overlap for less than `link_overlap_s` (0.7 s) as tracklets: `_reference` (`roster.py` ~366-380) lets a continuation start up to 0.7 s before the identity's last tracklet ends and simply drops that tail, without checking that the two tracklets followed the same person while they overlapped; `_motion_cost` (~383-401) then gates by `max_speed_mps` 8 m/s over `link_probe_s`, so a jump of 2.6 m between two different people passes (in the 0.5 s case the id moves 2.8 m in 0.17 s = 16 m/s). Warm-up coach walks off past the right sideline 20-24 s, nR walks on from (7.5, 4.0) 0.5 / 1.0 s before the coach has gone: A1 = nR 74 % / coach 26 % (coach 0-23 s) with the same shirt AND with no descriptors (no warning); 1.5 s / 2.0 s together, or a grey coach: correct. Repro: `test_coach_walking_off_as_the_player_walks_on_never_hands_him_his_id[*]`.
- **F-M2-30 (blocker, AC-2.1; regression from round 5 — `slot_idle_s`)** A player who fetches a ball loses the rest of the session. nR searches 14 s at the back fence (5, −3) from 40 s while the sideline coach steps into the court 45-53 s to demonstrate; a stray 0.2 s box appears behind the far baseline every 2 s → nR 100 % to 41.5 s, then **0 % for 60-120 s**, and the coach gets nothing either (only 3 players for the last minute). Without the demo, without the stray boxes, or on 9098077: correct. Cause: `_release_idle` (~739) cuts nR's tracklet after his last court sample and the cut-off part is never queued for linking again; `_select` (~774-781) then drops the coach. Repro: `test_player_fetching_a_ball_while_the_coach_demonstrates_keeps_his_id`. A slot given up must come back to the player when he returns; nothing may delete a player's later rows.
- **F-M2-31 (blocker, AC-2.1; regression from round 5 — stage-1 net rule)** A player who picks balls out of the net loses most of his rows. Every 15 s nL stands 0.16 m from the net 2.5 s (40 % of boxes missed while he bends) → nL keeps **18 % / 19 %** of his rows (seeds 1 / 7; 8 seeds: 18–100 %); at 0.26 m seed 7 36 %; at 0.4 m or on 9098077 100 %. Cause: `tracklets.py` ~178-184 decides "across the net" from the filtered position (foot noise ~0.18 m), so a coasting track refuses the player's own boxes and ends; `roster.py` ~413/424 then refuses the link (no long gap, no descriptors) and `_select` drops the earlier fragment at the first crowded second. Repro: `test_player_picking_balls_out_of_the_net_keeps_his_id[*]`. "Across the net" must allow for the noise.
- **F-M2-32 (blocker, AC-2.1; regression from round 5)** A quick end change without a break drops a whole player. Teams walk round the left post (lanes −0.75 / −1.75) straight into game 2 (~11 s): seed 7 fL **0 % in both games** and fR changes id (B2 → B1); seed 17 fL 0 % in game 1 (2 of 10 seeds). With a 2 s handshake at the net first, or on 9098077: correct. Cause: tracking gaps of 3–3.5 s around the walk; a link across the net needs a gap ≥ `link_long_gap_s` 5 s, so each far player becomes two identities, and `_select` with no crowded second drops whoever plays least overall (whole games). Repro: `test_quick_end_change_without_a_break_keeps_every_identity[*]`.
- **F-M2-33 (blocker, AC-2.1; regression from round 5 — your known gap (a))** In a three-player drill a coach walking 3 m back and forth 1.5 m behind the far baseline holds B2 for **100 %** of the session (9098077: 0 %; a coach standing nearly still: 0 %). The round-4 test with the same coach passes only because a 4th player arrives later and dissolves him retroactively — whether someone is a player in the first minute cannot depend on who arrives later. Repro: `test_coach_pacing_behind_the_baseline_in_a_three_player_drill_is_not_a_player`. Both this and F-M2-24 (players drilling 0.3–0.9 m behind the baseline with rallies are players) must hold.
- Watch (not AC): low camera bottom row Y = 2.0, near A2 p90 0.73 m (unchanged); 8 px end_change_match 4 switches vs 4.3 allowed (unchanged). Without appearance a coach who leaves at 15–20 s and nR arriving 15 s later share A1 with an `identity not verified` warning (SPEC allows; with appearance split) — unchanged.
- Checked fine in round 6 (QC held-out, 18 new + all 51 of round 5): drills 1.1 m behind the far baseline and 0.7 m behind the near one; same-shirt handover with 2.5–3 s together; player beside a coach at the left sideline 0.5 m / right 0.3 m then hidden with a stray box; coach who stays to watch on the far side or 1.4 m behind the far baseline; someone appearing across the net at the right post; a duplicate box with a constant 0.12–0.3 m offset that later is the only box (4 cases); all four at the kitchen line within 0.3–0.6 m of the net (2 seeds). Reviewer: duplicate box shifted 30 px, ball from the next court with/without a demo, two players at the post, handshake end change, stacking with distinct shirts, a coach feeding in a 3-player drill until a 4th player arrives.
- Closed in round 6: F-M2-24, F-M2-25 (≥ 0.7 s overlap — rest is F-M2-29), F-M2-26, F-M2-27, F-M2-28, round-5 nit.
- Closed in round 5: F-M2-19, F-M2-20 (its test; generalisation is F-M2-26), F-M2-21, F-M2-22, F-M2-23 (roster 1.2 s at 10.8k, 2.5 s at 21.6k, **10.8 s at 108k**, peak RSS 959 MB), round-4 nits.
- Closed in round 4: F-M2-14, F-M2-15, F-M2-16 (its test spots — generalisation is F-M2-22), F-M2-17 (gallery and table memory: peak RSS 341 MB at 21.6k; the cost regression is F-M2-23), F-M2-18 (corner bottom+side-cut p90 0.34 → 0.30 m), round-3 nits; unit-test lanes restored.
- Closed in round 3: F-M2-9, F-M2-10 (no-rally case only — see F-M2-16), F-M2-11, F-M2-12 (near p90 ≤ 0.56 m at all three tilts, was 1.8–2.9 m), F-M2-13 (8 px end_change IDF1 0.553 → 0.870), round-2 nits.
- Closed in round 2: F-M2-1 (3-D camera path), F-M2-2 (original geometry), F-M2-3, F-M2-4, F-M2-5, F-M2-6, F-M2-7. F-M2-8 info.

## QC log
### 2026-11-08 QC — M2 round 17 (m2-redesign @ ad00b52): RETURN; paused for a new builder
- Default result-identical to round 16 (PANEL, own1). F-M2-56 on: own1 0.891 / 0.862, but hidden 1002 / 1014 / 1030 fail (QC reproduced). Chains on: 7 / 7 ids. probe_scaling met. Full pytest 6 failed / 478 passed / 157 skipped (the known six). The owner stopped the builder loop after this round; `docs/HANDOVER_M2.md` written for the next builder.
### 2026-11-08 QC — M2 round 16 (m2-redesign @ 2be43ae): RETURN
- QC-owned files unchanged; ruff clean; PANEL, P2 and the S3 null table reproduced exactly. Round-5 code 9098077 re-analysed on the same own1 detections: 0.942 / 0.972, 4 ids (the target is reachable). Frame-by-frame comparison + box-level layer attribution (new `qc/probes/m2/own_loss.py`, reference fixture `own1_ref_9098077.json`) → F-M2-56 (F-M2-48 can never reach LR 20 against "nobody" beyond ~0.5 s into a gap; one factor margin 1: own1_a 0.821 → 0.891) and F-M2-57 (L3's flat entry cost 3.5 drops 3–5 s fragments of main players before L4; own1_b 325–329 s). Rule R16 (own_loss ledger per step). Six questions answered.
- Full pytest on 2be43ae (qcwt, 16 min): 6 failed, 472 passed, 157 skipped — exactly the builder's six (same-lane-1.75-s42, cut_feet ×2, l2_evidence ×2, test_identity_follows_players_through_an_end_change). Builder round 17 started on the round-16 brief.
### 2026-11-08 QC — M2 round 15 (m2-redesign @ 0e0e5d6): RETURN, continue
- QC-owned files unchanged; PANEL and P2 reproduced exactly. Gate correction: calibration gates now max(0.1, null_p95) (P2 probe prints it; qc/probes/m2/s3_null.py). Real failures: S3 own1_a fold 0 (0.149 vs null 0.079, PAV overfit), S5 end_change@8 long-gap total 0.445 vs 0.111 (gap term −5.26 vs motion +1.69 in all 28 wrong pairs). S4 accepted (builder numbers). Rule R15; the four questions answered.
### 2026-11-08 QC — M2 round 14 (m2-redesign @ 0c764b0): continue
- QC-owned files unchanged; round-13 items done (own1_a 4 ids 0.873, own1_b 5 ids 0.774 — builder's numbers, not re-run by QC this round; QC re-runs everything at hand-back). Correction: S2 fallbacks q 8 / move_t 8 were picked on the gate scenes → re-derive on unseen scenegen seeds. Fresh builder agent started (previous one ran out of session budget).
### 2026-11-08 QC — M2 round 13 (m2-redesign @ 287c988): S2 step accepted, continue
- QC-owned files unchanged. Panel reproduced exactly from qcwt (end_change@8 0.744 / 5 sw; own1_a 7 ids 0.814; own1_b 6 ids 0.857; 2 px and crossings@8 unchanged). Builder's gate_noise variant reproduced: own1_a 4 ids 0.882 — and own1_b 0.857 → 0.807, which the builder had not reported.
- Answer: keep gate_noise as an explicit end/start-position error term (fitted when ≥ 8 pairs, else fallback); document every S2 fallback's derivation; continue S3–S6.
### 2026-11-08 QC — M2 round 12 (m2-redesign @ 8a87b95; m2-s2-wip @ ba3188a): RETURN
- QC-owned files unchanged. Builder's question answered: (b) fit the motion mixture and a per-gap-class temperature on unambiguous cross-gap pairs of the session (selection bias of within-tracklet horizons explains the ML collapse) + (c) S2 gate = ordering; residual calibration left to S5 / acceptance. Builder's variant numbers not re-run (not merged; QC P2 probe decides at hand-back).
### 2026-11-08 QC — M2 round 11 (m2-redesign @ d2d6af0; m2-s2-wip @ e12ada0): RETURN
- QC-owned files unchanged; builder's P2 lines on e12ada0 reproduced exactly by QC (end_change@8, crossings@8).
- Builder's question answered: gate (b) P2 only, model (a) two-regime mixture; QC's round-10 coverage gate withdrawn (3rd intermediate gate QC got wrong); process: decision-level gates only, S2→S6 in one go.
### 2026-11-08 QC — M2 round 10 (m2-redesign @ 327bbe2; m2-s1b-wip @ 9e7b474): RETURN
- QC-owned files unchanged; m2-redesign code = 7752fa6 + the 2 strict unit-test repairs. S1b gate fails on own1 (builder's numbers; consistent with QC's round-9 NIS-shape measurement), not merged.
- Builder's question answered: option (b) — L1 unchanged; the round-9 per-sample Gaussian gate withdrawn (QC error); S2 gets a robust OU state fit and a coverage-based multi-horizon gate. Builder's S1b numbers not re-run by QC (nothing merged; the decision does not depend on them).
### 2026-11-08 QC — M2 round 9 (m2-redesign @ 33ff7ad; m2-s1-wip @ 3b488cb): RETURN
- QC-owned files unchanged; product code = 7752fa6; the 4 restored strict unit tests fail as reported (reproduced); ruff and full pytest not re-run (code unchanged, test diff reviewed).
- S1 attribution on 3b488cb with env flags, one factor at a time (16 runs incl. a control that reproduces 7752fa6 exactly): the end_change@8 collapse is the `_fit` q 0.25 (gap q irrelevant); the own1 collapse is the ML scale 1/45 fragmenting L1 (82 → 143 tracklets). Both trace to QC's round-8 S1 text (shared CV q; single isotropic white α) — S1 re-specified, q / `_fit` / gate_noise moved to S2.
- Measurement-noise structure: own1 speed-dependent, anisotropic (u ≈ 2–4× v), coloured (lag-1 ρ 0.73); sim white, anisotropic (σu ≈ σ/√2).
- Independent fact-check (separate agent): all numbers reproduced; 12 wording/causal corrections applied (incl. QC's own first attribution of the collapse to the gap q, which the extra run P disproved).
- Scripts: `/tmp/claude-0/-home-claude/97084937-0916-5f55-b742-fbc5acdf83ca/scratchpad/r9/` (s1_flags.diff, s1run.py, horizon_nis*.py, tails.py, speedbins.py, attr_*.txt). Held-out battery, sweep and Windows runs not repeated (code unchanged).
### 2026-11-08 QC — M2 round 8 (m2-redesign @ 7752fa6): RETURN
- QC-owned files unchanged; ruff clean; pytest 439 passed / 157 skipped / 4 failed (the same 4 as the builder).
- Panel identical to the builder's (crossings@8 0.9997 / 0; end_change@8 0.818 / 9; own1_a 6 ids 0.881; own1_b 6 ids 0.857).
- P1 drills: end_change@8 (12 wrong links: 3 partner swaps at 0.53 s, plus the end-change walk); own1_a (two L4 overlap vetoes caused by descriptor-less fragments: a person beside the right sideline; a false end-change context). Low camera: the probe itself teleported A1 (fixed).
- New QC P2 probe `qc/probes/m2/p2_terms.py` (pairwise LR calibration on labelled sim edges); panel prints package path + HEAD.
- QC single-term patches (velocity, session-q fits, appearance cap, OU) each improved their target and worsened other panel numbers → compensating miscalibration; calibration series S1–S6 and revised P3.
- Fact-check of the findings by an independent agent: 4 wrong statements and several unsupported or loose ones were corrected before publishing.
- Held-out battery not re-run this round (verdict did not depend on it); it runs on the next hand-back.

### 2026-11-07 QC — M2 round 7 (m2-redesign @ 085e0d1): RETURN
- QC-owned files unchanged vs main; ruff clean; pytest 436 passed / 157 skipped / 4 failed (same 4 as the builder).
- Panel (`qc/probes/m2/panel.py`, new): crossings@8 0.8219 / 3 sw; end_change_match@8 0.6816 / 14 sw, maxside 3; own1_a 7 ids, all-4 0.663.
- Held-out battery (r6 A/B, r5 SL/LATE/HID/DRK/ALL4, r4 A): 65/69 OK (Phase B 62/69). FAIL: END −1.8/−0.5 s9, COACH leave 450/600 (purity 82/76 %), SAMELANE −1.75 s42.
- Layer attribution (QC scripts in the scratchpad r8/):
  - crossings@8 L1 is pure (0 impure tracklets); the wrong links are L2 long-gap links chosen over 0.53 s continuations.
  - own1: 12 cross-net L2 links; chain-mean vs local appearance measured.
- QC experiments:
  - LR motion cost: crossings@8 0.9997 / 0 sw; end_change@8 0.759 / 10; own1_a 0.694.
  - + side prior + local appearance: own1_a 0.870 (8 ids → F-M2-49).
  - Whole-box descriptors on cut boxes: 0.851. Velocity as an independent term: 6 sw but coverage 0.935.
  - Loose attachment off: IDF1 unchanged.

- 2026-11-07 QC — **Phase B review of m2-redesign @ 9cbc20c: RETURN.**
  - No QC-owned files touched. ruff clean; full pytest 413 passed / 157 skipped (container, 14 min).
  - Measured:
    - sim 2 px: crossings IDF1 0.989, 0 switches; end_change_match 0.997, 0; singles 0.992, 0;
    - **8 px:** crossings 0.872, 2 switches (B3 extra); end_change_match 0.798, 9 switches (round 5: 0.9995 / 0.891);
    - lowcam p90 unchanged (A2 0.73 m at 2.0), but A1 still at the baseline gets 1440/1800 rows (round 6: 1800);
    - p5 corner unchanged;
    - probe_scaling 108k: identity 8.8 s, analyze 88.4 s, RSS 954 MB;
    - **own1** (saved detections re-analysed by QC): all 4 present 0.919 / 0.858 (round 5: 0.942 / 0.972), 6 ids; A3/B3 are main players split mid-game (A2 → A3 at 101–143 s, 1.5 m / 2.4 s from his last row).
  - QC held-out: 41/47 pass; 6 that passed on 4dbe77d fail:
    - END −1.3/−1.75 s11 and −0.75/−1.0 bench s13;
    - SAMELANE −1.75 s42;
    - LATE walker 0.6 m behind, no rallies, s17;
    - DUP fR 0.2 m s5 (split into B3);
    - DRINK coach at 1.3 m (boundary, not counted).
  - The 1 s same-shirt handover that failed in round 6 now passes.
  - Layer attribution of the builder's failing sweep seeds and QC's held-out cases → F-M2-35..41.
  - An independent reviewer audited the code against the brief; QC reproduced its cap, rank, duplicate and hold probes → F-M2-39 (i–iii), -42, -43, -44.
  - 9 new acceptance tests (Round 7): all pass on 4dbe77d, 7 fail on 9cbc20c.
  - SPEC §5.4: behind/beside boundary 1.2 m / 0.15 m, judged with noise; outside rallies only in-court counts; on a line = in the court.
- 2026-11-07 QC: baseline review of upstream. Court model good (YOLO26m-pose 14 kps, val mAP50-95(P) 0.975). Object model YOLO26n recall 0.59 (2 of 4 players detected on test frame). Both checkpoints statically verified: pickle globals only torch/ultralytics/collections/builtins.set; `torch.load(weights_only=True)` with allowlist succeeds.

- 2026-11-07 QC verdict **M0 PASS** (m0 @ 1531c01 + main @ f0c691c). L: `pytest -q` 203 passed / 183 skipped (later milestones gated by qc/CURRENT_MILESTONE), test_m0 35/35 incl. 24 crafted malicious checkpoints rejected without execution; ruff clean. W (GTX 1650, py3.10): pytest 203 passed; `pba analyze data/test.mp4 --start 0 --end 60` **44.81 processed fps** (AC-0.7 ≥ 10), precision fp32 for all models via GTX-16 blocklist (F-M0-1), persons in 99.7 % of frames, ball 27.5 %, 5992 player rows, max player speed 7.72 m/s, `pba qc` all 7 checks PASS (F-M0-2 checks present). AC-0.6 player bound holds by construction — accuracy judged in M2. Watch item for M3: ball boxes in only 27.5 % of frames at native 640.

- 2026-11-07 QC: own1 court-model check — only centreline kps confident (9/10/11), others < 0.15 or wrong. QC hand calibration from line fits on a 60-frame median plate: focal 869 px (hFOV 72.5°), camera at (3.29, −3.59, 1.48) m, mean residual 2.50 px over 13 points incl. post bases/tops; overlay verified visually. Camera static (< 0.4 px drift over the clip).
- 2026-11-07 QC: m4-score reviewed & merged — PBA_ALL_MILESTONES=1 test_score.py 82/82 + 28 unit tests.

- 2026-11-07 QC verdict **M1 PASS** (m1 @ 6e82282). L: pytest 284 passed/174 skipped; test_m1 31 passed (1 OWN placeholder skipped); ruff clean; no QC-owned files touched; no sim special-casing found in calib/. Builder numbers AC-1.1 focal 0.11 %, 3-D reproj 0.26 px, ground 0.7 cm; AC-1.5 focal ≤ 0.87 %. AC-1.4 interim: builder camera vs QC camera mean 1.21 px, focal 866.2 vs 869 (0.3 %). W (GTX 1650): pytest 284 passed; D-BCAST 60 s locked at 3.3 s, 45.1 fps, qc all PASS; own1 full clip with `--calib` (court model off) qc all PASS, persons in 100 % of frames, ball in 49.7 %, 8.78 fps. Interactive `pba calibrate` opens on W but overflows the screen (F-M1-1). kps 12/13 confirmed ground points (builder test: 0.39 px vs 36.7 px).
- 2026-11-07 QC: own1 GT v0 committed (17 rallies, provisional winners; events complete for 5 rallies). Will be extended with pipeline-assisted labelling in M3/M4.

- 2026-11-07 QC: m1-fix (2c2cf61) verified — test_calib + test_m1 63 passed; on W the `pba calibrate` window fits 1920×1080 (frame scaled, near baseline visible), post_base_left/right listed. F-M1-1/2 closed. Builder summary: View class maps screen↔native, wheel/`z` zoom, `PBA_SCREEN` override, 10 new unit tests.

- 2026-11-07 QC review **M2 (m2 @ 4a340b3) — returned**. No QC-owned files touched. L: `pytest -q` 328 passed / 157 skipped, ruff clean; test_m2 17 passed. Independent code review (separate agent) + QC repros → F-M2-1..8 above.
  - AC-2.1 D-SYN: IDF1 1.000 both scenarios, ID switches 0, bystanders 0 → PASS on the original suite; **FAIL** on the new robustness tests (F-M2-1/2).
  - AC-2.2: foot err median 0.010 m, speed RMSE ≤ 0.13 m/s, distance +0.7…+1.9 %; at 2× box noise foot 0.018 m, distance ≤ +4.7 %, IDF1 1.0 → PASS.
  - AC-2.3: W `pba analyze data/test.mp4 0–60 s` 47.2 fps, `pba qc` 7/7, max speed 4.92 m/s, ≤ 2 ids/side → PASS.
  - AC-2.4 [OWN] own1 full clip on W (`pba calibrate --points own1_calib_gt.json` → `pba analyze --calib`): 11384 frames at **16.7 fps** (detect+track, no report/video), `pba qc` 7/7. Identity review of 50 random in-rally frames (seed 2402): **196/196 labels correct (100 %)**, no bystander / adjacent-court player labelled → PASS. 4-player coverage over in-rally frames **94.9 %** (3759 frames; per id A1 99.7, A2 99.0, B1 99.9, B2 96.3). Every remaining miss checked on video: far tank-top player completely hidden behind the near white player for 9.3 s (R1 start, R4 start; 1.48 m camera), white out of the left image edge (R13 start, R6) → **BLOCKED-BY-FOOTAGE** (not PASS); re-check on proper footage.
- 2026-11-07 QC fixes in QC-owned code (all re-verified):
  - `qc/sim/metrics_eval.id_switches` re-matched from scratch every frame and counted phantom switches when two players pass within cm (deterministic case: 4 phantom switches on correct output). Now CLEAR-MOT: keep the previous correspondence while still ≤ thr, Hungarian on the rest; new self-tests (no phantom; real swap at a crossing still = 2). Builder's question answered — thank you.
  - `qc/acc.analyzed` cached by scenario name only, and `with_noise` gave every variant the same name, so noise variants silently reused one result (no existing test used `with_noise`; no past verdict affected). Cache key now includes the full sim/det config; variant names carry their parameters.
  - own1 GT: all 17 rally starts and ends re-audited on contact sheets. **R14 end 8573 → 8395, R15 end 9132 → 8945** (QC had included ~180 + ~190 frames of dead time; found because the tracker showed players leaving during "rally" frames). No hit/bounce labels were in the removed spans. Starts all confirmed (serve visible).

- 2026-11-07 QC review **M2 round 2 (m2 @ b8987d6) — returned**. No QC-owned files touched. L: pytest 343 passed / 157 skipped, ruff clean; test_m2 + test_m2_robustness (round 1) 21 passed. QC probes: probe7 (cut-box bystander) fixed, sideline coach fixed, pre-warm-up coach fixed, end change with appearance correct, probe6 now warns. Independent re-review (separate agent, incl. low-camera probes) → F-M2-9..13; both blockers turned into acceptance tests (5 new cases in test_m2_robustness.py; fairness control without the out-of-lines wait: 94 % coverage, passes). `analyze_detections(..., camera=)` added to API_CONTRACT.
  - W (GTX 1650): own1 full clip 16.4 fps, `pba qc` 7/7; coverage of all 4 in-rally **94.9 %** (unchanged; same footage-caused misses); `metrics.json › tracking.warnings` correctly flags the 9.3 s B2 gap and the post-game period (≥ 10332, players shake hands, another group arrives ~11000). Identity review of 50 NEW random in-rally frames (seed 7711): **198/198 labels correct**, no bystander labelled.

- 2026-11-07 QC review **M2 round 3 (m2 @ 437aee6) — returned**. No QC-owned files touched. L: pytest 356 passed / 157 skipped, ruff clean; QC probes 1/2/4/7/endchange_app/lowcam all as expected; builder's 8 px and low-camera numbers reproduced exactly. W (GTX 1650): pytest 356 passed; own1 full clip 16.47 fps, `pba qc` 7/7; D-BCAST 0–60 s 35.4 fps (was 47.2 in round 1; not an AC — 8 of the owner's own python processes were running), qc 7/7, max speed 4.92 m/s. **AC-2.4 [OWN] PASS**: all 4 present in **95.1 %** of 3759 in-rally frames (per id 99.7/99.0/100/96.3; remaining misses = the footage-caused occlusions logged in round 1); identity review of 50 NEW random in-rally frames (seed 5309): **197/197 labels correct**, no bystander labelled; team convention checked (first all-4 rally start f457: A1 black x 4.09 > A2 white 2.51 → labels differ from rounds 1-2 because the reference rally changed, correct per SPEC); `tracking.warnings` flags the B2 occlusion gap and the post-game period. QC found the builder had moved the end-change lanes in `test_players_m2.py` inward; running the original lanes exposed F-M2-14 (regression vs b8987d6). Independent re-review (separate agent) → F-M2-15..18, both blockers reproduced by QC and judged fair (a human with the same inputs would decide correctly). New acceptance tests: 4 end-change cases (appearance via `person_descriptor`, added to API_CONTRACT with `FrameDetections.appearance`), 4 static-person cases (with/without rallies), warm-up coach (9 cases); 6 fail on 437aee6, the 3 controls (lane −2.6 m, bench, static sideline person without ball) pass.
- 2026-11-07 QC review **M2 round 4 (m2 @ 7c651fc) — returned**. No QC-owned files touched; unit-test end-change lanes restored to −0.3/−0.8/−1.3/−1.75 (the other unit-test edit only adapts to the DataFrame return type — fine); no hard-coded case/seed handling found. L: pytest 375 passed / 157 skipped, ruff clean; all 18 robustness cases pass; builder's 8 px (crossings IDF1 0.999, 0 switches; end_change 0.891, 4 switches) and low-camera numbers reproduced exactly. W (GTX 1650): pytest 375 passed; own1 full clip 13.1 processed fps (tracking 19 s from saved detections, same as 437aee6), `pba qc` 7/7; **AC-2.4 coverage 95.1 %** (per id 99.7/99.0/100/96.3 — unchanged); D-BCAST 0–60 s 31.2 fps, qc 7/7, max speed 4.92 m/s. Identity review of new frames not repeated (verdict already returned; redo on the next round). QC held-out cases (26, not in the tests the builder had): 8/9 end-change lane/bench cases, 6/6 warm-up-coach variants and 9/11 static/pacing-person cases correct; failures → F-M2-19, F-M2-22. Independent re-review (separate agent) → F-M2-20, F-M2-21, F-M2-22(c), nits; all reproduced by QC (S1 with `takeover_dist_m: 0` confirms the takeover as the cause) and judged fair. Long-session probe → F-M2-23 (roster ~n³). New acceptance tests (13 cases): same-lane end change ×5, non-player vs late player ×4, hidden behind a bystander, drink break, coach behind the baseline ×2 box orders; 10 fail on 7c651fc, the 3 controls pass. New probe `qc/probes/m2/probe_scaling.py`.
- 2026-11-07 QC review **M2 round 5 (m2 @ 9098077) — returned**. No QC-owned files touched; the one removed unit-test assertion (a server walking behind the baseline counts as evidence on his own) follows from F-M2-22, accepted; no hard-coded case/seed handling found. L: pytest 393 passed / 157 skipped, ruff clean; all 31 robustness cases pass; builder's numbers reproduced: 8 px crossings IDF1 0.9995 / 0 switches, end_change 0.891 / 4 switches; low camera near A1/A2 p90 0.19/0.31, 0.41/0.43, 0.46/0.73 m; corner probe bottom+side-cut p90 0.30 m (unchanged); probe_scaling roster 1.2 / 2.5 / 10.8 s at 10.8k / 21.6k / 108k (linear, ≤ 60 s). W (GTX 1650): own1 full clip 16.55 processed fps (724 s), `pba qc` 7/7, max speed 6.15 m/s; **AC-2.4 coverage 95.1 %** (per id 99.7/99.0/100/96.3, unchanged); D-BCAST 0–60 s 36.9 fps, qc 7/7, max speed 4.92 m/s; pytest 393 passed / 157 skipped. Identity review of new frames not repeated (verdict already returned; redo next round). QC held-out cases (51, not in the tests the builder had): all correct except the 2 known unverified re-links (see Watch). Independent re-review (separate agent) → F-M2-24..28; all five reproduced by QC with controls (and against round-3 code: F-M2-24/25 are regressions from round 4, F-M2-26..28 already failed there) and judged fair. New acceptance tests (9 cases): drill from behind the far baseline ×2 depths, two people in the same shirt seen apart at once ×2, player beside a coach then briefly hidden ×2 distances, warm-up coach who stays to watch ×2 spots, track jumping across the net at the post; all 9 fail on 9098077.
- 2026-11-07 QC review **M2 round 6 (m2 @ 4dbe77d) — returned**. No QC-owned files touched; unit-test edits reviewed (round-4 tests of the removed merge / round-post rule replaced by tests of their replacements; the round-3 duplicate copy now scatters instead of a constant 0.1 m offset — QC checked constant 0.12–0.3 m offset duplicates separately: fine). L: pytest 408 passed / 157 skipped, ruff clean; all 40 robustness cases pass; 8 px crossings 0.9995 / 0 switches, end_change 0.891 / 4; low camera near p90 unchanged (0.19/0.31, 0.41/0.43, 0.46/0.73 m); corner probe 0.30 m; probe_scaling roster 1.0 / 1.9 / 13.8 s at 10.8k / 21.6k / 108k. W (GTX 1650): own1 16.08 processed fps, `pba qc` 7/7, **AC-2.4 coverage 95.1 %** (unchanged); D-BCAST 36.97 fps, qc 7/7, max speed 4.92 m/s; pytest 408 passed / 157 skipped. Identity review of new frames not repeated (verdict already returned). QC held-out: 69 cases, 1 new failure → F-M2-29 (confirmed with and without descriptors; cause read in code). Independent re-review → F-M2-30..34 plus the substitution question; all reproduced by QC with controls and against 9098077 (F-M2-30..33 are regressions from round 5; F-M2-34 failed on 9098077 too) and judged fair. New acceptance tests (11 cases): coach walking off as the player walks on ×4, ball fetch during a coach demo, net pick ×2 seeds, quick end change ×2 seeds, coach pacing in a 3-player drill, stacking in team shirts; all 11 fail on 4dbe77d.
- 2026-11-07 QC root-cause review after round 6 → **M2 identity redesign ordered** (`docs/prompts/M2_identity.md`): 34 findings in 6 rounds, 4/6 regressions in round 6; `roster.py` 1084 lines / ~90 `players:` keys / ~20 interacting online rules whose decisions are irreversible and timing-dependent, a fixed 4-id roster that forces whole identities to be dropped, hard stage-1 decisions, no physical invariants in the output, per-case verification. Owner decision: substitutes get their own ids → SPEC §4.1 (appearance, `camera=`, dict config), §4.2, §5.4 (rewritten: persons vs players, ids incl. substitutes, physical consistency), §7 updated; 2 substitution tests added/changed (both fail on 4dbe77d). F-M2-34 withdrawn (QC scenario teleport, found by the builder); stacking test corrected and passes on 4dbe77d; `_assert_physical` added to all QC scenario runners. Builder's round-6 patches parked on `m2-wip-r6` (not reviewed).
- 2026-11-07 QC Phase A design review of `m2-redesign` @ ffd942a (design note, scenegen, I1–I5 tests): **approved with R1–R9** (base on origin/m2 not wip-r6; short same-person overlaps; coast in processed frames; exact I4; real stray tracklets for I5; side-cap wording; id rule amended in SPEC §5.4 — main players = most playing time, so a warm-up hitter at t = 0 is not A1; emission margins under far-side / low-camera depth noise; sweep includes every QC acceptance geometry).

## Builder log
### 2026-11-07 builder — M0 (branch `m0`)
**Built**
- Packaging: `pyproject.toml` (`pba` entry point, extras `[dev]`, `[gui]`; no `supervision`), `requirements.txt` → `-e .[dev,gui]`, `.gitignore` (runs/, downloaded weights under `models/pretrained/`, schema JSON un-ignored).
- `config/default.yaml` (every SPEC threshold, incl. later milestones) + `config.py` (`load_config(path=None, overrides=None)`, attribute + dict access, deep merge; `analyze_detections` also accepts a partial mapping).
- `safety.verify_checkpoint`: opcode walk with symbolic stack (strings + memo) so `STACK_GLOBAL` is resolved; exact/class-only allowlist (torch storages/rebuild helpers, `torch.nn.modules.*` and `ultralytics.nn.modules.*` CamelCase classes, `ultralytics.nn.tasks.*Model` only — loader functions refused); EXT1/2/4 and unresolvable operands rejected (fail closed); zip (all `*.pkl`) and legacy multi-pickle files. Used by every load: `detect.models.load_yolo`, pretrained download (also SHA-256 pinned), legacy GUI `ModelManager`.
- `types.py` (Box, FrameDetections, MatchMeta, MatchData — `MatchData.info` added for fps/image size/calibration summary), `geometry.py` (SPEC §3 table read-only, net sag, zones, at-line, court masks).
- `detect/`: court (fixed-cam schedule 2 s → 30 s), COCO persons (`yolo26s.pt`, safety-gated download, fallback to object-model Person class if unavailable), ball/paddle (imgsz 1280, capped at 2× native size), device `auto` (CPU fallback with warning, FP16 only on CUDA via `quantize=16`/`half` depending on Ultralytics version), batch inference.
- `pipeline.analyze_detections` / `analyze_video` (+ `reanalyze_dir`); `io/` reader, schemas, writers (Parquet with explicit Arrow schema + CSV for all 7 tables, strict-JSON `metrics.json`), `detections.jsonl.gz` dump of the FrameDetections stream.
- M0 stages: ground homography from court kps (feet only); player tracker (court+margin gating without clipping, ≤ 2 slots per side, brute-force optimal assignment with speed gate, linear interpolation only between known points, tracks split where consecutive samples imply > 8 m/s, boxes cut by the bottom image edge ignored, centred-mean smoothing); 2-D ball track (x/y/z NaN — no 3-D before M3); provisional rallies by ball activity (`end_reason` lost_ball/clip_end, `rally_end` events with `method: m0_ball_activity`); metrics layout (SPEC §7, all keys, K15–K17 + `match.n_rallies` filled, rest null); `schemas/metrics.schema.json` (draft 2020-12).
- CLI: `analyze`, `reanalyze`, `report` (minimal offline Vietnamese report.html), `qc` (schemas, metrics schema, player speed, ball speed from fit samples/`speed_out`, players per side → `qc.json`, exit 1 on failure), `gui`, `trends`/`label` exit 2 "not implemented in M0".
- Upstream defects: #2 (no clipping; core + legacy), #4 (rally count, core + legacy), #5 (own tracker, no supervision, IDs by assignment), #8 (device auto/CPU fallback, CLI/GUI default `auto`), #9 (true interpolation; legacy no longer extrapolates). #1 also removed from the legacy GUI (no ball speed from ground projection); core never projects the ball.
- Old engine moved to `pickleball_analysis/gui/legacy/` (marked LEGACY, no tkinter there); `gui/__init__` is lazy; `main.py` and `pba gui` → `gui/app.py`. Calib/score/technique/pose stubs raise NotImplementedError (`angle_deg`, `knee_angle_deg` implemented).
- Tests: 146 unit tests in `tests/unit/` (~8 s on L) incl. CLI smoke on a 2-s clip cut at test time (shipped models only, no network).

**Measured (L, CPU, 2 cores, Python 3.13)**
- `pytest -q tests/unit`: 146 passed. Same suite on Python 3.10.20 / numpy 2.2.6 / pandas 2.3.3 / ultralytics 8.4.203 venv: 146 passed, no FutureWarnings. `ruff check .` + `ruff format --check .`: clean.
- AC-0.2 `pba analyze data/test.mp4 --out runs/bcast --start 0 --end 60`: completed, 1798 frames, 9 m 12 s wall, **3.27 processed fps on CPU** (persons 230 s, objects 313 s, court 11 calls 5.7 s). All 7 tables (Parquet + CSV) + metrics.json valid.
- AC-0.6 `pba qc runs/bcast`: all PASS — max player speed 7.98 m/s, no ball speeds (no 3-D fit yet), ≤ 2 players/side. Players rows 6031 (817 interpolated), speed median 0.86 m/s, p99 5.9 m/s; ball 1130 rows (750 det), 30 segments; 2 provisional rallies; ground-homography median reprojection 0.56 px (11/11 court samples valid).
- First D-BCAST run before the track-split fix had max 9.73 m/s (93 rows > 8, 90 of them interpolated across dropouts) → fixed in f57decc.
- AC-0.7 (W GPU fps): not measured here — QC please run on W and read `processed_fps` in `runs/bcast/run.json`.

**Known gaps / notes for QC**
- Player speed ≤ 8 m/s is guaranteed by construction (gating + track split), so AC-0.6 on players is a sanity bound, not an accuracy measure; on D-BCAST positions are often wrong because the court is sampled on the fixed-camera schedule while the broadcast camera pans/cuts (stale homography). Broadcast handling is M8; accuracy is M2.
- Team A = near side at start (M0 convention); no side switches/re-ID (M2). A spectator inside the margins with higher confidence can take a free slot at initialisation (M2).
- Provisional rallies are ball-activity segments; on broadcast highlights they are not meaningful (M4).
- No mirror detection for court kps (M1); `calibration.focal_px` null, `locked` false.
- Ruff ≥ 0.16 also formats Markdown code blocks (it reformatted SPEC.md); `*.md` is excluded in `pyproject.toml` — reverted, SPEC untouched.

### 2026-11-07 builder — QC findings F-M0-1..3 + merge of origin/main (QC suite)
**Fixed (claimed, QC to verify on W)**
- F-M0-1: `detect/precision.Predictor` wraps every model. FP32 unless FP16 passes a startup self-check (first `detect.fp16_check_frames` frames run in FP32 and FP16; FP16 used only if FP32 found boxes and FP16 agrees on count within 20 % and top confidence within 0.1; FP16 crash → FP32). `detect.half: auto` (default) skips FP16 entirely on GPUs matching `detect.fp16_blocklist: ["GTX 16"]`; `true` forces the self-check, `false` = FP32. Decision + reason per model is logged and written to `run.json › precision`. Legacy GUI FP16 checkbox now defaults off. Tests: fake predictors in `tests/unit/test_qc_findings_m0.py` (GTX 1650 → FP16 never attempted; broken FP16 → fallback with warning; good FP16 → enabled once; count/conf/crash disagreements; CPU/`false`).
- F-M0-2: `pba qc` adds `detections_present` (FAIL if persons in < `qc.min_person_frame_frac` 50 % of frames or ball in < `qc.min_ball_frame_frac` 5 %, from `detections.jsonl.gz`, else `run.json › detections`; FAIL if neither exists) and `players_present` (`qc.min_player_rows`); `player_speed` / `players_per_side` now FAIL on an empty players table. Tests reproduce the W symptom (court found, 0 persons/balls/paddles) → FAIL; 33 % person frames → FAIL; healthy run → PASS.
- F-M0-3: `effective_imgsz` never exceeds the source long side (640×360 → all models at 640; 1080p → objects 1280, persons 960); `max_upscale` keys removed. `detect.batch: 8`. Frame decode runs on a background thread (`video.prefetch: 32`). `run.json` now records `batch`, `imgsz`, `precision`, `detections`, `processed_fps`.
- Found while merging the QC suite: data/test.mp4 shows no court for ~1 s, so the 2-s clip in `tests/acceptance/test_m0.py` got no homography → empty players → new qc FAIL. The court schedule now searches every `court.search_every_s` (0.25 s) until a usable court (≥ `court.min_kps` confident kps) is found, then follows the 2 s / 30 s schedule.

**Measured (L, CPU)**
- `pytest -q tests/acceptance -k m0`: 35 passed. `pytest -q tests/unit`: 168 passed. Python 3.10 venv: `tests/unit` + `tests/acceptance/test_m0.py` 203 passed (FutureWarnings as errors). `ruff check .` / `ruff format --check .` clean (incl. qc/).
- `pba analyze data/test.mp4 --out runs/bcast --start 0 --end 60` (FP32, all models imgsz 640, batch 8): 1798 frames, **5.86 processed fps on CPU** (was 3.27; objects 313 s → 74 s), 5 m 10 s wall. `pba qc`: all 7 checks PASS — persons in 99.7 % of frames, ball in 26.4 %, 6007 player rows, max player speed 8.00 m/s (bound), no ball speeds, ≤ 2/side.
- Trade-off: at native 640 the object model finds fewer balls than at upscaled 1280 (508 ball boxes vs ~750 tracked detections before). SPEC 5.2's imgsz ≥ 1280 still applies to ≥ 1280-px sources; a dedicated ball model is M3b.
- Full `pytest -q` (unit + all acceptance + qc/sim): 27 failed, 241 passed, 118 skipped. All 27 failures are later-milestone accuracy tests (test_m2 IDF1/speed/distance, test_m4 rallies/shots/score, test_m5 K3/K18, test_metrics K1/K3/K4/K5/K11/K18/K19/K20) — see Questions. Nothing that passed before fails now.

### 2026-11-07 builder — M4 score engine only (branch `m4-score`, parallel to M1)
**Built**: `events/score.py` `ScoreEngine` per API_CONTRACT (pure, no CV): side-out doubles 0-0-2, server 1/2, side out to the right-court player [5.B.2], server switches sides on points won, parity [5.B.3] via `expected_side`; rally scoring [14.A]; singles; `game_to`/`win_by`; rallies after game over ignored; `replay()` no-op. Additions beyond the contract (backward compatible): kw `end_change=True` → `end_change_at = (game_to+1)//2` (6/8/11, [21.B]) and persistent `state()["ends_switched"]`; `state()["server_role"]` ("starting"|"partner", doubles; None singles) for identity-based parity checks; `ScoreEngine.parity_check(team_score, starting_server_side)` (SPEC 5.7) and `parity_ok(team, side)`. Rally-winner derivation from end reason is not in here (pipeline M4 work).
**Measured (L)**: `PBA_ALL_MILESTONES=1 pytest -q tests/acceptance/test_score.py` 82/82 passed; `tests/unit/test_score_engine.py` 28 passed; plain `pytest -q` green; ruff clean. No test in test_score.py looks inconsistent with RULES_DIGEST §4.

### 2026-11-07 builder — M1 calibration (branch `m1`, origin/main e776bb8 merged in)
**Built**
- `calib/camera.py` `Camera` (K, R, t, optional k1, `focal`, `center`, `project` (NaN behind camera), `ground_to_image`, `image_to_ground` (ray ∩ z=0, NaN if the ray misses the ground), `ray`, `kp_errors`, `reprojection_error(kps, conf_threshold=None, fix_labels=True)` — scores the best of the 4 court label symmetries, `reprojection_error_points`, `to_dict/from_dict`).
- `calib/solve.py` `calibrate(kps_seq, image_size, config=None)`: per frame label-symmetry check (AC-1.2: of none/lr/tb/both keep the labelling whose IPPE camera is above ground and at the near end — a mirrored planar labelling fits perfectly with the camera below z=0, "both" puts it at the far end); focal init = median Zhang single-view closed form (pp at centre, square pixels) → IPPE → Huber LM over f, R, t (shared over frames, analytic Jacobian from `cv2.projectPoints`, optional k1 via `calib.refine_k1`, off); frames disagreeing with the joint fit dropped and refit; implausible focal/k1/camera below ground → `CalibrationError`. `calib/labels.py`: label permutations derived from the world table.
- `calib/timeline.py` static-camera lock + drift (SPEC 5.3): lock when `calib.lock_min_samples` (3) consecutive court samples are within `court.lock_motion_px` of their median → joint calibration; when locked, a fresh sample with error > `court.drift_reproj_px` on `calib.drift_confirm_samples` (2) consecutive self-consistent samples = camera moved → re-calibrate; a single disagreeing or non-self-consistent sample = detector glitch (`n_drift_rejected`, no re-calibration). Unlocked samples use their own single-frame camera; each locked segment is re-fitted on all its samples. If pinhole calibration fails on a sample the M0 ground homography is used for it (WARNING "FALLBACK …", `n_fallback_homography`). Warnings suggesting `pba calibrate`: ≥ 50 % of court samples with < `court.min_kps` confident kps, or no lock although ≥ 3 good samples (focal spread reported).
- Pipeline: `analyze_detections(..., camera=None)`; feet → `timeline.at(frame).image_to_ground` (Camera; homography only as logged fallback). `MatchData.camera` = main (longest locked) camera, `MatchData.calib_timeline` = per-frame mapper. `metrics.json["calibration"]`: `focal_px`, `reproj_err_px` (= mean kp error over court_ok samples under the camera in effect), `locked`, method, sample counts, segments, recalibrations, drift-rejected, fallbacks, `lock_t_s`, label modes, camera centre, warnings. Per-sample diagnostics + cameras → `calibration.json` in the out dir.
- Manual calibration (QC scope addition): `geometry.CALIB_POINTS_WORLD` (14 kps + net_top_left/right/center, post_top_left/right); `calib.calibrate_from_points(points, image_size, config=None)` (named or {"X","Y","Z"} points, `label` used as name; ≥ 4 points, collinear → error; coplanar / coplanar-and-near-collinear warnings; focal candidates Zhang-on-ground-points + log grid → SQPnP → Huber LM; principal point refined under a Gaussian prior (σ = 5 % of long side) when ≥ 8 points incl. non-planar; per-point residuals + misclick warning > 4 px in `camera.info`); `save_camera(camera, path, points=None)` / `load_camera(path)` (`calib.json` = image_size, points, camera {K, R, t, dist}, summary; a hand-written file with points only is solved on load); `scale_camera` for other resolutions of the same aspect.
- CLI: `pba calibrate VIDEO --out calib.json [--frame-s 10] [--points points.json]` (interactive OpenCV window on a padded canvas so off-frame corners can be placed; trackbar / n,p select the point name, click place, right-click remove, u undo, live reprojected court/net/posts + residuals, s save; `--points` = non-interactive, accepts a list or {"image_size","points"}, scales points if the video size differs). `pba analyze VIDEO --calib calib.json`: court model never loaded (`run.json › court_calls 0`, precision "off (manual calibration)"), camera stored in `run.json › manual_camera` so `pba reanalyze` reuses it.
- 22 unit tests in `tests/unit/test_calib.py` (camera maths, k1 round trip, Zhang exact, mirrored modes, weak/outlier frames, lock + glitch, camera move → re-calibration, homography fallback logged, weak-court and no-lock warnings, manual points incl. low camera / coplanar / misclick / bad input, calib.json round trip + hand-written file + scaling, `pba calibrate --points` CLI, headless interactive-state logic + drawing).

**Kps 12/13 finding (data/test.mp4)**: they ARE the ground points under the net at the sidelines. Court model run every 0.5 s over the first 120 s (240 samples, 219 usable): on 209 frames with 12/13 confident, a camera fitted WITHOUT 12/13 predicts them at z = 0 with median 0.39 px residual vs 36.7 px if they were net-top points (z = 0.914). Visual check (frame 300): 12/13 sit where the net meets the sidelines on the ground. SPEC §3 table unchanged.

**Measured (L, CPU, Python 3.13)**
- AC-1.1 (test seed 2026, 60 cams × 10 frames, σ 1.5 px): focal error median 0.11 % (p90 0.31 %, max 0.37 %); 3-D reprojection median 0.26 px; ground back-projection median 0.7 cm; `reprojection_error(seq[0])` median 1.87 px (noise floor for σ 1.5). Seeds 1/7 similar. Single frame: focal median 0.26 %.
- AC-1.2: camera-centre error median 0.010 m (max 0.029) for lr / tb / both.
- AC-1.3 `analyze data/test.mp4 0–60 s`: 17 court calls, 13 usable samples, all court_ok, static lock at t = 3.27 s, 1 segment, 0 re-calibrations, focal 406.5 px, **reproj_err_px mean 1.01** (median 0.97, max 1.58); `pba qc` all 7 PASS (max player speed 7.45 m/s, 5997 player rows); 5.20 processed fps on CPU (analysis incl. calibration 0.4 s). Dense check over 120 s (court every 0.5 s): locked the whole clip, mean 1.08 px, max 2.49 px over 209 court_ok samples, 0 re-calibrations, 10 drift-rejected samples = the sideline close-up cut at 104–109 s (garbage kps, focal fits 30 000+ px → not court_ok; 6 of them looked like a "both" relabelling). The acceptance test (0–10 s) passes.
- AC-1.5 (20 low cameras): focal error median 0.21 % (max 0.87 %); near-half ground error ≤ 3.0 cm on every camera; reprojection median ≤ 1.81 px. Round trip exact.
- AC-1.4 interim own1 with QC points: focal 866.2 px (QC 869.0, −0.3 %), centre (3.27, −3.55, 1.48) m, principal point refined to (646.7, 373.7), point residual mean 1.84 px (max 4.87 px at `center_top`, warned), disagreement with QC's camera over court + net mean 1.21 px (max 3.00).
- `pba calibrate /home/claude/own/own1.mp4 --points qc/fixtures/own/own1_calib_gt.json --out calib.json` OK; `pba analyze own1.mp4 --calib calib.json --start 0 --end 20`: 600 frames, court_calls 0, 1.80 processed fps (CPU, 1276×718), `pba qc` all PASS, 1692 player rows (≈ 2.8 of 4 per frame — players on adjacent courts / near players cut by the frame: M2).
- own1 automatic path (court model on 4 frames): 7–11 kps with conf ≥ 0.5 but 20–45 px away from the manual camera; per-frame fits self-consistent (2.5–6 px) with focal 995–1452 px → no lock → the new "no static-camera lock … run `pba calibrate`" warning fires. Note the "< 6 confident kps" warning alone would NOT fire on own1 (wrong points have conf ≥ 0.5).
- `pytest -q`: 284 passed, 174 skipped (later milestones gated); `tests/acceptance/test_m1.py` 31 passed / 1 skipped ([OWN] video placeholder) incl. slow AC-1.3; Python 3.10.20 venv: `test_calib.py`, `test_pipeline.py`, `test_m1.py` (minus slow) 61 passed with FutureWarnings as errors. `ruff check .` / `ruff format --check .` clean.

**Known gaps / notes for QC**
- Broadcast cuts: a cut to a non-court view between court samples (or a non-self-consistent sample) keeps the locked camera, so feet in such shots are mapped with the wrong camera; court sampling stays 2 s / 30 s. Shot-cut handling = M8.
- The interactive `pba calibrate` window was not exercised on a display here (headless container); its state/drawing logic is unit-tested. Please try it on W.
- k1 is off by default (`calib.refine_k1`); proper 1080p footage may need it — re-check AC-1.4 then.
- `lock_motion_px` 1.5 is validated only on 640×360 broadcast (lock after 3 samples); AC-1.4 automatic lock on proper club footage pending.
- `pip install -e` in this worktree re-pointed the system-wide editable install to the m1 worktree; reinstall from the QC checkout before running QC's `pba`.

## Questions
_(builder → QC)_
- (M2) `id_switches` coin-flip → **fixed by QC** (CLEAR-MOT), see QC log. SPEC additions proposed in M2 (`FrameDetections.appearance`, team/number convention, cut-box foot points, occlusion bridging, new `players.*` keys, removal of `bottom_border_px`/`smooth_window`): **accepted in principle**; QC writes them into SPEC when M2 merges. Cut-box foot points stay only with the F-M2-1 restriction.
- M1 additions not yet in SPEC (please add to §5.3/§8 if accepted): `pba calibrate` + `pba analyze --calib`, `calib.json` format (above), `calibration.json` per-run diagnostics, new `calib:` config section, extra `metrics.calibration` fields (incl. `warnings` list), `MatchData.calib_timeline`, `analyze_detections(..., camera=)`/`analyze_video(..., camera=)` kwargs.
**QC answers 2026-11-07:** (1) metrics shapes accepted as proposed, BUT where `tests/acceptance/test_metrics.py` reads a different path/shape, the test wins — read it before M5. (2) `detections.jsonl.gz` + `pba reanalyze DIR`: accepted, added to SPEC §8. (3) Milestone gating: done by QC via `qc/CURRENT_MILESTONE` (now 1). (4) Env: QC now uses its own checkout `/home/claude/qcwt`; builder, run from your worktree and `pip install -e .` there.
- metrics.json shapes I chose where SPEC §7 is not explicit (please confirm or correct before M5): K8 as two keys `K8_speedup_count` {count} + `K8_speedup_win_rate` {rate}; K24 as `K24_points_won_on_serve`, `K24_points_won_on_return`, `K24_side_outs` {count}; K6 extra `pct_at_opp_contact`; K18 extra `pct_time_2_4m`; K11 `{"counts": {net,out,two_bounce,nvz}}`; K14 `{"soft": dist, "drive": dist}`; K15/K16/K17 `{"value"}`; K22 `K22_technique: {check: {counts, pct}}`; per-player `heatmap`; `match.n_rallies`; `score.parity_violations`; extra `meta`/`calibration` fields.
- `detections.jsonl.gz` is written to every analyze out dir (≈160 KB per minute at 640×360) and `pba reanalyze DIR` re-runs analysis from it — OK to keep as an addition to SPEC §8?
- AC-0.1 says full `pytest -q` passes, but M2/M4/M5/metrics acceptance tests gate on "table non-empty" / "metrics has players", and M0 deliberately fills players (fixes #2/#5), provisional rallies (#4) and the metrics skeleton (SPEC §7 layout with nulls). So those 27 tests run and fail instead of skipping. I did not empty those tables or stub out `compute_metrics` to force skips, because that would hide working M0 code. Please choose: gate them by milestone (e.g. a `PBA_MILESTONE` env var or marker), xfail them until their milestone, or tell me to make `compute_metrics` raise NotImplementedError until M5 (that alone clears only the test_metrics part).
- Environment on L: the system-wide editable install (`/usr/local/bin/pba`, `import pickleball_analysis` outside a checkout) currently resolves to `/home/claude/qc-m0`, not this branch's worktree. My smoke runs used `python -c "from pickleball_analysis.cli import main; ..."` from the worktree root. Run QC's `pba` from the checkout under test, or reinstall `pip install -e .` there first.
