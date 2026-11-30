# CURRENT archive — M7 round 4 (builder log and questions 78–79, verbatim as handed back in `19bc76b`)

Archived by QC on 2026-11-29 with the M7 round-4 verdict and M7's close (ACCEPTANCE M7, DECISIONS D35).

## Builder log
### M7 round 4 (builder, 2026-11-29) — A0 `6e0c0ac`, A `8879d60`; evidence [`M7_ROUND4_EVIDENCE.md`](M7_ROUND4_EVIDENCE.md)
M7 round 3's log and questions 76–77: [`archive/CURRENT_m7_round3_2026-11-29.md`](archive/CURRENT_m7_round3_2026-11-29.md).
- **Hypothesis:** a coach finds what to work on in the first screen and can check it on video.
- **A0:** K3's `rally_ids` / `evidence` are its arrivals, the never-arrived a list apart (value: seconds left); K6 counts
  3.23–4.50 m from the net only (`metrics.transition_margin_m` 0.5), dwell and share. QC's fixture: A1 / A2 0.739 → 0.400 s,
  B1 0.378 → 0.217, B2 0.472 → 0.267, B2's share 1/6 → 0/6; `test_metrics.py::test_K6_transition` wants the old: **Q78**.
- **D-PUB (final runs from a worktree at A0):** 21 / 21 guarded tables byte-identical to round 3; only K6 moved, −47 to
  −77 % per player (Orlando A2 2.48 → 0.56 s; Daytona B2 2.76 → 1.20 s); `pub_score` Daytona .878 / .879, 21 / 41;
  AC-4.1 82 / 82; AC-4.7 carry = round 3's values.
- **Fixes:** Orlando B1 K10, A2 K20, B2 K20; Daytona A1 K10, B1 K10, A2 K20; women A1 K20, B2 K20, A2 K20. Every K6
  item left (Daytona B2's d 3.52 → 0.40). My look at the three new ones: Daytona A2 3 / 5, women A2 3 / 5, Orlando B2
  not judged (far player); the other six are round 3's items, QC-judged.
- **A (SPEC v2.21):** `#trust`; fixes as cards (gap in the KPI's unit, bullet, chips, closed method); `diem-manh`; cards
  one row per target (ok / gap / na, bullet, "—" under `min_n`, definition as `title`); nine detail sections closed,
  print opens them (A4); AA palette; trends: n < `min_n` hollow and off the line, target dashed.
- **QC's Playwright JS by hand** (fixture + 3 reports): fixes end at 409 / 457 px at 1440 × 900, the first at 470–498 px
  at 390 × 844; nothing hidden; 0 texts under AA. An A4-width (703 px) check with the print rules: none of Daytona's 18
  tables wider than the page. Reports 161 / 180 / 100 kB.
- **Trust line** 6 / 60, 4 / 52, 4 / 35 read clearly (**Q79**). Strengths all K12 0–3 %: decoded errors only.
- **Tests:** test_m7 19 + 7 Playwright skips (QC, on L); unit 673 passed; acceptance 347 passed, 6 failed (5 carried
  test_m4, values = round 3's; test_K6_transition, Q78), 15 skipped; ruff clean. Budgets: report 829 / 900 (3 keys),
  trends 150 / 300, technique 785 / 800 (15), ball + event 1,750 / 1,750.
- **AC-7.4** (s): reanalyze wall 1,391 / 898 / 670 (women's under the unit suite); women's ball stage 104.1 idle (≤ 132;
  175.6 under load); keyframes 796 / 632 / 475; clips 635 / 771 / 211; report 4.1 / 3.9 / 2.8; trends 0.8.
- **Not verified here:** Playwright on L, the fixes by eye (QC), the rolling mean on named footage.

## Questions 78–79
78. **QC's `test_metrics.py::test_K6_transition` contradicts `test_m7.py::test_ac_7_1_k6_margin` (M7 round 4 A0, Answer 77).**
    - Both read K6 on the same fixture (`make_matchdata`), and both cannot pass.
    - The M5 test expects K6 without a margin: A1 / A2 0.739 s, B1 0.378, B2 0.472; shares 2/4, 2/4, 1/6, 1/6.
    - SPEC v2.21's margin, as `test_ac_7_1_k6_margin` expects, gives A1 / A2 0.400 s (within 0.05 of 0.41), B1 0.217,
      B2 0.267. The shares become 2/4, 2/4, 1/6 and 0/6: at 12.0 s B2 stands 4.79 m from the net, inside the 0.5 m
      margin of the 5.0 m edge.
    - I built v2.21, so `test_K6_transition` now fails; it is the one new acceptance failure.
    - I read "a row counts as transition only beyond the margin" as covering both of K6's numbers, the dwell and
      `pct_at_opp_contact`.
    - Options: (a) QC updates `test_K6_transition` to these values, as built; (b) the same, but the share keeps the old
      zone (only the dwell takes the margin), which puts B2's share back to 1/6. I would choose (a).
79. **What counts as a rally "read clearly" in the `#trust` line (SPEC v2.21 does not define it).**
    - As built, a rally reads clearly when it has no review flag except `score_mismatch` (the line already calls the
      score an estimate) and `manual_correction`. `chat-luong` shows the same "rõ / cần xem lại" per rally.
    - D-PUB: Orlando 6 / 60, Daytona 4 / 52, women 4 / 35 (`runs/m7r4/trust_counts.log`). `low_identity_conf` is on 51,
      39 and 29 rallies, and is the only blocking flag on 24, 7 and 6; `start_from_flight` is on 6, 19 and 18.
    - Options: (a) as built; (b) count only the flags that put the rally's own events in doubt (`identity_doubt`,
      `inferred`, `calibration_unlocked`, `uncertain_line_call`), leaving `low_identity_conf` and `start_from_flight`
      to `chat-luong`. That would read 36 / 60, 30 / 52, 28 / 35.
    - I would keep (a) until D-OWN's fixed camera shows what its identity flags look like. QC / owner decide; it is
      one set in `sections_maps.READ_OK`.

