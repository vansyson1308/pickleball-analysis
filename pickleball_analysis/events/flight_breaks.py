"""Contacts as the breaks between flights, found for the whole track at once (docs/FLIGHT_BREAKS.md).

`hits.turns` tests one candidate time after another against fixed thresholds, so one pixel of noise decides whether a
contact exists. Here a track is a sequence of smooth flights and every way of cutting it is weighed at once:
Bayesian multiple change-point inference (Fearnhead 2006) over piecewise polynomials with shared cuts for u and v (HOPS,
Duan 2021; TT3D, Gossard 2025); the sum over all the cuts is exact, the continuity between flights an approximation. A break then has a probability, which moves a little when the pixels move a little.

- What a flight looks like comes from physics, not labels: launches over the court volume with gravity and drag, seen by
  this clip's calibrated camera (`flight_prior`).
- The ball does not jump: a flight starts where the one before it ended (`continued`; compared with their mean, and not
  normalised against the prior of the start, which makes a break 3 to 4 nats dearer: `flights.rate_per_s` is tuned with it).
- The noise is the clip's own, and grows with the ball's travel per frame (motion blur).
- A break is a floor bounce or a paddle contact by the likelihood of its two velocities: on the floor the depth is known,
  the vertical speed turns around and part of the horizontal speed is kept; a paddle can send the ball anywhere
  (`floor_odds`). Restitution and friction are integrated over their plausible range.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..config import Config
from ..geometry import COURT_LENGTH_M, COURT_WIDTH_M, NET_Y_M, net_height_at
from .hits import Contact, paddle_at

DEGREE = 5  # of the image polynomial of one flight (up to `flights.max_flight_s`, seen in perspective)
POWERS = np.arange(DEGREE + 1)
G = 9.81
SHORT = 6.0  # log cost of a flight seen in a single sample: it explains anything
# Launches of the flight prior: position over the court with margins (m), gamma speed (shape, scale m/s), heading and
# elevation spread (rad). Broad on purpose: they only say what a pickleball can do.
LAUNCHES, SPEED, HEADING, ELEVATION = 3000, (2.5, 3.2), 0.45, (0.25, 0.35)
# Velocities just before a contact (m/s, 1 sigma): along x, y and z.
SPREAD_FLOOR, SPREAD_PADDLE, FALL = np.array([5.0, 9.0, 2.5]), np.array([5.0, 9.0, 4.0]), -4.0
BOUNCES = [(keep, up) for keep in (0.5, 0.65, 0.8, 0.95) for up in (0.5, 0.62, 0.74, 0.86)]  # friction, restitution
VELOCITY_SLACK = 0.06  # relative error of an image velocity beyond the noise (the polynomial is not the flight)
PADDLE_ODDS, PADDLE_NEAR_M = 3.5, 0.25  # log odds of a contact with the detected paddle at the ball, and their reach
FLOOR_FAR = -5.0  # log odds below which a break out of every player's reach is not a floor contact either
NET_SPEED_LEFT = 0.6  # a ball stopped by the net keeps less than this share of its image speed, and falls


@dataclass
class Break:
    t: float
    uv: np.ndarray
    before: np.ndarray
    after: np.ndarray
    before_se: float
    after_se: float
    p: float  # probability that the ball's motion breaks here
    curve: np.ndarray  # position, velocity, curvature and velocity change of the two sides around t, for interpolation

    @property
    def significance(self) -> float:
        return float(np.linalg.norm(self.after - self.before) / np.hypot(self.before_se, self.after_se))


@dataclass
class Prior:
    """Gaussian prior of a flight's image polynomial, per image axis."""

    mean: np.ndarray  # (2, P)
    precision: np.ndarray  # (2, P, P)
    logdet: np.ndarray  # (2,) of the covariance


