# Changelog

## 2.0.0 — 2026-12-11

Release 2.0.0 moves the product to a single machine-readable match state (`game_state.json`, SPEC v2.30, DECISIONS D49–D50), browser-drawn live overlays, interactive 2-D / 3-D rally replay, phone-ready reports, private expiring delivery links, single-rally clip reports, a verified model registry, and a persistent multi-job queue — while cutting post-detection CPU work by 4.5× and keeping 1.1.1's exact `quality` analysis tables unchanged (21 / 21 byte-identical on D-PUB).

### For coaches
- **Live overlay directly on the match video (`report.html`):** the report draws player rings, IDs, ball trail, bounce marks, and minimap live over one source film via canvas (`requestVideoFrameCallback`), with a visible legend (`#mark-legend`: quan sát / dự đoán / nội suy) and a **"Chỉ sự kiện tin cậy"** filter (`report.trust_p: 0.8`). Clicking rallies, the rally strip, or **"Xem lỗi"** seeks the single film immediately (works offline via `file://` and in `pba app`, zero network calls).
- **2-D and 3-D rally replay:** every rally in **Danh sách pha bóng** opens an interactive `#replay` dialog with a to-scale 2-D court view (always available) and a WebGL 3-D view (Three.js r149 MIT, loaded locally only when opened) with three camera presets (behind near baseline, behind far baseline, top-down), play/pause, scrubbing, and 0.5× / 1× / 2× speed.
- **Phone-ready report (AC-8.5):** responsive layout at 360 / 390 / 430 px with zero horizontal scroll, ≥ 44 px touch targets, inline and fullscreen video with overlay, and a light first view (`report.html` ~288 KB; fonts, state, video, and Three.js load after first paint).
- **Single-rally clips (AC-8.8):** drop a short single-rally clip (`--mode auto` or `rally`) to get a focused **"một pha bóng"** report (shot table, live overlay, technique, 2-D / 3-D replay) without requiring a serve setup, match score, or under-sampled `"3 điều cần sửa"`.
- **Private delivery link with automatic deletion (AC-8.6):** each completed match gets an unguessable 192-bit private link (`/s/<token>/`) scoped strictly to that match (report, PDF, offline package) with an expiry window (`app.link_hours: 72`). Clicking **"Tôi đã tải xong"** or reaching expiry deletes the entire match folder and writes one privacy-safe log line (no names, no tokens).

### For operators
- **Deferred offline rendering (`pba package DIR`):** `pba job` / `pba run` reaches `done` with tables, `game_state.json`, `report.html`, and `report.pdf` without blocking on rendered H.264 rally clips, `xem_ca_tran.mp4`, or `share/` clips (cutting Daytona post-detection CPU from 5,195 s to ~1,139 s, 4.56× faster, with keyframe-cluster AV1 decoding and single-pass pose + keyframes). Run `pba package DIR` when an offline zip / rendered film is needed (`status.json` tracks `package: {state, progress}`).
- **Persistent job queue (`app.workers`) & per-GPU lock:** `pba app` accepts new jobs while one runs, starts queued jobs in strict FIFO order up to `app.workers` (default `1`; `"auto"` reads the last `pba bench --streams`), isolates failing jobs, recovers cleanly across app restarts (`.pba_queue.json`), and serializes GPU detection across processes via `filelock`.
- **Model registry, licences & device preset:** `models/registry.json` records SHA-256 (= `MANIFEST.json`), role, input shape, precision, licence, and source for every weight; `pba doctor` displays licences and proposes `detect.profile` (`quality` by default unless local `pba bench` proved `fast` inside accuracy guards); `THIRD_PARTY.md` lists every shipped model, library, and font.
- **Evaluation harness (`pba eval`):** tier 0 (< 30 s unit suite) and tier 1 (cached D-PUB robustness & `flip_rate` against `qc/eval/dpub.json`, zero-noise identity control, inner loop ~140 s).
- **Note on decoder:** `rally.decoder: rules` stays the default (`detect.profile: quality`). An experimental soft decoder (WP1) was evaluated and parked as no-go on branch `r2-wp1-wip`.

## 1.1.1 — 2026-12-03

The printed report is the owner's prototype page for page, and no address in the browser shows the app's session
token (SPEC v2.26, DECISIONS D40); the analysis engine and the report on screen are those of 1.1.0. A match analysed
with 1.1.0 keeps its report until it is made again (`pba report <match folder>`, or `pba run`, which remakes only
the report); `trends.html` prints with the same type and titles.

### The report, printed
- The prototype's type: the cover title 66 pt, its subtitle 18.8, section titles 24, the running header 8.2, the long
  tables 9.4, the player cards' rows 8.6 (F-v2-76).
- Its pages: the fixes, "Điều đang làm tốt" and "Cách chọn 3 điều này" on one page; the four player cards on one page,
  a row on one line; "Cách đo" titled as a section; a section that goes on to another page opens it with its title
  again (the rally list, the data-quality table, the keyframes). The Daytona test match prints in 19 pages with the
  default targets, as the prototype.

### The app
- No token in the browser's address: the address the app opens (the one in its window, with `?t=`) answers with the
  same address without it and keeps the token in the browser's cookie; the library's links carry none (Answer 96). The
  API still takes the token only in its own header. The console window still shows the start address with its token
  (how to open the app when no browser started).

## 1.1.0 — 2026-12-01

The report on the owner's design (SPEC v2.25, DECISIONS D39), on screen and printed; the analysis engine is the one of
1.0.0. A match analysed with 1.0.0 makes its tables and everything after them again once on its next run (the run's
orchestration left the code the tables are keyed on, Answer 90); its detections are reused.

