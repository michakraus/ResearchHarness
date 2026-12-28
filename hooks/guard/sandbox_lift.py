"""Lift a shell command out of the frontend's sandbox only where Claude Code's sandbox would lift it.

The check gives `sandbox: lift` to a shell call when `top_level` of `sandbox_semantics`, Claude
Code's rule for `sandbox.excludedCommands`, finds no reason to keep it inside (every part led by
`git`, `gh`, `glab` or `ps`, and no file redirected), in every reading of `shell.readings`, and
none of the screens below applies; else `keep`. Its decision is always `pass`: it grants no call,
and the table of a frontend with a sandbox of its own reads its `sandbox` alone.

The first screen lifts only text whose reading is certain in sh, bash and zsh: the whole line
matches the closed grammar PLAIN, else it stays inside. The three shells split such a line into
the same commands, though a word can still expand in one of them alone, as zsh's `=ls` does. So no
quote, expansion or glob that the rule reads in another way than a shell can hide a program from
the rule, except a word in front of the program: zsh runs `ls` for `=ls git status`, where the rule
reads `git`, and the screen of an assignment below keeps that line inside. A line that no reading
reads stays inside.

The other screens keep inside a command that the rule lifts but whose program is not the one it
reads: a `#` anywhere in the line, which PLAIN admits only inside quotes, kept inside so that no
reading of a comment can differ from a shell's; a part that `exposed` or `path_screened` refuses;
an assignment or a path in front of a program, unless the part is a `cd` to the working directory;
and a Git subcommand or option outside the lift allowlist. Git can select a program to run
through its own arguments even when the shell sees only a plain Git call.

One more line is lifted, which Claude Code's rule keeps inside: the installed worktree hook's
`add <name>` or `remove <path>` (`worktree_call`), so that Antigravity can make and remove a
worktree, whose git writes `.git` and `.githooks`, which its sandbox denies. The line is exactly

    /usr/bin/env -i [-C <directory>] HOME=<home> PATH=<WORKTREE_PATH> <python> -E -s <hook> add|remove <word>

single spaces, with `<home>` the home of this process, `<python>` the interpreter of the harness's
Python environment and `<hook>` the installed hook, each by its absolute path below that home, and
`<word>` of WORKTREE_WORD: no `cd`, other assignment, redirection, pipe, quote, `~` or second
argument. `-C <directory>`, an absolute path of WORKTREE_WORD, is the working directory of the
hook: the main agent's `run_command` has no `Cwd`, so `env` changes to the repository, and the hook
refuses a directory that is not in a repository below `~/Research`, as it refuses a `Cwd` there.
The lifted call runs with the environment of the agent's process: `env -i` clears every
inherited variable, so no PATH, HOME, XDG_CONFIG_HOME or GIT_* reaches the hook's git; `-E`
ignores the PYTHON* variables and `-s` the user site directory. Antigravity's sandbox cannot write
the interpreter, the hook or a directory of WORKTREE_PATH. Antigravity, the app and `agy` alike,
runs each `run_command` in a new shell, which keeps no variable, function or alias of an earlier
call, so no earlier call can define a function or an alias `/usr/bin/env`. Both together make the
lifted program the installed one; the hook itself checks the name, the path and the repository. A
frontend whose terminal keeps its shell between calls breaks this: there an earlier call can
define such a function, and the lift must not apply.
"""

import re
from collections.abc import Iterator
from pathlib import Path

from .contract import PASS, Call, Verdict
from .paths import Place, place
from .sandbox_semantics import exposed, into_cwd, part_head, parts, path_screened, top_level
from .shell import Tokens, readings

# A command line that sh, bash and zsh split into the same commands: commands joined by `&&`, `||`,
# `;` or `|`, each of words separated by blanks. A word is `2>&1`, or pieces: a character of the set
# below, a single-quoted text with no `'`, or a double-quoted text with none of `"`, `$`, the
# backtick, `\` and `!`. No piece holds a NUL or a character outside ASCII. A word can still expand
# in one shell and not in another, as zsh's `=ls` and bash's `a=~/x` do.
WORD = r"""(?:2>&1|(?:[A-Za-z0-9_./:@%+,=~^-]|'[^'\x00\x80-\U0010ffff]*'|"[^"$`\\!\x00\x80-\U0010ffff]*")+)"""
COMMAND = rf"{WORD}(?:[ \t]+{WORD})*"
PLAIN = re.compile(rf"[ \t]*{COMMAND}(?:[ \t]*(?:&&|\|\||;|\|)[ \t]*{COMMAND})*[ \t]*")
# Only exact option spellings are lifted. In particular, don't guess how Git interprets
# an abbreviated long option, a short option cluster or an unrecognized subcommand.
GIT_GLOBAL = frozenset({"-P", "--no-pager", "--no-optional-locks", "--no-replace-objects"})
GIT_TRANSPORT = frozenset({"fetch", "pull", "push"})
GIT_FLAGS = {
    "add": "-n --dry-run -u --update -v --verbose",
    "branch": "-a --all -r --remotes -v -vv --verbose --list --show-current",
    "checkout": "--detach",
    "cherry-pick": "--continue --abort --skip --quit -x -n --no-commit",
    "commit": "-a --all --amend --no-edit --dry-run -s --signoff",
    "diff": "--cached --staged --stat --shortstat --name-only --name-status --check --no-ext-diff",
    "fetch": "--all --prune -p --tags --no-tags --dry-run",
    "log": "--oneline --graph --all --decorate --no-decorate --stat --name-only --name-status",
    "merge": "--ff --ff-only --no-ff --no-edit --no-commit --abort --continue",
    "pull": "--ff-only --no-rebase --rebase",
    "push": "--dry-run --set-upstream -u --force-with-lease --tags",
    "rebase": "--continue --abort --skip --quit",
    "reset": "--soft --mixed",
    "restore": "--staged -S --worktree -W",
    "rev-parse": "--show-toplevel --is-inside-work-tree --show-prefix --git-dir --verify --short",
    "show": "--stat --oneline --name-only --name-status",
    "status": "-s --short -b --branch --porcelain --show-stash",
    "switch": "--detach",
}
# Options that take a separate value, and options that accept a value via '='.
GIT_VALUE = {
    "checkout": "-b",
    "commit": "-m --message -F --file",
    "log": "-n --max-count",
    "merge": "-m",
    "restore": "-s --source",
    "switch": "-c",
}
GIT_ATTACHED = {
    "commit": "--message --file",
    "diff": "--diff-filter",
    "log": "--format --pretty --max-count",
    "push": "--force-with-lease",
    "rev-parse": "--short",
    "show": "--format --pretty",
    "status": "--porcelain --untracked-files",
}
LIFT = Verdict("pass", sandbox="lift")
# The one argument of a lifted worktree hook call: a branch name or a path of plain characters,
# which no shell expands.
WORKTREE_WORD = r"[A-Za-z0-9._/-]+"
# The PATH of a lifted worktree hook call, that of launchagents/worktree-sweep.plist: directories
# that no session can write.
WORKTREE_PATH = "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"


