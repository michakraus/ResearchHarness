"""Program-specific glob extraction and bounded directory walking for `find`, `rg`, `grep`, `fd`,
and `tree`.

Extracts path patterns that each program matches internally against its start directories, walks
those directories within per-glob (`WALKED`) and per-call (`WALKS * WALKED`) entry budgets, and
falls back to full textual glob intersection (`overlaps(..., free=True, dots=True)`) whenever a
start directory cannot be placed or a walk budget or depth limit is reached.
"""

import functools
import posixpath
import pwd
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from . import paths
from .glob_match import (
    DEEP,
    DOT_STAR,
    LONGEST_NAME,
    NESTED,
    SHOWN,
    TOO_LONG,
    WILDCARD,
    Rule,
    collapsed,
    fitted,
    glob_step_variants,
    glob_token_variants,
    named_glob,
    overlaps,
    spent_on,
    stepped,
    wildcards_only,
)
from .shell import Quoted, command_word, program
from .word_expand import (
    LiteralTilde,
    TooLargeError,
    expansions,
    resolved,
    simple_parts,
)

__all__ = [
    "DEPTH",
    "FDS",
    "FD_EXEC",
    "FD_LONG",
    "FD_SHORT",
    "FINDS",
    "FIND_LEADING",
    "FIND_PRINT",
    "FIND_TESTS",
    "GREPS",
    "GREP_LONG",
    "GREP_SHORT",
    "HOME",
    "HOME_VARIABLE",
    "PROGRAM_ITEMS",
    "RG_LONG",
    "RG_SHORT",
    "RIPGREPS",
    "TREES",
    "TREE_LONG",
    "TREE_SHORT",
    "WALKED",
    "WALKS",
    "Disk",
    "ProgramGlob",
    "expand_path",
    "fd_globs",
    "find_globs",
    "is_directory",
    "normal",
    "option_words",
    "policy_names",
    "program_free_texts",
    "program_globs",
    "program_items",
    "program_matcher",
    "program_paths",
    "program_refused",
    "program_starts",
    "search_globs",
    "simple_parts",
    "tree_globs",
    "user_home",
]

# The home directory, as the shell expands a `~`.
HOME = str(Path.home())
# A leading `$HOME` or `${HOME}`, which the shell expands as `~`.
HOME_VARIABLE = re.compile(r"(?:\$HOME|\$\{HOME\})(?=/|$)")
# The most directories below one another that a walk or `**` descends.
DEPTH = 32
# The most entries that the walk of a program's own glob lists below all its start directories
# (`program_paths`): past it, the walk does not settle what the program matches. The walks of all
# the program globs of one call list at most WALKS times as many (`program_refused`), so that a
# command with many globs stays inside the hooks' time limits.
WALKED = 50000
WALKS = 4
# The most items of the braces of a program's own glob that the walk matches one by one
# (`program_items`): a glob with more matches every path there.
PROGRAM_ITEMS = 16
# The programs that match a glob or a pattern of their own against the names below their start
# directories (`program_globs`), and their options.
FINDS = frozenset({"find", "gfind"})
FIND_LEADING = frozenset({"-H", "-L", "-P", "-E", "-X", "-s", "-x", "-d"})
FIND_TESTS = {
    "-name": "name",
    "-iname": "name",
    "-path": "shown",
    "-ipath": "shown",
    "-wholename": "shown",
    "-iwholename": "shown",
}
FIND_PRINT = frozenset({"-print", "-print0"})
RIPGREPS = frozenset({"rg"})
RG_SHORT = frozenset("ABCEMTdefgjmrt")
RG_LONG = frozenset(
    {
        "--after-context",
        "--before-context",
        "--context",
        "--color",
        "--colors",
        "--context-separator",
        "--dfa-size-limit",
        "--encoding",
        "--engine",
        "--field-context-separator",
        "--field-match-separator",
        "--file",
        "--glob",
        "--iglob",
        "--ignore-file",
        "--max-columns",
        "--max-count",
        "--max-depth",
        "--max-filesize",
        "--path-separator",
        "--pre",
        "--pre-glob",
        "--regex-size-limit",
        "--regexp",
        "--replace",
        "--sort",
        "--sortr",
        "--threads",
        "--type",
        "--type-add",
        "--type-clear",
        "--type-not",
        "--hyperlink-format",
        "--hostname-bin",
    }
)
GREPS = frozenset({"grep", "egrep", "fgrep"})
GREP_SHORT = frozenset("efmABCdD")
GREP_LONG = frozenset(
    {
        "--regexp",
        "--file",
        "--max-count",
        "--after-context",
        "--before-context",
        "--context",
        "--directories",
        "--devices",
        "--include",
        "--exclude",
        "--exclude-dir",
        "--exclude-from",
        "--label",
        "--binary-files",
        "--group-separator",
    }
)
FDS = frozenset({"fd", "fdfind"})
FD_SHORT = frozenset("etEdxXSojc")
FD_LONG = frozenset(
    {
        "--extension",
        "--type",
        "--exclude",
        "--max-depth",
        "--min-depth",
        "--exact-depth",
        "--exec",
        "--exec-batch",
        "--size",
        "--changed-within",
        "--changed-before",
        "--owner",
        "--color",
        "--threads",
        "--base-directory",
        "--search-path",
        "--ignore-file",
        "--format",
        "--max-results",
        "--path-separator",
        "--batch-size",
        "--max-buffer-time",
        "--and",
        "--hyperlink",
    }
)
FD_EXEC = frozenset({"-x", "-X", "--exec", "--exec-batch"})
TREES = frozenset({"tree"})
TREE_SHORT = frozenset("LPIoHT")
TREE_LONG = frozenset(
    {"--filelimit", "--charset", "--timefmt", "--sort", "--gitfile", "--infofile", "--hintro", "--houtro"}
)


