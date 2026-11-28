# Antigravity

You are in Antigravity. This file states the facts of this harness. The core rules, `RTK.md` and
the tree instructions load beside it as always-on rules and describe the work; this file describes
the tools.

## Two controls: the sandbox and the guard hook

The CLI `agy` runs a command in its terminal sandbox, and the permission rules of its
`settings.json` apply there; the desktop app reads no rule from that file. The guard hook
`~/.gemini/config/hooks/guard` runs on every tool call, in the app and in `agy`: it runs the
shell checks on each `run_command`, refuses a path that the path list denies in any tool, and
applies the settings template's Bash denies and asks to each segment of a command. A refusal is
final for that path or command: do not reach it in another form. The hook fails closed: a guard
that cannot run refuses the call. Change a file with the edit tool, never with `sed -i` or
`perl -pi`.

The guard hook decides the sandbox of each command (`BypassSandbox`); do not set it yourself.

**Run git as the whole command**: `git -C <repository> <subcommand> …`, or several such commands
joined by `&&`, with plain words only. The guard runs that line outside the sandbox. In the sandbox,
git cannot read `~/.gitconfig`, so the guard refuses a git line that a `cd`, an assignment, a pipe,
a redirection, another program or a `#`, `$`, backtick, backslash, glob or non-ASCII character
keeps there. Write a commit message with such a character to a file in the workspace, and commit
with `-F <file>`.

In the app, a call of a subagent that needs a grant shows the app's dialog, as a call of the main
agent does.

## Julia runs through Kaimon

The sandbox cannot start `julia`: the launcher and the depot are outside the workspace, and the
guard keeps `julia` in the sandbox. Run Julia code through Kaimon's `ex`: `call_mcp_tool` with
`ServerName` `kaimon`, `ToolName` `ex`, and the code as `e` with a session key `ses` from `ping`
or `start_session`. Where a text runs `julia`, `run-tests.jl` or `testrunner` in the shell, run the
same code through `ex`. When that is not possible, return the command to your caller.

An `ex` call waits up to 240 s for its result. A longer call returns a job id. Each `check_eval`
on the job is a model call that reads your whole context again, and the job ends no sooner. Do
the work that does not need the result, then collect it with one `check_eval`. With no such work
left, a subagent returns the code to its caller as a long run; a main session tells the user that
the job runs, and ends its turn.

## No RTK rewrite

Antigravity runs no RTK hook: a command runs as typed, so the rewrite facts of `RTK.md` do not
apply, and `grep` returns every match.

## Worktrees: make them yourself, through the worktree hook

There is no `WorktreeCreate` hook, no `EnterWorktree` and no `isolation: "worktree"`, and
`git worktree add` fails in the sandbox. The guard lifts exactly this line out of it. `<home>` is
your home written out: no `~`, `$HOME`, `cd` or other word. Set the call's `Cwd` to the
repository's main checkout:

```bash
/usr/bin/env -i HOME=<home> PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin <home>/.local/share/research-harness/python/bin/python -E -s <home>/.claude/hooks/worktree.py add <branch>
```

It makes `~/Research/.worktrees/<Repository>-<slug>` on `<branch>` (letters, digits, `.`, `_`, `-`,
`/`) from `origin/HEAD` and prints its path. The nightly sweep removes a merged worktree. To
remove one now, run the same line with `remove <home>/Research/.worktrees/<Repository>-<slug>` in
place of `add <branch>`.

Where a text says that your caller made the worktree, read it as the worktree that you or your
caller made with this command. Report its path.

## Subagents

The `Agent` tool is `invoke_subagent` here. Where a text says to `SendMessage` an agent, make a
new `invoke_subagent` call with its last report as the handoff. A subagent replies through
`send_message`. No agent sets an effort: an instruction that names an effort for a spawn does not
apply.

An agent of `~/.gemini/config/agents/` runs on the Antigravity tier that `[antigravity]` of
`models.toml` gives its tier, or its override: `inherit`, the session model, `flash`, `flash_lite`
or `pro`. A council has no seat here: round 1 of `build-part` runs two critics, each on the
session model, as under Claude Code.

## Read a directory's `CLAUDE.md` yourself

Antigravity reads `GEMINI.md` and `AGENTS.md` files, never a `CLAUDE.md`. Before you work in a
directory, read each `CLAUDE.md` on the path from `~/Research` down to it, such as
`Packages/CLAUDE.md` and `Packages/<Name>/CLAUDE.md`. Write no `GEMINI.md` or `AGENTS.md` in the
tree. `~/.claude/CLAUDE.md` does not load: this file takes its place.

## Read the matching rule yourself

The rules below are in `~/.gemini/config/rules/`, and none loads by itself. Read the rule before
you start that kind of work:

| rule | before you work on |
|:--|:--|
| `julia-code.md` | any `.jl` file |
| `julia-tests.md` | a `.jl` file under `test/` |
| `julia-docs.md` | `docs/make.jl`, a file under `docs/src/`, or `docs/Project.toml` |
| `python-code.md` | any `.py` file |
| `changelog.md` | a `CHANGELOG.md` |
| `known-issues.md` | a `KNOWN_ISSUES.md` |
| `generated-hooks-and-workflows.md` | a file under `.githooks/`, `.github/workflows/` or `Harness/githooks/` |
| `meta-repository.md` | a `CLAUDE.md` |
| `instruction-files.md` | a `CLAUDE.md`, `SKILL.md`, `AGENTS.md`, or a `.md` file of an `agents/` or `rules/` directory |

The rule keeps the mechanism that the instructions only name, such as the formatter call and the
Aqua wrapper.

## Skills

The skills are Antigravity's own copies in `~/.gemini/config/skills/`. A file beside a skill's
`SKILL.md`, such as `build-part/evidence.md`, is read with the file tool. A skill runs on the
session model.

## There is no session scratchpad

A file that a later command reads back goes in `~/Research/.scratch/<task>/`, under a name that
carries the repository or task. `$TMPDIR` is shared by every session, so such a file never goes
there.
