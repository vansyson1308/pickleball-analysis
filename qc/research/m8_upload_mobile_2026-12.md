# M8 — "Upload a video, get the report on your phone": research and plan (QC, 2026-12-04)

Written by QC as PM for the owner's direction of 2026-12-04 (DECISIONS D41): (1) the app works and looks right on a
phone; (2) the input is simple — a customer uploads a video, one rally or a full match, and gets the detailed PDF report
and the HTML report with its overlay clips; "like PB Vision, but more premium, more accurate, fewer errors, more vivid".
Vendor claims are vendor claims; sources at the end. Builds on `qc/research/top_tier_2026-11.md` (what the leaders ship).

## 1. What "like PB Vision" means, measured

| | PB Vision (2026) | Us today (1.1.1) |
|---|---|---|
| Capture | phone app records or imports from the camera roll; framing and quality feedback before upload; club partners with fixed, pre-framed cameras ("the more consistent the video, the better the accuracy") | the owner's Windows PC; the user pastes a path and clicks the court on a frame |
| Input limits | H.264, 30 / 60 fps, 1080p recommended (above 1080p only with 4K enabled), ≤ 30 min per upload, ≤ 2 GB; splits a video into games | anything ffmpeg reads, but AV1 / HEVC / VFR / rotation / HDR untested; no capture checks |
| Turnaround | "about 30 minutes per standard-length game" (partner docs); reviewers report 3–24 h | 5.9–10.8 × the video's length on the laptop GPU (Daytona 932 s → 12,236 s, 3 h 24 min) |
| Delivery | app + web page per game; per-player stats, shot explorer, AI Coach clips, DUPR-scale rating, highlights export; uploads queued in the background with progress | one offline `report.html`, a PDF only through the browser's print, the film, overlay clips, vertical share clips; nothing reachable from a phone |
| Price | first game free; 60 min $9.99, 300 min $39.99, 1,200 min $99.99; Starter / Premium tiers | — |

What we already have that PB Vision does not show: a coach's PDF in Vietnamese on the owner's design; "3 điều cần sửa"
chosen by rule with the exact moments as evidence and a guided review ("Xem lỗi"); pose-based technique checks with
keyframes; a trust line and "chưa rõ" wherever the camera cannot see — the report says what it does not know. What we
lack is everything between the customer's phone and that report, and speed.

## 2. Critical reasoning before building

1. **"More accurate than PB Vision" is a claim we cannot make yet.** Our only accuracy numbers are on public broadcast
   footage (point winner 21 / 41 on Daytona). The honest route is a **head-to-head benchmark**: 3–5 club games filmed
   with the standard camera, uploaded to both PB Vision and our app, scored against QC's truth on the same rallies
   (rallies found, shots per rally, winner, score, serve / return depth, third-shot type). We claim only what we win.
   Cost: a few dollars of PB Vision minutes. This is **AC-8.9** and gates any public claim.
2. **"Fewer errors" is a design property, not only a model property.** The cheapest errors to remove are input errors:
   a phone video that is rotated, HDR, variable-rate, too dark, handheld, or does not show the court. PB Vision checks
   framing before upload; we check every input and say, in Vietnamese, what is wrong and how to film it — before the
   customer waits hours for a bad report. Round 1 does this.
3. **"Simple input" collides with our manual court step.** Auto court detection exists (`court_best.pt`, 14 keypoints,
   the M1 solver) but QC's customer run needed hand clicks on broadcast footage. On a club's fixed camera it should work;
   where it does not, the fallback is four taps on the phone, not a desktop tool. Measured on D-OWN (round 4).
4. **A phone cannot reach the app as it is.** `pba app` serves 127.0.0.1 on the owner's PC. Any phone access needs
   either the club's LAN (free, today) or a hosted service (an owner decision: cost, licensing, privacy — §4).
