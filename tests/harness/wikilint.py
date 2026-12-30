"""The cases of `harness.wikilint`: one or more cases for each check, YAML 1.1/1.2 edge cases,
Julia value rendering, missing PyYAML handling, and `githooks/pre-commit-wiki`."""

import argparse
import contextlib
import datetime
import io
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from typing import cast
from unittest import mock

from harness import REPO, HarnessError, environment, strict, wikilint
from harness.wikilint import (
    REFUSED,
    Conversion,
    Front,
    Pair,
    Root,
    cmd_wiki_lint,
    entries,
    exists,
    frontmatter,
    is_dir,
    is_file,
    lint,
    report,
    shown,
    yaml_reader,
)

Check = Callable[[object, str], None]

HOOK = REPO / "githooks" / "pre-commit-wiki"
TIMEOUT = 120  # seconds for each git commit of the hook cases

# The research root of the rule cases. A.md's frontmatter takes lines 1-16 and its heading line 17,
# so its links start on line 18. p.jl has five lines and no final newline; even.jl has three.
RULES = {
    "Knowledge/README.md": (
        "# K\n\n[[A]] [[Pages]] [[Cafe\N{COMBINING ACUTE ACCENT}]] [[Dup]] [[Bad]] [[Conv]]"
        " [[Dates]] [[Dates2]] [[Dates3]] [[Dates4]] [[Unclosed]] [[Near]] [[Quoted]]\n"
    ),
    "Knowledge/Notes/A.md": (
        "---\naliases: [Alpha]\nverified: 2026-01-01\ndepends_on:\n  - path: Packages/P/p.jl\n"
        '    anchor: "function p"\n  - path: Packages/P/p.jl\n    anchor: absent\n'
        "  - path: Packages/P/gone.jl\n  - anchor: x\n  - plain\n  - [a, b]\nchecks:\n"
        "  - Packages/P/p.jl\n  - Packages/P/none.jl\n---\n# A\n"
        "Links: [[B]], [[Alpha]], [[Env Page]], [[Nowhere]], [[Wr\n"
        "apped]] and [[Two\n"
        "Words]] and `[[Code]]`.\n"
        "Paths: `Packages/P/p.jl:5`, `Packages/P/p.jl:2-6`, `Packages/P/even.jl:3`, `Packages/P/even.jl:4`.\n"
        "`Packages/P/missing.jl:4`, `Packages/P/run.jl --apply`, `Packages/P/nothing/`, `Packages/P/`.\n"
        "`Packages/*/x`, `Packages/<n>/x`, `~/Research/.scratch/x`, `.worktrees/y`, `Packages/x...`.\n"
        "<!-- generated: table-one -->\n"
    ),
    "Knowledge/Notes/B.md": (
        "# B\n\n[[A]], the directory `Knowledge/Notes/Deep/` and `Rel.md`, and [[DupAlias]].\n"
        "The section `Knowledge/Notes/` and [[Good]], a task file.\n"
    ),
    "Knowledge/Notes/Two Words.md": "# Two Words\n",
    "Knowledge/Notes/Café.md": "# Café\n",
    "Knowledge/Notes/Rel.md": "# Rel\n",
    "Knowledge/Notes/Deep/Sub/L.md": "# L\n",
    "Knowledge/Notes/Orphan.md": "# Orphan\n\nOnly `Orphan.md` names me.\n",
    "Knowledge/Notes/Self/S/Only.md": "# Only\n\n`Knowledge/Notes/Self/` holds me alone.\n",
    "Knowledge/Notes/Pages.md": "---\ntitle: Pages\n---\n# Pages\n",
    "Knowledge/Notes/Dup.md": "---\ntitle: a\ntitle: b\naliases: [DupAlias]\n---\n# Dup\n",
    "Knowledge/Notes/Bad.md": "---\ntitle: a\nbad: value: other\n---\n# Bad\n",
    "Knowledge/Notes/Conv.md": (
        "---\ndraft: no\nflag: on\nmode: 0755\ntime: 1:30\nbig: 1_000\nhex: 0x1F\nyes12: true\nn: 12\n"
        'q: "no"\nf: 1.5\nd: 2026-01-01\ndeps:\n  - anchor: off\n---\n# Conv\n'
    ),
    "Knowledge/Notes/Dates.md": "---\nverified: 2026-9-1\n---\n",
    "Knowledge/Notes/Dates2.md": "---\nverified: 2026-02-30\n---\n",
    "Knowledge/Notes/Dates3.md": "---\nverified: soon\n---\n",
    "Knowledge/Notes/Dates4.md": "---\nverified: 20260101\n---\n",
    "Knowledge/Notes/Unclosed.md": "---\ntitle: open\n\n# Unclosed\n",
    "Knowledge/Notes/Near.md": (
        "---\nverified: 2026-01-01\ndepends_on:\n  - path: Packages/P/late.jl\n"
        "  - path: Packages/P/next.jl\n---\n"
    ),
    "Knowledge/Notes/Quoted.md": (
        '---\nverified: "2026-02-03"\ndepends_on:\n  - path: Packages/P/even.jl\n---\n'
    ),
    "Knowledge/Records/.lint-records": "",
    "Knowledge/Records/R.md": "# Record\n\n[[Nowhere3]] and `Packages/none.jl:4`.\n",
    "Knowledge/CHANGELOG.md": "# Changelog\n\n[[Nowhere2]] and `Packages/gone.jl:1`.\n",
    "Knowledge/.obsidian/x.md": "[[Nowhere4]]\n",
    "Environment/README.md": "# E\n",
    "Environment/Env Page.md": "# Env\n\n`Environment/README.md:1` and `Environment/README.md:2`.\n",
    "Tasks/README.md": "[[B]]\n",
    "Tasks/CLAUDE.md": "# Rules\n",
    "Tasks/Good.md": "---\nstatus: wip\ncreated: 2026-01-01\nstarted: 2026-01-02\n---\nx\n",
    "Tasks/NoStatus.md": "---\ncreated: 2026-01-01\n---\nx\n",
    "Tasks/NoCreated.md": "---\nstatus: next\n---\nx\n",
    "Tasks/BadStatus.md": "---\nstatus: wipp\ncreated: 2026-01-01\n---\nx\n",
    "Tasks/DoneHere.md": "---\nstatus: done\ncreated: 2026-01-01\n---\nx\n",
    "Tasks/WipNoStart.md": "---\nstatus: wip\ncreated: 2026-01-01\n---\nx\n",
    "Tasks/NoFrontmatter.md": "# No frontmatter\n",
    "Tasks/Unclosed.md": "---\nstatus: wip\n",
    "Tasks/BadYaml.md": "---\nstatus: wip\nbad: value: other\n---\nx\n",
    "Tasks/DupStatus.md": "---\nstatus: wip\ncreated: 2026-01-01\nstatus: next\n---\nx\n",
    "Tasks/Conv.md": "---\nstatus: next\ncreated: 2026-01-01\ndraft: no\n---\nx\n",
    "Tasks/Sub/Deep.md": "---\nstatus: next\ncreated: 2026-01-01\n---\nx\n",
    "Tasks/Archive/Old.md": "---\nstatus: next\ncreated: 2026-01-01\n---\n`Packages/gone.jl:3`\n",
    "Tasks/Archive/Fine.md": "---\nstatus: done\ncreated: 2026-01-01\n---\nx\n",
    "Tasks/Archive/Sub/Deeper.md": "---\nstatus: done\ncreated: 2026-01-01\n---\nx\n",
    "Tasks/NullStatus.md": "---\nstatus:\ncreated: 2026-01-01\n---\nx\n",
    "Tasks/Evidence/E/x.md": "---\na: 1\na: 2\n---\n[[Nowhere5]] and `Packages/none.jl:4`\n",
    "Library/README.md": "`Library/README.md:1` and `Library/none.md`.\n",
    "Library/papers/X/notes.md": "---\npages: 045202\ntitle: a\ntitle: b\n---\n# X\n",
    "Projects/Notes/p.md": "x\n",
    "Projects/Other/p.md": "x\n",
    "Packages/P/p.jl": "function p()\n    1\nend\n\n# end",
    "Packages/P/even.jl": "a\nb\nc\n",
    "Packages/P/run.jl": "x\n",
    "Packages/P/late.jl": "x\n",
    "Packages/P/next.jl": "x\n",
    "Empty/notes.txt": "no Markdown\n",
}
# The modification times of the rule cases, as UTC: p.jl changed after `verified: 2026-01-01`,
# late.jl on that UTC date and next.jl on the next, half an hour either side of midnight.
STAMPS = {
    "Packages/P/p.jl": "2026-06-01T12:00:00",
    "Packages/P/late.jl": "2026-01-01T23:30:00",
    "Packages/P/next.jl": "2026-01-02T00:30:00",
}
CLEAN = {
    "Knowledge/README.md": "# K\n\n[[A]]\n",
    "Knowledge/Notes/A.md": "# A\n",
    "Knowledge/Notes/B.md": "# B, an orphan\n",
    "Environment/README.md": "# E\n",
    "Tasks/T.md": "---\nstatus: next\ncreated: 2026-01-01\n---\nx\n",
    "Library/README.md": "# L\n",
    "Projects/Notes/p.md": "x\n",
}

