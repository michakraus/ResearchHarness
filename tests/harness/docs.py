"""The cases of `harness.docs`: component headings, `research-tree.md`, known-issues citations,
`dependencies.md`, `calls.toml`, walk-throughs, the dispatch table, and the VitePress site build."""

import pathlib
import shutil
import subprocess
import tempfile
import tomllib
from collections.abc import Callable, Mapping, Sequence
from typing import Protocol, cast
from unittest import mock

from harness import REPO, HarnessError, docs
from harness.docs import (
    DEPENDENCIES,
    DISPATCH_HEADER,
    DISPATCH_SKILL,
    MANIFESTS,
    PAGES,
    RESEARCH_TREE,
    SPAWNING_SKILLS,
    TABLE_HEADER,
    TABLES,
    call_cases,
    call_problems,
    call_sources,
    checkout_call_cases,
    checkout_known_issues_cases,
    citation_problems,
    code_spans,
    component_headings,
    components,
    dependency_problems,
    dispatch,
    headings,
    matches,
    named,
    section,
    shaped_spans,
    spawners,
    tracked,
    walkthroughs,
    word,
)


class _WalkthroughProblems(Protocol):
    def __call__(
        self,
        data: Mapping[str, object],
        sources: Mapping[str, str],
        lines: Callable[[str], list[str] | None],
        calls: Sequence[object] = (),
    ) -> list[str]: ...


walkthrough_problems = cast("_WalkthroughProblems", vars(docs)["walkthrough_problems"])

VITEPRESS = REPO / "docs" / "node_modules" / ".bin" / "vitepress"
SITE_BUILD_TIMEOUT = 240  # seconds per npm script; the two take about 15 s together


class Check(Protocol):
    def __call__(self, ok: object, label: str) -> None: ...


def _known_issues_selftest(check: Check) -> None:
    """Unit cases for `checkout_known_issues_cases` when `KNOWN_ISSUES` is absent or present."""
    with tempfile.TemporaryDirectory(prefix="harness-docs-ki-") as tmp:
        root = pathlib.Path(tmp)
        (root / "a").mkdir()
        (root / "a" / "b.py").write_text("def f():\n    pass\n")
        (root / "a" / "untracked.py").write_text("def u():\n    pass\n")
        ki = root / "KNOWN_ISSUES.md"

        def run(tracked_paths: Sequence[str]) -> list[tuple[bool, str]]:
            results: list[tuple[bool, str]] = []
            with mock.patch.object(docs, "KNOWN_ISSUES", ki), mock.patch.object(docs, "REPO", root):
                checkout_known_issues_cases(tracked_paths, lambda ok, label: results.append((ok, label)))
            return results

        # Absent KNOWN_ISSUES.md: skips the checkout read cleanly with no checks and no error.
        got = run(["a/b.py"])
        check(got == [], f"checkout_known_issues_cases skips when KNOWN_ISSUES.md is absent: {got}")

        # Present KNOWN_ISSUES.md with one valid anchor citation: passes and reports 1 citation.
        ki.write_text("- location: `a/b.py` `def f(`\n")
        got = run(["a/b.py"])
        check(
            got == [(True, "KNOWN_ISSUES.md cites 1 places by an anchor")],
            f"checkout_known_issues_cases checks a present KNOWN_ISSUES.md: {got}",
        )

        # Present KNOWN_ISSUES.md citing a stale anchor and an untracked file on disk: reports both.
        ki.write_text("- location: `a/b.py` `def missing(`\n- location: `a/untracked.py` `def u(`\n")
        got = run(["a/b.py"])
        check(
            len(got) == 3
            and not got[0][0]
            and "occurs 0 times" in got[0][1]
            and not got[1][0]
            and "is no file of the repository" in got[1][1]
            and got[2] == (True, "KNOWN_ISSUES.md cites 2 places by an anchor"),
            f"checkout_known_issues_cases flags stale and untracked citations: {got}",
        )

        # Present KNOWN_ISSUES.md with zero citations: fails the cited > 0 check.
        ki.write_text("# Known issues\n")
        got = run(["a/b.py"])
        check(
            got == [(False, "KNOWN_ISSUES.md cites 0 places by an anchor")],
            f"checkout_known_issues_cases fails when a present KNOWN_ISSUES.md has 0 citations: {got}",
        )


