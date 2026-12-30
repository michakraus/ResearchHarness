"""The `systemd --user` units of `systemd/` against the launch agents of `launchagents/`.

Each job has a plist for launchd on macOS and a unit for `systemd --user` on Linux, both
templates of the profile. JOBS pairs them. `harness test` renders each with
`examples/profile.toml` and checks that the two describe one job:

- the units hold only the sections and keys of SERVICE_KEYS and TIMER_KEYS, each key but
  `Environment` once, and no continued line: anything else could change the job unseen;
- `ExecStart`, split as a shell splits it, equals `ProgramArguments`, after the two elements
  `{home}/.local/bin/jobbox <job>` of the unit and the three elements
  `/usr/bin/sandbox-exec -f <profile>` of the plist: the unit starts its program under `jobbox`
  and its own job exactly where the plist starts it under `sandbox-exec`. The unit of a job of
  SERVER_PHASES has the `ExecStopPost` `{home}/.local/bin/<program>` of its program there, alone
  and outside `jobbox`, and no other unit has an `ExecStopPost`; and `WorkingDirectory` equals the
  plist's;
- the `Environment=` entries equal `EnvironmentVariables`, so the `PATH` is the same, after the
  shim directory `jobsandbox.SHIMS` where a plist that starts with `/usr/bin/sandbox-exec -f`
  puts it first on its `PATH`: macOS only, and checked as a `PATH` element is below; and after
  the pair OFFLINE, `JULIA_PKG_OFFLINE=true`, in such a plist alone: its Seatbelt profile can
  close the network, and the Linux unit keeps it. Any other value of the variable, and the
  variable in another plist, is a difference. `kaimon.service` alone sets the variable
  CUDA_LIMIT, `JULIA_CUDA_HARD_MEMORY_LIMIT`, to the profile's `cuda_memory_limit`: any other value,
  and the variable in another unit or in a plist, is a difference;
- the timer's triggers are exactly those the plist implies: `OnCalendar` for
  `StartCalendarInterval`, `OnUnitActiveSec` for `StartInterval`, and `OnActiveSec=0` for
  `RunAtLoad`; a job with no schedule has no timer, and starts at login
  (`WantedBy=default.target`) where the plist has `RunAtLoad`; a timer is wanted by
  `timers.target` and its service has no `[Install]`;
- the service has `Restart=always` where the plist has `KeepAlive`;
- every element of the `PATH` is an absolute, normalised directory that the settings keep out
  of session writes (no `allowWrite` entry covers it, or a `denyWrite` entry names it), or a
  system directory of SYSTEM_DIRS, and is not at or below $TMPDIR or a directory of
  SESSION_DIRS, which the live sandbox lets a session write. A job runs outside the sandbox, so a
  directory that a session can write, the working directory of an empty element included, would
  let a session put a program on its `PATH`. A session's working directory, which the sandbox
  lets it write too, has no fixed value, and the check does not place it.

The module has no subcommand; its cases run in `harness test`.
"""

import fnmatch
import os
import pathlib
import plistlib
import posixpath
import shlex
from collections.abc import Callable
from typing import Any, cast

from . import REPO, jobsandbox, jsonio, profile

UNITS = REPO / "systemd"
SETTINGS = REPO / "settings" / "settings.proposal.json"
# (service, timer or None, plist), relative to the repository.
JOBS = [
    ("systemd/kaimon.service", None, "launchagents/kaimon.plist"),
    ("systemd/julia-update.service", "systemd/julia-update.timer", "launchagents/julia-update.plist"),
    (
        "systemd/claude-autocommit.service",
        "systemd/claude-autocommit.timer",
        "launchagents/claude-autocommit.plist",
    ),
    ("systemd/worktree-sweep.service", "systemd/worktree-sweep.timer", "launchagents/worktree-sweep.plist"),
]
# The start of a plist's ProgramArguments that runs its program under a Seatbelt profile, the
# third element: macOS only, so ExecStart is compared with what follows the profile.
SEATBELT = ["/usr/bin/sandbox-exec", "-f"]
# The one pair of EnvironmentVariables that a plist under SEATBELT sets and its unit does not:
# Kaimon's Seatbelt profile allows no package server, so Pkg starts offline there, and the Linux
# unit keeps the network.
OFFLINE = ("JULIA_PKG_OFFLINE", "true")
# The one variable of Environment that Kaimon's unit sets, to the profile's `cuda_memory_limit`, and
# its plist does not: macOS has no CUDA.
CUDA_LIMIT = "JULIA_CUDA_HARD_MEMORY_LIMIT"
# The program in ~/.local/bin that the unit of a job runs as its `ExecStopPost`, outside `jobbox`:
# the server phase of julia-update on Linux, which its plist has no part for.
SERVER_PHASES = {"julia-update": "julia-update-server"}
# The directories that no session can write and that a job's PATH may hold beyond the denied ones.
SYSTEM_DIRS = ("/usr/bin", "/bin", "/usr/sbin", "/sbin", "/usr/local/bin", "/opt/homebrew/bin")
# The directories below which macOS puts a session's $TMPDIR, which the live sandbox lets the session
# write, and the settings template does not name.
SESSION_DIRS = ("/var/folders", "/private/var/folders")
# The suffixes of a systemd time span that a timer here uses, in seconds.
SPAN = {"": 1, "s": 1, "sec": 1, "min": 60, "m": 60, "h": 3600}
# The sections and keys that the check reads, {section: keys}, of a service and of a timer. Any
# other section or key is a problem: the check cannot say what it does to the job.
SERVICE_KEYS = {
    "Unit": {"Description"},
    "Service": {
        "Type",
        "ExecStart",
        "ExecStopPost",
        "WorkingDirectory",
        "Restart",
        "RestartSec",
        "Environment",
        "Nice",
        "IOSchedulingClass",
    },
    "Install": {"WantedBy"},
}
TIMER_KEYS = {
    "Unit": {"Description"},
    "Timer": {"OnCalendar", "OnUnitActiveSec", "OnActiveSec", "Persistent"},
    "Install": {"WantedBy"},
}
# The keys of a timer that start the job, and the keys that may appear only once.
TRIGGERS = {"OnCalendar", "OnUnitActiveSec", "OnActiveSec"}
ONCE = set().union(*SERVICE_KEYS.values(), *TIMER_KEYS.values()) - {"Environment"}


