"""`harness setup`: the tools, the frontends and the harness's own steps of a machine, in one run.

    harness setup              # ask in a terminal, show the plan, run it after y/N
    harness setup --yes        # read [setup] of the profile, ask nothing, run the plan
    harness setup --dry-run    # print every command of the plan, change nothing
    harness test setup         # the cases in tests/harness/setup.py

A machine needs Python 3.14, uv, git, the clone and, on macOS, Homebrew before it. In a terminal,
`setup` creates the profile from examples/profile.toml when there is none, asking only for the
keys of REQUIRED, the keys with no default, with the example's value as the answer to an empty
line; a list is items separated by commas or a TOML list (`list_answer`). It asks for the
frontends and the components from a checkbox list in curses (`checkboxes`) where standard input
and standard output are both a terminal (`picker_for`), else from a numbered list (`pick`), which
is also the fallback of the checkbox list where `TERM` is unset, empty or `dumb`, where curses is
missing or cannot set up the terminal, and where the window is too small; and for `develop`, y/N.
With the component
`jobs` and a profile without `claude_remote`, it then asks for that URL (`ask_remote`), an empty
line for none. Before each question it prints the question's explanation of EXPLAINED.
It then shows the plan and runs it after y/N; a step of that plan, after the clone of ~/.claude
alone, writes the answers into
`[setup]` of the profile (`with_setup`), `develop` only where it is true, and a `claude_remote`
answer as the profile's first line (`with_remote`). `--yes` reads `[setup]`,
or the defaults of a profile without it, asks nothing and never writes the profile; without a
profile it exits 2. Without a terminal on stdin and without `--yes` it exits 2 and names
`--yes`. `--dry-run`, alone or with `--yes`, prints the plan and changes nothing. Missing model
tables are copied from examples/models.toml. `with_setup` writes only a table under its own
header line, and checks its edit with tomllib: a `setup` of the profile that it cannot write in
place, such as an inline table or dotted keys, exits 2 and names the table to write.

The plan (`plan`), in this order: with the `jobs` component and a `claude_remote`, `git clone` of
it into a ~/.claude that holds no `.git` (`cloned`), before any step that may write below
~/.claude; the writes of the profile and the model tables; the directories that
`harness install` needs (the tree instructions, each `repository_roots` entry, and the OpenCode
directory with `opencode`); the packages; the pinned releases; the vendor installers; with any
frontend, srt from the lockfile of sandbox/srt/ (`srt_step`, `install_srt`);
`harness install --apply`, `git config core.hooksPath .githooks` in the clone,
`harness trust --apply` with the `claude` frontend once Claude Code has written `~/.claude.json`
(before that, the step by hand), the jobs with the `jobs` component, without the autocommit job
where the profile has no `claude_remote`, and on macOS with the Seatbelt profile of the Kaimon and
julia-update jobs written into ~/.config/research-harness/sandbox/ before each one's plist
(`jobsandbox.py`), and the `ps` shim of the Kaimon job into its `shims/` before Kaimon's plist,
and on Linux first the sandbox check of `harness doctor`, which ends the run with exit 2 and one
line when `bwrap` cannot make a sandbox, then `jobbox`, `julia-update-server`, the `bwrap`
arguments of both jobs and their directories and pins before the units, the Kaimon token with
the `julia` component, which with the jobs waits up to TOKEN_READS s for the key of the server
that they start, and `harness doctor`. A tool of
TOOLS belongs to every machine or to one component or frontend. A tool that is installed and meets
its minimum is skipped; a tool with no minimum is met by any version, and one whose version cannot
be read counts as below its minimum. On macOS a missing tool that Homebrew has goes into one
`brew install` line, and so does one below its minimum that Homebrew does not list as installed
(`brew list`); one that it lists goes into one `brew upgrade` line. On Ubuntu each package whose
apt candidate meets the tool's minimum goes into one `sudo apt-get install -y` line; an apt-cache
that fails exits 2. Without sudo, or with `sudo -n true` refused, that step prints the line for an
administrator and the run stops there. A tool that apt does not meet installs from its pinned
release of setup/tools.toml (`load_pins`) into ~/.local/bin, after a check of the archive's
sha256; a mismatch installs nothing. The release of Node.js is a whole tree (TREES): it unpacks
into ~/.local/share/research-harness/node/<version>/, and node, npm and npx in ~/.local/bin link
into it (`install_tree`). Otherwise the vendor's installer runs, where one runs
unattended: the OpenCode installer only when `opencode` is not on the PATH, with
`--no-modify-path`, and the juliaup installer only when `juliaup` is not on the PATH. Julia below
its minimum runs `juliaup update`. After a Homebrew line or `juliaup update` for a tool below its
minimum, the tool's version is read again (`rechecked`): one still below it fails the step, with
the fix for Julia, the default channel of juliaup, and otherwise with the path of the copy that
comes first on the PATH. What runs no installer is a line under "by hand", and so are, with the
`lean` component and no Lake project at `lean_project`, the Lean 4 project (`lean_by_hand`), with
the jobs on Linux, the line that turns on lingering, unless `loginctl show-user` reads `Linger=yes`
(`lingers`), and the one `export PATH=…` line of the directories of EXTRA_PATH that the choice
puts programs into and that the PATH that `setup` started with lacks (`missing_path`). In a
terminal, without `--yes`, with zsh as the login shell and a ~/.zshrc that is no symlink, `setup`
asks y/N to append that line to ~/.zshrc, after the comment PATH_COMMENT; a yes makes it a step of
the plan, which appends nothing where ~/.zshrc holds the line already. srt runs `npm ci
--ignore-scripts` on a copy of sandbox/srt/ and moves the tree into
~/.local/share/research-harness/srt/<version>/, linked as ~/.local/bin/srt, with a node of
SRT_NODE or later; the plan skips it where that tree holds the shipped lockfile and is linked. An
unknown system, a Linux that is not Ubuntu and an unknown architecture exit 2 and name it.

The run goes step by step. A failed step prints its output and exits 2; a second run plans again
and starts from the first step, and each step skips what is already done. After the last step
come the lines by hand, then `harness doctor`: its report ends the run, and the run exits with its
status, 1 when it reports a FAIL; any other status of doctor is a failed step. Every lookup and
every child process uses the PATH of the machine with the directories of EXTRA_PATH first, so that
a tool that a step installs there is found by the next step.
"""

import argparse
import dataclasses
import hashlib
import http.client
import io
import json
import os
import pathlib
import platform
import pwd
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from typing import IO, Protocol, cast, override

from . import REPO, HarnessError, fmt, frontends, jobsandbox, jsonio
from . import doctor as doctor_module
from . import profile as profile_module
from .fsutil import write_private

PINS = REPO / "setup" / "tools.toml"
MODELS = REPO / "examples" / "models.toml"
# Seconds: a version query, an apt-cache query, a loginctl query and a download; and every command
# of a step.
TIMEOUT, INSTALL_TIMEOUT = 60, 3600
# The architectures of each system, as `platform.machine()` names them.
SYSTEMS = {"Darwin": ("arm64", "x86_64"), "Linux": ("x86_64", "aarch64")}
LINUX = ("Linux",)
# The directories below the home directory where an installer puts its program.
EXTRA_PATH = (".local/bin", ".juliaup/bin", ".julia/bin", ".elan/bin", ".opencode/bin")
# The start of the line by hand that holds the `export PATH=…` line of `missing_path`.
PATH_BY_HAND = "add to your shell startup file: "
# The comment line above the `export PATH=…` line that `setup` appends to ~/.zshrc.
PATH_COMMENT = "# The directories of the tools that harness setup installs"
# The most reads of Kaimon's config.json, one second apart, while the token step waits for its key.
TOKEN_READS = 60
VERSION = re.compile(r"\d+(?:\.\d+)+")
CANDIDATE = re.compile(r"^\s*Candidate:\s*(\S+)", re.MULTILINE)
SHA256 = re.compile(r"[0-9a-f]{64}")
# The header of the `[setup]` table, and a key of it, bare or quoted.
HEADER = re.compile(r"""\s*\[\s*(["']?)setup\1\s*\]\s*(?:#.*)?""")
KEY = re.compile(r"""\s*(["']?)(frontends|components|develop)\1\s*=""")
# The one redirect that a download of a pinned release follows, as bin/harness's download does.
REDIRECT = ("https", "release-assets.githubusercontent.com")
# The tools whose pinned release is a whole tree, a .tar.xz: {name: the programs of the tree's bin/
# that ~/.local/bin links}. npm runs from the tree, beside the binary.
TREES = {"Node.js": ("node", "npm", "npx")}
# The directory below the home directory that holds each tree, in `<command>/<version>/`.
TREE_ROOT = pathlib.PurePath(".local", "share", "research-harness")
# The npm package of the sandbox runtime srt, for the settings files of the frontends: the directory
# of its package.json and package-lock.json, the package, the arguments of npm, and the Node.js that
# the package's `engines.node` asks for, since `npm ci` only warns below it.
SRT = REPO / "sandbox" / "srt"
SRT_FILES = ("package.json", "package-lock.json")
SRT_PACKAGE = "@anthropic-ai/sandbox-runtime"
NPM_CI = ("ci", "--ignore-scripts", "--no-audit", "--no-fund")
SRT_NODE = "22.12.0"
# RTK's filter trust store on Linux, below the home directory, which `harness doctor` checks.
RTK_TRUST = doctor_module.RTK_TRUST
# A trust store that trusts no filter, which RTK parses; it warns on an empty file.
RTK_TRUST_EMPTY = '{"version":1,"trusted":{}}\n'
# oh-my-pi's settings file on Linux, below the home directory, which `harness doctor` checks.
OMP_CONFIG = doctor_module.OMP_CONFIG
# A settings file with no setting: an empty YAML mapping.
OMP_CONFIG_EMPTY = "{}\n"
# The prefix of npm's error lines, the key words of the lines that npm writes before the summary of
# an error, and the start of the last line, which names npm's log file.
NPM_ERROR = "npm error"
NPM_KEYS = ("code ", "syscall ", "errno ", "file ", "path ", "dest ")
NPM_LOG = "A complete log of this run can be found in:"
DOCTOR = "harness doctor"
JOBS = ("kaimon", "julia-update", "claude-autocommit", "worktree-sweep")
# The directory below the home directory of the Seatbelt profiles of the jobs of jobsandbox.JOBS,
# which the plists name, and of their `bwrap` arguments, which jobbox reads; no session can write
# below ~/.config.
SANDBOX = ".config/research-harness/sandbox"
# The directory below the home directory that kaimon's plist puts first on the job's PATH, and the
# shim that the run installs there, as a path of the clone.
SHIMS = jobsandbox.SHIMS.removeprefix("~/")
PS_SHIM = jobsandbox.PS_SHIM.relative_to(REPO)
# The launcher of the jobs of jobsandbox.JOBS on Linux, as a path of the clone.
JOBBOX = jobsandbox.JOBBOX.relative_to(REPO)
# The server phase of the julia-update job on Linux, which its unit runs outside bwrap as its
# ExecStopPost, as a path of the clone.
UPDATE_SERVER = jobsandbox.UPDATE_SERVER.relative_to(REPO)
# The arguments of the sandbox check of `harness doctor`, which `bwrap` must pass before any job
# starts under it.
BWRAP_CHECK = ("--ro-bind", "/", "/", "--dev", "/dev", "--unshare-user", "--unshare-pid", "true")
# The kernel setting through which AppArmor refuses user namespaces, which `bwrap` needs, on Ubuntu
# 23.10 and later.
APPARMOR_USERNS = "kernel.apparmor_restrict_unprivileged_userns"
# The directory below the home directory that POCL_CACHE_DIR of kaimon's plist and unit names:
# Kaimon's profile lets the job write below ~/.cache/kaimon and not PoCL's default ~/.cache/pocl.
POCL_CACHE = ".cache/kaimon/pocl"
UNITS = (
    "kaimon.service",
    "julia-update.service",
    "julia-update.timer",
    "claude-autocommit.service",
    "claude-autocommit.timer",
    "worktree-sweep.service",
    "worktree-sweep.timer",
)
ENABLED = ("kaimon.service", "julia-update.timer", "claude-autocommit.timer", "worktree-sweep.timer")

