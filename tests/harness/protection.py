"""The cases of `harness.protection`: `ruleset_problem`, `targets`, `workflow_checks`, the
contexts of the canonical `CI.yml`, `github_token`, `cmd_ci_protection`, `resolve`, and the
message of `protect` for a refused write."""

import argparse
import contextlib
import io
import json
import os
import pathlib
import tempfile
import tomllib
import types
from collections.abc import Callable
from typing import Any, cast
from unittest import mock

from harness import REPO, HarnessError, githooks, githooks_cases, jsonio, protection
from harness.protection import (
    HARNESS_CHECKS,
    MAX_MATRIX_ROWS,
    MERGE_QUEUE_PARAMETERS,
    NOT_ACCESSIBLE,
    PULL_REQUESTS,
    REQUIRED_CHECKS,
    RUNNER,
    SEALED_GITHUB,
    ExpansionBudget,
    GhError,
    apply_ruleset,
    cmd_ci_protection,
    gh,
    github_token,
    plan_classic,
    plan_ruleset,
    protect,
    required_checks,
    resolve,
    ruleset_for,
    ruleset_problem,
    runs_on_every_merge_group,
    sealed,
    targets,
    workflow_checks,
)


def as_read(checks: list[str], *, merge_queue: bool = True) -> dict[str, Any]:
    """The ruleset that requires `checks`, as GitHub returns it to its admin."""
    return jsonio.loads(json.dumps(ruleset_for(checks, merge_queue=merge_queue)), where="ruleset") | {
        "current_user_can_bypass": "always"
    }


def ruleset_cases() -> tuple[int, int]:
    """`ruleset_problem`: the ruleset as GitHub returns it, one break of each check, and the
    ruleset of each list judged against the other list."""
    good = as_read(REQUIRED_CHECKS)

    def broken(change: Callable[[dict[str, Any]], object], base: dict[str, Any] = good) -> dict[str, Any]:
        r = jsonio.loads(json.dumps(base), where="ruleset")
        change(r)
        return r

    cases: list[tuple[dict[str, Any], list[str], bool, str | None]] = [
        (good, REQUIRED_CHECKS, True, None),
        (
            broken(lambda r: r.update(enforcement="disabled")),
            REQUIRED_CHECKS,
            True,
            "enforcement is disabled",
        ),
        (
            broken(lambda r: r["conditions"]["ref_name"].update(include=[])),
            REQUIRED_CHECKS,
            True,
            "branch list is []",
        ),
        (
            broken(lambda r: r.update(current_user_can_bypass="never")),
            REQUIRED_CHECKS,
            True,
            "admin bypass is never",
        ),
        (
            broken(lambda r: r["rules"].pop(1)),
            REQUIRED_CHECKS,
            True,
            "deletion or force-push is not blocked",
        ),
        (
            broken(lambda r: r["rules"].pop(3)),
            REQUIRED_CHECKS,
            True,
            "an unresolved review thread does not block the merge",
        ),
        (
            broken(lambda r: r["rules"][3]["parameters"].update(required_review_thread_resolution=False)),
            REQUIRED_CHECKS,
            True,
            "an unresolved review thread does not block the merge",
        ),
        (
            broken(lambda r: r["rules"].append(r["rules"][3])),
            REQUIRED_CHECKS,
            True,
            "an unresolved review thread does not block the merge",
        ),
        (
            broken(lambda r: r["rules"][3]["parameters"].update(required_approving_review_count=1)),
            REQUIRED_CHECKS,
            True,
            "a merge needs an approving review",
        ),
        (
            broken(lambda r: r["rules"][2]["parameters"].update(strict_required_status_checks_policy=False)),
            REQUIRED_CHECKS,
            True,
            "required checks missing or not strict",
        ),
        (
            broken(lambda r: r["rules"][2]["parameters"]["required_status_checks"].pop()),
            REQUIRED_CHECKS,
            True,
            "required checks differ",
        ),
        (as_read(HARNESS_CHECKS), HARNESS_CHECKS, True, None),
        (as_read(HARNESS_CHECKS, merge_queue=False), HARNESS_CHECKS, False, None),
        (as_read(HARNESS_CHECKS), REQUIRED_CHECKS, True, "required checks differ"),
        (as_read(REQUIRED_CHECKS), HARNESS_CHECKS, True, "required checks differ"),
        (
            broken(
                lambda r: r["rules"][2]["parameters"]["required_status_checks"].pop(), as_read(HARNESS_CHECKS)
            ),
            HARNESS_CHECKS,
            True,
            "required checks differ",
        ),
        (as_read(REQUIRED_CHECKS, merge_queue=False), REQUIRED_CHECKS, True, "merge queue rule missing"),
        (broken(lambda r: r["rules"].pop(4)), REQUIRED_CHECKS, True, "merge queue rule missing"),
        (
            broken(lambda r: r["rules"].append(r["rules"][4])),
            REQUIRED_CHECKS,
            True,
            "more than one merge queue rule",
        ),
        (
            broken(lambda r: r["rules"][4].update(parameters=None)),
            REQUIRED_CHECKS,
            True,
            "merge queue parameters differ",
        ),
        (
            broken(lambda r: r["rules"][4].pop("parameters")),
            REQUIRED_CHECKS,
            True,
            "merge queue parameters differ",
        ),
        (
            broken(lambda r: r["rules"][4].update(parameters=[])),
            REQUIRED_CHECKS,
            True,
            "merge queue parameters differ",
        ),
        (
            broken(lambda r: r["rules"][4]["parameters"].update(only_merge_non_invalidated_entries=True)),
            REQUIRED_CHECKS,
            True,
            None,
        ),
        (as_read(HARNESS_CHECKS, merge_queue=True), HARNESS_CHECKS, False, "unexpected merge queue rule"),
        (as_read(REQUIRED_CHECKS, merge_queue=True), REQUIRED_CHECKS, False, "unexpected merge queue rule"),
    ]
    bad_queue_params: dict[str, object] = {
        "merge_method": "SQUASH",
        "grouping_strategy": "HEADGREEN",
        "max_entries_to_build": 3,
        "min_entries_to_merge": 2,
        "max_entries_to_merge": 3,
        "check_response_timeout_minutes": 60,
        "min_entries_to_merge_wait_minutes": 5,
    }
    for key, bad_value in bad_queue_params.items():
        cases.append(
            (
                broken(lambda r, k=key, v=bad_value: r["rules"][4]["parameters"].update({k: v})),
                REQUIRED_CHECKS,
                True,
                "merge queue parameters differ",
            )
        )
    for key, bad_bool in (("min_entries_to_merge", True), ("min_entries_to_merge_wait_minutes", False)):
        cases.append(
            (
                broken(lambda r, k=key, v=bad_bool: r["rules"][4]["parameters"].update({k: v})),
                REQUIRED_CHECKS,
                True,
                "merge queue parameters differ",
            )
        )
    wrong = 0
    for ruleset, checks, mq, expected in cases:
        got = ruleset_problem(ruleset, checks, merge_queue=mq)
        wrong += got != expected
        against = "HARNESS_CHECKS" if checks is HARNESS_CHECKS else "REQUIRED_CHECKS"
        print(f"{'ok ' if got == expected else 'BAD'}  ruleset against {against} (mq={mq}) -> {got!r}")
    want_mq = {
        "type": "merge_queue",
        "parameters": {
            "merge_method": "MERGE",
            "grouping_strategy": "ALLGREEN",
            "max_entries_to_build": 5,
            "min_entries_to_merge": 1,
            "max_entries_to_merge": 5,
            "check_response_timeout_minutes": 250,
            "min_entries_to_merge_wait_minutes": 0,
        },
    }
    default_mq = ruleset_for(REQUIRED_CHECKS)["rules"]
    with_mq = ruleset_for(REQUIRED_CHECKS, merge_queue=True)["rules"]
    without_mq = ruleset_for(HARNESS_CHECKS, merge_queue=False)["rules"]
    shapes = [
        (
            "ruleset_for defaults to merge_queue=True",
            len(default_mq) == 5 and default_mq[4] == want_mq,
        ),
        (
            "ruleset_for(merge_queue=True) appends merge_queue at index 4",
            len(with_mq) == 5 and with_mq[4] == want_mq,
        ),
        (
            "ruleset_for(merge_queue=False) omits merge_queue",
            len(without_mq) == 4 and all(r.get("type") != "merge_queue" for r in without_mq),
        ),
        (
            "ruleset_problem defaults to merge_queue=True",
            ruleset_problem(good, REQUIRED_CHECKS) is None
            and ruleset_problem(as_read(REQUIRED_CHECKS, merge_queue=False), REQUIRED_CHECKS)
            == "merge queue rule missing",
        ),
    ]
    for label, ok in shapes:
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  {label}")
    return len(cases) + len(shapes), wrong


