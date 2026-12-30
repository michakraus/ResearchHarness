"""Shared `git` global-option parser and environment-selector helper for the guards."""

import os
from collections.abc import Mapping
from dataclasses import dataclass

# Global options of `git` that consume the following token when given without `=`.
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

# Global options that point `git` at another repository than the working directory.
ELSEWHERE = frozenset({"--git-dir", "--work-tree"})

# Global options that set a git configuration entry in the next token or after `=`.
CONFIGURING = ("-c", "--config-env")

# Inherited environment variables that redirect `git` to another repository.
ENV_REPO_SELECTORS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR")

INHERITED_SELECTOR = (
    "Inherited `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` prevents verifying the target repository."
)


@dataclass(frozen=True, slots=True)
class GlobalOptions:
    """Parsed `git` global options preceding the subcommand."""

    subcommand_index: int
    elsewhere: bool
    directories: tuple[str, ...]
    config_values: tuple[str, ...]


def has_git_selector(env: Mapping[str, str] | None = None) -> bool:
    """True when an inherited environment variable can redirect `git` to another repository."""
    mapping = os.environ if env is None else env
    return any(name in mapping for name in ENV_REPO_SELECTORS)


def skip_global_options(words: list[str], start: int = 1) -> int:
    """Index of the subcommand in `words` after `git` global options starting at `start`, or
    `len(words)` when no subcommand follows."""
    index = start
    while index < len(words):
        word = words[index]
        if word in GLOBAL_VALUE:
            index += 2
        elif word.startswith("-"):
            index += 1
        else:
            return index
    return len(words)


def parse_global_options(words: list[str], start: int = 1) -> GlobalOptions:
    """Walk `git` global options in `words` starting at `start` and collect repository redirections,
    `-C` directories, and `-c`/`--config-env` configuration values."""
    index = start
    elsewhere = False
    directories: list[str] = []
    config_values: list[str] = []
    while index < len(words) and words[index].startswith("-"):
        word = words[index]
        option, equals, attached = word.partition("=")
        if option in ELSEWHERE:
            elsewhere = True
        if word == "-C" and index + 1 < len(words):
            directories.append(words[index + 1])
        if option in CONFIGURING:
            value = attached if equals else (words[index + 1] if index + 1 < len(words) else "")
            config_values.append(value)
        index += 2 if word in GLOBAL_VALUE else 1
    return GlobalOptions(
        subcommand_index=min(index, len(words)),
        elsewhere=elsewhere,
        directories=tuple(directories),
        config_values=tuple(config_values),
    )
