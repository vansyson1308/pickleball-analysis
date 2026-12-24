"""`pba ingest` (SPEC v2.27-v2.28): what QC's test_m8 does not reach — the nominal rate on a millisecond time base,
the variable band, the rate divisions, even sizes, the rotation's two spellings, each condition of the copy, the checks'
bands and messages (`stable` on shifted crops of one texture), a too-short video left untranscoded, the command's exit
codes. The court model is replaced by fixed keypoints here."""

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


def court(n: int = 14, conf: float = 0.9) -> np.ndarray:
    k = np.zeros((14, 3))
    k[:, 0], k[:, 1] = np.linspace(100, 500, 14), np.linspace(50, 300, 14)
    k[:n, 2] = conf
    return k


def source(**kw) -> I.Source:
    base = dict(path=Path("v.mp4"), index=0, codec="h264", pix_fmt="yuv420p", width=1920, height=1080, rotation=0,
                rate=NTSC, vfr=False, hdr=False, tone_map=False, interlaced=False, duration_s=600.0, video_bps=8e6,
                audio="aac")  # fmt: skip
    return I.Source(**(base | kw))


TEXTURE = np.random.default_rng(1).random((580, 1000))


def scene(dx: int = 0, dy: int = 0) -> np.ndarray:
    """A 640 x 360 view of one smooth random texture, the camera moved by (dx, dy) pixels (0 <= dx <= 250, dy <= 150)."""
    import cv2

    t = cv2.GaussianBlur(TEXTURE, (0, 0), 3.0)
    t = ((t - t.min()) / np.ptp(t) * 255).astype(np.uint8)
    view = t[60 + dy : 60 + dy + 360, 100 + dx : 100 + dx + 640]
    assert view.shape == (360, 640), (dx, dy)
    return np.repeat(view[:, :, None], 3, axis=2)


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
    near = np.arange(300) / 30.0 + np.where(np.arange(300) % 25 == 0, 0.005, 0.0)  # 8 % of intervals 15 % off
    assert I.nominal_rate(near, 0.0) == (Fraction(30), True)  # Answer 100: 10 %, not a quarter
    small = np.arange(300) / 30.0 + np.where(np.arange(300) % 25 == 0, 0.002, 0.0)  # 6 % off: within the band
    assert I.nominal_rate(small, 0.0) == (Fraction(30), False)
    switch = np.round(np.cumsum(np.r_[np.full(120, 1 / 30), np.full(100, 1 / 25)]) * 600) / 600  # 30 -> 25, 1/600 s
    assert I.nominal_rate(switch, 0.0, 1 / 600) == (Fraction(30), True)
    ticks = np.round(np.arange(300) * 1001 / 60000, 3)  # 59.94 on 1 ms ticks: 16 / 17 ms, 4 % off, within the 10 %
    assert I.nominal_rate(ticks, 0.0, 0.001) == (Fraction(60000, 1001), False)
    fast = np.round(np.arange(600) / 240, 3)  # 240 on 1 ms ticks: 4 / 5 ms, 20 % off, within 1.5 ticks
    assert I.nominal_rate(fast, 0.0, 0.001) == (Fraction(240), False)
    assert I.nominal_rate(fast, 0.0, 0.0) == (Fraction(240), True)  # the tick floor is what keeps it constant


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


def test_only_a_video_that_is_already_everything_and_that_opencv_decodes_is_copied(monkeypatch):
    ing = CFG.ingest
    for codec in ("h264", "hevc", "av1", "vp9"):
        assert I.copyable(source(codec=codec), ing), codec
    for change in (dict(codec="mpeg4"), dict(codec="prores"), dict(pix_fmt="yuvj420p"), dict(pix_fmt="yuv422p"),
                   dict(hdr=True), dict(vfr=True), dict(interlaced=True), dict(rotation=90),
                   dict(width=2560, height=1440), dict(rate=Fraction(120))):  # fmt: skip
        assert not I.copyable(source(**change), ing), change
    reads = {"ok": True}
    monkeypatch.setattr(I, "first_frame_decodes", lambda path: reads["ok"])
    assert I.conformant(source(codec="av1"), ing)
    reads["ok"] = False  # OpenCV's Linux wheel and AV1 (Answer 106): re-encoded
    assert not I.conformant(source(codec="av1"), ing)
    cmd, reencoded = I.ffmpeg_args(source(codec="av1"), ing, NTSC, Path("o.part"))
    assert reencoded and "libx264" in cmd
    reads["ok"] = True
    cmd, reencoded = I.ffmpeg_args(source(codec="hevc"), ing, NTSC, Path("o.part"))
    assert not reencoded and cmd[cmd.index("-c:v") + 1] == "copy" and cmd[cmd.index("-tag:v") + 1] == "hvc1"
    cmd, _ = I.ffmpeg_args(source(interlaced=True), ing, NTSC, Path("o.part"))
    assert cmd[cmd.index("-vf") + 1].startswith("bwdif=mode=send_frame,fps=30000/1001,")  # deinterlaced first


