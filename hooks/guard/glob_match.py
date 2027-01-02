"""Unified bracket scanning, shell glob automata, single-segment matchers, and program glob steps.

Provides one linear-time bracket scanner (`bracket_end` and `bracket_closes`) shared across glob
tokenization, NFA intersection automata, single-segment and directory-entry matchers, and zsh
extended-glob repetition. Negated brackets (`[!...]` and `[^...]`), nested `[` (including POSIX
classes), and backslashes inside brackets fail closed to match any single name character while
preserving exact `U+0130` multi-character and `U+03A3` contextual lower-case folds.
"""

import bisect
import functools
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass, field, replace

type Rule = tuple[str, re.Pattern[str], str]
type NameMatcher = Callable[[str], bool]

# Two characters of a private use area, which no command names, that stand in a glob for a brace
# group or a zsh group that is not expanded (`starred`): DOT_STAR any text of a name, a leading dot
# included; DEEP any text, a `/` included.
DOT_STAR = chr(0xE001)
DEEP = chr(0xE002)
# The characters of a shell glob or a brace expansion.
GLOB = re.compile(rf"[*?\[{{{DOT_STAR}{DEEP}]")
# The characters of a glob that the shell expands against the file system.
WILDCARD = re.compile(rf"[*?\[{DOT_STAR}{DEEP}]")
# A character of a private use area, which no path glob names: the one that `candidates` adds for
# the characters that neither test names.
OUTSIDE = chr(0xE000)
# The kinds of a move of a glob's automaton (`Automaton`): a literal character other than `/`, a
# wildcard (`*`, `?` or `[...]`), which matches no leading dot of a name, a `/`, and a wildcard that
# matches a leading dot too (`DOT_STAR` and `DEEP`).
LITERAL, WILD, SLASH, DOTTED = 0, 1, 2, 3
# Upper bound of ASCII code points; bracket ranges reaching above this query `non_ascii_folds()`.
ASCII_MAX = 0x7F
# The only two Unicode code points whose `str.lower()` is not a fixed single character:
# U+0130 (Latin capital I with dot above -> i + U+0307) and U+03A3 (Greek capital sigma ->
# U+03C3 or final U+03C2).
TURKISH_I = "\u0130"
GREEK_SIGMA = "\u03a3"
SIGMA_LOWER = frozenset({"\u03c3", "\u03c2"})
SPECIAL_FOLDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (TURKISH_I, ("i", "\u0307")),
    (GREEK_SIGMA, ("\u03c2", "\u03c3")),
)
# The longest name of a path, in bytes: NAME_MAX on macOS and Linux. A glob name whose shortest
# match is longer matches no name (`fitted`).
NAME_MAX = 255
# The longest glob name that the textual test reads once each run of wildcards that match any text
# is one (`collapsed`): a longer one that can still match a name refuses its word (`fitted`).
LONGEST_NAME = 4096
# What `fitted` says of a glob word: each name can match a name and is short enough to read; a
# name matches no name; a name that can match one is longer than LONGEST_NAME.
FITS, NO_NAME, TOO_LONG = 0, 1, 2
# The characters of a TOO_LONG or costly word that its refusal shows.
SHOWN = 120
# The longest glob part of one glob word that the textual test reads, and the most characters of
# the glob parts of all the glob words of one call: past either, the word is refused (fail closed).
GLOB_PART = 16 * 1024
GLOB_TOTAL = 64 * 1024
# The tokens of a glob that match any text of a name, or any text (`collapsed`); the name of `*`
# only that a longer one becomes, which zsh reads as any directories below, through a link too.
SPANS = frozenset({"*", DOT_STAR, DEEP})
STARS = "***"
# Depth bound shared by `rule_states`, directory lookup memoization, and brace/group expansion.
NESTED = 32
# POSIX bracket sub-element tag characters (`[:...:]`, `[....]`, `[=...=]`).
POSIX_TAGS = frozenset({":", ".", "="})
# Minimum offset where `next_close` or `slash_at` is unset in `BracketMemo`.
_UNSET = -2


@dataclass(slots=True)
class BracketMemo:
    """Per-string memo for linear-time repeated `bracket_end` queries."""

    posix_classes: bool = True
    body: dict[int, int] = field(default_factory=dict)
    slash_at: int = _UNSET
    next_close: int = _UNSET
    posix: dict[str, tuple[int, int]] = field(default_factory=dict)
    last_start: int = -1
    stop_slash: bool | None = None
    escape: bool | None = None
    last_posix: bool | None = None


def _segment_limit(
    text: str,
    start: int,
    *,
    stop_slash: bool,
    escape: bool,
    memo: BracketMemo | None,
) -> int:
    """Exclusive upper bound for a bracket scan starting at `start`."""
    if memo is None:
        if not stop_slash:
            return len(text)
        slash = text.find("/", start + 1)
        return len(text) if slash < 0 else slash
    if (
        start < memo.last_start
        or (memo.stop_slash is not None and memo.stop_slash != stop_slash)
        or (memo.escape is not None and memo.escape != escape)
        or (memo.last_posix is not None and memo.last_posix != memo.posix_classes)
    ):
        memo.body.clear()
        memo.posix.clear()
        memo.slash_at = _UNSET
        memo.next_close = _UNSET
    memo.last_start = start
    memo.stop_slash = stop_slash
    memo.escape = escape
    memo.last_posix = memo.posix_classes
    if not stop_slash:
        return len(text)
    if memo.slash_at == _UNSET or (memo.slash_at >= 0 and start >= memo.slash_at):
        memo.slash_at = text.find("/", start + 1)
        memo.posix.clear()
        memo.next_close = _UNSET
    return len(text) if memo.slash_at < 0 else memo.slash_at


