"""Ask before a `gh api` write, except a review or a comment in an own organisation and the few
other writes below; refuse a `gh api` or `glab api` DELETE.

The check finds each `gh api` and `glab api` call as a simple command of its own
(`shell.commands`), also behind `env`, an assignment, `rtk` or `sudo`, and works out the HTTP
method the way `gh` does: `-X`/`--method` when given, else POST when a body flag is present, else
GET. A word of one-letter flags is read as `gh` reads it, so `-iX PUT` and `-iXPUT` are `-i -X PUT`
(`gh_flags.parse_flags`); one with a letter that the check does not know asks, unless the call is a DELETE.
It also finds a call that `find` runs with `-exec`, `-execdir`, `-ok` or `-okdir`, or that `parallel`
runs (`run_by`). Such a call reads no file, so a query file or an `--input` that it needs asks.

An unquoted expansion can add a flag that the check does not see, such as the method of
`{-X,DELETE}` (`expands`). So a call that would pass asks when it is a review or comment write of
the list below and one of its words holds an unquoted `$`, backtick, `{`, `*`, `?` or `[`, or when it
is any other call and one of its words starts with an unquoted brace list. In a read, a `$X` passes: reads
with a variable in the endpoint are common. The check reads each word up to its first quote or
escape, so an expansion after a quote in the same word passes.

  * **GET, HEAD, `search/…`**: pass. The search API has no write.
  * **DELETE, from `gh api` or `glab api`**: deny.
  * **`glab api`, any method but DELETE**: pass. The `glab api` globs decide.
  * **A review or a comment in an own organisation**: pass, so `Bash(gh api *)` in `allow` lets it
    run: a review, an inline comment or a reply on a pull request, a comment on a pull request or
    an issue, a commit comment, an edit (PATCH) of an inline or an issue comment, and a new pull
    request or issue (POST `…/pulls`, `…/issues`), which `gh pr create` and `gh issue create` also
    make, to `repos/<owner>/<repo>/…` whose `<owner>` is one of the own
    organisations (below), with no `--hostname`. The same write anywhere else asks, and so does
    one whose owner or repository holds a character that GitHub allows in no such name, such as
    the placeholder `{owner}` or a `%`, or whose repository is `.` or `..`: the check cannot read
    the repository it goes to.
  * **The update of a pull request's branch and the force-cancel of a run in an own organisation**:
    pass under the same conditions for a PUT of `…/pulls/<n>/update-branch`, which merges the base
    branch as `gh pr update-branch` does, and a POST of `…/actions/runs/<id>/force-cancel`, as
    `gh run cancel --force` does, where `<n>` and `<id>` are digits.
  * **An edit of the title or the body of a pull request in an own organisation**: pass under the
    same conditions for a PATCH of `…/pulls/<n>`, as `gh pr edit` does, when `title` and `body` are
    its only fields, the endpoint has no query string (`edits_text`), the whole command is plain
    text (`sandbox_lift.PLAIN`) and `gh` is the first word of each part that names it
    (`plain_calls`), so that no expansion, script or wrapper can add a field. The fields are those of
    the body flags, or of the JSON object of `--input`, which the check reads as a GraphQL query
    file, and only where the call is the whole command. A PATCH with any other field, such as
    `state` or `base`, asks.
  * **The rendering of Markdown**: pass for a POST of `markdown` with no `--hostname`, which returns
    HTML and stores nothing.
  * **A Git Data write in an own organisation**: pass for POST to `repos/<owner>/<repo>/git/blobs`,
    `…/git/trees`, `…/git/commits` and `…/git/refs`, which builds a new branch as a `git push` of
    it does: the refs endpoint only creates a ref, and a PATCH of `…/git/refs/<ref>`, which can
    force a branch, still asks. `<owner>` is one of the `org` list of the profile, compared
    without case, and the call names no `--hostname`. The profile is the file of
    `$RESEARCH_HARNESS_PROFILE`, else `~/.config/research-harness/profile.toml`, read once per
    process (`own_organisations`). A profile that is missing, cannot be read, is not UTF-8 TOML or
    holds no `org` list of strings gives no own organisation, so the write asks.
  * **`graphql`**: pass for a query with no `mutation`, and for a mutation whose every field is a
    review or comment operation, in any repository: its node IDs name none that the check can
    read. Anything else asks. The query is the value of `-f query=…`, which `gh` sends as it is;
    the file of `-F query=@<path>`; or the string `query` of the JSON object in the file of
    `--input <path>`. A relative path resolves against the call's working
    directory. The query asks when the check cannot read it: a call with no working directory and
    a relative path, a relative path in a command with `cd`, `pushd`, `popd` or an `env` option
    that can change where `gh` reads from, a query with an unterminated string, a file whose name
    another part of the command holds,
    which can write the file before `gh` reads it, a shell output redirection to a file other than
    `/dev/null`, standard input (`-`), a path that names no regular file, a file that is not UTF-8,
    an `--input` that is no JSON object with a string `query` or whose path starts with `~` or `=`,
    which a shell can expand, and a call with more than one query.
  * **Any other write**: ask, so the user sees a prompt. That includes an edit of a comment outside
    an own organisation, because the token can edit other people's comments there.

No `permissions` glob can state this: `ask` outranks `allow`, so an `ask` rule on `-f` or `--input`
also catches a review post. The decision needs the method and the endpoint together.
"""

