"""The cases of `harness.ownedjson`: byte-preserving JSON merges, refusals, file modes, and
symlinks."""

import os
import pathlib
import stat
import tempfile
from typing import cast

from harness import HarnessError, fsutil, jsonio
from harness.ownedjson import Change, JsonValue, merge, merged


def setting(*keys: str, value: JsonValue) -> Change:
    """A change that sets the value at the path `keys`, and returns the object it changed."""

    def change(data: dict[str, JsonValue]) -> dict[str, JsonValue]:
        node = data
        for key in keys[:-1]:
            inner = node[key]
            if not isinstance(inner, dict):
                raise HarnessError(f"{key} is no object")
            node = inner
        node[keys[-1]] = value
        return data

    return change


def removing(key: str) -> Change:
    """A change that removes the top-level `key`."""

    def change(data: dict[str, JsonValue]) -> dict[str, JsonValue]:
        del data[key]
        return data

    return change


def appending(key: str, value: JsonValue) -> Change:
    """A change that appends `value` to the top-level array `key` where it is absent."""

    def change(data: dict[str, JsonValue]) -> dict[str, JsonValue]:
        array = data[key]
        if not isinstance(array, list):
            raise HarnessError(f"{key} is no array")
        if value not in array:
            array.append(value)
        return data

    return change


def keeping(data: dict[str, JsonValue]) -> dict[str, JsonValue]:
    """A change that returns the object it gets."""
    return data


def both(*changes: Change) -> Change:
    """The changes, one after the other."""

    def change(data: dict[str, JsonValue]) -> dict[str, JsonValue]:
        for c in changes:
            data = c(data)
        return data

    return change


def nested(depth: int) -> JsonValue:
    """Arrays nested `depth` deep."""
    value: JsonValue = []
    for _ in range(depth - 1):
        value = [value]
    return value