def _find_posix_close(text: str, tag: str, start: int, limit: int, memo: BracketMemo | None) -> int:
    """Return the first index of `<tag>]` in `text[start:limit]`, or -1, memoized in `memo`."""
    needle = tag + "]"
    if memo is None:
        return text.find(needle, start, limit)
    cached = memo.posix.get(tag)
    if cached is not None:
        searched_from, found_at = cached
        if start >= searched_from and (found_at < 0 or start <= found_at):
            return found_at
        if start < searched_from:
            hit = text.find(needle, start, min(searched_from + 1, limit))
            if hit >= 0:
                memo.posix[tag] = (start, hit)
                return hit
            memo.posix[tag] = (start, found_at)
            return found_at
    found_at = text.find(needle, start, limit)
    memo.posix[tag] = (start, found_at)
    return found_at


def _scan_bracket_body(
    text: str,
    index: int,
    limit: int,
    *,
    escape: bool,
    memo: BracketMemo | None,
) -> int:
    """Scan a bracket body from `index` to `limit`, recording visited indices in `memo`."""
    use_posix = True if memo is None else memo.posix_classes
    visited: list[int] = []
    result = -1
    while index < limit:
        if memo is not None and index in memo.body:
            result = memo.body[index]
            break
        if memo is not None:
            visited.append(index)
        char = text[index]
        if char == "]":
            result = index
            break
        if escape and char == "\\":
            index += 2
            continue
        if use_posix and char == "[" and index + 1 < limit and text[index + 1] in POSIX_TAGS:
            close_inner = _find_posix_close(text, text[index + 1], index + 2, limit, memo)
            if close_inner >= 0:
                index = close_inner + 2
                continue
        index += 1
    if memo is not None:
        for pos in visited:
            memo.body[pos] = result
    return result


def bracket_end(
    text: str,
    start: int,
    *,
    stop_slash: bool = True,
    escape: bool = True,
    memo: BracketMemo | None = None,
) -> int:
    """Return the index of the `]` closing the bracket expression at `start`, or -1.

    Handles optional leading `!` or `^` negation, a literal leading `]` immediately after `[`,
    `[!`, or `[^`, nested POSIX sub-elements (`[:...:]`, `[....]`, `[=...=]`) unless
    `memo.posix_classes` is False (when False, closes at the first `]`), and `\\.` escapes when
    `escape` is True (when False, backslashes are literal bracket members). When `stop_slash` is
    True, never crosses `/`. Pass one `BracketMemo` across left-to-right queries on the same
    string for guaranteed linear total time.
    """
    if start < 0 or start >= len(text) or text[start] != "[":
        return -1
    limit = _segment_limit(text, start, stop_slash=stop_slash, escape=escape, memo=memo)
    index = start + 1
    if index < limit and text[index] in ("!", "^"):
        index += 1
    if index < limit and text[index] == "]":
        index += 1
    if index >= limit:
        return -1
    if memo is not None and index in memo.body:
        return memo.body[index]
    if memo is not None:
        if memo.next_close == _UNSET or (0 <= memo.next_close < index):
            memo.next_close = text.find("]", index, limit)
        if memo.next_close < 0 or memo.next_close >= limit:
            return -1
    return _scan_bracket_body(text, index, limit, escape=escape, memo=memo)


def bracket_closes(
    text: str, *, stop_slash: bool = True, escape: bool = True, posix: bool = True
) -> dict[int, int]:
    """Map each opening `[` index in `text` that closes to its matching `]` index in linear time."""
    memo = BracketMemo(posix_classes=posix)
    closes: dict[int, int] = {}
    for index, char in enumerate(text):
        if char == "[":
            end = bracket_end(text, index, stop_slash=stop_slash, escape=escape, memo=memo)
            if end >= 0:
                closes[index] = end
    return closes


def rule(glob: str, *, ignore_case: bool = True) -> re.Pattern[str]:
    """The path glob `glob` as a regular expression, for `fullmatch`, that ignores case unless
    `ignore_case` is false."""
    out, index = "", 0
    while index < len(glob):
        if glob.startswith("**/", index):
            out, index = out + "(?:.*/)?", index + 3
        elif glob.startswith("**", index):
            out, index = out + ".*", index + 2
        else:
            char = glob[index]
            out += "[^/]*" if char == "*" else "[^/]" if char == "?" else re.escape(char)
            index += 1
    if out.endswith("/.*"):
        out = out[:-3] + "(?:/.*)?"
    return re.compile(out, re.IGNORECASE if ignore_case else re.NOFLAG)


def literal_prefix(glob: str) -> str:
    """The part of `glob` that names one directory or file: up to the last `/` before its first
    `*` or `?`, or the whole glob."""
    found = re.search(r"[*?]", glob)
    return glob if found is None else glob[: max(glob.rfind("/", 0, found.start()), 0)]


def glob_tokens(name: str, *, stop_slash: bool = True, escape: bool = True, posix: bool = True) -> list[str]:
    """The tokens of the glob `name`, as `glob_automaton` reads them: a bracket expression `[...]`
    closed by `bracket_end`, an escape `\\x`, or one character."""
    memo = BracketMemo(posix_classes=posix)
    tokens: list[str] = []
    index = 0
    while index < len(name):
        char = name[index]
        close = (
            bracket_end(name, index, stop_slash=stop_slash, escape=escape, memo=memo) if char == "[" else -1
        )
        end = close + 1 if close >= 0 else index + 2 if char == "\\" and index + 1 < len(name) else index + 1
        tokens.append(name[index:end])
        index = end
    return tokens


