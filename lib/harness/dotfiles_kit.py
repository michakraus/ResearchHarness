"""Copy the dotfiles kit of the harness into a chezmoi source.

    harness dotfiles-kit [--apply] DEST

`examples/dotfiles/kit.toml` names each file of the kit and its class. A code file of `DEST`
that is missing, or differs from the kit in its bytes or in its execute bit, is a change; a seed
file is a change only when `DEST` lacks it, and a seed file that exists stays as it is. A file of
`DEST` that `kit.toml` does not name is not read. The dry run lists each change and exits 1 when
there is one; `--apply` writes them.

`DEST` is a clone of the chezmoi source, not the source that chezmoi applies: the subcommand
refuses `~/.local/share/chezmoi` and each directory below it, compared by device and inode,
because a change of the applied source goes through a branch and a merge request. Each file of
`kit.toml` stays inside the resolved `DEST`: a file whose directory resolves outside it, through
a symbolic link, stops the dry run and `--apply` before the first write. A link at a code file's
own path is replaced, not followed; anything else there that is not a regular file stops
`--apply`.
"""

import argparse
import os
import pathlib
import stat
import tomllib
from typing import cast

from . import REPO, HarnessError, changing, outcome

KIT = REPO / "examples" / "dotfiles"
CLASSES = ("code", "seed")


def applied_source(home: pathlib.Path) -> pathlib.Path:
    """The source directory that chezmoi applies, below `home`."""
    return home / ".local" / "share" / "chezmoi"


def check_dest(dest, home):
    """Refuse a `dest` that is not a directory, or is the applied source or below it. The resolved
    `dest` and each of its parents are compared with the applied source by device and inode, so a
    second spelling of the same directory, a case variant or a firmlink, is refused too."""
    if not dest.is_dir():
        raise HarnessError(f"{dest} is not a directory")
    applied = applied_source(home).resolve()
    try:
        ident = applied.stat()
    except OSError:
        return
    resolved = pathlib.Path(os.path.realpath(dest))
    if any(os.path.samestat(ident, p.stat()) for p in (resolved, *resolved.parents)):
        raise HarnessError(
            f"{dest} is the applied chezmoi source {applied}: copy the kit into a clone of it, "
            "on a branch, and merge it through a merge request"
        )


def read_kit(kit):
    """[(path relative to `kit`, class)] of `kit`/kit.toml; a malformed table, an unknown class or
    a file that the kit lacks is a `HarnessError` that names it."""
    table = kit / "kit.toml"
    try:
        files = tomllib.loads(table.read_bytes().decode()).get("files")
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise HarnessError(f"{table} cannot be read: {e}") from None
    if not isinstance(files, dict):
        raise HarnessError(f"{table} has no [files] table")
    for rel, cls in files.items():
        if cls not in CLASSES:
            raise HarnessError(f"{table} gives {rel} the class {cls!r}, not code or seed")
        if not (kit / rel).is_file():
            raise HarnessError(f"{table} names {rel}, which the harness lacks at {kit / rel}")
    return list(files.items())


def executable(path):
    """Whether the owner may execute `path`: the bit that git records."""
    return bool(path.stat().st_mode & stat.S_IXUSR)


def check_targets(rels, dest):
    """Refuse each path of `rels` below `dest` whose parent directory resolves outside the resolved
    `dest`, through a symbolic link or `..`, or does not resolve, through a loop of links: a read or
    a write there leaves `dest`. A link at the path itself is not followed here."""
    root = pathlib.Path(os.path.realpath(dest))
    for rel in rels:
        target = dest / rel
        parent = pathlib.Path(os.path.realpath(target.parent))
        if any(p.is_symlink() for p in (parent, *parent.parents)):
            raise HarnessError(
                f"{target}: its directory {target.parent} does not resolve: a loop of symbolic links"
            )
        if parent != root and root not in parent.parents:
            raise HarnessError(
                f"{target}: its directory {target.parent} resolves to {parent}, outside {root}"
            )


