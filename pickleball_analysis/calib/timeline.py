"""Calibration over a clip: per-sample cameras, static-camera lock and drift check (SPEC §5.3).

Court keypoints arrive only on sampled frames. Walking the samples in time order:
- unlocked: every usable sample gets its own single-frame camera; once `calib.lock_min_samples` consecutive samples
  lie within `court.lock_motion_px` (mean kp distance to their median) the camera is locked and calibrated jointly;
- locked: every fresh sample is checked against the locked camera; error > `court.drift_reproj_px` on
  `calib.drift_confirm_samples` consecutive samples = the camera moved -> unlock and re-calibrate. A single
  disagreeing sample is treated as a detector glitch (no re-calibration).
After the walk each locked segment is re-fitted on all of its samples. If pinhole calibration fails on a sample the
M0 ground homography is used for it instead (warning logged, counted in the summary).

`at(frame)` returns the ground mapper (Camera or GroundHomography) in effect: the latest sample at or before the frame
(the first one before any sample).
"""

from __future__ import annotations

import bisect
import logging
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..config import Config
from ..types import FrameDetections
from .camera import Camera
from .ground import GroundHomography, fit_ground_homography
from .labels import relabel
from .solve import CalibrationError, calibrate, detect_label_mode, kp_mask

log = logging.getLogger(__name__)

SUGGEST_MANUAL = (
    "court model found fewer than {min_kps} confident keypoints on {n} of {m} sampled frames; for a fixed club camera "
    "run `pba calibrate VIDEO --out calib.json` once and analyse with `pba analyze VIDEO --calib calib.json`"
)


@dataclass
class Sample:
    frame: int
    t: float
    kps: np.ndarray  # label-corrected
    label_mode: str
    n_kps: int
    own: Camera | None = None  # single-frame calibration
    own_err: float | None = None
    mapper: Camera | GroundHomography | None = None
    source: str = "none"  # locked | frame | homography | none
    segment: int | None = None
    err_px: float | None = None  # kp reprojection error under the mapper in effect
    drift_rejected: bool = False

    @property
    def court_ok(self) -> bool:
        """The detection is a self-consistent court view (its own pinhole fit is good)."""
        return self.own is not None


@dataclass
class Segment:
    members: list[Sample] = field(default_factory=list)
    camera: Camera | None = None
    t_lock: float | None = None


