"""Shared `cd`, `pushd`, and `popd` argument parsers for directory-tracking guards."""

from typing import Literal

# Builtins that change the shell's working directory or directory stack.
MOVES = frozenset({"cd", "pushd", "popd"})

# Option letters accepted by bash and zsh `cd` (also in combined clusters such as `-LP`).
CD_FLAGS = frozenset("LPe@qs")

type PathMode = Literal["plain", "real"]
type PushdAction = Literal["swap", "push", "unknown"]
type PopdAction = Literal["pop", "drop", "unknown"]


def cd_move(words: list[str]) -> tuple[str | None, PathMode | None]:
    """`(target, mode)` of a `cd` command `words` (starting with `cd`): `target` is `"~"` when no
    operand is given or None when the destination cannot be determined (`cd -`, an unknown option
    flag, or two or more positional operands); `mode` is `"plain"` when `-L` is the last path-mode
    option, `"real"` when `-P` is the last, or None when neither is given."""
    index = 1
    mode: PathMode | None = None
    while index < len(words):
        word = words[index]
        if word == "--":
            index += 1
            break
        if word == "-" or not word.startswith("-"):
            break
        for letter in word[1:]:
            if letter not in CD_FLAGS:
                return None, None
            if letter == "L":
                mode = "plain"
            elif letter == "P":
                mode = "real"
        index += 1
    operands = words[index:]
    if not operands:
        return "~", mode
    if len(operands) > 1 or operands[0] == "-":
        return None, None
    return operands[0], mode


def cd_target(words: list[str]) -> str | None:
    """Target directory argument of a `cd` command `words` (starting with `cd`), `"~"` when no
    operand is given, or None when the destination cannot be determined: `cd -`, an unknown option
    flag, or two or more positional operands (zsh `cd old new`)."""
    return cd_move(words)[0]


def parse_pushd(arguments: list[str]) -> tuple[PushdAction, str | None]:
    """Classify the arguments after `pushd` as `("swap", None)`, `("push", target)`, or
    `("unknown", None)` for options such as `-n`, indexed rotations (`+N`/`-N`, conservatively
    treated as unknown even after `--`), or multiple operands."""
    operands = arguments[1:] if arguments[:1] == ["--"] else arguments
    if not operands:
        return "swap", None
    if len(operands) != 1 or not operands[0]:
        return "unknown", None
    target = operands[0]
    if target.startswith(("-", "+")):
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
