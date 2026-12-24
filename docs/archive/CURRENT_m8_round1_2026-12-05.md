# CURRENT archive — M8 round 1 (builder log and questions 99–106, verbatim as handed back in `e6cd641`)

Archived by QC on 2026-12-05 with the M8 round-1 verdict (ACCEPTANCE M8 › "M8 round 1", DECISIONS D44); the answers:
ACCEPTANCE M8 › "Answers (Questions 99–106)".

## Builder log
_(M8 round 1 — builder writes here; after-M7 round 5's log and questions 97–98: [`archive/CURRENT_after_m7_round5_2026-12-04.md`](archive/CURRENT_after_m7_round5_2026-12-04.md))_

**M8 round 1 (2026-12-04 / 05), hand-back.** Evidence: [`M8_ROUND1_EVIDENCE.md`](M8_ROUND1_EVIDENCE.md). Commits A0
`1328699`, A `6c22fc2`, C `17d71fb`, B `224bbaf`, then the evidence with `fetch_pub.py --no-analyze`. No engine change.
- **A0:** page 3 prints in the order it shows; the cookie lives 30 days; a refused page answers a Vietnamese 403 page.
- **A `pba ingest`:** H.264 8-bit SDR copied, anything else re-encoded once (rotation, HLG / PQ → SDR, ≤ 1920, constant
  ≤ 60 fps); the seven checks with Vietnamese messages. 294 / 400 lines, 12 / 12 keys.
- **C `pba print`:** Playwright with its own Chromium, else the installed Edge, else Chrome; r1run 19 pages, 0 findings.
- **B `pba job`:** `status.json` atomic at every step and stage, resumable, exit 0 / 2 / 3. job + pdf 297 / 300.
- **(1) Phone matrix** (Daytona's source, 7 variants): each read and normalised; court 8 / 8 as on the source;
  `stable` fails this fixed camera on all but the HLG one (Question 103).
- **(2) M8 set:** 12 downloads, 7.48 GB, 89.9 GB free. 16 ingests: 1 ok, 3 warn, 12 fail, every fail `stable`. The
  picture holds still on 9; the rule fails 6 of them (Question 103).
- **(3a) Auto court:** 59.7 px > 6 → `needs_court`, exit 2; its camera is 255.7 px off QC's points (refused rightly).
- **(3b) With QC's points:** `done` (after the sandbox's EPERM at print and a 5-s resume); 19-page PDF, 0 findings;
  5,941 s, 6.4 × the video. One rally per point .788, end .829 against r1run's .879 / .854 (Question 106, a measure).
- **(4)** The job's PDF and Edge's print of the same report: 19 / 19 pages, identical text.
- **(5) Speed:** analyze is 80 % of the run (persons 49 %, ball / paddle 40 %); the GPU runs at 832 MHz, 92 °C
  (thermal bound); H.264 decodes at 282 frames/s, not a bound.
- **Guards:** D-PUB 21 / 21 tables byte-identical, .878 / .879, 21 / 41; 1.1.1's screen 0 px at 1440 / 390; test_m8
  12 / 12, test_app 13 / 13, test_m7 43 / 43, none skipped; unit 771; ruff clean; acceptance 397 passed, 5 failed
  (test_m4's carried values, identical to round 5's), 8 skipped. CI on `92e43b9` (`ci.yml`, run 47408599974): ruff,
  unit 771, QC acceptance 68 passed, none skipped.
- **Questions 99–106.** Not verified: a phone's own HEVC / HLG file (the matrix's are made from Daytona).

## Questions 99–106 (verbatim)
99. **The nominal rate (SPEC v2.27 "1 / the median interval").** Read as the standard rate nearest 1 / the mean of the
   intervals within 5 % of the median or 1.5 ticks of the stream's time base (`ingest.NEAR_MEDIAN`). Why: a
   millisecond time base (Matroska, some phones) stores 29.97 fps as 33 / 34 ms, whose median reads 30 (the copy would
   be labelled 30 and the fps check would see 30); a 4K 119.88 at 8 / 9 ms reads 125 → 120. A wider window (my first
   draft, a quarter of the median) took a second rate in: 55 % at 24 + 45 % at 30 fps read 25 (diff-reviewer). The 5 %
   / 1.5-tick window gives 29.97, 119.88, 24 and 30 on those mixes (tests/unit/test_ingest.py). The fps bands read
   `round(fps)`, so 29.97 is a 30 (ok) and 23.976 a 24 (warn). (a) accept both readings, (b) the literal median.
100. **A rate that switches, and interlaced video, pass as constant.** SPEC v2.27's variable test (> 1 % of intervals off
   1 / nominal by > 25 %) cannot see a phone going 30 → 24 fps (intervals 25 % apart, 41.7 vs 33.3 ms: at the edge) or
   30 → 25 (20 %): such an H.264 file is copied as constant-rate and the run's frame times are off in the other part.
   Interlaced 1080i H.264 is "conformant" too and is copied. Neither is in D-PUB or the M8 footage (evidence 2). (a)
   leave it (rare on phones), (b) test the intervals' spread against the two nearest standard rates, (c) also re-encode
   `field_order` != progressive (deinterlace).
