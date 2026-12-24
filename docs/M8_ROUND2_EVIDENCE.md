# M8 round 2 — evidence (builder, 2026-12-06)

**Hypothesis (ACCEPTANCE › M8 round 2, D44):** analyze is bound by the two detectors on a thermally limited GPU. Detecting
persons less often and smaller, batching, and half precision or TensorRT where the GPU computes it correctly halve
analyze, with D-PUB's accuracy kept. The ball model keeps 1280 px and every frame (SPEC 5.2).

**Commits:** **A0** (`c3f3b3e`) Answers 99–106 in `pba ingest` / `pba job`; **A** (`d79cd05`) `pba bench`; **B** (`562a56c`)
the detection ladder and its defaults; `74799bb` AV1 sources read through ffmpeg's dav1d (found by evidence (3));
**C** (`efdd5b5`) clips on the GPU encoder; `3af87a4` a selection ends at its last wanted frame (found by the review of
evidence (3)); `143dbf5` ruff orders `bench.py`'s imports as CI does (CI had failed at ruff on `efdd5b5` and `3af87a4`).
No release, no pull request.

## What changed

### A0 — Answers 99–106 (SPEC v2.28)

- **Rate (Answer 100):** a source is variable-rate when more than 1 % of its frame intervals are off 1 / nominal by more
  than max(10 % of it, 1.5 time-base ticks). The band was a quarter of the interval.
- **Interlace (Answer 100):** `src.interlaced` from the stream's field order. An interlaced source is re-encoded with
  `bwdif=mode=send_frame` before the rate filter.
- **Copy (Answer 106):** H.264, HEVC, AV1 and VP9 sources are copied, not re-encoded, when they are `yuv420p` 8-bit
  SDR, progressive, constant-rate, untagged, ≤ 1920 px, ≤ 60 fps, and OpenCV decodes their first frame. `out.codec` is
  the source's. A copied HEVC is tagged `hvc1`.
