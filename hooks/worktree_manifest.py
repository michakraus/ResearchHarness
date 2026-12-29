"""Seed a Julia worktree with the compatible manifest from its main checkout."""

import contextlib
import os
import re
import stat
import sys
import tomllib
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
    except (OSError, ValueError, TypeError, AttributeError) as err:
        print(f"worktree hook: no Manifest.toml copied: {err}", file=sys.stderr)


def _dep_entry(
    entries: dict[object, object], name: str, expected_uuid: object
) -> tuple[dict[object, object] | None, str | None]:
    """Return `(entry, None)` for dependency `name` in `entries`, or `(None, reason)` if missing,
    malformed, or mismatched on UUID."""
    if name not in entries:
        return None, f"the manifest has no entry for {name}"
    raw_records = entries[name]
    if not isinstance(raw_records, list) or not raw_records:
        return None, f"the manifest entry for {name} is malformed"
    record_list = cast("list[object]", raw_records)
    records = [cast("dict[object, object]", r) for r in record_list if isinstance(r, dict)]
    if len(records) != len(record_list):
        return None, f"the manifest entry for {name} is malformed"
    if isinstance(expected_uuid, str):
        expected_lower = expected_uuid.lower()
        by_uuid = [r for r in records if isinstance(u := r.get("uuid"), str) and u.lower() == expected_lower]
        if by_uuid:
            return by_uuid[0], None
        if any(isinstance(r.get("uuid"), str) for r in records):
            return None, f"the manifest entry for {name} does not match UUID {expected_uuid}"
    return records[0], None


def _check_dep(entry: dict[object, object], name: str, compat: dict[object, object]) -> str | None:
    """None when `entry`'s version fits `compat[name]`, else the reason it does not."""
    version = entry.get("version")
    if version is None:
        return None
    if not isinstance(version, str):
        return f"the manifest version for {name} is not a string"
    if name not in compat:
        return None
    spec = compat[name]
    ranges = compat_ranges(spec) if isinstance(spec, str) else None
    if ranges is None:
        return f"the [compat] entry {name} = {spec!r} is not one this hook reads"
    v = parse_version(version.split("-")[0].split("+")[0])
    if v is None or not any(lo <= v < hi for lo, hi in ranges):
        return f"the manifest holds {name} {version}, outside [compat] {name} = {spec!r}"
    return None


def manifest_fits(project: object, manifest: object) -> str | None:
    """None when `manifest` fits `project`, else the reason it does not.

    It fits when it is of format 2, holds every package of the project's `[deps]` with a matching
    UUID (case-insensitively) when both project and manifest entries carry string UUIDs, and the
    version of each lies inside that package's `[compat]` entry. A package with no version, a
    standard library, has nothing to compare. The test reads the names, UUIDs and versions, not
    Pkg's `project_hash`: Pkg computes that hash with an internal function whose input changes
    between Pkg versions, so a hash computed here would disagree with a manifest that fits.
    """
    if not isinstance(project, dict) or not isinstance(manifest, dict):
        return "the project or manifest is not a TOML table"
    project_table = cast("dict[object, object]", project)
    manifest_table = cast("dict[object, object]", manifest)
    if not str(manifest_table.get("manifest_format", "")).startswith("2."):
        return "the manifest is not of format 2"
    raw_entries = manifest_table.get("deps", {})
    raw_deps = project_table.get("deps", {})
    raw_compat = project_table.get("compat", {})
    if (
        not isinstance(raw_entries, dict)
        or not isinstance(raw_deps, dict)
        or not isinstance(raw_compat, dict)
    ):
        return "the project or manifest [deps]/[compat] section is not a table"
    entries = cast("dict[object, object]", raw_entries)
    deps = cast("dict[object, object]", raw_deps)
    compat = cast("dict[object, object]", raw_compat)
    for name in sorted(k for k in deps if isinstance(k, str)):
        entry, why = _dep_entry(entries, name, deps[name])
        if why is None and entry is not None:
            why = _check_dep(entry, name, compat)
        if why is not None:
            return why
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
    if not isinstance(spec, str):
        return None
    ranges: list[VersionRange] = []
    for part in spec.split(","):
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
            ranges.append((pad(v), bump(v, PATCH)))
        elif op in (">=", "≥"):
            ranges.append((pad(v), INFINITY))
        else:
            ranges.append(((0, 0, 0), pad(v)))
    return ranges


if __name__ == "__main__":
    copy_manifest(Path(sys.argv[1]), Path(sys.argv[2]))
