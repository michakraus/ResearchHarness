"""The coverage of the component pages of the documentation site.

Component pages. Each page of `docs/src/components/` describes one kind of component, and so do
`docs/src/safeguards/guard-hooks.md`, for the hooks, and `docs/src/harness-command.md`, for the
modules of the command. After the title and the introduction, the page has one level-2 section per
component, and the heading names it in backticks: "## `advisor`", or "## `gate.jl` and
`gate-test.jl`" for a script and its test. A page of SECTIONS holds its components in one level-2
section instead, one level-3 heading each, because its other headings name subcommands. KINDS
says which tracked files are the components of each page and how each is named. `harness test`
checks both directions: every component has a heading on its page, and every name in backticks in
a component heading is a component of that page. So a removed component leaves no stale section.

Dependencies. `harness test` checks that `docs/src/dependencies.md` has two tables, under the
level-2 headings of TABLES, with the columns `tool`, `minimum` and `used for`. Below them, one
level-3 heading per description names its tools, "Python" or "JSON, YAML and TestEnv". Every
tool of the tables is named by a heading, and every name in a heading is a tool of the tables.

Call graphs. The call graphs of `docs/src/agentic/agents.md` are drawn from
`docs/figures/calls.toml`, one `[[call]]` entry per place where a caller starts a callee:
`caller`, `callee`, `at` (the `file:line` of the instruction that starts it), and optionally
`effort`, where the caller sets one other than the callee's own, and `label`, the text on the
edge. `harness test` checks that every caller and callee is an agent of `agents/` or a skill of
`skills/`. Each `at` is a line of the caller's own source that names the callee. Every source
with the tool `agent`, and each skill of SPAWNING_SKILLS, is the caller of at least one entry.

Walk-throughs. Each animated walk-through of the site is drawn from one file
`docs/figures/walkthrough-<name>.toml`: its `title`, `subtitle` and `steps` (the edges in the
order in which the token runs along them, each by its `id`, otherwise as "from -> to"), its
`[[box]]` and `[[group]]` entries, and its `[[edge]]` entries, each with `at`, the `file:line`
that states the step. `harness test` reads every such file on disk, tracked or not, as the data
loader of the site does, and checks the file. Each box of the kind `agent` or `skill` shows an
agent of `agents/` or a skill of `skills/`. Each `at` is a line of a file of the repository, and
not a blank one. The edges and the steps name boxes and edges of the file. A box with `effort`,
the effort with which it is started, shows an agent that an entry of calls.toml starts at it,
from a caller that a skill or agent box of the same walk-through shows.

Research tree. `harness test` checks that, on `docs/src/research-tree.md`, each code span that has
the shape of a component's name (COMPONENT_SHAPE) names a component of some page, unless
NOT_COMPONENTS lists it.

Dispatch. `skills/build-part/SKILL.md` picks the builder and the critic of a part from a table
under the header row DISPATCH_HEADER: the first row whose condition holds names the pair.
`harness test` reads that table for a part whose spec names its language, and for repositories
with each set of manifests, and checks the pair that each gets.

Known issues. An entry of `KNOWN_ISSUES.md` cites a place in a file of the repository by the
file's path in one code span and, after a space or a line break, an anchor in the next: a text
that occurs exactly once in that file, as in "`hooks/guard/shell.py` `def readings(`".
When `KNOWN_ISSUES.md` exists, `harness test` checks that the file of each such citation is
tracked and that its anchor occurs exactly once in it, and that no `path:line` citation names a
tracked file. Since `docs` runs in every selection, a change of a cited file runs the check too.

Site build. `harness test` runs the two steps of the docs workflow, `npm run docs:build` into
`docs/build/` and `npm run docs:check` on it, and checks that both pass: the Vue compiler of the
build and the checks of the built site refuse pages that the checks above pass. Where
`npm ci --prefix docs` has not run, the case is skipped with a line that says so.
"""

import pathlib
import re
import shutil
import subprocess
import tempfile
import tomllib
from collections.abc import Callable, Mapping, Sequence
from typing import Any, cast
from unittest import mock

