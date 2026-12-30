"""`harness wiki-lint`: the structural lint of the Markdown that carries claims and cross
references.

    harness wiki-lint                    # those of the four trees that are cloned
    harness wiki-lint Knowledge          # one of them
    harness wiki-lint --strict           # warnings fail too
    harness wiki-lint --quiet            # the errors, the counts and the totals only

The trees are the two vaults `Knowledge/` and `Environment/` and the two reference trees `Tasks/`
and `Library/` below the research root, $RESEARCH_ROOT, else ~/Research: the `SCOPES` below.
Without a tree named, the lint skips a tree that is not cloned on this machine and names it in the
report; a path into it counts as a path into any other repository that is not cloned. A tree
that is named must exist.

A **vault** is a wiki: one claim per page and `[[wiki-links]]`. It gets every check. A **reference
tree** is a work queue (`Tasks/`) or a catalogue of other people's papers (`Library/`), dense in
paths into the rest of the tree; it gets the checks of paths and line citations, and `Tasks/` also
gets the schema of the task board. Every check is deterministic and reads the working tree: no
model, no index, no network.

The checks, numbered as the comments below number them:

  1     a frontmatter block that never closes, does not parse, or repeats a key: ERROR
  2-4   `verified:` that is no YYYY-MM-DD date, and each `depends_on` entry that is no mapping,
        has no `path`, names a missing path or an anchor that its file no longer holds: ERROR; a
        dependency whose file changed after `verified:` (the UTC date of its mtime): WARN
  5     a `checks:` file that does not exist: ERROR
  6     a wiki-link broken across a newline, or one from a vault into the other vault: ERROR; one
        from a reference tree into a vault: WARN; one that names no page: WARN
  7     a vault page that nothing links to: WARN
  8-9   a backticked path that does not exist: WARN; a line citation past the end of its file:
        ERROR; `Formal/A.lean` also names `Formal/Formal/A.lean`, as `Root.resolve` says
  10    a generated block with no generator: WARN
  13    a topic of `Knowledge/` without its `Projects/` counterpart, and the reverse: WARN
  14    the task board's schema in `Tasks/`
  scope a tree that holds no Markdown: ERROR

Each `CHANGELOG.md` is skipped; `Tasks/Archive/`, `Tasks/Evidence/` and each directory that holds
a `.lint-records` file are records, which the checks of paths, line citations and unwritten links
skip. ERROR is a claim that is certainly false with an unambiguous fix; WARN needs a person.

A frontmatter is YAML, read by PyYAML through `FrontmatterLoader`, a `SafeLoader` that keeps a
date as its text, reads a float of YAML 1.2 such as `1e3` as a float, refuses cycles and bounds
expanded YAML size and depth. It refuses a duplicate key (an ERROR on the line of the second key;
the page keeps the last value for its `aliases`), and records
each plain key, mapping value and item of a list in a mapping value that YAML 1.1 converts where
YAML 1.2 keeps the text or reads another value, such as `no`, `on`, `0755` or `1:30` (a WARN that
names the key and the converted value). Both findings belong to the checks of the vaults'
frontmatter and of the task board; the lint also reads the frontmatter of `Library/` for its
`aliases`, and reports nothing there. A value in a message is spelt as Julia's `string` spells the
value that YAML.jl reads, `shown()`. PyYAML is imported when the first frontmatter is read, so an
environment synced without it fails only this subcommand.

The output is one line per finding, `<SEVERITY>  [<check>]  <file>[:<line>] — <message>`, sorted
by severity, check, file and line, then a table of the counts by check and the totals. The exit
status is 0 without an ERROR (and, under --strict, without a WARN), 1 with one, and 2 for a tree
name that is no directory and for an environment without PyYAML.

The cases in `tests/harness/wikilint.py` (part `wikilint`) build research roots in a temporary
directory: one or more cases for each check, each decision on the edges of YAML, and the hook
`githooks/pre-commit-wiki`, committed in scratch repositories with stubs of ruff and basedpyright.
"""

import argparse
import bisect
import dataclasses
import datetime
import functools
import math
import os
import pathlib
import posixpath
import re
import stat
import sys
import unicodedata
from collections.abc import Callable, Hashable
from typing import TYPE_CHECKING, Any, ClassVar, cast, override

from . import HarnessError, fmt

if TYPE_CHECKING:
    import yaml

# Order matters only for the report. A vault gets every check, a reference tree the paths and the
# line citations.
SCOPES = [("Knowledge", "vault"), ("Environment", "vault"), ("Tasks", "refs"), ("Library", "refs")]

# A backticked span that starts with one of these is a path into the tree.
PATH_PREFIXES = (
    "~/Research/",
    "~/.claude/",
    "Knowledge/",
    "Environment/",
    "Packages/",
    "Experiments/",
    "Papers/",
    "Books/",
    "Projects/",
    "Tasks/",
    "Library/",
    "Bibliography/",
    "Latex/",
    "Talks/",
    "Formal/",
    "Reports/",
)
SKIP_DIRS = frozenset({".git", ".obsidian", ".claude", "vendor", "__pycache__"})

LINK_RE = re.compile(r"\[\[([^\]|#]+?)\]\]")
BACKTICK_RE = re.compile(r"`([^`\n]+)`")
GEN_OPEN_RE = re.compile(r"<!--\s*generated:\s*([A-Za-z0-9_-]+)\s*-->")
WHITESPACE_RE = re.compile(r"\s+")
# `file:12`, and a range `file:12-25` with a hyphen or an en dash.
CITATION_RE = re.compile(r"^(.*?):(\d+)(?:[-\N{EN DASH}](\d+))?$")
CITATION_SUFFIX_RE = re.compile(r":\d+(?:[-\N{EN DASH}]\d+)?$")
FLAG_RE = re.compile(r" --?[A-Za-z]")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

# A span holding any of these is a pattern or a placeholder, not a path that must resolve. A space
# is not among them: many directories of the tree have one in their name.
NOT_A_PATH = frozenset("*?<>{}…")

