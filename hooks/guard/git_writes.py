"""Allow safe `git` writes when the repository shows that nothing is lost; ask otherwise.

The check allows only a command that is one `git` call and nothing else: no operator, no
redirection, no second part, and no global option before the subcommand except plain `-C <dir>`
options on `cherry-pick`, `merge` and `apply`. Its text must also be plain
(`sandbox_lift.PLAIN`): no `$`, backslash, backtick, `#` or `!` outside a single quote, so that
bash and zsh run the words that the check read; any other text that it would allow asks. It
reads the state of the repository with `git` in the resolved target directory.

  * **`git worktree remove --force <path>`**, or `-f`, given once: allow when no `GIT_DIR`,
    `GIT_WORK_TREE` or `GIT_COMMON_DIR` is inherited in the environment, the path identifies
    a registered linked worktree below `~/Research/.worktrees/`, a remote-tracking ref
    contains the worktree's HEAD (`git for-each-ref --contains HEAD refs/remotes`), and no tracked
    file is modified or staged (`git status --porcelain --untracked-files=no`). Index flags that
    can hide tracked changes require approval. Untracked and ignored files may go. A ref that
    contains HEAD holds every commit of HEAD; `origin/main` is one, so a HEAD that `origin/main`
    contains needs no test of its own.
  * **`git [-C <dir>] cherry-pick`**, with any arguments: allow when no `GIT_DIR`, `GIT_WORK_TREE`
    or `GIT_COMMON_DIR` is inherited in the environment and the target repository lies below
    `~/Research/.worktrees/<name>/`, or in a checkout whose `origin` is a GitHub repository of an
    own organisation. Otherwise ask.
  * **`git [-C <dir>] merge`**: allow when no `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is
    inherited and the target repository lies in a worktree, or when its `origin` is a GitHub
    repository of an own organisation or a repository of an own GitLab group (`own_merge_origin`)
    and either its current branch is known and not in `known_defaults(repo)` (requiring a readable
    `refs/remotes/origin/HEAD`), or the merge is `--abort` alone, uses only options in
    `SAFE_MERGE_FLAGS` before `--` with at least one of `--ff-only` or `--no-edit`, or merges
    `origin/main` or `origin/master` alone with `-m <message>` and only such options
    (`upstream_merge`). Otherwise ask.
  * **`git [-C <dir>] apply`**: allow when no `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is
    inherited, the target repository lies in a worktree or has an own-organisation `origin`, and no
    unsafe option appears anywhere in the arguments (including after `--`): `-3` (alone or in a
    short cluster before valued `-p`/`-C`), `--3way`, `--index`, `--directory`, `--unsafe-paths`,
    `--build-fake-ancestor`, `--exec`, or any abbreviation or `=`-attached form of them. Otherwise
    ask. Option-shaped arguments after a literal `--` (such as `git apply -- --index`, which Git
    reads as a patch filename) are lifted by `sandbox_lift.py` and asked here, so Antigravity
    prompts rather than denies through `git_kept`.
  * **`git am`**: always ask, even inside a worktree.
  * **`git push --force-with-lease[=<ref>[:<expect>]] origin <branch>`**, or with the refspec
    `HEAD:refs/heads/<branch>`: allow when no `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is
    inherited in the environment, every push URL of `origin` is a GitHub repository
    of an own organisation and the lease names no ref, or names `<branch>` (`<branch>` or
    `refs/heads/<branch>`). Otherwise ask. A bare lease takes the expected value from the
    remote-tracking ref; an explicit `<expect>` is checked by `git` on the remote.
  * **A lease push that names a default branch, or no branch**: deny, in each part of the
    command, so also `git fetch && git push --force-with-lease origin main`, and after another
    write in the same part, as in a `find` with two `-exec`. A push names a
    default branch when an argument after `push`, the value of an option aside, names `main`,
    `master` or the branch that `refs/remotes/origin/HEAD` names as its target (`<branch>`,
    `+<branch>`, `<src>:<branch>`, each also with `refs/heads/` or `heads/`). `origin/HEAD` is
    read in the call's working directory and, where they differ, in the repository that the push
    works on: the directory after each `cd` before it and each `-C` or `--git-dir` of its `git`. A
    directory that the shell would expand is unknown, and only the call's own default counts for it.
    It names no branch, and can reach a default one,
    with no refspec after the remote (as with `--all` or `--mirror`, which `git` takes with no
    refspec only), or with a refspec whose target is `HEAD`, `@` or empty, or that holds a glob
    (`*`, `?`, `[`), a brace, `$` or a backtick. The value of `-o`, also at the end of a cluster
    such as `-vo`, and of `--push-option`, `--repo`, `--receive-pack`, `--exec` and
    `--recurse-submodules`, also of a prefix of each, is no refspec.

The check finds the subcommand as `git` does, after its global options (`subcommand`). It reads a
program whose last name is `git` in any case as `git` (`is_git`), since a file system that ignores
case runs git for `GIT`, and it reads no redirection's target as a word of a call
(`shell.unredirected`), so `git 2>&1 push` is a push. A subcommand that the shell expands, as in
`git pus{h,}`, or whose `-c`, `--config-env` or `GIT_CONFIG_*` settings can define an alias
directly or through a config include, is unknown, and so is a subcommand that is no
builtin (BUILTINS) and that the git configuration of the repository of the call's part makes an
alias that can run a write (`alias_writes`): the call asks, and a lease push with it is read for a
default branch as any other. An alias such as `lg = log --oneline` passes. Where a `cd` leads to
a repository that the check cannot know, such a name of a `git` that leads its part is unknown. It
takes a `worktree remove` with any option as forced, since `git` reads `-ff` and a prefix of
`--force` as force, and a `push` with an option that begins with `--force-w` as a lease push, as
well as an option that the shell expands, where the text before the expansion begins as a lease
does (`--force-$w`, `--$x`).
It reads the command as `shell.readings` does with `nested`, so a write in the script of
`sh -c`, `bash -c` or `eval` is read as well; such a write is never alone. In the `<branch>` form the
branch must be a local one, and `origin` must have no `remote.origin.push` refspec, which can map
the branch onto another remote branch. Any other command that holds one of these writes asks:
`-C` on `push` or `worktree remove`, `--git-dir`, a `cd` before it, a pipeline, `-f` twice, a lease
after the remote, a second refspec. A
`deny` rule of the settings template still refuses those it names, such as a plain `--force`.
`git` that cannot be run, or that fails, asks. A command that `shell.readings` cannot read, such as
one with an open quote in a heredoc body, asks when it holds a word that ends in `git`, in any
case, and after it `push`, `worktree`, `cherry-pick`, `merge`, `apply` or `am` as a word of its
own, an alias option or a lease option; when the subcommand of such a `git`, after its global
options and redirections, holds `$`, a backtick or a brace; or when it holds a `$` before a quote
or a backslash, which can open an ANSI-C quote that decodes into either (`unread_write`); or when
it can run an alias that writes (`unread_alias`). Without them it passes, as Julia's `push!`,
`git -C $dir log` or a path below `.worktrees/` do.

The own organisations are the `org` list of the profile, as `gh_api_writes.own_organisations` reads
it, and the own GitLab groups, which only a merge reads, its `gitlab_org` list. Each `git` runs
with `core.fsmonitor` off, so that `git status` starts no monitor program that a repository's
configuration names; a clean filter of the repository can still run. It runs with
`--no-optional-locks`, so that `git status` takes no index lock from a `git` of another session.

A permission rule cannot state this: it sees neither the working directory nor the worktree's
state. And a hook's `allow` does not lift a matching `ask` or `deny` rule, so the template holds no
rule for these forms and the check answers both ways.
"""