from . import REPO, HarnessError
from .frontmatter import parse_file

PAGES = REPO / "docs" / "src"
# {page: the level-2 section whose level-3 headings name the page's components}.
SECTIONS = {"harness-command.md": "The implementation"}
DEPENDENCIES = REPO / "docs" / "src" / "dependencies.md"
CALLS = REPO / "docs" / "figures" / "calls.toml"
# The data of each animated walk-through, and the kinds of its boxes: you, a skill, an agent, a
# step with no agent, an outcome.
WALKTHROUGH = "docs/figures/walkthrough-*.toml"
BOX_KINDS = ("you", "skill", "agent", "step", "outcome")
# The page of the research tree, the shape of a component's name in one of its code spans (a
# script, or a lowercase word of letters, digits and hyphens with a hyphen), and the spans of that
# shape that name no component: the file of a package's documentation build.
RESEARCH_TREE = REPO / "docs" / "src" / "research-tree.md"
COMPONENT_SHAPE = re.compile(r".+\.(?:jl|py|js|mjs|ts|sh)|[a-z0-9]+(?:-[a-z0-9]+)+")
NOT_COMPONENTS = {"docs/make.jl"}

# The keys of a `[[call]]` entry, the ones it must have, and the values of `effort`.
CALL_KEYS = {"caller", "callee", "at", "effort", "label"}
CALL_REQUIRED = ("caller", "callee", "at")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
# The skills that spawn agents from the main session, which has the tool `agent` without a
# `tools:` line.
SPAWNING_SKILLS = ("build-part", "build-reviewed")
# The tables of the dependencies page, in this order, each under a level-2 heading of this text,
# and the header row of each.
TABLES = ("You provide", "`harness setup` installs")
TABLE_HEADER = "| tool | minimum | used for |"
# The skill that dispatches a part, the header row of its dispatch table, the manifests that a
# row's condition can name, and the `**Language:**` line of a spec's header.
DISPATCH_SKILL = REPO / "skills" / "build-part" / "SKILL.md"
DISPATCH_HEADER = "| the part | builder | critic |"
MANIFESTS = ("pyproject.toml", "Project.toml")
LANGUAGE = re.compile(r"\*\*Language:\*\* ([a-z]+)")
TICKED = re.compile(r"`([^`]+)`")
# The known-issues file; an anchor citation in it, a path span that holds a `/` or a `.` and the
# anchor span after it; and a line citation, a path, a colon and digits.
KNOWN_ISSUES = REPO / "KNOWN_ISSUES.md"
ANCHORED = re.compile(r"`(?=[^`]*[/.])([\w.-]+(?:/[\w.-]+)*)`\s+`([^`\n]+)`")
LINE_CITED = re.compile(r"(?<![\w./~-])([\w.-]+(?:/[\w.-]+)*):[0-9]+")
# A fenced block, indented or not, from its opening ``` or ~~~ line to the matching closing line:
# a fence of the same character, at least as long. A ``` line whose rest holds a backtick opens no
# block, as in CommonMark, so "```x``` y" at the start of a line is a code span.
FENCED = re.compile(r"(?m)^[ \t]*(?:(`{3,})[^`\n]*|(~{3,}).*)$(?s:.*?)^[ \t]*(?:\1`*|\2~*)[ \t]*$")
VITEPRESS = REPO / "docs" / "node_modules" / ".bin" / "vitepress"
SITE_BUILD_TIMEOUT = 240  # seconds per npm script; the two take about 15 s together


def dispatch(text: str, language: str | None, manifests: frozenset[str]) -> tuple[str, str] | None:
    """The builder and the critic that the dispatch table of `text` picks for a part whose spec's
    `**Language:**` line names `language` (None for a spec without the line) and whose repository
    holds `manifests`. A row's condition, its first cell, holds when the language that it names, if
    any, is `language`, and each manifest that it names in backticks is in `manifests`; the first
    row whose condition holds gives the first code span of its second and third cells. The table
    ends at its first line that is not a row of three cells. None when `text` has no such table, when
    no row holds, or when the second or third cell of the row that holds has no code span."""
    lines = text.splitlines()
    if DISPATCH_HEADER not in lines:
        return None
    for line in lines[lines.index(DISPATCH_HEADER) + 2 :]:
        if not line.startswith("|"):
            break
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != 3:
            break
        named = LANGUAGE.search(cells[0])
        if named and named.group(1) != language:
            continue
        if not {s for s in TICKED.findall(cells[0]) if s in MANIFESTS} <= manifests:
            continue
        builder, critic = (TICKED.findall(cell) for cell in cells[1:])
        return (builder[0], critic[0]) if builder and critic else None
    return None


