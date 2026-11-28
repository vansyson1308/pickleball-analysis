# CURRENT archive — M7 round 1 (builder log and questions 65–69, verbatim as handed back in `a6c5e58`)

Archived by QC on 2026-11-28 with the M7 round-1 verdict (ACCEPTANCE M7, DECISIONS D32).

## Builder log
### M7 round 1 (builder) — handed back 2026-11-28: A0 `a8a3946`, A `4e6e918`; evidence [`M7_ROUND1_EVIDENCE.md`](M7_ROUND1_EVIDENCE.md)
M6 round 3's log and questions 62–64: [`archive/CURRENT_m6_round3_2026-11-28.md`](archive/CURRENT_m6_round3_2026-11-28.md).
- **A0 (SPEC v2.18):** `technique.depth_tan_min` 0.4 (14 / 14 keys, 773 / 800 lines). Below it, knee_vs_waist_bend's ok,
  ready_position's knee part and contact_in_front (both ways; read on the wrist's ray, Q 67) are `uncertain`, value and
  band kept; a straight leg's flag stands.
  - AC-6.2 low scene PASS on W (was FAIL): ready .576 → .983, contact .318 → .909, knee .556 → .889; high unchanged;
    confident wrong .016 / .007. `test_m6.py` + `test_metrics.py` 74 passed, 1 skipped (AC-6.3).
  - D-PUB knee verdicts 3 / 0 / 0 → 1 / 0 / 0: 0 wrong, 1 of 1 covered on QC's round-3 readings (QC's review pending).
    #27 / #107 `uncertain` (tan 0.29), #150's flag stands. Decided share ready .16 / .14 / .10 → .14 / .11 / .07,
    contact .20 / .19 / .15 → .00 (Orlando #187 left, Q 66), knee .03 → .01. Only technique and K22 move.
- **A (AC-7.0):** `pba clips` (also run by analyze unless `--no-video`): a stream-copy clip and an H.264 overlay (ball
  trail, landing marks, ids, score, minimap; from the tables only) per rally, `clips/index.json` as the contract, the
  report's rally list linking them while the tables are the clips' own.
  - AC-7.0's measured gates PASS on W (QC's 10-overlay check pending): 60 / 52 / 35 rallies, each with a clip and an
    overlay; durations +0.02–0.06 s over t_end − t_start + 2 s (GOPs 6 / 7 / 5 s); overlays exactly the span's frames;
    index as the contract.
  - AC-7.4: 6.6 / 8.5 / 3.3 s per rally on W (the cut ~0.1 s, the rest the overlay's re-encode).
- **Guards PASS:** D-PUB events, contacts, players, rallies, shots, ball identical; every probe log identical (Daytona
  .878 / .879, 21/41); dev 173/216, 22/81, 13/52; women stage 75.8 s; AC-4.7's five failures identical (carried).
- **Tests:** unit 622 passed. Acceptance `-n 6`: 329 passed, 5 failed (the carry), 8 skipped; `test_m0` / `m1` /
  `m3` (the CLI) re-run on A's final code: 84 passed, 3 skipped.
- **Review:** diff-reviewer on A0, A (twice) and the docs; findings fixed (A: ffmpeg failures, a stale or partial index,
  stale overlays, the video's start offset, homography rings, ids kept inside the frame, tests of the drawing).
- **Questions 65–69:** the clips' cap (483 lines, 0 keys), feet below the frame (F-v2-25), contact's read point,
  ready's too-deep flags, `clip_path`.

## Questions 65–69
65. **A cap for the clips (A; set by QC when proposed).** The clips are `report/clips.py` (192 lines: the cuts, the
    video's start offset, the index, the run's camera, the tables' digest, the stage time) and `report/overlay.py` (291
    lines: the drawing and the decode → draw → encode pipe). They have no config key: the ±1 s padding is SPEC §5.10's.
    The rest are presentation constants that change no table: the trail's 0.6 s and its 0.15 s gap, `PLAYERS_S` (0.1 s,
    the nearest players row drawn on a frame without one), the rings, colours and x264's `veryfast` / CRF 23. I propose
    `report/clips.py` + `report/overlay.py` ≤ 500 lines, 0 keys, and a separate cap for round 2's report
    (`report/html.py`, 107 lines now) once its tests are written. The clips use ffprobe, which ships with ffmpeg, for the video's start offset (0, logged, without it).
66. **Feet below the frame's edge (F-v2-25, found in A0's D-PUB check).** The one contact_in_front verdict A0 leaves on
    D-PUB, Orlando #187 (`flag`, −0.03 m, A2 returning at 605.9 s), stands on a foot point the camera does not show. His
    feet are below the frame: his players row at that frame is interpolated (v = 1073 of 1080), and the measured rows
    within ±2 frames come from a detection box cut by the frame's bottom edge. By eye his paddle meets the ball beside and
    ahead of him.
    - Measured: players rows at the bottom edge (v ≥ 1072) are 3.8 / 2.6 / 2.7 % of the measured rows. The decided
      technique rows whose player has only such rows within ±2 frames of the shot are 57 of 981 (Orlando), 24 of 1123
      (Daytona) and 2 of 354 (women): stationary_at_contact, backpedal, set_at_opponent_contact, early_prep,
      ready_position and #187 (`runs/m7r1/edge_feet.log`).
    - A rule that fits SPEC 5.8's "a check that cannot be read is uncertain": a foot point from a box cut by the frame's
      bottom edge is not measured (`Seen.foot` drops it; the ankles path already needs confident ankles). It would move
      technique and K20 / K22 / K23 only. Not built: it is not SPEC v2.18, and A0 is that rule alone.
    - Options: (a) that rule in round 2; (b) leave it (the near-lens players stay reported as F-v2-25); (c) other.