A, CONV = "Knowledge/Notes/A.md", "Knowledge/Notes/Conv.md"
QUOTE = "quote it to keep the text"
# The lines that the run of the four trees gives on RULES, one or more per check.
RULE_LINES = [
    f'ERROR  [anchor]  {A} — `Packages/P/p.jl` no longer contains "absent"',
    f"ERROR  [checks]  {A} — `Packages/P/none.jl` does not exist",
    f"ERROR  [depends-on]  {A} — `Packages/P/gone.jl` does not exist",
    f"ERROR  [depends-on]  {A} — `depends_on` entry has no `path`",
    f"ERROR  [depends-on]  {A} — `depends_on` entry is not a mapping: plain",
    f'ERROR  [depends-on]  {A} — `depends_on` entry is not a mapping: ["a", "b"]',
    "ERROR  [frontmatter]  Knowledge/Notes/Dates.md — `verified: 2026-9-1` is not a YYYY-MM-DD date",
    "ERROR  [frontmatter]  Knowledge/Notes/Dates2.md — `verified: 2026-02-30` is not a YYYY-MM-DD date",
    "ERROR  [frontmatter]  Knowledge/Notes/Dates4.md — `verified: 20260101` is not a YYYY-MM-DD date",
    "ERROR  [frontmatter]  Knowledge/Notes/Dates3.md — `verified: soon` is not a YYYY-MM-DD date",
    "ERROR  [frontmatter]  Knowledge/Notes/Unclosed.md:1 — opens `---` and never closes it",
    "ERROR  [frontmatter]  Knowledge/Notes/Dup.md:3 — YAML block repeats the key `title`",
    "ERROR  [frontmatter]  Knowledge/Notes/Bad.md:3 — YAML block does not parse",
    "ERROR  [line-citation]  Environment/Env Page.md:3 — `Environment/README.md:2` names line 2;"
    " the file has 1",
    f"ERROR  [line-citation]  {A}:21 — `Packages/P/p.jl:2-6` names line 6; the file has 5",
    f"ERROR  [line-citation]  {A}:21 — `Packages/P/even.jl:4` names line 4; the file has 3",
    f"ERROR  [link-crossvault]  {A}:18 — [[Env Page]] is in another vault, at `Environment/Env Page.md`",
    f"ERROR  [link-wrapped]  {A}:18 — [[Wr apped]] is broken across a newline, so it resolves to nothing",
    f"ERROR  [link-wrapped]  {A}:19 — [[Two Words]] is broken across a newline, so it resolves to nothing"
    " — the page exists",
    "ERROR  [task-status]  Tasks/Archive/Old.md — is in `Archive/` but `status: next`",
    "ERROR  [task-status]  Tasks/BadStatus.md — `status: wipp` is not one of"
    " wip | next | incoming | backlog | done",
    "ERROR  [task-status]  Tasks/DoneHere.md — `status: done` belongs in `Archive/`",
    "ERROR  [task-status]  Tasks/Sub/Deep.md — task files live in `Tasks/` or `Tasks/Archive/` only",
    "ERROR  [task-status]  Tasks/Archive/Sub/Deeper.md — task files live in `Tasks/` or"
    " `Tasks/Archive/` only",
    "ERROR  [task-status]  Tasks/Unclosed.md:1 — frontmatter does not close or does not parse",
    "ERROR  [task-status]  Tasks/BadYaml.md:3 — frontmatter does not close or does not parse",
    "ERROR  [task-status]  Tasks/DupStatus.md:4 — YAML block repeats the key `status`",
    f"WARN  [frontmatter]  {CONV}:2 — `draft: no` is false in YAML 1.1; {QUOTE}",
    f"WARN  [frontmatter]  {CONV}:3 — `flag: on` is true in YAML 1.1; {QUOTE}",
    f"WARN  [frontmatter]  {CONV}:4 — `mode: 0755` is 493 in YAML 1.1; {QUOTE}",
    f"WARN  [frontmatter]  {CONV}:5 — `time: 1:30` is 90 in YAML 1.1; {QUOTE}",
    f"WARN  [frontmatter]  {CONV}:6 — `big: 1_000` is 1000 in YAML 1.1; {QUOTE}",
    f"WARN  [frontmatter]  {CONV}:14 — `anchor: off` is false in YAML 1.1; {QUOTE}",
    f"WARN  [frontmatter]  Tasks/Conv.md:4 — `draft: no` is false in YAML 1.1; {QUOTE}",
    f"WARN  [generated]  {A}:24 — generated block `table-one` has no generator yet",
    "WARN  [link-crossvault]  Tasks/README.md:1 — [[B]] is in another vault, at `Knowledge/Notes/B.md`"
    " — Obsidian will not follow it from here",
    f"WARN  [link-unwritten]  {A}:18 — [[Nowhere]] names no page — a marker, or a typo",
    "WARN  [mirror]  Knowledge/Records — no `Projects/` counterpart",
    "WARN  [mirror]  Projects/Other — no `Knowledge/` counterpart",
    "WARN  [orphan]  Environment/Env Page.md — no inbound link",
    "WARN  [orphan]  Knowledge/Notes/Orphan.md — no inbound link",
    "WARN  [orphan]  Knowledge/Notes/Self/S/Only.md — no inbound link",
    "WARN  [link-unwritten]  Knowledge/Notes/B.md:4 — [[Good]] names no page — a marker, or a typo",
    "WARN  [task-status]  Tasks/NullStatus.md — no `status:`",
    "WARN  [orphan]  Knowledge/Records/R.md — no inbound link",
    f"WARN  [path]  {A}:22 — `Packages/P/missing.jl` does not exist",
    f"WARN  [path]  {A}:22 — `Packages/P/nothing/` does not exist",
    "WARN  [path]  Library/README.md:1 — `Library/none.md` does not exist",
    f"WARN  [stale]  {A} — `Packages/P/p.jl` changed after `verified: 2026-01-01`",
    "WARN  [stale]  Knowledge/Notes/Near.md — `Packages/P/next.jl` changed after `verified: 2026-01-01`",
    "WARN  [task-status]  Tasks/NoCreated.md — no `created:`",
    "WARN  [task-status]  Tasks/NoFrontmatter.md — no `created:`",
    "WARN  [task-status]  Tasks/NoFrontmatter.md — no `status:`",
    "WARN  [task-status]  Tasks/NoStatus.md — no `status:`",
    "WARN  [task-status]  Tasks/WipNoStart.md — `status: wip` without `started:`",
]
# Texts that no line of that run may hold: each is a page, a span or a link that the lint skips,
# resolves or accepts.
ABSENT = [
    "[[Code]]",
    "[[DupAlias]]",
    "[[Alpha]]",
    "[[B]] names",
    "Nowhere2",
    "Nowhere3",
    "Nowhere4",
    "Nowhere5",
    "Packages/none.jl",
    "Packages/gone.jl:",
    "run.jl",
    "`Packages/P/` does",
    "Packages/*",
    "<n>",
    ".scratch",
    ".worktrees",
    "Packages/x...",
    "p.jl:5`",
    "even.jl:3`",
    "late.jl",
    "Quoted.md",
    "Café",
    "Two Words.md —",
    "Rel.md",
    "Deep/Sub/L.md",
    "Library/papers",
    "Tasks/Evidence",
    "Tasks/Good.md",
    "Tasks/Archive/Fine.md",
    "Pages.md",
    "hex",
    "yes12",
    "`n: 12`",
    "`q:",
    "`f:",
    "`d:",
    "README.md —",
]


