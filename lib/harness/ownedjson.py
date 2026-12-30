"""The merge into a JSON file that another program owns: `merge` and `merged` change the values
that a change sets, and keep every other byte of the file.

`merged(text, change, *, where)` reads `text` with the refusals of `jsonio`, passes the parsed
object to `change`, and returns the text with only the changed values written again: the key
order, the indentation, the separators, a minified layout, CRLF line ends, the escapes, the final
newline or its absence, and the text of every number that the change leaves stay. A changed string
is written with its characters, not their escapes, except a lone surrogate, which UTF-8 cannot
encode and which stays a `\\u` escape. A key that the change adds goes at the end of its object,
in the file's indentation and separators; a key that it removes goes with its separator. A value
written into an object or an array on one line stays on that line, and a float that the change
writes and the text spells exactly keeps the text's spelling. An empty text, or one of whitespace
only, is read as `{}`, and a key added to an empty object at the top level is indented by 2. A
change that nests a value deeper than `jsonio.MAX_DEPTH`, or gives a text that `jsonio` refuses, is
refused.

`merge(path, change)` does the same to the file at `path`, through `fsutil.write_private` with the
file's own mode. A missing file is read as an empty one and created with mode 0600, a path that is
not a regular file is refused, and a symlink at `path` stays a link: its target is written.
"""

import json
import os
import pathlib
import re
import stat
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import cast

from . import HarnessError, fsutil, jsonio

type JsonValue = jsonio.JsonValue
type Change = Callable[[dict[str, JsonValue]], dict[str, JsonValue]]

WHITESPACE = jsonio.WHITESPACE
# The characters of a JSON number: a number of a text that jsonio has read ends at the first other
# character.
NUMBER = frozenset("+-.0123456789eE")
LONE_SURROGATE = re.compile(r"[\ud800-\udfff]")
# A line end: CRLF, LF or a lone CR.
LINE_END = re.compile(r"\r\n?|\n")
LITERALS: tuple[tuple[str, JsonValue], ...] = (("true", True), ("false", False), ("null", None))


@dataclass(frozen=True)
class Entry:
    """A member of an object or an element of an array: its key (None in an array), where it
    starts (its key, or its value in an array), where its key ends, and its value."""

    key: str | None
    start: int
    key_end: int
    node: Node


@dataclass(frozen=True)
class Node:
    """A value of the text: its span, its parsed value, and the entries of an object or an array
    (None for any other value)."""

    start: int
    end: int
    value: JsonValue
    entries: tuple[Entry, ...] | None


@dataclass(frozen=True)
class Style:
    """The layout of a text: its line end, the indentation of one level (None for a text of one
    line), and the separators after a key and between two entries on one line."""

    newline: str
    unit: str | None
    key_separator: str
    item_separator: str


@dataclass(frozen=True)
class Edit:
    """The text `new` in place of the span from `start` to `end`."""

    start: int
    end: int
    new: str


def skip(text: str, i: int) -> int:
    """The index of the first character at or after `i` that is not JSON whitespace."""
    while i < len(text) and text[i] in WHITESPACE:
        i += 1
    return i


def parse(text: str, i: int) -> Node:
    """The value that starts at or after `i` in `text`, which `jsonio.loads` has read."""
    i = skip(text, i)
    if text[i] in "{[":
        return container(text, i)
    if text[i] == '"':
        string: tuple[str, int] = jsonio.DECODER.raw_decode(text, i)
        return Node(i, string[1], string[0], None)
    for word, value in LITERALS:
        if text.startswith(word, i):
            return Node(i, i + len(word), value, None)
    end = i
    while end < len(text) and text[end] in NUMBER:
        end += 1
    token = text[i:end]
    number = float(token) if any(c in token for c in ".eE") else int(token)
    return Node(i, end, number, None)


def container(text: str, i: int) -> Node:
    """The object or the array whose bracket is at `i`."""
    close = "}" if text[i] == "{" else "]"
    entries: list[Entry] = []
    j = skip(text, i + 1)
    while text[j] != close:
        if close == "}":
            decoded: tuple[str, int] = jsonio.DECODER.raw_decode(text, j)
            key, key_end = decoded
            node = parse(text, skip(text, key_end) + 1)
            entries.append(Entry(key, j, key_end, node))
        else:
            node = parse(text, j)
            entries.append(Entry(None, node.start, node.start, node))
        j = skip(text, node.end)
        if text[j] == ",":
            j = skip(text, j + 1)
    value: JsonValue = (
        {e.key: e.node.value for e in entries if e.key is not None}
        if close == "}"
        else [e.node.value for e in entries]
    )
    return Node(i, j + 1, value, tuple(entries))


def walk(node: Node) -> list[Node]:
    """`node` and the objects and arrays inside it, in the order of the text."""
    found = [node]
    for e in node.entries or ():
        if e.node.entries is not None:
            found += walk(e.node)
    return found


