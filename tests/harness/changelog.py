"""The cases of `harness.changelog`: fragment joining, insertion, sectioned subsection merging,
ordering, path classification, `--apply`, `--root`, `--heading`, and `--check`."""

import argparse
import contextlib
import io
import os
import pathlib
import shutil
import stat
import subprocess
import tempfile
from collections.abc import Callable
from unittest import mock

from harness import HarnessError, changelog
from harness.changelog import (
    CODE,
    DIRECTORY,
    changes,
    check,
    cmd_changelog,
    fix_heading_for,
    git,
    has_none_trailer,
    insert,
    insert_sectioned,
    join,
    newest_first,
    plan,
    register,
    unrecorded,
    write,
)

Check = Callable[[object, str], None]

OLD_CHANGELOG = "# Changelog\n\n## Unreleased\n\n- **Old.** old.\n\n## 1.0\n\n- **First.** first.\n"
PKG_CHANGELOG = (
    "# Release Notes\n\n## [Unreleased] — targeting 0.2.0\n\n## [0.1.0] — 2026-01-01\n\n* First.\n"
)


def quiet[T](f: Callable[[], T]) -> tuple[T, str]:
    """`f()` and what it prints."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result = f()
    return result, out.getvalue()


def raises(f: Callable[[], object]) -> str | None:
    """The message of the HarnessError that `f()` raises, or None."""
    try:
        quiet(f)
    except HarnessError as e:
        return str(e)
    return None


def mode_of(p: pathlib.Path) -> int:
    """The permission bits of the file at `p`, not of a symlink's target."""
    return stat.S_IMODE(p.lstat().st_mode)


class ScratchRepos:
    """Scratch git repositories below `tmp` with isolated git configuration and dates."""

    def __init__(self, tmp: str) -> None:
        self.tmp = tmp
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_AUTHOR_NAME="changelog",
            GIT_AUTHOR_EMAIL="changelog@example.org",
            GIT_COMMITTER_NAME="changelog",
            GIT_COMMITTER_EMAIL="changelog@example.org",
            GIT_CEILING_DIRECTORIES=tmp,
        )
        self._counter = iter(range(1000))

    def repo(self, body: str = OLD_CHANGELOG) -> pathlib.Path:
        root = pathlib.Path(self.tmp) / f"r{next(self._counter)}"
        (root / DIRECTORY).mkdir(parents=True)
        (root / DIRECTORY / "README.md").write_text("How to write a fragment.\n")
        (root / "CHANGELOG.md").write_text(body)
        git(root, ["init", "-q", "-b", "main"], self.env)
        self.commit(root, "2025-12-01", "base")
        return root

    def commit(self, root: pathlib.Path, day: str, message: str, *paths: str) -> int:
        git(root, ["add", *(paths or ["."])], self.env)
        dated = dict(self.env, GIT_AUTHOR_DATE=f"{day}T12:00:00Z", GIT_COMMITTER_DATE=f"{day}T12:00:00Z")
        return git(root, ["commit", "-q", "-m", message], dated).returncode

    def fragment(
        self, root: pathlib.Path, name: str, text: str | bytes, day: str | None = None
    ) -> pathlib.Path:
        path = root / DIRECTORY / name
        path.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)
        if day:
            self.commit(root, day, name, str(path.relative_to(root)))
        return path

    @staticmethod
    def state(root: pathlib.Path) -> list[tuple[str, bytes]]:
        return sorted(
            (str(p.relative_to(root)), p.read_bytes())
            for p in root.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(root).parts
        )


