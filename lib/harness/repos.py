"""The repositories of the research tree: clone them from a table, and pull, push, sync and report
them as one set.

    harness clone [SELECTION ...] [--apply]
    harness repos status [SELECTION ...] [--no-fetch] [--no-prs]
    harness repos pull [SELECTION ...] [--apply]
    harness repos push [SELECTION ...] [--apply] [--no-verify] [--include-topic-branches]
    harness repos sync [SELECTION ...] [--apply] [--no-verify] [--include-topic-branches]

The table. `repositories.toml` beside the profile, else $RESEARCH_HARNESS_REPOSITORIES, names
each repository of the tree and its clone URL; `examples/repositories.toml` shows the form. A
top-level key of FIXED names a fixed repository, whose directory is the key in title case:
`knowledge = "<url>"` is `Knowledge/`. A table of GROUPS names a group directory the same way, and
each key in it a directory there: `[papers]` with `"A Title" = "<url>"` is `Papers/A Title/`. The
research root is $RESEARCH_ROOT, else ~/Research. Only `clone` needs the table: without it, the
other subcommands take each git repository directly below the group directories, and the fixed
repositories that exist.

The selection is a group (`packages`) or a fixed name (`knowledge`), in any case, one or more.
Without one, `clone`, `status` and `pull` take every group and every fixed repository, and `push`
and `sync` take Packages and Experiments only.

clone. Clones each repository of the table that has no directory yet. A directory that exists
and is not a clone of its URL stops the run before the first clone; nothing is cloned. Two URLs
are the same when they agree without a trailing `/` and `.git`. A new clone has no git hooks and
no workspace trust: the subcommand names the `--apply` runs that give them.

status. Fetches every repository with an origin, in parallel, then prints one line each: the
branch, the commits ahead of and behind its upstream, the changed tracked files, and the open
pull requests (`gh` for github.com, `glab` for any other host). It also names a repository of the
table that is not cloned, a git repository in a group directory that the table does not list, a
repository with no origin, and an origin that is not the table's URL. `--no-fetch` reads the
remote-tracking refs as the last fetch left them; `--no-prs` asks no host.

pull. Fetches, then fast-forwards each branch that is behind its upstream (`git merge
--ff-only`). It skips a branch with no upstream, one that has diverged from it, and one whose
incoming commits change a file with local changes; a local change to any other file stays as it
is. A local change whose content already equals the upstream's is no clash: the fast-forward
drops it and writes the same content. The dry run fetches too: a fetch changes no working tree.

push. Fetches, then pushes each branch that is ahead of its upstream, one repository at a time,
and checks both the exit status and the remote ref (`git ls-remote`). It skips a
branch that is also behind, and a branch that is not the default branch unless
--include-topic-branches: a commit on a topic branch does not reach the required checks.

Where to run push. Run it yourself, in your own terminal, and expect it to take hours. Not from
an agent session: a tool call is capped at ten minutes, and the pre-push hook runs a full suite
per repository — a few minutes in most, 10–30 in the large packages. Killing it mid-test orphans
the Julia child, which then invalidates precompile caches for days. The pushes run in sequence,
never in parallel: the packages depend on each other, and two test runs that load the same
package with different CacheFlags invalidate each other's precompiled images. The failure reads
as a cascade of MethodErrors that look exactly like broken code.

When to use --no-verify. The pre-push hook runs the full suite when pushing to main or master:
the right gate for a source change. For a change that touches no Julia source — a workflow, a
README, a CHANGELOG — the suite says nothing about the change, and CI runs on the push anyway. It
is NOT appropriate when the push contains Julia source or a [compat] change. The dry run names the
`.jl` files of each push. A repository whose main does not load cannot pass its suite, and
without --no-verify its push is refused.

sync. pull, then push, with the same selection and options.
"""

import concurrent.futures
import os
import pathlib
import shutil
import subprocess
import sys
import tomllib
import unicodedata
from typing import Any, cast
from urllib.parse import urlparse

from . import HarnessError, changing, outcome
from . import profile as profile_module
from .githooks import git, research_root

GROUPS = ["packages", "experiments", "papers", "books", "talks", "projects", "reports"]
# Not `githooks.WIKI_REPOSITORIES`: that list names the repositories that get the wiki-lint hook.
FIXED = ["knowledge", "environment", "tasks", "library", "latex", "formal"]
PUSH_DEFAULT = ["packages", "experiments"]
# The parallel fetches and pull-request queries.
WORKERS = 8


def table_path(args):
    """The table: $RESEARCH_HARNESS_REPOSITORIES, else repositories.toml beside the profile."""
    if os.environ.get("RESEARCH_HARNESS_REPOSITORIES"):
        return pathlib.Path(os.environ["RESEARCH_HARNESS_REPOSITORIES"])
    return profile_module.location(args.profile).parent / "repositories.toml"


def directory(key):
    """The directory of a group or a fixed repository: its key in title case."""
    return key.capitalize()


def check_name(path, name):
    """Refuse a directory name that leaves its group directory or hides itself."""
    if not name or "/" in name or "\\" in name or name.startswith("."):
        raise HarnessError(f"{path}: {name!r} is not a directory name")


def load_table(path):
    """[(selector, directory relative to the root, url)] of the table at `path`, in table order."""
    try:
        data = tomllib.loads(path.read_text())
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise HarnessError(f"{path}: {e}") from None
    rows = []
    for key, value in data.items():
        if key in FIXED and isinstance(value, str):
            rows.append((key, directory(key), value))
        elif key in GROUPS and isinstance(value, dict):
            for name, url in value.items():
                check_name(path, name)
                if not isinstance(url, str):
                    raise HarnessError(f"{path}: [{key}] {name!r} is not a URL string")
                rows.append((key, f"{directory(key)}/{name}", url))
        else:
            raise HarnessError(
                f"{path}: {key!r} is neither a fixed repository ({', '.join(FIXED)}) with a URL "
                f"nor a group ({', '.join(GROUPS)}) with a table"
            )
    return rows


def selectors(selection, default):
    """The selection in lower case, checked; `default` when it is empty."""
    chosen = [s.lower() for s in selection] or default
    for s in chosen:
        if s not in GROUPS + FIXED:
            raise HarnessError(f"unknown selection {s!r}; one of {', '.join(GROUPS + FIXED)}")
    return chosen


def is_clone(path):
    return (path / ".git").exists()


def same_url(a, b):
    def bare(url):
        url = url.rstrip("/")
        return url[:-4] if url.endswith(".git") else url

    return bare(a) == bare(b)


def origin(path):
    return git(path, "config", "--get", "remote.origin.url").stdout.strip()


class Entry:
    """One repository of the selection: `name` relative to the root, its `path`, the table's `url`
    (None when the table does not list it) and whether a table was read at all."""

    name: str
    url: str | None
    tabled: bool
    path: pathlib.Path

    def __init__(self, name, url, tabled):
        self.name, self.url, self.tabled = name, url, tabled
        self.path = research_root() / name