def test_first_frame_decodes(tmp_path):
    src = tmp_path / "a.mp4"
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25", "-t", 1, "-c:v", "libx264", "-pix_fmt", "yuv420p", src)
    (tmp_path / "x.mp4").write_bytes(b"not a video")
    assert I.first_frame_decodes(src) and not I.first_frame_decodes(tmp_path / "x.mp4")


def test_the_checks_bands_and_messages():
    vi = set("ăâđêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ")
    found = [court()] * 3  # 3 of 8: warn
    images = [scene(), scene(2), scene(4)] + [scene(200, 100)] * 5  # the 5 without a court do not count for `stable`
    checks = I.capture_checks(source(width=640, height=360, rate=Fraction(25)), Fraction(25), images,
                              found + [None] * 5, CFG)  # fmt: skip
    c = {x["id"]: x for x in checks}
    assert [x["id"] for x in checks] == list(I.CHECKS) and I.verdict(checks) == "warn"
    assert (c["resolution"]["level"], c["fps"]["level"], c["court"]["level"], c["court"]["value"]) == ("warn", "warn",
                                                                                                         "warn", 3)  # fmt: skip
    assert c["stable"]["level"] == "ok" and abs(c["stable"]["value"] - 100 * 4 / np.hypot(640, 360)) < 0.02, c["stable"]
    assert all(vi & set(x["message"].lower()) for x in checks if x["level"] in ("warn", "fail"))
    assert all(x["message"] == "" for x in checks if x["level"] in ("ok", "skip"))
    assert "sân" in c["court"]["message"] and "CAMERA_SETUP" in c["court"]["message"]
    dark = I.sample_checks([np.full((10, 10, 3), 30, np.uint8)], [court(n=5)], CFG)  # 5 keypoints < court.min_kps
    assert [(x["id"], x["level"]) for x in dark] == [("light", "warn"), ("court", "fail"), ("stable", "skip")]
    assert "tối" in dark[0]["message"]
    blue = I.sample_checks([np.full((10, 10, 3), (120, 60, 25), np.uint8)], [None], CFG)[0]  # BGR: a blue court
    assert (blue["level"], blue["value"]) == ("warn", 56.4)  # its luma, not the channels' mean (68.3)
    long = I.capture_checks(source(duration_s=5 * 3600.0), NTSC, [], [], CFG)[0]
    assert long["level"] == "fail" and "giờ" in long["message"] and I.capture_checks(
        source(video_bps=None), NTSC, [], [], CFG)[3]["level"] == "skip"  # fmt: skip


