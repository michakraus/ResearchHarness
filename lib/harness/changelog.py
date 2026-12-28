"""Changelog fragments: each branch adds its entry as a file of `changelog.d/`, and a release joins
them into `CHANGELOG.md`. Two pull requests then never edit the same lines.

    harness changelog [--root DIR] [--heading TEXT] [--apply]
    harness changelog [--root DIR] --check BASE

A fragment is a regular file `changelog.d/*.md` other than `README.md`. Symlinks at either the
fragment or directory path stop the rollup. The dry run prints the unreleased
block that the fragments make, newest first by the committer date of the commit that added each
fragment; a fragment that no commit holds comes first, and ties go by file name. When fragments
carry section suffixes (`.breaking.md`, `.feature.md`, `.fix.md`, `.changed.md`), they are grouped
under `### Breaking Changes`, `### New Features`, `### Bug Fixes` (or `### Fixes` where the target
`CHANGELOG.md` uses that heading), and `### Changed`. `--apply` puts the block into `CHANGELOG.md`
under `--heading` (defaulting to `## Unreleased`, or an existing `## [Unreleased]` /
`## [Unreleased] — ...` heading) and deletes the fragments. A fragment that is empty, holds only
whitespace, holds a carriage return, is not UTF-8, or carries an unrecognised suffix in a package
or sectioned repository stops both with exit 2, and nothing is written.

An existing `CHANGELOG.md` must be a regular file.

`--check BASE` reads `git diff --name-status BASE...HEAD`: a branch that changes a path below one
of CODE, adds no fragment, and carries no `Changelog: none` commit trailer in `BASE..HEAD` exits 1,
and names the first such path.
"""

import argparse
import contextlib
import io
import os
import pathlib
import re
import shutil
import stat
import subprocess
import tempfile
import tomllib
from collections.abc import Callable, Generator
from typing import TypeVar, cast
from unittest import mock

from . import REPO, HarnessError, fmt, fsutil, outcome

DIRECTORY = "changelog.d"
HEADING = "## Unreleased"
# Package unreleased heading: `## [Unreleased]` or `## [Unreleased] — targeting X.Y.Z`.
UNRELEASED_HEADING = re.compile(r"^## \[Unreleased\](?:[ \t]+[-\u2013\u2014].*)?$")
# Section suffixes and their canonical subsection headings, in output order.
SECTIONS: tuple[tuple[str, str], ...] = (
    (".breaking.md", "### Breaking Changes"),
    (".feature.md", "### New Features"),
    (".fix.md", "### Bug Fixes"),
    (".changed.md", "### Changed"),
)
FIX_HEADING = "### Bug Fixes"
FIX_ALT_HEADING = "### Fixes"
# The directories whose change needs a changelog entry.
CODE = ("lib/", "hooks/", "adapters/", "bin/", "scripts/", "githooks/", "agents/", "skills/", "rules/")
_GIT_ENV_CLEAR = ("GIT_DIFF_OPTS", "GIT_ICASE_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_EXTERNAL_DIFF")


