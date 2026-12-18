# metric3d — MAGE + WildTrack3D, written from the papers; MoGe-2 as the depth model

Neither paper has released code (checked 2026-12-18). `pickleball_analysis/metric3d/` re-implements the
equations below from the text alone; no code or weights were copied. Neither arXiv page states a licence for the
paper; equations and algorithms are not copyrightable, the text is not reproduced here.

* **MAGE** — "Metric Agentic Geometry Estimation using Accidental Rulers", arXiv:2612.17342.
* **WildTrack3D** — "Metric 3D Tracking in the Wild", arXiv:2612.12963.

Every line marks its source: **[paper §/Eq.]** is stated in the paper, **[ours]** is a choice made here because the
paper is silent.

## 1. Scale from rulers (MAGE) — `metric3d/rulers.py`

| Item | Formula / rule | Source |
|---|---|---|
| Model | measurement y_i (px or relative units) and metric size x_i: x_i = s·y_i, one global s, no shift; θ = log s | [MAGE §3] |
| Posterior | p(θ \| Y) ∝ p0(θ) · Π_i q_i(θ + log y_i), p0 uniform | [MAGE Eq. 1] |
| Estimate | θ* = argmax_θ Σ_i log q_i(θ + log y_i) | [MAGE Eq. 2, S2] |
| Known size | log x ~ Student-t(log L, λ0², ν0); several variants → equal-weight mixture | [MAGE Eq. 3] |
| λ0, ν0 | 0.01, 3 | [ours] |
| Known distribution | log x ~ N(log L, σ²) | [MAGE Eq. 4] |
| Sample-based | μ = mean log L_j, ν = M − 1, λ² = (M+1)/(M(M−1)) Σ(log L_j − μ)² | [MAGE Eq. 5] |
| Measurement noise | 0.08 in quadrature + endpoint term √2·σ_px/ℓ, σ_px = 1 px | [MAGE App. A.1] |
| Noise per ruler | a hand-clicked segment has no model error: meas_noise = 0, σ_px = 2 px (same click error as `two_point`) | [ours] |
| Proposals | c_i = log L_i − log y_i (sample-based: μ_i − log y_i) | [MAGE App. A.1] |
| Outliers | RANSAC over the proposals, inlier ratio 1.1, only with ≥ 4 measurements (else keep all) | [MAGE App. A.1] |
| "inlier ratio 1.1" | \|c_i − c_j\| ≤ log 1.1; every proposal is a hypothesis (deterministic); most inliers wins, ties → smallest spread | [ours] |
| Repeated views | measurements of one track → geometric mean | [MAGE App. A.1] |
| Optimiser | 6,001-point log grid, then golden-section | [MAGE App. A.1] |
| Grid span | ± 3 decades around the median proposal (the paper's 10⁻³…10³ assumes relative depth ≈ 1; px are not) | [ours] |
| Quality | posterior std of θ (fine grid around θ*) | [MAGE §4 / Fig. 7: variance as the acceptance signal] |
| Segment check | object points project onto the segment within [−0.15 y, 1.15 y] (`segment_spans_object`) | [MAGE Eq. S1] |

## 2. Metric 3-D tracking pieces (WildTrack3D)

| Item | Formula / rule | Source |
|---|---|---|
| Depth anchor | log z_t = log z̄_t + δ_t; z̄_t = median metric depth in the mask eroded by 1 px; c_t = z_t K⁻¹[u_t, v_t, 1]ᵀ (`lift.depth_anchor_center`) | [WT3D §2.4, Eq. 4] |
| Depth source | the paper uses LingBot-Depth (not released, no weights). `lift.plane_depth` gives the exact depth of a calibrated plane (ground, court) instead; δ_t is an input (0 = visible surface) | [ours] |
| Pseudo-label smoother | Kalman + Rauch–Tung–Striebel backward pass, constant-velocity centre, log-space size; d² > 16 → measurement noise × d²/16 (not rejected) (`smooth.rts_smooth`) | [WT3D §3] |
| Process noise | white acceleration, spectral density q per dimension; dimensions filtered independently; first state = first measurement, zero velocity, wide velocity prior | [ours] |
| Centre jitter | RMS of centre acceleration over 3 consecutive frames / box diagonal; acceleration = c[t+1] − 2c[t] + c[t−1] (per frame²) | [WT3D Tab. 3 text]; second difference [ours] |
| Relative motion | (1/N′) Σ_{k∈{1,2,4}} Σ_t ‖Δᵏp_t − Δᵏp*_t‖₁ (`temporal.relative_motion_error`) | [WT3D Eq. 6] |

Not implemented: the learned parts (MAGE's agent and amortized network, Eqs. 6–7; WildTrack3D's tracker, 3-D head
and memory, Eqs. 1–3, 5) — they need the authors' models and training data.

## 3. Use here: the calibration's scale audit (`calib/scale_check.py`)

The court lines fix the metric scale. The players are independent rulers: each player's standing height, read
through the calibrated camera (box top on the vertical plane through the tracked foot point, as
`technique.body.plane_heights`), should be a human stature. One lognormal ruler per player (MAGE Eq. 4), RANSAC with
≥ 4 players, MAP ratio (true / calibrated metres) and its posterior std go to `metrics.json › calibration ›
scale_check`: `ratio`, `rel_std`, `n_players`, `outliers`, `standing_height_m`, `consistent`. Config `scale_check`:
stature prior 1.72 m, log spread 0.06, standing height = 90th percentile of a player's box heights, ≥ 30 boxed frames,
`consistent = false` when the ratio is further than max(10 %, 2 std) from 1 — all **[ours]**, the paper has no human
prior. Diagnostic only: no table, KPI or flag changes.

## 4. Numbers

**Measured here (synthetic, unit tests `tests/unit/test_metric3d.py`):** on the synthetic pipeline (4 players drawn as
1.75 m boxes, exact camera) the audit reads standing heights 1.75 ± 0.02 m, ratio 1.72 / 1.75 within 1 %, rel. std
≈ 3 %, consistent; boxes 30 % taller than the camera allows → ratio ≈ 0.76, consistent = false.

The same module in vansyson1308/athletics-tracking (`scripts/metric3d_synthetic.py`, seed 2026): scale error with the
athlete-height ruler alone median 3.42 % (p95 9.89 %) → with 3 extra rulers 0.28 % (p95 0.82 %); a ruler 25 % wrong
rejected 500 / 500; robust RTS smoother RMSE 10.1 → 2.7 cm on noisy tracks with 4 % outliers.

**Reported by the authors (their data, not reproduced here):** MAGE monocular AbsRel 10.88 vs MoGe-2 14.36; on
agent-accepted inputs AbsRel 6.60 (images), 6.03 (video). WildTrack3D 3-D AUC 37.4 vs 26.6 for depth lifting (seen
categories), 49.0 vs 30.5 (unseen).

Not measured on D-PUB yet (no local footage here). Next: read `scale_check` on the D-PUB clips; a clip whose ratio
is inconsistent points at a calibration to re-check.

## 5. A real metric depth model: the camera audit (`calib/depth_check.py`, `metric3d/depth.py`)

**Model [ours]:** MoGe-2 ViT-S "normal" (Microsoft, arXiv:2507.02546), code and weights MIT, official ONNX
`microsoft/moge-2-vits-normal-onnx` on Hugging Face. Chosen over Depth Anything V2 Small (Apache-2.0 but relative
depth only) and Depth Anything V2 Base/Large metric (CC-BY-NC). It gives metric points, its own intrinsics and a
validity mask from one frame; its focal/shift post-processing is ported to numpy (`metric3d/depth.py`, onnxruntime
only, no torch). The authors report AbsRel 14.36 — the error MAGE then corrects. Same module as
vansyson1308/athletics-tracking (its D-051).

**Use:** the court calibration solves focal, pose and height from one plane, where focal and tilt trade off. MoGe-2
reads the same frame independently:

1. Every court line in view is a MAGE ruler: pixel ends from the calibrated projection, true length from the court,
   measured length = its 3-D length in the reconstruction (Eqs. 1–3, App. A.1 noise). Posterior → correction `s`.
2. Least-squares plane through the reconstruction at a court grid (worst 20 % dropped once) **[ours]**.
3. Depth readings: camera height = `s` × plane distance, pitch = angle between optical axis and plane, focal from
   MoGe-2's intrinsics. Compared with the calibrated camera: `consistent = false` when height is off by more than
   10 %, focal 15 %, pitch 3° (config `depth_check`) **[ours]**.

Written to `metrics.json › calibration › depth_check` (`depth_correction_s`, `rel_std`, `n_rulers`, `outliers`,
`calibrated`, `depth`, `off`, `consistent`, `frame`). Opt-in: `depth_check.enabled: true`, `pip install -e .[depth]`;
weights download once (sha256-pinned in a sidecar) or `depth_check.model_path`. Any failure gives
`{"ok": false, "reason": ...}`. Diagnostic only: no table, KPI or flag changes.

**Measured here (synthetic, `tests/unit/test_depth_check.py`):** an exact rendering of the court plane with every
length 30 % too large (MoGe-2's error, 9 court lines in view): `s` = 0.778 (true 0.769), camera height 5.06 m
(true 5.00), pitch 21.49° (true 21.49°), consistent. A calibration with focal 10 % too long reads height 4.44 m →
flagged; 25 % too long → height and focal flagged. Not measured with the real weights yet (Hugging Face was not
reachable from the build session); next: run it on the D-PUB clips.