@dataclass(frozen=True, slots=True)
class Disk:
    """How the check reads a glob path of a call: with `by_segment`, its cut path as reaching only
    the names that its glob segment matches (`segment_glob`); when it `expands`, as the shell
    expands it against the file system (`on_disk`), a relative one in the working `directories`,
    None when the check cannot place them (`directories`), a wildcard matching a leading dot when
    `dots` (`DOTS`); `loose` when a listing cannot settle the expansion of the word, as after a
    part that can write into its directory first (`Word`); `spent`, the characters of glob parts
    that the textual test has read in the call, or None for no bound of the call (`spent_on`);
    `walked`, the per-glob directory entry cap for program walks (`WALKED`); `expand`, the
    home-expansion helper used by `program_starts` (`expand_path`)."""

    by_segment: bool = False
    expands: bool = False
    directories: tuple[str, ...] | None = None
    dots: bool = False
    loose: bool = False
    spent: list[int] | None = None
    walked: int = WALKED
    expand: Callable[[str], str] | None = None


@dataclass(frozen=True, slots=True)
class ProgramGlob:
    """A pattern that a program matches itself against the paths below its start directories
    (`program_globs`): its text, `pattern`; its `syntax`, a shell glob ("glob"), a text that the
    path holds ("fixed"), or none, which matches every path ("every"); its `target`, what it
    matches: the name of a path ("name"), the path as the program shows it, from the start
    directory as the command names it ("shown"), the path below the start directory ("relative"),
    or the absolute path ("absolute"); and `starts`, the start directories as the command names
    them, each variable resolved where its value is known (`resolved`)."""

    pattern: str
    syntax: str
    target: str
    starts: tuple[str, ...]


@functools.cache
def user_home(user: str) -> str | None:
    """The home directory of `user`, or None when there is no such user."""
    try:
        return pwd.getpwnam(user).pw_dir
    except KeyError:
        return None


def expand_path(raw: str, *, home: str = HOME) -> str:
    """`raw` with a leading `~`, `~user`, `$HOME` or `${HOME}` expanded as the shell expands it."""
    found = HOME_VARIABLE.match(raw)
    if found is not None:
        return home + raw[found.end() :]
    if not raw.startswith("~"):
        return raw
    user = raw[1:].partition("/")[0]
    resolved_home = home if not user else user_home(user)
    if resolved_home is None:
        return raw
    return resolved_home.rstrip("/") + raw[1 + len(user) :] or "/"


def normal(path: str) -> str:
    """The absolute path `path` with each empty name, `.` and `..` resolved as text."""
    names: list[str] = []
    for name in path.split("/"):
        if name == "..":
            if names:
                names.pop()
        elif name not in ("", "."):
            names.append(name)
    return "/" + "/".join(names)


def policy_names(path: str) -> tuple[str, ...]:
    """The lexical and resolved names of an absolute path, keeping either name's restrictions."""
    lexical = normal(path)
    real = paths.place(path, "real").text()
    return (lexical,) if real == lexical else (lexical, real)


