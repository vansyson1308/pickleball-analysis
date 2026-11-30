# CURRENT archive — M4 round 3 (builder log and questions 41–42, verbatim as handed back in `25c9bb4`)

Archived by QC on 2026-11-25 with the round-3 verdict and the M4 close (ACCEPTANCE M4, DECISIONS D25).

## Builder log
### M4 round 3 (builder, 2026-11-24) — A `7356e82`, B `166f8ad`; [`M4_ROUND3_EVIDENCE.md`](M4_ROUND3_EVIDENCE.md), sample `M4_ROUND3_AUDIT.jsonl`
- **A, shot types from the physics fit:** reconstruct's own candidate fits, refit (launch, apex and landing carried to
  the floor, incoming speed capped by physics); SPEC 5.7's rules with the existing `shots.*` keys, in QC's order; a rule
  that cannot be told makes the shot `unknown`. It moves no contact, event or rally (8 simulator scenarios, 3 clips).
  - AC-4.2 shot type .222 → **.908 (PASS)**. D-PUB: of the shots A types (after the return) 163/180, 218/244, 65/70 are
    `unknown`, mostly without a fitted flight (likely F-v2-36).
- **B, kitchen with ankles (F-v2-57):** the product never read the stream's own keypoints; without a frozen pose it now
  builds the pose from them. `test_nvz_faults_called_with_pose` 0/15 → **13/15 (PASS)**, false 0/124.
  - A shot whose own check cannot be told stays `unknown` at the rally's end: `test_nvz_faults_reported` 7 → 8/9.
  - Answer 38: `nvz_seen_frac` in the hits' attrs. Answer 37 (b), literally: 0 servers named on the simulator and the
    roster clips, 2 on women, no winner changed; the diagonal extension is Question 42.
- **D-SYN at M4's close:** PASS AC-4.1 82/82, shot idx, shot type, kitchen with pose, AC-4.6; rally count 43 passes by
  coincidence (42 decoded + 1 inferred, 3 true rallies unpaired).
  - FAIL: winner (40 of 43 paired), two-bounce 14/18, finals 0/3, parity false 2/12, kitchen without pose 8/9. Root
    causes (sim-diagnose): contact candidates, the decoder, identity swaps; none in the outcome stage (evidence, table).
- **Guards:** events are round 2's except attrs: no dead-time event added (F-v2-56), every sampled error pairs to round
  2's build (vs round 10's, Orlando hits read worse, 3 of 4 errors new since M4 rounds 1–2: QC's audit); players
  byte-identical; `pub_score` Daytona PASS; budgets unchanged. Stage O / D / W 190.5 / 203.0 / **113.6 s** (≤ 132;
  round 2 127.1 / 140.4 / 79.4); about half of women's rise is A's refit.
- **Carried to M5 (D-PUB, LOCO):** Daytona winner / server 21/41, 15/22 (30 of 41 points have a build winner; 19 of 20
  wrong points on a flagged row); retention 173/216, dead-time 22/81; kitchen 3 / 1 / 0; women 16/36.
- Own sample (268 rows): in-play hits O / D / W .949 / .916 / .740, bounces 1.000 / .874 / 1.000, hitter .982 / .871,
  recall .775 / .760; Daytona dead-time bounces .657 (worse by the rule; all 7 emitted by round 2's and 10's builds).
- Tests: unit 522; acceptance 251 passed, 5 failed (the five above), 61 skipped; ruff clean. Questions 41–42 below.
Round 2's log and questions 37–40: [`archive/CURRENT_m4_round2_2026-11-24.md`](archive/CURRENT_m4_round2_2026-11-24.md).

## Questions 41–42
41. **A budget for the new shot-type module?**
    - Part A's typing is a new module, `events/shot_types.py` (212 lines). It adds no `shots:` key: it reads the 16
      SPEC defaults already there.
    - It touches no capped file. The ball + event group, which holds `physics/flights.py`, is at its 1,500-line cap,
      so the typing calls the physics fit (`physical_arcs`) rather than adding outputs there.
    - Room in that group would also let the typing reuse `reconstruct`'s fits instead of refitting them: about 19 s of
      women's 113.6 s stage (27.0 of 164.4 s on a busy PC, scaled).
    - (a) Cap `events/shot_types*.py` at 250 lines in `keys.py`. (b) Count it in the ball + event budget, which would
      then need room.
42. **May the formation name the server diagonal to the returner when both serving players stand back?**
    - Answer 37 (b) names "the serving team's player behind the baseline", and that is what ships. In doubles both
      serving players usually stand back, so the literal rule rarely names anyone: 0 servers on the simulator and the
      roster clips, 2 on women.
    - Measured, the extension (both behind → the one in the court diagonal to the returner) names all 10 unseen serves
      on the simulator and 21 of 44 on D-PUB. It reads the returner's identity as well as positions.
      - Gains: `end_change_match` winner 37 → 38/40 paired; Daytona winner per point 21 → 23/41 and server
        15/22 → 19/26.
      - Costs:
        - `test_nvz_faults_called_with_pose` 13/15 → 12/15 = .80 < .85. The server is named right (B1, 90.5 s), but
          the next decoded serve is read as B2, and "partner serves next" overrules a true kitchen fault.
        - AC-4.2 rally count 43 → 42, so `test_ac_4_2_rally_count_exact` fails. The named server removes the inferred
          row at 426.1 s, which Answer 37 says positions never do.
        - Women winner 16 → 15/36; Orlando parity false 25 → 37 of 63.
    - (a) Keep the literal rule (as shipped). (b) Allow the extension, accept the kitchen and rally-count gates'
      shortfalls, and let a position-named server remove an inferred point.