def scratch_root(root: pathlib.Path) -> None:
    """A research root with the packages A (a CI.yml) and B (none) and the experiment C (a
    CI.yml), each a directory with a `.git`, as `repositories()` reads it."""
    for group, name, ci in (("Packages", "A", True), ("Packages", "B", False), ("Experiments", "C", True)):
        repo = root / group / name
        (repo / ".git").mkdir(parents=True)
        if ci:
            (repo / ".github" / "workflows").mkdir(parents=True)
            (repo / ".github" / "workflows" / "CI.yml").write_text("name: CI\n")


# The required checks of a repository whose test/ci-groups.toml lists `core` and `long`.
GROUPED_CHECKS = [
    "Julia min - ubuntu-latest - default - core",
    "Julia min - ubuntu-latest - default - long",
    "Julia 1 - ubuntu-latest - default - core",
    "Julia 1 - ubuntu-latest - default - long",
    "Doctests - ubuntu-latest",
]

# The required checks of a repository whose test/ci-groups.toml lists `core`, `slow` and `long`,
# with `once = ["long"]`: `long` on Ubuntu with `1` alone.
ONCE_CHECKS = [
    "Julia min - ubuntu-latest - default - core",
    "Julia min - ubuntu-latest - default - slow",
    "Julia 1 - ubuntu-latest - default - core",
    "Julia 1 - ubuntu-latest - default - slow",
    "Julia 1 - ubuntu-latest - default - long",
    "Doctests - ubuntu-latest",
]


def _merge_group_workflow_cases(
    workflows: pathlib.Path,
    read: Callable[[str], list[str] | str],
    check: Callable[..., None],
) -> int:
    """Extra-workflow `merge_group` trigger and job `if:` cases for `target_cases`."""
    job = "jobs:\n  m:\n    name: Extra\n"
    expected_ok = [*GROUPED_CHECKS, "Extra"]
    accepted = (
        (
            "a list trigger with pull_request and merge_group",
            "ListOk.yml",
            "on: [pull_request, merge_group]\n",
        ),
        (
            "a quoted on key with pull_request and merge_group",
            "QuotedOn.yml",
            '"on": [pull_request, merge_group]\n',
        ),
        ("merge_group: null", "MgNull.yml", "on:\n  pull_request:\n  merge_group: null\n"),
        ("merge_group: {}", "MgEmpty.yml", "on:\n  pull_request:\n  merge_group: {}\n"),
        (
            "merge_group with types: [checks_requested]",
            "MgTypes.yml",
            "on:\n  pull_request:\n  merge_group:\n    types: [checks_requested]\n",
        ),
    )
    for label, name, header in accepted:
        (workflows / name).write_text(header + job)
        check(
            f"required_checks: extra workflow with {label} is accepted",
            read(f'groups = ["core", "long"]\nworkflows = ["{name}"]\n'),
            expected_ok,
        )
    refused = (
        ("missing merge_group", "NoMg.yml", "on:\n  pull_request:\n"),
        ("a list trigger without merge_group", "ListNoMg.yml", "on: [pull_request]\n"),
        ("a string trigger pull_request", "StrPr.yml", "on: pull_request\n"),
        ("a string trigger naming both events", "StrBoth.yml", 'on: "pull_request merge_group"\n'),
        (
            "merge_group with branches filter",
            "MgBranches.yml",
            "on:\n  pull_request:\n  merge_group:\n    branches: [main]\n",
        ),
        (
            "merge_group with types and unknown key branches",
            "MgTypesBranches.yml",
            "on:\n  pull_request:\n  merge_group:\n    types: [checks_requested]\n    branches: [main]\n",
        ),
        (
            "merge_group with types omitting checks_requested",
            "MgOtherType.yml",
            "on:\n  pull_request:\n  merge_group:\n    types: [other]\n",
        ),
        (
            "merge_group with non-list types",
            "MgStrType.yml",
            'on:\n  pull_request:\n  merge_group:\n    types: "checks_requested"\n',
        ),
        (
            "merge_group with non-mapping value",
            "MgInvalid.yml",
            "on:\n  pull_request:\n  merge_group: invalid\n",
        ),
    )
    for label, name, header in refused:
        (workflows / name).write_text(header + job)
        check(
            f"required_checks: extra workflow with {label} is refused",
            read(f'groups = ["core", "long"]\nworkflows = ["{name}"]\n'),
            f"`workflows` names {name}, which does not run on every merge group",
        )
    mg_str = workflows / "StrMg.yml"
    mg_str.write_text("on: merge_group\n" + job)
    check(
        "runs_on_every_merge_group: bare string trigger merge_group is refused",
        runs_on_every_merge_group(mg_str),
        expected=False,
    )
    pr_job = workflows / "PrJob.yml"
    pr_job.write_text(
        f"on:\n  pull_request:\n  merge_group:\njobs:\n  m:\n    name: Extra\n    if: {PULL_REQUESTS}\n"
    )
    check(
        "required_checks: extra workflow with pull_request-only job is refused",
        read('groups = ["core", "long"]\nworkflows = ["PrJob.yml"]\n'),
        f"{pr_job}: job m: `if: {PULL_REQUESTS}` does not run on merge_group",
    )
    return len(accepted) + len(refused) + 2