import functools
import itertools
import os
import re
import shlex
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import cast

from . import HarnessError
from .contract import PASS, Call, Verdict, strongest
from .gh_flags import parse_flags
from .jsonio import JsonValue, loads
from .no_shell_file_write import split
from .paths import contents, regular_text
from .sandbox_lift import PLAIN
from .shell import (
    Quoted,
    Tokens,
    command_word,
    commands,
    env_short_option,
    joined,
    parts,
    program,
    readings,
    unredirected,
)

# Flags of `gh api` that consume the token after them.
TAKES_VALUE = frozenset(
    {
        "-X",
        "--method",
        "-f",
        "--raw-field",
        "-F",
        "--field",
        "-H",
        "--header",
        "--input",
        "-q",
        "--jq",
        "-t",
        "--template",
        "--cache",
        "--hostname",
        "-p",
        "--preview",
    }
)
# The letters of the one-letter flags that take no value: `-i`, and `-h`, which prints the help.
SWITCHES = frozenset("ih")
BODY = frozenset({"-f", "--raw-field", "-F", "--field", "--input"})
# The body flags whose value `gh` reads as a file when it starts with `@`.
TYPED = frozenset({"-F", "--field"})
# The commands that move the working directory of the parts after them.
MOVES = frozenset({"cd", "pushd", "popd"})

# One segment of an endpoint; `gh` refuses an endpoint that holds a newline.
PART = r"[^/\n]+"
REPO = rf"repos/{PART}/{PART}"

# The writes a review needs, with a comment edit, a new pull request or issue, the update of a pull
# request's branch and the force-cancel of a run, as (methods, whole endpoint); each passes only in
# an own organisation (`own_review_write`).
REVIEW_WRITES = (
    (frozenset({"POST"}), re.compile(rf"{REPO}/pulls/{PART}/reviews")),
    (frozenset({"POST", "PUT"}), re.compile(rf"{REPO}/pulls/{PART}/reviews/{PART}(/events)?")),
    (frozenset({"POST"}), re.compile(rf"{REPO}/pulls/{PART}/comments")),
    (frozenset({"POST"}), re.compile(rf"{REPO}/pulls/{PART}/comments/{PART}/replies")),
    (frozenset({"POST"}), re.compile(rf"{REPO}/issues/{PART}/comments")),
    (frozenset({"POST"}), re.compile(rf"{REPO}/commits/{PART}/comments")),
    (frozenset({"PATCH"}), re.compile(rf"{REPO}/(?:pulls|issues)/comments/{PART}")),
    (frozenset({"POST"}), re.compile(rf"{REPO}/(?:pulls|issues)")),
    (frozenset({"PUT"}), re.compile(rf"{REPO}/pulls/[0-9]+/update-branch")),
    (frozenset({"POST"}), re.compile(rf"{REPO}/actions/runs/[0-9]+/force-cancel")),
)

# The edit of a pull request, PATCH only; it passes in an own organisation when it changes no field
# but PULL_TEXT (`edits_text`). The endpoint also closes, reopens and retargets a pull request.
PULL = re.compile(rf"{REPO}/pulls/[0-9]+")
PULL_TEXT = frozenset({"title", "body"})
# A word that names `gh` (`plain_calls`), in any case: a file system that ignores case, as macOS's
# does, runs gh for `GH`.
NAMES_GH = re.compile(r"\bgh\b", re.IGNORECASE)

# The Git Data writes that build a new branch, POST only, with the owner as group 1. An owner and a
# repository are of the characters that GitHub allows in their names, so that no `%2F` or `..` in
# the path names another repository.
GIT_WRITE = re.compile(r"repos/([A-Za-z0-9-]+)/(?!\.\.?/)[A-Za-z0-9._-]+/git/(?:blobs|trees|commits|refs)")
# The owner of a write of REVIEW_WRITES as group 1, of the same characters as in GIT_WRITE.
OWNER = re.compile(r"^repos/([A-Za-z0-9-]+)/(?!\.\.?/)[A-Za-z0-9._-]+/")

# The profile without `$RESEARCH_HARNESS_PROFILE`, below the home directory.
PROFILE = Path(".config", "research-harness", "profile.toml")

# The GraphQL mutations a review needs. Every top-level field of a mutation must be one.
REVIEW_MUTATIONS = frozenset(
    {
        "addPullRequestReview",
        "submitPullRequestReview",
        "updatePullRequestReview",
        "addPullRequestReviewComment",
        "addPullRequestReviewThread",
        "addPullRequestReviewThreadReply",
        "resolveReviewThread",
        "unresolveReviewThread",
        "addComment",
    }
)

