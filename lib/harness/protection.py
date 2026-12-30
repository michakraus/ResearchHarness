"""Protect the default branch of every package and experiment, and of the Harness itself, with a
repository ruleset.

    harness ci-protection [--apply]                    # ruleset `main`, auto-merge, delete merged heads
    harness ci-protection --remove-classic [--apply]   # delete classic protection where the ruleset is right

Run the ruleset first and `--remove-classic` afterwards. `--remove-classic` reads each ruleset
back and deletes classic protection only in a repository whose ruleset passes every check, so a
branch is never left unprotected. Both read the current state first: a repository whose ruleset
and flags are right is not written, so a run with nothing to do changes nothing.

Where to run it. Run this yourself, not from an agent shell. In the agent sandbox `gh` cannot read
the sealed token or its own, and stops with `gh auth login`. A call that fails with a TLS error is
retried four times.

The token. A ruleset needs the repository permission Administration: write, which the
organisation tokens of the wrapper ~/.local/bin/gh do not have. Where the user's own broad token
is sealed in ~/.config/research-harness/sealed/github.age, `github_token` decrypts it once, as
`ghx` does, and every `gh` call runs the real gh with it. Without that file, gh runs from the PATH.

Required checks. There are two static lists of required checks. The packages and experiments
with a CI.yml and no test/ci-groups.toml require REQUIRED_CHECKS: the checks that CI.yml reports
on every pull request and merge group, Ubuntu on `min` and `1`, macOS and Windows on `1`, and the
doctests. CI.yml is byte-identical in every repository, its versions are `min` and `1` rather than
version numbers, and its job names carry no event suffix. `min` resolves each package's own
`[compat] julia` floor, so one matrix tests the right versions everywhere, and the check names
never change. `min` on macOS and Windows runs only on the weekly schedule, a tag, a run by hand
and any other non-short event (not on a pull request, a merge group or a push to a branch), so it
is no required check. A required check that never reports leaves every pull request or merge group
pending, unmergeable, with no error anywhere; so the list is correct only while the workflows are
canonical, and the subcommand refuses to run unless `verify-workflows.jl` passes.

A repository with test/ci-groups.toml runs each test job once per group, and CI.yml then ends
each job name with ` - <group>`. The file's `split = false` runs all groups of a matrix entry in
one job with the name of a repository without groups, and its `once` names the groups that a pull
request, a merge group and a push to a branch run on Ubuntu with `1` alone. CI.yml's matrices are
the rows that its `groups` job writes from the file at run time, which `workflow_checks` does not
read, so `required_checks` reads the file of the working tree instead, judges `split` and `once`
as that job does, and gives the contexts of the rows of a pull request or a merge group. A case
runs the job's script for a pull request and for a merge group, fills its rows into CI.yml and
compares the contexts with `required_checks`. The pull request that adds or changes the file still
runs against the old list, so merge it with the admin bypass and run this subcommand after the
merge.

`pre` and `nightly` are not required: their job, `prerelease`, continues on error, and requiring
them would block merges whenever an unreleased Julia breaks upstream. Downgrade.yml is not
required either: its path filter leaves most pull requests without its checks, and it does not run
on merge groups.

The Harness, the repository that runs the command, comes last and requires HARNESS_CHECKS: each
job of its .github/workflows/test.yml that reports on every pull request and is not a warning.
A case reads test.yml with `workflow_checks` and fails when the list differs from it, so a renamed
or an added job fails `harness test` rather than leave every pull request pending.

Rulesets. Each repository has one ruleset, named `main`, matched by name and updated in place;
one that matches no branch is repaired, not duplicated. More than one named `main` is an error;
rulesets of other names are left alone. Rulesets need a public repository on the Free plan, and
organisation-level rulesets need the Team plan, which a free organisation does not have.
Organisation-owned packages and experiments carry a `merge_queue` rule (`MERGE`, `ALLGREEN`,
250 min timeout covering the serial `groups`, `test`, and `test-other` chain); user-owned
repositories omit it because GitHub rejects `merge_queue` on personal accounts, and the Harness
omits it because its `"changelog fragment"` check runs on `pull_request` only.

Admin bypass. The admin bypass is load-bearing. `bypass_actors` gives the repository-admin role
(actor_id 5) the `always` mode, so the owner can push the narrow direct-to-main commits: a release
commit, a typo fix, a sync of the shared git hooks. No required review: in a single-author tree a
required review is self-review. The rule `pull_request` requires no approving review; it blocks a
merge while a review thread is unresolved, so that a pull request does not merge with a comment of
a review bot that nobody has answered. An agent resolves a thread after its reply; the user
resolves the others on GitHub.

Classic protection and rulesets. The two have separate endpoints, and each hides the other.
`repos/<slug>/branches/<branch>/protection` answers 404 `Branch not protected` when only a ruleset
guards the branch, and `repos/<slug>/rules/branches/<branch>` answers `[]` when only classic
protection does. An `enforcement: active` ruleset whose `conditions.ref_name.include` is empty
matches no branch. For a repository the account does not own, GraphQL returns empty lists rather
than an error, so an empty answer means unknown. Until `--remove-classic` runs, both mechanisms
apply, and the stricter rule of each wins.

Stale remotes. The slug is resolved through the API, not taken from `origin`. A stale remote is
invisible until a write: after a rename or a move, GitHub redirects reads and pushes, but the
REST write endpoint for protection does not follow the redirect. Protection needs admin rights
and, on a free plan, a public repository. Both are per-run facts: a repository skipped today is
not skipped forever.
"""

