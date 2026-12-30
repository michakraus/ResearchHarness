"""`harness test`: the harness's own test cases, run as parts, each in a process of its own.

    harness test [NAME ...] [--changed BASE] [--list] [--jobs N] [--log FILE]

A part is a module of lib/harness/ with a `selftest` (inline or in `tests/harness/<name>.py`), by
its module name; an adapter (inline or in `tests/adapters/<name>.py`), by the name of its directory
below adapters/; a guard test module in `tests/guard/test_<name>.py`, as `guard:<name>`; a group of
the hook probe, `probe:<group>`; a group of doctor's cases, `doctor:<group>`; or the contract
sweep, `sweep`. Each part runs in a child process that
prints one line per case and, last, `<n> cases, <w> wrong`. A part that ends with no such line,
or whose exit status disagrees with it, is one more wrong case; a part that runs longer than
TIMEOUT seconds is one wrong case. The run goes on.

Names select those parts; `--changed BASE` selects the parts that OWNERS gives for each path of
`git diff --name-status BASE...HEAD`, and every part when a path has no owner. `docs` and `sweep`
run in every selection. At most `--jobs` parts run at once, half the CPUs by default; their output
is printed whole, part by part, in the order of the part names.

A run holds one of SLOTS slots, an exclusive `flock` on a file below `slot_directory()`, so that at
most two runs share a machine; the kernel frees a slot when the process that holds it ends.
"""

import argparse
import concurrent.futures
import contextlib
import fcntl
import fnmatch
import importlib
import importlib.util
import inspect
import io
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import types
from collections.abc import Callable, Mapping, Sequence
from typing import Protocol, cast
from unittest import mock

from . import REPO, HarnessError

HARNESS = [sys.executable, str(REPO / "bin" / "harness")]
PROBE = REPO / "hooks" / "probe.py"
# The groups of hooks/probe.py, its GROUPS; a case of `selftest` checks that the two agree.
PROBE_GROUPS = (
    "commands",
    "mib",
    "payloads",
    "manifest",
    "drift",
    "omp",
    "opencode",
    "antigravity",
    "kaimon-note",
    "registry-copies",
)
ALWAYS = ("docs", "sweep")
SUMMARY = re.compile(r"(\d+) cases, (\d+) wrong")
TIMEOUT = 300  # seconds per part
GIT_TIMEOUT = 60  # seconds for the `git diff` of `--changed`
SLOTS = 2

# The owners of a path of the repository: the first pattern that matches the whole path gives
# them, as part names or globs over the part names, with `\1` the pattern's group. A path that no
# pattern matches, or whose owners are no part, selects every part.
OWNERS = [
    # The probe groups of these three adapters load their guard files from the repository.
    (r"adapters/(omp|opencode|antigravity)/.+", [r"\1", r"probe:\1"]),
    (r"adapters/([^/]+)/.+", [r"\1"]),
    # The adapters of Antigravity, oh-my-pi and OpenCode install the guard package, and the
    # Antigravity adapter's cases read the path-list check. `hooks/guard/jsonio.py` is a copy of
    # `lib/harness/jsonio.py`, so a change to it also runs `jsonio` and `guard:jsonio`.
    (r"hooks/guard/jsonio\.py", ["jsonio", "guard:jsonio", "antigravity", "omp", "opencode", "probe:*"]),
    (r"hooks/guard/.+", ["antigravity", "omp", "opencode", "probe:*"]),
    (r"hooks/.+", ["probe:*"]),
    # The guards' shared deny list: the three adapters, the sandbox cases and the probe read it.
    (
        r"settings/guard-paths\.json",
        ["antigravity", "omp", "opencode", "sandbox", "probe:antigravity", "probe:omp", "probe:opencode"],
    ),
    (r"launchagents/.+", ["autocommit", "units"]),
    (r"lib/harness/doctor\.py", ["doctor:*"]),
    (r"lib/harness/jsonio\.py", ["jsonio", "guard:jsonio"]),
    (r"lib/harness/([^/]+)\.py", [r"\1"]),
    (r"tests/harness/doctor\.py", ["doctor:*"]),
    (r"tests/harness/([^/]+)\.py", [r"\1"]),
    (r"tests/adapters/([^/]+)\.py", [r"\1"]),
    (r"tests/guard/test_([^/]+)\.py", [r"guard:\1"]),
    (r"docs/src/dependencies\.md", ["docs", "doctor:minimum"]),
    (r"docs/.+", ["docs"]),
    (r"changelog\.d/.+", ["changelog"]),
    # The docs part checks the anchors of the known-issues file.
    (r"KNOWN_ISSUES\.md", ["docs"]),
    # The docs map ast-grep/ to a component page; its rule tests run in the Julia workflow.
    (r"ast-grep/.+", ["docs"]),
    (r"scripts/migrate-known-issues\.py", ["script_cases", "strict"]),
    (r"scripts/screen-pdf\.py", ["script_cases", "strict"]),
]


def external_tests(root: pathlib.Path = REPO) -> dict[str, pathlib.Path]:
    """External test modules below `root/tests/`, mapped from part name to path:
    `tests/harness/<name>.py` -> `<name>`, `tests/adapters/<name>.py` -> `<name>`, and
    `tests/guard/test_<name>.py` -> `guard:<name>`. Duplicate part names raise `HarnessError`."""
    found: dict[str, pathlib.Path] = {}
    for directory, prefix, strip in (
        ("harness", "", ""),
        ("adapters", "", ""),
        ("guard", "guard:", "test_"),
    ):
        folder = root / "tests" / directory
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.py")):
            stem = path.stem
            if stem.startswith("_") or (strip and not stem.startswith(strip)):
                continue
            part = stem.removeprefix(strip)
            if not part:
                continue
            key = f"{prefix}{part}"
            if key in found:
                raise HarnessError(f"duplicate external test part {key!r}: {found[key]} and {path}")
            found[key] = path
    return found


def load_external_selftest(name: str, path: pathlib.Path) -> Callable[[], tuple[int, int]]:
    """Load and return the `selftest` callable from the external test file at `path`."""
    mod_name = f"harness_test_{path.parent.name}_{name.replace(':', '_')}"
    spec = importlib.util.spec_from_file_location(mod_name, path)
    if spec is None or spec.loader is None:
        raise HarnessError(f"{path}: gives no module spec")
    module = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(mod_name, None)
        raise
    fn = getattr(module, "selftest", None)
    if not callable(fn):
        raise HarnessError(f"{path}: defines no callable selftest")
    return cast("Callable[[], tuple[int, int]]", fn)


class _NamedModule(Protocol):
    __name__: str


class _SelftestModule(_NamedModule, Protocol):
    def selftest(self) -> tuple[int, int]: ...


class _Subparsers(Protocol):
    def add_parser(
        self, name: str, *, help: str = ..., description: str = ...
    ) -> argparse.ArgumentParser: ...


def _validated_doctor_tests(module: types.ModuleType, path: pathlib.Path) -> types.ModuleType:
    """Validate that `module`, loaded from `path`, exposes callable `GROUPS` entries and `selftest`."""
    raw_groups: object = getattr(module, "GROUPS", None)
    if not isinstance(raw_groups, Mapping):
        raise HarnessError(f"{path}: defines no non-empty GROUPS mapping of callables")
    groups = cast("Mapping[object, object]", raw_groups)
    if not groups or not all(isinstance(k, str) and k and callable(v) for k, v in groups.items()):
        raise HarnessError(f"{path}: defines no non-empty GROUPS mapping of callables")
    fn: object = getattr(module, "selftest", None)
    if not callable(fn):
        raise HarnessError(f"{path}: defines no callable selftest")
    return module


def load_doctor_tests(root: pathlib.Path = REPO) -> types.ModuleType:
    """Load `tests/harness/doctor.py` via `spec_from_file_location`, caching it in `sys.modules`
    and rejecting inline `selftest` or `GROUPS` on `harness.doctor`."""
    path = root / "tests" / "harness" / "doctor.py"
    if not path.is_file() and root != REPO:
        path = REPO / "tests" / "harness" / "doctor.py"
    if not path.is_file():
        raise HarnessError(f"{path}: missing doctor test module")
    doctor_mod = importlib.import_module("harness.doctor")
    if hasattr(doctor_mod, "selftest") or hasattr(doctor_mod, "GROUPS"):
        raise HarnessError("part doctor defines both inline and external selftest")
    resolved = path.resolve()
    mod_name = "harness_test_harness_doctor"
    cached = sys.modules.get(mod_name)
    if cached is not None:
        cached_file: object = getattr(cached, "__file__", None)
        if isinstance(cached_file, str) and pathlib.Path(cached_file).resolve() == resolved:
            return _validated_doctor_tests(cached, path)
    spec = importlib.util.spec_from_file_location(mod_name, path)
    if spec is None or spec.loader is None:
        raise HarnessError(f"{path}: gives no module spec")
    module = importlib.util.module_from_spec(spec)
    previous = sys.modules.get(mod_name)
    sys.modules[mod_name] = module
    try:
        spec.loader.exec_module(module)
        return _validated_doctor_tests(module, path)
    except BaseException:
        if previous is None:
            sys.modules.pop(mod_name, None)
        else:
            sys.modules[mod_name] = previous
        raise


def part_name(module: object) -> str:
    """The part name of a module of lib/harness/ or of an adapter."""
    name = cast("_NamedModule", module).__name__
    return name.removeprefix("harness_adapter_").rpartition(".")[2]


