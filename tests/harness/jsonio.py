"""The cases of `harness.jsonio`: `loads` and `load`, each refusal and its line, depth limits,
and each kind of top level under each `top`."""

import os
import pathlib
import tempfile
import time
from typing import Protocol

from harness import HarnessError
from harness.jsonio import BOM, MAX_DEPTH, TOPS, JsonValue, load, loads

# Every fixture of a refusal puts its offence on line 7, and no other 7 is in it.
WHERE = "the-where-text"
# The seconds that a refusal of a text of 400 KB takes at most; a linear scan takes milliseconds.
SLOW = 10
# Line 3 holds a finite number, so an overflow is told from the first number of the text.
HEAD = '{\n  "a": true,\n  "b": 1.5,\n  "c": true,\n  "o": {\n    "x": true,\n'  # lines 1-6
TAIL = "\n  }\n}\n"
DUPLICATE = (
    '{\n  "a": true,\n  "b": true,\n  "c": true,\n  "o": {\n    "k": "first",\n    "k": "second"\n  }\n}\n'
)


def at_seven(value: str) -> str:
    """A text whose line 7 is `    "k": <value>`, inside the object "o" at depth 2."""
    return f'{HEAD}    "k": {value}{TAIL}'


def refusal(text: str) -> str:
    """The message of the HarnessError that `loads(text)` raises, or `accepted`."""
    try:
        loads(text, where=WHERE)
    except HarnessError as e:
        return str(e)
    return "accepted"


def load_refusal(path: pathlib.Path, *, top: type[object] = dict) -> str:
    """The message of the HarnessError that `load(path, top=top)` raises, or `accepted`."""
    try:
        load(path, top=top)
    except HarnessError as e:
        return str(e)
    return "accepted"


def on_line_seven(message: str, where: str = WHERE) -> bool:
    """Whether `message` names `where` and line 7."""
    return where in message and "line 7" in message.replace(where, "")


class Case(Protocol):
    """The recorder of one case: its label and its verdict."""

    def __call__(self, label: str, *, ok: bool) -> None: ...


def top_refusal(text: str, top: type[object]) -> str:
    """The message of the HarnessError that `loads(text, top=top)` raises, or `accepted`."""
    try:
        loads(text, where=WHERE, top=top)
    except HarnessError as e:
        return str(e)
    return "accepted"


def top_cases(case: Case) -> None:
    """Each type that `top` names takes its kind of top level and refuses every other kind."""
    texts = {"object": '{"a": 1}', "array": "[1]", "string": '"s"', "number": "1", "null": "null"}
    takes: dict[type[object], set[str]] = {
        dict: {"object"},
        list: {"array"},
        str: {"string"},
        object: set(texts),
    }
    for top, kinds in takes.items():
        for kind, text in texts.items():
            message = top_refusal(text, top)
            want = "accepted" if kind in kinds else "refused"
            got = "accepted" if message == "accepted" else "refused"
            case(
                f"top={top.__name__}: a top-level {kind} is {want} -> {message}",
                ok=got == want and (got == "accepted" or (WHERE in message and TOPS[top] in message)),
            )
    for text, top, value in (
        ('[1, {"b": null}]', list, [1, {"b": None}]),
        ('"s"', str, "s"),
        ("2.5", object, 2.5),
        ("null", object, None),
    ):
        got: JsonValue = loads(text, where=WHERE, top=top)
        case(f"top={top.__name__}: {text} -> {got!r}", ok=got == value and type(got) is type(value))
    for label, text in (
        ("a key twice inside the array", '[{"k": 1, "k": 2}]'),
        ("NaN in the array", "[NaN]"),
        ("the empty text", ""),
        ("a text that starts with U+FEFF", BOM + "[1]"),
    ):
        message = top_refusal(text, list)
        case(f"top=list: {label} is refused and names where -> {message}", ok=WHERE in message)


