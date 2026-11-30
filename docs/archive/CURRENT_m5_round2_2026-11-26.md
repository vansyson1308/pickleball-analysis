# CURRENT archive — M5 round 2 (builder log and questions 47–50, verbatim as handed back in `6b0788d`)

Archived by QC on 2026-11-26 with the M5 round-2 verdict (ACCEPTANCE M5, DECISIONS D27).

## Builder log
### M5 round 2 (builder, 2026-11-26) — A `a4a84df`, B `ed63894`; [`M5_ROUND2_EVIDENCE.md`](M5_ROUND2_EVIDENCE.md), audit `M5_ROUND2_AUDIT.jsonl`
- **A, each change measured alone (8 scenes; LOCO D-PUB with HEAD's models), then together:**
  - a4 (Answer 43): one team's zones on one side < `rally.min_dead_s` apart are one setup; coming back in costs no
    setup at the serve or return. Seed 201 49 → 47 rallies, kitchen without ankles 8 → 9/9 (PASS); D-PUB roster hits and
    bounces identical, Orlando 104.2 + 106.8 one point (frames checked). The dead-ball clock (.854, 14/52) and two other forms
    (retention 171; two Daytona bounces lost) were measured and not shipped.
  - Answer 44: the bounded flight start, `start_from_flight` 6 / 19 / 18 rallies; winner +1 pair (159.0); no event changes.
  - Answer 45: `identity_doubt` (1.0 m); a doubted read overrules no decoded fault where no point is inferred, and
    parity skips that team. Two-bounce 15 → 16/18; parity injected 4/4 → 1/4, false 2/12 → 1/12 (Question 47).
  - A: winner 39 of 42 paired, two-bounce 16/18, finals 1/3 (201 exact), parity 1/4 · 1/12, kitchen 9/9; rally count,
    shot idx 1.000, shot types .912, kitchen with ankles 13/15 held.
  - a3 not shipped: R2 (one-shot rallies ×10) raises the fault rallies' P(play) .56 → .79 (R1 .52) but pairs none
    (the fault's start cost 2.94); the refreshed corpus alone breaks rally count and shot idx (Question 48).
  - AC-4.7 still short (winner, two-bounce, finals, parity): every miss traced; nine of the 12 unpaired true rallies
    are one-shot serve faults.
- **B:** shot columns (`attack_height`, `popup`, `popup_converted`, `receivers_at_line`) and K1 rates, K2, K6, K8 by
  height, K10 converted, K11 by zone / shot type, K12, K5 by receivers. `test_metrics.py` 26/26, `test_m5.py` pass,
  schema requires every new key. D-PUB: every KPI per clip with num / den and coverage (evidence); readings Question 50.
- **Final runs** (`pba reanalyze` at `ed63894`, idle): roster hits / bounces as round 1, women +1 true hit, players
  byte-identical; Daytona `pub_score` .878 / .879 PASS; dev 173/216, 22/81, 13/52; women stage 81.8 s.
- **Own sample (fresh, 260 rows):** in-play hits O / D .966 / .948, bounces 1.000 / .945, hitter .964 / .888, recall
  .754 / .711; dead time false hits .933 / .916, bounces .952 / .852. Not worse on any reading; paired, every
  sampled false, dead or missed contact is round 1's too.
- **Tests:** unit 552; acceptance 282 passed, 4 failed (AC-4.7: winner, two-bounce, finals, parity), 39 skipped. Questions 47–50 below.
M5 round 1's log and questions 43–46: [`archive/CURRENT_m5_round1_2026-11-26.md`](archive/CURRENT_m5_round1_2026-11-26.md).

## Questions 47–50
47. **Answer 45's parity clause costs three of the four injected parity errors. Keep it?**
    - The 1.0 m trigger fires on 29 / 43 and 11 / 20 simulator rallies and 20 / 62, 20 / 52, 6 / 35 D-PUB rallies:
      partners pass each other when they switch courts after a won point.
    - Shipped as answered. `parity_errors` (`runs/m5r2/parity_trace_AG.log`): injected flagged 4/4 → 1/4, false 2/12
      → 1/12. The reads at 142.5 and 154.4 s were right (true A2); only 205.9 s was a swap. Without the clause
      (`D45ns`): 4/4, 2/12. Neither passes AC-4.3.
    - The score part: two-bounce 15 → 16/18. On Orlando it fixes three winners the scoreboard confirms (319.82, 764.83,
      774.36), and invents one point at 344.83 (frames: dead time).
    - (a) Keep the clause. (b) Drop it; the score part stays. (c) A narrower trigger (QC's number).
48. **a3: oversampling raises the serve faults' P(play) but pairs none. May the serve-fault cost change?**
    - R1 (+2 serve-fault scenes, seeds 1009 / 1010) and R2 / R3 (one-shot rallies' candidates ×10 / ×30), LOCO:
      - median P(play) of the 12 fault rallies' candidates: HEAD .56, R1 .52, R2 .79;
      - with A: 42 paired under all three, correct 39 / 38 / 38; R3 breaks the rally count;
      - R0 (today's candidates, the old scenes) breaks the rally count (44) and shot idx (.921).
    - A one-shot fault ends from the serve state at the start cost S = 2.94, so at .79 staying dead is cheaper. The
      oracle pairs 6 of 12 with the serve at ≥ .95, and 11 of 12 with the whole rally at ≥ .95. S also prices every
      start and a setup's going on.
    - (a) Leave it: nine serve faults stay unpaired. (b) A separate, fitted serve-fault constant (a decoder change).
      (c) The fitted transitions under Answer 33's guards (start 1.90 in HEAD's model; moves every start).
49. **Answer 44: may the flight start chain back through a held or bounced ball?**
    - Detections link back from the first event over gaps ≤ `hits.link_gap_s`, so a ball in the server's hand links
      too, and such a start reaches its bound. That is a gap against "the ball's first observed flight".
    - Measured: 6 / 19 / 18 starts move: roster clips by 0.07–1.15 s; women up to 0.97 s, plus one at the 2 s bound.
      No hit or bounce changes; K18's in-rally frames grow by 1–8 %.
    - (a) Keep it. (b) Add a motion test (a new threshold).
50. **B: readings where SPEC v2.13 leaves a choice (QC's fixtures pass with them). Keep them?**
    - `popup` on every soft shot, the serve and the return included (SPEC 5.7: "a soft shot"). The two-bounce rule
      makes neither attackable in the air. Alternative: from shot 3 on.
    - `receivers_at_line`: within `kitchen.at_line_max_m` of the NVZ line on either side (SPEC 5.7's words), 1.53–2.73
      m from the net. That is a third "at the line" beside K3 / K4's (2.13–2.73 m) and K6 / K11's line zone (0–2.73 m).
      Alternative: the line zone.
    - `K8_speedup_win_rate` per speed-up shot; K5's win rate is per rally. Alternative: per rally (D-PUB has no speed-up
      yet).
    - `K1_serve_in_rate` over every serve, an `unknown` outcome as not in. Alternative: known outcomes only (53/54,
      32/32, 14/16 known).
    - For information:
      - K1 / K2 count no landing on the hitter's own side;
      - K2's 1.5 m share reads `metrics.serve_depth_good_m`;
      - K11 by zone needs a contact point;
      - K12's "error" is any error or fault.

