"""The cases of `harness.doctor`: minimums against `docs/src/dependencies.md`, `FIX` sections
against the setup pages, each status of each check on Linux and macOS fixtures, exit codes, and a
subprocess run on the contract sweep's fixture."""

import argparse
import contextlib
import dataclasses
import io
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Collection, Generator, Mapping, Sequence
from typing import Protocol, TypedDict, Unpack, cast
from unittest import mock

from harness import REPO, fsutil, install, sweep
from harness import doctor as doctor_module
from harness import profile as profile_module
from harness.doctor import (
    FIX,
    HARNESS,
    MINIMUMS,
    OMP_CONFIG,
    RTK_TRUST,
    SANDBOX,
    SECTIONS,
    TOOLS,
    VERSION,
    WIDTH,
    Result,
    cmd_doctor,
    environment,
    run_checks,
    system,
)

# A token whose value must never reach the output.
TOKEN = "kaimon_" + "5e" * 20
# What each tool prints on each system, {command: [(pattern of its arguments, stdout, stderr,
# exit status)]}. The macOS lines are recorded from the tools on a Mac set up by the steps of
# setup-reference.md, but for actionlint, whose line is the form of its releases, and launchctl,
# whose lines are written from its known form: in a session's sandbox it gives no answer. The
# Linux versions are those of a machine with Ubuntu 26.04 set up by the steps of
# setup-reference.md, each in its tool's form: the lines of gh and shellcheck are the form of
# their upstream releases, and those of systemctl, loginctl and bwrap are written from their known
# form around the answers that the machine gave, such as `Linger=no` and `active`. The Linux line
# of uv is written: the version of the release that bin/harness fetches, without the build note
# that follows it.
SHELLCHECK = (
    "ShellCheck - shell script analysis tool\nversion: 0.11.0\nlicense: GNU General Public License, "
    "version 3\nwebsite: https://www.shellcheck.net\n"
)
SYSTEMD_TIMERS = (
    "NEXT                            LEFT LAST                              PASSED "
    "UNIT                    ACTIVATES\n"
    "Wed 2026-10-21 04:30:00 CEST      9h -                                      - "
    "julia-update.timer      julia-update.service\n"
    "Tue 2026-10-20 19:12:13 CEST 13min Tue 2026-10-20 18:57:13 CEST 1min 2s ago "
    "claude-autocommit.timer claude-autocommit.service\n"
    "Wed 2026-10-21 05:00:00 CEST      9h -                                      - "
    "worktree-sweep.timer    worktree-sweep.service\n\n3 timers listed.\n"
    "Pass --all to see loaded but inactive timers, too.\n"
)
NO_BUS = "Failed to connect to user scope bus via local transport: No such file or directory\n"
# A permission rule of OpenCode, as its `debug` commands print one.
ALLOW_ALL = {"action": "*", "resource": "*", "effect": "allow"}
SHELL_DENY = {"action": "shell", "resource": "git push --force*", "effect": "deny"}

type _StubCase = tuple[str, str, str, int]
type _Check = Callable[[object, str], object]
type _Change = Callable[["Fixture"], object]


class _Boot(Protocol):
    STAMP: str

    def stamp_text(self, *, dev: bool) -> str: ...


class RunOptions(TypedDict, total=False):
    """The options of a run on a Fixture, each optional: `full` and `sandbox` as the command line
    sets them, the `arch` that `machine` returns, the tools of TOOLS that the run checks (`only`),
    the path of models.toml, and `extra` variables of the environment."""

    full: bool
    sandbox: bool
    arch: str | None
    only: Collection[str] | None
    models: str | None
    extra: Mapping[str, str] | None


class _CaseFn(Protocol):
    def __call__(
        self,
        label: str,
        want: Mapping[str, str],
        change: _Change = ...,
        sections: Sequence[str] = (),
        **options: Unpack[RunOptions],
    ) -> tuple[dict[str, Result], str]: ...


class _ExpectFn(Protocol):
    def __call__(
        self,
        label: str,
        got: Mapping[str, Result],
        want: Mapping[str, str],
        text: str = "",
        *,
        darwin: bool | None = None,
    ) -> None: ...


@dataclasses.dataclass(frozen=True)
class _StatusCtx:
    case: _CaseFn
    expect: _ExpectFn
    fixture: Callable[[], Fixture]
    check: _Check
    claude: pathlib.Path
    system_name: str


def _noop(_f: Fixture) -> None:
    pass


def _boot() -> _Boot:
    return cast("_Boot", install.boot())


def _git_program() -> str:
    return shutil.which("git") or "git"


def _init_claude_repo(claude: pathlib.Path, origin_url: str) -> None:
    git = _git_program()
    subprocess.run(
        [git, "init", "-q", "-b", "main", str(claude)],
        check=True,
        capture_output=True,
        env=environment() | GIT_ENV,
        timeout=60,
    )
    subprocess.run(
        [git, "-C", str(claude), "remote", "add", "origin", origin_url],
        check=True,
        capture_output=True,
        env=environment() | GIT_ENV,
        timeout=60,
    )


def opencode_documents(permissions: list[dict[str, str]]) -> str:
    """The stdout of `opencode debug config --standalone` in the form of OpenCode 2.4.6, shortened:
    the documents of opencode.json and opencode.jsonc, whose `info` holds `permissions`, and the
    configuration directory."""
    return json.dumps(
        [
            {
                "type": "document",
                "path": "/home/me/.config/opencode/opencode.json",
                "info": {"model": "provider/model"},
            },
            {
                "type": "document",
                "path": "/home/me/.config/opencode/opencode.jsonc",
                "info": {"model": "provider/model", "permissions": permissions},
            },
            {"type": "directory", "path": "/home/me/.config/opencode"},
        ]
    )


def opencode_agents(*agents: tuple[str, list[dict[str, str]]]) -> str:
    """The stdout of `opencode debug agents --standalone` in the form of OpenCode 2.4.6, shortened:
    one agent for each (id, permissions) of `agents`, the first with a model and the others with
    `model` null."""
    return json.dumps(
        [
            {
                "id": agent,
                "name": agent,
                "mode": "subagent",
                "hidden": False,
                "model": {"id": "model", "providerID": "provider"} if n == 0 else None,
                "permissions": permissions,
            }
            for n, (agent, permissions) in enumerate(agents)
        ]
    )


OPENCODE_CONFIG = opencode_documents(
    [ALLOW_ALL, {"action": "read", "resource": "/home/me/.ssh/**", "effect": "deny"}, SHELL_DENY]
)
OPENCODE_AGENTS = opencode_agents(
    ("build", [ALLOW_ALL, SHELL_DENY]),
    ("reader", [ALLOW_ALL, SHELL_DENY, {"action": "read", "resource": "**", "effect": "allow"}]),
)
COMMON: dict[str, list[_StubCase]] = {
    "elan": [("--version", "elan 4.5.0\n", "", 0)],
    "fatou": [("--version", "fatou 0.24.0\n", "", 0)],
    "gitleaks": [("version", "8.30.1\n", "", 0)],
    "rtk": [("--version", "rtk 1.0.1\n", "", 0)],
    "omp": [("--version", "omp/18.12.3\n", "", 0)],
    "shellcheck": [("--version", SHELLCHECK, "", 0)],
}
OPENCODE_DEBUG: list[_StubCase] = [
    ("debug config --standalone", OPENCODE_CONFIG, "", 0),
    ("debug agents --standalone", OPENCODE_AGENTS, "", 0),
]
LINUX: dict[str, list[_StubCase]] = COMMON | {
    "python3": [("--version", "Python 3.14.4\n", "", 0)],
    "uv": [("--version", "uv 0.13.5\n", "", 0)],
    "gh": [
        (
            "--version",
            "gh version 2.46.0 (2024-03-01)\nhttps://github.com/cli/cli/releases/tag/v2.46.0\n",
            "",
            0,
        )
    ],
    "node": [("--version", "v22.22.1\n", "", 0)],
    "actionlint": [
        (
            "--version",
            "1.7.12\ninstalled by downloading from release page\n"
            "built with go1.26.1 compiler for linux/amd64\n",
            "",
            0,
        )
    ],
    "julia": [("--version", "julia version 1.13.1\n", "", 0), ("-e using Revise", "", "", 0)],
    "juliaup": [("--version", "Juliaup 1.22.7\n", "", 0)],
    "claude": [("--version", "2.1.304 (Claude Code)\n", "", 0)],
    "opencode": [("--version", "opencode v2.1.1\n", "", 0), *OPENCODE_DEBUG],
    "jq": [("--version", "jq-1.8.1\n", "", 0)],
    "bwrap": [("--ro-bind / / --dev /dev --unshare-user --unshare-pid true", "", "", 0)],
    "socat": [("*", "", "", 0)],
    "rg": [("*", "", "", 0)],
    "loginctl": [("show-user * -p Linger", "Linger=yes\n", "", 0)],
    "systemctl": [
        ("--user is-active kaimon.service", "active\n", "", 0),
        ("--user list-timers --no-pager", SYSTEMD_TIMERS, "", 0),
    ],
}
LAUNCHCTL = (
    '{\n\t"LimitLoadToSessionType" = "Aqua";\n\t"Label" = "org.example.{job}";\n\t"OnDemand" = false;\n'
    '\t"LastExitStatus" = 0;\n\t"PID" = 4242;\n\t"Program" = "/Users/me/.local/bin/{job}";\n'
    '\t"ProgramArguments" = (\n\t\t"/Users/me/.local/bin/{job}";\n\t);\n};\n'
)
MACOS: dict[str, list[_StubCase]] = COMMON | {
    "python3": [("--version", "Python 3.14.8\n", "", 0)],
    "uv": [("--version", "uv 0.13.5 (Homebrew 2026-10-22 aarch64-apple-darwin)\n", "", 0)],
    "gh": [
        (
            "--version",
            "gh version 2.102.0 (2026-09-30)\nhttps://github.com/cli/cli/releases/tag/v2.102.0\n",
            "",
            0,
        )
    ],
    "node": [("--version", "v26.12.0\n", "", 0)],
    "actionlint": [
        (
            "--version",
            "1.7.12\ninstalled by downloading from release page\n"
            "built with go1.26.1 compiler for darwin/arm64\n",
            "",
            0,
        )
    ],
    "julia": [("--version", "julia version 1.13.2\n", "", 0), ("-e using Revise", "", "", 0)],
    "fatou": [("--version", "fatou 0.23.0\n", "", 0)],
    "juliaup": [("--version", "Juliaup 1.18.9\n", "", 0)],
    "claude": [("--version", "2.1.303 (Claude Code)\n", "", 0)],
    "opencode": [("--version", "opencode v2.1.0\n", "", 0), *OPENCODE_DEBUG],
    "rtk": [("--version", "rtk 1.0.1\n", "", 0)],
    "jq": [("--version", "jq-1.7.1-apple\n", "", 0)],
    "launchctl": [
        (f"list org.example.{job}", LAUNCHCTL.replace("{job}", job), "", 0)
        for job in ("kaimon", "julia-update", "claude-autocommit", "worktree-sweep")
    ],
}
# The dry run of `harness install` and `harness test`, as their lines end.
INSTALL_OUT = (
    "julia/Project.toml                 already identical\n"
    "\nWARNING: ~/.config/kaimon/auth-token does not exist.\n"
    "         Create it (mode 600, the token alone).\n"
    "\n0 change(s) to make.\n"
)
HARNESS_STUB: list[_StubCase] = [
    ("--profile * install", INSTALL_OUT, "", 0),
    ("test", "ok   sweep: a case\n\n1861 cases, 0 wrong\n", "", 0),
]
PACKAGES = {
    "Aqua": "0.8.18",
    "ExplicitImports": "1.15.0",
    "JET": "0.13.1",
    "JSON": "1.11.0",
    "JuliaFormatter": "2.14.0",
    "JuliaSyntax": "1.0.2",
    "ParallelTestRunner": "2.10.0",
    "TestEnv": "1.103.7",
    "YAML": "0.4.17",
}
GIT_ENV = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
GIT_VERSION = {"Linux": "git version 2.53.0\n", "Darwin": "git version 2.54.0 (Apple Git-157)\n"}