def write_tree(
    base: pathlib.Path, files: dict[str, str], stamps: dict[str, str] | None = None
) -> pathlib.Path:
    """A research root below `base` with `files`, each with an mtime of 2025-01-01 or the UTC time
    of `stamps`."""
    root = pathlib.Path(tempfile.mkdtemp(dir=base))
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        when = datetime.datetime.fromisoformat((stamps or {}).get(rel, "2025-01-01T12:00:00"))
        t = when.replace(tzinfo=datetime.UTC).timestamp()
        os.utime(path, (t, t))
    return root


def output(
    root: pathlib.Path, trees: list[str], *, strict: bool = False, quiet: bool = False
) -> tuple[list[str], int]:
    """The lines of the report over `trees` of `root`, and the exit status."""
    findings, vaults = lint(Root(str(root)), trees)
    text, code = report(findings, vaults, strict=strict, quiet=quiet)
    return text.split("\n")[:-1], code


def raised(f: Callable[[], object]) -> str | None:
    """The message of the HarnessError that `f()` raises, or None."""
    try:
        f()
    except HarnessError as e:
        return str(e)
    return None


def rule_cases(check: Check, tmp: pathlib.Path) -> None:
    """One case or more for each check, on RULES."""
    root = write_tree(tmp, RULES, STAMPS)
    home = tmp / "home"
    home.mkdir()
    (home / ".claude").mkdir()
    with mock.patch.dict(os.environ, {"HOME": str(home)}):
        lines, code = output(root, [])
    findings = [line for line in lines if line.startswith(("ERROR  [", "WARN  ["))]
    for want in RULE_LINES:
        check(want in lines, f"the four trees give {want!r}")
    check(
        len(findings) == len(RULE_LINES) + 1 and code == 1,
        f"the four trees give these {len(RULE_LINES)} lines, the stale dependency twice, and exit 1 -> "
        f"{len(findings)} lines, exit {code}: {sorted(set(findings) - set(RULE_LINES))}",
    )
    for text in ABSENT:
        hits = [line for line in findings if text in line]
        check(hits == [], f"no finding names {text!r} -> {hits}")
    errors = 27
    check(
        findings[0].startswith("ERROR  [anchor]")
        and all(line.startswith("ERROR") for line in findings[:errors])
        and all(line.startswith("WARN") for line in findings[errors:]),
        f"the errors come first, by check: {findings[:1]}, {findings[-1:]}",
    )
    depends = [line for line in findings if line.startswith(f"ERROR  [depends-on]  {A}")]
    check(
        [line.rpartition(" — ")[2] for line in depends]
        == [
            "`Packages/P/gone.jl` does not exist",
            "`depends_on` entry has no `path`",
            "`depends_on` entry is not a mapping: plain",
            '`depends_on` entry is not a mapping: ["a", "b"]',
        ],
        f"findings of one check, file and line keep the order of the entries: {depends}",
    )
    tail = lines[len(findings) :]
    check(
        tail
        == [
            "",
            "by check:",
            "  task-status      error  8",
            "  frontmatter      error  7",
            "  frontmatter      warn   7",
            "  task-status      warn   6",
            "  depends-on       error  4",
            "  orphan           warn   4",
            "  line-citation    error  3",
            "  path             warn   3",
            "  stale            warn   3",
            "  link-unwritten   warn   2",
            "  link-wrapped     error  2",
            "  mirror           warn   2",
            "  anchor           error  1",
            "  checks           error  1",
            "  generated        warn   1",
            "  link-crossvault  error  1",
            "  link-crossvault  warn   1",
            "",
            "27 error(s), 29 warning(s) over Knowledge, Environment, Tasks, Library.",
        ],
        f"a blank line, the counts by check, the most first, then by check, an ERROR before a WARN of one "
        f"check and count, and the totals follow the findings: {tail}",
    )
    target = f"{root}/Packages/P/even.jl"
    check(
        (is_file(target), is_file(target + "/"), exists(target + "/"), is_dir(f"{root}/Packages/P/"))
        == (True, False, False, True),
        "a path that ends in / names a directory only",
    )
    lean = write_tree(
        tmp,
        {
            "Knowledge/README.md": (
                "# K\n\n`Formal/lakefile.toml`, `Formal/Sub/`, `Formal/Sub/A.lean:1`,\n"
                "`Formal/Sub/A.lean:9`, `Formal/Sub/B.lean`, `Reports/R/gone.qmd`, `Other/x`\n"
            ),
            "Formal/lakefile.toml": "x\n",
            "Formal/Formal/Sub/A.lean": "x\n",
        },
    )
    lines, _ = output(lean, ["Knowledge"])
    got = [line for line in lines if line.startswith(("ERROR  [", "WARN  ["))]
    check(
        got
        == [
            "ERROR  [line-citation]  Knowledge/README.md:4 — `Formal/Sub/A.lean:9` names line 9; "
            "the file has 1",
            "WARN  [path]  Knowledge/README.md:4 — `Formal/Sub/B.lean` does not exist",
            "WARN  [path]  Knowledge/README.md:4 — `Reports/R/gone.qmd` does not exist",
        ],
        f"a path into Formal or Reports is checked, and one relative to a Lean repository resolves: {got}",
    )

    lines, code = output(root, ["Knowledge"])
    check(
        f"WARN  [link-unwritten]  {A}:18 — [[Env Page]] names no page — a marker, or a typo" in lines
        and not any("Tasks/" in line for line in lines)
        and lines[-1] == "17 error(s), 20 warning(s) over Knowledge."
        and code == 1,
        f"Knowledge alone: a link into Environment names no page, and no other tree is read -> {lines[-1:]}",
    )
    lines, code = output(root, ["Tasks", "Library"])
    check(
        "WARN  [link-unwritten]  Tasks/README.md:1 — [[B]] names no page — a marker, or a typo" in lines
        and "WARN  [path]  Library/README.md:1 — `Library/none.md` does not exist" in lines
        and not any("[mirror]" in line for line in lines)
        and code == 1,
        f"Tasks and Library: a link into a vault that is not linted names no page, and no mirror -> "
        f"{lines[-1:]}",
    )
    lines, code = output(root, ["Empty"])
    check(
        lines[0] == "ERROR  [scope]  Empty — holds no Markdown" and code == 1,
        f"a tree without Markdown is an ERROR -> {lines[:1]}, exit {code}",
    )
    message = raised(lambda: output(root, ["Knowledge", "Nosuch"]))
    check(message == "no such vault: Nosuch", f"a tree that is no directory raises -> {message!r}")


