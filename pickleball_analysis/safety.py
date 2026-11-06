"""Static safety gate for pickle-based model checkpoints (SPEC 5.1).

`verify_checkpoint(path)` never unpickles anything. It walks the pickle opcode stream with
`pickletools.genops`, tracks a symbolic stack (only strings are tracked by value) so that
`STACK_GLOBAL` operands can be resolved from preceding string pushes and memo lookups, and rejects
every global reference that is not on an explicit allowlist. Anything it cannot resolve is rejected
(fail closed).
"""

from __future__ import annotations

import io
import pickletools
import zipfile
from collections.abc import Iterable
from pathlib import Path

__all__ = ["UnsafeModelError", "verify_checkpoint", "scan_pickle_bytes", "is_allowed_global"]


class UnsafeModelError(Exception):
    """Raised when a checkpoint references globals outside the allowlist or cannot be verified."""


# Exact (module, name) pairs that are always allowed.
_ALLOWED_EXACT: frozenset[tuple[str, str]] = frozenset(
    {
        ("collections", "OrderedDict"),
        ("collections", "defaultdict"),
        ("builtins", "set"),
        ("builtins", "frozenset"),
        ("builtins", "slice"),
        ("builtins", "complex"),
        ("__builtin__", "set"),
        ("__builtin__", "frozenset"),
        ("__builtin__", "slice"),
        ("torch", "Size"),
        ("torch", "device"),
        ("torch._utils", "_rebuild_tensor"),
        ("torch._utils", "_rebuild_tensor_v2"),
        ("torch._utils", "_rebuild_tensor_v3"),
        ("torch._utils", "_rebuild_parameter"),
        ("torch._utils", "_rebuild_parameter_with_state"),
        ("torch._utils", "_rebuild_device_tensor_from_numpy"),
        ("torch.serialization", "_get_layout"),
        ("torch._tensor", "_rebuild_from_type_v2"),
        ("ultralytics.utils", "IterableSimpleNamespace"),
        ("types", "SimpleNamespace"),
    }
)

_TORCH_DTYPES = frozenset(
    {
        "float16",
        "float32",
        "float64",
        "bfloat16",
        "half",
        "float",
        "double",
        "int8",
        "int16",
        "int32",
        "int64",
        "uint8",
        "bool",
        "long",
        "int",
    }
)

# Module prefixes whose *classes* (CamelCase names) are allowed. Functions in these modules are not.
_ALLOWED_CLASS_MODULE_PREFIXES: tuple[str, ...] = (
    "torch.nn.modules.",
    "ultralytics.nn.modules.",
)


def is_allowed_global(module: str, name: str, extra: Iterable[str] = ()) -> bool:
    """Return True if ``module.name`` may appear in a trusted checkpoint."""
    if (module, name) in _ALLOWED_EXACT:
        return True
    if f"{module}.{name}" in set(extra):
        return True
    if not name.isidentifier() or name.startswith("_"):
        return False  # private helpers are only allowed via the exact list above
    if module == "torch":
        return (name[0].isupper() and name.endswith("Storage")) or name in _TORCH_DTYPES
    if module == "ultralytics.nn.tasks":
        # model classes only (DetectionModel, PoseModel, ...); never the loader functions in that module
        return name[0].isupper() and name.endswith("Model")
    if any(module.startswith(prefix) for prefix in _ALLOWED_CLASS_MODULE_PREFIXES):
        return name[0].isupper()
    return False


_STRING_OPS = frozenset(
    {"STRING", "BINSTRING", "SHORT_BINSTRING", "UNICODE", "BINUNICODE", "SHORT_BINUNICODE", "BINUNICODE8"}
)
_GET_OPS = frozenset({"GET", "BINGET", "LONG_BINGET"})
_PUT_OPS = frozenset({"PUT", "BINPUT", "LONG_BINPUT"})
_FORBIDDEN_OPS = frozenset({"EXT1", "EXT2", "EXT4"})  # copyreg extension registry -> arbitrary globals
_MAX_PICKLES = 5  # legacy (non-zip) torch files hold 5 pickles followed by raw storage bytes


class _Opaque:
    """Placeholder for any non-string stack value."""


_OPAQUE = _Opaque()


