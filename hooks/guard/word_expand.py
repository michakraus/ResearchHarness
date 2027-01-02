"""Shell word expansion, extended-glob rewriting, parameter defaults, and substitution scanning.

Handles brace/sequence expansion, zsh `(a|b)` groups and bash extglobs, zsh `extendedglob`
repetition (`a#`) and negation (`^a`), parameter default expansion (`${x:-word}`), bounded
fallback globbing (`starred`), and iterative command-substitution, heredoc, arithmetic, and
command-segment scanning.
"""

import functools
import itertools
import math
import os
import re
from dataclasses import dataclass

from .glob_match import DEEP, DOT_STAR, NESTED, WILDCARD, BracketMemo, bracket_end, glob_tokens
from .shell import ANSI_C_BODY, REDIRECTION, SIGNAL, TRAP_OPTIONS, Quoted, Tokens, command_word, script_of

# A word of a command as the path list checks it (`command_words`): its text, whether the call reads
# below it (wide), and whether the check cannot settle the expansion of its glob by a listing
# (loose): a part before it can write or move where the check cannot follow (`loosened`), or a
# program that the check does not list (`program_globs`) matches the glob itself.
type Word = tuple[str, bool, bool]
type Heredoc = tuple[str, bool, bool]

# The most items of the expansion of one word (`expansions`), the longest word that is expanded, and
# the most braces and groups of one: a word beyond any is checked whole, as a wide path, and as the
# globs that together match each item of its expansion (`starred`), with its groups unexpanded.
ITEMS = 256
LONGEST = 1024
# A brace sequence of two integers or two characters, with an optional step: `{1..9}`, `{a..e..2}`.
NUMBERS = re.compile(r"(-?\d+)\.\.(-?\d+)(?:\.\.(-?\d+))?")
LETTERS = re.compile(r"(.)\.\.(.)(?:\.\.(-?\d+))?", re.DOTALL)
# A zsh group without a group inside it, `(a|b)`, with the mark of a bash `extglob` before it.
GROUP = re.compile(r"([?*+@!]?)\(([^()]*)\)")
# The start of a parameter expansion whose word the shell gives in some case, `${name<op>word}` with
# the op `:-`, `-`, `:=`, `=`, `:+`, `+`, `:?` or `?`, up to its word (`defaulted`): zsh's flags
# `(...)`, a `!`, `#`, `^`, `=` or `~` before the name, a nested `${...}` as the name, and a
# subscript.
PARAMETER = re.compile(
    r"\$\{(?:\([^()]*\))?[!#^=~]*(?:[A-Za-z_][A-Za-z0-9_]*|[0-9]+|[@*#?$!-]|\$\{[^{}]*\})(?:\[[^\]]*\])?:?[-=+?]"
)
# The characters that end a run of a command in which a zsh group can stand (`grouped`).
RUN_BREAK = re.compile(r"[\s;&<>`\\]+")
# The depth of command substitutions and scripts inside one another that the path list reads; the
# words of a deeper text are its FALLBACK words, each checked as a wide path.
NESTING = 8
# The characters at which the reading of substitutions (`scanned`) stops to look.
SCAN_STOP = re.compile(r"[\\'\"`$()#<\n]")
# A heredoc operator and its delimiter word, as `scanned` reads it.
HEREDOC_WORD = re.compile(r"<<(-?)[ \t]*([^\s;&|<>()]+)")
# The reserved words after which a command starts (`at_command`).
COMMAND_LEAD = frozenset({"!", "do", "then", "else", "elif", "if", "while", "until", "for", "time"})
# The reserved words that open and close a `case`, whose patterns end at a `)`.
CASE_WORD = re.compile(r"(?<![\w.-])(case|esac)(?![\w.-])")
# The escapes that the shell removes from the body of a backquote before it runs it.
BACKQUOTE_ESCAPE = re.compile(r"\\([\\`$\"])")
# An unquoted `^`, outside a single or a double quote and not escaped (`carets`).
CARET = re.compile(r"\\.|'[^']*'|\"(?:\\.|[^\"\\])*\"|\^", re.DOTALL)
# A variable of a glob word, `$NAME` or `${NAME}` (`resolved`).
VARIABLE = re.compile(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))")
# The variables that the shell sets itself, whose value in the guard's environment is not the
# shell's.
SHELL_SET = frozenset({"PWD", "OLDPWD", "_", "SHLVL", "RANDOM", "SECONDS", "LINENO", "PPID", "IFS"})
# Maximum aggregate characters retained across all segments of one `segments()` call; past this
# `segments()` raises `TooLargeError` and `ruled()` fails closed.
SEGMENT_TEXT_LIMIT = 4 * 1024 * 1024
# Prefix offset past `./~` when searching for zsh `a~b` negation on a protected literal tilde.
_LITERAL_TILDE_OFFSET = 3