def target_cases() -> tuple[int, int]:
    """`targets()` on a scratch research root: the repositories with a CI.yml, each with the list
    of its group file or REQUIRED_CHECKS, then the Harness; `required_checks` on group files with
    `workflows`, `split` and `once`; and `required_checks` on group files that CI.yml's `groups`
    job refuses."""
    wrong = 0

    def check(label: str, got: object, expected: object) -> None:
        nonlocal wrong
        ok = got == expected
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  {label}")
        if not ok:
            print(f"     got {got!r}")

    with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"RESEARCH_ROOT": tmp}):
        root = pathlib.Path(tmp)
        scratch_root(root)
        got = [(repo.name if repo != REPO else "REPO", checks) for repo, checks in targets()]
        check(
            "targets: A and C with REQUIRED_CHECKS, then REPO last with HARNESS_CHECKS",
            got,
            [("A", REQUIRED_CHECKS), ("C", REQUIRED_CHECKS), ("REPO", HARNESS_CHECKS)],
        )
        (root / "Packages" / "A" / "test").mkdir()
        groups = root / "Packages" / "A" / "test" / "ci-groups.toml"
        groups.write_text('# The groups.\ngroups = ["core", "long"]\n')
        got = [(repo.name if repo != REPO else "REPO", checks) for repo, checks in targets()]
        check(
            "targets: A with the checks of its group file, C with REQUIRED_CHECKS",
            got,
            [("A", GROUPED_CHECKS), ("C", REQUIRED_CHECKS), ("REPO", HARNESS_CHECKS)],
        )
        refused = {
            "a list that is empty": "groups = []\n",
            "a group twice": 'groups = ["core", "core"]\n',
            "a name with an upper-case letter": 'groups = ["core", "Long"]\n',
            "a name that is not text": 'groups = ["core", 3]\n',
            "a text in place of a list": 'groups = "core"\n',
            "no `groups`": 'group = ["core"]\n',
            "a file that is not TOML": "groups = [\n",
            "a text in place of a list beside a once": 'groups = "core"\nonce = ["long"]\n',
        }

        def read(text: str) -> list[str] | str:
            """`required_checks` of A with the group file `text`, or the text of its refusal after
            the path of the file."""
            groups.write_text(text)
            try:
                return required_checks(root / "Packages" / "A")
            except HarnessError as e:
                return str(e).removeprefix(f"{groups}: ")

        for label, text in refused.items():
            got = read(text)
            got = got.split(":")[0] if isinstance(got, str) else got
            expected = (
                "not valid TOML"
                if label == "a file that is not TOML"
                else ("`groups` is not a list of distinct group names")
            )
            check(f"required_checks: a group file with {label} is refused", got, expected)
        # `workflows` adds the checks of an extra workflow, as workflow_checks reads them
        workflows = root / "Packages" / "A" / ".github" / "workflows"
        (workflows / "Push.yml").write_text("on:\n  push:\njobs:\n  p:\n    runs-on: x\n")
        (workflows / "Paths.yml").write_text(
            "on:\n  pull_request:\n    paths: ['src/**']\njobs:\n  p:\n    runs-on: x\n"
        )
        (workflows / "Metal.yml").write_text(
            "on:\n"
            "  pull_request:\n"
            "  merge_group:\n"
            "jobs:\n"
            "  metal:\n"
            "    name: Metal - Julia ${{ matrix.version }} - ${{ matrix.os }}\n"
            "    strategy:\n"
            "      matrix:\n"
            "        version: ['min', '1']\n"
            "        os: [macos-15]\n"
        )
        groups.write_text('groups = ["core", "long"]\nworkflows = ["Metal.yml"]\n')
        with mock.patch.object(tomllib, "loads", wraps=tomllib.loads) as loads:
            got = required_checks(root / "Packages" / "A")
        check(
            "required_checks: `workflows` adds the jobs of Metal.yml",
            got,
            [*GROUPED_CHECKS, "Metal - Julia 1 - macos-15", "Metal - Julia min - macos-15"],
        )
        check("required_checks: reads the group file once", loads.call_count, 1)
        bad_workflows = {
            "a workflow that does not exist": ('["Other.yml"]', "`workflows` names Other.yml, not in"),
            "a workflow of pushes only": (
                '["Push.yml"]',
                "`workflows` names Push.yml, which does not run on every pull request",
            ),
            "a workflow with a path filter": (
                '["Paths.yml"]',
                "`workflows` names Paths.yml, which does not run on every pull request",
            ),
            "the installed CI.yml": ('["CI.yml"]', "`workflows` is not a list of distinct workflow"),
            "the installed CI.yml in lower case": (
                '["ci.yml"]',
                "`workflows` is not a list of distinct workflow",
            ),
            "a workflow twice": (
                '["Metal.yml", "Metal.yml"]',
                "`workflows` is not a list of distinct workflow",
            ),
            "a text in place of a list": ('"Metal.yml"', "`workflows` is not a list of distinct workflow"),
        }
        for label, (value, expected) in bad_workflows.items():
            got = read(f'groups = ["core", "long"]\nworkflows = {value}\n')
            check(
                f"required_checks: a group file with {label} in `workflows` is refused",
                got[: len(expected)] if isinstance(got, str) else got,
                expected,
            )
        mg_total = _merge_group_workflow_cases(workflows, read, check)
        # `split` and `once`, which the rows of a pull request follow, and the values of them that
        # CI.yml's `groups` job refuses, each refused with the job's text
        three = githooks_cases.THREE_GROUPS
        plans: list[tuple[str, str, list[str] | str]] = [
            ("split = true", 'groups = ["core", "long"]\nsplit = true\n', GROUPED_CHECKS),
            ("once = []", 'groups = ["core", "long"]\nonce = []\n', GROUPED_CHECKS),
            ('once = ["long"]', three + 'once = ["long"]\n', ONCE_CHECKS),
            ("split = false", three + "split = false\n", REQUIRED_CHECKS),
            (
                'split = false and once = ["slow", "long"]',
                three + 'split = false\nonce = ["slow", "long"]\n',
                REQUIRED_CHECKS,
            ),
            *((f"{label}, refused", text, refusal) for label, text, refusal in githooks_cases.REFUSED_PLANS),
            (
                'once = ["core"] beside a workflow twice, refused with the text of `once`',
                three + 'once = ["core"]\nworkflows = ["Metal.yml", "Metal.yml"]\n',
                githooks_cases.ONCE_REFUSAL,
            ),
        ]
        for label, text, expected in plans:
            check(f"required_checks: a group file with {label}", read(text), expected)
    return 4 + len(refused) + len(bad_workflows) + mg_total + len(plans), wrong