def is_directory(path: str) -> bool:
    """Whether `path` is a directory (`paths.is_directory`), not asked below a parent that is none,
    so that the words of one missing directory cost one question; a path of more than NESTED names,
    or with a `..`, is asked whole."""
    parent = posixpath.dirname(path.rstrip("/"))
    whole = parent in ("", "/", path) or path.count("/") > NESTED or ".." in path.split("/")
    return (whole or is_directory(parent)) and paths.is_directory(path)


def program_items(pattern: str) -> list[str] | None:
    """The glob `pattern` and each item of its expansions, as rg and fd read a brace `{a,b}`, so
    that the walk and the full test match no fewer paths than the program; None for a pattern whose
    expansion is too large (TooLargeError) or gives more than PROGRAM_ITEMS items, each of which
    the walk would match against every path, which is then read as one that matches every path."""
    try:
        items = list(dict.fromkeys((pattern, *expansions(pattern))))
    except TooLargeError:
        return None
    return items if len(items) <= PROGRAM_ITEMS else None


def program_matcher(glob: ProgramGlob) -> Callable[[str], bool]:
    """Whether a path text, as `glob.target` gives it, matches the pattern of `glob`, as its
    program matches it, case ignored, so that it matches no fewer paths: a glob's `*` and `?` match
    a leading dot and a `/` too, each item of its braces is matched too (`program_items`), and a
    glob of a relative path that starts with `**/` also matches without it."""
    items = program_items(glob.pattern) if glob.syntax == "glob" else []
    if glob.syntax == "every" or items is None:
        return lambda _text: True
    if glob.syntax == "fixed":
        fixed = glob.pattern.lower()
        return lambda text: fixed in text.lower()
    texts = [item.lstrip("/") for item in items] if glob.target == "relative" else items
    if glob.target == "relative":
        texts = [*texts, *(text[3:] for text in texts if text.startswith("**/"))]
    steps = [each for text in texts for each in glob_step_variants(text, include_non_posix=True)]
    return lambda text: any(stepped(each, text.lower()) for each in steps)


def program_paths(
    start: str,
    shown: str,
    glob: ProgramGlob,
    budget: list[int],
    *,
    walked: int = WALKED,
) -> list[str] | None:
    """The paths at and below the start directory `start`, which the command names `shown`, that
    the pattern of `glob` matches (`program_matcher`), as its program walks them: links followed
    and hidden names included, by each path that reaches a directory, but a link to a directory
    above it, to DEPTH names below `start`; a start that is no directory is the one path. None when
    a directory cannot be listed or holds more than `walked` entries, which lowers `budget` by
    `walked + 1`, the walk passes DEPTH, or the listings pass `budget`."""
    matches = program_matcher(glob)

    def target(path: str, display: str, relative: str) -> str:
        """The text of the path that the pattern matches."""
        if glob.target == "name":
            return path.rsplit("/", 1)[-1]
        if glob.target == "absolute":
            return normal(path)
        return display if glob.target == "shown" else relative

    found = [start] if matches(target(normal(start), shown, "")) else []
    if not is_directory(start):
        return found
    # A directory is walked by each path that reaches it, so that a pattern of the path, as
    # `-path '*/keys/*'`, meets the path that the program shows, also after a link to it.
    above: frozenset[tuple[int, int]] = frozenset()
    todo = [(start.rstrip("/"), shown.rstrip("/") or shown, "", 0, above)]
    while todo:
        directory, display, relative, depth, above = todo.pop()
        key = paths.identity(directory or "/")
        if key in above:
            continue
        inside = above if key is None else above | {key}
        entries = paths.typed_entries(directory or "/", walked)
        # A directory past the cap has had `walked + 1` entries read, which count too, so that
        # starts past it cannot list without bound; one that cannot be listed counts as such.
        budget[0] -= walked + 1 if entries is None else len(entries)
        if entries is None or budget[0] < 0:
            return None
        for name, is_dir, _itself in entries:
            path = f"{directory}/{name}"
            inner = f"{relative}/{name}".lstrip("/")
            looked = f"{display}/{name}"
            if matches(target(path, looked, inner)):
                found.append(path)
            if is_dir:
                if depth >= DEPTH:
                    return None
                todo.append((path, looked, inner, depth + 1, inside))
    return found


