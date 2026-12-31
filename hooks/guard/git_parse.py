"""Shared `git` global-option and environment-selector helpers for shell guards."""

import os
import re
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
        "--attr-source",
    }
)
# Global options that point `git` at a repository other than the working directory.
ELSEWHERE = frozenset({"--git-dir", "--work-tree"})
# Global options that pass inline configuration entries (`<key>=<value>`).
CONFIGURING = ("-c", "--config-env")
# Inline config value that defines an alias or adds a config include.
ALIAS_CONFIG = re.compile(r"alias\.|include(?:\.path=|if\.)", re.IGNORECASE)
# Inline config value that sets `core.hooksPath`.
HOOKS_PATH = re.compile(r"core\.hookspath=", re.IGNORECASE)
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


@dataclass(frozen=True, slots=True)
class GitSummary:
    """Non-truncating O(N) DP summary of global options and subcommand from an option start index."""

    subcommand_index: int
    subcommand: str | None
    has_alias: bool
    has_hooks_path: bool
    has_other_config: bool
    elsewhere: bool


def has_git_selector(env: Mapping[str, str] | None = None) -> bool:
    """True when an inherited environment variable can redirect `git` to another repository."""
    source = os.environ if env is None else env
    return any(name in source for name in ENV_REPO_SELECTORS)


def _is_boundary(words: Sequence[str], at: int, boundaries: Collection[int]) -> bool:
    """True when `words[at]` starts a shell-substitution or separator boundary."""
    word = words[at]
    prefix = word[: word.quote_at] if isinstance(word, Quoted) else word
    return at in boundaries or "`" in prefix or (not isinstance(word, Quoted) and word.endswith("$"))


def parse_global(words: Sequence[str], start: int = 1) -> ParsedGit:
    """Walk global options of a `git` invocation from `start` up to its subcommand."""
    options: list[GlobalOption] = []
    elsewhere = False
    directories: list[str] = []
    index = start
    while index < len(words):
        word = words[index]
        if not word.startswith("-"):
            return ParsedGit(tuple(options), index, word, elsewhere, tuple(directories))
        name, equals, attached = word.partition("=")
        if name in ELSEWHERE:
            elsewhere = True
        if word in GLOBAL_VALUE:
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


def summarize_global(words: Sequence[str]) -> list[GitSummary]:
    """Compute a non-truncating `GitSummary` for every option start index `0..len(words)` in O(N)."""
    size = len(words)
    end = GitSummary(
        size,
        None,
        has_alias=False,
        has_hooks_path=False,
        has_other_config=False,
        elsewhere=False,
    )
    summaries: list[GitSummary] = [end] * (size + 1)
    for index in range(size - 1, -1, -1):
        word = words[index]
        if not word.startswith("-"):
            summaries[index] = GitSummary(
                index,
                word,
                has_alias=False,
                has_hooks_path=False,
                has_other_config=False,
                elsewhere=False,
            )
            continue
        name, equals, attached = word.partition("=")
        if word in GLOBAL_VALUE:
            value: str | None = words[index + 1] if index + 1 < size else ""
            nxt = summaries[min(index + 2, size)]
        else:
            value = attached if equals else None
            nxt = summaries[index + 1]
        opt_elsewhere = name in ELSEWHERE
        if name in CONFIGURING:
            text = value or ""
            opt_alias = ALIAS_CONFIG.match(text) is not None
            opt_hooks = HOOKS_PATH.match(text) is not None
            opt_other = not opt_hooks
        else:
            opt_alias = opt_hooks = opt_other = False
        summaries[index] = GitSummary(
            nxt.subcommand_index,
            nxt.subcommand,
            has_alias=opt_alias or nxt.has_alias,
            has_hooks_path=opt_hooks or nxt.has_hooks_path,
            has_other_config=opt_other or nxt.has_other_config,
            elsewhere=opt_elsewhere or nxt.elsewhere,
        )
    return summaries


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
) -> Iterator[tuple[int, GitSummary]]:
    """Yield `(index, summary)` for each non-overlapping `git` word in `words`.

    Each `summary` is a non-truncating `GitSummary` precomputed in one right-to-left O(N) pass
    (`summarize_global`), so global options and subcommands past a boundary remain visible. A `git`
    word consumed inside an earlier `git` command's global options (such as `git -C git ...`) is
    skipped (`index < covered`), while `covered` stops at any shell-substitution or separator
    boundary: a word with an unquoted `` ` `` before its first quote, an unquoted word ending in
    `$`, or an index in `boundaries` marking a word preceded by a subshell, process-substitution,
    or separator operator.
    """
    size = len(words)
    if not any(program(word) == "git" for word in words):
        return
    summaries = summarize_global(words)
    next_boundary = [size] * (size + 1)
    for index in range(size - 1, -1, -1):
        next_boundary[index] = index if _is_boundary(words, index, boundaries) else next_boundary[index + 1]
    covered = -1
    for index, word in enumerate(words):
        if program(word) != "git" or index < covered:
            continue
        start = min(index + 1, size)
        summary = summaries[start]
        covered = min(summary.subcommand_index, next_boundary[start])
        yield index, summary