def glob_token_variants(
    name: str,
    *,
    stop_slash: bool = True,
    include_non_posix: bool = False,
) -> tuple[list[str], ...]:
    """Return deduplicated `glob_tokens` readings of `name`.

    Always returns the default `(escape=True, posix=True)` reading first. When `"[" in name`,
    also includes `escape=False` when `"\\" in name` (for tools where backslashes inside `[...]`
    are literal) and `posix=False` readings when `include_non_posix` is True and `name` holds a
    POSIX sub-element opener (`[:`, `[.`, `[=`) (for tools such as `rg` and `fd` that close at the
    first `]`).
    """
    primary = glob_tokens(name, stop_slash=stop_slash, escape=True, posix=True)
    if "[" not in name:
        return (primary,)
    has_backslash = "\\" in name
    has_posix_open = include_non_posix and any(f"[{tag}" in name for tag in POSIX_TAGS)
    if not has_backslash and not has_posix_open:
        return (primary,)
    variants: list[list[str]] = [primary]
    modes: list[tuple[bool, bool]] = []
    if has_backslash:
        modes.append((False, True))
    if has_posix_open:
        modes.append((True, False))
        if has_backslash:
            modes.append((False, False))
    for escape_mode, posix_mode in modes:
        alt = glob_tokens(name, stop_slash=stop_slash, escape=escape_mode, posix=posix_mode)
        if alt not in variants:
            variants.append(alt)
    return tuple(variants)


def collapsed(word: str) -> str:
    """`word` with each run of `*`, DOT_STAR and DEEP in a name as one of them: DEEP when the run
    holds one, else DOT_STAR when it holds one, else `*`; and a name of more than three `*` only as
    `***`, which zsh reads as any directories below, through a link too. Each matches every text
    that the run matches, so the tests read the word in fewer characters."""
    if not any(span in word for span in ("**", DOT_STAR, DEEP)):
        return word
    names: list[str] = []
    for name in word.split("/"):
        if len(name) > len(STARS) and not name.strip("*"):
            names.append(STARS)
            continue
        if not any(span in name for span in ("**", DOT_STAR, DEEP)) or name in ("**", STARS):
            names.append(name)
            continue
        out: list[str] = []
        run: set[str] = set()
        for token in [*glob_tokens(name), ""]:
            if token in SPANS:
                run.add(token)
                continue
            if run:
                out.append(DEEP if DEEP in run else DOT_STAR if DOT_STAR in run else "*")
                run = set()
            out.append(token)
        names.append("".join(out))
    return "/".join(names)


def shortest(name: str) -> int:
    """A bound from below of the fewest characters of a name that the glob name `name` matches, in
    which a `*` or a DOT_STAR matches none and any other token one: exact for a name with a `[` and a
    `]` after it, else its length less its `*`, DOT_STAR and `\\`, a count that costs no tokens."""
    if "[" not in name or "]" not in name[name.find("[") :]:
        return len(name) - name.count("*") - name.count(DOT_STAR) - name.count("\\")
    count = sum(token not in SPANS for token in glob_tokens(name))
    if "\\" in name:
        return min(count, sum(token not in SPANS for token in glob_tokens(name, escape=False)))
    return count


def fitted(word: str) -> int:
    """What the textual test can read of the glob word `word`, collapsed: NO_NAME when one of its
    names matches no name of NAME_MAX bytes or fewer, since the shortest text that it matches is
    longer; else TOO_LONG when a name from its first glob name on is longer than LONGEST_NAME
    characters; else FITS. A DEEP, which matches a `/` too, ends a name, and a name that holds a `$`
    or a backquote can expand to a shorter text or to a `/`, so it can match a name."""
    long = glob = False
    for name in word.replace(DEEP, "/").split("/"):
        glob = glob or WILDCARD.search(name) is not None
        if len(name) > NAME_MAX and "$" not in name and "`" not in name and shortest(name) > NAME_MAX:
            return NO_NAME
        long = long or (glob and len(name) > LONGEST_NAME)
    return TOO_LONG if long else FITS


def no_name(_name: str) -> bool:
    """The prefix matcher for a glob that cannot match any filename (NO_NAME)."""
    return False


type PieceRun = tuple[tuple[re.Pattern[str], re.Pattern[str] | None], ...]
type Run = re.Pattern[str] | PieceRun
_TURKISH_PREFIX = "(?:i\u0307|"


def _advance_run(run: Run, name: str, starts: set[int]) -> set[int]:
    """Return every end position in `name` reachable by matching `run` from any start in `starts`."""
    if isinstance(run, re.Pattern):
        return {found.end() for at in starts if (found := run.match(name, at)) is not None}
    positions = starts
    for primary, alternate in run:
        following: set[int] = set()
        for pos in positions:
            if (found := primary.match(name, pos)) is not None:
                following.add(found.end())
            if alternate is not None and (found := alternate.match(name, pos)) is not None:
                following.add(found.end())
        if not following:
            return set()
        positions = following
    return positions


def match_runs(runs: tuple[Run, ...], name: str, *, dotall: bool, leading: bool = True) -> bool:
    """Match runs separated by stars, retaining every reachable end position of variable-width
    runs. Keep only the reachable positions after each run, merging all ways of reaching a
    position."""
    if not leading and name.startswith("."):
        return False
    ends = _advance_run(runs[0], name, {0})
    if not ends:
        return False
    for run in runs[1:]:
        starts: set[int] = set()
        star = False
        for at in range(min(ends), len(name) + 1):
            star = at in ends or (star and (dotall or name[at - 1] != "\n"))
            if star:
                starts.add(at)
        ends = _advance_run(run, name, starts)
        if not ends:
            return False
    return len(name) in ends


