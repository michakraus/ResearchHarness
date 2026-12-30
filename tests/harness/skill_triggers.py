"""The cases of `harness.skill_triggers`: query-file parsing, stream verdicts, majority voting,
pass rules, CLI dry-run/apply flags, and launcher refusal/timeout handling."""

import contextlib
import datetime
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from typing import Protocol, cast
from unittest import mock

from harness import REPO, HarnessError, jsonio, skill_triggers
from harness.skill_triggers import (
    LOAD,
    NEAR,
    QUERIES,
    SKILLS,
    TIMEOUT,
    UNKNOWN,
    login_error,
    second_unknown,
    session,
    skill_names,
    skill_verdict,
    verdict,
)

type QueryMap = dict[str, tuple[list[str], list[tuple[str, str]]]]
type StreamLine = str | dict[str, object] | tuple[dict[str, object], str]


class _ReadQueries(Protocol):
    def __call__(self, directory: pathlib.Path = QUERIES, skills_dir: pathlib.Path = SKILLS) -> QueryMap: ...


class _Apply(Protocol):
    def __call__(
        self,
        queries: QueryMap,
        skills: dict[str, bool],
        model: str,
        root: str | pathlib.Path,
        /,
        **kwargs: object,
    ) -> int: ...


read_queries = cast("_ReadQueries", vars(skill_triggers)["read_queries"])
apply = cast("_Apply", vars(skill_triggers)["apply"])
decide = cast(
    "Callable[[Callable[[], str | None], Callable[[str | None], bool]], tuple[bool | str, list[str | None]]]",
    vars(skill_triggers)["decide"],
)

FIXTURES = QUERIES / "fixtures"

# The fake `claude` of the selftest: it logs its arguments, working directory and query, and prints
# the fixtures that plan.json names for the query, one per call, the last one again after that.
FAKE_CLAUDE = """
import json, os, pathlib, sys, time
here = pathlib.Path(__file__).parent
if sys.argv[1:] == ["--version"]:
    print("9.9.9 (Claude Code)")
    sys.exit(0)
query = sys.stdin.read()
with open(here / "calls.jsonl", "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd(), "query": query}) + "\\n")
calls = [json.loads(line)["query"] for line in open(here / "calls.jsonl")]
plan = json.loads((here / "plan.json").read_text())
names = plan.get(query, plan["default"])
name = names[min(calls.count(query) - 1, len(names) - 1)]
if name == "hang":
    time.sleep(10)
sys.stdout.write((pathlib.Path(plan["fixtures"]) / (name + ".jsonl")).read_text())
sys.exit(1 if name != "no-skill" else 0)
"""

SKILL_MD = '---\nname: {name}\ndescription: "A fixture skill."\n{extra}---\n\nBody.\n'


class Check(Protocol):
    def __call__(self, ok: object, label: str) -> None: ...


def _refused(call: Callable[[], object]) -> str | None:
    try:
        call()
    except HarnessError as e:
        return str(e)
    # a traceback, which exits 1, not 2
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        return f"TRACEBACK {type(e).__name__}: {e}"
    return None


def _toml(load: list[str], near: list[tuple[str, str]]) -> str:
    lines = ["load = [", *(f"    {json.dumps(q)}," for q in load), "]", "near = ["]
    lines += [*(f"    {{ query = {json.dumps(q)}, skill = {json.dumps(s)} }}," for q, s in near), "]"]
    return "\n".join(lines) + "\n"


