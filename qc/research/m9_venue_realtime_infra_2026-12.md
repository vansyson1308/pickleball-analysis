# M9 — One venue, real time, and a backend for a hundred videos: research and plan (QC, 2026-12-05)

The owner's direction of 2026-12-05: a venue (a pickleball centre) has signed; its own videos will come; the product is
now optimised for **one unit** — that venue — and must add **real-time tracking wired to the venue's camera hardware**,
and a **backend that processes about a hundred videos at once, fast**, on hardware that may be rented monthly if cheap.
He asked how Ultralytics does it. Vendor figures are the vendors'; estimates are marked as such and become numbers only
when `pba bench` (M8 round 2) measures them. Sources at the end.

## 1. What a hundred videos means, in GPU time

The unit of cost is the **frame**, not the video. One hour of 1080p60 is 216,000 frames. Today's pipeline needs ~6.4 ×
the video on the owner's laptop GPU (GTX 1650 at its 92 °C limit), i.e. ~6.4 h per hour of video.

| Per-frame cost (estimate) | Basis | 1 h of video | 100 × 1 h |
|---|---|---|---|
| ~74 ms (today, laptop) | M8 round 1 (5): persons 39.4 + ball 31.9 ms | ~4.4 h of detection alone | ~440 GPU-hours |
| ~9 ms (T4-class, TensorRT FP16, persons every 3rd frame) | Ultralytics' T4 TensorRT table scaled to our input sizes | ~33 min | ~55 GPU-hours |
| ~3–4 ms (RTX 4090 / RTX PRO 4000 Blackwell class, same settings) | ~3 × a T4 (estimate) | ~10–15 min | ~17–25 GPU-hours |

Therefore "a hundred at once" is a **throughput** question with two dials: the cost per frame (M8 round 2's work — the
order of magnitude above is software, not hardware) and the number of GPUs working the queue. A hundred one-hour videos
finished within an hour needs ~20–25 modern GPUs for that hour (a serverless burst, ~$15–25 at $0.75–0.90 / GPU-hour);
the same hundred overnight need one GPU. **One court filmed 15 h a day is ~450 h a month ≈ 75–110 GPU-hours** — one
monthly-rented modern GPU carries several such courts, *after* round 2.

## 2. How the leaders and Ultralytics do it

- **Ultralytics' production advice (multi-stream):** one decoder thread per camera feeding a bounded queue; **one**
  model instance consuming it (never one model from several threads); batches of up to 8 frames across cameras per
  forward pass; real-time drops frames under overload rather than lagging (`stream_buffer=False`), recorded files keep
  every frame (`stream_buffer=True`); capacity = sustained throughput ÷ frames/s per stream, with 20–30 % headroom;
  1280 px costs ~4 × 640 px.
- **TensorRT:** YOLO26 on a T4 with TensorRT 10: n 1.7 ms, s 2.5 ms, m 4.7 ms per 640 px image; TensorRT FP16 is
  2.8–5.9 × PyTorch on the same GPU. YOLO26's head can run NMS-free (end-to-end), removing a post-processing step.
- **Edge, many cameras: DeepStream on Jetson.** Ultralytics documents YOLO26 → ONNX → DeepStream-Yolo → TensorRT on
  Jetson, one `[sourceN]` per camera; on an Orin NX 16 GB, YOLO11s at 640 px runs 7.9 ms FP16 / 6.1 ms INT8 per image
  (126 / 165 frames/s). INT8 needs ≥ 500 calibration images from the venue's own footage.
- **Server, many jobs: Triton Inference Server** (Ultralytics guide): models served once, dynamic batching across
  concurrent jobs — the pattern for "a hundred at once" on few GPUs.
- **Pixellot** (30,000+ venues, ~200,000 games a month): Jetson Orin NX inside the venue's camera, DeepStream and
  TensorRT at the edge: capture, encoding, live scoreboard and stats, streaming; analytics delivered after.
- **SwingVision:** on the phone's Neural Engine, models made as lean as possible (M8 research §8).

The common pattern: **inference next to the camera for the live part, a queue of GPU workers for the heavy part,
TensorRT everywhere, one model process batching many streams.**

## 3. "Real time" — three different products (the owner chooses which)

| Tier | What the player / coach sees | Latency | What it takes |
|---|---|---|---|
| **R-live** | a live screen or stream with the score, rally count, ball trail, speed | ≤ 1–3 s | streaming detection + online tracking at 60 fps at the venue (edge GPU), RTSP in, NVENC out |
| **R-rally** | each rally's clip, shots, winner, a coaching note, seconds after the rally ends (a courtside tablet / TV) | 5–20 s after the rally | the live detector + our rally analysis run per rally as it closes |
| **R-session** | the full report (HTML, PDF, clips) minutes after the session ends | minutes | today's pipeline, fast (M8 round 2) |

