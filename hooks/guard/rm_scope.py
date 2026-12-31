"""Refuse a recursive `rm` outside the scratch zones; ask for a `git rm` outside a worktree or a
`git merge` outside a worktree and off a non-default own-organisation branch.

The check follows the working directory through each `cd` of the command and resolves every
operand. A `cd` that can fail, and one that one shell runs as its own and another in a child,
leave either directory, and the check reads the commands after it in both (`moved_to`). Loops
with directory moves can start another iteration or finish in an unknown directory. A sure
`cd` (`shell.flow`) leaves only the new one up to the end of its scope: the rest of its `&&`
list, every command after an outermost `cd x || exit`, or the `then` of `if cd x`. Plain `pushd`
and `popd` follow the known part of the directory stack (`moved_by`). Past DIRECTORIES,
the check reads the first directory and an unknown one. A recursive `rm` of a relative operand
after a `cd` to a directory that the check cannot know asks, and so does one whose operands need
more than EXTRA further resolutions (TOO_MANY). The body of each command substitution, also one
inside double quotes, in a heredoc whose delimiter holds no quote or in the script of `sh -c`,
`eval` or `trap`, is read as a command of its own in every directory that a part of the command
reaches (`judged`); past BODY_BYTES of such bodies and of the scripts that hold them, the check
asks (TOO_MANY_BODIES).

  * **`rm`**: pass when every operand lies strictly below a worktree, `~/Research/.worktrees/<name>/`,
    or strictly below `~/Research/.scratch/`. Ask when a preceding command in the same reading
    may change a zone path before a recursive removal. Deny a **recursive** `rm` of any other path
    under the parent of the home directory (`/Users` on macOS, `/home` on Linux), or of `/` or that parent
    itself. A plain `rm` outside the zones, and an operand the check cannot resolve (a variable
    other than `$HOME`, a command substitution), pass: the sandbox and the rules decide.
    Globs whose destinations cannot be established ask.
  * **`git rm`**: pass when git's directory lies in a worktree, no `GIT_DIR`, `GIT_WORK_TREE` or
    `GIT_COMMON_DIR` is inherited in the environment, and no `-f`/`--force` is given; otherwise ask.
  * **`git merge`**: pass when git's directory lies in a worktree or on a non-default branch of an
    own-organisation checkout with a readable `refs/remotes/origin/HEAD` (`known_defaults`). When
    `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is inherited in the environment, always ask
    (after checking for a missing `cwd` on a relative merge). Elsewhere, or aimed at another
    repository by `--git-dir` or `--work-tree`, ask, except for `--abort` alone, a merge whose
    every option before `--` is in `SAFE_MERGE_FLAGS` and includes `--ff-only` or `--no-edit`, or a
    merge of `origin/main` or `origin/master` alone with `-m <message>` (`upstream_merge`). A
    checkout of an own GitLab group counts as an own-organisation one (`own_merge_origin`).

Git's directory is the working directory, moved by each `-C <dir>` of the command as a `cd` moves
it (`git_directory`), so `git -C <worktree> merge …` is read as `cd <worktree> && git merge …`.
In a directory other than the call's, Antigravity lifts git out of its sandbox only in the `-C`
form. A `-C` whose directory the check
cannot know, such as one with a variable or a glob, leaves git outside every worktree.

A command that mentions `rm` or `merge` and cannot be read asks, as does one with a script left
unread at the script depth limit. An operand or a `git rm` or
`git merge` that only the call's working directory resolves is denied when the call names none.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path, PurePosixPath

from . import dir_track, git_parse
from .contract import PASS, Call, Verdict, needs_cwd, strongest
from .gh_api_writes import own_gitlab_groups, own_organisations
from .git_parse import INHERITED_SELECTOR, has_git_selector, parse_global
from .paths import Place, place
from .path_list import READ_ONLY, SUBSTITUTION, inner_texts, substitution_bodies
from .shell import (
    DEPTH,
    Quoted,
    Simple,
    Tokens,
    builtin_commands,
    cached_readings,
    cut_heredocs,
    flow,
    joined,
    program,
    readings,
)

HOME = str(Path.home().resolve())
ROOT = Path(HOME, "Research").resolve()
WORKTREES = ROOT.joinpath(".worktrees").parts
SCRATCH = ROOT.joinpath(".scratch").parts
USERS = PurePosixPath(HOME).parent.parts

LEADING_HOME = re.compile(r"^\$(?:HOME|\{HOME\})(?=/|$)")
GLOB = frozenset("*?[{")
SIMPLE_LEAF = re.compile(r"[a-zA-Z0-9._*?-]+")
RECURSIVE = "--recursive"
# These commands cannot create or install a replacement ancestor. The shell reader also
# retains function and repeat headers as simple commands; their bodies are read separately.
NO_REPLACEMENT = READ_ONLY | {"date", "exit", "rm", "function", "repeat"}
# The directories in which `moved_to` follows a command; a `cd` that can fail doubles them.
DIRECTORIES = 4
# The resolutions of `rm` operands that `decide` makes besides one per operand, in the other
# directories where an `rm` can run, so that a command of 1 MiB costs it a bounded time.
EXTRA = 4096
# The bytes of command substitution bodies that `judged` reads in one call, each body once for each
# directory where it can run, so that a command of 1 MiB full of them costs it a bounded time. Each
# body also costs BODY_COST bytes, the work of reading a text at all, so that many short bodies do too.
# Each script that `bodies_of` reads costs its length and BODY_COST once.
BODY_BYTES = 1 << 18
BODY_COST = 256

TAKES_VALUE = git_parse.GLOBAL_VALUE
ELSEWHERE = git_parse.ELSEWHERE
ENV_REPO_SELECTORS = git_parse.ENV_REPO_SELECTORS
GIT_TIMEOUT = 5
# A remote on GitHub, with no `?`, `#` or `\` before an `@`, which can end the host there.
GITHUB_ORIGIN = re.compile(
    r"^(?:https://(?:[^@/?#\\]+@)?github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"([A-Za-z0-9-]+)/[A-Za-z0-9._-]+?(?:\.git)?/?$"
)
# The host and the path of a remote on any host, with no `%` and no segment `.` or `..`, so that the
# path names the group that the server reads, and with the user part of GITHUB_ORIGIN.
HOST_ORIGIN = re.compile(
    r"^(?:https://(?:[^@/?#\\]+@)?(?P<web>[A-Za-z0-9.-]+)/|ssh://git@(?P<ssh>[A-Za-z0-9.-]+)/|git@(?P<scp>[A-Za-z0-9.-]+):)"
    r"(?P<path>(?:(?!\.\.?/)[A-Za-z0-9._-]+/)+(?!\.\.?/?$)[A-Za-z0-9._-]+)/?$"
)
DEFAULT_BRANCHES = frozenset({"main", "master"})
# The remote-tracking refs whose merge with a message `upstream_merge` takes as plain.
UPSTREAM = frozenset({"origin/main", "origin/master"})
SAFE_MERGE_FLAGS = frozenset(
    {
        "--ff-only",
        "--no-edit",
        "-q",
        "--quiet",
        "-v",
        "--verbose",
        "--stat",
        "--no-stat",
        "--summary",
        "--progress",
        "--no-progress",
        "--log",
        "--no-log",
    }
)

MESSAGE = """Refused: {segment}

