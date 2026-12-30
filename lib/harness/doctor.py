"""The read-only subcommand `harness doctor`: one line for each check of this machine's setup.

    harness doctor [--full]

The checks, in this order:

- the machine: the system and the architecture; on Linux the two kernel settings for user
  namespaces, a sandbox of `bwrap`, `socat` and `rg`, when the profile chooses a frontend,
  RTK's trust store, and when it chooses omp, oh-my-pi's settings file;
- the tools of docs/src/dependencies.md: each found on the PATH, and at or above its minimum where
  the page states one (MINIMUMS), except a `python3` below the minimum of Python, a WARN where the
  interpreter of the Python environment meets it; the Julia packages of Project.toml in the
  Manifest.toml of the Julia environment of the scripts, SKIP where the profile's `[setup]` does
  not choose the `julia` component; the Python environment of the harness, whose interpreter must
  start at or above the minimum of Python, and which is a WARN when it lags uv.lock;
- the profile: it loads, the `tree_agents` directory and OpenCode's configuration directory exist,
  the latter SKIP where `[setup]` does not choose `opencode`; `OpenCode config` and `OpenCode
  agents`, OpenCode's own resolution of the installed configuration by `opencode debug config
  --standalone` and `opencode debug agents --standalone`: a deny rule among the permissions of
  opencode.jsonc, an agent for each file of the agents directory, and no allow of `shell` or `*`
  after an agent's first shell deny, both SKIP where the profile does not load, where `[setup]`
  does not choose `opencode` or where `opencode` is not on the PATH; `PI_CONFIG_FILES` names
  oh-my-pi's overlay, SKIP where `[setup]` does not choose `omp`; and its `autocommit_branch`;
- the install: the dry run of `harness install`, and each of its warnings, every line of it, the
  further lines indented below its WARN line; and a WARN for each
  frontend that `[setup]` does not choose and whose layer is still installed or whose plan
  refuses;
- the jobs: Kaimon, its server and the update job; the autocommit job, and when it is enabled,
  `~/.claude` as the top of its own git repository with an `origin`; the worktree-sweep job; the
  Kaimon token file; on Linux also linger;
- with `--full`, `harness test` and `julia -e 'using Revise'`; without it, both are SKIP.

Each line is `PASS`, `WARN`, `FAIL` or `SKIP`, the name of the check and a detail. A FAIL line
also names the section of the setup pages that fixes it (FIX). The subcommand exits 1 when a check
fails, else 0; a WARN or a SKIP does not count.

It changes nothing: it reads files, and runs the version flags of the tools, OpenCode's two
`debug` commands, the dry run of `harness install` and the status commands of the jobs. Each run
of `opencode`, the two `debug` commands and `opencode --version`, has OpenCode's data, state and
cache directories in a new temporary directory, which it removes afterwards. It reads no secret:
the Kaimon token only for its existence, mode and size, and of `~/.claude`'s `origin` only whether
it exists, since a remote URL can hold a credential.

A session's sandbox, known by $SANDBOX_RUNTIME, can refuse `bwrap`, `systemctl`, `loginctl`,
`launchctl` and the version flag of a tool, and deny a file. There, such a check that does not
get its answer is SKIP with the reason; run the subcommand in a plain terminal for its real
verdict.
"""

import argparse
import contextlib
import io
import os
import pathlib
import platform
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
import types
from collections.abc import Callable, Generator, Mapping, Sequence
from typing import NamedTuple, cast

from . import REPO, HarnessError, frontends, install, jsonio, sources
from . import profile as profile_module

# The command of the harness itself, for the dry run of `install` and for `test`.
HARNESS = [sys.executable, str(REPO / "bin" / "harness")]
# The variable that the sandbox of a session sets.
SANDBOX = "SANDBOX_RUNTIME"
KERNEL = pathlib.Path("/proc/sys/kernel")
OS_RELEASE = pathlib.Path("/etc/os-release")
# RTK's filter trust store on Linux, below the home directory, which the settings template denies to
# writes inside the write-allowed `~/.local/share/rtk`. srt on Linux mounts /dev/null on a missing
# deny path there, and bwrap cannot create that mount point, so the frontend does not start.
RTK_TRUST = pathlib.PurePath(".local", "share", "rtk", "trusted_filters.json")
# oh-my-pi's settings file, below the home directory, which the srt settings of omp deny to writes
# inside its write-allowed `~/.omp`. srt on Linux mounts /dev/null on it where it is missing, and
# oh-my-pi cannot open that device there, so it stops under agentbox.
OMP_CONFIG = pathlib.PurePath(".omp", "agent", "config.yml")
# The seconds that one command may take: a tool's version flag or a status command, the dry run
# of the install, `harness test`, and the load of Revise.
TIMEOUT, INSTALL_TIMEOUT, TEST_TIMEOUT, REVISE_TIMEOUT = 60, 300, 3600, 600

