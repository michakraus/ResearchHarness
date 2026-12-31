"""The cases of `harness.profile`: template rendering, tree-name matching, `home` and `~`,
`autocommit_branch`, `cuda_memory_limit`, profile and model-table schemas, `leaks --commits`,
and `.githooks/pre-push`."""

import argparse
import contextlib
import dataclasses
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable
from typing import Any, cast
from unittest import mock

from harness import REPO, HarnessError, frontends
from harness.profile import (
    COMPONENTS,
    DUMMY,
    REQUIRED_TEXT,
    TEMPLATES,
    Context,
    Models,
    ModelTables,
    Profile,
    Seat,
    Setup,
    agent_effort,
    cmd_get,
    cmd_leaks,
    commit_hits,
    get,
    load,
    model_tables,
    name_hits,
    name_pattern,
    own_repository,
    profile_text,
    read_commits,
    read_models,
    render_data,
    render_file,
    render_text,
    tier_table,
    unused_agent_keys,
    values,
)

CASES: list[tuple[Any, Context, Any]] = [
    # (template, profile, expected); expected None means an error.
    ("{home}/.ssh", {"home": "/h"}, "/h/.ssh"),
    ("{file:~/.config/x} {env:HOME}", {}, "{file:~/.config/x} {env:HOME}"),
    ("{missing}", {}, None),
    ("{org}", {"org": ["a"]}, "a"),
    ("  {home}/{dir}/**,\n}\n", {"home": "/h", "dir": ["A", "B"]}, "  /h/A/**,\n  /h/B/**,\n}\n"),
    ("  {dir}\n", {"dir": ["A", "B"]}, None),
    ("  {dir},\n}\n", {"dir": []}, "}\n"),
    (["gh -R {org}/*", "x"], {"org": ["a", "b"]}, ["gh -R a/*", "gh -R b/*", "x"]),
    (["d:{extra}"], {"extra": []}, []),
    (["{home}/{dir}/**"], {"home": "/h", "dir": ["D"]}, ["/h/D/**"]),
    (["{a}{b}"], {"a": ["1"], "b": ["2"]}, None),
    ({"{home}": ["{home}"]}, {"home": "/h"}, {"/h": ["/h"]}),
    (
        "{\n  {t}\n}\n",
        {"t": {"a": {"m/x:1": 2}, "b": []}},
        '{\n  "a": {\n    "m/x:1": 2\n  },\n  "b": []\n}\n',
    ),
    ("{\n  {t}\n}\n", {"t": {}}, "{\n}\n"),
    ("  x: {t},\n", {"t": {"a": 1}}, None),
    (["{t}"], {"t": {"a": 1}}, None),
]


NAME_CASES: list[tuple[str, list[str]]] = [
    # (line, expected tree names), with the names Pkg, my-paper and org and the allowed org/Repo.
    ("Packages/Pkg/src", ["Pkg"]),
    ("Pkg.jl and Pkg's", ["Pkg", "Pkg"]),
    ("PkgBase MyPkg Pkg_x pkg", []),
    ("the my-paper repository", ["my-paper"]),
    ("github.com/org/Repo", []),
    ("github.com/org/Other", ["org"]),
    ("https://org.github.io/Repo/", []),
    ("https://org.github.io/", []),
    ("org.github.com", ["org"]),
]


def _commit_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_CONFIG_GLOBAL="/dev/null",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_AUTHOR_NAME="leaks",
        GIT_AUTHOR_EMAIL="leaks@example.org",
        GIT_COMMITTER_NAME="leaks",
        GIT_COMMITTER_EMAIL="leaks@example.org",
    )
    return env


def _commit_history(
    git: Callable[..., str],
    commit: Callable[..., str],
    note: Callable[[bytes], str],
) -> dict[str, str]:
    """Build the fixture repository history for `commit_cases` and return named commit SHAs."""
    shas: dict[str, str] = {}
    git("init", "-q", "-b", "main")
    shas["root"] = commit("root-Pkg.md", b"plain\n")
    commit("a.txt", b"one\n")
    shas["added"] = commit("a.txt", b"one\nthe LEAK here\n")
    shas["removed"] = commit("a.txt", b"one\n")
    shas["binary"] = commit("b.bin", b"\0\1\2 LEAK \0\n")
    shas["named"] = commit("a.txt", b"one\nPkg.jl\n")
    shas["unnamed"] = commit("a.txt", b"one\n")
    shas["path_added"] = commit("notes-Pkg.md", b"plain\n")
    shas["path_renamed"] = commit("notes-Pkg.md", None, "notes.md")
    shas["rename_in"] = commit("notes.md", None, "Pkg-notes.md")
    commit("Pkg-notes.md", None, "notes.md")
    shas["empty"] = commit("LEAK.txt", b"")
    shas["spaced"] = commit("a b.txt", b"x\nLEAK")
    git("switch", "-q", "-c", "side")
    commit("side-Pkg.md", b"plain\n")
    git("switch", "-q", "main")
    git("merge", "-q", "--no-ff", "-m", "merge", "side")
    shas["merge"] = git("rev-parse", "HEAD")
    # The messages: empty commits, so that the tree and the lines stay clean.
    shas["body"] = note(b"a clean subject\n\nthe LEAK in the body\n")
    shas["subject"] = note(b"Pkg: a subject\n")
    shas["own"] = note(b"see github.com/org/Pkg\n")
    shas["clean"] = commit("c.txt", b"clean\n")
    shas["no_message"] = note(b"")
    shas["latin"] = note(b"caf\xe9 LEAK\n")
    shas["both"] = note(b"LEAK and Pkg\n")
    git("switch", "-q", "-c", "side2")
    note(b"side\n")
    git("switch", "-q", "main")
    git("merge", "-q", "--no-ff", "-m", "merge LEAK", "side2")
    shas["merged"] = git("rev-parse", "HEAD")
    for name in ("b.bin", "LEAK.txt", "a b.txt", "root-Pkg.md", "side-Pkg.md"):
        commit(name)
    return shas


def _commit_hit_cases(repo: pathlib.Path, shas: dict[str, str], pattern: re.Pattern[str]) -> tuple[int, int]:
    """Check `commit_hits` on paths, lines, messages, and `read_commits` refusals."""
    wrong = 0
    cases = [
        ("a leak on an added line", [shas["added"]], 1),
        ("the same leak only on a removed line", [shas["removed"]], 0),
        ("a leak that one commit adds and a later one removes", [shas["added"], shas["removed"]], 1),
        ("a leak in a binary file", [shas["binary"]], 1),
        ("a tree name on an added line", [shas["named"]], 1),
        ("the same tree name only on a removed line", [shas["unnamed"]], 0),
        (
            "a tree name in a path that one commit adds and a later one renames away",
            [shas["path_added"], shas["path_renamed"]],
            1,
        ),
        ("a tree name in the new path of a pure rename", [shas["rename_in"]], 1),
        ("a leak in the path of an empty file", [shas["empty"]], 1),
        ("a tree name in a path of the root commit", [shas["root"]], 1),
    ]
    for label, commit_shas, expected_count in cases:
        got_count = len(commit_hits(commit_shas, ["LEAK"], pattern, None, repo))
        wrong += got_count != expected_count
        print(
            f"{'ok ' if got_count == expected_count else 'BAD'}  leaks --commits: {label} -> {got_count} hits"
        )
    got_places = [where for where, _ in commit_hits([shas["spaced"]], ["LEAK"], pattern, None, repo)]
    expected_places = [f"{shas['spaced'][:12]} a b.txt:2"]
    wrong += got_places != expected_places
    print(
        f"{'ok ' if got_places == expected_places else 'BAD'}  leaks --commits: the place of a leak in "
        f"a path with a space -> {got_places}"
    )
    got_places = [where for where, _ in commit_hits([shas["merge"]], ["LEAK"], pattern, None, repo)]
    expected_places = [f"{shas['merge'][:12]} side-Pkg.md:0"]
    wrong += got_places != expected_places
    print(
        f"{'ok ' if got_places == expected_places else 'BAD'}  leaks --commits: a tree name in a path "
        f"that a merge brings from its side parent -> {got_places}"
    )
    body, subject, own, clean, no_message, latin, both, merged = (
        shas["body"],
        shas["subject"],
        shas["own"],
        shas["clean"],
        shas["no_message"],
        shas["latin"],
        shas["both"],
        shas["merged"],
    )
    # (label, shas, tree names, allowed owner/name, expected places); the leak string is LEAK.
    message_cases: list[tuple[str, list[str], list[str], str | None, list[str]]] = [
        ("a leak in a message body", [body], ["Pkg"], None, [f"{body[:12]} message:3"]),
        ("a tree name in a message subject", [subject], ["Pkg"], None, [f"{subject[:12]} message:1"]),
        ("the own owner/name in a message", [own], ["Pkg", "org"], "org/Pkg", []),
        ("a clean message and clean content", [clean], ["Pkg"], None, []),
        ("an empty message", [no_message], ["Pkg"], None, []),
        (
            "a leak in the ASCII part of a message that is not UTF-8",
            [latin],
            ["Pkg"],
            None,
            [f"{latin[:12]} message:1"],
        ),
        (
            "a leak string and a tree name on one message line",
            [both],
            ["Pkg"],
            None,
            [f"{both[:12]} message:1"] * 2,
        ),
        ("a leak in a merge's message", [merged], ["Pkg"], None, [f"{merged[:12]} message:1"]),
        ("a SHA listed twice", [body, body], ["Pkg"], None, [f"{body[:12]} message:3"] * 2),
    ]
    for label, commit_shas, names, allowed, expected_list in message_cases:
        got_list = [
            where for where, _ in commit_hits(commit_shas, ["LEAK"], name_pattern(names), allowed, repo)
        ]
        wrong += got_list != expected_list
        print(f"{'ok ' if got_list == expected_list else 'BAD'}  leaks --commits: {label} -> {got_list}")
    (repo / "commits").write_text(f"{shas['added']}\n--output=x\n")
    try:
        read_commits(repo / "commits")
        read_result = "read"
    except HarnessError:
        read_result = "refused"
    wrong += read_result != "refused"
    print(
        f"{'ok ' if read_result == 'refused' else 'BAD'}  leaks --commits: a line that is not a SHA -> "
        f"{read_result}"
    )
    return len(cases) + 3 + len(message_cases), wrong


