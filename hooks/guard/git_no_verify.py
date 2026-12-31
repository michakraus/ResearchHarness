"""Refuse a `git commit` that skips its hooks; refuse a `git push` that skips its hooks unless the
pushed commits change only `.githooks/`, `.github/` and `codecov.yml`.

The pre-commit hook runs the static checks of a package and the pre-push hook its suite, so a
commit or push that skips them lands code that no check read. A push of a maintenance commit, one
that changes the generated hooks or workflows, or the Codecov configuration that `harness
workflows` installs beside them, and nothing else, may skip the suite: the suite does not run
those files.

The check finds each `git` call of each part of the command as the git write check finds it
(`git_writes.located`, `git_writes.subcommand`): after the global options of `git` such as `-C`,
behind another command as in `find -exec`, in any case as `GIT`, and inside the script of
`sh -c`, `bash -c` or `eval`. A call skips its hooks when its arguments hold `--no-verify` or a
prefix of it that git takes (`--no-veri` and longer), or, for `git commit`, `-n`, also inside a
cluster of short options such as `-an`; or when a `-c` or `--config-env` before the subcommand
sets `core.hooksPath`, in any case. The value of an option that takes one, such as the message of
`-m`, is no option, and nothing after `--` is one.

  * **`git commit`** that skips its hooks: deny.
  * **`git push`** that skips its hooks: read the commits that it pushes in the repository of the
    call (the working directory moved by each `cd` before the part and each `-C` or `--git-dir`
    of the call), and pass only when each of them changes paths below `.githooks/` and `.github/`
    and the file `codecov.yml` at the top alone; deny otherwise. The commits of a refspec are
    those that its source reaches and the remote-tracking ref of its destination does not hold:
    `git log --name-only <source> --not refs/remotes/<remote>/<branch>`. So a branch that the
    remote already holds under another name still counts in full against `main`. A merge counts
    with the paths that it changes against every parent (`--diff-merges=dense-combined`), so a
    merge of the default branch into a maintenance branch adds no path to the commit scan. The
    source tree must also change only maintenance paths relative to the destination. A refspec's
    source is the part before `:`, with a leading `+` removed; an empty source before a destination deletes
    and pushes nothing; an explicit destination must name a full `refs/heads/<branch>` ref.
    Without a `:` the destination is the branch of the source's name, the current branch
    for `HEAD`. With no refspec, the source is `HEAD` and the destination is the one of `@{push}`.
  * **A push whose commits the check cannot tell**: deny, with the reason. That is a push with
    `--all`, `--mirror`, `--tags`, `--branches` or `--follow-tags` (including abbreviations);
    configured tag following or mirroring; a remote selected only through `--repo`;
    the matching refspec `:`; a source or
    destination with a glob, a brace, `$` or a backtick, or one that starts with `-`; a
    destination outside `refs/heads/` or given in shorthand; a destination with no remote-tracking
    ref, as a new branch; a refspec without `:` where `push.default` is `upstream` or `tracking` or the remote
    has a `remote.<name>.push` refspec, which can push it to a branch of another name; no refspec
    where `@{push}` names no branch of the remote, `push.default` is `matching` or the remote has
    a `remote.<name>.push` refspec; a `-c` or `--config-env` before the subcommand that sets
    anything but `core.hooksPath`, which the check's own `git` does not read; a repository that
    the check cannot place, as after `cd $X` or after an assignment of `GIT_DIR`, `GIT_WORK_TREE`
    or `GIT_COMMON_DIR`; and a `git` that fails or times out.
  * **A subcommand that the check cannot know**, such as `git pus{h,}` or an alias that can write
    (`git_writes.subcommand`), with `--no-verify` after it: deny.

A command that `shell.readings` cannot read is denied when its `joined` text holds `--no-veri` or
`hookspath`, in any case. A permission rule cannot state this: it sees neither the cluster `-an`
nor the commits that a push carries.
"""