# The minimums of docs/src/dependencies.md, {tool: versions}. A version passes at or above the
# last one, or at or above an earlier one of the same major release. A case compares them with the
# page.
MINIMUMS = {
    "Python": ("3.14",),
    "gitleaks": ("8.21",),
    "Node.js": ("22.12",),
    "actionlint": ("1.7.12",),
    "Julia": ("1.13",),
    "ExplicitImports": ("1.15",),
    "JSON": ("1.10",),
    "JuliaFormatter": ("2.14",),
    "JuliaSyntax": ("1.0.2",),
    "ParallelTestRunner": ("2.10",),
    "TestEnv": ("1.103.7",),
    "YAML": ("0.4.17",),
    "fatou": ("0.22.0",),
}
# (name in dependencies.md, command, its version arguments, what stops without it); a tool with no
# such text is required: a FAIL when it is missing, a WARN for the others.
TOOLS = [
    ("Python", "python3", ["--version"], None),
    ("uv", "uv", ["--version"], "harness install cannot sync the Python environment"),
    ("git", "git", ["--version"], None),
    ("gh", "gh", ["--version"], None),
    ("Node.js", "node", ["--version"], None),
    ("shellcheck", "shellcheck", ["--version"], None),
    ("actionlint", "actionlint", ["--version"], None),
    ("Julia", "julia", ["--version"], None),
    ("fatou", "fatou", ["--version"], None),
    ("gitleaks", "gitleaks", ["version"], "the pre-push hook of the harness refuses a push to main"),
    ("juliaup", "juliaup", ["--version"], "the update job cannot update the Julia releases"),
    ("Claude Code", "claude", ["--version"], "nothing reads the layer in ~/.claude/"),
    ("OpenCode", "opencode", ["--version"], "nothing reads the configuration in ~/.config/opencode/"),
    ("oh-my-pi", "omp", ["--version"], "nothing reads the configuration in ~/.omp/agent/"),
    ("RTK", "rtk", ["--version"], "the OpenCode plugin passes each command unchanged"),
    ("jq", "jq", ["--version"], "the status line of Claude Code shows no values"),
]
# The section that fixes a FAIL, {topic: (on Linux, on macOS)}: a page below docs/src/ and a
# level-2 heading of it, which `tests/harness/doctor.py` checks. setup-reference.md gives each step
# for both systems; the check that it worked is a section of each setup page.
FIX = {
    "machine": ("setup-reference.md, Check the machine", "setup-reference.md, Check the machine"),
    "sandbox": (
        "setup-reference.md, The sandbox of Claude Code",
        "setup-reference.md, The sandbox of Claude Code",
    ),
    "tools": ("setup-reference.md, The packages", "setup-reference.md, The packages"),
    "profile": (
        "setup-reference.md, The profile and the model tables",
        "setup-reference.md, The profile and the model tables",
    ),
    "tree": ("setup-reference.md, The tree instructions", "setup-reference.md, The tree instructions"),
    "install": (
        "setup-reference.md, `harness install --apply`",
        "setup-reference.md, `harness install --apply`",
    ),
    "kaimon job": ("setup-reference.md, The jobs", "setup-reference.md, The jobs"),
    "update job": ("setup-reference.md, The jobs", "setup-reference.md, The jobs"),
    "autocommit": ("setup-reference.md, The jobs", "setup-reference.md, The jobs"),
    "worktree-sweep": ("setup-reference.md, The jobs", "setup-reference.md, The jobs"),
    "token": ("setup-reference.md, The Kaimon token", "setup-reference.md, The Kaimon token"),
    "test": ("setup-linux.md, The check that it worked", "setup-macos.md, The check that it worked"),
}
# The answers of `systemctl is-active`; any other output is no answer.
STATES = {
    "active",
    "inactive",
    "failed",
    "activating",
    "deactivating",
    "reloading",
    "refreshing",
    "maintenance",
}
VERSION = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")
SUMMARY = re.compile(r"(\d+) cases, (\d+) wrong")
WIDTH = 24


class Result(NamedTuple):
    status: str
    name: str
    detail: str


def system() -> str:
    return platform.system()


def machine() -> str:
    return platform.machine()


def sandboxed():
    """Whether the subcommand runs in a session's sandbox."""
    return bool(os.environ.get(SANDBOX))


