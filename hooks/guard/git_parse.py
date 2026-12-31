"""Shared `git` global-option and environment-selector helpers for shell guards."""

import os
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass

from .shell import REDIRECTION, SEPARATORS, Quoted, Tokens, program

# `git` global options that consume the next word as their value.
GLOBAL_VALUE = frozenset(
    {
        "-C",
        "-c",
        "--git-dir",
        "--work-tree",
        "--exec-path",
        "--namespace",
        "--config-env",
        "--super-prefix",
    }
)
# Global options that point `git` at a repository other than the working directory.
ELSEWHERE = frozenset({"--git-dir", "--work-tree"})
# Global options that pass inline configuration entries (`<key>=<value>`).
CONFIGURING = ("-c", "--config-env")
# Environment variables that redirect `git` to another repository.
ENV_REPO_SELECTORS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR")
INHERITED_SELECTOR = (
    "Inherited `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` prevents verifying the target repository."
)


@dataclass(frozen=True, slots=True)
class GlobalOption:
    """One global option before a `git` subcommand."""

    word: str
    name: str
    value: str | None


@dataclass(frozen=True, slots=True)
class ParsedGit:
    """Global options and subcommand boundary of a `git` invocation."""

    options: tuple[GlobalOption, ...]
    subcommand_index: int
    subcommand: str | None
    elsewhere: bool
    directories: tuple[str, ...]


def has_git_selector(env: Mapping[str, str] | None = None) -> bool:
    """True when an inherited environment variable can redirect `git` to another repository."""
    source = os.environ if env is None else env
    return any(name in source for name in ENV_REPO_SELECTORS)


def _is_boundary(words: Sequence[str], at: int, boundaries: Collection[int]) -> bool:
    """True when `words[at]` starts a shell-substitution or separator boundary."""
    word = words[at]
    return at in boundaries or (not isinstance(word, Quoted) and ("`" in word or word.endswith("$")))


def parse_global(
    words: Sequence[str],
    start: int = 1,
    *,
    boundaries: Collection[int] = (),
) -> ParsedGit:
    """Walk global options of a `git` invocation from `start` up to its subcommand.

    Scanning stops before any boundary word (an index in `boundaries`, or an unquoted word
    containing `` ` `` or ending in `$`) before consuming either that word or a `GLOBAL_VALUE`
    option's operand, returning `subcommand=None` with `subcommand_index` set to the stop index.
    """
    options: list[GlobalOption] = []
    elsewhere = False
    directories: list[str] = []
    index = start
    while index < len(words):
        if _is_boundary(words, index, boundaries):
            return ParsedGit(tuple(options), index, None, elsewhere, tuple(directories))
        word = words[index]
        if not word.startswith("-"):
            return ParsedGit(tuple(options), index, word, elsewhere, tuple(directories))
        name, equals, attached = word.partition("=")
        if name in ELSEWHERE:
            elsewhere = True
        if word in GLOBAL_VALUE:
            if index + 1 < len(words) and _is_boundary(words, index + 1, boundaries):
                return ParsedGit(tuple(options), index + 1, None, elsewhere, tuple(directories))
            value: str | None = words[index + 1] if index + 1 < len(words) else ""
            if word == "-C" and index + 1 < len(words):
                directories.append(words[index + 1])
            options.append(GlobalOption(word, name, value))
            index += 2
        else:
            value = attached if equals else None
            options.append(GlobalOption(word, name, value))
            index += 1
    return ParsedGit(tuple(options), min(index, len(words)), None, elsewhere, tuple(directories))


def words_with_boundaries(tokens: Tokens) -> tuple[list[str], frozenset[int]]:
    """Extract words from `tokens`, recording indices preceded by a `(` or separator operator."""
    words: list[str] = []
    marks: set[int] = set()
    after_boundary = False
    for kind, token in tokens:
        if kind == "op":
            if "(" in token or (
                REDIRECTION.fullmatch(token) is None and any(char in SEPARATORS for char in token)
            ):
                after_boundary = True
            continue
        if after_boundary:
            marks.add(len(words))
            after_boundary = False
        words.append(token)
    return words, frozenset(marks)


def parts_with_boundaries(tokens: Tokens) -> list[tuple[list[str], frozenset[int]]]:
    """Split `tokens` into top-level word lists, recording indices preceded by `(` operators."""
    result: list[tuple[list[str], frozenset[int]]] = []
    current: list[str] = []
    marks: set[int] = set()
    after_open = False
    for kind, token in tokens:
        if kind == "op":
            bare = token.replace("(", "").replace(")", "")
            if bare and set(bare) <= SEPARATORS and current:
                result.append((current, frozenset(marks)))
                current = []
                marks = set()
                after_open = False
            if "(" in token:
                after_open = True
            continue
        if after_open:
            marks.add(len(current))
            after_open = False
        current.append(token)
    if current:
        result.append((current, frozenset(marks)))
    return result


def git_invocations(
    words: Sequence[str],
    *,
    boundaries: Collection[int] = (),
) -> Iterator[tuple[int, ParsedGit]]:
    """Yield `(index, parsed)` for each non-overlapping `git` word in `words`.

    A `git` word consumed inside an earlier `git` command's global options (such as
    `git -C git ...`) is skipped (`index < covered`), while `parse_global` stops at any
    shell-substitution or separator boundary: an unquoted word containing `` ` ``, an unquoted
    word ending in `$`, or an index in `boundaries` marking a word preceded by a subshell,
    process-substitution, or separator operator.
    """
    covered = -1
    for index, word in enumerate(words):
        if program(word) != "git" or index < covered:
            continue
        parsed = parse_global(words, index + 1, boundaries=boundaries)
        covered = parsed.subcommand_index
        yield index, parsed
