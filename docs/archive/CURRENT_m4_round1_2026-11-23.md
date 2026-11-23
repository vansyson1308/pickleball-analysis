# CURRENT archive — M4 round 1 (builder log and questions 33–36, verbatim as handed back in `dae6a91`)

Archived by QC on 2026-11-23 with the round-1 verdict (ACCEPTANCE M4 › Verdict round 1, Answers 33–36).

## Builder log
### M4 round 1 (builder, 2026-11-21) — [`M4_ROUND1_EVIDENCE.md`](M4_ROUND1_EVIDENCE.md), sample `M4_ROUND1_AUDIT.jsonl`
- **A `2287211`:** the decoder's transitions are constants of the learned component (miss, start, end, prior) in the
  model file, with the config record (refused on mismatch; `rally.points` recorded only, Q36) and re-judgements keyed by
  item id (Q30 b).
  - The ML fit (LOCO, out-of-fold emissions) is recorded but **not used**; round 10's constants ship. No variant meets
    every guard (Q33): free fits drive `end` → 0 and a positive prior; A4 meets the dev guards but fails the referee.
- **B `09a68dc`:** `events/outcome.py`: shot index / volley / outcome, end reason, winner reconciled with the next serve,
  score per game, parity from the server's and receiver's courts, `metrics.score`.
  - `point_anchors` keeps the decoder's own serve when it crossed and landed (D-PUB unchanged). `16f636a`: drills
    get no score.
- **LOCO final run:** retention 172/216 = .796 (Orlando 69/92, Daytona 93/105), dead 22/81, other false 13/52.
  `pub_score` Daytona .902 / .818 / .02 PASS; crossings .946 / .881 / .750; 0 events outside rallies.
- **Own sample, O / D** (blind subagent judges; AC-4.6, AC-4.5):
  - in-play hits .917 / .933, bounces 1.000 / .850; hitter .964 / .928 (Daytona now ≥ .90); recall .831 / .812;
  - dead time false (AC-4.5): hits .917 / .933, bounces .950 / .802. **Orlando hits read worse** by the 3d rule
    (upper .964 < .965).
