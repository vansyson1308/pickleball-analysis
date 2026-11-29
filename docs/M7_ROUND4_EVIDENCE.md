# M7 round 4 — evidence (builder, 2026-11-29)

Hypothesis (one): **a coach finds what to work on in the first screen and can check it on video.** K3 and K6 read
what they say (A0); the page puts the fixes, the strengths and the cards with their targets first, the detail on
demand, at AA contrast and on A4 (A). Two parts, two commits, each measured on its own: **A0** (`6e0c0ac`) Answers 76–77;
**A** (`8879d60`) SPEC v2.21's page and the trends page's lines. QC's reference: `qc/design/report_v1_reference.html`.

**Final runs** (`runs/m7r4/final/<clip>`, `runs/m7r4/final_run.py`, `final_run.log`). These are fresh copies of the
frozen D-PUB runs, with round 3's `pose.parquet` and each clip's `scorer.yaml` (the leave-one-clip-out scorer; the
women's also carries F-v2-53's rally scoring to 21). Each clip then ran `pba reanalyze --config scorer.yaml`,
`pba keyframes` and `pba clips`, one clip after another, in the order women, Orlando, Daytona.

- **Code.** They ran from a git worktree (`runs/m7r4/wt_a0`) that holds A0's exact code: `git hash-object` equals
  `6e0c0ac`'s for the five changed source and config files (the worktree's unit tests are the older ones). So the
  report work in the main tree could not reach them. The women's first reanalysis ran before diff-reviewer's three
  wording edits were copied in (a docstring, the config comment, `layout.moments` without a NaN branch no caller uses).
  The idle re-run below is on the exact A0 files, and the two runs' tables are the same: the clips cut at 11:13 from
  the first run carry its tables' digest, which equals the re-run's (rallies, shots, ball, players, events;
  `runs/m7r4/women_idle.log`).
- **Timing.** The women's first reanalysis ran while diff-reviewer ran the unit suite. Its ball stage read 175.6 s in
  `run.json` (seen on the console before the re-run overwrote it, recorded afterwards in `women_idle.log`). It was
  re-run on an idle machine for the guard (104.1 s), then `pba keyframes` again.
- **Reports and trends** were written afterwards with `pba report` / `pba trends` on A's code. Before =
  `runs/m7r3/final`.

## A0 — Answers 76 and 77 (SPEC v2.21)

**Built.**
- **K3** (`metrics/kpis.py`): its `rally_ids` and `evidence` are its arrivals (its n). The never-arrived rallies are
  `rally_ids` / `evidence["K3_kitchen_arrival_s_never"]`: t is the contact K3 times from, value is the seconds left in
  the rally after it, longest first.
- **K6** (`metrics/shot_kpis.py` `in_transition`): `metrics.transition_margin_m` is 0.5 (a new key). A players row
  counts as transition only 3.23–4.50 m from the net, for both of K6's numbers (the dwell and `pct_at_opp_contact`). A
  row inside the margin counts as not in transition and stays in the share's denominator. K11's zones are unchanged.
- **Report wording:** K3's link wording only (`report/sections.py`).

**QC's fixture** (`make_matchdata`, K6 mean / share):

| Player | before (no margin) | after (0.5 m) |
|---|---|---|
| A1, A2 | 0.739 / 2 of 4 | 0.400 / 2 of 4 |
| B1 | 0.378 / 1 of 6 | 0.217 / 1 of 6 |
| B2 | 0.472 / 1 of 6 | 0.267 / 0 of 6 |

- `test_m7` `test_ac_7_1_k6_margin` passes (0.41 ± 0.05).
- **QC's `test_metrics.py::test_K6_transition` (M5) expects the no-margin values and now fails: Question 78.**
- B2's share drops because at 12.0 s he stands 4.79 m from the net, inside the far edge's margin.
- `test_ac_7_1_k3_never` passes.

**D-PUB guards** (`runs/m7r4/a0_compare.log`):
- **Tables:** events, contacts, players, rallies, ball, shots and technique are byte-identical to round 3 on all three
  clips (21 of 21 files).
