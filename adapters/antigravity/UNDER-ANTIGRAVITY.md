## intro

This agent is ported from Claude Code. Where the text below names a Claude Code mechanism, these rules replace it:

## skills

**Activate the {skills} before you start.** Claude Code preloads an agent's skills; Antigravity does not. You may activate no other skill.

## worktree

**Nothing makes a worktree for you.** Antigravity has no `isolation: worktree`. If your caller names an existing worktree, work in it and make none. Otherwise make it yourself before anything else, in the repository your caller names, with the `/usr/bin/env -i … worktree.py add` line of the global `GEMINI.md`, word for word, and a short slug of your own. Where the text below says that your caller made the worktree, or that `pwd` is already in it, read it as the worktree that you made. Report its path.

## agent

The `Agent` tool is `invoke_subagent` here, with the agent's name as `TypeName` and your brief as `Prompt`. Where the text below says to `SendMessage` an agent, make a new `invoke_subagent` call with its last report as the handoff.

## background

**Run every command and every subagent in the foreground.** Antigravity has no `run_in_background`: ignore each instruction about it, and let each call end before you go on.

## mcp

**Call a Kaimon tool through `call_mcp_tool`**, with `ServerName` `kaimon`, `ToolName` the tool's name and its arguments as `Arguments`: `mcp__kaimon__ex` in the text below is `call_mcp_tool` with `ToolName` `ex`.

## pr

**Your caller opens the pull request.** `gh pr create` and `gh pr edit` can need a grant. Where the text below says to open a pull request or to replace its body, do everything before it: stage, commit, push the branch, and write the body file. Then return one command to your caller in your report, with the body file's absolute path after `--body-file`: where the branch has a draft or an open pull request, `gh pr edit <NN> --repo <owner>/<repo>`, and where it has none, `gh pr create` with `--repo <owner>/<repo>` first and `--title '<title>'`. Name `gh pr edit for the caller` or `gh pr create for the caller` as the blocker of your verdict, and stop. The caller runs it.

## git

**Run `git -C <worktree> …` as the whole line.** Antigravity's guard lifts `git` out of the sandbox only when the line holds no pipe, no redirection, no `cd` and none of the refused characters: a `#` or a non-ASCII character anywhere, a `$`, `!`, backtick or backslash outside single quotes, or a glob or brace outside quotes. Use the options of `git` to shorten its output. Where the text below says `git archive <base> | tar`, read the files of the base with `git -C <worktree> show <ref>:<path>`. This rule replaces each `cd <worktree> && git …` and each "never `git -C`" of the text below.