def parts(modules: Sequence[object], root: pathlib.Path = REPO) -> dict[str, list[str]]:
    """Every part, sorted by name: {name: the command line of the child process that runs it}."""
    doctor_mod = importlib.import_module("harness.doctor")
    doctor_tests = load_doctor_tests(root)
    doctor_groups = tuple(cast("Mapping[str, object]", doctor_tests.GROUPS))
    inline = {
        part_name(m): [*HARNESS, "test", "--part", part_name(m)]
        for m in modules
        if hasattr(m, "selftest") and m is not doctor_mod
    }
    external = {name: [*HARNESS, "test", "--part", name] for name in external_tests(root) if name != "doctor"}
    overlap = sorted((set(inline) | {"sweep"}) & set(external))
    if overlap:
        raise HarnessError(f"part {', '.join(overlap)} defines both inline and external selftest")
    table = inline | external
    table |= {f"doctor:{g}": [*HARNESS, "test", "--part", f"doctor:{g}"] for g in doctor_groups}
    table |= {f"probe:{g}": [sys.executable, str(PROBE), g] for g in PROBE_GROUPS}
    table["sweep"] = [*HARNESS, "test", "--part", "sweep"]
    return dict(sorted(table.items()))


def selftest_of(
    name: str, modules: Sequence[object], root: pathlib.Path = REPO
) -> Callable[[], tuple[int, int]]:
    """The function that the child process of the part `name` runs: () -> (cases, wrong)."""
    if name.startswith("doctor:"):
        doctor_tests = load_doctor_tests(root)
        group = name.partition(":")[2]
        if group not in cast("Mapping[str, object]", doctor_tests.GROUPS):
            raise KeyError(name)
        return lambda: cast("Callable[[tuple[str, ...]], tuple[int, int]]", doctor_tests.selftest)((group,))
    if name == "sweep":
        if name in external_tests(root):
            raise HarnessError(f"part {name} defines both inline and external selftest")
        sweep_mod = importlib.import_module("harness.sweep")
        return cast("Callable[[], tuple[int, int]]", sweep_mod.selftest)
    inline = {part_name(m): cast("_SelftestModule", m).selftest for m in modules if hasattr(m, "selftest")}
    external = external_tests(root)
    if name != "doctor" and name in external:
        if name in inline:
            raise HarnessError(f"part {name} defines both inline and external selftest")
        return load_external_selftest(name, external[name])
    return inline[name]


def owners(path: str, names: Sequence[str]) -> list[str]:
    """The parts of `names` that own `path`, a path relative to the repository, sorted; [] when no
    part does."""
    for pattern, owned in OWNERS:
        m = re.fullmatch(pattern, path)
        if m:
            globs = [m.expand(o) for o in owned]
            return sorted(n for n in names if any(fnmatch.fnmatchcase(n, g) for g in globs))
    return []


def changed(base, names, root=REPO):
    """The parts of `names` that the paths of `git diff --name-status base...HEAD` in `root` select,
    both paths of a rename or a copy, with docs and sweep: (the selected names in the order of
    `names`, one line per path that says what it selects). An empty base, which git would read as
    HEAD, and a base that git cannot resolve raise."""
    if not base:
        raise HarnessError("--changed: BASE is empty")
    p = subprocess.run(
        ["git", "diff", "--name-status", "-z", "--end-of-options", f"{base}...HEAD", "--"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
        timeout=GIT_TIMEOUT,
    )
    if p.returncode != 0:
        message = p.stderr.strip().splitlines()
        raise HarnessError(
            f"--changed {base}: git diff exits {p.returncode}" + (f": {message[0]}" if message else "")
        )
    changelog_mod = importlib.import_module("harness.changelog")
    changes_fn = cast("Callable[[str], list[tuple[str, str]]]", changelog_mod.changes)
    chosen, reasons = set(ALWAYS), []
    for path in dict.fromkeys(path for _, path in changes_fn(p.stdout)):
        owned = owners(path, names)
        if owned:
            chosen |= set(owned)
            reasons.append(f"{path} selects {', '.join(owned)}")
        else:
            chosen = set(names)
            reasons.append(f"{path} has no owner and selects every part")
    return [n for n in names if n in chosen], reasons


# The child processes that run now; an error, an interrupt, a SIGTERM or a SIGHUP of the run stops
# their process groups.
LIVE = set()
LIVE_LOCK = threading.Lock()


def stop(p: subprocess.Popen[str]) -> None:
    """Kill the process group of the child `p`, which was started as a group of its own."""
    with contextlib.suppress(ProcessLookupError):
        os.killpg(p.pid, signal.SIGKILL)


def leave(signum, _frame):
    """The handler of SIGTERM and SIGHUP while parts run: ignore a second one, and end the run with
    status 128 + `signum` through an exception, so that `run_parts` stops the parts first."""
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, signal.SIG_IGN)
    raise SystemExit(128 + signum)


def run_part(name, argv, timeout=TIMEOUT):
    """Run one part's child process: (cases, wrong, its output lines without the summary line).

    A child that ends with no summary line or with an exit status that disagrees with it is one more
    wrong case, and a child that runs longer than `timeout` seconds is stopped and is one wrong case;
    each has a BAD line that names the part. Its stderr follows its stdout, so a crash shows its
    traceback."""
    p = subprocess.Popen(
        argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True
    )
    with LIVE_LOCK:
        LIVE.add(p)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        stop(p)
        out, err = p.communicate()
        lines = out.rstrip().splitlines()
        return (
            1,
            1,
            [*lines, f"BAD  {name}: runs longer than {timeout} s and is stopped", *err.rstrip().splitlines()],
        )
    finally:
        with LIVE_LOCK:
            LIVE.discard(p)
    lines = out.rstrip().splitlines()
    m = SUMMARY.fullmatch(lines[-1]) if lines else None
    body = "\n".join(lines[:-1] if m else lines).rstrip().splitlines()
    n, w = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    if m is None or (p.returncode != 0) != (w > 0):
        body.append(
            f"BAD  {name}: exit {p.returncode} with {'no summary line' if m is None else lines[-1]!r}"
        )
        n, w = n + 1, w + 1
    return n, w, body + err.rstrip().splitlines()


def run_parts(table, jobs, emit, timeout=TIMEOUT):
    """Run the parts of `table`, {name: argv}, at most `jobs` at once, and call
    `emit(name, lines, cases, wrong)` for each part in the order of `table`: (cases, wrong). It runs
    in the main thread, where a SIGTERM or a SIGHUP stops the parts and ends the run (`leave`)."""
    total = wrong = 0
    previous = {s: signal.signal(s, leave) for s in (signal.SIGTERM, signal.SIGHUP)}
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            try:
                results = pool.map(lambda item: run_part(*item, timeout=timeout), table.items())
                for name, (n, w, lines) in zip(table, results, strict=True):
                    emit(name, lines, n, w)
                    total, wrong = total + n, wrong + w
            except BaseException:
                pool.shutdown(wait=False, cancel_futures=True)
                with LIVE_LOCK:
                    for p in LIVE:
                        stop(p)
                raise
    finally:
        for s, handler in previous.items():
            signal.signal(s, handler)
    return total, wrong


def slot_directory():
    """The directory of the slot files: $XDG_RUNTIME_DIR, else $TMPDIR, else /tmp."""
    base = os.environ.get("XDG_RUNTIME_DIR") or os.environ.get("TMPDIR") or "/tmp"
    return pathlib.Path(base) / "research-harness-test"


def take_slot(directory, say, poll=0.5):
    """Hold one of the SLOTS slot files of `directory` with an exclusive `flock` and return the open
    file, which holds the slot until it is closed or the process ends. While every slot is held, call
    `say` once with a line that says the run waits, and try again every `poll` seconds."""
    directory.mkdir(parents=True, exist_ok=True)
    said = False
    while True:
        for i in range(1, SLOTS + 1):
            f = open(directory / f"slot-{i}.lock", "a")
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                f.close()
            else:
                return f
        if not said:
            say(f"harness test: {SLOTS} runs hold the slots of {directory}; this run waits until one ends")
            said = True
        time.sleep(poll)


def jobs_count(text: str) -> int:
    """The argument of --jobs: a whole number of 1 or more."""
    try:
        n = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number") from None
    if n < 1:
        raise argparse.ArgumentTypeError(f"{n} is below 1")
    return n


def _single_module_selftest(name: str) -> Callable[[], tuple[int, int]]:
    """Resolve one inline module or adapter part without importing unrelated modules."""
    cli_mod = importlib.import_module("harness.cli")
    module_names = cast("Sequence[str]", cli_mod.MODULE_NAMES)
    if name in module_names and name != "doctor":
        mod = importlib.import_module(f"harness.{name}")
        fn = getattr(mod, "selftest", None)
        if callable(fn):
            return cast("Callable[[], tuple[int, int]]", fn)
        raise HarnessError(f"no part {name} runs through --part")
    frontends_mod = importlib.import_module("harness.frontends")
    frontend_names = cast("Sequence[str]", frontends_mod.FRONTENDS)
    if name in frontend_names:
        adapter_fn = cast("Callable[[str], types.ModuleType]", frontends_mod.adapter)
        fn = getattr(adapter_fn(name), "selftest", None)
        if callable(fn):
            return cast("Callable[[], tuple[int, int]]", fn)
        raise HarnessError(f"no part {name} runs through --part")
    raise HarnessError(f"no part {name} runs through --part")


def _has_inline_selftest(name: str) -> bool:
    """Whether the single library module or adapter named `name` defines an inline `selftest`."""
    cli_mod = importlib.import_module("harness.cli")
    if name in cast("Sequence[str]", cli_mod.MODULE_NAMES):
        return hasattr(importlib.import_module(f"harness.{name}"), "selftest")
    frontends_mod = importlib.import_module("harness.frontends")
    if name in cast("Sequence[str]", frontends_mod.FRONTENDS):
        adapter_fn = cast("Callable[[str], types.ModuleType]", frontends_mod.adapter)
        return hasattr(adapter_fn(name), "selftest")
    return False