# Records: a closed task and the reports a plan rests on state what was true when they were
# written, so the checks of paths, line citations and unwritten links skip them.
RECORDS = ("Tasks/Archive/", "Tasks/Evidence/")

# Two directories are ephemeral by rule: `.worktrees/` holds temporary checkouts and `.scratch/`
# logs. A page that names one that is gone describes what was done.
EPHEMERAL = ("~/Research/.worktrees/", "~/Research/.scratch/", ".worktrees/", ".scratch/")

# A backticked directory links the pages below it from this many path parts on, the vault's own
# name included.
DIRECTORY_DEPTH = 3

TASK_STATUSES = ("wip", "next", "incoming", "backlog", "done")
TASK_NOT_TASKS = ("README.md", "CLAUDE.md")

# The `stop` of a frontmatter that opens and never closes, and of one that PyYAML refuses.
UNCLOSED, REFUSED = -1, -2
# Charge each expanded node for traversal and each scalar character for downstream rendering.
YAML_WORK_LIMIT = 1_000_000
YAML_NODE_COST = 100
YAML_DEPTH_LIMIT = 32

TIMESTAMP_TAG, NULL_TAG = "tag:yaml.org,2002:timestamp", "tag:yaml.org,2002:null"
BOOL_TAG, INT_TAG, FLOAT_TAG = "tag:yaml.org,2002:bool", "tag:yaml.org,2002:int", "tag:yaml.org,2002:float"
# YAML 1.2's core schema, against which a YAML 1.1 value is a conversion.
CORE_BOOL = {"true": True, "True": True, "TRUE": True, "false": False, "False": False, "FALSE": False}
# (the form of a number, its value), in the order of the core schema's resolution.
CORE_FLOAT = re.compile(r"[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:[eE][-+]?[0-9]+)?")
# The same form as an implicit resolver of PyYAML, and the characters that start it.
CORE_FLOAT_RESOLVER = re.compile(rf"^(?:{CORE_FLOAT.pattern})$")
FLOAT_FIRSTS = frozenset("-+.0123456789")
CORE_NUMBERS: list[tuple[re.Pattern[str], Callable[[str], object]]] = [
    (re.compile(r"[-+]?[0-9]+"), int),
    (re.compile(r"0o[0-7]+"), lambda t: int(t[2:], 8)),
    (re.compile(r"0x[0-9a-fA-F]+"), lambda t: int(t[2:], 16)),
    (CORE_FLOAT, float),
    (re.compile(r"[-+]?\.(?:inf|Inf|INF)"), lambda t: -math.inf if t.startswith("-") else math.inf),
    (re.compile(r"\.(?:nan|NaN|NAN)"), lambda _: math.nan),
]


@dataclasses.dataclass(frozen=True)
class Finding:
    severity: str  # "error" or "warn"
    check: str
    file: str  # relative to the research root
    line: int  # 0 when the finding is about the file as a whole
    message: str


@dataclasses.dataclass(frozen=True)
class Conversion:
    """A plain scalar that YAML 1.1 reads otherwise than YAML 1.2: the key of the mapping value
    that it is or that holds it in a list, its text, the value that PyYAML gives, its 0-based line
    in the YAML block, and whether it is the key itself."""

    key: str
    text: str
    value: object
    line: int
    of_key: bool = False


@dataclasses.dataclass(frozen=True)
class YamlRead:
    """What `yaml_reader()` makes of a YAML block: the value, or a refusal with its 0-based line in
    the block and the key that the block repeats (None for a block that does not parse). A
    refusal for a repeated key carries the value with the last of each repeated key."""

    data: object
    refused: bool = False
    line: int = -1
    duplicate: str | None = None
    conversions: tuple[Conversion, ...] = ()


@dataclasses.dataclass(frozen=True)
class Front:
    """The frontmatter of a page: its mapping ({} for none, a list, a scalar or a block that does
    not parse; the last value of each key for a block that repeats one), and `stop`, the line of
    its closing `---`, 0 without a frontmatter, UNCLOSED or REFUSED. A refusal carries its line in
    the file and the repeated key, if any."""

    data: dict[object, object]
    stop: int
    line: int = 1
    duplicate: str | None = None
    conversions: tuple[Conversion, ...] = ()


@dataclasses.dataclass(frozen=True)
class Pair:
    """An item of a mapping, as a `for` over a Julia `Dict` visits it."""

    key: object
    value: object


@dataclasses.dataclass(frozen=True)
class JuliaType:
    """The Julia type of a frontmatter value as YAML.jl builds it, which decides how Julia prints
    a list. `name` is `String`, `Int64`, `Float64`, `Bool`, `Nothing`, `Integer`, `Real`, `Any`,
    `Dict` (a `Dict{Any, Any}`) or `Vector`, whose `element` is its element type, or None for a
    `Vector` of any element type; `nullable` makes it `Union{Nothing, …}`."""

    name: str
    element: JuliaType | None = None
    nullable: bool = False


ANY, NOTHING, BOOL, DICT = JuliaType("Any"), JuliaType("Nothing"), JuliaType("Bool"), JuliaType("Dict")
INTEGERS = frozenset({"Bool", "Int64", "Integer"})
REALS = INTEGERS | {"Float64", "Real"}
# The types whose values Julia prints in a list without the list's element type: those that read
# back as themselves (`typeinfo_implicit`).
IMPLICIT = frozenset({"Float64", "Int64", "String", "Nothing"})
# The Julia type of each value that PyYAML gives, but a list.
SCALAR_TYPES: dict[type, str] = {
    bool: "Bool",
    int: "Int64",
    float: "Float64",
    str: "String",
    type(None): "Nothing",
    dict: "Dict",
}
# The places of the decimal point, counted from before the first significant digit, at which Julia
# prints a float in plain decimals: -3 for `0.0001` up to 6 for `999999.9`.
PLAIN_POINTS = range(-3, 7)
# The Unicode categories of the characters that Julia's `isprint` accepts.
PRINTABLE = frozenset(
    {
        *("Lu", "Ll", "Lt", "Lm", "Lo", "Mn", "Mc", "Me", "Nd", "Nl", "No", "Pc"),
        *("Pd", "Ps", "Pe", "Pi", "Pf", "Po", "Sm", "Sc", "Sk", "So", "Zs"),
    }
)
ESCAPES = {"\a": "a", "\b": "b", "\t": "t", "\n": "n", "\v": "v", "\f": "f", "\r": "r", "\x1b": "e"}
HEXDIGITS = frozenset("0123456789abcdefABCDEF")
# Julia escapes a character below ASCII_END as `\x`, below BMP_END as `\u`, else as `\U`, each with
# its code in hexadecimal digits.
ASCII_END, BMP_END = 0x80, 0x10000