Our accuracy comes from look-ahead (global ball smoothing, the 3-D fit over a rally, the identity solver over the
match). Live numbers will be rougher; the design is **two-speed**: R-live / R-rally from the online path, then
R-session recomputed offline and authoritative. R-rally is the sweet spot for coaching (a rally is a natural unit and
its analysis can wait for its end).

## 4. The camera — what to install (or check what is installed)

- **Interface:** an IP camera with **RTSP / ONVIF over PoE** (any brand that streams H.264 / H.265), or a USB camera
  into the edge box; consumer action cameras stream poorly for hours.
- **Picture:** 1080p at **60 fps** (or 4K30 if the box can afford it), fixed focal lens covering the whole court from
  behind the baseline, high (~4 m, the owner's plan), little distortion; **manual shutter 1/500–1/1000 s** (the ball
  blurs at auto shutter); WDR and heavy noise reduction off; fixed exposure.
- **Light:** even, **flicker-free** LED (fast shutters reveal mains flicker), enough lux for that shutter.
- **Audio:** a microphone near the court — the paddle's pop is a strong, cheap hit signal (an accuracy lever to test).
- **Network:** wired to the edge box; the venue's uplink decides whether full videos can go to a cloud server.

## 5. Optimising for one venue (what a fixed site gives us)

1. **The court once, per camera:** a stored calibration (QC-checked points) instead of per-video detection — round 1's
   automatic court was 59.7 px off on Daytona; a fixed camera needs one good calibration and a drift check per session.
2. **A mask:** only the analysed court's area is processed (other courts, spectators ignored) — fewer pixels, fewer
   false persons.
3. **Venue fine-tuning:** the ball and person detectors fine-tuned on the venue's footage, with pseudo-labels from our
   own confident ball tracks and 3-D fits, and INT8 calibration on the same footage.
4. **Rosters from the coach:** names per session on a tablet (consented), no guessing.
5. **D-VENUE truth:** a small checked set from the venue's first sessions — the only honest accuracy number for this
   site (and AC-8.9's head-to-head).

## 6. Hardware and rental options (December 2026 prices, excl. VAT)

| Option | What | Price | Fits |
|---|---|---|---|
| Edge, Jetson | Orin NX 16 GB module $999; AGX Orin devkit $3,499; AGX Thor devkit $5,499 (after NVIDIA's July 2026 increase) | one-off | R-live per camera (NX for small models; AGX for ours at 1280 px) |
| Edge, small PC | a desktop / SFF PC with an RTX 50-series 16 GB card | one-off, ~mid-range PC | R-live + R-rally + R-session for 1–2 courts; more compute per dollar than a Jetson |
| Monthly server | Hetzner GEX45: RTX PRO 4000 Blackwell 24 GB, €214 / month + €209 setup; GEX131: RTX PRO 6000 96 GB, from €1,499 | monthly | the central queue for several venues; data leaves Vietnam (EU) |
| Vietnam cloud | VNG Cloud (H100, L40S, RTX 5090 / 4090; pay-as-you-go, prices on request); FPT AI Factory (H100 / H200 from $2.5 / h, RTX PRO 6000 on demand) | hourly | data stays in Vietnam (Law 91/2025: no transfer abroad) |
| Burst | RunPod pods (RTX 4090 $0.89 / h, L4 $0.69 / h), Vast.ai (4090 from ~$0.16–0.29 / h, community hosts) | per second / hour | peaks ("a hundred at once") |

**QC's recommendation:** for this contract, **one edge PC at the venue** (RTX-class GPU) running R-live / R-rally and
the session reports locally — the video never leaves the venue (privacy simple, no upload bottleneck); the **central
queue** (Vietnamese GPU cloud or a monthly server) only when a second venue or the "hundred at once" volume arrives,
with serverless burst for peaks. Every option is NVIDIA, so TensorRT is the common path. Choose the card with `pba
bench` numbers, not with these estimates.

## 7. Licence (decide before installing at the venue)

Installing the software at a venue is distributing it; a venue's customers using a live screen or portal fed by it is
network use. Ultralytics' AGPL-3.0 then requires giving the source to those who receive or use it (the owner planned
open source anyway), or an Ultralytics Enterprise licence. The owner chooses before the box is installed.

## 8. The plan

- **M8 round 2 stays next (speed)**, with one lever added: **S6 TensorRT** (`.engine` export, FP16, INT8 later with
  venue calibration images), measured with `pba bench`; the bench then runs on one rented GPU for the hardware choice.
- **M9 — the venue** (written in full when the venue's footage and answers arrive):
  V1 venue profile (camera spec check, stored calibration with a drift check, court mask, roster from the coach), D-VENUE
  truth; V2 venue fine-tuning + INT8; V3 the online path (RTSP in, R-rally: rally results seconds after each rally; R-live
  if chosen); V4 the backend: a job queue with GPU workers (Triton or one batching process per GPU), measured on a
  queue of 100 videos.

## 9. What QC needs from the owner

1. The venue: how many courts / cameras; camera model (or none yet); indoor / outdoor; lighting; internet uplink.
2. Which real time: R-live, R-rally, or both; on what screen (TV, tablet, stream).
3. Volume: hours of video per day; is "a hundred at once" a peak (e.g. a tournament) or a daily load; the turnaround wanted.
4. May the venue's video leave the venue (cloud), and leave Vietnam?
5. The licence: AGPL (the venue receives the source) or an Ultralytics Enterprise licence.

## 10. The owner's answers (2026-12-05 late; DECISIONS D46) and what they size

- **Turnaround:** a report within **3 × the video's length** (a 20-minute video in ~60 min, 70 at most).
- **Load to be ready for:** **50 videos running at once**, each still within 3 ×. Real volume may be lower.
- **Cameras:** one standard camera first; later one per court.
- **Cloud:** allowed, after the customer's consent. **Offline too:** the venue may run it on its own PC with a strong
  GPU. Every scenario must work.
- **Licence:** the owner buys or obtains it; the priority is the output's quality.

**Sizing, from first principles (numbers become real with `pba bench`):** 50 videos at 60 fps, each processed at ≥ ⅓
of real time, need **50 × 60 / 3 = 1,000 frames/s of detection, sustained** (500 for 30 fps sources), plus the
CPU-bound stages (tables, pose, clips, PDF) of 50 jobs in parallel. With round 2's settings a modern GPU is estimated
at ~250–330 frames/s (§1) → **about 3–4 such GPUs** for the 50, or one GPU for ~12–16 videos at once. One video alone
needs only ≥ 20 frames/s end to end — the venue's own PC qualifies if it has any recent RTX card (to be confirmed by
`pba bench` on that card).

| Scenario | Where it runs | What must be true |
|---|---|---|
| **Offline at the venue** | the venue's PC (its own GPU), `pba app` / `pba job` as today | `pba bench` on that PC ≥ 20 frames/s product path for 60 fps video; TensorRT engines built on it |
| **Cloud, steady** | 1–2 monthly GPU servers (e.g. Hetzner GEX45, €214 / month each) running a job queue | aggregate ≥ the venue's daily load at 3 × |
| **Cloud, 50 at once** | the queue + on-demand GPUs (RunPod / Vast / VNG / FPT) added while the queue is long | aggregate 1,000 frames/s for the peak; jobs share each GPU's batches (one model process per GPU, frames from several jobs per batch — Ultralytics' multi-stream pattern / Triton) so every job progresses, none waits behind 49 others |
| **Live at the venue (later, M9 V3)** | an edge GPU at the camera | 60 frames/s online |

