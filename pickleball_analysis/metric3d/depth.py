"""Metric monocular depth: MoGe-2 (Wang et al., arXiv:2507.02546; code and weights MIT, Microsoft) run through
onnxruntime, then grounded with MAGE (arXiv:2612.17342): x_i = s · y_i, where y_i is a ruler's length *in the depth
model's own 3-D* and x_i its known length, so the posterior over s corrects the depth model's metric scale (MAGE §3,
the paper's own use: MoGe-2 is its baseline). The papers' learned pieces (LingBot-Depth, MAGE's agent) are not
released; MoGe-2 ViT-S (35 M parameters, CPU-friendly) stands in for the metric depth network.

The ONNX graph (microsoft/moge-2-vits-normal-onnx) is MoGe's raw ``forward``: an *affine* point map (z up to a
shift), a validity mask and a metric scale. ``postprocess`` is a numpy port of MoGe-2's ``infer`` post-processing
(moge/model/v2.py, moge/utils/geometry_numpy.py): recover focal and z-shift by least squares
min |f · xy / (z + shift) − uv| on a 64×64 nearest-downsampled map of valid pixels, re-project the depth with the
recovered intrinsics (``force_projection``), multiply by the metric scale.

Nothing here is needed by default: weights are fetched on demand (``fetch_moge``) and every caller works without them.
Same module as vansyson1308/athletics-tracking (D-051).
"""

from __future__ import annotations

import hashlib
import json
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MOGE_REPO = "microsoft/moge-2-vits-normal-onnx"
HF = "https://huggingface.co"
NUM_TOKENS = 1800  # MoGe's own export example; its default range is 1200–3600 (more = finer, slower)
MAX_SIDE = 640  # [ours] longest image side fed to the network on CPU (the model takes any resolution)
DOWNSAMPLE = 64  # MoGe recover_focal_shift: 64×64 map for the focal / shift solve


@dataclass
class DepthResult:
    points: np.ndarray  # (H, W, 3) metric camera frame, OpenCV axes (x right, y down, z forward); nan = invalid
    depth: np.ndarray  # (H, W) metric z; nan = invalid
    mask: np.ndarray  # (H, W) bool
    K: np.ndarray  # (3, 3) intrinsics in pixels of *this* map
    metric_scale: float  # the network's own metric scale (already applied to points / depth)
    focal_rel: float  # focal relative to half the image diagonal (MoGe's convention)

    @property
    def size(self) -> tuple[int, int]:
        return self.depth.shape[1], self.depth.shape[0]

    def rescaled(self, s: float) -> DepthResult:
        """The same reconstruction with every length multiplied by s (MAGE's correction)."""
        return DepthResult(self.points * s, self.depth * s, self.mask, self.K, self.metric_scale * s, self.focal_rel)

    def point_at(self, uv, image_size: tuple[int, int] | None = None, radius: int = 2) -> np.ndarray:
        """Median 3-D point in a (2r+1)² window around pixel(s) uv (..., 2) given in an image of ``image_size``
        (w, h; default = this map). nan where the window has no valid point."""
        uv = np.asarray(uv, float)
        w, h = self.size
        if image_size is not None:
            uv = uv * np.array([w / image_size[0], h / image_size[1]])
        flat = uv.reshape(-1, 2)
        out = np.full((len(flat), 3), np.nan)
        for k, (u, v) in enumerate(flat):
            iu, iv = int(round(u)), int(round(v))
            if not (0 <= iu < w and 0 <= iv < h):
                continue
            win = self.points[max(iv - radius, 0) : iv + radius + 1, max(iu - radius, 0) : iu + radius + 1].reshape(
                -1, 3
            )
            win = win[np.isfinite(win).all(axis=1)]
            if len(win):
                out[k] = np.median(win, axis=0)
        return out.reshape(*uv.shape[:-1], 3)


def view_plane_uv(width: int, height: int) -> np.ndarray:
    """MoGe normalized_view_plane_uv: corners at (∓w/diag, ∓h/diag) scaled by (n−1)/n."""
    ar = width / height
    sx, sy = ar / np.sqrt(1 + ar**2), 1 / np.sqrt(1 + ar**2)
    u = np.linspace(-sx * (width - 1) / width, sx * (width - 1) / width, width)
    v = np.linspace(-sy * (height - 1) / height, sy * (height - 1) / height, height)
    return np.stack(np.meshgrid(u, v, indexing="xy"), axis=-1)


