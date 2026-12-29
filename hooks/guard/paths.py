"""Absolute paths as chains of names, so that a check follows a long chain of `cd` in linear time.

A `Place` is one absolute path: its parent `Place` and its last name. A step to a child or to the
parent costs the same at every depth, and a `Place` never changes, so a check can resolve an operand
from a working directory without copying it. Each `Place` keeps the first `HEAD` names of its path,
so a test against a root of the guard reads no more than those.

A step reads the file system only below a directory that exists, and only the path of that
directory and one name more. A path below a name that does not exist names no file, so the result
is the one that a read of the whole path gives.

Two modes of a walk: `real` resolves a symbolic link as `Path.resolve` does, and `..` then leaves
the resolved directory; `plain` keeps every name, and `..` drops the last name, as a lexical
normalisation does. Both record whether the path names a file. A third mode of a step, `link`,
reads a name without following it, for a path that is resolved already and for a `.git` of any
kind.

Every read of a path that a check of a shell command makes is a function of this module, and each
is memoised per process: `child` reads a (directory, name, mode) once and keeps one `Place` of it,
the anchor is one `Place`, `work_tree` asks a directory once whether it holds a `.git`, and
`through` resolves each of the last 1024 links once. The guard decides one payload per process, so
a payload reads each (directory, name, mode) at most once however many checks, readings and call
sites ask for it. Above the reads, `go` walks a (start `Place`, word, mode) once, and `place` an
absolute path text once in each mode, so a walk that every check and every reading asks for steps
once. `contents` reads the text of a file once per process, as the path list of a frontend, and
`regular_text` that of a regular file only, as the query file of a `gh api graphql` call.
`regular_prefix` reads the first `PREFIX` bytes of a regular file once per process, opened without
blocking, as a `.jl` script that a shell `julia` run names. `startup_text` reads a startup file of
a shell once per process, and tells a missing file from one that it cannot read. `entries` lists a
directory once per process, as the gate files of Kaimon, and `typed_entries` with whether each
entry is a directory,
as the path list expands a glob; `is_directory`, `names_file`, `identity` and `modified` ask a path
once per process, the last as the age of a Kaimon gate file, and `link_target` reads a link once
per process, as the PID namespace of the guard.
"""

import errno
import functools
import os
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal

type Mode = Literal["real", "plain"]
type Read = Literal["real", "plain", "link"]

# The names that each `Place` keeps from the start of its path.
HEAD = 64
# The most bytes of a file that `regular_prefix` reads.
PREFIX = 1024 * 1024


