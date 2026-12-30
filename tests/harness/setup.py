"""Cases of `harness test setup` for `lib/harness/setup.py`."""

import argparse
import contextlib
import dataclasses
import hashlib
import http.server
import importlib
import inspect
import io
import json
import os
import pathlib
import plistlib
import pwd
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import tomllib
from collections.abc import Callable, Generator, Mapping, Sequence
from typing import cast, override
from unittest import mock

from harness import REPO, HarnessError, frontends, jobsandbox, jsonio
from harness import doctor as doctor_module
from harness import profile as profile_module
from harness.fsutil import Case
from harness.setup import (
    APPARMOR_USERNS,
    BWRAP_CHECK,
    CHECKBOX_HELP,
    DOCTOR,
    ELAN,
    ENABLED,
    EXPLAINED,
    EXTRA_PATH,
    JOBBOX,
    JOBS,
    LEAN_LSP_MCP,
    MODELS,
    OMP_CONFIG,
    OMP_CONFIG_EMPTY,
    PATH_BY_HAND,
    PATH_COMMENT,
    PINS,
    POCL_CACHE,
    PS_SHIM,
    REDIRECT,
    REFUSED,
    RTK_TRUST,
    RTK_TRUST_EMPTY,
    SANDBOX,
    SHIMS,
    SRT,
    SRT_FILES,
    SRT_PACKAGE,
    SYSTEMS,
    TIMEOUT,
    TOKEN_READS,
    TOOLS,
    TREE_ROOT,
    TREES,
    UNITS,
    UPDATE_SERVER,
    Ask,
    Keys,
    Machine,
    Options,
    Picker,
    Pins,
    Release,
    checkbox_loop,
    checkboxes,
    checked_setup,
    choose,
    cmd_setup,
    confirm,
    distro,
    extended,
    install_release,
    install_srt,
    install_tree,
    kaimon_token,
    linux_dirs_step,
    load_agent,
    load_pins,
    meets,
    missing_path,
    new_profile,
    npm_cause,
    npm_ci,
    pick,
    picker_for,
    plan,
    render,
    run,
    setup,
    srt_version,
    toml_value,
    with_remote,
    with_setup,
)

# The most lines that the explanation of a key of REQUIRED has.
EXPLAINED_LINES = 3

# The fake programs of a case: each appends `<name> <arguments>` to the log, then runs its body.
MACOS_FAKES = {
    "brew": "exit 0",
    "curl": "exit 0",
    "uv": "exit 0",
    "launchctl": '[ "$1" = print ] && exit 1; exit 0',
    "julia": 'echo "julia version 1.13.0"',
    "harness": 'echo "$1 $RESEARCH_HARNESS_PROFILE $RESEARCH_HARNESS_MODELS" >> "$0.env"\n'
    '[ "$1" = render ] && echo "rendered $2"\n'
    '[ "$1" = doctor ] && echo "doctor: all PASS"\nexit 0',
}
# Each apt candidate of the fake apt-cache meets its tool's minimum, so a run installs no pinned
# release unless a case changes the fake.
LINUX_FAKES = {
    "apt-cache": 'case "$2" in nodejs) echo "  Candidate: 22.22.0+dfsg-1";; '
    '*) echo "  Candidate: 9.9.9-1";; esac',
    "apt-get": "exit 0",
    "sudo": "exit 0",
    "curl": "exit 0",
    "uv": "exit 0",
    "systemctl": "exit 0",
    "bwrap": "exit 0",
    "julia": 'echo "julia version 1.13.0"',
    "harness": '[ "$1" = render ] && echo "rendered $2"; exit 0',
}
# The services script of the dotfiles kit, which does the job steps as `job_steps` does them.
KIT_SERVICES = pathlib.PurePath("examples/dotfiles/.chezmoiscripts/run_onchange_after_50-services.sh.tmpl")
CHANGING = (
    "brew install",
    "brew upgrade",
    "apt-get",
    "sudo",
    "curl",
    "launchctl boot",
    "systemctl",
    "harness",
)


@dataclasses.dataclass(frozen=True, slots=True)
class Scratch:
    """A case's scratch machine: the home directory, the directory of fake programs, the log of
    their calls, a scratch clone, and the profile and model tables in the home directory."""

    root: pathlib.Path
    home: pathlib.Path
    bin: pathlib.Path
    log: pathlib.Path
    clone: pathlib.Path
    profile: pathlib.Path
    models: pathlib.Path

    def fake(self, name: str, body: str) -> None:
        f = self.bin / name
        f.write_text(f'#!/bin/sh\necho "{name} $*" >> "{self.log}"\n{body}\n', encoding="utf-8")
        f.chmod(0o755)

    def machine(self, system: str = "Darwin", arch: str = "", distro: str = "") -> Machine:
        """The scratch machine: it started with the PATH of the fake programs alone, has no login
        shell, and its token step does not sleep."""
        return Machine(
            system=system,
            arch=arch or SYSTEMS.get(system, ("",))[0],
            distro=distro or ("ubuntu" if system == "Linux" else ""),
            home=self.home,
            env={"PATH": extended(self.home, str(self.bin)), "HOME": str(self.home)},
            clone=self.clone,
            harness=(str(self.bin / "harness"),),
            path=str(self.bin),
            sleep=lambda _: None,
        )

    def options(self, *, yes: bool = True, dry_run: bool = False) -> Options:
        return Options(yes=yes, dry_run=dry_run, profile=self.profile, models=self.models)

    def calls(self) -> list[str]:
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def envs(self) -> list[str]:
        """The lines of the fake harness of MACOS_FAKES: its subcommand, then the profile and
        model tables of its environment."""
        env = self.bin / "harness.env"
        return env.read_text(encoding="utf-8").splitlines() if env.exists() else []

    def files(self) -> list[tuple[str, int, int]]:
        return sorted(
            (str(p.relative_to(self.home)), p.stat().st_size, p.stat().st_mtime_ns)
            for p in self.home.rglob("*")
            if p.is_file() and not p.is_symlink()
        )

    def hooks(self) -> str:
        return subprocess.run(
            [shutil.which("git") or "git", "-C", str(self.clone), "config", "--local", "core.hooksPath"],
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
        ).stdout.strip()


def scratch(tmp: pathlib.Path, name: str, fakes: Mapping[str, str], *, srt: bool = True) -> Scratch:
    """A new Scratch below `tmp`, with the fake programs `fakes`, the real sh, bash and git, the
    example profile and model tables, RTK_TRUST, OMP_CONFIG, and with `srt` the tree of the shipped
    srt lockfile linked (`installed_srt`), so that a plan with a frontend holds no srt step and a
    run calls no npm."""
    root = tmp / name
    s = Scratch(
        root=root,
        home=root / "home",
        bin=root / "bin",
        log=root / "calls.log",
        clone=root / "clone",
        profile=root / "home" / ".config" / "research-harness" / "profile.toml",
        models=root / "home" / ".config" / "research-harness" / "models.toml",
    )
    s.bin.mkdir(parents=True)
    s.profile.parent.mkdir(parents=True)
    shutil.copyfile(profile_module.DUMMY, s.profile)
    shutil.copyfile(MODELS, s.models)
    (s.home / ".claude.json").write_text("{}\n", encoding="utf-8")
    (s.home / RTK_TRUST).parent.mkdir(parents=True)
    (s.home / RTK_TRUST).touch()
    (s.home / OMP_CONFIG).parent.mkdir(parents=True)
    (s.home / OMP_CONFIG).touch()
    for program, body in fakes.items():
        s.fake(program, body)
    for program in ("sh", "bash", "git"):
        real = shutil.which(program)
        if real:
            (s.bin / program).symlink_to(real)
    (s.clone / "launchagents").mkdir(parents=True)
    (s.clone / "scripts").mkdir()
    (s.clone / "launchagents" / "claude-autocommit").write_text("#!/bin/sh\n", encoding="utf-8")
    (s.clone / "scripts" / "julia-update.jl").write_text("# update\n", encoding="utf-8")
    (s.clone / PS_SHIM).parent.mkdir(parents=True)
    (s.clone / PS_SHIM).write_text("#!/bin/sh\n# ps\n", encoding="utf-8")
    (s.clone / JOBBOX).write_text("#!/bin/sh\n# jobbox\n", encoding="utf-8")
    (s.clone / UPDATE_SERVER).write_text("#!/bin/sh\n# julia-update-server\n", encoding="utf-8")
    shutil.copyfile(jobsandbox.POLICY, s.clone / "sandbox" / "daemon.toml")
    subprocess.run(
        [shutil.which("git") or "git", "init", "-q", str(s.clone)],
        capture_output=True,
        timeout=TIMEOUT,
        check=True,
    )
    if srt:
        installed_srt(s.home, srt_version())
    return s


class Asker:
    """The answers of a case, in order; it records each question, and the end of its answers is the
    end of the input."""

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.questions: list[str] = []

    def __call__(self, question: str) -> str:
        self.questions.append(question)
        if not self.answers:
            raise EOFError
        return self.answers.pop(0)


def attempt(
    machine: Machine, options: Options, ask: Ask | None = None, *, terminal: bool = False, pins: Pins
) -> tuple[str, str]:
    """`setup`, with its output: (`0`, or `exit 2: <message>`, the output)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = str(setup(machine, options, ask or Asker(), terminal=terminal, pins=pins))
        except HarnessError as e:
            code = f"exit 2: {e}"
    return code, out.getvalue()


def shows(machine: Machine, choice: profile_module.Setup, options: Options, pins: Pins) -> list[str]:
    """The command lines of the plan of `choice`, or the refusal."""
    loaded = profile_module.load(options.profile, home=str(machine.home))
    try:
        return [step.show for step in plan(machine, choice, loaded, options, pins).steps] + [DOCTOR]
    except HarnessError as e:
        return [f"exit 2: {e}"]


def pins_cases(case: Case, tmp: pathlib.Path) -> None:
    """setup/tools.toml: its releases, and its minimums against dependencies.md."""
    pins = load_pins()
    keys = {key for releases in pins.releases.values() for key in releases}
    case(
        f"setup/tools.toml has releases for linux-x86_64 and linux-aarch64: {sorted(keys)}",
        ok=keys
        >= {
            "linux-x86_64",
            "linux-aarch64",
        },
    )
    chezmoi = {
        key: (r.version, r.url.rsplit("/", 1)[-1], r.sha256) for key, r in pins.releases["chezmoi"].items()
    }
    case(
        f"setup/tools.toml pins chezmoi 2.73.2 for both Linux architectures: {chezmoi}",
        ok=chezmoi
        == {
            "linux-x86_64": (
                "2.73.2",
                "chezmoi_2.73.2_linux_amd64.tar.gz",
                "4d7bd8072f15373d5f5c801209bac218527452c8e54f9ae46ba6c5bd4a6eca41",
            ),
            "linux-aarch64": (
                "2.73.2",
                "chezmoi_2.73.2_linux_arm64.tar.gz",
                "db92b343a32cade0b1d4ff5e30da54c5156f7a580349281e583a5402c57c7bcf",
            ),
        },
    )
    node = pins.releases.get("Node.js", {})
    versions = {r.version for r in node.values()}
    version = next(iter(versions), "")
    arches = {"linux-x86_64": "x64", "linux-aarch64": "arm64"}
    case(
        "setup/tools.toml pins one Node.js 24 release for both Linux architectures, the .tar.xz of "
        f"nodejs.org/dist/: { {key: r.url for key, r in node.items()} }",
        ok=set(node) == set(arches)
        and len(versions) == 1
        and version.startswith("24.")
        and all(
            r.url == f"https://nodejs.org/dist/v{version}/node-v{version}-linux-{arches[key]}.tar.xz"
            for key, r in node.items()
        ),
    )
    shasums = f"https://nodejs.org/dist/v{version}/SHASUMS256.txt"
    case(
        f"setup/tools.toml names {shasums}, the file that the Node.js sha256s come from",
        ok=bool(version) and shasums in PINS.read_text(encoding="utf-8"),
    )
    names = {t.name for t in TOOLS}
    unknown = sorted((set(pins.minimum) | set(pins.releases)) - names)
    case(f"each tool of setup/tools.toml is a tool of TOOLS: {unknown} are not", ok=not unknown)
    page = (REPO / "docs" / "src" / "dependencies.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| ([^|]+?) \| ([^|]+?) \| [^|]+\|$", page, re.MULTILINE)
    found = {tool: tuple(re.findall(r"≥ (\d+(?:\.\d+)*)", cell)) for tool, cell in rows}
    # The rows of the tools of TOOLS; Python is a prerequisite, and the Julia packages come with
    # the Julia environment of `harness install`.
    floors = {tool: f for tool, f in found.items() if f and tool in names}
    case(
        f"the minimums of setup/tools.toml are the ≥ cells of dependencies.md: {dict(pins.minimum)} "
        f"against {floors}",
        ok=dict(pins.minimum) == floors,
    )
    for name, text, want in (
        ("http", 'url = "http://example.invalid/a.tar.gz"\nsha256 = "' + "0" * 64 + '"', "https url"),
        ("short", 'url = "https://example.invalid/a.tar.gz"\nsha256 = "abc"', "sha256"),
        ("upper", 'url = "https://example.invalid/a.tar.gz"\nsha256 = "' + "A" * 64 + '"', "sha256"),
    ):
        path = tmp / f"{name}.toml"
        path.write_text(f'[release.x]\nversion = "1"\n[release.x.linux-x86_64]\n{text}\n', encoding="utf-8")
        try:
            load_pins(path)
            got = "loaded"
        except HarnessError as e:
            got = str(e)
        case(f"a release with a {name} url or sha256 exits 2 naming it: {got}", ok=want in got)


def version_cases(case: Case) -> None:
    """`meets` on the minimums of setup/tools.toml."""
    for version, minimum, want in (
        ("8.21", ("8.21",), True),
        ("8.21.0", ("8.21",), True),
        ("8.20.9", ("8.21",), False),
        ("8.30.1", ("8.21",), True),
        ("20.16.0", ("20.16", "22.3"), True),
        ("20.15.9", ("20.16", "22.3"), False),
        ("21.7.0", ("20.16", "22.3"), False),
        ("22.3.0", ("20.16", "22.3"), True),
        ("24.0.0", ("20.16", "22.3"), True),
        ("0.1", (), True),
        ("8.21", ("8.21.0",), True),
    ):
        case(f"{version} meets {minimum}: {want}", ok=meets(version, minimum) is want)


def refusal_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """No terminal and no --yes; --yes without a profile; an unknown system, Linux or architecture."""
    s = scratch(tmp, "noterm", MACOS_FAKES)
    before, profile_bytes = s.files(), s.profile.read_bytes()
    for dry_run in (False, True):
        code, out = attempt(s.machine(), s.options(yes=False, dry_run=dry_run), pins=pins)
        case(
            f"without a terminal and without --yes (dry run {dry_run}), setup exits 2 naming --yes and "
            f"changes nothing: {code} {out!r} {s.calls()}",
            ok=code.startswith("exit 2")
            and "--yes" in code
            and not s.calls()
            and s.files() == before
            and s.profile.read_bytes() == profile_bytes,
        )
    s.profile.unlink()
    code, _ = attempt(s.machine(), s.options(), pins=pins)
    case(
        f"--yes without a profile exits 2 naming the profile and writes none: {code}",
        ok=code.startswith("exit 2") and str(s.profile) in code and not s.profile.exists(),
    )
    s = scratch(tmp, "unknown", LINUX_FAKES)
    for machine, name in (
        (s.machine("Linux", "riscv64"), "riscv64"),
        (s.machine("Darwin", "ppc"), "ppc"),
        (s.machine("FreeBSD", "amd64"), "FreeBSD"),
        (s.machine("Linux", "x86_64", "fedora"), "fedora"),
    ):
        for dry_run in (True, False):
            code, _ = attempt(machine, s.options(dry_run=dry_run), pins=pins)
            case(
                f"{machine.system} {machine.distro} {machine.arch}, dry run {dry_run}: exit 2 naming "
                f"{name}, and nothing runs: {code} {s.calls()}",
                ok=code.startswith("exit 2") and name in code and not s.calls(),
            )


def macos_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The whole plan on macOS with --yes: Homebrew, the installers, the harness steps, the jobs and
    the token; then a failed step and the run after it."""
    s = claude_repository(scratch(tmp, "macos", MACOS_FAKES))
    kaimon = s.home / ".config" / "kaimon"
    kaimon.mkdir(parents=True)
    (kaimon / "config.json").write_text('{"api_keys": ["kaimon_key", "second_key"]}\n', encoding="utf-8")
    profile_bytes = s.profile.read_bytes()
    asker = Asker("y", "y", "y")
    code, out = attempt(s.machine(), s.options(), asker, terminal=True, pins=pins)
    calls = s.calls()
    case(f"--yes asks nothing, in a terminal too: {asker.questions}", ok=not asker.questions)
    case(f"--yes runs the plan and exits 0: {code} {out[-300:]!r}", ok=code == "0")
    case("--yes never writes the profile", ok=s.profile.read_bytes() == profile_bytes)
    brew = [c for c in calls if c.startswith("brew install ")]
    wanted = ("gh", "node", "actionlint", "gitleaks", "jolars/tap/fatou", "elan-init", "rtk", "jq", "chezmoi")
    case(
        f"one brew install line holds each missing tool, and not git, which is on the PATH: {brew}",
        ok=len(brew) == 1
        and all(w in brew[0].split() for w in (*wanted, "anomalyco/tap/opencode-v2", "can1357/tap/omp"))
        and "git" not in brew[0].split(),
    )
    case("no cask is installed", ok=not any("--cask" in c for c in calls))
    curls = [c for c in calls if c.startswith("curl ")]
    case(
        f"the juliaup and the Claude Code installer run, and no OpenCode or oh-my-pi installer: {curls}",
        ok=any("install.julialang.org" in c for c in curls)
        and any("claude.ai/install.sh" in c for c in curls)
        and not any("opencode.ai" in c or "omp.sh" in c for c in curls),
    )
    case("Kaimon installs as a Julia app", ok=any('Pkg.Apps.add("Kaimon")' in c for c in calls))
    harness = [c for c in calls if c.startswith("harness ")]
    order = [c.split()[1] for c in harness]
    case(
        f"the harness steps run in their order: {order}",
        ok=order == ["install", "trust", *["render"] * 6, "doctor"]
        and harness[0] == "harness install --apply"
        and harness[1] == "harness trust --apply",
    )
    case(
        f"each harness step gets the run's profile and model tables: {s.envs()}",
        ok=len(s.envs()) == len(harness)
        and all(e.split()[1:] == [str(s.profile), str(s.models)] for e in s.envs()),
    )
    case(f"core.hooksPath of the clone is .githooks: {s.hooks()!r}", ok=s.hooks() == ".githooks")
    plists = sorted(p.name for p in (s.home / "Library" / "LaunchAgents").glob("*.plist"))
    case(
        f"each launch agent is rendered under its label: {plists}",
        ok=plists == sorted(f"org.example.{j}.plist" for j in JOBS)
        and all((s.home / "Library" / "Logs" / j).is_dir() for j in JOBS),
    )
    boots = [c for c in calls if c.startswith("launchctl bootstrap")]
    case(f"each launch agent is bootstrapped: {boots}", ok=len(boots) == len(JOBS))
    local = s.home / ".local" / "bin"
    modes = [oct((local / n).stat().st_mode & 0o777) for n in ("claude-autocommit", "julia-update.jl")]
    case(f"the two copies are in ~/.local/bin, modes 755 and 644: {modes}", ok=modes == ["0o755", "0o644"])
    token = kaimon / "auth-token"
    got = (oct(token.stat().st_mode & 0o777), token.read_text()) if token.exists() else None
    case(f"the Kaimon token is the first key, mode 600: {got}", ok=got == ("0o600", "kaimon_key"))
    case(
        "the output names the steps that the user does by hand, and the Antigravity line says to run "
        "harness install --apply after the app's first start",
        ok="https://antigravity.google/ and start it once, then run harness install --apply" in out,
    )
    case("the output of harness doctor is printed", ok="doctor: all PASS" in out)

    s.fake("brew", '[ "$1" = install ] && { echo "brew: boom"; exit 1; }; exit 0')
    s.log.unlink()
    code, out = attempt(s.machine(), s.options(), pins=pins)
    case(
        f"a failed step prints its output and exits 2, and no later step runs: {code} {s.calls()}",
        ok=code.startswith("exit 2")
        and "brew: boom" in out
        and not any(c.startswith("harness") for c in s.calls()),
    )
    s.fake("brew", "exit 0")
    code, _ = attempt(s.machine(), s.options(), pins=pins)
    brews = [c for c in s.calls() if c.startswith("brew install ")]
    runs = 2
    case(
        f"the next run starts again from the first step and runs to the end: {code} {brews}",
        ok=code == "0" and len(brews) == runs and "harness doctor" in s.calls(),
    )
    s.fake("gitleaks", 'echo "8.21.0"')
    s.fake("node", 'echo "v22.12.0"')
    s.fake("actionlint", 'echo "1.7.11"')
    lines = shows(s.machine(), profile_module.Setup(), s.options(), pins)
    case(
        f"on macOS, a tool at its minimum is skipped, and one below it upgrades with brew: {lines[:4]}",
        ok="brew upgrade actionlint" in lines
        and not any(" gitleaks" in line or " node" in line for line in lines if line.startswith("brew ")),
    )


