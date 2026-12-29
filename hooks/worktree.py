#!/usr/bin/env python3
"""Create and remove a worktree of Claude Code, and through `harness worktree` of OpenCode and
oh-my-pi, at `~/Research/.worktrees/<Repository>-<slug>`, and sweep the finished ones.

One script for two hook events, told apart by `hook_event_name`:

  * **`WorktreeCreate`** — input `{"cwd": …, "name": …}`. Fetches `origin`, up to three times
    where a parallel fetch of the repository holds a ref's lock (`fetch`), then runs
    `git worktree add --no-track -b <name> <path> origin/<default>` in the repository that
    owns `cwd`, and prints `<path>` on stdout. That one line is the whole of stdout; git's
    own output goes to stderr. An existing branch is checked out rather than recreated,
    and a path that is already a worktree of this repository is printed as it is.
    A name `agent-<hex>` is a sub-agent's `isolation: "worktree"`: that worktree is
    detached at the base and gets no branch, so nothing is left behind but the worktree.
    The agent makes its own branch with `git switch -c`. Either way the main checkout's
    gitignored `Manifest.toml` is copied in, so the pre-commit load test can run, when it
    holds every dependency of the worktree's `Project.toml` inside its `[compat]`.
  * **`WorktreeRemove`** — input `{"worktree_path": …}`. Runs `git worktree remove <path>`
    from the owning repository. Without `--force`, so git refuses a worktree with changes.
    The branch stays: it may carry an open pull request. First it refuses where it cannot write
    in a `.githooks` or `.claude` of the worktree (`deletable`), as inside a sandbox: git would
    delete the files up to the first one there, then the worktree's record, and leave the rest.

Three command-line forms stand beside the payload on stdin:

    worktree.py add <name>        the WorktreeCreate payload of `name`, with the working directory
                                  as its `cwd`
    worktree.py remove <path>     the WorktreeRemove payload of `path`, placed against the working
                                  directory where it is relative
    worktree.py sweep [--apply]   the sweep below

`harness worktree` runs the sweep, and the guard lifts `add` and `remove` out of Antigravity's
sandbox. **The sweep** (`sweep`) lists each directory directly
below ROOT, one line each, `<kind>  <path>  <why>`: `removable` where it is clean, its HEAD is in
`origin/HEAD` and its record shows no use for FRESH seconds; `kept` otherwise, also where the
checks of a remove below refuse its repository; and `orphan` where git holds no record of it,
which the sweep never touches (`judge`). Its git runs as every git of this hook does, with no
optional lock. The dry run ends with `would remove <n> worktrees` and exits 1. `--apply` removes
each removable worktree as a WorktreeRemove payload does, in this process, the next one also after
a failure; a failure exits 1 with one `worktree hook:` line that names the number of failures and
the reason of each. The nightly job `worktree-sweep` runs `sweep --apply` outside any sandbox,
with each Git command confined by srt.

Why a hook: Claude Code runs a `git worktree add` whose path is absolute, starts with `~`
or holds `..` inside the sandbox, whatever `excludedCommands` says, and the sandbox
denies every write under `.git`. Every spelling of a path under `~/Research/.worktrees/`
is one of those.

**The repository is found by reading files, before any git runs** (`main_checkout`): the
directory must lie below `~/Research`, and the first `.git` above it must be a directory, or
the `.git` file of a linked worktree whose admin directory holds the `commondir` and `gitdir`
that git writes, and the main checkout's `.git` must hold no `commondir`. git then runs only in
that main checkout, and every git gets `-c core.hooksPath=/dev/null -c core.fsmonitor=false`
and `GIT_ALLOW_PROTOCOL=https:ssh` (`run_git`), so that no hook and no fsmonitor daemon of the
repository runs, and no transport but https and ssh. Every git also gets `GIT_DIR` set to that
checkout's `.git` and none of the caller's `GIT_WORK_TREE` and `GIT_COMMON_DIR`, so that git
uses the repository that was checked and does not search for one itself.

**Its git config is checked before any other git** (`checked_config`): a program inside a
sandbox can rename a directory of its own into place as `.git`, with a `config` that it chose,
and a key there can run a command for the git outside it. A create runs the check after the
test of the worktree path, a remove before it asks git for the worktrees; a key outside the
fixed list of `allowed`, or a remote URL that `remote_url` refuses, refuses the repository.

**Under `agentbox` a broker does the git work.** srt denies writes to every `.githooks`, so a
`git worktree add` inside it fails. With `AGENTBOX` in the environment, the hook runs no git:
it sends its payload as one JSON line to the broker that `AGENTBOX_BROKER` names, and reads one
JSON line back, `{"path": …, "stderr": …}` or `{"error": …, "stderr": …}`. `agentbox` starts
the broker (`listen`) outside srt, and the hook reaches it over TCP through srt's proxy:

    worktree.py --listen <base> --parent <pid> --settings <file>

`<file>` is the srt settings file of the frontend. The broker checks that `<pid>` is its parent and
reads `<file>`, a JSON object whose `filesystem.allowWrite` and `network.allowedDomains` are lists
of strings. It makes its staging directory `STAGES/<pid>` with mode 700, replacing a stale
directory and refusing a link or any other file there, and writes the profile `STAGES/<pid>.json`
with mode 600: `<file>` with the staging directory appended to `filesystem.allowWrite`, and each
entry of its `filesystem.allowRead` that lies above the staging directory replaced, in its place,
by the entries of that directory off the staging path, sorted by name, down to the staging
directory's parent, the staging directory itself among them and each entry that its
`filesystem.denyRead` covers left out (`off_stage`). srt on Linux binds each
read path read-only over the write paths below it (K230), so `~/.local` in `allowRead` would leave
the boxed git a read-only staging directory; srt on macOS reads a write path only where a read path
lists it, so the split lists the staging directory. An `allowRead` that is no list of strings
refuses. It binds
`127.0.0.1` at a port that the system picks, makes a token of 32 random bytes in hex, and writes
two files with mode 600, each opened with O_CREAT, O_EXCL and O_NOFOLLOW after removing a stale
regular file there, a link or any other file refused: `<base>-box.json`, `<file>` with
`127.0.0.1:<port>` appended to `network.allowedDomains` and, on Linux, each entry of its
`filesystem.allowRead` that lies above an existing path of its `filesystem.allowWrite` split in
the same way off those paths (`box_reads`), so that the frontend can write there (K230), each
entry that its `filesystem.denyRead` covers left out, so that no deny is lifted, and a directory
of the split that cannot be listed refused; and last, in one write,
`<base>.addr`, the line `127.0.0.1:<port> <token>`.

It frames and authenticates up to 16 connections concurrently, with 3 seconds per handshake.
Only authenticated requests enter a queue of up to 16; creates and removes run one at a time
as this script in a process of its own, `worktree.py --boxed <profile>`, without `AGENTBOX` and
with `GIT_TERMINAL_PROMPT=0`. A request that is larger than 64 KiB, no JSON object, or of another
`hook_event_name` gets an `error`. A request holds the token as its key `broker_token`; the broker
compares its UTF-8 bytes in constant time, answers a request whose token is missing, no string or
another value with
`{"error": "the request carries no valid token"}`, and passes the request on without the key. A
request larger than 64 KiB gets the error of its size, and not the token's. An idle broker exits
and removes its two files, its profile and its staging directory, the last only where it is
empty, within 5 seconds after its parent ends, with one line for a file that it cannot remove.
When the parent ends, the broker finishes any create or remove it has started (up to `WORK`,
400 s), then exits and closes incomplete handshakes and queued requests. SIGTERM and SIGHUP
interrupt the operation and start cleanup.

The client reaches the broker where AGENTBOX_BROKER is `127.0.0.1:<port>`, with a port from 1 to
65535 (`tunnel`): it opens a `CONNECT` tunnel through the proxy that HTTP_PROXY, else http_proxy,
names, srt's proxy, with `Proxy-Authorization: Basic` of the URL's percent-decoded user and
password where the URL holds either, reads the proxy's answer up to its blank line, at most 8 KiB,
refuses an answer other than 200 with a line that quotes its status line, and sends the payload
with `broker_token` from AGENTBOX_BROKER_TOKEN. The newline ends the request, and the client does
not end its writing side before the reply: srt's socat relays on Linux close a tunnel 0.5 s after
one side ends. It reads no NO_PROXY: srt lets the box reach the broker only through its proxy. Any
other value of AGENTBOX_BROKER, a path among them, is refused before any connection.

**A boxed child runs every git inside srt**, as `SRT --settings <profile> -- git …`, the config
check included: a program in the box can swap the `.git` that the check read for another before
git reads it, so a git outside srt would run a config that the box chose with the host's rights.
srt denies the box's writes to `.githooks`, so a boxed create adds the worktree in the staging
directory, which must lie on the device of ROOT, seeds its manifest under srt, renames it to ROOT
without git, runs `git worktree repair` and checks that the repaired `.git` file names the
repository (`staged_add`). It makes a new branch in a step of its own,
`git branch --no-track <name> <base>`, before `git worktree add`;
a failed step, the add included, removes what the child made, runs `git worktree prune`, and
deletes with `git branch -D` a branch that the create made. A boxed remove renames the worktree
into the staging directory, repairs and removes it there, and renames it back where git refuses
or cannot start (`staged_remove`). Direct removal and sweep also run their git under srt, with
a private cleanup profile. Direct creation still runs outside srt.

Every git, and the srt of a boxed git, starts in a session of its own (`run_git`). One that
outlives its timeout is stopped with its process group, which holds the programs that it started,
such as the git inside srt or the ssh of a fetch: SIGTERM, then SIGKILL where it has not ended
after GRACE seconds. A SIGINT, SIGTERM or SIGHUP of the hook stops the group of its running git
the same way (`main`), within TICK seconds, since a signal to the hook's own group does not reach
that session.

A worktree made with `--relative-paths`, or in a repository or git config with
`worktree.useRelativePaths=true`, is refused, even one this hook made itself: `main_checkout`
accepts only the absolute paths that git writes by default.

**It fails closed.** Every error exits 1 with the reason on stderr, and Claude Code then
reports the hook as failed. No worktree is better than one in the wrong place or on the
wrong base. Under `AGENTBOX`, no `AGENTBOX_BROKER`, an `AGENTBOX_BROKER` of another form, a broker
without its token or without a proxy variable, a broker that does not answer and a reply with an
`error` each fail so.

Test the parts that need no repository:

    echo '{"hook_event_name":"WorktreeCreate","cwd":"/","name":"x"}' | ./worktree.py ; echo "exit $?"
"""

import base64
import contextlib
import hmac
import json
import math
import os
import queue
import re
import secrets
import selectors
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from collections.abc import Callable, Generator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from types import FrameType
from typing import BinaryIO