def stem(path):
    """The file name without `.md`: the name of an agent, a rule or a command."""
    return path.rsplit("/", 1)[-1].removesuffix(".md")


def parent(path):
    """The name of the directory that holds the file: the name of a skill."""
    return path.split("/")[-2]


def base(path):
    """The file name."""
    return path.rsplit("/", 1)[-1]


def under(root):
    """The path relative to `root`, for a page whose file names repeat across directories."""
    return lambda path: path.removeprefix(root + "/")


def whole(name):
    """One name for every file of a component that spans several files."""
    return lambda path: name


# (page, pattern, name): the tracked files that match the pattern are the components of the page,
# and `name` turns a matching path into the component's name. In a pattern, `*` matches within one
# path segment.
KINDS = [
    ("components/agents.md", "agents/*.md", stem),
    ("components/skills.md", "skills/*/SKILL.md", parent),
    ("components/commands.md", "commands/*.md", stem),
    ("components/rules.md", "rules/*.md", stem),
    ("components/rules.md", "instructions/*.md", stem),
    ("safeguards/guard-hooks.md", "hooks/*", base),
    ("components/githooks.md", "githooks/*", base),
    ("components/githooks.md", "githooks/workflows/*", under("githooks")),
    ("components/scripts.md", "scripts/*", base),
    ("components/adapters.md", "adapters/*/*", under("adapters")),
    ("components/adapters.md", "adapters/opencode/plugins/*", under("adapters")),
    ("harness-command.md", "bin/harness", base),
    ("harness-command.md", "lib/harness/*.py", base),
    ("components/other.md", "launchagents/*", base),
    ("components/other.md", "systemd/*", base),
    ("components/other.md", "agent-workflows/*.js", base),
    ("components/other.md", "ast-grep/*.*", under("ast-grep")),
    ("components/other.md", "ast-grep/rules/*", under("ast-grep")),
    ("components/other.md", "settings/*", base),
    ("components/other.md", "examples/*", base),
    ("components/other.md", "fatou.toml", base),
    ("components/other.md", ".gitleaks.toml", base),
    ("components/other.md", "Project.toml", base),
    ("components/other.md", "tests/skill-triggers/*.toml", whole("tests/skill-triggers")),
]

# A file of a matching pattern that is no component of its own: a directory's ignore file.
SKIP = {"ast-grep/.gitignore"}


def matches(pattern, path):
    """Whether `path` matches `pattern`, where `*` matches within one path segment."""
    return re.fullmatch(re.escape(pattern).replace(r"\*", "[^/]*"), path) is not None


def components(tracked):
    """{page: the set of component names} for the tracked paths."""
    pages = {}
    for page, pattern, name in KINDS:
        names = pages.setdefault(page, set())
        names.update(name(p) for p in tracked if matches(pattern, p) and p not in SKIP)
    return pages


def headings(text: str, level: int) -> list[str]:
    """The text of each heading of exactly `level` in Markdown `text`, outside code fences."""
    found: list[str] = []
    fenced = False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and line.startswith("#" * level + " "):
            found.append(line[level + 1 :])
    return found


def section(text: str, title: str) -> str:
    """The lines of Markdown `text` below the level-2 heading `title`, up to the next level-2
    heading outside code fences; empty when `text` has no such heading."""
    found: list[str] = []
    fenced, inside = False, False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and line.startswith("## "):
            inside = line[3:] == title
            continue
        if inside:
            found.append(line)
    return "\n".join(found)


