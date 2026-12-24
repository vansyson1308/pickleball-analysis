"""Release 2.0 (DECISIONS D50, ACCEPTANCE "R2", SPEC v2.30, `docs/prompts/R2_MISSION.md`) — QC's contract tests.

They run on the simulator and on QC's report fixture, without video, GPU or the frozen D-PUB runs; the D-PUB gates
(`pba eval --tier 1`, the flip rate, the job's seconds) are read on the owner's PC at hand-back.

  WP0  the harness: the same path as `pba run`, zero noise is the identity, the evaluation set is QC's file
  WP1  the decoder's key
  WP2  `game_state.json` (API_CONTRACT "game state v1")
  WP3  the page plays the state (hooks `window.pba`, the three marks, "trusted only")
  WP4  the rally replay
  WP5  the report on a phone (AC-8.5)
  WP8  the model registry
  WP10 the version
"""

from __future__ import annotations

import copy
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from qc.acc import analyzed, require

ROOT = Path(__file__).resolve().parents[2]
EVAL_SET = ROOT / "qc" / "eval" / "dpub.json"
MARKS = {"o", "i", "p"}  # observed, interpolated, predicted from the fitted flight (SPEC v2.30)
BALL_MARK = {"det": "o", "interp": "i", "fit": "p"}  # the ball table's `source` (SPEC 4.2)
PHONE_WIDTHS = (360, 390, 430)  # AC-8.5
FIRST_VIEW_BYTES = 900_000  # report.html + the CSS / JS it names statically (not the state, the video, the fonts)


# ---------- WP0: the harness ----------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def sim():
    from qc.sim import scenarios as S

    sc = S.clean(n_rallies=4)
    return sc, analyzed(sc, roster=True), sorted(sc.stream(), key=lambda fd: fd.frame)


def test_r2_eval_measures_what_run_produces(sim):
    """S0-1's exit, kept: `pba eval` re-runs events -> rallies -> score through `pba run`'s own path. On a simulated
    match the harness's rallies are the pipeline's."""
    E = require("pickleball_analysis.eval", "run_events_stages")
    from pickleball_analysis.config import load_config

    sc, md, frames = sim
    rallies, events, shots, _ = E.run_events_stages(
        frames, md.players, md.camera, sc.image_size, sc.fps, sc.match_meta(roster=True), load_config()
    )
    cols = ["t_start", "t_end", "server_id", "winner_team", "end_reason"]
    pd.testing.assert_frame_equal(
        rallies[cols].reset_index(drop=True), md.rallies[cols].reset_index(drop=True), check_dtype=False
    )
    assert len(shots) == len(md.shots)


def test_r2_eval_zero_noise_is_the_identity(sim):
    """F-v2-79 (QC on W, 2026-12-11): with every sigma 0 the perturbation path gave Daytona 55 rallies for 52 and one
    rally per point .848 for .879, so part of each "flip" was the harness. Zero noise must return the inputs."""
    E = require("pickleball_analysis.eval", "perturb_frames", "perturb_players")
    from pickleball_analysis.config import load_config

    sc, md, frames = sim
    same = E.perturb_frames(frames, seed=1, sigma_ball_px=0.0, sigma_person_px=0.0, sigma_conf=0.0)
    assert len(same) == len(frames)
    for a, b in zip(frames, same, strict=True):
        assert a.frame == b.frame and a.balls == b.balls and a.persons == b.persons, a.frame
    players = E.perturb_players(
        md.players, md.camera, sc.image_size, load_config(), seed=1, sigma_person_px=0.0, sigma_conf=0.0
    )
    pd.testing.assert_frame_equal(players, md.players)  # exact: the tables downstream are then byte-identical
    moved = E.perturb_players(md.players, md.camera, sc.image_size, load_config(), seed=1)
    assert not moved[["u", "v"]].equals(md.players[["u", "v"]]) and len(moved) == len(md.players)
    assert float(np.nanmax(np.abs(moved[["x", "y"]].to_numpy() - md.players[["x", "y"]].to_numpy()))) < 1.0