def value_cases(check: Check, tmp: pathlib.Path) -> None:
    """The text of a frontmatter value in a finding, and a conversion in a list or a key."""
    root = write_tree(
        tmp,
        {
            "Knowledge/README.md": "# K\n\n[[Conv]] [[Map]]\n",
            "Knowledge/Conv.md": "---\ntags: [x, no]\nlist:\n  - off\non: k\n---\n# Conv\n",
            "Knowledge/Map.md": (
                "---\ndepends_on:\n  path: Knowledge/README.md\nchecks: [[a], 1.0e+10]\n---\n# Map\n"
            ),
        },
    )
    lines, _ = output(root, ["Knowledge"])
    findings = sorted(line for line in lines if line.startswith(("ERROR  [", "WARN  [")))
    want = sorted(
        [
            "ERROR  [checks]  Knowledge/Map.md — `1.0e10` does not exist",
            'ERROR  [checks]  Knowledge/Map.md — `["a"]` does not exist',
            "ERROR  [depends-on]  Knowledge/Map.md — `depends_on` entry is not a mapping: "
            'Pair{Any, Any}("path", "Knowledge/README.md")',
            f"WARN  [frontmatter]  Knowledge/Conv.md:2 — `tags: no` is false in YAML 1.1; {QUOTE}",
            f"WARN  [frontmatter]  Knowledge/Conv.md:4 — `list: off` is false in YAML 1.1; {QUOTE}",
            f"WARN  [frontmatter]  Knowledge/Conv.md:5 — the key `on` is true in YAML 1.1; {QUOTE}",
        ]
    )
    check(findings == want, f"a value in a finding, and a conversion in a list or a key -> {findings}")