def flight_prior(camera, diagonal: float, cfg: Config) -> Prior:
    """What pickleball flights look like in this camera: mean and covariance of their image polynomials."""
    rng = np.random.default_rng(0)
    n, dt = LAUNCHES, 1 / 60
    steps = int(round(cfg.flights.max_flight_s / dt))
    p = np.c_[
        rng.uniform(-1.5, COURT_WIDTH_M + 1.5, n), rng.uniform(-2, COURT_LENGTH_M + 2, n), rng.uniform(0.05, 2.2, n)
    ]
    speed = 1.0 + rng.gamma(*SPEED, n)
    heading = np.where(rng.random(n) < 0.5, 0.5, -0.5) * np.pi + rng.normal(0, HEADING, n)
    up = rng.normal(*ELEVATION, n)
    v = speed[:, None] * np.c_[np.cos(heading) * np.cos(up), np.sin(heading) * np.cos(up), np.sin(up)]
    path, aloft = np.zeros((steps, n, 3)), np.zeros((steps, n), bool)
    alive = np.ones(n, bool)
    for k in range(steps):
        alive &= p[:, 2] > -0.05
        path[k], aloft[k] = p, alive
        a = -cfg.ball.drag_k * np.linalg.norm(v, axis=1, keepdims=True) * v - [0, 0, G]
        p, v = p + v * dt + 0.5 * a * dt**2, v + a * dt
    uv = camera.project(path.reshape(-1, 3)).reshape(steps, n, 2) / diagonal
    size = np.asarray(camera.image_size) / diagonal
    with np.errstate(invalid="ignore"):
        aloft &= ((uv > -0.05) & (uv < size + 0.05)).all(axis=2)
    seen = np.where(aloft.all(axis=0), steps, np.argmin(aloft, axis=0))
    design = (np.arange(steps)[:, None] * dt) ** POWERS
    ridge = np.diag(np.where(POWERS > 2, 1e-8, 0.0))
    curves = []
    for i in np.flatnonzero(seen >= 12):
        x = design[: seen[i]]
        curves.append(np.linalg.solve(x.T @ x + ridge, x.T @ uv[: seen[i], i]))
    if len(curves) < 100:  # a camera that sees no flights: say nothing about their shape
        return Prior(np.zeros((2, DEGREE + 1)), np.stack([np.eye(DEGREE + 1)] * 2), np.zeros(2))
    shape = np.array(curves)[:, 1:]
    limit = np.percentile(np.abs(shape), 98, axis=0)  # balls that graze the lens
    shape = np.clip(shape, -limit, limit)
    mean, cov = np.zeros((2, DEGREE + 1)), np.zeros((2, DEGREE + 1, DEGREE + 1))
    cov[:, 0, 0] = 1.0  # a flight can start anywhere
    for axis in range(2):
        mean[axis, 1:] = shape[:, :, axis].mean(axis=0)
        cov[axis, 1:, 1:] = np.cov(shape[:, :, axis].T) + np.diag(1e-4 * limit[:, axis] ** 2)
    return Prior(mean, np.linalg.inv(cov), np.linalg.slogdet(cov)[1])


def track_noise(paths: list[np.ndarray], cfg: Config) -> float:
    """The clip's localisation noise / image diagonal: robust scatter of the third differences of evenly sampled runs."""
    found = []
    for values in paths:
        t, uv = values[:, 1], values[:, 2:4]
        if len(t) < 8:
            continue
        step = np.diff(t)
        even = np.abs(step - np.median(step)) < 0.3 * np.median(step)
        third = uv[3:] - 3 * uv[2:-1] + 3 * uv[1:-2] - uv[:-3]
        found.append(third[even[:-2] & even[1:-1] & even[2:]].ravel())
    third = np.concatenate(found) if found else np.zeros(0)
    if len(third) < 30:
        return float(cfg.hits.noise_diag)
    return max(float(cfg.hits.noise_diag), 1.4826 * float(np.median(np.abs(third))) / np.sqrt(20))


def sample_noise(t: np.ndarray, uv: np.ndarray, noise: float, blur: float) -> np.ndarray:
    """Standard error of each sample: the localisation noise and a share of the ball's travel per frame."""
    travel = np.linalg.norm(np.diff(uv, axis=0), axis=1) / np.diff(t) * np.median(np.diff(t))
    padded = np.r_[travel[:1], travel[:1], travel, travel[-1:], travel[-1:]]
    return np.hypot(noise, blur * np.median(np.lib.stride_tricks.sliding_window_view(padded, 4), axis=1))