def test_r2_eval_set_is_qcs_file():
    """The evaluation set (clips, their frozen runs, scoring, scorer per decoder, the robustness set) is QC's file;
    the package names no clip. `pba eval --set FILE` reads it (default `qc/eval/dpub.json`)."""
    E = require("pickleball_analysis.eval", "load_eval_set")
    doc = E.load_eval_set(EVAL_SET)
    assert [c["id"] for c in doc["clips"]] == [c["id"] for c in json.loads(EVAL_SET.read_text("utf-8"))["clips"]]
    src = Path(E.__file__).read_text(encoding="utf-8")
    assert not re.search(r"pirates-|daytona|orlando", src, re.I), "the harness names no clip: the set file does"
    out = subprocess.run(
        [sys.executable, "-m", "pickleball_analysis.cli", "eval", "--help"], capture_output=True, text=True
    )
    assert out.returncode == 0 and "--set" in out.stdout and "--full" in out.stdout, out.stdout[-400:]


# ---------- WP1: the decoder's key ----------------------------------------------------------------------------
def test_r2_decoder_key():
    """SPEC v2.30: `rally.decoder: rules | soft`. `rules` is 1.1.1's decoder; `soft` is the default only after its go
    (ACCEPTANCE R2-1)."""
    from pickleball_analysis.config import load_config

    cfg = load_config()
    assert getattr(cfg.rally, "decoder", None) in ("rules", "soft")
    assert load_config(overrides={"rally": {"decoder": "rules"}}).rally.decoder == "rules"


