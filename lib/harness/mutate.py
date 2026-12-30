"""`harness mutate`: named mutants of the Python code, each applied to a copy of the repository and
run against the parts of `harness test` that should kill it.

    harness mutate SPEC

SPEC is a TOML file with one table per mutant, in the order in which they run:

    [name]
    file = "lib/harness/x.py"   # a path relative to the repository
    anchor = "def f("           # a text on exactly one line of `file`
    old = "a < b"               # a text that occurs exactly once after the end of that line
    new = "a <= b"              # the text that replaces it
    tests = ["x"]               # the parts of `harness test` that should kill the mutant

The copy is a git repository below `tempfile.gettempdir()`: the repository's tracked files and its
untracked files that git does not ignore, with their working-tree bytes, in its index. It is
removed after the run, also after an error, an interrupt, a SIGTERM or a SIGHUP; nothing is
written into the repository or its `.git`.

Before any test runs, a spec that cannot be applied stops the run with exit 2. A spec that cannot
be read, or that holds no mutant, is refused with a message that names the spec. These are refused
with a message that names the mutant: a table without one of the five keys, with another key, or
with a value of the wrong type; an empty `old`; a `file` that the copy does not hold; an `anchor`
on no line or on more than one; an `old` that does not occur exactly once after the anchor's line;
an empty `tests`; a part that `harness test --list` of the copy does not name. A line ends at a
newline only. Then the copy runs `harness test` with the union of the parts, unmutated, and a
result other than `0 wrong` stops the run with exit 2 and its first BAD line, because every mutant
would then be killed by a failure that is not its own.

Each mutant is then applied alone to the unmutated file, and reverted after its run. A mutated
file that `ast.parse` refuses is `invalid` and runs no test. One line per mutant, in the order of
the spec:

    <name> killed: <the first BAD line>
    <name> killed (timeout): <the first BAD line, which is a part's timeout line>
    <name> SURVIVED
    <name> invalid: <the SyntaxError>

and last `<n> mutants, <k> killed, <s> survived, <i> invalid`. A run of `harness test` that fails
with no BAD line, such as a crash at import, kills the mutant with `exit <status> with no BAD
line: <its last line>`. The exit status is 1 when a mutant survives or is invalid, else 0.
"""

import argparse
import ast
import collections.abc
import dataclasses
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import tomllib
import types
from typing import cast

from . import REPO, HarnessError, fmt

KEYS = ("file", "anchor", "old", "new", "tests")
# The BAD line that `harness test` prints for a part that it stops after its timeout.
TIMEOUT_LINE = re.compile(r"BAD  .+: runs longer than \d+ s and is stopped")
# Seconds for a local command: a git command, `harness test --list`, the stop of a child.
GIT_TIMEOUT = 60


@dataclasses.dataclass(frozen=True)
class Mutant:
    name: str
    file: str
    anchor: str
    old: str
    new: str
    tests: tuple[str, ...]


def load(spec: pathlib.Path) -> list[Mutant]:
    """The mutants of the TOML file `spec`, in its order; a spec that holds none, or a table that is
    not one mutant, raises."""
    try:
        data = tomllib.loads(spec.read_bytes().decode("utf-8"))
    except OSError as e:
        raise HarnessError(f"{spec}: {e.strerror}") from None
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise HarnessError(f"{spec}: {e}") from None
    if not data:
        raise HarnessError(f"{spec}: holds no mutant")
    return [mutant(name, table) for name, table in data.items()]


def mutant(name: str, table: object) -> Mutant:
    """The mutant of the table `name`; a table without one of KEYS, with another key, with a value
    of the wrong type, or with an empty `old` raises."""
    if not isinstance(table, dict):
        raise HarnessError(f"{name}: not a table")
    entries = cast("dict[str, object]", table)
    missing = [key for key in KEYS if key not in entries]
    if missing:
        raise HarnessError(f"{name}: no key {', '.join(missing)}")
    other = [key for key in entries if key not in KEYS]
    if other:
        raise HarnessError(f"{name}: the key {', '.join(other)} is none of {', '.join(KEYS)}")
    texts: dict[str, str] = {}
    for key in KEYS[:4]:
        value = entries[key]
        if not isinstance(value, str):
            raise HarnessError(f"{name}: {key} is not a string")
        texts[key] = value
    if not texts["old"]:
        raise HarnessError(f"{name}: old is empty")
    tests = entries["tests"]
    if not isinstance(tests, list):
        raise HarnessError(f"{name}: tests is not a list")
    parts = cast("list[object]", tests)
    if not parts:
        raise HarnessError(f"{name}: tests is empty")
    names = [part for part in parts if isinstance(part, str)]
    if len(names) != len(parts):
        raise HarnessError(f"{name}: tests holds a value that is not a string")
    return Mutant(name, texts["file"], texts["anchor"], texts["old"], texts["new"], tuple(names))


