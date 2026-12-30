"""The scratch HOMEs on which the `selftest` of each adapter runs `harness install` end to end, and
the helpers of its cases.
"""

import contextlib
import importlib.util
import io
import json
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import types
from collections.abc import Callable, Iterable, Mapping
from importlib.abc import Loader
from importlib.machinery import ModuleSpec
from typing import Protocol, cast
from unittest import mock

from . import REPO, HarnessError, fsutil, install
from . import profile as profile_module

# The frontmatter of a rule that the cases write: oh-my-pi's rendering needs a `description`.
RULE_HEAD = '---\npaths: ["**/*.x"]\ndescription: A rule of the scratch tree.\n---\n'


def scratch_profile(
    path: pathlib.Path, tree: str | pathlib.Path | None, raw: str | None = None
) -> pathlib.Path:
    """The dummy profile with `home` set to `profile_module.DUMMY_HOME`, so that a load in this
    process and one under the scratch HOME give the same values, `harness` set to this checkout,
    so that the `SessionStart` hook reads the sources that the stamp names, and `tree_agents` set
    to `tree`, or without the key for None; `raw` is the key's TOML value as written, in place of
    `tree`. examples/providers.toml goes beside it."""
    if raw is not None:
        line = f"tree_agents = {raw}"
    elif tree is None:
        line = ""
    else:
        # macOS can spell the temporary directory through /var, a symlink.
        line = f'tree_agents = "{pathlib.Path(tree).resolve()}"'
    text = f"home = {json.dumps(profile_module.DUMMY_HOME)}\n" + re.sub(
        r"(?m)^harness = .*$", lambda _: f'harness = "{REPO}"', profile_module.DUMMY.read_text()
    )
    path.write_text(re.sub(r"(?m)^tree_agents = .*$", line, text))
    (path.parent / "providers.toml").write_bytes((REPO / "examples" / "providers.toml").read_bytes())
    return path


def python_env(directory):
    """A Python environment at `directory` that `harness install` plans as synced without the `dev`
    group: bin/python, a link to this interpreter, and the stamp of this uv.lock; `directory`."""
    (directory / "bin").mkdir(parents=True)
    (directory / "bin" / "python").symlink_to(sys.executable)
    boot = install.boot()
    (directory / boot.STAMP).write_text(boot.stamp_text(False))
    return directory


def skill_names(directory):
    """The skills of `directory` as the install copies them: the first part of each path of
    `install.source_files` that lies in a subdirectory. `source_files` skips hidden names, so a
    hidden directory, such as the `.claude/` that Claude Code leaves in a checkout, is no skill,
    and a directory that holds no file is none either."""
    return sorted({rel.parts[0] for rel in install.source_files(directory) if len(rel.parts) > 1})


def rule_names(directory):
    """The rules of `directory` as the install reads them: the name of each `.md` file of
    `install.source_files` that lies in `directory` itself, so a hidden name is none."""
    return sorted(
        rel.name for rel in install.source_files(directory) if len(rel.parts) == 1 and rel.suffix == ".md"
    )


def source_name_cases(case, tmp):
    """`skill_names` and `rule_names` on a scratch directory that holds hidden, empty and nested
    entries beside the sources; `case(ok, label)` counts each case."""
    root = pathlib.Path(tmp) / "source-names"
    for rel in [
        "skills/a/SKILL.md",
        "skills/b/own/x.md",
        "skills/.claude/.cc-writes/x",
        "skills/.hidden/SKILL.md",
        "skills/__pycache__/m.pyc",
        "skills/README.md",
        "rules/a.md",
        "rules/.x.md",
        "rules/b.txt",
        "rules/sub/c.md",
        "rules/.claude/d.md",
    ]:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("x\n")
    (root / "skills" / "empty").mkdir()
    (root / "skills" / ".claude" / "empty").mkdir()
    skills, rules = skill_names(root / "skills"), rule_names(root / "rules")
    case(
        lambda: skills == ["a", "b"],
        f"the skill names are the subdirectories that hold a file, without a hidden one, __pycache__, an empty "
        f"directory or a file of skills/ itself: {skills}",
    )
    case(
        lambda: rules == ["a.md"],
        f"the rule names are the .md files of rules/ itself, without a hidden one, another suffix or a file of a "
        f"subdirectory: {rules}",
    )