from guard import HarnessError
from guard.jsonio import JsonValue, load, loads
from worktree_manifest import copy_manifest

ROOT = Path.home() / "Research" / ".worktrees"
# The tree whose repositories this hook makes worktrees of.
RESEARCH = ROOT.parent
SEGMENT = re.compile(r"^[A-Za-z0-9._-]+$")
AGENT = re.compile(r"^agent-[0-9a-f]+$")
# Seconds that a local git command may take, and a fetch, which reaches the network.
LOCAL = 60
NETWORK = 300
# Seconds between the SIGTERM and the SIGKILL to the process group of a git past its timeout.
GRACE = 5
# Seconds of one wait for git. A signal that lands after the interpreter's last check and before
# the wait's `poll` starts does not end the wait: its handler runs when the wait ends.
TICK = 0.25
# The runs of a fetch that another fetch of the same repository can make fail with git's LOCKED,
# and the seconds between two runs.
FETCHES = 3
LOCKED = "cannot lock ref"
PAUSE = 2
# The directories of a worktree that a sandbox denies writes in: srt and Claude Code's sandbox deny
# every `.githooks`, and Claude Code's sandbox every `.claude` below the session's folders.
SHIELDED = frozenset({".githooks", ".claude"})
# The options of every git: no hook of the repository runs, and no fsmonitor daemon starts.
OPTIONS = ("-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false")
# The transports that every git may use, in GIT_ALLOW_PROTOCOL, in place of the caller's value.
PROTOCOLS = "https:ssh"
# The variables of the caller that no git of this hook gets: each would name another work tree or
# another common directory, whose config git would read, beside the GIT_DIR that `run_git` sets.
UNSET = frozenset({"GIT_WORK_TREE", "GIT_COMMON_DIR"})
# The keys of a repository's `.git/config` that `checked_config` allows, lowercased: the keys
# without a subsection, and the names of the keys of each `branch.<n>` and `remote.<n>`. A key
# whose name is in URL_KEYS holds a URL that `remote_url` accepts; every other allowed key holds
# any value.
PLAIN_KEYS = frozenset(
    {
        "core.repositoryformatversion",
        "core.filemode",
        "core.bare",
        "core.logallrefupdates",
        "core.ignorecase",
        "core.precomposeunicode",
        "core.hookspath",
        "pull.rebase",
        "lfs.repositoryformatversion",
        "user.name",
        "user.email",
    }
)
SECTION_KEYS = {
    "branch": frozenset(
        {
            "remote",
            "merge",
            "pushremote",
            "vscode-merge-base",
            "github-pr-owner-number",
            "github-pr-base-branch",
        }
    ),
    "remote": frozenset({"url", "pushurl", "fetch", "glab-resolved-head"}),
}
URL_KEYS = frozenset({"url", "pushurl"})
# The variable that names the broker's address, the events it serves, and the largest request in
# bytes.
BROKER = "AGENTBOX_BROKER"
EVENTS = ("WorktreeCreate", "WorktreeRemove")
LIMIT = 64 * 1024
# The variable that holds the broker's token, the form of its address in BROKER and the largest
# port, the largest answer of the proxy to a CONNECT in bytes, and the error of a request without
# the token.
KEY_VARIABLE = "AGENTBOX_BROKER_TOKEN"
TCP = re.compile(r"127\.0\.0\.1:([0-9]{1,5})")
PORTS = 65535
HEADER = 8 * 1024
UNKEYED = "the request carries no valid token"
# Seconds that the broker gives one create or remove, which may fetch, and that the client waits
# for the reply; seconds between two looks of the broker at its parent.
WORK = 400
ANSWER = 420
LOOK = 1
# The time to frame a request after accept, and the separate limits on sockets awaiting a frame
# and authenticated requests awaiting the serial worker.
HANDSHAKE = 3
ADMISSIONS = 16
QUEUED = 16
# The srt that a boxed child runs every git in, `~/.local/bin/srt`, as `agentbox` runs the frontend
# in it; and the directory of the brokers' staging directories,
# `~/.local/state/research-harness/worktree-stage`, one `<pid>` per broker with its profile
# `<pid>.json` beside it, below `~/.local/state/research-harness`, which no box may write.
SRT = Path.home() / ".local" / "bin" / "srt"
STAGES = Path.home() / ".local" / "state" / "research-harness" / "worktree-stage"
# Seconds since a worktree's last use within which the sweep keeps it: a new worktree is clean and
# at origin/HEAD while an agent starts in it.
FRESH = 12 * 3600


# What a caller whose working directory is in no repository does instead. Claude Desktop sends the
# session's folder as `cwd`, and refuses a `cwd` in a repository that it has no record of, so a side
# session of such a session starts without a worktree and makes its own.
NO_REPOSITORY = (
    "`cd` into the repository first, or start a side session with use_worktree false and its cwd "
    "in the repository, whose first step is EnterWorktree"
)


class Refusal(Exception):
    pass


@dataclass(frozen=True)
class Request:
    """A request to the broker: its `hook_event_name`, one of EVENTS, and its payload as JSON text."""

    event: str
    text: str


@dataclass(frozen=True)
class Reply:
    """The broker's answer to one request: the path that a create printed, empty for a remove, or
    the reason why the request failed; and the stderr of the create or remove."""

    path: str = ""
    error: str | None = None
    stderr: str = ""

    def line(self) -> bytes:
        """The reply as one JSON line, `{"path": …, "stderr": …}` or `{"error": …, "stderr": …}`."""
        head = {"path": self.path} if self.error is None else {"error": self.error}
        return (json.dumps({**head, "stderr": self.stderr}) + "\n").encode()


@dataclass(frozen=True)
class Linked:
    """A linked worktree that `main_checkout` accepted: its path and its admin directory
    `<repository>/.git/worktrees/<name>`."""

    path: Path
    admin: Path


@dataclass(frozen=True)
class Found:
    """One directory directly below ROOT, as the sweep judges it: its path, its kind (`removable`,
    `kept` or `orphan`) and why."""

    path: Path
    kind: str
    why: str


def run_git(
    *args: str,
    repo: Path,
    cwd: Path | None = None,
    timeout: int = LOCAL,
    profile: Path | None = None,
    tree: Linked | None = None,
) -> subprocess.CompletedProcess[str]:
    """git with OPTIONS and `args` in `cwd`, by default `repo`, with GIT_DIR set to `repo`'s `.git`,
    GIT_ALLOW_PROTOCOL set to PROTOCOLS, and no GIT_WORK_TREE or GIT_COMMON_DIR of the caller: the one
    place where this hook starts git. GIT_DIR pins git to the repository that `main_checkout` and
    `checked_config` read, so that git does not search for one itself: a `.git` that git does not
    take as a repository would make it walk up to a parent's, and a directory with a HEAD, `objects`
    and `refs` would make it take that directory as a bare repository. With a `tree`, a linked
    worktree of `repo`, GIT_DIR is its admin directory and GIT_WORK_TREE its path, so that git
    reads that worktree's HEAD and index. With a `profile`, the boxed
    child's, git runs as `SRT --settings <profile> -- git …`, inside srt, with the same `cwd`,
    environment and timeout. git, or the srt of a boxed git, starts in a session of its own, and
    the hook waits for it in waits of TICK seconds (`wait_git`): where it outlives `timeout`,
    `stop_group` stops its process group, the programs that it started
    included, and the subprocess.TimeoutExpired of the git command is raised. Any other exception
    that ends the wait, such as the KeyboardInterrupt of a SIGINT or the SystemExit of
    `interrupted`, stops the group the same way and passes on. A program that cannot start is a
    Refusal that names it."""
    if profile is not None and profile.parent.parent == STAGES and profile.parent.name.startswith("cleanup-"):
        env = {
            "HOME": str(Path.home()),
            "PATH": os.environ.get("PATH", os.defpath),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0",
        }
    else:
        env = {key: value for key, value in os.environ.items() if key not in UNSET}
    if tree is None:
        env["GIT_DIR"] = str(repo / ".git")
    else:
        env["GIT_DIR"] = str(tree.admin)
        env["GIT_WORK_TREE"] = str(tree.path)
    boxed = [str(SRT), "--settings", str(profile), "--"] if profile is not None else []
    command = [*boxed, "git", *OPTIONS, *args]
    return run_local(
        command,
        cwd=repo if cwd is None else cwd,
        env={**env, "GIT_ALLOW_PROTOCOL": PROTOCOLS},
        timeout=timeout,
    )


def run_local(
    command: list[str],
    *,
    timeout: int,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    stdin: BinaryIO | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a subprocess with the hook's timeout and process group cleanup."""
    try:
        proc = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdin=stdin,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            start_new_session=True,
        )
    except OSError as err:
        raise Refusal(f"{command[0]} cannot start: {err}") from None
    try:
        stdout, stderr = wait_git(proc, timeout)
    except subprocess.TimeoutExpired:
        stop_group(proc)
        raise
    except BaseException:
        stop_group(proc)
        raise
    return subprocess.CompletedProcess(command, proc.returncode, stdout, stderr)


def wait_git(proc: subprocess.Popen[str], timeout: int) -> tuple[str, str]:
    """The stdout and stderr of `proc`, a git or the srt of a boxed git, once it ends, in waits of
    TICK seconds each, so that the handler of a signal runs within TICK seconds; the
    subprocess.TimeoutExpired of the git command with `timeout` where it still runs after `timeout`
    seconds."""
    for _ in range(math.ceil(timeout / TICK)):
        with contextlib.suppress(subprocess.TimeoutExpired):
            return proc.communicate(timeout=TICK)
    raise subprocess.TimeoutExpired(proc.args, timeout)


def stop_group(proc: subprocess.Popen[str]) -> None:
    """Stop the process group of `proc`, a git or the srt of a boxed git, which holds every program
    that it started: SIGTERM, so that git removes its lock files, then SIGKILL where `proc` has not
    ended after GRACE seconds. A group that is gone raises ProcessLookupError, and on macOS a group
    that holds only the unreaped `proc` raises PermissionError; neither has a program left to stop."""
    for signum in (signal.SIGTERM, signal.SIGKILL):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signum)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.communicate(timeout=GRACE)
            return


def git(*args: str, repo: Path, timeout: int = LOCAL, profile: Path | None = None) -> str:
    proc = run_git(*args, repo=repo, timeout=timeout, profile=profile)
    sys.stderr.write(proc.stderr)
    if proc.returncode != 0:
        raise Refusal(f"`git {' '.join(args)}` in {repo} exited {proc.returncode}")
    return proc.stdout.strip()


