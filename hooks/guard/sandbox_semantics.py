"""Refuse a command whose shape makes the sandbox answer something other than the truth.

`sandbox.excludedCommands` exempts a command only when every part of it is led by `git`, `gh`,
`glab` or `ps`, and nothing is redirected to or from a file. A `2>&1` is not a file redirection. A
`cd` to the working directory is dropped before the match. Any other command runs sandboxed, where
`gh` and `glab` cannot read their tokens and `git` cannot write `.git`. The check denies five
shapes that fail silently or misleadingly:

  * a `gh`, `glab` or `git` write nested below the top level, inside `$( … )`, backticks or a
    loop body;
  * a top-level `gh`, `glab` or `git` write in a command that is not exempt, and a `gh` or `glab`
    command that holds a backtick or a `$(`, even inside single quotes;
  * a `$?` in a command that runs sandboxed;
  * a path argument to `git init`, `git clone`, `git worktree add`, `git worktree move` or
    `git bundle create` that starts with `/`, `\\`, `~` or `$`, is a drive letter, or holds `..`;
  * a `git init` or `git clone` whose working directory is inside an existing working tree.

The `cd` to the working directory and the working tree of a `git init` or `git clone` need the
call's working directory. When the call names none, every `cd` stays a part of the command, and a
`git init` or `git clone` is denied.

`work_tree_check` runs the fifth shape alone, for a frontend whose sandbox is not Claude Code's.
"""

import os
import re
from pathlib import Path

from .contract import PASS, Call, Verdict, needs_cwd, strongest
from .dir_track import cd_move, cd_target, parse_popd, parse_pushd
from .git_parse import GLOBAL_VALUE, skip_global_options
from .paths import Mode, Place, place, work_tree
from .shell import (
    REDIRECTION,
    SEGMENT,
    SEPARATORS,
    Flow,
    Simple,
    Tokens,
    builtin_commands,
    flow,
    joined,
    program,
    readings,
    words,
)

# `$( … )` and `` ` … ` ``. Neither nests here: a substitution inside a substitution is read as
# the outer one, which is enough to find the command word.
SUBSTITUTION = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")

# The body of a `for`/`while`/`until` loop, and the condition of a `while`/`until` one.
LOOP_BODY = re.compile(r"\bdo\b(.*?)\bdone\b", re.DOTALL)
LOOP_CONDITION = re.compile(r"\b(?:while|until)\b(.*?)\bdo\b", re.DOTALL)
LOOP_HEAD = re.compile(r"\b(for|while|until)\b")
DO = re.compile(r"\bdo\b")
DONE = re.compile(r"\bdone\b")

# The commands `sandbox.excludedCommands` lifts, and only when every part is one of them.
EXCLUDED = frozenset({"git", "gh", "glab", "ps"})
# The directories in which `in_work_tree` follows a command; a `cd` that can fail doubles them.
DIRECTORIES = 4

# `git` subcommands that need to write `.git` or reach the network. `$(git rev-parse HEAD)` and
# `$(git branch --show-current)` work sandboxed, so the read-only ones are left out.
GIT_WRITES = frozenset(
    {
        "add",
        "commit",
        "push",
        "merge",
        "rebase",
        "cherry-pick",
        "revert",
        "am",
        "apply",
        "reset",
        "stash",
        "clone",
        "init",
        "fetch",
        "pull",
        "update-ref",
        "gc",
        "prune",
        "restore",
        "mv",
        "rm",
        "checkout",
        "switch",
    }
)

# Re-exported alias for callers that inspect `sandbox_semantics.TAKES_VALUE`.
TAKES_VALUE = GLOBAL_VALUE

# The `git` commands whose path arguments Claude Code screens, as (subcommand, action).
PATH_SCREENED = frozenset(
    {("init", None), ("clone", None), ("worktree", "add"), ("worktree", "move"), ("bundle", "create")}
)
DRIVE = re.compile(r"^[A-Za-z]:")
VARIABLE = re.compile(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))")

HOME = str(Path.home())