def worktree_call(command: str) -> bool:
    """Whether `command` is exactly `/usr/bin/env -i [-C <directory>] HOME=<home>
    PATH=<WORKTREE_PATH> <python> -E -s <hook> add <name>` or `... remove <path>`, with
    `<directory>` an absolute path of WORKTREE_WORD, `<home>` the home of this process, with one
    leading `/`, and `<python>` and `<hook>` the interpreter of the harness's Python environment and
    the installed worktree hook, each by its absolute path below that home."""
    home = Path.home()
    if not home.is_absolute():
        return False
    home = Path("/" + str(home).lstrip("/"))
    python = home / ".local" / "share" / "research-harness" / "python" / "bin" / "python"
    hook = home / ".claude" / "hooks" / "worktree.py"
    variables = f"HOME={home} PATH={WORKTREE_PATH}"
    line = (
        rf"/usr/bin/env -i (?:-C /{WORKTREE_WORD} )?{re.escape(variables)} "
        rf"{re.escape(str(python))} -E -s {re.escape(str(hook))} "
        rf"(?:add|remove) {WORKTREE_WORD}"
    )
    return re.fullmatch(line, command) is not None


def git_options_allowed(subcommand: str, words: Iterator[str]) -> bool:
    """Check every option before the end-of-options marker."""
    flags = GIT_FLAGS[subcommand].split()
    valued = GIT_VALUE.get(subcommand, "").split()
    attached = GIT_ATTACHED.get(subcommand, "").split()
    for argument in words:
        if argument == "--":
            # Git pull can forward positionals to fetch without preserving this marker.
            return subcommand not in GIT_TRANSPORT or all(not word.startswith("-") for word in words)
        if not argument.startswith("-") or argument in flags or argument == "-":
            continue
        option, equals, _ = argument.partition("=")
        if equals and option in attached:
            continue
        # Never skip another option or the end-of-options marker as a value.
        if argument in valued and (value := next(words, "")) and not value.startswith("-"):
            continue
        return False
    return True


def git_lifted(arguments: list[str]) -> bool:
    """Whether the Git invocation uses a known subcommand and approved options."""
    if arguments in (["--version"], ["-v"]):
        return True
    words = iter(arguments)
    for word in words:
        if word == "-C":
            directory = next(words, "")
            if not directory or directory.startswith("-"):
                return False
        elif word not in GIT_GLOBAL:
            return word in GIT_FLAGS and git_options_allowed(word, words)
    return False


def lifted(command: str, tokens: Tokens, cwd: Place | None) -> bool:
    """Whether the rule lifts the reading `tokens` of `command`, and no screen of a reading applies."""
    classified = top_level(tokens, cwd)
    heads, reason = classified
    if reason is not None:
        return False
    if exposed(command, classified) is not None or path_screened(heads) is not None:
        return False
    for words in parts(tokens)[0]:
        head, arguments = part_head(words)
        if words[0] != head and not into_cwd(head, arguments, cwd):
            return False
    return all(head != "git" or git_lifted(arguments) for head, arguments in heads)


def check(call: Call) -> Verdict:
    """`pass` with `sandbox: lift` for a shell call that the rule lifts and no screen keeps inside,
    or that is a worktree hook call (`worktree_call`), else `pass` with `keep`."""
    command = call.command
    if call.action == "shell" and worktree_call(command):
        return LIFT
    if call.action != "shell" or PLAIN.fullmatch(command) is None or "#" in command:
        return PASS
    read = readings(command)
    if read is None:
        return PASS
    cwd = None if call.cwd is None else place(call.cwd, "real")
    return LIFT if all(lifted(command, tokens, cwd) for tokens in read) else PASS