LEXEME_START = re.compile(r'["#]')
LINE_END = re.compile(r"[\r\n]")
NAME = re.compile(r"[_A-Za-z][_0-9A-Za-z]*")

# What the shell can expand to more words in the unquoted text of a word (`expands`): a parameter, a
# command substitution, a brace list and a glob.
EXPANSION = re.compile(r"[$`{*?\[]")
# A brace list that starts a word, as `{-X,DELETE}`, which can give a flag; `{owner}` and the `{}` of
# `xargs -I{}` are none.
BRACES = re.compile(r"^\{[^}]*(?:,|\.\.)")

TOOLS = ("gh", "glab")
# The options of `find` that run the words after them as a command.
FIND_RUNS = frozenset({"-exec", "-execdir", "-ok", "-okdir"})
# The options of `parallel` that take the next word as their value.
PARALLEL = frozenset(
    {"-a", "-B", "-C", "-D", "-d", "-E", "-H", "-I", "-J"}
    | {"-j", "-L", "-N", "-n", "-P", "-S", "-s", "-U", "-W"}
    | {"--arg-file", "--arg-file-sep", "--arg-sep", "--argfilesep", "--argsep", "--basefile"}
    | {"--basenameextensionreplace", "--basenamereplace", "--bf", "--block", "--block-size", "--blocksize"}
    | {"--bner", "--bnr", "--col-sep", "--colsep", "--compress-program", "--debug", "--decompress-program"}
    | {"--delay", "--delimiter", "--dirnamereplace", "--dnr", "--env", "--er", "--extensionreplace"}
    | {"--filter", "--halt", "--halt-on-error", "--header", "--id", "--jl", "--joblog", "--jobs", "--limit"}
    | {"--linkinputsource", "--load", "--max-args", "--max-chars", "--max-procs", "--max-replace-args"}
    | {"--memfree", "--memsuspend", "--min-version", "--minversion", "--nice", "--parens", "--procs"}
    | {"--profile", "--recend", "--recstart", "--res", "--result", "--results", "--retries", "--return"}
    | {"--rpl", "--rsync-opts", "--semaphore-name", "--semaphore-timeout", "--semaphorename"}
    | {"--semaphoretimeout", "--seqreplace", "--slf", "--slotreplace", "--sql", "--sqlandworker"}
    | {"--sqlmaster", "--sqlworker", "--ssh", "--sshdelay", "--sshlogin", "--sshloginfile", "--st"}
    | {"--tag-string", "--tagstring", "--tempdir", "--term-seq", "--termseq", "--tf", "--timeout"}
    | {"--tmpdir", "--tmpl", "--transfer-file", "--transfer-files", "--transferfile", "--transferfiles"}
    | {"--trc", "--trim", "--use-compress-program", "--use-decompress-program", "--wd", "--work-dir"}
    | {"--workdir", "--xapplyinputsource"}
)
# The words of `parallel` that start a source of inputs: a list on the command line, or files.
LISTED = frozenset({":::", ":::+"})
INPUTS = LISTED | {"::::", "::::+"}
# A replacement string of `parallel`, as `{}`, `{.}`, `{/}`, `{1}` or `{#}`, with the number of its
# source if it has one; the `{owner}` of `gh` is none.
PLACE = re.compile(r"\{(-?[0-9]+)?(?:/\.|//|/|\.|#|%)?\}")
# About the most characters that `jobs` handles for all `parallel` commands of one call (`Budget`), a
# fifth of a second of work.
MOST_WRITTEN = 250_000
# The character that stands for a backtick while `commands` reads a call whole (`quoted_commands`).
TICK = "\ue000"
# Cobra finds the subcommand using the root's flags, before it parses the API flags.
SHORT_FLAG_LENGTH = len("-X")
ROOT_SWITCHES = {
    "gh": frozenset({"--help", "--version"}),
    "glab": frozenset({"--help", "-h", "--version", "-v"}),
}

DELETE_MESSAGE = """Refused: {tool} api DELETE {endpoint}

A remote delete through `{tool} api` is refused. Give the user the command to run in their
own terminal.
"""

GRAPHQL_MESSAGE = (
    "gh api graphql holds a mutation outside the review and comment operations, or a query that the "
    "check cannot read: give the query with -f query=…, -F query=@<file> or --input <file>.json, "
    "with an absolute path or a relative path from a known working directory, a query file that no "
    "other part of the command names, and no shell output redirection to a file: write the file in "
    "a call of its own."
)

FOREIGN_MESSAGE = (
    "gh api {method} {endpoint} is a write that passes only in a repository of an own organisation, "
    "and the check reads no such repository in it: an owner outside the `org` list of the profile, an "
    "owner or a repository that is no plain name, such as a {{owner}} placeholder, or a --hostname."
)

EXPANSION_MESSAGE = (
    "{tool} api {endpoint} holds an unquoted expansion, such as $X, $(…), a glob or {{-X,DELETE}}, which "
    'can add a flag that the check does not see: quote it, as in -f body="$B", or pass a body as '
    "-F body=@<file>."
)

