"""The cases of `harness.repos`: repository tables, selections, `clone`, `status`, `pull`, `push`,
porcelain ref verification, and `open_prs`."""

import argparse
import contextlib
import dataclasses
import io
import os
import pathlib
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from typing import Protocol, cast
from unittest import mock

from harness import HarnessError, repos, sweep
from harness.githooks import git
from harness.repos import (
    FIXED,
    GROUPS,
    PUSH_DEFAULT,
    cmd_pull,
    cmd_push,
    cmd_status,
    directory,
    entries,
    is_clone,
    load_table,
    open_prs,
    selectors,
    state,
)
from harness.wikilint import PATH_PREFIXES

GIT_PROGRAM = shutil.which("git") or "git"
cmd_clone = cast("Callable[[argparse.Namespace], int]", vars(repos)["cmd_clone"])
_porcelain_pushed_refs = cast("Callable[[str, str], list[str]]", vars(repos)["_porcelain_pushed_refs"])
_remote_sha = cast("Callable[[pathlib.Path, str, str], str]", vars(repos)["_remote_sha"])


class Check(Protocol):
    def __call__(self, ok: object, label: str) -> None: ...


def _raises(f: Callable[[], object]) -> bool:
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            f()
    except HarnessError:
        return True
    return False


def _quiet(f: Callable[[argparse.Namespace], int], a: argparse.Namespace) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = f(a)
    return code, out.getvalue()


def _args(**kw: object) -> argparse.Namespace:
    defaults: dict[str, object] = {
        "profile": None,
        "selection": [],
        "apply": False,
        "no_fetch": False,
        "no_prs": True,
        "no_verify": False,
        "include_topic_branches": False,
    }
    return argparse.Namespace(**(defaults | kw))


def _run_git(*argv: str, cwd: pathlib.Path | None = None) -> None:
    subprocess.run([GIT_PROGRAM, *argv], cwd=cwd, check=True, capture_output=True, timeout=60)


def _commit(repo: pathlib.Path, text: str) -> None:
    (repo / "file").write_text(text)
    _run_git("add", "file", cwd=repo)
    _run_git("commit", "-q", "-m", text, cwd=repo)


def _remote(tmp: pathlib.Path, name: str) -> str:
    """A bare remote with one commit on main; a work clone of it in tmp/work/<name>."""
    bare = tmp / "remotes" / f"{name}.git"
    _run_git("init", "-q", "--bare", "-b", "main", str(bare))
    work = tmp / "work" / name
    _run_git("clone", "-q", str(bare), str(work))
    (work / "readme").write_text("readme")
    _run_git("add", "readme", cwd=work)
    _commit(work, "one")
    _run_git("push", "-q", "origin", "HEAD:main", cwd=work)
    return str(bare)


@dataclasses.dataclass(frozen=True)
class _Fixture:
    tmp: pathlib.Path
    root: pathlib.Path
    table: pathlib.Path
    urls: dict[str, str]
    body: str