@dataclass(frozen=True, slots=True, eq=False)
class Place:
    """An absolute path: `up`, the path of its parent, or None for the anchor `/`; `name`, its last
    name, or the anchor; `size`, the number of its names with the anchor; `head`, its first `HEAD`
    names; `real`, its text when it names a file, or None; `found`, the longest path above it that
    names a file, or None when `real` is set."""

    up: Place | None
    name: str
    size: int
    head: tuple[str, ...]
    real: str | None
    found: Place | None

    @staticmethod
    def anchor(name: str = "/") -> Place:
        """The anchor of every path, which names a file: one `Place` for each anchor, so that every
        walk reads from the same `Place`s."""
        found = ANCHORS.get(name)
        if found is None:
            found = ANCHORS[name] = Place(None, name, 1, (name,), name, None)
        return found

    def existing(self) -> Place:
        """The longest path at or above this one that names a file."""
        return self if self.found is None else self.found

    def parent(self) -> Place:
        """The path one name up; the anchor is its own parent."""
        return self if self.up is None else self.up

    def joined(self, name: str) -> Place:
        """The child `name` of this path, read from no file."""
        head = self.head if len(self.head) >= HEAD else (*self.head, name)
        return Place(self, name, self.size + 1, head, None, self.existing())

    def child(self, name: str, mode: Read) -> Place:
        """The child `name` of this path, from the memo: one read of it in `mode`, when this path
        names a file, and one `Place`, for each (path, name, mode) of the process."""
        key = (self, name, mode)
        found = CHILDREN.get(key)
        if found is None:
            found = CHILDREN[key] = self.read(name, mode)
        return found

    def read(self, name: str, mode: Read) -> Place:
        """The child `name` of this path, after a read of it when this path names a file: `real`
        follows a symbolic link, `plain` reads what a link names, `link` reads the link itself."""
        joined = self.joined(name)
        if self.real is None:
            return joined
        path = Path(self.real, name)
        text = str(path)
        try:
            found = path.stat() if mode == "plain" else path.lstat()
        except OSError, ValueError:
            return joined
        if mode == "real" and stat.S_ISLNK(found.st_mode):
            return through(text)
        return Place(self, name, joined.size, joined.head, text, None)

    def go(self, path: str, mode: Mode) -> Place:
        """The path that `path` names from this one, from the memo: an absolute `path` starts at the
        anchor."""
        key = (self, path, mode)
        found = WALKS.get(key)
        if found is None:
            pure = PurePosixPath(path)
            found = place(path, mode) if pure.is_absolute() else self.walk(pure, mode)
            WALKS[key] = found
        return found

    def walk(self, pure: PurePosixPath, mode: Mode) -> Place:
        """The path that `pure` names from this one, one step for each name: an absolute `pure` starts
        at the anchor."""
        found = start(pure, mode) if pure.is_absolute() else self
        for name in pure.parts[1 if pure.is_absolute() else 0 :]:
            found = found.parent() if name == ".." else found.child(name, mode)
        return found

    def names(self) -> list[str]:
        """Every name of the path, the anchor first."""
        found: list[str] = []
        place: Place | None = self
        while place is not None:
            found.append(place.name)
            place = place.up
        return found[::-1]

    def text(self) -> str:
        """The path as text."""
        if self.real is not None:
            return self.real
        tail: list[str] = []
        place = self
        while place.real is None and place.up is not None:
            tail.append(place.name)
            place = place.up
        return str(PurePosixPath(place.text(), *tail[::-1]))

    def starts(self, root: tuple[str, ...]) -> bool:
        """True when the path is `root` or lies below it; `root` as the names of `PurePosixPath.parts`."""
        if self.size < len(root):
            return False
        return (self.head if len(root) <= len(self.head) else tuple(self.names()))[: len(root)] == root

    def below(self, root: tuple[str, ...]) -> bool:
        """True when the path lies strictly below `root`."""
        return self.size > len(root) and self.starts(root)

    def same(self, other: Place) -> bool:
        """True when both are one path: the same names, read from the last one up to a `Place` that
        both share, so that two deep paths that end in different names differ at once. Each name
        is one name of `PurePosixPath.parts`, and the text of a path is that of its names."""
        if self.size != other.size or self.head != other.head:
            return False
        one, two = self, other
        while one is not two:
            if one.name != two.name:
                return False
            if one.up is None or two.up is None:
                return one.up is two.up
            one, two = one.up, two.up
        return True


def start(path: PurePosixPath, mode: Mode) -> Place:
    """The anchor of an absolute path: `//` stays apart from `/` in `plain` mode, as a lexical
    normalisation keeps it, and is `/` once resolved."""
    return Place.anchor(path.anchor if mode == "plain" else "/")


@functools.lru_cache(maxsize=1024)
def through(link: str) -> Place:
    """The `Place` that the symbolic link `link` resolves to; a chain of `cd` that passes one link
    many times resolves it once."""
    try:
        resolved = str(Path(link).resolve())
    except OSError, ValueError:
        return settled(link)
    return settled(resolved)


def settled(path: str) -> Place:
    """The `Place` of a resolved absolute path, each name read from the memo without following a
    link."""
    pure = PurePosixPath(path)
    place = start(pure, "real")
    for name in pure.parts[1:]:
        place = place.child(name, "link")
    return place


def has_git(place: Place, mode: Read) -> bool:
    """True when the directory `place` holds a `.git`, read from the memo: of any kind in `link`
    mode, and one that names a file in `plain` mode."""
    return place.child(".git", mode).real is not None


def work_tree(place: Place, mode: Read) -> Place | None:
    """The nearest directory at or above `place` that holds a `.git`, or None; only a directory that
    exists can hold one. Each directory is asked once in each mode, and the answer of every
    directory that a climb passes is kept, so a later climb from below stops where this one went."""
    climbed: list[Place] = []
    found: Place | None = None
    current: Place | None = place.existing()
    while current is not None:
        if (current, mode) in TREES:
            found = TREES[current, mode]
            break
        climbed.append(current)
        if has_git(current, mode):
            found = current
            break
        current = current.up
    for each in climbed:
        TREES[each, mode] = found
    return found


# The memos of a process: the one `Place` of each anchor; the child that each (path, name, mode)
# reads; the work tree of each (directory, mode); the walk of each (start, word, mode). A `Place` is
# its own key, by identity, so a key names one path of one walk.
ANCHORS: dict[str, Place] = {}
CHILDREN: dict[tuple[Place, str, Read], Place] = {}
TREES: dict[tuple[Place, Read], Place | None] = {}
WALKS: dict[tuple[Place, str, Mode], Place] = {}


@functools.cache
def contents(path: str) -> str:
    """The text of the file `path`, read once per process; an `OSError` or a `UnicodeDecodeError`
    when it cannot be read as UTF-8."""
    try:
        return Path(path).read_text(encoding="utf-8")
    except UnicodeEncodeError as error:
        raise OSError(errno.EINVAL, error.reason, path) from None