class Scratch:
    """The scratch HOMEs below `tmp`, and the helpers of the cases on them; `check(ok, label)`
    counts each case."""

    def __init__(self, check, tmp):
        self.check, self.tmp, self.n = check, pathlib.Path(tmp).resolve(), 0

    def fresh(
        self, tree_files: Iterable[str] = (), *, key: bool = True, raw: str | None = None
    ) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
        """A scratch HOME, OpenCode and Julia directory, a synced Python environment, and tree
        instructions holding `tree_files`; `raw` is the value of `tree_agents` as written in the
        profile."""
        self.n += 1
        base = self.tmp / f"claude{self.n}"
        (base / "home" / ".claude" / "skills").mkdir(parents=True)
        (base / "opencode").mkdir()
        (base / "julia").mkdir()
        (base / "julia" / "Project.toml").write_bytes((REPO / "Project.toml").read_bytes())
        (base / "julia" / "Manifest.toml").touch()
        python_env(base / "python")
        tree = base / "Agents"
        tree.mkdir()
        for name in tree_files:
            (tree / name).parent.mkdir(parents=True, exist_ok=True)
            # A rule carries the `description` without which oh-my-pi's rendering refuses it.
            head = RULE_HEAD if re.fullmatch(r"rules/[^/]+\.md", name) else ""
            (tree / name).write_text(f"{head}{name}: written at {{home}}, which stays as it is\n")
        scratch_profile(base / "profile.toml", tree if key else None, raw)
        return base, base / "home" / ".claude", tree

    @staticmethod
    def env(base):
        """The environment of a process with HOME and the destinations in `base`."""
        return dict(
            os.environ,
            HOME=str(base / "home"),
            OPENCODE_CONFIG_DIR=str(base / "opencode"),
            RESEARCH_HARNESS_JULIA=str(base / "julia"),
            RESEARCH_HARNESS_PYTHON=str(base / "python"),
            PI_CODING_AGENT_DIR=str(base / "omp"),
        )

    @staticmethod
    def run(
        base: pathlib.Path,
        *argv: str,
        extra_env: Mapping[str, str | None] | None = None,
        models: str | pathlib.Path = REPO / "examples" / "models.toml",
    ) -> tuple[int | None, str]:
        """`harness install` in a process of its own, with HOME and the destinations in `base`, and
        `base` as the working directory, with the model tables `models`; `extra_env` sets variables
        of its environment, and removes each whose value is None. A run that takes more than 60 s is
        (None, "TIMEOUT")."""
        env = Scratch.env(base)
        for key, value in (extra_env or {}).items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
        try:
            p = subprocess.run(
                [
                    sys.executable,
                    str(REPO / "bin" / "harness"),
                    "--profile",
                    str(base / "profile.toml"),
                    "--models",
                    str(models),
                    "install",
                    *argv,
                ],
                capture_output=True,
                text=True,
                env=env,
                cwd=base,
                timeout=60,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return None, "TIMEOUT"
        return p.returncode, p.stdout + p.stderr

    @staticmethod
    def refused(code, text):
        """Exit 2 with a message, no traceback."""
        return code == 2 and "Traceback" not in text

    @staticmethod
    def tail(text):
        return (text.strip().splitlines() or ["no output"])[-1]

    def case(self, ok, label):
        try:
            ok = ok()
        except Exception as e:  # a case that crashes is BAD, and the next case still runs
            ok, label = False, f"{label}; raised {type(e).__name__}: {e}"
        self.check(ok, label)

    @staticmethod
    def mode(path):
        return stat.S_IMODE(path.stat().st_mode)

    @staticmethod
    def snapshot(base):
        """Every path below `base`, with its mode, and its bytes or the target of a link."""
        out = {}
        for path, dirs, files in os.walk(base):
            for name in dirs + files:
                p = pathlib.Path(path, name)
                st = p.lstat()
                out[str(p)] = (
                    stat.S_IMODE(st.st_mode),
                    os.readlink(p)
                    if p.is_symlink()
                    else p.read_bytes()
                    if stat.S_ISREG(st.st_mode)
                    else None,
                )
        return out


COUNT_LINE = re.compile(r"^\d+ change\(s\) (made|to make)\.$", re.M)
# The tools on the PATH of the precondition cases with no `julia`. Measured: the dry run and --apply
# of these cases start no tool from the PATH, and pass with an empty directory. git and sh are linked
# all the same, so that a later change of the install that starts one of them still finds it.
NO_JULIA_TOOLS = ["git", "sh"]


def precondition_cases(check, tmp):
    """`harness install` on a scratch HOME that lacks one thing, with the other preconditions of a
    scratch install: no ~/.claude/skills/, then no `julia` that starts while the Julia environment
    has a change pending, then a `julia` that starts and fails."""
    scratch = Scratch(check, tmp / "preconditions")
    case, run = scratch.case, scratch.run

    base, claude, _ = scratch.fresh()
    (claude / "skills").rmdir()
    code, text = run(base)
    found = [m.group(1) for m in COUNT_LINE.finditer(text)]
    case(
        lambda: (
            code == 1
            and found == ["to make"]
            and "Traceback" not in text
            and not (claude / "skills").exists()
        ),
        f"with no ~/.claude/skills/, the dry run exits 1 with the count line N change(s) to make.: "
        f"{code}, {found}, {scratch.tail(text)!r}",
    )

    # A PATH with no `julia`: one scratch directory of links to the tools of NO_JULIA_TOOLS, so that a
    # `julia` beside them, as in /usr/bin, takes no tool away; then one with a `julia` that cannot be
    # executed, or one that exits 1.
    tools = tmp / "preconditions" / "tools"
    tools.mkdir(parents=True)
    missing = [tool for tool in NO_JULIA_TOOLS if shutil.which(tool) is None]
    if missing:
        check(
            False,
            f"the precondition cases with no julia need {', '.join(missing)} on the PATH; they do not run",
        )
        return
    for tool in NO_JULIA_TOOLS:
        (tools / tool).symlink_to(shutil.which(tool))
    path = [str(tools)]
    stubs = tmp / "preconditions" / "bin"
    stubs.mkdir()
    base, _, _ = scratch.fresh()
    (base / "julia" / "Manifest.toml").unlink()
    code, text = run(base, extra_env={"PATH": os.pathsep.join(path)})
    case(
        lambda: (
            code == 1
            and "INSTANTIATE" in text
            and "Traceback" not in text
            and "julia cannot be started" not in text
        ),
        f"no julia on the PATH, a change pending in the Julia environment: the dry run exits 1 and prints "
        f"INSTANTIATE: {code}, {scratch.tail(text)!r}",
    )
    for directories, stub, label in [
        (path, None, "no julia on the PATH"),
        ([str(stubs), *path], 0o644, "a julia on the PATH that is not executable"),
    ]:
        base, _, _ = scratch.fresh()
        (base / "julia" / "Manifest.toml").unlink()
        if stub is not None:
            (stubs / "julia").write_text("#!/bin/sh\nexit 0\n")
            cast("pathlib.Path", stubs / "julia").chmod(stub)  # not private: a stub's executable bit, or none
        code, text = run(base, "--apply", extra_env={"PATH": os.pathsep.join(directories)})
        last = scratch.tail(text)
        case(
            lambda: (
                scratch.refused(code, text)
                and shutil.which("julia", path=os.pathsep.join(directories)) is None
                and text.count("julia cannot be started") == 1
                and all(w in last for w in ["julia", "not found on the PATH", "juliaup"])
            ),
            f"{label}, a change pending in the Julia environment: --apply exits 2 with one line that names julia, "
            f"the PATH and juliaup: {code}, {last!r}",
        )

    base, _, _ = scratch.fresh()
    (base / "julia" / "Manifest.toml").unlink()
    (stubs / "julia").write_text("#!/bin/sh\nexit 1\n")
    (stubs / "julia").chmod(0o755)
    code, text = run(base, "--apply", extra_env={"PATH": os.pathsep.join([str(stubs), *path])})
    last = scratch.tail(text)
    case(
        lambda: scratch.refused(code, text) and f"Pkg.instantiate failed in {base / 'julia'}" in last,
        f"a julia that starts and exits 1: --apply exits 2 with Pkg.instantiate failed: {code}, {last!r}",
    )


def target_cases(check, tmp):
    """The targets that `harness install` cannot write, each on a fresh scratch HOME: a symlink and a
    directory at the OpenCode AGENTS.md and at ~/.claude/CLAUDE.md, a settings.json of mode 0444
    with a change, and a directory of mode 0555 where a new target goes. The dry run and --apply
    each exit 2 with one line that names the target once and what it is, and no file changes; for a
    target that cannot be written, the dry run prints its plan and count line before it. Then the
    mode of a backup, a mode change of a target that another user owns, an OSError in the write
    itself, a stray rule with a lone surrogate, and a stray settings file nested 400000 deep."""
    import contextlib
    import errno
    import io
    from unittest import mock

    from . import HarnessError, install

    scratch = Scratch(check, tmp / "targets")
    case, run, snapshot = scratch.case, scratch.run, scratch.snapshot

    def refusals(base, target, what, label, shown=None):
        """The dry run and --apply on `base`, each refused with one line that names `target`; with
        `shown`, the label of a planned line, the dry run prints its plan first, that line and the
        count line among it, and the refusal last."""
        before = snapshot(base)
        for argv in ([], ["--apply"]):
            code, text = run(base, *argv)
            lines = text.strip().splitlines()
            plan = shown is not None and not argv
            case(
                lambda: (
                    scratch.refused(code, text)
                    and lines[-1].count(str(target)) == 1
                    and what in lines[-1]
                    and (
                        len(lines) == 1
                        if not plan or shown is None
                        else any(l.startswith(shown) for l in lines[:-1])
                        and len(COUNT_LINE.findall(text)) == 1
                        and COUNT_LINE.findall(text) == ["to make"]
                        and not any(str(target) in l for l in lines[:-1])
                    )
                    and snapshot(base) == before
                ),
                f"{label}: {' '.join(['install', *argv])} exits 2, "
                + (
                    "prints its plan with its count line, then one line that names it"
                    if plan
                    else "with one line that names it"
                )
                + f", and no file changes: {code}, {len(lines)} line(s), {scratch.tail(text)!r}",
            )

    for where, rel in [("opencode", "AGENTS.md"), ("home/.claude", "CLAUDE.md")]:
        for kind, what in [("a symlink", "is a symlink"), ("a directory", "is a directory")]:
            base, _, _ = scratch.fresh()
            target = base / where / rel
            if kind == "a symlink":
                (base / "outside.md").write_text("outside\n")
                target.symlink_to(base / "outside.md")
            else:
                target.mkdir()
            refusals(base, target, what, f"{kind} at {where}/{rel}")

    base, claude, _ = scratch.fresh()
    live = claude / "settings.json"
    live.write_text('{"model": "x"}\n')
    live.chmod(0o444)
    try:
        refusals(
            base,
            live,
            "cannot be written",
            "a settings.json of mode 0444 with a change",
            shown="~/.claude/settings.json",
        )
    finally:
        live.chmod(0o644)

    base, _, _ = scratch.fresh()
    (base / "opencode").chmod(0o555)
    try:
        refusals(
            base,
            base / "opencode" / "opencode.jsonc",
            "cannot be written",
            "a new opencode.jsonc in a directory of mode 0555",
            shown="opencode.jsonc",
        )
    finally:
        (base / "opencode").chmod(0o755)

    # A backup never keeps the mode of the file it backs up: the file's 0644 becomes 0600.
    base, claude, _ = scratch.fresh()
    (claude / "settings.json").write_text('{"model": "x"}\n')
    (claude / "settings.json").chmod(0o644)
    code, text = run(base, "--apply")
    backups = sorted(claude.glob("settings.json.bak-*"))
    case(
        lambda: (
            code == 0
            and len(backups) == 1
            and scratch.mode(backups[0]) == 0o600
            and backups[0].read_text() == '{"model": "x"}\n'
        ),
        f"the backup of a settings.json of mode 0644 has mode 0600: {code}, "
        f"{[oct(scratch.mode(b)) for b in backups]}, {scratch.tail(text)!r}",
    )

    # A target whose bytes stay and whose mode changes is written again by `write_private`: one that
    # another user owns is refused before anything is written, and one of mode 0444 that the user
    # owns, in a directory that the user can write, is not.
    owned = tmp / "targets" / "owned.md"
    owned.write_bytes(b"x\n")
    owned.chmod(0o444)
    files = [(owned, b"x\n", 0o644, "owned.md")]
    with mock.patch.object(os, "geteuid", return_value=owned.stat().st_uid + 1):
        other = install.check_files(files)
    mine = install.check_files(files)
    owned.chmod(0o644)
    case(
        lambda: other is not None and other.count(str(owned)) == 1 and "owner" in other and mine is None,
        f"a mode change of a target another user owns is refused, and of a 0444 target the user owns is not: "
        f"{other!r}, {mine!r}",
    )
    # A writable target whose bytes change, with a mode in the plan, is written by `write_private` too.
    with mock.patch.object(os, "geteuid", return_value=owned.stat().st_uid + 1):
        other = install.check_files([(owned, b"y\n", 0o644, "owned.md")])
        unnamed = install.check_files([(owned, b"y\n", None, "owned.md")])
    case(
        lambda: other is not None and "owner" in other and unnamed is None,
        f"a byte change with a mode in the plan, of a writable target another user owns, is refused, and one "
        f"with no mode is not: {other!r}, {unnamed!r}",
    )
    # An OSError in the write itself, after the checks, as a full disk gives it: exit 2 with the target.
    # The plan line that `install_file` prints before the write goes into `out`, not into the case list.
    target = tmp / "targets" / "full" / "x.md"
    full = OSError(errno.ENOSPC, "No space left on device", str(target))
    out = io.StringIO()
    with mock.patch.object(pathlib.Path, "write_bytes", side_effect=full), contextlib.redirect_stdout(out):
        try:
            install.install_file(True, b"x\n", target, "x.md")
            raised = None
        except (HarnessError, OSError) as e:  # an OSError is the defect that the case looks for
            raised = e
    case(
        lambda: (
            isinstance(raised, HarnessError)
            and str(target) in str(raised)
            and "No space left on device" in str(raised)
            and out.getvalue() == f"{'x.md':<{install.WIDTH}}  INSTALL\n"
        ),
        f"an OSError in the write is a HarnessError that names the target, after the plan line: "
        f"{raised!r}, {out.getvalue()!r}",
    )

    # A stray rule with a lone surrogate prints it escaped, and the dry run exits as it does without it.
    base, _, _ = scratch.fresh()
    without, _ = run(base)
    stray = base / "home" / "Research" / ".claude" / "settings.local.json"
    stray.parent.mkdir(parents=True)
    stray.write_text('{"permissions": {"allow": ["Bash(\\ud800)"]}}\n')
    code, text = run(base)
    case(
        lambda: code == without and "Traceback" not in text and f"{stray}  allow  Bash(\\ud800)" in text,
        f"a stray rule with a lone surrogate prints it as \\ud800, and the dry run exits {without} as without it: "
        f"{code}, {scratch.tail(text)!r}",
    )

    # A stray settings file nested deeper than the JSON parser reads is a warning line, as one that
    # is not JSON is, and the dry run exits as it does without it.
    stray.write_text("[" * 400000 + "]" * 400000)
    code, text = run(base)
    warning = (
        f"{stray} cannot be read as a settings file: HarnessError: {stray}: line 1: nested deeper than 200"
    )
    case(
        lambda: code == without and "Traceback" not in text and warning in text,
        f"a stray settings file nested 400000 deep is the warning line {warning!r}, and the dry run exits "
        f"{without} as without it: {code}, {scratch.tail(text)!r}",
    )


class _ScratchLike(Protocol):
    def fresh(
        self, tree_files: Iterable[str] = (), *, key: bool = True, raw: str | None = None
    ) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]: ...

    def case(self, ok: Callable[[], object], label: str) -> None: ...