UNREAD_MESSAGE = (
    "{tool} api {flags} holds a one-letter flag that the check does not know, so the check cannot read "
    "the method and the endpoint of the call: give each flag as a word of its own."
)

LONG_MESSAGE = (
    "The `parallel` commands of this call run more than the check reads, so one of them can be a gh or "
    "glab API write that the check does not see: give them fewer inputs, or split the call."
)


@dataclass(slots=True)
class Budget:
    """The characters that `jobs` can still handle in one call, shared by its `parallel` commands."""

    left: int


@dataclass(frozen=True, slots=True)
class Request:
    """One `gh api` call: its method, its endpoint without a query string, whether it has one, each
    body field as (flag, `key=value`), the path of its `--input` or None, whether it names a
    `--hostname`, and the word of one-letter flags that the check cannot read, or None."""

    method: str
    endpoint: str
    queried: bool
    fields: tuple[tuple[str, str], ...]
    input: str | None
    hosted: bool
    unread: str | None


def request(arguments: list[str]) -> Request:
    """The `Request` of the arguments after `gh api`."""
    method: str | None = None
    endpoint: str | None = None
    fields: list[tuple[str, str]] = []
    source: str | None = None
    hosted = False
    unread: str | None = None
    for item in parse_flags(arguments, TAKES_VALUE, short_switches=SWITCHES):
        if item.kind == "unread":
            unread = item.value
        elif item.kind == "positional":
            if endpoint is None:
                endpoint = item.value
        elif item.name in ("-X", "--method"):
            method = item.value
        elif item.name == "--hostname":
            hosted = True
        elif item.name == "--input":
            source = item.value
        elif item.name in BODY:
            fields.append((item.name, item.value))
    if method is None:
        method = "POST" if fields or source is not None else "GET"
    endpoint, mark, _ = (endpoint or "").lstrip("/").partition("?")
    return Request(method.upper(), endpoint, bool(mark), tuple(fields), source, hosted, unread)


def profile_names(key: str) -> frozenset[str]:
    """The list `key` of the profile, in lower case: the file of `$RESEARCH_HARNESS_PROFILE`, else
    PROFILE below the home directory. It fails closed: a profile that is missing, cannot be read,
    is not UTF-8 TOML or holds no such list of strings gives none."""
    location = os.environ.get("RESEARCH_HARNESS_PROFILE") or str(Path.home() / PROFILE)
    try:
        listed = tomllib.loads(contents(location)).get(key)
    except OSError, UnicodeDecodeError, tomllib.TOMLDecodeError:
        return frozenset()
    if not isinstance(listed, list):
        return frozenset()
    names = cast("list[object]", listed)
    if not all(isinstance(name, str) for name in names):
        return frozenset()
    return frozenset(name.lower() for name in cast("list[str]", names))


@functools.cache
def own_organisations() -> frozenset[str]:
    """The `org` list of the profile (`profile_names`), read once per process."""
    return profile_names("org")


@functools.cache
def own_gitlab_groups() -> frozenset[str]:
    """The `gitlab_org` list of the profile (`profile_names`), each `<host>/<group>`, read once per
    process. An entry with no `/` is dropped: a host alone would name every group on it."""
    return frozenset(name for name in profile_names("gitlab_org") if "/" in name)


def own_git_write(method: str, endpoint: str, *, hosted: bool) -> bool:
    """Whether the call is a POST of GIT_WRITE to a repository of an own organisation on GitHub."""
    found = GIT_WRITE.fullmatch(endpoint)
    return (
        method == "POST"
        and not hosted
        and found is not None
        and found.group(1).lower() in own_organisations()
    )


def reviews(call: Request) -> bool:
    """Whether the call is a write of REVIEW_WRITES, in any repository."""
    return any(
        call.method in methods and pattern.fullmatch(call.endpoint) for methods, pattern in REVIEW_WRITES
    )


def own_review_write(endpoint: str, *, hosted: bool) -> bool:
    """Whether a write of REVIEW_WRITES goes to a repository of an own organisation on GitHub: an
    owner of OWNER that the profile names, compared without case, and no `--hostname`."""
    found = OWNER.match(endpoint)
    return not hosted and found is not None and found.group(1).lower() in own_organisations()


def string_end(text: str, start: int) -> int | None:
    """The index after a GraphQL string, or None if it has no closing delimiter."""
    block = text.startswith('"""', start)
    delimiter = '"""' if block else '"'
    index = start + len(delimiter)
    while index < len(text):
        if text.startswith(delimiter, index):
            return index + len(delimiter)
        if block:
            index += 4 if text.startswith(r'\"""', index) else 1
        elif text[index] == "\\":
            if text.startswith(("\r", "\n"), index + 1):
                break
            index += 2
        elif text[index] in "\r\n":
            break
        else:
            index += 1
    return None


