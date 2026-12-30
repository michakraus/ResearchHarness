"""The cases of `harness.units`: systemd units against launchd plists, template mutants,
PATH safety checks, and defaults of `cuda_memory_limit` and `autocommit_branch`."""

import contextlib
import dataclasses
import io
import os
import pathlib
import plistlib
import runpy
import shlex
import tempfile
import types
from collections.abc import Callable
from typing import Protocol, cast
from unittest import mock

from harness import REPO, HarnessError, jobsandbox, profile, units
from harness.units import (
    CUDA_LIMIT,
    JOBS,
    OFFLINE,
    UNITS,
    check_jobs,
    one,
    parse_unit,
    path_problems,
    render,
)

expand = cast("Callable[[str, str], str]", vars(units)["expand"])


class Check(Protocol):
    def __call__(self, ok: object, label: str) -> None: ...


def render_default(template: str, text: str) -> str | None:
    """`harness render` of `template` with a profile file of `text`: the rendered text, or None
    for an exit 2."""
    with tempfile.TemporaryDirectory(prefix="harness-units-") as tmp:
        path = pathlib.Path(tmp) / "profile.toml"
        path.write_text(text)
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                profile.cmd_render(types.SimpleNamespace(template=str(REPO / template), profile=str(path)))
        except HarnessError:
            return None
        return out.getvalue()


def _mutant(*edits: tuple[str, str, str]) -> Callable[[str, profile.Profile], str]:
    def read(path: str, data: profile.Profile) -> str:
        text = render(path, data)
        for target, old, new in edits:
            if path == target:
                if old not in text:
                    raise AssertionError(f"{old!r} is not in {path}")
                text = text.replace(old, new, 1)
        return text

    return read