def main_checkout(start: str, research: Path) -> Path:
    """The main checkout of the repository that holds `start`, also from a linked worktree, found
    by reading files: `start` must be an existing directory below `research`, and the first `.git`
    from it up to `research`, `research` left out, must be a directory, which makes its parent the
    main checkout, or a file that `linked_checkout` accepts. A `.git` that is a symbolic link, or
    neither a directory nor a file, is refused."""
    top = research.resolve()
    if "\0" in start:
        raise Refusal(f"{start!r} holds a NUL byte, which no path holds")
    here = Path(start).resolve() if start else None
    if here is None or not here.is_dir():
        raise Refusal(f"{start!r} is not a directory")
    if here == top:
        raise Refusal(f"{start} is the root of the tree, no repository; {NO_REPOSITORY}")
    if not here.is_relative_to(top):
        raise Refusal(f"{start} is not below {top}; this hook makes worktrees of the repositories there only")
    for directory in (here, *here.parents):
        if directory == top:
            break
        dot = directory / ".git"
        if dot.is_symlink():
            raise Refusal(f"{dot} is a symbolic link; this hook follows none")
        if dot.is_dir():
            return without_commondir(directory)
        if dot.is_file():
            return without_commondir(linked_checkout(dot, top))
        if dot.exists():
            raise Refusal(f"{dot} is neither a directory nor a file")
    raise Refusal(f"{start} is inside no repository below {top}; {NO_REPOSITORY}")


def without_commondir(repo: Path) -> Path:
    """`repo`, refused where its `.git` holds a `commondir`: git would then read the config of the
    directory that it names, which `checked_config` does not read."""
    common = repo / ".git" / "commondir"
    if common.is_symlink() or common.exists():
        raise Refusal(f"{common} exists; git would read the config of the commondir that it names")
    return repo


def checked_config(repo: Path, profile: Path | None = None) -> None:
    """Refuse `repo` where its `.git/config`, read by `git config --no-includes`, holds a key that
    `allowed` refuses, or cannot be read: git outside the sandbox reads that file, and a key there
    can run a command (`core.sshCommand`, a filter, a URL rewrite) or pull in another file. A boxed
    child reads it under srt with its `profile`, as every other git of it."""
    config = repo / ".git" / "config"
    proc = run_git(
        "config",
        "--file",
        str(config),
        "--no-includes",
        "--null",
        "--list",
        repo=repo,
        cwd=Path("/"),
        profile=profile,
    )
    if proc.returncode != 0:
        raise Refusal(
            f"`git config --file {config} --list` exited {proc.returncode}: {' '.join(proc.stderr.split())}"
        )
    for entry in proc.stdout.split("\0"):
        if not entry:
            continue
        key, newline, value = entry.partition("\n")
        if not allowed(key.lower(), value if newline else None):
            raise Refusal(f"{config} holds {key.lower()}, which this hook does not allow")


def allowed(key: str, value: str | None) -> bool:
    """Whether `checked_config` allows the lowercased `key` with `value`, None for a key with no
    value: a key of PLAIN_KEYS, or `<section>.<subsection>.<name>`, split at the first and the last
    dot, with `name` in SECTION_KEYS of `section`; a URL key's value must pass `remote_url`."""
    if key in PLAIN_KEYS:
        return True
    section, _, rest = key.partition(".")
    subsection, _, name = rest.rpartition(".")
    if not subsection or name not in SECTION_KEYS.get(section, frozenset()):
        return False
    return name not in URL_KEYS or (value is not None and remote_url(value))


def remote_url(value: str) -> bool:
    """Whether `value` is an `https://` or `ssh://` URL, or scp-like `<host>:<path>`: a `:` with no
    `/` before it, no `::` (a remote helper's form), no `://` (another scheme) and no leading `-`."""
    if value.startswith(("https://", "ssh://")):
        return True
    host, colon, _ = value.partition(":")
    return (
        bool(colon)
        and "/" not in host
        and "::" not in value
        and "://" not in value
        and not value.startswith("-")
    )


def linked_checkout(dot: Path, top: Path) -> Path:
    """The main checkout `<X>` of the linked worktree whose `.git` file is `dot`: its one line must
    be `gitdir: <X>/.git/worktrees/<name>`, with `<X>` below `top` and no symlinks in the admin
    path. The admin directory must hold regular files `commondir` with `../..` and `gitdir` with
    `dot`, as git writes them."""
    line = one_line(dot)
    admin = Path(line.removeprefix("gitdir: "))
    if (
        not line.startswith("gitdir: ")
        or "\0" in line
        or not admin.is_absolute()
        or ".." in admin.parts
        or admin.parent.name != "worktrees"
        or admin.parent.parent.name != ".git"
    ):
        raise Refusal(f"{dot} holds {line!r}, not `gitdir: <repository>/.git/worktrees/<name>`")
    repo = admin.parent.parent.parent
    if repo == top or not repo.is_relative_to(top):
        raise Refusal(f"{dot} names the repository {repo}, which is not below {top}")
    # Git resolves ../.. from the physical admin directory, including in worktree remove's
    # status subprocess. Require it to lead back to the same .git whose config we check.
    try:
        physical = admin.resolve(strict=True)
    except OSError as err:
        raise Refusal(f"{admin} cannot be resolved: {err}") from None
    if physical != admin or not admin.is_dir():
        raise Refusal(f"{admin} is not a directory with a symlink-free path")
    for name, expected in (("commondir", "../.."), ("gitdir", str(dot))):
        entry = admin / name
        if not entry.is_file(follow_symlinks=False):
            raise Refusal(f"{entry} is not a regular file")
        if one_line(entry) != expected:
            raise Refusal(f"{entry} does not hold {expected!r}, as git writes it")
    return repo


def one_line(path: Path) -> str:
    """The text of the file `path` with its trailing newline cut; refused where it cannot be read
    or holds more than one line."""
    try:
        text = path.read_text(encoding="utf-8").removesuffix("\n")
    except (OSError, UnicodeDecodeError) as err:
        raise Refusal(f"{path} cannot be read: {err}") from None
    if "\n" in text:
        raise Refusal(f"{path} holds more than one line")
    return text


def slug(name: str) -> str:
    """The directory name of the worktree `name`, its segments joined with `-`. A name that begins
    with `-` is refused: git reads such a name, passed as an argument, as an option."""
    if name.startswith("-"):
        raise Refusal(f"worktree name {name!r} begins with `-`, which git reads as an option")
    segments = name.split("/")
    if not name or any(s in ("", ".", "..") or not SEGMENT.fullmatch(s) for s in segments):
        raise Refusal(
            f"worktree name {name!r}: each `/`-separated segment must be letters, digits, `.`, `_` or `-`"
        )
    return "-".join(segments)


def registered(repo: Path, path: Path, profile: Path | None = None) -> bool:
    listing = git("worktree", "list", "--porcelain", repo=repo, profile=profile)
    return f"worktree {path}" in listing.splitlines()


def base_ref(repo: Path, profile: Path | None = None) -> str:
    head = run_git(
        "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD", repo=repo, profile=profile
    )
    if head.returncode == 0:
        return head.stdout.strip()
    main = run_git("rev-parse", "--verify", "--quiet", "refs/remotes/origin/main", repo=repo, profile=profile)
    if main.returncode == 0:
        return "origin/main"
    raise Refusal(
        f"{repo} has neither `origin/HEAD` nor `origin/main`; run `git remote set-head origin --auto` there"
    )


def create(payload: dict[str, JsonValue], profile: Path | None = None) -> Path:
    """The worktree of the payload's `name` for the repository of its `cwd`, made at ROOT; with the
    `profile` of a boxed child, every git runs under srt and the worktree is made in the staging
    directory and moved to ROOT (`staged_add`)."""
    cwd, name = payload.get("cwd", ""), payload.get("name", "")
    if not isinstance(cwd, str) or not isinstance(name, str):
        raise Refusal(f"the hook input's cwd {cwd!r} or name {name!r} is not a string")
    repo = main_checkout(cwd, RESEARCH)
    path = ROOT / f"{repo.name}-{slug(name)}"

    if path.is_symlink():
        raise Refusal(f"{path} is a symbolic link; a worktree path must be a new directory")
    checked_config(repo, profile)
    if path.exists():
        if registered(repo, path, profile):
            return path
        raise Refusal(f"{path} exists and is not a worktree of {repo}; look at it before removing it")

    fetch(repo, profile)
    if profile is None:
        git(*add_arguments(repo, name, path, None), repo=repo)
        copy_manifest(repo, path)
    else:
        staged_add(repo, name, path, profile)
    return path


def fetch(repo: Path, profile: Path | None = None) -> None:
    """`git fetch --quiet origin` in `repo`, run up to FETCHES times while it fails only because
    another fetch of the repository holds a ref's lock (`cannot lock ref`), PAUSE seconds apart; the
    stderr of the last run passes through. Any other failure, and the last of FETCHES, refuses."""
    for attempt in range(1, FETCHES + 1):
        proc = run_git("fetch", "--quiet", "origin", repo=repo, timeout=NETWORK, profile=profile)
        if proc.returncode == 0 or LOCKED not in proc.stderr or attempt == FETCHES:
            sys.stderr.write(proc.stderr)
            if proc.returncode != 0:
                raise Refusal(f"`git fetch --quiet origin` in {repo} exited {proc.returncode}")
            return
        time.sleep(PAUSE)


def add_arguments(repo: Path, name: str, target: Path, profile: Path | None) -> list[str]:
    """The `git worktree add` that makes the worktree `name` at `target`: detached at the base for
    a sub-agent's `agent-<hex>`, the existing branch `name`, or a new branch `name` from the base,
    with no upstream."""
    if AGENT.fullmatch(name):
        return ["worktree", "add", "--detach", str(target), base_ref(repo, profile)]
    branch = run_git("rev-parse", "--verify", "--quiet", f"refs/heads/{name}", repo=repo, profile=profile)
    if branch.returncode == 0:
        return ["worktree", "add", str(target), name]
    return ["worktree", "add", "--no-track", "-b", name, str(target), base_ref(repo, profile)]


def directory(
    path: Path,
    handles: contextlib.ExitStack,
    *,
    parent: int | None = None,
) -> int:
    """Pin a directory without following a link at its own entry."""
    try:
        fd = os.open(
            path if parent is None else path.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent
        )
    except OSError as err:
        raise Refusal(f"{path} is a symbolic link or no directory: {err}") from None
    handles.callback(os.close, fd)
    return fd


def root_directory(handles: contextlib.ExitStack, *, create: bool = False) -> int:
    """Open ROOT relative to its configured parent; never follow a replacement at ROOT."""
    try:
        parent = os.open(ROOT.parent, os.O_RDONLY | os.O_DIRECTORY)
    except OSError as err:
        raise Refusal(f"{ROOT} cannot be opened: {err}") from None
    handles.callback(os.close, parent)
    if create:
        try:
            os.mkdir(ROOT.name, dir_fd=parent)
        except FileExistsError:
            pass
        except OSError as err:
            raise Refusal(f"{ROOT} cannot be made: {err}") from None
    return directory(ROOT, handles, parent=parent)