def git(
    root: pathlib.Path,
    args: list[str],
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """One git command in `root`; the caller reads its exit status."""
    command = [shutil.which("git") or "git", *args]
    base_env = os.environ if env is None else env
    clean_env = {k: v for k, v in base_env.items() if k not in _GIT_ENV_CLEAR}
    return subprocess.run(
        command,
        cwd=root,
        env=clean_env,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
        timeout=60,
    )


@contextlib.contextmanager
def fragment_directory(root: pathlib.Path) -> Generator[int | None]:
    """Pin the real fragment directory; a missing directory means no fragments."""
    try:
        fd = os.open(root / DIRECTORY, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        yield None
        return
    except OSError as exc:
        raise HarnessError(f"{DIRECTORY}: cannot open a real directory ({exc.strerror})") from None
    try:
        yield fd
    finally:
        os.close(fd)


def fragments(root: pathlib.Path, dir_fd: int) -> list[pathlib.Path]:
    """List candidates from the pinned directory; the reader refuses symlinks."""
    try:
        with os.scandir(dir_fd) as entries:
            return sorted(
                root / DIRECTORY / item.name
                for item in entries
                if item.name.endswith(".md")
                and item.name != "README.md"
                and (item.is_symlink() or item.is_file(follow_symlinks=False))
            )
    except OSError as exc:
        raise HarnessError(f"{DIRECTORY}: {exc.strerror or exc}") from None


def entry(path: pathlib.Path, root: pathlib.Path, dir_fd: int) -> str:
    """The text of one fragment, with a final newline; a fragment that is not one entry raises."""
    rel = path.relative_to(root)
    try:
        # A file can change after discovery. Refuse symlinks at open time, and
        # use nonblocking mode so a replacement FIFO cannot hang the open.
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
        with os.fdopen(fd, "rb") as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                raise HarnessError(f"{rel}: not a regular file")
            text = source.read().decode("utf-8")
    except OSError as exc:
        raise HarnessError(f"{rel}: {exc.strerror or exc}") from None
    except UnicodeDecodeError:
        raise HarnessError(f"{rel}: not UTF-8") from None
    if "\r" in text:
        raise HarnessError(f"{rel}: holds a carriage return")
    if not text.strip():
        raise HarnessError(f"{rel}: holds no entry")
    return text if text.endswith("\n") else text + "\n"


def added(path: pathlib.Path, root: pathlib.Path, env: dict[str, str] | None = None) -> int | None:
    """The committer date, in seconds, of the last commit of HEAD's history that added `path`, or
    None when no such commit holds it."""
    p = git(root, ["log", "-1", "--diff-filter=A", "--format=%ct", "--", str(path.relative_to(root))], env)
    if p.returncode != 0:
        raise HarnessError(f"git log: {p.stderr.strip()}")
    return int(p.stdout) if p.stdout.strip() else None


def newest_first(dated: list[tuple[pathlib.Path, int | None]]) -> list[pathlib.Path]:
    """The paths of (path, date) pairs: no date first, then the newest date, then by file name."""
    return [path for path, _date in sorted(dated, key=lambda e: (e[1] is not None, -(e[1] or 0), e[0].name))]


def join(texts: list[str]) -> str:
    """The entries, each ending in a newline, separated by one blank line."""
    return "\n".join(texts)


def validate_heading(heading: str | None) -> str | None:
    """Verify an explicit `--heading` value is a single-line non-empty level-2 Markdown heading."""
    if heading is None:
        return None
    if not heading.startswith("## ") or heading != heading.strip() or len(heading.splitlines()) != 1:
        raise HarnessError(
            f"--heading {heading!r} must be a single-line non-empty '## ' heading"
            " without leading or trailing whitespace"
        )
    return heading


def matches_heading(line: str, heading: str | None = None) -> bool:
    """Whether `line` matches the target level-2 heading (`heading` verbatim, or `## Unreleased` /
    `## [Unreleased]` / `## [Unreleased] — ...` when `heading` is None)."""
    stripped = line.rstrip()
    if heading is not None:
        return stripped == heading
    return stripped == HEADING or UNRELEASED_HEADING.fullmatch(stripped) is not None


def target_heading(changelog: str | None, heading: str | None = None) -> str:
    """The level-2 heading text used for insertion or dry-run output."""
    if heading is not None:
        return heading
    if changelog is not None:
        for line in changelog.splitlines():
            if matches_heading(line, None):
                return line.rstrip()
    return HEADING


def has_package_project(root: pathlib.Path) -> bool:
    """Whether `root/Project.toml` exists and defines a non-empty string `name`.
    Raises `HarnessError` if `Project.toml` exists and cannot be read, decoded, or parsed."""
    project = root / "Project.toml"
    try:
        st = project.stat()
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise HarnessError(f"Project.toml: {exc.strerror or exc}") from None
    if not stat.S_ISREG(st.st_mode):
        raise HarnessError("Project.toml: not a regular file")
    try:
        raw = project.read_bytes()
    except OSError as exc:
        raise HarnessError(f"Project.toml: {exc.strerror or exc}") from None
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except UnicodeDecodeError:
        raise HarnessError("Project.toml: not UTF-8") from None
    except tomllib.TOMLDecodeError as exc:
        raise HarnessError(f"Project.toml: invalid TOML ({exc})") from None
    name = data.get("name")
    return isinstance(name, str) and bool(name.strip())


def section_of(name: str) -> str | None:
    """The canonical subsection heading for fragment filename `name`, or None if unrecognised."""
    for suffix, sub_heading in SECTIONS:
        if name.endswith(suffix) and name[: -len(suffix)].strip():
            return sub_heading
    return None


def fix_heading_for(changelog: str | None, heading: str | None = None) -> str:
    """`### Fixes` when `changelog` uses that spelling for fixes, else `### Bug Fixes`."""
    if changelog is None:
        return FIX_HEADING
    lines = changelog.splitlines()
    start = next((i for i, line in enumerate(lines) if matches_heading(line, heading)), None)
    if start is not None:
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        sec_stripped = {line.rstrip() for line in lines[start + 1 : end]}
        if FIX_HEADING in sec_stripped:
            return FIX_HEADING
        if FIX_ALT_HEADING in sec_stripped:
            return FIX_ALT_HEADING
    all_stripped = {line.rstrip() for line in lines}
    if FIX_ALT_HEADING in all_stripped and FIX_HEADING not in all_stripped:
        return FIX_ALT_HEADING
    return FIX_HEADING


def section_rank(sub_heading: str) -> int:
    """Canonical ordering rank of a subsection heading."""
    ranks = {
        "### Breaking Changes": 0,
        "### New Features": 1,
        FIX_HEADING: 2,
        FIX_ALT_HEADING: 2,
        "### Changed": 3,
    }
    return ranks.get(sub_heading, 4)


def assemble_sections(
    ordered: list[pathlib.Path],
    texts: dict[pathlib.Path, str],
    root: pathlib.Path,
    fix_heading: str,
) -> list[tuple[str, str]] | None:
    """Group `ordered` into `(subsection_heading, block)` pairs in canonical order, or return None
    for flat repositories. Rejects unrecognised suffixes in package repositories and mixed sets."""
    kinds = [(path, section_of(path.name)) for path in ordered]
    pkg = has_package_project(root)
    has_any = any(kind is not None for _, kind in kinds)
    if not pkg and not has_any:
        return None
    bad = next((path for path, kind in kinds if kind is None), None)
    if bad is not None:
        allowed = ", ".join(suffix for suffix, _ in SECTIONS)
        raise HarnessError(f"{bad.relative_to(root)}: unrecognised section suffix (expected {allowed})")
    grouped: dict[str, list[str]] = {sub: [] for _, sub in SECTIONS}
    for path, kind in kinds:
        if kind is not None:
            grouped[kind].append(texts[path])
    sections: list[tuple[str, str]] = []
    for _, canonical in SECTIONS:
        entries = grouped[canonical]
        if entries:
            label = fix_heading if canonical == FIX_HEADING else canonical
            sections.append((label, join(entries)))
    return sections


def render_sections(sections: list[tuple[str, str]]) -> str:
    """Render `(subsection_heading, block)` pairs separated by blank lines."""
    return "\n".join(f"{sub}\n\n{block}" for sub, block in sections)


def insert(changelog: str, block: str, heading: str | None = None) -> str:
    """`changelog` with `block` at the top of the matched level-2 section; without that heading, a
    new section above the first `## ` heading, or at the end."""
    heading = validate_heading(heading)
    lines = changelog.splitlines(keepends=True)
    idx = next((i for i, line in enumerate(lines) if matches_heading(line, heading)), None)
    if idx is not None:
        actual = lines[idx].rstrip()
        rest = next((i for i in range(idx + 1, len(lines)) if lines[i].strip()), len(lines))
        after = ["\n", *lines[rest:]] if rest < len(lines) else []
        return "".join([*lines[:idx], f"{actual}\n\n", block, *after])
    label = heading if heading is not None else HEADING
    section = f"{label}\n\n{block}"
    first = next((i for i, line in enumerate(lines) if line.startswith("## ")), None)
    if first is not None:
        return "".join([*lines[:first], section, "\n", *lines[first:]])
    return changelog.rstrip("\n") + "\n\n" + section if changelog else section


def merge_subsection(sec_body: list[str], sub_heading: str, block: str) -> list[str]:
    """Insert `block` into `sub_heading` inside `sec_body`, creating the subsection in canonical
    order if absent and avoiding duplicate subsection headings."""
    block_lines = block.splitlines(keepends=True)
    pos = next((i for i, line in enumerate(sec_body) if line.rstrip() == sub_heading), None)
    if pos is not None:
        rest = next((i for i in range(pos + 1, len(sec_body)) if sec_body[i].strip()), len(sec_body))
        after = ["\n", *sec_body[rest:]] if rest < len(sec_body) else []
        return [*sec_body[:pos], f"{sub_heading}\n", "\n", *block_lines, *after]
    rank = section_rank(sub_heading)
    sub_indices = [i for i, line in enumerate(sec_body) if line.startswith("### ")]
    prior = [i for i in sub_indices if section_rank(sec_body[i].rstrip()) < rank]
    if prior:
        last_prior = prior[-1]
        insert_at = next((i for i in sub_indices if i > last_prior), len(sec_body))
    else:
        insert_at = sub_indices[0] if sub_indices else len(sec_body)
    before = list(sec_body[:insert_at])
    while before and not before[-1].strip():
        before.pop()
    if before and not before[-1].endswith("\n"):
        before[-1] += "\n"
    rest_lines = list(sec_body[insert_at:])
    while rest_lines and not rest_lines[0].strip():
        rest_lines.pop(0)
    prefix = [*before, "\n"] if before else []
    suffix = ["\n", *rest_lines] if rest_lines else []
    return [*prefix, f"{sub_heading}\n", "\n", *block_lines, *suffix]


def insert_sectioned(changelog: str, sections: list[tuple[str, str]], heading: str | None = None) -> str:
    """`changelog` with each `(subsection, block)` merged into the matched level-2 section."""
    heading = validate_heading(heading)
    lines = changelog.splitlines(keepends=True)
    idx = next((i for i, line in enumerate(lines) if matches_heading(line, heading)), None)
    if idx is None:
        return insert(changelog, render_sections(sections), heading=heading)
    actual = lines[idx].rstrip()
    end = next((i for i in range(idx + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    sec_body = list(lines[idx + 1 : end])
    while sec_body and not sec_body[0].strip():
        sec_body.pop(0)
    while sec_body and not sec_body[-1].strip():
        sec_body.pop()
    for sub_heading, block in sections:
        sec_body = merge_subsection(sec_body, sub_heading, block)
    after = ["\n", *lines[end:]] if end < len(lines) else []
    return "".join([*lines[:idx], f"{actual}\n\n", *sec_body, *after])


def plan_entries(
    root: pathlib.Path,
    dir_fd: int,
    env: dict[str, str] | None = None,
    fix_heading: str = FIX_HEADING,
) -> tuple[list[pathlib.Path], list[tuple[str, str]] | None, str]:
    """The ordered fragments, sectioned `(heading, block)` pairs (or None if flat), and flat block."""
    paths = fragments(root, dir_fd)
    texts = {path: entry(path, root, dir_fd) for path in paths}
    ordered = newest_first([(path, added(path, root, env)) for path in paths])
    if not ordered:
        return [], None, ""
    sections = assemble_sections(ordered, texts, root, fix_heading)
    block = render_sections(sections) if sections is not None else join([texts[path] for path in ordered])
    return ordered, sections, block


def plan(root: pathlib.Path, env: dict[str, str] | None = None) -> tuple[list[pathlib.Path], str]:
    """The fragments in the order of the block, and the block; a bad fragment raises."""
    with fragment_directory(root) as dir_fd:
        if dir_fd is None:
            return [], ""
        ordered, _, block = plan_entries(root, dir_fd, env)
    return ordered, block


def read_changelog(target: pathlib.Path) -> tuple[str, int] | None:
    """Read UTF-8 LF text and permissions of a regular file, or None if absent."""
    try:
        if not stat.S_ISREG(target.lstat().st_mode):
            raise HarnessError(f"{target.name}: not a regular file")
        # Refuse a symlink swapped in after lstat; O_NONBLOCK avoids waiting on a swapped-in FIFO.
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as f:
            mode = os.fstat(f.fileno()).st_mode
            if not stat.S_ISREG(mode):
                raise HarnessError(f"{target.name}: not a regular file")
            text = f.read().decode("utf-8")
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise HarnessError(f"{target.name}: {exc.strerror or exc}") from None
    except UnicodeDecodeError:
        raise HarnessError(f"{target.name}: not UTF-8") from None
    if "\r" in text:
        raise HarnessError(f"{target.name}: holds a carriage return")
    return text, mode & 0o777


def write(
    root: pathlib.Path,
    *,
    apply: bool,
    env: dict[str, str] | None = None,
    heading: str | None = None,
) -> int:
    """The dry run, or with `apply` the join; prints what it does and returns the number of
    fragments."""
    validated = validate_heading(heading)
    target = root / "CHANGELOG.md"
    current = read_changelog(target)
    existing = current[0] if current is not None else None
    display_heading = target_heading(existing, validated)
    fix_heading = fix_heading_for(existing, validated)
    with fragment_directory(root) as dir_fd:
        if dir_fd is None:
            print("no fragments")
            return 0
        ordered, sections, block = plan_entries(root, dir_fd, env, fix_heading)
        if not ordered:
            print("no fragments")
            return 0
        if not apply:
            print(f"{display_heading}\n\n{block}", end="")
            return len(ordered)
        if current is None:
            raise HarnessError(f"{target.name}: no such file")
        existing, mode = current
        updated = (
            insert_sectioned(existing, sections, heading=validated)
            if sections is not None
            else insert(existing, block, heading=validated)
        )
        fsutil.write_private(target, updated.encode("utf-8"), mode=mode)
        for path in ordered:
            os.unlink(path.name, dir_fd=dir_fd)
    print(
        f"CHANGELOG.md: {len(ordered)} entries added to {display_heading}; removed "
        + ", ".join(str(path.relative_to(root)) for path in ordered)
    )
    return len(ordered)


def changes(output: str) -> list[tuple[str, str]]:
    """The (status, path) pairs of `git diff --name-status -z` output; a rename or copy gives a pair
    for each of its two paths."""
    fields = output.split("\0")
    pairs: list[tuple[str, str]] = []
    i = 0
    while i < len(fields) and fields[i]:
        status = fields[i]
        count = 2 if status[0] in "RC" else 1
        pairs += [(status, path) for path in fields[i + 1 : i + 1 + count]]
        i += 1 + count
    return pairs


def is_fragment(path: str) -> bool:
    """Whether a path of the repository is a fragment."""
    parent, _, name = path.rpartition("/")
    return parent == DIRECTORY and name.endswith(".md") and name != "README.md"


def unrecorded(pairs: list[tuple[str, str]]) -> str | None:
    """The first changed path below CODE when no fragment is added, else None."""
    if any(status == "A" and is_fragment(path) for status, path in pairs):
        return None
    return next((path for _, path in pairs if path.startswith(CODE)), None)


def has_none_trailer(root: pathlib.Path, base: str, env: dict[str, str] | None = None) -> bool:
    """Whether any commit in `base..HEAD` carries a `Changelog: none` trailer (case-insensitive)."""
    p = git(
        root,
        [
            "log",
            "--no-show-signature",
            "--format=%(trailers:key=Changelog,valueonly)",
            "--end-of-options",
            f"{base}..HEAD",
        ],
        env,
    )
    if p.returncode != 0:
        raise HarnessError(f"git log {base}..HEAD: {p.stderr.strip()}")
    return any(line.strip().lower() == "none" for line in p.stdout.splitlines())


def check(root: pathlib.Path, base: str, env: dict[str, str] | None = None) -> int:
    """Exit 1 when the branch changes code since `base`, adds no fragment, and has no
    `Changelog: none` trailer in `base..HEAD`, else 0. An empty `base` raises: git reads `...HEAD`
    as `HEAD...HEAD`, which changes nothing. `--end-of-options` keeps a `base` that starts with `-`
    from being read as an option."""
    if not base:
        raise HarnessError("BASE is empty")
    p = git(root, ["diff", "--name-status", "-z", "--end-of-options", f"{base}...HEAD"], env)
    if p.returncode != 0:
        raise HarnessError(f"git diff {base}...HEAD: {p.stderr.strip()}")
    path = unrecorded(changes(p.stdout))
    if path is None:
        print(f"ok: a fragment is added below {DIRECTORY}/, or no path below {', '.join(CODE)} changes")
        return 0
    if has_none_trailer(root, base, env):
        print("ok: Changelog: none trailer present")
        return 0
    print(f"{path} changes and no fragment is added below {DIRECTORY}/; changelog.d/README.md gives its form")
    return 1


def _root_arg(value: str) -> pathlib.Path | str:
    """Parse `--root` as a Path, preserving an empty or blank string for `cmd_changelog`."""
    return value if not value.strip() else pathlib.Path(value)


def cmd_changelog(
    args: argparse.Namespace,
    root: pathlib.Path = REPO,
    env: dict[str, str] | None = None,
) -> int:
    arg_root = cast("pathlib.Path | str | None", getattr(args, "root", None))
    if isinstance(arg_root, str) and not arg_root.strip():
        raise HarnessError("--root is empty")
    target_root = pathlib.Path(arg_root) if arg_root is not None else root
    if not target_root.is_dir():
        raise HarnessError(f"{target_root}: not a directory")
    check_base = cast("str | None", getattr(args, "check", None))
    if check_base is not None:
        return check(target_root, check_base, env)
    heading = cast("str | None", getattr(args, "heading", None))
    apply = bool(getattr(args, "apply", False))
    return outcome(args, write(target_root, apply=apply, env=env, heading=heading))


def register(sub: fmt.Subcommands) -> None:
    p = sub.add_parser(
        "changelog",
        help="join the fragments of changelog.d/ into CHANGELOG.md, or check that a branch adds one",
        description="Print the unreleased block that the fragments of changelog.d/ make, newest "
        "first (grouped by section when section suffixes are present), and exit 1 when there is "
        "one. --apply puts the block into CHANGELOG.md and deletes the fragments. --check BASE "
        "exits 1 when the branch changes code since BASE, adds no fragment, and carries no "
        "Changelog: none trailer.",
    )
    p.add_argument(
        "--root",
        type=_root_arg,
        metavar="DIR",
        default=None,
        help="repository root (default: the harness repository)",
    )
    p.add_argument(
        "--heading",
        metavar="TEXT",
        default=None,
        help=f"section heading in CHANGELOG.md (default: {HEADING}, or an existing ## [Unreleased] heading)",
    )
    modes = p.add_mutually_exclusive_group()
    modes.add_argument(
        "--apply", action="store_true", help="write the block into CHANGELOG.md and delete the fragments"
    )
    modes.add_argument(
        "--check",
        metavar="BASE",
        help="exit 1 when the branch changes code since BASE and adds no fragment or Changelog: none trailer",
    )
    p.set_defaults(run=cmd_changelog)


_T = TypeVar("_T")


def selftest() -> tuple[int, int]:
    """The cases of the fragments, the join, the insertion and the check: (number of cases, number
    wrong)."""
    total = wrong = 0

    def check_(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  changelog: {label}")

    def raises(f: Callable[[], object]) -> str | None:
        """The message of the HarnessError that `f()` raises, or None."""
        try:
            quiet(f)
        except HarnessError as e:
            return str(e)
        return None

    def quiet(f: Callable[[], _T]) -> tuple[_T, str]:
        """`f()` and what it prints."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = f()
        return result, out.getvalue()

    # The join and the insertion, without a repository.
    check_(
        join(["- **A.** a.\n", "- **B.** b.\n"]) == "- **A.** a.\n\n- **B.** b.\n",
        "two fragments join with one blank line between them",
    )
    old = "# Changelog\n\n## Unreleased\n\n- **Old.** old.\n\n## 1.0\n\n- **First.** first.\n"
    check_(
        insert(old, "- **B.** b.\n\n- **A.** a.\n")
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

    # The order, without a repository.
    a, b, c = (pathlib.Path(f"changelog.d/{n}.md") for n in "abc")
    check_(
        newest_first([(a, 100), (b, 200), (c, None)]) == [c, b, a],
        "the order: a fragment no commit holds first, then the newest",
    )
    check_(newest_first([(b, 100), (a, 100)]) == [a, b], "fragments of the same date go by file name")
    check_(newest_first([(b, None), (a, None)]) == [a, b], "fragments no commit holds go by file name")

    # The path classification, without a repository.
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

    # The verb on scratch repositories: a fixed identity and dates, no configuration of the caller,
    # and no GIT_* variable, which would send the commands to the caller's repository.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_AUTHOR_NAME="changelog",
        GIT_AUTHOR_EMAIL="changelog@example.org",
        GIT_COMMITTER_NAME="changelog",
        GIT_COMMITTER_EMAIL="changelog@example.org",
    )
    with tempfile.TemporaryDirectory(prefix="harness-changelog-") as tmp:
        # git looks for a repository only below the scratch directory.
        env["GIT_CEILING_DIRECTORIES"] = tmp
        counter = iter(range(1000))

        def repo(changelog: str = old) -> pathlib.Path:
            root = pathlib.Path(tmp) / f"r{next(counter)}"
            (root / DIRECTORY).mkdir(parents=True)
            (root / DIRECTORY / "README.md").write_text("How to write a fragment.\n")
            (root / "CHANGELOG.md").write_text(changelog)
            git(root, ["init", "-q", "-b", "main"], env)
            commit(root, "2025-12-01", "base")
            return root

        def commit(root: pathlib.Path, day: str, message: str, *paths: str) -> int:
            git(root, ["add", *(paths or ["."])], env)
            dated = dict(env, GIT_AUTHOR_DATE=f"{day}T12:00:00Z", GIT_COMMITTER_DATE=f"{day}T12:00:00Z")
            return git(root, ["commit", "-q", "-m", message], dated).returncode

        def fragment(
            root: pathlib.Path, name: str, text: str | bytes, day: str | None = None
        ) -> pathlib.Path:
            path = root / DIRECTORY / name
            path.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)
            if day:
                commit(root, day, name, str(path.relative_to(root)))
            return path

        def state(root: pathlib.Path) -> list[tuple[str, bytes]]:
            return sorted(
                (str(p.relative_to(root)), p.read_bytes())
                for p in root.rglob("*")
                if p.is_file() and ".git" not in p.relative_to(root).parts
            )

        def unsafe_outputs() -> None:
            # Unsafe output entries stop both modes, leaving the entry and input fragment alone.
            other = pathlib.Path(tmp) / "other.md"
            other.write_text("# Another document\n")
            missing = other.with_name("missing.md")
            for link_to in (other, missing, None):
                root = repo()
                output = root / "CHANGELOG.md"
                output.unlink()
                if link_to is None:
                    output.mkdir()
                else:
                    output.symlink_to(link_to)
                pending = fragment(root, "pending.md", "- A pending entry.\n")
                for apply in (False, True):
                    message = raises(lambda: write(root, apply=apply, env=env))
                    check_(
                        message == "CHANGELOG.md: not a regular file"
                        and (output.is_dir() if link_to is None else output.readlink() == link_to)
                        and pending.read_text() == "- A pending entry.\n"
                        and other.read_text() == "# Another document\n"
                        and not missing.exists(),
                        f"unsafe CHANGELOG.md ({link_to}, apply={apply}) is refused without changes",
                    )

        root = repo()
        before = state(root)
        runs = [quiet(lambda: write(root, apply=apply, env=env)) for apply in (False, True)]
        check_(
            plan(root, env) == ([], "") and runs == [(0, "no fragments\n")] * 2 and state(root) == before,
            f"with no fragment, the dry run and --apply print 'no fragments' and change nothing -> {runs}",
        )

        root = repo()
        (root / "CHANGELOG.md").chmod(0o640)  # test fixture
        fa = fragment(root, "a.md", "- **A.** a.\n", "2026-01-01")
        fb = fragment(root, "b.md", "- **B.** b.\n", "2026-01-02")
        fc = fragment(root, "c.md", "- **C.** c.")
        (root / DIRECTORY / "notes.txt").write_text("not a fragment\n")
        (root / DIRECTORY / "sub").mkdir()
        (root / DIRECTORY / "sub" / "d.md").write_text("- **D.** d.\n")
        (root / DIRECTORY / "dir.md").mkdir()
        ordered, block = plan(root, env)
        check_(
            ordered == [fc, fb, fa] and block == "- **C.** c.\n\n- **B.** b.\n\n- **A.** a.\n",
            f"the block: the uncommitted fragment first, then the newest, a final newline added -> {block!r}",
        )
        before = state(root)
        dry = quiet(lambda: write(root, apply=False, env=env))
        check_(
            dry == (3, f"## Unreleased\n\n{block}") and state(root) == before,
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
            == "# Changelog\n\n## Unreleased\n\n- **C.** c.\n\n- **B.** b.\n\n- **A.** a.\n\n- **Old.** old.\n\n"
            "## 1.0\n\n- **First.** first.\n",
            "--apply writes the block at the top of ## Unreleased",
        )
        check_(plan(root, env) == ([], ""), "after --apply, no fragment is left")
        check_(fsutil.mode_of(root / "CHANGELOG.md") == 0o640, "--apply preserves changelog permissions")

        def check_symlink(*, linked_directory: bool) -> None:
            root = repo()
            directory = root / DIRECTORY
            outside = pathlib.Path(tmp) / f"{root.name}-outside"
            outside.mkdir()
            sample = outside / "sample.md"
            sample.write_text("- **Sample.** Test data.\n")
            if linked_directory:
                shutil.rmtree(directory)
                link, destination = directory, outside
            else:
                link, destination = directory / sample.name, sample
                fragment(root, "a.md", "- **A.** a.\n")
            link.symlink_to(destination, target_is_directory=linked_directory)
            messages = [raises(lambda: write(root, apply=apply, env=env)) for apply in (False, True)]
            check_(
                all(m and m.startswith(f"{link.relative_to(root)}: ") for m in messages)
                and (root / "CHANGELOG.md").read_text() == old
                and link.is_symlink()
                and sample.read_text() == "- **Sample.** Test data.\n"
                and (linked_directory or (directory / "a.md").is_file()),
                f"a symlink at {link.relative_to(root)} stops both modes without changing files",
            )

        check_symlink(linked_directory=False)
        check_symlink(linked_directory=True)

        replaced_root = repo()
        original = fragment(replaced_root, "entry.md", "- Original.\n")
        moved = replaced_root / "original-fragments"
        original_insert = insert

        def replace_directory(changelog: str, block: str, heading: str | None = None) -> str:
            original.parent.rename(moved)
            original.parent.mkdir()
            original.write_text("- Replacement.\n")
            return original_insert(changelog, block, heading)

        with mock.patch(f"{__name__}.insert", side_effect=replace_directory):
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
            root = repo()
            good = fragment(root, "a.md", "- **A.** a.\n", "2026-01-01")
            fragment(root, "bad.md", text)
            before = state(root)
            messages = [raises(lambda: write(root, apply=apply, env=env)) for apply in (False, True)]
            check_(
                all(m and m.startswith("changelog.d/bad.md: ") for m in messages)
                and state(root) == before
                and good.exists(),
                f"{label} stops the dry run and --apply, named, and nothing changes -> {messages}",
            )

        root = repo()
        (root / "CHANGELOG.md").unlink()
        fragment(root, "a.md", "- **A.** a.\n")
        check_(
            raises(lambda: write(root, apply=True, env=env)) == "CHANGELOG.md: no such file"
            and (root / DIRECTORY / "a.md").exists(),
            "--apply without CHANGELOG.md stops and keeps the fragment",
        )

        unsafe_outputs()

        root = pathlib.Path(tmp) / "not-a-repository"
        (root / DIRECTORY).mkdir(parents=True)
        fragment(root, "a.md", "- **A.** a.\n")
        check_(
            (raises(lambda: plan(root, env)) or "").startswith("git log: "),
            "outside a repository, the date of a fragment cannot be read, and the verb stops",
        )

        # --check on branches of one repository.
        root = repo()
        git(root, ["switch", "-q", "-c", "code"], env)
        (root / "lib").mkdir()
        (root / "lib" / "x.py").write_text("x\n")
        commit(root, "2026-01-03", "code", "lib/x.py")
        status, out = quiet(lambda: check(root, "main", env))
        check_(
            status == 1 and out.startswith("lib/x.py changes"),
            f"--check: code without a fragment exits 1 and names the path -> {status}, {out!r}",
        )
        fragment(root, "topic.md", "- **T.** t.\n", "2026-01-04")
        check_(
            quiet(lambda: check(root, "main", env))[0] == 0, "--check: code with an added fragment exits 0"
        )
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
        before = state(root)
        message = raises(lambda: check(root, "--output=written", env)) or ""
        check_(
            message.startswith("git diff --output=written...HEAD: ") and state(root) == before,
            f"--check: a BASE that starts with - is no option of git diff -> {message!r}",
        )
        git(root, ["switch", "-q", "-c", "docs", "main"], env)
        (root / "docs").mkdir()
        (root / "docs" / "x.md").write_text("x\n")
        commit(root, "2026-01-05", "docs", "docs/x.md")
        check_(quiet(lambda: check(root, "main", env))[0] == 0, "--check: docs only exits 0")
        check_(
            (raises(lambda: check(root, "no-such-ref", env)) or "").startswith(
                "git diff no-such-ref...HEAD: "
            ),
            "--check: a base that git cannot resolve stops",
        )

        # CLI flags: --root and --heading.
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

        # Package unreleased heading matching in insert() / write().
        pkg_cl = (
            "# Release Notes\n\n## [Unreleased] — targeting 0.2.0\n\n## [0.1.0] — 2026-01-01\n\n* First.\n"
        )
        want_pkg_cl = (
            "# Release Notes\n\n## [Unreleased] — targeting 0.2.0\n\n"
            "- **A.** a.\n\n## [0.1.0] — 2026-01-01\n\n* First.\n"
        )
        check_(
            insert(pkg_cl, "- **A.** a.\n") == want_pkg_cl,
            "insert matches ## [Unreleased] — targeting X.Y.Z without explicit --heading",
        )
        bracket_cl = "# Release Notes\n\n## [Unreleased]\n\n## [0.1.0]\n\n* First.\n"
        check_(
            insert(bracket_cl, "- **A.** a.\n")
            == "# Release Notes\n\n## [Unreleased]\n\n- **A.** a.\n\n## [0.1.0]\n\n* First.\n",
            "insert matches ## [Unreleased] without explicit --heading",
        )

        # --heading explicit override and invalid --root / --heading errors.
        custom_root = repo("# Changelog\n\n## Unreleased\n\n## Next\n\n- Old.\n")
        fragment(custom_root, "x.md", "- New.\n", "2026-02-01")
        ns_custom = argparse.Namespace(check=None, apply=True, root=custom_root, heading="## Next")
        try:
            rc_custom, _ = quiet(lambda: cmd_changelog(ns_custom, repo(), env))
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
                        check=None, apply=False, root=pathlib.Path(tmp) / "missing", heading=None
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
                lambda: insert_sectioned(
                    "# Changelog\n\nNext\n", [("### Bug Fixes", "* A.\n")], heading="Next"
                )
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
        check_(
            getattr(parsed_dot_root, "root", None) == pathlib.Path(),
            "register accepts --root . as Path()",
        )

        # Sectioned fragment assembly: heading order, newest-first within sections, validation.
        sec_root = repo(pkg_cl)
        (sec_root / "Project.toml").write_text('name = "Fixture"\nversion = "0.1.0"\n')
        commit(sec_root, "2026-01-01", "project", "Project.toml")
        fragment(sec_root, "old-fix.fix.md", "* Old fix.\n", "2026-02-01")
        fragment(sec_root, "new-fix.fix.md", "* New fix.\n", "2026-02-03")
        fragment(sec_root, "break.breaking.md", "* Breaking change.\n", "2026-02-02")
        fragment(sec_root, "feat.feature.md", "* New feature.\n", "2026-02-02")
        fragment(sec_root, "chg.changed.md", "* Changed item.\n", "2026-02-02")
        before_sec = state(sec_root)
        rc_sec, dry_sec = quiet(
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=False, root=sec_root, heading=None), root, env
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
            and state(sec_root) == before_sec,
            f"sectioned dry run orders Breaking Changes < New Features < Bug Fixes < Changed -> {dry_sec!r}",
        )
        rc_apply, _ = quiet(
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=True, root=sec_root, heading=None), root, env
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

        # Normalisation to ### Fixes and merging into existing subsections without duplicates.
        gi_cl = (
            "# Release Notes\n\n## [Unreleased]\n\n"
            "### Breaking Changes\n\n* Old breaking.\n\n"
            "### Fixes\n\n* Old fix.\n\n"
            "## [0.21.2]\n\n### Fixes\n\n* Earlier.\n"
        )
        gi_root = repo(gi_cl)
        (gi_root / "Project.toml").write_text('name = "Fixture"\nversion = "0.21.2"\n')
        commit(gi_root, "2026-01-01", "project", "Project.toml")
        fragment(gi_root, "b.breaking.md", "* New breaking.\n", "2026-02-01")
        fragment(gi_root, "f.feature.md", "* New feature.\n", "2026-02-01")
        fragment(gi_root, "x.fix.md", "* New fix.\n", "2026-02-01")
        quiet(
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=True, root=gi_root, heading=None), root, env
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

        # Empty ## [Unreleased] still normalises .fix.md to ### Fixes when older releases use ### Fixes.
        gi_empty_cl = "# Release Notes\n\n## [Unreleased]\n\n## [0.1.0]\n\n### Fixes\n\n* Earlier.\n"
        gi_empty_root = repo(gi_empty_cl)
        fragment(gi_empty_root, "x.fix.md", "* Fix.\n", "2026-02-01")
        _, dry_gi_empty = quiet(
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=False, root=gi_empty_root, heading=None), root, env
            )
        )
        check_(
            "### Fixes\n\n* Fix.\n" in dry_gi_empty and "### Bug Fixes" not in dry_gi_empty,
            f"empty ## [Unreleased] inherits ### Fixes from existing CHANGELOG.md -> {dry_gi_empty!r}",
        )

        # Target section's ### Fixes takes precedence over ### Bug Fixes in an older release.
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

        # Appending a new subsection after a file with no trailing newline keeps a blank line.
        no_eof_nl = "# Changelog\n\n## [Unreleased]\n\n### Breaking Changes\n\n* Old."
        check_(
            insert_sectioned(no_eof_nl, [("### New Features", "* New.\n")])
            == "# Changelog\n\n## [Unreleased]\n\n### Breaking Changes\n\n* Old.\n\n"
            "### New Features\n\n* New.\n",
            "insert_sectioned keeps a blank line after a prior subsection lacking a trailing newline",
        )

        # Preamble intro prose stays above newly inserted subsections (with or without existing subsections).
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

        # Canonical subsections are placed before unknown subsections (e.g. ### Documentation).
        unknown_sub_cl = "# Changelog\n\n## [Unreleased]\n\n### Documentation\n\n* Docs.\n"
        check_(
            insert_sectioned(unknown_sub_cl, [("### Bug Fixes", "* Fix.\n")])
            == "# Changelog\n\n## [Unreleased]\n\n### Bug Fixes\n\n* Fix.\n\n"
            "### Documentation\n\n* Docs.\n",
            "insert_sectioned places canonical subsections before unknown subsections",
        )

        # CRLF in CHANGELOG.md is refused without modifying any file.
        crlf_root = repo(pkg_cl)
        (crlf_root / "CHANGELOG.md").write_bytes(
            b"# Changelog\r\n\r\n## [Unreleased]\r\n\r\n## [0.1.0]\r\n\r\n* Old.\r\n"
        )
        fragment(crlf_root, "a.fix.md", "* Fix.\n")
        before_crlf = state(crlf_root)
        msg_crlf = raises(
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=True, root=crlf_root, heading=None), root, env
            )
        )
        check_(
            msg_crlf == "CHANGELOG.md: holds a carriage return" and state(crlf_root) == before_crlf,
            f"CRLF in CHANGELOG.md raises HarnessError and writes nothing -> {msg_crlf!r}",
        )

        # Unreadable CHANGELOG.md fails closed with HarnessError and leaves files intact.
        def unreadable_error(path: pathlib.Path, fn: Callable[[], object]) -> str | None:
            path.chmod(0o000)  # not private: test fixture
            try:
                return raises(fn)
            finally:
                path.chmod(0o644)

        unreadable_cl_root = repo(pkg_cl)
        cl_unreadable = unreadable_cl_root / "CHANGELOG.md"
        orig_cl_bytes = cl_unreadable.read_bytes()
        unreadable_frag = fragment(unreadable_cl_root, "a.fix.md", "* Fix.\n")
        msg_unreadable_dry = unreadable_error(
            cl_unreadable,
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=False, root=unreadable_cl_root, heading=None),
                root,
                env,
            ),
        )
        msg_unreadable_cl = unreadable_error(
            cl_unreadable,
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=True, root=unreadable_cl_root, heading=None),
                root,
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

        # Sectioned validation: empty, CR, non-UTF-8, malformed suffixes in package repos and mixed sets.
        for label, bad_name, bad_text in [
            ("empty sectioned fragment", "bad.fix.md", ""),
            ("CR in sectioned fragment", "bad.feature.md", "* X.\r\n"),
            ("non-UTF-8 sectioned fragment", "bad.breaking.md", b"* \xff\n"),
        ]:
            bad_root = repo(pkg_cl)
            fragment(bad_root, "ok.fix.md", "* Ok.\n", "2026-02-01")
            fragment(bad_root, bad_name, bad_text)
            before_bad = state(bad_root)
            msg = raises(
                lambda: cmd_changelog(
                    argparse.Namespace(check=None, apply=True, root=bad_root, heading=None), root, env
                )
            )
            check_(
                msg is not None and bad_name in msg and state(bad_root) == before_bad,
                f"{label} stops with HarnessError and writes nothing -> {msg!r}",
            )

        for bad_name in ("topic.md", "topic.typo.md", ".fix.md", " .fix.md"):
            pkg_bad = repo(pkg_cl)
            (pkg_bad / "Project.toml").write_text('name = "Fixture"\nversion = "0.1.0"\n')
            commit(pkg_bad, "2026-01-01", "project", "Project.toml")
            fragment(pkg_bad, bad_name, "* Entry.\n", "2026-02-01")
            msg = raises(
                lambda: cmd_changelog(
                    argparse.Namespace(check=None, apply=False, root=pkg_bad, heading=None), root, env
                )
            )
            check_(
                msg is not None and bad_name in msg,
                f"package repo rejects malformed fragment suffix {bad_name!r} -> {msg!r}",
            )

        # Corrupt, non-UTF-8, directory, and unreadable Project.toml fail closed with HarnessError.
        for label, proj_bytes in [
            ("corrupt Project.toml", b"name = [\n"),
            ("non-UTF-8 Project.toml", b'name = "\xff"\n'),
        ]:
            bad_proj = repo(pkg_cl)
            (bad_proj / "Project.toml").write_bytes(proj_bytes)
            fragment(bad_proj, "topic.md", "* Entry.\n")
            msg_proj = raises(
                lambda: cmd_changelog(
                    argparse.Namespace(check=None, apply=False, root=bad_proj, heading=None), root, env
                )
            )
            check_(
                msg_proj is not None and msg_proj.startswith("Project.toml: "),
                f"{label} raises HarnessError -> {msg_proj!r}",
            )
        dir_proj = repo(pkg_cl)
        (dir_proj / "Project.toml").mkdir()
        fragment(dir_proj, "topic.md", "* Entry.\n")
        msg_dir_proj = raises(
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=False, root=dir_proj, heading=None), root, env
            )
        )
        check_(
            msg_dir_proj == "Project.toml: not a regular file",
            f"directory Project.toml raises HarnessError -> {msg_dir_proj!r}",
        )
        unreadable_proj = repo(pkg_cl)
        pt_unreadable = unreadable_proj / "Project.toml"
        pt_unreadable.write_text('name = "Fixture"\nversion = "0.1.0"\n')
        fragment(unreadable_proj, "topic.md", "* Entry.\n")
        pt_unreadable.chmod(0o000)  # not private: test fixture
        try:
            msg_unreadable = raises(
                lambda: cmd_changelog(
                    argparse.Namespace(check=None, apply=False, root=unreadable_proj, heading=None),
                    root,
                    env,
                )
            )
        finally:
            pt_unreadable.chmod(0o644)
        check_(
            msg_unreadable is not None and msg_unreadable.startswith("Project.toml: "),
            f"unreadable Project.toml raises HarnessError -> {msg_unreadable!r}",
        )

        mixed_root = repo(old)
        fragment(mixed_root, "a.fix.md", "* Fix.\n", "2026-02-01")
        fragment(mixed_root, "b.md", "* Flat.\n", "2026-02-01")
        msg_mixed = raises(
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=False, root=mixed_root, heading=None), root, env
            )
        )
        check_(
            msg_mixed is not None and "b.md" in msg_mixed,
            f"mixed sectioned and unsectioned fragments raise HarnessError -> {msg_mixed!r}",
        )

        # Flat repo accepts versioned filenames with dots (like ci-ast-grep-0.51.2.md).
        flat_dots = repo(old)
        fragment(flat_dots, "ci-ast-grep-0.51.2.md", "- **Bump.** bump.\n", "2026-02-01")
        _, dry_dots = quiet(
            lambda: cmd_changelog(
                argparse.Namespace(check=None, apply=False, root=flat_dots, heading=None), root, env
            )
        )
        check_(
            dry_dots == "## Unreleased\n\n- **Bump.** bump.\n",
            f"flat repo accepts dotted fragment filename -> {dry_dots!r}",
        )

        # --check BASE: Changelog: none trailer support.
        tr_root = repo()
        git(tr_root, ["switch", "-q", "-c", "trailer-none"], env)
        (tr_root / "lib").mkdir()
        (tr_root / "lib" / "x.py").write_text("x = 1\n")
        commit(tr_root, "2026-02-01", "Refactor x\n\nChangelog: none", "lib/x.py")
        check_(
            quiet(lambda: check(tr_root, "main", env))[0] == 0,
            "--check: code change with Changelog: none trailer exits 0",
        )
        # Fallback repo has an unrecorded code change, so passing proves --root took effect.
        failing_fallback = repo()
        git(failing_fallback, ["switch", "-q", "-c", "fail"], env)
        (failing_fallback / "lib").mkdir()
        (failing_fallback / "lib" / "x.py").write_text("x = 1\n")
        commit(failing_fallback, "2026-02-01", "code", "lib/x.py")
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
        commit(tr_root, "2026-02-02", "First\n\nChangelog: None", "lib/y.py")
        (tr_root / "lib" / "y.py").write_text("y = 2\n")
        commit(tr_root, "2026-02-03", "Second commit without trailer", "lib/y.py")
        check_(
            quiet(lambda: check(tr_root, "main", env))[0] == 0,
            "--check: case-insensitive Changelog: None on any commit in BASE..HEAD exits 0",
        )

        git(tr_root, ["switch", "-q", "-c", "trailer-body", "main"], env)
        (tr_root / "lib").mkdir(exist_ok=True)
        (tr_root / "lib" / "z.py").write_text("z = 1\n")
        commit(tr_root, "2026-02-04", "Refactor z\n\nChangelog: none needed\nMore text.", "lib/z.py")
        check_(
            quiet(lambda: check(tr_root, "main", env))[0] == 1,
            "--check: non-trailer text 'Changelog: none needed' exits 1",
        )

        git(tr_root, ["switch", "-q", "-c", "trailer-extra-words", "main"], env)
        (tr_root / "lib").mkdir(exist_ok=True)
        (tr_root / "lib" / "z2.py").write_text("z2 = 1\n")
        commit(tr_root, "2026-02-04", "Refactor z2\n\nChangelog: none needed", "lib/z2.py")
        check_(
            quiet(lambda: check(tr_root, "main", env))[0] == 1,
            "--check: real trailer 'Changelog: none needed' exits 1",
        )

        # Non-UTF-8 bytes in a trailer value do not crash check().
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

        # Direct has_none_trailer with a leading '-' ref does not act as a git log option.
        before_tr = state(tr_root)
        msg_dash = raises(lambda: has_none_trailer(tr_root, "--output=written", env)) or ""
        check_(
            msg_dash.startswith("git log --output=written..HEAD: ") and state(tr_root) == before_tr,
            f"has_none_trailer: a BASE starting with - is no option of git log -> {msg_dash!r}",
        )

        # Hostile GIT_* diff/pathspec env vars are cleared by git().
        hostile_env = dict(
            env,
            GIT_DIFF_OPTS="--unified=3",
            GIT_EXTERNAL_DIFF="/usr/bin/false",
            GIT_ICASE_PATHSPECS="1",
            GIT_GLOB_PATHSPECS="1",
        )
        env_lines = set(
            git(tr_root, ["-c", "alias.envcheck=!env", "envcheck"], hostile_env).stdout.splitlines()
        )
        leaked = [key for key in _GIT_ENV_CLEAR if any(line.startswith(f"{key}=") for line in env_lines)]
        check_(
            leaked == [] and quiet(lambda: check(tr_root, "main", hostile_env))[0] == 1,
            f"git() clears GIT_DIFF_OPTS/GIT_EXTERNAL_DIFF/GIT_*_PATHSPECS -> leaked={leaked}",
        )

        # log.showSignature=true does not spoof a Changelog: none trailer.
        sig_root = repo()
        fake_gpg = pathlib.Path(tmp) / "fakegpg"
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

        # A Changelog: none trailer on main (outside BASE..HEAD) does not pass the topic branch.
        git(tr_root, ["switch", "-q", "main"], env)
        (tr_root / "README.md").write_text("main commit\n")
        commit(tr_root, "2026-02-05", "Main commit\n\nChangelog: none", "README.md")
        git(tr_root, ["switch", "-q", "-c", "no-trailer-after-main", "main"], env)
        (tr_root / "lib").mkdir(exist_ok=True)
        (tr_root / "lib" / "w.py").write_text("w = 1\n")
        commit(tr_root, "2026-02-06", "Code without trailer", "lib/w.py")
        check_(
            quiet(lambda: check(tr_root, "main", env))[0] == 1,
            "--check: Changelog: none on BASE (outside BASE..HEAD) does not pass the branch",
        )
    return total, wrong