import re

from .contract import PASS, Call, Verdict, strongest
from .git_parse import CONFIGURING, HOOKS_PATH, GitSummary, git_invocations, parse_global
from .git_writes import (
    EXPANSIONS,
    OverBudget,
    PartContext,
    RepositoryResolver,
    command_index,
    configuring,
    git,
    located_with_boundaries,
    push_arguments,
    push_option_width,
    subcommand,
)
from .shell import Tokens, joined, readings

NO_VERIFY = "--no-verify"
# The shortest prefix of `--no-verify` that git takes: `--no-ver` is also one of `--no-verbose`.
SHORTEST = "--no-veri"
# The directories, and the files at the top of the repository, whose change alone lets a push skip
# its hooks: the generated hooks and workflows, and the Codecov configuration that
# `harness workflows` installs beside them.
MAINTENANCE = (".githooks/", ".github/")
MAINTENANCE_FILES = ("codecov.yml",)
# The options of `git push` that push refs that no refspec names.
UNNAMED = ("--all", "--mirror", "--tags", "--branches", "--follow-tags")
# The long options of `git commit` that take the next word as their value; git also takes a unique
# prefix of each.
COMMIT_VALUED = (
    "--message",
    "--file",
    "--reuse-message",
    "--reedit-message",
    "--template",
    "--author",
    "--date",
    "--fixup",
    "--squash",
    "--cleanup",
    "--trailer",
    "--pathspec-from-file",
)
# The short options of `git commit` that take a value: attached or the next word (`-m`), or only
# attached (`-S<key>`, `-u<mode>`), so that the rest of the cluster is the value.
COMMIT_SHORT_VALUED = frozenset("mFCct")
COMMIT_SHORT_ATTACHED = frozenset("Su")
# An assignment of a variable that moves the repository of `git`, also as the operand of `export`.
PLACING = re.compile(r"GIT_(?:DIR|WORK_TREE|COMMON_DIR)=")
# The paths of the pushed commits that a reason names.
NAMED = 5

COMMIT = """Refused: {command}

`{flag}` skips the pre-commit hook of `git commit`, so the commit lands code that no check read.
Run the commit without it, and fix what the hook reports.
"""

PUSH = """Refused: {command}

`{flag}` skips the pre-push hook of `git push`, which runs the suite. It is for a maintenance push
only: one whose commits change `.githooks/`, `.github/` and `codecov.yml` alone. {why} Push
without `{flag}`.
"""

UNKNOWN = """Refused: {command}

The check cannot tell which command `git` runs here, and the call skips its hooks with `{flag}`.
Run it without `{flag}`.
"""

UNREAD = """Refused: the check cannot read a command that may skip a git hook with `--no-verify` or
`core.hooksPath`. Run the git command without it, as a Bash call of its own.
"""


def is_no_verify(word: str) -> bool:
    """Whether `word` is `--no-verify` or a prefix of it that git takes."""
    return word.startswith(SHORTEST) and NO_VERIFY.startswith(word)


def hooks_path(words: list[str], index: int, at: int, *, parsed: GitSummary | None = None) -> bool:
    """Whether a `-c` or `--config-env` among the global options `words[index + 1 : at]` of the
    `git` at `index` sets `core.hooksPath`."""
    if parsed is not None:
        return parsed.has_hooks_path
    options = parse_global(words[index + 1 : at], 0).options
    return any(
        option.name in CONFIGURING and HOOKS_PATH.match(option.value or "") is not None for option in options
    )


def configures(words: list[str], index: int, at: int, *, parsed: GitSummary | None = None) -> bool:
    """Whether a `-c` or `--config-env` among the global options `words[index + 1 : at]` of the
    `git` at `index` sets a configuration value other than `core.hooksPath`: the `git` of the
    check does not read it."""
    if parsed is not None:
        return parsed.has_other_config
    options = parse_global(words[index + 1 : at], 0).options
    return any(
        option.name in CONFIGURING and HOOKS_PATH.match(option.value or "") is None for option in options
    )