67. **Where contact_in_front's tan θ is read (A0).** SPEC v2.18 says "the wrist at the fitted contact height". The build
    reads it at the paddle wrist's own point, its ray met at that height (the point `in_front` measures). On that ray
    tan θ is the ray's slope whatever the assumed height, which is the slope that turns a height error δ into δ / tan θ of
    depth. QC's truth (`qc/sim/technique_gt.depth_tan`) reads it at the player's track position at that height.
    - QC's scenes pass as built (low contact_in_front .909, 20/22; high .972).
    - On D-PUB the two points fall on different sides of 0.4 for 7 of 112 contact rows (`runs/m7r1/tech_ab.md`).
      Orlando #10, #169, #182, Daytona #78, #114 and women #63 read 0.42–0.49 at the foot point and 0.23–0.33 on the wrist
      ray: `uncertain` as built, with values 0.40–1.17 m, the kind QC found 2–3× too far ahead in M6. Orlando #187 reads
      0.35 and 0.41: `flag` as built, on cut-off feet (Question 66).
    - (a) as built (the wrist's ray); (b) QC's point (6 more decided, #187 `uncertain`); (c) other.
68. **ready_position's "too deep" flags below the bound (A0).** SPEC v2.18 makes the knee part unseen only "when it would
    make the verdict ok", so a reading under `ready_knee_min_deg` (140°) still flags at any depression. The hips sitting
    back read as a bend too (Question 64: #27 / #107 read 112° on stances of ~140–150°), so such a reading below tan 0.4
    is as ambiguous as an `ok`.
    - In the final runs, ready_position flags with a knee under 140° number 15 / 32 / 1 of 65 / 59 / 12. Some may also
      have a dropped wrist; 18 / 12 / 3 read over 170°, and 32 / 15 / 8 have no knee read and flag on the wrist.
    - A0 did not change them: 65 / 59 / 12 flags before and after.
    - (a) as built; (b) a too-deep knee part unseen below the bound (a too-straight one stands); (c) other.
69. **`rallies.clip_path` (A).** SPEC §4.2's column stays null. Filling it in `pba clips` would break the rallies
    byte-identity guard, and `clips/index.json` already carries each rally's files. (a) leave it null, the index is the
    link; (b) fill it from `pba clips` from M7 round 2 (a guard on rallies then excludes that column).

