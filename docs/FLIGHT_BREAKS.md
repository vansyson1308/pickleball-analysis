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
| Continuity | the ball does not jump: the start of a flight is compared with the end of the flights before it | [ours], in the spirit of continuous change-in-slope [Maidstone 2017] |
| Noise | measured on the clip (third differences of the track) + 5 % of the ball's travel per frame (motion blur) | [ours] |
| Rate of breaks | Poisson, 1.5 per second of track | [Fearnhead 2006]; rate [ours] |
| Time of a break | the two sides joined at a point, best time within ± 40 ms | as `hits.turns` |
| Floor or paddle | likelihood ratio of the two image velocities. Floor: depth known from the court plane, horizontal speed kept by .5–.95, vertical speed turned around by .5–.86, both integrated out. Paddle: any velocity out, at the hitter's depth | [ours] |
| Net | a ball in front of the net's image that loses 40 % of its speed and falls is not a contact | [ours] |

Without a 3-D camera (homography fallback) the 1.1.1 tests are used. `flights.breaks: local` selects them everywhere;
their output is then identical to 1.1.1, byte for byte (4 simulated scenes, with and without noise).

@@NUMBERS@@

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