def _commit_option_step(argument: str) -> tuple[str | None, int]:
    """Classify one `git commit` argument as `(skip_flag, width)`; `width == 0` stops at `--`."""
    if argument == "--":
        return None, 0
    if argument.startswith("--"):
        name, equals, _ = argument.partition("=")
        if is_no_verify(name):
            return argument, 1
        valued = (
            not equals and len(name) > len("--") and any(option.startswith(name) for option in COMMIT_VALUED)
        )
        return None, 2 if valued else 1
    width = 1
    if argument.startswith("-") and argument != "-":
        for at, letter in enumerate(argument[1:], start=2):
            if letter == "n":
                return argument, 1
            if letter in COMMIT_SHORT_VALUED:
                width = 2 if at == len(argument) else 1
                break
            if letter in COMMIT_SHORT_ATTACHED:
                break
    return None, width


def commit_flag(arguments: list[str]) -> str | None:
    """The argument of `git commit <arguments>` that skips the hook, or None. The value of an
    option of COMMIT_VALUED, or of a prefix of one, and the rest of a cluster after a letter of
    COMMIT_SHORT_VALUED or COMMIT_SHORT_ATTACHED, is no option."""
    index = 0
    while index < len(arguments):
        flag, width = _commit_option_step(arguments[index])
        if flag is not None:
            return flag
        if not width:
            return None
        index += width
    return None


def commit_flags(words: list[str]) -> list[str | None]:
    """For each possible argument start, the first hook-skipping option of `git commit`, or None."""
    size = len(words)
    found: list[str | None] = [None] * (size + 2)
    for index in range(size - 1, -1, -1):
        flag, width = _commit_option_step(words[index])
        if flag is not None:
            found[index] = flag
        elif width:
            found[index] = found[index + width]
        else:
            found[index] = None
    return found[: size + 1]


def push_flag(arguments: list[str]) -> str | None:
    """The option of `git push <arguments>` that skips the hook, or None."""
    options, _ = push_arguments(arguments)
    return next((option for option in options if is_no_verify(option)), None)


def push_flags(words: list[str]) -> list[str | None]:
    """For each possible argument start, the first `--no-verify` option of `git push`, or None."""
    size = len(words)
    found: list[str | None] = [None] * (size + 2)
    for index in range(size - 1, -1, -1):
        word = words[index]
        if word == "--":
            found[index] = None
            continue
        width = push_option_width(word)
        if width:
            found[index] = word if is_no_verify(word) else found[index + width]
        else:
            found[index] = found[index + 1]
    return found[: size + 1]


def push_tracking(directory: str) -> str | None:
    """The remote-tracking ref that `@{push}` of the current branch names in `directory`, such as
    `refs/remotes/origin/main`; None when git names none."""
    found = git(directory, "rev-parse", "--symbolic-full-name", "@{push}")
    ref = found.strip() if found is not None else ""
    return ref if ref.startswith("refs/remotes/") else None


def remote_of(tracking: str, directory: str) -> str | None:
    """The remote of the remote-tracking ref `tracking`: the longest name of `git remote` that it
    starts with; None when no name does or git fails."""
    remotes = git(directory, "remote")
    ref = tracking.removeprefix("refs/remotes/")
    names = [name for name in (remotes or "").split() if ref.startswith(f"{name}/")]
    return max(names, key=len) if names else None


