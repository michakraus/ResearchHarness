"""The cases of `harness.frontmatter`: rejected and accepted forms, file-level forms, neutral
vocabulary checks, skill description rules, and the repository sources."""

import pathlib
import re
import tempfile
from collections.abc import Callable, Mapping
from typing import Protocol, cast

from harness import REPO, HarnessError, frontends
from harness import sources as neutral
from harness.frontmatter import TOOLS, parse, parse_file

type Check = Callable[[object, str], None]


class _ClaudeAdapter(Protocol):
    def render_source(self, src: pathlib.Path, data: bytes, models: Mapping[str, object]) -> bytes: ...


# (frontmatter lines, the line the error names); each is one rejected form of the spec.
REJECTED: list[tuple[str, int]] = [
    ("skills: [a, b]", 2),  # a flow list
    ("description: |", 2),  # a block scalar
    ("description: >", 2),  # a folded block scalar
    ('description: "one"\n  two', 3),  # a continuation line
    ("# a comment", 2),  # a comment line
    ("model: opus # the tier", 2),  # a plain value that holds ' #'
    ("model: &tier opus", 2),  # an anchor
    ("model: *tier", 2),  # an alias
    ("model: opus\nmodel: sonnet", 3),  # a duplicate key
    ("color: blue", 2),  # a key outside the eleven
    (r'description: "a \n b"', 2),  # an escape other than \\ and \"
    ('description: "open', 2),  # an unterminated quote
    ("tools:\nmodel: opus", 2),  # a `key:` with no list item after it
    ("tools:", 2),  # the same, at the end
    ("disable-model-invocation: yes", 2),  # a boolean key with another value
    ('disable-model-invocation: "true"', 2),  # a quoted boolean is a string
    ("disable-model-invocation:\n  - true", 2),  # a boolean key with a block list
    ('tools:\n  - "Read"', 3),  # a quoted list item
    ("tools:\n\t- Read", 3),  # a tab-indented line under a `key:`
    ("tools:\n   - Read", 3),  # an item indented by three spaces
    ("name: \tx", 2),  # a tab at the start of a plain value
    ("name: x\t", 2),  # a tab at the end of a plain value
    ("tools:\n  - \tRead", 3),  # a tab at the start of an item
    ("tools:\n  - Read\t", 3),  # a tab at the end of an item
    ("tools: Read, Bash", 2),  # a list key with a scalar value
    ("skills: julia-surgical-fix", 2),  # the same, one skill
    ("description:\n  - x", 2),  # a scalar key with a block list
]

ACCEPTED: list[tuple[str, dict[str, object]]] = [
    # (frontmatter lines, the parsed meta)
    ("name: x\nmodel: true", {"name": "x", "model": "true"}),
    ("disable-model-invocation: false", {"disable-model-invocation": False}),
    (r'description: "say \"hi\" \\ #1: ok"', {"description": 'say "hi" \\ #1: ok'}),
    (
        "tools:\n  - Read\n  - mcp__kaimon__ex\nomitClaudeMd: true",
        {"tools": ["Read", "mcp__kaimon__ex"], "omitClaudeMd": "true"},
    ),
    ("permissionMode: plan", {"permissionMode": "plan"}),
    ("description: a\tb", {"description": "a\tb"}),
    ('description: "\ta\t"', {"description": "\ta\t"}),
    ("tools:\n  -  Read", {"tools": ["Read"]}),
    ("tools:\n  - Read  ", {"tools": ["Read"]}),
    (
        "name: a\N{NO-BREAK SPACE}b\N{ZERO WIDTH SPACE}c\N{ZERO WIDTH NO-BREAK SPACE}d",
        {"name": "a\N{NO-BREAK SPACE}b\N{ZERO WIDTH SPACE}c\N{ZERO WIDTH NO-BREAK SPACE}d"},
    ),
]


def _parse_cases(check: Check) -> None:
    for lines, line in REJECTED:
        try:
            parse(f"---\n{lines}\n---\nbody\n", "f.md")
        except HarnessError as e:
            check(str(e).startswith(f"f.md:{line}: "), f"{lines!r} rejected: {e}")
        else:
            check(0, f"{lines!r} rejected")
    for lines, meta in ACCEPTED:
        try:
            got: object = parse(f"---\n{lines}\n---\nbody\n", "f.md").meta
        except HarnessError as e:
            got = str(e)
        ok = isinstance(got, dict) and got == meta and all(type(got[k]) is type(meta[k]) for k in meta)
        check(ok, f"{lines!r} -> {got!r}")