def _bracket_admits_slash(token: str) -> bool:
    """Whether a closed positive bracket token `[...]` can match `/`."""
    if not (token.startswith("[") and token.endswith("]")):
        return False
    body = token[1:-1]
    if not body or body[0] in ("!", "^"):
        return False
    if "/" in body:
        return True
    index = 0
    while index + 2 < len(body):
        if body[index + 1] == "-":
            if body[index] <= "/" <= body[index + 2]:
                return True
            index += 3
        else:
            index += 1
    return False


def _rewrite_program_tokens(tokens: list[str], *, for_path: bool) -> str:
    """Translate pre-tokenized program glob pieces into a form safe for slash-bounded `overlaps`."""
    out: list[str] = []
    for token in tokens:
        is_bracket = token.startswith("[") and token.endswith("]")
        if for_path:
            if token in ("*", "?") or (is_bracket and ("/" in token or _bracket_admits_slash(token))):
                out.append(DEEP)
            elif is_bracket and "[" in token[1:-1]:
                out.append("?")
            else:
                out.append(token)
        elif is_bracket and ("/" in token or "[" in token[1:-1]):
            out.append("?")
        else:
            out.append(token)
    return "".join(out)


def program_free_texts(glob: ProgramGlob, bases: list[str]) -> list[str]:
    """The absolute globs that the full test reads for the program glob `glob` below each directory
    of `bases`: the start itself and any descendant for a pattern of every path, any name below it
    for a pattern whose braces expand too far, any name that holds the text of a fixed one; a glob
    of a path with each `*`, `?` and slash-containing bracket as DEEP, any text, after any text
    below the directory; for a glob, each item of its braces too (`program_items`)."""
    if glob.syntax == "every":
        return [text for base in bases for text in (base, base.rstrip("/") + "/" + DEEP)]
    items = program_items(glob.pattern) if glob.syntax == "glob" else []
    if items is None:
        names = [DOT_STAR]
    elif glob.syntax == "fixed":
        names = [DOT_STAR + re.sub(r"([*?\[\\])", r"\\\1", glob.pattern) + DOT_STAR]
    elif glob.target != "name":
        patterns = list(
            dict.fromkeys(
                _rewrite_program_tokens(tokens, for_path=True)
                for item in items
                for tokens in glob_token_variants(item, stop_slash=False, include_non_posix=True)
            )
        )
        return [f"{base}/{DEEP}{pattern}" for base in bases for pattern in patterns]
    else:
        names = list(
            dict.fromkeys(
                _rewrite_program_tokens(tokens, for_path=False)
                for item in items
                for tokens in glob_token_variants(item, stop_slash=False, include_non_posix=True)
            )
        )
    return [text for base in bases for name in names for text in (f"{base}/{name}", f"{base}/{DEEP}/{name}")]


def program_starts(
    glob: ProgramGlob,
    disk: Disk,
    *,
    expand: Callable[[str], str] | None = None,
) -> tuple[list[tuple[str, str]], list[str]]:
    """(each start directory of `glob` that the check places and that exists, as an absolute path
    and as the command names it, a relative one in each of `disk.directories`; the directories
    below which the pattern gets the full test: "/" DEEP, any directory, for each start that the
    check cannot place, one with a variable that is left, a substitution or a `~user` that is no
    user; and, for a pattern of wildcards alone, a relative start after a move that the check
    cannot place, as "/" DEEP, and a start that does not exist, where a glob word gets the full
    test too)."""
    placed: list[tuple[str, str]] = []
    unplaced: list[str] = []
    expander = expand or disk.expand or expand_path
    alone = glob.syntax == "every" or (
        glob.syntax == "glob" and wildcards_only("/" + glob.pattern, stop_slash=False, include_non_posix=True)
    )
    for start in glob.starts:
        text = expander(start)
        if any(char in text for char in "$`") or text.startswith("~"):
            unplaced.append("/" + DEEP)
        elif text.startswith("/"):
            placed.append((text, text))
        elif disk.directories is None:
            unplaced.extend(["/" + DEEP] if alone else [])
        else:
            shown = text[2:] if isinstance(start, LiteralTilde) else text
            placed.extend((directory + "/" + text, shown) for directory in disk.directories)
    starts = [(path, shown) for path, shown in placed if paths.names_file(path)]
    if alone:
        unplaced.extend(
            name for path, _shown in placed if not paths.names_file(path) for name in policy_names(path)
        )
    return starts, unplaced


