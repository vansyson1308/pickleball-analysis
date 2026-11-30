"""Maximum-likelihood fit of the rally decoder's transition constants and the in-play prior correction (ACCEPTANCE M4
round 1 A; Questions 28, 32), used by tools/train_contact_scorer.py; the result goes into the scorer's model file.

The likelihood is the verified corpus's under the decoder. A labelled candidate's labels admit some (label, next state)
cells; the corpus's log-likelihood is log Z(labels) - log Z, both forward-backward sums over the expanded states of the
whole clip (`rally_decode.transitions` / `weights`: the decoder's first pass; `point_anchors`' block re-decodes are
not modelled). A label may be wrong: it matches the true
cell with probability 1 - eps (eps is fitted with the rest and not used by the product). The emissions come from scorer
heads that did not see the candidate's time block (out-of-fold), so the constants match held-out evidence. Apart from
the kinks of a cell's max over its alternatives the gradient is exact: E[features | labels] - E[features].

Two domains (ACCEPTANCE M4 round 2 A, Answer 33): the verified D-PUB corpus and simulator truth. They share the
transition constants (four from M5 round 3); each has its own in-play prior and label noise in the fit only (the product uses the D-PUB
prior everywhere). `fixed` holds parameters at given values (M5 Answer 48: the serve-fault constant alone). A simulator clip is labelled throughout, and also says where its rallies begin and end: the state
before a rally's first candidate is dead time, before its later candidates play. A clip's log-likelihood enters with
its domain weight.
Parameters: miss, start, end, serve_fault (log-odds, `scorer.TRANSITIONS`); prior and logit(eps) of D-PUB; prior and
logit(eps) of the simulator."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, logsumexp

from pickleball_analysis.events import rally_decode as R
from pickleball_analysis.events import scorer

NC = len(scorer.TRANSITIONS)  # the decoder's constants, first in the parameters
BOUNDS = [(0.0, 12.0)] * NC + [(-10.0, 10.0), (-9.0, 0.0)] * 2  # costs >= 0; eps between 1e-4 and 0.5
DOMAIN = {"pub": NC, "sim": NC + 2}  # where a domain's prior and logit(eps) sit in the parameters


@dataclass
class Clip:
    name: str
    steps: list  # rally_decode.Step per candidate
    costs: list  # emission costs per candidate (prior 0), out-of-fold
    masks: dict  # candidate index -> admitted (label, next) cells, flat over (label, next state)
    domain: str = "pub"
    weight: float = 1.0
    before: dict = field(default_factory=dict)  # candidate index -> "dead" | "live": the state before it (simulator)


def admissible(labels: list, n_states: int, kind: str | None, play: int | None) -> np.ndarray | None:
    """(label, next state) cells an item's labels admit; a type this candidate cannot take keeps only the in-play label;
    None when nothing is left."""
    kinds = np.array([lab.kind for lab in labels])
    want = {"paddle": "hit", "floor": "bounce", "none": "none"}.get(kind)
    kind = kind if want in kinds else None
    if kind is None and play is None:
        return None
    live = np.arange(n_states) % R.HALF != R.DEAD
    dead = (kinds == "none")[:, None] & ~live[None, :]
    if kind is None:
        mask = ~dead if play == 1 else dead
    else:
        typed = np.repeat((kinds == want)[:, None], n_states, axis=1)
        if kind == "none":
            mask = typed & live[None, :] if play == 1 else dead if play == 0 else typed
        else:
            mask = typed if play == 1 else dead if play == 0 else typed | dead
    return mask.ravel() if mask.any() else None


def _before(state: str | None, size: int) -> np.ndarray:
    live = np.arange(size) % R.HALF != R.DEAD
    return np.ones(size, dtype=bool) if state is None else live if state == "live" else ~live


def _pass(ws: list, steps: list, firsts: list, masks: dict):
    """log Z, E[(-coef, play)] and E[admitted cells] of one forward-backward over weights `ws`; a mask is the admitted
    (prev, label, next) cells, flat."""
    size = ws[0].shape[0]
    init = np.where(np.arange(size) == R.DEAD, 0.0, -np.inf)
    alpha, prev = [], init
    for w in ws:
        prev = logsumexp(prev[:, None, None] + w, axis=(0, 1))
        alpha.append(prev)
    logz, beta, grad, admitted = logsumexp(alpha[-1]), np.zeros(size), np.zeros(NC + 1), 0.0
    for i in range(len(ws) - 1, -1, -1):
        before = alpha[i - 1] if i else init
        cells = steps[i].cell[firsts[i]]
        p = np.exp((before[:, None, None] + ws[i] + beta[None, None, :]).ravel()[cells] - logz)
        grad += np.r_[-(p @ steps[i].coef[firsts[i]]), p @ steps[i].play[firsts[i]]]
        if i in masks:
            admitted += p @ masks[i][cells]
        beta = logsumexp(ws[i] + beta[None, None, :], axis=(1, 2))
    return logz, grad, admitted


def clip_loglik(clip: Clip, params: np.ndarray) -> tuple[float, np.ndarray]:
    """The clip's corpus log-likelihood and its gradient in `params`, both times the clip's domain weight."""
    k = DOMAIN[clip.domain]
    theta, prior, eps = params[:NC], params[k], expit(params[k + 1])
    filled = [R.weights(s, theta, c - prior) for s, c in zip(clip.steps, clip.costs, strict=True)]
    ws, firsts = [w for w, _ in filled], [f for _, f in filled]
    free, grad_free, _ = _pass(ws, clip.steps, firsts, {})
    clamped, full = list(ws), {}
    for i, mask in clip.masks.items():
        size = ws[i].shape[0]
        cells = _before(clip.before.get(i), size)[:, None, None] & mask.reshape(ws[i].shape[1:])[None]
        full[i] = cells.ravel()
        clamped[i] = ws[i] + np.where(cells, np.log1p(-eps), np.log(eps))
    held, grad_held, admitted = _pass(clamped, clip.steps, firsts, full)
    n = len(clip.masks)
    grad = np.zeros(len(params))
    grad[:NC], grad[k] = (grad_held - grad_free)[:NC], (grad_held - grad_free)[NC]
    grad[k + 1] = (n - admitted) * (1 - eps) - admitted * eps
    return clip.weight * (held - free), clip.weight * grad


def fit(clips: list[Clip], start: np.ndarray, log, fixed: dict | None = None) -> tuple[np.ndarray, float, dict]:
    """Maximise the corpus log-likelihood over the clips from `start`, the parameters in `fixed` (index -> value) held;
    returns the parameters, the log-likelihood and how the optimiser ended (converged, iterations)."""
    start = np.array(start, dtype=float)
    bounds = list(BOUNDS)
    for i, v in (fixed or {}).items():
        start[i], bounds[i] = v, (v, v)

    def objective(params):
        total, grad = 0.0, np.zeros(len(params))
        for clip in clips:
            value, g = clip_loglik(clip, params)
            total, grad = total + value, grad + g
        log(f"    fit: miss {params[0]:.3f} start {params[1]:.3f} end {params[2]:.3f} serve fault {params[3]:.3f} "
            f"prior {params[4]:.3f} eps {expit(params[5]):.4f}; simulator prior {params[6]:.3f} "
            f"eps {expit(params[7]):.4f}: log-likelihood {total:.3f}")  # fmt: skip
        return -total, -grad

    res = minimize(objective, start, jac=True, method="L-BFGS-B", bounds=bounds, options=dict(maxiter=60))
    log(f"    optimiser: converged {bool(res.success)} after {int(res.nit)} iterations ({res.message})")
    return res.x, float(-res.fun), dict(converged=bool(res.success), iterations=int(res.nit))
