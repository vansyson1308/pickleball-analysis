# CURRENT archive — after M7, round 1 (builder log and questions 80–83, verbatim as handed back in `c2faa61`)

Archived by QC on 2026-11-30 with the after-M7 round-1 verdict (ACCEPTANCE M7 › "After M7, round 1", DECISIONS D37).

## Builder log
### After M7, round 1 (builder, 2026-11-29) — A0 `7aab8cd`, A `c9cc01c` + fixes `45d17d4`, `07a93f0`; evidence [`AFTER_M7_ROUND1_EVIDENCE.md`](AFTER_M7_ROUND1_EVIDENCE.md)
M7 round 4's log and questions 78–79: [`archive/CURRENT_m7_round4_2026-11-29.md`](archive/CURRENT_m7_round4_2026-11-29.md).
- **Hypothesis:** one command takes a customer's video to the page and one film, stops clearly for the court, never
  detects twice; the film shows nothing a viewer could take for fact.
- **A0:** targets without K20, K12 `strength: false`, `#trust` data-total / data-clear / data-identity. D-PUB pages:
  events read clearly 36 / 60, 30 / 52, 28 / 35; identity sure 8 / 60, 9 / 52, 5 / 35 (Q81). Fixes → Orlando B1 K10,
  B2 K10, B1 K3; Daytona A1 K10, B1 K10, B2 K3; women none (28 of 36 player KPIs under `min_n`). Strengths: K1, K6.
- **`pba run` on `pirates-daytona` from the raw file** (`runs/r1run`): no points → exit 3 after analyze 9,152 s, the
  Vietnamese message naming `pba review` → "0. Sân" → the next command; with `--points`: detections reused, exit 0.
  `run_summary.json` (final code): tables 256, pose 977, reanalyze 276, keyframes 727, clips 813, reel 20, report 2,
  qc 13; total 12,236 s for 932 s of video (QC's seven commands 12,220; commit A's run 11,747). A re-run: all nine
  reused in 2.2 s. Tables value-identical to QC's customer run (events 570, rallies 52); `pub_score` .854 / .879,
  25 / 41, as QC's.
- **Film** 459.0 s (7:39), 52 chapters; page links it before the first section and each rally at its chapter.
  Sampled 11 moments: panel "Pha N" only. Trail runs > 150 px through the tracker's fill: 27 in 20 rallies with A's
  rule → 0 with `45d17d4` (rally 16's 410-px line gone; Q83). Page 1440: fixes end 476 px; 390: first fix 550 px;
  nothing hidden; 0 / 1,736 texts under AA.
- **Measure only:** analyze = persons 46 %, ball / paddle 43 %, appearance 8 %; decoding overlapped (software AV1 59.8
  frames/s alone). Hardware decoding decodes slower (40.8) and slowed the segment 10.9 → 6.9 frames/s: no saving.
  The GPU sat at 92 °C, 737 MHz mean: thermally bound (64 ms a frame at 1 GHz vs 91 ms at 762 MHz).
- **Guards:** D-PUB reanalyze + keyframes byte-identical to M7 round 4, 21 / 21 tables; `pub_score` Daytona .878 /
  .879, 21 / 41; budgets OK (clips 427 / 500, report 872 / 900, 3 keys). Unit 693 passed;
  acceptance 353 passed, 15 skip, 5 fail = test_m4's carried values; test_m7 24 passed + 7 Playwright skips; ruff clean.
- **Questions 80–83:** K20 in the cards; inferred rallies as identity-sure; the film's audio re-encoded; the trail's fill.
- **Not verified here:** Playwright on L (7 skip); the film by eye beyond 11 frames; a corrected score on real footage.

## Questions 80–83
80. **K20 is gone from the player cards and the trends page, not only from the fixes (after M7 round 1 A0, `7aab8cd`).**
   The round-4 verdict says K20 "stays in the cards' tables, labelled"; SPEC v2.22 drops K20 from `report.targets`, and
   since v2.21 a card holds one row per target KPI (`sections.card_row`), as `trends.csv` / `trends.html` do. As built
   (QC's `test_ac_7_1_default_targets_after_exit_rule` passes), K20 shows only as the "Chân đứng yên" column of "Vị trí
   đội hình", with nothing saying it is unverified (F-v2-72). (a) As built. (b) A labelled K20 row in each card outside
   the targets ("chưa kiểm chứng", no status, no bullet, never a fix): that needs a SPEC line saying which KPIs and how
   they are labelled.
81. **"Nhận diện người chắc" counts a rally nobody saw.** An `inferred` rally (not in the video) carries no identity
   flag, so Answer 79's identity rule passes it: Daytona rally 52, 1 of its 9 identity-sure rallies. (a) As SPEC v2.22
   words it. (b) Identity sure also needs no `inferred`.
82. **The film re-encodes its audio (SPEC v2.22: "joined without re-encoding").** The overlay clips copy the source's
   audio from a seek, so each starts with up to 1 s of audio packets before its time 0 (Daytona trial: −0.78 s, −1.00 s)
   that a player skips. A plain stream-copy join shifted each clip's video by that much and overlapped the clips (trial
   film: video from 0.779 s, the second clip's first frames inside the first's last). As built, `write_reel` reads each
   clip from its time 0 (`inpoint 0`), copies the video and re-encodes only the audio (AAC 128 kb/s): no shift, overlap
   or hole (`tests/unit/test_reel.py` fails without it). (a) As built. (b) No audio in the film. (c) The overlay clips'
   own audio re-encoded at the cut (every clip changes; the AAC encoder's 23-ms lead still makes a copied join
   imperfect).
83. **The trail's rule reads "rows ≤ 3 frames apart", and the ball table's rows include the tracker's fill.** As SPEC
   v2.22 is worded, the tracker's `interp` rows (one frame apart, 45 px at a time) still drew straight lines across the
   court through a gap: 27 runs over 150 px in 20 of the film's 52 rallies (`runs/r1run_logs/trail_rules.log`). As
   built (`45d17d4`), the trail leaves out an `interp` row no physics fit replaced (a fitted flight's projected points
   stay): 0 such runs. A run with a frame stride over 3 then draws no trail at all (its rows are further apart). (a) As
   built. (b) Count the 3 frames in processed frames (× `video.frame_stride`).