JULIAUP = "curl -fsSL https://install.julialang.org | sh -s -- --yes"
CLAUDE = "curl -fsSL https://claude.ai/install.sh | bash"
OPENCODE = "curl -fsSL https://opencode.ai/v2/install | bash -s -- --no-modify-path"
OMP = "curl -fsSL https://omp.sh/install | sh -s -- --binary"
FATOU = "curl --proto '=https' --tlsv1.2 -sSf https://fatou.dev/install | sh"
KAIMON = """julia -e 'using Pkg; Pkg.Apps.add("Kaimon")'"""
ELAN = "curl -fsSL https://elan.lean-lang.org/elan-init.sh | sh -s -- -y"
LEAN_LSP_MCP = "uv tool install lean-lsp-mcp"

type Ask = Callable[[str], str]
# A list question, `pick` or `checkboxes`: (what, the names, the current names, the asker) to the
# chosen names.
type Picker = Callable[[str, Sequence[str], Sequence[str], Ask], tuple[str, ...]]
# A step's action: None when it succeeds, else the text that says why it failed.
type Action = Callable[[], str | None]
# The action of `harness doctor`: its status, 0 or 1, or the text that says why the step failed.
type Doctor = Callable[[], int | str]


@dataclasses.dataclass(frozen=True, slots=True)
class Tool:
    """A tool that `setup` installs: `name` as dependencies.md and setup/tools.toml name it,
    `command` on the PATH (or `marker` below the home directory), `need` the component or frontend
    that needs it ("" for every machine), `version` the arguments that print its version (none
    where any version meets it), the Homebrew `brew` formula, the Ubuntu `apt` packages (the first
    one's candidate counts), the vendor's `installer` and the `upgrade` line below its minimum, the
    line that names the fix (`stuck`) when the tool is still below its minimum after that line, the
    tool whose installer brings it (`comes_with`), the `systems` it runs on, and the line that
    `by_hand` prints where nothing installs it."""

    name: str
    command: str = ""
    need: str = ""
    version: tuple[str, ...] = ()
    brew: str = ""
    apt: tuple[str, ...] = ()
    installer: str = ""
    upgrade: str = ""
    stuck: str = ""
    comes_with: str = ""
    marker: str = ""
    systems: tuple[str, ...] = ("Darwin", "Linux")
    by_hand: str = ""


TOOLS = (
    Tool("git", "git", brew="git", apt=("git",)),
    Tool("gh", "gh", brew="gh", apt=("gh",)),
    Tool("Node.js", "node", version=("--version",), brew="node", apt=("nodejs", "npm")),
    Tool("shellcheck", "shellcheck", brew="shellcheck", apt=("shellcheck",)),
    Tool("actionlint", "actionlint", version=("--version",), brew="actionlint", apt=("actionlint",)),
    Tool("gitleaks", "gitleaks", version=("version",), brew="gitleaks", apt=("gitleaks",)),
    Tool("curl", "curl", apt=("curl",), systems=LINUX),
    Tool("bubblewrap", "bwrap", apt=("bubblewrap",), systems=LINUX),
    Tool("socat", "socat", apt=("socat",), systems=LINUX),
    Tool("ripgrep", "rg", apt=("ripgrep",), systems=LINUX),
    Tool("lsof", "lsof", apt=("lsof",), systems=LINUX),
    Tool("juliaup", "juliaup", need="julia", installer=JULIAUP),
    Tool(
        "Julia",
        "julia",
        need="julia",
        version=("--version",),
        installer="juliaup add release",
        upgrade="juliaup update",
        stuck="juliaup update keeps the default channel of juliaup: run "
        "`juliaup add release && juliaup default release`, then harness setup again",
        comes_with="juliaup",
    ),
    Tool("fatou", "fatou", need="julia", version=("--version",), brew="jolars/tap/fatou", installer=FATOU),
    Tool("Kaimon", "kaimon", need="julia", installer=KAIMON),
    Tool("elan", "elan", need="lean", brew="elan-init", installer=ELAN),
    Tool("lean-lsp-mcp", need="lean", installer=LEAN_LSP_MCP, marker=".local/bin/lean-lsp-mcp"),
    Tool("RTK", "rtk", need="rtk", brew="rtk"),
    Tool("jq", "jq", need="jq", brew="jq", apt=("jq",)),
    Tool("chezmoi", "chezmoi", need="dotfiles", brew="chezmoi", apt=("chezmoi",)),
    Tool("Claude Code", "claude", need="claude", installer=CLAUDE),
    Tool("OpenCode", "opencode", need="opencode", brew="anomalyco/tap/opencode-v2", installer=OPENCODE),
    Tool("oh-my-pi", "omp", need="omp", brew="can1357/tap/omp", installer=OMP),
    Tool(
        "Antigravity",
        need="antigravity",
        marker=".gemini",
        by_hand="install the Antigravity desktop app from https://antigravity.google/ and start it once, "
        "then run harness install --apply",
    ),
)


@dataclasses.dataclass(frozen=True, slots=True)
class Release:
    """A pinned release of setup/tools.toml: the archive at `url`, with its `sha256`."""

    version: str
    url: str
    sha256: str


@dataclasses.dataclass(frozen=True, slots=True)
class Pins:
    """setup/tools.toml: the minimum of each tool, and its releases by `<system>-<architecture>`."""

    minimum: Mapping[str, tuple[str, ...]]
    releases: Mapping[str, Mapping[str, Release]]


@dataclasses.dataclass(frozen=True, slots=True)
class Machine:
    """The machine that `setup` plans for: `system` and `arch` as `platform` names them, the
    `distro` of /etc/os-release on Linux, the `home` directory, the environment `env` of every
    child process (its PATH that of every lookup), the harness `clone`, the command that runs
    `harness`, the `path` that `setup` started with, before the directories of EXTRA_PATH, the
    user's `login_shell`, and the `sleep` of the token step's wait."""

    system: str
    arch: str
    distro: str
    home: pathlib.Path
    env: Mapping[str, str]
    clone: pathlib.Path
    harness: tuple[str, ...]
    path: str = ""
    login_shell: str = ""
    sleep: Callable[[float], None] = time.sleep

    def which(self, command: str) -> str | None:
        return shutil.which(command, path=self.env.get("PATH", ""))


@dataclasses.dataclass(frozen=True, slots=True)
class Options:
    """The options of one run: `yes`, `dry_run`, and the profile and model tables it uses."""

    yes: bool
    dry_run: bool
    profile: pathlib.Path
    models: pathlib.Path


@dataclasses.dataclass(frozen=True, slots=True)
class Step:
    """One step of the plan: the command line that it shows, and its action."""

    show: str
    action: Action


@dataclasses.dataclass(slots=True)
class Plan:
    """The steps in their order, the lines that the user does by hand, `harness doctor`, which
    comes after both, and the `export PATH=…` line of the directories that the PATH lacks, "" when
    it lacks none. `head` counts the steps before which `setup` puts the writes of the profile and
    the model tables: the clone of ~/.claude, or none."""

    doctor: Doctor
    steps: list[Step] = dataclasses.field(default_factory=list[Step])
    by_hand: list[str] = dataclasses.field(default_factory=list[str])
    path_line: str = ""
    head: int = 0


# --------------------------------------------------------------------- the pinned releases ----


