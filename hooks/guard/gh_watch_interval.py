"""Deny a `gh` watcher that polls the GitHub API faster than once every MIN_INTERVAL seconds.

`gh run watch` refreshes every 3 seconds and `gh pr checks --watch` every 10 seconds unless
`-i` or `--interval` sets another refresh interval. Each refresh makes several API calls, and
every session and agent of one account shares one API limit. A watcher on a run of half an hour
at the default interval makes thousands of calls and trips GitHub's secondary rate limit, after
which the REST Actions endpoints answer 403 for every session of the account.

The check finds each `gh run watch` call, and each `gh pr checks` call that carries `--watch`, as
a simple command (`shell.commands`), also after assignments such as `GH_REPO=…`, and reads its
last `-i` or `--interval` value, in each of the forms `-i 60`, `-i60`, `-i=60`, `--interval 60`,
`--interval=60`, and clustered short flags such as `-fi 60` and `-fi60`, stopping options at `--`:

  * **No interval**: deny. The reason names `--interval 60`.
  * **An interval that is not a whole number of at least MIN_INTERVAL seconds**: deny.
  * **An interval of at least MIN_INTERVAL seconds**: pass.

The last value counts, because `gh` takes the last one.
"""

from .contract import PASS, Call, Verdict, strongest
from .gh_flags import parse_flags
from .shell import Tokens, commands, joined, program, readings

# The shortest refresh interval, in seconds, that a watcher may use.
MIN_INTERVAL = 30

# Flags of `gh run watch` and `gh pr checks` that consume the following word when given without `=`.
TAKES_VALUE = frozenset({"-i", "--interval", "-R", "--repo", "-q", "--jq", "-t", "--template", "--json"})
# False boolean spellings accepted by Go's `strconv.ParseBool` (used by Cobra/pflag).
FALSE_BOOL = frozenset({"0", "f", "F", "false", "FALSE", "False"})

TOO_FAST = """Refused: {command}

{problem} Every refresh makes several GitHub API calls, and all sessions and agents of the
account share one rate limit; a watcher at the default interval trips GitHub's secondary limit
on a long run. Add `--interval 60` and run it again.
"""


def interval(arguments: list[str]) -> str | None:
    """The last value of `-i` or `--interval` in the arguments after the subcommand, or None."""
    parsed = parse_flags(arguments, valued=TAKES_VALUE)
    found: str | None = None
    for flag, value in parsed.options:
        if flag in ("-i", "--interval"):
            found = value
    return found


def watching(arguments: list[str]) -> bool:
    """True when `arguments` after `gh pr checks` enable `--watch` (the last `--watch` wins)."""
    found: str | None = None
    for flag, value in parse_flags(arguments, valued=TAKES_VALUE).options:
        if flag == "--watch":
            found = value
    return found is not None and found not in FALSE_BOOL


def problem(arguments: list[str]) -> str | None:
    """Why the watcher's interval is refused, or None when it is at least MIN_INTERVAL seconds."""
    value = interval(arguments)
    if value is None:
        return "The watcher sets no `--interval`, so it polls at `gh`'s default of 3 or 10 seconds."
    if not value.isdecimal() or int(value) < MIN_INTERVAL:
        return f"The interval `{value}` is not a whole number of at least {MIN_INTERVAL} seconds."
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
