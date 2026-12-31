"""Deny a `gh` watcher that polls the GitHub API faster than once every MIN_INTERVAL seconds.

`gh run watch` refreshes every 3 seconds and `gh pr checks --watch` every 10 seconds unless
`-i` or `--interval` sets another refresh interval. Each refresh makes several API calls, and
every session and agent of one account shares one API limit. A watcher on a run of half an hour
at the default interval makes thousands of calls and trips GitHub's secondary rate limit, after
which the REST Actions endpoints answer 403 for every session of the account.

The check finds each `gh run watch` call, and each `gh pr checks` call that enables `--watch`, as
a simple command (`shell.commands`), also after assignments such as `GH_REPO=…`, and reads its
last `-i` or `--interval` value before `--`, in each of the forms `-i 60`, `-i60`, `-i=60`,
`--interval 60`, `--interval=60` and clustered short flags such as `-wi 60` and `-wi60`:

  * **No interval**: deny. The reason names `--interval 60`.
  * **An interval that is not a decimal whole number without leading zeros of at most
    MAX_INTERVAL_DIGITS digits and at least MIN_INTERVAL seconds**: deny.
  * **A decimal whole number without leading zeros of at most MAX_INTERVAL_DIGITS digits and at
    least MIN_INTERVAL seconds**: pass.

The last value counts, because `gh` takes the last one.
"""

from .contract import PASS, Call, Verdict, strongest
from .gh_flags import is_false_bool, parse_flags
from .shell import Tokens, commands, joined, program, readings

# The shortest refresh interval, in seconds, that a watcher may use.
MIN_INTERVAL = 30
# Maximum decimal digits accepted for an interval (avoids `int()`'s string-digit limit).
MAX_INTERVAL_DIGITS = 18
# Flags of `gh run watch` and `gh pr checks` that take a value.
TAKES_VALUE = frozenset({"-i", "--interval", "-R", "--repo", "-q", "--jq", "--json", "-t", "--template"})

TOO_FAST = """Refused: {command}

{problem} Every refresh makes several GitHub API calls, and all sessions and agents of the
account share one rate limit; a watcher at the default interval trips GitHub's secondary limit
on a long run. Add `--interval 60` and run it again.
"""


def interval(arguments: list[str]) -> str | None:
    """The last value of `-i` or `--interval` in the arguments after the subcommand, or None."""
    found: str | None = None
    for item in parse_flags(arguments, TAKES_VALUE):
        if item.kind == "flag" and item.name in ("-i", "--interval"):
            found = item.value
    return found


def watching(arguments: list[str]) -> bool:
    """True when the effective `--watch` option in `arguments` enables watch mode."""
    enabled = False
    for item in parse_flags(arguments, TAKES_VALUE):
        if item.kind == "flag" and item.name == "--watch":
            enabled = not (item.has_value and is_false_bool(item.value))
    return enabled


def problem(arguments: list[str]) -> str | None:
    """Why the watcher's interval is refused, or None when the interval is accepted."""
    value = interval(arguments)
    if value is None:
        return "The watcher sets no `--interval`, so it polls at `gh`'s default of 3 or 10 seconds."
    if (
        not value.isdecimal()
        or value.startswith("0")
        or len(value) > MAX_INTERVAL_DIGITS
        or int(value) < MIN_INTERVAL
    ):
        return (
            f"The interval `{value}` is not a decimal whole number without leading zeros of at most "
            f"{MAX_INTERVAL_DIGITS} digits and at least {MIN_INTERVAL} seconds."
        )
    return None


def verdict_of(tokens: Tokens) -> Verdict:
    """The strongest verdict of the watcher parts of one reading."""
    verdicts: list[Verdict] = []
    for words in commands(tokens):
        if program(words[0]) != "gh":
            continue
        watches = words[1:3] == ["run", "watch"] or (words[1:3] == ["pr", "checks"] and watching(words[3:]))
        if not watches:
            continue
        why = problem(words[3:])
        if why is not None:
            verdicts.append(Verdict("deny", TOO_FAST.format(command=" ".join(words), problem=why)))
    return strongest(verdicts)


def check(call: Call) -> Verdict:
    """Deny a `gh run watch` or `gh pr checks --watch` with an interval below MIN_INTERVAL seconds."""
    command = call.command
    keywords = joined(command).lower()
    if "gh" not in keywords or "watch" not in keywords:
        return PASS
    return strongest(verdict_of(tokens) for tokens in readings(command, nested=True) or [])
