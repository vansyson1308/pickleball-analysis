# CURRENT archive — M8 round 2 (builder log and questions 107–111, verbatim as handed back in `49fa334`)

Archived by QC on 2026-12-06 with the M8 round-2 verdict (ACCEPTANCE M8 › "M8 round 2", DECISIONS D47); the answers:
ACCEPTANCE M8 › "Answers (Questions 107–111)".

## Builder log
_(M8 round 2 — builder writes here; M8 round 1's log and questions 99–106: [`archive/CURRENT_m8_round1_2026-12-05.md`](archive/CURRENT_m8_round1_2026-12-05.md))_

**M8 round 2 (D44–D46), 2026-12-06: not complete. The speed gates and Daytona's rally guard fail; Questions 107,
110 and 111 wait on you.** Evidence: [`M8_ROUND2_EVIDENCE.md`](M8_ROUND2_EVIDENCE.md).
- **Commits:** A0 `c3f3b3e` (Answers 99–106), A `d79cd05` (`pba bench`, `--streams`), B `562a56c` (ladder; TensorRT FP16
  and persons every 3rd frame by default), `74799bb` (AV1 read through ffmpeg's dav1d, the same pixels), C `efdd5b5`
  (clips on NVENC, one decode per rally, 2 rallies at once), `3af87a4` (a selection ends at its last wanted frame:
  74799bb's pipe held it to the video's end), `143dbf5` (ruff's import order as on CI), and the docs.
- **(1) Ladder** (Daytona 300–360 s): 14.72 → **36.85** frames/s (S6 TensorRT 27.00, S1 k3 20.40; S2, S3, S5 rejected).
  **(4) Bench:** 1 stream 14.72 → 36.85, 4 streams 11.55 → 28.43 aggregate.
- **(3) Daytona job** (AV1 copied, QC's points, W idle), final code: **3,621 s = 3.89 ×** the video (before the fix
  3,882 s, 4.17 ×; round 1: 6.4 ×). The two runs' tables, clips, share clips, keyframes and thumbnails are
  byte-identical.
  - Gates: analyze 2,300 (≤ 2,254), the job (≤ 3,262), clips 370 (≤ 283): **all fail**. Detection runs 30.94 frames/s
    over the whole video (the bench, 36.85). Reading the AV1 again after detection: ≈ 257 s (estimate). Question 111.
- **The job's `pub_score`:** .732 / .758 / 24 / 16. `r1run`: .854 / .879 / 25 / 15; round 1's job: .829 / .788 / 27 / 17.
  The job's detections are byte-identical to the guard's re-detection, so the ingest now changes nothing. The fall
  is the detection defaults' (Question 110).
- **(2) 16 videos through the new ingest:** 3 ok, 11 warn, 2 fail (round 1: 1 / 3 / 12); 15 copied, 1 re-encoded (HDR);
  663 s (round 1: 4,077 s). `stable` came out as Answer 103's table predicted. jarry-singles-fence's court drops 6 → 3
  of 8 on the AV1's own pixels (6 again on an H.264 re-encode).
- **(5) and the rented rows of (6):** not measured, Question 107 unanswered. **(6)** W's row, CPU and memory per stage.
- **Gates:** QC test_m8 15 / 15, test_app 13 / 13, test_m7 43 / 43, none skipped, on W and on CI. CI on `143dbf5`
  passed (ruff, unit 833 + 2 skipped, QC 71 / 71); on `efdd5b5` and `3af87a4` it had failed at ruff. On W: acceptance
  400 passed, 5 failed (the carried test_m4 values, identical), 8 skipped, 2,636 s; unit 835 passed; ruff, keys OK.
- **Questions 108 and 109:** my default kept until answered.

## Questions 107–111 (verbatim)
107. **The rented GPU for evidence (5) (D46) — the owner's step.** I need SSH to one RunPod pod: RTX 4090 (or RTX PRO 4000
   Blackwell / L4), a PyTorch CUDA 12.x Ubuntu template, ≥ 60 GB disk, "SSH over exposed TCP" on. (a) Your OK to make an
   ed25519 key pair on W for this job only (kept in `%USERPROFILE%\.ssh\`, never in the repo, deleted after the round);
   you add its public key to the pod (RunPod › Settings › SSH keys, or the pod's `PUBLIC_KEY`). (b) The pod's SSH command
   (`ssh root@<ip> -p <port>`). I install with the repo's Linux path, copy Daytona's source and QC's points (no account
   key or token on the pod or in the repo), run `pba bench --streams 1` / `8` and the Daytona job, record the machine,
   driver and price per hour, then stop the pod. Until then A, B, C and evidence (1)–(4) go ahead; (5) and the rented
   rows of (6) wait for it.
108. **`bench.json` keeps two keys beyond API_CONTRACT (round 2 A).** `appearance_ms_per_frame` (the colour descriptors
   of each player box, CPU, not a model, so not a `models` row: QC's test wants `{"objects"}` alone when persons come
   from the objects model) and `device` (`cuda:0` / `cpu`). The sizing needs the first (CPU per frame beside the GPU).
   (a) keep both, the contract lists them; (b) drop them. I keep (a) until you answer.
109. **TensorRT engines are loaded without `safety.verify_checkpoint` (round 2 B).** AGENTS.md has every model load go
   through it, but an engine is not a pickle: Ultralytics reads a JSON header and hands the rest to TensorRT. What is
   trusted instead (`detect/engine.py`):
   - The engine is built on the machine from weights that passed `verify_checkpoint`.
   - Its record beside it holds the weights' SHA-256, TensorRT, the GPU, the shape and the engine's own SHA-256. An
     engine whose bytes or record differ is rebuilt, never loaded.

   The record sits in the same folder as the engine, so it proves the file is intact, not where it came from: anyone who
   can write `models/` can replace both. That is the same power they already have over the `.pt` files, minus the pickle scan.

   (a) Accept this, with the rule in AGENTS.md amended to "every checkpoint". (b) Keep the engines out of `models/`, in
   a per-user cache. (c) Something else. I keep (a) in place until you answer.
110. **Daytona's rally guard fails with the new detection defaults (round 2 B); the trade-off is yours.** Evidence:
   `M8_ROUND2_EVIDENCE.md › Guards`.
   - **Like for like** (each re-detected run posed as round 4's were, then reanalyzed with the same points, roster and
     `scorer.yaml`), against 1.1.1: Orlando and women stay within every bound. M3 round 7's serve from behind
     (≥ 0.9) fails on Orlando and Daytona before and after, as on 1.1.1. Daytona fails end matched .878 → .805
     (−.073) and one rally per point .879 → .848 (−.031), so `pub_score`'s round 8 gate goes PASS → FAIL. Its other
     figures rise: winner 21 → 27, server 15 → 17, crossings +.027, serve from behind +.072.
   - **Both changes move Daytona's ends, each alone** (no event pose, against the frozen detections on the same
     path): persons every 3rd frame through TensorRT −.025 / −.091; the FP16 objects engine −.098 / −.031. The
     persons' two parts (every 3rd frame, the FP16 engine) were not measured apart. The objects engine keeps 99.2 % of
     Daytona's confident balls within 3 px (confidence −0.0008). Zero-mean jitter of that size on the frozen balls
     (three seeds): end matched +.024 every time, one per point +.030 / 0 / −.061, winner 30 / 24 / 24, server
     17 / 14 / 13, ball flight .974 → .948 / .887 / .967. The engine's four moved ends: two short rallies (3 s, 1 s)
     the frozen detections open at a serve and the new ones do not, a rally that ends 5.7 s early, and a last bounce
     read as a hit. Not judged on the video.
   - **The guard as written mixes two things.** `pba run` makes no event pose (only the technique's), while 1.1.1's
     runs were posed with `pba pose`. On the same path as `pba run`, the frozen detections give Orlando crossings
     .928 (not .933) and Daytona `r1run`'s .854 / .879. I report both; the table above is the posed one.

   What each choice costs on W (analyze gate 2,254 s). The ladder's fps are on the 60-s segment; the analyze times for
   (b) and (c) are estimates, scaled by evidence (3)'s job on the final code (30.94 frames/s over the whole video
   against the segment's 36.85, and its 494.5 s of analyze outside detection):
   - (a) Keep the defaults (persons every 3rd frame, TensorRT FP16; 36.85 fps). Daytona's rally guard fails as above,
     and analyze as measured is 2,300.4 s, over the gate too (Question 111).
   - (b) Persons on every frame, TensorRT FP16 for both (27.0 fps on the segment, analyze ≈ 2,960 s). The objects
     engine alone still moves Daytona's ends −.098.
   - (c) The objects model in FP32 as frozen; persons through the FP16 engine on every frame (.997 / .996 of FP32's
     boxes on the segment; its effect on Daytona's rally figures not measured). 18–20.5 fps on the segment
     (16.9 + 29–36 + 2.6 ms per frame), analyze ≈ 3,750–4,200 s.
   - (d) A tolerance for a detector change set from the jitter spread above. The rally decoder was developed on these
     exact frozen detections (M3 rounds 7–8). The jitter moved end matched +.024 on every seed, while the real change
     is −.073 posed and −.122 on `pba run`'s path: a tolerance from that spread would not cover it.

   Until you answer, the committed code is (a): B's defaults stay, and the speed gates are measured with them
   (evidence 3).
111. **The three speed gates fail on W (evidence 3); how to proceed is yours.** `pba job` on Daytona's full source
   (AV1 copied, QC's points, no override, W idle) on the final code `3af87a4` (before the fix in brackets), against
   the gate:
   - analyze 2,300.4 s (2,398.8; ≤ 2,254);
   - the whole job 3,620.9 s, **3.89 ×** the video (3,882.3, 4.17 ×; ≤ 3,262 s, 3.5 ×);
   - clips 370.2 s (350.4; ≤ 283).

   Round 1's job took ≈ 5,941 s (6.4 ×). Where the rest goes:
   - **Detection runs at 30.94 frames/s over 30 minutes, 16 % below the 60-s bench's 36.85**, at about the same
     clocks (990 vs 1,037 MHz, 90 °C; W's GPU is thermally bound). Over this round's three Daytona jobs detection took
     1,769–1,885 s: a 115-s spread, more than analyze's miss (+46 s).
   - **Reading the copied AV1 after detection costs an estimated ≈ 257 s net** that round 1's H.264 seeks did not
     (≈ 594 s before the fix): pose +66 s and keyframes +38 s (runs with different detections and code, not measured
     read times); the review's three passes ≈ 154 + 45 s against round 1's ≈ 47 s. `write_review` runs after analyze
     (2 passes: the rallies' frames ≈ 70 s, the court frames ≈ 83 s, to the last frame) and again after reanalyze
     (1 pass). Each pass decodes the video on the CPU to its last wanted frame (this GPU's NVDEC has no AV1).
   - **A selection often held its last frame until the video's end** (my bug in 74799bb, found by the review). Fixed
     in `3af87a4` (`-frames:v`). The job took 261 s less, on byte-identical tables, clips and thumbnails, but not all
     of it is the fix: the stages that read frames took ≈ 340 s less, detection (code unchanged) 79 s less, and
     others ≈ 160 s more. No gate's outcome changes.
   - **clips is CPU-bound:** 6.1 cores busy; C took it from 571 to 350 s. In the final run clips and share took longer
     on byte-identical output (share 211.6 s against 134.6, with 50 % more CPU-seconds); the cause was not traced.

   Choices, none built:
   - (a) In `pba run` / `pba job`, write the review once, after reanalyze (and at the court stop, exit 3), not after
     analyze too. analyze ≈ 2,147 s, a 107-s margin, within detection's run-to-run spread. Both passes (≈ 153 s) move
     to reanalyze and replace its own (≈ 45 s), so the job saves ≈ 45–115 s (the upper end if the rallies' and court
     frames share one pass): ≈ 3,505–3,575 s, still over 3,262. The review page would not exist until reanalyze.
   - (b) Treat W, a thermally bound laptop GTX 1650, as below the job and clips gates. Set W's bounds from this
     measurement, and hold ≤ 3 × on the deployment hardware (Question 107's pod).
   - (c) Another speed round:
     - the pose model through TensorRT (run.json's pose 181.5 s, its AV1 reads included);
     - frame reads that do not decode the whole AV1 for a few frames (seeks per GOP: Daytona's 169 keyframes are
       3.0–7.0 s apart, so 300 scattered frames cost about as much as one pass);
     - the share clips (135–212 s) after the job's "done".

     Each needs measuring.

   I keep the code as committed until you answer. Question 110's choice also moves analyze: persons on every frame
   is 27 frames/s on the segment.