def yes_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The order of the jobs and the token; --yes on a profile whose [setup] chooses one frontend
    and no component."""
    s = scratch(tmp, "macos-order", MACOS_FAKES)
    lines = shows(s.machine(), profile_module.Setup(), s.options(), pins)
    at = next((i for i, line in enumerate(lines) if "auth-token" in line), -1)
    agents = [i for i, line in enumerate(lines) if line.startswith("launchctl ")]
    case(
        f"the Kaimon token step comes after the jobs and before harness doctor: {lines[-6:]}",
        ok=bool(agents) and max(agents) < at < len(lines) - 1 and lines[-1] == "harness doctor",
    )
    s = scratch(tmp, "macos-opencode", MACOS_FAKES)
    chosen_profile(s, profile_module.Setup(frontends=("opencode",), components=()))
    code, out = attempt(s.machine(), s.options(), pins=pins)
    calls = s.calls()
    brew = [c for c in calls if c.startswith("brew install ")]
    case(
        f"--yes plans the [setup] of the profile: OpenCode, and no other frontend or component: "
        f"{code} {brew}",
        ok=code == "0"
        and len(brew) == 1
        and "anomalyco/tap/opencode-v2" in brew[0].split()
        and not any(
            w in brew[0].split() for w in ("jq", "rtk", "chezmoi", "jolars/tap/fatou", "can1357/tap/omp")
        )
        and not any(c.startswith(("curl", "launchctl", "harness render")) for c in calls)
        and "auth-token" not in out,
    )


def offline_pins(pins: Pins) -> Pins:
    """`pins` with each release at a local port that refuses: a case's run that reaches a release
    never reaches the network."""
    return Pins(
        pins.minimum,
        {
            name: {
                key: Release(r.version, f"http://127.0.0.1:9/{name}", r.sha256) for key, r in by_key.items()
            }
            for name, by_key in pins.releases.items()
        },
    )


def linux_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The plan on Ubuntu: the apt line against the minimums, the skips, sudo and the installers."""
    s = scratch(tmp, "linux", LINUX_FAKES)
    # Without bwrap, so that the apt line installs bubblewrap.
    (s.bin / "bwrap").unlink()
    s.fake(
        "apt-cache",
        'case "$2" in gitleaks) echo "  Candidate: 8.16.0-2";; nodejs) echo "  Candidate: 22.22.0+dfsg-1";; '
        'actionlint|chezmoi) echo "  Candidate: (none)";; *) echo "  Candidate: 1:2.5-1";; esac',
    )
    machine, everything = s.machine("Linux"), profile_module.Setup()
    lines = shows(machine, everything, s.options(), pins)
    apt_lines = [line for line in lines if line.startswith("sudo apt-get install -y ")]
    words = apt_lines[0].split() if apt_lines else []
    case(
        f"one apt line holds each package whose candidate meets the minimum, and not gitleaks (8.16 < "
        f"8.21) or actionlint (no candidate): {apt_lines}",
        ok=len(apt_lines) == 1
        and all(p in words for p in ("nodejs", "npm", "gh", "jq", "bubblewrap", "socat", "ripgrep", "lsof"))
        and "gitleaks" not in words
        and "actionlint" not in words,
    )
    releases = [line.split()[1] for line in lines if line.startswith("install ") and "sha256" in line]
    case(
        f"gitleaks, actionlint, RTK and chezmoi install from their pinned releases: {releases}",
        ok=releases == ["actionlint", "gitleaks", "rtk", "chezmoi"],
    )
    case(
        f"the apt line comes before the releases: {lines[:3]}",
        ok=bool(apt_lines)
        and lines.index(apt_lines[0])
        < min(
            (i for i, line in enumerate(lines) if line.startswith("install ") and "sha256" in line),
            default=-1,
        ),
    )
    installers = (
        "curl -fsSL https://claude.ai/install.sh | bash",
        "curl -fsSL https://opencode.ai/v2/install | bash -s -- --no-modify-path",
        "curl -fsSL https://omp.sh/install | sh -s -- --binary",
        "curl -fsSL https://install.julialang.org | sh -s -- --yes",
        "curl --proto '=https' --tlsv1.2 -sSf https://fatou.dev/install | sh",
    )
    case(
        f"the installers of Claude Code, OpenCode with --no-modify-path, oh-my-pi, juliaup with --yes "
        f"and fatou run, as these lines: {[line for line in lines if line.startswith('curl')]}",
        ok=all(line in lines for line in installers),
    )
    page = (REPO / "docs" / "src" / "setup-reference.md").read_text(encoding="utf-8").splitlines()
    case(
        "the installers of Claude Code, oh-my-pi and juliaup are the lines of setup-reference.md",
        ok=all(line in page for line in (installers[0], installers[2], installers[3])),
    )
    s.fake("gitleaks", 'echo "8.21"')
    s.fake("node", 'echo "v22.12.0"')
    s.fake("actionlint", 'echo "1.7.12"')
    lines = shows(machine, everything, s.options(), pins)
    planned = " ".join(lines)
    case(
        f"a tool at its minimum is skipped: gitleaks 8.21, Node.js 22.12.0, actionlint 1.7.12: {lines[:3]}",
        ok="gitleaks" not in planned and "nodejs" not in planned and "actionlint" not in planned,
    )
    s.fake("gitleaks", 'echo "8.20.9"')
    s.fake(
        "apt-cache",
        'case "$2" in gitleaks) echo "  Candidate: 8.30.0-1";; *) echo "  Candidate: 9.9-1";; esac',
    )
    lines = shows(machine, everything, s.options(), pins)
    case(
        f"gitleaks below its minimum upgrades through apt, whose candidate meets it: {lines[:2]}",
        ok=any(line.startswith("sudo apt-get") and "gitleaks" in line.split() for line in lines),
    )

    # sudo: missing, then refused; each stops the run at the apt line.
    for name, body in (("no sudo", None), ("sudo -n true refused", "exit 1")):
        s.log.unlink(missing_ok=True)
        (s.bin / "sudo").unlink(missing_ok=True)
        if body is not None:
            s.fake("sudo", body)
        code, out = attempt(machine, s.options(), pins=pins)
        calls = s.calls()
        case(
            f"{name}: the apt line is printed for an administrator, and the run stops before every "
            f"later step: {code} {calls}",
            ok=code.startswith("exit 2")
            and "sudo apt-get install -y " in out
            and not any(c.startswith(("apt-get", "curl", "harness", "systemctl")) for c in calls)
            and all(c == "sudo -n true" for c in calls if c.startswith("sudo")),
        )
    s.fake("sudo", "exit 0")

    # The installers of OpenCode and juliaup only where the program is not on the PATH.
    opencode = profile_module.Setup(frontends=("opencode",), components=())
    lines = shows(machine, opencode, s.options(), pins)
    case(
        f"without opencode on the PATH, its installer runs with --no-modify-path: {lines}",
        ok=any(line.startswith("curl") and line.endswith("| bash -s -- --no-modify-path") for line in lines),
    )
    s.fake("opencode", "exit 0")
    lines = shows(machine, opencode, s.options(), pins)
    case(
        f"with opencode on the PATH, its installer does not run: {lines}",
        ok=not any("opencode.ai" in x for x in lines),
    )
    julia = profile_module.Setup(frontends=(), components=("julia",))
    (s.bin / "julia").unlink()
    lines = shows(machine, julia, s.options(), pins)
    case(
        f"without juliaup, its installer runs, and brings Julia: {lines}",
        ok="curl -fsSL https://install.julialang.org | sh -s -- --yes" in lines
        and "juliaup add release" not in lines,
    )
    s.fake("juliaup", "exit 0")
    lines = shows(machine, julia, s.options(), pins)
    case(
        f"with juliaup on the PATH, its installer does not run, and Julia comes from it: {lines}",
        ok=not any("install.julialang.org" in x for x in lines) and "juliaup add release" in lines,
    )
    s.fake("julia", 'echo "julia version 1.12.6"')
    lines = shows(machine, julia, s.options(), pins)
    case(f"Julia below 1.13 updates through juliaup: {lines}", ok="juliaup update" in lines)


def linux_jobs_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """A whole run of the jobs on Ubuntu, with sudo."""
    s = claude_repository(scratch(tmp, "linux-jobs", LINUX_FAKES))
    machine = s.machine("Linux")
    jobs = profile_module.Setup(frontends=(), components=("jobs",))
    loaded = profile_module.load(s.profile, home=str(s.home))
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = str(run(plan(machine, jobs, loaded, s.options(), pins)))
        except HarnessError as e:
            code = f"exit 2: {e}"
    calls = s.calls()
    case(
        f"with sudo, the apt line runs through sudo -n: {code} {[c for c in calls if c.startswith('sudo')]}",
        ok=code == "0" and any(c.startswith("sudo -n apt-get install -y ") for c in calls),
    )
    units = sorted(p.name for p in (s.home / ".config" / "systemd" / "user").glob("*"))
    case(f"the five units are rendered into ~/.config/systemd/user: {units}", ok=units == sorted(UNITS))
    systemctl = [c for c in calls if c.startswith("systemctl")]
    case(
        f"the units are reloaded, enabled and restarted: {systemctl}",
        ok=systemctl
        == [
            "systemctl --user daemon-reload",
            "systemctl --user enable --now " + " ".join(ENABLED),
            "systemctl --user restart " + " ".join(ENABLED),
        ],
    )
    case(
        "without loginctl, the linger line is printed by hand", ok="loginctl enable-linger" in out.getvalue()
    )
    user = pwd.getpwuid(os.getuid()).pw_name
    for label, body, printed in (
        ("Linger=no", 'echo "Linger=no"', True),
        ("Linger=yes", 'echo "Linger=yes"', False),
        ("Linger=yes and exit 1", 'echo "Linger=yes"; exit 1', True),
        ("no Linger= line", 'echo "Name=someone"', True),
        ("Linger=yes inside a longer line", 'echo "XLinger=yes"; echo "Linger=yesterday"', True),
    ):
        s.fake("loginctl", body)
        s.log.unlink(missing_ok=True)
        by_hand = plan(machine, jobs, loaded, s.options(), pins).by_hand
        asked = [c for c in s.calls() if c.startswith("loginctl")]
        case(
            f"a loginctl that prints {label}: the linger line is "
            f"{'printed' if printed else 'not printed'} by hand: {by_hand} {asked}",
            ok=any("loginctl enable-linger" in line for line in by_hand) == printed
            and asked == [f"loginctl show-user {user} -p Linger"],
        )
    # A loginctl that cannot start: its interpreter does not exist.
    (s.bin / "loginctl").write_text(f"#!{s.root / 'no-such-shell'}\necho Linger=yes\n", encoding="utf-8")
    by_hand = plan(machine, jobs, loaded, s.options(), pins).by_hand
    case(
        f"a loginctl that cannot start: the linger line is printed by hand: {by_hand}",
        ok=any("loginctl enable-linger" in line for line in by_hand),
    )
    # A uid with no user name, as in a container whose uid has no passwd entry: loginctl reads
    # Linger=yes, but it is not asked, and the line is printed.
    s.fake("loginctl", 'echo "Linger=yes"')
    s.log.unlink(missing_ok=True)
    try:
        with mock.patch.object(pwd, "getpwuid", side_effect=KeyError("getpwuid(): uid not found")):
            by_hand = plan(machine, jobs, loaded, s.options(), pins).by_hand
    except KeyError as e:
        by_hand = [f"KeyError: {e}"]
    asked = [c for c in s.calls() if c.startswith("loginctl")]
    case(
        f"a uid with no user name: loginctl is not asked, the linger line is printed by hand: "
        f"{by_hand} {asked}",
        ok=any("loginctl enable-linger" in line for line in by_hand) and not asked,
    )


def node_plan_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """Node.js below its minimum in apt, on each Linux architecture: the step of its pinned release,
    and no line by hand."""
    s = scratch(tmp, "node-plan", LINUX_FAKES)
    s.fake(
        "apt-cache",
        'case "$2" in nodejs) echo "  Candidate: 18.19.1+dfsg-6";; *) echo "  Candidate: 9.9-1";; esac',
    )
    loaded = profile_module.load(s.profile, home=str(s.home))
    for arch in ("x86_64", "aarch64"):
        node_plan = plan(s.machine("Linux", arch), profile_module.Setup(), loaded, s.options(), pins)
        node = [x.show for x in node_plan.steps if x.show.startswith("install node ")]
        version = pins.releases["Node.js"][f"linux-{arch}"].version
        case(
            f"{arch}: Node.js below its minimum in apt installs its pinned release, and is no line by hand: "
            f"{node}",
            ok=len(node) == 1
            and node[0].startswith(f"install node {version} ")
            and not any("Node.js" in line for line in node_plan.by_hand),
        )


def plan_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """What the choices, the installed programs and the profile put into the plan."""
    # On macOS, with every tool of the choice installed, the plan needs no Homebrew.
    s = scratch(tmp, "plan-no-brew", {k: v for k, v in MACOS_FAKES.items() if k != "brew"})
    for program in ("gh", "shellcheck"):
        s.fake(program, "exit 0")
    for program in ("node", "actionlint", "gitleaks"):
        s.fake(program, 'echo "99.0.0"')
    lines = shows(s.machine(), profile_module.Setup(frontends=(), components=()), s.options(), pins)
    case(
        f"on macOS without brew, a choice whose tools are all installed plans no Homebrew step: {lines}",
        ok=not any(line.startswith(("exit 2", "brew ")) for line in lines),
    )
    s = scratch(tmp, "plan", MACOS_FAKES)
    s.fake("apt-cache", 'echo "  Candidate: 9.9-1"')
    mac, linux, options = s.machine(), s.machine("Linux"), s.options()
    loaded = profile_module.load(s.profile, home=str(s.home))
    opencode = profile_module.Setup(frontends=("opencode",), components=())
    the_plan = plan(mac, opencode, loaded, options, pins)
    lines = [step.show for step in the_plan.steps]
    case(
        f"only the chosen frontend's tools are planned, with no jobs and no token: {lines}",
        ok=any(
            line.startswith("brew install ") and "anomalyco/tap/opencode-v2" in line.split() for line in lines
        )
        and not any(
            x in " ".join(lines) for x in ("claude.ai", "julialang", "fatou", "render", "kaimon", "rtk")
        )
        and any(line.startswith("mkdir -p ") and ".config/opencode" in line for line in lines),
    )
    none = plan(mac, profile_module.Setup(frontends=(), components=()), loaded, options, pins)
    case(
        "without opencode, the OpenCode directory is not made",
        ok=not any(".config/opencode" in step.show for step in none.steps),
    )
    (s.home / ".gemini").mkdir(parents=True)
    the_plan = plan(mac, profile_module.Setup(), loaded, options, pins)
    tools = [
        line
        for line in the_plan.by_hand
        if not line.startswith((PATH_BY_HAND, "the autocommit job", "the Lean 4 project"))
    ]
    case(
        f"~/.gemini counts as installed, and no tool of Linux is a line by hand on macOS: {the_plan.by_hand}",
        ok=tools == [],
    )
    for d in (loaded.tree_agents, *loaded.repository_roots, s.home / ".config" / "opencode"):
        pathlib.Path(d).mkdir(parents=True, exist_ok=True)
    lines = shows(mac, profile_module.Setup(), options, pins)
    case(
        f"with every directory there, no mkdir step but Kaimon's PoCL cache: {lines[:2]}",
        ok=not any("mkdir" in x and POCL_CACHE not in x for x in lines),
    )
    s.fake(
        "apt-cache", 'case "$2" in chezmoi) echo "  Candidate: (none)";; *) echo "  Candidate: 9.9-1";; esac'
    )
    linux_plan = plan(linux, profile_module.Setup(), loaded, options, pins)
    release = pins.releases["chezmoi"]["linux-x86_64"]
    chezmoi = [step.show for step in linux_plan.steps if "chezmoi" in step.show]
    case(
        f"chezmoi without an apt candidate installs its pinned release into ~/.local/bin, and is no "
        f"line by hand: {chezmoi} {linux_plan.by_hand}",
        ok=any(
            step.show.startswith(f"install chezmoi {release.version} from {release.url} into ~/.local/bin")
            for step in linux_plan.steps
        )
        and release.version == "2.73.2"
        and not any("chezmoi" in line for line in linux_plan.by_hand),
    )
    aarch64 = [
        x.show
        for x in plan(s.machine("Linux", "aarch64"), profile_module.Setup(), loaded, options, pins).steps
    ]
    case(
        f"chezmoi has a pinned release on linux-aarch64 too: {[x for x in aarch64 if 'chezmoi' in x]}",
        ok=any(x.startswith("install chezmoi 2.73.2 ") for x in aarch64),
    )
    linux_plan = plan(linux, opencode, loaded, options, pins)
    case(
        f"the OpenCode installer comes with its PATH line by hand: {linux_plan.by_hand}",
        ok=any(".opencode/bin" in line for line in linux_plan.by_hand),
    )
    s.fake("gitleaks", 'echo "no version here"')
    lines = shows(mac, profile_module.Setup(), options, pins)
    case(
        f"a tool whose version cannot be read is upgraded: {lines[:3]}",
        ok=any(line.startswith("brew upgrade") and "gitleaks" in line.split() for line in lines),
    )
    (s.bin / "brew").unlink()
    lines = shows(mac, profile_module.Setup(), options, pins)
    case(f"on macOS without brew, setup exits 2 naming Homebrew: {lines}", ok="Homebrew" in lines[0])
    s.fake("brew", "exit 0")
    s.profile.write_text(
        s.profile.read_text(encoding="utf-8").replace('launchd_prefix = "org.example"', ""), encoding="utf-8"
    )
    lines = shows(mac, profile_module.Setup(), options, pins)
    case(
        f"the jobs on macOS without launchd_prefix exit 2 naming it: {lines}", ok="launchd_prefix" in lines[0]
    )
    s.models.write_text("# mine\n", encoding="utf-8")
    shutil.copyfile(profile_module.DUMMY, s.profile)
    attempt(mac, options, pins=pins)
    case("an existing models.toml is kept", ok=s.models.read_text(encoding="utf-8") == "# mine\n")
    code, out = attempt(mac, s.options(yes=False, dry_run=True), Asker(*[""] * 4), terminal=True, pins=pins)
    case(
        f"in a terminal, unchanged answers on a profile write nothing: {code}",
        ok=code == "0" and str(s.profile) not in out,
    )


