"""The cases of `hooks/guard/jsonio.py`: byte-for-byte parity with `lib/harness/jsonio.py`,
absence of inline `selftest`, standard-library-only imports, and direct runtime checks."""

import ast
import importlib
import os
import pathlib
import sys
import tempfile
from typing import Protocol, cast

from harness import REPO

GUARD_JSONIO = REPO / "hooks" / "guard" / "jsonio.py"
LIB_JSONIO = REPO / "lib" / "harness" / "jsonio.py"
WHERE = "guard-payload"


class Case(Protocol):
    """The recorder of one case: its label and its verdict."""

    def __call__(self, label: str, *, ok: bool) -> None: ...


class GuardJsonio(Protocol):
    """The public surface of `hooks/guard/jsonio.py`."""

    BOM: str
    MAX_DEPTH: int
    HarnessError: type[Exception]

    def loads(self, text: str, *, where: str, top: type[object] = ...) -> object: ...
    def load(self, path: str | os.PathLike[str], *, top: type[object] = ...) -> object: ...


def load_guard_jsonio() -> GuardJsonio:
    """Import `guard.jsonio` from `REPO / "hooks"` without leaving `hooks` on `sys.path`."""
    hooks_dir = str(REPO / "hooks")
    added = hooks_dir not in sys.path
    if added:
        sys.path.insert(0, hooks_dir)
    try:
        importlib.import_module("guard")
        return cast("GuardJsonio", importlib.import_module("guard.jsonio"))
    finally:
        if added and hooks_dir in sys.path:
            sys.path.remove(hooks_dir)


def non_stdlib_imports(path: pathlib.Path) -> list[str]:
    """Every import in `path` outside `sys.stdlib_module_names` (other than `from . import HarnessError`)."""
    tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [
                f"{node.lineno}: {alias.name}"
                for alias in node.names
                if alias.name.partition(".")[0] not in sys.stdlib_module_names
            ]
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:
                if node.level != 1 or node.module is not None:
                    found.append(f"{node.lineno}: relative level={node.level} module={node.module!r}")
                else:
                    found += [
                        f"{node.lineno}: relative import {alias.name}"
                        for alias in node.names
                        if alias.name != "HarnessError"
                    ]
            elif node.module and node.module.partition(".")[0] not in sys.stdlib_module_names:
                found.append(f"{node.lineno}: {node.module}")
    return found


def has_selftest_def(path: pathlib.Path) -> bool:
    """Whether `path` defines a function named `selftest`."""
    tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
    return any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "selftest"
        for node in ast.walk(tree)
    )


def parity_and_hygiene_cases(case: Case, mod: GuardJsonio) -> None:
    """Byte-for-byte parity, no `selftest`, and stdlib-only imports."""
    guard_bytes = GUARD_JSONIO.read_bytes()
    lib_bytes = LIB_JSONIO.read_bytes()
    case(
        "hooks/guard/jsonio.py is byte-for-byte identical to lib/harness/jsonio.py",
        ok=guard_bytes == lib_bytes,
    )
    case(
        "hooks/guard/jsonio.py defines no selftest",
        ok=not hasattr(mod, "selftest") and not has_selftest_def(GUARD_JSONIO),
    )
    case(
        "lib/harness/jsonio.py defines no selftest",
        ok=not has_selftest_def(LIB_JSONIO),
    )
    bad_imports = non_stdlib_imports(GUARD_JSONIO)
    case(
        f"hooks/guard/jsonio.py imports only the standard library: {bad_imports}",
        ok=bad_imports == [],
    )
    with tempfile.TemporaryDirectory(prefix="guard-jsonio-imp-") as tmp:
        probe_root = pathlib.Path(tmp)
        for label, src, want_bad in (
            ("from . import HarnessError", "from . import HarnessError\n", False),
            ("from . import secret_pkg", "from . import secret_pkg\n", True),
            ("from .other import x", "from .other import x\n", True),
            ("import yaml", "import yaml\n", True),
        ):
            probe_file = probe_root / f"{abs(hash(label))}.py"
            probe_file.write_text(src, encoding="utf-8")
            got_bad = non_stdlib_imports(probe_file)
            case(
                f"non_stdlib_imports({label!r}) -> {got_bad}",
                ok=bool(got_bad) == want_bad,
            )


def runtime_cases(case: Case, mod: GuardJsonio) -> None:
    """Direct functional checks of `hooks/guard/jsonio.py` `loads` and `load`."""
    err_cls = mod.HarnessError
    got = mod.loads('{"a": [1, 2.5, "x", true, null]}', where=WHERE)
    case(f"loads reads a valid object -> {got}", ok=got == {"a": [1, 2.5, "x", True, None]})
    case("loads(top=list) reads an array", ok=mod.loads("[1, 2]", where=WHERE, top=list) == [1, 2])
    case("loads(top=str) reads a string", ok=mod.loads('"ok"', where=WHERE, top=str) == "ok")
    case("loads(top=object) reads any value", ok=mod.loads("null", where=WHERE, top=object) is None)

    for label, text, needle in (
        ("duplicate key", '{"k": 1, "k": 2}', '"k"'),
        ("NaN", '{"k": NaN}', "NaN"),
        ("Infinity", '{"k": Infinity}', "Infinity"),
        ("overflow", '{"k": 1e400}', "1e400"),
        ("excessive depth", "[" * (mod.MAX_DEPTH + 1) + "]" * (mod.MAX_DEPTH + 1), str(mod.MAX_DEPTH)),
        ("empty text", "  \n", "empty"),
        ("BOM", mod.BOM + '{"a": 1}', "byte order mark"),
        ("wrong top-level type", "[1]", "an array"),
        ("syntax error", "{bad", "not JSON"),
    ):
        try:
            mod.loads(text, where=WHERE)
            msg = "accepted"
        except err_cls as e:
            msg = str(e)
        case(
            f"loads refuses {label} with guard.HarnessError -> {msg}",
            ok=msg != "accepted" and WHERE in msg and needle in msg,
        )

    with tempfile.TemporaryDirectory(prefix="guard-jsonio-") as tmp:
        root = pathlib.Path(tmp)
        good = root / "ok.json"
        good.write_bytes(b'{"k": "v"}\n')
        case("load reads a regular UTF-8 JSON file", ok=mod.load(good) == {"k": "v"})

        bad_utf8 = root / "bad.json"
        bad_utf8.write_bytes(b'{"k": "\xff"}')
        fifo = root / "pipe.json"
        os.mkfifo(fifo)
        for label, path, needle in (
            ("missing file", root / "missing.json", "cannot read"),
            ("invalid UTF-8", bad_utf8, "not UTF-8"),
            ("FIFO", fifo, "not a regular file"),
        ):
            try:
                mod.load(path)
                msg = "accepted"
            except err_cls as e:
                msg = str(e)
            case(
                f"load refuses {label} with guard.HarnessError -> {msg}",
                ok=msg != "accepted" and str(path) in msg and needle in msg,
            )


def selftest() -> tuple[int, int]:
    """The cases of `hooks/guard/jsonio.py`: (number of cases, number wrong)."""
    total = wrong = 0

    def case(label: str, *, ok: bool) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  guard:jsonio: {label}")

    mod = load_guard_jsonio()
    parity_and_hygiene_cases(case, mod)
    runtime_cases(case, mod)
    return total, wrong