def _commit_cmd_leaks_cases(
    git: Callable[..., str],
    repo: pathlib.Path,
    tmp: pathlib.Path,
    shas: dict[str, str],
) -> tuple[int, int]:
    """Check `cmd_leaks` on the fixture tree, dummy renders, and adapter templates."""
    wrong = 0
    (tmp / "roots" / "Pkg").mkdir(parents=True)
    roots = f"[{json.dumps(str(tmp / 'roots'))}]"
    (tmp / "profile.toml").write_text(profile_text(leak='["LEAK"]', repository_roots=roots))
    (tmp / "commits").write_text(git("rev-list", "HEAD") + "\n")
    runs: list[tuple[str, pathlib.Path | None, int, list[str]]] = [
        ("the tree only", None, 0, []),
        (
            "the tree and every commit",
            tmp / "commits",
            1,
            [
                f"  {shas['added'][:12]} a.txt:2: 'LEAK'",
                f"  {shas['path_added'][:12]} notes-Pkg.md:0: 'Pkg'",
                f"  {shas['body'][:12]} message:3: 'LEAK'",
            ],
        ),
    ]
    for label, commits, status, lines in runs:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            got = cmd_leaks(argparse.Namespace(profile=tmp / "profile.toml", commits=commits), repo)
        ok = got == status and all(line in out.getvalue().splitlines() for line in lines)
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  leaks: {label} -> exit {got}")
    # The home directory as a leak string, `~` in the profile: the templates render with the
    # dummy under a home that is not the running user's, so they hold no hit.
    (tmp / "profile-home.toml").write_text(profile_text(leak='["~"]', repository_roots=roots))
    out = io.StringIO()
    with contextlib.redirect_stdout(out), mock.patch.dict(os.environ, HOME=str(tmp / "roots")):
        got = cmd_leaks(argparse.Namespace(profile=tmp / "profile-home.toml", commits=None), repo)
    summary = out.getvalue().splitlines()[-1]
    ok = got == 0 and summary.endswith(", 0 hits")
    wrong += not ok
    print(
        f"{'ok ' if ok else 'BAD'}  leaks: the running user's home as the leak string, and the templates "
        f"rendered with the dummy -> exit {got}, {summary.strip()!r}"
    )
    # The running host's name as a leak string: the dummy's `autocommit_branch` renders under a
    # host name that is not the running one, so the templates hold no hit.
    (tmp / "profile-host.toml").write_text(profile_text(leak='["leakhost"]', repository_roots=roots))
    out = io.StringIO()
    with (
        contextlib.redirect_stdout(out),
        mock.patch("socket.gethostname", return_value="leakhost.example.org"),
    ):
        got = cmd_leaks(argparse.Namespace(profile=tmp / "profile-host.toml", commits=None), repo)
    summary = out.getvalue().splitlines()[-1]
    ok = got == 0 and summary.endswith(", 0 hits")
    wrong += not ok
    print(
        f"{'ok ' if ok else 'BAD'}  leaks: the running host's name as the leak string, and the templates "
        f"rendered with the dummy -> exit {got}, {summary.strip()!r}"
    )
    # The templates that `harness leaks` renders: TEMPLATES and each adapter's. The leak string is
    # the suffix of a rendered template's name, so each template it renders is one hit on line 0.
    (tmp / "profile-templates.toml").write_text(
        profile_text(leak='[" (rendered with the dummy)"]', repository_roots=roots)
    )
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cmd_leaks(argparse.Namespace(profile=tmp / "profile-templates.toml", commits=None), repo)
    rendered = {
        line.strip().rsplit(" (rendered with the dummy):0: ", 1)[0]
        for line in out.getvalue().splitlines()
        if " (rendered with the dummy):0: " in line
    }
    adapters = {t for adapter in frontends.load() for t in adapter.TEMPLATES}
    ok = bool(adapters - set(TEMPLATES)) and rendered == set(TEMPLATES) | adapters
    wrong += not ok
    print(
        f"{'ok ' if ok else 'BAD'}  leaks: renders TEMPLATES and each adapter's TEMPLATES -> "
        f"{len(rendered)} templates, missing {sorted((set(TEMPLATES) | adapters) - rendered)}"
    )
    return len(runs) + 3, wrong


@dataclasses.dataclass(frozen=True, slots=True)
class _CommitFixture:
    """Fixture helpers and paths shared across `commit_cases` sub-checks."""

    git: Callable[..., str]
    commit: Callable[..., str]
    note: Callable[[bytes], str]
    repo: pathlib.Path
    tmp: pathlib.Path
    env: dict[str, str]


def _commit_limit_cases(fx: _CommitFixture) -> tuple[int, int]:
    """Check security-model limits: author name, annotated tag, git note vs commit message."""
    git, note, repo, tmp = fx.git, fx.note, fx.repo, fx.tmp
    wrong = 0
    # The limits that docs/src/safeguards/security-model.md states: a leak only in a commit's
    # author name, only in the message of an annotated tag on a listed commit, or only in a note
    # on one, is no hit; the same leak in a listed commit's message is one, so the fixture can
    # see it. Empty commits.
    git("commit", "-q", "--allow-empty", "-m", "clean", GIT_AUTHOR_NAME="the LEAK author")
    author = git("rev-parse", "HEAD")
    tagged = note(b"clean\n")
    git("tag", "-a", "v1", "-m", "the LEAK in a tag", tagged)
    noted = note(b"clean\n")
    git("notes", "add", "-m", "the LEAK in a note", noted)
    messaged = note(b"the LEAK in a message\n")
    limits = [
        ("a leak only in a commit's author name", author, git("show", "-s", "--format=%an", author), 0),
        (
            "a leak only in the message of an annotated tag on the commit",
            tagged,
            git("tag", "-l", "--format=%(contents)", "v1"),
            0,
        ),
        ("a leak only in a git note on the commit", noted, git("notes", "show", noted), 0),
        (
            "the same leak in the commit's message",
            messaged,
            git("show", "-s", "--format=%B", messaged),
            1,
        ),
    ]
    for label, sha, shown, expected in limits:
        (tmp / "commits").write_text(sha + "\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = cmd_leaks(
                argparse.Namespace(profile=tmp / "profile.toml", commits=tmp / "commits"), repo
            )
        summary = out.getvalue().splitlines()[-1]
        ok = "LEAK" in shown and status == min(expected, 1) and summary.endswith(f", {expected} hits")
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  leaks --commits: {label} -> exit {status}, {summary.strip()!r}")
    return len(limits), wrong


def _commit_edge_cases(
    fx: _CommitFixture,
    own: str,
    pattern: re.Pattern[str],
) -> tuple[int, int]:
    """Check security-model limits, evil/conflict merges, quoted paths, and non-checkout origin."""
    git, commit, repo, tmp, env = fx.git, fx.commit, fx.repo, fx.tmp, fx.env
    n_limits, wrong = _commit_limit_cases(fx)
    # An evil merge: a path that the merge itself adds, so it differs from both parents and
    # `-m` names it twice, and a path that differs from the second parent only.
    git("switch", "-q", "-c", "side3")
    commit("s.txt", b"side\n")
    git("switch", "-q", "main")
    commit("m-Pkg.md", b"main\n")
    git("merge", "-q", "--no-ff", "--no-commit", "side3")
    (repo / "evil-Pkg.md").write_bytes(b"evil\n")
    git("add", "--", "evil-Pkg.md")
    git("commit", "-q", "-m", "merge")
    evil = git("rev-parse", "HEAD")
    # A merge whose resolution adds a LEAK line that neither parent has, after a line of the
    # second parent that it removes.
    commit("f.txt", b"base\n")
    git("switch", "-q", "-c", "side4")
    commit("f.txt", b"side\n")
    git("switch", "-q", "main")
    commit("f.txt", b"main\n")
    subprocess.run(
        ["git", "merge", "-q", "--no-ff", "side4"],  # noqa: S607 -- git runs from PATH
        cwd=repo,
        env=env,
        capture_output=True,
        check=False,
        timeout=60,
    )
    (repo / "f.txt").write_bytes(b"main\nLEAK\n")
    git("add", "--", "f.txt")
    git("commit", "-q", "-m", "merge")
    resolved = git("rev-parse", "HEAD")
    # Paths that git quotes in a diff header: a non-ASCII character, and a `"`.
    cafe = commit("café.txt", b"LEAK\n")
    quote = commit('a"b.txt', b"LEAK\n")
    place_cases = [
        (
            "an evil merge names each path once, the one that differs from the second parent only too",
            evil,
            [f"{evil[:12]} evil-Pkg.md:0", f"{evil[:12]} m-Pkg.md:0"],
        ),
        (
            "a line that a merge's resolution adds, which neither parent has",
            resolved,
            [f"{resolved[:12]} f.txt:2"],
        ),
        ("a leak in a path with a non-ASCII character", cafe, [f"{cafe[:12]} café.txt:1"]),
        ('a leak in a path with a "', quote, [f'{quote[:12]} a"b.txt:1']),
    ]
    for label, sha, expected_places in place_cases:
        got = [where for where, _ in commit_hits([sha], ["LEAK"], pattern, None, repo)]
        wrong += got != expected_places
        print(f"{'ok ' if got == expected_places else 'BAD'}  leaks --commits: {label} -> {got}")
    # `cmd_leaks` allows the owner/name of the origin of `repo`, not that of this checkout: the
    # message of `own` names org/Pkg, and Pkg is a tree name.
    for name in ("m-Pkg.md", "evil-Pkg.md", "f.txt", "café.txt", 'a"b.txt'):
        commit(name)
    git("remote", "add", "origin", "https://github.com/org/Pkg.git")
    (tmp / "commits").write_text(own + "\n")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        status = cmd_leaks(argparse.Namespace(profile=tmp / "profile.toml", commits=tmp / "commits"), repo)
    summary = out.getvalue().splitlines()[-1]
    ok = (
        own_repository(repo) == "org/Pkg" != own_repository() and status == 0 and summary.endswith(", 0 hits")
    )
    wrong += not ok
    print(
        f"{'ok ' if ok else 'BAD'}  leaks --commits: the own owner/name of a repository whose origin "
        f"is not this checkout's -> exit {status}, {summary.strip()!r}"
    )
    return n_limits + len(place_cases) + 1, wrong


def commit_cases() -> tuple[int, int]:
    """The cases of `leaks --commits` on a fixture repository: (number of cases, number wrong)."""
    env = _commit_env()
    with tempfile.TemporaryDirectory(prefix="harness-leaks-") as tmp_name:
        tmp = pathlib.Path(tmp_name)
        repo = tmp / "repo"
        repo.mkdir()

        def git(*args: str, **extra: str) -> str:
            """`git args` in the fixture; `extra` sets variables of its environment."""
            return subprocess.run(
                ["git", *args],  # noqa: S607 -- git runs from PATH
                cwd=repo,
                env={**env, **extra},
                check=True,
                capture_output=True,
                text=True,
                timeout=60,
            ).stdout.strip()

        def commit(name: str, data: bytes | None = None, *move: str) -> str:
            if move:
                git("mv", "--", name, *move)
            elif data is None:
                git("rm", "-q", "--", name)
            else:
                (repo / name).write_bytes(data)
                git("add", "--", name)
            git("commit", "-q", "-m", "change")  # a clean message: the cases of a message are below
            return git("rev-parse", "HEAD")

        def note(message: bytes) -> str:
            """An empty commit with the message `message`, bytes taken as they are."""
            (tmp / "message").write_bytes(message)
            git(
                "commit",
                "-q",
                "--allow-empty",
                "--allow-empty-message",
                "--cleanup=verbatim",
                "-F",
                str(tmp / "message"),
            )
            return git("rev-parse", "HEAD")

        shas = _commit_history(git, commit, note)
        pattern = name_pattern(["Pkg"])
        n1, w1 = _commit_hit_cases(repo, shas, pattern)
        n2, w2 = _commit_cmd_leaks_cases(git, repo, tmp, shas)
        fx = _CommitFixture(git=git, commit=commit, note=note, repo=repo, tmp=tmp, env=env)
        n3, w3 = _commit_edge_cases(fx, shas["own"], pattern)
    return n1 + n2 + n3, w1 + w2 + w3


# The tools that `.githooks/pre-push` starts from the PATH in `prepush_case`, besides the stubs.
PREPUSH_TOOLS = ["bash", "sh", "git", "mktemp", "rm", "cat", "tail", "head", "grep", "awk"]


KIT_TESTS = ["update-check", "check-check", "driver-check", "render-check", "script-check"]
KIT_SKIP = "skip  chezmoi: not found; CI runs the kit's tests"
COMPILE = "-m compileall -q lib hooks scripts adapters"