def mutated(m: Mutant, text: str) -> str:
    """`text` with the one `old` after the anchor's line replaced by `new`; an anchor on no line or on
    more than one, and an `old` that does not occur exactly once after that line, raise. A line ends
    at a newline only: a form feed or another separator of `str.splitlines` does not end it."""
    *ended, last = text.split("\n")
    lines = [line + "\n" for line in ended] + ([last] if last else [])
    hits = [i for i, line in enumerate(lines) if m.anchor in line]
    if len(hits) != 1:
        where = "no line" if not hits else f"{len(hits)} lines"
        raise HarnessError(f"{m.name}: the anchor {m.anchor!r} is on {where} of {m.file}")
    start = sum(len(line) for line in lines[: hits[0] + 1])
    after = text[start:]
    count = after.count(m.old)
    if count != 1:
        raise HarnessError(f"{m.name}: {m.old!r} occurs {count} times after the anchor's line of {m.file}")
    return text[:start] + after.replace(m.old, m.new, 1)


def source(m: Mutant, copy: pathlib.Path) -> tuple[pathlib.Path, bytes, str]:
    """The path of the mutant's file in `copy`, its bytes now, and its mutated text; a file that the
    copy does not hold, or that is not UTF-8, raises."""
    path = copy / m.file
    if not path.resolve().is_relative_to(copy.resolve()) or not path.is_file():
        raise HarnessError(f"{m.name}: {m.file} is no file of the repository")
    original = path.read_bytes()
    try:
        text = original.decode("utf-8")
    except UnicodeDecodeError:
        raise HarnessError(f"{m.name}: {m.file} is not UTF-8") from None
    return path, original, mutated(m, text)


def clean(env: collections.abc.Mapping[str, str]) -> dict[str, str]:
    """`env` without the GIT_* variables, which would send a git command to another repository."""
    return {k: v for k, v in env.items() if not k.startswith("GIT_")}


def git(args: list[str], cwd: pathlib.Path, env: dict[str, str], stdin: str = "") -> str:
    """The output of one local git command; a failure raises."""
    p = subprocess.run(
        ["git", *args],  # noqa: S607 -- git from the PATH, as every git command of the harness
        cwd=cwd,
        env=env,
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
        timeout=GIT_TIMEOUT,
    )
    if p.returncode != 0:
        raise HarnessError(f"git {args[0]} in {cwd}: {p.stderr.strip()}")
    return p.stdout


def copy(root: pathlib.Path, dest: pathlib.Path, env: collections.abc.Mapping[str, str]) -> list[str]:
    """Copy the tracked files of `root` and its untracked files that git does not ignore, with their
    working-tree bytes, into `dest`, which becomes a git repository whose index holds them; returns
    their paths. A tracked file that the working tree has deleted is not copied, nor a directory
    such as a submodule's."""
    names = git(["ls-files", "-z", "--cached", "--others", "--exclude-standard"], root, clean(env))
    copied: list[str] = []
    for name in dict.fromkeys(filter(None, names.split("\0"))):
        src, dst = root / name, dest / name
        if not (src.is_symlink() or src.is_file()):
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_symlink():
            dst.symlink_to(src.readlink())
        else:
            shutil.copy2(src, dst)
        copied.append(name)
    # The copy reads no configuration of the caller, so no filter or hook of theirs runs on it.
    quiet = clean(env) | {
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_LITERAL_PATHSPECS": "1",
    }
    git(["init", "-q", "-b", "main"], dest, quiet)
    git(["add", "-f", "--pathspec-from-file=-", "--pathspec-file-nul"], dest, quiet, "\0".join(copied))
    return copied