class _ClaudeTestSuite(Protocol):
    def layer_cases(self, check: Callable[[object, str], object], tmp: pathlib.Path) -> None: ...


class _OpenCodeTestSuite(Protocol):
    def install_cases(self, check: Callable[[object, str], object], tmp: pathlib.Path) -> None: ...


class _OmpTestSuite(Protocol):
    def omp_cases(
        self,
        case: Callable[[Callable[[], object], str], None],
        fresh: Callable[..., tuple[pathlib.Path, pathlib.Path, pathlib.Path]],
        run: Callable[..., tuple[int | None, str]],
    ) -> None: ...


def _load_adapter_tests(name: str) -> types.ModuleType:
    """Load `tests/adapters/<name>.py` via `spec_from_file_location`, caching it in `sys.modules`."""
    key = f"harness_test_adapters_{name}"
    cached = sys.modules.get(key)
    if cached is not None:
        return cached
    path = REPO / "tests" / "adapters" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(key, path)
    if spec is None or spec.loader is None:
        raise HarnessError(f"{path}: gives no module spec")
    module = importlib.util.module_from_spec(spec)
    sys.modules[key] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(key, None)
        raise
    return module


def setup_guard_cases(check, tmp):
    """The groups of cases that edit or read the files of a setup install — `layer_cases` of
    `tests/adapters/claude.py`, `install_cases` of `tests/adapters/opencode.py`, `omp_cases` of
    `tests/adapters/omp.py` — and `drift_cases` of the hook probe, each run with every `harness
    install` failing: each reports the failed setup install as one wrong case with the exit status
    and the last line, raises nothing, and runs no case after it."""
    failure = "harness install: an injected failure of the setup install"

    def failing(*_args: object, **_kwargs: object) -> tuple[int | None, str]:
        return 2, failure

    claude_suite = cast("_ClaudeTestSuite", _load_adapter_tests("claude"))
    opencode_suite = cast("_OpenCodeTestSuite", _load_adapter_tests("opencode"))
    omp_suite = cast("_OmpTestSuite", _load_adapter_tests("omp"))

    def omp(record: Callable[[object, str], object], where: pathlib.Path) -> None:
        scratch = cast("_ScratchLike", Scratch(record, where))
        omp_suite.omp_cases(scratch.case, scratch.fresh, failing)

    groups: list[tuple[str, Callable[[Callable[[object, str], object], pathlib.Path], None]]] = [
        ("claude", claude_suite.layer_cases),
        ("opencode", opencode_suite.install_cases),
        ("omp", omp),
    ]
    for n, (name, group) in enumerate(groups):
        where = tmp / f"guard{n}"
        where.mkdir(parents=True)
        labels = []
        try:
            with mock.patch.object(Scratch, "run", staticmethod(failing)):
                group(lambda ok, label: labels.append((ok, label)), where)
            raised = None
        # The defect that the case looks for: reported, and the next group runs.
        except (OSError, ValueError, LookupError, TypeError, AttributeError) as e:
            raised = f"{type(e).__name__}: {e}"
        setup = [
            i
            for i, (ok, label) in enumerate(labels)
            if not ok and "the setup install --apply" in label and "exits 2" in label and failure in label
        ]
        check(
            raised is None and len(setup) == 1 and setup[0] == len(labels) - 1,
            f"{name}: a failed setup install is one wrong case with its exit status and last line, and the "
            f"group stops there: raised {raised}, {len(setup)} such line(s), "
            f"{len(labels) - 1 - (setup[0] if setup else -1)} case(s) after it",
        )

    # The `[inst-drif]` group of the hook probe, hooks/probe.py, loaded in this process, with its
    # install failing.
    import contextlib
    import importlib.util
    import io

    # A path that ends in `.py` always gets a spec with a source loader.
    spec = cast(
        "ModuleSpec", importlib.util.spec_from_file_location("harness_probe", REPO / "hooks" / "probe.py")
    )
    probe = importlib.util.module_from_spec(spec)
    out = io.StringIO()
    try:
        cast("Loader", spec.loader).exec_module(probe)
        with contextlib.redirect_stdout(out):
            result = probe.drift_cases(lambda base, env: (2, f"some output\n{failure}\n"))
        raised = None
    # The defect that the case looks for: reported.
    except (OSError, ValueError, LookupError, TypeError, AttributeError) as e:
        result, raised = None, f"{type(e).__name__}: {e}"
    finally:
        if hasattr(probe, "FIXTURE"):
            probe.FIXTURE.cleanup()
    lines = [line for line in out.getvalue().splitlines() if "[inst-drif]" in line]
    check(
        raised is None
        and result == (1, 1)
        and len(lines) == 1
        and lines[0].startswith("BAD")
        and "exits 2" in lines[0]
        and failure in lines[0],
        f"probe [inst-drif]: a failed setup install is one wrong case with its exit status and last line, and "
        f"the group stops there: raised {raised}, {result}, {lines}",
    )