def _parser_cases(check: Check) -> None:
    # The parser on the repository's own tree: 11 skills, of which 9 can fire.
    try:
        queries, skills = read_queries(), skill_names()
        sizes = sorted((len(load), len(near)) for load, near in queries.values())
        ok = len(queries) == 11 and sum(skills.values()) == 9 and sizes == [(0, 1)] * 2 + [(10, 5)] * 9
        check(ok, f"the repository's query files: {len(queries)} skills, sizes {sorted(set(sizes))}")
    except HarnessError as e:
        check(ok=False, label=f"the repository's query files: {e}")

    # The parser on a fixture tree: skill `a` can fire, skill `b` cannot; then each refusal alone.
    load = [f"query number {i}" for i in range(LOAD)]
    near = [(f"near miss {i}", "b" if i == 0 else "none") for i in range(NEAR)]
    valid: dict[str, str | None] = {
        "a.toml": _toml(load, near),
        "b.toml": _toml([], [("the purpose of b", "none")]),
    }
    refusals: list[tuple[str, dict[str, str | None]]] = [
        ("a file for a skill not in skills/", {"c.toml": _toml([], [("x", "none")])}),
        ("a skill with no file", {"b.toml": None}),
        ("9 load queries", {"a.toml": _toml(load[:9], near)}),
        ("11 load queries", {"a.toml": _toml([*load, "one more"], near)}),
        ("4 near queries", {"a.toml": _toml(load, near[:4])}),
        ("a load query for a skill with model invocation off", {"b.toml": _toml(["x"], [("y", "none")])}),
        (
            "2 near queries for a skill with model invocation off",
            {"b.toml": _toml([], [("x", "none"), ("y", "none")])},
        ),
        ("a duplicate load query", {"a.toml": _toml([*load[:9], load[0]], near)}),
        ("a near query that repeats a load query", {"a.toml": _toml(load, [(load[3], "b"), *near[1:]])}),
        ("an empty query", {"a.toml": _toml([*load[:9], "   "], near)}),
        (
            "a near entry with no query",
            {"a.toml": _toml(load, near[:4]).replace("near = [", 'near = [\n    { skill = "b" },')},
        ),
        ("a query that starts with /", {"a.toml": _toml([*load[:9], "/build-part next"], near)}),
        ("a near entry that names an unknown skill", {"a.toml": _toml(load, [*near[:4], ("z", "c")])}),
        (
            "a near entry with no skill",
            {"a.toml": _toml(load, near[:4]).replace("near = [", 'near = [\n    { query = "z" },')},
        ),
        ("a file that is not TOML", {"a.toml": "load = [\n"}),
        (
            "a near entry whose skill is a list",
            {
                "a.toml": _toml(load, near[:4]).replace(
                    "near = [", 'near = [\n    { query = "z", skill = ["b"] },'
                )
            },
        ),
        (
            "a near entry whose skill is a table",
            {
                "a.toml": _toml(load, near[:4]).replace(
                    "near = [", 'near = [\n    { query = "z", skill = { b = 1 } },'
                )
            },
        ),
        ("a near entry that names the file's own skill", {"a.toml": _toml(load, [*near[:4], ("z", "a")])}),
        ("a query file that cannot be read", {"a.toml": "a directory"}),
    ]
    with tempfile.TemporaryDirectory(prefix="harness-skill-triggers-") as scratch:
        tmp = pathlib.Path(scratch)
        for name, extra in (("a", ""), ("b", "disable-model-invocation: true\n")):
            (tmp / "skills" / name).mkdir(parents=True)
            (tmp / "skills" / name / "SKILL.md").write_text(SKILL_MD.format(name=name, extra=extra))

        def tree(change: dict[str, str | None]) -> Callable[[], object]:
            qdir = tmp / "queries"
            if qdir.is_dir():
                for path in qdir.glob("*.toml"):
                    path.rmdir() if path.is_dir() else path.unlink()
            qdir.mkdir(exist_ok=True)
            for file, text in (valid | change).items():
                if text == "a directory":
                    (qdir / file).mkdir()
                elif text is not None:
                    (qdir / file).write_text(text)
            return lambda: read_queries(qdir, tmp / "skills")

        got = _refused(tree({}))
        check(got is None, f"a valid fixture tree parses: {got!r}")
        for label, change in refusals:
            got = _refused(tree(change))
            check(got is not None and not got.startswith("TRACEBACK"), f"refused, {label}: {got!r}")