- **metrics.json:** the only KPI block that changed is K6, for every player. Team and match blocks are unchanged, and
  so are K3's n, mean and n_never.
- **`pub_score` Daytona** (`runs/m7r4/pub_score_daytona.log`): end matched .878, one rally per point .879, winner 21 /
  41, server 15 / 22 — the same as round 3.
- **AC-4.1:** `test_score.py` 82 / 82 (`runs/m7r4/ac41.log`). **AC-4.7 and the D-PUB carry never worse:** the five
  carried `test_m4` values are round 3's (Tests below), and the D-PUB tables did not move.

K3 per player: n and n_never are unchanged. What moved is its links: the never-arrived are no longer K3's first moments,
they have a list of their own.

| K3 n / n_never | Orlando | Daytona | women |
|---|---|---|---|
| A1 | 12 / 28 | 14 / 13 | 3 / 9 |
| A2 | 4 / 28 | 17 / 15 | 2 / 14 |
| B1 | 16 / 16 | 14 / 11 | 3 / 6 |
| B2 | 25 / 10 | 12 / 14 | 3 / 6 |

The longest never-arrived per clip: Orlando A2, rally 42 at 605.9 s, 11.0 s left; Daytona B2, rally 28 at 450.0 s,
10.2 s left; women A1 / A2, rally 17 at 407.0 s, 18.4 s left. Some never-arrived have 0.0 s left (women B1 rallies 13
and 19, B2 rally 10): the rally ended at the contact K3 times from.

