"""`pba bench VIDEO --out FILE [--start S] [--seconds N] [--streams K] [--config C]` (SPEC v2.28, DECISIONS D44, D46):
the product's detectors at the configured settings on one segment, timed — the numbers the hardware is chosen by. One
video (`product_fps`: the read-and-detect path of `pba run`, which the job runs with the court's points, so no court
model) and K copies of the segment decoded at once, their frames batched into the one set of models (`aggregate_fps`,
Ultralytics' multi-stream pattern: one model instance, bounded queues). It writes no output of a run and lives outside
every stage digest (`stages.AROUND`)."""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import threading
import time
from itertools import islice
from pathlib import Path
from typing import Any

from .config import Config, ensure_config, load_config

VERSION = 1
SMI = ("clocks.sm", "temperature.gpu", "utilization.gpu", "power.draw")  # nvidia-smi's names of the four below
GPU_KEYS = ("clock_mhz", "temp_c", "use_pct", "power_w")


def as_config(config: Config | dict | str | Path | None) -> Config:
    return load_config(config) if isinstance(config, (str, Path)) else ensure_config(config)


def text_of(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def number(text: str) -> float | None:
    try:
        return float(text.strip())
    except ValueError:  # "[N/A]" (a laptop's power draw)
        return None


def cpu_name() -> str:
    name = platform.processor() or platform.machine()
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                name = str(winreg.QueryValueEx(key, "ProcessorNameString")[0])
        except OSError:
            pass
    elif Path("/proc/cpuinfo").is_file():
        found = re.search(r"^model name\s*:\s*(.+)$", Path("/proc/cpuinfo").read_text(errors="replace"), re.M)
        name = found.group(1) if found else name
    return f"{name.strip()} ({os.cpu_count()} threads)"


def gpu_index(device: str) -> int | None:
    return (int(device.split(":")[1]) if ":" in device else 0) if str(device).startswith("cuda") else None


def smi_id(index: int) -> str:
    """The GPU as nvidia-smi names it: by UUID, since CUDA's numbering (fastest first, CUDA_VISIBLE_DEVICES) need not
    be nvidia-smi's (bus order)."""
    import torch

    uuid = str(getattr(torch.cuda.get_device_properties(index), "uuid", "") or "")
    return (uuid if uuid.startswith("GPU-") else f"GPU-{uuid}") if uuid else str(index)


def machine(device: str) -> dict[str, Any]:
    import torch
    import ultralytics

    index, smi, ff = gpu_index(device), shutil.which("nvidia-smi"), shutil.which("ffmpeg")
    props = torch.cuda.get_device_properties(index) if index is not None else None
    query = [smi, "--query-gpu=driver_version", "--format=csv,noheader", "-i", smi_id(index) if props else ""]
    driver = text_of(query).split() if smi and props is not None else []
    words = text_of([ff, "-version"]).split() if ff else []
    cuda = f" (CUDA {torch.version.cuda})" if props is not None else ""
    return {"os": platform.platform(), "python": platform.python_version(), "cpu": cpu_name(),
            "gpu": props.name if props else None, "driver": driver[0] if driver else None,
            "vram_gb": round(props.total_memory / 2**30, 1) if props else None, "torch": torch.__version__ + cuda,
            "ultralytics": ultralytics.__version__, "ffmpeg": words[2] if len(words) > 2 else None}  # fmt: skip


class GpuSampler:
    """`nvidia-smi` every half second while open; `stop()` gives the means (None without an NVIDIA GPU)."""

    def __init__(self, device: str) -> None:
        index, smi = gpu_index(device), shutil.which("nvidia-smi")
        self.rows: list[list[float | None]] = []
        self.proc = None
        if index is not None and smi:
            query = "--query-gpu=" + ",".join(SMI)
            cmd = [smi, query, "--format=csv,noheader,nounits", "-lms", "500", "-i", smi_id(index)]
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            self.reader = threading.Thread(target=self._read, args=(self.proc.stdout,), daemon=True)
            self.reader.start()

    def _read(self, lines: Any) -> None:
        for line in lines:
            self.rows.append([number(x) for x in line.split(",")])

    def stop(self) -> dict[str, float | None] | None:
        """Ends nvidia-smi (killed if it does not stop) and gives the means; again, only the means."""
        proc, self.proc = self.proc, None
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
            self.reader.join(timeout=5)
            proc.stdout.close()
        cols = list(zip(*[r for r in self.rows if len(r) == len(SMI)], strict=False))
        if not cols:
            return None
        means = [[x for x in col if x is not None] for col in cols]
        return {k: round(sum(v) / len(v), 1) if v else None for k, v in zip(GPU_KEYS, means, strict=True)}


def segment(info: Any, start: float | None, seconds: float) -> tuple[float, float]:
    """(start_s, seconds): `seconds` from `start`, by default from the video's middle, within the video."""
    dur = info.duration_s
    s = float(start) if start is not None else max(0.0, min(dur / 2.0, dur - float(seconds)))
    return s, max(0.0, min(float(seconds), dur - s)) if dur > 0 else float(seconds)


def model_rows(runner: Any, cfg: Config, frames: int) -> list[dict[str, Any]]:
    """Each model the configuration runs, its settings and its milliseconds per video frame on the one-video run."""
    t, batch, rows = runner.timings, int(cfg.detect.batch), []

    def row(name: str, det: Any, weights: str, seconds: float, every: int) -> dict[str, Any]:
        return {"name": name, "weights": Path(weights).name, "imgsz": int(det.imgsz), "batch": batch,
                "half": bool(det.predict.half), "every": every, "engine": det.predict.engine,
                "ms_per_frame": round(1000.0 * seconds / max(1, frames), 3)}  # fmt: skip

    if runner.persons is not None:
        rows.append(row("persons", runner.persons, str(runner.persons.weights_path), t.persons_s, runner.every))
    return [*rows, row("objects", runner.objects, str(cfg.objects.weights), t.objects_s, 1)]


def streams_run(runner: Any, video: str, span: tuple[float, float], cfg: Config, k: int) -> tuple[int, float]:
    """K decoders of the segment, each behind a bounded queue (`prefetch`), feeding the runner's one set of models: a
    batch takes the next frame of each stream in turn. A failure anywhere stops every decoder. (frames, seconds)."""
    from .io.reader import iter_frames, prefetch

    size, stride = max(1, int(cfg.detect.batch)), int(cfg.video.frame_stride)
    lanes = [runner.new_lane() for _ in range(k)]
    t0, n, turn, live = time.perf_counter(), 0, 0, list(range(k))
    feeds = [prefetch(iter_frames(video, span[0], span[1], stride), size) for _ in range(k)]
    try:
        while live:
            batch = []
            while live and len(batch) < size:
                j = live[turn % len(live)]
                item = next(feeds[j], None)
                if item is None:
                    live.remove(j)
                    continue
                batch.append((lanes[j], *item))
                turn += 1
            n += len(runner.detect(batch)) if batch else 0
        n += sum(len(runner.flush(lane)) for lane in lanes)  # each stream's frames still waiting for persons
    finally:
        for feed in feeds:
            feed.close()
    return n, time.perf_counter() - t0


def bench(video: str | Path, start: float | None = None, seconds: float = 60.0,
          config: Config | dict | str | Path | None = None, streams: int = 1) -> dict[str, Any]:  # fmt: skip
    """bench.json (SPEC v2.28): the machine, the segment, decoding alone, each model's ms / frame, the product path's
    frames / s for one video, the aggregate frames / s of `streams` videos sharing the models, the GPU's means."""
    from .detect.runner import DetectionRunner, DetectorTimings
    from .io.reader import iter_frames, prefetch, probe

    t_all, cfg, video, k = time.perf_counter(), as_config(config), str(video), int(streams)
    if k < 1 or (start is not None and start < 0) or seconds <= 0:
        raise ValueError(f"bench needs --streams >= 1, --start >= 0, --seconds > 0 (got {k}, {start}, {seconds})")
    info = probe(video)
    s, secs = segment(info, start, seconds)
    span, stride = (s, s + secs), int(cfg.video.frame_stride)
    t0 = time.perf_counter()
    decoded = sum(1 for _ in iter_frames(video, *span, stride))
    decode_s = time.perf_counter() - t0
    if decoded == 0:
        raise ValueError(f"no frame of {Path(video).name} between {span[0]:.1f} and {span[1]:.1f} s")
    runner = DetectionRunner(cfg, (info.width, info.height), device=cfg.get("device", "auto"), court=False)
    warm = [(runner.new_lane(), *x) for x in islice(iter_frames(video, *span, stride), int(cfg.detect.batch))]
    runner.detect(warm)  # the models on the device, the precision settled: not timed
    runner.timings = DetectorTimings(extra=dict(runner.timings.extra))
    gpu = GpuSampler(runner.device)
    try:
        t0 = time.perf_counter()
        frames = sum(1 for _ in runner.run(prefetch(iter_frames(video, *span, stride), int(cfg.video.prefetch))))
        product_s = time.perf_counter() - t0
        models, appearance_s = model_rows(runner, cfg, frames), runner.timings.appearance_s
        agg_n, agg_s = streams_run(runner, video, span, cfg, k) if k > 1 else (frames, product_s)
    finally:
        means = gpu.stop()
    return {"version": VERSION, "machine": machine(runner.device),
            "video": {"name": Path(video).name, "width": info.width, "height": info.height, "fps": round(info.fps, 3)},
            "segment": {"start_s": round(s, 3), "seconds": round(secs, 3), "frames": frames},
            "decode_fps": round(decoded / decode_s, 2), "models": models,
            "appearance_ms_per_frame": round(1000.0 * appearance_s / max(1, frames), 3),
            "product_fps": round(frames / product_s, 2), "streams": k, "aggregate_fps": round(agg_n / agg_s, 2),
            "gpu": means, "device": runner.device, "profile": cfg.detect.get("profile"),
            "seconds": round(time.perf_counter() - t_all, 1)}  # fmt: skip


def table(doc: dict[str, Any]) -> str:
    """The short table `pba bench` prints."""
    m, v, seg, g = doc["machine"], doc["video"], doc["segment"], doc["gpu"]
    lines = [f"{v['name']}  {v['width']}x{v['height']} @ {v['fps']}  segment {seg['start_s']} s + {seg['seconds']} s "
             f"({seg['frames']} frames)", f"machine    {m['gpu'] or 'no GPU'}  driver {m['driver']}  {m['cpu']}",
             f"           torch {m['torch']}  ultralytics {m['ultralytics']}  ffmpeg {m['ffmpeg']}",
             f"decode     {doc['decode_fps']:8.1f} frames/s   profile {doc.get('profile')}  device {doc.get('device')}",
             "model      weights               imgsz batch half "
             "every engine    ms/frame"]  # fmt: skip
    for r in doc["models"]:
        lines.append(f"{r['name']:<10} {r['weights']:<21} {r['imgsz']:>5} {r['batch']:>5} {'fp16' if r['half'] else 'fp32'}"
                     f" {r['every']:>5} {r['engine']:<9} {r['ms_per_frame']:8.1f}")  # fmt: skip
    lines += [f"appearance (cpu){'':>46}{doc['appearance_ms_per_frame']:8.1f}",
              f"product    {doc['product_fps']:8.1f} frames/s (one video)",
              f"aggregate  {doc['aggregate_fps']:8.1f} frames/s ({doc['streams']} streams)"]  # fmt: skip
    if g:
        lines.append("gpu        " + "  ".join(f"{k} {g[k]}" for k in GPU_KEYS))
    return "\n".join(lines)
