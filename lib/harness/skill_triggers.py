"""The triggering test of the skills: does each skill load on the queries that should load it,
and stay unloaded on its near misses?

    harness skill-triggers [--skill <name> …] [--apply --model <alias>]

The queries are `tests/skill-triggers/<skill>.toml`, one file for each skill of `skills/`. A skill
that the model can invoke has `load`, 10 queries that should load it, and `near`, 5 entries of a
query that should not and the skill it belongs to (a skill name, or `none`). A skill with
`disable-model-invocation: true` has one `near` entry and no `load`. `--skill`, which can repeat,
limits the dry run and `--apply` to the query files of the skills it names.

The dry run prints the counts per skill and the number of sessions an `--apply` starts. `--apply`
runs each query as one `agentbox claude -p` session of 3 turns on the model it names, in the research
tree, without `Edit`, `Write`, `NotebookEdit`, `Agent` and `Bash`, and reads its `stream-json`
output: a query loads skill s when the first `Skill` call in the first 3 top-level assistant
messages names s. A query whose verdict fails its expectation runs twice more, and the majority of
the three counts. A session that errors or times out is UNKNOWN and runs once more; one that cannot
log in, or that `agentbox` refuses to start, ends the run with exit 2 and its message, and writes no
report.

A session has no earlier message and no open file, so a query should carry its object: a formula, a
line of code, a finding or a path. To "check this identity" alone, a session asks which identity and
loads no skill, and the rate then measures the query, not the description.

A skill passes with at least 8 of its 10 `load` queries loading it and at most 1 of its 5 `near`
queries loading it; a skill with model invocation off passes when its `near` query does not load
it. A skill whose verdict turns on an UNKNOWN query is UNKNOWN. `--apply` prints one row per
skill and the tokens and cost of the sessions, writes the table and every query's verdict to
$RESEARCH_ROOT/.scratch/skill-triggers/<date>-<model>.md, and exits 0 when every skill passes
and no session gave UNKNOWN twice, else 1; the row's unknown column counts those queries. Every session costs tokens, at the user's expense.
"""

import datetime
import itertools
import os
import pathlib
import subprocess
import tomllib
from collections.abc import Sequence
from typing import Any, cast

from . import REPO, HarnessError, changing, jsonio
from .frontmatter import parse_file
from .githooks import research_root
from .sources import curated_skills
from .worktree import stop

SKILLS = REPO / "skills"
QUERIES = REPO / "tests" / "skill-triggers"

LOAD, NEAR = 10, 5  # the counts of a skill that the model can invoke
LOAD_MIN, NEAR_MAX = 8, 1  # its pass rule
MESSAGES = 3  # the assistant messages that a Skill call counts in, and the session's --max-turns
TIMEOUT = 120  # seconds per session
UNKNOWN = "UNKNOWN"  # the verdict of a session that errors or times out
# The command of a session: the guard refuses the tool calls of a `claude` outside `agentbox`.
CLAUDE = ("agentbox", "claude")


def skill_names(directory: pathlib.Path = SKILLS) -> dict[str, bool]:
    """{name: whether the model can invoke it}, for each curated skill below `directory`."""
    return {
        name: parse_file(directory / name / "SKILL.md").meta.get("disable-model-invocation") is not True
        for name in curated_skills(directory)
    }