MINIFIED = '{"a":1,"settings":{"grants":{"allow":["command(git status)"],"deny":[],"ask":[]}}}'
# (label, the text before, the change, the text after)
CASES: list[tuple[str, str, Change, str]] = [
    (
        "key order and an indentation of 4",
        '{\n    "b": 1,\n    "a": 2,\n    "c": {\n        "d": "x"\n    }\n}\n',
        setting("a", value=5),
        '{\n    "b": 1,\n    "a": 5,\n    "c": {\n        "d": "x"\n    }\n}\n',
    ),
    ("separators", '{ "a" : 1 ,"b":2 }', setting("b", value=3), '{ "a" : 1 ,"b":3 }'),
    (
        "a minified file whose change finds its rule present",
        MINIFIED,
        setting("settings", "grants", "allow", value=["command(git status)"]),
        MINIFIED,
    ),
    (
        "a nested value in a minified file",
        '{"a":1,"b":{"c":true}}',
        setting("b", "c", value=False),
        '{"a":1,"b":{"c":false}}',
    ),
    ("a key added to a minified file", '{"a":1}', setting("z", value=2), '{"a":1,"z":2}'),
    (
        "a key added to an inner object indented by 2",
        '{\n  "x": {\n    "a": 1\n  }\n}\n',
        setting("x", "b", value="n"),
        '{\n  "x": {\n    "a": 1,\n    "b": "n"\n  }\n}\n',
    ),
    (
        "a key added to a file indented by 4",
        '{\n    "a": 1\n}\n',
        setting("b", value=True),
        '{\n    "a": 1,\n    "b": true\n}\n',
    ),
    (
        "CRLF line ends, a changed key and an added one",
        '{\r\n  "a": 1,\r\n  "b": 2\r\n}\r\n',
        both(setting("b", value=3), setting("c", value=4)),
        '{\r\n  "a": 1,\r\n  "b": 3,\r\n  "c": 4\r\n}\r\n',
    ),
    (
        "numbers that the change leaves keep their text",
        '{\n  "a": 1.0,\n  "b": 1e5,\n  "c": 1E+05,\n  "d": -0.0,\n  "e": 10\n}\n',
        setting("e", value=11),
        '{\n  "a": 1.0,\n  "b": 1e5,\n  "c": 1E+05,\n  "d": -0.0,\n  "e": 11\n}\n',
    ),
    (
        "escapes, raw characters and a surrogate escape stay; a changed string is written raw",
        '{\n  "a": "\\u2014",\n  "b": "\u2014",\n  "s": "\\ud800",\n  "n": 1\n}\n',
        setting("n", value="\u00e9\u2014"),
        '{\n  "a": "\\u2014",\n  "b": "\u2014",\n  "s": "\\ud800",\n  "n": "\u00e9\u2014"\n}\n',
    ),
    (
        "a lone surrogate is written as its escape",
        '{\n  "n": 1\n}\n',
        setting("n", value="\ud800"),
        '{\n  "n": "\\ud800"\n}\n',
    ),
    ("a file without a final newline", '{"a": 1}', setting("a", value=2), '{"a": 2}'),
    ("the empty text", "", keeping, "{}\n"),
    ("a text of whitespace only", " \n", keeping, "{}\n"),
    ("a key added to the empty text", "", setting("a", value=1), '{\n  "a": 1\n}\n'),
    ("a key added to {}", "{}", setting("a", value=1), '{\n  "a": 1\n}'),
    (
        "an object added to a file indented by 4",
        '{\n    "a": 1\n}\n',
        setting("o", value={"p": [1, "q"], "r": {}}),
        '{\n    "a": 1,\n    "o": {\n        "p": [\n            1,\n            "q"\n'
        '        ],\n        "r": {}\n    }\n}\n',
    ),
    (
        "an object added to a minified file",
        '{"a":1}',
        setting("o", value={"p": [1, 2]}),
        '{"a":1,"o":{"p":[1,2]}}',
    ),
    (
        "an empty array that gains a member, indented",
        '{\n  "allow": [],\n  "z": 1\n}\n',
        appending("allow", "x"),
        '{\n  "allow": [\n    "x"\n  ],\n  "z": 1\n}\n',
    ),
    (
        "an indented array that gains a member",
        '{\n  "allow": [\n    "x"\n  ]\n}\n',
        appending("allow", "y"),
        '{\n  "allow": [\n    "x",\n    "y"\n  ]\n}\n',
    ),
    (
        "a minified array that gains a member",
        '{"allow":["x"],"deny":[]}',
        both(appending("allow", "y"), appending("deny", "z")),
        '{"allow":["x","y"],"deny":["z"]}',
    ),
    (
        "a key removed in the middle",
        '{\n  "a": 1,\n  "b": 2,\n  "c": 3\n}\n',
        removing("b"),
        '{\n  "a": 1,\n  "c": 3\n}\n',
    ),
    ("the last key removed", '{\n  "a": 1,\n  "b": 2\n}\n', removing("b"), '{\n  "a": 1\n}\n'),
    ("the first key removed", '{"a":1,"b":2}', removing("a"), '{"b":2}'),
    ("the only key removed", '{\n  "a": 1\n}\n', removing("a"), "{}\n"),
    (
        "two last keys removed and one added",
        '{\n  "a": 1,\n  "b": 2,\n  "c": 3\n}\n',
        both(removing("b"), removing("c"), setting("d", value=4)),
        '{\n  "a": 1,\n  "d": 4\n}\n',
    ),
    (
        "an array member removed",
        '{"a": [1, 2, 3]}',
        setting("a", value=[1, 3]),
        '{"a": [1, 3]}',
    ),
    ("a value of another type", '{"a": [1, 2], "b": 1}', setting("a", value="x"), '{"a": "x", "b": 1}'),
    ("a number that keeps its value as another type", '{"a": 1.0}', setting("a", value=1), '{"a": 1}'),
    (
        "an object added to a text of several lines that indents nothing is indented by 2",
        '{\n"a": 1\n}\n',
        setting("o", value={"p": 1}),
        '{\n"a": 1,\n"o": {\n  "p": 1\n}\n}\n',
    ),
    ("a key added to a one-line text with spaces", '{"a": 1}', setting("z", value=2), '{"a": 1, "z": 2}'),
    (
        "a key added to a one-line object keeps that object's separator",
        '{"x": [1, 2], "o": {"a": 1,"b": 2}}',
        setting("o", "c", value=3),
        '{"x": [1, 2], "o": {"a": 1,"b": 2,"c": 3}}',
    ),
    ("-0.0 that becomes 0.0", '{"d": -0.0}', setting("d", value=0.0), '{"d": 0.0}'),
    ("an integer -0 that the change leaves", '{"a": -0, "b": 1}', setting("b", value=2), '{"a": -0, "b": 2}'),
    ("an integer 0 added beside -0 is written 0", '{"a": -0}', setting("b", value=0), '{"a": -0, "b": 0}'),
    (
        "an integer -0 that the change sets to 0 keeps its text",
        '{"a": -0}',
        setting("a", value=0),
        '{"a": -0}',
    ),
    (
        "a float 0.0 added beside 1e-400, which reads as 0.0, is written 0.0",
        '{"a": 1e-400}',
        setting("b", value=0.0),
        '{"a": 1e-400, "b": 0.0}',
    ),
    (
        "a float whose exponent Decimal cannot hold keeps its text",
        '{"a": 1e-99999999999999999999999}',
        setting("b", value=2),
        '{"a": 1e-99999999999999999999999, "b": 2}',
    ),
    (
        "a float 0.0 added beside a float whose exponent Decimal cannot hold is written 0.0",
        '{"a": 1e-99999999999999999999999}',
        setting("b", value=0.0),
        '{"a": 1e-99999999999999999999999, "b": 0.0}',
    ),
    (
        "a one-line array in a text of several lines gains a member",
        '{\n  "a": ["x"],\n  "b": 1\n}\n',
        appending("a", "y"),
        '{\n  "a": ["x", "y"],\n  "b": 1\n}\n',
    ),
    (
        "an array of the same length with a changed element keeps its spacing",
        '{"a": [1,  2], "b": 0}',
        setting("a", value=[1, 5]),
        '{"a": [1,  5], "b": 0}',
    ),
    (
        "an array that loses and reorders its elements is written again with the text's separator",
        '{"a": [1,  2, 3]}',
        setting("a", value=[3, 1]),
        '{"a": [3,  1]}',
    ),
    (
        "every key of a minified file after a line end replaced",
        '\n{"a":1}',
        lambda _data: {"b": 2},
        '\n{"b":2}',
    ),
    (
        "a number that moves in an array keeps its text",
        '{"a": [1e5, 2]}',
        setting("a", value=[2, 1e5, 4]),
        '{"a": [2, 1e5, 4]}',
    ),
    (
        "an object added to a one-line object of an indented file stays on that line",
        '{\n  "o": {"a": 1}\n}\n',
        setting("o", "p", value={"q": [1]}),
        '{\n  "o": {"a": 1, "p": {"q": [1]}}\n}\n',
    ),
    (
        "an object added to a minified file after a line end stays minified",
        '\n{"a":1}',
        setting("o", value={"p": 1}),
        '\n{"a":1,"o":{"p":1}}',
    ),
    (
        "lone CR line ends, an added key and a key added to a one-line object",
        '{\r  "a": 1,\r  "o": {"x": 1}\r}\r',
        both(setting("b", value=2), setting("o", "y", value=3)),
        '{\r  "a": 1,\r  "o": {"x": 1, "y": 3},\r  "b": 2\r}\r',
    ),
    (
        "lone CR line ends and an object added with its nested lines indented",
        '{\r  "a": 1\r}',
        setting("o", value={"p": [1, 2]}),
        '{\r  "a": 1,\r  "o": {\r    "p": [\r      1,\r      2\r    ]\r  }\r}',
    ),
    (
        f"a change that nests a value to a total depth of {jsonio.MAX_DEPTH}",
        '{"a":1}',
        setting("b", value=nested(jsonio.MAX_DEPTH - 1)),
        '{"a":1,"b":' + "[" * (jsonio.MAX_DEPTH - 1) + "]" * (jsonio.MAX_DEPTH - 1) + "}",
    ),
]

