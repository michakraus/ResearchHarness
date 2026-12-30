"""Shared Cobra/pflag option parser for `gh` and `glab` guards."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ParsedFlags:
    """Parsed Cobra/pflag CLI options and positional arguments.

    `options` holds `(flag, value)` pairs in order, where `flag` is normalized as `-x` or `--name`
    and `value` is the option value (`""` for boolean switches). `positionals` holds non-option
    arguments, including every token after `--`. When `switches` is supplied to `parse_flags`,
    `unread` holds the last short-flag word containing a letter outside `valued` and `switches`.
    """

    options: tuple[tuple[str, str], ...]
    positionals: tuple[str, ...]
    unread: str | None = None


def _parse_short_flags(
    arguments: list[str],
    index: int,
    *,
    valued: frozenset[str],
    switches: str | None,
) -> tuple[list[tuple[str, str]], int, str | None]:
    """Parse one short-flag word at `arguments[index - 1]`, returning `(found, next_index, unread)`."""
    argument = arguments[index - 1]
    found: list[tuple[str, str]] = []
    for at, letter in enumerate(argument[1:], start=2):
        short = f"-{letter}"
        rest = argument[at:]
        if short in valued:
            if rest.startswith("="):
                value = rest[1:]
            elif rest:
                value = rest
            else:
                value = arguments[index] if index < len(arguments) else ""
                index += 1
            found.append((short, value))
            return found, index, None
        if switches is not None and letter not in switches:
            return found, index, argument
        if rest.startswith("="):
            if switches is not None and len(rest) == 1:
                return found, index, argument
            found.append((short, rest[1:]))
            return found, index, None
        found.append((short, ""))
    return found, index, None


def parse_flags(
    arguments: list[str],
    *,
    valued: frozenset[str],
    switches: str | None = None,
) -> ParsedFlags:
    """Parse Cobra/pflag options from `arguments`, stopping option parsing at `--`.

    Handles `--flag val`, `--flag=val`, `-f val`, `-fval`, `-f=val`, and clustered short flags
    such as `-dR val`, `-iXPUT`, or `-fi 60`. When `switches` is given, any short-flag letter
    outside `valued` and `switches` records the whole token in `unread`.
    """
    options: list[tuple[str, str]] = []
    positionals: list[str] = []
    unread: str | None = None
    index = 0
    while index < len(arguments):
        argument = arguments[index]
        index += 1
        if argument == "--":
            positionals.extend(arguments[index:])
            break
        if argument.startswith("--"):
            flag, equals, value = argument.partition("=")
            if flag in valued and not equals:
                value = arguments[index] if index < len(arguments) else ""
                index += 1
            options.append((flag, value if flag in valued or equals else ""))
            continue
        if argument.startswith("-") and argument != "-":
            short_opts, index, bad = _parse_short_flags(arguments, index, valued=valued, switches=switches)
            options.extend(short_opts)
            if bad is not None:
                unread = bad
            continue
        positionals.append(argument)
    return ParsedFlags(tuple(options), tuple(positionals), unread)