def _match_walked_paths(
    found: list[str] | None,
    kind: str,
    rules: tuple[Rule, ...],
) -> str | None:
    """Return a refusal reason if any concrete path in `found` matches `rules`."""
    for path in found or ():
        for checked in policy_names(path):
            for name, pattern, _prefix in rules:
                if pattern.fullmatch(checked):
                    return (
                        f"{checked} matches the {kind} rule {name}, and the command's own pattern reaches it"
                    )
    return None


def _match_free_texts(
    glob: ProgramGlob,
    bases: list[str],
    kind: str,
    rules: tuple[Rule, ...],
) -> str | None:
    """Return a refusal reason if any fallback glob in `program_free_texts(glob, bases)` matches."""
    for text in program_free_texts(glob, list(dict.fromkeys(bases))):
        shape = collapsed(text)
        if fitted(shape) == TOO_LONG:
            return (
                f"{shape[:SHOWN]}… holds a glob name longer than {LONGEST_NAME} characters, which the check "
                "does not read"
            )
        is_literal = not WILDCARD.search(shape)
        for name, pattern, _prefix in rules:
            if is_literal and glob.syntax == "every" and pattern.fullmatch(shape):
                return f"{shape} matches the {kind} rule {name}, and the command's walk may reach it"
            if named_glob(name, pattern.pattern) and overlaps(shape, name, free=True, dots=True):
                return (
                    f"the command's walk may reach the {kind} rule {name}, and the check cannot list it"
                    if glob.syntax == "every"
                    else f"the command's own pattern {glob.pattern[:SHOWN]} can match a name that the {kind} "
                    f"rule {name} covers, and the check cannot list what it reaches"
                )
    return None


def program_refused(
    glob: ProgramGlob,
    disk: Disk,
    named: tuple[str, tuple[Rule, ...]],
    spent: list[int] | None,
    left: list[int],
) -> str | None:
    """The reason that the rules of `named` refuse a path that the program glob `glob` reaches, or
    None. Each start directory that the check places (`program_starts`) is walked as its program
    walks it (`program_paths`), within `disk.walked` entries in all and within the entries `left`
    to the walks of the call, which it lowers, and each path that the pattern matches is checked.
    Where the walk does not settle what the program matches, a start that it cannot place, or a cap
    or DEPTH reached, the pattern gets the full textual test below that start, or below any
    directory (`program_free_texts`); below a start that does not exist, only a pattern of
    wildcards alone gets it (`program_starts`)."""
    kind, rules = named
    costly = spent_on(glob.pattern, 0, spent)
    if costly is not None:
        return costly
    starts, bases = program_starts(glob, disk)
    allowed = min(disk.walked, left[0])
    budget = [allowed]
    for start, shown in dict.fromkeys(starts):
        found = program_paths(start, shown, glob, budget, walked=disk.walked) if budget[0] > 0 else None
        if found is None:
            bases.extend(policy_names(start))
        hit = _match_walked_paths(found, kind, rules)
        if hit is not None:
            return hit
    left[0] = max(0, left[0] - (allowed - budget[0]))
    return _match_free_texts(glob, bases, kind, rules)


def option_words(
    arguments: list[str], short: frozenset[str], long: frozenset[str]
) -> tuple[list[tuple[str, str, int]], list[tuple[str, int]]]:
    """(each option of `arguments` with its value and the index of the word that holds the value,
    each operand with its index), as a program reads them: a long option takes its value after a
    `=`, or as the next word when it is one of `long`; a cluster of short options ends at the
    first of `short`, whose value is the rest of the word, a `=` before it dropped, as rg and fd
    read `-g=x`, or the next word; `--` ends the options."""
    options: list[tuple[str, str, int]] = []
    operands: list[tuple[str, int]] = []
    index, ended = 0, False
    while index < len(arguments):
        word = arguments[index]
        if ended or not word.startswith("-") or word == "-":
            operands.append((word, index))
        elif word == "--":
            ended = True
        elif word.startswith("--"):
            name, equals, value = word.partition("=")
            if not equals and name in long and index + 1 < len(arguments):
                index += 1
                value = arguments[index]
            options.append((name, value, index))
        else:
            for at in range(1, len(word)):
                letter = "-" + word[at]
                if word[at] not in short:
                    options.append((letter, "", index))
                    continue
                if at + 1 == len(word) and index + 1 < len(arguments):
                    index += 1
                    options.append((letter, arguments[index], index))
                else:
                    options.append((letter, word[at + 1 :].removeprefix("="), index))
                break
        index += 1
    return options, operands