def workflow_cases() -> tuple[int, int]:
    """`workflow_checks` on the Harness's own test.yml and on small workflows, one rule each."""
    own = REPO / ".github" / "workflows" / "test.yml"
    matrix = "    strategy:\n      matrix:\n"
    cases: list[tuple[str, str | None, list[str] | str]] = [
        ("the Harness's test.yml gives HARNESS_CHECKS", None, sorted(HARNESS_CHECKS)),
        (
            "test.yml with `ruff and basedpyright` renamed differs",
            own.read_text().replace("name: ruff and basedpyright", "name: ruff and pyright"),
            sorted([*(c for c in HARNESS_CHECKS if c != "ruff and basedpyright"), "ruff and pyright"]),
        ),
        ("a job without a name reports its ID", "jobs:\n  lint:\n    runs-on: x\n", ["lint"]),
        (
            "a job of pull requests only is required",
            "jobs:\n  c:\n    name: fragment\n    if: github.event_name == 'pull_request'\n",
            ["fragment"],
        ),
        (
            "a job with another `if:` is refused with its ID",
            "jobs:\n  c:\n    if: github.event_name == 'push'\n",
            "job c: `if: github.event_name == 'push'` is not a condition that this list reads",
        ),
        (
            "a job with continue-on-error true is a warning",
            "jobs:\n  a:\n    runs-on: x\n  b:\n    continue-on-error: true\n",
            ["a"],
        ),
        (
            "a job with continue-on-error false is required",
            "jobs:\n  b:\n    continue-on-error: false\n",
            ["b"],
        ),
        (
            "a matrix name is expanded for each value",
            "jobs:\n  t:\n    name: T ${{ matrix.v }} - ${{ matrix.os }}\n"
            + matrix
            + "        v: ['1', '2']\n        os: [u]\n",
            ["T 1 - u", "T 2 - u"],
        ),
        (
            "a full matrix accepts an include that only updates existing rows",
            "jobs:\n  t:\n    name: T ${{ matrix.v }}\n"
            + matrix
            + f"        v: {[1] * MAX_MATRIX_ROWS}\n        include: [{{v: 1}}]\n",
            ["T 1"],
        ),
        (
            "the base matrix limit applies before deduplicating check names",
            "jobs:\n  t:\n    name: T ${{ matrix.v }}\n"
            + matrix
            + f"        v: {[1] * (MAX_MATRIX_ROWS + 1)}\n",
            f"job t: the matrix exceeds {MAX_MATRIX_ROWS} rows",
        ),
        (
            "an unmatched include cannot add a row to a full matrix",
            "jobs:\n  t:\n    name: T ${{ matrix.v }}\n"
            + matrix
            + f"        v: {[1] * MAX_MATRIX_ROWS}\n        include: [{{v: 2}}]\n",
            f"job t: the matrix exceeds {MAX_MATRIX_ROWS} rows",
        ),
        (
            "an include that matches no combination adds one, and its warn makes it a warning",
            "jobs:\n  t:\n    name: T ${{ matrix.v }}\n    continue-on-error: ${{ matrix.warn }}\n"
            + matrix
            + "        v: ['1']\n        warn: [false]\n        include:\n          - v: '2'\n"
            + "            warn: true\n          - v: '3'\n            warn: false\n",
            ["T 1", "T 3"],
        ),
        (
            "an include that matches a combination extends it",
            "jobs:\n  t:\n    name: T ${{ matrix.v }}\n    continue-on-error: ${{ matrix.warn }}\n"
            + matrix
            + "        v: ['1', '2']\n        include:\n          - v: '1'\n            warn: true\n"
            + "          - v: '2'\n            warn: false\n",
            ["T 2"],
        ),
        (
            "a matrix of include entries only has one combination each",
            "jobs:\n  t:\n    name: T ${{ matrix.v }}\n"
            + matrix
            + "        include:\n          - v: a\n          - v: b\n",
            ["T a", "T b"],
        ),
        (
            "a boolean and a number of the matrix read as GitHub writes them",
            "jobs:\n  t:\n    name: T ${{ matrix.f }} ${{ matrix.n }}\n"
            + matrix
            + "        f: [true]\n        n: [3]\n",
            ["T true 3"],
        ),
        (
            "a matrix job whose name names no matrix value is refused",
            "jobs:\n  t:\n    name: T\n" + matrix + "        v: ['1']\n",
            "job t: a matrix job whose name names no matrix value",
        ),
        (
            "a name that names a value outside the combination is refused",
            "jobs:\n  t:\n    name: T ${{ matrix.w }}\n" + matrix + "        v: ['1']\n",
            "job t: matrix.w is not a key of the combination {'v': '1'}",
        ),
        (
            "a name with another expression is refused",
            "jobs:\n  t:\n    name: T ${{ github.ref }}\n",
            "job t: the name 'T ${{ github.ref }}' holds an expression that this list does not read",
        ),
        (
            "a matrix of an expression is refused",
            "jobs:\n  t:\n    name: T ${{ matrix.v }}\n    strategy:\n      matrix: ${{ fromJSON(x) }}\n",
            "job t: the matrix is not a table of lists",
        ),
        (
            "a matrix with exclude is refused",
            "jobs:\n  t:\n    name: T ${{ matrix.v }}\n"
            + matrix
            + "        v: ['1']\n        exclude:\n          - v: '1'\n",
            "job t: the matrix is not a table of lists",
        ),
        (
            "continue-on-error of another expression is refused",
            "jobs:\n  t:\n    continue-on-error: ${{ github.x }}\n",
            "job t: continue-on-error '${{ github.x }}' is not true, false or one matrix value",
        ),
        (
            "continue-on-error on a matrix value that is not a boolean is refused",
            "jobs:\n  t:\n    name: T ${{ matrix.v }}\n    continue-on-error: ${{ matrix.v }}\n"
            + matrix
            + "        v: ['1']\n",
            "job t: continue-on-error '${{ matrix.v }}' is not true, false or one matrix value",
        ),
        (
            "a matrix whose list is a single value is refused",
            "jobs:\n  t:\n    name: T ${{ matrix.v }}\n" + matrix + "        v: '1'\n",
            "job t: the matrix is not a table of lists",
        ),
        (
            "a matrix with a key that is not text is refused",
            "jobs:\n  t:\n    name: T ${{ matrix.v }}\n" + matrix + "        v: ['1']\n        2: ['3']\n",
            "job t: the matrix is not a table of lists",
        ),
        (
            "a matrix whose include is not a list is refused",
            "jobs:\n  t:\n    name: T ${{ matrix.v }}\n" + matrix + "        v: ['1']\n        include: x\n",
            "job t: the matrix is not a table of lists",
        ),
        (
            "an include that matches a combination adds none of its own",
            "jobs:\n  t:\n    name: T ${{ matrix.v }} ${{ matrix.os }}\n"
            + matrix
            + "        v: ['1']\n        os: [a]\n"
            + "        include:\n          - os: a\n            extra: e\n",
            ["T 1 a"],
        ),
        (
            "a matrix value that is a list is refused",
            "jobs:\n  t:\n    name: T ${{ matrix.v }}\n" + matrix + "        v: [[1, 2]]\n",
            "job t: the matrix value [1, 2] is not text, a number or a boolean",
        ),
        ("a job that is not a table is refused", "jobs:\n  a: 3\n", "job a: the job is not a table"),
        (
            "a job whose name is not text is refused",
            "jobs:\n  t:\n    name: 3\n",
            "job t: the name 3 is not text",
        ),
        ("a workflow with no jobs is refused", "on: push\n", "no jobs"),
        ("a workflow with an empty table of jobs is refused", "jobs: {}\n", "no jobs"),
        ("a workflow that is not a table is refused", "- a\n", "no jobs"),
        (
            "a workflow that is not YAML is refused",
            "jobs: [\n",
            "not valid YAML at line 2: expected the node content, but found '<stream end>'",
        ),
        (
            "a workflow with a character that YAML refuses is refused",
            "jobs: \x01\n",
            "not valid YAML: unacceptable character #x0001: special characters are not allowed",
        ),
    ]
    wrong = 0
    with tempfile.TemporaryDirectory() as tmp:
        for label, text, expected in cases:
            path = own
            if text is not None:
                path = pathlib.Path(tmp) / "w.yml"
                path.write_text(text)
            try:
                got: list[str] | str = workflow_checks(path)
            except HarnessError as e:
                got = str(e).removeprefix(f"{path}: ")
            ok = got == expected
            wrong += not ok
            print(f"{'ok ' if ok else 'BAD'}  workflow: {label}")
            if not ok:
                print(f"     got {got!r}")
        mg_cases: list[tuple[str, str, list[str] | str]] = [
            (
                "merge_group=True accepts an unconditional job",
                "jobs:\n  lint:\n    runs-on: x\n",
                ["lint"],
            ),
            (
                "merge_group=True refuses a pull_request-only job",
                f"jobs:\n  c:\n    name: fragment\n    if: {PULL_REQUESTS}\n",
                f"job c: `if: {PULL_REQUESTS}` does not run on merge_group",
            ),
            (
                "merge_group=True keeps the generic refusal for another `if:`",
                "jobs:\n  c:\n    if: github.event_name == 'push'\n",
                "job c: `if: github.event_name == 'push'` is not a condition that this list reads",
            ),
        ]
        for label, text, expected in mg_cases:
            path = pathlib.Path(tmp) / "mg.yml"
            path.write_text(text)
            try:
                got = workflow_checks(path, merge_group=True)
            except HarnessError as e:
                got = str(e).removeprefix(f"{path}: ")
            ok = got == expected
            wrong += not ok
            print(f"{'ok ' if ok else 'BAD'}  workflow: {label}")
            if not ok:
                print(f"     got {got!r}")
    return len(cases) + len(mg_cases), wrong


