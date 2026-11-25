# CURRENT archive — M5 round 1 (builder log and questions 43–46, verbatim as handed back in `e09e55a`)

Archived by QC on 2026-11-26 with the M5 round-1 verdict (ACCEPTANCE M5, DECISIONS D26).

## Builder log
### M5 round 1 (builder, 2026-11-26) — A0 `f56b1e9`, A `4dba6ca`, B `065a8be`; [`M5_ROUND1_EVIDENCE.md`](M5_ROUND1_EVIDENCE.md), sample `M5_ROUND1_AUDIT.jsonl`
- **A0:** the shot types reuse `reconstruct`'s fits. Every table is identical (8 scenes, 3 clips). Stage time before →
  after, idle, back to back: women 103.7 → 99.5 s, Orlando 148.2 → 127.1, Daytona 153.2 → 135.3 (F-v2-59).
- **A (AC-4.7):** each cause measured on its own in frozen snapshots (evidence, table). Shipped:
  - a1: a 2-D floor break off the court behind a player behind his baseline, its ground point farther from the camera
    than his feet, is his paddle contact, not foreign;
  - the decoder's own serve counts as observed in the anchors.
  - Simulator: winner 37/40 → 38/41 paired, shot idx .993 → 1.000, two-bounce 14 → 15/18.
  - D-PUB: Orlando +1 true hit, Daytona identical, no dead-time event; Daytona `pub_score` PASS, dev 173/216, 22/81.
- **Not shipped, with cause:**
  - a4: three formation rules fix seed 201's split and the 9th kitchen fault but cost Daytona events (Question 43);
  - a2: a far serve's 2-D break is under the cubic test's noise floor; SPEC's formation break gains nothing (Q44);
  - a3: 10 of the 16 unpaired true rallies are one-shot serve faults (P(play) .15–.72) under the fault prior.
- **AC-4.7 still short:** winner 38/41 paired, two-bounce 15/18, finals 0/3, parity false 2/12, kitchen without ankles
  8/9. The causes: serve faults, out landings at a rally's end not decoded, the a4 split, identity swaps (Question 45).
- **B:** K1, K3, K4, K5, K11, K18, K19 and K20 by SPEC §7, with num / den and rally ids.
  - `test_metrics.py` 18/18; `test_m5.py` 4/4 (K3 median error .025 s, K18 .009 / .008 m); schema valid.
  - D-PUB: every KPI per clip with coverage. K1 and K5 are limited by landing points and `unknown` types
    (F-v2-36 / 58). Readings: Question 46.
- **Own sample (265 rows):** in-play hits O / D / W .982 / .895 / .688, bounces 1.000 / 1.000 / 1.000, hitter .964 /
  .882, recall .775 / .681.
  - One reading is worse by the sample rule: Orlando dead-time bounces .708 (all 6 emitted by M4 round 3's build).
    Daytona recall is .681, not worse (2 windows re-judged blind for a misread label).
- **Tests:** unit 534; acceptance 273 passed, 5 failed (AC-4.7), 39 skipped; women stage 78.3 s. Questions 43–46 below.
M4 round 3's log and questions 41–42: [`archive/CURRENT_m4_round3_2026-11-25.md`](archive/CURRENT_m4_round3_2026-11-25.md).

## Questions 43–46
43. **A formation rule for a4 (a rally split at a setup seen mid-rally): which cost may it have on D-PUB?**
    - Three variants were measured. On the simulator each fixes seed 201's two splits (rallies 49 → 47 = truth, final
      1–0 → 11–8) and the 9th kitchen fault (`test_nvz_faults_reported` 8 → 9/9, PASS).
    - Each changes D-PUB (changed events blind-judged; evidence, "What does not ship"):
      - **A14f** "a fresh setup ends a rally only from its third shot": Daytona gains a dead-time hit (192.49) and
        loses two true bounces; women gains two dead-time events.
      - **A16** "… or after a gap ≥ rally.min_dead_s": Daytona gains a false serve (655.52), an invented point (23
        `parity_ok` flips) and loses the two bounces.
      - **A17** "only after a dead-ball gap ≥ rally.min_dead_s":
        - Daytona gains a true hit (394.04) and QC's false K8D47 (394.74; dev "other false" 13 → 14/52); two points
          merge across the 137.0 change (end matched .878 → .854);
        - Orlando: rallies 63 → 61, one true bounce traded for another;
        - women: +2 true;
        - dev retention 174/216.
    - Shipped: none.
    - (a) Keep none. (b) Ship A17's rule and accept those costs. (c) Another direction from QC.
44. **May a rally opened without its serve start at the ball's first observed flight?**
    - SPEC v2.12 says "the formation's break". That start gains nothing on the simulator, and it was not measured on
      D-PUB (that run crashed). The shipped decoder keeps its start at the first decoded event.
    - The ball-flight start (A14e) pairs end_change_match 159.0 (`test_ac_4_2_rally_winner` +1 pair).
    - On D-PUB it moves 47 rally starts (some across contact candidates or along a held ball) and women's rallies
      35 → 34.
      - Gains: Orlando's false hit 349.23 becomes the true serve 349.15; women +1 true bounce (762.50), −1 false hit
        (387.09).
      - Costs: women +1 dead-time hit (243.24), −1 true bounce (387.49).
    - (a) Keep the shipped start. (b) Allow the ball-flight start, bounded by the last contact candidate (and update
      SPEC).
45. **Identity swaps are the only remaining cause of three simulator misses. May an M5 round unfreeze identity for
    them?**
    - `two_bounce_faults` 109.70: the B1 / B2 tracks swap between 108.9 and 117.3 s. The next serve reads B1 (truth B2),
      and "partner serves next" overrules the true fault.
    - `parity_errors` 53.00: the decoded server's track stands at the true partner. Fixing it alone gives false alarms
      1/12 = .083, within the gate.
    - `full_game_201` 451.2: B2 stands at the true B1.
    - (a) The gates stay short on these cases. (b) Unfreeze identity for the serve read (players then change).
46. **KPI readings where SPEC §7 is open (B):**
    - `rally_ids`: a sibling object per block (KPI key → rally ids, the denominator's rallies; K3 also
      `K3_kitchen_arrival_s_never`). The schema's distribution and rate objects allow no list.
    - K1: a serve that lands in = inside the lines of the receiver's half (no service-court check); faults left out.
    - K3: a player not tracked in the rally is not counted; never at the line is the extra `n_never`, outside n.
    - K4: only rallies where both teams' pairs are tracked.
    - K5: the mix is over third shots with a known type, plus "other"; `unknown` is counted but is not in the mix;
      the win rate is over rallies with a winner.
    - K18: in-rally frames with both partners.
    - K3 / K5: shot 3 counts only when the serving team hits it (Daytona: 39 of 40 third shots).
    - Not built:
      - SPEC's MVP splits K11 by zone × shot type and K5 by `receivers_at_line` and by outcome (the column does not
        exist yet);
      - may they join round 2's fixtures?