def _file_cases(check: Check) -> None:
    # The file-level forms, written to a file and read by parse_file: (bytes, the error's start).
    with tempfile.TemporaryDirectory() as tmp:
        f = pathlib.Path(tmp) / "f.md"
        for data, start in [
            (b"\n---\nname: x\n---\n", "1: the frontmatter does not open on line 1"),
            (b"---\nname: x\n", "1: the frontmatter does not close"),
            (b"---\nname: x\ndescription: d\n", "1: the frontmatter does not close"),
            (b"---\nname: x\n---", "3: no newline after the closing `---`"),
            (b"---\nname: x\r\n---\n", "2: a control character '\\r' (U+000D)"),
            (b"---\r\nname: x\r\n---\r\n", "1: a control character '\\r' (U+000D)"),
            (b"---\nname: a\rb\n---\n", "2: a control character '\\r' (U+000D)"),
            (b"---\rname: x\r---\r", "1: a control character '\\r' (U+000D)"),
            (b"---\nname: a\x00b\n---\n", "2: a control character '\\x00' (U+0000)"),
            (b"---\ntools:\n  -\tRead\n---\n", "3: not a `  - item` line"),
            (b"---\nname: \xff\n---\n", "2: not UTF-8"),
            (b"---\ntools:\n  - \n---\n", "3: an empty list item"),
            (b"---\nname: a\x7fb\n---\n", "2: a control character '\\x7f' (U+007F)"),
            (b"---\xc2\x80\nname: x\n---\n", "1: a control character '\\x80' (U+0080)"),
            (b"---\nna\xc2\x85me: x\n---\n", "2: a control character '\\x85' (U+0085)"),
            (b"---\ntools:\n  - Re\xc2\x9fad\n---\n", "3: a control character '\\x9f' (U+009F)"),
            (b"---\nname: a\xe2\x80\xa8b\n---\n", "2: a control character '\\u2028' (U+2028)"),
            (b"---\nname: x\n---\xe2\x80\xa9\n---\n", "3: a control character '\\u2029' (U+2029)"),
            (b"\xef\xbb\xbf---\nname: x\n---\n", "1: the frontmatter does not open on line 1"),
        ]:
            f.write_bytes(data)
            try:
                parse_file(f)
            except HarnessError as e:
                check(str(e).startswith(f"{f}:{start}"), f"{data!r} rejected: {e}")
            else:
                check(0, f"{data!r} rejected")
    fm = parse('---\ndescription: "d"\n---\n\nbody\n', "f.md")
    check(fm.body == "\nbody\n" and fm.lines["description"] == 'description: "d"', "body and raw line")


def _neutral_value_cases(check: Check) -> None:
    # The values of `model` and `tools` that parse_file reads: the neutral vocabulary, and nothing else.
    with tempfile.TemporaryDirectory() as tmp:
        f = pathlib.Path(tmp) / "f.md"
        for lines in [
            "model: opus",
            "model: sonnet",
            "model: haiku",
            "model: Large",
            'model: "large "',
            "tools:\n  - Read",
            "tools:\n  - Bash",
            "tools:\n  - bash",
            "tools:\n  - task",
            "tools:\n  - mcp__kaimon__ex",
            "tools:\n  - mcp/kaimon/*",
            "tools:\n  - mcp/kaimon/",
            "tools:\n  - mcp/github/get_issue",
            "tools:\n  - kaimon_ex",
            "tools:\n  - read\n  - WebFetch",
        ]:
            f.write_text(f"---\n{lines}\n---\nbody\n")
            try:
                parse_file(f)
            except HarnessError as e:
                check(str(e).startswith(f"{f}: "), f"the value {lines!r} rejected, naming the file: {e}")
            else:
                check(0, f"the value {lines!r} rejected")
        for lines, meta in [
            ("model: large", {"model": "large"}),
            ('model: "medium"', {"model": "medium"}),
            ("model: small", {"model": "small"}),
            (
                "tools:\n"
                + "".join(f"  - {t}\n" for t in TOOLS)
                + "  - mcp/kaimon/ex\n  - mcp/kaimon/grep_code",
                {"tools": [*TOOLS, "mcp/kaimon/ex", "mcp/kaimon/grep_code"]},
            ),
        ]:
            f.write_text(f"---\n{lines}\n---\nbody\n")
            try:
                got: object = parse_file(f).meta
            except HarnessError as e:
                got = str(e)
            check(got == meta, f"the value {lines!r} -> {got!r}")


