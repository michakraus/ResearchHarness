## intro

This agent is ported from Claude Code. Where the text below names a Claude Code mechanism, these rules replace it:

## skills

**oh-my-pi loads the {skills} for you** before your first turn. If one of them is not in your context, read it as `skill://<name>` before you start. You may load no other skill.

## worktree

**Nothing makes a worktree for you.** oh-my-pi has no `isolation: worktree`. If your caller names an existing worktree, work in it and make none. Otherwise ask for it before anything else: in the repository your caller names, run `harness worktree add agent-<hex> --apply`, with a hex slug of your own. It makes a worktree detached at the base and prints its path. Where the text below says that your caller made the worktree, or that `pwd` is already in it, read it as the worktree that you made. Report its path.

## agent

The `Agent` tool is the `task` tool here. Ignore each instruction about `run_in_background` for an agent call.

## bash

Claude Code's sandbox does not hold this session; the global `AGENTS.md` says which sandbox does. Where the text below gives a rule that exists only because of the Claude Code sandbox or its permission matcher, the global `AGENTS.md` overrides it. The `bash` tool's default `timeout` is 300 seconds. Give a test suite, a precompile or any other long run a `timeout` in seconds that covers it, at most 3600, or `0` for no deadline. **A command that needs approval does not run in a sub-agent**: oh-my-pi has no prompt here and refuses it ("requires approval but no interactive UI available"). Return such a command to your caller, as you return a run longer than 5 minutes: the exact command, its working directory and what it is for. Do not run it in another form.

## write

**Never write to another agent.** A write to `agent://<name>` messages that agent and wakes it when it is parked; a woken agent returns the output of its earlier run, or works beside the agent that replaced it. The guard extension refuses it. Put what another agent needs in your report, and let your caller spawn a new agent.

## pr

**Your caller opens the pull request.** Where the text below says to open the pull request or to replace its body, do everything before it: stage, commit, push the branch, and write the body file. Then return one command to your caller in your report, with the body file's absolute path after `--body-file`: where the branch has a draft or an open pull request, `gh pr edit <NN> --repo <owner>/<repo>`, and where it has none, `gh pr create` with `--repo <owner>/<repo>` first and `--title '<title>'`. Name `gh pr edit for the caller` or `gh pr create for the caller` as the blocker of your verdict, and stop. The caller runs it and has the approval prompt that you do not have.