`{operand}` resolves to {path}, outside the zones where a recursive `rm` runs: below a
worktree, `~/Research/.worktrees/<name>/`, and below `~/Research/.scratch/`.

  * A worktree itself: `git worktree remove <path>` from the main checkout.
  * Build output in a checkout: remove it in a worktree, or name the files with a plain `rm`.
  * A probe environment: put it under `~/Research/.scratch/<task>/` and remove it there.
  * After a `cd`: the check also reads the directory before it, past the `&&` list that the `cd`
    starts, since the shell runs a command there where it was when the `cd` fails. Join the
    commands to the `cd` with `&&`, or write `cd <dir> || exit` first.
"""

CHANGED_PATH = (
    "`{segment}` uses a path another command in this call may change before removal. "
    "Run the removal in a separate shell call so the guard can check the path again."
)

UNREADABLE = "rm-scope could not read a command that mentions rm or merge."
SCRIPT_LIMIT = "rm-scope could not inspect all nested scripts. Reduce the nesting or review the command."

UNKNOWN_DIRECTORY = (
    "`{segment}` removes a relative path, but the check cannot determine the working directory. "
    "Use an absolute removal path or enter a known directory with `cd <dir> &&`."
)

UNKNOWN_GLOB = (
    "The recursive removal pattern `{operand}` may traverse directories the check cannot resolve. "
    "Name the removal paths explicitly or approve the command."
)

TOO_MANY = (
    "`{segment}` can run in several directories, after a `cd` that can fail, and its operands are "
    "too many for the check to read in each. Join each `cd` with `&&`."
)

TOO_MANY_BODIES = (
    "The command substitutions of the command that name `rm` or `merge` are more than the check "
    "reads in all the directories where they can run, so it cannot tell what they remove. Split "
    "the command."
)


class Missing:
    """The working directory of a call that names none."""


MISSING = Missing()
type Cwd = Place | Missing | None  # None: a `cd` went to a directory that cannot be known


class NeedsCwdError(Exception):
    """An operand or a `git` command that only the call's missing working directory resolves."""


