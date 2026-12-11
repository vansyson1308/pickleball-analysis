# Mission R2 Results — Release 2.0.0

**Branch:** `v2` (from QC `c1eb7a4`, DECISIONS D50) · **Builder:** Antigravity · **Date:** 2026-12-11
**Verification on W (GTX 1650 Max-Q 4 GB, i5-11400H, Python 3.10.6):** `pba 2.0.0`, **947 / 947 tests passed (0 skipped)** — `tests/unit` 861 / 861, `tests/acceptance/test_r2.py` 14 / 14, `test_m7.py` 43 / 43, `test_app.py` 13 / 13, `test_m8.py` 16 / 16; `pba eval --tier 0` 339 / 339 (18–22 s); `ruff 0.17.4` check & format clean (277 files); `qc/probes/m3/keys.py` OK; `pba doctor` exit 0 (`proposed_profile: quality`); wheel (`pickleball_analysis-2.0.0-py3-none-any.whl`) 31 / 31 non-Python assets accounted for in `THIRD_PARTY.md`. `runs/eval_cache/` size: **1,032 MB** (18 `.zpkl`, kept per Rule 9).

---

## 1. Evaluation Table — Before / After (`pba eval --tier 1`, `qc/eval/dpub.json`)

Tier-1 inner loop runs in **139.9 s** (< 3 min) from `runs/eval_cache/` (`--full` rebuild: 908.3 s). Zero-noise `control` is exact identity (`control_identical = true`, **0 flips** on all 3 clips; F-v2-79 closed). With shipped default `rally.decoder: rules`, D-PUB tables remain **21 / 21 byte-identical** to `runs/m7r4/final` (`r1run` reference).

| Decoder / run | Orlando max `flip_rate` (flips) | Daytona max `flip_rate` (flips) | Women max `flip_rate` (flips) | Daytona `end_m` / `1/pt` / `win` / `srv` | Women `end_m` / `win` | Orlando `cross` | Verdict |
|---|---:|---:|---:|---|---|---|---|
| **WP0 baseline & 2.0.0 shipped (`rules`)** | **.623** (116) | **.519** (88) | **.941** (106) | **.854** (35/41) / **.879** (29/33) / **25/41** / **15/22** | .324 / 15/36 | .927 | **kept (default)** |
| WP1 Attempt 1 (`soft`, poly2 LR + single Viterbi) | .433 | .549 | .719 (278 total) | .805 / — / 23/41 / — | — / 17/36 | .987 | `no_go` |
| WP1 Attempt 2 (`soft`, linear LR, 2-D features) | .492 | .578 | .846 (316 total) | .756 / — / 17/41 / — | — | .987 | `no_go` |
| WP1 Attempt 3 (`soft`, 0.25 s grid Viterbi) | .481 | .681 | .891 (299 total) | — | — | — | `no_go` (parked) |

Per-perturbation WP0 / 2.0.0 `flip_rate` (`control / j1 / j2 / j3 / m8r2_fast`): Orlando `0 / .475 / .459 / .623 / .344`; Daytona `0 / .481 / .327 / .365 / .519` (max |Δ| `.122 / .061`); women `0 / .765 / .618 / .794 / .941` (310 flips total).

---

## 2. Daytona 2.0.0 Release Job — End-to-End on W (`detect.profile: quality`)

`pba job` on `pirates-daytona/source.mp4` (932.1 s, 1080p59.94 AV1, 55,869 frames) with QC's 8 court points, default config, no overrides (`runs/r2_wp10_daytona_job`, watched with `runs/m8r2/run_job.py`).

