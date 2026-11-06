from __future__ import annotations

import collections
import io
import os
import pickle
import zipfile
from pathlib import Path

import pytest

from pickleball_analysis.config import REPO_ROOT
from pickleball_analysis.safety import UnsafeModelError, is_allowed_global, scan_pickle_bytes, verify_checkpoint

SHIPPED = [REPO_ROOT / "models" / "court_best.pt", REPO_ROOT / "models" / "ball,person,paddle.pt"]


class _Evil:
    """Pickling this records a call to os.system; scanning must never execute it."""

    def __init__(self, marker: Path) -> None:
        self.marker = marker

    def __reduce__(self):  # noqa: D105
        return (os.system, (f"echo pwned > {self.marker}",))


@pytest.mark.parametrize("path", SHIPPED, ids=lambda p: p.name)
def test_shipped_models_accepted(path: Path) -> None:
    verify_checkpoint(path)


def test_benign_torch_state_dict_accepted(tmp_path: Path) -> None:
    torch = pytest.importorskip("torch")
    path = tmp_path / "ok.pt"
    torch.save(collections.OrderedDict(weight=torch.zeros(3), bias=torch.ones(2)), path)
    verify_checkpoint(path)


def test_benign_legacy_torch_format_accepted(tmp_path: Path) -> None:
    torch = pytest.importorskip("torch")
    path = tmp_path / "old.pt"
    torch.save(collections.OrderedDict(weight=torch.zeros(3)), path, _use_new_zipfile_serialization=False)
    verify_checkpoint(path)


@pytest.mark.parametrize("protocol", range(0, pickle.HIGHEST_PROTOCOL + 1))
def test_raw_malicious_pickle_rejected_without_execution(tmp_path: Path, protocol: int) -> None:
    marker = tmp_path / "marker.txt"
    path = tmp_path / "evil.pt"
    path.write_bytes(pickle.dumps(_Evil(marker), protocol=protocol))
    with pytest.raises(UnsafeModelError, match="system"):
        verify_checkpoint(path)
    assert not marker.exists()


def test_zip_malicious_checkpoint_rejected_without_execution(tmp_path: Path) -> None:
    torch = pytest.importorskip("torch")
    marker = tmp_path / "marker.txt"
    path = tmp_path / "evil_zip.pt"
    torch.save({"model": _Evil(marker), "w": torch.zeros(2)}, path)
    assert zipfile.is_zipfile(path)
    with pytest.raises(UnsafeModelError, match="system"):
        verify_checkpoint(path)
    assert not marker.exists()


def _sbu(s: str) -> bytes:
    data = s.encode()
    return b"\x8c" + bytes([len(data)]) + data  # SHORT_BINUNICODE


def test_stack_global_resolved_through_memo() -> None:
    # PROTO 4; push 'os', MEMOIZE(0); push 'system', MEMOIZE(1); POP POP; BINGET 0; BINGET 1; STACK_GLOBAL; STOP
    payload = b"\x80\x04" + _sbu("os") + b"\x94" + _sbu("system") + b"\x94" + b"00" + b"h\x00h\x01" + b"\x93" + b"."
    with pytest.raises(UnsafeModelError, match="os.system"):
        scan_pickle_bytes(payload)


def test_unresolvable_stack_global_rejected() -> None:
    # STACK_GLOBAL whose operands are not strings (an empty tuple and None) -> fail closed
    payload = b"\x80\x04" + b")" + b"N" + b"\x93" + b"."
    with pytest.raises(UnsafeModelError, match="unresolvable"):
        scan_pickle_bytes(payload)


def test_ext_opcode_rejected() -> None:
    payload = b"\x80\x02\x82\x01."  # EXT1 1
    with pytest.raises(UnsafeModelError, match="EXT1"):
        scan_pickle_bytes(payload)


@pytest.mark.parametrize(
    ("module", "name"),
    [
        ("builtins", "eval"),
        ("builtins", "exec"),
        ("builtins", "getattr"),
        ("builtins", "__import__"),
        ("os", "system"),
        ("posix", "system"),
        ("subprocess", "Popen"),
        ("torch", "load"),
        ("torch.hub", "load"),
        ("torch.serialization", "load"),
        ("ultralytics.nn.tasks", "torch_safe_load"),
        ("ultralytics.nn.tasks", "attempt_load_weights"),
        ("torch.nn.modules.module", "_addindent"),
    ],
)
def test_dangerous_globals_not_allowed(module: str, name: str) -> None:
    assert not is_allowed_global(module, name)
    payload = pickle.dumps(None, protocol=0).replace(b"N.", f"c{module}\n{name}\n.".encode())
    with pytest.raises(UnsafeModelError):
        scan_pickle_bytes(payload)


@pytest.mark.parametrize(
    ("module", "name"),
    [
        ("collections", "OrderedDict"),
        ("torch._utils", "_rebuild_tensor_v2"),
        ("torch", "FloatStorage"),
        ("torch", "Size"),
        ("torch.nn.modules.conv", "Conv2d"),
        ("ultralytics.nn.tasks", "DetectionModel"),
        ("ultralytics.nn.modules.head", "Pose26"),
        ("builtins", "set"),
    ],
)
def test_model_globals_allowed(module: str, name: str) -> None:
    assert is_allowed_global(module, name)


def test_garbage_and_empty_zip_rejected(tmp_path: Path) -> None:
    garbage = tmp_path / "garbage.pt"
    garbage.write_bytes(b"not a pickle at all")
    with pytest.raises(UnsafeModelError):
        verify_checkpoint(garbage)
    empty_zip = tmp_path / "empty.pt"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("archive/readme.txt", "hi")
    empty_zip.write_bytes(buf.getvalue())
    with pytest.raises(UnsafeModelError, match="without any .pkl"):
        verify_checkpoint(empty_zip)


def test_missing_file_raises_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        verify_checkpoint(tmp_path / "nope.pt")


def test_extra_allowlist_entry() -> None:
    payload = pickle.dumps(None, protocol=0).replace(b"N.", b"cmy.module\nThing\n.")
    with pytest.raises(UnsafeModelError):
        scan_pickle_bytes(payload)
    assert scan_pickle_bytes(payload, extra_allowed=["my.module.Thing"]) == ["my.module.Thing"]