def report_cases(check: Check, tmp: pathlib.Path) -> None:
    """The exit status and the lines of --strict and --quiet, on a root with one WARN and none."""
    root = write_tree(tmp, CLEAN)
    orphan = "WARN  [orphan]  Knowledge/Notes/B.md — no inbound link"
    totals = "0 error(s), 1 warning(s) over Knowledge, Environment, Tasks, Library."
    lines, code = output(root, [])
    check(
        lines == [orphan, "", "by check:", "  orphan           warn   1", "", totals] and code == 0,
        f"a WARN alone: printed, exit 0 -> {lines}, exit {code}",
    )
    lines, code = output(root, [], quiet=True)
    check(
        lines == ["by check:", "  orphan           warn   1", "", totals] and code == 0,
        f"--quiet: no WARN line, the counts and the totals, exit 0 -> {lines}, exit {code}",
    )
    lines, code = output(root, [], strict=True)
    check(lines[0] == orphan and code == 1, f"--strict: a WARN fails -> exit {code}")
    (root / "Knowledge" / "Notes" / "B.md").unlink()
    lines, code = output(root, [], strict=True)
    check(
        lines == ["by check:", "", "0 error(s), 0 warning(s) over Knowledge, Environment, Tasks, Library."]
        and code == 0,
        f"no finding: no blank line before the counts, exit 0 under --strict -> {lines}, exit {code}",
    )
    (root / "Knowledge" / "Notes" / "C.md").write_text("[[Wr\nap]]\n", encoding="utf-8")
    lines, code = output(root, [], quiet=True)
    check(
        lines[0]
        == "ERROR  [link-wrapped]  Knowledge/Notes/C.md:1 — [[Wr ap]] is broken across a newline, so it"
        " resolves to nothing"
        and not any(line.startswith("WARN") for line in lines)
        and code == 1,
        f"--quiet with an ERROR: the ERROR lines and no WARN line, exit 1 -> {lines}, exit {code}",
    )
    message = raised(
        lambda: cmd_wiki_lint(
            argparse.Namespace(trees=["Nosuch"], strict=False, quiet=False), Root(str(root))
        )
    )
    check(
        message == "no such vault: Nosuch",
        f"the subcommand raises for a tree that is no directory -> {message!r}",
    )
    p = subprocess.run(
        [sys.executable, str(REPO / "bin" / "harness"), "wiki-lint", "Nosuch"],
        env={**os.environ, "RESEARCH_ROOT": str(root)},
        capture_output=True,
        text=True,
        timeout=TIMEOUT,
        check=False,
    )
    check(
        (p.returncode, p.stderr, p.stdout) == (2, "harness wiki-lint: no such vault: Nosuch\n", ""),
        f"harness wiki-lint Nosuch exits 2 with one line -> {p.returncode}, {p.stderr!r}",
    )
    p = subprocess.run(
        [sys.executable, str(REPO / "bin" / "harness"), "wiki-lint", "--quiet"],
        env={**os.environ, "RESEARCH_ROOT": str(root)},
        capture_output=True,
        text=True,
        timeout=TIMEOUT,
        check=False,
    )
    check(
        p.returncode == 1 and p.stdout.startswith("ERROR  [link-wrapped]  Knowledge/Notes/C.md:1 — "),
        f"harness wiki-lint reads $RESEARCH_ROOT and exits 1 on an ERROR -> {p.returncode}, "
        f"{p.stdout[:80]!r}",
    )
    absent_cases(check, tmp)


def absent_cases(check: Check, tmp: pathlib.Path) -> None:
    """A tree of SCOPES that is not cloned: skipped and named without a tree named, refused when
    named; a root with no tree of SCOPES refused."""
    root = write_tree(tmp, {k: v for k, v in CLEAN.items() if not k.startswith("Library/")})
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = cmd_wiki_lint(argparse.Namespace(trees=[], strict=False, quiet=True), Root(str(root)))
    lines = out.getvalue().split("\n")[:-1]
    check(
        lines[-3:] == ["not cloned, so not linted: Library.", "", lines[-1]]
        and lines[-1].endswith("over Knowledge, Environment, Tasks.")
        and code == 0,
        f"no Library: the other three, and Library named as not cloned, exit 0 -> {lines}, exit {code}",
    )
    message = raised(lambda: lint(Root(str(root)), ["Library"]))
    check(message == "no such vault: Library", f"a named tree that is not cloned raises -> {message!r}")
    empty = pathlib.Path(tempfile.mkdtemp(dir=tmp))
    message = raised(lambda: lint(Root(str(empty)), []))
    check(
        message == f"no tree of Knowledge, Environment, Tasks, Library below {empty}",
        f"a root with no tree of SCOPES raises -> {message!r}",
    )


def yaml_cases(check: Check) -> None:
    """The reader of a YAML block."""
    read = yaml_reader()
    got = read("a: 1\nb: 2\na: 3\n")
    check(
        (got.refused, got.duplicate, got.line) == (True, "a", 2),
        f"a duplicate key refuses the block, on the line of the second key -> {got}",
    )
    got = read("deps:\n  - path: x\n    path: y\n")
    check(
        (got.refused, got.duplicate, got.line) == (True, "path", 2),
        f"a duplicate key in a nested mapping -> {got}",
    )
    got = read("a: [x\n")
    check(got.refused and got.duplicate is None, f"a block that does not parse is refused -> {got}")
    got = read("a: !!python/name:os.system\n")
    check(got.refused, f"a Python tag is refused, as a SafeLoader does -> {got}")
    got = read("d: 2026-01-01\nt: 2026-01-01 10:00:00\n")
    check(
        got.data == {"d": "2026-01-01", "t": "2026-01-01 10:00:00"} and not got.conversions,
        f"a date and a time keep their text -> {got}",
    )
    got = read("")
    check(not got.refused and got.data is None, f"an empty block is no mapping -> {got}")
    got = read("- a\n- b\n")
    check(not got.refused and got.data == ["a", "b"], f"a list is read -> {got}")
    check(
        frontmatter("---\n- a\n---\n") == Front({}, 3) and frontmatter("# x\n---\n") == Front({}, 0),
        "a block that is no mapping gives none, and a page that does not start with --- has none",
    )
    front = frontmatter("---\na: 1\nb: c: d\n---\n")
    check(
        (front.stop, front.line, front.duplicate) == (REFUSED, 3, None),
        f"a refused block's line is PyYAML's mark in the file -> {front}",
    )
    front = frontmatter("---\nb: c: d\n---\n")
    check(
        (front.stop, front.line) == (REFUSED, 2),
        f"a refusal on the block's first line is on line 2 of the file -> {front}",
    )
    front = frontmatter("---  \nverified: x\n--- \n")
    check(
        front == Front({"verified": "x"}, 3),
        f"a delimiter with spaces after its dashes opens and closes a block -> {front}",
    )
    got = read('k: !!bool "yes"\n')
    check(got.conversions == (), f"a quoted value with an explicit tag is no conversion -> {got.conversions}")
    for text, want in [
        ("no", False),
        ("off", False),
        ("Yes", True),
        ("0755", 493),
        ("1:30", 90),
        ("1_0.5", 10.5),
    ]:
        got = read(f"k: {text}\n")
        check(
            [(c.key, c.text, c.value, c.line) for c in got.conversions] == [("k", text, want, 0)],
            f"`k: {text}` is a conversion to {want!r} -> {got.conversions}",
        )
    for text in [
        "true",
        "False",
        "12",
        "-3",
        "0x1F",
        "0o17",
        "1.5",
        "1e3",
        ".inf",
        ".nan",
        '"no"',
        "'0755'",
        "x",
        "~",
    ]:
        got = read(f"k: {text}\n")
        check(got.conversions == (), f"`k: {text}` is no conversion -> {got.conversions}")
    got = read("- no\n- [on]\n")
    check(got.conversions == (), f"an item of a list with no key is no conversion -> {got.conversions}")
    for body, want in [
        ("k: [no, on]\n", [("k", "no", False, 0), ("k", "on", True, 0)]),
        ("k:\n  - x\n  - off\n", [("k", "off", False, 2)]),
        ("k:\n  - [x, [0755]]\n", [("k", "0755", 493, 1)]),
        ("k:\n  - a: yes\n", [("a", "yes", True, 1)]),
    ]:
        got = read(body)
        check(
            [(c.key, c.text, c.value, c.line) for c in got.conversions] == want and not got.refused,
            f"an item of a list is a conversion of its key: {body!r} -> {got.conversions}",
        )
    got = read("on: x\n")
    check(
        [(c.key, c.text, c.value, c.line, c.of_key) for c in got.conversions]
        == [("on", "on", True, 0, True)],
        f"a plain key that YAML 1.1 converts is a conversion -> {got.conversions}",
    )
    got = read("true: 1\nTrue: 2\n")
    check(
        (got.refused, got.duplicate, got.line) == (True, "True", 1),
        f"two keys that read as one value are a duplicate -> {got}",
    )
    got = read("~: 1\nnull: 2\n")
    check(
        (got.refused, got.duplicate, got.line) == (True, "null", 1),
        f"two keys that read as null are a duplicate -> {got}",
    )
    got = read("a: &x {p: 1}\nb:\n  <<: *x\n  q: 2\n")
    check(
        not got.refused and got.data == {"a": {"p": 1}, "b": {"p": 1, "q": 2}},
        f"a merge key is no key of its own -> {got}",
    )
    body = "first: &choices [no]\nsecond: *choices\n"
    got = read(body)
    check(
        got.data == {"first": [False], "second": [False]}
        and got.conversions
        == (
            Conversion("first", "no", value=False, line=0, of_key=False),
            Conversion("second", "no", value=False, line=0, of_key=False),
        ),
        f"a shared list keeps each key's conversion -> {got}",
    )
    # The limit admits the anchor definition by itself, but must also charge its use.
    with mock.patch.object(wikilint, "YAML_WORK_LIMIT", 650):
        original = read("first: &choices [no]\n")
        front = frontmatter(f"---\n{body}---\n")
    check(
        not original.refused and (front.stop, front.data, front.duplicate) == (REFUSED, {}, None),
        f"an alias over the document's budget is refused before its data is exposed -> {front}",
    )
    front = frontmatter("---\naliases: [x]\naliases: [y]\n---\n")
    check(
        (front.stop, front.line, front.duplicate, front.data) == (REFUSED, 3, "aliases", {"aliases": ["y"]}),
        f"a block that repeats a key keeps its last value, for the aliases of a page -> {front}",
    )


