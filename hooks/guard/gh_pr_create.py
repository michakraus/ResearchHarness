"""Decide `gh pr create` by the repository that it names.

The check finds each `gh pr create` call and each call of its alias `gh pr new` as a simple
command (`shell.commands`), also after assignments such as `GH_REPO=…`, and reads every `-R`
and `--repo` value of it, in each of the forms `-R x`, `-Rx`, `-R=x`, `--repo x` and `--repo=x`,
also at the end of a cluster of one-letter flags such as `-dR x`:

  * **No `-R` or `--repo`**: deny. `gh` then opens the pull request in the repository that the
    checkout or `GH_REPO` names, which the command text does not show. The reason tells the agent
    to add `--repo <owner>/<repo>`.
  * **A value whose owner is not an own organisation**: ask. The value is `<owner>/<repo>` or
    `<host>/<owner>/<repo>`; a value with a host, or of any other form, is not an own repository.
    The own organisations are the `org` list of the profile (`gh_api_writes.own_organisations`),
    compared without case. A missing or unreadable profile gives none, so every value asks.
  * **Every value names an own organisation**: pass, so `allow` lets the call run.

The check reads every value, not only the last one that `gh` takes, so a second `--repo` cannot
send a call that names an own repository first to another one.

It also reads the body of the pull request, which a reader on GitHub sees: the value of each
`-b` and `--body`, and the text of the file of each `-F` and `--body-file`, read in the same
forms as `--repo`. A body that holds a local path (`/Users/`, `~/` or a path that starts with
`Tasks/`) or a closing keyword before an issue (`close`, `closes`, `closed`, `fix`, `fixes`,
`fixed`, `resolve`, `resolves` or `resolved`, in any case, an optional `:`, then `#<n>` or
`<owner>/<repo>#<n>`) is denied, with the first hits in the reason. A closing keyword closes the
issue at the merge, whatever the sentence says. A line of the body that is exactly `<!-- pr-text:
allow local paths -->` or `<!-- pr-text: allow closing keyword -->` allows that kind; GitHub
does not show such a comment.

  * **A body file that the check cannot read** is denied: one that names no regular file or is no
    UTF-8; a relative path where the call names no working directory, or where the command holds
    a `cd` or `pushd`, which can move the directory that `gh` reads it from (give an absolute
    path); and a path that the shell expands, as `$X/b.md`.
  * **`--body-file -`** reads the body from stdin: the check reads the whole command, a heredoc
    body included, as the body, and denies the call when the command holds no heredoc (`<<`),
    since a pipe can feed it a text that the command does not show.

`--fill`, a template and an editor give a body that the command does not show; the check reads
none of them.
"""

import re

from .contract import PASS, Call, Verdict, strongest
from .gh_api_writes import own_organisations
from .paths import regular_text
from .rm_scope import expand
from .shell import Tokens, commands, joined, program, readings

NO_REPOSITORY = """Refused: {command}

`gh pr create` names no repository, so it opens the pull request in whatever repository the
checkout or `GH_REPO` names. Add `--repo <owner>/<repo>` and run it again.
"""


# The flags of `gh pr create` other than `-R` and `--repo` that consume the word after them.
TAKES_VALUE = frozenset(
    {
        "-a",
        "--assignee",
        "--attach",
        "-B",
        "--base",
        "-b",
        "--body",
        "-F",
        "--body-file",
        "-H",
        "--head",
        "-l",
        "--label",
        "-m",
        "--milestone",
        "-p",
        "--project",
        "--recover",
        "-r",
        "--reviewer",
        "-T",
        "--template",
        "-t",
        "--title",
    }
)


LOCAL_PATH = re.compile(r"/Users/|(?<![\w.~-])~/|(?<![\w.-])Tasks/")
CLOSING = re.compile(
    r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+(?:[\w.-]+/[\w.-]+)?#\d+", re.IGNORECASE
)
# (the kind, its pattern, the marker line that allows it).
BODY_RULES = (
    ("a local path", LOCAL_PATH, "<!-- pr-text: allow local paths -->"),
    ("a closing keyword", CLOSING, "<!-- pr-text: allow closing keyword -->"),
)
# The hits of a kind that a reason names.
NAMED = 3

BODY = """Refused: {command}

The body of the pull request holds {kind}: {hits}. A reader on GitHub cannot open a local path,
and a closing keyword before an issue closes the issue at the merge, whatever the sentence says.
Write "relates to #NN" for an issue. Where the text is meant, add the line `{marker}` to the body.
"""

UNREAD_BODY = """Refused: {command}

The check reads the body of the pull request, and it cannot read the body file `{path}`: {why}
"""