def restart_cases(check, tmp):
    """The restart lines of `harness install`, one case per row: only the Claude Code layer
    changes, only the OpenCode files, only an OpenCode step, only the oh-my-pi files, only the
    Antigravity files, only the Julia environment, nothing, a refused file, a first --apply, and a
    dry run with changes pending. Each case checks the exact lines after the count line: the
    RESTART of each adapter whose files or steps changed something, in the order of FRONTENDS."""
    from . import frontends

    scratch = Scratch(check, tmp / "restart")
    case, run = scratch.case, scratch.run
    lines = {a.NAME: a.RESTART for a in frontends.load()}

    def after_count(text):
        """The lines after the count line, blank lines dropped; None with no count line."""
        found = list(COUNT_LINE.finditer(text))
        if len(found) != 1:
            return None
        return [l for l in text[found[0].end() :].splitlines() if l.strip()]

    def expect(code, text, want, status=0):
        """Exit `status`, and exactly the restart lines of the frontends `want` after the count line."""
        return code == status and after_count(text) == [lines[n] for n in frontends.FRONTENDS if n in want]

    base, claude, _ = scratch.fresh()
    home, opencode, omp = base / "home", base / "opencode", base / "omp"
    # Antigravity's layer is planned only where its directory exists.
    (home / ".gemini").mkdir()
    code, text = run(base)
    case(
        lambda: expect(code, text, set(), status=1) and COUNT_LINE.findall(text) == ["to make"],
        f"a dry run with changes pending prints no restart line: {code}, {after_count(text)}",
    )
    code, text = run(base, "--apply")
    case(
        lambda: expect(code, text, set(frontends.FRONTENDS)),
        f"a first --apply prints the restart line of every frontend, once each: {code}, {after_count(text)}",
    )
    # The cases below edit the files that this install writes: a failed one leaves them unwritten.
    if code != 0:
        check(
            False,
            f"the setup install --apply of the restart cases exits {code}: {scratch.tail(text)!r}; "
            f"the restart cases after it do not run",
        )
        return
    code, text = run(base, "--apply")
    case(
        lambda: expect(code, text, set()) and "\n0 change(s) made." in text,
        f"an --apply with no change prints no restart line: {code}, {after_count(text)}",
    )

    (claude / "CLAUDE.md").write_text("an edit of the installed copy\n")
    code, text = run(base, "--apply")
    case(
        lambda: expect(code, text, {"claude"}) and "\n1 change(s) made." in text,
        f"only the Claude Code layer changes: only its restart line: {code}, {after_count(text)}",
    )

    (opencode / "opencode.jsonc").write_text("{}\n")
    code, text = run(base, "--apply")
    backups = sorted(opencode.glob("opencode.jsonc.bak-*"))
    case(
        lambda: expect(code, text, {"opencode"}) and "\n1 change(s) made." in text and len(backups) == 1,
        f"only the OpenCode files change, opencode.jsonc with its backup: only its restart line: {code}, "
        f"{after_count(text)}, {len(backups)} backup(s)",
    )

    # A link that an earlier install wrote into ~/.agents/skills/, which the OpenCode step removes.
    links = home / ".agents" / "skills"
    links.mkdir(parents=True, exist_ok=True)
    (links / "old-skill").symlink_to(home / ".claude" / "skills" / "old-skill")
    code, text = run(base, "--apply")
    case(
        lambda: (
            expect(code, text, {"opencode"})
            and "\n1 change(s) made." in text
            and not (links / "old-skill").is_symlink()
        ),
        f"only an OpenCode step changes, an old skill link removed: only its restart line: {code}, "
        f"{after_count(text)}",
    )

    (omp / "AGENTS.md").write_text("an edit of the installed copy\n")
    code, text = run(base, "--apply")
    case(
        lambda: expect(code, text, {"omp"}) and "\n1 change(s) made." in text,
        f"only the oh-my-pi files change: only its restart line: {code}, {after_count(text)}",
    )

    (home / ".gemini" / "config" / "hooks.json").write_text("{}\n")
    code, text = run(base, "--apply")
    case(
        lambda: expect(code, text, {"antigravity"}) and "\n1 change(s) made." in text,
        f"only the Antigravity files change: only its restart line: {code}, {after_count(text)}",
    )

    # The Julia environment belongs to no frontend; a stub `julia` stands in for Pkg.instantiate.
    stub = base / "bin" / "julia"
    stub.parent.mkdir()
    stub.write_text("#!/bin/sh\nexit 0\n")
    stub.chmod(0o755)
    (base / "julia" / "Project.toml").write_text("# an edit of the installed copy\n")
    code, text = run(
        base, "--apply", extra_env={"PATH": f"{stub.parent}{os.pathsep}{os.environ.get('PATH', '')}"}
    )
    case(
        lambda: expect(code, text, set()) and "\n1 change(s) made." in text,
        f"only the Julia environment changes: no restart line: {code}, {after_count(text)}",
    )

    # A refused file does not count: the frontend whose one difference is refused gets no line.
    (opencode / "opencode.jsonc").write_text('{"Authorization": "Bearer a-literal-token"}\n')
    code, text = run(base, "--apply")
    case(
        lambda: code == 2 and not any(l in text for l in lines.values()) and "\n0 change(s) made." in text,
        f"a refused opencode.jsonc, and nothing else different, prints no restart line: {code}, {after_count(text)}",
    )


