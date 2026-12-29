"""The reader of JSON text: `loads` and `load` return the top-level value of a JSON text, and
refuse with `HarnessError` what Python's `json` accepts but another program reads otherwise.

`json` keeps the last value of a key that an object holds twice, reads `NaN`, `Infinity` and
`-Infinity`, reads a number that overflows as infinity, and raises `RecursionError` on a deep
nesting. Here each of them is refused with a message that names the text's `where` and the line of
the offence, as is a nesting deeper than MAX_DEPTH, where the top-level value is depth 1. An empty
text, a text that starts with a byte order mark, and a top level of another type than `top` names
(an object by default; `list`, `str`, or `object` for any value) are refused with a message that
names `where`. No other exception leaves `loads` or `load`.

The module imports only the standard library and `HarnessError` of its package, so that it runs in
any package that defines a `HarnessError`.
"""

import json
import math
import os
import pathlib
import re
import stat
from typing import NoReturn, cast, overload

from . import HarnessError

type JsonValue = dict[str, JsonValue] | list[JsonValue] | str | int | float | bool | None

MAX_DEPTH = 200
BOM = chr(0xFEFF)
# JSON's whitespace; a text of these alone is empty.
WHITESPACE = " \t\r\n"
# A string up to its closing quote, in a form that matches in one pass without backtracking.
STRING = r'"[^"\\]*(?:\\.[^"\\]*)*"'
# A string, the rest of a string that no quote closes, or a bracket: the depth scan counts the
# brackets outside the strings, in time linear in the text.
BRACKET = re.compile(STRING + r"?|[\[\]{}]", re.DOTALL)
# The tokens that locate a refused value: a string, a number, a constant and the punctuation. The
# letters of `true`, `false` and `null` match nothing and are skipped.
TOKEN = re.compile(
    rf"(?P<string>{STRING})"
    r"|(?P<number>-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)"
    r"|(?P<constant>-?Infinity|NaN)"
    r"|(?P<punctuation>[{}\[\]:,])",
    re.DOTALL,
)
# Decodes the key of an object, which the parser has read.
DECODER = json.JSONDecoder()
# The types that the `top` of `loads` and `load` names, with the kind of the top level that each takes.
TOPS: dict[type[object], str] = {
    dict: "a JSON object",
    list: "a JSON array",
    str: "a JSON string",
    object: "a JSON value",
}


class OffenceError(Exception):
    """An offence that a hook of `json.loads` meets: `duplicate`, `constant` or `overflow`."""

    def __init__(self, kind: str, token: str) -> None:
        super().__init__(kind, token)
        self.kind, self.token = kind, token


def unique(pairs: list[tuple[str, JsonValue]]) -> dict[str, JsonValue]:
    """The object of `pairs`; a key that occurs twice is an offence."""
    found = dict(pairs)
    if len(found) < len(pairs):
        seen: set[str] = set()
        for key, _ in pairs:
            if key in seen:
                raise OffenceError("duplicate", key)
            seen.add(key)
    return found


def constant(token: str) -> NoReturn:
    """`NaN`, `Infinity` and `-Infinity`, which JSON does not allow, are an offence."""
    raise OffenceError("constant", token)


def finite(token: str) -> float:
    """The value of a number with a fraction or an exponent; one that overflows is an offence."""
    value = float(token)
    if math.isinf(value):
        raise OffenceError("overflow", token)
    return value


def overflows(number: str) -> bool:
    """Whether a number token with a fraction or an exponent reads as infinity; an integer reads as
    an `int`, which does not overflow."""
    return any(c in number for c in ".eE") and math.isinf(float(number))


def line_of(text: str, index: int) -> int:
    """The line of `text`, from 1, that holds the character at `index`."""
    return text.count("\n", 0, index) + 1


def too_deep(text: str) -> int | None:
    """The index of the first bracket outside a string that opens depth MAX_DEPTH + 1, or None."""
    depth = 0
    for m in BRACKET.finditer(text):
        if m.group() in ("[", "{"):
            depth += 1
            if depth > MAX_DEPTH:
                return m.start()
        elif m.group() in ("]", "}"):
            depth -= 1
    return None