NO_INTERPRETER = "pre-push: bin/harness names no interpreter of the Python environment"
# The checks of the strict profile, as the stubs of the environment's tools log them; {python} is
# the environment's interpreter.
STRICT = [
    "ruff format --check --no-cache .",
    "ruff check --no-cache .",
    "basedpyright --pythonpath {python} --baselinemode=lock",
]


def failing_tool(tools: pathlib.Path, repo: pathlib.Path, fails: str) -> None:
    """Where `fails` is "shellcheck" or "julia": a stub of that tool in `tools` that exits 1, and a
    Julia test file in `repo`, which selects julia."""
    if fails in ("shellcheck", "julia"):
        (tools / fails).write_text("#!/bin/sh\nexit 1\n")
        (tools / fails).chmod(0o755)
        (repo / "fixture-test.jl").write_text("")


@dataclasses.dataclass(frozen=True, slots=True)
class PrepushRun:
    """Captured results of one `.githooks/pre-push` run in `prepush_case`."""

    url: str
    code: int | None
    text: str
    origin: str | None
    kit_tests: list[str]
    commands: list[str]
    compile_runs: list[str]
    checks: list[str]
    in_checkout: bool
    expected: list[str]


def _setup_prepush_env(
    tmp: pathlib.Path,
    tools: pathlib.Path,
    repo: pathlib.Path,
    lacks: tuple[str, ...],
    fails: str,
) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path, pathlib.Path, pathlib.Path, list[str]]:
    """Populate the stub harness, Python environment, and strict-tool stubs for `prepush_case`."""
    stdin_dir = tmp / "stdin-dir"
    (tools / "gitleaks").write_text(
        '#!/bin/sh\n[ "$1" = version ] && echo v8.24.0\n'
        f"[ \"$1\" = stdin ] && {{ cat >/dev/null; pwd -P > '{stdin_dir}'; }}\nexit 0\n"
    )
    (tools / "gitleaks").chmod(0o755)
    (repo / "bin").mkdir(parents=True)
    # The stub names the environment's interpreter as bin/harness does, by `environment_path`
    # and `interpreter`, and runs its commands only as a script.
    (repo / "bin" / "harness").write_text(
        "import os, subprocess, sys\n"
        "def environment_path():\n"
        "    return os.environ['STUB_ENVIRONMENT']\n"
        "def interpreter(environment):\n"
        "    return os.path.join(environment, 'bin', 'python')\n"
        "if __name__ == '__main__':\n"
        "    open(os.environ['HARNESS_RAN'], 'a').write(sys.argv[1] + '\\n')\n"
        "    if sys.argv[1] == 'leaks':\n"
        "        url = subprocess.run(['git', 'remote', 'get-url', 'origin'], capture_output=True,\n"
        "                             text=True).stdout\n"
        "        open(os.environ['ORIGIN_SEEN'], 'w').write(url.strip())\n"
        "    print('0 cases, 0 wrong')\n"
    )
    environment, harness_ran, compiled = (
        tmp / "environment with space",
        tmp / "harness-ran",
        tmp / "compiled",
    )
    (environment / "bin").mkdir(parents=True)
    if "python" not in lacks:
        (environment / "bin" / "python").write_text(f"#!/bin/sh\necho \"$*\" >> '{compiled}'\n")
        (environment / "bin" / "python").chmod(0o644 if fails == "python" else 0o755)
    strict = tmp / "strict"
    python = str(environment / "bin" / "python")
    expected = [command.format(python=python) for command in STRICT]
    failing = fails.format(python=python)
    for directory, prefix, names in (
        (environment / "bin", "", [t for t in ("ruff", "basedpyright") if t not in lacks]),
        (tools, "PATH ", ["ruff", "basedpyright"]),
    ):
        for name in names:
            # The command of STRICT that `fails` names exits 1.
            (directory / name).write_text(
                f'#!/bin/sh\nline="{prefix}{name} $*"\necho "$line | $(pwd)" >> \'{strict}\'\n'
                f"[ \"${{line% }}\" = '{failing}' ] && exit 1\nexit 0\n"
            )
            (directory / name).chmod(0o755)
    failing_tool(tools, repo, fails)
    return stdin_dir, environment, harness_ran, compiled, strict, expected


def _report_prepush_result(
    run: PrepushRun,
    kit_fails: str | None,
    *,
    no_environment: bool,
    lacks: tuple[str, ...],
    fails: str,
) -> tuple[int, int]:
    """Evaluate and print the verdict line for one `prepush_case` run."""
    strict_runs = [line.partition(" | ")[0].strip() for line in run.checks]
    # The hook's clone is repo/ below the hook's own directory under TMPDIR, not the fixture's repo/.
    in_clone = all(
        line.partition(" | ")[2].endswith("/repo") and "/harness-pre-push." in line for line in run.checks
    )
    lines = run.text.strip().splitlines() or ["no output"]
    if kit_fails:
        refusal = f"pre-push: refused, the kit's tests failed: examples/dotfiles/tests/{kit_fails}.py"
        ok = run.code == 1 and run.origin == run.url and run.kit_tests == KIT_TESTS and lines[-1] == refusal
        print(
            f"{'ok ' if ok else 'BAD'}  pre-push: with chezmoi on the PATH, the kit's tests run and "
            f"{kit_fails}.py exiting 1 refuses the push -> exit {run.code}, ran {run.kit_tests}, "
            f"{lines[-1]!r}"
        )
        return 1, int(not ok)
    if no_environment:
        ok = (
            run.code == 1
            and NO_INTERPRETER in lines
            and run.compile_runs == []
            and run.checks == []
            and run.commands == ["leaks", "test"]
            and any(line.startswith("pre-push: refused;") for line in lines)
        )
        print(
            f"{'ok ' if ok else 'BAD'}  pre-push: when bin/harness names no interpreter of the "
            f"environment, the hook says so, runs no compile check and no check of the strict profile "
            f"and refuses the push -> exit {run.code}, compile {run.compile_runs}, checks {run.checks}, "
            f"{[line for line in lines if line.startswith('pre-push:')]}"
        )
        return 1, int(not ok)
    unstarted = "python" in lacks or fails == "python"
    if lacks or unstarted:
        said = [line for line in lines if line.startswith("pre-push: no ")]
        absent = [tool for tool in lacks if tool != "python"]
        ok = (
            run.code == 1
            and strict_runs == ([] if absent else run.expected)
            and len(said) == len(absent)
            and all(f"pre-push: no {tool} in " in line for tool, line in zip(absent, said, strict=True))
            and all("harness install --apply" in line for line in said)
            and any(line.startswith("pre-push: cannot start ") for line in lines) == unstarted
            and "Traceback" not in run.text
            and lines[-1].startswith("pre-push: refused;")
        )
        interpreter = "absent" if "python" in lacks else "not executable"
        print(
            f"{'ok ' if ok else 'BAD'}  pre-push: "
            + (f"an interpreter that is {interpreter}: one line says so; " if unstarted else "")
            + f"an environment that lacks {' and '.join(absent) or 'neither tool'}, "
            f"with both tools on the PATH: one line per tool that names harness install --apply, "
            f"the checks run where it lacks neither, the push is refused with the last line "
            f"-> exit {run.code}, checks {strict_runs}, "
            f"{[line for line in lines if line.startswith('pre-push:')]}, traceback {'Traceback' in run.text}"
        )
        return 1, int(not ok)
    if fails:
        ok = (
            run.code == 1
            and strict_runs == run.expected
            and any(line.startswith("pre-push: refused;") for line in lines)
        )
        print(
            f"{'ok ' if ok else 'BAD'}  pre-push: `{fails}` fails: all three checks of the strict "
            f"profile run and the push is refused -> exit {run.code}, checks {strict_runs}, "
            f"{[line for line in lines if line.startswith('pre-push:')]}"
        )
        return 1, int(not ok)
    ok = (
        run.code == 0
        and run.origin == run.url
        and KIT_SKIP in lines
        and run.kit_tests == []
        and run.commands == ["leaks", "test"]
        and run.compile_runs == [COMPILE]
        and strict_runs == run.expected
        and in_clone
        and run.in_checkout
        and not any("python3.14" in line for line in lines)
    )
    print(
        f"{'ok ' if ok else 'BAD'}  pre-push: harness leaks runs in the clone with the checkout's "
        f"origin URL, gitleaks stdin runs in the checkout, bin/harness test runs once, the compile "
        f"check runs on the environment's interpreter, "
        f"the three checks of the strict profile run in the clone with the environment's tools, "
        f"and without chezmoi the kit's tests skip with one line "
        f"-> exit {run.code}, origin {run.origin!r}, harness {run.commands}, compile {run.compile_runs}, "
        f"checks {run.checks}, gitleaks stdin in the checkout {run.in_checkout}, "
        f"skip line {KIT_SKIP in lines}, {lines[-1]!r}"
    )
    return 1, int(not ok)