def evidence(t: np.ndarray, uv: np.ndarray, sigma: np.ndarray, prior: Prior, max_s: float):
    """(log evidence (n, L), coefficients (n, L, P, 2)): samples i..i+k as one flight that starts at sample i."""
    n = len(t)
    length = int((np.searchsorted(t, t + max_s, side="right") - np.arange(n)).max())
    log_e = np.full((n, length), -np.inf)
    coefficients = np.zeros((n, length, DEGREE + 1, 2))
    for lo in range(0, n, 256):  # blocks: the normal equations of a long run do not fit in memory at once
        start = np.arange(lo, min(lo + 256, n))
        index = start[:, None] + np.arange(length)
        inside = index < n
        index = np.minimum(index, n - 1)
        dt = np.where(inside, t[index] - t[start, None], 0.0)
        inside &= dt <= max_s
        weight = np.where(inside, 1 / sigma[index], 0.0)
        x = dt[..., None] ** POWERS * weight[..., None]
        normal = np.cumsum(x[..., :, None] * x[..., None, :], axis=1)
        total = -np.cumsum(np.log(2 * np.pi * sigma[index] ** 2), axis=1)
        for axis in range(2):
            y = uv[index, axis] * weight - x @ prior.mean[axis]
            a = normal + prior.precision[axis]
            b = np.cumsum(x * y[..., None], axis=1)
            c = np.linalg.solve(a, b[..., None])[..., 0]
            total -= 0.5 * (np.cumsum(y**2, axis=1) - (b * c).sum(-1) + np.linalg.slogdet(a)[1] + prior.logdet[axis])
            coefficients[start, :, :, axis] = c + prior.mean[axis]
        log_e[start] = np.where(inside, total, -np.inf)
    return log_e, coefficients


def log_sum(a: np.ndarray) -> float:
    top = a.max(initial=-np.inf)
    return float(top + np.log(np.exp(a - top).sum())) if np.isfinite(top) else -np.inf


class Hazard:
    """Breaks as a Poisson process: log costs of a break, or none, in the gap before each sample."""

    def __init__(self, t: np.ndarray, rate: float):
        step = np.maximum(np.diff(t, prepend=t[0]), 1e-6)
        self.cut = np.r_[np.log(-np.expm1(-rate * step)), 0.0]
        self.none = np.r_[0.0, np.cumsum(-rate * step)]

    def flight(self, first, last):
        """No break inside samples first..last; a flight of one sample is costly."""
        return self.none[last + 1] - self.none[first + 1] - SHORT * (last == first)


def forward(j: int, f: np.ndarray, log_e: np.ndarray, hazard: Hazard):
    """The flights that can end at sample j - 1 and the log weight of the best past of each."""
    first = np.arange(j - 1, max(-1, j - 1 - log_e.shape[1]), -1)
    return first, f[first] + log_e[first, j - 1 - first] + hazard.flight(first, np.full(len(first), j - 1))


def continued(t, sigma, log_e, coefficients, hazard: Hazard) -> np.ndarray:
    """The evidence of each flight given that it starts where the flights before it end: in one forward pass, the start of
    the flights from sample j is compared with the end of the flights up to j - 1, weighed by their probability."""
    n, length = log_e.shape
    out, f = log_e.copy(), np.full(n, -np.inf)
    f[0] = 0.0
    slope = POWERS * 1.0
    for j in range(1, n):
        first, s = forward(j, f, out, hazard)
        f[j] = log_sum(s) + hazard.cut[j]
        w = np.exp(s - s.max())
        first, w = first[w > 1e-4], w[w > 1e-4]
        w /= w.sum()
        gap = t[j] - t[j - 1]
        at = (t[j - 1] + gap / 2 - t[first])[:, None]
        past = coefficients[first, j - 1 - first]
        ends = np.einsum("mp,mpa->ma", at**POWERS, past)
        speed = w @ np.einsum("mp,mpa->ma", slope * at ** np.maximum(POWERS - 1, 0), past)
        ahead = coefficients[j, : min(length, n - j)]
        starts = np.einsum("p,mpa->ma", (-gap / 2) ** POWERS, ahead)
        mean = w @ ends
        # the cut lies anywhere in the gap: the two curves meet there, not at its middle
        spread = w @ (ends - mean) ** 2 + 4 * sigma[j] ** 2 + (ahead[:, 1] - speed) ** 2 * gap**2 / 12
        out[j, : len(ahead)] -= (0.5 * (starts - mean) ** 2 / spread + 0.5 * np.log(2 * np.pi * spread)).sum(axis=1)
    return out