NESTED_MESSAGE = """Refused: {found}

`{head}` is nested below the top level, inside {where}. `sandbox.excludedCommands` lifts
the sandbox for a **top-level** segment only. Nested, this runs sandboxed: it cannot
read its token and cannot write `.git`, and the failure reads as a negative result
rather than as an error.

Give it a Bash call of its own, with `{head}` as the whole command:

    {head} …

Reach the repository first with `cd <repository>` as a separate Bash call. A `cd … &&` in
front puts the command back in the sandbox too.

To wait on a remote state, background the command that answers the question, so the
completion notification carries the verdict. Never put `gh` inside an `until` loop.
"""

EXPOSED_MESSAGE = """Refused: {found}

This command runs sandboxed, because {reason}. `sandbox.excludedCommands` exempts a
command only when **every** part is led by `git`, `gh`, `glab` or `ps` and nothing is
redirected to or from a file; `2>&1` is fine. Sandboxed, `{head}` cannot read its
token (`gh` stops with `gh auth login`) and cannot write `.git`.

Give it a Bash call of its own, with `{head}` as the whole command:

    {head} …

Reach the repository first with `cd <repository>` as a separate Bash call. To keep the
output, let it print and save it with the Write tool; do not pipe or redirect it.
"""

# The harness reads a backtick or a `$(` in a `gh` command as a command substitution even inside
# single quotes, so it runs the whole command sandboxed. The reading here is quote-aware and would
# call the command exempt, so both are checked on the raw text.
SUBSTITUTED = "it holds a backtick or a `$(`"

BACKTICK_MESSAGE = """Refused: {found}

This command holds a backtick or a `$(`. The harness reads either as a command substitution,
even inside single quotes, so it runs the command sandboxed. Sandboxed, `{head}` cannot
read its token (`gh` stops with `gh auth login`). Markdown inline code in a `--body`
or a `--title`, and `--body "$(cat <<'EOF' …)"`, are the usual sources.

Write the text to a file with the Write tool, and pass the file by its absolute path:

    gh pr comment <n> -R <owner>/<repo> --body-file /absolute/path/body.md

Spell the path out. `$TMPDIR` names a different directory outside the sandbox, so
`--body-file "$TMPDIR/…"` finds no file.
"""

PATH_MESSAGE = """Refused: {found} {argument}

`{found}` loses the `sandbox.excludedCommands` exemption when an argument that is not a
flag starts with `/`, `\\`, `~` or `$`, is a drive letter, or holds a `..` segment. It then
runs sandboxed and fails with `.git: Operation not permitted`. Every other spelling of the
same path fails the same way.

Reach the parent directory with `cd <parent>` as a Bash call of its own, then give a
relative name:

    git init <name>
    git clone <url> <name>

For a worktree, call `EnterWorktree`; the `WorktreeCreate` hook makes it in
`~/Research/.worktrees/`.
"""

WORK_TREE_MESSAGE = """Refused: {found} in {cwd}

This directory is inside the work tree {root}, so the command leaves a repository in a work
tree. Under Claude Code, a `cd` outside the agent's working directories is reset before the
next call, so the command runs in the agent's root, which is often not the directory you meant.

A probe needs no repository. Compare two copies with `git diff --no-index <a> <b>`, and read
a worktree with `cd <worktree> && git <read> …` in one call.

To make a repository, `cd` in a call of its own into a directory that is no work tree, such
as `~/Research/.scratch/<name>`, and give a relative name there:

    git init <name>
    git clone <url> <name>
"""

DOLLAR_MESSAGE = """Refused: {segment}

`$?` in a sandboxed command refuses the whole call before it runs, and the refusal reads
as a permission problem. Only a command whose every part is led by `git`, `gh`, `glab`
or `ps`, with no file redirection, escapes the sandbox; this one does not.

Let the command's own exit status stand. The Bash result already carries it: a non-zero
status arrives as `Exit code N` on the first line, and no such line means 0. So
`fatou lint src/Foo.jl` alone answers, with no `echo`.

A background task's notification reports the wrapper's exit code, not the job's, so log
the status without `$?`:

    julia script.jl > run.log 2>&1 && echo EXIT=0 >> run.log || echo EXIT=nonzero >> run.log
"""

