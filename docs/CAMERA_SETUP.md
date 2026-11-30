# Camera setup at the club court (fixed camera) — v2, 2026-11-08

**Supported vs recommended (DECISIONS D17, 2026-11-10).** The app works with any *fixed* camera that sees the court — tripod or
fence height, behind the baseline or at a corner — after a one-time manual calibration of that camera position (since 1.0.0: step
2 "Sân" of the app's **Trận mới**, the court points clicked on one frame; on the command line, the review page's "0. Sân").
What a low or oblique view costs is stated per video in the report: far-side players are partly hidden by the net and by near
players, far-court positions are coarser (few pixels per metre), ball depth is less certain. The table below is the
**recommendation** for the club's own mount, where technique-level detail is the goal.

Goal: one camera that sees the **whole court incl. all 4 corners and ~3 m behind each baseline**, only the analysed court, never moves
during a session. Owner decision D5: mount at ~4 m.

| Item | Recommendation | Minimum |
|---|---|---|
| Position | Centred behind one baseline (on the court's long axis), 3–5 m behind the baseline | 2 m behind |
| Height | **3.5–5 m** (pole, wall or ceiling mount) | geometric minimum below |
| Resolution / fps | 1920×1080 @ 60 fps (50 fps if the hall's LED lighting flickers — mains is 50 Hz in Vietnam) | 1920×1080 @ 30 fps |
| Shutter / exposure | **locked exposure**, shutter ≤ 1/500 s (ball blur: 15 m/s × 1/60 s = 25 cm streak, × 1/500 s = 3 cm); raise ISO rather than slow the shutter | auto, if the hall is too dark — then expect worse ball tracking |
| Lens | hFOV 70–90°, **linear** (no fisheye; GoPro "Linear", DJI "Standard/Dewarp") | — |
| Stabilisation | **off** (EIS crops and shifts the frame; calibration assumes a fixed image) | — |
| Mount | rigid; no zoom, no auto-reframing, no PTZ movement | — |
| Framing | far baseline fully visible with ~1 m margin above; near baseline and ~3 m behind visible; neighbouring courts cropped out as far as possible | all 4 corners |
| Files | one file per game (or per session), start recording before the first serve; keep the original (no re-encode) | — |

**Geometric minimum height** (so that the net tape appears below the far baseline, i.e. the far court is seen over the net, not through it):
`h > 0.914 · (13.41 + d) / 6.7` with `d` = distance of the camera behind the near baseline (m). d = 3 → 2.24 m; d = 4 → 2.37 m; d = 5 → 2.51 m.
More height = better depth resolution of the far court: at 1.48 m (own1) the far court spans ~4 px per metre; at 4–5 m and 1080p ~20–25 px
per metre. That is why the far half of own1 was unusable and why 3.5–5 m is recommended.

**Equipment that fits** (owner's choice, D5): a GoPro-class action camera (Hero 12/13, DJI Osmo Action 4/5) on a 4–5 m pole or wall bracket,
USB-C powered, linear FOV, 1080p60, exposure locked; or a permanently mounted 4K IP camera (25/30 fps, less shutter control — fine for
positions, weaker for the ball). Test the existing phone on the pole first: if the ball is a long streak, fix the light, not the camera.

Optional second camera (later, for side-view technique and better 3-D): side of the court at the net post, 3–4 m high, synced by clap/flash.

Recording tips: note team names and who serves first if you can (the report auto-detects the first server but will show what it found);
avoid people standing between camera and court; keep the roster frame simple (all four players standing apart before the first serve helps
the automatic roster proposal).