def julia_type(value: object) -> JuliaType:
    """The type of a value as YAML.jl builds it; a list's element type is the `promote_typejoin`
    of its items' types, as Julia's comprehension gives it, and `Any` for an empty list."""
    if isinstance(value, list):
        types = [julia_type(x) for x in cast("list[object]", value)]
        return JuliaType("Vector", functools.reduce(promote_typejoin, types) if types else ANY)
    return JuliaType(SCALAR_TYPES.get(type(value), "Any"))


def typejoin(a: JuliaType | None, b: JuliaType | None) -> JuliaType | None:
    """Julia's `typejoin` of two types that hold no `Nothing`; None is the empty type."""
    if a is None or a == b:
        return b
    if b is None:
        return a
    if a.name in REALS and b.name in REALS:
        return JuliaType("Integer" if a.name in INTEGERS and b.name in INTEGERS else "Real")
    if a.name == b.name == "Vector":
        return JuliaType("Vector")
    return ANY


def promote_typejoin(a: JuliaType, b: JuliaType) -> JuliaType:
    """Julia's `promote_typejoin`: the `typejoin` of the two types without `Nothing`, in a
    `Union{Nothing, …}` when either holds `Nothing`."""

    def without_nothing(t: JuliaType) -> JuliaType | None:
        return None if t == NOTHING else dataclasses.replace(t, nullable=False)

    nothing = a.nullable or b.nullable or NOTHING in (a, b)
    joined = typejoin(without_nothing(a), without_nothing(b))
    if joined is None:
        return NOTHING
    return dataclasses.replace(joined, nullable=nothing and joined != ANY)


def type_text(t: JuliaType) -> str:
    """Julia's `print` of a type."""
    match t:
        case JuliaType(name="Dict"):
            text = "Dict{Any, Any}"
        case JuliaType(name="Vector", element=JuliaType() as element):
            text = f"Vector{{{type_text(element)}}}"
        case _:
            text = t.name
    return f"Union{{Nothing, {text}}}" if t.nullable else text


def implicit(t: JuliaType) -> bool:
    """Whether Julia prints a list of `t` without `t` (`typeinfo_implicit`)."""
    return not t.nullable and (
        t.name in IMPLICIT or (t.name == "Vector" and t.element is not None and implicit(t.element))
    )


def julia_float(x: float) -> str:
    """Julia's `string` of a Float64: the shortest digits that read back as `x`, in plain
    decimals for a magnitude from 1e-4 up to below 1e6 (`0.0001`, `999999.9`), else as `1.5e-7`
    or `1.0e6`, with no `+` in the exponent."""
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Inf" if x > 0 else "-Inf"
    sign = "-" if math.copysign(1.0, x) < 0 else ""
    mantissa, _, exponent = repr(abs(x)).partition("e")
    whole, _, fraction = mantissa.partition(".")
    raw = whole + fraction
    digits = raw.lstrip("0")
    point = len(whole) + int(exponent or "0") - (len(raw) - len(digits))
    digits = digits.rstrip("0")
    if not digits:
        return sign + "0.0"
    if point in PLAIN_POINTS:
        if point <= 0:
            text = "0." + "0" * -point + digits
        elif point < len(digits):
            text = digits[:point] + "." + digits[point:]
        else:
            text = digits + "0" * (point - len(digits)) + ".0"
    else:
        text = f"{digits[0]}.{digits[1:] or '0'}e{point - 1}"
    return sign + text


def julia_quoted(s: str) -> str:
    """Julia's `show` of a string: in double quotes, with `"`, `$` and `\\` escaped and each
    character that `isprint` refuses spelt as an escape."""
    out: list[str] = []
    for i, c in enumerate(s):
        following = s[i + 1] if i + 1 < len(s) else ""
        code = ord(c)
        if c in '"$\\':
            out.append("\\" + c)
        elif c == "\0":
            out.append("\\x00" if following and following in "01234567" else "\\0")
        elif c in ESCAPES:
            out.append("\\" + ESCAPES[c])
        elif unicodedata.category(c) in PRINTABLE:
            out.append(c)
        elif code < ASCII_END:
            out.append(f"\\x{code:02x}")
        else:
            full = following in HEXDIGITS and following != ""
            if code < BMP_END:
                out.append(f"\\u{code:04x}" if full else f"\\u{code:02x}")
            else:
                out.append(f"\\U{code:08x}" if full else f"\\U{code:04x}")
    return '"' + "".join(out) + '"'


def julia_show(value: object, context: JuliaType) -> str:
    """Julia's `show` of a frontmatter value inside a value whose element type is `context`: a
    list carries its element type unless `context` or its items imply it, a `Bool` in a list of
    `Bool` (or of `Bool` and `nothing`) is `1` or `0`, and a mapping in a list of mappings is
    `Dict(…)`."""
    match value:
        case str():
            text = julia_quoted(value)
        case bool():
            text = ("1" if value else "0") if context.name == "Bool" else ("true" if value else "false")
        case float():
            text = julia_float(value)
        case None:
            text = "nothing"
        case list():
            items = cast("list[object]", value)
            element = julia_type(items).element or ANY
            known = context.element if context.name == "Vector" and not context.nullable else None
            prefix = "" if element == known or implicit(element) else type_text(element)
            text = prefix + "[" + ", ".join(julia_show(x, element) for x in items) + "]"
        case dict():
            pairs = cast("dict[object, object]", value).items()
            prefix = "Dict" if context == DICT else "Dict{Any, Any}"
            text = (
                prefix
                + "("
                + ", ".join(f"{julia_show(k, ANY)} => {julia_show(v, ANY)}" for k, v in pairs)
                + ")"
            )
        case Pair():
            text = f"Pair{{Any, Any}}({julia_show(value.key, ANY)}, {julia_show(value.value, ANY)})"
        case _:
            text = str(value)
    return text