def differs(src, dst):
    """Whether the bytes of the regular files `src` and `dst` differ; a file that cannot be read is
    a `HarnessError` that names it."""
    try:
        return dst.read_bytes() != src.read_bytes()
    except OSError as e:
        raise HarnessError(f"{e.filename or dst} cannot be read: {e.strerror or e}") from None


def plan(kit, dest):
    """[(path, class, status)] of each change: `MISSING`, `DIFFERS` or `MODE`. Each file of
    `kit.toml` is checked to stay inside `dest` before the first is compared."""
    entries = read_kit(kit)
    check_targets([rel for rel, _ in entries], dest)
    changes = []
    for rel, cls in entries:
        src, dst = kit / rel, dest / rel
        if not os.path.lexists(dst):
            changes.append((rel, cls, "MISSING"))
        elif cls == "seed":
            continue
        elif dst.is_symlink() or not dst.is_file() or differs(src, dst):
            changes.append((rel, cls, "DIFFERS"))
        elif executable(dst) != executable(src):
            changes.append((rel, cls, "MODE"))
    return changes


def copy(src, dst):
    """Write the bytes of `src` to `dst` where they differ, then give `dst` the execute bit of
    `src`: set where `dst` is readable, or cleared everywhere. A link at `dst` is replaced, not
    followed. Anything else at `dst` that is not a regular file, such as a directory or a FIFO, is
    refused before an open, which would block on a FIFO."""
    try:
        if dst.is_symlink():
            dst.unlink()
        elif os.path.lexists(dst) and not dst.is_file():
            raise HarnessError(f"{dst} cannot be written: it is not a regular file")
        dst.parent.mkdir(parents=True, exist_ok=True)
        data = src.read_bytes()
        if not dst.is_file() or dst.read_bytes() != data:
            dst.write_bytes(data)
        mode = stat.S_IMODE(dst.stat().st_mode)
        want = mode | (mode & 0o444) >> 2 if executable(src) else mode & ~0o111
        if want != mode:
            cast("pathlib.Path", dst).chmod(want)  # not private: its own mode with the source's x bits
    except OSError as e:
        raise HarnessError(f"{dst} cannot be written: {e.strerror or e}") from None


def dotfiles_kit(args: argparse.Namespace, kit: pathlib.Path = KIT, home: pathlib.Path | None = None) -> int:
    dest = pathlib.Path(args.dest)
    check_dest(dest, pathlib.Path.home() if home is None else home)
    changes = plan(kit, dest)
    width = max((len(rel) for rel, _, _ in changes), default=0)
    for rel, cls, status in changes:
        print(f"{rel:<{width}}  {status}  ({cls})")
        if args.apply:
            copy(kit / rel, dest / rel)
    if not changes:
        print(f"{dest} has the kit of {kit}")
    elif args.apply:
        print(f"\n{len(changes)} file(s) copied into {dest}")
    else:
        print(f"\n{len(changes)} file(s) to copy; harness dotfiles-kit --apply {dest} copies them")
    return outcome(args, len(changes))


def cmd_dotfiles_kit(args):
    return dotfiles_kit(args)


def register(sub):
    p = sub.add_parser(
        "dotfiles-kit",
        help="copy the dotfiles kit into a chezmoi source",
        description="Compare the chezmoi source DEST with the dotfiles kit of the harness, "
        "examples/dotfiles/kit.toml: list each code file that is missing or differs, "
        "and each seed file that is missing; exit 1 when there is one. --apply copies "
        "them. A seed file that exists is never written. DEST must be a directory, "
        "and not the applied source ~/.local/share/chezmoi. Exit 2 also when a "
        "directory of DEST that holds a file of the kit does not resolve inside DEST, when "
        "a code file of DEST cannot be read, and, with --apply, when a code file's "
        "path holds something that is not a regular file or a link.",
    )
    p.add_argument(
        "dest", metavar="DEST", help="the chezmoi source to copy the kit into: a clone, on a branch"
    )
    changing(p, help="copy the files; without it, print the list").set_defaults(run=cmd_dotfiles_kit)