import re
import sys
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from . import dir_track
from .contract import PASS, Call, Verdict, strongest
from .git_parse import (
    ALIAS_CONFIG,
    CONFIGURING,
    GLOBAL_VALUE,
    INHERITED_SELECTOR,
    GitSummary,
    git_invocations,
    has_git_selector,
    parse_global,
    parts_with_boundaries,
    words_with_boundaries,
)
from .paths import Place, is_directory, physical_path, place
from .rm_scope import (
    DEFAULT_BRANCHES as DEFAULTS,
    GLOB,
    MISSING,
    WORKTREES,
    Cwd,
    below,
    current_branch,
    defaults_of,
    expand,
    git_directory,
    git_read as git,
    known_defaults,
    own_merge_origin,
    own_origin,
    plain_merge,
)
from .sandbox_lift import PLAIN
from .shell import Tokens, command_word, joined, program, readings, unredirected

# A branch name the check reads; anything else asks.
BRANCH = re.compile(r"^(?!-)(?!HEAD$)[A-Za-z0-9._/-]+$")
# The long options of `git push` that take the next word as their value; `git` also takes a unique
# prefix of each.
VALUED = ("--push-option", "--repo", "--receive-pack", "--exec", "--recurse-submodules")
# A cluster of short options that ends in `-o`, which takes the next word as its value: `-o`, `-vo`.
SHORT_VALUED = re.compile(r"-[^-o]*o")
LEASE = "--force-with-lease"
# The characters by which the shell expands a word into a text that the check cannot read.
EXPANSIONS = frozenset("$`{*?[")
# The global options of `git` that name the repository it works on.
REPOSITORY = ("-C", "--git-dir")
# Floor on per-part relative `-C` resolution steps before failing closed.
REPO_BUDGET_MIN = 64
SHAPE = "`git push --force-with-lease[=<ref>[:<expect>]] origin <branch>`, or with `HEAD:refs/heads/<branch>`"
# The changed files that a reason names.
NAMED = 5
# A word that ends in `git`, such as `git` or a path to it (`unread_write`). It has no left
# boundary: `joined` removes each backslash-newline, also one that the shell keeps as two lines (a
# `\\` or a `\` that ends a comment), and then glues the `git` of the next line to the word before.
# In any case, since a file system that ignores case, as macOS's does, runs git for `GIT`.
GIT_WORD = re.compile(r"git(?![\w.-])", re.IGNORECASE)
# A keyword of the check as a word of its own: one inside a longer word, such as Julia's `push!`
# or the path `.worktrees/`, is none (`unread_write`).
KEYWORD_WORD = re.compile(r"(?<![\w./-])(?:push|worktree|cherry-pick|merge|apply|am)(?![\w./!-])")
LEADING_C_WRITES = frozenset({"cherry-pick", "merge", "apply"})
UNSAFE_APPLY_OPTIONS = (
    "--unsafe-paths",
    "--build-fake-ancestor",
    "--exec",
    "--index",
    "--3way",
    "--directory",
)
# A `$` before a quote or a backslash, which opens an ANSI-C quote, also one that the script of
# `eval` or `sh -c` forms, as `\$\'` does (`unread_write`).
ANSI_C_OPENER = re.compile(r"\$[\\'\"]")
# A word that ends in `git` and, in the subcommand's place, a word that the shell expands
# (`unread_write`): after at most eight global options, each of `VALUED_GLOBAL` with its value, and
# redirections, as in `git -C . pus{h,}` or `git 2>&1 pus{h,}`. The value of an option such as the
# `$dir` of `git -C $dir log` is no subcommand. The redirection's quantifiers are possessive, so
# that a run of `>` cannot be split between operator and target in many ways, each tried again.
VALUED_GLOBAL = "(?:" + "|".join(re.escape(opt) for opt in sorted(GLOBAL_VALUE, key=len, reverse=True)) + ")"
GIT_EXPANDED = re.compile(
    r"git(?![\w.-])"
    rf"(?:[ \t]+(?:{VALUED_GLOBAL}[ \t]+\S+|(?!{VALUED_GLOBAL}(?:[ \t]|$))-\S*"
    r"|\d*+[<>]++[&|]?(?:[ \t]+)?\S++)){0,8}"
    r"[ \t]+[^\s-]\S*?[$`{]",
    re.IGNORECASE,
)
# A word that ends in `git` and, in the subcommand's place after the global options as
# GIT_EXPANDED reads them, a name that git can read as an alias, as group 1 (`may_be_unknown`).
GIT_NAMED = re.compile(
    r"git(?![\w.-])"
    rf"(?:[ \t]+(?:{VALUED_GLOBAL}[ \t]+\S+|(?!{VALUED_GLOBAL}(?:[ \t]|$))-\S*"
    r"|\d*+[<>]++[&|]?(?:[ \t]+)?\S++)){0,8}"
    r"[ \t]+([A-Za-z0-9][A-Za-z0-9-]*)(?![^\s;&|)])",
    re.IGNORECASE,
)
# A `cd` or `pushd` that starts a line or follows an operator, after which an alias lives in a
# repository that the check cannot know (`unread_alias`).
CD_WORD = re.compile(r"(?:^|[;&|(])[ \t]*(?:cd|pushd)(?![\w.-])", re.MULTILINE)
# A lease option, which only `git push` takes (`unread_write`).
LEASE_WORD = re.compile(r"(?<![\w-])--force-w")
# An assignment of a variable that gives git configuration, and so can define an alias:
# `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>`, `GIT_CONFIG_PARAMETERS`, `GIT_CONFIG_GLOBAL`, ….
CONFIG_VARIABLE = re.compile(r"GIT_CONFIG\w*=")
# The subcommands that git builds in (`git --list-cmds=builtins`, git 2.54). git takes no alias of
# such a name, so only another subcommand can be an alias (`alias_writes`).
BUILTINS = frozenset(
    [
        "add",
        "am",
        "annotate",
        "apply",
        "archive",
        "backfill",
        "bisect",
        "blame",
        "branch",
        "bugreport",
        "bundle",
        "cat-file",
        "check-attr",
        "check-ignore",
        "check-mailmap",
        "check-ref-format",
        "checkout",
        "checkout--worker",
        "checkout-index",
        "cherry",
        "cherry-pick",
        "clean",
        "clone",
        "column",
        "commit",
        "commit-graph",
        "commit-tree",
        "config",
        "count-objects",
        "credential",
        "credential-cache",
        "credential-cache--daemon",
        "credential-store",
        "describe",
        "diagnose",
        "diff",
        "diff-files",
        "diff-index",
        "diff-pairs",
        "diff-tree",
        "difftool",
        "fast-export",
        "fast-import",
        "fetch",
        "fetch-pack",
        "fmt-merge-msg",
        "for-each-ref",
        "for-each-repo",
        "format-patch",
        "fsck",
        "fsck-objects",
        "fsmonitor--daemon",
        "gc",
        "get-tar-commit-id",
        "grep",
        "hash-object",
        "help",
        "history",
        "hook",
        "index-pack",
        "init",
        "init-db",
        "interpret-trailers",
        "last-modified",
        "log",
        "ls-files",
        "ls-remote",
        "ls-tree",
        "mailinfo",
        "mailsplit",
        "maintenance",
        "merge",
        "merge-base",
        "merge-file",
        "merge-index",
        "merge-ours",
        "merge-recursive",
        "merge-recursive-ours",
        "merge-recursive-theirs",
        "merge-subtree",
        "merge-tree",
        "mktag",
        "mktree",
        "multi-pack-index",
        "mv",
        "name-rev",
        "notes",
        "pack-objects",
        "pack-redundant",
        "pack-refs",
        "patch-id",
        "pickaxe",
        "prune",
        "prune-packed",
        "pull",
        "push",
        "range-diff",
        "read-tree",
        "rebase",
        "receive-pack",
        "reflog",
        "refs",
        "remote",
        "remote-ext",
        "remote-fd",
        "repack",
        "replace",
        "replay",
        "repo",
        "rerere",
        "reset",
        "restore",
        "rev-list",
        "rev-parse",
        "revert",
        "rm",
        "send-pack",
        "shortlog",
        "show",
        "show-branch",
        "show-index",
        "show-ref",
        "sparse-checkout",
        "stage",
        "stash",
        "status",
        "stripspace",
        "submodule--helper",
        "switch",
        "symbolic-ref",
        "tag",
        "unpack-file",
        "unpack-objects",
        "update-index",
        "update-ref",
        "update-server-info",
        "upload-archive",
        "upload-archive--writer",
        "upload-pack",
        "var",
        "verify-commit",
        "verify-pack",
        "verify-tag",
        "version",
        "whatchanged",
        "worktree",
        "write-tree",
    ]
)
# A name that git can read as an alias.
ALIAS_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
# The aliases that `alias_writes` follows through, `pp` to `p` to `push`, and the lookups it makes
# in one process, so that a command of 1 MiB with many names costs a bounded number of `git` runs.
ALIAS_DEPTH = 4
ALIAS_LOOKUPS = 16