def shown(value: object) -> str:
    """The text of a frontmatter value in a message, as Julia's `string` gives it: a string as it
    is, and any other value as Julia's `show` prints it."""
    return value if isinstance(value, str) else julia_show(value, ANY)


def entries(value: object) -> list[object]:
    """The items that a `for` over a frontmatter value visits: a list's items, a string's
    characters, a mapping's pairs, nothing for an empty value, else the value itself."""
    match value:
        case None:
            return []
        case list():
            return list(cast("list[object]", value))
        case str():
            return list(value)
        case dict():
            return [Pair(k, v) for k, v in cast("dict[object, object]", value).items()]
        case _:
            return [value]


def core_value(text: str) -> object:
    """The value of a plain scalar under YAML 1.2's core schema for the bool, int and float forms,
    else the text itself."""
    if text in CORE_BOOL:
        return CORE_BOOL[text]
    for pattern, value in CORE_NUMBERS:
        if pattern.fullmatch(text):
            return value(text)
    return text


def same_value(a: object, b: object) -> bool:
    """Whether two scalars are one value; NaN equals NaN."""
    return a == b or (isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b))


@functools.cache
def yaml_reader() -> Callable[[str], YamlRead]:
    """The reader of a YAML block, on PyYAML: imported here, so that an environment without PyYAML
    fails only `harness wiki-lint`, with one line."""
    try:
        import yaml  # noqa: PLC0415 -- a stale environment fails only this subcommand
    except ImportError as e:
        raise HarnessError(
            "PyYAML is not in the harness's Python environment; run harness install --apply"
        ) from e

    class FrontmatterLoader(yaml.SafeLoader):
        """A SafeLoader that keeps a date as its text, refuses a duplicate key unless `lenient`,
        and records each plain key and each plain value, or item of a list that is a value, that
        YAML 1.1 converts."""

        # Without the timestamp resolver, and with a float of YAML 1.2 that YAML 1.1 reads as text,
        # such as `1e3` or `1.0e10`, read as a float, as YAML.jl reads it; that resolver comes
        # after YAML 1.1's own forms, which win.
        yaml_implicit_resolvers: ClassVar = {
            first: [(tag, regexp) for tag, regexp in resolvers if tag != TIMESTAMP_TAG]
            + ([(FLOAT_TAG, CORE_FLOAT_RESOLVER)] if first in FLOAT_FIRSTS else [])
            for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
        }

        def __init__(self, stream: str, *, lenient: bool = False) -> None:
            super().__init__(stream)
            self.lenient = lenient
            self.duplicate: str | None = None
            self.conversions: list[Conversion] = []
            self.converted: dict[str, Callable[[yaml.ScalarNode], object]] = {
                BOOL_TAG: self.construct_yaml_bool,
                INT_TAG: self.construct_yaml_int,
                FLOAT_TAG: self.construct_yaml_float,
            }

        @override
        def get_single_node(self) -> yaml.Node | None:
            node = super().get_single_node()
            if node is None:
                return None
            # The composer shares nodes for aliases. Count each occurrence, since conversion
            # warnings and value rendering still visit each occurrence after this check.
            remaining = YAML_WORK_LIMIT
            active: set[yaml.Node] = set()

            def visit(current: yaml.Node, depth: int) -> None:
                nonlocal remaining
                if current in active:
                    raise yaml.constructor.ConstructorError(
                        None, None, "recursive YAML alias", current.start_mark
                    )
                remaining -= YAML_NODE_COST
                if isinstance(current, yaml.ScalarNode):
                    remaining -= len(cast("str", current.value))
                if remaining < 0 or depth > YAML_DEPTH_LIMIT:
                    raise yaml.constructor.ConstructorError(
                        None, None, "YAML expansion limit exceeded", current.start_mark
                    )
                active.add(current)
                if isinstance(current, yaml.SequenceNode):
                    for child in cast("list[yaml.Node]", current.value):
                        visit(child, depth + 1)
                elif isinstance(current, yaml.MappingNode):
                    for key, value in cast("list[tuple[yaml.Node, yaml.Node]]", current.value):
                        visit(key, depth + 1)
                        visit(value, depth + 1)
                active.remove(current)

            visit(node, 1)
            return node

        def record(self, key: str, node: yaml.Node, *, of_key: bool = False) -> None:
            """Record `node` when it is a plain scalar that the resolver of YAML 1.1 makes a bool,
            an int or a float with another value than YAML 1.2's, and each item of a list. A
            mapping records its own keys and values when it is built."""
            if isinstance(node, yaml.SequenceNode):
                for item in cast("list[yaml.Node]", node.value):
                    self.record(key, item)
            elif isinstance(node, yaml.ScalarNode) and node.style is None and node.tag in self.converted:
                text = cast("str", node.value)
                value = self.converted[node.tag](node)
                if not same_value(core_value(text), value):
                    self.conversions.append(Conversion(key, text, value, node.start_mark.line, of_key))

        @override
        def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Hashable, Any]:
            # A duplicate is a key that reads as the value of an earlier one, as the mapping's
            # dict would merge them: `True` after `true` included.
            seen: list[object] = []
            for key_node, value_node in node.value:
                if not isinstance(key_node, yaml.ScalarNode):
                    continue
                key = cast("str", key_node.value)
                value = (
                    self.converted[key_node.tag](key_node)
                    if key_node.tag in self.converted
                    else None
                    if key_node.tag == NULL_TAG
                    else key
                )
                if value in seen and not self.lenient:
                    self.duplicate = key
                    raise yaml.constructor.ConstructorError(
                        None, None, f"duplicate key `{key}`", key_node.start_mark
                    )
                seen.append(value)
                self.record(key, key_node, of_key=True)
                self.record(key, value_node)
            return super().construct_mapping(node, deep=deep)

    def read(body: str) -> YamlRead:
        loader = FrontmatterLoader(body)
        try:
            data: object = loader.get_single_data()
        except yaml.MarkedYAMLError as e:
            mark = e.problem_mark or e.context_mark
            line = mark.line if mark else -1
            if loader.duplicate is None:
                return YamlRead(None, refused=True, line=line)
            # A block that repeats a key keeps its last value for the aliases of the page.
            try:
                data = FrontmatterLoader(body, lenient=True).get_single_data()
            except yaml.YAMLError:
                data = None
            return YamlRead(data, refused=True, line=line, duplicate=loader.duplicate)
        except yaml.YAMLError, RecursionError:
            # The composer can hit Python's recursion limit before the graph is available.
            return YamlRead(None, refused=True)
        return YamlRead(data, conversions=tuple(loader.conversions))

    return read


