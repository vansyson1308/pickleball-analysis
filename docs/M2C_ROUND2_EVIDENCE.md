# M2c round 2 evidence (2026-11-11)

QC explicitly authorized two independent hypotheses and commits. No inference or downloads on the public clips; saved detection streams are unchanged.

## Part A: a manual camera must explain the clicks

The centred fit is retained for seven-point data it explains. With two off-ground points, a failed centred fit can refine the principal point under the existing weak prior. The solver and loaded calibration files recompute actual residuals and refuse mean residual above `calib.manual_max_mean_px = 6`. Both CLI refusal tests return 1 and leave every run file byte-identical, including tables and metadata; stale summaries cannot conceal a bad camera. Rescaled files use rescaled click coordinates and residuals.

AC-1.7 **2 failed / 3 passed -> 5 passed**. Focused calibration suite **52 passed** (AC-1.6, AC-1.7 and unit tests), Ruff PASS; JS **7 passed**. Cropped seven-point synthetic view: mean residual **12.35 -> 0.79 px**, mean worst-near error **0.85 -> 0.034 m**, mean worst-far error **3.20 -> 0.098 m** (worst seeds 0.066 / 0.195 m). Both centred and cropped nine-point views pass too. Existing own1 L5 **.653/.780** remains the Part B baseline; W 108k baseline **81.9 s**, 431,950 rows. Calibration changes do not touch identity code.

Panel 0 keeps the compact editing controls above the magnifier beside the court diagram in a sticky desktop inspector. Off-ground markers have separate diagram locations with leaders; numerical tests cover both orientations. The page distinguishes the ground preview from the camera solved during re-analysis, and lists the actual camera's principal point and residuals. **1536 x 680 browser layout, pointer interaction and downloads: not verified by builder** (the existing browser-inspection restriction remains). No screenshot or click/minute count is claimed.

Public runs: `C:/Users/MSI/Documents/Pickleball/own/pub/<id>/run`. Commands: `pba reanalyze <run> --points qc/fixtures/pub/<id>_points.json`, then `pba qc` and `pba review --no-open`. All three QC checks PASS. The 4 px acceptance target is the **mean**; individual residual warnings below remain visible.

Women proposal frame 156: near-side grey shirt/black shorts and blue shirt/light skirt; far-side white shirt/green shorts and black outfit. All four thumbnails and the full frame were inspected: **4/4 court players**, **15 review-needed**. No roster fixture exists for this clip.

| Video | Principal point before -> after (px) | Mean / max residual before -> after (px) | Status | Analyze s |
|---|---|---|---|---|
| pirates-orlando-men | (1056.8, 542.6) -> (1056.8, 542.6) | 2.01/5.71 -> 2.01/5.71 | manual | 43.7 |
| pirates-daytona | (1167.7, 682.5) -> (1167.7, 682.5) | 3.42/14.40 -> 3.42/14.40 | manual | 39.8 |
| pirates-women | (960.0, 540.0) -> (1190.6, 729.8) | 23.42/71.00 -> 3.25/11.42 | manual | 23.8 |

Per-point camera residuals (pixels):

| Video | Point | Before | After |
|---|---|---|---|
| pirates-orlando-men | `outer_bl` | 0.82 | 0.82 |
| pirates-orlando-men | `outer_br` | 0.61 | 0.61 |
| pirates-orlando-men | `nvz_left_bottom` | 2.22 | 2.22 |
| pirates-orlando-men | `nvz_right_bottom` | 5.71 | 5.71 |
| pirates-orlando-men | `center_bottom` | 1.00 | 1.00 |
| pirates-orlando-men | `center_bottom_nvz` | 3.35 | 3.35 |
| pirates-orlando-men | `post_top_right` | 1.41 | 1.41 |
| pirates-orlando-men | `outer_tl` | 0.99 | 0.99 |
| pirates-daytona | `outer_bl` | 0.90 | 0.90 |
| pirates-daytona | `outer_br` | 1.22 | 1.22 |
| pirates-daytona | `outer_tr` | 1.27 | 1.27 |
| pirates-daytona | `nvz_left_bottom` | 2.62 | 2.62 |
| pirates-daytona | `nvz_right_bottom` | 14.40 | 14.40 |
| pirates-daytona | `center_bottom` | 0.97 | 0.97 |
| pirates-daytona | `center_bottom_nvz` | 5.62 | 5.62 |
| pirates-daytona | `post_top_right` | 0.38 | 0.38 |
| pirates-women | `outer_bl` | 0.79 | 0.05 |
| pirates-women | `outer_br` | 71.00 | 0.85 |
| pirates-women | `nvz_left_bottom` | 1.57 | 1.28 |
| pirates-women | `nvz_right_bottom` | 1.19 | 4.01 |
| pirates-women | `post_top_left` | 21.47 | 3.99 |
| pirates-women | `post_top_right` | 35.68 | 11.42 |
| pirates-women | `center_bottom_nvz` | 32.20 | 1.14 |

