"""M8 round 1 — a phone's video in, the deliverable out without hands (SPEC v2.27, DECISIONS D41; QC-owned, 2026-12-04).

`ingest(src, out_dir, config=None) -> dict` (`pba ingest SRC --out DIR`, exit 0 / 3) turns any video a customer sends —
HEVC, AV1, 10-bit HDR, variable frame rate, a rotation tag, 4K, 120 fps — into `out_dir/source.mp4` (H.264, 8-bit
SDR BT.709, constant frame rate <= 60, shown orientation, long side <= 1920, faststart) and `out_dir/ingest.json` with
the capture checks; a video that already is all that is copied, its video packets unchanged.
`run_job(job_dir, runner=None) -> dict` (`pba job DIR`, exit 0 done / 2 needs_court / 3 failed) takes `job.json` to
`outputs.json` (ingest, court, `pba run` through `runner(argv) -> int`, the PDF), `status.json` at every step.
`print_report(run_dir, out=None) -> Path` (`pba print DIR`) prints `report.html` to `report.pdf` as QC's print test does.
The videos are made here with ffmpeg from 12 s of `data/test.mp4` (D-BCAST, tracked) and from ffmpeg's test pattern."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from qc.acc import require

ROOT = Path(__file__).resolve().parents[2]
TEST_VIDEO = ROOT / "data" / "test.mp4"  # 640 x 360, 30000/1001 fps; the court is in view from 60 s to 72 s
POINTS = ROOT / "qc" / "fixtures" / "pub" / "pirates-daytona_points.json"
CHECKS = ["duration", "resolution", "fps", "bitrate", "light", "court", "stable"]  # SPEC v2.27, in this order
LEVELS = {"ok", "warn", "fail", "skip"}
VI = set("ăâđêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ")


def _ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def _probe(path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout  # fmt: skip
    d = json.loads(out)
    return {"v": next(s for s in d["streams"] if s["codec_type"] == "video"), "format": d["format"]}


def _vhash(path) -> str:
    """The video stream's packets, hashed (a stream copy keeps them)."""
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-c", "copy", "-f", "streamhash",
                           "-hash", "md5", "-"], capture_output=True, text=True, check=True).stdout  # fmt: skip


def _pts(path) -> list[float]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of",
                          "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout  # fmt: skip
    return sorted(float(x) for x in out.split() if x not in ("", "N/A"))


def _top_atoms(path) -> list[str]:
    names, data = [], Path(path).read_bytes()
    i = 0
    while i + 8 <= len(data):
        size, kind = int.from_bytes(data[i : i + 4], "big"), data[i + 4 : i + 8].decode("latin-1")
        if size == 1:
            size = int.from_bytes(data[i + 8 : i + 16], "big")
        names.append(kind)
        if size < 8:
            break
        i += size
    return names


def _rate(s: str) -> float:
    a, b = s.split("/")
    return float(a) / float(b)


def _frame(path, t: float):
    import cv2

    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
    ok, img = cap.read()
    cap.release()
    assert ok, path
    return img


