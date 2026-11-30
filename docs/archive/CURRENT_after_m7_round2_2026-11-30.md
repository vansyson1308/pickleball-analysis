# CURRENT archive — after M7, round 2 (builder log and questions 84–86, verbatim as handed back in `b8f52b1`)

Archived by QC on 2026-11-30 with the after-M7 round-2 verdict (ACCEPTANCE M7 › "After M7, round 2", DECISIONS D38).

## Builder log
### After M7, round 2 (builder, 2026-11-30) — A0 + A `3c28ca7`, B `1861370`; evidence [`AFTER_M7_ROUND2_EVIDENCE.md`](AFTER_M7_ROUND2_EVIDENCE.md)
After-M7 round 1's log and questions 80–83: [`archive/CURRENT_after_m7_round1_2026-11-30.md`](archive/CURRENT_after_m7_round1_2026-11-30.md).
- **Hypothesis:** a coach confirms or rejects each fix by watching it in about a minute, a player shares a rally; no
  engine change.
- **A0:** `verified: false` rows (K20 back, unverified in the cards, labelled in trends, never a fix / strength);
  identity-sure without `inferred` (Daytona 9 → 8 / 52); trail limits in config, counted in processed frames — at stride 1
  on runs/r1run 0 of 27,478 clip frames join differently from `45d17d4`. `write_clips` and `write_share` gained an optional
  `config=None` (beyond API_CONTRACT's arguments), `pba share` a `--config`.
- **A, «Xem lỗi»** (player 162 / 300 lines; report 888 / 900, 3 keys): button per fix, `script#moments` = the links, the
  dialog plays each moment s ± 1.5 s twice then the next; checked by hand and in headless Chromium (the window twice, the
  end of a clip, speed across clips, keys, the close). Daytona's page: fixes end at 512 px (1440) / 587 px (390).
- **B, vertical clips** (share 166 / 250, 3 keys): 5 Daytona clips 1080 × 1920 (rallies 43, 7, 44, 31, 30), the seen ball
  inside the window on 92–100 % of frames, steps ≤ the 600 px/s cap. `pba run`'s share stage runs last (after qc).
- **Gate run** (runs/r1run, same inputs, no detection): exit 0, report **1.6 s**, share **122.3 s**, this run 2,777 s,
  total 11,927 s; again: all 10 reused in 2.2 s. Tables value-identical to QC's customer run.
- **Measure only (16 wrong winners on the frames):** a missed contact or a dead-ball touch decides 7; an unjudged last
  flight 3 (137.0, 478.1, 565.7) of QC's 7 `last_flight` (3 have later contacts, 1 unclear); double bounces: 2 of 3 a
  missed contact, 1 the net's foot read across; 1 service fault misread, 1 lost out, 2 unsegmented, 1 unclear (Q86).
- **Guards:** D-PUB reanalyze + keyframes byte-identical to M7 round 4, 21 / 21 tables; `pub_score` Daytona frozen .878 /
  .879, 21 / 41; the three pages' fixes and strengths round 1's, K20 never a fix; test_m4's five carried values unchanged.
- **Tests:** QC's test_m7 39 / 39 (Playwright pointed by a local, uncommitted pytest plugin at the installed headless
  Chromium, no download); unit 707 passed;
  acceptance 360 passed, 16 skip, 5 fail = test_m4's carried values; ruff clean; keys.py OK.
- **Questions 84–86:** no-evidence moments from 0; the window cuts the minimap; round 3's aim.
- **Not verified:** QC's Chromium on L; the share clips' audio by ear; the player on a phone.

## Questions 84–86
84. **«Xem lỗi» on a fix whose KPI has no evidence moments (a coach's target outside SPEC v2.20's ten).** Its links are its
   rallies' clips with no offset (`clips/3.mp4`); as built its moments are those clips at s 0, so the player plays each clip's
   0–1.5 s (1 s of padding, then the rally's first 0.5 s), twice. QC's `test_v2_23_moments_json` compares `clip#t=s` with the
   link and cannot hold for such a fix (none of the default targets is one; the fixture passes). (a) As built. (b) Link and moment
   at the rally's start (`#t=` the padding, 1.0): the window 0–2.5 s, the rally's first 1.5 s. (c) No button for such a fix.
85. **The 9:16 window cuts the overlay's minimap and "Pha N" panel.** They sit at the source frame's top right; the window shows
   them only when it reaches the right edge, then part-way (seen on a strip of 8 frames of Daytona rally 43; the five clips by eye
   are QC's check). (a) As built (SPEC v2.23: nothing beyond
   the overlay). (b) Share clips drawn from the plain clip with the overlay's marks inside the window and no minimap (the share stage
   then reads the tables and the camera as the clips stage does; more code than 250 lines may allow). (c) The panel only, redrawn
   inside the window.
86. **Round 3's aim, against the 16 wrong Daytona winners on the frames (`docs/AFTER_M7_ROUND2_EVIDENCE.md`).** Judging the last
   flight can reach at most the 3 points whose table's last contact is the rally's last (137.0, 478.1, 565.7; 908.5 too once B's
   third shot is found) — and the ball table holds none of their landings (the detector loses the ball in the air, or it lands out
   of view). A missed contact after the table's last one, or a dead-ball touch read as a contact, decides 7 (259.1, 419.3, 462.0,
   626.0, 804.8, 843.2, 908.5); a ball at the net read on the wrong side 1 (319.1), a good serve and an out return read as a
   service fault 1 (612.8), an out shot the detector lost outside the court 1 (171.7), segmentation 2 (642.9, 869.7), unclear 1
   (580.7). (a) Round 3 as planned (the last flight). (b) Round 3
   on the rally's end first: contacts after the table's last one and dead-ball touches, then the last flight.