# ---------- WP2: game_state.json ------------------------------------------------------------------------------
def _fixture_match():
    """QC's report fixture (test_metrics.make_matchdata) with what a state needs: the clip's facts, a ball of all
    three sources, one unlikely event."""
    from test_metrics import make_matchdata

    md = make_matchdata()
    fps = 30.0
    n = int(md.players.frame.max()) + 1
    md.info = {**(md.info or {}), "fps": fps, "image_size": [1920, 1080], "n_frames": n, "duration_s": n / fps}
    rows = []
    for k, f in enumerate(range(30, 48)):  # the serve's flight: seen, then a gap filled, then the fitted flight alone
        src = "det" if k < 8 else ("interp" if k < 11 else "fit")
        xyz = (3.0, 1.0 + 0.5 * k, 1.2 - 0.02 * k) if src != "interp" else (math.nan, math.nan, math.nan)
        rows.append((f, f / fps, 900.0 + 6.5 * k, 700.0 - 12.25 * k, 0.6 if src == "det" else math.nan, src, *xyz, 1))
    md.ball = pd.DataFrame(rows, columns=["frame", "t", "u", "v", "conf", "source", "x", "y", "z", "segment_id"])
    md.events = md.events.copy()
    md.events.loc[md.events.index[1], "conf"] = 0.3  # an event the "trusted only" switch hides
    return md


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _check_state(st: dict, md) -> None:  # noqa: C901  (one document, read top to bottom)
    assert st["schema"] == "pba.game_state" and st["version"] == 1
    assert (
        st["fps"] == md.info["fps"]
        and st["image_size"] == md.info["image_size"]
        and st["n_frames"] == md.info["n_frames"]
    )
    court = st["court"]
    assert (court["width_m"], court["length_m"], court["net_y_m"]) == (6.096, 13.4112, 6.7056)
    assert court["nvz_y_m"] == [4.572, 8.8392]
    assert 0.0 < st["trust_p"] < 1.0
    json.dumps(st, allow_nan=False)  # no NaN, no Infinity: a missing value is null

    ids = sorted(md.players.player_id.unique())
    assert [p["id"] for p in st["players"]] == ids and all(p["team"] == p["id"][0] for p in st["players"])
    assert sorted(st["tracks"]) == ids
    for pid in ids:
        tr, rows = st["tracks"][pid], md.players[md.players.player_id == pid].sort_values("frame")
        assert (
            set(tr) >= {"frame", "u", "v", "x", "y", "mark"}
            and len({len(tr[k]) for k in ("frame", "u", "v", "x", "y", "mark")}) == 1
        )
        assert tr["frame"] == rows.frame.astype(int).tolist()
        assert np.allclose(tr["x"], rows.x, atol=0.006) and np.allclose(tr["y"], rows.y, atol=0.006)
        assert np.allclose(tr["u"], rows.u, atol=0.06) and np.allclose(tr["v"], rows.v, atol=0.06)
        assert tr["mark"] == ["i" if i else "o" for i in rows.interpolated.astype(bool)]

    ball, rows = st["ball"], md.ball.sort_values("frame")
    assert set(ball) >= {"frame", "u", "v", "x", "y", "z", "mark"}
    assert ball["frame"] == rows.frame.astype(int).tolist()
    assert ball["mark"] == [BALL_MARK[s] for s in rows.source]
    for key in ("u", "v"):
        assert np.allclose(ball[key], rows[key], atol=0.06)
    for key in ("x", "y", "z"):
        for got, want in zip(ball[key], rows[key], strict=True):
            assert (got is None) == (not math.isfinite(want)), (key, got, want)
            assert got is None or abs(got - want) <= 0.006

    ev = md.events  # in the table's order
    assert len(st["events"]) == len(ev)
    for got, want in zip(st["events"], ev.itertuples(index=False), strict=True):
        assert (got["type"], got["frame"]) == (want.type, int(want.frame)) and abs(got["t"] - want.t) <= 0.0006
        assert got["player_id"] == (want.player_id if isinstance(want.player_id, str) else None)
        if math.isfinite(float(want.conf)):  # the decoder's posterior; null where the table has none (a rally's end)
            assert _is_num(got["p"]) and 0.0 <= got["p"] <= 1.0 and abs(got["p"] - float(want.conf)) <= 0.006
        else:
            assert got["p"] is None
        assert isinstance(got["why"], str) and "rally_id" in got

    assert [r["id"] for r in st["rallies"]] == md.rallies.rally_id.astype(int).tolist()
    for got, want in zip(st["rallies"], md.rallies.itertuples(index=False), strict=True):
        assert abs(got["t_start"] - want.t_start) <= 0.0006 and abs(got["t_end"] - want.t_end) <= 0.0006
        assert (got["server_id"], got["winner_team"], got["end_reason"]) == (
            want.server_id,
            want.winner_team,
            want.end_reason,
        )
        assert isinstance(got["why"], str) and got["n_shots"] == int(want.n_shots)
    assert [s["id"] for s in st["shots"]] == md.shots.shot_id.astype(int).tolist()
    for got, want in zip(st["shots"], md.shots.itertuples(index=False), strict=True):
        assert (got["rally_id"], got["idx"], got["player_id"], got["type"]) == (
            int(want.rally_id),
            int(want.idx),
            want.player_id,
            want.shot_type,
        )
        assert got["frame"] == int(want.frame) and (
            got["speed_mps"] is None or abs(got["speed_mps"] - want.speed_out) <= 0.06
        )


def test_r2_state_of_the_fixture(tmp_path):
    """API_CONTRACT "game state v1": every table row the page draws, columnar, rounded, null for missing; written as
    `game_state.json`; reading it back gives the same document."""
    S = require("pickleball_analysis.state", "build_game_state", "write_game_state", "load_game_state")
    md = _fixture_match()
    st = S.build_game_state(md)
    _check_state(st, md)
    assert st == S.build_game_state(md), "the state is a pure function of the tables"
    path = S.write_game_state(md, tmp_path)
    assert Path(path) == tmp_path / "game_state.json" and S.load_game_state(tmp_path) == st == S.load_game_state(path)
    text = Path(path).read_text(encoding="utf-8")
    assert "NaN" not in text and "Infinity" not in text
    assert len(text) < 60 * len(md.players) + 20_000, "rounded and columnar: about a kilobyte per second of play"