def frontmatter(text: str) -> Front:
    """The YAML block delimited by `---` on the first line and the next line that is `---`."""
    lines = text.split("\n")
    if lines[0].strip() != "---":
        return Front({}, 0)
    close = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if close is None:
        return Front({}, UNCLOSED)
    got = yaml_reader()("\n".join(lines[1:close]))
    if got.refused:
        # The block starts on line 2 of the file; a refusal without a mark is on line 1.
        line = got.line + 2 if got.line >= 0 else 1
        data = cast("dict[object, object]", got.data) if isinstance(got.data, dict) else {}
        return Front(data, REFUSED, line, got.duplicate)
    data = cast("dict[object, object]", got.data) if isinstance(got.data, dict) else {}
    return Front(data, close + 1, conversions=got.conversions)


# ---------------------------------------------------------------------------------------------
# Paths


def file_mode(path: str) -> int | None:
    """The mode of `path`, following links, or None when it does not exist. A path that ends in
    `/` exists only as a directory."""
    try:
        mode = pathlib.Path(path).stat().st_mode
    except OSError, ValueError:
        return None
    return mode if not path.endswith("/") or stat.S_ISDIR(mode) else None


def exists(path: str) -> bool:
    """Whether `path` exists, by `access(F_OK)`: a path whose metadata a sandbox refuses to read
    still exists, and `file/` does not."""
    try:
        return os.access(path, os.F_OK)
    except ValueError:  # a NUL in the path
        return False


def is_file(path: str) -> bool:
    mode = file_mode(path)
    return mode is not None and stat.S_ISREG(mode)


def is_dir(path: str) -> bool:
    mode = file_mode(path)
    return mode is not None and stat.S_ISDIR(mode)


def countlines(path: str) -> int:
    """The lines of a file, a last line without a newline included."""
    data = pathlib.Path(path).read_bytes()
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


@dataclasses.dataclass(frozen=True)
class Root:
    """The research root, as text without a trailing `/`."""

    path: str

    def resolve(self, p: str) -> str:
        """An absolute path for a tree-relative or `~`-relative path spelt in prose. A Lean library
        keeps its sources in a directory of its own name, so a path that is missing below the root
        and exists below that directory is relative to the repository: `Formal/A.lean` can name
        `Formal/Formal/A.lean`."""
        if p.startswith("~/"):
            return f"{pathlib.Path.home()}/{p[2:]}"
        if p.startswith("/"):
            return p
        plain, inner = f"{self.path}/{p}", f"{self.path}/{p.partition('/')[0]}/{p}"
        return inner if not exists(plain) and exists(inner) else plain

    def relative(self, path: str) -> str | None:
        """`path` relative to the root, after `..` and `.` are folded; None outside the root."""
        normed = posixpath.normpath(path)
        base = posixpath.normpath(self.path)
        return normed[len(base) + 1 :] if normed.startswith(base + "/") else None

    def walk(self, scope: str) -> list[tuple[str, list[str]]]:
        """(directory relative to the root, its files) of each directory below `scope`, without
        SKIP_DIRS; a link to a directory is not entered."""
        out: list[tuple[str, list[str]]] = []
        base = f"{self.path}/{scope}"
        for directory, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            out.append((posixpath.normpath(scope + directory[len(base) :]), files))
        return out


def markdown_files(root: Root, scope: str) -> list[str]:
    """Every `.md` file below `scope` except each `CHANGELOG.md`, relative to the root, sorted."""
    return sorted(
        f"{d}/{f}"
        for d, files in root.walk(scope)
        for f in files
        if f.endswith(".md") and f != "CHANGELOG.md"
    )


def records_dirs(root: Root, scope: str) -> list[str]:
    """Every directory below `scope` that holds a `.lint-records` file, relative to the root."""
    return [f"{d}/" for d, files in root.walk(scope) if ".lint-records" in files]


# ---------------------------------------------------------------------------------------------
# Extraction


def blank_code(text: str) -> str:
    """`text` with the content of every backticked span replaced by spaces, so that a `[[…]]` in
    code is no link and the offsets stay."""
    return BACKTICK_RE.sub(lambda m: "`" + " " * (len(m[0]) - 2) + "`", text)


def wiki_links(text: str) -> list[tuple[int, str, bool]]:
    """(line, target, wrapped) of every `[[target]]`; `wrapped` says it spans a newline."""
    src = blank_code(text)
    starts = [0] + [m.end() for m in re.finditer("\n", src)]
    out: list[tuple[int, str, bool]] = []
    for m in LINK_RE.finditer(src):
        raw = m[1]
        target = nfc(WHITESPACE_RE.sub(" ", raw.strip()))
        if target:
            out.append((bisect.bisect_right(starts, m.start()), target, "\n" in raw))
    return out