def step_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The load of a launch agent, an apt line with nothing to install, and a failed render."""
    s = scratch(tmp, "steps", MACOS_FAKES)
    mac, linux, options = s.machine(), s.machine("Linux"), s.options()
    s.fake(
        "launchctl",
        'case "$1" in print) [ -e "$0.out" ] && exit 1; exit 0;; bootout) : > "$0.out";; '
        'bootstrap) [ -e "$0.once" ] && exit 0; : > "$0.once"; exit 1;; esac',
    )
    s.log.unlink(missing_ok=True)
    failure = load_agent(mac, "kaimon", "org.example.kaimon", s.home / "a.plist")
    verbs = [c.split()[1] for c in s.calls()]
    case(
        f"a loaded agent is booted out and waited for, and a failed bootstrap is tried once more: "
        f"{failure} {verbs}",
        ok=failure is None and verbs == ["print", "bootout", "print", "bootstrap", "bootstrap"],
    )
    for program, body in (
        *((p, "exit 0") for p in ("gh", "shellcheck", "bwrap", "socat", "rg", "lsof")),
        ("node", 'echo "v22.12.0"'),
        ("actionlint", 'echo "1.7.12"'),
        ("gitleaks", 'echo "8.21.0"'),
    ):
        s.fake(program, body)
    lines = shows(linux, profile_module.Setup(frontends=(), components=()), options, pins)
    case(f"on Ubuntu with every tool there, no apt line: {lines}", ok=not any("apt-get" in x for x in lines))
    s.fake("harness", 'echo "render: no such template" >&2; exit 2')
    target = s.home / "rendered.plist"
    failure = render(mac, "launchagents/kaimon.plist", target, dict(mac.env))
    case(
        f"a failed render is a failed step, and writes no file: {failure!r}",
        ok=failure is not None and "no such template" in failure and not target.exists(),
    )


def helper_cases(case: Case, tmp: pathlib.Path) -> None:
    """The os-release file, the PATH, the y/N, a numbered list, an archive without its program, and
    the types of setup/tools.toml."""
    release = tmp / "os-release"
    for text, want in (
        ('ID=ubuntu\nVERSION_ID="26.04"\n', "ubuntu"),
        ('ID=pop\nID_LIKE="ubuntu debian"\n', "ubuntu"),
        ("ID=fedora\n", "fedora"),
    ):
        release.write_text(text, encoding="utf-8")
        case(f"os-release {text!r} is {want!r}: {distro(release)!r}", ok=distro(release) == want)
    case("without os-release, the distribution is empty", ok=distro(tmp / "none") == "")
    home = pathlib.Path("/h")
    got = extended(home, f"/h/.local/bin{os.pathsep}{os.pathsep}/usr/bin")
    case(
        f"the PATH holds the directories of EXTRA_PATH first, each once, and no empty entry: {got}",
        ok=got.split(os.pathsep) == [*(str(home / d) for d in EXTRA_PATH), "/usr/bin"],
    )
    for answer, default, want in (
        ("", True, True),
        ("", False, False),
        ("y", False, True),
        ("no", True, False),
    ):
        with contextlib.redirect_stdout(io.StringIO()):
            got_answer = confirm(Asker(answer), "?", default=default)
        case(f"y/N: {answer!r} with the default {default} is {want}", ok=got_answer is want)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        picked = pick("frontends", frontends.FRONTENDS, ("claude",), Asker("9", "x", "4 2 4"))
        nothing = pick("frontends", frontends.FRONTENDS, ("claude",), Asker("none"))
        kept = pick("frontends", frontends.FRONTENDS, ("claude",), Asker(""))
    case(
        f"a numbered list asks again on a wrong answer, takes each name once, `none` and Enter: "
        f"{picked} {nothing} {kept}",
        ok=picked == ("antigravity", "opencode") and nothing == () and kept == ("claude",),
    )
    for name, kind in (("other", tarfile.REGTYPE), ("gitleaks", tarfile.DIRTYPE)):
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as tar:
            info = tarfile.TarInfo(name)
            info.type = kind
            tar.addfile(info, io.BytesIO(b""))
        data = archive.getvalue()
        with release_server({"/a.tar.gz": data}) as url:
            machine = Machine("Linux", "x86_64", "ubuntu", tmp / "h", {}, tmp, ())
            failure = install_release(
                machine, "gitleaks", Release("1", f"{url}/a.tar.gz", hashlib.sha256(data).hexdigest())
            )
        case(
            f"an archive whose gitleaks is no file ({name}) installs nothing: {failure}",
            ok=failure is not None and "gitleaks" in failure and not (tmp / "h" / ".local").exists(),
        )
    for name, text, want in (
        ("a string", '[minimum]\ngitleaks = "8.21"\n', "minimum.gitleaks"),
        ("a list with a number", '[minimum]\ngitleaks = ["8.21", 9]\n', "minimum.gitleaks"),
        ("a release without its version", '[release.x.linux-x86_64]\nurl = "https://a"\n', "no version"),
    ):
        path = tmp / "pins.toml"
        path.write_text(text, encoding="utf-8")
        try:
            load_pins(path)
            got = "loaded"
        except HarnessError as e:
            got = str(e)
        case(f"{name} in setup/tools.toml exits 2 naming it: {got}", ok=want in got)


class FakeScreen:
    """A curses window for the cases: `rows` x `cols`, the keys in order, the lines of each frame
    by row, and each write outside the window or into its last column. After `shrink[0]` keys, the
    window has `shrink[1]` rows; the end of the keys raises EOFError."""

    def __init__(
        self, keys: Sequence[int], rows: int = 40, cols: int = 120, shrink: tuple[int, int] | None = None
    ) -> None:
        self.keys = list(keys)
        self.read = 0
        self.rows, self.cols, self.shrink = rows, cols, shrink
        self.frames: list[dict[int, tuple[str, int]]] = []
        self.outside: list[tuple[int, int, str, int]] = []

    def getmaxyx(self) -> tuple[int, int]:
        return self.rows, self.cols

    def erase(self) -> None:
        self.frames.append({})

    def addnstr(self, y: int, x: int, text: str, n: int, attr: int, /) -> None:
        if not self.frames or y >= self.rows or x + min(len(text), n) >= self.cols or n < 0:
            self.outside.append((y, x, text, n))
            return
        self.frames[-1][y] = (text[:n], attr)

    def refresh(self) -> None:
        pass

    def getch(self) -> int:
        if not self.keys:
            raise EOFError
        self.read += 1
        if self.shrink is not None and self.read == self.shrink[0]:
            self.rows = self.shrink[1]
        return self.keys.pop(0)


# The key codes of ncurses, which the cases feed to `checkbox_loop` without importing curses.
CASE_KEYS = Keys(up=259, down=258, enter=343, highlight=1 << 18)
SPACE = ord(" ")


def looped(
    keys: Sequence[int],
    current: Sequence[str] = ("claude",),
    *,
    rows: int = 40,
    cols: int = 120,
    shrink: tuple[int, int] | None = None,
) -> tuple[tuple[str, ...] | str | None, FakeScreen]:
    """`checkbox_loop` of the frontends on a FakeScreen: its result, or "read past the last key"."""
    screen = FakeScreen(keys, rows, cols, shrink)
    try:
        got = checkbox_loop(screen, "frontends", frontends.FRONTENDS, current, CASE_KEYS)
    except EOFError:
        return "read past the last key", screen
    return got, screen


def checkbox_cases(case: Case) -> None:
    """The loop of the checkbox list on a fake window: the first frame, the keys, the highlight, a
    window too small or cut, a resize."""
    up, down, enter = CASE_KEYS.up, CASE_KEYS.down, CASE_KEYS.enter
    got, screen = looped([enter], ("omp", "claude"))
    head = ["The frontends:", *EXPLAINED["frontends"]]
    rows = [f"[{'x' if n in ('claude', 'omp') else ' '}] {n}: {EXPLAINED[n][0]}" for n in frontends.FRONTENDS]
    want = dict(enumerate(head)) | {len(head) + 1 + i: r for i, r in enumerate(rows)}
    want[len(head) + len(rows) + 2] = CHECKBOX_HELP
    first = {y: t for y, (t, _) in screen.frames[0].items()} if screen.frames else {}
    case(
        f"Enter at once keeps the current values, in the order of the list, and the first frame shows "
        f"the title, the explanation, one row per frontend and the help: {got} {first}",
        ok=got == ("claude", "omp") and first == want and not screen.outside,
    )
    got, _ = looped([enter], ())
    case(f"Enter with nothing checked returns (): {got}", ok=got == ())
    got, _ = looped([down, SPACE, up, SPACE, enter])
    case(
        f"Down, space, Up, space and Enter check opencode and uncheck claude: {got}", ok=got == ("opencode",)
    )
    on, _ = looped([SPACE, SPACE, enter])
    off, _ = looped([SPACE, SPACE, enter], ())
    case(
        f"space twice leaves a row as it was, checked or not: {on} {off}", ok=on == ("claude",) and off == ()
    )
    top, _ = looped([up, up, SPACE, enter])
    bottom, _ = looped([down] * 9 + [SPACE, enter])
    case(
        f"the cursor stops at both ends: Up at the first row, Down at the last: {top} {bottom}",
        ok=top == () and bottom == ("claude", "antigravity"),
    )
    cr, _ = looped([SPACE, 13])
    lf, _ = looped([SPACE, 10])
    case(f"CR and LF accept: {cr} {lf}", ok=cr == () and lf == ())
    for other in (ord("x"), 410):  # 410 is KEY_RESIZE
        got, screen = looped([other, enter])
        case(
            f"the key {other} redraws and changes nothing: {got} {len(screen.frames)} frames",
            ok=got == ("claude",) and len(screen.frames) == len([other, enter]),
        )
    _, screen = looped([down, down, down, enter])
    marked = [[(y, t, a) for y, (t, a) in frame.items() if a != 0] for frame in screen.frames]
    case(
        f"the highlight follows the cursor: exactly one row carries it in each frame: {marked}",
        ok=len(marked) == len(frontends.FRONTENDS)
        and all(
            len(m) == 1 and m[0][1].endswith(f"] {n}: {EXPLAINED[n][0]}") and m[0][2] == CASE_KEYS.highlight
            for m, n in zip(marked, frontends.FRONTENDS, strict=True)
        ),
    )
    needed = len(head) + len(rows) + 3
    small, screen = looped([enter], rows=3)
    case(
        f"a window too small returns None and reads no key: {small} {screen.read}",
        ok=small is None and screen.read == 0 and not screen.frames,
    )
    short, _ = looped([enter], rows=needed - 1)
    exact, screen = looped([enter], rows=needed)
    case(
        f"a window one row short of the {needed} rows returns None; one of {needed} rows shows the list: "
        f"{short} {exact} {screen.outside}",
        ok=short is None and exact == ("claude",) and not screen.outside,
    )
    got, screen = looped([SPACE, enter], shrink=(1, 3))
    case(
        f"a window that shrinks too small after a key returns None at the redraw: {got} {screen.read}",
        ok=got is None and screen.read == 1,
    )
    cols = 30
    got, screen = looped([enter], cols=cols)
    widths = [len(t) for frame in screen.frames for t, _ in frame.values()]
    case(
        f"a row longer than the window is cut at the width less one column: {got} {widths} {screen.outside}",
        ok=got == ("claude",) and max(widths) == cols - 1 and not screen.outside,
    )


class Tty:
    """A standard stream for the cases that is a terminal or not."""

    def __init__(self, *, tty: bool) -> None:
        self.tty = tty

    def isatty(self) -> bool:
        return self.tty


def picker_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """Which picker runs: the default of `setup` and `choose`, `picker_for`, `cmd_setup`'s call, the
    fallbacks of `checkboxes`, and no curses on the import of the harness."""
    defaults = [inspect.signature(f).parameters["picker"].default for f in (setup, choose)]
    case(f"the default picker of setup and choose is pick: {defaults}", ok=all(d is pick for d in defaults))
    combos = {(i, o): picker_for(stdin=i, stdout=o) for i in (True, False) for o in (True, False)}
    case(
        f"picker_for gives checkboxes only with stdin and stdout a terminal: {combos}",
        ok=all((f is checkboxes) == (i and o) and f in (checkboxes, pick) for (i, o), f in combos.items()),
    )
    lib = REPO / "lib" / "harness"
    code = (
        "import importlib, pathlib, sys; "
        f"modules = sorted(pathlib.Path({str(lib)!r}).glob('*.py')); "
        "[importlib.import_module('harness.' + p.stem) for p in modules if p.stem != '__init__']; "
        "print(sorted(m for m in sys.modules if m.split('.')[0] in ('curses', '_curses')))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        env={**os.environ, "PYTHONPATH": str(lib.parent)},
    )
    case(
        f"importing each module of lib/harness/ in a fresh process loads no curses: {out.returncode} "
        f"{out.stdout.strip()} {out.stderr[-300:]!r}",
        ok=out.returncode == 0 and out.stdout.strip() == "[]",
    )

    calls: list[tuple[object, bool, object]] = []

    def recorded(
        _machine: Machine, _options: Options, ask: Ask, *, terminal: bool, pins: Pins, picker: Picker
    ) -> int:
        del pins
        calls.append((ask, terminal, picker))
        return 0

    args = argparse.Namespace(
        yes=False, dry_run=True, profile=str(tmp / "picker" / "profile.toml"), models=None
    )
    for i, o in ((True, True), (True, False), (False, True)):
        with (
            mock.patch("harness.setup.setup", recorded),
            mock.patch.object(sys, "stdin", Tty(tty=i)),
            mock.patch.object(sys, "stdout", Tty(tty=o)),
        ):
            cmd_setup(args)
    case(
        f"cmd_setup passes input, the terminal of stdin and the picker of picker_for: {calls}",
        ok=calls == [(input, True, checkboxes), (input, True, pick), (input, False, pick)],
    )

    s = scratch(tmp, "picker", MACOS_FAKES)
    picked: list[str] = []

    def picker(what: str, names: Sequence[str], current: Sequence[str], ask: Ask) -> tuple[str, ...]:
        del names, ask
        picked.append(what)
        return tuple(current)

    asker = Asker("", "", "n")
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            code = str(
                setup(
                    s.machine(),
                    s.options(yes=False, dry_run=True),
                    asker,
                    terminal=True,
                    pins=pins,
                    picker=picker,
                )
            )
        except HarnessError as e:
            code = f"exit 2: {e}"
    case(
        f"setup asks for the frontends and the components through its picker: {code} {picked} "
        f"{asker.questions}",
        ok=code == "0"
        and picked == ["frontends", "components"]
        and not any("numbers" in q for q in asker.questions),
    )


def checkboxes_cases(case: Case) -> None:
    """`checkboxes` without a terminal that curses can use, and on a fake curses window."""

    def fallback(
        term: str | None, modules: Mapping[str, object] | None = None
    ) -> tuple[object, list[str], str]:
        """`checkboxes` of the frontends with `term` as TERM (None: unset), `modules` over sys.modules,
        and an asker that answers 2: the result, the questions and the output."""
        asked = Asker("2")
        out = io.StringIO()
        env = {k: v for k, v in os.environ.items() if k != "TERM"} | ({} if term is None else {"TERM": term})
        with (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.dict(sys.modules, modules or {}),
            contextlib.redirect_stdout(out),
        ):
            got = checkboxes("frontends", frontends.FRONTENDS, ("claude",), asked)
        return got, asked.questions, out.getvalue()

    for term in (None, "", "dumb"):
        got, asked, printed = fallback(term)
        case(
            f"TERM={term!r} asks the numbered question once, with no escape: {got} {asked}",
            ok=got == ("opencode",) and len(asked) == 1 and "numbers" in asked[0] and "\x1b" not in printed,
        )
    got, asked, printed = fallback("xterm-256color", {"curses": None, "_curses": None})
    case(
        f"a Python without curses asks the numbered question: {got} {asked}",
        ok=got == ("opencode",) and len(asked) == 1 and "\x1b" not in printed,
    )
    curses_module = importlib.import_module("curses")
    error = cast("type[Exception]", curses_module.error)
    started: list[str] = []

    def wrapper(*_: object) -> None:
        started.append("wrapper")

    with (
        mock.patch.object(curses_module, "setupterm", side_effect=error("unknown terminal type")),
        mock.patch.object(curses_module, "wrapper", wrapper),
    ):
        got, asked, printed = fallback("no-such-terminal")
    case(
        f"a setupterm that raises curses.error asks the numbered question and starts no curses: {got} "
        f"{asked} {started}",
        ok=got == ("opencode",) and len(asked) == 1 and not started,
    )

    def through(screen: FakeScreen, answers: Sequence[str] = ()) -> tuple[object, list[str], str]:
        """`checkboxes` of the frontends with a curses whose window is `screen`."""
        asked = Asker(*answers)
        out = io.StringIO()

        def setupterm(*_: object) -> None:
            pass

        def on_screen(loop: Callable[[FakeScreen], object]) -> object:
            return loop(screen)

        with (
            mock.patch.object(curses_module, "setupterm", setupterm),
            mock.patch.object(curses_module, "wrapper", on_screen),
            mock.patch.dict(os.environ, {"TERM": "xterm-256color"}),
            contextlib.redirect_stdout(out),
        ):
            got = checkboxes("frontends", frontends.FRONTENDS, ("claude", "omp"), asked)
        return got, asked.questions, out.getvalue()

    got, asked, printed = through(FakeScreen([CASE_KEYS.down, SPACE, CASE_KEYS.enter]))
    case(
        f"after the window closes, checkboxes prints the choice in one line: {got} {printed!r}",
        ok=got == ("claude", "opencode", "omp")
        and not asked
        and printed == "The frontends: claude, opencode, omp\n",
    )
    got, asked, printed = through(FakeScreen([SPACE, CASE_KEYS.down, CASE_KEYS.down, SPACE, CASE_KEYS.enter]))
    case(
        f"an empty choice prints none: {got} {printed!r}", ok=got == () and printed == "The frontends: none\n"
    )
    got, asked, printed = through(FakeScreen([SPACE, CASE_KEYS.enter], shrink=(1, 3)), [""])
    case(
        f"a window too small asks the numbered question from the current values: {got} {asked}",
        ok=got == ("claude", "omp") and len(asked) == 1 and asked[0].endswith("[1 3]: "),
    )


def dry_run_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The dry run prints every step in order and runs no command that changes the machine."""
    for system in ("Darwin", "Linux"):
        s = scratch(tmp, f"dry-{system}", MACOS_FAKES if system == "Darwin" else LINUX_FAKES)
        before, hooks = s.files(), s.hooks()
        code, out = attempt(s.machine(system), s.options(dry_run=True), pins=pins)
        changing = [c for c in s.calls() if c.startswith(CHANGING)]
        steps = (
            "harness install --apply",
            "core.hooksPath .githooks",
            "harness trust --apply",
            "harness doctor",
        )
        at = [out.find(step) for step in steps]
        case(
            f"{system}: the dry run exits 0, names the four harness steps in order, and runs nothing "
            f"that changes the machine: {code} {at} {changing}",
            ok=code == "0" and -1 not in at and at == sorted(at) and not changing,
        )
        case(
            f"{system}: the dry run changes no file of the home and not core.hooksPath",
            ok=s.files() == before and s.hooks() == hooks,
        )
    # A component that `[setup]` cannot choose, such as `iterm`, stops the run before its plan.
    s = scratch(tmp, "dry-unknown-component", MACOS_FAKES)
    text = s.profile.read_text(encoding="utf-8")
    s.profile.write_text(
        text.replace('components = ["julia"', 'components = ["iterm", "julia"', 1), encoding="utf-8"
    )
    code, out = attempt(s.machine(), s.options(dry_run=True), pins=pins)
    case(
        f"--yes --dry-run on a profile whose [setup] names iterm exits 2 with one line that names iterm "
        f"and the profile, and runs nothing: {code!r} {s.calls()}",
        ok='"iterm"' in s.profile.read_text(encoding="utf-8")
        and code.startswith("exit 2: ")
        and "\n" not in code
        and "'iterm'" in code
        and str(s.profile) in code
        and not s.calls(),
    )


def release_cases(case: Case, tmp: pathlib.Path) -> None:
    """A pinned release from a local file server: installed when its sha256 matches, refused when
    it differs, in a whole run too."""
    body = b"#!/bin/sh\necho 8.30.1\n"
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        info = tarfile.TarInfo("gitleaks")
        info.size, info.mode = len(body), 0o755
        tar.addfile(info, io.BytesIO(body))
    data = archive.getvalue()
    with release_server({"/gitleaks.tar.gz": data}) as url:
        good = Release("8.30.1", f"{url}/gitleaks.tar.gz", hashlib.sha256(data).hexdigest())
        bad = Release("8.30.1", good.url, hashlib.sha256(data + b"x").hexdigest())
        s = scratch(tmp, "release", LINUX_FAKES)
        target = s.home / ".local" / "bin" / "gitleaks"
        failure = install_release(s.machine("Linux"), "gitleaks", bad)
        case(
            f"a release whose bytes differ from its sha256 is refused, and nothing is installed: {failure}",
            ok=failure is not None and bad.sha256 in failure and not target.exists(),
        )
        s.fake(
            "apt-cache",
            'case "$2" in gitleaks) echo "  Candidate: 8.16.0-2";; *) echo "  Candidate: 9.9-1";; esac',
        )
        pins = Pins(load_pins().minimum, {"gitleaks": {"linux-x86_64": bad}})
        code, _ = attempt(s.machine("Linux"), s.options(), pins=pins)
        case(
            f"in a whole run, the mismatch exits 2 before the harness steps: {code}",
            ok=code.startswith("exit 2")
            and not target.exists()
            and not any(c.startswith("harness") for c in s.calls()),
        )
        failure = install_release(s.machine("Linux"), "gitleaks", good)
        mode = oct(target.stat().st_mode & 0o777) if target.exists() else None
        case(
            f"a release whose sha256 matches installs its program into ~/.local/bin, mode 755: "
            f"{failure} {mode}",
            ok=failure is None and mode == "0o755" and target.read_bytes() == body,
        )


@contextlib.contextmanager
def release_server(files: Mapping[str, bytes], moved: Mapping[str, str] | None = None) -> Generator[str]:
    """The URL of a local file server that serves `files` by path, and redirects each path of
    `moved` to its path on the same server."""

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if moved and self.path in moved:
                self.send_response(302)
                self.send_header("Location", moved[self.path])
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            body = files.get(self.path)
            if body is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        @override
        def log_message(self, format: str, *args: object) -> None:
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


NODE = TREES["Node.js"]


def node_tree(version: str, extra: Sequence[tarfile.TarInfo] = ()) -> bytes:
    """A .tar.xz in the form of a nodejs.org release: one top-level directory that holds bin/node,
    a script that prints `v<version>`, the tree lib/node_modules/npm/, and bin/npm and bin/npx as
    links into it; then the members `extra`, each a file of `x` bytes or a link."""
    top = f"node-v{version}-linux-x64"
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:xz") as tar:
        for directory in (
            "",
            "/bin",
            "/lib",
            "/lib/node_modules",
            "/lib/node_modules/npm",
            "/lib/node_modules/npm/bin",
        ):
            info = tarfile.TarInfo(top + directory)
            info.type, info.mode = tarfile.DIRTYPE, 0o755
            tar.addfile(info)
        for member, body in (
            ("bin/node", f"#!/bin/sh\necho v{version}\n"),
            ("lib/node_modules/npm/bin/npm-cli.js", "#!/bin/sh\necho 11.6.2\n"),
            ("lib/node_modules/npm/bin/npx-cli.js", "#!/bin/sh\necho 11.6.2\n"),
        ):
            info = tarfile.TarInfo(f"{top}/{member}")
            info.size, info.mode = len(body), 0o755
            tar.addfile(info, io.BytesIO(body.encode()))
        for program in ("npm", "npx"):
            info = tarfile.TarInfo(f"{top}/bin/{program}")
            info.type, info.linkname = tarfile.SYMTYPE, f"../lib/node_modules/npm/bin/{program}-cli.js"
            tar.addfile(info)
        for info in extra:
            tar.addfile(info, io.BytesIO(b"x" * info.size) if info.isfile() else None)
    return data.getvalue()


def flat_tree() -> bytes:
    """A .tar.xz that holds bin/node, bin/npm and bin/npx and a lib/ directory at its top, with no
    top-level directory."""
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:xz") as tar:
        tar.addfile(member("lib/README"), io.BytesIO(b"x"))
        for program in NODE:
            info = member(f"bin/{program}")
            info.mode = 0o755
            tar.addfile(info, io.BytesIO(b"x"))
    return data.getvalue()


def member(name: str, link: str = "") -> tarfile.TarInfo:
    """A tar member `name`: a file of one byte, or a symbolic link to `link`."""
    info = tarfile.TarInfo(name)
    if link:
        info.type, info.linkname = tarfile.SYMTYPE, link
    else:
        info.size = 1
    return info


def tree_cleanup_case(
    case: Case, m: Machine, tree: pathlib.Path, links: Sequence[pathlib.Path], rel: Release
) -> None:
    """`install_tree` beside a stray file and a symlink below `<command>/` removes the symlink and
    old versions, keeps the file and the symlink's target, and links into the new version."""
    (tree.parent / ".DS_Store").write_text("", encoding="utf-8")
    kept = m.home / "kept"
    kept.mkdir()
    (tree.parent / "24.10.0").symlink_to(kept)
    failure = install_tree(m, "node", NODE, rel)
    versions = sorted(p.name for p in tree.parent.iterdir())
    case(
        f"an install beside a file and a link to a directory below node/ removes the link and "
        f"24.12.0, keeps the file and the directory, and links into 24.11.1: {failure} {versions}",
        ok=failure is None
        and versions == [".DS_Store", "24.11.1"]
        and kept.is_dir()
        and all(link.readlink() == tree / "bin" / p for link, p in zip(links, NODE, strict=True)),
    )


def tree_cases(case: Case, tmp: pathlib.Path) -> None:
    """The Node.js release, a whole tree: unpacked below ~/.local/share/research-harness/node/
    <version>/ and linked into ~/.local/bin; a mismatch, an HTTP error and a second redirect write
    nothing below ~/.local; a second version replaces the first; a deep link that stays inside the
    tree installs."""
    good, newer = node_tree("24.11.1"), node_tree("24.12.0")
    deep = node_tree(
        "24.11.1", [member("node-v24.11.1-linux-x64/lib/node_modules/npm/bin/deep", "../../../../bin/node")]
    )
    files = {"/good.tar.xz": good, "/newer.tar.xz": newer, "/deep.tar.xz": deep}
    moved = {"/a.tar.xz": "/good.tar.xz", "/c.tar.xz": "/a.tar.xz"}
    with release_server(files, moved) as url:

        def release(path: str, data: bytes, version: str = "24.11.1") -> Release:
            return Release(version, f"{url}/{path}", hashlib.sha256(data).hexdigest())

        n = 0

        def machine() -> Machine:
            nonlocal n
            n += 1
            home = tmp / f"tree{n}"
            return Machine("Linux", "x86_64", "ubuntu", home, {}, tmp, ())

        m = machine()
        failure = install_tree(m, "node", NODE, release("good.tar.xz", good))
        tree = m.home / ".local" / "share" / "research-harness" / "node" / "24.11.1"
        links = [m.home / ".local" / "bin" / p for p in NODE]
        resolved = [link.resolve() for link in links]
        case(
            "the Node.js release unpacks its whole tree into ~/.local/share/research-harness/node/24.11.1/: "
            f"{failure}",
            ok=failure is None and (tree / "lib" / "node_modules" / "npm" / "bin" / "npm-cli.js").is_file(),
        )
        case(
            f"node, npm and npx in ~/.local/bin are links into the tree's bin/, and resolve: {resolved}",
            ok=all(link.is_symlink() for link in links)
            and all(link.readlink() == tree / "bin" / p for link, p in zip(links, NODE, strict=True))
            and resolved[1] == (tree / "lib" / "node_modules" / "npm" / "bin" / "npm-cli.js").resolve()
            and all(r.is_file() for r in resolved),
        )
        answer = subprocess.run(
            [str(links[0]), "--version"], capture_output=True, text=True, timeout=TIMEOUT, check=False
        ).stdout
        case(f"node --version through the link answers v24.11.1: {answer!r}", ok=answer == "v24.11.1\n")
        failure = install_tree(m, "node", NODE, release("newer.tar.xz", newer, "24.12.0"))
        versions = sorted(p.name for p in tree.parent.iterdir())
        case(
            f"a tree of another version replaces the first, and the links point at it: {failure} {versions}",
            ok=failure is None
            and versions == ["24.12.0"]
            and all(
                link.readlink() == tree.parent / "24.12.0" / "bin" / p
                for link, p in zip(links, NODE, strict=True)
            )
            and subprocess.run(
                [str(links[0]), "--version"], capture_output=True, text=True, timeout=TIMEOUT, check=False
            ).stdout
            == "v24.12.0\n",
        )

        failure = install_tree(m, "node", NODE, release("newer.tar.xz", newer, "24.12.0"))
        case(
            f"the tree of the same version again replaces itself: {failure}",
            ok=failure is None and (tree.parent / "24.12.0" / "bin" / "node").is_file(),
        )
        tree_cleanup_case(case, m, tree, links, release("good.tar.xz", good))

        m = machine()
        failure = install_tree(m, "node", NODE, release("deep.tar.xz", deep))
        tree = m.home / ".local" / "share" / "research-harness" / "node" / "24.11.1"
        link = tree / "lib" / "node_modules" / "npm" / "bin" / "deep"
        case(
            f"a link four levels deep to ../../../../bin/node stays inside the tree and installs: {failure}",
            ok=failure is None and link.is_symlink() and link.resolve() == (tree / "bin" / "node").resolve(),
        )

        m = machine()
        (m.home / ".local" / "bin").mkdir(parents=True)
        (m.home / ".local" / "bin" / "node").write_text("#!/bin/sh\necho v18.19.1\n", encoding="utf-8")
        (m.home / ".local" / "bin" / "npm.part").write_text("left by a run that stopped\n", encoding="utf-8")
        failure = install_tree(m, "node", NODE, release("good.tar.xz", good))
        link = m.home / ".local" / "bin" / "node"
        case(
            f"a node file in ~/.local/bin is replaced by the link, as a release replaces its program, and a "
            f"left .part file is no obstacle: {failure}",
            ok=failure is None and link.is_symlink() and (m.home / ".local" / "bin" / "npm").is_symlink(),
        )

        bad = Release("24.11.1", f"{url}/good.tar.xz", hashlib.sha256(good + b"x").hexdigest())
        for label, the_release, redirect in (
            ("a sha256 that differs", bad, REDIRECT),
            ("an HTTP error", release("missing.tar.xz", good), REDIRECT),
            ("a second redirect", release("c.tar.xz", good), ("http", "127.0.0.1")),
            ("a redirect to another host", release("a.tar.xz", good), REDIRECT),
        ):
            m = machine()
            failure = install_tree(m, "node", NODE, the_release, redirect=redirect)
            case(
                f"{label}: the step fails and writes nothing below ~/.local: {failure}",
                ok=failure is not None and not (m.home / ".local").exists(),
            )
        m = machine()
        failure = install_tree(m, "node", NODE, release("a.tar.xz", good), redirect=("http", "127.0.0.1"))
        case(f"one redirect to the allowed host installs the tree: {failure}", ok=failure is None)