def push_config_risk(
    remote: str, directory: str, *, implicit_remote: bool, implicit_refspec: bool
) -> str | None:
    """Why push configuration can add targets, or None if the check can use its usual analysis.

    With no named remote, a tracking ref is not enough to identify the remote: a fetch
    refspec can put a remote's refs under another name. Check all mirror settings then.
    """
    listed = git(directory, "config", "--list", "-z")
    if listed is None:
        return "`git config` fails in the repository."
    settings = [entry.partition("\n") for entry in listed.split("\0")]
    keys = {key for key, _, _ in settings}
    for key in sorted(keys):
        mirror = (
            implicit_refspec
            and key.startswith("remote.")
            and key.endswith(".mirror")
            and (implicit_remote or key == f"remote.{remote}.mirror")
        )
        if (mirror or key == "push.followtags") and git(
            directory, "config", "--type=bool", "--get", key
        ) != "false\n":
            return f"The check cannot rule out additional refs from `{key}`."
    mapped = f"remote.{remote}.push".lower()
    if implicit_refspec and any(
        (key.lower() == "push.default" and value == "matching") or key.lower() == mapped
        for key, _, value in settings
    ):
        return "The push names no refspec, and the configuration can push more than `HEAD`."
    return None


def unreadable(remote: str, refspecs: list[str], directory: str) -> str | None:
    """Why the check cannot tell what the `refspecs` of a `git push` to `remote` update, or None: a
    source with an expansion or a leading `-`, the matching refspec `:`, or a refspec without a `:`
    that the configuration can push to a branch of another name (`remaps`)."""
    for refspec in refspecs:
        source = refspec.removeprefix("+").partition(":")[0]
        if not EXPANSIONS.isdisjoint(source) or source.startswith("-"):
            return f"The check cannot read the refspec `{refspec}`."
        if refspec.removeprefix("+") == ":":
            return f"The refspec `{refspec}` pushes every matching branch."
    return remaps(remote, directory) if any(":" not in refspec for refspec in refspecs) else None


def remaps(remote: str, directory: str) -> str | None:
    """Why a refspec of a `git push` to `remote` without a `:` can update a branch of another name:
    the remote has a `remote.<name>.push` refspec, which git applies to it, or `push.default` is
    `upstream` or `tracking`, which pushes a branch to its upstream; None when neither holds."""
    listed = git(directory, "config", "--list", "-z")
    if listed is None:
        return "`git config` fails in the repository."
    settings = [entry.partition("\n") for entry in listed.split("\0")]
    mapped = f"remote.{remote}.push".lower()
    if any(
        (key.lower() == "push.default" and value in ("upstream", "tracking")) or key.lower() == mapped
        for key, _, value in settings
    ):
        return "A refspec names no destination, and the configuration can push it to another branch."
    return None


def destination(source: str, target: str | None, directory: str) -> str | None:
    """The branch of the remote that a refspec with `source` and the destination `target` (None
    without a `:`) updates; None when the check cannot tell, as for a tag or an expansion. Without
    a destination, git pushes a branch to the branch of its own name, and `HEAD` to the current
    branch."""
    # An explicit shorthand can match a different ref on the remote than the local
    # tracking name suggests. Do not guess which ref the remote advertises.
    if target is not None and not target.startswith("refs/heads/"):
        return None
    if target is None:
        if source == "HEAD":
            found = git(directory, "symbolic-ref", "--short", "-q", "HEAD")
            return found.strip() or None if found is not None else None
        target = source
    if not EXPANSIONS.isdisjoint(target) or target.startswith("-"):
        return None
    if target.startswith("refs/heads/"):
        return target.removeprefix("refs/heads/") or None
    return None if target.startswith("refs/") else target


def push_option_risk(options: list[str], *, implicit_remote: bool) -> str | None:
    """Why options prevent the check from enumerating the targets, or None."""
    for option in options:
        if not option.startswith("--"):
            continue
        name = option.partition("=")[0]
        if any(bulk.startswith(name) for bulk in UNNAMED):
            return f"`{name}` can push refs that no refspec names."
        if implicit_remote and "--repo".startswith(name):
            return "The check cannot determine the remote selected by `--repo`."
    return None


