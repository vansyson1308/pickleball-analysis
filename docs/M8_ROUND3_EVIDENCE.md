# M8 round 3 — evidence (builder, 2026-12-07)

**Hypothesis (ACCEPTANCE › M8 round 3, D47):** quality first. The default detection is the fastest profile whose output
holds every D-PUB guard bound against 1.1.1; round 2's detection stays as `fast`, opt-in, with its cost beside it. After
detection, the work that decodes the same video again and again is done once, with byte-identical output.

**Commits:** **A0** (`5867599`) Answers 108–109: engines in the user's cache, `bench.json` records the profile; **A**
(PENDING) `detect.profile`; **B** (PENDING) lossless speed after detection. No release, no pull request.

## What changed

### A0 — Answers 108–109 (SPEC v2.29)

- **Engines in the user's cache (Answer 109):** a TensorRT engine lives in `%LOCALAPPDATA%\pba\engines` (Windows) or
  `$XDG_CACHE_HOME`/`~/.cache` + `/pba/engines`, named by the weights' stem and SHA-256 (12), input shape, batch,
  precision and TensorRT version, its record beside it (weights and their SHA-256, TensorRT, Ultralytics, GPU name and
  UUID, shape, precision, engine SHA-256, build seconds). Any mismatch builds it again: other weights, TensorRT or
  Ultralytics, another GPU (its UUID), damaged engine bytes. The lock, the failed-build record and the scratch build
  folder are there too. An engine is built only on the machine, from a copy of weights that passed `verify_checkpoint`
  (the copy's SHA-256 checked again); nothing is shipped, copied or downloaded. AGENTS.md's model-load rule says so.
- **`bench.json` (Answer 108):** keeps `appearance_ms_per_frame` and `device`, adds `profile`.

### A — `detect.profile: quality | fast` (SPEC v2.29)

- `config/default.yaml`: `detect.profile: quality`, and `profiles:` with each profile's settings. `load_config` lays
  the named profile's settings over the defaults and under the user's own keys (file, then overrides): a key the user
  sets wins. An unknown profile name is refused. `persons:` and `objects:` may set their own `engine` and `half`
  (`detect/precision.py`'s `model_setting`: the section's key, else `detect`'s); a profile does.
- Without any profile's settings the detection is 1.1.1's: PyTorch, `detect.engine: pytorch`, persons on every frame
  (`persons.every: 1`).
- **quality** = PENDING (evidence 1). **fast** = round 2's settings: both models' FP16 engines, persons on every 3rd
  frame.
- Recorded: `run.json` (`profile`, `persons_every`), `run_summary.json` (`profile`), `bench.json` (`profile`, A0). The
  stage keys leave `profiles:` out (the chosen profile's settings are in the keys already), so editing an unused
  profile re-runs nothing.

### B — lossless speed after detection

- **B1 — the review page once.** `pba run` no longer writes the page after detection and again after its first tables
  and its reanalysis: once, after the reanalysis, with the keyframes (B4), or after the first tables when the run stops
  there for the court's points (the page is where they are marked; a first run's analyze writes it then, since the
  runner skips the tables stage after it). `pba analyze` and `pba reanalyze` alone still write it.
- **B2 — keyframe groups.** After detection a stage wants a few thousand frames, not the video. `io.decode`'s pipe reads
  a selection in groups, each from the keyframe at or before its first frame (`-ss` to that keyframe; the frames
  picked by their number from it), where round 2 decoded from the video's start up to each stage's last frame. Used on a
  constant-rate video once a group read from a seek gives, pixel for pixel, a read from the start's frames (checked
  once per video on the group from its second keyframe to its third, mid-GOP and the frame before the next keyframe
  included); else one read from the start, as before. PENDING: the group rule's skip (evidence 2).
- **B3 — NVDEC.** H.264 and HEVC sources go through the same pipe with `-hwaccel cuda` where the driver's NVDEC library
  and ffmpeg's `cuda` hwaccel are present, again only when the pipe's first frame is OpenCV's, pixel for pixel
  (NV12 repacked to the 4:2:0 planes OpenCV converts from). Detection keeps OpenCV for H.264 (unchanged).
- **B4 — one decode for the keyframes and the review page.** The reanalysis plans the page (its data, thumbnails and
  the court's frames) and the keyframes stage decodes the union of both passes' frames once, each picture written as
  its frame passes. A run resumed at the keyframes stage plans the page from the saved tables (the same page, byte for
  byte: unit test). Where the pipe does not read the video, each decodes its own, as before.
- **Not shared, and why:** pose runs before the reanalysis that decides the page's frames, so sharing its decode would
  hold thousands of frames; the clips decode each rally's span through ffmpeg's own conversion for the encoder (not
  OpenCV's pixels), a different stream from the analysis frames.
- **The pose model through TensorRT:** PENDING (evidence 2).

## Evidence

### (1) The profiles' candidates

#### On the ladder's segment, Daytona 300–360 s

`pba bench --start 300 --seconds 60` and `pba analyze --start 300 --end 360` per candidate (`runs/m8r3/seg.py`, a 180-s
cool-down before each), its detections against 1.1.1's (`runs/m7r4/final`) by round 2's `agree.py`. Persons: recall /
precision at IoU ≥ 0.5 (≥ 0.9); balls within 3 px (2 px gives the same in every row). The GPU held 90–91 °C at
900–960 MHz throughout. `fast`'s row overlaps a build the owner started on W at 23:41 (a Gradle daemon using up to
6.6 cores), so its seconds are not comparable; q0, q1 and q2 ran before it.

| candidate | persons | objects | persons ms | objects ms | appearance ms | decode fps | product fps | MHz, °C, GPU use | analyze s (detection s) | persons R / P (.5) | persons R / P (.9) | balls R / P (3 px) | mean px |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| q0 | PyTorch FP32 | PyTorch FP32 | 41.4 | 34.0 | 3.0 | 78.7 | **12.68** | 905, 90.4, 75 % | 600 (582) | 1 / 1 | 1 / 1 | 1 / 1 | 0 |
| q1 | TensorRT FP16 | PyTorch FP32 | 23.4 | 36.6 | 4.0 | 63.7 | **15.48** | 899, 90.9, 61 % | 423 (406) | .997 / .997 | .996 / .996 | 1 / 1 | 0 |
| q2 | TensorRT FP16 | TensorRT FP32 | 27.7 | 38.8 | 7.9 | 55.1 | **13.35** | 960, 91.1, 40 % | 462 (441) | .997 / .997 | .996 / .996 | 1 / 1 | 0 |
| fast | TensorRT FP16 every 3 | TensorRT FP16 | 13.3 | 44.8 | 12.9 | 54.1 | (13.85, loaded) | 920, 89.7, 24 % | (556 (482), loaded) | .982 / .983 | .965 / .965 | .991 / .990 | .205 |

- q0 reproduces 1.1.1's detections on the segment exactly (every box, IoU 1.0, 0 px).
- q1 and q2 share the persons engine: .997 of FP32's boxes at IoU ≥ 0.5 (Answer 110's ".997"). Both objects models in
  FP32 give 1.1.1's balls exactly. The FP32 engine is no faster than PyTorch FP32 on this GPU (38.8 vs 36.6 ms), so
  q2 is slower than q1.

#### On the three clips (the guard)

PENDING.

### (2) Each lossless change

PENDING.

### (3) The Daytona job in both profiles

PENDING.

### (4) The sizing table

PENDING.

## Guards

PENDING.

## Gates

PENDING.

## Not verified

PENDING.
