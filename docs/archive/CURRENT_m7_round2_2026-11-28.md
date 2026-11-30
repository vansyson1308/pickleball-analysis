# CURRENT archive — M7 round 2 (builder log and questions 70–75, verbatim as handed back in `b0277c0`)

Archived by QC on 2026-11-28 with the M7 round-2 verdict (ACCEPTANCE M7, DECISIONS D33).

## Builder log
### M7 round 2 (builder) — A0 `11b3587`, A `9615f3c`, docstrings `67046fc`; [`M7_ROUND2_EVIDENCE.md`](M7_ROUND2_EVIDENCE.md)
- **A0 (a) clips:** re-encoded H.264 yuv420p +faststart, never copied; round((t_start − 1)·fps) and the
  round((t_end − t_start + 2)·fps) frames from it. D-PUB 147 / 147 h264 / yuv420p / faststart; decoded − (t_end − t_start
  + 2)·fps = +0.12 / +0.12 / +0.06; first / last frame = source k0 / k1 on 30 / 30 sampled. AC-7.4, seconds per clip
  (Orlando / Daytona / women): plain cut .09 → 2.42 / 2.94 / 1.55; stage 6.63 / 8.48 / 3.25 → 9.81 / 12.05 / 4.90.
- **A0 (b):** the overlay reads "Tỉ số (ước tính)", "(đã sửa)" at the end of a rally the owner corrected.
- **A0 (c):** Answer 66 as a bottom band, `BOTTOM_CUT` 0.013 of the height, a constant for QC to rule on (Question 71);
  Answer 68 as answered. Technique rows changed 93 / 70 / 9 (66: 78 / 39 / 8; 68: 15 / 31 / 1); ready flags 65 → 44,
  59 → 26, 12 → 11; Orlando #187 flag → uncertain. K20 Orlando A1 .500 → .508, Daytona A2 .434 → .421, B2 .500 → .494,
  the rest unchanged (its tracker fallback reads 27 cut feet back, Question 73); K23 unchanged. Simulator high and low:
  every score identical to round 1.
- **A (AC-7.1):** `write_report`, used by `pba report` and `pba clips`; twelve sections in order, `lang="vi"`, offline;
  one `<tr data-rally-id>` per rally in both lists (60 / 52 / 35). Fixes by SPEC v2.19 (QC's `expected_fixes` picks the
  same): Orlando B2 K1 .50, B1 K10 .47, A2 K6 2.48 s; Daytona A1 K10 .70, B2 K10 .58, B2 K6 2.76 s; women A1 K20 .26,
  B2 K20 .35, A2 K6 2.00 s. No horizontal scroll at 390 / 1440 px (`layout.log`). Reports only in `runs/m7r2/final/`.
- **Guards:** events, contacts, players, rallies, shots, ball byte-identical; probe logs identical; `pub_score` Daytona
  .878 / .879, 21 of 41; AC-4.1 passes; `test_m4.py`'s five carried failures with round 1's values; women ball stage
  79.5 s; technique 786 / 800, 14 / 14; clips 420 / 500; report 602 / 700, 3 / 3.
- **Tests (on `67046fc`):** ruff clean; unit 646 passed; acceptance 335 passed, 5 carried, 10 skipped (2,246 s);
  **test_m7 6 passed, 2 skipped: Playwright is not installed, so 8 / 8 is not met here** (Question 75; the layout
  measure passes by hand). Mutants: A0 13 / 14 (the survivor a test gap), A 15 / 15. diff-reviewer: A0 1, A 3, docs 1.
- **Questions 70–75** below: K10's line; the band, a constant, and the side edges; SPEC wording; K20's fallback; the
  fixes' clips; Playwright.
M7 round 1's log and questions 65–69: [`archive/CURRENT_m7_round1_2026-11-28.md`](archive/CURRENT_m7_round1_2026-11-28.md).

