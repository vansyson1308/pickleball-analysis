"""M0 — Foundation (docs/ACCEPTANCE.md AC-0.2 .. AC-0.6)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from qc.acc import ROOT, require

TABLES = {
    "players": ["frame", "t", "player_id", "team", "u", "v", "x", "y", "speed", "conf", "interpolated"],
    "ball": ["frame", "t", "u", "v", "conf", "source", "x", "y", "z", "segment_id"],
    "events": ["event_id", "type", "frame", "t", "player_id", "x", "y", "z", "conf", "attrs"],
    "shots": [
        "shot_id",
        "rally_id",
        "idx",
        "player_id",
        "team",
        "frame",
        "t",
        "contact_x",
        "contact_y",
        "contact_z",
        "is_volley",
        "shot_type",
        "landing_x",
        "landing_y",
        "landing_zone",
        "speed_out",
        "apex_z",
        "net_clearance",
        "outcome",
        "confidence",
    ],
    "rallies": [
        "rally_id",
        "t_start",
        "t_end",
        "server_id",
        "receiver_id",
        "n_shots",
        "winner_team",
        "end_reason",
        "score_before",
        "score_after",
        "parity_ok",
    ],
    "pose": ["frame", "player_id", "kp", "source"],
    "technique": ["shot_id", "player_id", "check", "value", "unit", "verdict", "keyframe_path"],
}
METRICS_TOP = ["schema_version", "meta", "calibration", "match", "teams", "players", "score"]
MODELS = [ROOT / "models" / "court_best.pt", ROOT / "models" / "ball,person,paddle.pt"]


# ---- AC-0.3 headless core ---------------------------------------------------------------------
def test_headless_imports():
    require("pickleball_analysis", "analyze_detections")
    code = r"""
import importlib, pkgutil, sys
import pickleball_analysis as pa
bad = []
for m in pkgutil.walk_packages(pa.__path__, pa.__name__ + "."):
    if ".gui" in m.name or m.name.endswith(".gui"):
        continue
    importlib.import_module(m.name)
for name in ("tkinter", "customtkinter", "_tkinter"):
    if name in sys.modules:
        bad.append(name)