def stage_of(profile: Path, root: int, handles: contextlib.ExitStack) -> tuple[Path, int]:
    """Pin the broker's staging directory and require it to share ROOT's device."""
    stage = profile.with_suffix("")
    fd = directory(stage, handles)
    if os.fstat(fd).st_dev != os.fstat(root).st_dev:
        raise Refusal(
            f"the staging directory {stage} and {ROOT} lie on different devices; a worktree is moved, "
            "never copied, between them"
        )
    return stage, fd


def entry(path: Path, parent: int) -> os.stat_result | None:
    """Look up the immediate child of a pinned parent without following links."""
    try:
        return os.stat(path.name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return None


def same_entry(found: os.stat_result | None, expected: os.stat_result) -> bool:
    return found is not None and os.path.samestat(found, expected)


def move(
    source: Path,
    target: Path,
    *,
    src: int,
    dst: int,
    expected: os.stat_result,
) -> None:
    """Rename a checked directory between pinned parents, to a name that must be absent.

    POSIX rename can still replace an empty directory inserted after the existence check.
    The caller checks the moved worktree's identity before passing its path to Git.
    """
    try:
        if not stat.S_ISDIR(expected.st_mode) or not same_entry(entry(source, src), expected):
            raise Refusal(f"{source} is no longer the expected directory")
        if entry(target, dst) is not None:
            raise Refusal(f"{target} exists; a worktree is moved only to a new path")
        os.rename(source.name, target.name, src_dir_fd=src, dst_dir_fd=dst)
    except OSError as err:
        raise Refusal(f"{source} cannot be renamed to {target}: {err}") from None


def named_directory(path: Path, expected: os.stat_result) -> None:
    """Check that the pathname to be passed to sandboxed Git still names the pinned directory."""
    try:
        found = path.stat(follow_symlinks=False)
    except OSError:
        found = None
    if not same_entry(found, expected):
        raise Refusal(f"{path} is no longer the expected directory")


def discard(path: Path, parent: int, expected: os.stat_result, stage: Path) -> None:
    """Quarantine a rollback candidate outside the srt write paths before inspecting it."""
    if not same_entry(entry(path, parent), expected):
        raise Refusal(f"{path} changed; leaving it in place")
    if not shutil.rmtree.avoids_symlink_attacks:
        raise Refusal("this Python cannot safely remove a directory tree")
    # The profile grants write access to stage, not its broker-owned parent. Keep this
    # directory outside stage so the candidate cannot be exchanged after the identity check.
    quarantine = Path(tempfile.mkdtemp(prefix="rollback-", dir=stage.parent))
    try:
        with contextlib.ExitStack() as handles:
            private = directory(quarantine, handles)
            os.rename(path.name, path.name, src_dir_fd=parent, dst_dir_fd=private)
            if not same_entry(entry(path, private), expected):
                raise Refusal(f"{path} changed; preserving the moved entry at {quarantine / path.name}")
            if stat.S_ISDIR(expected.st_mode):
                shutil.rmtree(path.name, dir_fd=private)
            else:
                os.unlink(path.name, dir_fd=private)
    except OSError as err:
        raise Refusal(f"{path} cannot be removed; check {quarantine}: {err}") from None
    finally:
        # A nonempty quarantine is deliberately kept for recovery.
        with contextlib.suppress(OSError):
            quarantine.rmdir()


def staged_add(repo: Path, name: str, final: Path, profile: Path) -> None:
    """Make the worktree `name` at `final` through the staging directory of `profile`: `git worktree
    add` there under srt, a rename to `final` without git, `git worktree repair` under srt, and a
    test that the repaired `.git` file names `repo`. A new branch `name` is made in a step of its
    own before the add, `git branch --no-track <name> <base>` under srt, since git keeps the branch
    of a `git worktree add -b` that fails. A failed step removes what this child made, the staged
    directory or, after its rename, `final`, and nothing that it found, runs `git worktree prune`
    under srt, deletes the branch `name` where this child's `git branch` made it, the add's failure
    included, and raises the step's refusal. A `git branch` that refuses deletes nothing; one that
    times out is not undone."""
    branch: str | None = None
    done = False
    cleanup: Callable[[], None] | None = None
    with contextlib.ExitStack() as handles:
        try:
            root = root_directory(handles, create=True)
            stage, staging = stage_of(profile, root, handles)
            staged = stage / final.name
            if entry(staged, staging) is not None:
                raise Refusal(f"{staged} exists; the staging directory holds no worktree between requests")
            arguments = add_arguments(repo, name, staged, profile)
            if arguments[2:4] == ["--no-track", "-b"]:
                git("branch", "--no-track", name, arguments[-1], repo=repo, profile=profile)
                branch = name
                arguments = ["worktree", "add", str(staged), name]
            try:
                git(*arguments, repo=repo, profile=profile)
            finally:
                # The staging name was empty: Git may have made an entry even on failure.
                cleanup = partial(discard_partial, staged, staging, stage)
            made = os.fstat(directory(staged, handles, parent=staging))
            cleanup = partial(discard, staged, staging, made, stage)
            copy_boxed_manifest(repo, staged, profile)
            named_directory(ROOT, os.fstat(root))
            move(staged, final, src=staging, dst=root, expected=made)
            cleanup = partial(discard, final, root, made, stage)
            named_directory(final, made)
            git("worktree", "repair", str(final), repo=repo, profile=profile)
            named_directory(final, made)
            dot = final.resolve() / ".git"
            try:
                owner = linked_checkout(dot, RESEARCH.resolve())
            except Refusal as err:
                raise Refusal(f"the repaired {dot} does not name {repo}: {err}") from None
            if owner != repo:
                raise Refusal(f"the repaired {dot} names {owner}, not {repo}")
            done = True
        except OSError as err:
            raise Refusal(f"cannot stage {final}: {err}") from None
        finally:
            if not done:
                undo(repo, cleanup, profile, branch)


def discard_partial(staged: Path, parent: int, stage: Path) -> None:
    """Clean up a partial add in staging, where no entry existed before Git ran."""
    with contextlib.ExitStack() as handles:
        made = entry(staged, parent)
        if made is None:
            return
        if stat.S_ISDIR(made.st_mode):
            pinned = os.fstat(directory(staged, handles, parent=parent))
            if not same_entry(made, pinned):
                raise Refusal(f"{staged} changed; leaving it in place")
        discard(staged, parent, made, stage)


def copy_boxed_manifest(repo: Path, stage: Path, profile: Path) -> None:
    """Run the manifest worker inside srt before the staged tree is moved into place.

    Supply the installed worker on stdin: some frontends cannot read the Claude hook directory.
    """
    worker = Path(__file__).with_name("worktree_manifest.py")
    command = [
        str(SRT),
        "--settings",
        str(profile),
        "--",
        sys.executable,
        "-I",
        "-S",
        "-",
        str(repo),
        str(stage),
    ]
    try:
        with worker.open("rb") as code:
            proc = run_local(command, cwd=repo, stdin=code, timeout=LOCAL)
        sys.stderr.write(proc.stderr)
        if proc.returncode:
            raise Refusal(f"sandbox worker exited {proc.returncode}")
    except (OSError, Refusal, subprocess.TimeoutExpired) as err:
        print(f"worktree hook: no Manifest.toml copied: {err}", file=sys.stderr)


def undo(
    repo: Path,
    cleanup: Callable[[], None] | None,
    profile: Path,
    branch: str | None = None,
) -> None:
    """Run `cleanup`, where given, run `git worktree prune` under srt, and then, where given, delete
    `branch` with `git branch -D` under srt. A failed removal, a prune that cannot start or times
    out, and a deletion that fails each write one stderr line that names the path, repository or
    branch; the prune's own stderr passes through. Raises nothing: the earlier step refuses."""
    if cleanup is not None:
        try:
            cleanup()
        except (OSError, Refusal) as err:
            sys.stderr.write(f"worktree hook: {err}\n")
    try:
        proc = run_git("worktree", "prune", repo=repo, profile=profile)
    except (Refusal, subprocess.TimeoutExpired) as err:
        sys.stderr.write(f"worktree hook: `git worktree prune` in {repo} failed: {err}\n")
    else:
        sys.stderr.write(proc.stderr)
    if branch is None:
        return
    try:
        proc = run_git("branch", "-D", branch, repo=repo, profile=profile)
    except (Refusal, subprocess.TimeoutExpired) as err:
        failure = str(err)
    else:
        if proc.returncode == 0:
            return
        said = " ".join(proc.stderr.split())
        failure = f"exited {proc.returncode}" + (f": {said}" if said else "")
    sys.stderr.write(
        f"worktree hook: `git branch -D {branch}` in {repo}, of the branch that this create made, "
        f"failed: {failure}\n"
    )


@contextlib.contextmanager
def cleanup_profile(repo: Path, *, removal: bool = False) -> Generator[Path]:
    """Keep Git and any repository-selected child inside srt, even after the config check."""
    if not SRT.is_file() or not os.access(SRT, os.X_OK):
        raise Refusal(f"{SRT} is not an executable file; cleanup requires srt")
    home = Path.home().resolve()
    writes: list[str] = []
    if removal:
        records = repo / ".git" / "worktrees"
        if not records.is_dir() or records.resolve() != records:
            raise Refusal(f"{records} is missing or goes through a symbolic link")
        writes.append(str(records))
    directory = None
    try:
        STAGES.mkdir(mode=0o700, parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix="cleanup-", dir=STAGES))
        stage = directory / "tree"
        profile = stage.with_suffix(".json")
        value: dict[str, JsonValue] = {
            "network": {"allowedDomains": [], "deniedDomains": []},
            "filesystem": {
                "allowRead": [str(RESEARCH.resolve()), str(stage)],
                "denyRead": [str(home)],
                "allowWrite": [],
                "denyWrite": [],
            },
        }
        staged_profile(box_reads(value, writes, sys.platform), writes, stage, profile)
    except OSError as err:
        raise Refusal(f"cannot prepare the worktree cleanup sandbox: {err}") from None
    else:
        yield profile
    finally:
        if directory is not None:
            remove_profile(directory / "tree.json")
            # Preserve a staged worktree if Git or the move back failed.
            with contextlib.suppress(OSError):
                (directory / "tree").rmdir()
                directory.rmdir()


