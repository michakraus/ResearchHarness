"""`harness worktree`: ask the installed worktree hook to make, remove or sweep worktrees.

    harness worktree add <name> [--apply]
    harness worktree remove <path> [--apply]
    harness worktree sweep [--apply]

OpenCode and oh-my-pi have no `WorktreeCreate` event, so an agent there runs this subcommand in
the repository instead. It runs the hook that `harness install` puts at
`~/.claude/hooks/worktree.py`, below the home that `HOME` gives, as the hook itself reads it, and
falls back to this checkout's `hooks/worktree.py` when a non-Claude frontend layer is installed
without `~/.claude/hooks/worktree.py`. For
`add` and `remove` it sends the payload that Claude Code sends on stdin: `{"hook_event_name":
"WorktreeCreate", "cwd": …, "name": …}` for `add`, `{"hook_event_name": "WorktreeRemove",
"worktree_path": …}` for `remove`. For `sweep` it runs the hook's own `sweep`, with `--apply`
where it is given. The hook holds the whole logic of a worktree and of the sweep, and under
`agentbox` it asks the broker outside the sandbox; this subcommand runs no git.

The dry run of `add` and `remove` prints the request in one line and exits 1. `--apply` runs the
hook with this interpreter, in the working directory and in a session of its own, for at most
TIMEOUT seconds; it prints the hook's stdout, which is the worktree's path for `add`, passes the
hook's stderr on, and exits 0. `sweep` runs the hook in the same way also without `--apply`: the
hook's dry run lists the worktrees and exits 1, and so does `sweep`. A missing hook, a hook that
exits other than 0 (other than 1 for the dry run of `sweep`) or runs longer than TIMEOUT seconds,
a NAME or a PATH that is empty or holds a line break, and a working directory that no longer
exists are a HarnessError, so `harness` exits 2. A SIGINT, SIGTERM or SIGHUP during the hook's run,
the stop after a timeout included, goes on to the hook's process group, within TICK seconds while
the hook runs, and `harness` then exits 128 + the signal's number, not 2.

The hook refuses a remove that it cannot finish, so run `remove --apply` and `sweep --apply` under
`agentbox` or from a terminal, not from a sandboxed call: there the hook's own git runs in the
sandbox. The nightly job `worktree-sweep` runs the hook's `sweep --apply` outside any sandbox.
"""

import argparse
import contextlib
import dataclasses
import json
import math
import os
import pathlib
import signal
import subprocess
import sys

from . import REPO, HarnessError, changing, fmt

# Seconds for the hook's run: the hook's client of the broker waits up to 420 s for an answer.
TIMEOUT = 480
# Seconds of one wait for the hook's output. A signal that lands after the interpreter's last check
# and before the wait's `poll` starts does not end the wait: its handler runs when the wait ends.
TICK = 0.25
# Seconds between the SIGTERM and the SIGKILL of the hook's process group after the timeout.
GRACE = 5
DRY = 1  # the exit status of a dry run
FAILED = 2  # the exit status of a HarnessError


def installed_non_claude(home: pathlib.Path) -> bool:
    """Whether a non-Claude frontend layer is installed below `home` (or its override directory)."""
    opencode = pathlib.Path(os.environ.get("OPENCODE_CONFIG_DIR") or home / ".config" / "opencode")
    omp = pathlib.Path(os.environ.get("PI_CODING_AGENT_DIR") or home / ".omp" / "agent")
    candidates = (
        opencode / "hooks" / "guard",
        omp / "hooks" / "guard",
        home / ".gemini" / "config" / "hooks" / "guard",
    )
    return any(path.is_dir() for path in candidates)


def hook() -> pathlib.Path:
    """The installed worktree hook below the home of `HOME`, falling back to this checkout's
    `hooks/worktree.py` when a non-Claude frontend layer is installed without `~/.claude/hooks/`."""
    home = pathlib.Path.home()
    installed = home / ".claude" / "hooks" / "worktree.py"
    if installed.is_file():
        return installed
    checkout = REPO / "hooks" / "worktree.py"
    if installed_non_claude(home) and checkout.is_file():
        return checkout
    return installed


