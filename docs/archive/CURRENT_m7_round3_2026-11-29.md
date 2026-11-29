# CURRENT archive — M7 round 3 (builder log and questions 76–77, verbatim as handed back in `8d6cc82`)

Archived by QC on 2026-11-29 with the M7 round-3 verdict (ACCEPTANCE M7, DECISIONS D34).

## Builder log
### M7 round 3 (builder) — A0 `de839eb`, A `360e701`; [`M7_ROUND3_EVIDENCE.md`](M7_ROUND3_EVIDENCE.md)
- **Final runs** `runs/m7r3/final/<clip>`: fresh copies of the frozen runs with round 2's pose and per-clip `scorer.yaml`;
  events, contacts, players, rallies, ball byte-identical to round 2; shots differ in `popup` / `popup_converted` only;
  technique identical (`a0_compare.log`).
- **A0 (a):** `evidence` per player block for the ten target KPIs; fixes link the first 5 moments `clips/<id>.mp4#t=<s>`,
  named "pha N · m:ss"; d rounded to 6 decimals. K3's `rally_ids` include never-arrived rallies (Question 76).
- **A0 (b):** popup → null within 0.2 m of 1.1 m: 15 / 34 / 3 rows (True 8 / 21 / 2, False 7 / 13 / 1). K10 Orlando B1 .47
  (8/17) → .40 (4/10); Daytona A1 .70 (14/20) → .70 (7/10), A2 .35 → .11 (1/9), B2 .58 (11/19) → .56 (5/9). Server back
  (0.5 m): Orlando B2 .50 → .83 (10/12), B1 .14 → .86, A1 .82 → .94; women B1 0/1 → 1/1; Daytona unchanged.
- **A0 (c):** K20 n_track → 0; Orlando A1 .508 (65/128) → .478 (55/115), A2 .400 → .387, B1 .472 → .493, B2 .449 → .455;
  Daytona .438 / .421 / .471 / .494 → .429 / .410 / .477 / .497; women A1 .256 → .263, A2 .500 (19/38), B2 .352 → .333.
- **A0 (d):** `technique.edge_cut_frac` 0.013, 15 / 15 keys. **(e):** cards are fixed-width tables, cells wrap; QC's
  hidden-value script by hand (Chromium): fixture and the three reports none hidden at 1440 and 390, width = viewport.
- **Fixes:** Orlando B2 K1, B1 K10, A2 K6 → A2 K6, B1 K10, A2 K20; Daytona A1 K10, B2 K10, B2 K6 → A1 K10, B2 K6, B1 K10;
  women A1 K20, B2 K20, A2 K6 (same). My thumbnail pre-check, not QC's: items with ≥ 3 of 5 moments showing the fault —
  Orlando 1 of 3 (A2 K6 2/5, B1 K10 2/4), Daytona 3 of 3, women 2 of 3 (B2 K20 not judged); Question 77.
- **A (AC-7.3):** `write_trends` / `pba trends`; `write_report(history)` / `pba report --history` (the current match never
  in its history; names NFC, a BOM allowed, a shared name nobody's); D-PUB `trends/` 120 rows, ids only.
- **Guards:** `pub_score` Daytona .878 / .879, 21 of 41; women ball stage 82.0 s; budgets ball + event 1,750 / 1,750,
  technique 785 / 800 and 15 / 15, clips 420 / 500, report 671 / 700 and 3 / 3, trends 139 / 300. AC-7.4: clips 9.99 /
  11.73 / 4.76 s per clip, keyframes 699 / 532 / 382 s, analysis 209 / 201 / 119 s.
- **Tests:** ruff clean; unit 665 passed; acceptance 342 passed, 5 carried `test_m4` (values = round 2's), 12 skipped;
  test_m7 13 passed, 4 skipped (Playwright, Answer 75; measured by hand). diff-reviewer: A0 twice, A twice.
M7 round 2's log and questions 70–75: [`archive/CURRENT_m7_round2_2026-11-28.md`](archive/CURRENT_m7_round2_2026-11-28.md).

## Questions 76–77
76. **K3's `rally_ids` list the never-arrived rallies too (A0 (a), my reading of SPEC v2.20).** SPEC v2.20 puts every
    evidence moment's rally in `rally_ids[kpi]`, and K3's never-arrived moments are its evidence (first, value null), so
    `rally_ids["K3_kitchen_arrival_s"]` = arrivals ∪ never (`…_never` kept). It departs from SPEC §7 v2.13 ("the
    denominator's rallies; K3 also `K3_kitchen_arrival_s_never`") and Answer 74 ("rally_ids stay the denominator's"); on
    the page the card's K3 links and doi-hinh's "Video (lên vạch)" now include never-arrived rallies while n counts
    arrivals. On D-PUB n_never is Orlando 28 / 28 / 16 / 10, Daytona 13 / 15 / 11 / 14, women 9 / 14 / 6 / 6 against n
    12 / 4 / 16 / 25, 14 / 17 / 14 / 12, 3 / 2 / 3 / 3 (`runs/m7r3/doc_numbers.log`): about half of K3's links on
    Daytona, two thirds or more on Orlando A1 / A2 and on the women; QC's fixture has no never-arrival, so
    `test_ac_7_1_evidence_layout` passes either way.
    Options: (a) as built; (b) K3's `rally_ids` stay the arrivals and the evidence rule excepts K3's never moments
    (their rallies in `…_never`; SPEC v2.20's "every moment's rally is in `rally_ids[kpi]`" would say so).
77. **K6's line / transition boundary is read close to the line (Orlando's K6 item; the exit rule).** K6 counts the
    rows between 2.73 m from the net (NVZ + `kitchen.at_line_max_m`) and `zones.transition_max_m` 5.0 m as transition,
    with no margin. The item players' transition rows within 0.3 / 0.5 m of 2.73 m: Orlando A2 .52 / .68 (in his five
    linked rallies, the medians 0.10–0.38 m behind it; by my eye mid-court on 2 of 5, at the kitchen line on 3), Daytona
    B2 .29 / .45 (0.49–1.06 m; mid-court 4 of 5), women A2 .46 / .55 (0.17–1.47 m; 3 of 5) (`runs/m7r3/k6_check.log`,
    `runs/m7r3/final/fixcheck/`). Orlando A2's rows are within the 0.5 m Answer 70 allowed at the baseline (the foot
    point's error at the kitchen line was not measured this round): Answer 70's case, for K6. Options: (a) as SPEC
    v2.20 (QC's eye check and the exit rule decide K6 on D-PUB); (b) a K6 margin like Answer 70's — a row counts as
    transition only beyond 2.73 m + a margin (a `metrics:` key, e.g. 0.5 m; K11's zones unchanged), in a later round;
    (c) K6 leaves the default targets until D-OWN measures it.

