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
import os
import pathlib
import re
import shutil
import stat
import subprocess
import tomllib
from collections.abc import Generator
from typing import cast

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
