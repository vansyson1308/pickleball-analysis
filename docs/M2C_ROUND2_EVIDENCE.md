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
