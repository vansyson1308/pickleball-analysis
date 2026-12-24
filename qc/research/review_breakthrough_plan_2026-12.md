# QC's review of the Antigravity plan "breakthrough_plan_2026-12" (QC, 2026-12-07; DECISIONS D48)

The plan (kept by the owner at `C:\Users\MSI\Documents\Pickleball\research\breakthrough_plan_2026-12.md`) recommends
keeping ~65 % of the repository and rebuilding three cores: a multi-frame heatmap ball tracker at 512 × 288, a learned
event spotter with soft probabilities into a global decoder (plus audio), and one decode pass with overlays drawn by the
browser; a venue data plan of 16–22 labelling hours; a venue PC with a 16 GB RTX card; six phases in 8–10 weeks.

## What QC verified

| Claim | Check | Result |
|---|---|---|
| The event model's first trees split on the binary `kind_paddle` / `kind_floor` | `events/scorer_model.json`, head 0 roots: features 0,0,0,0,0,1,0,1,1,0,1,1 | **true** |
| `setups()` / `relaxed()` are hard boolean gates on time bins | `events/point.py` 27–52, 97–107 (`deep & back & still`, ≥ 4 bins; `off or spread ≥ …`) | **true** |
| `point_anchors()` re-cuts the decoder's path with hard rules | `events/rally_decode.py` 275–320, 383 (`costs[1] < 0`, `np.inf`) | **true** |
| `pba run` has no event pose while QC's 1.1.1 baseline was posed | `pipeline.py` 115–121; M8 round 2 evidence | **true** — the customer's path was never the measured one (QC's miss) |
| TrackNetV5, TT4D and the tennis off-broadcast paper exist | arXiv 2512.02789, 2605.01234, 2610.38042 | exist; see the caveats |

## Where QC disagrees or adds a condition

1. **Every headline number of the new design is an estimate** (winner 88–94 %, 3–6 minutes per match, 8–10 weeks). None
   is measured on pickleball. TrackNetV5's F1 .9859 is on a badminton broadcast set; its abstract gives no frames/s.
   A pickleball of 5–15 px at 1080p is 1.3–4 px at 512 × 288: the ball tracker is a **bake-off with a fallback**
   (a court crop at native resolution, or the venue-tuned YOLO), not a replacement decided on paper.
2. **The cited tennis paper cuts the other way too:** supervised event detectors trained on broadcast footage fall on
   phone and court-level cameras; the label-free method keeps bounce F1 > 0.8 on three clips but times hits poorly.
   A learned spotter is right for one fixed venue and must be re-fitted per venue; that is a cost of scaling.
3. **Order.** The plan replaces the ball tracker first. The ball is not what fails today (flight correct .97–.99);
   events are (Daytona winner per point 21 / 41 on the frozen run, 25 / 41 on `r1run`; gate .85), and their fragility is what blocks the cheap speed (FP16, persons every 3rd frame).
   So: **robust events first** — once the decoder no longer breaks on a 0.5 px change, round 2's fast settings become
   usable and ≤ 3 × is within reach on a modern GPU with today's models. The ball tracker follows as a measured
   bake-off on venue footage.
4. **Test the central hypothesis before the rebuild**, on data we already have: continuous features instead of the
   binary kinds, training with detection noise, no hard re-cut — measured by a robustness gate on the frozen D-PUB
   detections. Days on the laptop's CPU, no GPU, no venue footage. D-PUB is used as a robustness bench only.
5. **No third-party video model on customers' footage** for now (it sends their video abroad to another company;
   D43's promise is that nothing is kept). Use it on consented R&D footage as a labelling aid only.
6. **One builder with a fast, fixed evaluation — not three parallel agents** on one laptop. The evaluation harness
   replaces QC's long written rounds; QC keeps the truth sets and the harness, which the builder may not edit.
7. **60–80 truth rallies** bound a 90 % winner rate only to about ± 7 points; the head-to-head with PB Vision needs
   ≥ 150 rallies before any public claim.
8. Hardware and camera prices and the per-GPU throughputs are unverified estimates; the 16 GB RTX-class venue PC is a
   safe choice under either architecture. Confirm 1080p60, manual shutter and audio on the camera's own data sheet before buying.
   DeepStream runs on Linux: the venue PC's system is a decision for the real-time phase.

## QC's own part in the slow loop (what changes)

QC wrote day-long rounds, gates tuned on three broadcast clips, line budgets and long evidence documents. From D48:
rounds of hours with one measurable exit; verdicts read from a harness in minutes (tier 0 < 30 s, tier 1 < 3 min, tier 2
at a phase's end); a robustness gate beside every accuracy number; no line budgets on new learned modules; D-PUB as a
regression and robustness bench, the venue's truth set as the measure once it exists; short round cards instead of long
ACCEPTANCE blocks.

## The staged plan (each stage ends in a go / no-go)

- **Stage 0 — now, laptop only (about a week):** park M8 round 3's unfinished work; the default detector settings back
  to 1.1.1's exact ones (`fast` opt-in); the evaluation harness with the robustness gate and today's baseline; then E1,
  the soft-decoder experiment; then overlays drawn by the page and one decode pass (if the owner accepts it).
  **Go** for the event rebuild if E1 brings the robustness deltas to ≤ 0.02 without losing accuracy.
- **Stage 1 — when the venue's consented footage and a GPU exist:** camera and audio check, calibration once, the venue
  truth set, `pba bench` on the real card, the ball bake-off.
- **Stage 2:** the event spotter on venue labels and audio, measured on the venue truth set; the head-to-head.
- **Stage 3:** speed and the 50-job queue; **Stage 4:** real time, per-rally results first.
