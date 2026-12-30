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
import tomllib
from collections.abc import Callable, Mapping, Sequence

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


def matches(pattern: str, path: str) -> bool:
    """Whether `path` matches `pattern`, where `*` matches within one path segment."""
    return re.fullmatch(re.escape(pattern).replace(r"\*", "[^/]*"), path) is not None


def components(tracked: Sequence[str]) -> dict[str, set[str]]:
    """{page: the set of component names} for the tracked paths."""
    pages: dict[str, set[str]] = {}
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


def named(text: str) -> set[str]:
    """The names in backticks in a heading."""
    return set(re.findall(r"`([^`]+)`", text))


def code_spans(text: str) -> list[str]:
    """The text of each code span of Markdown `text`, outside code fences."""
    found: list[str] = []
    fenced = False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced:
            found += [m[2].strip() for m in re.finditer(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", line)]
    return found


def word(name: str, text: str) -> bool:
    """Whether `name` is in `text` as a whole word: not inside a longer name or path."""
    return re.search(rf"(?<![\w./-]){re.escape(name)}(?![\w./-])", text) is not None


def dependency_problems(text: str) -> list[str]:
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


def tracked() -> list[str]:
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


def call_sources(paths: Sequence[str]) -> dict[str, str]:
    """{name: source path} of each agent of `agents/` and each skill of `skills/` in `paths`."""
    found = {stem(p): p for p in paths if matches("agents/*.md", p)}
    found.update({parent(p): p for p in paths if matches("skills/*/SKILL.md", p)})
    return found


def call_problems(
    call: object,
    sources: Mapping[str, str],
    meta: Mapping[str, Mapping[str, object]],
    lines: Callable[[str], list[str] | None],
) -> list[str]:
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
            if text is None or int(place[2]) > len(text):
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


def spawners(meta: Mapping[str, Mapping[str, object]]) -> list[str]:
    """The sources that spawn agents: each with the tool `agent`, and each of SPAWNING_SKILLS."""
    return sorted(
        {name for name, m in meta.items() if isinstance(tools := m.get("tools"), list) and "agent" in tools}
        | set(SPAWNING_SKILLS)
    )


def call_cases(
    calls: Sequence[object],
    sources: Mapping[str, str],
    meta: Mapping[str, Mapping[str, object]],
    lines: Callable[[str], list[str] | None],
    check: Callable[[bool, str], None],
) -> None:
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


def walkthroughs(root: pathlib.Path = REPO) -> list[str]:
    """The walk-throughs on disk below `root`, tracked or not, as paths relative to it:
    docs/figures/walkthrough-*.toml. The data loader of the site draws every one of them."""
    return sorted(p.relative_to(root).as_posix() for p in root.glob(WALKTHROUGH))


def shaped_spans(text: str, names: set[str]) -> list[str]:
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


def checkout_call_cases(paths: list[str], check: Callable[[bool, str], None]) -> list[object]:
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