UNKNOWN = (
    "The check cannot tell the subcommand of this `git` call: the shell expands it, inline git "
    "configuration or a `GIT_CONFIG_*` variable can define an alias, or the git configuration makes it "
    "an alias that can run a write. It can be a `push`, `worktree`, `cherry-pick`, `merge`, `apply` "
    "or `am`."
)

DENY_DEFAULT = """Refused: {command}

A lease push that names `{target}`, a default branch of `origin`, is refused in any form. Give
the user the command to run in their own terminal.
"""

DENY_UNNAMED = """Refused: {command}

A lease push through `{unnamed}` names no branch, so it can reach a default branch of `origin`.
Name the branch: `git push --force-with-lease origin <branch>`, or
`git push --force-with-lease origin HEAD:refs/heads/<branch>`.
"""

UNPLAIN = (
    "The guard allows a `git` write with no prompt only as plain text, which every shell reads the "
    "same way: no `$`, backslash, backtick, `#` or `!` outside a single quote."
)

ALONE = (
    "The guard allows `git {write}` only as a `git` command of its own, with no option before the "
    "subcommand and no operator: run it as a Bash call of its own, from the repository."
)

ALONE_C = (
    "The guard allows `git {write}` only as a `git` command of its own, with at most plain `-C <dir>` "
    "options before the subcommand and no operator: run it as a Bash call of its own."
)


ALIASES: dict[tuple[str, str], bool] = {}


def alias_writes(directory: str, name: str) -> bool:
    """True when the subcommand `name`, in the repository of `directory`, is a git alias that can
    run a write of the check: one whose value, followed through at most ALIAS_DEPTH aliases, runs a
    shell (`!…`), holds `push`, `worktree`, `cherry-pick`, `merge`, `apply` or `am` as a word,
    holds `$`, a backtick or a
    brace, or defines an alias with `-c alias.*`; each value's next name follows its global
    options, as in `-p p`; also when the lookups of this process passed ALIAS_LOOKUPS. A builtin
    name is no alias, since git ignores an alias of it, and neither is a name for which git reports
    no alias."""
    key = (directory, name)
    if key in ALIASES:
        return ALIASES[key]
    if len(ALIASES) >= ALIAS_LOOKUPS:
        return True
    found, current = False, name
    for _ in range(ALIAS_DEPTH):
        if current in BUILTINS or ALIAS_NAME.fullmatch(current) is None:
            break
        value = git(directory, "config", "--get", f"alias.{current}")
        if value is None:
            break
        value = value.strip()
        if value.startswith("!") or KEYWORD_WORD.search(value) or not EXPANSIONS.isdisjoint(value):
            found = True
            break
        # The next name follows the global options that git takes in an alias, such as `-p` and
        # `-c <key>=<value>`; one that defines an alias makes the name unknown (`subcommand`).
        expansion = ["git", *value.split()]
        at, unknown = subcommand(expansion, 0)
        if unknown:
            found = True
            break
        current = expansion[at] if at < len(expansion) else ""
    else:
        found = True
    ALIASES[key] = found
    return found


def in_worktree(path: Place) -> bool:
    """True when `path` lies below `~/Research/.worktrees/`: a worktree, or a directory in one."""
    return below(path, WORKTREES)