class TooLargeError(Exception):
    """An expansion of more than ITEMS items, or of a word longer than LONGEST."""


class LiteralTilde(str):
    """A word with `./` added to protect a leading tilde introduced by substitution."""

    __slots__ = ()


class QuotedLiteralTilde(Quoted, LiteralTilde):
    """A protected tilde in a word that the lexer marked as quoted."""

    __slots__ = ()


def variable_word(text: str, out: str) -> str:
    """Keep quote and tilde provenance after replacing part of a shell word."""
    quoted = isinstance(text, Quoted)
    if out.startswith("~") and not text.startswith("~"):
        out = "./" + out
    elif not isinstance(text, LiteralTilde):
        return Quoted(out) if quoted else out
    return QuotedLiteralTilde(out) if quoted else LiteralTilde(out)


def resolved(text: str, values: dict[str, str | None], names: frozenset[str]) -> str:
    """`text` with each variable (VARIABLE) whose value is known replaced by it: the value of
    `values`, else of the guard's environment, which the frontend's shell inherits, but for a name
    of `names` (`unknowable`) and one that the shell sets itself (SHELL_SET)."""
    if "$" not in text:
        return text

    def value(found: re.Match[str]) -> str:
        name = found.group(1) or found.group(2)
        if name in names or name in SHELL_SET:
            return found.group()
        known = values[name] if name in values else os.environ.get(name)
        return found.group() if known is None else known

    out = VARIABLE.sub(value, text)
    return text if out == text else variable_word(text, out)


def sequence(body: str) -> list[str] | None:
    """The items of the brace sequence `body`, two integers or two characters with an optional step,
    as bash gives them, an integer padded with zeros to the width of the wider end when either end
    has a leading zero; None when `body` is no sequence. Raises TooLargeError beyond ITEMS items."""
    numbers = NUMBERS.fullmatch(body)
    found = numbers or LETTERS.fullmatch(body)
    if found is None:
        return None
    if len(body) > LONGEST:
        raise TooLargeError(body)
    ends = found.group(1), found.group(2)
    first, last = (int(ends[0]), int(ends[1])) if numbers else (ord(ends[0]), ord(ends[1]))
    step = abs(int(found.group(3) or "1")) or 1
    count = abs(last - first) // step + 1
    if count > ITEMS:
        raise TooLargeError(body)
    values = [first + (step if last >= first else -step) * k for k in range(count)]
    if not numbers:
        return [chr(value) for value in values]
    width = max(map(len, ends)) if any(re.match(r"-?0\d", end) for end in ends) else 0
    return [str(value).zfill(width) for value in values]