def prepush_case(
    path: str | None = None,
    kit_fails: str | None = None,
    *,
    no_environment: bool = False,
    lacks: tuple[str, ...] = (),
    fails: str = "",
) -> tuple[int, int]:
    """`.githooks/pre-push` on a fixture checkout whose `origin` is a GitHub URL, for a push to
    main, with stubs of gitleaks, of `bin/harness` and of the Python environment's interpreter,
    and no shellcheck, julia or chezmoi on the PATH: `harness leaks` runs in the hook's clone with
    that URL as its `origin`, not the path of the checkout, `gitleaks stdin` runs in the checkout,
    where a `.gitleaksignore` of the working tree applies, `bin/harness test` runs once, the
    compile check runs on the interpreter that the stub's `interpreter(environment_path())`
    names, the three checks of STRICT, with that interpreter for {python}, run in the clone from
    the environment's bin/, and the kit's
    tests are skipped with one line. The environment's `ruff` and `basedpyright` and a second pair
    first on the PATH are stubs that log their arguments. With `no_environment`, the stub's
    `environment_path` raises: the hook prints NO_INTERPRETER, runs no compile check and no check
    of STRICT, and refuses the push. With `lacks`, the names of tools that the environment lacks:
    the hook prints one line per tool of `ruff` and `basedpyright` that names `harness install
    --apply`, runs no check of STRICT and no tool of the PATH, and refuses the push with its last
    line, without a traceback. With "python" in `lacks` the environment has no interpreter, and
    with `fails` "python" one without the execute bit: the hook prints one line that it cannot
    start the interpreter, goes on as with the other tools of `lacks` or runs the three checks of
    STRICT where there are none, and refuses the push with its last line. With `fails`, one
    command of STRICT, whose stub exits 1, or "shellcheck" or "julia", a stub on the PATH that
    exits 1, with a Julia test file in the commit: the hook still runs all three checks of STRICT
    and refuses the push. With `kit_fails`,
    the name of one of KIT_TESTS, a stub of chezmoi is on the PATH and the fixture holds the five
    kit tests, of which that one exits 1: the hook runs all five and refuses the push with one
    line that names it. The tools are linked from `path`, this process's PATH by default, without a
    directory named `git-core`: git puts its exec path first in a hook's PATH, and a `git` started
    from a link to that copy looks for `git-upload-pack` beside the link. (number of cases, number
    wrong)"""
    search = os.pathsep.join(
        d
        for d in (os.environ.get("PATH", "") if path is None else path).split(os.pathsep)
        if pathlib.PurePath(d).name != "git-core"
    )
    env = _commit_env()
    url = "https://github.com/owner/fixture.git"
    with tempfile.TemporaryDirectory(prefix="harness-pre-push-") as tmp_name:
        tmp = pathlib.Path(tmp_name)
        tools, repo, seen = tmp / "bin", tmp / "repo", tmp / "origin-seen"
        tools.mkdir()
        missing = [tool for tool in PREPUSH_TOOLS if shutil.which(tool, path=search) is None]
        if missing:
            print(f"BAD  pre-push: the case needs {', '.join(missing)} on the PATH; it does not run")
            return 1, 1
        for tool in PREPUSH_TOOLS:
            # `missing` is empty, so each tool is found.
            (tools / tool).symlink_to(cast("str", shutil.which(tool, path=search)))
        (tools / "python3").symlink_to(sys.executable)
        stdin_dir, environment, harness_ran, compiled, strict, expected = _setup_prepush_env(
            tmp, tools, repo, lacks, fails
        )
        ran = tmp / "kit-ran"
        if kit_fails:
            (tools / "chezmoi").write_text("#!/bin/sh\nexit 0\n")
            (tools / "chezmoi").chmod(0o755)
            (repo / "examples" / "dotfiles" / "tests").mkdir(parents=True)
            for name in KIT_TESTS:
                (repo / "examples" / "dotfiles" / "tests" / f"{name}.py").write_text(
                    "import os, sys\n"
                    f"open(os.environ['KIT_RAN'], 'a').write({name!r} + '\\n')\n"
                    f"sys.exit({int(name == kit_fails)})\n"
                )

        def git(*args: str) -> str:
            return subprocess.run(
                ["git", *args],  # noqa: S607 -- git runs from PATH
                cwd=repo,
                env=env,
                check=True,
                capture_output=True,
                text=True,
                timeout=60,
            ).stdout.strip()

        git("init", "-q", "-b", "main")
        git("add", "--", ".")
        git("commit", "-q", "-m", "fixture")
        git("remote", "add", "origin", url)
        sha = git("rev-parse", "HEAD")
        named = {} if no_environment else {"STUB_ENVIRONMENT": str(environment)}
        try:
            p = subprocess.run(
                [str(REPO / ".githooks" / "pre-push"), "origin", url],
                input=f"refs/heads/main {sha} refs/heads/main {'0' * 40}\n",
                cwd=repo,
                env={
                    **env,
                    "PATH": str(tools),
                    "ORIGIN_SEEN": str(seen),
                    "TMPDIR": str(tmp),
                    "KIT_RAN": str(ran),
                    "HARNESS_RAN": str(harness_ran),
                    **named,
                },
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            code, text = p.returncode, p.stdout + p.stderr
        except subprocess.TimeoutExpired:
            code, text = None, "TIMEOUT"
        run = PrepushRun(
            url=url,
            code=code,
            text=text,
            origin=seen.read_text() if seen.exists() else None,
            kit_tests=ran.read_text().split() if ran.exists() else [],
            commands=harness_ran.read_text().split() if harness_ran.exists() else [],
            compile_runs=compiled.read_text().splitlines() if compiled.exists() else [],
            checks=strict.read_text().splitlines() if strict.exists() else [],
            in_checkout=stdin_dir.exists() and stdin_dir.read_text().strip() == str(repo.resolve()),
            expected=expected,
        )
    return _report_prepush_result(run, kit_fails, no_environment=no_environment, lacks=lacks, fails=fails)


# The stub of `bin/harness` for `prepush_main_run`: it names the environment's interpreter as the
# real one does, logs its first argument, and finds a leak or fails the suite where the case says so.
MAIN_STUB = (
    "import os, sys\n"
    "def environment_path():\n"
    "    return os.environ['STUB_ENVIRONMENT']\n"
    "def interpreter(environment):\n"
    "    return os.path.join(environment, 'bin', 'python')\n"
    "if __name__ == '__main__':\n"
    "    open(os.environ['HARNESS_RAN'], 'a').write(sys.argv[1] + '\\n')\n"
    "    if sys.argv[1] == 'leaks' and os.environ.get('STUB_LEAK'):\n"
    "        print('1 hit'); sys.exit(1)\n"
    "    if sys.argv[1] == 'test' and os.environ.get('STUB_SUITE_FAILS'):\n"
    "        for line in ('ok   first: fine', 'BAD  second: wrong', 'detail of second',\n"
    "                     'ok   third: fine', '3 cases, 1 wrong'):\n"
    "            print(line)\n"
    "        sys.exit(1)\n"
    "    print('0 cases, 0 wrong')\n"
)


def prepush_main_run(scenario: str) -> tuple[int | None, list[str], list[str], str | None]:
    """`.githooks/pre-push` for a push to main on a fixture checkout with the commit "fixture", with
    the stubs of `prepush_case` and no shellcheck, julia or chezmoi on the PATH. The scenario sets
    the pushed commit and the old main: "empty" pushes the SHA that main holds, and "range" and
    "project" push the commit "second" on top of it, with a `Project.toml` in it for "project";
    "leak" makes the stub of `harness leaks` find a leak and "suite" makes the stub of `harness
    test` fail. (exit status, output lines, the commands of bin/harness that ran, the text that
    gitleaks stdin read, None where it read none)"""
    search = os.pathsep.join(
        d for d in os.environ.get("PATH", "").split(os.pathsep) if pathlib.PurePath(d).name != "git-core"
    )
    env = _commit_env()
    url = "https://github.com/owner/fixture.git"
    with tempfile.TemporaryDirectory(prefix="harness-pre-push-") as tmp_name:
        tmp = pathlib.Path(tmp_name)
        tools, repo, environment = tmp / "bin", tmp / "repo", tmp / "environment"
        for directory in (tools, repo / "bin", environment / "bin"):
            directory.mkdir(parents=True)
        for tool in PREPUSH_TOOLS:
            found = shutil.which(tool, path=search)
            if found is None:
                return None, [f"the case needs {tool} on the PATH"], [], None
            (tools / tool).symlink_to(found)
        (tools / "python3").symlink_to(sys.executable)
        stdin_text, harness_ran = tmp / "stdin-text", tmp / "harness-ran"
        (tools / "gitleaks").write_text(
            '#!/bin/sh\n[ "$1" = version ] && echo v8.24.0\n'
            f"[ \"$1\" = stdin ] && cat > '{stdin_text}'\nexit 0\n"
        )
        (tools / "gitleaks").chmod(0o755)
        for name in ("python", "ruff", "basedpyright"):
            (environment / "bin" / name).write_text("#!/bin/sh\nexit 0\n")
            (environment / "bin" / name).chmod(0o755)
        (repo / "bin" / "harness").write_text(MAIN_STUB)

        def git(*args: str) -> str:
            return subprocess.run(
                ["git", *args],  # noqa: S607 -- git runs from PATH
                cwd=repo,
                env=env,
                check=True,
                capture_output=True,
                text=True,
                timeout=60,
            ).stdout.strip()

        git("init", "-q", "-b", "main")
        git("add", "--", ".")
        git("commit", "-q", "-m", "fixture")
        git("remote", "add", "origin", url)
        sha = old = git("rev-parse", "HEAD")
        if scenario in ("range", "project"):
            (repo / ("Project.toml" if scenario == "project" else "second.txt")).write_text("second\n")
            git("add", "--", ".")
            git("commit", "-q", "-m", "second")
            sha = git("rev-parse", "HEAD")
        elif scenario != "empty":
            old = "0" * 40
        switches = {"STUB_LEAK": "1"} if scenario == "leak" else {}
        switches |= {"STUB_SUITE_FAILS": "1"} if scenario == "suite" else {}
        try:
            p = subprocess.run(
                [str(REPO / ".githooks" / "pre-push"), "origin", url],
                input=f"refs/heads/main {sha} refs/heads/main {old}\n",
                cwd=repo,
                env={
                    **env,
                    **switches,
                    "PATH": str(tools),
                    "TMPDIR": str(tmp),
                    "STUB_ENVIRONMENT": str(environment),
                    "HARNESS_RAN": str(harness_ran),
                },
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return None, ["TIMEOUT"], [], None
        ran = harness_ran.read_text().split() if harness_ran.exists() else []
        messages = stdin_text.read_text() if stdin_text.exists() else None
    return p.returncode, (p.stdout + p.stderr).strip().splitlines() or ["no output"], ran, messages


# What a scenario's check reads: the exit status, the output lines, the commands of bin/harness
# that ran, and the text that gitleaks stdin read.
MainCheck = Callable[[int | None, list[str], list[str], str | None], bool]

# The pushes to main of `prepush_main_run`: each names the line of the hook that it pins.
MAIN_SCENARIOS: tuple[tuple[str, str, MainCheck], ...] = (
    (
        "leak",
        "a leak found by harness leaks: the hook refuses the push with one line and runs no suite",
        lambda code, lines, ran, _messages: (
            code == 1
            and ran == ["leaks"]
            and any(
                line.startswith("pre-push: refused, harness leaks") and "found a leak" in line
                for line in lines
            )
        ),
    ),
    (
        "suite",
        "a failing suite: the hook prints the wrong case, its lines and the summary, and no case that passed",
        lambda code, lines, _ran, _messages: (
            code == 1
            and "BAD  second: wrong" in lines
            and "detail of second" in lines
            and "3 cases, 1 wrong" in lines
            and "ok   first: fine" not in lines
            and "ok   third: fine" not in lines
        ),
    ),
    (
        "empty",
        "a push of the SHA that main already holds: gitleaks stdin reads no message",
        lambda code, _lines, _ran, messages: code == 0 and messages == "",
    ),
    (
        "range",
        "a push of one commit on an old main: gitleaks stdin reads that message and not the old one",
        lambda code, _lines, _ran, messages: (
            code == 0 and messages is not None and "second" in messages and "fixture" not in messages
        ),
    ),
    (
        "project",
        "a push whose commit changes Project.toml: the hook selects the Julia tests",
        lambda code, lines, _ran, _messages: (
            code == 0 and any(line.startswith("Julia selection:") for line in lines)
        ),
    ),
)


def prepush_main_cases() -> tuple[int, int]:
    """One case for each of MAIN_SCENARIOS. (number of cases, number wrong)"""
    wrong = 0
    for scenario, label, check in MAIN_SCENARIOS:
        code, lines, ran, messages = prepush_main_run(scenario)
        ok = check(code, lines, ran, messages)
        wrong += not ok
        print(
            f"{'ok ' if ok else 'BAD'}  pre-push: {label} -> exit {code}, harness {ran}, "
            f"messages {messages!r}, {lines[-1]!r}"
        )
    return len(MAIN_SCENARIOS), wrong


def _branch_fixture_cases(
    repo: pathlib.Path, env: dict[str, str], url: str
) -> list[tuple[str, str, str, int, str]]:
    """Build the topic-branch fixture history and return (label, sha, remote_sha, exit, marker)."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args],  # noqa: S607 -- git runs from PATH
            cwd=repo,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        ).stdout.strip()

    def commit(name: str, content: str | None = None) -> str:
        if content is None:
            git("rm", "-q", "--", name)
        else:
            (repo / name).write_text(content)
            git("add", "--", name)
        git("commit", "-q", "-m", f"change {name}")
        return git("rev-parse", "HEAD")

    git("init", "-q", "-b", "main")
    git("add", "--", "bin/harness")
    git("commit", "-q", "-m", "fixture")
    base = git("rev-parse", "HEAD")
    git("remote", "add", "origin", url)
    with_leak = commit("a.txt", "LEAK\n")
    main = commit("a.txt")
    git("update-ref", "refs/remotes/origin/main", main)
    clean = commit("clean.txt", "clean\n")
    git("checkout", "-q", "--detach", main)
    commit("x.txt", "LEAK\n")
    removed = commit("x.txt")
    git("checkout", "-q", "--detach", with_leak)
    on_leak = commit("y.txt", "clean\n")
    # A branch pushed before origin/main took the commit with the leak string, which then merges
    # origin/main: the commits of origin/main that its old tip lacks are on a remote branch, not sent.
    git("checkout", "-q", "--detach", base)
    old_tip = commit("old.txt", "old\n")
    git("update-ref", "refs/remotes/origin/topic", old_tip)
    git("merge", "-q", "--no-edit", main)
    merged = git("rev-parse", "HEAD")
    commit("z.txt", "LEAK\n")
    merged_removed = commit("z.txt")
    # The remote SHA of an existing branch holds a commit with the leak string that no branch of
    # origin holds. The merge `-s ours` keeps the tree of origin/main, and `git show` of a merge
    # lists no file that equals one parent, so only the remote SHA's own commit holds the string.
    git("checkout", "-q", "--detach", base)
    sent_leak = commit("k.txt", "LEAK\n")
    git("checkout", "-q", "--detach", main)
    git("merge", "-q", "-s", "ours", "--no-edit", sent_leak)
    ours = git("rev-parse", "HEAD")
    none = "0" * 40
    return [
        (
            "a clean new branch on origin/main passes, and the commits of origin/main are not sent",
            clean,
            none,
            0,
            "the leak check of the branches passed",
        ),
        (
            "a branch whose new commit adds the leak string, removed by the next commit, is refused",
            removed,
            none,
            1,
            "found a leak",
        ),
        (
            "a branch whose tree holds the leak string of an earlier commit is refused",
            on_leak,
            none,
            1,
            "found a leak",
        ),
        (
            "an existing branch that merges origin/main passes: the commits of a remote branch are not sent",
            merged,
            old_tip,
            0,
            "the leak check of the branches passed",
        ),
        (
            "an existing branch that merges origin/main, then adds and removes the leak string, is refused",
            merged_removed,
            old_tip,
            1,
            "found a leak",
        ),
        (
            "a branch whose remote SHA holds the leak string in a commit that no remote branch holds "
            "passes: the commits of the remote SHA are not sent",
            ours,
            sent_leak,
            0,
            "the leak check of the branches passed",
        ),
        (
            "the same branch with no remote SHA is refused: that commit is sent",
            ours,
            none,
            1,
            "found a leak",
        ),
    ]


def prepush_branch_cases() -> tuple[int, int]:
    """`.githooks/pre-push` for a push of a topic branch, on a fixture checkout whose
    `refs/remotes/origin/main` holds a commit that adds the private string and one that removes it.
    The stub of `bin/harness leaks` searches the tree at HEAD and each commit of `--commits` for
    the string. A clean branch passes, so the commits of origin/main are not sent; a branch whose
    new commit adds the string and whose next commit removes it is refused; a branch on the
    commit with the string is refused for its tree. An existing branch that merges origin/main
    passes, because a commit of a remote branch is not sent, and is refused when its own new
    commits add the string. A branch whose remote SHA holds the string in a commit that no remote
    branch holds passes, and is refused with no remote SHA. No case runs the suite. (number of
    cases, number wrong)"""
    search = os.pathsep.join(
        d for d in os.environ.get("PATH", "").split(os.pathsep) if pathlib.PurePath(d).name != "git-core"
    )
    env = _commit_env()
    url = "https://github.com/owner/fixture.git"
    with tempfile.TemporaryDirectory(prefix="harness-pre-push-") as tmp_name:
        tmp = pathlib.Path(tmp_name)
        tools, repo = tmp / "bin", tmp / "repo"
        tools.mkdir()
        missing = [tool for tool in PREPUSH_TOOLS if shutil.which(tool, path=search) is None]
        if missing:
            print(f"BAD  pre-push: the branch cases need {', '.join(missing)} on the PATH; they do not run")
            return 1, 1
        for tool in PREPUSH_TOOLS:
            # `missing` is empty, so each tool is found.
            (tools / tool).symlink_to(cast("str", shutil.which(tool, path=search)))
        (tools / "python3").symlink_to(sys.executable)
        (repo / "bin").mkdir(parents=True)
        # The stub holds the leak string split, so its own tree does not hit.
        (repo / "bin" / "harness").write_text(
            "import subprocess, sys\n"
            "if sys.argv[1] != 'leaks':\n"
            "    print('the suite ran'); sys.exit(1)\n"
            "word = 'LE' + 'AK'\n"
            "hit = subprocess.run(['git', 'grep', '-q', word, 'HEAD']).returncode == 0\n"
            "for sha in open(sys.argv[3]).read().split():\n"
            "    hit |= word in subprocess.run(['git', 'show', sha], capture_output=True, text=True).stdout\n"
            "print('1 hit' if hit else '0 hits')\n"
            "sys.exit(int(hit))\n"
        )
        cases = _branch_fixture_cases(repo, env, url)
        wrong = 0
        for label, sha, remote_sha, expected, marker in cases:
            try:
                p = subprocess.run(
                    [str(REPO / ".githooks" / "pre-push"), "origin", url],
                    input=f"refs/heads/topic {sha} refs/heads/topic {remote_sha}\n",
                    cwd=repo,
                    env={**env, "PATH": str(tools), "TMPDIR": str(tmp)},
                    capture_output=True,
                    text=True,
                    timeout=60,
                    check=False,
                )
                code, text = p.returncode, p.stdout + p.stderr
            except subprocess.TimeoutExpired:
                code, text = None, "TIMEOUT"
            last = (text.strip().splitlines() or ["no output"])[-1]
            ok = code == expected and marker in last and "the suite ran" not in text
            wrong += not ok
            print(f"{'ok ' if ok else 'BAD'}  pre-push: {label} -> exit {code}, {last!r}")
    return len(cases), wrong


def setup_text(**keys: str) -> str:
    """A `[setup]` table that chooses `claude` and no component, with `keys` over it, each a TOML
    value; a key given as "" is left out. It goes after every top-level key."""
    table = {"frontends": '["claude"]', "components": "[]"} | keys
    return "[setup]\n" + "".join(f"{k} = {v}\n" for k, v in table.items() if v)


def refused(got: object, name: str, key: str, kind: str | None) -> bool:
    """Whether `got`, a case's result, is the message of one refusal, "error: " and one line, that
    names the file `name`, the key `key` as a word, and the type word `kind` when given."""
    return (
        isinstance(got, str)
        and got.startswith("error: ")
        and "\n" not in got
        and name in got
        and re.search(rf"(?<![A-Za-z0-9_]){re.escape(key)}(?![A-Za-z0-9_])", got) is not None
        and (kind is None or kind in got)
    )


def _schema_refusals(example: str) -> list[tuple[str, str, str, str | None]]:
    """Return (label, profile text, key named, type word) refusal cases for `schema_cases`."""
    refusals: list[tuple[str, str, str, str | None]] = [
        ("an unknown key", 'nosuchkey = "x"\n' + example, "nosuchkey", None),
        ("a nested table of an unknown key", profile_text() + '[table]\nk = "~/t"\n', "table", None),
        ("a number as `harness`", profile_text(harness="1"), "harness", "str"),
        ("a list as `home`", profile_text(home='["/h"]'), "home", "str"),
        ("a number as `template_host`", profile_text(template_host="1"), "template_host", "str"),
        ("a string as `org`", profile_text(org='"example-org"'), "org", "list"),
        (
            "a number in `repository_roots`",
            profile_text(repository_roots='["/r", 1]'),
            "repository_roots",
            "list",
        ),
        (
            "a nested list as `protected_dir`",
            profile_text(protected_dir='[["~/n"]]'),
            "protected_dir",
            "list",
        ),
        ("an empty `leak`", profile_text(leak="[]"), "leak", "list"),
        ("an empty `org`", profile_text(org="[]"), "org", "list"),
        ("an empty `repository_roots`", profile_text(repository_roots="[]"), "repository_roots", "list"),
        ("a number as `setup`", profile_text(setup="1"), "setup", "a table"),
        ("an unknown key of [setup]", profile_text() + setup_text(nosuchkey='"x"'), "nosuchkey", None),
        ("[setup] without `frontends`", profile_text() + setup_text(frontends=""), "frontends", "list"),
        (
            "[setup] without `components`",
            profile_text() + setup_text(components=""),
            "components",
            "list",
        ),
        (
            "a string as `frontends` of [setup]",
            profile_text() + setup_text(frontends='"claude"'),
            "frontends",
            "list",
        ),
        (
            "a number in `components` of [setup]",
            profile_text() + setup_text(components='["julia", 1]'),
            "components",
            "list",
        ),
        (
            "an unknown frontend",
            profile_text() + setup_text(frontends='["claude", "nosuchfrontend"]'),
            "nosuchfrontend",
            "claude, opencode, omp, antigravity",
        ),
        (
            "an unknown component",
            profile_text() + setup_text(components='["julia", "nosuchcomponent"]'),
            "nosuchcomponent",
            "julia, lean, rtk, jq, jobs, dotfiles",
        ),
        (
            "a frontend named twice",
            profile_text() + setup_text(frontends='["omp", "claude", "omp"]'),
            "omp",
            "more than once",
        ),
        (
            "a component named twice",
            profile_text() + setup_text(components='["jq", "jq"]'),
            "jq",
            "more than once",
        ),
        (
            "a string as `develop` of [setup]",
            profile_text() + setup_text(develop='"yes"'),
            "develop",
            "true or false",
        ),
    ]
    refusals += [
        (f"no `{key}`", profile_text(**{key: ""}), key, "str" if kind.startswith('"') else "list")
        for key, kind in REQUIRED_TEXT.items()
    ]
    return refusals


def _schema_defaults_cases(
    check: Callable[[bool, str], None],
    loaded: Callable[[str], object],
    tmp: pathlib.Path,
    user: pathlib.Path,
    example: str,
) -> None:
    """Check `[setup]` loading, defaults, unset optional strings, and `harness get` refusal."""
    for table, want in (
        (
            setup_text(frontends='["omp", "claude"]', components='["jq", "julia"]', develop="true"),
            Setup(("omp", "claude"), ("jq", "julia"), develop=True),
        ),
        (setup_text(frontends="[]", components="[]"), Setup((), (), develop=False)),
        (
            setup_text(
                frontends='["claude", "opencode", "omp", "antigravity"]', components=f"{list(COMPONENTS)}"
            ),
            Setup(),
        ),
    ):
        got = loaded(profile_text() + table)
        check(
            isinstance(got, Profile) and got.setup == want,
            f"{' '.join(table.split())} loads -> {getattr(got, 'setup', got)}",
        )
    try:
        Setup.__setattr__(Setup(), "develop", True)
        frozen = False
    except dataclasses.FrozenInstanceError:
        frozen = True
    check(
        Setup() == Setup(frontends.FRONTENDS, COMPONENTS, develop=False)
        and frozen
        and not hasattr(Setup(), "__dict__"),
        f"Setup() chooses every frontend and every component, and is frozen ({frozen}) with slots",
    )
    # An absent optional value gives its default, and no field is None.
    got = loaded(profile_text())
    expected: dict[str, object] = {
        "home": str(user),
        "harness": str(REPO),
        "template_host": "",
        "autocommit_branch": "main",
        "launchd_prefix": "",
        "claude_remote": "",
        "lean_project": "",
        "cuda_memory_limit": "0",
        "setup": Setup(),
        "gitlab_org": (),
        "docs_exceptions": (),
        "docs_additions": (),
        "protected_dir": (),
        "dependents_bases": (),
    }
    actual = {k: getattr(got, k, "missing") for k in expected}
    check(
        isinstance(got, Profile)
        and actual == expected
        and all(getattr(got, f.name) is not None for f in dataclasses.fields(got)),
        f"the required keys alone: each optional value at its default, no field None -> {actual}",
    )
    # An optional string that the profile leaves unset is no value of a template or of `get`.
    unset: list[str] = []
    expected_unset = ("'template_host'", "'launchd_prefix'", "{launchd_prefix}")
    if isinstance(got, Profile):
        bare = got
        for call in (
            lambda: get(bare, "template_host"),
            lambda: get(bare, "launchd_prefix"),
            lambda: render_file(REPO / "launchagents" / "kaimon.plist", bare),
        ):
            try:
                unset.append(f"rendered {call()!r}")
            except HarnessError as e:
                unset.append(str(e))
    check(
        len(unset) == len(expected_unset)
        and all(part in msg for part, msg in zip(expected_unset, unset, strict=True)),
        f"an unset optional string: harness get and a template that names it exit 2 -> {unset}",
    )
    got = loaded(profile_text(lean_project='"~/Research/ExampleFormal"'))
    check(
        isinstance(got, Profile)
        and got.lean_project == f"{user}/Research/ExampleFormal"
        and get(got, "lean_project") == f"{user}/Research/ExampleFormal",
        f"lean_project expands ~ and is read by get -> {getattr(got, 'lean_project', got)}",
    )
    got = loaded(profile_text(docs_exceptions="[]"))
    check(
        isinstance(got, Profile) and got.docs_exceptions == (),
        f"an empty optional list loads -> {getattr(got, 'docs_exceptions', got)}",
    )
    got = loaded(example)
    check(
        isinstance(got, Profile)
        and got.org == ("example-org", "example-user")
        and got.setup == Setup()
        and "\n[setup]\n" in example,
        f"examples/profile.toml loads, with a [setup] table that chooses everything -> "
        f"{getattr(got, 'org', got)}, {getattr(got, 'setup', got)}",
    )
    # `harness get` with an unknown key: exit 2 and one line, under a scratch HOME in the child.
    (tmp / "unknown.toml").write_text('nosuchkey = "x"\n' + example)
    env = {**os.environ, "HOME": str(user)}
    env.pop("RESEARCH_HARNESS_PROFILE", None)
    p = subprocess.run(
        [
            sys.executable,
            str(REPO / "bin" / "harness"),
            "--profile",
            str(tmp / "unknown.toml"),
            "get",
            "org",
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    said = [line for line in p.stderr.splitlines() if line.startswith("harness get: ")]
    refused = 2
    check(
        p.returncode == refused
        and len(said) == 1
        and "unknown.toml" in said[0]
        and "nosuchkey" in said[0]
        and "Traceback" not in p.stderr,
        f"harness get with an unknown key exits 2 with one line -> exit {p.returncode}, {said}",
    )


def schema_cases() -> tuple[int, int]:
    """The cases of the profile's schema: an unknown key, a missing required key, a value of the
    wrong type, an empty required list, the refusals of a `[setup]` table and the retired keys each
    exit 2 naming the file, the key and, but for an unknown or a retired key, the expected type; a
    `[setup]` table loads into a Setup; an optional value that is absent gives its default and no
    None. Each loads a scratch profile under a `HOME`
    set inside this process, and one runs `harness get` in a child whose environment sets `HOME`:
    (number of cases, number wrong)."""
    wrong, n = 0, 0

    def check(ok: bool, label: str) -> None:  # noqa: FBT001 -- the form of every selftest's check
        nonlocal wrong, n
        n += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  profile: schema: {label}")

    with tempfile.TemporaryDirectory(prefix="harness-schema-") as tmp_name:
        tmp = pathlib.Path(tmp_name).resolve()
        user = tmp / "user"
        user.mkdir()

        def loaded(text: str) -> object:
            """`load` of the profile `text`, under `HOME` = `user`; a HarnessError's message, or
            any other exception's type and message, in place of the profile."""
            path = tmp / "profile.toml"
            path.write_text(text)
            with mock.patch.dict(os.environ, HOME=str(user)):
                try:
                    return load(path)
                except HarnessError as e:
                    return f"error: {e}"
                except Exception as e:  # noqa: BLE001 -- the case reports what broke, and the next case runs
                    return f"raised {type(e).__name__}: {e}"

        example = DUMMY.read_text()
        refusals = _schema_refusals(example)
        # An `org` entry that is no GitHub account name is refused, naming the entry.
        # The entries are ASCII, so a JSON list is their TOML list.
        for entry in ('["ExampleOrg"', "-a", "a-", "a--b", "a_b", "a.b", "", "a" * 40, "~/a"):
            got = loaded(profile_text(org=json.dumps(["example-org", entry])))
            check(
                refused(got, "profile.toml", "org", "GitHub account name") and repr(entry) in str(got),
                f"the `org` entry {entry!r} is refused, naming it -> {got}",
            )
        for entry in ("ExampleOrg", "a", "a-b-c", "A1", "a" * 39):
            got = loaded(profile_text(org=json.dumps([entry])))
            check(
                isinstance(got, Profile) and got.org == (entry,),
                f"the `org` entry {entry!r} loads -> {getattr(got, 'org', got)}",
            )
        # A `gitlab_org` entry that is no `<host>/<group>` is refused, naming the entry.
        for entry in (
            "group",
            "https://git.example.org/a",
            "git.example.org/",
            "git.example.org/a/",
            "g.e/../a",
            "",
        ):
            got = loaded(profile_text(gitlab_org=json.dumps([entry])))
            check(
                refused(got, "profile.toml", "gitlab_org", "<host>/<group>") and repr(entry) in str(got),
                f"the `gitlab_org` entry {entry!r} is refused, naming it -> {got}",
            )
        for entry in ("git.example.org/a", "Git.example.org/a_b/c.d"):
            got = loaded(profile_text(gitlab_org=json.dumps([entry])))
            check(
                isinstance(got, Profile) and got.gitlab_org == (entry,) and get(got, "gitlab_org") == [entry],
                f"the `gitlab_org` entry {entry!r} loads -> {getattr(got, 'gitlab_org', got)}",
            )
        # A `claude_remote` that is no https:// or git@ URL is refused, naming it.
        for url in ("http://example.invalid/c.git", "/srv/claude.git", "file:///srv/c.git", "", "https:/x"):
            got = loaded(
                profile_text(claude_remote=json.dumps(url))
                if url
                else profile_text() + 'claude_remote = ""\n'
            )
            check(
                refused(got, "profile.toml", "claude_remote", "https://") and repr(url) in str(got),
                f"the `claude_remote` {url!r} is refused, naming it -> {got}",
            )
        for url in ("https://example.invalid/claude.git", "git@example.invalid:me/claude.git"):
            got = loaded(profile_text(claude_remote=json.dumps(url)))
            check(
                isinstance(got, Profile) and got.claude_remote == url and get(got, "claude_remote") == url,
                f"the `claude_remote` {url!r} loads, and `get` prints it -> "
                f"{getattr(got, 'claude_remote', got)}",
            )
        # A key with no type word is refused as a key that the profile does not have, whatever its
        # value.
        for label, text, key, kind in refusals:
            got = loaded(text)
            check(
                refused(got, "profile.toml", key, kind) and (kind is not None or "no key of" in str(got)),
                f"{label} is refused, naming the file and {key} -> {got}",
            )
        # The retired keys exit 2 with the message of the file that replaces each.
        for key, value, replacement in (
            ("extra_domain", '["x.org"]', "network.toml"),
            ("opencode_providers", "{}", "providers.toml"),
            ("omp_providers", "{}", "providers.toml"),
        ):
            got = loaded(f"{profile_text()}{key} = {value}\n")
            check(
                refused(got, "profile.toml", key, None)
                and str(tmp / replacement) in str(got)
                and (replacement == "network.toml" or "examples/providers.toml" in str(got)),
                f"the retired key {key} is refused, naming {replacement} beside the profile -> {got}",
            )
        # A top-level `develop` is retired too, with or without a [setup] table: the refusal names
        # the key and the table it moves into.
        for text in (
            profile_text() + "develop = true\n",
            profile_text() + "develop = false\n" + setup_text(),
        ):
            got = loaded(text)
            check(
                refused(got, "profile.toml", "develop", "[setup]") and "retired" in str(got),
                f"a top-level `develop` is refused, naming [setup] -> {got}",
            )
        _schema_defaults_cases(check, loaded, tmp, user, example)
    return n, wrong


def models_schema_cases() -> tuple[int, int]:
    """The cases of the model tables' schema: a table that no frontend reads, an unknown key, a
    missing tier and a value of the wrong type each exit 2 naming the file, the key and, but for an
    unknown key, the expected type; an old tier name is named ahead of an unknown key; an absent
    table gives its default and no None. Each loads a scratch models.toml: (number of cases, number
    wrong)."""
    wrong, n = 0, 0

    def check(ok: bool, label: str) -> None:  # noqa: FBT001 -- the form of every selftest's check
        nonlocal wrong, n
        n += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  profile: models schema: {label}")

    with tempfile.TemporaryDirectory(prefix="harness-models-schema-") as tmp_name:
        tmp = pathlib.Path(tmp_name).resolve()
        models_example = (REPO / "examples" / "models.toml").read_text()

        def models_loaded(text: str) -> object:
            path = tmp / "models.toml"
            path.write_text(text)
            try:
                return read_models(path)
            except HarnessError as e:
                return f"error: {e}"
            except Exception as e:  # noqa: BLE001 -- the case reports what broke, and the next case runs
                return f"raised {type(e).__name__}: {e}"

        claude = '[claude]\nlarge = "opus"\nmedium = "sonnet"\nsmall = "haiku"\n'
        # (label, text, the key the refusal names, the type word it names)
        model_refusals: list[tuple[str, str, str, str | None]] = [
            (
                "a top-level table that no frontend reads",
                models_example + '\n[nosuchtable]\nx = "y"\n',
                "nosuchtable",
                None,
            ),
            ("a key of [claude] that is no tier", claude + 'huge = "opus"\n', "huge", None),
            ("[claude] without a tier", claude.replace('small = "haiku"\n', ""), "small", "str"),
            ("a number as a tier of [claude]", claude.replace('large = "opus"', "large = 1"), "large", "str"),
            (
                "a key of [antigravity] that is no tier",
                '[antigravity]\nlarge = "flash"\neffort = "x"\n',
                "effort",
                None,
            ),
            ("a number as a tier of [antigravity]", "[antigravity]\nlarge = 1\n", "large", "str"),
            ("a number in [model_overrides]", claude + "[model_overrides]\nbuilder = 1\n", "builder", "str"),
            ("a string as a context limit", claude + '[context_limits]\n"a/b" = "x"\n', "a/b", "integer"),
            ("a [councils] entry that is no list", claude + '[councils]\njudge = "x"\n', "judge", "list"),
            ("a sub-table of [omp] that no frontend reads", claude + "[omp.nosuch]\nx = 1\n", "nosuch", None),
            ("a number in [omp.models]", claude + "[omp.models]\nsmall = 1\n", "small", "str"),
            ("a top-level value that is no table", 'claude = "opus"\n', "claude", "table"),
            (
                "[antigravity.model_overrides] that is no table",
                '[antigravity]\nmodel_overrides = "flash"\n',
                "model_overrides",
                "table",
            ),
            (
                "a number in [antigravity.model_overrides]",
                "[antigravity.model_overrides]\nbuilder = 1\n",
                "builder",
                "str",
            ),
            ("a blank tier of [claude]", claude.replace('large = "opus"', 'large = " "'), "large", "str"),
            ("a [councils] entry that is a number", claude + "[councils]\njudge = 1\n", "judge", "list"),
            (
                "a blank seat model",
                claude + '[councils]\njudge = [{ name = "s", model = " " }]\n',
                "judge",
                "str",
            ),
        ]
        # A key with no type word is refused as a table, a sub-table or a tier that the file may not
        # hold, whatever its value.
        for label, text, key, kind in model_refusals:
            got = models_loaded(text)
            check(
                refused(got, "models.toml", key, kind)
                and (kind is not None or re.search(r"\bno (table|sub-table|tier)\b", str(got)) is not None),
                f"{label} is refused, naming the file and {key} -> {got}",
            )
        for table, name in (
            ("councils", "../seat"),
            ("opencode.councils", "/seat"),
            ("omp.councils", "nested/seat"),
            ("councils", r"nested\seat"),
            ("councils", "."),
            ("councils", ".."),
            ("councils", "seat\0"),
        ):
            key = f"{table}.judge"
            got = models_loaded(
                claude + f'[{table}]\njudge = [{{ name = {json.dumps(name)}, model = "m" }}]\n'
            )
            check(
                refused(got, "models.toml", key, "single filename component") and repr(name) in str(got),
                f"{key} rejects seat name {name!r}, naming the file, council and invalid name -> {got}",
            )
        got = models_loaded(claude.replace("small", "haiku") + 'huge = "x"\n')
        check(
            isinstance(got, str) and "rename haiku to small" in got and "huge" not in got,
            f"an old tier name is named ahead of an unknown key -> {got}",
        )
        # An absent optional table gives its default, and no field is None.
        got = models_loaded(claude + '[models]\nlarge = "a/l"\n')
        shared = getattr(got, "shared", None)
        tables = [getattr(got, name, None) for name in ("shared", "opencode", "omp")]
        check(
            isinstance(got, Models)
            and got.antigravity == {}
            and got.antigravity_overrides == {}
            and isinstance(shared, ModelTables)
            and shared.tiers == {"large": "a/l"}
            and all(
                isinstance(t, ModelTables)
                and t.model_overrides == {}
                and t.councils == {}
                and t.context_limits == {}
                and all(getattr(t, f.name) is not None for f in dataclasses.fields(t))
                for t in tables
            )
            and all(getattr(got, f.name) is not None for f in dataclasses.fields(got)),
            f"a models.toml without [antigravity], [model_overrides], [councils] and [opencode]: each "
            f"table at its default, none None -> {got}",
        )
        (tmp / "no-claude.toml").write_text('[models]\nlarge = "a/l"\n')
        try:
            missing = f"loaded {tier_table(tmp / 'no-claude.toml', 'Claude Code')}"
        except HarnessError as e:
            missing = str(e)
        check(
            "has no [claude] table" in missing and str(tmp / "no-claude.toml") in missing,
            f"tier_table of a models.toml without [claude] exits 2 -> {missing}",
        )
        tables = model_tables(tmp / "models.toml", "opencode") if isinstance(got, Models) else None
        check(
            isinstance(tables, ModelTables)
            and tables.tiers == {"large": "a/l"}
            and tables.councils == {}
            and tables.path == tmp / "models.toml",
            f"model_tables of a models.toml without [opencode]: the shared tables alone -> {tables}",
        )
        # The effort of an agent: its `variants` entry, else its `reasoning_effort` entry, else the
        # `model_variants` entry of its model; none for an agent with no model.
        efforts = ModelTables(
            path=tmp / "models.toml",
            model_variants={"a/l": "medium"},
            variants={"judge": "high"},
            reasoning_effort={"judge": "low", "seat": "low"},
        )
        got_efforts = [
            agent_effort("judge", "a/l", efforts),
            agent_effort("seat", "a/l", efforts),
            agent_effort("builder", "a/l", efforts),
            agent_effort("builder", None, efforts),
        ]
        check(
            got_efforts == ["high", "low", "medium", None],
            f"agent_effort: variants, then reasoning_effort, then model_variants -> {got_efforts}",
        )
        # A key of model_overrides, variants or reasoning_effort that names neither an agent nor a
        # council seat is one warning each; an agent's key and a seat's key are none.
        (tmp / "agents").mkdir()
        (tmp / "agents" / "judge.md").write_text("---\nname: judge\n---\n")
        unused = ModelTables(
            path=tmp / "models.toml",
            model_overrides={"judge": "a/m", "gone": "a/m"},
            variants={"judge": "high", "stale": "high"},
            reasoning_effort={"seat": "max", "old-seat": "max"},
            councils={"judge": (Seat("seat", "b/m"),)},
        )
        lines = [w[0] for w in unused_agent_keys(unused, tmp / "agents", "OpenCode")]
        expected_warnings = (
            "[model_overrides] 'gone' names no agent and no council seat",
            "[variants] 'stale'",
            "[reasoning_effort] 'old-seat'",
        )
        check(
            len(lines) == len(expected_warnings)
            and all(part in line for part, line in zip(expected_warnings, lines, strict=True))
            and "OpenCode's install ignores it" in lines[2],
            f"unused_agent_keys warns once for each key that names no agent and no seat -> {lines}",
        )
        got = models_loaded(models_example)
        check(
            isinstance(got, Models)
            and got.claude == {"large": "opus", "medium": "sonnet", "small": "haiku"}
            and got.omp.tiers == {"small": "provider-d/small-model"}
            and got.shared.councils["julia-critic"][0]
            == Seat("critic-b", "provider-c/other-model", verify=True),
            f"examples/models.toml loads -> {getattr(got, 'claude', got)}",
        )
    return n, wrong


def _home_develop_and_dummy_cases(
    check: Callable[[bool, str], None],
    loaded: Callable[..., Profile | str],
    tmp: pathlib.Path,
    user: pathlib.Path,
) -> None:
    """Check tilde expansion, `harness get develop`, non-string refusals, and `examples/profile.toml`."""
    # `~` in each form, in a string and in a list item, on keys that the schema knows.
    (tmp / "profile.toml").write_text(
        'home = "/h"\nharness = "~"\ntree_agents = "~/x/y"\nrepository_roots = ["~/a", "b", "~", "a~b"]\n'
        'memory_project = "a~b"\nlaunchd_prefix = "a/~"\nautocommit_branch = "~x"\n'
        'template_host = "~name/x"\norg = ["o"]\nleak = ["l"]\n' + setup_text(develop="true")
    )
    got: Profile | str
    try:
        got = load(tmp / "profile.toml")
    except HarnessError as e:
        got = f"error: {e}"
    except Exception as e:  # noqa: BLE001 -- the case reports what broke, and the next case runs
        got = f"raised {type(e).__name__}: {e}"
    wanted: dict[str, object] = {
        "home": "/h",
        "harness": "/h",
        "tree_agents": "/h/x/y",
        "repository_roots": ("/h/a", "b", "/h", "a~b"),
        "memory_project": "a~b",
        "launchd_prefix": "a/~",
        "autocommit_branch": "~x",
        "template_host": "~name/x",
    }
    for key, value in wanted.items():
        check(
            isinstance(got, Profile) and getattr(got, key) == value,
            f"{key} -> {getattr(got, key, got)!r}, expected {value!r}",
        )
    # `harness get develop` prints `develop` of [setup], `true` or `false`, and `false` without
    # the key or the table; the render's values hold no `develop`.
    (tmp / "default.toml").write_text(profile_text(home='"/h"'))
    (tmp / "unset.toml").write_text(profile_text(home='"/h"') + setup_text())
    for name, expected in (
        ("profile.toml", "true\n"),
        ("default.toml", "false\n"),
        ("unset.toml", "false\n"),
    ):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                status: int | str = cmd_get(argparse.Namespace(profile=tmp / name, key="develop"))
            except HarnessError as e:
                status = f"error: {e}"
        check(
            status == 0 and out.getvalue() == expected,
            f"{name}: harness get develop -> {status}, {out.getvalue()!r}, expected {expected!r}",
        )
    names = sorted(values(got)) if isinstance(got, Profile) else got
    check(
        isinstance(got, Profile) and "develop" not in values(got) and "setup" not in values(got),
        f"the render's values hold no `develop` and no `setup` -> {names}",
    )
    # `harness get develop` of a profile with a top-level `develop`: exit 2 and one line that
    # names the key and [setup], in a child under the scratch HOME.
    (tmp / "top.toml").write_text(profile_text(home='"/h"') + "develop = true\n")
    p = subprocess.run(
        [
            sys.executable,
            str(REPO / "bin" / "harness"),
            "--profile",
            str(tmp / "top.toml"),
            "get",
            "develop",
        ],
        env={**os.environ, "HOME": str(user)},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    said = p.stderr.strip().splitlines()
    refused = 2
    check(
        p.returncode == refused
        and len(said) == 1
        and "`develop`" in said[0]
        and "[setup]" in said[0]
        and not p.stdout,
        f"harness get develop with a top-level `develop` exits 2 with one line -> exit {p.returncode}, "
        f"{said}",
    )
    # The values of no string or list: each a refusal that names the file and the key.
    for text, key in (
        ("harness = 3\n", "harness"),
        ('protected_dir = [["~/n"]]\n', "protected_dir"),
        ('[table]\nk = "~/t"\n', "table"),
    ):
        got = loaded(text)
        check(
            isinstance(got, str)
            and got.startswith("error: ")
            and f"`{key}`" in got
            and "profile.toml" in got,
            f"{text.strip()!r} is refused, naming the file and the key -> {got}",
        )
    # examples/profile.toml as copied: `harness get` under the scratch HOME.
    copy = tmp / "copy.toml"
    copy.write_bytes(DUMMY.read_bytes())
    env = {**os.environ, "HOME": str(user)}
    env.pop("RESEARCH_HARNESS_PROFILE", None)
    for key, expected in (
        ("home", str(user)),
        ("harness", f"{user}/Research/Harness"),
        ("tree_agents", f"{user}/Research/Environment/Agents"),
        ("repository_roots", f"{user}/Research/Packages\n{user}/Research/Experiments"),
    ):
        p = subprocess.run(
            [sys.executable, str(REPO / "bin" / "harness"), "--profile", str(copy), "get", key],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        check(
            p.returncode == 0 and p.stdout.strip() == expected,
            f"examples/profile.toml as copied: harness get {key} -> exit {p.returncode}, "
            f"{p.stdout.strip()!r}",
        )
    dummy = tomllib.loads(DUMMY.read_text())
    check(
        "home" not in dummy and dummy["leak"][0] == "~",
        f"examples/profile.toml: no `home` key, and `~` as the home entry of `leak` -> "
        f"{'home' in dummy}, {dummy['leak']}",
    )


def home_cases() -> tuple[int, int]:
    """The cases of `home` and of `~` in a value, each through `load` of a profile in a scratch
    directory whose `HOME` is set inside this process, and `harness get` on an unedited copy of
    examples/profile.toml: (number of cases, number wrong)."""
    wrong, n = 0, 0

    def check(ok: bool, label: str) -> None:  # noqa: FBT001 -- the form of every selftest's check
        nonlocal wrong, n
        n += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  profile: {label}")

    with tempfile.TemporaryDirectory(prefix="harness-home-") as tmp_name:
        tmp = pathlib.Path(tmp_name).resolve()
        user = tmp / "user"
        user.mkdir()

        def loaded(text: str, home_env: str = str(user), home: str | None = None) -> Profile | str:
            """`load` of the profile of REQUIRED_TEXT with `text` after it, under `HOME` =
            `home_env`; a HarnessError's message, or any other exception's type and message, in
            place of the profile."""
            (tmp / "profile.toml").write_text(profile_text() + text)
            with mock.patch.dict(os.environ, HOME=home_env):
                try:
                    return load(tmp / "profile.toml", home=home)
                except HarnessError as e:
                    return f"error: {e}"
                except Exception as e:  # noqa: BLE001 -- the case reports what broke, and the next case runs
                    return f"raised {type(e).__name__}: {e}"

        def home_refused(got: object, key: str = "home") -> bool:
            return isinstance(got, str) and got.startswith("error: ") and f"`{key}`" in got

        got = loaded('harness = "~/a"\n')
        check(
            isinstance(got, Profile) and got.home == str(user) and got.harness == f"{user}/a",
            f"no `home`: the running user's home, and `~/a` below it -> {got}",
        )
        got = loaded('harness = "~/a"\n', home_env=str(user) + "/")
        check(
            isinstance(got, Profile) and got.home == str(user),
            f"no `home`, $HOME with a trailing slash: none in `home` -> {got}",
        )
        got = loaded('home = "/h"\nharness = "~/a"\n')
        check(
            isinstance(got, Profile) and got.home == "/h" and got.harness == "/h/a",
            f"a given `home` -> {got}",
        )
        got = loaded('home = "/h/"\nharness = "~/a"\nlaunchd_prefix = "~"\n')
        check(
            isinstance(got, Profile)
            and got.home == "/h"
            and got.harness == "/h/a"
            and got.launchd_prefix == "/h",
            f"a given `home` with a trailing slash: removed, so no `//` -> {got}",
        )
        got = loaded('home = "/"\nharness = "~/a"\nlaunchd_prefix = "~"\n')
        check(
            isinstance(got, Profile)
            and got.home == "/"
            and got.harness == "/a"
            and got.launchd_prefix == "/",
            f"`home` the root directory -> {got}",
        )
        for text, label in (
            ('home = "h"\n', "a relative `home`"),
            ('home = ""\n', "an empty `home`"),
            ('home = "~"\n', "`home` = `~`"),
            ('home = "~/h"\n', "`home` below `~`"),
            ('home = "/h/~x"\n', "`home` with a `~` inside"),
            ("home = 1\n", "a number as `home`"),
            ('home = ["/h"]\n', "a list as `home`"),
        ):
            got = loaded(text)
            check(home_refused(got), f"{label} is refused, naming the key -> {got}")
        got = loaded('harness = "~"\n', home_env="relative")
        check(home_refused(got), f"no `home` and a relative $HOME: refused, naming the key -> {got}")
        got = loaded('harness = "~"\n', home_env="")
        check(home_refused(got), f"no `home` and an empty $HOME: refused, naming the key -> {got}")
        with mock.patch.object(pathlib.Path, "home", mock.Mock(side_effect=RuntimeError("no home"))):
            got = loaded('harness = "~"\n')
        check(home_refused(got), f"no `home` and no home directory: refused, naming the key -> {got}")
        got = loaded('harness = "~"\n', home="/fallback")
        check(
            isinstance(got, Profile) and got.home == "/fallback" and got.harness == "/fallback",
            f"no `home`, and the caller's home -> {got}",
        )
        got = loaded('home = "/h"\nharness = "~"\n', home="/fallback")
        check(
            isinstance(got, Profile) and got.home == "/h",
            f"a given `home` over the caller's home -> {got}",
        )
        _home_develop_and_dummy_cases(check, loaded, tmp, user)
    return n, wrong


def limit_cases() -> tuple[int, int]:
    """The cases of `cuda_memory_limit`, each through `load` of a profile in a scratch directory: a
    size with a unit or `0` loads and `get` gives it, and any other string is refused, naming it:
    (number of cases, number wrong)."""
    wrong, n = 0, 0

    def check(ok: bool, label: str) -> None:  # noqa: FBT001 -- the form of every selftest's check
        nonlocal wrong, n
        n += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  profile: cuda_memory_limit: {label}")

    with tempfile.TemporaryDirectory(prefix="harness-limit-") as tmp:
        path = pathlib.Path(tmp) / "profile.toml"

        def limit(value: str) -> str:
            """`harness get cuda_memory_limit` of a profile with the value; a refusal's message in
            its place."""
            path.write_text(profile_text(home='"/h"', cuda_memory_limit=json.dumps(value)))
            try:
                return str(get(load(path), "cuda_memory_limit"))
            except HarnessError as e:
                return f"error: {e}"

        for value in ("0", "80GiB", "1.5GiB", "512MiB", "64KiB", "80GB", "512MB", "64kB"):
            got = limit(value)
            check(got == value, f"{value!r} loads, and `get` prints it -> {got!r}")
        for value in ("", "80", "80 GiB", "80GiB\n", "80gib", "80TiB", "50%", "-1GiB", ".5GiB", "none"):
            got = limit(value)
            check(
                refused(got, "profile.toml", "cuda_memory_limit", "80GiB") and repr(value) in got,
                f"{value!r} is refused, naming it -> {got}",
            )
    return n, wrong


def branch_cases() -> tuple[int, int]:
    """The cases of the default of `autocommit_branch`, each through `load` of a profile in a
    scratch directory under a host name that `socket.gethostname` gives inside this process, and
    `harness get autocommit_branch`: (number of cases, number wrong)."""
    wrong, n = 0, 0

    def check(ok: bool, label: str) -> None:  # noqa: FBT001 -- the form of every selftest's check
        nonlocal wrong, n
        n += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  profile: autocommit_branch: {label}")

    with tempfile.TemporaryDirectory(prefix="harness-branch-") as tmp_name:
        tmp = pathlib.Path(tmp_name)

        def branch(text: str, host: str) -> str:
            """`autocommit_branch` of the profile of REQUIRED_TEXT and `text` loaded on the host
            `host`; a HarnessError's message in its place."""
            (tmp / "profile.toml").write_text(profile_text(home='"/h"') + text)
            with mock.patch("socket.gethostname", return_value=host):
                try:
                    return load(tmp / "profile.toml").autocommit_branch
                except HarnessError as e:
                    return f"error: {e}"

        # (label, profile text, host name, expected branch)
        for label, text, host, expected in [
            ("no `template_host` -> main", "", "beta", "main"),
            ("`template_host` is this host -> main", 'template_host = "alpha"\n', "alpha", "main"),
            ("another host -> memory/<host>", 'template_host = "alpha"\n', "beta", "memory/beta"),
            (
                "a given branch with `template_host`, on another host",
                'template_host = "alpha"\nautocommit_branch = "own"\n',
                "beta",
                "own",
            ),
            (
                "a given branch with `template_host`, on the template host",
                'template_host = "alpha"\nautocommit_branch = "own"\n',
                "alpha",
                "own",
            ),
            ("a given branch without `template_host`", 'autocommit_branch = "own"\n', "beta", "own"),
            (
                "a host name with a domain part, another host",
                'template_host = "alpha"\n',
                "beta.example.org",
                "memory/beta",
            ),
            (
                "a host name with a domain part, the template host",
                'template_host = "alpha"\n',
                "alpha.example.org",
                "main",
            ),
            ("an empty host name -> main", 'template_host = "alpha"\n', "", "main"),
            (
                "a host name that differs in case only is another host",
                'template_host = "alpha"\n',
                "Alpha",
                "memory/Alpha",
            ),
        ]:
            got = branch(text, host)
            check(got == expected, f"{label} -> {got!r}")
        for text, label in (
            ('template_host = ""\n', "an empty `template_host`"),
            ('template_host = "alpha.example.org"\n', "a `template_host` with a domain part"),
            ("template_host = 1\n", "a number as `template_host`"),
        ):
            got = branch(text, "beta")
            check(
                got.startswith("error: ") and "`template_host`" in got,
                f"{label} is refused, naming the key -> {got!r}",
            )
        # `harness get autocommit_branch` prints the default.
        (tmp / "profile.toml").write_text(profile_text(home='"/h"', template_host='"alpha"'))
        out = io.StringIO()
        with (
            contextlib.redirect_stdout(out),
            mock.patch("socket.gethostname", return_value="beta.example.org"),
        ):
            try:
                status: int | str = cmd_get(
                    argparse.Namespace(profile=tmp / "profile.toml", key="autocommit_branch")
                )
            except HarnessError as e:
                status = f"error: {e}"
        check(
            status == 0 and out.getvalue() == "memory/beta\n",
            f"harness get prints the default -> {status}, {out.getvalue()!r}",
        )
        dummy = tomllib.loads(DUMMY.read_text())
        check(
            isinstance(dummy.get("template_host"), str) and "autocommit_branch" not in dummy,
            f"examples/profile.toml sets `template_host` and no `autocommit_branch` -> "
            f"{dummy.get('template_host')!r}, {dummy.get('autocommit_branch')!r}",
        )
    return n, wrong


def selftest() -> tuple[int, int]:
    """The render's cases, the tree-name cases, the cases of `home` and `~`, of `autocommit_branch`,
    of `cuda_memory_limit`, of the schema of the profile and of the model tables, the cases of
    `--commits`, and the `origin` case, the kit case, the case with no environment, the cases of an
    environment without the tools of the strict profile, the cases of a check of the strict profile
    that fails, the branch cases and the cases of a push to main of the pre-push hook:
    (number of cases, number wrong)."""
    wrong = 0
    for template, profile, expected in CASES:
        try:
            got = (
                render_text(template, profile)
                if isinstance(template, str)
                else render_data(template, profile)
            )
        except KeyError, TypeError, ValueError:
            got = None
        wrong += got != expected
        print(f"{'ok ' if got == expected else 'BAD'}  {template!r} -> {got!r}")
    pattern = name_pattern(["Pkg", "my-paper", "org"])
    for line, expected in NAME_CASES:
        got = name_hits(line, pattern, "org/Repo")
        wrong += got != expected
        print(f"{'ok ' if got == expected else 'BAD'}  {line!r} -> {got!r}")
    n0, w0 = home_cases()
    n1, w1 = branch_cases()
    n, w = commit_cases()
    ns, ws = schema_cases()
    nm, wm = models_schema_cases()
    nl, wl = limit_cases()
    n, w = n + n0 + n1 + ns + nm + nl, w + w0 + w1 + ws + wm + wl
    n2, w2 = prepush_case()
    # As inside a git hook: git's exec path first on the PATH.
    exec_path = subprocess.run(
        ["git", "--exec-path"],  # noqa: S607 -- git runs from PATH
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    ).stdout.strip()
    n3, w3 = prepush_case(exec_path + os.pathsep + os.environ.get("PATH", ""))
    n4, w4 = prepush_branch_cases()
    n5, w5 = prepush_case(kit_fails="update-check")
    n8, w8 = prepush_main_cases()
    n5, w5 = n5 + n8, w5 + w8
    n6, w6 = prepush_case(no_environment=True)
    for lacks in (("ruff",), ("basedpyright",), ("ruff", "basedpyright"), ("python", "ruff", "basedpyright")):
        n7, w7 = prepush_case(lacks=lacks)
        n6, w6 = n6 + n7, w6 + w7
    for fails in [*STRICT, "shellcheck", "julia", "python"]:
        n7, w7 = prepush_case(fails=fails)
        n6, w6 = n6 + n7, w6 + w7
    return len(CASES) + len(NAME_CASES) + n + n2 + n3 + n4 + n5 + n6, wrong + w + w2 + w3 + w4 + w5 + w6