def test_r2_state_of_a_simulated_match(sim):
    """The same on the pipeline's own tables: the ball's three sources, the decoder's posterior, the events' reasons."""
    S = require("pickleball_analysis.state", "build_game_state")
    _, md, _ = sim
    st = S.build_game_state(md)
    _check_state(st, md)
    assert set(st["ball"]["mark"]) <= MARKS and "o" in st["ball"]["mark"]
    ends = [e for e in st["events"] if e["type"] == "rally_end"]
    assert ends and all(e["why"] for e in ends), "every rally end says what decided it (SPEC v2.30)"
    assert all(r["why"] for r in st["rallies"])


# ---------- WP3–WP5: the page -----------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def page_run(tmp_path_factory):
    S = require("pickleball_analysis.state", "write_game_state", "load_game_state")
    mod = require("pickleball_analysis.metrics", "compute_metrics")
    rep = require("pickleball_analysis.report", "write_report")
    from test_m7 import CONFIG

    from pickleball_analysis.io.writers import write_match

    md = _fixture_match()
    md.metrics = mod.compute_metrics(md, None)
    out = tmp_path_factory.mktemp("r2_report")
    write_match(md, out)
    (out / "clips").mkdir()
    clips = [
        {"rally_id": int(r.rally_id), "t_start": float(r.t_start), "t_end": float(r.t_end), "server": r.server_id,
         "winner": r.winner_team, "shots": int(r.n_shots), "flags": [], "file": None, "overlay": None}
        for r in md.rallies.itertuples()
    ]  # fmt: skip  # SPEC v2.30: a rally is a time range of the one source film, no file of its own
    (out / "clips" / "index.json").write_text(
        json.dumps({"video": "source.mp4", "fps": 30.0, "padding_s": 1.0, "clips": clips}), encoding="utf-8"
    )
    S.write_game_state(md, out)
    path = Path(rep.write_report(out, copy.deepcopy(CONFIG)))
    return out, path, md, S.load_game_state(out)


def _open(p, path: Path, width: int = 1280, height: int = 900):
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": width, "height": height})
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(path.resolve().as_uri())  # file://: the offline package opens the same way
    return b, page, errors