def targets_of(arguments: list[str], directory: str) -> list[tuple[str, str]] | str:
    """The (source, remote-tracking ref of its destination) of each refspec of `git push
    <arguments>`, or the reason that the check cannot tell them (`unreadable`). A refspec with an
    empty source and a destination deletes and pushes nothing."""
    options, named = push_arguments(arguments)
    reason = push_option_risk(options, implicit_remote=not named)
    if reason is not None:
        return reason
    if not named[1:]:
        tracking = push_tracking(directory)
        remote = remote_of(tracking, directory) if tracking is not None else None
        if tracking is None or remote is None or (named and named[0] != remote):
            return "The push names no refspec, and `@{push}` names no branch of its remote."
        more = push_config_risk(remote, directory, implicit_remote=not named, implicit_refspec=True)
        return more if more is not None else [("HEAD", tracking)]
    remote = named[0]
    reason = push_config_risk(remote, directory, implicit_remote=False, implicit_refspec=False) or unreadable(
        remote, named[1:], directory
    )
    if reason is not None:
        return reason
    targets: list[tuple[str, str]] = []
    for refspec in named[1:]:
        source, colon, target = refspec.removeprefix("+").partition(":")
        if not source:
            continue
        branch = destination(source, target if colon else None, directory)
        if branch is None:
            return (
                f"The check cannot tell which branch the refspec `{refspec}` updates. "
                "Name an explicit destination as `refs/heads/<branch>`."
            )
        targets.append((source, f"refs/remotes/{remote}/{branch}"))
    return targets


