# CURRENT archive — M4 round 2 (builder log and questions 37–40, verbatim as handed back in `9e6e2ef`)

Archived by QC on 2026-11-24 with the round-2 verdict (ACCEPTANCE M4 › Verdict round 2, Answers 37–40).

## Builder log
### M4 round 2 (builder, 2026-11-23) — A `4c0101e`, B `cc9ec2f`; [`M4_ROUND2_EVIDENCE.md`](M4_ROUND2_EVIDENCE.md), sample `M4_ROUND2_AUDIT.jsonl`
- **A:** simulator truth (8 scenarios, seeds 1001–1008) is the scorer's second domain, with a per-domain base in
  training only. The fit is recorded, not used: it fails `pub_score` Daytona (dead after .15), so round 10's constants
  stay.
  - AC-4.6 sim hit recall .894 / .761 → **.952 / .826 (PASS)**; shot idx .885 → **.993 (PASS)**; two-bounce 7 → 13/18.
  - LOCO retention 172 → 173/216, dead-time contacts 22/81, `pub_score` .878 / .848 / .05.
  - Serve-only sim rallies 2/11 (F-v2-52 stays).
- **B:** the next serve's team and server decide the winner.
  - One point is inferred only between two seen serves. When the serve contradicts both winners, the ball's end
    stands, flagged.
  - Kitchen faults come from ankles projected at their height (`pose.ankle_height_m` 0.09). A fault after which its
    team plays on was none. `reanalyze` takes the match format from the config.
- **B, D-SYN (A → A + B):** rallies 42 → 43/43 (one inferred, not at a missed rally), winner 34 → 37/43, two-bounce 13 →
  14/18. Finals 1–0, 9–1, 10–8 (seed 201 ends early since A); parity 4/4 + 2/12; kitchen 8 → 7/9 (no pose there).
- **B, D-PUB:** kitchen faults O / D / W 5 / 10 / 3 → 3 / 1 / 0; `pub_score` .878 / .879 / .05 PASS; players identical;
  women 79.4 s.
  - Daytona winner 25 → **21/41**, server 20/27 → 15/22: positions name no server (Answer 34); 11 points have no
    winner, 8 of which A had right (Q37).
- **Own sample (fresh seeds):** hit / bounce precision O .949 / 1.000, D .897 / 1.000; hitter .964 / .923; recall .797 /
  .714.
  - AC-4.5 bounces Orlando .810 against .952: one dead bounce is new on the pair with round 10 (OR42P071, A). That
    is a **breach by the letter** (Q40); every other reading is not worse.
- **Tests:** unit 513 passed; acceptance 249 passed, 6 failed (round 1: 11). The 6 are `test_m4`'s winner, shot type,
  two-bounce, finals, parity and kitchen. Budgets OK.
- Questions 37–40: a server from positions, the momentum window's coverage, which `unknown`, the AC-4.5 breach.
Round 1's log and questions 33–36: [`archive/CURRENT_m4_round1_2026-11-23.md`](archive/CURRENT_m4_round1_2026-11-23.md).

## Questions 37–40
37. **May court positions name the next server after an unseen serve?**
    - Answer 34 says positions set `parity_ok` only, so B names a server only from a seen serve.
    - At server 1, the serving team serves next whoever won. Only the server's identity tells, and after an unseen
      serve it is unknown, so a rally without a ball-based end gets no winner.
    - On Daytona, 11 of 41 points have no winner, 8 of which A had right. Round 1 and A named the server from positions: winner
      per point 25/41 (A) against 21/41 (A + B).
    - Naming him would decide a winner, but would never add or remove a point (the count of points still comes from
      the serves). (a) keep it as is; (b) allow positions to name the next server where his serve was not decoded,
      flagged `score_mismatch`.
38. **How much of the momentum window must pose see?**
    - Pose exists only within ±`pose.window_s` (0.14 s) of frames where the ball is in a player's reach: about a
      fifth of the 0.7-s `rules.nvz_momentum_s` window.
    - B reads the seen part:
      - `fault_nvz` if an ankle is seen more than the margin inside;
      - `in_play` if both are seen clearly outside;
      - `unknown` if no frame of the window has both ankles.
    - A step into the kitchen after the seen part is then read as legal. A fault is never called from unseen frames.
    - Reading (a), seen at least once (as now), or (b), seen through the window? (b) makes almost every volley
      `unknown` unless pose runs over the whole window, which raises pose's cost (Question 8: ≤ 2 × clip).
39. **Which `unknown` "never decides a winner"?**
    - I read the brief's sentence as being about a kitchen shot without both ankles. A rally whose last ball lands in
      with no return decoded ends for the hitter's team with reason `unknown` (round 1's "one bounce in and nothing
      after").
    - When the next serve contradicts both winners, B lets that ball-shown end stand, flagged `score_mismatch`.
    - The reviewer read `unknown` as covering such ends too. I measured it: D-SYN parity false alarms 2 → 4/12, Daytona
      winner per point 21 → 20/41.
    - (a) As shipped: the ball's end stands. (b) Such ends never stand against the serve: no winner there.
    - `test_the_balls_end_stands_against_a_serve…` pins (a) until QC answers.
40. **Does one new dead-time bounce in the sample return Part A?**
    - AC-4.5 bounces with dead time false, Orlando: .810 [.594, .925] against .952, worse by the rule.
    - Paired with round 10's build, 3 of the 4 dead bounces repeat. One is new: OR42P071, where A's scorer opens a
      2.5-s rally on a ball dribbling just after a point (774.4–776.8 s; F-v2-41).
    - The paired dev set's dead-time contacts stay 22/81. Every other AC-4.5 and AC-4.6 reading is not worse, or is
      not worse on the pair.
    - By 3d's letter this is a breach of a guard of A. (a) A returns; (b) A stands, with the item as a finding for
      round 3.

