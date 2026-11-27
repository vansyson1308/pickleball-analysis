# CURRENT archive — M6 round 2 (builder log and questions 59–61, verbatim as handed back in `028319b`)

Archived by QC on 2026-11-27 with the M6 round-2 verdict (ACCEPTANCE M6, DECISIONS D30).

## Builder log
### M6 round 2 (builder) — handed back 2026-11-27: A `3a595e8`; evidence [`M6_ROUND2_EVIDENCE.md`](M6_ROUND2_EVIDENCE.md)
M6 round 1's log and questions 56–58: [`archive/CURRENT_m6_round1_2026-11-27.md`](archive/CURRENT_m6_round1_2026-11-27.md).
- **Built:** (a) 7.C.2 a FAULT only beyond L · tan θ + clear (L 0.40 m); (b) the physical range (reach ±1.6 m, knee
  80–190°, and foot speed ≤ `qc.max_player_speed_mps`), value kept; (c) each player's build: half-width (near half,
  else far), leg ratio and length from his longest near-half legs, SHOULDER_HALF_M gone, `run.json › technique_builds`;
  (d) five keys (13 / 13), the `band` column, value ± band in captions; (e) K20 from the set check's speed, `n_track`.
- **Beyond the brief, put to QC (59–61):** a knee gets a verdict only when the leg's length bears the angle out
  (LEG_FIT); a serve FAULT needs the paddle seen at the contact (F-v2-66).
  - The reason for LEG_FIT, measured on D-PUB: near players are seen at tan θ · away ≈ 0.10–0.15. A 30° bend moves the
    knee ratio by ≈ 0.01, while the model's two legs disagree by 0.05 (IQR) on one body.
- **Low-camera scene:** all eight ≥ .85; confident wrong .024 → .016.
  - early_prep .70 → .90: each sample in its own frame's trunk (a player near the camera grows).
  - knee_vs_waist .72 → .889: the fit's ball where the shot's own contact height is empty.
  - High scene all ≥ .90; early_prep .952 → .905 (a hold split by the hips dropping).
  - `test_m6.py` all pass but AC-6.3 [OWN]; `test_metrics.py` 34/34.
- **D-PUB:** serve FAULTs 0 (women's 103 UNCERTAIN); knee_vs_waist verdicts 4 / 5 / 1 (round 1: 12 / 23 / 1); QC's
  round-1 implausible knees and reaches give no verdict, value kept.
  - Of the ten knee verdicts, two are wrong (Daytona #266, Orlando #151); values run deep in lunges (#163).
  - Keyframes for every near-side shot: 150 / 156 / 64, in `runs/m6r2/final/<clip>/keyframes`.
- **Guards:** D-PUB events, contacts and players byte-identical; shots and rallies identical; metrics move only in K20 / K22
  / K23. Daytona `pub_score` .878 / .879, 21/41; dev 173/216, 22/81, 13/52. Women stage 79.0 s (+ technique 7.6 s);
  AC-6.4 24 / 37 / 22 %; technique 724 / 760 lines, 13 / 13 keys.
- **Tests:** unit 598 passed, 1 failed (`band` missing from a SPEC column list; fixed, that file 13/13). Acceptance
  `-n 6`: 329 passed, 5 failed (the carry, same values as round 1), 8 skipped.
- **Review:** an independent review found 2 high and 3 medium items, fixed or in Questions 59–61.

## Questions 59–61
59. **Knees from the public cameras: is "mostly uncertain" the intended outcome until a side camera?**
    - Measured (evidence › (c)): near players are seen at tan θ · away ≈ 0.10–0.15. A 30° bend moves the knee height
      ratio by ≈ 0.01, while the pose model's two legs disagree by 0.05 (interquartile) on one body in one frame. The
      per-player build removes each player's offset, not that scatter.
    - Built: a knee gets a verdict only when the leg's own hip-to-ankle length bears the angle out (LEG_FIT 6 % of the
      leg); 4 / 5 / 1 knee_vs_waist verdicts remain per clip. Their verdicts are right but for Daytona #266 and Orlando #151; their
      values run 20–40° deep in lunges.
    - The build takes the longest posed legs as straight, unchecked. On Daytona's sampled frames they are straight
      stances between points. A player never straight while posed would read straighter.
    - Options:
      - (a) accept for M6;
      - (b) also pose stances between points for the build (round 3);
      - (c) read the knee from the leg's length where it is the better-conditioned (deep knees), with its own band.
    - My recommendation: (a) and (b).
60. **contact_in_front's band.**
    - The reading rests on the fitted contact height. From these cameras a height error δ moves it by δ / tan θ ≈ 7–10 δ
      (0.1 m ≈ 0.7–1 m). The physical range catches only the extremes.
    - Options: (a) as now; (b) a `band` from the fit's height error, with no verdict within it of the threshold.
      My recommendation: (b), round 3.
61. **Two readings of SPEC v2.16 to confirm:**
    - a serve FAULT needs the server's paddle box seen at the contact, for 7.C.3 as for 7.C.2 (women's 103: a 7.C.3
      FAULT with no paddle within 0.1 s, a non-serve on QC's frames);
    - "a reading outside what a body can show" extended to foot speeds by the run check's own `qc.max_player_speed_mps`
      (8 m/s; one reading each on Orlando).

