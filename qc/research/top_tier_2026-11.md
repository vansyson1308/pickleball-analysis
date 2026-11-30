# Top tier in racket-sport video analytics, November 2026 — what they do, what it means for us (QC research)

Written by QC on 2026-11-29 for the owner and the next rounds' specs. Sources at the end; vendor claims are vendor claims.

## 1. Who leads, and what they ship

| Product | Capture → delivery | What the player / coach gets | Known weaknesses (reviews) |
|---|---|---|---|
| **PB Vision** (pickleball leader) | phone or fixed club camera → upload → cloud; reviewers report 3–24 h turnaround | shot-by-shot stats; skill rating calibrated on DUPR + six component ratings (Kitchen Game, Ball Control, Defense, Offense, Court IQ, Targeting); team stats (Forward Pressure, Finishing Ability, Targeting); ball distribution by receiver; trends across games; **video player built around rallies** (auto-skip dead time, rally loop, 0.1–3× speed, frame scrubber); **bookmarks** with notes, tags, drawing, share links; vertical / square clip export with auto-follow framing; **AI Coach** (LLM questions over a game or many, answers jump to shots); natural-language shot search and a query language (PBQL) with CSV export | no manual correction of a wrong outcome or wrong player; ratings inflated against DUPR; no independent accuracy benchmark; "reports what happened, not why"; processing delays |
| **SwingVision** (tennis + pickleball) | iPhone / iPad on the fence, on-device | live line calls, auto score, shot speed / depth / placement, dead-time removal, highlight reels with score and stats burned in, DUPR link | Apple-only; users report wrong scores, drops vs drives confused, spin labels wrong |
| **Club camera systems** (padel / tennis: PlaySight, Wingfield, Clutch, GameCam, PadX, CourtMaster …) | fixed cameras per court, zero setup for players, QR access | full match video, automatic and gesture highlights, heatmaps, stats, player scores / leaderboards, live streams; club sells it per court per month (≈ €25–190) | stats shallow; accuracy rarely shown; value is convenience and sharing |
| **ATP / TDI Shot Quality** (pro tennis) | multi-camera tracking | one 0–10 score per shot from speed, spin, depth, width and its effect on the opponent, weighted per shot type, mapped to point-win chance (2 ≈ 22 %, 9 ≈ 77 %); player cards, live comparisons, leaderboards | needs accurate 3D tracking and many labelled points |
| **Research** | — | TrackNetV4 / V5: ball tracking from frame stacks with motion maps (F1 ≈ 0.99 on TrackNet's set); TT3D: 3D ball flights from one broadcast camera by fitting physics (drag, spin, bounce) to the 2D track, 9–30 cm error, breaks on moving cameras | trained on badminton / tennis / table tennis, not pickleball |

## 2. What the evidence says buyers value

- **No friction.** PodPlay reports AI-analysed replays at its clubs more than doubled in one month after fixed, pre-framed cameras removed setup. Padel vendors compete on "players need nothing".
- **Video first, numbers second.** Every leader built its player around rallies (skip dead time, loop, slow motion, jump to the shot). Highlights and vertical clips are what gets shared.
- **A loop the coach can sell.** Clubs run "record before → drill → record after" lessons and rating events; the before/after comparison sells the next lesson.
- **Trust is the unsolved problem.** Reviews of every product complain about wrong attributions, no way to correct them, inflated ratings and no published accuracy. A columnist's test fits: "Do not buy a dashboard until you know which decision it will change."

## 3. Where we stand

Ahead: every number is measured against QC gates on real footage; uncertain readings are shown as "—"; the score is labelled an estimate; each "3 điều cần sửa" item links the exact moments, and QC has checked them by eye; corrections exist (`pba review` ops, "đã sửa"); pose-based technique checks (knee, ready, contact in front), which none of the above show a coach; everything runs locally (no upload, no cloud fee, the club keeps its footage).

Behind: capture and delivery friction (seven commands and a manual court step today; round 1 after M7 makes it one); the video experience (clips and a film, no player built around rallies, no loop / slow motion / notes); nothing for the player to share; no before/after view for a lesson; winner decoding (≈ 60 % of points on D-PUB), which caps anything built on point outcomes (ratings, shot quality, "finishing ability").

## 4. What to take, by the decision each one changes (QC's proposals, in order)

1. **Guided review in the page** ("Xem lỗi"). One click on a fix plays its 5 moments in a row, each looped 3 s around the moment, 0.5× on demand, keyboard next / previous; the same player opens any rally from `pha-bong` with dead time cut. *Decision changed:* the coach confirms or rejects each fix in a minute, before the session. Built on what we have (evidence moments, clips, the film); offline HTML5 video. Low risk, high effect.
2. **Before / after for a lesson.** `pba compare BEFORE AFTER`: for the fixes of the first match, value → value with its interval, a "đã tiến bộ / chưa đổi / chưa đủ dữ liệu" verdict by sampling error (Wilson for rates), and the moments of both. *Decision:* keep or change the drill; it is the loop clubs sell. Needs names (roster) and two matches; D-OWN gives them.
3. **Coach notes on moments.** Mark a moment, write a note, export one HTML for the player (note + clip at the moment). *Decision:* what the player rehearses this week. Offline: notes saved next to the run as JSON, no server.
4. **Shareable vertical clips.** The best rallies (longest, most shots) cut 9:16 with the camera following the play from our player and ball tracks, our overlay, no claims burned in. *Decision:* none for the coach — it is what spreads the product; cheap because the tracks exist.
5. **Targeting** (who receives the ball, by player and rally phase) — a count we already have in `shots`, exact, no new model; PB Vision ships it.
6. **Not now, and why.** A rating like DUPR needs many players with known ratings to calibrate (PB Vision's own users complain of inflation); a shot-quality score or "finishing ability" learns from point winners, which we decode right ≈ 60 % of the time; an LLM coach speaks with confidence our data has not earned, and our rule is data with evidence, not prescriptions. Each returns when its input is good enough: winners (AC-4.4) and D-OWN with names.
7. **The engine.** Two research bets for later rounds, each measured before it is taken: hardware video decoding (detection ran with the GPU 17 % busy, so decoding bounds the 3.4 h); a temporal ball tracker in the TrackNet line (motion maps over frame stacks) where our per-frame detector loses the ball near bounces and the net, which is where winners go wrong — it needs pickleball labels, so it waits for D-OWN.

## 5. Method we keep from this

- **Decision test.** A feature ships only when it names the coach's decision it changes.
- **Evidence or silence.** Every number on the page opens the moments behind it; what cannot be shown is "—".
- **Measure against the leader.** Hand-backs report capture-to-page time (PB Vision: 3–24 h, cloud) and how many clicks a correction takes (PB Vision: none possible).

## Sources

- PB Vision changelog: https://roadmap.pb.vision/changelog ; component ratings and team stats: https://pbvision.featurebase.app/en/changelog/rocket-get-more-from-every-game
- PB Vision review (turnaround, inflation, no corrections): https://fitnessaitrends.com/blog/is-pb-vision-worth-it-serious-pickleball-players-2026/
- Clubs and AI video (PodPlay × PB Vision): https://podplay.app/blog/turning-ai-analysis-into-programming-and-player-engagement
- App comparison (SwingVision, PickleWatch, PB Vision): https://empowerpickleball.com/best-pickleball-apps/
- SwingVision App Store page: https://apps.apple.com/us/app/swingvision-tennis-pickleball/id989461317
- Padel club camera systems 2026: https://authic.io/blog/the-11-best-ai-camera-systems-for-padel-clubs-in-2026
- Tennis tech and coaching limits: https://www.siliconsnark.com/tennis-tech-in-2026-can-call-every-line-it-still-cant-fix-your-forehand/
- ATP Shot Quality explainer: https://www.nextgenatpfinals.com/en/news/shot-quality-next-gen-atp-finals-2023-explainer
- TrackNetV4: https://arxiv.org/pdf/2409.14543 ; TrackNetV5: https://arxiv.org/abs/2512.02789 ; TT3D: https://arxiv.org/html/2504.10035v1