## Questions 70–75
70. **K10's pop-up line sits inside the fit's height error, and K10 is an item of "3 điều cần sửa" (M7 round 2 A).** `popup` is a soft
    shot whose fitted flight stands ≥ `shots.popup_height_m` (1.1 m) over the opponent's side (SPEC v2.13–2.14). On D-PUB
    (`runs/m7r2/popup_heights.py`) the pop-ups' highest point there has a median of 1.28 / 1.29 / 1.53 m; 8 of 16, 19 of 38
    and 1 of 7 lie within 0.2 m of the line, about the fit's height error on D-PUB (F-v2-36), and most are of unknown type;
    the shots below the line have a median of 0.88 / 0.93 / 0.57 m. Under the default targets (K10 ≤ 0.15, one step 0.10)
    K10 is one of Orlando's three items (B1 .47 of 17) and two of Daytona's (A1 .70 of 20, B2 .58 of 19), none of the
    women's: a coach watching those clips may see ordinary dinks. Options: (a) keep as is (the SPEC's line; the
    clips are the denominator's rallies, SPEC v2.13); (b) `popup` null (unseen) within the fit's height error of the line,
    so K10 counts only clear pop-ups; (c) K10 out of `report.targets` until D-OWN measures it. I built (a).
71. **Answer 66's bottom edge is a band, and `BOTTOM_CUT` is a threshold in code (A0).** The detector ends the box of a
    body cut by the bottom edge short of it: D-PUB's person boxes pile up in the last 15 of 1080 rows (box bottoms
    ≥ 1066: 11,904 / 8,565 / 4,043 on Orlando / Daytona / women, ~790 / 570 / 270 per row, against 66.5 / 89.2 / 27.3
    per row at 1000–1059), and the tracker's own cut (within `players.meas_sigma_px` = 4 px of the last row) takes only
    .43 / .58 / .68 of them (`runs/m7r2/edge_rows.py` → `edge_rows.log`). On the tracked rows with pose whose foot is in
    the band both ankles are seen on .54 / .88 / .37 (.99 / .98 / .97 below 1060). Orlando #187 (round 1's last
    contact_in_front `flag`, A2's feet below the frame) was missed by the 4 px rule and is caught by the band.
    **Built, for QC to rule on:** `technique.checks.BOTTOM_CUT` = 0.013 of the frame height. It is a threshold, so the
    hard rule wants it in config, and the technique keys are at 14 / 14: a named constant is an exception only QC can
    grant (option c). Its cost is the band's rows whose feet do show (Daytona's .88), read `uncertain`.
    **The side edges are not built:** I built them from the players' detection boxes (`detect.pose.player_boxes`;
    D-PUB's side-cut boxes end within 2 px of the edge) and QC's low technique scene failed (gate .85): stationary
    .824, backpedal .829, knee .833, serve .800 in my run of that build, whose log I did not keep. What is saved
    (`runs/m7r2/sim_cut_diag.py` → `sim_cut_diag.log`): that scene's camera stands beside the court, and 1,048 rows of
    its near players (A1 507, A2 541) have a box clipped at a side; 306 of them are posed, with both ankles seen on
    all 306 and the foot at v ≈ 831 (mid-frame). The bottom band alone touches 6 rows of the scene and none of its
    scores. A side cut is not harmless either (the diff-reviewer's point): contact_in_front projects the foot on the
    shot's direction, which has a sideways part, and a body leaving the frame sideways shrinks its box and fakes a foot
    speed. Two more places still read a cut frame: the tracker's foot points in the band stand in `players.x / y` and
    in what reads them (K20's fallback, Question 73); and the knee's window and the player's build read a cut frame's
    ankles (only the foot point and the foot speed drop them).
    Options: (a) as built (bottom band, a constant; sides, knee window and build read); (b) sides too, with the scene's
    truth following Answer 66 there; (c) the band as a 15th `technique:` key; (d) the knee's window and the build drop
    cut frames too (not measured).
72. **SPEC wording after A0 (QC's paths).** SPEC §5.10's first bullet still reads "`clips/<rally_id>.mp4` (ffmpeg stream copy,
    ±1 s padding)": the plain clip is now re-encoded to H.264 everywhere (ACCEPTANCE's A0 (a)
    allows a copy only for an H.264 source cut on a keyframe; I never copy: a phone's keyframe falls on a cut about once a GOP, and a copy keeps the source's pixel format).
    The span is round((t_start − 1) · fps) and the round((t_end − t_start + 2) · fps) frames from it (round 1: to
    round((t_end + 1) · fps), one frame more, 1.12 frames over QC's count at 59.94 fps). §5.10's v2.19 technique bullet ("a
    person box cut by the frame's edge") is built for the bottom edge, as a band (Question 71).
73. **K20's tracker fallback reads the cut feet A0 drops (Answer 66, SPEC v2.16).** K20 reads the set check's foot speed,
    "else the tracker (a run without pose)"; the code falls back whenever the set check has no value, so a contact whose
    foot A0 left unmeasured goes back into K20 with the tracker's speed, read from the pseudo foot point of the same cut box
    (`track/candidates.py` `cut_box_point`). `n_track` after A0 (round 1): Orlando A1 13 (0), A2 6 (1); Daytona A1 4 (3),
    A2 6 (1), B1 2 (1), B2 5 (3); women A2 2 (0); 27 of these 38 contacts have the tracker's box in the band (round 1: 0;
    `runs/m7r2/k20_fallback.py`). Options: (a) as built (K20 Orlando A1 .508, A2 .400; Daytona A2 .421, B2 .494);
    (b) the fallback only for a contact with no set row (SPEC v2.16's words): K20 Orlando A1 .478 (55/115), A2 .387
    (46/119), B1 .493, B2 .455; Daytona A1 .429, A2 .410, B1 .477, B2 .497; women A1 .263, A2 .500 (19/38), B2 .333
    (moves round 1's few fallbacks too); (c) no fallback for a contact whose tracker box is in the band. A metrics change,
    outside A0's "technique only"; I built (a).
74. **"3 điều cần sửa" links the KPI's first rallies, which need not show the fault (SPEC v2.19, AC-7.1's eye check).**
    An item links the first `report.max_clips` of the KPI's `rally_ids` (SPEC v2.19), and those are the denominator's
    rallies (SPEC v2.13): K6's are every rally the player played, so each K6 item (one on every D-PUB clip) links
    rallies 1–5; K10's are the rallies with a soft shot of his, so 3 of the 12 K10 tiles show a pop-up of that player
    (`runs/m7r2/fixcheck.py`, the contact sheets in `runs/m7r2/final/`); K20's and K1's land on the moment more often
    (their rallies hold the contact counted). QC's eye check ("the clips show what the item says") may fail on K6 and
    K10 for this alone. Options: (a) as built (SPEC's rule); (b) an item links the rallies where the fault happens (K10
    his pop-ups, K20 a contact not set, K6 his longest transition dwells, K1 the returns he was not back for, K12 his
    unforced errors), the denominator's ids staying in metrics.json; (c) (b) only for the report, from the tables.
75. **test_m7's two layout tests skip on the builder's PC, so its 8 / 8 is not met here (M7 round 2 gates).**
    `test_ac_7_1_layout` needs `playwright` and its Chromium; neither is in `.venv` nor in pyproject's dev extras, and I
    do not download software without the owner's OK. Its measure taken by hand in the desktop app's Chromium 156
    (`runs/m7r2/m7_fixture.py` writes QC's `run_dir` page; `runs/m7r2/layout.log`): scrollWidth 390 at 390 × 900 and
    1,425 at 1440 × 900 (the test allows width + 1); the three D-PUB reports the same. Options: (a) QC runs the two on
    L at the verdict; (b) the owner OKs `pip install playwright` and `playwright install chromium` in `.venv` and I
    re-run them; (c) playwright joins the dev extras.