def break_probability(log_e: np.ndarray, hazard: Hazard) -> np.ndarray:
    """P(a break in the gap before sample j | the whole track), summed over every segmentation (forward-backward)."""
    n, length = log_e.shape
    f, b = np.full(n + 1, -np.inf), np.full(n + 1, -np.inf)
    f[0] = b[n] = 0.0
    for j in range(1, n + 1):
        f[j] = log_sum(forward(j, f, log_e, hazard)[1]) + hazard.cut[j]
    for j in range(n - 1, -1, -1):
        last = np.arange(j, min(n, j + length))
        b[j] = log_sum(log_e[j, last - j] + hazard.flight(j, last) + hazard.cut[last + 1] + b[last + 1])
    p = np.exp(np.minimum(f[:n] + b[:n] - f[n], 0.0))
    p[0] = 0.0
    return p


def clusters(t: np.ndarray, p: np.ndarray, window: float, least: float) -> list[tuple[float, float]]:
    """(time, probability) of the breaks: the probability within +-window of a gap, most certain first."""
    gap = np.r_[t[0], 0.5 * (t[1:] + t[:-1])]
    first, last = np.searchsorted(gap, gap - window, side="left"), np.searchsorted(gap, gap + window, side="right")
    left, found = p.copy(), []
    for _ in range(len(t)):
        total = np.r_[0.0, np.cumsum(left)]
        mass = total[last] - total[first]
        j = int(np.argmax(np.minimum(mass, 1.0) + 0.2 * left))  # of equal windows, the one on a peak
        if mass[j] < least:
            break
        own = np.zeros(len(t), bool)
        own[first[j] : last[j]] = True
        if mass[j] >= 1.2:  # two breaks close together
            own &= np.abs(gap - gap[j]) <= window / 2
        found.append((float(left[own] @ gap[own] / left[own].sum()), float(min(mass[j], 1.0))))
        left[np.abs(gap - gap[j]) <= 1.25 * window] = 0.0
    return sorted(found)


def hinge(t, uv, noise, clock, window):
    """Time and curve of two flights joined at a point within +-window of `clock` (common curvature), or None."""
    step, best = float(np.median(np.diff(t))) / 8, None
    ridge = np.diag([1e-12, 1e-12, noise**2, 1e-12])
    for s in np.arange(max(clock - window, t[1]), min(clock + window, t[-2]) + step, step):
        dt = t - s
        if min((dt < 0).sum(), (dt > 0).sum()) < 2:
            continue
        x = np.c_[np.ones(len(dt)), dt, dt**2, np.maximum(dt, 0)]
        c = np.linalg.solve(x.T @ x + ridge, x.T @ uv)
        loss = float(np.sum((uv - x @ c) ** 2) + np.sum(ridge @ c**2))
        if best is None or loss < best[0]:
            best = loss, float(s), c
    return best and best[1:]


def velocity(t, uv, sigma, prior: Prior, clock: float) -> tuple[np.ndarray, float]:
    """Image velocity at `clock` of the flight seen in these samples, and its standard error."""
    x = (t - t[0])[:, None] ** POWERS / sigma[:, None]
    d = POWERS * (clock - t[0]) ** np.maximum(POWERS - 1, 0)
    v, variance = np.zeros(2), 0.0
    for axis in range(2):
        inverse = np.linalg.inv(x.T @ x + prior.precision[axis])
        mean = prior.mean[axis]
        v[axis] = d @ (mean + inverse @ (x.T @ (uv[:, axis] / sigma - x @ mean)))
        variance = max(variance, float(d @ inverse @ d))
    return v, float(np.sqrt(variance))


