# Third-Party Models, Libraries, and Assets

Every model weight, vendored frontend asset, font, and Python runtime dependency shipped with or required by `pickleball-analysis` is listed below with its licence and source.

## 1. Machine-Learning Model Weights (`models/registry.json`)

All checkpoint hashes are verified by `pickleball_analysis/safety.py:verify_checkpoint` against `models/MANIFEST.json`.

| File | Role | Input | Precision | Licence | Source |
|---|---|---|---|---|---|
| `models/court_best.pt` | `court` (14 keypoints) | `[640]` | `fp32` | Ultralytics AGPL-3.0 (commercial licence required for closed-source distribution, DECISIONS D47) | Upstream Pickleball-Analysis-System |
| `models/ball,person,paddle.pt` | `objects` (ball, person, paddle) | `[1280]` | `fp32` | Ultralytics AGPL-3.0 (commercial licence required for closed-source distribution, DECISIONS D47) | Upstream Pickleball-Analysis-System |
| `models/pretrained/yolo26s.pt` | `persons` (COCO person) | `[960]` | `fp32` | Ultralytics AGPL-3.0 (commercial licence required for closed-source distribution, DECISIONS D47) | `https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26s.pt` |
| `models/pretrained/yolo26s-pose.pt` | `pose` (COCO-17 pose) | `[320]` | `fp32` | Ultralytics AGPL-3.0 (commercial licence required for closed-source distribution, DECISIONS D47) | `https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26s-pose.pt` |

## 2. Vendored Frontend Libraries & Assets (in wheel)

| File | Component | Licence | Source |
|---|---|---|---|
| `pickleball_analysis/report/three.min.js` | Three.js r149 (3-D rally replay, loaded dynamically on open) | MIT (`pickleball_analysis/report/THREE_LICENSE.txt`) | `https://github.com/mrdoob/three.js` (`three@0.149.0`) |
| `pickleball_analysis/report/fonts/open-sans-*.woff2` | Open Sans 400/600/700/800 (latin, latin-ext, vietnamese subsets) | SIL Open Font License 1.1 (OFL-1.1) | `@fontsource/open-sans` (Google Fonts / Steve Matteson) |
| `pickleball_analysis/report/fonts/noto-sans-mono-*.woff2` | Noto Sans Mono 400/600 (latin, vietnamese subsets) | SIL Open Font License 1.1 (OFL-1.1) | `@fontsource/noto-sans-mono` (Google Fonts) |

## 3. Python Runtime Dependencies (`pyproject.toml`)

| Package | Licence | Purpose |
|---|---|---|
| `numpy` | BSD-3-Clause | Array and numeric computation |
| `numba` | BSD-2-Clause | JIT-compiled ball flight ODE integration |
| `scipy` | BSD-3-Clause | Camera optimization, Kalman/RTS smoothing, signal processing |
| `opencv-python` | MIT (OpenCV Apache-2.0; bundled FFmpeg LGPL-2.1+) | Video decoding, image geometry, rendering |
| `pandas` | BSD-3-Clause | Tabular match data and KPI aggregation |
| `pyarrow` | Apache-2.0 | Parquet serialization |
| `PyYAML` | MIT | Configuration loading |
| `jsonschema` | MIT | Contract validation |
| `ultralytics` | AGPL-3.0 (commercial licence available) | YOLO court, object, person, and pose inference |
| `psutil` | BSD-3-Clause | Process liveness and resource monitoring |
| `filelock` | Unlicense | Cross-process lock for TensorRT engine builds and GPU queue |
| `playwright` | Apache-2.0 | Headless Chromium/Edge PDF rendering (`pba print`) |

## 4. Optional & System Tools

| Tool / Extra | Licence | Purpose |
|---|---|---|
| `ffmpeg` / `ffprobe` (system PATH) | LGPL-2.1+ / GPL-2.0+ (depending on host build, e.g. Gyan.FFmpeg with libx264) | Video ingest, AV1 decoding (dav1d BSD-2-Clause), offline packaging (`pba package`) |
| `tensorrt-cu12` (optional `[tensorrt]` extra) | NVIDIA Software License Agreement | Optional TensorRT FP16/FP32 engine acceleration |
| `onnx` (optional `[tensorrt]` extra) | Apache-2.0 | ONNX export for local TensorRT engine builds |
| `customtkinter`, `pillow`, `yt-dlp` (optional `[gui]` / `[pub]` extras) | MIT / HPND / Unlicense | Legacy desktop GUI and public test clip fetcher |
| `pytest`, `pytest-xdist`, `ruff`, `hypothesis` (`[dev]` extra) | MIT / MPL-2.0 | Test and lint toolchain |