# The directory of each frontend's layer below a scratch base of `Scratch.fresh`, as `Scratch.env`
# sets it.
LAYER_DIRS = {"claude": "home/.claude", "opencode": "opencode", "omp": "omp", "antigravity": "home/.gemini"}


def setup_cases(check: Callable[[bool, str], object], tmp: pathlib.Path) -> None:
    """`harness install` of the profile's `[setup]` choices, each on a fresh scratch HOME with
    Antigravity's directory, a dry run and an --apply: without `[setup]`, and with all four
    frontends, every layer, the same files in both; each frontend alone, its own layer, the same
    files as with all four, and no file in the other three directories; without `claude`, a
    ~/.claude/settings.json that its plan refuses stops no other frontend, and no line names
    ~/.claude or a SKIP; without the `julia` component, no line and no file of the Julia
    environment, and a directory at its Project.toml stops nothing; no frontend, no layer, the
    Python and the Julia environment listed, and a symbolic link in the tree instructions stops
    nothing; an unknown frontend or component, and OpenCode alone with the same link, exit 2 with
    one line that names it and nothing written. Files compare by path and bytes, with the scratch base named
    `<base>`."""
    scratch = Scratch(check, tmp / "setup")
    every = '["claude", "opencode", "omp", "antigravity"]'

    def layer(base: pathlib.Path, name: str) -> dict[str, bytes]:
        """The files of `name`'s layer below `base`: each path relative to its directory, and its
        bytes with `base` written as `<base>`."""
        root = base / LAYER_DIRS[name]
        return {
            str(p.relative_to(root)): p.read_bytes().replace(str(base).encode(), b"<base>")
            for p in root.rglob("*")
            if p.is_file()
        }

    def install(
        setup: str | None, tree_files: tuple[str, ...] = (), *, linked: bool = False
    ) -> tuple[pathlib.Path, int | None, str, int | None, str]:
        """A fresh scratch base whose profile has the `[setup]` table `setup`, none for None, whose
        tree instructions hold `tree_files`, and with its Antigravity directory; where `linked`, its
        agents hold link.md, a symbolic link to the profile; the exit status and output of the dry
        run and of the --apply after it, which does not run where the dry run exits 2."""
        base, _, _ = scratch.fresh(tree_files)
        (base / "home" / ".gemini").mkdir()
        profile = base / "profile.toml"
        text = profile.read_text()
        head = text[: text.index("\n[setup]\n")] + "\n"
        profile.write_text(head + ("" if setup is None else f"[setup]\n{setup}"))
        if linked:
            (base / "Agents" / "link.md").symlink_to(profile)
        code, text = Scratch.run(base)
        applied, applied_text = (None, "") if code == 2 else Scratch.run(base, "--apply")
        return base, code, text, applied, applied_text

    def lists(text: str, label: str) -> bool:
        return re.search(rf"(?m)^{re.escape(label)} ", text) is not None

    none, code, text, applied, _ = install(None)
    whole = {name: layer(none, name) for name in LAYER_DIRS}
    check(
        code == 1
        and applied == 0
        and all(whole.values())
        and lists(text, "julia/Project.toml")
        and lists(text, "python environment"),
        f"no [setup]: every layer and both environments: dry run {code}, --apply {applied}, "
        f"{ {name: len(files) for name, files in whole.items()} }",
    )
    base, code, text, applied, _ = install(f'frontends = {every}\ncomponents = ["julia"]\n')
    got = {name: layer(base, name) for name in LAYER_DIRS}
    check(
        code == 1 and applied == 0 and got == whole,
        f"[setup] with all four frontends: the files of no [setup]: dry run {code}, --apply {applied}, "
        f"{ {name: len(files) for name, files in got.items()} }",
    )
    for name in LAYER_DIRS:
        base, code, text, applied, _ = install(f'frontends = ["{name}"]\ncomponents = ["julia"]\n')
        own = layer(base, name)
        others = {other: len(layer(base, other)) for other in LAYER_DIRS if other != name}
        check(
            code == 1
            and applied == 0
            and own == whole[name]
            and not any(others.values())
            and lists(text, "julia/Project.toml"),
            f"[setup] with {name} alone: its layer as with all four, and no file of another: dry run {code}, "
            f"--apply {applied}, {len(own)} file(s), the others {others}",
        )
    # An unchosen Claude Code layer reads nothing below ~/.claude and prints nothing: a
    # settings.json that its plan refuses, a directory, stops no other frontend, no line names
    # ~/.claude, and a file of the tree instructions' agents/, which the Claude Code plan prints as
    # a SKIP line, prints none.
    base, code, text, applied, applied_text = install(
        'frontends = ["opencode", "omp"]\ncomponents = ["julia"]\n', ("agents/private.md",)
    )
    (base / "home" / ".claude" / "settings.json").mkdir()
    again_code, again = Scratch.run(base)
    last = (again.strip().splitlines() or ["no output"])[-1]
    check(
        applied == 0
        and again_code == 0
        and not any(".claude" in t or "SKIP" in t for t in (text, applied_text, again)),
        f"[setup] without claude, and a directory at ~/.claude/settings.json: the dry run after the "
        f"--apply exits 0, and no line names ~/.claude or a SKIP: {again_code}, {last!r}",
    )
    # Without julia, the Julia environment is neither listed nor checked: a directory at its
    # Project.toml, which `check_files` refuses, stops nothing.
    base, code, text, applied, _ = install(f"frontends = {every}\ncomponents = []\n")
    (base / "julia" / "Project.toml").unlink()
    (base / "julia" / "Project.toml").mkdir()
    again_code, again = Scratch.run(base, "--apply")
    check(
        code == 1
        and applied == 0
        and again_code == 0
        and not re.search(r"(?m)^julia/", text + again)
        and (base / "julia" / "Project.toml").is_dir()
        and lists(text, "python environment")
        and layer(base, "opencode") == whole["opencode"],
        f"[setup] without julia: no julia/ line, the Julia environment neither checked nor installed, "
        f"every layer: dry run {code}, --apply {applied}, then {again_code}",
    )
    # No frontend plans no layer: a symbolic link in the tree instructions, which the Claude Code
    # layer refuses, stops nothing.
    base, code, text, applied, applied_text = install('frontends = []\ncomponents = ["julia"]\n')
    sizes = {name: len(layer(base, name)) for name in LAYER_DIRS}
    (base / "Agents" / "link.md").symlink_to(base / "profile.toml")
    again_code, again = Scratch.run(base)
    last = (again.strip().splitlines() or ["no output"])[-1]
    check(
        code == 0
        and applied == 0
        and again_code == 0
        and not any(sizes.values())
        and lists(text, "julia/Project.toml")
        and lists(text, "python environment")
        and "0 change(s) made." in applied_text,
        f"[setup] with no frontend: no layer, both environments listed, and a link in the tree "
        f"instructions stops nothing: dry run {code}, --apply {applied}, then {again_code} {last!r}, {sizes}",
    )
    # Without claude, the copies that OpenCode takes from the Claude Code layer's sources are still
    # made: a symbolic link in the tree instructions stops OpenCode alone, like an unknown name.
    for key, value, bad, linked in (
        ("frontends", '["claude", "nosuchfrontend"]', "nosuchfrontend", False),
        ("components", '["julia", "nosuchcomponent"]', "nosuchcomponent", False),
        ("frontends", '["opencode"]', "link.md", True),
    ):
        table = {"frontends": '["claude"]', "components": '["julia"]'} | {key: value}
        base, code, text, applied, _ = install(
            "".join(f"{k} = {v}\n" for k, v in table.items()), linked=linked
        )
        said = [line for line in text.splitlines() if line.startswith("harness install: ")]
        sizes = {name: len(layer(base, name)) for name in LAYER_DIRS}
        check(
            code == 2
            and applied is None
            and len(said) == 1
            and bad in said[0]
            and "Traceback" not in text
            and not any(sizes.values()),
            f"[setup] with {key} = {value}{', and a link in the tree instructions' if linked else ''}: "
            f"exit 2, one line that names {bad}, nothing written: {code}, {said}, {sizes}",
        )


