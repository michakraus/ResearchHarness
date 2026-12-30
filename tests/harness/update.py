"""The cases of `harness.update`: `plan`, `update`, and `install` on a scratch remote and clone."""

import argparse
import contextlib
import io
import pathlib
import subprocess
import sys
import tempfile
from collections.abc import Callable
from unittest import mock

from harness import HarnessError, update
from harness.githooks import git
from harness.sweep import GIT
from harness.update import UPDATE_REF


def install_repo_cases(check: Callable[[object, str], None], tmp: pathlib.Path) -> None:
    """`install(args, repo)` invokes `repo/bin/harness` with `RESEARCH_HARNESS_INTERPRETER` cleared."""
    alt = tmp / "alt-harness"
    profile_path = str(tmp / "p.toml")
    recorded: list[tuple[list[str], dict[str, str] | None]] = []

    def fake_run(
        cmd: list[str], *, env: dict[str, str] | None = None, **_kw: object
    ) -> subprocess.CompletedProcess[str]:
        recorded.append((cmd, env))
        return subprocess.CompletedProcess(cmd, 0)

    with (
        mock.patch.dict("os.environ", {"RESEARCH_HARNESS_INTERPRETER": "/opt/old-py", "KEEP_ME": "1"}),
        mock.patch.object(subprocess, "run", side_effect=fake_run),
    ):
        rc = update.install(argparse.Namespace(profile=profile_path, models=None), alt)
    check(
        rc == 0
        and len(recorded) == 1
        and recorded[0][0]
        == [
            sys.executable,
            str(alt / "bin" / "harness"),
            "--profile",
            profile_path,
            "install",
            "--apply",
        ]
        and recorded[0][1] is not None
        and "RESEARCH_HARNESS_INTERPRETER" not in recorded[0][1]
        and recorded[0][1].get("KEEP_ME") == "1",
        f"install(args, repo) invokes repo/bin/harness with RESEARCH_HARNESS_INTERPRETER cleared: "
        f"{recorded[0][0] if recorded else []}",
    )


def selftest() -> tuple[int, int]:
    """`plan` and `update` on a scratch remote and its clone: a pinned and a diverged checkout
    stop, the dry run lists a new commit, and `--apply` merges and installs only after `y`."""
    results: list[object] = []

    def check(ok: object, label: str) -> None:
        results.append(ok)
        print(f"{'ok ' if ok else 'BAD'}  update: {label}")

    def run(*command: str, cwd: pathlib.Path) -> None:
        subprocess.run(command, cwd=cwd, check=True, capture_output=True, timeout=60)

    def attempt(
        repo: pathlib.Path,
        *,
        apply: bool = False,
        answer: str = "n",
        tty: bool = True,
        before_answer: Callable[[], None] | None = None,
    ) -> tuple[int | str, tuple[object, ...] | None]:
        """(exit status or the error text, install call args or None)."""

        def ask(_question: str) -> str:
            if before_answer is not None:
                before_answer()
            return answer

        with (
            mock.patch.object(sys.stdin, "isatty", lambda: tty),
            mock.patch("builtins.input", ask),
            mock.patch.object(update, "install", return_value=0) as install_stub,
            mock.patch.object(update, "show_diff"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            code: int | str
            try:
                code = update.update(argparse.Namespace(apply=apply, profile=None, models=None), repo)
            except HarnessError as e:
                code = str(e)
        return code, install_stub.call_args.args if install_stub.called else None

    with tempfile.TemporaryDirectory() as name, mock.patch.dict("os.environ", GIT):
        tmp = pathlib.Path(name)
        run("git", "init", "-q", "--bare", "-b", "main", "origin.git", cwd=tmp)
        run("git", "clone", "-q", "origin.git", "author", cwd=tmp)
        author, local = tmp / "author", tmp / "local"

        def commit(repo: pathlib.Path, text: str) -> None:
            (repo / "file").write_text(text)
            run("git", "add", "file", cwd=repo)
            run("git", "commit", "-q", "-m", text, cwd=repo)
            run("git", "push", "-q", "origin", "HEAD:main", cwd=repo)

        commit(author, "one")
        run("git", "clone", "-q", "origin.git", "local", cwd=tmp)
        check(attempt(local)[0] == 0, "an up-to-date checkout exits 0")
        commit(author, "two")
        check(attempt(local)[0] == 1, "the dry run exits 1 for a new commit")
        check("terminal" in str(attempt(local, apply=True, tty=False)[0]), "--apply without a terminal stops")
        head = git(local, "rev-parse", "HEAD").stdout
        code, installed = attempt(local, apply=True, answer="")
        check(
            code == 0 and not installed and git(local, "rev-parse", "HEAD").stdout == head,
            "the answer no merges and installs nothing",
        )
        reviewed = git(local, "rev-parse", UPDATE_REF).stdout

        def advance_upstream() -> None:
            commit(author, "three")
            run("git", "fetch", "-q", "origin", cwd=local)

        code, installed = attempt(local, apply=True, answer="y", before_answer=advance_upstream)
        check(
            code == 0
            and installed is not None
            and len(installed) == 2
            and installed[1] == local
            and git(local, "rev-parse", "HEAD").stdout == reviewed
            and git(local, "rev-parse", UPDATE_REF).stdout != reviewed,
            "the answer y merges and installs the reviewed commit from repo even if origin/main advances",
        )
        run("git", "checkout", "-q", "--detach", "HEAD", cwd=local)
        check("pinned" in str(attempt(local)[0]), "a pinned checkout stops")
        run("git", "switch", "-q", "main", cwd=local)
        run("git", "commit", "-q", "--allow-empty", "-m", "local", cwd=local)
        check("lacks" in str(attempt(local)[0]), "a checkout ahead of origin/main stops")
        install_repo_cases(check, tmp)
    return len(results), results.count(False)