- **`stable` reads the picture (Answer 103):** the court-found samples, grey, 640 px wide, phase-correlated pairwise with
  a Hanning window. Two samples share a view when the response is ≥ 0.1 and the shift ≤ 3 %. The reference is the sample
  with the most same-view partners. The check fails when ≥ 2 others differ and warns when 1 does or the value is > 1 %.
  The message names a cut or edit (a view that comes back between the reference's samples) or a camera that moved.
- **Answer 105** (the points solved first): kept from round 1.

### A — `pba bench`

`pba bench VIDEO --out FILE [--start S] [--seconds N] [--streams K] [--config C]`, `pickleball_analysis/bench.py`
(193 / 250 code lines by `keys.py`, in `stages.AROUND`, so outside every digest). It writes `bench.json` as SPEC v2.28 / API_CONTRACT and
prints a table. `--streams K` runs K decoders of the segment, each behind a bounded queue, into one runner whose batches
take each stream in turn (Ultralytics' multi-stream pattern: one model instance). `detect/runner.py` gained lanes: one
video's place in the runner (its court schedule and first frame's time). One video gives the same detections as before.

### B — the detection ladder

- **S1 `persons.every: k`** (`detect/runner.py`, `detect/fill.py`): the persons model sees a video's first frame and then
  every k-th. A frame between waits in its lane (the objects model and the court have run on it) until the next persons
  frame. Its boxes are then interpolated: boxes of the two persons frames are paired one to one at IoU ≥
  `persons.fill_iou` (0.3), best first, and each pair is interpolated linearly in position and confidence. An unpaired box is kept on the frames
  nearer its own persons frame. Each frame still gets its own row set: boxes, appearance descriptors on its own image,
  balls, paddles. The last frames of a video take its last frame as a persons frame (`flush`). With several lanes
  (`pba bench --streams K`), each lane keeps its own count.
- **S2 `persons.source: object_model`** and **S3 `persons.imgsz`**, **S4 `detect.batch`**, **S5 `detect.half`**: existing
  keys, measured, not changed in code.
- **S6 `detect.engine: tensorrt`** (`detect/engine.py`, `detect/precision.py`): an FP16 TensorRT engine per model, input
  shape and batch. Ultralytics exports a copy of the weights in a scratch folder beside them. The engine is cached
  beside the weights (`<stem>.<h>x<w>.b<B>.fp16.trt<version>.engine`) with a record: the weights' SHA-256, TensorRT's
  version, the GPU, the shape, the engine's own SHA-256 and the build's seconds. An engine whose record differs, or
  whose bytes do not match the record, is built again. Ultralytics' engine metadata is not a pickle, so
  `safety.verify_checkpoint` cannot scan it: the record is what is trusted (its weights went through
  `verify_checkpoint` before the export; Question 109 asks QC to confirm this rule). One builder per engine across processes
  (50 jobs may start at once): an OS file lock (`filelock`, already torch's), which the OS releases when its holder
  dies. Others wait up to `detect.engine_wait_s` (3,600 s), then run PyTorch. A failed build is recorded beside the
  engine (`.failed.json`: what it was built from, the error, the time). No process tries it again for
  `detect.engine_retry_s` (1 day) unless the weights, TensorRT, GPU or shape change or the record is deleted. A killed
  build's scratch folder is removed by the next build of the same engine. The engine's input is the predictor's
  letterbox (`input_shape`, equal to Ultralytics' `LetterBox(auto=True)` for 7 frame sizes in the unit test). Calls
  are exactly the engine's batch: a short one padded with its last frame, a long one split.
- **When FP16 runs (`detect/precision.py`):** an engine runs only after the check against FP32 PyTorch that FP16
  already had (counts within 20 %, top confidence within 0.1, on 2 frames). The checked batch is FP32's, and FP16
  starts with the next one. While FP32 finds nothing on those frames (an empty court, a title card), the check waits
  for a later batch; it no longer decides FP32 for the whole run. FP16 of either kind is then checked again every
  `detect.fp16_audit_frames` (500) frames. One failed check may be chance. Replayed on every 2-frame sample of the
  ladder's FP32 and TensorRT detections, the objects check fails in 0.68 % (24 of 3,518), the persons check in none.
  No failure is followed by another on the next batch. Over Daytona's ~110 audits, one failure alone would end FP16 in
  about half the runs. So a failed check gives FP32 for that batch, the next batch is checked, and `detect.fp16_strikes`
  (2) failures in a row, or any error from the engine (out of GPU memory with other jobs), mean FP32 PyTorch for the
  rest of the run. That is recorded in `run.json`'s precision note, with the audits run and failed ("audits 110,
  failed 1"), so the chance rate can be checked on every job. `half: false` keeps the engine off; `fp16_blocklist` is
  PyTorch FP16's only (on GTX 16 the engine is correct, the PyTorch FP16 is not: S5, S6). Without CUDA, weights or
  TensorRT, no engine is tried: the note says why when TensorRT is missing.
- **Install:** `requirements-tensorrt.lock` (TensorRT 10.16.1.11, ONNX 1.23.2, pinned), which `install.ps1` adds when
  `nvidia-smi` answers; pyproject's `tensorrt` extra for other installs. TensorRT 11 needs NVIDIA ModelOpt for FP16, and
  Ultralytics refuses 10.2.0.
- **The engines on W** (GTX 1650 Max-Q, driver 610.62, TensorRT 10.16.1.11), each built once:
  - the objects model's (8 × 3 × 736 × 1280) in 976.7 s;
  - the persons model's at `every: 1` (8 × 3 × 544 × 960) in 1,245.6 s;
  - the persons model's at the default `every: 3` (3 × 3 × 544 × 960) in 549.4 s.

  All passed the check against FP32. The defaults' first run on a fresh machine of this class waits about 1,526 s for
  its two builds. Every later run, and every other 16:9 source of 1280 px or more (the same two shapes), starts at
  once.

### C — clips on the GPU encoder

`report/overlay.py`: `h264(ffmpeg, crf)` gives `h264_nvenc` (`-preset p4 -tune hq -rc vbr -cq <crf + 10> -b:v 0`)
where ffmpeg lists it and a 1080p test encode with exactly those arguments and `-pix_fmt yuv420p` goes through, else
libx264 (`-preset veryfast -crf <crf>`) as before. The test runs once per process. The clips, their overlay variants and
the 9:16 share clips use it; only the encoder's arguments change, so the seek, `-frames:v`, `-vsync passthrough` and
`yuv420p` stay. `run.json › clips_seconds.encoder` records the encoder that made the run's clips.

- **The quality number.** At the same number NVENC's `-cq` is far finer than libx264's `-crf`. Two 10-s spans of
  Daytona (305 s and 700 s, 599 frames each) were cut through `clips.cut`'s own command and compared with a lossless cut
  of the same frames (ffmpeg's ssim / psnr, every frame):

  | encoder | MB (305 s / 700 s) | SSIM | PSNR dB |
  |---|---|---|---|
  | libx264 crf 23 (the clips) | 2.86 / 2.83 | .9844 / .9844 | 40.2 / 40.1 |
  | h264_nvenc cq 23 | 10.84 / — | .9949 / — | 48.0 / — |
  | **h264_nvenc cq 33** | **3.64 / 3.57** | **.9846 / .9848** | **41.1 / 41.0** |
  | libx264 crf 20 (the share clips) | 4.11 / 4.03 | .9891 / .9893 | 42.3 / 42.3 |
  | **h264_nvenc cq 30** | **5.18 / 5.08** | **.9890 / .9892** | **43.2 / 43.2** |

  So `-cq` is libx264's number + 10: the same SSIM, 26–27 % more bytes, where the same number made clips 3.8 × larger.
- **Why the first job's clips took 571 s:** the stage is CPU-bound, not encoder-bound. It used 1,822 CPU-s, 3.2 cores
  on average with NVENC. Per rally frame on W, measured with `ffmpeg -benchmark` and cProfile on Daytona:

  | per rally frame | CPU ms |
  |---|---|
  | the plain clip: AV1 decode, crop, yuv420p, NVENC | 13.8 |
  | the overlay's decoder: AV1 decode again, crop, BGR | 17.9 |
  | the overlay's encoder: BGR to yuv420p, NVENC | 11.4 |
  | Python: draw, paste the panel and the minimap (2.8 ms, numpy float), pipes | ~10 |

  Faster swscale flags change nothing (8.0–9.1 CPU-s for every flag on the same 515 frames). OpenCV's I420↔BGR costs
  as much CPU as ffmpeg's (10 + 8 CPU-ms: its threads spin).
- **One decode for both clips.** With the overlay, the overlay's decoder also writes the plain clip
  (`overlay.render(..., plain)`), so a rally's span is decoded once. Its output arguments are `clips.cut`'s
  (`overlay.plain_args`), on the same seek. On a failure of either output, both files are removed. Without the overlay,
  `cut` runs as before.
- **The paste:** `cv2.blendLinear` in place of numpy's float blend: 2.81 → 0.47 CPU-ms for the minimap. It rounds where
  the old blend truncated, so overlay and share pixels differ by at most 1 level. These are pictures, not tables.
- **One frame buffer** for the overlay's pipe reads in place of a new 6 MB per frame: 0.64 of 6.6 s on a 515-frame
  rally.
- **Rallies at once.** `clips.cut_all` runs `WORKERS` rallies in threads. The index stays in the rallies' order. A
  failing rally removes its own files, and the rallies not yet started are cancelled. Daytona's first 8 rallies, all
  clips with overlay, from the job's run (`runs/m8r2/workers.py`):

  | | 1 worker | 2 | 3 | 4 |
  |---|---|---|---|---|
  | decoded twice (before) | 83.4 s | 65.1 s | 61.5 s | 67.2 s |
  | decoded once (now) | 46.0 s, 5.2 threads busy | **42.1 s**, 8.0 | 43.3 s, 9.6 | 44.2 s, 8.2 |

  `WORKERS = 2`, W's fastest; the CPU is then full, and more workers only add threads fighting for it.
- **`clips_seconds`:** with the overlay, a rally's whole time is under `overlay` (`cut` is 0.0). Both are summed
  over rallies that run at once, so only `total` is wall time, as before.
- **A failed NVENC encode.** The encoder is decided once, before the workers start (threads probing at once could
  disagree). When an encode fails on NVENC with NVENC's own error, or the encoder now fails its test too, the process
  switches to libx264 and encodes again. Examples: the GPU's memory taken by other work, or a driver allowing fewer
  sessions than the 4 that 2 workers open (older GeForce drivers allow 3 or 5). For the rally clips that means every
  clip of the run again, so one run never mixes encoders: the reel joins the overlay clips by stream copy. Another
  failure (a full disk, the source) is raised as before.

### The AV1 reader (found by evidence (3))

Round 1 copied AV1 sources (Answer 106). OpenCV's wheels decode AV1 with libaom: 85–110 frames/s on W, and 1.5–2 s per
seek. Every stage that reads frames went through it, so the first Daytona job missed its gates. Its analyze spent
≈ 660 s after its detections were written (2,748.2 − run.json's 2,087.9), the review's seeks. Its pose stage took
737.5 s and keyframes 568.4 s; round 1's job, on H.264, took 170.1 and 48.8.
`io/decode.py` reads such a source through the system ffmpeg (libdav1d, 767 frames/s on W) as raw BGR. AV1 decoding is
bit-exact, and ffmpeg converts as OpenCV's FFmpeg back end does (swscale bicubic, BT.601 limited range), so the frames
are the same pixels. Each video's first frame is compared with OpenCV's before the pipe is used; on any difference,
failure or missing ffmpeg OpenCV reads it as before. It serves detection (a video read from its start), pose,
keyframes and the review's thumbnails (the wanted frames selected in one pass, `select=between(n,a,b)+...`). H.264 and
the other codecs stay with OpenCV. A long selection's graph goes in a file (`-/vf` from ffmpeg 7, `-filter_script:v`
before). Unit tests check the selections against the pipe's own full read on any ffmpeg. They compare the pixels with
OpenCV's where this ffmpeg converts as OpenCV's FFmpeg does (W). Elsewhere, such as QC's Linux with ffmpeg 6.1, the
pipe is not chosen and those tests skip, as the product falls back to OpenCV. All frames of the three D-PUB sources
(AV1) were compared, pipe against OpenCV (`runs/m8r2/parity_all.py`): Orlando 58,390, Daytona 55,869 and women
27,211 frames, 0 differ, both reads ending on the same frame. `pba bench` reads a window from a later start (`--start S`)
through OpenCV, as before. For an AV1 source its decode is therefore libaom's, slower than a job's: `--start 0`
reads through the pipe.

**A selection now ends at its last wanted frame (found by the review of evidence (3)).** With 74799bb's code ffmpeg
often handed a selection's last frame over only at the video's end, so the pass decoded the whole video. On Daytona,
through the pipe on the idle W, seconds until each wanted frame arrives (`runs/m8r2/hold2.py`, `hold.log`):

| wanted | before (`efdd5b5`) | after |
|---|---|---|
| 1,000 | 1.3 | 1.3 |
| 1,000 and 1,001 | 2.5, 2.5 | 1.3, 1.3 |
| 1,000 and 5,000 | 15.4, **154.9** (the end) | 6.3, 6.3 |
| 100, 3,000, 6,000 and 9,000 | 3.9, 8.2, 12.1, 12.2 | 3.7, 7.6, 11.4, 11.4 |
| the job's 5 reanalyze thumbnails, 30,649–31,137 | 55.7–56.4, **100.1** (the end) | 35.0–35.5 |

The last row ran the new code first, the others the old code first: the order does not explain the difference. Not
every selection waited for the end (rows 1, 2 and 4), and inside a selection a frame may still wait for the next
selected one (6,000 with 9,000), which costs no time in all. The mechanism inside ffmpeg was not traced. A selection
of k frames now runs `-frames:v k`: ffmpeg ends its output at the k-th frame and hands it over. A full read has no
bound. The frames are the same, checked against the pipe's own full read. A unit test checks the bound (the command
line, not the timing) and fails on the old code. Evidence (3)'s run on `efdd5b5` ran before this fix: there frame
31,137 was written 64 s after 31,015. Its run on `3af87a4` is the fix's effect on a whole job.

## Evidence

### (1) The ladder, Daytona 300–360 s

`pba bench ..\own\pub\pirates-daytona\source.mp4 --start 300 --seconds 60` (AV1 1920 × 1080 at 59.94, 3,596 frames),
one step's config at a time on W (GTX 1650 Max-Q, driver 610.62, i5-11400H, AC power, Balanced plan). The GPU holds
about 91 °C at 920–1,040 MHz throughout: it is thermally bound, so ± 1 fps is noise. Agreement is with s0_end's detections, frame by
frame. Persons: recall / precision at IoU ≥ 0.5 (≥ 0.9 strict). Balls: within 3 px (2 px strict), for detections at
`ball.conf` and above. Each step changes one key from round 1's defaults, except c_k3_trt.

| step | change | decode alone fps | persons ms/frame | objects ms/frame | appearance ms/frame | **product fps** | MHz, °C, GPU use | persons R / P (0.5) | persons R / P (0.9) | balls R / P within 3 px (the same within 2 px in every row) |
|---|---|---|---|---|---|---|---|---|---|---|
| s0 | round 1's defaults (at the start: the owner's browser took up to 2 cores) | 54.3 | 39.6 | 36.5 | 5.2 | **12.22** | 951, 91.1, 65 % | — | — | — |
| s0_end | the same, at the end, idle | 73.1 | 35.7 | 29.2 | 2.6 | **14.72** | 960, 90.9, 77 % | 1 / 1 | 1 / 1 | 1 / 1 |
| S1 k2 | `persons.every: 2` | 49.0 | 19.7 | 35.9 | 5.0 | **16.33** | 996, 90.9, 59 % | .988 / .988 | .978 / .979 | 1 / 1 |
| S1 k3 | `persons.every: 3` | 54.5 | 12.8 | 31.9 | 3.5 | **20.40** | 996, 90.5, 63 % | .983 / .985 | .967 / .968 | 1 / 1 |
| S1 k4 | `persons.every: 4` | 59.1 | 10.2 | 33.2 | 4.0 | **20.68** | 1000, 90.5, 59 % | .979 / .979 | .954 / .954 | 1 / 1 |
| S2 | `persons.source: object_model` | 58.2 | — | 31.7 | 1.9 | **29.39** | 1005, 89.9, 60 % | .335 / .905 | .026 / .070 | 1 / 1 |
| S3 768 | `persons.imgsz: 768` | 50.4 | 26.0 | 33.1 | 3.4 | **15.85** | 961, 91.2, 66 % | .822 / .955 | .551 / .641 | 1 / 1 |
| S3 640 | `persons.imgsz: 640` | 60.1 | 19.6 | 31.9 | 3.5 | **18.01** | 1001, 90.8, 64 % | .756 / .961 | .400 / .508 | 1 / 1 |
| S4 b1 | `detect.batch: 1` | 54.2 | 39.3 | 34.6 | 3.9 | **12.77** | 994, 90.9, 67 % | 1 / 1 | 1 / 1 | 1 / 1 |
| S4 b4 | `detect.batch: 4` | 70.5 | 39.3 | 32.0 | 3.0 | **13.39** | 917, 91.4, 75 % | 1 / 1 | 1 / 1 | 1 / 1 |
| S5 | `detect.half: true` (PyTorch) | 71.1 | 122.3 | 28.0 (FP32: its check failed) | 0 | **6.63** | 989, 88.0, 92 % | 0 / — | 0 / — | 1 / 1 |
| S6 | `detect.engine: tensorrt` (FP16) | 73.6 | 16.9 | 17.2 | 2.5 | **27.00** | 1018, 88.9, 57 % | .997 / .997 | .996 / .995 | .990 / .990 |
| **c_k3_trt** | **S1 k3 + S6 (the new defaults)** | 75.2 | 6.5 | 17.4 | 2.6 | **36.85** | 1037, 87.7, 50 % | .983 / .983 | .966 / .966 | .990 / .990 |

- **S1:** each frame keeps its own row set (balls, paddles, persons, appearance on its own image). k = 3 is 1.39 × at
  98.3 % of the persons. k = 4 gains nothing more: with the persons model at 10 ms the objects model (31–36 ms, every
  frame, 1,280 px) is the bound.
- **S2 rejected:** the object model's person class finds a third of the COCO model's boxes (18,332 vs 49,543), mean
  IoU .758 where they meet.
- **S3 rejected:** 768 and 640 px lose 18 % and 24 % of the persons, more than k = 3 does, and save less.
- **S4:** batch 8 stays (1 and 4 are no faster; 8 fits 4 GB with both engines).
- **S5 rejected on this GPU:** PyTorch FP16 on a GTX 16 (TU117) is wrong. The persons model passed the 2-frame
  startup check, then returned no boxes on the whole segment, 3 × slower. The objects model failed the check (0 boxes vs
  11) and stayed FP32. That is why `fp16_blocklist: ["GTX 16"]` stays. S5's bar (≥ 98 % of
  person boxes at IoU ≥ 0.9, ≥ 98 % of balls within 2 px) is met by S6's FP16 engines: .996 and .990.
- **S6:** the same FP16 arithmetic through TensorRT is correct on this GPU, and 1.83 × alone. The objects model drops
  from 29–36 to 17 ms.
- **Chosen defaults: `detect.engine: tensorrt` and `persons.every: 3`**, 36.85 fps, 2.50 × s0_end. Why not
  TensorRT alone: round 1's analyze of Daytona's 55,869 frames took 4,508.3 s at 13.47 fps, so 360 s went beyond the
  detectors (4,508.3 − 55,869 / 13.47). At 27.0 fps the detectors alone take 2,069 s; with those 360 s that is
  2,429 s, over the 2,254 s gate. The full video also ran 8 % slower than this segment in round 1 (13.47 vs 14.72).
  At 36.85 fps the same arithmetic gives 1,876 s (2,017 s with the 8 %); evidence (3) measures it.
- **Other machines:** without CUDA, no engine is tried (as configured, silently). Where TensorRT is missing or the
  engine's checks fail, the predictor falls back to PyTorch with a warning and the reason in the run's note. On such
  a machine `every: 3` stays and gives S1 k3's 1.39 ×. These are the per-machine differences:
  `half: auto` still blocks PyTorch FP16 on GTX 16.
- **The work is no longer GPU-bound:** GPU use falls from 77 % to 50 % at c_k3_trt. The rest is one Python process's
  thread: decode, letterbox, appearance, the persons fill and the tables' rows.

### (2) The 16 videos of round 1 through this round's `pba ingest`

The 12 videos of the M8 footage set, the three D-PUB sources and `data/test.mp4` ran one after another on the idle W
(`runs/m8r2/ev2_ingest.py`, through round 1's `runs/m8r1/ev_ingest.py`). Each output `source.mp4` was deleted as soon
as its record was written. `s` is `ingest.json`'s seconds; the last column is round 1's verdict and seconds.

| video | source | out | fps | bitrate | light | court | stable | verdict | s | round 1 |
|---|---|---|---|---|---|---|---|---|---|---|
| ts-vn-semifinal | vp9 1920×1080 30 fps 3233.0 s 2023.5 MB | copied, 96988 fr | ok 30.0 | ok 0.0783 | ok 125.3 | ok 8 | ok 0.04 | ok | 17.6 | ok, 600.5 |
| ts-vn-final | av1 1920×1080 60 fps 1997.6 s 634.7 MB | copied, 119852 fr | ok 60.0 | **warn** 0.0193 | ok 143.1 | ok 8 | **FAIL** 0.56, 4/8 other view | fail | 26.1 | fail, 574.6 |
| ts-vn-national | h264 1920×1080 30 fps 4077.8 s 1149.0 MB | copied, 122330 fr | ok 30.0 | ok 0.0341 | ok 90.3 | ok 8 | **warn** 1.25 | warn | 16.2 | fail, 12.6 |
| craig-vn-exhibition | h264 1920×1080 60 fps 605.8 s 452.8 MB | copied, 36346 fr | ok 60.0 | ok 0.0469 | ok 109.7 | ok 7 | **FAIL** 0.79, 5/7 other view | fail | 12.3 | fail, 11.3 |
| craig-roundrobin | h264 1920×1080 60 fps 492.2 s 204.1 MB | copied, 29532 fr | ok 60.0 | **warn** 0.0255 | ok 131.3 | ok 8 | ok 0.14 | warn | 10.8 | fail, 10.0 |
| ne-eleveno-women | h264 1920×1080 60 fps 910.8 s 344.5 MB | copied, 54647 fr | ok 60.0 | **warn** 0.0232 | ok 119.0 | ok 7 | ok 0.13 | warn | 10.7 | warn, 9.7 |
| atp-orem-mixed | vp9 1920×1080 30 fps 1295.7 s 331.7 MB | copied, 38869 fr | ok 30.0 | ok 0.0307 | ok 123.1 | ok 8 | ok 0.06 | ok | 12.8 | warn, 207.4 |
| atp-orem-40 | vp9 1920×1080 59.94 fps 384.7 s 336.8 MB HDR | re-encoded (HDR), 23058 fr | ok 59.94 | ok 0.0552 | ok 152.3 | ok 8 | ok 0.06 | ok | 381.2 | fail, 333.0 |
| bt-outdoor-rec | vp9 1920×1080 59.94 fps 5068.6 s 1572.6 MB | copied, 303810 fr | ok 59.94 | **warn** 0.0188 | ok 79.9 | ok 8 | ok 0.19 | warn | 21.2 | fail, 1316.4 |
| jarry-singles-fence | av1 1920×1080 24 fps 446.9 s 74.4 MB | copied, 10725 fr | **warn** 24.0 | **warn** 0.0241 | ok 128.9 | **warn** 3 | **warn** 1.83, 1/3 other view | warn | 30.9 | fail, 122.8 |
| jarry-doubles-rec | av1 1920×1080 24 fps 674.3 s 65.5 MB | copied, 16181 fr | **warn** 24.0 | **warn** 0.0129 | ok 123.9 | ok 8 | ok 0.06 | warn | 18.8 | warn, 125.4 |
| pb4you-singles | h264 1920×1080 29.97 fps 1111.7 s 291.1 MB | copied, 33315 fr | ok 29.97 | ok 0.0315 | ok 95.9 | ok 8 | **warn** 2.01 | warn | 11.7 | fail, 9.9 |
| pirates-orlando-men | av1 1920×1080 59.94 fps 974.2 s 172.8 MB | copied, 58390 fr | ok 59.94 | **warn** 0.0103 | ok 73.2 | ok 8 | ok 0.10 | warn | 27.6 | fail, 282.4 |
| pirates-daytona | av1 1920×1080 59.94 fps 932.1 s 226.8 MB | copied, 55869 fr | ok 59.94 | **warn** 0.0146 | ok 99.1 | ok 8 | ok 0.17 | warn | 31.9 | fail, 257.3 |
| pirates-women | av1 1920×1080 29.97 fps 908.0 s 225.0 MB | copied, 27211 fr | ok 29.97 | **warn** 0.0297 | ok 111.0 | ok 8 | ok 0.13 | warn | 25.2 | fail, 179.3 |
| data-test | h264 640×360 29.97 fps 298.9 s 12.6 MB | copied, 8955 fr | ok 29.97 | **warn** 0.0292 | ok 91.0 | ok 8 | **warn** 0.05, 1/8 other view | warn | 7.9 | fail, 7.1 |

`duration` is ok on all 16; `resolution` warns on `data/test.mp4` (360) alone. No source is interlaced or
variable-rate.

- **Verdicts: 3 ok, 11 warn, 2 fail** (round 1: 1 ok, 3 warn, 12 fail).
- **15 copied, 1 re-encoded.** AV1 and VP9 are copied now (Answer 106): 12.8–31.9 s each, against round 1's
  122.8–1,316.4 s of re-encoding. The H.264 copies take 7.9–16.2 s, as in round 1. The one re-encode is atp-orem-40, YouTube's HLG master (HDR, tone-mapped as in round 1): 381.2 s.
  The 16 took 662.9 s of `ingest.json` seconds (round 1: 4,077 s of wall time).
- **`stable` reads the picture (Answer 103), as round 1's table predicted:**
  - the 9 still pictures are ok, 0.04–0.19 %;
  - ts-vn-final fails (4 of 8 samples another view);
  - craig-vn-exhibition fails (5 of 7 samples another view);
  - `data/test.mp4` warns (1 of 8 samples another view);
  - ts-vn-national and pb4you-singles warn: a moved camera at 1.25 % and 2.01 % (round 1's picture: 1.23, 1.97);
  - jarry-singles-fence warns: 1.83 %, 1 of its 3 found samples another view (its picture moves 2.5–6.2 %);
  - ne-eleveno-women is ok (0.13 %): the court model finds no court at its changed sample, as in round 1.
- **The messages name a cut or a moved camera.** craig-vn-exhibition: "Video có đoạn cắt ghép hoặc đổi góc quay (5/7
  khung hình kiểm tra thấy góc nhìn khác): …" (an edit; a view comes back between the reference's samples);
  `data/test.mp4` the same with 1/8. ts-vn-final: "Camera bị xê dịch hoặc cầm tay (lệch 0.56% đường chéo hình, 4/8 khung hình kiểm tra thấy góc
  nhìn khác): …" (the view changes from the fourth sample on and does not come back). ts-vn-national, pb4you-singles
  and jarry-singles-fence: the moved camera's message with their own value.
- **jarry-singles-fence's court: 3 of 8 found (warn), round 1 found 6 (ok).** The same code on a CRF 18 H.264
  re-encode of it, made as round 1's ingest made it (`runs/m8r2/jarry_h264`, deleted after), finds 6 (ok), `stable`
  warn 2.80 % with 1 of 6 another view. So the copied AV1's own pixels, not a change in the check, give the court model 3
  samples through the fence instead of 6.
- **Other differences from round 1 are the pixels:** light 0.1–0.3 lower where round 1 read its re-encode
  (ts-vn-final, bt-outdoor-rec, both Jarry videos, the three D-PUB sources). The bitrate is the source's either way.

### (3) `pba job` on Daytona's full source with QC's points

`pba job` on a folder whose `job.json` holds the source, `mode: auto` and QC's `pirates-daytona_points.json`: no roster,
no config, no override (`runs/m8r2/make_job.py`; the last run's folder a copy of the same `job.json`, `copy_job.py`).
This round ran it three times on W with nothing else running (the desktop app and the owner's browser open): the
first job (AV1 through OpenCV's libaom), then on `efdd5b5` (after the AV1 reader and C), and again on **`3af87a4`, the
round's final code**, after the review found the selection hold (`job_daytona3`). `runs/m8r2/run_job.py` watched
them: status.json every 0.5 s, the job's process tree's memory and CPU-seconds (ffmpeg's children included),
nvidia-smi every 10 s.

**Ingest:** the AV1 is copied (`out.reencoded: false`, `out.codec: av1`, 55,869 frames, 28.5 s; 28.8 s on
`efdd5b5`). Verdict warn (bitrate 0.0146 bit per pixel); `stable` ok (0.17 %), court 8 points. **Outputs:** done,
QC's checks pass. The outputs are the page, a 19-page PDF, the film, 50 rallies' clips with their overlays, 130
keyframes and 5 share clips. The console warns of QC's `nvz_right_bottom` (14.4 px), as round 1's did. **The last
two runs made the same outputs:** detections the same on every frame and key (`same_det.py`; the gzip file differs
only in its header); the tables, the 100 clip videos, the 5 share clips, the 130 keyframes and the 317 thumbnails
byte-identical (`same_out.py`). What else differs carries the job folder's path (metrics, qc, roster proposal, the
clips' index) or times (run.json, the progress and summary files, the review's media index, the PDF).

**Speed: the three gates fail, on both.**

| stage, s | round 1's job (H.264 re-encode, round 1's defaults) | this round's first job (AV1 through OpenCV's libaom) | before the fix (`efdd5b5`) | **final code (`3af87a4`)** | CPU-s | peak MB | GPU MHz, °C, use (median) |
|---|---|---|---|---|---|---|---|
| ingest | 272.5 | 28.2 | 29.2 | **28.2** | 84.6 | 1,393 | idle |
| analyze | 4,508.3 | 2,748.2 | 2,398.8 | **2,300.4** | 4,713.4 | 4,462 | 990, 90, 44 % |
| pose | 170.1 | 737.5 | 315.7 | **236.2** | 1,230.6 | 4,378 | 990, 88, 40 % |
| reanalyze | 215.1 | 225.2 | 427.1 | **329.0** | 626.5 | 4,524 | idle |
| keyframes | 48.8 | 568.4 | 165.6 | **86.8** | 604.2 | 4,009 | idle |
| clips | 566.6 | 571.3 | 350.4 | **370.2** | 2,256.4 | 5,705 | 990, 87, 12 % |
| reel / report / qc | 30.6 | 34.0 | 42.2 | **41.9** | 42.3 | 3,891 | idle |
| share | 118.4 | 119.1 | 134.6 | **211.6** | 424.9 | 4,709 | 345, 83, 12 % |
| printing | — | 2.5 | 13.8 | **9.7** | 10.6 | 2,044 | idle |
| **the whole job** | ≈ 5,941 (6.4 ×) | 5,039.3 (5.41 ×) | 3,882.3 (4.17 ×) | **3,620.9 (3.89 ×)** | 9,998 | 5,705 | |

The CPU-s, peak and GPU columns are the final code's (before the fix: 10,768 CPU-s, peak 5,448 MB).

| gate (W, idle) | bound | final code (`3af87a4`) | before the fix | |
|---|---|---|---|---|
| analyze | ≤ 2,254 s | 2,300.4 s | 2,398.8 s | **fails** (+46 s; was +145) |
| the whole job | ≤ 3,262 s (3.5 × 932) | 3,620.9 s, **3.89 × the video** (the owner's target ≤ 3 ×) | 3,882.3 s, 4.17 × | **fails** (+359 s; was +620) |
| clips | ≤ 283 s | 370.2 s | 350.4 s | **fails** (+87 s; was +67) |

**The 261 s between the two runs is not the fix alone.** The stages that read frames through the pipe took ≈ 340 s
less: analyze's review −71, reanalyze's after its tables −110, pose −79.5, keyframes −78.8. Detection, whose code did
not change, took 78.6 s less. Others took ≈ 160 s more on the same output: analyze's tables +29.9, writing +21.7,
reanalyze's tables +11.7, clips +19.8, share +77.0. Detection over this round's three Daytona jobs took 1,769.4,
1,884.5 and 1,805.9 s: that 115-s spread is larger than analyze's miss (+46 s) and than the margin choice (a) of
Question 111 would leave (107 s).

Where the time goes (the final code; before the fix in brackets):

- **analyze, 2,300.4 s (2,398.8).** run.json's own seconds: models 3.5, read and detect 1,805.9 at **30.94 frames/s**
  (1,884.5 at 29.65; persons 7.3, objects 21.2, appearance 3.5 ms per frame), the tables 210.3 (180.4), writing 126.8
  (105.1): 2,146.6 in all (2,173.7). The **≈ 154 s** after that (≈ 225) is the review's thumbnails (the files' times
  agree). `write_review` decodes the video twice through the pipe's select:
  - the rallies' 300 frames, up to frame 54,444: ≈ 70 s (≈ 106);
  - the court frames: ≈ 83 s (≈ 118), to the last frame. With manual points there are no court keypoints, so
    `report/court.py` spreads its 9 frames over the whole length.
- **Detection is 16 % below the 60-s bench** (36.85 frames/s; 6.5 / 17.4 / 2.6 ms per frame; before the fix 20 %,
  detection's code unchanged) at about the same clocks. The bench ran at 1,037 MHz and 87.7 °C; the job at 990 MHz
  median, 90 °C (before: 88 °C, p90 91 °C), GPU use 44 %. Every per-frame time rises: the objects model's most in
  milliseconds (+3.8 ms, +22 %; before +5.2), appearance's most in percent (+0.9 ms, +35 %). Round 1's full video ran
  8 % below its segment. This round's first job, decoding through
  libaom, detected at 31.6 frames/s: on W the machine's state moves detection more than the decoder does.
- **reanalyze, 329.0 s (427.1).** The tables take 254.5 s (242.8; ball events 187.8, 177.3; the first job's 191.9 /
  143.5). Of the 74.5 s after them (184.3), the review's thumbnail pass for 5 new frames (30,649–31,137) is
  **≈ 45 s** (≈ 153), from the roster proposal's write to the last thumbnail: the pose moved some rallies, and the
  court frames are cached. The 5 are written within 0.6 s, the last 16 ms after 31,015. Before the fix frame 31,137
  was written 64 s after 31,015, when the video ended (the same selection on the idle W: 100.1 s before the fix,
  35.5 s after).
- **pose 236.2 s (315.7), keyframes 86.8 s (165.6):** the same frames read through the same pipe; run.json's pose
  181.5 s (265.9), its AV1 reads included. Daytona's source has 169 keyframes, 3.00–7.01 s apart (median 5.52 s;
  `runs/m8r2/keyframes_gap.py`), so a seek decodes up to 7 s of video for one frame.
- **The review's pass on an idle W** (`runs/m8r2/review_pass.py`, the job's 300 frames, `review_pass.log`) takes
  65.7 s on the final code (99.4 s before the fix). ffmpeg's plain decode of the whole video takes 61.9 s (59.6 s
  earlier). The two earlier figures are console runs without a saved log.