def find_globs(arguments: list[str]) -> list[tuple[ProgramGlob, int]]:
    """The path selection of `find` (`program_globs`). A conjunction of positive name and path
    tests, with implicit printing or a trailing print, can restrict the selection. For any other
    expression, check every path below the starts: a test may be negated, in a different branch,
    or evaluated after an action. With no expression, the implicit print selects every path."""
    index = 0
    starts: list[str] = []
    while index < len(arguments):
        word = arguments[index]
        if word in FIND_LEADING or (word.startswith("-O") and word[2:].isdigit()):
            index += 1
        elif word in ("-D", "-f") and index + 1 < len(arguments):
            if word == "-f":
                starts.append(arguments[index + 1])
            index += 2
        elif word == "--":
            index += 1
            break
        else:
            break
    while (
        index < len(arguments)
        and not arguments[index].startswith("-")
        and arguments[index] not in ("(", "!", ")", ",")
    ):
        starts.append(arguments[index])
        index += 1
    roots = tuple(starts or ["."])
    # An expanded start can select directories below paths that are not present in the text.
    if any(re.search(r"[*?\[{]", start) for start in roots):
        roots = ("$",)
    expression = arguments[index:]
    found: list[tuple[ProgramGlob, int]] = []
    while index + 1 < len(arguments) and arguments[index] in FIND_TESTS:
        pattern = arguments[index + 1]
        if re.search(r"[$`\[]", pattern) or (
            not isinstance(pattern, Quoted) and re.search(r"[*?{}~]", pattern)
        ):
            break
        found.append((ProgramGlob(pattern, "glob", FIND_TESTS[arguments[index]], roots), index + 1))
        index += 2
    if found and (
        index == len(arguments) or (arguments[index] in FIND_PRINT and index == len(arguments) - 1)
    ):
        return found
    if any(word == "-files0-from" or word.startswith("-files0-from=") for word in expression):
        # The list may name any path. The guard does not read it or consume stdin.
        roots = ("$",)
    return [(ProgramGlob("", "every", "shown", roots), -1)]


def tree_globs(arguments: list[str]) -> list[tuple[ProgramGlob, int]]:
    """The patterns of the `tree` with the words `arguments` (`program_globs`): each alternative of
    a `-P`, which tree separates with `|`, a glob of the name; the starts are its operands, `.`
    when there is none."""
    options, operands = option_words(arguments, TREE_SHORT, TREE_LONG)
    starts = tuple(word for word, _index in operands) or (".",)
    return [
        (ProgramGlob(item, "glob", "name", starts), index)
        for name, value, index in options
        if name == "-P"
        for item in value.split("|")
        if item
    ]


def _search_targets(value: str) -> tuple[str, ...]:
    """Classify a `rg`/`grep` glob as `'relative'`, `'name'`, or both."""
    has_sep = False
    has_bracket_slash = False
    for tokens in glob_token_variants(value, stop_slash=False, include_non_posix=True):
        if any(token in ("/", "\\/") for token in tokens):
            has_sep = True
            break
        if any(_bracket_admits_slash(token) for token in tokens):
            has_bracket_slash = True
    if has_sep:
        return ("relative",)
    if has_bracket_slash:
        return ("relative", "name")
    return ("name",)


def search_globs(arguments: list[str], *, ripgrep: bool) -> list[tuple[ProgramGlob, int]]:
    """The globs of the `rg` (`ripgrep`) or the `grep` with the words `arguments`
    (`program_globs`): rg's positive `-g`, `--glob` and `--iglob`, and grep's `--include` when it
    limits unmatched files. A recursive search without an inclusion constraint matches every path,
    because exclusions and ignore rules do not narrow the guard's check. The starts are the path
    operands other than stdin, or `.` for an implicit recursive start."""
    if ripgrep and arguments == ["--type-list"]:
        return []
    options, operands = option_words(
        arguments, *((RG_SHORT, RG_LONG) if ripgrep else (GREP_SHORT, GREP_LONG))
    )
    names = {name for name, _value, _index in options}
    given = bool(names & {"-e", "--regexp", "-f", "--file"}) or (ripgrep and "--files" in names)
    below = (
        ripgrep
        or bool(names & {"-r", "-R", "--recursive", "--dereference-recursive"})
        or any(
            name in {"-d", "--directories"} and value and "recurse".startswith(value)
            for name, value, _index in options
        )
    )
    roots = operands[0 if given else 1 :]
    starts = tuple(word for word, _index in roots if word != "-") if roots else ((".",) if below else ())
    if not starts:
        return []
    taken = {"-g", "--glob", "--iglob"} if ripgrep else {"--include"}
    globs = [
        (ProgramGlob(value, "glob", target, starts), index)
        for name, value, index in options
        if name in taken and value and not (ripgrep and value.startswith("!"))
        for target in _search_targets(value)
    ]
    if not ripgrep and below:
        # GNU grep searches unmatched files when the first file filter is an exclusion.
        first_filter = next(
            (name for name, _, _ in options if name in {"--include", "--exclude", "--exclude-from"}), None
        )
        if first_filter != "--include":
            globs = []
    return globs or ([(ProgramGlob("", "every", "name", starts), -1)] if below else [])