def stub(path: pathlib.Path, cases: Sequence[_StubCase]) -> None:
    """An executable shell script at `path` that answers its arguments, "$*", with the first case
    of `cases`, [(pattern, stdout, stderr, exit status)], whose pattern matches; `*` in a pattern
    matches anything, as in a shell `case`. Arguments that no case matches exit 99."""
    lines = ["#!/bin/sh", 'case "$*" in']
    for pattern, out, err, code in cases:
        glob = "*".join(shlex.quote(part) if part else "" for part in pattern.split("*"))
        lines.append(
            f"  {glob}) printf '%s' {shlex.quote(out)}; printf '%s' {shlex.quote(err)} >&2; exit {code} ;;"
        )
    lines += ['  *) echo "stub: no case for $*" >&2; exit 99 ;;', "esac", ""]
    path.write_text("\n".join(lines))
    path.chmod(0o755)


def stubs(directory: pathlib.Path, system_name: str) -> None:
    """The stubs of `system_name` in `directory`, and a `git` that prints its version as the
    system's git does and passes every other call to the real git."""
    for name, cases in (LINUX if system_name == "Linux" else MACOS).items():
        stub(directory / name, cases)
    version = GIT_VERSION[system_name]
    git = _git_program()
    (directory / "git").write_text(
        f'#!/bin/sh\n[ "$*" = --version ] && {{ printf %s {shlex.quote(version)}; '
        f'exit 0; }}\nexec {shlex.quote(git)} "$@"\n'
    )
    (directory / "git").chmod(0o755)


def manifest(versions: Mapping[str, str]) -> str:
    """A Manifest.toml in the form of Julia 1.13, with `versions`, {package: version}."""
    head = (
        '# This file is machine-generated - editing it directly is not advised\n\njulia_version = "1.13.2"\n'
        'manifest_format = "2.1"\nproject_hash = "94acdf3174e6a47bf3ed8d1b53e835f5db8784a4"\n'
    )
    return head + "".join(
        f'\n[[deps.{name}]]\ndeps = ["Dates"]\nuuid = "00000000-0000-0000-0000-000000000000"\n'
        f'version = "{version}"\n'
        for name, version in versions.items()
    )


class Fixture:
    """A scratch HOME one level below `root`, with every step of the setup page done, and a
    directory of stub commands that print what each tool prints on `system`; `results` runs the
    checks of some sections with both."""

    def __init__(self, root: pathlib.Path, system_name: str, claude: pathlib.Path) -> None:
        self.system = system_name
        self.home, self.bin, self.kernel = root / "home", root / "bin", root / "kernel"
        self.julia, self.os_release = root / "julia-env", root / "os-release"
        self.out = io.StringIO()
        config = self.home / ".config" / "research-harness"
        config.mkdir(parents=True)
        self.profile = config / "profile.toml"
        self.profile.write_bytes(profile_module.DUMMY.read_bytes())
        (config / "models.toml").write_bytes((REPO / "examples" / "models.toml").read_bytes())
        (self.home / "Research" / "Environment" / "Agents").mkdir(parents=True)
        (self.home / ".config" / "opencode").mkdir(parents=True)
        self.kaimon = self.home / ".julia" / "bin" / "kaimon"
        self.kaimon.parent.mkdir(parents=True)
        self.kaimon.write_text("#!/bin/sh\n")
        self.kaimon.chmod(0o755)
        self.lean_lsp_mcp = self.home / ".local" / "bin" / "lean-lsp-mcp"
        self.lean_lsp_mcp.parent.mkdir(parents=True)
        self.lean_lsp_mcp.write_text("#!/bin/sh\n")
        self.lean_lsp_mcp.chmod(0o755)
        self.token = self.home / ".config" / "kaimon" / "auth-token"
        self.token.parent.mkdir(parents=True)
        fsutil.write_private(self.token, TOKEN.encode())
        self.rtk_trust = self.home / RTK_TRUST
        self.rtk_trust.parent.mkdir(parents=True)
        fsutil.write_private(self.rtk_trust, b'{"version":1,"trusted":{}}\n')
        self.omp_config = self.home / OMP_CONFIG
        self.omp_config.parent.mkdir(parents=True)
        self.omp_config.write_text("{}\n")
        # The `.env` that names the overlay, as setup-reference.md has the user write it.
        self.omp_env = self.omp_config.parent / ".env"
        self.omp_env.write_text("PI_CONFIG_FILES=~/.omp/agent/harness.yml\n")
        shutil.copytree(claude, self.home / ".claude", symlinks=True)
        self.julia.mkdir()
        (self.julia / "Manifest.toml").write_text(manifest(PACKAGES))
        # The Python environment, synced without the dev group, with a stub of its interpreter.
        self.python = root / "python-env"
        (self.python / "bin").mkdir(parents=True)
        stub(self.python / "bin" / "python", [("*", "3.14.8\n", "", 0)])
        boot = _boot()
        (self.python / boot.STAMP).write_text(boot.stamp_text(dev=False))
        self.kernel.mkdir()
        (self.kernel / "unprivileged_userns_clone").write_text("1\n")
        self.os_release.write_text('PRETTY_NAME="Ubuntu 26.04.1 LTS"\nNAME="Ubuntu"\nVERSION_ID="26.04"\n')
        self.bin.mkdir()
        stubs(self.bin, system_name)
        self.harness = self.bin / "harness-stub"
        stub(self.harness, HARNESS_STUB)

    @contextlib.contextmanager
    def patched(self, **options: Unpack[RunOptions]) -> Generator[argparse.Namespace]:
        """The arguments of a run on this fixture, inside a context with its HOME, its PATH, its
        system and its files in place of the machine's, and stdout in `self.out`; `only` names
        the tools of TOOLS that the run checks, else all, and `extra` adds variables."""
        full, sandbox = options.get("full", False), options.get("sandbox", False)
        arch, only, models = options.get("arch"), options.get("only"), options.get("models")
        extra = options.get("extra")
        env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in (
                SANDBOX,
                "OPENCODE_CONFIG_DIR",
                "PI_CODING_AGENT_DIR",
                "PI_CONFIG_FILES",
                "RESEARCH_HARNESS_PROFILE",
                "RESEARCH_HARNESS_MODELS",
            )
            and not k.startswith("GIT_")
        }
        env.update(
            GIT_ENV,
            HOME=str(self.home),
            PATH=str(self.bin),
            RESEARCH_HARNESS_PYTHON=str(self.python),
            **({SANDBOX: "1"} if sandbox else {}),
        )
        env.update(extra or {})
        self.out = io.StringIO()
        with (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(doctor_module, "system", lambda: self.system),
            mock.patch.object(
                doctor_module,
                "machine",
                lambda: arch or ("x86_64" if self.system == "Linux" else "arm64"),
            ),
            mock.patch.object(doctor_module, "KERNEL", self.kernel),
            mock.patch.object(doctor_module, "OS_RELEASE", self.os_release),
            mock.patch.object(doctor_module, "HARNESS", [str(self.harness)]),
            mock.patch.object(install, "JULIA_ENV", self.julia),
            contextlib.redirect_stdout(self.out),
            mock.patch.object(doctor_module, "TOOLS", [t for t in TOOLS if only is None or t[0] in only]),
        ):
            yield argparse.Namespace(profile=str(self.profile), models=models, full=full)

    def results(self, *sections: str, **options: Unpack[RunOptions]) -> tuple[dict[str, Result], str]:
        """(the Results by name, the printed text) of `sections`, else of every section, on this
        fixture; `options` as `patched` takes them."""
        with self.patched(**options) as args:
            results = run_checks(args, sections or SECTIONS)
        return {r.name: r for r in results}, self.out.getvalue()

    def tool(self, name: str, *cases: _StubCase) -> None:
        """Replace the stub `name` with one that answers `cases`."""
        stub(self.bin / name, list(cases))


def lean_tool_cases(check: _Check, case: _CaseFn, system_name: str) -> None:
    """`Doctor.lean()`: PASS when present, WARN when missing (ignoring copies outside ~/.local/bin),
    and omitted when `[setup]` leaves `lean` out."""
    case("lean tools present", {"elan": "PASS", "lean-lsp-mcp": "PASS"}, sections=("tools",), only=())

    def missing_mcp(f: Fixture) -> None:
        f.lean_lsp_mcp.unlink()
        (f.bin / "lean-lsp-mcp").write_text("#!/bin/sh\n", encoding="utf-8")
        (f.bin / "lean-lsp-mcp").chmod(0o755)

    def missing_elan(f: Fixture) -> None:
        (f.bin / "elan").unlink()

    case(
        "lean-lsp-mcp absent from ~/.local/bin warns even if on PATH",
        {"elan": "PASS", "lean-lsp-mcp": "WARN"},
        missing_mcp,
        ("tools",),
        only=(),
    )
    case(
        "elan absent warns",
        {"elan": "WARN", "lean-lsp-mcp": "PASS"},
        missing_elan,
        ("tools",),
        only=(),
    )

    def without_lean(f: Fixture) -> None:
        text = f.profile.read_text(encoding="utf-8").replace('"lean", ', "", 1)
        f.profile.write_text(text, encoding="utf-8")

    got, _ = case("without lean component", {}, without_lean, ("tools",), only=())
    check(
        "elan" not in got and "lean-lsp-mcp" not in got,
        f"{system_name}: without lean in [setup], elan and lean-lsp-mcp are omitted -> "
        f"{[k for k in ('elan', 'lean-lsp-mcp') if k in got]}",
    )


def _opencode_detail(got: Mapping[str, Result], name: str) -> str:
    return got[name].detail if name in got else ""


def _opencode_fake(
    config: tuple[str, int] = (OPENCODE_CONFIG, 0),
    agents: tuple[str, int] = (OPENCODE_AGENTS, 0),
) -> _Change:
    def change(f: Fixture) -> None:
        f.tool(
            "opencode",
            ("--version", "opencode v2.4.6\n", "", 0),
            ("debug config --standalone", config[0], "config said no\n" if config[1] else "", config[1]),
            ("debug agents --standalone", agents[0], "agents said no\n" if agents[1] else "", agents[1]),
        )

    return change


def _opencode_with_files(*stems: str, then: _Change = _noop) -> _Change:
    def change(f: Fixture) -> None:
        directory = f.home / ".config" / "opencode" / "agents"
        directory.mkdir()
        for stem in stems:
            (directory / f"{stem}.md").write_text("---\ndescription: an agent\n---\n")
        then(f)

    return change


