@~/.omp/agent/RTK.md
@~/.omp/agent/instructions/core.md
@~/.omp/agent/instructions/research-tree.md

# oh-my-pi

You are in oh-my-pi. This file states the facts of this harness. The core rules, `RTK.md` and the
tree instructions above describe the work; this file describes the tools.

## The sandbox is `agentbox`'s

**Under `agentbox` (`AGENTBOX=1`) srt holds oh-my-pi** and all that it starts: it reaches only the
hosts of `network.toml`; on Linux it hides the credential files and puts a placeholder in each key
or token variable, replaced only in a request to its hosts. The shell has no GPU: run GPU code
through Kaimon, whose tools are the `bash` commands `mcp__kaimon_<tool>`, such as
`mcp__kaimon_ex --e '<code>' --ses <key>` — never through a shell `julia`, first or as a fallback.

**Without `agentbox` there is no sandbox.** The `bash.patterns` of `harness.yml` and the guard
extension are then the only controls, a command inside a string argument escapes a pattern, and no
list limits the hosts. Treat every command as unconfined, and where a sandbox would make a mistake
survivable, ask.

A rule that exists only because of Claude Code's sandbox or its permission matcher does not bind
here: the unsandboxed programs, a `git` alone on its line, no `git -C`, no `$?`, and a failed `ps`
read as a refusal.

oh-my-pi runs no RTK rewrite: a command runs as typed, so the rewrite facts of `RTK.md` do not
apply, and `grep` returns every match.

The approval mode is `yolo`. Every call runs without a prompt, except a command that a `deny`
pattern refuses or a `prompt` pattern asks for, in the whole or in any part of it; in `omp -p` a
`prompt` pattern refuses. The
`eval` tool is denied: run code through `bash`.

## The guard extension

`extensions/guards.ts` runs the guard of `~/.omp/agent/hooks/guard/` on each tool call. It refuses a sub-agent's write to
`agent://`. It refuses a path that the `read`
tool may not read, such as a credential file or oh-my-pi's own directory, in `read`, `grep` and
`bash`; the copies of the skills, the rules and the instructions below `~/.omp/agent/` stay
readable. It refuses an installed `~/.claude` path, `~/.omp/**` or `~/.config/**` in `edit` and
`write`. A refusal is final for
that path: do not reach it in another form. Change a file with the edit tool, never with `sed -i`
or `perl -pi`. A guard that would ask refuses instead, as does an edit of a `.githooks/`,
`.github/workflows/`, `~/.claude/skills/` or `~/.claude/workflows/` path: ask the user in chat,
and give the user the command or the change.

## There is no session scratchpad

A file that a later command reads back goes in `~/Research/.scratch/<task>/`, under a name that
carries the repository or task. `$TMPDIR` is shared by every session, so such a file never goes
there.

## Worktrees: ask for them

This frontend has no `WorktreeCreate` event, no `EnterWorktree` and no `isolation: "worktree"`.
Ask Claude Code's installed worktree hook for the worktree; it makes it at the location and from
the base that the tree instructions give, and prints its path:

```bash
cd <repository> && harness worktree add <branch> --apply
```

Remove one with `harness worktree remove <path> --apply`.

## Nothing runs in the background

There is no `run_in_background`, `Monitor` or `Workflow`. A long command holds the turn until it
ends, so give it a timeout that covers it, or delegate it to `julia-test-runner`.

## Read a directory's `CLAUDE.md` yourself

oh-my-pi loads a directory-scoped `CLAUDE.md` only on the path from the session's working
directory up towards the home directory, and only at the start. A session started in
`Packages/<Name>/` loads `Packages/<Name>/CLAUDE.md` and `Packages/CLAUDE.md`; a session started in
`~/Research` loads none of them. No `CLAUDE.md` below the working directory loads later, as it does
under Claude Code after a read. Before you work in a directory below the working directory, read
each `CLAUDE.md` on the path down to it.

`~/.claude/CLAUDE.md` does not load: this file takes its place.

## This is the one `AGENTS.md`

Write no `AGENTS.md` in a directory of the tree: OpenCode reads it in place of that directory's
`CLAUDE.md`, with no message.

## Read the matching rule yourself

The rules of `~/.claude/rules/` are installed as oh-my-pi rules. Each is listed by its name, its
globs and its description, and its body does not load. Before you work on a file that a rule's
globs match, read the rule through `rule://<name>`, such as `rule://julia-code` for a `.jl` file.
The rule keeps the mechanism that the instructions only name: the formatter call, the Aqua
wrapper, the NFC characters with no precomposed form.

## Skills

The skills are oh-my-pi's own copies in `~/.omp/agent/skills/`. Read a skill as `skill://<name>`,
and a file beside its `SKILL.md` as `skill://<name>/<file>`.

## Agents

**Each agent's model and thinking level are in its own frontmatter**, so a spawn names no model.
A council seat, and an agent that `models.toml` moves to another provider, needs that provider's
credentials: without them oh-my-pi runs the agent on your own model, with only a log warning.
A provider error ends an agent's run on its own model: rerun that agent, never on another model.

**Continue an agent by a new spawn**, with the last report as its handoff, also after an
unfinished, placeholder or empty report and where a skill says to `SendMessage`. Never write to
`agent://`: it wakes a parked agent, which returns stale output.

**Run a command that a sub-agent returns for approval**, such as the finish builder's
`gh pr edit` or `gh pr create`, or give it to the user.
