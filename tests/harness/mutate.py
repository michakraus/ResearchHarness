"""The cases of `harness.mutate`: spec parsing, mutation anchoring, verdict classification,
repository copying, whole runs, and signal cleanup."""

import collections.abc
import contextlib
import dataclasses
import io
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import time

from harness import REPO, HarnessError
from harness.mutate import KEYS, Mutant, clean, copy, git, load, mutated, run, verdict

Check = collections.abc.Callable[[object, str], None]

# The stub `bin/harness` of the selftest's fixture: `test --list` prints its parts, and `test NAME…`
# runs NAME… with docs and sweep on the fixture's m.py and prints `ok`/`BAD` lines and, last,
# `<n> cases, <w> wrong`, as `harness test` does. Its `docs` part fails where `git ls-files` fails
# in its root, as the real `docs` does; its `sweep` part fails where PYTHONDONTWRITEBYTECODE is not
# 1, which the real `sweep` does not check.
# Each call appends its arguments to $STUB_LOG and its root to $STUB_ROOTS; `test --list` exits
# $STUB_LIST_EXIT where it is set.
STUB = """\
import os, pathlib, subprocess, sys, time
root = pathlib.Path(__file__).resolve().parent.parent
args = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a") as log:
    log.write(" ".join(args) + "\\n")
with open(os.environ["STUB_ROOTS"], "a") as roots:
    roots.write(str(root) + "\\n")
PARTS = ["a", "broken", "docs", "hang", "slow", "sweep"]
if args == ["test", "--list"]:
    print("\\n".join(PARTS))
    sys.exit(int(os.environ.get("STUB_LIST_EXIT", "0")))
text = (root / "m.py").read_text()
if "CRASH" in text:
    sys.exit("crashed at import")
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env["GIT_CEILING_DIRECTORIES"] = str(root.parent)
lines = []
for name in sorted({*args[1:], "docs", "sweep"}):
    if name == "a":
        ok, label = "X = 1\\n" in text, "a: X is 1"
    elif name == "broken":
        ok, label = False, "broken: fails on any tree"
    elif name == "docs":
        p = subprocess.run(["git", "ls-files"], cwd=root, env=env, capture_output=True, text=True)
        ok, label = p.returncode == 0 and "m.py" in p.stdout.split(), "docs: git ls-files lists m.py"
    elif name == "hang":
        with open(os.environ["STUB_LOG"], "a") as log:
            log.write("pid %d\\n" % os.getpid())
        time.sleep(60)
        ok, label = True, "hang"
    elif name == "slow":
        if "Z = 3" not in text:
            lines.append("BAD  slow: runs longer than 300 s and is stopped")
            continue
        ok, label = True, "slow: Z is 3"
    else:
        ok, label = os.environ.get("PYTHONDONTWRITEBYTECODE") == "1", "sweep: no bytecode is written"
    lines.append(("ok   " if ok else "BAD  ") + label)
wrong = sum(line.startswith("BAD") for line in lines)
print("\\n".join(lines))
print()
print("%d cases, %d wrong" % (len(lines), wrong))
sys.exit(1 if wrong else 0)
"""
FIXTURE = "# fixture\nX = 1\nY = 2\nZ = 3\n"