import argparse
import contextlib
import dataclasses
import functools
import importlib.util
import itertools
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import tomllib
import types
from collections.abc import Generator
from importlib.abc import Loader
from importlib.machinery import ModuleSpec
from typing import Any, cast

# `githooks` by module, not by name: `githooks_cases`, which `githooks` imports, reads
# REQUIRED_CHECKS from here, so this module may load while `githooks` is half loaded.
from . import REPO, HarnessError, changing, fmt, githooks, jsonio, outcome

# The required status checks of a repository without test/ci-groups.toml: the checks that the
# canonical CI.yml reports on every pull request and merge group and that are not warnings. They
# are `test` on Ubuntu with `min` and `1`, `test-other` on macOS and Windows with `1`, each with
# `arch: default`, and the single pinned `doctest` entry. `min` on macOS and Windows runs on no
# pull request or merge group, and `prerelease` is a warning, so neither is here.
# verify-workflows.jl prints the same set, and a case derives it from the template.
# `required_checks` gives a repository with test groups its own list.
REQUIRED_CHECKS = [
    "Julia min - ubuntu-latest - default",
    "Julia 1 - ubuntu-latest - default",
    "Julia 1 - macOS-latest - default",
    "Julia 1 - windows-latest - default",
    "Doctests - ubuntu-latest",
]

# The required status checks of the Harness itself: the contexts of its .github/workflows/test.yml
# that report on every pull request and are not warnings. `workflow_checks` reads them from the
# file, and a case holds this list equal to it. julia.yml and docs.yml are not here: their path
# filters leave a pull request outside their paths with no report from them.
HARNESS_CHECKS = [
    "Python 3.14",
    "harness test with an empty HOME",
    "changelog fragment",
    "systemd-analyze verify",
    "dotfiles",
    "lint",
    "leaks",
    "ruff and basedpyright",
]


# Parameters of GitHub's `merge_queue` rule for organisation-owned public Packages/ and
# Experiments/ repositories.
# `check_response_timeout_minutes` covers the serial `groups` (10 min) + `test` (120 min) +
# `test-other` (`needs: [groups, test]`, 120 min) chain.
MERGE_QUEUE_PARAMETERS: dict[str, Any] = {
    "merge_method": "MERGE",
    "grouping_strategy": "ALLGREEN",
    "max_entries_to_build": 5,
    "min_entries_to_merge": 1,
    "max_entries_to_merge": 5,
    "check_response_timeout_minutes": 250,
    "min_entries_to_merge_wait_minutes": 0,
}


def ruleset_for(checks: list[str], *, merge_queue: bool = True) -> dict[str, Any]:
    """The ruleset `main` that requires `checks`. `~DEFAULT_BRANCH`, so a repository whose default
    branch is `master` is covered too. When `merge_queue` is true, append GitHub's `merge_queue`
    rule at index 4."""
    rules: list[dict[str, Any]] = [
        {"type": "deletion"},
        {"type": "non_fast_forward"},
        {
            "type": "required_status_checks",
            "parameters": {
                "strict_required_status_checks_policy": True,
                "do_not_enforce_on_create": False,
                "required_status_checks": [{"context": c} for c in checks],
            },
        },
        {
            "type": "pull_request",
            "parameters": {
                "required_approving_review_count": 0,
                "dismiss_stale_reviews_on_push": False,
                "require_code_owner_review": False,
                "require_last_push_approval": False,
                "required_review_thread_resolution": True,
                "allowed_merge_methods": ["merge", "squash", "rebase"],
            },
        },
    ]
    if merge_queue:
        rules.append({"type": "merge_queue", "parameters": dict(MERGE_QUEUE_PARAMETERS)})
    return {
        "name": "main",
        "target": "branch",
        "enforcement": "active",
        "bypass_actors": [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}],
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": rules,
    }


# What GitHub allows in an owner or a repository name, and in a branch name as read here. On
# failure `gh` prints its error to stdout, and an error that mentions a URL holds slashes, so the
# shape is checked, not only the presence of a slash.
SLUG = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+")
BRANCH = re.compile(r"[A-Za-z0-9._/-]+")


class GhError(Exception):
    """A `gh` call that failed; the message is its first line of output."""


# The user's own broad GitHub token, sealed below the home directory: the secret `github` that
# `ghx` decrypts too.
SEALED_GITHUB = pathlib.Path(".config", "research-harness", "sealed", "github.age")


class GhRunner:
    """The program of every `gh` call and its environment: `gh` from the PATH with the caller's
    environment, or, inside `github_token`, the real gh with the sealed token."""

    def __init__(self) -> None:
        self.program = "gh"
        self.env: dict[str, str] | None = None


RUNNER = GhRunner()