def pushed_paths(arguments: list[str], directory: str) -> list[str] | str:
    """The paths changed by the pushed commits or by the destination tree update, or the reason
    the check cannot tell them. Both comparisons use each destination's remote-tracking ref."""
    found = targets_of(arguments, directory)
    if isinstance(found, str):
        return found
    paths: list[str] = []
    for source, tracking in found:
        baseline = git(directory, "rev-parse", "--verify", "--quiet", f"{tracking}^{{commit}}")
        if baseline is None:
            short = tracking.removeprefix("refs/remotes/")
            return f"No remote-tracking ref `{short}` shows what the push adds to its destination."
        tip = git(directory, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{source}^{{commit}}")
        if tip is None:
            return "The check cannot resolve the push source to a commit."
        baseline, tip = baseline.strip(), tip.strip()
        out = git(
            directory,
            "log",
            "--format=",
            "--name-only",
            "-z",
            "--diff-merges=dense-combined",
            tip,
            "--not",
            baseline,
            "--",
        )
        if out is None:
            return "`git log` of the pushed commits fails."
        paths += [path.strip("\n") for path in out.split("\0") if path.strip("\n")]
        # A combined merge diff can omit changes relative to the destination.
        changed = git(
            directory,
            "diff-tree",
            "-r",
            "--name-only",
            "-z",
            "--no-renames",
            "--ignore-submodules=none",
            baseline,
            tip,
            "--",
        )
        if changed is None:
            return "The tree comparison for the push destination fails."
        paths.extend(filter(None, changed.split("\0")))
    return list(dict.fromkeys(paths))


def push_verdict(command: str, flag: str, arguments: list[str], directory: str | None) -> Verdict:
    """The verdict on a `git push <arguments>` that skips its hook with `flag`, in `directory`."""
    if directory is None:
        why = "The check cannot place the repository of the push."
        return Verdict("deny", PUSH.format(command=command, flag=flag, why=why))
    paths = pushed_paths(arguments, directory)
    if isinstance(paths, str):
        return Verdict("deny", PUSH.format(command=command, flag=flag, why=paths))
    others = [path for path in paths if not path.startswith(MAINTENANCE) and path not in MAINTENANCE_FILES]
    if not others:
        return PASS
    listed = ", ".join(f"`{path}`" for path in others[:NAMED]) + (", …" if len(others) > NAMED else "")
    why = f"The pushed commits or destination update change {listed}."
    return Verdict("deny", PUSH.format(command=command, flag=flag, why=why))


class _FlagTables:
    """Lazy O(N) suffix flag tables for one part of a command."""

    __slots__ = ("_commit", "_push", "_words")

    def __init__(self, words: list[str]) -> None:
        self._words = words
        self._push: list[str | None] | None = None
        self._commit: list[str | None] | None = None

    def push(self, start: int) -> str | None:
        if self._push is None:
            self._push = push_flags(self._words)
        return self._push[start]

    def commit(self, start: int) -> str | None:
        if self._commit is None:
            self._commit = commit_flags(self._words)
        return self._commit[start]


def _part_verdict(
    command: str,
    words: list[str],
    context: PartContext,
    boundaries: frozenset[int],
    placed: int,
) -> Verdict:
    """The strongest verdict on the `git` calls of one part of the command."""
    tables = _FlagTables(words)
    passed_pushes: set[tuple[int, str | None]] = set()
    for index, parsed in git_invocations(words, boundaries=boundaries):
        at, unknown = subcommand(words, index, context, parsed=parsed)
        name = words[at] if at < len(words) else None
        arg_start = min(at + 1, len(words))
        hooks = hooks_path(words, index, at, parsed=parsed)
        if unknown:
            flag = "-c core.hooksPath" if hooks else tables.push(arg_start)
            if flag is not None:
                return Verdict("deny", UNKNOWN.format(command=command, flag=flag))
        elif name == "commit":
            flag = "-c core.hooksPath" if hooks else tables.commit(arg_start)
            if flag is not None:
                return Verdict("deny", COMMIT.format(command=command, flag=flag))
        elif name == "push":
            flag = "-c core.hooksPath" if hooks else tables.push(arg_start)
            if flag is not None and configures(words, index, at, parsed=parsed):
                why = "A `-c` or `--config-env` sets configuration that the check does not read."
                return Verdict("deny", PUSH.format(command=command, flag=flag, why=why))
            if flag is not None:
                resolved = None if placed < index else context.repository(words, index, at)
                repository = None if isinstance(resolved, OverBudget) else resolved
                key = (at, repository)
                if key not in passed_pushes:
                    verdict = push_verdict(command, flag, words[arg_start:], repository)
                    if verdict.decision == "deny":
                        return verdict
                    passed_pushes.add(key)
    return PASS


def verdict_of(tokens: Tokens, cwd: str | None) -> Verdict:
    """The strongest verdict on the `git` calls of one reading of the command."""
    command = " ".join(text for _, text in tokens)
    configured_before = placed_before = False
    for words, directory, boundaries in located_with_boundaries(tokens, cwd):
        configured = -1 if configured_before else configuring(words)
        placed = (
            -1
            if placed_before
            else next((index for index, word in enumerate(words) if PLACING.match(word)), len(words))
        )
        repos = RepositoryResolver(words, directory)
        context = PartContext(directory, configured, command_index(words), repos)
        verdict = _part_verdict(command, words, context, boundaries, placed)
        if verdict.decision == "deny":
            return verdict
        configured_before = configured_before or configuring(words) < len(words)
        placed_before = placed_before or placed < len(words)
    return PASS


def check(call: Call) -> Verdict:
    """Deny a `git commit` that skips its hook, and a `git push` that skips its hook with commits
    that change more than `.githooks/`, `.github/` and `codecov.yml`."""
    command = call.command
    keywords = joined(command)
    lowered = keywords.lower()
    if call.action != "shell" or "git" not in lowered:
        return PASS
    if SHORTEST not in keywords and "hookspath" not in lowered and "commit" not in lowered:
        return PASS
    found = readings(command, nested=True)
    if found is None:
        return Verdict("deny", UNREAD) if SHORTEST in keywords or "hookspath" in lowered else PASS
    return strongest(verdict_of(tokens, call.cwd) for tokens in found)
