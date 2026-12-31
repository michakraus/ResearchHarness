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
import os
import pathlib
import re
import signal
import subprocess
import sys
import threading
import time
import types
from collections.abc import Callable, Mapping, Sequence
from typing import Protocol, TextIO, cast

from . import REPO, HarnessError

HARNESS = [sys.executable, str(REPO / "bin" / "harness")]
PROBE = REPO / "hooks" / "probe.py"
# The groups of hooks/probe.py, its GROUPS; a case of `tests/harness/testrun.py` checks that the two agree.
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
        [
            "antigravity",
            "omp",
            "opencode",
            "policy",
            "sandbox",
            "probe:antigravity",
            "probe:omp",
            "probe:opencode",
        ],
    ),
    (r"launchagents/.+", ["autocommit", "units"]),
    (r"lib/harness/doctor\.py", ["doctor:*", "setup"]),
    (r"lib/harness/jsonio\.py", ["jsonio", "guard:jsonio"]),
    (
        r"lib/harness/policy\.py",
        ["policy", "antigravity", "claude", "opencode", "omp", "sandbox", "network", "jobsandbox"],
    ),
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


def changed(base: str, names: Sequence[str], root: pathlib.Path = REPO) -> tuple[list[str], list[str]]:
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


def leave(signum: int, _frame: object) -> None:
    """The handler of SIGTERM and SIGHUP while parts run: ignore a second one, and end the run with
    status 128 + `signum` through an exception, so that `run_parts` stops the parts first."""
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, signal.SIG_IGN)
    raise SystemExit(128 + signum)


def run_part(name: str, argv: Sequence[str], timeout: float = TIMEOUT) -> tuple[int, int, list[str]]:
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


def run_parts(
    table: Mapping[str, Sequence[str]],
    jobs: int,
    emit: Callable[[str, list[str], int, int], object],
    timeout: float = TIMEOUT,
) -> tuple[int, int]:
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


def slot_directory() -> pathlib.Path:
    """The directory of the slot files: $XDG_RUNTIME_DIR, else $TMPDIR, else /tmp."""
    base = os.environ.get("XDG_RUNTIME_DIR") or os.environ.get("TMPDIR") or "/tmp"
    return pathlib.Path(base) / "research-harness-test"


def take_slot(directory: pathlib.Path, say: Callable[[str], object], poll: float = 0.5) -> TextIO:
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


def jobs(requested: int | None, count: int, cpus: int | None) -> int:
    """The number of parts that run at once: `requested`, by default half of `cpus` (None when
    unknown) and at least 1, and never more than the `count` parts."""
    return min(requested or max(1, (cpus or 2) // 2), count)


def report(
    table: Mapping[str, Sequence[str]],
    at_once: int,
    log: TextIO | None,
    out: TextIO,
    timeout: float = TIMEOUT,
) -> int:
    """Run the parts of `table` with `run_parts`, `at_once` at a time, and write each part's lines, a line
    `part <name>: <n> cases, <w> wrong` and, last, the summary `<n> cases, <w> wrong`: all of it to
    `out` when `log` is None, else all of it to `log` and only the BAD lines and the summary to
    `out`. Returns the number of wrong cases."""

    def emit(name: str, lines: list[str], n: int, w: int) -> None:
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