def _nearest_down(a: np.ndarray, size: int = DOWNSAMPLE) -> np.ndarray:
    h, w = a.shape[:2]
    iy = np.minimum((np.arange(size) + 0.5) * h / size, h - 1).astype(int)
    ix = np.minimum((np.arange(size) + 0.5) * w / size, w - 1).astype(int)
    return a[iy][:, ix]


def solve_focal_shift(uv: np.ndarray, xyz: np.ndarray, focal: float | None = None) -> tuple[float, float]:
    """min over (shift[, focal]) of |focal · xy / (z + shift) − uv| (MoGe solve_optimal_focal_shift / _shift);
    for a given shift the best focal is closed-form, the 1-D shift is solved by least squares (LM, x0 = 0)."""
    from scipy.optimize import least_squares

    uv, xy, z = uv.reshape(-1, 2), xyz[..., :2].reshape(-1, 2), xyz[..., 2].reshape(-1)

    def best_f(shift):
        p = xy / (z + shift)[:, None]
        return float((p * uv).sum() / np.square(p).sum()) if focal is None else float(focal), p

    def res(x):
        f, p = best_f(x[0])
        return (f * p - uv).ravel()

    shift = float(least_squares(res, x0=[0.0], ftol=1e-3, method="lm").x[0])
    return best_f(shift)[0], shift


def postprocess(
    points_affine: np.ndarray, mask_prob: np.ndarray | None, metric_scale: float, fov_x_deg: float | None = None
) -> DepthResult:
    """MoGe-2 ``infer`` post-processing on one image: (H, W, 3) affine points, (H, W) mask probability, scalar scale."""
    pts = np.asarray(points_affine, float)
    h, w = pts.shape[:2]
    ar = w / h
    mask = (np.asarray(mask_prob) > 0.5) if mask_prob is not None else np.ones((h, w), bool)
    uv = view_plane_uv(w, h)
    p_lr, uv_lr, m_lr = _nearest_down(pts), _nearest_down(uv), _nearest_down(mask)
    p_lr, uv_lr = p_lr[m_lr], uv_lr[m_lr]
    if fov_x_deg is None:
        focal, shift = (1.0, 0.0) if len(p_lr) < 2 else solve_focal_shift(uv_lr, p_lr)
    else:
        focal = ar / np.sqrt(1 + ar**2) / np.tan(np.deg2rad(fov_x_deg) / 2)
        shift = 0.0 if len(p_lr) < 2 else solve_focal_shift(uv_lr, p_lr, focal)[1]
    depth = pts[..., 2] + shift
    mask = mask & (depth > 0)
    # normalized intrinsics (MoGe): fx = f/2·√(1+ar²)/ar, fy = f/2·√(1+ar²), centre (0.5, 0.5) → pixels of this map
    fx = focal / 2 * np.sqrt(1 + ar**2) / ar * w
    fy = focal / 2 * np.sqrt(1 + ar**2) * h
    K = np.array([[fx, 0.0, 0.5 * w], [0.0, fy, 0.5 * h], [0.0, 0.0, 1.0]])
    depth = depth * metric_scale
    u, v = np.meshgrid(np.arange(w) + 0.5, np.arange(h) + 0.5, indexing="xy")  # pixel centres, normalized → px
    points = np.stack([(u - K[0, 2]) / fx * depth, (v - K[1, 2]) / fy * depth, depth], axis=-1)
    points[~mask] = np.nan
    depth = np.where(mask, depth, np.nan)
    return DepthResult(points, depth, mask, K, float(metric_scale), float(focal))