def tree_refusal_cases(case: Case, tmp: pathlib.Path) -> None:
    """The Node.js installs that fail: no top-level directory, a top-level directory that lacks a
    program, a directory in ~/.local/bin of a program's name, a link that cannot be made, and each
    member that escapes the tree. Each writes no tree below ~/.local/share/research-harness/node/
    and no link in ~/.local/bin, and a <program>.part link that the step does not make keeps its
    target. A link of a program's name to a directory is no such obstacle: the step replaces it."""
    good = node_tree("24.11.1")
    outside = tmp / "tree-outside"
    top = "node-v24.11.1-linux-x64"
    leaves = "which leaves the tree; nothing is installed"
    # Each archive, and the text that the line of its failure holds ("" where any line will do).
    escapes = {
        "an absolute member": (node_tree("24.11.1", [member(str(outside / "absolute"))]), ""),
        "an absolute member /<top>/bin/planted, named in the line": (
            node_tree("24.11.1", [member(f"/{top}/bin/planted")]),
            f"/{top}/bin/planted",
        ),
        "a link to ../.., the directory of the versions": (
            node_tree("24.11.1", [member(f"{top}/bin/up", "../..")]),
            f"bin/up, {leaves}",
        ),
        "a link into a tree of another version": (
            node_tree("24.11.1", [member(f"{top}/bin/side", "../../24.0.0/bin/node")]),
            f"bin/side, {leaves}",
        ),
        "a link that leaves the tree and comes back by its top-level name": (
            node_tree("24.11.1", [member(f"{top}/bin/back", f"../../{top}/bin/node")]),
            f"bin/back, {leaves}",
        ),
        "a link x/../../.., in normal form ../..": (
            node_tree("24.11.1", [member(f"{top}/bin/k", "x/../../..")]),
            f"bin/k, {leaves}",
        ),
        "a member with ..": (node_tree("24.11.1", [member(f"{top}/../../escaped")]), ""),
        "a link out of the tree": (
            node_tree("24.11.1", [member(f"{top}/bin/evil", "../../../../../../../../../etc/passwd")]),
            "",
        ),
        "an absolute link": (node_tree("24.11.1", [member(f"{top}/bin/evil", "/etc/passwd")]), ""),
    }
    flat = flat_tree()
    lacking = io.BytesIO()
    with tarfile.open(fileobj=lacking, mode="w:xz") as tar:
        tar.addfile(member(f"{top}/bin/node"), io.BytesIO(b"x"))
        tar.addfile(member(f"{top}/bin/npm"), io.BytesIO(b"x"))
    files = {"/good.tar.xz": good, "/flat.tar.xz": flat, "/lacking.tar.xz": lacking.getvalue()} | {
        f"/escape{i}.tar.xz": data for i, (data, _) in enumerate(escapes.values())
    }
    with release_server(files) as url:

        def release(path: str, data: bytes) -> Release:
            return Release("24.11.1", f"{url}/{path}", hashlib.sha256(data).hexdigest())

        n = 0

        def machine() -> Machine:
            nonlocal n
            n += 1
            home = tmp / f"refused{n}"
            return Machine("Linux", "x86_64", "ubuntu", home, {}, tmp, ())

        m = machine()
        failure = install_tree(m, "node", NODE, release("flat.tar.xz", flat))
        case(
            f"an archive with no single top-level directory is refused: {failure}",
            ok=failure is not None
            and not (m.home / ".local" / "bin").exists()
            and not (m.home / ".local" / "share" / "research-harness" / "node").exists(),
        )

        m = machine()
        failure = install_tree(m, "node", NODE, release("lacking.tar.xz", lacking.getvalue()))
        case(
            f"an archive with one top-level directory that lacks bin/npx is refused: {failure}",
            ok=failure is not None
            and not (m.home / ".local" / "bin").exists()
            and not (m.home / ".local" / "share" / "research-harness" / "node").exists(),
        )

        m = machine()
        (m.home / ".local" / "bin" / "npm").mkdir(parents=True)
        (m.home / "kept").write_text("x\n", encoding="utf-8")
        (m.home / ".local" / "bin" / "node.part").symlink_to(m.home / "kept")
        failure = install_tree(m, "node", NODE, release("good.tar.xz", good))
        left = sorted(p.name for p in (m.home / ".local" / "bin").iterdir())
        case(
            f"a directory npm in ~/.local/bin fails the step before anything is installed, and a node.part "
            f"link that the step does not reach keeps its target: {failure} {left}",
            ok=failure is not None
            and left == ["node.part", "npm"]
            and (m.home / ".local" / "bin" / "node.part").readlink() == m.home / "kept"
            and (m.home / ".local" / "bin" / "npm").is_dir()
            and not (m.home / ".local" / "bin" / "npm").is_symlink()
            and not (m.home / ".local" / "share" / "research-harness" / "node").exists(),
        )

        m = machine()
        (m.home / ".local" / "bin" / "npx.part").mkdir(parents=True)
        failure = install_tree(m, "node", NODE, release("good.tar.xz", good))
        left = sorted(p.name for p in (m.home / ".local" / "bin").iterdir())
        case(
            f"a link that cannot be made fails the step and removes the links made before: {failure} {left}",
            ok=failure is not None
            and left == ["npx.part"]
            and not (m.home / ".local" / "share" / "research-harness" / "node").exists(),
        )

        m = machine()
        (m.home / "elsewhere").mkdir(parents=True)
        (m.home / ".local" / "bin").mkdir(parents=True)
        (m.home / ".local" / "bin" / "npm").symlink_to(m.home / "elsewhere")
        failure = install_tree(m, "node", NODE, release("good.tar.xz", good))
        case(
            f"a link npm to a directory is replaced by the link into the tree: {failure}",
            ok=failure is None and (m.home / ".local" / "bin" / "npm").resolve().is_file(),
        )

        for i, (label, (_, named)) in enumerate(escapes.items()):
            m = machine()
            failure = install_tree(m, "node", NODE, release(f"escape{i}.tar.xz", escapes[label][0]))
            stray = ("planted", "up", "side", "back", "k", "evil")
            strays = [str(p) for p in m.home.rglob("*") if p.name in stray]
            case(
                f"{label}: the step fails before anything is linked, and leaves no tree: {failure} {strays}",
                ok=failure is not None
                and failure.endswith("nothing is installed")
                and named in failure
                and not strays
                and not (m.home / ".local" / "bin").exists()
                and not (m.home / ".local" / "share" / "research-harness" / "node").exists()
                and not outside.exists()
                and not (m.home / ".local" / "share" / "escaped").exists()
                and not (m.home / ".local" / "share" / "research-harness" / "escaped").exists(),
            )


# The lockfile format that npm 7 and later read, and the integrity of the srt tarball that the
# supply-chain review read from the registry.
SRT_LOCKFILE_VERSION = 3
SRT_INTEGRITY = (
    "sha512-uwaZWMpoaZ8mqIsbCRwtsTMFi1eXcuKSZryjijvej63jb8y934KE3B9VMIAUZkpQOV2YECVjeJWNJccd5yz0Og=="
)
# A stub npm: it records its arguments and its working directory beside itself, then writes the
# program that `npm ci` links from the package's `bin` entry.
SRT_NPM = (
    'echo "$*" > "$0.args"; pwd -P > "$0.cwd"\n'
    '/bin/mkdir -p node_modules/.bin && printf "#!/bin/sh\\n" > node_modules/.bin/srt '
    "&& /bin/chmod 755 node_modules/.bin/srt"
)
# The stderr of three failures of `npm ci` that npm 11.20.0 wrote, line for line, with the log path
# as `{log}`: the registry out of reach, a tarball whose sha512 differs from the lockfile's, and a
# package.json out of step with its lockfile, whose usage block keeps its first and last lines.
NPM_ENOTFOUND = """npm error code ENOTFOUND
npm error syscall getaddrinfo
npm error errno ENOTFOUND
npm error network request to https://registry.npmjs.org/zod/-/zod-3.25.76.tgz failed, reason: \
getaddrinfo ENOTFOUND registry.npmjs.org
npm error network This is a problem related to network connectivity.
npm error network In most cases you are behind a proxy or have bad network settings.
npm error network
npm error network If you are behind a proxy, please make sure that the 'proxy' config is set properly.  \
See: 'npm help config'
npm error A complete log of this run can be found in: {log}
"""
NPM_SHA = "sha512-" + "A" * 86 + "=="
NPM_EINTEGRITY = f"""npm warn tarball tarball data for zod@https://registry.npmjs.org/zod/-/zod-3.25.76.tgz \
({NPM_SHA}) seems to be corrupted. Trying again.
npm warn tarball tarball data for zod@https://registry.npmjs.org/zod/-/zod-3.25.76.tgz \
({NPM_SHA}) seems to be corrupted. Trying again.
npm error code EINTEGRITY
npm error {NPM_SHA} integrity checksum failed when using sha512: wanted {NPM_SHA} but got \
sha512-gzUt/qt81nXsFGKIFcC3YnfEAx5NkunCfnDlvuBSSFS02bcXu4Lmea0AFIUwbLWxWPx3d9p8S5QoaujKcNQxcQ==. \
(583600 bytes)
npm notice
npm notice New major version of npm available! 11.20.0 -> 12.2.2
npm notice Changelog: https://github.com/npm/cli/releases/tag/v12.2.2
npm notice To update run: npm install -g npm@12.2.2
npm notice
npm error A complete log of this run can be found in: {{log}}
"""
NPM_EUSAGE = """npm error code EUSAGE
npm error
npm error `npm ci` can only install packages when your package.json and package-lock.json or \
npm-shrinkwrap.json are in sync. Please update your lock file with `npm install` before continuing.
npm error
npm error Invalid: lock file's @anthropic-ai/sandbox-runtime@0.0.84 does not satisfy \
@anthropic-ai/sandbox-runtime@0.0.83
npm error
npm error Clean install a project
npm error Run "npm help ci" for more info
npm error A complete log of this run can be found in: {log}
"""


def installed_srt(home: pathlib.Path, version: str) -> pathlib.Path:
    """The tree of srt `version` below `home` as `install_srt` leaves it: the shipped package and
    lockfile, a stub program, and ~/.local/bin/srt linked to the program, which it returns."""
    target = home / TREE_ROOT / "srt" / version
    (target / "node_modules" / ".bin").mkdir(parents=True)
    for name in SRT_FILES:
        shutil.copyfile(SRT / name, target / name)
    program = target / "node_modules" / ".bin" / "srt"
    program.write_text("#!/bin/sh\n", encoding="utf-8")
    link = home / ".local" / "bin" / "srt"
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(program)
    return program


def srt_file_cases(case: Case, tmp: pathlib.Path) -> None:
    """sandbox/srt/: the package that pins srt and overrides node-forge, its lockfile, and the
    version that the step reads from it."""
    version = srt_version()
    package = jsonio.load(SRT / "package.json")
    case(
        f"sandbox/srt/package.json is private, pins srt 0.0.84 alone and overrides node-forge to 1.4.1: "
        f"{version} {package}",
        ok=version == "0.0.84"
        and package.get("private") is True
        and package.get("dependencies") == {SRT_PACKAGE: "0.0.84"}
        and package.get("overrides") == {"node-forge": "1.4.1"},
    )
    lock = jsonio.load(SRT / "package-lock.json")
    raw = lock.get("packages")
    packages = cast("dict[str, dict[str, object]]", raw if isinstance(raw, dict) else {})
    locked = {name.removeprefix("node_modules/"): entry for name, entry in packages.items() if name}
    srt = locked.get(SRT_PACKAGE, {})
    case(
        f"the lockfile, version 3, holds srt 0.0.84 with the review's integrity, node-forge 1.4.1 and "
        f"three more packages: {sorted(locked)}",
        ok=lock.get("lockfileVersion") == SRT_LOCKFILE_VERSION
        and set(locked) == {SRT_PACKAGE, "node-forge", "zod", "commander", "@pondwader/socks5-server"}
        and srt.get("version") == "0.0.84"
        and srt.get("integrity") == SRT_INTEGRITY
        and locked["node-forge"].get("version") == "1.4.1",
    )
    case(
        "each package of the lockfile comes from registry.npmjs.org with a sha512 integrity and has no "
        "install script",
        ok=bool(locked)
        and all(
            str(entry.get("resolved", "")).startswith("https://registry.npmjs.org/")
            and str(entry.get("integrity", "")).startswith("sha512-")
            and not entry.get("hasInstallScript")
            for entry in locked.values()
        ),
    )
    for name, value in (("a range", "^0.0.84"), ("a tag", "latest")):
        source = tmp / f"srt-{name.replace(' ', '-')}"
        source.mkdir()
        (source / "package.json").write_text(
            json.dumps({"private": True, "dependencies": {SRT_PACKAGE: value}}), encoding="utf-8"
        )
        try:
            got = srt_version(source)
        except HarnessError as e:
            got = str(e)
        case(f"a package.json that pins srt to {name} exits 2 naming it: {got}", ok=repr(value) in got)


def srt_plan_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The srt step in the plan: after the installers and before the harness steps with each
    frontend, none with no frontend, and none with the tree of the shipped lockfile in place; a
    whole run installs it."""
    version = srt_version()
    root = TREE_ROOT / "srt" / version

    def srt_lines(lines: Sequence[str]) -> list[str]:
        return [line for line in lines if line.startswith("npm ci --ignore-scripts")]

    s = scratch(tmp, "srt-plan", MACOS_FAKES, srt=False)
    s.fake("apt-cache", 'echo "  Candidate: 9.9-1"')
    claude = profile_module.Setup(frontends=("claude",), components=())
    for system in ("Darwin", "Linux"):
        lines = shows(s.machine(system), claude, s.options(), pins)
        at = next((i for i, line in enumerate(lines) if line.startswith("npm ci --ignore-scripts")), -1)
        installer = next((i for i, line in enumerate(lines) if "claude.ai/install.sh" in line), -1)
        case(
            f"{system}: one srt step names npm ci --ignore-scripts and ~/{root}, after the installers and "
            f"before harness install: {lines}",
            ok=len(srt_lines(lines)) == 1
            and f"~/{root}" in lines[at]
            and -1 < installer < at < lines.index("harness install --apply"),
        )
    for frontend in frontends.FRONTENDS:
        lines = shows(
            s.machine(), profile_module.Setup(frontends=(frontend,), components=()), s.options(), pins
        )
        case(f"{frontend} alone plans the srt step: {srt_lines(lines)}", ok=len(srt_lines(lines)) == 1)
    lines = shows(s.machine(), profile_module.Setup(frontends=(), components=("julia",)), s.options(), pins)
    case(f"no frontend plans no srt step: {srt_lines(lines)}", ok=not srt_lines(lines))

    program = installed_srt(s.home, version)
    lines = shows(s.machine(), profile_module.Setup(), s.options(), pins)
    case(f"with the shipped lockfile's tree linked, no srt step: {srt_lines(lines)}", ok=not srt_lines(lines))
    code, out = attempt(s.machine(), s.options(dry_run=True), pins=pins)
    case(f"and the dry run shows none: {code}", ok=code == "0" and "npm ci" not in out)
    lock = program.parents[2] / "package-lock.json"
    lock.write_bytes(lock.read_bytes() + b"\n")
    lines = shows(s.machine(), profile_module.Setup(), s.options(), pins)
    case(
        f"an installed lockfile of other bytes plans the step: {srt_lines(lines)}",
        ok=len(srt_lines(lines)) == 1,
    )
    shutil.copyfile(SRT / "package-lock.json", lock)
    link = s.home / ".local" / "bin" / "srt"
    link.unlink()
    link.symlink_to(s.home / "elsewhere")
    lines = shows(s.machine(), profile_module.Setup(), s.options(), pins)
    case(f"a link to another target plans the step: {srt_lines(lines)}", ok=len(srt_lines(lines)) == 1)
    link.unlink()
    link.symlink_to(program)
    program.unlink()
    lines = shows(s.machine(), profile_module.Setup(), s.options(), pins)
    case(f"a tree without its program plans the step: {srt_lines(lines)}", ok=len(srt_lines(lines)) == 1)

    s = scratch(tmp, "srt-run", MACOS_FAKES, srt=False)
    s.fake("node", 'echo "v22.12.0"')
    s.fake("npm", SRT_NPM)
    chosen_profile(s, claude)
    code, out = attempt(s.machine(), s.options(), pins=pins)
    link = s.home / ".local" / "bin" / "srt"
    case(
        f"a whole run with a stub npm installs srt and links it: {code} {out[-300:]!r}",
        ok=code == "0"
        and link.is_symlink()
        and link.readlink() == s.home / root / "node_modules" / ".bin" / "srt",
    )
    lines = shows(s.machine(), claude, s.options(), pins)
    case(f"the plan after that run has no srt step: {srt_lines(lines)}", ok=not srt_lines(lines))


def rtk_trust_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The step that creates RTK's trust store: planned on Linux with a frontend and no store,
    after the srt step and before harness install; not on macOS, with no frontend, or with a store
    in place, also a link; and the step creates the store with RTK_TRUST_EMPTY and mode 600, and
    the directories above it with mode 700."""
    s = scratch(tmp, "rtk-trust", LINUX_FAKES, srt=False)
    s.fake("apt-cache", 'echo "  Candidate: 9.9-1"')
    s.fake("brew", "exit 0")
    store = s.home / RTK_TRUST
    store.unlink()
    store.parent.rmdir()
    store.parent.parent.rmdir()
    claude = profile_module.Setup(frontends=("claude",), components=())

    def rtk_lines(lines: Sequence[str]) -> list[str]:
        return [line for line in lines if line.startswith(f"create {store}")]

    lines = shows(s.machine("Linux"), claude, s.options(), pins)
    at = next((i for i, line in enumerate(lines) if line.startswith(f"create {store}")), -1)
    srt = next((i for i, line in enumerate(lines) if line.startswith("npm ci --ignore-scripts")), -1)
    case(
        f"Linux: one step creates RTK's trust store, after the srt step and before harness install: {lines}",
        ok=len(rtk_lines(lines)) == 1 and -1 < srt < at < lines.index("harness install --apply"),
    )
    for system, choice, label in (
        ("Darwin", claude, "macOS"),
        ("Linux", profile_module.Setup(frontends=(), components=("julia",)), "no frontend"),
    ):
        lines = shows(s.machine(system), choice, s.options(), pins)
        case(
            f"{label}: a plan with no step for RTK's trust store: {lines}",
            ok="harness install --apply" in lines and not rtk_lines(lines),
        )
    linux, options = s.machine("Linux"), s.options()
    loaded = profile_module.load(options.profile, home=str(linux.home))
    plan_steps = plan(linux, claude, loaded, options, pins).steps
    step = next((st for st in plan_steps if st.show.startswith(f"create {store}")), None)
    failed = step.action() if step else "no step"
    case(
        f"the step creates the store with no filter, mode 600, and its directories mode 700: {failed}",
        ok=failed is None
        and store.is_file()
        and store.read_text(encoding="utf-8") == RTK_TRUST_EMPTY
        and oct(store.stat().st_mode & 0o777) == "0o600"
        and all(oct(d.stat().st_mode & 0o777) == "0o700" for d in (store.parent, store.parent.parent)),
    )
    lines = shows(s.machine("Linux"), claude, s.options(), pins)
    case(f"with the store in place, no step: {rtk_lines(lines)}", ok=not rtk_lines(lines))
    store.unlink()
    store.symlink_to(s.home / "elsewhere")
    lines = shows(s.machine("Linux"), claude, s.options(), pins)
    case(f"a link at the store's path, no step: {rtk_lines(lines)}", ok=not rtk_lines(lines))
    # A write that fails before its rename leaves no store, not an empty one, on which RTK warns.
    store.unlink()
    plan_steps = plan(linux, claude, loaded, options, pins).steps
    step = next((st for st in plan_steps if st.show.startswith(f"create {store}")), None)
    with mock.patch.object(os, "fsync", side_effect=OSError(28, "No space left on device")):
        failed = step.action() if step else "no step"
    case(
        f"a write that fails leaves no store and no temporary file, and the step names the cause: {failed}",
        ok=failed is not None
        and "No space left on device" in failed
        and not store.exists(follow_symlinks=False)
        and not [p for p in store.parent.iterdir() if p.name.startswith(".trusted_filters")],
    )


def missing_file_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The steps of `missing_file_step`: `rtk_trust_cases` and `omp_config_cases`."""
    rtk_trust_cases(case, tmp, pins)
    omp_config_cases(case, tmp, pins)


def omp_config_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The step that creates oh-my-pi's settings file: planned on Linux with omp and no file, after
    RTK's trust store step and before harness install; not on macOS, without omp, or with a file or
    a link in place; and the step creates the file with OMP_CONFIG_EMPTY and mode 600, and the
    directories above it with mode 700. `rtk_trust_cases` checks the failed write that both steps
    share."""
    s = scratch(tmp, "omp-config", LINUX_FAKES, srt=False)
    s.fake("apt-cache", 'echo "  Candidate: 9.9-1"')
    s.fake("brew", "exit 0")
    config = s.home / OMP_CONFIG
    config.unlink()
    config.parent.rmdir()
    config.parent.parent.rmdir()
    (s.home / RTK_TRUST).unlink()
    omp = profile_module.Setup(frontends=("omp",), components=())

    def omp_lines(lines: Sequence[str]) -> list[str]:
        return [line for line in lines if line.startswith(f"create {config}")]

    lines = shows(s.machine("Linux"), omp, s.options(), pins)
    at = next((i for i, line in enumerate(lines) if line.startswith(f"create {config}")), -1)
    rtk = next((i for i, line in enumerate(lines) if line.startswith(f"create {s.home / RTK_TRUST}")), -1)
    case(
        f"Linux: one step creates oh-my-pi's settings file, after RTK's and before harness install: {lines}",
        ok=len(omp_lines(lines)) == 1 and -1 < rtk < at < lines.index("harness install --apply"),
    )
    for system, choice, label in (
        ("Darwin", omp, "macOS"),
        ("Linux", profile_module.Setup(frontends=("claude",), components=()), "no omp"),
    ):
        lines = shows(s.machine(system), choice, s.options(), pins)
        case(
            f"{label}: a plan with no step for oh-my-pi's settings file: {lines}",
            ok="harness install --apply" in lines and not omp_lines(lines),
        )
    linux, options = s.machine("Linux"), s.options()
    loaded = profile_module.load(options.profile, home=str(linux.home))
    plan_steps = plan(linux, omp, loaded, options, pins).steps
    step = next((st for st in plan_steps if st.show.startswith(f"create {config}")), None)
    failed = step.action() if step else "no step"
    case(
        f"the step creates the settings file with no setting, mode 600, its directories mode 700: {failed}",
        ok=failed is None
        and config.is_file()
        and config.read_text(encoding="utf-8") == OMP_CONFIG_EMPTY
        and oct(config.stat().st_mode & 0o777) == "0o600"
        and all(oct(d.stat().st_mode & 0o777) == "0o700" for d in (config.parent, config.parent.parent)),
    )
    lines = shows(s.machine("Linux"), omp, s.options(), pins)
    case(f"with the settings file in place, no step: {omp_lines(lines)}", ok=not omp_lines(lines))
    config.unlink()
    config.symlink_to(s.home / "elsewhere")
    lines = shows(s.machine("Linux"), omp, s.options(), pins)
    case(f"a link at the settings file's path, no step: {omp_lines(lines)}", ok=not omp_lines(lines))


def srt_scratch(tmp: pathlib.Path, name: str, node: str = "v22.12.0", npm: str = SRT_NPM) -> Scratch:
    """A Scratch without srt, whose stub node prints `node` and whose stub npm runs `npm`."""
    s = scratch(tmp, f"srt-{name}", MACOS_FAKES, srt=False)
    s.fake("node", f'echo "{node}"')
    s.fake("npm", npm)
    return s


def listing(directory: pathlib.Path) -> list[str]:
    """The sorted names in `directory`; none where it is no directory."""
    return sorted(p.name for p in directory.iterdir()) if directory.is_dir() else []


def srt_target(s: Scratch, version: str) -> pathlib.Path:
    """The directory of srt `version` in the home of `s`."""
    return s.home / TREE_ROOT / "srt" / version


def srt_linked(s: Scratch) -> str:
    """The target of ~/.local/bin/srt in the home of `s`; "" where it is no link."""
    link = s.home / ".local" / "bin" / "srt"
    return str(link.readlink()) if link.is_symlink() else ""