101. **What the one `stages.py` edit costs.** `ingest.py` must sit at the package root (SPEC, API_CONTRACT), and
   `code_digest` hashes every root `.py`; I listed `ingest.py`, `job.py`, `report/printpdf.py` as `AROUND` (outside every
   digest, Answer 90) and `ingest` in `AFTER` (its settings move no stage). The edit moves the tables' digest once:
   every existing run folder (D-PUB, the owner's library) re-makes tables and everything after them on its next
   `pba run` (detections kept). The D-PUB guard under `pba reanalyze` is unaffected (21 / 21). ACCEPTANCE says "no
   engine or `pba run` change": the run's stages and outputs are unchanged, only this bookkeeping. (a) accept,
   (b) another layout you prefer.
102. **The `ingest:` keys.** SPEC v2.27 calls the 12 keys "limits"; 7 are the checks' limits (duration_s, short_side_px,
   fps, min_bits_per_pixel, light, court_found, stable_pct) and 5 the output's and the sampling's settings
   (court_frames, long_side_px, max_fps, crf, audio_kbps). The SPEC names `calib.kp_conf`, which does not exist: the
   court check uses `court.kp_conf` and `court.min_kps` (the run's own). (a) accept, (b) move the five to constants.
103. **`stable` rejects Daytona, a fixed camera (blocks evidence 3 as specified).** SPEC v2.27: the largest median
   shift of the keypoints common to a found frame and the first, fail > 3 % of the diagonal. On Daytona's full source
   it reads **4.97 %** (the untouched 60-s segment 250–310 s: **5.2 %**), so `pba job` ends `failed / input_rejected`
   ("Camera rung hoặc bị xê dịch") before the court step, with or without `court_points`. The camera does not move: the
   8 grey frames' phase correlation against the first is ≤ 3.9 px (0.18 %); the court model's keypoints do — kitchen-
   left near / far and net-left spread 330–425 px across the 8 samples (the left side is far and partly hidden from
   the near-right corner), sample-to-median shifts 0.5–2.7 %. `runs/m8r1/diag_stable*.py`. I kept the rule as written
   and ran evidence (3) with the job's own setting `{"ingest": {"stable_pct": [1.0, 6.0]}}` in `job.json` (the ingest
   only: `ingest` is in AFTER, the run's stages and digests are the defaults'). (a) keep the rule (Daytona-like videos
   need the override), (b) measure the picture, not the model: the largest phase-correlation shift of the samples'
   grey frames against the first, % of the diagonal (same bands), (c) the keypoints' shift against their median over
   the samples, keypoints seen in ≥ half of them. **Evidence (2) adds 15 videos** (`runs/m8r1/diag_shift.py`): on the
   9 whose picture holds still (phase-correlation shift ≤ 0.20 %) the rule fails 6 (3.35–17.33 %: the three D-PUB
   clips, atp-orem-40, bt-outdoor-rec, craig-roundrobin) and warns 2; where the picture moved or the view changed at a
   sample with a court (1.2–9.1 %) it fails all 6. A picture rule must skip the samples without a court:
   ne-eleveno-women's view changes (39.8 %) at the one sample the court model does not find, ≤ 2.08 % at the other 7.
104. **The PDF rides on the installed Edge, which updates itself.** `pba print` / `pba job` use Playwright's own
   Chromium when installed, else the installed Microsoft Edge (`channel="msedge"`), else Chrome; the club's PC
   downloads no browser. Playwright is pinned (1.58.0); Edge updates itself about every four weeks (here 158.0.4370.45).
   Playwright speaks to Edge through the DevTools protocol, which has stayed compatible across versions so far, but
   a future Edge could break the print until Playwright is bumped. The failure is said in Vietnamese and the job
   resumes at `printing`, nothing else is lost. (a) keep it (CI prints with Playwright's Chromium on every PR, a
   release bumps Playwright), (b) `install.ps1` also downloads Playwright's Chromium (~150 MB) so the print never
   depends on Edge.
105. **`court_points` are solved before the run (my reading of "court_points → DIR/points.json").** SPEC v2.27 writes
   the points and goes on to `pba run --points`, whose solve refuses a mean error > 6 px; the job would then fail
   `run_failed` at that step and fail again at every resume with the same clicks. `pba job` instead solves them first
   (`calib.review.camera_for_replay`, the solve `pba run --points` does) and a refusal gives `needs_court` with
   `court_frame.jpg` and the reason ("Các điểm sân đã gửi không khớp với sân trên video"), so the app asks for the
   clicks again. (a) accept, (b) the literal reading (run_failed).
106. **The job's Daytona falls below round 8's gate (evidence 3b, a measure, not a gate).** `pba job` with QC's points,
   against `runs/r1run` (the same points, AV1 source):

   | | `r1run` | job |
   |---|---|---|
   | one rally per point | .879 | **.788** |
   | end matched | .854 | **.829** |
   | events | 570 | 550 |
   | rallies | 52 | 52 |

   Three things differ at once, so the cause is not known:
   - **The video:** SPEC v2.27 re-encodes everything that is not H.264, here `veryfast` CRF 18, 272 s.
   - **The court model:** `r1run` ran it on 42 samples beside its locked camera. `pba run` with manual calibration now
     skips it.
   - **The code:** `r1run` is after-M7 round 1's run.

   I did not diagnose it, because this round allows no engine work. The options:
   - (a) Leave it for R2: a run of the AV1 source at this code, court model off, separates the video from the rest.
   - (b) Copy sources that the run decodes (AV1, HEVC 8-bit SDR) instead of re-encoding them. Software AV1 decoding
     runs at 59.8 frames/s here, after-M7 round 1.
   - (c) Re-encode at a lower CRF or a slower preset. That costs time on the club's PC.
