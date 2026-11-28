# M7 round 2 — evidence (builder, 2026-11-28)

Two parts, two commits (and `67046fc`, docstrings only), each measured on its own: **A0** (`11b3587`) plain clips that are frame-exact H.264, the overlay's
"Tỉ số (ước tính)", Answers 66 and 68 in the technique table; **A** (`9615f3c`) `report.html` (AC-7.1, SPEC §5.10 v2.19,
API_CONTRACT `write_report`). Final runs: `runs/m7r2/final/<clip>` (`pba reanalyze` on fresh copies of the frozen D-PUB
runs on A0's code, then `pba keyframes`, then `pba clips`, nothing else running except during Orlando's reanalyze (Guards); then
`pba report` on A's code), kept with
their clips and reports for QC. Before = `runs/m7r1/final`.

## A0 (a) — plain clips (SPEC v2.19, F-v2-69)

**Built.** `clips/<rally_id>.mp4` is re-encoded, never copied: libx264 (the overlay's preset and CRF), yuv420p, AAC 128k,
`+faststart`, `-frames:v n -vsync passthrough`, an odd size cropped by one pixel. The span: first source frame
round((t_start − 1)·fps), n = round((t_end − t_start + 2)·fps) frames from it, clamped to the video (round 1: to
round((t_end + 1)·fps), one frame more). ffmpeg seeks to the frame's container time and decodes from the keyframe
before, dropping the pre-roll. ACCEPTANCE's A0 (a) allows a copy for an H.264 source cut on a keyframe; I never copy (a phone's
keyframe falls on a cut about once a GOP, and a copy keeps the source's pixel format). Files: `report/clips.py`
(+25 / −14), `tests/unit/test_clips.py` (+68 / −9).

**D-PUB** (`runs/m7r2/clips_check.py` → `runs/m7r2/clips_check.log`; ffprobe `-count_frames`):

| | Orlando | Daytona | women |
|---|---|---|---|
| plain clips h264 / yuv420p / faststart | 60 / 60 / 60 of 60 | 52 / 52 / 52 of 52 | 35 / 35 / 35 of 35 |
| decoded − (t_end − t_start + 2)·fps | +0.12 (all) | +0.12 (all) | +0.06 (all) |
| = the span's frame count; overlay = plain | 60 / 60 | 52 / 52 | 35 / 35 |
| first / last frame = source k0 / k1 (10 sampled, seed 20261128) | 10 / 10 | 10 / 10 | 10 / 10 |

Before (round 1, F-v2-69): stream copies of the AV1 sources, starting 4–388 frames early in a player that ignores the
edit list. The sample compares each clip's first and last decoded frames with source frames k0 − 2 … k0 + 2 and
k1 − 2 … k1 + 2 (the source decoded from its start, every frame, the analysis's numbering); all 30 are nearest k0 and k1.

**AC-7.4, the clip stage's seconds per clip** (run.json `clips_seconds` / rallies):

| | Orlando 60 | Daytona 52 | women 35 |
|---|---|---|---|
| plain cut, before → after | 0.09 → 2.42 | 0.09 → 2.94 | 0.09 → 1.55 |
| overlay | 6.53 → 7.38 | 8.38 → 9.09 | 3.15 → 3.33 |
| stage total | 6.63 → 9.81 | 8.48 → 12.05 | 3.25 → 4.90 |

The overlay code did not change beyond its label; its +13 / +9 / +6 % is not explained (run-to-run variation not
measured). The stage now costs 588 / 626 / 171 s for
16:14 / 15:32 / 15:08 of video.

## A0 (b) — the score panel (F-v2-68)

`overlay.rally_panels`: during the rally "Tỉ số (ước tính) a–b"; at its end "Tỉ số (ước tính) …", or "Tỉ số (đã sửa) …"
for a rally whose score the owner corrected (run.json `corrections`, op `score`; none on D-PUB). Files:
`report/overlay.py` (+8 / −5), `report/clips.py` (the corrected rallies). Seen by eye on rally 2's overlay of each clip
(Orlando, Daytona during the rally; Daytona, women at its end; frames in `runs/m7r2/ovlabel/`, not committed).

## A0 (c) — Answers 66 and 68 (technique only)

**Answer 66.** A detection box whose bottom lies within `BOTTOM_CUT` = 0.013 of the frame height of the bottom edge
(v ≥ 1066 at 1080 p) measures no foot point, and that frame's ankles give no foot speed. Why a band, not the last row
(`runs/m7r2/edge_rows.py` → `edge_rows.log`): D-PUB's person boxes pile up in the last 15 of 1080 rows (box bottoms
≥ 1066: 11,904 / 8,565 / 4,043, ~790 / 570 / 270 per row, against 66.5 / 89.2 / 27.3 per row at 1000–1059); the
tracker's own 4 px cut takes .43 / .58 / .68 of them; on the posed rows whose foot is in the band both ankles are seen
.54 / .88 / .37 of the time (.99 / .98 / .97 below 1060). The first build (within 4 px of the edge, `runs/m7r2/final_v1`,
deleted after the comparison; `tech_diff_v1_final.log` stays) missed Orlando #187, which the band catches. The side
edges are not built: built from the players' detection boxes they failed QC's low technique scene (Question 71).
`BOTTOM_CUT` is a threshold in code, not config (the technique keys are at 14 / 14): an exception for QC to rule on
(Question 71 c). `image_size` unknown → no cut (as before).

**Answer 68.** ready_position's knee part: a knee deeper than `ready_knee_min_deg` read below the depth bound is a bend
seen as hips back, `uncertain`; a too-straight knee's `flag` stands.

Files: `technique/checks.py` (+25 / −11; 786 / 800 lines, 14 / 14 keys), `pipeline.py` (+2 / −1, passes `image_size`),
`tests/unit/test_technique.py` (+61: the bottom row and the band cut, a cut around the contact and one after the rally,
unknown size measured; the band is a share of the height; deep vs straight knee), `tests/unit/test_pipeline.py` (+12:
the pipeline passes the frame's size).

**D-PUB technique rows** (`runs/m7r2/tech_diff.py` → `runs/m7r2/tech_diff_final.log`, every changed row listed there
with its cause): changed 93 of 1,976 / 70 of 2,260 / 9 of 694; causes Answer 66 78 / 39 / 8, Answer 68 15 / 31 / 1, other
0. Verdicts ok / flag / uncertain, before → after:

| check | Orlando | Daytona | women |
|---|---|---|---|
| ready_position | 0/65/410 → 0/44/431 | 0/59/472 → 0/26/505 | 0/12/157 → 0/11/158 |
| set_at_opponent_contact | 212/305/14 → 201/300/30 | 251/334/13 → 244/333/21 | 76/108/5 → 75/107/7 |
| stationary_at_contact | 78/45/108 → 72/35/124 | 85/55/138 → 81/51/146 | 39/15/35 → 37/15/37 |
| backpedal | 210/13/8 → 194/13/24 | 252/17/9 → 245/17/16 | 81/7/1 → 79/7/3 |
| contact_in_front | 0/1/225 → 0/0/226 | 0/0/273 (=) | 0/0/89 (=) |
| knee_vs_waist_bend, early_prep, serve_legality | = | = | = |

Orlando #187 (A2, round 1's last contact_in_front `flag`, feet below the frame) is now `uncertain` with no value; the
other contact_in_front changes are uncertain rows losing their value (8 / 5 / 1).

**K20** (num / den, before → after): Orlando A1 .500 (64/128) → .508 (65/128); Daytona A2 .434 (63/145) → .421 (61/145),
B2 .500 (77/154) → .494 (76/154); every other K20 value unchanged. Its `n_track` (contacts read from the tracker's speed) grows: Orlando A1
0 → 13, A2 1 → 6; Daytona A1 3 → 4, A2 1 → 6, B1 1 → 2, B2 3 → 5; women A2 0 → 2. 27 of those 38 contacts have the
tracker's box in the band: K20 reads the cut foot A0 drops through the tracker (Question 73; `runs/m7r2/k20_fallback.py`). **K22** changes exactly as the
table above (per player in the log). **K23**: unchanged on every player. No other player KPI changed.

Against the first A0 run (4 px rule, `runs/m7r2/final_v1` → final, `tech_diff_v1_final.log`): the band moves 64 / 20 / 7
more rows, all Answer 66; Orlando A1 K20 .508 stays, A2 .392 → .400.

**Simulator** (QC's technique scenes, `runs/m7r2/sim_after.log`): identical to round 1's after, every number. High
(gate .90): ready .966, set .950, early .905, in_front .972, knee .964, stationary .960, backpedal .961, serve 1.000;
confident wrong 3 / 429. Low (gate .85): .983, .970, .900, .909, .889, 1.000, .971, 1.000; confident wrong 4 / 250. The
band moves 6 rows of the low scene and none of its scores (`runs/m7r2/sim_cut_diag.py`).

**Mutants** (`runs/m7r2/mutants_a0.py` → `mutants_a0.log`): 13 of 14 killed (stream copy, round 1's span, no label,
the corrected score not wired, Answer 68 off, Answer 66 off for the foot / for the ankles, the band as the tracker's
4 px, the band in pixels instead of a share, `image_size` not passed, the end labels swapped or dropped, one cut row
dropping the whole track's foot points). The survivor drops the whole track's ankles on one cut row: a test gap (the fixture
moves the foot point and the ankles alike, so the mean of their speeds is the same without the ankles).

**Review** (`diff-reviewer` on A0): no blocking finding. Fixed: the pipeline's `image_size`, the end panel's exact
words and a partial cut untested; docstrings that overclaimed (ankles "unseen", the side cut "read" as settled, the
re-encode cited to SPEC instead of ACCEPTANCE). To QC: K20's tracker fallback (Question 73); the tracker's 4 px cut vs
the band, the knee window and the build reading cut frames, and a side cut's sideways error (Question 71). Not fixed: a
corrected score shows as the corrections' `[1, 1]` (older than A0; no D-PUB rally is corrected); `-vsync` is
deprecated (works on 7.1, as the overlay).

## A — `report.html` (AC-7.1)

**Built.** `report.html.write_report(out_dir, config=None) -> Path` (API_CONTRACT); `pba report DIR [--config]` and
`pba clips` call it. One offline file: inline CSS and SVG, no script, no external URL, no `@import`; `<html lang="vi">`;
the twelve sections of SPEC v2.19 in `test_m7.SECTIONS`' order, each a `<section id>` with its exact `<h2>`. Every value is
read from the tables, metrics.json and clips/index.json (no KPI recomputed; the error map reads its zones from the
shots with the report's config). Files: `report/html.py` 226 lines
(page, helpers, config check), `report/sections.py` 247 (3 điều cần sửa, tóm tắt, thẻ cầu thủ, đội hình, cú đánh,
giao-trả), `report/sections_maps.py` 239 (lỗi, bổng / tăng tốc, nhiệt, pha bóng, kỹ thuật, chất lượng); report
602 / 700 by `keys.py`, no line over 120 characters (after the docstring commit `67046fc`). Three `report:` keys (`min_n` 10, `max_clips` 5, `targets`).
`config.REPLACED`: a coach's `report.targets` replaces the shipped mapping whole (a merge would keep targets the coach dropped);
`report_config` checks each target (a player KPI of metrics.json, a number, `better` higher / lower, scale > 0) and
`min_n`, `max_clips` (whole numbers ≥ 0) before anything runs; the CLI checks it first. `tests/unit/test_report.py`
285 lines.

**"3 điều cần sửa"** (SPEC v2.19): every player KPI with a target and n ≥ `min_n`; d = (target − v) / scale (higher
better) else (v − target) / scale; the three largest d > 0 (ties: config order, then player); each
`<li class="fix" data-player data-kpi data-value data-target data-n data-d>` links the first 5 sorted rally ids as
`clips/<id>.mp4`. The default targets cite the books (`config/default.yaml`, AoP and MP pages, COACHING_DIGEST). D-PUB:

| | 1 | 2 | 3 |
|---|---|---|---|
| Orlando | B2 K1 server back .50 (n 12, d 4.0) | B1 K10 pop-up .47 (17, 3.2) | A2 K6 transition 2.48 s (60, 3.0) |
| Daytona | A1 K10 pop-up .70 (20, 5.5) | B2 K10 pop-up .58 (19, 4.3) | B2 K6 transition 2.76 s (50, 3.5) |
| women | A1 K20 set .26 (39, 2.7) | B2 K20 set .35 (54, 2.2) | A2 K6 transition 2.00 s (35, 2.0) |

K10 is an item on two clips (Orlando's second, Daytona's first and second), on a line within the fit's height error
(Question 70).

**Score.** `id="score-note"` in tóm tắt: the score is an estimate from the video ("ước tính"), with the count of rallies
whose score is flagged (45 / 52 on Daytona) and of those the owner corrected; the overlay says the same. The course:
a strip of rally winners and, as text for a phone, the score after every 10th rally and the last.

**Rally lists.** `pha-bong` and `chat-luong`: one `<tr data-rally-id>` per rally (60 / 52 / 35 on D-PUB, each list); the
rally list links the plain and the `_ov` clip.

**D-PUB.** `pba report` on `runs/m7r2/final/<clip>`: 2.1 / 2.2 / 1.5 s wall (Python start included; `report_time.log`),
138 / 159 / 81 kB.
In the in-app browser (Chromium) at 390 × 844 and 1440 × 900: `scrollWidth` = the viewport (390; 1,425 at 1,440 with
the scroll bar), also with a 125-character video name; no external `src` / `href`, the twelve sections in order,
`lang="vi"`. Not committed (nor any clip or frame of the public videos); they stay in `runs/m7r2/final/`.

**Reviews.** Three `diff-reviewer` passes on A; every blocking and should-fix finding fixed (a run with no rally crashed
the error counts; a coach's targets merged with the shipped ones; `pba clips` dropped `--config`; a stale index linked;
"None" in technique cells; an unchecked target; an unstable keyframe order; the third-shot sentence inverted; an empty
`targets:`; the CLI checking late; then `server_from_position` shown raw on the women's quality table, a long video
name widening the page, the score's course only in tooltips, the error map's counts untested, a KPI key or a count
unchecked). The third pass checked that QC's `expected_fixes` picks the same three items as each D-PUB report and that
the error map's zone totals equal `K11_error_by_zone`. Not changed: the zone table uses the report's config (a
`--config` with other `zones:` would differ from metrics.json); `CELL_M`, `MAX_FRAMES` stay display constants (the
report keys are at 3 / 3); op names and the calibration status show as the run writes them. **Mutants**
(`runs/m7r2/mutants_a.py` → `mutants_a.log`): 15 / 15 killed.

## Guards
- AC-4.1 (`test_score.py`): passes.
- AC-4.7 and the D-PUB carry: unchanged; `test_m4.py` fails the same five tests with round 1's values (rally count
  42 / 43, two-bounce .889, the finals, parity .167; only function addresses differ in the log).
- D-PUB events, contacts, players, rallies, shots, ball byte-identical to round 1 (value digests); every probe log
  (`pub_events`, `pub_rallies`, `pub_crossings`, `pub_score`, `pub_ball`) byte-identical.
- `pub_score` Daytona .878 / .879, winner 21 of 41.
- Budgets (`keys.py`): technique 786 / 800 lines, 14 / 14 keys; clips 420 / 500; report 602 / 700, 3 / 3 keys; ball +
  events 1,750 / 1,750 (unchanged).
- Women ball stage 79.5 s (≤ 132; round 1 75.8): no file in the repo was written during its reanalyze (18:41–18:49).
  Orlando's 168 s (round 1 132.5) is not idle: the report's mutants ran during its reanalyze; the ball code and its
  tables are unchanged.

## Tests
- `ruff check .`, `ruff format --check .`: clean (223 files).
- `ruff check .`, `ruff format --check .`: clean (223 files).
- Unit (`tests/unit`, on `67046fc`, `runs/m7r2/unit2.log`): 646 passed (round 1: 622; 1,740 s, beside the acceptance
  run). A0's tree alone (the index before the A0 commit, `test_clips.py` + `test_technique.py`): 59 passed.
- Acceptance (`-n 6 --dist loadfile`, on `67046fc`, nothing else changing the source, `runs/m7r2/acceptance2.log`,
  2,246 s): 335 passed, 5 failed (the carried `test_m4.py` set above, values identical to round 1's), 10 skipped
  (round 1's 8 and test_m7's two layout tests). A first run (`acceptance.log`) overlapped my mutant scripts, which
  rewrite the source for a moment, so it is not counted; it gave the same totals.
- `test_m7.py`: 6 passed, 2 skipped: the two layout tests need Playwright, which is not installed here (Question 75).
  Their measure, taken by hand on QC's fixture page and the D-PUB reports, passes (`runs/m7r2/layout.log`).

**Gates and guards, PASS / FAIL:** test_m7 8 / 8 — **not met here** (6 + 2 skipped; Question 75); every acceptance and
unit test that passed still passes — PASS; ruff — PASS; AC-4.1 — PASS; AC-4.7 and the D-PUB carry never worse — PASS
(unchanged); D-PUB events / contacts / players / rallies byte-identical — PASS; `pub_score` Daytona .878 / .879, 21 of
41 — PASS; budgets — PASS (clips 420 / 500, report 602 / 700 and 3 / 3, technique 786 / 800 and 14 / 14, the band a
constant: Question 71); women stage ≤ 132 s — PASS (79.5 s); AC-7.4 — reported.

A `diff-reviewer` pass checked this document and the Builder log against the logs; its corrections are in (the
mutant and unit counts, the acceptance run's overlap, saved logs behind Question 71, the layout measure).

## Questions (CURRENT › Questions 70–75)
- **70.** K10's pop-up line (1.1 m) sits within the fit's height error, and K10 is an item on two clips.
- **71.** Answer 66's bottom edge is a band (built); the side edges are not built (they failed QC's low scene).
- **72.** SPEC wording after A0: §5.10 still says "stream copy"; the span formula; the technique bullet built for the
  bottom edge only.
- **73.** K20's tracker fallback reads the cut feet A0 drops (27 contacts); K20 with the fallback only where no set row
  exists, for QC to choose.
- **74.** An item's clips are the KPI's first rallies (SPEC v2.19): K6 links rallies 1–5 on every clip and K10 rallies with a
  soft shot, so the eye check may fail on them; linking the rallies where the fault happens is QC's call.
- **75.** test_m7's two layout tests skip here (no Playwright): the gate's 8 / 8 is not met on this PC; their measure
  passes by hand (`layout.log`); QC runs them on L, or the owner OKs installing Playwright.

## Not verified
- **QC's review.** QC has not looked at these reports, clips or verdicts. I looked at the three reports at 390 and 1440 px.
- **The fixes' clips by eye.** Contact sheets of four moments from each item's first linked overlay clips
  (`runs/m7r2/fixcheck.py` → `runs/m7r2/final/fixcheck_<clip>.jpg`, not committed): each clip plays its rally. A K10
  item's rallies are its denominator's (SPEC v2.13), so 3 of its 12 tiles show a pop-up of that player (Daytona A1's
  rallies 2, 7, 24); whether a coach would call those pop-ups is not judged (Question 70).
- **Layout under Playwright.** test_m7's two layout tests skip here; their measure taken by hand in the app's
  Chromium passes (`layout.log`); Playwright itself, Firefox and Safari not run.
- **Rows the band misses.** The knee window and the body build still read frames whose box is cut (only the foot point and
  the ankles' speed drop them); interpolated rows are not foot points at all. A side-cut body with its feet in frame is
  read (Question 71).
- **K23 by median.** The player card shows K23's median (SPEC §7); "3 điều cần sửa" would read its mean (the rule's `value`
  else `mean`; no K23 target ships).
- **Formatter.** Without `# fmt: skip` (50 lines carry it, as clips and technique do) `ruff format` would expand the
  report files from 713 to 939 raw lines (`keys.py` counts 602 of them now).
