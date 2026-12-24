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

## 4. Decisions only the owner can take (answered 2026-12-04: §7)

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

## 6. The plan — rounds with gates (each one hypothesis, measured, QC-verified; order as of the owner's 2026-12-04 decisions, §7)

| Round | Hypothesis | Gate (summary; the full gates in ACCEPTANCE M8) |
|---|---|---|
| **M8 R1** (next) | any video becomes a clean input with a verdict, and one command makes the whole deliverable — HTML, **PDF**, clips — without a hand | `test_m8.py` 12 / 12; the phone-trait matrix on W from existing clips; a conformant file copied, never re-encoded; Answers 97–98; **a speed profile of the whole job** (the baseline for R2) |
| **R2 speed** | the levers of §8 make a 30-minute match's report ready within minutes on one modern GPU, the tables within the D-PUB guards | measured per stage and per model, on the club PC and on one rented GPU, before / after; the infrastructure is chosen from these numbers (§7) |
| R3 | the report reads and plays well on a phone; overlays drawn by the page | 360–430 px: no sideways scroll, targets ≥ 44 px, inline and full-screen player, first view fast on throttled 4G |
| R4 | accounts and upload from a phone, the source deleted after processing | private accounts, resumable upload, status, the report; only its owner sees it; the source gone after the job (§7) |
| R5 | the court is found without clicks | auto calibration on D-PUB and new clips within QC's points' bound, refusing rather than guessing |
| R6 | one rally in, a rally report out | QC's rally cuts from D-PUB: shots, hitter, overlay, technique as in the match tables |
| AC-8.9 | we are more accurate than PB Vision | the head-to-head on the same games |
| Then | free and premium tiers; premium features | §7 |

## 7. The owner's decisions of 2026-12-04 (DECISIONS D42)

- **Open source, free app.** The whole product is published as open source; revenue later (ads, a premium tier). This
  settles H2: the YOLO models stay, and the published repo is licensed **AGPL-3.0** as Ultralytics requires (the repo
  says MIT today — it must change before publishing). Before the repo goes public QC audits it: no secrets, no frames or
  clips of public videos, no private data in files or history; and the commit author email (the owner's Gmail on 153
  commits) becomes public with the history — the owner chooses to keep it or rewrite it to a no-reply address.
- **Speed first, then the infrastructure.** Club PC or cloud does not matter; the report must come fast for everyone.
  R2 measures the levers of §8; the infrastructure follows from cost per match and minutes to report.