def _table_clone_status_pull_cases(check: Check, fx: _Fixture) -> None:
    tmp, root, table, urls, body = fx.tmp, fx.root, fx.table, fx.urls, fx.body
    check(len(load_table(table)) == 3, "the table gives one row per repository")
    for bad, label in (
        ('wiki = "x"\n', "an unknown key"),
        ('[packages]\n"../up" = "x"\n', "a name with a /"),
        ("[packages]\nAlpha = 1\n", "a URL that is not a string"),
    ):
        (tmp / "bad.toml").write_text(bad)
        check(_raises(lambda: load_table(tmp / "bad.toml")), f"{label} is refused")
    check(_raises(lambda: selectors(["slides"], GROUPS)), "an unknown selection is refused")
    unknown = [k for k in GROUPS + FIXED if f"{directory(k)}/" not in PATH_PREFIXES]
    check(not unknown, f"wiki-lint knows the directory of each group and fixed repository: {unknown}")

    code, _ = _quiet(cmd_clone, _args())
    check(code == 1 and not root.exists(), "the clone dry run plans and writes nothing")
    code, _ = _quiet(cmd_clone, _args(selection=["Papers"], apply=True))
    check(
        code == 0 and is_clone(root / "Papers" / "A Title") and not (root / "Packages").exists(),
        "a selection clones its group only",
    )
    _quiet(cmd_clone, _args(apply=True))
    code, _ = _quiet(cmd_clone, _args())
    check(
        code == 0 and is_clone(root / "Knowledge") and is_clone(root / "Packages" / "Alpha"),
        "after --apply the dry run has nothing to do",
    )

    (root / "Packages" / "Beta").mkdir()
    table.write_text(
        body.replace("\n\n[papers]", f'\nBeta = "{urls["alpha"]}"\nGamma = "{urls["alpha"]}"\n\n[papers]')
    )
    check(
        _raises(lambda: cmd_clone(_args(apply=True))) and not (root / "Packages" / "Gamma").exists(),
        "a directory in the way stops the run before the first clone",
    )
    (root / "Packages" / "Beta").rmdir()
    table.write_text(body.replace("\n\n[papers]", '\nGone = "/nonexistent"\n\n[papers]'))

    _commit(tmp / "work" / "alpha", "two")
    _run_git("push", "-q", "origin", "HEAD:main", cwd=tmp / "work" / "alpha")
    _commit(root / "Knowledge", "local")
    _run_git("init", "-q", str(root / "Packages" / "Stray"))
    code, out = _quiet(cmd_status, _args())
    lines = {line.split()[0]: line for line in out.splitlines()[1:] if line.strip()}
    check(
        code == 0 and lines["Packages/Alpha"].split()[1:4] == ["main", "0", "1"],
        "status counts a commit behind",
    )
    check(lines["Knowledge"].split()[1:4] == ["main", "1", "0"], "status counts a commit ahead")
    check(
        "MISSING" in lines["Packages/Gone"]
        and "not in the table" in lines["Packages/Stray"]
        and "no origin" in lines["Packages/Stray"],
        "status names the drift from the table",
    )

    code, out = _quiet(cmd_pull, _args())
    check(
        code == 1 and "Packages/Alpha" in out and "Knowledge " not in out.split("pull:")[0],
        "the pull dry run plans the branch behind only",
    )
    code, _ = _quiet(cmd_pull, _args(apply=True))
    check(code == 0 and state(root / "Packages" / "Alpha")[3] == 0, "pull --apply fast-forwards")
    _commit(tmp / "work" / "alpha", "three")
    _run_git("push", "-q", "origin", "HEAD:main", cwd=tmp / "work" / "alpha")
    (root / "Packages" / "Alpha" / "file").write_text("changed")
    code, out = _quiet(cmd_pull, _args(selection=["packages"]))
    check(
        code == 0 and "change local changes: file" in out,
        "pull skips incoming commits that change a local change",
    )
    (root / "Packages" / "Alpha" / "file").write_text("three")
    code, out = _quiet(cmd_pull, _args(selection=["packages"]))
    check(
        code == 1 and "would fast-forward" in out and "equal to it: file" in out,
        "the pull dry run plans past a local change that equals the incoming one",
    )
    code, _ = _quiet(cmd_pull, _args(selection=["packages"], apply=True))
    check(
        code == 0
        and state(root / "Packages" / "Alpha")[3:] == (0, 0)
        and (root / "Packages" / "Alpha" / "file").read_text() == "three",
        "pull fast-forwards past a local change that equals the incoming one",
    )
    _commit(tmp / "work" / "alpha", "four")
    _run_git("push", "-q", "origin", "HEAD:main", cwd=tmp / "work" / "alpha")
    (root / "Packages" / "Alpha" / "readme").write_text("changed")
    code, _ = _quiet(cmd_pull, _args(selection=["packages"], apply=True))
    check(
        code == 0
        and state(root / "Packages" / "Alpha")[3] == 0
        and (root / "Packages" / "Alpha" / "readme").read_text() == "changed",
        "pull fast-forwards past a local change to another file, and keeps it",
    )
    _run_git("checkout", "-q", "--", "readme", cwd=root / "Packages" / "Alpha")