def pure_cases(check_: Check) -> None:
    """The join, insertion, ordering, and path classification cases without a repository."""
    check_(
        join(["- **A.** a.\n", "- **B.** b.\n"]) == "- **A.** a.\n\n- **B.** b.\n",
        "two fragments join with one blank line between them",
    )
    check_(
        insert(OLD_CHANGELOG, "- **B.** b.\n\n- **A.** a.\n")
        == "# Changelog\n\n## Unreleased\n\n- **B.** b.\n\n- **A.** a.\n\n- **Old.** old.\n\n## 1.0\n\n"
        "- **First.** first.\n",
        "the block goes to the top of ## Unreleased, above its entries",
    )
    check_(
        insert("# Changelog\n\n## Unreleased\n\n## 1.0\n\n- **First.** first.\n", "- **A.** a.\n")
        == "# Changelog\n\n## Unreleased\n\n- **A.** a.\n\n## 1.0\n\n- **First.** first.\n",
        "an empty ## Unreleased section followed by a heading gets the block",
    )
    for tail in ("## Unreleased\n", "## Unreleased"):
        check_(
            insert(f"# Changelog\n\n{tail}", "- **A.** a.\n")
            == "# Changelog\n\n## Unreleased\n\n- **A.** a.\n",
            f"an ## Unreleased heading at the end of the file gets the block below it: {tail!r}",
        )
    check_(
        insert("# Changelog\n\n## 1.0\n\n- **First.** first.\n", "- **A.** a.\n")
        == "# Changelog\n\n## Unreleased\n\n- **A.** a.\n\n## 1.0\n\n- **First.** first.\n",
        "without ## Unreleased, the section goes above the first ## heading",
    )
    check_(
        insert("# Changelog\n\n### Unreleased\n\n## 1.0\n", "- **A.** a.\n")
        == "# Changelog\n\n### Unreleased\n\n## Unreleased\n\n- **A.** a.\n\n## 1.0\n",
        "a ### heading is neither the section nor the first ## heading",
    )
    check_(
        insert("# Changelog\n\n## Unreleased notes\n\n- x\n", "- **A.** a.\n")
        == "# Changelog\n\n## Unreleased\n\n- **A.** a.\n\n## Unreleased notes\n\n- x\n",
        "a heading that only starts with ## Unreleased is not the section",
    )
    check_(
        insert("# Changelog\n", "- **A.** a.\n") == "# Changelog\n\n## Unreleased\n\n- **A.** a.\n",
        "without any ## heading, the section goes at the end",
    )
    check_(
        insert("# Changelog", "- **A.** a.\n") == "# Changelog\n\n## Unreleased\n\n- **A.** a.\n",
        "a file without a final newline gets one before the section",
    )
    check_(
        insert("# Changelog\n\n\n", "- **A.** a.\n") == "# Changelog\n\n## Unreleased\n\n- **A.** a.\n",
        "blank lines at the end of the file become one blank line before the section",
    )
    check_(
        insert("", "- **A.** a.\n") == "## Unreleased\n\n- **A.** a.\n",
        "an empty file gets the section alone",
    )

    a, b, c = (pathlib.Path(f"changelog.d/{n}.md") for n in "abc")
    check_(
        newest_first([(a, 100), (b, 200), (c, None)]) == [c, b, a],
        "the order: a fragment no commit holds first, then the newest",
    )
    check_(newest_first([(b, 100), (a, 100)]) == [a, b], "fragments of the same date go by file name")
    check_(newest_first([(b, None), (a, None)]) == [a, b], "fragments no commit holds go by file name")

    code = ("M", "lib/harness/x.py")
    check_(
        unrecorded([("M", "docs/src/x.md"), ("A", "README.md"), ("M", "CHANGELOG.md")]) is None,
        "a branch that changes only docs/ and top-level files needs no fragment",
    )
    check_(unrecorded([code, ("A", "changelog.d/topic.md")]) is None, "code with an added fragment passes")
    check_(
        unrecorded([("M", "docs/x.md"), code, ("M", "hooks/y.py")]) == "lib/harness/x.py",
        "code without a fragment names the first changed code path",
    )
    for prefix in CODE:
        check_(unrecorded([("M", f"{prefix}x")]) == f"{prefix}x", f"a change below {prefix} is code")
    check_(
        unrecorded([("M", "library/x"), ("M", "binary"), ("M", "x/lib/y")]) is None,
        "a path that only starts with the name of a code directory is not code",
    )
    for label, pair in [
        ("a modified fragment", ("M", "changelog.d/topic.md")),
        ("a deleted fragment", ("D", "changelog.d/topic.md")),
        ("a renamed fragment", ("R100", "changelog.d/topic.md")),
        ("an added README.md", ("A", "changelog.d/README.md")),
        ("an added file that is not .md", ("A", "changelog.d/topic.txt")),
        ("an added .md below a subdirectory", ("A", "changelog.d/sub/topic.md")),
    ]:
        check_(unrecorded([code, pair]) == "lib/harness/x.py", f"{label} is no added fragment")
    pairs = changes("M\0docs/x.md\0R087\0lib/a.py\0lib/b.py\0A\0changelog.d/t.md\0")
    check_(
        pairs == [("M", "docs/x.md"), ("R087", "lib/a.py"), ("R087", "lib/b.py"), ("A", "changelog.d/t.md")],
        f"the -z output parses into (status, path) pairs, both paths of a rename -> {pairs}",
    )
    check_(changes("") == [], "an empty diff has no pairs")


def unsafe_output_cases(check_: Check, repos: ScratchRepos) -> None:
    """Unsafe output entries stop both modes, leaving the entry and input fragment alone."""
    other = pathlib.Path(repos.tmp) / "other.md"
    other.write_text("# Another document\n")
    missing = other.with_name("missing.md")
    for link_to in (other, missing, None):
        root = repos.repo()
        output = root / "CHANGELOG.md"
        output.unlink()
        if link_to is None:
            output.mkdir()
        else:
            output.symlink_to(link_to)
        pending = repos.fragment(root, "pending.md", "- A pending entry.\n")
        for apply in (False, True):
            message = raises(lambda: write(root, apply=apply, env=repos.env))
            check_(
                message == "CHANGELOG.md: not a regular file"
                and (output.is_dir() if link_to is None else output.readlink() == link_to)
                and pending.read_text() == "- A pending entry.\n"
                and other.read_text() == "# Another document\n"
                and not missing.exists(),
                f"unsafe CHANGELOG.md ({link_to}, apply={apply}) is refused without changes",
            )


def basic_repo_cases(check_: Check, repos: ScratchRepos) -> None:
    """Dry run, `--apply`, permissions, symlink refusals, directory swap, and bad fragments."""
    env = repos.env
    root = repos.repo()
    before = repos.state(root)
    runs = [quiet(lambda: write(root, apply=apply, env=env)) for apply in (False, True)]
    check_(
        plan(root, env) == ([], "") and runs == [(0, "no fragments\n")] * 2 and repos.state(root) == before,
        f"with no fragment, the dry run and --apply print 'no fragments' and change nothing -> {runs}",
    )

    root = repos.repo()
    (root / "CHANGELOG.md").chmod(0o640)  # test fixture
    fa = repos.fragment(root, "a.md", "- **A.** a.\n", "2026-01-01")
    fb = repos.fragment(root, "b.md", "- **B.** b.\n", "2026-01-02")
    fc = repos.fragment(root, "c.md", "- **C.** c.")
    (root / DIRECTORY / "notes.txt").write_text("not a fragment\n")
    (root / DIRECTORY / "sub").mkdir()
    (root / DIRECTORY / "sub" / "d.md").write_text("- **D.** d.\n")
    (root / DIRECTORY / "dir.md").mkdir()
    ordered, block = plan(root, env)
    check_(
        ordered == [fc, fb, fa] and block == "- **C.** c.\n\n- **B.** b.\n\n- **A.** a.\n",
        f"the block: the uncommitted fragment first, then the newest, a final newline added -> {block!r}",
    )
    before = repos.state(root)
    dry = quiet(lambda: write(root, apply=False, env=env))
    check_(
        dry == (3, f"## Unreleased\n\n{block}") and repos.state(root) == before,
        "the dry run prints the block under ## Unreleased, counts 3 and changes no file",
    )
    check_(
        quiet(lambda: write(root, apply=True, env=env))[0] == 3
        and not any(p.exists() for p in (fa, fb, fc))
        and (root / DIRECTORY / "README.md").is_file()
        and (root / DIRECTORY / "notes.txt").is_file()
        and (root / DIRECTORY / "sub" / "d.md").is_file(),
        "--apply deletes the fragments and keeps README.md and every other file",
    )
    check_(
        (root / "CHANGELOG.md").read_text()
        == "# Changelog\n\n## Unreleased\n\n- **C.** c.\n\n- **B.** b.\n\n- **A.** a.\n\n"
        "- **Old.** old.\n\n## 1.0\n\n- **First.** first.\n",
        "--apply writes the block at the top of ## Unreleased",
    )
    check_(plan(root, env) == ([], ""), "after --apply, no fragment is left")
    check_(mode_of(root / "CHANGELOG.md") == 0o640, "--apply preserves changelog permissions")


