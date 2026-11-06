# STATUS

Current milestone: **M0 — Foundation & upstream bug fixes**

| Milestone | State | QC verdict |
|---|---|---|
| M0 Foundation | in progress | — |
| M1 Calibration | todo | — |
| M2 Players | todo | — |
| M3 Ball / 3-D / events | todo | — |
| M4 Rallies / shots / rules / score | todo | — |
| M5 Metrics | todo | — |
| M6 Pose & technique | todo | — |
| M7 Report / video / trends | todo | — |
| M8 Broadcast/YouTube mode (low priority) | backlog | — |

Pending external inputs: **D-OWN** club fixed-camera footage (≥ 2 clips × ≥ 5 min doubles, 1080p) — requested from owner.

## Open QC findings (builder: fix these first)
_none yet_

## QC log
- 2026-11-07 QC: baseline review of upstream. Court model good (YOLO26m-pose 14 kps, val mAP50-95(P) 0.975). Object model YOLO26n recall 0.59 (2 of 4 players detected on test frame). Both checkpoints statically verified: pickle globals only torch/ultralytics/collections/builtins.set; `torch.load(weights_only=True)` with allowlist succeeds.

## Builder log
_(builder appends here)_

## Questions
_(builder → QC)_