def _mutant_cases(check: Check, dummy: profile.Profile) -> None:
    home, branch = dummy.home, dummy.autocommit_branch
    kaimon_path = f"{home}/.juliaup/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
    shims = expand(jobsandbox.SHIMS, home)
    autocommit_timer, update_timer = "systemd/claude-autocommit.timer", "systemd/julia-update.timer"
    update_service = "systemd/julia-update.service"
    offline = "<key>JULIA_PKG_OFFLINE</key>\n        <string>true</string>"
    offline_false = offline.replace("<string>true</string>", "<string>false</string>")
    git_prompt = "<key>GIT_TERMINAL_PROMPT</key>"
    limit = dummy.cuda_memory_limit
    cuda_limit = f"Environment={CUDA_LIMIT}={limit}\n"
    mutants: list[tuple[str, list[tuple[str, str, str]]]] = [
        ("kaimon.service without Restart=always", [("systemd/kaimon.service", "Restart=always\n", "")]),
        (
            "the home's Research directory on a unit's PATH",
            [
                (
                    "systemd/claude-autocommit.service",
                    "Environment=PATH=",
                    f"Environment=PATH={home}/Research:",
                )
            ],
        ),
        (
            "the home's Research directory on a plist's PATH",
            [
                (
                    "launchagents/kaimon.plist",
                    f":{home}/.juliaup/bin:",
                    f":{home}/Research:{home}/.juliaup/bin:",
                )
            ],
        ),
        (
            "another directory in place of the shim directory on kaimon.plist's PATH",
            [("launchagents/kaimon.plist", f"<string>{shims}:", f"<string>{home}/.config/research-harness:")],
        ),
        (
            "the shim directory on the PATH of claude-autocommit.plist, which no sandbox-exec starts",
            [
                (
                    "launchagents/claude-autocommit.plist",
                    "<string>/opt/homebrew/bin:",
                    f"<string>{shims}:/opt/homebrew/bin:",
                )
            ],
        ),
        # ~/.config is a write deny of the settings, which holds the shim directory out of a
        # session's writes; without that deny and with an allow above it, a session can write it.
        (
            "a shim directory that a session can write",
            [
                (
                    "settings/settings.proposal.json",
                    '"~/.cache/pocl",',
                    '"~/.cache/pocl", "~/.config/research-harness",',
                ),
                ("settings/settings.proposal.json", '"~/.config",\n', '"~/.config/x",\n'),
            ],
        ),
        # The empty element is the working directory, which is ~/Research for kaimon.service.
        (
            "an empty element on the PATH of kaimon.service and its plist",
            [
                ("systemd/kaimon.service", kaimon_path + "\n", kaimon_path + ":\n"),
                ("launchagents/kaimon.plist", kaimon_path + "<", kaimon_path + ":<"),
            ],
        ),
        (
            "a relative directory on the PATH of kaimon.service and its plist",
            [
                ("systemd/kaimon.service", kaimon_path + "\n", kaimon_path + ":bin\n"),
                ("launchagents/kaimon.plist", kaimon_path + "<", kaimon_path + ":bin<"),
            ],
        ),
        (
            "another hour in julia-update.timer",
            [(update_timer, "OnCalendar=*-*-* 04:30", "OnCalendar=*-*-* 05:30")],
        ),
        (
            "another interval in claude-autocommit.timer",
            [(autocommit_timer, "OnUnitActiveSec=15min", "OnUnitActiveSec=10min")],
        ),
        ("another argument in kaimon.service", [("systemd/kaimon.service", "--port 2828", "--port 2829")]),
        (
            "another argument after the sandbox-exec profile in kaimon.plist",
            [("launchagents/kaimon.plist", "<string>2828</string>", "<string>2829</string>")],
        ),
        (
            "kaimon.plist's program as the profile of sandbox-exec",
            [("launchagents/kaimon.plist", "<string>-f</string>\n", "")],
        ),
        ("no OnActiveSec in claude-autocommit.timer", [(autocommit_timer, "OnActiveSec=", "#")]),
        (
            "a later OnActiveSec in claude-autocommit.timer",
            [(autocommit_timer, "OnActiveSec=0", "OnActiveSec=5min")],
        ),
        (
            "an extra OnCalendar in claude-autocommit.timer",
            [(autocommit_timer, "\nPersistent=true", "\nOnCalendar=hourly\nPersistent=true")],
        ),
        (
            "an OnBootSec in julia-update.timer",
            [(update_timer, "\nPersistent=true", "\nOnBootSec=5min\nPersistent=true")],
        ),
        (
            "a second OnCalendar in julia-update.timer",
            [(update_timer, "\nPersistent=true", "\nOnCalendar=*-*-* 12:00:00\nPersistent=true")],
        ),
        (
            "a second ExecStart in julia-update.service",
            [(update_service, "Nice=5", f"ExecStart={home}/.local/bin/other\nNice=5")],
        ),
        (
            "an ExecStartPre in julia-update.service",
            [(update_service, "Nice=5", "ExecStartPre=/usr/bin/true\nNice=5")],
        ),
        (
            "an EnvironmentFile in julia-update.service",
            [(update_service, "Nice=5", f"EnvironmentFile={home}/Research/env\nNice=5")],
        ),
        (
            "a continued ExecStart line in julia-update.service",
            [(update_service, "julia-update.jl\n", "julia-update.jl \\\n  --extra\n")],
        ),
        (
            "an [Install] section in claude-autocommit.service",
            [
                (
                    "systemd/claude-autocommit.service",
                    f"Environment=CLAUDE_AUTOCOMMIT_BRANCH={branch}\n",
                    f"Environment=CLAUDE_AUTOCOMMIT_BRANCH={branch}\n[Install]\nWantedBy=default.target\n",
                )
            ],
        ),
        (
            "julia-update.timer wanted by no timers.target",
            [(update_timer, "WantedBy=timers.target", "WantedBy=default.target")],
        ),
        (
            "a section the check does not read in kaimon.service",
            [("systemd/kaimon.service", "[Install]", "[Socket]\nListenStream=2828\n[Install]")],
        ),
        (
            "another working directory in kaimon.service",
            [("systemd/kaimon.service", f"WorkingDirectory={home}/Research", f"WorkingDirectory={home}")],
        ),
        (
            "kaimon.service without jobbox, while its plist keeps sandbox-exec",
            [("systemd/kaimon.service", f"ExecStart={home}/.local/bin/jobbox kaimon ", "ExecStart=")],
        ),
        (
            "kaimon.service started under the jobbox of julia-update",
            [
                (
                    "systemd/kaimon.service",
                    f"{home}/.local/bin/jobbox kaimon ",
                    f"{home}/.local/bin/jobbox julia-update ",
                )
            ],
        ),
        (
            "an ExecStopPost of julia-update.service that runs the Julia script outside bwrap",
            [
                (
                    update_service,
                    f"ExecStopPost={home}/.local/bin/julia-update-server\n",
                    f"ExecStopPost={home}/.juliaup/bin/julia --startup-file=no "
                    f"{home}/.local/bin/julia-update.jl --server\n",
                )
            ],
        ),
        (
            "an ExecStopPost of julia-update.service under jobbox",
            [(update_service, "ExecStopPost=", f"ExecStopPost={home}/.local/bin/jobbox julia-update ")],
        ),
        (
            "an ExecStopPost of julia-update.service with an argument",
            [(update_service, "julia-update-server\n", "julia-update-server --x\n")],
        ),
        (
            "julia-update.service without ExecStopPost",
            [(update_service, f"ExecStopPost={home}/.local/bin/julia-update-server\n", "")],
        ),
        (
            "an ExecStopPost in kaimon.service",
            [
                (
                    "systemd/kaimon.service",
                    "Restart=always\n",
                    f"Restart=always\nExecStopPost={home}/.local/bin/x\n",
                )
            ],
        ),
        (
            "kaimon.plist without sandbox-exec, while its unit keeps jobbox",
            [("launchagents/kaimon.plist", "<string>/usr/bin/sandbox-exec</string>\n", "")],
        ),
        ("JULIA_PKG_OFFLINE false in kaimon.plist", [("launchagents/kaimon.plist", offline, offline_false)]),
        (
            "JULIA_PKG_OFFLINE true in kaimon.plist without sandbox-exec, and its unit without jobbox",
            [
                ("launchagents/kaimon.plist", "<string>/usr/bin/sandbox-exec</string>\n", ""),
                ("launchagents/kaimon.plist", "<string>-f</string>\n", ""),
                (
                    "launchagents/kaimon.plist",
                    f"<string>{home}/.config/research-harness/sandbox/kaimon.sb</string>\n",
                    "",
                ),
                ("launchagents/kaimon.plist", f"<string>{shims}:", "<string>"),
                ("systemd/kaimon.service", f"ExecStart={home}/.local/bin/jobbox kaimon ", "ExecStart="),
            ],
        ),
        (
            "JULIA_PKG_OFFLINE true in claude-autocommit.plist, which no sandbox-exec starts",
            [("launchagents/claude-autocommit.plist", git_prompt, f"{offline}\n        {git_prompt}")],
        ),
        (
            "JULIA_PKG_OFFLINE true in kaimon.service too",
            [
                (
                    "systemd/kaimon.service",
                    "Environment=KAIMON_QDRANT_MANAGED=off\n",
                    "Environment=KAIMON_QDRANT_MANAGED=off\nEnvironment=JULIA_PKG_OFFLINE=true\n",
                )
            ],
        ),
        (
            "a CUDA memory limit in kaimon.service that is not the profile's",
            [("systemd/kaimon.service", cuda_limit, f"Environment={CUDA_LIMIT}=80GiB\n")],
        ),
        (
            "the CUDA memory limit in claude-autocommit.service",
            [("systemd/claude-autocommit.service", "Environment=PATH=", f"{cuda_limit}Environment=PATH=")],
        ),
        (
            "the CUDA memory limit in kaimon.plist too",
            [
                (
                    "launchagents/kaimon.plist",
                    offline,
                    f"<key>{CUDA_LIMIT}</key>\n<string>{limit}</string>\n{offline}",
                )
            ],
        ),
    ]
    for label, edits in mutants:
        try:
            problems = check_jobs(dummy, _mutant(*edits))
        except AssertionError as e:  # the template no longer holds the text the mutant changes
            check(ok=False, label=f"the mutant {label} applies -> {e}")
            continue
        hit = [p for ps in problems.values() for p in ps]
        check(bool(hit), f"the mutant {label} is caught -> {hit}")


