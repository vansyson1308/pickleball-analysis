# own1 ground truth (QC-agent) — `own1_gt.json`

Video: `own1.mp4`, 1276×718, 29.99 fps, 11384 frames (0-based index, sequential decode). One recreational doubles game on the centre court: from ~frame 9900 the players meet at the net, they shake hands ~10350–10530, and another group arrives from ~11000.

## Method
1. All frames were dumped with ffmpeg (index alignment checked against OpenCV).
2. Ball candidates: a yellowness mask (G−B ≥ 32, G ≥ R−25) combined with 3-frame differencing (t±2). Blobs were linked into tracks. Detections inside the adjacent-court zones (v<445 and u<345 or u>985) were dropped. Tracks were used only to **propose** rally windows and events.
3. Every hit and bounce in the JSON was checked on zoomed strips of consecutive frames (crops scaled 1–2.6×). Most were checked frame by frame; a few serve and hit frames come from clear track discontinuities and are marked `medium`/`low` with an `uncertainty_frames` value.
4. Rally winners were cross-checked against the doubles serve rotation (who serves next, and from which side). The rotation was consistent in 15 of the 16 transitions. The exception is R6 (see below).
5. Ground positions come from the QC calibration (`own1_calib_gt.json`). Bounce `u,v` is the ball centre at its lowest point, or null if the ball was hidden.

## Contents
- 17 rallies. All have boundaries and a winner; R17's winner is inferred, see below.
- **5 rallies have `events_complete: true`: R2, R3, R6, R12 and R16.** Three of them (R6, R12, R16) are short serve-only rallies.
- 21 hits and 14 bounces. Events are also listed for the incomplete rallies R1, R4, R5, R7 and R13; each of these was verified individually, but those lists are not exhaustive.
- 18 dead-time segments.

**The target of 15 event-complete rallies was NOT met.** Most rallies in this game are 10–20 s dink/volley exchanges with 15–30 shots, played at the kitchen line, with the ball behind the net mesh. Each shot needs its own zoomed check. I chose accuracy over quantity and left those rallies `events_complete: false` rather than guess.

## Self-audit
I re-checked a random 20 % of events from scratch, with new crops and a ±4-frame window (seed 7): 5 hits and 3 bounces.
- Hits: 4 of 5 agreed within ±2 frames (194→195, 539→538, 1313→1314, 1593 exact). The R16 serve was wrong by 8 frames (9234 → corrected to 9242). It had been taken from a coarse step-3 strip, while the ball was still falling toward the paddle.
- Bounces: 2 of 3 agreed within ±2 (3050→3051, 9264→9265). The third, R2 at 523, cannot be verified: it is hidden behind the near player's body. It is now 524 and marked `low`.
- **Agreement: 6 of 8 (75 %) within ±2 frames.** The JSON already holds all the corrected values.
- Lesson: serve frames read from coarse strips are unreliable. R17's serve (9756) is the only one still in that state. It is therefore given only as a `start_frame` with ±4 and is not in `hits`.

## Hard parts and ambiguities
- **Far court is extremely compressed.** The far half spans v ≈ 393–440 (about 12 px of v ≈ 3 m of depth), and all of it is seen *through the net mesh*, because the camera is 1.48 m high. Far bounces are 3–4 px blobs that turn grey behind the mesh, and the colour detector misses them. Far in/out calls from pixels have roughly ±1 m of uncertainty.
- **Deep serves (R6, R12, R16).** The serves bounced at v≈382, 389 and 387, while the serves that were played in R2 and R3 bounced at v≈390–395.
  - R12: the receiver scooped the ball and the side changed; labelled out, winner far, medium.
  - R6: by calibration the serve is clearly long, and the receiver let it pass. But the same server served again from the other side, which by rotation implies near won. Labelled out, winner far, `low`, with the conflict noted.
  - R16: the receiver lunged and missed, and the rotation says near won. Labelled ace, winner near, `low`. If the serve was in fact out, flip the winner.
- **Contacts hidden by near players.** The first serve (R1) is hidden by the near player in white, so R1 starts at an estimate. The R2 near bounce at 524 and white's hit at 1030 (R3) are behind bodies. In R6 the server is at the right edge of the frame, partly out of view.
- **End frames of incomplete rallies** (R4, R5, R7–R11, R13–R15, R17) are ±4–15 frames. Their winners come mainly from the serve rotation, not from seeing the final shot, so they are `low`. For R17 the winner (near) assumes side-out scoring: the game can only end on a point won by the serving team.
- **Several balls in play at once.** Balls from the adjacent courts cross the frame. In R16 a second ball near the far receiver at first fooled the track into a serve 8 frames too early.
- `end_frame` for unreturned balls that end up rolling (R2, R16) is an approximate second bounce.
- **Not a rally:** the 6746–7709 gap includes people walking right in front of the camera (~7040–7560) and balls being thrown back. No serve was found in it, but a short rally there cannot be fully ruled out.

## Low-confidence summary
- Rallies: R4, R5, R6 (winner), R7–R11, R13–R17 (winner and/or end).
- Bounces: R2 at 524 and 562, R16 at 9271.
- Hit: R7 at 3491.

Scratch scripts (detector, tracker, strip tools) are in `/home/claude/own_label/scripts/`.