- **Reading the AV1 after detection (an estimate).** Round 1's job read an H.264 re-encode by seeking (OpenCV). The
  stages that read frames take, against round 1's job (final code; before the fix in brackets):
  - pose +66 s (+146);
  - keyframes +38 s (+117);
  - the review's three passes ≈ 154 + 45 s (≈ 225 + 153), against round 1's ≈ 47 s
    (4,508.3 − 2.6 − 4,148.6 − 196.8 − 113.7: its analyze after its detections).

  That is ≈ 300 s gross, ≈ 257 s net of round 1's review (before the fix ≈ 640 and ≈ 594 s, most of that job's
  620 s over the gate). The pose and keyframes differences are between runs with different detections and code, not
  measured read times. The GTX 1650's NVDEC has no AV1, so each pass decodes on the CPU up to its last wanted frame
  (often to the video's end before the fix).
- **clips, 370.2 s (350.4).** 50 rallies on `h264_nvenc`, 2 workers, 2,256 CPU-s (2,194): 6.1 cores busy on average
  of 6 cores / 12 threads, CPU-bound as C found. C took the stage from 571 to 350 s (−39 %) on the same video; the
  gate needs another 19–24 %. The AV1 decode is the largest single part of a rally frame's CPU (17.9 ms, C's table).