def registered_removal(cwd: str, operand: str, path: str) -> bool:
    """Check that both of Git's lookup modes can select only the directory we inspected."""
    listing = git(cwd, "worktree", "list", "--porcelain", "-z")
    if not listing or not listing.endswith("\0\0"):
        return False
    paths = [
        field.removeprefix("worktree ") for field in listing.split("\0") if field.startswith("worktree ")
    ]
    # The first entry is the main worktree. Require a single registration with a canonical path.
    if path not in paths[1:] or paths.count(path) != 1:
        return False
    # Git tries a suffix of the registered path before resolving the operand. Account for
    # case-insensitive matching and reject alternative registrations for the same physical path.
    folded_operand = operand.casefold()
    folded_path = path.casefold()
    for other in paths:
        if other == path:
            continue
        name = other.casefold()
        if not Path(other).is_absolute() or name == folded_operand or name.endswith("/" + folded_operand):
            return False
        physical = physical_path(other, allow_missing=True)
        if physical.casefold() == folded_path:
            return False
    return True


def worktree_path(arguments: list[str], cwd: str) -> str | None:
    """The physical path selected by a single force flag and literal worktree operand, or None."""
    forces = [word for word in arguments if word in ("--force", "-f")]
    operands = [word for word in arguments if not word.startswith("-")]
    if len(forces) != 1 or len(operands) != 1 or len(forces) + len(operands) != len(arguments):
        return None
    operand = operands[0]
    # The shell readings do not preserve whether a tilde or glob was quoted.
    if (
        not (cwd.startswith("/") and operand)
        or operand.startswith("~")
        or not (GLOB | EXPANSIONS).isdisjoint(operand)
    ):
        return None
    try:
        # Git on macOS can precompose non-ASCII operands and repository-relative prefixes.
        if sys.platform == "darwin" and (
            not operand.isascii() or (not operand.startswith("/") and not physical_path(cwd).isascii())
        ):
            return None
        # Keep the original components until resolution, including any symlink before a "..".
        absolute = operand if operand.startswith("/") else f"{cwd}/{operand}"
        path = physical_path(absolute)
        root = Path(*WORKTREES)
        found = Path(path)
        if found == root or not found.is_relative_to(root) or not is_directory(path):
            return None
        return path if registered_removal(cwd, operand, path) else None
    except OSError, ValueError:
        return None


def loss(path: str) -> str | None:
    """What a forced removal of the worktree `path` loses, as the reason to ask, or None: commits of
    HEAD on no remote-tracking ref, tracked files that are modified or staged, or index flags
    that can hide tracked changes."""
    head = git(path, "rev-parse", "--verify", "HEAD")
    containing = git(path, "for-each-ref", "--contains", "HEAD", "--format=%(refname)", "refs/remotes")
    status = git(path, "status", "--porcelain", "--untracked-files=no")
    if head is None or containing is None or status is None:
        return f"The check cannot read the HEAD, the remote refs or the status of the worktree `{path}`."
    if not containing.strip():
        return (
            f"The forced removal would lose commits: HEAD {head.strip()[:12]} of `{path}` is on no "
            "remote ref. Push the branch first."
        )
    changed = [line[3:] for line in status.splitlines() if line.strip()]
    if changed:
        more = len(changed) - NAMED
        named = ", ".join(changed[:NAMED]) + (f" and {more} more" if more > 0 else "")
        return (
            f"The forced removal would lose changes to tracked files of `{path}`: {named}. Commit or "
            "discard them first."
        )
    # -v lowercases assume-unchanged tags; S marks skip-worktree. Disable sparse checkout for
    # this read so Git reports the stored flags, and quote paths to keep one entry per line.
    entries = git(path, "-c", "core.sparseCheckout=false", "-c", "core.quotePath=true", "ls-files", "-v")
    if entries is None:
        return f"The check cannot read the index flags of the worktree `{path}`."
    if any(line[:1].islower() or line.startswith("S ") for line in entries.splitlines()):
        return (
            f"The index of `{path}` has assume-unchanged or skip-worktree entries, so the check "
            "cannot rule out changes to tracked files."
        )
    return None


def worktree_remove(arguments: list[str], cwd: str) -> Verdict:
    """The verdict on `git worktree remove <arguments>`, whose arguments hold an option."""
    path = worktree_path(arguments, cwd)
    if path is None:
        return Verdict(
            "ask",
            "The check allows `git worktree remove` only with one `--force` or `-f` and one path "
            "that identifies a registered linked worktree below `~/Research/.worktrees/`.",
        )
    reason = loss(path)
    if reason is not None:
        return Verdict("ask", reason)
    return Verdict("allow", "The worktree's HEAD is on a remote ref, and no tracked file is changed.")


def cherry_pick(target: Place) -> Verdict:
    """The verdict on `git cherry-pick` in the repository `target`."""
    if in_worktree(target) or own_origin(target.text()):
        return Verdict("allow", "A cherry-pick in a worktree or in a checkout of an own organisation.")
    return Verdict(
        "ask", "`git cherry-pick` outside a worktree and outside a checkout of an own organisation."
    )


def merge(arguments: list[str], target: Place) -> Verdict:
    """The verdict on `git merge <arguments>` in the repository `target`."""
    if in_worktree(target):
        return Verdict("allow", "A merge in a worktree.")
    directory = target.text()
    if not own_merge_origin(directory):
        return Verdict("ask", "`git merge` outside a worktree and outside a checkout of an own organisation.")
    if plain_merge(arguments):
        return Verdict(
            "allow", "A plain fast-forward, no-edit, upstream or abort merge in an own organisation."
        )
    branch = current_branch(directory)
    defaults = known_defaults(directory)
    if branch is not None and defaults is not None and branch not in defaults:
        return Verdict("allow", f"A merge on the non-default branch `{branch}` of an own organisation.")
    return Verdict(
        "ask", "`git merge` on a default branch, detached HEAD or unknown `origin/HEAD` outside a worktree."
    )


def short_three_way(word: str) -> bool:
    """True when a short-option word sets `-3` (`--3way`), stopping at valued `-p` or `-C`."""
    if not word.startswith("-") or word.startswith("--") or word == "-":
        return False
    for char in word[1:]:
        if char in ("p", "C"):
            return False
        if char == "3":
            return True
    return False


def unsafe_patch_option(arguments: list[str]) -> str | None:
    """The first unsafe option of `git apply` anywhere in `arguments` (including past `--`), or None."""
    for word in arguments:
        if short_three_way(word):
            return word
        if not word.startswith("--"):
            continue
        option = word.partition("=")[0]
        if len(option) <= len("--"):
            continue
        if any(option.startswith(bad) or bad.startswith(option) for bad in UNSAFE_APPLY_OPTIONS):
            return word
    return None