type Head = tuple[str | None, list[str]]


class NeedsCwdError(Exception):
    """A shape that only the call's missing working directory decides."""


def substituted(command: str) -> bool:
    """True when the raw text holds what Claude Code reads as a command substitution."""
    return "`" in command or "$(" in command


def expanded(word: str) -> str:
    """The word with its variables of the environment and a leading `~` expanded, as far as they
    are known; an unknown variable stays as it is."""

    def value(match: re.Match[str]) -> str:
        return os.environ.get(match.group(1) or match.group(2), match.group(0))

    word = VARIABLE.sub(value, word)
    return HOME + word[1:] if word == "~" or word.startswith("~/") else word


def part_head(tokens: list[str]) -> Head:
    """The leading program of a part, and its arguments."""
    at = 0
    while at < len(tokens) and "=" in tokens[at] and not tokens[at].startswith("-"):
        at += 1  # a leading VAR=value assignment
    if at == len(tokens):
        return None, []
    return tokens[at].rsplit("/", 1)[-1], tokens[at + 1 :]


def head_word(text: str) -> Head:
    """The leading command word of a fragment and its arguments, or (None, [])."""
    found = words(text)
    return (None, []) if found is None else part_head(found)


def git_subcommand_at(arguments: list[str]) -> tuple[str, int] | None:
    """(subcommand, index) of a `git` invocation, or None."""
    at = skip_global_options(arguments, 0)
    return (arguments[at], at) if at < len(arguments) else None


def git_subcommand(arguments: list[str]) -> str | None:
    """The subcommand of a `git` invocation, or None."""
    found = git_subcommand_at(arguments)
    return None if found is None else found[0]


def path_screened(heads: list[Head]) -> tuple[str, str] | None:
    """(command, argument) for a `git` path argument that withdraws the exemption."""
    for head, arguments in heads:
        if head != "git":
            continue
        found_sub = git_subcommand_at(arguments)
        if found_sub is None:
            continue
        sub, sub_index = found_sub
        rest = arguments[sub_index + 1 :]
        action_at = next(
            ((index, token) for index, token in enumerate(rest) if not token.startswith("-")), None
        )
        action = None if action_at is None else action_at[1]
        if (sub, None) in PATH_SCREENED:
            found = "git " + sub
        elif (sub, action) in PATH_SCREENED and action_at is not None:
            found = f"git {sub} {action}"
            rest = rest[action_at[0] + 1 :]
        else:
            continue
        if "--bare" in rest or "--mirror" in rest:
            continue  # no `.git` directory, so the sandbox lets it write
        for token in rest:
            if token.startswith("-"):
                continue
            if token[:1] in "/\\~$" or DRIVE.match(token) or ".." in re.split(r"[/\\]", token):
                return found, token
    return None


def moved(cwds: list[Place | None], target: str, *, either: bool, mode: Mode = "real") -> list[Place | None]:
    """The directories after a `cd` or `pushd` to `target` from each of `cwds`; with `either`,
    also `cwds` themselves (`distinct`). A `-L` (`plain`) move that lands on a symlink fails closed
    as None rather than collapsing to the physical path."""
    dest = expanded(target)
    found: list[Place | None] = []
    for cwd in cwds:
        if cwd is None:
            found.append(None)
        else:
            landed = cwd.go(dest, mode)
            if mode == "plain":
                real = place(landed.text(), "real")
                found.append(real if landed.same(real) else None)
            else:
                found.append(landed)
    return distinct([*found, *cwds] if either else found)


def _unknown_stack(cwds: list[Place | None], stack: list[list[Place | None]]) -> list[Place | None]:
    """Preserve saved stack destinations (or `[None]` when empty) on an indexed `popd`/`pushd`."""
    saved = [here for frame in reversed(stack) for here in frame]
    stack.clear()
    return distinct([*saved, *cwds]) if saved else [None]


def _moved_by_popd(
    arguments: list[str], cwds: list[Place | None], stack: list[list[Place | None]]
) -> list[Place | None]:
    """The directories after `popd` with `arguments`, updating `stack`."""
    popd_action = parse_popd(arguments)
    if popd_action == "pop":
        return stack.pop() if stack else cwds
    if popd_action == "drop":
        stack.clear()
        return cwds
    return _unknown_stack(cwds, stack)