def expand(word: str) -> str | None:
    """The word with a leading `~` or `$HOME` expanded; None when anything else is left for the
    shell."""
    if word == "~" or word.startswith("~/"):
        word = HOME + word[1:]
    word = LEADING_HOME.sub(lambda _: HOME, word)
    if "$" in word or "`" in word or word.startswith("~"):
        return None
    return word


def resolve(word: str, cwd: Cwd) -> Place | None:
    """Resolve a literal operand, without following its last name unless it denotes a directory."""
    path = expand(word)
    return None if path is None or not GLOB.isdisjoint(path) else resolve_path(path, cwd)


def resolve_path(path: str, cwd: Cwd) -> Place | None:
    """Walk an expanded operand in filesystem order, keeping a final symlink as a directory entry
    unless the operand ends with a slash or a final dot component."""
    pure = PurePosixPath(path)
    if pure.is_absolute():
        base = Place.anchor()
        names = pure.parts[1:]
    elif isinstance(cwd, Missing):
        raise NeedsCwdError
    elif cwd is None:
        return None
    else:
        base = cwd
        names = pure.parts
    for name in names[:-1]:
        base = base.parent() if name == ".." else base.child(name, "real")
    if not names:
        return base
    last = names[-1]
    if last == "..":
        return base.parent()
    return base.child(last, "real") if path.endswith(("/", "/.")) else base.joined(last)


def uncertain_glob(word: str, path: str | None) -> bool:
    """Only a simple wildcard in the last component has the scope of a literal entry there.
    Shell readings do not retain which individual wildcard characters were quoted."""
    if path is None:
        return not GLOB.isdisjoint(word)
    if GLOB.isdisjoint(path):
        return False
    parent, _, leaf = path.rpartition("/")
    return not GLOB.isdisjoint(parent) or SIMPLE_LEAF.fullmatch(leaf) is None or "**" in leaf


def below(path: Place, root: tuple[str, ...]) -> bool:
    """True when the path lies strictly below `root`, a root other than `/`."""
    return len(root) > 1 and path.below(root)


def in_zone(path: Place) -> bool:
    """True when the path lies strictly below a worktree, or strictly below `.scratch`."""
    if below(path, SCRATCH):
        return True
    return below(path, WORKTREES) and path.size > len(WORKTREES) + 1


def guarded(path: Place) -> bool:
    """True when a recursive `rm` of the path is refused."""
    return path.size == 1 or (path.size == len(USERS) and path.starts(USERS)) or below(path, USERS)


def rm_arguments(words: list[str]) -> tuple[bool, list[str]]:
    """(recursive, operands) for an `rm` invocation."""
    recursive, flags_done = False, False
    operands: list[str] = []
    for word in words[1:]:
        if not flags_done and word == "--":
            flags_done = True
        elif not flags_done and word.startswith("--"):
            # GNU `rm` takes a unique prefix of a long option; `--r` is one of `--recursive`.
            recursive = recursive or (len(word) > len("--") and RECURSIVE.startswith(word))
        elif not flags_done and word.startswith("-") and word != "-":
            recursive = recursive or "r" in word or "R" in word
        else:
            operands.append(word)
    return recursive, operands


def git_subcommand(words: list[str]) -> tuple[str | None, list[str], bool, list[str]]:
    """(subcommand, its arguments, points elsewhere, the directories of its `-C` options in order)
    for a `git` invocation."""
    parsed = parse_global(words)
    if parsed.subcommand is None:
        return None, [], parsed.elsewhere, list(parsed.directories)
    return (
        parsed.subcommand,
        words[parsed.subcommand_index + 1 :],
        parsed.elsewhere,
        list(parsed.directories),
    )


def quoted_tilde(value: str) -> bool:
    """True when a leading `~` or its `/` is quoted, so the shell passes a literal `~`."""
    if not value.startswith("~") or not isinstance(value, Quoted):
        return False
    slash = value.find("/")
    return value.quote_at <= (len(value) if slash < 0 else slash)