def spec_cases(check: Check, base: pathlib.Path) -> None:
    """The cases of the spec file, without a repository."""
    path = base / "spec.toml"

    def refused(text: str | bytes) -> str:
        path.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)
        try:
            load(path)
        except HarnessError as e:
            return str(e)
        return ""

    t = "[m]\nfile = 'f'\nanchor = 'a'\nold = 'o'\nnew = 'n'\ntests = ['x']\n"
    path.write_text(t + t.replace("[m]", "[k]"))
    check(
        load(path) == [Mutant("m", "f", "a", "o", "n", ("x",)), Mutant("k", "f", "a", "o", "n", ("x",))],
        "a spec gives its mutants in its order",
    )
    for label, text, start in [
        ("an empty spec", "", f"{path}: holds no mutant"),
        ("a spec of comments only", "# nothing\n", f"{path}: holds no mutant"),
        ("a spec that is not TOML", "[m\n", f"{path}: "),
        ("a spec that is not UTF-8", b"[m]\nfile = '\xff'\n", f"{path}: "),
        ("a key that is no table", "m = 1\n", "m: not a table"),
        ("a table with another key", t + "extra = 1\n", "m: the key extra is none of"),
        ("a nested table", t + "[m.sub]\n", "m: the key sub is none of"),
        ("a file that is no string", t.replace("'f'", "1"), "m: file is not a string"),
        ("an anchor that is no string", t.replace("'a'", "[]"), "m: anchor is not a string"),
        ("an old that is no string", t.replace("'o'", "true"), "m: old is not a string"),
        ("a new that is no string", t.replace("'n'", "2"), "m: new is not a string"),
        ("an empty old", t.replace("'o'", "''"), "m: old is empty"),
        ("tests that is no list", t.replace("['x']", "'x'"), "m: tests is not a list"),
        ("an empty tests", t.replace("['x']", "[]"), "m: tests is empty"),
        ("a test that is no string", t.replace("['x']", "['x', 1]"), "m: tests holds a value"),
    ]:
        message = refused(text)
        check(message.startswith(start), f"{label} is refused, named -> {message!r}")
    for key in KEYS:
        message = refused("".join(line for line in t.splitlines(keepends=True) if not line.startswith(key)))
        check(message == f"m: no key {key}", f"a table without {key} is refused -> {message!r}")
    path.unlink()
    try:
        load(path)
        message = ""
    except HarnessError as e:
        message = str(e)
    check(message.startswith(f"{path}: "), f"a spec that does not exist is refused -> {message!r}")


def mutation_cases(check: Check) -> None:
    """The cases of the anchor and of `old`, without a repository."""

    def apply(anchor: str, old: str, text: str) -> str:
        try:
            return mutated(Mutant("m", "f.py", anchor, old, "N", ("x",)), text)
        except HarnessError as e:
            return f"refused: {e}"

    text = "a = 1\nb = a\nc = a\n"
    for label, anchor, old, src, expected in [
        ("old once after the anchor's line is replaced", "b =", "a", text, "a = 1\nb = a\nc = N\n"),
        ("old on the anchor's own line does not count", "b = a", "a", "a = 1\nb = a\nc = 1\n", "refused"),
        (
            "old on the anchor's line and once after it",
            "b =",
            "1",
            "a = 1\nb = 1\nc = 1\n",
            "a = 1\nb = 1\nc = N\n",
        ),
        ("old that spans lines", "a = 1", "a\nc", text, "a = 1\nb = N = a\n"),
        ("the anchor on the last line", "c =", "a", text, "refused"),
        ("an anchor on no line", "zzz", "a", text, "refused: m: the anchor 'zzz' is on no line of f.py"),
        ("an anchor on two lines", "= a", "a", text, "refused: m: the anchor '= a' is on 2 lines of f.py"),
        ("an anchor that spans lines", "1\nb", "a", text, "refused: m: the anchor '1\\nb' is on no line"),
        (
            "old twice after the anchor",
            "a = 1",
            "a",
            text,
            "refused: m: 'a' occurs 2 times after the anchor's line",
        ),
        (
            "old only before the anchor",
            "c =",
            "1",
            text,
            "refused: m: '1' occurs 0 times after the anchor's line",
        ),
        ("a carriage return stays", "b =", "a", "a = 1\r\nb = a\r\nc = a\r\n", "a = 1\r\nb = a\r\nc = N\r\n"),
        *[
            (
                f"a line runs on past {sep!r}",
                "b =",
                "a",
                f"b = 1{sep}c = a\nd = a\n",
                f"b = 1{sep}c = a\nd = N\n",
            )
            for sep in ["\x0c", "\x1c", "\x1d", "\x1e", "\x85", chr(0x2028), chr(0x2029), "\x0b"]
        ],
    ]:
        got = apply(anchor, old, src)
        check(
            got.startswith(expected) if expected.startswith("refused") else got == expected,
            f"{label} -> {got!r}",
        )


