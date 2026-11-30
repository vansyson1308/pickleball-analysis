# CURRENT archive — M5 round 3 (builder log and questions 51–55, verbatim as handed back in `89596dd`)

Archived by QC on 2026-11-27 with the M5 round-3 verdict and M5's close (ACCEPTANCE M5, DECISIONS D28).

## Builder log
### M5 round 3 (builder, 2026-11-27) — A `eb379b9`, B `56d9cae`; evidence [`M5_ROUND3_EVIDENCE.md`](M5_ROUND3_EVIDENCE.md)
M5 round 2's log and questions 47–50: [`archive/CURRENT_m5_round2_2026-11-26.md`](archive/CURRENT_m5_round2_2026-11-26.md).
- **A, AC-4.7** (each change on the 8 simulator scenes and LOCO on D-PUB):
  - (a) parity reads every team: injected flagged 1/4 → 4/4, false alarms 1/12 → 2/12;
  - (b) an inferred point needs a formation (either team, Question 54): simulator inferred 7 → 1 (6 false removed,
    the true one kept); Orlando 344.83 (F-v2-62) and 849.32 removed (dead time on the frames); Daytona's real 865.00 kept;
  - (d) the next floor point, as written: one simulator end; F-v2-63's nine have no floor candidate (Question 52);
  - (c) serve-fault constant fitted 1.16 / 0.50 / 0.77: pairs 2 of 10 faults, breaks Daytona (one per point .879 →
    .848, winner 21 → 19/41); recorded, not used (Question 51; A's commit body says "1 of the 9").
- **At M5's close:** AC-4.1, AC-5.1 (32/32), AC-5.2, AC-5.3 PASS; AC-4.7 FAIL (to the owner, root causes traced);
  AC-4.4 .512 carried; AC-4.5 / 4.6 events unchanged, QC's sample decides.
- AC-4.7 still short: winner 39 of 42 paired, two-bounce 16/18, finals 1/3, parity false 2/12; kitchen 9/9. Every miss
  traced: serve faults (F-v2-60), out balls the picture does not show landing, the candidate layer, unseen serves, two
  identity swaps (owner's report).
- **B:** F-v2-64 fixed; Answer 50's readings; b1 landings from bounces; b2 `typed_2d`; QC's fixtures 32/32.
  - b2 with the fits withheld: macro .874 / .850 / .811 (≥ .75). Normal typing .912 → .940 (23 of 25 new types right);
    fitted shots change through the speed-up rule (1 simulator, 4 D-PUB): "unchanged" not met literally (Question 53).
  - D-PUB: serve landings 1 / 5 / 0 → 47/54, 31/32, 10/16; typed shots after the return .09 / .11 / .07 → .34 / .31 /
    .26 (target .50: not reached).
- **Final runs** (`pba reanalyze` at `56d9cae`, LOCO, idle): hits and bounces identical to round 2's on all three clips,
  players byte-identical; rallies 60 / 52 / 35; Daytona `pub_score` .878 / .879 / .05 PASS, winner 21/41; dev 173/216,
  22/81, 13/52; stage O / D / W 140.1 / 145.7 / 81.1 s. No sample: nothing moved.
- Tests: unit 562; acceptance 287 passed, 5 failed (AC-4.7's four and `test_ac_4_2_rally_count_exact`, which round 2
  passed through a false inferred point: a guard, Question 55), 39 skipped. Budgets OK.
- Diff reviews: A twice, B once; findings fixed or in Questions 51–54.


## Questions 51–55
51. **(c) Answer 48: the fitted serve-fault constant breaks Daytona's guards. It is recorded, not used. What next?**
    - Fitted alone by ML (miss, start, end at round 10's values; priors 0; LOCO): 1.159 / 0.498 / 0.771, against round
      10's 2.944.
    - In use, on the simulator it pairs two of the ten one-shot serve faults (201 4.73, nvz_faults_pose 130.50). The
      other eight have candidates at P(play) ~.56, which bring ~0.5 in log-odds, below even 0.77.
    - In use on Daytona: one rally per point .879 → .848 and winner per point 21 → 19 / 41. Contacts inside a point open
      one-shot rallies (547.1–565.7, 858.1–869.7). Rallies 62 / 52 / 35 → 63 / 57 / 43; finals Daytona 6–8 → 8–10,
      women 20–11 → 6–7.
    - Shipped: the fourth constant and its fit. The models keep the start cost in use, so decoding is round 2's;
      `--transitions round10_serve_fault` reproduces the variant.
    - (a) Leave it: the serve faults stay unpaired, root cause the scorer's P(play) for them (F-v2-60), to the owner.
      (b) Ship it with a guard against a one-shot rally inside a live point (a new rule). (c) Another direction.
52. **(d): the brief's floor point exists for none of F-v2-63's nine. Allow other evidence?**
    - Shipped as written: a decoded bounce, else a floor candidate that is the first candidate within
      `rally.lost_ball_s`. A far-half point read in after a near-side hit is left out, since a ball at the net shows
      there too.
    - It changes one simulator end and no D-PUB rally.
    - Why the nine have no floor point:
      - drives behind the near baseline leave the picture at their bounce (no velocity change after it, so no floor
        candidate);
      - lobs leave the picture in flight;
      - two are decoded with their last hits missed.
    - Measured, not shipped:
      - (i) the ball's ray bound. The ball lies between the camera and its ray's floor point, so a far player's ball seen
        wholly beyond the camera-side baseline is out. On the simulator it gives 10 out ends, all ten true (winner 39 →
        40 of 42; 202's final 9–0 → 10–0). On D-PUB it changes two Orlando ends (39.71 → net, 890.52 → out; winners
        unchanged; not checked on the frames). It projects airborne detections through the floor plane, as an upper
        bound, and AGENTS.md forbids that outright.
      - (ii) the last shot's physics fit carried to the floor (allowed). It would also reach the lobs, but its depth on
        D-PUB is unverified (F-v2-36). Not measured.
    - (a) Leave it. (b) Allow (i) as an exception to the rule. (c) Allow (ii).
53. **b2's "normal typing unchanged": the simulator's macro rises. Is that your reading?**
    - With `typed_2d` the macro is .940 / .975 / .970 (was .912 / .939 / .962). Shots without a fit now get types: 25
      changes on the 8 scenes, 23 of them the truth.
    - Fitted shots change through the rules that read the shots before them: on the simulator one (full_game_203
      4932, `unknown` → `speedup`, the truth); on D-PUB four (Orlando 17086, 18537; Daytona 3508, 8146: `unknown` →
      `drive`). Read literally, "unchanged" is not met.
    - With the fits withheld (the ship bar): .874 / .850 / .811.
    - (a) Accept: no fitted shot's own evidence is read differently. (b) Require fitted shots to read only fitted types
      before them (a code change; the ball + event group is at its cap, 1,750 / 1,750).
54. **(b): an inferred point needs a formation of either team, not only the server's. Keep that?**
    - As written ("a setup of the team that would have served it"), Daytona's real missed point 858.1–869.7 goes:
      - the engine's server number had drifted and names B, while the formation in the gap is A's (863.5–869.75);
      - one rally per point then falls .879 → .848, a guard.
    - Shipped: any formation after the rally's end and before the next serve's own (a team's setups less than
      `rally.min_dead_s` apart are one).
      - Removed: Orlando 344.83 (F-v2-62) and 849.32, both dead time on the frames, and all six false simulator points.
      - Kept: the true simulator point (nvz_faults_pose 212.53) and Daytona 865.00.
    - Its risk: a receiving team standing deep and still before the next serve's formation counts as a formation, so a
      dead-time inference can pass where receivers wait at the baseline.
    - (a) Keep either team. (b) The server's team only, with Daytona's guard read without that point.
55. **A guard breach: `test_ac_4_2_rally_count_exact` passed in round 2 and fails now (42 vs 43). Accept it?**
    - In round 2 it passed only through two errors that cancel: end_change_match's 42 decoded rallies plus one false
      inferred point (426.12: no true rally in its gap) made 43, while the true serve fault 250.50 stayed unpaired.
    - A removes the false point. Its "formation" (B, 423.5–424.75) is a piece of the formation B served 419.83 from,
      1 s apart. Merging such pieces (as `point.groups` does) was the diff review's finding.
    - The count is now 42: the decoded rallies, short by 250.50, the same unpaired serve fault the winner gate fails on
      (F-v2-60).
    - Passing it again would mean keeping a point the frames of the simulator do not have.
    - (a) Accept: the gate fails for its true cause. (b) Do not merge formation pieces: 426.12 comes back and the count
      reads 43 again.