| Stage | M8 r2 `3af87a4` (`fast`) wall / CPU-s / peak MB | WP3 stored-det job (`quality`) wall / CPU-s / peak MB | **2.0.0 release job (`quality`) wall / CPU-s / peak MB** |
|---|---:|---:|---:|
| `ingest` (AV1 copy) | 28.2 s / 84.6 / 1,393 | — (reused) | **26.2 s / 71.9 / 1,401** |
| `analyze` (GPU) | 2,300.4 s / 4,713.4 / 4,462 | — (reused) | **10,506.5 s / 12,281.7 / 4,084**\* |
| `pose` | 236.2 s / 1,230.6 / 4,378 | 209.4 s / 1,073.6 / 2,720 | **269.0 s / 1,452.9 / 2,266** |
| `reanalyze` | 329.0 s / 626.5 / 4,524 | 32.1 s / 31.3 / 2,720 | **28.4 s / 28.3 / 1,949** |
| `state` (`game_state.json`) | — | 1.7 s / 2.0 / 1,617 | **2.1 s / 2.0 / 1,617** |
| `keyframes` | 86.8 s / 604.2 / 4,009 | 9.7 s / 9.1 / 1,637 | **9.8 s / 8.5 / 1,637** |
| `clips` (index only in 2.0) | 370.2 s / 2,256.4 / 5,705 | 1.2 s / 1.0 / 1,654 | **1.0 s / 1.0 / 1,654** |
| `reel` / `share` | 253.5 s / 467.2 / 4,709 | deferred (`pba package`) | **deferred (`pba package`)** |
| `report` + `qc` | (in `reel` row) | 14.7 s / 14.9 / 1,666 | **17.1 s / 16.9 / 1,666** |
| `printing` (19-page PDF) | 9.7 s / 10.6 / 2,044 | 6.1 s / 6.1 / 1,004 | **4.7 s / 9.7 / 1,004** |
| **Post-detection total** | **1,285.4 s / 5,195.5 / 5,705** | **274.9 s / 1,138.7 / 2,720** | **332.1 s / 1,519.3 / 2,266** |
| **Whole job** | **3,620.9 s / 9,998 / 5,705** | — | **10,870.0 s / 13,872.9 / 4,084** |

\*During `analyze`, W's laptop GTX 1650 Max-Q hit **92.0 °C** and throttled to **300 MHz** median (20.9 W, 85% util, `n = 1,016` samples) vs 990 MHz in M8 r2 (`read_and_detect` 10,134 s: persons 5,752 s + objects 4,091 s + appearance 287 s; tables 235 s; write 135 s). Post-detection CPU fell **3.42×** even while throttled (**4.56×** at normal clock in WP3: 1,138.7 ≤ 1,300 CPU-s gate), and peak RAM dropped by **1.62 GB** (5,705 → 4,084 MB).
**Release-job outputs & accuracy:** `status = done`, `qc.json` `passed = True` (0 fails), `report.html` = **287,856 bytes** (< 900 KB), `game_state.json` = **7.73 MB** (8.09 KB/s), `report.pdf` = **19 pages** (1.81 MB), `outputs.json` has `film: null, share: [], package: null`. `pub_score.py` on the fresh 2.0.0 detections: **end matched 35 / 41 (0.854), one/pt 29 / 33 (0.879), dead after 3 (0.07), winner 26 / 41 (0.634), server 15 / 22 (0.682) → round-8 gate PASS.**

---

## 3. What Shipped (WP0, WP2–WP10)