def apply_patch(arguments: list[str], target: Place) -> Verdict:
    """The verdict on `git apply` in the repository `target`."""
    unsafe = unsafe_patch_option(arguments)
    if unsafe is not None:
        return Verdict("ask", f"`git apply` uses the unsafe option `{unsafe}`.")
    if in_worktree(target) or own_origin(target.text()):
        return Verdict("allow", "`git apply` in a worktree or in a checkout of an own organisation.")
    return Verdict("ask", "`git apply` outside a worktree and outside a checkout of an own organisation.")


def leading_c_target(words: list[str], sub_index: int, cwd: str | None) -> Place | None:
    """Resolve zero or more leading `-C <dir>` options before `sub_index`, or None when any other
    global option appears, any directory holds a glob, expansion or quoted tilde, or the target
    needs `cwd`."""
    if (sub_index - 1) % 2 != 0:
        return None
    directories: list[str] = []
    for pos in range(1, sub_index, 2):
        flag, value = words[pos], words[pos + 1]
        if flag != "-C" or not EXPANSIONS.isdisjoint(value):
            return None
        directories.append(value)
    start: Cwd = MISSING if cwd is None else place(cwd, "real")
    target = git_directory(start, directories)
    return target if isinstance(target, Place) else None


def pushed_branch(arguments: list[str], cwd: str) -> tuple[str, str, str] | str:
    """(lease, refspec, branch) of `git push <arguments>`, or the reason to ask: anything but
    SHAPE, or a `<branch>` that names no local branch."""
    if len(arguments) != len(("lease", "origin", "refspec")) or not arguments[0].startswith(LEASE):
        return f"The check allows a lease push only as {SHAPE}."
    lease, remote, refspec = arguments
    branch = refspec.removeprefix("HEAD:refs/heads/")
    if remote != "origin" or not BRANCH.match(branch):
        return f"The check allows a lease push only as {SHAPE}."
    if branch == refspec:
        if git(cwd, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}") is None:
            return f"`{branch}` names no local branch, so the check cannot tell what the push updates."
        # A `remote.origin.push` refspec can map `<branch>` onto another remote branch.
        mapped = git(cwd, "config", "--default", "", "--get", "remote.origin.push")
        if mapped is None or mapped.strip():
            return (
                "`origin` has a `remote.origin.push` refspec, which can push the branch to another "
                f"remote branch: name the target as `HEAD:refs/heads/{branch}`."
            )
    return lease, refspec, branch


def lease_push(arguments: list[str], cwd: str) -> Verdict:
    """The verdict on `git push <arguments>`, whose arguments hold a lease."""
    found = pushed_branch(arguments, cwd)
    if isinstance(found, str):
        return Verdict("ask", found)
    lease, _, branch = found
    named = lease.removeprefix(LEASE)
    if named and named.removeprefix("=").split(":", 1)[0] not in (branch, f"refs/heads/{branch}"):
        return Verdict("ask", f"The lease `{lease}` does not name the pushed branch `{branch}`.")
    if not own_origin(cwd):
        return Verdict("ask", "`origin` is not a GitHub repository of an own organisation.")
    return Verdict("allow", "A lease push of a branch other than the default one, to an own organisation.")


def moved(directory: str | None, path: str) -> str | None:
    """The directory `path`, with a leading `~` or `$HOME` expanded, resolved against `directory`;
    None when the shell would expand anything else in it, or when a relative `path` meets an
    unknown `directory`."""
    found = expand(path)
    if found is None or (directory is None and not found.startswith("/")):
        return None
    return str(PurePosixPath(directory or "/", found))


def repository_of(words: list[str], directory: str | None) -> str | None:
    """The directory whose repository the `git` call `words` works on: `directory`, moved by each
    `-C <path>` and `--git-dir[=]<path>` before the subcommand, as `git` moves it."""
    for option in parse_global(words).options:
        if option.name in REPOSITORY:
            directory = moved(directory, option.value) if option.value else None
    return directory


def positional(arguments: list[str]) -> list[str]:
    """The arguments of a `git push` that are neither an option nor the value of one:
    the remote and the refspecs."""
    return push_arguments(arguments)[1]


def default_named(named: list[str], defaults: frozenset[str]) -> str | None:
    """The first positional argument in `named` that targets a branch in `defaults`, or None."""
    for argument in named:
        target = argument.lstrip("+").rsplit(":", 1)[-1]
        target = (
            target.removeprefix("refs/heads/")
            if target.startswith("refs/")
            else target.removeprefix("heads/")
        )
        if target in defaults:
            return argument
    return None


def default_target(arguments: list[str], defaults: frozenset[str]) -> str | None:
    """The first argument after a lease push's `push`, an option's value aside (`positional`),
    that names a branch of `defaults` as its target, `<branch>`, `+<branch>` or `<src>:<branch>`,
    each also with `refs/heads/` or with `heads/`, which `git` reads as `refs/heads/`; or None."""
    return default_named(positional(arguments), defaults)


def lease_option(argument: str) -> bool:
    """True when `argument` is a lease option, or an option that the shell can expand into one: the
    text before its first expansion (EXPANSIONS) is a prefix of the lease, as in `--force-$w`."""
    if argument.startswith("--force-w"):
        return True
    cut = next((index for index, char in enumerate(argument) if char in EXPANSIONS), None)
    return argument.startswith("-") and cut is not None and LEASE.startswith(argument[:cut])


def is_git(word: str) -> bool:
    """True when the program `word` is `git`, by its last name in any case: a file system that
    ignores case, as macOS's does, runs git for `GIT` and `/usr/bin/Git`."""
    return program(word) == "git"


def configuring(words: list[str]) -> int:
    """The index of the first word of `words` that assigns a variable of git configuration
    (CONFIG_VARIABLE), also as the operand of `export`; `len(words)` without one."""
    return next((index for index, word in enumerate(words) if CONFIG_VARIABLE.match(word)), len(words))


def command_index(words: list[str]) -> int:
    """The index of the command word of `words` (`shell.command_word`), or -1 where it has none:
    the `head` that `subcommand` takes."""
    found = command_word(words)
    return -1 if found is None else found


class _Unset:
    """Sentinel marking a suffix with no `-C` or `--git-dir` reset."""


class OverBudget:
    """Sentinel returned when relative `-C` resolution exceeds the linear per-part step budget."""


_UNSET = _Unset()
OVER_BUDGET = OverBudget()


