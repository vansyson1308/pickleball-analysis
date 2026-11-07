# M2 review probes (QC-owned)
Run from the repo root of the checkout under test: `python qc/probes/m2/probe7.py`.
- probe7: bystander 4.5 m behind the near baseline, box cut by the image bottom → becomes A1 (F-M2-1).
- probe2 / probe1: static person just outside the sideline, coach on court before warm-up → takes a roster slot (F-M2-2).
- probe6: 6 s gap, ends swapped, **no appearance** → identities stay on their side (F-M2-3; fail closed / flag).
- probe_endchange_app: same with distinct appearance → correct (reference).
- probe4: distance vs foot noise σ = 0.03/0.10/0.25 m (F-M2-4).
- probe_lowcam (round 2): own1-like camera 1.48 m; `python qc/probes/m2/probe_lowcam.py 2.0 .` (arg 1 = ground Y of the bottom image row: -0.3 own1, 1.0, 2.0). Cases: normal play, static sideline coach, player still at baseline (since 2026-11-08 he walks 2 s onto his path; before, he jumped 3.9 m in one frame and C2 rightly refused the link), player who starts outside the sideline.
- probe_scaling (round 4): `python qc/probes/m2/probe_scaling.py 21600` — roster time vs session length with fragmented tracklets, appearance and a flickering spectator (F-M2-17/F-M2-23). Must scale linearly.
- panel (round 8, process rule P3): `python qc/probes/m2/panel.py [--fast] [--own DIR ...]` — regression panel (sim 2 px / 8 px IDF1, switches, coverage; own1 re-analysed from saved detections in a temp copy). Run it from the checkout under test (it imports the package next to itself; the PANEL line names the package path and HEAD). Ratchet rule: see STATUS › P3 (revised 2026-11-08).
- p2_terms (round 9, process rule P2): `python qc/probes/m2/p2_terms.py end_change_match@8 crossings@8 end_change_match` — every L2 edge the builder evaluates (`persons.edge_cost`, `persons._meet`) labelled from the simulator ground truth; per gap class (short < 1 s, mid 1–5 s, long ≥ 5 s): ordering (true immediate predecessor cheapest) and pairwise calibration of the total cost and the motion term as log-LRs (max error per bin, ≥ 10 pairs). Prints `P2 {json}`. Keep `edge_cost(a, b, app, prm, model, ctx)` and `_meet(a, b, g, prm, walk)`, or ask QC to adapt the probe.