def symlink_and_bad_fragment_cases(check_: Check, repos: ScratchRepos) -> None:
    """Symlink refusals, directory replacement safety, bad fragments, and missing CHANGELOG/repo."""
    env = repos.env
    for linked_directory in (False, True):
        sym_root = repos.repo()
        directory = sym_root / DIRECTORY
        outside = pathlib.Path(repos.tmp) / f"{sym_root.name}-outside"
        outside.mkdir()
        sample = outside / "sample.md"
        sample.write_text("- **Sample.** Test data.\n")
        if linked_directory:
            shutil.rmtree(directory)
            link, destination = directory, outside
        else:
            link, destination = directory / sample.name, sample
            repos.fragment(sym_root, "a.md", "- **A.** a.\n")
        link.symlink_to(destination, target_is_directory=linked_directory)
        messages = [raises(lambda: write(sym_root, apply=apply, env=env)) for apply in (False, True)]
        check_(
            all(m and m.startswith(f"{link.relative_to(sym_root)}: ") for m in messages)
            and (sym_root / "CHANGELOG.md").read_text() == OLD_CHANGELOG
            and link.is_symlink()
            and sample.read_text() == "- **Sample.** Test data.\n"
            and (linked_directory or (directory / "a.md").is_file()),
            f"a symlink at {link.relative_to(sym_root)} stops both modes without changing files",
        )

    replaced_root = repos.repo()
    original = repos.fragment(replaced_root, "entry.md", "- Original.\n")
    moved = replaced_root / "original-fragments"
    original_insert = insert

    def replace_directory(body: str, text: str, heading: str | None = None) -> str:
        original.parent.rename(moved)
        original.parent.mkdir()
        original.write_text("- Replacement.\n")
        return original_insert(body, text, heading)

    with mock.patch.object(changelog, "insert", side_effect=replace_directory):
        count, _ = quiet(lambda: write(replaced_root, apply=True, env=env))
    check_(
        count == 1
        and not (moved / original.name).exists()
        and original.read_text() == "- Replacement.\n"
        and "- Original.\n" in (replaced_root / "CHANGELOG.md").read_text(),
        "--apply removes the consumed fragment from the opened directory after a replacement",
    )

    for label, text in [
        ("an empty fragment", ""),
        ("a fragment of whitespace", "  \n\n"),
        ("a fragment with a carriage return", "- **X.** y\r\n"),
        ("a fragment that is not UTF-8", b"- **X.** \xff\n"),
    ]:
        bad_root = repos.repo()
        good = repos.fragment(bad_root, "a.md", "- **A.** a.\n", "2026-01-01")
        repos.fragment(bad_root, "bad.md", text)
        before = repos.state(bad_root)
        messages = [raises(lambda: write(bad_root, apply=apply, env=env)) for apply in (False, True)]
        check_(
            all(m and m.startswith("changelog.d/bad.md: ") for m in messages)
            and repos.state(bad_root) == before
            and good.exists(),
            f"{label} stops the dry run and --apply, named, and nothing changes -> {messages}",
        )

    no_cl = repos.repo()
    (no_cl / "CHANGELOG.md").unlink()
    repos.fragment(no_cl, "a.md", "- **A.** a.\n")
    check_(
        raises(lambda: write(no_cl, apply=True, env=env)) == "CHANGELOG.md: no such file"
        and (no_cl / DIRECTORY / "a.md").exists(),
        "--apply without CHANGELOG.md stops and keeps the fragment",
    )
    unsafe_output_cases(check_, repos)

    outside_repo = pathlib.Path(repos.tmp) / "not-a-repository"
    (outside_repo / DIRECTORY).mkdir(parents=True)
    repos.fragment(outside_repo, "a.md", "- **A.** a.\n")
    check_(
        (raises(lambda: plan(outside_repo, env)) or "").startswith("git log: "),
        "outside a repository, the date of a fragment cannot be read, and the verb stops",
    )


def check_branch_and_cli_cases(check_: Check, repos: ScratchRepos) -> None:
    """`--check` on branches, CLI flags (`--root`, `--heading`), and heading validation."""
    env = repos.env
    root = repos.repo()
    git(root, ["switch", "-q", "-c", "code"], env)
    (root / "lib").mkdir()
    (root / "lib" / "x.py").write_text("x\n")
    repos.commit(root, "2026-01-03", "code", "lib/x.py")
    status, out = quiet(lambda: check(root, "main", env))
    check_(
        status == 1 and out.startswith("lib/x.py changes"),
        f"--check: code without a fragment exits 1 and names the path -> {status}, {out!r}",
    )
    repos.fragment(root, "topic.md", "- **T.** t.\n", "2026-01-04")
    check_(quiet(lambda: check(root, "main", env))[0] == 0, "--check: code with an added fragment exits 0")
    runs = [
        quiet(lambda: cmd_changelog(argparse.Namespace(check=base, apply=False), root, env))[0]
        for base in ("main", None)
    ]
    check_(runs == [0, 1], f"the verb runs --check with a BASE and the dry run without one -> {runs}")
    check_(
        raises(lambda: cmd_changelog(argparse.Namespace(check="", apply=False), root, env))
        == "BASE is empty",
        "--check with an empty BASE stops",
    )
    before = repos.state(root)
    message = raises(lambda: check(root, "--output=written", env)) or ""
    check_(
        message.startswith("git diff --output=written...HEAD: ") and repos.state(root) == before,
        f"--check: a BASE that starts with - is no option of git diff -> {message!r}",
    )
    git(root, ["switch", "-q", "-c", "docs", "main"], env)
    (root / "docs").mkdir()
    (root / "docs" / "x.md").write_text("x\n")
    repos.commit(root, "2026-01-05", "docs", "docs/x.md")
    check_(quiet(lambda: check(root, "main", env))[0] == 0, "--check: docs only exits 0")
    check_(
        (raises(lambda: check(root, "no-such-ref", env)) or "").startswith("git diff no-such-ref...HEAD: "),
        "--check: a base that git cannot resolve stops",
    )