def component_headings(page: str, text: str) -> list[str]:
    """The headings of the page `page` that name its components: the level-2 headings, or on a page
    of SECTIONS the level-3 headings of its section."""
    title = SECTIONS.get(page)
    return headings(text, 2) if title is None else headings(section(text, title), 3)


def named(text):
    """The names in backticks in a heading."""
    return set(re.findall(r"`([^`]+)`", text))


def code_spans(text):
    """The text of each code span of Markdown `text`, outside code fences."""
    found, fenced = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced:
            found += [m[2].strip() for m in re.finditer(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", line)]
    return found


def word(name, text):
    """Whether `name` is in `text` as a whole word: not inside a longer name or path."""
    return re.search(rf"(?<![\w./-]){re.escape(name)}(?![\w./-])", text) is not None


def dependency_problems(text):
    """What is wrong with the dependencies page `text`, one phrase each: the tables under the
    level-2 headings, in the order of TABLES, with the header TABLE_HEADER; and the level-3
    headings, whose names, split at ", " and " and ", are the tools of the tables, each once."""
    tables, section, fenced = {}, None, False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif fenced:
            continue
        elif line.startswith("## "):
            section = line[3:]
        elif section is not None and line.startswith("|"):
            tables.setdefault(section, []).append(line)
    problems = []
    if tuple(tables) != TABLES:
        problems.append(f"the tables are under {list(tables)}, not {list(TABLES)}")
    tools = []
    for section, lines in tables.items():
        if lines[0] != TABLE_HEADER:
            problems.append(f"the table of {section!r} has the header {lines[0]!r}")
        tools += [line.split("|")[1].strip() for line in lines[2:]]
    names = [n for h in headings(text, 3) for n in re.split(r", | and ", h)]
    for tool in sorted({t for t in tools if tools.count(t) > 1}):
        problems.append(f"{tool!r} is a row of the tables more than once")
    for tool in sorted(set(tools) - set(names)):
        problems.append(f"{tool!r} is a row of the tables and no heading names it")
    for name in sorted(set(names) - set(tools)):
        problems.append(f"{name!r} is named by a heading and is no row of the tables")
    for name in sorted({n for n in names if names.count(n) > 1}):
        problems.append(f"{name!r} is named by more than one heading")
    return problems


def tracked():
    """The paths that git tracks in the repository."""
    program = shutil.which("git") or "git"
    out = subprocess.run(
        [program, "ls-files"], cwd=REPO, capture_output=True, text=True, check=True, timeout=60
    ).stdout
    return out.splitlines()


def citation_problems(text: str, read: Callable[[str], str | None]) -> tuple[int, list[str]]:
    """The anchor citations of the known-issues text `text` and what is wrong with its citations, one
    phrase each: (the number of anchor citations, the problems). `read(path)` gives the text of a
    file of the repository, None for any other path. A first span with neither a `/` nor a `.` is
    no path, so "`cd` `x`" cites nothing. A fenced block is quoted output, kept as the tool printed
    it, so it cites nothing either."""
    text = FENCED.sub("(fenced)", text)  # a word, so that no citation spans the removed block
    cited, problems = 0, list[str]()
    for m in ANCHORED.finditer(text):
        path, anchor = m[1], m[2]
        cited += 1
        body = read(path)
        if body is None:
            problems.append(f"`{path}` `{anchor}`: {path} is no file of the repository")
        elif (n := body.count(anchor)) != 1:
            problems.append(f"`{path}` `{anchor}`: the anchor occurs {n} times in the file, not once")
    problems += [
        f"{m[0]} cites a line; cite an anchor" for m in LINE_CITED.finditer(text) if read(m[1]) is not None
    ]
    return cited, problems


def call_sources(paths):
    """{name: source path} of each agent of `agents/` and each skill of `skills/` in `paths`."""
    found = {stem(p): p for p in paths if matches("agents/*.md", p)}
    found.update({parent(p): p for p in paths if matches("skills/*/SKILL.md", p)})
    return found


def call_problems(call, sources, meta, lines):
    """What is wrong with one `[[call]]` entry, one phrase each. `sources` maps a name to its
    source path, `meta` maps a name to its frontmatter, and `lines(path)` gives a file's lines."""
    if not isinstance(call, dict):
        return ["is not a table"]
    problems = [f"has the unknown key {key!r}" for key in sorted(set(call) - CALL_KEYS)]
    problems += [f"has no {key!r}" for key in CALL_REQUIRED if key not in call]
    caller, callee, at = (call.get(key) for key in CALL_REQUIRED)
    for role, name in (("caller", caller), ("callee", callee)):
        if role in call and not (isinstance(name, str) and name in sources):
            problems.append(f"{role} {name!r} is no agent of agents/ and no skill of skills/")
    if "at" in call and isinstance(caller, str) and caller in sources:
        place = re.fullmatch(r"(.+):([1-9][0-9]*)", at) if isinstance(at, str) else None
        if not place or place[1] != sources[caller]:
            problems.append(f"at {at!r} is no line of the caller's source {sources[caller]}")
        else:
            text = lines(place[1])
            if int(place[2]) > len(text):
                problems.append(f"at {at!r} is past the end of the file")
            elif isinstance(callee, str) and callee in sources and not word(callee, text[int(place[2]) - 1]):
                problems.append(f"the line {at} does not name {callee!r}")
    if "effort" in call:
        effort = call["effort"]
        if effort not in EFFORTS:
            problems.append(f"effort {effort!r} is none of {', '.join(EFFORTS)}")
        elif isinstance(callee, str) and meta.get(callee, {}).get("effort") == effort:
            problems.append(f"effort {effort!r} is the callee's own")
    if "label" in call and not isinstance(call["label"], str):
        problems.append("label is not a string")
    return problems


def spawners(meta):
    """The sources that spawn agents: each with the tool `agent`, and each of SPAWNING_SKILLS."""
    return sorted({name for name, m in meta.items() if "agent" in m.get("tools", [])} | set(SPAWNING_SKILLS))


def call_cases(
    calls: Sequence[Any],
    sources: Mapping[str, str],
    meta: Mapping[str, Mapping[str, Any]],
    lines: Callable[[str], list[str] | None],
    check: Callable[[bool, str], None],
):
    """The cases of `calls`, the entries of calls.toml, through `check(ok, label)`."""
    for number, call in enumerate(calls, 1):
        problems = call_problems(call, sources, meta, lines)
        name = f"{call.get('caller')} -> {call.get('callee')}" if isinstance(call, dict) else repr(call)
        check(
            not problems,
            f"calls.toml entry {number}, {name}" + (": " + "; ".join(problems) if problems else ""),
        )
    keys = [
        tuple(repr(c.get(k)) for k in ("caller", "callee", "effort")) for c in calls if isinstance(c, dict)
    ]
    for key in sorted({k for k in keys if keys.count(k) > 1}):
        check(False, f"calls.toml has {key[0]} -> {key[1]} at effort {key[2]} more than once")
    callers = {c.get("caller") for c in calls if isinstance(c, dict) and isinstance(c.get("caller"), str)}
    for name in spawners(meta):
        check(name in callers, f"calls.toml has an entry with the caller {name!r}, which spawns")


def walkthroughs(root=REPO):
    """The walk-throughs on disk below `root`, tracked or not, as paths relative to it:
    docs/figures/walkthrough-*.toml. The data loader of the site draws every one of them."""
    return sorted(p.relative_to(root).as_posix() for p in root.glob(WALKTHROUGH))


def shaped_spans(text, names):
    """The code spans of Markdown `text` that have the shape of a component's name and are neither
    in `names` nor in NOT_COMPONENTS."""
    return [s for s in code_spans(text) if COMPONENT_SHAPE.fullmatch(s) and s not in names | NOT_COMPONENTS]


def walkthrough_problems(data, sources, lines, calls=()):
    """What is wrong with one walk-through, the TOML table `data`, one phrase each. `sources` maps
    the name of each agent and skill to its source path, `lines(path)` gives the lines of a file
    of the repository, or None for a path that is none, and `calls` are the entries of calls.toml,
    which record the effort of a spawn that a box can show."""
    problems = [f"has no {key!r}" for key in ("title", "subtitle", "steps", "box", "edge") if key not in data]
    boxes, groups = data.get("box", []), data.get("group", [])
    ids = [b.get("id") for b in boxes + groups]
    for name in sorted({i for i in ids if ids.count(i) > 1}, key=str):
        problems.append(f"the id {name!r} is used twice")
    group_ids = {g.get("id") for g in groups}
    # The agents and skills of the walk-through: the callers whose spawn's effort a box can show.
    callers = {b.get("shows") for b in boxes if b.get("kind") in ("agent", "skill")}
    for b in boxes:
        name, kind, shows = b.get("id"), b.get("kind"), b.get("shows")
        if kind not in BOX_KINDS:
            problems.append(f"box {name!r} has the kind {kind!r}, none of {', '.join(BOX_KINDS)}")
        elif kind in ("agent", "skill"):
            source = sources.get(shows) if isinstance(shows, str) else None
            if source is None or not source.startswith("agents/" if kind == "agent" else "skills/"):
                problems.append(f"box {name!r} shows {shows!r}, which is no {kind} of {kind}s/")
        if "effort" in b:
            if kind != "agent":
                problems.append(f"box {name!r} shows an effort, which only the box of an agent can")
            elif not any(
                isinstance(c, dict)
                and c.get("callee") == shows
                and c.get("effort") == b["effort"]
                and c.get("caller") in callers
                for c in calls
            ):
                problems.append(
                    f"box {name!r} shows the effort {b['effort']!r}, which no entry of calls.toml gives to "
                    f"{shows!r} from an agent or skill of the walk-through"
                )
        if "cell" not in b and b.get("in") not in group_ids:
            problems.append(f"box {name!r} has neither a cell nor a group")
    edges = set()
    for e in data.get("edge", []):
        edge = f"{e.get('from')} -> {e.get('to')}"
        key = e.get("id", edge)
        if key in edges:
            problems.append(f"two edges have the name {key!r}")
        edges.add(key)
        for end in (e.get("from"), e.get("to")):
            if end not in ids:
                problems.append(f"the edge {edge} names no box {end!r}")
        at = e.get("at")
        place = re.fullmatch(r"(.+):([1-9][0-9]*)", at) if isinstance(at, str) else None
        text = lines(place[1]) if place else None
        if not place:
            problems.append(f"at {at!r} is no file:line")
        elif text is None:
            problems.append(f"at {at!r} names no file of the repository")
        elif int(place[2]) > len(text):
            problems.append(f"at {at!r} is past the end of the file")
        elif not text[int(place[2]) - 1].strip():
            problems.append(f"at {at!r} is a blank line")
    for step in data.get("steps", []):
        if step not in edges:
            problems.append(f"the step {step!r} names no edge")
    return problems


def checkout_known_issues_cases(paths: Sequence[str], check: Callable[[bool, str], None]) -> None:
    """The anchor citation cases of `KNOWN_ISSUES` of this checkout, when it exists, against
    tracked files `paths`. When `KNOWN_ISSUES` is absent, no checkout case runs."""
    if KNOWN_ISSUES.is_file():
        tracked_paths = set(paths)
        cited, problems = citation_problems(
            KNOWN_ISSUES.read_text(),
            lambda p: (REPO / p).read_text(errors="replace") if p in tracked_paths else None,
        )
        for problem in problems:
            check(not problem, f"KNOWN_ISSUES.md: {problem}")
        check(cited > 0, f"KNOWN_ISSUES.md cites {cited} places by an anchor")


def _known_issues_selftest(check: Callable[[bool, str], None]) -> None:
    """Unit cases for `checkout_known_issues_cases` when `KNOWN_ISSUES` is absent or present."""
    with tempfile.TemporaryDirectory(prefix="harness-docs-ki-") as tmp:
        root = pathlib.Path(tmp)
        (root / "a").mkdir()
        (root / "a" / "b.py").write_text("def f():\n    pass\n")
        (root / "a" / "untracked.py").write_text("def u():\n    pass\n")
        ki = root / "KNOWN_ISSUES.md"

        def run(tracked_paths: Sequence[str]) -> list[tuple[bool, str]]:
            results: list[tuple[bool, str]] = []
            with mock.patch(f"{__name__}.KNOWN_ISSUES", ki), mock.patch(f"{__name__}.REPO", root):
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


def checkout_call_cases(paths: list[str], check: Callable[[bool, str], None]) -> list[Any]:
    """The cases of calls.toml of this checkout, whose tracked files are `paths`; its [[call]]
    entries. A source that parse_file refuses is one wrong case that names the refusal, and the
    call cases do not run."""
    sources = call_sources(paths)
    calls = tomllib.loads(CALLS.read_text()).get("call", []) if CALLS.is_file() else []
    try:
        meta = {name: parse_file(REPO / path).meta for name, path in sources.items()}
    except HarnessError as e:
        check(False, f"the sources of calls.toml cannot be read, so its entries are not checked: {e}")
        return calls
    check(CALLS.is_file() and bool(calls), "docs/figures/calls.toml exists and has [[call]] entries")
    call_cases(calls, sources, meta, lambda path: (REPO / path).read_text().splitlines(), check)
    return calls


def selftest():
    """The matching rules on fixed inputs, then the pages of this checkout."""
    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  docs: {label}")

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

    for page, names in sorted(components(tracked()).items()):
        f = PAGES / cast(str, page)
        if not f.is_file():
            check(False, f"{page} exists")
            continue
        heads = component_headings(cast(str, page), f.read_text())
        inside = set().union(*map(named, heads)) if heads else set()
        for name in sorted(names):
            check(name in inside, f"{page} has a heading for {name!r}")
        for name in sorted(inside - names):
            check(False, f"{page}: {name!r} in a heading is no component of the page")

    # The code spans of research-tree.md that have the shape of a component's name: on fixed inputs,
    # then on the page of this checkout, each is a component of some page.
    check(
        code_spans("`a` and ``b`c``\n```\n`d`\n```\n` e `\n") == ["a", "b`c", "e"],
        "code_spans reads each code span outside code fences",
    )
    sample = "`julia-builder`, `wiki-lint.jl`, `julia-bilder`, `gate.sh`, `harness install`, `repository_roots`, `main`"
    found = shaped_spans(sample, {"julia-builder", "wiki-lint.jl"})
    check(
        found == ["julia-bilder", "gate.sh"],
        f"shaped_spans names a script and a hyphenated name that are no component: {found}",
    )
    names = set().union(*components(tracked()).values())
    found = (
        shaped_spans(RESEARCH_TREE.read_text(), names)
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
        found = citation_problems(text, fixture.get)
        check(found == expected, f"citation_problems: {label}: {found}")
    _known_issues_selftest(check)
    checkout_known_issues_cases(tracked(), check)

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
        found = cast("list[str]", dependency_problems(text))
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
    meta = {"a": {"tools": ["read"]}, "b": {"tools": ["agent"], "effort": "medium"}, "s": {}}
    files = {
        "agents/b.md": ["---", "Spawn `a` here.", "Spawn the s skill."],
        "skills/s/SKILL.md": ["Spawn `b`."],
    }
    good = {"caller": "b", "callee": "a", "at": "agents/b.md:2"}
    check(
        sources == {"a": "agents/a.md", "b": "agents/b.md", "s": "skills/s/SKILL.md"},
        "call_sources reads agents/*.md and skills/*/SKILL.md only",
    )
    check(call_problems(good, sources, meta, files.get) == [], "a true entry of calls.toml has no problem")
    for change, phrase in [
        ({"callee": "nonexistent"}, "callee 'nonexistent' is no agent"),
        ({"caller": "nonexistent"}, "caller 'nonexistent' is no agent"),
        ({"at": "agents/b.md:3"}, "does not name 'a'"),
        ({"at": "skills/s/SKILL.md:1"}, "no line of the caller's source"),
        ({"at": "agents/b.md:9"}, "past the end"),
        ({"at": "agents/b.md"}, "no line of the caller's source"),
        ({"effort": "huge"}, "effort 'huge' is none of"),
        ({"model": "large"}, "unknown key 'model'"),
        ({"label": 1}, "label is not a string"),
    ]:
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
    paths = tracked()
    calls = checkout_call_cases(paths, check)

    results = []
    with mock.patch(
        f"{__name__}.parse_file", side_effect=HarnessError("x/SKILL.md: the model 'bogus' is not a tier")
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

    # The rules of a walk-through on fixed inputs: each wrong entry gives one problem.
    files = {"skills/s/SKILL.md": ["---", "Spawn `a`.", ""], "agents/a.md": ["---"]}
    good = {
        "title": "T",
        "subtitle": "S",
        "steps": ["you -> s", "s -> g"],
        "box": [
            {"id": "you", "cell": [0, 0], "kind": "you", "name": "You"},
            {"id": "s", "cell": [1, 0], "kind": "skill", "shows": "s"},
            {"id": "a", "in": "g", "kind": "agent", "shows": "a"},
        ],
        "group": [{"id": "g", "cell": [2, 0], "name": "G"}],
        "edge": [
            {"from": "you", "to": "s", "route": ["right", "left"], "at": "skills/s/SKILL.md:2"},
            {"from": "s", "to": "g", "route": ["right", "left"], "at": "skills/s/SKILL.md:2", "label": "l"},
        ],
    }
    sources = call_sources(["agents/a.md", "skills/s/SKILL.md"])
    check(walkthrough_problems(good, sources, files.get) == [], "a true walk-through has no problem")
    for label, change, phrase in [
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
    ]:
        data = {**good, change[0]: [dict(e) for e in good[change[0]]]}
        data[change[0]][change[1]].update(change[2])
        data[change[0]][change[1]] = {k: v for k, v in data[change[0]][change[1]].items() if v is not None}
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
    spawns = [{"caller": "s", "callee": "a", "at": "skills/s/SKILL.md:2", "effort": "high"}]

    def with_effort(effort, box=2):
        data = {**good, "box": [dict(b) for b in good["box"]]}
        data["box"][box]["effort"] = effort
        return walkthrough_problems(data, sources, files.get, spawns)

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
    data = {**good, "box": [dict(b) for b in good["box"]]}
    data["box"][2]["effort"] = "high"
    outside = [{"caller": "b", "callee": "a", "at": "agents/b.md:2", "effort": "high"}]
    found = walkthrough_problems(data, sources, files.get, outside)
    check(
        found
        == [
            "box 'a' shows the effort 'high', which no entry of calls.toml gives to 'a' "
            "from an agent or skill of the walk-through"
        ],
        f"a box whose effort only a caller outside the walk-through gives is a problem: {found}",
    )
    twice = {**good, "edge": [*good["edge"], dict(good["edge"][0])]}
    found = walkthrough_problems(twice, sources, files.get)
    check(found == ["two edges have the name 'you -> s'"], f"two edges of one name are a problem: {found}")
    twice["edge"][-1]["id"] = "again"
    found = walkthrough_problems({**twice, "steps": [*good["steps"], "again"]}, sources, files.get)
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
    lines = lambda path: (REPO / path).read_text().splitlines() if path in known else None
    for path in walks:
        problems = walkthrough_problems(
            tomllib.loads((REPO / path).read_text()), call_sources(paths), lines, calls
        )
        check(
            not problems,
            f"{path}" + (": " + "; ".join(problems) if problems else ": its boxes and cited lines exist"),
        )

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
    site_build_case(check)
    return total, wrong


def site_build_case(check: Callable[[bool, str], None]) -> None:
    """The two steps of the docs workflow, `npm run docs:build` and then `npm run docs:check`, which
    reads the built site in `docs/build/`. The Vue compiler of the build refuses a page that the
    Markdown checks above pass, such as a line that starts with `<word>` inside a code span, and
    the check refuses, for example, a newcomer page whose first use of a term has no link. Skipped
    where `npm ci --prefix docs` has not run."""
    npm = shutil.which("npm")
    if npm is None or not VITEPRESS.is_file():
        print(
            f"skip  docs: no npm or no {VITEPRESS.relative_to(REPO)}; run `npm ci --prefix docs` to build the site"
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