def fd_globs(arguments: list[str]) -> list[tuple[ProgramGlob, int]]:
    """The pattern of the `fd` with the words `arguments` (`program_globs`), its options read up to
    an option of FD_EXEC: a glob when `-g` is later than any `--regex`, a text with `-F`, a regular
    expression else, read as a text when it has no regex metacharacters and as every path when it
    does. With no pattern, match every path or a glob `*.<ext>` for each `-e`. Match the name, or
    the absolute path with `-p`. The starts are the operands after the pattern and each
    `--search-path`, each relative one below a `--base-directory`, and `.` when there is none."""
    cut = next((at for at, word in enumerate(arguments) if word in FD_EXEC), len(arguments))
    options, operands = option_words(arguments[:cut], FD_SHORT, FD_LONG)
    values = [(name, value) for name, value, _index in options]
    names = {name for name, _value in values}
    base = next((value for name, value in values if name == "--base-directory"), "")
    starts = [word for word, _index in operands[1:]] + [
        value for name, value in values if name == "--search-path"
    ]
    starts = [
        start if not base or start.startswith(("/", "~")) else f"{base}/{start}" for start in starts or ["."]
    ]
    target = "absolute" if names & {"-p", "--full-path"} else "name"
    pattern, at = operands[0] if operands else ("", -1)
    if not pattern:
        extensions = [value for name, value in values if name in ("-e", "--extension")]
        found = [ProgramGlob(f"*.{ext.lstrip('.')}", "glob", "name", tuple(starts)) for ext in extensions]
        return [(glob, at) for glob in found or [ProgramGlob("", "every", target, tuple(starts))]]
    # fd's glob and regex flags override each other; fixed strings is independent of --regex.
    mode = next((name for name, _value in reversed(values) if name in {"-g", "--glob", "--regex"}), None)
    if mode in {"-g", "--glob"}:
        syntax = "glob"
    elif names & {"-F", "--fixed-strings"} or re.search(r"[.^$*+?()\[\]{}|\\]", pattern) is None:
        syntax = "fixed"
    else:
        syntax = "every"
    return [(ProgramGlob(pattern, syntax, target, tuple(starts)), at)]


def program_globs(
    seq: list[tuple[bool, str]], states: list[dict[str, str | None]], names: frozenset[str]
) -> list[tuple[ProgramGlob, int]]:
    """(each pattern that a program of a part of `seq` matches itself, the index of the word that
    holds it in `seq`): of `find` (`find_globs`), `rg` and `grep` (`search_globs`), `fd`
    (`fd_globs`) and `tree` (`tree_globs`), each start directory with its variables resolved by the
    values of `states` (`resolved`), those of `names` left."""
    found: list[tuple[ProgramGlob, int]] = []
    for part in simple_parts(seq):
        words = [seq[index][1] for index in part]
        at = command_word(words)
        if at is None:
            continue
        name = program(words[at])
        arguments = words[at + 1 :]
        if name in FINDS:
            globs = find_globs(arguments)
        elif name in RIPGREPS or name in GREPS:
            globs = search_globs(arguments, ripgrep=name in RIPGREPS)
        elif name in FDS:
            globs = fd_globs(arguments)
        elif name in TREES:
            globs = tree_globs(arguments)
        else:
            continue
        values = states[part[0]]
        for glob, index in globs:
            starts = tuple(resolved(start, values, names) for start in glob.starts)
            found.append((replace(glob, starts=starts), part[at + 1 + index] if index >= 0 else -1))
    return found