def find_breaks(values: np.ndarray, prior: Prior, noise: float, cfg: Config, least: float = 0.05) -> list[Break]:
    """The breaks of one track (rows: frame index, seconds, u and v / diagonal, confidence), with their probability."""
    t, uv = values[:, 1], values[:, 2:4]
    if len(t) < 6:
        return []
    fc, w = cfg.flights, cfg.hits.fit_window_s
    sigma, hazard = sample_noise(t, uv, noise, fc.blur), Hazard(t, fc.rate_per_s)
    log_e, coefficients = evidence(t, uv, sigma, prior, fc.max_flight_s)
    p = break_probability(continued(t, sigma, log_e, coefficients, hazard), hazard)
    found = clusters(t, p, fc.window_s, least)
    clocks = np.r_[-np.inf, [c for c, _ in found], np.inf]
    result: list[Break] = []
    for k, (clock, mass) in enumerate(found, start=1):
        middle = int(np.searchsorted(t, clock))
        lo = min(int(np.searchsorted(t, max(clock - w, clocks[k - 1]))), max(middle - 2, 0))
        hi = max(int(np.searchsorted(t, min(clock + w, clocks[k + 1]), side="right")), min(middle + 2, len(t)))
        # a contact hidden in a gap of the track can be anywhere in it
        reach = max(fc.window_s, (t[middle] - t[middle - 1]) / 2 if 0 < middle < len(t) else 0.0)
        fit = hinge(t[lo:hi], uv[lo:hi], noise, clock, reach) if hi - lo >= 4 else None
        if fit is None or np.linalg.norm(fit[1][3]) * w < cfg.hits.min_turn_diag:
            continue
        s, curve = fit
        if result and s - result[-1].t < cfg.hits.separation_s:  # two readings of one break
            if mass <= result[-1].p:
                continue
            result.pop()
        middle = int(np.searchsorted(t, s))
        a = min(int(np.searchsorted(t, result[-1].t if result else -np.inf)), middle - 2)
        b = max(int(np.searchsorted(t, clocks[k + 1])), middle + 2)
        before = velocity(t[a:middle], uv[a:middle], sigma[a:middle], prior, s)
        after = velocity(t[middle:b], uv[middle:b], sigma[middle:b], prior, s)
        result.append(Break(s, curve[0], before[0], after[0], before[1], after[1], mass, curve))
    return result


def paddle_odds(distance_m: float) -> float:
    return float(PADDLE_ODDS * np.exp(-((distance_m / PADDLE_NEAR_M) ** 2)))


def accepted(b: Break, paddle_m: float, cfg: Config) -> bool:
    """A break is a candidate when it changes the velocity significantly (a ball held beside a paddle sways without a
    contact) and is more likely than not, given its probability and a paddle seen at the ball."""
    if b.significance < cfg.flights.min_significance:
        return False
    p = float(np.clip(b.p, 1e-6, 1 - 1e-6))
    return np.log(p / (1 - p)) + paddle_odds(paddle_m) > 0


def _density(y: np.ndarray, mean: np.ndarray, cov: np.ndarray) -> float:
    r = y - mean
    return -0.5 * float(r @ np.linalg.solve(cov, r) + np.linalg.slogdet(cov)[1] + len(y) * np.log(2 * np.pi))


def _pixels_per_metre(camera, xyz: np.ndarray, h: float = 0.05) -> np.ndarray:
    """(2, 3): image motion per metre of motion at a point."""
    uv = camera.project(xyz + np.r_[np.zeros((1, 3)), h * np.eye(3)])
    return (uv[1:] - uv[0]).T / h


def floor_odds(b: Break, camera, diagonal: float, body: np.ndarray) -> float:
    """Log odds floor : paddle from the two image velocities. `body`: the hitter's reach centre (his depth)."""
    y = np.r_[b.before, b.after] * diagonal
    slack = VELOCITY_SLACK * np.linalg.norm(np.abs(b.before) + np.abs(b.after)) * diagonal / 2
    error = np.diag(np.repeat([b.before_se, b.after_se], 2) ** 2 * diagonal**2 + slack**2 + 1.0)
    floor = -np.inf
    ground = camera.image_to_ground([b.uv * diagonal])[0]
    if np.isfinite(ground).all() and np.abs(ground - [COURT_WIDTH_M / 2, NET_Y_M]).max() < 2 * COURT_LENGTH_M:
        j = _pixels_per_metre(camera, np.r_[ground, 0.0])
        spread, fall = np.diag(SPREAD_FLOOR**2), np.array([0.0, 0.0, FALL])
        terms = []
        for keep, up in BOUNCES:
            h = np.r_[j, j @ np.diag([keep, keep, -up])]
            terms.append(_density(y, h @ fall, h @ spread @ h.T + error))
        floor = log_sum(np.array(terms)) - np.log(len(terms))
    j = _pixels_per_metre(camera, body)
    each = j @ np.diag(SPREAD_PADDLE**2) @ j.T
    return floor - _density(y, np.zeros(4), np.kron(np.eye(2), each) + error)