def _component_and_citation_cases(check: Check, paths: list[str]) -> None:
    for pattern, path, expected in [
        ("hooks/*", "hooks/probe.py", True),
        ("hooks/*", "hooks/sub/probe.py", False),
        ("adapters/*/*", "adapters/opencode/plugins/rtk.ts", False),
        ("ast-grep/*.*", "ast-grep/rules/parse-error.yml", False),
    ]:
        check(matches(pattern, path) == expected, f"{path!r} matches {pattern!r}: {expected}")
    for name, text, expected in [
        ("gate.jl", "`gate.jl` and `gate-test.jl`", True),
        ("gate.jl", "`gate-test.jl`", False),
        ("pre-commit", "`pre-commit-wiki`", False),
        ("CLAUDE.md", "`claude/CLAUDE.md`", False),
        ("JSON", "ExplicitImports, JSON, JuliaFormatter", True),
        ("git", "gitleaks", False),
    ]:
        check(word(name, text) == expected, f"{name!r} is a word of {text!r}: {expected}")
    check(
        headings("# T\n## `a`\n```\n## `b`\n```\n### `c`\n", 2) == ["`a`"],
        "headings skip code fences and other levels",
    )
    check(named("`a` and `b`") == {"a", "b"}, "named reads each name in backticks")
    page_text = "# P\n## `x`\n## Mod\n### `a.py`\n```\n## No\n```\n### `b.py`\n## `y`\n### `c.py`\n"
    check(
        section(page_text, "Mod") == "### `a.py`\n```\n## No\n```\n### `b.py`",
        "section ends at the next level-2 heading outside a code fence",
    )
    check(section(page_text, "None") == "", "section is empty for a missing heading")
    check(
        component_headings("harness-command.md", page_text.replace("## Mod", "## The implementation"))
        == ["`a.py`", "`b.py`"],
        "a page of SECTIONS names its components in the level-3 headings of its section only",
    )
    check(
        component_headings("components/x.md", page_text) == ["`x`", "Mod", "`y`"],
        "another page names its components in its level-2 headings",
    )

    by_page = components(paths)
    for page, names in sorted(by_page.items()):
        f = PAGES / page
        if not f.is_file():
            check(ok=False, label=f"{page} exists")
            continue
        heads = component_headings(page, f.read_text())
        inside = {name for head in heads for name in named(head)}
        for name in sorted(names):
            check(name in inside, f"{page} has a heading for {name!r}")
        for name in sorted(inside - names):
            check(ok=False, label=f"{page}: {name!r} in a heading is no component of the page")

    # The code spans of research-tree.md that have the shape of a component's name: on fixed inputs,
    # then on the page of this checkout, each is a component of some page.
    check(
        code_spans("`a` and ``b`c``\n```\n`d`\n```\n` e `\n") == ["a", "b`c", "e"],
        "code_spans reads each code span outside code fences",
    )
    sample = (
        "`julia-builder`, `wiki-lint.jl`, `julia-bilder`, `gate.sh`, "
        "`harness install`, `repository_roots`, `main`"
    )
    found = shaped_spans(sample, {"julia-builder", "wiki-lint.jl"})
    check(
        found == ["julia-bilder", "gate.sh"],
        f"shaped_spans names a script and a hyphenated name that are no component: {found}",
    )
    all_names = {name for page_names in by_page.values() for name in page_names}
    found = (
        shaped_spans(RESEARCH_TREE.read_text(), all_names)
        if RESEARCH_TREE.is_file()
        else ["the page does not exist"]
    )
    check(
        not found,
        "docs/src/research-tree.md: every code span of a component's shape names a component"
        + (f": not {', '.join(found)}" if found else ""),
    )

    # The citations of the known-issues file on fixed inputs, then the file of this checkout if present.
    fixture = {"a/b.py": "def f():\n    return g()\n\n\ndef g():\n    pass\n"}
    citations: list[tuple[str, str, tuple[int, list[str]]]] = [
        ("an anchor that occurs once", "- location: `a/b.py` `def f(`", (1, [])),
        ("an anchor on the next line", "`a/b.py`\n  `return g()`", (1, [])),
        ("a whole file", "- location: `a/b.py`", (0, [])),
        ("a first span that is no path", "`cd` `x` and `b.py:3`", (0, [])),
        (
            "a stale anchor after a span that is no path",
            "`cd` `a/b.py` `def h(`",
            (1, ["`a/b.py` `def h(`: the anchor occurs 0 times in the file, not once"]),
        ),
        ("a line of a file outside the repository", "`base/asyncevent.jl:164`, `127.0.0.1:0`", (0, [])),
        (
            "a stale anchor",
            "`a/b.py` `def h(`",
            (1, ["`a/b.py` `def h(`: the anchor occurs 0 times in the file, not once"]),
        ),
        (
            "an anchor that occurs twice",
            "`a/b.py` `g()`",
            (1, ["`a/b.py` `g()`: the anchor occurs 2 times in the file, not once"]),
        ),
        (
            "a missing file",
            "`a/c.py` `def f(`",
            (1, ["`a/c.py` `def f(`: a/c.py is no file of the repository"]),
        ),
        ("a line citation", "(`a/b.py:5`)", (0, ["a/b.py:5 cites a line; cite an anchor"])),
        (
            "quoted output in an indented fenced block",
            "- evidence:\n  ```\n  a/b.py:5:1: E501 line too long\n  ```\n  then (`a/b.py:6`)",
            (0, ["a/b.py:6 cites a line; cite an anchor"]),
        ),
        ("a stale anchor in a tilde fence", "~~~text\n`a/b.py` `def h(`\n~~~", (0, [])),
        ("a ``` line inside a ```` fence", "````\n```\nx\n```\n`a/b.py` `def h(`\n````", (0, [])),
        ("a ~~~ fence that a ``` line does not close", "~~~\n```\na/b.py:5\n~~~", (0, [])),
        (
            "a code span at the start of a line opens no fence",
            "```x``` (`a/b.py:5`)\n```\nout\n```",
            (0, ["a/b.py:5 cites a line; cite an anchor"]),
        ),
        ("a path before a fence and a span after it", "`a/b.py`\n```\nout\n```\n`def h(`", (0, [])),
    ]
    for label, text, expected in citations:
        got = citation_problems(text, fixture.get)
        check(got == expected, f"citation_problems: {label}: {got}")
    _known_issues_selftest(check)
    checkout_known_issues_cases(paths, check)


