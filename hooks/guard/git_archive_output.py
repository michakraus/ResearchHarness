"""Refuse `git archive -o` and `--output`, and name the commands that need no guarded write.

The check finds each `git … archive` call as a simple command (`shell.commands`) and denies one
that writes its archive with `-o` or `--output`. An agent writes the archive to read the
unmodified tree of a commit; `git` runs outside the sandbox, so `-o` can write any path, and the
refusal sends the agent to a read that needs no prompt. Git takes the option clustered behind
other short options (`-vo out.tar`), with its value attached (`-oout.tar`), as any unique prefix
of `--output` (`--out=x`), and after global options (`git -C repo archive`), so no `permissions`
glob can state it.
"""

from . import git_parse
from .contract import PASS, Call, Verdict
from .git_parse import parse_global
from .shell import commands, joined, program, readings

GLOBAL_VALUE = git_parse.GLOBAL_VALUE

# The short options of `git archive` that take no value, so that `o` may follow them in a cluster.
SHORT_FLAGS = frozenset("lv0123456789")

MESSAGE = """Refused: git archive {option} writes its file outside the sandbox.

To read the tree of a commit, use a command that needs no guarded write:

  - the tree, or some paths of it, in a new or empty directory:
      julia --startup-file=no ~/Research/Harness/scripts/base-tree.jl <checkout> <rev> <dir> [<path> ...]
  - one file:           git show <rev>:<path>
  - the list of files:  git ls-tree -r --name-only <rev>

If the tar file itself is the result, give the user the command to run.
"""


def archive_arguments(words: list[str]) -> list[str] | None:
    """The arguments after `archive` when the simple command `words`, from its command word on, is
    a `git … archive` call, else None."""
    if program(words[0]) != "git":
        return None
    parsed = parse_global(words)
    return words[parsed.subcommand_index + 1 :] if parsed.subcommand == "archive" else None


def output_option(arguments: list[str]) -> str | None:
    """The spelling of the output option among `arguments`, or None."""
    for word in arguments:
        if word == "--":
            return None
        if word.startswith("--"):
            name = word[2:].split("=", 1)[0]
            if name and "output".startswith(name):
                return word.split("=", 1)[0]
        elif word.startswith("-") and word != "-":
            for char in word[1:]:
                if char == "o":
                    return word
                if char not in SHORT_FLAGS:
                    break
    return None


def check(call: Call) -> Verdict:
    """Deny archive output writes and unreadable commands that may contain one."""
    if "archive" not in joined(call.command):
        return PASS
    found = readings(call.command, nested=True)
    if found is None:
        # Bash can run complete earlier lines before reporting a later syntax error.
        return Verdict("deny", "Refused: the archive guard cannot parse this shell command. Fix its quoting.")
    for tokens in found:
        for words in commands(tokens):
            arguments = archive_arguments(words)
            option = output_option(arguments) if arguments is not None else None
            if option is not None:
                return Verdict("deny", MESSAGE.format(option=option))
    return PASS