def environment() -> dict[str, str]:
    """The environment of each command: the caller's, without a `GIT_*` variable, which a git hook
    sets to the caller's repository."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def run(command, timeout=None, extra: Mapping[str, str] | None = None):
    """(exit status, stdout, stderr) of `command`, or None when its program is not found. A
    program that cannot be started gives 126 and the reason, and a run longer than `timeout`
    (default TIMEOUT) gives "timeout". `extra` sets variables of the environment."""
    timeout = timeout or TIMEOUT
    try:
        p = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            env=environment() | dict(extra or {}),
            check=False,
        )
    except FileNotFoundError:
        return None
    except OSError as e:
        return 126, "", f"cannot start {command[0]}: {e.strerror or e}"
    except subprocess.TimeoutExpired:
        return "timeout", "", f"no answer after {timeout} s"
    return p.returncode, p.stdout, p.stderr


def said(command, r):
    """What the run `r` of `command` gave, for a detail: its exit status and its first line."""
    if r is None:
        return f"{command} not found"
    return (
        f"{command} exits {r[0]}: {first(r[1] + r[2])}"
        if first(r[1] + r[2])
        else f"{command} exits {r[0]}, silent"
    )


def first(text):
    """The first line of `text` that is not blank, at most 160 characters."""
    return next((line.strip() for line in text.splitlines() if line.strip()), "")[:160]


def last(text):
    """The last line of `text` that is not blank, at most 160 characters."""
    return next((line.strip() for line in reversed(text.splitlines()) if line.strip()), "")[:160]


def numbers(text: str) -> tuple[int, ...]:
    """The dotted version `text` as integers, padded with zeros to three."""
    parts = tuple(int(n) for n in text.split("."))
    return parts + (0,) * (3 - len(parts))


def meets(version: str | tuple[int, ...], minimums: Sequence[str]) -> bool:
    """Whether `version` (a dotted string or tuple of integers) meets `minimums`: at or above the
    last, or at or above an earlier one of the same major release; with no minimums, any version
    meets them."""
    if not minimums:
        return True
    have = numbers(version) if isinstance(version, str) else version
    floors = [numbers(m) for m in minimums]
    return have >= floors[-1] or any(have[0] == f[0] and have >= f for f in floors[:-1])


class Doctor:
    """The checks of one run, each a method that returns its Results."""

    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.system = system()
        self.linux = self.system == "Linux"
        self.home = pathlib.Path.home()
        try:
            self.profile, self.profile_error = profile_module.load(args.profile), ""
        except HarnessError as e:
            self.profile, self.profile_error = None, str(e)
        except OSError as e:
            self.profile, self.profile_error = None, f"cannot read the profile: {e.strerror or e}"

    def fix(self, topic: str) -> str:
        """The section of FIX for `topic`: the macOS one on macOS, else the Linux one."""
        linux, macos = FIX[topic]
        return macos if self.system == "Darwin" and macos else linux

    def fail(self, name: str, detail: str, topic: str) -> Result:
        return Result("FAIL", name, f"{detail} (fix: {self.fix(topic)})")

    def refused(self, name: str, detail: str, topic: str) -> Result:
        """A command or a file that gave no answer: SKIP in a session's sandbox, which can refuse
        it, else FAIL."""
        if sandboxed():
            return Result(
                "SKIP", name, f"{detail}; the session's sandbox can refuse it: run in a plain terminal"
            )
        return self.fail(name, detail, topic)

    # The machine.

    def machine(self):
        arch = machine()
        if self.linux:
            names = dict(re.findall(r'^([A-Z_]+)="?([^"\n]*)"?$', read(OS_RELEASE) or "", re.M))
            where = f"Linux {arch} ({names.get('PRETTY_NAME', 'no /etc/os-release')})"
            if arch in ("x86_64", "aarch64"):
                result = Result("PASS", "system", where)
            else:
                result = Result(
                    "WARN",
                    "system",
                    f"{where}: the setup page covers x86_64 and aarch64, and its "
                    "release files do not exist for this one",
                )
            return [result] + self.namespaces() + self.sandbox()
        if self.system == "Darwin":
            return [Result("PASS", "system", f"macOS {platform.mac_ver()[0]} {arch}")]
        return [Result("WARN", "system", f"{self.system} {arch}: no setup page covers this system")]

    def namespaces(self):
        """The two kernel settings for user namespaces; a missing key sets no limit."""
        out = []
        clone = read(KERNEL / "unprivileged_userns_clone")
        if clone is not None and clone.strip() == "0":
            out.append(
                self.fail(
                    "userns clone",
                    "0: the kernel refuses user namespaces to a user who is not root",
                    "machine",
                )
            )
        else:
            out.append(
                Result("PASS", "userns clone", clone.strip() if clone is not None else "absent: no limit")
            )
        armor = read(KERNEL / "apparmor_restrict_unprivileged_userns")
        if armor is not None and armor.strip() == "1":
            out.append(
                Result(
                    "WARN",
                    "apparmor userns",
                    "1: AppArmor refuses user namespaces to a program that it "
                    "does not allow; the sandbox check decides",
                )
            )
        else:
            out.append(
                Result("PASS", "apparmor userns", armor.strip() if armor is not None else "absent: no limit")
            )
        return out

    def sandbox(self):
        """The sandbox check of setup-reference.md on Linux, socat and rg beside it: srt needs
        both, and a shell function named rg, as Claude Code defines one, is no program for it; and,
        with a frontend chosen, RTK's trust store (`rtk_trust`), and with omp chosen, oh-my-pi's
        settings file (`omp_config`)."""
        bwrap = shutil.which("bwrap")
        if bwrap is None:
            out = [self.fail("sandbox", "bwrap not found", "sandbox")]
        else:
            r = run(
                [bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--unshare-user", "--unshare-pid", "true"]
            )
            if r is not None and r[0] == 0:
                out = [Result("PASS", "sandbox", f"bwrap makes a sandbox ({bwrap})")]
            else:
                out = [self.refused("sandbox", said("bwrap", r), "sandbox")]
        socat, rg = shutil.which("socat"), shutil.which("rg")
        return out + [
            Result("PASS", "socat", socat) if socat else self.fail("socat", "socat not found", "sandbox"),
            Result("PASS", "rg", rg) if rg else self.fail("rg", "rg not found", "sandbox"),
            *self.rtk_trust(),
            *self.omp_config(),
        ]

    def rtk_trust(self) -> list[Result]:
        """RTK's trust store RTK_TRUST, with a frontend chosen: srt cannot mount over a missing
        store, and `agentbox` does not start. A store that is no file is a FAIL, or a SKIP in a
        session's sandbox, where srt may have mounted /dev/null at the path of a missing one."""
        if self.profile is None or not self.profile.setup.frontends:
            return []
        store = self.home / RTK_TRUST
        if store.is_file():
            return [Result("PASS", "rtk trust", str(store))]
        return [
            self.refused(
                "rtk trust",
                f"{store} is no file, so srt cannot mount over it and agentbox does not start; "
                "harness setup creates a missing one",
                "sandbox",
            )
        ]

    def omp_config(self) -> list[Result]:
        """oh-my-pi's settings file OMP_CONFIG, with omp chosen: where it is missing, srt mounts
        /dev/null there, and oh-my-pi stops under `agentbox`. A path that holds no file is a FAIL, or
        a SKIP in a session's sandbox, where srt may have mounted /dev/null at the path of a missing
        one."""
        if self.profile is None or "omp" not in self.profile.setup.frontends:
            return []
        config = self.home / OMP_CONFIG
        if config.is_file():
            return [Result("PASS", "omp config", str(config))]
        return [
            self.refused(
                "omp config",
                f"{config} is no file, so srt mounts /dev/null there and oh-my-pi stops under "
                "agentbox; harness setup creates a missing one",
                "sandbox",
            )
        ]

    # The tools.

    def tools(self):
        out = [self.tool(*t) for t in TOOLS]
        return out + self.packages() + self.lean() + [self.python_environment()]

    def lean(self) -> list[Result]:
        """`elan` and `lean-lsp-mcp`, when `[setup]` chooses the `lean` component; omitted when
        another `[setup]` leaves `lean` out."""
        if self.profile is not None and "lean" not in self.profile.setup.components:
            return []
        mcp = self.home / ".local" / "bin" / "lean-lsp-mcp"
        installed = mcp.is_file() and os.access(mcp, os.X_OK)
        mcp_result = (
            Result("PASS", "lean-lsp-mcp", str(mcp))
            if installed
            else Result(
                "WARN",
                "lean-lsp-mcp",
                f"{mcp} is not an executable file: the agents have no Lean language server",
            )
        )
        return [
            self.tool("elan", "elan", ["--version"], "Lean 4 toolchains are not managed"),
            mcp_result,
        ]

    def tool(self, name: str, command: str, flags: list[str], without: str | None) -> Result:
        """A tool of TOOLS: missing, or a version flag that exits non-zero, is a FAIL for a required
        tool (`without` None) and a WARN for an optional one; a non-zero exit is a SKIP in a
        session's sandbox, which can refuse the flag. A version below its minimum is a FAIL, a
        `python3` below it a WARN where the environment's interpreter meets it, and output with no
        version a WARN. uv is found as `harness install --apply` finds it, on the
        PATH or in ~/.local/bin. `opencode` runs in `opencode_scratch`, as the OpenCode checks do."""
        path = install.boot().find_uv() if command == "uv" else shutil.which(command)
        if path is None:
            if without is None:
                return self.fail(name, f"{command} not found", "tools")
            return Result("WARN", name, f"{command} not found: {without}")
        if command == "opencode":
            with opencode_scratch() as xdg:
                r = run([path, *flags], extra=xdg)
        else:
            r = run([path, *flags])
        call = " ".join([command, *flags])
        if r is None or r[0] != 0:
            if without is None or sandboxed():
                return self.refused(name, said(call, r), "tools")
            return Result("WARN", name, f"{said(call, r)}: {without}")
        m = VERSION.search(r[1] + r[2])
        if m is None:
            return Result("WARN", name, f"cannot read a version from {call}: {first(r[1] + r[2])!r}")
        version: str = m.group(0)
        floors = MINIMUMS["Python"]
        if name == "Python" and not meets(numbers_of(version), floors) and self.environment_meets():
            # bin/harness runs every command on the environment's interpreter; only a hook that
            # starts outside `harness`, such as one run by hand, runs on the python3 of the PATH.
            return Result(
                "WARN",
                name,
                f"{version} ({path}), below {floors[-1]}: the harness runs on its Python environment, "
                f"and only a hook run by hand needs {floors[-1]}",
            )
        return self.minimum(name, version, f"{version} ({path})", "tools")

    def environment_meets(self) -> bool:
        """Whether the interpreter of the Python environment starts and prints a version at or
        above the minimum of Python."""
        boot = install.boot()
        try:
            python = boot.interpreter(boot.environment_path())
        except boot.Refusal:
            return False
        r = run([python, "-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])"])
        m = VERSION.search(r[1] + r[2]) if r is not None and r[0] == 0 else None
        return m is not None and meets(numbers_of(m.group(0)), MINIMUMS["Python"])

    def minimum(self, name: str, version: str, detail: str, topic: str) -> Result:
        floors = MINIMUMS.get(name)
        if floors and not meets(numbers_of(version), floors):
            return self.fail(name, f"{detail}, below {' or '.join(floors)}", topic)
        return Result("PASS", name, detail)

    def packages(self):
        """The Julia packages of Project.toml, in the Manifest.toml of the scripts' environment; each
        a SKIP where `[setup]` does not choose the `julia` component, whose environment `harness
        install` then does not install."""
        names = sorted(tomllib.loads((REPO / "Project.toml").read_text())["deps"])
        if self.profile is not None and "julia" not in self.profile.setup.components:
            return [Result("SKIP", n, "[setup] does not choose the julia component") for n in names]
        manifest = install.JULIA_ENV / "Manifest.toml"
        try:
            deps = tomllib.loads(manifest.read_text()).get("deps")
        except FileNotFoundError:
            return [
                self.fail(n, f"no {manifest}: the environment is not instantiated", "install") for n in names
            ]
        except PermissionError as e:
            return [self.refused(n, f"cannot read {manifest}: {e.strerror}", "install") for n in names]
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
            return [Result("WARN", n, f"cannot read {manifest}: {e}") for n in names]
        if not isinstance(deps, dict):
            return [Result("WARN", n, f"cannot read {manifest}: it has no table `deps`") for n in names]
        out = []
        for name in names:
            entry = deps.get(name)
            head = cast(object, entry[0] if isinstance(entry, list) and entry else None)
            fields = cast("dict[str, object]", head) if isinstance(head, dict) else {}
            version = fields.get("version")
            if version is None:
                out.append(self.fail(name, f"not in {manifest}", "install"))
            elif not isinstance(version, str) or VERSION.fullmatch(version) is None:
                out.append(Result("WARN", name, f"cannot read the version {version!r} in {manifest}"))
            else:
                out.append(self.minimum(name, version, version, "install"))
        return out

    def python_environment(self):
        """The Python environment that bin/harness runs on: a FAIL when its interpreter does not
        start or is below the minimum of Python, a SKIP in a session's sandbox for an interpreter
        that exits non-zero, a WARN when its stamp names another uv.lock, or another group than
        the profile's `develop`, else a PASS."""
        name, boot = "Python environment", install.boot()
        try:
            environment = boot.environment_path()
        except boot.Refusal as e:
            return self.fail(name, str(e), "install")
        python = boot.interpreter(environment)
        r = run([python, "-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])"])
        if r is None:
            return self.fail(name, f"no interpreter at {python}: the environment is not made", "install")
        if r[0] != 0:
            return self.refused(name, said(python, r), "install")
        m = VERSION.search(r[1] + r[2])
        if m is None:
            return Result("WARN", name, f"cannot read a version from {python}: {first(r[1] + r[2])!r}")
        if not meets(numbers_of(m.group(0)), MINIMUMS["Python"]):
            return self.fail(name, f"{m.group(0)} ({python}), below {MINIMUMS['Python'][-1]}", "install")
        develop = self.profile.setup.develop if self.profile is not None else False
        if not boot.synced(environment, develop):
            return Result(
                "WARN",
                name,
                f"{environment} lags uv.lock {'with' if develop else 'without'} the dev "
                f"group: run `harness install --apply`",
            )
        return Result("PASS", name, f"{m.group(0)} ({environment})")

    # The profile and the install.

    def profile_checks(self):
        where = profile_module.location(self.args.profile)
        if self.profile is None:
            skip = "the profile does not load"
            return [
                self.fail("profile", self.profile_error, "profile"),
                Result("SKIP", "tree_agents", skip),
                self.opencode(),
                *self.opencode_resolved(),
                self.omp_overlay(),
                Result("SKIP", "autocommit_branch", skip),
            ]
        tree = self.profile.tree_agents
        if pathlib.Path(tree).is_dir():
            agents = Result("PASS", "tree_agents", tree)
        else:
            agents = self.fail("tree_agents", f"{tree} is not a directory", "tree")
        return [
            Result("PASS", "profile", f"{where} (home {self.profile.home})"),
            agents,
            self.opencode(),
            *self.opencode_resolved(),
            self.omp_overlay(),
            Result("PASS", "autocommit_branch", self.profile.autocommit_branch),
        ]

    def opencode(self):
        """OpenCode's configuration directory, which its layer needs: a SKIP where `[setup]` does
        not choose `opencode`, else a FAIL without it."""
        if self.profile is not None and "opencode" not in self.profile.setup.frontends:
            return Result("SKIP", "OpenCode directory", "[setup] does not choose opencode")
        directory = self.opencode_directory()
        if os.path.isdir(directory):
            return Result("PASS", "OpenCode directory", directory)
        return self.fail("OpenCode directory", f"{directory} is not a directory", "install")

    def opencode_directory(self) -> str:
        """OpenCode's configuration directory: $OPENCODE_CONFIG_DIR, else ~/.config/opencode."""
        return os.environ.get("OPENCODE_CONFIG_DIR") or str(self.home / ".config" / "opencode")

    def opencode_resolved(self) -> list[Result]:
        """OpenCode's own resolution of the installed configuration: `opencode debug config
        --standalone` (`opencode_config`) and `opencode debug agents --standalone`
        (`opencode_agents`). Both are a SKIP where the profile does not load, where `[setup]` does
        not choose `opencode`, or where `opencode` is not on the PATH. The two commands run with
        XDG_DATA_HOME, XDG_STATE_HOME and XDG_CACHE_HOME set to one new temporary directory, which
        is removed after them: OpenCode writes its log below XDG_DATA_HOME, and a session's sandbox
        refuses the default place. XDG_CONFIG_HOME and OPENCODE_CONFIG_DIR pass unchanged, so
        OpenCode reads the installed configuration."""
        names = ("OpenCode config", "OpenCode agents")
        if self.profile is None:
            return [Result("SKIP", name, "the profile does not load") for name in names]
        if "opencode" not in self.profile.setup.frontends:
            return [Result("SKIP", name, "[setup] does not choose opencode") for name in names]
        opencode = shutil.which("opencode")
        if opencode is None:
            return [Result("SKIP", name, "opencode is not on the PATH") for name in names]
        with opencode_scratch() as xdg:
            config = run([opencode, "debug", "config", "--standalone"], extra=xdg)
            agents = run([opencode, "debug", "agents", "--standalone"], extra=xdg)
        return [
            self.opencode_config(cast("tuple[int | str, str, str] | None", config)),
            self.opencode_agents(
                cast("tuple[int | str, str, str] | None", agents),
                pathlib.Path(self.opencode_directory()) / "agents",
            ),
        ]

    def opencode_config(self, r: tuple[int | str, str, str] | None) -> Result:
        """The run `r` of `opencode debug config --standalone`: a PASS when it exits 0 and prints a
        JSON list in which the document of opencode.jsonc holds a permission rule of effect deny,
        else a FAIL."""
        name, command = "OpenCode config", "opencode debug config --standalone"
        if r is None or r[0] != 0:
            return self.fail(name, said(command, r), "install")
        try:
            documents = jsonio.loads(r[1], where=command, top=list)
        except HarnessError as e:
            return self.fail(name, f"no JSON list on stdout: {e}", "install")
        jsonc = next(
            (
                d
                for d in documents
                if isinstance(d, dict)
                and isinstance(path := d.get("path"), str)
                and pathlib.PurePath(path).name == "opencode.jsonc"
            ),
            None,
        )
        if jsonc is None:
            return self.fail(name, f"{command} prints no document of opencode.jsonc", "install")
        info = jsonc.get("info")
        rules = permission_rules(info.get("permissions") if isinstance(info, dict) else None)
        denies = sum(rule.get("effect") == "deny" for rule in rules)
        if not denies:
            return self.fail(
                name,
                f"{jsonc.get('path')}: no rule of effect deny among its {len(rules)} permission rules",
                "install",
            )
        return Result(
            "PASS", name, f"{len(rules)} permission rules, {denies} of them deny, in {jsonc.get('path')}"
        )

    def opencode_agents(self, r: tuple[int | str, str, str] | None, agents_dir: pathlib.Path) -> Result:
        """The run `r` of `opencode debug agents --standalone`: a PASS when it exits 0, prints a
        JSON list with an agent whose `id` is the stem of each `*.md` of `agents_dir`, and in no
        agent a rule of effect allow and action `shell` or `*` follows its first rule of action
        `shell` and effect deny, else a FAIL. OpenCode takes the last rule that matches, so such
        an allow can mask the deny."""
        name, command = "OpenCode agents", "opencode debug agents --standalone"
        if r is None or r[0] != 0:
            return self.fail(name, said(command, r), "install")
        try:
            values = jsonio.loads(r[1], where=command, top=list)
        except HarnessError as e:
            return self.fail(name, f"no JSON list on stdout: {e}", "install")
        agents = [a for a in values if isinstance(a, dict)]
        ids = {i for a in agents if isinstance(i := a.get("id"), str)}
        files = sorted(agents_dir.glob("*.md"))
        missing = next((f for f in files if f.stem not in ids), None)
        if missing is not None:
            return self.fail(name, f"no agent of id {missing.stem!r} for {missing}", "install")
        for agent in agents:
            rules = permission_rules(agent.get("permissions"))
            deny = next(
                (
                    k
                    for k, rule in enumerate(rules)
                    if rule.get("action") == "shell" and rule.get("effect") == "deny"
                ),
                None,
            )
            if deny is None:
                continue
            for k, rule in enumerate(rules[deny + 1 :], deny + 1):
                if rule.get("effect") == "allow" and rule.get("action") in ("shell", "*"):
                    return self.fail(
                        name,
                        f"agent {agent.get('id')!r}: rule {k} ({rule.get('action')} "
                        f"{rule.get('resource')!r}, allow) comes after its first shell deny, rule {deny} "
                        f"({rules[deny].get('resource')!r}), and OpenCode takes the last rule that matches",
                        "install",
                    )
        return Result(
            "PASS", name, f"{len(agents)} agents, one for each of the {len(files)} files of {agents_dir}"
        )

    def omp_overlay(self) -> Result:
        """oh-my-pi's overlay, which carries its layer's settings, as OpenCode's directory carries
        its layer: a SKIP where `[setup]` does not choose `omp`, else a FAIL when neither the
        environment nor the agent directory's `.env` sets `PI_CONFIG_FILES` to a list that names
        it (the oh-my-pi adapter's overlay_warning); a `.env` that cannot be read is `refused`."""
        name = "oh-my-pi overlay"
        if self.profile is not None and "omp" not in self.profile.setup.frontends:
            return Result("SKIP", name, "[setup] does not choose omp")
        omp = frontends.adapter("omp")
        agent = cast("pathlib.Path", omp.agent_dir())
        overlay = agent / cast("str", omp.OVERLAY)
        warned = cast("list[tuple[str, ...]]", omp.overlay_warning(agent))
        if not warned:
            return Result("PASS", name, f"PI_CONFIG_FILES names {overlay}")
        detail = " ".join(line.strip() for line in warned[0][:2])
        if "cannot be checked" in warned[0][0]:
            return self.refused(name, detail, "install")
        return self.fail(name, detail, "install")

    def install(self):
        """The dry run of `harness install`: its count, and a WARN for each warning, with every line
        of it (`indented`); then the layers of the frontends that `[setup]` does not choose
        (`unchosen`)."""
        if self.profile is None:
            return [Result("SKIP", "install", "the profile does not load")]
        options = [
            o
            for flag, value in (("--profile", self.args.profile), ("--models", self.args.models))
            if value
            for o in (flag, value)
        ]
        r = run(HARNESS + options + ["install"], INSTALL_TIMEOUT)
        # The program of HARNESS is this interpreter, which exists: `run` gives no None.
        code, out, err = cast("tuple[int | str, str, str]", r)
        count = re.search(r"^(\d+) change\(s\) to make\.$", out, re.M)
        if code == 0 and count and count.group(1) == "0":
            result = Result("PASS", "install", "0 change(s) to make")
        elif code == 1 and count:
            result = self.fail("install", f"{count.group(1)} change(s) to make", "install")
        else:
            result = self.fail("install", f"the dry run exits {code}: {last(err) or last(out)}", "install")
        # A warning is its `WARNING: ` line and each line after it that `install.warn` indents.
        warnings = re.findall(r"^WARNING: (.*(?:\n {9}.*)*)$", out, re.M)
        return (
            [result]
            + [Result("WARN", f"install warning {n}", indented(w)) for n, w in enumerate(warnings, 1)]
            + self.unchosen(self.profile)
        )

    def unchosen(self, profile: profile_module.Profile) -> list[Result]:
        """A WARN for each frontend that `[setup]` of `profile`, the loaded profile, does not
        choose and whose layer is on disk: one file or more that its plan would install exists at
        its destination. OpenCode, oh-my-pi and Antigravity are planned alone, as `harness install`
        plans them; the Claude Code layer's files are the Claude Code adapter's `copies`, its
        settings.json, its claudex settings.json and its stamp, which need no read below ~/.claude.
        OpenCode without its directory has no layer on disk and is not planned. A plan that refuses
        is a WARN that names the frontend and the refusal. The lines of a plan are not printed, and
        nothing is written or removed."""
        args = argparse.Namespace(
            profile=self.args.profile, models=self.args.models, force=False, apply=False
        )
        out: list[Result] = []
        for name in frontends.FRONTENDS:
            if name in profile.setup.frontends:
                continue
            if name == "opencode" and not frontends.adapter(name).destination().is_dir():
                continue
            ctx = types.SimpleNamespace(
                args=args,
                profile=profile,
                models=profile_module.models_path(args),
                agents=sources.AGENTS,
                plans={},
            )
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    if name == "claude":
                        claude = frontends.adapter(name)
                        home = pathlib.Path.home()
                        root = home / ".claude"
                        made = cast("types.SimpleNamespace", claude.copies(ctx))
                        destinations = [root / "settings.json", root / install.STAMP]
                        claudex = cast("str | None", getattr(claude, "CLAUDEX", None))
                        if claudex:
                            destinations.append(home / claudex / "settings.json")
                        destinations += [f[0] for f in cast("list[tuple[pathlib.Path, ...]]", made.files)]
                    else:
                        frontends.planned(ctx, (name,))
                        plan = cast("types.SimpleNamespace", ctx.plans[name])
                        destinations = [f[0] for f in cast("list[tuple[pathlib.Path, ...]]", plan.files)]
            except HarnessError as e:
                out.append(
                    Result(
                        "WARN",
                        f"{name} layer",
                        f"[setup] does not choose {name}, and its plan refuses, so whether its layer "
                        f"is installed is not known: {e}",
                    )
                )
                continue
            found = sum(1 for dst in destinations if dst.exists())
            if found:
                out.append(
                    Result(
                        "WARN",
                        f"{name} layer",
                        f"{found} file(s) of its layer are installed, and [setup] does not choose "
                        f"{name}: harness install leaves them; remove them by hand, or choose {name}",
                    )
                )
        return out

    # The jobs.

    def jobs(self):
        kaimon = self.home / ".julia" / "bin" / "kaimon"
        installed = os.path.isfile(kaimon) and os.access(kaimon, os.X_OK)
        out = [
            Result("PASS", "Kaimon", str(kaimon))
            if installed
            else Result(
                "WARN",
                "Kaimon",
                f"{kaimon} is not an executable file: the agents have no Julia session, and "
                "the update job stops",
            )
        ]
        if self.linux:
            out.append(self.linger())
            ask = self.systemd()
        elif self.system != "Darwin":
            return out
        elif self.profile is None:
            skip = "the profile, which names launchd_prefix, does not load"
            return (
                out
                + [
                    Result("SKIP", name, skip)
                    for name in (
                        "kaimon job",
                        "julia-update job",
                        "autocommit job",
                        "~/.claude repository",
                        "worktree-sweep job",
                    )
                ]
                + [self.token(installed)]
            )
        else:
            ask = self.launchd(self.profile.launchd_prefix)
        for name, job, topic in (
            ("kaimon job", "kaimon", "kaimon job"),
            ("julia-update job", "julia-update", "update job"),
        ):
            if not installed:
                out.append(Result("SKIP", name, "Kaimon is not installed"))
                continue
            answer, detail = ask(job)
            out.append(
                Result("PASS", name, detail)
                if answer == "yes"
                else self.refused(name, detail, topic)
                if answer == "none"
                else self.fail(name, detail, topic)
            )
        answer, detail = ask("claude-autocommit")
        if answer == "yes":
            out += [Result("PASS", "autocommit job", detail), self.repository()]
        elif answer == "no":
            out += [
                Result("SKIP", "autocommit job", f"{detail}: the job is not enabled"),
                Result("SKIP", "~/.claude repository", "the autocommit job is not enabled"),
            ]
        else:
            out += [
                self.refused("autocommit job", detail, "autocommit")
                if answer == "none"
                else self.fail("autocommit job", detail, "autocommit"),
                Result("SKIP", "~/.claude repository", "cannot tell whether the autocommit job is enabled"),
            ]
        answer, detail = ask("worktree-sweep")
        out.append(
            Result("PASS", "worktree-sweep job", detail)
            if answer == "yes"
            else self.refused("worktree-sweep job", detail, "worktree-sweep")
            if answer == "none"
            else self.fail("worktree-sweep job", detail, "worktree-sweep")
        )
        return out + [self.token(installed)]

    # The `ask(job)` of a service manager gives (answer, detail) for the job `kaimon`,
    # `julia-update`, `claude-autocommit` or `worktree-sweep`: answer "yes" when the job runs or is
    # loaded, "no" when it does not, "missing" when the manager's command is not found, and "none"
    # when the command gives no answer.

    def systemd(self):
        """The status query of the systemd user units: `is-active` of kaimon.service, and the list
        of the timers for the other three jobs, which it reads once."""
        systemctl = shutil.which("systemctl")
        timers = []

        def ask(job):
            if systemctl is None:
                return "missing", "systemctl not found"
            if job == "kaimon":
                r = run([systemctl, "--user", "is-active", "kaimon.service"])
                state = first(r[1]) if r else ""
                if state in STATES:
                    return ("yes" if state == "active" else "no"), f"kaimon.service {state}"
                return "none", said("systemctl", r)
            if not timers:
                timers.append(run([systemctl, "--user", "list-timers", "--no-pager"]))
            r = timers[0]
            if r is None or r[0] != 0:
                return "none", said("systemctl", r)
            listed = {word for line in r[1].splitlines() for word in line.split()}
            unit = f"{job}.timer"
            return ("yes", f"{unit} listed") if unit in listed else ("no", f"{unit} is not listed")

        return ask

    def launchd(self, prefix: str) -> Callable[[str], tuple[str, str]]:
        """The `ask` of launchd: `launchctl list` of the job's label."""
        launchctl = shutil.which("launchctl")

        def ask(job):
            label = f"{prefix}.{job}"
            if launchctl is None:
                return "missing", "launchctl not found"
            r = run([launchctl, "list", label])
            if r is not None and r[0] == 0:
                return "yes", f"{label} loaded"
            if r is not None and "Could not find service" in r[2]:
                return "no", f"{label} is not loaded"
            return "none", said("launchctl", r)

        return ask

    def linger(self):
        loginctl = shutil.which("loginctl")
        if loginctl is None:
            return self.fail("linger", "loginctl not found", "kaimon job")
        r = run([loginctl, "show-user", pwd.getpwuid(os.getuid()).pw_name, "-p", "Linger"])
        m = re.search(r"^Linger=(yes|no)$", r[1], re.M) if r else None
        if m is None:
            return self.refused("linger", said("loginctl", r), "kaimon job")
        if m.group(1) == "no":
            return self.fail("linger", "Linger=no: the jobs stop at your last logout", "kaimon job")
        return Result("PASS", "linger", "Linger=yes")

    def repository(self):
        """`~/.claude` as the top of its own git repository, with an `origin`; its URL is not
        printed."""
        claude = self.home / ".claude"
        git = shutil.which("git")
        if git is None:
            return self.fail("~/.claude repository", "git not found", "autocommit")
        r = run([git, "-C", str(claude), "rev-parse", "--show-toplevel"])
        top = r[1].strip() if r and r[0] == 0 else None
        if top is None:
            return self.fail("~/.claude repository", f"{claude} is not a git repository", "autocommit")
        if os.path.realpath(top) != os.path.realpath(claude):
            return self.fail(
                "~/.claude repository",
                f"{claude} is inside the repository {top}, not the top of its own",
                "autocommit",
            )
        r = run([git, "-C", str(claude), "remote", "get-url", "origin"])
        if r is None or r[0] != 0:
            return self.fail("~/.claude repository", f"{claude} has no remote origin", "autocommit")
        return Result("PASS", "~/.claude repository", f"{claude}, with an origin")

    def token(self, kaimon):
        """The token file of the Kaimon entry of OpenCode, oh-my-pi and Antigravity: its existence,
        mode and size, never its content. Antigravity is installed when ~/.gemini is a directory, as
        its adapter decides."""
        if not kaimon:
            return Result("SKIP", "Kaimon token", "Kaimon is not installed")
        if (
            shutil.which("opencode") is None
            and shutil.which("omp") is None
            and not (self.home / ".gemini").is_dir()
        ):
            return Result(
                "SKIP",
                "Kaimon token",
                "neither OpenCode, oh-my-pi nor Antigravity is installed, and only they read it",
            )
        path = self.home / ".config" / "kaimon" / "auth-token"
        try:
            st = os.stat(path)
        except FileNotFoundError:
            return self.fail("Kaimon token", f"{path} does not exist", "token")
        except PermissionError as e:
            return self.refused("Kaimon token", f"cannot read the mode of {path}: {e.strerror}", "token")
        mode = stat.S_IMODE(st.st_mode)
        if not stat.S_ISREG(st.st_mode):
            return self.fail("Kaimon token", f"{path} is not a file", "token")
        if mode != 0o600:
            return self.fail("Kaimon token", f"{path} has mode {mode:o}, not 600", "token")
        if st.st_size == 0:
            return self.fail("Kaimon token", f"{path} is empty", "token")
        return Result("PASS", "Kaimon token", f"{path}, mode 600, {st.st_size} bytes")

    # The slow checks.

    def full(self):
        if not self.args.full:
            return [
                Result("SKIP", "harness test", "run with --full"),
                Result("SKIP", "Revise", "run with --full"),
            ]
        # The program of HARNESS is this interpreter, which exists: `run` gives no None.
        code, out, err = cast("tuple[int | str, str, str]", run([*HARNESS, "test"], TEST_TIMEOUT))
        m = SUMMARY.fullmatch(last(out))
        if code == 0 and m and m.group(2) == "0":
            test = Result("PASS", "harness test", last(out))
        else:
            test = self.fail("harness test", f"exits {code}: {last(out) or last(err)}", "test")
        julia = shutil.which("julia")
        if julia is None:
            return [test, self.fail("Revise", "julia not found", "tools")]
        r = run([julia, "-e", "using Revise"], REVISE_TIMEOUT)
        if r is not None and r[0] == 0:
            return [test, Result("PASS", "Revise", f"julia -e 'using Revise' loads it ({julia})")]
        return [
            test,
            Result(
                "WARN",
                "Revise",
                f"julia -e 'using Revise' exits {r[0] if r else 127}: "
                f"{last(r[2]) or last(r[1]) if r else ''}",
            ),
        ]