def _dependencies_and_calls_cases(check: Check, paths: list[str]) -> list[object]:
    # The rules of the dependencies page on fixed inputs, then the page of this checkout.
    def dependencies_page(
        generic: str = "| A | 1 | a |\n| B | 2 | b |\n",
        heads: str = "### A\n### B and C\n### D, E\n",
        header: str = TABLE_HEADER,
        order: tuple[str, ...] = TABLES,
    ) -> str:
        # The first table holds `generic`, the last one the other rows, and any table between
        # them no row, so that the fixture fits TABLES of any length.
        bodies = {TABLES[0]: generic, TABLES[-1]: "| C | 3 | c |\n| D | 4 | d |\n| E | 5 | e |\n"}
        tables = "".join(f"## {t}\n\n{header}\n|:--|:--|:--|\n{bodies.get(t, '')}\n" for t in order)
        return f"# Dependencies\n\n{tables}## What each tool does\n\n```\n### Z\n```\n{heads}"

    check(dependency_problems(dependencies_page()) == [], "a true dependencies page has no problem")
    for label, text, phrase in [
        (
            "a row removed, its heading kept",
            dependencies_page(generic="| A | 1 | a |\n"),
            "'B' is named by a heading and is no row",
        ),
        (
            "a heading removed, its row kept",
            dependencies_page(heads="### A\n### B and C\n### E\n"),
            "'D' is a row of the tables and no heading",
        ),
        (
            "a row twice",
            dependencies_page(generic="| A | 1 | a |\n| B | 2 | b |\n| A | 1 | a |\n"),
            "'A' is a row of the tables more than once",
        ),
        (
            "a tool in two headings",
            dependencies_page(heads="### A\n### B and C\n### D, E\n### A\n"),
            "'A' is named by more than one heading",
        ),
        (
            "the tables out of order",
            dependencies_page(order=TABLES[::-1]),
            "the tables are under",
        ),
        ("another header", dependencies_page(header="| tool | minimum | needed by |"), "has the header"),
    ]:
        found = dependency_problems(text)
        check(
            len(found) == (len(TABLES) if "header" in phrase else 1) and phrase in found[0],
            f"a dependencies page with {label} gives {phrase!r}: {found}",
        )
    problems = (
        dependency_problems(DEPENDENCIES.read_text())
        if DEPENDENCIES.is_file()
        else ["the page does not exist"]
    )
    check(
        not problems,
        "docs/src/dependencies.md: "
        + ("; ".join(problems) if problems else "its tables and their headings agree"),
    )

    # The rules of calls.toml on fixed inputs: each wrong entry gives one problem.
    sources = call_sources(["agents/a.md", "agents/b.md", "skills/s/SKILL.md", "skills/s/edges.md"])
    meta: dict[str, dict[str, object]] = {
        "a": {"tools": ["read"]},
        "b": {"tools": ["agent"], "effort": "medium"},
        "s": {},
    }
    files: dict[str, list[str]] = {
        "agents/b.md": ["---", "Spawn `a` here.", "Spawn the s skill."],
        "skills/s/SKILL.md": ["Spawn `b`."],
    }
    good: dict[str, object] = {"caller": "b", "callee": "a", "at": "agents/b.md:2"}
    check(
        sources == {"a": "agents/a.md", "b": "agents/b.md", "s": "skills/s/SKILL.md"},
        "call_sources reads agents/*.md and skills/*/SKILL.md only",
    )
    check(call_problems(good, sources, meta, files.get) == [], "a true entry of calls.toml has no problem")
    changes: list[tuple[dict[str, object], str]] = [
        ({"callee": "nonexistent"}, "callee 'nonexistent' is no agent"),
        ({"caller": "nonexistent"}, "caller 'nonexistent' is no agent"),
        ({"at": "agents/b.md:3"}, "does not name 'a'"),
        ({"at": "skills/s/SKILL.md:1"}, "no line of the caller's source"),
        ({"at": "agents/b.md:9"}, "past the end"),
        ({"at": "agents/b.md"}, "no line of the caller's source"),
        ({"effort": "huge"}, "effort 'huge' is none of"),
        ({"model": "large"}, "unknown key 'model'"),
        ({"label": 1}, "label is not a string"),
    ]
    for change, phrase in changes:
        found = call_problems(good | change, sources, meta, files.get)
        check(
            len(found) == 1 and phrase in found[0],
            f"calls.toml entry with {change} gives {phrase!r}: {found}",
        )
    check(
        call_problems(
            {"caller": "s", "callee": "b", "at": "skills/s/SKILL.md:1", "effort": "medium"},
            sources,
            meta,
            files.get,
        )
        == ["effort 'medium' is the callee's own"],
        "an effort that is the callee's own is a problem",
    )
    check(
        call_problems({"caller": "b", "callee": "a"}, sources, meta, files.get) == ["has no 'at'"],
        "an entry without 'at' is a problem",
    )
    check(
        spawners(meta) == ["b", *SPAWNING_SKILLS],
        "spawners: the sources with the tool agent, and SPAWNING_SKILLS",
    )
    results: list[tuple[bool, str]] = []
    call_cases(
        [good, good, {"caller": "s", "callee": "b", "at": "skills/s/SKILL.md:1"}],
        sources,
        meta,
        files.get,
        lambda ok, label: results.append((ok, label)),
    )
    check(
        [label for ok, label in results if not ok]
        == [
            "calls.toml has 'b' -> 'a' at effort None more than once",
            "calls.toml has an entry with the caller 'build-part', which spawns",
            "calls.toml has an entry with the caller 'build-reviewed', which spawns",
        ],
        f"call_cases names a duplicate and each spawner without an entry: {results}",
    )

    # calls.toml of this checkout; a source that parse_file refuses is one wrong case, not the end of
    # `harness test`.
    calls = checkout_call_cases(paths, check)

    results = []
    with mock.patch.object(
        docs, "parse_file", side_effect=HarnessError("x/SKILL.md: the model 'bogus' is not a tier")
    ):
        try:
            checkout_call_cases(paths, lambda ok, label: results.append((ok, label)))
            raised = None
        except HarnessError as e:
            raised = f"{type(e).__name__}: {e}"
    check(
        raised is None
        and [ok for ok, _ in results if not ok] == [False]
        and "'bogus' is not a tier" in next(label for ok, label in results if not ok),
        f"a source of calls.toml that parse_file refuses is one wrong case: raised {raised}, {results}",
    )
    return calls