@pytest.fixture(scope="module")
def vids(tmp_path_factory):
    """The source videos: `seg` conformant (H.264 8-bit 640 x 360, 30000/1001, no faststart), and each phone trait."""
    d = tmp_path_factory.mktemp("m8_src")
    v = {k: d / f"{k}.mp4" for k in ("seg", "rotpix", "rot", "vfr", "hdr", "big", "av1", "short", "nocourt")}
    _ff("-ss", 60, "-i", TEST_VIDEO, "-t", 12, "-c:v", "libx264", "-preset", "veryfast", "-crf", 18, "-pix_fmt",
        "yuv420p", "-c:a", "aac", v["seg"])  # fmt: skip
    _ff("-i", v["seg"], "-vf", "transpose=2", "-c:v", "libx264", "-preset", "veryfast", "-crf", 18, "-c:a", "copy",
        v["rotpix"])  # fmt: skip  # pixels stored turned, as a phone stores them
    _ff("-display_rotation", -90, "-i", v["rotpix"], "-c", "copy", v["rot"])  # the tag that shows them upright
    _ff("-i", v["seg"], "-vf", r"select='not(eq(mod(n\,5)\,2))'", "-fps_mode", "passthrough", "-c:v", "libx264",
        "-preset", "veryfast", "-crf", 18, "-c:a", "copy", v["vfr"])  # fmt: skip  # one frame in five missing
    _ff("-i", v["seg"], "-t", 6, "-c:v", "libx265", "-preset", "ultrafast", "-x265-params", "log-level=error", "-pix_fmt",
        "yuv420p10le", "-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc", "-tag:v",
        "hvc1", "-c:a", "copy", v["hdr"])  # fmt: skip  # 10-bit HLG HEVC, as a phone's HDR video
    _ff("-i", v["seg"], "-t", 6, "-vf", "scale=2560:1440,fps=120", "-c:v", "libx264", "-preset", "ultrafast", "-crf",
        23, "-c:a", "copy", v["big"])  # fmt: skip
    _ff("-i", v["seg"], "-t", 6, "-c:v", "libsvtav1", "-preset", 12, "-crf", 40, "-svtav1-params", "verbosity=0",
        "-c:a", "copy", v["av1"])  # fmt: skip
    _ff("-i", v["seg"], "-t", 2, "-c", "copy", v["short"])
    _ff("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30", "-t", 6, "-c:v", "libx264", "-pix_fmt", "yuv420p",
        v["nocourt"])  # fmt: skip
    return v


@pytest.fixture(scope="module")
def ing(vids, tmp_path_factory):
    """Each source ingested once: name -> (out_dir, the returned dict)."""
    fn = require("pickleball_analysis.ingest", "ingest").ingest
    res = {}
    for k in ("seg", "rot", "vfr", "hdr", "big", "av1", "nocourt"):
        out = tmp_path_factory.mktemp(f"m8_ing_{k}")
        res[k] = (out, fn(vids[k], out))
    return res


def _checks(d) -> dict:
    return {c["id"]: c for c in d["checks"]}


def test_v2_27_ingest_json(ing):
    """SPEC v2.27: `ingest.json` is what `ingest` returns: src / out / checks / verdict / seconds; the seven checks in
    their order, each with its level, value, limit and — when not ok — a message in Vietnamese; the verdict is the worst
    level (skip ignored)."""
    for k, (out, d) in ing.items():
        assert json.loads((out / "ingest.json").read_text(encoding="utf-8")) == d, k
        assert {"version", "src", "out", "checks", "verdict", "seconds"} <= set(d), (k, sorted(d))
        assert {"name", "bytes", "codec", "width", "height", "rotation", "fps", "vfr", "hdr", "duration_s"} <= set(
            d["src"]
        )
        assert {"path", "codec", "width", "height", "fps", "frames", "duration_s", "reencoded"} <= set(d["out"])
        assert [c["id"] for c in d["checks"]] == CHECKS, (k, d["checks"])
        for c in d["checks"]:
            assert c["level"] in LEVELS and {"value", "limit", "message"} <= set(c), (k, c)
            if c["level"] in ("warn", "fail"):
                assert VI & set(c["message"].lower()), (k, c)
        worst = [lv for lv in ("fail", "warn") if any(c["level"] == lv for c in d["checks"])]
        assert d["verdict"] == (worst[0] if worst else "ok"), (k, d["verdict"], d["checks"])
        assert (out / d["out"]["path"]).is_file() or d["verdict"] == "fail", k