def parse_unit(text: str) -> dict[str, list[tuple[str, str]]]:
    """{section: [(key, value), …]} of a unit file; `#` and `;` lines are comments. A line
    continued with a backslash is refused, because the check does not join lines."""
    sections: dict[str, list[tuple[str, str]]] = {}
    current: list[tuple[str, str]] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        if line.endswith("\\"):
            raise ValueError(f"a continued line: {line!r}")
        if line.startswith("[") and line.endswith("]"):
            current = sections.setdefault(line[1:-1], [])
        elif current is None or "=" not in line:
            raise ValueError(f"not a unit line: {line!r}")
        else:
            key, _, val = line.partition("=")
            current.append((key.strip(), val.strip()))
    return sections


def entries(unit: dict[str, list[tuple[str, str]]], section: str, key: str) -> list[str]:
    """Every value of `key` in `section`, in order."""
    return [v for k, v in unit.get(section, []) if k == key]


def one(unit: dict[str, list[tuple[str, str]]], section: str, key: str) -> str | None:
    """The single value of `key` in `section`, else None."""
    found = entries(unit, section, key)
    if len(found) > 1:
        raise ValueError(f"[{section}] has {key}= {len(found)} times")
    return found[0] if found else None


def environment(unit):
    """{name: value} of the `Environment=` entries of [Service], each one assignment."""
    env = {}
    for v in entries(unit, "Service", "Environment"):
        name, sep, val = v.strip('"').partition("=")
        if not sep:
            raise ValueError(f"Environment={v}: not NAME=value")
        env[name] = val
    return env


def seconds(span):
    """The seconds of a time span such as `900`, `900s` or `15min`."""
    number = span.rstrip("abcdefghijklmnopqrstuvwxyz")
    return int(number) * SPAN[span[len(number) :]]


def calendar(interval):
    """The `OnCalendar` expression of a daily `StartCalendarInterval` {Hour, Minute}."""
    if set(interval) != {"Hour", "Minute"}:
        raise ValueError(f"StartCalendarInterval {interval}: only a daily Hour and Minute is mapped")
    return f"*-*-* {interval['Hour']:02d}:{interval['Minute']:02d}:00"


def expand(entry, home):
    """A settings path with `~` as the home."""
    return home + entry[1:] if entry == "~" or entry.startswith("~/") else entry


def covers(entry, directory):
    """Whether the settings path `entry`, a glob, names `directory` or a directory above it."""
    path = pathlib.PurePosixPath(directory)
    return any(fnmatch.fnmatchcase(str(p), entry) for p in [path, *path.parents])


def session_dirs():
    """The directories that the live sandbox lets a session write beyond the template's
    `allowWrite`, whatever it denies: $TMPDIR when it is an absolute path, as written and with its
    symlinks resolved (on macOS /tmp is /private/tmp), and SESSION_DIRS."""
    tmpdir = os.environ.get("TMPDIR", "")
    if not tmpdir.startswith("/"):
        return list(SESSION_DIRS)
    return list(dict.fromkeys([posixpath.normpath(tmpdir), os.path.realpath(tmpdir), *SESSION_DIRS]))


