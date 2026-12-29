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
from pathlib import Path, PurePosixPath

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
GIT_TRANSPORT = frozenset({"archive", "fetch", "ls-remote", "pull", "push"})
GIT_COUNT_SHORT = frozenset({"log", "rev-list"})
GIT_CONTEXT_SHORT = frozenset({"diff", "log", "show"})
GIT_STRIP_SHORT = frozenset({"am", "apply"})
COUNT_FLAG = re.compile(r"-[0-9]+")
CONTEXT_FLAG = re.compile(r"-U[0-9]+")
STRIP_FLAG = re.compile(r"-p[0-9]+")
GIT_CONFIG_FLAGS = frozenset(
    {
        "--get",
        "--get-all",
        "--get-regexp",
        "--list",
        "-l",
        "--show-origin",
        "--show-scope",
        "--name-only",
        "--null",
        "-z",
        "--local",
    }
)
GIT_CONFIG_READ = frozenset({"--get", "--get-all", "--get-regexp", "--list", "-l"})
GIT_CONFIG_VALUE = frozenset({"--type", "--default"})
GIT_STASH_LIST_FLAGS = frozenset({"--oneline", "--stat", "--name-only", "--name-status"})
GIT_FLAGS = {
    "add": "-n --dry-run -u --update -v --verbose -f --force -N --intent-to-add --renormalize",
    "am": (
        "-3 --3way --no-3way -s --signoff --no-signoff -k --keep --keep-non-patch "
        "--keep-cr --no-keep-cr -c --scissors --no-scissors -m --message-id --no-message-id "
        "-q --quiet --utf8 --no-utf8 --rerere-autoupdate --no-rerere-autoupdate "
        "--ignore-space-change --ignore-whitespace --committer-date-is-author-date --ignore-date "
        "--skip --continue -r --resolved --abort --quit --show-current-patch --allow-empty --reject"
    ),
    "apply": (
        "--stat --numstat --summary --check --index --intent-to-add -3 --3way --no-3way "
        "-R --reverse --allow-empty --reject -z --cached --ignore-space-change --ignore-whitespace "
        "--inaccurate-eof -v --verbose -q --quiet --recount --unidiff-zero --no-add "
        "--allow-binary-replacement --binary"
    ),
    "archive": "-l --list -v --verbose",
    "branch": (
        "-a --all -r --remotes -v -vv --verbose --list --show-current "
        "-d -D -df -fd --delete -f --force -m -M --move -c -C --copy "
        "--merged --no-merged --contains --no-contains --unset-upstream"
    ),
    "cat-file": (
        "-t -s -p -e --batch --batch-check --batch-all-objects "
        "--unordered --allow-unknown-type --follow-symlinks"
    ),
    "check-ignore": "-q --quiet -v --verbose --stdin -z -n --non-matching --no-index",
    "checkout": "--detach -q --quiet -t --track --no-track --ours --theirs",
    "cherry-pick": "--continue --abort --skip --quit -x -n --no-commit -e --edit --no-edit -s --signoff",
    "commit": (
        "-a --all --amend --no-edit --dry-run -s --signoff "
        "--allow-empty --allow-empty-message -q --quiet -v --verbose"
    ),
    "config": "",
    "count-objects": "-v --verbose -H --human-readable",
    "describe": "--tags --all --long --always --dirty --broken --exact-match --first-parent --contains",
    "diff": (
        "--cached --staged --stat --numstat --shortstat --dirstat --summary --patch-with-stat "
        "--name-only --name-status --check --no-ext-diff --no-textconv --no-patch -s --quiet "
        "--exit-code --raw -w --ignore-all-space -b --ignore-space-change --ignore-blank-lines "
        "-M --find-renames -C --find-copies --no-renames --no-index --color --no-color "
        "--word-diff --relative --no-prefix -z"
    ),
    "fetch": (
        "--all --prune -p --prune-tags -P --tags --no-tags --dry-run -q --quiet -v --verbose "
        "-f --force --unshallow --no-recurse-submodules --recurse-submodules"
    ),
    "for-each-ref": "--ignore-case --omit-empty --merged --no-merged",
    "grep": (
        "-n --line-number -l --files-with-matches --name-only -L --files-without-match "
        "-i --ignore-case -E --extended-regexp -F --fixed-strings -P --perl-regexp "
        "-c --count -h -H -I -w --word-regexp -v --invert-match -q --quiet -o --only-matching "
        "--untracked --no-index --cached --recurse-submodules --and --or --not --all-match "
        "--heading --break --show-function -p -W --function-context -z"
    ),
    "init": "-q --quiet --bare",
    "log": (
        "--oneline --graph --all --decorate --no-decorate --stat --numstat --shortstat "
        "--name-only --name-status -p --patch --no-patch -s --no-merges --merges --first-parent "
        "--reverse --ancestry-path --follow --no-ext-diff --no-textconv --left-right "
        "--cherry-pick --cherry-mark --boundary --topo-order --date-order --author-date-order "
        "--abbrev-commit --no-abbrev-commit --relative-date --all-match --invert-grep "
        "-i --regexp-ignore-case -F --fixed-strings -E --extended-regexp -z -w --no-renames -M "
        "--branches --tags --remotes"
    ),
    "ls-files": (
        "-c --cached -d --deleted -m --modified -o --others -i --ignored -s --stage "
        "-u --unmerged -k --killed --exclude-standard -z --full-name --error-unmatch "
        "--directory --no-empty-directory --eol"
    ),
    "ls-remote": "--heads --tags --refs -q --quiet --symref --exit-code --get-url",
    "ls-tree": (
        "-d -r -t -l --long -z --name-only --name-status --object-only --full-name --full-tree --abbrev"
    ),
    "merge": (
        "--ff --ff-only --no-ff --no-edit --no-commit --squash --abort --continue --quit "
        "-q --quiet -v --verbose --allow-unrelated-histories --no-stat --stat --log --no-log"
    ),
    "merge-base": "--is-ancestor --all --octopus --independent --fork-point",
    "merge-tree": "--write-tree --name-only --messages --no-messages --allow-unrelated-histories -z --stdin",
    "mv": "-f --force -k -n --dry-run -v --verbose",
    "pull": (
        "--ff --ff-only --no-ff --no-rebase --rebase --no-edit --no-commit --squash "
        "--autostash --no-autostash --prune -p --tags --no-tags -q --quiet -v --verbose "
        "--allow-unrelated-histories --all"
    ),
    "push": (
        "--dry-run -n --set-upstream -u --force-with-lease --force-if-includes --tags "
        "--follow-tags --no-verify -q --quiet -v --verbose -d --delete --prune --porcelain "
        "--atomic --no-atomic"
    ),
    "rebase": (
        "--continue --abort --skip --quit --autostash --no-autostash --keep-base "
        "--no-keep-empty --rebase-merges -r --update-refs --no-update-refs -q --quiet "
        "-v --verbose --stat --no-stat --apply --merge"
    ),
    "remote": "-v --verbose --all --push -n",
    "reset": "--soft --mixed --merge --keep -q --quiet",
    "restore": "--staged -S --worktree -W -q --quiet --ours --theirs --merge",
    "rev-list": (
        "--count --all --branches --tags --remotes --first-parent --merges --no-merges "
        "--reverse --ancestry-path --left-right --left-only --right-only --cherry-pick "
        "--cherry-mark --objects --no-object-names --parents --topo-order --date-order "
        "--abbrev-commit --oneline -z"
    ),
    "rev-parse": (
        "--show-toplevel --show-superproject-working-tree --is-inside-work-tree "
        "--is-inside-git-dir --is-bare-repository --show-prefix --show-cdup --git-dir "
        "--git-common-dir --absolute-git-dir --verify -q --quiet --short --abbrev-ref "
        "--symbolic --symbolic-full-name --all --branches --tags --remotes --revs-only "
        "--no-revs --flags --no-flags --end-of-options"
    ),
    "revert": "--continue --abort --skip --quit -n --no-commit --no-edit -e --edit -s --signoff",
    "rm": "-r -f --force --cached -n --dry-run -q --quiet --ignore-unmatch --sparse",
    "shortlog": "-s --summary -n --numbered -e --email -c --committer --no-merges --merges --all",
    "show": (
        "--stat --numstat --shortstat --oneline --name-only --name-status --no-patch -s "
        "--no-ext-diff --no-textconv -q --quiet --raw -w --no-renames -M -C --color --no-color"
    ),
    "stash": "",
    "status": (
        "-s --short -b --branch --porcelain --show-stash "
        "--no-ahead-behind --ahead-behind -z --long -v --verbose"
    ),
    "switch": "--detach -d -q --quiet -t --track --no-track --guess --no-guess",
    "tag": "-l --list -a --annotate -d --delete -f --force --merged --no-merged --column --no-column",
    "worktree": (
        "--porcelain -v --verbose -z --detach -f --force --track --no-track "
        "--guess-remote --no-guess-remote --lock --dry-run -n -q --quiet --no-checkout"
    ),
}
# Options that take a separate value, and options that accept a value via '='.
GIT_VALUE = {
    "am": "-p -C --whitespace --directory --include --exclude --patch-format --empty --quoted-cr",
    "apply": "-p -C --whitespace --directory --include --exclude",
    "archive": "--format --prefix",
    "branch": "--points-at --sort --format -u --set-upstream-to",
    "checkout": "-b -B",
    "cherry-pick": "-m --mainline",
    "commit": "-m --message -F --file --fixup --squash --date --author",
    "describe": "--abbrev --candidates --match --exclude",
    "diff": "-U --unified --diff-filter --ignore-submodules --submodule --src-prefix --dst-prefix",
    "fetch": "--depth --shallow-since --refmap",
    "for-each-ref": "--format --sort --count --points-at --merged --no-merged --contains --no-contains",
    "grep": "-e -f -C -A -B --max-depth",
    "init": "-b --initial-branch",
    "log": (
        "-n --max-count --skip --since --after --until --before --author --committer "
        "--grep --format --pretty --date -S -G -L --diff-merges --diff-filter -U --unified"
    ),
    "ls-files": "--exclude --exclude-from --format",
    "ls-remote": "--sort",
    "ls-tree": "--format",
    "merge": "-m --message -F --file -s --strategy -X --strategy-option",
    "merge-tree": "--merge-base",
    "pull": "--depth",
    "push": "-o --push-option",
    "rebase": "--onto --empty -s --strategy -X --strategy-option",
    "restore": "-s --source",
    "rev-list": "-n --max-count --skip --since --until --format --pretty",
    "rev-parse": "--git-path",
    "revert": "-m --mainline",
    "shortlog": "--format --group -w",
    "show": "--format --pretty -U --unified --diff-filter",
    "switch": "-c -C --create --force-create",
    "tag": (
        "-m --message -F --file -n --sort --contains --no-contains --merged --no-merged --points-at --format"
    ),
    "worktree": "-b -B --reason --expire",
}
GIT_ATTACHED = {
    "am": (
        "--whitespace --directory --include --exclude --patch-format --empty --quoted-cr --show-current-patch"
    ),
    "apply": "--whitespace --directory --include --exclude",
    "archive": "--format --prefix",
    "branch": "--points-at --sort --format --set-upstream-to",
    "cat-file": "--batch --batch-check",
    "cherry-pick": "--mainline",
    "commit": "--message --file --fixup --squash --date --author",
    "describe": "--abbrev --candidates --match --exclude --dirty --broken",
    "diff": (
        "--unified --diff-filter --ignore-submodules --submodule --src-prefix --dst-prefix "
        "--word-diff --relative --color --find-renames --find-copies"
    ),
    "fetch": "--depth --shallow-since --refmap --recurse-submodules",
    "for-each-ref": "--format --sort --count --points-at --merged --no-merged --contains --no-contains",
    "grep": "--max-depth",
    "init": "--initial-branch",
    "log": (
        "--format --pretty --max-count --skip --since --after --until --before --author "
        "--committer --grep --date --diff-merges --diff-filter --unified --decorate"
    ),
    "ls-files": "--exclude --exclude-from --format",
    "ls-remote": "--sort",
    "ls-tree": "--format --abbrev",
    "merge": "--message --file --strategy --strategy-option --log",
    "merge-tree": "--merge-base",
    "pull": "--rebase --depth",
    "push": "--force-with-lease --push-option",
    "rebase": "--onto --empty --strategy --strategy-option --rebase-merges",
    "restore": "--source",
    "rev-list": "--max-count --skip --since --until --abbrev --format --pretty",
    "rev-parse": "--short --abbrev-ref --git-path",
    "revert": "--mainline",
    "shortlog": "--format --group",
    "show": "--format --pretty --unified --diff-filter --color",
    "status": "--porcelain --untracked-files --ignored",
    "switch": "--create --force-create",
    "tag": "--message --file --sort --contains --no-contains --merged --no-merged --points-at --format",
    "worktree": "--reason --expire",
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


def git_config_allowed(words: Iterator[str]) -> bool:
    """Allow only read-only `git config` queries."""
    read_flag = False
    positionals = 0
    for argument in words:
        if argument == "--":
            rest = list(words)
            return all(not word.startswith("-") for word in rest) and (
                read_flag or positionals + len(rest) == 1
            )
        if not argument.startswith("-") or argument == "-":
            positionals += 1
            continue
        if argument in GIT_CONFIG_FLAGS:
            read_flag |= argument in GIT_CONFIG_READ
            continue
        option, equals, _ = argument.partition("=")
        if equals and option in GIT_CONFIG_VALUE:
            continue
        if argument in GIT_CONFIG_VALUE and (value := next(words, "")) and not value.startswith("-"):
            continue
        return False
    return read_flag or positionals == 1


def git_stash_allowed(words: Iterator[str]) -> bool:
    """Allow only `git stash list` with read-only display options."""
    if next(words, "") != "list":
        return False
    for argument in words:
        if argument == "--":
            return True
        if not argument.startswith("-") or argument == "-" or argument in GIT_STASH_LIST_FLAGS:
            continue
        if COUNT_FLAG.fullmatch(argument) is not None:
            continue
        option, equals, _ = argument.partition("=")
        if equals and option in ("--format", "--pretty", "--date", "--max-count"):
            continue
        if argument in ("-n", "--max-count", "--format", "--pretty", "--date"):
            value = next(words, "")
            if value and not value.startswith("-"):
                continue
        return False
    return True


def safe_directory(value: str) -> bool:
    """Whether a `--directory` option value stays inside the repository."""
    if not value or value.startswith(("/", "~", "-")):
        return False
    return ".." not in PurePosixPath(value).parts and "\\" not in value


def git_options_allowed(subcommand: str, words: Iterator[str]) -> bool:
    """Check every option before the end-of-options marker."""
    if subcommand == "config":
        return git_config_allowed(words)
    if subcommand == "stash":
        return git_stash_allowed(words)
    flags = GIT_FLAGS[subcommand].split()
    valued = GIT_VALUE.get(subcommand, "").split()
    attached = GIT_ATTACHED.get(subcommand, "").split()
    for argument in words:
        if argument == "--":
            # Git pull can forward positionals to fetch without preserving this marker.
            return subcommand not in GIT_TRANSPORT or all(not word.startswith("-") for word in words)
        if not argument.startswith("-") or argument in flags or argument == "-":
            continue
        if subcommand in GIT_COUNT_SHORT and COUNT_FLAG.fullmatch(argument) is not None:
            continue
        if subcommand in GIT_CONTEXT_SHORT and CONTEXT_FLAG.fullmatch(argument) is not None:
            continue
        if subcommand in GIT_STRIP_SHORT and STRIP_FLAG.fullmatch(argument) is not None:
            continue
        option, equals, attached_value = argument.partition("=")
        if equals and option in attached and (option != "--directory" or safe_directory(attached_value)):
            continue
        # Never skip another option or the end-of-options marker as a value.
        if (
            argument in valued
            and (value := next(words, ""))
            and not value.startswith("-")
            and (argument != "--directory" or safe_directory(value))
        ):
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