def _push_verification_cases(check: Check, root: pathlib.Path) -> None:
    code, out = _quiet(cmd_push, _args(selection=["knowledge"]))
    check(code == 1 and "would push 1 commit" in out, "the push dry run plans a branch ahead")
    code, _ = _quiet(cmd_push, _args(selection=["knowledge"], apply=True))
    local = git(root / "Knowledge", "rev-parse", "HEAD").stdout.strip()
    check(
        code == 0
        and git(root / "Knowledge", "ls-remote", "origin", "refs/heads/main").stdout.startswith(local),
        "push --apply lands on the remote",
    )
    # Empty rev-parse / ls-remote output must never report success even if git push exited 0.
    _commit(root / "Knowledge", "empty-output")
    real_git = git
    real_run = cast("Callable[..., subprocess.CompletedProcess[str]]", subprocess.run)

    def empty_git(repo: pathlib.Path, *gargs: str) -> subprocess.CompletedProcess[str]:
        if gargs == ("rev-parse", "HEAD") or gargs[:1] == ("ls-remote",):
            return subprocess.CompletedProcess(["git", *gargs], 0, "", "")
        return real_git(repo, *gargs)

    seen_push_timeouts: list[object] = []

    def record_push_run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        if "push" in cmd:
            seen_push_timeouts.append(kw.get("timeout"))
            return subprocess.CompletedProcess(
                cmd,
                0,
                "To origin\n \trefs/heads/main:refs/heads/main\t0000000..1111111\nDone\n",
                "",
            )
        return real_run(cmd, **kw)

    with (
        mock.patch.object(repos, "git", side_effect=empty_git),
        mock.patch.object(subprocess, "run", side_effect=record_push_run),
    ):
        check(
            _raises(lambda: cmd_push(_args(selection=["knowledge"], apply=True))),
            "push --apply fails when local and remote refs are both empty",
        )
        check(
            seen_push_timeouts == [None],
            f"git push runs without a timeout: {seen_push_timeouts}",
        )

    # Non-zero push exit status must fail even if remote already matches local.
    def failing_push_run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        if "push" in cmd:
            return subprocess.CompletedProcess(
                cmd,
                1,
                "To origin\n \trefs/heads/main:refs/heads/main\t0000000..1111111\nDone\n",
                "pre-push failed",
            )
        return real_run(cmd, **kw)

    def matching_git(repo: pathlib.Path, *gargs: str) -> subprocess.CompletedProcess[str]:
        if gargs[:1] == ("ls-remote",):
            sha = real_git(repo, "rev-parse", "HEAD").stdout.strip()
            ref = gargs[2] if len(gargs) > 2 else "refs/heads/main"
            return subprocess.CompletedProcess(["git", *gargs], 0, f"{sha}\t{ref}\n", "")
        return real_git(repo, *gargs)

    with (
        mock.patch.object(repos, "git", side_effect=matching_git),
        mock.patch.object(subprocess, "run", side_effect=failing_push_run),
    ):
        check(
            _raises(lambda: cmd_push(_args(selection=["knowledge"], apply=True))),
            "push --apply fails when git push exits non-zero even if remote matches local",
        )

    # Negative porcelain outputs must fail closed even when rc=0 and ls-remote matches HEAD.
    for porcelain_out, label in (
        ("To origin\n!\trefs/heads/main:refs/heads/main\t[rejected]\nDone\n", "rejected flag"),
        ("To origin\nDone\n", "no matching ref line"),
    ):

        def bad_porcelain_run(
            cmd: list[str], _out: str = porcelain_out, **kw: object
        ) -> subprocess.CompletedProcess[str]:
            if "push" in cmd:
                return subprocess.CompletedProcess(cmd, 0, _out, "")
            return real_run(cmd, **kw)

        with (
            mock.patch.object(repos, "git", side_effect=matching_git),
            mock.patch.object(subprocess, "run", side_effect=bad_porcelain_run),
        ):
            check(
                _raises(lambda: cmd_push(_args(selection=["knowledge"], apply=True))),
                f"push --apply fails closed on porcelain {label} even if ls-remote matches local",
            )

    # Multi-destination porcelain push must verify every matched destination ref, not only the first.
    def multi_porcelain_run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        if "push" in cmd:
            return subprocess.CompletedProcess(
                cmd,
                0,
                "To origin\n"
                " \trefs/heads/main:refs/heads/main\t0000000..1111111\n"
                " \trefs/heads/main:refs/heads/mirror\t0000000..1111111\n"
                "Done\n",
                "",
            )
        return real_run(cmd, **kw)

    def partial_matching_git(repo: pathlib.Path, *gargs: str) -> subprocess.CompletedProcess[str]:
        if gargs[:1] == ("ls-remote",):
            ref = gargs[2] if len(gargs) > 2 else ""
            if ref == "refs/heads/main":
                sha = real_git(repo, "rev-parse", "HEAD").stdout.strip()
                return subprocess.CompletedProcess(["git", *gargs], 0, f"{sha}\t{ref}\n", "")
            return subprocess.CompletedProcess(["git", *gargs], 0, "", "")
        return real_git(repo, *gargs)

    with (
        mock.patch.object(repos, "git", side_effect=partial_matching_git),
        mock.patch.object(subprocess, "run", side_effect=multi_porcelain_run),
    ):
        check(
            _raises(lambda: cmd_push(_args(selection=["knowledge"], apply=True))),
            "push --apply fails when a second matched porcelain destination ref does not match HEAD",
        )

    # Push the local commit cleanly so Knowledge stays synced for later cases.
    code, _ = _quiet(cmd_push, _args(selection=["knowledge"], apply=True))
    check(code == 0, "push --apply succeeds after restoring real git")