def _opencode_fail_cases(case: _CaseFn, check: _Check, system_name: str) -> None:
    """FAIL and unmasked PASS cases for `OpenCode config` and `OpenCode agents`."""
    names = ("OpenCode config", "OpenCode agents")
    allows = opencode_documents([ALLOW_ALL, {"action": "shell", "resource": "git *", "effect": "allow"}])
    no_jsonc = json.dumps(
        [{"type": "document", "path": "/home/me/.config/opencode/opencode.json", "info": {}}]
    )
    for label, config, said_ in (
        ("debug config exits 1", (OPENCODE_CONFIG, 1), "exits 1"),
        ("debug config prints no JSON", ("Error: no config\n", 0), "no JSON list"),
        ("debug config prints a JSON object", ('{"permissions": []}', 0), "no JSON list"),
        ("debug config without a deny rule", (allows, 0), "no rule of effect deny"),
        ("debug config without opencode.jsonc", (no_jsonc, 0), "no document of opencode.jsonc"),
    ):
        got, _ = case(
            label,
            {"OpenCode config": "FAIL", "OpenCode agents": "PASS"},
            _opencode_fake(config=config),
            ("profile_checks",),
        )
        check(
            said_ in _opencode_detail(got, "OpenCode config")
            and "fix: setup-reference.md, `harness install --apply`"
            in _opencode_detail(got, "OpenCode config"),
            f"{system_name}: {label}: the FAIL says {said_!r} and names the install -> "
            f"{_opencode_detail(got, 'OpenCode config')!r}",
        )

    masked = opencode_agents(
        ("reader", [ALLOW_ALL, SHELL_DENY]),
        ("worker", [ALLOW_ALL, SHELL_DENY, {"action": "shell", "resource": "git *", "effect": "allow"}]),
    )
    star = opencode_agents(("worker", [ALLOW_ALL, SHELL_DENY, ALLOW_ALL]))
    suffixed = opencode_agents(("worker.md", [ALLOW_ALL, SHELL_DENY]))
    for label, files, agents, said_ in (
        ("debug agents exits 1", (), (OPENCODE_AGENTS, 1), "exits 1"),
        ("debug agents prints no JSON", (), ("Error: no agents\n", 0), "no JSON list"),
        ("debug agents prints a JSON object", (), ('{"id": "reader"}', 0), "no JSON list"),
        ("a file whose agent has another case", ("Reader",), (OPENCODE_AGENTS, 0), "'Reader'"),
        ("a file whose agent id ends in .md", ("worker",), (suffixed, 0), "'worker'"),
        ("a shell allow after a shell deny", ("reader",), (masked, 0), "agent 'worker': rule 2 (shell"),
        ("an allow of * after a shell deny", (), (star, 0), "agent 'worker': rule 2 (*"),
    ):
        got, _ = case(
            label,
            {"OpenCode config": "PASS", "OpenCode agents": "FAIL"},
            _opencode_with_files(*files, then=_opencode_fake(agents=agents)),
            ("profile_checks",),
        )
        check(
            said_ in _opencode_detail(got, "OpenCode agents")
            and "fix: setup-reference.md, `harness install --apply`"
            in _opencode_detail(got, "OpenCode agents"),
            f"{system_name}: {label}: the FAIL says {said_!r} and names the install -> "
            f"{_opencode_detail(got, 'OpenCode agents')!r}",
        )

    # An allow before the deny, an allow of another action after it, an ask after it, and a deny
    # of another action before a shell allow mask no shell deny.
    unmasked = opencode_agents(
        (
            "worker",
            [
                ALLOW_ALL,
                {"action": "shell", "resource": "git *", "effect": "allow"},
                SHELL_DENY,
                {"action": "read", "resource": "**", "effect": "allow"},
                {"action": "shell", "resource": "rm *", "effect": "deny"},
            ],
        ),
        (
            "reader",
            [
                ALLOW_ALL,
                {"action": "read", "resource": "/home/me/.ssh/**", "effect": "deny"},
                {"action": "shell", "resource": "git *", "effect": "allow"},
            ],
        ),
        ("asker", [ALLOW_ALL, SHELL_DENY, {"action": "shell", "resource": "git push *", "effect": "ask"}]),
    )
    case(
        "an allow before the shell deny, one of another action or an ask after it, "
        "and a deny of another action before a shell allow",
        dict.fromkeys(names, "PASS"),
        _opencode_with_files("worker", then=_opencode_fake(agents=(unmasked, 0))),
        ("profile_checks",),
    )


def _opencode_env_cases(case: _CaseFn, check: _Check, root: pathlib.Path, system_name: str) -> None:
    """Timeout, XDG scratch directory, and `$OPENCODE_CONFIG_DIR` checks for OpenCode."""
    names = ("OpenCode config", "OpenCode agents")
    # The PATH of a run holds the stubs alone: the fake names sleep by the path that it has here.
    sleep = shutil.which("sleep") or "/bin/sleep"

    def sleeper(f: Fixture) -> None:
        (f.bin / "opencode").write_text(f"#!/bin/sh\nexec {shlex.quote(sleep)} 5\n")

    with mock.patch.object(doctor_module, "TIMEOUT", 1):
        got, _ = case("both commands time out", dict.fromkeys(names, "FAIL"), sleeper, ("profile_checks",))
    check(
        all("exits timeout" in _opencode_detail(got, name) for name in names),
        f"{system_name}: both commands time out: each FAIL says the timeout -> "
        f"{[_opencode_detail(got, n) for n in names]}",
    )

    # The environment: one new directory for XDG_DATA_HOME, XDG_STATE_HOME and XDG_CACHE_HOME,
    # removed after the run; XDG_CONFIG_HOME and OPENCODE_CONFIG_DIR as the caller has them.
    seen = root / f"xdg-seen-{system_name}"
    preset, config_home, config_dir = root / "preset-data", root / "config-home", root / "opencode-dir"
    (config_dir / "agents").mkdir(parents=True)
    (config_dir / "agents" / "reader.md").write_text("---\ndescription: an agent\n---\n")

    def inspecting(f: Fixture) -> None:
        q = shlex.quote
        (f.bin / "opencode").write_text(
            "#!/bin/sh\n"
            f'printf "%s %s %s\\n" "$XDG_DATA_HOME" "$XDG_STATE_HOME" "$XDG_CACHE_HOME" >> {q(str(seen))}\n'
            '[ -d "$XDG_DATA_HOME" ] && [ "$XDG_STATE_HOME" = "$XDG_DATA_HOME" ] '
            '&& [ "$XDG_CACHE_HOME" = "$XDG_DATA_HOME" ] '
            f'&& [ "$XDG_DATA_HOME" != {q(str(preset))} ] '
            f'&& [ "$XDG_CONFIG_HOME" = {q(str(config_home))} ] '
            f'&& [ "$OPENCODE_CONFIG_DIR" = {q(str(config_dir))} ] '
            '|| { echo "wrong environment" >&2; exit 3; }\n'
            'case "$*" in\n'
            f"  'debug config --standalone') printf '%s' {q(OPENCODE_CONFIG)} ;;\n"
            f"  'debug agents --standalone') printf '%s' {q(OPENCODE_AGENTS)} ;;\n"
            "  '--version') printf 'opencode v2.4.6\\n' ;;\n"
            "  *) exit 99 ;;\nesac\n"
        )

    xdg_extra = {
        "XDG_DATA_HOME": str(preset),
        "XDG_STATE_HOME": str(preset),
        "XDG_CACHE_HOME": str(preset),
        "XDG_CONFIG_HOME": str(config_home),
        "OPENCODE_CONFIG_DIR": str(config_dir),
    }
    got, _ = case(
        "the environment of the two commands",
        dict.fromkeys(names, "PASS"),
        inspecting,
        ("profile_checks",),
        extra=xdg_extra,
    )
    runs = seen.read_text().splitlines() if seen.exists() else []
    scratch = {word for line in runs for word in line.split()}
    check(
        len(runs) == 2 and len(scratch) == 1 and not any(pathlib.Path(s).exists() for s in scratch),
        f"{system_name}: both commands run with one new directory for the three XDG variables, removed "
        f"after the run -> {runs}, {[_opencode_detail(got, n) for n in names]}",
    )
    # `opencode --version`, the tool line, runs in the same kind of directory: in a session's
    # sandbox the default place refuses OpenCode's log, and the line would be a SKIP.
    seen.unlink(missing_ok=True)
    got, _ = case(
        "the environment of opencode --version",
        {"OpenCode": "PASS"},
        inspecting,
        ("tools",),
        extra=xdg_extra,
    )
    runs = seen.read_text().splitlines() if seen.exists() else []
    scratch = {word for line in runs for word in line.split()}
    check(
        len(runs) == 1 and len(scratch) == 1 and not any(pathlib.Path(s).exists() for s in scratch),
        f"{system_name}: opencode --version runs with one new directory for the three XDG variables, "
        f"removed after the run -> {runs}, {_opencode_detail(got, 'OpenCode')!r}",
    )
    # The agents directory is that of $OPENCODE_CONFIG_DIR, where it is set.
    ghosts = root / f"opencode-ghost-{system_name}"
    (ghosts / "agents").mkdir(parents=True)
    (ghosts / "agents" / "ghost.md").write_text("---\ndescription: an agent\n---\n")
    got, _ = case(
        "$OPENCODE_CONFIG_DIR with a file that has no agent",
        {"OpenCode config": "PASS", "OpenCode agents": "FAIL"},
        _opencode_with_files("reader"),
        ("profile_checks",),
        extra={"OPENCODE_CONFIG_DIR": str(ghosts)},
    )
    check(
        "'ghost'" in _opencode_detail(got, "OpenCode agents"),
        f"{system_name}: the agents directory of $OPENCODE_CONFIG_DIR is checked -> "
        f"{_opencode_detail(got, 'OpenCode agents')!r}",
    )


def opencode_cases(case: _CaseFn, check: _Check, root: pathlib.Path, system_name: str) -> None:
    """The lines `OpenCode config` and `OpenCode agents`, on fixtures whose `opencode` is a fake
    that prints a fixed JSON or exits non-zero: each PASS, SKIP and FAIL that the two checks
    give, their place after `OpenCode directory`, and the environment of the two commands and of
    `opencode --version`."""
    names = ("OpenCode config", "OpenCode agents")

    # Both PASS: a ported agent for each file, the built-in `build` without one, a model null.
    got, text = case(
        "OpenCode's resolution passes",
        dict.fromkeys(names, "PASS"),
        _opencode_with_files("reader"),
        ("profile_checks",),
    )
    order = [line.split("  ")[1].strip() for line in text.splitlines()]
    place = order.index("OpenCode directory") if "OpenCode directory" in order else -1
    check(
        order[place + 1 : place + 3] == list(names),
        f"{system_name}: OpenCode config and OpenCode agents come right after OpenCode directory -> {order}",
    )
    check(
        "3 permission rules" in _opencode_detail(got, "OpenCode config")
        and "2 agents" in _opencode_detail(got, "OpenCode agents"),
        f"{system_name}: the details name the rule count and the agent count -> "
        f"{_opencode_detail(got, 'OpenCode config')!r}, {_opencode_detail(got, 'OpenCode agents')!r}",
    )

    # SKIP, with the reason.
    def without_opencode(f: Fixture) -> None:
        f.profile.write_text(f.profile.read_text().replace('"opencode", ', "", 1))

    def no_profile(f: Fixture) -> None:
        f.profile.unlink()

    def not_on_path(f: Fixture) -> None:
        (f.bin / "opencode").unlink()

    for label, change, reason in (
        ("[setup] without opencode", without_opencode, "[setup] does not choose opencode"),
        ("a profile that does not load", no_profile, "the profile does not load"),
        ("no opencode on the PATH", not_on_path, "opencode is not on the PATH"),
    ):
        got, _ = case(label, dict.fromkeys(names, "SKIP"), change, ("profile_checks",))
        check(
            all(_opencode_detail(got, name) == reason for name in names),
            f"{system_name}: {label}: both SKIP lines say {reason!r} -> "
            f"{[_opencode_detail(got, name) for name in names]}",
        )

    _opencode_fail_cases(case, check, system_name)
    _opencode_env_cases(case, check, root, system_name)


def minimum_cases(check: _Check) -> None:
    """MINIMUMS against the tables of docs/src/dependencies.md: a tool with a `≥` in its minimum
    cell has exactly those versions, and a tool with none has no minimum here."""
    page = (REPO / "docs" / "src" / "dependencies.md").read_text()
    rows = re.findall(r"^\| ([^|]+?) \| ([^|]+?) \| [^|]+\|$", page, re.M)
    found = {tool: tuple(re.findall(r"≥ (\d+(?:\.\d+)*)", cell)) for tool, cell in rows if tool != "tool"}
    check(len(found) >= 20, f"dependencies.md has {len(found)} rows of tools")
    for tool, floors in found.items():
        check(
            MINIMUMS.get(tool, ()) == floors,
            f"the minimum of {tool}: {MINIMUMS.get(tool, ())} here, {floors} in dependencies.md",
        )
    check(
        set(MINIMUMS) <= set(found),
        f"every tool of MINIMUMS is a row of dependencies.md: {sorted(set(MINIMUMS) - set(found))} are not",
    )
    names = (
        {name for name, *_ in TOOLS}
        | set(PACKAGES)
        | {"Kaimon", "chezmoi", "Antigravity", "srt", "elan", "lean-lsp-mcp"}
    )
    check(
        set(found) == names,
        f"the checks cover each tool of dependencies.md: missing {sorted(set(found) - names)}, "
        f"extra {sorted(names - set(found))}",
    )
    for version, minimum, want in (
        ("8.21", ("8.21",), True),
        ((8, 21, 0), ("8.21",), True),
        ("8.20.9", ("8.21",), False),
        ((8, 20, 9), ("8.21",), False),
        ("0.1", (), True),
        ((0, 1, 0), (), True),
    ):
        got = doctor_module.meets(version, minimum)
        check(got is want, f"doctor.meets({version!r}, {minimum!r}) is {want}: {got}")


def level_two(text: str) -> list[str]:
    """The level-2 headings of the Markdown `text`, outside code fences."""
    found: list[str] = []
    fenced = False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and line.startswith("## "):
            found.append(line[3:].strip())
    return found