def test_v2_27_ingest_copies_a_conformant_video(vids, ing):
    """SPEC v2.27: a video that is already H.264 8-bit SDR, constant rate <= 60, untagged, long side <= 1920 is not
    re-encoded: the same video packets, now with `moov` before `mdat` (faststart); its court is found; 360 px warns."""
    out, d = ing["seg"]
    src = out / d["out"]["path"]
    assert d["out"]["reencoded"] is False and _vhash(src) == _vhash(vids["seg"])
    atoms = _top_atoms(src)
    assert "moov" in atoms and atoms.index("moov") < atoms.index("mdat"), atoms
    assert "moov" in _top_atoms(vids["seg"]) and _top_atoms(vids["seg"]).index("moov") > _top_atoms(vids["seg"]).index(
        "mdat"
    )  # the source itself was not faststart
    c = _checks(d)
    assert (c["duration"]["level"], c["fps"]["level"], c["court"]["level"]) == ("ok", "ok", "ok"), d["checks"]
    assert c["resolution"]["level"] == "warn" and d["verdict"] == "warn", d["checks"]


def test_v2_27_ingest_rotation_tag(ing):
    """A rotation tag is applied: the output shows the court as the viewer sees it (640 x 360, untagged, the same picture
    as the source's frame), and the court is found as on the untagged source."""
    (out, d), (sout, sd) = ing["rot"], ing["seg"]
    p = _probe(out / d["out"]["path"])["v"]
    tags = [s.get("rotation", 0) for s in p.get("side_data_list", [])] + [int(p.get("tags", {}).get("rotate", 0))]
    assert (p["width"], p["height"], d["out"]["reencoded"]) == (640, 360, True) and not any(tags), (p, tags)
    assert abs(d["src"]["rotation"]) == 90 and (d["src"]["width"], d["src"]["height"]) == (640, 360), d["src"]
    a, b = _frame(sout / sd["out"]["path"], 6.0), _frame(out / d["out"]["path"], 6.0)
    assert a.shape == b.shape and abs(a.astype(int) - b.astype(int)).mean() < 8.0
    assert _checks(d)["court"]["level"] == _checks(sd)["court"]["level"] == "ok"


def test_v2_27_ingest_variable_rate(vids, ing):
    """A variable frame rate (one frame in five missing) becomes constant at the nominal rate (the standard rate nearest
    1 / the median frame interval: 30000/1001 here, not the 24000/1001 average): equal intervals, the duration kept."""
    out, d = ing["vfr"]
    assert d["src"]["vfr"] is True and d["out"]["reencoded"] is True, d["src"]
    p = _probe(out / d["out"]["path"])
    fps = _rate(p["v"]["r_frame_rate"])
    assert abs(fps - 30000 / 1001) < 1e-3 and abs(d["out"]["fps"] - 30000 / 1001) < 1e-3, (p["v"]["r_frame_rate"], d)
    pts = _pts(out / d["out"]["path"])
    gaps = [b - a for a, b in zip(pts, pts[1:], strict=False)]
    assert max(abs(g - 1001 / 30000) for g in gaps) < 1e-3, (min(gaps), max(gaps))
    assert abs(len(pts) - 12 * 30000 / 1001) <= 2 and len(pts) == d["out"]["frames"], (len(pts), d["out"])
    assert abs(d["out"]["duration_s"] - d["src"]["duration_s"]) < 0.1, d


def test_v2_27_ingest_hdr_hevc_av1(ing):
    """10-bit HLG HEVC and AV1 become H.264 yuv420p, tagged BT.709; the court is still found on them."""
    for k in ("hdr", "av1"):
        out, d = ing[k]
        v = _probe(out / d["out"]["path"])["v"]
        assert (v["codec_name"], v["pix_fmt"], d["out"]["codec"], d["out"]["reencoded"]) == ("h264", "yuv420p", "h264",
                                                                                             True), (k, v)  # fmt: skip
        assert _checks(d)["court"]["level"] == "ok", (k, d["checks"])
    out, d = ing["hdr"]
    v = _probe(out / d["out"]["path"])["v"]
    assert d["src"]["hdr"] is True and v.get("color_transfer") == "bt709" and v.get("color_primaries") == "bt709", v
    assert ing["av1"][1]["src"]["codec"] == "av1" and ing["av1"][1]["src"]["hdr"] is False