def entries(args, selection, default):
    """The repositories of the selection: the table's rows, then each git repository of a selected
    group directory that the table does not list. Without a table, every git repository that
    exists in the selection."""
    chosen = selectors(selection, default)
    path = table_path(args)
    rows = load_table(path) if path.is_file() else []
    found = [Entry(name, url, True) for key, name, url in rows if key in chosen]
    # A file system can store a name decomposed (macOS keeps é as e and a combining accent), so
    # names compare in NFC.
    listed = {unicodedata.normalize("NFC", e.name) for e in found}
    for key in chosen:
        if key in FIXED:
            if directory(key) not in listed and is_clone(research_root() / directory(key)):
                found.append(Entry(directory(key), None, bool(rows)))
            continue
        base = research_root() / directory(key)
        if base.is_dir():
            for d in sorted(base.iterdir()):
                name = f"{directory(key)}/{d.name}"
                if d.is_dir() and is_clone(d) and unicodedata.normalize("NFC", name) not in listed:
                    found.append(Entry(name, None, bool(rows)))
    return found


def width(found):
    """The width of the name column: the longest name up to 48 characters; a longer name shifts its
    own line only."""
    return min(max([len(e.name) for e in found] + [20]), 48) + 2


def fetch_all(found):
    """Fetch every cloned repository with an origin, in parallel: {name: error line} of each failure."""
    targets = [e for e in found if is_clone(e.path) and origin(e.path)]

    def one(e):
        p = git(e.path, "fetch", "--quiet", "--prune", "origin")
        return e.name, (p.stderr.strip().splitlines() or [f"exit {p.returncode}"])[
            -1
        ] if p.returncode else None

    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        return {name: error for name, error in pool.map(one, targets) if error}