def cli_and_heading_cases(check_: Check, repos: ScratchRepos) -> None:
    """CLI flags (`--root`, `--heading`), package unreleased heading matching, and heading errors."""
    env = repos.env
    root = repos.repo()
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers()
    register(sub)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            parsed = parser.parse_args(["changelog", "--root", str(root), "--heading", "## [Unreleased]"])
    except SystemExit:
        parsed = None
    check_(
        parsed is not None
        and getattr(parsed, "root", None) == root
        and getattr(parsed, "heading", None) == "## [Unreleased]",
        f"register accepts --root and --heading -> {parsed}",
    )
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            defaults = parser.parse_args(["changelog"])
    except SystemExit:
        defaults = None
    check_(
        defaults is not None
        and getattr(defaults, "root", "MISSING") is None
        and getattr(defaults, "heading", "MISSING") is None,
        f"register defaults --root and --heading to None -> {defaults}",
    )

    want_pkg_cl = (
        "# Release Notes\n\n## [Unreleased] — targeting 0.2.0\n\n"
        "- **A.** a.\n\n## [0.1.0] — 2026-01-01\n\n* First.\n"
    )
    check_(
        insert(PKG_CHANGELOG, "- **A.** a.\n") == want_pkg_cl,
        "insert matches ## [Unreleased] — targeting X.Y.Z without explicit --heading",
    )
    bracket_cl = "# Release Notes\n\n## [Unreleased]\n\n## [0.1.0]\n\n* First.\n"
    check_(
        insert(bracket_cl, "- **A.** a.\n")
        == "# Release Notes\n\n## [Unreleased]\n\n- **A.** a.\n\n## [0.1.0]\n\n* First.\n",
        "insert matches ## [Unreleased] without explicit --heading",
    )

    custom_root = repos.repo("# Changelog\n\n## Unreleased\n\n## Next\n\n- Old.\n")
    repos.fragment(custom_root, "x.md", "- New.\n", "2026-02-01")
    ns_custom = argparse.Namespace(check=None, apply=True, root=custom_root, heading="## Next")
    try:
        rc_custom, _ = quiet(lambda: cmd_changelog(ns_custom, repos.repo(), env))
    except HarnessError:
        rc_custom = -1
    check_(
        rc_custom == 0
        and (custom_root / "CHANGELOG.md").read_text()
        == "# Changelog\n\n## Unreleased\n\n## Next\n\n- New.\n\n- Old.\n",
        f"--root and --heading insert into the named repository and heading -> rc={rc_custom}",
    )
    check_(
        raises(
            lambda: cmd_changelog(
                argparse.Namespace(
                    check=None, apply=False, root=pathlib.Path(repos.tmp) / "missing", heading=None
                ),
                root,
                env,
            )
        )
        is not None,
        "--root with a missing directory raises HarnessError",
    )
    for bad_heading in (
        "",
        "Unreleased",
        "## ",
        "## Next  ",
        "## Next\nInjected",
        "## Next\r",
        "## Next\rInjected",
        "##\tNext",
        " ## Next",
        "## Next\vInjected",
        "## Next\v",
        "## Next\fInjected",
        "## Next\f",
        "## Next\x1cInjected",
        "## Next\x1c",
        "## Next\x1dInjected",
        "## Next\x1d",
        "## Next\x1eInjected",
        "## Next\x1e",
        "## Next\x85Injected",
        "## Next\x85",
        "## Next\u2028Injected",
        "## Next\u2028",
        "## Next\u2029Injected",
        "## Next\u2029",
    ):
        check_(
            raises(
                lambda: cmd_changelog(
                    argparse.Namespace(check=None, apply=False, root=custom_root, heading=bad_heading),
                    root,
                    env,
                )
            )
            is not None,
            f"--heading {bad_heading!r} raises HarnessError",
        )
    check_(
        raises(lambda: insert("# Changelog\n\n## Next\n", "- A.\n", heading="## Next  ")) is not None
        and raises(
            lambda: insert_sectioned("# Changelog\n\nNext\n", [("### Bug Fixes", "* A.\n")], heading="Next")
        )
        is not None,
        "insert and insert_sectioned reject malformed headings directly",
    )
    check_(
        raises(
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=False, root="", heading=None), root, env
            )
        )
        == "--root is empty"
        and raises(
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=False, root="   ", heading=None), root, env
            )
        )
        == "--root is empty",
        "--root '' and '   ' raise HarnessError",
    )
    parsed_empty_root = parser.parse_args(["changelog", "--root", ""])
    check_(
        raises(lambda: cmd_changelog(parsed_empty_root, root, env)) == "--root is empty",
        "register + cmd_changelog rejects CLI --root ''",
    )
    parsed_dot_root = parser.parse_args(["changelog", "--root", "."])
    check_(getattr(parsed_dot_root, "root", None) == pathlib.Path(), "register accepts --root . as Path()")