# The term of CI.yml's job names that adds ` - <group>` for a group that is not empty.
GROUP_TERM = "${{ matrix.group && format(' - {0}', matrix.group) || '' }}"

# The checks of CI.yml that no ruleset requires: the `groups` job and the `static` job.
UNREQUIRED = ["Static checks", "Test groups"]

# The checks of `test-other` on a pull request or a merge group, which no ruleset requires either.
OPTIONAL = ["Julia 1 - macOS-latest - default", "Julia 1 - windows-latest - default"]


def optional(*groups: str) -> list[str]:
    """OPTIONAL once per group of `groups`."""
    return [f"{c} - {g}" for c in OPTIONAL for g in groups]


def expansion_budget_cases() -> tuple[int, int]:
    """Each job fits alone, but their combined work (including an overlay) exceeds the budget."""
    job = """
    name: T ${{ matrix.v }}
    strategy:
      matrix:
        v: [1, 2]
        include: [{v: 1, extra: true}]
"""
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "budget.yml"
        path.write_text(f"jobs:\n  a:{job}  b:{job}")
        try:
            workflow_checks(path, budget=ExpansionBudget(31))
        except HarnessError as e:
            ok = str(e) == f"{path}: job b: workflow matrix expansion exceeds the shared work budget"
        else:
            ok = False
    print(f"{'ok ' if ok else 'BAD'}  workflow: jobs share a budget that counts include work")
    return 1, int(not ok)


def template_cases() -> tuple[int, int]:
    """`workflow_checks` on the canonical CI.yml: refused as it is, because its matrices read the
    outputs of the `groups` job; and with the rows that the script of that job writes for one event
    filled in as the `include` of `test` and `test-other`, and the group term of a name read as the
    group's suffix, the contexts that the event reports. A pull request or a merge group reports
    `Test groups`, `Static checks`, the OPTIONAL checks of macOS and Windows and REQUIRED_CHECKS, or
    GROUPED_CHECKS with the groups `core` and `long`, and for each group file the unrequired ones
    and the list of `required_checks`; the weekly run adds `min` on macOS and Windows.
    `workflow_checks` lists a job whose `if:` names a pull request on every event, so `Static
    checks` is in the weekly list too."""
    ci = REPO / "githooks" / "workflows" / "CI.yml"
    text = ci.read_text()
    pr = ("pull_request", "refs/pull/1/merge")
    merge = ("merge_group", "refs/heads/gh-readonly-queue/main/x")
    weekly_run = ("schedule", "refs/heads/main")

    def filled(
        tmp: pathlib.Path, groups_file: str | None, event: tuple[str, str]
    ) -> tuple[str, pathlib.Path]:
        """CI.yml with the rows `test` and `other` that the script of the `groups` job writes for
        `event` in a new repository with the group file `groups_file` written in, and that
        repository."""
        repo = githooks_cases.scratch_repository(tmp, groups_file)
        status, lines, error = githooks_cases.groups_output(repo, *event)
        if status != 0:
            return f"the groups job refuses the group file: {error}", repo
        body = text.replace(GROUP_TERM, "${{ matrix.group }}")
        for line in lines:
            name, _, value = line.partition("=")
            rows = jsonio.loads(value, where=f"the output {name}", top=object)
            if name in {"test", "other"} and isinstance(rows, list):
                suffixed = [
                    r | {"group": f" - {r['group']}" if r.get("group") else ""}
                    for r in rows
                    if isinstance(r, dict)
                ]
                body = body.replace(f"${{{{ fromJSON(needs.groups.outputs.{name}) }}}}", json.dumps(suffixed))
        return body, repo

    weekly = ["Julia min - macOS-latest - default", "Julia min - windows-latest - default"]
    two, three = 'groups = ["core", "long"]\n', githooks_cases.THREE_GROUPS
    wrong = 0
    with tempfile.TemporaryDirectory() as tmp:
        scratch = pathlib.Path(tmp)
        cases: list[tuple[str, str, list[str] | str]] = [
            ("CI.yml as it is is refused", text, "job test: the matrix is not a table of lists"),
            (
                "CI.yml on a pull request reports UNREQUIRED, OPTIONAL and REQUIRED_CHECKS",
                filled(scratch, None, pr)[0],
                sorted([*REQUIRED_CHECKS, *OPTIONAL, *UNREQUIRED]),
            ),
            (
                "CI.yml on a merge_group reports UNREQUIRED, OPTIONAL and REQUIRED_CHECKS",
                filled(scratch, None, merge)[0],
                sorted([*REQUIRED_CHECKS, *OPTIONAL, *UNREQUIRED]),
            ),
            (
                "CI.yml on a pull request with the groups core and long reports UNREQUIRED, OPTIONAL "
                "and GROUPED_CHECKS",
                filled(scratch, two, pr)[0],
                sorted([*GROUPED_CHECKS, *optional("core", "long"), *UNREQUIRED]),
            ),
            (
                "CI.yml on a merge_group with the groups core and long reports UNREQUIRED, OPTIONAL "
                "and GROUPED_CHECKS",
                filled(scratch, two, merge)[0],
                sorted([*GROUPED_CHECKS, *optional("core", "long"), *UNREQUIRED]),
            ),
            (
                "CI.yml on a weekly run adds min on macOS and Windows",
                filled(scratch, None, weekly_run)[0],
                sorted([*REQUIRED_CHECKS, *OPTIONAL, *UNREQUIRED, *weekly]),
            ),
        ]
        for label, groups_file, others in (
            ('once = ["long"]', three + 'once = ["long"]\n', optional("core", "slow")),
            ("split = false", three + "split = false\n", OPTIONAL),
            (
                'split = false and once = ["slow", "long"]',
                three + 'split = false\nonce = ["slow", "long"]\n',
                OPTIONAL,
            ),
        ):
            for event_label, event in (("pull request", pr), ("merge_group", merge)):
                body, repo = filled(scratch, groups_file, event)
                cases.append(
                    (
                        f"CI.yml on a {event_label} with {label} reports UNREQUIRED, OPTIONAL and "
                        "required_checks",
                        body,
                        sorted([*required_checks(repo), *others, *UNREQUIRED]),
                    )
                )
        path = scratch / "CI.yml"
        for label, body, expected in cases:
            path.write_text(body)
            try:
                got: list[str] | str = workflow_checks(path)
            except HarnessError as e:
                got = str(e).removeprefix(f"{path}: ")
            ok = got == expected
            wrong += not ok
            print(f"{'ok ' if ok else 'BAD'}  template: {label}")
            if not ok:
                print(f"     got {got!r}")
    return len(cases), wrong


