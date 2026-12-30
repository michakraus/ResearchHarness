"""Shared Cobra/pflag option parser for `gh` and `glab` guards."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Literal

# Go `strconv.ParseBool` false spellings accepted by Cobra/pflag boolean flags.
FALSE_BOOLS = frozenset({"0", "f", "F", "false", "FALSE", "False"})


@dataclass(frozen=True, slots=True)
class ParsedFlag:
    """One parsed flag, positional argument, or unread short-flag word."""

    kind: Literal["flag", "positional", "unread"]
    name: str | None
    value: str
    has_value: bool = False


def is_false_bool(value: str) -> bool:
    """True when `value` is a Cobra/pflag false boolean literal."""
    return value in FALSE_BOOLS


def _parse_short_cluster(
    argument: str,
    arguments: Sequence[str],
    index: int,
    takes_value: frozenset[str],
    short_switches: frozenset[str] | None,
) -> tuple[list[ParsedFlag], int]:
    """Parse one short-option cluster (`-f`, `-fval`, `-f=val`, `-dR val`, `-fi60`)."""
    items: list[ParsedFlag] = []
    for at, letter in enumerate(argument[1:], start=2):
        flag = f"-{letter}"
        rest = argument[at:]
        assigned = len(rest) > 1 and rest.startswith("=")
        if flag in takes_value:
            if assigned:
                value = rest[1:]
            elif rest:
                value = rest
            else:
                value = arguments[index] if index < len(arguments) else ""
                index += 1
            items.append(ParsedFlag("flag", flag, value, has_value=True))
            break
        if short_switches is not None and letter not in short_switches:
            items.append(ParsedFlag("unread", None, argument, has_value=False))
            break
        if assigned:
            items.append(ParsedFlag("flag", flag, rest[1:], has_value=True))
            break
        items.append(ParsedFlag("flag", flag, "", has_value=False))
    return items, index


def parse_flags(
    arguments: Sequence[str],
    takes_value: frozenset[str],
    *,
    short_switches: frozenset[str] | None = None,
) -> Iterator[ParsedFlag]:
    """Parse `arguments` using Cobra/pflag rules, stopping option parsing at `--`."""
    index = 0
    while index < len(arguments):
        argument = arguments[index]
        index += 1
        if argument == "--":
            for rest in arguments[index:]:
                yield ParsedFlag("positional", None, rest)
            return
        if argument == "-" or not argument.startswith("-"):
            yield ParsedFlag("positional", None, argument)
            continue
        if argument.startswith("--"):
            flag, equals, attached = argument.partition("=")
            if equals:
                yield ParsedFlag("flag", flag, attached, has_value=True)
            elif flag in takes_value:
                value = arguments[index] if index < len(arguments) else ""
                index += 1
                yield ParsedFlag("flag", flag, value, has_value=True)
            else:
                yield ParsedFlag("flag", flag, "", has_value=False)
            continue
        items, index = _parse_short_cluster(argument, arguments, index, takes_value, short_switches)
        yield from items