def sectioned_cases(check_: Check, repos: ScratchRepos) -> None:
    """Sectioned fragment assembly, `### Fixes` normalisation, subsection merging, and validation."""
    env = repos.env
    fallback = repos.repo()

    sec_root = repos.repo(PKG_CHANGELOG)
    (sec_root / "Project.toml").write_text('name = "Fixture"\nversion = "0.1.0"\n')
    repos.commit(sec_root, "2026-01-01", "project", "Project.toml")
    repos.fragment(sec_root, "old-fix.fix.md", "* Old fix.\n", "2026-02-01")
    repos.fragment(sec_root, "new-fix.fix.md", "* New fix.\n", "2026-02-03")
    repos.fragment(sec_root, "break.breaking.md", "* Breaking change.\n", "2026-02-02")
    repos.fragment(sec_root, "feat.feature.md", "* New feature.\n", "2026-02-02")
    repos.fragment(sec_root, "chg.changed.md", "* Changed item.\n", "2026-02-02")
    before_sec = repos.state(sec_root)
    rc_sec, dry_sec = quiet(
        lambda: cmd_changelog(
            argparse.Namespace(check=None, apply=False, root=sec_root, heading=None), fallback, env
        )
    )
    expected_sec_body = (
        "### Breaking Changes\n\n* Breaking change.\n\n"
        "### New Features\n\n* New feature.\n\n"
        "### Bug Fixes\n\n* New fix.\n\n* Old fix.\n\n"
        "### Changed\n\n* Changed item.\n"
    )
    check_(
        rc_sec == 1
        and dry_sec == f"## [Unreleased] — targeting 0.2.0\n\n{expected_sec_body}"
        and repos.state(sec_root) == before_sec,
        f"sectioned dry run orders Breaking Changes < New Features < Bug Fixes < Changed -> {dry_sec!r}",
    )
    rc_apply, _ = quiet(
        lambda: cmd_changelog(
            argparse.Namespace(check=None, apply=True, root=sec_root, heading=None), fallback, env
        )
    )
    want_sec_cl = (
        f"# Release Notes\n\n## [Unreleased] — targeting 0.2.0\n\n"
        f"{expected_sec_body}\n## [0.1.0] — 2026-01-01\n\n* First.\n"
    )
    check_(
        rc_apply == 0
        and (sec_root / "CHANGELOG.md").read_text() == want_sec_cl
        and plan(sec_root, env) == ([], ""),
        "sectioned --apply writes ordered subsections into ## [Unreleased] — targeting 0.2.0 and deletes",
    )

    gi_cl = (
        "# Release Notes\n\n## [Unreleased]\n\n"
        "### Breaking Changes\n\n* Old breaking.\n\n"
        "### Fixes\n\n* Old fix.\n\n"
        "## [0.21.2]\n\n### Fixes\n\n* Earlier.\n"
    )
    gi_root = repos.repo(gi_cl)
    (gi_root / "Project.toml").write_text('name = "Fixture"\nversion = "0.21.2"\n')
    repos.commit(gi_root, "2026-01-01", "project", "Project.toml")
    repos.fragment(gi_root, "b.breaking.md", "* New breaking.\n", "2026-02-01")
    repos.fragment(gi_root, "f.feature.md", "* New feature.\n", "2026-02-01")
    repos.fragment(gi_root, "x.fix.md", "* New fix.\n", "2026-02-01")
    quiet(
        lambda: cmd_changelog(
            argparse.Namespace(check=None, apply=True, root=gi_root, heading=None), fallback, env
        )
    )
    got_gi = (gi_root / "CHANGELOG.md").read_text()
    want_gi = (
        "# Release Notes\n\n## [Unreleased]\n\n"
        "### Breaking Changes\n\n* New breaking.\n\n* Old breaking.\n\n"
        "### New Features\n\n* New feature.\n\n"
        "### Fixes\n\n* New fix.\n\n* Old fix.\n\n"
        "## [0.21.2]\n\n### Fixes\n\n* Earlier.\n"
    )
    check_(
        got_gi == want_gi,
        f"### Fixes normalised and merged into existing subsections without duplicates -> {got_gi!r}",
    )

    gi_empty_cl = "# Release Notes\n\n## [Unreleased]\n\n## [0.1.0]\n\n### Fixes\n\n* Earlier.\n"
    gi_empty_root = repos.repo(gi_empty_cl)
    repos.fragment(gi_empty_root, "x.fix.md", "* Fix.\n", "2026-02-01")
    _, dry_gi_empty = quiet(
        lambda: cmd_changelog(
            argparse.Namespace(check=None, apply=False, root=gi_empty_root, heading=None), fallback, env
        )
    )
    check_(
        "### Fixes\n\n* Fix.\n" in dry_gi_empty and "### Bug Fixes" not in dry_gi_empty,
        f"empty ## [Unreleased] inherits ### Fixes from existing CHANGELOG.md -> {dry_gi_empty!r}",
    )

    mixed_fix_cl = (
        "# Release Notes\n\n## [Unreleased]\n\n### Fixes\n\n* Pending.\n\n"
        "## [0.1.0]\n\n### Bug Fixes\n\n* Earlier.\n"
    )
    check_(
        fix_heading_for(mixed_fix_cl) == "### Fixes",
        "### Fixes in target section wins over ### Bug Fixes in an older release",
    )
    both_fix_cl = "# Release Notes\n\n## [Unreleased]\n\n### Fixes\n\n* A.\n\n### Bug Fixes\n\n* B.\n"
    check_(
        fix_heading_for(both_fix_cl) == "### Bug Fixes",
        "### Bug Fixes takes precedence when both ### Bug Fixes and ### Fixes appear in target section",
    )

    no_eof_nl = "# Changelog\n\n## [Unreleased]\n\n### Breaking Changes\n\n* Old."
    check_(
        insert_sectioned(no_eof_nl, [("### New Features", "* New.\n")])
        == "# Changelog\n\n## [Unreleased]\n\n### Breaking Changes\n\n* Old.\n\n### New Features\n\n* New.\n",
        "insert_sectioned keeps a blank line after a prior subsection lacking a trailing newline",
    )

    intro_with_sub = "# Changelog\n\n## [Unreleased]\n\nIntro prose.\n\n### New Features\n\n* Old feat.\n"
    check_(
        insert_sectioned(intro_with_sub, [("### Breaking Changes", "* Brk.\n")])
        == "# Changelog\n\n## [Unreleased]\n\nIntro prose.\n\n"
        "### Breaking Changes\n\n* Brk.\n\n### New Features\n\n* Old feat.\n",
        "insert_sectioned keeps preamble prose above a higher-ranked inserted subsection",
    )
    intro_only = "# Changelog\n\n## [Unreleased]\n\nIntro prose.\n"
    check_(
        insert_sectioned(intro_only, [("### Bug Fixes", "* Fix.\n")])
        == "# Changelog\n\n## [Unreleased]\n\nIntro prose.\n\n### Bug Fixes\n\n* Fix.\n",
        "insert_sectioned keeps preamble prose above the first inserted subsection",
    )

    unknown_sub_cl = "# Changelog\n\n## [Unreleased]\n\n### Documentation\n\n* Docs.\n"
    check_(
        insert_sectioned(unknown_sub_cl, [("### Bug Fixes", "* Fix.\n")])
        == "# Changelog\n\n## [Unreleased]\n\n### Bug Fixes\n\n* Fix.\n\n### Documentation\n\n* Docs.\n",
        "insert_sectioned places canonical subsections before unknown subsections",
    )