def _compile_run(pieces: list[str], flags: re.RegexFlag) -> Run:
    """Compile one star-free run into a single regex when fixed-width, or per-piece matchers when
    any piece has variable-width U+0130 folding."""
    if not any(piece.startswith(_TURKISH_PREFIX) and piece.endswith(")") for piece in pieces):
        return re.compile("".join(pieces), flags)
    compiled: list[tuple[re.Pattern[str], re.Pattern[str] | None]] = []
    for piece in pieces:
        if piece.startswith(_TURKISH_PREFIX) and piece.endswith(")"):
            one = piece[len(_TURKISH_PREFIX) : -1]
            compiled.append((re.compile(one, flags), re.compile("i\u0307", flags)))
        elif piece:
            compiled.append((re.compile(piece, flags), None))
    return tuple(compiled)


def compile_name(pieces: list[str | None], *, leading: bool, flags: re.RegexFlag) -> NameMatcher | None:
    """Compile pieces separated by stars (None), with a direct regex for a fixed-width name with
    at most one star, and DP over reachable end positions for multi-star or variable-width names."""
    runs: list[list[str]] = [[]]
    variable = False
    try:
        for piece in pieces:
            if piece is None:
                if runs[-1] or len(runs) == 1:
                    runs.append([])
            else:
                if "[" in piece:
                    # A malformed class must not consume syntax from a later piece.
                    re.compile(piece, flags)
                if piece.startswith(_TURKISH_PREFIX) and piece.endswith(")"):
                    variable = True
                runs[-1].append(piece)
        stars = len(runs) - 1
        if stars <= 1 and not variable:
            runs[0].insert(0, "" if leading else r"(?!\.)")
            simple = re.compile(".*".join("".join(run) for run in runs), flags)
            return lambda name: simple.fullmatch(name) is not None
        compiled = tuple(_compile_run(run, flags) for run in runs)
        return functools.partial(match_runs, compiled, dotall=bool(flags & re.DOTALL), leading=leading)
    except re.error:
        return None


def _literal_regex(char: str) -> str:
    """Regex piece for one literal character, preserving U+0130 multi-character lower-case fold."""
    if char == TURKISH_I:
        return f"(?:i\u0307|{TURKISH_I})"
    return re.escape(char)


def bracket_pattern(body: str) -> str:
    """The bracket expression `[body]` of a shell glob as a regular expression: fails closed to `.`
    for any negated bracket (`!` or `^`), nested `[`, or `\\`; preserves `U+0130` multi-character
    folding for ranges or characters that cover `TURKISH_I`."""
    negated = body[:1] in ("!", "^")
    body = body[1:] if negated else body
    if negated or "[" in body or "\\" in body:
        return "."
    out: list[str] = []
    has_turkish_i = False
    index = 0
    while index < len(body):
        if index + 2 < len(body) and body[index + 1] == "-":
            low, high = body[index], body[index + 2]
            if low <= TURKISH_I <= high:
                has_turkish_i = True
            out.append(re.escape(low) + "-" + re.escape(high))
            index += 3
        else:
            if body[index] == TURKISH_I:
                has_turkish_i = True
            out.append(re.escape(body[index]))
            index += 1
    klass = "[" + "".join(out) + "]"
    return f"(?:i\u0307|{klass})" if has_turkish_i else klass


def _segment_glob_one(segment: str, *, escape: bool) -> tuple[NameMatcher | None, set[int]]:
    """Compile `segment` for one backslash-in-bracket mode, returning `(matcher, diff_indices)`."""
    memo = BracketMemo()
    alt_memo = BracketMemo() if "\\" in segment else None
    diffs: set[int] = set()
    out: list[str | None] = []
    index = 0
    while index < len(segment):
        char = segment[index]
        end = bracket_end(segment, index, stop_slash=True, escape=escape, memo=memo) if char == "[" else -1
        if char == "[" and alt_memo is not None:
            alt_end = bracket_end(segment, index, stop_slash=True, escape=not escape, memo=alt_memo)
            if alt_end != end:
                diffs.add(index)
        if char == "\\" and index + 1 < len(segment):
            out.append(_literal_regex(segment[index + 1]))
            index += 1
        elif char in ("{", DEEP):
            return None, diffs
        elif char in ("*", "?", DOT_STAR):
            out.append("." if char == "?" else None)
        elif end >= 0:
            out.append(bracket_pattern(segment[index + 1 : end]))
            index = end
        else:
            out.append(_literal_regex(char))
        index += 1
    return compile_name(out, leading=True, flags=re.IGNORECASE | re.DOTALL), diffs


def segment_glob(segment: str) -> NameMatcher | None:
    """The shell glob `segment`, one name of a path, as a pattern that ignores case: `*` any text, a
    leading dot too, `?` one character, `[...]` a bracket expression (failing closed to `.` on
    negated, nested `[`, or `\\`, and matching both escaped and literal-backslash bracket closings),
    `\\x` the character x, DOT_STAR any text. None for a segment that it cannot read, a brace
    expansion or DEEP included, which then reaches every name."""
    primary, diffs = _segment_glob_one(segment, escape=True)
    if primary is None or not diffs:
        return primary
    literal_matcher, alt_diffs = _segment_glob_one(segment, escape=False)
    if literal_matcher is None or len(diffs | alt_diffs) > 1:
        return None
    return lambda name: primary(name) or literal_matcher(name)