def remove(payload: dict[str, JsonValue], profile: Path | None = None) -> None:
    """Remove the worktree at the payload's `worktree_path`, directly below ROOT; with the `profile`
    of a boxed child, every git runs under srt and the worktree is removed in the staging directory
    (`staged_remove`)."""
    where = payload.get("worktree_path", "")
    if not isinstance(where, str):
        raise Refusal(f"the hook input's worktree_path {where!r} is not a string")
    if not where.strip():
        raise Refusal("the hook input's worktree_path is empty")
    if "\0" in where:
        raise Refusal(f"{where!r} holds a NUL byte, which no path holds")
    with contextlib.ExitStack() as handles:
        path = Path(where).resolve()
        if path.parent != ROOT.resolve():
            raise Refusal(
                f"{path} is not directly under {ROOT}; this hook removes only the worktrees it creates"
            )
        root = root_directory(handles)
        expected = os.fstat(directory(path, handles, parent=root))
        named_directory(path, expected)
        repo = main_checkout(str(path), RESEARCH)
        if profile is None:
            deletable(path)
            with cleanup_profile(repo, removal=True) as cleanup:
                remove_registered(repo, path, cleanup, (root, expected), handles)
        else:
            remove_registered(repo, path, profile, (root, expected), handles)


def remove_registered(
    repo: Path,
    path: Path,
    profile: Path,
    pinned: tuple[int, os.stat_result],
    handles: contextlib.ExitStack,
) -> None:
    """Check the registration and let confined Git perform its non-forced removal."""
    checked_config(repo, profile)
    if not registered(repo, path, profile):
        raise Refusal(f"{path} is not a registered worktree of {repo}")
    named_directory(ROOT, os.fstat(pinned[0]))
    staged_remove(repo, path, profile, pinned, handles)


def deletable(tree: Path) -> None:
    """Refuse where this process cannot write in a directory of `tree` named one of SHIELDED, `.git`
    left out: it makes and removes one file in each. A sandbox denies writes there, and `git worktree
    remove` deletes the files up to the first one that it cannot delete, then deletes the worktree's
    record anyway, so the directory stays behind with no record."""
    for top, names, _ in os.walk(tree):
        names[:] = [name for name in names if name != ".git"]
        for name in names:
            if name not in SHIELDED:
                continue
            directory = Path(top, name)
            try:
                descriptor, probe = tempfile.mkstemp(prefix=".worktree-hook-", dir=directory)
                os.close(descriptor)
                Path(probe).unlink()
            except OSError as err:
                raise Refusal(
                    f"this process cannot write in {directory} ({err.strerror}), as in a sandbox, and "
                    "`git worktree remove` would delete the worktree's record and leave the directory: "
                    "remove it from a process outside the sandbox"
                ) from None


def staged_remove(
    repo: Path,
    path: Path,
    profile: Path,
    pinned: tuple[int, os.stat_result],
    handles: contextlib.ExitStack,
) -> None:
    """Remove the worktree `path` through the staging directory of `profile`: a rename there without
    git, then `git worktree repair` and `git worktree remove`, without `--force`, under srt. Where
    a later step refuses, srt or git cannot start included, or git times out, the worktree is
    renamed back and repaired, and that error is raised; a repair after the rename back that
    refuses or times out writes one stderr line and does not replace it. Where the rename back
    fails, the refusal names the staged path."""
    root, expected = pinned
    stage, staging = stage_of(profile, root, handles)
    staged = stage / path.name
    move(path, staged, src=root, dst=staging, expected=expected)
    try:
        named_directory(staged, expected)
        git("worktree", "repair", str(staged), repo=repo, profile=profile)
        named_directory(staged, expected)
        git("worktree", "remove", str(staged), repo=repo, profile=profile)
    except (Refusal, subprocess.TimeoutExpired, SystemExit, KeyboardInterrupt) as original:
        # Git may finish deleting just before the interruption lands.
        if isinstance(original, (SystemExit, KeyboardInterrupt)) and not staged.exists(follow_symlinks=False):
            raise
        try:
            named_directory(ROOT, os.fstat(root))
            move(staged, path, src=staging, dst=root, expected=expected)
        except Refusal as err:
            raise Refusal(f"the worktree stays at {staged}, since it cannot be moved back: {err}") from None
        try:
            named_directory(path, expected)
            sys.stderr.write(run_git("worktree", "repair", str(path), repo=repo, profile=profile).stderr)
        except (Refusal, subprocess.TimeoutExpired) as err:
            sys.stderr.write(
                f"worktree hook: `git worktree repair {path}` after the move back failed: {err}\n"
            )
        raise


def record_of(tree: Path) -> Path | None:
    """The record `<repository>/.git/worktrees/<name>` that the `.git` file of `tree` names, where
    that file holds one `gitdir:` line and the record is a directory; else None."""
    dot = tree / ".git"
    try:
        if dot.is_symlink() or not dot.is_file():
            return None
        line = dot.read_text(encoding="utf-8", errors="replace").strip()
        if not line.startswith("gitdir: ") or "\n" in line or "\0" in line:
            return None
        record = Path(line.removeprefix("gitdir: "))
        if not record.is_absolute() or not record.is_dir():
            return None
    except OSError:
        return None
    return record


def last_use(record: Path) -> float:
    """The newest modification time of the record's HEAD, index and logs/HEAD, in seconds since the
    epoch; git writes them at a checkout, a commit and a status that refreshes the index."""
    times = [
        path.stat().st_mtime
        for path in (record / "HEAD", record / "index", record / "logs" / "HEAD")
        if path.is_file()
    ]
    return max(times, default=record.stat().st_mtime)


def judge(tree: Path, now: float) -> Found:
    """`tree`'s kind: `orphan` with no record of git; `kept` where it was used within FRESH seconds
    before `now`, where `main_checkout` or `checked_config` refuses its repository, or where it has
    a change or an untracked file, or a HEAD that `origin/HEAD` does not hold; else `removable`.
    Its git runs as every git of this hook does (`run_git`), with no optional lock, so that the
    index keeps its time. The sweep runs Git under a private cleanup profile."""
    record = record_of(tree)
    if record is None:
        return Found(
            tree, "orphan", "git holds no record of it; look at it, then delete it outside the sandbox"
        )
    if now - last_use(record) < FRESH:
        return Found(tree, "kept", f"used within the last {FRESH // 3600} hours")
    try:
        why = unmerged(tree, record)
    except Refusal as err:
        why = f"the hook refuses it: {err}"
    except subprocess.TimeoutExpired as err:
        why = f"`{' '.join(map(str, err.cmd))}` took more than {err.timeout} s"
    if why is not None:
        return Found(tree, "kept", why)
    return Found(tree, "removable", "clean, and its HEAD is in origin/HEAD")


def unmerged(tree: Path, record: Path) -> str | None:
    """Why the sweep keeps the worktree `tree` with the record `record`: a change or an untracked
    file, a HEAD that `origin/HEAD` does not hold, or a git that fails; None for none of these.
    Refused where `main_checkout` or `checked_config` refuses its repository."""
    repo = main_checkout(str(tree), RESEARCH)
    with cleanup_profile(repo) as profile:
        checked_config(repo, profile)
        linked = Linked(tree.resolve(), repo / ".git" / "worktrees" / record.name)
        status = run_git(
            "--no-optional-locks",
            "status",
            "--porcelain",
            repo=repo,
            cwd=linked.path,
            tree=linked,
            profile=profile,
        )
        if status.returncode != 0:
            return f"`git status` exits {status.returncode}"
        if status.stdout.strip():
            return "it holds changes or untracked files"
        head = ("merge-base", "--is-ancestor", "HEAD", "refs/remotes/origin/HEAD")
        merged = run_git(
            "--no-optional-locks", *head, repo=repo, cwd=linked.path, tree=linked, profile=profile
        )
        return None if merged.returncode == 0 else "its HEAD is not in origin/HEAD"


def survey(root: Path, now: float) -> list[Found]:
    """Each directory directly below `root`, judged, in the order of their names; links and hidden
    names left out, such as the `.claude` that Claude Code's sandbox makes where a shell enters."""
    if not root.is_dir():
        return []
    return [
        judge(tree, now)
        for tree in sorted(root.iterdir())
        if tree.is_dir() and not tree.is_symlink() and not tree.name.startswith(".")
    ]


def sweep(*, apply: bool) -> int:
    """List each directory directly below ROOT with its kind (`survey`). Without `apply`, name the
    number of removable worktrees and return 1. With it, remove each removable worktree as a
    WorktreeRemove payload does (`dispatch`), the next one also after a failure, and return 0; a
    failure refuses after the last removal, with the number and the reason of each. A signal ends
    the sweep at once, through the SystemExit of `interrupted`."""
    found = survey(ROOT, time.time())
    for entry in found:
        print(f"{entry.kind:<9}  {entry.path}  {entry.why}", flush=True)
    removable = [entry.path for entry in found if entry.kind == "removable"]
    if not apply:
        print(f"would remove {len(removable)} worktrees")
        return 1
    failed: list[str] = []
    for path in removable:
        try:
            dispatch({"hook_event_name": "WorktreeRemove", "worktree_path": str(path)}, None)
        except (Refusal, HarnessError) as err:
            failed.append(f"{path.name}: {err}")
        except subprocess.TimeoutExpired as err:
            failed.append(f"{path.name}: `{' '.join(map(str, err.cmd))}` took more than {err.timeout} s")
    if failed:
        raise Refusal(f"{len(failed)} of {len(removable)} removals failed: " + "; ".join(failed))
    return 0


def ask(payload: dict[str, JsonValue], *, created: bool) -> None:
    """Send `payload` to the broker at AGENTBOX_BROKER, `127.0.0.1:<port>` (`tunnel`), write the
    reply's `stderr` to stderr, and print its `path` where `created` says that the payload is a
    create; refused where the variable is unset, empty or of another form, the broker does not
    answer within ANSWER seconds, or the reply is no `Reply` (`read_reply`) or holds an `error`."""
    address = os.environ.get(BROKER, "")
    if not address:
        raise Refusal(
            f"AGENTBOX is set and {BROKER} is not: agentbox started no worktree broker, "
            "and this hook runs no git inside the sandbox"
        )
    data = tunnel(address, payload)
    reply = read_reply(data, f"the reply of the worktree broker at {address}")
    sys.stderr.write(reply.stderr)
    if reply.error is not None:
        raise Refusal(f"the worktree broker at {address}: {reply.error}")
    if created:
        if not reply.path:
            raise Refusal(f"the worktree broker at {address} replied no path")
        print(reply.path)


@dataclass(frozen=True)
class Proxy:
    """The proxy that the client's tunnel goes through: its host and port, the value of its
    `Proxy-Authorization` header or None, and the variable that named it."""

    host: str
    port: int
    credential: str | None
    variable: str