def _verdict_cases(check: Check) -> None:
    # The verdict on the streams. The first five and the two `read-` ones are recorded from Claude
    # Code sessions, with their private content stripped: `read-then-skill` calls Read, then Skill
    # in its second message, then Bash in its third, whose result is an error; `read-read-read`
    # calls Read in each of its 3 messages. The others are written by hand for the shapes that a
    # session does not give on demand: an error, a Skill call after a tool in one message, two
    # Skill calls.
    for fixture, expected in [
        ("skill-first", "julia-performance"),
        ("skill-then-tool", "build-reviewed"),
        ("no-skill", None),
        ("thinking-text", None),
        ("two-tools", None),
        ("read-then-skill", "build-part"),
        ("read-read-read", None),
        ("skill-after-tool", "julia-performance"),
        ("skill-second-message", "build-part"),
        ("two-skills", "julia-package-audit"),
        ("error", UNKNOWN),
        ("no-result", UNKNOWN),
        ("api-error", UNKNOWN),
    ]:
        got = verdict((FIXTURES / f"{fixture}.jsonl").read_text())[0]
        check(got == expected, f"verdict of {fixture}.jsonl: {got!r}, expected {expected!r}")
    got = verdict("not json\n" + (FIXTURES / "skill-first.jsonl").read_text())[0]
    check(got == UNKNOWN, f"verdict of a stream with a line that is not JSON: {got!r}")
    end = json.dumps({"type": "result", "subtype": "success", "is_error": False})

    def tool(name: str, skill: str | None = None) -> dict[str, object]:
        """A tool_use block: a call of `name`, with `skill` as its input when given."""
        return {"type": "tool_use", "name": name, "input": {"skill": skill} if skill else {"file_path": "f"}}

    def message(n: int, *blocks: dict[str, object]) -> dict[str, object]:
        return {"id": f"m{n}", "content": list(blocks)}

    stream_cases: list[tuple[str, list[StreamLine], str | None]] = [
        ("a JSON line that is not an object", ["[1, 2]", end], UNKNOWN),
        ("a message whose content is a string", [{"id": "m", "content": "text"}, end], None),
        (
            "a Skill call whose skill is not a string",
            [{"id": "m", "content": [{"type": "tool_use", "name": "Skill", "input": {"skill": ["a"]}}]}, end],
            None,
        ),
        (
            "a Skill call in message 3",
            [message(1, tool("Read")), message(2, tool("Read")), message(3, tool("Skill", "a")), end],
            "a",
        ),
        (
            "a Skill call in message 4",
            [
                message(1, tool("Read")),
                message(2, tool("Read")),
                message(3, tool("Read")),
                message(4, tool("Skill", "a")),
                end,
            ],
            None,
        ),
        (
            "message 2 in two events, its Skill call in the second",
            [
                message(1, tool("Read")),
                message(2, tool("Read")),
                message(2, tool("Skill", "a")),
                message(3, tool("Skill", "b")),
                end,
            ],
            "a",
        ),
        (
            "a Skill call in message 2 and another in message 3",
            [message(1, tool("Read")), message(2, tool("Skill", "a")), message(3, tool("Skill", "b")), end],
            "a",
        ),
        (
            "a subagent's Skill call before the session's own",
            [
                message(1, tool("Agent")),
                (message(9, tool("Skill", "a")), "toolu_1"),
                message(2, tool("Skill", "b")),
                end,
            ],
            "b",
        ),
        (
            "a subagent's Skill call alone, in the first 3 messages",
            [
                message(1, tool("Agent")),
                (message(9, tool("Skill", "a")), "toolu_1"),
                message(2, tool("Read")),
                end,
            ],
            None,
        ),
        (
            "a session that ends with success after 2 messages, text only",
            [message(1, tool("Read")), message(2, {"type": "text", "text": "done"}), end],
            None,
        ),
    ]
    for label, lines, expected in stream_cases:
        stream = "\n".join(
            line
            if isinstance(line, str)
            else json.dumps({"type": "assistant", "message": line[0], "parent_tool_use_id": line[1]})
            if isinstance(line, tuple)
            else json.dumps({"type": "assistant", "message": line, "parent_tool_use_id": None})
            for line in lines
        )
        try:
            got = verdict(stream)[0]
        # a traceback would end the whole --apply run
        except (AttributeError, TypeError, KeyError, IndexError, ValueError) as e:
            got = f"{type(e).__name__}: {e}"
        check(got == expected, f"verdict of {label}: {got!r}, expected {expected!r}")

    # The majority: the verdicts a query's runs give, in order, and the outcome expected.
    def met(v: str | None) -> bool:
        return v == "s"

    # The third value: whether a session gave UNKNOWN twice in a row, which the row reports.
    majority_cases: list[tuple[list[str | None], bool | str, bool]] = [
        (["s"], True, False),
        (["x", "s", "s"], True, False),
        (["x", "s", "x"], False, False),
        ([None, None, "s"], False, False),
        ([UNKNOWN, "s"], True, False),
        ([UNKNOWN, UNKNOWN], UNKNOWN, True),
        (["x", UNKNOWN, UNKNOWN, "s"], UNKNOWN, True),
        (["x", UNKNOWN, "x", "s"], False, False),
        (["x", UNKNOWN, UNKNOWN, UNKNOWN, UNKNOWN], UNKNOWN, True),
        (["x", UNKNOWN, UNKNOWN, "x"], False, True),
    ]
    for runs, expected_outcome, twice in majority_cases:
        given = iter(runs)
        outcome, verdicts = decide(lambda: next(given), met)
        check(
            outcome == expected_outcome and verdicts == runs and second_unknown(verdicts) == twice,
            f"majority of {runs}: {outcome!r} after {verdicts}, a second UNKNOWN {second_unknown(verdicts)};"
            f" expected {expected_outcome!r}, {twice}",
        )

    # The pass rule at its bounds: (fires, loads, load UNKNOWN, false loads, near UNKNOWN).
    for counts, expected_rule in [
        ((True, 8, 0, 1, 0), "PASS"),
        ((True, 7, 0, 0, 0), "FAIL"),
        ((True, 10, 0, 2, 0), "FAIL"),
        ((True, 10, 0, 0, 0), "PASS"),
        ((False, 0, 0, 0, 0), "PASS"),
        ((False, 0, 0, 1, 0), "FAIL"),
        ((True, 7, 1, 0, 0), UNKNOWN),
        ((True, 8, 0, 1, 1), UNKNOWN),
        ((True, 8, 2, 0, 0), "PASS"),
        ((True, 6, 1, 0, 0), "FAIL"),
        ((True, 7, 2, 2, 0), "FAIL"),
        ((False, 0, 0, 0, 1), UNKNOWN),
    ]:
        got_rule = skill_verdict(*counts)
        check(got_rule == expected_rule, f"pass rule on {counts}: {got_rule!r}, expected {expected_rule!r}")