def here() -> pathlib.Path:
    """The working directory; a HarnessError where it no longer exists."""
    try:
        return pathlib.Path.cwd()
    except FileNotFoundError:
        raise HarnessError("the working directory does not exist") from None


def one_line(what: str, value: str) -> str:
    """`value`, which must be one line that is not empty: a line break would split the dry run's
    line, and the hook refuses a worktree name that holds one."""
    if value.splitlines() != [value]:
        raise HarnessError(f"the {what} {value!r} is empty or holds a line break")
    return value


def signal_group(proc: subprocess.Popen[str], signum: int) -> None:
    """Send `signum` to the hook's process group. A group that is gone raises ProcessLookupError,
    and on macOS a group that holds only the unreaped hook raises PermissionError; neither has a
    program left to stop."""
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(proc.pid, signum)


def stop(proc: subprocess.Popen[str]) -> tuple[str, str]:
    """Stop the hook's process group, which holds the programs that it started: SIGTERM, so that
    git removes its lock files, then SIGKILL after GRACE seconds. Return the hook's stdout and
    stderr, or nothing where a program outside the group still holds the pipes."""
    for signum in (signal.SIGTERM, signal.SIGKILL):
        signal_group(proc, signum)
        with contextlib.suppress(subprocess.TimeoutExpired):
            return proc.communicate(timeout=GRACE)
    return "", ""


def wait(proc: subprocess.Popen[str], text: str) -> tuple[str, str] | None:
    """Send `text` to the hook's stdin and return its stdout and stderr once it ends, in waits of
    TICK seconds each, so that a signal's handler runs within TICK seconds; None where the hook
    still runs after TIMEOUT seconds."""
    sent: str | None = text
    for _ in range(math.ceil(TIMEOUT / TICK)):
        try:
            return proc.communicate(sent, timeout=TICK)
        except subprocess.TimeoutExpired:
            sent = None  # the first call took the input, and a later one resumes it
    return None


@dataclasses.dataclass(frozen=True)
class Ran:
    """The hook's run: its exit status, None where it did not end; its stdout and stderr; and the
    first SIGINT, SIGTERM or SIGHUP that arrived while it ran, or None."""

    status: int | None
    out: str
    err: str
    signum: int | None


def run_hook(script: pathlib.Path, payload: dict[str, str] | None, argv: tuple[str, ...] = ()) -> Ran:
    """Run the hook with the arguments `argv` and `payload` on its stdin, an empty stdin for None,
    in the working directory and in a session of its own; its output is decoded with replacement
    characters. A SIGINT, SIGTERM or SIGHUP meanwhile
    goes on to the hook's process group within TICK seconds: one that arrives before the hook's
    process starts goes on right after the start. A hook that runs longer than TIMEOUT seconds is
    stopped, and is a HarnessError where no signal arrived."""
    cwd = here()
    received: list[int] = []
    missed: list[int] = []
    procs: list[subprocess.Popen[str]] = []

    def forward(signum: int, _frame: object) -> None:
        received.append(signum)
        if not procs:
            missed.append(signum)
        for proc in procs:
            signal_group(proc, signum)

    signals = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
    previous = {s: signal.signal(s, forward) for s in signals}
    try:
        proc = subprocess.Popen(  # the timeout is on `communicate`
            [sys.executable, str(script), *argv],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=cwd,
            text=True,
            errors="replace",
            start_new_session=True,
        )
        procs.append(proc)
        # A signal before the line above went to no process group; one after it goes on in `forward`.
        if missed:
            signal_group(proc, missed[0])
        ended = wait(proc, "" if payload is None else json.dumps(payload))
        timed_out = ended is None
        out, err = stop(proc) if ended is None else ended
    finally:
        for s, handler in previous.items():
            signal.signal(s, handler)
    signum = received[0] if received else None
    if timed_out and signum is None:
        sys.stdout.write(out)
        sys.stderr.write(err)
        raise HarnessError(f"{script} takes more than {TIMEOUT} s and is stopped")
    return Ran(proc.returncode, out, err, signum)