def _push_remote_cases(check: Check, tmp: pathlib.Path, root: pathlib.Path) -> None:
    knowledge = root / "Knowledge"
    # Non-origin upstream remote: push and ls-remote query the upstream's remote, not origin.
    alt_url = _remote(tmp, "upstream")
    _run_git("remote", "add", "upstream", alt_url, cwd=knowledge)
    _run_git("fetch", "-q", "upstream", cwd=knowledge)
    _run_git("checkout", "-q", "-B", "alt", "upstream/main", cwd=knowledge)
    _run_git("push", "-q", "-u", "upstream", "alt", cwd=knowledge)
    _commit(knowledge, "alt-commit")
    code, _ = _quiet(cmd_push, _args(selection=["knowledge"], apply=True, include_topic_branches=True))
    alt_local = git(knowledge, "rev-parse", "HEAD").stdout.strip()
    alt_remote = git(knowledge, "ls-remote", "upstream", "refs/heads/alt").stdout.split("\t")[0].strip()
    check(
        code == 0 and alt_local == alt_remote and bool(alt_local),
        "push --apply lands on a non-origin upstream remote",
    )
    # Triangular pushRemote + push.default=current: verifies the push remote, not the fetch upstream.
    fork_url = _remote(tmp, "fork")
    _run_git("remote", "add", "fork", fork_url, cwd=knowledge)
    _run_git("checkout", "-q", "-B", "tri", "upstream/main", cwd=knowledge)
    _run_git("config", "branch.tri.pushRemote", "fork", cwd=knowledge)
    _run_git("config", "push.default", "current", cwd=knowledge)
    _commit(knowledge, "tri-commit")
    code, _ = _quiet(cmd_push, _args(selection=["knowledge"], apply=True, include_topic_branches=True))
    tri_local = git(knowledge, "rev-parse", "HEAD").stdout.strip()
    tri_fork = git(knowledge, "ls-remote", "fork", "refs/heads/tri").stdout.split("\t")[0].strip()
    tri_upstream = git(knowledge, "ls-remote", "upstream", "refs/heads/main").stdout.split("\t")[0].strip()
    check(
        code == 0 and tri_local == tri_fork and bool(tri_local) and tri_upstream != tri_local,
        "push --apply verifies branch.<name>.pushRemote with push.default=current",
    )
    # Triangular remote.pushDefault with push.default=simple pushes to remote.pushDefault.
    _run_git("config", "--unset", "branch.tri.pushRemote", cwd=knowledge)
    _run_git("config", "remote.pushDefault", "fork", cwd=knowledge)
    _run_git("config", "push.default", "simple", cwd=knowledge)
    _commit(knowledge, "tri-default-commit")
    code, _ = _quiet(cmd_push, _args(selection=["knowledge"], apply=True, include_topic_branches=True))
    tri2_local = git(knowledge, "rev-parse", "HEAD").stdout.strip()
    tri2_fork = git(knowledge, "ls-remote", "fork", "refs/heads/tri").stdout.split("\t")[0].strip()
    check(
        code == 0 and tri2_local == tri2_fork and bool(tri2_local),
        "push --apply verifies remote.pushDefault in a triangular simple workflow",
    )
    _run_git("config", "--unset", "remote.pushDefault", cwd=knowledge)
    _push_tracking_cases(check, knowledge)