def state(path):
    """(branch or None, upstream or None, ahead, behind, changed tracked files) of a clone."""
    branch = git(path, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip() or None
    upstream = git(path, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}").stdout.strip() or None
    ahead = behind = 0
    if upstream:
        counts = git(path, "rev-list", "--left-right", "--count", "HEAD...@{u}").stdout.split()
        ahead, behind = (int(counts[0]), int(counts[1])) if len(counts) == 2 else (0, 0)
    changed = len(git(path, "status", "--porcelain", "--untracked-files=no").stdout.splitlines())
    return branch, upstream, ahead, behind, changed


def overlap(path: pathlib.Path) -> tuple[list[str], list[str]]:
    """The changed tracked files of a clone that the commits of its upstream also change, as
    (clash, same): `same` holds those whose working-tree content already equals the upstream's."""
    local = set(git(path, "diff", "--name-only", "HEAD").stdout.split("\n")) - {""}
    incoming = set(git(path, "diff", "--name-only", "HEAD", "@{u}").stdout.split("\n"))
    differ = set(git(path, "diff", "--name-only", "@{u}").stdout.split("\n"))
    both = local & incoming
    return sorted(both & differ), sorted(both - differ)


def default_branch(path):
    return (
        git(path, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
        .stdout.strip()
        .removeprefix("origin/")
    )


def open_prs(url):
    """The numbers of the open pull requests of `url`, as text: `gh` for github.com, `glab` for any
    other host. None when the host cannot be asked."""
    parsed = urlparse(url if "://" in url else "ssh://" + url.replace(":", "/", 1))
    project = parsed.path.strip("/").removesuffix(".git")
    if parsed.hostname == "github.com":
        command = [
            "gh",
            "pr",
            "list",
            "-R",
            f"github.com/{project}",
            "--state",
            "open",
            "--json",
            "number",
            "--jq",
            ".[].number",
        ]
    else:
        command = [
            "glab",
            "mr",
            "list",
            "-R",
            f"https://{parsed.hostname}/{project}",
            "-F",
            "json",
            "--jq",
            ".[].iid",
        ]
    try:
        p = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
    except OSError, subprocess.TimeoutExpired:
        return None
    return p.stdout.split() if p.returncode == 0 else None


def cmd_clone(args):
    path = table_path(args)
    if not path.is_file():
        raise HarnessError(f"no repository table at {path}; examples/repositories.toml shows the form")
    found = [e for e in entries(args, args.selection, GROUPS + FIXED) if e.url]
    w = width(found)
    todo: list[Entry] = []
    blocked: list[Entry] = []
    for e in found:
        if is_clone(e.path) and same_url(origin(e.path), e.url):
            continue
        if e.path.exists() or e.path.is_symlink():
            have = origin(e.path) if is_clone(e.path) else ""
            print(f"{e.name:<{w}} IN THE WAY: not a clone of {e.url}" + (f" (origin {have})" if have else ""))
            blocked.append(e)
        else:
            todo.append(e)
    if blocked:
        raise HarnessError(
            f"{len(blocked)} directories are in the way; move them, then run again. Nothing is cloned"
        )
    failed = 0
    for e in todo:
        if not args.apply:
            print(f"{e.name:<{w}} would clone {e.url}")
            continue
        print(f"{e.name:<{w}} cloning {e.url} ...", end="", flush=True)
        e.path.parent.mkdir(parents=True, exist_ok=True)
        # `found` holds only the entries with a url.
        url = cast(str, e.url)
        p = subprocess.run(
            ["git", "clone", "--quiet", url, str(e.path)],  # noqa: S607 -- git runs from PATH
            capture_output=True,
            text=True,
            check=False,
            timeout=300,
        )
        if p.returncode == 0:
            print(" done")
        else:
            print(f" FAILED (rc={p.returncode})")
            for line in p.stderr.splitlines()[-6:]:
                print("      " + line)
            failed += 1
    done = len(todo) - failed
    print(
        f"\n{len(found)} repositories in the table, {len(found) - len(todo)} cloned already, "
        f"{done if args.apply else len(todo)} {'cloned' if args.apply else 'to clone'}"
        + (f", {failed} failed." if failed else ".")
    )
    if args.apply and done:
        print(
            "Next: a new clone has no git hooks and no workspace trust. Run\n"
            "    harness githooks --apply\n    harness wiki-lint-hook --apply\n    harness trust --apply"
        )
    if failed:
        raise HarnessError(f"{failed} clones failed")
    return outcome(args, len(todo))


def cmd_status(args):
    found = entries(args, args.selection, GROUPS + FIXED)
    w = width(found)
    errors = {} if args.no_fetch else fetch_all(found)
    prs: dict[str, list[str] | None] = {}
    if not args.no_prs:
        asked = [e for e in found if is_clone(e.path) and origin(e.path)]
        with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
            prs = dict(zip([e.name for e in asked], pool.map(lambda e: open_prs(origin(e.path)), asked)))
    print(f"{'repository':<{w}} {'branch':<16} {'ahead':>5} {'behind':>6} {'changed':>7}  open PRs")
    for e in found:
        if not is_clone(e.path):
            print(f"{e.name:<{w}} MISSING: in the table, not cloned (harness clone --apply)")
            continue
        branch, upstream, ahead, behind, changed = state(e.path)
        notes = []
        url = origin(e.path)
        if not url:
            notes.append("no origin")
        elif e.url and not same_url(url, e.url):
            notes.append(f"origin {url} is not the table's {e.url}")
        if e.tabled and not e.url:
            notes.append("not in the table")
        if url and not upstream:
            notes.append("no upstream")
        if e.name in errors:
            notes.append(f"fetch failed: {errors[e.name]}")
        if args.no_prs or not url:
            numbers = ""
        else:
            listed = prs.get(e.name)
            numbers = "?" if listed is None else " ".join(f"#{n}" for n in listed) or "-"
        line = (
            f"{e.name:<{w}} {branch or '(detached)':<16} {ahead if upstream else '':>5} "
            f"{behind if upstream else '':>6} {changed or '':>7}  {numbers}"
        )
        print(line.rstrip() + ("   " + "; ".join(notes) if notes else ""))
    return 0


def pull(args, found: list[Entry]):
    """Fast-forward each repository behind its upstream: (planned, failed)."""
    w = width(found)
    errors = fetch_all(found)
    planned = failed = uptodate = skipped = 0
    for e in found:
        if not is_clone(e.path):
            continue
        branch, upstream, ahead, behind, changed = state(e.path)
        if e.name in errors:
            print(f"{e.name:<{w}} SKIP   fetch failed: {errors[e.name]}")
            skipped += 1
        elif not upstream:
            print(f"{e.name:<{w}} SKIP   {branch or 'detached HEAD'} has no upstream")
            skipped += 1
        elif behind == 0:
            uptodate += 1
        elif ahead:
            print(f"{e.name:<{w}} SKIP   {ahead} ahead of and {behind} behind {upstream}: diverged")
            skipped += 1
        elif changed and (clash := overlap(e.path)[0]):
            print(f"{e.name:<{w}} SKIP   the incoming commits change local changes: {' '.join(clash[:3])}")
            skipped += 1
        else:
            planned += 1
            same = overlap(e.path)[1] if changed else []
            note = f"; drops the local changes equal to it: {' '.join(same[:3])}" if same else ""
            if not args.apply:
                print(f"{e.name:<{w}} would fast-forward {behind} commit(s) from {upstream}{note}")
                continue
            # `merge --ff-only` refuses an unstaged change even when it equals the incoming
            # content, so reset each such file to HEAD first: the fast-forward writes it back.
            p = (
                git(e.path, "restore", "--source=HEAD", "--staged", "--worktree", "--", *same)
                if same
                else None
            )
            if p is None or p.returncode == 0:
                p = git(e.path, "merge", "--ff-only", "--quiet", "@{u}")
            if p.returncode == 0:
                print(f"{e.name:<{w}} fast-forwarded {behind} commit(s) from {upstream}{note}")
            else:
                print(
                    f"{e.name:<{w}} FAILED (rc={p.returncode}): {(p.stderr.strip().splitlines() or [''])[-1]}"
                )
                failed += 1
    done = planned - failed
    print(
        f"\npull: {done if args.apply else planned} {'fast-forwarded' if args.apply else 'to fast-forward'}, "
        f"{uptodate} up to date, {skipped} skipped" + (f", {failed} failed." if failed else ".")
    )
    return planned, failed


PUSH_OK_FLAGS = frozenset({" ", "+", "*", "="})
PORCELAIN_FIELDS = 3


def _git_config(repo_path: pathlib.Path, key: str) -> str:
    """Return the trimmed Git config value for `key`, or an empty string if unset."""
    res = git(repo_path, "config", "--get", key)
    return res.stdout.strip() if res.returncode == 0 else ""


def _push_remote(repo_path: pathlib.Path, branch: str, upstream: str) -> str:
    """Return the remote name that `git push` targets for `branch`."""
    return (
        _git_config(repo_path, f"branch.{branch}.pushRemote")
        or _git_config(repo_path, "remote.pushDefault")
        or _git_config(repo_path, f"branch.{branch}.remote")
        or upstream.partition("/")[0]
    )


def _porcelain_pushed_refs(stdout: str, branch: str) -> list[str]:
    """Return destination refs updated for `branch` from `git push --porcelain` stdout.

    Return an empty list if no line matches `branch` (or `HEAD`) or if any matching line
    carries a non-success flag (such as `!` or `-`) or an empty destination ref.
    """
    sources = (f"refs/heads/{branch}", "HEAD")
    refs: list[str] = []
    for line in stdout.split("\n"):
        parts = line.split("\t", PORCELAIN_FIELDS - 1)
        if len(parts) != PORCELAIN_FIELDS:
            continue
        flag, mapping, _summary = parts
        src, sep, dst = mapping.partition(":")
        if not sep or src not in sources:
            continue
        if flag not in PUSH_OK_FLAGS or not dst:
            return []
        refs.append(dst)
    return refs


def _remote_sha(repo_path: pathlib.Path, remote_name: str, remote_ref: str) -> str:
    """Return the commit SHA of `remote_ref` on `remote_name`, or an empty string."""
    ls = git(repo_path, "ls-remote", remote_name, remote_ref)
    if ls.returncode != 0:
        return ""
    for line in ls.stdout.split("\n"):
        sha, sep, ref = line.partition("\t")
        if sep and ref == remote_ref:
            return sha.strip()
    return ""


def push(args, found):
    """Push each repository ahead of its upstream, one at a time: (planned, failed)."""
    w = width(found)
    errors = fetch_all(found)
    planned = pushed = uptodate = skipped = failed = 0
    for e in found:
        if not is_clone(e.path):
            continue
        branch, upstream, ahead, behind, _ = state(e.path)
        if e.name in errors:
            print(f"{e.name:<{w}} SKIP   fetch failed: {errors[e.name]}")
            skipped += 1
            continue
        if not upstream:
            print(f"{e.name:<{w}} SKIP   {branch or 'detached HEAD'} has no upstream")
            skipped += 1
            continue
        if ahead == 0:
            uptodate += 1
            continue
        if behind:
            print(f"{e.name:<{w}} SKIP   {behind} commits behind {upstream} - pull or rebase first")
            skipped += 1
            continue
        default = default_branch(e.path)
        if default and branch != default and not args.include_topic_branches:
            print(f"{e.name:<{w}} SKIP   on {branch}, not the default branch {default}")
            print(
                f"{'':<{w + 1}}{ahead} commit(s) would land on a topic branch; pass --include-topic-branches to push anyway"
            )
            skipped += 1
            continue
        src = " ".join(
            git(e.path, "diff", "--name-only", f"{upstream}..HEAD", "--", "*.jl").stdout.split()[:3]
        )
        planned += 1
        if not args.apply:
            print(
                f"{e.name:<{w}} would push {ahead} commit(s) to {upstream}"
                + (f"   .jl touched: {src}" if src else "")
            )
            continue
        if src and args.no_verify:
            print(f"{e.name:<{w}} NOTE   .jl files in this push, and the hooks are skipped: {src}")
        print(f"{e.name:<{w}} pushing {ahead} commit(s)...", end="", flush=True)
        git_program = shutil.which("git") or "git"
        repo_path = cast("pathlib.Path", e.path)
        no_verify = bool(cast("Any", args).no_verify)
        p = subprocess.run(  # no timeout: pre-push suites run 10-30 minutes
            [
                git_program,
                "-C",
                str(repo_path),
                "push",
                "--porcelain",
                *(["--no-verify"] if no_verify else []),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        remote_name = _push_remote(repo_path, cast("str", branch), upstream)
        head = git(repo_path, "rev-parse", "HEAD")
        local = head.stdout.strip() if head.returncode == 0 else ""
        pushed_refs = _porcelain_pushed_refs(p.stdout, cast("str", branch))
        if (
            p.returncode == 0
            and pushed_refs
            and all(
                local and local == _remote_sha(repo_path, remote_name, remote_ref)
                for remote_ref in pushed_refs
            )
        ):
            print(" done")
            pushed += 1
        else:
            print(f" FAILED (rc={p.returncode})")
            for line in (p.stdout + p.stderr).splitlines()[-12:]:
                print("      " + line)
            failed += 1
    print(
        f"\npush: {pushed if args.apply else planned} {'pushed' if args.apply else 'to push'}, "
        f"{uptodate} up to date, {skipped} skipped" + (f", {failed} failed." if failed else ".")
    )
    return planned, failed


def finish(args, planned, failed):
    if failed:
        raise HarnessError(f"{failed} failed")
    return outcome(args, planned)


def cmd_pull(args):
    return finish(args, *pull(args, entries(args, args.selection, GROUPS + FIXED)))


def cmd_push(args):
    return finish(args, *push(args, entries(args, args.selection, PUSH_DEFAULT)))


def cmd_sync(args):
    found = entries(args, args.selection, PUSH_DEFAULT)
    pulled, pull_failed = pull(args, found)
    pushed, push_failed = push(args, found)
    return finish(args, pulled + pushed, pull_failed + push_failed)


def register(sub):
    choices = ", ".join(GROUPS + FIXED)
    p = changing(
        sub.add_parser(
            "clone",
            help="clone the repositories of the research tree from repositories.toml",
            description="Clone each repository of repositories.toml (beside the profile) that "
            "has no directory yet. Without --apply it lists the clones and exits 1 "
            "when there is one; --apply clones. A directory in the way stops the "
            "run before the first clone.",
        )
    )
    p.add_argument(
        "selection",
        nargs="*",
        metavar="SELECTION",
        help=f"a group or fixed repository: {choices}; none means all",
    )
    p.set_defaults(run=cmd_clone)

    repos = sub.add_parser(
        "repos",
        help="report, pull, push or sync the repositories of the research tree",
        description="Work on the git repositories of the research tree as one set: those of "
        "repositories.toml, or each git repository below the group directories.",
    )
    actions = repos.add_subparsers(dest="action", metavar="<action>", required=True)

    def selection(parser, default):
        parser.add_argument(
            "selection",
            nargs="*",
            metavar="SELECTION",
            help=f"a group or fixed repository: {choices}; none means {default}",
        )
        return parser

    p = selection(
        actions.add_parser(
            "status",
            help="branch, ahead, behind, changes and open pull requests",
            description="Fetch every repository, then print its branch, the commits "
            "ahead of and behind its upstream, its changed tracked files and "
            "its open pull requests, and name each drift from the table.",
        ),
        "all",
    )
    p.add_argument("--no-fetch", action="store_true", help="read the remote-tracking refs of the last fetch")
    p.add_argument("--no-prs", action="store_true", help="ask no host for open pull requests")
    p.set_defaults(run=cmd_status)

    p = selection(
        changing(
            actions.add_parser(
                "pull",
                help="fast-forward every repository behind its upstream",
                description="Fetch, then fast-forward each branch that is behind "
                "its upstream. Without --apply it lists them and exits 1 "
                "when there is one; --apply merges --ff-only.",
            )
        ),
        "all",
    )
    p.set_defaults(run=cmd_pull)

    for name, run, text in (
        ("push", cmd_push, "push every repository ahead of its upstream, one at a time"),
        ("sync", cmd_sync, "pull, then push"),
    ):
        p = selection(
            changing(
                actions.add_parser(
                    name,
                    help=text,
                    description=f"{text[0].upper()}{text[1:]}. Without --apply it "
                    "lists the plan and exits 1 when there is something "
                    "to do; --apply does it. The pre-push hook can run a "
                    "full suite per repository, so run it in your own "
                    "terminal.",
                )
            ),
            "packages and experiments",
        )
        p.add_argument(
            "--no-verify",
            "--skip-hooks",
            dest="no_verify",
            action="store_true",
            help="push with --no-verify: no pre-push suite",
        )
        p.add_argument(
            "--include-topic-branches",
            action="store_true",
            help="also push a branch that is not the default branch",
        )
        p.set_defaults(run=run)


def selftest():
    """The table, the selection, `clone`, `status`, `pull`, `push` and the pull-request query, on
    scratch remotes below a temporary directory."""
    import argparse
    import contextlib
    import io
    import tempfile
    from unittest import mock

    from .sweep import GIT
    from .wikilint import PATH_PREFIXES

    results = []

    def check(ok, label):
        results.append(ok)
        print(f"{'ok ' if ok else 'BAD'}  repos: {label}")

    def raises(f):
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                f()
        except HarnessError:
            return True
        return False

    def quiet(f, *a):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = f(*a)
        return code, out.getvalue()

    def args(**kw):
        return argparse.Namespace(
            **(
                {
                    "profile": None,
                    "selection": [],
                    "apply": False,
                    "no_fetch": False,
                    "no_prs": True,
                    "no_verify": False,
                    "include_topic_branches": False,
                }
                | kw
            )
        )

    def run(*command: str, cwd: pathlib.Path | None = None) -> None:
        subprocess.run(command, cwd=cwd, check=True, capture_output=True, timeout=60)

    with (
        tempfile.TemporaryDirectory() as tmp,
        mock.patch.dict(
            os.environ,
            GIT
            | {
                "RESEARCH_ROOT": f"{tmp}/Research",
                "RESEARCH_HARNESS_REPOSITORIES": f"{tmp}/repositories.toml",
            },
        ),
    ):
        tmp = pathlib.Path(tmp)
        root, table = tmp / "Research", tmp / "repositories.toml"

        def remote(name):
            """A bare remote with one commit on main; a work clone of it in tmp/work/<name>."""
            run("git", "init", "-q", "--bare", "-b", "main", str(tmp / "remotes" / f"{name}.git"))
            work = tmp / "work" / name
            run("git", "clone", "-q", str(tmp / "remotes" / f"{name}.git"), str(work))
            (work / "readme").write_text("readme")
            run("git", "add", "readme", cwd=work)
            commit(work, "one")
            run("git", "push", "-q", "origin", "HEAD:main", cwd=work)
            return str(tmp / "remotes" / f"{name}.git")

        def commit(repo, text):
            (repo / "file").write_text(text)
            run("git", "add", "file", cwd=repo)
            run("git", "commit", "-q", "-m", text, cwd=repo)

        urls = {name: remote(name) for name in ("knowledge", "alpha", "paper")}
        body = (
            f'knowledge = "{urls["knowledge"]}"\n\n[packages]\nAlpha = "{urls["alpha"]}"\n\n'
            f'[papers]\n"A Title" = "{urls["paper"]}"\n'
        )
        table.write_text(body)

        check(len(load_table(table)) == 3, "the table gives one row per repository")
        for bad, label in (
            ('wiki = "x"\n', "an unknown key"),
            ('[packages]\n"../up" = "x"\n', "a name with a /"),
            ("[packages]\nAlpha = 1\n", "a URL that is not a string"),
        ):
            (tmp / "bad.toml").write_text(bad)
            check(raises(lambda: load_table(tmp / "bad.toml")), f"{label} is refused")
        check(raises(lambda: selectors(["slides"], GROUPS)), "an unknown selection is refused")
        unknown = [k for k in GROUPS + FIXED if f"{directory(k)}/" not in PATH_PREFIXES]
        check(not unknown, f"wiki-lint knows the directory of each group and fixed repository: {unknown}")

        code, _ = quiet(cmd_clone, args())
        check(code == 1 and not root.exists(), "the clone dry run plans and writes nothing")
        code, _ = quiet(cmd_clone, args(selection=["Papers"], apply=True))
        check(
            code == 0 and is_clone(root / "Papers" / "A Title") and not (root / "Packages").exists(),
            "a selection clones its group only",
        )
        quiet(cmd_clone, args(apply=True))
        code, _ = quiet(cmd_clone, args())
        check(
            code == 0 and is_clone(root / "Knowledge") and is_clone(root / "Packages" / "Alpha"),
            "after --apply the dry run has nothing to do",
        )

        (root / "Packages" / "Beta").mkdir()
        table.write_text(
            body.replace("\n\n[papers]", f'\nBeta = "{urls["alpha"]}"\nGamma = "{urls["alpha"]}"\n\n[papers]')
        )
        check(
            raises(lambda: cmd_clone(args(apply=True))) and not (root / "Packages" / "Gamma").exists(),
            "a directory in the way stops the run before the first clone",
        )
        (root / "Packages" / "Beta").rmdir()
        table.write_text(body.replace("\n\n[papers]", '\nGone = "/nonexistent"\n\n[papers]'))

        commit(tmp / "work" / "alpha", "two")
        run("git", "push", "-q", "origin", "HEAD:main", cwd=tmp / "work" / "alpha")
        commit(root / "Knowledge", "local")
        run("git", "init", "-q", str(root / "Packages" / "Stray"))
        code, out = quiet(cmd_status, args())
        lines = {line.split()[0]: line for line in out.splitlines()[1:] if line.strip()}
        check(
            code == 0 and lines["Packages/Alpha"].split()[1:4] == ["main", "0", "1"],
            "status counts a commit behind",
        )
        check(lines["Knowledge"].split()[1:4] == ["main", "1", "0"], "status counts a commit ahead")
        check(
            "MISSING" in lines["Packages/Gone"]
            and "not in the table" in lines["Packages/Stray"]
            and "no origin" in lines["Packages/Stray"],
            "status names the drift from the table",
        )

        code, out = quiet(cmd_pull, args())
        check(
            code == 1 and "Packages/Alpha" in out and "Knowledge " not in out.split("pull:")[0],
            "the pull dry run plans the branch behind only",
        )
        code, _ = quiet(cmd_pull, args(apply=True))
        check(code == 0 and state(root / "Packages" / "Alpha")[3] == 0, "pull --apply fast-forwards")
        commit(tmp / "work" / "alpha", "three")
        run("git", "push", "-q", "origin", "HEAD:main", cwd=tmp / "work" / "alpha")
        (root / "Packages" / "Alpha" / "file").write_text("changed")
        code, out = quiet(cmd_pull, args(selection=["packages"]))
        check(
            code == 0 and "change local changes: file" in out,
            "pull skips incoming commits that change a local change",
        )
        (root / "Packages" / "Alpha" / "file").write_text("three")
        code, out = quiet(cmd_pull, args(selection=["packages"]))
        check(
            code == 1 and "would fast-forward" in out and "equal to it: file" in out,
            "the pull dry run plans past a local change that equals the incoming one",
        )
        code, out = quiet(cmd_pull, args(selection=["packages"], apply=True))
        check(
            code == 0
            and state(root / "Packages" / "Alpha")[3:] == (0, 0)
            and (root / "Packages" / "Alpha" / "file").read_text() == "three",
            "pull fast-forwards past a local change that equals the incoming one",
        )
        commit(tmp / "work" / "alpha", "four")
        run("git", "push", "-q", "origin", "HEAD:main", cwd=tmp / "work" / "alpha")
        (root / "Packages" / "Alpha" / "readme").write_text("changed")
        code, _ = quiet(cmd_pull, args(selection=["packages"], apply=True))
        check(
            code == 0
            and state(root / "Packages" / "Alpha")[3] == 0
            and (root / "Packages" / "Alpha" / "readme").read_text() == "changed",
            "pull fast-forwards past a local change to another file, and keeps it",
        )
        run("git", "checkout", "-q", "--", "readme", cwd=root / "Packages" / "Alpha")

        code, out = quiet(cmd_push, args(selection=["knowledge"]))
        check(code == 1 and "would push 1 commit" in out, "the push dry run plans a branch ahead")
        code, _ = quiet(cmd_push, args(selection=["knowledge"], apply=True))
        local = git(root / "Knowledge", "rev-parse", "HEAD").stdout.strip()
        check(
            code == 0
            and git(root / "Knowledge", "ls-remote", "origin", "refs/heads/main").stdout.startswith(local),
            "push --apply lands on the remote",
        )
        # Empty rev-parse / ls-remote output must never report success even if git push exited 0.
        commit(root / "Knowledge", "empty-output")
        real_git = git
        real_run = subprocess.run

        def empty_git(repo: pathlib.Path, *gargs: str, **kw: Any) -> subprocess.CompletedProcess[str]:
            if gargs == ("rev-parse", "HEAD") or gargs[:1] == ("ls-remote",):
                return subprocess.CompletedProcess(["git", *gargs], 0, "", "")
            return real_git(repo, *gargs, **kw)

        seen_push_timeouts: list[object] = []

        def record_push_run(cmd: Any, **kw: Any) -> subprocess.CompletedProcess[str]:
            if isinstance(cmd, list) and "push" in cmd:
                seen_push_timeouts.append(kw.get("timeout"))
                return subprocess.CompletedProcess(
                    cast("list[str]", cmd),
                    0,
                    "To origin\n \trefs/heads/main:refs/heads/main\t0000000..1111111\nDone\n",
                    "",
                )
            return cast("subprocess.CompletedProcess[str]", real_run(cast("Any", cmd), **kw))

        with (
            mock.patch.object(sys.modules[__name__], "git", side_effect=empty_git),
            mock.patch.object(subprocess, "run", side_effect=record_push_run),
        ):
            check(
                raises(lambda: cmd_push(args(selection=["knowledge"], apply=True))),
                "push --apply fails when local and remote refs are both empty",
            )
            check(
                seen_push_timeouts == [None],
                f"git push runs without a timeout: {seen_push_timeouts}",
            )

        # Non-zero push exit status must fail even if remote already matches local.
        def failing_push_run(cmd: Any, **kw: Any) -> subprocess.CompletedProcess[str]:
            if isinstance(cmd, list) and "push" in cmd:
                return subprocess.CompletedProcess(
                    cast("list[str]", cmd),
                    1,
                    "To origin\n \trefs/heads/main:refs/heads/main\t0000000..1111111\nDone\n",
                    "pre-push failed",
                )
            return cast("subprocess.CompletedProcess[str]", real_run(cast("Any", cmd), **kw))

        def matching_git(repo: pathlib.Path, *gargs: str, **kw: Any) -> subprocess.CompletedProcess[str]:
            if gargs[:1] == ("ls-remote",):
                sha = real_git(repo, "rev-parse", "HEAD").stdout.strip()
                ref = gargs[2] if len(gargs) > 2 else "refs/heads/main"
                return subprocess.CompletedProcess(["git", *gargs], 0, f"{sha}\t{ref}\n", "")
            return real_git(repo, *gargs, **kw)

        with (
            mock.patch.object(sys.modules[__name__], "git", side_effect=matching_git),
            mock.patch.object(subprocess, "run", side_effect=failing_push_run),
        ):
            check(
                raises(lambda: cmd_push(args(selection=["knowledge"], apply=True))),
                "push --apply fails when git push exits non-zero even if remote matches local",
            )

        # Negative porcelain outputs must fail closed even when rc=0 and ls-remote matches HEAD.
        for porcelain_out, label in (
            ("To origin\n!\trefs/heads/main:refs/heads/main\t[rejected]\nDone\n", "rejected flag"),
            ("To origin\nDone\n", "no matching ref line"),
        ):

            def bad_porcelain_run(
                cmd: Any, _out: str = porcelain_out, **kw: Any
            ) -> subprocess.CompletedProcess[str]:
                if isinstance(cmd, list) and "push" in cmd:
                    return subprocess.CompletedProcess(cast("list[str]", cmd), 0, _out, "")
                return cast("subprocess.CompletedProcess[str]", real_run(cast("Any", cmd), **kw))

            with (
                mock.patch.object(sys.modules[__name__], "git", side_effect=matching_git),
                mock.patch.object(subprocess, "run", side_effect=bad_porcelain_run),
            ):
                check(
                    raises(lambda: cmd_push(args(selection=["knowledge"], apply=True))),
                    f"push --apply fails closed on porcelain {label} even if ls-remote matches local",
                )

        # Multi-destination porcelain push must verify every matched destination ref, not only the first.
        def multi_porcelain_run(cmd: Any, **kw: Any) -> subprocess.CompletedProcess[str]:
            if isinstance(cmd, list) and "push" in cmd:
                return subprocess.CompletedProcess(
                    cast("list[str]", cmd),
                    0,
                    "To origin\n"
                    " \trefs/heads/main:refs/heads/main\t0000000..1111111\n"
                    " \trefs/heads/main:refs/heads/mirror\t0000000..1111111\n"
                    "Done\n",
                    "",
                )
            return cast("subprocess.CompletedProcess[str]", real_run(cast("Any", cmd), **kw))

        def partial_matching_git(
            repo: pathlib.Path, *gargs: str, **kw: Any
        ) -> subprocess.CompletedProcess[str]:
            if gargs[:1] == ("ls-remote",):
                ref = gargs[2] if len(gargs) > 2 else ""
                if ref == "refs/heads/main":
                    sha = real_git(repo, "rev-parse", "HEAD").stdout.strip()
                    return subprocess.CompletedProcess(["git", *gargs], 0, f"{sha}\t{ref}\n", "")
                return subprocess.CompletedProcess(["git", *gargs], 0, "", "")
            return real_git(repo, *gargs, **kw)

        with (
            mock.patch.object(sys.modules[__name__], "git", side_effect=partial_matching_git),
            mock.patch.object(subprocess, "run", side_effect=multi_porcelain_run),
        ):
            check(
                raises(lambda: cmd_push(args(selection=["knowledge"], apply=True))),
                "push --apply fails when a second matched porcelain destination ref does not match HEAD",
            )

        # Push the local commit cleanly so Knowledge stays synced for later cases.
        code, _ = quiet(cmd_push, args(selection=["knowledge"], apply=True))
        check(code == 0, "push --apply succeeds after restoring real git")

        # Non-origin upstream remote: push and ls-remote query the upstream's remote, not origin.
        alt_url = remote("upstream")
        run("git", "remote", "add", "upstream", alt_url, cwd=root / "Knowledge")
        run("git", "fetch", "-q", "upstream", cwd=root / "Knowledge")
        run("git", "checkout", "-q", "-B", "alt", "upstream/main", cwd=root / "Knowledge")
        run("git", "push", "-q", "-u", "upstream", "alt", cwd=root / "Knowledge")
        commit(root / "Knowledge", "alt-commit")
        code, _ = quiet(cmd_push, args(selection=["knowledge"], apply=True, include_topic_branches=True))
        alt_local = git(root / "Knowledge", "rev-parse", "HEAD").stdout.strip()
        alt_remote = (
            git(root / "Knowledge", "ls-remote", "upstream", "refs/heads/alt").stdout.split("\t")[0].strip()
        )
        check(
            code == 0 and alt_local == alt_remote and bool(alt_local),
            "push --apply lands on a non-origin upstream remote",
        )
        # Triangular pushRemote + push.default=current: verifies the push remote, not the fetch upstream.
        fork_url = remote("fork")
        run("git", "remote", "add", "fork", fork_url, cwd=root / "Knowledge")
        run("git", "checkout", "-q", "-B", "tri", "upstream/main", cwd=root / "Knowledge")
        run("git", "config", "branch.tri.pushRemote", "fork", cwd=root / "Knowledge")
        run("git", "config", "push.default", "current", cwd=root / "Knowledge")
        commit(root / "Knowledge", "tri-commit")
        code, _ = quiet(cmd_push, args(selection=["knowledge"], apply=True, include_topic_branches=True))
        tri_local = git(root / "Knowledge", "rev-parse", "HEAD").stdout.strip()
        tri_fork = (
            git(root / "Knowledge", "ls-remote", "fork", "refs/heads/tri").stdout.split("\t")[0].strip()
        )
        tri_upstream = (
            git(root / "Knowledge", "ls-remote", "upstream", "refs/heads/main").stdout.split("\t")[0].strip()
        )
        check(
            code == 0 and tri_local == tri_fork and bool(tri_local) and tri_upstream != tri_local,
            "push --apply verifies branch.<name>.pushRemote with push.default=current",
        )
        # Triangular remote.pushDefault with push.default=simple pushes to remote.pushDefault.
        run("git", "config", "--unset", "branch.tri.pushRemote", cwd=root / "Knowledge")
        run("git", "config", "remote.pushDefault", "fork", cwd=root / "Knowledge")
        run("git", "config", "push.default", "simple", cwd=root / "Knowledge")
        commit(root / "Knowledge", "tri-default-commit")
        code, _ = quiet(cmd_push, args(selection=["knowledge"], apply=True, include_topic_branches=True))
        tri2_local = git(root / "Knowledge", "rev-parse", "HEAD").stdout.strip()
        tri2_fork = (
            git(root / "Knowledge", "ls-remote", "fork", "refs/heads/tri").stdout.split("\t")[0].strip()
        )
        check(
            code == 0 and tri2_local == tri2_fork and bool(tri2_local),
            "push --apply verifies remote.pushDefault in a triangular simple workflow",
        )
        run("git", "config", "--unset", "remote.pushDefault", cwd=root / "Knowledge")
        # Topic branch tracking origin/main with push.default=current pushes to origin/cur, not origin/main.
        run("git", "checkout", "-q", "-B", "cur", "--track", "origin/main", cwd=root / "Knowledge")
        run("git", "config", "push.default", "current", cwd=root / "Knowledge")
        commit(root / "Knowledge", "cur-commit")
        code, _ = quiet(cmd_push, args(selection=["knowledge"], apply=True, include_topic_branches=True))
        cur_local = git(root / "Knowledge", "rev-parse", "HEAD").stdout.strip()
        cur_remote = (
            git(root / "Knowledge", "ls-remote", "origin", "refs/heads/cur").stdout.split("\t")[0].strip()
        )
        cur_main = (
            git(root / "Knowledge", "ls-remote", "origin", "refs/heads/main").stdout.split("\t")[0].strip()
        )
        check(
            code == 0 and cur_local == cur_remote and bool(cur_local) and cur_main != cur_local,
            "push --apply verifies refs/heads/<branch> when topic tracks origin/main "
            "under push.default=current",
        )
        # Topic branch tracking upstream/alt with push.default=upstream pushes to upstream refs/heads/alt.
        run("git", "fetch", "-q", "upstream", cwd=root / "Knowledge")
        run("git", "checkout", "-q", "-B", "upbranch", "--track", "upstream/alt", cwd=root / "Knowledge")
        run("git", "config", "push.default", "upstream", cwd=root / "Knowledge")
        commit(root / "Knowledge", "upbranch-commit")
        code, _ = quiet(cmd_push, args(selection=["knowledge"], apply=True, include_topic_branches=True))
        up_local = git(root / "Knowledge", "rev-parse", "HEAD").stdout.strip()
        up_remote = (
            git(root / "Knowledge", "ls-remote", "upstream", "refs/heads/alt").stdout.split("\t")[0].strip()
        )
        check(
            code == 0 and up_local == up_remote and bool(up_local),
            "push --apply verifies branch.<name>.merge under push.default=upstream",
        )
        run("git", "config", "--unset", "push.default", cwd=root / "Knowledge")
        run("git", "checkout", "-q", "main", cwd=root / "Knowledge")
        run("git", "branch", "-q", "-D", "alt", "tri", "cur", "upbranch", cwd=root / "Knowledge")
        run("git", "remote", "remove", "fork", cwd=root / "Knowledge")
        run("git", "remote", "remove", "upstream", cwd=root / "Knowledge")
        # Custom remote.<remote>.push refspec overrides branch.<name>.merge under push.default=simple.
        run("git", "push", "-q", "origin", "HEAD:refs/heads/other", cwd=root / "Knowledge")
        run("git", "fetch", "-q", "origin", cwd=root / "Knowledge")
        run("git", "branch", "-q", "--set-upstream-to=origin/other", "main", cwd=root / "Knowledge")
        run("git", "config", "push.default", "simple", cwd=root / "Knowledge")
        run(
            "git",
            "config",
            "remote.origin.push",
            "refs/heads/main:refs/heads/main",
            cwd=root / "Knowledge",
        )
        commit(root / "Knowledge", "refspec-commit")
        code, _ = quiet(cmd_push, args(selection=["knowledge"], apply=True))
        rs_local = git(root / "Knowledge", "rev-parse", "HEAD").stdout.strip()
        rs_main = (
            git(root / "Knowledge", "ls-remote", "origin", "refs/heads/main").stdout.split("\t")[0].strip()
        )
        rs_other = (
            git(root / "Knowledge", "ls-remote", "origin", "refs/heads/other").stdout.split("\t")[0].strip()
        )
        check(
            code == 0 and bool(rs_local) and rs_main == rs_local and rs_other != rs_local,
            "push --apply verifies remote.origin.push refspec over origin/other tracking",
        )
        # Multi-refspec remote.origin.push with literal HEAD source updates and verifies every destination.
        run("git", "config", "remote.origin.push", "HEAD:refs/heads/custom", cwd=root / "Knowledge")
        run(
            "git",
            "config",
            "--add",
            "remote.origin.push",
            "refs/heads/main:refs/heads/main",
            cwd=root / "Knowledge",
        )
        commit(root / "Knowledge", "head-multi-commit")
        code, _ = quiet(cmd_push, args(selection=["knowledge"], apply=True))
        hm_local = git(root / "Knowledge", "rev-parse", "HEAD").stdout.strip()
        hm_custom = (
            git(root / "Knowledge", "ls-remote", "origin", "refs/heads/custom").stdout.split("\t")[0].strip()
        )
        hm_main = (
            git(root / "Knowledge", "ls-remote", "origin", "refs/heads/main").stdout.split("\t")[0].strip()
        )
        check(
            code == 0 and bool(hm_local) and hm_custom == hm_local and hm_main == hm_local,
            "push --apply verifies HEAD and multi-refspec destinations from porcelain output",
        )
        run("git", "config", "--unset-all", "remote.origin.push", cwd=root / "Knowledge")
        run("git", "config", "--unset", "push.default", cwd=root / "Knowledge")
        run("git", "branch", "-q", "--set-upstream-to=origin/main", "main", cwd=root / "Knowledge")

        # Remote name containing '/' must be resolved via branch.<branch>.remote, not upstream.partition('/').
        slash_url = remote("slash")
        run("git", "remote", "add", "team/up", slash_url, cwd=root / "Knowledge")
        run("git", "fetch", "-q", "team/up", cwd=root / "Knowledge")
        run("git", "checkout", "-q", "-B", "slashbr", "team/up/main", cwd=root / "Knowledge")
        run("git", "push", "-q", "-u", "team/up", "slashbr", cwd=root / "Knowledge")
        commit(root / "Knowledge", "slash-remote-commit")
        code, _ = quiet(cmd_push, args(selection=["knowledge"], apply=True, include_topic_branches=True))
        sl_local = git(root / "Knowledge", "rev-parse", "HEAD").stdout.strip()
        sl_remote = (
            git(root / "Knowledge", "ls-remote", "team/up", "refs/heads/slashbr")
            .stdout.split("\t")[0]
            .strip()
        )
        check(
            code == 0 and bool(sl_local) and sl_local == sl_remote,
            "push --apply resolves remote names containing '/' via branch.<branch>.remote",
        )
        run("git", "checkout", "-q", "main", cwd=root / "Knowledge")
        run("git", "branch", "-q", "-D", "slashbr", cwd=root / "Knowledge")
        run("git", "remote", "remove", "team/up", cwd=root / "Knowledge")

        # _remote_sha matches the exact ref and ignores other refs or non-zero ls-remote exits.
        with mock.patch.object(
            sys.modules[__name__],
            "git",
            return_value=subprocess.CompletedProcess(
                ["git", "ls-remote"],
                0,
                "aaaa\trefs/heads/other\nbbbb\trefs/heads/main\n",
                "",
            ),
        ):
            check(
                _remote_sha(root / "Knowledge", "origin", "refs/heads/main") == "bbbb",
                "_remote_sha selects only the exact matching destination ref",
            )
        with mock.patch.object(
            sys.modules[__name__],
            "git",
            return_value=subprocess.CompletedProcess(
                ["git", "ls-remote"],
                128,
                "bbbb\trefs/heads/main\n",
                "fatal",
            ),
        ):
            check(
                _remote_sha(root / "Knowledge", "origin", "refs/heads/main") == "",
                "_remote_sha returns empty string on non-zero ls-remote exit",
            )
        u2028_branch = "feat\u2028x"
        u2028_ref = f"refs/heads/{u2028_branch}"
        with mock.patch.object(
            sys.modules[__name__],
            "git",
            return_value=subprocess.CompletedProcess(
                ["git", "ls-remote"],
                0,
                f"cccc\t{u2028_ref}\n",
                "",
            ),
        ):
            check(
                _remote_sha(root / "Knowledge", "origin", u2028_ref) == "cccc",
                "_remote_sha preserves U+2028 in ref names when splitting lines",
            )
        with mock.patch.object(
            sys.modules[__name__],
            "git",
            return_value=subprocess.CompletedProcess(["git", "ls-remote"], 0, "", ""),
        ):
            check(
                _remote_sha(root / "Knowledge", "origin", "refs/heads/main") == "",
                "_remote_sha returns empty string on empty ls-remote stdout",
            )

        # Porcelain parser unit checks across accepted flags, rejected/deleted flags, and multi-destination.
        for flag in (" ", "+", "*", "="):
            got = _porcelain_pushed_refs(
                f"To origin\n{flag}\trefs/heads/main:refs/heads/dst\tsummary\nDone\n", "main"
            )
            check(got == ["refs/heads/dst"], f"porcelain accepts flag {flag!r}: {got}")
        for flag in ("!", "-"):
            got = _porcelain_pushed_refs(
                f"To origin\n{flag}\trefs/heads/main:refs/heads/dst\tsummary\nDone\n", "main"
            )
            check(got == [], f"porcelain rejects flag {flag!r}: {got}")
        check(
            _porcelain_pushed_refs(
                "To origin\n"
                " \trefs/heads/main:refs/heads/a\ta..b\n"
                "!\trefs/heads/main:refs/heads/b\t[rejected]\n"
                "Done\n",
                "main",
            )
            == [],
            "porcelain rejects mixed accepted and rejected lines for the same branch",
        )
        check(
            _porcelain_pushed_refs("", "main") == []
            and _porcelain_pushed_refs("To origin\nDone\n", "main") == []
            and _porcelain_pushed_refs(
                "To origin\n \trefs/heads/other:refs/heads/other\ta..b\nDone\n", "main"
            )
            == []
            and _porcelain_pushed_refs("To origin\n \trefs/heads/main:\ta..b\nDone\n", "main") == [],
            "porcelain returns empty on empty stdout, missing match, or empty destination",
        )
        check(
            _porcelain_pushed_refs(
                "To origin\n"
                " \tHEAD:refs/heads/custom\ta..b\n"
                " \trefs/heads/main:refs/heads/main\ta..b\n"
                "Done\n",
                "main",
            )
            == ["refs/heads/custom", "refs/heads/main"],
            "porcelain collects HEAD and branch multi-destination refs",
        )
        check(
            _porcelain_pushed_refs(
                f"To origin\n \t{u2028_ref}:{u2028_ref}\ta..b\nDone\n",
                u2028_branch,
            )
            == [u2028_ref],
            "porcelain preserves U+2028 in branch and ref names when splitting lines",
        )
        alpha = root / "Packages" / "Alpha"
        run("git", "merge", "-q", "--ff-only", "@{u}", cwd=alpha)
        run("git", "switch", "-q", "-c", "topic", cwd=alpha)
        run("git", "push", "-q", "-u", "origin", "topic", cwd=alpha)
        commit(alpha, "topic")
        code, out = quiet(cmd_push, args())
        check(code == 0 and "not the default branch" in out, "push skips a topic branch")
        code, _ = quiet(cmd_push, args(include_topic_branches=True))
        check(code == 1, "--include-topic-branches plans the topic branch")
        check(
            "Knowledge" not in [e.name for e in entries(args(), [], PUSH_DEFAULT)],
            "push and sync default to the packages and experiments",
        )

        table.write_text(
            f'latex = "{urls["paper"]}"\nformal = "{urls["paper"]}"\n\n[reports]\n"A Report" = "{urls["paper"]}"\n'
        )
        new = ["latex", "formal", "reports"]
        (root / "Latex").mkdir()
        (root / "Reports" / "Plain").mkdir(parents=True)
        run("git", "init", "-q", str(root / "Reports" / "Stray"))
        _, out = quiet(cmd_status, args(selection=new))
        check(
            "MISSING" in next(line for line in out.splitlines() if line.startswith("Latex "))
            and "Reports/Stray" in out
            and "Reports/Plain" not in out,
            "status reports a fixed directory that is no repository as missing, and passes over one in a group",
        )
        check(
            raises(lambda: cmd_clone(args(selection=new, apply=True))) and not (root / "Formal").exists(),
            "a fixed directory that is no repository stops the clone",
        )
        (root / "Latex").rmdir()
        code, _ = quiet(cmd_clone, args(apply=True))
        check(
            code == 0 and all(is_clone(root / d) for d in ("Latex", "Formal", "Reports/A Report")),
            "clone without a selection clones latex, formal and the reports",
        )
        check(
            not {"Latex", "Formal", "Reports/A Report"} & {e.name for e in entries(args(), [], PUSH_DEFAULT)},
            "push and sync leave latex, formal and the reports out by default",
        )
        table.unlink()
        names = {e.name for e in entries(args(), new, GROUPS)}
        check(
            names == {"Latex", "Formal", "Reports/A Report", "Reports/Stray"},
            f"without a table, the selection takes the repositories that exist: {sorted(names)}",
        )

        composed, decomposed = "Poincaré", "Poincaré"
        table.write_text(body + f'\n[projects]\n"{composed}" = "{urls["paper"]}"\n')
        run("git", "init", "-q", str(root / "Projects" / decomposed))
        names = [e.name for e in entries(args(), ["projects"], GROUPS)]
        check(
            names == [f"Projects/{composed}"],
            f"a decomposed directory name is the table's composed one: {names}",
        )

        calls = []
        with mock.patch.object(
            subprocess,
            "run",
            lambda c, **kw: calls.append(c) or subprocess.CompletedProcess(c, 0, "3\n7\n", ""),
        ):
            github = open_prs("https://github.com/Owner/Name.jl.git")
            gitlab = open_prs("git@gitlab.example.org:group/sub/name.git")
        check(
            github == ["3", "7"] and calls[0][:5] == ["gh", "pr", "list", "-R", "github.com/Owner/Name.jl"],
            "a github.com URL asks gh",
        )
        check(
            calls[1][:5] == ["glab", "mr", "list", "-R", "https://gitlab.example.org/group/sub/name"],
            "another host asks glab",
        )
    return len(results), results.count(False)