def _walkthrough_cases(check: Check, paths: list[str], calls: list[object]) -> None:
    # The rules of a walk-through on fixed inputs: each wrong entry gives one problem.
    files: dict[str, list[str]] = {"skills/s/SKILL.md": ["---", "Spawn `a`.", ""], "agents/a.md": ["---"]}
    boxes: list[dict[str, object]] = [
        {"id": "you", "cell": [0, 0], "kind": "you", "name": "You"},
        {"id": "s", "cell": [1, 0], "kind": "skill", "shows": "s"},
        {"id": "a", "in": "g", "kind": "agent", "shows": "a"},
    ]
    edges: list[dict[str, object]] = [
        {"from": "you", "to": "s", "route": ["right", "left"], "at": "skills/s/SKILL.md:2"},
        {"from": "s", "to": "g", "route": ["right", "left"], "at": "skills/s/SKILL.md:2", "label": "l"},
    ]
    good: dict[str, object] = {
        "title": "T",
        "subtitle": "S",
        "steps": ["you -> s", "s -> g"],
        "box": boxes,
        "group": [{"id": "g", "cell": [2, 0], "name": "G"}],
        "edge": edges,
    }
    sources = call_sources(["agents/a.md", "skills/s/SKILL.md"])
    check(walkthrough_problems(good, sources, files.get) == [], "a true walk-through has no problem")
    wt_changes: list[tuple[str, tuple[str, int, dict[str, object]], str]] = [
        (
            "an agent renamed",
            ("box", 2, {"shows": "nonexistent"}),
            "box 'a' shows 'nonexistent', which is no agent of agents/",
        ),
        (
            "a skill renamed",
            ("box", 1, {"shows": "nonexistent"}),
            "box 's' shows 'nonexistent', which is no skill of skills/",
        ),
        (
            "a skill as an agent",
            ("box", 1, {"kind": "agent"}),
            "box 's' shows 's', which is no agent of agents/",
        ),
        ("an unknown kind", ("box", 0, {"kind": "person"}), "box 'you' has the kind 'person'"),
        (
            "a cited line past the end",
            ("edge", 0, {"at": "skills/s/SKILL.md:4"}),
            "at 'skills/s/SKILL.md:4' is past the end of the file",
        ),
        (
            "a cited blank line",
            ("edge", 0, {"at": "skills/s/SKILL.md:3"}),
            "at 'skills/s/SKILL.md:3' is a blank line",
        ),
        (
            "a cited file that does not exist",
            ("edge", 0, {"at": "skills/t/SKILL.md:1"}),
            "at 'skills/t/SKILL.md:1' names no file of the repository",
        ),
        (
            "a citation with no line",
            ("edge", 0, {"at": "skills/s/SKILL.md"}),
            "at 'skills/s/SKILL.md' is no file:line",
        ),
        ("an edge to no box", ("edge", 1, {"to": "z"}), "the edge s -> z names no box 'z'"),
        ("a box with no cell", ("box", 1, {"cell": None}), "box 's' has neither a cell nor a group"),
    ]
    for label, (section_key, index, patch), phrase in wt_changes:
        entries = boxes if section_key == "box" else edges
        copied = [dict(e) for e in entries]
        copied[index].update(patch)
        copied[index] = {k: v for k, v in copied[index].items() if v is not None}
        data = {**good, section_key: copied}
        found = walkthrough_problems(data, sources, files.get)
        if label == "an edge to no box":
            found = [p for p in found if "names no edge" not in p]
        check(
            len(found) == 1 and phrase in found[0], f"a walk-through with {label} gives {phrase!r}: {found}"
        )
    found = walkthrough_problems({**good, "steps": ["you -> s", "a -> you"]}, sources, files.get)
    check(found == ["the step 'a -> you' names no edge"], f"a step that names no edge is a problem: {found}")
    found = walkthrough_problems({k: v for k, v in good.items() if k != "title"}, sources, files.get)
    check(found == ["has no 'title'"], f"a walk-through with no title is a problem: {found}")
    # A box that shows the effort of its spawn: an entry of calls.toml gives the agent that effort.
    spawns: list[object] = [{"caller": "s", "callee": "a", "at": "skills/s/SKILL.md:2", "effort": "high"}]

    def with_effort(effort: str, box: int = 2) -> list[str]:
        copied = [dict(b) for b in boxes]
        copied[box]["effort"] = effort
        return walkthrough_problems({**good, "box": copied}, sources, files.get, spawns)

    check(
        with_effort("high") == [],
        f"a box with the effort of a spawn in calls.toml has no problem: {with_effort('high')}",
    )
    check(
        with_effort("low")
        == [
            "box 'a' shows the effort 'low', which no entry of calls.toml gives to 'a' "
            "from an agent or skill of the walk-through"
        ],
        f"a box with an effort that no spawn has is a problem: {with_effort('low')}",
    )
    check(
        with_effort("high", 1) == ["box 's' shows an effort, which only the box of an agent can"],
        f"a skill's box with an effort is a problem: {with_effort('high', 1)}",
    )
    # The spawn's caller is the agent or skill of a box of the walk-through: a spawn at that effort
    # by a caller outside it, here `b`, does not pass.
    copied_boxes = [dict(b) for b in boxes]
    copied_boxes[2]["effort"] = "high"
    outside: list[object] = [{"caller": "b", "callee": "a", "at": "agents/b.md:2", "effort": "high"}]
    found = walkthrough_problems({**good, "box": copied_boxes}, sources, files.get, outside)
    check(
        found
        == [
            "box 'a' shows the effort 'high', which no entry of calls.toml gives to 'a' "
            "from an agent or skill of the walk-through"
        ],
        f"a box whose effort only a caller outside the walk-through gives is a problem: {found}",
    )
    twice_edges = [*edges, dict(edges[0])]
    found = walkthrough_problems({**good, "edge": twice_edges}, sources, files.get)
    check(found == ["two edges have the name 'you -> s'"], f"two edges of one name are a problem: {found}")
    twice_edges[-1]["id"] = "again"
    found = walkthrough_problems(
        {**good, "edge": twice_edges, "steps": ["you -> s", "s -> g", "again"]}, sources, files.get
    )
    check(found == [], f"a second edge with its own id, named by a step, is no problem: {found}")

    # The walk-throughs are read from disk: an untracked data file is read, a file of another name
    # is not.
    with tempfile.TemporaryDirectory(prefix="harness-docs-") as tmp:
        figures = pathlib.Path(tmp) / "docs" / "figures"
        figures.mkdir(parents=True)
        for name in ("walkthrough-new.toml", "calls.toml", "walkthrough-new.txt"):
            (figures / name).touch()
        found = walkthroughs(pathlib.Path(tmp))
        check(
            found == ["docs/figures/walkthrough-new.toml"],
            f"walkthroughs reads an untracked data file on disk: {found}",
        )

    # The walk-throughs of this checkout, tracked or not; the files that they cite are tracked.
    walks = walkthroughs()
    check(len(walks) >= 4, f"docs/figures/ has at least four walk-throughs: {walks}")
    known = set(paths)

    def read_lines(path: str) -> list[str] | None:
        return (REPO / path).read_text().splitlines() if path in known else None

    for path in walks:
        problems = walkthrough_problems(
            tomllib.loads((REPO / path).read_text()), call_sources(paths), read_lines, calls
        )
        check(
            not problems,
            f"{path}" + (": " + "; ".join(problems) if problems else ": its boxes and cited lines exist"),
        )