def request(payload: dict[str, str], plan: str, *, apply: bool) -> int:
    """With `apply`, send `payload` to the hook on its stdin (`run`); without it, print `plan`, the
    request in words, and return 1."""
    if not apply:
        print(f"would ask {hook()} {plan}")
        return DRY
    return run(payload)


def run(payload: dict[str, str] | None, argv: tuple[str, ...] = (), *, dry: bool = False) -> int:
    """Run the hook with `argv` and `payload` on its stdin, and return 0, 1 where `dry` says that the
    hook runs its dry run and it exits 1, or 128 + n where the signal n arrived while the hook ran.
    The hook's stdout goes to stdout and its stderr to stderr; the last line of its stderr is the
    reason of the HarnessError when it exits with another status and no signal arrived."""
    script = hook()
    if not script.is_file():
        raise HarnessError(f"{script} does not exist; `harness install --apply` installs it")
    ran = run_hook(script, payload, argv)
    sys.stdout.write(ran.out)
    sys.stderr.write(ran.err)
    if ran.signum is not None:
        return 128 + ran.signum
    if dry and ran.status == DRY:
        return DRY
    if ran.status != 0:
        lines = ran.err.strip().splitlines()
        raise HarnessError(lines[-1] if lines else f"{script} exited {ran.status}")
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    name = one_line("name", str(args.name))
    cwd = str(here())
    payload = {"hook_event_name": "WorktreeCreate", "cwd": cwd, "name": name}
    return request(payload, f"to make the worktree {name} of the repository at {cwd}", apply=args.apply)


def cmd_remove(args: argparse.Namespace) -> int:
    given = pathlib.Path(one_line("path", str(args.path)))
    path = str(given if given.is_absolute() else here() / given)
    payload = {"hook_event_name": "WorktreeRemove", "worktree_path": path}
    return request(payload, f"to remove the worktree {path}", apply=args.apply)


def cmd_sweep(args: argparse.Namespace) -> int:
    if args.apply:
        return run(None, ("sweep", "--apply"))
    return run(None, ("sweep",), dry=True)


def register(sub: fmt.Subcommands) -> None:
    parser = sub.add_parser(
        "worktree",
        help="make or remove a worktree through the installed worktree hook",
        description="Run the installed worktree hook, ~/.claude/hooks/worktree.py, with the "
        "payload of a WorktreeCreate or WorktreeRemove event, for a frontend that has no "
        "WorktreeCreate event. Without --apply it prints the request and exits 1; --apply runs the "
        "hook in the working directory and prints its output, the worktree's path for add.",
    )
    actions = parser.add_subparsers(dest="action", metavar="<action>", required=True)
    add = changing(
        actions.add_parser(
            "add",
            help="make a worktree of the repository that holds the working directory",
            description="Ask the hook for the worktree NAME of the repository that holds the "
            "working directory: a branch NAME, or a detached worktree for agent-<hex>. It "
            "prints the worktree's path.",
        )
    )
    add.add_argument("name", metavar="NAME", help="the branch, or agent-<hex> for a detached worktree")
    add.set_defaults(run=cmd_add)
    remove = changing(
        actions.add_parser(
            "remove",
            help="remove a worktree",
            description="Ask the hook to remove the worktree at PATH, without --force.",
        )
    )
    remove.add_argument("path", metavar="PATH", help="the worktree, absolute or relative")
    remove.set_defaults(run=cmd_remove)
    sweep = changing(
        actions.add_parser(
            "sweep",
            help="list the worktrees, and remove the clean ones that origin/HEAD holds",
            description="List each directory below ~/Research/.worktrees as removable (clean, its "
            "HEAD in origin/HEAD, unused for 12 hours), kept, or orphan (no record of git). With "
            "--apply, ask the hook to remove each removable one. An orphan is never touched.",
        )
    )
    sweep.set_defaults(run=cmd_sweep)