# (label, the text, the change): each raises HarnessError.
REFUSED: list[tuple[str, str, Change]] = [
    ("a key twice", '{\n  "a": 1,\n  "a": 2\n}\n', setting("z", value=1)),
    ("a key twice in an inner object", '{"o": {"a": 1, "a": 2}}', setting("z", value=1)),
    ("a top-level array", "[1]\n", lambda _data: {"z": 1}),
    ("a BOM", '\ufeff{"a": 1}\n', setting("z", value=1)),
    ("NaN", '{"a": NaN}', setting("z", value=1)),
    ("a nesting deeper than 200", '{"a": ' + "[" * 200 + "]" * 200 + "}", setting("z", value=1)),
    ("a change that sets NaN", '{"a": 1}', setting("a", value=float("nan"))),
    ("a change that sets a value of no JSON type", '{"a": 1}', setting("a", value=cast("JsonValue", {1}))),
    ("a change that returns no object", '{"a": 1}', lambda _data: cast("dict[str, JsonValue]", [])),
    (
        f"a change that nests a value to a total depth of {jsonio.MAX_DEPTH + 1}",
        '{"a": 1}',
        setting("b", value=nested(jsonio.MAX_DEPTH)),
    ),
    ("a change that nests a value 2000 deep", '{"a": 1}', setting("b", value=nested(2000))),
    (
        "a change that sets a key of no string",
        '{"a": 1}',
        lambda data: cast("dict[str, JsonValue]", {**data, 1: 2}),
    ),
    ("a change that sets an integer of 5000 digits", '{"a": 1}', setting("b", value=10**5000)),
]
# A text that the message of a REFUSED row holds beside the path, by the row's label.
REFUSED_SAYS = {
    f"a change that nests a value to a total depth of {jsonio.MAX_DEPTH + 1}": "nests a value deeper than",
}


def refusal(path: pathlib.Path, change: Change) -> str:
    """The message of the HarnessError that `merge(path, change)` raises, or `written`. A ValueError
    or an ArithmeticError, which no input may raise, is returned as its type and message, so that
    the case that meets it fails."""
    try:
        merge(path, change)
    except HarnessError as e:
        return str(e)
    except (ValueError, ArithmeticError) as e:
        return f"{type(e).__name__}: {e}"
    return "written"