def fix_problems(fix: dict[str, tuple[str, str]], pages: pathlib.Path) -> list[str]:
    """Each section of `fix`, `<page>, <heading>`, that is no level-2 heading of `pages`/<page>, a
    missing page included, as `<topic>: <section>`."""
    problems: list[str] = []
    for topic, pair in fix.items():
        for where in dict.fromkeys(pair):
            page, _, heading = where.partition(", ")
            path = pages / page
            if heading not in (level_two(path.read_text(encoding="utf-8")) if path.is_file() else []):
                problems.append(f"{topic}: {where}")
    return problems


def fix_cases(check: _Check, root: pathlib.Path) -> None:
    """The rules of `fix_problems` on a fixture in `root`, then each section of FIX against
    docs/src/."""
    check(
        level_two("## A\n```\n## B\n```\n### C\n## D \n") == ["A", "D"],
        "a heading in a code fence and a level-3 heading are no level-2 headings",
    )
    pages = root / "fix-pages"
    pages.mkdir(parents=True, exist_ok=True)
    (pages / "p.md").write_text("# P\n\n## A\n\n```\n## B\n```\n", encoding="utf-8")
    found = fix_problems(
        {"x": ("p.md, A", "p.md, B"), "y": ("q.md, A", "p.md, A"), "z": ("p.md, C", "p.md, C")}, pages
    )
    check(
        found == ["x: p.md, B", "y: q.md, A", "z: p.md, C"],
        "a section in a code fence and a section of a missing page are problems of FIX, and a section "
        f"that both systems name is one: {found}",
    )
    problems = fix_problems(FIX, REPO / "docs" / "src")
    check(not problems, f"each section of FIX is a level-2 heading of its page: not {problems}")


def page_cases(check: _Check, root: pathlib.Path) -> None:
    """The cases that read the pages of docs/src/: the minimums and the sections of FIX."""
    minimum_cases(check)
    fix_cases(check, root)


def below(floor: str) -> str:
    """The last release before `floor`, as a version string."""
    a, b, c = (int(n) for n in (floor + ".0").split(".")[:3])
    return f"{a}.{b}.{c - 1}" if c else f"{a}.{b - 1}.99" if b else f"{a - 1}.99.99"


def python_cases(case: _CaseFn, check: _Check, system_name: str) -> None:
    """The `Python` line on a system `python3` below 3.14: a WARN that names the version and the
    hooks run by hand when the environment's interpreter is 3.14 or later, else a FAIL, beside the
    `Python environment` line, which stays a FAIL below 3.14 and without an environment."""
    old: _StubCase = ("--version", "Python 3.12.3\n", "", 0)
    env_name = "Python environment"

    def environment_at(version: str) -> _Change:
        def change(f: Fixture) -> None:
            f.tool("python3", old)
            stub(f.python / "bin" / "python", [("*", f"{version}\n", "", 0)])

        return change

    for version in ("3.14.0", "3.15.1"):
        _, text = case(
            f"python3 3.12.3 and an interpreter of the environment at {version}",
            {"Python": "WARN", env_name: "PASS"},
            environment_at(version),
            ("tools",),
            only=("Python",),
        )
        detail = next((line for line in text.splitlines() if line.split()[1:2] == ["Python"]), "")
        check(
            "3.12.3" in detail and "only a hook run by hand needs 3.14" in detail,
            f"{system_name}: the WARN names 3.12.3 and says that only a hook run by hand needs 3.14 -> "
            f"{detail!r}",
        )
    case(
        "python3 3.12.3 and an interpreter of the environment at 3.13.9",
        {"Python": "FAIL", env_name: "FAIL"},
        environment_at("3.13.9"),
        ("tools",),
        only=("Python",),
    )

    def no_environment(f: Fixture) -> None:
        f.tool("python3", old)
        shutil.rmtree(f.python)

    def exits(f: Fixture) -> None:
        f.tool("python3", old)
        stub(f.python / "bin" / "python", [("*", "", "dyld\n", 6)])

    for label, change in (("no Python environment", no_environment), ("an environment that exits 6", exits)):
        case(
            f"python3 3.12.3 and {label}",
            {"Python": "FAIL", env_name: "FAIL"},
            change,
            ("tools",),
            only=("Python",),
        )
    case(
        "python3 3.12.3 and a relative $RESEARCH_HARNESS_PYTHON",
        {"Python": "FAIL", env_name: "FAIL"},
        environment_at("3.14.8"),
        ("tools",),
        only=("Python",),
        extra={"RESEARCH_HARNESS_PYTHON": "relative/env"},
    )


def _machine_linux_cases(case: _CaseFn, check: _Check) -> None:
    """Machine, userns, bwrap, socat, rg, RTK trust, and omp config checks on Linux."""
    case(
        "an architecture the page does not cover",
        {"system": "WARN", "sandbox": "PASS"},
        sections=("machine",),
        arch="riscv64",
    )
    case("aarch64", {"system": "PASS"}, sections=("machine",), arch="aarch64")
    case(
        "unprivileged_userns_clone = 0",
        {"userns clone": "FAIL"},
        lambda f: (f.kernel / "unprivileged_userns_clone").write_text("0\n"),
        ("machine",),
    )
    case(
        "no unprivileged_userns_clone",
        {"userns clone": "PASS"},
        lambda f: (f.kernel / "unprivileged_userns_clone").unlink(),
        ("machine",),
    )
    case(
        "apparmor_restrict_unprivileged_userns = 1",
        {"apparmor userns": "WARN"},
        lambda f: (f.kernel / "apparmor_restrict_unprivileged_userns").write_text("1\n"),
        ("machine",),
    )
    case(
        "apparmor_restrict_unprivileged_userns = 0",
        {"apparmor userns": "PASS"},
        lambda f: (f.kernel / "apparmor_restrict_unprivileged_userns").write_text("0\n"),
        ("machine",),
    )
    refused_bwrap: _StubCase = (
        "--ro-bind / / --dev /dev --unshare-user --unshare-pid true",
        "",
        "bwrap: setting up uid map: Permission denied\n",
        1,
    )
    case("bwrap refused", {"sandbox": "FAIL"}, lambda f: f.tool("bwrap", refused_bwrap), ("machine",))
    case(
        "bwrap refused in a session's sandbox",
        {"sandbox": "SKIP"},
        lambda f: f.tool("bwrap", refused_bwrap),
        ("machine",),
        sandbox=True,
    )
    case("no bwrap", {"sandbox": "FAIL"}, lambda f: (f.bin / "bwrap").unlink(), ("machine",))
    case("no socat", {"socat": "FAIL"}, lambda f: (f.bin / "socat").unlink(), ("machine",))
    case("no rg", {"rg": "FAIL"}, lambda f: (f.bin / "rg").unlink(), ("machine",))

    def no_trust_store(f: Fixture) -> None:
        f.rtk_trust.unlink()

    case("RTK's trust store in place", {"rtk trust": "PASS"}, sections=("machine",))
    case("no RTK trust store", {"rtk trust": "FAIL"}, no_trust_store, ("machine",))
    case(
        "no RTK trust store in a session's sandbox",
        {"rtk trust": "SKIP"},
        no_trust_store,
        ("machine",),
        sandbox=True,
    )

    def no_omp_config(f: Fixture) -> None:
        f.omp_config.unlink()

    def no_omp(f: Fixture) -> None:
        f.omp_config.unlink()
        text = f.profile.read_text()
        f.profile.write_text(text.replace('"opencode", "omp", "antigravity"', '"opencode", "antigravity"'))

    case("oh-my-pi's settings file in place", {"omp config": "PASS"}, sections=("machine",))
    case("no oh-my-pi settings file", {"omp config": "FAIL"}, no_omp_config, ("machine",))
    case(
        "no oh-my-pi settings file in a session's sandbox",
        {"omp config": "SKIP"},
        no_omp_config,
        ("machine",),
        sandbox=True,
    )
    got, _ = case("no oh-my-pi settings file without omp", {}, no_omp, ("machine",))
    check("omp config" not in got, f"without omp, no check of oh-my-pi's settings file: {sorted(got)}")


def _machine_darwin_cases(case: _CaseFn, check: _Check) -> None:
    """Machine checks on macOS and an unsupported system."""
    case("macOS", {"system": "PASS"}, sections=("machine",))
    got, _ = case(
        "another system",
        {"system": "WARN"},
        lambda f: setattr(f, "system", "FreeBSD"),
        ("machine", "jobs"),
    )
    check(
        set(got) == {"system", "Kaimon"},
        f"another system has no machine-specific check and no job: {sorted(got)}",
    )

    def other(f: Fixture) -> None:
        f.system = "FreeBSD"
        (f.bin / "julia").unlink()

    got, _ = case("another system without julia", {"Julia": "FAIL"}, other, ("tools",), only=("Julia",))
    detail = got["Julia"].detail
    check(
        detail.endswith("(fix: setup-reference.md, The packages)"),
        f"another system names the section of FIX that fixes the tools -> {detail!r}",
    )

    def other_test(f: Fixture) -> None:
        f.system = "FreeBSD"
        stub(f.harness, [("test", "BAD  a case\n\n1861 cases, 1 wrong\n", "", 1)])

    got, _ = case(
        "another system with a wrong case", {"harness test": "FAIL"}, other_test, ("full",), full=True
    )
    detail = got["harness test"].detail
    check(
        detail.endswith("(fix: setup-linux.md, The check that it worked)"),
        f"another system names the Linux entry of a pair of FIX that differs -> {detail!r}",
    )


def _tool_cases(case: _CaseFn, check: _Check, system_name: str, *, linux: bool) -> None:
    """Every tool of TOOLS: missing, non-zero exit, sandbox SKIP, no version, minimums, and timeouts."""
    printed = (LINUX if linux else MACOS) | {"git": [("--version", GIT_VERSION[system_name], "", 0)]}
    for name, command, flags, without in TOOLS:
        status = "FAIL" if without is None else "WARN"
        one: tuple[str, ...] = (name,)
        case(f"no {command}", {name: status}, lambda f, c=command: (f.bin / c).unlink(), ("tools",), only=one)
        case(
            f"{command} prints no version",
            {name: "WARN"},
            lambda f, c=command, a=flags: f.tool(
                c, (" ".join(a), "command-line tool, no number here\n", "", 0)
            ),
            ("tools",),
            only=one,
        )

        # A version flag that exits non-zero: FAIL for a required tool, WARN for an optional one,
        # and SKIP in a session's sandbox, where gh prints its version, a warning and exits 1.
        def exits_one(f: Fixture, c: str = command, a: list[str] = flags) -> None:
            f.tool(c, (" ".join(a), printed[c][0][1], "warning: failed to load config\n", 1))

        got, _ = case(f"{command} exits 1", {name: status}, exits_one, ("tools",), only=one)
        check(
            f"{' '.join([command, *flags])} exits 1" in got[name].detail,
            f"{system_name}: {command} exits 1 names the exit -> {got[name].detail!r}",
        )
        got, _ = case(
            f"{command} exits 1 in a session's sandbox",
            {name: "SKIP"},
            exits_one,
            ("tools",),
            sandbox=True,
            only=one,
        )
        check(
            "sandbox" in got[name].detail,
            f"{system_name}: the SKIP names the sandbox -> {got[name].detail!r}",
        )
        case(
            f"{command} exits 127",
            {name: status},
            lambda f, c=command, a=flags: f.tool(
                c,
                (
                    " ".join(a),
                    "",
                    "error while loading shared libraries: libfoo.so.1: cannot open shared object file\n",
                    127,
                ),
            ),
            ("tools",),
            only=one,
        )
        case(
            f"{command} prints no version in a session's sandbox",
            {name: "WARN"},
            lambda f, c=command, a=flags: f.tool(
                c, (" ".join(a), "command-line tool, no number here\n", "", 0)
            ),
            ("tools",),
            sandbox=True,
            only=one,
        )
        for floor in MINIMUMS.get(name, ()):
            out = printed[command][0][1]
            # The stub of each tool prints a version.
            at = cast("re.Match[str]", VERSION.search(out)).group(0)
            # The fixture's environment runs 3.14, so a python3 below the minimum is a WARN.
            low = "WARN" if name == "Python" else "FAIL"
            for version, want in ((floor, "PASS"), (below(floor), low)):
                text = out.replace(at, version, 1)
                case(
                    f"{command} at {version}, minimum {' or '.join(MINIMUMS[name])}",
                    {name: want},
                    lambda f, c=command, a=flags, t=text: f.tool(c, (" ".join(a), t, "", 0)),
                    ("tools",),
                    only=one,
                )

    # A working environment runs without uv, so a missing uv is a WARN; the loop above derives
    # the status from the row, and this case states it.
    case("no uv", {"uv": "WARN"}, lambda f: (f.bin / "uv").unlink(), ("tools",), only=("uv",))

    # uv in ~/.local/bin, where the bootstrap fetches it, and not on the PATH: the lookup of the sync.
    def local_uv(f: Fixture) -> None:
        (f.bin / "uv").unlink()
        (f.home / ".local" / "bin").mkdir(parents=True, exist_ok=True)
        stub(f.home / ".local" / "bin" / "uv", [("--version", "uv 0.13.5\n", "", 0)])

    got, _ = case("uv in ~/.local/bin only", {"uv": "PASS"}, local_uv, ("tools",), only=("uv",))
    check(
        ".local/bin/uv" in got["uv"].detail,
        f"{system_name}: the uv line names ~/.local/bin/uv -> {got['uv'].detail!r}",
    )
    for version, want in (("22.11.0", "FAIL"), ("22.12.0", "PASS"), ("20.18.0", "FAIL"), ("23.0.0", "PASS")):
        case(
            f"node at {version}",
            {"Node.js": want},
            lambda f, v=version: f.tool("node", ("--version", f"v{v}\n", "", 0)),
            ("tools",),
            only=("Node.js",),
        )
    case(
        "fatou 0.22 against the minimum 0.22.0",
        {"fatou": "PASS"},
        lambda f: f.tool("fatou", ("--version", "fatou 0.22\n", "", 0)),
        ("tools",),
        only=("fatou",),
    )
    case(
        "a version of gitleaks with a v",
        {"gitleaks": "FAIL"},
        lambda f: f.tool("gitleaks", ("version", "v8.16.0\n", "", 0)),
        ("tools",),
        only=("gitleaks",),
    )

    def garbage(f: Fixture) -> None:
        (f.bin / "jq").write_bytes(b"\x00\x01\x02 not a program\n")

    got, _ = case("a jq that cannot start", {"jq": "WARN"}, garbage, ("tools",), only=("jq",))
    check(
        "cannot start" in got["jq"].detail,
        f"{system_name}: the line names the reason -> {got['jq'].detail!r}",
    )
    with mock.patch.object(doctor_module, "TIMEOUT", 1):
        got, _ = case(
            "a jq that does not answer",
            {"jq": "WARN"},
            lambda f: (f.bin / "jq").write_text("#!/bin/sh\nexec /bin/sleep 5\n"),
            ("tools",),
            only=("jq",),
        )
    check(
        "no answer after 1 s" in got["jq"].detail,
        f"{system_name}: the line names the time -> {got['jq'].detail!r}",
    )