def srt_install_cases(case: Case, tmp: pathlib.Path) -> None:
    """`install_srt` with a stub npm and node: a fresh install, an upgrade, a file at the link, and a
    tree of the same version with another lockfile."""
    version = srt_version()
    s = srt_scratch(tmp, "fresh")
    failure = install_srt(s.machine(), version)
    args = (s.bin / "npm.args").read_text(encoding="utf-8").strip() if (s.bin / "npm.args").exists() else ""
    cwd = pathlib.Path((s.bin / "npm.cwd").read_text(encoding="utf-8").strip()) if args else pathlib.Path()
    case(
        f"npm runs as npm ci --ignore-scripts --no-audit --no-fund, in a scratch directory beside srt/: "
        f"{failure} {args!r} {cwd}",
        ok=failure is None
        and args == "ci --ignore-scripts --no-audit --no-fund"
        and cwd.parent == s.home / TREE_ROOT
        and cwd.name != "srt",
    )
    t = srt_target(s, version)
    case(
        f"srt/{version}/ holds the two shipped files and node_modules/.bin/srt, ~/.local/bin/srt links to "
        f"it, and no scratch directory is left: {listing(t)} {srt_linked(s)} {listing(s.home / TREE_ROOT)}",
        ok=all((t / n).is_file() and (t / n).read_bytes() == (SRT / n).read_bytes() for n in SRT_FILES)
        and (t / "node_modules" / ".bin" / "srt").is_file()
        and srt_linked(s) == str(t / "node_modules" / ".bin" / "srt")
        and listing(s.home / TREE_ROOT) == ["srt"]
        and listing(s.home / ".local" / "bin") == ["srt"],
    )

    s = srt_scratch(tmp, "upgrade")
    installed_srt(s.home, "0.0.79")
    failure = install_srt(s.machine(), version)
    t = srt_target(s, version)
    case(
        f"an upgrade removes 0.0.79 and links into {version}: {failure} {listing(t.parent)} {srt_linked(s)}",
        ok=failure is None
        and listing(t.parent) == [version]
        and srt_linked(s) == str(t / "node_modules" / ".bin" / "srt"),
    )

    s = srt_scratch(tmp, "upgrade-others")
    installed_srt(s.home, "0.0.79")
    t = srt_target(s, version)
    (t.parent / ".DS_Store").write_text("", encoding="utf-8")
    (s.root / "kept").mkdir()
    (t.parent / "0.0.78").symlink_to(s.root / "kept")
    failure = install_srt(s.machine(), version)
    case(
        f"an upgrade beside a file and a link to a directory below srt/ removes the link and 0.0.79, keeps "
        f"the file and the directory, and links into {version}: {failure} {listing(t.parent)}",
        ok=failure is None
        and listing(t.parent) == [".DS_Store", version]
        and (s.root / "kept").is_dir()
        and srt_linked(s) == str(t / "node_modules" / ".bin" / "srt"),
    )

    s = srt_scratch(tmp, "no-lockfile")
    source = s.root / "srt-source"
    source.mkdir()
    shutil.copyfile(SRT / "package.json", source / "package.json")
    work = s.root / "srt-work"
    work.mkdir()
    failure = npm_ci(s.machine(), str(s.bin / "npm"), source, work) or ""
    case(
        f"a package without its lockfile fails before npm runs, naming the file: {failure}",
        ok=failure.startswith(f"cannot copy {source / 'package-lock.json'}")
        and not (s.bin / "npm.args").exists(),
    )

    s = srt_scratch(tmp, "file")
    (s.home / ".local" / "bin").mkdir(parents=True)
    (s.home / ".local" / "bin" / "srt").write_text("#!/bin/sh\n", encoding="utf-8")
    failure = install_srt(s.machine(), version)
    case(
        f"a file at ~/.local/bin/srt is replaced by the link: {failure} {srt_linked(s)}",
        ok=failure is None and srt_linked(s) == str(srt_target(s, version) / "node_modules" / ".bin" / "srt"),
    )

    s = srt_scratch(tmp, "again")
    installed_srt(s.home, version)
    t = srt_target(s, version)
    (t / "package-lock.json").write_text("{}\n", encoding="utf-8")
    failure = install_srt(s.machine(), version)
    case(
        f"a tree of the same version with another lockfile is replaced by the new tree: {failure}",
        ok=failure is None
        and (t / "package-lock.json").read_bytes() == (SRT / "package-lock.json").read_bytes()
        and listing(t.parent) == [version]
        and listing(s.home / TREE_ROOT) == ["srt"],
    )


def srt_refusal_cases(case: Case, tmp: pathlib.Path) -> None:
    """Each failure of `install_srt`: the installed version stays linked, and no scratch directory,
    no other version and no srt.part link is left; a failure before npm runs no npm."""
    version = srt_version()

    def kept(s: Scratch, old: pathlib.Path) -> bool:
        """0.0.79 is still installed and linked, and nothing else is below the root or in ~/.local/bin."""
        return (
            srt_linked(s) == str(old)
            and listing(srt_target(s, version).parent) == ["0.0.79"]
            and listing(s.home / TREE_ROOT) == ["srt"]
            and listing(s.home / ".local" / "bin") == ["srt"]
        )

    for name, stderr, holds, lacks in (
        (
            "ENOTFOUND",
            NPM_ENOTFOUND,
            ("code ENOTFOUND", "network request to https://registry.npmjs.org/zod/-/zod-3.25.76.tgz failed"),
            ("A complete log", "syscall"),
        ),
        (
            "EUSAGE",
            NPM_EUSAGE,
            ("code EUSAGE", "can only install packages when your package.json and package-lock.json"),
            ("A complete log", "Invalid:", "help ci"),
        ),
        (
            "EINTEGRITY",
            NPM_EINTEGRITY,
            ("code EINTEGRITY", "integrity checksum failed when using sha512"),
            ("A complete log", "notice", "warn"),
        ),
        ("no npm error line", "node: bad option: --x\n", ("exits 1: node: bad option: --x;",), ()),
        ("empty stderr", "", ("exits 1 with an empty stderr; nothing is installed",), (": ;", ":;")),
        (
            "a byte that is not UTF-8",
            b"npm error code E\xffX\nnpm error boom\n",
            ("code E\ufffdX", "boom"),
            (),
        ),
    ):
        s = srt_scratch(tmp, f"fail-{name.replace(' ', '-')}")
        recorded = s.root / "npm-stderr.txt"
        recorded.write_bytes(
            stderr
            if isinstance(stderr, bytes)
            else stderr.format(log=s.root / "npm-cache" / "_logs" / "debug-0.log").encode()
        )
        s.fake("npm", f'/bin/cat "{recorded}" >&2; exit 1')
        old = installed_srt(s.home, "0.0.79")
        failure = install_srt(s.machine(), version) or ""
        case(
            f"npm exiting 1 with the stderr of {name} fails the step naming npm's cause, and keeps 0.0.79 "
            f"linked: {failure}",
            ok=all(h in failure for h in holds) and not any(x in failure for x in lacks) and kept(s, old),
        )
    log = "npm error A complete log of this run can be found in: /x/_logs/debug-0.log"
    for stderr, want in (
        (
            NPM_ENOTFOUND.format(log="/x/_logs/debug-0.log"),
            "code ENOTFOUND; network request to https://registry.npmjs.org/zod/-/zod-3.25.76.tgz failed, "
            "reason: getaddrinfo ENOTFOUND registry.npmjs.org",
        ),
        (f"npm error code E401\n{log}\n", "code E401"),
        (f"first\nsecond\n{log}\n", "second"),
        (f"{log}\n", log),
        ("npm errors are here\n", "npm errors are here"),
        ("\n  \n", ""),
    ):
        got = npm_cause(stderr)
        case(f"npm_cause reads {stderr[:40]!r}… as {want!r}: {got!r}", ok=got == want)
    s = srt_scratch(tmp, "unstartable")
    (s.bin / "npm").write_text("#!/nonexistent/interpreter\n", encoding="utf-8")
    old = installed_srt(s.home, "0.0.79")
    failure = install_srt(s.machine(), version) or ""
    case(
        f"an npm that cannot start fails the step, and keeps 0.0.79 linked: {failure}",
        ok=failure.startswith("cannot run npm ci") and kept(s, old),
    )
    s = srt_scratch(tmp, "no-npm")
    (s.bin / "npm").unlink()
    old = installed_srt(s.home, "0.0.79")
    failure = install_srt(s.machine(), version)
    case(
        f"no npm on the PATH fails the step naming Node.js and npm, and keeps 0.0.79 linked: {failure}",
        ok=failure is not None and "Node.js" in failure and "npm" in failure and kept(s, old),
    )
    s = srt_scratch(tmp, "no-program", npm="exit 0")
    old = installed_srt(s.home, "0.0.79")
    failure = install_srt(s.machine(), version)
    case(
        f"npm exiting 0 without node_modules/.bin/srt fails the step, and keeps 0.0.79 linked: {failure}",
        ok=failure is not None and "node_modules/.bin/srt" in failure and kept(s, old),
    )
    s = srt_scratch(tmp, "signal", npm=f"{SRT_NPM}\nkill -9 $$")
    old = installed_srt(s.home, "0.0.79")
    failure = install_srt(s.machine(), version)
    case(
        f"npm killed by a signal after it made the program fails the step, and keeps 0.0.79 linked: "
        f"{failure}",
        ok=failure is not None and kept(s, old),
    )
    s = srt_scratch(tmp, "srt-file")
    (s.home / TREE_ROOT).mkdir(parents=True)
    (s.home / TREE_ROOT / "srt").write_text("", encoding="utf-8")
    failure = install_srt(s.machine(), version)
    case(
        f"a file at srt/ fails the step after npm, removes the scratch directory and the srt.part link, and "
        f"leaves ~/.local/bin empty: {failure} {listing(s.home / TREE_ROOT)} "
        f"{listing(s.home / '.local' / 'bin')}",
        ok=failure is not None
        and str(srt_target(s, version)) in failure
        and listing(s.home / TREE_ROOT) == ["srt"]
        and listing(s.home / ".local" / "bin") == [],
    )

    for node in ("v22.11.0", "v20.16.0", ""):
        s = srt_scratch(tmp, f"node-{node or 'none'}", node)
        if not node:
            (s.bin / "node").unlink()
        failure = install_srt(s.machine(), version)
        case(
            f"node {node or 'missing'} fails the step naming 22.12 and the version found, runs no npm, and "
            f"writes nothing: {failure}",
            ok=failure is not None
            and "22.12" in failure
            and node.removeprefix("v") in failure
            and not (s.bin / "npm.args").exists()
            and not (s.home / TREE_ROOT / "srt").exists()
            and not (s.home / ".local" / "bin").exists(),
        )

    s = srt_scratch(tmp, "dir")
    link = s.home / ".local" / "bin" / "srt"
    link.mkdir(parents=True)
    failure = install_srt(s.machine(), version)
    case(
        f"a directory at ~/.local/bin/srt fails the step naming it, and writes nothing below srt/: {failure}",
        ok=failure is not None
        and str(link) in failure
        and link.is_dir()
        and not link.is_symlink()
        and listing(s.home / TREE_ROOT) == []
        and listing(s.home / ".local" / "bin") == ["srt"],
    )


def ubuntu_2404_cases(case: Case, tmp: pathlib.Path) -> None:
    """One run on a model of Ubuntu 24.04: its os-release, an apt candidate nodejs 18.19.1, a
    python3 3.12.3 and the Node.js release on a local server. The plan installs Node.js from the
    release, the dry run lists that step, the step installs the tree, the next plan has no such step,
    and `harness doctor` with an environment interpreter of 3.14 prints no FAIL on the lines Python,
    Python environment and Node.js."""
    s = scratch(tmp, "ubuntu-2404", LINUX_FAKES)
    os_release = s.root / "os-release"
    os_release.write_text(
        'PRETTY_NAME="Ubuntu 24.04.5 LTS"\nNAME="Ubuntu"\nVERSION_ID="24.04"\nID=ubuntu\nID_LIKE=debian\n',
        encoding="utf-8",
    )
    s.fake(
        "apt-cache",
        'case "$2" in nodejs) echo "  Candidate: 18.19.1+dfsg-6ubuntu5";; '
        '*) echo "  Candidate: 9.9.9-1";; esac',
    )
    s.fake("python3", 'echo "Python 3.12.3"')
    data = node_tree("24.11.1")
    with release_server({"/node.tar.xz": data}) as url:
        offline = offline_pins(load_pins())
        node = Release("24.11.1", f"{url}/node.tar.xz", hashlib.sha256(data).hexdigest())
        pins = Pins(
            offline.minimum, {**offline.releases, "Node.js": {"linux-x86_64": node, "linux-aarch64": node}}
        )
        machine = s.machine("Linux", "x86_64", distro(os_release))
        loaded = profile_module.load(s.profile, home=str(s.home))
        the_plan = plan(machine, profile_module.Setup(), loaded, s.options(), pins)
        steps = [step for step in the_plan.steps if step.show.startswith("install node 24.11.1 ")]
        apt_lines = [step.show for step in the_plan.steps if step.show.startswith("sudo apt-get")]
        case(
            "Ubuntu 24.04 with nodejs 18.19.1: the plan installs the Node.js release, apt installs no "
            f"nodejs, and no line by hand names Node.js: {[step.show for step in steps]} {apt_lines} "
            f"{the_plan.by_hand}",
            ok=distro(os_release) == "ubuntu"
            and len(steps) == 1
            and "~/.local/share/research-harness/node/24.11.1" in steps[0].show
            and node.sha256 in steps[0].show
            and not any("nodejs" in line.split() for line in apt_lines)
            and not any("Node.js" in line for line in the_plan.by_hand),
        )
        code, out = attempt(machine, s.options(dry_run=True), pins=pins)
        case(
            f"the dry run lists the Node.js release step: {code}",
            ok=code == "0" and "install node 24.11.1 from " in out,
        )
        failure = steps[0].action() if steps else "no step"
        case(f"the step installs the Node.js tree: {failure}", ok=failure is None)
        lines = shows(machine, profile_module.Setup(), s.options(), pins)
        case(
            f"with the tree of the pinned version linked, the plan has no Node.js step: {lines}",
            ok=not any(line.startswith("install node ") for line in lines),
        )
    environment = s.root / "python-env"
    (environment / "bin").mkdir(parents=True)
    interpreter = environment / "bin" / "python"
    interpreter.write_text("#!/bin/sh\necho 3.14.8\n", encoding="utf-8")
    interpreter.chmod(0o755)
    env = {"HOME": str(s.home), "PATH": machine.env["PATH"], "RESEARCH_HARNESS_PYTHON": str(environment)}
    with mock.patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(io.StringIO()):
        d = doctor_module.Doctor(argparse.Namespace(profile=str(s.profile), models=None))
        results = [
            cast("tuple[str, str, str]", d.tool(*t))
            for t in doctor_module.TOOLS
            if t[0] in ("Python", "Node.js")
        ]
        results.append(cast("tuple[str, str, str]", d.python_environment()))
    statuses = {name: status for status, name, _ in results}
    case(
        "harness doctor on the same machine, with an environment interpreter of 3.14: no FAIL on Python, "
        f"Python environment and Node.js: {results}",
        ok=set(statuses) == {"Python", "Python environment", "Node.js"}
        and "FAIL" not in statuses.values()
        and statuses["Node.js"] == "PASS",
    )


def interactive_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """In a terminal: a new profile from the example, the choices, [setup] written, the y/N."""
    s = scratch(tmp, "ask", MACOS_FAKES)
    s.profile.unlink()
    s.models.unlink()
    answers = ("", "", "me, my-org", "", "", "1 3", "3", "y")
    code, _ = attempt(s.machine(), s.options(yes=False), Asker(*answers, "n"), terminal=True, pins=pins)
    case(
        f"the answer n to the plan changes nothing: {code} {s.calls()}",
        ok=code == "0"
        and not s.profile.exists()
        and not s.models.exists()
        and not any(c.startswith(CHANGING) for c in s.calls()),
    )
    asker = Asker(*answers, "y")
    code, _ = attempt(s.machine(), s.options(yes=False), asker, terminal=True, pins=pins)
    asked = [q.split(",")[0].split(" [")[0] for q in asker.questions]
    case(
        f"setup asks for the five keys with no default, the frontends, the components, develop and the "
        f"plan: {asked}",
        ok=len(asker.questions) == len(profile_module.REQUIRED) + 4
        and asked[: len(profile_module.REQUIRED)] == list(profile_module.REQUIRED),
    )
    try:
        loaded = profile_module.load(s.profile, home=str(s.home))
        got: object = (loaded.org, loaded.setup, loaded.memory_project)
    except HarnessError as e:
        got = str(e)
    case(
        f"the new profile holds the answers, the example's values for the empty ones, and [setup]: "
        f"{code} {got}",
        ok=code == "0"
        and got
        == (
            ("me", "my-org"),
            profile_module.Setup(frontends=("claude", "omp"), components=("rtk",), develop=True),
            "-home-example-Research",
        ),
    )
    case("models.toml is copied from the example", ok=s.models.read_bytes() == MODELS.read_bytes())
    case("the plan ran: harness install --apply", ok="harness install --apply" in s.calls())

    text = 'a = 1\n\n[setup]\n# kept\nfrontends = [\n  "claude",\n]\ncomponents = []\ndevelop = true\n'
    new = with_setup(text, profile_module.Setup(frontends=("omp",), components=("jq",)))
    case(
        f"with_setup replaces each key in place, a list of several lines whole, and drops a false "
        f"develop: {new!r}",
        ok=new == 'a = 1\n\n[setup]\n# kept\nfrontends = ["omp"]\ncomponents = ["jq"]\n',
    )
    new = with_setup("a = 1\n", profile_module.Setup(frontends=(), components=(), develop=True))
    case(
        f"with_setup adds a table where there is none: {new!r}",
        ok=new == "a = 1\n\n[setup]\nfrontends = []\ncomponents = []\ndevelop = true\n",
    )


def explained(answers: Sequence[str]) -> tuple[list[tuple[str, str]], str]:
    """`new_profile` of the example with `answers`: each question with the output printed since the
    question before it, and the profile's text, or the message with which it exits 2."""
    out, asker, seen = io.StringIO(), Asker(*answers), list[tuple[str, str]]()

    def ask(question: str) -> str:
        printed = out.getvalue()
        seen.append((question, printed[sum(len(p) for _, p in seen) :]))
        return asker(question)

    with contextlib.redirect_stdout(out):
        try:
            text = new_profile(profile_module.DUMMY.read_text(encoding="utf-8"), ask)
        except HarnessError as e:
            text = f"exit 2: {e}"
    return seen, text


