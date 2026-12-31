"""Ask before a `git push` whose refspec has an empty source, which deletes the remote ref.

A refspec `:<ref>`, also `+:<ref>`, deletes `<ref>` on the remote; a lone `:` pushes the matching
branches. The check finds each `git` call of each part of the command, after the global options of
`git` such as `-C`, also behind another command as in `find -exec`, as `git_parse.git_invocations` and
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

from collections.abc import Collection

from .contract import PASS, Call, Verdict, strongest
from .git_parse import git_invocations
from .git_writes import (
    PartContext,
    RepositoryResolver,
    command_index,
    configuring,
    located_with_boundaries,
    may_be_unknown,
    push_option_width,
    subcommand,
    unread_write,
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


def pushed(
    words: list[str],
    directory: str | None = None,
    *,
    configured_before: bool = False,
    boundaries: Collection[int] = (),
) -> list[int]:
    """The index in the part `words` of the first argument after `push` of each `git push` call,
    and after the subcommand of each `git` call whose subcommand the check cannot know
    (`git_writes.subcommand`, which looks up an alias in `directory`, and which reads each call as
    unknown when `configured_before` says that a part before `words` assigns a variable of git
    configuration, as `export GIT_CONFIG_COUNT=1; git p` does); each call's arguments run to the
    end of the part, whose index stands for a call without arguments, as `git -c alias.p=push`."""
    found: list[int] = []
    repos = RepositoryResolver(words, directory)
    context = PartContext(
        directory, -1 if configured_before else configuring(words), command_index(words), repos
    )
    for index, parsed in git_invocations(words, boundaries=boundaries):
        at, unknown = subcommand(words, index, context, parsed=parsed)
        if unknown or words[at : at + 1] == ["push"]:
            found.append(min(at + 1, len(words)))
    return found


def deletions(words: list[str]) -> list[str | None]:
    """For each possible argument start, find the first empty-source refspec after the remote.

    Compute each suffix once, using the same option widths as `git_writes.push_arguments`.
    A value is skipped with its option, so it cannot change how the next word is parsed.
    """
    size = len(words)
    # The first candidate in each suffix, with and without a remote already consumed.
    with_remote: list[str | None] = [None] * (size + 2)
    needs_remote: list[str | None] = [None] * (size + 2)
    literal = after_literal = None
    for index in range(size - 1, -1, -1):
        word = words[index]
        width = push_option_width(word)
        candidate = word if word.lstrip("+").startswith(":") else None
        if word == "--":
            with_remote[index], needs_remote[index] = literal, after_literal
        elif width:
            with_remote[index] = with_remote[index + width]
            needs_remote[index] = needs_remote[index + width]
        else:
            with_remote[index] = candidate or with_remote[index + 1]
            needs_remote[index] = with_remote[index + 1]
        # In the suffix after `--`, every word is positional.
        literal, after_literal = candidate or literal, literal
    return needs_remote[: size + 1]


def verdict_of(tokens: Tokens, cwd: str | None = None) -> Verdict:
    """The verdict on one reading of the command, whose working directory is `cwd`."""
    configured_before = False
    for words, directory, boundaries in located_with_boundaries(tokens, cwd):
        starts = pushed(words, directory, configured_before=configured_before, boundaries=boundaries)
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