5. **Big uploads break naïve designs.** A 30-minute 1080p phone video is 1–4 GB. Cloudflare's proxy caps a request body
   at 100 MB on its Free / Pro plans, so a tunnel to the PC cannot take one-request uploads; object storage takes them
   directly (Cloudflare R2: 5 GiB in one PUT, multipart up to 10,000 parts, presigned URLs) and resumable protocols (tus,
   S3 multipart through Uppy) survive a dropped mobile connection. Every design here uploads in chunks that resume.
6. **Speed decides the business model.** At today's 6–11 × real time on a laptop GPU, one club PC finishes two or three
   matches a day, and a cloud GPU's cost per match is unknown until measured (RunPod pods: L4 $0.69 / h, RTX 4090 $0.89 /
   h, A5000 $0.27 / h). Speed gets its own round with a measured gate before any hosting money is spent.
7. **Short clips are a different product.** One rally (5–60 s) has no serve sequence, no score, maybe no identity
   context; the report must be the rally view (shots, technique, overlay, the 3-D ball), not a match report with empty
   sections. Its own round, after the match path works from a phone.

## 3. Architecture — options and the recommendation

| | A. PC + tunnel | B. All cloud | **C. Cloud front, pull workers (recommended)** |
|---|---|---|---|
| How | Cloudflare Tunnel to `pba app` on the club PC | web app + storage + GPU in one cloud | a small web front + object storage (R2) + a job queue; **workers pull jobs over outbound HTTPS** — the club PC today, rented GPUs when volume grows |
| Upload | through the tunnel: 100 MB per request (chunking required); the PC must be on | direct to storage | direct to storage (presigned, multipart, resumable) |
| Cost | ~0 | GPU hours + storage + front | storage + front ≈ small; GPU only when the club PC is not enough |
| Risk | the PC is the single point of failure; home internet uplink | licensing and privacy duties apply in full; cost before revenue | same duties as B for the hosted part; no inbound port on the PC |

C is chosen because the same **worker contract** (`pba job DIR`: `job.json` in, `status.json` and `outputs.json` out)
runs everywhere, and it can start with zero hosting: **phase 1 is "club-local"** — `pba app` on the club's Wi-Fi, a
phone opens it from a QR code, uploads in chunks, follows the progress, reads the report. Phase 2 moves the front to the
cloud only after the owner decides §4.

## 4. Decisions only the owner can take (before phase 2, not blocking phase 1)

- **H1 Hosting and budget:** stay club-local, or a hosted front (C) with which storage and GPU budget per month.
- **H2 Licensing:** Ultralytics states that SaaS, API or cloud use of YOLO requires its Enterprise licence or releasing
  the whole project's source (models included) under AGPL-3.0. Our detector, pose and court models are YOLO. Options:
  buy the licence (quote on request), open-source the product, or retrain on Apache-licensed detectors / pose models
  (weeks of work, accuracy to be re-proven on every gate). Club-internal use as today is what the README states.
