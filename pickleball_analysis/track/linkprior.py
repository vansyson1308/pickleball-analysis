"""S5 (F-M2-52): the L2 link decision as a likelihood ratio, with its prior and gap terms estimated per session.

A successor b either continues some tracklet a or is a new person. With P(continuation) = c per tracklet start, the
predecessor's end at gap g drawn from p(g | continuation), and the other tracklet ends unrelated to b (a Poisson
background of rate rho per second), the evidence a -> b against "b is new" is

    log LR = log [c / (1 - c)] + log p(g | continuation) - log rho + (motion, appearance and side log-LRs),

so a link is worth making when its cost (minus the log-LRs) is below the log prior odds `log_odds`, and the old
reward and log1p(g / 5) are replaced by `log_odds` and `gap_cost(g) = -log p(g) + log rho`.

p(g | continuation) is log-normal. Per session (first window, I4) it is fitted on the unambiguous cross-gap pairs
(`persons.gap_pairs`); c from the share of first-window tracklet starts that have no feasible predecessor at all (they
are new for sure; Laplace-smoothed); rho = tracklet ends per second in the first window. Fallbacks in config.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

LOG_SQRT_2PI = 0.5 * float(np.log(2.0 * np.pi))


@dataclass(frozen=True)
class LinkPrior:
    log_odds: float  # log P(continuation) / P(new person) of a tracklet start
    gap_mu: float  # log-normal p(g | continuation): mean of log g (log s)
    gap_sigma: float  # ... and its sigma
    log_rate: float  # log of the rate of tracklet ends (1/s): the "unrelated end" density
    n_pairs: int = 0  # pairs the gap fit used (0 = fallback)
    n_starts: int = 0  # starts the prior odds used (0 = fallback)

    def gap_logpdf(self, g: float) -> float:
        g = max(float(g), 1e-3)
        z = (np.log(g) - self.gap_mu) / self.gap_sigma
        return float(-0.5 * z * z - np.log(self.gap_sigma) - LOG_SQRT_2PI - np.log(g))

    def gap_cost(self, g: float) -> float:
        """-log [p(g | continuation) / rho]."""
        return -self.gap_logpdf(g) + self.log_rate


def fit_gap(gaps, sigma_min: float) -> tuple[float, float]:
    """ML log-normal (mu, sigma) of the gaps, sigma >= sigma_min."""
    lg = np.log(np.maximum(np.asarray(gaps, float), 1e-3))
    return float(np.mean(lg)), max(float(np.std(lg)), sigma_min)


def prior_odds(n_starts: int, n_new: int) -> float:
    """log [(continuations + 1) / (new + 1)] with continuations = starts - surely new (Laplace)."""
    return float(np.log((n_starts - n_new + 1.0) / (n_new + 1.0)))
