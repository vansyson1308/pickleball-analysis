# D-OWN (interim club footage, received 2026-11-07)

| id | file on owner's PC (`Documents\Pickleball\videos\`) | size | fps | duration | use |
|---|---|---|---|---|---|
| own1 | 1793987094768_354781666945749923_6806682150865539897.mp4 | 1276×718 | 29.99 | 6 m 20 s | **D-OWN primary (interim)**: fixed phone camera ~1.48 m high, 3.6 m behind near baseline, indoor, recreational doubles, adjacent courts with other players visible. Court model fails here → manual calibration (`own1_calib_gt.json`). |
| own2 | 1793986459530_….mp4 | 576×1024 portrait | 30 | 33 s | supplementary: tournament, elevated camera behind baseline, portrait crop |
| own3 | 1793986389525_….mp4 | 576×1024 portrait | 30 | 10 s | supplementary: corner camera, overlay text |
| bc2 | FullmatchtrnhOpenLHongNamXuncvsVinhHinMinhQunpickl_….mp4 | 576×1024 portrait | 30 | 13 m 52 s | NOT D-OWN: social-media repost of a tournament (letterboxed band, overlays, moving camera) → M8 broadcast set |

Interim footage is below the CAMERA_SETUP minimum (camera height 1.48 m < 2.5 m; near corners out of frame; far court compressed behind the net).
[OWN] criteria are evaluated on own1 now and must be re-run on proper footage later. Failures caused by the camera placement are reported as BLOCKED-BY-FOOTAGE, never as PASS.
Set `PBA_OWN_DIR` to a folder containing `own1.mp4` (renamed copy) to enable video-based [OWN] tests.