def _push_tracking_cases(check: Check, knowledge: pathlib.Path) -> None:
    # Topic branch tracking origin/main with push.default=current pushes to origin/cur, not origin/main.
    _run_git("checkout", "-q", "-B", "cur", "--track", "origin/main", cwd=knowledge)
    _run_git("config", "push.default", "current", cwd=knowledge)
    _commit(knowledge, "cur-commit")
    code, _ = _quiet(cmd_push, _args(selection=["knowledge"], apply=True, include_topic_branches=True))
    cur_local = git(knowledge, "rev-parse", "HEAD").stdout.strip()
    cur_remote = git(knowledge, "ls-remote", "origin", "refs/heads/cur").stdout.split("\t")[0].strip()
    cur_main = git(knowledge, "ls-remote", "origin", "refs/heads/main").stdout.split("\t")[0].strip()
    check(
        code == 0 and cur_local == cur_remote and bool(cur_local) and cur_main != cur_local,
        "push --apply verifies refs/heads/<branch> when topic tracks origin/main under push.default=current",
    )
    # Topic branch tracking upstream/alt with push.default=upstream pushes to upstream refs/heads/alt.
    _run_git("fetch", "-q", "upstream", cwd=knowledge)
    _run_git("checkout", "-q", "-B", "upbranch", "--track", "upstream/alt", cwd=knowledge)
    _run_git("config", "push.default", "upstream", cwd=knowledge)
    _commit(knowledge, "upbranch-commit")
    code, _ = _quiet(cmd_push, _args(selection=["knowledge"], apply=True, include_topic_branches=True))
    up_local = git(knowledge, "rev-parse", "HEAD").stdout.strip()
    up_remote = git(knowledge, "ls-remote", "upstream", "refs/heads/alt").stdout.split("\t")[0].strip()
    check(
        code == 0 and up_local == up_remote and bool(up_local),
        "push --apply verifies branch.<name>.merge under push.default=upstream",
    )
    _run_git("config", "--unset", "push.default", cwd=knowledge)
    _run_git("checkout", "-q", "main", cwd=knowledge)
    _run_git("branch", "-q", "-D", "alt", "tri", "cur", "upbranch", cwd=knowledge)
    _run_git("remote", "remove", "fork", cwd=knowledge)
    _run_git("remote", "remove", "upstream", cwd=knowledge)