def prose_paths(text: str) -> list[tuple[int, str]]:
    """(line, span) of the backticked spans that name a path into the tree and could resolve."""
    out: list[tuple[int, str]] = []
    for i, line in enumerate(text.split("\n"), 1):
        for m in BACKTICK_RE.finditer(line):
            s = m[1].strip()
            if (
                s.startswith(PATH_PREFIXES)
                and not any(c in NOT_A_PATH for c in s)
                and not s.startswith(EPHEMERAL)
                and not s.endswith("...")
            ):
                out.append((i, s))
    return out


def command_head(s: str) -> str:
    """The path a command span starts with: `s` up to its first flag."""
    return FLAG_RE.split(s, maxsplit=1)[0].strip().rstrip("/")


# ---------------------------------------------------------------------------------------------
# The checks


@dataclasses.dataclass
class Tree:
    """A tree of the run: its name, kind, files, texts and the frontmatter of each file, read once."""

    name: str
    kind: str
    files: list[str]
    texts: dict[str, str]
    fronts: dict[str, Front] = dataclasses.field(default_factory=dict[str, Front])

    def front(self, f: str) -> Front:
        if f not in self.fronts:
            self.fronts[f] = frontmatter(self.texts[f])
        return self.fronts[f]

    def names(self) -> dict[str, str]:
        """Every string that resolves to a page of this tree: its basename, its path within the
        tree, and each alias of its frontmatter."""
        names: dict[str, str] = {}
        for f in self.files:
            names[nfc(posixpath.splitext(posixpath.basename(f))[0])] = f
            names[nfc(posixpath.splitext(f.removeprefix(self.name.rstrip("/") + "/"))[0])] = f
            for a in entries(self.front(f).data.get("aliases")):
                names[nfc(shown(a))] = f
        return names


def front_findings(f: str, front: Front, check: str, refusal: str, findings: list[Finding]) -> bool:
    """The finding of a block that does not close, does not parse or repeats a key, which ends the
    checks of the page (True), else one finding per YAML 1.1 conversion. `check` names the check
    of the refusal, and `refusal` its message for a block that does not close or does not parse."""
    if front.stop in {UNCLOSED, REFUSED}:
        if front.duplicate is not None:
            findings.append(
                Finding("error", check, f, front.line, f"YAML block repeats the key `{front.duplicate}`")
            )
        else:
            findings.append(Finding("error", check, f, front.line, refusal))
        return True
    findings.extend(
        Finding(
            "warn",
            "frontmatter",
            f,
            c.line + 2,
            (f"the key `{c.text}`" if c.of_key else f"`{c.key}: {c.text}`")
            + f" is {shown(c.value)} in YAML 1.1; quote it to keep the text",
        )
        for c in front.conversions
    )
    return False


def verified_date(fm: dict[object, object]) -> str | None:
    """The `verified:` date as YYYY-MM-DD text, or None when it is absent or no such date."""
    text = shown(fm["verified"])
    if not DATE_RE.fullmatch(text):
        return None
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return None
    return text


def check_frontmatter(root: Root, f: str, front: Front, findings: list[Finding]) -> None:
    """Checks 1-5 on one page of a vault."""
    if front.stop == UNCLOSED:
        findings.append(Finding("error", "frontmatter", f, 1, "opens `---` and never closes it"))
        return
    if front_findings(f, front, "frontmatter", "YAML block does not parse", findings):
        return
    fm = front.data

    # --- 2, 3, 4: declared dependencies
    page_time = verified_date(fm) if "verified" in fm else None
    if "verified" in fm and page_time is None:
        findings.append(
            Finding(
                "error", "frontmatter", f, 0, f"`verified: {shown(fm['verified'])}` is not a YYYY-MM-DD date"
            )
        )
    for dep in entries(fm.get("depends_on", [])):
        if not isinstance(dep, dict):
            findings.append(
                Finding("error", "depends-on", f, 0, f"`depends_on` entry is not a mapping: {shown(dep)}")
            )
            continue
        entry = cast("dict[object, object]", dep)
        p = entry.get("path")
        if p is None:
            findings.append(Finding("error", "depends-on", f, 0, "`depends_on` entry has no `path`"))
            continue
        target = root.resolve(shown(p))
        if not exists(target):
            findings.append(Finding("error", "depends-on", f, 0, f"`{shown(p)}` does not exist"))
            continue
        anchor = entry.get("anchor")
        if (
            anchor is not None
            and is_file(target)
            and shown(anchor).encode() not in pathlib.Path(target).read_bytes()
        ):
            findings.append(
                Finding("error", "anchor", f, 0, f'`{shown(p)}` no longer contains "{shown(anchor)}"')
            )
        if page_time is not None and is_file(target):
            changed = datetime.datetime.fromtimestamp(pathlib.Path(target).stat().st_mtime, tz=datetime.UTC)
            if changed.date().isoformat() > page_time:
                findings.append(
                    Finding("warn", "stale", f, 0, f"`{shown(p)}` changed after `verified: {page_time}`")
                )

    # --- 5: cited checks
    findings.extend(
        Finding("error", "checks", f, 0, f"`{shown(c)}` does not exist")
        for c in entries(fm.get("checks", []))
        if not is_file(root.resolve(shown(c)))
    )


def lint_scope(
    root: Root, tree: Tree, names: dict[str, str], elsewhere: dict[str, str], findings: list[Finding]
) -> None:
    """Checks 1-10 on one tree, in the order of their numbers, which is the order of two findings
    with the same severity, check, file and line in the report."""
    if not tree.files:
        findings.append(Finding("error", "scope", tree.name, 0, "holds no Markdown"))
        return
    if tree.kind == "vault":
        for f in tree.files:
            check_frontmatter(root, f, tree.front(f), findings)
    records = (*RECORDS, *records_dirs(root, tree.name))
    inbound = link_findings(tree, names, elsewhere, records, findings)
    if tree.kind == "vault":
        orphan_findings(root, tree, inbound, findings)
    path_findings(root, tree, records, findings)
    for f in tree.files:
        findings.extend(
            Finding("warn", "generated", f, i, f"generated block `{m[1]}` has no generator yet")
            for i, line in enumerate(tree.texts[f].split("\n"), 1)
            if (m := GEN_OPEN_RE.search(line))
        )