K6 per player, mean s per rally (share at the opponents' contacts), before → after (n unchanged):

| K6 | Orlando | Daytona | women |
|---|---|---|---|
| A1 | 1.745 (.398) → 0.736 (.195) | 1.655 (.257) → 0.639 (.090) | 1.950 (.462) → 0.534 (.231) |
| A2 | 2.483 (.552) → 0.560 (.168) | 1.866 (.276) → 0.533 (.097) | 2.004 (.450) → 0.599 (.175) |
| B1 | 1.252 (.331) → 0.627 (.183) | 1.690 (.245) → 0.708 (.123) | 0.507 (.071) → 0.249 (.018) |
| B2 | 0.993 (.221) → 0.523 (.118) | 2.759 (.468) → 1.198 (.234) | 0.713 (.185) → 0.373 (.093) |

The margin takes 47–77 % of every player's K6 (Orlando B2 0.993 → 0.523 to Orlando A2 2.483 → 0.560). Only Daytona
B2 stays above the 1.0 s target (d 0.40).

**Each clip's "3 điều cần sửa"** (player, KPI, value, n, d), round 3 → round 4:

| Clip | round 3 | round 4 |
|---|---|---|
| Orlando | A2 K6 2.48 s (60) 2.97 · B1 K10 .40 (10) 2.50 · A2 K20 .39 (119) 2.07 | B1 K10 .40 (10) 2.50 · A2 K20 .39 (119) 2.07 · **B2 K20 .46 (134) 1.72** |
| Daytona | A1 K10 .70 (10) 5.50 · B2 K6 2.76 s (50) 3.52 · B1 K10 .36 (11) 2.14 | A1 K10 .70 (10) 5.50 · B1 K10 .36 (11) 2.14 · **A2 K20 .41 (139) 1.95** |
| women | A1 K20 .26 (38) 2.68 · B2 K20 .33 (51) 2.33 · A2 K6 2.00 s (35) 2.01 | A1 K20 .26 (38) 2.68 · B2 K20 .33 (51) 2.33 · **A2 K20 .50 (38) 1.50** |

- Every K6 item leaves the fixes: Orlando A2's (QC 1 / 5), Daytona B2's (QC 4 / 5, now d 0.40) and the women's A2's
  (QC 3 / 5).
- The six other items and their links are round 3's: their tables and KPIs did not move.
- **My thumbnail pre-check of the three new items** (`runs/m7r4/fixcheck.py`, contact sheets in
  `runs/m7r4/final/fixcheck/`, not committed; the overlay clip at the moment and 0.25 s later). This is not QC's check.
  - **Daytona A2 K20 — 3 of 5 moving:** 23.3 and 25.2 s striding, 29.5 s moving sideways. At 27.3 and 57.0 s he
    stands at the line.
  - **Women A2 K20 — 3 of 5 moving:** 5.7, 8.9 and 192.5 s. 14.5 and 194.4 s are unclear on the panning camera
    (F-v2-72's camera).
  - **Orlando B2 K20 — not judged:** the far player is too small in these frames for me to tell.
- With QC's round-3 verdicts on the six unchanged items:
  - Daytona: 3 of 3 — A1 K10 3 / 5 and B1 K10 3 / 4 by QC's eye check, A2 K20 by my pre-check.
  - Women: 2 of 3 — A1 K20 4 / 5 by QC (pass), B2 K20 2 / 5 by QC (fail, F-v2-72), A2 K20 by my pre-check.
  - Orlando: depends on B2 K20. B1 K10 is 2 / 4 by QC (fail), A2 K20 5 / 5 (pass).

## A — the coach's page v1 (SPEC v2.21)

**Built** (`report/html.py`, `sections.py`, `sections_maps.py`, `trends.py`; `README.md`):
- **Header.** The teams (with roster names where given), then `#trust`: the rallies read clearly of all, the score an
  estimate, a card's value under `min_n` shown "—".
  - A rally reads clearly with no review flag except `score_mismatch` and `manual_correction`. That reading is mine:
    Question 79.
  - D-PUB: Orlando 6 / 60, Daytona 4 / 52, women 4 / 35 (`runs/m7r4/trust_counts.log`). `low_identity_conf` is on 51,
    39 and 29 rallies, and is the only blocking flag on 24, 7 and 6. Question 79's option (b) would read 36 / 60,
    30 / 52, 28 / 35.
- **"3 điều cần sửa" as cards (`li.fix`, every v2.19 / v2.20 attribute kept).** Each card shows the player (name, id,
  team), the KPI in plain words, the value large, the target, the gap in the KPI's own unit ("thiếu 41 điểm %",
  "dài hơn 1,1 s"; a gap under the last shown digit reads "dưới …"), n with its noun, an `svg.bullet`, and the moments as
  chips linked `clips/<id>.mp4#t=<s>`. The method note is a closed `details.method`. There is no "bậc".
- **"Điều đang làm tốt"** (`li.strength`, the same attributes plus `data-basis`): v2.19's d over the same blocks and
  targets, the three most negative, ties as for the fixes. With a history the target is the player's mean, marked
  "TB các trận trước".
- **Player cards.** One `tr[data-kpi]` per target KPI in config order, carrying:
  - `data-status` ok / gap / na, a mark for it, and a bullet graph on ok and gap rows;
  - the value, or "—" under `min_n`;
  - the target and n;
  - the one-line definition as `title`, with the config's numbers (1,3 / 0,9 m, 0,5 m/s, 3,2–4,5 m).

  The cards have no rally-link lists. K23 left the cards (not a target); it stays in `ky-thuat` by its median.
- **Detail on demand.** The nine later sections sit in a closed `details.detail` with the `<h2>` and a hint in its
  `<summary>`. An inline script opens them all on `beforeprint`, and opens the one a `#…` link points at (the trust
  line's).
  - `@page` A4 with `@media print`.
  - The phone rules are `screen` only, so A4's ~703 px does not cut the tables.
  - `chat-luong` gains a "rõ / cần xem lại" column.
- **Colour and type.** QC's palette: ink grays, one accent `#b42318` for gap, green `#15803d` for ok, team A `#1d4ed8`,
  team B `#b45309`. System fonts.
- **Trends page.** A value with n < `min_n` is a hollow point, left out of the line. The target is a red dashed line on
  the same scale.

**Tests and gates** (`runs/m7r4/unit.log`, `acceptance.log`):
- `test_m7` here: 19 passed, 7 Playwright skips (Answer 75; QC runs them on L).
- Unit: 673 passed (17 min, 6 workers).
- Acceptance (`PBA_ALL_MILESTONES=1`, 6 workers, 41 min): 347 passed, 6 failed, 15 skipped.
  - Round 3: 342 passed, 5 failed, 12 skipped.
  - The failures are the 5 carried `test_m4` ones, with round 3's values (rally count 42 / 43, winner 42 / 43,
    two-bounce .889, final scores [True, False, False] and .333, parity false alarm .167), and
    `test_metrics.py::test_K6_transition`
    (Question 78).
  - The skips are round 3's 12 less its 4 Playwright skips, plus `test_m7`'s 7 Playwright tests.
- ruff is clean.
- Budgets (`keys.py`): report 829 / 900 lines and 3 / 3 `report:` keys; trends 150 / 300; technique 785 / 800 and
  15 / 15; ball + event 1,750 / 1,750 (untouched).

**QC's Playwright checks, run by hand** in the in-app Chromium with QC's own JS from `test_m7` (`runs/m7r4/layout.log`):

| page | 1440 × 900: fixes end at · hidden · scrollWidth | 390 × 844: first fix ends at · hidden (can-sua, cau-thu) · scrollWidth | contrast (all details open) |
|---|---|---|---|
| QC's fixture (`m7_fixture.py`) | 409, 409, 409 · none · 1425 | 470 · none · 390 | 616 texts, 0 below AA |
| Orlando | 457 × 3 · none (none with every detail open) · 1425 | 498 · none · 390 | 1,787 texts, 0 |
| Daytona | 457 × 3 · none (none open) · 1425 | 498 · none · 390 | 1,657 texts, 0 |
| women | 457 × 3 · none (none open) · 1425 | 496 · none · 390 | 1,323 texts, 0 |
| trends | 0 inner scrolls · 1425 | 0 inner scrolls · 390 | — |

- **Print.** Edge headless `--print-to-pdf` of the fixture (8 pages) and of Daytona (26 pages, mostly keyframes):
  the details print open and the cards keep their bars. An A4-width check (703 px with the print rules) finds none of
  Daytona's 18 tables wider than the page. The PDFs are not committed.
- **Size.** Orlando 161 kB, Daytona 180 kB, women 100 kB (≤ 400 kB).
- **Trends over the three clips:** 4 cards, 37 sparklines (18 with a line through two or more solid points), 47
  hollow and 60 solid points, 37 dashed targets.
- **Every D-PUB strength is K12** (`runs/m7r4/strengths.log`): Daytona A1, B1, B2 and women A1, A2, B1 at 0 %
  (d −2.00), Orlando B1, B2 at 1.9 % and A1 at 3.1 %.
  - K12 counts decoded errors only. Daytona has 16 errors and 43 `unknown` outcomes in 310 shots; the women 7 and 23
    in 105.
  - It is QC's rule (`expected_strengths`), as built.
  - QC may want K12 out of the strengths until the rally ends are read better.

## AC-7.4 (W, seconds per stage; reported, not a gate)

| | Orlando | Daytona | women |
|---|---|---|---|
| `pba reanalyze` wall (`final_run.log`) | 1,391 | 898 | 670 (under the unit suite) |
| of which analysis (`reanalyze_seconds`) / ball + events | 236 / 160 | 222 / 153 | 144 / **104.1 idle** (≤ 132) |
| `pba keyframes` | 796 | 632 | 475 |
| `pba clips` (cut + overlay) | 635 (60 clips) | 771 (52) | 211 (35) |
| `pba report` (`report_time.log`) | 4.1 | 3.9 | 2.8 |
| `pba trends` (three clips) | 0.8 | | |

- The wall of `pba reanalyze` includes writing the review page's frames: about 19 minutes of Orlando's 1,391 s.
  The women's idle re-run (wall 174 s, `women_idle.log`) found most of them already written, so its wall is not
  comparable; its stage seconds are.
- Orlando's and Daytona's stages ran while the A review read files and my browser checks ran (reported only).
- The women's idle ball stage is 104.1 s against round 3's 82.0 s, within its 132 s guard. Under the unit suite it
  read 175.6 s.

## Not verified
- QC's Playwright tests (7 of `test_m7`) on L. I ran their JS by hand in a browser on this PC (above).
- The fixes by eye: QC's. My pre-check of the three new items is above.
- The rolling mean on real footage (no D-PUB roster has names).
- K6's share at the line with the margin (Question 78).
