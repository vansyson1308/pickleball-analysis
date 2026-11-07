# M2 review probes (QC-owned)
Run from the repo root of the checkout under test: `python qc/probes/m2/probe7.py`.
- probe7: bystander 4.5 m behind the near baseline, box cut by the image bottom → becomes A1 (F-M2-1).
- probe2 / probe1: static person just outside the sideline, coach on court before warm-up → takes a roster slot (F-M2-2).
- probe6: 6 s gap, ends swapped, **no appearance** → identities stay on their side (F-M2-3; fail closed / flag).
- probe_endchange_app: same with distinct appearance → correct (reference).
- probe4: distance vs foot noise σ = 0.03/0.10/0.25 m (F-M2-4).
- probe_lowcam (round 2): own1-like camera 1.48 m; `python qc/probes/m2/probe_lowcam.py 2.0 .` (arg 1 = ground Y of the bottom image row: -0.3 own1, 1.0, 2.0). Cases: normal play, static sideline coach, player still at baseline, player who starts outside the sideline.
- probe_scaling (round 4): `python qc/probes/m2/probe_scaling.py 21600` — roster time vs session length with fragmented tracklets, appearance and a flickering spectator (F-M2-17/F-M2-23). Must scale linearly.
- panel (round 8, process rule P3): `python qc/probes/m2/panel.py [--fast] [--own DIR ...]` — regression panel (sim 2 px / 8 px IDF1, switches, coverage; own1 re-analysed from saved detections in a temp copy). Run on every commit that touches `pickleball_analysis/track/`; no number may get worse.
