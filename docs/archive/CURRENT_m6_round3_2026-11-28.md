# CURRENT archive — M6 round 3 (builder log and questions 62–64, verbatim as handed back in `5286369`)

Archived by QC on 2026-11-28 with the M6 round-3 verdict and M6's close (ACCEPTANCE M6, DECISIONS D31).

## Builder log
### M6 round 3 (builder) — handed back 2026-11-28: A `1d11299`; B traced, no code; evidence [`M6_ROUND3_EVIDENCE.md`](M6_ROUND3_EVIDENCE.md)
M6 round 2's log and questions 59–61: [`archive/CURRENT_m6_round2_2026-11-27.md`](archive/CURRENT_m6_round2_2026-11-27.md).
- **A built:**
  - (a2) knee_vs_waist_bend decides by an error band: the larger of the window's noise and each player's straight legs'
    scatter read as a knee is read (`Build.leg_ratio_sd`, non-overlapping ±KNEE_S windows), carried through his depth
    (`ratio_band`). The spread is .004–.007 on QC's scenes and .007–.021 on D-PUB (bands ± 20–67°).
  - (a3) "—" in a caption outside the physical range (`checks.physical`), value kept: 61 / 172 / 15 D-PUB values.
  - Measured and not shipped: (a1) contact_in_front's band (Q 63); ready_position's error band (Q 62); a hips-back
    term (Q 64). (a4) not built.
- **QC's scenes:** identical to round 2 on every check (high ≥ .90, low ≥ .85, confident wrong .016). `test_m6.py` all pass
  but AC-6.3; `test_metrics.py` 34/34.
- **D-PUB knee_vs_waist_bend verdicts** 4 / 5 / 1 → 3 / 0 / 0, judged against QC's round-2 frame readings:
  - 0 wrong: round 2's Orlando #151 and Daytona #266 are `uncertain` now;
  - 1 of 3 covered (gate 80 %): Orlando #27 and #107 read 112 ± 20–22° where the frames show 140–150° (Q 64);
  - every other check is round 2's;
  - serve FAULTs 0. Orlando #253 (1.35 m, QC: implausible) is still shown (Q 63).
- **B: nothing built.** AC-4.7's scenes have no pose (F-v2-60, F-v2-61). The 236.97 net end is decoded right, but the
  next serve overrules it: the same missed serve fault (F-v2-60) that is the rally count's miss.
- **Guards:**
  - D-PUB events, contacts, players, shots and rallies identical; metrics only K20 / K22 / K23;
  - every probe log identical (Daytona .878 / .879, 21/41); dev 173/216, 22/81, 13/52;
  - women stage 79.5 s; AC-6.4 24 / 37 / 22 %; technique 755 / 760 lines, 13 / 13 keys.
- **Tests:** unit 603 passed. Acceptance `-n 6`: 329 passed, 5 failed (the carry, same values), 8 skipped.
- **Review:** three diff-reviewer passes. Fixed: the spread's overlapping windows (high) with two tests that fail on
  them; a contact band shown but ignored; docstrings. The spread's small sample stays (evidence).

## Questions 62–64
62. **ready_position's band (A a2).** knee_vs_waist_bend now decides by the reading's error band: the larger of the
    window's noise and his straight legs' scatter read as a knee is read (`Build.leg_ratio_sd`), each with n_se = 2.
    ready_position keeps the window's noise band (round 2's).
    - With the error band, QC's low scene drops ready_position from 51 to 27 of 59 (50 of 59 at 1 sd; measured with
      round 3's first, overlapping estimator; the shipped one's spread is 1.0–1.2x as wide on that scene). The truth
      cases read 158–167° (truth 155°) and 180° (truth 178°): 3–12° from the window's 170° end, inside a 2-sd band of
      8–15° at that camera.
    - On D-PUB the noise band decides ready's knee part 92 times (median band 3.6–6.3°; 32 `ok`); the error band would
      decide it 6 times.
    - (a) keep the noise band; (b) the error band, with QC's low-scene ready truth made camera-aware (as Answer 56's serve
      truth); (c) other.
63. **contact_in_front's band (A a1): not shipped.** I built and measured the fit's own height error (sigma × 1.96, moved
    along the wrist's ray):
    - QC's high scene: that sigma is honest (90 % of the true contact heights within 1.96 sigma). "No verdict within the
      band" still drops contact_in_front from 35 to 29 of 36, and the low scene from 20 to 17 of 22 (32 and 18 at
      1 sigma). The truth cases' readings sit 0.03–0.22 m above the 0.1 m threshold.
    - D-PUB: the fit's sigma is 5–25 mm at QC's Orlando #107 and #253, giving bands of 0.09 and 0.14 m. Both stay `ok` at
      1.30 and 1.35 m, against about 0.3–0.6 m on the frames. The band understates that error 7–10x.
    - The error there is the wrist-height assumption: at tan 0.12, a wrist up to a paddle's length above a low ball reads
      1–3 m ahead.
    - Shown with round 2's call, 23 D-PUB captions would carry a band that contradicts their verdict.
    - So the call and the table are round 2's. Options: (a) the rule with QC's contact truth re-based; (b)
      contact_in_front `uncertain` from cameras whose depression at the wrist is below a bound QC names; (c) carried.
64. **The knee forward or the hips back (A a2, F-v2-67).** A camera behind the player sees the knee moving forward and the
    hips sitting back alike, as height. The reading assumes the hip is over the ankle.
    - If the shin is vertical instead, the same reading is a straighter knee. On straight legs nothing changes; in a
      lunge at D-PUB's depth the knee is 25–43° straighter (112 → 154°, 87 → 147°).
    - That is F-v2-67's pattern and (a2)'s ("0° on straight legs, 25–40° on lunges"). The straight-leg scatter alone
      cannot show it: it is widest on straight legs.
    - **As a band term** (measured with the first estimator):
      - D-PUB keeps two knee verdicts, both covered, none wrong: Orlando #150 (flag, 180 ± 26) and Daytona #163 (ok,
        87 ± 63).
      - But QC's low scene drops knee_vs_waist_bend from 16 to 10 of 18: a 115° knee at its 0.19 depth reads as up to
        151°.
      - Not shipped.
    - **Without it (shipped)**, D-PUB keeps three verdicts:
      - Orlando #27 and #107 (112 ± 22 and 112 ± 20): QC's frames read 140–150°, so the verdict is right but the value
        is outside its band.
      - Orlando #150 (flag, 180 ± 28): covered.
      - Daytona #163 is now `uncertain` (87 ± 64; the first estimator gave ok, 87 ± 30).
      - 0 wrong, 1 of 3 covered (gate: 80 %).
    - Options: (a) the bound, with QC's low-scene knee truth made camera-aware; (b) as shipped, the D-PUB coverage gate
      failing; (c) knee_vs_waist_bend `uncertain` from these cameras (Answer 59's alternative), by a rule QC names. The
      one rule I measured that does it, the posture bound, also takes QC's low scene below .85.

