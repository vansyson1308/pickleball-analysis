"""`pba bench` (SPEC v2.28): what QC's test_m8 does not reach — the default segment, K streams batched into one set of
models (each stream's frames in order, a batch mixing streams), the model rows, nvidia-smi's "[N/A]", the table."""

from __future__ import annotations

import subprocess
import threading
import time
from types import SimpleNamespace

import pytest

from pickleball_analysis import bench as B
from pickleball_analysis.config import load_config

CFG = load_config()


def video(path, seconds: float = 2.0, rate: int = 25):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size=160x120:rate={rate}", "-t",
                    str(seconds), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)  # fmt: skip
    return path


class FakeRunner:
    """One set of 'models': records each batch's (lane, frame) pairs."""

    def __init__(self) -> None:
        self.batches: list[list[tuple[int, int]]] = []
        self.lanes = 0

    def new_lane(self) -> int:
        self.lanes += 1
        return self.lanes

    def detect(self, batch):
        self.batches.append([(lane, frame) for lane, frame, _, _ in batch])
        return [(lane, frame) for lane, frame, _, _ in batch]

    def flush(self, lane):
        return []


def test_the_default_segment_is_from_the_middle_and_within_the_video():
    info = SimpleNamespace(duration_s=600.0)
    assert B.segment(info, None, 60.0) == (300.0, 60.0) and B.segment(info, 590.0, 60.0) == (590.0, 10.0)
    assert B.segment(SimpleNamespace(duration_s=40.0), None, 60.0) == (0.0, 40.0)
    assert B.segment(info, 2, 1.0) == (2.0, 1.0)


def test_k_streams_share_one_set_of_models_each_in_order(tmp_path):
    clip = video(tmp_path / "v.mp4")
    runner = FakeRunner()
    n, wall = B.streams_run(runner, str(clip), (0.4, 1.4), CFG, 3)
    assert n == 3 * 25 and wall > 0 and runner.lanes == 3
    assert all(len(b) == int(CFG.detect.batch) for b in runner.batches[:-1])
    assert len({lane for lane, _ in runner.batches[0]}) == 3  # a batch takes each stream in turn
    for lane in (1, 2, 3):
        frames = [f for b in runner.batches for ln, f in b if ln == lane]
        assert frames == list(range(10, 35)), (lane, frames)


def decoders_alive() -> list[threading.Thread]:
    deadline = time.monotonic() + 5.0
    while (alive := [t for t in threading.enumerate() if t.name == "pba-prefetch"]) and time.monotonic() < deadline:
        time.sleep(0.05)
    return alive


def test_a_decoder_error_is_raised_and_stops_every_stream(tmp_path):
    (tmp_path / "x.mp4").write_bytes(b"not a video")
    with pytest.raises(RuntimeError, match="cannot open video"):
        B.streams_run(FakeRunner(), str(tmp_path / "x.mp4"), (0.0, 1.0), CFG, 2)
    assert decoders_alive() == []


def test_a_model_error_stops_every_decoder(tmp_path):
    clip = video(tmp_path / "v.mp4")

    class Failing(FakeRunner):
        def detect(self, batch):
            if self.batches:
                raise RuntimeError("CUDA out of memory")
            return super().detect(batch)

    with pytest.raises(RuntimeError, match="out of memory"):
        B.streams_run(Failing(), str(clip), (0.0, 2.0), CFG, 3)
    assert decoders_alive() == []


def test_bad_arguments_are_refused_before_any_work(tmp_path):
    for kw in ({"streams": 0}, {"start": -1.0}, {"seconds": 0.0}):
        with pytest.raises(ValueError, match="bench needs"):
            B.bench(tmp_path / "missing.mp4", **kw)


def test_model_rows_name_each_model_the_configuration_runs():
    def det(imgsz):
        return SimpleNamespace(imgsz=imgsz, predict=SimpleNamespace(half=False, engine="pytorch"))

    timings = SimpleNamespace(persons_s=0.5, objects_s=1.0)
    runner = SimpleNamespace(persons=det(960), objects=det(1280), timings=timings, every=1)
    runner.persons.weights_path = "models/pretrained/yolo26s.pt"
    runner.objects.predict.engine = "tensorrt"
    rows = B.model_rows(runner, CFG, 50)
    assert [r["name"] for r in rows] == ["persons", "objects"]
    assert rows[0] | {"ms_per_frame": 0} == {"name": "persons", "weights": "yolo26s.pt", "imgsz": 960,
                                             "batch": int(CFG.detect.batch), "half": False, "every": 1,
                                             "engine": "pytorch", "ms_per_frame": 0}  # fmt: skip
    assert (rows[0]["ms_per_frame"], rows[1]["ms_per_frame"]) == (10.0, 20.0)
    assert rows[1]["weights"] == "ball,person,paddle.pt" and rows[1]["engine"] == "tensorrt"  # what ran
    runner.persons = None  # persons from the objects model: objects alone
    assert [r["name"] for r in B.model_rows(runner, CFG, 50)] == ["objects"]


def test_no_gpu_gives_null_and_a_laptop_power_reads_none():
    assert B.GpuSampler("cpu").stop() is None and B.gpu_index("cpu") is None and B.gpu_index("cuda:1") == 1
    assert B.number(" 45.2 ") == 45.2 and B.number("[N/A]") is None
    assert "threads" in B.cpu_name()


def test_the_gpu_means_skip_broken_rows_and_missing_readings():
    sampler = B.GpuSampler("cpu")
    sampler._read(["1500, 70, 99, [N/A]\n", "1700, 72, 97, [N/A]\n", "garbled\n"])
    assert sampler.stop() == {"clock_mhz": 1600.0, "temp_c": 71.0, "use_pct": 98.0, "power_w": None}


def test_the_table_lists_the_models_and_both_rates():
    doc = {"machine": {"gpu": None, "driver": None, "cpu": "c", "torch": "t", "ultralytics": "u", "ffmpeg": "f"},
           "video": {"name": "v.mp4", "width": 640, "height": 360, "fps": 29.97},
           "segment": {"start_s": 2.0, "seconds": 1.0, "frames": 30}, "decode_fps": 300.0,
           "models": [{"name": "objects", "weights": "w.pt", "imgsz": 640, "batch": 8, "half": False, "every": 1,
                       "engine": "pytorch", "ms_per_frame": 12.5}],
           "appearance_ms_per_frame": 0.4, "product_fps": 20.0, "streams": 2, "aggregate_fps": 31.0, "gpu": None}  # fmt: skip
    text = B.table(doc)
    assert "objects" in text and "12.5" in text and "31.0 frames/s (2 streams)" in text and "no GPU" in text
