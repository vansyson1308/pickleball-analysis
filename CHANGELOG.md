# Changelog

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