class CalibrationTimeline:
    def __init__(self, image_size: tuple[int, int], method: str = "pinhole_m1") -> None:
        self.image_size = image_size
        self.method = method
        self.samples: list[Sample] = []
        self.segments: list[Segment] = []
        self.n_court_frames = 0
        self.n_weak = 0
        self.n_recalibrations = 0
        self.manual: Camera | None = None
        self.warnings: list[str] = []
        self._frames: list[int] = []
        self._mappers: list[Any] = []

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)
        log.warning(msg)

    # ---------------------------------------------------------------- lookup
    def _index(self) -> None:
        pairs = [(s.frame, s.mapper) for s in self.samples if s.mapper is not None]
        self._frames = [p[0] for p in pairs]
        self._mappers = [p[1] for p in pairs]

    def __len__(self) -> int:
        return len(self._mappers) if self.manual is None else 1

    def at(self, frame: int) -> Camera | GroundHomography | None:
        if self.manual is not None:
            return self.manual
        if not self._mappers:
            return None
        i = bisect.bisect_right(self._frames, frame) - 1
        return self._mappers[max(0, i)]

    def main_camera(self) -> Camera | None:
        """The camera covering the most samples (manual camera if given)."""
        if self.manual is not None:
            return self.manual
        best, n_best = None, 0
        for seg in self.segments:
            if seg.camera is not None and len(seg.members) > n_best:
                best, n_best = seg.camera, len(seg.members)
        if best is not None:
            return best
        own = [s.own for s in self.samples if s.own is not None and s.mapper is s.own]
        if not own:
            return None
        return sorted(own, key=lambda c: c.focal)[len(own) // 2]

    # ---------------------------------------------------------------- summary
    @property
    def status(self) -> str:
        if self.manual is not None:
            return "manual"
        if any(seg.camera is not None for seg in self.segments):
            return "locked"
        return "unlocked" if any(s.court_ok for s in self.samples) else "failed"

    def summary(self) -> dict[str, Any]:
        ok = [s for s in self.samples if s.court_ok and s.err_px is not None]
        errs = np.array([s.err_px for s in ok], dtype=float)
        cam = self.main_camera()
        own_f = [s.own.focal for s in self.samples if s.own is not None]
        locks = [seg.t_lock for seg in self.segments if seg.t_lock is not None]
        out: dict[str, Any] = {
            "status": self.status,
            "focal_px": cam.focal if cam is not None else None,
            "reproj_err_px": float(np.mean(errs)) if len(errs) else None,
            "locked": bool(self.manual is not None or any(seg.camera is not None for seg in self.segments)),
            "method": self.method,
            "n_court_samples": int(self.n_court_frames),
            "n_valid_samples": int(len(self.samples)),
            "n_court_ok": int(len(ok)),
            "n_weak_samples": int(self.n_weak),
            "reproj_err_median_px": float(np.median(errs)) if len(errs) else None,
            "reproj_err_max_px": float(np.max(errs)) if len(errs) else None,
            "n_segments": int(sum(seg.camera is not None for seg in self.segments)),
            "n_recalibrations": int(self.n_recalibrations),
            "n_drift_rejected": int(sum(s.drift_rejected for s in self.samples)),
            "n_fallback_homography": int(sum(s.source == "homography" for s in self.samples)),
            "n_unlocked_samples": int(sum(s.source == "frame" for s in self.samples)),
            "lock_t_s": float(min(locks)) if locks else None,
            "focal_median_px": float(np.median(own_f)) if own_f else None,
            "label_modes": dict(Counter(s.label_mode for s in self.samples)),
            "camera_center_m": cam.center.tolist() if cam is not None else None,
            "warnings": list(self.warnings),
        }
        if self.manual is not None:
            out["manual_residual_px"] = self.manual.info.get("mean_err_px")
            if not len(errs):
                out["reproj_err_px"] = self.manual.info.get("mean_err_px")
        return out

    def detail(self) -> dict[str, Any]:
        """Per-sample diagnostics + cameras (written to calibration.json)."""
        return {
            "summary": self.summary(),
            "manual_camera": self.manual.to_dict() if self.manual is not None else None,
            "segments": [
                {
                    "t_lock": seg.t_lock,
                    "frames": [m.frame for m in seg.members],
                    "camera": seg.camera.to_dict() if seg.camera is not None else None,
                }
                for seg in self.segments
            ],
            "samples": [
                {
                    "frame": s.frame,
                    "t": s.t,
                    "n_kps": s.n_kps,
                    "label_mode": s.label_mode,
                    "source": s.source,
                    "segment": s.segment,
                    "court_ok": s.court_ok,
                    "own_err_px": s.own_err,
                    "own_focal_px": s.own.focal if s.own is not None else None,
                    "err_px": s.err_px,
                    "drift_rejected": s.drift_rejected,
                }
                for s in self.samples
            ],
        }


# -------------------------------------------------------------------------------------------- building
def _own_camera(s: Sample, image_size: tuple[int, int], cfg: Config) -> None:
    try:
        cam = calibrate([s.kps], image_size, cfg)
    except CalibrationError as exc:
        log.debug("frame %d: single-frame calibration failed: %s", s.frame, exc)
        return
    err = cam.reprojection_error(s.kps, fix_labels=False)
    if np.isfinite(err) and err <= float(cfg.calib.max_frame_err_px):
        s.own, s.own_err = cam, float(err)


def _motion_ok(group: Sequence[Sample], kp_conf: float, max_px: float) -> bool:
    masks = np.array([kp_mask(s.kps, kp_conf) for s in group])
    common = masks.all(axis=0)
    if int(common.sum()) < 4:
        return False
    uv = np.array([s.kps[common, :2] for s in group])
    med = np.median(uv, axis=0)
    motion = np.linalg.norm(uv - med[None], axis=2).mean(axis=1)
    return bool(np.all(motion <= max_px))


def _lock(group: list[Sample], image_size: tuple[int, int], cfg: Config) -> Camera | None:
    try:
        return calibrate([s.kps for s in group], image_size, cfg)
    except CalibrationError as exc:
        log.warning("static lock: joint calibration failed (%s); staying unlocked", exc)
        return None


def _use_own_or_fallback(s: Sample, cfg: Config) -> None:
    if s.own is not None:
        s.mapper, s.source, s.err_px = s.own, "frame", s.own_err
        return
    if not bool(cfg.calib.fallback_homography):
        log.warning("frame %d: pinhole calibration failed; sample ignored", s.frame)
        return
    cc = cfg.court
    gh = fit_ground_homography(s.kps, cc.kp_conf, cc.min_kps, cc.ransac_px, cc.max_homography_err_px, frame=s.frame)
    if gh is None:
        log.warning("frame %d: pinhole calibration and ground-homography fallback both failed; sample ignored", s.frame)
        return
    log.warning(
        "frame %d: pinhole calibration failed; FALLBACK to the M0 ground homography for foot points (%.2f px)",
        s.frame,
        gh.reproj_err_px,
    )
    s.mapper, s.source, s.err_px = gh, "homography", float(gh.reproj_err_px)


def build_timeline(
    frames: Sequence[FrameDetections],
    image_size: tuple[int, int],
    cfg: Config,
    manual: Camera | None = None,
) -> CalibrationTimeline:
    size = (int(image_size[0]), int(image_size[1]))
    tl = CalibrationTimeline(size, method="manual" if manual is not None else "pinhole_m1")
    cc = cfg.court
    for fd in frames:
        if fd.court_kps is None:
            continue
        tl.n_court_frames += 1
        k = np.asarray(fd.court_kps, dtype=np.float64)
        if k.shape != (14, 3):
            continue
        n = int(kp_mask(k, float(cc.kp_conf)).sum())
        if n < int(cc.min_kps):
            tl.n_weak += 1
            continue
        mode, _ = detect_label_mode(k, size, float(cc.kp_conf))
        tl.samples.append(Sample(int(fd.frame), float(fd.t), relabel(k, mode), mode, n))
    if tl.n_court_frames and tl.n_weak > 0 and manual is None:
        msg = SUGGEST_MANUAL.format(min_kps=int(cc.min_kps), n=tl.n_weak, m=tl.n_court_frames)
        if tl.n_weak * 2 >= tl.n_court_frames:
            tl.warn(msg)
        else:
            log.info(msg)
    if manual is not None:
        tl.manual = manual
        for s in tl.samples:
            s.mapper, s.source = manual, "manual"
            s.err_px = float(manual.reprojection_error(s.kps, fix_labels=False))
            _own_camera(s, size, cfg)
        tl._index()
        return tl
    for s in tl.samples:
        _own_camera(s, size, cfg)
    _walk(tl, size, cfg)
    _finalise(tl, size, cfg)
    _check_unstable(tl, cfg)
    tl._index()
    return tl


def _check_unstable(tl: CalibrationTimeline, cfg: Config) -> None:
    """No static lock although there were enough good samples: either the camera moves (broadcast) or the court
    model's keypoints are wrong but self-consistent (e.g. a low club camera). Tell the user how to fix the latter."""
    ok = [s for s in tl.samples if s.court_ok and s.own is not None]
    if tl.segments or len(ok) < int(cfg.calib.lock_min_samples):
        return
    f = np.array([s.own.focal for s in ok])  # type: ignore[union-attr]
    spread = float((np.percentile(f, 90) - np.percentile(f, 10)) / np.median(f))
    tl.warn(
        f"no static-camera lock over {len(ok)} court samples (per-frame focal spread {100 * spread:.0f} %): the "
        "camera moves, or the court model is unreliable for this view. For a fixed club camera run "
        "`pba calibrate VIDEO --out calib.json` once and analyse with `pba analyze VIDEO --calib calib.json`"
    )


def _walk(tl: CalibrationTimeline, size: tuple[int, int], cfg: Config) -> None:
    cc, cb = cfg.court, cfg.calib
    n_lock, n_confirm = int(cb.lock_min_samples), int(cb.drift_confirm_samples)
    seg: Segment | None = None
    pending: list[Sample] = []  # unlocked candidates (court_ok only)
    drift: list[Sample] = []
    for s in tl.samples:
        if seg is not None and seg.camera is not None:
            err = seg.camera.reprojection_error(s.kps, fix_labels=False)
            agrees = bool(np.isfinite(err) and err <= float(cc.drift_reproj_px))
            if agrees or not s.court_ok:
                # a non-self-consistent detection cannot prove a camera move: keep the locked camera
                s.drift_rejected = not agrees
                if agrees:
                    for d in drift:  # earlier disagreement not confirmed -> detector glitch
                        d.drift_rejected = True
                        seg.members.append(d)
                    drift = []
                seg.members.append(s)
                continue
            drift.append(s)
            if len(drift) < n_confirm:
                continue
            log.warning(
                "camera moved at t=%.1f s (kp error %.1f px > %.1f): re-calibrating", s.t, err, cc.drift_reproj_px
            )
            tl.n_recalibrations += 1
            seg, pending, drift = None, [d for d in drift if d.court_ok], []
        elif s.court_ok:
            pending.append(s)
        pending = pending[-n_lock:]
        if len(pending) >= n_lock and _motion_ok(pending, float(cc.kp_conf), float(cc.lock_motion_px)):
            cam = _lock(pending, size, cfg)
            if cam is not None:
                seg = Segment(members=list(pending), camera=cam, t_lock=pending[-1].t)
                tl.segments.append(seg)
                log.info("static camera locked at t=%.1f s (focal %.1f px)", pending[-1].t, cam.focal)
                pending = []
    # unconfirmed drift at the end of the clip: those samples keep their own per-frame camera (_finalise)


def _finalise(tl: CalibrationTimeline, size: tuple[int, int], cfg: Config) -> None:
    for i, seg in enumerate(tl.segments):
        refit = _lock(seg.members, size, cfg) if len(seg.members) > 1 else None
        if refit is not None:
            seg.camera = refit
        for m in seg.members:
            m.segment, m.mapper, m.source = i, seg.camera, "locked"
            m.err_px = float(seg.camera.reprojection_error(m.kps, fix_labels=False))
    for s in tl.samples:
        if s.segment is None:
            _use_own_or_fallback(s, cfg)