def test_v2_27_ingest_size_and_rate(ing):
    """2560 x 1440 at 120 fps becomes 1920 x 1080 at 60 fps (a rate above 60 divided by the smallest whole number that
    brings it to <= 60), constant, every frame there."""
    out, d = ing["big"]
    v = _probe(out / d["out"]["path"])["v"]
    assert (v["width"], v["height"], _rate(v["r_frame_rate"])) == (1920, 1080, 60.0), v
    assert abs(d["out"]["frames"] - 6 * 60) <= 2 and d["src"]["fps"] == 120.0, d


def test_v2_27_ingest_rejects(vids, ing, tmp_path):
    """Too short (< 3 s) fails `duration`; a video with no court fails `court` (its message names the court and points to
    the camera guide); `pba ingest` exits 3 on a failed verdict, 0 otherwise."""
    _, d = ing["nocourt"]
    c = _checks(d)
    assert d["verdict"] == "fail" and c["court"]["level"] == "fail" and "sân" in c["court"]["message"].lower(), c
    cmd = [sys.executable, "-m", "pickleball_analysis.cli", "ingest"]
    r = subprocess.run([*cmd, str(vids["short"]), "--out", str(tmp_path / "s")], cwd=ROOT, capture_output=True)
    d = json.loads((tmp_path / "s" / "ingest.json").read_text(encoding="utf-8"))
    assert r.returncode == 3 and _checks(d)["duration"]["level"] == "fail" and d["verdict"] == "fail", (r, d["checks"])
    r = subprocess.run([*cmd, str(vids["seg"]), "--out", str(tmp_path / "g")], cwd=ROOT, capture_output=True)
    assert r.returncode == 0, r


# ---------- the job ------------------------------------------------------------------------------------------------
REPORT = """<!doctype html><html lang="vi"><meta charset="utf-8"><title>Báo cáo</title>
<style>@page { size: 960pt 540pt; margin: 0 } body { margin: 40pt; font: 12pt sans-serif }</style>
<h1>Báo cáo rematch Pick</h1><p>Tóm tắt trận đấu</p></html>"""


def _job(tmp_path, video, **extra):
    d = tmp_path / "job"
    d.mkdir()
    (d / "job.json").write_text(json.dumps({"video": str(video), "mode": "auto"} | extra), encoding="utf-8")
    return d


def _runner(job_dir, calls, rc=0):
    def run(argv):
        calls.append({"argv": list(argv), "status": json.loads((job_dir / "status.json").read_text(encoding="utf-8"))})
        if rc == 0:
            out = Path(argv[argv.index("--out") + 1])
            out.mkdir(parents=True, exist_ok=True)
            (out / "report.html").write_text(REPORT, encoding="utf-8")
        return rc

    return run


def test_v2_27_job_done(vids, tmp_path):
    """`job.json` with the video, the court's points and names: ingest, then `pba run <job>/source.mp4 --out <job>/run
    --points <job>/points.json` (status `running` while it runs), the names in `<job>/run/names.json`, the PDF, state
    `done`, progress 1; `outputs.json` lists files that exist; a second call does nothing more."""
    run_job = require("pickleball_analysis.job", "run_job").run_job
    names = {"A1": "Sơn", "A2": "Hải", "B1": "Minh", "B2": "Tú"}
    job = _job(tmp_path, vids["seg"], court_points=json.loads(POINTS.read_text(encoding="utf-8")), names=names)
    calls = []
    st = run_job(job, runner=_runner(job, calls))
    assert st == json.loads((job / "status.json").read_text(encoding="utf-8")), st
    assert (st["state"], st["progress"], st.get("error")) == ("done", 1.0, None), st
    assert len(calls) == 1 and calls[0]["status"]["state"] == "running", calls
    argv = calls[0]["argv"]
    assert argv[0] == "run" and Path(argv[1]) == job / "source.mp4", argv
    assert (
        Path(argv[argv.index("--out") + 1]) == job / "run"
        and Path(argv[argv.index("--points") + 1]) == job / "points.json"
    )
    assert json.loads((job / "run" / "names.json").read_text(encoding="utf-8")) == names
    assert (job / "ingest.json").is_file() and (job / "run" / "report.pdf").read_bytes()[:5] == b"%PDF-"
    outs = json.loads((job / "outputs.json").read_text(encoding="utf-8"))
    assert (outs["report_html"], outs["report_pdf"]) == ("run/report.html", "run/report.pdf"), outs
    for v in outs.values():
        for p in v if isinstance(v, list) else [v]:
            assert p is None or (job / p).is_file(), (p, outs)
    assert run_job(job, runner=_runner(job, calls))["state"] == "done" and len(calls) == 1