def style_of(text: str, top: Node) -> Style:
    """The layout of `text`, whose top-level object is `top`. The unit is the indentation of the
    first indented line after the first, 2 spaces for a text of several lines that indents none,
    and 2 spaces for a text whose top-level object is empty. The line end is CRLF where the text
    holds one, else LF where it holds one, else a lone CR where it holds one, else LF."""
    newline = next((end for end in ("\r\n", "\n", "\r") if end in text), "\n")
    lines = LINE_END.split(text.strip(WHITESPACE))
    unit = None if len(lines) == 1 and top.entries else "  "
    for line in lines[1:]:
        stripped = line.lstrip(" \t")
        if stripped and stripped != line:
            unit = line[: len(line) - len(stripped)]
            break
    containers = walk(top)
    keyed = [e for n in containers if isinstance(n.value, dict) for e in n.entries or ()]
    key_separator = text[keyed[0].key_end : keyed[0].node.start] if keyed else ": "
    between = [
        text[n.entries[0].node.end : n.entries[1].start]
        for n in containers
        if n.entries is not None and len(n.entries) > 1
    ]
    one_line = [s for s in between if not LINE_END.search(s)]
    item_separator = one_line[0] if one_line else "," + (" " if key_separator.endswith(" ") else "")
    return Style(newline, unit, key_separator, item_separator)


def same(a: JsonValue, b: JsonValue) -> bool:
    """Whether `a` and `b` are one JSON value of one type: 1 and 1.0, 0.0 and -0.0, or 1 and true
    are not, as their `repr` tells."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))
    return repr(a) == repr(b)


def indent_at(text: str, index: int) -> str:
    """The spaces and tabs that open the line of `text` that holds `index`."""
    line = text[max(text.rfind("\n", 0, index), text.rfind("\r", 0, index)) + 1 : index]
    return line[: len(line) - len(line.lstrip(" \t"))]


def nested_deeper(value: JsonValue) -> bool:
    """Whether `value`, which is depth 1, holds an object or an array deeper than MAX_DEPTH. A value
    that holds itself does."""
    level = [value]
    for _ in range(jsonio.MAX_DEPTH):
        level = [
            v
            for x in level
            if isinstance(x, (dict, list))
            for v in (x.values() if isinstance(x, dict) else x)
        ]
    return any(isinstance(x, (dict, list)) for x in level)


class Merge:
    """The edits that turn the values of a text into the values of a changed object. A float that
    the change writes and the text spells exactly is written in the text's spelling of it."""

    def __init__(self, text: str, top: Node, style: Style, where: str) -> None:
        self.text, self.style, self.where = text, style, where
        self.numbers: dict[str, str] = {}
        for n in walk(top):
            for e in n.entries or ():
                v = e.node.value
                if type(v) is float:
                    token = text[e.node.start : e.node.end]
                    try:
                        exact = Decimal(token) == Decimal(v)
                    except InvalidOperation:
                        exact = False
                    if exact:
                        self.numbers.setdefault(repr(v), token)

    def scalar(self, value: JsonValue) -> str:
        """The JSON text of a value that is no object and no array: a string with its characters
        raw, except a lone surrogate, which stays a `\\u` escape."""
        try:
            text = json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as e:
            raise HarnessError(
                f"{self.where}: the change sets a value of type {type(value).__name__}, "
                f"which is no JSON value: {e}"
            ) from None
        if isinstance(value, str):
            return LONE_SURROGATE.sub(lambda m: f"\\u{ord(m[0]):04x}", text)
        return self.numbers.get(repr(value), text)

    def render(self, value: JsonValue, indent: str, *, compact: bool) -> str:
        """The JSON text of `value`, whose first line follows text on a line indented by `indent`:
        on one line with the text's separators where `compact`, else one entry to a line."""
        style = self.style
        inner = indent + (style.unit or "")
        if isinstance(value, dict):
            opening, closing = "{", "}"
            items = [
                self.scalar(k) + style.key_separator + self.render(v, inner, compact=compact)
                for k, v in value.items()
            ]
        elif isinstance(value, list):
            opening, closing = "[", "]"
            items = [self.render(v, inner, compact=compact) for v in value]
        else:
            return self.scalar(value)
        if not items:
            return opening + closing
        if compact:
            return opening + style.item_separator.join(items) + closing
        newline = style.newline
        return opening + newline + inner + ("," + newline + inner).join(items) + newline + indent + closing

    def edits(self, node: Node, new: JsonValue, *, compact: bool) -> list[Edit]:
        """The edits of the span of `node` that give it the value `new`; `compact` where the object
        or the array that holds `node` is on one line."""
        if same(node.value, new):
            return []
        if node.entries and isinstance(node.value, dict) and isinstance(new, dict):
            pairs = [(e, new[e.key]) for e in node.entries if e.key is not None and e.key in new]
            added = [(k, v) for k, v in new.items() if k not in node.value]
            if pairs:
                return self.entry_edits(node, node.entries, pairs, added)
        elif node.entries and isinstance(node.value, list) and isinstance(new, list):
            pairs = self.kept_elements(node.entries, new)
            if pairs:
                added = [(None, v) for v in new[len(node.entries) :]]
                return self.entry_edits(node, node.entries, pairs, added)
        indent = indent_at(self.text, node.start)
        return [Edit(node.start, node.end, self.render(new, indent, compact=compact))]

    @staticmethod
    def kept_elements(entries: tuple[Entry, ...], new: list[JsonValue]) -> list[tuple[Entry, JsonValue]]:
        """The elements of an array that stay, each with its new value: each element in turn for an
        array that keeps or adds elements; for one that loses elements, the old elements that the
        new ones are, in order, or [] when the new array is no such subsequence."""
        if len(new) >= len(entries):
            return list(zip(entries, new, strict=False))
        pairs: list[tuple[Entry, JsonValue]] = []
        old = iter(entries)
        for value in new:
            e = next((e for e in old if same(e.node.value, value)), None)
            if e is None:
                return []
            pairs.append((e, value))
        return pairs

    def entry_edits(
        self,
        node: Node,
        entries: tuple[Entry, ...],
        pairs: Sequence[tuple[Entry, JsonValue]],
        added: Sequence[tuple[str | None, JsonValue]],
    ) -> list[Edit]:
        """The edits of an object or an array whose `entries` are those of the text: the entries of
        `pairs` stay with their new values, the others go with a separator, and the entries `added`
        follow the last one."""
        text = self.text
        compact = not LINE_END.search(text, node.start, entries[0].start)
        edits = [edit for e, value in pairs for edit in self.edits(e.node, value, compact=compact)]
        kept = {id(e) for e, _ in pairs}
        last = max(i for i, e in enumerate(entries) if id(e) in kept)
        # An entry before the last that stays goes up to the start of the entry after it, with
        # its separator; the entries after the last that stays go from that one's end.
        edits += [
            Edit(e.start, entries[i + 1].start, "") for i, e in enumerate(entries[:last]) if id(e) not in kept
        ]
        final = entries[-1]
        start, end = entries[last].node.end, final.node.end
        indent = indent_at(text, entries[last].start)
        key_separator = text[final.key_end : final.node.start]
        if not compact:
            separator = "," + self.style.newline + indent
        elif len(entries) > 1:
            separator = text[entries[0].node.end : entries[1].start]
        else:
            separator = self.style.item_separator
        new = "".join(
            separator
            + ("" if key is None else self.scalar(key) + key_separator)
            + self.render(value, indent, compact=compact)
            for key, value in added
        )
        if new or end > start:
            edits.append(Edit(start, end, new))
        return edits