def load_pins(path: pathlib.Path = PINS) -> Pins:
    """setup/tools.toml at `path`. A file that is not TOML, a minimum that is not a list of
    versions, and a release without its version, an https `url` and a sha256 of 64 lowercase
    hexadecimal digits exit 2, naming the file and the key."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise HarnessError(f"{path} cannot be read: {e}") from None
    minimum: dict[str, tuple[str, ...]] = {}
    for name, value in table(data.get("minimum", {}), path, "minimum").items():
        items = cast("list[object]", value) if isinstance(value, list) else []
        versions = tuple(v for v in items if isinstance(v, str) and VERSION.fullmatch(v))
        if not versions or len(versions) != len(items):
            raise HarnessError(f"{path}: minimum.{name} is {value!r}, not a list of versions")
        minimum[name] = versions
    releases: dict[str, dict[str, Release]] = {}
    for name, value in table(data.get("release", {}), path, "release").items():
        tool = table(value, path, f"release.{name}")
        version = tool.get("version")
        if not isinstance(version, str):
            raise HarnessError(f"{path}: release.{name} has no version")
        releases[name] = {}
        for key, entry in tool.items():
            if key == "version":
                continue
            where = f"release.{name}.{key}"
            fields = table(entry, path, where)
            url, digest = fields.get("url"), fields.get("sha256")
            if not isinstance(url, str) or not url.startswith("https://"):
                raise HarnessError(f"{path}: {where} has no https url")
            if not isinstance(digest, str) or not SHA256.fullmatch(digest):
                raise HarnessError(f"{path}: {where} has no sha256 of 64 lowercase hexadecimal digits")
            releases[name][key] = Release(version, url, digest)
    return Pins(minimum, releases)


def table(value: object, path: pathlib.Path, where: str) -> dict[str, object]:
    """`value`, the TOML table `where` of the file at `path`; anything else exits 2."""
    if not isinstance(value, dict):
        raise HarnessError(f"{path}: {where} is not a table")
    return cast("dict[str, object]", value)


# ------------------------------------------------------------------------- the versions ----


def numbers(version: str) -> tuple[int, ...]:
    """The dotted `version` as integers, padded with zeros to three."""
    parts = tuple(int(n) for n in version.split("."))
    return parts + (0,) * (3 - len(parts))


def meets(version: str, minimums: Sequence[str]) -> bool:
    """Whether `version` is at or above the last of `minimums`, or at or above an earlier one of
    the same major release; with no minimums, any version meets them."""
    if not minimums:
        return True
    have, floors = numbers(version), [numbers(m) for m in minimums]
    return have >= floors[-1] or any(have[0] == f[0] and have >= f for f in floors[:-1])


def installed_version(machine: Machine, program: str, arguments: tuple[str, ...]) -> str | None:
    """The first dotted version in the output of `program arguments`, or None."""
    try:
        p = subprocess.run(
            [program, *arguments],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=dict(machine.env),
            timeout=TIMEOUT,
            check=False,
        )
    except OSError, subprocess.TimeoutExpired:
        return None
    m = VERSION.search(p.stdout + p.stderr)
    return m.group(0) if m else None


def candidate(machine: Machine, package: str) -> str | None:
    """The version of the apt candidate of `package`, without its epoch and revision, or None
    when apt-cache knows no candidate. An apt-cache that is missing, cannot start, takes too long
    or exits non-zero exits 2, naming it and its error."""
    program = machine.which("apt-cache")
    if program is None:
        raise HarnessError("apt-cache is not on the PATH; Ubuntu has it in the package apt")
    try:
        p = subprocess.run(
            [program, "policy", package],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=dict(machine.env),
            timeout=TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise HarnessError(f"cannot run apt-cache policy {package}: {e}") from None
    if p.returncode != 0:
        error = "; ".join(line.strip() for line in p.stderr.splitlines() if line.strip())
        raise HarnessError(f"apt-cache policy {package} exits {p.returncode}: {error}")
    m = CANDIDATE.search(p.stdout)
    if not m:
        return None
    # The first dotted number: `(none)` has none, an epoch, `1:`, has no dot, and the revision
    # follows a `-`.
    version = VERSION.search(m.group(1))
    return version.group(0) if version else None


def state(machine: Machine, tool: Tool, minimum: Sequence[str]) -> str:
    """`ok` when `tool` is installed and meets `minimum`, `below` when it is installed below it,
    `missing` otherwise."""
    if tool.marker:
        return "ok" if (machine.home / tool.marker).exists() else "missing"
    program = machine.which(tool.command)
    if program is None:
        return "missing"
    if not tool.version or not minimum:
        return "ok"
    version = installed_version(machine, program, tool.version)
    return "ok" if version is not None and meets(version, minimum) else "below"


# ---------------------------------------------------------------------------- the plan ----


def checked_machine(machine: Machine) -> None:
    """Exit 2, naming it, on a system other than macOS and Ubuntu, or an unknown architecture."""
    if machine.system not in SYSTEMS:
        raise HarnessError(f"the system {machine.system!r} is not macOS or Ubuntu; nothing is installed")
    if machine.system == "Linux" and machine.distro != "ubuntu":
        raise HarnessError(f"the Linux {machine.distro!r} is not Ubuntu; nothing is installed")
    if machine.arch not in SYSTEMS[machine.system]:
        raise HarnessError(
            f"the architecture {machine.arch!r} is not one of {', '.join(SYSTEMS[machine.system])} "
            f"on {machine.system}; nothing is installed"
        )


def chosen(choice: profile_module.Setup, system: str) -> list[Tool]:
    """The tools that `choice` needs, in the order of TOOLS, that run on `system`."""
    names = {"", *choice.frontends, *choice.components}
    return [t for t in TOOLS if t.need in names and system in t.systems]


def plan(
    machine: Machine,
    choice: profile_module.Setup,
    loaded: profile_module.Profile,
    options: Options,
    pins: Pins,
) -> Plan:
    """The plan of `setup` for `choice` on `machine`, with the profile `loaded`; see the module."""
    checked_machine(machine)
    env = {
        **machine.env,
        "RESEARCH_HARNESS_PROFILE": str(options.profile),
        "RESEARCH_HARNESS_MODELS": str(options.models),
    }
    result = Plan(doctor(machine, env))
    # The clone runs first, while a clean ~/.claude is still missing or empty: a later step, such
    # as a vendor installer, may write below it.
    claude = machine.home / ".claude"
    url = loaded.claude_remote
    if "jobs" in choice.components and url and not (claude / ".git").exists():
        result.steps.append(Step(f"git clone {url} {claude}", lambda: cloned(machine, url, claude)))
    result.head = len(result.steps)
    directories_step(machine, choice, loaded, result)
    tools = [(t, state(machine, t, pins.minimum.get(t.name, ()))) for t in chosen(choice, machine.system)]
    needed = [(t, s) for t, s in tools if s != "ok"]
    if machine.system == "Darwin":
        installers = homebrew_steps(machine, needed, pins, result)
    else:
        installers = ubuntu_steps(machine, needed, pins, result)
    installing = {t.name for t, s in installers if s == "missing"}
    for tool, s in installers:
        if s == "missing" and tool.comes_with in installing:
            continue
        if s == "below" and tool.upgrade:
            action = rechecked(machine, shell(machine, tool.upgrade), [tool], pins)
            result.steps.append(Step(tool.upgrade, action))
        else:
            result.steps.append(Step(tool.installer, shell(machine, tool.installer)))
    if missing := missing_path(machine, choice):
        result.path_line = 'export PATH="' + "".join(f"$HOME/{d}:" for d in missing) + '$PATH"'
        result.by_hand.append(PATH_BY_HAND + result.path_line)
    srt_step(machine, choice, result)
    rtk_trust_step(machine, choice, result)
    omp_config_step(machine, choice, result)
    harness_steps(machine, choice, loaded, env, result)
    return result


def missing_path(machine: Machine, choice: profile_module.Setup) -> list[str]:
    """The directories of EXTRA_PATH, in their order, that `choice` puts programs into and that
    the PATH that `setup` started with (`machine.path`) lacks: ~/.local/bin on every machine,
    ~/.juliaup/bin and ~/.julia/bin with `julia`, ~/.elan/bin with `lean` on Linux (Homebrew
    installs `elan-init` on macOS), and ~/.opencode/bin with `opencode` on Linux, where the
    OpenCode installer runs; Homebrew installs OpenCode on macOS."""
    used = {
        ".local/bin": True,
        ".juliaup/bin": "julia" in choice.components,
        ".julia/bin": "julia" in choice.components,
        ".elan/bin": "lean" in choice.components and machine.system == "Linux",
        ".opencode/bin": "opencode" in choice.frontends and machine.system == "Linux",
    }
    have = {p.rstrip("/") for p in machine.path.split(os.pathsep) if p}
    return [d for d in EXTRA_PATH if used[d] and str(machine.home / d) not in have]


def directories_step(
    machine: Machine, choice: profile_module.Setup, loaded: profile_module.Profile, result: Plan
) -> None:
    """One step that creates the directories that `harness install` needs and that are missing."""
    wanted = [pathlib.Path(loaded.tree_agents), *(pathlib.Path(r) for r in loaded.repository_roots)]
    if "opencode" in choice.frontends:
        wanted.append(
            pathlib.Path(machine.env.get("OPENCODE_CONFIG_DIR") or machine.home / ".config" / "opencode")
        )
    missing = [d for d in wanted if not d.is_dir()]
    if missing:

        def make() -> str | None:
            try:
                for d in missing:
                    d.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                return f"cannot create {e.filename}: {e.strerror}"
            return None

        result.steps.append(Step("mkdir -p " + " ".join(str(d) for d in missing), make))


def homebrew_steps(
    machine: Machine, needed: list[tuple[Tool, str]], pins: Pins, result: Plan
) -> list[tuple[Tool, str]]:
    """The Homebrew steps of the tools `needed` on macOS; the tools left for their installers. A
    tool below its minimum upgrades through Homebrew when Homebrew lists its formula as installed,
    and is installed by Homebrew otherwise; after either line its version is read again."""
    formulas = [(t, s) for t, s in needed if t.brew]
    if formulas:
        brew = machine.which("brew")
        if brew is None:
            raise HarnessError("brew is not on the PATH: install Homebrew first, from https://brew.sh")
        below = [t for t, s in formulas if s == "below"]
        upgrade = [t for t in below if listed(machine, brew, t.brew)]
        install = [t for t, _ in formulas if t not in upgrade]
        for verb, tools in (("install", install), ("upgrade", upgrade)):
            if tools:
                names = [t.brew for t in tools]
                action = rechecked(
                    machine, command(machine, [brew, verb, *names]), [t for t in tools if t in below], pins
                )
                result.steps.append(Step(f"brew {verb} {' '.join(names)}", action))
    rest = [(t, s) for t, s in needed if not t.brew]
    return route_rest(rest, result)


def listed(machine: Machine, brew: str, formula: str) -> bool:
    """Whether Homebrew lists `formula` as installed: `brew list <formula>` exits 0."""
    try:
        p = subprocess.run(
            [brew, "list", formula],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=dict(machine.env),
            timeout=TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise HarnessError(f"cannot run brew list {formula}: {e}") from None
    return p.returncode == 0


def rechecked(machine: Machine, action: Action, tools: Sequence[Tool], pins: Pins) -> Action:
    """`action`, then the version of each of `tools` read again: a tool that is still below its
    minimum fails the step, with its `stuck` line, or else with the path of the copy that comes
    first on the PATH."""

    def run() -> str | None:
        if (failure := action()) is not None:
            return failure
        lines = [
            tool.stuck
            or f"{tool.name} at {machine.which(tool.command)} is still below its minimum "
            f"{' or '.join(pins.minimum.get(tool.name, ()))}: this copy comes first on the PATH; remove it, "
            "or put the Homebrew copy before it, then run harness setup again"
            for tool in tools
            if state(machine, tool, pins.minimum.get(tool.name, ())) == "below"
        ]
        return "\n".join(lines) or None

    return run


def ubuntu_steps(
    machine: Machine, needed: list[tuple[Tool, str]], pins: Pins, result: Plan
) -> list[tuple[Tool, str]]:
    """The apt line and the pinned releases of the tools `needed` on Ubuntu; the tools left for
    their installers."""
    packages: list[str] = []
    releases: list[Step] = []
    rest: list[tuple[Tool, str]] = []
    key = f"linux-{machine.arch}"
    for tool, s in needed:
        version = candidate(machine, tool.apt[0]) if tool.apt else None
        release = pins.releases.get(tool.name, {}).get(key)
        if version is not None and meets(version, pins.minimum.get(tool.name, ())):
            packages.extend(tool.apt)
        elif release is not None and tool.name in TREES:
            programs = TREES[tool.name]
            releases.append(
                Step(
                    f"install {tool.command} {release.version} from {release.url} into "
                    f"~/{TREE_ROOT / tool.command / release.version}, linked as "
                    f"{', '.join(programs)} in ~/.local/bin, if its sha256 is {release.sha256}",
                    lambda program=tool.command, p=programs, r=release: install_tree(machine, program, p, r),
                )
            )
        elif release is not None:
            releases.append(
                Step(
                    f"install {tool.command} {release.version} from {release.url} into ~/.local/bin, "
                    f"if its sha256 is {release.sha256}",
                    lambda program=tool.command, r=release: install_release(machine, program, r),
                )
            )
        else:
            rest.append((tool, s))
    # The apt line comes first, so that a stop for sudo comes before any other install.
    if packages:
        line = "sudo apt-get install -y " + " ".join(packages)
        result.steps.append(Step(line, apt(machine, packages, line)))
    result.steps.extend(releases)
    return route_rest(rest, result)


def route_rest(rest: list[tuple[Tool, str]], result: Plan) -> list[tuple[Tool, str]]:
    """The tools of `rest` that an installer installs; each other one is a line by hand."""
    installers: list[tuple[Tool, str]] = []
    for tool, s in rest:
        if tool.installer:
            installers.append((tool, s))
        else:
            result.by_hand.append(tool.by_hand or f"install {tool.name}: no package, release or installer")
    return installers


def srt_step(machine: Machine, choice: profile_module.Setup, result: Plan) -> None:
    """With any frontend chosen, the step that installs srt from the package and lockfile of SRT
    (`install_srt`), unless the tree of that lockfile is in place (`srt_installed`). It finds npm
    and node when it runs, so that a Node.js that an earlier step installs serves it."""
    if not any(f in frontends.FRONTENDS for f in choice.frontends):
        return
    version = srt_version()
    if srt_installed(machine.home, version):
        return
    result.steps.append(
        Step(
            f"npm {' '.join(NPM_CI)} with {SRT / 'package-lock.json'} into "
            f"~/{TREE_ROOT / 'srt' / version}, linked as srt in ~/.local/bin, "
            f"with Node.js {SRT_NODE} or later",
            lambda: install_srt(machine, version),
        )
    )


def rtk_trust_step(machine: Machine, choice: profile_module.Setup, result: Plan) -> None:
    """On Linux, with any frontend chosen, the step that creates RTK_TRUST with RTK_TRUST_EMPTY and
    mode 600, and each missing directory above it below the home directory with mode 700, unless it
    exists. That store trusts no filter, as a missing one does."""
    if machine.system == "Darwin" or not any(f in frontends.FRONTENDS for f in choice.frontends):
        return
    # Through a temporary name: a failed write leaves no empty store, on which RTK warns.
    missing_file_step(machine, RTK_TRUST, RTK_TRUST_EMPTY, "a trust store with no filter", result)


def omp_config_step(machine: Machine, choice: profile_module.Setup, result: Plan) -> None:
    """On Linux, with omp chosen, the step that creates OMP_CONFIG with OMP_CONFIG_EMPTY and mode
    600, and each missing directory above it below the home directory with mode 700, unless it
    exists. oh-my-pi reads no setting from it, as from a missing one."""
    if machine.system == "Darwin" or "omp" not in choice.frontends:
        return
    missing_file_step(machine, OMP_CONFIG, OMP_CONFIG_EMPTY, "oh-my-pi's settings with no setting", result)


def missing_file_step(machine: Machine, path: pathlib.PurePath, text: str, what: str, result: Plan) -> None:
    """The step that creates `path` below the home directory with `text`, mode 600, through a
    temporary name, and each missing directory above it below the home directory with mode 700,
    unless something exists at `path`, also a link."""
    target = machine.home / path
    if target.exists(follow_symlinks=False):
        return

    def make() -> str | None:
        try:
            for d in reversed(target.parents):
                if d.is_relative_to(machine.home) and not d.exists():
                    d.mkdir(mode=0o700)
        except OSError as e:
            return f"cannot create {e.filename}: {e.strerror}"
        try:
            write_private(target, text.encode("utf-8"))
        except HarnessError as e:
            return str(e)
        return None

    result.steps.append(Step(f"create {target}, {what}, mode 600, each new directory mode 700", make))


def srt_version(source: pathlib.Path = SRT) -> str:
    """The version of srt that the package.json of `source` names, an exact version; anything else
    exits 2, naming the file and the value."""
    path = source / "package.json"
    dependencies = jsonio.load(path).get("dependencies")
    value = (
        cast("dict[str, object]", dependencies).get(SRT_PACKAGE) if isinstance(dependencies, dict) else None
    )
    if not isinstance(value, str) or not VERSION.fullmatch(value):
        raise HarnessError(f"{path}: dependencies.{SRT_PACKAGE} is {value!r}, not an exact version")
    return value


def srt_installed(home: pathlib.Path, version: str) -> bool:
    """Whether srt/<version>/ below the tree root holds the bytes of the lockfile of SRT and
    node_modules/.bin/srt, and ~/.local/bin/srt is a link to that program."""
    target = home / TREE_ROOT / "srt" / version
    program = target / "node_modules" / ".bin" / "srt"
    link = home / ".local" / "bin" / "srt"
    try:
        same = (target / "package-lock.json").read_bytes() == (SRT / "package-lock.json").read_bytes()
        return same and program.exists() and link.is_symlink() and link.readlink() == program
    except OSError:
        return False


def harness_steps(
    machine: Machine,
    choice: profile_module.Setup,
    loaded: profile_module.Profile,
    env: Mapping[str, str],
    result: Plan,
) -> None:
    """The steps after the installs, in their order, up to `harness doctor`, which the plan holds
    apart; each harness step runs with `env`."""
    steps = result.steps
    jobs = "jobs" in choice.components
    steps.append(
        Step("harness install --apply", command(machine, [*machine.harness, "install", "--apply"], env))
    )
    git = machine.which("git") or "git"
    steps.append(
        Step(
            f"git -C {machine.clone} config core.hooksPath .githooks",
            command(machine, [git, "-C", str(machine.clone), "config", "core.hooksPath", ".githooks"]),
        )
    )
    if "claude" in choice.frontends:
        steps.append(Step("harness trust --apply", trust(machine, env)))
    if jobs:
        job_steps(machine, loaded, env, result)
    if "julia" in choice.components:
        # With the jobs, the job steps start the Kaimon server, which writes its key a moment later.
        reads = TOKEN_READS if jobs else 1
        wait = f", reading it once a second for up to {TOKEN_READS} s until it holds a key" if jobs else ""
        steps.append(
            Step(
                "write ~/.config/kaimon/auth-token, mode 600, from the first key of "
                f"~/.config/kaimon/config.json, when that file exists and the token does not{wait}",
                lambda: kaimon_token(machine.home, reads, machine.sleep),
            )
        )
    lean_by_hand(choice, loaded, result)


def lean_by_hand(
    choice: profile_module.Setup,
    loaded: profile_module.Profile,
    result: Plan,
) -> None:
    """With the `lean` component, emit a line by hand when `lean_project` is unset or lacks a Lake
    project file (`lakefile.toml` or `lakefile.lean`)."""
    if "lean" not in choice.components:
        return
    if not loaded.lean_project:
        result.by_hand.append(
            "the Lean 4 project and lean-lsp MCP server: create or clone your Lean 4 project, "
            "run `lake exe cache get && lake build`, set lean_project in the profile to its path, "
            "then run harness install --apply"
        )
        return
    project = pathlib.Path(loaded.lean_project)
    if not ((project / "lakefile.toml").is_file() or (project / "lakefile.lean").is_file()):
        result.by_hand.append(
            f"the Lean 4 project at {loaded.lean_project}: create or clone the Lake project there "
            "and run `lake exe cache get && lake build` so lean-lsp can start"
        )


def trust(machine: Machine, env: Mapping[str, str]) -> Action:
    """`harness trust --apply`, once Claude Code has written ~/.claude.json at its first start;
    before that, the step by hand. The harness never writes a state file that Claude Code has not
    made, and an untrusted root costs a dialog, not a refusal."""
    run = command(machine, [*machine.harness, "trust", "--apply"], env)

    def act() -> str | None:
        state = machine.home / ".claude.json"
        if not state.exists():
            print(f"{state} does not exist yet: start claude once, then run harness trust --apply")
            return None
        return run()

    return act


def job_steps(machine: Machine, loaded: profile_module.Profile, env: Mapping[str, str], result: Plan) -> None:
    """The jobs, as the dotfiles kit's services step does them: the two copies in ~/.local/bin,
    then the launch agents or the systemd user units, rendered and loaded; on macOS each job of
    jobsandbox.JOBS has its Seatbelt profile rendered into SANDBOX before its plist, and the Kaimon
    job has the `ps` shim installed into SHIMS, mode 755, before its profile. On Linux the sandbox
    check of `bwrap` (`bwrap_check`) comes before every other job step, and JOBBOX and
    UPDATE_SERVER, mode 755, the `bwrap` arguments of each job of jobsandbox.JOBS in SANDBOX and
    the directories and files of `linux_dirs_step` come before the first unit, which starts its
    program through JOBBOX. On both
    systems one
    step creates POCL_CACHE, the directory of POCL_CACHE_DIR in Kaimon's plist and unit, before
    the Kaimon job is loaded. Without a `claude_remote`, no launch agent or unit of the autocommit
    job is rendered or loaded, because launchd loads every plist of ~/Library/LaunchAgents at the
    next login; a line by hand names the key."""
    autocommit = bool(loaded.claude_remote)
    if not autocommit:
        result.by_hand.append(
            "the autocommit job of ~/.claude: set claude_remote in the profile to the URL of your "
            "~/.claude repository, then run harness setup again"
        )
    local = machine.home / ".local" / "bin"
    if machine.system != "Darwin":
        result.steps.append(Step(f"bwrap {' '.join(BWRAP_CHECK)}", bwrap_check(machine)))
    for source, mode in (("launchagents/claude-autocommit", 0o755), ("scripts/julia-update.jl", 0o644)):
        target = local / pathlib.PurePath(source).name
        result.steps.append(
            Step(
                f"install -m {mode:o} {machine.clone / source} {target}",
                lambda s=machine.clone / source, t=target, m=mode: copy(s, t, m),
            )
        )
    if machine.system == "Darwin":
        if not loaded.launchd_prefix:
            raise HarnessError(
                "the profile has no launchd_prefix, which the labels of the launch agents need"
            )
        agents = machine.home / "Library" / "LaunchAgents"
        for job in (j for j in JOBS if autocommit or j != "claude-autocommit"):
            label = f"{loaded.launchd_prefix}.{job}"
            plist = agents / f"{label}.plist"
            if job == "kaimon":
                result.steps.append(pocl_step(machine))
                # The `ps` of the directory that kaimon's plist puts first on the job's PATH, in
                # place before the load.
                shim = machine.home / SHIMS / PS_SHIM.name
                result.steps.append(
                    Step(
                        f"install -m 755 {machine.clone / PS_SHIM} {shim}",
                        lambda t=shim: copy(machine.clone / PS_SHIM, t, 0o755),
                    )
                )
            if job in jobsandbox.JOBS:
                # The plist starts the job under this profile, so it is in place before the load.
                sb = machine.home / SANDBOX / f"{job}.sb"
                result.steps.append(
                    Step(
                        f"harness render sandbox/{job}.sb > {sb}",
                        lambda j=job, t=sb: render(machine, f"sandbox/{j}.sb", t, env),
                    )
                )
            result.steps.append(
                Step(
                    f"harness render launchagents/{job}.plist > {plist}",
                    lambda j=job, p=plist: render(machine, f"launchagents/{j}.plist", p, env),
                )
            )
            result.steps.append(
                Step(
                    f"launchctl bootout gui/{os.getuid()}/{label}, when loaded; "
                    f"launchctl bootstrap gui/{os.getuid()} {plist}",
                    lambda j=job, lab=label, p=plist: load_agent(machine, j, lab, p),
                )
            )
        return
    result.steps.extend(bwrap_steps(machine, loaded, env))
    units = machine.home / ".config" / "systemd" / "user"
    for unit in (u for u in UNITS if autocommit or not u.startswith("claude-autocommit.")):
        result.steps.append(
            Step(
                f"harness render systemd/{unit} > {units / unit}",
                lambda u=unit: render(machine, f"systemd/{u}", units / u, env),
            )
        )
    result.steps.append(pocl_step(machine))
    systemctl = machine.which("systemctl") or "systemctl"
    enabled = [u for u in ENABLED if autocommit or not u.startswith("claude-autocommit.")]
    for words in (["daemon-reload"], ["enable", "--now", *enabled], ["restart", *enabled]):
        result.steps.append(
            Step(f"systemctl --user {' '.join(words)}", command(machine, [systemctl, "--user", *words]))
        )
    if not lingers(machine):
        result.by_hand.append('keep the jobs running after logout: sudo loginctl enable-linger "$USER"')


def bwrap_steps(machine: Machine, loaded: profile_module.Profile, env: Mapping[str, str]) -> list[Step]:
    """The job steps of Linux before the first unit: JOBBOX and UPDATE_SERVER into ~/.local/bin,
    mode 755, the `bwrap` arguments of each job of jobsandbox.JOBS into SANDBOX, and the
    directories and files of `linux_dirs_step`. The units start the jobs through jobbox, which
    reads their arguments, and julia-update's unit runs UPDATE_SERVER after it."""
    local = machine.home / ".local" / "bin"
    steps = [
        Step(
            f"install -m 755 {machine.clone / source} {local / source.name}",
            lambda s=machine.clone / source, t=local / source.name: copy(s, t, 0o755),
        )
        for source in (JOBBOX, UPDATE_SERVER)
    ]
    for job in jobsandbox.JOBS:
        target = machine.home / SANDBOX / f"{job}.bwrap"
        steps.append(
            Step(
                f"harness render sandbox/{job}.bwrap > {target}",
                lambda j=job, t=target: render(machine, f"sandbox/{j}.bwrap", t, env),
            )
        )
    steps.append(linux_dirs_step(machine, pathlib.Path(loaded.harness)))
    return steps


