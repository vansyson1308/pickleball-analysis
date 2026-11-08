# M2 handover (QC, 2026-11-08)

The owner paused the current builder after round 17 and will bring in a new one. This note is the starting point for that builder. Read it first, then `docs/STATUS.md` (Open QC findings, round-17 review) and the round-17 Builder log on branch `m2-redesign`.

## 1. Where the project stands

| Milestone | State |
|---|---|
| M0 Foundation | PASS, merged |
| M1 Calibration | PASS, merged (AC-1.4 interim on own1) |
| M2 Players (doubles identity) | **not passed after 17 rounds**; work on branch `m2-redesign` @ `ad00b52` (not merged) |
| M3 Ball / 3-D / events, M5 Metrics, M6 Pose, M7 Report | not started |
| M4 | only the ScoreEngine (merged early, 82/82 unit tests) |

Everything after M2 depends on M2: player positions and identities feed metrics, shots and the report.

## 2. M2 numbers, then and now

The real-footage reference is own1: 6 min 20 s of club doubles from a phone at 1.48 m height. The ground truth is in `qc/fixtures/own/own1_gt.json`. Saved detections are re-analysed, so all runs below see the same input.

| code | own1_a all-4 / ids | own1_b all-4 / ids | synthetic end_change@8 | notes |
|---|---|---|---|---|
| round 5, `9098077` (old "roster" design) | **0.942 / 4** | **0.972 / 4** | — | best real-data result; failed held-out synthetic scenarios (rounds 5–6) |
| round 16, `134af83` | 0.821 / 4 | 0.747 / 4 | 0.7447 / 5 switches | layered redesign |
| **round 17 default, `ad00b52`** | **0.821 / 4** | **0.747 / 4** | **0.7447 / 5 switches** | identical to round 16 (QC re-measured) |
| round 17, `l2_loose_insert: true` | 0.891 / 4 | 0.862 / 4 | 0.7451 | breaks the sweep's hidden family (3 scenes) and the I5 hidden-12 test |
| round 17, loose + `l3_chains: true` | 0.905 / **7** | 0.862 / **7** | — | too many ids |

Targets: own1 all-4 ≥ 0.942 / 0.972 with 4 ids; end_change@8 ≥ 0.891 with ≤ 4 switches; P2 calibration gates; sweep at 100 % of decidable scenes; all tests green; probe_lowcam; probe_scaling ≤ 60 s. The complete list is in `docs/ACCEPTANCE.md` and the STATUS findings.

Round 17 at its default meets:
- ruff;
- the 2 px and crossings@8 panel lines;
- maxside 2;
- own1 4 / 4 ids;
- S3;
- P2 short gaps;
- probe_scaling (58.5 s at 108k frames, QC).

It does not meet:
- own1 coverage;
- end_change@8;
- P2 long gaps (motion 0.379 against null 0.246; ordering 11 / 15, binomial p 0.056);
- the sweep (598 / 616 = 97.1 %, builder-measured; QC spot-checked the hidden family);
- probe_lowcam (A1 1440 / 1800 rows at y −0.3);
- the full pytest: 6 failed, 478 passed, 157 skipped. The failing tests are `test_end_change_keeps_every_identity_whatever_the_noise_seed[same-lane-1.75-s42]`, `test_cut_box_foot_point_is_unbiased_on_every_camera[standard / high]`, `test_motion_lr_orders_the_true_continuation_first[0.05 / 0.25]` and `test_identity_follows_players_through_an_end_change`.

## 3. Pipeline map (code on `m2-redesign`)

```
FrameDetections → candidates.py (area filter, cut-box feet, ground covariances)
  → L1 tracklets.py   online, short, pure; pieces < l1_confirm_s (0.5 s) are "loose"
  → L2 persons.py     global min-cost path cover; edge_cost / _meet / link_terms; applr.py, motion.py, linkprior.py
  → L3 roles.py       joint Viterbi over 1 s bins, entry cost min(l3_min_stint_s, T/2)·(1−θ)/2 = 3.5
  → L4 ids.py         greedy id assignment (team convention, substitutes get their own id)
  → players.py        output rows (RTS smoothing, occlusion bridge ≤ 4 s, interpolation)
```

Switches added in round 17. All are off by default.
- `l2_loose_insert`: F-M2-56, loose pieces as optional L2 nodes.
- `l2_loose_ends`: pieces may also extend a person before his first or after his last tracklet.
- `l3_chains`: F-M2-57, slot chains before L3. Related keys: `l3_chain_*`.
- `scenegen.add_jumps`: generator misses and box jumps at the own1 rate.
- The end-position jump component exists with weight 0.

QC tools, all on `main`:
- `qc/probes/m2/panel.py`: the ratchet line;
- `own_loss.py`: where own1 coverage is lost, by layer;
- `p2_terms.py`: calibration and ordering;
- `s3_null.py`, `probe_lowcam.py`, `probe_scaling.py`;
- `tests/unit/scenegen.py` (builder-owned): the sweep, `python tests/unit/scenegen.py 40 [family …]`.

## 4. Why the work stalled: "fixing one place breaks another"