- **share, 211.6 s (134.6).** The same 5 clips, byte for byte, took ≈ 42 s each instead of ≈ 27 s, with 425 CPU-s
  instead of 284 (+50 %). The clips took +3 % CPU-seconds and analyze's tables +17 % time, on the same output. The
  stages after the clips also held ≈ 2 GB more memory with as many processes (share 4.7 GB against 2.6). The cause
  was not traced (the owner's desktop and browser were open); the GPU's clocks and temperatures per stage match the
  earlier run's.

**`pub_score` (Answer 106's diagnosis).** The job's detections are **byte-identical** to this round's re-detection of
Daytona in the guard: all 55,869 frames, every key (`runs/m8r2/same_det.py`). The copied AV1 read through the pipe
gives the detections `pba run` makes on the source. So this round's ingest changes no detection; round 1's re-encode
did (Answer 106).

| Daytona | end matched | one per point | winner (of 41) | server right / named | serve from behind | crossings | flight | round 8 gate |
|---|---|---|---|---|---|---|---|---|
| `r1run` (AV1, round 1's FP32 detections, QC's roster) | .854 | .879 | 25 | 15 / 22 | .689 | .833 | .974 | PASS |
| round 1's job (H.264 re-encode, FP32, no roster) | .829 | .788 | 27 | 17 / 22 | .733 | — | — | FAIL |
| `pba run` re-detected (this round's detections, QC's roster, round 4's `scorer.yaml`) | .732 | .818 | 27 | 17 / 23 | .778 | .908 | — | FAIL |
| **this job** (AV1 copied, this round's detections, no roster; both runs, the same tables) | **.732** | **.758** | **24** | **16 / 21** | **.717** | **.895** | **.978** | **FAIL** |

- **From `r1run` to this job:**
  - end matched −.122: the new detection defaults alone (the re-detection, with `r1run`'s roster and config, has the
    same .732);
  - one per point −.121: −.061 from the detections, and −.060 from no roster and the default config (.818 → .758);
  - winner 25 → 24.
- **Like for like with round 1's job** (both no roster, the default config, QC's points): .829 / .788 / 27 / 17 →
  .732 / .758 / 24 / 16. Round 1 lost .025 / .091 to its re-encode. This round loses more, to its detection
  defaults: the fall Question 110 asks about. The job adds no cause of its own.
- AC-3.0b, AC-3.0c and AC-3.5a pass. AC-3.5b passes (.833 → .895, `r1run` failed it). Round 7's serve from behind
  (≥ 0.9) fails before and after (.689 → .717).

### (4) `pba bench` on W, before and after

Daytona 300–360 s (3,596 frames per stream), on W as in (1). "Before" is round 1's defaults (PyTorch FP32, persons on
every frame). "After" is this round's (TensorRT FP16, persons on every 3rd frame). `--streams 4` runs four decoders of the segment
into one runner: one model per detector, batches across the streams.

| | streams | product fps (one video) | aggregate fps | persons / objects ms per frame | MHz, °C, GPU use | wall s |
|---|---|---|---|---|---|---|
| before (s0_end) | 1 | **14.72** | 14.72 | 35.7 / 29.2 | 960, 90.9, 77 % | — |
| before (s0_k4) | 4 | 13.65 | **11.55** | 36.5 / 32.5 | 904, 91.8, 67 % | 1,604 |
| after (c_k3_trt) | 1 | **36.85** | 36.85 | 6.5 / 17.4 | 1,037, 87.7, 50 % | 164 |
| after (c_k3_trt_k4) | 4 | 32.5 | **28.43** | 6.9 / 19.7 | 992, 89.5, 44 % | 684 |

An earlier run of "before" on 4 streams (`ladder/before_k4.json`, 01:01, before the ladder) gave 14.69 per video and
12.16 aggregate; the table's is the later one, on the idle machine with the rest of the ladder.
On W the aggregate falls with 4 streams, before and after, and GPU use falls to 44 %. Four decoders of an AV1 1080p60
source and the runner's one Python thread (letterbox, appearance, the persons fill, the rows) share 6 cores at a 91 °C
cap. So W runs one video at a time; the many-streams numbers belong to a server, measured in (5).

### (5) A rented modern GPU

**Not measured.** It needs the owner's pod and the owner's OK to make an SSH key on W (Question 107, asked at the start of the
round; no answer by the hand-back: `origin/v2` has no QC or owner commit since the round began). No key was made and no pod was touched.
What it will run is ready: `pba bench ..\source.mp4 --start 300 --seconds 60 --streams 1` and `--streams 8` (the
segment of (1) and (4)), then `pba job` on Daytona's full source with QC's points, with `run_job.py`'s watcher for the
seconds, CPU-seconds and memory per stage, nvidia-smi's model, driver and clocks, and the pod's price per hour.

### (6) The sizing table

50 videos at once within 3 × their length need 1,000 detected frames/s for 60 fps sources (research §10). Only W was
measured. The rented rows wait for Question 107.

| GPU class | measured | one video's multiple (Daytona, 932 s, 60 fps) | aggregate frames/s at 8 streams | GPUs for 50 videos within 3 × |
|---|---|---|---|---|
| GTX 1650 Max-Q (W, a laptop, thermally bound) | yes | **3.89 ×** the whole job (4.17 × before the fix); analyze alone 2.47 × | not run: 28.43 at 4 streams, already below one stream's 36.85 | **none**: one video alone misses 3 ×. By frames/s alone, 1,000 / 28.43 ≈ 35 |
| RTX 4090 (rented) | **no** (Question 107) | — | — | QC's estimate, not measured: ~250–330 frames/s per modern GPU, so 3–4 |

**Each job's CPU and memory** (the job on the final code, W's i5-11400H; CPU-seconds include ffmpeg's processes;
before the fix in brackets for the totals and where it differs by more than 10 %):

| stage | wall s | CPU-s | cores busy | peak MB |
|---|---|---|---|---|
| analyze (detection, the tables, the review) | 2,300.4 | 4,713.4 | 2.0 | 4,462 |
| pose | 236.2 | 1,230.6 (1,365.6) | 5.2 | 4,378 |
| reanalyze | 329.0 | 626.5 (1,028.1) | 1.9 | 4,524 |
| keyframes | 86.8 | 604.2 (773.3) | 7.0 | 4,009 |
| clips | 370.2 | 2,256.4 | 6.1 | 5,705 |
| reel, report, qc | 41.9 | 42.3 | 1.0 | 3,891 (1,890) |
| share | 211.6 | 424.9 (284.1) | 2.0 | 4,709 (2,583) |
| printing | 9.7 | 10.6 (5.3) | 1.1 | 2,044 (896) |
| **after detection** (pose to printing) | 1,285.4 | **5,195.5** (5,692.3) | 4.0 | 5,705 |
| **the whole job** (with ingest) | 3,620.9 | **9,998** (10,768) | 2.8 | 5,705 |

- **Cores for 50 jobs within 3 ×** of a 932-s video (2,796 s each, the work spread evenly): the stages after detection
  take 50 × 5,195.5 / 2,796 ≈ **93** of W's cores. With analyze's CPU (decode, letterbox, appearance, tables,
  review), the whole job takes 50 × 9,998 / 2,796 ≈ **179**. This run's share and clips took 203 CPU-s more than the
  earlier run's for the same output (evidence 3): with the earlier run's, ≈ 89 and ≈ 175. W's are throttled laptop
  cores, so a server's cores would do more each.
- Part of the CPU after detection decodes the AV1 again: pose, keyframes, the review's pass, the clips. That part was
  not split out. A GPU with AV1 in NVDEC (Ampere and later) could take it over; not built or measured.
- **Memory:** 4.5 GB through analyze, 5.7 GB at the clips' peak (5.4 GB before the fix). 50 jobs whose peaks meet
  take ≈ 285 GB. The peaks after the clips are higher in this run (share 4.7 GB, 2.6 before), not traced. With one
  model process per GPU shared by the jobs (§10), each job's analyze would not hold the models and its CUDA context;
  not measured.

## Guards

### The frozen detections under this round's code

`pba reanalyze` on fresh copies of the frozen D-PUB runs (round 4's `pose.parquet` and `scorer.yaml`, QC's points and
rosters), then `pba keyframes` through the AV1 pipe (`runs/m8r2/guard_run.py`, `compare.py`): **the 21 tables
byte-identical** to `runs/m7r4/final`, technique's `keyframe_path` included. Reanalyze 588 / 1,084 / 443 s, keyframes
178 / 181 / 131 s (Orlando / Daytona / women, with other runs beside them).

### The three clips re-detected with the new defaults

`pba run` on each source with QC's points and rosters and round 4's `scorer.yaml` (`runs/m8r2/redetect.py`), then
every QC probe against 1.1.1 (`probes.py`). The three runs and their probe outputs are kept on W in `runs/m8r2/final/`.

**What the comparison compares.** Round 4's final runs were posed: `pba pose` added 76,996 event-pose rows on
Orlando (the hitter's body as evidence for contacts) before their reanalyze. `pba run` poses only the technique's
frames, which the event code never reads. So `pba run` against `m7r4/final` measures the new detections and the
missing event pose together. Both comparisons are below:

- **posed:** a copy of each re-detected run posed as round 4 was (`pba pose`, `pba pose --technique`, then `pba
  reanalyze` with the same points, roster and `scorer.yaml`; `runs/m8r2/guard_posed.py`). This is the guard as
  measured on 1.1.1.
- **`pba run` as is**, and its own baseline: the frozen detections through the same path (this code, no event
  pose, round 4's `scorer.yaml`; `runs/m8r2/diag_run.py old-nopose`).

**The frozen detections are this code's FP32 detections.** On the ladder's segment (Daytona 300–360 s) and the same
segment of Orlando, `pba bench` with round 1's defaults reproduces the frozen balls, paddles and their confidences
exactly (1.000, confidence change 0). So every difference below is this round's detection.

**Posed, against 1.1.1 (the guard as specified):**

| clip | figure | 1.1.1 | new defaults | Δ | bound | |
|---|---|---|---|---|---|---|
| Orlando | ball `flight` correct | .993 | .993 | 0 | ≥ −0.01 | ok |
| | crossings explained | .933 | .919 | −.014 | ≥ −0.02 | ok |
| | serve from behind | .889 | .893 | +.004 | ≥ −0.02 | ok |
| Daytona | ball `flight` correct | .974 | .978 | +.004 | ≥ −0.01 | ok |
| | crossings explained | .869 | .896 | +.027 | ≥ −0.02 | ok |
| | serve from behind | .689 | .761 | +.072 | ≥ −0.02 | ok |
| | **end matched** | .878 | **.805** | **−.073** | ≥ −0.02 | **fails** |
| | **one rally per point** | .879 | **.848** | **−.031** | ≥ −0.02 | **fails** |
| | winner (of 41) | 21 | 27 | +6 | ≥ −1 | ok |
| | server | 15 | 17 | +2 | ≥ −1 | ok |
| women | crossings explained | .727 | .833 | +.106 | ≥ −0.02 | ok |
| | serve from behind | .441 | .459 | +.018 | ≥ −0.02 | ok |
| | end matched | .351 | .378 | +.027 | ≥ −0.02 | ok |
| | one rally per point | .543 | .600 | +.057 | ≥ −0.02 | ok |
| | winner (of 41) | 17 | 18 | +1 | ≥ −1 | ok |

Gate lines: AC-3.0b, AC-3.0c, AC-3.5a and AC-3.5b pass on every clip, before and after. M3 round 7's serve from
behind (≥ 0.9) fails before and after on Orlando (.889 → .893) and Daytona (.689 → .761); women's is reported only.
**`pub_score`'s round 8 gate on Daytona: PASS → FAIL** (end matched .805 < .85; one per point .848 and dead after
pass).

**`pba run` as is** (no event pose), against the same path on the frozen detections:

| clip | crossings | serve from behind | end matched | one per point | winner | server |
|---|---|---|---|---|---|---|
| Orlando | .928 → .896 | .855 → .891 | — | — | — | — |
| Daytona | .833 → .908 | .689 → .778 | .854 → .732 | .879 → .818 | 25 → 27 | 15 → 17 |

The frozen detections through `pba run`'s path are `r1run`'s `pub_score` exactly (.854, .879, 25, 15).

### Which detection moves Daytona's rallies

Daytona's tables from the frozen detections with only one model's output replaced by this round's (`diag_run.py`, no
event pose, against the frozen detections through the same path):

| Daytona | end matched | one per point | winner | server | crossings | serve from behind |
|---|---|---|---|---|---|---|
| frozen (FP32, persons every frame) | .854 | .879 | 25 | 15 | .833 | .689 |
| persons every 3rd frame (TensorRT), balls frozen | .829 (−.025) | .788 (−.091) | 29 | 17 | .855 | .745 |
| balls and paddles TensorRT FP16, persons frozen | .756 (−.098) | .848 (−.031) | 27 | 15 | .859 | .714 |
| both (the re-detected run) | .732 (−.122) | .818 (−.061) | 27 | 17 | .908 | .778 |
| frozen + zero-mean jitter, seed 1 | .878 (+.024) | .909 (+.030) | 30 | 17 | .838 | .727 |
| frozen + zero-mean jitter, seed 2 | .878 (+.024) | .879 (0) | 24 | 14 | .840 | .682 |
| frozen + zero-mean jitter, seed 3 | .878 (+.024) | .818 (−.061) | 24 | 13 | .855 | .630 |

The jitter rows are a control for "any change of this size": each frozen ball moved by N(0, 0.5 px) per axis and its
confidence by N(0, 0.005), FP16's spread on Daytona without its bias (`diag_run.py jitter<seed>-nopose`). Ball flight
correct .974 → .948 / .887 / .967 (seed 2 fails the flight gates). So the rally figures swing by ±.03–.06 under noise
alone, but in the other direction for end matched (+.024 each time), while the real changes take it down .025–.122.

The objects model's change on Daytona is small: 99.2 % of the frozen confident balls (≥ 0.25) have a ball within 3 px,
confidence −0.0008 (median), paddles 98.9 %. Yet it moves four ends:

- 316–319 s and 475–476 s: two short rallies (3 s and 1 s) the frozen detections open at a serve are not opened, and
  their events go with them (no event outside a rally).
- 447–460 s: the rally ends at 454.5 s instead of 460.2 s.
- 823 s: the last bounce (823.0 s) is read as a hit, so the rally runs on to 827 s, past the point.

The persons change moves other points: it opens a rally at 468 s that the frozen run does not (the point 462–478 s
then has two), at 904 s it finds a serve by B2 where the frozen run's rally has no server, and two zero-length
inferred points move (865 s gone, 896.9 s added). Not judged on the video. Over the four variants, winner and server
rise, crossings and serve from behind rise, and end matched and one per point fall.

### Per event (Orlando, posed)

Of 1.1.1's 70 explained crossings, 13 are not explained now: 3 lose their hit (243, 747, 855 s); in the others a
bounce is read as a hit (254, 369 s), a bounce is missed or moves (120, 370, 440, 555, 617, 715 s), and one rally
(551 s) is not opened. Confident balls in those windows: the same frames within 1–2. New crossings explained elsewhere
bring the total to 68 of 74 (.919).

### Why the objects model moves at all (FP16)

The ladder's bar for half precision held on its segment (Daytona 300–360 s): 99.0 % of balls within 2 px. On
Orlando's same segment the FP16 engine keeps 97.2 % of FP32's confident balls within 3 px, with confidences 0.006
lower (median); over all of Orlando 97.1 %, −0.007 in every 6,000-frame chunk and every batch slot alike. Daytona over
its whole length: 99.2 %, −0.0008. The engine's agreement depends on the video; the runtime check (counts within
20 %, top confidence within 0.1 on 2 frames every 500) passes on both.