def value_cases(case: Case) -> None:
    """The signature of `loads`, a value, CRLF line ends, and the refusals that name a line."""
    code = loads.__code__
    params = code.co_varnames[: code.co_argcount]
    keywords = code.co_varnames[code.co_argcount : code.co_argcount + code.co_kwonlyargcount]
    defaults = loads.__kwdefaults__
    case(
        f"loads(text, *, where, top=dict): {params}, keyword-only {keywords}, {defaults}",
        ok=params == ("text",) and keywords == ("where", "top") and defaults == {"top": dict},
    )
    top_cases(case)
    value: dict[str, JsonValue] = {"a": [1, 2.5, "x", True, None], "b": {"c": "é"}, "d": 0.0}
    text = '{"a": [1, 2.5, "x", true, null], "b": {"c": "é"}, "d": 1e-400}'
    got = loads(text, where=WHERE)
    case(f"an object of arrays, numbers, strings, true, null and 1e-400 -> {got}", ok=got == value)
    got = loads('{\r\n  "a": 1,\r\n  "b": [\r\n    2\r\n  ]\r\n}\r\n', where=WHERE)
    case(f"CRLF line ends -> {got}", ok=got == {"a": 1, "b": [2]})

    message = refusal(DUPLICATE)
    case(
        f"a key twice in a nested object, the second on line 7, names the key -> {message}",
        ok=on_line_seven(message) and '"k"' in message,
    )
    message = refusal(at_seven('{"\\u006b": 1, "k": 2}'))
    case(f"a key twice, once as an escape -> {message}", ok=on_line_seven(message))
    # The inner object's key "k" is no duplicate of the outer "k" on line 5.
    message = refusal('{\n  "o": {\n    "k": 1\n  },\n  "k": 2,\n  "z": 1,\n  "z": 2\n}\n')
    case(
        f"a key of a closed inner object and the outer one; the key twice is named -> {message}",
        ok=on_line_seven(message) and '"z"' in message,
    )
    # The parser names the first key of an object that repeats: "q" on line 7, not "r" on line 9.
    message = refusal('{\n  "q": 1,\n' + "\n" * 4 + '  "q": 2,\n  "r": 1,\n  "r": 2\n}\n')
    case(f"two keys twice in one object, the first on line 7 -> {message}", ok=on_line_seven(message))
    # The parser meets the key twice of the inner object first, where that object ends.
    for outer, inner in (("k", "x"), ("k", "k")):
        text = (
            f'{{\n  "{outer}": 1,\n  "{outer}": 2,\n  "o": {{\n    "a": 1,\n    "{inner}": 1,\n'
            f'    "{inner}": 2\n  }}\n}}\n'
        )
        message = refusal(text)
        case(
            f"a key twice on lines 2-3 and {inner!r} twice on lines 6-7 of an inner object -> {message}",
            ok=on_line_seven(message) and f'"{inner}"' in message,
        )
    for token in ("NaN", "Infinity", "-Infinity", "1e400", "-1e400"):
        message = refusal(at_seven(token))
        case(f"{token} on line 7 -> {message}", ok=on_line_seven(message))
    # The parser meets NaN before the object with the key twice ends, so NaN is the offence.
    message = refusal('{"k": 1, "k":' + "\n" * 6 + "NaN}")
    case(
        f"NaN on line 7 after a key twice on line 1 -> {message}",
        ok=on_line_seven(message) and "NaN" in message,
    )
    # Line 2 holds an integer of 400 digits, which `float` reads as infinity and JSON allows.
    message = refusal('{\n  "i": ' + "1" * 400 + ",\n" + "\n" * 4 + '  "f": 1e400\n}\n')
    case(f"1e400 on line 7 after an integer of 400 digits -> {message[:200]}", ok=on_line_seven(message))
    message = refusal(at_seven('"NaN Infinity 1e400 ' + "[" * (MAX_DEPTH + 1) + '"'))
    case(f"NaN, Infinity, 1e400 and 201 brackets inside a string -> {message}", ok=message == "accepted")