1. **The layers are coupled through global solves.**
   - L2 is one min-cost cover over the whole session, L3 one Viterbi, L4 one assignment. Any new evidence or prior changes decisions far from the target. Round 17 shows this three times:
     - Loose pieces fill the hidden far player's gap (own1 +0.07 / +0.115). They also put a static coach's L1 ambiguity pieces into a player's gap, so in hidden seeds 1002, 1014 and 1030 the coach holds an id. QC reproduced this: all three pass with the switch off and fail with it on.
     - The per-session stray prior moves when strays are added. That changes real players' rows (I5 hidden-12).
     - Chains rescue fragments that L3 dropped. But the cover rewards every neutral link, so non-player fragments join player chains and own1 gets 7 ids.
     - The lowcam fix widens a cut box's bin sigma. That also lifts a drill group behind the baseline into the court (drill_behind 37 → 34 / 40).
   - A change scoped to "the person it is meant for" is still evaluated by the global objective against everyone else.
2. **The simulator does not look like the real footage.**
   - Constants are derived on `scenegen` (rule R15), but before round 17 scenegen had no L1 splits, no box jumps and almost no fragments. own1 has 0.05 splits per second, median jump 0.48 m.
   - So derived values either fit the clean sims and fail own1, or the reverse. The round-17 short-gap model is the example: no single constant serves both (Q5).
   - The chain prior cannot be derived at all: 80 scenes give 0 new persons (Q6).
3. **There is only one labelled real clip, and its camera is poor.**
   - own1 is 330 s from 1.48 m height.
   - Near players are cut by the bottom image edge, and far players are hidden behind near ones. Most failing cases come from this placement.
   - The real-data gates have little power: on own1_b the S3 null p95 is 0.25–0.48.
4. **The acceptance gates conflict with each other.** Panel, P2 calibration, a 616-scene sweep, the I-tests, lowcam and scaling must all hold at once. Some pull in opposite directions (point 2). The gates were added round by round by QC; that is QC's share of the stall.
5. **Each round is slow to check.** On the 2-CPU container the full pytest takes about 16 min and the sweep several CPU-hours. Each builder session therefore lands one or two real changes.

## 5. Open problems: where each one is stuck

| # | problem | evidence | blocked by |
|---|---|---|---|
| 1 | own1 far player lost while hidden behind a near one (F-M2-56) | own_loss bucket L1-loose 32 / 16; mechanism built, off | must not take a static neighbour's pieces (hidden family) and must not move other people's rows (I5); Q10 |
| 2 | short fragments of main players never become players (F-M2-57) | own1_b 325–329 s: B2 (pid 5) and an A2 fragment (pid 21) are never players; L3 bucket 109 / 89 | chains over-link (7 ids); no derivable chain prior; Q6 |
| 3 | end_change@8 0.7447 / 5 switches; P2 long-gap motion and ordering | panel, `p2_terms.py` | the long-gap motion term is under-confident and the gap term overrules correct motion (round 15) |
| 4 | short-gap jump model (Q1 / Q5) | within-tracklet data has no jumps (L1 splits at a jump) | choose: per-session weight from split pairs, jumps in the P2 / panel sims, or L1 keeps jumped boxes |
| 5 | probe_lowcam: near server at y −0.3 enters only after 12 s | cut-box ray error does not average over a bin | tell a static server from a static drill group by phase or stint, not by position (Q9) |
| 6 | sweep 18 failures | round-17 sweep table (cut_behind 34 / 40, drill_behind 37, dup_overlap 37, net_pick 38, …) | mostly L1 / L4; layer per scene in the sweep output |
| 7 | the six failing tests (§2) | full pytest, 15.5 min | cut-box foot bias on the standard / high cameras, L2 motion-LR ordering at σ 0.05 / 0.25, end-change identity |
| 8 | Q3 (gap density per end type) and Q4 (scenegen stray family) | not started | — |

## 6. Options for the owner and the new builder

These need the owner's decision; QC does not choose here.
- **A. Keep the layered design, but make every new piece of evidence local.**
  - Insert a loose piece only where it is consistent with that person's own samples and no other person's.
  - Build chains only over persons that are candidate players.
  - Fix the coupling before adding mechanisms.
  - Keeps the work of rounds 7–17; the risk is more rounds of the same kind.
- **B. Start from round 5 (`9098077`).** It is the best real-footage result, and the old design's failures on held-out synthetic scenarios are documented in rounds 5–6. It brings back the rule pile that led to the redesign.
- **C. Add a short human step.**
  - The coach tags the four players once at session start, and tags any substitute when he comes on. Substitutes get their own id, as the owner decided on 2026-11-07.
  - A known roster turns most of L3 / L4 into a constrained assignment and removes the coach / bystander / stray cases.
  - It is a product decision.
- **For any option:**
  - Record proper footage: camera ≥ 2.5 m, all court corners in view, 1080p (`docs/CAMERA_SETUP.md`).
  - Label two or three more real sessions.
  - Rank the gates: real-footage coverage and id purity first, the synthetic sweep as a regression guard. Changing the gates is the owner's and QC's decision, not the builder's.