def _dispatch_cases(check: Check) -> None:
    # The dispatch table: on a fixed table, then on the skill of this checkout.
    both = frozenset(MANIFESTS)
    table = [
        DISPATCH_HEADER,
        "|:--|:--|:--|",
        "| `**Language:** python` | `p-b` | `p-c` |",
        "| a `Project.toml` | `j-b` | `j-c` |",
        "| a `pyproject.toml` | `p-b` | `p-c` |",
        "| neither | `x-b` | `x-c` |",
    ]
    fixed = "\n".join(["text", *table, "", "| `a` | `b` | `c` |"])
    for language, manifests, expected in [
        ("python", both, ("p-b", "p-c")),
        (None, both, ("j-b", "j-c")),
        (None, frozenset({"pyproject.toml"}), ("p-b", "p-c")),
        (None, frozenset[str](), ("x-b", "x-c")),
        ("julia", frozenset[str](), ("x-b", "x-c")),
    ]:
        found = dispatch(fixed, language, manifests)
        check(
            found == expected,
            f"dispatch: language {language}, manifests {sorted(manifests)} pick {expected}: {found}",
        )
    for label, text in [
        ("no table", "text\n| `a` | `b` | `c` |\n"),
        ("a row of four cells ends it", "\n".join([*table[:2], "| a | `b` | `c` | d |", *table[2:]])),
        ("a pair without a code span", "\n".join([*table[:2], "| a | b | `c` |"])),
        ("a blank line ends it", "\n".join([*table[:2], "", "| a | `b` | `c` |"])),
    ]:
        found = dispatch(text, None, both)
        check(found is None, f"dispatch: {label}, so no pair: {found}")
    skill = DISPATCH_SKILL.read_text()
    for language, manifests, expected in [
        (None, frozenset({"pyproject.toml"}), ("python-builder", "python-critic")),
        (None, both, ("julia-builder", "julia-critic")),
        (None, frozenset({"Project.toml"}), ("julia-builder", "julia-critic")),
        (None, frozenset[str](), ("part-builder", "part-critic")),
        ("python", both, ("python-builder", "python-critic")),
        ("julia", frozenset({"pyproject.toml"}), ("julia-builder", "julia-critic")),
    ]:
        found = dispatch(skill, language, manifests)
        check(
            found == expected,
            f"skills/build-part/SKILL.md: a part with language {language} in a repository with "
            f"{sorted(manifests)} gets {expected}: {found}",
        )