def _moved_by_pushd(
    arguments: list[str], cwds: list[Place | None], stack: list[list[Place | None]], *, either: bool
) -> list[Place | None]:
    """The directories after `pushd` with `arguments`, updating `stack`."""
    pushd_action, target = parse_pushd(arguments)
    if pushd_action == "swap":
        unknown: list[Place | None] = [None]
        top = stack.pop() if stack else unknown
        stack.append(cwds)
        return distinct([*top, *cwds]) if either else top
    if pushd_action == "push" and target is not None:
        stack.append(cwds)
        return moved(cwds, target, either=either)
    return _unknown_stack(cwds, stack)


def moved_by(
    head: str,
    arguments: list[str],
    cwds: list[Place | None],
    stack: list[list[Place | None]],
    *,
    either: bool,
) -> list[Place | None]:
    """The directories after the `cd`, `pushd` or `popd` `head` with `arguments` from `cwds`
    (`moved`), with the stack of `pushd` in `stack`. A `pushd` with no operand swaps the top two
    directories of the stack, which cannot be known with no `pushd` before it in the command; a
    `popd` returns to the top one, or leaves the directories as they are; `popd -n` drops a saved
    entry without changing directories; indexed forms (`popd +0`, `pushd +1`) keep all saved
    directories (or unknown when empty) so work-tree checks fail closed. A `cd` with no operand
    or an unknown target leaves them as they are too."""
    if head == "popd":
        return _moved_by_popd(arguments, cwds, stack)
    if head == "pushd":
        return _moved_by_pushd(arguments, cwds, stack, either=either)
    target, move_mode = cd_move([head, *arguments])
    if target is None or (target == "~" and (not arguments or arguments[-1] != "~")):
        return cwds
    return moved(cwds, target, either=either, mode=move_mode or "real")


def distinct(cwds: list[Place | None]) -> list[Place | None]:
    """Each directory of `cwds` once, at most DIRECTORIES, the first ones kept; a moved directory
    comes first, so the directory in which each `cd` succeeded is always kept."""
    kept: list[Place | None] = []
    for cwd in cwds:
        if not any(cwd is other or (cwd and other and cwd.same(other)) for other in kept):
            kept.append(cwd)
    return kept[:DIRECTORIES]


def in_work_tree(
    heads: list[Head], cwd: Place | None, plan: Flow | None = None
) -> tuple[str, str, str] | None:
    """(command, root, directory) for a `git init` or `git clone` that lands in a work tree, or
    None. The target is the last argument that is not a flag, resolved against the working
    directory after each `cd` or `pushd` before it; without one it is that working directory. With
    a `plan` (`shell.flow`), a `cd` that is not sure there can leave the directory as it was, so
    the target is read in both, and after a sure one the directories before it come back where its
    scope ends; without one, each `cd` is sure. A `popd` returns to the directories before its
    `pushd`; one with no `pushd` before it in the command leaves them as they are. A clone's URL,
    read as the target, lies below the working directory too, so the verdict is the working
    directory's."""
    cwds: list[Place | None] = [cwd]
    stack: list[list[Place | None]] = []
    returning: dict[int, list[list[Place | None]]] = {}
    for index, (head, arguments) in enumerate(heads):
        for before in returning.pop(index, []):
            cwds = distinct([*cwds, *before])
        end = None if plan is None else plan.ends[index]
        if end is not None:
            returning.setdefault(end, []).append(cwds)
        if head in ("cd", "pushd", "popd"):
            cwds = moved_by(head, arguments, cwds, stack, either=plan is not None and not plan.sure[index])
            continue
        if head != "git":
            continue
        found_sub = git_subcommand_at(arguments)
        if found_sub is None or found_sub[0] not in ("init", "clone"):
            continue
        sub, sub_index = found_sub
        rest = arguments[sub_index + 1 :]
        operands = [token for token in rest if not token.startswith("-")]
        target = expanded(operands[-1]) if operands else "."
        for here in cwds:
            if here is None:
                raise NeedsCwdError
            root = work_tree(here.go(target, "real"), "link")
            if root is not None:
                return "git " + sub, root.text(), here.text()
    return None