def read_queries(directory=QUERIES, skills_dir=SKILLS):
    """{skill: (its load queries, its near entries as (query, the skill it belongs to))}.

    Exits 2, naming the file, on a file for a skill not in `skills_dir`, a skill with no file,
    another count, a duplicate query in one file, an empty query, a query that starts with `/`,
    a `near` entry that names neither a skill nor `none`, or the file's own skill, and a file
    that cannot be read or is not TOML."""
    skills = skill_names(skills_dir)
    files = {path.stem: path for path in sorted(directory.glob("*.toml"))}
    for name, path in files.items():
        if name not in skills:
            raise HarnessError(f"{path}: no skill {name} in {skills_dir}")
    for name in skills:
        if name not in files:
            raise HarnessError(f"skill {name} has no query file {directory / (name + '.toml')}")
    queries = {}
    for name, path in files.items():
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            raise HarnessError(f"{path}: {e}") from None
        except OSError as e:
            raise HarnessError(f"cannot read {path}: {e.strerror}") from None
        load, near = data.get("load", []), data.get("near", [])
        if (
            not isinstance(load, list)
            or not isinstance(near, list)
            or not all(isinstance(e, dict) for e in near)
        ):
            raise HarnessError(f"{path}: `load` is not a list, or `near` is not a list of tables")
        near = [(e.get("query"), e.get("skill")) for e in near]
        want = (LOAD, NEAR) if skills[name] else (0, 1)
        if (len(load), len(near)) != want:
            raise HarnessError(
                f"{path}: {len(load)} load and {len(near)} near queries, not {want[0]} and {want[1]}"
            )
        seen = set()
        for query in load + [q for q, _ in near]:
            if not isinstance(query, str) or not query.strip():
                raise HarnessError(f"{path}: an empty query, or one that is not a string")
            if query.lstrip().startswith("/"):
                raise HarnessError(f"{path}: the query {query!r} starts with /")
            if query.strip() in seen:
                raise HarnessError(f"{path}: the query {query!r} twice")
            seen.add(query.strip())
        for query, skill in near:
            if not isinstance(skill, str) or (skill != "none" and skill not in skills):
                raise HarnessError(
                    f"{path}: the near query {query!r} names {skill!r}, neither a skill nor none"
                )
            if skill == name:
                raise HarnessError(f"{path}: the near query {query!r} names the file's own skill")
        queries[name] = (load, near)
    return queries


def verdict(stream: str) -> tuple[str | None, dict[str, Any] | None]:
    """(the skill that the first MESSAGES assistant messages of a `stream-json` output load, None,
    or UNKNOWN; the `result` event, or None).

    An assistant message is every top-level assistant event with one `message.id`, because Claude
    Code prints one event per content block; an event of a sub-agent, with a `parent_tool_use_id`,
    belongs to none. The skill is that of the first `Skill` call in the first MESSAGES messages, in
    the order of the stream. A stream with a line that is not JSON, with no `result` event, with an
    error result, or with no assistant message is UNKNOWN; a result of `error_max_turns` is the
    normal end of a session that called a tool."""
    try:
        events: list[dict[str, Any]] = [
            jsonio.loads(line, where="the stream") for line in stream.splitlines() if line.strip()
        ]
    except HarnessError:
        return UNKNOWN, None
    results = [e for e in events if e.get("type") == "result"]
    result = results[-1] if results else None
    if result is None or not (
        result.get("subtype") == "error_max_turns"
        or (result.get("subtype") == "success" and not result.get("is_error"))
    ):
        return UNKNOWN, result
    messages = [
        e.get("message")
        for e in events
        if e.get("type") == "assistant" and e.get("parent_tool_use_id") is None
    ]
    messages = [m if isinstance(m, dict) else {} for m in messages]
    if not messages:
        return UNKNOWN, result
    # The message of each event: its id, or the event's own index where it has no string id.
    ids = [m.get("id") if isinstance(m.get("id"), str) else ("event", i) for i, m in enumerate(messages)]
    first = list(dict.fromkeys(ids))[:MESSAGES]
    for message in [m for m, key in zip(messages, ids) if key in first]:
        content = message.get("content")
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Skill":
                given = cast("dict[str, object]", block).get("input")
                skill = cast("dict[str, object]", given).get("skill") if isinstance(given, dict) else None
                return (skill if isinstance(skill, str) else None), result
    return None, result


def decide(run, met):
    """(True when the query meets its expectation, False when not, or UNKNOWN; every verdict).

    `run()` gives one session's verdict, and `met(verdict)` whether it meets the expectation. A
    session that gives UNKNOWN runs once more. A verdict that fails runs twice more, and the
    majority of the three counts; with no majority, the outcome is UNKNOWN."""
    verdicts = []

    def once():
        for _ in range(2):
            verdicts.append(run())
            if verdicts[-1] != UNKNOWN:
                break
        return verdicts[-1]

    first = once()
    if first == UNKNOWN or met(first):
        return (UNKNOWN if first == UNKNOWN else True), verdicts
    votes = [first, once(), once()]
    good = sum(v != UNKNOWN and met(v) for v in votes)
    bad = sum(v != UNKNOWN and not met(v) for v in votes)
    return (True if good >= 2 else False if bad >= 2 else UNKNOWN), verdicts


def second_unknown(verdicts: Sequence[str | None]) -> bool:
    """Whether a session of `decide` gave UNKNOWN on its run and on its one re-run: two UNKNOWN
    in a row, since a session's first UNKNOWN is always followed by its re-run."""
    return any(a == b == UNKNOWN for a, b in itertools.pairwise(verdicts))