def shown_cases(check: Check) -> None:
    """The text of a frontmatter value, as Julia's `string` gives it, and the items of a value."""
    read = yaml_reader()
    for body, want in [
        ("v: [a, b]", '["a", "b"]'),
        ("v: [1, 2]", "[1, 2]"),
        ("v: [1.5, 2]", "Real[1.5, 2]"),
        ("v: [a, 1]", 'Any["a", 1]'),
        ("v: [[a]]", '[["a"]]'),
        ("v: [[a], [1]]", 'Vector[["a"], [1]]'),
        ("v: [[a], b]", 'Any[["a"], "b"]'),
        ("v: [true, false]", "Bool[1, 0]"),
        ("v: [true, 1]", "Integer[true, 1]"),
        ("v: [true, 1.5]", "Real[true, 1.5]"),
        ("v: [a, ~]", 'Union{Nothing, String}["a", nothing]'),
        ("v: [~, a]", 'Union{Nothing, String}[nothing, "a"]'),
        ("v: [1, 1.5, ~]", "Union{Nothing, Real}[1, 1.5, nothing]"),
        ("v: [true, ~]", "Union{Nothing, Bool}[1, nothing]"),
        ("v: [1e3, 1E-2, 1]", "Real[1000.0, 0.01, 1]"),
        ("v: 1.0e10", "1.0e10"),
        ("v: [[a], [1], ~]", 'Union{Nothing, Vector}[["a"], [1], nothing]'),
        ("v: [[true], ~]", "Union{Nothing, Vector{Bool}}[Bool[1], nothing]"),
        ("v: [a, ~, 1]", 'Any["a", nothing, 1]'),
        ("v: [a, ~, b]", 'Union{Nothing, String}["a", nothing, "b"]'),
        ("v: 0.5", "0.5"),
        ("v: 125.0", "125.0"),
        ("v: [~]", "[nothing]"),
        ("v: []", "Any[]"),
        ("v: [[]]", "Vector{Any}[[]]"),
        ("v: [[], [a]]", 'Vector[Any[], ["a"]]'),
        ("v: [[], [[]]]", "Vector[Any[], Vector{Any}[[]]]"),
        ("v: [[true], [1]]", "Vector[Bool[1], [1]]"),
        ("v: [[true]]", "Vector{Bool}[[1]]"),
        ("v: [[1, ~]]", "Vector{Union{Nothing, Int64}}[[1, nothing]]"),
        ("v: [[a, 1], [b]]", 'Vector[Any["a", 1], ["b"]]'),
        ("v: [{a: 1}]", 'Dict{Any, Any}[Dict("a" => 1)]'),
        ("v: [{a: 1}, x]", 'Any[Dict{Any, Any}("a" => 1), "x"]'),
        ("v: [{a: 1}, ~]", 'Union{Nothing, Dict{Any, Any}}[Dict{Any, Any}("a" => 1), nothing]'),
        ("v: [[{a: 1}]]", 'Vector{Dict{Any, Any}}[[Dict("a" => 1)]]'),
        ("v: [{}]", "Dict{Any, Any}[Dict()]"),
        ("v: {}", "Dict{Any, Any}()"),
        ("v: {a: [true]}", 'Dict{Any, Any}("a" => Bool[1])'),
        ("v: {a: {b: 1}}", 'Dict{Any, Any}("a" => Dict{Any, Any}("b" => 1))'),
        ("v: 1.0e+10", "1.0e10"),
        ("v: [1.0e+10]", "[1.0e10]"),
        ("v: 100000.0", "100000.0"),
        ("v: 1000000.0", "1.0e6"),
        ("v: 123456.7", "123456.7"),
        ("v: 123456789.0", "1.23456789e8"),
        ("v: 0.0001", "0.0001"),
        ("v: 0.00001", "1.0e-5"),
        ("v: 1.5e-7", "1.5e-7"),
        ("v: 1.0e+3", "1000.0"),
        ("v: -0.0", "-0.0"),
        ("v: 5.0e-324", "5.0e-324"),
        ("v: [.inf, -.inf, .nan]", "[Inf, -Inf, NaN]"),
        ("v: true", "true"),
        ("v: ~", "nothing"),
        ('v: ["a\\"b", "c\\\\d", "a$b"]', '["a\\"b", "c\\\\d", "a\\$b"]'),
        ('v: ["a b", "\\U000E0001.", "\\U000E0001a"]', '["a b", "\\Ue0001.", "\\U000e0001a"]'),
        (
            'v: ["tab\\there", "\\u200bz", "\\x01a", "\\0", "\\x007", "\\u00e9", "\\u0085a", "\\u0085."]',
            '["tab\\there", "\\u200bz", "\\x01a", "\\0", "\\x007", "é", "\\u0085a", "\\u85."]',
        ),
    ]:
        data = read(body).data
        text = shown(cast("dict[str, object]", data)["v"]) if isinstance(data, dict) else repr(data)
        check(text == want, f"{body} is shown as Julia's string -> {text}")
    check(
        [entries(v) for v in (None, "ab", 5, ["x"], {"a": 1})]
        == [[], ["a", "b"], [5], ["x"], [Pair("a", 1)]],
        "the items of a frontmatter value",
    )
    check(
        [shown(p) for p in entries({"path": "Knowledge/README.md", "n": [True]})]
        == ['Pair{Any, Any}("path", "Knowledge/README.md")', 'Pair{Any, Any}("n", Bool[1])'],
        "an item of a mapping is shown as Julia's Pair",
    )