def _part_selftest(name: str, modules: object, root: pathlib.Path = REPO) -> Callable[[], tuple[int, int]]:
    """Resolve the selftest callable for `--part <name>` lazily when `modules` is callable."""
    if name.startswith("probe:"):  # a probe group runs as hooks/probe.py
        raise HarnessError(f"no part {name} runs through --part")
    if not callable(modules):
        seq = cast("Sequence[object]", modules)
        if name not in parts(seq, root):
            raise HarnessError(f"no part {name} runs through --part")
        return selftest_of(name, seq, root)
    if name == "sweep":
        return selftest_of(name, (), root)
    if name.startswith("doctor:"):
        doctor_tests = load_doctor_tests(root)
        if name.partition(":")[2] not in cast("Mapping[str, object]", doctor_tests.GROUPS):
            raise HarnessError(f"no part {name} runs through --part")
        return selftest_of(name, (), root)
    cli_mod = importlib.import_module("harness.cli")
    default_modules = getattr(cli_mod, "_DEFAULT_MODULES", None)
    if modules is default_modules and tuple(cast("Sequence[object]", cli_mod.MODULES)) == cast(
        "tuple[str, ...]", cli_mod.MODULE_NAMES
    ):
        external = external_tests(root)
        if name in external and name != "doctor":
            if _has_inline_selftest(name):
                raise HarnessError(f"part {name} defines both inline and external selftest")
            return load_external_selftest(name, external[name])
        return _single_module_selftest(name)
    resolved = cast("Callable[[], Sequence[object]]", modules)()
    if name not in parts(resolved, root):
        raise HarnessError(f"no part {name} runs through --part")
    return selftest_of(name, resolved, root)


def cmd_test(args: argparse.Namespace, modules: Sequence[object] | Callable[[], Sequence[object]]) -> int:
    part = cast("str | None", args.part)
    if part is not None:
        n, w = _part_selftest(part, modules)()
        print(f"\n{n} cases, {w} wrong")
        return 1 if w else 0
    resolved = modules() if callable(modules) else modules
    table = parts(resolved)
    if args.names and args.changed is not None:
        raise HarnessError("part names and --changed exclude each other")
    unknown = [name for name in args.names if name not in table]
    if unknown:
        raise HarnessError(f"no part {', '.join(unknown)}; `harness test --list` lists the parts")
    if args.names:
        names = [n for n in table if n in {*args.names, *ALWAYS}]
    elif args.changed is not None:
        names, reasons = changed(args.changed, list(table))
        for line in reasons:
            print(f"harness test: {line}", file=sys.stderr)
    else:
        names = list(table)
    if args.list:
        print("\n".join(names))
        return 0
    try:
        log = open(args.log, "w", encoding="utf-8") if args.log else None
    except OSError as e:
        raise HarnessError(f"--log {args.log}: {e.strerror}") from None
    try:
        try:
            slot = take_slot(slot_directory(), lambda line: print(line, file=sys.stderr, flush=True))
        except OSError as e:
            raise HarnessError(f"the slot directory {slot_directory()}: {e.strerror}") from None
        with slot:
            wrong = report(
                {n: table[n] for n in names}, jobs(args.jobs, len(names), os.cpu_count()), log, sys.stdout
            )
    finally:
        if log is not None:
            log.close()
    return 1 if wrong else 0