class RepositoryResolver:
    """Lazy O(N) resolver for `repository_of(words[index:at], directory)` across a part."""

    __slots__ = (
        "_base",
        "_budget",
        "_built",
        "_cache",
        "_directory",
        "_first_rel",
        "_rel_part",
        "_tail_rel",
        "_words",
    )

    def __init__(self, words: Sequence[str], directory: str | None) -> None:
        self._words = words
        self._directory = directory
        self._built = False
        self._budget = max(len(words) * 2, REPO_BUDGET_MIN)
        self._cache: dict[tuple[str, int], str] = {}
        self._base: list[str | _Unset | None] = []
        self._first_rel: list[int] = []
        self._rel_part: list[str] = []
        self._tail_rel: list[int] = []

    def _build(self) -> None:
        size = len(self._words)
        base: list[str | _Unset | None] = [_UNSET] * (size + 1)
        first_rel = [-1] * (size + 1)
        rel_part = [""] * (size + 1)
        tail_rel = [-1] * (size + 1)
        for index in range(size - 1, -1, -1):
            word = self._words[index]
            if not word.startswith("-"):
                continue
            name, equals, attached = word.partition("=")
            if word in GLOBAL_VALUE:
                value: str | None = self._words[index + 1] if index + 1 < size else ""
                nxt = min(index + 2, size)
            else:
                value = attached if equals else None
                nxt = index + 1
            if not isinstance(base[nxt], _Unset):
                base[index] = base[nxt]
                first_rel[index] = first_rel[nxt]
                continue
            if name not in REPOSITORY:
                first_rel[index] = first_rel[nxt]
                continue
            found = expand(value) if value else None
            if found is None:
                base[index] = None
            elif found.startswith("/"):
                base[index] = found
                first_rel[index] = first_rel[nxt]
            else:
                rel_part[index] = found
                tail_rel[index] = first_rel[nxt]
                first_rel[index] = index
        self._base = base
        self._first_rel = first_rel
        self._rel_part = rel_part
        self._tail_rel = tail_rel
        self._built = True

    def at(self, start: int) -> str | OverBudget | None:
        """Resolve the repository starting at global-option index `start`."""
        if not self._built:
            self._build()
        pos = min(start, len(self._words))
        base = self._base[pos]
        node = self._first_rel[pos]
        if base is None:
            return None
        if isinstance(base, _Unset):
            if self._directory is None or node < 0:
                return self._directory
            root = self._directory
        else:
            if node < 0:
                return str(PurePosixPath("/", base))
            root = base
        key = (root, node)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        parts: list[str] = []
        while node >= 0:
            self._budget -= 1
            if self._budget < 0:
                return OVER_BUDGET
            parts.append(self._rel_part[node])
            node = self._tail_rel[node]
        resolved = str(PurePosixPath(root or "/", *parts))
        self._cache[key] = resolved
        return resolved


@dataclass(frozen=True, slots=True)
class PartContext:
    """Per-part working directory, first git-config assignment index, command-word index, and resolver."""

    directory: str | None = None
    configured: int | None = None
    head: int | None = None
    repos: RepositoryResolver | None = None

    def repository(self, words: list[str], index: int, at: int) -> str | OverBudget | None:
        """Resolve the target repository for `words[index:at]` using the part resolver when present."""
        return (
            repository_of(words[index:at], self.directory) if self.repos is None else self.repos.at(index + 1)
        )


def subcommand(
    words: list[str],
    index: int,
    directory: str | PartContext | None = None,
    *,
    head: int | None = None,
    parsed: GitSummary | None = None,
) -> tuple[int, bool]:
    """(the index of the subcommand, whether the check cannot know it) of the `git` call at
    `index` of `words`. The subcommand follows the global options, as `git` reads them. It is
    unknown when its word holds a character by which the shell expands it (EXPANSIONS), as
    `pus{h,}` or `${x}push` do; when a `-c` or `--config-env` option defines an alias or adds a
    config include; when a word before `index` assigns a variable of git configuration
    (`configuring`, which `PartContext.configured` gives when the caller has it); and, given `head`
    (or `PartContext.head`), the index of the command word of `words` (`command_index`), when the
    subcommand is a name that is no builtin and that the configuration of the repository of the
    call, in `directory`, makes an alias that can run a write (`alias_writes`). Where that
    repository cannot be known, as after `cd $X`, a name that git can read as an alias (ALIAS_NAME)
    is unknown when the `git` is the command word of `words`; a `git` among the arguments of another
    command, as in `grep -r git src`, is none. A loop over the `git` calls of a long part passes a
    `PartContext` and a precomputed `GitSummary` so it reads the part in O(N)."""
    context = directory if isinstance(directory, PartContext) else PartContext(directory, None, head)
    if parsed is None:
        full = parse_global(words, index + 1)
        at = full.subcommand_index
        alias = any(
            option.name in CONFIGURING and ALIAS_CONFIG.match(option.value or "") is not None
            for option in full.options
        )
    else:
        at = parsed.subcommand_index
        alias = parsed.has_alias
    if at >= len(words):
        return at, alias
    configured = configuring(words[:index]) if context.configured is None else context.configured
    if alias or not EXPANSIONS.isdisjoint(words[at]) or configured < index:
        return at, True
    name = words[at]
    if context.head is None or name in BUILTINS:
        return at, False
    repository = context.repository(words, index, at)
    if isinstance(repository, OverBudget):
        return at, True
    if repository is None:
        return at, context.head == index and ALIAS_NAME.fullmatch(name) is not None
    return at, alias_writes(repository, name)


def writes(
    words: list[str],
    directory: str | None = None,
    *,
    configured_before: bool = False,
    boundaries: Collection[int] = (),
) -> list[tuple[str, int, int]]:
    """(the write, the index of its `git`, the index of its first argument) for each `git` call of
    `words` that holds a write of the check, in order: `cherry-pick`, `merge`, `apply` or `am`;
    `worktree remove` with any
    option after it, since `git` reads `-ff` and a prefix of `--force` as a force flag; or `push`
    with an option after it that begins as a lease does, or that can expand into one
    (`lease_option`). A call whose subcommand the check cannot know (`subcommand`) is a `push`
    when such an option follows it, and a `cherry-pick` otherwise, which takes any arguments. The
    arguments of a call run to the end of `words`. It reads each word once for the options, so
    that a long command costs it no time per `git`. `directory` is the working directory of
    `words`, in which `subcommand` looks up an alias; `configured_before` says that a part before
    `words` assigns a variable of git configuration, which makes each subcommand unknown."""
    options = [index for index, word in enumerate(words) if word.startswith("-")]
    last_option = options[-1] if options else -1
    last_lease = next((index for index in reversed(options) if lease_option(words[index])), -1)
    repos = RepositoryResolver(words, directory)
    context = PartContext(
        directory, -1 if configured_before else configuring(words), command_index(words), repos
    )
    found: list[tuple[str, int, int]] = []
    for index, parsed in git_invocations(words, boundaries=boundaries):
        at, unknown = subcommand(words, index, context, parsed=parsed)
        name = words[at] if at < len(words) else None
        if unknown:
            found.append(("push" if last_lease > at else "cherry-pick", index, at + 1))
        elif name in LEADING_C_WRITES or name == "am":
            found.append((name, index, at + 1))
        elif name == "worktree" and words[at + 1 : at + 2] == ["remove"] and last_option > at + 1:
            found.append(("worktree remove", index, at + 2))
        elif name == "push" and last_lease > at:
            found.append(("push", index, at + 1))
    return found