## Gates

- **QC's tests:** `test_m8` 15 / 15, `test_app` 13 / 13, `test_m7` 43 / 43, none skipped: on W in the whole suite
  below (`.venv`, Playwright pointed at the installed headless shell by the builder's `pw_shell` plugin, as earlier
  rounds) and on CI.
- **CI** (`ci.yml`, dispatched on `v2`), run 47641283480 on `143dbf5`: **passed**. Ruff check and format clean (260
  files), unit 833 passed and 2 skipped (698.6 s), QC acceptance 71 passed, none skipped (157.6 s). The two runs before
  it, on `efdd5b5` (47624182958) and `3af87a4` (47633511477), failed at ruff (I001 in `bench.py`) and never reached
  the tests; `143dbf5` fixed it.
- **Acceptance, whole suite on W** (`-n 6 --dist loadfile`, on `3af87a4`; `143dbf5` changes only an import's place and
  ruff's settings): **400 passed, 5 failed, 8 skipped**, 2,636 s. The 5 are test_m4's carried values, identical to
  round 1's (rally count 42 vs 43, rally winner 42 vs 43, two-bounce faults .889 vs .90, full games' final score .333
  vs .90, parity false alarms .167 vs .10). The 8 skipped are the 5 `[OWN]` tests, `train_ball.py` (M3b) and test_m2's
  two auto-mode cases. The run on `efdd5b5` gave the same counts and values (2,304 s).