def an_object(value: object, where: str) -> dict[str, JsonValue]:
    """`value`, the result of a change, which is an object."""
    if not isinstance(value, dict):
        raise HarnessError(f"{where}: the change returns {type(value).__name__}, not an object")
    return cast("dict[str, JsonValue]", value)


def merged(text: str, change: Change, *, where: str) -> str:
    """`text` with the values that `change` sets written again, and every other byte kept."""
    if not text.strip(WHITESPACE):
        text = "{}\n"
    data = jsonio.loads(text, where=where)
    top = parse(text, 0)
    new = an_object(change(data), where)
    if nested_deeper(new):
        raise HarnessError(f"{where}: the change nests a value deeper than {jsonio.MAX_DEPTH}")
    style = style_of(text, top)
    pieces: list[str] = []
    at = 0
    edits = Merge(text, top, style, where).edits(top, new, compact=style.unit is None)
    for edit in sorted(edits, key=lambda e: e.start):
        pieces += [text[at : edit.start], edit.new]
        at = edit.end
    result = "".join([*pieces, text[at:]])
    # A key of no string gives a text that is no JSON, which jsonio refuses here.
    jsonio.loads(result, where=f"{where}, as the change would write it")
    return result


def merge(path: str | os.PathLike[str], change: Change) -> None:
    """Apply `change` to the JSON file at `path`, keeping every byte outside the changed values."""
    given = pathlib.Path(path)
    target = given.resolve() if given.is_symlink() else given
    try:
        info = target.stat()
        # A read of a FIFO or a device can block, so only a regular file is read.
        regular = stat.S_ISREG(info.st_mode)
        mode, data = stat.S_IMODE(info.st_mode), target.read_bytes() if regular else b""
    except FileNotFoundError:
        regular, mode, data = True, 0o600, b""
    except OSError as e:
        raise HarnessError(f"cannot read {given}: {e.strerror}") from None
    except ValueError as e:  # a NUL character in the path
        raise HarnessError(f"cannot read {given}: {e}") from None
    if not regular:
        raise HarnessError(f"cannot read {given}: not a regular file")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise HarnessError(f"{given} is not UTF-8: {e.reason} at byte {e.start}") from None
    new = merged(text, change, where=str(given)).encode("utf-8")
    if new != data:
        fsutil.write_private(target, new, mode)