def tested(copy: pathlib.Path, parts: list[str], env: dict[str, str]) -> tuple[int, str, str]:
    """`harness test` of `copy` with `parts`: (its exit status, its stdout, its stderr). An error or
    an interrupt stops it, and it stops its own parts."""
    p = subprocess.Popen(
        [sys.executable, str(copy / "bin" / "harness"), "test", *parts],
        cwd=copy,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        # No timeout: `harness test` stops each of its parts after its own timeout of 300 s.
        out, err = p.communicate()
    except BaseException:
        p.terminate()
        try:
            p.wait(timeout=GIT_TIMEOUT)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        raise
    return p.returncode, out, err


def verdict(status: int, out: str, err: str) -> tuple[str, str] | None:
    """The kill of one run of `harness test`: ("killed" or "killed (timeout)", its first BAD line, or
    its exit status and last line when it fails with none); None when it passes."""
    bad = next((line for line in out.splitlines() if line.startswith("BAD")), None)
    if bad is not None:
        return ("killed (timeout)" if TIMEOUT_LINE.fullmatch(bad) else "killed", bad)
    if status != 0:
        last = next((line for line in reversed((out + "\n" + err).splitlines()) if line.strip()), "")
        return ("killed", f"exit {status} with no BAD line: {last}")
    return None


def leave(signum: int, _frame: types.FrameType | None) -> None:
    """The handler of SIGTERM and SIGHUP during a run: end it through an exception, so that the child
    stops and the copy is removed."""
    raise SystemExit(128 + signum)


def run(
    spec: pathlib.Path,
    root: pathlib.Path = REPO,
    env: collections.abc.Mapping[str, str] = os.environ,
    scratch: pathlib.Path | None = None,
) -> int:
    """Run the mutants of `spec` on a copy of `root`, below `scratch` or the temporary directory, and
    print one line per mutant and the summary: 1 when a mutant survives or is invalid, else 0. A
    spec that cannot be applied raises before any test runs."""
    mutants = load(spec)
    child = clean(env) | {"PYTHONDONTWRITEBYTECODE": "1"}
    previous = {s: signal.signal(s, leave) for s in (signal.SIGTERM, signal.SIGHUP)}
    try:
        with tempfile.TemporaryDirectory(prefix="harness-mutate-", dir=scratch) as tmp:
            dest = pathlib.Path(tmp) / "repository"
            dest.mkdir()
            copy(root, dest, env)
            for m in mutants:
                source(m, dest)
            listed = subprocess.run(
                [sys.executable, str(dest / "bin" / "harness"), "test", "--list"],
                cwd=dest,
                env=child,
                capture_output=True,
                text=True,
                check=False,
                timeout=GIT_TIMEOUT,
            )
            if listed.returncode != 0:
                raise HarnessError(f"harness test --list of the copy exits {listed.returncode}")
            known = set(listed.stdout.splitlines())
            for m in mutants:
                unknown = [part for part in m.tests if part not in known]
                if unknown:
                    raise HarnessError(f"{m.name}: no part {', '.join(unknown)} in harness test --list")
            union = list(dict.fromkeys(part for m in mutants for part in m.tests))
            failure = verdict(*tested(dest, union, child))
            if failure is not None:
                raise HarnessError(f"the unmutated copy fails harness test {' '.join(union)}: {failure[1]}")
            return each(mutants, dest, child)
    finally:
        for s, handler in previous.items():
            signal.signal(s, handler)


def each(mutants: list[Mutant], dest: pathlib.Path, child: dict[str, str]) -> int:
    """Apply each mutant to its file of the copy `dest` as the file is then, run its parts, revert
    it, and print its line and the summary: 1 when a mutant survives or is invalid, else 0."""
    killed = survived = invalid = 0
    for m in mutants:
        path, original, text = source(m, dest)
        try:
            ast.parse(text, filename=m.file)
        except SyntaxError as e:
            print(f"{m.name} invalid: {type(e).__name__}: {e}", flush=True)
            invalid += 1
            continue
        path.write_bytes(text.encode("utf-8"))
        try:
            kill = verdict(*tested(dest, list(m.tests), child))
        finally:
            path.write_bytes(original)
        if kill is None:
            print(f"{m.name} SURVIVED", flush=True)
            survived += 1
        else:
            print(f"{m.name} {kill[0]}: {kill[1]}", flush=True)
            killed += 1
    print(f"{len(mutants)} mutants, {killed} killed, {survived} survived, {invalid} invalid")
    return 1 if survived or invalid else 0


def cmd_mutate(args: argparse.Namespace) -> int:
    return run(pathlib.Path(cast("str", args.spec)).resolve())


def register(sub: fmt.Subcommands) -> None:
    p = sub.add_parser(
        "mutate",
        help="run named mutants of the Python code against the parts of harness test that should kill them",
        description="Apply each mutant of SPEC, a TOML file, to a copy of the repository, one at a "
        "time, and run harness test of the copy with the mutant's parts. Prints one line per "
        "mutant: killed, SURVIVED or invalid. Exits 1 when a mutant survives or is invalid, 2 "
        "when the spec cannot be applied or the unmutated copy fails its parts.",
    )
    p.add_argument("spec", metavar="SPEC", help="the TOML file of the mutants")
    p.set_defaults(run=cmd_mutate)