- **H3 Personal data:** match videos show identifiable people. Vietnam's Personal Data Protection Law (91/2025/QH15) is
  in force since 1 January 2026 with Decree 356/2025/NĐ-CP guiding it; penalties reach 5 % of the prior year's revenue
  for cross-border transfer violations and 3 billion VND for others. A hosted service needs at least: the uploader's
  consent (and the players'), a stated purpose, retention and deletion, and — for storage abroad — the transfer
  formalities. QC is not a lawyer: a Vietnamese lawyer reads this before phase 2.
- **H4 Accounts and payment:** links without accounts (as PB Vision's per-game page), phone-number / Zalo sign-in, or
  club-managed; free, per match, or per minute.

## 5. Datasets and methods (what is available, what is not)

- Public pickleball data is thin: Roboflow Universe has small community sets (ball, players, court; licences per set,
  to be checked one by one). RacketVision (2025) covers table tennis, tennis and badminton (not pickleball): its best
  ball tracker, multi-sport TrackNetV3 with background median, reaches precision .92–.95, recall .76–.88. PadelTracker100
  (2026) is padel, ~100,000 frames, with pose and shot labels. None replaces our own footage.
- **The moat is D-OWN with consent:** every club video the customer agrees to share for improvement is training and test
  data from the exact camera we serve. The consent line goes into the upload screen from the first hosted version.
- Methods for this module are engineering, not research: ffmpeg normalisation (rotation, constant rate, tone mapping,
  scaling), court keypoints + the existing solver with a quality bound, resumable uploads, headless Chromium for the
  PDF, mobile-first CSS.

## 6. The plan — rounds with gates (each one hypothesis, measured, QC-verified)

| Round | Hypothesis | Gate (summary; the full gates in ACCEPTANCE M8) |
|---|---|---|
| **M8 R1** (next) | any phone video becomes a clean input with a verdict, and one command makes the whole deliverable — HTML, **PDF**, clips — without a hand | `test_m8.py` 12 / 12; the phone-trait matrix on W; the owner's own phone videos ingested; a conformant file copied, never re-encoded (D-PUB tables unchanged); Answers 97–98 |
| R2 | the report reads and plays well on a phone | 360–430 px: no sideways scroll, targets ≥ 44 px, clips inline and full-screen with the overlay, first view fast on throttled 4G; checked on the owner's phone |
| R3 | a phone at the club uploads a match and gets the report, no PC hands | `pba app` on the LAN by QR, chunked resumable upload (a dropped Wi-Fi resumes), court taps on the phone when auto fails, progress, the report; end-to-end on the owner's phone |
| R4 | the court is found without clicks | auto calibration on D-OWN and D-PUB within QC's points' error bound, with a quality score that refuses rather than guesses |
| R5 | one rally in, a rally report out | QC's rally cuts from D-PUB: shots, hitter, overlay, technique as in the match tables |
| R6 | the analysis runs at ≤ 1.5 × the video's length on a desktop GPU | measured per stage; tables within the D-PUB guards |
| AC-8.9 | we are more accurate than PB Vision on our club's footage | the head-to-head on 3–5 D-OWN games |
| Phase 2 | the same experience from anywhere | after H1–H4: hosted front, storage, queue, consent, retention |
| Phase 3 | premium | player tagging from thumbnails; a top-down / 3-D replay of each rally beside the video; progress across matches; an AI coach answering questions over the tables, every answer linked to its moments |

## Sources

- PB Vision partner API docs: https://pbv-public.github.io/partner-sdk-nodejs/
- PB Vision on the App Store: https://apps.apple.com/us/app/pb-vision/id6467020610
- PodPlay × PB Vision: https://podplay.app/blog/podplay-x-pb-vision-raising-the-ai-video-analysis-bar-for-pickleball-clubs
- Cloudflare R2 limits: https://developers.cloudflare.com/r2/platform/limits
- Cloudflare upload limits by plan (secondary source): https://fast.io/resources/cloudflare-upload-limit/
- tus resumable upload protocol: https://tus.io/protocols/resumable-upload ; Uppy: https://uppy.io/docs/tus/
- RunPod GPU prices: https://www.runpod.io/gpu-prices
- Ultralytics licensing: https://www.ultralytics.com/license
- Law 91/2025/QH15 in force 1 January 2026 (official): https://hatinh.gov.vn/vi/bai-viet/luat-bao-ve-du-lieu-ca-nhan-chinh-thuc-co-hieu-luc-thi-hanh-tu-ngay-112026 ;
  https://sbv.gov.vn/en/w/tri%E1%BB%83n-khai-thi-h%C3%A0nh-lu%E1%BA%ADt-b%E1%BA%A3o-v%E1%BB%87-d%E1%BB%AF-li%E1%BB%87u-c%C3%A1-nh%C3%A2n-1
- Decree 356/2025/NĐ-CP, full text (Ministry of Justice database): https://vbpl.moj.gov.vn/TW/Lists/vbpq/Attachments/187276/ND.356.2025.doc
- RacketVision: https://arxiv.org/html/2511.17045v3 ; PadelTracker100: https://pmc.ncbi.nlm.nih.gov/articles/PMC12926558/
