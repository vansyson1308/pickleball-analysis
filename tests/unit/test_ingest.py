"""`pba ingest` (SPEC v2.27): what QC's test_m8 does not reach — the nominal rate on a millisecond time base, the rate
divisions, even sizes, the rotation's two spellings, each condition of the copy, the checks' bands and messages, a
too-short video left untranscoded, the command's exit codes. The court model is replaced by fixed keypoints here."""

from __future__ import annotations

import json
import subprocess
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from pickleball_analysis import ingest as I
from pickleball_analysis.cli import main
from pickleball_analysis.config import load_config

NTSC = Fraction(30000, 1001)
CFG = load_config()


def ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def court(shift: float = 0.0, n: int = 14, conf: float = 0.9) -> np.ndarray:
    k = np.zeros((14, 3))
    k[:, 0], k[:, 1] = np.linspace(100, 500, 14) + shift, np.linspace(50, 300, 14)
    k[:n, 2] = conf
    return k


def source(**kw) -> I.Source:
    base = dict(path=Path("v.mp4"), index=0, codec="h264", pix_fmt="yuv420p", width=1920, height=1080, rotation=0,
                rate=NTSC, vfr=False, hdr=False, tone_map=False, duration_s=600.0, video_bps=8e6, audio="aac")  # fmt: skip
    return I.Source(**(base | kw))


def test_the_nominal_rate_is_the_standard_rate_of_the_regular_interval_and_one_in_five_dropped_is_variable():
    exact = np.round(np.arange(300) * 1001 / 30000, 6)
    assert I.nominal_rate(exact, 0.0) == (NTSC, False)
    ms = np.round(np.arange(300) * 1001 / 30000, 3)  # a Matroska time base: 33 / 34 ms, the median alone reads 30
    assert I.nominal_rate(ms, 0.0, 0.001) == (NTSC, False)
    assert I.nominal_rate(np.round(np.arange(300) * 1001 / 120000, 3), 0.0, 0.001)[0] == Fraction(120000, 1001)
    gaps = np.r_[np.full(165, 1 / 24), np.full(135, 1 / 30)]  # a phone going 30 -> 24 in low light: a second rate
    for order in (gaps, gaps[::-1], np.random.default_rng(0).permutation(gaps)):  # the median's 24 (or 23.976), not 25
        assert abs(float(I.nominal_rate(np.round(np.cumsum(order), 3), 0.0, 0.001)[0]) - 24) < 0.05
    assert I.nominal_rate(np.round(np.cumsum(np.r_[np.full(153, 1 / 30), np.full(147, 1 / 24)]), 3), 0, 0.001)[0] == 30
    dropped = exact[np.arange(300) % 5 != 2]
    assert I.nominal_rate(dropped, 0.0) == (NTSC, True)
    assert I.nominal_rate(np.arange(100) / 25.0, 0.0) == (Fraction(25), False)
    assert I.nominal_rate(np.arange(100) / 119.88, 0.0) == (Fraction(120000, 1001), False)
    assert I.nominal_rate(np.array([0.0]), 59.94) == (Fraction(60000, 1001), False)  # one packet: the stream's rate
    jitter = np.arange(300) / 30.0 + np.where(np.arange(300) % 50 == 0, 0.012, 0.0)  # 4 % of intervals 36 % off
    assert I.nominal_rate(jitter, 0.0) == (Fraction(30), True)


def test_a_rate_above_sixty_is_divided_by_the_smallest_whole_number_that_brings_it_there():
    rates = {Fraction(120): 60, Fraction(240): 60, Fraction(100): 50, Fraction(120000, 1001): Fraction(60000, 1001),
             Fraction(50): 50, NTSC: NTSC, Fraction(48): 48}  # fmt: skip
    assert {r: I.output_rate(r, 60) for r in rates} == rates


