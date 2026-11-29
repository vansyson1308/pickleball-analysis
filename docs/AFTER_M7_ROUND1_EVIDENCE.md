# After M7, round 1 — evidence (builder, 2026-11-29)

Hypothesis: a customer's video becomes the page and one film in one command that stops clearly when it needs a person
and never repeats the hours of detection; the film carries nothing a viewer could mistake for fact (no estimated
score, no trail across a gap).

Commits: A0 `7aab8cd`; A `c9cc01c`; two fixes found on the gate run's film and keys, `45d17d4` (the trail leaves out
the tracker's fill) and `07a93f0` (each stage keyed on its own code). Logs and scripts: `runs/r1run_logs/`,
`runs/r1dpub/` (not committed).

## A0 — D35 and Answer 79 (SPEC v2.22), `7aab8cd`

- `config/default.yaml`: `report.targets` without K20 (a comment keeps its target, its source and why it left);
  K12's row `strength: false`. `report_config` refuses a `strength` that is not true / false and a row's unknown key
  (a mistyped `strenght: false` would bring K12's 0 % back as a strength unsaid).
- "Điều đang làm tốt" (`sections.diem_manh`) ranks only rows without `strength: false`; the fixes are unchanged.
- `#trust` (`sections_maps.trust`): `data-total`, `data-clear` (no `identity_doubt`, `inferred`,
  `calibration_unlocked`, `uncertain_line_call`), `data-identity` (no `identity_doubt`, `low_identity_conf`), both
  numbers in words: "N / M pha đọc rõ sự kiện · nhận diện người chắc ở K / M pha". "Chất lượng dữ liệu" shows the
  same two rules per rally (columns "Sự kiện" rõ / "Người" chắc); its note says which column to look at.
- Fewer than three fixes: the hint counts the player KPIs that met their target and those under `min_n`.

D-PUB, read from each page (`runs/r1dpub/<clip>/report.html`, this round's `pba reanalyze` of the frozen runs; round
4's from `runs/m7r4/final`; `runs/r1dpub/compare.py`, log `compare.log`):

| Clip | Rallies | v2.21 "đọc rõ" | events read clearly | identity sure |
|---|---|---|---|---|
| Orlando | 60 | 6 | 36 | 8 |
| Daytona | 52 | 4 | 30 | 9 (one of them rally 52, inferred: Q81) |
| women | 35 | 4 | 28 | 5 |

| Clip | "3 điều cần sửa" round 4 → now | "Điều đang làm tốt" round 4 → now |
|---|---|---|
| Orlando | B1 K10 .40, A2 K20 .39, B2 K20 .46 → B1 K10 .40 (n 10), B2 K10 .30 (n 10), B1 K3 3.38 s (n 16) | B1, B2 K12 .019, A1 K12 .031 → A1 K1 serve in 1.0 (n 18), B1 K1 1.0 (n 11), B2 K6 .52 s (n 59) |
| Daytona | A1 K10 .70, B1 K10 .36, A2 K20 .41 → A1 K10 .70, B1 K10 .36, B2 K3 3.78 s (n 12) | A1, B1, B2 K12 0 → B2 K1 1.0 (n 12), A2 K6 .53 s (n 51), A1 K6 .64 s (n 51) |
| women | A1, B2, A2 K20 → **none**: the page says "8 chỉ số đạt mục tiêu, 28 chỉ số có dưới 10 lần đo" (of 4 players × 9 targets, only K12 and K6 reach `min_n`) | A1, A2, B1 K12 0 → B1 K6 .25 s, B2 K6 .37 s, A1 K6 .53 s |

New fixes QC has not judged: Orlando B2 K10 .30 (at exactly `min_n`) and B1 K3 3.38 s; Daytona B2 K3 3.78 s (QC's
customer run read the same player's K3 at 4.45 s, 3 of 5 moments a slow walk-in). The women's clip has no item left, so
the ≥ 2 / 3 eye check has nothing to judge there. The new strengths are K1 at 100 % (every serve decoded: `n_unknown`
0) and K6.

## A — the customer run in one command (SPEC v2.22), `c9cc01c` + `45d17d4` + `07a93f0`

- **`pba run`** (`stages.py`, `cli.py`): analyze → tables (only when the camera, roster, corrections, analysis config or
  code changed since) → pose --technique (posed afresh) → reanalyze → keyframes → clips → reel → report → qc. Each
  stage's seconds and a digest of its inputs (`keys`) go to `run_summary.json` {stages, total_s, video_s, status,
  this_run_s, keys, reused, qc_passed}; a stage made again makes again what reads it; each stage is keyed on its own
  code (clips: clips.py + overlay.py; reel: reel.py; report: html, sections, sections_maps, trends; tables: every
  other file and the scorer model). No lock: stop after the tables, exit 3, one Vietnamese message. Never detect twice:
  the detections' key is the video (size, first and last 4 MB) and the detection config; a folder holding another
  run's detections is refused; an analyze that failed after them keeps them.
- **`write_reel`** (`report/reel.py`): the overlay clips in rally order (ffmpeg concat, `inpoint 0`), the video copied,
  the audio alone re-encoded (Q82), +faststart; `xem_ca_tran.json` {video, chapters, duration_s, clips_index}. The
  page links `a#xem-ca-tran` before the first section and each rally row's chapter, only beside the clips the film was
  joined from.
- **Overlay**: the panel names the rally ("Pha N"), a score only where the owner corrected it ("Tỉ số (đã sửa)"); no
  decoded score, server or winner. The trail joins rows ≤ 3 frames and ≤ 150 px apart and leaves out the 2-D tracker's
  unfitted fill (`45d17d4`, Q83).

### The gate run: `pirates-daytona` from the raw file, `runs/r1run`

First run, without points: `pba run …\source.mp4 --out runs\r1run --roster …roster.json --config runs\stage\scorer.yaml`
→ exit 3 after analyze 9,152 s, the message (verbatim). This first run (`run1.log`) ran on the round's `pba run` code
before it was committed (A0 and A came after); the message is the same text at HEAD (`stages.needs_points`), and
`tests/unit/test_stages.py` covers the exit 3:

> Chưa khóa được sân: phần mềm chưa tự nhận ra các vạch sân trong video. Phần phát hiện đã lưu, lần chạy sau không
> phải làm lại. Bước tiếp: chạy pba review "runs\r1run", mở mục "0. Sân", bấm các điểm của sân, lưu points.json, rồi
> chạy: pba run "C:\Users\MSI\Documents\Pickleball\own\pub\pirates-daytona\source.mp4" --out "runs\r1run" --points
> points.json --roster "qc\fixtures\pub\pirates-daytona_roster.json" --config "runs\stage\scorer.yaml"

Then the same command with `--points qc/fixtures/pub/pirates-daytona_points.json`: the detections reused, every other
stage run, exit 0, the checks pass. Run twice: on commit A (`run3.log`), and again on the final
code (`run5.log`; the two fixes changed the code keys, so everything after the detections ran again). Seconds:

| Stage | QC's customer run (7 commands by hand) | `pba run`, commit A | `pba run`, final (`run_summary.json`) |
|---|---|---|---|
| analyze (detections) | 9,313 | 9,152 | 9,152 (reused) |
| tables (from the detections, with the points) | 719 | 300 | 256 |
| pose --technique | 764 | 806 | 977 |
| reanalyze | 220 | 219 | 276 |
| keyframes | 554 | 564 | 727 |
| clips | 636 | 675 | 813 |
| reel (the film) | (QC joined the clips by hand, 2) | 19 | 20 |
| report · qc | 2 · 12 | 2 · 12 | 2 · 13 |
| **total** | **12,220** (3 h 24 min) | **11,747** (3 h 16 min) | **12,236** (3 h 24 min) |
| after the detections | 2,907 | 2,596 | 3,086 |

`video_s` 932.1. The two `pba run` columns made identical tables; their spread after the detections (2,596 / 3,086 s,
+19 %) is not explained here: the GPU was nearly idle in both (4 % on average), the CPU 34 % against 43 % on average,
so the machine's load differed; those stages are CPU- and decode-bound (the pose stage decodes AV1 to crop the players).

- **The same as QC's seven commands:** on commit A's run, players, ball, contacts, events (570), rallies (52), shots
  (301), pose (15,097) and technique are value-identical to QC's customer run (`runs/stage/pirates-daytona`;
  `vs_stage.log`); `pub_score` .854 / .879, winner 25 / 41, as QC's.
- **Never twice:** a third run with the same command reused all nine stages in 1.8 s on commit A (`run4.log`), and in
  2.2 s wall on the final code (`run6.log`; `run_summary.json` keeps the final run's `this_run_s` 1.5).

### The film and the page

- **Film** `runs/r1run/xem_ca_tran.mp4`: **459.0 s (7:39)**, 52 chapters for the 52 rally clips, 162.3 MB, H.264
  copied, AAC; QC's hand join was 459.8 s.
- **No score on the video:** 11 sampled moments (seed 7, rallies 4, 5, 7, 10, 16, 21, 24, 26, 35, 38, 42, each at its
  widest trail gap; `filmcheck.py`, frames and a sheet in `runs/r1run_logs/filmcheck/`): the panel under the minimap
  reads "Pha N" only; the score at the top left is the broadcast's own.
- **No trail across a gap:** over the 52 clips (`trail_rules.py`, from the ball table), straight runs of trail over
  150 px through the tracker's fill: before this round 27 (in 20 rallies), with commit A's rule still 27 (the fill's
  rows are 1 frame and 45 px apart), with `45d17d4` **0**. Rally 16 at 2:03.7 (QC's example): commit A's film drew a
  410-px straight line across the court to a 0.10-confidence detection; the final film shows the ball's fitted arc
  only.
- **The page** (`runs/r1run/report.html`, QC's Playwright JS run by hand in the browser pane): at 1440 × 900 the three
  fixes end at 476 px, nothing hidden, width 1,425 px, 0 of 1,736 texts under AA contrast; at 390 × 844 the first fix
  ends at 550 px, nothing hidden in "3 điều cần sửa" and the cards, width 390. `a#xem-ca-tran` ("▶ Xem cả trận đã
  phân tích 7:39 · 52 pha nối liền, có lớp phủ…") ends at 182 px (1440) / 242 px (390), before the first section; 52
  rally rows link `xem_ca_tran.mp4#t=…`. Trust 30 / 52 events, 9 / 52 identity. Fixes A1 K10 .64 (n 11), B2 K3 4.45 s
  (n 10), B1 K10 .33 (n 12): QC's customer-run list. (Measured on commit A's page; the fixes changed no report code.)

## Measure only — where analyze's time goes (pirates-daytona, this PC)

The first run's analyze: 9,152 s for 55,869 frames (6.10 frames/s over the wall; `processed_fps` 6.27 over the
read-and-detect 8,905 s; QC's 9,313 s, 6.12 over 9,135 s). run.json's timers: persons
model 4,196 s (46 %), ball / paddle model 3,936 s (43 %), appearance descriptors 762 s (8 %), write 201 s, court 6 s,
the analysis itself 8 s (no lock: the tracking and events are the `tables` stage). Read-and-detect 8,905 s against the
detectors' 8,894 s: decoding, on its own prefetch thread, kept ahead and cost no wall time. Over those 2 h 32 min the
GPU sat at 92 °C (every quartile), its SM clock 737 MHz on average (quartiles 345 / 990 / 990), use 50 %, 22 W; the
CPU 59 % (this round's other work shared the machine: the D-PUB reanalyses, a trial run, reviews).

A 60-s segment (5:00–6:00, 3,596 frames) on the idle machine (`measure_analyze.py`, `.log`, `.json`):

| Step | frames/s | ms per frame (persons / objects / appearance) | GPU: MHz, °C, use |
|---|---|---|---|
| decode only, software (the product's FFmpeg AV1) | 59.8 | — | idle |
| decode only, Media Foundation hardware | 40.8 | — | 918, 84 °C, 27 % |
| detectors on 480 frames in memory (no decoding) | 15.6 | 33.9 / 27.4 / 3.0 | 1,018, 88 °C, 76 % |
| the product's path (software decode overlapping the detectors) | 10.9 | 48.5 / 39.0 / 3.4 | 762, 92 °C, 75 % |
| the same with hardware decoding | 6.9 | 70.7 / 50.3 / 3.4 | 582, 92 °C, 77 % |

- **Decoding does not bound analyze here.** Software AV1 decoding runs at real time (59.8 frames/s) on idle cores,
  about 4 times the detectors alone (15.6) and 5.5 times the product's path (10.9), and overlaps them.
- **Hardware decoding would save nothing on this PC.** It decodes slower (40.8 frames/s) and takes GPU time: the segment
  went 10.9 → 6.9 frames/s with it (37 % fewer frames a second, 328.9 → 524.4 s wall; part of that is the GPU being
  hotter on the later step).
- **The bound is the GPU at its thermal limit.** The same models take 64 ms a frame at about 1 GHz and 91 ms at 762 MHz
  (159 ms over the full run, 737 MHz on average, other work on the machine), in fp32 (fp16 is blocklisted on this
  GTX 1650). At the in-memory rate the whole video would take about 55,869 / 15.6 ≈ 3,600 s.
- QC's "17 % GPU busy, decoding-bound" is not what this PC showed: 50 % on average over the full run, 75 % on the
  segment. Nothing changed for speed (SPEC); the wins to test are cooling and the persons model (half of the time).
- Not in analyze but in every run: the review page's thumbnails (about 870 frames sought in the AV1 source) are part of
  the `tables` stage; they are cached, so later stages reuse them.

## The D-PUB guards

- `pba reanalyze` (+ `pba keyframes`) of the three frozen runs with round 4's pose and scorer (`runs/r1dpub`,
  `guard_run.py`): events, contacts, players, rallies, ball, shots, technique **byte-identical to M7 round 4, 21 / 21**.
- `pub_score` Daytona on that run: end matched .878, one per point .879, winner 21 / 41 — unchanged.
- Budgets (`keys.py` on `07a93f0`): clips 427 / 500, report 872 / 900 (3 `report:` keys), trends 150 / 300, technique 785 / 800,
  ball + event 1,750 / 1,750; OK.

## Tests (on the final code, `07a93f0`)

- Unit: **693 passed** (19 min 07 s).
- Acceptance, `-n 6 --dist loadfile`: **353 passed, 5 failed, 15 skipped** (49 min 03 s wall).
  - `test_m7`: 24 passed, 7 skipped (Playwright not installed on this PC, Answer 75), none failed.
  - The 5 failures are the carried `test_m4` ones with M7 round 4's values: rally count 42 / 43, winner 42 / 43,
    two-bounce .889, final scores [True, False, False] and .333, parity false alarm .167.
  - The other 8 skips are the `[OWN]` club-footage tests, M2's auto-mode ids and M3's `train_ball.py`, as before.
- `ruff check .` and `ruff format --check .`: clean.

## Not verified here

- QC's Playwright tests (7 skip on this PC, Answer 75): their checks were run by hand in the browser pane on the
  Daytona page (above), not on QC's fixture.
- The film by eye beyond the sampled frames; the score panel with an owner's correction on real footage (no score op).
- The trail with a frame stride over 3 on footage (by the code no trail is drawn, Q83).
- Not kept as files, only in this doc: the page measurements (QC's Playwright JS run by hand in the browser pane);
  rally 16's 410-px line (measured while fixing the trail, in `45d17d4`'s message; `trail_rules.log` keeps the counts);
  Q82's trial offsets (−0.78 s, −1.00 s, video from 0.779 s: ffprobe on the trial film, its folder since deleted).