def sectioned_refusal_cases(check_: Check, repos: ScratchRepos) -> None:
    """CRLF/unreadable CHANGELOG.md, bad sectioned fragments, bad Project.toml, mixed/dotted sets."""
    env = repos.env
    fallback = repos.repo()

    crlf_root = repos.repo(PKG_CHANGELOG)
    (crlf_root / "CHANGELOG.md").write_bytes(
        b"# Changelog\r\n\r\n## [Unreleased]\r\n\r\n## [0.1.0]\r\n\r\n* Old.\r\n"
    )
    repos.fragment(crlf_root, "a.fix.md", "* Fix.\n")
    before_crlf = repos.state(crlf_root)
    msg_crlf = raises(
        lambda: cmd_changelog(
            argparse.Namespace(check=None, apply=True, root=crlf_root, heading=None), fallback, env
        )
    )
    check_(
        msg_crlf == "CHANGELOG.md: holds a carriage return" and repos.state(crlf_root) == before_crlf,
        f"CRLF in CHANGELOG.md raises HarnessError and writes nothing -> {msg_crlf!r}",
    )

    def unreadable_error(path: pathlib.Path, fn: Callable[[], object]) -> str | None:
        path.chmod(0o000)  # not private: test fixture
        try:
            return raises(fn)
        finally:
            path.chmod(0o644)

    unreadable_cl_root = repos.repo(PKG_CHANGELOG)
    cl_unreadable = unreadable_cl_root / "CHANGELOG.md"
    orig_cl_bytes = cl_unreadable.read_bytes()
    unreadable_frag = repos.fragment(unreadable_cl_root, "a.fix.md", "* Fix.\n")
    msg_unreadable_dry = unreadable_error(
        cl_unreadable,
        lambda: cmd_changelog(
            argparse.Namespace(check=None, apply=False, root=unreadable_cl_root, heading=None),
            fallback,
            env,
        ),
    )
    msg_unreadable_cl = unreadable_error(
        cl_unreadable,
        lambda: cmd_changelog(
            argparse.Namespace(check=None, apply=True, root=unreadable_cl_root, heading=None),
            fallback,
            env,
        ),
    )
    check_(
        msg_unreadable_dry is not None
        and msg_unreadable_dry.startswith("CHANGELOG.md: ")
        and msg_unreadable_cl is not None
        and msg_unreadable_cl.startswith("CHANGELOG.md: ")
        and msg_unreadable_cl != "CHANGELOG.md: no such file"
        and cl_unreadable.read_bytes() == orig_cl_bytes
        and unreadable_frag.is_file(),
        f"unreadable CHANGELOG.md raises HarnessError and writes nothing -> {msg_unreadable_cl!r}",
    )

    for label, bad_name, bad_text in [
        ("empty sectioned fragment", "bad.fix.md", ""),
        ("CR in sectioned fragment", "bad.feature.md", "* X.\r\n"),
        ("non-UTF-8 sectioned fragment", "bad.breaking.md", b"* \xff\n"),
    ]:
        bad_root = repos.repo(PKG_CHANGELOG)
        repos.fragment(bad_root, "ok.fix.md", "* Ok.\n", "2026-02-01")
        repos.fragment(bad_root, bad_name, bad_text)
        before_bad = repos.state(bad_root)
        msg = raises(
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=True, root=bad_root, heading=None), fallback, env
            )
        )
        check_(
            msg is not None and bad_name in msg and repos.state(bad_root) == before_bad,
            f"{label} stops with HarnessError and writes nothing -> {msg!r}",
        )


