# CURRENT archive — M6 round 1 (builder log and questions 56–58, verbatim as handed back in `dcc57b0`)

Archived by QC on 2026-11-27 with the M6 round-1 verdict (ACCEPTANCE M6, DECISIONS D29).

## Builder log
### M6 round 1 (builder) — handed back 2026-11-27: A `1f87426`, B `a167536`; evidence [`M6_ROUND1_EVIDENCE.md`](M6_ROUND1_EVIDENCE.md)
M5 round 3's log and questions 51–55: [`archive/CURRENT_m5_round3_2026-11-27.md`](archive/CURRENT_m5_round3_2026-11-27.md).
- **A, technique on D-SYN.** The eight checks (serve_legality one of them) from one camera: knee angles from heights at the player's
  depth (2-D angles cannot tell 155° from 178° from behind), foot speed from the measured foot and ankles, the wrist at the
  ball's height; camera-honest far side; `pba pose --technique` poses only what is missing (rows never read by events);
  `pba keyframes`; K22 / K23.
  - AC-6.2 on QC's scene: ready .966, set .950, early_prep .952, contact_in_front .972, knee_vs_waist .964, stationary
    .960, backpedal .961, serve 9/10 = .900 (the tenth serve is never found upstream). `test_m6.py` 31 passed + AC-6.3
    [OWN]; `test_metrics.py` 34/34.
  - D-PUB: events, contacts, players byte-identical to round 3; technique rows 1,940 / 2,225 / 689; keyframes 150 / 156
    (QC's 10 per clip in the evidence). Real-footage knees are not trustworthy yet (low cameras: the near ready flags'
    medians read 117° / 102°); near serves are uncertain (no fitted height, no paddle box at the wrist). AC-6.4 W:
    technique 1.0 s in the stage; its pose 496 s; all pose 24 % of the processing total.
- **B, out ends from the ray bound.** A far-side hitter's ball last seen bounded on the near half, wholly outside the lines,
  with no candidate in between: `out`. Simulator: 10 ends change, all right; F-v2-63's wrong winners 9 → 6; winner 39 → 40
  of 42 paired; 202's final 9–0 → 10–0 (finals still 1/3); every other `test_m4` number equal. D-PUB: Orlando 890.52
  unknown → out (winner A as before); 39.71 unchanged (a near-side last hit).
- **Guards:** AC-4.7 never worse; Daytona `pub_score` .878 / .879, 21/41; dev 173/216, 22/81, 13/52; women 79.7 s; budgets
  technique 604 / 700, 8 / 8 keys, outcome 559 / 560, pose keys 6. Tests: unit 591; acceptance 320 passed, 5 failed (the carry), 8 skipped.
- Reviews: A three times, B twice; findings fixed or in Questions 56–58 (the 7.C.2 paddle rule from behind, constants
  beyond the cap and the knee band, K20 vs the set check).

## Questions 56–58
56. **serve_legality's paddle criterion (7.C.2) from a camera behind and above the server: keep the image rule?**
    - From behind and above, a paddle reaching forward rises in the image just as one pointing up does. At the
      simulator's 47° depression, QC's paddle-up case and a level paddle pointing at the net both rise about 0.32 m above
      the wrist (in heights at the server's depth).
    - The diff review probed a legal serve with "clearly" = `technique.serve_clear_m` 0.25 m:
      - unit-test camera: a paddle level, 5° or 10° below level is FAULT; 15° and steeper is OK;
      - QC's fixture camera: level or 5° below is FAULT; 10° and steeper is OK.
    - On D-PUB no serve is called FAULT on the paddle: the near server's paddle is hidden in front of him.
    - (a) Keep the image rule (QC's fixtures; AC-6.2 serve 9/10).
    - (b) A paddle above the wrist counts only beyond what a level paddle can show: the simulator's four paddle-up
      FAULTs turn uncertain, and AC-6.2's serve check reads 5/10.
    - (c) 7.C.2 only from a side camera: always uncertain from behind.
57. **The technique's constants beyond the 8-key cap: raise the cap, or keep them in code?**
    - `technique:` holds 8 of 8 keys; the unused `head_still_window_ms` made room for `serve_clear_m`.
    - Module constants in `technique/checks.py` still decide verdicts:
      - in seconds: WINDOW_S 0.14, KNEE_S 0.25, PREP_S 1.5, SWING_S (0.4, 0.06), RECOVERY_S 0.8, PADDLE_S 0.07,
        DROP_S 0.8;
      - ratios: HOLD 0.15 and GRIP 0.3 trunk lengths, SEEN 0.7, TURN 0.75;
      - the knee band's 1.0° + 2.0 × the median spread;
      - the shot direction's 0.5 m minimum;
      - HYPER_DEG 190°.
    - In `technique/body.py`: SHOULDER_Z_M 1.4 m, and SHOULDER_HALF_M 0.2 m. The latter equals the simulator's body; on
      real players it needs a per-player value (round 2).
    - The fixture path's CLEARLY: 0.25 trunk lengths.
    - AGENTS.md: "every threshold in config; to add a key, delete one".
      - (a) Raise the cap to 15 and move the seven in seconds.
      - (b) Keep them in code, like `detect/pose.py`'s MATCH_IOU.
    - The knee band (SPEC 5.8 "reported with a ± band") decides `uncertain` but has no column; the technique schema is
      API_CONTRACT's. Add a `band` column, or report the band in the keyframe caption only?
58. **K20 and set_at_opponent_contact differ by definition: align them?**
    - K20 (SPEC §7) counts the tracker's speed below `metrics.set_max_speed_mps`.
    - The check (SPEC 5.8) is "speed + paddle up", read from the measured foot point and ankles. QC's simulator truth is
      speed only, and all its cases have the wrist up.
    - On the women's trial, K20 against the check's ok: A1 13 / 39 against 9 / 39; A2 21 / 40 against 20 / 40; B1
      36 / 56 against 32 / 56; B2 25 / 54 against 15 / 54. A coach sees two "set" numbers that can disagree.
    - (a) Keep both and name the difference in the report.
    - (b) K20 reads the check's foot speed.
    - (c) The check drops the paddle.