def _path_cases(check: Check) -> None:
    # A directory that settings deny, inside an allowed one, passes; one only allowed fails.
    fs: dict[str, list[str]] = {"allowWrite": ["~/R"], "denyWrite": ["~/R/bin", "~/R/**/.git/hooks"]}
    for path, bad in [
        ("/h/R/bin", []),
        ("/h/R/x/.git/hooks", []),
        ("/h/R/x", ["/h/R/x"]),
        ("/h/.juliaup/bin", []),
        ("/usr/sbin:/h/R", ["/h/R"]),
        ("/opt/homebrew/bin", []),
        ("/usr/bin:", [""]),
        (":/usr/bin", [""]),
        ("/usr/bin::/bin", [""]),
        ("/usr/bin:bin", ["bin"]),
        ("/usr/bin:./bin", ["./bin"]),
        ("/h/R/bin/../x", ["/h/R/bin/../x"]),
    ]:
        got = path_problems(path, fs, "/h")
        check(got == bad, f"PATH {path} -> session-writable {got}")

    # A directory below $TMPDIR, /var/folders or /private/var/folders is a session's to write, whatever
    # the settings grant or deny; a sibling of one is not below it.
    fs = {"allowWrite": [], "denyWrite": ["/s/**", "/var/**", "/private/**"]}
    for tmpdir in ["/s/tmp/", None]:
        env = {k: v for k, v in os.environ.items() if k != "TMPDIR"} | ({"TMPDIR": tmpdir} if tmpdir else {})
        for path, bad in [
            ("/s/tmp", ["/s/tmp"]),
            ("/s/tmp/bin", ["/s/tmp/bin"]),
            ("/s/tmp2/bin", []),
            ("/s/bin", []),
            ("/var/folders/ab/T/bin", ["/var/folders/ab/T/bin"]),
            ("/var/folders", ["/var/folders"]),
            ("/private/var/folders/ab/T", ["/private/var/folders/ab/T"]),
            ("/var/folders2/bin", []),
            ("/usr/bin:/var/folders/x:/bin", ["/var/folders/x"]),
        ]:
            want = bad if tmpdir or not path.startswith("/s/tmp") else []
            with mock.patch.dict(os.environ, env, clear=True):
                got = path_problems(path, fs, "/h")
            check(got == want, f"PATH {path} with TMPDIR={tmpdir} -> session-writable {got}")
    # A $TMPDIR that is a symlink, as /tmp is on macOS: an element below its real path fails too.
    with tempfile.TemporaryDirectory(prefix="harness-units-") as tmp:
        real, link = pathlib.Path(tmp, "real"), pathlib.Path(tmp, "link")
        real.mkdir()
        link.symlink_to(real)
        element = f"{real.resolve()}/bin"
        with mock.patch.dict(os.environ, {"TMPDIR": str(link)}):
            got = path_problems(element, {"allowWrite": [], "denyWrite": []}, "/h")
        check(
            got == [element],
            f"PATH {element} below the real path of a symlinked TMPDIR -> session-writable {got}",
        )