@functools.cache
def sealed() -> types.ModuleType:
    """scripts/sealed.py, the program of `ghx`, as a module, for its `decrypt`, `program`,
    `RefusedError` and `GH_REMOVED`. It is in sys.modules before it runs, as its dataclass needs."""
    path = REPO / "scripts" / "sealed.py"
    # A path that ends in `.py` always gets a spec with a source loader.
    spec = cast("ModuleSpec", importlib.util.spec_from_file_location("harness_sealed", path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    cast("Loader", spec.loader).exec_module(module)
    return module


@contextlib.contextmanager
def github_token() -> Generator[None]:
    """Run every `gh` call of the block with the user's own broad token, where the sealed secret
    ~/.config/research-harness/sealed/github.age exists: decrypt it once, as `ghx` does, with one
    Touch ID prompt, and run the real gh, the first `gh` on the PATH that is no `#!` script, so
    that the wrapper ~/.local/bin/gh, which chooses the narrow token of the repository's owner, is
    skipped. gh gets GH_TOKEN, the secret's token, and a new empty GH_CONFIG_DIR, removed after the
    block, and none of ghx's removed variables. Without the file, gh runs from the PATH with the
    caller's environment. A refusal of sealed.py, or a secret of another host than github.com,
    raises HarnessError."""
    if not (pathlib.Path.home() / SEALED_GITHUB).is_file():
        yield
        return
    module = sealed()
    refused = cast("type[Exception]", module.RefusedError)
    print("ci-protection: decrypting the sealed secret github for every gh call...", flush=True)
    try:
        program = cast("pathlib.Path", module.program("gh", skip_scripts=True))
        secret = module.decrypt("github")
    except refused as e:
        raise HarnessError(f"sealed: {e}") from None
    token, host = cast("str", secret.token), cast("str", secret.host)
    if host != "github.com":
        raise HarnessError(f"sealed: the secret github names the host {host}, not github.com")
    removed = cast("tuple[str, ...]", module.GH_REMOVED)
    previous = RUNNER.program, RUNNER.env
    with tempfile.TemporaryDirectory(prefix="ci-protection.") as config:
        env = {k: v for k, v in os.environ.items() if k not in removed}
        RUNNER.program, RUNNER.env = str(program), env | {"GH_TOKEN": token, "GH_CONFIG_DIR": config}
        try:
            yield
        finally:
            RUNNER.program, RUNNER.env = previous


def gh(*args: str, payload: str | None = None) -> str:
    """Run `gh args` with RUNNER's program and environment and return its stdout; retry a TLS
    error four times."""
    out = ""
    for attempt in range(4):
        p = subprocess.run(
            [RUNNER.program, *args],
            env=RUNNER.env,
            input=payload,
            capture_output=True,
            text=True,
            check=False,
            timeout=300,
        )
        if p.returncode == 0:
            return p.stdout
        out = (p.stdout + p.stderr).strip()
        if "OSStatus -26276" not in out and "tls: failed to verify certificate" not in out:
            break
        time.sleep(2 * (attempt + 1))
    raise GhError((out.splitlines() or ["no output"])[0][:100])


def gh_object(*args: str) -> dict[str, Any]:
    """The JSON object that `gh args` prints; a refusal of `jsonio` names the command."""
    return jsonio.loads(gh(*args), where=f"gh {' '.join(args[:2])}")


def gh_array(*args: str) -> list[Any]:
    """The JSON array that `gh args` prints; a refusal of `jsonio` names the command."""
    return jsonio.loads(gh(*args), where=f"gh {' '.join(args[:2])}", top=list)


def ruleset_problem(ruleset: dict[str, Any], contexts: list[str], *, merge_queue: bool = True) -> str | None:
    """The first reason a ruleset read back from GitHub is not
    `ruleset_for(contexts, merge_queue=merge_queue)`, or None when it is."""
    rules = ruleset.get("rules", [])
    types = [r.get("type") for r in rules]
    checks = [r.get("parameters", {}) for r in rules if r.get("type") == "required_status_checks"]
    pulls = [r.get("parameters", {}) for r in rules if r.get("type") == "pull_request"]
    queues = [r.get("parameters") for r in rules if r.get("type") == "merge_queue"]
    # The one rule of each kind, or {} where there is none or more than one, which fails its checks.
    check: dict[str, Any] = checks[0] if len(checks) == 1 else {}
    pull: dict[str, Any] = pulls[0] if len(pulls) == 1 else {}
    queue: dict[str, Any] | None = (
        cast("dict[str, Any]", queues[0]) if len(queues) == 1 and isinstance(queues[0], dict) else None
    )
    queue_bad = queue is None or any(
        type(queue.get(k)) is not type(v) or queue.get(k) != v for k, v in MERGE_QUEUE_PARAMETERS.items()
    )
    include = ruleset.get("conditions", {}).get("ref_name", {}).get("include")
    required = sorted(c.get("context") for c in check.get("required_status_checks", []))
    problems: list[tuple[bool, str]] = [
        (ruleset.get("enforcement") != "active", f"enforcement is {ruleset.get('enforcement')}"),
        (include != ["~DEFAULT_BRANCH"], f"branch list is {include}"),
        (
            ruleset.get("current_user_can_bypass") != "always",
            f"admin bypass is {ruleset.get('current_user_can_bypass')}",
        ),
        (
            "deletion" not in types or "non_fast_forward" not in types,
            "deletion or force-push is not blocked",
        ),
        (
            pull.get("required_review_thread_resolution") is not True,
            "an unresolved review thread does not block the merge",
        ),
        (pull.get("required_approving_review_count") != 0, "a merge needs an approving review"),
        (
            check.get("strict_required_status_checks_policy") is not True,
            "required checks missing or not strict",
        ),
        (required != sorted(contexts), "required checks differ"),
        (merge_queue and not queues, "merge queue rule missing"),
        (merge_queue and len(queues) > 1, "more than one merge queue rule"),
        (merge_queue and queue_bad, "merge queue parameters differ"),
        (not merge_queue and bool(queues), "unexpected merge queue rule"),
    ]
    return next((message for failed, message in problems if failed), None)


def verify_workflows():
    """Refuse unless the workflows are canonical: REQUIRED_CHECKS depends on it."""
    print("verifying that the workflows are canonical...", flush=True)
    verifier = REPO / "githooks" / "verify-workflows.jl"
    p = subprocess.run(  # no timeout: a Julia process, which compiles before it checks
        ["julia", "--startup-file=no", str(verifier), "--quiet"],  # noqa: S607 -- julia runs from PATH
        check=False,
    )
    if p.returncode != 0:
        raise HarnessError(
            "workflows have drifted; protection not touched — run `harness workflows --apply` first"
        )
    print("workflows are canonical.\n")


def resolve(repo: pathlib.Path) -> tuple[str, str, bool]:
    """(slug, branch, is_org) of a repository that can be protected; a skip or a failure otherwise."""
    url = githooks.git(repo, "remote", "get-url", "origin").stdout.strip()
    m = re.match(r"(?:git@github\.com:|https://github\.com/)(.+?)(?:\.git)?$", url)
    if not m or "/" not in m.group(1):
        return "skip", "no github origin", False
    slug = m.group(1)
    owner, name = slug.split("/", 1)
    query = (
        "query($o:String!, $n:String!) { repository(owner:$o, name:$n) "
        "{ nameWithOwner isPrivate viewerPermission defaultBranchRef { name } owner { __typename } } }"
    )
    data = gh_object("api", "graphql", "-f", f"query={query}", "-F", f"o={owner}", "-F", f"n={name}")
    data_obj: object = data.get("data")
    repo_obj: object = (
        cast("dict[str, object]", data_obj).get("repository") if isinstance(data_obj, dict) else None
    )
    meta: dict[str, object] = cast("dict[str, object]", repo_obj) if isinstance(repo_obj, dict) else {}
    canonical_obj = meta.get("nameWithOwner")
    canonical = canonical_obj if isinstance(canonical_obj, str) else ""
    ref_obj = meta.get("defaultBranchRef")
    branch_obj: object = cast("dict[str, object]", ref_obj).get("name") if isinstance(ref_obj, dict) else None
    branch = branch_obj if isinstance(branch_obj, str) else ""
    if not SLUG.fullmatch(canonical):
        raise GhError(f"cannot resolve {slug}")
    if canonical != slug:
        raise GhError(
            f"STALE REMOTE: origin says {slug}, GitHub says {canonical}; fix it with "
            f"`cd {repo} && git remote set-url origin https://github.com/{canonical}`"
        )
    if meta.get("viewerPermission") != "ADMIN":
        return "skip", f"viewer permission is {meta.get('viewerPermission')}, protection needs ADMIN", False
    if meta.get("isPrivate"):
        return "skip", "repository is private; protected branches need a paid plan", False
    if not BRANCH.fullmatch(branch):
        raise GhError(f"cannot read the default branch of {slug}")
    owner_obj = meta.get("owner")
    owner_type: object = (
        cast("dict[str, object]", owner_obj).get("__typename") if isinstance(owner_obj, dict) else None
    )
    if owner_type not in ("Organization", "User"):
        raise GhError(f"cannot read the owner type of {slug}")
    return canonical, branch, owner_type == "Organization"


def ruleset_id(slug):
    """The id of the repository's own branch ruleset named `main`, or None."""
    ids = [
        r["id"]
        for r in gh_array("api", f"repos/{slug}/rulesets")
        if r.get("name") == "main" and r.get("target") == "branch" and r.get("source_type") == "Repository"
    ]
    if len(ids) > 1:
        raise GhError(f"more than one ruleset named main ({ids}); delete all but one")
    return ids[0] if ids else None


def plan_ruleset(slug: str, rid: int | None, checks: list[str], *, merge_queue: bool = True) -> list[str]:
    """What the ruleset step would change: a list of short descriptions."""
    todo: list[str] = []
    if rid is None:
        todo.append("create ruleset main")
    else:
        problem = ruleset_problem(
            gh_object("api", f"repos/{slug}/rulesets/{rid}"), checks, merge_queue=merge_queue
        )
        if problem:
            todo.append(f"update ruleset {rid} ({problem})")
    flags = gh_object("api", f"repos/{slug}")
    if not (flags.get("allow_auto_merge") and flags.get("delete_branch_on_merge")):
        todo.append("turn on auto-merge and the deletion of merged branches")
    return todo


def apply_ruleset(
    slug: str, rid: int | None, todo: list[str], checks: list[str], *, merge_queue: bool = True
) -> None:
    body = json.dumps(ruleset_for(checks, merge_queue=merge_queue))
    if any(t.startswith(("create", "update")) for t in todo):
        if rid is None:
            gh("api", "--method", "POST", f"repos/{slug}/rulesets", "--input", "-", payload=body)
        else:
            gh("api", "--method", "PUT", f"repos/{slug}/rulesets/{rid}", "--input", "-", payload=body)
    if any(t.startswith("turn on") for t in todo):
        gh(
            "api",
            "--method",
            "PATCH",
            f"repos/{slug}",
            "-F",
            "allow_auto_merge=true",
            "-F",
            "delete_branch_on_merge=true",
        )


def plan_classic(
    slug: str, branch: str, rid: int | None, checks: list[str], *, merge_queue: bool = True
) -> list[str]:
    """What `--remove-classic` would change; a GhError when the ruleset is not right yet."""
    if rid is None:
        raise GhError("no ruleset named main; run `harness ci-protection --apply` first")
    problem = ruleset_problem(
        gh_object("api", f"repos/{slug}/rulesets/{rid}"), checks, merge_queue=merge_queue
    )
    if problem:
        raise GhError(f"classic protection kept: ruleset {rid}: {problem}")
    try:
        gh("api", f"repos/{slug}/branches/{branch}/protection")
    except GhError as e:
        if "Branch not protected" in str(e):
            return []
        raise
    return ["remove classic protection"]


# A group of test/ci-groups.toml, as CI.yml's `groups` job accepts it.
GROUP_NAME = re.compile(r"[a-z][a-z0-9]*")
# An extra workflow of test/ci-groups.toml: a file name of .github/workflows/ other than the
# installed CI.yml, Documenter.yml and TagBot.yml, in any case, because APFS finds `ci.yml` as CI.yml.
WORKFLOW_NAME = re.compile(r"(?!(?i:CI|Documenter|TagBot)\.yml$)[A-Za-z0-9_-]+\.yml")


@dataclasses.dataclass(frozen=True)
class GroupFile:
    """A repository's test/ci-groups.toml, as CI.yml's `groups` job reads it: its groups, whether
    each group runs as a job of its own (`split`), the groups that a pull request, a merge group
    and a push to a branch run on ONCE_ENTRY alone (`once`), and the extra workflows that it names,
    as paths in .github/workflows/."""

    groups: tuple[str, ...]
    split: bool
    once: tuple[str, ...]
    workflows: tuple[pathlib.Path, ...]


def group_file(repo: pathlib.Path) -> GroupFile | None:
    """The repository's test/ci-groups.toml, parsed once, or None where it has none. A file that is
    not TOML, or whose `groups`, `split`, `once` or `workflows` is not in form, is a HarnessError;
    the keys are judged in that order."""
    path = repo / "test" / "ci-groups.toml"
    if not path.is_file():
        return None
    try:
        data = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as e:
        raise HarnessError(f"{path}: not valid TOML: {e}") from e
    groups = ci_groups(path, data)
    split, once = ci_plan(path, data, groups)
    return GroupFile(tuple(groups), split, tuple(once), tuple(ci_workflows(repo, path, data)))


def ci_groups(path: pathlib.Path, data: dict[str, object]) -> list[str]:
    """The groups of the group file at `path`, whose table is `data`. A `groups` that is not a list
    of distinct group names, which CI.yml's `groups` job refuses too, is a HarnessError."""
    value: object = data.get("groups")
    items = cast("list[object]", value) if isinstance(value, list) else []
    groups = [g for g in items if isinstance(g, str) and GROUP_NAME.fullmatch(g)]
    if not groups or len(groups) != len(items) or len(set(groups)) != len(groups):
        raise HarnessError(f"{path}: `groups` is not a list of distinct group names")
    return groups


def ci_workflows(repo: pathlib.Path, path: pathlib.Path, data: dict[str, object]) -> list[pathlib.Path]:
    """The extra workflows that the group file at `path`, whose table is `data`, names in
    `workflows`, such as Metal.yml, as paths in the repository's .github/workflows/; none without
    the key. A value that is not a list of distinct WORKFLOW_NAMEs, a name that is not a file
    there, or a workflow that does not run on every pull request and every merge group is a
    HarnessError."""
    value: object = data.get("workflows", [])
    items = cast("list[object]", value) if isinstance(value, list) else None
    names = [w for w in items or [] if isinstance(w, str) and WORKFLOW_NAME.fullmatch(w)]
    if items is None or len(names) != len(items) or len(set(names)) != len(names):
        raise HarnessError(f"{path}: `workflows` is not a list of distinct workflow file names")
    files = [repo / ".github" / "workflows" / w for w in names]
    missing = [f.name for f in files if not f.is_file()]
    if missing:
        raise HarnessError(f"{path}: `workflows` names {', '.join(missing)}, not in .github/workflows/")
    # A required check that never reports leaves every pull request or merge group pending, so a
    # named workflow runs on every pull request (no filter of paths or branches) and every merge
    # group.
    for f in files:
        if not runs_on_every_pull_request(f):
            raise HarnessError(
                f"{path}: `workflows` names {f.name}, which does not run on every pull request"
            )
        if not runs_on_every_merge_group(f):
            raise HarnessError(f"{path}: `workflows` names {f.name}, which does not run on every merge group")
    return files


def _workflow_triggers(path: pathlib.Path) -> object:
    """The `on:` triggers of the workflow at `path`. YAML 1.1 reads an unquoted `on` key as `True`
    and a quoted `"on"` key as `"on"`."""
    import yaml  # noqa: PLC0415 -- only workflow YAML checks need PyYAML

    try:
        data: object = yaml.safe_load(path.read_text())
    except yaml.YAMLError as e:
        raise HarnessError(f"{path}: not valid YAML") from e
    if not isinstance(data, dict):
        return None
    mapping = cast("dict[object, object]", data)
    return mapping[True] if True in mapping else mapping.get("on")


def runs_on_every_pull_request(path: pathlib.Path) -> bool:
    """Whether the workflow at `path` has a `pull_request` trigger without `paths`, `paths-ignore`,
    `branches` or `branches-ignore` under `on` (`True` or `"on"`). Paired with
    `runs_on_every_merge_group` in `ci_workflows` so extra workflows run on both pull requests and
    merge groups."""
    triggers = _workflow_triggers(path)
    if isinstance(triggers, str | list):
        return "pull_request" in cast("str | list[object]", triggers)
    if not isinstance(triggers, dict):
        return False
    table = cast("dict[object, object]", triggers)
    if "pull_request" not in table:
        return False
    pr: object = table["pull_request"]
    filters = ("paths", "paths-ignore", "branches", "branches-ignore")
    return pr is None or (isinstance(pr, dict) and not any(k in pr for k in filters))


def runs_on_every_merge_group(path: pathlib.Path) -> bool:
    """Whether the workflow at `path` has an unconditional `merge_group` trigger under `on`
    (`True` or `"on"`): a list containing `"merge_group"`, or a mapping containing `"merge_group"`
    whose value is `None`, `{}`, or `{"types": t}` where `t` is a list containing
    `"checks_requested"` with no other keys."""
    triggers = _workflow_triggers(path)
    if isinstance(triggers, list):
        return "merge_group" in cast("list[object]", triggers)
    if not isinstance(triggers, dict):
        return False
    table = cast("dict[object, object]", triggers)
    if "merge_group" not in table:
        return False
    mg: object = table["merge_group"]
    if mg is None:
        return True
    if not isinstance(mg, dict):
        return False
    mg_table = cast("dict[object, object]", mg)
    types: object = mg_table.get("types")
    return not mg_table or (
        mg_table.keys() == {"types"}
        and isinstance(types, list)
        and "checks_requested" in cast("list[object]", types)
    )


def ci_plan(path: pathlib.Path, data: dict[str, object], groups: list[str]) -> tuple[bool, list[str]]:
    """The `split` and `once` of the group file at `path`, whose table is `data` and whose groups
    are `groups`, judged as CI.yml's `groups` job judges them: `split` is true or false, and true
    where absent; `once` is a list of distinct groups of `groups` other than `core`, empty where
    absent, that does not hold every group. Any other value is a HarnessError with the job's text."""
    split: object = data.get("split", True)
    if not isinstance(split, bool):
        raise HarnessError(f"{path}: `split` is not true or false")
    value: object = data.get("once", [])
    items = cast("list[object]", value) if isinstance(value, list) else None
    once = [g for g in items or [] if isinstance(g, str) and g in groups and g != "core"]
    if items is None or len(once) != len(items) or len(set(once)) != len(once):
        raise HarnessError(f"{path}: `once` is not a list of distinct groups of `groups` other than core")
    if len(once) == len(groups):
        raise HarnessError(f"{path}: `once` holds every group of `groups`")
    return split, once


# The required check of the one entry that runs the groups of `once` on a pull request or merge
# group.
ONCE_ENTRY = "Julia 1 - ubuntu-latest - default"


# GitHub Actions permits at most 256 jobs from a matrix. The separate parser budget
# bounds local work across all jobs and extra workflows of a repository.
MAX_MATRIX_ROWS = 256
MAX_EXPANSION_WORK = 1_000_000


@dataclasses.dataclass
class ExpansionBudget:
    remaining: int = MAX_EXPANSION_WORK

    def spend(self, work: int, where: str) -> None:
        if work > self.remaining:
            raise HarnessError(f"{where}: workflow matrix expansion exceeds the shared work budget")
        self.remaining -= work


def required_checks(repo: pathlib.Path) -> list[str]:
    """The required checks of a package or an experiment: REQUIRED_CHECKS without a group file, and
    with one, the contexts of the rows of `test` and `test-other` that CI.yml's `groups` job writes
    for a pull request or a merge group, then the doctest check and the checks of each workflow that
    the file names in `workflows` (verified by `group_file` / `ci_workflows` to run on every pull
    request and merge group, and by `workflow_checks(..., merge_group=True)` to gate no job on
    `if: github.event_name == 'pull_request'`). With `split` true, each `Julia` check comes once per
    group that its entry runs, ` - <group>` at its end, as CI.yml names its jobs: every group on
    ONCE_ENTRY, and the groups outside `once` elsewhere. With `split = false`, each comes once, with
    no group."""
    plan = group_file(repo)
    if plan is None:
        return REQUIRED_CHECKS
    julia = [c for c in REQUIRED_CHECKS if c.startswith("Julia ")]
    budget = ExpansionBudget()
    extra = [c for w in plan.workflows for c in workflow_checks(w, merge_group=True, budget=budget)]
    rows = (
        [f"{c} - {g}" for c in julia for g in plan.groups if c == ONCE_ENTRY or g not in plan.once]
        if plan.split
        else julia
    )
    return [*rows, *(c for c in REQUIRED_CHECKS if c not in julia), *extra]


def targets() -> list[tuple[pathlib.Path, list[str]]]:
    """The repositories that `ci-protection` protects, in order, each with its required checks:
    each package and experiment with a CI.yml, with `required_checks`, then the Harness that runs
    the command, REPO, with HARNESS_CHECKS. The Harness comes last, so that the failure of a
    package does not hide it."""
    found = [
        (repo, required_checks(repo))
        for repo, _ in githooks.repositories()
        if (repo / ".github" / "workflows" / "CI.yml").is_file()
    ]
    return [*found, (REPO, HARNESS_CHECKS)]


# A whole value `${{ matrix.<key> }}`, and one such reference in a longer text.
MATRIX_VALUE = re.compile(r"\$\{\{\s*matrix\.([A-Za-z0-9_-]+)\s*\}\}")
# The one `if:` that a required job may carry when `merge_group` is false: it runs on every pull
# request, not on merge groups.
PULL_REQUESTS = "github.event_name == 'pull_request'"


def table(value: object, where: str, what: str) -> dict[str, object]:
    """`value` as a table with text keys; a HarnessError that names `what` otherwise."""
    if not isinstance(value, dict):
        raise HarnessError(f"{where}: {what}")
    items = cast("dict[object, object]", value).items()
    if not all(isinstance(k, str) for k, _ in items):
        raise HarnessError(f"{where}: {what}")
    return {str(k): v for k, v in items}


def matrix_size(lists: list[list[object]], where: str) -> int:
    if not lists or not all(lists):
        return 0
    size = 1
    for values in lists:
        size *= len(values)
        if size > MAX_MATRIX_ROWS:
            raise HarnessError(f"{where}: the matrix exceeds {MAX_MATRIX_ROWS} rows")
    return size


def matrix_rows(job: dict[str, object], where: str, budget: ExpansionBudget) -> list[dict[str, object]]:
    """The combinations of a job's matrix, as GitHub forms them: the product of its lists, then
    each `include` entry added to every combination whose original values it keeps, or as a
    combination of its own where it keeps none. A job without a matrix has one empty combination.
    A matrix that is an expression, has `exclude`, or exceeds the expansion limits is refused."""
    strategy = job.get("strategy")
    matrix = None if strategy is None else table(strategy, where, "the strategy is not a table").get("matrix")
    if matrix is None:
        budget.spend(1, where)
        return [{}]
    axes = table(matrix, where, "the matrix is not a table of lists")
    include = axes.pop("include", [])
    if "exclude" in axes or not isinstance(include, list):
        raise HarnessError(f"{where}: the matrix is not a table of lists")
    raw_entries = cast("list[object]", include)
    lists: list[list[object]] = []
    for value in axes.values():
        if not isinstance(value, list):
            raise HarnessError(f"{where}: the matrix is not a table of lists")
        lists.append(cast("list[object]", value))
    size = matrix_size(lists, where)
    if not size and len(raw_entries) > MAX_MATRIX_ROWS:
        raise HarnessError(f"{where}: the matrix exceeds {MAX_MATRIX_ROWS} rows")
    # Charge for both copies of the base rows, the product's input pools, and scanning
    # and merging each include entry against every original before allocating rows.
    work = 1 + size * 2 * len(lists)
    if size:
        work += sum(map(len, lists))
    budget.spend(work, where)
    for entry in raw_entries:
        keys = len(cast("dict[object, object]", entry)) if isinstance(entry, dict) else 0
        budget.spend((size + 1) * (keys + 1), where)
    entries = [table(e, where, "an include entry is not a table") for e in raw_entries]
    if not size:
        return entries
    originals = [dict(zip(axes, values, strict=True)) for values in itertools.product(*lists)]
    rows = [dict(o) for o in originals]
    for entry in entries:
        fits = [i for i, o in enumerate(originals) if all(o[k] == v for k, v in entry.items() if k in axes)]
        for i in fits:
            rows[i] |= entry
        if not fits:
            if len(rows) == MAX_MATRIX_ROWS:
                raise HarnessError(f"{where}: the matrix exceeds {MAX_MATRIX_ROWS} rows")
            rows.append(dict(entry))
    return rows


def matrix_text(value: object, where: str) -> str:
    """A matrix value as GitHub writes it into a name: text and a number as they are, a boolean in
    lower case."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str | int | float):
        return str(value)
    raise HarnessError(f"{where}: the matrix value {value!r} is not text, a number or a boolean")


def context(name: str, row: dict[str, object], where: str) -> str:
    """The context of one combination of a job: its name with each matrix reference replaced."""

    def value(m: re.Match[str]) -> str:
        if m.group(1) not in row:
            raise HarnessError(f"{where}: matrix.{m.group(1)} is not a key of the combination {row}")
        return matrix_text(row[m.group(1)], where)

    text = MATRIX_VALUE.sub(value, name)
    if "${{" in text:
        raise HarnessError(f"{where}: the name {name!r} holds an expression that this list does not read")
    return text


def warns(flag: object, row: dict[str, object], where: str) -> bool:
    """Whether `continue-on-error: flag` makes one combination a warning: `true`, `false`, or one
    matrix value that is a boolean."""
    if isinstance(flag, bool):
        return flag
    m = MATRIX_VALUE.fullmatch(flag) if isinstance(flag, str) else None
    value = row.get(m.group(1)) if m else None
    if not isinstance(value, bool):
        raise HarnessError(f"{where}: continue-on-error {flag!r} is not true, false or one matrix value")
    return value


def workflow_checks(
    path: pathlib.Path, *, merge_group: bool = False, budget: ExpansionBudget | None = None
) -> list[str]:
    """The sorted contexts of the workflow at `path` that a ruleset can require: for each job and
    each combination of its matrix, the job's name, or its ID without one, with each matrix value
    filled in, unless `continue-on-error` makes the combination a warning. When `merge_group` is
    false (the default), a job may carry no `if:` but `github.event_name == 'pull_request'`; when
    `merge_group` is true, `if: github.event_name == 'pull_request'` is refused because it does not
    run on merge groups. Any other `if:` is refused with its ID, and a file that is not YAML is
    refused with the parser's reason. It reads `jobs` only, because YAML 1.1 reads the key `on` as
    `True`. All jobs share the supplied expansion budget or a fresh one for this workflow."""
    try:
        import yaml  # noqa: PLC0415 -- only workflow YAML checks need PyYAML
    except ImportError as e:
        raise HarnessError(
            "PyYAML is not in the harness's Python environment; run harness install --apply"
        ) from e
    try:
        data: object = yaml.safe_load(path.read_text())
    except yaml.MarkedYAMLError as e:
        line = f" at line {e.problem_mark.line + 1}" if e.problem_mark else ""
        raise HarnessError(f"{path}: not valid YAML{line}: {e.problem}") from e
    except yaml.YAMLError as e:
        raise HarnessError(f"{path}: not valid YAML: {str(e).splitlines()[0]}") from e
    jobs = cast("dict[object, object]", data).get("jobs") if isinstance(data, dict) else None
    if not jobs:
        raise HarnessError(f"{path}: no jobs")
    found: set[str] = set()
    if budget is None:
        budget = ExpansionBudget()
    for job_id, value in table(jobs, str(path), "no jobs").items():
        where = f"{path}: job {job_id}"
        job = table(value, where, "the job is not a table")
        condition = job.get("if")
        if merge_group and condition == PULL_REQUESTS:
            raise HarnessError(f"{where}: `if: {condition}` does not run on merge_group")
        if condition is not None and condition != PULL_REQUESTS:
            raise HarnessError(f"{where}: `if: {condition}` is not a condition that this list reads")
        name = job.get("name", job_id)
        if not isinstance(name, str):
            raise HarnessError(f"{where}: the name {name!r} is not text")
        rows = matrix_rows(job, where, budget)
        if rows != [{}] and not MATRIX_VALUE.search(name):
            raise HarnessError(f"{where}: a matrix job whose name names no matrix value")
        found |= {
            context(name, row, where)
            for row in rows
            if not warns(job.get("continue-on-error", False), row, where)
        }
    return sorted(found)


def cmd_ci_protection(args: argparse.Namespace) -> int:
    verify_workflows()
    with github_token():
        return protect(args)


# GitHub's answer to a call that the permissions of the token do not cover, as a ruleset write
# with a token that has no Administration: write.
NOT_ACCESSIBLE = "Resource not accessible by personal access token"


def token_source() -> str:
    """The token of the gh calls, as the refusal of a write that it may not make names it."""
    if RUNNER.env is not None:
        return "the sealed secret github, ~/.config/research-harness/sealed/github.age"
    return (
        "the one that gh from the PATH chose: the wrapper ~/.local/bin/gh gives the organisation "
        "token of the owner, else GH_TOKEN, GITHUB_TOKEN or gh's login. On macOS, seal your own "
        "broad token in ~/.config/research-harness/sealed/github.age"
    )


def protect(args: argparse.Namespace) -> int:
    """Plan or write the ruleset, or the removal of classic protection, of every target."""
    changes = failed = denied = 0
    for repo, checks in targets():
        try:
            slug, branch, is_org = resolve(repo)
            if slug == "skip":
                print(f"{repo.name:<28} SKIP   {branch}")
                continue
            rid = ruleset_id(slug)
            merge_queue = repo != REPO and is_org
            todo = (
                plan_classic(slug, branch, rid, checks, merge_queue=merge_queue)
                if cast("bool", args.remove_classic)
                else plan_ruleset(slug, rid, checks, merge_queue=merge_queue)
            )
            if not todo:
                print(f"{repo.name:<28} {branch}: up to date")
                continue
            if args.apply:
                if args.remove_classic:
                    gh("api", "--method", "DELETE", f"repos/{slug}/branches/{branch}/protection")
                else:
                    apply_ruleset(slug, rid, todo, checks, merge_queue=merge_queue)
            changes += len(todo)
            print(f"{repo.name:<28} {branch}: {'done' if args.apply else 'would'}: {'; '.join(todo)}")
        except GhError as e:
            print(f"{repo.name:<28} FAILED {e}")
            failed += 1
            denied += NOT_ACCESSIBLE in str(e)
    print(f"\n{changes} change(s) {'made' if args.apply else 'to make'}, {failed} failed.")
    if denied:
        raise HarnessError(
            f"{failed} repositories failed, {denied} of them because the token has no repository "
            f"permission Administration: write; the token is {token_source()}"
        )
    if failed:
        raise HarnessError(f"{failed} repositories failed")
    return outcome(args, changes)


def register(sub: fmt.Subcommands) -> None:
    p = changing(
        sub.add_parser(
            "ci-protection",
            help="protect every default branch with a ruleset",
            description="Protect the default branch of each repository that has a CI.yml, and "
            "then of the Harness itself with the jobs of its test.yml, with a "
            "GitHub ruleset named `main`, and turn on auto-merge and the deletion of "
            "merged branches. Without --apply it prints what would change and exits 1 "
            "when something would; --apply writes through `gh api`. It refuses unless "
            "verify-workflows.jl passes; run it in your own terminal.",
        )
    )
    p.add_argument(
        "--remove-classic",
        action="store_true",
        help="delete classic branch protection where the ruleset is right",
    )
    p.set_defaults(run=cmd_ci_protection)