### The report
- The owner's design: a cover (the title, the video, the teams, the film, a court drawing, the contents), then Tóm tắt
  (the trust line first), 3 điều cần sửa (with "Cách chọn 3 điều này"), Điều đang làm tốt, Thẻ cầu thủ (with "Cách
  đo"), Vị trí đội hình, Cú đánh, Giao và trả giao, Bản đồ lỗi, Bóng bổng và tăng tốc, Bản đồ nhiệt, Danh sách pha
  bóng, Kỹ thuật (with its keyframes) and Chất lượng dữ liệu. Every section is open; nothing hides in a closed box.
- The prototype's colours, cards, bars, the rally strip "Diễn biến" and Open Sans (OFL, inlined: the report is still
  one file that opens offline); every text keeps WCAG AA contrast.
- Printing from Chrome ("Lưu dưới dạng PDF", "Đầu trang và chân trang" off; Edge has the same engine) gives 960 × 540 pt pages: the
  cover, then each section from a new page, long tables under their repeated header, "Báo cáo rematch Pick" and the
  page number on every page after the cover, the colours printed (also with "Đồ họa nền" off; measured with
  Chromium's own PDF printing, the dialogs themselves not tried).
- The numbers, the evidence links, the player and every check of 1.0.0 are unchanged; `trends.html` takes the same
  style.

### The app
- The report's colours and Open Sans (served from the program).
- The court step: one frame picker (the slider and "Dùng khung này"), the clicker and its loupe, the solved lines and
  "Dùng sân này"; no file box, frame list or review-page wording (F-v2-75). "Dùng sân này" needs the mean click error
  the run itself accepts, `calib.manual_max_mean_px` (6 px; Answer 88).
- The library row: "Clip chia sẻ:" then the links 1 … 5.
- The names typed in the app go to the match's `names.json`, which the report reads as the roster's names (Answer 87).
- `app.log` in the library: the start (the address without its token), the stop and every error, rotated at 1 MB; an
  error before the app serves keeps its window open; a second start finds the running app and says so (Answer 92).

### Other
- The run's orchestration moved to `pickleball_analysis/runner.py` (Answer 90). CI installs pypdf for the printed
  report's test.

## 1.0.0 — 2026-11-30

The first version for the club (SPEC v2.24, DECISIONS D38): a coach installs it once and analyses a match without a
terminal. The analysis engine's code is the one of M7 (unchanged in this release; its next round waits for the club's
own footage). The installer puts torch 2.6.0 (CUDA 12.4) under it, where M7's numbers were measured on torch 2.14.1
(CUDA 12.6): see Question 91 and the round's evidence. A match analysed before 1.0.0 makes its tables and everything
after them again on its next run (the code they are keyed on changed); its detections are reused.

### The app
- `pba app [--library DIR] [--port N] [--no-browser]`: a local web app in Vietnamese on 127.0.0.1 only (Host check, a
  random token per session, nothing served outside the library). **Thư viện trận** lists the matches with their
  report, film, share clips and folder; **Trận mới** takes the video, one frame, the court points clicked on it
  (solved and drawn back with their error before the long run) and optional names, then starts `pba run` in its own
  process, which goes on when the browser is closed; **Đang chạy** shows the stages, the elapsed time and an estimate
  from the last finished run. The desktop shortcut opened twice reuses the running app.
- `pba run` writes `run_progress.json` at every stage start and end (`needs_court` when it stops for the court), keeps
  Windows awake while it runs, and records the version in `run_summary.json` and `run_progress.json`.
- `pba doctor [--library DIR] [--json PATH]`: Python, the version, torch and the GPU, the GPU's temperature, ffmpeg and
  its H.264 encoder, every model of `models/MANIFEST.json` by SHA-256, free disk; exit 0 when nothing must be fixed.

### Installing
- `install.ps1` (Windows 10 / 11 x64; run again to update): `uv`, Python 3.10, torch 2.6.0 (CUDA 12.4 when `nvidia-smi`
  answers, else CPU), the pinned `requirements.lock`, the program (not editable), the models checked by SHA-256,
  ffmpeg, the desktop shortcut "Pickleball Analysis", then `pba doctor`.
- `pba --version` prints `pba 1.0.0`. A non-editable install finds `config/`, `models/` and `schemas/` next to its
  `.venv` (or in `$PBA_HOME`).
- `README.md` rewritten for the club (Vietnamese), `docs/USER_GUIDE_VI.md`; CI on pull requests to `main` (ruff, unit
  tests, QC's M7 and app acceptance tests on CPU torch).

### The report (after M7, round 3)
- A fix with no evidence moments links each rally at the rally's start (Answer 84).
- Share clips are drawn from the plain clip with the overlay's marks and a "Pha N" panel inside the window, no minimap
  (Answer 85).
- "Xem lỗi" plays a moment's overlay clip when there is one and names the fix in its title (F-v2-74).

### What it already did before 1.0.0
- `pba run VIDEO`: detection, tracking, the court, rallies and shots, the KPIs, technique, the rally clips, the film
  `xem_ca_tran.mp4`, `report.html` (3 fixes with their moments, strengths, trust, player cards), the share clips.
- `pba review`, `pba report`, `pba clips`, `pba share`, `pba trends`, `pba reanalyze`, `pba qc`.

### Licences
Code: MIT. The `ultralytics` library and its models (including the two shipped in `models/`) are AGPL-3.0: internal use
in the club; distribution is the owner's decision.