def _package_cases(case: _CaseFn, check: _Check, system_name: str) -> None:
    """Julia packages, Lean tools, and Manifest.toml edge cases."""
    got, _ = case("every Julia package", dict.fromkeys(PACKAGES, "PASS"), sections=("tools",), only=())
    lean_tool_cases(check, case, system_name)
    checked = sorted(set(got) & {name for name, *_ in TOOLS})
    check(not checked, f"{system_name}: a run with only=() checks no tool of TOOLS -> {checked}")
    for name, floor in ((n, MINIMUMS[n][0]) for n in PACKAGES if n in MINIMUMS):
        for version, want in ((floor, "PASS"), (below(floor), "FAIL")):
            case(
                f"{name} {version} in the manifest",
                {name: want},
                lambda f, n=name, v=version: (f.julia / "Manifest.toml").write_text(
                    manifest(PACKAGES | {n: v})
                ),
                ("tools",),
                only=(),
            )
    case(
        "JSON not in the manifest",
        {"JSON": "FAIL", "YAML": "PASS"},
        lambda f: (f.julia / "Manifest.toml").write_text(
            manifest({k: v for k, v in PACKAGES.items() if k != "JSON"})
        ),
        ("tools",),
        only=(),
    )
    case(
        "no manifest",
        dict.fromkeys(PACKAGES, "FAIL"),
        lambda f: (f.julia / "Manifest.toml").unlink(),
        ("tools",),
        only=(),
    )
    case(
        "a manifest that is not TOML",
        dict.fromkeys(PACKAGES, "WARN"),
        lambda f: (f.julia / "Manifest.toml").write_text("[[deps.JSON\n"),
        ("tools",),
        only=(),
    )
    case(
        "a version in the manifest that is no version",
        {"JSON": "WARN"},
        lambda f: (f.julia / "Manifest.toml").write_text(manifest(PACKAGES | {"JSON": "latest"})),
        ("tools",),
        only=(),
    )
    case(
        "a manifest with no table deps",
        dict.fromkeys(PACKAGES, "WARN"),
        lambda f: (f.julia / "Manifest.toml").write_text('julia_version = "1.13.2"\n'),
        ("tools",),
        only=(),
    )
    if os.geteuid() != 0:  # root reads a file of mode 000
        for sandbox, want in ((False, "FAIL"), (True, "SKIP")):
            case(
                f"a manifest that cannot be read, sandbox {sandbox}",
                dict.fromkeys(PACKAGES, want),
                lambda f: (f.julia / "Manifest.toml").chmod(0),
                ("tools",),
                sandbox=sandbox,
                only=(),
            )


def _python_env_cases(case: _CaseFn, check: _Check, system_name: str) -> None:
    """The Python environment check and `python_cases`."""

    def python(f: Fixture) -> pathlib.Path:
        return f.python / "bin" / "python"

    def stamp(f: Fixture) -> pathlib.Path:
        return f.python / _boot().STAMP

    env_name = "Python environment"
    case("a synced Python environment", {env_name: "PASS"}, sections=("tools",), only=())
    case("no Python environment", {env_name: "FAIL"}, lambda f: shutil.rmtree(f.python), ("tools",), only=())
    case(
        "an interpreter of the environment that is a broken link",
        {env_name: "FAIL"},
        lambda f: (python(f).unlink(), python(f).symlink_to(f.python / "gone")),
        ("tools",),
        only=(),
    )

    def exits_six(f: Fixture) -> None:
        stub(python(f), [("*", "", "dyld: Library not loaded\n", 6)])

    case("an interpreter of the environment that exits 6", {env_name: "FAIL"}, exits_six, ("tools",), only=())
    got, _ = case(
        "an interpreter of the environment that exits 6 in a session's sandbox",
        {env_name: "SKIP"},
        exits_six,
        ("tools",),
        sandbox=True,
        only=(),
    )
    check(
        "sandbox" in got[env_name].detail,
        f"{system_name}: the SKIP names the sandbox -> {got[env_name].detail!r}",
    )
    for version, want in (("3.13.9", "FAIL"), ("3.14.0", "PASS"), ("3.15.1", "PASS")):
        case(
            f"an interpreter of the environment at {version}",
            {env_name: want},
            lambda f, v=version: stub(python(f), [("*", f"{v}\n", "", 0)]),
            ("tools",),
            only=(),
        )
    case(
        "an interpreter of the environment that prints no version",
        {env_name: "WARN"},
        lambda f: stub(python(f), [("*", "no number\n", "", 0)]),
        ("tools",),
        only=(),
    )
    case(
        "a stamp of another uv.lock",
        {env_name: "WARN"},
        lambda f: stamp(f).write_text("0" * 64 + " no-dev\n"),
        ("tools",),
        only=(),
    )
    case("no stamp", {env_name: "WARN"}, lambda f: stamp(f).unlink(), ("tools",), only=())
    # The profile of a fixture ends with its [setup] table, so an appended `develop` is its key.
    case(
        "develop = true and a stamp without the dev group",
        {env_name: "WARN"},
        lambda f: f.profile.write_text(f.profile.read_text() + "develop = true\n"),
        ("tools",),
        only=(),
    )
    case(
        "develop = true and a stamp with the dev group",
        {env_name: "PASS"},
        lambda f: (
            f.profile.write_text(f.profile.read_text() + "develop = true\n"),
            stamp(f).write_text(_boot().stamp_text(dev=True)),
        ),
        ("tools",),
        only=(),
    )
    got, _ = case(
        "a relative $RESEARCH_HARNESS_PYTHON",
        {env_name: "FAIL"},
        sections=("tools",),
        extra={"RESEARCH_HARNESS_PYTHON": "relative/env"},
        only=(),
    )
    check(
        "relative/env" in got[env_name].detail and "not an absolute path" in got[env_name].detail,
        f"{system_name}: the line names the relative path, which is not absolute -> {got[env_name].detail!r}",
    )
    python_cases(case, check, system_name)


def _profile_section_cases(
    case: _CaseFn, check: _Check, root: pathlib.Path, system_name: str, *, linux: bool
) -> None:
    """Profile loading, `tree_agents`, OpenCode directory/resolution, oh-my-pi overlay, and branch."""
    for label, text in (
        ("no profile", None),
        ("a profile that is not TOML", "home = \n"),
        ("a relative home", 'home = "h"\n' + profile_module.DUMMY.read_text()),
    ):

        def change(f: Fixture, text: str | None = text) -> None:
            if text is None:
                f.profile.unlink()
            else:
                f.profile.write_text(text)

        case(
            label,
            {
                "profile": "FAIL",
                "tree_agents": "SKIP",
                "OpenCode directory": "PASS",
                "autocommit_branch": "SKIP",
                "install": "SKIP",
            }
            | (
                {
                    "kaimon job": "SKIP",
                    "julia-update job": "SKIP",
                    "autocommit job": "SKIP",
                    "worktree-sweep job": "SKIP",
                }
                if not linux
                else {}
            ),
            change,
            ("profile_checks", "install", "jobs"),
        )
    case(
        "no tree_agents directory",
        {"tree_agents": "FAIL"},
        lambda f: shutil.rmtree(f.home / "Research" / "Environment" / "Agents"),
        ("profile_checks",),
    )
    case(
        "no tree_agents key",
        {"profile": "FAIL", "tree_agents": "SKIP"},
        lambda f: f.profile.write_text(re.sub(r"^tree_agents = .*$", "", f.profile.read_text(), flags=re.M)),
        ("profile_checks",),
    )
    with mock.patch.object(profile_module, "load", side_effect=PermissionError(1, "Operation not permitted")):
        got, _ = case(
            "a profile that cannot be read",
            {"profile": "FAIL", "install": "SKIP"},
            sections=("profile_checks", "install"),
        )
    check(
        "cannot read the profile" in got["profile"].detail,
        f"{system_name}: the line says why -> {got['profile'].detail!r}",
    )
    case(
        "no OpenCode directory",
        {"OpenCode directory": "FAIL"},
        lambda f: shutil.rmtree(f.home / ".config" / "opencode"),
        ("profile_checks",),
    )
    elsewhere = root / "opencode-elsewhere"
    elsewhere.mkdir(parents=True)
    case(
        "$OPENCODE_CONFIG_DIR, and no ~/.config/opencode",
        {"OpenCode directory": "PASS"},
        lambda f: shutil.rmtree(f.home / ".config" / "opencode"),
        ("profile_checks",),
        extra={"OPENCODE_CONFIG_DIR": str(elsewhere)},
    )
    case(
        "an $OPENCODE_CONFIG_DIR that does not exist, and ~/.config/opencode",
        {"OpenCode directory": "FAIL"},
        sections=("profile_checks",),
        extra={"OPENCODE_CONFIG_DIR": str(root / "no-such-directory")},
    )
    opencode_cases(case, check, root, system_name)

    # oh-my-pi's overlay, as OpenCode's directory: named by PI_CONFIG_FILES in the agent directory's
    # `.env`, or a FAIL; a SKIP without `omp`; a `.env` that cannot be read is a SKIP in a sandbox.
    case("PI_CONFIG_FILES names the overlay", {"oh-my-pi overlay": "PASS"}, sections=("profile_checks",))

    def no_env(f: Fixture) -> None:
        f.omp_env.unlink()

    def other_overlay(f: Fixture) -> None:
        f.omp_env.write_text("PI_CONFIG_FILES=~/elsewhere.yml\n")

    def unreadable_env(f: Fixture) -> None:
        f.omp_env.unlink()
        f.omp_env.mkdir()

    def no_omp_frontend(f: Fixture) -> None:
        f.omp_env.unlink()
        text = f.profile.read_text()
        f.profile.write_text(text.replace('"opencode", "omp", "antigravity"', '"opencode", "antigravity"'))

    overlay = case("no ~/.omp/agent/.env", {"oh-my-pi overlay": "FAIL"}, no_env, ("profile_checks",))[0]
    detail = overlay["oh-my-pi overlay"].detail
    check(
        "PI_CONFIG_FILES=~/.omp/agent/harness.yml" in detail,
        f"{system_name}: the line gives the line of the .env -> {detail!r}",
    )
    case(
        "a .env whose PI_CONFIG_FILES names another file",
        {"oh-my-pi overlay": "FAIL"},
        other_overlay,
        ("profile_checks",),
    )
    case("a .env that cannot be read", {"oh-my-pi overlay": "FAIL"}, unreadable_env, ("profile_checks",))
    case(
        "a .env that cannot be read, in a session's sandbox",
        {"oh-my-pi overlay": "SKIP"},
        unreadable_env,
        ("profile_checks",),
        sandbox=True,
    )
    case(
        "[setup] without omp, and no .env", {"oh-my-pi overlay": "SKIP"}, no_omp_frontend, ("profile_checks",)
    )

    def branch_first(f: Fixture) -> None:
        """The key goes first: the fixture's profile ends with its [setup] table."""
        f.profile.write_text('autocommit_branch = "memory/case"\n' + f.profile.read_text())

    got, _ = case("autocommit_branch", {"autocommit_branch": "PASS"}, branch_first, ("profile_checks",))
    check(
        got["autocommit_branch"].detail == "memory/case",
        f"{system_name}: the autocommit_branch line prints the value -> {got['autocommit_branch'].detail!r}",
    )