def _payload_rules(calls: list[tuple[str, ...]]) -> list[dict[str, Any]]:
    """The `rules` list of the one ruleset that `calls` write, or [] unless they write one."""
    if len(calls) != 1:
        return []
    body: dict[str, Any] = jsonio.loads(calls[0][-1], where="payload")
    return cast("list[dict[str, Any]]", body["rules"])


def _required_in(calls: list[tuple[str, ...]]) -> list[str]:
    """The required status check contexts of the one ruleset that `calls` write, or []."""
    rules = _payload_rules(calls)
    return [c["context"] for c in rules[2]["parameters"]["required_status_checks"]] if rules else []


def _has_merge_queue(calls: list[tuple[str, ...]]) -> bool:
    """Whether the one ruleset that `calls` write carries any `merge_queue` rule."""
    return any(r.get("type") == "merge_queue" for r in _payload_rules(calls))


def _has_expected_merge_queue(calls: list[tuple[str, ...]]) -> bool:
    """Whether the one ruleset that `calls` write carries the canonical `merge_queue` rule at index 4."""
    rules = _payload_rules(calls)
    return len(rules) == 5 and rules[4] == {"type": "merge_queue", "parameters": MERGE_QUEUE_PARAMETERS}


def _fake_resolve(repo: pathlib.Path) -> tuple[str, str, bool]:
    """Fake `resolve` for `command_cases` and `denied_message`: every target resolves to `o/<name>`
    on `main` as an organisation-owned repository."""
    return f"o/{repo.name}", "main", True


def _fake_ruleset_object(*argv: str) -> dict[str, Any]:
    """Fake `gh_object` responses for `command_cases`: rulesets 1..4 and repository flags."""
    fixtures: dict[str, dict[str, Any]] = {
        "/rulesets/1": as_read(REQUIRED_CHECKS),
        "/rulesets/2": as_read(HARNESS_CHECKS, merge_queue=False),
        "/rulesets/3": as_read(REQUIRED_CHECKS, merge_queue=False),
        "/rulesets/4": as_read(HARNESS_CHECKS, merge_queue=True),
    }
    for suffix, ruleset in fixtures.items():
        if argv[-1].endswith(suffix):
            return ruleset
    return {"allow_auto_merge": True, "delete_branch_on_merge": True}


def _default_merge_queue_ok(
    written: list[tuple[str, ...]], fake_gh: Callable[..., str]
) -> tuple[bool, object]:
    """Verify `plan_ruleset`, `apply_ruleset` and `plan_classic` default to `merge_queue=True`."""
    with mock.patch.multiple(protection, gh=fake_gh, gh_object=_fake_ruleset_object):
        written.clear()
        plan_default = plan_ruleset("o/A", 3, REQUIRED_CHECKS)
        apply_ruleset("o/A", 3, ["update ruleset 3"], REQUIRED_CHECKS)
        apply_calls = list(written)
        try:
            plan_classic("o/A", "main", 3, REQUIRED_CHECKS)
            classic_err = ""
        except GhError as e:
            classic_err = str(e)
    ok = (
        plan_default == ["update ruleset 3 (merge queue rule missing)"]
        and _has_expected_merge_queue(apply_calls)
        and "merge queue rule missing" in classic_err
    )
    return ok, (plan_default, apply_calls, classic_err)


def _user_owned_merge_queue_ok(
    run: Callable[..., tuple[int, list[str]]],
    writes_for: Callable[[str, str], list[tuple[str, ...]]],
) -> tuple[bool, object]:
    """Verify `--apply` omits `merge_queue` on user-owned repositories and keeps it on org ones."""

    def mixed_resolve(repo: pathlib.Path) -> tuple[str, str, bool]:
        return f"o/{repo.name}", "main", repo.name != "A"

    def no_rid(_slug: str) -> None:
        return None

    status, lines = run(apply=True, remove_classic=False, rid=no_rid, resolver=mixed_resolve)
    posts_user_a = writes_for("POST", "repos/o/A/rulesets")
    posts_org_c = writes_for("POST", "repos/o/C/rulesets")
    ok = (
        status == 0
        and _required_in(posts_user_a) == REQUIRED_CHECKS
        and len(_payload_rules(posts_user_a)) == 4
        and not _has_merge_queue(posts_user_a)
        and _required_in(posts_org_c) == REQUIRED_CHECKS
        and _has_expected_merge_queue(posts_org_c)
    )
    return ok, (posts_user_a, posts_org_c, lines)