def skill_verdict(fires: object, loads: int, load_unknown: int, false_loads: int, near_unknown: int) -> str:
    """PASS, FAIL, or UNKNOWN when the UNKNOWN queries decide between the two."""
    need, allowed = (LOAD_MIN, NEAR_MAX) if fires else (0, 0)
    if loads >= need and false_loads + near_unknown <= allowed:
        return "PASS"
    if loads + load_unknown < need or false_loads > allowed:
        return "FAIL"
    return UNKNOWN


def login_error(result: dict[str, Any] | None) -> str | None:
    """The message of a session whose `result` event says that it could not log in, else None."""
    text = (result or {}).get("result")
    if isinstance(text, str) and (result or {}).get("is_error") and text.startswith("Failed to authenticate"):
        return " ".join(text.split())
    return None


def session(
    query: str, model: str, root: str | pathlib.Path, claude: Sequence[str], timeout: float
) -> tuple[str | None, dict[str, Any] | None]:
    """One `claude -p` session on `query`, started with the command `claude`: (its verdict, its
    `result` event or None). The query goes in on stdin, so a query that starts with `-` is no flag;
    `--output-format stream-json` under `-p` needs `--verbose`. The session has MESSAGES turns, and
    lacks `Edit`, `Write`, `NotebookEdit`, `Agent` and `Bash`, so it runs nothing in the research
    tree. A session that cannot log in, or that `agentbox` refuses to start, raises, because every
    later one fails in the same way. The session is a process group of its own, which a timeout or a
    Ctrl-C stops whole: `claude` is a child of the process that `agentbox` becomes, and `stop` sends
    SIGTERM first, on which the worktree broker of `agentbox` removes its files."""
    command = [
        *claude,
        "-p",
        "--verbose",
        "--output-format",
        "stream-json",
        "--max-turns",
        str(MESSAGES),
        "--disallowedTools",
        "Edit",
        "Write",
        "NotebookEdit",
        "Agent",
        "Bash",
        "--model",
        model,
    ]
    try:
        p = subprocess.Popen(
            command,
            cwd=root,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
    except OSError as e:
        raise HarnessError(f"cannot run {claude[0]}: {e.strerror}") from None
    try:
        out, err = p.communicate(query, timeout=timeout)
    except subprocess.TimeoutExpired:
        stop(p)
        return UNKNOWN, None
    except BaseException:
        stop(p)
        raise
    loaded, result = verdict(out)
    if message := login_error(result):
        raise HarnessError(f"the session cannot log in: {message}")
    last = err.strip().splitlines()[-1:]
    if result is None and p.returncode == 2 and last and last[0].startswith("agentbox: "):
        raise HarnessError(f"the session does not start: {last[0]}")
    return loaded, result


def cell(text):
    return str(text).replace("|", "\\|")


def apply(queries, skills, model, root, claude: Sequence[str] = CLAUDE, timeout: float = TIMEOUT):
    """Run every query, print the table and the totals, write the report; the exit status."""
    if not pathlib.Path(root).is_dir():
        raise HarnessError(f"the research root {root} is not a directory")
    totals = {"sessions": 0, "tokens": 0, "cost": 0.0}

    def run(query):
        loaded, result = session(query, model, root, claude, timeout)
        usage = (result or {}).get("usage") or {}
        totals["sessions"] += 1
        totals["tokens"] += sum(
            usage.get(k) or 0
            for k in (
                "input_tokens",
                "cache_creation_input_tokens",
                "cache_read_input_tokens",
                "output_tokens",
            )
        )
        totals["cost"] += (result or {}).get("total_cost_usd") or 0
        return loaded

    rows, records = [], []
    for name, (load, near) in queries.items():
        outcomes = {"load": [], "near": []}
        others = set()
        for kind, entries in (("load", [(q, name) for q in load]), ("near", near)):
            met = (lambda v: v == name) if kind == "load" else (lambda v: v != name)
            for query, belongs in entries:
                outcome, verdicts = decide(lambda: run(query), met)
                outcomes[kind].append(outcome)
                others |= {v for v in verdicts if v not in (None, UNKNOWN, name)}
                records.append((name, kind, query, belongs, verdicts, outcome))
                print(
                    f"  {name:<20} {kind:<4} {'met' if outcome is True else 'FAILED' if outcome is False else UNKNOWN:<7}"
                    f" {query!r} -> {verdicts}",
                    flush=True,
                )
        loads, false_loads = outcomes["load"].count(True), outcomes["near"].count(False)
        unknown = [outcomes[k].count(UNKNOWN) for k in ("load", "near")]
        # The unknown column counts the queries with a second UNKNOWN, also where a majority of
        # the other runs decides the query.
        twice = sum(second_unknown(r[4]) for r in records if r[0] == name)
        rows.append(
            (
                name,
                f"{loads}/{len(load)}",
                f"{false_loads}/{len(near)}",
                twice,
                skill_verdict(skills[name], loads, unknown[0], false_loads, unknown[1]),
                ", ".join(sorted(others)),
            )
        )

    header = ("skill", "loads", "false loads", "unknown", "verdict", "loaded instead")
    print()
    for row in [header] + rows:
        print(f"{row[0]:<22} {row[1]:<7} {row[2]:<12} {row[3]!s:<8} {row[4]:<8} {row[5]}")
    summary = f"{totals['sessions']} sessions, {totals['tokens']} tokens, ${totals['cost']:.4f}"
    print("\n" + summary)

    try:
        version = (
            subprocess.run(
                [*claude, "--version"],
                capture_output=True,
                text=True,
                stdin=subprocess.DEVNULL,
                timeout=30,
                check=False,
            ).stdout.strip()
            or "unknown"
        )
    except OSError, subprocess.TimeoutExpired:
        version = "unknown"
    today = datetime.date.today().isoformat()
    report = pathlib.Path(root) / ".scratch" / "skill-triggers" / f"{today}-{model.replace(os.sep, '-')}.md"
    lines = [
        f"# Skill triggers, {today}, model {model}",
        "",
        f"Claude Code {version}; {summary}.",
        "",
        "| " + " | ".join(header) + " |",
        "|" + ":--|" * len(header),
    ]
    lines += ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]
    lines += [
        "",
        "## Queries",
        "",
        "| skill | kind | query | belongs to | verdicts | outcome |",
        "|" + ":--|" * 6,
    ]
    lines += [
        f"| {name} | {kind} | {cell(query)} | {belongs} | {', '.join(str(v) for v in verdicts)} | "
        f"{'met' if outcome is True else 'failed' if outcome is False else UNKNOWN} |"
        for name, kind, query, belongs, verdicts, outcome in records
    ]
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n")
    print(f"report:  {report}")
    every = all(row[4] == "PASS" for row in rows) and not any(second_unknown(r[4]) for r in records)
    return 0 if every else 1