def _install_section_cases(case: _CaseFn, check: _Check, root: pathlib.Path, system_name: str) -> None:
    """Install dry run status, `--models`, exit 2, and multiline warning alignment."""
    case(
        "an install with changes",
        {"install": "FAIL"},
        lambda f: stub(
            f.harness,
            [("*install", "julia/Project.toml                 REPLACE\n\n5 change(s) to make.\n", "", 1)],
        ),
        ("install",),
    )
    models = root / "models.toml"
    case(
        "--models",
        {"install": "PASS"},
        lambda f: stub(f.harness, [("--profile * --models * install", INSTALL_OUT, "", 0)]),
        ("install",),
        models=str(models),
    )
    case(
        "an install that exits 2",
        {"install": "FAIL"},
        lambda f: stub(f.harness, [("*install", "", "harness install: no profile at /x/profile.toml\n", 2)]),
        ("install",),
    )
    three = INSTALL_OUT.replace(
        "\n0 change",
        "\nWARNING: ~/.omp/agent/.env lacks PI_CONFIG_FILES.\n"
        "\nWARNING: the checkout ~/Research/Harness is 3 commit(s) behind its "
        "origin/main.\n         Run `git pull` there,\n           with care,\n"
        "\n0 change",
    )
    got, text = case(
        "three install warnings",
        {
            "install": "PASS",
            "install warning 1": "WARN",
            "install warning 2": "WARN",
            "install warning 3": "WARN",
        },
        lambda f: stub(f.harness, [("*install", three, "", 0)]),
        ("install",),
    )
    column = " " * (4 + 2 + WIDTH + 2)
    want = [
        f"WARN  {'install warning 3':<{WIDTH}}  the checkout ~/Research/Harness is 3 commit(s) behind its "
        "origin/main.",
        column + "Run `git pull` there,",
        column + "  with care,",
    ]
    lines = text.splitlines()
    at = lines.index(want[0]) if want[0] in lines else -1
    check(
        at >= 0 and lines[at : at + 3] == want and "\n" not in got["install warning 2"].detail,
        f"{system_name}: each line of a three-line install warning is printed, the further lines "
        f"below its WARN line at the column of the detail, and a one-line warning stays one line -> "
        f"{lines[max(at, 0) : at + 3] if at >= 0 else lines}",
    )