def site_build_case(check: Check) -> None:
    """The two steps of the docs workflow, `npm run docs:build` and then `npm run docs:check`, which
    reads the built site in `docs/build/`. The Vue compiler of the build refuses a page that the
    Markdown checks above pass, such as a line that starts with `<word>` inside a code span, and
    the check refuses, for example, a newcomer page whose first use of a term has no link. Skipped
    where `npm ci --prefix docs` has not run."""
    npm = shutil.which("npm")
    if npm is None or not VITEPRESS.is_file():
        print(
            f"skip  docs: no npm or no {VITEPRESS.relative_to(REPO)}; "
            "run `npm ci --prefix docs` to build the site"
        )
        return
    for script in ("docs:build", "docs:check"):
        p = subprocess.run(
            [npm, "run", script],
            cwd=REPO / "docs",
            capture_output=True,
            text=True,
            check=False,
            timeout=SITE_BUILD_TIMEOUT,
        )
        # The message on one line, which the summary of `harness test` shows, without the frames of
        # a stack trace or the passing node tests, which would hide the cause.
        message = " | ".join(
            line.strip()
            for line in (p.stdout + p.stderr).splitlines()
            if line.strip() and not line.lstrip().startswith(("at ", "✔"))
        )
        check(p.returncode == 0, f"npm run {script} passes -> {p.returncode} {message[-600:]}")
        if p.returncode != 0:
            return


def selftest() -> tuple[int, int]:
    """The matching rules on fixed inputs, then the pages of this checkout."""
    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  docs: {label}")

    paths = tracked()
    _component_and_citation_cases(check, paths)
    calls = _dependencies_and_calls_cases(check, paths)
    _walkthrough_cases(check, paths, calls)
    _dispatch_cases(check)
    site_build_case(check)
    return total, wrong
