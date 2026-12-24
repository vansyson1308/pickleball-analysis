# M8 round 1 — evidence (builder, 2026-12-04)

Hypothesis (one): **a phone's video goes in and the whole deliverable comes out with no hand** when the court is given
or found (DECISIONS D41–D43, SPEC v2.27). Four parts, one commit each: **A0** (`1328699`) Answers 97–98; **A**
(`6c22fc2`) `pba ingest`; **C** (`17d71fb`) `pba print`; **B** (`224bbaf`) `pba job`. No engine change: `pba run` and every
stage are unchanged; `ingest.py`, `job.py` and `report/printpdf.py` sit outside every digest (`stages.AROUND`).

Machine W: i5-11400H 6 cores / 12 threads, GTX 1650 4 GB (driver 610.62), Windows 10 Pro 19045, Python 3.10 (`.venv`),
ffmpeg 7.1 (gyan.dev full build), Microsoft Edge 158.0.4370.45, Playwright 1.58.0 (its own Chromium not installed here: every PDF below
was printed by the installed Edge). Every video, variant, frame and report of the public videos stays on the owner's
disk (`own\m8r1\`, `own\pub\`); nothing of them is committed.

## A0 — Answers 97 and 98

- **Page 3** (`report.css`, print only): each part's `order` equals its grid row (1–6), so the PDF's text, copy and
  search read the fixes, their hint, "Điều đang làm tốt", then the method, as the page looks. The rows are unchanged.
- **Cookie** `pba_t_<port>`: `Max-Age=2592000` (30 days; the token itself changes at every start).
- **403**: a page or file refused for its token answers a short Vietnamese HTML page (SPEC's sentence, no token, no
  `Set-Cookie`, `no-store`); the API's 403 stays JSON.
- Tests: unit `test_report`, `test_app_server` 57 passed; QC `test_app` 13 / 13 (was 12 / 13), `test_m8`
  `page3_reading_order` passes.

## A — `pba ingest SRC --out DIR`

`pickleball_analysis/ingest.py` (294 / 400 lines, `ingest:` 12 / 12 keys). A conformant file (H.264, yuv420p,
8-bit SDR, no rotation, constant rate, long side ≤ 1920, rate ≤ 60) is copied: the same video packets, `+faststart`.
Anything else is re-encoded once: the rotation applied, PQ / HLG tone-mapped to BT.709 SDR (`zscale`), long side 1920,
constant rate at the nominal rate (divided to ≤ 60), yuv420p, tagged BT.709. `ingest.json` holds the seven checks in
order (duration, resolution, fps, bitrate, light, court, stable) with Vietnamese messages; exit 3 on a failed verdict.
The readings QC should confirm are Questions 99, 100 and 102 (the nominal rate, switching rates, the keys).

## C — `pba print DIR`

`pickleball_analysis/report/printpdf.py`: `report.html` printed as QC's print test does (print media, the CSS page
size, backgrounds) through Playwright — its own Chromium when installed, else the installed Microsoft Edge (every
Windows 10 / 11), else Chrome; the club's PC downloads no browser. Written through a per-process `.part` file; a
failed print says why in Vietnamese and keeps the earlier PDF. Playwright 1.58 is a dependency (`requirements.lock`);
CI's acceptance step runs `test_m8.py` too. Measured on `runs/r1run` with Playwright's browsers hidden: "printing with
msedge", 19 pages, `check_print_like_prototype` 0 findings.

## B — `pba job DIR`

`pickleball_analysis/job.py` (238 lines; job + pdf 297 / 300). `DIR/job.json` → the ingest (`source.mp4`,
`ingest.json`) → the court: `court_points` as `points.json` when they solve within `calib.manual_max_mean_px` (6 px;
the same solve `pba run --points` does, so bad clicks give `needs_court`, never a run that fails at every resume);
else the court model on the ingest's samples and the M1 solver, kept as `calib.json` within the same 6 px; else
`needs_court` with `court_frame.jpg` (the sample with the most keypoints seen) and the reason in its message →
`pba run` into `DIR/run` through `runner(argv)` (a child process by default, its console in `DIR/run.log`) →
`run/report.pdf` (C's `print_report`) → `outputs.json`. `status.json` is replaced atomically at every step and, while
the run works, at every stage it finishes (its `run_progress.json`); progress never goes back. A done job does nothing
more; a failed one starts again at its failed step (the ingest and the court kept, the run's own cache does the rest).
One `pba job` per folder (`DIR/job.lock`: pid and start time; a second call returns the working job's status as it is,
exit 3), and a `pba run` a killed job left working is never started twice (`run_progress.json`'s pid). A run that
exits 1 counts as done only with a `run_summary.json` this call wrote, `status: done`, `qc_passed: false` and a
`report.html` (the report is made; the QC flag is the report's to show). Exit 0 done, 2 `needs_court`, 3 failed.
`job.json`'s `config` (a dict) becomes `DIR/config.yaml` (YAML, so 5e-05 stays a float), read by the ingest and by
`pba run --config`; `names` becomes `run/names.json`. `pba run` itself is unchanged. Unit `test_job` 11 tests (the
auto court, `needs_court` then resumed with points, run / print / internal failures and their resume, a stale summary,
a status line that cannot be written, a second job, Ctrl+C, a job folder with Vietnamese letters).

## Evidence

### (1) The phone matrix from Daytona's source

Made by `runs/m8r1/variants.py` from `own\pub\pirates-daytona\source.mp4` (AV1 1920×1080 59.94, 932 s) into
`own\m8r1\variants\` (private, deleted after the round). The 60-s variants are the segment 250–310 s (rallies 13–14, no
overlay or insert): **base60** the untouched AV1 packets (stream copy); **hdr** HEVC Main 10 HLG BT.2020 (SDR → HLG by
`zscale`, npl 100); **rot** the picture stored turned (`transpose=2`) with a −90° rotation tag, as a phone held upright
stores it; **vfr** one frame in five dropped, timestamps passed through; **uhd60** 3840×2160 59.94; **fps25** 25 fps;
**rally12** a 12-s cut of rally 23 (429.2–441.2 s), H.264 59.94. Each through `pba ingest` (`runs/m8r1/ev_ingest.py`):

| video | source | out | duration | resolution | fps | bitrate | light | court | stable | verdict | s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Daytona full | av1 1920×1080 59.94 fps 932.1 s 226.8 MB | re-encoded 1920×1080 59.94, 55,869 fr | ok 932.1 | ok 1080 | ok 59.94 | **warn** 0.0146 | ok 99.2 | ok 8 | **FAIL** 4.97 | fail | 615.9 |
| base60 | av1 1920×1080 59.94 fps 60.0 s 15.8 MB | re-encoded 1920×1080 59.94, 3,597 fr | ok 60.0 | ok 1080 | ok 59.94 | **warn** 0.0145 | ok 98.2 | ok 8 | **FAIL** 5.2 | fail | 53.8 |
| hdr | hevc 10-bit HLG 1920×1080 59.94 fps 60.0 s 8.2 MB | re-encoded 1920×1080 59.94 SDR, 3,597 fr | ok 60.0 | ok 1080 | ok 59.94 | **warn** 0.0076 | ok 63.9 | ok 8 | **warn** 2.64 | warn | 102.8 |
| rot | h264 stored 1080×1920 + −90° tag (shown 1920×1080) 59.94 fps 60.0 s 34.1 MB | re-encoded 1920×1080 59.94, 3,597 fr | ok 60.0 | ok 1080 | ok 59.94 | ok 0.0354 | ok 98.1 | ok 8 | **FAIL** 4.69 | fail | 56.4 |
| vfr | h264 1920×1080 VFR (1 in 5 dropped) 60.0 s 32.3 MB | re-encoded 1920×1080 59.94 constant, 3,597 fr | ok 60.0 | ok 1080 | ok 59.94 | ok 0.0335 | ok 98.3 | ok 8 | **FAIL** 4.26 | fail | 54.4 |
| uhd60 | h264 3840×2160 59.94 fps 60.0 s 65.9 MB | re-encoded 1920×1080 59.94, 3,597 fr | ok 60.0 | ok 2160 | ok 59.94 | **warn** 0.0174 | ok 98.1 | ok 8 | **FAIL** 4.36 | fail | 78.5 |
| fps25 | h264 1920×1080 25 fps 60.0 s 29.9 MB | copied, 1,501 fr | ok 60.0 | ok 1080 | **warn** 25.0 | ok 0.0741 | ok 98.2 | ok 8 | **FAIL** 5.12 | fail | 19.9 |
| rally12 | h264 1920×1080 59.94 fps 12.0 s 7.3 MB | copied, 720 fr | ok 12.0 | ok 1080 | ok 59.94 | ok 0.0382 | ok 98.8 | ok 8 | **FAIL** 4.1 | fail | 17.2 |

(The "Daytona full" row is the first `pba job` on the full source, below; `s` is `ingest.json`'s seconds.)

- **Every variant is read right and normalised:** the HLG is tone-mapped to SDR, the turned picture stands upright at
  1920×1080, the VFR comes out constant at 59.94 (3,597 frames, the dropped ones repeated), the 4K is scaled to 1080 and
  only the two conformant H.264 files (25 fps, the 12-s cut) are copied. **The court check matches the untouched source
  on every variant:** 8 of 8 samples found, as on base60 and the full source.
- Messages (Vietnamese, as `ingest.json` holds them): fps25 "Video 25 hình/giây: cần ít nhất 24, nên quay 30 hoặc 60
  hình/giây để bắt kịp bóng."; bitrate "Video bị nén mạnh (0.0145 bit mỗi điểm ảnh): hình sẽ nhòe khi bóng bay nhanh.
  Hãy gửi tệp gốc từ máy quay, không gửi bản đã nén qua mạng xã hội."; stable "Camera rung hoặc bị xê dịch (5.2% đường
  chéo hình): hãy đặt camera trên giá cố định, không cầm tay, tắt chống rung."
- **`stable` fails Daytona, a fixed camera, on every variant but the HLG one (Question 103):** the court model's
  keypoints wander on the far, half-hidden left side (330–425 px across the 8 samples) while the picture itself shifts
  ≤ 3.9 px (0.18 % of the diagonal, phase correlation of the grey frames against the first). The HLG variant reads
  2.64 % on the same 60 s; its picture differs by the tone map (darker, below); why is not diagnosed.
- **Light 63.9 on hdr** is the synthetic HLG's: SDR → HLG at npl 100 then HLG → SDR is not the identity (the tone map
  darkens it by about a third). Not verified on a phone's own HLG file; the M8 footage's one HDR video, a real HLG
  master (atp-orem-40, evidence 2), reads 152.3.
- **Bitrate warn** on base60 / hdr / uhd60 / the full source: YouTube's AV1 at 0.015 bit per pixel and my low-rate
  HEVC / 4K derivatives of it (the limit, 0.03, is SPEC's).

### (2) The M8 footage set, D-PUB and `data/test.mp4` through `pba ingest`

**Downloads.** `scripts/fetch_pub.py --no-analyze` (new: the download step only, never `pba analyze`; unit
`test_no_analyze_downloads_only`) fetched the 12 videos of `qc/fixtures/pub/m8_manifest.json` at 1080p into
`own\pub\<id>\source.mp4`. The first two runs failed on this builder session's network sandbox (one left
ts-vn-national truncated); the third needed three passes (a DNS failure for www.youtube.com in the second) and ended
with all 12 present at 1080p, exit 0. Together **7.48 GB; 89.9 GB free on C:** afterwards (2026-12-04 21:35).

| id | MB | id | MB |
|---|---|---|---|
| ts-vn-semifinal | 2,023.5 | atp-orem-mixed | 331.7 |
| ts-vn-final | 634.7 | atp-orem-40 | 336.8 |
| ts-vn-national | 1,149.0 | bt-outdoor-rec | 1,572.6 |
| craig-vn-exhibition | 452.8 | jarry-singles-fence | 74.4 |
| craig-roundrobin | 204.1 | jarry-doubles-rec | 65.5 |
| ne-eleveno-women | 344.5 | pb4you-singles | 291.1 |

**`pba ingest`** on each of the 12, the three D-PUB sources and `data/test.mp4`, one after another on the idle machine
(`runs/m8r1/ev_ingest.py`, 4,077 s of wall time in all). Each output `source.mp4` was deleted as soon as its record was
written (the owner's disk: 88.7 → 87.9 GB free over the 16). `s` is `ingest.json`'s seconds:

| video | source | out | duration | resolution | fps | bitrate | light | court | stable | verdict | s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ts-vn-semifinal | vp9 1920×1080 30 fps 3233.0 s 2023.5 MB | re-encoded 1920×1080 30 fps, 96988 fr | ok 3233.0 | ok 1080 | ok 30.0 | ok 0.0783 | ok 125.3 | ok 8 | ok 0.12 | ok | 600.5 |
| ts-vn-final | av1 1920×1080 60 fps 1997.6 s 634.7 MB | re-encoded 1920×1080 60 fps, 119852 fr | ok 1997.6 | ok 1080 | ok 60.0 | **warn** 0.0193 | ok 143.2 | ok 8 | **FAIL** 4.39 | fail | 574.6 |
| ts-vn-national | h264 1920×1080 30 fps 4077.8 s 1149.0 MB | copied 1920×1080 30 fps, 122330 fr | ok 4077.8 | ok 1080 | ok 30.0 | ok 0.0341 | ok 90.3 | ok 8 | **FAIL** 11.32 | fail | 12.6 |
| craig-vn-exhibition | h264 1920×1080 60 fps 605.8 s 452.8 MB | copied 1920×1080 60 fps, 36346 fr | ok 605.8 | ok 1080 | ok 60.0 | ok 0.0469 | ok 109.7 | ok 7 | **FAIL** 57.27 | fail | 11.3 |
| craig-roundrobin | h264 1920×1080 60 fps 492.2 s 204.1 MB | copied 1920×1080 60 fps, 29532 fr | ok 492.2 | ok 1080 | ok 60.0 | **warn** 0.0255 | ok 131.3 | ok 8 | **FAIL** 3.35 | fail | 10.0 |
| ne-eleveno-women | h264 1920×1080 60 fps 910.8 s 344.5 MB | copied 1920×1080 60 fps, 54647 fr | ok 910.8 | ok 1080 | ok 60.0 | **warn** 0.0232 | ok 119.0 | ok 7 | **warn** 1.27 | warn | 9.7 |
| atp-orem-mixed | vp9 1920×1080 30 fps 1295.7 s 331.7 MB | re-encoded 1920×1080 30 fps, 38869 fr | ok 1295.7 | ok 1080 | ok 30.0 | ok 0.0307 | ok 123.1 | ok 8 | **warn** 1.86 | warn | 207.4 |
| atp-orem-40 | vp9 1920×1080 59.94 fps 384.7 s 336.8 MB HDR | re-encoded 1920×1080 59.94 fps, 23058 fr | ok 384.7 | ok 1080 | ok 59.94 | ok 0.0552 | ok 152.3 | ok 8 | **FAIL** 17.33 | fail | 333.0 |
| bt-outdoor-rec | vp9 1920×1080 59.94 fps 5068.6 s 1572.6 MB | re-encoded 1920×1080 59.94 fps, 303810 fr | ok 5068.6 | ok 1080 | ok 59.94 | **warn** 0.0188 | ok 80.0 | ok 8 | **FAIL** 6.39 | fail | 1316.4 |
| jarry-singles-fence | av1 1920×1080 24 fps 446.9 s 74.4 MB | re-encoded 1920×1080 24 fps, 10725 fr | ok 446.9 | ok 1080 | **warn** 24.0 | **warn** 0.0241 | ok 129.2 | ok 6 | **FAIL** 35.17 | fail | 122.8 |
| jarry-doubles-rec | av1 1920×1080 24 fps 674.3 s 65.5 MB | re-encoded 1920×1080 24 fps, 16181 fr | ok 674.3 | ok 1080 | **warn** 24.0 | **warn** 0.0129 | ok 124.0 | ok 8 | **warn** 2.03 | warn | 125.4 |
| pb4you-singles | h264 1920×1080 29.97 fps 1111.7 s 291.1 MB | copied 1920×1080 29.97 fps, 33315 fr | ok 1111.7 | ok 1080 | ok 29.97 | ok 0.0315 | ok 95.9 | ok 8 | **FAIL** 11.88 | fail | 9.9 |
| pirates-orlando-men | av1 1920×1080 59.94 fps 974.2 s 172.8 MB | re-encoded 1920×1080 59.94 fps, 58390 fr | ok 974.2 | ok 1080 | ok 59.94 | **warn** 0.0103 | ok 73.3 | ok 8 | **FAIL** 6.79 | fail | 282.4 |
| pirates-daytona | av1 1920×1080 59.94 fps 932.1 s 226.8 MB | re-encoded 1920×1080 59.94 fps, 55869 fr | ok 932.1 | ok 1080 | ok 59.94 | **warn** 0.0146 | ok 99.2 | ok 8 | **FAIL** 4.97 | fail | 257.3 |
| pirates-women | av1 1920×1080 29.97 fps 908.0 s 225.0 MB | re-encoded 1920×1080 29.97 fps, 27211 fr | ok 908.0 | ok 1080 | ok 29.97 | **warn** 0.0297 | ok 111.1 | ok 8 | **FAIL** 4.98 | fail | 179.3 |
| data-test | h264 640×360 29.97 fps 298.9 s 12.6 MB | copied 640×360 29.97 fps, 8955 fr | ok 298.9 | **warn** 360 | ok 29.97 | **warn** 0.0292 | ok 91.0 | ok 8 | **FAIL** 19.81 | fail | 7.1 |

- **Verdicts: 1 ok, 3 warn, 12 fail, and every fail is `stable` alone.** No other check fails on any of the 16. The
  one ok is ts-vn-semifinal, QC's "closest to a club camera".
- **Copied or re-encoded, as specified.** The six H.264 8-bit SDR files are copied in 7–13 s whatever their length
  (ts-vn-national's 68 min in 12.6 s). The ten AV1 / VP9 files are re-encoded at 3.4–3.9 times real time at 60 fps (the
  HLG one aside) and 3.6–6.2 times at 24 / 30 fps; bt-outdoor-rec's 84.5 min took 21.9 min.
- **Output size.** The CRF 18 outputs are 0.55–3.85 times their source: jarry-singles-fence 74.4 → 286.3 MB, the D-PUB
  clips 2.3–2.7 times, bt-outdoor-rec 2,081 MB (the largest), ts-vn-semifinal 0.96 times, atp-orem-40 0.55 times.
- **The one HDR video,** atp-orem-40, is YouTube's HLG master (VP9 profile 2, 10-bit, BT.2020, `arib-std-b67`): read
  `hdr: true`, tone-mapped to BT.709 SDR, light 152.3 (ok). Its re-encode is the slowest per second of video, 333 s
  for 385 s (1.2 times real time; the `zscale` tone map).
- **The other checks.** `fps` warns on the two 24-fps Jarry videos and `resolution` on `data/test.mp4` (640×360).
  `bitrate` warns on 10 of 16 (0.0103–0.0297 bit per pixel: YouTube's compression; the limit, 0.03, is SPEC's).
  `light` reads 73.3–152.3, all ok. `court` finds 8 of 8 samples on 13 videos, 7 on ne-eleveno-women and
  craig-vn-exhibition and 6 on jarry-singles-fence (through the fence): all ok.
- **The messages,** as `ingest.json` holds them (an ok check has none; each message carries the video's own value,
  the table's): `resolution` on `data/test.mp4` "Video 640×360: nên quay 1080p (Full HD) để thấy rõ bóng."; `fps` on
  both Jarry videos "Video 24 hình/giây: cần ít nhất 24, nên quay 30 hoặc 60 hình/giây để bắt kịp bóng."; `bitrate`
  on 10 videos, e.g. ts-vn-final's "Video bị nén mạnh (0.0193 bit mỗi điểm ảnh): hình sẽ nhòe khi bóng bay nhanh. Hãy
  gửi tệp gốc từ máy quay, không gửi bản đã nén qua mạng xã hội."; `stable` on 15 videos, e.g. ts-vn-final's "Camera
  rung hoặc bị xê dịch (4.39% đường chéo hình): hãy đặt camera trên giá cố định, không cầm tay, tắt chống rung." A
  `stable` warn shows the same text as a fail (ne-eleveno-women at 1.27 %, atp-orem-mixed, jarry-doubles-rec), so the
  customer reads the same advice whether or not the job goes on.
- **No VFR, rotation or interlace in this set:** `vfr` false and rotation 0 on all 16; the H.264 files are
  `progressive`, the AV1 / VP9 ones carry no field order (`runs/m8r1/ev2_ffprobe.log`). The matrix (1) stays the
  only test of those (Question 100).
- **`stable` against the picture itself** (`runs/m8r1/diag_shift.py`, output `runs/m8r1/ev2_shift.log`; the court per
  sample `ev2_court_per_sample.log`): the ingest's 8 sample times, each decoded from the source by ffmpeg (grey,
  960×540, in memory only) and phase-correlated against the first. The shift is % of the diagonal; the correlation
  response is near 0 for a different view, higher for the same view. Beside each, the ingest's keypoint `stable`:

  | Picture | Video: largest picture shift (keypoint `stable`) |
  |---|---|
  | still, ≤ 0.20 % at every sample | ts-vn-semifinal 0.04 (ok 0.12) · atp-orem-mixed 0.01 (warn 1.86) · jarry-doubles-rec 0.03 (warn 2.03) · craig-roundrobin 0.07 (**fail** 3.35) · atp-orem-40 0.08 (**fail** 17.33) · bt-outdoor-rec 0.16 (**fail** 6.39) · pirates-women 0.16 (**fail** 4.98) · pirates-orlando-men 0.19 (**fail** 6.79) · pirates-daytona 0.20 (**fail** 4.97; 0.18 % on its output, Question 103) |
  | moved, the same view (response ≥ 0.19) | ts-vn-national 1.23 (fail 11.32) · pb4you-singles 1.97, 1.1–2.0 from the second sample on (fail 11.88) · jarry-singles-fence 6.20, 2.5–6.2 at every sample (fail 35.17) |
  | a different view (response ≤ 0.03 at the changed samples) | ts-vn-final 8.24, 2.4–8.2 from the fourth sample on (fail 4.39) · craig-vn-exhibition 9.05, 1.9–9.1 at every sample (fail 57.27) · `data/test.mp4` 7.24 at one sample, ≤ 0.02 at the other 6 (fail 19.81) |
  | a different view at the one sample without a court | ne-eleveno-women 39.80 there (response 0.00), 2.08 at most over the other 7 (warn 1.27) |

  **On the 9 videos whose picture holds still, the keypoint rule fails 6 and warns 2:** a club filming from a tripod
  would be told to fix its camera. Where the picture moved or the view changed at a sample with a court, it fails all
  6 (ts-vn-national and pb4you-singles one band above the picture's warn). The court model finds no court at
  ne-eleveno-women's changed sample, so the keypoint rule skips it; a picture rule (Question 103 (b)) would have to
  skip it too. Added to Question 103.

### (3a) `pba job` on Daytona's full source, without `court_points`

`job.json` {video, mode auto, config {"ingest": {"stable_pct": [1.0, 6.0]}}} (Question 103; the first job without it
ended `failed / input_rejected` at `stable` 4.97 % after a 616-s ingest, as specified). The second: `ingesting` at
1.4 s → `calibrating` at 492.8 s → **`needs_court` at 498.8 s**, exit 2, `court_frame.jpg` written, message "Chưa tự tìm
được sân: hãy bấm các điểm của sân trên khung hình court_frame.jpg. (Tự tìm sân: sai số trung bình 59.7 px > 6 px.)".
**The automatic court does not pass 6 px on Daytona:** the court model found keypoints in 8 samples (the solver used
7: label modes none 7, both 1), mean reprojection error **59.66 px**, samples 14.4 s, solve 0.3 s. Its camera against
QC's eight points (`qc/fixtures/pub/pirates-daytona_points.json`), projected: mean **255.7 px**, max 541.2 px (outer_br;
nvz_left_bottom 500.0, center_bottom 422.8, center_bottom_nvz 179.1, outer_bl 165.6, nvz_right_bottom 146.0,
post_top_right 52.9, outer_tr 38.1), focal 14,147 px — a wrong solve, rightly refused. A second `pba job` on the same
folder exits 2 again at once without ingesting again.

### (3b) `pba job` on Daytona's full source, with QC's points

`job.json` {video, `court_points` = `qc/fixtures/pub/pirates-daytona_points.json`, the same `config`}, on the idle
machine, watched by `runs/m8r1/watch_status.py` (`status.json` every 0.5 s, `nvidia-smi` every 10 s) and read back by
`runs/m8r1/job_report.py`. The points solve at 3.42 px mean (max 14.4 px at `nvz_right_bottom`, a warning in `run.log`),
so the job goes from the ingest straight to the run, with no `calibrating` state.

- **The states, in order** (seconds from the start, progress): `ingesting` 1.2 s (.02) → `running` 273.7 s (.15; the
  stages as `status.json` named them: analyze 275.7, pose 4,784.9, reanalyze 4,954.9, keyframes 5,169.4, clips 5,218.6,
  reel 5,785.3, report 5,802.1, qc 5,804.2, share 5,815.2 s; progress .15 → .825) → `printing` 5,935.0 s (.92) →
  **`failed` 5,935.5 s, exit 3**, `print_failed`, "Không in được báo cáo PDF: Không mở được trình duyệt để in PDF
  (chromium / msedge / chrome: … EPERM: operation not permitted, mkdtemp
  '%TEMP%\playwright-artifacts-XXXXXX'). Kiểm tra Microsoft Edge (có sẵn trên Windows 10 / 11)
  và chỗ trống trên ổ đĩa, rồi in lại." That is this builder session's sandbox, not the product. Child processes
  started here cannot write the user's temp folder, which is also why QC's Playwright tests need `TEMP` set here (see
  Guards). **The same `pba job DIR` again**, with `TEMP` on a writable folder, resumed at its failed step: "printing
  with msedge", **`done`** ("Xong: báo cáo đã sẵn sàng.", progress 1.0), exit 0, **5.0 s** wall, with nothing ingested
  or run again. The watcher stopped at the `failed` it found on start, so it did not log that call's own `printing`.
- **Seconds per step:**

  | Step | Seconds |
  |---|---|
  | ingest (AV1 → H.264 `veryfast` CRF 18, 513.8 MB) | 272.5 |
  | run | 5,661.3 |
  | print (failed at once) | 0.5 |
  | the resumed print call | 5.0 |
  | **job** | **≈ 5,941** |

  The job took 6.4 times the 932-s video. The earlier jobs' ingests, 615.9 and 491.3 s, ran beside other work.
- **Seconds per stage** (`run_summary.json`, total 5,657.9 s):

  | Stage | Seconds |
  |---|---|
  | analyze | 4,508.3 |
  | pose | 170.1 |
  | reanalyze | 215.1 |
  | keyframes | 48.8 |
  | clips | 566.6 |
  | reel | 17.4 |
  | report | 1.7 |
  | qc | 11.5 |
  | share | 118.4 |

  `run_summary.json` reads `status: done`, `qc_passed: true`.
- **`outputs.json`:** `report_html` `run/report.html`, `report_pdf` `run/report.pdf`, `film` `run/xem_ca_tran.mp4`,
  `clips` `run/clips/index.json`, and `share` 5 files (`7`, `30`, `43`, `38`, `42` `_9x16.mp4`). **`report.pdf`: 19
  pages, `check_print_like_prototype` 0 findings** (`runs/r5trial/check_print.py`).
- **Against `runs/r1run`.** Both runs use QC's same points and camera (focal 1,550.8 px, 3.42 px). They differ in
  three ways:
  - **The video:** `r1run` read the AV1 source, the job read its H.264 CRF 18 re-encode.
  - **The court model:** `r1run` ran it on 42 samples beside its locked manual camera. The job's run did not run it:
    `pba run`'s own rule, "manual calibration: court model disabled, camera assumed static".
  - **The code:** `r1run` is after-M7 round 1's run, and its summary has no version field.

  So this is a measure of the three together, not of the re-encode alone:

  | Daytona | `r1run` (AV1) | job (H.264 CRF 18) |
  |---|---|---|
  | events (hit / bounce / rally_end) | 570 (301 / 218 / 51) | 550 (295 / 205 / 50) |
  | rallies | 52 | 52 |
  | `pub_score` end matched | **.854** (35) | **.829** (34) |
  | one rally per point | **.879** (29; none 1, two or more 3) | **.788** (26; none 3, two or more 4) |
  | dead after, per change | .07 | .02 |
  | winner per point | 25 / 41 (.610) | 27 / 41 (.659) |
  | overlay's server serves the first rally | 15 / 22 | 17 / 22 |
  | round 8 gate (≥ .85, ≥ .8, ≤ .1) | PASS | **FAIL** |
  | `pub_rallies`: serve from behind / lands beyond the NVZ | .689 / .644 | .733 / .667 |
  | events outside every rally; duration p50 / p90 / max | 0; 6.4 / 12.6 / 21.0 s | 0; 5.9 / 12.6 / 21.2 s |
  | analyze's `processed_fps` | 6.27 (other work beside it) | 13.47 (idle) |

  The job ends 3 points short on "one rally per point" and loses one end. Which of the two differences costs that is not
  diagnosed this round (no engine work). The trade-off, re-encode or keep AV1, is Question 106.

### (4) The job's PDF beside the browser's print of the same `report.html`

`runs/m8r1/pdf_vs_browser.py`: Edge 158.0.4370.45 printed `job_pts\run\report.html` as QC's print test does, in 1.9 s
(1.85 MB, deleted afterwards). Both PDFs have **19 pages**, every page 960 × 540 pt, and **19 of 19 pages have
identical text** (30,007 characters each; the whole text identical).

### (5) The speed baseline for R2 (D42)

**GPU:** NVIDIA GeForce GTX 1650 with Max-Q Design, driver 610.62, SM clock at most 1,740 MHz, 4 GB. The detectors
run in fp32: fp16 is blocklisted for this GPU by the config.

**The job (3b), end to end:** 5,941 s for 932.1 s of 1080p 59.94 video, 6.4 times its length.

| Part | Seconds | Share |
|---|---|---|
| ingest | 272.5 | 4.6 % of the job |
| run | 5,661.3 | 95.3 % of the job |
| print | 5.0 | — |
| in the run: analyze | 4,508.3 | 79.7 % of the run |
| clips | 566.6 | 10.0 % of the run |
| reanalyze | 215.1 | |
| pose | 170.1 | |
| share | 118.4 | |
| keyframes | 48.8 | |
| reel | 17.4 | |
| qc | 11.5 | |
| report | 1.7 | |

**Analyze**, from `run.json`'s timers: 55,869 frames at `processed_fps` 13.47. Read-and-detect took 4,148.6 s, which
is 74.3 ms a frame.

| Part | Seconds | ms per frame | Share of analyze |
|---|---|---|---|
| persons model | 2,203.9 | 39.4 | 49 % |
| ball / paddle model | 1,781.6 | 31.9 | 40 % |
| appearance descriptors | 161.9 | 2.9 | |
| write | 113.7 | 2.0 | |
| the analysis itself | 196.8 | | |
| model load | 2.6 | | |
| court | — | — | off: manual calibration |

The detectors' 4,147.4 s against read-and-detect's 4,148.6 s: decoding, on its own thread, cost no wall time.

**The GPU** (`nvidia-smi` every 10 s; mean, then quartiles):

| Phase (samples) | SM clock, MHz | Temperature, °C | Use | Power |
|---|---|---|---|---|
| analyze (n 439) | **832** (765 / 930 / 990, max 1,425) | **90.8** (92 / 92 / 92, max 93) | 71 % (74 / 77 / 80) | 24.9 W, 1.7 GB memory |
| the stages after analyze (n 112) | 374 | 80 | 9 % (median 0) | — |
| the ingest (n 27) | 300 | — | 0 % | — |

The stages after analyze (pose, reanalyze, keyframes, clips, reel, report, qc, share) mostly leave the GPU idle; clips
encodes on the CPU. The ingest is ffmpeg on the CPU.

**A 60-s segment** (5:00–6:00, 3,596 frames) of the job's H.264 `source.mp4`, on the idle machine
(`runs/m8r1/measure_analyze.py`, `ev5_measure.json` / `.log`), beside after-M7 round 1's same segment of the AV1
source:

| Step | H.264, frames/s | ms per frame (persons / objects / appearance) | GPU: MHz, °C, use | AV1, after-M7 r1: frames/s, ms |
|---|---|---|---|---|
| decode only, software (the product's FFmpeg) | **282.4** | — | idle | 59.8 |
| decode only, Media Foundation hardware | 53.7 | — | 1,149, 78 °C, 18 % | 40.8 |
| the detectors on 480 frames in memory | 18.6 | 28.0 / 23.1 / 2.7 | 1,436, 85 °C, 76 % | 15.6; 33.9 / 27.4 / 3.0 |
| the product's path (software decode overlapping the detectors) | **15.0** | 34.6 / 29.2 / 2.8 | 995, 90 °C, 75 % | 10.9; 48.5 / 39.0 / 3.4 |
| the same with hardware decoding | 12.0 | 35.7 / 31.6 / 2.9 | 966, 91 °C, 66 % | 6.9; 70.7 / 50.3 / 3.4 |

- **The bound is still the GPU at its thermal limit.** The two models together take:

  | Where | Clock, temperature | ms a frame |
  |---|---|---|
  | in memory | 1,436 MHz, 85 °C | 51 |
  | on the product's path | 995 MHz, 90 °C | 64 |
  | over the whole analyze | 832 MHz mean, 92 °C median | 71 |

  That is about 1.4 times the in-memory time at about 0.6 times the clock.
- **Decoding does not bound analyze.** H.264 decodes at 282 frames/s, 4.7 times AV1 and 19 times the product's path.
- **Hardware decoding still loses here:** 15.0 → 12.0 frames/s.
- **The full analyze ran at 13.47 frames/s, about twice `r1run`'s 6.27.** `r1run` decoded AV1 with other work beside
  it. Which part of the gain comes from the re-encode, the court model being off or the idle machine is not separated.
- **At the in-memory rate**, analyze would take 55,869 / 18.6 ≈ 3,000 s instead of 4,508 s.
- **Where R2 can look**, in order of seconds:
  - the persons model: half of analyze, 39 % of the run;
  - the ball / paddle model;
  - the GPU's heat: at 92 °C the clock is 48 % of its maximum;
  - clips: 567 s on the CPU.

## Guards

- **No engine change; D-PUB under `pba reanalyze`** (`runs/m8r1/guard_run.py`, at B `224bbaf`: fresh copies of the frozen
  runs with round 4's `pose.parquet` and `scorer.yaml`, QC's points and rosters, then `pba keyframes`; Orlando 1,682.7
  + 1,040.6 s, Daytona 1,578.5 + 957.6 s, women 521.8 + 546.2 s, other work beside it): **21 / 21 tables
  byte-identical** to `runs/m7r4/final` (events, contacts, players, rallies, ball, shots, technique × 3 clips).
  `pub_score` Daytona: end matched **.878** (36), one rally per point **.879** (29), winner **21 / 41**, server 15 / 22;
  gate PASS.
- **Screen look of 1.1.1:** `runs/r1run`'s report rendered by 1.1.1's code (`286f57d`, a scratch worktree) and by this
  code: **0 differing pixels** at 1440 px (1440 × 13,363) and 390 px (390 × 21,439), no page-wide scroll. The HTML
  differs only in A0's three print-only rules (page 3's `order`).
- **Gates:** QC `test_m8` 12 / 12, `test_app` 13 / 13, `test_m7` 43 / 43 — **68 passed, none skipped** (`.venv`, Playwright
  1.58 pointed at the installed headless shell 1248 by the builder's `pw_shell` plugin, as earlier rounds; 155 s,
  `-n 6`). Unit **771 passed** (883 s, the last run, with the two `fetch_pub` tests). Ruff check and format clean (251 files). Keys: ingest 294 / 400 lines and
  12 / 12 keys, job + pdf 297 / 300, app 808 / 840 (`qc/probes/m3/keys.py`).
- **Acceptance, whole suite** (`.venv`, `-n 6 --dist loadfile`, `pw_shell`): **397 passed, 5 failed, 8 skipped**, 2,233 s.
  The 5 are test_m4's carried values, **identical** to after-M7 round 5's run (rally count 42 vs 43, rally winner 42
  vs 43, two-bounce faults .889 vs .90, full games' final score .333 vs .90, parity false alarms .167 vs .10). The 8
  skipped are the 5 `[OWN]` tests, `train_ball.py` (M3b) and test_m2's two auto-mode cases; the Playwright tests no
  longer skip in the `.venv` (Playwright is a dependency since C): last round 372 / 5 / 20.