def jobs(requested, count, cpus):
    """The number of parts that run at once: `requested`, by default half of `cpus` (None when
    unknown) and at least 1, and never more than the `count` parts."""
    return min(requested or max(1, (cpus or 2) // 2), count)


def report(table, at_once, log, out, timeout=TIMEOUT):
    """Run the parts of `table` with `run_parts`, `at_once` at a time, and write each part's lines, a line
    `part <name>: <n> cases, <w> wrong` and, last, the summary `<n> cases, <w> wrong`: all of it to
    `out` when `log` is None, else all of it to `log` and only the BAD lines and the summary to
    `out`. Returns the number of wrong cases."""

    def emit(name, lines, n, w):
        text = "\n".join([*lines, f"part {name}: {n} cases, {w} wrong"]) + "\n"
        if log is None:
            out.write(text)
        else:
            log.write(text)
            out.write("".join(line + "\n" for line in lines if line.startswith("BAD")))
        out.flush()

    total, wrong = run_parts(table, at_once, emit, timeout=timeout)
    summary = f"\n{total} cases, {wrong} wrong\n"
    if log is not None:
        log.write(summary)
    out.write(summary)
    return wrong


def register(sub: _Subparsers, modules: Callable[[], Sequence[object]]) -> None:
    """The subcommand `test`; `modules` returns the modules and adapters whose cases it runs."""
    p = sub.add_parser(
        "test",
        help="run the harness's own test cases, or the parts that a name or a change selects",
        description="Run the harness's own test cases as parts, each in a process of its own: the "
        "cases of each module and adapter, the groups of the hook probe and of doctor, "
        "and the contract sweep. It prints each part's lines and `<n> cases, <w> wrong`, "
        "and exits 1 when a case fails, 2 on a usage error.",
    )
    p.add_argument("names", nargs="*", metavar="NAME", help="run these parts, with docs and sweep")
    p.add_argument(
        "--changed",
        metavar="BASE",
        help="run the parts that own a path of `git diff BASE...HEAD`, with docs and sweep",
    )
    p.add_argument("--list", action="store_true", help="print the selected part names and run nothing")
    p.add_argument(
        "--jobs", type=jobs_count, metavar="N", help="run at most N parts at once; default: half the CPUs"
    )
    p.add_argument(
        "--log", metavar="FILE", help="write every line to FILE, and print only the BAD lines and the summary"
    )
    p.add_argument("--part", help=argparse.SUPPRESS)  # the child process of one part

    def run(args: argparse.Namespace) -> int:
        return cmd_test(args, modules)

    p.set_defaults(run=run)


def selftest():
    """The runner's own cases: (number of cases, number wrong)."""
    total = wrong = 0

    def check(ok, label):
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  testrun: {label}")

    def child(code):
        return [sys.executable, "-c", code]

    def passing(n):
        return child(f"print('ok   a case'); print(); print('{n} cases, 0 wrong')")

    # Each part's result is counted once, also the last one, and emitted whole in the order of the
    # table, whatever the number of jobs.
    table = {
        "a": passing(1),
        "b": passing(2),
        "c": child("import sys; print('BAD  a case'); print('4 cases, 1 wrong'); sys.exit(1)"),
        "d": passing(3),
        "e": passing(5),
    }
    for at_once in (1, 3, 5):
        seen = []
        got = run_parts(table, at_once, lambda name, lines, n, w, seen=seen: seen.append((name, n, w, lines)))
        check(
            got == (15, 1)
            and [s[:3] for s in seen] == [("a", 1, 0), ("b", 2, 0), ("c", 4, 1), ("d", 3, 0), ("e", 5, 0)]
            and seen[0][3] == ["ok   a case"],
            f"--jobs {at_once}: five parts give 15 cases, 1 wrong, each part once and in order: {got}, "
            f"{[s[:3] for s in seen]}",
        )

    # A part that crashes, ends with no summary line, or whose exit status disagrees with its summary
    # is one more wrong case, and the run goes on.
    for label, code, want, text in (
        ("a crash", "raise ValueError('boom')", (1, 1), "ValueError: boom"),
        ("no summary line", "print('ok   a case')", (1, 1), "no summary line"),
        ("exit 1 with no wrong case", "import sys; print('2 cases, 0 wrong'); sys.exit(1)", (3, 1), "exit 1"),
        ("exit 0 with a wrong case", "print('2 cases, 1 wrong')", (3, 2), "exit 0"),
    ):
        n, w, lines = run_part("x", child(code))
        check(
            (n, w) == want
            and any(line.startswith("BAD  x: ") for line in lines)
            and text in "\n".join(lines),
            f"{label}: {(n, w)} -> {want}, a BAD line that names the part, and {text!r} in {lines[-3:]}",
        )

    # A part that runs past the timeout is stopped with the children it started, and is one wrong case.
    start = time.monotonic()
    n, w, lines = run_part(
        "slow",
        child(
            "import subprocess, sys, time; "
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']); "
            "print('ok   a case', flush=True); time.sleep(30)"
        ),
        timeout=1,
    )
    took = time.monotonic() - start
    check(
        (n, w) == (1, 1) and took < 10 and "BAD  slow: runs longer than 1 s and is stopped" in lines,
        f"a part past its timeout: {(n, w)} after {took:.1f} s, {lines}",
    )
    defaults = {
        f.__name__: inspect.signature(f).parameters["timeout"].default for f in (run_part, run_parts, report)
    }
    check(set(defaults.values()) == {300}, f"a part's timeout is 300 s: {defaults}")
    n, w, lines = run_part("x", child("print('2 cases, 0 wrong.')"))
    check((n, w) == (1, 1), f"a last line with more than the summary is no summary line: {(n, w)}, {lines}")

    # --jobs runs the parts at once: three parts of 1.5 s each take less than two of them in a row.
    def mark(*_):
        pass

    before = [signal.signal(s, mark) for s in (signal.SIGTERM, signal.SIGHUP)]
    start = time.monotonic()
    run_parts(
        {k: child("import time; time.sleep(1.5); print('1 cases, 0 wrong')") for k in "abc"},
        3,
        lambda *_: None,
    )
    took = time.monotonic() - start
    check(took < 3, f"--jobs 3 runs three parts of 1.5 s at once: {took:.1f} s")
    after = [signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP)]
    check(after == [mark, mark], f"run_parts gives SIGTERM and SIGHUP their handlers back: {after}")
    try:
        leave(signal.SIGTERM, None)
        code = None
    except SystemExit as e:
        code = e.code
    ignored = [signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP)]
    for s, handler in zip((signal.SIGTERM, signal.SIGHUP), before, strict=True):
        signal.signal(s, handler)
    check(
        code == 128 + signal.SIGTERM and ignored == [signal.SIG_IGN] * 2,
        f"a SIGTERM ends the run with 128 + 15 and ignores a second one: {code}, {ignored}",
    )
    got = [
        jobs(*a)
        for a in (
            (None, 99, None),
            (None, 99, 1),
            (None, 99, 3),
            (None, 99, 16),
            (None, 3, 16),
            (5, 99, 16),
            (50, 3, 16),
        )
    ]
    check(
        got == [1, 1, 1, 8, 3, 5, 3],
        f"--jobs: by default half the CPUs and at least 1, and never more than the parts: {got}",
    )

    # An error of the run stops the parts that still run, with their children.
    def fail(name, *_):
        raise RuntimeError(name)

    start = time.monotonic()
    try:
        run_parts(
            {
                "a": child("import time; time.sleep(0.5); print('1 cases, 0 wrong')"),
                "b": child(
                    "import subprocess, sys, time; "
                    "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']); "
                    "time.sleep(30)"
                ),
            },
            2,
            fail,
        )
        raised = None
    except RuntimeError as e:
        raised = str(e)
    took = time.monotonic() - start
    check(
        raised == "a" and took < 10,
        f"an error of the run stops the other parts: raised {raised!r} after {took:.1f} s",
    )

    # The output: without a log, every line; with one, every line to the log and only the BAD lines
    # and the summary to the terminal.
    two = {
        "a": passing(1),
        "b": child(
            "import sys; print('ok   one'); print('BAD  two'); print('2 cases, 1 wrong'); sys.exit(1)"
        ),
    }
    out = io.StringIO()
    got = report(two, 2, None, out)
    check(
        got == 1
        and out.getvalue()
        == "ok   a case\npart a: 1 cases, 0 wrong\nok   one\nBAD  two\n"
        "part b: 2 cases, 1 wrong\n\n3 cases, 1 wrong\n",
        f"without --log, every line: {got}, {out.getvalue()!r}",
    )
    out, log = io.StringIO(), io.StringIO()
    got = report(two, 2, log, out)
    check(
        got == 1
        and out.getvalue() == "BAD  two\n\n3 cases, 1 wrong\n"
        and log.getvalue()
        == "ok   a case\npart a: 1 cases, 0 wrong\nok   one\nBAD  two\npart b: 2 cases, 1 wrong\n"
        "\n3 cases, 1 wrong\n",
        f"with --log, the BAD lines and the summary: {out.getvalue()!r}, and the log {log.getvalue()!r}",
    )

    # The part table: every module with cases, each adapter, the groups of the probe and of doctor,
    # and the sweep; the probe's groups are those of hooks/probe.py.
    cli = importlib.import_module("harness.cli")
    doctor = load_doctor_tests()

    names = list(parts(cli.modules()))
    spec = importlib.util.spec_from_file_location("harness_probe", PROBE)
    # A path that ends in .py gives a spec with a source loader.
    if spec is None or spec.loader is None:
        raise HarnessError(f"{PROBE} gives no module spec")
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    probe.FIXTURE.cleanup()
    probe.GROUPS.update({"x": lambda: (3, 1), "y": lambda: (4, 1)})
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = probe.cases(["x", "y"])
    check(
        code == 1 and out.getvalue() == "\n7 cases, 2 wrong\n",
        f"the probe adds up its groups and exits 1 with a wrong case: exit {code}, {out.getvalue()!r}",
    )
    for name in ("x", "y"):
        del probe.GROUPS[name]
    check(
        tuple(probe.GROUPS) == PROBE_GROUPS,
        f"PROBE_GROUPS {PROBE_GROUPS} are the groups of hooks/probe.py, {tuple(probe.GROUPS)}",
    )
    check(
        names == sorted(names)
        and {"docs", "sweep", "testrun", "install", "claude", "opencode", "omp", "antigravity"} <= set(names)
        and {f"doctor:{g}" for g in doctor.GROUPS} | {f"probe:{g}" for g in PROBE_GROUPS} <= set(names)
        and not {"doctor", "probe"} & set(names),
        f"the parts, sorted, with the groups of the probe and of doctor and neither whole: {names}",
    )
    for result, want in (((2, 1), 1), ((2, 0), 0)):
        fake = types.SimpleNamespace(__name__="harness.fake", selftest=lambda result=result: result)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = cmd_test(argparse.Namespace(part="fake"), [fake])
        check(
            code == want and out.getvalue() == f"\n{result[0]} cases, {result[1]} wrong\n",
            f"the child of a part with {result} prints its summary and exits {want}: exit {code}, {out.getvalue()!r}",
        )
    with contextlib.redirect_stdout(io.StringIO()):
        here = doctor.selftest(("minimum",))
    n, w, _ = run_part("doctor:minimum", parts(cli.modules())["doctor:minimum"])
    check(
        (n, w) == here and n > 0,
        f"the part doctor:minimum runs that group alone: {(n, w)}, in this process {here}",
    )
    p = subprocess.run(
        [sys.executable, str(PROBE), "no-such-group"], capture_output=True, text=True, check=False, timeout=60
    )
    check(
        p.returncode == 2 and "no-such-group" in p.stderr and "cases" not in p.stdout,
        f"hooks/probe.py no-such-group exits 2 and names it: exit {p.returncode}, {p.stderr.strip()!r}",
    )

    # The owners of a path.
    for path, want in (
        ("lib/harness/profile.py", ["profile"]),
        ("lib/harness/profile.py.orig", []),
        ("lib/harness/fmt.py", ["fmt"]),
        ("lib/harness/doctor.py", sorted(f"doctor:{g}" for g in doctor.GROUPS)),
        ("tests/harness/doctor.py", sorted(f"doctor:{g}" for g in doctor.GROUPS)),
        ("adapters/omp/OMP-DELTA.md", ["omp", "probe:omp"]),
        (
            "hooks/guard/path_list.py",
            sorted(["antigravity", "omp", "opencode", *(f"probe:{g}" for g in PROBE_GROUPS)]),
        ),
        ("adapters/omp/guards.ts", ["omp", "probe:omp"]),
        ("adapters/opencode/plugins/guards.ts", ["opencode", "probe:opencode"]),
        (
            "settings/guard-paths.json",
            ["antigravity", "omp", "opencode", "probe:antigravity", "probe:omp", "probe:opencode", "sandbox"],
        ),
        ("settings/settings.proposal.json", []),
        ("adapters/claude/adapter.py", ["claude"]),
        ("docs/src/dependencies.md", ["docs", "doctor:minimum"]),
        ("docs/src/development.md", ["docs"]),
        ("changelog.d/topic.md", ["changelog"]),
        ("KNOWN_ISSUES.md", ["docs"]),
        ("ast-grep/rules/parse-error.yml", ["docs"]),
        ("ast-grep/rule-tests/scope/Project.toml", ["docs"]),
        ("scripts/migrate-known-issues.py", ["script_cases", "strict"]),
        ("scripts/screen-pdf.py", ["script_cases", "strict"]),
        ("launchagents/claude-autocommit", ["autocommit", "units"]),
        ("launchagents/kaimon.plist", ["autocommit", "units"]),
        ("lib/harness/cli.py", []),
        ("adapters/README.md", []),
        ("bin/harness", []),
    ):
        check(owners(path, names) == want, f"{path} is owned by {want}: {owners(path, names)}")

    # --changed on a repository: a modified path selects its owner, a rename both paths' owners, a
    # path with no owner every part, and a base that git cannot resolve raises.
    with tempfile.TemporaryDirectory(prefix="harness-testrun-") as tmp:
        root = pathlib.Path(tmp)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | {
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.org",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.org",
        }

        program = shutil.which("git") or "git"

        def git(*argv: str) -> None:
            subprocess.run([program, *argv], cwd=root, env=env, check=True, capture_output=True, timeout=60)

        def changed_here(base):
            with mock.patch.dict(os.environ, env, clear=True):
                return changed(base, names, root)

        for path in ("adapters/omp/OMP-DELTA.md", "lib/harness/profile.py"):
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(f"{path}\n" * 20)
        git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "base")
        git("switch", "-q", "-c", "rename")
        (root / "adapters" / "opencode").mkdir()
        git("mv", "adapters/omp/OMP-DELTA.md", "adapters/opencode/OMP-DELTA.md")
        git("commit", "-q", "-m", "rename")
        got, reasons = changed_here("main")
        check(
            got == ["docs", "omp", "opencode", "probe:omp", "probe:opencode", "sweep"] and len(reasons) == 2,
            f"a rename selects the owners of both paths: {got}, {reasons}",
        )
        git("switch", "-q", "-c", "profile", "main")
        (root / "lib" / "harness" / "profile.py").write_text("changed\n")
        git("commit", "-q", "-am", "profile")
        got, reasons = changed_here("main")
        check(
            got == ["docs", "profile", "sweep"] and reasons == ["lib/harness/profile.py selects profile"],
            f"a modified module selects its part: {got}, {reasons}",
        )
        (root / "unowned.txt").write_text("x\n")
        git("add", "unowned.txt")
        git("commit", "-q", "-m", "unowned")
        got, _ = changed_here("main")
        check(got == names, f"a path with no owner selects every part: {len(got)} of {len(names)}")
        # An empty base would read as HEAD...HEAD, and a base that starts with `-` as an option of git.
        for base in ("no-such-ref", "", "--output=x"):
            try:
                changed_here(base)
                raised = None
            except HarnessError as e:
                raised = str(e)
            check(
                raised is not None and base in raised and not list(root.glob("x*")),
                f"the base {base!r} raises and writes no file: {raised!r}",
            )
        # K110: a `git diff` that does not end stops after GIT_TIMEOUT seconds. The stub replaces
        # itself by the sleep, so that no child holds the output pipe after the kill.
        stub = root / "stub"
        stub.mkdir()
        (stub / "git").write_text("#!/bin/sh\nexec sleep 30\n")
        (stub / "git").chmod(0o755)
        start = time.monotonic()
        try:
            with (
                mock.patch(f"{__name__}.GIT_TIMEOUT", 1, create=True),
                mock.patch.dict(os.environ, env | {"PATH": f"{stub}:{env['PATH']}"}, clear=True),
            ):
                changed("main", names, root)
            stopped = "no TimeoutExpired"
        except subprocess.TimeoutExpired as e:
            stopped = f"TimeoutExpired after {e.timeout} s"
        seconds = time.monotonic() - start
        check(
            stopped == "TimeoutExpired after 1 s" and seconds < 20,
            f"K110: a git diff of --changed that does not end stops: {stopped}, in {seconds:.1f} s",
        )

        # The slots: with both held, a run says once that it waits and holds a slot once one frees.
        slots = root / "slots"
        slots.mkdir()
        held = [open(slots / f"slot-{i}.lock", "a") for i in (1, 2)]
        for f in held:
            fcntl.flock(f, fcntl.LOCK_EX)
        said, taken = [], []
        waiter = threading.Thread(target=lambda: taken.append(take_slot(slots, said.append, poll=0.05)))
        waiter.start()
        time.sleep(0.5)
        waiting = waiter.is_alive() and not taken
        held[1].close()
        waiter.join(10)
        check(
            waiting
            and len(said) == 1
            and "waits" in said[0]
            and len(taken) == 1
            and taken[0].name.endswith("slot-2.lock"),
            f"a third run waits while two hold the slots, says so once, and takes the slot that frees: "
            f"waited {waiting}, said {said}, took {[f.name for f in taken]}",
        )
        for f in [held[0], *taken]:
            f.close()
        free = take_slot(slots, said.append)
        check(len(said) == 1, f"a free slot is taken with no wait: said {said}")
        free.close()

        # Two runs that hold a slot each make a third wait.
        said, taken = [], []
        runs = [take_slot(slots, said.append), take_slot(slots, said.append)]
        waiter = threading.Thread(target=lambda: taken.append(take_slot(slots, said.append, poll=0.05)))
        waiter.start()
        time.sleep(0.5)
        waiting = waiter.is_alive() and not taken
        runs[0].close()
        waiter.join(10)
        check(
            waiting
            and not said[1:]
            and len(taken) == 1
            and sorted(f.name for f in runs) == [str(slots / "slot-1.lock"), str(slots / "slot-2.lock")],
            f"two runs of take_slot hold the two slots and a third waits: waited {waiting}, "
            f"held {[f.name for f in runs]}, said {said}",
        )
        for f in [runs[1], *taken]:
            f.close()

        # A slot directory that cannot be made is a usage error, before any part runs.
        (root / "a-file").write_text("x\n")
        p = subprocess.run(
            [*HARNESS, "test", "docs"],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
            env=os.environ | {"XDG_RUNTIME_DIR": str(root / "a-file")},
        )
        check(
            p.returncode == 2
            and "a-file" in p.stderr
            and "Traceback" not in p.stderr
            and "ok " not in p.stdout,
            f"a slot directory that cannot be made exits 2: exit {p.returncode}, {p.stderr.strip()[-200:]!r}",
        )

        # A SIGTERM or a SIGHUP of the run stops the parts that still run, as an interrupt does.
        for signum in (signal.SIGTERM, signal.SIGHUP):
            pidfile = root / f"part-{signum}.pid"
            part = [
                sys.executable,
                "-c",
                f"import os, time; open({str(pidfile)!r}, 'w').write(str(os.getpid())); time.sleep(30)",
            ]
            run = subprocess.Popen(
                [
                    sys.executable,
                    "-c",
                    f"import sys; sys.path.insert(0, {str(REPO / 'lib')!r}); "
                    f"from harness import testrun; testrun.run_parts({{'a': {part!r}}}, 1, "
                    "lambda *_: None)",
                ]
            )
            deadline = time.monotonic() + 20
            while not (pidfile.exists() and pidfile.read_text()) and time.monotonic() < deadline:
                time.sleep(0.05)
            pid = int(pidfile.read_text() or 0) if pidfile.exists() else 0
            run.send_signal(signum)
            try:
                ended = run.wait(10)
            except subprocess.TimeoutExpired:
                run.kill()
                run.wait(5)
                ended = None
            deadline = time.monotonic() + 5
            alive = pid > 0
            while alive and time.monotonic() < deadline:
                try:
                    os.kill(pid, 0)
                    time.sleep(0.05)
                except ProcessLookupError:
                    alive = False
            if alive:
                os.kill(pid, signal.SIGKILL)
            check(
                pid > 0 and not alive and ended == 128 + signum,
                f"a {signal.Signals(signum).name} of the run stops its parts: part {pid} alive {alive}, "
                f"the run exits {ended}",
            )

        # The slot directory, and --list, which takes no slot.
        for variables, want in (
            ({"XDG_RUNTIME_DIR": "/x", "TMPDIR": "/t"}, "/x"),
            ({"XDG_RUNTIME_DIR": "", "TMPDIR": "/t"}, "/t"),
            ({}, "/tmp"),
        ):
            clean = {k: v for k, v in os.environ.items() if k not in ("XDG_RUNTIME_DIR", "TMPDIR")}
            with mock.patch.dict(os.environ, clean | variables, clear=True):
                got = slot_directory()
            check(
                got == pathlib.Path(want) / "research-harness-test",
                f"the slot directory with {variables}: {got}",
            )
        runtime = root / "runtime"
        (runtime / "research-harness-test").mkdir(parents=True)
        held = [open(runtime / "research-harness-test" / f"slot-{i}.lock", "a") for i in (1, 2)]
        for f in held:
            fcntl.flock(f, fcntl.LOCK_EX)
        p = subprocess.run(
            [*HARNESS, "test", "--list"],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
            env=os.environ | {"XDG_RUNTIME_DIR": str(runtime)},
        )
        check(
            p.returncode == 0 and "wait" not in p.stderr,
            f"--list takes no slot: exit {p.returncode}, {p.stderr!r}",
        )
        for f in held:
            f.close()

    # The command line: a usage error exits 2 before any part runs.
    for argv, text in (
        (["no-such-part"], "no-such-part"),
        (["--jobs", "0", "docs"], "--jobs"),
        (["--jobs", "-1", "docs"], "--jobs"),
        (["--changed", "HEAD", "docs"], "exclude"),
        (["--log", str(REPO / "no-such-dir" / "x.log"), "docs"], "no-such-dir"),
        (["--part", "no-such-part"], "no-such-part"),
        (["--part", "doctor"], "doctor"),
        (["--part", "doctor:no-such-group"], "doctor:no-such-group"),
        (["--part", "cli"], "cli"),
        (["--part", "probe:drift"], "probe:drift"),
        (["--changed", "", "--list"], "BASE is empty"),
    ):
        p = subprocess.run([*HARNESS, "test", *argv], capture_output=True, text=True, check=False, timeout=60)
        check(
            p.returncode == 2 and text in p.stderr and "Traceback" not in p.stderr and "ok " not in p.stdout,
            f"harness test {' '.join(argv)}: exit {p.returncode}, {p.stderr.strip()[-200:]!r}",
        )
    p = subprocess.run(
        [*HARNESS, "test", "--list", "profile"], capture_output=True, text=True, check=False, timeout=60
    )
    check(
        p.returncode == 0 and p.stdout.split() == ["docs", "profile", "sweep"],
        f"harness test --list profile prints docs, profile, sweep and runs nothing: exit {p.returncode}, "
        f"{p.stdout!r}",
    )

    def record(label: str, *, ok: bool) -> None:
        check(ok, label)

    lazy_cli_cases(record)
    external_test_cases(record, names)
    return total, wrong