def link_findings(
    tree: Tree,
    names: dict[str, str],
    elsewhere: dict[str, str],
    records: tuple[str, ...],
    findings: list[Finding],
) -> dict[str, int]:
    """6: wiki-links resolve; the number of links to each page of the tree from its other pages. A
    link to a page that does not exist yet is a marker of something worth writing; a link into the
    other vault is an error inside a vault and a warning from a reference tree; a link broken
    across a newline is an error. A record keeps its unwritten links."""
    vault = tree.kind == "vault"
    inbound = dict.fromkeys(tree.files, 0)
    for f in tree.files:
        for ln, target, wrapped in wiki_links(tree.texts[f]):
            here = names.get(target)
            if wrapped:
                findings.append(
                    Finding(
                        "error",
                        "link-wrapped",
                        f,
                        ln,
                        f"[[{target}]] is broken across a newline, so it resolves to nothing"
                        + ("" if here is None else " — the page exists"),
                    )
                )
                if here is not None and here != f:
                    inbound[here] += 1
            elif here is not None:
                if here != f:
                    inbound[here] += 1
            elif target in elsewhere:
                findings.append(
                    Finding(
                        "error" if vault else "warn",
                        "link-crossvault",
                        f,
                        ln,
                        f"[[{target}]] is in another vault, at `{elsewhere[target]}`"
                        + ("" if vault else " — Obsidian will not follow it from here"),
                    )
                )
            elif not f.startswith(records):
                findings.append(
                    Finding(
                        "warn", "link-unwritten", f, ln, f"[[{target}]] names no page — a marker, or a typo"
                    )
                )
    return inbound


def orphan_findings(root: Root, tree: Tree, inbound: dict[str, int], findings: list[Finding]) -> None:
    """7: the pages of a vault that nothing links to. A backticked path to a page links it, and so
    does one to a directory above it at DIRECTORY_DEPTH or deeper: a top-level directory is a
    section of the wiki, and one mention of it would link every page there."""
    fileset = set(tree.files)
    for f in tree.files:
        for m in BACKTICK_RE.finditer(tree.texts[f]):
            s = CITATION_SUFFIX_RE.sub("", m[1].strip()).rstrip("/")
            if not s or any(c in NOT_A_PATH for c in s):
                continue
            target = (
                root.resolve(s)
                if s.startswith(PATH_PREFIXES)
                else str(pathlib.Path(root.path, posixpath.dirname(f), s))
            )
            rel = root.relative(target)
            if rel is None:
                continue
            if rel in fileset:
                if rel != f:
                    inbound[rel] += 1
            elif (
                rel.startswith(tree.name + "/") and len(rel.split("/")) >= DIRECTORY_DEPTH and is_dir(target)
            ):
                for g in tree.files:
                    if g.startswith(rel + "/") and g != f:
                        inbound[g] += 1
    findings.extend(
        Finding("warn", "orphan", f, 0, "no inbound link")
        for f in tree.files
        if posixpath.basename(f) != "README.md" and inbound[f] == 0
    )


def path_findings(root: Root, tree: Tree, records: tuple[str, ...], findings: list[Finding]) -> None:
    """8, 9: the paths and the line citations in prose, outside the records."""
    for f in tree.files:
        if f.startswith(records):
            continue
        for ln, raw in prose_paths(tree.texts[f]):
            p = raw.rstrip("/")
            m = CITATION_RE.match(p)
            if m:
                target = root.resolve(m[1])
                n = int(m[3] or m[2])
                if not is_file(target):
                    findings.append(Finding("warn", "path", f, ln, f"`{m[1]}` does not exist"))
                else:
                    total = countlines(target)
                    if total < n:
                        findings.append(
                            Finding(
                                "error", "line-citation", f, ln, f"`{p}` names line {n}; the file has {total}"
                            )
                        )
            elif not exists(root.resolve(p)) and not exists(root.resolve(command_head(p))):
                findings.append(Finding("warn", "path", f, ln, f"`{raw}` does not exist"))


def lint_mirror(root: Root, findings: list[Finding]) -> None:
    """13: each topic directory of `Knowledge/` and of `Projects/` has its counterpart."""
    k, p = f"{root.path}/Knowledge", f"{root.path}/Projects"
    if not (is_dir(k) and is_dir(p)):
        return

    def topics(d: str) -> set[str]:
        # A dot-directory is never a topic.
        return {
            nfc(x.name)
            for x in pathlib.Path(d).iterdir()
            if is_dir(f"{d}/{x.name}") and not x.name.startswith(".") and x.name not in SKIP_DIRS
        }

    kt, pt = topics(k), topics(p)
    findings.extend(
        Finding("warn", "mirror", f"Knowledge/{t}", 0, "no `Projects/` counterpart") for t in sorted(kt - pt)
    )
    findings.extend(
        Finding("warn", "mirror", f"Projects/{t}", 0, "no `Knowledge/` counterpart") for t in sorted(pt - kt)
    )