def stopped_by_net(b: Break, camera, diagonal: float) -> bool:
    """The ball is in front of the net's image, loses most of its speed and falls."""
    ground = np.r_[camera.image_to_ground([b.uv * diagonal])[0], 0.0]
    posts = np.array([0.0, COURT_WIDTH_M])
    base = camera.project(np.c_[posts, [NET_Y_M] * 2, [0.0, 0.0]])
    tape = camera.project(np.c_[posts, [NET_Y_M] * 2, [net_height_at(x) for x in posts]])
    if not (np.isfinite(ground).all() and np.isfinite(base).all() and np.isfinite(tape).all()):
        return False
    along = (b.uv[0] * diagonal - base[0, 0]) / (base[1, 0] - base[0, 0])
    if not 0 <= along <= 1:
        return False
    low, high = (float(e[0, 1] + along * (e[1, 1] - e[0, 1])) for e in (base, tape))
    up = camera.project([ground + [0, 0, 1]])[0] - b.uv * diagonal
    slowed = np.linalg.norm(b.after) < NET_SPEED_LEFT * np.linalg.norm(b.before)
    return bool(high - 2 <= b.uv[1] * diagonal <= low + 2 and slowed and b.after @ up < 0)


def kind(b: Break, camera, diagonal: float, distance_m: float, paddle_m: float, body: np.ndarray, cfg: Config):
    """'bounce', 'hit' or None (the net, or a break that fits neither)."""
    if stopped_by_net(b, camera, diagonal):
        return None
    if distance_m <= cfg.hits.max_player_dist_m and np.isfinite(body).all():
        return "bounce" if floor_odds(b, camera, diagonal, body) > paddle_odds(paddle_m) else "hit"
    ground = camera.image_to_ground([b.uv * diagonal])[0]
    if not np.isfinite(ground).all():
        return None
    return "bounce" if floor_odds(b, camera, diagonal, np.r_[ground, 1.0]) > FLOOR_FAR else None


def segmented(camera, cfg: Config) -> bool:
    """Breaks between flights need the camera in 3-D; with a fallback homography the local tests are kept."""
    return cfg.flights.breaks == "segmented" and hasattr(camera, "project") and hasattr(camera, "ray")


def contact_finder(paths, reach, paddles: dict, timeline, times, frames, diagonal: float, cfg: Config):
    """track -> [(contact, kind, player, index)] of its likely breaks, or None when the local tests apply. `paths`: the
    clip's tracks, for its noise."""
    if cfg.flights.breaks not in ("segmented", "local"):
        raise ValueError(f"flights.breaks must be 'segmented' or 'local', not {cfg.flights.breaks!r}")
    main = timeline.main_camera()
    if not segmented(main, cfg):
        return None
    prior, noise = flight_prior(main, diagonal, cfg), track_noise(paths, cfg)

    def find(part: np.ndarray) -> list:
        contacts = []
        for b in find_breaks(part, prior, noise, cfg):
            i = int(np.argmin(abs(times - b.t)))
            pixel, camera = b.uv * diagonal, timeline.at(int(frames[i]))
            distance, pid = reach.nearest(np.array([i]), pixel[None])
            paddle_m, holder = paddle_at(paddles, i, pixel)
            if not segmented(camera, cfg) or not accepted(b, paddle_m, cfg):
                continue
            body = reach.centers[i, pid[0]] if pid[0] >= 0 else np.full(3, np.nan)
            what = kind(b, camera, diagonal, distance[0], paddle_m, body, cfg)
            if what is None:
                continue
            curve = np.vstack([b.curve, np.zeros(2)])
            c = Contact(b.t, b.uv, b.before, b.after, curve, float(np.hypot(b.before_se, b.after_se)))
            if paddle_m <= cfg.hits.paddle_dist_m:
                pid[0] = c.player_hint = holder
            contacts.append((c, what, int(pid[0]), i))
        return contacts

    return find