def option_values(arguments: list[str], letter: str, name: str) -> list[str]:
    """Every value of the flag `-<letter>` and `--<name>` in the arguments after `gh pr create`,
    read as `gh` reads them: the value of a flag of TAKES_VALUE is no flag, and a cluster of
    one-letter flags such as `-dR x` ends at its first letter that takes a value, whose value is
    the rest of the word, after one `=`, or else the next word."""
    found: list[str] = []
    index = 0
    while index < len(arguments):
        argument = arguments[index]
        index += 1
        if argument.startswith("--"):
            flag, equals, value = argument.partition("=")
            if flag == f"--{name}":
                if not equals:
                    value = arguments[index] if index < len(arguments) else ""
                    index += 1
                found.append(value)
            elif argument in TAKES_VALUE or argument in ("-R", "--repo"):
                index += 1
            continue
        for at, current in enumerate(argument[1:] if argument.startswith("-") else "", start=2):
            if current in ("R", letter) or f"-{current}" in TAKES_VALUE:
                value = argument[at:]
                if len(value) > 1 and value.startswith("="):
                    value = value[1:]
                elif not value:
                    value = arguments[index] if index < len(arguments) else ""
                    index += 1
                if current == letter:
                    found.append(value)
                break
    return found


def repositories(arguments: list[str]) -> list[str]:
    """Every value of `-R` and `--repo` in the arguments after `gh pr create` (`option_values`)."""
    return option_values(arguments, "R", "repo")


def body_hits(body: str) -> tuple[str, str, str] | None:
    """(the kind, its first hits, its marker) of the first rule of BODY_RULES that `body` breaks
    without its marker line, or None."""
    marked = {line.strip() for line in body.splitlines()}
    for kind, pattern, marker in BODY_RULES:
        hits = [found.group(0) for found in pattern.finditer(body)]
        if hits and marker not in marked:
            return kind, ", ".join(f"`{hit}`" for hit in hits[:NAMED]), marker
    return None


def body_file(path: str, cwd: str | None, *, moved: bool) -> str | tuple[str]:
    """The text of the body file `path`, or, as a 1-tuple, the reason that the check cannot read
    it. `moved` says that the command can move the working directory before `gh` runs."""
    found = expand(path)
    if found is None:
        return ("the shell expands its path.",)
    if not found.startswith("/"):
        if cwd is None or moved:
            return ("give `--body-file` an absolute path.",)
        found = f"{cwd.rstrip('/')}/{found}"
    text = regular_text(found)
    return ("it names no regular file of UTF-8 text.",) if text is None else text


def own(repository: str) -> bool:
    """Whether `repository` is `<owner>/<repo>` with an owner of the own organisations."""
    owner, slash, name = repository.partition("/")
    return bool(slash and owner and name and "/" not in name and owner.lower() in own_organisations())


def body_verdict(arguments: list[str], call: Call, command: str, *, moved: bool) -> Verdict:
    """The verdict on the body of `gh pr create <arguments>`, a part of the command of `call`."""
    texts = option_values(arguments, "b", "body")
    for path in option_values(arguments, "F", "body-file"):
        if path == "-":
            if "<<" not in call.command:
                why = "it is stdin, and the command holds no heredoc that shows it."
                return Verdict("deny", UNREAD_BODY.format(command=command, path=path, why=why))
            texts.append(call.command)
            continue
        found = body_file(path, call.cwd, moved=moved)
        if isinstance(found, tuple):
            return Verdict("deny", UNREAD_BODY.format(command=command, path=path, why=found[0]))
        texts.append(found)
    for text in texts:
        hits = body_hits(text)
        if hits is not None:
            kind, named, marker = hits
            return Verdict("deny", BODY.format(command=command, kind=kind, hits=named, marker=marker))
    return PASS


def verdict_of(tokens: Tokens, call: Call) -> Verdict:
    """The strongest verdict of the `gh pr create` parts of one reading of the command of `call`."""
    verdicts: list[Verdict] = []
    simple = commands(tokens)
    moved = any(program(words[0]) in ("cd", "pushd") for words in simple)
    for words in simple:
        if program(words[0]) != "gh" or words[1:3] not in (["pr", "create"], ["pr", "new"]):
            continue
        named = repositories(words[3:])
        command = " ".join(words)
        if not named:
            verdicts.append(Verdict("deny", NO_REPOSITORY.format(command=command)))
        elif not all(own(repository) for repository in named):
            verdicts.append(
                Verdict("ask", f"`{command}` opens a pull request outside the own organisations.")
            )
        verdicts.append(body_verdict(words[3:], call, command, moved=moved))
    return strongest(verdicts)


def check(call: Call) -> Verdict:
    """Deny a `gh pr create` that names no repository or whose body holds a local path or a closing
    keyword; ask for one outside the own organisations."""
    command = call.command
    keywords = joined(command).lower()
    if "gh" not in keywords or ("create" not in keywords and "new" not in keywords):
        return PASS
    return strongest(verdict_of(tokens, call) for tokens in readings(command, nested=True) or [])