def brace(word: str, start: int) -> tuple[int, list[str]] | None:
    """(the index after the `}` that closes the `{` at `start` of `word`, the items of that brace),
    or None when no `}` closes it, or when its body holds no `,` outside an inner brace and is no
    sequence: the shell leaves such a brace as it is."""
    depth = 0
    commas: list[int] = []
    for index in range(start, len(word)):
        char = word[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                if commas:
                    bounds = [start, *commas, index]
                    return index + 1, [word[a + 1 : b] for a, b in itertools.pairwise(bounds)]
                items = sequence(word[start + 1 : index])
                return None if items is None else (index + 1, items)
        elif char == "," and depth == 1:
            commas.append(index)
    return None


def braces(word: str) -> list[str]:
    """The items of the brace expansion of `word`, as bash and zsh give them: the first brace that
    expands, then the braces of each item in turn; `[word]` when no brace expands. A `{` right after
    a `$` opens a parameter expansion. Raises TooLargeError beyond ITEMS items."""
    start = word.find("{")
    while start >= 0:
        found = None if start and word[start - 1] == "$" else brace(word, start)
        if found is not None:
            end, items = found
            out: list[str] = []
            for item in items:
                out.extend(braces(word[:start] + item + word[end:]))
                if len(out) > ITEMS:
                    raise TooLargeError(word)
            return out
        start = word.find("{", start + 1)
    return [word]


def alternatives(word: str) -> list[str]:
    """The texts that the zsh groups of `word` give, the innermost group first: each alternative of
    a group `(a|b)`, and the empty text, since a group can be a glob qualifier or a bash `extglob`
    that matches nothing, each with and without the `extglob` mark before it; and a `*` for a group
    that repeats or negates, `*(...)`, `+(...)` and `!(...)`, which matches more than its
    alternatives. Raises TooLargeError beyond ITEMS items."""
    found = GROUP.search(word)
    if found is None:
        return [word]
    head, tail = word[: found.start()], word[found.end() :]
    out: list[str] = alternatives(head + "*" + tail) if found.group(1) in ("*", "+", "!") else []
    for option in dict.fromkeys([*found.group(2).split("|"), ""]):
        for mark in dict.fromkeys((found.group(1), "")):
            out.extend(alternatives(head + mark + option + tail))
            if len(out) > ITEMS:
                raise TooLargeError(word)
    return out


def expansions(word: str) -> list[str]:
    """The items of `word` after its brace expansion (`braces`) and its zsh groups (`alternatives`).
    Raises TooLargeError beyond ITEMS items, for a word longer than LONGEST that holds a brace or a
    group, and for one with more than NESTED braces or groups, so that the recursion stays shallow."""
    if ("{" in word or "(" in word) and (
        len(word) > LONGEST or word.count("{") > NESTED or word.count("(") > NESTED
    ):
        raise TooLargeError(word)
    items = [found for item in braces(word) for found in alternatives(item)]
    if len(items) > ITEMS:
        raise TooLargeError(word)
    return items


def repeated(item: str, *, escape: bool = True) -> str:
    """`item` with each character or bracket expression that zsh's `extendedglob` repeats, `x#` or
    `x##`, and its `#` as a `*`: a bracket expression `[...]` scanned by `bracket_end` without
    crossing `/`, an escaped character other than a newline, or any character but `#` and `/`, each
    before a run of `#`."""
    if "#" not in item:
        return item
    memo = BracketMemo()
    out: list[str] = []
    index = 0
    while index < len(item):
        char = item[index]
        close = bracket_end(item, index, stop_slash=True, escape=escape, memo=memo) if char == "[" else -1
        if close >= 0 and item.startswith("#", close + 1):
            end = close + 1
        elif char == "\\" and index + 2 < len(item) and item[index + 1] != "\n" and item[index + 2] == "#":
            end = index + 2
        elif char not in "#/" and item.startswith("#", index + 1):
            end = index + 1
        else:
            out.append(char)
            index += 1
            continue
        while end < len(item) and item[end] == "#":
            end += 1
        out.append("*")
        index = end
    return "".join(out)


def negated(item: str, *, escape: bool = True) -> str:
    """`item` with each name that holds a `^` outside a bracket expression and an escape, which
    zsh's `extendedglob` reads as a pattern that matches any text but the rest of the name, cut at
    that `^` and ended with a `*` (`glob_tokens`): `^a.py` as `*`, `s^x` as `s*`."""
    if "^" not in item:
        return item
    names: list[str] = []
    for name in item.split("/"):
        tokens = glob_tokens(name, escape=escape) if "^" in name else []
        names.append("".join(tokens[: tokens.index("^")]) + "*" if "^" in tokens else name)
    return "/".join(names)


def carets(command: str) -> bool:
    """Whether `command` holds a `^` outside a single or a double quote and not escaped, so that a
    quoted word of it can hold a `^` that zsh reads as a pattern, as in `^'a.py'` and `s^'x'`."""
    return "^" in command and any(found.group() == "^" for found in CARET.finditer(command))


def word_texts(
    text: str, *, excluding: bool, negation: bool = False, literal_lead: bool = False
) -> tuple[list[str], bool]:
    """(the texts of the word `text` that the path list checks, whether its expansion is too large):
    the word, and each item of its expansions, each also with each name that holds a `^` cut there
    and ended with a `*` when `negation` (`negated`); of each, its parts that `=`, `:`, `,` or `#`
    separate and the glob with each character that zsh's `extendedglob` repeats, `x#` or `x##`, as
    a `*` (`repeated`), or, when `excluding`, its cut at the first `#`; and of each such text, its
    cut at a `~` that is not its first character, where zsh's `extendedglob` ends a pattern
    (`a~b`)."""
    try:
        items, large = expansions(text), False
    except TooLargeError:
        items, large = [], True
    seeds = dict.fromkeys((text, *items))
    if negation:
        extras = [negated(item) for item in seeds]
        extras.extend(
            negated(item, escape=False) for item in seeds if "[" in item and "\\" in item and "^" in item
        )
        seeds.update(dict.fromkeys(extras))
    found: dict[str, None] = {}
    for item in seeds:
        if excluding:
            parts: tuple[str, ...] = (item, item.split("#", 1)[0])
        else:
            rep_alt = (repeated(item, escape=False),) if "[" in item and "\\" in item and "#" in item else ()
            parts = (item, repeated(item), *rep_alt, *re.split(r"[=:,#]", item))
        for part in parts:
            found[part] = None
            tilde = part.find("~", _LITERAL_TILDE_OFFSET if literal_lead and part.startswith("./~") else 1)
            if tilde > 0:
                found[part[:tilde]] = None
    found.pop("", None)
    return list(found), large


def int_width(text: str) -> int:
    """Decimal character width of an integer literal without leading-zero padding."""
    return 1 if text == "-0" else len(text)


def group_has_slash(body: str) -> bool:
    """Whether any item of the brace group `{body}` can hold a `/`."""
    if NUMBERS.fullmatch(body) is not None:
        return False
    letters = LETTERS.fullmatch(body)
    if letters is not None:
        low, high = sorted((ord(letters.group(1)), ord(letters.group(2))))
        return low <= ord("/") <= high
    return "/" in body


def group_globs(body: str) -> list[str]:
    """The globs that stand for the brace group `{body}` in `starred`, which together match each of
    its items: for a sequence of integers, one `[-0-9]` per character, one glob for each width of
    an item (or DOT_STAR past ITEMS widths); for a sequence of characters between two letters,
    digits or `_`, the bracket of its range; for any other group, DOT_STAR, each with a `/` and a
    DOT_STAR after it once for each `/` that an item can hold (or DEEP past ITEMS slashes)."""
    numbers = NUMBERS.fullmatch(body)
    if numbers is not None:
        ends = numbers.group(1), numbers.group(2)
        width = max(map(len, ends)) if any(re.match(r"-?0\d", end) for end in ends) else 0
        low_width = max(width, 1)
        widest = max(width, *(int_width(end) for end in ends))
        if widest - low_width + 1 > ITEMS:
            return [DOT_STAR]
        return ["[-0-9]" * size for size in range(low_width, widest + 1)]
    letters = LETTERS.fullmatch(body)
    if letters is not None:
        low, high = sorted((ord(letters.group(1)), ord(letters.group(2))))
        if all(
            chr(code).isascii() and (chr(code).isalnum() or chr(code) == "_") for code in range(low, high + 1)
        ):
            return [f"[{chr(low)}-{chr(high)}]"]
        slashes = int(low <= ord("/") <= high)
    else:
        slashes = body.count("/")
        if slashes >= ITEMS:
            return [DEEP]
    return [DOT_STAR + ("/" + DOT_STAR) * count for count in range(slashes + 1)]


def brace_pairs(word: str) -> dict[int, tuple[int, bool]]:
    """(the index of the `}` that closes it, whether a `,` stands in it outside an inner brace) of
    each `{` of `word` that a `}` closes, found in one pass."""
    pairs: dict[int, tuple[int, bool]] = {}
    open_braces: list[tuple[int, bool]] = []
    for found in re.finditer(r"[{},]", word):
        char = found.group()
        if char == "{":
            open_braces.append((found.start(), False))
        elif open_braces and char == ",":
            open_braces[-1] = (open_braces[-1][0], True)
        elif open_braces:
            start, comma = open_braces.pop()
            pairs[start] = (found.start(), comma)
    return pairs


def starred(word: str) -> list[str]:
    """The globs that together match each item of the expansion of `word` (`expansions`), for a word
    whose expansion is too large: each brace group that expands, the outermost ones, as `brace`
    reads them, replaced by one of its globs (`group_globs`), and then each zsh group by DOT_STAR,
    to NESTED groups inside one another. When the globs of the groups make more than ITEMS words, or
    the word is longer than LONGEST, one word, with DEEP for each group whose items can hold a `/`
    and DOT_STAR for any other."""
    too_long = len(word) > LONGEST
    pairs = brace_pairs(word)
    texts: list[str] = []
    groups: list[list[str]] = []
    start = end = 0
    while (start := word.find("{", start)) >= 0:
        close, comma = pairs.get(start, (-1, False))
        placed = close >= 0 and not (start and word[start - 1] == "$")
        if not (
            placed
            and (
                comma
                or NUMBERS.fullmatch(word, start + 1, close)
                or LETTERS.fullmatch(word, start + 1, close)
            )
        ):
            start += 1
            continue
        texts.append(word[end:start])
        body = word[start + 1 : close]
        groups.append(([DEEP] if group_has_slash(body) else [DOT_STAR]) if too_long else group_globs(body))
        start = end = close + 1
    texts.append(word[end:])
    if not too_long and math.prod(map(len, groups)) > ITEMS:
        groups = [
            [DEEP if any("/" in glob or DEEP in glob for glob in globs) else DOT_STAR] for globs in groups
        ]
    globs = [
        "".join(itertools.chain.from_iterable(zip(texts, (*choice, ""), strict=True)))
        for choice in itertools.product(*groups)
    ]
    out: list[str] = []
    for glob in globs:
        text = glob
        for _level in range(NESTED + 1):
            text, count = GROUP.subn(DOT_STAR, text)
            if not count:
                break
        out.append(text)
    return list(dict.fromkeys(out))


def all_defaulted(text: str) -> str:
    """`text` with each parameter expansion `${name<op>word}` (PARAMETER) replaced by its `word`,
    found in one pass."""
    heads = {found.start() + 1: found.end() for found in PARAMETER.finditer(text)}
    pieces: list[str] = []
    last = 0
    open_braces: list[bool] = []
    for found in re.finditer(r"[{}]", text):
        index = found.start()
        if index < last:
            continue
        if found.group() == "{":
            head = heads.get(index)
            if head is not None:
                pieces.append(text[last : index - 1])
                last = head
            open_braces.append(head is not None)
        elif open_braces and open_braces.pop():
            pieces.append(text[last:index])
            last = index + 1
    pieces.append(text[last:])
    return "".join(pieces)


def defaulted(text: str, start: int = 0, out: list[str] | None = None) -> list[str]:
    """The texts of `text` with a parameter expansion `${name<op>word}` (PARAMETER), from `start`
    on, replaced by its `word`, the text that the shell gives for an unset, an empty or a set
    parameter: each such expansion in turn, with the ones before it replaced or not, an expansion
    in its word too; at most ITEMS texts, added to `out`. Of a text longer than LONGEST, the one
    text with each of them replaced (`all_defaulted`)."""
    if len(text) > LONGEST and out is None:
        replaced = all_defaulted(text)
        return [replaced] if replaced != text else []
    out = [] if out is None else out
    found = PARAMETER.search(text, start)
    if found is None or len(out) >= ITEMS:
        return out
    depth = 1
    for index in range(found.end(), len(text)):
        depth += {"{": 1, "}": -1}.get(text[index], 0)
        if depth == 0:
            replaced = text[: found.start()] + text[found.end() : index] + text[index + 1 :]
            out.append(replaced)
            defaulted(replaced, found.start(), out)
            defaulted(text, index + 1, out)
            break
    return out


@dataclass(frozen=True, slots=True)
class Context:
    """What the command of a word says of it beyond its text: `caret`, the command holds an
    unquoted `^` (`carets`); `loose`, a part before the word can write into a directory first or
    move the shell where the check cannot follow (`loosened`); `listed`, the word holds a pattern
    that its program matches itself and that the check lists (`program_globs`)."""

    caret: bool = False
    loose: bool = False
    listed: bool = False


def add_word(
    found: dict[Word, None], text: str, *, wide: bool, excluding: bool, context: Context | None = None
) -> None:
    """Add (text, wide, loose) to `found` for each text of `word_texts` of the word `text` and of
    each text that its parameter expansions give (`defaulted`), a `^` of a name read as zsh's
    negation when the word holds no quote or its `context` holds an unquoted `^` (`carets`). Of
    a word whose expansion is too large, add the word itself as wide, and each text of `word_texts`
    of each glob that `starred` gives for it. A word is loose when its `context` is, or when it
    holds a quote and a wildcard, a glob that a program can match itself, unless the check lists
    what that program matches (`context.listed`)."""
    context = context or Context()
    negation = context.caret or not isinstance(text, Quoted)
    quoted_glob = isinstance(text, Quoted) and WILDCARD.search(text) is not None
    loose = context.loose or (quoted_glob and not context.listed)
    literal_lead = isinstance(text, LiteralTilde)
    for word in dict.fromkeys((text, *defaulted(text))):
        texts, large = word_texts(word, excluding=excluding, negation=negation, literal_lead=literal_lead)
        found.update(dict.fromkeys((part, wide, loose) for part in texts))
        if large:
            found[word, True, loose] = None
            for glob in starred(word):
                globs = word_texts(glob, excluding=excluding, negation=negation, literal_lead=literal_lead)[0]
                found.update(dict.fromkeys((part, wide, loose) for part in globs))


def grouped(command: str) -> list[str]:
    """Each piece of `command` between the characters of RUN_BREAK, and between a `|` or a `)`
    outside a group, that holds a balanced group `(...)`, its quotes removed: a word that zsh reads
    as a pattern with groups, as `.en(v|)`, and bash with `extglob` as `.en@(v)`, which no reading
    of `lex` keeps whole, since it reads `(` and `|` as operators."""
    if "(" not in command:
        return []
    found: list[str] = []
    for run in RUN_BREAK.split(command):
        if "(" not in run:
            continue
        depth, start, grouping = 0, 0, False
        for index, char in enumerate(run + "|"):
            if char == "(":
                depth, grouping = depth + 1, True
            elif char == ")" and depth:
                depth -= 1
            elif char in "|)" and not depth:
                if grouping:
                    found.append(run[start:index].replace("'", "").replace('"', ""))
                start, grouping = index + 1, False
    return found


def quote_end(text: str, index: int) -> int:
    """The index after the single quote or the ANSI-C quote `$'...'` that opens at `index` of
    `text`; a quote that does not close is a character, and the index after it."""
    if text[index] == "$":
        body = ANSI_C_BODY.match(text, index + 2)
        end = body.end() if body else index + 2
        return end + 1 if end < len(text) and text[end] == "'" else index + 1
    end = text.find("'", index + 1)
    return index + 1 if end < 0 else end + 1


@dataclass(frozen=True, slots=True)
class Level:
    """A level of the reading of substitutions (`scanned`): the `close` that ends it, `)` for the
    body of a `$(`, a backquote for that of a backquote, "" for the whole text; its `depth` of
    substitutions inside one another; whether its quotes are characters, as in the body of a heredoc
    whose delimiter holds no quote (`literal`)."""

    close: str
    depth: int = 0
    literal: bool = False


def heredoc_bodies(text: str, index: int, pending: list[Heredoc], found: list[str], depth: int) -> int:
    """Read the bodies of the heredocs `pending`, each (delimiter, tabs stripped, body expanded),
    one after the other from the line that starts at `index` of `text`; add the substitutions of
    each expanded body, at `depth`, to `found` (`scanned`); the index after the last delimiter
    line."""
    for delimiter, tabs, expands in pending:
        start, stop = index, len(text)
        while index < len(text):
            end = text.find("\n", index)
            end = len(text) if end < 0 else end
            line = text[index:end]
            if (line.lstrip("\t") if tabs else line) == delimiter:
                stop, index = index, end + 1
                break
            index = end + 1
        body = text[start:stop]
        if expands:
            scanned(body, 0, Level("", depth, literal=True), found)
    return index


def opened_cases(body: str) -> int:
    """The `case` words of `body` less its `esac` words: a `case` whose `esac` is still to come."""
    words = CASE_WORD.findall(body)
    return words.count("case") - words.count("esac")


def substituted(text: str, index: int, depth: int, found: list[str]) -> int:
    """Add the body of the command substitution that opens at `index` of `text`, a `$(` or a
    backquote, to `found`, a backquote's with its escapes removed; the index after its close."""
    char = text[index]
    start = index + (1 if char == "`" else 2)
    level = Level("`" if char == "`" else ")", depth + 1)
    end = scanned(text, start, level, [])
    # A pattern of a `case` ends at a `)` that closes no `$(`: read on to the `)` after its `esac`.
    opened = opened_cases(text[start:end]) if char == "$" else 0
    while opened > 0 and end < len(text):
        after = scanned(text, end + 1, level, [])
        opened, end = opened + opened_cases(text[end:after]), after
    found.append(BACKQUOTE_ESCAPE.sub(r"\1", text[start:end]) if char == "`" else text[start:end])
    return end + 1


def unquoted(text: str, index: int, level: Level, depth: int, pending: list[Heredoc]) -> tuple[int, int]:
    """(the parentheses open in this level, the index after the character at `index` of `text`)
    outside a double quote: a single quote, an ANSI-C quote and a comment skipped; a parenthesis of
    the body of a `$(` counted; a heredoc operator added to `pending`, (delimiter, tabs stripped,
    body expanded), its body expanded when no quote or backslash stands in its delimiter word."""
    char = text[index]
    if char == "'" or text.startswith("$'", index):
        return depth, quote_end(text, index)
    if char == "#" and (index == 0 or text[index - 1] in " \t\n;&|()<>"):
        end = text.find("\n", index)
        return depth, len(text) if end < 0 else end
    if char in "()" and level.close == ")":
        return depth + (1 if char == "(" else -1), index + 1
    if text.startswith("<<<", index):
        return depth, index + 3
    heredoc = HEREDOC_WORD.match(text, index)
    if heredoc is not None:
        word = heredoc.group(2)
        delimiter = re.sub(r"['\"\\]", "", word)
        pending.append((delimiter, heredoc.group(1) == "-", delimiter == word))
        return depth, heredoc.end()
    return depth, index + 1


@functools.lru_cache(maxsize=8)
def bracket_pairs(text: str, brackets: str) -> dict[int, int]:
    """The index of the closing bracket of `brackets`, `()` or `[]`, that closes each opening one
    of `text`, an escaped bracket skipped, found in one pass."""
    pairs: dict[int, int] = {}
    open_brackets: list[int] = []
    for found in re.finditer(rf"\\.|[{re.escape(brackets)}]", text, re.DOTALL):
        if found.group() == brackets[0]:
            open_brackets.append(found.start())
        elif found.group() == brackets[1] and open_brackets:
            pairs[open_brackets.pop()] = found.start()
    return pairs


def arithmetic_end(text: str, index: int) -> int | None:
    """The index after the arithmetic expression whose `((`, `$((` or `$[` opens at `index` of
    `text`: after the `]` that closes the `[`, or after the `))` whose two `)` close the two `(`
    (`bracket_pairs`); None when no such close follows, as for `$( (cmd) )`, which is a command
    substitution."""
    if text.startswith("$[", index):
        end = bracket_pairs(text, "[]").get(index + 1)
        return None if end is None else end + 1
    outer = index + (1 if text[index] == "$" else 0)
    pairs = bracket_pairs(text, "()")
    inner = pairs.get(outer + 1)
    return inner + 2 if inner is not None and pairs.get(outer) == inner + 1 else None


def at_command(text: str, index: int) -> bool:
    """Whether `index` of `text` is where a command can start: at the start of `text` or of a line,
    after a control operator, `(` or `{`, or after a reserved word that a command follows, blanks
    between; so `((` there opens an arithmetic command, and zsh's pattern `x((a)|b)` opens none."""
    end = index
    while end and text[end - 1] in " \t":
        end -= 1
    if not end:
        return True
    word = re.search(r"(?:^|[\s;&|(){}])([!\w]+)$", text[max(end - 8, 0) : end])
    return text[end - 1] in ";&|({\n" or (word is not None and word.group(1) in COMMAND_LEAD)


def scanned(text: str, index: int, level: Level, found: list[str]) -> int:
    """Read `text` from `index` as the shell reads a command, to the close of `level`; add the body
    of each command substitution of this level to `found` (`substituted`), and return the index of
    the close, or the length of `text`. A single quote, an ANSI-C quote, an escaped character and a
    comment hide what they hold; a double quote does not; a quote that does not close is a
    character. The body of a heredoc whose delimiter holds no quote is read as a `literal` level;
    that of a quoted one is skipped. An arithmetic expression, `$((...))`, `$[...]`, or `((...))`
    where a command starts (`at_command`), is read as a `literal` level, so that its `<<` opens no
    heredoc. Below NESTING levels, the rest of the text is the body of the substitution."""
    if level.depth > NESTING:
        return len(text)
    quoted, depth = False, 0
    pending: list[Heredoc] = []
    while (stop := SCAN_STOP.search(text, index)) is not None:
        index = stop.start()
        char = text[index]
        if char == level.close == "`" or (char == level.close == ")" and not quoted and depth == 0):
            return index
        arithmetic = text.startswith(("$((", "$["), index) or (
            char == "("
            and text.startswith("((", index)
            and not (quoted or level.literal)
            and at_command(text, index)
        )
        end = arithmetic_end(text, index) if arithmetic else None
        if char == "\\":
            index += 2
        elif end is not None:
            start = index + (3 if text.startswith("$((", index) else 2)
            scanned(text[start:end], 0, Level("", level.depth, literal=True), found)
            index = end
        elif char == "`" or text.startswith("$(", index):
            index = substituted(text, index, level.depth, found)
        elif level.literal or (quoted and char != '"'):
            index += 1
        elif char == '"':
            quoted, index = not quoted, index + 1
        elif char == "\n" and pending:
            index = heredoc_bodies(text, index + 1, pending, found, level.depth)
            pending = []
        else:
            depth, index = unquoted(text, index, level, depth, pending)
    return len(text)


def substitution_bodies(command: str) -> list[str]:
    """The body of each command substitution of `command` at its outer level, also inside double
    quotes and in the body of a heredoc whose delimiter holds no quote (`scanned`)."""
    found: list[str] = []
    scanned(command, 0, Level(""), found)
    return found


def simple_parts(seq: list[tuple[bool, str]]) -> list[list[int]]:
    """The indices of the words of each part of `seq`: a part ends at each operator but a
    redirection, whose target is no word of the part."""
    found: list[list[int]] = []
    part: list[int] = []
    target = False
    for index, (is_word, text) in enumerate(seq):
        if is_word and not target:
            part.append(index)
        elif not is_word and REDIRECTION.fullmatch(text) is None and part:
            found.append(part)
            part = []
        target = not is_word and REDIRECTION.fullmatch(text) is not None
    return [*found, part] if part else found


def trap_body(arguments: list[str]) -> str | None:
    """The script of the `trap` with the words `arguments`, which the shell runs at a signal: its
    first word after the options `-p`, `-l` and `--`, unless that is `-` or the one signal (SIGNAL)
    that a `trap` with no script resets; None when it has none."""
    words = list(arguments)
    while words and words[0] in TRAP_OPTIONS:
        words.pop(0)
    if not words or words[0] == "-" or (len(words) == 1 and SIGNAL.fullmatch(words[0])):
        return None
    return words[0]


def trap_bodies(read: list[Tokens] | None) -> list[str]:
    """The script of each `trap` of each reading of `read` (`trap_body`)."""
    found: list[str] = []
    for tokens in read or []:
        seq = [(kind == "word", text) for kind, text in tokens]
        for part in simple_parts(seq):
            words = [seq[index][1] for index in part]
            at = command_word(words)
            body = trap_body(words[at + 1 :]) if at is not None and words[at] == "trap" else None
            if body is not None:
                found.append(body)
    return found


def inner_texts(command: str, read: list[Tokens] | None) -> list[str]:
    """The texts that `command` runs inside it: the body of each command substitution
    (`substitution_bodies`), the script of each `sh -c`, `bash -c` or `eval` of each reading of
    `read` (`script_of`), and the script of each `trap` (`trap_bodies`)."""
    found = substitution_bodies(command)
    for tokens in read or []:
        index = 0
        while index < len(tokens):
            script = script_of(tokens, index) if tokens[index][0] == "word" else None
            if script is None:
                index += 1
                continue
            found.append(script[0])
            index = script[2]
    found.extend(trap_bodies(read))
    return list(dict.fromkeys(found))


def segments(line: str) -> list[str]:
    """The segments of the command line `line`, as Claude Code checks a Bash rule on them: the line
    split at `;`, `&&`, `||`, `|`, `&` and a newline outside quotes, and the body of each `$(...)`,
    backtick and `( ... )` a segment of its own, split the same way; a backslash-newline outside
    single quotes dropped; each stripped, none empty. Raises `TooLargeError` when aggregate
    retained segment text exceeds `SEGMENT_TEXT_LIMIT` characters."""
    found: list[str] = []
    total = 0

    def emit(pieces: list[str]) -> None:
        nonlocal total
        text = "".join(pieces)
        total += len(text)
        if total > SEGMENT_TEXT_LIMIT:
            raise TooLargeError(f"segments exceed {SEGMENT_TEXT_LIMIT} characters")
        found.append(text)

    stack: list[tuple[int, str | None, list[str], bool]] = [(0, None, [], False)]
    index, length = 0, len(line)
    while index < length:
        open_start, close, pieces, quoted = stack[-1]
        char = line[index]
        if char == "\\":  # a backslash-newline joins two lines, as in the shell
            pieces.append("" if line.startswith("\n", index + 1) else line[index : index + 2])
            index += 2
        elif char == "'" and not quoted:
            end = line.find("'", index + 1)
            end = length if end < 0 else end + 1
            pieces.append(line[index:end])
            index = end
        elif char == close and not quoted:
            emit(pieces)
            index += 1
            stack.pop()
            stack[-1][2].append(line[open_start:index])
        elif line.startswith("$(", index) or char == "`" or (char == "(" and not quoted):
            stack.append((index, "`" if char == "`" else ")", [], False))
            index += 2 if char == "$" else 1
        elif char == '"':
            pieces.append(char)
            stack[-1] = (open_start, close, pieces, not quoted)
            index += 1
        elif not quoted and char in ";|&\n":  # `&&` and `||` leave an empty segment, which is dropped
            emit(pieces)
            stack[-1] = (open_start, close, [], quoted)
            index += 1
        else:
            pieces.append(char)
            index += 1
    while stack:
        open_start, _close, pieces, _quoted = stack.pop()
        emit(pieces)
        if stack:
            stack[-1][2].append(line[open_start:length])
    return [segment.strip() for segment in found if segment.strip()]