def located(text: str) -> int:
    """The index in `text` of the offence that the parser meets first. The parser reads the text in
    order: it raises at a constant or an overflow where it reads one, and at a key twice where the
    object that holds the key ends, naming the first key of that object that repeats. The tokens up
    to the offence are valid JSON."""
    keys: list[set[str] | None] = []  # per open bracket: the keys of an object, None for an array
    repeats: list[int] = []  # per open bracket: the index of its first key that repeats, or -1
    expect_key = False
    for m in TOKEN.finditer(text):
        piece, kind = m.group(), m.lastgroup
        if kind == "constant" or (kind == "number" and overflows(piece)):
            return m.start()
        if piece in ("{", "["):
            keys.append(set() if piece == "{" else None)
            repeats.append(-1)
            expect_key = piece == "{"
        elif piece in ("}", "]"):
            keys.pop()
            if (repeat := repeats.pop()) >= 0:
                return repeat
            expect_key = False
        elif piece in (",", ":"):
            expect_key = piece == ","
        elif kind == "string" and expect_key and (seen := keys[-1]) is not None:
            key: str = DECODER.raw_decode(piece)[0]
            if key in seen and repeats[-1] < 0:
                repeats[-1] = m.start()
            seen.add(key)
            expect_key = False
    raise AssertionError(f"no offence in {len(text)} characters that the parser refused")


def kind_of(value: object) -> str:
    """The JSON kind of a top-level value."""
    if isinstance(value, dict):
        return "a JSON object"
    if isinstance(value, list):
        return "an array"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, bool):
        return "a boolean"
    return "null" if value is None else "a number"


@overload
def loads(text: str, *, where: str, top: type[dict[str, object]] = ...) -> dict[str, JsonValue]: ...
@overload
def loads(text: str, *, where: str, top: type[list[object]]) -> list[JsonValue]: ...
@overload
def loads(text: str, *, where: str, top: type[str]) -> str: ...
@overload
def loads(text: str, *, where: str, top: type[object]) -> JsonValue: ...
def loads(text: str, *, where: str, top: type[object] = dict) -> JsonValue:
    """The JSON value of `text`, whose top level is of the type `top`: an object by default,
    `list` or `str`, or any value for `object`; `where` names the text in a refusal."""
    if text.startswith(BOM):
        raise HarnessError(f"{where}: starts with a byte order mark (U+FEFF), which JSON does not allow")
    if not text.strip(WHITESPACE):
        raise HarnessError(f"{where}: empty, where {TOPS[top]} belongs")
    deep = too_deep(text)
    if deep is not None:
        raise HarnessError(f"{where}: line {line_of(text, deep)}: nested deeper than {MAX_DEPTH}")
    try:
        value: object = json.loads(
            text, object_pairs_hook=unique, parse_constant=constant, parse_float=finite
        )
    except OffenceError as e:
        what = {
            "duplicate": f"the key {json.dumps(e.token, ensure_ascii=False)} occurs twice in one object",
            "constant": f"{e.token} is not a JSON number",
            "overflow": f"the number {e.token} overflows to infinity",
        }[e.kind]
        raise HarnessError(f"{where}: line {line_of(text, located(text))}: {what}") from None
    except json.JSONDecodeError as e:
        raise HarnessError(f"{where}: line {e.lineno}: not JSON: {e.msg}") from None
    except ValueError as e:  # an integer of more digits than `int` reads
        raise HarnessError(f"{where}: not JSON: {e}") from None
    if not isinstance(value, top):
        raise HarnessError(f"{where}: the top level is {kind_of(value)}, not {TOPS[top]}")
    return cast("JsonValue", value)


@overload
def load(path: str | os.PathLike[str], *, top: type[dict[str, object]] = ...) -> dict[str, JsonValue]: ...
@overload
def load(path: str | os.PathLike[str], *, top: type[list[object]]) -> list[JsonValue]: ...
@overload
def load(path: str | os.PathLike[str], *, top: type[str]) -> str: ...
@overload
def load(path: str | os.PathLike[str], *, top: type[object]) -> JsonValue: ...
def load(path: str | os.PathLike[str], *, top: type[object] = dict) -> JsonValue:
    """The JSON value of the UTF-8 file at `path`, whose top level is of the type `top` (an
    object by default; `list`, `str`, or `object` for any value); a refusal names the path."""
    p = pathlib.Path(path)
    try:
        # A read of a FIFO or a device can block, so only a regular file is read.
        regular = stat.S_ISREG(p.stat().st_mode)
        data = p.read_bytes() if regular else b""
    except OSError as e:
        raise HarnessError(f"cannot read {p}: {e.strerror}") from None
    except ValueError as e:  # a NUL character in the path
        raise HarnessError(f"cannot read {p}: {e}") from None
    if not regular:
        raise HarnessError(f"cannot read {p}: not a regular file")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise HarnessError(f"{p} is not UTF-8: {e.reason} at byte {e.start}") from None
    return loads(text, where=str(p), top=top)
