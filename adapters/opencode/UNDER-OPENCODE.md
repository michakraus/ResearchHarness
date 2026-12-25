## intro

This agent is ported from Claude Code. Where the text below names a Claude Code mechanism, these rules replace it:

## skills

**Load the {skills} with the `skill` tool before you start.** Claude Code preloads an agent's skills; OpenCode does not. You may load no other skill.

## worktree

**Nothing makes a worktree for you.** OpenCode has no `isolation: worktree`. If your caller names an existing worktree, work in it and make none. Otherwise ask for it before anything else, in the repository your caller names, with a hex slug of your own:

  ```bash
  cd ~/Research/<Packages or Experiments>/<Repository>
  harness worktree add agent-<hex> --apply
  ```

  It makes a worktree detached at the base and prints its path. Then pass the worktree as `workdir` on every command. Where the text below says that your caller made the worktree, or that `pwd` is already in it, read it as the worktree that you made. Report its path.

## agent

The `Agent` tool is the `task` tool here. A `task` call returns when the child returns. Ignore each instruction about `run_in_background` for an agent call.

## bash

Claude Code's sandbox does not hold this session; the global `AGENTS.md` says which sandbox does. Where the text below gives a rule that exists only because of the Claude Code sandbox or its permission matcher, the global `AGENTS.md` overrides it. The `bash` tool has no background mode, and its default `timeout` is short. Every command runs in the foreground until it ends or its `timeout` expires, so give a test suite, a precompile or any other long run a `timeout` that covers it.