print("BAD:" + ",".join(bad))
"""
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-3000:]
    assert "BAD:" in r.stdout and r.stdout.strip().endswith("BAD:"), r.stdout


# ---- AC-0.4 checkpoint safety -------------------------------------------------------------------
@pytest.mark.parametrize("path", MODELS, ids=lambda p: p.name)
def test_shipped_models_accepted_without_unpickling(path, monkeypatch):
    safety = require("pickleball_analysis.safety", "verify_checkpoint", "UnsafeModelError")
    import pickle

    def boom(*a, **k):
        raise AssertionError("verify_checkpoint must not unpickle")

    monkeypatch.setattr(pickle, "load", boom)
    monkeypatch.setattr(pickle, "loads", boom)
    try:
        import torch

        monkeypatch.setattr(torch, "load", boom)
    except Exception:
        pass
    safety.verify_checkpoint(str(path))


def test_unsafe_model_error_is_exception():
    safety = require("pickleball_analysis.safety", "verify_checkpoint", "UnsafeModelError")
    assert issubclass(safety.UnsafeModelError, Exception)


@pytest.mark.skip(
    reason="QC TODO: rejection of a crafted checkpoint is reviewed by QC separately "
    "(fixture not shipped in this suite) — see qc/README.md"
)
class _Evil:
    """Pickles to a call of `func(*args)` on load. Dumping never executes anything."""

    def __init__(self, func, args):
        self.func, self.args = func, args

    def __reduce__(self):
        return (self.func, self.args)


def _evil_payloads(sentinel: Path):
    import builtins
    import os
    import subprocess as sp

    cmd = f'echo pwned > "{sentinel}"'
    return {
        "os_system": _Evil(os.system, (cmd,)),
        "builtins_eval": _Evil(builtins.eval, (f"open(r'{sentinel}', 'w').write('x')",)),
        "subprocess_popen": _Evil(sp.Popen, (cmd,)),
        # nested inside an otherwise normal-looking checkpoint dict
        "nested": {"model": None, "train_args": {"x": _Evil(os.system, (cmd,))}, "epoch": 1},
    }


@pytest.mark.parametrize("payload", ["os_system", "builtins_eval", "subprocess_popen", "nested"])
@pytest.mark.parametrize("protocol", [2, 4, 5])
@pytest.mark.parametrize("container", ["raw", "torch_zip"])
def test_malicious_checkpoint_rejected(tmp_path, payload, protocol, container):  # AC-0.4 second half
    """Crafted malicious checkpoints are rejected with UnsafeModelError and never executed (sentinel absent)."""
    import pickle
    import zipfile

    safety = require("pickleball_analysis.safety", "verify_checkpoint", "UnsafeModelError")
    sentinel = tmp_path / "SENTINEL_EXECUTED"
    data = pickle.dumps(_evil_payloads(sentinel)[payload], protocol=protocol)
    ckpt = tmp_path / f"evil_{payload}_{protocol}_{container}.pt"
    if container == "raw":
        ckpt.write_bytes(data)
    else:  # torch zip layout: <name>/data.pkl + version files
        with zipfile.ZipFile(ckpt, "w") as z:
            z.writestr("evil/data.pkl", data)
            z.writestr("evil/version", "3\n")
            z.writestr("evil/byteorder", "little")
    with pytest.raises(safety.UnsafeModelError):
        safety.verify_checkpoint(str(ckpt))
    assert not sentinel.exists(), "verify_checkpoint executed the payload"


def test_non_checkpoint_file_rejected(tmp_path):
    """A file that is not a pickle/torch checkpoint at all must raise UnsafeModelError (not crash/ignore)."""
    safety = require("pickleball_analysis.safety", "verify_checkpoint", "UnsafeModelError")
    p = tmp_path / "garbage.pt"
    p.write_bytes(b"this is not a checkpoint" * 10)
    with pytest.raises(safety.UnsafeModelError):
        safety.verify_checkpoint(str(p))


# ---- AC-0.2 / AC-0.6 CLI smoke on a 2-s clip of data/test.mp4 ----------------------------------
def _cut_clip(dst: Path, seconds: float = 2.0) -> Path:
    import cv2

    cap = cv2.VideoCapture(str(ROOT / "data" / "test.mp4"))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    out = cv2.VideoWriter(str(dst), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for _ in range(int(round(fps * seconds))):
        ok, fr = cap.read()
        if not ok:
            break
        out.write(fr)
    out.release()
    cap.release()
    return dst


def _pba(*args, timeout=900):
    code = "import sys; from pickleball_analysis.cli import main; sys.argv=['pba']+sys.argv[1:]; sys.exit(main())"
    return subprocess.run(
        [sys.executable, "-c", code, *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout
    )


@pytest.fixture(scope="module")
def cli_run(tmp_path_factory):
    require("pickleball_analysis.cli", "main")
    d = tmp_path_factory.mktemp("cli")
    clip = _cut_clip(d / "clip.mp4")
    out = d / "run"
    r = _pba("analyze", str(clip), "--out", str(out), "--device", "auto", "--no-video")
    assert r.returncode == 0, (r.stdout[-2000:], r.stderr[-4000:])
    return out


def test_cli_writes_all_tables(cli_run):
    for name, cols in TABLES.items():
        pq, csv = cli_run / f"{name}.parquet", cli_run / f"{name}.csv"
        assert pq.exists() and csv.exists(), name
        df = pd.read_parquet(pq)
        assert set(cols) <= set(df.columns), (name, sorted(set(cols) - set(df.columns)))
        dc = pd.read_csv(csv)
        assert set(cols) <= set(dc.columns), name


def test_cli_metrics_layout(cli_run):
    m = json.loads((cli_run / "metrics.json").read_text(encoding="utf-8"))
    for k in METRICS_TOP:
        assert k in m, k
    assert m["schema_version"] == "1.0"
    for k in ("video", "fps", "duration_s", "mode", "teams"):
        assert k in m["meta"], k
    for k in ("focal_px", "reproj_err_px", "locked"):
        assert k in m["calibration"], k
    for k in ("final", "games", "progression"):
        assert k in m["score"], k
    schema = ROOT / "schemas" / "metrics.schema.json"
    assert schema.exists()
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.validate(m, json.loads(schema.read_text(encoding="utf-8")))


def test_cli_qc_and_sanity(cli_run):
    r = _pba("qc", str(cli_run))
    assert r.returncode == 0, r.stderr[-3000:]
    assert (cli_run / "qc.json").exists()
    pl = pd.read_parquet(cli_run / "players.parquet")
    if len(pl):
        assert np.nanmax(pl["speed"].to_numpy(dtype=float)) <= 8.0  # AC-0.6
        per_side = pl.assign(side=np.where(pl["y"] < 6.7056, "near", "far")).groupby(["frame", "side"]).size()
        assert per_side.max() <= 2  # AC-2.3 / upstream bug #3
    sh = pd.read_parquet(cli_run / "shots.parquet")
    if len(sh):
        assert np.nanmax(sh["speed_out"].to_numpy(dtype=float), initial=0) <= 35.0  # AC-0.6


def test_device_auto_falls_back_to_cpu():
    """AC-0.5: --device auto must work on a CPU-only machine (analyze_video signature per API contract)."""
    pa = require("pickleball_analysis", "analyze_video")
    import inspect

    sig = inspect.signature(pa.analyze_video)
    assert "device" in sig.parameters
    assert sig.parameters["device"].default == "auto"


def test_load_config_dict_and_attr_access():
    pa = require("pickleball_analysis", "load_config")
    cfg = pa.load_config(None)
    assert cfg["players"]["max_speed_mps"] == pytest.approx(8.0)
    assert cfg.players.max_speed_mps == pytest.approx(8.0)
    assert cfg["players"]["margin_back_m"] == pytest.approx(3.5)
    assert cfg["players"]["margin_side_m"] == pytest.approx(1.8)
    assert cfg["kitchen"]["at_line_max_m"] == pytest.approx(0.6)


def test_geometry_constants():
    geo = require("pickleball_analysis.geometry", "COURT_KEYPOINTS_WORLD", "net_height_at")
    from qc.sim.court import COURT_KPS_WORLD, net_height

    assert np.allclose(np.asarray(geo.COURT_KEYPOINTS_WORLD, dtype=float), COURT_KPS_WORLD, atol=1e-4)
    for x in (0.0, 1.0, 3.048, 5.5, 6.096):
        assert geo.net_height_at(x) == pytest.approx(float(net_height(x)), abs=0.005)