Fixed streams (SHA256 before = after):

- pirates-orlando-men: `81d97c3dc089ce8d53b878b2f9bab36bb4a46503f8e57d73bea8e6a92954da99`
- pirates-daytona: `c903eace71bb894054bae3fa6df3661cbb9fdf5411310decde3d0b3c3a38ecc9`
- pirates-women: `d4ec934aadc60f17563d4154f8d6997e284f68d761bc15eebd1b4c54ab41b445`

Logs: `runs/m2c2-a-*-final.log`; structured measurements: `runs/m2c2/a-{before,after,synthetic-after}.json`. Prior run tables and metadata are preserved in `runs/m2c2/before/`.

## Part B: rows follow the identity

The automatic proposal still uses `play_side_m` / `play_back_m` (0.15 / 1.2 m). Output uses `row_margin_m` (2.1 / 3.0 m). Candidate search covers that area while retaining the existing wider continuation buffer behind the baseline; changing that buffer lost own1 tracklets before row emission. The height prior is packed as `[mean, sigma]`, matching the existing width and ground priors, so there are still **25 player keys**. Identity code is **1,023 / 1,050 lines**. Ground covariance lowers row confidence without removing assigned observations; the new unit check retains all 90 noisy rows and gives them lower confidence.

Before values below were measured afresh with Part A's cameras and QC's rosters. QC's earlier reference numbers used its reference calibration. Detection hashes and calibration are identical across the B comparison. The existing Orlando error is at frame 6084 / 101.5 s, in dead time; the labelled A1 has B2's id. No additional wrong-id labels appeared.

Own1 ledger L5: **.653/.780 -> .705/.812**, zero assignment warnings. `pba qc` PASS; repeat replay yields **16/16 byte-identical files** (seven CSV, seven Parquet, metrics, calibration). Women's final auto proposal is byte-equivalent to A's proposal (frame 156, the same four court players); **15 review-needed**, all invariants zero, QC PASS.

R16: **FAIL (0% behind-baseline rows) -> PASS**, R15/R15b PASS. Final full suite **475 passed, 159 skipped in 1,965.02 s**; smoke **57 passed, 3 skipped in 1,293.46 s**, including automatic and roster modes. All four I5 unit tests pass in the full suite. The skips are the existing milestone/data gates and the auto-mode roster-id checks; the fixed own1 stream is measured separately above. Ruff check/format PASS (156 files), keys probe PASS (25 keys / 1,023 identity lines), JS 7/7 PASS. Logs: `runs/m2c2-{full,smoke,js}-final.log`.

W scaling (`probe_scaling.py 108000`): initial baseline **81.9 s**. After both test jobs finished, a sequential comparison of the unchanged Part A commit `c81785c` and final Part B code measured **85.3 -> 84.8 s**, both **431,950 rows** and the same four ids: no slowdown in the paired run. The reference's Numba cache was warmed first with 600 frames; the final code's cache was already warm. All readings are reported rather than selecting the fastest baseline. The normalized L gate remains QC's measurement. Logs: `runs/m2c2-scale-{before,reference,after}-final.log`; harness: `runs/m2c2/scaling_pair.py`.

| Video | Identity correct/wrong/missing before -> after | All four / at least three before -> after | Invariants | Analyze seconds before -> after |
|---|---|---|---|---|
| pirates-orlando-men | 128/1/1 -> 129/1/0 | 0.594/0.937 -> 0.852/0.988 | 0 | 41.2 -> 43.2 |
| pirates-daytona | 51/0/4 -> 55/0/0 | 0.690/0.947 -> 0.904/0.995 | 0 | 40.2 -> 44.0 |

Gap seconds per id, over processed frames outside the QC timeline's insert/outro windows. Each missing processed frame contributes `frame_stride / fps_source` seconds; this is total absent-row time, not a claim that the detector saw that player in every missing frame. Denominators: Orlando **950.53 s**, Daytona **905.50 s**.

| Video | A1 before -> after | A2 | B1 | B2 |
|---|---|---|---|---|
| pirates-orlando-men | 158.01 -> 91.06 | 154.02 -> 115.83 | 209.79 -> 103.17 | 209.48 -> 98.10 |
| pirates-daytona | 111.51 -> 82.68 | 164.21 -> 57.74 | 205.59 -> 119.29 | 198.82 -> 112.86 |

Own1 SHA256 remains `283ac61d21e20f85e5138e8218ae53d380ca79a5d3a863e3e920cd9fc84319ab`. Public hashes match the Part A table. Logs: `runs/m2c2-b-{before,after}-<id>-{identity,coverage,qc,replay}-final.log`; own1 ledger and determinism: `runs/m2c2-own-*-final.log`.