class _Case(Protocol):
    def __call__(self, label: str, *, ok: bool) -> None: ...


def _run_lazy_probe(argv: list[str]) -> subprocess.CompletedProcess[str]:
    """Run `cli.main(argv)` in a fresh Python process and verify forbidden modules stay unloaded."""
    code = (
        "import contextlib, io, sys; "
        "from harness import cli; "
        "buf = io.StringIO(); "
        "ctx = contextlib.redirect_stdout(buf); "
        "ctx.__enter__(); "
        "rc = cli.main(sys.argv[1:]); "
        "ctx.__exit__(None, None, None); "
        "loaded = set(sys.modules); "
        "forbidden = {'harness.setup', 'harness.sandbox', 'harness.doctor', 'harness.repos'} "
        "| {m for m in loaded if m.startswith('harness_adapter_')}; "
        "bad = sorted(loaded & forbidden); "
        "assert rc == 0, f'exit {rc}'; "
        "assert buf.getvalue().strip(), 'empty stdout'; "
        "assert not bad, f'loaded forbidden: {bad}'; "
        "print(buf.getvalue().splitlines()[-1])"
    )
    env = dict(os.environ) | {"PYTHONPATH": str(REPO / "lib")}
    return subprocess.run(
        [sys.executable, "-c", code, *argv],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def lazy_cli_cases(check: _Case) -> None:
    """Lazy subcommand dispatch in `harness.cli`: unrelated modules and adapters stay unloaded,
    `SUBCOMMANDS` matches `modules()`, `peek_subcommand` handles global flags, and `--help` works."""
    cli = importlib.import_module("harness.cli")
    for label, argv in (
        ("get home with --profile", ["--profile", "examples/profile.toml", "get", "home"]),
        (
            "get home with --profile= and --models=",
            ["--profile=examples/profile.toml", "--models=examples/models.toml", "get", "home"],
        ),
        ("test --part jsonio", ["test", "--part", "jsonio"]),
    ):
        p = _run_lazy_probe(argv)
        check(
            f"lazy cli ({label}): exit {p.returncode}, out={p.stdout.strip()!r}, err={p.stderr.strip()!r}",
            ok=p.returncode == 0 and bool(p.stdout.strip()),
        )

    ap = argparse.ArgumentParser(prog="harness")
    sub = ap.add_subparsers(dest="subcommand")
    for mod in cast("Sequence[types.ModuleType]", cli.modules()):
        if mod is not sys.modules[__name__] and hasattr(mod, "register"):
            cast("Callable[[object], None]", mod.register)(sub)
    register(sub, cli.modules)
    registered = set(sub.choices)
    table_keys = set(cast("dict[str, tuple[str, str]]", cli.SUBCOMMANDS))
    check(
        f"cli.SUBCOMMANDS ({len(table_keys)}) matches registered subcommands ({len(registered)}): "
        f"missing={sorted(registered - table_keys)}, extra={sorted(table_keys - registered)}",
        ok=table_keys == registered,
    )

    peek = cast("Callable[[Sequence[str]], str | None]", cli.peek_subcommand)
    for argv_in, want in (
        (["get", "home"], "get"),
        (["--profile", "p.toml", "get", "home"], "get"),
        (["--profile=p.toml", "--models=m.toml", "get", "home"], "get"),
        (["--help"], None),
        (["-h"], None),
        ([], None),
        (["--profile", "-h", "get"], None),
        (["--profile"], None),
        (["--unknown", "get"], None),
    ):
        got = peek(argv_in)
        check(f"cli.peek_subcommand({argv_in!r}) -> {got!r}, want {want!r}", ok=got == want)

    p_help = subprocess.run([*HARNESS, "--help"], capture_output=True, text=True, check=False, timeout=60)
    check(
        f"harness --help lists all {len(registered)} subcommands: exit {p_help.returncode}",
        ok=p_help.returncode == 0 and all(cmd in p_help.stdout for cmd in registered),
    )

    p_adapter = subprocess.run(
        [*HARNESS, "permissions", "--help"], capture_output=True, text=True, check=False, timeout=60
    )
    check(
        f"lazy adapter subcommand permissions --help exits 0: {p_adapter.returncode}",
        ok=p_adapter.returncode == 0 and "permissions" in p_adapter.stdout,
    )

    mods_list = cast("Sequence[types.ModuleType]", cli.modules())
    check(
        f"cli.modules() returns 35 modules with install then claude adapter: {len(mods_list)}",
        ok=len(mods_list) == 35
        and mods_list[0].__name__ == "harness.install"
        and mods_list[1].__name__ == "harness_adapter_claude",
    )

    called: list[str] = []

    def fake_run(_: argparse.Namespace) -> int:
        called.append("fake")
        return 0

    def fake_register(sub_p: _Subparsers) -> None:
        sub_p.add_parser("get").set_defaults(run=fake_run)

    fake_mod = types.SimpleNamespace(register=fake_register)
    with mock.patch.object(cli, "modules", lambda: [fake_mod]):
        rc_patched = cast("Callable[[Sequence[str]], int]", cli.main)(["get"])
    check(
        f"patched cli.modules intercepts even known subcommand 'get': rc={rc_patched}, called={called}",
        ok=rc_patched == 0 and called == ["fake"],
    )

    called_list: list[str] = []

    def fake_list_run(_: argparse.Namespace) -> int:
        called_list.append("list-patch")
        return 0

    def fake_list_register(sub_p: _Subparsers) -> None:
        sub_p.add_parser("get").set_defaults(run=fake_list_run)

    fake_list_mod = types.SimpleNamespace(register=fake_list_register)
    with mock.patch.object(cli, "MODULES", [fake_list_mod]):
        rc_list = cast("Callable[[Sequence[str]], int]", cli.main)(["get"])
    check(
        f"patched cli.MODULES alone intercepts known subcommand 'get': rc={rc_list}, called={called_list}",
        ok=rc_list == 0 and called_list == ["list-patch"],
    )

    fake_part_mod = types.SimpleNamespace(__name__="harness.fake", selftest=lambda: (2, 0))
    part_out, part_err = io.StringIO(), io.StringIO()
    with (
        mock.patch.object(cli, "modules", lambda: [fake_part_mod]),
        contextlib.redirect_stdout(part_out),
        contextlib.redirect_stderr(part_err),
    ):
        rc_fake_part = cast("Callable[[Sequence[str]], int]", cli.main)(["test", "--part", "fake"])
    check(
        f"patched cli.modules runs fixture part through cli.main(['test', '--part', 'fake']): "
        f"rc={rc_fake_part}, out={part_out.getvalue().strip()!r}, err={part_err.getvalue().strip()!r}",
        ok=rc_fake_part == 0 and "2 cases, 0 wrong" in part_out.getvalue(),
    )
    _cold_and_adapter_cases(check)


def _cold_and_adapter_cases(check: _Case) -> None:
    """Cold imports over `cli.MODULE_NAMES` and single-adapter lazy loading via `frontends.adapter`."""
    cli = importlib.import_module("harness.cli")
    # Cold-import every module in cli.MODULE_NAMES in a fresh process to catch circular imports.
    env = dict(os.environ) | {"PYTHONPATH": str(REPO / "lib")}
    cold_failures: list[str] = []
    for mod_name in cast("Sequence[str]", cli.MODULE_NAMES):
        p_cold = subprocess.run(
            [sys.executable, "-c", f"import harness.{mod_name}"],
            cwd=REPO,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        if p_cold.returncode != 0:
            err_last = (p_cold.stderr.strip().splitlines() or [f"exit {p_cold.returncode}"])[-1]
            cold_failures.append(f"{mod_name}: {err_last}")
    check(
        f"every module in cli.MODULE_NAMES ({len(cast('Sequence[str]', cli.MODULE_NAMES))}) cold-imports: "
        f"failures={cold_failures}",
        ok=not cold_failures,
    )

    # Single-adapter lazy loading for adapter subcommands, `--part <adapter>`, and invalid frontend names.
    p_perm = subprocess.run(
        [
            sys.executable,
            "-c",
            "import contextlib, io, sys; from harness import cli; buf = io.StringIO()\n"
            "code = None\n"
            "try:\n"
            "    with contextlib.redirect_stdout(buf): cli.main(['permissions', '--help'])\n"
            "except SystemExit as e:\n"
            "    code = e.code\n"
            "loaded = sorted(m for m in sys.modules if m.startswith('harness_adapter_'))\n"
            "assert code == 0, f'exit {code}'\n"
            "assert loaded == ['harness_adapter_opencode'], f'loaded {loaded}'\n"
            "print(','.join(loaded))",
        ],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    check(
        f"cli.main(['permissions', '--help']) loads only opencode adapter: "
        f"rc={p_perm.returncode}, out={p_perm.stdout.strip()!r}, err={p_perm.stderr.strip()!r}",
        ok=p_perm.returncode == 0 and p_perm.stdout.strip() == "harness_adapter_opencode",
    )

    p_part_opencode = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from harness import cli, testrun\n"
            "fn = testrun._part_selftest('opencode', cli.modules)\n"
            "loaded = sorted(m for m in sys.modules if m.startswith('harness_adapter_'))\n"
            "assert callable(fn)\n"
            "assert loaded == ['harness_adapter_opencode'], f'loaded {loaded}'\n"
            "print(','.join(loaded))",
        ],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    check(
        f"_part_selftest('opencode', cli.modules) loads only opencode adapter: "
        f"rc={p_part_opencode.returncode}, out={p_part_opencode.stdout.strip()!r}, "
        f"err={p_part_opencode.stderr.strip()!r}",
        ok=p_part_opencode.returncode == 0 and p_part_opencode.stdout.strip() == "harness_adapter_opencode",
    )

    p_bad_frontend = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from harness import frontends\n"
            "try:\n"
            "    frontends.adapter('no-such-frontend')\n"
            "except ValueError:\n"
            "    loaded = sorted(m for m in sys.modules if m.startswith('harness_adapter_'))\n"
            "    assert not loaded, f'loaded {loaded}'\n"
            "    print('ValueError')\n"
            "else:\n"
            "    raise AssertionError('did not raise ValueError')",
        ],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    check(
        f"frontends.adapter('no-such-frontend') raises ValueError without loading adapters: "
        f"rc={p_bad_frontend.returncode}, out={p_bad_frontend.stdout.strip()!r}, "
        f"err={p_bad_frontend.stderr.strip()!r}",
        ok=p_bad_frontend.returncode == 0 and p_bad_frontend.stdout.strip() == "ValueError",
    )

    frontends_mod = importlib.import_module("harness.frontends")
    for desc, stub in (
        ("missing selftest", types.SimpleNamespace(__name__="harness_adapter_opencode")),
        ("non-callable selftest", types.SimpleNamespace(__name__="harness_adapter_opencode", selftest=123)),
    ):

        def fake_adapter(_name: str, s: object = stub) -> object:
            return s

        try:
            with mock.patch.object(frontends_mod, "adapter", fake_adapter):
                _single_module_selftest("opencode")
            adapter_err = ""
        except HarnessError as e:
            adapter_err = str(e)
        check(
            f"_single_module_selftest refuses an adapter with {desc}: {adapter_err!r}",
            ok="no part opencode runs through --part" in adapter_err,
        )


def _scratch_external_cases(check: _Case) -> None:
    """External `tests/` discovery on a scratch tree: harness, adapters, guard, ignores, and errors."""
    with tempfile.TemporaryDirectory(prefix="harness-exttests-") as tmp:
        root = pathlib.Path(tmp)
        for rel, body in (
            ("tests/harness/alpha.py", "def selftest():\n    return 3, 0\n"),
            ("tests/harness/_helper.py", "def selftest():\n    return 1, 0\n"),
            ("tests/adapters/beta.py", "def selftest():\n    return 4, 0\n"),
            ("tests/guard/test_gamma.py", "def selftest():\n    return 5, 0\n"),
            ("tests/guard/test_.py", "def selftest():\n    return 1, 0\n"),
            ("tests/guard/helper.py", "def selftest():\n    return 1, 0\n"),
            ("tests/harness/noself.py", "X = 1\n"),
            ("tests/harness/guard_foo.py", "def selftest():\n    return 6, 0\n"),
            ("tests/guard/test_foo.py", "def selftest():\n    return 7, 0\n"),
            ("tests/harness/boom.py", "raise RuntimeError('boom')\n"),
            (
                "tests/harness/doctor.py",
                "GROUPS = {'sample': lambda check, root: None}\ndef selftest(groups):\n    return 8, 0\n",
            ),
        ):
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        found = external_tests(root)
        check(
            f"external_tests discovers harness, adapters, guard/test_* and skips helpers/test_.py: "
            f"{sorted(found)}",
            ok=set(found)
            == {"alpha", "beta", "boom", "doctor", "guard:foo", "guard:gamma", "guard_foo", "noself"},
        )
        scratch_parts = parts([], root=root)
        check(
            f"parts() includes external tests and excludes doctor on scratch root: {sorted(found)}",
            ok={"alpha", "beta", "guard:gamma"} <= set(scratch_parts) and "doctor" not in scratch_parts,
        )
        check(
            "selftest_of loads and runs external harness, adapter, and guard tests",
            ok=selftest_of("alpha", [], root=root)() == (3, 0)
            and selftest_of("beta", [], root=root)() == (4, 0)
            and selftest_of("guard:gamma", [], root=root)() == (5, 0),
        )
        try:
            selftest_of("noself", [], root=root)
            raised = ""
        except HarnessError as e:
            raised = str(e)
        check(
            f"external test without selftest raises HarnessError: {raised!r}",
            ok="defines no callable selftest" in raised,
        )
        _scratch_external_edge_cases(check, root)


def _scratch_external_edge_cases(check: _Case, root: pathlib.Path) -> None:
    """Collision, cleanup, doctor exclusion, and inline/external overlap cases on a scratch tree."""
    cli = importlib.import_module("harness.cli")
    # No sys.modules collision between tests/harness/guard_foo.py and tests/guard/test_foo.py.
    fn_h = selftest_of("guard_foo", [], root=root)
    fn_g = selftest_of("guard:foo", [], root=root)
    mod_h_file = getattr(sys.modules.get(fn_h.__module__), "__file__", "") or ""
    mod_g_file = getattr(sys.modules.get(fn_g.__module__), "__file__", "") or ""
    check(
        f"guard_foo and guard:foo keep distinct sys.modules entries: "
        f"{fn_h.__module__} ({mod_h_file}), {fn_g.__module__} ({mod_g_file})",
        ok=fn_h() == (6, 0)
        and fn_g() == (7, 0)
        and fn_h.__module__ != fn_g.__module__
        and mod_h_file.endswith("guard_foo.py")
        and mod_g_file.endswith("test_foo.py"),
    )

    # A failing external test import cleans its module entry out of sys.modules.
    before_boom = {k for k in sys.modules if "boom" in k}
    try:
        selftest_of("boom", [], root=root)
        boom_msg = ""
    except RuntimeError as e:
        boom_msg = str(e)
    after_boom = {k for k in sys.modules if "boom" in k}
    check(
        f"failed external test load removes module from sys.modules: "
        f"msg={boom_msg!r}, leftover={after_boom - before_boom}",
        ok=boom_msg == "boom" and after_boom == before_boom,
    )

    # tests/harness/doctor.py is excluded from selftest_of and _part_selftest as well as parts.
    try:
        selftest_of("doctor", [], root=root)
        doc_selftest_ok = False
    except KeyError:
        doc_selftest_ok = True
    try:
        _part_selftest("doctor", cli.modules, root=root)
        doc_part_err = ""
    except HarnessError as e:
        doc_part_err = str(e)
    check(
        f"tests/harness/doctor.py is excluded from selftest_of and _part_selftest: "
        f"selftest_of_keyerror={doc_selftest_ok}, part_err={doc_part_err!r}",
        ok=doc_selftest_ok and "no part doctor runs through --part" in doc_part_err,
    )
    _scratch_overlap_cases(check, root)


def _scratch_overlap_cases(check: _Case, root: pathlib.Path) -> None:
    """Inline/external overlap and duplicate external part name cases on a scratch tree."""
    cli = importlib.import_module("harness.cli")
    # Overlapping inline and external selftest raises HarnessError in parts, selftest_of,
    # and _part_selftest.
    fake_alpha = types.SimpleNamespace(__name__="harness.alpha", selftest=lambda: (1, 0))
    overlap_errs: list[str] = []
    for fn_call in (
        lambda: parts([fake_alpha], root=root),
        lambda: selftest_of("alpha", [fake_alpha], root=root),
    ):
        try:
            fn_call()
            overlap_errs.append("")
        except HarnessError as e:
            overlap_errs.append(str(e))
    overlap_root = root / "overlap"
    (overlap_root / "tests" / "harness").mkdir(parents=True)
    (overlap_root / "tests" / "harness" / "units.py").write_text(
        "def selftest():\n    return 1, 0\n", encoding="utf-8"
    )
    (overlap_root / "tests" / "adapters").mkdir(parents=True)
    (overlap_root / "tests" / "adapters" / "opencode.py").write_text(
        "def selftest():\n    return 1, 0\n", encoding="utf-8"
    )
    for part in ("units", "opencode"):
        try:
            _part_selftest(part, cli.modules, root=overlap_root)
            overlap_errs.append("")
        except HarnessError as e:
            overlap_errs.append(str(e))
    check(
        f"inline/external overlap raises HarnessError in parts, selftest_of, _part_selftest: {overlap_errs}",
        ok=len(overlap_errs) == 4 and all("both inline and external" in msg for msg in overlap_errs),
    )

    # Duplicate external part names across directories raise HarnessError.
    dup_root = root / "dup"
    for rel in ("tests/harness/dup.py", "tests/adapters/dup.py"):
        p = dup_root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("def selftest():\n    return 1, 0\n", encoding="utf-8")
    try:
        external_tests(dup_root)
        dup_err = ""
    except HarnessError as e:
        dup_err = str(e)
    check(
        f"duplicate external test part across directories raises HarnessError: {dup_err!r}",
        ok="duplicate external test part" in dup_err and "dup" in dup_err,
    )
    _scratch_sweep_collision_cases(check, root)
    _scratch_doctor_external_cases(check, root)
    _scratch_adapter_location_cases(check, root)


def _scratch_doctor_external_cases(check: _Case, root: pathlib.Path) -> None:
    """External `tests/harness/doctor.py` discovery, caching, validation, and inline overlap."""
    cli = importlib.import_module("harness.cli")
    doctor_mod = importlib.import_module("harness.doctor")
    check(
        "lib/harness/doctor.py defines neither selftest nor GROUPS",
        ok=not hasattr(doctor_mod, "selftest") and not hasattr(doctor_mod, "GROUPS"),
    )

    first = load_doctor_tests(REPO)
    second = load_doctor_tests(REPO)
    first_file = getattr(first, "__file__", "") or ""
    check(
        f"load_doctor_tests caches tests/harness/doctor.py in sys.modules: {first_file!r}",
        ok=first is second
        and sys.modules.get("harness_test_harness_doctor") is first
        and first_file.endswith("tests/harness/doctor.py"),
    )

    try:
        selftest_of("doctor:no-such-group", [], root=root)
        unknown_group_ok = False
    except KeyError:
        unknown_group_ok = True
    check(
        "doctor:sample resolves and runs from scratch tests/harness/doctor.py and unknown group "
        "raises KeyError",
        ok="doctor:sample" in parts([], root=root)
        and selftest_of("doctor:sample", [], root=root)() == (8, 0)
        and _part_selftest("doctor:sample", cli.modules, root=root)() == (8, 0)
        and unknown_group_ok,
    )

    for label, body, needle in (
        ("missing GROUPS", "def selftest(groups):\n    return 1, 0\n", "GROUPS"),
        ("empty GROUPS", "GROUPS = {}\ndef selftest(groups):\n    return 1, 0\n", "GROUPS"),
        (
            "non-mapping GROUPS",
            "GROUPS = [('a', lambda check, root: None)]\ndef selftest(groups):\n    return 1, 0\n",
            "GROUPS",
        ),
        (
            "empty group key",
            "GROUPS = {'a': lambda check, root: None, '': lambda check, root: None}\n"
            "def selftest(groups):\n    return 1, 0\n",
            "GROUPS",
        ),
        (
            "non-string group key",
            "GROUPS = {'a': lambda check, root: None, 1: lambda check, root: None}\n"
            "def selftest(groups):\n    return 1, 0\n",
            "GROUPS",
        ),
        (
            "non-callable group",
            "GROUPS = {'a': lambda check, root: None, 'b': 'not-callable'}\n"
            "def selftest(groups):\n    return 1, 0\n",
            "GROUPS",
        ),
        ("missing selftest", "GROUPS = {'a': lambda check, root: None}\n", "selftest"),
    ):
        bad_root = root / f"doctor-{label.replace(' ', '-')}"
        (bad_root / "tests" / "harness").mkdir(parents=True)
        (bad_root / "tests" / "harness" / "doctor.py").write_text(body, encoding="utf-8")
        before_mod = sys.modules.get("harness_test_harness_doctor")
        errs: list[str] = []
        for fn_call in (
            lambda r=bad_root: parts([], root=r),
            lambda r=bad_root: selftest_of("doctor:a", [], root=r),
            lambda r=bad_root: _part_selftest("doctor:a", cli.modules, root=r),
        ):
            try:
                fn_call()
                errs.append("")
            except HarnessError as e:
                errs.append(str(e))
        check(
            f"tests/harness/doctor.py with {label} raises HarnessError without polluting sys.modules: {errs}",
            ok=len(errs) == 3
            and all(needle in msg for msg in errs)
            and sys.modules.get("harness_test_harness_doctor") is before_mod,
        )

    def dummy_selftest(_groups: Sequence[str]) -> tuple[int, int]:
        return 0, 0

    def dummy_group(_c: object, _r: pathlib.Path) -> None:
        return None

    overlap_attrs: tuple[tuple[str, object], ...] = (
        ("selftest", dummy_selftest),
        ("GROUPS", {"minimum": dummy_group}),
    )
    for attr, value in overlap_attrs:
        overlap_errs: list[str] = []
        with mock.patch.object(doctor_mod, attr, value, create=True):
            for fn_call in (
                lambda: parts([], root=REPO),
                lambda: selftest_of("doctor:minimum", [], root=REPO),
                lambda: _part_selftest("doctor:minimum", cli.modules, root=REPO),
            ):
                try:
                    fn_call()
                    overlap_errs.append("")
                except HarnessError as e:
                    overlap_errs.append(str(e))
        check(
            f"inline harness.doctor.{attr} alongside tests/harness/doctor.py raises HarnessError: "
            f"{overlap_errs}",
            ok=len(overlap_errs) == 3 and all("both inline and external" in msg for msg in overlap_errs),
        )
    # Restore cached REPO module for any subsequent checks.
    load_doctor_tests(REPO)


def _scratch_sweep_collision_cases(check: _Case, root: pathlib.Path) -> None:
    """Built-in `sweep` rejects colliding external suites in `parts`, `selftest_of`, and `_part_selftest`."""
    cli = importlib.import_module("harness.cli")
    sweep_root = root / "sweep-overlap"
    (sweep_root / "tests" / "harness").mkdir(parents=True)
    (sweep_root / "tests" / "harness" / "sweep.py").write_text(
        "def selftest():\n    return 1, 0\n", encoding="utf-8"
    )
    sweep_errs: list[str] = []
    for fn_call in (
        lambda: parts([], root=sweep_root),
        lambda: selftest_of("sweep", [], root=sweep_root),
        lambda: _part_selftest("sweep", cli.modules, root=sweep_root),
        lambda: _part_selftest("sweep", [], root=sweep_root),
    ):
        try:
            fn_call()
            sweep_errs.append("")
        except HarnessError as e:
            sweep_errs.append(str(e))
    check(
        f"external tests/harness/sweep.py rejected in parts, selftest_of, _part_selftest: {sweep_errs}",
        ok=len(sweep_errs) == 4
        and all("both inline and external" in msg and "sweep" in msg for msg in sweep_errs),
    )

    clean_root = root / "sweep-clean"
    clean_root.mkdir()
    check(
        "built-in sweep resolves normally when no external sweep.py exists",
        ok="sweep" in parts([], root=clean_root)
        and callable(selftest_of("sweep", [], root=clean_root))
        and callable(_part_selftest("sweep", cli.modules, root=clean_root)),
    )


def _scratch_adapter_location_cases(check: _Case, root: pathlib.Path) -> None:
    """`frontends.adapter` permits an external adapter suite in `tests/adapters/<name>.py` and
    enforces exactly one `selftest` location (inline or external, never neither and never both)."""
    cli = importlib.import_module("harness.cli")
    frontends_mod = importlib.import_module("harness.frontends")
    opencode_src = (REPO / "adapters" / "opencode" / "adapter.py").read_text(encoding="utf-8")

    # 1. External-only adapter (no inline selftest, tests/adapters/opencode.py present) loads and runs.
    ext_repo = root / "adapter-ext-only"
    (ext_repo / "adapters" / "opencode").mkdir(parents=True)
    (ext_repo / "adapters" / "opencode" / "adapter.py").write_text(
        opencode_src + "\ndel selftest\n", encoding="utf-8"
    )
    (ext_repo / "tests" / "adapters").mkdir(parents=True)
    (ext_repo / "tests" / "adapters" / "opencode.py").write_text(
        "def selftest():\n    return 13, 0\n", encoding="utf-8"
    )
    with mock.patch.dict(sys.modules), mock.patch.object(frontends_mod, "REPO", ext_repo):
        sys.modules.pop("harness_adapter_opencode", None)
        mod = cast("Callable[[str], types.ModuleType]", frontends_mod.adapter)("opencode")
        ext_parts = parts([mod], root=ext_repo)
        res_selftest = selftest_of("opencode", [mod], root=ext_repo)()
        res_part = _part_selftest("opencode", cli.modules, root=ext_repo)()
    check(
        f"adapter with external tests/adapters/opencode.py only loads and runs: "
        f"has_inline={hasattr(mod, 'selftest')}, res={(res_selftest, res_part)}",
        ok=not hasattr(mod, "selftest")
        and "opencode" in ext_parts
        and res_selftest == (13, 0)
        and res_part == (13, 0),
    )

    # 2. Adapter lacking both inline selftest and external file fails and does not stay in sys.modules.
    none_repo = root / "adapter-no-selftest"
    (none_repo / "adapters" / "opencode").mkdir(parents=True)
    (none_repo / "adapters" / "opencode" / "adapter.py").write_text(
        opencode_src + "\ndel selftest\n", encoding="utf-8"
    )
    none_results: list[tuple[str, bool]] = []
    with mock.patch.dict(sys.modules), mock.patch.object(frontends_mod, "REPO", none_repo):
        sys.modules.pop("harness_adapter_opencode", None)
        for _ in range(2):
            try:
                cast("Callable[[str], types.ModuleType]", frontends_mod.adapter)("opencode")
                msg = ""
            except HarnessError as e:
                msg = str(e)
            none_results.append((msg, "harness_adapter_opencode" in sys.modules))
    check(
        f"adapter without inline or external selftest fails twice cleanly: {none_results}",
        ok=all("defines no selftest" in msg and not held for msg, held in none_results),
    )
    _scratch_adapter_edge_cases(check, root, opencode_src)


def _scratch_adapter_edge_cases(check: _Case, root: pathlib.Path, opencode_src: str) -> None:
    """Directory-not-file and inline+external collision checks for `frontends.adapter`."""
    frontends_mod = importlib.import_module("harness.frontends")
    # 3. Directory named tests/adapters/opencode.py does not satisfy the external suite check.
    dir_repo = root / "adapter-dir-ext"
    (dir_repo / "adapters" / "opencode").mkdir(parents=True)
    (dir_repo / "adapters" / "opencode" / "adapter.py").write_text(
        opencode_src + "\ndel selftest\n", encoding="utf-8"
    )
    (dir_repo / "tests" / "adapters" / "opencode.py").mkdir(parents=True)
    with mock.patch.dict(sys.modules), mock.patch.object(frontends_mod, "REPO", dir_repo):
        sys.modules.pop("harness_adapter_opencode", None)
        try:
            cast("Callable[[str], types.ModuleType]", frontends_mod.adapter)("opencode")
            dir_msg = ""
        except HarnessError as e:
            dir_msg = str(e)
    check(
        f"directory at tests/adapters/opencode.py does not count as external selftest: {dir_msg!r}",
        ok="defines no selftest" in dir_msg,
    )

    # 4. Adapter with both inline selftest and tests/adapters/opencode.py fails and cleans sys.modules.
    both_repo = root / "adapter-both"
    (both_repo / "adapters" / "opencode").mkdir(parents=True)
    (both_repo / "adapters" / "opencode" / "adapter.py").write_text(opencode_src, encoding="utf-8")
    (both_repo / "tests" / "adapters").mkdir(parents=True)
    (both_repo / "tests" / "adapters" / "opencode.py").write_text(
        "def selftest():\n    return 1, 0\n", encoding="utf-8"
    )
    both_results: list[tuple[str, bool]] = []
    with mock.patch.dict(sys.modules), mock.patch.object(frontends_mod, "REPO", both_repo):
        sys.modules.pop("harness_adapter_opencode", None)
        for _ in range(2):
            try:
                cast("Callable[[str], types.ModuleType]", frontends_mod.adapter)("opencode")
                msg = ""
            except HarnessError as e:
                msg = str(e)
            both_results.append((msg, "harness_adapter_opencode" in sys.modules))
    check(
        f"adapter with both inline and external selftest fails twice cleanly: {both_results}",
        ok=all("inline selftest alongside" in msg and not held for msg, held in both_results),
    )


def external_test_cases(check: _Case, names: Sequence[str]) -> None:
    """External `tests/` discovery and `OWNERS` rules for `jsonio` and `guard:jsonio`."""
    cli = importlib.import_module("harness.cli")
    mods = cast("Sequence[object]", cli.modules())
    check(
        f"parts includes jsonio and guard:jsonio: {sorted({'jsonio', 'guard:jsonio'} & set(names))}",
        ok={"jsonio", "guard:jsonio"} <= set(names),
    )
    for part, rel in (("jsonio", "tests/harness/jsonio.py"), ("guard:jsonio", "tests/guard/test_jsonio.py")):
        fn = selftest_of(part, mods)
        src = inspect.getsourcefile(fn) or ""
        with contextlib.redirect_stdout(io.StringIO()):
            n, w = fn()
        check(
            f"{part} resolves to {rel} ({src}) and passes: {(n, w)}",
            ok=src.endswith(rel) and n > 0 and w == 0,
        )

    guard_jsonio_want = sorted(
        ["antigravity", "guard:jsonio", "jsonio", "omp", "opencode", *(f"probe:{g}" for g in PROBE_GROUPS)]
    )
    for path, want in (
        ("tests/harness/jsonio.py", ["jsonio"]),
        ("tests/adapters/claude.py", ["claude"]),
        ("tests/guard/test_jsonio.py", ["guard:jsonio"]),
        ("hooks/guard/jsonio.py", guard_jsonio_want),
        ("lib/harness/jsonio.py", ["guard:jsonio", "jsonio"]),
    ):
        got = owners(path, names)
        check(f"owners({path!r}) == {want}: {got}", ok=got == want)

    try:
        cmd_test(argparse.Namespace(part="probe:drift"), [])
        probe_err = ""
    except HarnessError as e:
        probe_err = str(e)
    check(
        f"cmd_test with a sequence refuses --part probe:drift with HarnessError: {probe_err!r}",
        ok="probe:drift" in probe_err,
    )

    _scratch_external_cases(check)