def replace_directory_cases(check: Callable[[bool, str], object], tmp: pathlib.Path) -> None:
    """`write_private` writes a temporary name beside the target and renames it, so `check_files`
    refuses a target with a mode and a change whose directory cannot be written; one with no mode,
    written in place, and one that stays, pass."""
    locked = tmp / "locked"
    locked.mkdir()
    (locked / "x.md").write_bytes(b"x\n")
    (locked / "x.md").chmod(0o644)
    locked.chmod(0o555)
    try:
        moded = install.check_files([(locked / "x.md", b"y\n", 0o644, "x.md")])
        mode_only = install.check_files([(locked / "x.md", b"x\n", 0o600, "x.md")])
        plain = install.check_files([(locked / "x.md", b"y\n", None, "x.md")])
        kept = install.check_files([(locked / "x.md", b"x\n", 0o644, "x.md")])
        backed = install.check_files([(locked / "x.md", b"y\n", None, "x.md", True)])
    finally:
        locked.chmod(0o755)
    check(
        moded is not None
        and str(locked) in moded
        and mode_only is not None
        and str(locked) in mode_only
        and plain is None
        and kept is None,
        f"a target with a mode and a change in a directory of mode 0555 is refused and names the directory; "
        f"one with no mode, and one that stays, are not: {moded!r}, {mode_only!r}, {plain!r}, {kept!r}",
    )
    check(
        backed is not None and f"its backup goes to {locked}" in backed,
        f"a target with no mode whose backup goes to a directory of mode 0555 is refused: {backed!r}",
    )


