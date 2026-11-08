# Owner decisions (binding for builder and QC)

Decisions by the owner (Anh Sơn). They override older text anywhere in `docs/`. Date = when decided.
Builder and QC may propose changes in `docs/CURRENT.md › Questions`; only the owner changes this file.

| # | Date | Decision | Consequence in the project |
|---|---|---|---|
| D1 | 2026-11-08 | **Purpose**: high-performance sport. The tool must give the coach data to raise athlete performance, including **technique correction** down to small details, not only match statistics. | M6 (pose/technique) stays in scope with realistic limits per camera (SPEC §5.8). Report = numbers **and** clips (D6). |
| D2 | 2026-11-08 | **Semi-automatic identity, Bepro-style.** The detector finds the people; before the first serve a person assigns A1/A2/B1/B2 to the detected boxes (and tags a substitute when he comes on). When tracking breaks, a person corrects it (reassign / swap / redraw a box). The product must automate as much as the technology allows so the manual part is as small as possible. | SPEC §5.4 v2: `Roster` input, `roster_proposal.json` (auto proposal, one click to confirm), `pba review` + `corrections.json`, `pba reanalyze --corrections`. Fully automatic mode remains the default when no roster is given. ACCEPTANCE v2 AC-2.1/2.4/2.5. |
| D3 | 2026-11-08 | **Input footage**: everything is set up before recording; in practically all recorded matches only the 4 athletes stand on the court. Confusing other people is a rare case. | The automatic coach/bystander scenario families of 2026-11-07 are retired (archived). Only 14 frozen regression families remain (test_m2_regression.py). |
| D4 | 2026-11-08 | **Training sessions and matches matter equally**; the system works on recorded video of either. | Drills (players behind the baseline, 3-player drills, no scoring) must not crash and must still track; rally/score logic is optional for drills (`--no-score`). |
| D5 | 2026-11-08 | **Camera**: the club will mount the camera at ~4 m height, frame only the analysed court, normal pickleball-hall lighting, GoPro-class or corner-mounted camera. | CAMERA_SETUP v2. Low-camera (1.48 m) scenarios are no longer acceptance targets. own1 stays as an interim smoke clip only. |
| D6 | 2026-11-08 | **Coach wants both clips and a full dashboard** after a match: heatmaps, errors by shot, rally/smash counts — a complete set of indicators that help raise performance. | M7 delivers rally list with clickable clips first (M7-lite), then the full dashboard. KPI set = the 8 MVP KPIs first, then the rest of §7 (SPEC §7 v2). |
| D7 | 2026-11-08 | **Audio is recorded** normally; who serves first is **not** important to the owner. | `first_server_team` is auto-detected from the first serve (hitter's team) and may be corrected in review. Audio onset detection is an optional M3 aid for hit timing. |
| D8 | 2026-11-08 | **Handedness per player is wanted.** | `RosterEntry.handedness`; forehand/backhand side in shots and technique (M6). |
| D9 | 2026-11-08 | **Reference products**: build something like PB Vision / SwingVision plus everything above. Owner has not used them. | QC runs PB Vision on one club clip as an external baseline for the report (QC_PROTOCOL §6) — informational, not a gate. |
| D10 | 2026-11-08 | **Usage**: whatever video is uploaded in a week gets analysed. | Processing time budget: ≤ 3× video duration on the owner's Windows GPU (AC-7.4); batch CLI, no server. |
| D11 | 2026-11-08 | **Full automation vs semi-automatic**: fully automatic where the technology allows, otherwise the D2 workflow. | Every manual step must have an automatic proposal; the review tool only confirms/corrects. QC counts the manual actions per match (QC_PROTOCOL §4) and reports the trend. |
| D12 | 2026-11-07 | A substitute gets his own team id (`A3`, …); the player he replaced keeps his rows and id, also when he rotates back in. | SPEC §5.4; regression family R11. |
| D13 | 2026-11-08 | Builder is now **Codex** (OpenAI) working from `AGENTS.md`; QC is Claude. Branch `v2`. | Process rules in AGENTS.md and ACCEPTANCE v2 §Process. |

## Not decided yet (owner to answer when relevant)
- Second camera (side view at the net post) for technique and 3-D accuracy: after v1 (SPEC §5.8 states what one camera cannot judge).
- Whether drills without a ball/score need any report beyond positions and heatmaps.