def project_toml_and_suffix_cases(check_: Check, repos: ScratchRepos) -> None:
    """Malformed suffixes in package repos, corrupt/unreadable Project.toml, mixed and dotted sets."""
    env = repos.env
    fallback = repos.repo()
    for bad_name in ("topic.md", "topic.typo.md", ".fix.md", " .fix.md"):
        pkg_bad = repos.repo(PKG_CHANGELOG)
        (pkg_bad / "Project.toml").write_text('name = "Fixture"\nversion = "0.1.0"\n')
        repos.commit(pkg_bad, "2026-01-01", "project", "Project.toml")
        repos.fragment(pkg_bad, bad_name, "* Entry.\n", "2026-02-01")
        msg = raises(
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=False, root=pkg_bad, heading=None), fallback, env
            )
        )
        check_(
            msg is not None and bad_name in msg,
            f"package repo rejects malformed fragment suffix {bad_name!r} -> {msg!r}",
        )

    for label, proj_bytes in [
        ("corrupt Project.toml", b"name = [\n"),
        ("non-UTF-8 Project.toml", b'name = "\xff"\n'),
    ]:
        bad_proj = repos.repo(PKG_CHANGELOG)
        (bad_proj / "Project.toml").write_bytes(proj_bytes)
        repos.fragment(bad_proj, "topic.md", "* Entry.\n")
        msg_proj = raises(
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=False, root=bad_proj, heading=None), fallback, env
            )
        )
        check_(
            msg_proj is not None and msg_proj.startswith("Project.toml: "),
            f"{label} raises HarnessError -> {msg_proj!r}",
        )
    dir_proj = repos.repo(PKG_CHANGELOG)
    (dir_proj / "Project.toml").mkdir()
    repos.fragment(dir_proj, "topic.md", "* Entry.\n")
    msg_dir_proj = raises(
        lambda: cmd_changelog(
            argparse.Namespace(check=None, apply=False, root=dir_proj, heading=None), fallback, env
        )
    )
    check_(
        msg_dir_proj == "Project.toml: not a regular file",
        f"directory Project.toml raises HarnessError -> {msg_dir_proj!r}",
    )
    unreadable_proj = repos.repo(PKG_CHANGELOG)
    pt_unreadable = unreadable_proj / "Project.toml"
    pt_unreadable.write_text('name = "Fixture"\nversion = "0.1.0"\n')
    repos.fragment(unreadable_proj, "topic.md", "* Entry.\n")
    pt_unreadable.chmod(0o000)  # not private: test fixture
    try:
        msg_unreadable = raises(
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=False, root=unreadable_proj, heading=None),
                fallback,
                env,
            )
        )
    finally:
        pt_unreadable.chmod(0o644)
    check_(
        msg_unreadable is not None and msg_unreadable.startswith("Project.toml: "),
        f"unreadable Project.toml raises HarnessError -> {msg_unreadable!r}",
    )

    mixed_root = repos.repo(OLD_CHANGELOG)
    repos.fragment(mixed_root, "a.fix.md", "* Fix.\n", "2026-02-01")
    repos.fragment(mixed_root, "b.md", "* Flat.\n", "2026-02-01")
    msg_mixed = raises(
        lambda: cmd_changelog(
            argparse.Namespace(check=None, apply=False, root=mixed_root, heading=None), fallback, env
        )
    )
    check_(
        msg_mixed is not None and "b.md" in msg_mixed,
        f"mixed sectioned and unsectioned fragments raise HarnessError -> {msg_mixed!r}",
    )

    flat_dots = repos.repo(OLD_CHANGELOG)
    repos.fragment(flat_dots, "ci-ast-grep-0.51.2.md", "- **Bump.** bump.\n", "2026-02-01")
    _, dry_dots = quiet(
        lambda: cmd_changelog(
            argparse.Namespace(check=None, apply=False, root=flat_dots, heading=None), fallback, env
        )
    )
    check_(
        dry_dots == "## Unreleased\n\n- **Bump.** bump.\n",
        f"flat repo accepts dotted fragment filename -> {dry_dots!r}",
    )


def trailer_cases(check_: Check, repos: ScratchRepos) -> None:
    """`--check BASE`: `Changelog: none` trailers, hostile git env vars, and signature safety."""
    env = repos.env
    tr_root = repos.repo()
    git(tr_root, ["switch", "-q", "-c", "trailer-none"], env)
    (tr_root / "lib").mkdir()
    (tr_root / "lib" / "x.py").write_text("x = 1\n")
    repos.commit(tr_root, "2026-02-01", "Refactor x\n\nChangelog: none", "lib/x.py")
    check_(
        quiet(lambda: check(tr_root, "main", env))[0] == 0,
        "--check: code change with Changelog: none trailer exits 0",
    )
    failing_fallback = repos.repo()
    git(failing_fallback, ["switch", "-q", "-c", "fail"], env)
    (failing_fallback / "lib").mkdir()
    (failing_fallback / "lib" / "x.py").write_text("x = 1\n")
    repos.commit(failing_fallback, "2026-02-01", "code", "lib/x.py")
    check_(
        quiet(
            lambda: cmd_changelog(
                argparse.Namespace(check="main", apply=False, root=tr_root, heading=None),
                failing_fallback,
                env,
            )
        )[0]
        == 0,
        "--root with --check BASE runs in the named repository",
    )

    git(tr_root, ["switch", "-q", "-c", "trailer-case", "main"], env)
    (tr_root / "lib").mkdir(exist_ok=True)
    (tr_root / "lib" / "y.py").write_text("y = 1\n")
    repos.commit(tr_root, "2026-02-02", "First\n\nChangelog: None", "lib/y.py")
    (tr_root / "lib" / "y.py").write_text("y = 2\n")
    repos.commit(tr_root, "2026-02-03", "Second commit without trailer", "lib/y.py")
    check_(
        quiet(lambda: check(tr_root, "main", env))[0] == 0,
        "--check: case-insensitive Changelog: None on any commit in BASE..HEAD exits 0",
    )

    git(tr_root, ["switch", "-q", "-c", "trailer-body", "main"], env)
    (tr_root / "lib").mkdir(exist_ok=True)
    (tr_root / "lib" / "z.py").write_text("z = 1\n")
    repos.commit(tr_root, "2026-02-04", "Refactor z\n\nChangelog: none needed\nMore text.", "lib/z.py")
    check_(
        quiet(lambda: check(tr_root, "main", env))[0] == 1,
        "--check: non-trailer text 'Changelog: none needed' exits 1",
    )

    git(tr_root, ["switch", "-q", "-c", "trailer-extra-words", "main"], env)
    (tr_root / "lib").mkdir(exist_ok=True)
    (tr_root / "lib" / "z2.py").write_text("z2 = 1\n")
    repos.commit(tr_root, "2026-02-04", "Refactor z2\n\nChangelog: none needed", "lib/z2.py")
    check_(
        quiet(lambda: check(tr_root, "main", env))[0] == 1,
        "--check: real trailer 'Changelog: none needed' exits 1",
    )

    git(tr_root, ["switch", "-q", "-c", "trailer-nonutf8", "main"], env)
    (tr_root / "lib").mkdir(exist_ok=True)
    (tr_root / "lib" / "z3.py").write_text("z3 = 1\n")
    git(tr_root, ["add", "lib/z3.py"], env)
    nonutf8_tree = git(tr_root, ["write-tree"], env).stdout.strip()
    nonutf8_parent = git(tr_root, ["rev-parse", "HEAD"], env).stdout.strip()
    nonutf8_raw = (
        f"tree {nonutf8_tree}\nparent {nonutf8_parent}\n"
        "author changelog <changelog@example.org> 1770206400 +0000\n"
        "committer changelog <changelog@example.org> 1770206400 +0000\n\n"
    ).encode("ascii") + b"Refactor z3\n\nChangelog: \xffnone\n"
    nonutf8_sha = (
        subprocess.run(
            [shutil.which("git") or "git", "hash-object", "-t", "commit", "-w", "--stdin"],
            cwd=tr_root,
            env=env,
            input=nonutf8_raw,
            capture_output=True,
            check=True,
            timeout=60,
        )
        .stdout.decode("ascii")
        .strip()
    )
    git(tr_root, ["reset", "-q", "--hard", nonutf8_sha], env)
    check_(
        quiet(lambda: check(tr_root, "main", env))[0] == 1,
        "--check: non-UTF-8 trailer value exits 1 without crashing",
    )

    git(tr_root, ["switch", "-q", "main"], env)
    (tr_root / "README.md").write_text("main commit\n")
    repos.commit(tr_root, "2026-02-05", "Main commit\n\nChangelog: none", "README.md")
    git(tr_root, ["switch", "-q", "-c", "no-trailer-after-main", "main"], env)
    (tr_root / "lib").mkdir(exist_ok=True)
    (tr_root / "lib" / "w.py").write_text("w = 1\n")
    repos.commit(tr_root, "2026-02-06", "Code without trailer", "lib/w.py")
    check_(
        quiet(lambda: check(tr_root, "main", env))[0] == 1,
        "--check: Changelog: none on BASE (outside BASE..HEAD) does not pass the branch",
    )