def bare_query(text: str) -> str | None:
    """Remove comments and replace strings with empty strings, without retrying an open string."""
    chunks: list[str] = []
    index = 0
    while start := LEXEME_START.search(text, index):
        at = start.start()
        chunks.append(text[index:at])
        if text[at] == "#":
            end = LINE_END.search(text, at + 1)
            index = end.start() if end else len(text)
        else:
            after = string_end(text, at)
            if after is None:
                return None
            chunks.append('""')
            index = after
    chunks.append(text[index:])
    return "".join(chunks)


def mutation_fields(query: str) -> set[str] | None:
    """Mutation field names, None for no mutation, or an empty set for an unreadable string."""
    text = bare_query(query)
    if text is None:
        return set()
    if not re.search(r"\bmutation\b", text):
        return None
    names: set[str] = set()
    for match in re.finditer(r"\bmutation\b", text):
        start = text.find("{", match.end())
        names |= {""} if start < 0 else selection_fields(text, start)
    return names


def selection_fields(text: str, start: int) -> set[str]:
    """The field names, `...` for a fragment spread, at the top of the selection set that opens at
    `start`; an alias (`a: field`) counts as its field."""
    names: set[str] = set()
    braces, parens, index = 0, 0, start
    while index < len(text):
        char = text[index]
        if char == "{":
            braces += 1
        elif char == "}":
            braces -= 1
            if braces == 0:
                break
        elif char == "(":
            parens += 1
        elif char == ")":
            parens -= 1
        elif braces == 1 and parens == 0:
            if text.startswith("...", index):
                names.add("...")
                index += 3
                continue
            name = NAME.match(text, index)
            if name:
                if not text[name.end() :].lstrip().startswith(":"):
                    names.add(name.group())
                index = name.end()
                continue
        index += 1
    return names


def file_text(path: str, cwd: str | None, others: tuple[str, ...] | None) -> str | None:
    """The UTF-8 text of the regular file `path`, a relative one resolved against `cwd`; None when
    it cannot be read: `-`, a relative path with no `cwd`, no regular file, or no UTF-8 text. None
    also when a word of `others`, the other parts of the command, holds the file's name: such a
    part can write the file before `gh` reads it. None for `others` means the shell can redirect
    output to a file, which might be the request file under another name."""
    if path == "-" or others is None or any(PurePosixPath(path).name in word for word in others):
        return None
    found = PurePosixPath(path)
    if not found.is_absolute():
        if cwd is None:
            return None
        found = PurePosixPath(cwd, path)
    return regular_text(str(found))


def input_object(path: str, cwd: str | None, others: tuple[str, ...] | None) -> dict[str, JsonValue]:
    """The JSON object in the file `path` (`file_text`), the word after `--input`, or an empty one when
    it cannot be read, or when it starts with `~` or `=`: a shell can expand such a word to another
    path, zsh the one with `=`."""
    text = None if path.startswith(("~", "=")) else file_text(path, cwd, others)
    if text is None:
        return {}
    try:
        return loads(text, where=path)
    except HarnessError:
        return {}


def input_query(path: str, cwd: str | None, others: tuple[str, ...] | None) -> str | None:
    """The string `query` of the JSON object in the file `path` (`input_object`), or None."""
    query = input_object(path, cwd, others).get("query")
    return query if isinstance(query, str) else None


def edits_text(call: Request, cwd: str | None, others: tuple[str, ...] | None) -> bool:
    """Whether the call is a PATCH of a pull request that names a field of PULL_TEXT and no other
    one: in its body flags, or in the JSON object of its `--input`, read as a query file is, when the
    call is the whole command: another part can replace the file without naming it, as `cp -R` of a
    directory does. A call with a query string, or with both kinds of body, for which `gh` sends the
    flags as a query string, is none."""
    if call.method != "PATCH" or call.queried or not PULL.fullmatch(call.endpoint):
        return False
    if call.input is None:
        names = {field.partition("=")[0] for _, field in call.fields}
    else:
        names = set[str]() if call.fields or others else set(input_object(call.input, cwd, others))
    return bool(names) and names <= PULL_TEXT


def graphql(call: Request, cwd: str | None, others: tuple[str, ...] | None) -> str | None:
    """None to pass a GraphQL call, or 'ask'; `cwd` is None when a relative path is unreadable, and
    `others` holds the words of the command's other parts, or None for file redirections (`file_text`)."""
    queries: list[str | None] = []
    for flag, field in call.fields:
        key, _, value = field.partition("=")
        if key == "query":
            typed = flag in TYPED and value.startswith("@")
            queries.append(file_text(value[1:], cwd, others) if typed else value)
    if call.input is not None:
        queries.append(input_query(call.input, cwd, others))
    if len(queries) != 1 or queries[0] is None:
        return "ask"
    names = mutation_fields(queries[0])
    if names is None or (names and names <= REVIEW_MUTATIONS):
        return None
    return "ask"