def stale_cases(check: Check) -> None:
    """An environment without PyYAML."""
    # A module that is None in sys.modules raises ImportError at its import.
    yaml_reader.cache_clear()
    try:
        with mock.patch.dict(sys.modules, {"yaml": None}):
            message = raised(lambda: frontmatter("---\na: 1\n---\n"))
    finally:
        yaml_reader.cache_clear()
    check(
        message == "PyYAML is not in the harness's Python environment; run harness install --apply",
        f"an environment without PyYAML: one line that names harness install --apply -> {message!r}",
    )
    check(frontmatter("# no block\n") == Front({}, 0), "a page without a frontmatter needs no PyYAML")


class Commit:
    """One `git commit` through the hook in a scratch repository `Tasks/` of a research root."""

    def __init__(self, code: int | None, out: str, log: list[str], *, committed: bool) -> None:
        self.code, self.out, self.log, self.committed = code, out, log, committed

    def tools(self) -> list[str]:
        return [line.partition(" | ")[0] for line in self.log]


def commit(
    tmp: pathlib.Path,
    trees: dict[str, str],
    staged: dict[str, str],
    *,
    unstaged: dict[str, str] | None = None,
    tools: tuple[str, ...] = strict.TOOLS,
) -> Commit:
    """Stage `staged` in a repository `Tasks/` of a research root with `trees`, whose `Harness` is a
    link to this checkout unless `trees` writes a directory there, and commit through the hook,
    with stubs of `tools` in the environment's `bin/`."""
    base = pathlib.Path(tempfile.mkdtemp(dir=tmp))
    root = write_tree(base, trees)
    if not (root / "Harness").exists():
        (root / "Harness").symlink_to(REPO)
    repo, env_dir, path, log = root / "Tasks", base / "env", base / "path", base / "log"
    for d in (repo / ".githooks", env_dir / "bin", path):
        d.mkdir(parents=True, exist_ok=True)
    hook = repo / ".githooks" / "pre-commit"
    shutil.copyfile(HOOK, hook)
    hook.chmod(0o755)
    for tool in tools:
        (env_dir / "bin" / tool).write_text(strict.STUB.format(python=sys.executable, log=str(log)))
        (env_dir / "bin" / tool).chmod(0o755)
    git_program = shutil.which("git")
    if git_program is None:
        return Commit(None, "no git on the PATH", [], committed=False)
    (path / "git").symlink_to(git_program)
    (path / "python3").symlink_to(sys.executable)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "RESEARCH_HARNESS_"))}
    env.update(
        GIT_CONFIG_GLOBAL="/dev/null",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_AUTHOR_NAME="case",
        GIT_AUTHOR_EMAIL="case@example.org",
        GIT_COMMITTER_NAME="case",
        GIT_COMMITTER_EMAIL="case@example.org",
        HOME=str(base),
        PATH=f"{path}:/usr/bin:/bin",
        RESEARCH_ROOT=str(root),
        RESEARCH_HARNESS_PYTHON=str(env_dir),
        RESEARCH_HARNESS_INTERPRETER=sys.executable,
        TMPDIR=str(base),
    )

    def git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [git_program, *args],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
        )

    git("init", "-q", "-b", "main")
    git("config", "core.hooksPath", ".githooks")
    for name, text in staged.items():
        (repo / name).write_text(text)
    git("add", "--", *staged)
    for name, text in (unstaged or {}).items():
        (repo / name).write_text(text)
    try:
        p = git("commit", "-q", "-m", "case")
        code, out = p.returncode, p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        code, out = None, "TIMEOUT"
    committed = git("rev-parse", "-q", "--verify", "HEAD").returncode == 0
    return Commit(code, out, log.read_text().splitlines() if log.exists() else [], committed=committed)


RUFF = '[project]\nname = "x"\n\n[tool.ruff]\nline-length = 110\n'
LINT_ONLY = '[project]\nname = "x"\n\n[tool.ruff.lint]\nselect = ["F"]\n'
PLAIN = '[project]\nname = "x"\n'


