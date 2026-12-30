"""The strict profile checkers of the Python code: stdlib-only imports in hooks and guards
(`guarded_files`, `third_party_imports`), timed `subprocess.run` (`untimed_runs`), and private
file writes (`chmods_after_writes`), plus the pre-commit hook constants and tool stub used by
`tests/harness/strict.py` and `tests/harness/wikilint.py`.
"""

import ast
import pathlib
import re
import sys
import tomllib

from . import REPO

HOOK = REPO / ".githooks" / "pre-commit"
TOOLS = ("ruff", "basedpyright")
# The directories whose files ruff does not read here.
SKIPPED = frozenset({".git", ".venv", "node_modules", "__pycache__", ".claude"})
# The comment that exempts a call of `subprocess.run` from a timeout, on the line where it starts,
# and the one that exempts a chmod whose mode is never private, on its line; each with a reason.
NO_TIMEOUT = re.compile(r"# no timeout: *\S")
NOT_PRIVATE = re.compile(r"# not private: *\S")


# The modules beyond the standard library that a file may import: the hook probe loads the
# harness's own package, the guard's tables of its four frontends import the guard package by its
# name `guard`, whose parent directory the guard's `__main__` puts on `sys.path`, and the seven hooks
# that read JSON import the guard's `jsonio` from `guard/`, which lies beside them wherever they
# are installed; `kaimon-note.py` also imports its `shell` and `kaimon_session`, and
# `registry-copies.py` its `shell`.
OWN = {
    "hooks/probe.py": frozenset({"harness"}),
    "hooks/context-handoff.py": frozenset({"guard"}),
    "hooks/edit-scope.py": frozenset({"guard"}),
    "hooks/install-drift.py": frozenset({"guard"}),
    "hooks/kaimon-note.py": frozenset({"guard"}),
    "hooks/prompt-log.py": frozenset({"guard"}),
    "hooks/registry-copies.py": frozenset({"guard"}),
    "hooks/worktree.py": frozenset({"guard", "worktree_manifest"}),
    "hooks/guard/frontends/claude.py": frozenset({"guard"}),
    "hooks/guard/frontends/antigravity.py": frozenset({"guard"}),
    "hooks/guard/frontends/opencode.py": frozenset({"guard"}),
    "hooks/guard/frontends/omp.py": frozenset({"guard"}),
}
# The three commands of `githooks/pre-commit-wiki`, as the stubs log them; the cases of
# tests/harness/wikilint.py read them.
COMMANDS = ["ruff format --check --no-cache .", "ruff check --no-cache .", "basedpyright"]
# The three commands of `.githooks/pre-commit`, as the stubs log them; {python} is the interpreter
# of the environment whose bin/ holds the tools.
HOOK_COMMANDS = [
    "ruff format --check --no-cache .",
    "ruff check --no-cache .",
    "basedpyright --pythonpath {python} --baselinemode=lock",
]
# The baseline of basedpyright.
BASELINE = ".basedpyright/baseline.json"

STUB = """#!{python}
import pathlib, sys
tool, args = pathlib.Path(sys.argv[0]).name, sys.argv[1:]
with open({log!r}, "a") as f:
    f.write(" ".join([tool, *args]) + " | " + str(pathlib.Path.cwd()) + "\\n")


def marked(word):
    return sorted(str(p) for p in pathlib.Path(".").rglob("*.py") if word in p.read_text())


if tool == "basedpyright":
    found = marked("BADTYPE")
elif args[0] == "check":
    found = marked("BADLINT")
elif "--check" in args:
    found = marked("BADFORMAT")
    print(*("Would reformat: " + p for p in found), sep="\\n")
    sys.exit(1 if found else 0)
else:
    for p in marked("BADFORMAT"):
        path = pathlib.Path(p)
        path.write_text(path.read_text().replace("BADFORMAT", "formatted"))
    found = []
print(*(p + ":1:1: a finding" for p in found), sep="\\n")
sys.exit(1 if found else 0)
"""


def guarded_files(root: pathlib.Path) -> list[pathlib.Path]:
    """The files that may import only the standard library: each `.py` file below `hooks/`, and the
    hook of the prose repositories, `githooks/pre-commit-wiki`."""
    return sorted(root.glob("hooks/**/*.py")) + sorted(root.glob("githooks/pre-commit-wiki"))


def third_party_imports(root: pathlib.Path) -> list[str]:
    """Each import of a file of `guarded_files(root)` whose top-level module is neither in the
    standard library nor in OWN for that file, as `<path>:<line>: <module>`. A relative import
    names a module of the repository and passes."""
    found: list[str] = []
    for path in guarded_files(root):
        rel = path.relative_to(root).as_posix()
        allowed = sys.stdlib_module_names | OWN.get(rel, frozenset())
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), rel)):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            else:
                continue
            found += [f"{rel}:{node.lineno}: {n}" for n in names if n.partition(".")[0] not in allowed]
    return found