def _refspec_and_porcelain_cases(check: Check, tmp: pathlib.Path, root: pathlib.Path) -> None:
    knowledge = root / "Knowledge"
    # Custom remote.<remote>.push refspec overrides branch.<name>.merge under push.default=simple.
    _run_git("push", "-q", "origin", "HEAD:refs/heads/other", cwd=knowledge)
    _run_git("fetch", "-q", "origin", cwd=knowledge)
    _run_git("branch", "-q", "--set-upstream-to=origin/other", "main", cwd=knowledge)
    _run_git("config", "push.default", "simple", cwd=knowledge)
    _run_git("config", "remote.origin.push", "refs/heads/main:refs/heads/main", cwd=knowledge)
    _commit(knowledge, "refspec-commit")
    code, _ = _quiet(cmd_push, _args(selection=["knowledge"], apply=True))
    rs_local = git(knowledge, "rev-parse", "HEAD").stdout.strip()
    rs_main = git(knowledge, "ls-remote", "origin", "refs/heads/main").stdout.split("\t")[0].strip()
    rs_other = git(knowledge, "ls-remote", "origin", "refs/heads/other").stdout.split("\t")[0].strip()
    check(
        code == 0 and bool(rs_local) and rs_main == rs_local and rs_other != rs_local,
        "push --apply verifies remote.origin.push refspec over origin/other tracking",
    )
    # Multi-refspec remote.origin.push with literal HEAD source updates and verifies every destination.
    _run_git("config", "remote.origin.push", "HEAD:refs/heads/custom", cwd=knowledge)
    _run_git("config", "--add", "remote.origin.push", "refs/heads/main:refs/heads/main", cwd=knowledge)
    _commit(knowledge, "head-multi-commit")
    code, _ = _quiet(cmd_push, _args(selection=["knowledge"], apply=True))
    hm_local = git(knowledge, "rev-parse", "HEAD").stdout.strip()
    hm_custom = git(knowledge, "ls-remote", "origin", "refs/heads/custom").stdout.split("\t")[0].strip()
    hm_main = git(knowledge, "ls-remote", "origin", "refs/heads/main").stdout.split("\t")[0].strip()
    check(
        code == 0 and bool(hm_local) and hm_custom == hm_local and hm_main == hm_local,
        "push --apply verifies HEAD and multi-refspec destinations from porcelain output",
    )
    _run_git("config", "--unset-all", "remote.origin.push", cwd=knowledge)
    _run_git("config", "--unset", "push.default", cwd=knowledge)
    _run_git("branch", "-q", "--set-upstream-to=origin/main", "main", cwd=knowledge)

    # Remote name containing '/' must be resolved via branch.<branch>.remote, not upstream.partition('/').
    slash_url = _remote(tmp, "slash")
    _run_git("remote", "add", "team/up", slash_url, cwd=knowledge)
    _run_git("fetch", "-q", "team/up", cwd=knowledge)
    _run_git("checkout", "-q", "-B", "slashbr", "team/up/main", cwd=knowledge)
    _run_git("push", "-q", "-u", "team/up", "slashbr", cwd=knowledge)
    _commit(knowledge, "slash-remote-commit")
    code, _ = _quiet(cmd_push, _args(selection=["knowledge"], apply=True, include_topic_branches=True))
    sl_local = git(knowledge, "rev-parse", "HEAD").stdout.strip()
    sl_remote = git(knowledge, "ls-remote", "team/up", "refs/heads/slashbr").stdout.split("\t")[0].strip()
    check(
        code == 0 and bool(sl_local) and sl_local == sl_remote,
        "push --apply resolves remote names containing '/' via branch.<branch>.remote",
    )
    _run_git("checkout", "-q", "main", cwd=knowledge)
    _run_git("branch", "-q", "-D", "slashbr", cwd=knowledge)
    _run_git("remote", "remove", "team/up", cwd=knowledge)