- **D-SYN (before → after):**
  - rallies 41 → 42 of 43; winner 24 → 33/43; shot idx .807 → .885; type 0 → .222;
  - two-bounce 0 → 7/18; NVZ 8 → 7/9; finals none → 10–8, 8–1, 9–8 (2–3 rallies missed per game);
  - parity 4/4 flagged, 2/12 false alarms;
  - AC-4.6 .901 / .765 → .894 / .761: worse on both, all from the refit heads (round 10's heads give .901 / .765, Q34).
- AC-4.1 82/82. Unit 506 passed; acceptance 244 passed, 11 failed (the 8 M4 gates, AC-4.6 ×2, AC-3.1b clean floor).
  Runtime idle 119.2 / 129.3 / 73.5 s.
- **Not done:** shot types beyond serve/return; kitchen faults from pose ankles (D-PUB fires 5/12/2, implausible);
  D-PUB winners (Q35); the simulator domain (Q33 b).

## Questions - owner/QC
1. Owner decisions D16–D19 stand.
2. ~~Owner labels 30 rallies per clip~~ — cancelled 2026-11-19 (D20). The owner's only task: once per milestone, re-judge 20 of
   QC's verdicts with `pba label --mode verify` (~10 min) when QC sends the sample.
3. ~~D20 learned classifier~~ — decided under D21 (c): allowed, trained only on the decoder's confident events of the other clip.
4. QC's own work: fresh audit + crossings strobes at every verdict; roster and ball labels for `pirates-women`; identity labels.
5. ~~Bounce F1 gate~~ — answered 2026-11-19: `end_change_match` ≥ 0.89 until round 6 A; then 0.90.
6. ~~Out-of-frame hitters~~ — answered: option (a), in `pub_crossings.py` (≥ half the frames without a players row); M4 infers
   those shots (`inferred`). Hits for unseen players are not emitted in M3.
7. ~~Box-size lift~~ — answered: kept (no false hit of QC's fresh sample is a lift); re-measured on the labels.
8–13. Answered 2026-11-19 in ACCEPTANCE M3 › "Answers (Questions 8–13)": pose ≤ 2 × clip; frame set accepted; dead time emits
   nothing (QC_PROTOCOL 3b amended); fitted speed positive-only until a depth-free liveness replaces it; retention pooled; no
   server-side column.
14–18. Answered 2026-11-20 in ACCEPTANCE M3 › "Answers (Questions 14–18)": both gates stay (decide per point, not per contact);
   players' motion prices going on past a contact, never the contact; bounce precision stays 0.90 (its misses are dead time);
   depth stays evidence, Daytona's scale checked at M5 (F-v2-44); the floor-height vote stays out, AC-3.1 stays 0.89.
19–25. Answered 2026-11-21 in ACCEPTANCE M3 › "Answers (Questions 19–25)": a rally may start without a found serve once per
   setup group; E11 false; women's factor not tuned; constants as is, documented; 2-D hitter for serve and return (roles in
   M4); the end is free when the players relax; round 9 = A then B, M3's last round (DECISIONS D22).
26–32. Answered 2026-11-21 in ACCEPTANCE M3 › "Answers (Questions 26–32)": AC-3.1b → AC-4.6, simulator corpus from
   other streams allowed; favour retention; transitions + prior fitted by ML, LOCO, inside the model; caps as is + record
   feature config; corpus conflicts settled (48504 unclear, 10241 dead, item-id keys, four in-play); sampling from M4.
33. **Part A: the candidate corpus does not identify the rally-boundary constants (Questions 28, 32).**
    - The ML fit (LOCO, out-of-fold emissions, label noise fitted) moves `end` to its bound 0 whenever it is free (A3,
      A4) and lowers `start` (1.1–2.9). The fitted prior is positive (+0.39 to +0.68), not the negative selection
      correction Question 32 expected.
    - A4 (prior at 0) meets the dev guards (174/216, 22/81, 13/52) and fails only `pub_score` one per point (.727).
    - Dev set across the variants: retention .806–.829 (round 10 .796), dead-time contacts 22–28/81, Daytona
      `pub_score` one per point .727–.848, dead after .10–.24.
    - Per event: the gains are 2–7 true events. The costs are points merged across the gap between them (prior > 0:
      every unlabelled candidate there leans in play) or split inside a point (a low start). The corpus labels
      candidates, not where a rally begins and ends.
    - Shipped: the fit is recorded in every model; round 10's constants stay in use. The pooled dev numbers do not move;
      paired per-clip counts move by one item with the refit heads.
    - Options:
      - (a) use a fitted variant and accept its regressions;
      - (b) give the fit rally-boundary evidence: simulator truth as its own domain (fully labelled points, scenarios
        and seeds outside every gate) with shared transition constants and a per-domain prior, or a labelled sample
        of between-point windows on D-PUB;
      - (c) keep round 10's constants.
    - Builder's proposal: (b), the simulator domain.
34. **Part B: the D-SYN gates are bound by the decoder's rally recall on the simulator.**
    - The outcome stage is right where the rallies are (unit tests; the gate scenario flags 4/4 injected parity errors
      and finds the two-bounce fault on 7 of the 10 decoded fault shots).
    - Short: rallies decoded late or not at all (one-shot serve faults, serve P(play) .30–.35 in the simulator's
      formation). Every later score and parity follows one missed rally.
    - Same root as AC-4.6. The heads refit on the Q30 b corpus move AC-4.6 / AC-3.1b to .887 / .761, and .894 / .761
      with Part B. That is worse on both, and clean is below `test_m3.py`'s .90 floor. Part A's code with round 10's
      heads gives .901 / .765 exactly. For this round, QC decide:
      - (a) accept the breach as the cost of the required corpus fix;
      - (b) ship round 10's heads with the new model fields until the simulator domain exists. The Q30 b fix would then
        reach only the fit.
    - Proposal: the simulator domain of Q33 (b) next round.
    - Inferring a missed rally from the serve sequence alone is ambiguous with injected parity errors (a team in
      swapped courts looks like a missed point). QC decide whether the score may infer a rally it did not decode.
35. **D-PUB winner per point and the kitchen rule:** `qc/fixtures/pub/<clip>_score.json` holds change times only.
    - Will QC add the overlay states, so the decoded winners in each run's `rallies.parquet` can be refereed?
    - The kitchen rule reads tracker foot points, not the pose ankles SPEC 5.7 asks for. It fires 5 / 12 / 2 times on
      D-PUB, implausibly, and those faults decide winners unless the next serve contradicts them.
    - QC decide for M4 round 2: (a) ankles first and kitchen faults `unknown` until then, or (b) keep the foot point
      and measure it against the overlay.
36. **Drills and the config record (Question 29):** `rally.points` (false under `--no-score`) shapes the `in_setup`
    feature, but refusing the model would make drills fail outright. To keep drills running, I record it in the model
    without refusing it (a departure from Answer 29), so drills decode with the match model; since `16f636a` they get no
    score. QC decide: keep this, or train a drills model.

