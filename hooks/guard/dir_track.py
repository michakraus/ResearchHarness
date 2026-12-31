"""Shared `cd`, `pushd`, and `popd` argument parsing and real-mode resolution for guard checks.

All directory-tracking checks parse `cd`, `pushd`, and `popd` operands through this module so
option flags (`-L`, `-P`, `-e`, `-@`, `-q`, `-s`), the `--` option terminator, unknown options,
two-argument zsh `cd old new`, unresolved glob targets, and `cd -L` symlink divergence behave
uniformly and fail closed.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Literal

from .paths import Place, place

# POSIX `cd` short option letters supported across bash, dash, and zsh.
POSIX_CD_FLAGS = frozenset("LP")
# Supported `cd` short option letters across POSIX, bash, and zsh.
CD_FLAGS = frozenset("LPe@qs")
# Unresolved shell glob metacharacters in a directory target.
GLOB = frozenset("*?[")

type StackKind = Literal["push", "swap", "pop", "drop", "unknown"]


@dataclass(frozen=True, slots=True)
class CdMove:
    """Parsed `cd` target directory, explicit `-L` / `-P` mode flags, and dialect-flag marker."""

    target: str | None
    logical: bool = False
    physical: bool = False
    dialect_flag: bool = False


@dataclass(frozen=True, slots=True)
class StackMove:
    """Parsed `pushd` or `popd` action and optional target directory."""

    kind: StackKind
    target: str | None = None


def cd_move_args(arguments: Sequence[str]) -> CdMove:
    """Parse `cd` arguments without the leading `cd` word.

    Returns `CdMove("~", logical=..., physical=..., dialect_flag=...)` with no positional operands,
    `CdMove(None)` on `-`, unknown flags, two or more positional operands (zsh `cd old new`),
    or unescaped `+<n>` stack indices before `--`. The last of `-L` or `-P` decides `logical`
    and `physical`; neither leaves both `False`. `dialect_flag` is `True` when any flag outside
    `POSIX_CD_FLAGS` (`-e`, `-@`, `-q`, `-s`) is present.
    """
    logical = False
    physical = False
    dialect_flag = False
    index = 0
    saw_end = False
    while index < len(arguments):
        word = arguments[index]
        if word == "--":
            saw_end = True
            index += 1
            break
        if word == "-" or not word.startswith("-"):
            break
        flags = word[1:]
        if not flags or any(flag not in CD_FLAGS for flag in flags):
            return CdMove(None)
        if any(flag not in POSIX_CD_FLAGS for flag in flags):
            dialect_flag = True
        for flag in flags:
            if flag == "L":
                logical, physical = True, False
            elif flag == "P":
                logical, physical = False, True
        index += 1
    positionals = arguments[index:]
    if not positionals:
        return CdMove("~", logical=logical, physical=physical, dialect_flag=dialect_flag)
    if len(positionals) > 1:
        return CdMove(None)
    target = positionals[0]
    if target == "-" or (not saw_end and target.startswith("+") and target[1:].isdigit()):
        return CdMove(None)
    return CdMove(target, logical=logical, physical=physical, dialect_flag=dialect_flag)


def cd_move(words: Sequence[str]) -> CdMove:
    """Parse a `cd` invocation whose first word is `cd`."""
    return cd_move_args(words[1:]) if words else CdMove(None)


def cd_target(words: Sequence[str]) -> str | None:
    """The target directory of a `cd` invocation, or None when unknown."""
    return cd_move(words).target


def resolve_real(cwd: Place | None, target: str, *, logical: bool) -> Place | None:
    """Resolve `target` from `cwd` in `real` mode.

    Fails closed (`None`) on unresolved glob metacharacters (`*`, `?`, `[`). When `logical` is
    True (`cd -L`), also resolve in `plain` mode and fail closed (`None`) whenever `plain` and
    `real` disagree.
    """
    if not GLOB.isdisjoint(target):
        return None
    if PurePosixPath(target).is_absolute():
        base = None
    elif cwd is None:
        return None
    else:
        base = cwd
    real = place(target, "real") if base is None else base.go(target, "real")
    if not logical:
        return real
    dest = place(target, "plain") if base is None else base.go(target, "plain")
    return real if dest.same(real) else None


def pushd_move_args(arguments: Sequence[str]) -> StackMove:
    """Parse `pushd` arguments without the leading `pushd` word."""
    if not arguments or tuple(arguments) == ("--",):
        return StackMove("swap")
    if arguments[0] == "--":
        rest = arguments[1:]
        if len(rest) != 1 or not rest[0] or rest[0] == "-":
            return StackMove("unknown")
        return StackMove("push", rest[0])
    if len(arguments) != 1:
        return StackMove("unknown")
    target = arguments[0]
    if not target or target.startswith(("-", "+")):
        return StackMove("unknown")
    return StackMove("push", target)


def pushd_move(words: Sequence[str]) -> StackMove:
    """Parse a `pushd` invocation whose first word is `pushd`."""
    return pushd_move_args(words[1:]) if words else StackMove("unknown")


def popd_move_args(arguments: Sequence[str]) -> StackMove:
    """Parse `popd` arguments without the leading `popd` word."""
    args = tuple(arguments)
    if args in ((), ("--",)):
        return StackMove("pop")
    if args in (("-n",), ("-n", "--")):
        return StackMove("drop")
    return StackMove("unknown")


def popd_move(words: Sequence[str]) -> StackMove:
    """Parse a `popd` invocation whose first word is `popd`."""
    return popd_move_args(words[1:]) if words else StackMove("unknown")