def _cli_cases(check: Check, harness: list[str]) -> None:
    # The subcommand's exits: the dry run exits 1 and counts the sessions; --apply without --model
    # exits 2.
    p = subprocess.run(harness, capture_output=True, text=True, check=False, timeout=60)
    check(
        p.returncode == 1 and "137 sessions" in p.stdout and "Traceback" not in p.stderr,
        f"the dry run exits {p.returncode}: {p.stdout.strip().splitlines()[-1:]!r}",
    )
    p = subprocess.run([*harness, "--apply"], capture_output=True, text=True, check=False, timeout=60)
    check(
        p.returncode == 2 and len(p.stderr.strip().splitlines()) == 1 and "--model" in p.stderr,
        f"--apply without --model exits {p.returncode}: {p.stderr.strip()!r}",
    )
    # --skill, which can repeat, limits the dry run to its query files: 15 sessions each, 1 for wait-what.
    for names, sessions in [
        (["julia-performance", "build-part"], "30 sessions,"),
        (["wait-what"], "1 session,"),
    ]:
        p = subprocess.run(
            [*harness, *(a for n in names for a in ("--skill", n))],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        rows = [
            line.split()[0]
            for line in p.stdout.splitlines()[1:]
            if line.strip() and not line.startswith("--")
        ]
        check(
            p.returncode == 1 and f"starts {sessions}" in p.stdout and sorted(rows) == sorted(names),
            f"the dry run with --skill {' --skill '.join(names)} exits {p.returncode}, rows {rows}:"
            f" {p.stdout.strip().splitlines()[-1:]!r}",
        )
    for argv in (
        ["--skill", "no-such-skill"],
        ["--skill", "build-part", "--skill", "no-such-skill"],
        ["--apply", "--model", "fixture-model", "--skill", "no-such-skill"],
    ):
        p = subprocess.run([*harness, *argv], capture_output=True, text=True, check=False, timeout=60)
        check(
            p.returncode == 2 and len(p.stderr.strip().splitlines()) == 1 and "no-such-skill" in p.stderr,
            f"{' '.join(argv)} exits {p.returncode}: {p.stderr.strip()!r}",
        )


def _scenario(
    plan: dict[str, list[str]], queries: QueryMap, timeout: float = TIMEOUT
) -> tuple[int, str, list[dict[str, object]], list[str], str, pathlib.Path]:
    with tempfile.TemporaryDirectory(prefix="harness-skill-triggers-") as scratch:
        tmp = pathlib.Path(scratch)
        (tmp / "bin").mkdir()
        (tmp / "root").mkdir()
        claude = tmp / "bin" / "claude"
        claude.write_text(f"#!{sys.executable}\n" + FAKE_CLAUDE)
        claude.chmod(0o755)
        (tmp / "bin" / "plan.json").write_text(json.dumps(plan | {"fixtures": str(FIXTURES)}))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = apply(
                queries,
                {"julia-performance": True, "wait-what": False},
                "fixture-model",
                tmp / "root",
                claude=(str(claude),),
                timeout=timeout,
            )
        calls: list[dict[str, object]] = [
            cast("dict[str, object]", jsonio.loads(line, where="calls.jsonl"))
            for line in (tmp / "bin" / "calls.jsonl").read_text().splitlines()
        ]
        written = sorted(str(p.relative_to(tmp / "root")) for p in (tmp / "root").rglob("*") if p.is_file())
        report = (tmp / "root" / written[0]).read_text() if len(written) == 1 else ""
        return status, out.getvalue(), calls, written, report, (tmp / "root").resolve()


def _apply_cases(check: Check) -> None:
    # --apply on a fake `claude`, which prints the streams: skill `julia-performance` can fire,
    # `wait-what` cannot.
    load = [f"load query {i}" for i in range(LOAD)]
    near = [(f"near query {i}", "none") for i in range(NEAR)]
    queries: QueryMap = {"julia-performance": (load, near), "wait-what": ([], [("the purpose", "none")])}

    status, out, calls, written, report, root = _scenario(
        {"default": ["no-skill"], **{q: ["skill-first"] for q in load}}, queries
    )
    argv = [
        "-p",
        "--verbose",
        "--output-format",
        "stream-json",
        "--max-turns",
        "3",
        "--disallowedTools",
        "Edit",
        "Write",
        "NotebookEdit",
        "Agent",
        "Bash",
        "--model",
        "fixture-model",
    ]
    check(
        len(calls) == 16
        and all(c["argv"] == argv and pathlib.Path(cast("str", c["cwd"])).resolve() == root for c in calls)
        and sorted(cast("str", c["query"]) for c in calls)
        == sorted([*load, *(q for q, _ in near), "the purpose"]),
        f"--apply starts one session per query, with {argv} in the research root: {len(calls)} sessions",
    )
    today = datetime.datetime.now(datetime.UTC).astimezone().date().isoformat()
    check(
        written == [f".scratch/skill-triggers/{today}-fixture-model.md"],
        f"--apply writes only the report below .scratch/skill-triggers: {written}",
    )
    # 10 recorded loads of 38939 tokens and $0.1059428, 6 recorded misses of 38862 and $0.1052268.
    check(
        status == 0 and "16 sessions, 622562 tokens, $1.6908" in out,
        f"every skill passes: exit {status}, "
        f"the totals {[line for line in out.splitlines() if 'tokens' in line]!r}",
    )
    check(
        all(q in report for q in load)
        and "| julia-performance | 10/10 | 0/5 | 0 | PASS |" in report
        and "| wait-what | 0/0 | 0/1 | 0 | PASS |" in report,
        "the report holds the table and every query",
    )

    plan = {
        "default": ["no-skill"],
        **{q: ["skill-first"] for q in load[:7]},
        load[7]: ["no-skill", "skill-first", "skill-first"],  # a majority loads it
        load[8]: ["no-skill"],  # a miss
        load[9]: ["hang", "error"],  # UNKNOWN twice
        near[0][0]: ["skill-first", "no-skill", "no-skill"],  # a majority does not load it
        near[1][0]: ["skill-first"],  # a false load
        near[2][0]: ["error", "no-skill"],  # UNKNOWN, then not loaded
        "the purpose": ["two-skills"],
    }  # another skill loads
    status, out, calls, written, report, root = _scenario(plan, queries, timeout=2)
    check(
        status == 1
        and "| julia-performance | 8/10 | 1/5 | 1 | PASS |" in report
        and "| wait-what | 0/0 | 0/1 | 0 | PASS | julia-package-audit |" in report,
        f"an UNKNOWN query exits 1 although every skill passes: exit {status}, {len(calls)} sessions",
    )
    check(len(calls) == 26, f"the re-runs: 16 queries and 10 more sessions, {len(calls)} in all")

    # A second UNKNOWN in the re-runs of a miss: the outcome is the miss, the row reports it, exit 1.
    status, out, calls, written, report, root = _scenario(
        {
            "default": ["no-skill"],
            **{q: ["skill-first"] for q in load[1:]},
            load[0]: ["no-skill", "error", "error", "no-skill"],
        },
        queries,
    )
    check(
        status == 1 and "| julia-performance | 9/10 | 0/5 | 1 | PASS |" in report and len(calls) == 19,
        f"a second UNKNOWN inside a majority exits 1: exit {status}, {len(calls)} sessions",
    )

    status, out, calls, written, report, root = _scenario(
        {"default": ["skill-first"], **{q: ["no-skill"] for q in load[:3]}}, queries
    )
    check(
        status == 1 and "| julia-performance | 7/10 | 5/5 | 0 | FAIL |" in report,
        f"a failing skill exits 1: exit {status}",
    )

    # A session that cannot log in ends the run; another API error does not, nor does an answer that
    # starts with the same words.
    got = _refused(lambda: _scenario({"default": ["login-error"]}, queries))
    check(
        got is not None and "cannot log in: Failed to authenticate: this login" in got,
        f"a session that cannot log in raises its message: {got!r}",
    )
    for label, result in [
        ("another API error", verdict((FIXTURES / "api-error.jsonl").read_text())[1]),
        ("an answer", {"is_error": False, "result": "Failed to authenticate: what the message means"}),
    ]:
        got = login_error(result)
        check(result is not None and got is None, f"no login error, {label}: {got!r}")


def _launcher_cases(check: Check, harness: list[str]) -> None:
    # The launcher: its own refusal ends the run, and a timeout or a Ctrl-C stops the program behind
    # it, which would write `late` or `interrupted` two seconds after its start.
    with tempfile.TemporaryDirectory(prefix="harness-skill-triggers-") as scratch:
        box = pathlib.Path(scratch)
        launcher = box / "agentbox"

        def launch(body: str, timeout: float) -> object:
            launcher.write_text(f"#!/bin/sh\n{body}\n")
            launcher.chmod(0o755)
            try:
                return session("a query", "fixture-model", box, [str(launcher)], timeout)
            except HarnessError as e:
                return str(e)

        answer = FIXTURES / "no-skill.jsonl"
        for label, body, expected in [
            (
                "a refusal of agentbox raises its message",
                "echo 'agentbox: no srt here' >&2; exit 2",
                "the session does not start: agentbox: no srt here",
            ),
            (
                "another exit status behind agentbox is UNKNOWN",
                "echo 'agentbox: a warning' >&2; exit 1",
                (UNKNOWN, None),
            ),
            (
                "another message with exit 2 is UNKNOWN",
                "echo 'error: unknown option' >&2; exit 2",
                (UNKNOWN, None),
            ),
            (
                "a session with a result is no refusal",
                f"cat \"{answer}\"; echo 'agentbox: a warning' >&2; exit 2",
                verdict(answer.read_text()),
            ),
        ]:
            got = launch(body, TIMEOUT)
            check(got == expected, f"{label}: {str(got)[:80]!r}")
        with mock.patch.object(subprocess.Popen, "communicate", side_effect=[KeyboardInterrupt, ("", "")]):
            try:
                got = launch("(sleep 2; touch interrupted) & wait", TIMEOUT)
            except KeyboardInterrupt:
                got = "interrupted"
        check(got == "interrupted", f"a Ctrl-C ends the run: {got!r}")
        got = launch("(sleep 2; touch late) & wait", 1)
        time.sleep(2)
        check(got == (UNKNOWN, None), f"a timeout is UNKNOWN: {got!r}")
        for name in ("late", "interrupted"):
            check(not (box / name).exists(), f"the program behind the launcher is stopped: no file {name}")

    apply_skill_case(check, harness)
    apply_login_case(check, harness)
    # A curated skill that fails parse_file, as read_queries raises it, is one wrong case of
    # apply_skill_case, not the end of `harness test`.
    results: list[tuple[bool, str]] = []
    with mock.patch.object(
        skill_triggers,
        "read_queries",
        side_effect=HarnessError("x/SKILL.md: the model 'bogus' is not a tier"),
    ):
        try:
            apply_skill_case(
                lambda ok, label: results.append((bool(ok), label)), [sys.executable, "-c", "pass"]
            )
            raised = None
        except HarnessError as e:
            raised = f"{type(e).__name__}: {e}"
    check(
        raised is None and [ok for ok, _ in results] == [False] and "'bogus' is not a tier" in results[0][1],
        f"a query file that read_queries refuses is one wrong case of the --apply --skill case: "
        f"raised {raised}, {results}",
    )


def run_wait_what(harness: list[str], tmp: pathlib.Path, fixture: str) -> subprocess.CompletedProcess[str]:
    """The subcommand's --apply on wait-what, run as `harness` in the fixture research tree
    `tmp`/root, with the stub `agentbox` in PATH: it takes only the frontend `claude`, and runs the
    fake `claude`, which is not in PATH and prints `fixture`."""
    for name in ("bin", "box", "root"):
        (tmp / name).mkdir()
    claude, agentbox = tmp / "box" / "claude", tmp / "bin" / "agentbox"
    claude.write_text(f"#!{sys.executable}\n" + FAKE_CLAUDE)
    agentbox.write_text(f'#!/bin/sh\n[ "$1" = claude ] || exit 2\nshift\nexec "{claude}" "$@"\n')
    for program in (claude, agentbox):
        program.chmod(0o755)
    (tmp / "box" / "plan.json").write_text(json.dumps({"default": [fixture], "fixtures": str(FIXTURES)}))
    env = os.environ | {
        "PATH": f"{tmp / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}",
        "RESEARCH_ROOT": str(tmp / "root"),
    }
    return subprocess.run(
        [*harness, "--apply", "--model", "fixture-model", "--skill", "wait-what"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
        timeout=60,
    )


def apply_login_case(check: Check, harness: list[str]) -> None:
    """The subcommand on a session that cannot log in: exit 2, one line, and no report."""
    with tempfile.TemporaryDirectory(prefix="harness-skill-triggers-") as scratch:
        tmp = pathlib.Path(scratch)
        p = run_wait_what(harness, tmp, "login-error")
        reports = list((tmp / "root").rglob("*.md"))
        check(
            p.returncode == 2
            and len(p.stderr.strip().splitlines()) == 1
            and "claude auth login" in p.stderr
            and not reports,
            f"--apply without a login exits {p.returncode}, {len(reports)} reports:"
            f" {p.stderr.strip()[-200:]!r}",
        )


def apply_skill_case(check: Check, harness: list[str]) -> None:
    """The subcommand's --apply with --skill, run as `harness`, on the fake `claude` behind the stub
    `agentbox` and a fixture research tree: one session, the near query of wait-what. A query file
    that read_queries refuses is a wrong case that names the refusal."""
    with tempfile.TemporaryDirectory(prefix="harness-skill-triggers-") as scratch:
        tmp = pathlib.Path(scratch)
        p = run_wait_what(harness, tmp, "no-skill")
        calls: list[dict[str, object]] = (
            [
                cast("dict[str, object]", jsonio.loads(line, where="calls.jsonl"))
                for line in (tmp / "box" / "calls.jsonl").read_text().splitlines()
            ]
            if (tmp / "box" / "calls.jsonl").is_file()
            else []
        )
        reports = list((tmp / "root").rglob("*.md"))
        report = reports[0].read_text() if len(reports) == 1 else ""
        try:
            near = cast("_ReadQueries", skill_triggers.read_queries)()["wait-what"][1]
        except HarnessError as e:
            check(ok=False, label=f"--apply --skill wait-what: the query files cannot be read: {e}")
            return
        check(
            p.returncode == 0
            and [c["query"] for c in calls] == [near[0][0]]
            and "| wait-what | 0/0 | 0/1 | 0 | PASS |" in report
            and report.count(" | PASS |") == 1,
            f"--apply --skill wait-what runs only its query and reports only its row: exit {p.returncode},"
            f" {len(calls)} sessions, {p.stderr.strip()[-200:]!r}",
        )


def selftest() -> tuple[int, int]:
    """The parser, the verdict, the majority, the pass rule and the subcommand: (number of cases,
    number wrong)."""
    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  skill-triggers: {label}")

    harness = [sys.executable, str(REPO / "bin" / "harness"), "skill-triggers"]
    _parser_cases(check)
    _verdict_cases(check)
    _cli_cases(check, harness)
    _apply_cases(check)
    _launcher_cases(check, harness)
    return total, wrong