def _pop_for(op: pickletools.OpcodeInfo, stack: list[object], marks: list[int]) -> None:
    before = list(op.stack_before)
    if pickletools.markobject in before:
        idx = before.index(pickletools.markobject)
        mark = marks.pop() if marks else 0
        del stack[mark:]
        n_extra = idx  # items below the mark consumed by the op (e.g. the list for APPENDS)
    else:
        n_extra = len(before)
    for _ in range(n_extra):
        if stack:
            stack.pop()


def scan_pickle_bytes(data: bytes, extra_allowed: Iterable[str] = (), label: str = "<pickle>") -> list[str]:
    """Scan one or more concatenated pickles in ``data``; return the list of globals referenced.

    Raises UnsafeModelError on the first disallowed or unresolvable global.
    """
    extra = tuple(extra_allowed)
    found: list[str] = []
    stream = io.BytesIO(data)
    n_pickles = 0
    while stream.tell() < len(data) and n_pickles < _MAX_PICKLES:
        start = stream.tell()
        if data[start : start + 1] != b"\x80" and n_pickles > 0:
            break  # legacy torch format: raw storage bytes follow the pickles
        found.extend(_scan_one(stream, extra, label))
        n_pickles += 1
        if stream.tell() == start:
            break
    if n_pickles == 0:
        raise UnsafeModelError(f"{label}: no pickle stream found")
    return found


def _check(module: object, name: object, extra: tuple[str, ...], label: str, found: list[str]) -> None:
    if not isinstance(module, str) or not isinstance(name, str):
        raise UnsafeModelError(f"{label}: unresolvable STACK_GLOBAL operands (rejected)")
    ref = f"{module}.{name}"
    if not is_allowed_global(module, name, extra):
        raise UnsafeModelError(f"{label}: disallowed global {ref!r}")
    found.append(ref)


def _scan_one(stream: io.BytesIO, extra: tuple[str, ...], label: str) -> list[str]:
    found: list[str] = []
    stack: list[object] = []
    marks: list[int] = []
    memo: dict[int, object] = {}
    try:
        for op, arg, _pos in pickletools.genops(stream):
            name = op.name
            if name in _FORBIDDEN_OPS:
                raise UnsafeModelError(f"{label}: forbidden opcode {name}")
            if name in _STRING_OPS:
                stack.append(arg if isinstance(arg, str) else arg.decode("latin-1"))
            elif name in _GET_OPS:
                stack.append(memo.get(int(arg), _OPAQUE))
            elif name in _PUT_OPS:
                memo[int(arg)] = stack[-1] if stack else _OPAQUE
            elif name == "MEMOIZE":
                memo[len(memo)] = stack[-1] if stack else _OPAQUE
            elif name == "MARK":
                marks.append(len(stack))
            elif name in ("GLOBAL", "INST"):
                module, _, attr = str(arg).partition(" ")
                _check(module, attr, extra, label, found)
                _pop_for(op, stack, marks)
                stack.append(_OPAQUE)
            elif name == "STACK_GLOBAL":
                attr = stack.pop() if stack else _OPAQUE
                module = stack.pop() if stack else _OPAQUE
                _check(module, attr, extra, label, found)
                stack.append(_OPAQUE)
            elif name == "STOP":
                break
            else:
                _pop_for(op, stack, marks)
                stack.extend(_OPAQUE for _ in op.stack_after)
    except UnsafeModelError:
        raise
    except Exception as exc:  # malformed stream -> fail closed
        raise UnsafeModelError(f"{label}: cannot parse pickle stream ({exc})") from exc
    return found


def verify_checkpoint(path: str | Path, extra_allowed: Iterable[str] = ()) -> None:
    """Statically verify a torch/Ultralytics checkpoint. Never unpickles. Raises UnsafeModelError."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"checkpoint not found: {p}")
    if zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as archive:
            pickles = [n for n in archive.namelist() if n.endswith(".pkl")]
            if not pickles:
                raise UnsafeModelError(f"{p}: zip checkpoint without any .pkl entry")
            for member in pickles:
                scan_pickle_bytes(archive.read(member), extra_allowed, label=f"{p.name}:{member}")
        return
    scan_pickle_bytes(p.read_bytes(), extra_allowed, label=p.name)