def command_cases() -> tuple[int, int]:
    """`cmd_ci_protection` on a scratch research root with `gh` replaced: each target is planned,
    written and read back with its own list of required checks and `merge_queue` flag."""
    harness_slug = f"o/{REPO.name}"
    written: list[tuple[str, ...]] = []

    def fake_gh(*argv: str, payload: str | None = None) -> str:
        written.append((*argv, payload or ""))
        if argv[-1].endswith("/A/branches/main/protection"):
            raise GhError("Branch not protected")
        return ""

    def writes_for(method: str, path: str) -> list[tuple[str, ...]]:
        return [w for w in written if method in w and w[3] == path]

    def run(
        *,
        apply: bool,
        remove_classic: bool,
        rid: Callable[[str], int | None],
        resolver: Callable[[pathlib.Path], tuple[str, str, bool]] = _fake_resolve,
    ) -> tuple[int, list[str]]:
        written.clear()
        out = io.StringIO()
        args = argparse.Namespace(apply=apply, remove_classic=remove_classic)
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.dict(os.environ, {"RESEARCH_ROOT": tmp}),
            mock.patch.multiple(
                protection,
                verify_workflows=lambda: None,
                github_token=contextlib.nullcontext,
                resolve=resolver,
                ruleset_id=rid,
                gh=fake_gh,
                gh_object=_fake_ruleset_object,
            ),
            contextlib.redirect_stdout(out),
        ):
            scratch_root(pathlib.Path(tmp))
            try:
                status = cmd_ci_protection(args)
            except HarnessError:
                # A repository that failed: `harness` exits 2.
                status = 2
        return status, out.getvalue().splitlines()

    total = wrong = 0

    def check(label: str, seen: object, *, ok: bool) -> None:
        nonlocal total, wrong
        total += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  ci-protection: {label}")
        if not ok:
            print(f"     got {seen!r}")

    status, lines = run(apply=False, remove_classic=False, rid=lambda _slug: 1)
    check(
        "the dry run plans the Harness last, against HARNESS_CHECKS",
        lines,
        ok=status == 1
        and lines[:3]
        == [
            f"{'A':<28} main: up to date",
            f"{'C':<28} main: up to date",
            f"{REPO.name:<28} main: would: update ruleset 1 (required checks differ)",
        ],
    )

    status, lines = run(apply=True, remove_classic=False, rid=lambda _slug: 1)
    puts = [w for w in written if "PUT" in w]
    check(
        "--apply writes the Harness's ruleset with HARNESS_CHECKS and no merge_queue, and no package's",
        (puts, lines),
        ok=status == 0
        and [w[3] for w in puts] == [f"repos/{harness_slug}/rulesets/1"]
        and _required_in(puts) == HARNESS_CHECKS
        and len(_payload_rules(puts)) == 4
        and not _has_merge_queue(puts),
    )

    status, lines = run(apply=False, remove_classic=False, rid=lambda _slug: None)
    check(
        "the dry run creates the Harness's ruleset where it has none",
        lines,
        ok=status == 1 and lines[2:3] == [f"{REPO.name:<28} main: would: create ruleset main"],
    )

    status, lines = run(apply=True, remove_classic=False, rid=lambda _slug: None)
    posts_harness = writes_for("POST", f"repos/{harness_slug}/rulesets")
    posts_a, posts_c = writes_for("POST", "repos/o/A/rulesets"), writes_for("POST", "repos/o/C/rulesets")
    check(
        "--apply creates packages' rulesets with merge_queue and the Harness's without it",
        (posts_a, posts_c, posts_harness, lines),
        ok=status == 0
        and _required_in(posts_harness) == HARNESS_CHECKS
        and len(_payload_rules(posts_harness)) == 4
        and not _has_merge_queue(posts_harness)
        and all(
            _required_in(p) == REQUIRED_CHECKS and _has_expected_merge_queue(p) for p in (posts_a, posts_c)
        ),
    )

    status, lines = run(apply=False, remove_classic=False, rid=lambda slug: 4 if slug == harness_slug else 3)
    check(
        "the dry run detects missing merge_queue on packages and unexpected merge_queue on Harness",
        lines,
        ok=status == 1
        and lines[:3]
        == [
            f"{'A':<28} main: would: update ruleset 3 (merge queue rule missing)",
            f"{'C':<28} main: would: update ruleset 3 (merge queue rule missing)",
            f"{REPO.name:<28} main: would: update ruleset 4 (unexpected merge queue rule)",
        ],
    )

    status, lines = run(apply=True, remove_classic=False, rid=lambda slug: 4 if slug == harness_slug else 3)
    puts_harness = writes_for("PUT", f"repos/{harness_slug}/rulesets/4")
    puts_a, puts_c = writes_for("PUT", "repos/o/A/rulesets/3"), writes_for("PUT", "repos/o/C/rulesets/3")
    check(
        "--apply updates drifted merge_queue rulesets on packages and Harness with exact parameters",
        (puts_a, puts_c, puts_harness, lines),
        ok=status == 0
        and len([w for w in written if "PUT" in w]) == 3
        and _required_in(puts_harness) == HARNESS_CHECKS
        and len(_payload_rules(puts_harness)) == 4
        and not _has_merge_queue(puts_harness)
        and all(
            _required_in(p) == REQUIRED_CHECKS and _has_expected_merge_queue(p) for p in (puts_a, puts_c)
        ),
    )

    status, lines = run(apply=False, remove_classic=True, rid=lambda slug: 2 if slug == harness_slug else 1)
    check(
        "--remove-classic reads each ruleset back against the list and merge_queue of its repository",
        lines,
        ok=status == 1
        and lines[:3]
        == [
            f"{'A':<28} main: up to date",
            f"{'C':<28} main: would: remove classic protection",
            f"{REPO.name:<28} main: would: remove classic protection",
        ],
    )

    status, lines = run(apply=False, remove_classic=True, rid=lambda slug: 4 if slug == harness_slug else 3)
    check(
        "--remove-classic refuses when merge_queue rules drift",
        lines,
        ok=status == 2
        and "merge queue rule missing" in lines[0]
        and "unexpected merge queue rule" in lines[2],
    )

    for label, (ok, seen) in (
        (
            "plan_ruleset, apply_ruleset and plan_classic default to merge_queue=True",
            _default_merge_queue_ok(written, fake_gh),
        ),
        (
            "--apply omits merge_queue on user-owned repositories and keeps it on organisation-owned ones",
            _user_owned_merge_queue_ok(run, writes_for),
        ),
    ):
        check(label, seen, ok=ok)
    return total, wrong


def resolve_cases() -> tuple[int, int]:
    """`resolve` reads `owner.__typename` and fails closed when it is absent or unexpected."""
    wrong = 0
    queries: list[tuple[str, ...]] = []

    def resolve_with(owner_typename: str | None) -> tuple[str, str, bool]:
        fake_git = mock.Mock(stdout="https://github.com/o/R.git\n")
        owner_obj = {"__typename": owner_typename} if owner_typename is not None else {}
        payload = {
            "data": {
                "repository": {
                    "nameWithOwner": "o/R",
                    "isPrivate": False,
                    "viewerPermission": "ADMIN",
                    "defaultBranchRef": {"name": "main"},
                    "owner": owner_obj,
                }
            }
        }

        def fake_gh_object(*argv: str) -> dict[str, Any]:
            queries.append(argv)
            return payload

        with (
            mock.patch.object(githooks, "git", return_value=fake_git),
            mock.patch.object(protection, "gh_object", fake_gh_object),
        ):
            return resolve(pathlib.Path("R"))

    got_org = resolve_with("Organization")
    got_user = resolve_with("User")
    try:
        resolve_with(None)
        missing_err = ""
    except GhError as e:
        missing_err = str(e)
    try:
        resolve_with("Bot")
        unexpected_err = ""
    except GhError as e:
        unexpected_err = str(e)

    cases = [
        (
            "resolve queries owner { __typename }",
            queries[0] if queries else (),
            bool(queries) and any("owner { __typename }" in arg for arg in queries[0]),
        ),
        ("resolve reports is_org=True for Organization", got_org, got_org == ("o/R", "main", True)),
        ("resolve reports is_org=False for User", got_user, got_user == ("o/R", "main", False)),
        (
            "resolve fails closed when owner.__typename is absent",
            missing_err,
            "cannot read the owner type of o/R" in missing_err,
        ),
        (
            "resolve fails closed when owner.__typename is unexpected",
            unexpected_err,
            "cannot read the owner type of o/R" in unexpected_err,
        ),
    ]
    for label, seen, ok in cases:
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  ci-protection resolve: {label}")
        if not ok:
            print(f"     got {seen!r}")
    return len(cases), wrong


def denied_message(env: dict[str, str] | None, errors: list[str]) -> str:
    """The message of `protect --apply` over one target per error of `errors`, each the GhError of
    its ruleset write, with RUNNER's environment `env`; "" when it raises none."""

    def fail(slug: str, *_rest: object, **_kw: object) -> None:
        raise GhError(errors[int(slug.removeprefix("o/"))])

    def no_ruleset(_slug: str) -> None:
        return None

    def plan(*_rest: object, **_kw: object) -> list[str]:
        return ["create ruleset main"]

    with (
        mock.patch.multiple(
            protection,
            targets=lambda: [(pathlib.Path(str(i)), REQUIRED_CHECKS) for i in range(len(errors))],
            resolve=_fake_resolve,
            ruleset_id=no_ruleset,
            plan_ruleset=plan,
            apply_ruleset=fail,
        ),
        mock.patch.object(RUNNER, "env", env),
        contextlib.redirect_stdout(io.StringIO()),
    ):
        try:
            protect(argparse.Namespace(apply=True, remove_classic=False))
        except HarnessError as e:
            return str(e)
    return ""