def verdict_cases(check: Check) -> None:
    """The cases of the line of one run of `harness test`, without a repository."""
    timeout = "BAD  slow: runs longer than 300 s and is stopped"
    colon = "BAD  probe:omp: runs longer than 300 s and is stopped"
    for label, args, expected in [
        ("a pass", (0, "ok   a\n\n1 cases, 0 wrong\n", ""), None),
        ("the first BAD line kills", (1, "ok   a\nBAD  a: x\nBAD  b: y\n", ""), ("killed", "BAD  a: x")),
        (
            "a first timeout line kills by timeout",
            (1, f"{timeout}\nBAD  b: y\n", ""),
            ("killed (timeout)", timeout),
        ),
        (
            "a timeout line after another BAD line",
            (1, f"BAD  a: x\n{timeout}\n", ""),
            ("killed", "BAD  a: x"),
        ),
        ("the timeout line of a part with a colon", (1, f"{colon}\n", ""), ("killed (timeout)", colon)),
        ("a timeout line with more text", (1, f"{timeout} now\n", ""), ("killed", f"{timeout} now")),
        ("a BAD line with exit 0", (0, "BAD  a: x\n", ""), ("killed", "BAD  a: x")),
        (
            "a failure with no BAD line",
            (1, "ok   a\n", "Traceback\nNameError: x\n\n"),
            ("killed", "exit 1 with no BAD line: NameError: x"),
        ),
    ]:
        got = verdict(*args)
        check(got == expected, f"verdict: {label} -> {got!r}")


def _table(name: str, old: str, new: str, tests: str = "['a']", file: str = "m.py") -> str:
    return (
        f"[{name}]\nfile = '{file}'\nanchor = '# fixture'\n"
        f"old = '''{old}'''\nnew = '''{new}'''\ntests = {tests}\n"
    )


@dataclasses.dataclass
class _Fixture:
    base: pathlib.Path
    log: pathlib.Path
    scratch: pathlib.Path
    root: pathlib.Path
    env: dict[str, str]
    specs: collections.abc.Iterator[int] = dataclasses.field(default_factory=lambda: iter(range(1000)))

    def state(self) -> list[tuple[str, bytes]]:
        return sorted(
            (str(p.relative_to(self.root)), p.read_bytes()) for p in self.root.rglob("*") if p.is_file()
        )

    def go(self, *tables: str) -> tuple[int | str, list[str], list[str]]:
        """A run of the spec of `tables` on the fixture: (its exit status or the message that stops
        it, its lines, the stub's calls)."""
        path = self.base / f"spec{next(self.specs)}.toml"
        path.write_text("".join(tables))
        self.log.write_text("")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                status: int | str = run(path, self.root, self.env, self.scratch)
            except HarnessError as e:
                status = str(e)
        return status, out.getvalue().splitlines(), self.log.read_text().splitlines()


def _setup_fixture(base: pathlib.Path) -> _Fixture:
    """Build the fixture git repository with stub `bin/harness` below `base`."""
    log, scratch, root = base / "stub.log", base / "scratch", base / "repository"
    scratch.mkdir()
    # Without the caller's PYTHONDONTWRITEBYTECODE, so that the stub sees the one that `run` sets.
    env = {k: v for k, v in clean(os.environ).items() if k != "PYTHONDONTWRITEBYTECODE"} | {
        "STUB_LOG": str(log),
        "STUB_ROOTS": str(base / "roots"),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "mutate",
        "GIT_AUTHOR_EMAIL": "mutate@example.org",
        "GIT_COMMITTER_NAME": "mutate",
        "GIT_COMMITTER_EMAIL": "mutate@example.org",
        "GIT_CEILING_DIRECTORIES": str(base),
    }
    (root / "bin").mkdir(parents=True)
    (root / "bin" / "harness").write_text(STUB)
    (root / "m.py").write_text(FIXTURE)
    (root / ".gitignore").write_text("*.log\n")
    (root / "gone.py").write_text("gone\n")
    (root / "kept.log").write_text("tracked, and ignored by .gitignore\n")
    (root / "link.py").symlink_to("m.py")
    # A name that is pathspec magic, which excludes m.py and matches nothing.
    (root / ":(exclude)m.py").write_text("MAGIC = 1\n")
    git(["init", "-q", "-b", "main"], root, env)
    git(["add", "."], root, env)
    git(["add", "-f", "kept.log"], root, env)
    git(["commit", "-q", "-m", "fixture"], root, env)
    (root / "gone.py").unlink()
    (root / "ignored.log").write_text("ignored\n")
    return _Fixture(base, log, scratch, root, env)