def test_sizes_keep_the_aspect_and_are_even():
    assert I.out_size(2560, 1440, 1920) == (1920, 1080) and I.out_size(3840, 2160, 1920) == (1920, 1080)
    assert I.out_size(2160, 3840, 1920) == (1080, 1920) and I.out_size(1440, 1080, 1920) == (1440, 1080)
    assert all(v % 2 == 0 for v in I.out_size(641, 361, 1920) + I.out_size(4000, 2251, 1920))


def test_the_rotation_from_the_display_matrix_or_the_old_tag():
    assert I.rotation_of({"side_data_list": [{"side_data_type": "Display Matrix", "rotation": -90}]}) == -90
    assert I.rotation_of({"tags": {"rotate": "90"}}) == 90 and I.rotation_of({}) == 0
    assert I.bit_depth({"pix_fmt": "yuv420p10le"}) == 10 and I.bit_depth({"pix_fmt": "yuvj420p"}) == 8
    assert I.bit_depth({"bits_per_raw_sample": "8", "pix_fmt": "p010le"}) == 8
    assert I.bit_depth({"pix_fmt": "p010le"}) == 10 and I.bit_depth({"pix_fmt": "nv12"}) == 8
    assert I.bit_depth({"pix_fmt": "nv16"}) == 8 and I.bit_depth({"pix_fmt": "rgb48le"}) == 16
    assert I.fraction("0/0", Fraction(25)) == 25 and I.fraction("30000/1001", Fraction(25)) == NTSC
    assert I.seconds("N/A", None, "12.5") == 12.5 and I.seconds(None, "") == 0.0


def test_only_a_video_that_is_already_everything_is_copied():
    ing = CFG.ingest
    assert I.conformant(source(), ing)
    for change in (dict(codec="hevc"), dict(pix_fmt="yuvj420p"), dict(hdr=True), dict(vfr=True), dict(rotation=90),
                   dict(width=2560, height=1440), dict(rate=Fraction(120))):  # fmt: skip
        assert not I.conformant(source(**change), ing), change


def test_the_checks_bands_and_messages():
    vi = set("ăâđêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ")
    img = np.full((360, 640, 3), 100, np.uint8)
    found = [court(), court(shift=1.0), court(shift=2.0)]  # 3 of 8: warn; the largest median shift 2 px
    checks = I.capture_checks(source(width=640, height=360, rate=Fraction(25)), Fraction(25), [img] * 8,
                              found + [None] * 5, CFG)  # fmt: skip
    c = {x["id"]: x for x in checks}
    assert [x["id"] for x in checks] == list(I.CHECKS) and I.verdict(checks) == "warn"
    assert (c["resolution"]["level"], c["fps"]["level"], c["court"]["level"], c["court"]["value"]) == ("warn", "warn",
                                                                                                         "warn", 3)  # fmt: skip
    assert c["stable"] == I.check("stable", "ok", round(100 * 2.0 / np.hypot(640, 360), 2), [1.0, 3.0])
    assert all(vi & set(x["message"].lower()) for x in checks if x["level"] in ("warn", "fail"))
    assert all(x["message"] == "" for x in checks if x["level"] in ("ok", "skip"))
    assert "sân" in c["court"]["message"] and "CAMERA_SETUP" in c["court"]["message"]
    dark = I.sample_checks([np.full((10, 10, 3), 30, np.uint8)], [court(n=5)], CFG)  # 5 keypoints < court.min_kps
    assert [(x["id"], x["level"]) for x in dark] == [("light", "warn"), ("court", "fail"), ("stable", "skip")]
    assert "tối" in dark[0]["message"]
    blue = I.sample_checks([np.full((10, 10, 3), (120, 60, 25), np.uint8)], [None], CFG)[0]  # BGR: a blue court
    assert (blue["level"], blue["value"]) == ("warn", 56.4)  # its luma, not the channels' mean (68.3)
    moved = I.sample_checks([img] * 2, [court(), court(shift=40.0)], CFG)[2]  # 40 px of a 734 px diagonal
    assert (moved["level"], moved["value"]) == ("fail", 5.45)
    long = I.capture_checks(source(duration_s=5 * 3600.0), NTSC, [], [], CFG)[0]
    assert long["level"] == "fail" and "giờ" in long["message"] and I.capture_checks(
        source(video_bps=None), NTSC, [], [], CFG)[3]["level"] == "skip"  # fmt: skip