def path_problems(path: str, filesystem: dict[str, list[str]], home: str) -> list[str]:
    """The elements of `path` that a session can write, or that this check cannot place: one that
    is not an absolute, normalised path (an empty element is the working directory), a directory
    at or below one of `session_dirs`, and a directory that is not a system directory, is covered
    by an `allowWrite` entry and is named by no `denyWrite` entry."""
    allow = [expand(e, home) for e in filesystem["allowWrite"]]
    deny = [expand(e, home) for e in filesystem["denyWrite"]]
    session = session_dirs()
    return [
        d
        for d in path.split(":")
        if not d.startswith("/")
        or posixpath.normpath(d) != d
        or any(pathlib.PurePosixPath(d).is_relative_to(s) for s in session)
        or (d not in SYSTEM_DIRS and any(covers(e, d) for e in allow) and not any(covers(e, d) for e in deny))
    ]


def key_problems(unit, name, keys):
    """The sections and keys of `unit` outside `keys`, {section: allowed keys}, and the keys of
    ONCE that it repeats."""
    problems = []
    for section, pairs in unit.items():
        if section not in keys:
            problems.append(f"{name} has the section [{section}], which this check does not read")
            continue
        names = [k for k, _ in pairs]
        problems += [
            f"{name} has {k}= in [{section}], which this check does not read"
            for k in dict.fromkeys(names)
            if k not in keys[section]
        ]
        problems += [
            f"{name} has {k}= {names.count(k)} times in [{section}]"
            for k in dict.fromkeys(names)
            if k in ONCE and names.count(k) > 1
        ]
    return problems


def triggers(plist):
    """{the `[Timer]` key: its value} that the plist's schedule and RunAtLoad imply."""
    out = {}
    if "StartCalendarInterval" in plist:
        out["OnCalendar"] = calendar(plist["StartCalendarInterval"])
    if "StartInterval" in plist:
        out["OnUnitActiveSec"] = plist["StartInterval"]
    if out and plist.get("RunAtLoad", False):
        out["OnActiveSec"] = 0
    return out


def without_shims(
    program: list[str], variables: dict[str, str], filesystem: dict[str, list[str]], home: str
) -> tuple[dict[str, str], list[str]]:
    """A plist's EnvironmentVariables `variables` without the shim directory jobsandbox.SHIMS at
    the front of its PATH, and the problems of that directory as a PATH element, where the plist's
    `program` starts with SEATBELT and its PATH with that directory; else `variables` and []."""
    shims = home + jobsandbox.SHIMS.removeprefix("~")
    path = variables.get("PATH", "")
    if program[:2] != SEATBELT or not path.startswith(shims + ":"):
        return variables, []
    return {**variables, "PATH": path.removeprefix(shims + ":")}, [
        f"the plist's PATH holds {d!r}, which a session can write or this check cannot place"
        for d in path_problems(shims, filesystem, home)
    ]


def without_offline(program: list[str], variables: dict[str, str]) -> dict[str, str]:
    """A plist's EnvironmentVariables `variables` without the pair OFFLINE, where the plist's
    `program` starts with SEATBELT and the variable has that value; else `variables`."""
    name, value = OFFLINE
    if program[:2] != SEATBELT or variables.get(name) != value:
        return variables
    return {k: v for k, v in variables.items() if k != name}


def without_cuda_limit(job: str, variables: dict[str, str], limit: str) -> dict[str, str]:
    """The Environment `variables` of a unit without the variable CUDA_LIMIT, where `job` is
    Kaimon's and the variable is `limit`, the profile's `cuda_memory_limit`; else `variables`."""
    if job != "kaimon" or variables.get(CUDA_LIMIT) != limit:
        return variables
    return {k: v for k, v in variables.items() if k != CUDA_LIMIT}


def program_problems(start: str, post: str | None, program: list[str], job: str, home: str) -> list[str]:
    """What differs between the `ExecStart` line `start` and the `ExecStopPost` line `post` of the
    unit of `job` and the `ProgramArguments` `program` of its plist: the unit starts its program
    under `{home}/.local/bin/jobbox <job>` exactly where the plist starts it under SEATBELT, the
    two programs are equal, and `post` is `{home}/.local/bin/<program>` alone for a job of
    SERVER_PHASES and missing for any other job."""
    problems: list[str] = []
    args = shlex.split(start)
    confined = program[:2] == SEATBELT
    jobbox = [f"{home}/.local/bin/jobbox", job]
    if confined != (args[:2] == jobbox):
        problems.append(
            f"ExecStart {args} {'does not start' if confined else 'starts'} with {jobbox}, and "
            f"ProgramArguments {'starts' if confined else 'does not start'} with {SEATBELT}"
        )
    started = args[2:] if args[:2] == jobbox else args
    if started != (program[3:] if confined else program):
        problems.append(f"ExecStart {args} is not ProgramArguments {program}")
    server = SERVER_PHASES.get(job)
    expected = None if server is None else [f"{home}/.local/bin/{server}"]
    if (None if post is None else shlex.split(post)) != expected:
        problems.append(f"ExecStopPost {post} is not {expected}, the server phase of the job {job}")
    return problems