def test_r2_page_plays_the_state(page_run):
    """SPEC v2.30: the report draws its overlay itself from the state. `window.pba` is the page's contract with QC:
    `ready` (a promise), `marks(frame)` (what the overlay draws on that source frame, in source pixels),
    `world(frame)` (metres, for the replay), `events(t0, t1)`, `setTrusted(bool)`."""
    pw = pytest.importorskip("playwright.sync_api")
    _, path, md, st = page_run
    with pw.sync_playwright() as p:
        b, page, errors = _open(p, path)
        assert page.evaluate("() => window.pba && window.pba.ready.then(() => true)") is True
        f_det, f_fit, f_none = 33, 45, 200
        got = {f: page.evaluate("f => window.pba.marks(f)", f) for f in (f_det, f_fit, f_none)}
        world = page.evaluate("f => window.pba.world(f)", f_fit)
        legend = page.evaluate(
            "() => [...document.querySelectorAll('#mark-legend [data-mark]')].map(e => [e.dataset.mark, e.textContent.trim()])"
        )
        page.evaluate("() => { window.pba.setTrusted(false); }")
        n_all = page.evaluate("() => window.pba.events(0, 1e9).length")
        page.evaluate("() => { window.pba.setTrusted(true); }")
        trusted = page.evaluate("() => window.pba.events(0, 1e9)")
        pressed = page.evaluate("() => document.querySelector('button#trusted-only').getAttribute('aria-pressed')")
        b.close()
    assert not errors, errors[:3]

    def want(frame: int) -> dict:
        out = {}
        for pid, tr in st["tracks"].items():
            if frame in tr["frame"]:
                k = tr["frame"].index(frame)
                out[("player", pid)] = (tr["u"][k], tr["v"][k], tr["mark"][k])
        if frame in st["ball"]["frame"]:
            k = st["ball"]["frame"].index(frame)
            out[("ball", None)] = (st["ball"]["u"][k], st["ball"]["v"][k], st["ball"]["mark"][k])
        return out

    for f in (f_det, f_fit, f_none):
        mine = {(m["kind"], m.get("id")): (m["u"], m["v"], m["mark"]) for m in got[f]}
        assert set(mine) == set(want(f)), (f, sorted(map(str, mine)), sorted(map(str, want(f))))
        for key, (u, v, mark) in want(f).items():
            assert abs(mine[key][0] - u) <= 0.11 and abs(mine[key][1] - v) <= 0.11 and mine[key][2] == mark, (f, key)
    assert (
        ("ball", None) in want(f_det)
        and want(f_det)[("ball", None)][2] == "o"
        and want(f_fit)[("ball", None)][2] == "p"
    )

    k = st["ball"]["frame"].index(f_fit)
    assert np.allclose(world["ball"], [st["ball"][c][k] for c in "xyz"], atol=0.011)
    for pid, tr in st["tracks"].items():
        if f_fit in tr["frame"]:
            j = tr["frame"].index(f_fit)
            assert np.allclose(world["players"][pid], [tr["x"][j], tr["y"][j]], atol=0.011), pid

    assert {m for m, _ in legend} == MARKS and all(text for _, text in legend), legend
    assert n_all == len(st["events"])
    keep = [e for e in st["events"] if e["p"] is None or e["p"] >= st["trust_p"]]  # an event without a posterior stays
    assert pressed == "true" and len(trusted) == len(keep) < len(st["events"])
    assert all(e["p"] is None or e["p"] >= st["trust_p"] for e in trusted)


def test_r2_rally_replay(page_run):
    """SPEC v2.30: `#replay` draws a rally on the court from the state alone, 2-D always, 3-D where WebGL exists;
    its library is a local file and loads only when the replay is opened."""
    pw = pytest.importorskip("playwright.sync_api")
    out, path, _, st = page_run
    html = path.read_text(encoding="utf-8")
    static = re.findall(r"""<script[^>]+src\s*=\s*["']([^"']+)""", html, re.I)
    assert not [s for s in static if "three" in s.lower()], (
        "three.js is loaded when the replay opens, not with the page"
    )
    with pw.sync_playwright() as p:
        b, page, errors = _open(p, path)
        page.evaluate("() => window.pba.ready")
        rid = st["rallies"][0]["id"]
        page.evaluate("id => window.pba.openReplay(id)", rid)
        page.wait_for_selector("#replay canvas", state="visible", timeout=10_000)
        box = page.evaluate(
            "() => { const r = document.querySelector('#replay canvas').getBoundingClientRect(); return [r.width, r.height]; }"
        )
        ink = page.evaluate(
            """() => { const c = document.querySelector('#replay canvas'); const g = c.getContext('2d');
                 if (!g) return -1; const d = g.getImageData(0, 0, c.width, c.height).data; let n = 0;
                 for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++; return n / (d.length / 4); }"""
        )
        b.close()
    assert not errors, errors[:3]
    assert box[0] >= 240 and box[1] >= 240, box
    assert ink == -1 or ink > 0.02, f"the 2-D court is drawn ({ink})"