def hook_cases(check: Check, tmp: pathlib.Path) -> None:
    """The hook `githooks/pre-commit-wiki`, installed as `.githooks/pre-commit` of a scratch
    repository."""
    text = HOOK.read_text(encoding="utf-8")
    # The checker of bin/harness's closed set of forms; its module carries no types.
    outside_syntax = cast("Callable[[str], list[str]]", vars(environment)["outside_syntax"])
    found = outside_syntax(text)
    check(found == [], f"the hook uses only the closed set of Python 3.0 forms of bin/harness: {found}")
    check(
        HOOK in strict.guarded_files(REPO)
        and not [f for f in strict.third_party_imports(REPO) if "pre-commit-wiki" in f],
        "the hook is a guarded file, and imports only the standard library",
    )
    check("julia" not in text and "harness wiki-lint" in text, "the hook runs harness wiki-lint and no Julia")
    errors = {**CLEAN, "Knowledge/Notes/Bad.md": "[[Wr\nap]]\n"}

    run = commit(tmp, CLEAN, {"note.md": "# Note\n"})
    check(
        run.code == 0 and run.committed and run.log == [],
        f"a Markdown file over trees without an ERROR: the commit happens, no Python check runs -> exit "
        f"{run.code}, {run.tools()}, {run.out[-300:]!r}",
    )
    run = commit(tmp, errors, {"note.md": "# Note\n"})
    check(
        run.code == 1
        and not run.committed
        and "ERROR  [link-wrapped]  Knowledge/Notes/Bad.md:1" in run.out
        and "pre-commit: refused, harness wiki-lint failed" in run.out,
        f"an ERROR in a tree: the hook prints it and refuses the commit -> exit {run.code}, "
        f"{run.out[-300:]!r}",
    )
    run = commit(tmp, CLEAN, {"pyproject.toml": RUFF, "x.py": "x = 1\n"})
    places = {line.partition(" | ")[2] for line in run.log}
    check(
        run.code == 0 and run.committed and run.tools() == strict.COMMANDS,
        f"a [tool.ruff] table and a clean file: the three checks run and the commit happens -> exit "
        f"{run.code}, {run.tools()}, {run.out[-300:]!r}",
    )
    check(
        len(places) == 1 and not any(place.endswith("/Tasks") for place in places),
        f"the checks run in one directory outside the work tree -> {places}",
    )
    for marker, name in (
        ("BADFORMAT", "ruff format --check"),
        ("BADLINT", "ruff check"),
        ("BADTYPE", "basedpyright"),
    ):
        run = commit(tmp, CLEAN, {"pyproject.toml": RUFF, "x.py": f"x = 1  # {marker}\n"})
        check(
            run.code == 1 and not run.committed and f"pre-commit: refused, {name} failed" in run.out,
            f"a [tool.ruff] table and a file that {name} refuses: no commit -> exit {run.code}, "
            f"{run.out[-200:]!r}",
        )
    run = commit(tmp, errors, {"pyproject.toml": RUFF, "x.py": "x = 1  # BADLINT\n"})
    check(
        run.code == 1
        and run.tools() == strict.COMMANDS
        and "refused, harness wiki-lint and ruff check failed" in run.out,
        f"an ERROR and a lint finding: every check runs and the refusal names both -> {run.tools()}, "
        f"{run.out[-200:]!r}",
    )
    run = commit(tmp, CLEAN, {"pyproject.toml": PLAIN, "x.py": "x = 1  # BADLINT\n"})
    check(
        run.code == 0 and run.committed and run.log == [],
        f"a pyproject.toml without [tool.ruff]: no Python check runs, the commit happens -> exit {run.code}, "
        f"{run.tools()}",
    )
    run = commit(tmp, CLEAN, {"x.py": "x = 1  # BADLINT\n"})
    check(
        run.code == 0 and run.log == [],
        f"no pyproject.toml: no Python check runs -> exit {run.code}, {run.tools()}",
    )
    run = commit(tmp, CLEAN, {"x.py": "x = 1  # BADLINT\n"}, unstaged={"pyproject.toml": RUFF})
    check(
        run.code == 0 and run.log == [],
        f"a [tool.ruff] table that is not staged: no Python check runs -> exit {run.code}, {run.tools()}",
    )
    run = commit(tmp, CLEAN, {"pyproject.toml": LINT_ONLY, "x.py": "x = 1  # BADLINT\n"})
    check(
        run.code == 1 and run.tools() == strict.COMMANDS,
        f"a [tool.ruff.lint] table alone is a [tool.ruff] table -> exit {run.code}, {run.tools()}",
    )
    run = commit(tmp, CLEAN, {"pyproject.toml": "[tool.ruff\n", "x.py": "x = 1\n"})
    check(
        run.code == 1
        and not run.committed
        and "the staged pyproject.toml does not parse" in run.out
        and run.log == [],
        f"a pyproject.toml that does not parse refuses the commit -> exit {run.code}, {run.out[-200:]!r}",
    )
    run = commit(
        tmp, CLEAN, {"pyproject.toml": 'tool = 1\n\n[project]\nname = "x"\n', "x.py": "x = 1  # BADLINT\n"}
    )
    check(
        run.code == 0 and run.log == [],
        f"a pyproject.toml whose `tool` is no table: no Python check runs -> exit {run.code}, "
        f"{run.out[-200:]!r}",
    )
    root = write_tree(tmp, {})
    (root / "Harness").symlink_to(REPO)
    alone = {**os.environ, "RESEARCH_ROOT": str(root)}
    for version, want in (
        (
            "3, 8, 20",
            (2, "harness: Python 3.8 found; bin/harness needs 3.9 or later, and the harness runs on 3.14\n"),
        ),
        ("3, 10, 4", (1, "pre-commit: refused, Python 3.10 found; this hook needs 3.11 or later\n")),
    ):
        old = (
            f"import runpy, sys; sys.version_info = ({version}, 'final', 0); "
            "runpy.run_path(sys.argv[1], run_name='__main__')"
        )
        p = subprocess.run(
            [sys.executable, "-c", old, str(HOOK)],
            cwd=root,
            env=alone,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
        )
        check(
            (p.returncode, p.stderr) == want,
            f"an interpreter that reports {version} gets one line and exit {want[0]} -> {p.returncode}, "
            f"{p.stderr[-200:]!r}",
        )
    p = subprocess.run(
        [sys.executable, str(HOOK)],
        cwd=root,
        env={**alone, "RESEARCH_HARNESS_PYTHON": "relative/env"},
        capture_output=True,
        text=True,
        timeout=TIMEOUT,
        check=False,
    )
    check(
        (p.returncode, p.stderr)
        == (1, "pre-commit: refused, $RESEARCH_HARNESS_PYTHON is 'relative/env', not an absolute path\n"),
        f"a relative $RESEARCH_HARNESS_PYTHON: one line, exit 1 -> {p.returncode}, {p.stderr[-200:]!r}",
    )
    run = commit(tmp, {**CLEAN, "Harness/README.txt": "no harness here\n"}, {"note.md": "# Note\n"})
    check(
        run.code == 1 and not run.committed and "pre-commit: refused, no harness at " in run.out,
        f"a research root without the harness: the hook refuses the commit with one line -> exit {run.code}, "
        f"{run.out[-200:]!r}",
    )
    for tools in [("basedpyright",), ()]:
        run = commit(tmp, CLEAN, {"pyproject.toml": RUFF, "x.py": "x = 1\n"}, tools=tools)
        lacking = " and ".join(t for t in strict.TOOLS if t not in tools)
        check(
            run.code == 1
            and not run.committed
            and run.log == []
            and f"pre-commit: {lacking} not in " in run.out
            and "harness install --apply" in run.out,
            f"an environment without {lacking}: one line that names harness install --apply, no tool "
            f"runs, no commit -> exit {run.code}, {run.out[-300:]!r}",
        )


def selftest() -> tuple[int, int]:
    """The cases of `harness.wikilint`: (number of cases, number wrong)."""
    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  wikilint: {label}")

    with tempfile.TemporaryDirectory(prefix="harness-wikilint-") as tmp:
        base = pathlib.Path(tmp)
        rule_cases(check, base)
        report_cases(check, base)
        value_cases(check, base)
        yaml_cases(check)
        shown_cases(check)
        stale_cases(check)
        hook_cases(check, base)
    return total, wrong