def denied_cases() -> tuple[int, int]:
    """The message of writes that the token may not make names the permission Administration:
    write and the token: gh from the PATH, or inside `github_token` the sealed secret. Another
    failure keeps the plain message."""
    denied = f'{{"message":"{NOT_ACCESSIBLE}","documentation_url":"https://docs.gith'
    cases = [
        (
            "two of three writes that the token may not make, gh from the PATH",
            denied_message(None, [denied, "Not Found", denied]),
            (
                "3 repositories failed, 2 of them because the token has no",
                "Administration: write",
                "gh from the PATH",
            ),
        ),
        (
            "a write that the sealed token may not make",
            denied_message({"GH_TOKEN": FAKE_SEALED}, [denied]),
            ("1 repositories failed, 1 of them", "the token is the sealed secret github"),
        ),
    ]
    wrong = 0
    for label, got, parts in cases:
        ok = all(p in got for p in parts)
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  ci-protection denied: {label}")
        if not ok:
            print(f"     got {got!r}")
    other = denied_message(None, ["Not Found"])
    ok = other == "1 repositories failed"
    wrong += not ok
    print(f"{'ok ' if ok else 'BAD'}  ci-protection denied: another failure keeps the plain message")
    if not ok:
        print(f"     got {other!r}")
    return len(cases) + 1, wrong


# The token of the fake decryption in `token_cases`; no real token.
FAKE_SEALED = "fake-sealed-value"
# A stub of the real gh: one line with its GH_TOKEN, its GITHUB_TOKEN and GH_HOST (or `unset`),
# the number of entries of its GH_CONFIG_DIR, and that directory.
GH_STUB = """#!/bin/sh
printf '%s %s %s %s %s\\n' "${GH_TOKEN-unset}" "${GITHUB_TOKEN-unset}" "${GH_HOST-unset}" \\
    "$(ls -A "$GH_CONFIG_DIR" | wc -l | tr -d ' ')" "$GH_CONFIG_DIR"
"""


def entered() -> tuple[str, dict[str, str] | None, str]:
    """The runner inside `github_token` and the output of one gh call there."""
    with contextlib.redirect_stdout(io.StringIO()), github_token():
        return RUNNER.program, RUNNER.env, gh("api", "user")


def failed_inside() -> tuple[str, str, dict[str, str] | None]:
    """The GH_CONFIG_DIR of a `github_token` block that a GhError ends, as one ends the
    subcommand, and the runner after it."""
    inside = ""
    with contextlib.suppress(GhError), contextlib.redirect_stdout(io.StringIO()), github_token():
        inside = cast("dict[str, str]", RUNNER.env)["GH_CONFIG_DIR"]
        raise GhError("inside the block")
    return inside, RUNNER.program, RUNNER.env


def token_cases() -> tuple[int, int]:
    """`github_token` in a scratch HOME, with sealed.py's `decrypt` and `program` replaced: no
    sealed secret leaves gh as it is; a sealed secret is decrypted once and every gh call of the
    block runs the real gh with its token and a new empty GH_CONFIG_DIR, gone after the block, also
    after a failure inside it; a secret of another host, and a refusal of sealed.py, raise
    HarnessError."""
    wrong = 0
    total = 0

    def check(label: str, seen: object, *, ok: bool) -> None:
        nonlocal wrong, total
        total += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  ci-protection token: {label}")
        if not ok:
            print(f"     got {seen!r}")

    module = sealed()
    refused = cast("type[Exception]", module.RefusedError)
    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        stub = home / "bin" / "gh"
        stub.parent.mkdir()
        stub.write_text(GH_STUB)
        stub.chmod(0o755)
        caller = {"HOME": tmp, "GITHUB_TOKEN": "caller", "GH_HOST": "elsewhere.example.net"}
        decrypted: list[str] = []
        host = ["github.com"]

        def decrypt(name: str) -> types.SimpleNamespace:
            decrypted.append(name)
            if host[0] == "refused":
                raise refused("age exits 1")
            return types.SimpleNamespace(user="u", token=FAKE_SEALED, host=host[0])

        def program(_name: str, *, skip_scripts: bool) -> pathlib.Path:
            return stub if skip_scripts else home

        with (
            mock.patch.dict(os.environ, caller),
            mock.patch.object(module, "decrypt", decrypt),
            mock.patch.object(module, "program", program),
        ):
            with github_token():
                plain = (RUNNER.program, RUNNER.env)
            check(
                "no sealed secret: gh from the PATH with the caller's environment",
                plain,
                ok=plain == ("gh", None),
            )
            check("no sealed secret: nothing is decrypted", decrypted, ok=decrypted == [])

            (home / SEALED_GITHUB).parent.mkdir(parents=True)
            (home / SEALED_GITHUB).write_text("")
            with contextlib.redirect_stdout(io.StringIO()), github_token():
                lines = [gh("api", "user").split() for _ in range(3)]
            config = lines[0][4] if lines and len(lines[0]) == 5 else ""
            check(
                "a sealed secret: decrypted once, and every gh call runs the real gh with its token, "
                "without GITHUB_TOKEN and GH_HOST, and with a new empty GH_CONFIG_DIR",
                (decrypted, lines),
                ok=decrypted == ["github"] and lines == [[FAKE_SEALED, "unset", "unset", "0", config]] * 3,
            )
            check(
                "a sealed secret: the GH_CONFIG_DIR is gone and the runner is gh again after the block",
                (config, RUNNER.program, RUNNER.env),
                ok=bool(config)
                and not pathlib.Path(config).exists()
                and (RUNNER.program, RUNNER.env) == ("gh", None),
            )

            inside, *after = failed_inside()
            check(
                "a failure inside the block: the runner is gh again and the GH_CONFIG_DIR is gone",
                (inside, after),
                ok=bool(inside) and not pathlib.Path(inside).exists() and after == ["gh", None],
            )

            for label, kind, expected in (
                ("a secret of another host", "gitlab.example.org", "names the host gitlab.example.org"),
                ("a refusal of sealed.py", "refused", "sealed: age exits 1"),
            ):
                host[0] = kind
                try:
                    seen: object = entered()
                    ok = False
                except HarnessError as e:
                    seen, ok = str(e), expected in str(e)
                check(
                    f"{label}: HarnessError, and the runner stays gh",
                    seen,
                    ok=ok and (RUNNER.program, RUNNER.env) == ("gh", None),
                )
    return total, wrong


def selftest() -> tuple[int, int]:
    """Cases for `ruleset_problem`, `targets`, `workflow_checks`, the contexts of the canonical
    CI.yml, `github_token`, `cmd_ci_protection`, `resolve` and the message of `protect` for a
    refused write."""
    total = wrong = 0
    for cases in (
        ruleset_cases,
        target_cases,
        workflow_cases,
        expansion_budget_cases,
        template_cases,
        token_cases,
        command_cases,
        resolve_cases,
        denied_cases,
    ):
        n, w = cases()
        total += n
        wrong += w
    return total, wrong