def cmd_skill_triggers(args):
    if args.apply and not args.model:
        raise HarnessError("--apply needs --model <alias>; there is no default model")
    queries, skills = read_queries(), skill_names()
    if args.skill:
        for name in args.skill:
            if name not in queries:
                raise HarnessError(f"--skill {name}: no query file {QUERIES / (name + '.toml')}")
        queries = {name: entries for name, entries in queries.items() if name in args.skill}
    if args.apply:
        return apply(queries, skills, args.model, research_root())
    print(f"{'skill':<22} {'load':>4} {'near':>4}  model invocation")
    for name, (load, near) in queries.items():
        print(f"{name:<22} {len(load):>4} {len(near):>4}  {'on' if skills[name] else 'off'}")
    sessions = sum(len(load) + len(near) for load, near in queries.values())
    print(
        f"\n--apply starts {sessions} session{'' if sessions == 1 else 's'}, one per query, and more: a query that fails its"
        f" expectation runs twice more, and a session that gives UNKNOWN once more."
    )
    return 1


def register(sub):
    p = changing(
        sub.add_parser(
            "skill-triggers",
            help="test whether each skill loads on its queries, with agentbox claude -p",
            description="Test whether each skill loads on the queries of "
            "tests/skill-triggers/<skill>.toml. Without --apply it prints the counts "
            "per skill and the number of sessions, and exits 1; --apply --model ALIAS "
            "runs one `agentbox claude -p` session per query, at the user's cost, and writes "
            "the report below .scratch/skill-triggers/ of the research tree.",
        ),
        help="run the sessions and write the report; without it, print the counts",
    )
    p.add_argument("--model", metavar="ALIAS", help="the model of the sessions; --apply needs it")
    p.add_argument(
        "--skill", metavar="NAME", action="append", help="only the query file of this skill; can repeat"
    )
    p.set_defaults(run=cmd_skill_triggers)
