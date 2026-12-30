"""Shared `cd`, `pushd`, and `popd` argument parsers for directory-tracking guards."""

from typing import Literal

# Builtins that change the shell's working directory or directory stack.
MOVES = frozenset({"cd", "pushd", "popd"})

# Option letters accepted by bash and zsh `cd` (also in combined clusters such as `-LP`).
CD_FLAGS = frozenset("LPe@qs")

type PushdAction = Literal["swap", "push", "unknown"]
type PopdAction = Literal["pop", "drop", "unknown"]


def cd_target(words: list[str]) -> str | None:
    """Target directory argument of a `cd` command `words` (starting with `cd`), `"~"` when no
    operand is given, or None when the destination cannot be determined: `cd -`, an unknown option
    flag, or two or more positional operands (zsh `cd old new`)."""
    index = 1
    while index < len(words):
        word = words[index]
        if word == "--":
            index += 1
            break
        if word == "-" or not word.startswith("-"):
            break
        if not word[1:] or any(letter not in CD_FLAGS for letter in word[1:]):
            return None
        index += 1
    operands = words[index:]
    if not operands:
        return "~"
    if len(operands) > 1 or operands[0] == "-":
        return None
    return operands[0]


def parse_pushd(arguments: list[str]) -> tuple[PushdAction, str | None]:
    """Classify the arguments after `pushd` as `("swap", None)`, `("push", target)`, or
    `("unknown", None)` for options such as `-n`, indexed rotations (`+N`/`-N`), or multiple
    operands."""
    after_end = arguments[:1] == ["--"]
    operands = arguments[1:] if after_end else arguments
    if not operands:
        return "swap", None
    if len(operands) != 1 or not operands[0]:
        return "unknown", None
    target = operands[0]
    if target == "-" or (not after_end and target.startswith(("-", "+"))):
        return "unknown", None
    return "push", target


def parse_popd(arguments: list[str]) -> PopdAction:
    """Classify the arguments after `popd` as `"pop"`, `"drop"` (`-n`, which removes a saved entry
    without changing cwd), or `"unknown"` for indexed forms (`+N`/`-N`) and other options."""
    if arguments in ([], ["--"]):
        return "pop"
    if arguments in (["-n"], ["-n", "--"]):
        return "drop"
    return "unknown"