def trailer_hardening_cases(check_: Check, repos: ScratchRepos) -> None:
    """Leading-dash BASE, hostile GIT_* env clearing, and log.showSignature hardening."""
    env = repos.env
    tr_root = repos.repo()
    git(tr_root, ["switch", "-q", "-c", "code-change"], env)
    (tr_root / "lib").mkdir()
    (tr_root / "lib" / "x.py").write_text("x = 1\n")
    repos.commit(tr_root, "2026-02-01", "Code change", "lib/x.py")

    before_tr = repos.state(tr_root)
    msg_dash = raises(lambda: has_none_trailer(tr_root, "--output=written", env)) or ""
    check_(
        msg_dash.startswith("git log --output=written..HEAD: ") and repos.state(tr_root) == before_tr,
        f"has_none_trailer: a BASE starting with - is no option of git log -> {msg_dash!r}",
    )

    cleared = ("GIT_DIFF_OPTS", "GIT_ICASE_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_EXTERNAL_DIFF")
    hostile_env = dict(
        env,
        GIT_DIFF_OPTS="--unified=3",
        GIT_EXTERNAL_DIFF="/usr/bin/false",
        GIT_ICASE_PATHSPECS="1",
        GIT_GLOB_PATHSPECS="1",
    )
    env_lines = set(git(tr_root, ["-c", "alias.envcheck=!env", "envcheck"], hostile_env).stdout.splitlines())
    leaked = [key for key in cleared if any(line.startswith(f"{key}=") for line in env_lines)]
    check_(
        leaked == [] and quiet(lambda: check(tr_root, "main", hostile_env))[0] == 1,
        f"git() clears GIT_DIFF_OPTS/GIT_EXTERNAL_DIFF/GIT_*_PATHSPECS -> leaked={leaked}",
    )

    sig_root = repos.repo()
    fake_gpg = pathlib.Path(repos.tmp) / "fakegpg"
    fake_gpg.write_text("#!/bin/sh\necho none >&2\nexit 0\n")
    fake_gpg.chmod(0o755)
    tree_sha = git(sig_root, ["rev-parse", "HEAD^{tree}"], env).stdout.strip()
    parent_sha = git(sig_root, ["rev-parse", "HEAD"], env).stdout.strip()
    signed_raw = (
        f"tree {tree_sha}\nparent {parent_sha}\n"
        "author changelog <changelog@example.org> 1700000000 +0000\n"
        "committer changelog <changelog@example.org> 1700000000 +0000\n"
        "gpgsig -----BEGIN PGP SIGNATURE-----\n \n fake\n -----END PGP SIGNATURE-----\n\n"
        "Signed commit without changelog trailer\n"
    )
    hash_cmd = [shutil.which("git") or "git", "hash-object", "-t", "commit", "-w", "--stdin"]
    signed_sha = subprocess.run(
        hash_cmd,
        cwd=sig_root,
        env=env,
        input=signed_raw,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    ).stdout.strip()
    git(sig_root, ["switch", "-q", "-c", "signed", signed_sha], env)
    git(sig_root, ["config", "log.showSignature", "true"], env)
    git(sig_root, ["config", "gpg.openpgp.program", str(fake_gpg)], env)
    check_(
        not has_none_trailer(sig_root, "main", env),
        "has_none_trailer passes --no-show-signature when log.showSignature is enabled",
    )


def selftest() -> tuple[int, int]:
    """The cases of the fragments, the join, the insertion and the check: (number of cases, number
    wrong)."""
    total = wrong = 0

    def check_(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  changelog: {label}")

    pure_cases(check_)
    with tempfile.TemporaryDirectory(prefix="harness-changelog-") as tmp:
        repos = ScratchRepos(tmp)
        basic_repo_cases(check_, repos)
        symlink_and_bad_fragment_cases(check_, repos)
        check_branch_and_cli_cases(check_, repos)
        cli_and_heading_cases(check_, repos)
        sectioned_cases(check_, repos)
        sectioned_refusal_cases(check_, repos)
        project_toml_and_suffix_cases(check_, repos)
        trailer_cases(check_, repos)
        trailer_hardening_cases(check_, repos)
    return total, wrong