def _porcelain_unit_cases(check: Check, knowledge: pathlib.Path) -> None:
    # _remote_sha matches the exact ref and ignores other refs or non-zero ls-remote exits.
    with mock.patch.object(
        repos,
        "git",
        return_value=subprocess.CompletedProcess(
            ["git", "ls-remote"], 0, "aaaa\trefs/heads/other\nbbbb\trefs/heads/main\n", ""
        ),
    ):
        check(
            _remote_sha(knowledge, "origin", "refs/heads/main") == "bbbb",
            "_remote_sha selects only the exact matching destination ref",
        )
    with mock.patch.object(
        repos,
        "git",
        return_value=subprocess.CompletedProcess(
            ["git", "ls-remote"], 128, "bbbb\trefs/heads/main\n", "fatal"
        ),
    ):
        check(
            _remote_sha(knowledge, "origin", "refs/heads/main") == "",
            "_remote_sha returns empty string on non-zero ls-remote exit",
        )
    u2028_branch = "feat\u2028x"
    u2028_ref = f"refs/heads/{u2028_branch}"
    with mock.patch.object(
        repos,
        "git",
        return_value=subprocess.CompletedProcess(["git", "ls-remote"], 0, f"cccc\t{u2028_ref}\n", ""),
    ):
        check(
            _remote_sha(knowledge, "origin", u2028_ref) == "cccc",
            "_remote_sha preserves U+2028 in ref names when splitting lines",
        )
    with mock.patch.object(
        repos,
        "git",
        return_value=subprocess.CompletedProcess(["git", "ls-remote"], 0, "", ""),
    ):
        check(
            _remote_sha(knowledge, "origin", "refs/heads/main") == "",
            "_remote_sha returns empty string on empty ls-remote stdout",
        )

    # Porcelain parser unit checks across accepted flags, rejected/deleted flags, and multi-destination.
    for flag in (" ", "+", "*", "="):
        got = _porcelain_pushed_refs(
            f"To origin\n{flag}\trefs/heads/main:refs/heads/dst\tsummary\nDone\n", "main"
        )
        check(got == ["refs/heads/dst"], f"porcelain accepts flag {flag!r}: {got}")
    for flag in ("!", "-"):
        got = _porcelain_pushed_refs(
            f"To origin\n{flag}\trefs/heads/main:refs/heads/dst\tsummary\nDone\n", "main"
        )
        check(got == [], f"porcelain rejects flag {flag!r}: {got}")
    check(
        _porcelain_pushed_refs(
            "To origin\n"
            " \trefs/heads/main:refs/heads/a\ta..b\n"
            "!\trefs/heads/main:refs/heads/b\t[rejected]\n"
            "Done\n",
            "main",
        )
        == [],
        "porcelain rejects mixed accepted and rejected lines for the same branch",
    )
    check(
        _porcelain_pushed_refs("", "main") == []
        and _porcelain_pushed_refs("To origin\nDone\n", "main") == []
        and _porcelain_pushed_refs("To origin\n \trefs/heads/other:refs/heads/other\ta..b\nDone\n", "main")
        == []
        and _porcelain_pushed_refs("To origin\n \trefs/heads/main:\ta..b\nDone\n", "main") == [],
        "porcelain returns empty on empty stdout, missing match, or empty destination",
    )
    check(
        _porcelain_pushed_refs(
            "To origin\n \tHEAD:refs/heads/custom\ta..b\n \trefs/heads/main:refs/heads/main\ta..b\nDone\n",
            "main",
        )
        == ["refs/heads/custom", "refs/heads/main"],
        "porcelain collects HEAD and branch multi-destination refs",
    )
    check(
        _porcelain_pushed_refs(f"To origin\n \t{u2028_ref}:{u2028_ref}\ta..b\nDone\n", u2028_branch)
        == [u2028_ref],
        "porcelain preserves U+2028 in branch and ref names when splitting lines",
    )