def ruff_files(root: pathlib.Path) -> list[pathlib.Path]:
    """The files that ruff reads below `root`: each `*.py` file outside SKIPPED directories, and each
    file of `extend-include` in `[tool.ruff]` of `root`'s pyproject.toml that exists."""
    found = sorted(p for p in root.rglob("*.py") if not SKIPPED & set(p.relative_to(root).parts))
    project = root / "pyproject.toml"
    if project.is_file():
        ruff = tomllib.loads(project.read_text(encoding="utf-8")).get("tool", {}).get("ruff", {})
        found += [root / name for name in ruff.get("extend-include", []) if (root / name).is_file()]
    return found


def calls(path: pathlib.Path) -> list[ast.Call]:
    """The calls of the Python file at `path`."""
    return [
        n for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"), str(path))) if isinstance(n, ast.Call)
    ]


def attribute_of(call: ast.Call, owner: str) -> str | None:
    """The attribute that `call` calls on the name `owner`, as `run` in `subprocess.run(…)`, or None."""
    f = call.func
    return (
        f.attr
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == owner
        else None
    )


def untimed_runs(root: pathlib.Path) -> list[str]:
    """Each call of `subprocess.run` in `ruff_files(root)` that names no `timeout=`, passes no
    `**` mapping and carries no `# no timeout: <reason>` on the line where it starts, as
    `<path>:<line>`."""
    found: list[str] = []
    for path in ruff_files(root):
        lines = path.read_text(encoding="utf-8").splitlines()
        for call in calls(path):
            keyed = any(k.arg in ("timeout", None) for k in call.keywords)
            if (
                attribute_of(call, "subprocess") == "run"
                and not keyed
                and not NO_TIMEOUT.search(lines[call.lineno - 1])
            ):
                found.append(f"{path.relative_to(root).as_posix()}:{call.lineno}")
    return found


def written(call: ast.Call) -> bool:
    """Whether `call` writes a file: `write_bytes`, `write_text`, `json.dump`, `os.write`,
    `shutil.copy`, `copyfile` or `copy2`, or `open` with a mode that holds `w`, `a` or `x`."""
    f = call.func
    if isinstance(f, ast.Attribute):
        if f.attr in ("write_bytes", "write_text", "copy", "copyfile", "copy2"):
            return True
        return attribute_of(call, "json") == "dump" or attribute_of(call, "os") == "write"
    if isinstance(f, ast.Name) and f.id == "open":
        mode = (
            call.args[1]
            if len(call.args) > 1
            else next((k.value for k in call.keywords if k.arg == "mode"), None)
        )
        return (
            isinstance(mode, ast.Constant)
            and isinstance(mode.value, str)
            and bool(set(mode.value) & set("wax"))
        )
    return False


def private_mode(call: ast.Call) -> bool:
    """Whether `call` is a chmod, `os.chmod(path, mode)` or `path.chmod(mode)`, to a private mode: a
    literal that the owner can read and no group or other can, or a name or an attribute, whose
    value no reading of the text gives."""
    if not isinstance(call.func, ast.Attribute) or call.func.attr != "chmod":
        return False
    args = call.args[1:] if attribute_of(call, "os") == "chmod" else call.args
    if not args:
        return False
    mode = args[0]
    if isinstance(mode, ast.Constant) and isinstance(mode.value, int):
        return mode.value & 0o077 == 0 and mode.value & 0o400 != 0
    return isinstance(mode, (ast.Name, ast.Attribute))


def chmods_after_writes(root: pathlib.Path) -> list[str]:
    """Each chmod to a private mode in `ruff_files(root)`, outside lib/harness/fsutil.py, on a line
    after the first file write of its function and without `# not private: <reason>` on its line,
    as `<path>:<line>`: a secret file that `write_private` does not write."""
    found: set[str] = set()
    for path in ruff_files(root):
        rel = path.relative_to(root).as_posix()
        if rel == "lib/harness/fsutil.py":
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        tree = ast.parse("\n".join(lines), rel)
        for function in ast.walk(tree):
            if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            inside = [n for n in ast.walk(function) if isinstance(n, ast.Call)]
            first = min((n.lineno for n in inside if written(n)), default=None)
            found |= {
                f"{rel}:{n.lineno}"
                for n in inside
                if first is not None
                and n.lineno > first
                and private_mode(n)
                and not NOT_PRIVATE.search(lines[n.lineno - 1])
            }
    return sorted(found, key=lambda site: (site.rpartition(":")[0], int(site.rpartition(":")[2])))