@pytest.fixture()
def fake_court(monkeypatch):
    def samples(video, frames, n, cfg):
        assert frames > 0 and n == 8
        return [np.full((240, 320, 3), 90, np.uint8)] * n, [court()] * n

    monkeypatch.setattr(I, "court_samples", samples)


def test_ingest_copies_re_encodes_or_refuses_and_the_command_says_so(tmp_path, fake_court, capsys):
    src = tmp_path / "a.mp4"
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25", "-t", 4, "-c:v", "libx264", "-pix_fmt", "yuv420p", src)
    d = I.ingest(src, tmp_path / "a")
    assert json.loads((tmp_path / "a" / "ingest.json").read_text(encoding="utf-8")) == d
    assert d["out"] | {"duration_s": 4.0} == {"path": "source.mp4", "codec": "h264", "width": 320, "height": 240,
                                              "fps": 25.0, "frames": 100, "duration_s": 4.0, "reencoded": False}  # fmt: skip
    assert d["src"]["name"] == "a.mp4" and d["src"]["bytes"] == src.stat().st_size and d["verdict"] == "fail"  # 240 px
    turned = tmp_path / "t.mp4"
    ffmpeg("-display_rotation", 90, "-i", src, "-c", "copy", turned)
    d = I.ingest(turned, tmp_path / "t", {"ingest": {"short_side_px": [200, 240], "fps": [24, 25]}})
    assert (d["src"]["width"], d["src"]["height"], d["out"]["width"], d["out"]["height"]) == (240, 320, 240, 320)
    assert d["out"]["reencoded"] is True and d["verdict"] == "ok", d["checks"]
    short = tmp_path / "s.mp4"
    ffmpeg("-i", src, "-t", 2, "-c", "copy", short)
    (tmp_path / "s").mkdir()
    (tmp_path / "s" / "source.mp4").write_bytes(b"an earlier one")
    d = I.ingest(short, tmp_path / "s")
    assert d["verdict"] == "fail" and d["out"]["frames"] is None and not (tmp_path / "s" / "source.mp4").exists()
    assert [x["level"] for x in d["checks"]][-3:] == ["skip", "skip", "skip"]
    assert main(["ingest", str(short), "--out", str(tmp_path / "s")]) == 3
    small = tmp_path / "small.yaml"
    small.write_text("ingest:\n  short_side_px: [200, 240]\n  fps: [24, 25]\n", encoding="utf-8")
    assert main(["ingest", str(turned), "--out", str(tmp_path / "t"), "--config", str(small)]) == 0
    assert "verdict ok" in capsys.readouterr().out
    (tmp_path / "x.mp4").write_bytes(b"not a video")
    assert main(["ingest", str(tmp_path / "x.mp4"), "--out", str(tmp_path / "x")]) == 3
    assert "x.mp4" in capsys.readouterr().err and not (tmp_path / "x" / "ingest.json").exists()


def test_an_output_with_no_frame_to_read_is_an_error_and_no_earlier_verdict_stays(tmp_path, monkeypatch):
    src = tmp_path / "a.mp4"
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25", "-t", 4, "-c:v", "libx264", "-pix_fmt", "yuv420p", src)
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "ingest.json").write_text('{"verdict": "ok"}', encoding="utf-8")  # another source's
    monkeypatch.setattr(I, "court_samples", lambda video, frames, n, cfg: ([], []))
    with pytest.raises(I.IngestError, match="source.mp4"):
        I.ingest(src, tmp_path / "a")
    assert not (tmp_path / "a" / "ingest.json").exists()