def indented(warning: str) -> str:
    """The detail of an install warning: its first line, and each further line below it without
    the 9 spaces of `install.warn`, indented to the column where `run_checks` prints the detail."""
    first, *rest = warning.splitlines()
    column = " " * (4 + 2 + WIDTH + 2)
    return "\n".join([first.strip(), *((column + line[9:]).rstrip() for line in rest)])


@contextlib.contextmanager
def opencode_scratch() -> Generator[dict[str, str]]:
    """XDG_DATA_HOME, XDG_STATE_HOME and XDG_CACHE_HOME set to one new temporary directory, which
    is removed afterwards: OpenCode writes its log below XDG_DATA_HOME, and a session's sandbox
    refuses the default place."""
    with tempfile.TemporaryDirectory(prefix="harness-doctor-opencode-") as scratch:
        yield dict.fromkeys(("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"), scratch)


def permission_rules(value: jsonio.JsonValue) -> list[dict[str, jsonio.JsonValue]]:
    """The rules of an OpenCode `permissions` list, each a JSON object; nothing for another
    value."""
    return [rule for rule in value if isinstance(rule, dict)] if isinstance(value, list) else []


def numbers_of(version: str):
    """The three integers of the first version in `version`."""
    # Each caller passes a text that VERSION has matched.
    return numbers(cast("re.Match[str]", VERSION.search(version)).group(0))