def question_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The explanation before each question, and the answers to a list question."""
    names = (*frontends.FRONTENDS, *profile_module.COMPONENTS)
    questions = ("frontends", "components", "develop")
    missing = [n for n in (*profile_module.REQUIRED, *names, *questions) if not EXPLAINED.get(n)]
    case(
        f"EXPLAINED holds one explanation for each REQUIRED key, frontend and component, and for the "
        f"lists and develop: missing {missing}",
        ok=not missing and all(all(EXPLAINED[n]) for n in EXPLAINED),
    )
    long = [k for k in profile_module.REQUIRED if len(EXPLAINED.get(k, ())) > EXPLAINED_LINES]
    long += [n for n in names if len(EXPLAINED.get(n, ())) > 1]
    case(
        f"each explanation of a REQUIRED key has at most three lines, and each frontend and component "
        f"one: longer {long}",
        ok=not long,
    )

    seen, _ = explained([""] * len(profile_module.REQUIRED))
    before = [p.splitlines() for _, p in seen]
    case(
        f"before each question of new_profile, setup prints its key's explanation and nothing else: {before}",
        ok=len(seen) == len(profile_module.REQUIRED)
        and before == [list(EXPLAINED[k]) for k in profile_module.REQUIRED],
    )
    prompts = {q.split(",")[0]: q for q, _ in seen}
    case(
        f"the prompt of each list says that the answer replaces the example list: {prompts}",
        ok=all(
            ("replaces the example list" in q) == (profile_module.REQUIRED[k] != profile_module.STRING)
            for k, q in prompts.items()
        ),
    )

    # (a list key, an answer to it, the list that the profile holds after it, the item that a
    # refusal names)
    for key, answer, want, named in (
        ("org", '["a", "b"]', ["a", "b"], ""),
        ("org", "a, b", ["a", "b"], ""),
        ("org", " a ,b,, ", ["a", "b"], ""),
        ("leak", '["a,b", "c"]', ["a,b", "c"], ""),
        ("org", '["a"', ["x"], '["a"'),
        ("org", '"a"', ["x"], '"a"'),
        ("org", "[1, 2]", ["x"], "[1, 2]"),
        ("org", '[["a"]]', ["x"], '[["a"]]'),
        ("org", '["a"] b', ["x"], '["a"] b'),
        ("org", "[]", ["x"], "[]"),
        ("org", ",, ,", ["x"], ",, ,"),
        ("org", "a, b]", ["x"], "b]"),
        ("org", "it's", ["x"], "it's"),
        ("org", '["a\'b"]', ["x"], "a'b"),
        ("leak", '["", "a"]', ["x"], '["", "a"]'),
        ("leak", '[""]', ["x"], '[""]'),
        ("org", "a, b_c", ["x"], "b_c"),
        ("org", '["a", "-b"]', ["x"], "-b"),
    ):
        at = list(profile_module.REQUIRED).index(key)
        answers = [""] * len(profile_module.REQUIRED)
        answers[at : at + 1] = [answer, "x"] if named else [answer]
        seen, text = explained(answers)
        try:
            got = cast("dict[str, object]", tomllib.loads(text)).get(key)
        except tomllib.TOMLDecodeError:
            got = text
        asked = [q.split(",")[0] for q, _ in seen]
        refusal = seen[at + 1][1].splitlines() if named and len(seen) > at + 1 else []
        case(
            f"the {key} answer {answer!r} gives {want}"
            + (f", after one line that names {named!r} and the question again" if named else "")
            + f": {got} {asked} {refusal}",
            ok=got == want
            and asked.count(key) == (2 if named else 1)
            and len(asked) == len(profile_module.REQUIRED) + (1 if named else 0)
            and (not named or (len(refusal) == 1 and repr(named) in refusal[0])),
        )

    out = io.StringIO()
    asker = Asker("", "", "")
    with contextlib.redirect_stdout(out):
        choose(profile_module.Setup(), asker)
    shown = out.getvalue().splitlines()
    rows = [
        f"  {i}. {name}: {EXPLAINED[name][0]}"
        for group in (frontends.FRONTENDS, profile_module.COMPONENTS)
        for i, name in enumerate(group, 1)
    ]
    case(
        f"the lists of frontends and components give one description per name, and develop says what it "
        f"is for, before its question: {shown}",
        ok=all(r in shown for r in rows)
        and all(line in shown for n in questions for line in EXPLAINED[n])
        and shown[-len(EXPLAINED["develop"]) :] == list(EXPLAINED["develop"])
        and len(asker.questions) == len(questions),
    )

    s = scratch(tmp, "explained-yes", MACOS_FAKES)
    code, out_yes = attempt(s.machine(), s.options(), pins=pins)
    said = [line for lines in EXPLAINED.values() for line in lines if line in out_yes]
    case(f"--yes prints no explanation: {code} {said}", ok=code == "0" and not said)


def token_cases(case: Case, tmp: pathlib.Path) -> None:
    """The Kaimon token: no config, no key, an existing token."""
    home = tmp / "token"
    directory = home / ".config" / "kaimon"
    directory.mkdir(parents=True)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        failure = kaimon_token(home)
    case(
        f"without config.json, the token step prints the step and writes nothing: {out.getvalue()!r}",
        ok=failure is None and "api_keys" in out.getvalue() and not (directory / "auth-token").exists(),
    )
    for keys in ("[]", '[""]', "[7]"):
        (directory / "config.json").write_text(f'{{"api_keys": {keys}}}\n', encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            failure = kaimon_token(home)
        case(
            f"with api_keys {keys}, the token step writes nothing",
            ok=failure is None and not (directory / "auth-token").exists(),
        )
    (directory / "auth-token").write_text("mine", encoding="utf-8")
    (directory / "config.json").write_text('{"api_keys": ["other"]}\n', encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        failure = kaimon_token(home)
    case("an existing token is kept", ok=(directory / "auth-token").read_text() == "mine")


REMOTE = "https://example.invalid/claude.git"


def claude_repository(s: Scratch) -> Scratch:
    """`s`, with the `claude_remote` REMOTE in its profile and a git repository in ~/.claude."""
    s.profile.write_text(with_remote(s.profile.read_text(encoding="utf-8"), REMOTE), encoding="utf-8")
    git(s.home / ".claude", "init", "-q")
    return s


def git(directory: pathlib.Path, *arguments: str) -> str:
    """`git -C directory arguments` of a case, with an author and no global configuration: its
    stdout; a failure raises."""
    directory.mkdir(parents=True, exist_ok=True)
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(directory),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_AUTHOR_NAME": "case",
        "GIT_AUTHOR_EMAIL": "case@example.invalid",
        "GIT_COMMITTER_NAME": "case",
        "GIT_COMMITTER_EMAIL": "case@example.invalid",
    }
    return subprocess.run(
        [shutil.which("git") or "git", "-C", str(directory), *arguments],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        env=env,
        timeout=TIMEOUT,
        check=True,
    ).stdout


JOBS_ONLY = profile_module.Setup(frontends=(), components=("jobs",))


def remote_machine(tmp: pathlib.Path, name: str, target: pathlib.Path) -> tuple[Scratch, Machine]:
    """A scratch macOS machine whose profile chooses the jobs alone and names REMOTE, which git
    reads as the repository at `target`."""
    s = scratch(tmp, name, MACOS_FAKES)
    chosen_profile(s, JOBS_ONLY)
    s.profile.write_text(with_remote(s.profile.read_text(encoding="utf-8"), REMOTE), encoding="utf-8")
    m = s.machine()
    env = {
        **m.env,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": f"url.{target.as_uri()}.insteadOf",
        "GIT_CONFIG_VALUE_0": REMOTE,
    }
    return s, dataclasses.replace(m, env=env)


def clone_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The clone of `claude_remote` into ~/.claude from a local bare repository, the refusal of a
    ~/.claude that holds files, a clone that fails, and the key without the jobs."""
    source = tmp / "claude-source"
    (source / "CLAUDE.md").parent.mkdir(parents=True)
    (source / "CLAUDE.md").write_text("# mine\n", encoding="utf-8")
    git(source, "init", "-q")
    git(source, "add", "CLAUDE.md")
    git(source, "commit", "-q", "-m", "first")
    bare = tmp / "claude.git"
    git(tmp, "clone", "-q", "--bare", str(source), str(bare))
    jobs = JOBS_ONLY

    def remote(name: str, target: pathlib.Path) -> tuple[Scratch, Machine]:
        return remote_machine(tmp, name, target)

    claude_md = pathlib.Path(".claude") / "CLAUDE.md"
    for name in ("missing", "empty"):
        s, m = remote(f"clone-{name}", bare)
        claude = s.home / ".claude"
        if name == "empty":
            claude.mkdir()
        lines = shows(m, jobs, s.options(), pins)
        clone = f"git clone {REMOTE} {claude}"
        code, out = attempt(m, s.options(), pins=pins)
        case(
            f"a ~/.claude that is {name}: the plan clones claude_remote before harness install --apply, "
            f"and the run clones it: {lines[:3]} {code} {out[-200:]!r}",
            ok=clone in lines
            and lines.index(clone) < lines.index("harness install --apply")
            and code == "0"
            and (claude / ".git").is_dir()
            and (s.home / claude_md).read_text(encoding="utf-8") == "# mine\n",
        )
        lines = shows(m, jobs, s.options(), pins)
        case(
            f"a ~/.claude that is a git repository: the plan has no clone step: {lines[:3]}",
            ok=not any(line.startswith("git clone") for line in lines),
        )

    s, m = remote("clone-files", bare)
    claude = s.home / ".claude"
    claude.mkdir()
    (claude / "settings.json").write_text("{}\n", encoding="utf-8")
    code, out = attempt(m, s.options(), pins=pins)
    case(
        f"a ~/.claude that holds files and is no repository: the clone step fails with the lines that "
        f"move it aside and clone, and changes nothing: {code} {out[-300:]!r}",
        ok=code.startswith("exit 2")
        and f"git clone {REMOTE}" in code
        and f"  mv {claude} {claude}.setup" in out
        and f"  git clone {REMOTE} {claude}" in out
        and sorted(p.name for p in claude.iterdir()) == ["settings.json"]
        and not any(c.startswith("harness") for c in s.calls()),
    )

    for name in ("missing", "empty"):
        s, m = remote(f"clone-fails-{name}", tmp / "no-such.git")
        claude = s.home / ".claude"
        if name == "empty":
            claude.mkdir()
        code, out = attempt(m, s.options(), pins=pins)
        last = out.rstrip().splitlines()[-1] if out.strip() else ""
        # The same clone, run alone: its last line of stderr.
        alone = subprocess.run(
            [shutil.which("git") or "git", "clone", REMOTE, str(s.root / "alone")],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=dict(m.env),
            timeout=TIMEOUT,
            check=False,
        ).stderr.strip()
        case(
            f"a clone that fails, into a ~/.claude that is {name}: the step fails with git's last line, "
            f"and nothing below ~/.claude is left: {code} {last!r}",
            ok=code.startswith("exit 2")
            and "git clone" in code
            and bool(alone)
            and last == alone.splitlines()[-1].strip()
            and (not claude.exists() if name == "missing" else claude.is_dir() and not any(claude.iterdir())),
        )
        # A git that leaves a partial clone behind, as one stopped at its timeout would: the step
        # removes it. The link to the real git goes first, so that the fake does not write through it;
        # the fake lists what it left in git.left, and its PATH holds no /bin.
        (s.bin / "git").unlink()
        s.fake(
            "git",
            '/bin/mkdir -p "$3/.git/objects"; echo partial > "$3/CLAUDE.md"; /bin/ls -A "$3" > "$0.left"; '
            'echo "fatal: cut" >&2; exit 128',
        )
        code, out = attempt(m, s.options(), pins=pins)
        left = (
            (s.bin / "git.left").read_text(encoding="utf-8").split() if (s.bin / "git.left").exists() else []
        )
        case(
            f"a clone that fails and leaves {left} in a ~/.claude that was {name}: nothing below "
            f"~/.claude is left: {code} {out.rstrip().splitlines()[-1:]}",
            ok=code.startswith("exit 2")
            and left == [".git", "CLAUDE.md"]
            and out.rstrip().endswith("fatal: cut")
            and (not claude.exists() if name == "missing" else claude.is_dir() and not any(claude.iterdir())),
        )

    clone_first_cases(case, tmp, pins, bare)

    # The key without the jobs component is unused.
    s, m = remote("clone-no-jobs", bare)
    none = profile_module.Setup(frontends=(), components=())
    lines = shows(m, none, s.options(), pins)
    case(
        f"claude_remote without the jobs component: no clone step and no error: {lines}",
        ok=not any(line.startswith(("git clone", "exit 2")) for line in lines),
    )


def clone_first_cases(case: Case, tmp: pathlib.Path, pins: Pins, bare: pathlib.Path) -> None:
    """The clone of ~/.claude from `bare` is the first step: before a vendor installer that writes
    below ~/.claude, and before the writes of the profile and the model tables."""
    # A vendor installer that writes below ~/.claude, as the Claude Code installer may write
    # ~/.claude/downloads: the clone comes first, while ~/.claude is still missing.
    s, m = remote_machine(tmp, "clone-installer", bare)
    claude = s.home / ".claude"
    (s.root / "installer.sh").write_text(
        '/bin/mkdir -p "$HOME/.claude/downloads" "$HOME/.local/bin"\n'
        'printf "#!/bin/sh\\necho 9.9.9\\n" > "$HOME/.local/bin/claude"\n'
        '/bin/chmod 755 "$HOME/.local/bin/claude"\n',
        encoding="utf-8",
    )
    s.fake("curl", f'case "$*" in *claude.ai*) /bin/cat "{s.root / "installer.sh"}";; esac; exit 0')
    with_claude = profile_module.Setup(frontends=("claude",), components=("jobs",))
    chosen_profile(s, with_claude)
    lines = shows(m, with_claude, s.options(), pins)
    clone = f"git clone {REMOTE} {claude}"
    code, out = attempt(m, s.options(), pins=pins)
    case(
        f"an installer that writes ~/.claude/downloads: the clone is the first step, and the run "
        f"clones claude_remote: {lines[:3]} {code} {out[-200:]!r}",
        ok=lines[:1] == [clone]
        and any("claude.ai" in line for line in lines)
        and code == "0"
        and (claude / ".git").is_dir()
        and (claude / "downloads").is_dir()
        and (claude / "CLAUDE.md").read_text(encoding="utf-8") == "# mine\n",
    )
    # The clone comes before the steps that write the profile and the model tables, too.
    s, m = remote_machine(tmp, "clone-models", bare)
    s.options().models.unlink()
    code, out = attempt(m, s.options(dry_run=True), pins=pins)
    planned = [x.split(". ", 1)[1] for x in out.splitlines() if re.match(r"  \d+\. ", x)]
    case(
        f"the clone is the first step, before the copy of the model tables: {code} {planned[:3]}",
        ok=code == "0"
        and planned[:2] == [f"git clone {REMOTE} {s.home / '.claude'}", f"cp {MODELS} {s.options().models}"],
    )


def no_remote_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The jobs without `claude_remote`: no autocommit job, on macOS and on Linux; a line by hand
    names the key."""
    jobs = JOBS_ONLY
    s = scratch(tmp, "no-remote-mac", MACOS_FAKES)
    chosen_profile(s, jobs)
    code, out = attempt(s.machine(), s.options(), pins=pins)
    agents = sorted(p.name for p in (s.home / "Library" / "LaunchAgents").glob("*.plist"))
    boots = [c for c in s.calls() if c.startswith("launchctl bootstrap")]
    case(
        f"macOS without claude_remote: no plist of the autocommit job is rendered or bootstrapped, and "
        f"a line by hand names claude_remote: {code} {agents} {boots}",
        ok=code == "0"
        and agents
        == ["org.example.julia-update.plist", "org.example.kaimon.plist", "org.example.worktree-sweep.plist"]
        and not any("claude-autocommit" in c for c in boots)
        and len(boots) == len(JOBS) - 1
        and "set claude_remote in the profile" in out
        and not (s.home / ".claude").exists(),
    )
    s = scratch(tmp, "no-remote-linux", LINUX_FAKES)
    chosen_profile(s, jobs)
    code, out = attempt(s.machine("Linux"), s.options(), pins=pins)
    units = sorted(p.name for p in (s.home / ".config" / "systemd" / "user").glob("*"))
    systemctl = [c for c in s.calls() if c.startswith("systemctl")]
    case(
        f"Linux without claude_remote: no unit of the autocommit job is rendered or enabled, and a "
        f"line by hand names claude_remote: {code} {units} {systemctl}",
        ok=code == "0"
        and units
        == [
            "julia-update.service",
            "julia-update.timer",
            "kaimon.service",
            "worktree-sweep.service",
            "worktree-sweep.timer",
        ]
        and not any("claude-autocommit" in c for c in systemctl)
        and "systemctl --user enable --now kaimon.service julia-update.timer worktree-sweep.timer"
        in systemctl
        and "set claude_remote in the profile" in out,
    )


def ask_remote_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The question for `claude_remote`, in a terminal: after the choices, before the plan, with
    its explanation; only with the jobs, and never with --yes."""
    jobs = JOBS_ONLY
    for name, answers, want in (
        ("a URL", ("", "", "", REMOTE, "n"), REMOTE),
        ("a wrong answer, then a URL", ("", "", "", "http://x", REMOTE, "n"), REMOTE),
        ("an empty answer", ("", "", "", "", "n"), ""),
    ):
        s = scratch(tmp, f"ask-remote-{len(answers)}-{bool(want)}", MACOS_FAKES)
        chosen_profile(s, jobs)
        out = io.StringIO()
        asker = Asker(*answers)
        printed: list[str] = []

        def ask(
            question: str, asker: Asker = asker, out: io.StringIO = out, printed: list[str] = printed
        ) -> str:
            printed.append(out.getvalue())
            return asker(question)

        with contextlib.redirect_stdout(out):
            try:
                code = str(
                    setup(s.machine(), s.options(yes=False, dry_run=True), ask, terminal=True, pins=pins)
                )
            except HarnessError as e:
                code = f"exit 2: {e}"
        asked = [q.split(",")[0].split(" [")[0] for q in asker.questions]
        at = asked.index("claude_remote") if "claude_remote" in asked else -1
        explained_before = printed[at].splitlines()[-len(EXPLAINED["claude_remote"]) :] if at >= 0 else []
        shown = out.getvalue()
        planned = shown[shown.find("The plan, in this order:") :]
        case(
            f"in a terminal with the jobs and no claude_remote, setup asks for it after the choices "
            f"and before the plan, with its explanation; {name} gives {want!r}: {code} {asked}",
            ok=code == "0"
            and "Develop the harness" in asked
            and at == asked.index("Develop the harness") + 1
            and asked[-1] == "claude_remote"
            and "The plan, in this order:" not in printed[-1]
            and "The plan, in this order:" in shown
            and explained_before == list(EXPLAINED["claude_remote"])
            and (f"git clone {want}" in planned if want else "the autocommit job of ~/.claude" in planned),
        )
    s = scratch(tmp, "ask-remote-written", MACOS_FAKES)
    chosen_profile(s, jobs)
    # A ~/.claude that is a repository already: the run clones nothing.
    git(s.home / ".claude", "init", "-q")
    code, _ = attempt(
        s.machine(), s.options(yes=False), Asker("", "", "", REMOTE, "y"), terminal=True, pins=pins
    )
    loaded = profile_module.load(s.profile, home=str(s.home))
    case(
        f"the answer goes into the profile that the run writes: {code} {loaded.claude_remote!r}",
        ok=code == "0" and loaded.claude_remote == REMOTE,
    )
    s = scratch(tmp, "ask-remote-no-jobs", MACOS_FAKES)
    chosen_profile(s, profile_module.Setup(frontends=(), components=("jq",)))
    asker = Asker("", "", "", "n")
    code, _ = attempt(s.machine(), s.options(yes=False, dry_run=True), asker, terminal=True, pins=pins)
    case(
        f"without the jobs component, setup does not ask for claude_remote: {code} {asker.questions}",
        ok=code == "0" and not any(q.startswith("claude_remote") for q in asker.questions),
    )
    s = scratch(tmp, "ask-remote-yes", MACOS_FAKES)
    chosen_profile(s, jobs)
    asker = Asker()
    code, _ = attempt(s.machine(), s.options(dry_run=True), asker, terminal=True, pins=pins)
    case(
        f"--yes does not ask for claude_remote: {code} {asker.questions}",
        ok=code == "0" and not asker.questions,
    )