- **WP0 (`8cdc759`) — Eval Harness:** zero-noise identity (`perturb_frames`/`perturb_players` delta-from-clean, `copy=True` for pandas 3), `ruff==0.17.4` pinned, `qc/eval/dpub.json` loader, `control` gate (exit 3), hashed `runs/eval_cache/`, schema v2 + `flip_rate`.
- **WP2 (`368d083`) — `game_state.json`:** `pickleball_analysis/state.py`, `pba state RUN`, `report.trust_p: 0.8`, `state` stage, `outputs.json` keys (`game_state`, `source`, `package`).
- **WP3 (`9d5a61f`) — Live State Overlay & Deferred Package:** `report/state_player.{py,js,css}` (`window.pba`, `#state-stage`, `#mark-legend` o/p/i, `button#trusted-only`, canvas + minimap, `requestVideoFrameCallback`, fullscreen overlay, `file://` via `game_state.js`); instant `clips/index.json` time ranges; `pba package DIR` (`status.json` `package: {state, progress}`); keyframe-cluster AV1 decode (50.2% frames decoded, 0.0 pixel diff), shared pose+keyframes decode pass, fast `reanalyze_technique_dir`.
- **WP4 (`c0624b6`) — 2-D & 3-D Rally Replay:** `report/replay.{py,js,css}` (`#replay`, `window.pba.openReplay(rally_id)`), 2-D court to scale always + WebGL 3-D via vendored Three.js r149 MIT (lazy-loaded on open), 3 cameras (`near`/`far`/`top`), play/pause/scrub/0.5×/1×/2×.
- **WP5 (`9e9bdec`) — Phone Report (AC-8.5):** WOFF2 fonts externalised to `out/fonts/` (Daytona `report.html` 527 → 288 KB), zero horizontal overflow at 360/390/430 px, ≥ 44×44 px touch targets, pseudo-fullscreen overlay fallback.
- **WP6 (`c92bbf1`) — Private Expiring Link (AC-8.6):** `app.link_hours: 72`, `app/links.py`, 192-bit token `/s/<token>/` scoped to one job, Vietnamese 403 page without token leak, `"Tôi đã tải xong"` & background reaper delete entire job folder with one privacy-safe line in `app.log`.
- **WP7 (`a75996f`) — Single Rally Report (AC-8.8):** `clip_mode: auto | match | rally`, mid-rally fallback without serve setup, `"một pha bóng"` report with shot table/overlay/technique/replay, no match score, no under-sampled `"3 điều cần sửa"`.
- **WP8 (`84e3c6d`) — Model Registry & Preset:** `models/registry.json` (4 models matching `MANIFEST.json` SHA-256), `registry.py`, licences & `proposed_profile` in `pba doctor`, complete `THIRD_PARTY.md`.
- **WP9 (`7de9306`) — Persistent Job Queue & GPU Lock:** `app.workers: 1` (`1 | int | "auto"` from bench), `queue.py` (`.pba_queue.json`, strict FIFO, failure isolation, restart recovery, per-GPU `filelock` in `stages.py:analyze`), wired into `pba app`.
- **WP10 — Release 2.0.0:** version bump, `CHANGELOG.md`, `README.md`, `docs/USER_GUIDE_VI.md`, `ci.yml` (+`test_r2.py`), end-to-end Daytona release job, this report.

---

## 4. What Was Parked and Why

- **WP1 — Soft Event Decoder (`fd013af`; WIP on `origin/r2-wp1-wip` `5d27e74`):** parked as **NO-GO** after 3 named attempts. None reached Partial (`≤ 0.5×` WP0 `flip_rate`) without hurting accuracy.
  - **Root cause (ablation on WP0 cache):** `players`-only jitter caused only 1–3 flips (`0.016–0.058`), whereas `contacts`-only jitter caused 25–28 flips (`0.459–0.765`) because **1 px ball jitter drops 7–12% of upstream `contacts` rows and flips `kind` on 8–10%**, and `outcome.py` amplifies single contact/bounce changes via `next_floor` and server-chain propagation (`winner_flip_same_end`: 134/299 flips in Attempt 3). Fixing stability belongs upstream (multi-frame ball tracking / learned contact spotting on venue footage) and in probabilistic outcome scoring — not another downstream rule/Viterbi decoder on brittle 1-frame contacts.
- **WPX — Ball Bake-Off (stretch):** not started; WP10 release candidate completed first per mission priority.

---

## 5. What Needs the Venue's Footage (Stage 1) & Next Dependencies

1. **D-VENUE ground truth (2–3 fixed-camera matches):** required before touching event/outcome accuracy (`AC-4.4` point winner, `AC-4.5` rally edges), calibrating `K20` (F-v2-72), and running the upstream ball/contact bake-off (TrackNet/WASB/tiles vs current YOLO).
2. **Deployment GPU benchmark (`AC-8.4` ≤ 3× turnaround & 50-job sizing):** W's GTX 1650 Max-Q is thermally capped (300–990 MHz); run `pba bench --streams` and `pba job` on a desktop RTX 4070 / L4 / rented pod to validate `quality` and `fast` profiles and size `app.workers: auto`.
3. **Venue camera & real-time milestones:** `AC-8.7` clickless court lock per fixed court, `AC-8.9` head-to-head blind test vs PB Vision, and online live / per-rally streaming pipeline.
4. **GitHub CLI auth (operator action):** `gh` keyring token on W is expired (`gh auth status` failed), so CI dispatch on `v2` and opening PR `v2 → main` (unmerged) require running `gh auth login` (or opening the PR in GitHub web UI after this push).