def decide(
    call: Request, cwd: str | None, others: tuple[str, ...] | None, *, tool: str, plain: bool
) -> str | None:
    """None to pass, 'deny', 'ask', 'unread' for a call with a flag that the check cannot read, or
    'foreign' for a write of REVIEW_WRITES or an edit of a pull request's text (`edits_text`) that is
    no `own_review_write`, before the own Git Data writes (`own_git_write`). `plain` says whether
    the call is one of `plain_calls`; in any other one, a word such as `$X` or `{-f,state=closed}`
    can add a field to the edit, so the edit asks."""
    if call.method == "DELETE" or call.unread is not None:
        return "deny" if call.method == "DELETE" else "unread"
    if tool == "glab":
        return None
    if call.endpoint == "graphql":
        return graphql(call, cwd, others)
    # GitHub renders the text of `markdown` to HTML and stores nothing.
    renders = call.method == "POST" and call.endpoint == "markdown" and not call.hosted
    if renders or call.method in ("GET", "HEAD") or call.endpoint.startswith("search/"):
        return None
    if (plain and edits_text(call, cwd, others)) or reviews(call):
        return None if own_review_write(call.endpoint, hosted=call.hosted) else "foreign"
    return "ask"


def api_arguments(words: list[str], tool: str) -> list[str] | None:
    """Find the Cobra subcommand and return its arguments, retaining options on either side."""
    index = 1
    while index < len(words):
        word = words[index]
        if word == "--":
            break
        if word and not word.startswith("-"):
            return words[1:index] + words[index + 1 :] if word == "api" else None
        # Cobra skips the value after a bare long flag or single short flag, unless the root
        # knows it as a switch. Attached values and bundles are skipped as one word.
        separate = "=" not in word and (
            word.startswith("--") or (word.startswith("-") and len(word) == SHORT_FLAG_LENGTH)
        )
        index += 2 if separate and word not in ROOT_SWITCHES[tool] else 1
    return None


def plain_calls(command: str) -> frozenset[tuple[str, ...]]:
    """The words of each part of `command`, when the command is PLAIN text and `gh` leads every part
    that names it. A call in the script of `sh -c`, `eval` or `trap`, whose quotes hide an expansion
    from PLAIN, or behind a program that can add arguments to it, such as `xargs`, leaves none: a
    plain call beside it can have the same words."""
    if PLAIN.fullmatch(command) is None:
        return frozenset()
    found = [tuple(words) for tokens in readings(command) or [] for words in parts(unredirected(tokens))]
    if any(words[0] != "gh" and any(NAMES_GH.search(word) for word in words) for words in found):
        return frozenset()
    return frozenset(found)


def quoted_commands(tokens: Tokens) -> list[list[str]]:
    """The `commands` of `tokens`, each with its words after a backtick and with the quotes that
    `expands` reads: `commands` ends a command at the first backtick of a word, also a quoted one, as
    in the body 'a `b` c', and gives the text before it as a plain `str`. The text between two
    backticks stays a command of its own. The cut command stays as well, with its quotes, when a
    backtick is unquoted or has no partner in its word: the words after it can be those of the
    substitution, as the `-X GET` of ``-f a=`b -X GET` ``."""
    found = commands(tokens)
    if not any("`" in word for _, word in tokens):
        return found
    for held in commands(tuple((kind, swapped(word, "`", TICK)) for kind, word in tokens)):
        words = [swapped(word, TICK, "`") for word in held]
        at = next((at for at, word in enumerate(words) if "`" in word), 0)
        text = words[at].split("`", 1)[0]
        cut = [*words[:at], text] if text else words[:at]
        if at == 0 or cut not in found:
            continue
        ticked = [word for word in words if "`" in word]
        whole = all(
            isinstance(word, Quoted) and word.index("`") >= word.quote_at and word.count("`") % 2 == 0
            for word in ticked
        )
        if text and isinstance(words[at], Quoted):
            cut[-1] = Quoted(text, cast("Quoted", words[at]).quote_at)
        place = found.index(cut)
        found[place : place + 1] = [words] if whole else [cut, words]
    return found


def swapped(word: str, old: str, new: str) -> str:
    """`word` with the character `new` for each `old`, and with the quotes of a `Quoted` word."""
    if old not in word:
        return word
    text = word.replace(old, new)
    return Quoted(text, word.quote_at) if isinstance(word, Quoted) else text


def expands(arguments: list[str], pattern: re.Pattern[str]) -> bool:
    """Whether `pattern` matches in the text before the first quote or escape of one of the words, or
    in a whole word with none. A `$` right before a quote is no expansion: it opens `$'…'`. It does not
    see an expansion after a quote in the same word."""
    return any(
        pattern.search(word[: word.quote_at].removesuffix("$") if isinstance(word, Quoted) else word)
        for word in arguments
    )