def read(path):
    """The text of `path`, or None when it does not exist or cannot be read."""
    try:
        return pathlib.Path(path).read_text()
    except OSError, UnicodeDecodeError:
        return None


# The sections of a run, in order.
SECTIONS = ["machine", "tools", "profile_checks", "install", "jobs", "full"]


def run_checks(args: argparse.Namespace, sections: Sequence[str] = SECTIONS) -> list[Result]:
    """Print one line for each check of `sections`, as it finishes; the Results."""
    doctor = Doctor(args)
    results: list[Result] = []
    for section in sections:
        for r in cast("Sequence[Result]", getattr(doctor, section)()):
            print(f"{r.status:<4}  {r.name:<{WIDTH}}  {r.detail}", flush=True)
            results.append(r)
    return results


def cmd_doctor(args: argparse.Namespace) -> int:
    results = run_checks(args)
    counts = {s: sum(r.status == s for r in results) for s in ("PASS", "WARN", "FAIL", "SKIP")}
    print("\n" + ", ".join(f"{n} {s}" for s, n in counts.items()))
    return 1 if counts["FAIL"] else 0


def register(sub):
    p = sub.add_parser(
        "doctor",
        help="check the setup of this machine, read-only; a session's sandbox makes some checks "
        "SKIP, so run it in a plain terminal",
        description="Check this machine's setup, read-only: one line per check, PASS, WARN, FAIL or "
        "SKIP; exit 1 when one fails. A session's sandbox refuses some of the commands, "
        "and those checks are SKIP: run it in a plain terminal for the real verdict.",
    )
    p.add_argument(
        "--full",
        action="store_true",
        help="also run `harness test` and `julia -e 'using Revise'`, which take minutes",
    )
    p.set_defaults(run=cmd_doctor)