def _name_pattern_one(segment: str, *, dots: bool, escape: bool) -> tuple[NameMatcher | None, set[int]]:
    """Compile `segment` as a directory-entry matcher for one backslash-in-bracket mode."""
    memo = BracketMemo()
    alt_memo = BracketMemo() if "\\" in segment else None
    diffs: set[int] = set()
    out: list[str | None] = []
    index = 0
    while index < len(segment):
        char = segment[index]
        end = bracket_end(segment, index, stop_slash=True, escape=escape, memo=memo) if char == "[" else -1
        if char == "[" and alt_memo is not None:
            alt_end = bracket_end(segment, index, stop_slash=True, escape=not escape, memo=alt_memo)
            if alt_end != end:
                diffs.add(index)
        if char == "\\" and index + 1 < len(segment):
            out.append(_literal_regex(segment[index + 1]))
            index += 1
        elif char in ("*", DOT_STAR):
            out.append(None)
        elif char == "?":
            out.append(".")
        elif end >= 0:
            out.append(bracket_pattern(segment[index + 1 : end]))
            index = end
        else:
            out.append(_literal_regex(char))
        index += 1
    leading = dots or segment.startswith((".", "\\.", DOT_STAR))
    return compile_name(out, leading=leading, flags=re.IGNORECASE | re.DOTALL), diffs


@functools.lru_cache(maxsize=4096)
def name_pattern(segment: str, *, dots: bool) -> NameMatcher | None:
    """The shell glob `segment`, one name of a path, as a pattern that ignores case, as the shell
    matches it against the names of a directory: `*` and DOT_STAR any text, `?` one character,
    `[...]` a bracket expression (matching both escaped and literal-backslash closings), `\\x` the
    character x; a wildcard matches no leading dot unless `dots`, or the segment starts with a `.`
    or a DOT_STAR. None for a segment that it cannot read."""
    primary, diffs = _name_pattern_one(segment, dots=dots, escape=True)
    if primary is None or not diffs:
        return primary
    literal_matcher, alt_diffs = _name_pattern_one(segment, dots=dots, escape=False)
    if literal_matcher is None or len(diffs | alt_diffs) > 1:
        return None
    return lambda name: primary(name) or literal_matcher(name)


@dataclass(frozen=True, slots=True)
class Test:
    """The characters that one move of an automaton reads: those of `chars` and `ranges`, or, when
    `negated`, every other one; a `/` only when `slash`."""

    chars: frozenset[str] = frozenset()
    ranges: tuple[tuple[str, str], ...] = ()
    negated: bool = False
    slash: bool = False

    def admits(self, char: str) -> bool:
        """Whether the move reads `char`."""
        if char == "/":
            return self.slash
        inside = char in self.chars or any(low <= char <= high for low, high in self.ranges)
        return inside != self.negated


# Any character of a name, any character, and no character.
NAME = Test(negated=True)
ANY = Test(negated=True, slash=True)
NEVER_TEST = Test()
type Move = tuple[Test, int, int]


@dataclass(frozen=True, slots=True)
class Automaton:
    """A nondeterministic automaton over the characters of a path: the moves of each state on one
    character, (test, next state, kind of LITERAL, WILD and SLASH), and the states that it reaches
    on none; it accepts in `accept`. `heads` are the states at the start of a name."""

    moves: tuple[tuple[Move, ...], ...]
    skips: tuple[tuple[int, ...], ...]
    accept: int
    heads: frozenset[int] = frozenset()


def literal(char: str) -> Move:
    """The test of the literal `char`, with no next state yet (0), and its kind."""
    return Test(frozenset({char}), slash=char == "/"), 0, SLASH if char == "/" else LITERAL


def literal_moves(char: str) -> tuple[Move, ...]:
    """The folded literal move(s) for one glob character."""
    if char == GREEK_SIGMA:
        return ((Test(SIGMA_LOWER), 0, LITERAL),)
    return tuple(literal(piece) for piece in char.lower())


