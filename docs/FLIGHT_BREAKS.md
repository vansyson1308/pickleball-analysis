# Flight breaks — contacts found over the whole track at once

`pickleball_analysis/events/flight_breaks.py`, config `flights:`. Written from the papers named below; no code was
copied. **[paper]** marks what a paper states, **[ours]** what was chosen here.

## 1. The problem

Every number of the report starts at a contact: a hit or a bounce. 1.1.1 finds contacts one candidate time at a time and
keeps or drops each against fixed thresholds (`hits.turns`). A detector places the ball's centre with about a pixel of
error, and one more pixel moved a candidate across a threshold: about 12 % of the contacts disappeared, appeared or
changed type. The soft rally decoder tried on the branch `r2-wp1-wip` met the same limit downstream ("fixing stability
belongs upstream"). This is the upstream part.

## 2. The method

A track is a sequence of flights, and a contact is where one flight ends and the next begins. Every way of cutting the
track into flights is weighed at once, so a break gets a probability instead of a verdict, and the probability moves a
little when the pixels move a little.

| Item | Rule | Source |
|---|---|---|
| Segmentation | exact sum over every set of cuts by a forward and a backward recursion over the samples; P(break at j) = f(j) · b(j) / f(n) | [Fearnhead 2006]; checked against brute-force enumeration in `tests/unit/test_flight_breaks.py` |
| One flight | a polynomial of the image position in time, the same cuts for u and v | [HOPS, Duan 2021], [TT3D, Gossard 2025] |
| Its evidence | Gaussian prior on the coefficients, integrated in closed form | [Fearnhead 2006]; degree 5 and flights up to 2 s [ours] |
| The prior | 3,000 launches over the court with gravity and drag, seen by this clip's own calibrated camera; no labels, no training | [ours] |
| Continuity | the ball does not jump: the start of a flight is compared with the weighted mean of the ends of the flights before it, in one pass. An approximation, and not normalised against the prior of the start: a break costs 3 to 4 nats more than `rate_per_s` says | [ours], in the spirit of continuous change-in-slope [Maidstone 2017] |
| Noise | measured on the clip (third differences of the track) + 5 % of the ball's travel per frame (motion blur) | [ours] |
| Rate of breaks | Poisson; `rate_per_s: 1.5` is tuned together with the line above, it is not the rate of contacts | [Fearnhead 2006]; rate [ours] |
| Time of a break | the two sides joined at a point; best time within ± 40 ms, or anywhere in the gap when samples are missing there | [ours], the fit of `hits.turns` |
| What counts | more likely than not (a paddle detected at the ball adds up to 3.5 nats) and a velocity change of at least 3 standard errors, so a ball held beside a paddle is not a stream of hits | [ours] |
| Floor or paddle | likelihood ratio of the two image velocities. Floor: depth known from the court plane, horizontal speed kept by .5–.95, vertical speed turned around by .5–.86, both integrated out. Paddle: any velocity out, at the hitter's depth | [ours] |
| Net | a ball in front of the net's image that loses 40 % of its speed and falls is not a contact | [ours] |

Without a 3-D camera (homography fallback) the 1.1.1 tests are used. `flights.breaks: local` selects them everywhere;
their output is then identical to 1.1.1, byte for byte (4 simulated scenes, with and without noise). Time and memory grow
with the length of a track: 12 minutes at 60 fps without a gap take 18 s and 0.65 GB.

## 3. Numbers

Before = `flights.breaks: local` (1.1.1), after = `segmented`; same code, same streams. "+1 px" adds Gaussian noise of 1 px
to every ball box centre, two or three seeds per scene. "Changed" = contacts lost + new + of another type, against the
same mode's own run without the added noise, over that run's contacts.

**Simulator, contact candidates** (`track_contacts` alone; ± 50 ms, right type). Five scenes never used for tuning
(`basic60_11`, `basic30_12`, `low60_13`, `basic60_14`, `basic30_15`):

| | before | after |
|---|---|---|
| F1 | .919 | **.939** |
| F1 at +1 px | .888 | **.935** |
| changed at +1 px | 12.0 % | **6.3 %** |

**Simulator, the whole pipeline** (`analyze_detections`, five other unused scenes, `basic60_21` … `basic30_25`, 60
rallies):

| | before | after |
|---|---|---|
| hits F1, clean / +1 px | .964 / .955 | **.969 / .960** |
| bounces F1, clean / +1 px | .932 / .922 | **.956 / .953** |
| bounces missed, clean | 45 | **31** |
| hits and bounces changed at +1 px | 6.9 % | **5.0 %** |
| rallies changed at +1 px (end by > .25 s, winner, split or merged) | 17 of 118 | **12 of 116** |
| rally winner right | 55 of 60 | 54 of 60 |

The low corner camera (`low60`) gains nothing: hits .932 → .926, bounces .942 → .953, noise changes 40 → 38 events.

**Real ball positions** — the 996 hand-checked centres of `qc/fixtures/pub/*_ball_gt.json` (38 windows, 1080p60) through
the calibrated cameras of the same clips; no detector, no players:

| changed, Daytona + Orlando | before | after |
|---|---|---|
| +0.5 px | 2.1 % | 3.2 % |
| +1 px | 8.5 % | **5.2 %** |
| +1 px, 10 % of the frames missing | 12.0 % | **7.1 %** |
| +2 px, 10 % of the frames missing | 35.9 % | **8.2 %** |

It finds 24 breaks where the local tests find 17. Two of the new ones are contacts by the audit or by eye (Daytona 42559,
Orlando 32189); 45819, 19067, 43354 (Daytona) and 20934, 41781 (Orlando) are doubtful: weak turns, a ball near the lens,
jumps of the hand labels. These windows carry no contact labels, so this measures stability, not accuracy.

**Acceptance tests** (M3, M3 ball, M4, M5 and the contact unit tests, on GitHub's runner): 107 passed and 5 failed
before, all five carried as AC-4.7; 108 and 4 after. The score parity test now passes; two-bounce faults go from 16 to 15
of 18; rally count 42 of 43 and full-game finals 1 of 3 are unchanged.

## 4. What is not proven

- **Accuracy on real matches.** The frozen detections and event labels of the D-PUB clips are on the owner's PC, not in the
  repository. `pba reanalyze` on them, then the event score, is the test that decides; `flights.breaks: local` is the way
  back.
- **Low resolution.** On the first 70 s of `data/test.mp4` (640 × 360, 30 fps, the shipped detector) the old way finds no
  rally and the new one a single rally of two contacts, which noise removes again; with the equivalent of 1 px at 1080p
  45 % of the raw contacts change before, 51 % after. No gain there.
- **The contact scorer** (`scorer_model.json`) was fitted on the old candidates. Refitting it on the new ones needs the
  verified corpus and may give more. Its feature `smooth` (a break without a velocity change) is now always false: such
  breaks are not candidates any more.
- The rally winner is not better, only as good.

## 5. Papers

Found with an Undermind deep search ("Noise-robust hit and bounce detection from single-camera ball tracks", 137 papers,
2026-12-22). Read in full text unless marked.

- P. Fearnhead, *Exact and efficient Bayesian inference for multiple changepoint problems*, Statistics and Computing 16,
  2006. doi:10.1007/s11222-006-8450-8 (abstract only; the recursions are standard and are tested by enumeration)
- J. Duan, Q. Wang, Y.-P. Wang, *HOPS: A Fast Algorithm for Segmenting Piecewise Polynomials of Arbitrary Orders*, IEEE
  Access, 2021. doi:10.1109/ACCESS.2021.3128902
- T. Gossard, A. Ziegler, A. Zell, *TT3D: Table Tennis 3D Reconstruction*, CVPR Workshops 2025.
  doi:10.1109/CVPRW67362.2025.00581
- P. Fearnhead, G. Rigaill, *Changepoint Detection in the Presence of Outliers*, JASA, 2019.
  doi:10.1080/01621459.2017.1385466 (considered; a robust loss brought nothing on top of the tracker's own gating)
- D. Soeiro-Vuong, A.-L. Rochet, *Can Event Detectors Leave the Broadcast Camera? Evidence from Tennis*, 2026.
  doi:10.48550/arXiv.2610.38042 (its Table 3, F1 within 0.15 s: spotters trained on broadcast fall from .98 / .96 or
  better to .15 or below on phone and court-level cameras, and its own training-free method keeps bounces at .83, hits at
  .59: why this change learns nothing from one camera)
- R. Maidstone, P. Fearnhead, A. Letchford, *Detecting changes in slope with an L0 penalty*, JCGS, 2019.
  doi:10.1080/10618600.2018.1512868 (abstract only)
- Also read: Do et al. 2026 (arXiv:2610.04191), Volz et al. 2023 (doi:10.1093/imaiai/iaaf002), Storath and Weinmann 2022
  (doi:10.1080/10618600.2023.2262000), Grantham 2026, GRACE (arXiv:2609.28831).