def token_wait_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The token step waits for Kaimon's key after the jobs start the server, and only then."""
    directory = tmp / "token-wait" / ".config" / "kaimon"
    directory.mkdir(parents=True)
    config, token = directory / "config.json", directory / "auth-token"
    # The sleeps after the reads that find no key: the server writes its key after the second.
    before = [1, 1]
    for name, text, late in (
        ("no file", None, '{"api_keys": ["late_key"]}\n'),
        ("no key", '{"api_keys": []}\n', '{"api_keys": ["late_key"]}\n'),
        ("no JSON", "{not json", '{"api_keys": ["late_key"]}\n'),
        ("never a key", '{"api_keys": []}\n', None),
        ("never JSON", "{not json", None),
    ):
        token.unlink(missing_ok=True)
        config.unlink(missing_ok=True)
        if text is not None:
            config.write_text(text, encoding="utf-8")
        slept: list[float] = []

        def sleep(seconds: float, slept: list[float] = slept, late: str | None = late) -> None:
            slept.append(seconds)
            if late is not None and len(slept) == len(before):
                config.write_text(late, encoding="utf-8")

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            failure = kaimon_token(tmp / "token-wait", TOKEN_READS, sleep)
        got = token.read_text(encoding="utf-8") if token.exists() else None
        if late is not None:
            case(
                f"{name}, then a key after two reads: the token step waits, reading once a second, and "
                f"writes the key: {failure} {got!r} {slept}",
                ok=failure is None and got == "late_key" and slept == before,
            )
        else:
            case(
                f"{name} until the bound: the step reads {TOKEN_READS} times, once a second, prints the "
                f"line by hand and does not fail: {failure} {len(slept)} {out.getvalue()!r}",
                ok=failure is None
                and got is None
                and slept == [1] * (TOKEN_READS - 1)
                and sum(slept) < TOKEN_READS
                and "holds no key yet" in out.getvalue(),
            )

    s = scratch(tmp, "token-plan", LINUX_FAKES)
    for components, waits in ((("julia", "jobs"), True), (("julia",), False)):
        choice = profile_module.Setup(frontends=(), components=components)
        slept = []
        m = dataclasses.replace(s.machine("Linux"), sleep=slept.append)
        loaded = profile_module.load(s.profile, home=str(s.home))
        steps = plan(m, choice, loaded, s.options(), pins).steps
        step = next((x for x in steps if "auth-token" in x.show), None)
        with contextlib.redirect_stdout(io.StringIO()):
            failure = step.action() if step else "no token step"
        case(
            f"the token step with components {components} {'waits' if waits else 'does not wait'} for "
            f"the key: {failure} {len(slept)} {step.show if step else None}",
            ok=failure is None
            and step is not None
            and (len(slept) == TOKEN_READS - 1) == waits
            and (not slept) == (not waits)
            and ("up to 60 s" in step.show) == waits,
        )
    (s.home / ".config" / "kaimon").mkdir(parents=True, exist_ok=True)
    (s.home / ".config" / "kaimon" / "config.json").write_text("{not json", encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        failure = kaimon_token(s.home)
    case(
        f"without the wait, a config.json that is no JSON fails the step: {failure}",
        ok=failure is not None and "config.json" in failure,
    )


def path_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The `export PATH=…` line of the directories that the PATH that setup started with lacks,
    and its append to ~/.zshrc."""
    s = scratch(tmp, "path", {**LINUX_FAKES, "brew": "exit 0"})
    loaded = profile_module.load(s.profile, home=str(s.home))
    linux, mac = s.machine("Linux"), s.machine()
    home = s.home
    everything = [str(home / d) for d in EXTRA_PATH]
    for name, machine, choice, start, want in (
        (
            "Linux, every component and frontend, a PATH without them",
            linux,
            profile_module.Setup(),
            str(s.bin),
            [".local/bin", ".juliaup/bin", ".julia/bin", ".elan/bin", ".opencode/bin"],
        ),
        (
            "macOS, every component and frontend",
            mac,
            profile_module.Setup(),
            str(s.bin),
            [".local/bin", ".juliaup/bin", ".julia/bin"],
        ),
        (
            "Linux, no component and no frontend",
            linux,
            profile_module.Setup(frontends=(), components=()),
            str(s.bin),
            [".local/bin"],
        ),
        (
            "Linux, the PATH holds ~/.local/bin with a trailing slash",
            linux,
            profile_module.Setup(frontends=(), components=("julia",)),
            os.pathsep.join([f"{home}/.local/bin/", str(home / ".julia/bin"), str(s.bin)]),
            [".juliaup/bin"],
        ),
        (
            "Linux, the PATH holds every directory",
            linux,
            profile_module.Setup(),
            os.pathsep.join([*everything, str(s.bin)]),
            [],
        ),
    ):
        the_plan = plan(dataclasses.replace(machine, path=start), choice, loaded, s.options(), pins)
        line = 'export PATH="' + "".join(f"$HOME/{d}:" for d in want) + '$PATH"' if want else ""
        printed = [x for x in the_plan.by_hand if "export PATH=" in x]
        case(
            f"{name}: the plan prints one export PATH line with {want}: {printed}",
            ok=the_plan.path_line == line and printed == ([PATH_BY_HAND + line] if want else []),
        )

    # The whole run in a terminal, with zsh as the login shell: a yes appends the line.
    nothing = profile_module.Setup(frontends=(), components=())
    s = scratch(tmp, "path-zsh", MACOS_FAKES)
    chosen_profile(s, nothing)
    zsh = dataclasses.replace(s.machine(), login_shell="/bin/zsh")
    zshrc = s.home / ".zshrc"
    zshrc.write_text("# mine\n", encoding="utf-8")
    asker = Asker("", "", "", "y", "y")
    code, out = attempt(zsh, s.options(yes=False), asker, terminal=True, pins=pins)
    text = zshrc.read_text(encoding="utf-8")
    line = 'export PATH="$HOME/.local/bin:$PATH"'
    case(
        f"zsh as the login shell, the answer y: the line is appended to ~/.zshrc after a comment line "
        f"that names harness setup: {code} {asker.questions} {text!r}",
        ok=code == "0"
        and any(line in q and str(zshrc) in q for q in asker.questions)
        and text == f"# mine\n\n{PATH_COMMENT}\n{line}\n"
        and "harness setup" in PATH_COMMENT
        and PATH_BY_HAND + line not in out,
    )
    # A second run from the same shell, whose PATH did not read ~/.zshrc again, answered y: the
    # file already holds the line, so it holds one block.
    code, _ = attempt(zsh, s.options(yes=False), Asker("", "", "", "y", "y"), terminal=True, pins=pins)
    again_text = zshrc.read_text(encoding="utf-8")
    case(
        f"a second run answered y: ~/.zshrc holds one block: {code} {again_text!r}",
        ok=code == "0" and again_text == text and again_text.count(PATH_COMMENT) == 1,
    )
    # A ~/.zshrc that holds the same line without the comment, indented: nothing is appended.
    own = f"# mine\n  {line}\n"
    zshrc.write_text(own, encoding="utf-8")
    code, _ = attempt(zsh, s.options(yes=False), Asker("", "", "", "y", "y"), terminal=True, pins=pins)
    case(
        f"a ~/.zshrc that holds the line already, answered y: it is unchanged: {code}",
        ok=code == "0" and zshrc.read_text(encoding="utf-8") == own,
    )
    # A ~/.zshrc that holds another export PATH line, or the line in a comment: the line is appended.
    for other in ('export PATH="$HOME/bin:$PATH"\n', f"# {line}\n"):
        zshrc.write_text(other, encoding="utf-8")
        code, _ = attempt(zsh, s.options(yes=False), Asker("", "", "", "y", "y"), terminal=True, pins=pins)
        case(
            f"a ~/.zshrc that holds {other.strip()!r}, answered y: the line is appended: {code}",
            ok=code == "0" and zshrc.read_text(encoding="utf-8") == f"{other}\n{PATH_COMMENT}\n{line}\n",
        )
    # No ~/.zshrc: the append creates it with the block alone.
    zshrc.unlink()
    code, _ = attempt(zsh, s.options(yes=False), Asker("", "", "", "y", "y"), terminal=True, pins=pins)
    case(
        f"no ~/.zshrc, answered y: the append creates it with the block alone: {code}",
        ok=code == "0" and zshrc.read_text(encoding="utf-8") == f"{PATH_COMMENT}\n{line}\n",
    )
    zshrc.write_text(text, encoding="utf-8")
    # A shell that reads ~/.zshrc has the line's PATH: a second plan finds nothing missing.
    read = subprocess.run(
        ["/bin/sh", "-c", f'. "{zshrc}"; printf %s "$PATH"'],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        env={"PATH": str(s.bin), "HOME": str(s.home)},
        timeout=TIMEOUT,
        check=False,
    ).stdout
    again = plan(dataclasses.replace(zsh, path=read), nothing, loaded, s.options(), pins)
    case(
        f"a second run in a shell that read ~/.zshrc finds nothing missing: {read!r} {again.path_line!r}",
        ok=read.startswith(str(s.home / ".local/bin")) and again.path_line == "",
    )
    for name, machine, options, answers, prepare in (
        ("the answer n", zsh, s.options(yes=False), ("", "", "", "n", "y"), None),
        ("--yes", zsh, s.options(), (), None),
        (
            "a login shell that is bash",
            dataclasses.replace(zsh, login_shell="/bin/bash"),
            s.options(yes=False),
            ("", "", "", "y"),
            None,
        ),
        ("a ~/.zshrc that is a symlink", zsh, s.options(yes=False), ("", "", "", "y"), "symlink"),
    ):
        target = s.root / "dotfiles-zshrc"
        zshrc.unlink(missing_ok=True)
        if prepare == "symlink":
            target.write_text("# managed\n", encoding="utf-8")
            zshrc.symlink_to(target)
        asker = Asker(*answers)
        code, out = attempt(machine, options, asker, terminal=True, pins=pins)
        case(
            f"{name}: ~/.zshrc is not written, and the line is printed by hand: {code} {asker.questions}",
            ok=code == "0"
            and (
                not zshrc.exists() if prepare is None else target.read_text(encoding="utf-8") == "# managed\n"
            )
            and PATH_BY_HAND + line in out
            and (
                name == "the answer n" or not any("~/.zshrc" in q or ".zshrc" in q for q in asker.questions)
            ),
        )


def chosen_profile(s: Scratch, choice: profile_module.Setup) -> None:
    """Write `choice` into `[setup]` of the scratch profile."""
    s.profile.write_text(with_setup(s.profile.read_text(encoding="utf-8"), choice), encoding="utf-8")


def header_cases(case: Case) -> None:
    """`with_setup` on each form of a `[setup]` table that TOML allows."""
    choice = profile_module.Setup(frontends=("omp",), components=("jq",))
    want = {"frontends": ["omp"], "components": ["jq"]}
    for name, text in (
        (
            "a header with a comment",
            'a = 1\n[setup]  # this machine\nfrontends = ["claude"]\ncomponents = []\n',
        ),
        ("a header with spaces", 'a = 1\n[ setup ]\nfrontends = ["claude"]\ncomponents = []\n'),
        (
            "a list whose first line holds a comment with ]",
            'a = 1\n[setup]\nfrontends = [ # the ] frontends\n  "claude",\n]\ncomponents = []\n',
        ),
        (
            "a list whose items hold comments with ]",
            'a = 1\n[setup]\nfrontends = [\n  "claude", # one ]\n  "omp", # two ]\n]\ncomponents = []\n',
        ),
        ("quoted keys", 'a = 1\n[setup]\n"frontends" = ["claude"]\n\'components\' = []\n'),
        ("a header in double quotes", 'a = 1\n["setup"]\nfrontends = ["claude"]\ncomponents = []\n'),
        ("a header in single quotes", "a = 1\n['setup']\nfrontends = [\"claude\"]\ncomponents = []\n"),
        (
            "a quoted header with spaces and a comment",
            'a = 1\n[ "setup" ]  # this machine\nfrontends = ["claude"]\ncomponents = []\n',
        ),
    ):
        try:
            new = with_setup(text, choice)
            got: object = cast("dict[str, object]", tomllib.loads(new)).get("setup")
            kept = new.splitlines()[:2] == text.splitlines()[:2] and new.count("setup") == 1
        except (HarnessError, tomllib.TOMLDecodeError) as e:
            got, kept = str(e), False
        case(f"with_setup writes [setup] in place on {name}: {got}", ok=got == want and kept)
    for name, text in (
        ("an inline table", 'a = 1\nsetup = { frontends = ["claude"], components = [] }\n'),
        ("dotted keys", 'a = 1\nsetup.frontends = ["claude"]\nsetup.components = []\n'),
    ):
        try:
            got = with_setup(text, choice)
        except HarnessError as e:
            got = str(e)
        case(
            f"with_setup refuses [setup] as {name}, naming the form: {got!r}",
            ok=REFUSED in got and 'frontends = ["omp"]' in got,
        )
    old = 'a = 1\n[setup]\nfrontends = ["claude"]\ncomponents = []\n'
    for name, new in (
        ("a wrong setup", 'a = 1\n[setup]\nfrontends = ["claude"]\ncomponents = ["jq"]\n'),
        (
            "a setup with develop = false",
            'a = 1\n[setup]\nfrontends = ["omp"]\ncomponents = ["jq"]\ndevelop = false\n',
        ),
    ):
        try:
            got = checked_setup(old, new, choice)
        except HarnessError as e:
            got = str(e)
        case(f"the check of with_setup refuses {name} beside an equal rest: {got!r}", ok=REFUSED in got)
    new = 'a = 1\n[setup]\nfrontends = ["omp"]\ncomponents = ["jq"]\n'
    try:
        got = checked_setup(old, new, choice)
    except HarnessError as e:
        got = str(e)
    case(f"the check of with_setup passes the chosen setup beside an equal rest: {got!r}", ok=got == new)
    for name, before, new in (
        ("another key changed", old, 'a = 2\n[setup]\nfrontends = ["omp"]\ncomponents = ["jq"]\n'),
        ("a key added", old, 'a = 1\nb = 1\n[setup]\nfrontends = ["omp"]\ncomponents = ["jq"]\n'),
        ("invalid TOML", old, 'a = 1\n[setup]\nfrontends = ["omp"]\ncomponents = ["jq"]\n[setup]\n'),
        (
            "another key of setup dropped",
            'a = 1\n[setup]\nfrontends = ["claude"]\ncomponents = []\nx = 1\n',
            'a = 1\n[setup]\nfrontends = ["omp"]\ncomponents = ["jq"]\n',
        ),
        (
            "an old setup that is no table",
            "a = 1\nsetup = 1\n",
            'a = 1\n[setup]\nfrontends = ["omp"]\ncomponents = ["jq"]\n',
        ),
    ):
        try:
            got = checked_setup(before, new, choice)
        except HarnessError as e:
            got = str(e)
        case(f"the check of with_setup refuses {name}: {got!r}", ok=REFUSED in got)


def string_header_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """A line `[setup]` inside a multi-line string before the table, and an answer that is not
    valid UTF-8: each exits 2 with one line and changes nothing."""
    for name, answers in (
        ("a new choice", ("1", "3", "n")),
        ("the choice the profile holds", ("", "", "")),
    ):
        s = scratch(tmp, f"string-header-{answers[0] or 'same'}", MACOS_FAKES)
        text = s.profile.read_text(encoding="utf-8").replace(
            'launchd_prefix = "org.example"', 'launchd_prefix = """\n[setup]\n"""'
        )
        s.profile.write_text(text, encoding="utf-8")
        before = s.profile.read_bytes()
        loads = profile_module.load(s.profile, home=str(s.home)).setup == profile_module.Setup()
        code, _ = attempt(s.machine(), s.options(yes=False), Asker(*answers), terminal=True, pins=pins)
        case(
            f"a line [setup] in a multi-line string before the table, with {name}, exits 2 naming the "
            f"form and leaves the profile byte for byte: {code!r}",
            ok=loads and code.startswith("exit 2") and REFUSED in code and s.profile.read_bytes() == before,
        )
    # The real `input` reads the answers through a standard input of each decoding: `strict`, as
    # under a UTF-8 locale, raises while it reads; `surrogateescape`, as under the C locale,
    # returns the byte as a surrogate.
    for errors in ("strict", "surrogateescape"):
        s = scratch(tmp, f"not-utf-8-{errors}", MACOS_FAKES)
        s.profile.unlink()
        stdin = io.TextIOWrapper(io.BytesIO(b"x\xff\n" + b"\n" * 12), encoding="utf-8", errors=errors)
        real, sys.stdin = sys.stdin, stdin
        try:
            code, out = attempt(s.machine(), s.options(yes=False), input, terminal=True, pins=pins)
            code.encode()
        except UnicodeError as e:
            code, out = f"raised {type(e).__name__}: {e}", ""
        finally:
            sys.stdin = real
        case(
            f"an answer that is not valid UTF-8, read with errors={errors}, exits 2 with one line and "
            f"no traceback: {code!r}",
            ok=code.startswith("exit 2")
            and "is not valid UTF-8" in code
            and "\n" not in code
            and "Traceback" not in out
            and not s.profile.exists(),
        )


def edge_cases(case: Case, tmp: pathlib.Path) -> None:
    """An os-release value in single quotes, an answer with U+007F or empty list items, a
    sha256 of 65 digits, and a log directory that cannot be made."""
    release = tmp / "os-release-quoted"
    release.write_text("ID='pop'\nID_LIKE='ubuntu debian'\n", encoding="utf-8")
    case(f"os-release in single quotes names Ubuntu: {distro(release)!r}", ok=distro(release) == "ubuntu")
    value = "a\x7fb"
    try:
        parsed: object = tomllib.loads(f"x = {toml_value(value)}\ny = {toml_value([value])}\n")
    except tomllib.TOMLDecodeError as e:
        parsed = str(e)
    case(f"toml_value escapes U+007F: {parsed!r}", ok=parsed == {"x": value, "y": [value]})
    example = profile_module.DUMMY.read_text(encoding="utf-8")
    answers = [""] * len(profile_module.REQUIRED)
    answers[list(profile_module.REQUIRED).index("org")] = "me,, "
    with contextlib.redirect_stdout(io.StringIO()):
        text = new_profile(example, Asker(*answers))
    org = cast("dict[str, object]", tomllib.loads(text)).get("org")
    case(f"a list answer drops its empty items: {org}", ok=org == ["me"])
    path = tmp / "long.toml"
    path.write_text(
        '[release.x]\nversion = "1"\n[release.x.linux-x86_64]\nurl = "https://example.invalid/a.tar.gz"\n'
        f'sha256 = "{"0" * 65}"\n',
        encoding="utf-8",
    )
    try:
        load_pins(path)
        got = "loaded"
    except HarnessError as e:
        got = str(e)
    case(f"a sha256 of 65 digits exits 2 naming it: {got}", ok="sha256" in got)
    s = scratch(tmp, "logs", MACOS_FAKES)
    (s.home / "Library").mkdir(parents=True)
    (s.home / "Library" / "Logs").write_text("in the way\n", encoding="utf-8")
    try:
        failure = load_agent(s.machine(), "kaimon", "org.example.kaimon", s.home / "a.plist")
    except OSError as e:
        failure = f"raised {e!r}"
    case(
        f"a log directory that cannot be made fails the step, naming it: {failure}",
        ok=failure is not None and not failure.startswith("raised") and "Logs" in failure,
    )


def redirect_cases(case: Case, tmp: pathlib.Path) -> None:
    """A release that redirects: to another host, once to the allowed host, twice, and once to the
    allowed host by another scheme."""
    body = b"#!/bin/sh\n"
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        info = tarfile.TarInfo("gitleaks")
        info.size = len(body)
        tar.addfile(info, io.BytesIO(body))
    data = archive.getvalue()
    with release_server({"/b.tar.gz": data}, {"/a.tar.gz": "/b.tar.gz"}) as url:
        home = tmp / "redirect"
        machine = Machine("Linux", "x86_64", "ubuntu", home, {}, tmp, ())
        failure = install_release(
            machine, "gitleaks", Release("1", f"{url}/a.tar.gz", hashlib.sha256(data).hexdigest())
        )
    case(
        f"a release that redirects to another host installs nothing: {failure}",
        ok=failure is not None and "redirect" in failure and not (home / ".local").exists(),
    )
    moved = {"/a.tar.gz": "/b.tar.gz", "/c.tar.gz": "/a.tar.gz"}
    with release_server({"/b.tar.gz": data}, moved) as url:
        for name, path, scheme, installs in (
            ("one redirect to the allowed host", "a", "http", True),
            ("two redirects to the allowed host", "c", "http", False),
            ("one redirect to the allowed host by http, where https is allowed", "a", "https", False),
        ):
            home = tmp / f"redirect-{path}-{scheme}"
            machine = Machine("Linux", "x86_64", "ubuntu", home, {}, tmp, ())
            failure = install_release(
                machine,
                "gitleaks",
                Release("1", f"{url}/{path}.tar.gz", hashlib.sha256(data).hexdigest()),
                redirect=(scheme, "127.0.0.1"),
            )
            target = home / ".local" / "bin" / "gitleaks"
            case(
                f"{name}: {'installs' if installs else 'refused, installs nothing'}: {failure}",
                ok=(failure is None and target.is_file() and target.read_bytes() == body)
                if installs
                else (failure is not None and "redirect" in failure and not (home / ".local").exists()),
            )


def apt_cache_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """apt-cache that fails, is missing, or knows no package."""
    s = scratch(tmp, "apt-cache", LINUX_FAKES)
    machine, nothing = s.machine("Linux"), profile_module.Setup(frontends=(), components=())
    s.fake("apt-cache", 'echo "E: The package lists could not be parsed" >&2; exit 100')
    lines = shows(machine, nothing, s.options(), pins)
    case(
        f"apt-cache that exits 100 exits 2, naming apt-cache and its error: {lines[:1]}",
        ok=lines[0].startswith("exit 2") and "apt-cache" in lines[0] and "could not be parsed" in lines[0],
    )
    (s.bin / "apt-cache").unlink()
    lines = shows(machine, nothing, s.options(), pins)
    case(
        f"Ubuntu without apt-cache exits 2 naming it: {lines[:1]}",
        ok=lines[0].startswith("exit 2") and "apt-cache" in lines[0],
    )
    s.fake("apt-cache", 'case "$2" in gh) exit 0;; *) echo "  Candidate: 9.9-1";; esac')
    lines = shows(machine, nothing, s.options(), pins)
    case(
        f"a package that apt-cache does not know is no candidate, and no error: {lines[:2]}",
        ok=not lines[0].startswith("exit 2") and not any("gh" in line.split() for line in lines),
    )


def recheck_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """A tool below its minimum after its upgrade: Julia on its default channel, and a copy that
    Homebrew did not install."""
    s = scratch(tmp, "julia-below", LINUX_FAKES)
    chosen_profile(s, profile_module.Setup(frontends=(), components=("julia",)))
    s.fake("julia", 'echo "julia version 1.12.6"')
    s.fake("juliaup", "exit 0")
    code, out = attempt(s.machine("Linux"), s.options(), pins=pins)
    calls = s.calls()
    case(
        f"juliaup update that leaves Julia below 1.13 fails the run at that step, naming juliaup "
        f"default, and no later step runs: {code} {calls[-3:]}",
        ok=code.startswith("exit 2")
        and "juliaup update" in code
        and "juliaup default release" in out
        and not any(c.startswith(("harness", "fatou")) or "Kaimon" in c for c in calls),
    )
    s.fake(
        "juliaup",
        f'[ "$1" = update ] && printf \'#!/bin/sh\\necho "julia version 1.13.0"\\n\' > "{s.bin / "julia"}"; '
        "exit 0",
    )
    s.log.unlink()
    code, out = attempt(s.machine("Linux"), s.options(), pins=pins)
    case(
        f"juliaup update that raises Julia to 1.13.0 passes: {code} {out[-200:]!r}",
        ok=code == "0" and "juliaup update" in s.calls(),
    )

    s = scratch(tmp, "node-below", MACOS_FAKES)
    chosen_profile(s, profile_module.Setup(frontends=(), components=()))
    s.fake("node", 'echo "v18.0.0"')
    s.fake("brew", '[ "$1" = list ] && exit 1; exit 0')
    lines = shows(s.machine(), profile_module.Setup(frontends=(), components=()), s.options(), pins)
    case(
        f"a Node.js below its minimum that Homebrew did not install gets brew install: {lines[:3]}",
        ok=any(line.startswith("brew install ") and "node" in line.split() for line in lines)
        and not any(line.startswith("brew upgrade") for line in lines),
    )
    code, out = attempt(s.machine(), s.options(), pins=pins)
    case(
        f"when another copy below the minimum comes first after brew install, the step fails naming "
        f"its path: {code}",
        ok=code.startswith("exit 2")
        and "brew install" in code
        and str(s.bin / "node") in out
        and not any(c.startswith("harness") for c in s.calls()),
    )
    s.fake("brew", '[ "$1" = list ] && [ "$2" = node ] && exit 0; exit 0')
    lines = shows(s.machine(), profile_module.Setup(frontends=(), components=()), s.options(), pins)
    case(
        f"a Node.js below its minimum that Homebrew lists gets brew upgrade: {lines[:3]}",
        ok="brew upgrade node" in lines,
    )
    for older in ("v20.16.0", "v22.11.0"):
        s.fake("node", f'echo "{older}"')
        lines = shows(s.machine(), profile_module.Setup(frontends=(), components=()), s.options(), pins)
        case(
            f"a Node.js {older}, below the 22.12 of srt, gets brew upgrade: {lines[:3]}",
            ok="brew upgrade node" in lines,
        )
    s.fake(
        "brew",
        f'[ "$1" = upgrade ] && printf \'#!/bin/sh\\necho v22.12.0\\n\' > "{s.bin / "node"}"; exit 0',
    )
    s.log.unlink()
    code, _ = attempt(s.machine(), s.options(), pins=pins)
    case(f"brew upgrade that raises Node.js passes: {code}", ok=code == "0")


def doctor_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The status of `harness doctor` at the end of the run."""
    for status, want in (("1", "1"), ("2", "exit 2: step")):
        s = scratch(tmp, f"doctor-{status}", MACOS_FAKES)
        s.fake("harness", f'[ "$1" = doctor ] && {{ echo "doctor: FAIL here"; exit {status}; }}; exit 0')
        code, out = attempt(s.machine(), s.options(), pins=pins)
        calls = [c.split()[1] for c in s.calls() if c.startswith("harness ")]
        # Without claude_remote, the launch agent of the autocommit job is not rendered; the
        # Kaimon and julia-update jobs render their profile and their plist each, and the
        # worktree-sweep job its plist.
        case(
            f"a harness doctor that exits {status} gives {want}, after every earlier step: {code} {calls}",
            ok=code.startswith(want) and calls == ["install", "trust", *["render"] * 5, "doctor"],
        )
        if status == "1":
            case(
                f"doctor's output comes once, after the lines by hand: {out[-400:]!r}",
                ok=out.count("doctor: FAIL here") == 1
                and out.rfind("antigravity.google") < out.find("doctor: FAIL here"),
            )


def trust_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """`harness trust --apply` runs only with the frontend `claude`, and only once Claude Code has
    written ~/.claude.json (K126)."""
    s = scratch(tmp, "trust-no-state", MACOS_FAKES)
    (s.home / ".claude.json").unlink()
    code, out = attempt(s.machine(), s.options(), pins=pins)
    calls = [c.split()[1] for c in s.calls() if c.startswith("harness ")]
    case(
        f"without ~/.claude.json the run skips harness trust, names the step by hand, and goes on to "
        f"harness doctor: {code} {calls}",
        ok=code == "0"
        and "trust" not in calls
        and calls[-1] == "doctor"
        and "start claude once, then run harness trust --apply" in out
        and not (s.home / ".claude.json").exists(),
    )
    s = scratch(tmp, "trust-no-claude", MACOS_FAKES)
    chosen_profile(s, profile_module.Setup(frontends=("omp",), components=()))
    lines = shows(s.machine(), profile_module.Setup(frontends=("omp",), components=()), s.options(), pins)
    code, out = attempt(s.machine(), s.options(), pins=pins)
    calls = [c.split()[1] for c in s.calls() if c.startswith("harness ")]
    case(
        f"without the frontend claude the plan has no trust step, and the run runs none: {code} {calls}",
        ok=code == "0"
        and not any("harness trust" in line for line in lines)
        and "trust" not in calls
        and "harness trust" not in out,
    )


def sandbox_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The Seatbelt profiles of the Kaimon and julia-update jobs: on macOS each is written before
    its plist is rendered, on Linux none is; and both plists start their program under
    sandbox-exec with that profile."""
    s = scratch(tmp, "macos-sandbox", MACOS_FAKES)
    lines = shows(s.machine(), JOBS_ONLY, s.options(), pins)

    def index(start: str, *, holds: str = "") -> int:
        return next((i for i, line in enumerate(lines) if line.startswith(start) and holds in line), -1)

    for job in jobsandbox.JOBS:
        at = [
            index(f"harness render sandbox/{job}.sb > {s.home / SANDBOX / f'{job}.sb'}"),
            index(f"harness render launchagents/{job}.plist > "),
            index("launchctl ", holds=f".{job}.plist"),
        ]
        case(
            f"on macOS, the profile of {job} is written before its plist is rendered and loaded: {at}",
            ok=-1 not in at and at == sorted(at),
        )
    chosen_profile(s, JOBS_ONLY)
    code, out = attempt(s.machine(), s.options(), pins=pins)
    written = {
        job: (s.home / SANDBOX / f"{job}.sb").read_text(encoding="utf-8")
        if (s.home / SANDBOX / f"{job}.sb").exists()
        else None
        for job in jobsandbox.JOBS
    }
    case(
        f"on macOS, the run writes each profile from harness render sandbox/<job>.sb: {code} {written}",
        ok=code == "0"
        and all(text == f"rendered {s.clone / 'sandbox' / f'{job}.sb'}\n" for job, text in written.items()),
    )
    case(
        f"no profile is written for the autocommit job: {out[-200:]!r}",
        ok=not (s.home / SANDBOX / "claude-autocommit.sb").exists(),
    )
    shim = s.home / SHIMS / "ps"
    case(
        "on macOS, one step installs the ps shim, mode 755, before kaimon's plist is rendered: "
        f"{[line for line in lines if 'shims' in line]}",
        ok=[line for line in lines if "shims" in line] == [f"install -m 755 {s.clone / PS_SHIM} {shim}"]
        and -1
        < index(f"install -m 755 {s.clone / PS_SHIM} ")
        < index("harness render launchagents/kaimon.plist > "),
    )
    case(
        f"on macOS, the run installs the clone's shim with mode 755: {shim.exists()}",
        ok=shim.is_file()
        and shim.read_bytes() == (s.clone / PS_SHIM).read_bytes()
        and oct(shim.stat().st_mode & 0o777) == "0o755",
    )
    s = scratch(tmp, "linux-sandbox", LINUX_FAKES)
    lines = shows(s.machine("Linux"), JOBS_ONLY, s.options(), pins)
    case(
        f"on Linux, no step writes a .sb file or the shim: {[line for line in lines if '.sb' in line]}",
        ok=bool(lines) and not any(".sb" in line or "shims" in line for line in lines),
    )
    paths = {
        job: cast(
            "str",
            plistlib.loads((REPO / "launchagents" / f"{job}.plist").read_bytes())["EnvironmentVariables"][
                "PATH"
            ],
        )
        for job in jobsandbox.JOBS
    }
    case(
        f"kaimon.plist's PATH starts with the shim directory, and julia-update.plist's names none: {paths}",
        ok=paths["kaimon"].startswith(f"{{home}}/{SHIMS}:") and "shims" not in paths["julia-update"],
    )
    programs = {"kaimon": "{home}/.julia/bin/kaimon", "julia-update": "{home}/.juliaup/bin/julia"}
    for job in jobsandbox.JOBS:
        args = cast(
            "list[str]",
            plistlib.loads((REPO / "launchagents" / f"{job}.plist").read_bytes())["ProgramArguments"],
        )
        want = ["/usr/bin/sandbox-exec", "-f", f"{{home}}/{SANDBOX}/{job}.sb", programs[job]]
        case(
            f"{job}.plist starts its program under sandbox-exec -f <its profile>: {args[:4]}",
            ok=args[:4] == want,
        )


def bwrap_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The jobs under bwrap on Linux: the check, jobbox, the two argument files and the directory
    step before the first unit render, fail closed; none of them on macOS; the units start their
    program under jobbox; and the kit's services script does the same in its Linux branch."""
    s = scratch(tmp, "linux-bwrap", LINUX_FAKES)
    machine = s.machine("Linux")
    lines = shows(machine, JOBS_ONLY, s.options(), pins)
    sandbox = s.home / SANDBOX
    jobbox = s.home / ".local" / "bin" / "jobbox"

    def index(start: str) -> int:
        return next((i for i, line in enumerate(lines) if line.startswith(start)), -1)

    server = s.home / ".local" / "bin" / UPDATE_SERVER.name
    at = [
        index(f"bwrap {' '.join(BWRAP_CHECK)}"),
        index(f"install -m 755 {s.clone / JOBBOX} {jobbox}"),
        index(f"install -m 755 {s.clone / UPDATE_SERVER} {server}"),
        index(f"harness render sandbox/kaimon.bwrap > {sandbox / 'kaimon.bwrap'}"),
        index(f"harness render sandbox/julia-update.bwrap > {sandbox / 'julia-update.bwrap'}"),
        index("mkdir each write deny, linux_write directory and pin of the jobs"),
        index("harness render systemd/"),
    ]
    case(
        f"on Linux, the bwrap check, jobbox, julia-update-server, the two .bwrap files and the directories "
        f"and pins come before the first unit render: {at}",
        ok=-1 not in at and at == sorted(at),
    )
    case(
        f"on Linux, the bwrap check is the first job step: {lines}",
        ok=at[0] >= 0 and at[0] < index("install -m 755 ") and at[0] < index("install -m 644 "),
    )
    s.home.joinpath(".julia", "bin").mkdir(parents=True)
    s.home.joinpath(".julia", "bin").chmod(0o755)
    chosen_profile(s, JOBS_ONLY)
    code, _ = attempt(machine, s.options(), pins=pins)
    written = {
        job: (sandbox / f"{job}.bwrap").read_text(encoding="utf-8")
        if (sandbox / f"{job}.bwrap").exists()
        else None
        for job in jobsandbox.JOBS
    }
    case(
        f"on Linux, the run writes each .bwrap file from harness render sandbox/<job>.bwrap: "
        f"{code} {written}",
        ok=code == "0"
        and all(
            text == f"rendered {s.clone / 'sandbox' / f'{job}.bwrap'}\n" for job, text in written.items()
        ),
    )
    case(
        "on Linux, the run installs the clone's jobbox with mode 755",
        ok=jobbox.is_file()
        and jobbox.read_bytes() == (s.clone / JOBBOX).read_bytes()
        and oct(jobbox.stat().st_mode & 0o777) == "0o755",
    )
    case(
        "on Linux, the run installs the clone's julia-update-server with mode 755",
        ok=server.is_file()
        and server.read_bytes() == (s.clone / UPDATE_SERVER).read_bytes()
        and oct(server.stat().st_mode & 0o777) == "0o755",
    )
    made = {
        p: oct((s.home / p).stat().st_mode & 0o777) if (s.home / p).is_dir() else None
        for p in (
            ".julia/config",
            ".julia/juliaup",
            "Research/Harness/githooks",
            ".cache/julia-update",
            ".cache",
            ".julia/environments",
            ".julia/environments/apps",
        )
    }
    case(
        f"the directory step creates each missing write deny, ~/.cache/julia-update and each directory "
        f"pin, mode 700, and each directory above them: {made}",
        ok=set(made.values()) == {"0o700"},
    )
    lock = s.home / ".julia" / "juliaup" / ".juliaup-lock"
    case(
        "the directory step creates juliaup's lock file, julia-update's pin, empty with mode 600",
        ok=lock.is_file() and lock.read_bytes() == b"" and oct(lock.stat().st_mode & 0o777) == "0o600",
    )
    lock.write_text("held\n", encoding="utf-8")
    lock.chmod(0o644)
    failed = linux_dirs_step(machine, s.home / "Research" / "Harness").action()
    case(
        f"the directory step leaves an existing pin as it is: {failed!r}",
        ok=failed is None
        and lock.read_text(encoding="utf-8") == "held\n"
        and oct(lock.stat().st_mode & 0o777) == "0o644",
    )
    kept = oct(s.home.joinpath(".julia", "bin").stat().st_mode & 0o777)
    case(f"the directory step leaves an existing write deny as it is: {kept}", ok=kept == "0o755")
    shutil.rmtree(s.home / ".cache")
    (s.home / ".cache").write_text("", encoding="utf-8")
    loaded = profile_module.load(s.profile, home=str(s.home))
    step = next(
        x
        for x in plan(machine, JOBS_ONLY, loaded, s.options(), pins).steps
        if x.show.startswith("mkdir each")
    )
    failed = step.action()
    case(
        f"a file at ~/.cache fails the directory step with the path: {failed!r}",
        ok=failed is not None and failed.startswith(f"cannot create {s.home / '.cache'}"),
    )
    (s.home / ".cache").unlink()
    # A harness outside the home whose write deny the job sees, because it reads $HARNESS: the step
    # creates nothing outside the home.
    outside = s.root / "outside-harness"
    policy = s.clone / "sandbox" / "daemon.toml"
    policy.write_text(
        policy.read_text(encoding="utf-8").replace(
            'read = [\n    "~/Research",', 'read = [\n    "$HARNESS",', 1
        ),
        encoding="utf-8",
    )
    failed = linux_dirs_step(machine, outside).action()
    case(
        f"the directory step creates no directory outside the home: {failed!r} {outside.exists()}",
        ok=failed is None and not outside.exists(),
    )
    # julia-update writes $HARNESS, and kaimon reads a file there: julia-update's pin of that file
    # lies outside the home too.
    policy.write_text(
        policy.read_text(encoding="utf-8")
        .replace(
            '"~/.config/research-harness/forge.gitconfig"]',
            '"~/.config/research-harness/forge.gitconfig", "$HARNESS/f"]',
            1,
        )
        .replace('write = [\n    "~/.julia",', 'write = [\n    "$HARNESS",\n    "~/.julia",', 1),
        encoding="utf-8",
    )
    pinned = jobsandbox.linux_files(jobsandbox.load(policy), "julia-update", s.home, outside)
    failed = linux_dirs_step(machine, outside).action()
    case(
        f"the directory step creates no pin file outside the home: {pinned} {failed!r} {outside.exists()}",
        ok=outside / "f" in pinned and failed is None and not outside.exists(),
    )
    # kaimon writes ~/w, which nothing else makes, and julia-update reads a file there: the step
    # makes ~/w for kaimon's pin of that file.
    policy.write_text(
        policy.read_text(encoding="utf-8")
        .replace('write = [\n    "~/Research",', 'write = [\n    "~/w",\n    "~/Research",', 1)
        .replace('"~/.local/bin/julia-update.jl",\n]', '"~/.local/bin/julia-update.jl",\n    "~/w/f",\n]', 1),
        encoding="utf-8",
    )
    failed = linux_dirs_step(machine, outside).action()
    made = [oct(p.stat().st_mode & 0o777) if p.exists() else None for p in (s.home / "w", s.home / "w" / "f")]
    case(
        f"the directory step makes the directories above a pin file that nothing else makes: "
        f"{failed!r} {made}",
        ok=failed is None and made == ["0o700", "0o600"],
    )


def bwrap_refusal_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """A bwrap that fails the check, that cannot start or that is missing ends the run on Linux
    with exit 2 and one line before any job step; on macOS no step runs bwrap or installs jobbox."""
    s = scratch(tmp, "linux-bwrap-refused", LINUX_FAKES)
    machine = s.machine("Linux")
    sandbox = s.home / SANDBOX
    jobbox = s.home / ".local" / "bin" / "jobbox"
    chosen_profile(s, JOBS_ONLY)
    for label, body in (
        ("a bwrap that fails", "echo 'bwrap: setting up uid map: Permission denied' >&2; exit 1"),
        ("a bwrap that cannot start", None),
    ):
        s.log.unlink(missing_ok=True)
        if body is None:
            (s.bin / "bwrap").write_text(f"#!{s.root / 'no-such-shell'}\n", encoding="utf-8")
        else:
            s.fake("bwrap", body)
        code, _ = attempt(machine, s.options(), pins=pins)
        calls = s.calls()
        case(
            f"{label} ends the run with exit 2 and one line naming the AppArmor setting, before any job "
            f"step: {code!r} {[c for c in calls if not c.startswith(('apt', 'sudo'))]}",
            ok=code.startswith("exit 2: ")
            and "\n" not in code
            and "kernel.apparmor_restrict_unprivileged_userns" in code
            and not any(c.startswith(("systemctl", "harness render")) for c in calls)
            and not jobbox.exists()
            and not sandbox.exists(),
        )
    (s.bin / "bwrap").unlink()
    code, _ = attempt(machine, s.options(), pins=pins)
    case(
        f"no bwrap on the PATH ends the run with exit 2 and one line that names {APPARMOR_USERNS}: {code!r}",
        ok=code.startswith("exit 2: ")
        and "\n" not in code
        and "bwrap" in code
        and APPARMOR_USERNS in code
        and not jobbox.exists(),
    )

    mac = scratch(tmp, "macos-plain", MACOS_FAKES)
    lines = shows(mac.machine(), JOBS_ONLY, mac.options(), pins)
    case(
        f"on macOS, no step runs bwrap, installs jobbox or julia-update-server or writes a .bwrap file: "
        f"{lines}",
        ok=bool(lines)
        and not any(w in line for line in lines for w in ("bwrap", "jobbox", UPDATE_SERVER.name)),
    )
    chosen_profile(mac, JOBS_ONLY)
    code, _ = attempt(mac.machine(), mac.options(), pins=pins)
    case(
        f"on macOS, the run writes no .bwrap file and no jobbox: {code}",
        ok=code == "0"
        and not list((mac.home / SANDBOX).glob("*.bwrap"))
        and not (mac.home / ".local" / "bin" / "jobbox").exists(),
    )


def bwrap_text_cases(case: Case) -> None:
    """The check is doctor's, the units start their program under jobbox, and the kit's services
    script does the job steps of Linux in their order."""
    doctor_text = (REPO / "lib" / "harness" / "doctor.py").read_text(encoding="utf-8")
    case(
        "the check is doctor's sandbox check",
        ok="[bwrap, " + ", ".join(f'"{a}"' for a in BWRAP_CHECK) + "]" in doctor_text,
    )
    units = {
        u: (REPO / "systemd" / u).read_text(encoding="utf-8").splitlines()
        for u in ("kaimon.service", "julia-update.service")
    }
    case(
        "kaimon.service starts kaimon under jobbox kaimon",
        ok="ExecStart={home}/.local/bin/jobbox kaimon {home}/.julia/bin/kaimon --headless --port 2828"
        in units["kaimon.service"],
    )
    case(
        "julia-update.service starts the update phase under jobbox julia-update and the server phase "
        "outside it",
        ok="ExecStart={home}/.local/bin/jobbox julia-update {home}/.juliaup/bin/julia --startup-file=no "
        "{home}/.local/bin/julia-update.jl"
        in units["julia-update.service"]
        and f"ExecStopPost={{home}}/.local/bin/{UPDATE_SERVER.name}" in units["julia-update.service"],
    )
    case(
        "neither unit names /run/user",
        ok=not any("/run/user" in line for text in units.values() for line in text),
    )

    kit = (REPO / KIT_SERVICES).read_text(encoding="utf-8")
    darwin, _, linux = kit.partition("{{- else }}")
    marks = [
        linux.find("bwrap --ro-bind / / --dev /dev --unshare-user --unshare-pid true"),
        linux.find("kernel.apparmor_restrict_unprivileged_userns"),
        linux.find('install -m 755 "$HARNESS/sandbox/jobbox"'),
        linux.find('install -m 755 "$HARNESS/scripts/julia-update-server"'),
        linux.find('render "sandbox/$job.bwrap"'),
        linux.find('(umask 077 && mkdir -p "$argument")'),
        linux.find('render "systemd/$unit"'),
    ]
    case(
        f"the kit's Linux branch checks bwrap, installs jobbox, renders the .bwrap files and makes the "
        f"directories before the units: {marks}",
        ok=-1 not in marks and marks == sorted(marks) and "exit 2" in linux[marks[0] : marks[2]],
    )
    case(
        "the kit's macOS branch runs no bwrap and installs no jobbox",
        ok="bwrap" not in darwin and "jobbox" not in darwin,
    )
    policy = jobsandbox.load(jobsandbox.POLICY)
    named = [p for job in jobsandbox.JOBS for p in policy.rules(job).linux_write]
    case(
        f"the kit makes each linux_write directory of the rule list: {named}",
        ok=bool(named) and all(f'"$HOME/{p.removeprefix("~/")}"' in linux for p in named),
    )
    home = pathlib.Path("/h")
    files = [
        p.relative_to(home)
        for job in jobsandbox.JOBS
        for p in jobsandbox.linux_files(policy, job, home, home / "Research" / "Harness")
    ]
    case(
        f"the kit makes each pin of the rule list that is a file, with mode 600: {files}",
        ok=bool(files)
        and all(f'"$HOME/{p}"' in linux for p in files)
        and '(umask 077 && mkdir -p "$(dirname "$lock")" && : >> "$lock")' in linux,
    )


def pocl_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """Kaimon's PoCL cache: the plist and the unit set POCL_CACHE_DIR below ~/.cache/kaimon, and on
    macOS and on Linux one step creates that directory, mode 700 where it creates it, before the
    Kaimon job is loaded, and leaves an existing directory as it is."""
    plist = plistlib.loads((REPO / "launchagents" / "kaimon.plist").read_bytes())
    variables = cast("dict[str, str]", plist["EnvironmentVariables"])
    case(
        f"kaimon.plist sets POCL_CACHE_DIR to {{home}}/{POCL_CACHE}: {variables.get('POCL_CACHE_DIR')!r}",
        ok=variables.get("POCL_CACHE_DIR") == f"{{home}}/{POCL_CACHE}",
    )
    unit = (REPO / "systemd" / "kaimon.service").read_text(encoding="utf-8").splitlines()
    case(
        f"kaimon.service sets POCL_CACHE_DIR to {{home}}/{POCL_CACHE}: "
        f"{[line for line in unit if 'POCL' in line]}",
        ok=[line for line in unit if "POCL" in line and not line.startswith("#")]
        == [f"Environment=POCL_CACHE_DIR={{home}}/{POCL_CACHE}"],
    )
    dummy = profile_module.load(profile_module.DUMMY, home=profile_module.DUMMY_HOME)
    rendered = plistlib.loads(
        profile_module.render_file(REPO / "launchagents" / "kaimon.plist", dummy).encode("utf-8")
    )
    got = cast("dict[str, str]", rendered["EnvironmentVariables"]).get("POCL_CACHE_DIR")
    case(
        f"kaimon.plist rendered with the dummy profile sets POCL_CACHE_DIR in its home: {got!r}",
        ok=got == f"{profile_module.DUMMY_HOME}/{POCL_CACHE}",
    )
    for system, fakes, load in (
        ("Darwin", MACOS_FAKES, "launchctl "),
        ("Linux", LINUX_FAKES, "systemctl "),
    ):
        s = scratch(tmp, f"pocl-{system}", fakes)
        machine = s.machine(system)
        options = s.options()
        loaded = profile_module.load(options.profile, home=str(machine.home))
        steps = plan(machine, JOBS_ONLY, loaded, options, pins).steps
        shown = [step.show for step in steps]
        target = s.home / POCL_CACHE
        at = [i for i, line in enumerate(shown) if POCL_CACHE in line]
        loads = [i for i, line in enumerate(shown) if line.startswith(load)]
        case(
            f"on {system}, one step creates ~/{POCL_CACHE}, before the first {load.strip()} step: "
            f"{[shown[i] for i in at]} at {at}, loads at {loads}",
            ok=[shown[i] for i in at] == [f"mkdir -p {target}, each new directory mode 700"]
            and bool(loads)
            and at[0] < loads[0],
        )
        if len(at) != 1:
            continue
        action = steps[at[0]].action
        first = action()
        modes = {
            str(d.relative_to(s.home)): oct(d.stat().st_mode & 0o777) if d.is_dir() else None
            for d in (target.parent.parent, target.parent, target)
        }
        case(
            f"on {system}, the step creates ~/{POCL_CACHE} and each directory it creates with mode 700: "
            f"{first!r} {modes}",
            ok=first is None and set(modes.values()) == {"0o700"},
        )
        target.chmod(0o755)
        second = action()
        case(
            f"on {system}, the step run again succeeds and leaves the existing ~/{POCL_CACHE} as it is: "
            f"{second!r} {oct(target.stat().st_mode & 0o777)}",
            ok=second is None and oct(target.stat().st_mode & 0o777) == "0o755",
        )
        shutil.rmtree(s.home / ".cache")
        (s.home / ".cache").write_text("", encoding="utf-8")
        failed = action()
        case(
            f"on {system}, a file at ~/.cache fails the step with the path: {failed!r}",
            ok=failed is not None and failed.startswith(f"cannot create {s.home / '.cache'}"),
        )


def choice_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The questions for the frontends and the components: the loop of the checkbox list, which
    picker runs, and `checkboxes` with and without a terminal that curses can use."""
    checkbox_cases(case)
    picker_cases(case, tmp, pins)
    checkboxes_cases(case)


def linux_bwrap_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The jobs under bwrap on Linux, plus the `lean` component cases."""
    bwrap_cases(case, tmp, pins)
    bwrap_refusal_cases(case, tmp, pins)
    bwrap_text_cases(case)
    lean_cases(case, tmp, pins)


def lean_cases(case: Case, tmp: pathlib.Path, pins: Pins) -> None:
    """The `lean` component on macOS and Linux: Homebrew `elan-init` vs upstream installer,
    `uv tool install lean-lsp-mcp`, `.elan/bin` on Linux PATH, and omitted when `lean` is off."""
    s = scratch(tmp, "lean", MACOS_FAKES)
    sl = scratch(tmp, "lean-linux", LINUX_FAKES)
    lean_only = profile_module.Setup(frontends=(), components=("lean",))
    mac_lines = shows(s.machine("Darwin"), lean_only, s.options(), pins)
    case(
        f"on macOS, `lean` installs elan-init via brew and lean-lsp-mcp via uv tool: {mac_lines}",
        ok=any(line.startswith("brew install ") and "elan-init" in line.split() for line in mac_lines)
        and LEAN_LSP_MCP in mac_lines,
    )
    linux_lines = shows(sl.machine("Linux"), lean_only, sl.options(), pins)
    case(
        f"on Linux, `lean` installs elan via elan-init.sh and lean-lsp-mcp via uv tool: {linux_lines}",
        ok=ELAN in linux_lines and LEAN_LSP_MCP in linux_lines,
    )
    case(
        "on Linux, missing_path includes .elan/bin when `lean` is chosen and omits it on macOS",
        ok=".elan/bin" in missing_path(sl.machine("Linux"), lean_only)
        and ".elan/bin" not in missing_path(s.machine("Darwin"), lean_only),
    )
    no_lean = profile_module.Setup(frontends=(), components=())
    none_lines = shows(s.machine("Darwin"), no_lean, s.options(), pins)
    case(
        f"without `lean`, neither elan-init nor lean-lsp-mcp runs: {none_lines}",
        ok=not any("elan" in line or "lean-lsp-mcp" in line for line in none_lines),
    )
    # lean-lsp-mcp is checked at ~/.local/bin/lean-lsp-mcp, matching the adapters' command path.
    s.fake("lean-lsp-mcp", "exit 0")
    path_only = shows(s.machine("Darwin"), lean_only, s.options(), pins)
    case(
        f"a lean-lsp-mcp outside ~/.local/bin still installs into ~/.local/bin: {path_only}",
        ok=LEAN_LSP_MCP in path_only,
    )
    marker = s.home / ".local" / "bin" / "lean-lsp-mcp"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("#!/bin/sh\n", encoding="utf-8")
    with_marker = shows(s.machine("Darwin"), lean_only, s.options(), pins)
    case(
        f"with ~/.local/bin/lean-lsp-mcp present, lean-lsp-mcp is not installed again: {with_marker}",
        ok=LEAN_LSP_MCP not in with_marker,
    )
    loaded = profile_module.load(s.profile, home=str(s.home))
    no_proj_hand = plan(s.machine("Darwin"), lean_only, loaded, s.options(), pins).by_hand
    case(
        f"with `lean` and no lean_project, by_hand names lean_project and lake build: {no_proj_hand}",
        ok=any(
            "lean_project" in line
            and "lake exe cache get && lake build" in line
            and "harness install --apply" in line
            for line in no_proj_hand
        ),
    )
    formal = s.home / "Research" / "Formal"
    with_missing_proj = dataclasses.replace(loaded, lean_project=str(formal))
    missing_proj_hand = plan(s.machine("Darwin"), lean_only, with_missing_proj, s.options(), pins).by_hand
    case(
        f"with `lean` and a missing Lake project, by_hand names the path and lake build: {missing_proj_hand}",
        ok=any(
            str(formal) in line and "lake exe cache get && lake build" in line for line in missing_proj_hand
        ),
    )
    formal.mkdir(parents=True)
    for lakefile in ("lakefile.toml", "lakefile.lean"):
        path = formal / lakefile
        path.write_text('name = "Formal"\n', encoding="utf-8")
        present_hand = plan(s.machine("Darwin"), lean_only, with_missing_proj, s.options(), pins).by_hand
        case(
            f"with `lean` and {lakefile} present, no Lean by_hand line is printed: {present_hand}",
            ok=not any("Lean 4 project" in line for line in present_hand),
        )
        path.unlink()
    off_hand = plan(s.machine("Darwin"), no_lean, loaded, s.options(), pins).by_hand
    case(
        f"without `lean`, no Lean by_hand line is printed: {off_hand}",
        ok=not any("Lean 4 project" in line for line in off_hand),
    )
    page = (REPO / "docs" / "src" / "setup-reference.md").read_text(encoding="utf-8").splitlines()
    case(
        "the installers of elan and lean-lsp-mcp are lines of setup-reference.md",
        ok=ELAN in page and LEAN_LSP_MCP in page,
    )


def selftest() -> tuple[int, int]:
    """The cases of the functions above: (number of cases, number wrong)."""
    total = wrong = 0

    def case(label: str, *, ok: bool) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  setup: {label}")

    # No case reaches the network, a mutated one neither: each release is at a port that refuses.
    pins = offline_pins(load_pins())
    with tempfile.TemporaryDirectory(prefix="harness-setup-") as tmp:
        root = pathlib.Path(tmp).resolve()
        pins_cases(case, root)
        version_cases(case)
        refusal_cases(case, root, pins)
        macos_cases(case, root, pins)
        linux_cases(case, root, pins)
        linux_jobs_cases(case, root, pins)
        plan_cases(case, root, pins)
        node_plan_cases(case, root, pins)
        step_cases(case, root, pins)
        helper_cases(case, root)
        choice_cases(case, root, pins)
        dry_run_cases(case, root, pins)
        release_cases(case, root)
        tree_cases(case, root)
        tree_refusal_cases(case, root)
        srt_file_cases(case, root)
        srt_plan_cases(case, root, pins)
        missing_file_cases(case, root, pins)
        srt_install_cases(case, root)
        srt_refusal_cases(case, root)
        ubuntu_2404_cases(case, root)
        interactive_cases(case, root, pins)
        question_cases(case, root, pins)
        token_cases(case, root)
        token_wait_cases(case, root, pins)
        clone_cases(case, root, pins)
        no_remote_cases(case, root, pins)
        ask_remote_cases(case, root, pins)
        path_cases(case, root, pins)
        yes_cases(case, root, pins)
        header_cases(case)
        string_header_cases(case, root, pins)
        edge_cases(case, root)
        redirect_cases(case, root)
        apt_cache_cases(case, root, pins)
        recheck_cases(case, root, pins)
        doctor_cases(case, root, pins)
        trust_cases(case, root, pins)
        sandbox_cases(case, root, pins)
        linux_bwrap_cases(case, root, pins)
        pocl_cases(case, root, pins)
    return total, wrong