@pytest.mark.parametrize("width", PHONE_WIDTHS)
def test_r2_report_on_a_phone(page_run, width):
    """AC-8.5: at a phone's width nothing scrolls sideways and every button is a finger wide (44 px), the replay open."""
    pw = pytest.importorskip("playwright.sync_api")
    _, path, _, st = page_run
    js = """() => [...document.querySelectorAll('button, [role=button], summary, a.btn')]
        .filter(e => e.offsetParent !== null && getComputedStyle(e).visibility !== 'hidden')
        .map(e => { const r = e.getBoundingClientRect(); return [e.tagName + '#' + e.id + '.' + e.className, Math.round(r.width), Math.round(r.height)]; })
        .filter(x => x[1] < 44 || x[2] < 44)"""
    with pw.sync_playwright() as p:
        b, page, errors = _open(p, path, width, 800)
        page.evaluate("() => window.pba.ready")
        closed = (page.evaluate("document.documentElement.scrollWidth"), page.evaluate(js))
        page.evaluate("id => window.pba.openReplay(id)", st["rallies"][0]["id"])
        page.wait_for_selector("#replay canvas", state="visible", timeout=10_000)
        opened = (page.evaluate("document.documentElement.scrollWidth"), page.evaluate(js))
        b.close()
    assert not errors, errors[:3]
    for sw, small in (closed, opened):
        assert sw <= width + 1, (width, sw)
        assert not small, (width, small[:8])


def test_r2_first_view_is_light(page_run):
    """AC-8.5 "a fast first view": the page and what it names statically stay under FIRST_VIEW_BYTES; the state, the
    film, the fonts and the replay's library come after."""
    out, path, _, _ = page_run
    html = path.read_text(encoding="utf-8")
    refs = re.findall(r"""<script[^>]+src\s*=\s*["']([^"'?#]+)""", html, re.I)
    refs += re.findall(r"""<link[^>]+rel\s*=\s*["']stylesheet["'][^>]*href\s*=\s*["']([^"'?#]+)""", html, re.I)
    refs += re.findall(r"""<link[^>]+href\s*=\s*["']([^"'?#]+)["'][^>]*rel\s*=\s*["']stylesheet""", html, re.I)
    sizes = {"report.html": len(html.encode("utf-8"))}
    for r in set(refs):
        f = (path.parent / r).resolve()
        assert f.is_file(), f"{r} is named by the page and missing"
        if not f.name.startswith("game_state"):
            sizes[r] = f.stat().st_size
    assert sum(sizes.values()) <= FIRST_VIEW_BYTES, sorted(sizes.items(), key=lambda kv: -kv[1])[:6]


# ---------- WP8: the model registry ---------------------------------------------------------------------------
def test_r2_model_registry():
    """SPEC v2.30: `models/registry.json` names every weight the program may load, with its role, input, licence and
    where it came from; its hashes are MANIFEST.json's (which `safety.verify_checkpoint` trusts)."""
    reg_path = ROOT / "models" / "registry.json"
    if not reg_path.is_file():
        pytest.skip("models/registry.json not written yet")
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "models" / "MANIFEST.json").read_text(encoding="utf-8"))
    by_file = {m["file"]: m for m in reg["models"]}
    assert set(by_file) == set(manifest), (sorted(by_file), sorted(manifest))
    for file, m in by_file.items():
        assert m["sha256"] == manifest[file], file
        assert m["role"] in {"court", "objects", "persons", "pose", "ball"} and m["licence"] and m["source"], m
        assert isinstance(m["input"], list) and m["precision"] in {"fp32", "fp16"}


# ---------- WP10: the version ---------------------------------------------------------------------------------
def test_r2_version():
    """The release is 2.0.0: `pba --version`, pyproject.toml and CHANGELOG.md's first heading agree (Answer 95)."""
    import pickleball_analysis as pa

    major = int(pa.__version__.split(".")[0])
    if major < 2:
        pytest.skip(f"not released yet ({pa.__version__})")
    head = next(ln for ln in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").splitlines() if ln.startswith("## "))
    assert pa.__version__ in head and pa.__version__.startswith("2.0."), (pa.__version__, head)