def run_by(words: list[str], budget: Budget) -> tuple[list[list[str]], bool]:
    """The commands that the simple command `words` runs, from the command word of each on, when it is
    a `find` or a `parallel` (`jobs`): the words after each option of FIND_RUNS up to its `;`, or, for
    `-exec` and `-execdir`, up to a `+` right after `{}`; any other `+` is an argument. And whether
    `jobs` leaves some of them out."""
    lead = program(words[0])
    if lead == "find":
        found: list[list[str]] = []
        at = 1
        while at < len(words):
            if words[at] not in FIND_RUNS:
                at += 1
                continue
            gathers = words[at] in ("-exec", "-execdir")
            end = next(
                (
                    stop
                    for stop in range(at + 1, len(words))
                    if words[stop] == ";" or (gathers and words[stop - 1 : stop + 1] == ["{}", "+"])
                ),
                len(words),
            )
            inner = words[at + 1 : end]
            start = command_word(inner)
            if start is not None:
                found.append(inner[start:])
            at = end
        return found, False
    return jobs(words, budget) if lead == "parallel" else ([], False)


def jobs(words: list[str], budget: Budget) -> tuple[list[list[str]], bool]:
    """The commands that the `parallel` command `words` runs, each as its words are and as the shell
    that `parallel` starts reads them, since its command can be one quoted word. The words before the
    first of INPUTS are the options and the template, and each word of INPUTS starts a source. The
    template runs once for each combination of one input per source, which take the places of its
    replacement strings (`filled`), or follow it when it has none. With several sources, or one with no
    input, the template as it stands, or with all inputs after it when it has no replacement string, is
    one more command: an input can hide a flag of the template. The inputs of a file (`::::`) are not
    read. Each combination takes the characters of its commands from `budget`, and with several sources
    those of its inputs too. The combinations from the first one that `budget` cannot hold are not read
    either, but the template is; the second value says whether there are any."""
    split_at = next((at for at, word in enumerate(words) if word in INPUTS), len(words))
    template = words[template_at(words[:split_at]) : split_at]
    sources: list[dict[str, None]] = []
    for word in words[split_at:]:
        if word in INPUTS:
            sources.append({})
        else:
            sources[-1][word] = None
    lines = [(template, " ".join(template))]
    unread = False
    if sources and LISTED.issuperset(word for word in words if word in INPUTS):
        placed = any(PLACE.search(word) for word in template)
        if len(sources) == 1 and sources[0]:
            lines = []
        elif not placed:
            given = [word for word in words[split_at:] if word not in INPUTS]
            more = map(shlex.quote, given) if template else given
            lines = [([*template, *given], " ".join([*template, *more]))]
        # `parallel` quotes no input when a replacement string is in the command word, or is all of it.
        # The line with quotes is read as well: the input can be the path of a tool, with a space.
        quoted = bool(template) and PLACE.search(re.split(r"[ \t\n=]", template[0], maxsplit=1)[0]) is None
        if not placed:
            template = [*template, "{}"]
        places = sum(len(PLACE.findall(word)) for word in template)
        # A source with no input counts as one empty input, so that the other sources are still read.
        for values in itertools.product(*(source or {"": None} for source in sources)):
            # With several sources, one combination alone can be too long: each place can take them all.
            inputs = len(" ".join(values)) if len(sources) > 1 else 0
            if places * inputs > budget.left:
                lines.append((template, " ".join(template)))
                unread = True
                break
            budget.left -= inputs
            plain_words = [
                part
                for word in template
                for part in (values if word == "{}" else [filled(word, values, quoted=False)])
            ]
            lines.append((plain_words, " ".join(filled(word, values, quoted=True) for word in template)))
            budget.left -= len(lines[-1][1])
            if not quoted:
                lines.append(([], " ".join(filled(word, values, quoted=False) for word in template)))
                budget.left -= len(lines[-1][1])
    found: list[list[str]] = []
    for plain_words, line in lines:
        if (at := command_word(plain_words)) is not None:
            found.append(plain_words[at:])
        read = readings(line, nested=True) or []
        found.extend(command for tokens in read for command in quoted_commands(tokens))
    return found, unread


def template_at(words: list[str]) -> int:
    """The index in the `parallel` command `words` of the first word after its options. In a cluster
    such as `-kj`, the first letter that takes a value takes the rest of the word, or the next word; the
    value of `-e` and `-i` is optional, so it is only ever the rest of the word."""
    at = 1
    while at < len(words) and words[at].startswith("-"):
        word = words[at]
        if word.startswith("--"):
            valued = word in PARALLEL
        else:
            takes = (at for at, char in enumerate(word) if at and (char in "ei" or f"-{char}" in PARALLEL))
            valued = next(takes, 0) == len(word) - 1 > 0 and word[-1] not in "ei"
        at += 2 if valued else 1
    return min(at, len(words))


def filled(word: str, values: tuple[str, ...], *, quoted: bool) -> str:
    """`word` of a template of `parallel` with one input per source, `values`, in place of each
    replacement string: that of source n for `{n}`, counted from the end for `{-n}`, and all of them
    for one with no number. All of them stand for a source that does not exist as well: with `-N2`,
    `{2}` is the second input of the one source."""

    def chosen(place: re.Match[str]) -> str:
        found = values
        if place[1] is not None:
            # Nine digits are past any source, and `int` refuses a very long number.
            at = int(place[1].lstrip("-0")[:9] or "0")
            at = len(values) - at if at == 0 or place[1].startswith("-") else at - 1
            if 0 <= at < len(values):
                found = (values[at],)
        return " ".join(map(shlex.quote, found) if quoted else found)

    return PLACE.sub(chosen, word)