def text_cases(case: Case) -> None:
    """The depth, and the refusals of a whole text."""
    # Depth: the top-level object is 1, "o" is 2, and each bracket of line 7 one more.
    message = refusal(at_seven("[" * (MAX_DEPTH - 2) + "]" * (MAX_DEPTH - 2)))
    case(f"a nesting of depth {MAX_DEPTH} is read -> {message}", ok=message == "accepted")
    message = refusal(at_seven("[" + "[], " * (MAX_DEPTH + 1) + "[]]"))
    case(f"{MAX_DEPTH + 2} sibling arrays at depth 4 are read -> {message}", ok=message == "accepted")
    for depth in (MAX_DEPTH + 1, 100000):
        message = refusal(at_seven("[" * (depth - 2) + "]" * (depth - 2)))
        case(f"a nesting of depth {depth} on line 7 -> {message[:200]}", ok=on_line_seven(message))

    for label, text in (
        ("the empty text", ""),
        ("a text of whitespace only", " \n\t\r\n"),
        ("a top-level array", "[1, 2]\n"),
        ("a top-level string", '"x"\n'),
        ("a top-level null", "null"),
        ("a text that starts with U+FEFF", BOM + '{"a": 1}\n'),
    ):
        message = refusal(text)
        case(f"{label} is refused and names where -> {message}", ok=WHERE in message)
    message = refusal('{\n  "a": 1,\n  "b": 2,\n  "c": 3,\n  "d": 4,\n  "e": 5,\n  "f": }\n')
    case(f"a syntax error on line 7 -> {message}", ok=on_line_seven(message))
    message = refusal('{"a": ' + "1" * 5000 + "}")
    case(f"an integer of 5000 digits is refused, not a ValueError -> {message[:200]}", ok=WHERE in message)
    # A scan that tries each quote of an unclosed string as a string's start takes minutes here.
    start = time.perf_counter()
    message = refusal('{"a": "' + '\\"' * 200000)
    seconds = time.perf_counter() - start
    case(
        f"a string of 200000 escaped quotes that no quote closes is refused in {seconds:.2f} s -> "
        f"{message[:200]}",
        ok=WHERE in message and seconds < SLOW,
    )


def file_cases(case: Case, root: pathlib.Path) -> None:
    """The cases of `load`, on files below `root`."""
    path = root / "a.json"
    path.write_bytes(b'{"a": [1, 2.5, "x", true, null], "b": {"c": "\xc3\xa9"}}')
    got = load(path)
    case(f"load reads a file -> {got}", ok=got == {"a": [1, 2.5, "x", True, None], "b": {"c": "é"}})
    message = load_refusal(path, top=list)
    case(
        f"load(top=list): refuses a JSON object and names path -> {message}",
        ok=str(path) in message and TOPS[list] in message,
    )
    path.write_bytes(b'[1, {"b": null}]')
    got_list = load(path, top=list)
    case(f"load(top=list) reads an array -> {got_list}", ok=got_list == [1, {"b": None}])
    message = load_refusal(path)
    case(
        f"load(top=dict): refuses a JSON array and names path -> {message}",
        ok=str(path) in message and TOPS[dict] in message,
    )
    path.write_bytes(b'"s"')
    got_str = load(path, top=str)
    case(f"load(top=str) reads a string -> {got_str!r}", ok=got_str == "s")
    want_any: JsonValue = 2.5
    path.write_bytes(b"2.5")
    got_any = load(path, top=object)
    case(f"load(top=object) reads any value -> {got_any!r}", ok=got_any == want_any)
    path.write_bytes(DUPLICATE.encode())
    message = load_refusal(path)
    case(f"load: a key twice on line 7 -> {message}", ok=on_line_seven(message, str(path)))
    path.write_bytes(b'\xef\xbb\xbf{"a": 1}\n')
    message = load_refusal(path)
    case(f"load: a file that starts with EF BB BF -> {message}", ok=str(path) in message)
    path.write_bytes(b'{"a": "\xff"}')
    message = load_refusal(path)
    case(
        f"load: a byte that is not UTF-8 names the path and the offset -> {message}",
        ok=str(path) in message and "byte 7" in message,
    )
    missing = root / "missing.json"
    message = load_refusal(missing)
    case(f"load: a missing file names the path -> {message}", ok=str(missing) in message)
    message = load_refusal(root / "a\0b.json")
    case(f"load: a path with a NUL character is refused -> {message!r}", ok="a\0b.json" in message)
    fifo = root / "fifo.json"
    os.mkfifo(fifo)
    message = load_refusal(fifo)
    case(
        f"load: a FIFO is refused, not read -> {message}",
        ok=str(fifo) in message and "not a regular file" in message,
    )


def selftest() -> tuple[int, int]:
    """The cases of `harness.jsonio`: (number of cases, number wrong)."""
    total = wrong = 0

    def case(label: str, *, ok: bool) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  jsonio: {label}")

    value_cases(case)
    text_cases(case)
    with tempfile.TemporaryDirectory(prefix="harness-jsonio-") as tmp:
        file_cases(case, pathlib.Path(tmp))
    return total, wrong