def test_v2_27_job_rejects_input(vids, tmp_path):
    """A failed ingest ends the job: state `failed`, error code `input_rejected`, the failed checks' messages; `pba run`
    never starts; `pba job` exits 3."""
    run_job = require("pickleball_analysis.job", "run_job").run_job
    job, calls = _job(tmp_path, vids["nocourt"]), []
    st = run_job(job, runner=_runner(job, calls))
    assert st["state"] == "failed" and st["error"]["code"] == "input_rejected" and not calls, st
    assert "sân" in st["error"]["message"].lower(), st
    r = subprocess.run(
        [sys.executable, "-m", "pickleball_analysis.cli", "job", str(job)], cwd=ROOT, capture_output=True
    )
    assert r.returncode == 3, r


def test_v2_27_job_resumes(vids, tmp_path):
    """`pba run` failing ends the job `failed` / `run_failed`; calling it again resumes at the run (the ingest is not
    done again) and ends `done`."""
    run_job = require("pickleball_analysis.job", "run_job").run_job
    job = _job(tmp_path, vids["seg"], court_points=json.loads(POINTS.read_text(encoding="utf-8")))
    calls = []
    st = run_job(job, runner=_runner(job, calls, rc=1))
    assert (st["state"], st["error"]["code"]) == ("failed", "run_failed") and st["error"]["message"], st
    first = (job / "ingest.json").stat().st_mtime_ns
    st = run_job(job, runner=_runner(job, calls))
    assert st["state"] == "done" and len(calls) == 2 and (job / "ingest.json").stat().st_mtime_ns == first, st


# ---------- the PDF on the server, and Answer 97 -------------------------------------------------------------------
from test_m7 import check_print_like_prototype, run_dir  # noqa: E402, F401  (QC's report fixture and print rule)


def test_v2_27_print_report(run_dir):  # noqa: F811
    """`print_report(run_dir)` writes `report.pdf` as Chromium prints it (the CSS page size, backgrounds): SPEC v2.26's
    print rules hold on it, as on the browser's print."""
    out, _, _ = run_dir
    pdf = require("pickleball_analysis.report.printpdf", "print_report").print_report(out)
    assert Path(pdf) == out / "report.pdf" and Path(pdf).read_bytes()[:5] == b"%PDF-"
    assert check_print_like_prototype(pdf) == []


def test_v2_27_page3_reading_order(run_dir):  # noqa: F811
    """Answer 97: printed, page 3's grid paints in the order it shows — every child of `can-sua` / `diem-manh` has
    `order` rising with its grid row, so the strengths' title comes after the fix cards in the text."""
    pw = pytest.importorskip("playwright.sync_api")
    _, path, _ = run_dir
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        page.goto(path.resolve().as_uri())
        page.emulate_media(media="print")
        kids = page.evaluate("""() => [...document.querySelectorAll('#can-sua > *, #diem-manh > *')]
            .map((e, i) => { const s = getComputedStyle(e); return [i, s.display, +s.order, parseInt(s.gridRowStart)] })
            .filter(k => k[1] !== 'none' && !isNaN(k[3]))""")
        b.close()
    assert len(kids) >= 4, kids
    rows = [r for *_, r in sorted(kids, key=lambda k: (k[2], k[0]))]
    assert rows == sorted(rows), kids
