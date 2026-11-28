# M7 round 3 — evidence (builder, 2026-11-29)

Hypothesis (one): **the report says only what it can show.** A fix links the moments its KPI fails at; a line reading
within its error is not decided; every value is visible on the page. Two parts, two commits, each measured on its own:
**A0** (`de839eb`) SPEC v2.20's evidence, margins, K20, `edge_cut_frac` and layout; **A** (`360e701`) AC-7.3 trends and
the rolling mean. Final runs: `runs/m7r3/final/<clip>` — fresh copies of the frozen D-PUB runs with round 2's posed
`pose.parquet` and its per-clip `scorer.yaml` (the leave-one-clip-out scorer model of M3 round 10; women's also carries
F-v2-53's rally scoring to 21), then `pba reanalyze --config scorer.yaml`, `pba keyframes`, `pba clips`, one clip
after another, nothing else running during the analysis stages (`runs/m7r3/final_run.py`, `final_run.log`); then
`pba report` and `pba trends` on A's code. Before = `runs/m7r2/final`. A first attempt without the per-clip
`scorer.yaml` (the shipped model on every clip) gave other events and was stopped and discarded. **The final runs ran
on A0's code:** they ran 23:54–01:24 from the main tree, which then held A0 (committed unchanged at 01:25:31); A was
written in a separate git worktree and copied in after the A0 commit. (Copy-Item keeps a file's time, so some A files in
the tree carry their worktree times of 23:55–01:41; `trends.py`, untracked and imported by nothing, sat in the tree
during the runs.)

## A0 (a) — evidence moments and the fixes' links (SPEC v2.20, Answer 74, F-v2-70)

**Built.** `metrics.layout.moments`; every player block has `evidence` for the ten default-target KPIs: rates list
the failing measurements in time order (`{rally_id, t}`), distributions every measurement worst first
(`{rally_id, t, value}`, larger is worse; K3 never-arrived first with value null; ties by time). The times: the serve
(K1 in, K1 depth), the return (K1 server back, K2), the speedup (K8), the shot (K10, K12), the opponent's contact (K20),
the contact K3 times from, the start of his longest run of rows in transition (K6; else the rally's start). Files:
`metrics/layout.py`, `kpis.py`, `shot_kpis.py`. "3 điều cần sửa" (`report/sections.py`) links the first
`report.max_clips` moments as `clips/<id>.mp4#t=<s>` (s = t − (index t_start − padding_s), ≥ 0, one decimal; the
index's own `padding_s`), each named "pha N · m:ss" (and the value for a distribution), and says how many moments the
KPI has; a KPI without `evidence` (a coach's target outside the ten, an older metrics.json) links its rallies as
before. d is rounded to 6 decimals before d > 0.

**One reading (Question 76).** K3's `rally_ids` now list the never-arrived rallies too (SPEC v2.20: every moment's
rally is in `rally_ids[kpi]`); `…_never` is kept.

## A0 (b) — the two line margins (Answer 70)

`shots.popup_margin_m` 0.2: popup True at or over 1.3 m over the opponent's side, False under 0.9 m or never over his
side, null between (bounds compared as written, `round(h ± mg, 9)`); `popup_converted` null with it; K10 over the
decided ones. `metrics.server_back_margin_m` 0.5: back unless the feet stand more than 0.5 m inside his baseline. The
ball + event group stays at 1,750 / 1,750 lines (`shot_types.py` 225 → 225 code lines).

| D-PUB (`runs/m7r3/a0_compare.log`) | Orlando | Daytona | women |
|---|---|---|---|
| popup True / False / null, before → after | 16 / 23 / 246 → 8 / 16 / 261 | 38 / 35 / 237 → 17 / 22 / 271 | 7 / 4 / 94 → 5 / 3 / 97 |
| rows → null (True → null, False → null) | 15 (8, 7) | 34 (21, 13) | 3 (2, 1) |
| `popup_converted` changed | 8 | 21 | 2 |

The shots whose `popup` became null (`runs/m7r3/doc_numbers.log`), by shot id — Orlando, was True: 47, 94, 139, 183,
206, 252, 254, 263; was False: 111, 115, 166, 228, 241, 261, 280. Daytona, was True: 81, 85, 99, 124, 141, 150, 151,
166, 177, 184, 225, 244, 249, 257, 261, 262, 265, 267, 277, 289, 290; was False: 6, 21, 38, 45, 116, 139, 153, 202, 212,
226, 243, 259, 266. Women, was True: 5, 55; was False: 64.

K10 per player, before → after: Orlando A1 .33 (1/3) → .00 (0/2), A2 .60 (3/5) → .50 (1/2), B1 .47 (8/17) → .40 (4/10),
B2 .29 (4/14) → .30 (3/10); Daytona A1 .70 (14/20) → .70 (7/10), A2 .35 (6/17) → .11 (1/9), B1 .41 (7/17) → .36 (4/11),
B2 .58 (11/19) → .56 (5/9); women A1 1/1 → 1/1, A2 .67 (2/3) → .50 (1/2), B1 2/2 → 1/1, B2 .40 (2/5) → .50 (2/4).

K1 server back at the return, before → after: Orlando A1 .82 (14/17) → .94 (16/17), A2 7/7 → 7/7, B1 .14 (1/7) → .86
(6/7), B2 .50 (6/12) → .83 (10/12); Daytona unchanged (4/5, 5/5, 4/4, 9/9); women B1 0/1 → 1/1, the rest unchanged.

## A0 (c) — K20 (Answer 73)

The tracker's speed only for a contact with no set row; a set row with no value, or over `qc.max_player_speed_mps`,
leaves the contact unseen. Before → after (value, num / den, n_track): Orlando A1 .508 65/128 13 → .478 55/115 0,
A2 .400 50/125 6 → .387 46/119 0, B1 .472 67/142 6 → .493 67/136 0, B2 .449 61/136 2 → .455 61/134 0; Daytona A1
.438 63/144 4 → .429 60/140 0, A2 .421 61/145 6 → .410 57/139 0, B1 .471 73/155 2 → .477 73/153 0, B2 .494 76/154 5 →
.497 74/149 0; women A1 .256 10/39 1 → .263 10/38 0, A2 .500 20/40 2 → .500 19/38 0, B1 .571 32/56 0 (unchanged), B2
.352 19/54 3 → .333 17/51 0. No other player KPI moved on any clip.

## A0 (d) — `technique.edge_cut_frac` (Answer 71)

`BOTTOM_CUT` 0.013 → `technique.edge_cut_frac` 0.013 (technique 15 / 15 keys, 785 / 800 lines); a unit test reads a
wider band from config. Technique tables identical to round 2's on all three clips (1,976 / 2,260 / 694 rows).

## A0 (e) — layout (F-v2-71)

Table cells wrap at a desktop's width (no `nowrap`); on a phone (≤ 760 px) wide tables scroll inside their own box.
A player card is a fixed-width `kpi` table (name with its video links under it, value, n, target) with no scroller.
Measured with QC's own `test_ac_7_1_values_not_hidden` script in the desktop app's Chromium (Playwright is not on this
PC, Answer 75), and `documentElement.scrollWidth`:

| page | 1440 px: hidden in any section · page width | 390 px: hidden in can-sua / cau-thu · page width |
|---|---|---|
| QC's fixture (`runs/m7r3/m7_fixture.py`), A0 and again on HEAD `360e701` | none · 1,425 | none · 390 |
| Orlando / Daytona / women, A0 and again on A's code | none · 1,425 (each) | none · 390 (each) |

(The A0 commit message's layout line is the first fixture measure, taken at 23:30 before A0's review fixes, which
changed no CSS; `runs/m7r3/layout.log` has every measure.)

## A0 on the fixes (each clip's "3 điều cần sửa", shipped targets)

| | before (round 2) | after |
|---|---|---|
| Orlando | B2 K1 server back .50 (12, d 4.0); B1 K10 .47 (17, 3.2); A2 K6 2.48 s (60, 3.0) | A2 K6 2.48 s (60, 3.0); B1 K10 .40 (10, 2.5); A2 K20 .39 (119, 2.1) |
| Daytona | A1 K10 .70 (20, 5.5); B2 K10 .58 (19, 4.3); B2 K6 2.76 s (50, 3.5) | A1 K10 .70 (10, 5.5); B2 K6 2.76 s (50, 3.5); B1 K10 .36 (11, 2.1) |
| women | A1 K20 .26 (39, 2.7); B2 K20 .35 (54, 2.2); A2 K6 2.00 s (35, 2.0) | A1 K20 .26 (38, 2.7); B2 K20 .33 (51, 2.3); A2 K6 2.00 s (35, 2.0) |

Each item's first five linked moments are listed in `a0_compare.log`. **My pre-check by eye** (not QC's check;
`runs/m7r3/fixcheck.py` → `runs/m7r3/final/fixcheck/*.jpg`, two overlay frames per moment, at the moment and just
after, 640 px wide; not committed): Orlando A2 K6 — in mid-court on 2 of 5 (rallies 33, 55), near the kitchen line on
49, 34, 1; B1 K10 — the ball high over A's side on 2 of 4 (37, 46), 35 and 49 unclear; A2 K20 — his feet move between
the frames on 4 of 5 (the first is B1's serve). Daytona A1 K10 — the ball crosses at about the opponents' head height
on 4 of 5 (2, 7, 31, 36), 26 unclear; B2 K6 — mid-court on 4 of 5; B1 K10 — high arcs on 3 of 4 (16, 22, 26). Women
A1 K20 — moving on 5 of 5; A2 K6 — mid-court on 3 of 5 (17, 1, 7), just behind the kitchen line on 22, 27; B2 K20 —
far side, too small at this size for me to tell. **By this pre-check, items with ≥ 3 of their first 5 moments showing
the fault: Orlando 1 of 3 (A2 K20; A2 K6 2 / 5, B1 K10 2 / 4 with two unclear), Daytona 3 of 3, women 2 of 3 (B2 K20 not
judged)** — QC's gate is ≥ 2 of 3 per clip, so by my look Orlando would not pass; QC's own look decides.

**K6 and the line (Question 77; `runs/m7r3/k6_check.py` → `runs/m7r3/k6_check.log`).** The line zone ends
2.73 m from the net and transition at `zones.transition_max_m` (5.0 m); K6 counts the rows between. Share of each item
player's transition rows within 0.3 / 0.5 / 1.0 m of the 2.73 m boundary: Orlando A2 .52 / .68 / .81 (in each of his
five linked rallies, his transition rows' median distance behind it: 0.10, 0.27, 0.16, 0.21, 0.38 m); Daytona B2
.29 / .45 / .65 (0.82, 0.49, 1.06, 0.50, 0.92 m); women A2 .46 / .55 / .70 (0.17, 1.47, 0.81, 0.93, 0.29 m). Orlando's
item is mostly read within 0.4 m of the boundary, the size of error Answer 70 allowed for at the baseline (0.5 m; the
foot point's error at the kitchen line was not measured this round); K6 has no margin in SPEC v2.20.

## A — trends (AC-7.3) and the rolling mean

**Built.** `report/trends.py` (139 / 300 lines): `write_trends(match_dirs, out_dir, config=None) -> Path`
(`pba trends DIR ... --out DIR [--config]`) writes `trends.csv` (`match`, `player`, `player_id`, `kpi`, `value`, `n`;
one row per match × player × `report.targets` KPI, matches in the order given; a KPI with no value is an empty cell)
and `trends.html` (offline, `lang="vi"`, one card per player — named players first — with a table of the target KPIs
across the matches, value and n per cell, a small inline line of the values; a note that an unnamed id is a position,
not a person). Names: the non-empty `name` of the dir's `roster.json` entries, else `roster_proposal.json`'s (a BOM
allowed; NFC, so Unikey's two forms of "Hùng" are one name; a name two ids of one match carry is nobody's there).
`history_targets` — for each named player of the current dir and each target KPI, the mean (`math.fsum`) of the values
that the earlier matches give under the same roster name (whichever id carries it there) with n ≥ `min_n`, when at
least three do; the history never counts the current match or one match twice (`earlier_matches`, by resolved path).
`write_report(out_dir, config=None, history=None)` / `pba report DIR --history DIR ...` uses it in the rule:
`data-target` the mean, `data-basis="trend"` (else `"config"`), the item names whose mean it is, and the player's card
shows the same mean as his target ("TB các trận trước"). Files: `report/html.py`, `sections.py`, `__init__.py`,
`cli.py` (the dead "not implemented" path removed); README's command table; report 671 / 700 lines, 3 / 3 keys.

**D-PUB.** `pba report` on HEAD 2.1 / 2.0 / 1.4 s wall with Python's start (`runs/m7r3/report_time.log`), 136 / 157 /
81 kB; the fixes are A0's (no history, `data-basis="config"`); the layout table above re-measured on A's final code
(`runs/m7r3/layout.log`). The rolling-mean path has not run on real footage (no D-PUB roster has names).
`pba trends` over the three clips (`runs/m7r3/final/trends/`, ids only: D-PUB's rosters have no names): 0.8 s, 120 csv
rows (3 matches × 4 ids × the 10 shipped targets), four cards; at 390 and 1440 px no inner scroll and page width =
viewport (a phone hides the line column and wraps the names).

## Guards

- D-PUB events, contacts, players, rallies, ball byte-identical to round 2 on all three clips; shots identical but
  `popup` / `popup_converted`; technique identical.
- `pub_score` Daytona .878 / .879, winner 21 of 41 (`runs/m7r3/pub_score_daytona.log`): PASS, unchanged.
- AC-4.1, AC-4.7 and the D-PUB carry: see Tests.
- Budgets (`keys.py`): ball + event 1,750 / 1,750; technique 785 / 800, 15 / 15; clips 420 / 500; report 671 / 700,
  3 / 3; trends 139 / 300.
- Women ball stage 82.0 s (≤ 132; round 2 79.5), idle. Orlando 141.6 s, Daytona 141.3 s.
- **AC-7.4, seconds per stage** (wall; run.json): analysis 209.5 / 201.1 / 118.8 s (ball stage above, technique 25.7 /
  20.1 / 8.1); `pba reanalyze` with its review page 1,147 / 824 / 435 s; `pba keyframes` 699 / 532 / 382 s;
  `pba clips` 599 / 610 / 167 s = 9.99 / 11.73 / 4.76 s per clip (cut 147 / 150 / 51, overlay 451 / 460 / 115; round
  2: 9.81 / 12.05 / 4.90 per clip, cut 145 / 153 / 54, overlay 443 / 473 / 117); `pba report` 2.1 / 2.0 / 1.4 s;
  `pba trends` over the three 0.8 s.

## Tests

- `ruff check .`, `ruff format --check .`: clean (225 files); no new line over 120 characters.
- Unit (`tests/unit`, `runs/m7r3/unit.log`): 665 passed (round 2: 646), 1,771 s.
- Acceptance (`-n 6 --dist loadfile`, `runs/m7r3/acceptance.log`, 2,256 s, beside the unit run): 342 passed, 5 failed —
  the carried `test_m4.py` set (rally count, winner 42 / 43, two-bounce, finals, parity), its 20 assertion lines
  identical to round 2's — 12 skipped (the 8 outside test_m7, as in round 2, and test_m7's four Playwright tests).
- Both runs started at 01:44 on A's tree but one edit: at 01:46 the can-sua note's string split moved for the
  120-character rule (the joined text identical; `360e701` has it). A first run on A before its review fixes was stopped
  half-way and is not counted.
- `test_m7.py` (17 tests): 13 passed, 4 skipped — the Playwright layout tests (Answer 75: QC runs them on L); their
  measures pass by hand (`runs/m7r3/layout.log`). On W before this round: 5 passed, 7 failed, 5 skipped.
- New unit tests: `test_trends.py` (10), and the evidence, margin, K20, K6, edge band, link and layout cases in
  `test_kpis.py`, `test_shot_kpis.py`, `test_shot_columns.py`, `test_technique.py`, `test_report.py`, `test_cli.py`.

**Gates and guards, PASS / FAIL:** test_m7 17 / 17 on L — not runnable here (13 + 4 Playwright skips; Answer 75);
every acceptance and unit test that passed still passes — PASS; ruff — PASS; AC-4.1 — PASS; AC-4.7 and the D-PUB carry
never worse — PASS (unchanged); D-PUB events / contacts / players / rallies byte-identical — PASS; shots identical but
`popup` / `popup_converted` — PASS; `pub_score` Daytona .878 / .879, 21 of 41 — PASS; budgets — PASS; women stage
≤ 132 s — PASS (82.0 s); AC-7.4 — reported.

**Reviews.** `diff-reviewer` on A0 (two passes), on A (two) and on these docs (one). The reviewer marked only lines
over 120 characters as blocking (the second A pass found one more, moved), but A's first pass also found a history that
counted the current match, against SPEC v2.20; it is fixed. Fixed on A0: the
server-back sentence of the can-sua note, KPIs without evidence linking nothing, the popup bounds' last ulp, a
one-frame track's K6, stale text, tests for the margin and the rounding. Fixed on A: a history that counted the current
match or one match twice, a roster with a BOM, names in two Unicode forms, one name on two ids, the card's target
against the fix's, double-escaped match names, the dead "not implemented" CLI path, unpinned tests, the README.

## Questions (CURRENT › Questions 76–77)
- **76.** K3's `rally_ids` list the never-arrived rallies (SPEC v2.20's evidence rule) — a reading for QC to confirm;
  on D-PUB n_never is 28 / 28 / 16 / 10, 13 / 15 / 11 / 14, 9 / 14 / 6 / 6 against n 12 / 4 / 16 / 25, 14 / 17 / 14 / 12,
  3 / 2 / 3 / 3 (`doc_numbers.log`): about half of K3's links on Daytona, two thirds or more on Orlando A1 / A2 and on
  the women.
- **77.** K6's line / transition boundary: Orlando's K6 item is mostly 0.1–0.4 m behind the line zone.

## Not verified
- **QC's checks.** The Playwright tests (four in test_m7) skip here (Answer 75); their measures pass by hand above. The
  eye check of the fixes is QC's; mine above is a thumbnail pre-check, by which Orlando's clip would not pass.
- **The exit rule** is QC's to apply; Question 77 bears on K6, and Orlando's B1 K10 item (2 of 4 by my look) on K10.
- **The rolling mean on real footage:** D-PUB has no roster names, so `--history` ran only on the unit and QC fixtures.