def _default_cases(check: Check, dummy: profile.Profile) -> None:
    # The CUDA memory limit of kaimon.service: the profile's `cuda_memory_limit`, else 0, no limit. A
    # unit rendered with a limit describes the job of its plist too.
    limited = dataclasses.replace(dummy, cuda_memory_limit="64GiB")
    problems = check_jobs(limited)["systemd/kaimon.service"]
    check(not problems, f"kaimon.service with a limit describes the job of its plist -> {problems}")
    for text, want in [("", "0"), ('cuda_memory_limit = "64GiB"\n', "64GiB")]:
        got = render_default("systemd/kaimon.service", profile.profile_text(home='"/h"') + text)
        lines = [line for line in (got or "").splitlines() if line.startswith(f"Environment={CUDA_LIMIT}=")]
        check(
            lines == [f"Environment={CUDA_LIMIT}={want}"],
            f"kaimon.service with {text.strip() or 'no cuda_memory_limit'} -> {lines}",
        )

    # autocommit_branch: the profile's value, else `memory/<short host name>` on a host that is
    # not `template_host`, else `main`; a missing `home` is the running user's, and a relative one
    # exits 2.
    base = profile.profile_text(home='"/h"', launchd_prefix='"org.x"')
    for template in ("systemd/claude-autocommit.service", "launchagents/claude-autocommit.plist"):
        for text, branch in [
            (base, "main"),
            (base + 'autocommit_branch = "memory/host"\n', "memory/host"),
            (base + 'template_host = "alpha"\n', "memory/beta"),
            (base + 'template_host = "beta"\n', "main"),
        ]:
            with mock.patch("socket.gethostname", return_value="beta.example.org"):
                got = render_default(template, text)
            want = (
                f"CLAUDE_AUTOCOMMIT_BRANCH={branch}\n"
                if template.endswith(".service")
                else f"<string>{branch}</string>"
            )
            check(got is not None and want in got, f"{template} renders branch {branch!r}")
        with mock.patch.dict(os.environ, HOME="/running/user"):
            got = render_default(template, profile.profile_text(launchd_prefix='"org.x"'))
        check(
            got is not None and "/running/user/" in got and "{home}" not in got,
            f"{template} with no home renders the running user's home",
        )
        check(
            render_default(template, profile.profile_text(home='"h"', launchd_prefix='"org.x"')) is None,
            f"{template} with a relative home exits 2",
        )