def tunnel(address: str, payload: dict[str, JsonValue]) -> bytes:
    """The reply line of the TCP broker at `address`, `127.0.0.1:<port>`, to `payload` with the
    token of AGENTBOX_BROKER_TOKEN as its `broker_token`, sent through a CONNECT tunnel of the proxy
    that HTTP_PROXY, else http_proxy, names (`proxy_of`). NO_PROXY is not read: srt lets the box
    reach the broker only through its proxy. Refused before any connection where `address`, the
    token or the proxy variable is malformed or missing, and after it where the proxy answers
    other than 200 (`proxy_status`), the line then quoting its status line, or where it does not
    answer by the deadline of ANSWER seconds. The newline ends the request, and the client keeps
    its writing side open until the reply: srt's socat relays on Linux close a tunnel 0.5 s after
    one side ends, which would lose a reply that takes longer."""
    match = TCP.fullmatch(address)
    port = int(match[1]) if match else 0
    if not 1 <= port <= PORTS:
        raise Refusal(f"{BROKER} is {address!r}, not 127.0.0.1:<port> with a port from 1 to {PORTS}")
    token = os.environ.get(KEY_VARIABLE, "")
    if not token:
        raise Refusal(f"{BROKER} is {address} and {KEY_VARIABLE} is unset or empty; the client needs both")
    proxy = proxy_of()
    target = f"127.0.0.1:{port}"
    lines = [f"CONNECT {target} HTTP/1.1", f"Host: {target}"]
    if proxy.credential is not None:
        lines.append(f"Proxy-Authorization: Basic {proxy.credential}")
    deadline = time.monotonic() + ANSWER
    try:
        with socket.create_connection((proxy.host, proxy.port), timeout=ANSWER) as connection:
            connection.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
            status = proxy_status(connection, deadline)
            if status.split(" ")[1:2] != ["200"]:
                raise Refusal(
                    f"the proxy of {proxy.variable} at {proxy.host}:{proxy.port} refuses the tunnel to "
                    f"the worktree broker at {target}: {status!r}"
                )
            connection.sendall((json.dumps({**payload, "broker_token": token}) + "\n").encode())
            return receive(connection, None, deadline)
    except OSError as err:
        raise Refusal(
            f"the worktree broker at {target} does not answer through the proxy of {proxy.variable} at "
            f"{proxy.host}:{proxy.port}: {err}"
        ) from None


def proxy_of() -> Proxy:
    """The proxy of HTTP_PROXY, else of http_proxy: an `http://` URL with a host and a port, split by
    `urllib.parse.urlsplit`, whose user and password stay percent-encoded there and are decoded
    for the `Basic` credential, which is given where the URL holds a user or a password. A refusal
    names the variable and never its value, which holds the proxy's token."""
    variable = "HTTP_PROXY" if os.environ.get("HTTP_PROXY") else "http_proxy"
    url = os.environ.get(variable, "")
    if not url:
        raise Refusal(
            f"{BROKER} names a TCP broker and neither HTTP_PROXY nor http_proxy names the proxy of srt, "
            "through which the hook reaches it"
        )
    parts = urllib.parse.urlsplit(url)
    try:
        port = parts.port
    except ValueError:
        port = None
    if parts.scheme != "http" or not parts.hostname or port is None:
        raise Refusal(f"{variable} is no URL http://[<user>:<password>@]<host>:<port>")
    credential = None
    if parts.username is not None or parts.password is not None:
        user = urllib.parse.unquote(parts.username or "")
        password = urllib.parse.unquote(parts.password or "")
        credential = base64.b64encode(f"{user}:{password}".encode()).decode("ascii")
    return Proxy(parts.hostname, port, credential, variable)


def proxy_status(
    connection: socket.socket, deadline: float, clock: Callable[[], float] = time.monotonic
) -> str:
    """The status line of the proxy's answer on `connection`, read one byte at a time up to its
    blank line, `\\r\\n\\r\\n`, so that no byte of the tunnel is read with it, by `deadline`, a time
    of `clock`; refused where the answer is longer than HEADER bytes or ends before its blank line."""
    data = b""
    while not data.endswith(b"\r\n\r\n"):
        if len(data) >= HEADER:
            raise Refusal(f"the proxy's answer to the CONNECT is longer than {HEADER} bytes")
        left = deadline - clock()
        if left <= 0:
            raise TimeoutError(f"the proxy's answer did not end by its deadline, {len(data)} bytes read")
        connection.settimeout(left)
        byte = connection.recv(1)
        if not byte:
            raise Refusal(f"the proxy closed the connection before the end of its answer: {data[:200]!r}")
        data += byte
    return data.split(b"\r\n", 1)[0].decode("latin-1")


def read_reply(data: bytes, where: str) -> Reply:
    """The `Reply` in the JSON line `data`, which `where` names; refused where it is no JSON object,
    or its `path` or `stderr` is no string, or it holds an `error` that is no string."""
    value = loads(data.decode("utf-8", "replace"), where=where)
    path, error, stderr = value.get("path", ""), value.get("error"), value.get("stderr", "")
    if not isinstance(path, str) or not isinstance(stderr, str):
        raise Refusal(f"{where} holds a path or a stderr that is no string")
    if "error" in value and not isinstance(error, str):
        raise Refusal(f"{where} holds an error that is no string")
    return Reply(path, error if isinstance(error, str) else None, stderr)


def receive(
    connection: socket.socket, limit: int | None, deadline: float, clock: Callable[[], float] = time.monotonic
) -> bytes:
    """The bytes from `connection` up to its first newline or its end; where `limit` is given, it
    reads at most `limit` + 1 bytes, and returns them all when no newline comes before them. The
    whole read ends by `deadline`, a time of `clock`: each `recv` waits at most the time left, and
    TimeoutError is raised once none is left, so a client that sends a byte now and then cannot
    hold the read longer."""
    data = b""
    while b"\n" not in data and (limit is None or len(data) <= limit):
        left = deadline - clock()
        if left <= 0:
            raise TimeoutError(f"the read did not end by its deadline, {len(data)} bytes read")
        connection.settimeout(left)
        chunk = connection.recv(65536 if limit is None else limit + 1 - len(data))
        if not chunk:
            break
        data += chunk
    return data.split(b"\n", 1)[0]


type Admitted = tuple[socket.socket, dict[str, JsonValue]]


def drop(selector: selectors.BaseSelector, connection: socket.socket) -> None:
    """Unwatch a handshake socket before closing it."""
    selector.unregister(connection)
    connection.close()


def admit(connection: socket.socket, data: bytearray, token: str, ready: queue.Queue[Admitted]) -> None:
    """Transfer an authenticated socket to the serial worker or reply and close it here."""
    transferred = False
    try:
        if len(data) > LIMIT:
            reply = Reply(error=f"the request is larger than {LIMIT} bytes")
        elif (request := unlocked(bytes(data), token)) is None:
            reply = Reply(error=UNKEYED)
        else:
            try:
                ready.put_nowait((connection, request))
            except queue.Full:
                reply = Reply(error="the worktree broker is busy")
            else:
                transferred = True
                return
        send_reply(connection, reply)
    finally:
        if not transferred:
            connection.close()


type Handshake = tuple[socket.socket, bytearray, float]


def accept_handshake(
    listener: socket.socket, selector: selectors.BaseSelector, pending: dict[int, Handshake]
) -> None:
    """Accept a socket and watch it if an admission slot is free."""
    try:
        connection, _ = listener.accept()
    except BlockingIOError, ConnectionAbortedError:
        return
    if len(pending) >= ADMISSIONS:
        connection.close()
        return
    try:
        deadline = time.monotonic() + HANDSHAKE
        connection.settimeout(0)
        selector.register(connection, selectors.EVENT_READ)
        pending[connection.fileno()] = (connection, bytearray(), deadline)
    except BaseException:
        connection.close()
        raise


def frame(connection: socket.socket, data: bytearray, deadline: float) -> bool | None:
    """Read one chunk. Return True for a frame, False to close, or None to keep reading."""
    if time.monotonic() >= deadline:
        return False
    try:
        chunk = connection.recv(LIMIT + 1 - len(data))
    except BlockingIOError:
        return None
    except OSError:
        return False
    line, newline, _ = chunk.partition(b"\n")
    data.extend(line)
    if newline or not chunk or len(data) > LIMIT:
        return True
    return None


def admissions(
    listener: socket.socket, token: str, ready: queue.Queue[Admitted], stopped: threading.Event
) -> None:
    """Watch a bounded set of nonblocking handshakes, independent of the serial operation."""
    pending: dict[int, Handshake] = {}
    listener.settimeout(0)
    with selectors.DefaultSelector() as selector:
        listener_fd = listener.fileno()
        selector.register(listener, selectors.EVENT_READ)
        try:
            while not stopped.is_set():
                now = time.monotonic()
                for fd, (connection, _, deadline) in list(pending.items()):
                    if deadline <= now:
                        drop(selector, connection)
                        del pending[fd]
                next_deadline = min((entry[2] for entry in pending.values()), default=now + LOOK)
                for key, _ in selector.select(min(LOOK, next_deadline - now)):
                    if stopped.is_set():
                        return
                    if key.fd == listener_fd:
                        accept_handshake(listener, selector, pending)
                        continue
                    connection, data, deadline = pending[key.fd]
                    complete = frame(connection, data, deadline)
                    if complete is None:
                        continue
                    selector.unregister(connection)
                    del pending[key.fd]
                    if complete:
                        admit(connection, data, token, ready)
                    else:
                        connection.close()
        finally:
            for connection, _, _ in pending.values():
                connection.close()


def connections(listener: socket.socket, parent: int, profile: Path, token: str) -> None:
    """Run admitted operations serially in the main thread, checking the parent between them."""
    ready: queue.Queue[Admitted] = queue.Queue(maxsize=QUEUED)
    stopped = threading.Event()
    with ThreadPoolExecutor(max_workers=1) as executor:
        admission = executor.submit(admissions, listener, token, ready, stopped)
        try:
            while not admission.done() and os.getppid() == parent:
                try:
                    connection, request = ready.get(timeout=LOOK)
                except queue.Empty:
                    continue
                with connection:
                    if os.getppid() != parent:
                        break
                    reply = respond(request, profile)
                    connection.settimeout(LOCAL)
                    send_reply(connection, reply)
        finally:
            stopped.set()
            try:
                admission.result()
            finally:
                while not ready.empty():
                    connection, _ = ready.get_nowait()
                    connection.close()