- **Privacy by design (refined the same day, D43).** Each customer has an account; only they see their videos and
  reports. Nothing is kept: after the analysis the customer gets a download window; when they have downloaded (they
  confirm it) or when the window ends, everything of that job is deleted — source, clips, tables, report. To see it again
  they upload and analyse again. QC's notes: (1) on a phone a downloaded multi-file HTML does not open well, so during the
  window the report is viewed online through a private link, and the downloads are the PDF, the rally clips as MP4 files
  (saved to the phone's gallery) and the offline package for a computer; (2) delete on the user's confirmation or at the
  deadline, never on the first download (a phone download can fail half-way); (3) processing even for hours is still
  processing personal data (Law 91/2025/QH15): the upload screen states the purpose and the deletion and the uploader
  confirms the other players agree; a GPU server abroad makes it a transfer abroad. Decree 356/2025 (Art. 41) exempts
  household and micro businesses from some duties, but not when they process sensitive data (biometric data is sensitive)
  or 100,000 people or more — whether the identity tracking's appearance features count as biometric is a lawyer's call.
- **Free basic, paid premium.** Free: upload and the basic report (rallies, score estimate, positions, shot and serve
  statistics, the replay with overlays). Premium: what costs compute or coaching value — technique by pose with
  keyframes, "3 điều cần sửa" with "Xem lỗi", the coach's PDF, trends across matches, share clips, longer keeping of
  clips, later the 3-D replay and the AI coach. A free match then runs the cheaper half of the pipeline (no pose stage).

## 8. Speed — why the leaders are fast, and where our time goes

**Our time (Daytona, 932 s of 60 fps video, 55,869 frames, the owner's laptop):** 12,236 s ≈ 13 × the video. Detection
9,152 s (75 %): the persons model 46 %, the ball / paddle model 43 %, appearance 8 %; then pose 977 s, clips 813 s,
keyframes 727 s, reanalyze 276 s, tables 256 s, share 122 s. The GPU is a laptop GTX 1650 at its 92 °C limit (clock ≈ 740
MHz, FP32 because FP16 is blocklisted on it); the detectors alone reach 15.6 frames/s in memory, 10.9 in the product.

**How the leaders do it (public evidence):** SwingVision analyses 1080p at 60 frames/s on an iPhone by making its models
"as lean as possible" for the Neural Engine (Apple's developer story) — small models, a fixed low input size. PB Vision
states about 30 minutes per game in the cloud. Ball trackers of the TrackNet family run about 150–190 frames/s at
512 × 288 input (TrackNetV4 paper). TensorRT FP16 runs YOLO26 models 2.8–5.9 × faster than PyTorch on the same GPU
(Ultralytics' table, batch 1).

**Our levers, largest first (estimates until R2 measures them):**
1. **A modern GPU with TensorRT FP16** instead of a throttled laptop GTX 1650 in FP32: an order of magnitude or more on
   the 75 % that is detection.
2. **Do less per frame:** players move slowly — the persons model every 4th frame with the tracker in between; dead time
   between rallies at a low rate; one detector pass for persons and ball where the shared model is good enough; the ball
   model at the size the ball needs. Every change measured against the D-PUB guards.
3. **Fan out the detection:** detections are per frame, so a match splits into chunks on several GPUs and joins exactly;
   the minutes to the report stop growing with the match's length. Start on the chunks while the upload is still
   arriving.
4. **Stop re-encoding video:** clips, overlays and keyframes take 1,540 s today. The page can draw the overlays itself
   from the tables over one H.264 source (also more vivid: toggles, trails, slow motion), and clips become time ranges
   of that file; only the share clips and the PDF's frames are rendered.
5. **Decode once** and pass frames to every stage that needs them.

A rough target to test in R2: a 30-minute match's report ready in ≤ 10 minutes after the upload ends, at a GPU cost per
free match of cents (L4 serverless $0.75 / h; RTX 4090 $0.89 / h on pods). The NVIDIA Inception membership may give
cloud credits or GPU discounts that change the sums.

## 9. Going public or staying inside the club — QC's advice (2026-12-04; the owner decides)

**What each path costs in procedures (official sources only; QC is not a lawyer):**

| Path | Procedures |
|---|---|
| **A. Inside the club, as part of the coaching package** | none new: the club already sells coaching; students sign a filming and analysis consent in their enrolment form; the report goes to them as files or a private link with a deadline; no public app, no app store, no e-commerce notice; the code stays private (AGPL obliges nothing while nobody outside uses the software over a network) |
| **B. Publish the code only (open source on GitHub)** | none: publishing code is not a business; the licence must be AGPL-3.0 |
| **C. A public app anyone can sign up to, free + premium** | a business that sells online: the owner's household business (it needs the right business line), tax on the revenue, the e-commerce notice to the Ministry of Industry and Trade for a website that sells (Circular 47/2014, consolidated 09/VBHN-BCT; the new E-commerce Law takes effect 1 July 2026 with decrees still to come), payment and app-store contracts, terms of use, a privacy notice, consent and deletion at scale, AGPL source to every user |

**Advice: A now, built so that C is a switch, not a rebuild.**
1. The product is not proven yet: accuracy on club footage is unmeasured, and speed is about 13 × the video on today's PC. A
   public launch now spends the paperwork and the first impression on an unfinished product.
2. The club gives what a public app cannot: a fixed, well-placed camera (higher accuracy), a coach who explains the report
   (the value is in the coaching), and consented footage that improves the models — the moat of §5.
3. The engineering is the same: the job worker, the speed work, the phone-friendly report and the download-then-delete
   policy serve the club now and the public service later. Only the public front (accounts, payment, store) waits.
4. **The middle step is other clubs, not consumers:** selling the "club kit" (camera spec + the app + a GPU box or a
   rented GPU) to other clubs and coaches is one contract per club, each club handling its own students' consent — how
   the padel and tennis camera vendors sell (`top_tier_2026-11.md`). Go to C when the head-to-head (AC-8.9) is won and
   clubs ask for it.

**What changes in M8:** R4 becomes "the coach's flow at the club": record → one job → the student gets a private link
with a deadline and the downloads → everything deleted. Accounts, payment and the public sign-up wait for path C.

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
- SwingVision, Apple developer story: https://developer.apple.com/news/?id=0pg4dthn
- Ultralytics TensorRT for YOLO26: https://docs.ultralytics.com/integrations/tensorrt
- TrackNetV4: https://arxiv.org/pdf/2409.14543
- Decree 356/2025/NĐ-CP (Art. 4 sensitive data, Art. 41 small businesses), Ministry of Justice: https://vbpl.moj.gov.vn/TW/Lists/vbpq/Attachments/187276/ND.356.2025.doc
- E-commerce Law passed 10 Dec 2025, in force 1 July 2026 (Ministry of Industry and Trade): https://moit.gov.vn/tin-tuc/luat-thuong-mai-dien-tu-chinh-thuc-duoc-quoc-hoi-thong-qua.html
- Consolidated rules on e-commerce websites 09/VBHN-BCT: https://moit.gov.vn/tin-tuc/bo-cong-thuong-ban-hanh-van-ban-hop-nhat-quan-ly-website-thuong-mai-dien-tu.html ; text: https://vbpl.vn/TW/Lists/vbpq/Attachments/186804/09.2026.VBHN-BCT.doc
- RacketVision: https://arxiv.org/html/2511.17045v3 ; PadelTracker100: https://pmc.ncbi.nlm.nih.gov/articles/PMC12926558/
