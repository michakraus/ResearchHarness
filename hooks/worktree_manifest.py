"""Seed a Julia worktree with the compatible manifest from its main checkout."""

import contextlib
import os
import re
import stat
import sys
from collections.abc import Generator
from pathlib import Path
from typing import BinaryIO, TypedDict, cast


class Project(TypedDict, total=False):
    deps: dict[str, object]
    compat: dict[str, object]


class Manifest(TypedDict, total=False):
    manifest_format: object
    deps: dict[str, list[dict[str, str]]]


MINOR = 2
PATCH = 3
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


@contextlib.contextmanager
def directory(path: str | Path, parent: int | None = None) -> Generator[int]:
    fd = os.open(path, DIRECTORY, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def regular(parent: int, name: str) -> BinaryIO:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise OSError(f"{name} is not a regular file")
    return os.fdopen(fd, "rb")


def copy_manifest(repo: Path, path: Path) -> None:
    """Seed only an absent manifest, without following links or reopening the checked bytes."""
    try:
        import tomllib  # noqa: PLC0415 -- older Python still creates the worktree
    except ImportError:
        print("worktree hook: no Manifest.toml copied: this Python has no tomllib", file=sys.stderr)
        return
    try:
        try:
            with directory(repo) as repo_fd, regular(repo_fd, "Manifest.toml") as source:
                content = source.read()
        except FileNotFoundError:
            return
        with directory(path.parent) as root_fd, directory(path.name, root_fd) as tree_fd:
            with contextlib.suppress(FileNotFoundError):
                os.stat("Manifest.toml", dir_fd=tree_fd, follow_symlinks=False)
                return
            with regular(tree_fd, "Project.toml") as f:
                project = cast("Project", tomllib.load(f))
            manifest = cast("Manifest", tomllib.loads(content.decode("utf-8")))
            why = manifest_fits(project, manifest)
            if why:
                print(
                    f"worktree hook: no Manifest.toml copied, because {why}; "
                    "run `Pkg.instantiate()` in the worktree",
                    file=sys.stderr,
                )
                return
            # O_EXCL also protects against an entry created after the check.
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            with (
                contextlib.suppress(FileExistsError),
                os.fdopen(os.open("Manifest.toml", flags, 0o600, dir_fd=tree_fd), "wb") as output,
            ):
                _ = output.write(content)
    except (OSError, ValueError) as err:
        print(f"worktree hook: no Manifest.toml copied: {err}", file=sys.stderr)


def manifest_fits(project: Project, manifest: Manifest) -> str | None:
    """None when `manifest` fits `project`, else the reason it does not.

    It fits when it is of format 2, holds every package of the project's `[deps]`, and the
    version of each lies inside that package's `[compat]` entry. A package with no version, a
    standard library, has nothing to compare. The test reads the names and the versions, not
    Pkg's `project_hash`: Pkg computes that hash with an internal function whose input changes
    between Pkg versions, so a hash computed here would disagree with a manifest that fits.
    """
    if not str(manifest.get("manifest_format", "")).startswith("2."):
        return "the manifest is not of format 2"
    entries = manifest.get("deps", {})
    compat = project.get("compat", {})
    for name in sorted(project.get("deps", {})):
        if name not in entries:
            return f"the manifest has no entry for {name}"
        version = entries[name][0].get("version") if entries[name] else None
        if version is None or name not in compat:
            continue
        ranges = compat_ranges(compat[name])
        if ranges is None:
            return f"the [compat] entry {name} = {compat[name]!r} is not one this hook reads"
        v = parse_version(version.split("-")[0].split("+")[0])
        if v is None or not any(lo <= v < hi for lo, hi in ranges):
            return f"the manifest holds {name} {version}, outside [compat] {name} = {compat[name]!r}"
    return None


INFINITY = (float("inf"),) * 3


def parse_version(text: str) -> tuple[int, ...] | None:
    """`1`, `1.2` or `1.2.3` as a tuple of one to three integers, or None."""
    parts = text.strip().split(".")
    if not 1 <= len(parts) <= PATCH or not all(p.isascii() and p.isdigit() for p in parts):
        return None
    return tuple(int(p) for p in parts)


def pad(v: tuple[int, ...]) -> tuple[int, ...]:
    return v + (0,) * (3 - len(v))


def bump(v: tuple[int, ...], depth: int) -> tuple[int, ...]:
    """The version after every version that agrees with `v` in its first `depth` parts."""
    v = pad(v)
    return v[: depth - 1] + (v[depth - 1] + 1,) + (0,) * (3 - depth)


VersionRange = tuple[tuple[int, ...], tuple[float, ...]]


def compat_ranges(spec: object) -> list[VersionRange] | None:
    """The `[compat]` entry `spec` as half-open version ranges [lo, hi), as Pkg reads it, or None.

    Caret (the default) and tilde specifiers, `=`, `>=`/`≥`, `<`, and hyphen ranges, separated by
    commas, which make a union."""
    ranges: list[VersionRange] = []
    for part in str(spec).split(","):
        term = part.strip()
        if " - " in term:
            a, b = (parse_version(x) for x in term.split(" - ", 1))
            if a is None or b is None:
                return None
            ranges.append((pad(a), bump(b, len(b))))
            continue
        m = re.fullmatch(r"(\^|~|=|>=|≥|<)?\s*(.+)", term)
        if m is None:
            return None
        op, v = m.group(1) or "^", parse_version(m.group(2))
        if v is None:
            return None
        n = len(v)
        if op == "^":
            depth = 1 if v[0] != 0 or n == 1 else MINOR if v[1] != 0 or n == MINOR else PATCH
            ranges.append((pad(v), bump(v, depth)))
        elif op == "~":
            depth = 1 if n == 1 else PATCH if n == PATCH and v[0] == v[1] == 0 else MINOR
            ranges.append((pad(v), bump(v, depth)))
        elif op == "=":
            ranges.append((pad(v), bump(v, n)))
        elif op in (">=", "≥"):
            ranges.append((pad(v), INFINITY))
        else:
            ranges.append(((0, 0, 0), pad(v)))
    return ranges


if __name__ == "__main__":
    copy_manifest(Path(sys.argv[1]), Path(sys.argv[2]))