def git_directory(cwd: Cwd, directories: list[str]) -> Cwd:
    """The directory where `git` runs from `cwd` after its `-C` options `directories`, each read
    from the one before, as git reads them: None when one cannot be known, an empty one, a quoted
    tilde, a variable other than `$HOME` or a glob."""
    for word in directories:
        if not word or quoted_tilde(word):
            return None
        path = expand(word)
        if path is None or GLOB & set(path):
            return None
        if PurePosixPath(path).is_absolute():
            cwd = place(path, "real")
        elif cwd is None or isinstance(cwd, Missing):
            return cwd
        else:
            cwd = cwd.go(path, "real")
    return cwd


def options(arguments: list[str]) -> list[str]:
    """The arguments before `--`."""
    return arguments[: arguments.index("--")] if "--" in arguments else arguments


def git_rm_forced(arguments: list[str]) -> bool:
    """True when a `git rm` carries `-f` or `--force`, also in a short cluster."""
    return any(
        word == "--force" or (word.startswith("-") and not word.startswith("--") and "f" in word)
        for word in options(arguments)
    )


def upstream_merge(arguments: list[str]) -> bool:
    """True when `arguments` merges one ref of UPSTREAM and nothing else, with one `-m <message>` or
    more and no other option outside `SAFE_MERGE_FLAGS`. A message only replaces the default one."""
    rest: list[str] = []
    messages = 0
    words = iter(arguments)
    for word in words:
        if word != "-m":
            rest.append(word)
        elif next(words, None) is None:
            return False
        else:
            messages += 1
    refs = [word for word in rest if word not in SAFE_MERGE_FLAGS]
    return messages > 0 and len(refs) == 1 and refs[0] in UPSTREAM


def plain_merge(arguments: list[str]) -> bool:
    """True when `arguments` is `--abort` alone or an `upstream_merge`, or every option token before
    `--` is in `SAFE_MERGE_FLAGS` and at least one of `--ff-only` or `--no-edit` is present."""
    if arguments == ["--abort"] or upstream_merge(arguments):
        return True
    flags = [word for word in options(arguments) if word.startswith("-")]
    return all(word in SAFE_MERGE_FLAGS for word in flags) and ("--ff-only" in flags or "--no-edit" in flags)


def git_merge_asks(arguments: list[str]) -> bool:
    """True when a `git merge` outside a worktree and off a non-default own branch asks."""
    return not plain_merge(arguments)


def git_read(directory: str, *arguments: str) -> str | None:
    """The stdout of `git -C <directory> <arguments>`, or None when git fails or times out."""
    executable = shutil.which("git")
    if executable is None:
        return None
    try:
        result = subprocess.run(
            [executable, "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", directory, *arguments],
            capture_output=True,
            timeout=GIT_TIMEOUT,
            check=False,
        )
    except OSError, subprocess.TimeoutExpired:
        return None
    return os.fsdecode(result.stdout) if result.returncode == 0 else None


def push_urls(directory: str) -> list[str]:
    """The push URLs of `origin` in `directory`; none when git fails."""
    return (git_read(directory, "remote", "get-url", "--push", "--all", "origin") or "").split()


def own_github(url: str) -> bool:
    """True when `url` is a GitHub repository of an own organisation."""
    found = GITHUB_ORIGIN.match(url)
    return found is not None and found.group(1).lower() in own_organisations()


def own_gitlab(url: str) -> bool:
    """True when `url` is a repository in a group of `own_gitlab_groups`, or in a subgroup of one."""
    found = HOST_ORIGIN.match(url)
    if found is None:
        return False
    host = found["web"] or found["ssh"] or found["scp"]
    name = f"{host}/{found['path']}".lower()
    return any(name.startswith(f"{group}/") for group in own_gitlab_groups())


def own_origin(directory: str) -> bool:
    """True when `origin` has push URLs and each is a GitHub repository of an own organisation."""
    urls = push_urls(directory)
    return bool(urls) and all(own_github(url) for url in urls)


def own_merge_origin(directory: str) -> bool:
    """True when `origin` has push URLs and each is a repository of an own organisation on GitHub or
    of an own GitLab group. Only a merge reads the groups: it is local, and `git reset` undoes it."""
    urls = push_urls(directory)
    return bool(urls) and all(own_github(url) or own_gitlab(url) for url in urls)