def offending(fragment: str) -> str | None:
    """The command word if this fragment holds a nested call that will fail."""
    for raw in SEGMENT.split(fragment):
        segment = raw.strip().lstrip("(").strip()
        if not segment:
            continue
        head, arguments = head_word(segment)
        if head in ("gh", "glab"):
            return head
        sub = git_subcommand(arguments)
        if head == "git" and sub in GIT_WRITES:
            return "git " + sub
    return None


def last_end(word: re.Pattern[str], text: str) -> int:
    """The index after the last match of `word` in `text`, or 0."""
    return max((match.end() for match in word.finditer(text)), default=0)


def nested(command: str) -> tuple[str, str] | None:
    """(command word, where) for the first nested call that will fail, or None."""
    for match in SUBSTITUTION.finditer(command):
        inner = match.group(1) if match.group(1) is not None else match.group(2)
        found = offending(inner)
        if found:
            return found, "a command substitution"
    if LOOP_HEAD.search(command):
        # Each search ends at the last word that can close a match, so that no lazy scan runs from
        # every opening word to the end of a text with no closing word after it.
        for match in LOOP_BODY.finditer(command, 0, last_end(DONE, command)):
            found = offending(match.group(1))
            if found:
                return found, "a loop body"
        for match in LOOP_CONDITION.finditer(command, 0, last_end(DO, command)):
            found = offending(match.group(1).lstrip("! "))
            if found:
                return found, "a loop condition"
    return None


def parts(tokens: Tokens) -> tuple[list[list[str]], bool]:
    """The top-level parts as word lists, and whether a file is redirected."""
    result: list[list[str]] = []
    current: list[str] = []
    redirected = False
    skip = False
    for index, (kind, token) in enumerate(tokens):
        if kind == "word":
            if skip:
                skip = False
            else:
                current.append(token)
            continue
        skip = False
        bare = token.replace("(", "").replace(")", "")
        if "<" in bare or ">" in bare:
            target = (
                tokens[index + 1][1] if index + 1 < len(tokens) and tokens[index + 1][0] == "word" else ""
            )
            if not (bare in (">&", "<&") and (target.isdigit() or target == "-")):
                redirected = True
            if REDIRECTION.fullmatch(token) is not None:
                skip = True
        elif bare and set(bare) <= SEPARATORS and current:
            result.append(current)
            current = []
    if current:
        result.append(current)
    return result, redirected


def into_cwd(head: str | None, arguments: list[str], cwd: Place | None) -> bool:
    """True for a `cd` to the working directory, which Claude Code drops before matching. Without
    a working directory no `cd` is known to go there, and each stays a part of the command; a part
    only makes a command run sandboxed, so this reading denies whatever a working directory would."""
    if head != "cd" or len(arguments) != 1 or cwd is None:
        return False
    target = cd_target([head, *arguments])
    return target is not None and cwd.go(expanded(target), "real").same(cwd)


def top_level(tokens: Tokens, cwd: Place | None) -> tuple[list[Head], str | None]:
    """The parts' (program, arguments), and why the command runs sandboxed or None."""
    split, redirected = parts(tokens)
    heads: list[Head] = [
        (head, arguments)
        for head, arguments in (part_head(words) for words in split)
        if head and not into_cwd(head, arguments, cwd)
    ]
    others = [head for head, _ in heads if head not in EXCLUDED]
    if redirected:
        return heads, "it redirects a file"
    if others:
        return heads, f"`{others[0]}` leads another part of it"
    return heads, None


