# M2c measurement details (2026-11-11)

Hypothesis: calibration is a confirmed input. Saved detections are reused unchanged; no public-video inference or downloads.

## Validation

AC-1.6: **5 failing tests before -> 5 passing after**. Full pytest: **465 passed, 159 skipped** in 1,675.03 s (27:55); smoke set: **56 passed, 3 skipped** in 866.31 s (14:26), including R15/R15b. Skips are the existing later-milestone, at-spec OWN and auto-mode roster checks; no tests were weakened or edited. Real-footage checks below were run separately on the fixed streams.

Ruff check/format PASS (153 files); JS tests **6/6 PASS** and generated-page script syntax PASS. Keys **25/25**, identity **1,019/1,050**, unchanged. QC-owned paths untouched. Logs: `runs/m2c-{full,smoke,focused,js}-final.log`; before gates: `runs/m2c-gates-before-final.log`.

## QC point seeds: per-point residuals (pixels)

| Point | pirates-orlando-men | pirates-daytona |
|---|---:|---:|
| `outer_bl` | 0.82 | 0.90 |
| `outer_br` | 0.61 | 1.22 |
| `nvz_left_bottom` | 2.22 | 2.62 |
| `nvz_right_bottom` | 5.71 | 14.40 |
| `center_bottom` | 1.00 | 0.97 |
| `center_bottom_nvz` | 3.35 | 5.62 |
| `post_top_right` | 1.41 | 0.38 |
| `outer_tl` | 0.99 | - |
| `outer_tr` | - | 1.27 |

Orlando mean/max: **2.01 / 5.71 px**; Daytona: **3.42 / 14.40 px**. Both warn about `nvz_right_bottom`. These are approximate QC seeds, not signed-off ground truth; QC will refine clicks in panel 0.

## Fixed streams

| Video | Detection stream SHA256 |
|---|---|
| pirates-women | `d4ec934aadc60f17563d4154f8d6997e284f68d761bc15eebd1b4c54ab41b445` |
| pirates-orlando-men | `81d97c3dc089ce8d53b878b2f9bab36bb4a46503f8e57d73bea8e6a92954da99` |
| pirates-daytona | `c903eace71bb894054bae3fa6df3661cbb9fdf5411310decde3d0b3c3a38ecc9` |

Sources, frames and thumbnails remain outside Git. Prior result tables/metadata are preserved in `runs/m2c/pub-before/`; the old uncalibrated women's roster proposal is retained in its run's `uncalibrated/` folder.

## Windows scaling

108,000-frame probe, 431,950 rows throughout: initial **75.5 -> 79.1 s**; exported reference's first run **101.6 s** included Numba compilation (not a fair comparison), then current **84.2 s**. Warmed same-session pair: reference `1605a90` **79.4 s**, working tree **77.0 s**. No identity implementation or thresholds changed. QC measures normalized L timing.

## Panel 0 self-test

Pure JS tests cover homography preview with missing corners, mirrored-label rejection, subpixel magnifier coordinate mapping at desktop/mobile display sizes, and degeneracy. Python tests cover source-resolution caching, failed-run behavior, early warnings, manual replay persistence and per-point diagnostics.

Browser rendering, pointer interaction, downloads, file-video seeking and console errors: **not verified by builder** (local-file browser inspection restriction). This is separate from the numerical/image checks; no manual click/minute count is claimed.

Own1 image check: `runs/m2c/own1-calibration-overlay.png`, source 1276x718, frame 300. The exported panel polyline coordinates match the stored camera projection exactly (max difference 0 px); the visible sidelines, baselines, NVZ and centre lines were inspected and align. This artifact is a numerical/image check, **not a browser screenshot**.

D-PUB proposal images inspected after replay: Orlando frame 142 selects the near-side red/grey pair and far-side pink/white pair; Daytona frame 154 selects the near-side red/black-white pair and far-side light-grey/dark-grey pair. Both select **4/4 main-court players**. This does not certify identities throughout the videos. `pba qc`: both manual runs PASS, women FAIL as required. All three detection SHA256 values remain unchanged.

## Own1 and D-BCAST

Own1 fixed-stream L5 remains **.653/.780**, status **manual**, `pba qc` PASS. Two identical replays produced **16/16 byte-identical files** (seven CSV, seven Parquet, metrics and calibration). Detection SHA256 remains `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`.

D-BCAST uses different test windows: the AC-1.3 0–10 s sample is **locked** (six acceptable samples); the AC-0.2 0–2 s CLI clip is **unlocked** (two acceptable samples) and retains analysis output. Evidence is in `runs/m2c/pytest-final/test_ac_1_3_broadcast_reprojec0/bcast/metrics.json` and `runs/m2c/pytest-final/cli0/run/metrics.json`.