def table_cases(case: fsutil.Case, root: pathlib.Path) -> None:
    """The cases of CASES and REFUSED, each on a file of its own below `root`."""
    for i, (label, before, change, after) in enumerate(CASES):
        path = root / f"case-{i}.json"
        path.write_bytes(before.encode("utf-8"))
        message = refusal(path, change)
        got = path.read_bytes().decode("utf-8") if message == "written" else message
        case(f"merge: {label} -> {got!r}, want {after!r}", ok=got == after)
    for i, (label, before, change) in enumerate(REFUSED):
        path = root / f"refused-{i}.json"
        path.write_bytes(before.encode("utf-8"))
        message = refusal(path, change)
        kept = path.read_bytes() == before.encode("utf-8")
        says = REFUSED_SAYS.get(label, "")
        case(
            f"merge: {label} is refused, names the file{f' and says {says!r}' if says else ''} "
            f"and keeps its bytes -> {message}, kept {kept}",
            ok=str(path) in message and says in message and kept,
        )


def file_cases(case: fsutil.Case, root: pathlib.Path) -> None:
    """The cases of the file that `merge` writes: its mode, a missing file, a symlink, bytes that are
    not UTF-8, and a change that keeps the object."""
    got = merged('{"a": 1}', setting("a", value=2), where="w")
    case(
        f"merged returns the text and writes nothing -> {got!r}",
        ok=got == '{"a": 2}' and not list(root.iterdir()),
    )

    path = root / "mode.json"
    path.write_bytes(b'{"a": 1}\n')
    path.chmod(0o644)
    merge(path, setting("a", value=2))
    got_mode = oct(stat.S_IMODE(path.stat().st_mode))
    case(f"merge keeps the file's mode 0o644 -> {got_mode}", ok=got_mode == oct(0o644))

    path = root / "missing.json"
    merge(path, setting("a", value=1))
    got_mode = oct(stat.S_IMODE(path.stat().st_mode))
    got = path.read_bytes()
    case(
        f"merge creates a missing file with mode 0o600 -> {got_mode}, {got!r}",
        ok=got_mode == oct(0o600) and got == b'{\n  "a": 1\n}\n',
    )

    target = root / "target.json"
    target.write_bytes(b'{"a": 1}\n')
    target.chmod(0o640)
    link = root / "link.json"
    link.symlink_to(target)
    merge(link, setting("a", value=2))
    got = target.read_bytes()
    got_mode = oct(stat.S_IMODE(target.stat().st_mode))
    case(
        f"merge through a symlink writes its target with the target's mode, and the link stays -> "
        f"link {link.is_symlink()}, {got!r}, {got_mode}",
        ok=link.is_symlink() and got == b'{"a": 2}\n' and got_mode == oct(0o640),
    )

    path = root / "latin1.json"
    path.write_bytes(b'{"a": "\xe9"}')
    message = refusal(path, setting("a", value=2))
    case(f"merge refuses a file that is not UTF-8 and names it -> {message}", ok=str(path) in message)

    path = root / "directory.json"
    path.mkdir()
    message = refusal(path, setting("a", value=2))
    case(f"merge refuses a path that is a directory and names it -> {message}", ok=str(path) in message)

    path = root / "fifo.json"
    os.mkfifo(path)
    message = refusal(path, setting("a", value=2))
    case(
        f"merge refuses a FIFO, not reads it, and names it -> {message}",
        ok=str(path) in message and "not a regular file" in message,
    )

    path = root / "loop.json"
    path.symlink_to(path.name)
    message = refusal(path, setting("a", value=2))
    case(f"merge refuses a symlink that loops and names it -> {message}", ok=str(path) in message)

    message = refusal(root / "a\0b.json", setting("a", value=2))
    case(f"merge refuses a path with a NUL character -> {message!r}", ok="a\0b.json" in message)

    path = root / "same.json"
    path.write_bytes(b'{"a": 1}')
    before = path.stat().st_ino
    merge(path, keeping)
    case("merge leaves a file that the change keeps as it is", ok=path.stat().st_ino == before)


def selftest() -> tuple[int, int]:
    """The cases of `harness.ownedjson`: (number of cases, number wrong)."""
    total = wrong = 0

    def case(label: str, *, ok: bool) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  ownedjson: {label}")

    with tempfile.TemporaryDirectory(prefix="harness-ownedjson-") as tmp:
        (pathlib.Path(tmp) / "table").mkdir()
        table_cases(case, pathlib.Path(tmp) / "table")
        (pathlib.Path(tmp) / "files").mkdir()
        file_cases(case, pathlib.Path(tmp) / "files")
    return total, wrong