def verdict_on(
    words: list[str], cwd: str | None, others: tuple[str, ...] | None, plain: frozenset[tuple[str, ...]]
) -> Verdict:
    """The verdict on one simple command, PASS when it is no `gh api` or `glab api` call; `others` as
    in `file_text`."""
    tool = program(words[0])
    if tool not in TOOLS or (arguments := api_arguments(words, tool)) is None:
        return PASS
    api = request(arguments)
    found = decide(api, cwd, others, tool=tool, plain=tuple(words) in plain)
    if found == "ask" and own_git_write(api.method, api.endpoint, hosted=api.hosted):
        found = None
    if found is None and expands(arguments, EXPANSION if reviews(api) else BRACES):
        found = "expands"
    if found == "deny":
        verdict = Verdict("deny", DELETE_MESSAGE.format(tool=tool, endpoint=api.endpoint))
    elif found == "unread":
        verdict = Verdict("ask", UNREAD_MESSAGE.format(tool=tool, flags=api.unread))
    elif found == "ask" and api.endpoint == "graphql":
        verdict = Verdict("ask", GRAPHQL_MESSAGE)
    elif found == "foreign":
        verdict = Verdict("ask", FOREIGN_MESSAGE.format(method=api.method, endpoint=api.endpoint))
    elif found == "expands":
        verdict = Verdict("ask", EXPANSION_MESSAGE.format(tool=tool, endpoint=api.endpoint))
    elif found == "ask":
        verdict = Verdict(
            "ask",
            f"gh api {api.method} {api.endpoint} writes outside the review and comment endpoints and "
            "the few other writes that pass, such as the update of a pull request's branch, or an edit "
            "of only its title and body in a plain `gh` command.",
        )
    else:
        verdict = PASS
    return verdict


def verdict_of(tokens: Tokens, cwd: str | None, plain: frozenset[tuple[str, ...]], budget: Budget) -> Verdict:
    """The strongest verdict across the `gh api` and `glab api` calls of `tokens`, a reading of a
    command whose plain calls are `plain` (`plain_calls`); a relative path resolves against `cwd`
    unless a part moves the working directory. A call that `find` or `parallel` runs (`run_by`) reads
    no file: `-execdir` moves it, and another `-exec` can write the file."""
    found_parts = quoted_commands(tokens)
    if any(program(words[0]) in MOVES for words in found_parts):
        cwd = None
    redirects_to_file = any(kind == "op" and ">" in word for kind, word in tokens) and any(
        target != "/dev/null" for _, targets, _ in split(tokens, {}) for target in targets
    )
    best = PASS
    for index, words in enumerate(found_parts):
        if program(words[0]) in TOOLS:
            others = (
                None
                if redirects_to_file
                else tuple(word for at, part in enumerate(found_parts) if at != index for word in part)
            )
            best = strongest((best, verdict_on(words, cwd, others, plain)))
        else:
            inner, unread = run_by(words, budget)
            long = Verdict("ask", LONG_MESSAGE) if unread else PASS
            best = strongest((best, *(verdict_on(run, None, None, plain) for run in inner), long))
        if best.decision == "deny":
            return best
    return best


def env_may_move(tokens: Tokens) -> bool:
    """Whether a shell reading contains an `env` option that may change the working directory.
    The command reader strips wrappers and may separate a nested script from its wrapper, so
    inspect the option words before either loses that context. Only known neutral options keep
    the reported directory usable for relative files."""
    for words in parts(unredirected(tokens)):
        for index, word in enumerate(words):
            if program(word.rsplit("`", 1)[-1]) != "env":
                continue
            at = index + 1
            while at < len(words) and words[at].startswith("-") and words[at] != "--":
                option = env_short_option(words[at])
                if option in ("--unset", "u"):
                    at += 2
                elif option in ("", "--ignore-environment", "--null", "--debug") or option.startswith(
                    ("--unset=", "u")
                ):
                    at += 1
                else:
                    return True
    return False


def check(call: Call) -> Verdict:
    """Ask before a `gh api` write; deny an API DELETE."""
    command = call.command
    keywords = joined(command).lower()
    if "gh" not in keywords and "glab" not in keywords:
        return PASS
    found = readings(command, nested=True)
    if found is None:
        # Bash can run a complete command before a syntax error on a later line.
        return Verdict(
            "deny",
            "The check cannot read a shell command that may contain a gh or glab API call. "
            "Fix the shell syntax before retrying.",
        )
    cwd = None if any(env_may_move(tokens) for tokens in found) else call.cwd
    plain = plain_calls(command)
    budget = Budget(MOST_WRITTEN)
    return strongest(verdict_of(tokens, cwd, plain, budget) for tokens in found)