def exposed(command: str, classified: tuple[list[Head], str | None] | None) -> tuple[str, str] | None:
    """(command word, reason) for a top-level call the sandbox will catch, or None."""
    if classified is None:
        # Text that does not parse passes, except for a substitution behind a leading `gh` or
        # `glab`: Claude Code sandboxes that whatever the rest of the text holds.
        first = command.split(None, 1)
        heads: list[Head] = [(first[0], [])] if first else []
        reason = None
    else:
        heads, reason = classified
    if reason is None:
        # Only `gh` and `glab`: a `git commit -m "$(cat <<'EOF' …)"` and a heredoc message holding
        # backticks both committed, where `gh` in the same shapes failed.
        found = next((head for head, _ in heads if head in ("gh", "glab")), None)
        return (found, SUBSTITUTED) if found is not None and substituted(command) else None
    for head, arguments in heads:
        if head in ("gh", "glab"):
            return head, reason
        sub = git_subcommand(arguments)
        if head == "git" and sub in GIT_WRITES:
            return "git " + sub, reason
    return None


def decide(command: str, tokens: Tokens | None, cwd: Place | None) -> Verdict:
    """The verdict on one reading of the command; `tokens` None for a text that does not read."""
    if any(name in command for name in ("gh", "glab", "git")):
        found = nested(command)
        if found:
            head, where = found
            return Verdict("deny", NESTED_MESSAGE.format(found=head, head=head, where=where))
        classified = None if tokens is None else top_level(tokens, cwd)
        found = exposed(command, classified)
        if found:
            head, reason = found
            message = BACKTICK_MESSAGE if reason == SUBSTITUTED else EXPOSED_MESSAGE
            return Verdict("deny", message.format(found=head, head=head.split()[0], reason=reason))
        screened = path_screened(classified[0]) if classified else None
        if screened:
            return Verdict("deny", PATH_MESSAGE.format(found=screened[0], argument=screened[1]))
        landed = in_work_tree(classified[0], cwd) if classified else None
        if landed:
            return Verdict("deny", WORK_TREE_MESSAGE.format(found=landed[0], cwd=landed[2], root=landed[1]))
    if "$?" in command and tokens is not None and top_level(tokens, cwd)[1] is not None:
        return Verdict("deny", DOLLAR_MESSAGE.format(segment=command.strip()))
    return PASS


def head_of(simple: Simple) -> str:
    """The program of the simple command `simple` (`shell.program`), with `/usr/bin/cd` for a `cd`
    or `pushd` that a child runs (`shell.Runs`), such as `CD` or `env cd`: it leaves the shell's
    directory as it was."""
    head = program(simple.words[0])
    return "/usr/bin/cd" if head in ("cd", "pushd", "popd") and simple.runs == "child" else head


def work_tree_check(call: Call) -> Verdict:
    """Deny a `git init` or `git clone` that lands in a work tree, the fifth shape alone: for a
    frontend whose sandbox is not Claude Code's, where the other shapes describe nothing. There no
    `excludedCommands` match decides how `git` runs, so the check reads each simple command as the
    shell runs it (`shell.commands`): also `env git init`, `GIT init` and a `git init` in `$( … )`.
    A `cd` that a child runs leaves the directory as it was (`head_of`); one that is no sure move
    (`shell.flow`) leaves either directory, and a sure one only up to the end of its scope. A
    command that does not read passes."""
    command = call.command
    read = readings(command) if "git" in joined(command).lower() else None
    if read is None:
        return PASS
    cwd = None if call.cwd is None else place(call.cwd, "real")
    try:
        for tokens in read:
            simples = builtin_commands(tokens)
            heads: list[Head] = [(head_of(simple), simple.words[1:]) for simple in simples]
            landed = in_work_tree(heads, cwd, flow(simples))
            if landed:
                return Verdict(
                    "deny", WORK_TREE_MESSAGE.format(found=landed[0], cwd=landed[2], root=landed[1])
                )
    except NeedsCwdError:
        return needs_cwd("sandbox", command)
    return PASS


def check(call: Call) -> Verdict:
    """Deny a command whose shape the sandbox misreports."""
    command = call.command
    keywords = joined(command)
    if not (any(name in keywords for name in ("gh", "glab", "git")) or "$?" in command):
        return PASS
    read = readings(command)
    cwd = None if call.cwd is None else place(call.cwd, "real")
    try:
        return strongest(decide(command, tokens, cwd) for tokens in (read if read is not None else [None]))
    except NeedsCwdError:
        return needs_cwd("sandbox", command)