def _copy_cases(check: Check, f: _Fixture) -> None:
    """The copy cases: tracked, untracked, symlinks, pathspec magic, caller GIT_* isolation."""
    base, root, env = f.base, f.root, f.env
    (root / "new.py").write_text("NEW = 1\n")
    (root / "m.py").write_text(FIXTURE + "# changed\n")
    (root / ".gitattributes").write_text("m.py filter=refuse\n")
    home = base / "home"
    home.mkdir()
    (home / ".gitconfig").write_text('[filter "refuse"]\n\tclean = false\n\trequired = true\n')
    dest = base / "copy"
    dest.mkdir()
    caller = {"GIT_DIR": str(base / "nowhere"), "GIT_INDEX_FILE": str(base / "no"), "HOME": str(home)}
    names = copy(root, dest, env | caller)
    try:
        listed = git(["ls-files"], dest, env).split()
    except HarnessError as e:
        listed = [str(e)]
    (root / ".gitattributes").unlink()
    files = [".gitattributes", ".gitignore", ":(exclude)m.py", "bin/harness", "kept.log", "link.py"]
    check(
        sorted(names) == listed == [*files, "m.py", "new.py"]
        and (dest / "m.py").read_text() == FIXTURE + "# changed\n"
        and (dest / "link.py").is_symlink()
        and (dest / "link.py").readlink() == pathlib.Path("m.py")
        and not (dest / "ignored.log").exists(),
        "the copy holds the tracked files, an ignored one too, and the untracked files that git does "
        "not ignore, with their working-tree bytes, a symlink as a symlink, a name that is pathspec "
        "magic as itself, and no deleted file, and git ls-files lists them; no GIT_DIR or global "
        f"filter of the caller acts on it -> {listed}",
    )
    (root / "new.py").unlink()
    (root / "m.py").write_text(FIXTURE)
    elsewhere = base / "not-a-repository"
    elsewhere.mkdir()
    try:
        copy(elsewhere, base / "copy2", env)
        message = ""
    except HarnessError as e:
        message = str(e)
    check(
        message.startswith(f"git ls-files in {elsewhere}: "),
        f"a root that is no git repository stops the copy -> {message!r}",
    )