def _skill_description_cases(check: Check) -> None:
    # A skill's description, which parse_file checks in a SKILL.md: at most 1,024 characters, no `<`
    # or `>`. `harness install` reads each skill through parse_file, in the Claude adapter's
    # render_source.
    render = cast("_ClaudeAdapter", frontends.adapter("claude")).render_source
    with tempfile.TemporaryDirectory() as tmp:
        f = pathlib.Path(tmp) / "a-skill" / "SKILL.md"
        f.parent.mkdir()
        for description, rule in [
            ("x" * 1024, None),
            ("\N{GREEK CAPITAL LETTER OMEGA}" * 1024, None),
            ("x" * 1025, "at most 1,024 characters"),
            ("a <tag> b", "no `<` or `>`"),
            ("a -> b", "no `<` or `>`"),
            ("a < b", "no `<` or `>`"),
        ]:
            data = f'---\nname: a-skill\ndescription: "{description}"\n---\nbody\n'.encode()
            f.write_bytes(data)
            calls: list[tuple[str, Callable[[], object]]] = [
                ("parse_file", lambda: parse_file(f)),
                ("install's render_source", lambda: render(f, data, {})),
            ]
            for label, call in calls:
                try:
                    call()
                    got: str | None = None
                except HarnessError as e:
                    got = str(e)
                ok = (
                    got is None
                    if rule is None
                    else (got is not None and got.startswith(f"{f}: ") and rule in got)
                )
                check(
                    ok,
                    f"{label} of a SKILL.md whose description is {description[:12]!r}… of "
                    f"{len(description)} characters: {got or 'accepted'}",
                )
        # The same description in an agent is not a skill's.
        g = pathlib.Path(tmp) / "agent.md"
        g.write_text(f'---\nname: agent\ndescription: "{"x" * 1025} <x>"\n---\nbody\n')
        try:
            got_desc = str(parse_file(g).meta["description"])[-3:]
        except HarnessError as e:
            got_desc = str(e)
        check(got_desc == "<x>", f"an agent's description of 1,029 characters with `<` parses: {got_desc!r}")


def _source_cases(check: Check) -> None:
    # The sources in agents/ and skills/: every agent and every curated SKILL.md parses, a skill's
    # description within its rule.
    skills = REPO / "skills"
    sources = neutral.listing()
    agents = [f for f in sources if f.parent.name == "agents"]
    inside = [f for f in sources if f.is_relative_to(REPO / "agents") or f.is_relative_to(skills)]
    check(
        len(agents) == 24 and inside == sources,
        f"the sources are the 24 agents of agents/ and the curated skills of skills/: {len(agents)} agents, "
        f"{[str(f) for f in sources if f not in inside]} outside",
    )
    bad: list[str] = []
    for f in sources:
        try:
            parse_file(f)
        except HarnessError as e:
            bad.append(str(e))
    check(
        sources and not bad,
        f"the {len(sources)} agents and curated skills of agents/ and skills/ parse"
        + "".join(f"\n       {b}" for b in bad),
    )
    # No frontmatter line of a source holds a frontend's name: a list item with a capital, or `mcp__`.
    frontend = [
        f"{f}:{n}"
        for f in sources
        for n, line in enumerate(f.read_text().split("\n---\n", 1)[0].split("\n"), 1)
        if re.match(r"  - [A-Z]", line) or "mcp__" in line
    ]
    check(
        sources and not frontend, f"no frontmatter of agents/ and skills/ names a frontend's tool: {frontend}"
    )


def selftest() -> tuple[int, int]:
    """The rejected and accepted forms, the file-level forms, and the sources on this machine."""
    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  frontmatter: {label}")

    _parse_cases(check)
    _file_cases(check)
    _neutral_value_cases(check)
    _skill_description_cases(check)
    _source_cases(check)
    return total, wrong