def private_write_cases(check: Callable[[bool, str], object], tmp: pathlib.Path) -> None:
    """K94: under umask 0, where a file that a plain write creates has mode 0666, `install_file`
    writes a new file with a mode, and the backup of a file it replaces, so that no file that holds
    their bytes has a group or other bit at any chmod, any rename, or the end of the install."""
    secret, old = b"token of the case\n", b"old token of the case\n"
    root = tmp / "private"
    root.mkdir()
    fsutil.write_private(root / "kept.json", old)
    exposed: list[str] = []
    real_chmod, real_replace = os.chmod, os.replace

    def look(when: str) -> None:
        exposed.extend(
            f"{p.name} {oct(stat.S_IMODE(p.lstat().st_mode))} at {when}"
            for p in root.iterdir()
            if p.read_bytes() in (secret, old) and stat.S_IMODE(p.lstat().st_mode) & 0o077
        )

    def watched_chmod(path: fsutil.FilePath, mode: int, **kwargs: bool) -> None:
        look(f"a chmod of {pathlib.Path(path).name}")
        real_chmod(path, mode, **kwargs)

    def watched_replace(src: fsutil.FilePath, dst: fsutil.FilePath) -> None:
        look(f"a rename to {pathlib.Path(dst).name}")
        real_replace(src, dst)

    install_file = cast("Callable[..., int]", install.install_file)
    umask = os.umask(0)
    try:
        with (
            mock.patch.object(os, "chmod", watched_chmod),
            mock.patch.object(os, "replace", watched_replace),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            install_file(apply=True, data=secret, dst=root / "new.json", label="new.json", mode=0o600)
            install_file(
                apply=True, data=secret, dst=root / "kept.json", label="kept.json", backup=True, mode=0o600
            )
    finally:
        os.umask(umask)
    look("the end")
    modes = sorted(
        (re.sub(r"\.bak-.*", ".bak", p.name), oct(stat.S_IMODE(p.stat().st_mode))) for p in root.iterdir()
    )
    check(
        not exposed and modes == [("kept.json", "0o600"), ("kept.json.bak", "0o600"), ("new.json", "0o600")],
        f"K94: a new file of mode 0600 and the backup of a file it replaces never hold their bytes under "
        f"a wider mode -> exposed {exposed}, modes {modes}",
    )