def test_stable_reads_the_picture():
    """Answer 103: the reference view, the largest shift in it, the samples outside it; a view that comes back is a
    cut, one that drifts away is a camera that moved."""

    def stable(imgs: list) -> dict:
        return I.stable_check(imgs, [1.0, 3.0])

    still = stable([scene()] * 8)
    assert (still["level"], still["message"]) == ("ok", "") and still["value"] <= 0.02, still
    drift = stable([scene()] * 4 + [scene(10)] * 4)  # 10 px of a 734 px diagonal: one view, 1.36 %
    assert drift["level"] == "warn" and abs(drift["value"] - 1.36) <= 0.02 and "Camera" in drift["message"], drift
    cut1 = stable([scene()] * 4 + [scene(120, 50)] + [scene()] * 3)  # one sample shows another view, then back
    assert cut1["level"] == "warn" and "cắt ghép" in cut1["message"] and "1/8" in cut1["message"], cut1
    assert cut1["value"] <= 0.02
    cut2 = stable([scene()] * 2 + [scene(120, 50)] + [scene()] * 2 + [scene(120, 50)] + [scene()] * 2)
    assert cut2["level"] == "fail" and "cắt ghép" in cut2["message"] and "2/8" in cut2["message"], cut2
    pan = stable([scene(15 * i, 3 * i) for i in range(8)])  # ~2 % between samples: 4 % two apart, another view
    assert pan["level"] == "fail" and "Camera" in pan["message"] and "5/8" in pan["message"], pan
    moved = stable([scene()] * 6 + [scene(150, 0)] * 2)  # bumped near the end and left there
    assert moved["level"] == "fail" and "Camera" in moved["message"], moved
    assert stable([scene()])["level"] == "skip" and stable([])["value"] is None
    twins = stable([scene(), scene(150)])  # two samples, two views: the earliest is the reference, one other
    assert twins["level"] == "warn" and twins["value"] == 0.0 and "lệch" not in twins["message"], twins
    assert "1/2" in twins["message"]
    import cv2

    bigger = cv2.resize(scene(), (960, 720))  # a stream whose size changes midway: compared at the first one's size
    resized = stable([scene()] * 3 + [bigger])
    assert resized["level"] in ("ok", "warn", "fail") and resized["value"] is not None, resized


@pytest.fixture()
def fake_court(monkeypatch):
    def samples(video, frames, n, cfg):
        assert frames > 0 and n == 8
        return [np.ascontiguousarray(scene()[:240, :320])] * n, [court()] * n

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


def test_hevc_and_vp9_are_copied_packet_for_packet(tmp_path, fake_court, monkeypatch):
    """Answer 106 end to end: 8-bit HEVC tagged hev1 comes out tagged hvc1, VP9 with Opus in WebM comes out as MP4 with
    AAC; both keep their video packets. (OpenCV's decoders differ by wheel: the decode test is tested apart.)"""
    monkeypatch.setattr(I, "first_frame_decodes", lambda path: True)

    def vhash(path) -> str:
        cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-c", "copy", "-f", "streamhash", "-"]
        return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout

    lavfi = ["-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25", "-f", "lavfi", "-i", "sine=duration=4", "-t", 4]
    hevc, vp9 = tmp_path / "h.mp4", tmp_path / "v.webm"
    ffmpeg(*lavfi, "-c:v", "libx265", "-x265-params", "log-level=error", "-pix_fmt", "yuv420p", "-tag:v", "hev1",
           "-c:a", "aac", hevc)  # fmt: skip
    ffmpeg(*lavfi, "-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", 8, "-pix_fmt", "yuv420p", "-c:a",
           "libopus", vp9)  # fmt: skip
    for src, codec, tag in ((hevc, "hevc", "hvc1"), (vp9, "vp9", "vp09")):
        d = I.ingest(src, tmp_path / codec, {"ingest": {"short_side_px": [200, 240]}})
        out = tmp_path / codec / "source.mp4"
        assert (d["out"]["codec"], d["out"]["reencoded"]) == (codec, False) and vhash(out) == vhash(src), d["out"]
        entries = "stream=codec_type,codec_name,codec_tag_string"
        cmd = ["ffprobe", "-v", "error", "-show_entries", entries, "-of", "json", str(out)]
        got = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)["streams"]
        kinds = {s["codec_type"]: (s["codec_name"], s["codec_tag_string"]) for s in got}
        assert kinds == {"video": (codec, tag), "audio": ("aac", "mp4a")}, kinds


def test_an_output_with_no_frame_to_read_is_an_error_and_no_earlier_verdict_stays(tmp_path, monkeypatch):
    src = tmp_path / "a.mp4"
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25", "-t", 4, "-c:v", "libx264", "-pix_fmt", "yuv420p", src)
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "ingest.json").write_text('{"verdict": "ok"}', encoding="utf-8")  # another source's
    monkeypatch.setattr(I, "court_samples", lambda video, frames, n, cfg: ([], []))
    with pytest.raises(I.IngestError, match="source.mp4"):
        I.ingest(src, tmp_path / "a")
    assert not (tmp_path / "a" / "ingest.json").exists()