def bwrap_check(machine: Machine) -> Action:
    """The action of the sandbox check of `harness doctor`: `bwrap` with BWRAP_CHECK must exit 0.
    A bwrap that is not on the PATH, cannot start or exits otherwise raises HarnessError, so the
    run ends with exit 2 and one line before any job changes: the jobs start under `bwrap` or not
    at all."""

    def run() -> str | None:
        bwrap = machine.which("bwrap")
        if bwrap is None:
            raise HarnessError(
                "no bwrap on the PATH, under which the Kaimon and julia-update jobs start: install "
                f"bubblewrap, and where AppArmor refuses user namespaces, give {APPARMOR_USERNS} the "
                "value 0 or give bwrap an AppArmor profile, then run harness setup again"
            )
        try:
            p = subprocess.run(
                [bwrap, *BWRAP_CHECK],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                env=dict(machine.env),
                timeout=TIMEOUT,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as e:
            cause = f"cannot run {bwrap}: {e}"
        else:
            if p.returncode == 0:
                return None
            said = " ".join(p.stderr.split())
            cause = f"exit {p.returncode}{': ' + said if said else ''}"
        raise HarnessError(
            f"bwrap cannot make a sandbox ({cause}), so no job starts under it: where AppArmor refuses "
            f"user namespaces, set {APPARMOR_USERNS}=0 or give bwrap an AppArmor profile, then run "
            "harness setup again"
        )

    return run


def linux_dirs_step(machine: Machine, harness: pathlib.Path) -> Step:
    """The step that creates, below the home directory, each directory of `jobsandbox.linux_dirs`
    of the jobs that does not exist, one directory at a time, each that it creates with mode 700,
    and then each file of `jobsandbox.linux_files` that does not exist, empty with mode 600: a
    missing write deny or pin would stop `bwrap` at the job's start, and a missing `linux_write`
    directory would leave its writes in the job's empty home."""

    def make() -> str | None:
        policy = jobsandbox.load(machine.clone / "sandbox" / "daemon.toml")
        try:
            for job in jobsandbox.JOBS:
                dirs = jobsandbox.linux_dirs(policy, job, machine.home, harness)
                files = jobsandbox.linux_files(policy, job, machine.home, harness)
                above = [p for f in files for p in reversed(f.parents)]
                for d in (*(p for t in dirs for p in (*reversed(t.parents), t)), *above):
                    if d.is_relative_to(machine.home) and not d.exists():
                        d.mkdir(mode=0o700)
                for f in files:
                    if f.is_relative_to(machine.home) and not f.exists():
                        f.touch(mode=0o600, exist_ok=False)
        except OSError as e:
            return f"cannot create {e.filename}: {e.strerror}"
        return None

    return Step(
        "mkdir each write deny, linux_write directory and pin of the jobs that is missing, each new "
        "directory mode 700 and each new file mode 600",
        make,
    )


def pocl_step(machine: Machine) -> Step:
    """The step that creates POCL_CACHE below the home directory, one directory at a time, each
    directory that it creates with mode 700 and each that exists as it is."""
    target = machine.home / POCL_CACHE

    def make() -> str | None:
        d = machine.home
        try:
            for part in pathlib.PurePath(POCL_CACHE).parts:
                d /= part
                d.mkdir(mode=0o700, exist_ok=True)
        except OSError as e:
            return f"cannot create {e.filename}: {e.strerror}"
        return None

    return Step(f"mkdir -p {target}, each new directory mode 700", make)


def lingers(machine: Machine) -> bool:
    """Whether `loginctl show-user <user> -p Linger` exits 0 and prints the line `Linger=yes`. A
    loginctl that is missing, fails, runs out of time or prints no `Linger=` line counts as no, so
    that the plan prints the lingering line; so does a uid with no user name, as in a container
    whose uid has no `passwd` entry."""
    loginctl = machine.which("loginctl")
    if loginctl is None:
        return False
    try:
        user = pwd.getpwuid(os.getuid()).pw_name
    except KeyError:
        return False
    try:
        p = subprocess.run(
            [loginctl, "show-user", user, "-p", "Linger"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=dict(machine.env),
            timeout=TIMEOUT,
            check=False,
        )
    except OSError, subprocess.TimeoutExpired:
        return False
    return p.returncode == 0 and re.search(r"^Linger=yes$", p.stdout, re.MULTILINE) is not None


# --------------------------------------------------------------------------- the actions ----


def command(machine: Machine, argv: Sequence[str], env: Mapping[str, str] | None = None) -> Action:
    """The action that runs `argv` with `env`, the machine's by default."""

    def run() -> str | None:
        try:
            p = subprocess.run(
                list(argv),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                env=dict(env if env is not None else machine.env),
                timeout=INSTALL_TIMEOUT,
                check=False,
            )
        except OSError as e:
            return f"cannot start {argv[0]}: {e.strerror or e}"
        except subprocess.TimeoutExpired:
            return f"no end after {INSTALL_TIMEOUT} s"
        if p.returncode != 0:
            return f"{p.stdout}{p.stderr}exit {p.returncode}"
        return None

    return run


def doctor(machine: Machine, env: Mapping[str, str]) -> Doctor:
    """The action that runs `harness doctor` with `env` and prints its report: doctor's status
    when it is 0 or 1 (a FAIL); any other status, or a doctor that cannot start, fails the step."""

    def run() -> int | str:
        try:
            p = subprocess.run(
                [*machine.harness, "doctor"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                env=dict(env),
                timeout=INSTALL_TIMEOUT,
                check=False,
            )
        except OSError as e:
            return f"cannot start harness doctor: {e.strerror or e}"
        except subprocess.TimeoutExpired:
            return f"no end after {INSTALL_TIMEOUT} s"
        print(p.stdout + p.stderr, end="")
        return p.returncode if p.returncode in {0, 1} else f"exit {p.returncode}"

    return run


def shell(machine: Machine, line: str) -> Action:
    """The action that runs the shell line `line`."""
    return command(machine, ["/bin/sh", "-c", line])


def apt(machine: Machine, packages: Sequence[str], line: str) -> Action:
    """The action of the apt line: without sudo, or with `sudo -n true` refused, it prints the line
    for an administrator and fails."""

    def run() -> str | None:
        sudo = machine.which("sudo")
        refused = sudo is None or command(machine, [sudo, "-n", "true"])() is not None
        if sudo is None or refused:
            return (
                "sudo cannot run here without a password. Run `sudo -v` first, or ask an administrator "
                f"to run this line, then run harness setup again:\n  {line}\n"
            )
        return command(machine, [sudo, "-n", "apt-get", "install", "-y", *packages])()

    return run


def install_release(
    machine: Machine, program: str, release: Release, *, redirect: tuple[str, str] = REDIRECT
) -> str | None:
    """Download `release`, following one redirect to `redirect`, a scheme and a host, and no other,
    check its sha256, and install its `program` into ~/.local/bin."""
    data = checked_download(release, redirect)
    if isinstance(data, str):
        return data
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            member = tar.extractfile(program)
            body = member.read() if member else b""
    except (KeyError, OSError, tarfile.TarError) as e:
        return f"cannot read {program} from {release.url}: {e}"
    if not body:
        return f"{release.url} holds no file {program}"
    target = machine.home / ".local" / "bin" / program
    try:
        replaced(target, body, 0o755)
    except OSError as e:
        return f"cannot write {target}: {e.strerror}"
    return None


def checked_download(release: Release, redirect: tuple[str, str]) -> bytes | str:
    """The bytes of `release`, downloaded with one redirect to `redirect` and no other, when their
    sha256 is the pinned one; else the text that says why the step fails."""
    try:
        with urllib.request.build_opener(Redirects(redirect)).open(release.url, timeout=TIMEOUT) as response:
            data = cast("bytes", response.read())
    except (OSError, ValueError, http.client.HTTPException, HarnessError) as e:
        return f"cannot download {release.url}: {e}"
    got = hashlib.sha256(data).hexdigest()
    if got != release.sha256:
        return f"{release.url} has sha256 {got}, not the pinned {release.sha256}; nothing is installed"
    return data


def install_tree(
    machine: Machine,
    command: str,
    programs: Sequence[str],
    release: Release,
    *,
    redirect: tuple[str, str] = REDIRECT,
) -> str | None:
    """Download `release`, a .tar.xz with one top-level directory, check its sha256, unpack it whole
    with tarfile's `data` filter into ~/.local/share/research-harness/<command>/<version>/, link
    each of `programs` in ~/.local/bin to the tree's bin/, and remove the trees of other versions.
    The archive unpacks into a scratch directory beside <command>/ first: a download that fails, a
    sha256 that differs, an absolute member, a member that the filter refuses, a link that leaves
    the tree, a directory in ~/.local/bin of a program's name or a link that cannot be made writes
    nothing below <command>/ and nothing in ~/.local/bin. A link replaces a file of its name in
    ~/.local/bin, as `install_release` replaces its program."""
    data = checked_download(release, redirect)
    if isinstance(data, str):
        return data
    root = machine.home / TREE_ROOT
    base, target = root / command, root / command / release.version
    try:
        root.mkdir(parents=True, exist_ok=True)
        scratch = pathlib.Path(tempfile.mkdtemp(prefix=f".{command}-unpack-", dir=root))
    except OSError as e:
        return f"cannot create a directory below {root}: {e.strerror}"
    links = [machine.home / ".local" / "bin" / program for program in programs]
    parts = [link.with_name(link.name + ".part") for link in links]
    made: list[pathlib.Path] = []
    try:
        tree = unpacked_tree(data, release.url, scratch, programs)
        if isinstance(tree, str):
            return tree
        failure = made_links(links, parts, [target / "bin" / program for program in programs], made)
        if failure is not None:
            return failure
        try:
            base.mkdir(exist_ok=True)
            if target.exists():
                shutil.rmtree(target)
            tree.rename(target)
            for part, link in zip(parts, links, strict=True):
                part.replace(link)
            remove_others(base, release.version)
        except OSError as e:
            return f"cannot install the tree of {release.url} into {target}: {e.strerror or e}"
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
        for part in made:
            if part.is_symlink():
                part.unlink()
    return None


def unpacked_tree(
    data: bytes, url: str, scratch: pathlib.Path, programs: Sequence[str]
) -> pathlib.Path | str:
    """The one top-level directory of the .tar.xz `data` from `url`, unpacked with tarfile's `data`
    filter into `scratch`, when it holds bin/<program> for each of `programs` and no link in it
    leaves it; else the line that says why nothing is installed."""
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:xz") as tar:
            # On POSIX the data filter strips the leading / of an absolute member and unpacks it
            # inside the scratch directory, so the name check refuses it first.
            absolute = [info.name for info in tar.getmembers() if info.name.startswith("/")]
            if absolute:
                return f"{url} holds the absolute member {absolute[0]}; nothing is installed"
            tar.extractall(scratch, filter="data")
    except (OSError, tarfile.TarError) as e:
        return f"cannot unpack {url}: {e}; nothing is installed"
    tops = list(scratch.iterdir())
    tree = tops[0] if len(tops) == 1 else scratch
    missing = [p for p in programs if not (tree / "bin" / p).is_file()]
    if len(tops) != 1 or missing:
        wanted = ", ".join(f"bin/{p}" for p in programs)
        return f"{url} holds no top-level directory with {wanted}; nothing is installed"
    # The data filter keeps each link inside the scratch directory, the parent of the tree, and
    # writes its target in normal form, with `..` only at its start. A link stays inside the tree
    # after the tree moves to its version when its leading `..` climb no higher than the link's own
    # directory; the rule reads the target as written, so a target that climbs out and comes back
    # by the tree's top-level name is refused too.
    for path in tree.rglob("*"):
        if path.is_symlink():
            target = path.readlink().parts
            ups = next((i for i, part in enumerate(target) if part != ".."), len(target))
            if ups > len(path.relative_to(tree).parts) - 1:
                name = path.relative_to(scratch)
                return f"{url} holds the link {name}, which leaves the tree; nothing is installed"
    return tree


def made_links(
    links: Sequence[pathlib.Path],
    parts: Sequence[pathlib.Path],
    targets: Sequence[pathlib.Path],
    made: list[pathlib.Path],
) -> str | None:
    """Make each of `parts` a symbolic link to its entry of `targets`, beside its entry of `links`,
    which it replaces later, and append each link made to `made`; None, or the line that says why
    nothing is installed: a directory at a link, or a link that cannot be made. The links come
    before the tree moves, so that a failure here leaves the tree as it was, and the caller removes
    the links of `made`."""
    taken = [link for link in links if link.is_dir() and not link.is_symlink()]
    if taken:
        return f"{taken[0]} is a directory, not a link; nothing is installed"
    for part, target in zip(parts, targets, strict=True):
        try:
            part.parent.mkdir(parents=True, exist_ok=True)
            part.unlink(missing_ok=True)
            part.symlink_to(target)
            made.append(part)
        except OSError as e:
            return f"cannot make the link {part}: {e.strerror or e}; nothing is installed"
    return None


def install_srt(machine: Machine, version: str) -> str | None:
    """Install srt `version` from the package.json and package-lock.json of SRT: copy both into a
    scratch directory beside srt/ below the tree root, run `npm ci --ignore-scripts --no-audit
    --no-fund` there with the npm of the PATH, then move the directory to srt/<version>/, link
    ~/.local/bin/srt to its node_modules/.bin/srt, and remove the directories of other versions and
    the links below srt/, keeping any other file there. No npm, a node below SRT_NODE or without a
    version, an npm that fails or makes no program, and a directory at ~/.local/bin/srt write
    nothing below srt/ and leave ~/.local/bin as it was; the scratch directory goes in every case.
    A file at the link is replaced, as `install_tree` does."""
    npm = machine.which("npm")
    if npm is None:
        return (
            f"npm is not on the PATH: srt needs Node.js {SRT_NODE} or later with its npm; "
            "nothing is installed"
        )
    node = machine.which("node")
    found = installed_version(machine, node, ("--version",)) if node else None
    if found is None or not meets(found, (SRT_NODE,)):
        return (
            f"srt {version} needs Node.js {SRT_NODE} or later, and the node of the PATH is "
            f"{found or 'missing or prints no version'}; nothing is installed"
        )
    root = machine.home / TREE_ROOT
    base, target = root / "srt", root / "srt" / version
    try:
        root.mkdir(parents=True, exist_ok=True)
        scratch = pathlib.Path(tempfile.mkdtemp(prefix=".srt-install-", dir=root))
    except OSError as e:
        return f"cannot create a directory below {root}: {e.strerror}"
    link = machine.home / ".local" / "bin" / "srt"
    part = link.with_name("srt.part")
    made: list[pathlib.Path] = []
    try:
        # The links come after npm: a failed npm leaves ~/.local/bin as it was.
        failure = npm_ci(machine, npm, SRT, scratch) or made_links(
            [link], [part], [target / "node_modules" / ".bin" / "srt"], made
        )
        if failure is not None:
            return failure
        try:
            base.mkdir(exist_ok=True)
            if target.exists():
                shutil.rmtree(target)
            scratch.rename(target)
            part.replace(link)
            remove_others(base, version)
        except OSError as e:
            return f"cannot install srt {version} into {target}: {e.strerror or e}"
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
        for p in made:
            if p.is_symlink():
                p.unlink()
    return None


def remove_others(base: pathlib.Path, version: str) -> None:
    """Remove each link and each directory in `base` but `version`; a file there, such as the
    .DS_Store that Finder writes, stays."""
    for other in base.iterdir():
        if other.is_symlink():
            other.unlink()
        elif other.is_dir() and other.name != version:
            shutil.rmtree(other)


def npm_ci(machine: Machine, npm: str, source: pathlib.Path, scratch: pathlib.Path) -> str | None:
    """Copy the package files of `source` into `scratch` and run `npm ci` of NPM_CI there; None when
    npm exits 0 and made node_modules/.bin/srt, else the line that says why nothing is installed,
    with the cause that `npm_cause` reads from npm's stderr."""
    for name in SRT_FILES:
        try:
            shutil.copyfile(source / name, scratch / name)
        except OSError as e:
            return f"cannot copy {source / name} into {scratch}: {e.strerror or e}; nothing is installed"
    try:
        p = subprocess.run(
            [npm, *NPM_CI],
            cwd=scratch,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            env=dict(machine.env),
            timeout=INSTALL_TIMEOUT,
            check=False,
        )
    except OSError as e:
        return f"cannot run npm {' '.join(NPM_CI)} in {scratch}: {e.strerror or e}; nothing is installed"
    except subprocess.TimeoutExpired:
        return f"npm {' '.join(NPM_CI)} has no end after {INSTALL_TIMEOUT} s; nothing is installed"
    if p.returncode != 0:
        cause = npm_cause(p.stderr)
        said = f": {cause}" if cause else " with an empty stderr"
        return f"npm {' '.join(NPM_CI)} exits {p.returncode}{said}; nothing is installed"
    if not (scratch / "node_modules" / ".bin" / "srt").exists():
        return f"npm {' '.join(NPM_CI)} made no node_modules/.bin/srt; nothing is installed"
    return None


def npm_cause(stderr: str) -> str:
    """The cause of a failed npm in its stderr: the text of the `npm error code` line and the first
    `npm error` line of other text, joined with `; `. A bare `npm error` line, whose text is empty,
    is not read, and a line whose text starts with a key word of NPM_KEYS or is the log path is no
    such line; nor is an `npm warn` or `npm notice` line. With neither line, the last line of any
    kind that is not the log path, else the log path; "" for an empty stderr. npm writes its key
    lines first, then a summary and its detail, and the log path last."""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    errors = [line.removeprefix(NPM_ERROR).strip() for line in lines if line.startswith(f"{NPM_ERROR} ")]
    code = next((text for text in errors if text.startswith("code ")), "")
    summary = next((text for text in errors if not text.startswith((*NPM_KEYS, NPM_LOG))), "")
    if code or summary:
        return "; ".join(text for text in (code, summary) if text)
    rest = [line for line in lines if not line.removeprefix(NPM_ERROR).strip().startswith(NPM_LOG)]
    return (rest or lines or [""])[-1]


class Redirects(urllib.request.HTTPRedirectHandler):
    """A redirect handler that follows one redirect to `allowed`, a scheme and a host, and refuses
    every other one."""

    def __init__(self, allowed: tuple[str, str] = REDIRECT) -> None:
        super().__init__()
        self.allowed = allowed
        self.followed = 0

    @override
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: http.client.HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        target = urllib.parse.urlsplit(newurl)
        if self.followed or (target.scheme, target.hostname) != self.allowed:
            raise HarnessError(
                f"the download redirects to {newurl}; only one redirect to "
                f"{self.allowed[0]}://{self.allowed[1]} is followed"
            )
        self.followed += 1
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def replaced(target: pathlib.Path, data: bytes, mode: int) -> None:
    """`target` holding `data` with the permission bits `mode`, whole or not at all: the bytes go
    to a `.part` file beside it, which then replaces it."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    part.write_bytes(data)
    part.chmod(mode)  # not private: each caller gives 0755 or 0644
    part.replace(target)


def copy(source: pathlib.Path, target: pathlib.Path, mode: int) -> str | None:
    """Copy `source` to `target` with the permission bits `mode`."""
    try:
        replaced(target, source.read_bytes(), mode)
    except OSError as e:
        return f"cannot copy {source} to {target}: {e.strerror}"
    return None


def render(machine: Machine, template: str, target: pathlib.Path, env: Mapping[str, str]) -> str | None:
    """`harness render` of the clone's `template` into `target`, whole or not at all."""
    try:
        p = subprocess.run(
            [*machine.harness, "render", str(machine.clone / template)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=dict(env),
            timeout=INSTALL_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"cannot run harness render: {e}"
    if p.returncode != 0:
        return f"{p.stdout}{p.stderr}exit {p.returncode}"
    try:
        replaced(target, p.stdout.encode(), 0o644)
    except OSError as e:
        return f"cannot write {target}: {e.strerror}"
    return None


def load_agent(machine: Machine, job: str, label: str, plist: pathlib.Path) -> str | None:
    """Boot the launch agent `label` out when launchd has it, wait up to 10 s until it is gone,
    then bootstrap it from `plist`, once more after 1 s when that fails."""
    launchctl = machine.which("launchctl") or "launchctl"
    domain = f"gui/{os.getuid()}"
    logs = machine.home / "Library" / "Logs" / job
    try:
        logs.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return f"cannot create {logs}: {e.strerror}"

    def loaded() -> bool:
        return command(machine, [launchctl, "print", f"{domain}/{label}"])() is None

    if loaded():
        if failed := command(machine, [launchctl, "bootout", f"{domain}/{label}"])():
            return failed
        for _ in range(100):
            if not loaded():
                break
            time.sleep(0.1)
    bootstrap = command(machine, [launchctl, "bootstrap", domain, str(plist)])
    if bootstrap() is None:
        return None
    time.sleep(1)
    return bootstrap()


def kaimon_token(
    home: pathlib.Path, reads: int = 1, sleep: Callable[[float], None] = time.sleep
) -> str | None:
    """Write ~/.config/kaimon/auth-token, mode 600, from the first key of Kaimon's config.json,
    when that file exists and the token does not; otherwise print the step. The file is read up to
    `reads` times, with `sleep(1)` between two reads, until it holds a key: the Kaimon server
    writes its key a moment after it starts. A config.json that is no JSON fails the step with one
    read, and counts as no key with more."""
    directory = home / ".config" / "kaimon"
    token, config = directory / "auth-token", directory / "config.json"
    if token.exists():
        print(f"{token} exists; it is kept")
        return None
    key: str | None = None
    for n in range(reads):
        if n:
            sleep(1)
        try:
            key = first_key(config)
        except HarnessError as e:
            if reads == 1:
                return str(e)
            continue
        if key:
            break
    if not key:
        print(
            f"{config} holds no key yet: once the Kaimon server has started, write its first key of "
            f"api_keys into {token}, mode 600, or run harness setup again"
        )
        return None
    try:
        write_private(token, key.encode())
    except HarnessError as e:
        return str(e)
    return None


def first_key(config: pathlib.Path) -> str | None:
    """The first item of `api_keys` of Kaimon's `config`, when it is a string that is not empty;
    None without the file. A file that is no JSON raises HarnessError."""
    if not config.is_file():
        return None
    keys = jsonio.load(config).get("api_keys")
    key = cast("list[object]", keys)[0] if isinstance(keys, list) and keys else None
    return key if isinstance(key, str) and key else None


def cloned(machine: Machine, url: str, target: pathlib.Path) -> str | None:
    """`git clone url target`, where `target` is missing or an empty directory. A `target` that
    holds files fails the step with the lines that move it aside and clone. A clone that fails
    leaves nothing below `target` and fails the step with the last line of git's stderr."""
    existed = target.is_dir()
    if target.exists() and (not existed or any(target.iterdir())):
        return (
            f"{target} holds files and is no git repository. Move it aside and clone it, then run "
            f"harness setup again:\n  mv {target} {target}.setup\n  git clone {url} {target}\n"
        )
    git = machine.which("git") or "git"
    try:
        p = subprocess.run(
            [git, "clone", url, str(target)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=dict(machine.env),
            timeout=INSTALL_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        failure = f"cannot run git clone: {e}"
    else:
        if p.returncode == 0:
            return None
        lines = [line for line in p.stderr.splitlines() if line.strip()]
        failure = lines[-1] if lines else f"git clone exits {p.returncode}"
    try:
        if existed:
            for child in target.iterdir():
                if child.is_dir() and not child.is_symlink():
                    shutil.rmtree(child)
                else:
                    child.unlink()
        elif target.exists():
            shutil.rmtree(target)
    except OSError as e:
        failure += f"\ncannot remove the partial clone at {e.filename}: {e.strerror}"
    return failure


# ---------------------------------------------------------------------- the questions ----

# The lines that `setup` prints before a question, the one place of their text: for each key of
# REQUIRED, what it holds and whether its answer is the same on every machine that shares the
# tree, in three lines at most; for the lists of frontends and components, what they are; for
# each frontend and each component, its description in the list; for `develop`, which machine it
# is for; and for `claude_remote`, what the URL is for. The explanations name no repository,
# organisation or person.
EXPLAINED: dict[str, tuple[str, ...]] = {
    "memory_project": (
        "A label, not a path: Claude Code keeps the tree's memory in ~/.claude/projects/<label>/memory.",
        "The same on every machine that shares one memory pool; usually the tree's path on the first",
        "machine with each / replaced by -.",
    ),
    "tree_agents": (
        "The directory of the tree instructions, which `harness install` copies into ~/.claude/.",
        "The same on every machine when written with ~; an absolute path differs with the home directory.",
    ),
    "org": (
        "The GitHub accounts and organisations, your own included, where a session may open and comment",
        "on pull requests and issues without a prompt: GitHub names, letters, digits and hyphens.",
        "The same on every machine.",
    ),
    "repository_roots": (
        "The directories that hold the tree's repositories; `harness leaks` searches the harness for the",
        "name of each directory below them. The same on every machine when written with ~.",
    ),
    "leak": (
        "The strings that must never appear in the harness repository, such as user names and host",
        "names; the item ~ stands for the path of the home directory.",
        "Mostly the same on every machine; add the user and host names of each machine.",
    ),
    "frontends": ("The agent programs whose configuration `harness install` writes; chosen per machine.",),
    "components": ("What `harness setup` installs and starts beside the frontends; chosen per machine.",),
    "develop": (
        "Only for a machine that changes the harness's own code: it adds the dev group of uv.lock, the",
        "tools that check the harness's Python code, such as ruff and basedpyright. Chosen per machine.",
    ),
    "claude": ("Claude Code, Anthropic's agent in the terminal",),
    "opencode": ("OpenCode, an open-source agent in the terminal",),
    "omp": ("oh-my-pi, an agent in the terminal",),
    "antigravity": ("Antigravity, Google's agent in a desktop app",),
    "julia": ("juliaup, Julia, fatou, Kaimon and the Julia environment of the harness's scripts",),
    "lean": ("elan (Lean 4) and lean-lsp-mcp, the Lean language server for agents",),
    "rtk": ("RTK, a proxy that shortens the output of shell commands",),
    "jq": ("jq, the command-line JSON processor",),
    "jobs": (
        "Kaimon, the Julia update, the autocommit of ~/.claude and the worktree sweep, as background jobs",
    ),
    "dotfiles": ("chezmoi, which applies a repository of dotfiles",),
    "claude_remote": (
        "The URL of the git repository of ~/.claude, starting with https:// or git@: harness setup clones",
        "it into ~/.claude, and the autocommit job pushes to it. An empty answer: no autocommit job.",
        "The same on every machine.",
    ),
}


def ask_line(ask: Ask, question: str) -> str:
    """The answer to `question`; the end of the input, and an answer that is not valid UTF-8, exit 2.

    A standard input that decodes strictly, as under a UTF-8 locale, raises while it reads such an
    answer; one that decodes with `surrogateescape`, as under the C locale, returns it with a
    surrogate, which does not encode."""
    not_utf8 = "an answer that is not valid UTF-8 to: " + question.strip()
    try:
        answer = ask(question).strip()
    except EOFError:
        raise HarnessError("the input ended before the answer to: " + question.strip()) from None
    except UnicodeDecodeError:
        raise HarnessError(not_utf8) from None
    try:
        answer.encode("utf-8")
    except UnicodeEncodeError:
        raise HarnessError(not_utf8) from None
    return answer


def pick(what: str, names: Sequence[str], current: Sequence[str], ask: Ask) -> tuple[str, ...]:
    """The names of `names` that the user picks by their numbers; an empty line keeps `current`.
    The list gives the explanation of `what` and the description of each name (EXPLAINED)."""
    print(f"The {what}:")
    for line in EXPLAINED[what]:
        print(line)
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}: {EXPLAINED[name][0]}")
    keep = " ".join(str(names.index(n) + 1) for n in current) or "none"
    while True:
        answer = ask_line(ask, f"The {what} to set up, numbers separated by spaces, or none [{keep}]: ")
        if not answer:
            return tuple(current)
        if answer == "none":
            return ()
        words = answer.replace(",", " ").split()
        if all(w.isdigit() and 1 <= int(w) <= len(names) for w in words):
            return tuple(dict.fromkeys(names[int(w) - 1] for w in words))
        print(f"  Give numbers from 1 to {len(names)}, or none.")


@dataclasses.dataclass(frozen=True)
class Keys:
    """The key codes of the arrows and of Enter, and the attribute of the row under the cursor."""

    up: int
    down: int
    enter: int
    highlight: int


class Screen(Protocol):
    """The calls of a curses window that `checkbox_loop` makes."""

    def getmaxyx(self) -> tuple[int, int]: ...
    def erase(self) -> None: ...
    def addnstr(self, y: int, x: int, text: str, n: int, attr: int, /) -> None: ...
    def refresh(self) -> None: ...
    def getch(self) -> int: ...


CHECKBOX_HELP = "Up/Down move, space checks or unchecks, Enter accepts"
# Enter arrives as the key code of Enter, as a line feed or as a carriage return.
NEWLINES = (10, 13)


def checkbox_loop(
    screen: Screen, what: str, names: Sequence[str], current: Sequence[str], keys: Keys
) -> tuple[str, ...] | None:
    """The names that the user checks on `screen`, in the order of `names`, starting from `current`.

    Each frame shows `The <what>:`, the explanation of `what` (EXPLAINED), one row per name with its
    description, and CHECKBOX_HELP, a blank line between the parts; a row is cut at the width less
    one column. Up and Down move the cursor and stop at the first and the last row, space checks or
    unchecks the row under the cursor, which alone carries `keys.highlight`, and Enter accepts;
    every other key redraws. None, before the next key is read, when the window has fewer rows than
    the frame."""
    checked = [name in current for name in names]
    row = 0
    head = [f"The {what}:", *EXPLAINED[what]]
    while True:
        height, width = screen.getmaxyx()
        if height < len(head) + len(names) + 3:
            return None
        screen.erase()
        for y, text in enumerate(head):
            screen.addnstr(y, 0, text, width - 1, 0)
        for i, name in enumerate(names):
            text = f"[{'x' if checked[i] else ' '}] {name}: {EXPLAINED[name][0]}"
            screen.addnstr(len(head) + 1 + i, 0, text, width - 1, keys.highlight if i == row else 0)
        screen.addnstr(len(head) + len(names) + 2, 0, CHECKBOX_HELP, width - 1, 0)
        screen.refresh()
        key = screen.getch()
        if key == keys.enter or key in NEWLINES:
            return tuple(name for name, on in zip(names, checked, strict=True) if on)
        if key == keys.up:
            row = max(row - 1, 0)
        elif key == keys.down:
            row = min(row + 1, len(names) - 1)
        elif key == ord(" "):
            checked[row] = not checked[row]


def checkboxes(what: str, names: Sequence[str], current: Sequence[str], ask: Ask) -> tuple[str, ...]:
    """The names of `names` that the user checks in a curses window (`checkbox_loop`), printed in one
    line after the window closes, so that the scrollback holds the choice.

    The numbered list (`pick`) asks instead, with the same arguments, where `TERM` is unset, empty
    or `dumb`, where Python has no curses, where `curses.setupterm` cannot set up the terminal, and
    where the window has too few rows. curses is imported here, so that importing the harness loads
    it only for this list; Ctrl-C raises KeyboardInterrupt out of `curses.wrapper`, which restores
    the terminal."""
    if os.environ.get("TERM", "") in ("", "dumb"):
        return pick(what, names, current, ask)
    try:
        import curses  # noqa: PLC0415 -- only the checkbox list loads curses
    except ImportError:
        return pick(what, names, current, ask)
    try:
        curses.setupterm()
    except curses.error:
        return pick(what, names, current, ask)
    keys = Keys(curses.KEY_UP, curses.KEY_DOWN, curses.KEY_ENTER, curses.A_REVERSE)
    got = curses.wrapper(lambda screen: checkbox_loop(screen, what, names, current, keys))
    if got is None:
        return pick(what, names, current, ask)
    print(f"The {what}: {', '.join(got) or 'none'}")
    return got


def picker_for(*, stdin: bool, stdout: bool) -> Picker:
    """`checkboxes` when standard input and standard output are both a terminal, else `pick`."""
    return checkboxes if stdin and stdout else pick


def confirm(ask: Ask, question: str, *, default: bool = False) -> bool:
    """y or n to `question`; an empty line gives `default`."""
    answer = ask_line(ask, f"{question} [{'Y/n' if default else 'y/N'}] ").lower()
    return default if not answer else answer in ("y", "yes")


def choose(current: profile_module.Setup, ask: Ask, *, picker: Picker = pick) -> profile_module.Setup:
    """The `[setup]` that the user chooses, the frontends and the components from `picker`, with
    `current` as the answer to each empty line; the explanation of `develop` (EXPLAINED) comes
    before its question."""
    chosen_frontends = picker("frontends", frontends.FRONTENDS, current.frontends, ask)
    components = picker("components", profile_module.COMPONENTS, current.components, ask)
    for line in EXPLAINED["develop"]:
        print(line)
    return profile_module.Setup(
        frontends=chosen_frontends,
        components=components,
        develop=confirm(ask, "Develop the harness, with the dev group of uv.lock?", default=current.develop),
    )


def ask_remote(ask: Ask) -> str:
    """The URL of the ~/.claude repository, after the explanation of `claude_remote` (EXPLAINED),
    or "" for an empty line. An answer that starts with neither of `profile.REMOTE_STARTS` prints
    one line and is asked again."""
    for line in EXPLAINED["claude_remote"]:
        print(line)
    starts = " or ".join(profile_module.REMOTE_STARTS)
    while answer := ask_line(ask, f"claude_remote, a URL that starts with {starts}, or empty for none []: "):
        if answer.startswith(profile_module.REMOTE_STARTS):
            return answer
        print(f"  {answer!r} starts with neither {starts}; give such a URL, or an empty line")
    return ""


def with_remote(text: str, url: str) -> str:
    """The profile `text` with the line `claude_remote = <url>` first, where every key is a key
    of the top-level table."""
    return f"claude_remote = {toml_value(url)}\n{text}"


def toml_value(value: str | Sequence[str]) -> str:
    """`value` as a TOML string or list of strings: a JSON string is a TOML basic string once
    U+007F, which JSON leaves as it is and TOML refuses, is escaped."""

    def basic(s: str) -> str:
        return json.dumps(s, ensure_ascii=False).replace("\x7f", "\\u007f")

    if isinstance(value, str):
        return basic(value)
    return "[" + ", ".join(basic(v) for v in value) + "]"


def new_profile(example: str, ask: Ask) -> str:
    """The text of `example` with each key of REQUIRED set to the user's answer, the example's own
    value for an empty line. Before each question, the key's explanation (EXPLAINED). A list is
    read by `list_answer`, and an `org` item must be a GitHub account name (GITHUB_NAME); an
    answer that either refuses prints one line and is asked again."""
    text = example
    for key, kind in profile_module.REQUIRED.items():
        line = re.search(rf"^{key} = (.*)$", text, re.MULTILINE)
        if line is None:
            raise HarnessError(f"examples/profile.toml has no line `{key} = …`")
        for row in EXPLAINED[key]:
            print(row)
        if kind == profile_module.STRING:
            answer = ask_line(ask, f"{key}, {kind} [{line.group(1)}]: ")
            value = toml_value(answer) if answer else None
        else:
            value = None
            while answer := ask_line(
                ask,
                f"{key}, {kind}, separated by commas or as a TOML list; the answer replaces the example "
                f"list [{line.group(1)}]: ",
            ):
                items = list_answer(answer, nonempty=kind == profile_module.NONEMPTY)
                if (
                    key == "org"
                    and isinstance(items, tuple)
                    and (bad := [i for i in items if not profile_module.GITHUB_NAME.fullmatch(i)])
                ):
                    items = f"the item {bad[0]!r} is no GitHub account name; give the account names"
                if isinstance(items, tuple):
                    value = toml_value(items)
                    break
                print(f"  {items}")
        if value is not None:
            text = text[: line.start(1)] + value + text[line.end(1) :]
    return text


def list_answer(answer: str, *, nonempty: bool) -> tuple[str, ...] | str:
    """The items of the answer `answer` to a list question, or the line that refuses it. An answer
    that starts with `[` is a TOML list of strings, read as the value of a key, and refused when an
    item is empty; any other answer is items separated by commas, each with its spaces trimmed,
    and an empty item dropped. An item that holds a bracket or a quote is refused, naming it, and
    so is an answer with no item when `nonempty`."""
    if answer.startswith("["):
        try:
            value = cast("dict[str, object]", tomllib.loads("v = " + answer))["v"]
        except tomllib.TOMLDecodeError:
            value = None
        if not isinstance(value, list) or not all(isinstance(v, str) for v in cast("list[object]", value)):
            return f"{answer!r} is no TOML list of strings; give one, or items separated by commas"
        items = tuple(cast("list[str]", value))
        if "" in items:
            return f"{answer!r} holds an empty item; give the items without it"
    else:
        items = tuple(a.strip() for a in answer.split(",") if a.strip())
    if bad := [item for item in items if any(c in item for c in "[]\"'")]:
        return f"the item {bad[0]!r} holds a bracket or a quote; give the items without them"
    if nonempty and not items:
        return f"{answer!r} holds no item; give one item or more"
    return items


def with_setup(text: str, choice: profile_module.Setup) -> str:
    """The profile `text`, which is TOML, with its `[setup]` table holding `choice`: each key's
    line replaced in place, a missing one added after the table's header, `develop` only where it
    is true. Without a header line, a table is added at the end. A line scan finds the header and
    the keys, and `checked_setup` holds the edit to what tomllib reads: any layout that the scan
    does not edit right exits 2, naming the form to write."""
    values = setup_values(choice)
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if HEADER.fullmatch(line.rstrip("\r\n"))), None)
    if start is None:
        body = "".join(f"{k} = {v}\n" for k, v in values.items())
        new = text + ("" if text.endswith("\n") or not text else "\n") + "\n[setup]\n" + body
        return checked_setup(text, new, choice)
    out, i, written = lines[: start + 1], start + 1, set[str]()
    while i < len(lines) and not lines[i].lstrip().startswith("["):
        m = KEY.match(lines[i])
        if m is None:
            out.append(lines[i])
            i += 1
            continue
        # A value of several lines goes on to the first line at which it is whole TOML.
        end = i
        while end < len(lines) - 1 and not is_toml("".join(lines[i : end + 1])):
            end += 1
        if m.group(2) in values:
            out.append(f"{m.group(2)} = {values[m.group(2)]}\n")
            written.add(m.group(2))
        i = end + 1
    missing = "".join(f"{k} = {v}\n" for k, v in values.items() if k not in written)
    out.insert(start + 1, missing)
    return checked_setup(text, "".join(out + lines[i:]), choice)


def setup_values(choice: profile_module.Setup) -> dict[str, str]:
    """The keys of `[setup]` that hold `choice`, each with its value as TOML: `develop` only where
    it is true."""
    values = {"frontends": toml_value(choice.frontends), "components": toml_value(choice.components)}
    if choice.develop:
        values["develop"] = "true"
    return values


# The start of the line with which `with_setup` refuses an edit.
REFUSED = "cannot write [setup] into the profile in place"


def checked_setup(old: str, new: str, choice: profile_module.Setup) -> str:
    """`new`, the profile `old` with `[setup]` edited, when tomllib reads both and finds in `new`
    the keys of SETUP_KEYS of `setup` equal to `choice`, `develop` only where it is true, and every
    other key, inside and outside `setup`, as in `old`. Otherwise it exits 2 with one line that
    names the form of `[setup]` to write."""
    form = "; ".join(f"{k} = {v}" for k, v in setup_values(choice).items())
    refused = HarnessError(
        f"{REFUSED}; write it as a table under a line [setup] that holds the lines {form}, then run "
        "harness setup again"
    )
    try:
        before, after = tomllib.loads(old), tomllib.loads(new)
    except tomllib.TOMLDecodeError:
        raise refused from None
    old_setup: object = before.pop("setup", {})
    new_setup: object = after.pop("setup", None)
    if not isinstance(old_setup, dict) or not isinstance(new_setup, dict):
        raise refused
    old_table, new_table = cast("dict[str, object]", old_setup), cast("dict[str, object]", new_setup)
    want: dict[str, object] = {"frontends": list(choice.frontends), "components": list(choice.components)}
    if choice.develop:
        want["develop"] = True
    keys = profile_module.SETUP_KEYS
    if (
        {k: v for k, v in new_table.items() if k in keys} != want
        or {k: v for k, v in new_table.items() if k not in keys}
        != {k: v for k, v in old_table.items() if k not in keys}
        or after != before
    ):
        raise refused
    return new


def is_toml(text: str) -> bool:
    """Whether `text` is a whole TOML document."""
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return False
    return True


# ------------------------------------------------------------------------------- the run ----


def loaded_from(text: str, home: pathlib.Path) -> profile_module.Profile:
    """The profile that `text` holds, checked as `profile.load` checks a file."""
    with tempfile.TemporaryDirectory(prefix="harness-setup-") as tmp:
        path = pathlib.Path(tmp) / "profile.toml"
        path.write_text(text, encoding="utf-8")
        try:
            return profile_module.load(path, home=str(home))
        except HarnessError as e:
            raise HarnessError(str(e).replace(str(path), "the new profile")) from None


def setup(  # noqa: PLR0913 -- cmd_setup and the cases pass the picker beside the asker
    machine: Machine, options: Options, ask: Ask, *, terminal: bool, pins: Pins, picker: Picker = pick
) -> int:
    """One run of `harness setup`; see the module. `picker` asks for the frontends and the
    components. After the plan ran, the status of `harness doctor`, 0 or 1; 0 after the dry run, or
    when the answer to the plan is no."""
    if not options.yes and not terminal:
        raise HarnessError(
            "no terminal on stdin to ask the questions; `harness setup --yes` reads [setup] of the "
            "profile and asks nothing"
        )
    checked_machine(machine)
    before: list[Step] = []
    if options.yes:
        if not options.profile.is_file():
            raise HarnessError(
                f"no profile at {options.profile}; --yes asks nothing, so run `harness setup` in a "
                "terminal, or copy examples/profile.toml there and fill it in"
            )
        loaded = profile_module.load(options.profile, home=str(machine.home))
        choice = loaded.setup
    else:
        exists = options.profile.is_file()
        text = (
            options.profile.read_text(encoding="utf-8")
            if exists
            else new_profile(profile_module.DUMMY.read_text(encoding="utf-8"), ask)
        )
        choice = choose(loaded_from(text, machine.home).setup, ask, picker=picker)
        text = with_setup(text, choice)
        if (
            "jobs" in choice.components
            and not loaded_from(text, machine.home).claude_remote
            and (url := ask_remote(ask))
        ):
            text = with_remote(text, url)
        loaded = loaded_from(text, machine.home)
        if not exists or text != options.profile.read_text(encoding="utf-8"):
            before.append(
                Step(
                    f"write [setup] into {options.profile}" if exists else f"write {options.profile}",
                    lambda: written(options.profile, text),
                )
            )
    if not options.models.is_file():
        before.append(
            Step(
                f"cp {MODELS} {options.models}",
                lambda: copy(MODELS, options.models, 0o644),
            )
        )
    the_plan = plan(machine, choice, loaded, options, pins)
    the_plan.steps[the_plan.head : the_plan.head] = before
    zshrc = machine.home / ".zshrc"
    if (
        the_plan.path_line
        and not options.yes
        and pathlib.PurePath(machine.login_shell).name == "zsh"
        and not zshrc.is_symlink()
        and confirm(ask, f"Append the line {the_plan.path_line} to {zshrc}?")
    ):
        the_plan.by_hand.remove(PATH_BY_HAND + the_plan.path_line)
        line = the_plan.path_line
        the_plan.steps.append(
            Step(f"append to {zshrc}: {PATH_COMMENT}, {line}", lambda: appended(zshrc, line))
        )
    show(machine, choice, the_plan)
    if options.dry_run:
        print("\nharness setup: the dry run changes nothing.")
        return 0
    if not options.yes and not confirm(ask, "Run the plan?"):
        print("harness setup: nothing is changed.")
        return 0
    return run(the_plan)


def appended(zshrc: pathlib.Path, line: str) -> str | None:
    """Append PATH_COMMENT and `line` to `zshrc`, after an empty line where it holds text; nothing
    where a line of `zshrc` is `line` already, so that a second run appends no second block."""
    try:
        held = zshrc.read_text(encoding="utf-8", errors="replace") if zshrc.is_file() else ""
        if line in (x.strip() for x in held.splitlines()):
            return None
        gap = "\n" if zshrc.is_file() and zshrc.stat().st_size else ""
        with zshrc.open("a", encoding="utf-8") as f:
            f.write(f"{gap}{PATH_COMMENT}\n{line}\n")
    except OSError as e:
        return f"cannot append to {zshrc}: {e.strerror}"
    return None


def written(path: pathlib.Path, text: str) -> str | None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError as e:
        return f"cannot write {path}: {e.strerror}"
    return None


def show(machine: Machine, choice: profile_module.Setup, the_plan: Plan) -> None:
    print(
        f"harness setup on {machine.system} {machine.arch}: frontends "
        f"{', '.join(choice.frontends) or 'none'}; components {', '.join(choice.components) or 'none'}"
    )
    print("\nThe plan, in this order:")
    for i, step in enumerate(the_plan.steps, 1):
        print(f"  {i}. {step.show}")
    print(f"  {len(the_plan.steps) + 1}. {DOCTOR}")
    by_hand(the_plan)


def by_hand(the_plan: Plan) -> None:
    if the_plan.by_hand:
        print("\nBy hand:")
        for line in the_plan.by_hand:
            print(f"  - {line}")


def run(the_plan: Plan) -> int:
    """Each step in order, then the lines by hand, then `harness doctor`, whose status of 0 or 1
    is the run's. A failed step prints its output and exits 2."""
    n = len(the_plan.steps) + 1

    def failed(i: int, show: str, failure: str) -> HarnessError:
        print(failure.rstrip(), file=sys.stderr)
        return HarnessError(f"step {i} of {n} failed: {show}; harness setup starts again from the first step")

    for i, step in enumerate(the_plan.steps, 1):
        print(f"\n[{i}/{n}] {step.show}", flush=True)
        failure = step.action()
        if failure is not None:
            raise failed(i, step.show, failure)
    by_hand(the_plan)
    print(f"\n[{n}/{n}] {DOCTOR}", flush=True)
    status = the_plan.doctor()
    if isinstance(status, str):
        raise failed(n, DOCTOR, status)
    print(
        "\nharness setup: done." if status == 0 else "\nharness setup: done; harness doctor reports a FAIL."
    )
    return status


def distro(path: pathlib.Path = pathlib.Path("/etc/os-release")) -> str:
    """`ubuntu` when the os-release file at `path` names Ubuntu in ID or ID_LIKE, else its ID, and
    "" without the file."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    fields = {
        m.group(1): m.group(3)
        for m in re.finditer(r"""^(ID|ID_LIKE)=(["']?)([^"'\n]*)\2\s*$""", text, re.MULTILINE)
    }
    if "ubuntu" in fields.get("ID", "").split() + fields.get("ID_LIKE", "").split():
        return "ubuntu"
    return fields.get("ID", "")


def extended(home: pathlib.Path, path: str) -> str:
    """`path` with the directories of EXTRA_PATH below `home` first, each once."""
    extra = [str(home / d) for d in EXTRA_PATH]
    return os.pathsep.join([*extra, *(p for p in path.split(os.pathsep) if p and p not in extra)])


def passwd_shell() -> str:
    """The login shell of the running user, as the passwd entry names it; "" for a uid with no
    entry."""
    try:
        return pwd.getpwuid(os.getuid()).pw_shell
    except KeyError:
        return ""


def cmd_setup(args: argparse.Namespace) -> int:
    home = pathlib.Path.home()
    env = {**os.environ, "PATH": extended(home, os.environ.get("PATH", ""))}
    system = platform.system()
    machine = Machine(
        system=system,
        arch=platform.machine(),
        distro=distro() if system == "Linux" else "",
        home=home,
        env=env,
        clone=REPO,
        harness=(sys.executable, str(REPO / "bin" / "harness")),
        path=os.environ.get("PATH", ""),
        login_shell=passwd_shell(),
    )
    options = Options(
        yes=bool(args.yes),
        dry_run=bool(args.dry_run),
        profile=profile_module.location(cast("str | None", args.profile)),
        models=profile_module.models_path(args),
    )
    return setup(
        machine,
        options,
        input,
        terminal=sys.stdin.isatty(),
        pins=load_pins(),
        picker=picker_for(stdin=sys.stdin.isatty(), stdout=sys.stdout.isatty()),
    )


def register(sub: fmt.Subcommands) -> None:
    p = sub.add_parser(
        "setup",
        help="install the tools and frontends of [setup], then run install, trust, the jobs and doctor",
        description="Ask for the frontends and components in a terminal, write them into [setup] "
        "of the profile, show the plan and run it after y/N: the packages, the pinned releases, the "
        "vendor installers, the clone of claude_remote into ~/.claude (with jobs), harness install "
        "--apply, core.hooksPath, harness trust --apply (with claude), the jobs, the Kaimon token and "
        "harness doctor. A failed step exits 2; a FAIL of harness doctor exits 1.",
    )
    p.add_argument("--yes", action="store_true", help="read [setup] of the profile and ask nothing")
    p.add_argument(
        "--dry-run", action="store_true", help="print every command of the plan and change nothing"
    )
    p.set_defaults(run=cmd_setup)
