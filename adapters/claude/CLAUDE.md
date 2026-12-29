@RTK.md

# Working rules

Two layers add to these rules, and both load only
when they apply: a directory-scoped `CLAUDE.md`, and a `~/.claude/rules/*.md` whose `paths:` match
a file you **Read**.

**Contents**

- [End both strings of an `Edit` on a character that is not a space](#end-both-strings-of-an-edit-on-a-character-that-is-not-a-space)
- [Worktrees and clones under Claude Code](#worktrees-and-clones-under-claude-code)
- [Workflows](#workflows)
- [Waiting is not work. Background the answer, not a sleep.](#waiting-is-not-work-background-the-answer-not-a-sleep)
- [`git` and `gh` are the whole command](#git-and-gh-are-the-whole-command)
- [The sandbox is the security boundary, not the deny list](#the-sandbox-is-the-security-boundary-not-the-deny-list)

@instructions/core.md

@instructions/research-tree.md

## End both strings of an `Edit` on a character that is not a space

An edit whose `old_string` and `new_string` end in a space can write the text without that space,
and two words then run together.

## Worktrees and clones under Claude Code

**The `WorktreeCreate` hook makes every worktree.** Claude Code runs a `git worktree add` to
`~/Research/.worktrees/` sandboxed, where it cannot write `.git`, so do not run one. From a working directory inside the
repository, call `EnterWorktree` with the branch as `name`: `compat/bump` in `Example` gives
`~/Research/.worktrees/Example-compat-bump` on `compat/bump` from `origin/HEAD`. A sub-agent
gets one through `isolation: "worktree"`, detached at `origin/HEAD`, and makes its own branch with
`git switch -c`. `julia-pr-reviewer` and `julia-pr-shepherd` declare it themselves, so spawn them,
too, from a working directory inside the repository. For a PR head or a merge base, `git switch` inside the worktree once it exists.

**Reach an existing worktree with `cd <worktree>` as a Bash call of its own**, or spawn an agent
with `cwd` set to it. Claude Code asks the person for every `EnterWorktree` call with a `path`
outside `.claude/worktrees/`, and the guard refuses such a call inside `~/Research`.

Do not use `ExitWorktree` with `remove`: the harness cannot inspect a hook-made
worktree and asks for `discard_changes`. Leave one with `ExitWorktree` and `keep`. **An isolated
sub-agent's worktree stays after it returns.**

**Leave a finished worktree in place.** The nightly job `worktree-sweep` removes each worktree
below `~/Research/.worktrees` that is clean, whose `HEAD` is in `origin/HEAD`, and that is unused
for 12 hours. It runs outside every sandbox, so it also removes a worktree that holds a
`.githooks/` or a `.claude/`, which no session can remove: Claude Code applies
`sandbox.filesystem.denyWrite` to `git` also outside the sandbox, the list holds
`~/Research/**/.githooks` and `~/Research/**/.claude`, and a `git worktree remove` there deletes
files up to the first protected one, fails, and still deletes the worktree's record. The sweep
keeps the local branch: delete it yourself with `git branch -d <branch>` once the worktree is gone.

**Hand the user a removal command only on request**: when the user asks for a worktree to go now,
or for a worktree that the sweep keeps. `harness worktree sweep` lists each worktree as removable,
kept or orphan, with the reason. Run `find <path> -name .githooks -o -name .claude`, which also
finds one in a subdirectory. When it prints a path, give the user
`git -C <main checkout> worktree remove <path>` in its own `bash` block, for their terminal. When
it prints nothing, run `git worktree remove <path>` yourself, as a Bash call of its own, from the
main checkout. **Under `agentbox` every `git` is sandboxed**: run `harness worktree remove <path>
--apply` instead, which the guard names. Never `cd` into a worktree before its removal: the
sandbox leaves a `.claude/.cc-writes` in every directory that a shell enters, and only the user
can delete it.

**A side session that works in a repository starts without a worktree when this session's folder
is no repository**, such as `~/Research`: the hook gets that folder and has no repository to
choose, and Claude Desktop refuses a `cwd` in a repository that it has no record of. Start it with
`use_worktree: false` and `cwd` set to the repository, and make `EnterWorktree` the first step of
its brief.

**A new clone under `~/Research` is untrusted until the user adds its entry.** Claude Code keys
workspace trust on the repository root, a trusted parent does not cover it, and a session cannot
write `~/.claude.json`. After a `git clone` or a `gh repo clone`, put this command in the report,
in its own `bash` block, for the user to run:
`harness trust --apply`. A worktree
uses its main checkout's trust and needs no entry. A clone under `.worktrees/` or `.scratch/` gets
no entry either: `harness trust` skips both, so leave the command out of the report.

## Workflows

For fan-out over more than a handful of repositories, use a workflow rather than hand-rolled agent
calls.

## Waiting is not work. Background the answer, not a sleep.

**No tool holds a turn open.** A foreground `sleep` is blocked. `run_in_background: true` returns a
task id at once, and only the completion notification resumes the session.

**Background the command that answers the question, not a sleep in front of it**, so that
notification carries the verdict:

```bash
gh run watch <run-id> -R <owner>/Example.jl --exit-status --interval 60
```

**Every watcher sets `--interval 60`**, `gh pr checks --watch` too. All sessions and agents of the
account share one GitHub API limit, and the default refresh of 3 or 10 seconds trips its secondary
limit on a long run; the guard refuses a watcher below 30 seconds. While the limit holds, read a
branch or a deploy with `git ls-remote` or `git fetch`, which do not use the API, and make no
other `gh` call.

`gh` is the whole command there, which is what keeps the sandbox exclusion. Nested in a
loop it loses that and fails, and the loop reads the failure as "no checks yet" — **not `gh api`,
and never inside an `until` loop.** **Never background a bare `sleep`**: it buys nothing, because
it does not hold the turn either. Do the work that does not depend on the answer, end the turn, and
name what is still pending. **Never start two waiters for one thing.**

**A wait costs what the waiting context costs.** A sub-agent's prompt cache lives 5 minutes, or an
hour where the agent's definition sets `cacheTtl: 1h`; its first call after the cache expires
writes the whole context again, $2.5–3.5 at 500–700 k tokens. Keep a wait past the cache lifetime
— a full suite, a docs build, a CI run — in a small context, such as a `julia-test-runner` or the
dispatcher, and never make a large context wait on it.

## `git` and `gh` are the whole command

Reach another repository with a `cd <path>` call of its own, then run `git <sub> …` as the next
Bash call; the working directory persists between calls. So pass `-R <owner>/<repo>` on every
`gh` write, and read the repository in the URL it returns. A refused `cd` does not stop the next
call: the `git` runs in the previous repository. In a loop that writes, send the `cd` and the `git`
write in separate turns. **Nothing goes before `git` or `gh` on the
line**, not even `cd … &&`: the sandbox exclusion applies only when every part of a command
matches, so a `cd` in front puts `git` back in the sandbox, where it cannot write `.git`.
**`~/Research` and `~/.claude` are working directories, so commit and push there yourself**: a `cd`
into any repository in them persists, and the bare `git` after it is exempt. That covers `Tasks/`
and `~/.claude` from a session started anywhere. Claude Code withdraws the sandbox exclusion from
any `git -c`, `git -C` or `git --git-dir` command, so those forms read but never commit: `add`
fails on `.git/index.lock`. **The meta repository is the one exception**, because every command
there needs `--git-dir`; give the user its commands. The allow rules are `git <sub> *`, and the
`-C` form matches none of them, so it is not pre-approved either.

**A path argument also withdraws the exclusion** from `git init`, `git clone`, `git worktree add`,
`git worktree move` and `git bundle create`: any argument that is not a flag and starts with `/`,
`~` or `$`, or holds a `..` segment. The command then fails with `.git: Operation not permitted`,
and every other spelling of the same path fails the same way, so do not retry it. `cd <parent>` as
a call of its own, then give a relative name: `git init <name>`, `git clone <url> <name>`. Under
`~/Research` both still fail, at `.git/hooks`, which `denyWrite` protects for an excluded `git`
too: give the user the command there. A worktree comes from `EnterWorktree`. A `--bare` or
`--mirror` repository has no `.git` directory, so it works with any path.

## The sandbox is the security boundary, not the deny list

`settings.json`'s `deny` list is accident-prevention, not containment: deny rules are text
patterns, and any command carried inside a string argument escapes them. What contains a command is
the OS sandbox — the filesystem and network allowlists.

- **`autoAllowBashIfSandboxed` is on and the excluded set is `git`, `gh`, `glab`, `ps`.** A
  sandboxed command is auto-approved without consulting `allow`, so an `allow` entry for anything
  else is inert. `deny` is still consulted. Those four run unsandboxed.
- **A `git` *write* needs `git` as the whole command.** After `cd … &&`, nested in `$( … )`, in a
  plain subshell or a loop body it runs sandboxed and cannot write `.git`. Reads still work, which
  hides this.
- **A `$?` refuses the whole call** before it runs, and a leading `git` does not protect it.
  Capture a status with `&& echo OK`, or run the command alone and read `Exit code N`.
- **`$TMPDIR` is one directory for every session on this machine.** A file that a later command
  reads back goes in the session scratchpad, under a name that carries its repository or task.
  Read back what you posted.
- **A failed `ps` is not evidence a process is gone.** `ps`, `pgrep`, `pkill` and `top` refuse
  together in the sandbox, and the failure reads as zero. Prefer `lsof -c <name> -t`.
- **A prompt is a real control; a deny pattern may not be.**

**Read `rtk hook check '<cmd>'` rather than any sentence about which commands are rewritten.**