def push_option_width(word: str) -> int:
    """Zero for a positional word or the `--` delimiter; otherwise the size of the option.

    A required value occupies another word unless attached to the option. Optional values
    (such as for `--force-with-lease`) must be attached.
    """
    if word in ("-", "--") or not word.startswith("-"):
        return 0
    if word.startswith("--"):
        return 1 + any(name.startswith(word) for name in VALUED)
    return 1 + (SHORT_VALUED.fullmatch(word) is not None)


def push_arguments(arguments: list[str]) -> tuple[list[str], list[str]]:
    """Separate options from the remote and refspecs, consuming each option value once."""
    options: list[str] = []
    named: list[str] = []
    index = 0
    while index < len(arguments):
        word = arguments[index]
        if word == "--":
            named.extend(arguments[index + 1 :])
            break
        width = push_option_width(word)
        if width:
            options.append(word)
        else:
            named.append(word)
        index += width or 1
    return options, named


def unnamed_named(named: list[str]) -> str | None:
    """The positional argument in `named` that can reach an unnamed branch, or None."""
    if len(named) < len(("remote", "refspec")):
        return "no refspec"
    for refspec in named[1:]:
        target = refspec.lstrip("+").rsplit(":", 1)[-1]
        if target in ("HEAD", "@", "") or set(refspec) & set("*?[{$`"):
            return refspec
    return None


def unnamed_target(arguments: list[str]) -> str | None:
    """The argument through which a lease push with `arguments` can reach a branch that it does not
    name, or None: no refspec after the remote (the text "no refspec"), as with `--all` or
    `--mirror`; or a refspec whose target is `HEAD`, `@` or empty, or that holds a glob, a brace,
    `$` or a backtick. The value of an option, as `push_arguments` finds it, is no refspec."""
    return unnamed_named(positional(arguments))


def located_with_boundaries(
    tokens: Tokens, cwd: str | None
) -> Iterator[tuple[list[str], str | None, frozenset[int]]]:
    """`(words, directory, boundaries)` for each top-level part of `tokens`.

    For a part that holds a `git` word (`is_git`), `directory` is `cwd` moved by each `cd`,
    `pushd`, and `popd` before the part (`moved`, failing closed to `None` on unknown `cd`/`pushd`
    or any `popd`); for any other part it is `None`. `boundaries` holds word indices immediately
    preceded by an operator containing `(`.
    """
    directory = cwd
    pending: list[str] = []
    for words, boundaries in parts_with_boundaries(unredirected(tokens)):
        head = words[0]
        if head in ("cd", "pushd", "popd"):
            path: str | None
            if head == "cd":
                path = dir_track.cd_target(words)
            elif head == "pushd":
                move = dir_track.pushd_move(words)
                path = move.target if move.kind == "push" else None
            else:
                path = None
            if path is None:
                directory, pending = None, []
            else:
                found = expand(path)
                if found is not None and not found.startswith("/") and directory is not None:
                    pending.append(found)
                else:
                    directory, pending = moved(directory, path), []
        if not any(is_git(word) for word in words):
            yield words, None, boundaries
            continue
        if pending:
            directory, pending = str(PurePosixPath(directory or "/", *pending)), []
        yield words, directory, boundaries


def located(tokens: Tokens, cwd: str | None) -> Iterator[tuple[list[str], str | None]]:
    """(the words, the working directory) of each part of the command: for a part that holds a
    `git` word (`is_git`), the directory moved by each `cd`, `pushd` and `popd` before the part
    (`moved`); for any other part None, since no check reads its directory. The relative moves since
    the last part with a `git` word join in one step, so that a long chain of `cd` with no `git`
    word between them costs a time linear in its length; each part with a `git` word builds the text
    of its directory again (K266)."""
    for words, directory, _ in located_with_boundaries(tokens, cwd):
        yield words, directory


def push_refusal(tokens: Tokens, cwd: str | None) -> Verdict | None:
    """The denial of a lease push in any part of the command that names a default branch as its
    target, or that can reach one without naming it; or None."""
    command = " ".join(text for _, text in tokens)
    configured_before = False
    cached: dict[str | None, frozenset[str]] = {}

    def repo_defaults(repo: str | None) -> frozenset[str]:
        if repo not in cached:
            cached[repo] = defaults_of(repo)
        return cached[repo]

    def refusal(arguments: list[str], defaults: frozenset[str]) -> Verdict | None:
        named = positional(arguments)
        target = default_named(named, defaults)
        if target is not None:
            return Verdict("deny", DENY_DEFAULT.format(command=command, target=target))
        unnamed = unnamed_named(named)
        if unnamed is not None:
            return Verdict("deny", DENY_UNNAMED.format(command=command, unnamed=unnamed))
        return None

    for words, directory, boundaries in located_with_boundaries(tokens, cwd):
        # Every lease push of the part, also after another write, as in `find -exec`; a part
        # before it that assigns a variable of git configuration, as `export GIT_CONFIG_COUNT=1`
        # does, makes each later subcommand unknown.
        prior = configured_before
        configured_before = configured_before or configuring(words) < len(words)
        pushes: list[tuple[int, int]] = []
        for kind, git_at, first_arg in writes(
            words, directory, configured_before=prior, boundaries=boundaries
        ):
            if kind == "push" and (not pushes or git_at >= pushes[-1][1]):
                pushes.append((git_at, first_arg))
        for index, (git_at, first_arg) in enumerate(pushes):
            end = pushes[index + 1][0] if index + 1 < len(pushes) else len(words)
            repository = repository_of(words[git_at:first_arg], directory)
            defaults = repo_defaults(cwd) | (repo_defaults(repository) if repository != cwd else DEFAULTS)
            found = refusal(words[first_arg:end], defaults)
            if found is not None:
                return found
            if index == 0 and end < len(words):
                found = refusal(words[first_arg:], defaults)
                if found is not None:
                    return found
    return None


def moved_write(tokens: Tokens, cwd: str | None) -> Verdict:
    """The verdict on a command in which `writes`, in `cwd`, finds no write: a write in a part
    whose directory a `cd` moved (`located`) can only come from an alias of that directory, or of
    a directory that the check cannot know, as after `cd $X` (`subcommand`), so it is unknown;
    PASS without one."""
    if not any(
        writes(part, directory, boundaries=boundaries)
        for part, directory, boundaries in located_with_boundaries(tokens, cwd)
        if directory != cwd
    ):
        return PASS
    return push_refusal(tokens, cwd) or Verdict("ask", UNKNOWN)


