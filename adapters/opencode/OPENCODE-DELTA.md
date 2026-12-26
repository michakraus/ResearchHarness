# OpenCode

You are in OpenCode. This file states the facts of this harness. The core rules, `RTK.md` and the
tree instructions load beside it and describe the work; this file describes the tools.

## Read the matching rule file yourself

OpenCode loads no file of `~/.config/opencode/rules/` by itself. Read the rule before you start
that kind of work:

| rule | before you work on |
|:--|:--|
| `julia-code.md` | any `.jl` file |
| `julia-tests.md` | a file under `test/` |
| `julia-docs.md` | `docs/make.jl`, a file under `docs/src/`, or `docs/Project.toml` |
| `python-code.md` | any `.py` file |
| `lean-code.md` | any `.lean` file |
| `changelog.md` | a changelog entry |
| `known-issues.md` | a `KNOWN_ISSUES.md` |
| `generated-hooks-and-workflows.md` | a git hook or a CI workflow |
| `meta-repository.md` | a directory-scoped `CLAUDE.md` |
| `instruction-files.md` | a `CLAUDE.md`, `SKILL.md`, agent or rule file |

The rule keeps the mechanism that the instructions only name: the formatter call, the Aqua
wrapper, the NFC characters with no precomposed form.

## The sandbox is `agentbox`'s

**Under `agentbox` (`AGENTBOX=1`) srt holds OpenCode** and all that it starts: it reaches only the
hosts of `network.toml`; on Linux it hides the credential files and puts a placeholder in each key
or token variable, replaced only in a request to its hosts. The shell has no GPU: run GPU code
through Kaimon — `kaimon_ex` and `kaimon_run_tests`, or `tools.kaimon.<tool>` in `execute` — never
through a shell `julia`, first or as a fallback.

**Without `agentbox` there is no sandbox.** The deny list in `opencode.jsonc` is then the only
control, a command inside a string argument escapes it, and no list limits the hosts. Treat every
command as unconfined, and where a sandbox would make a mistake survivable, ask.

A rule that exists only because of Claude Code's sandbox or its permission matcher does not bind
here: the unsandboxed programs, a `git` alone on its line, no `cd … &&`, no `git -C`, no `$?`, and
a failed `ps` read as a refusal. `ps` and `pgrep` run here.

**`external_directory` is OpenCode's own boundary.** A file tool that touches a path outside the
workspace root and outside the directories that `opencode.jsonc` allows is refused. A session
rooted at `/` has no such path.

**Pass `workdir`; do not `cd` inside a command, and do not write `..`.** OpenCode resolves the path
arguments of `cd`, `cat`, `cp`, `mv`, `rm`, `mkdir`, `touch`, `chmod` and `chown` against `workdir`,
not against an earlier `cd`. So `cd X && cat ../f` asks for `~`. Use absolute paths.

## There is no session scratchpad

A file that a later command reads back goes in `~/Research/.scratch/<task>/`, under a name that
carries the repository or task. `$TMPDIR` is shared by every session, so such a file never goes
there.

## Worktrees: ask for them

This frontend has no `WorktreeCreate` event, no `EnterWorktree` and no `isolation: "worktree"`.
Ask Claude Code's installed worktree hook for the worktree; it makes it at the location and from
the base that the tree instructions give, and prints its path. With `workdir` the repository, run:

```bash
harness worktree add <branch> --apply
```

Remove one with `harness worktree remove <path> --apply`.

## Nothing runs in the background

There is no `run_in_background`, `Monitor` or `Workflow`. A long command holds the turn until it
ends, so give it a `timeout` that covers it, or delegate it to `julia-test-runner`.

## Hooks are plugins

`plugins/rtk.ts` does RTK's rewrite through `rtk hook check`, which differs from Claude Code's hook:
it rewrites the first command of a pipeline too, so `grep -n p f | cat` stays at the cap of
`rtk grep`. For a whole search, use the `grep` tool. `plugins/guards.ts` runs the guard package of
`~/.config/opencode/hooks/guard/` on every tool call; it checks each `shell` call and each Kaimon
call. A check that would ask refuses
instead: ask the user in chat, and give the user the command. The plugin fails closed: a guard that
cannot start, exits with a status other than 0, prints no valid answer or does not answer within
10 s refuses the call, and so does a missing path list. Such a refusal names the plugin; tell
the user, and do not run the command in another form.

The same plugin's path guard refuses a `shell` command that names a path the `read` tool may not
read, such as a credential file. A refusal is final for that path: do not reach it in another
form. Change a file with the edit tool, never with `sed -i` or `perl -pi`.

## A refusal names no rule

A command that a permission rule blocks returns one line, `Permission denied: shell`, and does not
say which rule matched. Do not probe the boundary; read `opencode.jsonc`.

## This is the one `AGENTS.md`

`harness install` writes this file as `AGENTS.md` in OpenCode's configuration directory. An
`AGENTS.md` in a directory of the tree, in any letter case, takes the place of that directory's
`CLAUDE.md` with no message. Write none.

## Skills

The skills are OpenCode's own copies in `~/.config/opencode/skills/`. Load one with the `skill`
tool.

## Agents

Every agent is rendered from its source in `agents/` of the harness by `harness install`. Each that uses a Claude Code mechanism starts with an *Under OpenCode*
section that replaces it. Its skills do not load by themselves; the section names them.

**Each agent's model is in its own frontmatter**, so a spawn passes no `model:` and names no tier.
To `SendMessage` an agent, call `task` again with the `task_id` that its first call returned.