class MoGeOnnx:
    """onnxruntime session on MoGe-2's exported ``forward`` (inputs ``image`` (1, 3, H, W) RGB in [0, 1] and
    ``num_tokens``; outputs ``points``, ``normal``, ``mask``, ``metric_scale``)."""

    def __init__(self, path: str | Path, num_tokens: int = NUM_TOKENS, max_side: int = MAX_SIDE, threads: int = 0):
        import onnxruntime as ort

        so = ort.SessionOptions()
        if threads:
            so.intra_op_num_threads = threads
        self.session = ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.session.get_inputs()}
        self.outputs = [o.name for o in self.session.get_outputs()]
        self.num_tokens, self.max_side = num_tokens, max_side

    def __call__(self, rgb: np.ndarray, fov_x_deg: float | None = None) -> DepthResult:
        import cv2

        img = np.asarray(rgb)
        h, w = img.shape[:2]
        k = min(1.0, self.max_side / max(h, w))
        if k < 1.0:
            size = (max(int(round(w * k)), 14), max(int(round(h * k)), 14))
            img = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
        x = (img.astype(np.float32) / 255.0).transpose(2, 0, 1)[None]
        feed = {"image": x}
        if "num_tokens" in self.inputs:
            feed["num_tokens"] = np.array(self.num_tokens, dtype=np.int64)
        out = dict(zip(self.outputs, self.session.run(None, feed), strict=True))
        mask = out.get("mask")
        return postprocess(
            out["points"][0],
            None if mask is None else np.asarray(mask)[0],
            float(np.asarray(out.get("metric_scale", 1.0)).reshape(-1)[0]),
            fov_x_deg,
        )


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_moge(cache_dir: str | Path, repo: str = MOGE_REPO, timeout_s: float = 60.0) -> Path:
    """Download MoGe-2's official ONNX export once into ``cache_dir`` (Hugging Face Hub, files listed by the Hub API)
    and return the .onnx path. A sidecar ``moge.json`` keeps the SHA-256 of what was downloaded; a later file that
    no longer matches it is refused."""
    cache = Path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    side = cache / "moge.json"
    if side.exists():
        rec = json.loads(side.read_text())
        path = cache / rec["onnx"]
        if all((cache / n).exists() and _sha256(cache / n) == d for n, d in rec["sha256"].items()):
            return path
        raise RuntimeError(f"{cache}: MoGe files changed since download (sha256 mismatch); delete it to refetch")
    with urllib.request.urlopen(f"{HF}/api/models/{repo}", timeout=timeout_s) as r:
        names = [s["rfilename"] for s in json.load(r).get("siblings", [])]
    onnx = sorted((n for n in names if n.endswith(".onnx")), key=lambda n: ("fp16" in n, len(n)))
    if not onnx:
        raise RuntimeError(f"no .onnx file in {repo}")
    want = [onnx[0]] + [n for n in names if n.startswith(onnx[0]) and n != onnx[0]]  # external data, if any
    sha = {}
    for n in want:
        dst = cache / Path(n).name
        tmp = dst.with_suffix(dst.suffix + ".part")
        with urllib.request.urlopen(f"{HF}/{repo}/resolve/main/{n}", timeout=timeout_s) as r, open(tmp, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        tmp.replace(dst)
        sha[dst.name] = _sha256(dst)
    side.write_text(json.dumps({"repo": repo, "onnx": Path(onnx[0]).name, "sha256": sha}, indent=1))
    return cache / Path(onnx[0]).name


def ruler_lengths(
    res: DepthResult, segments_px, image_size: tuple[int, int] | None = None, radius: int = 2
) -> np.ndarray:
    """MAGE's y_i: the 3-D length in the depth model's reconstruction of each pixel segment ((n, 2, 2), in an image
    of ``image_size``). nan when an endpoint has no valid depth."""
    seg = np.asarray(segments_px, float).reshape(-1, 2, 2)
    p = res.point_at(seg, image_size, radius)
    return np.linalg.norm(p[:, 0] - p[:, 1], axis=-1)


def region_depth(
    res: DepthResult, box_xyxy, image_size: tuple[int, int] | None = None, shrink: float = 0.25, erode: int = 1
) -> float | None:
    """WildTrack3D Eq. 4's z̄: median metric depth in the object region (a box shrunk by ``shrink`` of its size on
    each side [ours: no segmentation mask], then eroded by one pixel)."""
    from .lift import erode_mask

    w, h = res.size
    x0, y0, x1, y1 = np.asarray(box_xyxy, float)
    if image_size is not None:
        sx, sy = w / image_size[0], h / image_size[1]
        x0, x1, y0, y1 = x0 * sx, x1 * sx, y0 * sy, y1 * sy
    dx, dy = (x1 - x0) * shrink, (y1 - y0) * shrink
    m = np.zeros((h, w), bool)
    m[max(int(y0 + dy), 0) : max(int(np.ceil(y1 - dy)), 0), max(int(x0 + dx), 0) : max(int(np.ceil(x1 - dx)), 0)] = True
    m = erode_mask(m, erode) & res.mask
    d = res.depth[m]
    d = d[np.isfinite(d) & (d > 0)]
    return float(np.median(d)) if len(d) else None