def decide_leading_c(
    write: str,
    words: list[str],
    sub_at: int,
    cwd: str | None,
    *,
    single: bool,
) -> Verdict:
    """The verdict for a write that admits leading `-C <dir>` options (`LEADING_C_WRITES`)."""
    if not single or sub_at >= len(words) or words[sub_at] != write:
        return Verdict("ask", ALONE_C.format(write=write))
    if has_git_selector():
        return Verdict("ask", INHERITED_SELECTOR)
    target = leading_c_target(words, sub_at, cwd)
    if target is None:
        return Verdict(
            "ask",
            f"The check allows `git {write}` only with plain `-C <dir>` options and a known directory.",
        )
    arguments = words[sub_at + 1 :]
    if write == "cherry-pick":
        return cherry_pick(target)
    if write == "merge":
        return merge(arguments, target)
    return apply_patch(arguments, target)


def decide_alone(write: str, arguments: list[str], cwd: str) -> Verdict:
    """The verdict for a standalone `worktree remove` or `lease_push` in `cwd`."""
    if has_git_selector():
        return Verdict("ask", INHERITED_SELECTOR)
    return worktree_remove(arguments, cwd) if write == "worktree remove" else lease_push(arguments, cwd)


def decide(tokens: Tokens, cwd: str | None) -> Verdict:
    """The verdict on one reading of the command. A redirection's target is no word of a call
    (`unredirected`), but a redirection keeps the call from being alone. A write that only an alias
    of a directory that a `cd` moved to makes (`located`) is unknown and never alone."""
    words, boundaries = words_with_boundaries(unredirected(tokens))
    found = writes(words, cwd, boundaries=boundaries)
    if not found:
        return moved_write(tokens, cwd)
    write, index, first = found[0]
    arguments = words[first:]
    refusal = push_refusal(tokens, cwd)
    if refusal is not None:
        return refusal
    sub_at, unknown = subcommand(words, index, cwd, head=command_index(words))
    if unknown or write == "am":
        return Verdict("ask", UNKNOWN if unknown else "`git am` always requires approval.")
    single = len(words) == len(tokens) and index == 0 and words[0] == "git"
    if write in LEADING_C_WRITES:
        return decide_leading_c(write, words, sub_at, cwd, single=single)
    alone = single and words[1] == write.split()[0]
    if not alone or cwd is None:
        return Verdict(
            "ask",
            ALONE.format(write=write)
            if not alone
            else f"The check reads `git {write}` against the working directory, and the call names none.",
        )
    return decide_alone(write, arguments, cwd)


def may_be_unknown(keywords: str) -> bool:
    """True when the `joined` text `keywords` holds a word that ends in `git` (GIT_WORD) and after
    it a character by which the shell expands a word (EXPANSIONS), an inline alias or config
    include (ALIAS_CONFIG), a variable of git configuration (CONFIG_VARIABLE), or, as the
    subcommand, a name that is no builtin (GIT_NAMED), so that the check may not know the
    subcommand (`subcommand`)."""
    first_git = GIT_WORD.search(keywords)
    if first_git is None:
        return False
    rest = keywords[first_git.end() :]
    return (
        not EXPANSIONS.isdisjoint(rest)
        or ALIAS_CONFIG.search(rest) is not None
        or CONFIG_VARIABLE.search(keywords) is not None
        or any(found.group(1) not in BUILTINS for found in GIT_NAMED.finditer(keywords, first_git.start()))
    )


def unread_write(command: str, keywords: str, cwd: str | None) -> bool:
    """True when `command`, which `readings` cannot read, may hold a write of the check: a `$`
    before a quote or a backslash (ANSI_C_OPENER); or in its `joined` text `keywords` a word that
    ends in `git` (GIT_WORD), in any case, and after it, on any line, a keyword as a word of its
    own (KEYWORD_WORD) or an inline alias or config include (ALIAS_CONFIG); or such a word and
    right after it a word that the shell expands (GIT_EXPANDED), as `git pus{h,}` holds. A keyword
    in a heredoc body or a path with no `git` before it is none, and so is a `$` that does not
    follow `git` as its next
    word, as in the Julia line `s = "$x"`. An ANSI-C quote decodes its escapes into a word, as
    `$'\\x67it'` gives `git`, and `joined` decodes it only where its quotes pair as the shell pairs
    them. With no ANSI-C quote, a `git` call with a write of `writes` leaves in the `joined` text a
    word that ends in `git`, also where `joined` glues it to the line before, and its keyword after
    it, so the narrowing keeps each write that the check reads whose subcommand stands right after
    `git` or is a keyword. An alias is read too (`unread_alias`)."""
    if ANSI_C_OPENER.search(command) is not None or GIT_EXPANDED.search(keywords) is not None:
        return True
    first_git = GIT_WORD.search(keywords)
    if first_git is None:
        return False
    return (
        KEYWORD_WORD.search(keywords, first_git.end()) is not None
        or ALIAS_CONFIG.search(keywords, first_git.end()) is not None
        or LEASE_WORD.search(keywords, first_git.end()) is not None
        or unread_alias(keywords, cwd)
    )


def unread_alias(keywords: str, cwd: str | None) -> bool:
    """True when the `joined` text `keywords` of a command that `readings` cannot read can run an
    alias that writes: it assigns a variable of git configuration (CONFIG_VARIABLE), or it holds a
    word that ends in `git` and, as its subcommand (GIT_NAMED), a name that is no builtin and that
    the git configuration of `cwd` makes such an alias (`alias_writes`). Where the repository
    cannot be known, with no `cwd` or after a `cd` or `pushd` that starts a line or follows an
    operator (CD_WORD), every such name counts."""
    if CONFIG_VARIABLE.search(keywords) is not None:
        return True
    names = {found.group(1) for found in GIT_NAMED.finditer(keywords)} - BUILTINS
    if not names:
        return False
    if cwd is None or CD_WORD.search(keywords) is not None:
        return True
    return any(alias_writes(cwd, name) for name in sorted(names))


def check(call: Call) -> Verdict:
    """Allow safe forced worktree removals, cherry-picks, merges, patch applies and lease pushes;
    ask otherwise."""
    command = call.command
    keywords = joined(command)
    if call.action != "shell" or not (
        any(key in keywords for key in ("cherry-pick", "worktree", "push", "merge", "apply"))
        or KEYWORD_WORD.search(keywords) is not None
        or may_be_unknown(keywords)
    ):
        return PASS
    found = readings(command, nested=True)
    if found is None:
        if not unread_write(command, keywords, call.cwd):
            return PASS
        return Verdict("ask", "The check cannot read a command that may hold a git write.")
    verdict = strongest(decide(tokens, call.cwd) for tokens in found)
    if verdict.decision == "allow" and PLAIN.fullmatch(command) is None:
        return Verdict("ask", UNPLAIN)
    return verdict