def listen(base: Path, parent: int, settings: Path) -> None:
    """The broker: read the srt settings file `settings` (`allowed_writes`,
    `allowed_domains`), make the staging directory and profile (`staged_profile`), bind a TCP
    listener at 127.0.0.1 on a port that the system picks, and make a token of 32 random bytes.
    Then write `<base>-box.json`, the settings with `127.0.0.1:<port>` appended to
    `network.allowedDomains` and, on Linux, their `filesystem.allowRead` split off the write paths
    (`box_reads`), and last `<base>.addr`, one line `127.0.0.1:<port> <token>`, each
    with mode 600 (`private_file`), so that a reader that finds a whole line in `.addr` finds a
    broker that accepts and a settings file that srt can read. Run authenticated operations in turn
    (`connections`) while `parent` is this process's parent; then remove the files that it wrote,
    with one stderr line for each that it cannot remove, the profile and the staging directory,
    the last only where it is empty. SIGTERM and SIGHUP start the same cleanup. A `base` with an
    empty name, such as `.` or `/`, refuses before any file is made."""
    if os.getppid() != parent:
        raise Refusal(f"the parent of the broker is {os.getppid()}, not {parent}")
    value = load(settings)
    writes = allowed_writes(value, settings)
    network, domains = allowed_domains(value, settings)
    if not base.name:
        raise Refusal(f"the base {base} of the broker names no file")
    addr, box = base.with_name(f"{base.name}.addr"), base.with_name(f"{base.name}-box.json")
    stage = STAGES / str(parent)
    profile = stage.parent / f"{stage.name}.json"
    written = False
    made: list[Path] = []
    try:
        staged_profile(value, writes, stage, profile)
        written = True
        for signum in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(signum, ended)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            try:
                listener.bind(("127.0.0.1", 0))
                listener.listen()
            except OSError as err:
                raise Refusal(f"the broker cannot listen at 127.0.0.1: {err}") from None
            port = listener.getsockname()[1]
            token = secrets.token_hex(32)
            box_value = {
                **box_reads(value, writes, sys.platform),
                "network": {**network, "allowedDomains": [*domains, f"127.0.0.1:{port}"]},
            }
            private_file(box, json.dumps(box_value) + "\n")
            made.append(box)
            private_file(addr, f"127.0.0.1:{port} {token}\n")
            made.append(addr)
            connections(listener, parent, profile, token)
    finally:
        for path in made:
            try:
                path.unlink(missing_ok=True)
            except OSError as err:
                sys.stderr.write(f"worktree hook: the broker cannot remove {path}: {err}\n")
        if written:
            remove_profile(profile)
        with contextlib.suppress(OSError):
            stage.rmdir()


def allowed_domains(value: dict[str, JsonValue], settings: Path) -> tuple[dict[str, JsonValue], list[str]]:
    """The `network` object of the srt settings `value`, read from `settings`, and its
    `allowedDomains` list; refused where `network` is no object or `allowedDomains` no list of
    strings."""
    network = value.get("network")
    if isinstance(network, dict):
        domains = network.get("allowedDomains")
        if isinstance(domains, list) and all(isinstance(d, str) for d in domains):
            return network, [d for d in domains if isinstance(d, str)]
    raise Refusal(f"{settings} holds no network.allowedDomains that is a list of strings")


def private_file(path: Path, text: str) -> None:
    """Write `text` to the new file `path` with mode 600, set again after the open because a umask
    such as 0o277 narrows the mode of the open, in one `write`, opened with O_CREAT,
    O_EXCL and O_NOFOLLOW, after removing a stale regular file there; a link or any other file at
    `path` refuses with a line that names `path`, and so do an `lstat` that fails other than for a
    missing file, such as for a name too long or a parent that is no directory, and a failed write,
    after which the file that this call made is removed."""
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        mode = None
    except OSError as err:
        raise Refusal(f"the broker cannot read {path}: {err}") from None
    if mode is not None and not stat.S_ISREG(mode):
        raise Refusal(f"{path} exists and is no regular file; the broker replaces only a stale regular file")
    data = text.encode()
    try:
        if mode is not None:
            path.unlink()
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except OSError as err:
        raise Refusal(f"the broker cannot make {path}: {err}") from None
    error = None
    try:
        os.fchmod(descriptor, 0o600)
        count = os.write(descriptor, data)
        if count != len(data):
            error = f"one write wrote {count} of the {len(data)} bytes"
    except OSError as err:
        error = str(err)
    finally:
        os.close(descriptor)
    if error is not None:
        path.unlink(missing_ok=True)
        raise Refusal(f"the broker cannot write {path}: {error}")


def remove_profile(profile: Path) -> None:
    """Remove the broker's `profile`; where that fails, as for a directory at its path, write one
    stderr line instead of raising, so that an error in flight stays the error."""
    try:
        profile.unlink(missing_ok=True)
    except OSError as err:
        sys.stderr.write(f"worktree hook: the broker cannot remove its profile {profile}: {err}\n")


def allowed_writes(value: dict[str, JsonValue], settings: Path) -> list[str]:
    """The `filesystem.allowWrite` list of the srt settings `value`, read from `settings`; refused
    where `filesystem` is no object or `allowWrite` no list of strings."""
    filesystem = value.get("filesystem")
    writes = filesystem.get("allowWrite") if isinstance(filesystem, dict) else None
    if not isinstance(writes, list) or not all(isinstance(w, str) for w in writes):
        raise Refusal(f"{settings} holds no filesystem.allowWrite that is a list of strings")
    return [w for w in writes if isinstance(w, str)]


def staged_profile(
    value: dict[str, JsonValue],
    writes: list[str],
    stage: Path,
    profile: Path,
    now: Callable[[], int] = time.time_ns,
) -> None:
    """Make the staging directory `stage` with mode 700 and write `profile` with mode 600: the srt
    settings `value` with `stage` appended to `writes`, its `filesystem.allowWrite`, so that the
    boxed git can write there and otherwise only where the settings' own `filesystem.allowWrite`
    lets it; and with its `filesystem.allowRead`, where it has one, split off the staging path
    (`off_stage`), with `stage` among the entries of the split. srt on Linux binds each read path
    read-only over the write paths below it, so a read path above `stage` would leave the boxed git
    a read-only staging directory; srt on macOS reads a write path only where a read path lists it,
    so the split lists `stage` itself, and leaves out each entry that its `filesystem.denyRead`
    covers. An `allowRead` or a `denyRead` that is no list of strings refuses before anything is
    made. A link or any other
    file at `stage` refuses. A stale directory there is removed where it is empty; one that holds
    anything, such as a worktree that an earlier broker could not move back, is never deleted: it
    moves aside to `<stage>.stale-<now()>`, a path that must not exist, and one line on standard
    error names both paths. A stale `profile` is removed before the read paths are listed, so that
    it is never one of them."""
    filesystem = value.get("filesystem")
    fields = filesystem if isinstance(filesystem, dict) else {}
    reads = fields.get("allowRead")
    if "allowRead" in fields and (not isinstance(reads, list) or not all(isinstance(r, str) for r in reads)):
        raise Refusal(
            f"the broker's settings hold no filesystem.allowRead that is a list of strings: {reads!r}"
        )
    denies = read_denies(fields)
    try:
        stage.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if stage.is_symlink() or (stage.exists() and not stage.is_dir()):
            raise Refusal(
                f"{stage} is a symbolic link or no directory; the broker replaces only a stale directory"
            )
        if stage.exists() and any(stage.iterdir()):
            aside = stage.with_name(f"{stage.name}.stale-{now()}")
            if aside.exists(follow_symlinks=False):
                raise Refusal(f"{aside} exists; the broker moves the stale {stage} only to a new path")
            stage.rename(aside)
            print(
                f"worktree hook: the stale {stage} is not empty, and moves aside to {aside}", file=sys.stderr
            )
        elif stage.exists():
            stage.rmdir()
        stage.mkdir(mode=0o700)
        stage.chmod(0o700)
        profile.unlink(missing_ok=True)
        staged: dict[str, JsonValue] = {**fields, "allowWrite": [*writes, str(stage)]}
        if isinstance(reads, list):
            staged["allowRead"] = [*off_stage([r for r in reads if isinstance(r, str)], stage, denies)]
        text = json.dumps({**value, "filesystem": staged}) + "\n"
        descriptor = os.open(profile, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError as err:
        raise Refusal(
            f"the broker cannot make its staging directory {stage} and profile {profile}: {err}"
        ) from None


def off_stage(reads: list[str], stage: Path, denies: list[str]) -> list[str]:
    """`reads` split off the one path `stage` (`off_writes`), the read denies `denies` left out.
    `stage` itself is listed in its sorted place, once for each entry that splits: srt on macOS
    reads below a denied path only on the read paths, and a write path gives write but not read,
    so without the entry the boxed git cannot read back what it writes there. srt on Linux skips a
    read path at or below a write path, so the entry binds nothing read-only there."""
    return off_writes(reads, [stage], denies)


def off_writes(reads: list[str], writes: list[Path], denies: list[str]) -> list[str]:
    """`reads` with each entry that is a strict ancestor of a path of `writes`, compared by whole
    path components, replaced in its place by the entries of its directory, sorted by name, as
    absolute paths, each entry that is again a strict ancestor of one of those paths replaced in
    the same way; every other entry stays in its order. An entry of a split directory that a read
    deny inside the split read path covers (`inside`, `denied`) is left out: srt binds a read path
    at or below a denied path back over the deny, so listing it would lift a deny that the read
    path above it kept. A literal deny at or above the read path, such as the home directory, is
    the deny that the read path itself allows again, and the entries keep that allow. Each path of
    `writes` must exist, so
    that every directory above it can be listed. The paths of `writes` below a split entry are
    listed in their sorted places, unless denied. A link is listed by its name, and an entry made
    after the listing is not readable in the box."""
    split: list[str] = []
    for entry in reads:
        top = Path(entry)
        below = [w for w in writes if w != top and w.is_relative_to(top)]
        if below:
            split.extend(entries_off(top, below, inside(denies, top)))
        else:
            split.append(entry)
    return split


def inside(denies: list[str], top: Path) -> list[str]:
    """The entries of `denies` that can cover an entry below the read path `top`: each glob entry,
    one that holds `*`, `?` or `[`, and each literal entry strictly below `top`, compared by whole
    path components."""
    return [d for d in denies if is_glob(d) or (Path(d) != top and Path(d).is_relative_to(top))]


def is_glob(deny: str) -> bool:
    return any(c in deny for c in "*?[")


def entries_off(directory: Path, writes: list[Path], denies: list[str]) -> list[str]:
    """The entries of `directory`, an ancestor of each path of `writes`, sorted by name, each that
    `denies` covers left out, and each that lies above one of `writes` replaced by its own entries
    in the same way."""
    found: list[str] = []
    for child in sorted(directory.iterdir(), key=lambda p: p.name):
        if denied(child, denies):
            continue
        below = [w for w in writes if w != child and w.is_relative_to(child)]
        if below:
            found.extend(entries_off(child, below, denies))
        else:
            found.append(str(child))
    return found


def denied(path: Path, denies: list[str]) -> bool:
    """True where `path` lies at or below a literal entry of `denies`, compared by whole path
    components, or where a glob entry, one that holds `*`, `?` or `[`, matches the whole of `path`
    (`PurePath.full_match`, where `**` spans any number of components). The entries are absolute,
    as `harness install` writes them."""
    for deny in denies:
        if is_glob(deny):
            if path.full_match(deny):
                return True
        elif path.is_relative_to(deny):
            return True
    return False


def read_denies(fields: dict[str, JsonValue]) -> list[str]:
    """The `denyRead` list of the srt settings' `filesystem` object `fields`, empty where it has
    none, each entry with a trailing `/**` removed, as srt reads it before it tells a glob from a
    literal: `D/**` denies the literal `D`. Refused where it is no list of strings."""
    denies = fields.get("denyRead", [])
    if not isinstance(denies, list) or not all(isinstance(d, str) for d in denies):
        raise Refusal(
            f"the broker's settings hold no filesystem.denyRead that is a list of strings: {denies!r}"
        )
    return [d.removesuffix("/**") or "/" for d in denies if isinstance(d, str)]


def box_reads(value: dict[str, JsonValue], writes: list[str], platform: str) -> dict[str, JsonValue]:
    """The srt settings `value` for the box. Where `platform` starts with `linux` and `value` has a
    `filesystem.allowRead` list, that list is split off each path of `writes` that exists
    (`off_writes`): srt on Linux binds each read path read-only after the write paths, so a read
    path above a write path would leave the write path read-only (K230). A write path that does
    not exist binds nothing. The split leaves out each entry that `filesystem.denyRead` covers
    (`denied`), so that it lifts no deny. Elsewhere, and with no `allowRead`, `value` stays as it
    is. A directory of the split that cannot be listed, or a `denyRead` that is no list of strings,
    refuses."""
    filesystem = value.get("filesystem")
    reads = filesystem.get("allowRead") if isinstance(filesystem, dict) else None
    if not platform.startswith("linux") or not isinstance(filesystem, dict) or not isinstance(reads, list):
        return value
    present = [Path(w) for w in writes if Path(w).exists()]
    denies = read_denies(filesystem)
    try:
        split = off_writes([r for r in reads if isinstance(r, str)], present, denies)
    except OSError as err:
        raise Refusal(f"the broker cannot split the read paths of its box settings: {err}") from None
    return {**value, "filesystem": {**filesystem, "allowRead": [*split]}}


def ended(signum: int, frame: FrameType | None) -> None:
    """The SIGTERM and SIGHUP handler of the broker: exit through the cleanup of `listen`."""
    del signum, frame
    sys.exit(0)


def send_reply(connection: socket.socket, reply: Reply) -> None:
    """Send one JSON reply on a socket with its caller's blocking mode or timeout."""
    with contextlib.suppress(OSError):
        connection.sendall(reply.line())


def unlocked(data: bytes, token: str) -> dict[str, JsonValue] | None:
    """The JSON object of the request `data` without its key `broker_token`, where `data` is a JSON
    object whose `broker_token` is a string with the UTF-8 bytes of `token`, compared in constant
    time; else None. A lone surrogate, which JSON can carry, is encoded with `surrogatepass`, so
    that it compares as bytes that no token holds."""
    try:
        value = loads(data.decode("utf-8"), where="the request")
    except UnicodeDecodeError, HarnessError:
        return None
    given = value.pop("broker_token", None)
    if not isinstance(given, str) or not hmac.compare_digest(
        given.encode("utf-8", "surrogatepass"), token.encode("utf-8")
    ):
        return None
    return value


def read_request(data: bytes) -> Request:
    """The `Request` in `data`; refused where `data` is larger than LIMIT, no UTF-8 or no JSON
    object, or its `hook_event_name` is not one of EVENTS."""
    if len(data) > LIMIT:
        raise Refusal(f"the request is larger than {LIMIT} bytes")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as err:
        raise Refusal(f"the request is no UTF-8: {err}") from None
    return parsed_request(loads(text, where="the request"))


def parsed_request(payload: dict[str, JsonValue]) -> Request:
    """The `Request` of the JSON object `payload`; refused where its `hook_event_name` is not one of
    EVENTS."""
    event = payload.get("hook_event_name")
    if not isinstance(event, str) or event not in EVENTS:
        raise Refusal(f"unexpected hook_event_name {event!r}")
    return Request(event, json.dumps(payload))


def respond(data: bytes | dict[str, JsonValue], profile: Path) -> Reply:
    """The answer to the request `data`, its bytes (`read_request`) or its JSON object, whose size
    `admit` has checked (`parsed_request`): the path and stderr of this script run on it as
    `--boxed <profile>`, without AGENTBOX and AGENTBOX_BROKER, and with GIT_TERMINAL_PROMPT=0, so
    that a fetch never prompts on the frontend's terminal; or an error, also where that process
    cannot start."""
    try:
        request = read_request(data) if isinstance(data, bytes) else parsed_request(data)
    except (Refusal, HarnessError) as err:
        return Reply(error=str(err))
    env = {k: v for k, v in os.environ.items() if k not in ("AGENTBOX", BROKER)} | {
        "GIT_TERMINAL_PROMPT": "0"
    }
    try:
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).absolute()), "--boxed", str(profile)],
            input=request.text,
            capture_output=True,
            text=True,
            env=env,
            check=False,
            timeout=WORK,
        )
    except subprocess.TimeoutExpired:
        return Reply(error=f"the {request.event} took more than {WORK} s")
    except OSError as err:
        return Reply(error=f"the {request.event} cannot start {sys.executable}: {err}")
    if proc.returncode != 0:
        return Reply(error=f"the {request.event} exited {proc.returncode}", stderr=proc.stderr)
    return Reply(path=proc.stdout.strip(), stderr=proc.stderr)


