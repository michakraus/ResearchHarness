"""Ask before a `git push` whose refspec has an empty source, which deletes the remote ref.

A refspec `:<ref>`, also `+:<ref>`, deletes `<ref>` on the remote; a lone `:` pushes the matching
branches. The check finds each `git` call of each part of the command, after the global options of
`git` such as `-C`, also behind another command as in `find -exec`, as `git_writes.is_git` and
`git_writes.subcommand` find them: `GIT` and `git 2>&1 push` count, and a subcommand that the
check cannot know, as in `git pus{h,}` or an alias of the git configuration of the part's
repository that can run a write, is read as a `push`. It reads each refspec of a
`push`: each argument after the remote that is neither an option nor the value of one
(`git_writes.positional`). A refspec whose source is empty asks. A command that holds `push` and
that the check cannot read asks too when it can hold a `git push`, as `git_writes.unread_write`
finds it; a Julia heredoc with `push!` and a range `1:n` passes. It reads the command as
`shell.readings` does with `nested`, so a push in the script of `sh -c`, `bash -c` or `eval` is
read as well.

A permission rule cannot state this without a warning of Claude Code: a literal `:` followed by a
wildcard is a `:*` that is not at the end of the rule, which Claude Code reports at each start. The
`ask` rules of the settings template keep `--delete`, `-d` and `--prune`.
"""

from .contract import PASS, Call, Verdict, strongest
from .git_writes import (
    command_index,
    configuring,
    is_git,
    located,
    may_be_unknown,
    subcommand,
    unread_write,
    valued,
)
from .shell import Tokens, joined, readings

REASON = (
    "The refspec `{refspec}` has an empty source, so the push deletes `{target}` on the remote. A "
    "deletion on a remote is the user's decision."
)

MATCHING = (
    "The refspec `{refspec}` pushes every matching branch, so it can update a branch that the "
    "command does not name."
)

UNREAD = "The check cannot read a command that may hold a `git push` with a deleting refspec."


def pushed(words: list[str], directory: str | None = None, *, configured_before: bool = False) -> list[int]:
    """The index in the part `words` of the first argument after `push` of each `git push` call,
    and after the subcommand of each `git` call whose subcommand the check cannot know
    (`git_writes.subcommand`, which looks up an alias in `directory`, and which reads each call as
    unknown when `configured_before` says that a part before `words` assigns a variable of git
    configuration, as `export GIT_CONFIG_COUNT=1; git p` does); each call's arguments run to the
    end of the part, whose index stands for a call without arguments, as `git -c alias.p=push`."""
    found: list[int] = []
    configured = -1 if configured_before else configuring(words)
    head = command_index(words)
    for index, word in enumerate(words):
        if not is_git(word):
            continue
        at, unknown = subcommand(words, index, directory, configured, head=head)
        if unknown or words[at : at + 1] == ["push"]:
            found.append(min(at + 1, len(words)))
    return found


def deletions(words: list[str]) -> list[str | None]:
    """For each index `start` of the part `words`, and for its end, the first refspec after the
    remote of `git push <words[start:]>` whose source is empty, or None. A word is the remote or a
    refspec when it is no option and, unless it starts the arguments, the word before it takes no
    value (`git_writes.positional`), so one pass from the end finds them for every start, in a time
    linear in the part, however many `git` calls share its end."""
    size = len(words)
    inner = [
        index > 0 and not word.startswith("-") and not valued(words[index - 1])
        for index, word in enumerate(words)
    ]
    following: list[int | None] = [None] * (size + 2)
    refspecs: list[str | None] = [None] * (size + 2)
    for index in range(size - 1, -1, -1):
        following[index] = index if inner[index] else following[index + 1]
        deletes = inner[index] and words[index].lstrip("+").startswith(":")
        refspecs[index] = words[index] if deletes else refspecs[index + 1]
    found: list[str | None] = []
    for start in range(size + 1):
        remote = start if start < size and not words[start].startswith("-") else following[start + 1]
        found.append(None if remote is None else refspecs[remote + 1])
    return found


def verdict_of(tokens: Tokens, cwd: str | None = None) -> Verdict:
    """The verdict on one reading of the command, whose working directory is `cwd`."""
    configured_before = False
    for words, directory in located(tokens, cwd):
        starts = pushed(words, directory, configured_before=configured_before)
        found = deletions(words) if starts else []
        for start in starts:
            refspec = found[start]
            if refspec is not None:
                target = refspec.lstrip("+")[1:]
                text = (
                    REASON.format(refspec=refspec, target=target)
                    if target
                    else MATCHING.format(refspec=refspec)
                )
                return Verdict("ask", text)
        configured_before = configured_before or configuring(words) < len(words)
    return PASS


def check(call: Call) -> Verdict:
    """Ask before a `git push` with a refspec whose source is empty."""
    command = call.command
    keywords = joined(command)
    if call.action != "shell" or ":" not in keywords or not ("push" in keywords or may_be_unknown(keywords)):
        return PASS
    found = readings(command, nested=True)
    if found is None:
        return Verdict("ask", UNREAD) if unread_write(command, keywords, call.cwd) else PASS
    return strongest(verdict_of(tokens, call.cwd) for tokens in found)