def _signal_cases(check: Check, f: _Fixture) -> None:
    """SIGTERM, SIGHUP and an interrupt during the unmutated run: the run ends, the stub stops and
    the copy goes."""
    path = f.base / "hang.toml"
    path.write_text(_table("M9", "X = 1", "X = 9", "['hang']"))
    lib = REPO / "lib"
    code = (
        "import pathlib, signal, sys; signal.signal(signal.SIGINT, signal.default_int_handler); "
        "sys.path.insert(0, sys.argv[1]); from harness import mutate; "
        "a = [pathlib.Path(x) for x in sys.argv[2:]]; "
        "sys.exit(mutate.run(a[0], a[1], scratch=a[2]))"
    )
    for sig, expected in [
        (signal.SIGTERM, 128 + signal.SIGTERM),
        (signal.SIGHUP, 128 + signal.SIGHUP),
        (signal.SIGINT, -signal.SIGINT),
    ]:
        f.log.write_text("")
        p = subprocess.Popen(
            [sys.executable, "-c", code, str(lib), str(path), str(f.root), str(f.scratch)],
            env=f.env | {"PYTHONDONTWRITEBYTECODE": "1"},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 30
        while "pid " not in f.log.read_text() and time.monotonic() < deadline and p.poll() is None:
            time.sleep(0.05)
        p.send_signal(sig)
        try:
            status = p.wait(timeout=30)
        except subprocess.TimeoutExpired:
            p.kill()
            status = p.wait()
        pids = [int(line[4:]) for line in f.log.read_text().splitlines() if line.startswith("pid ")]
        check(
            status == expected and len(pids) == 1 and not alive(pids[0]) and not any(f.scratch.iterdir()),
            f"{sig.name} during a run ends it with {expected}, stops the stub and removes the copy "
            f"-> {status}",
        )


def run_cases(check: Check, base: pathlib.Path) -> None:
    """The cases of the copy and of whole runs, on a fixture git repository with a stub `bin/harness`."""
    f = _setup_fixture(base)
    _copy_cases(check, f)

    m1 = _table("M1", "X = 1", "X = 9")
    m2 = _table("M2", "Y = 2", "Y = 3")
    m3 = _table("M3", "Y = 2", "Y = (")
    before = f.state()
    status, lines, calls = f.go(m1, m2, m3)
    check(
        (status, lines[:2], lines[3:])
        == (1, ["M1 killed: BAD  a: X is 1", "M2 SURVIVED"], ["3 mutants, 1 killed, 1 survived, 1 invalid"])
        and lines[2].startswith("M3 invalid: SyntaxError: ")
        and "m.py" in lines[2],
        "a kill, a survivor and an invalid mutant, in the order of the spec, exit 1; the copy is a git "
        "repository, where the stub's docs part, which fails without git ls-files, passes "
        f"-> {status}, {lines}",
    )
    check(
        calls == ["test --list", "test a", "test a", "test a"],
        "the unmutated run and each valid mutant run harness test with their parts, the second mutant on "
        f"the reverted file; the invalid one runs none -> {calls}",
    )
    status, lines, calls = f.go(m2)
    check(
        (status, lines) == (1, ["M2 SURVIVED", "1 mutants, 0 killed, 1 survived, 0 invalid"]),
        f"a survivor alone exits 1 -> {status}, {lines}",
    )
    status, lines, calls = f.go(m3)
    check(
        status == 1
        and lines[1:] == ["1 mutants, 0 killed, 0 survived, 1 invalid"]
        and calls == ["test --list", "test a"],
        f"an invalid mutant alone exits 1 and runs only the unmutated test -> {status}, {lines}, {calls}",
    )
    status, lines, calls = f.go(
        _table("M4", "Z = 3", "Z = 4", "['slow']"),
        _table("M5", "X = 1\nY = 2\nZ = 3", "", "['slow', 'a']"),
        _table("M6", "Y = 2", "CRASH = 1"),
    )
    check(
        (status, lines)
        == (
            0,
            [
                "M4 killed (timeout): BAD  slow: runs longer than 300 s and is stopped",
                "M5 killed: BAD  a: X is 1",
                "M6 killed: exit 1 with no BAD line: crashed at import",
                "3 mutants, 3 killed, 0 survived, 0 invalid",
            ],
        ),
        "a first timeout line is killed (timeout), one after another BAD line a plain kill, a crash a "
        f"kill; all killed exits 0 -> {status}, {lines}",
    )
    check(
        calls == ["test --list", "test slow a", "test slow", "test slow a", "test a"],
        f"the unmutated run takes the union of the parts, in the order of the spec -> {calls}",
    )
    check(f.state() == before, "the runs leave every file of the repository and of its .git as it was")
    roots = {pathlib.Path(line) for line in (base / "roots").read_text().splitlines()}
    copies = 4  # one per run above
    check(
        len(roots) == copies
        and all(r.is_relative_to(f.scratch.resolve()) and not r.exists() for r in roots)
        and not any(f.scratch.iterdir()),
        f"each run makes its copy below the scratch directory and removes it -> {sorted(roots)}",
    )
    _refusal_cases(check, f, before, m1, m2)
    _signal_cases(check, f)


def _refusal_cases(
    check: Check,
    f: _Fixture,
    before: list[tuple[str, bytes]],
    m1: str,
    m2: str,
) -> None:
    """Refusal cases before any mutant test runs."""
    for label, tables, expected, runs in [
        ("an empty spec", [""], "holds no mutant", []),
        (
            "an anchor on no line",
            [m1, m2.replace("# fixture", "nowhere")],
            "M2: the anchor 'nowhere' is on no line",
            [],
        ),
        ("an anchor on two lines", [m2.replace("# fixture", "=")], "M2: the anchor '=' is on 3 lines", []),
        ("old twice after the anchor", [m2.replace("'''Y = 2'''", "' = '")], "M2: ' = ' occurs 3 times", []),
        ("old not after the anchor", [m2.replace("'''Y = 2'''", "'W'")], "M2: 'W' occurs 0 times", []),
        (
            "a file that does not exist",
            [_table("M7", "a", "b", file="no.py")],
            "M7: no.py is no file of the repository",
            [],
        ),
        ("an ignored file", [_table("M7", "a", "b", file="ignored.log")], "M7: ignored.log is no file", []),
        (
            "a file outside the copy, which exists",
            [_table("M7", "X = 1", "X = 9", file=str(f.root / "m.py"))],
            f"M7: {f.root / 'm.py'} is no file of the repository",
            [],
        ),
        ("a directory", [_table("M7", "a", "b", file="bin")], "M7: bin is no file", []),
        ("an empty tests", [m1.replace("['a']", "[]")], "M1: tests is empty", []),
        (
            "an unknown part",
            [m1, m2.replace("['a']", "['a', 'nosuchpart']")],
            "M2: no part nosuchpart",
            ["test --list"],
        ),
        (
            "an unmutated copy that fails its parts",
            [m1.replace("['a']", "['broken']")],
            "the unmutated copy fails harness test broken: BAD  broken: fails on any tree",
            ["test --list", "test broken"],
        ),
    ]:
        status, lines, calls = f.go(*tables)
        check(
            isinstance(status, str) and expected in status and not lines and calls == runs,
            f"{label} stops the run before any mutant's test, named -> {status!r}, {calls}",
        )
    f.env["STUB_LIST_EXIT"] = "3"
    status, lines, calls = f.go(m1)
    del f.env["STUB_LIST_EXIT"]
    check(
        status == "harness test --list of the copy exits 3" and not lines and calls == ["test --list"],
        f"a harness test --list that fails stops the run before any test -> {status!r}, {calls}",
    )
    (f.root / "latin.py").write_bytes(b"# fixture\nX = '\xff'\n")
    status, _, calls = f.go(_table("M8", "X", "x", file="latin.py"))
    (f.root / "latin.py").unlink()
    check(
        status == "M8: latin.py is not UTF-8" and calls == [],
        f"a file that is not UTF-8 is refused -> {status!r}",
    )
    check(
        f.state() == before and not any(f.scratch.iterdir()),
        "a refused run leaves the repository as it was and removes its copy",
    )


def alive(pid: int) -> bool:
    """Whether the process `pid` runs."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def selftest() -> tuple[int, int]:
    """The cases of the spec, the mutation, the verdicts, the copy and whole runs, the last on a
    fixture git repository with a stub `bin/harness`; the real suite never runs here: (number of
    cases, number wrong)."""
    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  mutate: {label}")

    with tempfile.TemporaryDirectory(prefix="harness-mutate-selftest-") as tmp:
        base = pathlib.Path(tmp)
        spec_cases(check, base)
        mutation_cases(check)
        verdict_cases(check)
        run_cases(check, base)
    return total, wrong