The design consequence for the code: the detector runs as **one model process per GPU fed by many jobs**, the stages
after detection run as separate CPU processes per job, and every machine (laptop, venue PC, rented GPU) is described by
its own `pba bench`. M8 round 2 measures one stream and K streams (`--streams`); M9 V4 builds the queue.

## Sources

- Ultralytics, multi-stream inference (Academy): https://academy.ultralytics.com/courses/yolo-in-production/multi-stream-inference
- Ultralytics, YOLO26 (T4 TensorRT speeds): https://docs.ultralytics.com/models/yolo26/
- Ultralytics, TensorRT: https://docs.ultralytics.com/integrations/tensorrt
- Ultralytics, DeepStream on Jetson: https://docs.ultralytics.com/guides/deepstream-nvidia-jetson
- Ultralytics, Triton Inference Server: https://docs.ultralytics.com/guides/triton-inference-server
- NVIDIA blog, Pixellot: https://blogs.nvidia.com/blog/pixellot-vision-ai-sports-broadcasting/
- Jetson price increase (CNX Software, July 2026): https://www.cnx-software.com/2026/07/22/nvidia-increases-the-price-of-jetson-modules-and-devkits-by-up-to-101/
- Hetzner GPU servers: https://www.hetzner.com/dedicated-rootserver/matrix-gpu
- VNG Cloud GPU: https://vngcloud.vn/product/gpu-cloud ; FPT AI Factory: https://factory.fpt.ai/?p=9
- RunPod prices: https://www.runpod.io/gpu-prices ; Vast.ai RTX 4090 near Vietnam: https://gpuperhour.com/gpus/rtx-4090/vn
- NVENC sessions on GeForce (Tom's Hardware, 2023): https://www.tomshardware.com/news/nvidia-increases-concurrent-nvenc-sessions-on-consumer-gpus
- Ultralytics licence: https://www.ultralytics.com/license