@functools.cache
def non_ascii_folds() -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Sorted non-ASCII code points whose lower-case form is a different single character,
    paired with the folded code points."""
    codes: list[int] = []
    folded: list[int] = []
    for code in range(ASCII_MAX + 1, sys.maxunicode + 1):
        char = chr(code)
        low = char.lower()
        if low != char and len(low) == 1:
            codes.append(code)
            folded.append(ord(low))
    return tuple(codes), tuple(folded)


def folded_range(low: str, high: str) -> list[tuple[str, str]]:
    """The inclusive character range `[low, high]`, expanded in original code-point order and
    folded to lower case for fixed single-character folds; non-1-to-1 folds (`U+0130`, `U+03A3`)
    are added by `bracket()` via `SPECIAL_FOLDS`."""
    if low > high:
        return []
    lo, hi = ord(low), ord(high)
    delta = ord("a") - ord("A")
    out: list[tuple[str, str]] = []
    if lo < ord("A"):
        out.append((low, chr(min(hi, ord("A") - 1))))
    if lo <= ord("Z") and hi >= ord("A"):
        out.append((chr(max(lo, ord("A")) + delta), chr(min(hi, ord("Z")) + delta)))
    if hi > ord("Z"):
        tail_lo = max(lo, ord("Z") + 1)
        out.append((chr(tail_lo), high))
        if hi > ASCII_MAX:
            codes, folded = non_ascii_folds()
            start = bisect.bisect_left(codes, tail_lo)
            stop = bisect.bisect_right(codes, hi)
            if start < stop:
                values = sorted(set(folded[start:stop]))
                run_start = run_end = values[0]
                for value in values[1:]:
                    if value == run_end + 1:
                        run_end = value
                    else:
                        out.append((chr(run_start), chr(run_end)))
                        run_start = run_end = value
                out.append((chr(run_start), chr(run_end)))
    return out


def bracket(body: str) -> Test:
    """The test of the bracket expression `[body]` of a shell glob: `a-z` is a range expanded in
    original code-point order before case-folding; any negated bracket (leading `!` or `^`), nested
    `[` (as `[[:lower:]]`), or `\\` returns `NAME` (any character of a name)."""
    negated = body[:1] in ("!", "^")
    body = body[1:] if negated else body
    if negated or "[" in body or "\\" in body:
        return NAME
    chars: set[str] = set()
    ranges: list[tuple[str, str]] = []
    index = 0
    while index < len(body):
        if index + 2 < len(body) and body[index + 1] == "-":
            low, high = body[index], body[index + 2]
            ranges.extend(folded_range(low, high))
            index += 3
        else:
            low = high = body[index]
            folded = low.lower()
            if len(folded) == 1:
                chars.add(folded)
            index += 1
        for special, folded_chars in SPECIAL_FOLDS:
            if low <= special <= high:
                chars.update(folded_chars)
    return Test(frozenset(chars), tuple(ranges), negated)


class Builder:
    """The states of an automaton while it is built."""

    def __init__(self) -> None:
        self.moves: list[list[Move]] = []
        self.skips: list[list[int]] = []

    def state(self) -> int:
        """A new state, with no moves."""
        self.moves.append([])
        self.skips.append([])
        return len(self.moves) - 1

    def move(self, state: int, found: Move, target: int) -> None:
        """A move of `state` to `target` on the test and kind of `found`."""
        self.moves[state].append((found[0], target, found[2]))

    def built(self, accept: int, heads: frozenset[int] = frozenset()) -> Automaton:
        """The automaton of these states, which accepts in `accept`."""
        return Automaton(
            tuple(tuple(moves) for moves in self.moves), tuple(tuple(s) for s in self.skips), accept, heads
        )


@functools.lru_cache(maxsize=1024)
def glob_automaton(glob: str) -> Automaton:
    """The automaton of the shell glob `glob`, with literals and expanded bracket ranges folded to
    lower case, from the start of a name: `*` any text and `?` one character of a name, `[...]` a
    bracket expression, each a WILD move; DOT_STAR any text of a name and DEEP any text, each a
    DOTTED move; `\\x` the literal x, and a `[` that no `]` of its name closes a literal. When a
    backslash inside `[...]` changes where the bracket closes, both the escaped and
    literal-backslash readings are kept as parallel NFA branches."""
    memo_esc = BracketMemo()
    memo_lit = BracketMemo() if "\\" in glob else None
    build = Builder()
    positions: dict[int, int] = {0: build.state()}
    heads = {positions[0]}

    def state_for(pos: int) -> int:
        state = positions.get(pos)
        if state is None:
            state = build.state()
            positions[pos] = state
        return state

    def add_literal(from_state: int, char: str, next_pos: int) -> None:
        moves = literal_moves(char)
        target = state_for(next_pos)
        cur = from_state
        for offset, found in enumerate(moves):
            nxt = target if offset + 1 == len(moves) else build.state()
            build.move(cur, found, nxt)
            cur = nxt
        if char == "/":
            heads.add(target)

    for index, char in enumerate(glob):
        state = positions.get(index)
        if state is None:
            continue
        if char in (DOT_STAR, DEEP):
            nxt = state_for(index + 1)
            build.move(state, (ANY if char == DEEP else NAME, 0, DOTTED), state)
            build.skips[state].append(nxt)
            if char == DEEP or state in heads:
                heads.update((state, nxt))
        elif char == "*":
            nxt = state_for(index + 1)
            build.move(state, (NAME, 0, WILD), state)
            build.skips[state].append(nxt)
        elif char == "?":
            build.move(state, (NAME, 0, WILD), state_for(index + 1))
        elif char == "[":
            end_esc = bracket_end(glob, index, stop_slash=True, escape=True, memo=memo_esc)
            end_lit = (
                bracket_end(glob, index, stop_slash=True, escape=False, memo=memo_lit)
                if memo_lit is not None
                else end_esc
            )
            for end in (end_esc,) if end_esc == end_lit else (end_esc, end_lit):
                if end >= 0:
                    build.move(state, (bracket(glob[index + 1 : end]), 0, WILD), state_for(end + 1))
                else:
                    add_literal(state, "[", index + 1)
        elif char == "\\" and index + 1 < len(glob):
            add_literal(state, glob[index + 1], index + 2)
        else:
            add_literal(state, char, index + 1)
    return build.built(state_for(len(glob)), frozenset(heads))


@functools.cache
def rule_automaton(glob: str) -> Automaton:
    """The automaton of the path glob `glob` of a rule, read in lower case as `rule` reads it: `**/`
    no names or any names, `**` any text, `*` any text of a name, `?` one character of a name, a
    trailing `/**` also no text; each other character a literal."""
    glob = glob.lower()
    tail = glob.endswith("/**")
    glob = glob[:-3] if tail else glob
    build = Builder()
    current = build.state()
    index = 0
    while index < len(glob):
        if glob.startswith("**/", index):
            inner, after = build.state(), build.state()
            build.skips[current].append(after)
            build.move(current, (ANY, 0, WILD), inner)
            build.move(current, literal("/"), after)
            build.move(inner, (ANY, 0, WILD), inner)
            build.move(inner, literal("/"), after)
            current, index = after, index + 3
            continue
        after = build.state()
        char = glob[index]
        if glob.startswith("**", index) or char == "*":
            build.move(current, (ANY if glob.startswith("**", index) else NAME, 0, WILD), current)
            build.skips[current].append(after)
            index += 1 if char == "*" and not glob.startswith("**", index) else 2
        else:
            build.move(current, (NAME, 0, WILD) if char == "?" else literal(char), after)
            index += 1
        current = after
    if tail:
        inner, after = build.state(), build.state()
        build.skips[current].append(after)
        build.move(current, literal("/"), inner)
        build.move(inner, (ANY, 0, WILD), inner)
        build.skips[inner].append(after)
        current = after
    return build.built(current)


def closure(automaton: Automaton, states: set[int]) -> set[int]:
    """`states` and each state that the automaton reaches from them on no character."""
    todo = list(states)
    found = set(states)
    while todo:
        for target in automaton.skips[todo.pop()]:
            if target not in found:
                found.add(target)
                todo.append(target)
    return found


def after_text(automaton: Automaton, text: str, start: frozenset[int] | None = None) -> frozenset[int]:
    """The states of `automaton` after it reads `text` from the states `start`, by default from its
    first state."""
    current = closure(automaton, {0}) if start is None else set(start)
    for char in text:
        if not current:
            break
        current = closure(
            automaton,
            {target for s in current for test, target, _kind in automaton.moves[s] if test.admits(char)},
        )
    return frozenset(current)


@functools.lru_cache(maxsize=65536)
def rule_states(glob: str, prefix: str) -> frozenset[int]:
    """The states of the automaton of the rule `glob` after it reads `prefix`, a text that is empty
    or ends with `/`: from the states after the directory of `prefix`, so that the words of one
    directory share the reading of it. A prefix of more than NESTED names is read whole."""
    automaton = rule_automaton(glob)
    if prefix.count("/") > NESTED:
        return after_text(automaton, prefix)
    parent = prefix[: prefix.rfind("/", 0, len(prefix) - 1) + 1]
    if not prefix:
        return after_text(automaton, "")
    return after_text(automaton, prefix[len(parent) :], rule_states(glob, parent))


def candidates(first: Test, second: Test) -> set[str]:
    """Characters among which one lies in both tests whenever one does: each character that either
    names, each end of a range, the characters next to each of them, and one that neither names."""
    found = {"/", ".", "-", "0", OUTSIDE}
    for test in (first, second):
        for char in (*test.chars, *(end for pair in test.ranges for end in pair)):
            code = ord(char)
            found.update(chr(c) for c in (code - 1, code, code + 1) if 0 <= c <= sys.maxunicode)
    return found


@functools.lru_cache(maxsize=4096)
def shared(first: Test, second: Test) -> tuple[str, ...]:
    """The characters of `candidates` that both tests read, found once for each pair of tests, so
    that a glob of many moves of a few kinds tests each pair once."""
    return tuple(char for char in candidates(first, second) if first.admits(char) and second.admits(char))


@functools.cache
def named_glob(name: str, pattern: str) -> bool:
    """Whether the rule named `name` is the path glob `name`, whose pattern is `pattern`: a rule that
    a frontend writes as a regular expression, such as oh-my-pi's OWN_READABLE, is not."""
    return rule(name).pattern == pattern


