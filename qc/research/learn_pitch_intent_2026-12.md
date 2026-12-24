# What to learn from pitch-intent.com and its sister sites (QC, 2026-12-11; DECISIONS D49)

The owner named four public sites as technology to learn from and integrate: alphatechnologies.vn, aikolhub.com,
khoahocthethao.vn, pitch-intent.com. QC read the public pages in the owner's Chrome and the public page scripts and model
manifest of pitch-intent.com. No account was created; the tennis page (`/net-analysis`) needs a login and was read from its
public script only. On the owner's laptop the football demo (`/live-analysis`) loaded its models and then stopped with
"Cannot read properties of undefined (reading 'resize')", so QC did not see it run.

## What is there

| Site | Content | Use for PB Tracking |
|---|---|---|
| pitch-intent.com | A browser application: tactics board in 2-D / 3-D, "Vision Match Lab" (football video analysed in the page), tennis video analysis, a pose coach on the webcam, a 3-D movement library with muscle groups, lesson plans written by a language model, a training planner | **the one with technology to take** |
| khoahocthethao.vn | Sports-science articles, fitness tests, BMI / calorie tools; links to the tools above | later: a player's test profile beside the report |
| alphatechnologies.vn | Consulting and training (enterprise systems, automation, STEM) | none for the pipeline |
| aikolhub.com | Image generation (Stable Diffusion, ComfyUI, Flux, Wan 2.2) | none for the pipeline |

**pitch-intent.com's stack, as served:** ONNX Runtime Web with WebGPU and a WebAssembly fallback, in a worker with
`OffscreenCanvas`; frames from WebCodecs `VideoDecoder`; detection in tiles; `yolox_tiny.onnx` (416) and `yolox_s.onnx`
(640), Apache-2.0, for people; `wasb-tennis.onnx` (512 × 288, three frames) for the tennis ball — its own manifest notes
"MIT code; weights trained on the TrackNet tennis dataset (terms unstated)"; ByteTrack with shirt colour; a homography
from four clicked corners; MediaPipe Pose Landmarker for the pose coach; three.js for the 3-D stage; jsPDF. The manifest
plans 2–8 detections per second per model. The page states that the video never leaves the device and that only the
game state is kept. The state view separates observed, predicted and interpolated; events have a "trusted only" switch;
the tennis analyser gives a reason for each contact it drops and checks the server against the score.

## What QC takes, and where it goes

| # | Idea | Why it fits | Where |
|---|---|---|---|
| 1 | **The game state is the product seam**: one compact file per job that the page plays | We already have the detection seam and byte-identical tables; a `game_state.json` makes the overlay, the replay and a later live view one mechanism, and keeps "nothing stored" cheap | S0-3 |
| 2 | **The page draws, the server does not render** | The same choice the Antigravity plan made; here it is shown working. Cuts the 5,195 CPU-seconds after detection | S0-3 |
| 3 | **Observed / predicted / interpolated, and "trusted only"** | We hold a posterior for each contact and a fit for each flight; showing them is honest and cheap | S0-3 |
| 4 | **A reason for every decision** | Each dropped or kept contact and each rally end carries a short reason; the harness lists what flipped and why. Makes E1 a matter of hours | S0-1 (flip list), S0-2 (`why`) |
| 5 | **A 2-D / 3-D replay of a rally** | We have metric player positions and 3-D flights; PB Vision has no such view. three.js, vendored, no network | S0-4 |
| 6 | **A model registry with licence, role, input and measured speed; a device preset** | Makes `detect.profile` a measured choice per machine and keeps the licence of every weight in view | Stage 1 |
| 7 | **WASB and tiles in the ball bake-off; YOLOX (Apache-2.0) in a person bake-off** | Candidates only, measured on the venue's footage against today's detector. Tennis weights are not pickleball weights; their dataset terms are unstated, so R&D only | Stage 1 |
| 8 | **Capture check in the browser** (court in frame, camera still) before recording or upload | Our seven ingest checks, moved to the moment of filming | Stage 1–2 |
| 9 | Pose coach on the webcam, movement library, a week's training plan from the report's tables | Product modules after the report is right; the language model would see tables, never video | later |

## What QC does not take

- **The whole analysis in the browser.** Their own manifest plans 2–8 detections per second; our ball needs every frame of
  a 60 frames/s video at 1280 px. In the browser that is a quick look at where players stand, not our report. The full
  analysis stays on the venue's PC or a GPU server; the browser plays the game state. Also it failed to start on the
  owner's laptop, which is what a customer would meet.
- **Their event rules.** The tennis analyser decides contacts with fixed thresholds, the family of rules that is brittle
  for us (F-v2-77). Nothing there raises the winner per point; E1 stays the test.
- Their weights or code: nothing is copied from the site. WASB and YOLOX come from their official repositories.
