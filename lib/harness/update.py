"""Bring the harness checkout up to origin/main, and install it.

    harness update [--apply]

It works on the checkout that runs it, and only when its branch is `main` with the upstream
`origin/main`: a development checkout. A checkout at a detached HEAD is pinned to a commit, as on
a machine whose dotfiles name the commit to install; only a reviewed change of the pin moves it,
so the subcommand stops there and moves nothing.

The dry run fetches, prints the new commits and the files they change, and exits 1 when there is
a new commit. `--apply` also shows the whole diff, through git's pager in a terminal, and asks
y/N; on `y` it merges `--ff-only` and runs `harness install --apply`. It needs a terminal for the
question, and it stops when a tracked file has changes or the branch has commits that
`origin/main` lacks.
"""

import argparse
import os
import pathlib
import shutil
import subprocess
import sys
from typing import Protocol

from . import REPO, HarnessError, changing
from .githooks import git


UPDATE_REF = "refs/remotes/origin/main"


class Subcommands(Protocol):
    """The `sub` that `register` receives: what `add_subparsers` returns."""

    def add_parser(self, name: str, *, help: str, description: str) -> argparse.ArgumentParser: ...


def plan(repo: pathlib.Path) -> tuple[str, int]:
    """Fetch, then return the target commit ID and the number of commits `HEAD` lacks. A checkout that
    cannot be fast-forwarded is a `HarnessError`."""
    branch = git(repo, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()
    if not branch:
        head = git(repo, "rev-parse", "--short", "HEAD").stdout.strip()
        raise HarnessError(
            f"{repo} is pinned at {head} (detached HEAD); move the pin where it is set, "
            "such as in your dotfiles, not here"
        )
    if branch != "main":
        raise HarnessError(f"{repo} is on {branch}, not main; switch to main first")
    upstream = git(repo, "rev-parse", "--symbolic-full-name", "@{u}").stdout.strip()
    if upstream != UPDATE_REF:
        raise HarnessError(f"main of {repo} tracks {upstream or 'nothing'}, not origin/main")
    p = git(repo, "fetch", "--quiet", "origin", timeout=300)
    if p.returncode:
        raise HarnessError(f"git fetch failed: {(p.stderr.strip().splitlines() or [''])[-1]}")
    # Look up the exact ref, then keep its commit ID through review and merge.
    ref = git(repo, "show-ref", "--verify", "--hash", UPDATE_REF)
    if ref.returncode:
        raise HarnessError(f"git fetch did not leave a {UPDATE_REF} ref")
    commit = git(repo, "rev-parse", "--verify", f"{ref.stdout.strip()}^{{commit}}")
    if commit.returncode:
        raise HarnessError(f"{UPDATE_REF} does not point to a commit")
    target = commit.stdout.strip()
    counts = git(repo, "rev-list", "--left-right", "--count", f"HEAD...{target}", "--")
    if counts.returncode:
        raise HarnessError(f"git rev-list failed: {(counts.stderr.strip().splitlines() or [''])[-1]}")
    ahead, behind = map(int, counts.stdout.split())
    if ahead:
        raise HarnessError(f"main has {ahead} commit(s) that origin/main lacks; push or rebase them first")
    return target, behind


def confirm(question: str) -> bool:
    """True only for the answer y or Y; an empty line and the end of input mean no."""
    try:
        return input(f"{question} [y/N] ").strip() in ("y", "Y")
    except EOFError:
        return False


def show_diff(repo: pathlib.Path, target: str) -> None:
    """The whole diff, through git's pager when the output is a terminal. Its exit status is not
    read: the diff only informs the question that follows, which still decides."""
    git_program = shutil.which("git") or "git"
    subprocess.run(  # no timeout: git's pager waits for the user to read the diff
        [git_program, "-C", str(repo), "diff", "HEAD", target, "--"], check=False
    )


def install(args: argparse.Namespace, repo: pathlib.Path = REPO) -> int:
    """`harness install --apply` from the merged checkout `repo`, in a process of its own, with
    `RESEARCH_HARNESS_INTERPRETER` cleared so `bin/harness` re-checks `uv.lock`."""
    options = [
        o
        for flag, value in (("--profile", args.profile), ("--models", args.models))
        if value
        for o in (flag, value)
    ]
    env = {k: v for k, v in os.environ.items() if k != "RESEARCH_HARNESS_INTERPRETER"}
    return subprocess.run(  # no timeout: the install instantiates the Julia environment, a long run
        [sys.executable, str(repo / "bin" / "harness"), *options, "install", "--apply"],
        env=env,
        check=False,
    ).returncode


def update(args: argparse.Namespace, repo: pathlib.Path) -> int:
    if args.apply and not sys.stdin.isatty():
        raise HarnessError("--apply asks on the terminal; run it yourself, in a terminal")
    target, behind = plan(repo)
    if behind == 0:
        print(
            f"up to date: main is origin/main at {git(repo, 'rev-parse', '--short', 'HEAD').stdout.strip()}"
        )
        return 0
    print(git(repo, "log", "--oneline", f"HEAD..{target}", "--").stdout.rstrip())
    print(git(repo, "diff", "--stat", "HEAD", target, "--").stdout.rstrip())
    if not args.apply:
        print(f"\n{behind} new commit(s). harness update --apply shows the diff and asks before the merge.")
        return 1
    if git(repo, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        raise HarnessError(f"{repo} has changes to tracked files; commit or set them aside first")
    show_diff(repo, target)
    if not confirm(
        f"harness update: merge {behind} commit(s) of origin/main through {target} "
        "and run harness install --apply?"
    ):
        print("harness update: nothing merged, nothing installed.")
        return 0
    p = git(repo, "merge", "--ff-only", "--quiet", target)
    if p.returncode:
        raise HarnessError(f"git merge --ff-only failed: {(p.stderr.strip().splitlines() or [''])[-1]}")
    if install(args, repo):
        raise HarnessError("harness install --apply failed; main is merged")
    return 0


def cmd_update(args: argparse.Namespace) -> int:
    return update(args, REPO)


def register(sub: Subcommands) -> None:
    changing(
        sub.add_parser(
            "update",
            help="bring the harness checkout up to origin/main and install it",
            description="Fetch the harness checkout and show the commits of origin/main that it "
            "lacks; exit 1 when there is one. --apply shows the diff, asks y/N in a "
            "terminal, merges --ff-only and runs harness install --apply. A pinned "
            "checkout, at a detached HEAD, is not moved.",
        ),
        help="show the diff, ask, merge and install",
    ).set_defaults(run=cmd_update)