def job_problems(service, timer, plist, filesystem, data: profile.Profile):
    """What differs between a unit (and timer) and its plist, each rendered with the profile
    `data`, and the PATH directories that a session can write. A section, a key or a repeated key
    that the check does not read is a problem too, so that nothing it ignores can change the job.
    The job is the last part of the plist's `Label`, `<launchd_prefix>.<job>`."""
    problems = key_problems(service, "the service", SERVICE_KEYS)
    if timer is not None:
        problems += key_problems(timer, "the timer", TIMER_KEYS)
    if problems:
        return problems
    program = cast("list[str]", plist["ProgramArguments"])
    unit = cast("dict[str, list[tuple[str, str]]]", service)
    job = cast("str", plist["Label"]).rsplit(".", 1)[-1]
    started = program_problems(
        one(unit, "Service", "ExecStart") or "",
        one(unit, "Service", "ExecStopPost"),
        program,
        job,
        data.home,
    )
    if one(service, "Service", "WorkingDirectory") != plist.get("WorkingDirectory"):
        problems.append(
            f"WorkingDirectory {one(service, 'Service', 'WorkingDirectory')} is not "
            f"{plist.get('WorkingDirectory')}"
        )
    env = without_cuda_limit(job, cast("dict[str, str]", environment(unit)), data.cuda_memory_limit)
    variables = cast("dict[str, dict[str, str]]", plist).get("EnvironmentVariables", {})
    penv, shim_problems = without_shims(
        program, variables, cast("dict[str, list[str]]", filesystem), data.home
    )
    penv = without_offline(program, penv)
    if env != penv:
        problems.append(f"Environment {env} is not EnvironmentVariables {penv}")
    keep = plist.get("KeepAlive", False)
    if keep != (one(service, "Service", "Restart") == "always"):
        problems.append(f"KeepAlive is {keep}, Restart= is {one(service, 'Service', 'Restart')}")
    want = triggers(plist)
    if bool(want) != (timer is not None):
        problems.append(
            f"the plist {'has' if want else 'has no'} schedule, the job "
            f"{'has' if timer is not None else 'has no'} timer"
        )
    load = plist.get("RunAtLoad", False)
    if timer is not None:
        have = {k: v for k, v in timer.get("Timer", []) if k in TRIGGERS}
        if set(have) != set(want):
            problems.append(
                f"the timer's triggers {sorted(have)} are not {sorted(want)}, which the plist implies"
            )
        for key in set(have) & set(want):
            value = have[key] if key == "OnCalendar" else seconds(have[key])
            if value != want[key]:
                problems.append(f"{key}={have[key]} is not {want[key]}, which the plist implies")
        if one(timer, "Timer", "Persistent") != "true":
            problems.append("the timer has no Persistent=true")
        if one(timer, "Install", "WantedBy") != "timers.target":
            problems.append(
                f"the timer's WantedBy= is {one(timer, 'Install', 'WantedBy')}, not timers.target"
            )
        if "Install" in service:
            problems.append(
                "the service of a timer has an [Install] section, which starts it beside the timer"
            )
    elif load != (one(service, "Install", "WantedBy") == "default.target"):
        problems.append(f"RunAtLoad is {load}, WantedBy= is {one(service, 'Install', 'WantedBy')}")
    if "PATH" not in env:
        problems.append("the unit sets no PATH")
    else:
        problems += [
            f"PATH holds {d!r}, which a session can write or this check cannot place"
            for d in path_problems(env["PATH"], filesystem, data.home)
        ]
    return started + cast("list[str]", problems) + shim_problems


def render(path: str, data: profile.Profile) -> str:
    return profile.render_file(REPO / path, data)


def check_jobs(
    data: profile.Profile, read: Callable[[str, profile.Profile], str] = render
) -> dict[str, list[str]]:
    """{service: problems} for every job of JOBS rendered with the profile `data`; `read(path,
    data)` gives the rendered text of a template."""
    proposal = "settings/settings.proposal.json"
    filesystem = cast("dict[str, Any]", jsonio.loads(read(proposal, data), where=proposal))["sandbox"][
        "filesystem"
    ]
    out = {}
    for service, timer, plist in JOBS:
        try:
            out[service] = job_problems(
                parse_unit(read(service, data)),
                timer and parse_unit(read(timer, data)),
                plistlib.loads(read(plist, data).encode()),
                filesystem,
                data,
            )
        except (ValueError, KeyError) as e:  # a line, a time span or a schedule the check cannot read
            out[service] = [f"cannot read: {e}"]
    return out