def _topic_and_misc_cases(check: Check, fx: _Fixture) -> None:
    root, table, urls, body = fx.root, fx.table, fx.urls, fx.body
    alpha = root / "Packages" / "Alpha"
    _run_git("merge", "-q", "--ff-only", "@{u}", cwd=alpha)
    _run_git("switch", "-q", "-c", "topic", cwd=alpha)
    _run_git("push", "-q", "-u", "origin", "topic", cwd=alpha)
    _commit(alpha, "topic")
    code, out = _quiet(cmd_push, _args())
    check(code == 0 and "not the default branch" in out, "push skips a topic branch")
    code, _ = _quiet(cmd_push, _args(include_topic_branches=True))
    check(code == 1, "--include-topic-branches plans the topic branch")
    check(
        "Knowledge" not in [e.name for e in entries(_args(), [], PUSH_DEFAULT)],
        "push and sync default to the packages and experiments",
    )

    paper = urls["paper"]
    table.write_text(f'latex = "{paper}"\nformal = "{paper}"\n\n[reports]\n"A Report" = "{paper}"\n')
    new = ["latex", "formal", "reports"]
    (root / "Latex").mkdir()
    (root / "Reports" / "Plain").mkdir(parents=True)
    _run_git("init", "-q", str(root / "Reports" / "Stray"))
    _, out = _quiet(cmd_status, _args(selection=new))
    check(
        "MISSING" in next(line for line in out.splitlines() if line.startswith("Latex "))
        and "Reports/Stray" in out
        and "Reports/Plain" not in out,
        "status reports a fixed directory that is no repository as missing, and passes over one in a group",
    )
    check(
        _raises(lambda: cmd_clone(_args(selection=new, apply=True))) and not (root / "Formal").exists(),
        "a fixed directory that is no repository stops the clone",
    )
    (root / "Latex").rmdir()
    code, _ = _quiet(cmd_clone, _args(apply=True))
    check(
        code == 0 and all(is_clone(root / d) for d in ("Latex", "Formal", "Reports/A Report")),
        "clone without a selection clones latex, formal and the reports",
    )
    check(
        not {"Latex", "Formal", "Reports/A Report"} & {e.name for e in entries(_args(), [], PUSH_DEFAULT)},
        "push and sync leave latex, formal and the reports out by default",
    )
    table.unlink()
    names = {e.name for e in entries(_args(), new, GROUPS)}
    check(
        names == {"Latex", "Formal", "Reports/A Report", "Reports/Stray"},
        f"without a table, the selection takes the repositories that exist: {sorted(names)}",
    )

    composed, decomposed = "Poincaré", "Poincare\u0301"
    table.write_text(body + f'\n[projects]\n"{composed}" = "{urls["paper"]}"\n')
    _run_git("init", "-q", str(root / "Projects" / decomposed))
    project_names = [e.name for e in entries(_args(), ["projects"], GROUPS)]
    check(
        project_names == [f"Projects/{composed}"],
        f"a decomposed directory name is the table's composed one: {project_names}",
    )

    calls: list[list[str]] = []

    def fake_pr_run(c: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        calls.append(c)
        return subprocess.CompletedProcess(c, 0, "3\n7\n", "")

    with mock.patch.object(subprocess, "run", side_effect=fake_pr_run):
        github = open_prs("https://github.com/Owner/Name.jl.git")
        open_prs("git@gitlab.example.org:group/sub/name.git")
    check(
        github == ["3", "7"] and calls[0][:5] == ["gh", "pr", "list", "-R", "github.com/Owner/Name.jl"],
        "a github.com URL asks gh",
    )
    check(
        calls[1][:5] == ["glab", "mr", "list", "-R", "https://gitlab.example.org/group/sub/name"],
        "another host asks glab",
    )


def selftest() -> tuple[int, int]:
    """The table, the selection, `clone`, `status`, `pull`, `push` and the pull-request query, on
    scratch remotes below a temporary directory."""
    results: list[bool] = []

    def check(ok: object, label: str) -> None:
        results.append(bool(ok))
        print(f"{'ok ' if ok else 'BAD'}  repos: {label}")

    with tempfile.TemporaryDirectory() as scratch:
        tmp = pathlib.Path(scratch)
        root, table = tmp / "Research", tmp / "repositories.toml"
        with mock.patch.dict(
            os.environ,
            sweep.GIT
            | {
                "RESEARCH_ROOT": str(root),
                "RESEARCH_HARNESS_REPOSITORIES": str(table),
            },
        ):
            urls = {name: _remote(tmp, name) for name in ("knowledge", "alpha", "paper")}
            body = (
                f'knowledge = "{urls["knowledge"]}"\n\n[packages]\nAlpha = "{urls["alpha"]}"\n\n'
                f'[papers]\n"A Title" = "{urls["paper"]}"\n'
            )
            table.write_text(body)
            fx = _Fixture(tmp=tmp, root=root, table=table, urls=urls, body=body)
            _table_clone_status_pull_cases(check, fx)
            _push_verification_cases(check, root)
            _push_remote_cases(check, tmp, root)
            _refspec_and_porcelain_cases(check, tmp, root)
            _porcelain_unit_cases(check, root / "Knowledge")
            _topic_and_misc_cases(check, fx)
    return len(results), results.count(False)