- **Unit on W** (the fix's working tree, ended 16:14; committed as `3af87a4` at 16:30): **835 passed** (1,058 s). The
  run on `efdd5b5` had 833 passed and 1 failed: an app-server test's client socket aborted (WinError 10053); alone its
  file passed 20 / 20 and the test 5 times of 5 (console runs, no saved log). CI's unit run on `143dbf5` counts the
  same 835 (833 + 2 skipped).
- **Ruff** check and format clean on W at `143dbf5` (260 files; `runs/m8r2/ruff_final.log`). **Keys** OK: bench 193 / 250 lines, ingest 342 / 400 and 12 / 12
  keys, job + pdf 297 / 300, clips 499 / 500 (`qc/probes/m3/keys.py`).
- **Speed on W: analyze, the whole job and clips fail** (evidence (3), Question 111).
- **D-PUB:** the 21 tables are byte-identical on the frozen detections. With the new detections Daytona's `pub_score`
  round 8 gate fails, in the guard and in the job (Question 110). Every other D-PUB gate line is as in 1.1.1:
  AC-3.0b/c and AC-3.5a/b pass; round 7's serve from behind fails before and after.

## Not verified

- **(5) and the rented rows of (6):** no rented GPU. Question 107 (the owner's SSH access to a RunPod pod) has no answer
  yet, so no key was made and nothing ran off W.
- **The AV1 pipe off W.** On QC's Linux (ffmpeg 6.1, OpenCV's wheel without AV1) the copy rule re-encodes AV1 sources
  to H.264, so the pipe is not used there; where an ffmpeg converts differently, the first-frame check leaves the video
  to OpenCV. Only W's ffmpeg 7.1 (gyan, dav1d) was compared frame by frame.
- **NVENC off W.** Only a GTX 1650 Max-Q with driver 610.62 (8 sessions). Older GeForce drivers allow 3 or 5 sessions;
  2 workers open 4. The fallback to libx264 is unit-tested with a stubbed NVENC error, not on such a driver.
- **TensorRT off W.** The engines and their check against FP32 ran on TU117 only.
- **The D-PUB runs on the selection fix.** The three D-PUB sources are AV1 too and their runs were measured before
  `3af87a4`: the fix changes when a selection's last frame arrives, not its pixels (the unit tests compare them with
  a full read; evidence (3)'s two runs made byte-identical outputs), so their tables and figures stand without a
  re-run.
- **One run per code on W.** Each speed figure is one job; detection alone varied by 115 s over this round's three
  Daytona jobs, and the final run's clips and share took longer on the same output for a reason not traced.