def regular_text(path: str) -> str | None:
    """The text of the regular file `path` (`contents`), or None when the path names no regular
    file or the file cannot be read as UTF-8. A FIFO or a device is never read, so the read cannot
    block."""
    try:
        return contents(path) if Path(path).is_file() else None
    except OSError, ValueError:
        return None


@functools.cache
def regular_prefix(path: str) -> str:
    """The first PREFIX bytes of the regular file `path` as text, read once per process, or "" for
    a path that is missing, cannot be read or is no regular file. It opens without blocking and
    reads only a descriptor that is a regular file once open, so a FIFO returns at once."""
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    except OSError, ValueError:
        return ""
    try:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            return ""
        chunks: list[bytes] = []
        left = PREFIX
        while left > 0 and (chunk := os.read(handle, left)):
            chunks.append(chunk)
            left -= len(chunk)
        return b"".join(chunks).decode("utf-8", "replace")
    except OSError:
        return ""
    finally:
        os.close(handle)


@functools.cache
def startup_text(path: str) -> str | None:
    """The text of the file `path`, read once per process, as the path list reads a startup file of
    a shell: "" when nothing is there, None when something is there that it cannot read whole: no
    regular file, a file that it may not open, or one longer than PREFIX bytes. It opens without
    blocking, so a FIFO returns at once."""
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    except FileNotFoundError, NotADirectoryError:
        return ""
    except OSError, ValueError:
        return None
    try:
        info = os.fstat(handle)
        if not stat.S_ISREG(info.st_mode) or info.st_size > PREFIX:
            return None
        chunks: list[bytes] = []
        while chunk := os.read(handle, PREFIX):
            chunks.append(chunk)
        return b"".join(chunks).decode("utf-8", "replace")
    except OSError:
        return None
    finally:
        os.close(handle)


@functools.cache
def entries(path: str) -> tuple[str, ...]:
    """The names in the directory `path`, sorted, listed once per process; an `OSError` when it
    cannot be listed, such as a `FileNotFoundError` when it does not exist."""
    try:
        return tuple(sorted(entry.name for entry in Path(path).iterdir()))
    except UnicodeEncodeError as error:
        raise OSError(errno.EINVAL, error.reason, path) from None


@functools.cache
def physical_path(path: str, *, allow_missing: bool = False) -> str:
    """Resolve all symlinks in order, raising on errors except missing names when allowed."""
    try:
        return os.path.realpath(path, strict=os.path.ALLOW_MISSING if allow_missing else True)
    except UnicodeEncodeError as error:
        raise OSError(errno.EINVAL, error.reason, path) from None


@functools.cache
def is_directory(path: str) -> bool:
    """Whether `path` names a directory, a symbolic link followed, asked once per process."""
    try:
        return Path(path).is_dir()
    except OSError, ValueError:
        return False


@functools.cache
def names_file(path: str) -> bool:
    """Whether `path` names a file of any kind, a symbolic link followed, asked once per process."""
    try:
        return Path(path).exists()
    except OSError, ValueError:
        return False


@functools.cache
def identity(path: str) -> tuple[int, int] | None:
    """(device, inode) of the file that `path` names, a symbolic link followed, asked once per
    process; None when it cannot be read."""
    try:
        found = Path(path).stat()
    except OSError, ValueError:
        return None
    return found.st_dev, found.st_ino


@functools.cache
def modified(path: str) -> float | None:
    """The modification time of the file that `path` names, a symbolic link followed, asked once per
    process; None when it cannot be read."""
    try:
        return Path(path).stat().st_mtime
    except OSError, ValueError:
        return None


@functools.cache
def link_target(path: str) -> str | None:
    """The target of the symbolic link `path`, read once per process; None when it cannot be read."""
    try:
        return str(Path(path).readlink())
    except OSError, ValueError:
        return None


@functools.cache
def typed_entries(path: str, most: int) -> tuple[tuple[str, bool, bool], ...] | None:
    """(name, a directory with a symbolic link followed, a directory itself) of each entry of the
    directory `path`, listed once per process; None when it cannot be listed or holds more than
    `most` entries, which are not read."""
    try:
        with os.scandir(path) as listing:
            found = tuple(
                (entry.name, entry.is_dir(), entry.is_dir(follow_symlinks=False))
                for _index, entry in zip(range(most + 1), listing, strict=False)
            )
    except OSError, ValueError:
        return None
    return found if len(found) <= most else None


@functools.cache
def place(path: str, mode: Mode) -> Place:
    """The `Place` of an absolute path, walked once in each mode."""
    return Place.anchor().walk(PurePosixPath(path), mode)