def _jobs_common_cases(ctx: _StatusCtx) -> None:
    """Kaimon, Kaimon token, and `~/.claude` repository checks shared by Linux and macOS."""
    case, expect, fixture, check = ctx.case, ctx.expect, ctx.fixture, ctx.check
    claude, system_name = ctx.claude, ctx.system_name
    case(
        "no Kaimon",
        {
            "Kaimon": "WARN",
            "kaimon job": "SKIP",
            "julia-update job": "SKIP",
            "Kaimon token": "SKIP",
            "autocommit job": "PASS",
            "worktree-sweep job": "PASS",
        },
        lambda f: f.kaimon.unlink(),
        ("jobs",),
    )
    case(
        "a Kaimon that is not executable",
        {"Kaimon": "WARN", "kaimon job": "SKIP"},
        lambda f: f.kaimon.chmod(0o644),
        ("jobs",),
    )
    case("no OpenCode", {"Kaimon token": "PASS"}, lambda f: (f.bin / "opencode").unlink(), ("jobs",))
    case("no oh-my-pi", {"Kaimon token": "PASS"}, lambda f: (f.bin / "omp").unlink(), ("jobs",))
    case(
        "neither OpenCode nor oh-my-pi",
        {"Kaimon token": "SKIP"},
        lambda f: ((f.bin / "opencode").unlink(), (f.bin / "omp").unlink()),
        ("jobs",),
    )
    # Antigravity is installed when ~/.gemini is a directory, as its adapter decides.
    case(
        "Antigravity alone",
        {"Kaimon token": "PASS"},
        lambda f: ((f.bin / "opencode").unlink(), (f.bin / "omp").unlink(), (f.home / ".gemini").mkdir()),
        ("jobs",),
    )
    case(
        "Antigravity alone, no token file",
        {"Kaimon token": "FAIL"},
        lambda f: (
            (f.bin / "opencode").unlink(),
            (f.bin / "omp").unlink(),
            (f.home / ".gemini").mkdir(),
            f.token.unlink(),
        ),
        ("jobs",),
    )
    case(
        "a ~/.gemini that is a file",
        {"Kaimon token": "SKIP"},
        lambda f: (
            (f.bin / "opencode").unlink(),
            (f.bin / "omp").unlink(),
            (f.home / ".gemini").write_text("x"),
        ),
        ("jobs",),
    )
    case("no token file", {"Kaimon token": "FAIL"}, lambda f: f.token.unlink(), ("jobs",))
    case("a token of mode 644", {"Kaimon token": "FAIL"}, lambda f: f.token.chmod(0o644), ("jobs",))
    case("an empty token", {"Kaimon token": "FAIL"}, lambda f: f.token.write_text(""), ("jobs",))

    def directory(f: Fixture) -> None:
        f.token.unlink()
        f.token.mkdir(mode=0o600)

    case("a token that is a directory of mode 600", {"Kaimon token": "FAIL"}, directory, ("jobs",))

    real_stat = os.stat

    def denied_stat(
        path: os.PathLike[str] | str | bytes | int,
        *,
        dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> os.stat_result:
        if isinstance(path, (str, os.PathLike)) and str(path).endswith("auth-token"):
            raise PermissionError(1, "Operation not permitted")
        return real_stat(path, dir_fd=dir_fd, follow_symlinks=follow_symlinks)

    for sandbox, want in ((True, "SKIP"), (False, "FAIL")):
        f = fixture()
        with mock.patch.object(os, "stat", side_effect=denied_stat):
            got, text = f.results("jobs", sandbox=sandbox)
        expect(f"a token whose stat is denied, sandbox {sandbox}", got, {"Kaimon token": want}, text)

    git = _git_program()
    case(
        "~/.claude not a repository",
        {"~/.claude repository": "FAIL"},
        lambda f: shutil.rmtree(f.home / ".claude" / ".git"),
        ("jobs",),
    )
    case(
        "~/.claude without an origin",
        {"~/.claude repository": "FAIL"},
        lambda f: subprocess.run(
            [git, "-C", str(f.home / ".claude"), "remote", "remove", "origin"],
            check=True,
            env=environment() | GIT_ENV,
            timeout=60,
        ),
        ("jobs",),
    )

    def inside(f: Fixture) -> None:
        """Make ~/.claude a plain directory in a repository of the home, which has an origin."""
        shutil.rmtree(f.home / ".claude" / ".git")
        for command in (
            ["init", "-q", str(f.home)],
            ["-C", str(f.home), "remote", "add", "origin", "https://example.org/h.git"],
        ):
            subprocess.run([git, *command], check=True, env=environment() | GIT_ENV, timeout=60)

    got, _ = case(
        "~/.claude inside the home's repository", {"~/.claude repository": "FAIL"}, inside, ("jobs",)
    )
    check(
        "inside the repository" in got["~/.claude repository"].detail,
        f"{system_name}: the line names the repository around ~/.claude -> "
        f"{got['~/.claude repository'].detail!r}",
    )
    case("no git", {"~/.claude repository": "FAIL"}, lambda f: (f.bin / "git").unlink(), ("jobs",))
    # As inside a git hook, which exports GIT_DIR: the check still reads ~/.claude.
    case(
        "~/.claude not a repository, with GIT_DIR of another one",
        {"~/.claude repository": "FAIL"},
        lambda f: shutil.rmtree(f.home / ".claude" / ".git"),
        ("jobs",),
        extra={"GIT_DIR": str(claude / ".git")},
    )


def _jobs_linux_cases(case: _CaseFn) -> None:
    """`loginctl` linger and `systemctl --user` unit checks on Linux."""
    case(
        "Linger=no",
        {"linger": "FAIL"},
        lambda f: f.tool("loginctl", ("show-user * -p Linger", "Linger=no\n", "", 0)),
        ("jobs",),
    )
    no_user: _StubCase = (
        "show-user * -p Linger",
        "",
        "Failed to get user: User ID 1000 is not logged in or lingering\n",
        1,
    )
    case("loginctl without an answer", {"linger": "FAIL"}, lambda f: f.tool("loginctl", no_user), ("jobs",))
    case(
        "loginctl without an answer in a session's sandbox",
        {"linger": "SKIP"},
        lambda f: f.tool("loginctl", no_user),
        ("jobs",),
        sandbox=True,
    )
    case("no loginctl", {"linger": "FAIL"}, lambda f: (f.bin / "loginctl").unlink(), ("jobs",))
    timers: _StubCase = ("--user list-timers --no-pager", SYSTEMD_TIMERS, "", 0)
    for state in ("inactive", "failed"):
        case(
            f"kaimon.service {state}",
            {"kaimon job": "FAIL"},
            lambda f, s=state: f.tool(
                "systemctl", ("--user is-active kaimon.service", f"{s}\n", "", 3), timers
            ),
            ("jobs",),
        )
    no_bus: list[_StubCase] = [
        ("--user is-active kaimon.service", "", NO_BUS, 1),
        ("--user list-timers --no-pager", "", NO_BUS, 1),
    ]
    case(
        "systemctl without a bus",
        {
            "kaimon job": "FAIL",
            "julia-update job": "FAIL",
            "autocommit job": "FAIL",
            "~/.claude repository": "SKIP",
            "worktree-sweep job": "FAIL",
        },
        lambda f: f.tool("systemctl", *no_bus),
        ("jobs",),
    )
    case(
        "systemctl without a bus in a session's sandbox",
        {
            "kaimon job": "SKIP",
            "julia-update job": "SKIP",
            "autocommit job": "SKIP",
            "~/.claude repository": "SKIP",
            "worktree-sweep job": "SKIP",
        },
        lambda f: f.tool("systemctl", *no_bus),
        ("jobs",),
        sandbox=True,
    )
    only_no_update = (
        "\n".join(line for line in SYSTEMD_TIMERS.splitlines() if "julia-update" not in line) + "\n"
    )
    case(
        "no julia-update.timer",
        {"julia-update job": "FAIL", "autocommit job": "PASS"},
        lambda f: f.tool(
            "systemctl",
            ("--user is-active kaimon.service", "active\n", "", 0),
            ("--user list-timers --no-pager", only_no_update, "", 0),
        ),
        ("jobs",),
    )
    only_no_autocommit = (
        "\n".join(line for line in SYSTEMD_TIMERS.splitlines() if "claude-autocommit" not in line) + "\n"
    )
    case(
        "no claude-autocommit.timer",
        {"autocommit job": "SKIP", "~/.claude repository": "SKIP", "julia-update job": "PASS"},
        lambda f: f.tool(
            "systemctl",
            ("--user is-active kaimon.service", "active\n", "", 0),
            ("--user list-timers --no-pager", only_no_autocommit, "", 0),
        ),
        ("jobs",),
    )
    case(
        "no claude-autocommit.timer and no ~/.claude repository",
        {"~/.claude repository": "SKIP"},
        lambda f: (
            f.tool(
                "systemctl",
                ("--user is-active kaimon.service", "active\n", "", 0),
                ("--user list-timers --no-pager", only_no_autocommit, "", 0),
            ),
            shutil.rmtree(f.home / ".claude" / ".git"),
        ),
        ("jobs",),
    )

    def no_sweep_timer(f: Fixture) -> None:
        listed = [line for line in SYSTEMD_TIMERS.splitlines() if "worktree-sweep" not in line]
        f.tool(
            "systemctl",
            ("--user is-active kaimon.service", "active\n", "", 0),
            ("--user list-timers --no-pager", "\n".join(listed) + "\n", "", 0),
        )

    case(
        "no worktree-sweep.timer",
        {"worktree-sweep job": "FAIL", "autocommit job": "PASS", "julia-update job": "PASS"},
        no_sweep_timer,
        ("jobs",),
    )
    case(
        "no systemctl",
        {
            "kaimon job": "FAIL",
            "julia-update job": "FAIL",
            "autocommit job": "FAIL",
            "worktree-sweep job": "FAIL",
        },
        lambda f: (f.bin / "systemctl").unlink(),
        ("jobs",),
    )


def _jobs_darwin_cases(case: _CaseFn) -> None:
    """`launchctl` job checks on macOS."""

    def launchctl(*missing: str, error: str | None = None) -> _Change:
        def change(f: Fixture) -> None:
            cases: list[_StubCase] = []
            for job in ("kaimon", "julia-update", "claude-autocommit", "worktree-sweep"):
                if error is not None:
                    cases.append((f"list org.example.{job}", "", error, 1))
                elif job in missing:
                    cases.append(
                        (
                            f"list org.example.{job}",
                            "",
                            f'Could not find service "org.example.{job}" in domain for port\n',
                            113,
                        )
                    )
                else:
                    cases.append((f"list org.example.{job}", LAUNCHCTL.replace("{job}", job), "", 0))
            f.tool("launchctl", *cases)

        return change

    case(
        "kaimon not loaded",
        {"kaimon job": "FAIL", "julia-update job": "PASS"},
        launchctl("kaimon"),
        ("jobs",),
    )
    case(
        "julia-update not loaded",
        {"julia-update job": "FAIL", "kaimon job": "PASS"},
        launchctl("julia-update"),
        ("jobs",),
    )
    case(
        "claude-autocommit not loaded",
        {"autocommit job": "SKIP", "~/.claude repository": "SKIP"},
        launchctl("claude-autocommit"),
        ("jobs",),
    )
    case(
        "claude-autocommit not loaded and no ~/.claude repository",
        {"~/.claude repository": "SKIP"},
        lambda f: (launchctl("claude-autocommit")(f), shutil.rmtree(f.home / ".claude" / ".git")),
        ("jobs",),
    )
    case(
        "worktree-sweep not loaded",
        {"worktree-sweep job": "FAIL", "autocommit job": "PASS", "julia-update job": "PASS"},
        launchctl("worktree-sweep"),
        ("jobs",),
    )
    # In a session's sandbox, `launchctl list <label>` exits 1 and prints nothing.
    case(
        "launchctl without an answer",
        {
            "kaimon job": "FAIL",
            "julia-update job": "FAIL",
            "autocommit job": "FAIL",
            "~/.claude repository": "SKIP",
            "worktree-sweep job": "FAIL",
        },
        launchctl(error=""),
        ("jobs",),
    )
    case(
        "launchctl without an answer in a session's sandbox",
        {
            "kaimon job": "SKIP",
            "julia-update job": "SKIP",
            "autocommit job": "SKIP",
            "~/.claude repository": "SKIP",
            "worktree-sweep job": "SKIP",
        },
        launchctl(error=""),
        ("jobs",),
        sandbox=True,
    )
    case(
        "no launchctl",
        {
            "kaimon job": "FAIL",
            "julia-update job": "FAIL",
            "autocommit job": "FAIL",
            "worktree-sweep job": "FAIL",
        },
        lambda f: (f.bin / "launchctl").unlink(),
        ("jobs",),
    )


def _full_and_empty_path_cases(
    case: _CaseFn, fixture: Callable[[], Fixture], check: _Check, system_name: str
) -> None:
    """`--full` checks and an empty PATH run."""
    case("--full", {"harness test": "PASS", "Revise": "PASS"}, sections=("full",), full=True)
    case(
        "--full with a wrong case",
        {"harness test": "FAIL"},
        lambda f: stub(f.harness, [("test", "BAD  a case\n\n1861 cases, 1 wrong\n", "", 1)]),
        ("full",),
        full=True,
    )
    case(
        "--full with no summary line",
        {"harness test": "FAIL"},
        lambda f: stub(f.harness, [("test", "", "Traceback (most recent call last):\n", 1)]),
        ("full",),
        full=True,
    )
    case(
        "--full without Revise",
        {"Revise": "WARN"},
        lambda f: f.tool(
            "julia",
            ("--version", "julia version 1.13.2\n", "", 0),
            ("-e using Revise", "", "ERROR: ArgumentError: Package Revise not found in current path.\n", 1),
        ),
        ("full",),
        full=True,
    )
    case(
        "--full without julia",
        {"Revise": "FAIL"},
        lambda f: (f.bin / "julia").unlink(),
        ("full",),
        full=True,
    )

    # Nothing on the PATH: each check reports what is missing, and none raises.
    f = fixture()
    for path in f.bin.iterdir():
        if path != f.harness:
            path.unlink()
    try:
        got, _ = f.results()
        raised: str | None = None
    # The case reports what a check raised instead of stopping the suite.
    except (OSError, ValueError, LookupError, TypeError, AttributeError) as e:
        got, raised = {}, repr(e)
    missing = [name for name, _, _, without in TOOLS if without is None]
    check(
        raised is None
        and all(got[name].status == "FAIL" and "not found" in got[name].detail for name in missing),
        f"{system_name}: with nothing on the PATH, each required tool is a FAIL that names it, "
        f"and no check raises -> {raised or [got.get(n) for n in missing if got[n].status != 'FAIL']}",
    )


def status_cases(check: _Check, root: pathlib.Path, system_name: str) -> None:
    """Each status of each check on a fixture of `system_name`."""
    linux = system_name == "Linux"
    claude = root / "claude-template"
    _init_claude_repo(claude, "https://user:url-secret@example.org/m.git")
    n = 0

    def fixture() -> Fixture:
        nonlocal n
        n += 1
        return Fixture(root / f"case{n}", system_name, claude)

    def expect(
        label: str,
        got: Mapping[str, Result],
        want: Mapping[str, str],
        text: str = "",
        *,
        darwin: bool | None = None,
    ) -> None:
        """Each check of `want`, {name: status}, has its status in `got`; a FAIL ends with a fix of
        FIX for its system, macOS when `darwin`, and nothing prints the token or the origin's URL."""
        is_darwin = (not linux) if darwin is None else darwin
        wrong = {
            name: (got[name].status if name in got else None)
            for name, status in want.items()
            if name not in got or got[name].status != status
        }
        sections = {pair[1] or pair[0] if is_darwin else pair[0] for pair in FIX.values()}
        fails = [
            r
            for r in got.values()
            if r.status == "FAIL" and not any(r.detail.endswith(f"(fix: {s})") for s in sections)
        ]
        leaked = TOKEN in text or "url-secret" in text
        check(
            not wrong and not fails and not leaked,
            f"{system_name}: {label} -> {want}"
            + (f"; got {wrong}" if wrong else "")
            + (f"; a FAIL with no fix of this system: {fails}" if fails else "")
            + ("; the output holds a secret" if leaked else ""),
        )

    def case(
        label: str,
        want: Mapping[str, str],
        change: _Change = _noop,
        sections: Sequence[str] = (),
        **options: Unpack[RunOptions],
    ) -> tuple[dict[str, Result], str]:
        f = fixture()
        change(f)
        got, text = f.results(*sections, **options)
        expect(label, got, want, text, darwin=f.system == "Darwin")
        return got, text

    # The whole run on a machine with every step done: no FAIL, and each line in the format.
    got, text = case(
        "every step done",
        dict.fromkeys(
            (
                "system",
                "Python",
                "Python environment",
                "Kaimon",
                "profile",
                "OpenCode config",
                "OpenCode agents",
                "install",
                "kaimon job",
                "julia-update job",
                "autocommit job",
                "~/.claude repository",
                "worktree-sweep job",
                "Kaimon token",
            ),
            "PASS",
        )
        | {"install warning 1": "WARN", "harness test": "SKIP", "Revise": "SKIP"},
    )
    # A further line of an install warning starts at the column of the detail.
    lines = [line for line in text.splitlines() if not line.startswith(" " * (4 + 2 + WIDTH + 2))]
    form = re.compile(rf"(PASS|WARN|FAIL|SKIP)  \S.{{{WIDTH - 1},}}  \S.*")
    check(
        all(form.fullmatch(line) for line in lines) and len(lines) == len(got),
        f"{system_name}: each of the {len(lines)} lines is a status, a name and a detail: "
        f"{[line for line in lines if not form.fullmatch(line)]}",
    )
    check(
        not [r for r in got.values() if r.status == "FAIL"],
        f"{system_name}: every step done gives no FAIL -> {[r for r in got.values() if r.status == 'FAIL']}",
    )

    if linux:
        _machine_linux_cases(case, check)
    else:
        _machine_darwin_cases(case, check)
    _tool_cases(case, check, system_name, linux=linux)
    _package_cases(case, check, system_name)
    _python_env_cases(case, check, system_name)
    _profile_section_cases(case, check, root, system_name, linux=linux)
    _install_section_cases(case, check, root, system_name)
    ctx = _StatusCtx(
        case=case,
        expect=expect,
        fixture=fixture,
        check=check,
        claude=claude,
        system_name=system_name,
    )
    _jobs_common_cases(ctx)
    if linux:
        _jobs_linux_cases(case)
    else:
        _jobs_darwin_cases(case)
    _full_and_empty_path_cases(case, fixture, check, system_name)
    setup_cases(check, root / "setup", system_name, claude)


type _CheckedOnFn = Callable[
    [str, str, tuple[str, ...], tuple[str, ...], tuple[Callable[[pathlib.Path], object], ...]],
    tuple[dict[str, str], dict[str, str], bool],
]


def _setup_layers(statuses: dict[str, str], details: dict[str, str]) -> dict[str, str]:
    """Each `<frontend> layer` Result that names `[setup]`: its frontend and its status."""
    return {
        name.removesuffix(" layer"): status
        for name, status in statuses.items()
        if name.endswith(" layer") and "[setup]" in details[name]
    }


def _setup_unchosen_cases(
    check: _Check,
    checked_on: _CheckedOnFn,
    layer_files: Mapping[str, str],
    system_name: str,
) -> None:
    """Unchosen Claude Code layer files and plan refusals from a symlink among the sources."""

    def no_opencode(home: pathlib.Path) -> None:
        shutil.rmtree(home / ".config" / "opencode")

    def linked(home: pathlib.Path) -> None:
        """A symbolic link among the tree instructions' agents, which every layer's plan refuses."""
        (home / "Research" / "Environment" / "Agents" / "linked.md").symlink_to(
            home / ".config" / "research-harness" / "profile.toml"
        )

    unchosen_matrix: tuple[
        tuple[str, tuple[str, ...], tuple[Callable[[pathlib.Path], object], ...], tuple[str, ...], str, str],
        ...,
    ] = (
        (
            '["opencode"]',
            (".claude/settings.json", ".claude/CLAUDE.md"),
            (),
            ("claude",),
            "2 file(s)",
            "claude",
        ),
        (
            '["opencode"]',
            (".claude/settings.json",),
            (),
            ("claude",),
            "1 file(s)",
            "claude, only settings.json",
        ),
        (
            '["opencode"]',
            (".config/claudex/settings.json",),
            (),
            ("claude",),
            "1 file(s)",
            "claude, only claudex settings.json",
        ),
        (
            '["opencode"]',
            (f".claude/{install.STAMP}",),
            (),
            ("claude",),
            "1 file(s)",
            "claude, only the stamp",
        ),
        ('["claude"]', (), (linked,), tuple(layer_files), "linked.md", "a link among the sources"),
        (
            '["claude"]',
            (),
            (linked, no_opencode),
            ("omp", "antigravity"),
            "linked.md",
            "the link, no OpenCode",
        ),
    )
    for frontends_toml, files, changes, want, said, label in unchosen_matrix:
        statuses, details, changed = checked_on(frontends_toml, '["julia"]', files, (), changes)
        found = _setup_layers(statuses, details)
        check(
            found == dict.fromkeys(want, "WARN")
            and all(name in details[f"{name} layer"] and said in details[f"{name} layer"] for name in want)
            and not changed,
            f"{system_name}: {frontends_toml}, {files} on disk, {label}: a WARN for each of "
            f"{want}, naming [setup], the frontend and {said!r}, and no file changed -> {found}, "
            f"{[details.get(f'{name} layer') for name in want]}, changed {changed}",
        )


def setup_cases(check: _Check, root: pathlib.Path, system_name: str, claude: pathlib.Path) -> None:
    """The checks that the profile's `[setup]` changes, each on a fixture of `system_name` below
    `root` whose ~/.claude is a copy of `claude`: the Julia packages are SKIP without the `julia`
    component, and the OpenCode directory without `opencode`; a frontend that `[setup]` does not
    choose is a WARN that names `[setup]` and the frontend where one file or more of its layer is
    on disk, also the Claude Code layer whose settings.json its plan refuses, and where its plan
    refuses a symbolic link among the sources, naming the link; and nothing where its directory
    holds no such file, where it is OpenCode without its directory, or where it is chosen. The run
    changes no file of the fixture. Without a profile that loads, the Julia packages are
    checked."""
    # A file of each layer as its plan installs it, relative to the fixture's HOME. oh-my-pi's
    # directory is $PI_CODING_AGENT_DIR, set to .omp/agent below the HOME.
    layer_files = {
        "opencode": ".config/opencode/AGENTS.md",
        "omp": ".omp/agent/AGENTS.md",
        "antigravity": ".gemini/config/GEMINI.md",
    }
    n = 0

    def checked_on(
        frontends_toml: str,
        components_toml: str,
        files: tuple[str, ...] = (),
        dirs: tuple[str, ...] = (),
        changes: tuple[Callable[[pathlib.Path], object], ...] = (),
    ) -> tuple[dict[str, str], dict[str, str], bool]:
        """The status and the detail of each Result by name, of the sections `tools`, `profile_checks`
        and `install`, on a fresh fixture whose [setup] chooses `frontends_toml` and
        `components_toml`, with each of `changes` called on its HOME, then `files` written and
        `dirs` made below it; and whether the run changed a file below the HOME."""
        nonlocal n
        n += 1
        f = Fixture(root / f"case{n}", system_name, claude)
        text = f.profile.read_text()
        f.profile.write_text(
            text[: text.index("\n[setup]\n")]
            + f"\n[setup]\nfrontends = {frontends_toml}\ncomponents = {components_toml}\n"
        )
        home = f.home
        for change in changes:
            change(home)
        for d in dirs:
            (home / d).mkdir(parents=True, exist_ok=True)
        for name in files:
            (home / name).parent.mkdir(parents=True, exist_ok=True)
            (home / name).write_text("a file of a layer\n")
        before = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
        results, _ = f.results(
            "tools",
            "profile_checks",
            "install",
            only=(),
            extra={"PI_CODING_AGENT_DIR": str(home / ".omp" / "agent")},
        )
        after = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
        statuses = {name: r.status for name, r in results.items()}
        details = {name: r.detail for name, r in results.items()}
        return statuses, details, before != after

    def no_opencode(home: pathlib.Path) -> None:
        shutil.rmtree(home / ".config" / "opencode")

    every = '["claude", "opencode", "omp", "antigravity"]'
    statuses, details, changed = checked_on(every, '["rtk"]')
    packages = {name: statuses.get(name) for name in PACKAGES}
    check(
        all(s == "SKIP" for s in packages.values())
        and all("julia" in details[name] for name in PACKAGES)
        and statuses.get("OpenCode directory") == "PASS",
        f"{system_name}: [setup] without the julia component: each Julia package is SKIP, naming julia -> "
        f"{packages}, OpenCode directory {statuses.get('OpenCode directory')}",
    )
    # No OpenCode directory: no layer, and no WARN.
    statuses, details, changed = checked_on('["claude"]', '["julia"]', changes=(no_opencode,))
    check(
        statuses.get("OpenCode directory") == "SKIP"
        and "opencode" in details.get("OpenCode directory", "")
        and all(statuses.get(name) == "PASS" for name in PACKAGES)
        and not _setup_layers(statuses, details),
        f"{system_name}: [setup] without opencode: the OpenCode directory is SKIP, and the Julia "
        f"packages pass -> {statuses.get('OpenCode directory')}, {details.get('OpenCode directory')!r}",
    )
    statuses, details, changed = checked_on('["claude"]', '["julia"]', files=tuple(layer_files.values()))
    found = _setup_layers(statuses, details)
    check(
        found == dict.fromkeys(layer_files, "WARN")
        and all(name in details[f"{name} layer"] for name in layer_files)
        and not changed,
        f"{system_name}: claude alone, and a file of each other layer on disk: one WARN each, naming "
        f"[setup] and the frontend, none for claude, and no file changed -> {found}, changed {changed}",
    )
    statuses, details, changed = checked_on('["claude"]', '["julia"]', dirs=(".omp/agent", ".gemini/config"))
    found = _setup_layers(statuses, details)
    check(
        not found and not changed,
        f"{system_name}: claude alone, and the other frontends' directories hold no file of a layer: "
        f"no WARN -> {found}",
    )
    statuses, details, changed = checked_on(every, '["julia"]', files=tuple(layer_files.values()))
    found = _setup_layers(statuses, details)
    check(
        not found and not changed,
        f"{system_name}: every frontend chosen, and a file of each layer on disk: no WARN -> {found}",
    )
    # An unchosen Claude Code layer whose settings.json is not JSON, which its plan refuses: its
    # files, the settings and the stamp among them, are found without that read, and counted. A
    # plan that refuses for another cause than OpenCode's missing directory, a symbolic link among
    # the sources that every layer copies: a WARN for each unchosen frontend that names it and the
    # refusal, whatever is on disk; none for OpenCode without its directory.
    _setup_unchosen_cases(check, checked_on, layer_files, system_name)
    # A profile that does not load chooses nothing to skip: the Julia packages are checked.
    f = Fixture(root / "no-profile", system_name, claude)
    f.profile.unlink()
    results, _ = f.results("tools", only=())
    packages = {name: results[name].status if name in results else None for name in PACKAGES}
    check(
        all(s == "PASS" for s in packages.values()),
        f"{system_name}: no profile: each Julia package is checked and passes -> {packages}",
    )


def exit_cases(check: _Check, root: pathlib.Path) -> None:
    """The exit status: 0 with PASS, WARN and SKIP lines only, 1 with a FAIL; and 2 on a usage
    error, in a process of its own."""
    claude = root / "claude-template"
    _init_claude_repo(claude, "https://example.org/m.git")
    this = system() if system() in ("Linux", "Darwin") else "Linux"

    def old_python3(f: Fixture) -> None:
        f.tool("python3", ("--version", "Python 3.12.3\n", "", 0))

    cases: tuple[tuple[str, _Change, int], ...] = (
        ("only PASS, WARN and SKIP", _noop, 0),
        ("one FAIL", lambda f: f.token.chmod(0o644), 1),
        ("a WARN for python3 3.12.3 beside an environment of 3.14", old_python3, 0),
        (
            "one FAIL in the install",
            lambda f: stub(f.harness, [("*install", "\n1 change(s) to make.\n", "", 1)]),
            1,
        ),
    )
    for label, change, want in cases:
        f = Fixture(root / label.replace(" ", "-").replace(",", ""), this, claude)
        change(f)
        with f.patched() as args:
            code = cmd_doctor(args)
        statuses = sorted({line[:4] for line in f.out.getvalue().splitlines()[:-2]})
        check(code == want, f"{label}: exit {code} -> {statuses}")
    unknown_component_case(check, Fixture(root / "unknown-component", this, claude))
    for argv in (["doctor", "--bogus"], ["doctor", "extra"]):
        p = subprocess.run([*HARNESS, *argv], capture_output=True, text=True, check=False, timeout=60)
        check(
            p.returncode == 2 and "Traceback" not in p.stderr,
            f"harness {' '.join(argv)}: exit {p.returncode}",
        )


def unknown_component_case(check: _Check, f: Fixture) -> None:
    """A profile whose `[setup]` names a component that it cannot choose, `iterm`: one FAIL line of
    the check `profile` names it, and the run exits 1."""
    text = f.profile.read_text(encoding="utf-8")
    f.profile.write_text(
        text.replace('components = ["julia"', 'components = ["iterm", "julia"', 1), encoding="utf-8"
    )
    with f.patched() as args:
        code = cmd_doctor(args)
    fails = [line for line in f.out.getvalue().splitlines() if line.split()[:2] == ["FAIL", "profile"]]
    check(
        '"iterm"' in f.profile.read_text(encoding="utf-8")
        and code == 1
        and len(fails) == 1
        and "'iterm'" in fails[0],
        f"a profile whose [setup] names iterm: exit {code}, one FAIL line of profile names it -> {fails}",
    )


def process_cases(check: _Check, root: pathlib.Path) -> None:
    """`harness doctor` in a process of its own on the contract sweep's fixture, with the stubs of
    this system on the PATH and the real dry run of `harness install`: it exits 0 or 1, prints no
    traceback and changes no file below the fixture."""
    if system() not in ("Linux", "Darwin"):
        return
    home = root / "home"
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in sweep.UNSET and k != SANDBOX and not k.startswith("GIT_")
    }
    env.update(
        sweep.GIT,
        HOME=str(home),
        RESEARCH_ROOT=str(home / "Research"),
        RESEARCH_HARNESS_JULIA=str(root / "julia-env"),
    )
    sweep.make_fixture(home, env)
    bin_dir = root / "bin"
    bin_dir.mkdir()
    stubs(bin_dir, system())
    env["PATH"] = str(bin_dir)
    digest = cast("Callable[[pathlib.Path], object]", sweep.digest)
    before = digest(root)
    p = subprocess.run(
        [*HARNESS, "doctor"], capture_output=True, text=True, env=env, cwd=root, timeout=300, check=False
    )
    changed = digest(root) != before
    install_line = next(
        (line for line in p.stdout.splitlines() if line.startswith(("PASS  install ", "FAIL  install "))),
        None,
    )
    check(
        p.returncode in (0, 1)
        and "Traceback" not in p.stdout + p.stderr
        and not changed
        and install_line is not None
        and "change(s) to make" in install_line,
        f"harness doctor on the sweep's fixture: exit {p.returncode}, a file changed {changed}, "
        f"the install line {install_line!r}"
        + (f": {p.stderr.strip()[-300:]!r}" if p.returncode not in (0, 1) else ""),
    )


# The groups of cases, each a function of `check` and a scratch directory; `harness test` runs each
# group as the part `doctor:<group>`.
GROUPS: dict[str, Callable[[_Check, pathlib.Path], object]] = {
    "minimum": page_cases,
    "linux": lambda check, root: status_cases(check, root / "Linux", "Linux"),
    "darwin": lambda check, root: status_cases(check, root / "Darwin", "Darwin"),
    "exit": lambda check, root: exit_cases(check, root / "exit"),
    "process": lambda check, root: process_cases(check, root / "process"),
}


def selftest(groups: Sequence[str]) -> tuple[int, int]:
    """The cases of the groups `groups` of GROUPS: the minimums against dependencies.md and the
    sections of FIX against the setup pages, each status of each check on a fixture of Linux and
    of macOS, the exit status, and a run in a process of its own: (number of cases, number
    wrong)."""
    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  doctor: {label}")

    with tempfile.TemporaryDirectory(prefix="harness-doctor-") as tmp:
        for name in groups:
            GROUPS[name](check, pathlib.Path(tmp))
    return total, wrong