def current_branch(directory: str) -> str | None:
    """The current branch name of `directory`, or None on detached HEAD or git failure."""
    found = git_read(directory, "symbolic-ref", "--quiet", "HEAD")
    if found is None:
        return None
    ref = found.strip()
    if not ref.startswith("refs/heads/"):
        return None
    return ref.removeprefix("refs/heads/") or None


def known_defaults(directory: str) -> frozenset[str] | None:
    """`main`, `master` and the branch that `refs/remotes/origin/HEAD` of `directory` names, or
    None when `origin/HEAD` cannot be read."""
    found = git_read(directory, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
    if found is None:
        return None
    ref = found.strip()
    if not ref.startswith("refs/remotes/origin/"):
        return None
    branch = ref.removeprefix("refs/remotes/origin/")
    return DEFAULT_BRANCHES | {branch} if branch else None


def defaults_of(cwd: str | None) -> frozenset[str]:
    """`main`, `master` and the branch that `refs/remotes/origin/HEAD` of `cwd` names."""
    return DEFAULT_BRANCHES if cwd is None else (known_defaults(cwd) or DEFAULT_BRANCHES)


def own_non_default_branch(directory: str) -> bool:
    """True when `directory` has an own `origin` (`own_merge_origin`), a readable `origin/HEAD`,
    and a known current branch outside `main`, `master`, and `origin/HEAD`."""
    if not own_merge_origin(directory):
        return False
    branch = current_branch(directory)
    defaults = known_defaults(directory)
    return branch is not None and defaults is not None and branch not in defaults


def git_verdict(words: list[str], cwds: list[Cwd], cache: dict[str, bool]) -> Verdict | None:
    """The `ask` verdict for `git rm` or `git merge`, or None when permitted."""
    subcommand, arguments, elsewhere, directories = git_subcommand(words)
    if subcommand not in ("rm", "merge"):
        return None
    targets = [git_directory(here, directories) for here in cwds]
    local = not elsewhere and all(in_worktree(target) for target in targets)
    if has_git_selector():
        return Verdict("ask", INHERITED_SELECTOR)
    if subcommand == "rm" and (not local or git_rm_forced(arguments)):
        return Verdict("ask", "`git rm` outside a worktree, with --force, or aimed at another repository.")
    if subcommand == "merge" and not local and git_merge_asks(arguments):

        def allowed_target(target: Cwd) -> bool:
            if not isinstance(target, Place):
                return False
            if in_worktree(target):
                return True
            key = target.text()
            if key not in cache:
                cache[key] = own_non_default_branch(key)
            return cache[key]

        if elsewhere or not all(allowed_target(target) for target in targets):
            return Verdict("ask", "`git merge` outside a worktree, or aimed at another repository.")
    return None


def in_worktree(cwd: Cwd) -> bool:
    if isinstance(cwd, Missing):
        raise NeedsCwdError
    return cwd is not None and below(cwd, WORKTREES)


def _resolve_expanded(expanded: str, cwd: Cwd, *, logical: bool = False) -> Cwd:
    """Resolve an already-expanded directory target from `cwd` in `real` mode, preserving `Missing`."""
    if PurePosixPath(expanded).is_absolute():
        return dir_track.resolve_real(None, expanded, logical=logical)
    if cwd is None or isinstance(cwd, Missing):
        return cwd
    return dir_track.resolve_real(cwd, expanded, logical=logical)


def move_directory(target: str, cwd: Cwd, *, logical: bool = False) -> Cwd:
    """Resolve one directory target from `cwd` in `real` mode, preserving `Missing`."""
    expanded = expand(target)
    return None if expanded is None else _resolve_expanded(expanded, cwd, logical=logical)


def change_directory(words: list[str], cwd: Cwd) -> Cwd:
    """The working directory after `cd`: None when it cannot be known, MISSING when it is relative
    to the call's missing working directory."""
    move = dir_track.cd_move(words)
    if move.target is None:
        return None
    return move_directory(move.target, cwd, logical=move.logical)


def moved_to(simple: Simple, cwds: list[Cwd], *, sure: bool) -> list[Cwd]:
    """The directories in which the commands after the `cd` `simple` can run, from the
    directories `cwds` before it, the one in which every `cd` succeeded first. A `sure` move
    (`shell.flow`) leaves only the new directories; one that can fail, or that one shell runs
    as its own and another in a child (`shell.Runs`), leaves either; one that a child runs leaves
    the directories as they were."""
    if simple.runs == "child":
        return cwds
    moved = [change_directory(simple.words, cwd) for cwd in cwds]
    sure = sure and not dir_track.cd_move(simple.words).dialect_flag
    return distinct(moved if sure else [*moved, *cwds])


def moved_by(simple: Simple, cwds: list[Cwd], stack: list[list[Cwd]], *, sure: bool) -> list[Cwd]:
    """Track the working directory and the known top of the saved directory stack."""
    if simple.runs == "child":
        return cwds
    head = program(simple.words[0])
    if head == "cd":
        return moved_to(simple, cwds, sure=sure)

    move = dir_track.pushd_move(simple.words) if head == "pushd" else dir_track.popd_move(simple.words)
    result: list[Cwd]
    if move.kind == "drop":
        # Bash removes a saved entry; zsh can leave the stack alone. Neither changes cwd.
        stack.clear()
        result = cwds
    elif move.kind in ("pop", "swap"):
        moved: list[Cwd] = stack.pop() if stack else [None]
        if not sure:
            stack.clear()
            result = distinct([*moved, *cwds])
        else:
            if move.kind == "swap":
                stack.append(cwds)
            result = moved
    elif (
        move.kind == "push"
        and move.target is not None
        and (target := expand(move.target))
        and not GLOB.intersection(target)
    ):
        if sure:
            stack.append(cwds)
        else:
            stack.clear()
        moved = [_resolve_expanded(target, cwd) for cwd in cwds]
        result = distinct(moved if sure else [*moved, *cwds])
    else:
        # Indexed forms, expansions and options can change both cwd and the stack.
        stack.clear()
        result = [None]
    return result


def distinct(cwds: list[Cwd]) -> list[Cwd]:
    """Each directory of `cwds` once, in order. Past DIRECTORIES, the first one and a directory
    that the check cannot know stand for the others."""
    kept: list[Cwd] = []
    for cwd in cwds:
        if not any(same_cwd(cwd, other) for other in kept):
            kept.append(cwd)
    return kept if len(kept) <= DIRECTORIES else [kept[0], None]


def same_cwd(one: Cwd, other: Cwd) -> bool:
    """True when both are one directory, or both the same unknown or missing one. The memo of
    `paths.py` gives one `Place` for a walk, so most equal directories are one object, and
    `Place.same` reads the names of two others from the last one up."""
    if one is other:
        return True
    if isinstance(one, Place) and isinstance(other, Place):
        return one.same(other)
    return one is other


def removal(words: list[str], operands: list[str], cwds: list[Cwd], *, may_change: bool) -> Verdict | None:
    """The verdict on the recursive `rm` `words` with `operands`, each read in each directory of
    `cwds`: deny for an operand outside the zones (`guarded`), ask for a relative operand in a
    directory that the check cannot know, a glob whose scope is uncertain, or a zone path that an
    earlier command may change, or None."""
    ask = None
    for operand, here in ((operand, here) for operand in operands for here in cwds):
        expanded = expand(operand)
        if expanded is not None and not expanded.startswith("/") and isinstance(here, Missing):
            raise NeedsCwdError
        if uncertain_glob(operand, expanded):
            ask = ask or Verdict("ask", UNKNOWN_GLOB.format(operand=operand))
            continue
        path = None if expanded is None else resolve_path(expanded, here)
        if path is not None:
            if in_zone(path):
                if ask is None and may_change:
                    ask = Verdict("ask", CHANGED_PATH.format(segment=" ".join(words)))
            elif guarded(path):
                return Verdict(
                    "deny", MESSAGE.format(segment=" ".join(words), operand=operand, path=path.text())
                )
        elif ask is None and expanded is not None:
            ask = Verdict("ask", UNKNOWN_DIRECTORY.format(segment=" ".join(words)))
    return ask


def note(reached: list[Cwd] | None, cwds: list[Cwd]) -> None:
    """Add the directories `cwds` to `reached`, kept to DIRECTORIES as `distinct` keeps them; with
    no `reached`, a command with no body to read in them (`judged`), do nothing."""
    if reached is not None:
        reached[:] = distinct([*reached, *cwds])


def command_may_change(simple: Simple, depth: int = DEPTH) -> bool:
    """Whether `simple` or a command substitution inside its words can create or replace a path."""
    words = simple.words
    if words[0] not in NO_REPLACEMENT and not simple.then.startswith("()") and words != ["git", "status"]:
        return True
    for word in words:
        if SUBSTITUTION.search(word) is None:
            continue
        if depth <= 0:
            return True
        bodies = substitution_bodies(word)
        if not bodies:
            return True
        for body in bodies:
            cut = cut_heredocs(body)
            read = None if cut is None else cached_readings(cut, nested=True)
            if read is None or read.limited:
                return True
            if any(
                command_may_change(inner, depth - 1)
                for inner_tokens in read.tokens
                for inner in builtin_commands(inner_tokens)
            ):
                return True
    return False


def rejoin(cwds: list[Cwd], returning: list[list[Cwd]], stack: list[list[Cwd]], *, loop: bool) -> list[Cwd]:
    """Restore possible directories at a scope boundary and widen at a changing loop boundary."""
    if loop:
        returning.append([None])
    for before in returning:
        stack.clear()
        cwds = distinct([*cwds, *before])
    return cwds


MOVES = frozenset({"cd", "pushd", "popd"})


def loop_boundaries(simples: list[Simple]) -> set[int]:
    """Where a loop can reenter or leave with an unknown directory or directory stack.

    Count moves once for all enclosing loops. A loop with any possible move can run it again,
    can skip it, or can leave early. Its condition and body both take the widened state.
    A frame with no start just balances an ordinary brace group.
    """
    frames: list[tuple[int | None, int, str]] = []
    boundaries: set[int] = set()
    moves = 0
    for index, simple in enumerate(simples):
        for word in simple.lead:
            if word in ("while", "until"):
                frames.append((index, moves, "condition"))
            elif word in ("do", "{"):
                end = "done" if word == "do" else "}"
                opening = ("header", "condition") if word == "do" else ("header",)
                if frames and frames[-1][2] in opening:
                    start, before, _ = frames.pop()
                    frames.append((start, before, end))
                else:
                    frames.append((index if word == "do" else None, moves, end))
            elif frames and word == frames[-1][2]:
                start, before, _ = frames.pop()
                if start is not None and before != moves:
                    boundaries.update((start, index))
        if simple.words[0] in ("for", "select"):
            frames.append((index, moves, "header"))
        if simple.runs != "child" and program(simple.words[0]) in MOVES:
            moves += 1
    # A final closing word has no next simple command to carry it.
    boundaries.update(start for start, before, _ in frames if start is not None and before != moves)
    return boundaries


def decide(tokens: Tokens, cwd: Cwd, reached: list[Cwd] | None, cache: dict[str, bool]) -> Verdict:
    """The verdict on one reading of the command, with each directory where a part of it can run
    added to `reached` (note): each simple command from its command word on (`shell.commands`), so
    also an `rm` behind `sudo`, `env` or `then`, or spelled `RM`. A `cd` moves the directory as
    `moved_to` reads it, and each command after it is read in each directory where it can run:
    after a sure move (`shell.flow`), the directories before it come back where its scope ends.
    `moved_by` tracks the directory stack. A recursive `rm` of a relative operand in an unknown
    directory asks, as does one whose operands would take more than EXTRA resolutions besides
    one per operand: it is then read only where every `cd` succeeded."""
    cwds: list[Cwd] = [cwd]
    stack: list[list[Cwd]] = []
    unknown, extra = None, 0
    simples = builtin_commands(tokens)
    plan = flow(simples, track_popd=True)
    boundaries = loop_boundaries(simples)
    returning: dict[int, list[list[Cwd]]] = {}
    may_change = False
    depth = 0
    for index, simple in enumerate(simples):
        if simple.depth != depth:
            stack.clear()
            depth = simple.depth
        cwds = rejoin(cwds, returning.pop(index, []), stack, loop=index in boundaries)
        note(reached, cwds)
        words = simple.words
        head = program(words[0])
        # An earlier program or command substitution may replace an ancestor, even one that exists
        # at preflight. Keep the flag through directory changes: those resolve against the same
        # snapshot.
        changed_before = may_change or (
            any(SUBSTITUTION.search(word) is not None for word in words) and command_may_change(simple)
        )
        may_change = may_change or command_may_change(simple)
        end = plan.ends[index]
        if end is not None:
            returning.setdefault(end, []).append(cwds)
        if head in MOVES:
            cwds = moved_by(simple, cwds, stack, sure=plan.sure[index])
        elif head == "time" and any(program(word) in ("rm", "merge") for word in words[1:]):
            # The shell reader keeps time as the head when it cannot read its options.
            unknown = unknown or Verdict("ask", UNREADABLE)
        elif head == "rm":
            recursive, operands = rm_arguments(words)
            if not recursive:
                continue
            extra += (len(cwds) - 1) * len(operands)
            found = removal(words, operands, cwds if extra <= EXTRA else cwds[:1], may_change=changed_before)
            if found is not None and found.decision == "deny":
                return found
            found = Verdict("ask", TOO_MANY.format(segment=" ".join(words))) if extra > EXTRA else found
            unknown = unknown or found
        elif head == "git":
            unknown = unknown or git_verdict(words, cwds, cache)
    note(reached, cwds)
    return unknown or PASS


def mentions(command: str) -> bool:
    """Whether `command` names `rm` or `merge` in any spelling that the shell joins (`joined`)."""
    keywords = joined(command).lower()
    return "rm" in keywords or "merge" in keywords


def bodies_of(command: str, depth: int, budget: list[int]) -> list[str]:
    """The body of each command substitution of `command` (`path_list.substitution_bodies`), and of
    each in the script of a `sh -c`, `eval` or `trap` of its readings (`path_list.inner_texts`)
    that `mentions` a removal, read the same way from the script's own text to `depth` levels, each
    once. A reading that splices a script loses its quotes, so a substitution inside double quotes
    in it stays inside its word, and only the text of the script shows it; the readings here splice
    nothing, since this recursion reads each level of script once. Each script costs its length and
    BODY_COST from `budget`; past it, the rest is not read, and `judged` asks."""
    found = substitution_bodies(command)
    own = set(found)
    if depth > 0:
        for text in inner_texts(command, readings(cut_heredocs(command) or command) or []):
            if text in own or not mentions(text):
                continue
            budget[0] -= len(text) + BODY_COST
            if budget[0] < 0:
                break
            found.extend(bodies_of(text, depth - 1, budget))
    return list(dict.fromkeys(found))


def judged(command: str, cwds: list[Cwd], depth: int, budget: list[int], cache: dict[str, bool]) -> Verdict:
    """The verdict on `command` run in each directory of `cwds`: each of its readings (decide), and
    the body of each command substitution that the shell runs, also one inside double quotes, in
    a heredoc whose delimiter holds no quote or in a script (bodies_of), read the same way
    in each directory where a part of the command can run, to `depth` levels. The check cannot tell
    where in the command a substitution stands, so it reads the body in every such directory. Each
    body that `mentions` a removal costs its length and BODY_COST once for each such directory from
    `budget`, the BODY_BYTES of the call, as each script that bodies_of reads costs it once; past
    it, the check asks (TOO_MANY_BODIES)."""
    cut = cut_heredocs(command)
    read = cached_readings(command if cut is None else cut, nested=True)
    # The outer text cannot rule out a removal in a script we did not read.
    limit = Verdict("ask", SCRIPT_LIMIT) if read is not None and read.limited else PASS
    if not mentions(command):
        return limit
    if read is None:
        return Verdict("ask", UNREADABLE)
    bodies = [body for body in bodies_of(command, DEPTH, budget) if mentions(body)] if depth > 0 else []
    over = budget[0] < 0
    reached: list[Cwd] | None = list(cwds) if bodies and not over else None
    verdicts = [decide(tokens, cwd, reached, cache) for tokens in read.tokens for cwd in cwds]
    if cut is None:
        verdicts.append(Verdict("ask", UNREADABLE))
    verdicts.append(limit)
    if over:
        verdicts.append(Verdict("ask", TOO_MANY_BODIES))
    elif reached is not None:
        places = distinct(reached)
        for body in bodies:
            budget[0] -= (len(body) + BODY_COST) * len(places)
            if budget[0] < 0:
                verdicts.append(Verdict("ask", TOO_MANY_BODIES))
                break
            verdicts.append(judged(body, places, depth - 1, budget, cache))
    return strongest(verdicts)


def check(call: Call) -> Verdict:
    """Deny a recursive `rm` outside the zones; ask for a `git rm` outside a worktree or a
    `git merge` outside a worktree and off a non-default own-organisation branch."""
    cwd: Cwd = MISSING if call.cwd is None else place(call.cwd, "real")
    try:
        return judged(call.command, [cwd], DEPTH, [BODY_BYTES], {})
    except NeedsCwdError:
        return needs_cwd("rm", call.command)