@functools.cache
def rule_prefix(glob: str) -> str:
    """The literal prefix of the rule `glob` in lower case, which starts each path that it matches,
    so that `overlaps` passes a path whose directory before its glob part neither starts with it
    nor is a start of it."""
    return literal_prefix(glob).lower()


@functools.lru_cache(maxsize=65536)
def crossing(glob: str, states: frozenset[int], text: str, *, free: bool = False, dots: bool = False) -> bool:
    """Whether the automaton of the rule `glob`, from `states`, and that of the glob part `text` of a
    path, from the start of a name, accept one text, as `overlaps` says: anchored from the start
    when `free`, a WILD move at a leading dot when `dots`."""
    rule_auto = rule_automaton(glob)
    tail = glob_automaton(text)
    todo = [(0, state, True, free) for state in states]
    seen = set(todo)
    while todo:
        at, state, fresh, anchored = todo.pop()
        if anchored and at == tail.accept and state == rule_auto.accept:
            return True
        following = [(target, state, fresh, anchored) for target in tail.skips[at]]
        following += [(at, target, fresh, anchored) for target in rule_auto.skips[state]]
        for test, target, kind in tail.moves[at]:
            for other, then, other_kind in rule_auto.moves[state]:
                for char in shared(test, other):
                    if (
                        fresh
                        and char == "."
                        and kind != DOTTED
                        and not (dots and kind == WILD)
                        and (kind != LITERAL or at not in tail.heads)
                    ):
                        continue
                    anchor = anchored or (kind == other_kind == LITERAL and (char != "." or fresh))
                    following.append((target, then, char == "/", anchor))
        for item in following:
            if item not in seen:
                seen.add(item)
                todo.append(item)
    return False