USAGE = (
    "usage: worktree.py [add <name> | remove <path> | sweep [--apply] | "
    "--listen <base> --parent <pid> --settings <file> | "
    "--boxed <profile>]"
)


def command_payload(args: Sequence[str]) -> dict[str, JsonValue] | None:
    """The payload of `add <name>`, a WorktreeCreate with the working directory as its `cwd`, or of
    `remove <path>`, a WorktreeRemove with `path` placed against the working directory; None for
    any other arguments. A working directory that no longer exists refuses."""
    match list(args):
        case ["add", name]:
            return {"hook_event_name": "WorktreeCreate", "cwd": str(working_directory()), "name": name}
        case ["remove", where]:
            return {"hook_event_name": "WorktreeRemove", "worktree_path": str(working_directory() / where)}
        case _:
            return None


def working_directory() -> Path:
    """The working directory; refused where it no longer exists."""
    try:
        return Path.cwd()
    except FileNotFoundError:
        raise Refusal("the working directory does not exist") from None


def sweep_apply(args: Sequence[str]) -> bool:
    """Whether `sweep [--apply]` holds `--apply`."""
    match list(args):
        case ["sweep"]:
            return False
        case ["sweep", "--apply"]:
            return True
        case _:
            raise Refusal(USAGE)


def listen_arguments(args: Sequence[str]) -> tuple[Path, int, Path]:
    """The base path, the parent's process ID and the settings file of `--listen <base> --parent
    <pid> --settings <file>`; refused with USAGE for any other arguments."""
    match list(args):
        case ["--listen", path, "--parent", parent, "--settings", settings] if (
            parent.isascii() and parent.isdigit()
        ):
            return Path(path), int(parent), Path(settings)
        case _:
            raise Refusal(USAGE)


def boxed_profile(args: Sequence[str]) -> Path | None:
    """The profile of `--boxed <profile>`, or None for no arguments; refused where SRT is no
    executable file, links followed, since every git of a boxed child runs in it."""
    match list(args):
        case []:
            return None
        case ["--boxed", profile]:
            if not SRT.is_file() or not os.access(SRT, os.X_OK):
                raise Refusal(f"{SRT} is not an executable file; a boxed child runs every git in srt")
            return Path(profile)
        case _:
            raise Refusal(USAGE)


def main(args: Sequence[str] = ()) -> int:
    """`handle` with `args`, with SIGTERM and SIGHUP handlers (`interrupted`) that raise SystemExit,
    so that `run_git` stops the process group of a running git before the hook ends; git runs in a
    session of its own, which a signal to the hook's group does not reach. The handlers that were
    in place before are restored. SIGINT keeps Python's KeyboardInterrupt, which `run_git` treats
    the same way."""
    previous = {signum: signal.getsignal(signum) for signum in (signal.SIGTERM, signal.SIGHUP)}
    for signum in previous:
        signal.signal(signum, interrupted)
    try:
        return handle(args)
    finally:
        for signum, handler in previous.items():
            if handler is not None:
                signal.signal(signum, handler)


def interrupted(signum: int, frame: FrameType | None) -> None:
    """The SIGTERM and SIGHUP handler of the hook: set both signals to `ignored` from here on, so
    that a second one does not end the group stop of `run_git` before its SIGKILL, and raise
    SystemExit with status 128 + `signum`. A handler of Python, unlike SIG_IGN, is reset to the
    default by `exec`, so a git that the hook starts after the signal ends on a SIGTERM or SIGHUP.
    `main` restores the handlers of before."""
    del frame
    for each in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(each, ignored)
    raise SystemExit(128 + signum)


def ignored(signum: int, frame: FrameType | None) -> None:
    """The handler that `interrupted` installs: it does nothing."""
    del signum, frame


def dispatch(payload: dict[str, JsonValue], profile: Path | None) -> None:
    """Run the create or the remove of `payload`: through the broker under AGENTBOX (`ask`), else
    here, with the `profile` of a boxed child; refused for another `hook_event_name`."""
    event = payload.get("hook_event_name")
    if "AGENTBOX" in os.environ:
        ask(payload, created=event == "WorktreeCreate")
    elif event == "WorktreeCreate":
        print(create(payload, profile))
    elif event == "WorktreeRemove":
        remove(payload, profile)
    else:
        raise Refusal(f"unexpected hook_event_name {event!r}")


def handle(args: Sequence[str]) -> int:
    """Serve as the broker; run the sweep; or run the create or the remove of `add <name>` or
    `remove <path>`, or of the hook input on stdin: 0, the sweep's dry run 1, or 1 with one
    `worktree hook:` line for a refusal or a git past its timeout."""
    try:
        if args and args[0] == "--listen":
            listen(*listen_arguments(args))
            return 0
        if args and args[0] == "sweep":
            return sweep(apply=sweep_apply(args))
        payload = command_payload(args)
        profile = None
        if payload is None:
            profile = boxed_profile(args)
            payload = loads(sys.stdin.read(), where="hook input")
        dispatch(payload, profile)
    except (Refusal, HarnessError) as err:
        sys.stderr.write(f"worktree hook: {err}\n")
        return 1
    except subprocess.TimeoutExpired as err:
        sys.stderr.write(f"worktree hook: `{' '.join(map(str, err.cmd))}` took more than {err.timeout} s\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
