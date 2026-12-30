"""The Python 3.0 syntax subset check (`outside_syntax`) for `bin/harness` and
`githooks/pre-commit-wiki`.

The test cases of the Python environment of the harness live in `tests/harness/environment.py`.
"""

import ast
import io
import re
import tokenize

# The closed set of forms that bin/harness may use: the node types of `ast`, the token types and
# the operators that it uses, each of which Python 3.0 reads.
NODES = frozenset(
    [
        "Add",
        "And",
        "Assign",
        "Attribute",
        "AugAssign",
        "BinOp",
        "BoolOp",
        "Call",
        "ClassDef",
        "Compare",
        "Constant",
        "Dict",
        "Eq",
        "ExceptHandler",
        "Expr",
        "For",
        "FunctionDef",
        "If",
        "IfExp",
        "Import",
        "ImportFrom",
        "Is",
        "List",
        "ListComp",
        "Load",
        "Lt",
        "Mod",
        "Module",
        "Name",
        "Not",
        "NotEq",
        "Or",
        "Raise",
        "Return",
        "Slice",
        "Store",
        "Subscript",
        "Try",
        "Tuple",
        "USub",
        "UnaryOp",
        "With",
        "alias",
        "arg",
        "arguments",
        "comprehension",
        "keyword",
        "withitem",
    ]
)
TOKENS = frozenset(
    ["NAME", "OP", "STRING", "NUMBER", "NEWLINE", "NL", "COMMENT", "INDENT", "DEDENT", "ENDMARKER"]
)
OPERATORS = frozenset(
    ["!=", "%", "(", ")", "+", "+=", ",", "-", ".", ":", "<", "=", "==", "[", "]", "{", "}"]
)
NUMBER = re.compile(r"0|[1-9][0-9]*|0o[0-7]+")


def outside_syntax(text: str) -> list[str]:
    """Each form in `text` outside the closed set that bin/harness may use, as "<rule> at line N",
    or an empty list. The set holds the node types of NODES, the token types of TOKENS, the
    operators of OPERATORS, strings with no prefix and no \\N escape, the numbers of NUMBER and
    ASCII text, and the rules on shapes that the node types do not show: a `with` has one item, no
    `with` is followed by `(`, and no `,` stands at bracket depth 0 between an `except` and the
    first `:` at depth 0 after it, as the `except` clause of Python 3.0 requires. Every other form
    is outside the set, also where Python 3.0 reads it. A text that the running Python does not
    parse gives only its syntax error."""
    try:
        tree = ast.parse(text)
    except SyntaxError as e:
        return [f"syntax error ({e.msg}) at line {e.lineno}"]
    found: set[str] = set()
    lines = text.encode().splitlines()
    for n in ast.walk(tree):
        line = getattr(n, "lineno", 1)
        if type(n).__name__ not in NODES:
            found.add(f"node {type(n).__name__} at line {line}")
        if isinstance(n, ast.With) and len(n.items) != 1:
            found.add(f"with of {len(n.items)} items at line {line}")
    tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    types = {getattr(tokenize, name) for name in TOKENS}
    # The scan of an `except` clause: its line and its bracket depth, from the NAME `except` to
    # the first `:` at depth 0, or None outside a clause.
    scan: list[int] | None = None
    for t, after in zip(tokens, [*tokens[1:], None], strict=True):
        line = t.start[0]
        if t.type == tokenize.NAME and t.string == "except":
            scan = [line, 0]
        elif scan is not None and t.type == tokenize.OP:
            if t.string in ("(", "[", "{"):
                scan[1] += 1
            elif t.string in (")", "]", "}"):
                scan[1] -= 1
            elif t.string == ":" and scan[1] == 0:
                scan = None
            elif t.string == "," and scan[1] == 0:
                found.add(f"unparenthesized except at line {scan[0]}")
        if t.type not in types:
            found.add(f"token {tokenize.tok_name[t.type]} at line {line}")
        if t.type == tokenize.OP and t.string not in OPERATORS:
            found.add(f"operator {t.string} at line {line}")
        if t.type == tokenize.STRING and t.string[0] not in "'\"":
            found.add(f"string prefix at line {line}")
        if t.type == tokenize.STRING and "\\N" in t.string:
            found.add(f"\\N escape at line {line}")
        if t.type == tokenize.NUMBER and not NUMBER.fullmatch(t.string):
            found.add(f"number at line {line}")
        if (
            t.type == tokenize.NAME
            and t.string == "with"
            and after is not None
            and after.type == tokenize.OP
            and after.string == "("
        ):
            found.add(f"parenthesized with at line {line}")
    for number, line_bytes in enumerate(lines, 1):
        if not line_bytes.isascii():
            found.add(f"non-ASCII at line {number}")
    return sorted(found)
