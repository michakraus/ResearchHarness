#!/usr/bin/env python3
"""Run the case battery for the hooks in this directory, one subprocess call per case.

Each case is checked on its own and printed on its own line, so a passing total cannot
hide a case that went the wrong way. Exit status is 1 when any case is wrong.

    ./probe.py [GROUP ...]

With no argument it runs every group of GROUPS; with names, only those groups. Each run
builds its own fixture.

A case gives a hook a payload and compares its answer: exit 2 refuses the call, exit 0
lets it through or answers with a JSON decision. The group `commands` runs the guard
package on each Claude Code record of `tests/guard/corpus.jsonl` and on its edges, the group
`mib` on commands of 1 MiB, the group `antigravity` on each Antigravity record, and the
groups `omp` and `opencode` on each record of their frontend, through its plugin; the guard fails
closed, so a payload it cannot read is refused.

The hooks run against a fixture `HOME`, never the real one, so the cases mean the same on
every machine and in CI. Each Python hook runs with this interpreter, `sys.executable`, not
with its shebang, and each call has a timeout. Each fixture home in which the guard of Claude
Code, OpenCode or oh-my-pi runs holds a `.ssh` that the guard cannot list, as under `agentbox`,
so that its launcher check passes there; only the cases of the launcher check add homes whose
`.ssh` it can list.
"""

import ast
import base64
import contextlib
import errno
import getpass
import importlib.util
import io
import json
import math
import os
import pathlib
import pwd
import re
import runpy
import select
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import types
from collections.abc import Callable
from dataclasses import replace
from typing import Any, NamedTuple, TextIO, cast
from unittest import mock

HOOKS = os.path.dirname(os.path.abspath(__file__)) + "/"

# The fixture: one temporary directory per run, removed on exit, also after a failure. The
# hooks get it as `HOME` with exactly two leading slashes. The guard's write check exempts
# every path whose text begins with `/tmp/`, `/var/folders/` or `$TMPDIR` as a scratch root,
# and so a fixture `HOME` spelt there with one slash; a leading `//` is kept as text, so the
# check sees the fixture `HOME` as it sees a real one. macOS and Linux resolve `//` as `/`.
# `HOME` is one level below the temporary directory, so its parent is that directory and never
# `/tmp` itself, which holds the scratch paths of the rm cases.
FIXTURE = tempfile.TemporaryDirectory(prefix="harness-probe-")
HOME = "/" + FIXTURE.name + "/home"
R = HOME + "/Research"
WT = R + "/.worktrees/Foo-bar"
PKG = R + "/Packages/Example"
# The working directory of the cases: a git work tree of the fixture, whose `.gitignore` ignores
# `__pycache__/`, never this checkout. A checkout below `/tmp/` or `$TMPDIR` is scratch to the
# guard's write check, which would then let every write of the cases through.
TOOL = R + "/Harness"
CWD = TOOL + "/hooks/"
# The working directories of the records whose globs the path list expands against the file
# system: GLOB_FULL holds a `.env`, a `server.key`, an `id_rsa` and a directory `secrets/`, which
# the deny lists cover, and `7/a` and `a.py`, and GLOB_CLEAN a `.bashrc`, an `a.py` and `sub/b.py`,
# which they do not. GLOB_KEYS holds a `server.key` and a `sub/server.key`, and GLOB_LINK an `a.py`
# and two links to GLOB_KEYS, `l` and `m`. `fixture` makes all four; `@@GLOBFULL@@`, `@@GLOBCLEAN@@`,
# `@@GLOBKEYS@@` and `@@GLOBLINK@@` stand for them in the corpus, and `@@FIXTURE@@/missing` for a
# working directory that does not exist.
GLOB_FULL = FIXTURE.name + "/glob-full"
GLOB_CLEAN = FIXTURE.name + "/glob-clean"
GLOB_KEYS = FIXTURE.name + "/glob-keys"
GLOB_LINK = FIXTURE.name + "/glob-link"
# No `GIT_*` variable of the caller: a `GIT_DIR`, as git exports it to a hook, would send the
# fixture's git commands and the hooks' to the caller's repository. No `RESEARCH_HARNESS_PROFILE`
# either: the guard would read the caller's profile in place of the fixture home's.
CLEAN = {
    k: v
    for k, v in os.environ.items()
    if not k.startswith("GIT_") and k not in ("RESEARCH_HARNESS_PROFILE", "AGENTBOX", "AGENTBOX_BROKER")
}
# The global git configuration of every hook, in place of the caller's `~/.gitconfig` and
# `$XDG_CONFIG_HOME/git/config`: it names OWN_EMAIL, the address that the web check refuses.
OWN_EMAIL = "probe-user@example.org"
GIT_CONFIG = FIXTURE.name + "/gitconfig"
pathlib.Path(GIT_CONFIG).write_text(f"[user]\n\temail = {OWN_EMAIL}\n", encoding="utf-8")
CLEAN["GIT_CONFIG_GLOBAL"] = GIT_CONFIG
# Kaimon's cache, whose `sock/` the Kaimon check reads: the gate file of each key of LIVE_GATES
# names this process, which runs for the whole run, and that of STALE_GATE a process that has
# ended, as a session that died leaves it. The gate files of UNREAD_GATES name no process: one
# holds a `pid` that is no integer, the other no JSON.
KAIMON_CACHE = FIXTURE.name + "/kaimon"
LIVE_GATES = ("a1b2c3d4", "abcd1234")
STALE_GATE = "deadbeef"
UNREAD_GATES = {"c0ffee00": '{"pid": "4892"}', "badf00d0": "not json"}


def ended_pid() -> int:
    """The process id of a process that has ended."""
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait(timeout=60)
    return child.pid


def gate_files() -> None:
    """Write the gate file of each key of LIVE_GATES and STALE_GATE below KAIMON_CACHE."""
    sock = pathlib.Path(KAIMON_CACHE, "sock")
    sock.mkdir(parents=True)
    for key, pid in (*((key, os.getpid()) for key in LIVE_GATES), (STALE_GATE, ended_pid())):
        sid = f"{key}-0000-5000-8000-000000000000"
        sock.joinpath(f"{sid}.json").write_text(json.dumps({"session_id": sid, "pid": pid}), encoding="utf-8")
        sock.joinpath(f"{sid}.sock").touch()
    for key, text in UNREAD_GATES.items():
        sock.joinpath(f"{key}-0000-5000-8000-000000000000.json").write_text(text, encoding="utf-8")


gate_files()
CLEAN["KAIMON_CACHE_DIR"] = KAIMON_CACHE
# Three more Kaimon caches: one with no `sock/`, one with an empty `sock/`, and one whose two live
# gates share the key of their first 8 characters, TWIN_GATE.
NO_GATES = FIXTURE.name + "/kaimon-no-sock"
pathlib.Path(NO_GATES).mkdir()
EMPTY_GATES = FIXTURE.name + "/kaimon-empty"
pathlib.Path(EMPTY_GATES, "sock").mkdir(parents=True)
TWIN_CACHE = FIXTURE.name + "/kaimon-twins"
TWIN_GATE = "a1b2c3d4"
for twin in ("0001", "0002"):
    twin_sid = f"{TWIN_GATE}-0000-5000-8000-00000000{twin}"
    twin_file = pathlib.Path(TWIN_CACHE, "sock", f"{twin_sid}.json")
    twin_file.parent.mkdir(parents=True, exist_ok=True)
    twin_file.write_text(json.dumps({"session_id": twin_sid, "pid": os.getpid()}), encoding="utf-8")
# A Kaimon cache of eight live gates, MANY_GATES, whose keys a set under the hash seed 0 does not
# hold in sorted order, so that a refusal that lists them unsorted fails its case on every run.
MANY_CACHE = FIXTURE.name + "/kaimon-many"
MANY_GATES = ("0a1b2c3d", "1b2c3d4e", "2c3d4e5f", "3d4e5f60", "4e5f6071", "5f607182", "60718293", "718293a4")
for many in MANY_GATES:
    many_sid = f"{many}-0000-5000-8000-000000000000"
    many_file = pathlib.Path(MANY_CACHE, "sock", f"{many_sid}.json")
    many_file.parent.mkdir(parents=True, exist_ok=True)
    many_file.write_text(json.dumps({"session_id": many_sid, "pid": os.getpid()}), encoding="utf-8")
# A Kaimon cache of gates whose `machine` names a PID namespace, each with the `pid` of a process
# that has ended: FRESH_GATE and AGED_GATE in a namespace that is not the probe's, as Kaimon leaves
# them under `agentbox`, and, where `/proc` gives the probe's own namespace, OWN_NS_GATE in it,
# which the `pid` test still decides. The cases give each file its age in NS_AGES just before the
# guard runs.
NS_CACHE = FIXTURE.name + "/kaimon-namespaces"
FRESH_GATE, AGED_GATE, OWN_NS_GATE = "f0e1d2c3", "a9b8c7d6", "0e0e0e0e"
OWN_NS = str(pathlib.Path("/proc/self/ns/pid").readlink()) if pathlib.Path("/proc/self/ns").is_dir() else None
NS_AGES = {FRESH_GATE: 0, AGED_GATE: 120, **({OWN_NS_GATE: 0} if OWN_NS else {})}
for ns_key in NS_AGES:
    ns_sid = f"{ns_key}-0000-5000-8000-000000000000"
    ns_file = pathlib.Path(NS_CACHE, "sock", f"{ns_sid}.json")
    ns_file.parent.mkdir(parents=True, exist_ok=True)
    namespace = OWN_NS if ns_key == OWN_NS_GATE else "pid:[1]"
    ns_gate = {"session_id": ns_sid, "pid": ended_pid(), "machine": f"Linux:0123abcd:{namespace}"}
    ns_file.write_text(json.dumps(ns_gate), encoding="utf-8")
ENV = {**CLEAN, "HOME": HOME}
# The `.ssh` of each fixture home in which a guard case of Claude Code, OpenCode or oh-my-pi runs: a
# directory with mode 000, which the guard cannot list, as under `agentbox`, whose sandbox denies
# `~/.ssh`. On macOS the guard refuses every call of those frontends when it can list `~/.ssh`
# (`guard/launcher.py`). `main` gives each one mode 700 again before it removes the fixture, so that
# the removal need not go through a directory that it cannot list.
CLOSED_SSH: list[pathlib.Path] = []
# The launcher check answers on macOS alone; on another platform it passes every call, so there each
# case of the launcher that runs the guard in a process of its own expects the decision of the corpus.
MAC = sys.platform == "darwin"
# A text of the launcher check's refusal of a session whose `~/.ssh` the guard can list, and one of
# its refusal when the listing fails with another error than `PermissionError`.
LAUNCHER_OUTSIDE = "runs outside `agentbox`, with `~/.ssh` readable"
LAUNCHER_UNKNOWN = "cannot tell whether a sandbox holds"
# The variables of the caller's session that the launcher check reads; each launcher case that runs
# the guard in a process of its own removes them and sets its own.
LAUNCHER_ENV = ("CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CONFIG_DIR")
# The `enabled` of `sandbox_settings` that makes the settings file a named pipe, whose read blocks.
FIFO = object()


def closed_ssh(home: str | pathlib.Path) -> None:
    """Make `<home>/.ssh` with mode 000, and record it in CLOSED_SSH."""
    ssh = pathlib.Path(home, ".ssh")
    ssh.mkdir()
    CLOSED_SSH.append(ssh)
    ssh.chmod(0o000)


def sandbox_settings(directory: pathlib.Path, enabled: object) -> None:
    """Make the directory `directory` with a `settings.json` whose `sandbox.enabled` is `enabled`, or
    none for None; a bytes `enabled` is the file's whole content, and FIFO a named pipe in its place."""
    directory.mkdir(parents=True, exist_ok=True)
    if enabled is FIFO:
        os.mkfifo(directory / "settings.json")
    elif enabled is not None:
        data = (
            enabled
            if isinstance(enabled, bytes)
            else json.dumps({"sandbox": {"enabled": enabled}}).encode("utf-8")
        )
        (directory / "settings.json").write_bytes(data)


def launcher_home(home: str | pathlib.Path, *, ssh: bool = True, enabled: object = None) -> str:
    """Give the fixture home `home` a readable `.ssh` unless `ssh` is false, and a
    `.claude/settings.json` as `sandbox_settings` writes it for `enabled`. Return the home spelt with
    two leading slashes, as HOME is."""
    path = pathlib.Path(home)
    path.mkdir(exist_ok=True)
    if ssh:
        (path / ".ssh").mkdir(exist_ok=True)
        (path / ".ssh").chmod(0o700)
    if enabled is not None:
        sandbox_settings(path / ".claude", enabled)
    return "/" + str(path)


def claudex_home(
    home: str | pathlib.Path, *, enabled: object = None, directory: str = ".config/claudex"
) -> str:
    """Make the directory `<home>/<directory>`, `claudex`'s `CLAUDE_CONFIG_DIR` by default, with a
    `settings.json` as `sandbox_settings` writes it for `enabled`. Return the directory spelt as `home`
    is, with its two leading slashes where `launcher_home` gave it."""
    path = pathlib.Path(home, directory)
    sandbox_settings(path, enabled)
    return str(path)


# The profile of each fixture home, whose `org` list the `gh api` check reads: an own organisation
# and an own account. The merge check also reads its `gitlab_org` list. A record's `profile` names
# another file in place of it, through `RESEARCH_HARNESS_PROFILE`: one of PROFILES below the
# fixture's `profiles/`, or a missing one.
OWN_PROFILE = 'org = ["own-org", "own-user"]\ngitlab_org = ["git.example.org/own-group"]\n'
PROFILES = {
    "not-toml.toml": b"org = [\n",
    "not-utf8.toml": b'org = ["own-org"] # \xff\n',
    "no-org.toml": b'leak = ["x"]\n',
    "org-text.toml": b'org = "own-org"\n',
    "org-mixed.toml": b'org = ["own-org", 1]\n',
    "other.toml": b'org = ["other-org"]\n',
    "dotted.toml": b'org = ["own.org"]\n',
}
# A fake token of each form that the token check reads, by its placeholder `@@<NAME>@@` in the corpus.
# Each is joined here at run time, so that no file of the repository holds one for gitleaks to find.
# GHP is the GitHub classic form, GHO, GHU, GHS and GHR the other kinds of its prefix `gh[pousr]_`,
# PAT the fine-grained form and PAT_ENCODED it percent-encoded, GLPAT GitLab's form and SK the form
# of the `sk-` keys, each with the shortest body of its form, and a body with each `_` or `-` that
# the form allows; `_SHORT` names the same token one character short, and GHP_UPPER the classic
# form with an upper-case prefix.
GHP_BODY = "0123456789abcdefghijKLMNOPQRSTUVWXYZ"
PAT_BODY = GHP_BODY[:10] + "_" + GHP_BODY[10:21]
GLPAT_BODY = GHP_BODY[:9] + "-_" + GHP_BODY[9:18]
SK_BODY = "ant-api03_" + GHP_BODY[:10]
TOKENS = {
    "GHP": "gh" + "p_" + GHP_BODY,
    "GHP_SHORT": "gh" + "p_" + GHP_BODY[:-1],
    "GHP_UPPER": "GH" + "P_" + GHP_BODY,
    **{f"GH{kind.upper()}": "gh" + kind + "_" + GHP_BODY for kind in "ousr"},
    "PAT": "github" + "_pat_" + PAT_BODY,
    "PAT_SHORT": "github" + "_pat_" + PAT_BODY[:-1],
    "PAT_ENCODED": "github" + "%5Fpat%5F" + PAT_BODY,
    "GLPAT": "glpat" + "-" + GLPAT_BODY,
    "GLPAT_SHORT": "glpat" + "-" + GLPAT_BODY[:-1],
    "SK": "s" + "k-" + SK_BODY,
    "SK_SHORT": "s" + "k-" + SK_BODY[:-1],
}
# The query files of the `gh api graphql` records, below the fixture's `gh/`.
GH_QUERIES = {
    "read.graphql": b"# no mutation is named but in this comment\nquery { viewer { login } }\n",
    "merge.graphql": b'mutation { mergePullRequest(input: {pullRequestId: "P"}) { clientMutationId } }\n',
    "resolve.graphql": b'mutation { resolveReviewThread(input: {threadId: "T"}) { thread { id } } }\n',
    "quote-comment.graphql": b'# a " in a comment\nmutation { mergePullRequest(input: {pullRequestId: "P"}) { clientMutationId } }\n',
    "not-utf8.graphql": b"query { viewer { login } } # \xff\n",
    "reply.json": b'{"query": "mutation($t: ID!, $b: String!) { addPullRequestReviewThreadReply(input: '
    b'{pullRequestReviewThreadId: $t, body: $b}) { comment { id } } }", "variables": {"t": "T", "b": "x"}}\n',
    "merge.json": b'{"query": "mutation { mergePullRequest(input: {pullRequestId: \\"P\\"}) { clientMutationId } }"}\n',
    "no-query.json": b'{"variables": {"t": "T"}}\n',
    "not-json.json": b"query { viewer { login } }\n",
    "pull-text.json": b'{"title": "t", "body": "b"}\n',
    "pull-state.json": b'{"body": "b", "state": "closed"}\n',
    "pull-empty.json": b"{}\n",
}
q = shlex.quote  # a fixture path spliced into a command, for a `$TMPDIR` with a space
TIMEOUT = 30  # seconds per hook call; a timeout is a wrong case
MIB = 1024 * 1024  # bytes: the largest command that the guard decides by its checks
# seconds: a guard call on a command of 1 MiB that runs longer has hung. Its decision and its count
# of work decide each case of such a command; this limit only stops a hang, far above the seconds
# that a loaded runner takes.
MIB_HANG = 120
# stat and lstat calls of a payload beside those for the distinct names of its words: the walk of
# its working directory, the roots of the checks, the `.git` above a write. 62 for the first two
# counted `cd` payloads, 180 for the third and at most 74 for the payloads that resolve operands and
# `git init` targets, on macOS with the fixture below `/tmp/<one name>/`; the margin holds a fixture
# below a deeper `$TMPDIR`. Also the bound of the steps of a walk beside those of the distinct names.
WALK_READS = 400

WORKTREE = HOOKS + "worktree.py"
# The variables that send `worktree.py` to its broker. Every case of the hook runs without them,
# also where the caller runs under `agentbox`, unless the case sets them itself.
AGENTBOX_VARS = ("AGENTBOX", "AGENTBOX_BROKER", "AGENTBOX_BROKER_TOKEN")
WORKTREE_ENV = {k: v for k, v in ENV.items() if k not in AGENTBOX_VARS}

# The guard package, run as the settings template runs it, on the differential corpus that holds
# the cases of the hook scripts whose checks it holds. Each record is one JSON object per line:
# `stdin` (an object, sent as its JSON text, or a string, sent as it is) and `decision`, the guard's
# expected decision; a placeholder `@@<NAME>@@` in a string stands for the fixture's value of NAME.
# A record of any frontend may hold `profile`, the path that `RESEARCH_HARNESS_PROFILE` names for its
# call; without it, the guard reads OWN_PROFILE in the fixture home.
# A record with `"frontend": "antigravity"` is an Antigravity call instead: `tool`, `args`, an
# optional `workspace`, Antigravity's `decision` and the `bypass` of its `overwrite`, and `differs`,
# the reason, where the removed Antigravity hook answered otherwise; `@@AGYHOME@@` stands for the
# fixture home of the Antigravity cases. The records of oh-my-pi and OpenCode are described above
# OMP_DRIVER.
GUARD = HOOKS + "guard"
SCRATCH = R + "/.scratch"
# A work tree of the fixture in a worktree zone, whose `.gitignore` ignores `*.log`, with the
# directories `a` and `d1/…/d40` and a link `loop` to itself: the working directory of the commands
# of 1 MiB that walk `cd` words and write files that git ignores.
LOGS = str(pathlib.PurePosixPath(R, ".worktrees", "Logs"))
DEEP = str(pathlib.PurePosixPath(LOGS, *(f"d{i}" for i in range(1, 41))))
# A directory 13 names below the fixture's directory, in no work tree: the working directory of a
# `git init` whose work tree check climbs to `/`.
OUTSIDE = str(pathlib.PurePosixPath(FIXTURE.name, "outside", *(f"o{i}" for i in range(1, 13))))
# A directory whose `.git` is a link to a name that does not exist.
DANGLING = HOME + "/dangling"
# The work tree of the `--no-verify` push cases, `@@PUSHED@@` in the corpus, with the bare remote
# `origin` at PUSHED_REMOTE: `main` holds `src/A.jl` and `src/B.jl`; `maint` adds
# `.github/workflows/CI.yml`, `.githooks/pre-commit` and `codecov.yml` and then merges a later
# `main`; `code` branches from `maint` and adds `src/C.jl`. All three are pushed, so `origin`
# already holds the code commit on `code`. The work tree is on `maint`, whose upstream is
# `origin/maint`.
PUSHED = R + "/Packages/Pushed"
PUSHED_REMOTE = FIXTURE.name + "/pushed.git"
MIRRORED = R + "/Packages/Mirrored"
FOLLOW_TAGS = R + "/Packages/FollowTags"
# The body files of the `gh pr create` cases, `@@BODIES@@/<name>` in the corpus, by name.
BODIES = FIXTURE.name + "/bodies"
BODY_FILES = {
    "clean.md": "## Summary\n\nRelates to #12. See `docs/src/guard.md`.\n",
    "users.md": "Run /Users/me/Research/x.jl first.\n",
    "home.md": "The notes are in ~/Research/Tasks/notes.md.\n",
    "tasks.md": "Plan: Tasks/checks.md, part 3.\n",
    "fixes.md": "This PR fixes #12.\n",
    "closes-colon.md": "Closes: #7\n",
    "resolved-other.md": "Resolved owner/repo#3 too.\n",
    "marked.md": "Closes #7\n\n<!-- pr-text: allow closing keyword -->\n",
    "marked-paths.md": "Edit ~/.claude/settings.json.\n<!-- pr-text: allow local paths -->\n",
    "wrong-marker.md": "Closes #7\n<!-- pr-text: allow local paths -->\n",
    "prefix.md": "prefixes #3 and hotfix #4 are no keywords; MyTasks/x and a.~/b are no paths.\n",
}

# `worktree.py` is not a `PreToolUse` hook: it fails closed, so every case here expects 1. Its git
# work runs in `worktree_git_cases`, on a fixture of its own below the fixture directory.
WORKTREE_CASES = [
    "not json at all",
    "[1]",
    '{"hook_event_name":"Other"}',
    '{"hook_event_name":"WorktreeCreate","cwd":"/","name":"x"}',
    '{"hook_event_name":"WorktreeCreate","cwd":"/nonexistent","name":"x"}',
    '{"hook_event_name":"WorktreeCreate","cwd":"' + CWD + '","name":"a/../b"}',
    '{"hook_event_name":"WorktreeCreate","cwd":"' + CWD + '","name":""}',
    '{"hook_event_name":"WorktreeRemove","worktree_path":"' + CWD + '"}',
    '{"hook_event_name":"WorktreeRemove","worktree_path":"/nonexistent/.worktrees/x"}',
]

# `worktree.py`'s manifest test, called as a function: (version, `[compat]` entry, inside or not).
COMPAT_CASES = [
    ("0.3.5", "0.4", False),
    ("0.4.2", "0.4", True),
    ("0.5.0", "0.4", False),
    ("1.9.0", "1.2", True),
    ("2.0.0", "1.2", False),
    ("1.1.9", "1.2", False),
    ("0.0.3", "0.0.3", True),
    ("0.0.4", "0.0.3", False),
    ("0.9.0", "0", True),
    ("1.0.0", "0", False),
    ("1.2.9", "~1.2", True),
    ("1.3.0", "~1.2", False),
    ("0.0.3", "~0.0.3", True),
    ("0.0.4", "~0.0.3", False),
    ("1.2.3", "=1.2.3", True),
    ("1.2.4", "=1.2.3", False),
    ("1.2.0", "=1.2", True),
    ("1.2.1", "=1.2", False),
    ("1.0.0", "=1", True),
    ("1.0.1", "=1", False),
    ("5.0.0", ">= 1.2", True),
    ("1.1.0", "≥ 1.2", False),
    ("1.9.9", "< 2", True),
    ("2.0.0", "< 2", False),
    ("2.3.7", "1.2 - 2.3", True),
    ("2.4.0", "1.2 - 2.3", False),
    ("0.3.1", "0.3, 0.4", True),
    ("0.4.1", "0.3, 0.4", True),
    ("0.5.0", "0.3, 0.4", False),
    ("1.2.3", "<= 2", None),
    ("1.2.3", "1.x", None),
]
# (manifest deps as {name: version or None}, the project's `[deps]` and `[compat]`, copied or not)
MANIFEST_CASES = [
    ({"A": "0.4.1", "B": None}, ["A", "B"], {"A": "0.4"}, True),
    ({"A": "0.3.0", "B": None}, ["A", "B"], {"A": "0.4"}, False),
    ({"A": "0.4.1"}, ["A", "C"], {"A": "0.4"}, False),
    ({"A": "0.4.1"}, ["A"], {"A": "<= 1"}, False),
    ({"A": "0.4.1"}, ["A"], {"julia": "1.11"}, True),
    ({"A": "1.\u00b2"}, ["A"], {"A": "1"}, False),
]


def own_profile(home: str) -> None:
    """Write OWN_PROFILE as the profile of the fixture home `home`."""
    config = pathlib.Path(home, ".config", "research-harness")
    config.mkdir(parents=True, exist_ok=True)
    (config / "profile.toml").write_text(OWN_PROFILE, encoding="utf-8")


def profile_env(record: dict[str, Any]) -> dict[str, str]:
    """The variables of a corpus record: its `env` object, and `RESEARCH_HARNESS_PROFILE` where it
    names a `profile`."""
    env = {str(k): str(v) for k, v in record.get("env", {}).items()}
    return env | ({"RESEARCH_HARNESS_PROFILE": str(record["profile"])} if "profile" in record else {})


def load_module(name: str, path: str) -> types.ModuleType:
    """The Python file `path`, loaded as the module `name`."""
    spec = importlib.util.spec_from_file_location(name, path)
    # A path that ends in `.py` always gets a spec with a source loader.
    if spec is None or spec.loader is None:
        raise ImportError(f"{path} gives no module spec")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def manifest_cases():
    """Manifest compatibility and copying, and the hook timeout: (cases, wrong)."""
    hook = load_module("worktree_hook", WORKTREE)
    seed = load_module("worktree_manifest_probe", HOOKS + "worktree_manifest.py")
    total = wrong = 0
    for version, entry, expected in COMPAT_CASES:
        ranges = seed.compat_ranges(entry)
        v = seed.parse_version(version)
        got = None if ranges is None else any(lo <= v < hi for lo, hi in ranges)
        total, wrong = total + 1, wrong + (got != expected)
        print(
            f"{'ok ' if got == expected else 'BAD'} exp {expected} got {got}  [worktree ]  {version} in [compat] {entry!r}"
        )
    for bad in ("1.\u00b2", "\u0661.0"):
        v = seed.parse_version(bad)
        total, wrong = total + 1, wrong + (v is not None)
        print(f"{'ok ' if v is None else 'BAD'} exp None got {v}  [worktree ]  parse_version({bad!r})")
    for k, (deps, names, compat, expected) in enumerate(MANIFEST_CASES):
        repo, wt = (
            os.path.join(FIXTURE.name, f"manifest-{k}", "repo"),
            os.path.join(FIXTURE.name, f"manifest-{k}", "wt"),
        )
        os.makedirs(repo)
        os.makedirs(wt)
        with open(os.path.join(repo, "Manifest.toml"), "w") as f:
            f.write('julia_version = "1.13.0"\nmanifest_format = "2.0"\n')
            for name, version in deps.items():
                f.write(
                    f'\n[[deps.{name}]]\nuuid = "{k}-{name}"\n'
                    + (f'version = "{version}"\n' if version else "")
                )
        with open(os.path.join(wt, "Project.toml"), "w") as f:
            f.write(
                'name = "P"\n\n[deps]\n'
                + "".join(f'{n} = "{k}-{n}"\n' for n in names)
                + "\n[compat]\n"
                + "".join(f'{n} = "{c}"\n' for n, c in compat.items())
            )
        hook.copy_manifest(hook.Path(repo), hook.Path(wt))
        got = os.path.exists(os.path.join(wt, "Manifest.toml"))
        total, wrong = total + 1, wrong + (got != expected)
        print(
            f"{'ok ' if got == expected else 'BAD'} exp {expected} got {got}  [worktree ]  manifest {deps} for {names} {compat}"
        )
    # A mismatched UUID between Project.toml and Manifest.toml is refused, while a multi-entry
    # manifest selects the entry matching the project's UUID (case-insensitively on string UUIDs,
    # never coercing non-string manifest UUIDs).
    mismatch_why = seed.manifest_fits(
        {"deps": {"Foo": "1111"}, "compat": {"Foo": "1"}},
        {"manifest_format": "2.0", "deps": {"Foo": [{"uuid": "2222", "version": "1.0.0"}]}},
    )
    ok = mismatch_why is not None and "UUID" in mismatch_why
    total, wrong = total + 1, wrong + (not ok)
    print(f"{'ok ' if ok else 'BAD'} [worktree ] mismatched UUID refused: {mismatch_why!r}")
    mixed_case_ok = seed.manifest_fits(
        {"deps": {"Foo": "AaBbCcDd"}, "compat": {"Foo": "1"}},
        {"manifest_format": "2.0", "deps": {"Foo": [{"uuid": "aAbBcCdD", "version": "1.0.0"}]}},
    )
    ok = mixed_case_ok is None
    total, wrong = total + 1, wrong + (not ok)
    print(
        f"{'ok ' if ok else 'BAD'} [worktree ] mixed-case UUID matches case-insensitively: {mixed_case_ok!r}"
    )
    non_str_mismatch = seed.manifest_fits(
        {"deps": {"Foo": "1111"}, "compat": {"Foo": "1"}},
        {
            "manifest_format": "2.0",
            "deps": {"Foo": [{"uuid": 1111, "version": "1.0.0"}, {"uuid": "2222", "version": "1.0.0"}]},
        },
    )
    ok = non_str_mismatch is not None and "UUID" in non_str_mismatch
    total, wrong = total + 1, wrong + (not ok)
    print(
        f"{'ok ' if ok else 'BAD'} [worktree ] non-string manifest UUID "
        f"does not coerce to match: {non_str_mismatch!r}"
    )
    non_str_skip = seed.manifest_fits(
        {"deps": {"Foo": "1111"}, "compat": {"Foo": "1"}},
        {
            "manifest_format": "2.0",
            "deps": {"Foo": [{"uuid": 1111, "version": "9.0.0"}, {"uuid": "1111", "version": "1.0.0"}]},
        },
    )
    ok = non_str_skip is None
    total, wrong = total + 1, wrong + (not ok)
    print(
        f"{'ok ' if ok else 'BAD'} [worktree ] non-string manifest UUID "
        f"skipped in favor of string UUID: {non_str_skip!r}"
    )
    multi_ok = seed.manifest_fits(
        {"deps": {"Foo": "1111"}, "compat": {"Foo": "1"}},
        {
            "manifest_format": "2.0",
            "deps": {"Foo": [{"uuid": "2222", "version": "9.0.0"}, {"uuid": "1111", "version": "1.2.0"}]},
        },
    )
    ok = multi_ok is None
    total, wrong = total + 1, wrong + (not ok)
    print(f"{'ok ' if ok else 'BAD'} [worktree ] multi-entry manifest matches by UUID: {multi_ok!r}")
    # Malformed TOML field types return a reason from manifest_fits and warn cleanly without
    # raising out of copy_manifest.
    for m_obj, p_obj, label in (
        ("not-a-dict", {}, "manifest is not a dict"),
        ({"manifest_format": "2.0"}, "not-a-dict", "project is not a dict"),
        ({"manifest_format": "2.0", "deps": {"A": 123}}, {"deps": {"A": "1111"}}, "deps entry is int"),
        (
            {"manifest_format": "2.0", "deps": {"A": [{"uuid": "1111", "version": 123}]}},
            {"deps": {"A": "1111"}, "compat": {"A": "1"}},
            "manifest version is int",
        ),
    ):
        why_malformed = seed.manifest_fits(p_obj, m_obj)
        ok = isinstance(why_malformed, str) and bool(why_malformed)
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'} [worktree ] manifest_fits malformed ({label}): {why_malformed!r}")
    for idx, (m_toml, p_toml, label) in enumerate(
        [
            (
                'manifest_format = "2.0"\n[deps]\nA = "not-a-list"\n',
                '[deps]\nA = "1111"\n',
                "manifest deps entry is string",
            ),
            (
                'manifest_format = "2.0"\n[[deps.A]]\nuuid = "1111"\nversion = 123\n',
                '[deps]\nA = "1111"\n[compat]\nA = "1"\n',
                "manifest version is int",
            ),
            (
                'manifest_format = "2.0"\ndeps = "bad"\n',
                '[deps]\nA = "1111"\n',
                "manifest deps section is string",
            ),
            (
                'manifest_format = "2.0"\n[[deps.A]]\nuuid = "1111"\nversion = "1.0.0"\n',
                'deps = ["A"]\n',
                "project deps section is list",
            ),
            (
                'manifest_format = "2.0"\n[[deps.A]]\nuuid = "1111"\nversion = "1.0.0"\n',
                '[deps]\nA = "1111"\n[compat]\nA = 1\n',
                "project compat value is int",
            ),
        ]
    ):
        m_repo = pathlib.Path(FIXTURE.name, f"manifest-malformed-{idx}", "repo")
        m_wt = pathlib.Path(FIXTURE.name, f"manifest-malformed-{idx}", "wt")
        m_repo.mkdir(parents=True)
        m_wt.mkdir(parents=True)
        (m_repo / "Manifest.toml").write_text(m_toml, encoding="utf-8")
        (m_wt / "Project.toml").write_text(p_toml, encoding="utf-8")
        err_buf = io.StringIO()
        raised = None
        try:
            with contextlib.redirect_stderr(err_buf):
                seed.copy_manifest(m_repo, m_wt)
        except (TypeError, AttributeError) as exc:
            raised = exc
        ok = raised is None and not (m_wt / "Manifest.toml").exists() and bool(err_buf.getvalue().strip())
        total, wrong = total + 1, wrong + (not ok)
        print(
            f"{'ok ' if ok else 'BAD'} [worktree ] malformed ({label}) warns and does not raise: "
            f"raised={raised!r} stderr={err_buf.getvalue().strip()!r}"
        )
    repo = pathlib.Path(FIXTURE.name, "manifest-0", "repo")
    tree = pathlib.Path(FIXTURE.name, "manifest-0", "wt")
    target = tree / "Manifest.toml"
    missing = tree.parent / "missing"
    target.unlink()
    target.symlink_to(missing)
    seed.copy_manifest(repo, tree)
    ok = target.is_symlink() and not missing.exists()
    total, wrong = total + 1, wrong + (not ok)
    print(f"{'ok ' if ok else 'BAD'} [worktree ] a dangling manifest link is left alone")
    target.unlink()

    def manifest_appeared(project: object, manifest: object) -> None:
        del project, manifest
        target.write_bytes(b"already here")

    with mock.patch.object(seed, "manifest_fits", side_effect=manifest_appeared):
        seed.copy_manifest(repo, tree)
    ok = target.read_bytes() == b"already here"
    total, wrong = total + 1, wrong + (not ok)
    print(f"{'ok ' if ok else 'BAD'} [worktree ] a manifest created during validation is left alone")
    # A git that runs longer than its timeout fails closed: exit 1 and one line that names it. The
    # fake git outlives its SIGTERM and its SIGKILL, which go to a recorder.
    err = io.StringIO()
    payload = '{"hook_event_name":"WorktreeCreate","cwd":"' + CWD + '","name":"x"}'

    def stuck(*args: object, **kwargs: object) -> FakeGit:
        del args, kwargs
        return FakeGit(["git", "rev-parse"], 2, [], getattr(hook, "TICK", None))

    with (
        mock.patch.object(subprocess, "Popen", side_effect=stuck),
        mock.patch.object(os, "killpg"),
        mock.patch.object(sys, "stdin", io.StringIO(payload)),
        mock.patch.dict(os.environ, WORKTREE_ENV, clear=True),
        mock.patch.object(hook, "RESEARCH", pathlib.Path(R)),
        mock.patch.object(hook, "ROOT", pathlib.Path(R, ".worktrees")),
        contextlib.redirect_stderr(err),
    ):
        code = hook.main()
    said = err.getvalue().strip()
    ok = code == 1 and said == "worktree hook: `git rev-parse` took more than 60 s"
    total, wrong = total + 1, wrong + (not ok)
    print(f"{'ok ' if ok else 'BAD'} exp 1 got {code}  [worktree ]  a git past its timeout: {said!r}")
    # A payload that is no JSON object fails closed with one line that names the hook input.
    for payload in ("not json at all", "[1]"):
        err = io.StringIO()
        with (
            mock.patch.object(sys, "stdin", io.StringIO(payload)),
            mock.patch.dict(os.environ, WORKTREE_ENV, clear=True),
            contextlib.redirect_stderr(err),
        ):
            try:
                code = hook.main()
            except hook.HarnessError as e:
                code = f"{type(e).__name__}: {e}"
        said = err.getvalue().strip()
        ok = code == 1 and said.startswith("worktree hook: hook input: ") and "\n" not in said
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'} exp 1 got {code}  [worktree ]  {payload!r} is one line: {said!r}")
    return total, wrong


# The fixture of `worktree.py`'s git work, made by `worktree_fixture` in a home of its own below the
# fixture directory, WT_HOME. Its `Research` holds `Repo`, a clone of the bare `wt-origin.git` with
# the origin WT_ORIGIN's `ssh://` URL and the keys of WT_KEYS, whose `core.hooksPath` is its tracked
# `.githooks`, whose `post-checkout` writes WT_MARKER; `Linked`, whose `.git` is a link to
# `Repo/.git`; the worktrees `.worktrees/Repo-common` and `.worktrees/Repo-gitdir` of `Repo`, whose
# admin directories hold another `commondir` and another `gitdir`, and `.worktrees/Repo-via`, whose
# `.git` file names its admin directory through `Linked/.git`; `.worktrees/Repo-linked`, a link to
# an empty directory; `Common`, whose `.git` holds a `commondir`, with its worktree
# `.worktrees/Common-x`; and the repositories of WT_REFUSED and WT_RAW, whose `.git/config` the hook
# refuses. WT_OUTSIDE is a repository outside it with one commit, whose worktree
# `.worktrees/Outside-x` lies inside it. The `git` first on the PATH of WT_ENV appends its
# arguments to WT_LOG and runs git.
WT_HOME = "/" + FIXTURE.name + "/wt"
WT_R = WT_HOME + "/Research"
WT_REPO = WT_R + "/Repo"
WT_ROOT = WT_R + "/.worktrees"
WT_OUTSIDE = FIXTURE.name + "/wt-outside"
WT_MARKER = FIXTURE.name + "/wt-marker"
WT_LOG = FIXTURE.name + "/wt-git.log"
WT_BIN = FIXTURE.name + "/wt-bin"
# The origin of `Repo`, an `ssh://` URL that the fake ssh WT_BIN/fake-ssh serves from the bare
# repository at the URL's path, so that the hook's fetch passes its protocol and URL tests.
WT_ORIGIN = FIXTURE.name + "/wt-origin.git"
WT_SSH = FIXTURE.name + "/wt-ssh.log"
WT_ENV = {
    **WORKTREE_ENV,
    "HOME": WT_HOME,
    "PATH": WT_BIN + ":" + WORKTREE_ENV.get("PATH", "/usr/bin:/bin"),
    "GIT_SSH_COMMAND": WT_BIN + "/fake-ssh",
    "GIT_SSH_VARIANT": "simple",
}
# The keys of `Repo`'s `.git/config` beyond those of a clone: every key that the hook allows by
# name, a scp-like push URL and a second remote.
WT_KEYS = [
    ("remote.origin.pushurl", "fixture:" + WT_ORIGIN),
    ("remote.origin.glab-resolved-head", "main"),
    ("remote.private.url", "https://example.org/private.git"),
    ("pull.rebase", "true"),
    ("lfs.repositoryformatversion", "0"),
    ("user.name", "probe"),
    ("user.email", "probe@example.org"),
    ("branch.main.pushremote", "origin"),
    ("branch.main.vscode-merge-base", "origin/main"),
    ("branch.main.github-pr-owner-number", "owner#repo#1"),
    ("branch.main.github-pr-base-branch", "owner#repo#main"),
]
# The repositories of the fixture's Research whose `.git/config` holds one key that the hook
# refuses, each with a worktree `.worktrees/<directory>-x` made before the key was set:
# (directory, key, value).
WT_REFUSED = [
    ("Ssh", "core.sshCommand", "false"),
    ("Include", "include.path", "elsewhere"),
    ("Extensions", "extensions.worktreeConfig", "true"),
    ("Data", "remote.datashare.url", "/x"),
]
# The repositories whose `.git/config` is these bytes, and the word of the hook's line on each:
# (directory, bytes, word).
WT_RAW = [
    ("Broken", b"[core\n", "exited"),
    ("Latin", b"[core]\n\tsshCommand = \xff\n", "core.sshcommand"),
]
# The options before the subcommand of every git that `worktree.py` starts.
WT_OPTIONS = ["-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false"]
# The `.git` line of a worktree that `git worktree add --relative-paths` makes in the fixture.
WT_RELATIVE = "gitdir: ../../Repo/.git/worktrees/Repo-rel"
# The fixture of git's own search for a repository: `Evil`, a repository whose `.git/config` holds a
# `core.sshCommand` that writes WT_EVIL_MARKER and an `ssh://` origin; `Evil/sub`, whose `.git` is
# a directory that holds only a config of allowed keys, so that git does not take it as a
# repository; `Evil/bare`, the same plus a HEAD, `objects` and `refs` of its own and a config with
# that `core.sshCommand`, so that git takes `Evil/bare` itself as a bare repository; and
# WT_COMMON, a bare repository with that `core.sshCommand` and origin, for a caller's
# GIT_COMMON_DIR. WT_EVIL_ENV reaches the fake ssh through GIT_SSH, which a `core.sshCommand`
# overrides, where WT_ENV's GIT_SSH_COMMAND overrides the key.
WT_EVIL_MARKER = WT_HOME + "/evil-marker"
WT_EVIL = WT_R + "/Evil"
WT_COMMON = WT_HOME + "/common.git"
WT_EVIL_SSH = f"touch '{WT_EVIL_MARKER}'; false"
WT_EVIL_ENV = {
    **{k: v for k, v in WT_ENV.items() if k != "GIT_SSH_COMMAND"},
    "GIT_SSH": WT_BIN + "/fake-ssh",
}
# The script of a TCP broker's parent: a shell that waits for one line on its stdin, so that the
# probe can put stale files at the broker's paths first, then starts `worktree.py --listen
# "$2/<its own process ID>"` as its child, prints the broker's process ID, and runs until its stdin
# ends. WT_BASES is the directory of the TCP brokers' files, and TCP_ENV the environment of their
# cases: WT_ENV without the proxy variables of a caller under `agentbox`.
LISTEN_PARENT = (
    'read -r go; "$0" "$1" --listen "$2/$$" --parent $$ --settings "$4" > "$3" 2>&1 < /dev/null & '
    'echo "$!"; read -r line'
)
WT_BASES = FIXTURE.name + "/tcp"
TCP_ENV = {k: v for k, v in WT_ENV.items() if k not in ("HTTP_PROXY", "http_proxy", "NO_PROXY", "no_proxy")}
# The answer of the probe's proxy that opens a tunnel, and the reply of the stub boxed child of a
# TCP broker in this process.
TUNNEL = b"HTTP/1.1 200 Connection established\r\n\r\n"
TCP_PATH = WT_ROOT + "/Repo-tcp"
# seconds: socat's default `-t`, how long a relay of srt on Linux passes bytes after one side ends.
RELAY_GRACE = 0.5
# The boxed git of `worktree.py`: the stub srt WT_SRT in the fixture home's `.local/bin` (STUB_SRT),
# which appends its arguments to WT_SRT_LOG; the brokers' staging directories below WT_STAGES; the
# staging directory WT_STAGE and its profile WT_PROFILE of the cases that run `--boxed` directly;
# and the settings file WT_SETTINGS of a broker, whose value is WT_SETTINGS_VALUE.
WT_SRT = WT_HOME + "/.local/bin/srt"
WT_SRT_LOG = FIXTURE.name + "/wt-srt.log"
WT_STAGES = WT_HOME + "/.local/state/research-harness/worktree-stage"
WT_STAGE = WT_STAGES + "/1"
WT_PROFILE = WT_STAGE + ".json"
WT_SETTINGS = FIXTURE.name + "/wt-settings.json"
WT_SETTINGS_VALUE: dict[str, Any] = {
    "filesystem": {"allowWrite": ["/x"], "denyWrite": ["/y"]},
    "network": {"allowedDomains": ["example.org"]},
}
# The arguments with which a boxed child starts every git: srt with the profile, then git with
# WT_OPTIONS.
WT_BOXED = [WT_SRT, "--settings", WT_PROFILE, "--", "git", *WT_OPTIONS]
# The stub srt: it appends its arguments as one line to WT_SRT_LOG, drops its options up to `--`,
# and runs the rest with the environment that it got, as srt 0.0.81 does. STUB_SRT_MODE breaks one
# step: `fail-add` runs a `worktree add` and exits 3; `fail-repair` exits 3 on a `worktree repair`,
# and `fail-repair-branch` also on a `branch -D`, without running either; `link-after-add`
# replaces the staged directory of a `worktree add` by a link to the empty `wt-empty`;
# `final-after-add` makes the final path of a `worktree add`, with a file `found` in it; `wrong-git`
# writes a `.git` file that names the worktree `Ssh-x` of another repository after a `worktree
# repair`, and points the admin `gitdir` of `Ssh-x` back at it, so that the `.git` file is a valid
# one of `Ssh`.
STUB_SRT = f"""#!/bin/sh
printf '%s\\n' "$*" >> '{WT_SRT_LOG}'
while [ "$#" -gt 0 ] && [ "$1" != -- ]; do shift; done
shift
case "${{STUB_SRT_MODE-}}:$*" in
"fail-add:"*" worktree add "*) "$@"; exit 3 ;;
"fail-repair:"*" worktree repair "* | "fail-repair-branch:"*" worktree repair "*) exit 3 ;;
"fail-repair-branch:"*" branch -D "*) exit 3 ;;
esac
"$@"
status=$?
case "${{STUB_SRT_MODE-}}:$*" in
"link-after-add:"*" worktree add "*)
    for a; do
        case $a in */worktree-stage/*) rm -rf "$a"; ln -s '{FIXTURE.name}/wt-empty' "$a" ;; esac
    done ;;
"final-after-add:"*" worktree add "*)
    for a; do
        case $a in */worktree-stage/*) mkdir "{WT_ROOT}/${{a##*/}}"; : > "{WT_ROOT}/${{a##*/}}/found" ;; esac
    done ;;
"wrong-git:"*" worktree repair "*)
    for a; do last=$a; done
    printf 'gitdir: %s\\n' '{WT_R}/Ssh/.git/worktrees/Ssh-x' > "$last/.git"
    real=$(cd "$last" && pwd -P)
    case $real in //*) real=${{real#/}} ;; esac
    printf '%s/.git\\n' "$real" > '{WT_R}/Ssh/.git/worktrees/Ssh-x/gitdir' ;;
esac
exit "$status"
"""


def worktree_fixture() -> None:
    """Make the repositories, the links and the logging `git` of WT_HOME's fixture."""
    git = shutil.which("git") or "git"
    env = {
        **WORKTREE_ENV,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "probe",
        "GIT_AUTHOR_EMAIL": "probe@example.org",
        "GIT_COMMITTER_NAME": "probe",
        "GIT_COMMITTER_EMAIL": "probe@example.org",
    }

    def run(*args: str) -> None:
        subprocess.run(
            [git, "-c", "core.hooksPath=/dev/null", *args],
            env=env,
            check=True,
            capture_output=True,
            timeout=60,
        )

    source = pathlib.Path(FIXTURE.name, "wt-source")
    hook = source / ".githooks" / "post-checkout"
    hook.parent.mkdir(parents=True)
    hook.write_text(f"#!/bin/sh\n: > '{WT_MARKER}'\n", encoding="utf-8")
    hook.chmod(0o755)
    run("init", "-q", "-b", "main", str(source))
    (source / "Project.toml").write_text('name = "Fixture"\n', encoding="utf-8")
    run("-C", str(source), "add", ".githooks", "Project.toml")
    run("-C", str(source), "commit", "-q", "-m", "fixture")
    run("clone", "-q", "--bare", str(source), WT_ORIGIN)
    pathlib.Path(WT_ROOT).mkdir(parents=True)
    run("clone", "-q", WT_ORIGIN, WT_REPO)
    run("-C", WT_REPO, "remote", "set-url", "origin", "ssh://fixture" + WT_ORIGIN)
    for key, value in WT_KEYS:
        run("-C", WT_REPO, "config", key, value)
    for name in ("common", "gitdir", "via", "rel"):
        run("-C", WT_REPO, "worktree", "add", "-q", "--detach", f"{WT_ROOT}/Repo-{name}")
    admin = pathlib.Path(WT_REPO, ".git", "worktrees")
    common = pathlib.Path(WT_REPO, ".git").resolve()
    (admin / "Repo-common" / "commondir").write_text(f"{common}\n", encoding="utf-8")
    (admin / "Repo-gitdir" / "gitdir").write_text(f"{FIXTURE.name}/elsewhere/.git\n", encoding="utf-8")
    # A `.git` file as `git worktree add --relative-paths` writes it, and a relative admin `gitdir`;
    # git writes `../../../../.worktrees/Repo-rel/.git` there, but the case refuses at the `.git` line.
    pathlib.Path(WT_ROOT, "Repo-rel", ".git").write_text(WT_RELATIVE + "\n", encoding="utf-8")
    (admin / "Repo-rel" / "gitdir").write_text("../../../.worktrees/Repo-rel/.git\n", encoding="utf-8")
    run("-C", WT_REPO, "config", "core.hooksPath", ".githooks")
    pathlib.Path(WT_R, "Linked").mkdir()
    pathlib.Path(WT_R, "Linked", ".git").symlink_to(pathlib.Path(WT_REPO, ".git"))
    linked = pathlib.Path(WT_R, "Linked").resolve()
    pathlib.Path(WT_ROOT, "Repo-via", ".git").write_text(
        f"gitdir: {linked}/.git/worktrees/Repo-via\n", encoding="utf-8"
    )
    pathlib.Path(FIXTURE.name, "wt-empty").mkdir()
    pathlib.Path(WT_ROOT, "Repo-linked").symlink_to(pathlib.Path(FIXTURE.name, "wt-empty"))
    run("init", "-q", "-b", "main", WT_OUTSIDE)
    run("-C", WT_OUTSIDE, "commit", "-q", "--allow-empty", "-m", "fixture")
    run("-C", WT_OUTSIDE, "worktree", "add", "-q", "--detach", f"{WT_ROOT}/Outside-x")
    # `Common`, whose `.git` holds a `commondir` that names `Repo/.git`, and its worktree
    # `.worktrees/Common-x`, made before the `commondir` was written.
    common = WT_R + "/Common"
    run("init", "-q", "-b", "main", common)
    run("-C", common, "commit", "-q", "--allow-empty", "-m", "fixture")
    run("-C", common, "worktree", "add", "-q", "--detach", f"{WT_ROOT}/Common-x")
    pathlib.Path(common, ".git", "commondir").write_text(
        f"{pathlib.Path(WT_REPO, '.git').resolve()}\n", encoding="utf-8"
    )
    for name, key, value in WT_REFUSED:
        run("init", "-q", "-b", "main", f"{WT_R}/{name}")
        run("-C", f"{WT_R}/{name}", "commit", "-q", "--allow-empty", "-m", "fixture")
        run("-C", f"{WT_R}/{name}", "worktree", "add", "-q", "--detach", f"{WT_ROOT}/{name}-x")
        run("-C", f"{WT_R}/{name}", "config", key, value)
    for name, data, _ in WT_RAW:
        run("init", "-q", "-b", "main", f"{WT_R}/{name}")
        pathlib.Path(WT_R, name, ".git", "config").write_bytes(data)
    run("init", "-q", "-b", "main", WT_EVIL)
    run("-C", WT_EVIL, "commit", "-q", "--allow-empty", "-m", "fixture")
    run("-C", WT_EVIL, "remote", "add", "origin", "ssh://fixture" + WT_ORIGIN)
    run("-C", WT_EVIL, "config", "core.sshCommand", WT_EVIL_SSH)
    allowed = "[core]\n\trepositoryformatversion = 0\n"
    for sub in ("sub", "bare"):
        dot = pathlib.Path(WT_EVIL, sub, ".git")
        dot.mkdir(parents=True)
        (dot / "config").write_text(allowed, encoding="utf-8")
    bare = pathlib.Path(WT_EVIL, "bare")
    (bare / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (bare / "objects").mkdir()
    (bare / "refs").mkdir()
    (bare / "config").write_text(
        f'{allowed}\tbare = true\n\tsshCommand = "{WT_EVIL_SSH}"\n[remote "origin"]\n'
        f"\turl = ssh://fixture{WT_ORIGIN}\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n",
        encoding="utf-8",
    )
    run("init", "-q", "--bare", WT_COMMON)
    run("-C", WT_COMMON, "remote", "add", "origin", "ssh://fixture" + WT_ORIGIN)
    run("-C", WT_COMMON, "config", "core.sshCommand", WT_EVIL_SSH)
    wrapper = pathlib.Path(WT_BIN, "git")
    wrapper.parent.mkdir()
    wrapper.write_text(
        f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> '{WT_LOG}'\nexec '{git}' \"$@\"\n", encoding="utf-8"
    )
    wrapper.chmod(0o755)
    # The ssh of GIT_SSH_VARIANT=simple: git gives it the host and the remote command
    # `git-upload-pack '<path>'`, which it logs and runs with the real git, not the logging one.
    ssh = pathlib.Path(WT_BIN, "fake-ssh")
    ssh.write_text(
        "#!/bin/sh\n"
        f"printf '%s\\n' \"$*\" >> '{WT_SSH}'\n"
        'for last; do :; done\neval "set -- $last"\n'
        f'exec \'{git}\' "${{1#git-}}" "$2"\n',
        encoding="utf-8",
    )
    ssh.chmod(0o755)
    pathlib.Path(WT_BASES).mkdir()
    srt = pathlib.Path(WT_SRT)
    srt.parent.mkdir(parents=True)
    srt.write_text(STUB_SRT, encoding="utf-8")
    srt.chmod(0o755)
    pathlib.Path(WT_STAGE).mkdir(parents=True, mode=0o700)
    pathlib.Path(WT_PROFILE).write_text(json.dumps(WT_SETTINGS_VALUE), encoding="utf-8")
    pathlib.Path(WT_SETTINGS).write_text(json.dumps(WT_SETTINGS_VALUE), encoding="utf-8")


def worktree_run(
    payload: dict[str, str], env: dict[str, str], args: tuple[str, ...] = ()
) -> tuple[subprocess.CompletedProcess[str] | None, list[str]]:
    """`worktree.py` with `args` on the JSON text of `payload` in `env`, and the arguments of each
    git that the logging `git` started meanwhile, one string each."""
    log = pathlib.Path(WT_LOG)
    log.unlink(missing_ok=True)
    proc = call(WORKTREE, json.dumps(payload), env, args)
    return proc, log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def boxed_run(
    payload: dict[str, str], mode: str = ""
) -> tuple[subprocess.CompletedProcess[str] | None, list[str], list[str]]:
    """`worktree.py --boxed WT_PROFILE` on `payload` in WT_ENV, with the stub srt's STUB_SRT_MODE
    `mode`: the process, the arguments of each git that the logging `git` started, and the
    arguments of each call of the stub srt."""
    log = pathlib.Path(WT_SRT_LOG)
    log.unlink(missing_ok=True)
    proc, started = worktree_run(payload, {**WT_ENV, "STUB_SRT_MODE": mode}, ("--boxed", WT_PROFILE))
    return proc, started, log.read_text(encoding="utf-8").splitlines() if log.exists() else []


class Broker(NamedTuple):
    """A TCP broker that a case started: its parent shell, its process ID and its base."""

    parent: subprocess.Popen[str]
    pid: int
    base: pathlib.Path


def start_broker(name: str) -> Broker:
    """`worktree.py --listen WT_BASES/<pid>` with the settings file WT_SETTINGS in TCP_ENV, as the
    child of the shell `<pid>` that runs LISTEN_PARENT; its output goes to WT_BASES/<name>.log."""
    log = str(pathlib.Path(WT_BASES, f"{name}.log"))
    parent = subprocess.Popen(  # no timeout: stop_broker ends it by closing its stdin
        ["/bin/sh", "-c", LISTEN_PARENT, sys.executable, WORKTREE, WT_BASES, log, WT_SETTINGS],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env=TCP_ENV,
    )
    if parent.stdin is not None:
        parent.stdin.write("go\n")
        parent.stdin.flush()
    line = parent.stdout.readline() if parent.stdout is not None else ""
    return Broker(parent, int(line), pathlib.Path(WT_BASES, str(parent.pid)))


def ended(pid: int) -> bool:
    """Whether no process `pid` runs."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


def stop_broker(broker: Broker) -> None:
    """End the broker's parent, and the broker where it still runs."""
    if broker.parent.stdin is not None and not broker.parent.stdin.closed:
        broker.parent.stdin.close()
    broker.parent.wait(timeout=TIMEOUT)
    if broker.parent.stdout is not None:
        broker.parent.stdout.close()
    if not ended(broker.pid):
        with contextlib.suppress(ProcessLookupError):
            os.kill(broker.pid, signal.SIGTERM)


def until(condition: Callable[[], bool], seconds: float) -> bool:
    """Whether `condition` holds within `seconds`, looked at every 50 ms."""
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


def reply_line(connection: socket.socket, data: bytes) -> dict[str, Any] | None:
    """Send `data` on `connection`, end its writing side, and give the JSON object of the first line
    of the reply, or None where that is no JSON object. A broker may close the connection before it
    has read the whole of a large request, and Linux then resets it: an error of the send or of the
    end, such as ENOTCONN, is passed over, the bytes read before the reset stay, and the reading
    stops at the reply's newline."""
    received = b""
    with contextlib.suppress(OSError):
        connection.sendall(data)
        connection.shutdown(socket.SHUT_WR)
    with contextlib.suppress(ConnectionResetError):
        while b"\n" not in received and (chunk := connection.recv(65536)):
            received += chunk
    try:
        value = json_value(received.split(b"\n", 1)[0].decode("utf-8", "replace"), "the reply")
    except ValueError:
        return None
    return cast("dict[str, Any]", value) if isinstance(value, dict) else None


def broker_unit_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """The broker's answers and the client's reading of a reply, in this process and with no socket
    bound: a create whose process cannot start gets an `error` reply, also through `send_reply` with
    its token on a socket pair; the create runs with GIT_TERMINAL_PROMPT=0 and without AGENTBOX;
    a request of more than LIMIT bytes, also a valid object followed by white space, gets an error
    that names the limit and starts nothing; and a reply whose `path`, `error` or `stderr` is no
    string is refused."""
    fields = {"hook_event_name": "WorktreeCreate", "cwd": WT_REPO, "name": "unit"}
    payload = json.dumps(fields).encode()
    absent = str(pathlib.Path(FIXTURE.name, "no-python"))
    profile = pathlib.Path(WT_PROFILE)
    try:
        with mock.patch.object(sys, "executable", absent):
            reply: object = hook.respond(payload, profile)
    except (OSError, TypeError) as err:
        reply = err
    error = getattr(reply, "error", None)
    report(
        isinstance(error, str) and absent in error and getattr(reply, "path", None) == "",
        f"a create whose process cannot start gets an error that names the interpreter: {reply!r}",
    )
    ours, theirs = socket.socketpair()
    with ours, theirs:
        theirs.settimeout(TIMEOUT)
        try:
            with mock.patch.object(sys, "executable", absent):
                hook.send_reply(ours, hook.respond(payload, profile))
            outcome = "answered"
        except (OSError, TypeError) as err:
            outcome = repr(err)
        ours.shutdown(socket.SHUT_WR)
        sent = theirs.recv(65536)
    line = json_object(sent.decode("utf-8", "replace"))
    report(
        line is not None
        and isinstance(line.get("error"), str)
        and absent in str(line["error"])
        and "path" not in line,
        f"send_reply sends that error as one JSON line: {outcome}, {sent!r}",
    )

    runs: list[dict[str, str]] = []
    argv: list[list[str]] = []

    def run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        runs.append(dict(kwargs.get("env") or {}))
        argv.append([str(a) for a in args])
        return subprocess.CompletedProcess(args, 0, f"{WT_ROOT}/Repo-unit\n", "said\n")

    with (
        mock.patch.dict(
            os.environ, {**WT_ENV, "AGENTBOX": "1", "AGENTBOX_BROKER": "127.0.0.1:1"}, clear=True
        ),
        mock.patch.object(subprocess, "run", side_effect=run),
    ):
        try:
            reply = hook.respond(payload, profile)
            valid = len(runs)
            big = [
                hook.respond(
                    json.dumps({"hook_event_name": "WorktreeCreate", "pad": "x" * 70 * 1024}).encode(),
                    profile,
                ),
                hook.respond(payload + b" " * 70 * 1024, profile),
            ]
            after_big = len(runs)
            other = hook.respond(b'{"hook_event_name": "Other", "cwd": "/"}', profile)
        except TypeError as err:
            reply, valid, big, after_big, other = err, len(runs), [err, err], len(runs), err
        after_other = len(runs)
    env = runs[0] if valid == 1 else {}
    report(
        valid == 1 and argv[0][1:] == [str(pathlib.Path(WORKTREE).absolute()), "--boxed", WT_PROFILE],
        f"the broker starts a create as worktree.py --boxed <profile>: {argv[:1]}",
    )
    report(
        "Other" in str(getattr(other, "error", None)) and after_other == after_big,
        f"a request of hook_event_name Other gets an error that names it and starts nothing: {other!r}, "
        f"{after_other - after_big} runs",
    )
    report(
        getattr(reply, "path", None) == f"{WT_ROOT}/Repo-unit"
        and getattr(reply, "stderr", None) == "said\n"
        and getattr(reply, "error", "") is None
        and env.get("GIT_TERMINAL_PROMPT") == "0"
        and "AGENTBOX" not in env
        and "AGENTBOX_BROKER" not in env,
        f"the broker runs a create with GIT_TERMINAL_PROMPT=0 and without AGENTBOX and AGENTBOX_BROKER, "
        f"and replies its path and stderr: {reply!r}, {len(runs)} runs, "
        f"{ {k: env.get(k) for k in ('GIT_TERMINAL_PROMPT', 'AGENTBOX', 'AGENTBOX_BROKER')} }",
    )
    report(
        all(f"larger than {64 * 1024} bytes" in str(getattr(r, "error", None)) for r in big)
        and after_big == valid,
        f"a request of more than 64 KiB, inside the object or after it, gets an error that names the "
        f"limit and starts nothing: {[getattr(r, 'error', r) for r in big]}, {after_big - valid} runs",
    )
    receive_deadline_cases(hook, report)
    fetch_retry_cases(hook, report)
    deletable_cases(hook, report)

    read = getattr(hook, "read_reply", None)
    for text, want in [
        (b'{"path": "/p", "stderr": "s\\n"}', ("/p", None, "s\n")),
        (b'{"error": "no", "stderr": ""}', ("", "no", "")),
        (b'{"path": 1, "stderr": ""}', None),
        (b'{"error": null, "stderr": ""}', None),
        (b'{"error": ["no"], "stderr": ""}', None),
        (b'{"path": "/p", "stderr": 2}', None),
        (b"[1]", None),
    ]:
        try:
            value = read(text, "the reply") if read is not None else "no read_reply"
            got: object = (value.path, value.error, value.stderr) if not isinstance(value, str) else value
        except (hook.Refusal, hook.HarnessError) as err:
            got = f"refused: {err}"
        report(
            got == want if want is not None else str(got).startswith("refused: "),
            f"the client reads the reply {text!r} as {want or 'a refusal'}: {got!r}",
        )
    reply_type = getattr(hook, "Reply", None)
    for fields, want_line in [
        ({"path": "/p", "stderr": "s"}, {"path": "/p", "stderr": "s"}),
        ({"error": "no", "stderr": "s"}, {"error": "no", "stderr": "s"}),
    ]:
        sent = reply_type(**fields).line() if reply_type is not None else b""
        report(
            sent.endswith(b"\n") and sent.count(b"\n") == 1 and json_object(sent.decode()) == want_line,
            f"the broker sends {fields} as the one JSON line {want_line}: {sent!r}",
        )


class DripClock:
    """A clock that advances by `step` seconds at each reading, from 0."""

    def __init__(self, step: float) -> None:
        self.step = step
        self.now = -step

    def __call__(self) -> float:
        self.now += self.step
        return self.now


class DripConnection:
    """A connection whose `recv` returns one byte at each call, for at most 20 calls, and which
    records each timeout that it is given with the time of `clock` at that moment."""

    def __init__(self, clock: DripClock) -> None:
        self.clock = clock
        self.timeouts: list[tuple[float, float]] = []
        self.reads = 0

    def settimeout(self, value: float) -> None:
        self.timeouts.append((value, self.clock.now))

    def recv(self, size: int) -> bytes:
        del size
        self.reads += 1
        return b"x" if self.reads <= 20 else b""


def fetch_retry_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """`fetch` runs the fetch again only while it fails on a ref's lock, at most FETCHES times with
    a pause between runs, and passes the last run's stderr through; any other failure refuses at
    once."""
    locked = "error: cannot lock ref 'refs/remotes/origin/main': is at a but expected b\n"
    for results, runs, outcome in (
        ([(1, locked), (0, "")], 2, "fetched"),
        ([(1, locked)] * 3, 3, "refused"),
        ([(128, "fatal: unable to access\n")], 1, "refused"),
        ([(0, "")], 1, "fetched"),
    ):
        calls: list[tuple[str, ...]] = []
        pauses: list[float] = []
        answers = iter(results)

        def fake(*args: str, **kwargs: object) -> subprocess.CompletedProcess[str]:
            del kwargs
            calls.append(args)
            code, err = next(answers)
            return subprocess.CompletedProcess(list(args), code, "", err)

        stderr = io.StringIO()
        with (
            mock.patch.object(hook, "run_git", side_effect=fake),
            mock.patch.object(hook.time, "sleep", side_effect=pauses.append),
            contextlib.redirect_stderr(stderr),
        ):
            try:
                hook.fetch(pathlib.Path("/repo"))
                got = "fetched"
            except hook.Refusal:
                got = "refused"
        last_err = results[-1][1]
        report(
            got == outcome
            and len(calls) == runs
            and all(c == ("fetch", "--quiet", "origin") for c in calls)
            and pauses == [hook.PAUSE] * (runs - 1)
            and stderr.getvalue() == last_err,
            f"a fetch that answers {[code for code, _ in results]} runs {runs} times with "
            f"{runs - 1} pauses and is {outcome}, with the last run's stderr: {got}, {len(calls)} "
            f"runs, pauses {pauses}, stderr {stderr.getvalue()!r}",
        )


def deletable_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """`deletable` passes a tree whose `.githooks` and `.claude` it can write in, and leaves no file
    there; it refuses, naming the directory, where one of them, also a nested one, has mode 500;
    `.git` and other directories of mode 500 are not tested."""
    with tempfile.TemporaryDirectory() as name:
        tree = pathlib.Path(name, "Repo-x")
        for sub in (".githooks", ".claude", "src/.claude", ".git/hooks", "locked"):
            (tree / sub).mkdir(parents=True)
        for case, locked, refused in (
            ("writable", None, None),
            ("a .githooks of mode 500", ".githooks", ".githooks"),
            ("a nested .claude of mode 500", "src/.claude", "src/.claude"),
            ("a .git and another directory of mode 500", ".git", None),
        ):
            shut = [tree / locked] if locked else []
            if locked == ".git":
                shut.append(tree / "locked")
            for directory in shut:
                directory.chmod(0o500)
            try:
                hook.deletable(tree)
                got = None
            except hook.Refusal as err:
                got = str(err)
            finally:
                for directory in shut:
                    directory.chmod(0o700)
            left = sorted(str(p.relative_to(tree)) for p in tree.rglob(".worktree-hook-*"))
            report(
                (got is None if refused is None else got is not None and str(tree / refused) in got)
                and not left,
                f"deletable on a tree with {case}: refuses {refused}, leaves no probe file: {got!r}, {left}",
            )
        calls: list[tuple[str, ...]] = []

        def refuse(tree: pathlib.Path) -> None:
            raise hook.Refusal(f"cannot write in {tree}")

        def record(*args: str, **kwargs: object) -> str:
            del kwargs
            calls.append(args)
            return ""

        with (
            mock.patch.object(hook, "ROOT", pathlib.Path(name)),
            mock.patch.object(hook, "main_checkout", return_value=pathlib.Path("/repo")),
            mock.patch.object(hook, "checked_config"),
            mock.patch.object(hook, "registered", return_value=True),
            mock.patch.object(hook, "deletable", side_effect=refuse),
            mock.patch.object(hook, "git", side_effect=record),
        ):
            try:
                hook.remove({"worktree_path": str(tree)})
                outcome = "removed"
            except hook.Refusal as err:
                outcome = str(err)
        report(
            outcome.startswith("cannot write in") and not calls,
            f"remove runs no git once deletable refuses: {outcome!r}, git calls {calls}",
        )


def receive_deadline_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """`receive` bounds the whole read by its deadline: a client that sends one byte per read, while
    the clock advances by a quarter of LOCAL per reading, gets TimeoutError within 5 reads, and
    each timeout that a read gets is at most the time left."""
    local = float(getattr(hook, "LOCAL", 60))
    clock = DripClock(local / 4)
    connection = DripConnection(clock)
    try:
        hook.receive(connection, getattr(hook, "LIMIT", 65536), local, clock)
        outcome = "returned"
    except TimeoutError:
        outcome = "TimeoutError"
    except TypeError as err:
        outcome = f"TypeError: {err}"
    report(
        outcome == "TimeoutError"
        and connection.reads <= 5
        and connection.timeouts
        and all(0 < value <= local - now for value, now in connection.timeouts),
        f"a client that sends one byte per read gets TimeoutError within 5 reads, each read with a "
        f"timeout of at most the time left before the deadline {local}: {outcome}, {connection.reads} "
        f"reads, timeouts {connection.timeouts}",
    )


def config_check_cases(report: Callable[[object, str], None]) -> None:
    """The refusals of `worktree.py` for the git config that its git would read, on the fixture of
    `worktree_fixture`: a create and a remove in `Common`, whose `.git` holds `commondir`, start no
    git; a create and a remove in each repository of WT_REFUSED, and a create in each of WT_RAW,
    start only the config read; each exits 1 with one line that names the cause; then
    `config_key_cases`."""

    def said(proc: subprocess.CompletedProcess[str] | None) -> str:
        return "timeout" if proc is None else f"exit {proc.returncode}, {proc.stdout!r}, {proc.stderr!r}"

    def create(cwd: str) -> dict[str, str]:
        return {"hook_event_name": "WorktreeCreate", "cwd": cwd, "name": "config"}

    def remove(name: str) -> dict[str, str]:
        return {"hook_event_name": "WorktreeRemove", "worktree_path": f"{WT_ROOT}/{name}-x"}

    for label, payload in [
        ("a create in a repository whose .git holds commondir", create(WT_R + "/Common")),
        ("a remove of a worktree of a repository whose .git holds commondir", remove("Common")),
    ]:
        proc, started = worktree_run(payload, WT_ENV)
        report(
            proc is not None
            and proc.returncode == 1
            and proc.stderr.count("\n") == 1
            and "commondir" in proc.stderr
            and not started,
            f"{label}: exits 1 with one line that names commondir, and starts no git: {said(proc)}, {started}",
        )

    def refused(label: str, payload: dict[str, str], word: str, worktree: str, *, stays: bool) -> None:
        proc, started = worktree_run(payload, WT_ENV)
        report(
            proc is not None
            and proc.returncode == 1
            and proc.stderr.count("\n") == 1
            and proc.stderr.startswith("worktree hook: ")
            and word in proc.stderr
            and len(started) == 1
            and " config --file " in started[0]
            and pathlib.Path(WT_ROOT, worktree).is_dir() == stays,
            f"{label}: exits 1 with one line that names {word}, and starts only the config read: "
            f"{said(proc)}, {started}",
        )

    for name, key, _ in WT_REFUSED:
        word = key.lower()
        where = f"a repository whose .git/config holds {key}"
        refused(f"a create in {where}", create(f"{WT_R}/{name}"), word, f"{name}-config", stays=False)
        refused(f"a remove of a worktree of {where}", remove(name), word, f"{name}-x", stays=True)
    for name, _, word in WT_RAW:
        label = f"a create in {name}, whose .git/config git cannot read or is no UTF-8"
        refused(label, create(f"{WT_R}/{name}"), word, f"{name}-config", stays=False)
    config_key_cases(load_module("worktree_keys", WORKTREE), report)


def config_key_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """`allowed` on the keys and values of `.git/config` that the fixture's repositories do not
    hold: a key that splits at its first and last dot, an empty subsection, a key of an allowed
    name in another section or below a subsection of `core`, a URL key with no value, and the
    URLs that `remote_url` refuses or accepts."""
    allowed = getattr(hook, "allowed", None)
    for key, value, want in [
        ("remote.a.b.url", "https://example.org/x.git", True),
        ("branch.feature/x.y.merge", "refs/heads/x", True),
        ("branch..remote", "origin", False),
        ("core.x.hookspath", ".githooks", False),
        ("user.x.name", "probe", False),
        ("other.a.remote", "origin", False),
        ("remote.a.url", None, False),
        ("remote.a.url", "host:path/x.git", True),
        ("remote.a.url", "git@host.org:x.git", True),
        ("remote.a.url", "ssh://host.org/x.git", True),
        ("remote.a.url", "file:///x.git", False),
        ("remote.a.url", "ext::sh -c x", False),
        ("remote.a.url", "a/b:c", False),
        ("remote.a.url", "-oProxyCommand=x:y", False),
        ("remote.a.url", "/x.git", False),
        ("remote.a.pushurl", "fd::3", False),
    ]:
        try:
            got: object = allowed(key, value) if allowed is not None else "no allowed"
        except (AttributeError, TypeError) as err:
            got = repr(err)
        report(got is want, f"the config check gives {want} for {key} = {value!r}: {got}")


def discovery_cases(report: Callable[[object, str], None]) -> None:
    """git pinned to the repository that `worktree.py` checked, on the fixture of WT_EVIL: a create
    from `Evil/sub`, whose `.git` git does not take as a repository, and from `Evil/bare`, which git
    takes as a bare repository, each exit 1 with git's `not a git repository` and run no
    `core.sshCommand`; and a create and remove of `Repo` recorded in this process, where the caller
    sets GIT_DIR to a decoy, GIT_COMMON_DIR to WT_COMMON and GIT_WORK_TREE, give every git GIT_DIR
    `Repo/.git` and neither GIT_COMMON_DIR nor GIT_WORK_TREE, and run no `core.sshCommand` of
    WT_COMMON."""
    marker = pathlib.Path(WT_EVIL_MARKER)

    def said(proc: subprocess.CompletedProcess[str] | None) -> str:
        return "timeout" if proc is None else f"exit {proc.returncode}, {proc.stdout!r}, {proc.stderr!r}"

    for sub, label in [
        ("sub", "whose .git git does not take as a repository, below a repository"),
        ("bare", "which git takes as a bare repository, below a repository"),
    ]:
        marker.unlink(missing_ok=True)
        payload = {"hook_event_name": "WorktreeCreate", "cwd": f"{WT_EVIL}/{sub}", "name": "evil"}
        proc, _ = worktree_run(payload, WT_EVIL_ENV)
        report(
            proc is not None
            and proc.returncode == 1
            and "not a git repository" in proc.stderr
            and not marker.exists()
            and not pathlib.Path(WT_ROOT, f"{sub}-evil").exists(),
            f"a create in Evil/{sub}, {label}: exits 1 with git's `not a git repository`, and runs no "
            f"core.sshCommand: {said(proc)}, marker {marker.exists()}",
        )

    hook = load_module("worktree_pinned", WORKTREE)
    envs: list[dict[str, str]] = []
    real = subprocess.Popen

    def record(args: list[str], **kwargs: Any) -> subprocess.Popen[str]:
        envs.append(dict(kwargs.get("env") or os.environ))
        return real(args, **kwargs)

    marker.unlink(missing_ok=True)
    tree = pathlib.Path(WT_HOME, "other-tree")
    tree.mkdir()
    caller = {
        **WT_EVIL_ENV,
        "GIT_DIR": str(tree / "decoy.git"),
        "GIT_COMMON_DIR": WT_COMMON,
        "GIT_WORK_TREE": str(tree),
    }
    err = io.StringIO()
    with (
        mock.patch.dict(os.environ, caller, clear=True),
        mock.patch.object(subprocess, "Popen", side_effect=record),
        mock.patch.object(hook, "RESEARCH", pathlib.Path(WT_R)),
        mock.patch.object(hook, "ROOT", pathlib.Path(WT_ROOT)),
        mock.patch.object(hook, "SRT", pathlib.Path(WT_SRT)),
        mock.patch.object(hook, "STAGES", pathlib.Path(WT_STAGES)),
        contextlib.redirect_stderr(err),
    ):
        try:
            path = hook.create({"hook_event_name": "WorktreeCreate", "cwd": WT_REPO, "name": "pinned"})
            hook.remove({"worktree_path": str(path)})
            outcome = "made and removed"
        except hook.Refusal as e:
            outcome = str(e)
    pinned = str(pathlib.Path(WT_REPO, ".git").resolve())
    report(
        outcome == "made and removed"
        and envs
        and all(
            e.get("GIT_DIR") == pinned and "GIT_COMMON_DIR" not in e and "GIT_WORK_TREE" not in e
            for e in envs
        )
        and not marker.exists()
        and not any(tree.iterdir()),
        f"where the caller sets GIT_DIR, GIT_COMMON_DIR and GIT_WORK_TREE, every git that the hook starts gets "
        f"GIT_DIR {pinned} and neither GIT_COMMON_DIR nor GIT_WORK_TREE, and runs no core.sshCommand of "
        f"that common directory: "
        f"{outcome}, {[(e.get('GIT_DIR'), e.get('GIT_COMMON_DIR'), e.get('GIT_WORK_TREE')) for e in envs]}, "
        f"marker {marker.exists()}",
    )


def no_repository_cases(report: Callable[[object, str], None]) -> None:
    """A create whose `cwd` is the root of the tree, as Claude Desktop sends for a session there, or
    a directory below it in no repository, exits 1 with one line that names the side-session route:
    `use_worktree false`, a cwd in the repository, and `EnterWorktree`."""
    plain = pathlib.Path(WT_R, "Plain")
    plain.mkdir(exist_ok=True)
    for cwd, said_first in (
        (WT_R, "is the root of the tree, no repository"),
        (str(plain), "is inside no repository below"),
    ):
        proc, _ = worktree_run({"hook_event_name": "WorktreeCreate", "cwd": cwd, "name": "x"}, WT_ENV)
        lines = [] if proc is None else proc.stderr.splitlines()
        report(
            proc is not None
            and proc.returncode == 1
            and len(lines) == 1
            and said_first in lines[0]
            and "use_worktree false" in lines[0]
            and "EnterWorktree" in lines[0],
            f"a create from {cwd} exits 1 with one line that names the side-session route: "
            f"{None if proc is None else (proc.returncode, proc.stderr)!r}",
        )


def stage_state(stage: pathlib.Path) -> tuple[int, list[str]] | None:
    """The mode and the sorted entries of the staging directory `stage`, or None where it is no
    directory or a link."""
    if stage.is_symlink() or not stage.is_dir():
        return None
    return stat.S_IMODE(stage.stat().st_mode), sorted(p.name for p in stage.iterdir())


def profile_state(profile: pathlib.Path) -> tuple[int, object] | None:
    """The mode and the JSON value of the profile file `profile`, or None where it is no file."""
    if profile.is_symlink() or not profile.is_file():
        return None
    try:
        value = json_value(profile.read_text(encoding="utf-8"), str(profile))
    except ValueError as err:
        value = repr(err)
    return stat.S_IMODE(profile.stat().st_mode), value


def profiled(stage: pathlib.Path) -> dict[str, Any]:
    """WT_SETTINGS_VALUE with `stage` appended to its `filesystem.allowWrite`."""
    filesystem = cast("dict[str, Any]", WT_SETTINGS_VALUE["filesystem"])
    return {
        **WT_SETTINGS_VALUE,
        "filesystem": {**filesystem, "allowWrite": [*filesystem["allowWrite"], str(stage)]},
    }


def listed(path: pathlib.Path) -> bool:
    """Whether `git worktree list` of `Repo` names `path`, resolved."""
    proc = subprocess.run(
        ["git", "-C", WT_REPO, "worktree", "list", "--porcelain"],  # noqa: S607 -- the `git` on PATH
        capture_output=True,
        text=True,
        env=WORKTREE_ENV,
        timeout=60,
        check=False,
    )
    return f"worktree {path.resolve()}" in proc.stdout.splitlines()


def linked(path: pathlib.Path) -> bool:
    """Whether the `.git` file of the worktree `path` names an admin directory whose `gitdir` names
    that `.git` file, resolved, as git writes them."""
    dot = path.resolve() / ".git"
    if not dot.is_file():
        return False
    admin = pathlib.Path(dot.read_text(encoding="utf-8").strip().removeprefix("gitdir: "))
    gitdir = admin / "gitdir"
    return gitdir.is_file() and gitdir.read_text(encoding="utf-8").strip() == str(dot)


def via_srt(line: str) -> bool:
    """Whether a line of the stub srt's log starts with `--settings WT_PROFILE -- git` and WT_OPTIONS."""
    return line.split()[: len(WT_BOXED) - 1] == WT_BOXED[1:]


def stage_empty() -> bool:
    """Whether the staging directory WT_STAGE is an empty directory."""
    return stage_state(pathlib.Path(WT_STAGE)) == (0o700, [])


def said(proc: subprocess.CompletedProcess[str] | None) -> str:
    """The exit status, stdout and stderr of `proc`, or `timeout`."""
    return "timeout" if proc is None else f"exit {proc.returncode}, {proc.stdout!r}, {proc.stderr!r}"


def last(proc: subprocess.CompletedProcess[str] | None) -> str:
    """The last line of the stderr of `proc`."""
    return (proc.stderr.splitlines() or [""])[-1] if proc is not None else ""


def create(name: str) -> dict[str, str]:
    """The payload of a create of the worktree `name` of `Repo`."""
    return {"hook_event_name": "WorktreeCreate", "cwd": WT_REPO, "name": name}


def remove(name: str) -> dict[str, str]:
    """The payload of a remove of the worktree `Repo-<name>`."""
    return {"hook_event_name": "WorktreeRemove", "worktree_path": f"{WT_ROOT}/Repo-{name}"}


def inprocess(
    hook: types.ModuleType, work: Callable[[], object], *patches: contextlib.AbstractContextManager[object]
) -> tuple[str, list[list[str]]]:
    """`work` in this process with the hook's ROOT, RESEARCH and SRT those of the fixture, and
    `patches`: its outcome, and the arguments of each process that the hook started."""
    seen: list[list[str]] = []
    real = subprocess.Popen

    def record(args: list[str], **kwargs: Any) -> subprocess.Popen[str]:
        seen.append([str(a) for a in args])
        return real(args, **kwargs)

    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.dict(os.environ, WT_ENV, clear=True))
        stack.enter_context(mock.patch.object(subprocess, "Popen", side_effect=record))
        stack.enter_context(mock.patch.object(hook, "RESEARCH", pathlib.Path(WT_R)))
        stack.enter_context(mock.patch.object(hook, "ROOT", pathlib.Path(WT_ROOT)))
        stack.enter_context(mock.patch.object(hook, "SRT", pathlib.Path(WT_SRT), create=True))
        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        for patch in patches:
            stack.enter_context(patch)
        try:
            outcome = f"done: {work()}"
        except (hook.Refusal, hook.HarnessError, TypeError, AttributeError, OSError) as err:
            outcome = f"refused: {err}"
    return outcome, seen


def boxed_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """`worktree.py --boxed <profile>` with the stub srt: a create and a remove of `Repo` through
    the staging directory, every git under srt; then `boxed_recorded_cases`, `boxed_device_cases`,
    `boxed_step_cases`, `boxed_dirty_case` and `boxed_undo_case`."""
    marker = pathlib.Path(WT_MARKER)
    final = pathlib.Path(WT_ROOT, "Repo-boxed")
    manifest = 'manifest_format = "2.0"\n'
    source = pathlib.Path(WT_REPO, "Manifest.toml")
    source.write_text(manifest, encoding="utf-8")
    try:
        proc, started, boxed = boxed_run(create("boxed"))
    finally:
        source.unlink()
    seeded = final / "Manifest.toml"
    report(
        seeded.is_file()
        and seeded.read_text(encoding="utf-8") == manifest
        and any(
            line.startswith(f"--settings {WT_PROFILE} -- {sys.executable} -I -S - ")
            and line.endswith(f" {WT_STAGE}/Repo-boxed")
            for line in boxed
        ),
        "the compatible manifest is seeded through srt before the worktree leaves the stage",
    )
    seeded.unlink(missing_ok=True)
    boxed = [line for line in boxed if not line.startswith(f"--settings {WT_PROFILE} -- {sys.executable} ")]
    report(
        proc is not None
        and proc.returncode == 0
        and pathlib.Path(proc.stdout.strip()) == final
        and final.is_dir()
        and listed(final)
        and linked(final)
        and stage_empty()
        and not marker.exists(),
        f"a boxed create prints the final path; the worktree is there, registered, its .git file and "
        f"admin gitdir name each other, the staging directory is empty, and no post-checkout ran: "
        f"{said(proc)}, listed {listed(final)}, linked {linked(final)}, "
        f"stage {stage_state(pathlib.Path(WT_STAGE))}",
    )
    adds = [line for line in boxed if " worktree add " in line]
    report(
        boxed
        and len(boxed) == len(started)
        and all(via_srt(line) for line in boxed)
        and any(" config --file " in line for line in boxed),
        f"every git of a boxed create runs as {' '.join(WT_BOXED)}, the config read included: "
        f"{len(started)} gits, {boxed}",
    )
    report(
        len(adds) == 1 and f" {WT_STAGE}/Repo-boxed " in f"{adds[0]} ",
        f"the boxed worktree add names its path below the staging directory {WT_STAGE}: {adds}",
    )
    proc, started, boxed = boxed_run(remove("boxed"))
    removes = [line for line in boxed if " worktree remove " in line]
    report(
        proc is not None
        and proc.returncode == 0
        and not final.exists(follow_symlinks=False)
        and not listed(final)
        and stage_empty()
        and boxed
        and len(boxed) == len(started)
        and all(via_srt(line) for line in boxed)
        and len(removes) == 1
        and removes[0].endswith(f" worktree remove {WT_STAGE}/Repo-boxed"),
        f"a boxed remove runs every git under srt, removes the worktree below the staging directory, and "
        f"the worktree is gone: {said(proc)}, {boxed}",
    )
    boxed_recorded_cases(hook, report)
    boxed_device_cases(hook, report)
    boxed_step_cases(report)
    boxed_dirty_case(report)
    boxed_undo_case(hook, report)


def boxed_undo_case(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """`undo` where the directory that the child made cannot be removed, as a process that a config
    started can leave a directory of mode 500 with a file in it: one stderr line names the directory
    and the error, `git worktree prune` still runs after the failed removal, and no exception leaves
    `undo`."""
    made = pathlib.Path(FIXTURE.name, "wt-undo", "Repo-locked")
    locked = made / "locked"
    locked.mkdir(parents=True)
    (locked / "file").write_text("locked\n", encoding="utf-8")
    calls: list[str] = []

    def clean() -> None:
        calls.append(f"discard {made}")
        with contextlib.ExitStack() as handles:
            fd = hook.directory(made.parent, handles)
            hook.discard(made, fd, made.stat(), pathlib.Path(WT_STAGE))

    def record(*args: str, **kwargs: object) -> subprocess.CompletedProcess[str]:
        del kwargs
        calls.append(" ".join(args))
        return subprocess.CompletedProcess(list(args), 0, "", "")

    err = io.StringIO()
    locked.chmod(0o500)  # not private: a directory whose file rmtree cannot remove
    try:
        with (
            mock.patch.object(hook, "run_git", record),
            contextlib.redirect_stderr(err),
        ):
            hook.undo(pathlib.Path(WT_REPO), clean, pathlib.Path(WT_PROFILE))
    except OSError as raised:
        outcome = f"raised: {raised!r}"
    else:
        outcome = "returned"
    finally:
        kept = list(pathlib.Path(WT_STAGES).glob(f"rollback-*/{made.name}/locked"))
        for path in [locked, *kept]:
            if path.is_dir():
                path.chmod(0o700)  # not private: restoring fixture directory permissions for cleanup
    lines = [line for line in err.getvalue().splitlines() if str(made) in line]
    report(
        outcome == "returned"
        and len(lines) == 1
        and "Permission denied" in lines[0]
        and calls == [f"discard {made}", "worktree prune"]
        and len(kept) == 1
        and (kept[0] / "file").is_file(),
        f"undo where the directory it made cannot be removed writes one line that names it and the "
        f"error, runs `git worktree prune` after it, and raises nothing: {outcome}, {err.getvalue()!r}, "
        f"{calls}",
    )
    shutil.rmtree(made.parent)
    for path in kept:
        shutil.rmtree(path.parent.parent)


def boxed_recorded_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """Every Git and manifest process of a boxed create and remove uses the same srt profile."""
    profile = pathlib.Path(WT_PROFILE)

    def recorded() -> object:
        path = hook.create(create("boxrec"), profile=profile)
        hook.remove({"worktree_path": str(path)}, profile=profile)
        return path

    outcome, seen = inprocess(hook, recorded)
    gits = [a for a in seen if a[: len(WT_BOXED)] == WT_BOXED]
    worker = [
        *WT_BOXED[:4],
        sys.executable,
        "-I",
        "-S",
        "-",
        str(pathlib.Path(WT_REPO).resolve()),
        f"{WT_STAGE}/Repo-boxrec",
    ]
    report(
        outcome.startswith("done: ")
        and [a for a in seen if a not in gits] == [worker]
        and any(a[len(WT_BOXED) : len(WT_BOXED) + 2] == ["config", "--file"] for a in gits),
        f"the config read, other git commands and manifest worker use the same srt profile: {outcome}, {seen}",
    )
    verbs = {" ".join(a[len(WT_BOXED) : len(WT_BOXED) + 2]): a[len(WT_BOXED) + 2 :] for a in gits}
    add = verbs.get("worktree add", [])
    report(
        any(x == f"{WT_STAGE}/Repo-boxrec" for x in add),
        f"the boxed worktree add, recorded, names {WT_STAGE}/Repo-boxrec: {add}",
    )
    report(
        verbs.get("worktree remove") == [f"{WT_STAGE}/Repo-boxrec"],
        f"the boxed worktree remove, recorded, names {WT_STAGE}/Repo-boxrec: {verbs.get('worktree remove')}",
    )


def boxed_device_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """Refuse mismatched devices and a symlink ROOT before running Git add."""
    profile = pathlib.Path(WT_PROFILE)
    real_fstat = os.fstat
    stage_stat = pathlib.Path(WT_STAGE).stat()

    def devices(fd: int) -> os.stat_result | types.SimpleNamespace:
        info = real_fstat(fd)
        return types.SimpleNamespace(st_dev=info.st_dev + 1) if os.path.samestat(info, stage_stat) else info

    def refused_create(
        name: str, words: tuple[str, ...], *patches: contextlib.AbstractContextManager[object]
    ) -> None:
        outcome, seen = inprocess(hook, lambda: hook.create(create(name), profile=profile), *patches)
        verbs = [" ".join(a[len(WT_BOXED) : len(WT_BOXED) + 2]) for a in seen]
        word = " and ".join(words)
        report(
            outcome.startswith("refused: ")
            and all(w in outcome for w in words)
            and "worktree add" not in verbs
            and "worktree prune" in verbs
            and all(a[: len(WT_BOXED)] == WT_BOXED for a in seen)
            and not pathlib.Path(WT_ROOT, f"Repo-{name}").exists(follow_symlinks=False)
            and stage_empty(),
            f"a boxed create {name}: refused with a line that names {word}, no worktree add, a worktree "
            f"prune under srt, no worktree, an empty staging directory: {outcome}, {verbs}",
        )

    two = mock.patch.object(os, "fstat", devices)
    refused_create("twodevices", (WT_STAGE, WT_ROOT), two)
    root_link = pathlib.Path(WT_HOME, "root-link")
    root_link.symlink_to(WT_ROOT)
    refused_create("rootlink", (str(root_link),), mock.patch.object(hook, "ROOT", root_link))
    boxed_edge_cases(hook, report)


def boxed_edge_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """The decided edges of a boxed create and remove, in this process: a staging directory that is
    a link; a ROOT that is missing, which the child makes, and a ROOT below a directory that is
    missing, which it does not make; a rename that fails, as across devices; a final directory that
    is replaced after the rename; and a refused remove whose rename back fails."""
    profile = pathlib.Path(WT_PROFILE)
    target = pathlib.Path(FIXTURE.name, "wt-stage-target")
    target.mkdir()
    linked_stage = pathlib.Path(WT_STAGES, "linked")
    linked_stage.symlink_to(target)
    outcome, seen = inprocess(
        hook, lambda: hook.create(create("stagelink"), profile=linked_stage.with_suffix(".json"))
    )
    report(
        outcome.startswith("refused: ")
        and str(linked_stage) in outcome
        and not any(" ".join(a[len(WT_BOXED) : len(WT_BOXED) + 2]) == "worktree add" for a in seen)
        and not any(target.iterdir())
        and not pathlib.Path(WT_ROOT, "Repo-stagelink").exists(follow_symlinks=False),
        f"a boxed create whose staging directory is a link: refused with a line that names it, and no "
        f"worktree add: {outcome}",
    )

    fresh = pathlib.Path(WT_R, "fresh-root")

    def made_and_removed() -> object:
        path = hook.create(create("freshroot"), profile=profile)
        listed_path = listed(path)
        hook.remove({"worktree_path": str(path)}, profile=profile)
        return f"{path} listed {listed_path}"

    outcome, _ = inprocess(hook, made_and_removed, mock.patch.object(hook, "ROOT", fresh))
    report(
        outcome == f"done: {fresh}/Repo-freshroot listed True" and fresh.is_dir() and stage_empty(),
        f"a boxed create where the worktrees' root is missing makes it and the worktree in it: {outcome}",
    )
    absent = pathlib.Path(WT_HOME, "absent", ".worktrees")
    outcome, _ = inprocess(
        hook,
        lambda: hook.create(create("absentroot"), profile=profile),
        mock.patch.object(hook, "ROOT", absent),
    )
    report(
        outcome.startswith("refused: ")
        and str(absent) in outcome
        and not absent.parent.exists()
        and stage_empty(),
        f"a boxed create whose worktrees' root lies in a directory that is missing makes neither: {outcome}",
    )

    real_rename = os.rename

    def exdev(source: str, target: str, **fds: int) -> None:
        if fds.get("dst_dir_fd") is not None and os.path.samestat(
            os.fstat(fds["dst_dir_fd"]), pathlib.Path(WT_ROOT).stat()
        ):
            raise OSError(errno.EXDEV, "Invalid cross-device link", source, None, target)
        real_rename(source, target, **fds)

    outcome, seen = inprocess(
        hook,
        lambda: hook.create(create("exdev"), profile=profile),
        mock.patch.object(os, "rename", exdev),
    )
    report(
        outcome.startswith("refused: ")
        and "cannot be renamed" in outcome
        and "Invalid cross-device link" in outcome
        and any(" ".join(a[len(WT_BOXED) : len(WT_BOXED) + 2]) == "worktree prune" for a in seen)
        and not pathlib.Path(WT_ROOT, "Repo-exdev").exists(follow_symlinks=False)
        and stage_empty(),
        f"a boxed create whose rename fails across devices: refused with the error, nothing copied, the "
        f"staged worktree removed and pruned: {outcome}",
    )

    real_move = hook.move
    replacement = pathlib.Path(WT_ROOT, "Repo-raced")

    def raced(source: pathlib.Path, target: pathlib.Path, **fds: object) -> None:
        real_move(source, target, **fds)
        moved = target.with_name(f"{target.name}-moved")
        target.rename(moved)
        target.mkdir()
        (target / "keep").touch()
        shutil.rmtree(moved)

    outcome, _ = inprocess(
        hook, lambda: hook.create(create("raced"), profile=profile), mock.patch.object(hook, "move", raced)
    )
    report(
        outcome.startswith("refused: ")
        and "Repo-raced is no longer the expected directory" in outcome
        and (replacement / "keep").is_file()
        and stage_empty(),
        f"a boxed create whose final directory is replaced after the rename leaves the replacement alone: {outcome}",
    )
    shutil.rmtree(replacement)
    boxed_parent_case(hook, report)

    stuck = pathlib.Path(WT_ROOT, "Repo-stuck")
    outcome, _ = inprocess(hook, lambda: hook.create(create("stuck"), profile=profile))
    (stuck / "change.txt").write_text("a change\n", encoding="utf-8")

    def back_fails(source: pathlib.Path, target: pathlib.Path, **fds: object) -> None:
        if str(source).startswith(WT_STAGE):
            raise hook.Refusal(f"{source} cannot be renamed to {target}: refused by the probe")
        real_move(source, target, **fds)

    outcome, _ = inprocess(
        hook,
        lambda: hook.remove({"worktree_path": str(stuck)}, profile=profile),
        mock.patch.object(hook, "move", back_fails),
    )
    staged = pathlib.Path(WT_STAGE, "Repo-stuck")
    report(
        outcome.startswith("refused: ")
        and f"the worktree stays at {staged}" in outcome
        and (staged / "change.txt").is_file(),
        f"a refused boxed remove whose rename back fails: refused with a line that names the staged "
        f"path, where the worktree stays: {outcome}",
    )
    if staged.is_dir():
        staged.rename(stuck)
        (stuck / "change.txt").unlink()
        subprocess.run(
            ["git", "-C", WT_REPO, "worktree", "repair", str(stuck)],  # noqa: S607 -- the `git` on PATH
            capture_output=True,
            env=WORKTREE_ENV,
            timeout=60,
            check=False,
        )
        outcome, _ = inprocess(hook, lambda: hook.remove({"worktree_path": str(stuck)}, profile=profile))
    report(
        not stuck.exists(follow_symlinks=False) and stage_empty(),
        f"that worktree, moved back by the probe, is removed: {outcome}",
    )
    boxed_swap_case(hook, report)


def boxed_parent_case(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """Rollback still addresses the original parent after its pathname changes."""
    root = pathlib.Path(WT_ROOT)
    aside = root.with_name("original-worktrees")
    final = root / "Repo-rollback"
    old_final = aside / final.name
    profile = pathlib.Path(WT_PROFILE)
    real_git = hook.git

    def refuse_repair(*args: str, **kwargs: object) -> str:
        if args == ("worktree", "repair", str(final)):
            root.rename(aside)
            final.mkdir(parents=True)
            (final / "keep").touch()
            raise hook.Refusal("repair refused by the probe")
        return real_git(*args, **kwargs)

    try:
        outcome, _ = inprocess(
            hook,
            lambda: hook.create(create("rollback"), profile=profile),
            mock.patch.object(hook, "git", refuse_repair),
        )
        report(
            outcome == "refused: repair refused by the probe"
            and (final / "keep").is_file()
            and not old_final.exists()
            and stage_empty(),
            f"create rollback cleans up through the pinned worktree root: {outcome}",
        )
    finally:
        if aside.is_dir():
            shutil.rmtree(root)
            aside.rename(root)


def boxed_swap_case(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """A boxed remove whose staged worktree becomes a link to another worktree right after the
    rename, as a process that a config started could make it: refused before any git runs on the
    staged path, and the other worktree stays, registered."""
    profile = pathlib.Path(WT_PROFILE)
    victim = pathlib.Path(WT_ROOT, "Repo-victim")
    racer = pathlib.Path(WT_ROOT, "Repo-racer")
    staged = pathlib.Path(WT_STAGE, "Repo-racer")
    aside = pathlib.Path(FIXTURE.name, "wt-racer-aside")
    made = [
        inprocess(hook, lambda name=name: hook.create(create(name), profile=profile))[0]
        for name in ("victim", "racer")
    ]
    real_move = hook.move

    def swapped(source: pathlib.Path, target: pathlib.Path, **fds: object) -> None:
        real_move(source, target, **fds)
        if target == staged:
            target.rename(aside)
            target.symlink_to(victim)

    outcome, seen = inprocess(
        hook,
        lambda: hook.remove({"worktree_path": str(racer)}, profile=profile),
        mock.patch.object(hook, "move", swapped),
    )
    on_staged = [a[len(WT_BOXED) :] for a in seen if str(staged) in a]
    report(
        outcome.startswith("refused: ")
        and not on_staged
        and victim.is_dir()
        and listed(victim)
        and linked(victim),
        f"a boxed remove whose staged worktree becomes a link to another worktree: refused before any "
        f"git on the staged path, and the other worktree stays: {made}, {outcome}, {on_staged}",
    )
    if staged.is_symlink():
        staged.unlink()
    if aside.is_dir():
        aside.rename(racer)
        subprocess.run(
            ["git", "-C", WT_REPO, "worktree", "repair", str(racer)],  # noqa: S607 -- the `git` on PATH
            capture_output=True,
            env=WORKTREE_ENV,
            timeout=60,
            check=False,
        )
    for path in (racer, victim):
        inprocess(hook, lambda path=path: hook.remove({"worktree_path": str(path)}, profile=profile))
    report(
        not racer.exists(follow_symlinks=False)
        and not victim.exists(follow_symlinks=False)
        and stage_empty(),
        "the probe removes both worktrees of that case",
    )


def boxed_step_cases(report: Callable[[object, str], None]) -> None:
    """A boxed create where srt is no executable file, which starts no git; and one per step that the
    stub srt breaks (STUB_SRT): each exits 1 with a line that names its cause, leaves no worktree
    at the final path and nothing in the staging directory, and runs a `worktree prune` under
    srt; where the `worktree add` fails, the branch that the create made is deleted under srt."""
    srt = pathlib.Path(WT_SRT)
    aside = srt.with_name("srt-aside")
    for label in ("a file that is not executable", "a directory"):
        if label == "a directory":
            srt.rename(aside)
            srt.mkdir(mode=0o755)
        else:
            srt.chmod(0o644)
        try:
            proc, started, boxed = boxed_run(create("nosrt"))
        finally:
            if label == "a directory":
                srt.rmdir()
                aside.rename(srt)
            srt.chmod(0o755)
        report(
            proc is not None
            and proc.returncode == 1
            and proc.stderr
            == f"worktree hook: {WT_SRT} is not an executable file; a boxed child runs every git in srt\n"
            and not started
            and not boxed
            and not pathlib.Path(WT_ROOT, "Repo-nosrt").exists(follow_symlinks=False)
            and stage_empty(),
            f"a boxed create where srt is {label}: exits 1 with the one line that names {WT_SRT}, before "
            f"any git: {said(proc)}, {started}",
        )

    found = pathlib.Path(WT_STAGE, "Repo-found")
    found.mkdir()
    (found / "keep").write_text("keep\n", encoding="utf-8")
    proc, _, boxed = boxed_run(create("found"))
    report(
        proc is not None
        and proc.returncode == 1
        and f"{WT_STAGE}/Repo-found exists" in last(proc)
        and (found / "keep").read_text(encoding="utf-8") == "keep\n"
        and not any(" worktree add " in line for line in boxed)
        and not pathlib.Path(WT_ROOT, "Repo-found").exists(follow_symlinks=False),
        f"a boxed create whose staged path exists already: exits 1 with a line that names it, runs no "
        f"worktree add, and leaves what it found: {said(proc)}",
    )
    shutil.rmtree(found)

    empty = pathlib.Path(FIXTURE.name, "wt-empty")
    for mode, name, word in [
        ("fail-add", "failadd", "exited 3"),
        ("link-after-add", "linkadd", f"{WT_STAGE}/Repo-linkadd is a symbolic link"),
        ("final-after-add", "finaladd", f"{WT_ROOT}/Repo-finaladd exists;"),
        ("wrong-git", "wronggit", "Repo-wronggit/.git names"),
    ]:
        proc, started, boxed = boxed_run(create(name), mode)
        path = pathlib.Path(WT_ROOT, f"Repo-{name}")
        if mode == "final-after-add":
            left = path.is_dir() and not path.is_symlink() and [p.name for p in path.iterdir()] == ["found"]
        else:
            left = not path.exists(follow_symlinks=False)
        if mode == "fail-add":
            deletes = [line for line in boxed if " branch -D " in line]
            report(
                fixture_git("rev-parse", "--verify", "--quiet", f"refs/heads/{name}").returncode == 1
                and len(deletes) == 1
                and via_srt(deletes[0])
                and deletes[0].endswith(f" branch -D {name}"),
                f"a boxed create of a new branch whose worktree add fails deletes the branch under srt: "
                f"{said(proc)}, {deletes}",
            )
        report(
            proc is not None
            and proc.returncode == 1
            and word in last(proc)
            and left
            and not listed(path)
            and stage_empty()
            and not any(empty.iterdir())
            and any(" worktree prune" in line and via_srt(line) for line in boxed),
            f"a boxed create whose stub srt does {mode}: exits 1 with a line that names {word}, leaves no "
            f"worktree at the final path and nothing in the staging directory, and runs a worktree prune "
            f"under srt: {said(proc)}, stage {stage_state(pathlib.Path(WT_STAGE))}, {boxed[-2:]}",
        )
        if mode == "final-after-add" and path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)


def boxed_dirty_case(report: Callable[[object, str], None]) -> None:
    """A boxed remove of a worktree with a change: exits 1 with git's reason, and the worktree is
    back at its path, registered; without the change, the remove succeeds."""
    dirty = pathlib.Path(WT_ROOT, "Repo-dirty")
    proc, _, _ = boxed_run(create("dirty"))
    made = proc is not None and proc.returncode == 0 and dirty.is_dir()
    if made:
        (dirty / "change.txt").write_text("a change\n", encoding="utf-8")
    proc, _, _ = boxed_run(remove("dirty"))
    report(
        made
        and proc is not None
        and proc.returncode == 1
        and "untracked" in proc.stderr
        and (dirty / "change.txt").is_file()
        and listed(dirty)
        and linked(dirty)
        and stage_empty(),
        f"a boxed remove of a worktree with a change exits 1 with git's reason, and the worktree is back "
        f"at its path, registered: {said(proc)}, listed {listed(dirty)}, linked {linked(dirty)}, stage "
        f"{stage_state(pathlib.Path(WT_STAGE))}",
    )
    if made:
        (dirty / "change.txt").unlink()
        proc, _, _ = boxed_run(remove("dirty"))
        report(
            proc is not None and proc.returncode == 0 and not dirty.exists(follow_symlinks=False),
            f"the boxed remove of that worktree without its change removes it: {said(proc)}",
        )


class FakeGit:
    """A git that `run_git` starts in place of a real one, and that runs until its group is stopped:
    its `communicate` appends its timeout to `waits` and raises subprocess.TimeoutExpired with
    `args` for each wait of `tick` seconds, the waits of `run_git`, and for each of its first
    `timeouts` other waits, those of the group stop; then it returns no output. It starts no
    process; its `pid` reaches only the `os.killpg` recorder of a case, never the real `os.killpg`."""

    pid = 99999

    def __init__(
        self, args: list[str], timeouts: int, waits: list[float | None], tick: float | None = None
    ) -> None:
        self.args = args
        self.timeouts = timeouts
        self.waits = waits
        self.tick = tick
        self.returncode: int | None = None

    def communicate(self, timeout: float | None = None) -> tuple[str, str]:
        self.waits.append(timeout)
        if timeout is not None and timeout == self.tick:
            raise subprocess.TimeoutExpired(self.args, timeout)
        if self.timeouts > 0:
            self.timeouts -= 1
            raise subprocess.TimeoutExpired(self.args, timeout or 0)
        self.returncode = -signal.SIGTERM
        return "", ""


def run_git_timeout_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """`run_git` in this process with `subprocess.Popen` patched to start a FakeGit and `os.killpg`
    patched to a recorder: the hook waits for git in waits of TICK seconds up to LOCAL seconds; a
    git that times out, with a profile and without, gets SIGTERM to its process group and, where it
    outlives GRACE seconds, SIGKILL; a group that is gone or that holds only the unreaped child is
    no error; and `run_git` raises the subprocess.TimeoutExpired of the git command with LOCAL. A
    program that cannot start is a Refusal that names it."""
    profile = pathlib.Path(WT_PROFILE)
    repo = pathlib.Path(WT_REPO)
    grace = getattr(hook, "GRACE", None)
    tick: float | None = getattr(hook, "TICK", None)
    local: int = hook.LOCAL
    ticks: list[float | None] = [tick] * math.ceil(local / tick) if tick else []
    term, kill = signal.SIGTERM, signal.SIGKILL
    for label, given, timeouts, failure, want in [
        ("with a profile", profile, 0, None, [term]),
        ("without a profile", None, 0, None, [term]),
        ("that outlives the SIGTERM", None, 1, None, [term, kill]),
        ("whose group is gone", profile, 1, ProcessLookupError, [term, kill]),
        ("whose group holds only the unreaped child", None, 0, PermissionError, [term]),
    ]:
        starts: list[object] = []
        waits: list[float | None] = []
        signals: list[tuple[int, int]] = []

        def start(
            args: list[str], timeouts: int = timeouts, waits: list[float | None] = waits, **kwargs: Any
        ) -> FakeGit:
            starts.append(kwargs.get("start_new_session"))
            return FakeGit([str(a) for a in args], timeouts, waits, tick)

        def killpg(
            pid: int,
            signum: int,
            signals: list[tuple[int, int]] = signals,
            failure: type[OSError] | None = failure,
        ) -> None:
            signals.append((pid, signum))
            if failure is not None:
                raise failure(errno.ESRCH if failure is ProcessLookupError else errno.EPERM, "by the probe")

        with (
            mock.patch.object(subprocess, "Popen", side_effect=start),
            mock.patch.object(os, "killpg", side_effect=killpg),
            mock.patch.object(hook, "SRT", pathlib.Path(WT_SRT), create=True),
        ):
            try:
                hook.run_git("status", repo=repo, profile=given)
                outcome: object = "returned"
            except subprocess.TimeoutExpired as err:
                outcome = err
            except (hook.Refusal, OSError, TypeError, AttributeError) as err:
                outcome = f"raised {err!r}"
        command = [str(c) for c in outcome.cmd] if isinstance(outcome, subprocess.TimeoutExpired) else []
        report(
            isinstance(outcome, subprocess.TimeoutExpired)
            and "git" in command
            and outcome.timeout == hook.LOCAL
            and starts == [True]
            and signals == [(FakeGit.pid, signum) for signum in want]
            and grace == 5
            and tick == 0.25
            and waits == [*ticks, *[grace] * len(want)],
            f"run_git {label}, whose git times out: started in a session of its own, waited for in "
            f"waits of TICK (0.25) seconds up to LOCAL, {want} to its process group, GRACE (5) "
            f"seconds after each, and the git command's TimeoutExpired with LOCAL: {outcome!r}, "
            f"start_new_session {starts}, signals {signals}, waits {len(waits)}: {sorted(set(map(str, waits)))}",
        )
    for given, program, error in [
        (profile, WT_SRT, FileNotFoundError(errno.ENOENT, "No such file or directory", WT_SRT)),
        (None, "git", PermissionError(errno.EACCES, "Permission denied")),
    ]:
        with (
            mock.patch.object(subprocess, "Popen", side_effect=error),
            mock.patch.object(hook, "SRT", pathlib.Path(WT_SRT), create=True),
        ):
            try:
                hook.run_git("status", repo=repo, profile=given)
                said = "returned"
            except hook.Refusal as err:
                said = f"refused: {err}"
            except OSError as err:
                said = f"passed through: {err!r}"
        report(
            said.startswith("refused: ") and program in said,
            f"run_git whose {program} cannot start with {type(error).__name__}: a Refusal that names "
            f"{program}: {said}",
        )


class InterruptedGit(FakeGit):
    """A FakeGit whose first `communicate` calls `interrupt`, as a signal that arrives while the
    hook waits for git, and whose later calls return no output."""

    def __init__(self, args: list[str], waits: list[float | None], interrupt: Callable[[], None]) -> None:
        super().__init__(args, 0, waits)
        self.interrupt = interrupt

    def communicate(self, timeout: float | None = None) -> tuple[str, str]:
        first = not self.waits
        self.waits.append(timeout)
        if first:
            self.interrupt()
        return "", ""


class TwiceSignalledGit(InterruptedGit):
    """An InterruptedGit whose second `communicate`, the wait of the group stop after its SIGTERM,
    calls `again`, as a second signal, and then raises subprocess.TimeoutExpired, as a git that
    outlives the SIGTERM; its third call returns no output."""

    def __init__(
        self,
        args: list[str],
        waits: list[float | None],
        interrupt: Callable[[], None],
        again: Callable[[], None],
    ) -> None:
        super().__init__(args, waits, interrupt)
        self.again = again

    def communicate(self, timeout: float | None = None) -> tuple[str, str]:
        if len(self.waits) == 1:
            self.waits.append(timeout)
            self.again()
            raise subprocess.TimeoutExpired(self.args, timeout or 0)
        return super().communicate(timeout)


def run_git_signal_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """A signal while the hook waits for git, with `subprocess.Popen` patched to start an
    InterruptedGit and `os.killpg` to a recorder: a KeyboardInterrupt in `run_git` stops git's
    process group and passes on; `main` on a create, for SIGTERM and for SIGHUP, whose git calls
    the handler of that signal, stops the group, raises SystemExit with 128 + the signal's
    number, and leaves the handlers as they were before it. A SIGHUP after the SIGTERM, or a
    SIGTERM after the SIGHUP, while the group stop waits for a git that outlives its SIGTERM
    (TwiceSignalledGit), does not end the stop before its SIGKILL."""
    repo = pathlib.Path(WT_REPO)

    def interrupt() -> None:
        raise KeyboardInterrupt

    def handler_of(signum: int) -> Callable[[], None]:
        def call() -> None:
            handler = signal.getsignal(signum)
            if callable(handler):
                handler(signum, None)

        return call

    term, hup, kill = signal.SIGTERM, signal.SIGHUP, signal.SIGKILL
    runs: list[
        tuple[str, Callable[[], object], Callable[[], None], Callable[[], None] | None, int | None]
    ] = [
        ("KeyboardInterrupt", lambda: hook.run_git("status", repo=repo), interrupt, None, None),
        *[(signum.name, hook.main, handler_of(signum), None, 128 + signum) for signum in (term, hup)],
        *[
            (
                f"{first.name} and then a {second.name} within GRACE",
                hook.main,
                handler_of(first),
                handler_of(second),
                128 + first,
            )
            for first, second in ((term, hup), (hup, term))
        ],
    ]
    for label, work, call, again, code in runs:
        signals: list[tuple[int, int]] = []
        waits: list[float | None] = []
        before = {s: signal.getsignal(s) for s in (term, hup)}

        def start(
            args: list[str],
            waits: list[float | None] = waits,
            call: Callable[[], None] = call,
            again: Callable[[], None] | None = again,
            **_: Any,
        ) -> InterruptedGit:
            if again is None:
                return InterruptedGit([str(a) for a in args], waits, call)
            return TwiceSignalledGit([str(a) for a in args], waits, call, again)

        def killpg(pid: int, signum: int, signals: list[tuple[int, int]] = signals) -> None:
            signals.append((pid, signum))

        payload = json.dumps(create("signalled"))
        with (
            mock.patch.object(subprocess, "Popen", side_effect=start),
            mock.patch.object(os, "killpg", side_effect=killpg),
            mock.patch.dict(os.environ, WT_ENV, clear=True),
            mock.patch.object(sys, "stdin", io.StringIO(payload)),
            mock.patch.object(hook, "RESEARCH", pathlib.Path(WT_R)),
            mock.patch.object(hook, "ROOT", pathlib.Path(WT_ROOT)),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            try:
                outcome: object = f"returned {work()!r}"
            except KeyboardInterrupt:
                outcome = "KeyboardInterrupt"
            except SystemExit as raised:
                outcome = raised.code
        after = {s: signal.getsignal(s) for s in (term, hup)}
        want = "KeyboardInterrupt" if code is None else code
        stops = [(FakeGit.pid, term)] if again is None else [(FakeGit.pid, term), (FakeGit.pid, kill)]
        tick = getattr(hook, "TICK", None)
        report(
            outcome == want and signals[: len(stops)] == stops and after == before and waits[:1] == [tick],
            f"a {label} while the hook waits for git, whose handler runs when a wait of TICK seconds "
            f"ends, stops git's process group with {stops} and ends with {want}, and the signal "
            f"handlers are those of before: {outcome}, {signals}, first wait {waits[:1]}, "
            f"{'kept' if after == before else (before, after)}",
        )


def interrupted_state_case(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """After `interrupted` raised SystemExit for a SIGTERM, the handler of SIGTERM and of SIGHUP is
    each a callable other than SIG_IGN that returns None and raises nothing when called; the
    handlers of before are restored."""
    term, hup = signal.SIGTERM, signal.SIGHUP
    before = {s: signal.getsignal(s) for s in (term, hup)}
    called: dict[str, str] = {}
    try:
        try:
            hook.interrupted(term, None)
            raised = "returned"
        except SystemExit as err:
            raised = f"SystemExit({err.code})"
        for s in (term, hup):
            handler = signal.getsignal(s)
            if handler is signal.SIG_IGN or not callable(handler):
                called[s.name] = f"{handler!r}"
                continue
            try:
                called[s.name] = f"returned {handler(s, None)!r}"
            except SystemExit as err:
                called[s.name] = f"raised {err!r}"
    finally:
        for s, handler in before.items():
            if handler is not None:
                signal.signal(s, handler)
    report(
        raised == f"SystemExit({128 + term})"
        and called == {"SIGTERM": "returned None", "SIGHUP": "returned None"},
        f"after interrupted, SIGTERM and SIGHUP have a handler that does nothing, not SIG_IGN: "
        f"{raised}, {called}",
    )


def interrupted_child_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """After `interrupted` raised SystemExit, a git that `run_git` starts, as undo's prune while that
    SystemExit unwinds, has the default handlers: a stub srt that sends itself SIGTERM and then
    SIGHUP ends on the SIGTERM, and one that sends SIGHUP first ends on the SIGHUP. The stub runs in
    a session of its own, so its signals do not reach the probe."""
    term, hup = signal.SIGTERM, signal.SIGHUP
    stub = pathlib.Path(WT_HOME, ".local", "bin", "srt-signalled")
    try:
        for first, second in ((term, hup), (hup, term)):
            stub.write_text(
                f"#!/bin/sh\nkill -{first.name[3:]} $$\nkill -{second.name[3:]} $$\necho alive\n",
                encoding="utf-8",
            )
            stub.chmod(0o755)
            before = {s: signal.getsignal(s) for s in (term, hup)}
            outcome = "no SystemExit"
            try:
                try:
                    hook.interrupted(term, None)
                except SystemExit:
                    with mock.patch.object(hook, "SRT", stub, create=True):
                        proc = hook.run_git(
                            "worktree", "prune", repo=pathlib.Path(WT_REPO), profile=pathlib.Path(WT_PROFILE)
                        )
                    outcome = f"exit {proc.returncode}, stdout {proc.stdout!r}"
                    good = proc.returncode == -first and "alive" not in proc.stdout
                else:
                    good = False
            finally:
                for s, handler in before.items():
                    if handler is not None:
                        signal.signal(s, handler)
            report(
                good,
                f"a git that the hook starts after interrupted ends on its own {first.name} and then "
                f"{second.name} with the default handler: {outcome}",
            )
    finally:
        stub.unlink(missing_ok=True)


# Where a case moves the stub srt WT_SRT aside, so that it cannot start.
WT_SRT_GONE = WT_SRT + "-gone"


def srt_away() -> None:
    """Move the stub srt aside to WT_SRT_GONE."""
    pathlib.Path(WT_SRT).rename(WT_SRT_GONE)


def srt_back() -> None:
    """Move the stub srt back from WT_SRT_GONE, where a case moved it there."""
    aside, srt = pathlib.Path(WT_SRT_GONE), pathlib.Path(WT_SRT)
    if aside.exists(follow_symlinks=False) and not srt.exists(follow_symlinks=False):
        aside.rename(srt)


def hooked(text: str) -> list[str]:
    """The lines of `text` that the worktree hook writes, `worktree hook: …`."""
    return [line for line in text.splitlines() if line.startswith("worktree hook: ")]


def unstage(path: pathlib.Path) -> None:
    """Move the worktree `path` back from the staging directory WT_STAGE, where a case left it
    there, and repair it, so that the later cases find the staging directory empty."""
    staged = pathlib.Path(WT_STAGE, path.name)
    if staged.is_dir() and not path.exists(follow_symlinks=False):
        staged.rename(path)
    if path.is_dir():
        fixture_git("worktree", "repair", str(path))


def boxed_gone_case(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """A boxed remove through `main` whose stub srt is gone after the rename into the staging
    directory and back before the rename back: exit 1 with one `worktree hook:` line that names
    srt, and the worktree back at its path, registered."""
    profile = pathlib.Path(WT_PROFILE)
    stage = pathlib.Path(WT_STAGE)
    real_move = hook.move
    gone = pathlib.Path(WT_ROOT, "Repo-gone")
    inprocess(hook, lambda: hook.create(create("gone"), profile=profile))

    def vanish(source: pathlib.Path, target: pathlib.Path, **fds: object) -> None:
        real_move(source, target, **fds)
        if target.parent == stage:
            srt_away()
        else:
            srt_back()

    err = io.StringIO()
    try:
        outcome, _ = inprocess(
            hook,
            lambda: hook.main(["--boxed", WT_PROFILE]),
            mock.patch.object(hook, "move", vanish),
            mock.patch.object(sys, "stdin", io.StringIO(json.dumps(remove("gone")))),
            contextlib.redirect_stderr(err),
        )
    finally:
        srt_back()
    lines = hooked(err.getvalue())
    report(
        outcome == "done: 1"
        and len(lines) == 1
        and WT_SRT in lines[0]
        and gone.is_dir()
        and listed(gone)
        and linked(gone)
        and stage_empty(),
        f"a boxed remove whose srt is gone after the rename: exits 1 with one line that names srt, and "
        f"the worktree is back at its path, registered: {outcome}, {err.getvalue()!r}, "
        f"stage {stage_state(stage)}",
    )
    unstage(gone)
    inprocess(hook, lambda: hook.remove(remove("gone"), profile=profile))


def boxed_norepair_case(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """A boxed remove whose `git worktree remove` refuses, a worktree with a change, and whose stub
    srt is gone before the repair after the rename back: the refusal of the remove is raised, and
    one stderr line is on the repair."""
    profile = pathlib.Path(WT_PROFILE)
    stage = pathlib.Path(WT_STAGE)
    real_move = hook.move
    kept = pathlib.Path(WT_ROOT, "Repo-norepair")
    inprocess(hook, lambda: hook.create(create("norepair"), profile=profile))
    if kept.is_dir():
        (kept / "change.txt").write_text("a change\n", encoding="utf-8")

    def back_gone(source: pathlib.Path, target: pathlib.Path, **fds: object) -> None:
        real_move(source, target, **fds)
        if source.parent == stage:
            srt_away()

    err = io.StringIO()
    try:
        outcome, _ = inprocess(
            hook,
            lambda: hook.remove(remove("norepair"), profile=profile),
            mock.patch.object(hook, "move", back_gone),
            contextlib.redirect_stderr(err),
        )
    finally:
        srt_back()
    lines = hooked(err.getvalue())
    report(
        outcome.startswith("refused: ")
        and "worktree remove" in outcome
        and len(lines) == 1
        and "worktree repair" in lines[0]
        and (kept / "change.txt").is_file()
        and stage_empty(),
        f"a boxed remove whose git worktree remove refuses and whose repair after the rename back has no "
        f"srt: the refusal of the remove, and one line on the repair: {outcome}, {err.getvalue()!r}",
    )
    unstage(kept)
    if kept.is_dir():
        (kept / "change.txt").unlink(missing_ok=True)
        inprocess(hook, lambda: hook.remove(remove("norepair"), profile=profile))


def boxed_prune_case(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """A boxed create whose stub srt fails its repair and is gone before the prune of `undo`: the
    refusal of the repair, `undo` raises nothing, and one stderr line names the prune."""
    real_discard = hook.discard

    def discard_then_gone(*args: object) -> None:
        real_discard(*args)
        srt_away()

    err = io.StringIO()
    try:
        outcome, _ = inprocess(
            hook,
            lambda: hook.create(create("agent-0c"), profile=pathlib.Path(WT_PROFILE)),
            mock.patch.dict(os.environ, {"STUB_SRT_MODE": "fail-repair"}),
            mock.patch.object(hook, "discard", discard_then_gone),
            contextlib.redirect_stderr(err),
        )
    finally:
        srt_back()
    prunes = [line for line in err.getvalue().splitlines() if "worktree prune" in line]
    report(
        outcome.startswith("refused: ")
        and "worktree repair" in outcome
        and len(prunes) == 1
        and not pathlib.Path(WT_ROOT, "Repo-agent-0c").exists(follow_symlinks=False)
        and stage_empty(),
        f"a boxed create that fails while the srt of its prune cannot start: the refusal of the repair, "
        f"and one line that names the prune: {outcome}, {err.getvalue()!r}",
    )
    fixture_git("worktree", "prune")


def failure_unit_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """`undo` and `staged_remove` in this process with `run_git` patched to fail: a prune and a
    branch deletion that time out or cannot start each write one stderr line, and `undo` raises
    nothing; a remove whose first error is a refusal or a timeout raises that error where the
    repair after the rename back times out, with one stderr line on the repair."""
    repo = pathlib.Path("/repo")
    timeout = subprocess.TimeoutExpired(["git", "worktree"], 60)
    refusal = hook.Refusal("srt cannot start: by the probe")
    for prune, delete in [(timeout, refusal), (refusal, timeout)]:
        err = io.StringIO()
        with (
            mock.patch.object(hook, "run_git", side_effect=[prune, delete]),
            contextlib.redirect_stderr(err),
        ):
            try:
                hook.undo(repo, None, pathlib.Path(WT_PROFILE), "made")
                outcome = "returned"
            except (hook.Refusal, subprocess.TimeoutExpired, TypeError) as raised:
                outcome = f"raised {raised!r}"
        lines = err.getvalue().splitlines()
        report(
            outcome == "returned"
            and len(lines) == 2
            and "worktree prune" in lines[0]
            and "branch -D made" in lines[1],
            f"undo whose prune gives {type(prune).__name__} and whose branch deletion gives "
            f"{type(delete).__name__}: one line on each, and nothing raised: {outcome}, {lines}",
        )
    for first in (hook.Refusal("`git worktree remove` exited 128"), timeout):
        err = io.StringIO()
        with (
            mock.patch.object(hook, "stage_of", return_value=(pathlib.Path("/stage"), 0)),
            mock.patch.object(hook, "move"),
            mock.patch.object(hook, "named_directory"),
            mock.patch.object(os, "fstat", return_value=None),
            mock.patch.object(hook, "git", side_effect=["", first]),
            mock.patch.object(hook, "run_git", side_effect=subprocess.TimeoutExpired(["git", "repair"], 60)),
            contextlib.redirect_stderr(err),
        ):
            try:
                hook.staged_remove(
                    repo, pathlib.Path("/root/Repo-x"), pathlib.Path(WT_PROFILE), (0, None), None
                )
                raised: object = None
            except (hook.Refusal, subprocess.TimeoutExpired) as error:
                raised = error
        lines = err.getvalue().splitlines()
        report(
            raised is first and len(lines) == 1 and "worktree repair" in lines[0],
            f"a remove whose first error is {first!r} and whose repair after the rename back times "
            f"out raises the first error, with one line on the repair: {raised!r}, {lines}",
        )


def fixture_git(*args: str) -> subprocess.CompletedProcess[str]:
    """The real git with `args` in `Repo`, outside the hook."""
    git = shutil.which("git") or "git"
    return subprocess.run(
        [git, "-C", WT_REPO, *args],
        capture_output=True,
        text=True,
        env=WORKTREE_ENV,
        timeout=60,
        check=False,
    )


def boxed_branch_cases(report: Callable[[object, str], None]) -> None:
    """A boxed create whose stub srt fails `git worktree repair`: with a new name, the branch that it
    made is gone, deleted under srt; with the name of an existing branch, that branch stays at its
    commit; with `agent-0a`, no branch is added; and with a new name where the stub also fails
    `git branch -D`, one stderr line names the branch and the refusal is the repair's."""

    def commit(name: str) -> str | None:
        proc = fixture_git("rev-parse", "--verify", "--quiet", f"refs/heads/{name}")
        return proc.stdout.strip() if proc.returncode == 0 else None

    def heads() -> list[str]:
        return fixture_git("for-each-ref", "--format=%(refname)", "refs/heads").stdout.split()

    def failed(proc: subprocess.CompletedProcess[str] | None, name: str) -> bool:
        return (
            proc is not None
            and proc.returncode == 1
            and "worktree repair" in last(proc)
            and not pathlib.Path(WT_ROOT, f"Repo-{name}").exists(follow_symlinks=False)
            and stage_empty()
        )

    proc, _, boxed = boxed_run(create("newbr"), "fail-repair")
    deletes = [line for line in boxed if " branch -D " in line]
    report(
        failed(proc, "newbr")
        and commit("newbr") is None
        and len(deletes) == 1
        and via_srt(deletes[0])
        and deletes[0].endswith(" branch -D newbr"),
        f"a boxed create of a new branch whose repair fails deletes the branch under srt: {said(proc)}, "
        f"{deletes}, branch {commit('newbr')}",
    )
    fixture_git("branch", "kept", "main")
    before = commit("kept")
    proc, _, boxed = boxed_run(create("kept"), "fail-repair")
    report(
        failed(proc, "kept")
        and before is not None
        and commit("kept") == before
        and not any(" branch -D " in line for line in boxed),
        f"a boxed create of an existing branch whose repair fails leaves the branch at its commit: "
        f"{said(proc)}, {before} -> {commit('kept')}",
    )
    fixture_git("branch", "-D", "kept")
    listing = heads()
    proc, _, boxed = boxed_run(create("agent-0a"), "fail-repair")
    report(
        failed(proc, "agent-0a") and heads() == listing and not any(" branch -D " in line for line in boxed),
        f"a boxed create of a detached agent worktree whose repair fails adds no branch: {said(proc)}, "
        f"{listing} -> {heads()}",
    )
    proc, _, _ = boxed_run(create("newbr2"), "fail-repair-branch")
    lines = [] if proc is None else hooked(proc.stderr)
    named = [line for line in lines if "newbr2" in line.replace("Repo-newbr2", "")]
    report(
        failed(proc, "newbr2") and len(named) == 1 and "branch -D newbr2" in named[0],
        f"a boxed create whose repair and branch deletion fail: one line that names the branch, and the "
        f"refusal of the repair: {said(proc)}",
    )
    if commit("newbr2") is not None:
        fixture_git("branch", "-D", "newbr2")


def boxed_base_case(report: Callable[[object, str], None]) -> None:
    """A boxed create of a new name while the main checkout's HEAD is a commit other than the base:
    the new branch is at the base, `origin/main`, and has no upstream."""
    identity = ("-c", "user.name=probe", "-c", "user.email=probe@example.org")
    aside = fixture_git(*identity, "commit-tree", "main^{tree}", "-p", "main", "-m", "aside").stdout.strip()
    fixture_git("update-ref", "--no-deref", "HEAD", aside)
    try:
        proc, _, _ = boxed_run(create("based"))
    finally:
        fixture_git("symbolic-ref", "HEAD", "refs/heads/main")
    branch = fixture_git("rev-parse", "--verify", "--quiet", "refs/heads/based").stdout.strip()
    base = fixture_git("rev-parse", "--verify", "--quiet", "refs/remotes/origin/main").stdout.strip()
    upstream = fixture_git("rev-parse", "--abbrev-ref", "based@{upstream}")
    report(
        proc is not None
        and proc.returncode == 0
        and aside
        and base
        and aside != base
        and branch == base
        and upstream.returncode != 0,
        f"a boxed create of a new branch while the main checkout's HEAD is {aside} makes the branch at "
        f"the base {base}, with no upstream: {said(proc)}, branch {branch}, upstream "
        f"{upstream.stdout.strip() or upstream.returncode}",
    )
    if proc is not None and proc.returncode == 0:
        boxed_run(remove("based"))
    fixture_git("branch", "-D", "based")


def boxed_racer_case(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """A boxed create of a new name in this process where another process makes the branch after
    `add_arguments` found none, as a racer would: the create refuses with the line of `git branch`,
    the racer's branch stays at its commit, and no `git branch -D` runs."""
    real_arguments = hook.add_arguments
    raced: list[str] = []

    def racing(
        repo: pathlib.Path, name: str, target: pathlib.Path, profile: pathlib.Path | None
    ) -> list[str]:
        got = real_arguments(repo, name, target, profile)
        proc = fixture_git("branch", name, "main")
        raced.append(f"exit {proc.returncode} {proc.stderr.strip()}")
        return got

    outcome, seen = inprocess(
        hook,
        lambda: hook.create(create("lateracer"), profile=pathlib.Path(WT_PROFILE)),
        mock.patch.object(hook, "add_arguments", racing),
    )
    left = fixture_git("rev-parse", "--verify", "--quiet", "refs/heads/lateracer")
    main = fixture_git("rev-parse", "--verify", "--quiet", "refs/heads/main")
    deletes = [a for a in seen if a[len(WT_BOXED) : len(WT_BOXED) + 2] == ["branch", "-D"]]
    report(
        raced == ["exit 0 "]
        and outcome.startswith("refused: ")
        and "`git branch " in outcome
        and left.returncode == 0
        and left.stdout == main.stdout
        and not deletes
        and not pathlib.Path(WT_ROOT, "Repo-lateracer").exists(follow_symlinks=False)
        and stage_empty(),
        f"a boxed create whose new branch another process makes first refuses with the line of git "
        f"branch, and the racer's branch stays: racer {raced}, {outcome}, {left.stdout.strip()} at main "
        f"{main.stdout.strip()}, {deletes}",
    )
    if left.returncode == 0:
        fixture_git("branch", "-D", "lateracer")


def boxed_dash_case(report: Callable[[object, str], None]) -> None:
    """A boxed create of the name `-f`, which git would read as an option: exit 1, no git under srt
    that makes a branch or adds a worktree, and the branches and HEAD of the fixture as before."""

    def refs() -> tuple[str, str]:
        listing = fixture_git("for-each-ref", "--format=%(refname) %(objectname)", "refs/heads").stdout
        return listing, fixture_git("symbolic-ref", "HEAD").stdout

    before = refs()
    proc, _, boxed = boxed_run(create("-f"))
    made = [line for line in boxed if "branch" in line or "worktree add" in line]
    report(
        proc is not None and proc.returncode == 1 and not made and refs() == before,
        f"a boxed create of the name '-f' refuses before git makes a branch or a worktree: {said(proc)}, "
        f"{made}, refs {'kept' if refs() == before else (before, refs())}",
    )


def name_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """A create whose name ends in a newline, `agent-ab` or `x`, or begins with `-`, as `-f`, `-m`
    and `--force` do, refuses before any git runs; `add_arguments` does not take `agent-ab` and a
    newline as a sub-agent's name; and `listen_arguments` refuses a `--parent` of a digit that is not
    ASCII with the usage line."""
    for name in ("agent-ab\n", "x\n", "-f", "-m", "--force"):
        outcome, seen = inprocess(hook, lambda name=name: hook.create(create(name)))
        report(
            outcome.startswith("refused: ") and "worktree name" in outcome and not seen,
            f"a create whose name is {name!r} refuses before any git runs: {outcome}, {seen}",
        )

    def answer(*args: str, **kwargs: object) -> subprocess.CompletedProcess[str]:
        del kwargs
        return subprocess.CompletedProcess(list(args), 1, "", "")

    with (
        mock.patch.object(hook, "run_git", side_effect=answer),
        mock.patch.object(hook, "base_ref", return_value="origin/main"),
    ):
        got = hook.add_arguments(pathlib.Path(WT_REPO), "agent-ab\n", pathlib.Path("/t"), None)
    report(
        "--detach" not in got,
        f"add_arguments takes 'agent-ab\\n' as no sub-agent's name: {got}",
    )
    for digit in ("²", "٣"):
        try:
            value = hook.listen_arguments(["--listen", "/b", "--parent", digit, "--settings", "/f"])
            outcome = f"returned {value}"
        except hook.Refusal as err:
            outcome = f"refused: {err}"
        except ValueError as err:
            outcome = f"raised {err!r}"
        report(
            outcome == f"refused: {hook.USAGE}",
            f"listen_arguments refuses --parent {digit!r} with the usage line: {outcome}",
        )


def broker_profile_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """`main` with `--listen` in this process (`listen_inprocess`), `os.getppid` patched to the
    probe's process ID: with a directory at the profile's path, it exits 1 with one `worktree
    hook:` line that names the profile, no traceback, and the directory stands; after a normal end,
    with a parent that ends after one look, the profile is gone; and where the profile becomes a
    directory before a bind that the probe refuses, one line names the profile and the bind's
    refusal stays the error."""
    own = pathlib.Path(WT_STAGES, f"{os.getpid()}.json")
    own.mkdir(parents=True)
    code, said = listen_inprocess(hook, pathlib.Path(WT_BASES, "profile"), os.getpid, [])
    lines = said.splitlines()
    report(
        code == 1
        and len(lines) == 1
        and lines[0].startswith("worktree hook: ")
        and str(own) in lines[0]
        and "Traceback" not in said
        and own.is_dir(),
        f"a broker with a directory at its profile's path exits 1 with one line that names the profile, "
        f"and the directory stands: {code}, {said!r}, directory {own.is_dir()}",
    )
    clear_broker_stage()
    broker_profile_end_cases(hook, report)


def clear_broker_stage() -> None:
    """Remove the staging directory and the profile of the probe's process ID that a case left, where
    they are empty directories."""
    for path in (pathlib.Path(WT_STAGES, f"{os.getpid()}.json"), pathlib.Path(WT_STAGES, str(os.getpid()))):
        with contextlib.suppress(OSError):
            path.rmdir()


def broker_read_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """`staged_profile` on the fixture home `split`: a read path above the staging directory gives
    way, in its place, to the entries of its directory off the staging path, sorted by name,
    recursively down to the staging directory's parent, with the staging directory in its sorted
    place and without a stale profile of its own; a read path or an entry that only shares a string
    prefix with an ancestor, such as `.loc` and `.local/sta`, is no ancestor; a read path at or
    below the staging directory, beside it, or no ancestor stays in its order; read paths with no
    ancestor of the staging directory and without it, or none, stay as they are; settings with no
    `allowRead` give a profile with none; an `allowRead` that is no list of strings refuses before
    the staging directory is made."""
    home = pathlib.Path(FIXTURE.name, "split")
    stages = home / ".local" / "state" / "research-harness" / "worktree-stage"
    stage, profile = stages / "5", stages / "5.json"
    for name in (
        ".local/bin",
        ".local/share",
        ".local/sta",
        ".local/state/zz",
        ".local/state/research-harness/aa",
        ".loc/x",
    ):
        (home / name).mkdir(parents=True)
    (stages / "9").mkdir(parents=True)
    (stages / "9.json").write_text("{}\n", encoding="utf-8")
    profile.write_text("stale\n", encoding="utf-8")
    off = [
        str(home / ".local" / "bin"),
        str(home / ".local" / "share"),
        str(home / ".local" / "sta"),
        str(home / ".local" / "state" / "research-harness" / "aa"),
        str(stage),
        str(stages / "9"),
        str(stages / "9.json"),
        str(home / ".local" / "state" / "zz"),
    ]

    def made(reads: object, denies: object = None) -> tuple[str, object]:
        """The outcome of `staged_profile` on WT_SETTINGS_VALUE with `reads` as its `allowRead`, or
        with none where `reads` is None, and `denies` as its `denyRead` where it is not None, and
        the profile's `filesystem` object."""
        filesystem = {**WT_SETTINGS_VALUE["filesystem"]}
        if reads is not None:
            filesystem["allowRead"] = reads
        if denies is not None:
            filesystem["denyRead"] = denies
        writes = [*filesystem["allowWrite"]]
        try:
            hook.staged_profile({**WT_SETTINGS_VALUE, "filesystem": filesystem}, writes, stage, profile)
        except hook.Refusal as err:
            return f"refused: {err}", None
        state = profile_state(profile)
        value = cast("dict[str, Any]", state[1]) if state is not None else {}
        return "made", value.get("filesystem")

    def above(entry: str) -> bool:
        return entry != str(stage) and pathlib.PurePosixPath(stage).is_relative_to(entry)

    research = str(home / "Research")
    outcome, got = made([str(home / ".loc"), str(home / ".local"), research])
    reads = cast("dict[str, Any]", got or {}).get("allowRead")
    report(
        outcome == "made"
        and reads == [str(home / ".loc"), *off, research]
        and not [r for r in cast("list[str]", reads or []) if above(r)]
        and cast("dict[str, Any]", got)["allowWrite"][-1] == str(stage),
        f"a read path above the staging directory gives way to the entries off the staging path, "
        f"sorted, down to its parent, with the staging directory and without a stale profile, and "
        f"<home>/.loc stays: {outcome}, {reads}",
    )
    outcome, got = made([str(home / ".local"), research], [str(home), str(home / ".local" / "bin")])
    reads = cast("dict[str, Any]", got or {}).get("allowRead")
    report(
        outcome == "made" and reads == [*off[1:], research],
        f"the split off the staging path leaves out an entry that denyRead names: {outcome}, {reads}",
    )
    profile.unlink(missing_ok=True)
    outcome, got = made([f"{home}/.local/", research])
    reads = cast("dict[str, Any]", got or {}).get("allowRead")
    report(
        outcome == "made" and reads == [*off, research],
        f"a read path above the staging directory with a trailing slash gives way too: {outcome}, {reads}",
    )
    kept = ["/x", str(stage), str(stage / "a"), str(stages / "9"), research, str(home / ".loc")]
    outcome, got = made(kept)
    reads = cast("dict[str, Any]", got or {}).get("allowRead")
    report(
        outcome == "made" and reads == kept,
        f"read paths at, below or beside the staging directory, and no ancestor, stay in their order: "
        f"{outcome}, {reads}",
    )
    for bare in (["/x", research], []):
        outcome, got = made(bare)
        reads = cast("dict[str, Any]", got or {}).get("allowRead")
        report(
            outcome == "made" and reads == bare,
            f"read paths with no ancestor of the staging directory and without it stay as they "
            f"are, the staging directory not added: {bare!r}, {outcome}, {reads}",
        )
    outcome, got = made(None)
    report(
        outcome == "made" and got == profiled(stage)["filesystem"],
        f"settings with no allowRead give a profile with none: {outcome}, {got}",
    )
    shutil.rmtree(stage, ignore_errors=True)
    profile.unlink(missing_ok=True)
    for wrong in ([str(home / ".local"), 7], str(home / ".local")):
        outcome, got = made(wrong)
        report(
            outcome.startswith("refused: ")
            and "allowRead" in outcome
            and not stage.exists(follow_symlinks=False)
            and not profile.exists(follow_symlinks=False),
            f"an allowRead that is no list of strings, {wrong!r}, refuses before the staging directory is "
            f"made: {outcome}",
        )
    shutil.rmtree(home)


def box_read_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """`box_reads` on the fixture home `box`: on Linux each read path above an existing write path,
    a directory or a file, gives way to the entries of its directory off the write paths, sorted by
    name, so that no write path lies strictly below a read path; a read path above two write paths
    splits once; a read path above a missing write path, or one that only shares a string prefix,
    stays; the other keys of `filesystem` stay. On macOS, and with no `allowRead`, the settings stay
    as they are. A directory of the split that cannot be listed refuses. The split leaves out a
    directory that a literal deny inside a read path names, or a deny `D/**`, which srt reads as
    the literal `D`, and the files that a glob deny matches,
    so that no entry lies at or below such a deny, and keeps the entries below a deny at or above
    the read path, such as the home directory; a `denyRead` that is no list of strings refuses."""
    home = pathlib.Path(FIXTURE.name, "box")
    for name in (".loc", ".local/bin", ".local/share/app", ".local/share/other", ".cache/y", ".config"):
        (home / name).mkdir(parents=True)
    (home / ".cache" / "cred").write_text("", encoding="utf-8")
    writes = [
        str(home / ".local" / "share" / "app"),
        str(home / ".local" / "bin"),
        str(home / ".cache" / "cred"),
        str(home / ".config" / "missing"),
        str(home / ".loc"),
    ]
    reads = [str(home / ".lo"), str(home / ".local"), str(home / ".cache"), str(home / ".config"), "/x"]
    value: dict[str, Any] = {
        "filesystem": {"allowWrite": writes, "allowRead": reads, "denyRead": ["/y"]},
        "network": {"allowedDomains": ["example.org"]},
    }
    got = hook.box_reads(value, writes, "linux")
    split = [
        str(home / ".lo"),
        str(home / ".local" / "bin"),
        str(home / ".local" / "share" / "app"),
        str(home / ".local" / "share" / "other"),
        str(home / ".cache" / "cred"),
        str(home / ".cache" / "y"),
        str(home / ".config"),
        "/x",
    ]
    want = {**value, "filesystem": {**value["filesystem"], "allowRead": split}}
    above = [
        r
        for r in cast("list[str]", got["filesystem"]["allowRead"])
        for w in writes
        if pathlib.Path(w).exists() and r != w and pathlib.PurePosixPath(w).is_relative_to(r)
    ]
    report(
        got == want and not above,
        f"on linux, read paths above existing write paths give way to the entries off them, sorted, a "
        f"read path above a missing write path stays, and no write path lies below a read path: {got}, {above}",
    )
    for platform, settings in (("darwin", value), ("linux", WT_SETTINGS_VALUE)):
        kept = hook.box_reads(settings, writes, platform)
        report(kept == settings, f"on {platform}, box_reads keeps {settings}: {kept}")
    (home / ".local").chmod(0o300)
    try:
        hook.box_reads(value, writes, "linux")
        refused = "no refusal"
    except hook.Refusal as err:
        refused = str(err)
    finally:
        (home / ".local").chmod(0o755)
    report(
        "cannot split" in refused and str(home / ".local") in refused,
        f"on linux, a directory of the split that cannot be listed refuses with one line: {refused}",
    )
    (home / ".local" / "share" / "secret" / "deep").mkdir(parents=True)
    (home / ".local" / "share" / "hidden").mkdir()
    (home / ".local" / "share" / ".env").write_text("", encoding="utf-8")
    (home / ".cache" / "z.key").write_text("", encoding="utf-8")
    # the home directory and .local are denies that the read paths allow again, so the entries of
    # the split keep that allow; the other four lie inside a read path, and srt reads hidden/** as
    # the literal hidden
    kept = [str(home), str(home / ".local")]
    inner = [
        str(home / ".local" / "share" / "secret"),
        f"{home}/.local/share/hidden/**",
        f"{home}/**/.env",
        f"{home}/**/*.key",
    ]
    denies = ["/y", *kept, *inner]
    fenced = {**value, "filesystem": {**value["filesystem"], "denyRead": denies}}
    got = hook.box_reads(fenced, writes, "linux")
    reads = cast("list[str]", got["filesystem"]["allowRead"])
    lifted = [r for r in reads if hook.denied(pathlib.Path(r), inner)]
    report(
        reads == split and not lifted,
        f"on linux, the split leaves out a denied directory, one denied as D/**, and the files that "
        f"a glob deny matches beside a write path, and lifts no deny: {reads}, {lifted}",
    )
    for wrong in ("/y", ["/y", 7]):
        bad = {**value, "filesystem": {**value["filesystem"], "denyRead": wrong}}
        try:
            hook.box_reads(bad, writes, "linux")
            refused = "no refusal"
        except hook.Refusal as err:
            refused = str(err)
        report(
            "denyRead" in refused,
            f"on linux, a denyRead {wrong!r} that is no list of strings refuses: {refused}",
        )
    shutil.rmtree(home)


def broker_profile_end_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """The ends of `broker_profile_cases`: a normal end after one look at the parent, and a profile
    that becomes a directory before a bind that the probe refuses."""
    parent = os.getpid()
    stage = pathlib.Path(WT_STAGES, str(parent))
    own = stage.parent / f"{stage.name}.json"
    base = pathlib.Path(WT_BASES, "profile-end")
    written: list[object] = []

    def recorded(family: int, kind: int) -> socket.socket:
        written.append(profile_state(own))
        return socket.socket(family, kind)

    looks = iter([parent, parent])
    recording = types.SimpleNamespace(socket=recorded, AF_INET=socket.AF_INET, SOCK_STREAM=socket.SOCK_STREAM)
    code, said = listen_inprocess(
        hook, base, lambda: next(looks, 1), [mock.patch.object(hook, "socket", recording)]
    )
    report(
        code == 0
        and written == [(0o600, profiled(stage))]
        and not own.exists(follow_symlinks=False)
        and not stage.exists(follow_symlinks=False)
        and not any(p.exists(follow_symlinks=False) for p in tcp_files(base)),
        f"a broker that ends after one look at its parent removes the profile that it wrote, its staging "
        f"directory, .addr and -box.json: {code}, {written}, {said!r}",
    )

    def swap() -> None:
        own.unlink()
        own.mkdir()

    def swapped(family: int, kind: int) -> Listener:
        del family, kind
        return Listener(swap)

    refusing = types.SimpleNamespace(socket=swapped, AF_INET=socket.AF_INET, SOCK_STREAM=socket.SOCK_STREAM)
    code, said = listen_inprocess(
        hook, pathlib.Path(WT_BASES, "profile-swap"), os.getpid, [mock.patch.object(hook, "socket", refusing)]
    )
    lines = said.splitlines()
    report(
        code == 1
        and len(lines) == 2
        and str(own) in lines[0]
        and "cannot remove its profile" in lines[0]
        and "cannot listen at 127.0.0.1" in lines[1]
        and own.is_dir(),
        f"a broker whose profile becomes a directory and whose bind is refused exits 1 with one line on "
        f"the profile and the bind's refusal last: {code}, {said!r}",
    )
    clear_broker_stage()


class Listener:
    """A listening socket whose `bind` calls `seen` and then raises PermissionError, as a sandbox
    that refuses the bind would."""

    def __init__(self, seen: Callable[[], None]) -> None:
        self.seen = seen

    def __enter__(self) -> Listener:
        return self

    def __exit__(self, *args: object) -> None:
        del args

    def bind(self, address: str) -> None:
        del address
        self.seen()
        raise PermissionError(errno.EPERM, "refused by the probe")


def broker_start_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """The broker's settings file, staging directory and profile: `listen_arguments` and
    `allowed_writes` (`broker_argument_cases`); the starts that refuse (`broker_bad_start_cases`);
    and the starts in this process with a bind that the probe refuses (`broker_listener_cases`)."""
    broker_argument_cases(hook, report)
    bad_json = pathlib.Path(FIXTURE.name, "wt-bad.json")
    bad_json.write_text("not json\n", encoding="utf-8")
    broker_bad_start_cases(report, bad_json)
    try:
        broker_listener_cases(hook, report, bad_json)
    finally:
        remove_asides(pathlib.Path(WT_STAGES, str(os.getppid())))


def asides(stage: pathlib.Path) -> list[pathlib.Path]:
    """The directories `<stage>.stale-*` beside the staging directory `stage`, where a broker moves
    a stale staging directory that holds anything."""
    return sorted(stage.parent.glob(f"{stage.name}.stale-*"))


def remove_asides(stage: pathlib.Path) -> None:
    """Remove every directory `<stage>.stale-*` beside the staging directory `stage`."""
    for aside in asides(stage):
        shutil.rmtree(aside)


def broker_argument_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """`listen_arguments` takes `--listen <base> --parent <pid> --settings <file>` alone, and
    refuses the form `--serve <socket> --parent <pid> --settings <file>`, as `worktree.py` does
    with its usage line; and `allowed_writes` reads `filesystem.allowWrite` as a list of strings or
    refuses with a line that names the file."""
    arguments = getattr(hook, "listen_arguments", None)
    got: list[object] = []
    for args in (
        ["--listen", "/b", "--parent", "1", "--settings", "/f"],
        ["--listen", "/b", "--parent", "1"],
        ["--listen", "/b", "--parent", "1", "--profile", "/f"],
        ["--listen", "/b", "--parent", "x", "--settings", "/f"],
        ["--serve", "/s", "--parent", "1", "--settings", "/f"],
    ):
        try:
            got.append(arguments(args) if arguments is not None else None)
        except hook.Refusal as err:
            got.append(f"refused: {err}")
    report(
        got[0] == (pathlib.Path("/b"), 1, pathlib.Path("/f"))
        and all(str(g).startswith("refused: ") for g in got[1:]),
        f"listen_arguments takes --listen <base> --parent <pid> --settings <file> and refuses four "
        f"arguments, another option, a parent that is no number and --serve: {got}",
    )
    proc = call(WORKTREE, "", WT_ENV, ("--serve", "/s", "--parent", "1", "--settings", "/f"))
    report(
        proc is not None and proc.returncode == 1 and proc.stderr == f"worktree hook: {USAGE_LINE}\n",
        f"worktree.py --serve exits 1 with the usage line alone: "
        f"{'timeout' if proc is None else (proc.returncode, proc.stderr)}",
    )
    writes = getattr(hook, "allowed_writes", None)
    values: list[tuple[dict[str, object], list[str] | None]] = [
        ({"filesystem": {"allowWrite": ["/a", "/b"]}}, ["/a", "/b"]),
        ({"filesystem": {"allowWrite": ["/a", 1]}}, None),
        ({"filesystem": ["/a"]}, None),
        ({"filesystem": {}}, None),
        ({}, None),
    ]
    for value, want in values:
        try:
            result: object = writes(value, pathlib.Path("/f")) if writes is not None else "no allowed_writes"
        except hook.Refusal as err:
            result = f"refused: {err}"
        report(
            result == want if want is not None else str(result).startswith("refused: /f "),
            f"the broker reads {value} as {want or 'a refusal that names the file'}: {result}",
        )


def broker_bad_start_cases(report: Callable[[object, str], None], bad_json: pathlib.Path) -> None:
    """A broker whose settings file is `bad_json`, no JSON, or whose `filesystem.allowWrite` is a
    string, or whose staging directory is a link, exits non-zero, writes neither `.addr` nor
    `-box.json` and no profile, and leaves the link's target."""
    bad_list = pathlib.Path(FIXTURE.name, "wt-string.json")
    bad_list.write_text(json.dumps({"filesystem": {"allowWrite": "/x"}}), encoding="utf-8")
    stage = pathlib.Path(WT_STAGES, str(os.getpid()))
    own = stage.parent / f"{stage.name}.json"
    target = pathlib.Path(FIXTURE.name, "wt-target")
    target.mkdir()
    (target / "keep").write_text("keep\n", encoding="utf-8")
    for index, (label, settings, word) in enumerate(
        [
            ("whose settings file is no JSON", bad_json, str(bad_json)),
            ("whose settings file's filesystem.allowWrite is a string", bad_list, str(bad_list)),
            ("whose staging directory is a link", pathlib.Path(WT_SETTINGS), f"{stage} is a symbolic link"),
        ]
    ):
        if settings == pathlib.Path(WT_SETTINGS):
            stage.symlink_to(target)
        base = pathlib.Path(WT_BASES, f"st{index}")
        proc = listen_run(base, settings)
        kept = (
            sorted(p.name for p in target.iterdir()) == ["keep"]
            and (target / "keep").read_text(encoding="utf-8") == "keep\n"
        )
        linked_stage = stage.is_symlink()
        report(
            proc is not None
            and proc.returncode != 0
            and word in proc.stderr
            and not any(p.exists(follow_symlinks=False) for p in tcp_files(base))
            and kept
            and (
                linked_stage
                if settings == pathlib.Path(WT_SETTINGS)
                else not stage.exists(follow_symlinks=False)
            )
            and not own.exists(follow_symlinks=False),
            f"a broker {label} exits non-zero with a line that names {word}, writes neither .addr nor "
            f"-box.json and no profile, and leaves the link's target: "
            f"{'timeout' if proc is None else (proc.returncode, proc.stderr)}",
        )
        if linked_stage:
            stage.unlink()


def broker_listener_cases(
    hook: types.ModuleType, report: Callable[[object, str], None], bad_json: pathlib.Path
) -> None:
    """In this process, with a bind that the probe refuses, the broker makes the staging directory
    with mode 700 in place of a stale one and the profile with mode 600 before it binds, reads the
    settings file `bad_json`, no JSON, before it binds, removes both when it ends, and leaves a
    staging directory that holds a worktree; the next broker moves that directory aside
    (`broker_stale_cases`)."""
    parent = os.getppid()
    stage = pathlib.Path(WT_STAGES, str(parent))
    own = stage.parent / f"{stage.name}.json"
    (stage / "stale").mkdir(parents=True)
    (stage / "stale" / "file").write_text("stale\n", encoding="utf-8")
    snapshots: list[tuple[object, object]] = []

    def listener(family: int, kind: int) -> Listener:
        del family, kind
        return Listener(lambda: snapshots.append((stage_state(stage), profile_state(own))))

    fake = types.SimpleNamespace(socket=listener, AF_INET=socket.AF_INET, SOCK_STREAM=socket.SOCK_STREAM)
    handlers = {signum: signal.getsignal(signum) for signum in (signal.SIGTERM, signal.SIGHUP)}

    def start(settings: pathlib.Path) -> tuple[str, str]:
        errors = io.StringIO()
        with (
            mock.patch.object(hook, "socket", fake),
            mock.patch.object(hook, "STAGES", pathlib.Path(WT_STAGES), create=True),
            contextlib.redirect_stderr(errors),
        ):
            try:
                hook.listen(pathlib.Path(WT_BASES, "fake"), parent, settings)
            except (hook.Refusal, hook.HarnessError, TypeError) as err:
                return f"refused: {err}", errors.getvalue()
            else:
                return "served", errors.getvalue()
            finally:
                for signum, handler in handlers.items():
                    signal.signal(signum, handler)

    outcome, _ = start(pathlib.Path(WT_SETTINGS))
    report(
        snapshots == [((0o700, []), (0o600, profiled(stage)))],
        f"before it binds, the broker replaces a stale staging directory by an empty one of mode 700 and "
        f"writes its profile with mode 600, the settings file with that directory appended to "
        f"filesystem.allowWrite: {outcome}, {snapshots}",
    )
    moved = asides(stage)
    report(
        len(moved) == 1 and (moved[0] / "stale" / "file").read_text(encoding="utf-8") == "stale\n",
        f"the broker moves a stale staging directory that holds a file aside, with the file: {moved}",
    )
    remove_asides(stage)
    report(
        "refused by the probe" in outcome
        and not stage.exists(follow_symlinks=False)
        and not own.exists(follow_symlinks=False),
        f"a broker that ends removes its staging directory and its profile: {outcome}, "
        f"stage {stage.exists(follow_symlinks=False)}, profile {own.exists(follow_symlinks=False)}",
    )
    outcome, _ = start(bad_json)
    report(
        len(snapshots) == 1 and str(bad_json) in outcome and not stage.exists(follow_symlinks=False),
        f"a broker whose settings file is no JSON refuses before it binds and makes no staging directory: "
        f"{outcome}, {len(snapshots)} binds",
    )

    def stuck(family: int, kind: int) -> Listener:
        del family, kind
        return Listener((stage / "Repo-stuck").mkdir)

    with mock.patch.object(fake, "socket", stuck):
        outcome, _ = start(pathlib.Path(WT_SETTINGS))
    report(
        (stage / "Repo-stuck").is_dir() and not own.exists(follow_symlinks=False),
        f"a broker that ends with a worktree in its staging directory removes its profile and leaves the "
        f"directory: {outcome}, {stage_state(stage)}",
    )
    broker_stale_cases(hook, report, start, snapshots, stage)


def broker_stale_cases(
    hook: types.ModuleType,
    report: Callable[[object, str], None],
    start: Callable[[pathlib.Path], tuple[str, str]],
    snapshots: list[tuple[object, object]],
    stage: pathlib.Path,
) -> None:
    """The next broker on a staging directory `stage` that a broker left: `start` serves in this
    process and appends the staging directory and profile at its bind to `snapshots`. A stale
    directory that holds a worktree with a change moves aside to `<stage>.stale-<ns>`, with a line on
    standard error that names it, and the new one is empty; an empty stale directory is removed and
    moves nowhere; `staged_profile` refuses where the path aside exists, and moves nothing."""
    stuck = stage / "Repo-stuck"
    stuck.mkdir(parents=True, exist_ok=True)
    stuck.chmod(0o700)  # the listener made it with the probe's umask, which may deny its writes
    (stuck / "change.txt").write_text("change\n", encoding="utf-8")
    snapshots.clear()
    outcome, errors = start(pathlib.Path(WT_SETTINGS))
    moved = asides(stage)
    report(
        [s[0] for s in snapshots] == [(0o700, [])]
        and len(moved) == 1
        and (moved[0] / "Repo-stuck" / "change.txt").read_text(encoding="utf-8") == "change\n"
        and str(moved[0]) in errors,
        f"a broker moves a stale staging directory that holds a worktree aside, with its change, names the "
        f"path aside on standard error, and binds with an empty one: {outcome}, {snapshots}, {moved}, "
        f"{errors!r}",
    )
    remove_asides(stage)
    stage.mkdir(mode=0o700)
    snapshots.clear()
    outcome, errors = start(pathlib.Path(WT_SETTINGS))
    report(
        [s[0] for s in snapshots] == [(0o700, [])] and not asides(stage),
        f"a broker removes an empty stale staging directory and moves nothing aside: {outcome}, "
        f"{snapshots}, {asides(stage)}, {errors!r}",
    )
    stage.mkdir(mode=0o700)
    (stage / "keep").write_text("keep\n", encoding="utf-8")
    taken = stage.parent / f"{stage.name}.stale-7"
    taken.mkdir()
    writes = [*WT_SETTINGS_VALUE["filesystem"]["allowWrite"]]
    profile = stage.parent / f"{stage.name}.json"
    try:
        hook.staged_profile(WT_SETTINGS_VALUE, writes, stage, profile, now=lambda: 7)
    except hook.Refusal as err:
        outcome = f"refused: {err}"
    else:
        outcome = "made"
    report(
        str(taken) in outcome
        and stage_state(stage) == (0o700, ["keep"])
        and stage_state(taken) is not None
        and not any(taken.iterdir())
        and not profile.exists(follow_symlinks=False),
        f"where the path aside exists, the broker refuses to start and moves nothing: {outcome}, "
        f"{stage_state(stage)}, {stage_state(taken)}",
    )
    shutil.rmtree(stage)


def broker_tcp_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """The broker's TCP listener and the client's tunnel through a proxy, every listener on
    127.0.0.1: a start and an end (`tcp_start_cases`), the settings that refuse
    (`tcp_settings_cases`), the bases that refuse (`tcp_base_cases`), a link at `.addr`
    (`tcp_link_case`), the ends by SIGHUP and SIGTERM (`tcp_signal_cases`), files that the end
    cannot remove (`tcp_kept_case`), the token and the tunnel in this process (`tcp_session_cases`),
    the client's variables (`tcp_client_cases`), and the reading of the proxy's answer and the
    broker's failures at its start (`tcp_unit_cases`)."""
    tcp_start_cases(report)
    tcp_settings_cases(report)
    tcp_base_cases(report)
    tcp_link_case(hook, report)
    tcp_signal_cases(report)
    tcp_kept_case(hook, report)
    tcp_session_cases(hook, report)
    tcp_client_cases(report)
    tcp_unit_cases(hook, report)


def tcp_pair() -> tuple[socket.socket, socket.socket]:
    """Two connected TCP sockets on 127.0.0.1, where a box may refuse a Unix socket pair."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        theirs = socket.create_connection(listener.getsockname(), timeout=TIMEOUT)
        ours, _ = listener.accept()
    return ours, theirs


def proxy_answer(hook: types.ModuleType, data: bytes, deadline: float, clock: Callable[[], float]) -> str:
    """`proxy_status` on a connection whose other end sends `data` and closes: the status line, or
    the refusal or the error that it raised."""
    ours, theirs = tcp_pair()
    with ours, theirs:
        theirs.sendall(data)
        theirs.shutdown(socket.SHUT_WR)
        try:
            return str(hook.proxy_status(ours, deadline, clock))
        except hook.Refusal as err:
            return f"refused: {err}"
        except TimeoutError as err:
            return f"timeout: {err}"


def tcp_unit_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """`proxy_status` takes an answer of 8192 bytes and refuses one of 8193, one that ends before its
    blank line, and one past its deadline; `tcp_request` reads the reply where the end of its
    writing side fails with ENOTCONN; a TCP broker whose parent is another process, whose bind
    is refused, or whose write of `-box.json` is short exits 1 with one line, and leaves neither
    file nor its profile."""
    prefix, suffix = b"HTTP/1.1 200 ok\r\nX-Pad: ", b"\r\n\r\n"
    got = [
        proxy_answer(
            hook,
            prefix + b"x" * (size - len(prefix) - len(suffix)) + suffix,
            time.monotonic() + TIMEOUT,
            time.monotonic,
        )
        for size in (8192, 8193)
    ]
    report(
        got[0] == "HTTP/1.1 200 ok" and got[1].startswith("refused: ") and "8192" in got[1],
        f"the client takes a proxy answer of 8192 bytes and refuses one of 8193: {[g[:80] for g in got]}",
    )
    got = [
        proxy_answer(hook, b"HTTP/1.1 200 ok\r\n", time.monotonic() + 5, time.monotonic),
        proxy_answer(hook, TUNNEL, 1.0, lambda: 1.0),
    ]
    report(
        got[0].startswith("refused: ") and "closed" in got[0] and got[1].startswith("timeout: "),
        "the client refuses a proxy answer that ends before its blank line, and one past its deadline: "
        f"{got}",
    )
    reset = mock.MagicMock()
    reset.__enter__.return_value = reset
    reset.shutdown.side_effect = OSError(errno.ENOTCONN, "Transport endpoint is not connected")
    reset.recv.side_effect = [b'{"error": "the probe"}\n', b""]
    with mock.patch.object(socket, "create_connection", return_value=reset):
        got_reply = tcp_request(1, b"{}")
    report(
        got_reply == {"error": "the probe"},
        f"tcp_request reads the reply of a broker that reset the connection before the shutdown: {got_reply}",
    )
    base = pathlib.Path(WT_BASES, "orphan")
    proc = listen_run(base, pathlib.Path(WT_SETTINGS), ended_pid())
    report(
        proc is not None
        and proc.returncode == 1
        and "parent" in proc.stderr
        and not any(p.exists(follow_symlinks=False) for p in tcp_files(base)),
        f"a TCP broker whose --parent is not its parent exits 1, names the parent and writes neither file: "
        f"{'timeout' if proc is None else (proc.returncode, proc.stderr)}",
    )
    own = pathlib.Path(WT_STAGES, f"{os.getpid()}.json")
    real = os.write

    def unbound(family: int, kind: int) -> Listener:
        del family, kind
        return Listener(lambda: None)

    def short(descriptor: int, data: bytes) -> int:
        return real(descriptor, data[:1])

    refused = types.SimpleNamespace(socket=unbound, AF_INET=socket.AF_INET, SOCK_STREAM=socket.SOCK_STREAM)
    base = pathlib.Path(WT_BASES, "unbound")
    code, said = listen_inprocess(hook, base, os.getpid, [mock.patch.object(hook, "socket", refused)])
    report(
        code == 1
        and said.count("\n") == 1
        and "cannot listen at 127.0.0.1" in said
        and not any(p.exists(follow_symlinks=False) for p in (*tcp_files(base), own)),
        f"a TCP broker whose bind is refused exits 1 with one line, and leaves neither file nor its profile: "
        f"{code}, {said!r}",
    )
    base = pathlib.Path(WT_BASES, "short")
    looks = iter([os.getpid(), os.getpid()])
    code, said = listen_inprocess(
        hook, base, lambda: next(looks, 1), [mock.patch.object(os, "write", side_effect=short)]
    )
    _, box = tcp_files(base)
    report(
        code == 1
        and said.count("\n") == 1
        and str(box) in said
        and "1 of" in said
        and not any(p.exists(follow_symlinks=False) for p in (*tcp_files(base), own)),
        f"a TCP broker whose write of -box.json is short exits 1 with one line that names it, and leaves "
        f"neither file nor its profile: {code}, {said!r}",
    )
    clear_broker_stage()


def tcp_files(base: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    """The files `<base>.addr` and `<base>-box.json` of the TCP broker `base`."""
    return base.with_name(f"{base.name}.addr"), base.with_name(f"{base.name}-box.json")


def tcp_address(addr: pathlib.Path) -> tuple[int, str] | None:
    """The port and the token of the file `addr` where it holds one whole line
    `127.0.0.1:<port> <64 hex digits>`; else None."""
    try:
        text = addr.read_text(encoding="utf-8")
    except OSError:
        return None
    match = re.fullmatch(r"127\.0\.0\.1:([0-9]+) ([0-9a-f]{64})\n", text)
    return (int(match[1]), match[2]) if match else None


def file_mode(path: pathlib.Path) -> int | None:
    """The permission bits of `path`, links not followed, or None where it does not exist."""
    try:
        return stat.S_IMODE(path.lstat().st_mode)
    except FileNotFoundError:
        return None


def tcp_start_cases(report: Callable[[object, str], None]) -> None:
    """`worktree.py --listen <dir>/<pid> --parent <pid> --settings <file>` as the child of the
    shell `<pid>` of LISTEN_PARENT, `<file>` WT_SETTINGS_VALUE with a second key in `network`, and
    a stale regular file at `<dir>/<pid>.addr` and at `<dir>/<pid>-box.json`: the broker replaces
    both, writes `.addr` as one line `127.0.0.1:<port> <64 hex digits>` and `-box.json` as the
    settings with `127.0.0.1:<port>` last in `network.allowedDomains`, both with mode 600, accepts
    a connection at the port, and removes both files within 10 s after the shell ends."""
    settings = pathlib.Path(WT_BASES, "start-settings.json")
    domains: list[str] = WT_SETTINGS_VALUE["network"]["allowedDomains"]
    value: dict[str, Any] = {
        **WT_SETTINGS_VALUE,
        "network": {"allowedDomains": domains, "allowLocalBinding": False},
    }
    settings.write_text(json.dumps(value), encoding="utf-8")
    parent = subprocess.Popen(  # no timeout: stop_broker ends it by closing its stdin
        [
            "/bin/sh",
            "-c",
            LISTEN_PARENT,
            sys.executable,
            WORKTREE,
            WT_BASES,
            str(pathlib.Path(WT_BASES, "start.log")),
            str(settings),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env=TCP_ENV,
    )
    base = pathlib.Path(WT_BASES, str(parent.pid))
    addr, box = tcp_files(base)
    for path in (addr, box):
        path.write_text("stale\n", encoding="utf-8")
        path.chmod(0o644)
    if parent.stdin is not None:
        parent.stdin.write("go\n")
        parent.stdin.flush()
    line = parent.stdout.readline() if parent.stdout is not None else ""
    broker = Broker(parent, int(line), base)
    try:
        up = until(lambda: tcp_address(addr) is not None, 10)
        port, _ = tcp_address(addr) or (0, "")
        report(
            up,
            f"a TCP broker replaces a stale regular .addr by one line 127.0.0.1:<port> <64 hex digits>: {up}",
        )
        modes = (file_mode(addr), file_mode(box))
        report(
            up and modes == (0o600, 0o600), f"a TCP broker writes .addr and -box.json with mode 600: {modes}"
        )
        try:
            written: object = json_object(box.read_text(encoding="utf-8"))
        except OSError as err:
            written = repr(err)
        network = {"allowedDomains": [*domains, f"127.0.0.1:{port}"], "allowLocalBinding": False}
        report(
            up and written == {**value, "network": network},
            f"a TCP broker writes -box.json as its settings with 127.0.0.1:<port> appended to "
            f"network.allowedDomains, in place of a stale regular file: {written}",
        )
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=TIMEOUT):
                accepted = True
        except OSError:
            accepted = False
        report(up and accepted, f"a TCP broker accepts a connection at 127.0.0.1:{port}: {accepted}")
        if parent.stdin is not None:
            parent.stdin.close()
        parent.wait(timeout=TIMEOUT)
        gone = until(
            lambda: not addr.exists(follow_symlinks=False) and not box.exists(follow_symlinks=False), 10
        )
        report(gone, "a TCP broker removes .addr and -box.json within 10 s after its parent ends")
    finally:
        stop_broker(broker)


def listen_run(
    base: pathlib.Path, settings: pathlib.Path, parent: int | None = None
) -> subprocess.CompletedProcess[str] | None:
    """`worktree.py --listen <base> --parent <parent> --settings <settings>` in TCP_ENV, the parent
    by default the probe's process ID; None where it still runs after 10 s, as a broker that has
    started does."""
    try:
        return subprocess.run(
            [
                sys.executable,
                WORKTREE,
                "--listen",
                str(base),
                "--parent",
                str(os.getpid() if parent is None else parent),
                "--settings",
                str(settings),
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=TCP_ENV,
            timeout=10,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return None


def tcp_settings_cases(report: Callable[[object, str], None]) -> None:
    """A TCP broker whose settings file holds no `network` object, or an `allowedDomains` that is
    no list of strings, exits 1 with one `worktree hook:` line that names the file and writes
    neither `.addr` nor `-box.json`."""
    filesystem = WT_SETTINGS_VALUE["filesystem"]
    for index, (label, value) in enumerate(
        [
            ("no network object", {"filesystem": filesystem}),
            ("a network that is no object", {"filesystem": filesystem, "network": ["example.org"]}),
            (
                "an allowedDomains that is a string",
                {"filesystem": filesystem, "network": {"allowedDomains": "x"}},
            ),
            (
                "an allowedDomains that holds a number",
                {"filesystem": filesystem, "network": {"allowedDomains": ["example.org", 1]}},
            ),
        ]
    ):
        settings = pathlib.Path(WT_BASES, f"net-{index}.json")
        settings.write_text(json.dumps(value), encoding="utf-8")
        base = pathlib.Path(WT_BASES, f"net-{index}")
        proc = listen_run(base, settings)
        lines = proc.stderr.splitlines() if proc is not None else []
        written = [path.name for path in tcp_files(base) if path.exists(follow_symlinks=False)]
        report(
            proc is not None
            and proc.returncode == 1
            and len(lines) == 1
            and lines[0].startswith("worktree hook: ")
            and str(settings) in lines[0]
            and not written,
            f"a TCP broker whose settings hold {label} exits 1 with one line that names the file and "
            f"writes neither file: {'timeout' if proc is None else (proc.returncode, proc.stderr)}, "
            f"{written}",
        )


def tcp_base_cases(report: Callable[[object, str], None]) -> None:
    """A TCP broker whose base names no file (`.`, `/`), or whose files cannot be read at their
    paths (a name of 300 bytes, a parent that is a regular file), exits 1 with one `worktree hook:`
    line that names the base or the path and writes neither `.addr` nor `-box.json`."""
    plain = pathlib.Path(WT_BASES, "plain-file")
    plain.write_text("kept\n", encoding="utf-8")
    long_base = pathlib.Path(WT_BASES, "a" * 300)
    file_base = plain / "x"
    unread = r"the broker cannot read {}: \[Errno {}\] .+"
    for label, base, pattern in [
        ("`.`", pathlib.Path(), f"the base {re.escape('.')} of the broker names no file"),
        ("`/`", pathlib.Path("/"), f"the base {re.escape('/')} of the broker names no file"),
        (
            "a name of 300 bytes",
            long_base,
            unread.format(re.escape(str(tcp_files(long_base)[1])), errno.ENAMETOOLONG),
        ),
        (
            "a parent that is a regular file",
            file_base,
            unread.format(re.escape(str(tcp_files(file_base)[1])), errno.ENOTDIR),
        ),
    ]:
        proc = listen_run(base, pathlib.Path(WT_SETTINGS))
        lines = proc.stderr.splitlines() if proc is not None else []
        files = tcp_files(base) if base.name else ()
        written = [path.name for path in files if os.path.lexists(path)]
        report(
            proc is not None
            and proc.returncode == 1
            and len(lines) == 1
            and re.fullmatch(f"worktree hook: {pattern}", lines[0]) is not None
            and not written
            and plain.read_text(encoding="utf-8") == "kept\n",
            f"a TCP broker whose base is {label} exits 1 with one line that names it and writes "
            f"neither file: {'timeout' if proc is None else (proc.returncode, proc.stderr)}, {written}",
        )


def listen_inprocess(
    hook: types.ModuleType,
    base: pathlib.Path,
    ppid: Callable[[], int],
    patches: list[contextlib.AbstractContextManager[object]],
) -> tuple[object, str]:
    """`main` with `--listen <base> --parent <the probe's process ID> --settings WT_SETTINGS` in this
    process, with STAGES that of the fixture, `os.getppid` replaced by `ppid`, and each of
    `patches` entered: the exit status, or the exception that left `main`, and the stderr. The
    signal handlers that the broker installs are restored."""
    args = ["--listen", str(base), "--parent", str(os.getpid()), "--settings", WT_SETTINGS]
    handlers = {signum: signal.getsignal(signum) for signum in (signal.SIGTERM, signal.SIGHUP)}
    err = io.StringIO()
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(hook, "STAGES", pathlib.Path(WT_STAGES), create=True))
        stack.enter_context(mock.patch.object(os, "getppid", side_effect=ppid))
        for patch in patches:
            stack.enter_context(patch)
        stack.enter_context(contextlib.redirect_stderr(err))
        try:
            code: object = hook.main(args)
        except (OSError, hook.Refusal, hook.HarnessError) as raised:
            code = repr(raised)
        finally:
            for signum, handler in handlers.items():
                signal.signal(signum, handler)
    return code, err.getvalue()


def tcp_link_case(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """A TCP broker in this process whose `.addr` is a symbolic link exits 1 with one `worktree
    hook:` line that names the path, leaves the link and its target's bytes, and removes the
    `-box.json` that it wrote, which it opened with O_CREAT, O_EXCL and O_NOFOLLOW. The broker
    refuses the link before it opens `.addr`, and O_EXCL alone would refuse it too, so no outcome
    shows a missing O_NOFOLLOW: the case reads the flags of each open of the two files."""
    base = pathlib.Path(WT_BASES, "link")
    addr, box = tcp_files(base)
    target = pathlib.Path(WT_BASES, "link-target")
    target.write_text("target\n", encoding="utf-8")
    addr.symlink_to(target)
    opened: list[tuple[str, int]] = []
    real = os.open

    def recorded(path: str | os.PathLike[str], flags: int, mode: int = 0o777, **kwargs: Any) -> int:
        opened.append((str(path), flags))
        return real(path, flags, mode, **kwargs)

    looks = iter([os.getpid(), os.getpid()])
    code, said = listen_inprocess(
        hook, base, lambda: next(looks, 1), [mock.patch.object(os, "open", side_effect=recorded)]
    )
    lines = said.splitlines()
    report(
        code == 1
        and len(lines) == 1
        and lines[0].startswith("worktree hook: ")
        and str(addr) in lines[0]
        and addr.is_symlink()
        and addr.readlink() == target
        and target.read_text(encoding="utf-8") == "target\n"
        and not box.exists(follow_symlinks=False),
        f"a TCP broker whose .addr is a link exits 1 with one line that names it, leaves the link and its "
        f"target, and removes its -box.json: {code}, {said!r}",
    )
    flags = [f for path, f in opened if path in (str(addr), str(box))]
    want = os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    report(
        flags and all(f & want == want for f in flags),
        f"a TCP broker opens its files with O_CREAT, O_EXCL and O_NOFOLLOW: {flags}",
    )
    addr.unlink()


def tcp_signal_cases(report: Callable[[object, str], None]) -> None:
    """A TCP broker, a child of the probe, that gets SIGHUP or SIGTERM once its `.addr` holds a
    whole line exits 0 with no output, and removes `.addr`, `-box.json` and its profile."""
    profile = pathlib.Path(WT_STAGES, f"{os.getpid()}.json")
    for signum in (signal.SIGHUP, signal.SIGTERM):
        base = pathlib.Path(WT_BASES, f"signal-{signum.name}")
        addr, box = tcp_files(base)
        args = ["--listen", str(base), "--parent", str(os.getpid()), "--settings", WT_SETTINGS]
        broker = subprocess.Popen(  # no timeout: ended by the signal below, then waited for with one
            [sys.executable, WORKTREE, *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=TCP_ENV,
        )
        up = until(lambda addr=addr: tcp_address(addr) is not None, 10)
        broker.send_signal(signum)
        try:
            out, err = broker.communicate(timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            broker.kill()
            out, err = broker.communicate()
        left = [path.name for path in (addr, box, profile) if path.exists(follow_symlinks=False)]
        report(
            up and broker.returncode == 0 and out == err == "" and not left,
            f"a TCP broker that gets {signum.name} exits 0 with no output and removes .addr, -box.json "
            f"and its profile: {up}, exit {broker.returncode}, {err!r}, left {left}",
        )


def tcp_kept_case(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """A TCP broker in this process that cannot remove `.addr` and `-box.json` at its end writes one
    `worktree hook:` line for each that names it, and exits 0."""
    base = pathlib.Path(WT_BASES, "kept")
    addr, box = tcp_files(base)
    real = pathlib.Path.unlink

    def refused(path: pathlib.Path, *, missing_ok: bool = False) -> None:
        if path in (addr, box):
            raise PermissionError(errno.EACCES, "refused by the probe", str(path))
        real(path, missing_ok=missing_ok)

    looks = iter([os.getpid(), os.getpid()])
    code, said = listen_inprocess(
        hook,
        base,
        lambda: next(looks, 1),
        [mock.patch.object(pathlib.Path, "unlink", autospec=True, side_effect=refused)],
    )
    lines = said.splitlines()
    kept = [path.name for path in (addr, box) if path.exists(follow_symlinks=False)]
    report(
        code == 0
        and len(lines) == len(kept) == 2
        and all(line.startswith("worktree hook: ") for line in lines)
        and str(addr) in said
        and str(box) in said,
        f"a TCP broker that cannot remove its files writes one line that names each and exits 0: "
        f"{code}, {said!r}, kept {kept}",
    )
    for path in (addr, box):
        path.unlink(missing_ok=True)
    clear_broker_stage()


def tcp_request(port: int, data: bytes, end: bytes = b"\n") -> dict[str, Any] | None:
    """The JSON object of the first line that the broker at 127.0.0.1:`port` replies to `data` and
    `end`, or None where it gives none (`reply_line`)."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=TIMEOUT) as s:
            return reply_line(s, data + end)
    except OSError:
        return None


def tcp_admission_case(add: Callable[[tuple[object, str]], None], port: int, token: str) -> None:
    """A partial frame expires, and a valid request can finish while it is still open."""
    payload = json.dumps({"hook_event_name": "WorktreeCreate", "broker_token": token}).encode()
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1) as partial:
            partial.sendall(b"{")
            with socket.create_connection(("127.0.0.1", port), timeout=1) as valid:
                reply = reply_line(valid, payload + b"\n")
            partial.settimeout(5)
            expired = partial.recv(1) == b""
    except OSError as err:
        add((False, f"broker admission did not reply or expire a partial frame: {err}"))
        return
    add(
        (
            reply is not None and reply.get("path") == TCP_PATH,
            "a partial frame does not delay a valid request",
        )
    )
    add((expired, "the broker closes a partial frame by its short handshake deadline"))


def tcp_session_cases(hook: types.ModuleType, report: Callable[[object, str], None]) -> None:
    """A TCP broker in this process, whose boxed child is a stub that records its stdin and replies
    TCP_PATH, with the probe's process ID as its parent until the cases in a thread end: the
    listener's address, the token's cases (`tcp_token_cases`) and the tunnel's
    (`tcp_tunnel_cases`); after its parent ends, the broker exits 0 and both files are gone."""
    base = pathlib.Path(WT_BASES, "session")
    addr, box = tcp_files(base)
    listeners: list[socket.socket] = []
    inputs: list[str] = []
    results: list[tuple[object, str]] = []
    finished: list[bool] = []
    done = threading.Event()

    def made(family: int, kind: int) -> socket.socket:
        listener = socket.socket(family, kind)
        listeners.append(listener)
        return listener

    def stub(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        inputs.append(str(kwargs.get("input")))
        return subprocess.CompletedProcess(args, 0, TCP_PATH + "\n", "stub\n")

    def cases() -> None:
        try:
            if not until(lambda: tcp_address(addr) is not None, 10):
                results.append((False, f"the TCP broker in this process writes no whole .addr: {addr}"))
                return
            port, token = tcp_address(addr) or (0, "")
            names = [listener.getsockname() for listener in listeners]
            results.append(
                (
                    names == [("127.0.0.1", port)],
                    f"a TCP broker's listener is bound at 127.0.0.1:{port}: {names}",
                )
            )
            tcp_admission_case(results.append, port, token)
            tcp_token_cases(results.append, port, token, inputs)
            tcp_tunnel_cases(results.append, port, token)
            finished.append(True)
        finally:
            done.set()

    fake_socket = types.SimpleNamespace(socket=made, AF_INET=socket.AF_INET, SOCK_STREAM=socket.SOCK_STREAM)
    fake_subprocess = types.SimpleNamespace(run=stub, TimeoutExpired=subprocess.TimeoutExpired)
    worker = threading.Thread(target=cases, daemon=True)
    worker.start()
    code, said = listen_inprocess(
        hook,
        base,
        lambda: 1 if done.is_set() else os.getpid(),
        [
            mock.patch.object(hook, "socket", fake_socket),
            mock.patch.object(hook, "subprocess", fake_subprocess),
        ],
    )
    done.set()
    worker.join(TIMEOUT)
    for ok, label in results:
        report(ok, label)
    report(finished, f"the cases of a TCP broker in this process run to their end: {code}, {said!r}")
    report(
        code == 0 and not addr.exists(follow_symlinks=False) and not box.exists(follow_symlinks=False),
        f"a TCP broker whose parent ends exits 0 and removes .addr and -box.json: {code}, {said!r}",
    )
    for listener in listeners:
        listener.close()


def tcp_token_cases(
    add: Callable[[tuple[object, str]], None], port: int, token: str, inputs: list[str]
) -> None:
    """The TCP broker at `port` with `token`, whose stub child records its stdin in `inputs`: a
    request with the token of another broker, without `broker_token`, with one that is no string,
    with a lone surrogate or with a character outside ASCII, and one that is no JSON or no UTF-8,
    gets the token error and starts no child; one with the token gets the stub's path, and the
    stub's stdin holds no `broker_token`, also for a request of exactly 64 KiB that holds characters
    outside ASCII as UTF-8; one of 64 KiB and 1 byte with the token gets the error of the limit and
    starts no child."""
    payload = {"hook_event_name": "WorktreeCreate", "cwd": WT_REPO, "name": "tcp"}
    refused = {"error": "the request carries no valid token", "stderr": ""}
    for label, value in [
        ("the token of another broker", {**payload, "broker_token": "0" * 64}),
        ("no broker_token", payload),
        ("a broker_token that is no string", {**payload, "broker_token": 7}),
        ("a broker_token that is a lone surrogate", {**payload, "broker_token": "\ud800"}),
        ("a broker_token with a character outside ASCII", {**payload, "broker_token": token[:-1] + "é"}),
    ]:
        before = len(inputs)
        reply = tcp_request(port, json.dumps(value).encode())
        add(
            (
                reply == refused and len(inputs) == before,
                f"a TCP broker answers a request with {label} with the token error and starts no child: "
                f"{reply}, {len(inputs) - before} children",
            )
        )
    before = len(inputs)
    reply = tcp_request(port, json.dumps({**payload, "broker_token": token}).encode())
    add(
        (
            reply == {"path": TCP_PATH, "stderr": "stub\n"} and len(inputs) == before + 1,
            f"a TCP broker answers a request with its token with the child's path: {reply}",
        )
    )
    given = json_object(inputs[-1]) if len(inputs) > before else None
    add(
        (
            given == payload,
            f"a TCP broker passes the request to its child without broker_token: {inputs[before:]}",
        )
    )
    for label, data in [("no JSON", b"not json"), ("no UTF-8", b'{"broker_token": "\xff"}')]:
        before = len(inputs)
        reply = tcp_request(port, data)
        add(
            (
                reply == refused and len(inputs) == before,
                f"a TCP broker answers a request that is {label} with the token error: {reply}",
            )
        )
    # 64 KiB and 1 byte with no newline: the broker reads every byte, so its close resets nothing.
    padded = {**payload, "pad": "", "broker_token": token}
    padded["pad"] = "x" * (64 * 1024 + 1 - len(json.dumps(padded).encode()))
    data = json.dumps(padded).encode()
    before = len(inputs)
    reply = tcp_request(port, data, b"")
    add(
        (
            len(data) == 64 * 1024 + 1
            and reply is not None
            and f"larger than {64 * 1024} bytes" in str(reply.get("error"))
            and len(inputs) == before,
            f"a TCP broker answers a request of 64 KiB and 1 byte with its token with the error of the "
            f"limit and starts no child: {len(data)} bytes, {reply}",
        )
    )
    # Written as UTF-8, 'é' is 2 bytes; escaped as JSON writes it by default, 6.
    padded = {**payload, "note": "é" * 100, "pad": "", "broker_token": token}
    padded["pad"] = "x" * (64 * 1024 - len(json.dumps(padded, ensure_ascii=False).encode()))
    data = json.dumps(padded, ensure_ascii=False).encode()
    before = len(inputs)
    reply = tcp_request(port, data)
    given = json_object(inputs[-1]) if len(inputs) > before else None
    add(
        (
            len(data) == 64 * 1024
            and reply == {"path": TCP_PATH, "stderr": "stub\n"}
            and given is not None
            and given.get("note") == "é" * 100
            and "broker_token" not in given,
            f"a TCP broker passes a request of exactly 64 KiB with its token and 100 characters outside "
            f"ASCII to its child without broker_token: {len(data)} bytes, {reply}, "
            f"keys {sorted(given or {})}",
        )
    )


def proxy_once(listener: socket.socket, head: bytes, credential: str | None, seen: dict[str, object]) -> None:
    """Answer one connection at `listener` as srt's proxy answers a CONNECT: record its request line
    in seen["request"] and its Proxy-Authorization value in seen["auth"]; send `head`, or a 407
    where `credential` is given and differs from that value. After TUNNEL it relays bytes to
    127.0.0.1 at the port of the request line as srt's relays on Linux do (`relay`); after any
    other answer it records in seen["after"] the bytes that the client sends, up to its end."""
    listener.settimeout(TIMEOUT)
    try:
        connection, _ = listener.accept()
    except OSError:
        return
    with connection:
        connection.settimeout(TIMEOUT)
        data = b""
        while not data.endswith(b"\r\n\r\n") and (byte := connection.recv(1)):
            data += byte
        if not data:  # the release of `proxied`, after a client that did not connect
            return
        lines = data.decode("latin-1").split("\r\n")
        seen["request"] = lines[0]
        prefix = "proxy-authorization:"
        seen["auth"] = next(
            (x[len(prefix) :].strip() for x in lines[1:] if x.lower().startswith(prefix)), None
        )
        if credential is not None and seen["auth"] != credential:
            head = b"HTTP/1.1 407 Proxy Authentication Required\r\n\r\n"
        connection.sendall(head)
        if head != TUNNEL:
            after = b""
            with contextlib.suppress(OSError):
                while chunk := connection.recv(65536):
                    after += chunk
            seen["after"] = after
            return
        port = int(lines[0].split(" ")[1].rpartition(":")[2])
        with socket.create_connection(("127.0.0.1", port), timeout=TIMEOUT) as upstream:
            relay(connection, upstream)


def relay(client: socket.socket, upstream: socket.socket) -> None:
    """Pass bytes both ways between `client` and `upstream` as socat does without `-t`, as srt's
    relays on Linux run: where one side ends, shut down the writing side of the other, pass bytes
    for RELAY_GRACE more seconds, and return, after which the caller closes both."""
    ends = {client: upstream, upstream: client}
    deadline = math.inf
    while ends:
        left = min(TIMEOUT, deadline - time.monotonic())
        if left <= 0:
            return
        readable, _, _ = select.select(list(ends), [], [], left)
        if not readable:
            return
        for end in readable:
            chunk = end.recv(65536)
            if chunk:
                ends[end].sendall(chunk)
                continue
            with contextlib.suppress(OSError):
                ends[end].shutdown(socket.SHUT_WR)
            del ends[end]
            deadline = min(deadline, time.monotonic() + RELAY_GRACE)


def reply_late(listener: socket.socket) -> None:
    """Answer one connection at `listener` as a slow broker: read the request up to its first
    newline, wait 1.5 s, then reply the path TCP_PATH."""
    listener.settimeout(TIMEOUT)
    try:
        connection, _ = listener.accept()
    except OSError:
        return
    with connection:
        connection.settimeout(TIMEOUT)
        data = b""
        with contextlib.suppress(OSError):
            while b"\n" not in data and (chunk := connection.recv(65536)):
                data += chunk
        time.sleep(1.5)
        with contextlib.suppress(OSError):
            connection.sendall((json.dumps({"path": TCP_PATH, "stderr": ""}) + "\n").encode())


def proxied(
    head: bytes,
    credential: str | None,
    env: dict[str, str],
    port: Callable[[int], dict[str, str]],
    payload: dict[str, str] | None = None,
) -> tuple[subprocess.CompletedProcess[str] | None, list[str], dict[str, object]]:
    """`worktree.py` on `payload`, by default a create of the name `tcp`, in `env` and the variables
    that `port` gives for the port of a proxy of the probe (`proxy_once`) that answers `head` and
    checks `credential`: the process, the git that it started, and what the proxy saw. Where the
    hook has ended and the proxy still waits for a connection, an empty connection releases it."""
    seen: dict[str, object] = {}
    if payload is None:
        payload = {"hook_event_name": "WorktreeCreate", "cwd": WT_REPO, "name": "tcp"}
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        thread = threading.Thread(target=proxy_once, args=(listener, head, credential, seen), daemon=True)
        thread.start()
        proc, started = worktree_run(payload, {**env, **port(listener.getsockname()[1])})
        thread.join(1)
        if thread.is_alive() and "request" not in seen:
            with contextlib.suppress(OSError), socket.create_connection(listener.getsockname(), timeout=1):
                pass
        thread.join(TIMEOUT)
    return proc, started, seen


def tcp_tunnel_cases(add: Callable[[tuple[object, str]], None], port: int, token: str) -> None:
    """The hook under AGENTBOX with AGENTBOX_BROKER 127.0.0.1:`port` and the broker's `token`,
    through a proxy of the probe: with an HTTP_PROXY whose user holds `%2B` and `%3D`, and an
    http_proxy where nothing listens, it sends the CONNECT through HTTP_PROXY with the Basic
    credential of the decoded user and password and prints the path; with only an http_proxy that
    has no user, it sends no Proxy-Authorization; with a user and no password, it sends the
    credential of the user and an empty password; a proxy that answers 403 gets no payload and the
    hook's line quotes it; an answer longer than 8 KiB refuses; a broker of the probe that replies
    1.5 s after the request's newline (`reply_late`) reaches the hook through a relay that closes
    the tunnel RELAY_GRACE seconds after one side ends, as srt's socat relays on Linux do
    (`linux-sandbox-utils.js:1204-1206` and `:1456-1457` of srt 0.0.81, no `-t`), so the hook
    keeps its writing side open; and AGENTBOX_BROKER 127.0.0.1:1 and 127.0.0.1:65535 reach the
    proxy's CONNECT."""
    env = {
        **TCP_ENV,
        "AGENTBOX": "1",
        "AGENTBOX_BROKER": f"127.0.0.1:{port}",
        "AGENTBOX_BROKER_TOKEN": token,
        "NO_PROXY": "localhost,127.0.0.1",
        "no_proxy": "localhost,127.0.0.1",
    }
    credential = "Basic " + base64.b64encode(b"srt.YQ==+:p@ss").decode("ascii")

    def upper(proxy: int) -> dict[str, str]:
        # http_proxy names a port where nothing listens: HTTP_PROXY comes first.
        return {
            "HTTP_PROXY": f"http://srt.YQ%3D%3D%2B:p%40ss@localhost:{proxy}",
            "http_proxy": "http://127.0.0.1:1",
        }

    def lower(proxy: int) -> dict[str, str]:
        return {"http_proxy": f"http://127.0.0.1:{proxy}"}

    def user(proxy: int) -> dict[str, str]:
        return {"http_proxy": f"http://srt@127.0.0.1:{proxy}"}

    def said(proc: subprocess.CompletedProcess[str] | None) -> str:
        return "timeout" if proc is None else f"exit {proc.returncode}, {proc.stdout!r}, {proc.stderr!r}"

    proc, started, seen = proxied(TUNNEL, credential, env, upper)
    add(
        (
            proc is not None and proc.returncode == 0 and proc.stdout == TCP_PATH + "\n" and not started,
            f"a create through the proxy of HTTP_PROXY prints the broker's path and exits 0: {said(proc)}",
        )
    )
    add(
        (
            seen.get("request") == f"CONNECT 127.0.0.1:{port} HTTP/1.1" and seen.get("auth") == credential,
            f"the hook sends CONNECT 127.0.0.1:{port} with the Basic credential of the decoded user and "
            f"password: {seen}",
        )
    )
    proc, _, seen = proxied(TUNNEL, None, env, lower)
    add(
        (
            proc is not None
            and proc.returncode == 0
            and proc.stdout == TCP_PATH + "\n"
            and "auth" in seen
            and seen["auth"] is None,
            f"a create through the proxy of http_proxy, a URL with no user, sends no Proxy-Authorization: "
            f"{said(proc)}, {seen}",
        )
    )
    alone = "Basic " + base64.b64encode(b"srt:").decode("ascii")
    proc, _, seen = proxied(TUNNEL, alone, env, user)
    add(
        (
            proc is not None and proc.returncode == 0 and seen.get("auth") == alone,
            f"a create through a proxy URL with a user and no password sends the Basic credential of "
            f"the user and an empty password: {said(proc)}, {seen}",
        )
    )
    for label, head, word in [
        (
            "answers 403",
            b"HTTP/1.1 403 host is not on the allow list\r\n\r\n",
            "403 host is not on the allow list",
        ),
        (
            "answers with more than 8 KiB",
            b"HTTP/1.1 200 Connection established\r\nX-Pad: " + b"x" * 9000 + b"\r\n\r\n",
            "8192",
        ),
    ]:
        proc, _, seen = proxied(head, None, env, upper)
        lines = proc.stderr.splitlines() if proc is not None else []
        add(
            (
                proc is not None
                and proc.returncode == 1
                and proc.stdout == ""
                and len(lines) == 1
                and lines[0].startswith("worktree hook: ")
                and word in lines[0]
                and seen.get("after") == b"",
                f"a proxy that {label}: the hook exits 1 with one line that holds {word!r} and sends no "
                f"payload: {said(proc)}, {seen.get('after')!r}",
            )
        )
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as slow:
        slow.bind(("127.0.0.1", 0))
        slow.listen()
        thread = threading.Thread(target=reply_late, args=(slow,), daemon=True)
        thread.start()
        target = f"127.0.0.1:{slow.getsockname()[1]}"
        proc, _, _ = proxied(TUNNEL, None, env, lambda proxy: {**lower(proxy), "AGENTBOX_BROKER": target})
        thread.join(TIMEOUT)
    add(
        (
            proc is not None and proc.returncode == 0 and proc.stdout == TCP_PATH + "\n",
            f"a broker that replies 1.5 s after the request's newline, behind a relay that closes the "
            f"tunnel {RELAY_GRACE} s after one side ends, reaches the hook: {said(proc)}",
        )
    )
    for edge in ("127.0.0.1:1", "127.0.0.1:65535"):
        proc, _, seen = proxied(
            b"HTTP/1.1 403 refused by the probe\r\n\r\n",
            None,
            env,
            lambda proxy, edge=edge: {**upper(proxy), "AGENTBOX_BROKER": edge},
        )
        add(
            (
                seen.get("request") == f"CONNECT {edge} HTTP/1.1",
                f"the hook takes AGENTBOX_BROKER {edge} and asks the proxy for it: {said(proc)}, {seen}",
            )
        )


def tcp_client_cases(report: Callable[[object, str], None]) -> None:
    """The hook under AGENTBOX with AGENTBOX_BROKER 127.0.0.1:<port>, with no HTTP_PROXY and no
    http_proxy, with no or an empty AGENTBOX_BROKER_TOKEN, with an HTTP_PROXY that is no http URL
    with a host and a port, or with an AGENTBOX_BROKER that is no `127.0.0.1:<port>` from 1 to
    65535, such as the socket path `/x/broker.sock`: it exits 1 with one line that names the
    variable and not the proxy's credential, and opens no connection to a listener of the probe at
    that port and in the proxy's URL."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sentinel:
        sentinel.bind(("127.0.0.1", 0))
        sentinel.listen()
        sentinel.settimeout(0)
        port = sentinel.getsockname()[1]
        good = {
            "AGENTBOX": "1",
            "AGENTBOX_BROKER": f"127.0.0.1:{port}",
            "AGENTBOX_BROKER_TOKEN": "t" * 64,
            "HTTP_PROXY": f"http://srt:secret@127.0.0.1:{port}",
        }
        for label, change, words in [
            ("no HTTP_PROXY and no http_proxy", {"HTTP_PROXY": None}, ("HTTP_PROXY",)),
            ("no AGENTBOX_BROKER_TOKEN", {"AGENTBOX_BROKER_TOKEN": None}, ("AGENTBOX_BROKER_TOKEN",)),
            ("an empty AGENTBOX_BROKER_TOKEN", {"AGENTBOX_BROKER_TOKEN": ""}, ("AGENTBOX_BROKER_TOKEN",)),
            (
                "an HTTP_PROXY of another scheme",
                {"HTTP_PROXY": f"socks5://srt:secret@127.0.0.1:{port}"},
                ("HTTP_PROXY", "no URL"),
            ),
            (
                "an HTTP_PROXY with no port",
                {"HTTP_PROXY": "http://srt:secret@127.0.0.1"},
                ("HTTP_PROXY", "no URL"),
            ),
            (
                "an HTTP_PROXY with no host",
                {"HTTP_PROXY": f"http://srt:secret@:{port}"},
                ("HTTP_PROXY", "no URL"),
            ),
            (
                "an HTTP_PROXY whose port is out of range",
                {"HTTP_PROXY": "http://srt:secret@127.0.0.1:99999"},
                ("HTTP_PROXY", "no URL"),
            ),
            (
                "an AGENTBOX_BROKER that is a socket path",
                {"AGENTBOX_BROKER": "/x/broker.sock"},
                ("AGENTBOX_BROKER", "/x/broker.sock", "not 127.0.0.1:<port>"),
            ),
            (
                "AGENTBOX_BROKER 127.0.0.1:0",
                {"AGENTBOX_BROKER": "127.0.0.1:0"},
                ("AGENTBOX_BROKER", "127.0.0.1:0"),
            ),
            (
                "AGENTBOX_BROKER 127.0.0.1:65536",
                {"AGENTBOX_BROKER": "127.0.0.1:65536"},
                ("AGENTBOX_BROKER", "127.0.0.1:65536"),
            ),
            (
                "AGENTBOX_BROKER 127.0.0.1:123456",
                {"AGENTBOX_BROKER": "127.0.0.1:123456"},
                ("AGENTBOX_BROKER", "127.0.0.1:123456"),
            ),
            (
                "AGENTBOX_BROKER 127.0.0.1:80 and a newline",
                {"AGENTBOX_BROKER": "127.0.0.1:80\n"},
                ("AGENTBOX_BROKER", "127.0.0.1:80\\n"),
            ),
            (
                "AGENTBOX_BROKER localhost:8080",
                {"AGENTBOX_BROKER": "localhost:8080"},
                ("AGENTBOX_BROKER", "localhost:8080"),
            ),
            (
                "AGENTBOX_BROKER tcp://127.0.0.1:1",
                {"AGENTBOX_BROKER": "tcp://127.0.0.1:1"},
                ("AGENTBOX_BROKER", "tcp://127.0.0.1:1"),
            ),
        ]:
            variables = {k: v for k, v in {**good, **change}.items() if v is not None}
            payload = {"hook_event_name": "WorktreeCreate", "cwd": WT_REPO, "name": "tcp"}
            proc, started = worktree_run(payload, {**TCP_ENV, **variables})
            try:
                connection, _ = sentinel.accept()
            except BlockingIOError:
                connected = False
            else:
                connection.close()
                connected = True
            lines = proc.stderr.splitlines() if proc is not None else []
            report(
                proc is not None
                and proc.returncode == 1
                and proc.stdout == ""
                and len(lines) == 1
                and lines[0].startswith("worktree hook: ")
                and all(word in lines[0] for word in words)
                and "secret" not in proc.stderr
                and not connected
                and not started,
                f"{label}: the hook exits 1 with one line that names {' and '.join(words)}, and opens no "
                f"connection: {'timeout' if proc is None else (proc.returncode, proc.stderr)}, "
                f"connected {connected}, {started}",
            )


def worktree_git_cases() -> tuple[int, int]:
    """`worktree.py`'s git work on the fixture of `worktree_fixture`: a create and a remove without
    `AGENTBOX` and through a broker, with no hook of the repository run; the refusals of the
    repository check and of a worktree path that is a link, which start no git; the refusals of
    the git config (`config_check_cases`); git pinned to the checked repository
    (`discovery_cases`); the GIT_ALLOW_PROTOCOL of every git; the client's
    refusals under `AGENTBOX`; the boxed child (`boxed_cases`); the broker's settings file, staging
    directory and profile (`broker_start_cases`); the stop of a git past its timeout
    (`run_git_timeout_cases`) and on a signal to the hook (`run_git_signal_cases`); the handlers
    after that signal and a git started after it (`interrupted_state_case`,
    `interrupted_child_cases`); the failures of a boxed remove and of `undo` whose srt cannot start
    at one step (`boxed_gone_case`, `boxed_norepair_case`, `boxed_prune_case`) or whose git fails
    (`failure_unit_cases`); the branch of a boxed create (`boxed_branch_cases`, `boxed_base_case`,
    `boxed_racer_case`); names that end in a newline or begin with `-` (`name_cases`,
    `boxed_dash_case`) and parents of a digit that is not ASCII (`name_cases`); the broker's
    profile at its end (`broker_profile_cases`); the broker's TCP listener and the client's tunnel
    through a proxy (`broker_tcp_cases`); the life of a broker; and the options of every git that
    the hook starts, recorded in this process: (number of cases, number wrong)."""
    worktree_fixture()
    total = wrong = 0

    def report(ok: object, label: str) -> None:
        nonlocal total, wrong
        total += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  [worktree ]  {label}")

    marker = pathlib.Path(WT_MARKER)

    def create(name: str, cwd: str = WT_REPO) -> dict[str, str]:
        return {"hook_event_name": "WorktreeCreate", "cwd": cwd, "name": name}

    def remove(name: str) -> dict[str, str]:
        return {"hook_event_name": "WorktreeRemove", "worktree_path": f"{WT_ROOT}/Repo-{name}"}

    def made(stdout: str, name: str) -> bool:
        """Whether `stdout` names the worktree `Repo-<name>`, which exists, with its HEAD on the
        branch `name`, read from the HEAD of its admin directory."""
        want = pathlib.Path(WT_ROOT, f"Repo-{name}").resolve()
        dot = want / ".git"
        if pathlib.Path(stdout.strip()).resolve() != want or not dot.is_file():
            return False
        admin = pathlib.Path(dot.read_text(encoding="utf-8").strip().removeprefix("gitdir: "))
        head = admin / "HEAD"
        return head.is_file() and head.read_text(encoding="utf-8") == f"ref: refs/heads/{name}\n"

    def said(proc: subprocess.CompletedProcess[str] | None) -> str:
        return "timeout" if proc is None else f"exit {proc.returncode}, {proc.stdout!r}, {proc.stderr!r}"

    # Check the pre-git refusals before `remove("direct")`, whose `git worktree repair` can rewrite
    # another worktree's `.git` file (such as `Repo-via`) on Git 2.48+.
    for label, payload in [
        ("a cwd outside the fixture's Research", create("outside", WT_OUTSIDE)),
        ("a cwd whose .git is a symbolic link", create("link", WT_R + "/Linked")),
        ("a worktree whose admin directory holds another commondir", remove("common")),
        ("a worktree whose admin directory holds another gitdir", remove("gitdir")),
        (
            "a worktree whose .git file names its admin directory through a .git link",
            remove("via"),
        ),
        (
            "a worktree below the fixture's Research of a repository outside it",
            {"hook_event_name": "WorktreeRemove", "worktree_path": f"{WT_ROOT}/Outside-x"},
        ),
        ("a worktree path that is a symbolic link", create("linked")),
    ]:
        proc, started = worktree_run(payload, WT_ENV)
        report(
            proc is not None and proc.returncode == 1 and not started,
            f"{label}: exits 1 and starts no git: {said(proc)}, {started}",
        )
    report(
        pathlib.Path(WT_ROOT, "Repo-linked").is_symlink()
        and not any(pathlib.Path(FIXTURE.name, "wt-empty").iterdir()),
        "the worktree path that is a link stays a link to an empty directory",
    )
    proc, started = worktree_run(remove("rel"), WT_ENV)
    report(
        proc is not None
        and proc.returncode == 1
        and proc.stderr.count("\n") == 1
        and WT_RELATIVE in proc.stderr
        and not started
        and pathlib.Path(WT_ROOT, "Repo-rel").is_dir(),
        f"a worktree made with --relative-paths: exits 1 with a line that names its gitdir line, "
        f"and starts no git: {said(proc)}, {started}",
    )

    proc, started = worktree_run(create("direct"), WT_ENV)
    report(
        proc is not None and proc.returncode == 0 and made(proc.stdout, "direct") and not marker.exists(),
        f"a create without AGENTBOX prints the path, makes the worktree with its HEAD on the branch and "
        f"runs no post-checkout of core.hooksPath: {said(proc)}, marker {marker.exists()}",
    )
    report(
        started and all(line.split()[:4] == WT_OPTIONS for line in started),
        f"every git of that create gets {' '.join(WT_OPTIONS)} first: {started}",
    )
    proc, started = worktree_run(remove("direct"), WT_ENV)
    report(
        proc is not None and proc.returncode == 0 and not pathlib.Path(WT_ROOT, "Repo-direct").exists(),
        f"a remove without AGENTBOX removes the worktree: {said(proc)}",
    )
    config_check_cases(report)
    discovery_cases(report)
    no_repository_cases(report)

    hook = load_module("worktree_recorded", WORKTREE)
    seen: list[list[str]] = []
    protocols: list[str | None] = []
    real = subprocess.Popen

    def record(args: list[str], **kwargs: Any) -> subprocess.Popen[str]:
        seen.append([str(a) for a in args])
        protocols.append((kwargs.get("env") or os.environ).get("GIT_ALLOW_PROTOCOL"))
        return real(args, **kwargs)

    err = io.StringIO()
    with (
        mock.patch.dict(os.environ, {**WT_ENV, "GIT_ALLOW_PROTOCOL": "file:https:ssh"}, clear=True),
        mock.patch.object(subprocess, "Popen", side_effect=record),
        mock.patch.object(hook, "RESEARCH", pathlib.Path(WT_R)),
        mock.patch.object(hook, "ROOT", pathlib.Path(WT_ROOT)),
        mock.patch.object(hook, "SRT", pathlib.Path(WT_SRT)),
        mock.patch.object(hook, "STAGES", pathlib.Path(WT_STAGES)),
        contextlib.redirect_stderr(err),
    ):
        try:
            path = hook.create(create("recorded"))
            hook.remove({"worktree_path": str(path)})
            outcome = "made and removed"
        except hook.Refusal as e:
            outcome = str(e)
    report(
        outcome == "made and removed"
        and seen
        and all(
            a[:5] == ["git", *WT_OPTIONS]
            or (
                a[:2] == [WT_SRT, "--settings"]
                and "/worktree-stage/cleanup-" in a[2]
                and a[3:9] == ["--", "git", *WT_OPTIONS]
            )
            for a in seen
        )
        and any(a[0] == WT_SRT and "remove" in a for a in seen)
        and not any(a[0] == "git" and "remove" in a for a in seen),
        f"every Git receives {WT_OPTIONS} and direct removal runs inside srt: {outcome}, {seen}",
    )
    report(
        protocols and all(p == "https:ssh" for p in protocols),
        f"every git that the hook starts gets GIT_ALLOW_PROTOCOL=https:ssh, also where the caller sets "
        f"file:https:ssh: {protocols}",
    )
    ssh = pathlib.Path(WT_SSH).read_text(encoding="utf-8") if pathlib.Path(WT_SSH).exists() else ""
    report(
        f"fixture git-upload-pack '{WT_ORIGIN}'" in ssh.splitlines(),
        f"git calls the fixture's ssh with the host and the remote command alone: {ssh.splitlines()[:2]}",
    )

    proc, started = worktree_run(create("nul", "/a\0b"), WT_ENV)
    report(
        proc is not None
        and proc.returncode == 1
        and proc.stderr.startswith("worktree hook: ")
        and proc.stderr.count("\n") == 1
        and not started,
        f"a cwd that holds a NUL byte: exits 1 with one line of the hook and starts no git: {said(proc)}",
    )
    proc = call(WORKTREE, '{"hook_event_name": "WorktreeRemove", "worktree_path": 1}', WT_ENV)
    report(
        proc is not None
        and proc.returncode == 1
        and proc.stderr == "worktree hook: the hook input's worktree_path 1 is not a string\n",
        f"a remove whose worktree_path is no string: exits 1 with one line that says so: {said(proc)}",
    )
    proc, started = worktree_run({"hook_event_name": "WorktreeRemove", "worktree_path": "/a\0b"}, WT_ENV)
    report(
        proc is not None
        and proc.returncode == 1
        and proc.stderr.startswith("worktree hook: ")
        and "NUL byte" in proc.stderr
        and proc.stderr.count("\n") == 1
        and not started,
        f"a worktree_path that holds a NUL byte: exits 1 with one line of the hook and starts no git: "
        f"{said(proc)}",
    )
    broker_unit_cases(hook, report)

    def client_refused(label: str, extra: dict[str, str], word: str) -> None:
        proc, started = worktree_run(create("agentbox"), {**WT_ENV, **extra})
        report(
            proc is not None
            and proc.returncode == 1
            and proc.stdout == ""
            and proc.stderr.count("\n") == 1
            and word in proc.stderr
            and not started
            and not pathlib.Path(WT_ROOT, "Repo-agentbox").exists(),
            f"{label}: exits 1 with one line that names {word} and starts no git: {said(proc)}, {started}",
        )

    client_refused("AGENTBOX=1 and no AGENTBOX_BROKER", {"AGENTBOX": "1"}, "AGENTBOX_BROKER")
    client_refused(
        "AGENTBOX=1 and an empty AGENTBOX_BROKER", {"AGENTBOX": "1", "AGENTBOX_BROKER": ""}, "AGENTBOX_BROKER"
    )
    client_refused(
        "AGENTBOX=1 and an AGENTBOX_BROKER that is a socket path",
        {"AGENTBOX": "1", "AGENTBOX_BROKER": "/x/broker.sock"},
        "AGENTBOX_BROKER is '/x/broker.sock', not 127.0.0.1:<port>",
    )
    boxed_cases(hook, report)
    broker_start_cases(hook, report)
    run_git_timeout_cases(hook, report)
    run_git_signal_cases(hook, report)
    interrupted_state_case(hook, report)
    interrupted_child_cases(hook, report)
    boxed_gone_case(hook, report)
    boxed_norepair_case(hook, report)
    boxed_prune_case(hook, report)
    failure_unit_cases(hook, report)
    boxed_branch_cases(report)
    boxed_base_case(report)
    boxed_racer_case(hook, report)
    boxed_dash_case(report)
    name_cases(hook, report)
    broker_profile_cases(hook, report)
    broker_read_cases(hook, report)
    box_read_cases(hook, report)
    broker_tcp_cases(hook, report)

    broker_life_cases(report, create, remove, made, said)
    return total, wrong


def broker_life_cases(
    report: Callable[[object, str], None],
    create: Callable[..., dict[str, str]],
    remove: Callable[[str], dict[str, str]],
    made: Callable[[str, str], bool],
    said: Callable[[subprocess.CompletedProcess[str] | None], str],
) -> None:
    """The life of a TCP broker that `start_broker` starts, with the boxed git of the fixture: it
    makes its staging directory and profile; the hook reaches it through a proxy of the probe
    (`proxied`) for a create and a remove, which make and remove the worktree with no hook of the
    repository run, and for a remove and a create that it refuses, whose last line names the
    broker's address; it answers a create with its token of 64 KiB and 1 byte, or padded with spaces
    to that size, with the error of the limit, a request that is no JSON or no JSON object, which
    carries no token, with the token error, and one of hook_event_name Other with its token with an
    error, makes no worktree for them, and makes the worktree of a create after them; and it
    exits and removes `.addr`, `-box.json`, its staging directory and its profile within 10 s after
    its parent ends. `create`, `remove`, `made` and `said` are those of `worktree_git_cases`."""
    marker = pathlib.Path(WT_MARKER)
    broker = start_broker("life")
    addr, box = tcp_files(broker.base)
    try:
        up = until(lambda: tcp_address(addr) is not None, 10)
        port, token = tcp_address(addr) or (0, "")
        stage = pathlib.Path(WT_STAGES, str(broker.parent.pid))
        own = stage.parent / f"{stage.name}.json"
        report(
            up and stage_state(stage) == (0o700, []) and profile_state(own) == (0o600, profiled(stage)),
            f"the broker makes its staging directory with mode 700, empty, and its profile with mode 600, "
            f"the settings file with that directory appended to filesystem.allowWrite: "
            f"{up}, {stage_state(stage)}, {profile_state(own)}",
        )
        address = f"127.0.0.1:{port}"
        env = {**TCP_ENV, "AGENTBOX": "1", "AGENTBOX_BROKER": address, "AGENTBOX_BROKER_TOKEN": token}

        def through(payload: dict[str, str]) -> tuple[subprocess.CompletedProcess[str] | None, list[str]]:
            proc, started, _ = proxied(
                TUNNEL, None, env, lambda proxy: {"http_proxy": f"http://127.0.0.1:{proxy}"}, payload
            )
            return proc, started

        proc, _ = through(create("brokered"))
        report(
            proc is not None
            and proc.returncode == 0
            and made(proc.stdout, "brokered")
            and not marker.exists(),
            f"a create through the broker prints the path, makes the worktree with its HEAD on the "
            f"branch and runs no post-checkout: {said(proc)}",
        )
        proc, _ = through(remove("brokered"))
        report(
            proc is not None
            and proc.returncode == 0
            and proc.stdout == ""
            and not pathlib.Path(WT_ROOT, "Repo-brokered").exists(),
            f"a remove through the broker removes the worktree and prints nothing: {said(proc)}",
        )
        proc, _ = through(remove("brokered"))
        report(
            proc is not None
            and proc.returncode == 1
            and proc.stdout == ""
            and address in (proc.stderr.splitlines() or [""])[-1],
            f"a remove that the broker refuses, of a worktree that no longer exists: exits 1 with a last "
            f"line that names the broker's address: {said(proc)}",
        )
        proc, started = through(create("refused", WT_OUTSIDE))
        report(
            proc is not None
            and proc.returncode == 1
            and proc.stdout == ""
            and WT_OUTSIDE in proc.stderr
            and address in (proc.stderr.splitlines() or [""])[-1]
            and not started,
            f"a create that the broker refuses: exits 1, writes the broker's lines and one that names "
            f"the broker's address, and starts no git: {said(proc)}, {started}",
        )
        # 64 KiB and 1 byte with no newline: the broker reads every byte, so its close resets nothing.
        size = 64 * 1024 + 1
        limit = f"larger than {64 * 1024} bytes"
        unkeyed = "the request carries no valid token"
        padded = {**create("big"), "pad": "", "broker_token": token}
        padded["pad"] = "x" * (size - len(json.dumps(padded).encode()))
        spaced = json.dumps({**create("big"), "broker_token": token}).encode()
        for label, data, end, word in [
            ("a create of 64 KiB and 1 byte with its token", json.dumps(padded).encode(), b"", limit),
            (
                "a create with its token followed by spaces to 64 KiB and 1 byte",
                spaced + b" " * (size - len(spaced)),
                b"",
                limit,
            ),
            ("a request that is no JSON, so carries no token,", b"not json", b"\n", unkeyed),
            ("a request that is no JSON object, so carries no token,", b"[1]", b"\n", unkeyed),
            (
                "a request of hook_event_name Other with its token",
                json.dumps({"hook_event_name": "Other", "broker_token": token}).encode(),
                b"\n",
                "Other",
            ),
        ]:
            reply = tcp_request(port, data, end)
            report(
                (end != b"" or len(data) == size)
                and reply is not None
                and isinstance(reply.get("error"), str)
                and word in reply["error"]
                and "path" not in reply
                and not pathlib.Path(WT_ROOT, "Repo-big").exists(),
                f"the broker answers {label} with an error that names {word!r} and makes no worktree: "
                f"{len(data)} bytes, {reply}",
            )
        reply = tcp_request(port, json.dumps({**create("after"), "broker_token": token}).encode())
        report(
            reply is not None and isinstance(reply.get("path"), str) and made(reply["path"], "after"),
            f"the broker makes the worktree of a create after those requests, with its HEAD on the "
            f"branch: {reply}",
        )
        if broker.parent.stdin is not None:
            broker.parent.stdin.close()
        broker.parent.wait(timeout=TIMEOUT)
        gone = until(
            lambda: ended(broker.pid) and not any(p.exists(follow_symlinks=False) for p in (addr, box)), 10
        )
        report(gone, "the broker exits and removes .addr and -box.json within 10 s after its parent ends")
        cleared = until(
            lambda: not stage.exists(follow_symlinks=False) and not own.exists(follow_symlinks=False), 10
        )
        report(
            cleared,
            "the broker removes its staging directory and its profile within 10 s after its parent ends",
        )
    finally:
        stop_broker(broker)


# `LINK` is a symlink inside the tree that points out of it, made by `fixture`.
LINK = R + "/probe-link-out"

# `edit-scope.py`, in this order, because `--record` writes the grants that later cases read:
# (record, session, path or None, extra input fields, expected). A gated path below a worktree asks
# until `--record` grants it to the session; a main checkout always asks.
WT2 = R + "/.worktrees/Foo-other"
EDITSCOPE = HOOKS + "edit-scope.py"
EDITSCOPE_LINKS = {
    WT + "/.githooks/linked": WT + "/src",
    WT + "/hook-alias": WT + "/.githooks",
    WT + "/.githooks/shared": WT2 + "/.githooks",
}
EDITSCOPE_CASES: list[tuple[bool, str, str | None, dict[str, str], str]] = [
    (False, "a", WT + "/.githooks/pre-commit", {}, "ask"),
    (False, "a", WT + "/.github/workflows/CI.yml", {}, "ask"),
    (False, "a", PKG + "/.githooks/pre-commit", {}, "ask"),
    (False, "a", WT + "/src/Foo.jl", {}, "pass"),
    (False, "a", HOME + "/elsewhere/x/.githooks/pre-commit", {}, "pass"),
    # A grant comes only from `--record`, and only below a worktree.
    (True, "a", PKG + "/.githooks/pre-commit", {}, "pass"),
    (False, "a", PKG + "/.githooks/pre-commit", {}, "ask"),
    (True, "a", WT + "/.githooks/pre-commit", {}, "pass"),
    (False, "a", WT + "/.githooks/pre-commit", {}, "pass"),
    (False, "a", WT + "/.github/workflows/CI.yml", {}, "pass"),
    (False, "a", WT + "/docs/.github/workflows/x.yml", {}, "pass"),
    (False, "a", ".githooks/pre-push", {"cwd": WT}, "pass"),
    (False, "a", WT + "/../Foo-other/.githooks/pre-commit", {}, "ask"),
    (False, "a", WT2 + "/.githooks/pre-commit", {}, "ask"),
    (False, "b", WT + "/.githooks/pre-commit", {}, "ask"),
    (False, "", WT + "/.githooks/pre-commit", {}, "ask"),
    (False, "a", PKG + "/.githooks/pre-commit", {}, "ask"),
    (False, "a", None, {"notebook_path": WT2 + "/.github/workflows/n.ipynb"}, "ask"),
    # A symlinked directory must preserve protection on either side and respect grant scope.
    (False, "link", "../.githooks/linked/Foo.jl", {"cwd": WT + "/src"}, "ask"),
    (False, "link", WT + "/hook-alias/pre-commit", {}, "ask"),
    (True, "link", WT + "/.githooks/linked/Foo.jl", {}, "pass"),
    (False, "link", WT + "/hook-alias/pre-commit", {}, "pass"),
    (False, "link", WT + "/.githooks/shared/pre-commit", {}, "ask"),
    (True, "link", WT + "/.githooks/shared/pre-commit", {}, "pass"),
    (False, "link", WT2 + "/.githooks/pre-commit", {}, "ask"),
    # Fail closed before the edit; never block after it.
    (False, "a", ".githooks/pre-push", {}, "ask"),
    (True, "a", ".githooks/pre-push", {}, "pass"),
]
EDITSCOPE_PAYLOADS = [
    ((), "not json at all", "ask"),
    ((), '{"tool_input":{}}', "pass"),
    ((), '{"session_id":"a"}', "ask"),
    (("--record",), "not json at all", "pass"),
    (("--record",), '{"session_id":"a"}', "pass"),
]

# `prompt-log.py` decides nothing: every payload exits 0 with no output.
PROMPTLOG = HOOKS + "prompt-log.py"
PROMPTLOG_CASES = [
    '{"tool_name":"Bash","tool_input":{"command":"ls"},"permission_mode":"default"}',
    '{"tool_name":"Write","tool_input":{"file_path":"/x","content":"' + "a" * 5000 + '"}}',
    "not json at all",
    "",
    "[1]",
]

# The fixture of `worktree.py sweep`, in a home of its own below the fixture directory, SW_HOME.
# Its `Research` holds `Repo`, whose `origin/HEAD` names its one commit, and `Watched`, whose
# `.git/config` holds a `core.fsmonitor` that writes SW_MARKER, which the hook refuses. Below
# `Research/.worktrees`, by name: the worktrees of `Repo` of SW_KINDS, made with SW_AGED dated two
# FRESH spans back, `dirty` with an untracked file and `ahead` with a commit of its own; `lost`, whose
# record is gone; `bare`, with no `.git`; `forged`, whose `.git` file names the admin directory of a
# worktree of SW_OUTSIDE, a repository outside `Research`; `Watched-x`, an old clean worktree of
# `Watched`; and a hidden `.claude`. SW_BIN holds a `git` that appends its arguments to SW_LOG and,
# on a `worktree remove`, sends its parent, the hook, a SIGTERM.
SW_HOME = FIXTURE.name + "/sw"
SW_R = SW_HOME + "/Research"
SW_REPO = SW_R + "/Repo"
SW_ROOT = SW_R + "/.worktrees"
SW_OUTSIDE = FIXTURE.name + "/sw-outside"
SW_MARKER = FIXTURE.name + "/sw-marker"
SW_BIN = FIXTURE.name + "/sw-bin"
SW_LOG = FIXTURE.name + "/sw-git.log"
SW_SRT_LOG = FIXTURE.name + "/sw-srt.log"
SW_ENV = {**WORKTREE_ENV, "HOME": SW_HOME}
SW_KINDS = {
    "old": "removable",
    "old2": "removable",
    "fresh": "kept",
    "dirty": "kept",
    "ahead": "kept",
    "lost": "orphan",
    "bare": "orphan",
    "forged": "kept",
}
SW_AGED = ("old", "old2", "dirty", "ahead")


def sweep_fixture() -> None:
    """Make the repositories, the worktrees and the signalling `git` of SW_HOME's fixture."""
    git = shutil.which("git") or "git"
    env = {**WORKTREE_ENV, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
    env |= {f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER") for what, value in WHO}

    def run(*args: str) -> None:
        subprocess.run([git, *args], env=env, check=True, capture_output=True, timeout=60)

    run("init", "-q", "-b", "main", SW_REPO)
    run("-C", SW_REPO, "commit", "-q", "--allow-empty", "-m", "fixture")
    run("-C", SW_REPO, "update-ref", "refs/remotes/origin/main", "HEAD")
    run("-C", SW_REPO, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    for name in ("old", "old2", "fresh", "dirty", "ahead", "lost"):
        run("-C", SW_REPO, "worktree", "add", "-q", "--detach", f"{SW_ROOT}/Repo-{name}", "origin/main")
    pathlib.Path(SW_ROOT, "Repo-dirty", "b").write_text("b\n", encoding="utf-8")
    run("-C", f"{SW_ROOT}/Repo-ahead", "commit", "-q", "--allow-empty", "-m", "ahead")
    shutil.rmtree(pathlib.Path(SW_REPO, ".git", "worktrees", "Repo-lost"))
    pathlib.Path(SW_ROOT, "Repo-bare").mkdir()
    pathlib.Path(SW_ROOT, ".claude").mkdir()
    run("init", "-q", "-b", "main", SW_OUTSIDE)
    run("-C", SW_OUTSIDE, "commit", "-q", "--allow-empty", "-m", "fixture")
    run("-C", SW_OUTSIDE, "worktree", "add", "-q", "--detach", f"{SW_OUTSIDE}-x")
    forged = pathlib.Path(SW_ROOT, "Repo-forged")
    forged.mkdir()
    admin = pathlib.Path(SW_OUTSIDE, ".git", "worktrees", pathlib.Path(f"{SW_OUTSIDE}-x").name).resolve()
    (forged / ".git").write_text(f"gitdir: {admin}\n", encoding="utf-8")
    watched = SW_R + "/Watched"
    run("init", "-q", "-b", "main", watched)
    run("-C", watched, "commit", "-q", "--allow-empty", "-m", "fixture")
    run("-C", watched, "update-ref", "refs/remotes/origin/main", "HEAD")
    run("-C", watched, "worktree", "add", "-q", "--detach", f"{SW_ROOT}/Watched-x", "origin/main")
    run("-C", watched, "config", "core.fsmonitor", f"touch '{SW_MARKER}'; false")
    for name in SW_AGED:
        sweep_aged(SW_REPO, f"{SW_ROOT}/Repo-{name}")
    sweep_aged(watched, f"{SW_ROOT}/Watched-x")
    sweep_aged(SW_OUTSIDE, str(admin))
    srt = pathlib.Path(SW_HOME, ".local", "bin", "srt")
    srt.parent.mkdir(parents=True)
    srt.write_text(
        "#!/bin/sh\n"
        f"""printf '%s\\n' "$*" >> '{SW_SRT_LOG}'\n"""
        'test "$1" = --settings && test -f "$2" && test "$3" = -- || exit 2\n'
        'shift 3\nexec "$@"\n',
        encoding="utf-8",
    )
    srt.chmod(0o755)
    wrapper = pathlib.Path(SW_BIN, "git")
    wrapper.parent.mkdir()
    wrapper.write_text(
        f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> '{SW_LOG}'\n"
        f'case " $* " in *" worktree remove "*) kill -TERM "$PPID"; sleep 10 ;; esac\n'
        f"exec '{git}' \"$@\"\n",
        encoding="utf-8",
    )
    wrapper.chmod(0o755)


# The author and committer of the sweep fixture's commits.
WHO = (("NAME", "probe"), ("EMAIL", "probe@example.org"))


def sweep_aged(repo: str, tree: str) -> None:
    """Date the record of the worktree `tree` of `repo`, or the admin directory `tree`, two FRESH
    spans back."""
    old = time.time() - 2 * 12 * 3600
    record = pathlib.Path(tree)
    if not record.is_relative_to(pathlib.Path(repo, ".git").resolve()):
        record = pathlib.Path(repo, ".git", "worktrees", record.name)
    for path in (record, record / "HEAD", record / "index", record / "logs" / "HEAD"):
        if path.exists():
            os.utime(path, (old, old))


def sweep_run(
    args: tuple[str, ...], env: dict[str, str] = SW_ENV, cwd: str = FIXTURE.name
) -> subprocess.CompletedProcess[str] | None:
    """`worktree.py <args>` in `cwd` with `env` and an empty stdin; None after the timeout."""
    try:
        return subprocess.run(
            [sys.executable, WORKTREE, *args],
            input="",
            capture_output=True,
            text=True,
            env=env,
            cwd=cwd,
            timeout=TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return None


def linked_metadata_cases(report: Callable[[object, str], None]) -> None:
    """Sweep judgment and direct removal refuse redirected metadata before starting Git."""
    hook = load_module("worktree_linked_metadata", WORKTREE)
    tree = pathlib.Path(SW_ROOT, "Repo-old").resolve()
    admin = pathlib.Path(SW_REPO, ".git", "worktrees", tree.name).resolve()
    for path in (admin.parent, admin, admin / "commondir", admin / "gitdir"):
        original = path.with_name(f"{path.name}-saved")
        is_dir = path.is_dir()
        path.rename(original)
        path.symlink_to(original, target_is_directory=is_dir)
        try:
            with (
                mock.patch.object(hook, "ROOT", tree.parent),
                mock.patch.object(hook, "RESEARCH", tree.parent.parent),
                mock.patch.object(
                    hook, "run_git", return_value=subprocess.CompletedProcess([], 1, "", "")
                ) as git,
            ):
                found = hook.judge(tree, time.time())
                try:
                    hook.remove({"worktree_path": str(tree)})
                    why = ""
                except hook.Refusal as err:
                    why = str(err)
            report(
                found.kind == "kept" and str(path) in found.why and str(path) in why and not git.called,
                f"sweep and removal refuse a symlink at {path} before Git: {found.why!r}, {why!r}",
            )
        finally:
            path.unlink()
            original.rename(path)
    # Empty or whitespace-only worktree_path is refused before Path.resolve() even when cwd is a
    # registered worktree directly under ROOT.
    for empty in ("", "   "):
        with (
            contextlib.chdir(tree),
            mock.patch.object(hook, "ROOT", tree.parent),
            mock.patch.object(hook, "RESEARCH", tree.parent.parent),
        ):
            try:
                hook.remove({"worktree_path": empty})
                why = ""
            except hook.Refusal as err:
                why = str(err)
        report(
            "empty" in why and tree.is_dir(),
            f"remove refuses empty worktree_path {empty!r} from inside a worktree "
            f"without deleting it: {why!r}",
        )
    # An unreadable .git file returns None from record_of and is classified as orphan in survey.
    unreadable = tree.parent / "Repo-unreadable"
    unreadable.mkdir()
    bad_git = unreadable / ".git"
    bad_git.write_text("gitdir: /x\n", encoding="utf-8")
    bad_git.chmod(0)  # not private: test fixture made unreadable for record_of
    try:
        rec = hook.record_of(unreadable)
        found_all = hook.survey(tree.parent, time.time())
        orphan = next((item for item in found_all if item.path == unreadable), None)
    finally:
        bad_git.chmod(0o644)
        shutil.rmtree(unreadable)
    report(
        rec is None and orphan is not None and orphan.kind == "orphan",
        f"an unreadable .git file returns None from record_of and is orphan in survey: {rec!r}, {orphan!r}",
    )


def worktree_sweep_cases() -> tuple[int, int]:
    """`worktree.py`'s command-line forms: `add <name>` and `remove <path>` on the fixture of
    `worktree_fixture`, wrong arguments, and `sweep` on the fixture of `sweep_fixture`: the dry run
    lists each worktree with its kind and removes none, and starts no git of a repository that the
    hook refuses; a SIGTERM during the first of two removals ends `sweep --apply` with 143 before the
    second; `--apply` removes each removable worktree alone; a refused removal exits 1 with one line
    that names the count, and the next removal still runs: (number of cases, number wrong)."""
    total = wrong = 0

    def report(ok: object, label: str) -> None:
        nonlocal total, wrong
        total += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  [wt-sweep ]  {label}")

    def said(proc: subprocess.CompletedProcess[str] | None) -> str:
        return "timeout" if proc is None else f"exit {proc.returncode}, {proc.stdout!r}, {proc.stderr!r}"

    made = pathlib.Path(WT_ROOT, "Repo-argv")
    proc = sweep_run(("add", "argv"), WT_ENV, WT_REPO)
    report(
        proc is not None and proc.returncode == 0 and proc.stdout == f"{made}\n" and made.is_dir(),
        f"`add argv` in the repository makes the worktree of the working directory and prints its path: {said(proc)}",
    )
    proc = sweep_run(("remove", made.name), WT_ENV, WT_ROOT)
    report(
        proc is not None and proc.returncode == 0 and not made.exists(),
        f"`remove <relative path>` removes the worktree that the path names from the working directory: {said(proc)}",
    )
    for args in (
        ("add",),
        ("add", "a", "b"),
        ("remove",),
        ("sweep", "--bogus"),
        ("sweep", "--apply", "x"),
        ("x",),
    ):
        proc = sweep_run(args)
        report(
            proc is not None and proc.returncode == 1 and proc.stderr == f"worktree hook: {USAGE_LINE}\n",
            f"`{' '.join(args)}` exits 1 with the usage line: {said(proc)}",
        )

    sweep_fixture()
    linked_metadata_cases(report)
    proc = sweep_run(("sweep",))
    lines = proc.stdout.splitlines() if proc is not None else []
    listed = {words[1]: words[0] for words in (line.split() for line in lines[:-1])}
    want = {f"{SW_ROOT}/Repo-{name}": kind for name, kind in SW_KINDS.items()} | {
        f"{SW_ROOT}/Watched-x": "kept"
    }
    report(
        proc is not None
        and proc.returncode == 1
        and listed == want
        and lines[-1:] == ["would remove 2 worktrees"]
        and all(pathlib.Path(path).exists() for path in want),
        f"the dry run lists each worktree with its kind, and not the hidden .claude, removes none and exits 1: {said(proc)}",
    )
    report(
        proc is not None
        and f"{'kept':<9}  {SW_ROOT}/Repo-forged  the hook refuses it: " in proc.stdout
        and f"{'kept':<9}  {SW_ROOT}/Watched-x  the hook refuses it: " in proc.stdout
        and not pathlib.Path(SW_MARKER).exists(),
        "a worktree whose .git names a repository outside Research, and one of a repository whose "
        f"config holds core.fsmonitor, are kept, and no git runs that config: {said(proc)}",
    )
    pathlib.Path(SW_LOG).unlink(missing_ok=True)
    signalling = {**SW_ENV, "PATH": SW_BIN + ":" + SW_ENV.get("PATH", "/usr/bin:/bin")}
    proc = sweep_run(("sweep", "--apply"), signalling)
    log = pathlib.Path(SW_LOG)
    started = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    removes = [line for line in started if "worktree remove" in line]
    report(
        proc is not None
        and proc.returncode == 128 + signal.SIGTERM
        and len(removes) == 1
        and pathlib.Path(SW_ROOT, "Repo-old").is_dir()
        and pathlib.Path(SW_ROOT, "Repo-old2").is_dir(),
        f"a SIGTERM during the first of two removals ends sweep --apply with 143 before the second: {said(proc)} {removes}",
    )
    proc = sweep_run(("sweep", "--apply"))
    report(
        proc is not None
        and proc.returncode == 0
        and not pathlib.Path(SW_ROOT, "Repo-old").exists()
        and not pathlib.Path(SW_ROOT, "Repo-old2").exists()
        and all(
            pathlib.Path(SW_ROOT, f"Repo-{name}").exists()
            for name, kind in SW_KINDS.items()
            if kind != "removable"
        )
        and pathlib.Path(SW_ROOT, "Watched-x").is_dir()
        and not pathlib.Path(SW_MARKER).exists(),
        f"sweep --apply removes each removable worktree and no other: {said(proc)}",
    )
    sandboxed = pathlib.Path(SW_SRT_LOG).read_text(encoding="utf-8").splitlines()
    report(
        all(
            any("/worktree-stage/cleanup-" in line and operation in line for line in sandboxed)
            for operation in (" status --porcelain", " merge-base ", " worktree remove ")
        ),
        "sweep status, ancestry and removal run through srt with a private cleanup profile",
    )
    srt = pathlib.Path(SW_HOME, ".local", "bin", "srt")
    srt.chmod(0o644)
    try:
        proc = sweep_run(("sweep",))
        direct = sweep_run(("remove", "Repo-dirty"), SW_ENV, SW_ROOT)
    finally:
        srt.chmod(0o755)
    report(
        proc is not None
        and "cleanup requires srt" in proc.stdout
        and direct is not None
        and direct.returncode == 1
        and "cleanup requires srt" in direct.stderr
        and pathlib.Path(SW_ROOT, "Repo-dirty").is_dir()
        and sandboxed == pathlib.Path(SW_SRT_LOG).read_text(encoding="utf-8").splitlines(),
        "sweep and direct removal keep the worktree without falling back when srt is unavailable",
    )
    git = shutil.which("git") or "git"
    for name in ("old3", "old4"):
        subprocess.run(
            [
                git,
                "-C",
                SW_REPO,
                "worktree",
                "add",
                "-q",
                "--detach",
                f"{SW_ROOT}/Repo-{name}",
                "origin/main",
            ],
            env={**WORKTREE_ENV, "GIT_CONFIG_GLOBAL": "/dev/null"},
            check=True,
            capture_output=True,
            timeout=60,
        )
        sweep_aged(SW_REPO, f"{SW_ROOT}/Repo-{name}")
    shielded = pathlib.Path(SW_ROOT, "Repo-old3", ".githooks")
    shielded.mkdir()
    shielded.chmod(0o500)
    try:
        proc = sweep_run(("sweep", "--apply"))
    finally:
        shielded.chmod(0o700)
    last = proc.stderr.splitlines()[-1:] if proc is not None else []
    report(
        proc is not None
        and proc.returncode == 1
        and len(last) == 1
        and last[0].startswith(
            "worktree hook: 1 of 2 removals failed: Repo-old3: this process cannot write in "
        )
        and pathlib.Path(SW_ROOT, "Repo-old3").is_dir()
        and not pathlib.Path(SW_ROOT, "Repo-old4").exists(),
        f"a refused removal exits 1 with one line that names the count, and the next removal runs: {said(proc)}",
    )
    return total, wrong


# The usage line of `worktree.py`.
USAGE_LINE = (
    "usage: worktree.py [add <name> | remove <path> | sweep [--apply] | "
    "--listen <base> --parent <pid> --settings <file> | --boxed <profile>]"
)

# `context-handoff.py` reads the context size of the last two model calls of the main chain from a
# transcript of the fixture. A transcript is a list of records: (message id, context in tokens) for
# a model call, ("side", tokens) for a sub-agent's call, ("bad", 0) for a line that is not JSON,
# ("syn", 0) for a record that Claude Code writes itself, such as an API error, and ("pad", bytes)
# for a user record of that size, which puts the calls before it into an earlier block of the
# hook's read. Its 412k call is split in two input counts, and written twice, as Claude
# Code writes one record per content block. A case: (transcript, event, extra payload fields,
# expected), where "pass" is no output and exit 0, and "<k>k" the context line with that size.
CONTEXT = HOOKS + "context-handoff.py"
CONTEXT_TRANSCRIPTS = {
    "below": [("a", 120_000), ("b", 300_000)],
    "crosses": [("a", 350_000), ("b", 412_000), ("b", 412_000)],
    "above": [("a", 410_000), ("b", 412_000)],
    "step": [("a", 495_000), ("b", 505_000)],
    "side": [("a", 300_000), ("side", 520_000)],
    "bad": [("a", 350_000), ("b", 412_000), ("bad", 0)],
    "padded": [("a", 350_000), ("b", 412_000), ("pad", 300_000)],
    "one": [("b", 412_000)],
    "error-last": [("a", 410_000), ("b", 412_000), ("syn", 0)],
    "error-between": [("a", 410_000), ("syn", 0), ("b", 412_000)],
}
CONTEXT_CASES: list[tuple[str, str, dict[str, str], str]] = [
    ("below", "UserPromptSubmit", {}, "pass"),
    ("below", "PostToolUse", {}, "pass"),
    ("crosses", "UserPromptSubmit", {}, "412k"),
    ("crosses", "PostToolUse", {}, "412k"),
    ("above", "UserPromptSubmit", {}, "412k"),
    ("above", "PostToolUse", {}, "pass"),
    ("step", "PostToolUse", {}, "505k"),
    ("side", "UserPromptSubmit", {}, "pass"),
    ("bad", "PostToolUse", {}, "412k"),
    ("padded", "PostToolUse", {}, "412k"),
    ("one", "PostToolUse", {}, "412k"),
    ("error-last", "UserPromptSubmit", {}, "412k"),
    ("error-between", "PostToolUse", {}, "pass"),
    ("crosses", "PostToolUse", {"agent_id": "x"}, "pass"),
    ("crosses", "SessionStart", {}, "pass"),
    ("missing", "UserPromptSubmit", {}, "pass"),
]


def context_transcript(name: str) -> str:
    """The path of the fixture transcript `name` of CONTEXT_TRANSCRIPTS, written on first use."""
    path = pathlib.Path(FIXTURE.name, f"transcript-{name}.jsonl")
    if name in CONTEXT_TRANSCRIPTS and not path.exists():
        lines: list[str] = []
        for ident, tokens in CONTEXT_TRANSCRIPTS[name]:
            if ident == "bad":
                lines.append("{not json")
            elif ident == "pad":
                lines.append(
                    json.dumps({"type": "user", "message": {"content": "x" * tokens}}, separators=(",", ":"))
                )
            else:
                split = (2, 1000, tokens - 1002) if ident != "syn" else (0, 0, 0)
                usage = dict(
                    zip(
                        ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"),
                        split,
                        strict=True,
                    )
                )
                record = {
                    "type": "assistant",
                    "isSidechain": ident == "side",
                    "message": {
                        "id": ident,
                        "model": "<synthetic>" if ident == "syn" else "claude-opus-5-5",
                        "usage": usage,
                    },
                }
                lines.append(json.dumps(record, separators=(",", ":")))
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def context_answer(proc: subprocess.CompletedProcess[str] | None, event: str) -> str:
    """'pass', the size of the context line as '<k>k', or what else the hook did."""
    if proc is None:
        return "timeout"
    if proc.returncode != 0:
        return f"exit {proc.returncode}"
    if not proc.stdout.strip():
        return "pass"
    try:
        out = json_value(proc.stdout, "the output")["hookSpecificOutput"]
        text = out["additionalContext"]
    except ValueError, KeyError, TypeError:
        return "unreadable output"
    match = re.match(r"Context: (\d+)k tokens, above the hand-off mark of 400k\.", text)
    return f"{match.group(1)}k" if match and out["hookEventName"] == event else f"other output {text[:60]!r}"


# `install-drift.py`, the `SessionStart` hook, runs against an installation that `harness install
# --apply` makes in a fixture of its own, with the dummy profile and tree instructions in the
# fixture. It decides nothing and exits 0: "quiet" is no output, "warn" a `systemMessage`.
DRIFT = HOOKS + "install-drift.py"
REPO = os.path.dirname(os.path.dirname(HOOKS))
STAMP = ".harness-install.json"

# oh-my-pi's guard extension, `adapters/omp/guards.ts`, and OpenCode's plugins,
# `adapters/opencode/plugins/*.ts`, run under `node` with a stub of their APIs. Each is copied into a
# fixture home as `<name>.mjs`, so that a `node` with no TypeScript support loads it too; the files
# therefore hold JavaScript syntax only. A home holds the extension in `extensions/`, or the plugins
# in `plugins/`, beside the path list that `harness install` renders with the dummy profile and the
# home, with this interpreter as its `python`; a copy of the guard package in `hooks/guard/`, never a
# link; and `.ssh/` with mode 000 (CLOSED_SSH), `.omp/`, `Research/P/.git/`,
# `Research/.scratch/build/`, in which the path list lists `rm -rf build/*`, and `bin/`. The groups
# `omp` and `opencode` run each record of their frontend in `tests/guard/corpus.jsonl` through the
# extension or the plugin and the guard, and the edges of the transport that a record cannot hold: an
# interpreter that is missing, a guard that exits 3 after its answer, prints `{`, is killed after its
# answer or does not answer in time, a path list that is missing, malformed or without `python`, and
# a message that the guard cannot read. The timeout case runs a copy whose timeout is 0.3 s, so that
# it costs no 10 s. The group `omp` also runs the GPU shell check on the script files that
# `gpu_script_cases` makes below the home.
#
# An oh-my-pi record holds `tool`, `input`, the `decision` and, where it needs them, `cwd`, the
# session's working directory (CWD by default), `agent`, the kind of the context's agent, and
# `local`, the list in `$PI_CODING_AGENT_DIR/guard-paths.json`. An
# OpenCode record holds `tool`, `input`, the `decision` and, where it needs them, `directory`, the
# session's directory (CWD by default; "" for a context with no `location`), `process_cwd`, the
# working directory of `node`, and `local`, the list in `$OPENCODE_CONFIG_DIR/guard-paths.json`.
# `covers` names the functions of the base's path guards that a record exercises, and `differs`
# why the guard decides otherwise than they do. `@@OMPHOME@@` and `@@OCHOME@@` stand for the two
# fixture homes. A decision is `pass`, `ask` (a refusal whose reason holds ASK_USER) or `deny`.
#
# The oh-my-pi driver hands the extension's `tool_call` handler one event and prints its answer.
OMP_DRIVER = """
const [ext, event, cwd, mode] = process.argv.slice(1);
let handler = null;
const mod = await import(ext);
await mod.default({ on: (name, h) => { if (name === 'tool_call') handler = h; } });
let ev = JSON.parse(event);
// "throw": reading the event's input throws, so the handler's own error path runs.
if (mode === 'throw') ev = new Proxy(ev, { get: (t, k) => { if (k === 'input') throw new Error('probe'); return t[k]; } });
// "sub" and "main": the context names the agent as oh-my-pi does for a sub-agent and the session.
const agent = { sub: { kind: 'sub', id: 'Probe', name: 'reader', depth: 1, parentId: 'main' },
                main: { kind: 'main', id: 'main', name: 'main', depth: 0 } }[mode];
const answer = await handler(ev, agent ? { cwd, agent } : { cwd });
process.stdout.write(JSON.stringify(answer ?? null));
"""
OMP_HOME = FIXTURE.name + "/omp-home"
OC_HOME = FIXTURE.name + "/oc-home"
ASK_USER = "Ask the user in chat"
# A bash command, and the verdict of `harness.yml`'s `bash.patterns` on it, rendered with the dummy
# profile, by oh-my-pi's matching (`src/tools/bash.ts` at v18.6.1): the first rule that matches
# wins; `allow` matches only a whole command with no shell control character; `deny` and `prompt`
# match the whole command or one of its segments. This port splits segments by text, so it stands
# for oh-my-pi on the simple commands below and is no evidence for a compound one. No pattern
# prompts for `gh pr create`: one with `-R` or `--repo` on an organisation of the profile is
# allowed, and any other matches no pattern, so `yolo` runs it and the guard extension decides it
# (the `gh pr create` records of the corpus). A lease push, a cherry-pick and a forced worktree
# removal meet no rule, or the `allow` of a worktree path: the guard's git write check blocks the
# unsafe ones.
OMP_PATTERNS = [
    ("git push --force origin x", "deny"),
    ("git push --force-with-lease origin x", "none"),
    ("git push --force-with-lease=x origin HEAD:refs/heads/main", "deny"),
    ("git cherry-pick abc123", "none"),
    ("git worktree remove --force /r/.worktrees/x", "allow"),
    ("sed -i s/a/b/ f", "deny"),
    ("kill 4242", "prompt"),
    ("pkill -f node", "prompt"),
    ("cat ~/.local/share/opencode/auth.json", "allow"),
    ("git status", "allow"),
    ("ls -la", "allow"),
    ("gh pr create --repo example-org/X.jl --title T --body-file b.md", "allow"),
    ("gh pr create -R example-user/X.jl --title T", "allow"),
    ("gh pr create --title T --repo example-org/X.jl", "allow"),
    ("gh pr create --title T -R example-org/X.jl", "allow"),
    ("gh pr create --repo example-org/X.jl --title T 2>&1 | tail -3", "none"),
    ("gh pr create --repo other/X.jl --title T", "none"),
    ("gh pr create --title T --body-file b.md", "none"),
    ("gh pr create", "none"),
]


def omp_pattern(command, patterns):
    """The approval of the first rule of `patterns` that matches `command`, or "none"."""

    def norm(s):
        return re.sub(r"\s+", " ", s.strip())

    def matches(glob, text):
        return re.fullmatch(".*".join(re.escape(p) for p in norm(glob).split("*")), text) is not None

    whole = norm(command)
    segments = [norm(s) for s in re.split(r"&&|\|\||[;|&\n()]", command) if s.strip()]
    control = re.search(r"[;&|<>`$()\n]", command)
    for rule in patterns:
        if rule["approval"] == "allow":
            if not control and matches(rule["match"], whole):
                return "allow"
        elif matches(rule["match"], whole) or any(matches(rule["match"], s) for s in segments):
            return rule["approval"]
    return "none"


class PluginReply(NamedTuple):
    """The answer of a plugin and the guard to one event: `pass`, `ask`, `deny` or what went wrong;
    the reason of a refusal; and the seconds it took."""

    decision: str
    reason: str
    seconds: float


def json_value(text: str, where: str) -> Any:
    """The JSON value of `text`, read by the harness's `jsonio` with `top=object`. A refusal names
    `where` and raises ValueError, as `json` raises on a text that it cannot read."""
    if REPO + "/lib" not in sys.path:
        sys.path.insert(0, REPO + "/lib")
    harness = importlib.import_module("harness")
    jsonio = importlib.import_module("harness.jsonio")
    try:
        return jsonio.loads(text, where=where, top=object)
    except harness.HarnessError as e:
        raise ValueError(str(e)) from None


def rendered_list(frontend: str, home: str, python: str | None) -> str:
    """The path list that `harness install` writes beside the plugin of `frontend` for the home
    `home`, with `python` as its interpreter, or with no `python` for None."""
    sys.path.insert(0, REPO + "/lib")
    frontends = importlib.import_module("harness.frontends")
    profile = importlib.import_module("harness.profile")
    dummy = replace(profile.load(REPO + "/examples/profile.toml"), home=home)
    if frontend == "omp":
        text = str(frontends.adapter("omp").guard_paths(dummy))
    else:
        text = str(profile.render_file(REPO + "/settings/guard-paths.json", dummy))
    listed = cast("dict[str, object]", json_value(text, "the rendered path list"))
    return json.dumps(listed if python is None else {**listed, "python": python}, indent=2) + "\n"


def rendered_plugin(source: str) -> str:
    """The text of the plugin or extension at `source`, relative to the repository, as `harness
    install` installs it: OpenCode's plugins through the adapter's render_plugin, which fills the
    variables of env.ts."""
    if not source.startswith("adapters/opencode/"):
        return pathlib.Path(REPO, source).read_text(encoding="utf-8")
    sys.path.insert(0, REPO + "/lib")
    frontends = importlib.import_module("harness.frontends")
    return bytes(frontends.adapter("opencode").render_plugin(pathlib.Path(REPO, source))).decode()


def plugin_home(
    frontend: str, name: str, *, listed: str | None = "", timeout: int | None = None, rtk: str | None = None
) -> str:
    """A fixture home `name` for `frontend`, `omp` or `opencode`, as the comment above OMP_DRIVER
    says: the path list `listed`, the rendered one for "", none for None; the plugin's timeout
    replaced by `timeout` milliseconds; `rtk`, the text of a fixture `bin/rtk`."""
    home = pathlib.Path(FIXTURE.name, name)
    layout = "extensions" if frontend == "omp" else "plugins"
    sources = (
        {"guards": "adapters/omp/guards.ts"}
        if frontend == "omp"
        else {plugin: f"adapters/opencode/plugins/{plugin}.ts" for plugin in OC_PLUGINS}
    )
    for directory in (layout, ".omp", "Research/P/.git", "Research/.scratch/build", "bin"):
        (home / directory).mkdir(parents=True)
    closed_ssh(home)
    own_profile(str(home))
    shutil.copytree(GUARD, home / "hooks" / "guard", ignore=shutil.ignore_patterns("__pycache__"))
    for plugin, source in sources.items():
        text = rendered_plugin(source)
        line = "const TIMEOUT_MS = 10_000;"
        if timeout is not None and plugin == "guards":
            if line not in text:
                raise OSError(f"{source} holds no line {line!r}, which the timeout case replaces")
            text = text.replace(line, f"const TIMEOUT_MS = {timeout};")
        (home / layout / f"{plugin}.mjs").write_text(text, encoding="utf-8")
    if rtk is not None:
        (home / "bin" / "rtk").write_text(rtk, encoding="utf-8")
        (home / "bin" / "rtk").chmod(0o755)
    if listed is not None:
        text = listed or rendered_list(frontend, str(home), sys.executable)
        (home / layout / "guard-paths.json").write_text(text, encoding="utf-8")
    return str(home)


def plugin_records(frontend: str) -> list[dict[str, Any]]:
    """Each record of `frontend` in the corpus, its placeholders replaced by the fixture's values."""
    extra = {"OMPHOME": OMP_HOME, "OCHOME": OC_HOME, "OUT": FIXTURE.name}
    found = (json_object(line) for line in corpus_lines(extra))
    return [record for record in found if record is not None and record.get("frontend") == frontend]


def refusal(reason: str, seconds: float) -> PluginReply:
    """The reply of a refusal: `ask` when its reason holds ASK_USER, else `deny`."""
    return PluginReply("ask" if ASK_USER in reason else "deny", reason, seconds)


def omp_reply(
    home: str,
    call: tuple[str, object],
    *,
    cwd: str = CWD,
    mode: str = "",
    path: str | None = None,
    extra: dict[str, str] | None = None,
    drop: tuple[str, ...] = (),
) -> PluginReply:
    """The extension's answer in the home `home` to one event of the call (tool, input), in the
    working directory `cwd`, the driver in the mode `mode`; `path`, the `PATH` of `node`; `extra`,
    further variables of its environment, `PI_CODING_AGENT_DIR` among them, which this process's
    does not give; `drop`, the variables of this process that it lacks."""
    node = shutil.which("node") or "node"
    tool, data = call
    event = json.dumps({"type": "tool_call", "toolCallId": "probe", "toolName": tool, "input": data})
    kept = {k: v for k, v in CLEAN.items() if k not in drop and k != "PI_CODING_AGENT_DIR"}
    env = {**kept, "HOME": home, **(extra or {})}
    if path is not None:
        env["PATH"] = path
    start = time.monotonic()
    try:
        proc = subprocess.run(
            [
                node,
                "--input-type=module",
                "-e",
                OMP_DRIVER,
                home + "/extensions/guards.mjs",
                event,
                cwd,
                mode,
            ],
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return PluginReply("timeout", "", time.monotonic() - start)
    seconds = time.monotonic() - start
    if proc.stdout.strip() == "null":
        return PluginReply("pass", "", seconds)
    answer = json_object(proc.stdout)
    reason = answer.get("reason") if answer is not None else None
    if answer is None or answer.get("block") is not True or not isinstance(reason, str) or not reason:
        return PluginReply(f"exit {proc.returncode}, output {proc.stdout[-80:]!r}", "", seconds)
    return refusal(reason, seconds)


def guard_message(home: str, frontend: str, data: bytes) -> str:
    """The guard's stdout in the home `home` on the message bytes `data` from `frontend`."""
    proc = subprocess.run(
        [sys.executable, home + "/hooks/guard", "--from", frontend],
        input=data,
        capture_output=True,
        env={**CLEAN, "HOME": home},
        timeout=TIMEOUT,
        check=False,
    )
    return f"exit {proc.returncode}: " + proc.stdout.decode("utf-8", "replace").strip()


def fake_interpreters(frontend: str) -> dict[str, str]:
    """The interpreters of the transport cases of `frontend`, by label: one that is missing, and
    scripts that run the guard and exit 3, print `{` or a block with no reason, run the guard and
    are killed, or answer late."""
    fakes = pathlib.Path(FIXTURE.name, f"fakes-{frontend}")
    fakes.mkdir()
    python = shlex.quote(sys.executable)
    texts = {
        "the guard exits 3 after its answer": f'#!/bin/sh\n{python} "$@"\nexit 3\n',
        "the guard prints {": "#!/bin/sh\ncat > /dev/null\necho '{'\n",
        "the guard blocks with no reason": "#!/bin/sh\ncat > /dev/null\n"
        + 'echo \'{"block": true, "reason": ""}\'\n',
        "the guard is killed after its answer": f'#!/bin/sh\n{python} "$@"\nkill -9 $$\n',
        "the guard answers after the timeout": f'#!/bin/sh\nsleep 1\nexec {python} "$@"\n',
    }
    found = {"the interpreter is missing": str(fakes / "missing")}
    for number, (label, text) in enumerate(texts.items()):
        script = fakes / f"python-{number}"
        script.write_text(text, encoding="utf-8")
        script.chmod(0o755)
        found[label] = str(script)
    return found


def transport_homes(frontend: str) -> dict[str, tuple[str, str]]:
    """(home, text the reason holds) of each transport case of `frontend`, by label: each fake
    interpreter as the list's `python`, the timeout case on a copy whose timeout is 0.3 s, a list
    with no `python`, a list that is no JSON, and no list."""
    homes: dict[str, tuple[str, str]] = {}
    for number, (label, interpreter) in enumerate(fake_interpreters(frontend).items()):
        name = f"{frontend}-home-{number}"
        listed = rendered_list(frontend, str(pathlib.Path(FIXTURE.name, name)), interpreter)
        late = label == "the guard answers after the timeout"
        home = plugin_home(frontend, name, listed=listed, timeout=300 if late else None)
        homes[label] = (home, TRANSPORT_WANTS[label])
    for label, listed in (
        ("the path list has no python", None),
        ("the path list is no JSON", "{"),
        ("the path list is missing", ""),
    ):
        name = f"{frontend}-home-{len(homes)}"
        text = (
            rendered_list(frontend, str(pathlib.Path(FIXTURE.name, name)), None) if listed is None else listed
        )
        homes[label] = (plugin_home(frontend, name, listed=text or None), TRANSPORT_WANTS[label])
    return homes


def unusable_list_home(frontend: str, key: str, value: object) -> str:
    """A fixture home for `frontend` whose path list names this interpreter as its `python` but holds
    `value`, no list of strings, under `key`, which the guard itself refuses."""
    name = f"{frontend}-unusable-{key}"
    listed = json_value(
        rendered_list(frontend, str(pathlib.Path(FIXTURE.name, name)), sys.executable), "the path list"
    )
    return plugin_home(frontend, name, listed=json.dumps({**listed, key: value}))


# The text of the reason of each transport case.
TRANSPORT_WANTS = {
    "the interpreter is missing": "could not start",
    "the guard exits 3 after its answer": "exited with status 3",
    "the guard prints {": "printed no valid answer",
    "the guard blocks with no reason": "printed no valid answer",
    "the guard is killed after its answer": "SIGKILL",
    "the guard answers after the timeout": "did not answer within 0.3 s",
    "the path list has no python": "no string",
    "the path list is no JSON": "could not start",
    "the path list is missing": "could not start",
}


def omp_cases():
    """The cases of the oh-my-pi guard extension: (number of cases, number wrong)."""
    report = AgyReport()
    if shutil.which("node") is None:
        report(
            ok=False,
            line="exp node got none  [omp-guard]  `node` is not on PATH, so no case of guards.ts runs",
        )
        return report.total, report.wrong
    sys.path.insert(0, REPO + "/lib")
    try:
        omp = importlib.import_module("harness.frontends").adapter("omp")
        dummy = importlib.import_module("harness.profile").load(REPO + "/examples/profile.toml")
        config = omp.render_config(dummy, omp.load_models(REPO + "/examples/models.toml"))
        lines = config.splitlines(keepends=True)
        patterns = json_value("".join(line for line in lines if not line.startswith("#")), "the config")
        patterns = patterns["bash"]["patterns"]
        good = plugin_home("omp", "omp-home")
        opened = plugin_home("omp", "omp-open")
        launcher_home(opened, enabled=True)
        opened_unusable = unusable_list_home("omp", "ask", "x")
        launcher_home(opened_unusable)
        homes = transport_homes("omp")
        unusable = {
            key: unusable_list_home("omp", key, value) for key, value in (("deny", "x"), ("edit", [1]))
        }
    # The adapter, the profile and the rendering fail with HarnessError, an input of an unexpected
    # shape with the others; the case reports it as wrong, and the probe goes on to its summary.
    except (ImportError, OSError, ValueError, LookupError, TypeError, AttributeError, RuntimeError) as e:
        report(ok=False, line=f"exp fixture got {type(e).__name__}  [omp-guard]  {e}")
        return report.total, report.wrong
    # Each oh-my-pi record of the corpus; a `local` list goes to a directory of its own, which
    # `$PI_CODING_AGENT_DIR` names.
    for number, record in enumerate(plugin_records("omp")):
        cwd = str(record.get("cwd", CWD))
        extra = profile_env(record)
        if "local" in record:
            local = pathlib.Path(FIXTURE.name, "omp-local", str(number))
            local.mkdir(parents=True)
            (local / "guard-paths.json").write_text(json.dumps(record["local"]), encoding="utf-8")
            extra["PI_CODING_AGENT_DIR"] = str(local)
        got = omp_reply(
            good,
            (record["tool"], record["input"]),
            cwd=cwd,
            mode=str(record.get("agent", "")),
            extra=extra,
        )
        report(
            ok=got.decision == record["decision"],
            line=f"exp {record['decision']} got {got.decision}  [omp-guard]  {record['tool']} "
            f"{json.dumps(record['input'])[:160]} in {cwd} {record.get('agent', '')}"
            + (f" with the local list {record['local']}" if "local" in record else "")
            + (f" with the profile {record['profile']}" if "profile" in record else ""),
        )
    omp_local_cases(report, good)
    omp_protected_cases(report)
    # The ask that OpenCode's permission block holds for its own sources: an edit of the harness's
    # oh-my-pi sources asks.
    source = f"{dummy.harness}/adapters/omp/guards.ts"
    got = omp_reply(good, ("edit", {"path": source, "old_string": "a", "new_string": "b"}))
    report(ok=got.decision == "ask", line=f"exp ask got {got.decision}  [omp-guard]  edit {source}")
    gpu_script_cases(report, good)
    for command, expected in OMP_PATTERNS:
        got = omp_pattern(command, patterns)
        report(ok=got == expected, line=f"exp {expected} got {got}  [omp-patts]  {command}")
    status = {"command": "git status"}
    # The launcher check: in a home whose `.ssh` the guard can list, a call that the corpus passes is
    # refused on macOS, also with the entrypoint and the settings of Claude Code's Code tab, which
    # count for Claude Code alone.
    expected, reason = ("deny", LAUNCHER_OUTSIDE) if MAC else ("pass", "")
    for entrypoint in ("claude-desktop", "claude-desktop-3p"):
        got = omp_reply(opened, ("bash", status), extra={"CLAUDE_CODE_ENTRYPOINT": entrypoint})
        report(
            ok=got.decision == expected and reason in got.reason,
            line=f"exp {expected} got {got.decision}  [omp-guard]  a readable .ssh, the Code tab's "
            f"settings ({entrypoint}): bash {status}: {got.reason[:70]!r}",
        )
    # The check runs before the guard reads its path list: a list that holds no list of strings under
    # `ask` gives the launcher's reason.
    got = omp_reply(opened_unusable, ("bash", status), drop=LAUNCHER_ENV)
    reason = LAUNCHER_OUTSIDE if MAC else "no list of strings"
    report(
        ok=got.decision == "deny" and reason in got.reason,
        line=f"exp deny, {reason!r} got {got.decision}  [omp-guard]  a readable .ssh and a list whose ask is "
        f"no list of strings: bash {status}: {got.reason[:70]!r}",
    )
    for label, (home, want) in homes.items():
        calls = [
            ("bash", status),
            *([("read", {"path": "src/Foo.jl"})] if label == "the path list is missing" else []),
        ]
        for tool, data in calls:
            got = omp_reply(home, (tool, data))
            report(
                ok=got.decision == "deny" and want in got.reason,
                line=f"exp deny, {want!r} got {got.decision}  [omp-guard]  fail-closed, {label}: "
                f"{tool} {data}: {got.seconds:.2f} seconds",
            )
    # The guard reads its path list before the tool: a list that holds no list of strings under a key
    # refuses every call, a tool that the table does not name too.
    for key, home in unusable.items():
        for tool, data in (("bash", status), ("read", {"path": "src/Foo.jl"}), ("lsp", {"action": "hover"})):
            got = omp_reply(home, (tool, data))
            report(
                ok=got.decision == "deny" and "no list of strings" in got.reason,
                line=f"exp deny got {got.decision}  [omp-guard]  a list whose {key} is no list of strings: "
                f"{tool} {data}",
            )
    got = omp_reply(good, ("bash", status), mode="throw")
    report(
        ok=got.decision == "deny" and "failed" in got.reason,
        line=f"exp deny got {got}  [omp-guard]  the handler throws",
    )
    # The extension runs the interpreter that the list names, never `python3` from the PATH.
    got = omp_reply(good, ("bash", status), path="/nonexistent")
    report(
        ok=got.decision == "pass",
        line=f"exp pass got {got.decision}  [omp-guard]  python3 is not on the PATH: git status",
    )
    for data in (b"not json", b'{"event": 5}', b'{"event": {"toolName": "bash", "input": {}}, "cwd": "/"}'):
        got = guard_message(good, "omp", data)
        ok = got.startswith('exit 0: {"block": true') and "cannot read" in got
        report(
            ok=ok,
            line=f"exp a block got {got[:120]!r}  [omp-guard]  a message the table cannot read: {data!r}",
        )
    # A relative `input.cwd` in a message whose `cwd` is not absolute has no place, so it is refused.
    data = b'{"event": {"toolName": "bash", "input": {"command": "cat id", "cwd": "../.ssh"}}, "cwd": "rel"}'
    got = guard_message(good, "omp", data)
    report(
        ok=got.startswith('exit 0: {"block": true'),
        line=f"exp a block got {got[:120]!r}  [omp-guard]  a relative cwd with no working directory",
    )
    size_cases(
        report,
        good,
        "omp",
        lambda command: {"event": {"toolName": "bash", "input": {"command": command}}, "cwd": CWD},
    )
    return report.total, report.wrong


def omp_protected_cases(report: AgyReport) -> None:
    """The shipped extension and guard protect an install outside the default agent directory."""
    root = pathlib.Path(plugin_home("omp", "custom [omp] agent"))
    alias = pathlib.Path(FIXTURE.name, "omp-guard-alias")
    alias.symlink_to(root / "hooks" / "guard", target_is_directory=True)
    for tool, target, want in (
        ("write", "hooks/guard/__main__.py", "deny"),
        ("edit", "extensions/guards.mjs", "deny"),
        ("write", "extensions/guard-paths.json", "deny"),
        ("write", "guard-paths.json", "deny"),
        ("edit", "harness.yml", "deny"),
        ("write", str(alias / "__main__.py"), "deny"),
        ("write", "Research/note.txt", "pass"),
    ):
        got = omp_reply(
            str(root), (tool, {"path": target}), cwd=str(root), extra={"PI_CODING_AGENT_DIR": str(root)}
        )
        report(
            ok=got.decision == want and (want == "pass" or "enforcement path" in got.reason),
            line=f"exp {want} got {got.decision}  [omp-guard]  {tool} {target}: {got.reason}",
        )


def omp_local_cases(report: AgyReport, home: str) -> None:
    """The optional path list in oh-my-pi's agent directory, as OpenCode's in `$OPENCODE_CONFIG_DIR`,
    in the home `home`: one that is no JSON or holds an `allow` that is no list refuses every call,
    a tool that the table does not name too; a directory with no list adds no rule; and with no
    `$PI_CODING_AGENT_DIR` the guard reads the list in `~/.omp/agent`."""
    calls = (
        ("bash", {"command": "git status"}),
        ("read", {"path": "src/Foo.jl"}),
        ("lsp", {"action": "hover"}),
    )
    for label, text in (("is no JSON", '{"allow": ['), ("holds an allow that is no list", '{"allow": "x"}')):
        local = pathlib.Path(FIXTURE.name, "omp-local", label.replace(" ", "-"))
        local.mkdir(parents=True)
        (local / "guard-paths.json").write_text(text, encoding="utf-8")
        for call in calls:
            got = omp_reply(home, call, extra={"PI_CODING_AGENT_DIR": str(local)})
            report(
                ok=got.decision == "deny" and "so the call is blocked" in got.reason,
                line=f"exp deny got {got.decision}  [omp-guard]  a local list that {label}: {call[0]}",
            )
    empty = pathlib.Path(FIXTURE.name, "omp-local", "empty")
    empty.mkdir(parents=True)
    got = omp_reply(home, calls[0], extra={"PI_CODING_AGENT_DIR": str(empty)})
    report(
        ok=got.decision == "pass",
        line=f"exp pass got {got.decision}  [omp-guard]  an agent directory with no list: git status",
    )
    default = plugin_home("omp", "omp-agent-list")
    (pathlib.Path(default, ".omp", "agent")).mkdir(parents=True)
    pathlib.Path(default, ".omp", "agent", "guard-paths.json").write_text(
        '{"deny": ["/etc/**"]}', encoding="utf-8"
    )
    for command, expected in (("cat /etc/hosts", "deny"), ("git status", "pass")):
        got = omp_reply(default, ("bash", {"command": command}))
        report(
            ok=got.decision == expected,
            line=f"exp {expected} got {got.decision}  [omp-guard]  the list in ~/.omp/agent denies /etc/**: "
            f"{command}",
        )


def gpu_script_cases(report: AgyReport, home: str) -> None:
    """The GPU shell check on a `julia` run of a script file, under `AGENTBOX`, in the home `home`:
    below `home/gpu`, a `probe.jl` that holds `using Metal`, one that holds `println(1)`, one that
    holds `println(1)` after bytes that are not UTF-8, none, a FIFO and a directory of that name, a
    FIFO that holds `using Metal`, `probe.txt` that holds `using Metal`, and files whose `Metal`
    ends at the last byte of their first MiB or one byte after it. The Metal file is refused by its
    absolute path, by a path relative to the call's working directory and by a `~` path, and so is
    the file whose first MiB ends in `Metal`; every other case passes, the FIFOs without a block,
    since the check reads only a regular file whose name ends in `.jl`, and only its first MiB. In
    process, a read that fails adds nothing, and a call that is no shell call
    passes."""
    gpu = pathlib.Path(home, "gpu")
    for name in ("metal", "plain", "latin", "fifo", "fed", "dir", "missing", "near", "far"):
        (gpu / name).mkdir(parents=True)
    (gpu / "metal" / "probe.jl").write_text("using Metal\nMtlArray(Float32[1, 2, 3])\n", encoding="utf-8")
    (gpu / "metal" / "probe.txt").write_text("using Metal\n", encoding="utf-8")
    (gpu / "plain" / "probe.jl").write_text("println(1)\n", encoding="utf-8")
    (gpu / "latin" / "probe.jl").write_bytes(b"# \xff\xfe\nprintln(1)\n")
    # The guard reads the first MiB: `Metal` ends at its last byte in `near` and one byte after it in
    # `far`, so the first MiB of `far` ends in `Meta`.
    tail = b"\nusing Metal"
    (gpu / "near" / "probe.jl").write_bytes(b"#" * (1024 * 1024 - len(tail)) + tail)
    (gpu / "far" / "probe.jl").write_bytes(b"#" * (1024 * 1024 - len(tail) + 1) + tail)
    os.mkfifo(gpu / "fifo" / "probe.jl")
    os.mkfifo(gpu / "fed" / "probe.jl")
    (gpu / "dir" / "probe.jl").mkdir()
    # The read end first: a FIFO with no reader refuses a writer that does not block. The writer
    # closes before the call, so a reader of the FIFO gets the text and then its end.
    reader = os.open(gpu / "fed" / "probe.jl", os.O_RDONLY | os.O_NONBLOCK)
    try:
        writer = os.open(gpu / "fed" / "probe.jl", os.O_WRONLY | os.O_NONBLOCK)
        try:
            os.write(writer, b"using Metal\n")
        finally:
            os.close(writer)
        got = omp_reply(home, ("bash", {"command": f"julia {gpu}/fed/probe.jl"}), extra={"AGENTBOX": "1"})
    finally:
        os.close(reader)
    report(
        ok=got.decision == "pass",
        line=f"exp pass got {got.decision}  [omp-gpu]  a FIFO that holds using Metal: "
        f"{got.seconds:.2f} seconds",
    )
    run = "julia --startup-file=no --project=. "
    cases = [
        ("the Metal file", run + f"{gpu}/metal/probe.jl", CWD, "deny"),
        ("the Metal file, relative to the call's directory", "julia probe.jl", f"{gpu}/metal", "deny"),
        ("the Metal file, by ~", "julia ~/gpu/metal/probe.jl", CWD, "deny"),
        ("the println file", run + f"{gpu}/plain/probe.jl", CWD, "pass"),
        ("the println file, relative to the call's directory", "julia probe.jl", f"{gpu}/plain", "pass"),
        ("the println file after bytes that are not UTF-8", run + f"{gpu}/latin/probe.jl", CWD, "pass"),
        ("no file", run + f"{gpu}/missing/probe.jl", CWD, "pass"),
        ("a FIFO", run + f"{gpu}/fifo/probe.jl", CWD, "pass"),
        ("a directory", run + f"{gpu}/dir/probe.jl", CWD, "pass"),
        ("the Metal text in no .jl file", run + f"{gpu}/metal/probe.txt", CWD, "pass"),
        ("Metal at the end of the first MiB", run + f"{gpu}/near/probe.jl", CWD, "deny"),
        ("Metal that ends one byte after the first MiB", run + f"{gpu}/far/probe.jl", CWD, "pass"),
    ]
    for label, command, cwd, expected in cases:
        got = omp_reply(home, ("bash", {"command": command}), cwd=cwd, extra={"AGENTBOX": "1"})
        report(
            ok=got.decision == expected,
            line=f"exp {expected} got {got.decision}  [omp-gpu]  {label}: {command} in {cwd}: "
            f"{got.seconds:.2f} seconds",
        )
    sys.path.insert(0, HOOKS)
    try:
        shell: Any = importlib.import_module("guard.gpu_shell")
        paths: Any = importlib.import_module("guard.paths")
        contract: Any = importlib.import_module("guard.contract")
    finally:
        sys.path.remove(HOOKS)
    with mock.patch.object(paths.os, "read", side_effect=OSError(errno.EIO, "probe")):
        text = paths.regular_prefix.__wrapped__(str(gpu / "metal" / "probe.jl"))
    report(ok=text == "", line=f"exp '' got {text!r}  [omp-gpu]  a regular file whose read fails")
    # The table runs the check on a shell call alone; the check itself passes any other call.
    command = "julia -e 'using Metal'"
    with mock.patch.dict(os.environ, {"AGENTBOX": "1"}):
        got = shell.check(contract.Call("read", command, (command,), CWD, "main")).decision
    report(ok=got == "pass", line=f"exp pass got {got}  [omp-gpu]  a read call whose path is {command}")


def size_cases(report: AgyReport, home: str, frontend: str, message: Callable[[str], object]) -> None:
    """The guard of `frontend` in the home `home` reads a command of 1 MiB, and refuses one of a
    byte more as a message that it cannot read; `message` gives the message of a command."""
    limit = 1024 * 1024
    for size, block in ((limit, False), (limit + 1, True)):
        got = guard_message(home, frontend, json.dumps(message("x" * size)).encode())
        ok = got.startswith(f'exit 0: {{"block": {str(block).lower()}') and (
            not block or "cannot read" in got
        )
        report(
            ok=ok, line=f"exp block {block} got {got[:120]!r}  [{frontend}-size]  a command of {size} bytes"
        )


# OpenCode v2's plugins, `adapters/opencode/plugins/*.ts`, run under `node` with a stub of the
# plugin context: the driver imports a plugin, calls its `setup(ctx)`, keeps the callbacks that
# `ctx.tool.hook` and `ctx.shell.hook` register under one hook name, and calls them in order on one
# event, as OpenCode 2.0.25 does. The event of `execute.before` is the shape the binary builds,
# `{tool, sessionID, agent, messageID, id, input}`, with the shell tool named `shell`; that of the
# shell's `create.before` is `{command, cwd, timeout, shell, env}`; `ctx.location.directory` is the
# session's directory, and an empty directory leaves `location` out of the stub context. A hook that
# throws refuses the call, and the driver prints the reason, the event after the hooks, the plugin's
# exports and its id. An rtk case runs `node` with the fixture home's `bin/` as its whole `PATH`, so
# the plugin finds the fixture `rtk` there or none.
OC_DRIVER = """
const [plugin, kind, name, event, dir] = process.argv.slice(1);
const hooks = [];
const register = (k) => async (n, cb) => {
  if (k === kind && n === name) hooks.push(cb);
  return { dispose: async () => {} };
};
const mod = await import(plugin);
const out = { exports: Object.keys(mod).sort(), id: mod.default?.id };
const ctx = { tool: { hook: register('tool') }, shell: { hook: register('shell') } };
if (dir !== '') ctx.location = { directory: dir };
try {
  await mod.default.setup(ctx);
} catch (e) {
  out.setup = String(e?.message ?? e);
}
const ev = JSON.parse(event);
out.hooks = hooks.length;
try {
  for (const cb of hooks) await cb(ev);
  out.verdict = 'pass';
} catch (e) {
  out.verdict = 'refuse';
  out.reason = String(e?.message ?? e);
}
out.event = ev;
process.stdout.write(JSON.stringify(out));
"""
OC_PLUGINS = {
    "guards": "research-harness.guards",
    "rtk": "research-harness.rtk",
    "env": "research-harness.env",
}
OC_GUARD = "research-harness.guards"  # each refusal of a guard that cannot answer names the plugin


def oc_event(command: str | None, tool: str = "shell", **fields: object) -> dict[str, object]:
    """An `execute.before` event of OpenCode 2.0.25 for one call of `tool`, whose input holds
    `command`, unless it is None, and `fields`."""
    data = {"command": command, **fields} if command is not None else fields
    return {
        "tool": tool,
        "sessionID": "probe-session",
        "agent": "build",
        "messageID": "probe-message",
        "id": "probe-call",
        "input": data,
    }


def oc_cases():
    """The cases of the OpenCode plugins: (number of cases, number wrong)."""
    report = AgyReport()
    node = shutil.which("node")

    def drive(
        h: str,
        plugin: str,
        event: object,
        kind: str = "tool",
        name: str = "execute.before",
        cwd: str = CWD,
        process_cwd: str | None = None,
        path: str | None = None,
        config_dir: str | None = None,
        extra: dict[str, str] | None = None,
        drop: tuple[str, ...] = (),
    ) -> Any:
        """The driver's answer for one event, or the text of what went wrong. `cwd` is the
        session's directory, `ctx.location.directory`, or "" for a context with no `location`;
        `process_cwd`, the working directory of the `node` process, or None for this one's; `path`,
        the `PATH` of the `node` process, or None for this one's; `config_dir`, its
        `OPENCODE_CONFIG_DIR`, or None for none; `extra`, further variables of its environment;
        `drop`, the variables of this process that it lacks."""
        env = {k: v for k, v in CLEAN.items() if k != "OPENCODE_CONFIG_DIR" and k not in drop} | (extra or {})
        if path is not None:
            env["PATH"] = path
        if config_dir is not None:
            env["OPENCODE_CONFIG_DIR"] = config_dir
        # oc_cases returns before its first case when `node` is not on PATH.
        if node is None:
            raise RuntimeError("`node` is not on PATH")
        try:
            p = subprocess.run(
                [
                    node,
                    "--input-type=module",
                    "-e",
                    OC_DRIVER,
                    h + f"/plugins/{plugin}.mjs",
                    kind,
                    name,
                    json.dumps(event),
                    cwd,
                ],
                capture_output=True,
                text=True,
                timeout=TIMEOUT,
                env={**env, "HOME": h},
                cwd=process_cwd,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return "timeout"
        if p.returncode != 0:
            return f"exit {p.returncode}: {p.stderr.strip()[-160:]!r}"
        try:
            return json_value(p.stdout, "the output")
        except ValueError:
            return f"unreadable output {p.stdout[-80:]!r}"

    if node is None:
        report(
            ok=False,
            line="exp node got none  [oc-plugin]  `node` is not on PATH, so no case of the plugins runs",
        )
        return report.total, report.wrong
    # The fixture's rewrite is not the real RTK's `rtk git status`, so an `rtk` found elsewhere than
    # on the fixture's PATH, such as a fixed path in the plugin, cannot give it.
    rewrite = (
        '#!/bin/sh\nif [ "$1 $2 $3" = "hook check git status" ]; then echo "fixture-rtk git status"; exit 0; fi\n'
        'echo "No rewrite for: $3"; exit 1\n'
    )
    try:
        good = plugin_home("opencode", "oc-home", rtk=rewrite)
        opened = plugin_home("opencode", "oc-open")
        launcher_home(opened, enabled=True)
        fail = {
            "rtk exits 1": plugin_home(
                "opencode", "oc-rtk-1", rtk='#!/bin/sh\necho "rtk git status"\nexit 1\n'
            ),
            "no rtk": plugin_home("opencode", "oc-rtk-none"),
        }
        homes = transport_homes("opencode")
        unusable = unusable_list_home("opencode", "deny", ["/etc/**", 1])
    # The profile and the rendering fail with HarnessError, an input of an unexpected shape with the
    # others; the case reports it as wrong, and the probe goes on to its summary.
    except (ImportError, OSError, ValueError, LookupError, TypeError, AttributeError, RuntimeError) as e:
        report(ok=False, line=f"exp fixture got {type(e).__name__}  [oc-plugin]  {e}")
        return report.total, report.wrong

    def reply(
        home: str,
        event: object,
        place: tuple[str, str | None] = (CWD, None),
        *,
        config_dir: str | None = None,
        path: str | None = None,
        extra: dict[str, str] | None = None,
        drop: tuple[str, ...] = (),
    ) -> PluginReply:
        """The guard plugin's answer in the home `home` to one event, with the session's directory and
        the directory of `node` of `place`, and the options of `drive`."""
        start = time.monotonic()
        directory, process_cwd = place
        answer = drive(
            home,
            "guards",
            event,
            cwd=directory,
            process_cwd=process_cwd,
            config_dir=config_dir,
            path=path,
            extra=extra,
            drop=drop,
        )
        seconds = time.monotonic() - start
        if isinstance(answer, str) or "setup" in answer:
            return PluginReply(f"no answer: {str(answer)[:120]}", "", seconds)
        return (
            PluginReply("pass", "", seconds)
            if answer["verdict"] == "pass"
            else refusal(answer["reason"], seconds)
        )

    # The v2 form: a default export {id, setup} and no other, and no module imported.
    for plugin, id in OC_PLUGINS.items():
        answer = drive(good, plugin, oc_event("true"))
        got = answer if isinstance(answer, str) else (answer["exports"], answer["id"], answer.get("setup"))
        report(
            ok=got == (["default"], id, None),
            line=f"exp {(['default'], id, None)} got {got}  [oc-plugin]  {plugin}.ts",
        )
        with open(REPO + f"/adapters/opencode/plugins/{plugin}.ts") as f:
            imports = [
                l.strip() for l in f if re.match(r"\s*import\b", l) or re.search(r"\b(?:import|require)\(", l)
            ]
        report(ok=imports == [], line=f"exp no import got {imports}  [oc-plugin]  {plugin}.ts")

    # Each OpenCode record of the corpus; a `local` list goes to a directory of its own, which
    # `$OPENCODE_CONFIG_DIR` names.
    for number, record in enumerate(plugin_records("opencode")):
        config_dir = None
        if "local" in record:
            config = pathlib.Path(FIXTURE.name, "oc-local", str(number))
            config.mkdir(parents=True)
            (config / "guard-paths.json").write_text(json.dumps(record["local"]), encoding="utf-8")
            config_dir = str(config)
        directory = str(record.get("directory", CWD))
        event = {**oc_event(None, tool=record["tool"]), "input": record["input"]}
        got = reply(
            good,
            event,
            (directory, record.get("process_cwd")),
            config_dir=config_dir,
            extra=profile_env(record),
        )
        report(
            ok=got.decision == record["decision"],
            line=f"exp {record['decision']} got {got.decision}  [oc-guards]  {record['tool']} "
            f"{json.dumps(record['input'])[:160]} in {directory or record.get('process_cwd')}"
            + (f" with the local list {record['local']}" if "local" in record else "")
            + (f" with the profile {record['profile']}" if "profile" in record else ""),
        )

    # Under `agentbox`, the GPU shell check names OpenCode's Kaimon tools, not oh-my-pi's commands.
    got = reply(good, oc_event("julia -e 'using Metal'"), extra={"AGENTBOX": "1"})
    report(
        ok=got.decision == "deny" and "`kaimon_ex`" in got.reason and "mcp__kaimon_" not in got.reason,
        line=f"exp deny naming kaimon_ex got {got.decision}  [oc-guards]  the GPU shell check's route: "
        f"{got.reason[-200:]!r}",
    )

    # The launcher check: in a home whose `.ssh` the guard can list, a call that the corpus passes is
    # refused on macOS, also with the entrypoint and the settings of Claude Code's Code tab, which
    # count for Claude Code alone.
    status = oc_event("git status")
    expected, reason = ("deny", LAUNCHER_OUTSIDE) if MAC else ("pass", "")
    got = reply(opened, status, extra={"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"})
    report(
        ok=got.decision == expected and reason in got.reason,
        line=f"exp {expected} got {got.decision}  [oc-guards]  a readable .ssh, the Code tab's settings: "
        f"shell git status: {got.reason[:70]!r}",
    )
    got_3p = reply(opened, status, extra={"CLAUDE_CODE_ENTRYPOINT": "claude-desktop-3p"})
    report(
        ok=got_3p.decision == expected and reason in got_3p.reason,
        line=f"exp {expected} got {got_3p.decision}  [oc-guards]  a readable .ssh, the Code tab's settings "
        f"(claude-desktop-3p): shell git status: {got_3p.reason[:70]!r}",
    )
    # The check runs before the guard reads its path lists: a local list that is no JSON gives the
    # launcher's reason.
    broken = pathlib.Path(FIXTURE.name, "oc-local", "launcher")
    broken.mkdir(parents=True)
    (broken / "guard-paths.json").write_text("{", encoding="utf-8")
    got = reply(opened, status, config_dir=str(broken), drop=LAUNCHER_ENV)
    reason = LAUNCHER_OUTSIDE if MAC else "so the call is blocked"
    report(
        ok=got.decision == "deny" and reason in got.reason,
        line=f"exp deny, {reason!r} got {got.decision}  [oc-guards]  a readable .ssh and a local list that "
        f"is no JSON: shell git status: {got.reason[:70]!r}",
    )

    # It fails closed: each refuses `git status`, and a missing list a read too, with a reason that
    # names the plugin and the cause.
    for label, (home, want) in homes.items():
        events = [
            status,
            *(
                [oc_event(None, tool="read", filePath="src/Foo.jl")]
                if label == "the path list is missing"
                else []
            ),
        ]
        for event in events:
            got = reply(home, event)
            report(
                ok=got.decision == "deny" and want in got.reason and OC_GUARD in got.reason,
                line=f"exp deny, {want!r} got {got.decision}  [oc-guards]  fail-closed, {label}: "
                f"{event['tool']}: {got.seconds:.2f} seconds",
            )
    # With no path list, `setup` still resolves and registers its hook.
    answer = drive(homes["the path list is missing"][0], "guards", status)
    got = answer if isinstance(answer, str) else (answer.get("setup"), answer["hooks"])
    report(ok=got == (None, 1), line=f"exp {(None, 1)} got {got}  [oc-guards]  setup with no path list")
    # The plugin runs the interpreter that the list names, never `python3` from the PATH.
    got = reply(good, status, path="/nonexistent")
    report(
        ok=got.decision == "pass",
        line=f"exp pass got {got.decision}  [oc-guards]  python3 is not on the PATH: git status",
    )
    for data in (
        b"not json",
        b'{"event": []}',
        b'{"event": {"tool": "shell", "input": {}}, "directory": "/"}',
    ):
        got = guard_message(good, "opencode", data)
        ok = got.startswith('exit 0: {"block": true') and "cannot read" in got
        report(
            ok=ok,
            line=f"exp a block got {got[:120]!r}  [oc-guards]  a message the table cannot read: {data!r}",
        )
    size_cases(
        report,
        good,
        "opencode",
        lambda command: {"event": {"tool": "shell", "input": {"command": command}}, "directory": CWD},
    )

    # The guard reads its path lists before the tool: a list that holds no list of strings under
    # `deny`, and a local list in `$OPENCODE_CONFIG_DIR` that is no JSON or holds no list of strings
    # under `allow`, refuse every call, a tool that the table does not check too.
    unread = [
        status,
        oc_event(None, tool="read", filePath="src/Foo.jl"),
        oc_event(None, tool="kaimon_ex", e="1", ses="x"),
    ]
    for event in unread:
        got = reply(unusable, event)
        report(
            ok=got.decision == "deny" and "no list of strings" in got.reason,
            line=f"exp deny got {got.decision}  [oc-guards]  a list whose deny is no list of strings: "
            f"{event['tool']}",
        )
    for label, text in (("is no JSON", '{"allow": ['), ("holds an allow that is no list", '{"allow": "x"}')):
        local = pathlib.Path(FIXTURE.name, "oc-local", label.replace(" ", "-"))
        local.mkdir(parents=True)
        (local / "guard-paths.json").write_text(text, encoding="utf-8")
        for event in unread:
            got = reply(good, event, config_dir=str(local))
            report(
                ok=got.decision == "deny" and "so the call is blocked" in got.reason,
                line=f"exp deny got {got.decision}  [oc-guards]  a local list that {label}: {event['tool']}",
            )
    # A `$OPENCODE_CONFIG_DIR` that holds no list adds no rule.
    empty = pathlib.Path(FIXTURE.name, "oc-local", "empty")
    empty.mkdir(parents=True)
    got = reply(good, status, config_dir=str(empty))
    report(
        ok=got.decision == "pass",
        line=f"exp pass got {got.decision}  [oc-guards]  a config directory with no list: git status",
    )

    # The rewrite: (home, command after the hook, verdict). The plugin finds `rtk` on the PATH of
    # `node` alone, which is the home's `bin/`: the fixture there, or no `rtk` at all.
    for label, h, expected in [
        ("rtk rewrites", good, ("fixture-rtk git status", "pass")),
        ("rtk exits 1", fail["rtk exits 1"], ("git status", "pass")),
        ("no rtk on the PATH", fail["no rtk"], ("git status", "pass")),
    ]:
        answer = drive(h, "rtk", oc_event("git status"), path=h + "/bin")
        got = answer if isinstance(answer, str) else (answer["event"]["input"]["command"], answer["verdict"])
        report(ok=got == expected, line=f"exp {expected!r} got {got!r}  [oc-rtk   ]  {label}: git status")
    # Only the `shell` tool's command is rewritten.
    answer = drive(good, "rtk", oc_event("git status", tool="bash"), path=good + "/bin")
    got = answer if isinstance(answer, str) else answer["event"]["input"]["command"]
    report(
        ok=got == "git status",
        line=f"exp 'git status' got {got!r}  [oc-rtk   ]  rtk rewrites, a bash event: git status",
    )

    # The environment of a shell command: the `env` of the settings template, less the variables of
    # Claude Code itself, which the install writes into the plugin.
    event = {"command": "true", "cwd": CWD, "timeout": 0, "shell": "/bin/zsh", "env": {"A": "1"}}
    answer = drive(good, "env", event, kind="shell", name="create.before")
    got = answer if isinstance(answer, str) else answer["event"]["env"]
    template_text = pathlib.Path(REPO, "settings", "settings.proposal.json").read_text(encoding="utf-8")
    template = cast("dict[str, dict[str, str]]", json_value(template_text, "the settings template"))["env"]
    expected = {"A": "1", **{k: v for k, v in template.items() if not k.startswith("CLAUDE_CODE_")}}
    report(
        ok=got == expected
        and {"JULIA_PKG_USE_CLI_GIT", "JULIA_NUM_THREADS", "OPENBLAS_NUM_THREADS"} <= set(got),
        line=f"exp {expected} got {got}  [oc-env   ]  create.before",
    )
    return report.total, report.wrong


# Antigravity's guard: the guard package run with `--from antigravity`, as `hooks.json` runs it, from
# a fixture home's `.gemini/config/`, which is no git work tree, as the real one is not. The package
# is a copy of hooks/guard/ at `.gemini/config/hooks/guard/`, never a link, beside `guard-paths.json`
# rendered with the dummy profile and that home. A call gets the payload that Antigravity sends,
# `toolCall` and `workspacePaths`; its working directory is CWD, the probe's work tree, unless the
# case names another. The group runs each Antigravity record of `tests/guard/corpus.jsonl` and the
# edges that a record cannot hold: a broken path list, a payload that cannot be read, no workspace,
# commands of many words and of 1 MiB, the work of a payload, the rendered handler, and a check
# that raises.
AGY_HOME = FIXTURE.name + "/agy-home"
AGY_ELSEWHERE = FIXTURE.name + "/agy-elsewhere"
AGY_MAX_GIT = 2  # the git spawns that a payload of the counted rows may make
# The verdict of the rendered `permissions` rules, deny before ask before allow, on a command.
AGY_PERMS = (("git push --force origin x", "deny"), ("sed -i s/a/b/ f", "deny"), ("git status", "allow"))
# Commands that a rule of the template's excludedCommands allows in the app's policy, which the guard,
# run before that policy, still refuses or asks for: (command, decision, the allow rule).
AGY_GRANTS = (
    ("git push --force origin x", "deny", "command(git)"),
    ("git add -A", "deny", "command(git)"),
    ("gh pr merge 1", "force_ask", "command(gh)"),
)
# The line of the core's rule that the case of an installed rule that lifts julia replaces.
AGY_EXCLUDED = 'EXCLUDED = frozenset({"git", "gh", "glab", "ps"})\n'
# Runs the guard package `sys.argv[2]` with `--from antigravity` after its rm check is replaced by one
# that raises, the package's parent directory `sys.argv[1]` first on `sys.path`.
AGY_RAISES = """
import runpy, sys
sys.path.insert(0, sys.argv[1])
import guard.rm_scope
def raising(call):
    raise RuntimeError("probe: a check raises")
guard.rm_scope.check = raising
sys.argv = [sys.argv[2], "--from", "antigravity"]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


class AgyReply(NamedTuple):
    """The answer of the guard to one Antigravity payload: its decision, or what went wrong; its
    reason, or None when it has none; and its `overwrite`, or "none"."""

    decision: str
    reason: str | None
    overwrite: object


class AgyReport:
    """The count of the Antigravity cases and of those that are wrong; a call reports one case."""

    def __init__(self) -> None:
        self.total = 0
        self.wrong = 0

    def __call__(self, *, ok: bool, line: str) -> None:
        self.total, self.wrong = self.total + 1, self.wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'} {line}")


def json_object(text: str) -> dict[str, object] | None:
    """The JSON object of `text`, or None when it holds no JSON object."""
    try:
        value: object = json_value(text, "the text")
    except ValueError:
        return None
    return cast("dict[str, object]", value) if isinstance(value, dict) else None


def agy_payload(tool: object, args: object, workspace: str | None = CWD) -> str:
    """The payload that Antigravity sends for a call of `tool` with `args`, with `workspace` as the
    one workspace path, or with none for None."""
    return json.dumps(
        {
            "conversationId": "probe",
            "modelName": "probe",
            "stepIdx": 1,
            "toolCall": {"name": tool, "args": args},
            "workspacePaths": [] if workspace is None else [workspace],
        }
    )


def agy_reply(home: str, payload: str, *, extra: dict[str, str] | None = None) -> AgyReply:
    """The guard's answer to `payload`, run as `hooks.json` runs it from the fixture home `home`
    within TIMEOUT seconds; `extra`, further variables of its environment."""
    config = pathlib.Path(home, ".gemini", "config")
    try:
        proc = subprocess.run(
            [sys.executable, str(config / "hooks" / "guard"), "--from", "antigravity"],
            input=payload,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            cwd=config,
            env={**CLEAN, "HOME": "/" + home, **(extra or {})},
            check=False,
        )
    except subprocess.TimeoutExpired:
        return AgyReply("timeout", None, "none")
    answer = json_object(proc.stdout)
    if proc.returncode != 0 or answer is None or not isinstance(answer.get("decision"), str):
        return AgyReply(f"exit {proc.returncode}, output {proc.stdout[-80:]!r}", None, "none")
    reason = answer.get("reason")
    return AgyReply(
        str(answer["decision"]), None if reason is None else str(reason), answer.get("overwrite", "none")
    )


def bypass_of(overwrite: object) -> object:
    """The `BypassSandbox` of an `overwrite` that holds it alone, as a bool; None for no `overwrite`;
    the `overwrite` written out for any other."""
    if overwrite == "none":
        return None
    found = cast("dict[str, object]", overwrite) if isinstance(overwrite, dict) else {}
    value = found.get("BypassSandbox")
    return value if set(found) == {"BypassSandbox"} and isinstance(value, bool) else f"{overwrite!r}"


def corpus_lines(extra: dict[str, str]) -> list[str]:
    """Each line of the corpus, each placeholder `@@NAME@@` replaced by the fixture's value of NAME,
    or by that of `extra`, as JSON string text."""
    table = {
        "FIXTURE": FIXTURE.name,
        "HOME": HOME,
        "R": R,
        "WT": WT,
        "PKG": PKG,
        "TOOL": TOOL,
        "CWD": CWD,
        "SCRATCH": SCRATCH,
        "LINK": LINK,
        "PUSHED": PUSHED,
        "MIRRORED": MIRRORED,
        "FOLLOW_TAGS": FOLLOW_TAGS,
        "BODIES": BODIES,
        "GLOBFULL": GLOB_FULL,
        "GLOBCLEAN": GLOB_CLEAN,
        "GLOBKEYS": GLOB_KEYS,
        "GLOBLINK": GLOB_LINK,
        # One glob word of 8 KiB, `$[` again and again, with the `cat ` before it.
        "DOLLARS8K": "$[" * 4094,
        # Glob words of many short names, past the bounds of the textual test: one word of 32 KiB
        # of `*/a/a/…` and one of `[/[/…`, and six words whose glob parts of 14 KiB each pass the
        # bound of a call.
        "STARS32K": "*/" + "a/" * 16384,
        "BRACKETS32K": "[/" * 16384,
        "GLOBS84K": " ".join(f"w{index}/*" + "/a" * 7000 for index in range(6)),
        # 100000 assignments of distinct names, 0.99 MB, past the names whose values the path list
        # follows.
        "ASSIGNS100K": "; ".join(f"a{index}=1" for index in range(100000)),
        **TOKENS,
        **extra,
    }
    found: list[str] = []
    for line in pathlib.Path(REPO, "tests", "guard", "corpus.jsonl").read_text(encoding="utf-8").splitlines():
        placed = line
        for name, value in table.items():
            placed = placed.replace(f"@@{name}@@", json.dumps(value)[1:-1])
        found.append(placed)
    return found


def agy_records(home: str) -> list[dict[str, object]]:
    """Each Antigravity record of the corpus, its placeholders replaced by the fixture's values and
    `@@AGYHOME@@` by `home`."""
    records: list[dict[str, object]] = []
    for placed in corpus_lines({"AGYHOME": home}):
        record = json_object(placed)
        if record is not None and record.get("frontend") == "antigravity":
            records.append(record)
    return records


class AgyFixture:
    """The adapter of Antigravity, the dummy profile and the rendered permission rules, and the fixture
    homes of the Antigravity cases."""

    def __init__(self) -> None:
        frontends = importlib.import_module("harness.frontends")
        profile = importlib.import_module("harness.profile")
        self.adapter: Any = frontends.adapter("antigravity")
        self.dummy: Any = profile.load(REPO + "/examples/profile.toml")
        self.settings: Any = frontends.adapter("claude").settings_template(
            self.dummy, FIXTURE.name + "/no-network.toml"
        )
        self.rules: dict[str, list[str]] = self.adapter.render_permissions(
            self.settings, self.dummy, pathlib.Path(self.dummy.home) / ".gemini"
        )[0]

    def rendered(self, home: str) -> str:
        """The path list that the adapter renders for the home `home`."""
        return str(self.adapter.guard_paths(replace(self.dummy, home=home), pathlib.Path(home) / ".gemini"))

    def home(self, name: str, paths: str | None = "", excluded: str | None = None) -> str:
        """A fixture home `name` with a copy of the guard package and the path list `paths`: the
        rendered one for "", none for None. `excluded` replaces the line AGY_EXCLUDED of the copy's
        `sandbox_semantics.py`. The home holds `Research/.scratch/build/`, in which the path list
        lists `rm -rf build/*`."""
        home = FIXTURE.name + "/" + name
        config = pathlib.Path(home, ".gemini", "config")
        config.mkdir(parents=True)
        pathlib.Path(home, "Research", ".scratch", "build").mkdir(parents=True)
        own_profile(home)
        shutil.copytree(GUARD, config / "hooks" / "guard", ignore=shutil.ignore_patterns("__pycache__"))
        if excluded is not None:
            rule = config / "hooks" / "guard" / "sandbox_semantics.py"
            text = rule.read_text(encoding="utf-8")
            if AGY_EXCLUDED not in text:
                raise OSError(f"{rule} holds no line {AGY_EXCLUDED!r}, which the case replaces")
            rule.write_text(text.replace(AGY_EXCLUDED, excluded), encoding="utf-8")
        if paths is not None:
            (config / "guard-paths.json").write_text(paths or self.rendered(home), encoding="utf-8")
        return home

    def permission(self, command: str) -> str:
        """The verdict of the rendered permission rules on `command`, deny before ask before allow."""
        for kind in ("deny", "ask", "allow"):
            if any(self.adapter.rule_matches(rule, command) for rule in self.rules[kind]):
                return kind
        return "none"


def agy_record_cases(report: AgyReport, home: str) -> None:
    """Each Antigravity record of the corpus, run in the home `home`: its decision and its
    `BypassSandbox`, a reason with each `deny` and `force_ask`, and none with `ask` or `allow`."""
    for record in agy_records(home):
        workspace = record.get("workspace", CWD)
        got = agy_reply(
            home,
            agy_payload(record["tool"], record["args"], str(workspace)),
            extra=profile_env(cast("dict[str, Any]", record)),
        )
        bypass = bypass_of(got.overwrite)
        reasoned = (
            (got.reason is None)
            if got.decision in ("ask", "allow")
            else bool(got.reason and got.reason.strip())
        )
        want = (record["decision"], record["bypass"])
        report(
            ok=(got.decision, bypass) == want and reasoned,
            line=f"exp {want} got {(got.decision, bypass)}, reason {got.reason is not None}  [agy-guard]  "
            f"{record['tool']} {json.dumps(record['args'])[:160]}"
            + (f" in {workspace}" if "workspace" in record else "")
            + (f" with the profile {record['profile']}" if "profile" in record else ""),
        )


def agy_policy_cases(report: AgyReport, fixture: AgyFixture, home: str) -> None:
    """The rendered permission rules beside the guard: their verdict on AGY_PERMS, and the guard's
    refusal or ask on the commands that a rule of AGY_GRANTS allows."""
    for command, expected in AGY_PERMS:
        got = fixture.permission(command)
        report(ok=got == expected, line=f"exp {expected} got {got}  [agy-perms]  {command}")
    for command, expected, grant in AGY_GRANTS:
        got = agy_reply(home, agy_payload("run_command", {"CommandLine": command}))
        granted = grant in fixture.rules["allow"] and bool(fixture.adapter.rule_matches(grant, command))
        report(
            ok=got.decision == expected and granted,
            line=f"exp {expected} got {got.decision}  [agy-grant]  {command}, which the allow rule {grant} "
            f"matches: {granted}",
        )


def agy_git_lift_parity_cases(report: AgyReport, fixture: AgyFixture) -> None:
    """Every `git` subcommand in Claude Code's allow and ask rules is in `sandbox_lift.GIT_FLAGS`."""
    sys.path.insert(0, HOOKS)
    try:
        lift: Any = importlib.import_module("guard.sandbox_lift")
    finally:
        sys.path.remove(HOOKS)
    permissions = fixture.settings.get("permissions", {})
    missing: set[str] = set()
    for key in ("allow", "ask"):
        for entry in permissions.get(key, []):
            found = re.fullmatch(r"Bash\(git(?:\s+-C\s+\*)?\s+([a-z][a-z0-9-]*)(?:\s.*)?\)", entry)
            if found is not None and found.group(1) not in lift.GIT_FLAGS:
                missing.add(found.group(1))
    report(
        ok=not missing,
        line=f"exp [] got {sorted(missing)}  [agy-lift ]  every Claude git subcommand is in GIT_FLAGS",
    )


def agy_worktree_grant_cases(report: AgyReport, fixture: AgyFixture, home: str) -> None:
    """The worktree hook rule of the allow rules rendered for the home `home` matches each worktree
    hook line of the corpus exactly when its record says that the guard lifts it: a lifted line
    runs with no prompt, and the rule grants no other line that names the hook."""
    with mock.patch.dict(os.environ):
        os.environ.pop("RESEARCH_HARNESS_PYTHON", None)
        rules = fixture.adapter.render_permissions(
            fixture.settings, replace(fixture.dummy, home=home), pathlib.Path(home) / ".gemini"
        )[0]
        rule = fixture.adapter.worktree_rule(home)
    report(ok=rule in rules["allow"], line=f"exp True got {rule in rules['allow']}  [agy-grant]  {rule}")
    for record in agy_records(home):
        command = cast("dict[str, Any]", record["args"]).get("CommandLine")
        if not isinstance(command, str) or "/.claude/hooks/worktree.py" not in command:
            continue
        granted = bool(fixture.adapter.rule_matches(rule, command))
        lifted = record["decision"] == "ask" and record["bypass"] is True
        report(
            ok=granted == lifted,
            line=f"exp {lifted} got {granted}  [agy-grant]  the worktree hook rule matches {command[:160]}",
        )


def agy_home_cases(report: AgyReport, fixture: AgyFixture) -> None:
    """The cases of a home whose path list or package differs from the rendered one."""
    rendered = json_object(fixture.rendered(AGY_HOME)) or {}

    def changed(**lists: object) -> str:
        """The rendered list with each key of `lists` replaced, or dropped for None."""
        found = {**rendered, **lists}
        return json.dumps({key: value for key, value in found.items() if value is not None})

    status = ("run_command", {"CommandLine": "git status"})
    for name, paths, (tool, args), expected, reason in (
        ("missing", None, status, "deny", "cannot be used"),
        ("missing-message", None, ("send_message", {"Message": "x"}), "deny", "cannot be used"),
        ("not-json", "{", status, "deny", "cannot be used"),
        ("deny-text", '{"deny": "x"}', status, "deny", "no list of strings"),
        ("deny-number", changed(deny=["x", 5]), status, "deny", "no list of strings"),
        ("bash-deny-text", changed(bash_deny="x"), status, "deny", "no list of strings"),
        ("bash-ask-missing", changed(bash_ask=None), status, "deny", "cannot be used"),
        (
            "edit-missing",
            changed(edit=None),
            ("write_file", {"Path": "notes.md", "Content": "x"}),
            "deny",
            "used",
        ),
        ("edit-missing-read", changed(edit=None), ("read_file", {"Path": "src/Foo.jl"}), "ask", ""),
        (
            "ask-text",
            changed(ask="x"),
            ("write_to_file", {"TargetFile": "notes.md"}),
            "deny",
            "no list of strings",
        ),
    ):
        got = agy_reply(fixture.home("agy-list-" + name, paths), agy_payload(tool, args))
        ok = got.decision == expected and reason in (got.reason or "")
        report(
            ok=ok, line=f"exp {expected} got {got.decision}  [agy-guard]  the path list {name}: {tool} {args}"
        )
    # Without the template's Bash rules, the shell checks alone decide a `sed -i`, which writes a file
    # of a work tree only when the call's working directory, its `Cwd` or else its workspace, is one.
    bare = fixture.home("agy-home-no-bash", changed(bash_deny=[], bash_ask=[]))
    for args, workspace, expected in (
        ({"CommandLine": "sed -i s/a/b/ f"}, AGY_ELSEWHERE, "ask"),
        ({"CommandLine": "sed -i s/a/b/ f", "Cwd": CWD}, AGY_ELSEWHERE, "deny"),
        ({"CommandLine": "sed -i s/a/b/ f", "Cwd": AGY_ELSEWHERE}, CWD, "ask"),
        ({"CommandLine": "sed -i s/a/b/ f", "Cwd": "."}, CWD, "deny"),
    ):
        got = agy_reply(bare, agy_payload("run_command", args, workspace))
        report(
            ok=got.decision == expected,
            line=f"exp {expected} got {got.decision}  [agy-guard]  {args} with workspacePaths [{workspace}]",
        )
    # `~<user>` is the home of that user, as the shell expands it.
    user = getpass.getuser()
    own = fixture.home("agy-home-own", fixture.rendered(pwd.getpwnam(user).pw_dir))
    got = agy_reply(own, agy_payload("run_command", {"CommandLine": f"cat ~{user}/.netrc"}))
    report(ok=got.decision == "deny", line=f"exp deny got {got.decision}  [agy-guard]  cat ~{user}/.netrc")
    # A `~/.zshenv` that sets zsh's `GLOB_DOTS`, or that the guard cannot read, lets `cat *v` read a
    # `.env`, so the path list refuses it beside one; with no `~/.zshenv`, the record of `cat *v`
    # passes it.
    for name, text in (("dots", "setopt globdots\n"), ("closed", "")):
        dotted = fixture.home("agy-home-zshenv-" + name)
        zshenv = pathlib.Path(dotted, ".zshenv")
        zshenv.write_text(text, encoding="utf-8")
        if not text:
            zshenv.chmod(0)
        got = agy_reply(dotted, agy_payload("run_command", {"CommandLine": "cat *v"}, GLOB_FULL))
        report(
            ok=got.decision == "deny",
            line=f"exp deny got {got.decision}  [agy-guard]  cat *v in {GLOB_FULL}, a ~/.zshenv {name}",
        )
    # The lift reads the package's own rule: a copy of it that also lifts julia lifts `julia --version`.
    julia = fixture.home("agy-home-julia", excluded=AGY_EXCLUDED.replace('"ps"', '"ps", "julia"'))
    got = agy_reply(julia, agy_payload("run_command", {"CommandLine": "julia --version"}))
    report(
        ok=bypass_of(got.overwrite) is True,
        line=f"exp True got {bypass_of(got.overwrite)}  [agy-bypass]  julia --version, with a rule that "
        f"lifts julia",
    )


def agy_payload_cases(report: AgyReport, home: str) -> None:
    """A payload that the table cannot read is refused with a reason; a call with no workspace path
    has no working directory, so a relative path of it is refused and a call with none is decided
    by its checks; a check's refusal carries the check's own reason."""
    for label, payload in (
        ("the payload is not JSON", "not json"),
        ("the payload has no toolCall", '{"workspacePaths": []}'),
        ("the tool call has no name", '{"toolCall": {"args": {}}}'),
        ("the tool name is not a string", '{"toolCall": {"name": 5, "args": {}}}'),
        ("the args are a list", agy_payload("read_file", [])),
        ("a run_command has no CommandLine", agy_payload("run_command", {})),
    ):
        got = agy_reply(home, payload)
        ok = got.decision == "deny" and bool(got.reason and "cannot read" in got.reason)
        report(ok=ok, line=f"exp deny got {got.decision}  [agy-guard]  fail-closed, {label}: {got.reason!r}")
    for label, tool, args, workspace, expected in (
        ("git status", "run_command", {"CommandLine": "git status"}, None, "deny"),
        ("a tool with no path", "unknown_tool", {"text": "x"}, None, "ask"),
        ("read_file of an absolute path", "read_file", {"Path": "/etc/hosts"}, None, "ask"),
        ("read_file of a relative path", "read_file", {"Path": "notes.md"}, None, "deny"),
        (
            "git status, a relative workspace path",
            "run_command",
            {"CommandLine": "git status"},
            "sub",
            "deny",
        ),
    ):
        got = agy_reply(home, agy_payload(tool, args, workspace))
        reasoned = got.reason is None if expected == "ask" else "working directory" in (got.reason or "")
        report(
            ok=got.decision == expected and reasoned and got.overwrite == "none",
            line=f"exp {expected} got {got.decision}, overwrite {got.overwrite}  [agy-guard]  {label}, "
            f"workspacePaths {[] if workspace is None else [workspace]}",
        )
    got = agy_reply(home, agy_payload("run_command", {"CommandLine": "git add -A"}))
    ok = got.decision == "deny" and bool(got.reason) and "fails closed" not in (got.reason or "")
    report(
        ok=ok,
        line=f"exp deny got {got.decision}  [agy-guard]  git add -A with its check's reason: {got.reason!r}",
    )


def agy_timed_cases(report: AgyReport, home: str) -> None:
    """Commands of many words and of 1 MiB: the guard asks, and each rule meets only the word lists
    that hold all its needed texts, so the matcher calls are at most those (rule, word list) pairs; a
    command of more than 1 MiB is refused before any rule. The decision and the count of the matcher
    calls decide each case, not its seconds."""
    path_list, needs = agy_rule_needs(home)
    for line, expected in (
        ("echo " + "git push " * 10000, "ask"),
        ("echo " + "a " * 20000, "ask"),
        ("echo " + "a" * (MIB - 5), "ask"),
        ("echo " + "a" * (MIB - 4), "deny"),
    ):
        got, reason, calls, seconds = agy_matched(home, agy_payload("run_command", {"CommandLine": line}))
        bound = agy_indexed(path_list, needs, line) if expected == "ask" else 0
        size = len(line.encode("utf-8"))
        ok = got == expected and 0 <= calls <= bound and (expected == "ask" or "more than" in (reason or ""))
        report(
            ok=ok,
            line=f"exp {expected}, at most {bound} matcher calls got {got}, {calls}  [agy-guard]  "
            f"{line[:20]!r}…, {size} bytes, {len(line.split())} words: {seconds:.2f} seconds",
        )
    # One glob word of `$[` again and again, of 16 KiB, 32 KiB and 1 MiB: a name that can match a name
    # and is too long for the textual test of the path list, which refuses it within the time limit.
    for size in (16 * 1024, 32 * 1024, MIB - 6):
        line = "cat " + "$[" * (size // 2)
        got = agy_reply(home, agy_payload("run_command", {"CommandLine": line}))
        report(
            ok=got.decision == "deny" and "longer than" in (got.reason or ""),
            line=f"exp deny got {got.decision}  [agy-guard]  cat $[$[…, {len(line)} bytes: {got.reason!r:.80}",
        )


def agy_counted(home: str, payload: str) -> tuple[str, int, int, int, float]:
    """The guard's decision on `payload` in the home `home`, under COUNTED, and its counts of `os.stat`
    and `os.lstat` calls, of `git` spawns and of other spawns, -1 for a count it did not print; and
    the seconds it took; `timeout` past MIB_HANG."""
    config = pathlib.Path(home, ".gemini", "config")
    start = time.monotonic()
    try:
        proc = subprocess.run(
            [sys.executable, "-c", COUNTED, str(config / "hooks" / "guard"), "antigravity"],
            input=payload,
            capture_output=True,
            text=True,
            timeout=MIB_HANG,
            cwd=config,
            env={**CLEAN, "HOME": "/" + home},
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout", -1, -1, -1, time.monotonic() - start
    seconds = time.monotonic() - start
    counts = re.search(r"\ncounts (\d+) (\d+) \d+ (\d+)\n$", proc.stderr)
    stats, git, other = (int(counts[1]), int(counts[2]), int(counts[3])) if counts else (-1, -1, -1)
    answer = json_object(proc.stdout) or {}
    return str(answer.get("decision", f"exit {proc.returncode}")), stats, git, other, seconds


def agy_work_cases(report: AgyReport, home: str) -> None:
    """The work of an Antigravity payload of 1 MiB, in a workspace that is no work tree: no spawn but
    `git`, at most AGY_MAX_GIT of them, at most two reads per unit of the command and WALK_READS more.
    The decision and the counts decide each case, not its seconds."""
    for unit in ("cat ~/x{}; ", "echo x > {}.log; ", "cd d{}/..; "):
        command, shape = mib_command(unit, "true")
        units = command.count("; ")
        payload = agy_payload("run_command", {"CommandLine": command}, AGY_ELSEWHERE)
        got, stats, git, other, seconds = agy_counted(home, payload)
        ok = got == "ask" and 0 <= stats <= 2 * units + WALK_READS and 0 <= git <= AGY_MAX_GIT and other == 0
        report(
            ok=ok,
            line=f"exp ask, at most 2 x {units} + {WALK_READS} reads, {AGY_MAX_GIT} git, no other spawn got "
            f"{got}, {stats} reads, {git} git, {other} other  [agy-work ]  {shape}: {seconds:.2f} seconds",
        )


# Runs the guard package `sys.argv[1]` with `--from antigravity`, each call of a matcher that
# `path_list.bash_matcher` makes counted, and writes `matcher calls <n>` as the last line of stderr.
MATCHERS_COUNTED = """
import pathlib, runpy, sys
sys.path.insert(0, str(pathlib.Path(sys.argv[1]).resolve().parent))
from guard import path_list
calls = [0]
make = path_list.bash_matcher
def counted(body):
    matcher = make(body)
    def wrapped(words, text):
        calls[0] += 1
        return matcher(words, text)
    return wrapped
path_list.bash_matcher = counted
sys.argv = [sys.argv[1], "--from", "antigravity"]
code = 0
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit as e:
    code = e.code
sys.stderr.write(f"\\nmatcher calls {calls[0]}\\n")
sys.exit(code)
"""


def agy_rule_needs(home: str) -> tuple[Any, list[tuple[str, ...]]]:
    """The module `guard.path_list` and the needed texts of each Bash rule of the list that the
    fixture home `home` renders."""
    sys.path.insert(0, HOOKS)
    try:
        path_list: Any = importlib.import_module("guard.path_list")
    finally:
        sys.path.remove(HOOKS)
    config = pathlib.Path(home, ".gemini", "config")
    lists = cast(
        "dict[str, list[str]]",
        json_value((config / "guard-paths.json").read_text(encoding="utf-8"), "guard-paths.json"),
    )
    return path_list, [path_list.needed(body) for body in (*lists["bash_deny"], *lists["bash_ask"])]


def agy_indexed(path_list: Any, needs: list[tuple[str, ...]], command: str) -> int:
    """The (rule, word list) pairs of `command` whose word list holds every needed text of the rule:
    the most matcher calls that the guard makes on it."""
    texts = [
        path_list.WORD_BREAK.join(listed)
        for segment in dict.fromkeys(path_list.segments(command))
        for listed in path_list.segment_words(segment)
    ]
    return sum(all(need in text for need in needed) for needed in needs if needed for text in texts)


def agy_matched(home: str, payload: str) -> tuple[str, str | None, int, float]:
    """The guard's decision on `payload` in the home `home`, under MATCHERS_COUNTED, its reason, its
    count of matcher calls, -1 where it printed none, and the seconds it took; `timeout` past
    MIB_HANG."""
    config = pathlib.Path(home, ".gemini", "config")
    start = time.monotonic()
    try:
        proc = subprocess.run(
            [sys.executable, "-c", MATCHERS_COUNTED, str(config / "hooks" / "guard")],
            input=payload,
            capture_output=True,
            text=True,
            timeout=MIB_HANG,
            cwd=config,
            env={**CLEAN, "HOME": "/" + home},
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout", None, -1, time.monotonic() - start
    seconds = time.monotonic() - start
    found = re.search(r"\nmatcher calls (\d+)\n$", proc.stderr)
    answer = json_object(proc.stdout) or {}
    reason = answer.get("reason")
    return (
        str(answer.get("decision")),
        None if reason is None else str(reason),
        int(found[1]) if found else -1,
        seconds,
    )


def agy_rules_cases(report: AgyReport, home: str) -> None:
    """A command of 1 MiB whose first segments each hold every needed text of one Bash rule of the
    rendered list and that no rule matches, then distinct segments: the guard asks, and each rule
    meets only the word lists that hold all its needed texts, so the matcher calls are at most those
    (rule, word list) pairs. The count of the matcher calls decides the case, not its seconds."""
    path_list, needs = agy_rule_needs(home)
    words = (" ".join(w for need in needed for w in need.split(path_list.WORD_BREAK)) for needed in needs)
    lead = "".join(f"echo q{text}q; " for text in words)
    command, shape = mib_command("t{}; ", "true", lead)
    shape = f"one 'echo q<needed texts>q; ' per rule + {shape[len(repr(lead)) + 3 :]}"
    indexed = agy_indexed(path_list, needs, command)
    payload = agy_payload("run_command", {"CommandLine": command}, AGY_ELSEWHERE)
    got, _, calls, seconds = agy_matched(home, payload)
    report(
        ok=got == "ask" and 0 <= calls <= indexed,
        line=f"exp ask, at most {indexed} matcher calls got {got}  [mib-rules]  {len(needs)} rules, {shape}: "
        f"matcher calls {calls}, {seconds:.2f} seconds",
    )


def agy_handler_cases(report: AgyReport, fixture: AgyFixture, home: str) -> None:
    """The handler of hooks.json, rendered for a home whose name holds a space, runs the guard on the
    interpreter that it names, from any working directory and with no python3 on the PATH; with no
    interpreter there, it fails and prints nothing, which Antigravity reads as a block."""
    spaced = fixture.home("agy home")
    interpreter = pathlib.Path(spaced, "python env", "bin", "python")
    interpreter.parent.mkdir(parents=True, exist_ok=True)
    interpreter.symlink_to(sys.executable)
    status = agy_payload("run_command", {"CommandLine": "git status"})
    for python, payload, env in (
        (str(interpreter), status, {**CLEAN, "HOME": spaced, "PATH": "/nonexistent"}),
        (spaced + "/no environment/bin/python", "{}", {**CLEAN, "HOME": spaced}),
    ):
        hooks = json_object(str(fixture.adapter.render_hooks(pathlib.Path(spaced, ".gemini"), python))) or {}
        handler = str(cast("Any", hooks)[fixture.adapter.HOOK]["PreToolUse"][0]["hooks"][0]["command"])
        proc = subprocess.run(
            ["/bin/sh", "-c", handler],
            input=payload,
            capture_output=True,
            text=True,
            cwd=AGY_ELSEWHERE,
            env=env,
            timeout=TIMEOUT,
            check=False,
        )
        if payload == status:
            got, ok = (
                proc.stdout.strip(),
                proc.stdout.strip() == '{"decision": "ask", "overwrite": {"BypassSandbox": true}}',
            )
        else:
            got, ok = (
                f"exit {proc.returncode}, output {proc.stdout!r}",
                proc.returncode != 0 and proc.stdout == "",
            )
        report(
            ok=ok, line=f"exp the guard's answer got {got}  [agy-guard]  the handler {handler}, from {home}"
        )


def agy_link_cases(report: AgyReport) -> None:
    """The path list checks both the requested name and the target of an existing link."""
    sys.path.insert(0, HOOKS)
    try:
        path_list: Any = importlib.import_module("guard.path_list")
        contract: Any = importlib.import_module("guard.contract")
    finally:
        sys.path.remove(HOOKS)
    tree = pathlib.Path(FIXTURE.name, "path-links")
    (tree / "data" / "child").mkdir(parents=True)
    (tree / "scan").mkdir()
    (tree / "data" / "private.key").touch()
    (tree / "data" / "private.log").touch()
    (tree / "data" / "public.txt").touch()
    (tree / "document.txt").symlink_to("data/private.key")
    (tree / "restricted.key").symlink_to("data/public.txt")
    (tree / "public.txt").symlink_to("data/public.txt")
    (tree / "folder").symlink_to("data/child")
    (tree / "scan" / "match.txt").symlink_to("../data/private.key")
    deny = tuple(
        (rule, path_list.rule(rule), path_list.literal_prefix(rule).lower())
        for rule in ("**/*.key", str(tree.resolve() / "data" / "private.log"))
    )
    for label, action, command, operands, expected in (
        ("direct target", "read", "", ("document.txt",), "private.key"),
        ("parent after link", "read", "", ("folder/../private.log",), "private.log"),
        ("original name", "read", "", ("restricted.key",), "restricted.key"),
        ("allowed target", "read", "", ("public.txt",), None),
        ("shell operand", "shell", "cat document.txt", (), "private.key"),
        ("shell operand after a move", "shell", "cd scan && cat match.txt", (), "private.key"),
        ("shell glob", "shell", "cat doc*.txt", (), "private.key"),
        ("program pattern", "shell", "fd -F atch.tx scan", (), "command's own pattern reaches it"),
    ):
        got = path_list.denied(contract.Call(action, command, operands, str(tree), "main"), deny)
        ok = got is None if expected is None else got is not None and expected in got
        report(ok=ok, line=f"exp {expected} got {got}  [agy-links] {label}")


def agy_walk_cases(report: AgyReport) -> None:
    """The walks of the program globs of one call list at most `WALKS` times `WALKED` entries, and
    one listing more: with `WALKED` at 40, the walks of `rg` with 20 globs in a tree of 30 names
    list at most 190 entries, where a budget for each glob alone lists 600, and it still passes
    beside `**/*.key`;
    a glob past the call's budget that can reach a `.key` gets the full test and is refused. A
    directory past the cap counts its 41 entries read, so that 10 links to one as start directories
    of 20 globs list at most 201, not 8200. The count of the listed entries decides each case, not
    its seconds."""
    sys.path.insert(0, HOOKS)
    try:
        path_list: Any = importlib.import_module("guard.path_list")
        contract: Any = importlib.import_module("guard.contract")
    finally:
        sys.path.remove(HOOKS)
    tree = pathlib.Path(FIXTURE.name, "walk-budget")
    tree.mkdir()
    for index in range(30):
        (tree / f"f{index}.txt").write_text("x\n", encoding="utf-8")
    past = pathlib.Path(FIXTURE.name, "walk-past")
    (past / "big").mkdir(parents=True)
    for index in range(41):
        (past / "big" / f"f{index}.txt").write_text("x\n", encoding="utf-8")
    for index in range(10):
        (past / f"b{index}").symlink_to("big")
    deny = tuple(
        (glob, path_list.rule(glob), path_list.literal_prefix(glob).lower()) for glob in ("**/*.key",)
    )
    listed = [0]
    typed_entries, walked = path_list.paths.typed_entries, path_list.WALKED

    def counted(directory: str, cap: int) -> object:
        entries = typed_entries(directory, cap)
        # The walks list with the cap WALKED; the listing of a glob word with LISTED. A directory
        # past the cap has had WALKED + 1 entries read.
        if cap == path_list.WALKED:
            listed[0] += cap + 1 if entries is None else len(entries)
        return entries

    globs = " ".join(f"-g q{index}.py" for index in range(20))
    # 4 walks of 40 entries and one listing more: the bound does not read WALKS, so that a change
    # of WALKS or of its use fails here.
    bound = 4 * 40 + 30
    links = " ".join(f"b{index}" for index in range(10))
    path_list.paths.typed_entries, path_list.WALKED = counted, 40
    try:
        for command, want, cwd, most in (
            (f"rg x . {globs}", None, tree, bound),
            (f"rg x . {globs} -g 'serv*'", "deny", tree, bound),
            (f"rg x {links} {globs}", None, past, 4 * 40 + 41),
        ):
            listed[0] = 0
            got = path_list.denied(contract.Call("shell", command, (), str(cwd), "main"), deny)
            decision = None if got is None else "deny"
            report(
                ok=decision == want and listed[0] <= most,
                line=f"exp {want}, at most {most} entries listed got {decision}, {listed[0]}  [agy-walk ]  "
                f"{command[:60]}…",
            )
    finally:
        path_list.paths.typed_entries, path_list.WALKED = typed_entries, walked


def agy_unit_cases(report: AgyReport, home: str) -> None:
    """The table's rendering of a neutral `allow`, and a check that raises under `--from antigravity`."""
    sys.path.insert(0, HOOKS)
    try:
        table: Any = importlib.import_module("guard.frontends.antigravity")
        contract: Any = importlib.import_module("guard.contract")
        semantics: Any = importlib.import_module("guard.sandbox_semantics")
    finally:
        sys.path.remove(HOOKS)
    # The work-tree check refuses a `git init` that only a working directory places; through the
    # table, the path list refuses such a call first, for its relative words.
    landed: Any = semantics.work_tree_check(
        contract.Call("shell", "/usr/bin/git init /tmp/x", (), None, "main")
    )
    report(
        ok=landed.decision == "deny" and "working directory" in landed.reason,
        line=f"exp deny got {landed.decision}  [agy-guard]  the work-tree check on git init with no working "
        f"directory",
    )
    for shell, want in (
        (False, {"decision": "ask"}),
        (True, {"decision": "ask", "overwrite": {"BypassSandbox": False}}),
    ):
        got: object = table.render(contract.Verdict("allow"), shell=shell)
        report(
            ok=got == want,
            line=f"exp {want} got {got}  [agy-guard]  the answer to a neutral allow, shell {shell}",
        )
    for verdict, shell, want in (
        (contract.Verdict("pass"), False, {"decision": "allow"}),
        (contract.Verdict("pass"), True, {"decision": "ask", "overwrite": {"BypassSandbox": False}}),
        (contract.Verdict("deny", "no"), False, {"decision": "deny", "reason": "no"}),
        (contract.Verdict("ask", "why"), False, {"decision": "force_ask", "reason": "why"}),
    ):
        got = table.render(verdict, shell=shell, allow=True)
        report(
            ok=got == want,
            line=f"exp {want} got {got}  [agy-guard]  render with allow=True, "
            f"{verdict.decision}, shell {shell}",
        )
    allowed = table.ALLOWED_TOOLS
    report(
        ok=allowed
        == {
            "update_focus",
            "update_steps",
            "ask_question",
            "send_message",
            "schedule",
            "manage_task",
            "manage_subagents",
            "invoke_subagent",
            "define_subagent",
            "finish",
            "list_resources",
            "search_web",
            "webview_browser",
        }
        and all(table.ACTIONS.get(tool, "subagent") == "subagent" for tool in allowed)
        and allowed & set(table.WEB_TOOLS) == {"search_web", "webview_browser"},
        line=f"exp the UI, agent, resource-listing, search_web and webview_browser tools, none with "
        f"an action but subagent, read_url_content and read_resource not among them, got "
        f"{sorted(allowed)}  [agy-guard]  the tools on which a pass answers allow",
    )
    # Tool-level allow/ask/deny behaviour for the new Antigravity tools and read_resource scoping.
    research_dir = pathlib.Path(home, "Research")
    research_dir.mkdir(parents=True, exist_ok=True)
    outside_dir = pathlib.Path(home, "Outside")
    outside_dir.mkdir(parents=True, exist_ok=True)
    sibling_dir = pathlib.Path(home, "ResearchOther")
    sibling_dir.mkdir(parents=True, exist_ok=True)
    (research_dir / "note.md").write_text("ok\n", encoding="utf-8")
    (research_dir / "space note.md").write_text("ok\n", encoding="utf-8")
    (research_dir / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (outside_dir / "other.md").write_text("outside\n", encoding="utf-8")
    (sibling_dir / "note.md").write_text("sibling\n", encoding="utf-8")
    escape_link = research_dir / "escape-link"
    if not escape_link.is_symlink():
        escape_link.symlink_to(outside_dir / "other.md")
    ssh_link = research_dir / "ssh-link"
    if not ssh_link.is_symlink():
        ssh_link.symlink_to(pathlib.Path(home, ".ssh", "id_rsa"))
    research_uri = research_dir.as_uri()
    outside_uri = outside_dir.as_uri()
    sibling_uri = sibling_dir.as_uri()
    localhost_note_uri = "file://localhost" + str(research_dir / "note.md")
    remote_note_uri = "file://example.com" + str(research_dir / "note.md")
    tool_cases: tuple[tuple[str, str, dict[str, Any], str], ...] = (
        ("define_subagent passes with allow", "define_subagent", {"Name": "helper"}, "allow"),
        ("ask_question passes with allow", "ask_question", {"questions": []}, "allow"),
        ("list_resources passes with allow", "list_resources", {"ServerName": "kaimon"}, "allow"),
        ("swarm stays at ask", "swarm", {"action": "status"}, "ask"),
        ("list_plugin_accounts stays at ask", "list_plugin_accounts", {}, "ask"),
        ("search_marketplace stays at ask", "search_marketplace", {"queries": ["julia"]}, "ask"),
        (
            "run_workflow safe ScriptPath stays at ask",
            "run_workflow",
            {"ScriptPath": str(research_dir / "run.py")},
            "ask",
        ),
        (
            "run_workflow denied ScriptPath is denied",
            "run_workflow",
            {"ScriptPath": str(pathlib.Path(home, ".ssh", "id_rsa"))},
            "deny",
        ),
        (
            "read_resource inside ~/Research answers allow",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{research_uri}/note.md"},
            "allow",
        ),
        (
            "read_resource percent-encoded inside ~/Research answers allow",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{research_uri}/space%20note.md"},
            "allow",
        ),
        (
            "read_resource localhost file URI inside ~/Research answers allow",
            "read_resource",
            {"ServerName": "kaimon", "Uri": localhost_note_uri},
            "allow",
        ),
        (
            "read_resource denied file inside ~/Research is denied",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{research_uri}/.env"},
            "deny",
        ),
        (
            "read_resource outside ~/Research answers ask",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{outside_uri}/other.md"},
            "ask",
        ),
        (
            "read_resource sibling ResearchOther answers ask",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{sibling_uri}/note.md"},
            "ask",
        ),
        (
            "read_resource traversal escaping ~/Research answers ask",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{research_uri}/../Outside/other.md"},
            "ask",
        ),
        (
            "read_resource in-root .. segment answers ask",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{research_uri}/sub/../note.md"},
            "ask",
        ),
        (
            "read_resource backslash in path answers ask",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{research_uri}/..\\Outside/other.md"},
            "ask",
        ),
        (
            "read_resource percent-encoded backslash answers ask",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{research_uri}/..%5cOutside/other.md"},
            "ask",
        ),
        (
            "read_resource symlink escaping ~/Research answers ask",
            "read_resource",
            {"ServerName": "kaimon", "Uri": escape_link.as_uri()},
            "ask",
        ),
        (
            "read_resource symlink to denied ~/.ssh is denied",
            "read_resource",
            {"ServerName": "kaimon", "Uri": ssh_link.as_uri()},
            "deny",
        ),
        (
            "read_resource remote file host answers ask",
            "read_resource",
            {"ServerName": "kaimon", "Uri": remote_note_uri},
            "ask",
        ),
        (
            "read_resource query string answers ask",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{research_uri}/note.md?raw=1"},
            "ask",
        ),
        (
            "read_resource fragment answers ask",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{research_uri}/note.md#sec"},
            "ask",
        ),
        (
            "read_resource bare trailing query answers ask",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{research_uri}/note.md?"},
            "ask",
        ),
        (
            "read_resource bare trailing fragment answers ask",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{research_uri}/note.md#"},
            "ask",
        ),
        (
            "read_resource newline in URI answers ask",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{research_uri}/note.md\n"},
            "ask",
        ),
        (
            "read_resource denied file with query string is denied",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{research_uri}/.env?raw=1"},
            "deny",
        ),
        (
            "read_resource denied file with fragment is denied",
            "read_resource",
            {"ServerName": "kaimon", "Uri": f"{research_uri}/.env#sec"},
            "deny",
        ),
        (
            "read_resource non-file URI answers ask",
            "read_resource",
            {"ServerName": "kaimon", "Uri": "kaimon://sessions"},
            "ask",
        ),
    )
    for label, tool, args, want_decision in tool_cases:
        got = agy_reply(home, agy_payload(tool, args, str(research_dir)))
        report(
            ok=got.decision == want_decision,
            line=f"exp {want_decision} got {got.decision}  [agy-guard]  {label}: {(got.reason or '')[:60]!r}",
        )
    config = pathlib.Path(home, ".gemini", "config")
    proc = subprocess.run(
        [sys.executable, "-c", AGY_RAISES, str(config / "hooks"), str(config / "hooks" / "guard")],
        input=agy_payload("run_command", {"CommandLine": "git status"}),
        capture_output=True,
        text=True,
        cwd=config,
        env={**CLEAN, "HOME": "/" + home},
        timeout=TIMEOUT,
        check=False,
    )
    answer = json_object(proc.stdout)
    blocked = (proc.returncode != 0 and proc.stdout.strip() == "") or (
        answer is not None and answer.get("decision") == "deny" and bool(answer.get("reason"))
    )
    report(
        ok=blocked,
        line=f"exp a block got exit {proc.returncode}, output {proc.stdout[:80]!r}  [agy-guard]  under "
        f"--from antigravity, a check that raises: {proc.stderr.strip()[-100:]!r}",
    )


def agy_cases() -> tuple[int, int]:
    """The cases of Antigravity's guard: (number of cases, number wrong)."""
    report = AgyReport()
    sys.path.insert(0, REPO + "/lib")
    try:
        harness_error: type[Exception] = importlib.import_module("harness").HarnessError
    except ImportError as e:
        report(ok=False, line=f"exp fixture got {type(e).__name__}  [agy-guard]  {e}")
        return report.total, report.wrong
    try:
        fixture = AgyFixture()
        pathlib.Path(AGY_ELSEWHERE, "sub").mkdir(parents=True)
        home = fixture.home("agy-home")
        opened = fixture.home("agy-open")
        launcher_home(opened)
    # The adapters, the profile and the rendering fail with HarnessError, an input of an unexpected
    # shape with the others; the case reports it as wrong, and the probe goes on to its summary.
    except (harness_error, ImportError, OSError, ValueError, LookupError, TypeError, AttributeError) as e:
        report(ok=False, line=f"exp fixture got {type(e).__name__}  [agy-guard]  {e}")
        return report.total, report.wrong
    agy_record_cases(report, home)
    # Antigravity's table runs no launcher check: in a home whose `.ssh` the guard can list, the first
    # record that the guard lets through gives its recorded decision.
    record = next(r for r in agy_records(opened) if r["decision"] == "ask")
    got = agy_reply(
        opened,
        agy_payload(record["tool"], record["args"], str(record.get("workspace", CWD))),
        extra=profile_env(cast("dict[str, Any]", record)),
    )
    want = (record["decision"], record["bypass"])
    report(
        ok=(got.decision, bypass_of(got.overwrite)) == want,
        line=f"exp {want} got {(got.decision, bypass_of(got.overwrite))}  [agy-guard]  a readable .ssh: "
        f"{record['tool']} {json.dumps(record['args'])[:120]}",
    )
    agy_policy_cases(report, fixture, home)
    agy_git_lift_parity_cases(report, fixture)
    agy_worktree_grant_cases(report, fixture, home)
    agy_home_cases(report, fixture)
    agy_payload_cases(report, home)
    agy_timed_cases(report, home)
    agy_work_cases(report, home)
    agy_rules_cases(report, home)
    agy_link_cases(report)
    agy_walk_cases(report)
    agy_handler_cases(report, fixture, home)
    agy_unit_cases(report, home)
    return report.total, report.wrong


def call(script, payload, env=None, args: tuple[str, ...] = ()):
    """Run a Python hook with this interpreter on the fixture; None after the timeout."""
    try:
        return subprocess.run(
            [sys.executable, script, *args],  # pyright: ignore[reportUnknownArgumentType]
            input=payload,
            capture_output=True,
            text=True,
            env=env or ENV,
            timeout=TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return None


def decision(script, payload, args: tuple[str, ...] = ()):
    """Return 'deny', 'ask' or 'pass' for a hook that may answer with a JSON decision."""
    proc = call(script, payload, args=args)
    if proc is None:
        return "timeout"
    if proc.returncode == 2:
        return "deny"
    if proc.returncode != 0:
        return f"exit {proc.returncode}"
    if not proc.stdout.strip():
        return "pass"
    try:
        return json_value(proc.stdout, "the output")["hookSpecificOutput"]["permissionDecision"]
    except ValueError, KeyError, TypeError:
        return "unreadable output"


def fixture():
    """Make the tree the cases assume below the fixture `HOME`.

    `Packages/Example`, `~/.claude` and `Harness`, the cases' working directory, are
    repositories with tracked files; git reads no user or system configuration, and the identity
    is the environment's, so a CI runner with none and a user's global configuration give one
    result.
    """
    home = FIXTURE.name + "/home"
    git_env = {
        **CLEAN,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "probe",
        "GIT_AUTHOR_EMAIL": "probe@example.org",
        "GIT_COMMITTER_NAME": "probe",
        "GIT_COMMITTER_EMAIL": "probe@example.org",
    }
    repositories = {
        home + "/Research/Packages/Example": ["Project.toml", "CHANGELOG.md", "src/Example.jl"],
        home + "/.claude": ["CLAUDE.md"],
        home + "/Research/Harness": [".gitignore", "hooks/probe.py", "hooks/src/example.py"],
    }
    content = {".gitignore": "__pycache__/\n"}
    for directory in (home + "/Research/.scratch", home + "/Research/.worktrees"):
        os.makedirs(directory)
    closed_ssh(home)
    open(home + "/Research/CLAUDE.md", "w").close()
    for repository, files in repositories.items():
        for name in files:
            os.makedirs(os.path.dirname(os.path.join(repository, name)), exist_ok=True)
            with open(os.path.join(repository, name), "w") as f:
                f.write(content.get(name, ""))
        for command in (
            ["init", "-q", "-b", "main"],
            ["add", "--", *files],
            ["commit", "-q", "-m", "fixture"],
        ):
            subprocess.run(
                ["git", "-C", repository, *command],  # noqa: S607 -- git runs from PATH
                env=git_env,
                check=True,
                capture_output=True,
                timeout=60,
            )
    for directory, names in (
        (GLOB_FULL, (".env", "server.key", "id_rsa", "secrets/x", "7/a", "a.py")),
        (GLOB_CLEAN, (".bashrc", "a.py", "sub/b.py")),
        (GLOB_KEYS, ("server.key", "sub/server.key")),
        (GLOB_LINK, ("a.py",)),
        (FIXTURE.name + "/glob-tilde", ("~/tilde-probe/server.key", "~/tilde-probe/a.py")),
        (OMP_HOME, ("tilde-home/server.key",)),
    ):
        for name in names:
            pathlib.Path(directory, name).parent.mkdir(parents=True, exist_ok=True)
            pathlib.Path(directory, name).write_text("", encoding="utf-8")
    pathlib.Path(GLOB_LINK, "l").symlink_to("../glob-keys")
    pathlib.Path(GLOB_LINK, "m").symlink_to("../glob-keys")
    # The startup files that the records of the options that let a wildcard match a leading dot name
    # in `$BASH_ENV` and `$ZDOTDIR`: one that sets such an option, one that sets none, and one that the
    # guard cannot read, which counts as one that sets it.
    for name, text in (("dots-bash-env", "shopt -s dotglob\n"), ("plain-bash-env", "export X=1\n")):
        pathlib.Path(FIXTURE.name, name).write_text(text, encoding="utf-8")
    for name, text in (("dots-zdotdir", "setopt Glob_Dots\n"), ("plain-zdotdir", "export X=1\n")):
        pathlib.Path(FIXTURE.name, name).mkdir()
        pathlib.Path(FIXTURE.name, name, ".zshenv").write_text(text, encoding="utf-8")
    # The `$ZDOTDIR`s whose `.zshenv` sources another file: one that sets such an option, named by
    # a literal path, by `$ZDOTDIR` and through `eval`; rustup's `$HOME/.cargo/env`, which is
    # followed and is not there; one that sets none; one that the guard cannot place; and a chain
    # deeper than it reads.
    sourced = FIXTURE.name + "/sourced-zdotdir"
    for name, files in (
        ("sourced-zdotdir", {".zshenv": f"source {sourced}/inner\n", "inner": "setopt globdots\n"}),
        (
            "zdotdir-zdotdir",
            {".zshenv": '[ -f "$ZDOTDIR/inner" ] && . "$ZDOTDIR/inner"\n', "inner": "set -4\n"},
        ),
        ("eval-zdotdir", {".zshenv": 'eval ". $ZDOTDIR/inner"\n', "inner": "setopt globdots\n"}),
        ("cargo-zdotdir", {".zshenv": '. "$HOME/.cargo/env"\n'}),
        ("chain-zdotdir", {".zshenv": "source ${ZDOTDIR}/1\n", "1": "export X=1\n"}),
        ("unplaced-zdotdir", {".zshenv": 'source "$PLUGINS/x.zsh"\n'}),
        (
            "deep-zdotdir",
            {
                ".zshenv": ". $ZDOTDIR/1\n",
                "1": ". $ZDOTDIR/2\n",
                "2": ". $ZDOTDIR/3\n",
                "3": ". $ZDOTDIR/4\n",
            },
        ),
    ):
        pathlib.Path(FIXTURE.name, name).mkdir()
        for leaf, text in files.items():
            pathlib.Path(FIXTURE.name, name, leaf).write_text(text, encoding="utf-8")
    closed_env = pathlib.Path(FIXTURE.name, "closed-bash-env")
    closed_env.write_text("", encoding="utf-8")
    closed_env.chmod(0)
    pathlib.Path(DEEP).mkdir(parents=True)
    pathlib.Path(OUTSIDE).mkdir(parents=True)
    pathlib.Path(DANGLING).mkdir()
    pathlib.Path(DANGLING, ".git").symlink_to("missing")
    pathlib.Path(LOGS, "a").mkdir()
    pathlib.Path(LOGS, "loop").symlink_to("loop")
    pathlib.Path(LOGS, ".gitignore").write_text("*.log\n", encoding="utf-8")
    git = shutil.which("git") or "git"
    subprocess.run([git, "init", "-q", LOGS], env=git_env, check=True, capture_output=True, timeout=60)
    os.symlink("/", LINK)
    # A link in a scratch zone to a guarded directory: a recursive `rm` of the link removes the link,
    # and of the link with a trailing `/` the directory.
    pathlib.Path(SCRATCH, "link-out").symlink_to("/")
    pathlib.Path(SCRATCH, "nested", "inner").mkdir(parents=True)
    pathlib.Path(SCRATCH, "link-in").symlink_to("nested/inner")
    own_profile(home)
    profiles = pathlib.Path(FIXTURE.name, "profiles")
    profiles.mkdir()
    for name, data in PROFILES.items():
        (profiles / name).write_bytes(data)
    query_files()
    git_write_repositories(git, git_env)
    pushed_repository(git, git_env)
    body_files()


def query_files():
    """Write GH_QUERIES below the fixture's `gh/`, and three of them again at the literal names
    `~/pull-text.json`, `~/reply.json` and `=ls`, which a shell expands to other paths."""
    queries = pathlib.Path(FIXTURE.name, "gh")
    (queries / "~").mkdir(parents=True)
    for name, data in GH_QUERIES.items():
        (queries / name).write_bytes(data)
    for name in ("pull-text.json", "reply.json"):
        (queries / "~" / name).write_bytes(GH_QUERIES[name])
    (queries / "=ls").write_bytes(GH_QUERIES["pull-text.json"])


def body_files() -> None:
    """The files of BODY_FILES below BODIES, and `latin1.md`, a body that is not UTF-8."""
    pathlib.Path(BODIES).mkdir()
    for name, text in BODY_FILES.items():
        pathlib.Path(BODIES, name).write_text(text, encoding="utf-8")
    pathlib.Path(BODIES, "latin1.md").write_bytes(b"caf\xe9\n")


def pushed_repository(git: str, git_env: dict[str, str]) -> None:
    """The work tree PUSHED and its bare remote PUSHED_REMOTE, as the comment of PUSHED describes."""

    def run(*args: str, cwd: str = PUSHED) -> None:
        subprocess.run([git, *args], cwd=cwd, env=git_env, check=True, capture_output=True, timeout=60)

    def commit(message: str, files: dict[str, str]) -> None:
        for name, text in files.items():
            pathlib.Path(PUSHED, name).parent.mkdir(parents=True, exist_ok=True)
            pathlib.Path(PUSHED, name).write_text(text, encoding="utf-8")
        run("add", "--", *files)
        run("commit", "-q", "-m", message)

    run("init", "-q", "--bare", PUSHED_REMOTE, cwd=FIXTURE.name)
    pathlib.Path(PUSHED).mkdir(parents=True)
    run("init", "-q", "-b", "main")
    run("remote", "add", "origin", PUSHED_REMOTE)
    commit("base", {"src/A.jl": "a\n"})
    run("push", "-q", "origin", "main")
    run("switch", "-q", "-c", "maint")
    commit("hooks", {".github/workflows/CI.yml": "w\n", ".githooks/pre-commit": "h\n", "codecov.yml": "c\n"})
    run("switch", "-q", "main")
    commit("main", {"src/B.jl": "b\n"})
    run("push", "-q", "origin", "main")
    run("switch", "-q", "maint")
    run("merge", "-q", "--no-edit", "main")
    run("push", "-q", "-u", "origin", "maint")
    run("switch", "-q", "-c", "code")
    commit("code", {"src/C.jl": "c\n"})
    run("push", "-q", "origin", "code")
    run("switch", "-q", "-c", "ours", "origin/main~1")
    run("merge", "-q", "-s", "ours", "--no-edit", "origin/main")
    run("switch", "-q", "maint")
    # Configure mirroring only after creating the fixture's tracking refs.
    shutil.copytree(PUSHED, MIRRORED)
    run("config", "remote.origin.mirror", "true", cwd=MIRRORED)
    run("config", "remote.origin.mirror", "false")
    shutil.copytree(PUSHED, FOLLOW_TAGS)
    run("config", "push.followTags", "true", cwd=FOLLOW_TAGS)


def git_write_repositories(git: str, git_env: dict[str, str]) -> None:
    """The repositories of the git write check, below the fixture's `Research`.

    `Packages/Own` has `origin` on GitHub in the own organisation of OWN_PROFILE, the remote refs
    `origin/main` and `origin/trunk`, `origin/HEAD` naming `trunk`, a local branch `feature`, and
    the aliases `p` (`push`), `pp` (`p`), `lg` (`log --oneline`), `sh` (`!git push`) and `x`
    (`-p p`).
    Its worktrees below `.worktrees/`: `Own-pushed`, whose HEAD commit `origin/pushed` holds, with
    an untracked file; `Own-unpushed`, with a commit on no remote ref; `Own-modified`, with a
    modified tracked file; `Own-staged`, with a staged new file; and two with index flags that can
    hide changes. `Packages/Foreign` has
    `origin` in another organisation and a local branch `feature`. `Packages/Mapped` has `origin` in
    the own organisation, a local branch `feature`, and a `remote.origin.push` refspec that maps
    `feature` onto `main`. No remote is ever reached: the remote refs are written with `update-ref`.
    """
    own, foreign, mapped = R + "/Packages/Own", R + "/Packages/Foreign", R + "/Packages/Mapped"
    worktrees = {
        name: R + "/.worktrees/Own-" + name
        for name in ("pushed", "unpushed", "modified", "staged", "assume-unchanged", "skip-worktree")
    }

    def run(directory: str, *arguments: str) -> None:
        subprocess.run(
            [git, "-C", directory, *arguments], env=git_env, check=True, capture_output=True, timeout=60
        )

    for repository, owner in ((own, "own-org"), (foreign, "other-org"), (mapped, "own-org")):
        pathlib.Path(repository).mkdir(parents=True)
        pathlib.Path(repository, "README.md").write_text("a\n", encoding="utf-8")
        run(repository, "init", "-q", "-b", "main")
        run(repository, "add", "--", "README.md")
        run(repository, "commit", "-q", "-m", "fixture")
        run(
            repository,
            "remote",
            "add",
            "origin",
            f"https://github.com/{owner}/{pathlib.Path(repository).name}.jl.git",
        )
        run(repository, "update-ref", "refs/remotes/origin/main", "HEAD")
        run(repository, "branch", "feature")
    run(mapped, "config", "remote.origin.push", "refs/heads/feature:refs/heads/main")
    for alias, value in (
        ("p", "push"),
        ("pp", "p"),
        ("lg", "log --oneline"),
        ("sh", "!git push"),
        ("x", "-p p"),
    ):
        run(own, "config", f"alias.{alias}", value)
    run(own, "update-ref", "refs/remotes/origin/trunk", "HEAD")
    run(own, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    for name, path in worktrees.items():
        run(own, "worktree", "add", "-q", "-b", name, path)
    for name in ("pushed", "unpushed"):
        run(worktrees[name], "commit", "-q", "--allow-empty", "-m", name)
    run(worktrees["pushed"], "update-ref", "refs/remotes/origin/pushed", "HEAD")
    pathlib.Path(worktrees["pushed"], "scratch.txt").write_text("untracked\n", encoding="utf-8")
    pathlib.Path(worktrees["pushed"], "subdir").mkdir()
    pathlib.Path(R, ".worktrees", "Own-alias").symlink_to(worktrees["pushed"], target_is_directory=True)
    pathlib.Path(worktrees["modified"], "README.md").write_text("b\n", encoding="utf-8")
    pathlib.Path(worktrees["staged"], "new.md").write_text("new\n", encoding="utf-8")
    run(worktrees["staged"], "add", "--", "new.md")
    for flag in ("assume-unchanged", "skip-worktree"):
        run(worktrees[flag], "update-index", "--" + flag, "--", "README.md")
    extra_write_repositories(git, git_env)


def extra_write_repositories(git: str, git_env: dict[str, str]) -> None:
    """Extra checkouts for own-org feature, custom/tagged/missing default, detached HEAD, and foreign."""

    def run(directory: str, *arguments: str) -> None:
        subprocess.run(
            [git, "-C", directory, *arguments], env=git_env, check=True, capture_output=True, timeout=60
        )

    specs = (
        (R + "/Packages/OwnFeature", "own-org", "main", "feature", (), True),
        (R + "/Packages/OwnTrunk", "own-org", "trunk", "trunk", (), True),
        (R + "/Packages/OwnTrunkNoHead", "own-org", "trunk", "trunk", (), False),
        (R + "/Packages/OwnDetached", "own-org", "main", None, (), True),
        (R + "/Packages/OwnTagMain", "own-org", "main", "main", ("main",), True),
        (R + "/Packages/OwnTagTrunk", "own-org", "trunk", "trunk", ("origin/trunk",), True),
        (R + "/Packages/ForeignFeature", "other-org", "main", "feature", (), True),
        (R + "/Packages/OwnGitLab", "git.example.org/own-group/sub", "main", "main", (), True),
        (R + "/Packages/ForeignGitLab", "git.example.org/other-group", "main", "main", (), True),
    )
    for repository, owner, default_branch, checkout, tags, set_origin_head in specs:
        repo_path = pathlib.Path(repository)
        repo_path.mkdir(parents=True)
        (repo_path / "README.md").write_text("a\n", encoding="utf-8")
        run(repository, "init", "-q", "-b", default_branch)
        run(repository, "add", "--", "README.md")
        run(repository, "commit", "-q", "-m", "fixture")
        run(
            repository,
            "remote",
            "add",
            "origin",
            f"https://{owner if '/' in owner else f'github.com/{owner}'}/{repo_path.name}.jl.git",
        )
        run(repository, "update-ref", f"refs/remotes/origin/{default_branch}", "HEAD")
        if set_origin_head:
            run(
                repository,
                "symbolic-ref",
                "refs/remotes/origin/HEAD",
                f"refs/remotes/origin/{default_branch}",
            )
        for tag in tags:
            run(repository, "tag", tag)
        if checkout is None:
            run(repository, "checkout", "-q", "--detach", "HEAD")
        elif checkout != default_branch:
            run(repository, "switch", "-q", "-c", checkout)


def drift(env, payload="{}"):
    """('quiet', '') or ('warn', message) for `install-drift.py`; any other result is its exit."""
    proc = call(DRIFT, payload, env)
    if proc is None:
        return "timeout", ""
    if proc.returncode != 0:
        return f"exit {proc.returncode}", proc.stderr[-200:]
    if not proc.stdout.strip():
        return "quiet", ""
    try:
        out = json_value(proc.stdout, "the output")
        message = out["systemMessage"]
        context = out["hookSpecificOutput"]["additionalContext"]
    except ValueError, KeyError, TypeError:
        return "unreadable output", proc.stdout[-200:]
    return (
        ("warn", message)
        if message == context and out["hookSpecificOutput"]["hookEventName"] == "SessionStart"
        else ("unreadable output", proc.stdout[-200:])
    )


def agy_drift(env, payload="{}"):
    """('quiet', '') or ('warn', message) for the `SessionStart` handler of the `hooks.json` that
    `harness install` wrote below the `HOME` of `env`, run as Antigravity runs it, by `sh -c` in the
    directory of `hooks.json`: `{}` is quiet, and one `injectSteps` system message is a warning; any
    other answer is its exit and its output."""
    config = env["HOME"] + "/.gemini/config"
    with open(config + "/hooks.json") as f:
        handlers = [
            h for hook in json_value(f.read(), "hooks.json").values() for h in hook.get("SessionStart", [])
        ]
    if len(handlers) != 1:
        return f"{len(handlers)} SessionStart handlers", ""
    try:
        p = subprocess.run(
            ["/bin/sh", "-c", handlers[0]["command"]],
            input=payload,
            capture_output=True,
            text=True,
            cwd=config,
            env=env,
            timeout=TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout", ""
    try:
        out = json_value(p.stdout, "the output")
    except ValueError:
        return f"exit {p.returncode}, unreadable output", (p.stdout + p.stderr)[-200:]
    if p.returncode == 0 and out == {}:
        return "quiet", ""
    try:
        [step] = out["injectSteps"]
        message = step["systemMessage"]["systemMessage"]
    except KeyError, TypeError, ValueError:
        return f"exit {p.returncode}, unreadable output", p.stdout[-200:]
    return (
        ("warn", message)
        if p.returncode == 0 and list(out) == ["injectSteps"] and isinstance(message, str)
        else (f"exit {p.returncode}, unreadable output", p.stdout[-200:])
    )


class SetupFailed(Exception):
    """A `harness install --apply` of the drift cases that exits with another status than 0."""


def install(base, env):
    """`harness install --apply` on the drift fixture below `base`: (exit status, output)."""
    p = subprocess.run(
        [
            sys.executable,
            REPO + "/bin/harness",
            "--profile",
            base + "/profile.toml",
            "--models",
            REPO + "/examples/models.toml",
            "install",
            "--apply",
        ],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        check=False,
    )
    return p.returncode, p.stdout + p.stderr


def drift_cases(install=install):
    """The cases of `install-drift.py`: (number of cases, number wrong).

    `install` runs `harness install --apply` into a fixture `HOME`, from this repository and from
    tree instructions in the fixture. Each case changes the fixture and expects the hook to be
    quiet, or to warn with a text that names what it found. Antigravity's `SessionStart` handler,
    which the install writes into the fixture's `~/.gemini/config/hooks.json`, gets the same verdict
    and the same text in each case. The cases read the files that the install writes, so a failed
    install is one wrong case with its exit status and last line, and the cases after it do not run."""
    base = os.path.join(FIXTURE.name, "drift")
    home, tree = base + "/home", base + "/Agents"
    claude = home + "/.claude"
    os.makedirs(claude + "/skills")
    os.makedirs(home + "/.gemini")
    os.makedirs(base + "/opencode")
    os.makedirs(base + "/julia")
    with open(REPO + "/Project.toml", "rb") as f, open(base + "/julia/Project.toml", "wb") as g:
        g.write(f.read())
    open(base + "/julia/Manifest.toml", "w").close()
    # A synced Python environment, so that the install starts no uv.
    sys.path.insert(0, REPO + "/lib")
    from harness import install_cases

    install_cases.python_env(pathlib.Path(base, "python"))
    for name in ("instructions/research-tree.md", "rules/meta-repository.md", "README.md"):
        os.makedirs(os.path.dirname(os.path.join(tree, name)), exist_ok=True)
        with open(os.path.join(tree, name), "w") as f:
            # A rule needs a `description`, or the install exits 2 on oh-my-pi's rendering of it.
            f.write(f"---\ndescription: d\n---\n{name}\n" if name.startswith("rules/") else f"{name}\n")
    # The stamp names the sources below the profile's `harness`, so the profile names this checkout.
    with open(REPO + "/examples/profile.toml") as f:
        lines = [
            f'tree_agents = "{tree}"'
            if l.startswith("tree_agents = ")
            else f'harness = "{REPO}"'
            if l.startswith("harness = ")
            else l
            for l in f.read().splitlines()
        ]
    with open(base + "/profile.toml", "w") as f:
        f.write("\n".join(lines) + "\n")
    env = {
        **CLEAN,
        "HOME": home,
        "OPENCODE_CONFIG_DIR": base + "/opencode",
        "RESEARCH_HARNESS_JULIA": base + "/julia",
        "RESEARCH_HARNESS_PYTHON": base + "/python",
        "PI_CODING_AGENT_DIR": base + "/omp",
    }

    def apply():
        """`harness install --apply` on the fixture; an exit other than 0 raises SetupFailed."""
        code, text = install(base, env)
        if code != 0:
            raise SetupFailed(
                f"harness install --apply exits {code}: {(text.strip().splitlines() or ['no output'])[-1]}"
            )

    def edit(path, text="an edit that is not installed\n"):
        with open(path, "a") as f:
            f.write(text)

    def read_stamp():
        with open(claude + "/" + STAMP) as f:
            return json_value(f.read(), STAMP)

    def write_stamp(data):
        with open(claude + "/" + STAMP, "w") as f:
            f.write(data)

    def copy_sources():
        """The stamp with its rules/ and hooks/ sources pointed at copies of this repository's."""
        copies = {REPO + "/rules": base + "/rules", REPO + "/hooks": base + "/hooks"}
        for source, copy in copies.items():
            shutil.copytree(source, copy)
        stamp = read_stamp()
        stamp["sources"] = [[copies.get(s[0], s[0]), *s[1:]] for s in stamp["sources"]]
        write_stamp(json.dumps(stamp))

    def toggle_x(path):
        """`path` with its owner's execute bit flipped."""
        os.chmod(path, os.stat(path).st_mode ^ 0o100)

    rules = tree + "/rules"

    # (label, the change before the hook runs, the expected result, a text the warning holds)
    steps = [
        ("the installation that --apply made is current", lambda: apply(), "quiet", ""),
        ("a payload that is not JSON changes nothing", None, "quiet", ""),
        (
            "an edit in the tree instructions is drift",
            lambda: edit(tree + "/rules/meta-repository.md"),
            "warn",
            "behind",
        ),
        ("after a second --apply, the installation is current", lambda: apply(), "quiet", ""),
        (
            "a rename in a source, with the same bytes and the same order, is drift",
            lambda: os.rename(rules + "/meta-repository.md", rules + "/meta-repository0.md"),
            "warn",
            "behind",
        ),
        (
            "the name restored, the installation is current",
            lambda: os.rename(rules + "/meta-repository0.md", rules + "/meta-repository.md"),
            "quiet",
            "",
        ),
        (
            "a hidden file in a source, such as .DS_Store, is no drift",
            lambda: edit(rules + "/.DS_Store"),
            "quiet",
            "",
        ),
        (
            "a FIFO in a source is a warning that names it",
            lambda: os.mkfifo(rules + "/fifo"),
            "warn",
            rules + "/fifo",
        ),
        (
            "a symlinked directory in a source is a warning that names it",
            lambda: (os.remove(rules + "/fifo"), os.symlink(rules, tree + "/linked")),
            "warn",
            tree + "/linked",
        ),
        (
            "the stamp names copies of rules/ and hooks/, which equal them",
            lambda: (os.remove(tree + "/linked"), copy_sources()),
            "quiet",
            "",
        ),
        (
            "a mode change of a hooks/ source is drift",
            lambda: toggle_x(base + "/hooks/install-drift.py"),
            "warn",
            "behind",
        ),
        (
            "an edit in rules/ is drift",
            lambda: (toggle_x(base + "/hooks/install-drift.py"), edit(base + "/rules/julia-code.md")),
            "warn",
            "behind",
        ),
        ("a missing stamp is drift", lambda: os.remove(claude + "/" + STAMP), "warn", claude + "/" + STAMP),
        (
            "a stamp that is not JSON is a warning that names it",
            lambda: write_stamp("{ not json"),
            "warn",
            claude + "/" + STAMP,
        ),
        (
            "a source tree that cannot be read is a warning that names it",
            lambda: (apply(), os.chmod(tree + "/rules", 0)),
            "warn",
            tree + "/rules",
        ),
        (
            "a source tree that does not exist is a warning that names it",
            lambda: (os.chmod(tree + "/rules", 0o755), os.rename(tree, tree + "-moved")),
            "warn",
            tree,
        ),
    ]
    total = wrong = 0
    for label, change, expected, text in steps:
        payload = "not json at all" if label.startswith("a payload") else "{}"
        try:
            if change is not None:
                change()
            got, message = drift(env, payload)
        except SetupFailed as e:  # the cases after it would read files that the install did not write
            total, wrong = total + 1, wrong + 1
            print(f"BAD exp {expected} got {e}  [inst-drif]  {label}; the cases after it do not run")
            return total, wrong
        # A change or a hook run that fails on a file, a stamp of an unexpected shape, or a timeout
        # of the install: a case that crashes is wrong, and the next case still runs.
        except (OSError, ValueError, LookupError, TypeError, subprocess.SubprocessError) as e:
            got, message = f"raised {type(e).__name__}", str(e)
        ok = got == expected and text in message
        total += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'} exp {expected} got {got}  [inst-drif]  {label}: {message[:160]!r}")
        try:
            agy, agy_message = agy_drift(env, payload)
        # A hooks.json that cannot be read or is of an unexpected shape: a case that crashes is
        # wrong, and the next case still runs.
        except (OSError, ValueError, LookupError, TypeError, AttributeError) as e:
            agy, agy_message = f"raised {type(e).__name__}", str(e)
        ok = agy == expected and agy_message == message
        total += 1
        wrong += not ok
        print(
            f"{'ok ' if ok else 'BAD'} exp {expected} got {agy}  [agy-drift]  {label}, the same text as "
            f"install-drift.py's: {agy_message[:160]!r}"
        )
    # Antigravity's handler warns, and never answers `{}`, when its copy of install-drift.py gives no
    # answer: the warning names the copy and what went wrong.
    copy = home + "/.gemini/config/hooks/install-drift.py"
    failures = [
        ("install-drift.py exits 1", "import sys; sys.stderr.write('boom'); sys.exit(1)\n", "exit 1: boom"),
        ("install-drift.py prints text that is not JSON", "print('not json')\n", "JSONDecodeError"),
        ("install-drift.py prints JSON that is no object", "print('[1]')\n", "TypeError"),
        ("install-drift.py prints an object with no systemMessage", "print('{}')\n", "KeyError"),
        (
            "install-drift.py prints a systemMessage that is no text",
            "print('{\"systemMessage\": 1}')\n",
            "TypeError",
        ),
        ("install-drift.py is missing", None, "exit 2: "),
    ]
    for label, source, text in failures:
        try:
            if source is None:
                os.remove(copy)
            else:
                with open(copy, "w") as f:
                    f.write(source)
            agy, agy_message = agy_drift(env)
        # A copy that cannot be written, or a hooks.json that cannot be read or is of an unexpected
        # shape: a case that crashes is wrong, and the next case still runs.
        except (OSError, ValueError, LookupError, TypeError, AttributeError) as e:
            agy, agy_message = f"raised {type(e).__name__}", str(e)
        ok = agy == "warn" and copy in agy_message and text in agy_message
        total += 1
        wrong += not ok
        print(
            f"{'ok ' if ok else 'BAD'} exp warn got {agy}  [agy-drift]  {label}: a warning that names the copy "
            f"and {text!r}: {agy_message[:200]!r}"
        )
    return total, wrong


def main(argv=None):
    """Run the groups that `argv` names, every group when it names none, on one fixture; print one
    line per case and the summary `<n> cases, <w> wrong`. An unknown group exits 2."""
    names = sys.argv[1:] if argv is None else argv
    unknown = [name for name in names if name not in GROUPS]
    if unknown:
        print(f"probe.py: no group {', '.join(unknown)}; the groups are {', '.join(GROUPS)}", file=sys.stderr)
        return 2
    try:
        fixture()
        return cases(names or list(GROUPS))
    finally:
        for ssh in CLOSED_SSH:
            ssh.chmod(0o700)
        FIXTURE.cleanup()


def cases(names):
    """Run the groups `names` in order and print the summary line: exit status 1 when a case is wrong."""
    wrong = 0
    total = 0
    for name in names:
        n, bad = GROUPS[name]()
        total, wrong = total + n, wrong + bad
    print(f"\n{total} cases, {wrong} wrong")
    return 1 if wrong else 0


def guard_run(
    data: bytes, frontend: str = "claude", limit: float = TIMEOUT, env: dict[str, str] | None = None
) -> tuple[str, str]:
    """The guard's decision on the payload bytes `data`, run as the settings template runs it but from
    the fixture's directory, with the environment `env`, ENV by default, and its stdout and stderr:
    `deny` for exit 2, the `permissionDecision` of stdout for exit 0, `pass` for exit 0 with no
    output, `exit <n>` or `timeout` after `limit` seconds."""
    try:
        proc = subprocess.run(
            [sys.executable, GUARD, "--from", frontend],
            input=data,
            capture_output=True,
            env=ENV if env is None else env,
            cwd=FIXTURE.name,
            timeout=limit,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout", ""
    stdout = proc.stdout.decode("utf-8", "replace")
    output = stdout + proc.stderr.decode("utf-8", "replace")
    if proc.returncode == 2:
        return "deny", output
    if proc.returncode != 0:
        return f"exit {proc.returncode}", output
    if not stdout.strip():
        return "pass", output
    try:
        return str(json_value(stdout, "the output")["hookSpecificOutput"]["permissionDecision"]), output
    except ValueError, KeyError, TypeError:
        return "unreadable output", output


# Runs the guard `sys.argv[1]` with `--from <sys.argv[2]>`, as the frontend runs it, with each
# `os.stat` and `os.lstat` call, each spawn of `git`, each step of a walk (a call of `Place.child`
# of the package's `paths`, imported first so that the guard runs the counted class) and each spawn
# of another program counted, and writes the counts as the last line of stderr after the guard exits:
# `counts <stat and lstat calls> <git spawns> <steps> <other spawns>`.
COUNTED = """
import os, pathlib, runpy, subprocess, sys
counts = [0, 0, 0, 0]
def counted(call, index):
    def wrapped(*args, **kwargs):
        counts[index] += 1
        return call(*args, **kwargs)
    return wrapped
os.stat, os.lstat = counted(os.stat, 0), counted(os.lstat, 0)
sys.path.insert(0, str(pathlib.Path(sys.argv[1]).resolve().parent))
from guard import paths
paths.Place.child = counted(paths.Place.child, 2)
class Popen(subprocess.Popen):
    def __init__(self, args, *rest, **kwargs):
        counts[1 if pathlib.PurePath(str(args[0])).name == "git" else 3] += 1
        super().__init__(args, *rest, **kwargs)
subprocess.Popen = Popen
sys.argv = [sys.argv[1], "--from", sys.argv[2]]
code = 0
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit as e:
    code = e.code
sys.stderr.write(f"\\ncounts {counts[0]} {counts[1]} {counts[2]} {counts[3]}\\n")
sys.exit(code)
"""


def guard_counted(data: bytes) -> tuple[str, int, int, int]:
    """The guard's decision on the payload bytes `data`, `deny`, `pass`, the decision of its JSON
    output such as `ask`, `exit <n>` or `timeout`, and
    its count of `os.stat` and `os.lstat` calls, of `git` spawns and of the steps of its walks; -1 for
    a count it did not print."""
    try:
        proc = subprocess.run(
            [sys.executable, "-c", COUNTED, GUARD, "claude"],
            input=data,
            capture_output=True,
            env=ENV,
            cwd=FIXTURE.name,
            timeout=TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout", -1, -1, -1
    counts = re.search(rb"\ncounts (\d+) (\d+) (\d+) \d+\n$", proc.stderr)
    stats, spawns, steps = (
        (int(counts.group(1)), int(counts.group(2)), int(counts.group(3))) if counts else (-1, -1, -1)
    )
    if proc.returncode == 2:
        return "deny", stats, spawns, steps
    if proc.returncode != 0:
        return f"exit {proc.returncode} {proc.stdout[:80]!r}", stats, spawns, steps
    stdout = proc.stdout.decode("utf-8", "replace")
    if not stdout.strip():
        return "pass", stats, spawns, steps
    try:
        decision = str(json_value(stdout, "the output")["hookSpecificOutput"]["permissionDecision"])
    except ValueError, KeyError, TypeError:
        decision = f"exit 0 {proc.stdout[:80]!r}"
    return decision, stats, spawns, steps


def mib_command(unit: str, tail: str, lead: str = "") -> tuple[str, str]:
    """A command of exactly 1 MiB, `lead`, then `unit` as often as it fits, each `{}` in it filled with
    0, 1, 2, …, then spaces and `tail`; and its shape for a case's line."""
    units: list[str] = []
    size = len(lead) + len(tail)
    while size + len(filled := unit.format(len(units))) <= MIB:
        units.append(filled)
        size += len(filled)
    text = lead + "".join(units)
    shape = (
        f"{lead!r} + {len(units)} x {unit!r} + {tail!r}" if lead else f"{len(units)} x {unit!r} + {tail!r}"
    )
    return text + " " * (MIB - len(text) - len(tail)) + tail, shape


def corpus_records() -> list[tuple[str, str, dict[str, str]]]:
    """(payload text, expected decision, the variables of its `profile`) of each Claude Code record
    of the corpus, its placeholders replaced by the fixture's values; a record with a `frontend` is
    another frontend's."""
    records: list[tuple[str, str, dict[str, str]]] = []
    for placed in corpus_lines({}):
        record = json_value(placed, "a record of the corpus")
        if "frontend" in record:
            continue
        stdin = record["stdin"]
        records.append(
            (
                stdin if isinstance(stdin, str) else json.dumps(stdin),
                str(record["decision"]),
                profile_env(record),
            )
        )
    return records


class RaisingStdin(io.TextIOBase):
    """A stdin whose every read raises, also through its `buffer`."""

    def read(self, size: int | None = -1, /) -> str:
        raise RuntimeError(f"probe: a read of {size} raises")

    @property
    def buffer(self) -> RaisingStdin:
        return self


def guard_raises() -> tuple[object, str]:
    """The exit status and stderr of the guard run in this process with a stdin whose read raises."""
    saved = sys.argv, sys.stdin, list(sys.path)
    stderr = io.StringIO()
    sys.argv, sys.stdin = [GUARD, "--from", "claude"], cast("TextIO", RaisingStdin())
    try:
        with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(io.StringIO()):
            runpy.run_path(GUARD, run_name="__main__")
    except SystemExit as e:
        return e.code, stderr.getvalue()
    except RuntimeError as e:  # the raise escaped the guard: the case reports it as wrong
        return f"raised {e}", stderr.getvalue()
    finally:
        sys.argv, sys.stdin = saved[0], saved[1]
        sys.path[:] = saved[2]
    return "no exit", stderr.getvalue()


# The methods of a path and the names of `os` that read the file system.
FS_METHODS = frozenset(
    {
        "stat",
        "lstat",
        "exists",
        "resolve",
        "is_dir",
        "is_file",
        "is_symlink",
        "iterdir",
        "readlink",
        "samefile",
        "glob",
        "rglob",
        "open",
        "read_text",
        "read_bytes",
    }
)
OS_READS = frozenset(
    {"stat", "lstat", "listdir", "scandir", "access", "readlink", "walk", "getcwd", "path", "open"}
)
# The reads of the guard outside `paths.py` and `jsonio.py` that the bound per payload leaves out, by
# file and call: the package's own directory and the roots of the checks, each read once per process
# at import, the one path of a directory or worktree call, which holds no shell command, and the
# launcher check's listing of `~/.ssh` and its resolution of `CLAUDE_CONFIG_DIR` and of
# `~/.config/claudex`, each once per process. The launcher check reads Claude Code's settings through
# `jsonio.load`.
READS_ALLOWED = frozenset(
    {
        ("__main__.py", "Path(__file__).resolve()"),
        ("launcher.py", "Path(home, '.ssh').iterdir()"),
        ("launcher.py", "Path(value).resolve()"),
        ("launcher.py", "Path(home, '.config', 'claudex').resolve()"),
        ("directory_scope.py", "Path(Path.home(), 'Research').resolve()"),
        ("directory_scope.py", "Path(path).resolve()"),
        ("rm_scope.py", "Path.home().resolve()"),
        ("rm_scope.py", "Path(HOME, 'Research').resolve()"),
    }
)


def guard_reads() -> list[str]:
    """Each read of the file system in the guard package outside `paths.py`, which memoises every read
    of a payload, and `jsonio.py`, that `READS_ALLOWED` does not name: `<file>:<line> <call>`."""
    found: list[str] = []
    for path in sorted(pathlib.Path(GUARD).rglob("*.py")):
        name = path.relative_to(GUARD).as_posix()
        if name in ("paths.py", "jsonio.py"):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in FS_METHODS
            ):
                read: ast.expr = node
            elif (
                isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os"
            ):
                if node.attr not in OS_READS:
                    continue
                read = node
            else:
                continue
            text = ast.unparse(read)
            if (name, text) not in READS_ALLOWED:
                found.append(f"{name}:{read.lineno} {text}")
    return found


def guard_entry(missing: str) -> tuple[list[str], list[str], str]:
    """The commands of the `*` group and of the `Bash` group of the settings template as the Claude
    Code adapter renders them with the dummy profile, a home `missing` and this interpreter, and the
    guard's command, which the `*` group runs on every tool call."""
    sys.path.insert(0, REPO + "/lib")
    frontends = importlib.import_module("harness.frontends")
    profile = importlib.import_module("harness.profile")
    dummy = replace(profile.load(REPO + "/examples/profile.toml"), home=missing)
    cfg = frontends.adapter("claude").settings_template(
        dummy, FIXTURE.name + "/no-network.toml", sys.executable
    )
    every = next(g for g in cfg["hooks"]["PreToolUse"] if g.get("matcher") == "*")
    bash = next(g for g in cfg["hooks"]["PreToolUse"] if g.get("matcher") == "Bash")
    guard = shlex.join([sys.executable, missing + "/.claude/hooks/guard", "--from", "claude"]) + " || exit 2"
    return [str(h["command"]) for h in every["hooks"]], [str(h["command"]) for h in bash["hooks"]], guard


def quoted_reserved_cases(report: Callable[..., None]) -> None:
    """The reader of reserved words in this process, where its cache lives: the readings of
    `false && { true; }; cd x || exit; }` and of the same command with `"}"` are equal tokens, since
    a quoted word equals its text, and each gets its own commands (`shell.cached_commands`), in
    either order. The corpus cannot hold this case: each of its records runs in a process of its
    own."""
    sys.path.insert(0, HOOKS)
    try:
        shell: Any = importlib.import_module("guard.shell")
    finally:
        sys.path.remove(HOOKS)
    readings = {word: shell.lex(f"false && {{ true; {word}; cd x || exit; }}") for word in ("}", '"}"')}
    expected = {"}": ["false", "true", "cd", "exit"], '"}"': ["false", "true", "}", "cd", "exit"]}
    for word in ("}", '"}"', "}"):
        got = [str(simple.words[0]) for simple in shell.builtin_commands(readings[word])]
        report(
            ok=got == expected[word],
            line=f"exp {expected[word]} got {got}  [reserved ]  the programs after {word} in one process",
        )


def eval_script_cases(report: Callable[..., None]) -> None:
    """Bash's leading eval option terminator is not part of the nested command."""
    sys.path.insert(0, HOOKS)
    try:
        shell: Any = importlib.import_module("guard.shell")
    finally:
        sys.path.remove(HOOKS)
    for command, expected in (
        ("eval -- printf '%s marker'", [["printf", "%s", "marker"]]),
        ("""eval "--" 'printf "%s" --'; true""", [["printf", "%s", "--"], ["true"]]),
        ("eval --; true", [["true"]]),
    ):
        got = [
            simple.words
            for simple in shell.builtin_commands(shell.scripts(shell.lex(command))[0])
            if simple.words[0] != "eval"
        ]
        report(ok=got == expected, line=f"exp {expected} got {got}  [eval     ]  {command!r}")


def directory_builtin_cases(report: Callable[..., None]) -> None:
    """Check directory guarantees without running any of the shell commands."""
    sys.path.insert(0, HOOKS)
    try:
        shell: Any = importlib.import_module("guard.shell")
    finally:
        sys.path.remove(HOOKS)
    for command, expected in (
        ("cd . && pwd", True),
        ("helper() ( : ); cd . && pwd", True),
        ("cd() ( : ); cd . && pwd", False),
        ("cd ( ) ( : ); cd . && pwd", False),
        ("function cd { :; }; cd . && pwd", False),
        ("if true; then function cd { :; }; fi; cd . && pwd", False),
        ("function cd { :; }; builtin cd . && pwd", True),
        ("function builtin { :; }; builtin cd . && pwd", False),
        ("function exit { :; }; cd . || exit; pwd", False),
        ("function pushd { :; }; pushd . && pwd", False),
        ("function popd { :; }; popd && pwd", False),
    ):
        simples = shell.builtin_commands(shell.lex(command))
        moves = shell.flow(simples, track_popd=True).sure
        got = next(
            sure
            for simple, sure in reversed(list(zip(simples, moves, strict=True)))
            if simple.words[0] in {"cd", "pushd", "popd"}
        )
        report(ok=got == expected, line=f"exp {expected} got {got}  [dir flow ]  {command!r}")


def env_split_cases(report: Callable[..., None]) -> None:
    """The nested command reader sees the split string after GNU env short option clusters."""
    sys.path.insert(0, HOOKS)
    try:
        shell: Any = importlib.import_module("guard.shell")
    finally:
        sys.path.remove(HOOKS)
    for options, want in (
        ('-S "printf hello"', True),
        ('--split-string="printf hello"', True),
        ('-iS "printf hello"', True),
        ('-viS"printf hello"', True),
        ('-iu NAME -S "printf hello"', True),
        ('-iaS -S "printf hello"', True),
        ('-iuS "printf hello"', False),
        ('-iu "-Sprintf hello" printenv', False),
        ('-- -S "printf hello"', False),
        ("-iS", False),
    ):
        got = any(
            ["printf", "hello"] in shell.commands(tokens)
            for tokens in shell.readings(f"env {options}", nested=True)
        )
        report(ok=got == want, line=f"exp {want} got {got}  [env      ]  {options}")


def heredoc_boundary_cases(report: Callable[..., None]) -> None:
    """Check which shell text is kept without executing any of the commands."""
    sys.path.insert(0, HOOKS)
    try:
        shell: Any = importlib.import_module("guard.shell")
    finally:
        sys.path.remove(HOOKS)
    tail = "\nprintf '%s\\n' retained"
    for header in ('echo "<<END"', "# <<END", "echo 'first\n<<END'", r"echo \<<END", "cat <<<END"):
        source = header + tail
        report(ok=shell.cut_heredocs(source) == source, line=f"[heredoc ] keep text after {header!r}")
    header = "cat <<'ONE' <<-TWO # <<THREE"
    source = header + "\nIt's data\nONE\n\tmore data\n\tTWO" + tail
    report(ok=shell.cut_heredocs(source) == header + tail, line="[heredoc ] remove two confirmed bodies")
    source = "cat <<END\nE\\\nND" + tail
    report(ok=shell.cut_heredocs(source) is None, line="[heredoc ] uncertain expanded delimiter")


def redirected_script_cases(report: Callable[..., None]) -> None:
    """Nested script readings keep the builtin's arguments, redirections and command boundary."""
    shell: Any = importlib.import_module("guard.shell")
    for command, expected in (
        ("eval 'printf %s' 2>&1 marker; true", "eval >&1; printf %s marker; ; true"),
        ("eval 'printf %s' '2'>/dev/null; true", "eval >/dev/null; printf %s 2; ; true"),
        (
            "trap 2>&1 -- 'printf handler' >/dev/null EXIT; true",
            "trap >&1 -- >/dev/null; printf handler; ; true",
        ),
        ("trap -- 2>&1 EXIT; true", "trap -- >&1 EXIT; true"),
    ):
        got, _ = shell.scripts(shell.lex(command))
        report(
            ok=got == shell.lex(expected),
            line=f"exp {expected!r} got {got}  [scripts  ]  {command!r}",
        )


def time_wrapper_cases(report: Callable[..., None]) -> None:
    """Read time's command word without running either the wrapper or the command."""
    sys.path.insert(0, HOOKS)
    try:
        shell: Any = importlib.import_module("guard.shell")
    finally:
        sys.path.remove(HOOKS)
    for command, expected in (
        ("time -p echo ok", ["echo", "ok"]),
        ("/usr/bin/time -f '%e seconds' echo ok", ["echo", "ok"]),
        ("env time --out /dev/null --fo=%e echo ok", ["echo", "ok"]),
        ("time -vo /dev/null -f%e echo ok", ["echo", "ok"]),
        ("/usr/bin/time -lo/dev/null echo ok", ["echo", "ok"]),
        ("/usr/bin/time -f -- -- echo -o", ["echo", "-o"]),
        ("time --unknown value echo ok", ["time", "--unknown", "value", "echo", "ok"]),
    ):
        got = shell.commands(shell.lex(command))
        report(ok=got == [expected], line=f"exp {[expected]} got {got}  [time     ]  {command!r}")


def launcher_cases(report: Callable[..., None]) -> None:
    """The launcher check of Claude Code's table, run as the frontend runs the guard, and the check
    itself in this process with an explicit platform, so that its answers on macOS are tested on
    every platform. A `Bash` call of `true` and a `Read` call, a tool that no entry of the table
    names, each pass by the corpus, and a payload that the table cannot read is refused with the
    launcher's reason, which the check gives before the payload is read; each subprocess case sets
    `CLAUDE_CODE_ENTRYPOINT` and `CLAUDE_CONFIG_DIR` or removes them. The Code tab and a session
    that `claudex` starts are the two exceptions of Claude Code."""
    fixture_dir = pathlib.Path(FIXTURE.name)
    opened = launcher_home(fixture_dir / "launcher-open")
    on = launcher_home(fixture_dir / "launcher-on", enabled=True)
    off = launcher_home(fixture_dir / "launcher-off", enabled=False)
    text_true = launcher_home(fixture_dir / "launcher-text", enabled="true")
    unread = launcher_home(fixture_dir / "launcher-unread", enabled=b"{")
    no_sandbox = launcher_home(fixture_dir / "launcher-empty", enabled=b"{}")
    not_utf8 = launcher_home(fixture_dir / "launcher-bytes", enabled=b'{"sandbox": {"enabled": true}} \xff')
    missing = launcher_home(fixture_dir / "launcher-none", ssh=False)
    plain = launcher_home(fixture_dir / "launcher-file", ssh=False)
    pathlib.Path(FIXTURE.name, "launcher-file", ".ssh").write_text("", encoding="utf-8")
    bash = json.dumps({"tool_name": "Bash", "tool_input": {"command": "true"}, "cwd": CWD}).encode("utf-8")
    read = json.dumps({"tool_name": "Read", "tool_input": {"file_path": CWD + "probe.py"}, "cwd": CWD})
    desktop = "claude-desktop"
    desktop_3p = "claude-desktop-3p"
    corpus_pass = ("pass", "")
    for label, home, entry, data, on_mac, elsewhere in (
        ("a readable .ssh: Bash", opened, None, bash, ("deny", LAUNCHER_OUTSIDE), corpus_pass),
        (
            "a readable .ssh: Read, a tool with no entry",
            opened,
            None,
            read.encode("utf-8"),
            ("deny", LAUNCHER_OUTSIDE),
            corpus_pass,
        ),
        (
            "a readable .ssh: a payload that the table cannot read",
            opened,
            None,
            b"not json",
            ("deny", LAUNCHER_OUTSIDE),
            ("deny", "cannot read"),
        ),
        ("no .ssh: Bash", missing, None, bash, ("deny", LAUNCHER_UNKNOWN), corpus_pass),
        ("the Code tab, sandbox.enabled true: Bash", on, desktop, bash, corpus_pass, corpus_pass),
        ("the Code tab (3p), sandbox.enabled true: Bash", on, desktop_3p, bash, corpus_pass, corpus_pass),
        (
            "the Code tab (3p), sandbox.enabled true: Read",
            on,
            desktop_3p,
            read.encode("utf-8"),
            corpus_pass,
            corpus_pass,
        ),
        (
            "the Code tab, sandbox.enabled false: Bash",
            off,
            desktop,
            bash,
            ("deny", LAUNCHER_OUTSIDE),
            corpus_pass,
        ),
        (
            "the Code tab (3p), sandbox.enabled false: Bash",
            off,
            desktop_3p,
            bash,
            ("deny", LAUNCHER_OUTSIDE),
            corpus_pass,
        ),
        (
            "the Code tab, no settings file: Bash",
            opened,
            desktop,
            bash,
            ("deny", LAUNCHER_OUTSIDE),
            corpus_pass,
        ),
        (
            "the Code tab (3p), no settings file: Bash",
            opened,
            desktop_3p,
            bash,
            ("deny", LAUNCHER_OUTSIDE),
            corpus_pass,
        ),
        ("the CLI, sandbox.enabled true: Bash", on, "cli", bash, ("deny", LAUNCHER_OUTSIDE), corpus_pass),
    ):
        env = {k: v for k, v in ENV.items() if k not in LAUNCHER_ENV} | {"HOME": home}
        if entry is not None:
            env["CLAUDE_CODE_ENTRYPOINT"] = entry
        expected, reason = on_mac if MAC else elsewhere
        got, output = guard_run(data, env=env)
        report(
            ok=got == expected and reason in output,
            line=f"exp {expected} got {got}  [launcher ]  {label}: {output[:70]!r}",
        )
    # A session that `claudex` starts: Claude Code's own sandbox, with `CLAUDE_CONFIG_DIR` at
    # `<home>/.config/claudex`. Each home has a readable `.ssh`, and each case sets one of
    # `CLAUDE_CONFIG_DIR` and `CLAUDE_CODE_ENTRYPOINT` and removes the other: a claudex case has no
    # Code-tab settings, and the Code-tab case, a config of None, no claudex directory. A settings file
    # that is a FIFO is refused at once, not after the time limit. A refusal names both ways in.
    cx_on = launcher_home(fixture_dir / "launcher-cx-on")
    cx_dir = claudex_home(cx_on, enabled=True)
    cx_other = claudex_home(cx_on, enabled=True, directory=".config/other")
    cx_off_home = launcher_home(fixture_dir / "launcher-cx-off")
    cx_text_home = launcher_home(fixture_dir / "launcher-cx-text")
    cx_none_home = launcher_home(fixture_dir / "launcher-cx-none")
    cx_bad_home = launcher_home(fixture_dir / "launcher-cx-bad")
    cx_fifo_home = launcher_home(fixture_dir / "launcher-cx-fifo")
    tab_fifo = launcher_home(fixture_dir / "launcher-tab-fifo", enabled=FIFO)
    cx_link = fixture_dir / "launcher-cx-link"
    cx_link.symlink_to(cx_dir[1:], target_is_directory=True)
    # The guard runs in FIXTURE, so this relative path names the claudex directory of `cx_on` there.
    cx_relative = "launcher-cx-on/.config/claudex"
    passed: tuple[str, tuple[str, ...]] = ("pass", ())
    refused: tuple[str, tuple[str, ...]] = ("deny", ("`agentbox claude`", "`claudex`"))
    for label, home, config, on_mac in (
        ("claudex, sandbox.enabled true", cx_on, cx_dir, passed),
        ("claudex spelt with one leading slash", cx_on, cx_dir[1:], passed),
        ("claudex through a link", cx_on, "/" + str(cx_link), passed),
        ("claudex, sandbox.enabled false", cx_off_home, claudex_home(cx_off_home, enabled=False), refused),
        (
            'claudex, sandbox.enabled "true"',
            cx_text_home,
            claudex_home(cx_text_home, enabled="true"),
            refused,
        ),
        ("claudex, no settings file", cx_none_home, claudex_home(cx_none_home), refused),
        ("claudex, settings that are no JSON", cx_bad_home, claudex_home(cx_bad_home, enabled=b"{"), refused),
        (
            "claudex, settings that are a FIFO",
            cx_fifo_home,
            claudex_home(cx_fifo_home, enabled=FIFO),
            refused,
        ),
        ("CLAUDE_CONFIG_DIR at another directory", cx_on, cx_other, refused),
        ("CLAUDE_CONFIG_DIR relative", cx_on, cx_relative, refused),
        ("the Code tab, settings that are a FIFO", tab_fifo, None, refused),
    ):
        env = {k: v for k, v in ENV.items() if k not in LAUNCHER_ENV} | {"HOME": home}
        if config is None:
            env["CLAUDE_CODE_ENTRYPOINT"] = desktop
        else:
            env["CLAUDE_CONFIG_DIR"] = config
        expected, texts = on_mac if MAC else passed
        for tool, data in (("Bash", bash), ("Read", read.encode("utf-8"))):
            got, output = guard_run(data, env=env)
            report(
                ok=got == expected and all(t in output for t in texts),
                line=f"exp {expected} got {got}  [launcher ]  {label}: {tool}: {output[:70]!r}",
            )
    sys.path.insert(0, HOOKS)
    try:
        launcher: Any = importlib.import_module("guard.launcher")
    except ImportError as e:
        report(ok=False, line=f"exp the module got {type(e).__name__}  [launcher ]  guard.launcher: {e}")
        return
    finally:
        sys.path.remove(HOOKS)
    for frontend, home, environ, platform, want, text in (
        ("claude", opened, {}, "linux", "pass", ""),
        ("claude", opened, {}, "darwin", "deny", LAUNCHER_OUTSIDE),
        ("claude", HOME, {}, "darwin", "pass", ""),
        ("claude", missing, {}, "darwin", "deny", LAUNCHER_UNKNOWN + " this Claude Code session"),
        ("claude", plain, {}, "darwin", "deny", "NotADirectoryError"),
        ("claude", on, {"CLAUDE_CODE_ENTRYPOINT": desktop}, "darwin", "pass", ""),
        ("claude", off, {"CLAUDE_CODE_ENTRYPOINT": desktop}, "darwin", "deny", LAUNCHER_OUTSIDE),
        ("claude", text_true, {"CLAUDE_CODE_ENTRYPOINT": desktop}, "darwin", "deny", LAUNCHER_OUTSIDE),
        ("claude", unread, {"CLAUDE_CODE_ENTRYPOINT": desktop}, "darwin", "deny", LAUNCHER_OUTSIDE),
        ("claude", no_sandbox, {"CLAUDE_CODE_ENTRYPOINT": desktop}, "darwin", "deny", LAUNCHER_OUTSIDE),
        ("claude", not_utf8, {"CLAUDE_CODE_ENTRYPOINT": desktop}, "darwin", "deny", LAUNCHER_OUTSIDE),
        ("claude", opened, {"CLAUDE_CODE_ENTRYPOINT": desktop}, "darwin", "deny", LAUNCHER_OUTSIDE),
        ("claude", on, {"CLAUDE_CODE_ENTRYPOINT": desktop_3p}, "darwin", "pass", ""),
        ("claude", off, {"CLAUDE_CODE_ENTRYPOINT": desktop_3p}, "darwin", "deny", LAUNCHER_OUTSIDE),
        ("claude", opened, {"CLAUDE_CODE_ENTRYPOINT": desktop_3p}, "darwin", "deny", LAUNCHER_OUTSIDE),
        ("claude", on, {"CLAUDE_CODE_ENTRYPOINT": "cli"}, "darwin", "deny", LAUNCHER_OUTSIDE),
        ("claude", on, {"CLAUDE_CODE_ENTRYPOINT": desktop + "-other"}, "darwin", "deny", LAUNCHER_OUTSIDE),
        (
            "claude",
            on,
            {"CLAUDE_CODE_ENTRYPOINT": desktop_3p + "-extra"},
            "darwin",
            "deny",
            LAUNCHER_OUTSIDE,
        ),
        ("opencode", on, {"CLAUDE_CODE_ENTRYPOINT": desktop}, "darwin", "deny", "this OpenCode session"),
        ("opencode", on, {"CLAUDE_CODE_ENTRYPOINT": desktop_3p}, "darwin", "deny", "this OpenCode session"),
        ("omp", on, {"CLAUDE_CODE_ENTRYPOINT": desktop}, "darwin", "deny", "agentbox omp"),
        ("omp", on, {"CLAUDE_CODE_ENTRYPOINT": desktop_3p}, "darwin", "deny", "agentbox omp"),
    ):
        verdict = launcher.outside(frontend, home, environ, platform)
        settings = pathlib.Path(home, ".claude", "settings.json")
        shown = repr(settings.read_bytes()) if settings.exists() else "no settings"
        report(
            ok=verdict.decision == want and text in verdict.reason,
            line=f"exp {want} got {verdict.decision}  [launcher ]  outside({frontend!r}, {home[-22:]!r}, "
            f"{environ}, {platform!r}) with {shown}: {verdict.reason[:60]!r}",
        )
    # The claudex exception in this process: only for Claude Code, only with an absolute
    # `CLAUDE_CONFIG_DIR` that resolves to `<home>/.config/claudex`, and only with `sandbox.enabled`
    # the boolean `true` there. A refusal of Claude Code names `claudex` and its directory; one of
    # OpenCode and oh-my-pi names neither.
    here = pathlib.Path.cwd().resolve()
    cx_here = str(pathlib.Path(cx_dir).resolve().relative_to(here, walk_up=True))
    cx_empty_home = launcher_home(fixture_dir / "launcher-cx-empty")
    cx_list_home = launcher_home(fixture_dir / "launcher-cx-list")
    cx_bytes_home = launcher_home(fixture_dir / "launcher-cx-bytes")
    cx_bytes = claudex_home(cx_bytes_home, enabled=b'{"sandbox": {"enabled": true}} \xff')
    for frontend, home, config, want in (
        ("claude", cx_empty_home, claudex_home(cx_empty_home, enabled=b"{}"), "deny"),
        ("claude", cx_list_home, claudex_home(cx_list_home, enabled=b'{"sandbox": [true]}'), "deny"),
        ("claude", cx_bytes_home, cx_bytes, "deny"),
        ("claude", cx_on, cx_dir, "pass"),
        ("claude", cx_on, cx_dir[1:], "pass"),
        ("claude", cx_on, "/" + str(cx_link), "pass"),
        ("claude", cx_on, cx_dir + "/", "pass"),
        ("claude", cx_off_home, cx_off_home + "/.config/claudex", "deny"),
        ("claude", cx_text_home, cx_text_home + "/.config/claudex", "deny"),
        ("claude", cx_none_home, cx_none_home + "/.config/claudex", "deny"),
        ("claude", cx_bad_home, cx_bad_home + "/.config/claudex", "deny"),
        ("claude", cx_on, cx_other, "deny"),
        ("claude", cx_on, cx_dir + "/../other", "deny"),
        ("claude", cx_on, cx_here, "deny"),
        ("claude", cx_on, "", "deny"),
        ("opencode", cx_on, cx_dir, "deny"),
        ("omp", cx_on, cx_dir, "deny"),
    ):
        environ = {"CLAUDE_CONFIG_DIR": config}
        verdict = launcher.outside(frontend, home, environ, "darwin")
        # A refusal asks for `agentbox <frontend>`, a refusal of Claude Code for `claudex` too, and it
        # names `claudex` and `~/.config/claudex` exactly when it refuses Claude Code.
        ways = "`agentbox claude`,\nor with `claudex`" if frontend == "claude" else f"`agentbox {frontend}`."
        named = want == "pass" or ways in verdict.reason
        claudex_named = frontend == "claude" and want == "deny"
        report(
            ok=verdict.decision == want
            and named
            and ("`claudex`" in verdict.reason) == claudex_named
            and ("`~/.config/claudex`" in verdict.reason) == claudex_named,
            line=f"exp {want} got {verdict.decision}  [launcher ]  outside({frontend!r}, {home[-22:]!r}, "
            f"{environ}, 'darwin'): {verdict.reason[:60]!r}",
        )
    # The listing comes before the claudex exception: a claudex session whose `.ssh` is missing or a
    # file is refused because the guard cannot tell, and one whose `.ssh` it cannot list passes.
    cx_no_ssh = launcher_home(fixture_dir / "launcher-cx-nossh", ssh=False)
    cx_ssh_file = launcher_home(fixture_dir / "launcher-cx-sshfile", ssh=False)
    pathlib.Path(FIXTURE.name, "launcher-cx-sshfile", ".ssh").write_text("", encoding="utf-8")
    cx_closed = launcher_home(fixture_dir / "launcher-cx-closed", ssh=False)
    closed_ssh(cx_closed[1:])
    for home, want, text in (
        (cx_no_ssh, "deny", LAUNCHER_UNKNOWN + " this Claude Code session"),
        (cx_ssh_file, "deny", LAUNCHER_UNKNOWN + " this Claude Code session"),
        (cx_closed, "pass", ""),
    ):
        environ = {"CLAUDE_CONFIG_DIR": claudex_home(home, enabled=True)}
        verdict = launcher.outside("claude", home, environ, "darwin")
        report(
            ok=verdict.decision == want and text in verdict.reason,
            line=f"exp {want} got {verdict.decision}  [launcher ]  outside('claude', {home[-22:]!r}, "
            f"{environ}, 'darwin') with sandbox.enabled true: {verdict.reason[:60]!r}",
        )


def mib_cases():
    """The guard on commands of 1 MiB and on one byte more, a group of its own, so that its run time
    is a part's own and not a share of the corpus's: (number of cases, number wrong)."""
    wrong = 0
    total = 0

    def report(*, ok: bool, line: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'} {line}")

    for size, expected in ((MIB, "pass"), (MIB + 1, "deny")):
        payload = {"tool_name": "Bash", "tool_input": {"command": "echo " + "a" * (size - 5)}, "cwd": CWD}
        got, output = guard_run(json.dumps(payload).encode("utf-8"))
        ok = got == expected and (expected == "pass" or "more than" in output)
        report(ok=ok, line=f"exp {expected} got {got}  [guard    ]  a command of {size} bytes")
    # Commands of 1 MiB whose words each check walks: a chain of `cd`, through a link too, one `cd`
    # word of many names, a repeated `cd` to a deep directory, many operands of a recursive `rm`, four
    # readings, loop words with no `do` or `done`, many distinct writes that git ignores. The
    # guard's decision decides each case, and its line gives the seconds; the counted cases below
    # bound the work of several of them.
    four = "; git status > /dev/null; rm -rf x; echo x > y.log ';' \\\n"
    # Half a MiB of leading assignments, which each check of a `git` call of the part can read.
    assigned = "X=1 " * (MIB // 8)

    def leading(unit: str, tail: str) -> tuple[str, str]:
        command, shape = mib_command(unit, tail, assigned)
        return command, shape.replace(repr(assigned), f"{len(assigned) // len('X=1 ')} x 'X=1 '")

    # Commands of 1 MiB whose operands and `git init` targets a check resolves many times: the same or
    # distinct operands of a recursive `rm` below a directory ten names deep, operands in distinct
    # directories below it and below an absolute directory 40 names deep, and a `git init` from a
    # working directory in no work tree, whose work tree
    # check climbs to `/`; in one and in four readings. The flag marks a command whose steps are bound.
    ten = pathlib.PurePosixPath(*(f"d{i}" for i in range(1, 11)))
    distinct, same, below = (str(ten / name) + " " for name in ("x{}", "x", "x{}/y"))
    # The absolute directory is resolved, so that no link on its path (`/tmp` on macOS) settles its
    # walks into one.
    absolute = str(pathlib.PurePosixPath(pathlib.Path(DEEP).resolve(), "x{}", "y")) + " "
    resolved = (
        (LOGS, False, mib_command(distinct, "x", "rm -rf ")),
        (LOGS, False, mib_command(distinct, "x ';' \\\n", "rm -rf ")),
        (LOGS, False, mib_command(same, "x ';' \\\n", "rm -rf ")),
        (LOGS, False, mib_command(below, "x", "rm -rf ")),
        (LOGS, False, mib_command(absolute, "x", "rm -rf ")),
        (OUTSIDE, True, mib_command("git init x; ", "git status")),
        (OUTSIDE, True, mib_command("git init x; ", "git status ';' \\\n")),
    )
    for cwd, (command, shape), expected in (
        *((cwd, made, "pass") for cwd, _, made in resolved),
        (CWD, mib_command("cd a; ", "echo x > /tmp/x"), "pass"),
        (CWD, mib_command("cd a && git status; ", "true"), "pass"),
        (CWD, mib_command("cd a; ", "git add -A; rm x"), "deny"),
        (CWD, mib_command("cd ../a; ", "rm -rf x"), "deny"),
        # Each `cd a` can fail, so the `rm` can run in more directories than the rm check follows.
        (SCRATCH, mib_command("cd a; rm -rf x; ", "true"), "ask"),
        (SCRATCH, mib_command("cd a; echo x > f.txt; ", "true"), "pass"),
        # The rm check reads each substitution body in each directory where it can run, to a bound of
        # bytes for the call (BODY_BYTES), and asks past it; a body that refuses still refuses.
        (WT, mib_command('echo "$(echo $(rm -rf o{0} p{0} q{0}))"; ', "true", "cd a; cd b; "), "ask"),
        (CWD, mib_command('echo "$(rm -rf x{})"; ', "true"), "deny"),
        (WT, mib_command("sh -c 'echo \"$(rm -rf x{})\"'; ", "true"), "ask"),
        (CWD, mib_command("cd a; git status; ", "git init x"), "deny"),
        (CWD, mib_command(f"cd {LINK}; cd ..; ", "rm -rf ."), "deny"),
        # The push-delete check reads the refspecs of every `git` call of one part in one pass.
        (CWD, mib_command("git $x a: ", "true"), "ask"),
        (CWD, mib_command("git $x a: ", "git push o :x"), "ask"),
        # The git checks and the sandbox check read the leading assignments of a part once.
        (CWD, leading("git -C $x a: ", "true"), "pass"),
        (CWD, leading("git -C $x a: ", "git push o :x"), "ask"),
        # The rm check compares two directories of a chain of `cd` into distinct names from their
        # last names up, and the git checks join the moves of a chain of `pushd` once.
        (WT, mib_command("cd d{}; ", "rm -rf a"), "ask"),
        (WT, mib_command("pushd d{}; ", "rm -rf a"), "ask"),
        (CWD, mib_command("while git ", "x"), "pass"),
        (CWD, mib_command("for do ", "git status"), "pass"),
        (CWD, mib_command("echo x > __pycache__/a{}.log; ", "true"), "pass"),
        (WT, mib_command("rm -rf x ", ".."), "deny"),
        (WT, mib_command("rm -rf x ", ".. ';' \\\n"), "deny"),
        (LOGS, mib_command("a/../", four, "cd "), "pass"),
        (LOGS, mib_command(f"cd {DEEP}; ", "git status > /dev/null; rm -rf x; echo x > y.log"), "pass"),
        (DEEP, mib_command("echo x > f{}.log; ", "true"), "pass"),
    ):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}
        start = time.monotonic()
        got, _ = guard_run(json.dumps(payload).encode("utf-8"), limit=MIB_HANG)
        took = time.monotonic() - start
        report(
            ok=got == expected, line=f"exp {expected} got {got}  [guard    ]  {shape}, 1 MiB: {took:.1f} s"
        )
    # The work per payload: each check and each reading takes a walk of a `cd` word from the memo of
    # `paths.py`, an absolute word is walked once whatever the start, and a walk reads each name once
    # from each directory, so a payload reads each distinct name of its `cd` words at most once in each
    # of the two modes from each start; and the writes of a command ask git once per work tree. The
    # third command reads each `d<i>` from two starts in the `real` mode: from the directory of the
    # chain of `cd`, and from the call's working directory, against which the sandbox check tests each
    # `cd`; and the work tree check walks each `cd` to the deep directory from a new start.
    # The first command's walks step once per name of its `cd` word in each mode, however many checks
    # and readings take them.
    # The third command's `cd`s can fail, so its `rm` can run in more directories than the rm check
    # follows, and it asks.
    for cwd, starts, stepped, expected, (command, shape) in (
        (LOGS, 2, True, "pass", mib_command("d{}/../", four, "cd ")),
        (LOGS, 2, False, "pass", mib_command("a/../", four, "cd ")),
        (LOGS, 3, False, "ask", mib_command(f"cd d{{}}; cd {DEEP}; ", four.removeprefix("; "))),
    ):
        words = re.findall(r"(?:^|; )cd (\S+)", command)
        names = len({name for word in words for name in word.split("/") if name not in ("", "..")})
        got, stats, spawns, steps = guard_counted(
            json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}).encode("utf-8")
        )
        bound = f"at most {starts} x {names} + {WALK_READS} reads" + (" and steps" if stepped else "")
        ok = got == expected and 0 <= stats <= starts * names + WALK_READS
        report(
            ok=ok and (not stepped or 0 <= steps <= starts * names + WALK_READS),
            line=f"exp {expected}, {bound} got {got}, {stats} reads, {steps} steps  [guard    ]  {shape}",
        )
    # The commands that resolve an operand or a `git init` target many times read each (directory,
    # name) once in each mode: at most two reads for each distinct name of the command. A `git init`
    # climbs from each directory once, so its steps are bound too.
    for cwd, stepped, (command, shape) in resolved:
        names = len({name for name in re.split(r"[ /;]+", command) if name not in ("", "..")})
        got, stats, spawns, steps = guard_counted(
            json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}).encode("utf-8")
        )
        bound = f"at most 2 x {names} + {WALK_READS} reads" + (" and steps" if stepped else "")
        ok = got == "pass" and 0 <= stats <= 2 * names + WALK_READS
        report(
            ok=ok and (not stepped or 0 <= steps <= 2 * names + WALK_READS),
            line=f"exp pass, {bound} got {got}, {stats} reads, {steps} steps  [guard    ]  {shape}",
        )
    command, shape = mib_command("echo x > __pycache__/a{}.log; ", "true")
    got, stats, spawns, steps = guard_counted(
        json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": CWD}).encode("utf-8")
    )
    report(
        ok=got == "pass" and 0 <= spawns <= 2,
        line=f"exp pass, at most 2 git spawns got {got}, {spawns}  [guard    ]  {shape}",
    )
    # `Place.same` reads the names of two paths from the last one up; it agrees with a comparison
    # of their texts on each pair of: a path in both modes, a directory 40 names above it and a
    # missing child, the two anchors of the plain mode and a path below each, a link and the path it
    # resolves to, and paths of a thousand names below a directory, each built twice by
    # `Place.joined`, which gives a new `Place` on each call, that differ in the last name or in one
    # name past `head`.
    sys.path.insert(0, HOOKS)
    try:
        paths: Any = importlib.import_module("guard.paths")
    finally:
        sys.path.remove(HOOKS)

    def joined(names: list[str]) -> Any:
        found = paths.place(LOGS, "real")
        for name in names:
            found = found.joined(name)
        return found

    thousand = [f"d{i}" for i in range(1000)]
    places = [
        *(paths.place(path, mode) for path in (DEEP, DEEP + "/x", LOGS) for mode in ("real", "plain")),
        *(paths.place(path, "plain") for path in ("/", "//", "/a", "//a")),
        paths.place(LINK, "real"),
        paths.place(str(pathlib.Path(LINK).resolve()), "real"),
        *(
            joined(names)
            for names in (thousand, thousand, [*thousand[:-1], "y"], [*thousand[:500], "e", *thousand[501:]])
        ),
        *(joined(["x"]) for _ in range(2)),
    ]
    pairs = [(one, other) for one in places for other in places]
    texts = [
        one.size == other.size and one.head == other.head and one.text() == other.text()
        for one, other in pairs
    ]
    differing = [
        f"{one.text()[-40:]!r} {other.text()[-40:]!r}"
        for (one, other), expected in zip(pairs, texts, strict=True)
        if one.same(other) != expected
    ]
    distinct_objects = sum(
        expected and one is not other for (one, other), expected in zip(pairs, texts, strict=True)
    )
    report(
        ok=not differing and distinct_objects > 0,
        line=f"exp 0 differences, some equal pairs of two objects got {len(differing)} {differing[:3]}, "
        f"{distinct_objects} such pairs of {len(pairs)}  [Place    ]  same against the texts",
    )
    return total, wrong


def startup_source_cases(report: Callable[..., None]) -> None:
    """Check startup source resolution without running a shell or reading real startup files."""
    path_list = importlib.import_module("guard.path_list")
    startup = "/fixture/startup"
    for argument, expected_path, inner, expected_dots in (
        ('"/fixture/shell options"', "/fixture/shell options", "shopt -s dotglob\n", True),
        (r"/fixture/shell\ options; true", "/fixture/shell options", "export X=1\n", False),
        ('"$HOME/shell options"', "/fixture/shell options", "export X=1\n", False),
        ('"/fixture/shell options', None, "", True),
    ):
        files = {startup: f"source {argument}\n", "/fixture/.zshenv": ""}
        if expected_path is not None:
            files[expected_path] = inner
        with (
            mock.patch.dict(os.environ, {"BASH_ENV": startup}, clear=True),
            mock.patch.multiple(path_list, HOME="/fixture", ZSHENV=()),
            mock.patch.object(path_list.paths, "startup_text", side_effect=files.get) as read,
        ):
            dots = path_list.startup_dots.__wrapped__()
        targets = [
            call.args[0] for call in read.call_args_list if call.args[0] not in (startup, "/fixture/.zshenv")
        ]
        report(
            ok=dots == expected_dots and targets == ([] if expected_path is None else [expected_path]),
            line=f"exp {expected_path!r}, dots={expected_dots} got {targets!r}, dots={dots}  [startup  ]",
        )


def fsmonitor_ignore_cases(report: Callable[..., None]) -> None:
    """`git check-ignore` probes disable `core.fsmonitor` before `-C`."""
    sys.path.insert(0, HOOKS)
    try:
        write_guard: Any = importlib.import_module("guard.no_shell_file_write")
    finally:
        sys.path.remove(HOOKS)
    seen: list[list[str]] = []

    def fake_run(args: list[str], **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        seen.append(args)
        return subprocess.CompletedProcess(args, 0, stdout=b"a.log\0", stderr=b"")

    with (
        mock.patch.object(write_guard.shutil, "which", return_value="/usr/bin/git"),
        mock.patch.object(write_guard.subprocess, "run", side_effect=fake_run),
    ):
        alone = write_guard.ignored_alone("/repo", "a.log")
        batch = write_guard.asked_together("/repo", {"/repo/a.log": b"a.log"})
    expected = [
        ["/usr/bin/git", "-c", "core.fsmonitor=false", "-C", "/repo", "check-ignore", "-q", "a.log"],
        ["/usr/bin/git", "-c", "core.fsmonitor=false", "-C", "/repo", "check-ignore", "--stdin", "-z"],
    ]
    report(
        ok=alone is True and batch == {"/repo/a.log": True} and seen == expected,
        line=f"exp {expected} got {seen}  [fsmonitor]  git check-ignore disables core.fsmonitor",
    )


def surrogate_cases(report: Callable[..., None]) -> None:
    """Reject lone UTF-16 surrogates cleanly in Claude payloads, ANSI-C escapes and path lookups."""
    sys.path.insert(0, HOOKS)
    try:
        guard_pkg: Any = importlib.import_module("guard")
        claude: Any = importlib.import_module("guard.frontends.claude")
        paths: Any = importlib.import_module("guard.paths")
        shell: Any = importlib.import_module("guard.shell")
    finally:
        sys.path.remove(HOOKS)
    raw = (
        b'{"tool_name":"Bash","hook_event_name":"PreToolUse","cwd":"/",'
        b'"tool_input":{"command":"echo \\ud800"}}'
    )
    raised = ""
    try:
        with mock.patch.object(claude.launcher, "outside", return_value=claude.PASS):
            claude.decide(raw)
    except guard_pkg.HarnessError:
        raised = "HarnessError"
    except UnicodeEncodeError as exc:
        raised = type(exc).__name__
    report(
        ok=raised == "HarnessError",
        line=f"exp HarnessError got {raised or 'none'}  [surrogate]  claude.decide on lone surrogate",
    )
    got, output = guard_run(raw)
    report(
        ok=got == "deny" and "UTF-8" in output,
        line=f"exp deny got {got}  [surrogate]  guard CLI on lone surrogate: {output[:60]!r}",
    )
    for text, letter, dialect, expected in (
        ("d800", "u", "bash", ("\\u", 0)),
        ("dfff", "u", "bash", ("\\u", 0)),
        ("0000d800", "U", "zsh", ("\\U", 0)),
        ("d7ff", "u", "bash", ("\ud7ff", 4)),
        ("e000", "u", "bash", ("\ue000", 4)),
        ("110000", "U", "bash", ("\\U", 0)),
    ):
        found = shell.code_point(text, 0, letter, dialect)
        report(
            ok=found == expected,
            line=f"exp {expected!r} got {found!r}  [surrogate]  code_point({text!r}, {letter!r})",
        )
    bad = "/\ud800"
    for label, call_fn, expected in (
        ("place", lambda: isinstance(paths.place(bad, "real"), paths.Place), True),
        ("through", lambda: isinstance(paths.through(bad), paths.Place), True),
        ("regular_text", lambda: paths.regular_text(bad), None),
        ("regular_prefix", lambda: paths.regular_prefix(bad), ""),
        ("startup_text", lambda: paths.startup_text(bad), None),
        ("is_directory", lambda: paths.is_directory(bad), False),
        ("names_file", lambda: paths.names_file(bad), False),
        ("identity", lambda: paths.identity(bad), None),
        ("modified", lambda: paths.modified(bad), None),
        ("link_target", lambda: paths.link_target(bad), None),
        ("typed_entries", lambda: paths.typed_entries(bad, 10), None),
    ):
        try:
            value = call_fn()
            ok = value == expected
        except (OSError, ValueError) as exc:
            value = type(exc).__name__
            ok = False
        report(ok=ok, line=f"exp {expected!r} got {value!r}  [surrogate]  paths.{label} on lone surrogate")
    for label, call_fn in (
        ("contents", lambda: paths.contents(bad)),
        ("entries", lambda: paths.entries(bad)),
        ("physical_path", lambda: paths.physical_path(bad)),
        ("physical_path(allow_missing)", lambda: paths.physical_path(bad, allow_missing=True)),
    ):
        exc_name = ""
        try:
            call_fn()
        except OSError:
            exc_name = "OSError"
        except ValueError as exc:
            exc_name = type(exc).__name__
        report(
            ok=exc_name == "OSError",
            line=f"exp OSError got {exc_name or 'none'}  [surrogate]  paths.{label} on lone surrogate",
        )


def segment_budget_cases(path_list: Any, report: Callable[..., None]) -> None:
    """Verify segments() enforces SEGMENT_TEXT_LIMIT and ruled() fails closed past it."""
    seg_limit = path_list.SEGMENT_TEXT_LIMIT
    at_limit_text = "'" + "a" * (seg_limit - 2) + "'"
    over_limit_text = "'" + "a" * (seg_limit - 1) + "'"
    half_chunk = "'" + "a" * (seg_limit // 2) + "'"
    try:
        at_limit_ok = path_list.segments(at_limit_text) == [at_limit_text]
    except path_list.TooLargeError:
        at_limit_ok = False
    report(ok=at_limit_ok, line=f"exp True got {at_limit_ok}  [path_list]  segments exact budget boundary")
    for label, text in (
        ("segments 4000-deep budget", "(" * 4000 + "true" + ")" * 4000),
        ("segments over budget by 1", over_limit_text),
        ("segments over budget across separator", f"{half_chunk};{half_chunk}"),
    ):
        exc_name = ""
        try:
            path_list.segments(text)
        except path_list.TooLargeError:
            exc_name = "TooLargeError"
        report(
            ok=exc_name == "TooLargeError",
            line=f"exp TooLargeError got {exc_name or 'none'}  [path_list]  {label}",
        )
    rules_path = pathlib.Path(FIXTURE.name, "segment-budget-rules.json")
    rules_path.write_text(
        json.dumps({"deny": [], "edit": [], "ask": [], "bash_deny": ["rm *"], "bash_ask": []}),
        encoding="utf-8",
    )
    try:
        ruled_deep = path_list.ruled("(" * 4000 + "true" + ")" * 4000, str(rules_path)).decision
    except path_list.TooLargeError:
        ruled_deep = "TooLargeError"
    report(
        ok=ruled_deep == "deny",
        line=f"exp deny got {ruled_deep}  [path_list]  ruled fails closed past segment budget",
    )


def path_list_fold_cases(path_list: Any, contract: Any, report: Callable[..., None]) -> None:
    """Verify ASCII and Unicode bracket and literal case-folding across overlaps, steps, and matchers."""
    for path_glob, rule_glob, free, expected in (
        ("/[Z-f]", "/a", True, True),
        ("/[Z-f]", "/z", True, True),
        ("/[Z-f]", "/_", True, True),
        ("/[Z-f]", "/f", True, True),
        ("/[Z-f]", "/A", True, True),
        ("/[Z-f]", "/Z", True, True),
        ("/[Z-f]", "/g", True, False),
        ("/[Z-f]", "/y", True, False),
        ("/[Z-f]", "/Y", True, False),
        ("/[Z-f]env", "/aenv", False, True),
        ("/Dir/[Z-f]X", "/dir/ax", False, True),
        ("/[A-Z]", "/m", True, True),
        ("/[A-Z]", "/_", True, False),
        ("/[z-f]", "/a", True, False),
        ("/[!Z-f]", "/a", True, True),
        ("/[!Z-f]", "/z", True, True),
        ("/[!Z-f]", "/g", True, True),
        ("/[!A-Z]", "/a", True, True),
        ("/[0-f]", "/5", True, True),
        ("/[\u00c0-\u00d6]", "/\u00e0", True, True),
        ("/[\u0391-\u03a9]", "/\u03c9", True, True),
        ("/[\u0391-\u03a9]", "/\u03b1", True, True),
        ("/[\u0391-\u03a9]", "/\u03c2", True, True),
        ("/[\x80-\u03a9]", "/\u03c9", True, True),
        ("/[\x80-\u03a9]", "/\u03b1", True, True),
        ("/[\x00-\u0391]", "/\u03b1", True, True),
        ("/[A-\u0391]", "/\u03b1", True, True),
        ("/[\u00c0-\u0391]", "/\u03b1", True, True),
        ("/[A-\u0386]", "/\u03ac", True, True),
        ("/[\u0340-\u0556]", "/\u0561", True, True),
        ("/[\\^@-\u0400]", "/\u0400", True, True),
        ("/[\u03b1-\u03c9]", "/\u03b1", True, True),
        ("/[\u0391-\u0391]", "/\u03b1", True, True),
        ("/[\u0391-\u0393]", "/\u03b4", True, False),
        ("/[\u0386-\u038c]", "/\u03b1", True, False),
        ("/[\u0100-\u0105]", "/\u0101", True, True),
        ("/[\u0100-\u0105]", "/\u0103", True, True),
        ("/[\u0100-\u0105]", "/\u0106", True, False),
        ("/\u0130*z", "/i\u0307z", True, True),
        ("/\u0130*z", "/iz", True, False),
        ("/\u0130*z", "/\u0307z", True, False),
        ("/\u0130?*", "/i\u0307x", True, True),
        ("/\u0130?*", "/ix", True, False),
        ("/[\u0130]*", "/i\u0307", True, True),
        ("/[\u0130-\u0130]*", "/i\u0307", True, True),
        ("/[A-\u0130]*", "/i\u0307", True, True),
        ("/a\u03a3*", "/a\u03c2", True, True),
        ("/a\u03a3*", "/a\u03c3", True, True),
        ("/a\u03a3*", "/a\u03c2", False, True),
        ("/[\u03a3]", "/\u03c2", True, True),
    ):
        got = path_list.overlaps(path_glob, rule_glob, free=free)
        report(
            ok=got is expected,
            line=f"exp {expected} got {got}  [path_list]  overlaps({path_glob!r}, {rule_glob!r})",
        )
    steps = path_list.glob_steps("[Z-f]")
    for sample, expected in (("a", True), ("z", True), ("_", True), ("g", False)):
        got = path_list.stepped(steps, sample)
        report(
            ok=got is expected,
            line=f"exp {expected} got {got}  [path_list]  glob_steps('[Z-f]') on {sample!r}",
        )
    for pattern, sample, expected in (
        ("", "", True),
        ("", "a", False),
        ("\u03a3", "\u03c2", True),
        ("\u03a3", "\u03c3", True),
        ("\u0130", "i\u0307", True),
        ("\u0130*", "i\u0307x", True),
        ("\u0130", "i", False),
        ("\u039f\u03a3", "\u03bf\u03c2", True),
        ("\u039f\u03a3", "\u03bf\u03c3", True),
        ("[\u0130]*", "i\u0307", True),
        ("[\u0130-\u0130]*", "i\u0307", True),
        ("[A-\u0130]*", "i\u0307", True),
        ("[\u03a3]", "\u03c2", True),
        ("[\u0391-\u03a9]", "\u03c2", True),
        ("[!\u0130]", "i", True),
        ("[!\u03a3]", "\u03c2", True),
    ):
        matcher = path_list.program_matcher(path_list.ProgramGlob(pattern, "glob", "name", (FIXTURE.name,)))
        got = matcher(sample)
        report(
            ok=got is expected,
            line=f"exp {expected} got {got}  [path_list]  program_matcher({pattern!r}) on {sample!r}",
        )
    for body, char, expected in (
        ("!\u0130", "i", True),
        ("!\u0130", "\u0307", True),
        ("!\u03a3", "\u03c2", True),
        ("!\u03a3", "\u03c3", True),
        ("!A-\u0130", "i", True),
        ("!\u0391-\u03a9", "\u03c2", True),
        ("!\u0391-\u03a9", "\u03c3", True),
        ("^\u0130", "i", True),
        ("!Z-f", "a", True),
        ("!Z-f", "g", True),
        ("[:lower:]", "z", True),
    ):
        got = path_list.bracket(body).admits(char)
        report(
            ok=got is expected,
            line=f"exp {expected} got {got}  [path_list]  bracket({body!r}).admits({char!r})",
        )
    rg_dir = pathlib.Path(FIXTURE.name, "rg-neg-bracket")
    (rg_dir / "secret").mkdir(parents=True, exist_ok=True)
    (rg_dir / "secret" / "z").write_text("x\n", encoding="utf-8")
    rg_deny = (
        ("**/secret/*", path_list.rule("**/secret/*"), path_list.literal_prefix("**/secret/*").lower()),
    )
    rg_refused = path_list.denied(
        contract.Call("shell", "rg --files -g '[!Z-f]' .", (), str(rg_dir), "main"), rg_deny
    )
    rg_decision = "pass" if rg_refused is None else "deny"
    report(
        ok=rg_decision == "deny",
        line=f"exp deny got {rg_decision}  [path_list]  rg --files -g '[!Z-f]' . on secret/z",
    )


def path_list_bracket_cases(path_list: Any, report: Callable[..., None]) -> None:
    """Verify unified bracket scanning, fail-closed negated brackets, and linear scaling."""
    bracket_end = getattr(path_list, "bracket_end", None)
    for text, start, stop_slash, expected in (
        ("[[:lower:]]", 0, True, 10),
        ("[[.ch.]]", 0, True, 7),
        ("[[=a=]]", 0, True, 6),
        ("[[.].]]", 0, True, 6),
        ("[!]]", 0, True, 3),
        ("[^]]", 0, True, 3),
        ("[]]", 0, True, 2),
        ("[]", 0, True, -1),
        ("[!]", 0, True, -1),
        ("[^]", 0, True, -1),
        ("[\\]]", 0, True, 3),
        ("[\\]e]", 0, True, 4),
        ("[\\]", 0, True, -1),
        ("[[]]", 0, True, 2),
        ("[a-]", 0, True, 3),
        ("[-a]", 0, True, 3),
        ("[a/b]", 0, True, -1),
        ("[a/b]", 0, False, 4),
        ("[\\/]", 0, True, -1),
        ("[[:a/b:]]", 0, True, -1),
        ("[\\[:lower:]]", 0, True, 10),
        ("abc", 0, True, -1),
        ("ab]", 0, True, -1),
        ("[a]", 5, True, -1),
    ):
        got = None if bracket_end is None else bracket_end(text, start, stop_slash=stop_slash)
        report(
            ok=got == expected,
            line=f"exp {expected} got {got}  [path_list]  bracket_end({text!r}, {start}, {stop_slash})",
        )
    for text, expected in (
        ("[[:lower:]]", ["[[:lower:]]"]),
        ("[[.ch.]]", ["[[.ch.]]"]),
        ("[[=a=]]", ["[[=a=]]"]),
        ("[!]]", ["[!]]"]),
        ("[^]]", ["[^]]"]),
        ("[]]", ["[]]"]),
        ("[\\]]", ["[\\]]"]),
        ("[\\]e]", ["[\\]e]"]),
        ("[[]]", ["[[]", "]"]),
        ("[a/b]", ["[", "a", "/", "b", "]"]),
        ("[[:a]/[[:lower:]]", ["[[:a]", "/", "[[:lower:]]"]),
        ("[[:a]/[[:b:]]", ["[[:a]", "/", "[[:b:]]"]),
    ):
        got = path_list.glob_tokens(text)
        report(
            ok=got == expected,
            line=f"exp {expected!r} got {got!r}  [path_list]  glob_tokens({text!r})",
        )
    shared_memo = path_list.BracketMemo()
    memo_text = "[[:a]/[[:lower:]]"
    memo_first = path_list.bracket_end(memo_text, 0, stop_slash=True, memo=shared_memo)
    memo_second = path_list.bracket_end(memo_text, 6, stop_slash=True, memo=shared_memo)
    report(
        ok=memo_first == 4 and memo_second == 16,
        line=f"exp (4, 16) got ({memo_first}, {memo_second})  [path_list]  BracketMemo resets posix at /",
    )
    esc_memo = path_list.BracketMemo()
    esc_first = path_list.bracket_end(".[e\\]nv", 1, escape=True, memo=esc_memo)
    esc_second = path_list.bracket_end(".[e\\]nv", 1, escape=False, memo=esc_memo)
    report(
        ok=esc_first == -1 and esc_second == 4,
        line=f"exp (-1, 4) got ({esc_first}, {esc_second})  [path_list]  BracketMemo resets on escape change",
    )
    for text, stop_slash, escape, expected in (
        ("[[:lower:]]", True, True, {0: 10, 1: 9}),
        ("[a/b][c]", True, True, {5: 7}),
        ("[a/b][c]", False, True, {0: 4, 5: 7}),
        (".[e\\]nv", True, True, {}),
        (".[e\\]nv", True, False, {1: 4}),
    ):
        got = path_list.bracket_closes(text, stop_slash=stop_slash, escape=escape)
        report(
            ok=got == expected,
            line=(
                f"exp {expected!r} got {got!r}  [path_list]  bracket_closes({text!r}, {stop_slash}, {escape})"
            ),
        )
    report(
        ok=path_list.bracket_end(".[e\\]nv", 1, escape=True) == -1
        and path_list.bracket_end(".[e\\]nv", 1, escape=False) == 4,
        line="exp (-1, 4)  [path_list]  bracket_end escape=True vs escape=False on '.[e\\\\]nv'",
    )
    report(
        ok=path_list.glob_tokens(".[!/]nv", stop_slash=False) == [".", "[!/]", "n", "v"]
        and path_list.stepped(path_list.glob_steps(".[!/]nv"), ".env")
        and not path_list.stepped(path_list.glob_steps(".[!/]nv"), ".foo")
        and path_list.stepped(path_list.glob_steps(".[a/e]nv"), ".env")
        and path_list.program_matcher(path_list.ProgramGlob(".[e\\]nv", "glob", "name", (".",)))(".env")
        and path_list.program_matcher(path_list.ProgramGlob(".[\\]e]nv", "glob", "name", (".",)))(".env")
        and not path_list.program_matcher(path_list.ProgramGlob(".[e\\]nv", "glob", "name", (".",)))(".foo"),
        line="exp True  [path_list]  glob_steps and program_matcher handle slash and backslash brackets",
    )
    max_seconds = 0.5
    for label, text, want_len in (
        ("20k open brackets", "[" * 20000, 20000),
        ("50k open brackets", "[" * 50000, 50000),
        ("2k unclosed posix", "[[:lower:]" * 2000, 4000),
        ("2k repeated posix open", "[[:a" * 2000 + ":]", 7998),
        ("20k repeated posix open", "[[:a" * 20000 + ":]", 79998),
    ):
        t0 = time.monotonic()
        toks = path_list.glob_tokens(text)
        elapsed = time.monotonic() - t0
        report(
            ok=len(toks) == want_len and elapsed < max_seconds,
            line=f"exp len={want_len}, <0.5s got len={len(toks)}, {elapsed:.3f}s  [path_list]  {label}",
        )
    t0 = time.monotonic()
    empty_closes = path_list.bracket_closes("[" * 20000)
    elapsed_closes = time.monotonic() - t0
    report(
        ok=empty_closes == {} and elapsed_closes < max_seconds,
        line=(
            f"exp {{}}, <0.5s got len={len(empty_closes)}, {elapsed_closes:.3f}s"
            "  [path_list]  bracket_closes 20k"
        ),
    )
    for item, expected in (
        ("[[:lower:]]#", "*"),
        ("[!]]#", "*"),
        ("[^]]#", "*"),
        ("[]]#", "*"),
        ("[\\]]#", "*"),
        ("[a/b]#", "[a/b*"),
        ("[a]##", "*"),
    ):
        got = path_list.repeated(item)
        report(
            ok=got == expected,
            line=f"exp {expected!r} got {got!r}  [path_list]  repeated({item!r})",
        )
    for path_glob, rule_glob, expected in (
        ("/[[:lower:]]", "/a", True),
        ("/[!]]x", "/ax", True),
        ("/[^]]x", "/ax", True),
        ("/[\\]e]x", "/ex", True),
        ("/[\\]e]x", "/ax", True),
        ("/[\\]e]x", "/ey", False),
        ("/[a/b]", "/[a/b]", True),
        ("/[a/b]", "/a", False),
        ("/.[e\\]nv", "**/.env", True),
        ("/.[e\\]a]nv", "**/.env", True),
        ("/.[e\\]a]nv", "**/.ea]nv", True),
        ("/.[\\]e]nv", "**/.env", True),
        ("/.[e\\]nv/.[\\]e]nv", "**/.env/.env", True),
    ):
        got = path_list.overlaps(path_glob, rule_glob, free=True)
        report(
            ok=got is expected,
            line=f"exp {expected} got {got}  [path_list]  overlaps({path_glob!r}, {rule_glob!r}, free=True)",
        )
    report(
        ok=path_list.overlaps("/.[e\\]nv", "**/.env", free=False) is True
        and path_list.overlaps("/.[a\\]bc", "**/.env", free=False) is False
        and path_list.repeated(".[e\\]#nv", escape=False) == ".*nv"
        and ".*nv" in path_list.word_texts(".[e\\]#nv", excluding=False)[0]
        and path_list.shortest(".[e\\]nv") == 4
        and path_list.wildcards_only("/[!/]*", stop_slash=False) is True
        and bool(
            path_list.program_starts(
                path_list.ProgramGlob("[!/]*", "glob", "name", ("/nonexistent-d1b-dir",)),
                path_list.Disk(),
            )[1]
        )
        and path_list.segment_glob(".[e\\]n[\\]v]") is None
        and path_list.name_pattern(".[e\\]n[\\]v]", dots=False) is None,
        line="exp True  [path_list]  literal backslash bracket overlaps, repeated, shortest, wildcards_only",
    )
    path_list_bracket_matcher_cases(path_list, report)


def path_list_bracket_matcher_cases(path_list: Any, report: Callable[..., None]) -> None:
    """Verify segment_glob, bracket_pattern, and name_pattern fail closed on negated/POSIX brackets."""
    for pat in ("[!Z-f]", "[^Z-f]", "[!]]", "[^]]", "[[:lower:]]", "[\\]e]", "[a\\b]"):
        for label, matcher in (
            ("segment_glob", path_list.segment_glob(pat)),
            ("name_pattern", path_list.name_pattern(pat, dots=True)),
        ):
            ok = matcher is None or all(matcher(ch) for ch in ("z", "A", "a", "g", "\n"))
            report(
                ok=ok,
                line=f"exp all True got {ok}  [path_list]  {label}({pat!r}) fails closed",
            )
    for label, matcher in (
        ("segment_glob", path_list.segment_glob("[Z-f]")),
        ("name_pattern", path_list.name_pattern("[Z-f]", dots=True)),
    ):
        ok = matcher is not None and all(matcher(ch) for ch in ("a", "z", "A", "Z", "_")) and not matcher("g")
        report(ok=ok, line=f"exp positive [Z-f] match got {ok}  [path_list]  {label}('[Z-f]')")
    sg_around = path_list.segment_glob("a[!Z-f]b")
    report(
        ok=sg_around is not None and sg_around("azb") and sg_around("aAb") and not sg_around("azc"),
        line="exp True/True/False  [path_list]  segment_glob('a[!Z-f]b') preserves literals",
    )
    np_nodot = path_list.name_pattern("[!a]x", dots=False)
    report(
        ok=np_nodot is not None and not np_nodot(".x") and np_nodot("ax") and np_nodot("bx"),
        line="exp False/True/True  [path_list]  name_pattern('[!a]x', dots=False) skips leading dot",
    )
    for body, expected in (
        ("!Z-f", "."),
        ("^Z-f", "."),
        ("[:lower:]", "."),
        ("\\]e", "."),
        ("Z-f", "[Z-f]"),
    ):
        got = path_list.bracket_pattern(body)
        report(
            ok=got == expected,
            line=f"exp {expected!r} got {got!r}  [path_list]  bracket_pattern({body!r})",
        )
    for label, matcher, sample in (
        ("segment_glob U+0130", path_list.segment_glob("\u0130"), "i\u0307"),
        ("name_pattern U+0130", path_list.name_pattern("\u0130", dots=True), "i\u0307"),
        ("segment_glob [A-U+0130]", path_list.segment_glob("[A-\u0130]"), "i\u0307"),
        ("name_pattern [U+0130]", path_list.name_pattern("[\u0130]", dots=True), "i\u0307"),
        ("segment_glob U+03A3 final", path_list.segment_glob("\u03a3"), "\u03c2"),
        ("name_pattern U+03A3 final", path_list.name_pattern("\u03a3", dots=True), "\u03c2"),
        ("segment_glob literal-backslash bracket", path_list.segment_glob(".[e\\]nv"), ".env"),
        ("name_pattern literal-backslash bracket", path_list.name_pattern(".[e\\]nv", dots=False), ".env"),
        ("segment_glob escaped-close bracket", path_list.segment_glob(".[\\]e]nv"), ".env"),
        ("name_pattern escaped-close bracket", path_list.name_pattern(".[\\]e]nv", dots=False), ".env"),
        (
            "name_pattern *[U+0130]*? on U+0130+U+0307",
            path_list.name_pattern("*[\u0130]*?", dots=False),
            "\u0130\u0307",
        ),
        (
            "name_pattern [U+0130]*? on U+0130+U+0307",
            path_list.name_pattern("[\u0130]*?", dots=False),
            "\u0130\u0307",
        ),
        (
            "name_pattern U+0130*U+0130*? multi-star",
            path_list.name_pattern("\u0130*\u0130*?", dots=False),
            "\u0130\u0307\u0130\u0307",
        ),
        ("segment_glob *[U+0130]*? on U+0130+U+0307", path_list.segment_glob("*[\u0130]*?"), "\u0130\u0307"),
        (
            "name_pattern *[U+0130]*? dots=True on .U+0130+U+0307",
            path_list.name_pattern("*[\u0130]*?", dots=True),
            ".\u0130\u0307",
        ),
    ):
        ok = matcher is not None and matcher(sample)
        report(ok=ok, line=f"exp True got {ok}  [path_list]  {label} on {sample!r}")
    for label, matcher, sample in (
        (
            "name_pattern *[U+0130]*? rejects bare U+0130",
            path_list.name_pattern("*[\u0130]*?", dots=False),
            "\u0130",
        ),
        (
            "name_pattern *[U+0130]*? dots=False skips leading dot",
            path_list.name_pattern("*[\u0130]*?", dots=False),
            ".\u0130\u0307",
        ),
        ("segment_glob *[U+0130]*? rejects bare U+0130", path_list.segment_glob("*[\u0130]*?"), "\u0130"),
        ("name_pattern .[e\\]nv rejects .foo", path_list.name_pattern(".[e\\]nv", dots=False), ".foo"),
        ("segment_glob .[e\\]nv rejects .foo", path_list.segment_glob(".[e\\]nv"), ".foo"),
    ):
        ok = matcher is not None and not matcher(sample)
        report(ok=ok, line=f"exp False got {not ok}  [path_list]  {label}")


def path_list_known_and_move_cases(path_list: Any, contract: Any, report: Callable[..., None]) -> None:
    """Verify += invalidation in known_values, dir_track move_target parsing, and submodule exports."""
    sys.path.insert(0, HOOKS)
    try:
        shell: Any = importlib.import_module("guard.shell")
    finally:
        sys.path.remove(HOOKS)
    for command, var, expected in (
        ("x=.en; x+=v; cat $x*", "x", None),
        ("x+=.env; cat $x", "x", None),
        ("x=safe; cat $x*", "x", "safe"),
        ("x=safe; y+=v; cat $x* $y*", "x", "safe"),
        ("x=safe; y+=v; cat $x* $y*", "y", None),
    ):
        toks = shell.lex(command, "bash")
        states, _ = path_list.known_values([(k == "word", w) for k, w in toks])
        present = var in states[-1] and var in states[0]
        got = states[-1].get(var)
        ok = present and got == expected and (expected is not None or states[0][var] is None)
        report(
            ok=ok,
            line=(
                f"exp {expected!r} (present) got {got!r} ({present})  "
                f"[path_list]  known_values({command!r})[{var!r}]"
            ),
        )
    env_deny = (("**/.env", path_list.rule("**/.env"), path_list.literal_prefix("**/.env").lower()),)
    clean_dir = pathlib.Path(FIXTURE.name, "known-append-clean")
    clean_dir.mkdir(exist_ok=True)
    for command, want_deny, want_token in (
        ("x=safe; x+=.env; cat $x*", True, None),
        ("x=.en; x+=v; cat $x*", True, "$x*"),
        ("x=safe; cat $x*", False, None),
    ):
        got = path_list.denied(contract.Call("shell", command, (), str(clean_dir), "main"), env_deny)
        token_ok = want_token is None or (got is not None and want_token in got)
        report(
            ok=(got is not None) is want_deny and token_ok,
            line=f"exp deny={want_deny} got {got!r}  [path_list]  denied({command!r})",
        )
    sample_dir = "/work/dir"
    for word, args, pushed, homed, expected in (
        ("cd", ["-Z", sample_dir], False, True, None),
        ("pushd", ["-n", sample_dir], False, True, None),
        ("pushd", ["-Z", sample_dir], False, True, None),
        ("cd", ["--", sample_dir], False, True, sample_dir),
        ("chdir", ["-P", sample_dir], False, True, sample_dir),
        ("cd", ["-L", "-P", sample_dir], False, True, sample_dir),
        ("cd", ["old", "new"], False, True, None),
        ("cd", ["-"], False, True, None),
        ("cd", ["+1"], False, True, None),
        ("cd", [], False, True, path_list.HOME),
        ("cd", [], False, False, None),
        ("cd", ["~/sub"], False, False, None),
        ("cd", ["$HOME/sub"], False, False, None),
        ("cd", [""], False, True, ""),
        ("cd", ["--", "-1"], False, True, None),
        ("pushd", ["--", sample_dir], False, True, sample_dir),
        ("pushd", [], False, True, None),
        ("popd", [], True, True, ""),
        ("popd", [], False, True, None),
        ("popd", ["-n"], True, True, ""),
        ("popd", ["-Z"], True, True, None),
        ("popd", ["+1"], True, True, None),
    ):
        got = path_list.move_target(word, args, pushed=pushed, homed=homed)
        report(
            ok=got == expected,
            line=(
                f"exp {expected!r} got {got!r}  "
                f"[path_list]  move_target({word!r}, {args!r}, {pushed}, {homed})"
            ),
        )
    sys.path.insert(0, HOOKS)
    try:
        submodules: dict[str, Any] = {}
        for mod_name in ("guard.glob_match", "guard.word_expand", "guard.program_globs"):
            try:
                submodules[mod_name] = importlib.import_module(mod_name)
            except ModuleNotFoundError:
                submodules[mod_name] = None
    finally:
        sys.path.remove(HOOKS)
    missing_mods = [k for k, v in submodules.items() if v is None]
    report(
        ok=not missing_mods,
        line=f"exp all 3 submodules importable got {missing_mods!r}  [path_list]",
    )
    required = (
        "DOT_STAR",
        "DEEP",
        "bracket",
        "overlaps",
        "glob_tokens",
        "glob_steps",
        "stepped",
        "segment_glob",
        "name_pattern",
        "ProgramGlob",
        "program_matcher",
        "starred",
        "group_globs",
        "sequence",
        "segments",
        "repeated",
        "negated",
        "inner_texts",
        "substitution_bodies",
        "READ_ONLY",
        "SUBSTITUTION",
        "expanded",
        "normal",
        "kept",
        "anchored",
        "policy_names",
        "Reading",
        "Lists",
        "NeedsCwdError",
        "check",
        "check_paths",
        "in_place",
    )
    missing = [name for name in required if not hasattr(path_list, name)]
    report(
        ok=not missing,
        line=f"exp no missing facade exports got {missing!r}  [path_list]  facade re-exports",
    )
    walk_cap_dir = pathlib.Path(FIXTURE.name, "walk-cap-per-glob")
    for sub in ("d1", "d2"):
        (walk_cap_dir / sub).mkdir(parents=True, exist_ok=True)
        for idx in range(4):
            (walk_cap_dir / sub / f"f{idx}.txt").write_text("x\n", encoding="utf-8")
    key_deny = (("**/*.key", path_list.rule("**/*.key"), path_list.literal_prefix("**/*.key").lower()),)
    cap_starts = (str(walk_cap_dir / "d1"), str(walk_cap_dir / "d2"))
    cap_glob = path_list.ProgramGlob("*.key", "glob", "name", cap_starts)
    cap_hit = path_list.program_refused(cap_glob, path_list.Disk(walked=5), ("deny", key_deny), [0], [20])
    cap_paths = path_list.program_paths(str(walk_cap_dir / "d1"), "d1", cap_glob, [20], walked=3)
    report(
        ok=cap_hit is not None and cap_paths is None,
        line=(
            f"exp (deny, None) got ({cap_hit!r}, {cap_paths!r})"
            "  [path_list]  program_refused respects disk.walked"
        ),
    )
    path_list_fix_regression_cases(path_list, contract, clean_dir, env_deny, report)
    path_list_bracket_cases(path_list, report)


def path_list_fix_regression_cases(
    path_list: Any,
    contract: Any,
    clean_dir: pathlib.Path,
    env_deny: tuple[tuple[str, Any, str], ...],
    report: Callable[..., None],
) -> None:
    """Verify literal/escaped backslash brackets, multi-star U+0130 runs, and slash brackets in programs."""
    report(
        ok=("sub", True) in path_list.cd_words([(True, "X+=1"), (True, "cd"), (True, "sub")])
        and path_list.excluded([(True, "X+=1"), (True, "grep"), (True, "--exclude=*.tmp")]) == {2},
        line="exp True  [path_list]  cd_words and excluded recognise += assignments",
    )
    prev_env = os.environ.get("D1B_APPEND_VAR")
    os.environ["D1B_APPEND_VAR"] = "safe"
    try:
        inner_words = {
            w for w, _, _ in path_list.command_words("D1B_APPEND_VAR+=x; sh -c 'cat $D1B_APPEND_VAR*'")
        }
    finally:
        if prev_env is None:
            os.environ.pop("D1B_APPEND_VAR", None)
        else:
            os.environ["D1B_APPEND_VAR"] = prev_env
    report(
        ok="$D1B_APPEND_VAR*" in inner_words and "safe*" not in inner_words,
        line=(
            f"exp $D1B_APPEND_VAR* unresolved got {sorted(inner_words)!r}"
            "  [path_list]  command_words += assigning"
        ),
    )
    fix_dir = pathlib.Path(FIXTURE.name, "fix-round-brackets")
    (fix_dir / "sub").mkdir(parents=True, exist_ok=True)
    (fix_dir / ".env").write_text("x\n", encoding="utf-8")
    (fix_dir / "sub" / ".env").write_text("x\n", encoding="utf-8")
    sub_only = pathlib.Path(FIXTURE.name, "fix-round-sub-only")
    (sub_only / "sub").mkdir(parents=True, exist_ok=True)
    (sub_only / "sub" / ".env").write_text("x\n", encoding="utf-8")
    for label, workdir, command, want_deny in (
        ("cat .[e\\\\]nv literal backslash", fix_dir, "cat .[e\\\\]nv", True),
        ("cat .['e\\']nv quoted backslash", fix_dir, "cat .['e\\']nv", True),
        ("cat '.[\\]e]nv' escaped close", fix_dir, "cat '.[\\]e]nv'", True),
        ("find -name '.[e\\]nv' literal backslash", fix_dir, "find . -name '.[e\\]nv'", True),
        ("find -name '.[\\]e]nv' escaped close", fix_dir, "find . -name '.[\\]e]nv'", True),
        ("grep --include='.[e\\]nv' literal backslash", fix_dir, "grep -r --include='.[e\\]nv' x .", True),
        ("grep --include='.[\\]e]nv' escaped close", fix_dir, "grep -r --include='.[\\]e]nv' x .", True),
        ("rg -g '.[e\\]nv' literal backslash", fix_dir, "rg -g '.[e\\]nv' x .", True),
        ("fd -g '.[e\\]nv' literal backslash", fix_dir, "fd -g '.[e\\]nv' .", True),
        ("cat .[a\\\\]bc unrelated", fix_dir, "cat .[a\\\\]bc", False),
        ("grep --include='.[!/]nv' root", fix_dir, "grep -r --include='.[!/]nv' x .", True),
        ("grep --include='.[!/]nv' subdir", sub_only, "grep -r --include='.[!/]nv' x .", True),
        ("rg -g '.[!/]nv'", fix_dir, "rg -g '.[!/]nv' x .", True),
        ("fd -g '.[!/]nv'", fix_dir, "fd -g '.[!/]nv' .", True),
        ("find -name '.[!/]nv'", fix_dir, "find . -name '.[!/]nv'", True),
        ("grep --include='.[!/]nv' unplaced", fix_dir, "grep -r --include='.[!/]nv' x $UNPLACED", True),
        ("rg -g '.[!/]nv' unplaced", fix_dir, "rg -g '.[!/]nv' x $UNPLACED", True),
        ("fd -g '.[!/]nv' unplaced", fix_dir, "fd -g '.[!/]nv' $UNPLACED", True),
        ("grep --include='.[!/]ab' unrelated", fix_dir, "grep -r --include='.[!/]ab' x .", False),
    ):
        got = path_list.denied(contract.Call("shell", command, (), str(workdir), "main"), env_deny)
        report(
            ok=(got is not None) is want_deny,
            line=f"exp deny={want_deny} got {got!r}  [path_list]  {label}",
        )
    turkish_dir = pathlib.Path(FIXTURE.name, "fix-round-turkish")
    turkish_dir.mkdir(parents=True, exist_ok=True)
    turkish_name = "\u0130\u0307"
    (turkish_dir / turkish_name).write_text("secret\n", encoding="utf-8")
    turkish_rule = f"**/{turkish_name}"
    turkish_deny = (
        (turkish_rule, path_list.rule(turkish_rule), path_list.literal_prefix(turkish_rule).lower()),
    )
    for command in ("cat *[\u0130]*?", "cat *[\u0130]*"):
        got = path_list.denied(contract.Call("shell", command, (), str(turkish_dir), "main"), turkish_deny)
        report(
            ok=got is not None,
            line=f"exp deny got {got!r}  [path_list]  {command!r} on U+0130+U+0307",
        )
    home_sub = fix_dir / "d1b_home_sub"
    home_sub.mkdir(exist_ok=True)
    (home_sub / "d1b_sentinel.dat").write_text("k\n", encoding="utf-8")
    sentinel_deny = (
        (
            "**/d1b_sentinel.dat",
            path_list.rule("**/d1b_sentinel.dat"),
            path_list.literal_prefix("**/d1b_sentinel.dat").lower(),
        ),
    )
    orig_home = path_list.HOME
    path_list.HOME = str(fix_dir)
    try:
        home_hit = path_list.denied(
            contract.Call("shell", "fd -e dat '' ~/d1b_home_sub", (), str(clean_dir), "main"),
            sentinel_deny,
        )
    finally:
        path_list.HOME = orig_home
    report(
        ok=home_hit is not None and "d1b_sentinel.dat" in home_hit,
        line=f"exp deny naming d1b_sentinel.dat got {home_hit!r}  [path_list]  denied passes path_list.HOME",
    )
    path_list_variant_cases(path_list, contract, env_deny, report)
    path_list_program_slash_cases(path_list, contract, env_deny, report)


def path_list_variant_cases(
    path_list: Any,
    contract: Any,
    env_deny: tuple[tuple[str, Any, str], ...],
    report: Callable[..., None],
) -> None:
    """Verify glob_token_variants boundaries, dual-mode program_free_texts, negated, and wildcards_only."""
    gtv = getattr(path_list, "glob_token_variants", None)
    gtv_cases: tuple[tuple[str, tuple[list[str], ...]], ...] = (
        ("", ([],)),
        ("a", (["a"],)),
        ("a\\b", (["a", "\\b"],)),
        ("[ab]", (["[ab]"],)),
        ("[a\\\\]", (["[a\\\\]"],)),
    )
    for text, expected in gtv_cases:
        got = None if gtv is None else gtv(text)
        report(
            ok=got == expected,
            line=f"exp {expected!r} got {got!r}  [path_list]  glob_token_variants({text!r})",
        )
    v_slash = None if gtv is None else gtv("a[x\\]/sub/.en[v]", stop_slash=False)
    v_neg = None if gtv is None else gtv(".[!/\\]nv", stop_slash=False)
    v_nonposix = None if gtv is None else gtv(".e[[:n:]v", stop_slash=False, include_non_posix=True)
    v_eq = None if gtv is None else gtv(".e[[=n=]v", stop_slash=False, include_non_posix=True)
    v_both = None if gtv is None else gtv("a[[:x:]/.e[n\\]v", stop_slash=False, include_non_posix=True)
    report(
        ok=v_slash is not None
        and len(v_slash) == 2
        and "/" not in v_slash[0]
        and "/" in v_slash[1]
        and v_neg is not None
        and len(v_neg) == 2
        and "[!/\\]" not in v_neg[0]
        and "[!/\\]" in v_neg[1]
        and v_nonposix is not None
        and len(v_nonposix) == 2
        and "[[:n:]" not in v_nonposix[0]
        and "[[:n:]" in v_nonposix[1]
        and v_eq is not None
        and len(v_eq) == 2
        and "[[=n=]" in v_eq[1]
        and v_both is not None
        and any("[[:x:]" in toks and "/" in toks and "[n\\]" in toks for toks in v_both),
        line="exp 2-tuples  [path_list]  glob_token_variants escape=False and non-POSIX readings",
    )
    t0 = time.monotonic()
    v_20k = None if gtv is None else gtv("[" * 20000)
    elapsed_20k = time.monotonic() - t0
    report(
        ok=v_20k is not None and len(v_20k) == 1 and len(v_20k[0]) == 20000 and elapsed_20k < 0.5,
        line=f"exp 1-tuple len=20000 <0.5s got {elapsed_20k:.3f}s  [path_list]  glob_token_variants 20k",
    )
    posix_memo = path_list.BracketMemo()
    p1 = path_list.bracket_end(".e[[:n:]v", 2, stop_slash=False, memo=posix_memo)
    posix_memo.posix_classes = False
    p2 = path_list.bracket_end(".e[[:n:]v", 2, stop_slash=False, memo=posix_memo)
    report(
        ok=p1 == -1 and p2 == 7,
        line=f"exp (-1, 7) got ({p1}, {p2})  [path_list]  BracketMemo resets on posix change",
    )
    sub_dir = pathlib.Path(FIXTURE.name, "fix-round-sub-only")
    f18_texts = path_list.program_free_texts(
        path_list.ProgramGlob("sub/.[!/]nv", "glob", "relative", ("$UNPLACED",)), ["/d"]
    )
    f18_denied = path_list.denied(
        contract.Call("shell", "rg -g 'sub/.[!/]nv' x $UNPLACED", (), str(sub_dir), "main"), env_deny
    )
    f19_texts = path_list.program_free_texts(
        path_list.ProgramGlob("[a\\]/.en[v]", "glob", "name", ("$UNPLACED",)), ["/d"]
    )
    f20_texts = path_list.program_free_texts(
        path_list.ProgramGlob("sub/.[!/\\]nv", "glob", "relative", ("$UNPLACED",)), ["/d"]
    )
    f20_denied = path_list.denied(
        contract.Call("shell", "rg -g 'sub/.[!/\\]nv' x $UNPLACED", (), str(sub_dir), "main"), env_deny
    )
    report(
        ok="sub/." + path_list.DEEP + "nv" in f18_texts[0]
        and f18_denied is not None
        and any(path_list.overlaps(t, "**/.env", free=True, dots=True) for t in f19_texts)
        and any(path_list.overlaps(t, "**/.env", free=True, dots=True) for t in f20_texts)
        and f20_denied is not None,
        line="exp True  [path_list]  program_free_texts dual-mode and slash-bracket rewrites",
    )
    listed_dir = pathlib.Path(FIXTURE.name, "fix-round-unlisted")
    listed_dir.mkdir(exist_ok=True)
    for idx in range(path_list.LISTED + 2):
        (listed_dir / f"u{idx}.txt").write_text("x\n", encoding="utf-8")
    f25_wt = path_list.word_texts(".[e\\]^n]v", excluding=False, negation=True)[0]
    f25_denied = path_list.denied(
        contract.Call("shell", "cat .[e\\\\]^n]v", (), str(listed_dir), "main"), env_deny
    )
    f26_glob = path_list.ProgramGlob("[e\\]*", "glob", "name", ("/nonexistent-d1b-f26",))
    f26_starts = path_list.program_starts(f26_glob, path_list.Disk())[1]
    f26_refused = path_list.program_refused(f26_glob, path_list.Disk(), ("deny", env_deny), [0], [1000])
    cr_wild_glob = path_list.ProgramGlob("[[:n:]*", "glob", "name", ("/nonexistent-d1b-cr",))
    cr_wild_starts = path_list.program_starts(cr_wild_glob, path_list.Disk())[1]
    report(
        ok=".[e\\]*" in f25_wt
        and f25_denied is not None
        and path_list.wildcards_only("/[e\\]*") is True
        and f26_starts == ["/nonexistent-d1b-f26"]
        and f26_refused is not None
        and cr_wild_starts == ["/nonexistent-d1b-cr"],
        line="exp True  [path_list]  negated escape=False and wildcards_only dual-mode starts",
    )


def path_list_program_slash_cases(
    path_list: Any,
    contract: Any,
    env_deny: tuple[tuple[str, Any, str], ...],
    report: Callable[..., None],
) -> None:
    """Verify search_globs slash classification and non-POSIX first-] closing in rg/fd globs."""
    other = pathlib.Path(FIXTURE.name, "fix-round-other")
    for name in ("ax", "ay"):
        (other / name / "sub").mkdir(parents=True, exist_ok=True)
        (other / name / "sub" / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (other / "sub").mkdir(parents=True, exist_ok=True)
    (other / "sub" / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (other / "sub" / "server.key").write_text("SECRET=1\n", encoding="utf-8")
    key_deny = (("**/*.key", path_list.rule("**/*.key"), path_list.literal_prefix("**/*.key").lower()),)
    for pat in ("a[x\\]/sub/.en[v]", "a[!x\\]/sub/.en[v]"):
        g = path_list.search_globs(["-g", pat, "SECRET", str(other)], ripgrep=True)[0][0]
        hit = path_list.program_refused(g, path_list.Disk(), ("deny", env_deny), [0], [1000])
        report(
            ok=g.target == "relative" and hit is not None,
            line=f"exp relative+deny got ({g.target!r}, {hit!r})  [path_list]  search_globs({pat!r})",
        )
    g_nonposix_rel = path_list.search_globs(
        ["-g", "a[![=x=]/sub/.en[v]", "SECRET", str(other)], ripgrep=True
    )[0][0]
    g_bang = path_list.search_globs(["-g", ".[!/]nv", "SECRET", "."], ripgrep=True)[0][0]
    report(
        ok=g_nonposix_rel.target == "relative" and g_bang.target == "name",
        line=(
            f"exp ('relative', 'name') got ({g_nonposix_rel.target!r}, {g_bang.target!r})"
            "  [path_list]  search_globs non-POSIX slash and negated slash bracket"
        ),
    )
    for label, command, rules, want_deny in (
        ("rg sub\\/serv* placed", "rg -g 'sub\\/serv*' SECRET .", key_deny, True),
        ("rg sub/serv* placed", "rg -g 'sub/serv*' SECRET .", key_deny, True),
        ("rg sub[/].env placed", "rg --hidden -g 'sub[/].env' SECRET .", env_deny, True),
        ("rg sub[.-0].env placed", "rg --hidden -g 'sub[.-0].env' SECRET .", env_deny, True),
        ("rg sub\\/serv* unplaced", "rg -g 'sub\\/serv*' SECRET $UNPLACED", key_deny, True),
        ("rg sub[/].env unplaced", "rg --hidden -g 'sub[/].env' SECRET $UNPLACED", env_deny, True),
        ("rg sub[.-0].env unplaced", "rg --hidden -g 'sub[.-0].env' SECRET $UNPLACED", env_deny, True),
        ("grep .[a/e]nv subdir", "grep -r --include='.[a/e]nv' x .", env_deny, True),
        ("rg sub\\/other* safe", "rg -g 'sub\\/other*' SECRET .", key_deny, False),
        ("rg sub[/].other safe", "rg --hidden -g 'sub[/].other' SECRET .", env_deny, False),
        ("rg .e[[:n:]v placed", "rg --hidden -g '.e[[:n:]v' SECRET .", env_deny, True),
        ("rg .e[[=n=]v placed", "rg --hidden -g '.e[[=n=]v' SECRET .", env_deny, True),
        ("rg .e[[.n.]v placed", "rg --hidden -g '.e[[.n.]v' SECRET .", env_deny, True),
        ("fd .e[[:n:]v placed", "fd -H -g '.e[[:n:]v' .", env_deny, True),
        ("fd .e[[=n=]v placed", "fd -H -g '.e[[=n=]v' .", env_deny, True),
        ("rg sub/.e[[:n:]v placed", "rg --hidden -g 'sub/.e[[:n:]v' SECRET .", env_deny, True),
        ("rg .e[[:n:]v unplaced", "rg --hidden -g '.e[[:n:]v' SECRET $UNPLACED", env_deny, True),
        ("rg .e[[=n=]v unplaced", "rg --hidden -g '.e[[=n=]v' SECRET $UNPLACED", env_deny, True),
        ("fd .e[[:n:]v unplaced", "fd -H -g '.e[[:n:]v' $UNPLACED", env_deny, True),
        ("fd .e[[=n=]v unplaced", "fd -H -g '.e[[=n=]v' $UNPLACED", env_deny, True),
        ("rg sub/.e[[:n:]v unplaced", "rg --hidden -g 'sub/.e[[:n:]v' SECRET $UNPLACED", env_deny, True),
        ("find .e[[:lower:]]v posix", "find . -name '.e[[:lower:]]v'", env_deny, True),
        ("grep .e[[:lower:]]v posix", "grep -r --include='.e[[:lower:]]v' x .", env_deny, True),
        ("rg .e[[:n:]x safe", "rg --hidden -g '.e[[:n:]x' SECRET .", env_deny, False),
        ("fd .e[[:n:]x safe", "fd -H -g '.e[[:n:]x' .", env_deny, False),
        ("rg [[:lower:]]*.py safe", "rg --hidden -g '[[:lower:]]*.py' SECRET $UNPLACED", env_deny, False),
    ):
        got = path_list.denied(contract.Call("shell", command, (), str(other), "main"), rules)
        report(
            ok=(got is not None) is want_deny,
            line=f"exp deny={want_deny} got {got!r}  [path_list]  {label}",
        )


def path_list_edge_cases(report: Callable[..., None]) -> None:
    """Bound giant brace ranges, avoid recursion on deep parentheses, and fold cross-case brackets."""
    sys.path.insert(0, HOOKS)
    try:
        path_list: Any = importlib.import_module("guard.path_list")
        contract: Any = importlib.import_module("guard.contract")
    finally:
        sys.path.remove(HOOKS)
    dot_star = path_list.DOT_STAR
    deep = path_list.DEEP
    for label, call_fn, expected in (
        ("starred giant int", lambda: path_list.starred("{1.." + "9" * 4400 + "}"), [dot_star]),
        ("starred long comma", lambda: path_list.starred("{" + ",".join(["a"] * 600) + "}"), [dot_star]),
        ("starred long slash", lambda: path_list.starred("{" + "/".join(["a"] * 600) + ",b}"), [deep]),
        (
            "starred long letter slash",
            lambda: path_list.starred("{...0}" + "a" * 1100),
            [deep + "a" * 1100],
        ),
        (
            "starred long letter plain",
            lambda: path_list.starred("{a..z}" + "x" * 1100),
            [dot_star + "x" * 1100],
        ),
        ("group_globs giant int", lambda: path_list.group_globs("1.." + "9" * 4400), [dot_star]),
        ("group_globs wide int", lambda: path_list.group_globs("1.." + "9" * 300), [dot_star]),
        ("group_globs neg zero", lambda: path_list.group_globs("-00..00"), ["[-0-9][-0-9][-0-9]"]),
        ("group_globs neg zero short", lambda: path_list.group_globs("-0..0"), ["[-0-9]"]),
        (
            "group_globs neg range",
            lambda: path_list.group_globs("-5..100"),
            ["[-0-9]", "[-0-9][-0-9]", "[-0-9][-0-9][-0-9]"],
        ),
        ("group_globs many slashes", lambda: path_list.group_globs("/" * 300), [deep]),
        (
            "starred preserves deep on product overflow",
            lambda: path_list.starred("{1..10000}" * 4 + "{" + "/" * 256 + ",b}"),
            [dot_star * 4 + deep],
        ),
    ):
        try:
            got = call_fn()
            ok = got == expected
        except ValueError as exc:
            got = type(exc).__name__
            ok = False
        report(ok=ok, line=f"exp {repr(expected)[:60]} got {repr(got)[:60]}  [path_list]  {label}")
    for label, body in (
        ("sequence giant int", "1.." + "9" * 4400),
        ("sequence giant letter step", "a..z.." + "9" * 4400),
    ):
        seq_exc = ""
        try:
            path_list.sequence(body)
        except path_list.TooLargeError:
            seq_exc = "TooLargeError"
        except ValueError as exc:
            seq_exc = type(exc).__name__
        report(
            ok=seq_exc == "TooLargeError",
            line=f"exp TooLargeError got {seq_exc or 'none'}  [path_list]  {label}",
        )
    depth = 1500
    try:
        deep_segs = path_list.segments("(" * depth)
        ok_deep = len(deep_segs) == depth
    except RecursionError as exc:
        deep_segs = type(exc).__name__
        ok_deep = False
    report(
        ok=ok_deep,
        line=f"exp {depth} segments got {depth if ok_deep else deep_segs}  [path_list]  deep parens",
    )
    try:
        nested_segs = path_list.segments("(" * depth + "git push --force" + ")" * depth)
        ok_nested = "git push --force" in nested_segs
    except RecursionError as exc:
        nested_segs = type(exc).__name__
        ok_nested = False
    report(
        ok=ok_nested,
        line=f"exp inner segment got {ok_nested if ok_nested else nested_segs}  [path_list]  nested command",
    )
    mixed = path_list.segments('echo "a;b" && (c; d) && `e; f` && echo $(g; h)')
    want_mixed = ['echo "a;b"', "c", "d", "(c; d)", "e", "f", "`e; f`", "g", "h", "echo $(g; h)"]
    report(ok=mixed == want_mixed, line=f"exp {want_mixed!r} got {mixed!r}  [path_list]  iterative segments")
    quoted_close = path_list.segments('echo (a ")" b)')
    want_qc = ['a ")" b', 'echo (a ")" b)']
    report(
        ok=quoted_close == want_qc, line=f"exp {want_qc!r} got {quoted_close!r}  [path_list]  quoted close"
    )
    segment_budget_cases(path_list, report)
    path_list_fold_cases(path_list, contract, report)
    path_list_known_and_move_cases(path_list, contract, report)


def rm_sandbox_cases(report: Callable[..., None]) -> None:
    """Verify rm_scope deny-over-ask precedence and sandbox_semantics redirection and subcommand slicing."""
    sys.path.insert(0, HOOKS)
    try:
        contract: Any = importlib.import_module("guard.contract")
        paths: Any = importlib.import_module("guard.paths")
        rm_scope: Any = importlib.import_module("guard.rm_scope")
        sandbox: Any = importlib.import_module("guard.sandbox_semantics")
        shell: Any = importlib.import_module("guard.shell")
    finally:
        sys.path.remove(HOOKS)
    base = str(pathlib.Path.home().parent / "me")
    target = f"{base}/secret"
    for command, expected in (
        (f"git rm a && rm -rf {target}", "deny"),
        (f"git merge feat && rm -rf {target}", "deny"),
        ("git rm a && echo ok", "ask"),
        ("git merge feat && echo ok", "ask"),
        ('[ -n x ] && cat <<< "rm"', "pass"),
    ):
        got = rm_scope.check(contract.Call("shell", command, (), base, "main")).decision
        report(ok=got == expected, line=f"exp {expected} got {got}  [rm_scope ]  {command!r}")
    for command, expected in (
        ("git 2>&1 push", ([["git", "push"]], False)),
        ("git 2>&- status", ([["git", "status"]], False)),
        ("git > out push", ([["git", "push"]], True)),
        ("> out git push", ([["git", "push"]], True)),
        ("git >& out push", ([["git", "push"]], True)),
        ("git <(cat x)", ([["git", "cat", "x"]], True)),
        ("git > && gh pr view", ([["git"], ["gh", "pr", "view"]], True)),
    ):
        got = sandbox.parts(shell.lex(command, "bash"))
        report(ok=got == expected, line=f"exp {expected!r} got {got!r}  [sandbox  ]  parts({command!r})")
    for args, expected in (
        (["-C", "init", "-C", "/abs/path", "init", "rel"], None),
        (["-C", "init", "init", "/abs/path"], ("git init", "/abs/path")),
        (["init", "--bare", "/abs/path"], None),
        (["-C", "worktree", "worktree", "add", "/abs/path"], ("git worktree add", "/abs/path")),
    ):
        got = sandbox.path_screened([("git", args)])
        report(ok=got == expected, line=f"exp {expected!r} got {got!r}  [sandbox  ]  path_screened({args!r})")
    init_parent = pathlib.Path(FIXTURE.name, "init-parent")
    (init_parent / "init" / ".git").mkdir(parents=True, exist_ok=True)
    cwd_place = paths.place(CWD, "real")
    got_out = sandbox.in_work_tree([("git", ["-C", "init", "init"])], paths.place(str(init_parent), "real"))
    report(
        ok=got_out is None,
        line=f"exp None got {got_out!r}  [sandbox  ]  in_work_tree slices after real init",
    )
    got_in = sandbox.in_work_tree([("git", ["-C", "init", "init"])], cwd_place)
    report(
        ok=got_in is not None and got_in[0] == "git init",
        line=f"exp git init got {got_in!r}  [sandbox  ]  in_work_tree still denies inside worktree",
    )


def git_heredoc_cases(report: Callable[..., None]) -> None:
    """Verify git_writes multi-push and --config-env parsing, and cut_heredocs here-string handling."""
    sys.path.insert(0, HOOKS)
    try:
        git_writes: Any = importlib.import_module("guard.git_writes")
        shell: Any = importlib.import_module("guard.shell")
    finally:
        sys.path.remove(HOOKS)
    for command, want_deny in (
        ("echo git push --force-with-lease origin feat git push --force-with-lease --all", True),
        ("echo git push --force-with-lease --all git push --force-with-lease origin feat", True),
        ("echo git push --force-with-lease origin feat git push --force-with-lease origin main", True),
        ("echo git push --force-with-lease origin feat git push --force-with-lease origin other", False),
        ("echo git status --force-with-lease --all GIT_CONFIG_COUNT=1", False),
        ("export GIT_CONFIG_COUNT=1 && git status --force-with-lease --all", True),
        ("git -C /work/git push --force-with-lease origin topic", False),
        ("git -C /work/git -C /repo1 push --force-with-lease origin topic", False),
        ("git -C /work/git push --force-with-lease origin main", True),
        ("echo git push git push --force-with-lease --all", True),
        ("echo git git push --force-with-lease --all", True),
    ):
        verdict = git_writes.push_refusal(shell.lex(command, "bash"), FIXTURE.name)
        got_deny = verdict is not None and verdict.decision == "deny"
        report(
            ok=got_deny is want_deny, line=f"exp deny={want_deny} got {verdict!r}  [git_write]  {command!r}"
        )

    def repo_branch_defaults(repo: str | None) -> frozenset[str]:
        return git_writes.DEFAULTS | (frozenset({"develop"}) if repo == "/repo1" else frozenset())

    with mock.patch.object(git_writes, "defaults_of", side_effect=repo_branch_defaults):
        for command, want_deny in (
            (
                "git -C /repo1 push --force-with-lease origin feat "
                "git -C /repo2 push --force-with-lease origin develop",
                True,
            ),
            (
                "echo git -C /repo1 push --force-with-lease origin feat "
                "git -C /repo2 push --force-with-lease origin develop",
                True,
            ),
            (
                r"find . -exec git -C /repo1 push --force-with-lease origin feat "
                r"-- git -C /repo2 push --force-with-lease origin develop \;",
                True,
            ),
            (
                r"find . -exec git -C /repo1 push --force-with-lease origin feat "
                r"git -C /repo2 push --force-with-lease origin develop \;",
                True,
            ),
            (
                "xargs git -C /repo1 push --force-with-lease origin feat "
                "-- git -C /repo2 push --force-with-lease origin develop",
                True,
            ),
        ):
            verdict = git_writes.push_refusal(shell.lex(command, "bash"), "/work")
            got_deny = verdict is not None and verdict.decision == "deny"
            report(
                ok=got_deny is want_deny,
                line=f"exp deny={want_deny} got {verdict!r}  [git_write]  {command!r}",
            )
    many_pushes = "echo " + "git push --force-with-lease origin feat " * 1000
    many_tokens = shell.lex(many_pushes, "bash")
    counts = [0, 0]
    orig_push_args = git_writes.push_arguments

    def counted_defaults(_repo: str | None) -> frozenset[str]:
        counts[0] += 1
        return git_writes.DEFAULTS

    def counted_push_args(arguments: list[str]) -> tuple[list[str], list[str]]:
        counts[1] += len(arguments)
        return orig_push_args(arguments)

    with (
        mock.patch.object(git_writes, "defaults_of", side_effect=counted_defaults),
        mock.patch.object(git_writes, "push_arguments", side_effect=counted_push_args),
    ):
        many_verdict = git_writes.push_refusal(many_tokens, FIXTURE.name)
    max_parsed_args = 10_000
    report(
        ok=many_verdict is None and counts[0] == 1 and counts[1] <= max_parsed_args,
        line=(
            f"exp None/1/<={max_parsed_args} got {many_verdict!r}/{counts[0]}/{counts[1]}  "
            "[git_write]  1000 pushes cached and linear"
        ),
    )
    header_words = ["git", *["-C", "/work/git"] * 4000, "push", "--force-with-lease", "origin", "topic"]
    sub_calls = [0]
    orig_subcommand = git_writes.subcommand

    def counted_subcommand(*args: Any, **kwargs: Any) -> tuple[int, bool]:
        sub_calls[0] += 1
        return orig_subcommand(*args, **kwargs)

    with mock.patch.object(git_writes, "subcommand", side_effect=counted_subcommand):
        header_writes = git_writes.writes(header_words, FIXTURE.name)
    report(
        ok=len(header_writes) == 1 and sub_calls[0] == 1,
        line=(
            f"exp 1/1 got {len(header_writes)}/{sub_calls[0]}  "
            "[git_write]  4000x -C /work/git skips option header"
        ),
    )
    for words, expected in (
        (["git", "--config-env", "-C", "-C", "/repo", "push"], "/repo"),
        (["git", "--config-env=a=B", "-C", "/repo", "push"], "/repo"),
        (["git", "--git-dir=", "push"], None),
        (["git", "--git-dir=", "-C", "/repo", "push"], "/repo"),
    ):
        got = git_writes.repository_of(words, "/work")
        report(
            ok=got == expected, line=f"exp {expected!r} got {got!r}  [git_write]  repository_of({words!r})"
        )
    for command, expected in (
        ("[ -n x ] && cat <<< hello", "[ -n x ] && cat <<< hello"),
        ("(true) && cat <<< hello", "(true) && cat <<< hello"),
        ("cat <<EOF\nbody\nEOF\n[ -n x ] && cat <<< hello", "cat <<EOF\n[ -n x ] && cat <<< hello"),
        ("cat <<< hello && cat <<EOF\nbody\nEOF\ntail", "cat <<< hello && cat <<EOF\ntail"),
        ("[ -n x ] && cat <<EOF\nbody\nEOF", None),
        ("cat <<<<<EOF\nbody", None),
    ):
        got = shell.cut_heredocs(command)
        report(
            ok=got == expected, line=f"exp {expected!r} got {got!r}  [heredoc  ]  cut_heredocs({command!r})"
        )


def sandbox_lift_apply_cases(lift: Any, contract: Any, report: Callable[..., None]) -> None:
    """Verify sandbox_lift lifts plain git apply calls and keeps am/index/3way/directory/unsafe inside."""
    cases_list = (
        ("git apply patch.diff", "lift"),
        ("git apply --cached -p1 --check patch.diff", "lift"),
        ("git apply --stat --numstat --summary patch.diff", "lift"),
        ("git apply --intent-to-add --reject --no-3way patch.diff", "lift"),
        ("git apply -C1 -p3 patch.diff", "lift"),
        ("git apply -C 1 patch.diff", "lift"),
        ("git -C /tmp/repo apply --reverse patch.diff", "lift"),
        ("git -C /tmp/repo apply --cached --exclude=foo patch.diff", "lift"),
        ("git am 0001.patch", "keep"),
        ("git -C /tmp/repo am --3way --signoff 0001.patch", "keep"),
        ("git am --abort", "keep"),
        ("git am --continue", "keep"),
        ("git apply --index patch.diff", "keep"),
        ("git apply -3 patch.diff", "keep"),
        ("git apply -R3 patch.diff", "keep"),
        ("git apply --3way patch.diff", "keep"),
        ("git apply --directory=sub/dir patch.diff", "keep"),
        ("git apply --directory sub/dir patch.diff", "keep"),
        ("git apply --directory=../out patch.diff", "keep"),
        ("git apply --directory=/tmp patch.diff", "keep"),
        ("git apply --unsafe-paths patch.diff", "keep"),
        ("git apply --build-fake-ancestor=x patch.diff", "keep"),
        ("git apply --build-fake-ancestor x patch.diff", "keep"),
        ("git apply --exec=sh patch.diff", "keep"),
        ("patch -p1 < patch.diff", "keep"),
    )
    for command, expected in cases_list:
        got = lift.check(contract.Call("shell", command, (), CWD, "main")).sandbox
        report(ok=got == expected, line=f"exp {expected} got {got}  [lift-app ]  {command!r}")


def git_writes_selector_cases(
    git_writes: Any,
    rm_scope: Any,
    contract: Any,
    base_env: dict[str, str],
    report: Callable[..., None],
) -> None:
    """Verify GIT_DIR/GIT_WORK_TREE/GIT_COMMON_DIR ask on leading-C writes without masking am/push."""
    wt = R + "/.worktrees/Own-pushed"
    foreign = R + "/Packages/Foreign"
    expected_reason = getattr(rm_scope, "INHERITED_SELECTOR", None)
    selectors = (
        ("GIT_DIR", foreign + "/.git"),
        ("GIT_WORK_TREE", foreign),
        ("GIT_COMMON_DIR", foreign + "/.git"),
    )
    selector_commands = (
        (f"git -C {wt} cherry-pick abc123", wt),
        (f"git -C {wt} merge --no-ff HEAD", wt),
        (f"git -C {wt} merge --ff-only origin/main", wt),
        (f"git -C {wt} apply --cached patch.diff", wt),
    )
    for var, value in selectors:
        with mock.patch.dict(os.environ, {**base_env, var: value}, clear=True):
            for command, cwd in selector_commands:
                verdict = git_writes.check(contract.Call("shell", command, (), cwd, "main"))
                ok = (
                    expected_reason is not None
                    and verdict.decision == "ask"
                    and verdict.reason == expected_reason
                )
                report(
                    ok=ok,
                    line=(
                        f"exp ask/{expected_reason!r} got {verdict.decision}/{verdict.reason!r}  "
                        f"[gw-env   ]  {var} {command!r}"
                    ),
                )
    with mock.patch.dict(os.environ, {**base_env, "GIT_DIR": foreign + "/.git"}, clear=True):
        am_verdict = git_writes.check(contract.Call("shell", f"git -C {wt} am 0001.patch", (), wt, "main"))
        am_reason = "`git am` always requires approval."
        report(
            ok=am_verdict.decision == "ask" and am_verdict.reason == am_reason,
            line=(
                f"exp ask/{am_reason!r} got {am_verdict.decision}/{am_verdict.reason!r}  "
                f"[gw-env   ]  GIT_DIR git am"
            ),
        )
        push_verdict = git_writes.check(
            contract.Call("shell", f"git -C {wt} push --force-with-lease origin main", (), wt, "main")
        )
        report(
            ok=push_verdict.decision == "deny",
            line=f"exp deny got {push_verdict.decision}  [gw-env   ]  GIT_DIR lease push to main",
        )


def git_writes_merge_apply_cases(
    git_writes: Any, rm_scope: Any, contract: Any, report: Callable[..., None]
) -> None:
    """Verify git_writes decisions for merge, apply, am, and leading -C across repository kinds."""
    wt = R + "/.worktrees/Own-pushed"
    own_main = R + "/Packages/Own"
    own_feat = R + "/Packages/OwnFeature"
    own_trunk = R + "/Packages/OwnTrunk"
    own_trunk_no_head = R + "/Packages/OwnTrunkNoHead"
    own_detach = R + "/Packages/OwnDetached"
    own_tag_main = R + "/Packages/OwnTagMain"
    own_tag_trunk = R + "/Packages/OwnTagTrunk"
    foreign = R + "/Packages/Foreign"
    foreign_feat = R + "/Packages/ForeignFeature"
    own_gitlab = R + "/Packages/OwnGitLab"
    foreign_gitlab = R + "/Packages/ForeignGitLab"
    checks: tuple[tuple[str, str | None, str], ...] = (
        (f"git -C {wt} cherry-pick abc123", wt, "allow"),
        (f"git -C {wt} cherry-pick abc123", None, "allow"),
        (f"git -C {own_main} cherry-pick abc123", foreign, "allow"),
        (f"git -C {foreign} cherry-pick abc123", wt, "ask"),
        (f"git -C {wt} merge --no-ff origin/main", wt, "allow"),
        (f"git -C {wt} merge --no-ff origin/main", None, "allow"),
        (f"git -C {wt} merge --abort", wt, "allow"),
        (f"git -C {wt} merge --squash topic", wt, "allow"),
        (f"git -C {wt} merge -m 'Merge main' origin/main", wt, "allow"),
        ("git merge --no-ff origin/main", own_feat, "allow"),
        (f"git -C {own_feat} merge --no-ff origin/main", None, "allow"),
        ("git merge --abort", own_feat, "allow"),
        ("git merge --no-ff topic", own_main, "ask"),
        (f"git -C {own_main} merge --no-ff topic", wt, "ask"),
        ("git merge topic", own_main, "ask"),
        ("git merge --squash topic", own_main, "ask"),
        ("git merge --no-commit topic", own_main, "ask"),
        ("git merge -m 'msg' topic", own_main, "ask"),
        ("git merge -qm 'msg' topic", own_main, "ask"),
        ("git merge --no-edit -qm 'msg' topic", own_main, "ask"),
        ("git merge --no-edit --no-ff topic", own_main, "ask"),
        ("git merge --abort --no-ff", own_main, "ask"),
        ("git merge --ff-only --ff topic", own_main, "ask"),
        ("git merge -F --no-edit topic", own_main, "ask"),
        ("git merge --file --no-edit topic", own_main, "ask"),
        ("git merge --strategy --ff-only", own_main, "ask"),
        ("git merge --no-edit -F msg.txt topic", own_main, "ask"),
        ("git merge --no-edit --file=msg.txt topic", own_main, "ask"),
        ("git merge --no-edit -s ours topic", own_main, "ask"),
        ("git merge --no-edit --no-verify topic", own_main, "ask"),
        ("git merge --no-edit --edit topic", own_main, "ask"),
        ("git merge --no-edit -e topic", own_main, "ask"),
        ("git merge --no-edit --abort", own_main, "ask"),
        ("git merge --ff-only --abort", own_main, "ask"),
        ("git merge --abort -- topic", own_main, "ask"),
        ("git merge --ff-o origin/main", own_main, "ask"),
        ("git merge -qv --ff-only origin/main", own_main, "ask"),
        ("git merge --no-edit --log=5 topic", own_main, "ask"),
        ("git merge -q origin/main", own_main, "ask"),
        ("git merge --ff-only origin/main", own_main, "allow"),
        ("git merge --no-edit origin/main", own_main, "allow"),
        ("git merge --ff-only -q --stat origin/main", own_main, "allow"),
        ("git merge --no-edit --no-stat --no-log origin/main", own_main, "allow"),
        ("git merge --abort", own_main, "allow"),
        ("git merge --ff-only -- --no-ff", own_main, "allow"),
        ("git merge --no-ff topic", own_trunk, "ask"),
        ("git merge --no-ff topic", own_trunk_no_head, "ask"),
        ("git merge --ff-only origin/trunk", own_trunk_no_head, "allow"),
        ("git merge --abort", own_trunk_no_head, "allow"),
        ("git push --force-with-lease origin main", own_trunk_no_head, "deny"),
        (f"git -C {own_trunk_no_head} push --force-with-lease origin main", foreign, "deny"),
        ("git merge --no-ff topic", own_detach, "ask"),
        ("git merge --no-ff topic", own_tag_main, "ask"),
        ("git merge --no-ff topic", own_tag_trunk, "ask"),
        ("git merge --ff-only origin/main", own_detach, "allow"),
        ("git merge --no-ff topic", foreign, "ask"),
        ("git merge --no-ff topic", foreign_feat, "ask"),
        ("git merge --ff-only origin/main", foreign, "ask"),
        ("git merge --abort", foreign, "ask"),
        ("git merge origin/main -m 'Merge main' -m 'Co-Authored-By: A <a@example.org>'", own_main, "allow"),
        ("git merge origin/main -m \"Merge 'origin/main'\n\nCo-Authored-By: A\"", own_gitlab, "allow"),
        ("git merge -q -m '--no-ff' origin/master", own_main, "allow"),
        ("git merge -m 'msg' origin/main topic", own_main, "ask"),
        ("git merge -m 'msg' origin/feature", own_main, "ask"),
        ("git merge -m 'msg' --no-ff origin/main", own_main, "ask"),
        ("git merge -m 'msg' -s ours origin/main", own_main, "ask"),
        ("git merge -m 'msg' -- origin/main", own_main, "ask"),
        ("git merge -m origin/main", own_main, "ask"),
        ("git merge origin/main -m", own_main, "ask"),
        ("git merge -m 'msg' origin/main", foreign, "ask"),
        ("git merge --no-edit origin/main", own_gitlab, "allow"),
        (f"git -C {own_gitlab} merge --ff-only origin/main", foreign, "allow"),
        ("git merge --no-ff topic", own_gitlab, "ask"),
        ("git merge --no-edit origin/main", foreign_gitlab, "ask"),
        ("git merge -m 'msg' origin/main", foreign_gitlab, "ask"),
        (f"git -C {own_gitlab} cherry-pick abc123", own_gitlab, "ask"),
        (f"git -C {own_gitlab} apply patch.diff", own_gitlab, "ask"),
        ("git push --force-with-lease origin feature", own_gitlab, "ask"),
        (f"git -C {wt} apply patch.diff", wt, "allow"),
        (f"git -C {wt} apply --cached -p3 -C3 -Rp3 patch.diff", None, "allow"),
        (f"git -C {wt} apply --no-3way --exclude=foo patch.diff", wt, "allow"),
        (f"git -C {own_main} apply patch.diff", None, "allow"),
        (f"git -C {own_main} apply --cached patch.diff", None, "allow"),
        (f"git -C {wt} am 0001.patch", None, "ask"),
        ("git am --force-with-lease origin feature", own_feat, "ask"),
        (f"git -C {wt} am --abort", wt, "ask"),
        (f"git -C {own_main} am 0001.patch", None, "ask"),
        (f"git -C {foreign} apply patch.diff", wt, "ask"),
        (f"git -C {foreign} am 0001.patch", wt, "ask"),
        (f"git -C {wt} apply --index patch.diff", wt, "ask"),
        (f"git -C {wt} apply --ind patch.diff", wt, "ask"),
        (f"git -C {wt} apply -3 patch.diff", wt, "ask"),
        (f"git -C {wt} apply -R3 patch.diff", wt, "ask"),
        (f"git -C {wt} apply -3p1 patch.diff", wt, "ask"),
        (f"git -C {wt} apply --3way patch.diff", wt, "ask"),
        (f"git -C {wt} apply --3w patch.diff", wt, "ask"),
        (f"git -C {wt} apply --directory=sub/dir patch.diff", None, "ask"),
        (f"git -C {wt} apply --directory sub/dir patch.diff", wt, "ask"),
        (f"git -C {wt} apply --dir=sub patch.diff", wt, "ask"),
        (f"git -C {wt} apply --directory=../out patch.diff", wt, "ask"),
        (f"git -C {wt} apply --directory=/tmp patch.diff", wt, "ask"),
        (f"git -C {wt} apply --unsafe-paths patch.diff", wt, "ask"),
        (f"git -C {wt} apply --unsafe patch.diff", wt, "ask"),
        (f"git -C {wt} apply --build-fake-ancestor=x patch.diff", wt, "ask"),
        (f"git -C {wt} apply --build-fake=x patch.diff", wt, "ask"),
        (f"git -C {wt} apply --exec=sh patch.diff", wt, "ask"),
        (f"git -C {wt} apply --exec-cmd=sh patch.diff", wt, "ask"),
        (f"git -C {wt} apply --exclude -- --unsafe-paths patch.diff", wt, "ask"),
        (f"git -C {wt} apply -- --unsafe-paths", wt, "ask"),
        (f"git -C {wt} apply -- --index patch.diff", wt, "ask"),
        (f"git -C {wt} apply -- -3 patch.diff", wt, "ask"),
        (f"git -C {wt} apply -- --directory=sub patch.diff", wt, "ask"),
        (f"git -c core.pager=cat -C {wt} cherry-pick abc123", wt, "ask"),
        (f"git --git-dir={wt}/.git merge --no-ff topic", wt, "ask"),
        (f"git --work-tree={wt} apply patch.diff", wt, "ask"),
        (f"git -C {wt} -P merge --no-ff topic", wt, "ask"),
        ("git -C '$HOME/Research/.worktrees/Own-pushed' cherry-pick abc123", wt, "ask"),
        ("git -C '~/Research/.worktrees/Own-pushed' cherry-pick abc123", foreign, "ask"),
        ('git -C "~/Research/.worktrees/Own-pushed" merge --no-ff topic', foreign, "ask"),
        ("git -C ~'/'Research/.worktrees/Own-pushed cherry-pick abc123", foreign, "ask"),
        (f"git -C {wt} apply patch.diff && echo ok", wt, "ask"),
        (f"git -C {own_main} push --force-with-lease origin feature", own_main, "ask"),
        (f"git -C {own_main} worktree remove --force {wt}", own_main, "ask"),
        ("git log --grep merge", foreign, "pass"),
        ("git commit -m 'apply the patch'", foreign, "pass"),
        ("git commit -m 'I am done'", foreign, "pass"),
        ("echo merge apply am", foreign, "pass"),
        ("patch -p1 < patch.diff", own_main, "pass"),
        ("cat <<'EOF'\nit's\nEOF\ngit apply patch.diff", own_main, "ask"),
        ("cat <<'EOF'\nit's\nEOF\ngit am 0001.patch", own_main, "ask"),
        ("cat <<'EOF'\nit's\nEOF\ngit merge --no-ff topic", own_main, "ask"),
    )
    base_env = {
        **CLEAN,
        "HOME": HOME,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "RESEARCH_HARNESS_PROFILE": HOME + "/.config/research-harness/profile.toml",
    }
    worktrees = pathlib.Path(R, ".worktrees").resolve().parts
    with (
        mock.patch.dict(os.environ, base_env, clear=True),
        mock.patch.object(git_writes, "WORKTREES", worktrees),
        mock.patch.object(rm_scope, "HOME", HOME),
    ):
        for command, cwd, expected in checks:
            got = git_writes.check(contract.Call("shell", command, (), cwd, "main")).decision
            report(ok=got == expected, line=f"exp {expected} got {got}  [git_write]  {command!r} ({cwd})")
        am_reason = "`git am` always requires approval."
        for command, cwd in (
            (f"git -C {wt} am 0001.patch", None),
            ("git am --force-with-lease origin feature", own_feat),
        ):
            verdict = git_writes.check(contract.Call("shell", command, (), cwd, "main"))
            report(
                ok=verdict.decision == "ask" and verdict.reason == am_reason,
                line=(
                    f"exp ask/{am_reason!r} got {verdict.decision}/{verdict.reason!r}  "
                    f"[git_write]  {command!r}"
                ),
            )
        fallback = rm_scope.defaults_of(own_trunk_no_head)
        report(
            ok=fallback == rm_scope.DEFAULT_BRANCHES,
            line=(
                f"exp {rm_scope.DEFAULT_BRANCHES!r} got {fallback!r}  "
                "[git_write]  defaults_of(OwnTrunkNoHead)"
            ),
        )
        git_writes_selector_cases(git_writes, rm_scope, contract, base_env, report)


def rm_scope_selector_cases(
    rm_scope: Any, contract: Any, base_env: dict[str, str], report: Callable[..., None]
) -> None:
    """Verify GIT_DIR/GIT_WORK_TREE/GIT_COMMON_DIR ask on git merge while preserving cwd=None deny."""
    wt = R + "/.worktrees/Own-pushed"
    own_main = R + "/Packages/Own"
    own_feat = R + "/Packages/OwnFeature"
    foreign = R + "/Packages/Foreign"
    expected_reason = getattr(rm_scope, "INHERITED_SELECTOR", None)
    selectors = (
        ("GIT_DIR", foreign + "/.git"),
        ("GIT_WORK_TREE", foreign),
        ("GIT_COMMON_DIR", foreign + "/.git"),
    )
    selector_commands = (
        (f"git -C {wt} merge --no-ff origin/main", wt),
        ("git merge --no-ff origin/main", own_feat),
        ("git merge --ff-only origin/main", own_main),
    )
    for var, value in selectors:
        with mock.patch.dict(os.environ, {**base_env, var: value}, clear=True):
            for command, cwd in selector_commands:
                verdict = rm_scope.check(contract.Call("shell", command, (), cwd, "main"))
                ok = (
                    expected_reason is not None
                    and verdict.decision == "ask"
                    and verdict.reason == expected_reason
                )
                report(
                    ok=ok,
                    line=(
                        f"exp ask/{expected_reason!r} got {verdict.decision}/{verdict.reason!r}  "
                        f"[rm-env   ]  {var} {command!r}"
                    ),
                )
    with mock.patch.dict(os.environ, {**base_env, "GIT_DIR": foreign + "/.git"}, clear=True):
        verdict = rm_scope.check(contract.Call("shell", "git merge --no-ff topic", (), None, "main"))
        report(
            ok=verdict.decision == "deny",
            line=f"exp deny got {verdict.decision}  [rm-env   ]  GIT_DIR git merge cwd=None",
        )


def rm_scope_merge_cases(rm_scope: Any, contract: Any, report: Callable[..., None]) -> None:
    """Verify rm_scope aligns git merge with worktree and own-org non-default branch rules."""
    wt = R + "/.worktrees/Own-pushed"
    own_main = R + "/Packages/Own"
    own_feat = R + "/Packages/OwnFeature"
    own_trunk = R + "/Packages/OwnTrunk"
    own_trunk_no_head = R + "/Packages/OwnTrunkNoHead"
    own_detach = R + "/Packages/OwnDetached"
    own_tag_main = R + "/Packages/OwnTagMain"
    own_tag_trunk = R + "/Packages/OwnTagTrunk"
    foreign_feat = R + "/Packages/ForeignFeature"
    checks: tuple[tuple[str, str | None, str], ...] = (
        (f"git -C {wt} merge --no-ff origin/main", wt, "pass"),
        (f"git -C {wt} merge --no-ff origin/main", None, "pass"),
        ("git merge --no-ff origin/main", own_feat, "pass"),
        (f"git -C {own_feat} merge --no-ff origin/main", None, "pass"),
        (f"git --git-dir={own_feat}/.git merge --no-ff topic", own_feat, "ask"),
        ("git merge --no-ff topic", own_main, "ask"),
        ("git merge --no-ff topic", own_trunk, "ask"),
        ("git merge --no-ff topic", own_trunk_no_head, "ask"),
        ("git merge --ff-only origin/trunk", own_trunk_no_head, "pass"),
        ("git merge --abort", own_trunk_no_head, "pass"),
        ("git merge --no-ff topic", own_detach, "ask"),
        ("git merge --no-ff topic", own_tag_main, "ask"),
        ("git merge --no-ff topic", own_tag_trunk, "ask"),
        ("git merge --no-ff topic", foreign_feat, "ask"),
        ("git merge --ff-only --ff topic", own_main, "ask"),
        ("git merge -F --no-edit topic", own_main, "ask"),
        ("git merge --file --no-edit topic", own_main, "ask"),
        ("git merge --strategy --ff-only", own_main, "ask"),
        ("git merge --no-edit -F msg.txt topic", own_main, "ask"),
        ("git merge --no-edit --file=msg.txt topic", own_main, "ask"),
        ("git merge --no-edit -s ours topic", own_main, "ask"),
        ("git merge --no-edit --no-verify topic", own_main, "ask"),
        ("git merge --no-edit --edit topic", own_main, "ask"),
        ("git merge --no-edit -e topic", own_main, "ask"),
        ("git merge --no-edit --abort", own_main, "ask"),
        ("git merge --ff-only --abort", own_main, "ask"),
        ('git -C "~/Research/.worktrees/Own-pushed" merge --no-ff topic', foreign_feat, "ask"),
        ("git -C ~/Research/.worktrees/Own-pushed merge --no-ff topic", foreign_feat, "pass"),
        ("git merge --ff-only origin/main", own_main, "pass"),
        ("git merge --ff-only -q --stat origin/main", own_main, "pass"),
        ("git merge --abort", own_main, "pass"),
        ("git merge origin/main -m 'msg'", own_main, "pass"),
        ("git merge topic -m 'msg'", own_main, "ask"),
        ("git merge --no-ff topic", None, "deny"),
    )
    base_env = {
        **CLEAN,
        "HOME": HOME,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "RESEARCH_HARNESS_PROFILE": HOME + "/.config/research-harness/profile.toml",
    }
    worktrees = pathlib.Path(R, ".worktrees").resolve().parts
    with (
        mock.patch.dict(os.environ, base_env, clear=True),
        mock.patch.object(rm_scope, "WORKTREES", worktrees),
        mock.patch.object(rm_scope, "HOME", HOME),
    ):
        for command, cwd, expected in checks:
            got = rm_scope.check(contract.Call("shell", command, (), cwd, "main")).decision
            report(ok=got == expected, line=f"exp {expected} got {got}  [rm_scope ]  {command!r} ({cwd})")
        rm_scope_selector_cases(rm_scope, contract, base_env, report)
        rm_scope_cache_and_defaults_cases(rm_scope, contract, report)


def rm_scope_cache_and_defaults_cases(rm_scope: Any, contract: Any, report: Callable[..., None]) -> None:
    """Verify per-check branch lookup caching and malformed origin/HEAD fallback in rm_scope."""
    own_feat = R + "/Packages/OwnFeature"
    real_git_read = rm_scope.git_read
    chained = " && ".join(["git merge --no-ff topic"] * 100)
    with mock.patch.object(rm_scope, "git_read", wraps=real_git_read) as mocked_read:
        verdict = rm_scope.check(contract.Call("shell", chained, (), own_feat, "main"))
        calls = mocked_read.call_count
        report(
            ok=verdict.decision == "pass" and calls == 3,
            line=(
                f"exp pass/3 got {verdict.decision}/{calls}  [rm_scope ]  100 chained git merge --no-ff topic"
            ),
        )
        verdict_next = rm_scope.check(contract.Call("shell", "git merge --no-ff topic", (), own_feat, "main"))
        calls_next = mocked_read.call_count
        report(
            ok=verdict_next.decision == "pass" and calls_next == 6,
            line=(
                f"exp pass/6 got {verdict_next.decision}/{calls_next}  "
                "[rm_scope ]  fresh per-check cache on second call"
            ),
        )
        sub_cmd = "git merge --no-ff topic && echo $(git merge --no-ff topic)"
        verdict_sub = rm_scope.check(contract.Call("shell", sub_cmd, (), own_feat, "main"))
        calls_sub = mocked_read.call_count
        report(
            ok=verdict_sub.decision == "pass" and calls_sub == 9,
            line=(
                f"exp pass/9 got {verdict_sub.decision}/{calls_sub}  "
                "[rm_scope ]  shared per-check cache in command substitution"
            ),
        )
        mixed_cmd = f"cd {R}/.worktrees/Any-wt; git merge --no-ff topic"
        verdict_mixed = rm_scope.check(contract.Call("shell", mixed_cmd, (), own_feat, "main"))
        report(
            ok=verdict_mixed.decision == "pass",
            line=(
                f"exp pass got {verdict_mixed.decision}  [rm_scope ]  mixed worktree and own-feature targets"
            ),
        )

    for label, raw_ref in (
        ("K4 bad prefix", "refs/other/main\n"),
        ("K5 empty branch", "refs/remotes/origin/\n"),
    ):

        def fake_git_read(directory: str, *arguments: str, raw: str = raw_ref) -> str | None:
            if arguments == ("symbolic-ref", "--quiet", "refs/remotes/origin/HEAD"):
                return raw
            return real_git_read(directory, *arguments)

        with mock.patch.object(rm_scope, "git_read", side_effect=fake_git_read):
            defaults = rm_scope.known_defaults(own_feat)
            non_default = rm_scope.own_non_default_branch(own_feat)
            report(
                ok=defaults is None and non_default is False,
                line=f"exp None/False got {defaults!r}/{non_default!r}  [rm_scope ]  {label}",
            )


def own_gitlab_cases(gh_api_writes: Any, rm_scope: Any, report: Callable[..., None]) -> None:
    """Verify which `origin` push URLs the merge check takes as a GitLab group of the profile."""
    group = "git.example.org/own-group"
    urls = (
        (f"https://{group}/r.git", True),
        (f"https://user@{group}/sub/r", True),
        ("https://GIT.example.org/Own-Group/r.git", True),
        ("git@git.example.org:own-group/r.git", True),
        ("ssh://git@git.example.org/own-group/r.git", True),
        ("https://github.com/own-org/r.git", True),
        (f"https://{group}-x/r.git", False),
        (f"https://{group}", False),
        (f"https://{group}/../other/r.git", False),
        (f"https://{group}/%2e%2e/r.git", False),
        ("https://git.example.org/other/own-group/r.git", False),
        (f"https://evil.example/{group}/r.git", False),
        (f"https://{group}@evil.example/r.git", False),
        ("https://user@github.com/own-org/r.git", True),
        ("https://evil.example?@github.com/own-org/r.git", False),
        (f"https://evil.example?@{group}/r.git", False),
        (f"https://evil.example#@{group}/r.git", False),
        (f"https://evil.example\\@{group}/r.git", False),
        (f"http://{group}/r.git", False),
        (f"https://{group}/r.git\nhttps://git.example.org/other/r.git", False),
        ("", False),
    )
    profiles = (
        ('gitlab_org = ["git.example.org/own-group"]\n', {"git.example.org/own-group"}),
        ('gitlab_org = "git.example.org/own-group"\n', set[str]()),
        ('gitlab_org = ["git.example.org"]\n', set[str]()),
        ('org = ["own-org"]\n', set[str]()),
    )
    with tempfile.TemporaryDirectory() as directory:
        # The guard reads a file once per process, so each profile is a file of its own.
        for index, (text, expected) in enumerate(profiles):
            profile = pathlib.Path(directory, f"{index}.toml")
            profile.write_text(text, encoding="utf-8")
            gh_api_writes.own_gitlab_groups.cache_clear()
            with mock.patch.dict(os.environ, {"RESEARCH_HARNESS_PROFILE": str(profile)}):
                got = gh_api_writes.own_gitlab_groups()
            report(ok=got == expected, line=f"exp {expected} got {set(got)}  [gitlab   ]  {text!r}")
        own = pathlib.Path(directory, "own.toml")
        own.write_text(OWN_PROFILE, encoding="utf-8")
        gh_api_writes.own_gitlab_groups.cache_clear()
        gh_api_writes.own_organisations.cache_clear()
        with mock.patch.dict(os.environ, {"RESEARCH_HARNESS_PROFILE": str(own)}):
            for url, expected_own in urls:
                with mock.patch.object(rm_scope, "git_read", return_value=url + "\n"):
                    found = rm_scope.own_merge_origin("/r")
                report(ok=found == expected_own, line=f"exp {expected_own} got {found}  [gitlab   ]  {url!r}")
    gh_api_writes.own_gitlab_groups.cache_clear()
    gh_api_writes.own_organisations.cache_clear()


def git_merge_apply_cases(report: Callable[..., None]) -> None:
    """Run unit checks for sandbox_lift, git_writes, rm_scope, and settings rules on merge/apply/am."""
    sys.path.insert(0, HOOKS)
    try:
        contract: Any = importlib.import_module("guard.contract")
        gh_api_writes: Any = importlib.import_module("guard.gh_api_writes")
        git_writes: Any = importlib.import_module("guard.git_writes")
        jsonio: Any = importlib.import_module("guard.jsonio")
        rm_scope: Any = importlib.import_module("guard.rm_scope")
        lift: Any = importlib.import_module("guard.sandbox_lift")
    finally:
        sys.path.remove(HOOKS)
    sandbox_lift_apply_cases(lift, contract, report)
    own_gitlab_cases(gh_api_writes, rm_scope, report)
    try:
        git_writes_merge_apply_cases(git_writes, rm_scope, contract, report)
        rm_scope_merge_cases(rm_scope, contract, report)
    finally:
        gh_api_writes.own_gitlab_groups.cache_clear()
        gh_api_writes.own_organisations.cache_clear()
    text = pathlib.Path(REPO, "settings", "settings.proposal.json").read_text(encoding="utf-8")
    proposal = jsonio.loads(text, where="settings.proposal.json")
    ask_rules = set(proposal["permissions"]["ask"])
    removed = {
        "Bash(git merge --abort)",
        "Bash(git -C * merge --no-ff*)",
        "Bash(git -C * merge * --no-ff*)",
        "Bash(git -C * merge --squash*)",
        "Bash(git -C * merge * --squash*)",
        "Bash(git -C * merge --no-commit*)",
        "Bash(git -C * merge * --no-commit*)",
        "Bash(git -C * merge -m *)",
        "Bash(git -C * merge * -m *)",
        "Bash(git -C * merge --abort)",
        "Bash(git -C * cherry-pick *)",
    }
    leftover = sorted(removed & ask_rules)
    report(ok=not leftover, line=f"exp [] got {leftover}  [settings ]  static merge/cherry-pick ask rules")
    allow_rules = set(proposal["permissions"]["allow"])
    patch_allows = sorted(rule for rule in allow_rules if rule.startswith("Bash(patch"))
    report(ok=not patch_allows, line=f"exp [] got {patch_allows}  [settings ]  standalone patch not allowed")


def _import_guard(*names: str) -> tuple[Any, ...]:
    """Import one or more modules from `hooks/guard`."""
    sys.path.insert(0, HOOKS)
    try:
        return tuple(importlib.import_module(f"guard.{name}") for name in names)
    finally:
        sys.path.remove(HOOKS)


def shell_quote_at_cache_cases(report: Callable[..., None]) -> None:
    """Verify `shell.commands_of` cache keys distinguish `Quoted.quote_at` values and unquoted tokens."""
    (shell,) = _import_guard("shell")
    shell.commands_of.cache_clear()
    first = shell.cached_commands((("word", shell.Quoted("~/x", quote_at=0)),))
    second = shell.cached_commands((("word", shell.Quoted("~/x", quote_at=1)),))
    third = shell.cached_commands((("word", shell.Quoted("~/x", quote_at=2)),))
    fourth = shell.cached_commands((("word", "~/x"),))
    fifth = shell.cached_commands((("word", shell.Quoted("~/x", quote_at=0)),))
    ok = (
        isinstance(first[0].words[0], shell.Quoted)
        and first[0].words[0].quote_at == 0
        and isinstance(second[0].words[0], shell.Quoted)
        and second[0].words[0].quote_at == 1
        and isinstance(third[0].words[0], shell.Quoted)
        and third[0].words[0].quote_at == 2
        and not isinstance(fourth[0].words[0], shell.Quoted)
        and isinstance(fifth[0].words[0], shell.Quoted)
        and fifth[0].words[0].quote_at == 0
    )
    report(
        ok=ok,
        line=(
            f"exp quote_at 0/1/2/unquoted/0 got {getattr(first[0].words[0], 'quote_at', None)}/"
            f"{getattr(second[0].words[0], 'quote_at', None)}/"
            f"{getattr(third[0].words[0], 'quote_at', None)}/"
            f"{getattr(fourth[0].words[0], 'quote_at', None)}/"
            f"{getattr(fifth[0].words[0], 'quote_at', None)}  "
            "[shell    ]  commands_of cache key keeps quote_at distinct"
        ),
    )


def git_parse_option_cases(report: Callable[..., None]) -> None:
    """Verify git global-option parsing handles `--config-env`, `--super-prefix`, and `--attr-source`."""
    (
        agentbox_worktree,
        contract,
        git_archive_output,
        git_no_verify,
        git_parse,
        git_push_delete,
        git_writes,
        no_blind_stage,
        rm_scope,
        sandbox_semantics,
    ) = _import_guard(
        "agentbox_worktree",
        "contract",
        "git_archive_output",
        "git_no_verify",
        "git_parse",
        "git_push_delete",
        "git_writes",
        "no_blind_stage",
        "rm_scope",
        "sandbox_semantics",
    )
    expected_flags = {"--config-env", "--super-prefix", "--attr-source"}
    report(
        ok=expected_flags <= git_parse.GLOBAL_VALUE
        and rm_scope.TAKES_VALUE is git_parse.GLOBAL_VALUE
        and no_blind_stage.TAKES_VALUE is git_parse.GLOBAL_VALUE
        and sandbox_semantics.TAKES_VALUE is git_parse.GLOBAL_VALUE
        and git_archive_output.GLOBAL_VALUE is git_parse.GLOBAL_VALUE,
        line=f"exp shared GLOBAL_VALUE with {sorted(expected_flags)}  [git_parse]  canonical table",
    )
    for command, want in (
        ("git --config-env FOO=bar add -A", "deny"),
        ("git --super-prefix sub/ add -A", "deny"),
        ("git --attr-source HEAD add -A", "deny"),
        ("git --config-env FOO=bar status", "pass"),
    ):
        got = no_blind_stage.check(contract.Call("shell", command, (), CWD, "main")).decision
        report(ok=got == want, line=f"exp {want} got {got}  [git_parse]  no_blind_stage {command!r}")
    attr_nv = git_no_verify.check(
        contract.Call("shell", "git --attr-source HEAD commit --no-verify -m x", (), CWD, "main")
    ).decision
    attr_del = git_push_delete.check(
        contract.Call("shell", "git --attr-source HEAD push origin :b", (), CWD, "main")
    ).decision
    report(
        ok=attr_nv == "deny" and attr_del == "ask",
        line=f"exp deny/ask got {attr_nv}/{attr_del}  [git_parse]  --attr-source commit/push guards",
    )
    for args, want in (
        (["--config-env", "FOO=bar", "commit"], "commit"),
        (["--super-prefix", "sub/", "init"], "init"),
    ):
        got = sandbox_semantics.git_subcommand(args)
        report(ok=got == want, line=f"exp {want!r} got {got!r}  [git_parse]  sandbox_semantics {args!r}")
    sample_dir = FIXTURE.name + "/w"
    parsed_rm = rm_scope.git_subcommand(
        ["git", "--config-env", "FOO=bar", "--super-prefix", "sub/", "-C", sample_dir, "rm", "a"]
    )
    report(
        ok=parsed_rm == ("rm", ["a"], False, [sample_dir]),
        line=f"exp rm/['a']/False/[{sample_dir!r}] got {parsed_rm!r}  [git_parse]  rm_scope git_subcommand",
    )
    for words, want in (
        (["git", "--config-env", "FOO=bar", "worktree", "add", "x"], ["add"]),
        (["git", "--super-prefix", "sub/", "worktree", "remove", "x"], ["remove"]),
        (["git", "-C", "git", "worktree", "add", "x"], ["add"]),
    ):
        got = agentbox_worktree.actions(words)
        report(ok=got == want, line=f"exp {want!r} got {got!r}  [git_parse]  agentbox_worktree {words!r}")
    dangling = git_parse.parse_global(["git", "--git-dir=/x", "-C"])
    plain_switch = git_parse.parse_global(["git", "-P", "status"])
    report(
        ok=dangling.subcommand is None
        and dangling.elsewhere
        and dangling.directories == ()
        and dangling.subcommand_index == 3
        and plain_switch.subcommand == "status"
        and plain_switch.options[0].value is None,
        line=f"exp None/True/()/3 and -P value None got {dangling!r}  [git_parse]  dangling -C and -P",
    )
    c_as_dir = git_no_verify.check(contract.Call("shell", "git -C -c commit -m ok", (), CWD, "main"))
    hp_hit = git_no_verify.hooks_path(["git", "-c", "core.hooksPath=/x", "commit"], 0, 3)
    hp_dir_miss = not git_no_verify.hooks_path(["git", "-C", "core.hooksPath=/x", "commit"], 0, 3)
    cfg_other = git_no_verify.configures(["git", "-c", "user.name=a", "push"], 0, 3)
    cfg_hp = git_no_verify.configures(["git", "-c", "core.hooksPath=/x", "push"], 0, 3)
    cfg_dir_miss = not git_no_verify.configures(["git", "-C", "-c", "push"], 0, 3)
    report(
        ok=c_as_dir.decision == "pass"
        and hp_hit
        and hp_dir_miss
        and cfg_other
        and not cfg_hp
        and cfg_dir_miss,
        line=(
            f"exp pass/True/True/True/False/True got {c_as_dir.decision}/{hp_hit}/{hp_dir_miss}/"
            f"{cfg_other}/{cfg_hp}/{cfg_dir_miss}  "
            "[git_parse]  git_no_verify -C -c, hooks_path, and configures"
        ),
    )
    for command, want in (
        ("git --config-env FOO=bar archive -o out.tar HEAD", "deny"),
        ("git --super-prefix sub/ archive -o out.tar HEAD", "deny"),
        ("git --config-env FOO=bar archive HEAD", "pass"),
    ):
        got = git_archive_output.check(contract.Call("shell", command, (), CWD, "main")).decision
        report(ok=got == want, line=f"exp {want} got {got}  [git_parse]  git_archive_output {command!r}")
    for sample in (
        "git --super-prefix sub/ pus{h,}",
        "git --config-env FOO=bar pus{h,}",
    ):
        found_expanded = git_writes.GIT_EXPANDED.search(sample) is not None
        report(
            ok=found_expanded, line=f"exp match got {found_expanded}  [git_parse]  GIT_EXPANDED {sample!r}"
        )


def git_selector_extended_cases(report: Callable[..., None]) -> None:
    """Verify inherited GIT_* selectors ask on git rm, worktree remove, and lease push."""
    contract, git_parse, git_writes, rm_scope = _import_guard(
        "contract", "git_parse", "git_writes", "rm_scope"
    )
    wt = R + "/.worktrees/Own-pushed"
    base_env = {**CLEAN, "HOME": HOME}
    worktrees = pathlib.Path(R, ".worktrees").resolve().parts
    report(
        ok=git_parse.has_git_selector({"GIT_DIR": "/x"})
        and git_parse.has_git_selector({"GIT_WORK_TREE": "/x"})
        and git_parse.has_git_selector({"GIT_COMMON_DIR": "/x"})
        and not git_parse.has_git_selector({}),
        line="exp True/True/True/False  [git_parse]  has_git_selector explicit mapping",
    )
    with (
        mock.patch.dict(os.environ, base_env, clear=True),
        mock.patch.object(rm_scope, "WORKTREES", worktrees),
        mock.patch.object(rm_scope, "HOME", HOME),
        mock.patch.object(git_writes, "WORKTREES", worktrees),
        mock.patch.object(git_writes, "worktree_remove", return_value=contract.Verdict("allow", "wt-ok")),
        mock.patch.object(git_writes, "lease_push", return_value=contract.Verdict("allow", "lp-ok")),
    ):
        rm_plain = rm_scope.check(contract.Call("shell", "git rm README.md", (), wt, "main")).decision
        wt_plain = git_writes.check(
            contract.Call("shell", f"git worktree remove --force {wt}", (), wt, "main")
        )
        lp_plain = git_writes.check(
            contract.Call("shell", "git push --force-with-lease origin topic", (), wt, "main")
        )
        report(
            ok=rm_plain == "pass"
            and wt_plain.decision == "allow"
            and wt_plain.reason == "wt-ok"
            and lp_plain.decision == "allow"
            and lp_plain.reason == "lp-ok",
            line=(
                f"exp pass/allow(wt-ok)/allow(lp-ok) got "
                f"{rm_plain}/{wt_plain.decision}({wt_plain.reason})/"
                f"{lp_plain.decision}({lp_plain.reason})  [git-sel  ]  unset env"
            ),
        )
        evil_dir = FIXTURE.name + "/evil"
        for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR"):
            with mock.patch.dict(os.environ, {**base_env, var: evil_dir}, clear=True):
                rm_v = rm_scope.check(contract.Call("shell", "git rm README.md", (), wt, "main"))
                wt_v = git_writes.check(
                    contract.Call("shell", f"git worktree remove --force {wt}", (), wt, "main")
                )
                lp_v = git_writes.check(
                    contract.Call("shell", "git push --force-with-lease origin topic", (), wt, "main")
                )
                ok = all(
                    v.decision == "ask" and v.reason == git_parse.INHERITED_SELECTOR
                    for v in (rm_v, wt_v, lp_v)
                )
                report(
                    ok=ok,
                    line=(
                        f"exp ask/ask/ask got {rm_v.decision}/{wt_v.decision}/{lp_v.decision}  "
                        f"[git-sel  ]  {var} blocks git rm, worktree remove, lease push"
                    ),
                )
        with mock.patch.dict(os.environ, {**base_env, "GIT_DIR": evil_dir}, clear=True):
            rm_nocwd = rm_scope.check(contract.Call("shell", "git rm README.md", (), None, "main")).decision
            lp_main = git_writes.check(
                contract.Call("shell", "git push --force-with-lease origin main", (), wt, "main")
            ).decision
            report(
                ok=rm_nocwd == "deny" and lp_main == "deny",
                line=f"exp deny/deny got {rm_nocwd}/{lp_main}  [git-sel  ]  GIT_DIR keeps deny precedence",
            )


def git_overlap_header_cases(report: Callable[..., None]) -> None:
    """Verify overlapping git headers are skipped without gating fail-closed checks on command_index."""
    contract, git_no_verify, git_push_delete, git_writes = _import_guard(
        "contract", "git_no_verify", "git_push_delete", "git_writes"
    )
    found_writes = git_writes.writes(
        ["git", "-C", "git", "push", "--force-with-lease", "origin", "feat"], CWD
    )
    report(
        ok=found_writes == [("push", 0, 4)] and len(found_writes) == 1,
        line=f"exp [('push', 0, 4)] got {found_writes!r}  [git-ovlp ]  git_writes -C git single entry",
    )
    pushed_direct = git_push_delete.pushed(["git", "-C", "git", "push", "origin", ":feat"], CWD)
    pushed_wrapped = git_push_delete.pushed(
        ["env", "FOO=1", "git", "-C", "git", "push", "origin", ":feat"], CWD
    )
    pushed_sub = git_push_delete.pushed(["echo", "git", "-C", "foo", "git", "push", "origin", ":feat"], CWD)
    report(
        ok=pushed_direct == [4] and pushed_wrapped == [6] and pushed_sub == [6],
        line=(
            f"exp [4]/[6]/[6] got {pushed_direct}/{pushed_wrapped}/{pushed_sub}  "
            "[git-ovlp ]  git_push_delete overlapping and wrapped headers"
        ),
    )
    nv_calls = [0]
    orig_sub = git_no_verify.subcommand

    def counted_sub(*args: Any, **kwargs: Any) -> tuple[int, bool]:
        nv_calls[0] += 1
        return orig_sub(*args, **kwargs)

    with mock.patch.object(git_no_verify, "subcommand", side_effect=counted_sub):
        nv_verdict = git_no_verify.check(contract.Call("shell", "git -C git commit -n -m x", (), CWD, "main"))
        nv_ok = git_no_verify.check(contract.Call("shell", "git -C git commit -m ok", (), CWD, "main"))
    del_verdict = git_push_delete.check(
        contract.Call("shell", "env FOO=1 git -C git push origin :feat", (), CWD, "main")
    )
    report(
        ok=nv_verdict.decision == "deny"
        and nv_ok.decision == "pass"
        and nv_calls[0] == 2
        and del_verdict.decision == "ask",
        line=(
            f"exp deny/pass/2/ask got {nv_verdict.decision}/{nv_ok.decision}/"
            f"{nv_calls[0]}/{del_verdict.decision}  "
            "[git-ovlp ]  git_no_verify single header and wrapped git_push_delete"
        ),
    )
    dollar_operand = git_writes.writes(
        ["git", "-C", "$HOME/git", "push", "--force-with-lease", "origin", "feat"], CWD
    )
    report(
        ok=dollar_operand == [("push", 0, 4)],
        line=f"exp [('push', 0, 4)] got {dollar_operand!r}  [git-ovlp ]  git_writes -C $HOME/git",
    )
    for command in (
        "echo git -c alias.x=y -C `/usr/bin/git commit -n -m x`",
        "echo git -c alias.x=y -C `foo -C /usr/bin/git commit -n -m x`",
        "echo git -c alias.x=y -C <(/usr/bin/git commit -n -m x)",
        "echo git -c alias.x=y -C >(/usr/bin/git commit -n -m x)",
        "echo git -c alias.x=y -C $( -C /usr/bin/git commit -n -m x)",
    ):
        got = git_no_verify.check(contract.Call("shell", command, (), CWD, "main")).decision
        report(ok=got == "deny", line=f"exp deny got {got}  [git-ovlp ]  nested commit {command!r}")
    git_parse, shell = _import_guard("git_parse", "shell")
    direct_dollar = [
        idx
        for idx, _ in git_parse.git_invocations(
            ["echo", "git", "-c", "alias.x=y", "-C", "$", "-C", "/usr/bin/git", "commit", "-n"]
        )
    ]
    wb_words, wb_marks = git_parse.words_with_boundaries(shell.lex("a <(/usr/bin/git b); c", "bash"))
    pb_parts = git_parse.parts_with_boundaries(shell.lex("cd /a; git -C <(/usr/bin/git b)", "bash"))
    report(
        ok=direct_dollar == [1, 7]
        and wb_words == ["a", "/usr/bin/git", "b", "c"]
        and wb_marks == frozenset({1, 3})
        and pb_parts == [(["cd", "/a"], frozenset()), (["git", "-C", "/usr/bin/git", "b"], frozenset({2}))],
        line=(
            f"exp [1, 7]/marks{{1,3}}/2 parts got {direct_dollar}/{wb_marks}/{pb_parts!r}  "
            "[git-ovlp ]  words_with_boundaries, parts_with_boundaries, and trailing $"
        ),
    )


def git_non_truncating_cases(report: Callable[..., None]) -> None:
    """Verify `parse_global` and `summarize_global` keep options and subcommands past `$`/`\\``/`<(`."""
    (
        agentbox_worktree,
        contract,
        git_archive_output,
        git_no_verify,
        git_parse,
        git_writes,
        no_blind_stage,
        rm_scope,
        sandbox_semantics,
    ) = _import_guard(
        "agentbox_worktree",
        "contract",
        "git_archive_output",
        "git_no_verify",
        "git_parse",
        "git_writes",
        "no_blind_stage",
        "rm_scope",
        "sandbox_semantics",
    )
    wt = R + "/.worktrees/Own-pushed"
    worktrees = pathlib.Path(R, ".worktrees").resolve().parts
    env = {**CLEAN, "HOME": HOME, "AGENTBOX": "1", "GIT_DIR": FIXTURE.name + "/evil"}
    with (
        mock.patch.dict(os.environ, env, clear=True),
        mock.patch.object(rm_scope, "WORKTREES", worktrees),
        mock.patch.object(rm_scope, "HOME", HOME),
    ):
        guard_checks = (
            ("nbs_dollar", no_blind_stage, "git -C /a$ add -A", CWD, "deny"),
            ("arch_dollar", git_archive_output, "git -C /a$ archive -o out.tar HEAD", CWD, "deny"),
            ("rm_dollar_gitdir", rm_scope, "git -C /a$ rm README.md", wt, "ask"),
            ("rm_gitdir_opt_dollar", rm_scope, "git --git-dir=/a$ rm README.md", wt, "ask"),
            ("ab_bt", agentbox_worktree, "git -C `pwd` worktree add x", CWD, "deny"),
            ("ab_dollar", agentbox_worktree, "git -C /a$ worktree add x", CWD, "deny"),
            ("nv_proc_commit", git_no_verify, "git -C <(true) commit -n -m x", CWD, "deny"),
            ("nv_proc_hp", git_no_verify, "git -C <(true) -c core.hooksPath=/evil commit -m x", CWD, "deny"),
            ("nv_bt_commit", git_no_verify, "git -C `pwd` commit -n -m x", CWD, "deny"),
            ("nv_bt_hp", git_no_verify, "git -C `pwd` -c core.hooksPath=/evil commit -m x", CWD, "deny"),
            ("nv_dollar_commit", git_no_verify, "git -C /a$ commit -n -m x", CWD, "deny"),
            ("nv_hp_bt", git_no_verify, "git -c core.hooksPath=`id` commit -m x", CWD, "deny"),
            (
                "nv_cfgenv_eq_dollar",
                git_no_verify,
                "git --config-env=core.hooksPath=HOOK$ commit -m x",
                CWD,
                "deny",
            ),
            (
                "nv_cfgenv_sp_dollar",
                git_no_verify,
                "git --config-env core.hooksPath=HOOK$ commit -m x",
                CWD,
                "deny",
            ),
            ("nv_hp_bt_push", git_no_verify, "git -c core.hooksPath=`id` push origin feat", CWD, "deny"),
        )
        for label, mod, command, cwd_arg, want in guard_checks:
            got = mod.check(contract.Call("shell", command, (), cwd_arg, "main")).decision
            report(ok=got == want, line=f"exp {want} got {got}  [git-ntrc ]  {label}: {command!r}")
    sbox_bt = sandbox_semantics.git_subcommand(["-C", "`pwd`", "commit"])
    sbox_dollar = sandbox_semantics.git_subcommand(["-C", "/a$", "commit"])
    repo_bt = git_writes.repository_of(["git", "-C", "`pwd`", "--git-dir=/other", "push"], "/work")
    report(
        ok=sbox_bt == "commit" and sbox_dollar == "commit" and repo_bt == "/other",
        line=(
            f"exp commit/commit//other got {sbox_bt!r}/{sbox_dollar!r}/{repo_bt!r}  "
            "[git-ntrc ]  sandbox_semantics and repository_of non-truncating parse_global"
        ),
    )
    fwd = ["git", "-c", "alias.p=push", "-c", "core.hooksPath=/x", "--git-dir=/y", "-c", "u.n=a", "status"]
    rev = ["git", "-P", "--git-dir=/y", "-c", "core.hooksPath=/x", "-c", "alias.p=push", "status"]
    s_fwd = git_parse.summarize_global(fwd)[1]
    s_rev = git_parse.summarize_global(rev)[1]
    s_none = git_parse.summarize_global(["git", "-C", "/a", "status"])[1]
    report(
        ok=s_fwd.subcommand == "status"
        and s_fwd.subcommand_index == 8
        and s_fwd.has_alias
        and s_fwd.has_hooks_path
        and s_fwd.has_other_config
        and s_fwd.elsewhere
        and s_rev.subcommand == "status"
        and s_rev.subcommand_index == 7
        and s_rev.has_alias
        and s_rev.has_hooks_path
        and s_rev.has_other_config
        and s_rev.elsewhere
        and not (s_none.has_alias or s_none.has_hooks_path or s_none.has_other_config or s_none.elsewhere),
        line=(
            f"exp full summary flags on fwd/rev got {s_fwd!r} / {s_rev!r}  "
            "[git-ntrc ]  summarize_global DP propagation"
        ),
    )


def git_boundary_cases(report: Callable[..., None]) -> None:
    """Verify `git_invocations` boundary stops, `Quoted` handling, and boundaries forwarding."""
    contract, git_no_verify, git_parse, git_push_delete, git_writes, shell = _import_guard(
        "contract", "git_no_verify", "git_parse", "git_push_delete", "git_writes", "shell"
    )
    bnd_hit = [
        idx for idx, _ in git_parse.git_invocations(["git", "-C", "/usr/bin/git", "status"], boundaries={2})
    ]
    bnd_miss = [idx for idx, _ in git_parse.git_invocations(["git", "-C", "/usr/bin/git", "status"])]
    bt_hit = [idx for idx, _ in git_parse.git_invocations(["git", "-C", "`/usr/bin/git", "status"])]
    q_bt = [
        idx for idx, _ in git_parse.git_invocations(["git", "-C", shell.Quoted("`/usr/bin/git"), "status"])
    ]
    q_dollar = [
        idx
        for idx, _ in git_parse.git_invocations(
            ["git", "-C", shell.Quoted("x$"), "-C", "/usr/bin/git", "status"]
        )
    ]
    report(
        ok=bnd_hit == [0, 2] and bnd_miss == [0] and bt_hit == [0, 2] and q_bt == [0, 2] and q_dollar == [0],
        line=(
            f"exp [0,2]/[0]/[0,2]/[0,2]/[0] got {bnd_hit}/{bnd_miss}/{bt_hit}/{q_bt}/{q_dollar}  "
            "[git-bnd  ]  git_invocations boundary stops and Quoted guard"
        ),
    )
    for command in (
        'echo git -c alias.x=y -C `/usr/bin/gi"t" commit -n -m x`',
        'echo git -c alias.x=y -C ""`/usr/bin/git commit -n -m x`',
        "echo git -c alias.x=y -C ''`/usr/bin/git commit -n -m x`",
        'echo git -c alias.x=y -C "foo"`/usr/bin/git commit -n -m x`',
    ):
        got = git_no_verify.check(contract.Call("shell", command, (), CWD, "main")).decision
        report(ok=got == "deny", line=f"exp deny got {got}  [git-bnd  ]  backtick boundary {command!r}")
    for command in (
        "git -C 'dir$' push origin feat",
        "git -C 'a`b' push origin feat",
        "git -C '`/usr/bin/git' status",
    ):
        got = git_writes.check(contract.Call("shell", command, (), CWD, "main")).decision
        report(ok=got == "pass", line=f"exp pass got {got}  [git-bnd  ]  quoted boundary {command!r}")
    nv_q_status = git_no_verify.check(
        contract.Call("shell", "git -C '`/usr/bin/git' status", (), CWD, "main")
    ).decision
    report(
        ok=nv_q_status == "pass",
        line=f"exp pass got {nv_q_status}  [git-bnd  ]  git_no_verify quoted backtick status",
    )
    nv_opt_sub = git_no_verify.check(
        contract.Call("shell", "echo git -c alias.x=y <(-C /usr/bin/git commit -n -m x)", (), CWD, "main")
    ).decision
    sub_end = git_writes.subcommand(["git", "-C", "/a"], 0, CWD, head=0)
    sub_alias_end = git_writes.subcommand(["git", "-c", "alias.p=push"], 0, CWD, head=0)
    wb_redir = git_parse.words_with_boundaries(shell.lex("a &>/dev/null git", "bash"))
    wb_append = git_parse.words_with_boundaries(shell.lex("a &>>/dev/null git", "bash"))
    report(
        ok=nv_opt_sub == "deny"
        and sub_end == (3, False)
        and sub_alias_end == (3, True)
        and wb_redir == (["a", "/dev/null", "git"], frozenset())
        and wb_append == (["a", "/dev/null", "git"], frozenset()),
        line=(
            f"exp deny/(3,False)/(3,True)/empty got {nv_opt_sub}/{sub_end}/{sub_alias_end}/"
            f"{wb_redir[1]}/{wb_append[1]}  [git-bnd  ]  subcommand tail and &> redirection"
        ),
    )
    cfg_words = ["echo", "git", "-C", "GIT_CONFIG_GLOBAL=/evil", "-C", "/usr/bin/git", "myalias"]
    with mock.patch.object(git_writes, "alias_writes", return_value=False):
        w_bnd = git_writes.writes(cfg_words, CWD, boundaries=frozenset({3}))
        w_nobnd = git_writes.writes(cfg_words, CWD)
        pd_bnd = git_push_delete.check(
            contract.Call(
                "shell",
                "echo git -C <(GIT_CONFIG_GLOBAL=/evil -C /usr/bin/git myalias origin :feat)",
                (),
                CWD,
                "main",
            )
        ).decision
        pr_cmd = (
            "echo git -C <(GIT_CONFIG_GLOBAL=/evil -C /usr/bin/git myalias --force-with-lease origin main)"
        )
        pr_bnd = git_writes.push_refusal(shell.lex(pr_cmd, "bash"), CWD)
        mw_bnd = git_writes.moved_write(
            shell.lex(
                f"cd {FIXTURE.name}/other && echo git -C <(GIT_CONFIG_GLOBAL=/evil -C /usr/bin/git myalias)",
                "bash",
            ),
            CWD,
        ).decision
    ctx_cfg = git_writes.writes(["git", "p"], CWD, configured_before=True)
    ctx_head = git_writes.writes(["git", "myalias"], None)
    report(
        ok=w_bnd == [("cherry-pick", 5, 7)]
        and w_nobnd == []
        and pd_bnd == "ask"
        and pr_bnd is not None
        and pr_bnd.decision == "deny"
        and mw_bnd == "ask"
        and ctx_cfg == [("cherry-pick", 0, 2)]
        and ctx_head == [("cherry-pick", 0, 2)],
        line=(
            f"exp [(cp,5,7)]/[]/ask/deny/ask got {w_bnd}/{w_nobnd}/{pd_bnd}/"
            f"{None if pr_bnd is None else pr_bnd.decision}/{mw_bnd}  "
            "[git-bnd  ]  boundaries forwarding in git_push_delete and git_writes"
        ),
    )


def git_linear_dp_cases(report: Callable[..., None]) -> None:
    """Verify O(N) DP tables in `git_no_verify` and `git_writes.RepositoryResolver`."""
    git_no_verify, git_writes = _import_guard("git_no_verify", "git_writes")
    push_seq = ["-o", "--no-verify", "--repo", "--no-verify", "origin", "--no-veri", "--", "--no-verify"]
    p_table = git_no_verify.push_flags(push_seq)
    p_match = all(p_table[i] == git_no_verify.push_flag(push_seq[i:]) for i in range(len(push_seq) + 1))
    commit_seq = ["-m", "-n", "--message", "-n", "-Sfoo", "-am", "-n", "-an", "--", "-n"]
    c_table = git_no_verify.commit_flags(commit_seq)
    c_match = all(c_table[i] == git_no_verify.commit_flag(commit_seq[i:]) for i in range(len(commit_seq) + 1))
    report(
        ok=p_match
        and c_match
        and p_table[0] == "--no-veri"
        and p_table[6] is None
        and c_table[0] == "-an"
        and c_table[2] == "-an"
        and c_table[8] is None
        and git_no_verify.push_flags(["-o"]) == [None, None],
        line=f"exp True/True got {p_match}/{c_match}  [git-dp   ]  push_flags and commit_flags match",
    )
    res = git_writes.RepositoryResolver
    r_rel = res(["git", "-C", "a", "-p", "-C", "b", "myalias"], "/work").at(1)
    r_abs = res(["git", "-C", "old", "--git-dir=/abs", "-C", "sub", "myalias"], "/work").at(1)
    r_none = res(["git", "-C", "$", "-C", "sub", "myalias"], "/work").at(1)
    r_recover = res(["git", "-C", "`pwd`", "--git-dir=/other", "push"], "/work").at(1)
    r_empty = res(["git", "-C", "", "myalias"], "/work").at(1)
    r_nodir = res(["git", "-C", "sub", "myalias"], None).at(1)
    r_nodir_abs = res(["git", "-C", "/abs", "myalias"], None).at(1)
    report(
        ok=r_rel == "/work/a/b"
        and r_abs == "/abs/sub"
        and r_none is None
        and r_recover == "/other"
        and r_empty is None
        and r_nodir is None
        and r_nodir_abs == "/abs",
        line=(
            f"exp /work/a/b|/abs/sub|None|/other|None|None|/abs got "
            f"{r_rel}|{r_abs}|{r_none}|{r_recover}|{r_empty}|{r_nodir}|{r_nodir_abs}  "
            "[git-dp   ]  RepositoryResolver cases"
        ),
    )


def git_scaling_cases(report: Callable[..., None]) -> None:
    """Verify O(N) call counts and linear scaling across boundary-split `git` chains."""
    contract, git_no_verify, git_parse, git_push_delete, git_writes, shell = _import_guard(
        "contract", "git_no_verify", "git_parse", "git_push_delete", "git_writes", "shell"
    )
    chain_words = ["echo", *(["git", "-C", "$", "-C"] * 12), "/usr/bin/git", "myalias"]
    chain_push = ["echo", *(["git", "-C", "$", "-C"] * 12), "/usr/bin/git", "push", "--no-verify"]
    chain_commit = ["echo", *(["git", "-C", "$", "-C"] * 12), "/usr/bin/git", "commit", "-m", "ok"]
    chain_unk = ["echo", *(["git", "-C", "$", "-C"] * 12), "/usr/bin/git", "pus{h,}", "--no-verify"]
    parse_calls: list[int] = []
    pf_calls: list[int] = []
    cf_calls: list[int] = []
    repo_calls: list[int] = []
    pv_calls: list[int] = []
    orig_parse = git_parse.parse_global
    orig_pf = git_no_verify.push_flag
    orig_cf = git_no_verify.commit_flag
    orig_repo = git_writes.repository_of

    def counted(fn: Callable[..., Any], log: list[int]) -> Callable[..., Any]:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            log.append(1)
            return fn(*args, **kwargs)

        return wrapper

    with (
        mock.patch.object(git_parse, "parse_global", side_effect=counted(orig_parse, parse_calls)),
        mock.patch.object(git_writes, "parse_global", side_effect=counted(orig_parse, parse_calls)),
        mock.patch.object(git_no_verify, "parse_global", side_effect=counted(orig_parse, parse_calls)),
        mock.patch.object(git_no_verify, "push_flag", side_effect=counted(orig_pf, pf_calls)),
        mock.patch.object(git_no_verify, "commit_flag", side_effect=counted(orig_cf, cf_calls)),
        mock.patch.object(git_writes, "repository_of", side_effect=counted(orig_repo, repo_calls)),
        mock.patch.object(git_writes, "alias_writes", return_value=False),
    ):
        git_writes.writes(chain_words, CWD)
        git_push_delete.pushed(chain_words, CWD)
        nv_p = git_no_verify.verdict_of(tuple(("word", w) for w in chain_push), CWD).decision
        nv_c = git_no_verify.verdict_of(tuple(("word", w) for w in chain_commit), CWD).decision
        nv_u = git_no_verify.verdict_of(tuple(("word", w) for w in chain_unk), CWD).decision
        nv_cfg = git_no_verify.verdict_of(shell.lex("git -c user.name=a push --no-verify", "bash"), CWD)
        with mock.patch.object(
            git_no_verify, "push_verdict", side_effect=counted(lambda *_a: contract.PASS, pv_calls)
        ):
            nv_dedup = git_no_verify.verdict_of(tuple(("word", w) for w in chain_push), CWD).decision
    rel_words = ["echo", *(["git", "-C", "x", "-C"] * 40), "git", "myalias"]
    rel_bounds = frozenset(range(3, len(rel_words) - 2, 4))
    with mock.patch.object(git_writes, "alias_writes", return_value=False):
        rel_writes = git_writes.writes(rel_words, CWD, boundaries=rel_bounds)
    nv_d_cmd = "echo " + " ".join(["git -C $ -C"] * 250) + " /usr/bin/git push --no-verify"
    nv_p_cmd = "echo " + " ".join(["git -C <(x) -C"] * 250) + " /usr/bin/git push --no-verify"
    my_cmd = "echo " + " ".join(["git -C <(x) -C"] * 250) + " /usr/bin/git myalias"
    nv_d = git_no_verify.check(contract.Call("shell", nv_d_cmd, (), CWD, "main")).decision
    nv_proc = git_no_verify.check(contract.Call("shell", nv_p_cmd, (), CWD, "main")).decision
    with mock.patch.object(git_writes, "alias_writes", return_value=False):
        my_v = git_writes.check(contract.Call("shell", my_cmd, (), CWD, "main")).decision
    nv_cfg_ok = (
        nv_cfg.decision == "deny" and "sets configuration that the check does not read" in nv_cfg.reason
    )
    report(
        ok=len(parse_calls) == 0
        and len(pf_calls) == 0
        and len(cf_calls) == 0
        and len(repo_calls) == 0
        and len(pv_calls) == 2
        and nv_p == "deny"
        and nv_c == "pass"
        and nv_u == "deny"
        and nv_cfg_ok
        and nv_dedup == "pass"
        and bool(rel_writes)
        and nv_d == "deny"
        and nv_proc == "deny"
        and my_v == "pass",
        line=(
            f"exp 0/0/0/0/2/deny/pass/deny/cfg/pass/fc/deny/deny/pass got "
            f"{len(parse_calls)}/{len(pf_calls)}/{len(cf_calls)}/{len(repo_calls)}/{len(pv_calls)}/"
            f"{nv_p}/{nv_c}/{nv_u}/{nv_cfg_ok}/{nv_dedup}/{len(rel_writes)}/{nv_d}/{nv_proc}/{my_v}  "
            "[git-dp   ]  O(N) DP call counts and scaling"
        ),
    )


def git_no_verify_dp_edge_cases(report: Callable[..., None]) -> None:
    """Verify `git_no_verify` tail-alias clamping and `OverBudget` repository fallback."""
    contract, git_no_verify, git_writes = _import_guard("contract", "git_no_verify", "git_writes")
    tail_alias = git_no_verify.verdict_of(
        (("word", "git"), ("word", "-c"), ("word", "alias.p=push")), CWD
    ).decision
    rel_push = ["echo", *(["git", "-C", "x", "-C"] * 40), "git", "push", "--no-verify"]
    rel_bounds = frozenset(range(3, len(rel_push) - 3, 4))
    seen_repos: list[object] = []
    rel_ctx = git_writes.PartContext(
        CWD,
        len(rel_push),
        git_writes.command_index(rel_push),
        git_writes.RepositoryResolver(rel_push, CWD),
    )

    def record_push(_cmd: str, _flag: str, _args: list[str], repo: object) -> Any:
        seen_repos.append(repo)
        return contract.PASS

    with mock.patch.object(git_no_verify, "push_verdict", side_effect=record_push):
        rel_nv = git_no_verify._part_verdict(" ".join(rel_push), rel_push, rel_ctx, rel_bounds, len(rel_push))
    repos_valid = None in seen_repos and all(repo is None or isinstance(repo, str) for repo in seen_repos)
    report(
        ok=tail_alias == "pass" and rel_nv.decision == "pass" and repos_valid,
        line=(
            f"exp pass/pass/True got {tail_alias}/{rel_nv.decision}/{repos_valid}  "
            "[git-dp   ]  git_no_verify tail alias and OverBudget repository fallback"
        ),
    )


def gh_flag_parser_cases(report: Callable[..., None]) -> None:
    """Verify shared Cobra/pflag parser across gh_watch_interval, gh_pr_create, and gh_api_writes."""
    contract, gh_api_writes, gh_flags, gh_pr_create, gh_watch_interval = _import_guard(
        "contract", "gh_api_writes", "gh_flags", "gh_pr_create", "gh_watch_interval"
    )
    for args, want in (
        (["-fi", "60"], "60"),
        (["-fi60"], "60"),
        (["-fi=60"], "60"),
        (["-wi", "60"], "60"),
        (["-wi60"], "60"),
        (["-i="], "="),
        (["--", "-i", "60"], None),
        (["-R", "org/repo", "--interval=60"], "60"),
        (["-R", "-i", "60"], None),
        (["-i", "60", "-fi", "10"], "10"),
        (["123", "-" + "x" * 65536, "--interval", "60"], "60"),
    ):
        got = gh_watch_interval.interval(args)
        label = args if len(str(args)) < 80 else f"long-cluster(len={len(args[1])})"
        report(ok=got == want, line=f"exp {want!r} got {got!r}  [gh_flags ]  interval({label!r})")
    for command, want in (
        ("gh run watch 123 -fi 60", "pass"),
        ("gh run watch 123 -fi60", "pass"),
        ("gh run watch 123 -fi 10", "deny"),
        ("gh run watch 1 -i 030", "deny"),
        ("gh run watch 1 -wi030", "deny"),
        ("gh run watch 1 -wi30", "pass"),
        ("gh run watch 1 --interval 060", "deny"),
        ("gh run watch 123 -- -i 60", "deny"),
        ("gh pr checks 7 --watch -wi 60", "pass"),
        ("gh pr checks 7 --watch -wi60", "pass"),
        ("gh pr checks 7 --watch -wi 10", "deny"),
        ("gh pr checks 7 --watch -wi030", "deny"),
        ("gh pr checks 7 --watch -wi30", "pass"),
        ("gh pr checks 7 --watch -wi" + "9" * 4400, "deny"),
        ("gh run watch 1 -i " + "9" * 19, "deny"),
        ("gh run watch 1 -i " + "9" * 18, "pass"),
        ("gh run watch 1 -i +60", "deny"),
        ("gh pr checks 7 --watch=false", "pass"),
        ("gh pr checks 7 --watch=0", "pass"),
        ("gh pr checks 7 --watch=f", "pass"),
        ("gh pr checks 7 --watch=F", "pass"),
        ("gh pr checks 7 --watch=False", "pass"),
        ("gh pr checks 7 --watch=FALSE", "pass"),
        ("gh pr checks 7 --watch=true", "deny"),
        ("gh pr checks 7 --watch=1", "deny"),
        ("gh pr checks 7 --watch=true --interval 60", "pass"),
        ("gh pr checks 7 --watch --watch=false", "pass"),
        ("gh pr checks 7 --watch=false --watch", "deny"),
        ("gh pr checks 7 -- --watch", "pass"),
        ("gh pr checks 7 -q --watch", "pass"),
    ):
        got = gh_watch_interval.check(contract.Call("shell", command, (), CWD, "main")).decision
        label = command if len(command) < 100 else f"{command[:36]}...({len(command)} chars)"
        report(ok=got == want, line=f"exp {want} got {got}  [gh_flags ]  watch {label!r}")
    pr_stopped = gh_pr_create.repositories(["--", "-R", "own-org/repo"])
    pr_bool_cluster = gh_pr_create.option_values(["-d=false", "-R", "own-org/repo"], "a", "assignee")
    pr_clustered = gh_pr_create.repositories(["-d=false", "-dR=own-org/repo"])
    report(
        ok=pr_stopped == [] and pr_bool_cluster == [] and pr_clustered == ["own-org/repo"],
        line=(
            f"exp []/[]/['own-org/repo'] got {pr_stopped}/{pr_bool_cluster}/{pr_clustered}  "
            "[gh_flags ]  gh_pr_create -- stop and short bool=val"
        ),
    )
    api_unread = gh_api_writes.request(["-i=", "repos/o/r"])
    api_stopped = gh_api_writes.request(["--", "-X", "DELETE"])
    api_empty_req = gh_api_writes.request(["--method=", "repos/o/r"])
    api_method_empty = gh_api_writes.check(
        contract.Call("shell", "gh api --method= repos/o/r", (), CWD, "main")
    )
    api_unread_verdict = gh_api_writes.check(contract.Call("shell", "gh api -i= repos/o/r", (), CWD, "main"))
    lone_dash = list(gh_flags.parse_flags(["-"], frozenset()))
    report(
        ok=api_unread.unread == "-i="
        and api_unread_verdict.decision == "ask"
        and api_stopped.method == "GET"
        and api_stopped.endpoint == "-X"
        and api_empty_req.method == ""
        and api_empty_req.endpoint == "repos/o/r"
        and api_method_empty.decision == "ask"
        and lone_dash == [gh_flags.ParsedFlag("positional", None, "-")]
        and gh_flags.is_false_bool("FALSE")
        and not gh_flags.is_false_bool("true"),
        line=(
            f"exp -i=/ask/GET/-X/''/repos/o/r/ask got {api_unread.unread!r}/{api_unread_verdict.decision}/"
            f"{api_stopped.method}/{api_stopped.endpoint!r}/{api_empty_req.method!r}/"
            f"{api_empty_req.endpoint!r}/{api_method_empty.decision}  "
            "[gh_flags ]  gh_api_writes -i=, --, --method=, lone -"
        ),
    )


def dir_track_unit_cases(report: Callable[..., None]) -> None:
    """Verify shared cd, pushd, popd parsing and real-mode logical symlink handling in dir_track."""
    (dir_track, paths) = _import_guard("dir_track", "paths")
    for words, want_target, want_logical, want_physical, want_dialect in (
        (["cd"], "~", False, False, False),
        (["cd", "--"], "~", False, False, False),
        (["cd", "-L"], "~", True, False, False),
        (["cd", "-P"], "~", False, True, False),
        (["cd", "-q"], "~", False, False, True),
        (["cd", "/repo"], "/repo", False, False, False),
        (["cd", "--", "/repo"], "/repo", False, False, False),
        (["cd", "-P", "/repo"], "/repo", False, True, False),
        (["cd", "-L", "/repo"], "/repo", True, False, False),
        (["cd", "-LP", "--", "/repo"], "/repo", False, True, False),
        (["cd", "-PL", "--", "/repo"], "/repo", True, False, False),
        (["cd", "-Pe", "/repo"], "/repo", False, True, True),
        (["cd", "-Le", "/repo"], "/repo", True, False, True),
        (["cd", "-e", "/repo"], "/repo", False, False, True),
        (["cd", "-@", "/repo"], "/repo", False, False, True),
        (["cd", "-q", "/repo"], "/repo", False, False, True),
        (["cd", "-s", "/repo"], "/repo", False, False, True),
        (["cd", "-q", "-s", "-@", "/repo"], "/repo", False, False, True),
        (["cd", "--", "-P"], "-P", False, False, False),
        (["cd", "--", "-q"], "-q", False, False, False),
        (["cd", "--", "--"], "--", False, False, False),
        (["cd", "--", "+1"], "+1", False, False, False),
        (["cd", "-"], None, False, False, False),
        (["cd", "--", "-"], None, False, False, False),
        (["cd", "-P", "-"], None, False, False, False),
        (["cd", "-Z", "/repo"], None, False, False, False),
        (["cd", "--bad", "/repo"], None, False, False, False),
        (["cd", "-1"], None, False, False, False),
        (["cd", "+1"], None, False, False, False),
        (["cd", "old", "new"], None, False, False, False),
        (["cd", "--", "a", "b"], None, False, False, False),
        ([], None, False, False, False),
    ):
        move = dir_track.cd_move(words)
        target = dir_track.cd_target(words)
        report(
            ok=(
                move.target == want_target
                and move.logical is want_logical
                and move.physical is want_physical
                and move.dialect_flag is want_dialect
                and target == want_target
            ),
            line=(
                f"exp ({want_target!r}, {want_logical}, {want_physical}, {want_dialect}) "
                f"got ({move.target!r}, {move.logical}, {move.physical}, {move.dialect_flag})  "
                f"[dir_track]  cd_move({words!r})"
            ),
        )
    for words, want_kind, want_target in (
        (["pushd"], "swap", None),
        (["pushd", "--"], "swap", None),
        (["pushd", "/repo"], "push", "/repo"),
        (["pushd", "--", "/repo"], "push", "/repo"),
        (["pushd", "--", "-n"], "push", "-n"),
        (["pushd", "--", "+1"], "push", "+1"),
        (["pushd", "-"], "unknown", None),
        (["pushd", "--", "-"], "unknown", None),
        (["pushd", "+1"], "unknown", None),
        (["pushd", "-n", "."], "unknown", None),
        (["pushd", "a", "b"], "unknown", None),
        (["pushd", "--", "a", "b"], "unknown", None),
        (["pushd", ""], "unknown", None),
    ):
        got = dir_track.pushd_move(words)
        report(
            ok=got.kind == want_kind and got.target == want_target,
            line=(
                f"exp ({want_kind!r}, {want_target!r}) got ({got.kind!r}, {got.target!r})  "
                f"[dir_track]  pushd_move({words!r})"
            ),
        )
    for words, want_kind in (
        (["popd"], "pop"),
        (["popd", "--"], "pop"),
        (["popd", "-n"], "drop"),
        (["popd", "-n", "--"], "drop"),
        (["popd", "+1"], "unknown"),
        (["popd", "-1"], "unknown"),
        (["popd", "foo"], "unknown"),
        (["popd", "-n", "+1"], "unknown"),
    ):
        got = dir_track.popd_move(words)
        report(
            ok=got.kind == want_kind and got.target is None,
            line=f"exp {want_kind!r} got {got.kind!r}  [dir_track]  popd_move({words!r})",
        )
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td).resolve()
        sub = root / "a" / "b"
        sub.mkdir(parents=True)
        (root / "link").symlink_to(sub)
        base = paths.place(str(root), "real")
        logical_link = dir_track.resolve_real(base, "link/..", logical=True)
        physical_link = dir_track.resolve_real(base, "link/..", logical=False)
        logical_plain = dir_track.resolve_real(base, "a/b/..", logical=True)
        rel_none = dir_track.resolve_real(None, "a", logical=False)
        abs_plain = dir_track.resolve_real(None, str(root / "a"), logical=True)
        abs_link = dir_track.resolve_real(None, str(root / "link"), logical=True)
        glob_targets = ("a*", "a?", "a[bc]", f"{root}/*", f"{root}/?", f"{root}/[a]")
        glob_none = all(
            dir_track.resolve_real(base, target, logical=logical) is None
            for target in glob_targets
            for logical in (False, True)
        )
        report(
            ok=(
                logical_link is None
                and physical_link is not None
                and physical_link.text() == str(root / "a")
                and logical_plain is not None
                and logical_plain.text() == str(root / "a")
                and rel_none is None
                and abs_plain is not None
                and abs_plain.text() == str(root / "a")
                and abs_link is None
            ),
            line="[dir_track]  resolve_real logical symlink fail-closed and plain/physical success",
        )
        report(
            ok=glob_none,
            line="[dir_track]  resolve_real returns None on unresolved glob metacharacters (* ? [)",
        )


def dir_track_consumer_cases(report: Callable[..., None]) -> None:
    """Verify rm_scope, no_shell_file_write, sandbox_semantics, and git_writes use dir_track."""
    (contract, git_writes, no_shell_file_write, paths, rm_scope, sandbox_semantics, shell) = _import_guard(
        "contract",
        "git_writes",
        "no_shell_file_write",
        "paths",
        "rm_scope",
        "sandbox_semantics",
        "shell",
    )
    home = str(pathlib.Path.home())
    scratch = f"{home}/Research/.scratch/t"
    base = rm_scope.place(scratch, "real")
    expected_home = rm_scope.place(home, "real").head
    rm_dd = rm_scope.change_directory(["cd", "--", home], base)
    rm_p = rm_scope.change_directory(["cd", "-P", home], base)
    rm_lp = rm_scope.change_directory(["cd", "-LP", "--", home], base)
    rm_two = rm_scope.change_directory(["cd", "old", "new"], base)
    rm_dash = rm_scope.change_directory(["cd", "-"], base)
    rm_dd_dash = rm_scope.change_directory(["cd", "--", "-"], base)
    rm_bad = rm_scope.change_directory(["cd", "-Z", home], base)
    rm_missing = rm_scope.change_directory(["cd", "--", "sub"], rm_scope.MISSING)
    rm_deny = rm_scope.check(contract.Call("shell", f"cd -- {home} && rm -rf target", (), scratch, "main"))
    rm_pushd_dd = rm_scope.check(
        contract.Call("shell", f"pushd -- {home} && rm -rf target", (), scratch, "main")
    )
    report(
        ok=(
            rm_dd is not None
            and not isinstance(rm_dd, rm_scope.Missing)
            and rm_dd.head == expected_home
            and rm_p is not None
            and not isinstance(rm_p, rm_scope.Missing)
            and rm_p.head == expected_home
            and rm_lp is not None
            and not isinstance(rm_lp, rm_scope.Missing)
            and rm_lp.head == expected_home
            and rm_two is None
            and rm_dash is None
            and rm_dd_dash is None
            and rm_bad is None
            and rm_missing is rm_scope.MISSING
            and rm_deny.decision == "deny"
            and rm_pushd_dd.decision == "deny"
        ),
        line="[dir_track]  rm_scope cd --/-P/-LP/old new/-/bad flag and pushd --",
    )
    p_start = paths.place("/work", "plain")
    nsw_dd = no_shell_file_write.change_directory(["cd", "--", "/repo"], p_start, {})
    nsw_p = no_shell_file_write.change_directory(["cd", "-P", "/repo"], p_start, {})
    nsw_two = no_shell_file_write.change_directory(["cd", "old", "new"], p_start, {})
    nsw_bad = no_shell_file_write.change_directory(["cd", "-Z", "/repo"], p_start, {})
    nsw_var = no_shell_file_write.change_directory(["cd", "--", "$S"], p_start, {"S": "/repo"})
    report(
        ok=(
            isinstance(nsw_dd, paths.Place)
            and nsw_dd.text() == "/repo"
            and isinstance(nsw_p, paths.Place)
            and nsw_p.text() == "/repo"
            and nsw_two is None
            and nsw_bad is None
            and isinstance(nsw_var, paths.Place)
            and nsw_var.text() == "/repo"
        ),
        line="[dir_track]  no_shell_file_write cd --/-P/old new/-Z/$var",
    )
    r_start = paths.place("/work", "real")
    sb_dd = sandbox_semantics.moved_by("cd", ["--", "/repo"], [r_start], [], either=False)
    sb_p = sandbox_semantics.moved_by("cd", ["-P", "/repo"], [r_start], [], either=False)
    sb_two = sandbox_semantics.moved_by("cd", ["old", "new"], [r_start], [], either=False)
    sb_stack: list[list[Any]] = []
    sb_push = sandbox_semantics.moved_by("pushd", ["--", "/repo"], [r_start], sb_stack, either=False)
    sb_drop = sandbox_semantics.moved_by("popd", ["-n"], sb_push, sb_stack, either=False)
    sb_after_drop = sandbox_semantics.moved_by("popd", [], sb_drop, sb_stack, either=False)
    sb_bad_pop = sandbox_semantics.moved_by("popd", ["+1"], sb_drop, [], either=False)
    sb_bad_push = sandbox_semantics.moved_by("pushd", ["-n", "."], [r_start], [], either=False)
    sb_pop_one = sandbox_semantics.moved_by(
        "popd", [], [paths.place("/var", "real")], [[r_start]], either=False
    )
    report(
        ok=(
            sb_dd[0] is not None
            and sb_dd[0].text() == "/repo"
            and sb_p[0] is not None
            and sb_p[0].text() == "/repo"
            and sb_two == [None]
            and sb_push[0] is not None
            and sb_push[0].text() == "/repo"
            and sb_drop == sb_push
            and sb_after_drop == [None]
            and sb_stack == [[None]]
            and sb_bad_pop == [None]
            and sb_bad_push == [None]
            and sb_pop_one == [r_start]
        ),
        line="[dir_track]  sandbox_semantics cd --/-P/old new and pushd/popd",
    )
    for command, want_locs in (
        ("cd -- /repo && git status", ["/repo"]),
        ("cd -P /repo && git status", ["/repo"]),
        ("cd old new && git status", [None]),
        ("cd -Z /repo && git status", [None]),
        ("pushd -- /repo && git status", ["/repo"]),
        ("pushd -n . && git status", [None]),
        ("pushd && git status", [None]),
        ("cd sub && popd && git status", [None]),
        ("cd sub && popd -n && git status", [None]),
        ("cd a && cd b && git status", ["/work/a/b"]),
    ):
        toks = shell.lex(command, "bash")
        locs = (
            [d for w, d, _ in git_writes.located_with_boundaries(toks, "/work") if "git" in w]
            if toks is not None
            else []
        )
        report(
            ok=locs == want_locs,
            line=f"exp {want_locs!r} got {locs!r}  [dir_track]  git_writes {command!r}",
        )
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td).resolve()
        sub = root / "a" / "b"
        sub.mkdir(parents=True)
        (root / "link").symlink_to(sub)
        root_place = paths.place(str(root), "real")
        rm_l = rm_scope.change_directory(["cd", "-L", "link/.."], root_place)
        rm_p_link = rm_scope.change_directory(["cd", "-P", "link/.."], root_place)
        sb_l = sandbox_semantics.moved_by("cd", ["-L", "link/.."], [root_place], [], either=False)
        sb_p_link = sandbox_semantics.moved_by("cd", ["-P", "link/.."], [root_place], [], either=False)
        report(
            ok=(
                rm_l is None
                and rm_p_link is not None
                and not isinstance(rm_p_link, rm_scope.Missing)
                and rm_p_link.text() == str(root / "a")
                and sb_l == [None]
                and sb_p_link[0] is not None
                and sb_p_link[0].text() == str(root / "a")
            ),
            line="[dir_track]  cd -L symlink fail-closed in rm_scope and sandbox_semantics",
        )


def dir_track_symlink_and_stack_cases(report: Callable[..., None]) -> None:
    """Verify cd -P physical resolution and pushd/popd stack invalidation edge cases."""
    (contract, no_shell_file_write, paths, rm_scope, sandbox_semantics) = _import_guard(
        "contract", "no_shell_file_write", "paths", "rm_scope", "sandbox_semantics"
    )
    home = str(pathlib.Path.home())
    scratch = f"{home}/Research/.scratch/t"
    for cmd, want in (
        ("pushd /tmp/a && pushd /tmp/b && popd -n && popd && rm -rf target", "ask"),
        ("pushd /tmp/a* && rm -rf target", "ask"),
        (f"cd -- {scratch}/* && rm -rf target", "ask"),
        (f"cd -- {scratch}/? && rm -rf target", "ask"),
        (f"cd -- {scratch}/[a] && rm -rf target", "ask"),
        (f"cd -P {scratch} && rm -rf target", "pass"),
    ):
        got = rm_scope.check(contract.Call("shell", cmd, (), scratch, "main")).decision
        report(ok=got == want, line=f"exp {want} got {got}  [dir_track]  rm_scope {cmd!r}")
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td).resolve()
        repo_dir = root / "repo"
        (repo_dir / ".git").mkdir(parents=True)
        sub_dir = repo_dir / "hooks"
        sub_dir.mkdir()
        work_dir = root / "work"
        work_dir.mkdir()
        link = work_dir / "link"
        link.symlink_to(sub_dir)
        for cmd, cwd, want in (
            ("pushd /tmp && pushd /var && popd -n && popd && git init", str(repo_dir), "deny"),
            (
                "pushd /tmp && pushd /var && popd -n && pushd /dev && popd && popd && git init",
                str(repo_dir),
                "deny",
            ),
            ("pushd /tmp && popd -n && git init", str(repo_dir), "pass"),
            ("pushd /tmp && pushd /var; popd && git init", str(repo_dir), "deny"),
            ("popd && git init", scratch, "pass"),
            ("pushd /var && popd && git init", scratch, "pass"),
            (f"cd -- {scratch}/* && git init child", str(repo_dir), "deny"),
            (f"cd -- {scratch}/? && git init child", str(repo_dir), "deny"),
            (f"cd -- {scratch}/[a] && git init child", str(repo_dir), "deny"),
            ("cd -P /tmp && git init child", str(repo_dir), "pass"),
        ):
            got = sandbox_semantics.work_tree_check(contract.Call("shell", cmd, (), cwd, "main")).decision
            report(ok=got == want, line=f"exp {want} got {got}  [dir_track]  sandbox_semantics {cmd!r}")
        work_place = paths.place(str(work_dir), "plain")
        p_phys = no_shell_file_write.change_directory(["cd", "-P", f"{work_dir}/link/.."], work_place, {})
        p_rel = no_shell_file_write.change_directory(["cd", "-P", "link/.."], work_place, {})
        p_plain = no_shell_file_write.change_directory(["cd", f"{work_dir}/link/.."], work_place, {})
        p_log = no_shell_file_write.change_directory(["cd", "-L", f"{work_dir}/link/.."], work_place, {})
        report(
            ok=(
                isinstance(p_phys, paths.Place)
                and p_phys.text() == str(repo_dir)
                and isinstance(p_rel, paths.Place)
                and p_rel.text() == str(repo_dir)
                and isinstance(p_plain, paths.Place)
                and p_plain.text() == str(work_dir)
                and isinstance(p_log, paths.Place)
                and p_log.text() == str(work_dir)
            ),
            line="[dir_track]  no_shell_file_write cd -P real vs plain symlink resolution",
        )
        with (
            mock.patch.object(no_shell_file_write, "SCRATCH_ROOTS", ()),
            mock.patch.object(no_shell_file_write, "SCRATCH_PREFIXES", ()),
        ):
            for cmd, want in (
                (f"cd -P {work_dir}/link/.. && echo x > notes", "deny"),
                (f"cd {work_dir}/link && cd -P .. && echo x > notes", "deny"),
                (f"cd {work_dir}/link/.. && echo x > notes", "pass"),
            ):
                got = no_shell_file_write.check(
                    contract.Call("shell", cmd, (), str(work_dir), "main")
                ).decision
                report(ok=got == want, line=f"exp {want} got {got}  [dir_track]  cd -P {cmd!r}")
        got_tmp = no_shell_file_write.check(
            contract.Call("shell", "cd -P /tmp && echo x > a.py", (), str(work_dir), "main")
        ).decision
        report(ok=got_tmp == "pass", line=f"exp pass got {got_tmp}  [dir_track]  cd -P /tmp scratch")


def extract_heredocs_cases(report: Callable[..., None]) -> None:
    """Verify shell.extract_heredocs closed-grammar parsing, placeholders, and refusals."""
    (shell,) = _import_guard("shell")
    cases_list: tuple[tuple[str, str | None, tuple[str, list[str]] | None], ...] = (
        ("cat <<EOF\nhi\nEOF\necho ok", "__heredoc_{}__", ("cat << __heredoc_0__\necho ok", ["hi"])),
        ("cat <<EOF\nhi\nEOF\necho ok", None, ("cat <<EOF\necho ok", ["hi"])),
        (
            "cat <<A <<B\nx\nA\ny\nB\necho ok",
            "__heredoc_{}__",
            ("cat << __heredoc_0__ << __heredoc_1__\necho ok", ["x", "y"]),
        ),
        ("cat <<-EOF\n\thi\n\tEOF\necho ok", "__heredoc_{}__", ("cat << __heredoc_0__\necho ok", ["hi"])),
        (
            "cat <<\\EOF\nline\\\nEOF\necho ok",
            "__heredoc_{}__",
            ("cat << __heredoc_0__\necho ok", ["line\\"]),
        ),
        ("# <<EOF\necho ok\nEOF", "__heredoc_{}__", ("# <<EOF\necho ok\nEOF", [])),
        ("# a\rb\ncat <<EOF\nhi\nEOF", None, ("# a\rb\ncat <<EOF\n", ["hi"])),
        ("# a\r(\ncat <<EOF\nhi\nEOF", None, ("# a\r(\ncat <<EOF\n", ["hi"])),
        ("echo a#<<EOF\nhi\nEOF", "__heredoc_{}__", ("echo a#<< __heredoc_0__\n", ["hi"])),
        ("julia -e 'println(1 << 2)'\njulia a.jl", None, ("julia -e 'println(1 << 2)'\njulia a.jl", [])),
        ("cat <<EOF\r\nhi\r\nEOF", None, None),
        ("cat <<EOF\nhi\vEOF", None, None),
        ("cat <<EOF\nhi\fEOF", None, None),
        ("cat <<EOF\nhi\u2028EOF", None, None),
        ("$(echo ok)\ncat <<EOF\nhi\nEOF", None, None),
        ("$[1+1]\ncat <<EOF\nhi\nEOF", None, None),
        ("${a}\ncat <<EOF\nhi\nEOF", None, None),
        ("(true)\ncat <<EOF\nhi\nEOF", None, None),
        ("[ -n x ] && cat <<EOF\nhi\nEOF", None, None),
        ("`true`\ncat <<EOF\nhi\nEOF", None, None),
        ("echo a\\\nb\ncat <<EOF\nhi\nEOF", None, None),
        ('cat <<"E\\OF"\nhi\nEOF', None, None),
        ('cat <<"$EOF"\nhi\nEOF', None, None),
        ("cat <<'EOF'x\nhi\nEOFx", None, None),
        ("cat <<EOF\nhi", None, None),
        ("echo 'open\ncat <<EOF\nhi\nEOF", None, None),
        ("cat <<EOF\nline\\\nEOF", None, None),
        ('echo "$(x)"\ncat <<EOF\nhi\nEOF', None, None),
        ("python3 - <\\\n<'PY'\nopen('README.md','w').write('x')\nPY\n", None, None),
        ("python3 - <\\\n\\\n<'PY'\nopen('README.md','w').write('x')\nPY\n", None, None),
        (
            "python3 -c 'print(1)' && echo 'a<\\\n<b'",
            None,
            ("python3 -c 'print(1)' && echo 'a<\\\n<b'", []),
        ),
        ("$(echo ok)\ncat <<<x", None, ("$(echo ok)\ncat <<<x", [])),
    )
    for command, placeholder, want in cases_list:
        got = shell.extract_heredocs(command, placeholder=placeholder)
        report(
            ok=got == want,
            line=f"exp {want!r} got {got!r}  [heredoc  ]  extract_heredocs({command!r})",
        )


def no_shell_file_write_heredoc_cases(report: Callable[..., None]) -> None:
    """Verify no_shell_file_write closed-grammar heredocs and non-destructive fallback."""
    (contract, no_shell_file_write) = _import_guard("contract", "no_shell_file_write")
    work = "/work"
    for command, want in (
        ("# <<EOF\necho pwn > README.md\nEOF", "deny"),
        ("$(echo ok)\n# <<EOF\necho pwn > README.md\nEOF", "deny"),
        ("$(echo ok)\necho ok # <<EOF\necho pwn > README.md\nEOF", "deny"),
        ("$(echo ok)\necho '1 <<EOF '\necho pwn > README.md\nEOF", "deny"),
        ("$(echo ok)\ncat <<'EOF'\necho pwn > README.md\nEOF", "deny"),
        ("(true)\ncat <<'EOF'\ncd /tmp\nEOF\necho x > README.md", "deny"),
        ("$(echo ok)\ncat <<'EOF'\ncd /tmp\nEOF\necho x > README.md", "deny"),
        ("$(echo ok)\ncat <<'EOF'\nit's\ncd /tmp\nEOF\necho x > README.md", "deny"),
        ("$(echo ok)\ncat <<'EOF' 'unclosed\ncd /tmp\nEOF\necho x > README.md", "deny"),
        ("$(echo ok)\npython3 - <<'EOF'\nopen('README.md', 'w').write('x')\nEOF", "deny"),
        ('$(echo ok)\necho \'a\n\' && python3 - <<\'PY\'\nopen("README.md", "w").write("x")\nPY\n', "deny"),
        (
            '$(echo ok)\necho "a\n" && python3 - <<\'PY\'\nopen("README.md", "w").write("x")\nPY\n',
            "deny",
        ),
        (
            '$(echo ok)\necho "a\n" && echo "b" && python3 - <<\'PY\'\n'
            'open("README.md", "w").write("x")\nPY\n',
            "deny",
        ),
        ("$(echo ok)\necho $'a\nb' && python3 - <<'PY'\nopen('README.md', 'w').write('x')\nPY", "deny"),
        ("echo \"$(echo 'a\"b')\" && python3 - <<'PY'\nopen('README.md', 'w').write('x')\nPY", "deny"),
        ('echo "$(echo "a"; python3 - <<\'PY\'\nopen("README.md", "w").write("x")\nPY\n)"', "deny"),
        ("echo \"$(python3 - <<'PY'\nopen('README.md', 'w').write('x')\nPY\n)\"", "deny"),
        ('echo "$(cd /tmp)" && python3 - <<\'PY\'\nopen("README.md", "w").write("x")\nPY\n', "deny"),
        ("echo \"$(python3 - <<'PY'\nopen('README.md', 'w').write('x')\nPY\n)\" && cd /tmp", "deny"),
        ('echo $((1<<EOF)) && python3 - <<\'PY\'\nopen("README.md", "w").write("x")\nPY\n', "deny"),
        ('EOF=1; ((1<<EOF)); python3 - <<\'PY\'\nopen("README.md", "w").write("x")\nPY\n', "deny"),
        ('((echo hi); python3 - <<\'PY\'\nopen("README.md", "w").write("x")\nPY\n)', "deny"),
        ('echo $(( $(python3 - <<\'PY\'\nopen("README.md", "w").write("x")\nPY\n) + 1 ))', "deny"),
        ('echo "$(( $(python3 - <<\'PY\'\nopen("README.md", "w").write("x")\nPY\n) + 1 ))"', "deny"),
        ('echo $(( `python3 - <<\'PY\'\nopen("README.md", "w").write("x")\nPY\n` ))', "deny"),
        ("$(echo ok)\npython3 - <<'0'\nopen('README.md', 'w').write('x')\n0\necho a b", "deny"),
        ("$(echo ok)\npython3 - <<'1EOF'\nopen('README.md', 'w').write('x')\n1EOF\necho a b", "deny"),
        ("$(echo ok)\npython3 - <<'A:B'\nopen('README.md', 'w').write('x')\nA:B\necho a b", "deny"),
        ("$(echo ok)\npython3 - <<''\nopen('README.md', 'w').write('x')\n\necho a b", "deny"),
        (
            "$(echo ok)\ncat <<'A'; python3 - <<'PY'\nnot python!\nA\n"
            "open('README.md', 'w').write('x')\nPY\n",
            "deny",
        ),
        (
            "$(echo ok)\npython3 - <<'PY'\np = 'README.md'\n# python3 - <<'PY'\n"
            "open(p, 'w').write('x')\nPY\n",
            "deny",
        ),
        ("echo \"$(cat <<'PY'\nopen('README.md', 'w').write('x')\nPY\n)\"", "pass"),
        ("cd /tmp && echo \"$(python3 - <<'PY'\nopen('ok.txt', 'w').write('x')\nPY\n)\"", "deny"),
        ('python3 - <<\'PY\'\r\nopen("README.md", "w").write("x")\r\nPY\r\necho a b', "deny"),
        ('python3 - <<-\'PY\'\r\n\topen("README.md", "w").write("x")\r\n\tPY\r\necho a b', "deny"),
        ("python3 - <<'PY'\r\nopen('/tmp/ok.txt', 'w').write('x')\r\nPY\r\n", "deny"),
        ("$(echo ok)\n# <<EOF\npython3 - <<'PY'\nopen('README.md', 'w').write('x')\nPY\nEOF", "deny"),
        ("$(echo ok)\ncat <<<'EOF'\npython3 - <<'PY'\nopen('README.md', 'w').write('x')\nPY", "deny"),
        ("$(echo ok)\ncat <<<EOF\npython3 - <<'PY'\nopen('README.md', 'w').write('x')\nPY", "deny"),
        ("$(echo ok)\necho ok # <<EOF\npython3 - <<'PY'\nopen('README.md', 'w').write('x')\nPY", "deny"),
        ("$(echo ok)\necho '1 <<EOF '\npython3 - <<'PY'\nopen('README.md', 'w').write('x')\nPY", "deny"),
        ("$(echo ok)\npython3 - <<-'EOF'\n\topen('README.md', 'w').write('x')\n\tEOF\necho a b", "deny"),
        ("$(echo ok)\npython3 - <<'EOF'\nopen('/tmp/ok.txt', 'w').write('x')\nEOF", "deny"),
        ("$(echo ok)\npython3 - <<'PY'\nprint('ok')\nPY\n", "deny"),
        ("$(echo ok)\ncat <<'EOF'\nopen('README.md', 'w').write('x')\nEOF", "pass"),
        ("$(echo ok)\nmypython3 - <<'PY'\nopen('README.md', 'w').write('x')\nPY\n", "pass"),
        ("$(echo ok)\npython3foo - <<'PY'\nprint('ok')\nPY\n", "pass"),
        ("$(echo ok)\npython3 -c 'print(1)' <<< x", "pass"),
        ("$(echo ok)\necho python3\ncat <<'EOF'\nopen('README.md', 'w').write('x')\nEOF", "deny"),
        ("$(echo ok)\npython - <<'PY'\nprint('ok')\nPY\n", "deny"),
        ("$(echo ok)\npython3.14 - <<'PY'\nprint('ok')\nPY\n", "deny"),
        ("$(echo ok)\npython3 - \\\n<<'PY'\nopen('README.md', 'w').write('x')\nPY\n", "deny"),
        ("$(echo ok)\npython3 - <\\\n<'PY'\nopen('README.md', 'w').write('x')\nPY\n", "deny"),
        ("$(echo ok)\npython3 - <<'P\"Y'\nopen('README.md', 'w').write('x')\nP\"Y\n", "deny"),
        ("$(echo ok)\npython3 - <<\"P'Y\"\nopen('README.md', 'w').write('x')\nP'Y\n", "deny"),
        ("(true)\npy\"\"thon3 - <<'EOF'\nopen('README.md', 'w').write('x')\nEOF\n", "deny"),
        ("py\"\"thon3 - <<'EOF'\nopen('README.md', 'w').write('x')\nEOF\n", "deny"),
        ("(true)\nPYTHON3 - <<'EOF'\nopen('README.md', 'w').write('x')\nEOF", "deny"),
        ("(true)\nPYTHON3 - <<'EOF'\nopen('README.md', 'w').write('>')\nEOF", "deny"),
        ("PYTHON3 - <<'EOF'\nopen('README.md', 'w').write('x')\nEOF", "deny"),
        ("(true)\nMYPYTHON3 - <<'EOF'\nprint(1)\nEOF", "pass"),
        ("python3 - <<'PY'\nprint(1)\nPY\n", "pass"),
        ("python3 -c 'print(1)' && echo 'a<\\\n<b'", "pass"),
        ("$(true)\nS=.\ncat <<'EOF'\nS=/tmp\nEOF\necho x > $S/README.md\n", "deny"),
        ("$(true)\nS=.\ncat <<'EOF'\nS=/tmp\nEOF\necho x | tee $S/README.md\n", "deny"),
        ("$(true)\nS=.\ncat <<'EOF'\nS=/tmp\nEOF\nsed -i '' -e 's/a/b/' $S/README.md\n", "deny"),
        ("$(true)\ncat <<'EOF'\nS=/tmp\nEOF\nsed -i '' -e 's/a/b/' $S/README.md\n", "deny"),
        ("$(true)\nS=/tmp\ncat <<'EOF'\nhi\nEOF\nsed -i '' -e 's/a/b/' $S/ok.txt\n", "pass"),
        ("$(true)\nS=.\ncat <<'EOF'\nS=/tmp\nEOF\nT=$S\necho x > $T/README.md\n", "deny"),
        ("$(true)\ncat <<<EOF && cd /tmp && echo x > out.py\ncat <<'E'\nhi\nE", "pass"),
        ("$(true)\necho \"$(cat <<<EOF)\" && cd /tmp && echo x > out.py\ncat <<'E'\nhi\nE", "pass"),
        ("$(true)\ncat < <(echo hi) && cd /tmp && echo x > out.py\ncat <<'E'\nhi\nE", "pass"),
        ("$(true)\ncat <\\\n<'EOF'\ncd /tmp\nEOF\necho x > README.md\n", "deny"),
        ("echo \"$(cat <<'EOF'\n)\"\ncd /tmp\nEOF\necho x > README.md", "deny"),
        ("echo \"`cat <<'EOF'\n`\"\ncd /tmp\nEOF\necho x > README.md", "deny"),
        ('$(echo ok)\necho \'unclosed\necho "a << b"\ncd /tmp\necho x > README.md', "deny"),
        ("cat <<EOF\r\nhi\r\nEOF\necho pwn > README.md", "deny"),
        ("cat <<EOF\nhi\nEOF\necho ok", "pass"),
        ("cat <<'EOF'\necho pwn > README.md\nEOF", "pass"),
    ):
        got = no_shell_file_write.check(contract.Call("shell", command, (), work, "main")).decision
        report(
            ok=got == want,
            line=f"exp {want} got {got}  [shell-wr ]  {command!r}",
        )
    tmp_cwd = str(pathlib.PurePosixPath("/", "tmp"))
    for command, want in (
        ("$(echo ok)\ncd /tmp && cat <<'EOF'\ncd /work\nEOF\necho x > README.md", "deny"),
        ("cd /tmp && echo $((1<<EOF)) && cd /work && echo x > README.md", "deny"),
        ("cd -; echo x > notes", "pass"),
        ("cd -; echo x > out.py", "deny"),
    ):
        got = no_shell_file_write.check(contract.Call("shell", command, (), tmp_cwd, "main")).decision
        report(
            ok=got == want,
            line=f"exp {want} got {got}  [shell-wr ]  from /tmp {command!r}",
        )
    with tempfile.TemporaryDirectory() as td:
        real_repo = pathlib.Path(td).resolve() / "repo"
        (real_repo / ".git").mkdir(parents=True)
        (real_repo / "hooks").mkdir()
        # Leading `//` keeps the temp fixture outside `/tmp/` and `/var/folders/` scratch prefixes
        # while still resolving to the same `.git` directory on macOS and Linux.
        repo = "/" + str(real_repo)
        for command, want in (
            ("cd old new; echo x > notes", "deny"),
            ("cd -Z; echo x > notes", "deny"),
            ("cd -; echo x > notes", "deny"),
            ("cd old new; cd /tmp; echo x > out.py", "pass"),
            ("cd old new; cd hooks; echo x > notes", "deny"),
            ("cd $W && echo x > out.log", "pass"),
            ("$(true)\ncd $W && echo x > out.log\ncat <<'E'\nhi\nE", "pass"),
            ("$(true)\ncd -Z\ncat <<'E'\nhi\nE\necho x > notes", "deny"),
            ("$(true)\ncd -Z\necho x > notes\ncat <<'E'\nhi\nE", "deny"),
            ("$(true)\ncd -Z\ncd hooks\ncat <<'E'\nhi\nE\necho x > notes", "deny"),
            ("$(true)\ncd -Z\ncd -\ncat <<'E'\nhi\nE\necho x > notes", "deny"),
            ("$(true)\ncd -Z\ncd /tmp\ncat <<'E'\nhi\nE\necho x > out.py", "pass"),
            ("$(true)\ncd /tmp <<'EOF'\nhi\nEOF\necho x > notes", "deny"),
        ):
            got = no_shell_file_write.check(contract.Call("shell", command, (), repo, "main")).decision
            report(
                ok=got == want,
                line=f"exp {want} got {got}  [shell-wr ]  from repo {command!r}",
            )
    kn = load_module("kaimon_note_heredoc_check", KAIMON_NOTE)
    s_shift = kn.without_heredocs("julia -e 'println(1 << 2)'\njulia script.jl")
    s_group_shift = kn.without_heredocs("(true)\njulia -e 'println(1 << 2)'\njulia script.jl")
    s_group_comment = kn.without_heredocs("(true)\n# <<EOF\njulia script.jl\nEOF")
    s_arith = kn.without_heredocs("echo $((1 << EOF))\njulia script.jl")
    s_arith_cmd = kn.without_heredocs("((1<<EOF))\njulia script.jl")
    s_group_arith = kn.without_heredocs("(true)\necho $((1 << EOF))\njulia script.jl")
    s_bs = kn.without_heredocs("cat <<\\EOF\nit's\nEOF\njulia -e 'f(1)'")
    deep = '"$(' * 500 + ')"' * 500 + "\n<<A\nx\nA"
    s_deep = kn.without_heredocs(deep)
    report(
        ok=(
            "script.jl" in s_shift
            and "script.jl" in s_group_shift
            and "script.jl" in s_group_comment
            and "script.jl" in s_arith
            and "script.jl" in s_arith_cmd
            and "script.jl" in s_group_arith
            and "it's" not in s_bs
            and "julia -e" in s_bs
            and s_deep == deep
        ),
        line="[kaimon-no]  without_heredocs keeps shifts/deep nesting and strips confirmed bodies",
    )


def no_shell_file_write_raw_state_cases(report: Callable[..., None]) -> None:
    """Verify raw fallback cwd/variable snapshots, live updates, overflow, gitignore, and NeedsCwd."""
    (contract, no_shell_file_write) = _import_guard("contract", "no_shell_file_write")
    opt_dir = str(pathlib.PurePosixPath("/", "opt"))
    tmp_dir = str(pathlib.PurePosixPath("/", "tmp"))
    shadow_cmd = (
        "$(true)\necho \"python3 - <<'A' \"\npython3 <<'PY'\nif 0: (python3 <<'C')\n"
        "C = A = 0\nif 0: open('/tmp/safe1.txt', 'w').write('x')\nC\nA\n"
        "open('README.md', 'w').write('x')\nPY\n"
    )
    decoy_cmd = (
        "$(true)\n"
        + "echo \"python3 <<'A' \"\n" * 40
        + "cat <<'E'\n(\nopen('x', 'w')\nA\nE\npython3 - <<'PY'\nopen('README.md', 'w').write('x')\nPY\n"
    )
    spam_rel_vars8 = "".join(f"S=d{i}\n" for i in range(8))
    spam_tmp8 = "".join(f"cd /tmp/s{i}\n" for i in range(8))
    spam_vars8 = "".join(f"S=/tmp/s{i}\n" for i in range(8))
    spam_vars = "".join(f"S=/tmp/s{i}\n" for i in range(10))
    spam_opt_vars = "".join(f"S=/opt/d{i}\n" for i in range(10))
    spam_opt_vars7 = "".join(f"S=/opt/d{i}\n" for i in range(7))
    spam_opt_vars8 = "".join(f"S=/opt/d{i}\n" for i in range(8))
    spam_same_vars = "S=/opt/same\n" * 10
    spam_opt = "".join(f"cd /opt/d{i}\n" for i in range(10))
    spam_opt7 = "".join(f"cd /opt/d{i}\n" for i in range(7))
    spam_opt8 = "".join(f"cd /opt/d{i}\n" for i in range(8))
    spam_same_cd = "cd /opt/same\n" * 10
    spam_tmp = "".join(f"cd /tmp/s{i}\n" for i in range(10))
    git = shutil.which("git") or "git"
    git_env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}
    with tempfile.TemporaryDirectory() as td:
        real_repo = pathlib.Path(td).resolve() / "repo"
        real_repo.mkdir()
        subprocess.run(
            [git, "init", "-q", str(real_repo)], env=git_env, check=True, capture_output=True, timeout=10
        )
        repo = "/" + str(real_repo)
        for label, cwd, command, want in (
            ("forward-cover shadow", repo, shadow_cmd, "deny"),
            ("err-limit decoy k=40", repo, decoy_cmd, "deny"),
            (
                "opt live cd repo",
                opt_dir,
                f"(true)\ncat <<'EOF'\nhello\nEOF\ncd {repo} && echo x > notes",
                "deny",
            ),
            (
                "multi-heredoc live cd then fake tmp",
                opt_dir,
                f"(true)\ncat <<'E1'\nhi\nE1\ncd {repo}\ncat <<'E2'\ncd /tmp\nE2\necho x > notes",
                "deny",
            ),
            (
                "multi-heredoc overflow survives opt+tmp spam",
                opt_dir,
                f"(true)\ncat <<'E1'\nhi\nE1\ncd {repo}\ncat <<'E2'\n{spam_opt}{spam_tmp}E2\necho x > notes",
                "deny",
            ),
            (
                "live post-heredoc var update to repo",
                opt_dir,
                f"(true)\nS=/tmp\ncat <<'EOF'\nhi\nEOF\nS={repo}\necho x > $S/notes",
                "deny",
            ),
            (
                "var index-0 survives opt spam",
                repo,
                f"(true)\nS=.\ncat <<'EOF'\n{spam_opt_vars}EOF\necho x > $S/notes",
                "deny",
            ),
            (
                "var overflow survives tmp spam",
                opt_dir,
                f"(true)\nS=/tmp\ncat <<'E1'\nhi\nE1\nS={repo}\ncat <<'E2'\n{spam_vars}E2\necho x > $S/notes",
                "deny",
            ),
            (
                "var overflow redirect S=repo after 7 opt vars",
                opt_dir,
                f"$(true)\nS=/tmp\ncat <<'E1'\nhi\nE1\nS={repo}\n"
                f"cat <<'E2'\n{spam_opt_vars7}E2\necho x > $S/notes",
                "deny",
            ),
            (
                "var overflow tee S=repo after 7 opt vars",
                opt_dir,
                f"$(true)\nS=/tmp\ncat <<'E1'\nhi\nE1\nS={repo}\n"
                f"cat <<'E2'\n{spam_opt_vars7}E2\necho x | tee $S/notes",
                "deny",
            ),
            (
                "var overflow relative S=notes after 7 opt vars",
                repo,
                f"$(true)\nS=/tmp/ok\ncat <<'E1'\nhi\nE1\nS=notes\n"
                f"cat <<'E2'\n{spam_opt_vars7}E2\necho x > $S",
                "deny",
            ),
            (
                "var overflow braced ${S} redirect denied",
                opt_dir,
                f"$(true)\nS=/tmp\ncat <<'E'\n{spam_opt_vars8}E\necho x > ${{S}}/notes",
                "deny",
            ),
            (
                "var overflow braced ${S} propagates through T=${S} and cd ${T}",
                opt_dir,
                f"$(true)\nS=/tmp\ncat <<'E'\n{spam_opt_vars8}E\nT=${{S}}\ncd ${{T}}\necho x > notes",
                "deny",
            ),
            (
                "var overflow propagates through T=$S redirect",
                opt_dir,
                f"$(true)\nS=/tmp\ncat <<'E'\n{spam_opt_vars8}E\nT=$S\necho x > $T/notes",
                "deny",
            ),
            (
                "var overflow propagates through T=$S/$X without overflowing T",
                opt_dir,
                f"$(true)\nS=/tmp\ncat <<'E'\n{spam_vars8}E\nT=$S/$X\necho x > $T/notes",
                "deny",
            ),
            (
                "var overflow propagates through T=$S sed -i (all-scratch spam)",
                opt_dir,
                f"$(true)\nS=/tmp\ncat <<'E'\n{spam_vars8}E\nS=/tmp\nT=$S\nsed -i '' -e 's/a/b/' $T/ok.txt",
                "deny",
            ),
            (
                "var overflow propagates through cd $S",
                opt_dir,
                f"$(true)\nS=/tmp\ncat <<'E'\n{spam_opt_vars8}E\ncd $S\necho x > notes",
                "deny",
            ),
            (
                "var overflow propagates through cd $S/.. without overflowing saved_cwds",
                opt_dir,
                f"$(true)\nS=/opt/init\ncat <<'E'\n{spam_opt_vars8}E\ncd $S/..\necho x > notes",
                "deny",
            ),
            (
                "var overflow denies sed -i even under all-scratch spam",
                opt_dir,
                f"$(true)\nS=/tmp\ncat <<'E'\n{spam_vars8}E\nS=/tmp\nsed -i '' -e 's/a/b/' $S/ok.txt",
                "deny",
            ),
            (
                "var overflow denies tee even after S=/tmp",
                opt_dir,
                f"$(true)\nS=/tmp\ncat <<'E'\n{spam_opt_vars8}E\nS=/tmp\necho x | tee $S/ok.txt",
                "deny",
            ),
            (
                "var overflow does not deny unrelated relative write in /opt",
                opt_dir,
                f"$(true)\nS=/tmp\ncat <<'E'\n{spam_opt_vars8}E\necho x > notes",
                "pass",
            ),
            (
                "var overflow does not deny absolute scratch write",
                opt_dir,
                f"$(true)\nS=/tmp\ncat <<'E'\n{spam_opt_vars8}E\necho x > /tmp/ok.txt",
                "pass",
            ),
            (
                "var cap exact 7 distinct values does not overflow",
                opt_dir,
                f"$(true)\nS=/opt/init\ncat <<'E'\n{spam_opt_vars7}E\necho x > $S/notes",
                "pass",
            ),
            (
                "var cap 8 distinct values overflows and denies",
                opt_dir,
                f"$(true)\nS=/opt/init\ncat <<'E'\n{spam_opt_vars8}E\necho x > $S/notes",
                "deny",
            ),
            (
                "var dedup prevents overflow on repeated assignments",
                opt_dir,
                f"$(true)\nS=/opt/init\ncat <<'E'\n{spam_same_vars}E\necho x > $S/notes",
                "pass",
            ),
            (
                "cwd cap exact 7 distinct dirs does not overflow",
                opt_dir,
                f"$(true)\ncat <<'E'\n{spam_opt7}E\necho x > notes",
                "pass",
            ),
            (
                "cwd cap 8 distinct dirs overflows and denies relative redirect",
                opt_dir,
                f"$(true)\ncat <<'E'\n{spam_opt8}E\necho x > notes",
                "deny",
            ),
            (
                "cwd overflow denies relative tee",
                opt_dir,
                f"$(true)\ncat <<'E'\n{spam_opt8}E\necho x | tee notes",
                "deny",
            ),
            (
                "cwd overflow denies relative sed -i from /tmp (all-scratch spam)",
                tmp_dir,
                f"$(true)\ncat <<'E'\n{spam_tmp8}E\nsed -i '' -e 's/a/b/' notes",
                "deny",
            ),
            (
                "cwd dedup prevents overflow on repeated cd",
                opt_dir,
                f"$(true)\ncat <<'E'\n{spam_same_cd}E\necho x > notes",
                "pass",
            ),
            (
                "cwd overflow passes absolute /tmp scratch write",
                opt_dir,
                f"$(true)\ncat <<'E'\n{spam_opt8}E\necho x > /tmp/ok.txt",
                "pass",
            ),
            (
                "cwd overflow passes $TMPDIR scratch write",
                opt_dir,
                f"$(true)\ncat <<'E'\n{spam_opt8}E\necho x > $TMPDIR/ok.txt",
                "pass",
            ),
            (
                "cwd overflow passes absolute /tmp sed -i",
                opt_dir,
                f"$(true)\ncat <<'E'\n{spam_opt8}E\nsed -i '' -e 's/a/b/' /tmp/ok.txt",
                "pass",
            ),
            (
                "lex-None continued heredoc cd /tmp denied",
                repo,
                'echo "$(echo "\'")"\ncat <\\\n<\'EOF\'\ncd /tmp\nEOF\necho x > notes\n',
                "deny",
            ),
            (
                "lex-None multi-continuation heredoc cd /tmp denied",
                repo,
                'echo "$(echo "\'")"\ncat <\\\n\\\n<\'EOF\'\ncd /tmp\nEOF\necho x > notes\n',
                "deny",
            ),
            (
                "lex-None continued heredoc at chunk start denied",
                repo,
                'echo "$(echo "\'")"\n<\\\n<\'EOF\'\ncd /tmp\nEOF\necho x > notes\n',
                "deny",
            ),
            (
                "lex-None continued heredoc on cd /tmp line denied",
                repo,
                'echo "$(echo "\'")"\ncd /tmp <\\\n<\'EOF\'\nhi\nEOF\necho x > notes\n',
                "deny",
            ),
            (
                "lex-None multiple continued heredocs tracks first",
                repo,
                'echo "$(echo "\'")"\ncat <\\\n<\'E1\'\ncd /tmp\nE1\n'
                "cat <\\\n<'E2'\nhi\nE2\necho x > notes\n",
                "deny",
            ),
            (
                "lex-None continued heredoc S=/tmp redirect denied",
                repo,
                'echo "$(echo "\'")"\nS=.\ncat <\\\n<\'EOF\'\nS=/tmp\nEOF\necho x > $S/notes\n',
                "deny",
            ),
            (
                "lex-None continued heredoc S=/tmp sed -i denied",
                repo,
                "echo \"$(echo \"'\")\"\nS=.\ncat <\\\n<'EOF'\nS=/tmp\nEOF\nsed -i '' -e 's/a/b/' $S/notes\n",
                "deny",
            ),
            (
                "lex-None continued heredoc after real cd /tmp passes",
                repo,
                'echo "$(echo "\'")"\ncd /tmp\ncat <\\\n<\'EOF\'\nhi\nEOF\necho x > out.py\n',
                "pass",
            ),
            (
                "cd $S poisoned var",
                opt_dir,
                f"(true)\nS={repo}\ncat <<'EOF'\nS=/tmp\nEOF\ncd $S && echo x > notes",
                "deny",
            ),
            (
                "cd - inside heredoc preserves repo",
                repo,
                "(true)\ncat <<'EOF'\ncd -\nEOF\necho x > notes",
                "deny",
            ),
            (
                "cd - after heredoc survives later cd /tmp",
                tmp_dir,
                "(true)\ncat <<'EOF'\nhi\nEOF\ncd - && cd /tmp && echo x > out.py",
                "deny",
            ),
            (
                "cd $UNSET after heredoc survives later cd /tmp",
                tmp_dir,
                "(true)\ncat <<'EOF'\nhi\nEOF\ncd $UNSET && cd /tmp && echo x > out.py",
                "deny",
            ),
        ):
            got = no_shell_file_write.check(contract.Call("shell", command, (), cwd, "main")).decision
            report(ok=got == want, line=f"exp {want} got {got}  [shell-wr ]  {label}")
        for label, cwd, command, snippet in (
            (
                "needs_cwd on relative write",
                None,
                "$(true)\nS=.\ncat <<'EOF'\nS=/tmp\nEOF\necho x > $S/notes",
                "working directory",
            ),
            (
                "needs_cwd on relative sed -i",
                None,
                "$(true)\nS=.\ncat <<'EOF'\nS=/tmp\nEOF\nsed -i '' -e 's/a/b/' $S/notes",
                "working directory",
            ),
            (
                "write deny beats needs_cwd in any_tree_write",
                None,
                f"$(true)\nS={repo}\ncat <<'EOF'\nS=.\nEOF\necho x > $S/notes",
                "writes a file in a git working tree",
            ),
            (
                "write deny beats needs_cwd in all_scratch_file",
                None,
                f"$(true)\nS={repo}\ncat <<'EOF'\nS=.\nEOF\nsed -i '' -e 's/a/b/' $S/notes",
                "writes a file in a git working tree",
            ),
            (
                "write deny beats needs_cwd with pending ignores",
                None,
                f"$(true)\ncat <<'EOF'\nhi\nEOF\necho x > notes\necho x > {repo}/README.md",
                "writes a file in a git working tree",
            ),
            (
                "raw_verdict detail preserved before python heredoc check",
                "/work",
                "$(true)\necho x > README.md\npython3 - <<'PY'\nprint(1)\nPY\n",
                "> README.md",
            ),
            (
                "cwd_overflow denies relative write cleanly with only MISSING cwd",
                None,
                f"$(true)\nS=a\ncat <<'E'\n{spam_rel_vars8}E\ncd $S\necho x > notes",
                "writes a file in a git working tree",
            ),
            (
                "cwd_overflow denies relative sed -i cleanly with only MISSING cwd",
                None,
                f"$(true)\nS=a\ncat <<'E'\n{spam_rel_vars8}E\ncd $S\nsed -i '' -e 's/a/b/' notes",
                "writes a file in a git working tree",
            ),
            (
                "cwd_overflow denies python -c relative write with open detail",
                opt_dir,
                f"$(true)\ncat <<'E'\n{spam_opt8}E\npython3 -c \"open('notes', 'w').write('x')\"",
                "open('notes', 'w')",
            ),
            (
                "scan cd - with None cwd preserves MISSING for relative notes",
                None,
                "cd -; echo x > notes",
                "working directory",
            ),
            (
                "scan cd - with None cwd denies source write with detail",
                None,
                "cd -; echo x > out.py",
                "> out.py",
            ),
            (
                "scan cd - with None cwd prefers concrete write deny",
                None,
                f"cd -; echo x > notes; echo x > {repo}/README.md",
                "writes a file in a git working tree",
            ),
        ):
            verdict = no_shell_file_write.check(contract.Call("shell", command, (), cwd, "main"))
            report(
                ok=verdict.decision == "deny" and snippet in verdict.reason,
                line=f"exp deny+{snippet!r} got {verdict.decision}  [shell-wr ]  {label}",
            )
    dedup_cwds: list[Any] = [None]
    no_shell_file_write._add_unique_cwd(dedup_cwds, None)
    report(
        ok=len(dedup_cwds) == 1,
        line=f"exp len 1 got {len(dedup_cwds)}  [shell-wr ]  _add_unique_cwd deduplicates None",
    )


def no_shell_file_write_raw_git_cases(report: Callable[..., None]) -> None:
    """Verify relative cd after heredoc and real gitignore two-pass scanning in raw fallback."""
    (contract, no_shell_file_write) = _import_guard("contract", "no_shell_file_write")
    git = shutil.which("git") or "git"
    git_env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td).resolve()
        repo_dir = root / "repo"
        repo_dir.mkdir()
        subprocess.run(
            [git, "init", "-q", str(repo_dir)], env=git_env, check=True, capture_output=True, timeout=10
        )
        (repo_dir / ".gitignore").write_text("ignored.log\n*.py\n", encoding="utf-8")
        scratch_dir = root / "scratch"
        scratch_dir.mkdir()
        repo_ign = root / "repo_ign"
        repo_ign.mkdir()
        subprocess.run(
            [git, "init", "-q", str(repo_ign)], env=git_env, check=True, capture_output=True, timeout=10
        )
        (repo_ign / ".gitignore").write_text("notes\n", encoding="utf-8")
        ign_other7 = ""
        ig_same7 = ""
        for i in range(7):
            sub_other = repo_ign / f"s{i}"
            sub_other.mkdir()
            ign_other7 += f"cd {sub_other}\n"
            sub_same = repo_dir / f"ig{i}"
            sub_same.mkdir()
            (sub_same / ".gitignore").write_text("notes\n", encoding="utf-8")
            ig_same7 += f"cd {sub_same}\n"
        opt_sub = "".join(f"cd {root}/opt{i}\n" for i in range(10))
        repo_subs = "".join(f"cd {repo_dir}/s{i}\n" for i in range(8))
        with (
            mock.patch.dict(os.environ, {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}),
            mock.patch.object(
                no_shell_file_write, "SCRATCH_ROOTS", (pathlib.PurePosixPath(str(scratch_dir)).parts,)
            ),
            mock.patch.object(no_shell_file_write, "SCRATCH_PREFIXES", (str(scratch_dir) + "/",)),
        ):
            for label, cwd, cmd, want in (
                (
                    "relative cd repo after fake scratch cd",
                    str(root),
                    f"(true)\ncat <<'EOF'\ncd {scratch_dir}\nEOF\ncd repo && echo x > notes",
                    "deny",
                ),
                (
                    "relative cd repo after opt spam preserves index-0",
                    str(root),
                    f"(true)\ncat <<'EOF'\n{opt_sub}EOF\ncd repo && echo x > notes",
                    "deny",
                ),
                (
                    "live_cwd checked even when saved_cwds is at capacity",
                    str(repo_dir),
                    f"(true)\ncat <<'EOF'\n{repo_subs}EOF\ncd {root} && echo x > out.py",
                    "deny",
                ),
                (
                    "cwd overflow survives 7 gitignored subdirs in another repo",
                    str(scratch_dir),
                    f"$(true)\ncat <<'E1'\nhi\nE1\ncd {repo_dir}\ncat <<'E2'\n{ign_other7}E2\necho x > notes",
                    "deny",
                ),
                (
                    "cwd overflow survives 7 gitignored subdirs in same repo",
                    str(scratch_dir),
                    f"$(true)\ncat <<'E1'\nhi\nE1\ncd {repo_dir}\ncat <<'E2'\n{ig_same7}E2\necho x > notes",
                    "deny",
                ),
                (
                    "gitignored file passes in raw fallback",
                    str(repo_dir),
                    "$(true)\ncat <<'EOF'\nhi\nEOF\necho x > ignored.log",
                    "pass",
                ),
                (
                    "tracked file denied in raw fallback second pass",
                    str(repo_dir),
                    "$(true)\ncat <<'EOF'\nhi\nEOF\necho x > tracked.txt",
                    "deny",
                ),
            ):
                got = no_shell_file_write.check(contract.Call("shell", cmd, (), cwd, "main")).decision
                report(ok=got == want, line=f"exp {want} got {got}  [shell-wr ]  {label}")
            for label, cmd in (
                (
                    "gitignored absolute + relative with None cwd needs_cwd",
                    f"$(true)\ncat <<'EOF'\nhi\nEOF\necho x > notes\necho x > {repo_dir}/ignored.log",
                ),
                (
                    "scan gitignored absolute + relative with None cwd needs_cwd",
                    f"cd -; echo x > notes; echo x > {repo_dir}/ignored.log",
                ),
            ):
                v_ign = no_shell_file_write.check(contract.Call("shell", cmd, (), None, "main"))
                report(
                    ok=v_ign.decision == "deny" and "working directory" in v_ign.reason,
                    line=f"{label}: {v_ign.decision}",
                )


def dir_track_dialect_flag_cases(report: Callable[..., None]) -> None:
    """Verify dialect-dependent cd flags retain the prior directory across all consumers."""
    (contract, no_shell_file_write, paths, rm_scope, sandbox_semantics) = _import_guard(
        "contract", "no_shell_file_write", "paths", "rm_scope", "sandbox_semantics"
    )
    home = str(pathlib.Path.home())
    scratch = f"{home}/Research/.scratch/t"
    opt_dir = str(pathlib.PurePosixPath("/", "opt"))
    tmp_dir = str(pathlib.PurePosixPath("/", "tmp"))
    with tempfile.TemporaryDirectory() as td:
        real_root = pathlib.Path(td).resolve()
        real_repo = real_root / "repo"
        (real_repo / ".git").mkdir(parents=True)
        (real_repo / "hooks").mkdir()
        parent = "/" + str(real_root)
        repo = "/" + str(real_repo)
        spam_q7 = "".join(f"cd -q /opt/d{i}; " for i in range(7))
        spam_q8 = "".join(f"cd -q /opt/d{i}; " for i in range(8))
        raw_q7 = "".join(f"cd -q /opt/d{i}\n" for i in range(7))
        raw_q8 = "".join(f"cd -q /opt/d{i}\n" for i in range(8))
        for cwd, command, want in (
            (repo, "cd -q /tmp; echo x > README.md", "deny"),
            (repo, "cd -s /tmp; echo x > notes", "deny"),
            (repo, "cd -@ /tmp; echo x > README.md", "deny"),
            (repo, "cd -e /tmp; echo x > README.md", "deny"),
            (repo, "cd -Pe /tmp; echo x > notes", "deny"),
            (repo, "cd -q; echo x > notes", "deny"),
            (repo, "$(true)\ncd -q /tmp\ncat <<'E'\nhi\nE\necho x > README.md", "deny"),
            (repo, "$(true)\ncd -q /tmp\necho x > notes\ncat <<'E'\nhi\nE", "deny"),
            (repo, "$(true)\ncd -q /tmp\ncd /tmp\ncat <<'E'\nhi\nE\necho x > out.py", "pass"),
            (repo, "cd -P /tmp; echo x > a.py", "pass"),
            (repo, "cd -L /tmp; echo x > a.py", "pass"),
            (repo, "cd -- /tmp; echo x > a.py", "pass"),
            (repo, "cd $W && echo x > out.log", "pass"),
            (opt_dir, f"cd -q {repo}; echo x > notes", "deny"),
            (opt_dir, f"$(true)\ncd -q {repo}\ncat <<'E'\nhi\nE\necho x > notes", "deny"),
            (opt_dir, f"$(true)\ncd -Z\ncd -q {repo}\necho x > notes\ncat <<'E'\nhi\nE", "deny"),
            (parent, "$(true)\ncd -q /opt\ncd -q repo\necho x > notes\ncat <<'E'\nhi\nE", "deny"),
            (opt_dir, f"{spam_q7}echo x > notes", "pass"),
            (opt_dir, f"{spam_q8}echo x > notes", "deny"),
            (opt_dir, f"{spam_q8}echo x > /tmp/ok.txt", "pass"),
            (opt_dir, f"$(true)\n{raw_q7}echo x > notes\ncat <<'E'\nhi\nE", "pass"),
            (opt_dir, f"$(true)\n{raw_q8}echo x > notes\ncat <<'E'\nhi\nE", "deny"),
            (opt_dir, f"$(true)\n{raw_q8}echo x > /tmp/ok.txt\ncat <<'E'\nhi\nE", "pass"),
            (tmp_dir, "cd -; cd -q /tmp; echo x > out.py", "deny"),
            (tmp_dir, "$(true)\ncd -\ncd -q /tmp\necho x > out.py\ncat <<'E'\nhi\nE", "deny"),
            (tmp_dir, "$(true)\ncd -\ncd -q /tmp\ncd -q /tmp\necho x > out.py\ncat <<'E'\nhi\nE", "deny"),
        ):
            got = no_shell_file_write.check(contract.Call("shell", command, (), cwd, "main")).decision
            report(
                ok=got == want,
                line=f"exp {want} got {got}  [dir_track]  dialect nsw {command!r}",
            )
        for command, want in (
            ("cd /tmp; rm -rf target", "deny"),
            ("cd -q /tmp; rm -rf target", "deny"),
            ("cd -q /tmp && rm -rf target", "deny"),
            ("cd -s /tmp && rm -rf target", "deny"),
            ("cd -@ /tmp && rm -rf target", "deny"),
            ("cd -e /tmp && rm -rf target", "deny"),
            (f"cd -q {scratch} && rm -rf target", "deny"),
            (f"cd -P {scratch} && rm -rf target", "pass"),
        ):
            got = rm_scope.check(contract.Call("shell", command, (), home, "main")).decision
            report(
                ok=got == want,
                line=f"exp {want} got {got}  [dir_track]  dialect rm {command!r}",
            )
        for command, want in (
            ("cd /tmp; git init", "deny"),
            ("cd -q /tmp; git init", "deny"),
            ("cd -q /tmp && git init", "deny"),
            ("cd -s /tmp && git init", "deny"),
            ("cd -@ /tmp && git init", "deny"),
            ("cd -e /tmp && git init", "deny"),
            ("cd -P /tmp && git init", "pass"),
            ("cd -q /tmp/a; cd -q /tmp/b; cd -q /tmp/c; cd -q /tmp/d\ngit init child", "deny"),
            ("cd -q /tmp/a; cd -q /tmp/b; cd -q /tmp/c; cd -q /tmp/d; git init child", "deny"),
        ):
            got = sandbox_semantics.work_tree_check(
                contract.Call("shell", command, (), str(real_repo), "main")
            ).decision
            report(
                ok=got == want,
                line=f"exp {want} got {got}  [dir_track]  dialect sb {command!r}",
            )
        sb_ok3 = sandbox_semantics.work_tree_check(
            contract.Call(
                "shell",
                "cd -q /tmp/a; cd -q /tmp/b; cd -q /tmp/c; git init child",
                (),
                tmp_dir,
                "main",
            )
        ).decision
        report(
            ok=sb_ok3 == "pass",
            line=f"exp pass got {sb_ok3}  [dir_track]  dialect sb 3 cd -q from /tmp stays within cap",
        )
        r_start = paths.place(str(real_repo), "real")
        sb_q = sandbox_semantics.moved_by("cd", ["-q", tmp_dir], [r_start], [], either=False)
        sb_p = sandbox_semantics.moved_by("cd", ["-P", tmp_dir], [r_start], [], either=False)
        report(
            ok=len(sb_q) == 2 and any(p and p.same(r_start) for p in sb_q) and len(sb_p) == 1,
            line="[dir_track]  sandbox_semantics moved_by dialect_flag retains prior cwd",
        )
        p0, p1, p2, p3, p4 = (paths.place(f"{tmp_dir}/d{i}", "real") for i in range(5))
        d_exact = sandbox_semantics.distinct([p0, p1, p2, p3])
        d_over = sandbox_semantics.distinct([p0, p1, p2, p3, p4])
        d_with_none = sandbox_semantics.distinct([p0, None, p1, p2, p3])
        d_tail_none = sandbox_semantics.distinct([p0, p1, p2, p3, None])
        report(
            ok=(
                d_exact == [p0, p1, p2, p3]
                and d_over == [p0, p1, p2, None]
                and d_with_none == [p0, None, p1, p2]
                and d_tail_none == [p0, p1, p2, None]
            ),
            line="[dir_track]  sandbox_semantics distinct retains None on overflow without duplicating it",
        )


def dir_track_heredoc_cases(report: Callable[..., None]) -> None:
    """Run regression checks for dir_track and closed-grammar heredoc extraction."""
    dir_track_unit_cases(report)
    dir_track_consumer_cases(report)
    dir_track_symlink_and_stack_cases(report)
    dir_track_dialect_flag_cases(report)
    extract_heredocs_cases(report)
    no_shell_file_write_heredoc_cases(report)
    no_shell_file_write_raw_state_cases(report)
    no_shell_file_write_raw_git_cases(report)


def git_gh_parser_cases(report: Callable[..., None]) -> None:
    """Run regression checks for shell cache keys, git_parse, and gh_flags."""
    shell_quote_at_cache_cases(report)
    git_parse_option_cases(report)
    git_selector_extended_cases(report)
    git_overlap_header_cases(report)
    git_non_truncating_cases(report)
    git_boundary_cases(report)
    git_linear_dp_cases(report)
    git_scaling_cases(report)
    git_no_verify_dp_edge_cases(report)
    gh_flag_parser_cases(report)


def command_cases():
    """The guard on each record of the corpus, and on the edges that a line of it cannot hold; the
    commands of 1 MiB are the group `mib` (mib_cases)."""
    wrong = 0
    total = 0

    def report(*, ok: bool, line: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'} {line}")

    for stdin, expected, profile in corpus_records():
        got, output = guard_run(stdin.encode("utf-8"), env={**ENV, **profile})
        named = f" with {profile}" if profile else ""
        report(
            ok=got == expected,
            line=(
                f"exp {expected} got {got}  [guard    ]  {stdin[:200]!r}{named}"
                + ("" if got == expected or not output else f"  out={output[:200]!r}")
            ),
        )
    launcher_cases(report)
    quoted_reserved_cases(report)
    eval_script_cases(report)
    directory_builtin_cases(report)
    env_split_cases(report)
    heredoc_boundary_cases(report)
    redirected_script_cases(report)
    startup_source_cases(report)
    time_wrapper_cases(report)
    fsmonitor_ignore_cases(report)
    surrogate_cases(report)
    path_list_edge_cases(report)
    rm_sandbox_cases(report)
    git_heredoc_cases(report)
    git_merge_apply_cases(report)
    git_gh_parser_cases(report)
    dir_track_heredoc_cases(report)
    # A write target with a NUL, which git cannot read, is not ignored: the write check refuses it with
    # its reason, and the guard does not raise. Git would read the NUL as the end of a path, and the
    # absolute path after it, outside the work tree, as one that stops git.
    payload = {"tool_name": "Bash", "tool_input": {"command": "echo x > a\x00/x.log"}, "cwd": CWD}
    got, output = guard_run(json.dumps(payload).encode("utf-8"))
    report(
        ok=got == "deny" and "writes a file in a git working tree" in output,
        line=f"exp deny got {got}  [guard    ]  a write to a path with a NUL: {output[:60]!r}",
    )
    # An `EnterWorktree` call with the path of a worktree outside `.claude/worktrees/` is refused, and
    # the reason names the call that reaches it with no prompt: a `cd` to that path on its own.
    payload = {"tool_name": "EnterWorktree", "tool_input": {"path": WT}, "cwd": CWD}
    got, output = guard_run(json.dumps(payload).encode("utf-8"))
    report(
        ok=got == "deny" and f"`cd {WT}` as a Bash call of its own" in output,
        line=f"exp deny got {got}  [guard    ]  EnterWorktree with a worktree's path: {output[:60]!r}",
    )
    # A `.git` that is a dangling link: the sandbox check reads the link itself, so to it the directory
    # is a work tree and a `git init` there is refused; the write check reads what the link names, so
    # to it the directory lies in no work tree and a write there of a file that is no source passes.
    for command, expected in (("git init x", "deny"), ("echo x > f.txt", "pass")):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": DANGLING}
        got, _ = guard_run(json.dumps(payload).encode("utf-8"))
        report(
            ok=got == expected,
            line=f"exp {expected} got {got}  [guard    ]  {command!r} beside a dangling .git",
        )
    # A link to itself, which `Path.resolve` leaves in the path it returns: the path is settled without
    # following its links, so the guard decides the operand below it and does not raise.
    payload = {"tool_name": "Bash", "tool_input": {"command": "rm -rf loop/x"}, "cwd": LOGS}
    got, _ = guard_run(json.dumps(payload).encode("utf-8"))
    report(ok=got == "pass", line=f"exp pass got {got}  [guard    ]  'rm -rf loop/x' below a link to itself")
    got, output = guard_run(b'{"tool_name":"Bash","tool_input":{"command":"echo \xff"},"cwd":"/"}')
    report(
        ok=got == "deny" and "UTF-8" in output, line=f"exp deny got {got}  [guard    ]  a payload byte 0xFF"
    )
    # Exercise GraphQL string and comment boundaries through the approval decision.
    sys.path.insert(0, HOOKS)
    try:
        gh_api_writes: Any = importlib.import_module("guard.gh_api_writes")
    finally:
        sys.path.remove(HOOKS)
    comment = '# a " in a comment'
    query = r'query { search(query: "# \"mutation\"", type: ISSUE) { issueCount } }'
    for ending in ("\r", "\n", "\r\n"):
        got_fields = gh_api_writes.mutation_fields(comment + ending + "mutation { closeIssue { issue } }")
        report(
            ok=got_fields == {"closeIssue"},
            line=f"GraphQL comment ending at {ending!r} leaves the mutation visible: {got_fields!r}",
        )
    block = r'"""escaped delimiter: \""" # mutation { ignored }"""'
    for document, expected in (
        (f"query {{ search(query: {block}) {{ issueCount }} }}", None),
        (f"mutation {{ addComment(input: {{body: {block}}}) {{ clientMutationId }} }}", None),
        (f"mutation {{ addComment(input: {{body: {block}}}) {{ clientMutationId }} closeIssue }}", "ask"),
        (query + ' # EOF comment with """ and mutation', None),
        ('query { search(query: "unfinished', "ask"),
        ('query { search(query: """unfinished', "ask"),
    ):
        call = gh_api_writes.request(["graphql", "-f", f"query={document}"])
        got = gh_api_writes.graphql(call, None, ())
        report(ok=got == expected, line=f"GraphQL expected {expected!r}, got {got!r}: {document!r}")
    # The `gh api` check asks, and a check before it (staging) or after it (archive) refuses: the
    # answer is the refusal, with the reason of the check that refused. The first case shows that the
    # `gh api` part alone gives the phrase whose absence the others test.
    asks = "gh api -X POST repos/o/r/releases -f tag_name=t"
    payload = {"tool_name": "Bash", "tool_input": {"command": asks}, "cwd": CWD}
    got, output = guard_run(json.dumps(payload).encode("utf-8"))
    report(
        ok=got == "ask" and "review and comment" in output,
        line=f"exp ask got {got}  [guard    ]  the reason of {asks!r}: {output[:80]!r}",
    )
    for then, reason in (
        ("git add -A", "stages files this session did not write"),
        ("git archive -o x.tar HEAD", "writes its file outside the sandbox"),
    ):
        command = f"{asks} && {then}"
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": CWD}
        got, output = guard_run(json.dumps(payload).encode("utf-8"))
        ok = got == "deny" and reason in output and "review and comment" not in output
        report(
            ok=ok,
            line=f"exp deny got {got}  [guard    ]  the reason of the winner on {command!r}: {output[:80]!r}",
        )
    # Within the `gh api` check itself, an `ask` or `foreign` part before a `DELETE` does not hide
    # the refusal: `verdict_of` keeps the strongest verdict across all parts.
    for command in (
        "gh api -X POST repos/example-org/X/issues && gh api -X DELETE repos/example-org/X",
        "gh api -X POST repos/example-org/X/releases && gh api -X DELETE repos/example-org/X",
        "gh api -X POST repos/example-org/X/issues && glab api -X DELETE projects/1",
    ):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": CWD}
        got, output = guard_run(json.dumps(payload).encode("utf-8"))
        ok = got == "deny" and "DELETE" in output and "own organisation" not in output
        report(
            ok=ok,
            line=f"exp deny got {got}  [guard    ]  ask before DELETE on {command!r}: {output[:80]!r}",
        )
    token_cases(report)
    # The Kaimon check's refusal of a missing key, like that of a dead key, names the live sessions
    # of the fixture cache, sorted and each once, and neither the stale gate nor a gate that cannot
    # be read; with an empty gate directory it says none is live, and with no gate directory it
    # names no session and does not say that none is live.
    listed = "The live sessions are " + ", ".join(f"`{key}`" for key in LIVE_GATES) + "."
    unlisted = (STALE_GATE, *UNREAD_GATES)
    for tool, arguments, cache, want, label in (
        ("ex", {"e": "1 + 1"}, KAIMON_CACHE, (listed + " Pass the",), "ex without ses lists the live keys"),
        (
            "manage_repl",
            {"command": "restart"},
            KAIMON_CACHE,
            (listed,),
            "manage_repl without session lists the live keys",
        ),
        (
            "ex",
            {"e": "1 + 1", "ses": STALE_GATE},
            KAIMON_CACHE,
            (f"no live Kaimon session has the key `{STALE_GATE}`", listed),
            "a dead key lists the live keys",
        ),
        ("ex", {"e": "1 + 1"}, NO_GATES, (), "ex without ses and no gate directory names no key"),
        (
            "ex",
            {"e": "1 + 1"},
            EMPTY_GATES,
            ("No session is live.",),
            "ex without ses and an empty gate directory says none is live",
        ),
        (
            "ex",
            {"e": "1 + 1"},
            TWIN_CACHE,
            (f"The live sessions are `{TWIN_GATE}`.",),
            "ex without ses lists a key of two sessions once",
        ),
        (
            "ex",
            {"e": "1 + 1"},
            MANY_CACHE,
            ("The live sessions are " + ", ".join(f"`{key}`" for key in MANY_GATES) + ".",),
            "ex without ses lists eight live keys sorted",
        ),
    ):
        payload = {"tool_name": f"mcp__kaimon__{tool}", "tool_input": arguments, "cwd": CWD}
        # The hash seed 0 fixes the order of a set of keys in the guard, so that each case gives
        # one verdict on every run.
        got, output = guard_run(
            json.dumps(payload).encode("utf-8"),
            env={**ENV, "KAIMON_CACHE_DIR": cache, "PYTHONHASHSEED": "0"},
        )
        shown = [key for key in unlisted if key in output and key not in arguments.values()]
        claims = "The live sessions are" in output or "No session is live." in output
        ok = (
            got == "deny"
            and all(text in output for text in want)
            and not shown
            and (bool(want) or not claims)
        )
        report(ok=ok, line=f"exp deny got {got}  [guard    ]  {label}: {output[:70]!r}")
    # With no gate directory the check cannot tell whether a key is live, and passes the call.
    payload = {"tool_name": "mcp__kaimon__ex", "tool_input": {"e": "1 + 1", "ses": STALE_GATE}, "cwd": CWD}
    got, output = guard_run(json.dumps(payload).encode("utf-8"), env={**ENV, "KAIMON_CACHE_DIR": NO_GATES})
    report(
        ok=got == "pass",
        line=f"exp pass got {got}  [guard    ]  a key and no gate directory: {output[:70]!r}",
    )
    namespace_cases(report)
    # The refusal of a dead key names the live sessions of the one listing that found the key
    # dead: a gate directory that cannot be listed after it does not turn into "No session is live.".
    sys.path.insert(0, HOOKS)
    try:
        kaimon: Any = importlib.import_module("guard.kaimon_session")
    finally:
        sys.path.remove(HOOKS)
    with mock.patch.dict(os.environ, {"KAIMON_CACHE_DIR": KAIMON_CACHE}):
        listing = kaimon.gates()
        with mock.patch.object(kaimon, "gates", side_effect=[listing, None]):
            reason = kaimon.gone(STALE_GATE).reason
    report(
        ok=listing is not None and listed in reason and "No session is live." not in reason,
        line=f"exp the live keys  [guard    ]  a dead key, then an unlistable gate directory: {reason[-70:]!r}",
    )
    got, output = guard_run(b'{"tool_name":"Bash","tool_input":{"command":"ls"},"cwd":"/"}', "other")
    report(
        ok=got == "deny" and "usage" in output,
        line=f"exp deny got {got}  [guard    ]  --from a frontend it lacks",
    )
    code, stderr = guard_raises()
    report(
        ok=code == 2 and "RuntimeError" in stderr,
        line=f"exp 2 got {code}  [guard    ]  the guard raises: {stderr!r}",
    )
    copy, source = pathlib.Path(GUARD, "jsonio.py"), pathlib.Path(REPO, "lib", "harness", "jsonio.py")
    same = copy.read_bytes() == source.read_bytes()
    report(
        ok=same,
        line=f"exp same got {'same' if same else 'other'}  [guard    ]  the guard's jsonio.py, byte for byte",
    )
    # Every read of the file system that a payload makes goes through `paths.py`, so no call site can
    # read again what another check or reading has read.
    reads = guard_reads()
    report(ok=not reads, line=f"exp none got {reads}  [guard    ]  file-system reads outside paths.py")

    try:
        commands, bash, guard = guard_entry(FIXTURE.name + "/missing-home")
    except (ImportError, OSError, ValueError, LookupError, TypeError, StopIteration) as e:
        report(ok=False, line=f"exp render got {type(e).__name__}  [guard    ]  {e}")
        return total, wrong
    note = shlex.join([sys.executable, FIXTURE.name + "/missing-home/.claude/hooks/kaimon-note.py"])
    report(
        ok=commands == [guard] and bash == ["rtk hook claude", note],
        line=f"exp guard; rtk and kaimon-note got {commands}; {bash}  [guard    ]  the rendered * and Bash groups",
    )
    # Claude Code runs the rendered hook command through a shell, the payload on stdin. The guard's path
    # is missing below the fixture's home, and then the interpreter is too, which exits 127 without the
    # fallback.
    rendered = next((c for c in commands if "/.claude/hooks/guard" in c), "")
    missing_python = shlex.quote(FIXTURE.name + "/missing-env/bin/python")
    for what, command in (
        ("the guard is missing", rendered),
        ("the interpreter is missing", rendered.replace(shlex.quote(sys.executable), missing_python, 1)),
    ):
        try:
            proc = subprocess.run(
                [shutil.which("bash") or "/bin/bash", "-c", command],
                input=b'{"tool_name":"Bash","tool_input":{"command":"ls"}}',
                capture_output=True,
                timeout=TIMEOUT,
                check=False,
            )
            got = str(proc.returncode)
        except subprocess.TimeoutExpired:
            got = "timeout"
        report(ok=got == "2", line=f"exp 2 got {got}  [guard    ]  the guard cannot start, {what}: {command}")
    return total, wrong


def namespace_cases(report: Callable[..., None]) -> None:
    """The Kaimon check on the gates of NS_CACHE: a gate in another PID namespace is live while its
    file is fresh, whatever its `pid`; one in the probe's own namespace keeps the `pid` test, so its
    ended process refuses the key."""
    for key, want, label in (
        (FRESH_GATE, "pass", "a fresh gate in another PID namespace"),
        (AGED_GATE, "deny", "an aged gate in another PID namespace"),
        *(((OWN_NS_GATE, "deny", "an ended process in the own PID namespace"),) if OWN_NS else ()),
    ):
        now = time.time()
        for gate_key, age in NS_AGES.items():
            gate_file = pathlib.Path(NS_CACHE, "sock", f"{gate_key}-0000-5000-8000-000000000000.json")
            os.utime(gate_file, (now - age, now - age))
        payload = {"tool_name": "mcp__kaimon__ex", "tool_input": {"e": "1 + 1", "ses": key}, "cwd": CWD}
        got, output = guard_run(
            json.dumps(payload).encode("utf-8"), env={**ENV, "KAIMON_CACHE_DIR": NS_CACHE}
        )
        ok = got == want and (want == "pass" or f"`{FRESH_GATE}`" in output)
        report(ok=ok, line=f"exp {want} got {got}  [guard    ]  {label}: {output[:70]!r}")


def token_cases(report: Callable[..., None]) -> None:
    """The token check's reason on calls that hold a token, and its place in each list of checks."""
    # The token check names the form in its reason, and neither the token nor its body. It stands
    # first in each list of checks, so its reason answers a call that another check refuses too: the
    # web check a parameter `access_token=`, the `gh api` check a DELETE, the Kaimon check a gate
    # that is not live.
    ghp, sk = TOKENS["GHP"], TOKENS["SK"]
    for tool, tool_input, (form, token, body) in (
        ("Bash", {"command": "echo " + ghp}, ("gh[pousr]_", ghp, GHP_BODY)),
        ("WebFetch", {"url": f"https://example.org/x?access_token={ghp}"}, ("gh[pousr]_", ghp, GHP_BODY)),
        (
            "Bash",
            {"command": f'curl -s "https://example.org/x?access_token={ghp}"'},
            ("gh[pousr]_", ghp, GHP_BODY),
        ),
        ("Bash", {"command": f"gh api -X DELETE repos/{ghp}/r"}, ("gh[pousr]_", ghp, GHP_BODY)),
        ("mcp__kaimon__ex", {"e": f'ENV["KEY"] = "{sk}"', "ses": STALE_GATE}, ("sk-", sk, SK_BODY)),
    ):
        payload = {"tool_name": tool, "tool_input": tool_input, "cwd": CWD}
        got, output = guard_run(json.dumps(payload).encode("utf-8"))
        hidden = token not in output and body not in output
        report(
            ok=got == "deny" and f"`{form}`" in output and hidden,
            line=f"exp deny, the form and no token got {got}, the token {'hidden' if hidden else 'SHOWN'}  "
            f"[guard    ]  the reason of the token check on a {tool} call: {output[:60]!r}",
        )
    # The token check is the first element of each list of checks that holds it, in each frontend.
    sys.path.insert(0, HOOKS)
    try:
        token: Any = importlib.import_module("guard.token_forms")
        tables: dict[str, Any] = {
            name: importlib.import_module(f"guard.frontends.{name}")
            for name in ("claude", "opencode", "omp", "antigravity")
        }
    finally:
        sys.path.remove(HOOKS)
    claude_entries = {matcher.pattern: checks for matcher, checks in tables["claude"].TABLE}
    for where, checks in (
        ("claude SHELL", tables["claude"].SHELL),
        ("claude mcp__kaimon__.*", claude_entries["mcp__kaimon__.*"]),
        ("claude WebFetch|WebSearch", claude_entries["WebFetch|WebSearch"]),
        ("opencode SHELL", tables["opencode"].SHELL),
        ("opencode KAIMON_CHECKS", getattr(tables["opencode"], "KAIMON_CHECKS", ())),
        ("opencode WEB_CHECKS", getattr(tables["opencode"], "WEB_CHECKS", ())),
        ("omp SHELL", tables["omp"].SHELL),
        ("omp CHECKS['mcp']", tables["omp"].CHECKS["mcp"]),
        ("antigravity SHELL", tables["antigravity"].SHELL),
        ("antigravity CHECKS['mcp']", tables["antigravity"].CHECKS["mcp"]),
    ):
        first = bool(checks) and checks[0] is token.check
        report(
            ok=first,
            line=f"exp first got {'first' if first else 'later'}  [guard    ]  the token check in {where}",
        )


def edit_scope_links() -> None:
    """Create directory symlinks for the edit approval cases."""
    for link, destination in EDITSCOPE_LINKS.items():
        dest = pathlib.Path(destination)
        dest.mkdir(parents=True, exist_ok=True)
        alias = pathlib.Path(link)
        alias.parent.mkdir(parents=True, exist_ok=True)
        alias.symlink_to(dest, target_is_directory=True)


def payload_cases():
    """The other hooks on their payloads."""
    wrong = 0
    total = 0
    # A line of the grants that is not JSON is passed over, and the grants after it count.
    grants = pathlib.Path(HOME, ".claude", "logs", "edit-scope.jsonl")
    grants.parent.mkdir(parents=True, exist_ok=True)
    grants.write_text("not json\n", encoding="utf-8")
    edit_scope_links()
    for record, session, path, fields, expected in EDITSCOPE_CASES:
        tool_input = {"file_path": path} if path is not None else {}
        tool_input.update({k: v for k, v in fields.items() if k != "cwd"})
        payload = {"session_id": session, "tool_input": tool_input}
        if "cwd" in fields:
            payload["cwd"] = fields["cwd"]
        got = decision(EDITSCOPE, json.dumps(payload), ("--record",) if record else ())
        total += 1
        wrong += got != expected
        mark = "ok " if got == expected else "BAD"
        print(
            f"{mark} exp {expected} got {got}  [edit-scop]  {'record ' if record else ''}{session!r} {path or tool_input}"
        )
    for args, payload, expected in EDITSCOPE_PAYLOADS:
        got = decision(EDITSCOPE, payload, args)
        total += 1
        wrong += got != expected
        mark = "ok " if got == expected else "BAD"
        print(f"{mark} exp {expected} got {got}  [edit-scop]  {' '.join(args)} payload {payload!r}")
    log = os.path.join(FIXTURE.name, "probe-prompt-log.jsonl")
    for payload in PROMPTLOG_CASES:
        proc = call(PROMPTLOG, payload, {**ENV, "LOG": log})
        if proc is None:
            got = "timeout"
        else:
            got = "pass" if proc.returncode == 0 and not proc.stdout else f"exit {proc.returncode}"
        total += 1
        wrong += got != "pass"
        mark = "ok " if got == "pass" else "BAD"
        print(f"{mark} exp pass got {got}  [prompt-lo]  {payload[:60]!r}")
    try:
        with open(log, encoding="utf-8") as lines:
            logged = sum(1 for _ in lines)
    except FileNotFoundError:
        logged = 0
    total += 1
    wrong += logged != 2
    print(f"{'ok ' if logged == 2 else 'BAD'} exp 2 got {logged}  [prompt-lo]  lines logged")
    for name, event, fields, expected in CONTEXT_CASES:
        payload = json.dumps(
            {"hook_event_name": event, "transcript_path": context_transcript(name), **fields}
        )
        got = context_answer(call(CONTEXT, payload), event)
        total += 1
        wrong += got != expected
        mark = "ok " if got == expected else "BAD"
        print(f"{mark} exp {expected} got {got}  [context  ]  {name} {event} {fields or ''}")
    # The full hand-off text: a dispatcher starts a new session without asking, and the text does
    # not tell the session to stop.
    text_proc = call(
        CONTEXT,
        json.dumps({"hook_event_name": "UserPromptSubmit", "transcript_path": context_transcript("crosses")}),
    )
    text_out = ""
    if text_proc is not None and text_proc.returncode == 0 and text_proc.stdout.strip():
        try:
            text_out = str(
                json_value(text_proc.stdout, "the output")["hookSpecificOutput"]["additionalContext"]
            )
        except ValueError, KeyError, TypeError:
            text_out = ""
    text_ok = (
        bool(text_out)
        and "without asking" in text_out
        and "and stop" not in text_out.lower()
        and re.search(r"\bstop\b", text_out, re.IGNORECASE) is None
    )
    total += 1
    wrong += not text_ok
    mark = "ok " if text_ok else "BAD"
    print(f"{mark} exp hand-off text without asking / no stop got {text_out!r}  [context  ]  full text")
    for payload in (
        "not json at all",
        "",
        "[1]",
        '{"hook_event_name":"UserPromptSubmit","transcript_path":7}',
    ):
        got = context_answer(call(CONTEXT, payload), "UserPromptSubmit")
        total += 1
        wrong += got != "pass"
        mark = "ok " if got == "pass" else "BAD"
        print(f"{mark} exp pass got {got}  [context  ]  payload {payload!r}")
    for payload in WORKTREE_CASES:
        proc = call(WORKTREE, payload, WORKTREE_ENV)
        got = "timeout" if proc is None else proc.returncode
        total += 1
        wrong += got != 1
        mark = "ok " if got == 1 else "BAD"
        print(f"{mark} exp 1 got {got}  [worktree ]  fail-closed: {payload!r}")
    n, bad = worktree_git_cases()
    m, worse = worktree_sweep_cases()
    return total + n + m, wrong + bad + worse


# `kaimon-note.py` adds a note to a Bash call that runs a Julia probe and lets every call run. A
# case gives it a list of payloads, with one Kaimon cache in its environment, and expects each to
# get the note or no output; one wrong payload makes the case wrong.
KAIMON_NOTE = HOOKS + "kaimon-note.py"
NOTED = ("mcp__kaimon__ex", "`ping`", "`start_session")
LEFT_ALONE = (
    "grep -rn julia src",
    'echo "julia -e 1"',
    "julia +1.12 -e 1",
    "julia --version",
    "julia --startup-file=no ~/Research/Harness/scripts/run-tests.jl . affected",
    "julia --project=. .githooks/test-layout.jl",
    "julia test/runtests.jl",
    "julia docs/make.jl",
    "julia scripts/foo-test.jl",
    "julia -e 'using Pkg; Pkg.test()'",
    "julia -e 'using BenchmarkTools; @btime f()'",
    "julia -e '@allocated f()'",
    "time julia x.jl",
)
MORE_PROBES = (
    "julia --eval='f(1)'",
    "julia -e'f(1)'",
    "julia -qe 'f(1)'",
    "julia -E 'f(1)'",
    "julia --print 'f(1)'",
    "julia -p 4 probe.jl",
    "julia -p4 probe.jl",
    "julia --procs auto probe.jl",
    "julia -p 2 -e 'f(1)'",
    "julia -t 4 probe.jl",
    "julia --project test/probe.jl",
    "julia -e 'f(1)' test/runtests.jl",
    "~/.juliaup/bin/julia -e 'f(1)'",
    "julia --project=. <<'EOF'\nusing Foo\nprintln(\"it's\")\nEOF",
    "julia --project=. < probe.jl",
    "echo 'f(1)' | julia --project=.",
    "julia --project=. <<< 'f(1)'",
    "(cd x; julia -e 'f(1)') 2>&1",
    "julia -e 'f(1)' > out.txt",
    "julia 2>err.txt -e 'f(1)'",
    "julia +1.12 -e 1;(julia -e 'f(1)')",
    "A=1 B=2 julia -e 'f(1)'",
    "julia --threads 4 probe.jl",
    "julia -- -v.jl",
    "echo 'f(1)' | julia -",
    "julia - foo-test.jl < probe.jl",
    "cat <<-EOF\n\tit's\n\tEOF\njulia -e 'f(1)'",
    "cat <<A <<B\nx\nA\nit's\nB\njulia -e 'f(1)'",
    "cat <<'EOF'\nit's\nEOF\njulia -e 'f(1)'",
    "cat <<\"EOF\"\nit's\nEOF\njulia -e 'f(1)'",
    "cat <<\\EOF\nit's\nEOF\njulia -e 'f(1)'",
    "cat <<< 'x'\njulia -e 'f(1)'",
    "echo '1 << 2'\njulia script.jl",
    "julia -e 'println(1 << 2)'\njulia script.jl",
)
MORE_LEFT_ALONE = (
    "julia",
    "julia --project=.",
    "julia x.sh",
    "julia -v",
    "julia -qv",
    "/usr/bin/time -l julia -e 'f(1)'",
    "julia -m Foo",
    "julia -m Foo x.jl",
    "julia --module Foo -e 1",
    "julia --project=. <<'EOF'\nusing Pkg; Pkg.test()\nEOF",
    "cat <<EOF > x.sh\njulia -e 'f(1)'\nEOF",
    "echo 'using BenchmarkTools' | julia",
    "julia -e 'f(1",
    "julia -L setup.jl --sysimage img.so -- test/runtests.jl",
    "julia +release probe.jl",
    "julia --version=1 -e 1",
    "env julia -e 1",
    "timeout 60 julia -e 1",
    "cat probe.jl",
    "echo -e 'f(1)'",
    "echo julia -e 1",
    "grep -rn 'julia -e 1' src",
    "julia --version -e 1",
    "julia -v probe.jl",
    "julia -p 'f(1)'",
    "julia --procs 'f(1)'",
    "julia -p 4",
    "julia --eval='using Pkg; Pkg.status()'",
    "julia -e'using Pkg; Pkg.status()'",
    "julia -e '@time f()'",
    "julia -e '@btime f()'",
    "julia -e '@benchmark f()'",
    "julia -e '@ballocated f()'",
    "julia -e '@elapsed f()'",
)
# Each option of `julia` that takes the next word as its value, with a value of its own form: the
# value in the next word is no script, so the code or the script after it is read. No value ends in
# `.jl`, so that the value read as a script gives no note.
SPACED_VALUES = (
    ("--sysimage", "img.so"),
    ("--home", "/x"),
    ("--load", "setup"),
    ("--threads", "4"),
    ("--procs", "2"),
    ("--machine-file", "hosts"),
    ("--cpu-target", "native"),
    ("--banner", "no"),
    ("--startup-file", "no"),
    ("--handle-signals", "yes"),
    ("--sysimage-native-code", "yes"),
    ("--compiled-modules", "no"),
    ("--pkgimages", "no"),
    ("--gcthreads", "2"),
    ("--color", "yes"),
    ("--history-file", "no"),
    ("--depwarn", "no"),
    ("--warn-overwrite", "no"),
    ("--warn-scope", "yes"),
    ("--inline", "yes"),
    ("--check-bounds", "yes"),
    ("--math-mode", "ieee"),
    ("--heap-size-hint", "1G"),
    ("--hard-heap-limit", "8G"),
    ("--heap-target-increment", "1G"),
    ("--compile", "yes"),
    ("--compress-sysimage", "no"),
    ("--output-incremental", "no"),
    ("--timeout-for-safepoint-straggler", "60"),
    ("--trace-compile", "stderr"),
    ("--trace-dispatch", "stderr"),
    ("--task-metrics", "no"),
    ("--permalloc-pkgimg", "no"),
    ("--output-o", "x.o"),
    ("--output-ji", "x.ji"),
    ("--output-bc", "x.bc"),
    ("--output-unopt-bc", "x.bc"),
    ("--output-asm", "x.s"),
    ("--bug-report", "rr"),
    ("--bind-to", "127.0.0.1"),
    ("-O", "3"),
    ("-g", "2"),
)
SPACED_PROBES = tuple(
    command
    for option, value in SPACED_VALUES
    for command in (f"julia {option} {value} -e 'f(1)'", f"julia {option} {value} probe.jl")
)
# A simple command after a reserved word or a pattern of `case`, in a group, or in a group that
# reads a pipe or a file.
RESERVED_PROBES = (
    "if true; then julia -e 'f(1)'; fi",
    "if julia -e 'f(1)'; then :; fi",
    "if false; then :; elif julia -e 'f(1)'; then :; fi",
    "if false; then :; else julia -e 'f(1)'; fi",
    "for f in a b; do julia -e 'f(1)'; done",
    "while julia -e 'f(1)'; do :; done",
    "until julia -e 'f(1)'; do :; done",
    "! julia -e 'f(1)'",
    "! A=1 julia -e 'f(1)'",
    "{ julia -e 'f(1)'; }",
    "! { julia -e 'f(1)'; }",
    "then { cd x; julia probe.jl; }",
    "echo 'f(1)' | (cd x; julia)",
    "echo 'f(1)' | { cd x; julia; }",
    "echo 'f(1)' | (cd x; (julia))",
    "{ cd x; julia; } < probe.jl",
    "(cd x; julia) 2>err.txt < probe.jl",
    "diff <(julia -e 'f(1)') x",
    "echo 'f(1)' | cat <(julia)",
    "echo 'f(1)' |(cd x; julia)",
    "case a in a) julia -e 'f(1)';; esac",
    "echo 'f(1)' | { case a in a) julia;; esac; }",
    "{ case a in a) julia;; esac; } < probe.jl",
)
# Calls that hold no probe when groups, reserved words and option values are read: a `julia` with
# no code and no `.jl` script that reads no pipe and no file, one after `time`, or a `julia` word
# that is no command name.
RESERVED_LEFT_ALONE = (
    "{ time julia x.jl; }",
    "! time julia x.jl",
    "echo then julia -e 1",
    "{julia -e 1;}",
    "(cd x; julia)",
    "{ cd x; julia; }",
    "echo 'f(1)' | (cd x); julia",
    "(echo 'f(1)') | cat; julia",
    "cat <(echo x) julia -e 1",
    "x=$(julia) && julia",
    "(cd x; julia); cat < probe.jl",
    "cat < probe.jl <(julia)",
    "julia --startup-file no",
    "julia --color yes x.sh",
    "julia -O 3",
)
NOT_BASH = json.dumps({"tool_name": "Read", "tool_input": {"command": "julia -e 1", "file_path": "/x"}})


def note_payload(command: object) -> str:
    """The payload of a Bash call whose `tool_input.command` is `command`."""
    return json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})


def note_answer(data: bytes, cache: str = KAIMON_CACHE) -> tuple[str, str]:
    """('note', its text), ('silent', '') for exit 0 with no output, or what else `kaimon-note.py`
    did on the payload bytes `data` with the Kaimon cache `cache`. The hook reads its input as
    strict UTF-8, as under a UTF-8 locale, so a byte that is no UTF-8 raises in its read."""
    try:
        proc = subprocess.run(
            [sys.executable, KAIMON_NOTE],
            input=data,
            capture_output=True,
            env={**ENV, "KAIMON_CACHE_DIR": cache, "PYTHONIOENCODING": "utf-8"},
            timeout=TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout", ""
    failed = f"exit {proc.returncode}" if proc.returncode else "stderr" if proc.stderr else ""
    if failed or not proc.stdout.strip():
        return failed or "silent", ""
    try:
        out = json_value(proc.stdout.decode("utf-8"), "the output")["hookSpecificOutput"]
        text = out["additionalContext"]
    except UnicodeDecodeError, ValueError, KeyError, TypeError:
        return "unreadable output", ""
    if out["hookEventName"] != "PreToolUse" or not isinstance(text, str):
        return "other output", ""
    return "note", text


def note_wrong(data: bytes, keys: tuple[str, ...] | None, cache: str = KAIMON_CACHE) -> str | None:
    """What is wrong with the hook's answer to `data` with the Kaimon cache `cache`, or None: with
    `keys` None, exit 0 and no output; else a note of at most three lines that names NOTED and the
    keys `keys` in sorted order, and no other gate of the fixture."""
    got, text = note_answer(data, cache)
    if keys is None:
        return None if got == "silent" else got
    if got != "note":
        return got
    listed = "The live sessions are " + ", ".join(f"`{key}`" for key in keys) + "." if keys else ""
    other = [g for g in (*LIVE_GATES, STALE_GATE, *UNREAD_GATES) if g not in keys and g in text]
    if text.count("\n") > 2 or not all(n in text for n in NOTED) or listed not in text or other:
        return f"note {text!r}"
    return None


def kaimon_note_cases():
    """The cases of `kaimon-note.py`: (number of cases, number wrong)."""
    probe = ("julia --startup-file=no --project=. -e 'using Foo; Foo.f(1)'",)

    def payloads(commands: tuple[str, ...]) -> list[bytes]:
        return [note_payload(command).encode("utf-8") for command in commands]

    cases: list[tuple[str, list[bytes], tuple[str, ...] | None, str]] = [
        ("a -e probe gets the note", payloads(probe), LIVE_GATES, KAIMON_CACHE),
        (
            "a probe file after cd and an assignment gets the note",
            payloads(("cd /x && JULIA_NUM_THREADS=2 julia --project=env probe.jl",)),
            LIVE_GATES,
            KAIMON_CACHE,
        ),
        ("the calls left alone get no note", payloads(LEFT_ALONE), None, KAIMON_CACHE),
        (
            "a mixed call gets the note",
            payloads(("julia +1.12 -e 1 && julia -e 'f(1)'",)),
            LIVE_GATES,
            KAIMON_CACHE,
        ),
        (
            "an unreadable payload passes in silence",
            [
                b"not json",
                b"{}",
                b'{"tool_name": "Bash", "tool_input": {}}',
                b'{"tool_name": "Bash", "tool_input": "julia -e 1"}',
                NOT_BASH.encode("utf-8"),
                note_payload(7).encode("utf-8"),
                json.dumps({"tool_input": {"command": probe[0]}}).encode("utf-8"),
                b"",
                b"[1]",
                b"\xff",
            ],
            None,
            KAIMON_CACHE,
        ),
        ("a note with no gate directory names no key", payloads(probe), (), NO_GATES),
        ("a note with an empty gate directory names no key", payloads(probe), (), EMPTY_GATES),
        ("more probe forms get the note", payloads(MORE_PROBES), LIVE_GATES, KAIMON_CACHE),
        ("more calls left alone get no note", payloads(MORE_LEFT_ALONE), None, KAIMON_CACHE),
        (
            "a probe with an option value in the next word gets the note",
            payloads(SPACED_PROBES),
            LIVE_GATES,
            KAIMON_CACHE,
        ),
        (
            "a probe after a reserved word or in a group gets the note",
            payloads(RESERVED_PROBES),
            LIVE_GATES,
            KAIMON_CACHE,
        ),
        (
            "a group or a reserved word gives no note of its own",
            payloads(RESERVED_LEFT_ALONE),
            None,
            KAIMON_CACHE,
        ),
    ]
    wrong = 0
    for label, data, keys, cache in cases:
        bad = [(d, w) for d in data if (w := note_wrong(d, keys, cache)) is not None]
        wrong += bool(bad)
        mark = "BAD" if bad else "ok "
        got = "; ".join(f"{d[:80]!r}: {w}" for d, w in bad) or "as expected"
        print(f"{mark} {label}  [kaimon-no]  {got}")
    # A gate directory with no gate says that no session is live; one that cannot be listed says
    # nothing of the sessions.
    for label, cache, expected in (
        ("an empty gate directory is named as one", EMPTY_GATES, True),
        ("no gate directory gives no claim of the sessions", NO_GATES, False),
    ):
        _, text = note_answer(note_payload(probe[0]).encode("utf-8"), cache)
        right = bool(text) and ("No session is live." in text) == expected
        wrong += not right
        print(f"{'ok ' if right else 'BAD'} {label}  [kaimon-no]  {text[:60]!r}")
    return len(cases) + 2, wrong


# `registry-copies.py` warns after a Bash call that runs Julia when the registries directory of the
# first depot holds more than one `General.tar.*` file, or when `General.toml` names no newest one.
# Each depot of the fixture holds `registries/` with the files of REGISTRY_DEPOTS, each with its age
# in seconds, and `General.toml` naming the file `path`; a depot of None has no `registries/`.
REGISTRY_COPIES = HOOKS + "registry-copies.py"
REGISTRY_DEPOTS: dict[str, tuple[dict[str, int], str] | None] = {
    "one": ({"General.tar.zst": 60}, "General.tar.zst"),
    "newest": ({"General.tar.gz": 3600, "General.tar.zst": 60}, "General.tar.zst"),
    "older": ({"General.tar.gz": 60, "General.tar.zst": 3600}, "General.tar.zst"),
    "missing": ({"General.tar.zst": 60}, "General.tar.gz"),
    "none": None,
}


def registry_depot(name: str) -> str:
    """The path of the fixture depot `name` of REGISTRY_DEPOTS, written on first use."""
    depot = pathlib.Path(FIXTURE.name, f"depot-{name}")
    spec = REGISTRY_DEPOTS[name]
    if not depot.exists():
        depot.mkdir()
        if spec is not None:
            registries = depot / "registries"
            registries.mkdir()
            now = time.time()
            for file, age in spec[0].items():
                (registries / file).write_bytes(b"")
                os.utime(registries / file, (now - age, now - age))
            (registries / "General.toml").write_text(f'path = "{spec[1]}"\n', encoding="utf-8")
    return str(depot)


def registry_answer(data: bytes, depot: str | None) -> tuple[str, str]:
    """('warn', its text), ('silent', '') for exit 0 with no output, or what else
    `registry-copies.py` did on the payload bytes `data` with JULIA_DEPOT_PATH `depot`, or with
    none set when `depot` is None."""
    env = {k: v for k, v in ENV.items() if k != "JULIA_DEPOT_PATH"}
    if depot is not None:
        env["JULIA_DEPOT_PATH"] = depot + os.pathsep
    try:
        proc = subprocess.run(
            [sys.executable, REGISTRY_COPIES],
            input=data,
            capture_output=True,
            env={**env, "PYTHONIOENCODING": "utf-8"},
            timeout=TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout", ""
    failed = f"exit {proc.returncode}" if proc.returncode else "stderr" if proc.stderr else ""
    if failed or not proc.stdout.strip():
        return failed or "silent", ""
    try:
        out = json_value(proc.stdout.decode("utf-8"), "the output")["hookSpecificOutput"]
        text = out["additionalContext"]
    except UnicodeDecodeError, ValueError, KeyError, TypeError:
        return "unreadable output", ""
    if out["hookEventName"] != "PostToolUse" or not isinstance(text, str):
        return "other output", ""
    return "warn", text


def registry_cases():
    """The cases of `registry-copies.py`: (number of cases, number wrong)."""
    julia = note_payload("julia --project=. -e 'using Foo'").encode("utf-8")
    remedy = ("Pkg.Registry.update()", "delete the copy that `General.toml` does not name")
    # A case: label, payloads, depot name (None: JULIA_DEPOT_PATH unset, the fixture HOME has no
    # depot), and the texts that the warning holds, or None for no output.
    cases: list[tuple[str, list[bytes], str | None, tuple[str, ...] | None]] = [
        ("one copy that General.toml names gives no warning", [julia], "one", None),
        (
            "two copies, General.toml naming the newest, give a warning",
            [julia],
            "newest",
            (
                "`General.tar.gz` (modified",
                "`General.tar.zst` (modified",
                "names `General.tar.zst`, the newest",
                *remedy,
            ),
        ),
        (
            "two copies, General.toml naming the older, give a warning",
            [julia],
            "older",
            (
                "`General.tar.gz` (modified",
                "`General.tar.zst` (modified",
                "Pkg reads the older copy",
                *remedy,
            ),
        ),
        (
            "a General.toml that names a missing file gives a warning",
            [julia],
            "missing",
            ("names `General.tar.gz`, which is missing", *remedy),
        ),
        ("no registries directory gives no warning", [julia], "none", None),
        ("no depot below HOME gives no warning", [julia], None, None),
        (
            "more calls that run Julia give a warning",
            [
                note_payload(c).encode("utf-8")
                for c in (
                    "juliaup update",
                    "cd x && A=1 ~/.juliaup/bin/julia +1.13 x.jl",
                    "(cd x; julia -e 1) 2>&1",
                    "if true; then julia -e 1; fi",
                    "echo 1 | julia",
                    "echo $(julia -e 1)",
                    "> out julia -e 1",
                )
            ],
            "newest",
            remedy,
        ),
        (
            "a call that runs no Julia gives no warning",
            [
                note_payload(c).encode("utf-8")
                for c in (
                    "ls",
                    "grep -rn julia src",
                    'echo "julia -e 1"',
                    "cat x > julia",
                    "> julia ls",
                    "ls &> julia",
                    "echo 'julia",
                )
            ],
            "older",
            None,
        ),
        (
            "an unreadable payload gives no warning",
            [
                b"not json",
                b"{}",
                b"",
                b"[1]",
                b"\xff",
                b'{"tool_name": "Bash", "tool_input": "julia -e 1"}',
                note_payload(7).encode("utf-8"),
                NOT_BASH.encode("utf-8"),
            ],
            "older",
            None,
        ),
    ]
    wrong = 0
    for label, data, depot, texts in cases:
        path = None if depot is None else registry_depot(depot)
        bad: list[tuple[bytes, str]] = []
        for d in data:
            got, text = registry_answer(d, path)
            right = got == "silent" if texts is None else got == "warn" and all(t in text for t in texts)
            if not right:
                bad.append((d, f"{got} {text!r}"))
        wrong += bool(bad)
        mark = "BAD" if bad else "ok "
        got = "; ".join(f"{d[:80]!r}: {w}" for d, w in bad) or "as expected"
        print(f"{mark} {label}  [registry ]  {got}")
    return len(cases), wrong


# The groups of cases, in the order of a run of every group; each returns (number of cases, number
# wrong). `harness test` runs each group as the part `probe:<group>`.
GROUPS = {
    "commands": command_cases,
    "mib": mib_cases,
    "payloads": payload_cases,
    "manifest": manifest_cases,
    "drift": drift_cases,
    "omp": omp_cases,
    "opencode": oc_cases,
    "antigravity": agy_cases,
    "kaimon-note": kaimon_note_cases,
    "registry-copies": registry_cases,
}


if __name__ == "__main__":
    sys.exit(main())