def overlaps(path: str, glob: str, *, free: bool = False, dots: bool = False) -> bool:
    """Whether the absolute path `path`, which holds a `*`, `?` or `[`, and the path glob `glob` of
    a rule can match one path in which a literal character of `path`, after the directory of its
    first glob character, stands at a literal character of `glob`; a `.` counts only at the start of
    a name. A wildcard of `path` matches no leading dot of a name, as in the shell, unless `dots`.
    So `.e*` and `.en?` reach `**/.env`, and `*`, `*.py` and `build/*` reach no basename rule: a
    glob of wildcards only names no text of a denied name. With `free`, any one path that both
    match does: the full test of a glob whose expansion a listing does not settle. A DOT_STAR or a
    DEEP of `path` matches a leading dot too. The cost is the product of the two automata, once per
    rule, its states after the directory and the glob part (`crossing`)."""
    first = WILDCARD.search(path)
    if first is None:
        return False
    cut = path.rfind("/", 0, first.start()) + 1
    prefix = path[:cut].lower()
    known = rule_prefix(glob)
    if not (prefix.startswith(known) or known.startswith(prefix)):
        return False
    states = rule_states(glob, prefix)
    return bool(states) and crossing(glob, states, path[cut:], free=free, dots=dots)


def _tokens_are_wildcards(tokens: list[str], *, stop_slash: bool) -> bool:
    """Whether every token in `tokens` is a wildcard (or `/` when `not stop_slash`)."""
    allowed = ("?",) if stop_slash else ("?", "/")
    return all(
        piece in SPANS or piece in allowed or (piece.startswith("[") and piece.endswith("]"))
        for piece in tokens
    )


def wildcards_only(path: str, *, stop_slash: bool = True, include_non_posix: bool = False) -> bool:
    """Whether each name of the glob part of the absolute path `path`, from the name of its first
    glob character on, is made of wildcards alone (`glob_token_variants`): `*`, `?`, a bracket
    expression, DOT_STAR and DEEP, as `*`, `?*` and `[a-z]*`. Such a glob names no text of a
    denied name, so the anchored test of `overlaps` passes it."""
    first = WILDCARD.search(path)
    if first is None:
        return False
    cut = path.rfind("/", 0, first.start()) + 1
    tail = path[cut:]
    if stop_slash:
        return all(
            any(
                _tokens_are_wildcards(tokens, stop_slash=True)
                for tokens in glob_token_variants(name, stop_slash=True, include_non_posix=include_non_posix)
            )
            for name in tail.replace(DEEP, "/").split("/")
        )
    return any(
        _tokens_are_wildcards(tokens, stop_slash=False)
        for tokens in glob_token_variants(tail, stop_slash=False, include_non_posix=include_non_posix)
    )


def spent_on(shape: str, glob: int, spent: list[int] | None) -> str | None:
    """The reason to refuse the glob word `shape`, whose first glob character is at `glob`, before
    the textual test reads it: its glob part, from the name of that character on, is longer than
    GLOB_PART, or the glob parts of the call, counted in `spent`, pass GLOB_TOTAL. None when the
    test may read it."""
    part = len(shape) - shape.rfind("/", 0, glob) - 1
    if part > GLOB_PART:
        return (
            f"{shape[:SHOWN]}… holds a glob part of {part} characters, longer than the {GLOB_PART} that "
            "the check reads"
        )
    if spent is not None:
        spent[0] += part
        if spent[0] > GLOB_TOTAL:
            return (
                f"the glob words of the call, up to {shape[:SHOWN]}, hold more than the {GLOB_TOTAL} "
                "characters of glob parts that the check reads"
            )
    return None


def _tokens_to_steps(tokens: list[str]) -> tuple[Test | None, ...]:
    """Convert pre-tokenized glob pieces into `stepped` tests."""
    steps: list[Test | None] = []
    for piece in tokens:
        if piece == "*":
            steps.append(None)
        elif piece == "?":
            steps.append(ANY)
        elif piece[0] == "[" and piece[-1] == "]":
            steps.append(replace(bracket(piece[1:-1]), slash=True))
        elif piece[-1] == GREEK_SIGMA:
            steps.append(Test(SIGMA_LOWER, slash=True))
        else:
            steps.extend(Test(frozenset({char}), slash=True) for char in piece[-1].lower())
    return tuple(steps)


@functools.lru_cache(maxsize=256)
def glob_steps(pattern: str, *, escape: bool = True, posix: bool = True) -> tuple[Test | None, ...]:
    """The steps of the glob `pattern` as a program matches it, in lower case (`stepped`): None for a
    `*`, and for any other token of `glob_tokens(..., stop_slash=False)` the test of one character:
    `?` any character, a bracket expression its characters (scanning across `/`), `\\x` and any
    other character itself; each also a `/`."""
    return _tokens_to_steps(glob_tokens(pattern, stop_slash=False, escape=escape, posix=posix))


@functools.lru_cache(maxsize=256)
def glob_step_variants(
    pattern: str, *, include_non_posix: bool = True
) -> tuple[tuple[Test | None, ...], ...]:
    """Return deduplicated `stepped` test tuples for every token variant of `pattern`."""
    return tuple(
        dict.fromkeys(
            _tokens_to_steps(tokens)
            for tokens in glob_token_variants(pattern, stop_slash=False, include_non_posix=include_non_posix)
        )
    )


def stepped(steps: tuple[Test | None, ...], text: str) -> bool:
    """Whether the glob `steps` (`glob_steps`) matches all of `text`, a `*` any text: one pass that
    goes back only to the last `*`, so the cost is at most the product of the two lengths."""
    at = step = 0
    star, mark = -1, 0
    while at < len(text):
        test = steps[step] if step < len(steps) else NEVER_TEST
        if test is None:
            star, mark, step = step, at, step + 1
        elif test.admits(text[at]):
            at, step = at + 1, step + 1
        elif star >= 0:
            mark += 1
            at, step = mark, star + 1
        else:
            return False
    return all(test is None for test in steps[step:])