def selftest() -> tuple[int, int]:
    """The units against the plists, the mutants of the cases, and the values and defaults of
    `cuda_memory_limit` and `autocommit_branch`: (number of cases, number wrong)."""
    wrong = n = 0

    def check(ok: object, label: str) -> None:
        nonlocal wrong, n
        n += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  units: {label}")

    expected = sorted(p for job in JOBS for p in job[:2] if p)
    found = sorted(f"systemd/{p.name}" for p in UNITS.iterdir()) if UNITS.is_dir() else []
    check(found == expected, f"systemd/ holds the five units -> {found}")
    if found != expected:
        return n, wrong
    # The dummy home, not this process's HOME: a HOME below $TMPDIR, which a session can write,
    # would put each unit's PATH below a session directory.
    dummy = profile.load(profile.DUMMY, home=profile.DUMMY_HOME)
    for service, problems in check_jobs(dummy).items():
        check(not problems, f"{service} describes the job of its plist -> {problems}")
    kaimon_env = cast(
        "dict[str, str]",
        plistlib.loads(render("launchagents/kaimon.plist", dummy).encode())["EnvironmentVariables"],
    )
    check(
        kaimon_env.get(OFFLINE[0]) == OFFLINE[1],
        f"kaimon.plist starts Pkg offline -> {OFFLINE[0]}={kaimon_env.get(OFFLINE[0])}",
    )

    # The plist and the unit of claude-autocommit start the interpreter that bin/harness names by
    # default for the dummy's home, with the installed copy as its argument.
    boot = runpy.run_path(str(REPO / "bin" / "harness"), run_name="harness_boot")
    environment_path = cast("Callable[[], str]", boot["environment_path"])
    interpreter = cast("Callable[[str], str]", boot["interpreter"])
    clean = {k: v for k, v in os.environ.items() if k != "RESEARCH_HARNESS_PYTHON"}
    with mock.patch.dict(os.environ, clean | {"HOME": dummy.home}, clear=True):
        want = [interpreter(environment_path()), f"{dummy.home}/.local/bin/claude-autocommit"]
    plist_args = cast(
        "list[str]",
        plistlib.loads(render("launchagents/claude-autocommit.plist", dummy).encode())["ProgramArguments"],
    )
    exec_start = cast(
        "str", one(parse_unit(render("systemd/claude-autocommit.service", dummy)), "Service", "ExecStart")
    )
    check(
        plist_args == want and shlex.split(exec_start) == want,
        f"claude-autocommit runs on the interpreter of the Python environment "
        f"-> {plist_args}, {exec_start!r}",
    )
    # The plist and the unit of worktree-sweep start that interpreter on the installed worktree hook,
    # which no session can write, never `harness`, and outside every job sandbox; `-E` ignores the
    # PYTHON* variables of the launchd or systemd user environment.
    hook = [want[0], "-E", f"{dummy.home}/.claude/hooks/worktree.py", "sweep", "--apply"]
    plist_args = cast(
        "list[str]",
        plistlib.loads(render("launchagents/worktree-sweep.plist", dummy).encode())["ProgramArguments"],
    )
    exec_start = cast(
        "str", one(parse_unit(render("systemd/worktree-sweep.service", dummy)), "Service", "ExecStart")
    )
    boxed: set[str] = set(jobsandbox.JOBS)
    check(
        plist_args == hook and shlex.split(exec_start) == hook and "worktree-sweep" not in boxed,
        f"worktree-sweep runs the installed hook's sweep on the interpreter of the Python environment, "
        f"with no job sandbox -> {plist_args}, {exec_start!r}",
    )
    _mutant_cases(check, dummy)
    _path_cases(check)
    _default_cases(check, dummy)
    return n, wrong