def lint_tasks(tree: Tree, findings: list[Finding]) -> None:
    """14: the task board's schema. `Tasks/Board.base` groups the task files by `status`, so a typo
    there makes a phantom column. An unknown value and a file in the wrong folder for its status
    are errors; the rest are warnings. `Tasks/Evidence/` holds no task files."""
    for f in tree.files:
        parts = f.split("/")[1:]
        if posixpath.basename(f) in TASK_NOT_TASKS or parts[0] == "Evidence":
            continue
        archived = parts[:-1] == ["Archive"]
        if not (len(parts) == 1 or archived):
            findings.append(
                Finding("error", "task-status", f, 0, "task files live in `Tasks/` or `Tasks/Archive/` only")
            )
            continue
        front = tree.front(f)
        if front_findings(f, front, "task-status", "frontmatter does not close or does not parse", findings):
            continue
        fm = front.data
        if "created" not in fm:
            findings.append(Finding("warn", "task-status", f, 0, "no `created:`"))
        if fm.get("status") is None:
            findings.append(Finding("warn", "task-status", f, 0, "no `status:`"))
            continue
        status = shown(fm["status"])
        if status not in TASK_STATUSES:
            findings.append(
                Finding(
                    "error",
                    "task-status",
                    f,
                    0,
                    f"`status: {status}` is not one of {' | '.join(TASK_STATUSES)}",
                )
            )
            continue
        if archived != (status == "done"):
            findings.append(
                Finding(
                    "error",
                    "task-status",
                    f,
                    0,
                    f"is in `Archive/` but `status: {status}`"
                    if archived
                    else "`status: done` belongs in `Archive/`",
                )
            )
        if status == "wip" and "started" not in fm:
            findings.append(Finding("warn", "task-status", f, 0, "`status: wip` without `started:`"))


def research_root() -> Root:
    return Root(
        str(pathlib.Path(os.environ.get("RESEARCH_ROOT") or pathlib.Path.home() / "Research")).rstrip("/")
        or "/"
    )


def absent(root: Root) -> list[str]:
    """The trees of SCOPES that are no directory below the root: not cloned on this machine."""
    return [name for name, _ in SCOPES if not is_dir(f"{root.path}/{name}")]


def lint(root: Root, named: list[str]) -> tuple[list[Finding], list[str]]:
    """The sorted findings over the trees `named`, else every tree of SCOPES that is cloned, and
    the trees. A name that is no directory below the root raises, and so does a root that holds no
    tree of SCOPES."""
    missing = absent(root)
    vaults = named or [name for name, _ in SCOPES if name not in missing]
    if not vaults:
        raise HarnessError(f"no tree of {', '.join(name for name, _ in SCOPES)} below {root.path}")
    for v in vaults:
        if not is_dir(f"{root.path}/{v}"):
            raise HarnessError(f"no such vault: {v}")
    kinds = dict(SCOPES)
    trees: dict[str, Tree] = {}
    for v in vaults:
        files = markdown_files(root, v)
        texts = {f: pathlib.Path(root.path, f).read_bytes().decode("utf-8", "replace") for f in files}
        trees[v] = Tree(v, kinds.get(v, "refs"), files, texts)
    names = {v: trees[v].names() for v in vaults}

    findings: list[Finding] = []
    for v in vaults:
        # A link resolves against every vault but this one; a reference tree holds no pages to
        # link to.
        elsewhere: dict[str, str] = {}
        for w in vaults:
            if w != v and kinds.get(w) == "vault":
                elsewhere.update(names[w])
        lint_scope(root, trees[v], names[v], elsewhere, findings)
    if "Knowledge" in vaults:
        lint_mirror(root, findings)
    if "Tasks" in vaults:
        lint_tasks(trees["Tasks"], findings)
    findings.sort(key=lambda f: (0 if f.severity == "error" else 1, f.check, f.file, f.line))
    return findings, vaults


def report(
    findings: list[Finding], vaults: list[str], *, strict: bool, quiet: bool, skipped: list[str] | None = None
) -> tuple[str, int]:
    """The text of the report, and the exit status. The trees `skipped` are named in a line before
    the totals."""
    errors = sum(f.severity == "error" for f in findings)
    out: list[str] = []
    if not quiet or errors > 0:
        for f in findings:
            if f.severity == "warn" and quiet:
                continue
            where = f.file if f.line == 0 else f"{f.file}:{f.line}"
            out.append(f"{f.severity.upper()}  [{f.check}]  {where} — {f.message}")
        if findings:
            out.append("")
    by_check: dict[tuple[str, str], int] = {}
    for f in findings:
        by_check[f.severity, f.check] = by_check.get((f.severity, f.check), 0) + 1
    out.append("by check:")
    # The most first, then by check. The table is filled from the sorted findings, so where one
    # check has as many ERRORs as WARNs, the stable sort keeps the ERRORs first.
    for (severity, check), n in sorted(by_check.items(), key=lambda x: (-x[1], x[0][1])):
        out.append(f"  {check:<16} {severity:<6} {n}")
    if skipped:
        out.extend(["", f"not cloned, so not linted: {', '.join(skipped)}."])
    out.extend(["", f"{errors} error(s), {len(findings) - errors} warning(s) over {', '.join(vaults)}."])
    failing = len(findings) if strict else errors
    return "\n".join(out) + "\n", 0 if failing == 0 else 1


def cmd_wiki_lint(args: argparse.Namespace, root: Root | None = None) -> int:
    root = root or research_root()
    named = cast("list[str]", args.trees)
    findings, vaults = lint(root, named)
    skipped = [] if named else absent(root)
    text, code = report(
        findings, vaults, strict=cast("bool", args.strict), quiet=cast("bool", args.quiet), skipped=skipped
    )
    sys.stdout.write(text)
    return code


def register(sub: fmt.Subcommands) -> None:
    p = sub.add_parser(
        "wiki-lint",
        help="lint the Markdown of the prose trees: links, paths, line citations, frontmatter",
        description="Check the vaults Knowledge and Environment and the reference trees Tasks and "
        "Library below $RESEARCH_ROOT (else ~/Research) that are cloned, or the TREEs named. Prints "
        "one line per finding, ERROR or WARN, then the counts by check and the totals. Exits 0 "
        "without an ERROR (and, with --strict, without a WARN), 1 with one, 2 for a TREE that is no "
        "directory.",
    )
    p.add_argument(
        "trees",
        nargs="*",
        metavar="TREE",
        help="a tree below the research root; those of the four that are cloned without one",
    )
    p.add_argument("--strict", action="store_true", help="fail on a WARN too")
    p.add_argument(
        "--quiet", action="store_true", help="print no WARN line, and the ERROR lines only when there is one"
    )
    p.set_defaults(run=cmd_wiki_lint)
