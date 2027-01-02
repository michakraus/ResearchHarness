# Guard hooks

A permission rule matches the text of a tool call against a pattern. Some mistakes need more than
a pattern: the parsed command, the working directory, the state of a worktree, or the form of a
token. A guard hook is a program that reads the tool call before it runs and answers with code. It
refuses the call with a reason that tells the agent what to do instead, asks you, or lets the
call run. So a guard catches a mistake and also teaches the next command. Like the permission
lists, a guard prevents accidents and is no boundary ([The security model](security-model.md)).
[Git safety](git-safety.md) groups the guards of `git` and `gh` by the step of the work.

A hook is a program that the frontend runs at a fixed event, for example before a tool call or
at the start of a session. The frontend sends the event as JSON on standard input. A `PreToolUse`
hook runs before a tool call and can refuse it: exit status 2 refuses the call and shows the hook's
standard error to the model, and an `ask` decision on standard output shows a prompt to the user.
The hooks of this page use the Claude Code events `PreToolUse`, `PostToolUse`, `SessionStart`,
`UserPromptSubmit`, `PermissionRequest`, `WorktreeCreate` and `WorktreeRemove`.

The sources are in `hooks/`. `harness install --apply` copies them to `~/.claude/hooks/`.
Claude Code calls them through the `hooks` section of its settings, which
`harness install --apply` writes from `settings/settings.proposal.json`. On every tool call,
Claude Code runs one program, the guard package `hooks/guard/`, which holds every check of a tool
call, in a group of its own. Antigravity runs the same package,
with `--from antigravity`, on every tool call. oh-my-pi runs it with `--from omp` through its guard
extension `adapters/omp/guards.ts`, and OpenCode with `--from opencode` through its plugin
`adapters/opencode/plugins/guards.ts`, on every tool call. Each of the three frontends runs its own
copy of the package, which `harness install` writes below `hooks/guard/` in its directory:
`~/.gemini/config/hooks/guard/`, `~/.omp/agent/hooks/guard/` and `~/.config/opencode/hooks/guard/`.
Each hook still has one source.
`hooks/probe.py` holds the test cases of the hooks, and `harness test` runs it.

`harness install --apply` writes the command of each Python hook, in `~/.claude/settings.json`
and in Antigravity's `hooks.json`, as the absolute path of the interpreter of the harness's Python
environment, then the hook's path, each one shell word, quoted where the path holds a space. So a
hook runs on the environment's Python, not on the `python3` that comes first on the `PATH`. Each
Python hook keeps the shebang `#!/usr/bin/env python3`, for a run by hand such as the examples on
this page. When the environment is missing, the command of a hook fails to start, with exit
status 127. Claude Code reads an exit status other than 2 as a hook error that does not refuse
the call, so under Claude Code such a hook fails open while the environment is missing. The
guard's command ends in `|| exit 2`, so a guard that cannot start refuses the call. Antigravity
reads a handler that prints nothing as a block.

The hooks prevent accidents. They are not a security boundary: each one reads the text of a
command. [The security model](security-model.md) says what they stop and what they do not stop. The
page groups the hooks: first the guard package and its checks, then `edit-scope.py`, then
`worktree.py` and the session hooks, and last the probe.

## The guard package

The guard is one program in `hooks/guard/` that decides a tool call before it runs. Claude Code
runs it as a `PreToolUse` hook on every tool call, with the matcher `*`, in a group that runs
nothing else, with the command `<python> ~/.claude/hooks/guard --from claude || exit 2`. No other
group runs the guard, so each call starts it once; the `Bash` group runs `rtk hook claude` and
`kaimon-note.py`. Antigravity runs its copy as a `PreToolUse` hook on every
tool call, with the command `<python> ~/.gemini/config/hooks/guard --from antigravity`;
[the adapters page](../components/adapters.md) describes its answers. The plugins of oh-my-pi and OpenCode run
`<python> <their directory>/../hooks/guard --from omp` or `--from opencode` on every tool call,
with the interpreter that `guard-paths.json` beside them names under `python`; they send the event
as JSON and apply the answer `{"block": …, "reason": …}`.

A table for each frontend, `frontends/claude.py`, `frontends/antigravity.py`, `frontends/omp.py`
and `frontends/opencode.py`, turns the payload into a neutral call: the action, the command, the
paths, the paths below which the call reads, the working directory and the caller. The tables of
Antigravity, oh-my-pi and OpenCode also run the path-list check `path_list.py`, which reads the
frontend's `guard-paths.json`; Antigravity's table runs the lift check `sandbox_lift.py` on a shell
call that it does not deny, which lifts a command out of the sandbox only where the line matches a
closed grammar and Claude Code's sandbox rule lifts it. One module per check reads that call: the
staging, write, sandbox, `gh api`, `gh pr create`, `gh` watcher, agentbox worktree, GPU shell, rm, archive, git write, push
deletion, no-verify, web, token, Kaimon and directory checks below. Each check gives `deny`, `ask`, `allow` or `pass` with a reason. The
guard answers the first of `deny`, `ask`, `allow` and `pass` that a check gives, with that check's
reason, in the form of the frontend: for Claude Code exit 2 with the reason on standard error for
`deny`, a JSON decision for `ask` and `allow`, and no output for `pass`. On macOS,
[the launcher check](#the-launcher-check) first refuses every call of a Claude Code, OpenCode or
oh-my-pi session outside `agentbox`, before the table reads the payload, except a Claude Code
session in the Code tab of the desktop app or in `claudex` with its own sandbox on, which passes;
in any other session, no check reads a tool that the table does not name, and the call goes on
when the table can read the payload.
oh-my-pi and OpenCode cannot ask the user from a plugin, so their tables answer an `ask` as a
block whose reason tells the model to ask the user in chat; `plugin.py` holds what the two tables
share: the reading of the message, the size check of the command and the answer.

The directory check asks before a session leaves `~/Research`, or removes a worktree. A
`change_directory` or `request_directory` call of the Claude desktop app passes when the path
resolves inside `~/Research`, after `~`, `..` and symbolic links. An `EnterWorktree` call with a
`path` that resolves inside `~/Research` passes only when the path is in a repository's
`.claude/worktrees/`; the check refuses any other such path. Claude Code asks the person for every
`EnterWorktree` path outside `.claude/worktrees/`, as a safety check that neither a hook's `allow`
nor auto mode approves. The worktrees here are in `~/Research/.worktrees/`. The refusal names
the call that needs no prompt: `cd <path>` as a Bash call of its own. An `EnterWorktree` call with
only a `name` passes, because `worktree.py` then decides the place. An `ExitWorktree` call passes
only with `action: "keep"` and no `discard_changes`. Every other such call gets an `ask` decision.

The guard fails closed. It refuses a payload that is not UTF-8 or not a JSON object, or that has
no `tool_name`; for a tool that it checks, a `tool_input` that is no object, a `Bash` call without
a command, and a command of more than 1 MiB. Claude Code's guard reads the whole payload before
its table, so it also refuses, for every tool, including one that no check reads, a payload that
nests deeper than 200 or holds an integer of more than 4300 digits. A check that must resolve a path against the working
directory refuses the command when the payload names none. A guard that raises refuses the call
with the error. The checks read a command without
`shlex`: a `#` inside a word, a backslash-newline, a quoted operator and a redirection with no
blank after a separator or a parenthesis, as the `>` of `true;>/dev/null rm x`, are read as the shell reads them,
and a quoted operator, a joined line or a reserved word after a redirection is also
read the other way, so that none of them hides a part of the command. The checks that look for a program, the staging, write, `gh api`,
`gh pr create`, watcher, GPU, rm and archive checks, read each simple command from its command
word on (`shell.commands`): after the reserved words `!`, `{`, `if`, `then`, `elif`, `else`,
`while`, `until` and `do`, each unquoted (a quoted or escaped `"!"` or `\{` is a program, as for
the shell), after the assignments, and after each wrapper with its options, such as
`env`, `sudo`, `time`, `timeout`, `nice`, `nohup`, `exec`, `command`, `xargs` and `rtk`. The body
of `( … )`, of `$( … )` and of backticks is a command of its own, the target of a redirection is
no word, the string of `env -S` and the script of `trap` are read as scripts, so
`trap 'rm -rf ~/Research' EXIT` meets the rm check, and a program name counts in any case, since
macOS runs git for `GIT`. `tests/guard/corpus.jsonl` holds the decision of each payload that
the probe checks, and each difference from the base's hook scripts and plugin checks, with its
reason. A check of a shell
command reads each path through `hooks/guard/paths.py`, which reads each directory and name once
in each mode and asks each directory once whether it holds a `.git`; every check and every reading
takes the walk of a word from one memo; the write check asks git once per work tree. A probe case
finds no file-system read elsewhere in the package but a few named ones, which read once per
process or one path of a directory call. The probe counts the reads of ten commands of 1 MiB
(a long `cd` word, many `rm` operands, many `git init` outside a work tree), each at most two or
three reads per distinct name of the command plus a constant. Its group `mib` gives the
seconds of each timed command of 1 MiB, and no verdict depends on them. Test it from `hooks/`
with the environment's interpreter, which is Python 3.14; the guard exits with status 2 on a
`deny`:

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"git add -nA"},"cwd":"/"}' | ~/.local/share/research-harness/python/bin/python guard --from claude
```

### The staging check

`no_blind_stage.py` refuses a `git add` that stages more than the paths it names, on each shell
call of every frontend.

It finds each `git add` as a simple command of its own. It refuses `-A`, `-u`, `--all`,
`--update`, `--no-ignore-removal`, a short-flag cluster that holds `A` or `u`, and the pathspecs
`:/` and `.` in each spelling that names the working directory, such as `./`, `./.` and `.//`. The
flag cluster is the reason for the check: a deny glob cannot
match `git add -nA` without also matching a file name that holds an `A`. The refusal tells the
model to stage its paths by name.

### The write check

`no_shell_file_write.py` refuses a shell command that writes a file in a git working tree, on
each shell call of every frontend.

It refuses a redirection such as `>` or `>>`, `tee`, an in-place flag cluster of `sed`, `perl` or
`awk`, and a `python3 -c` or a Python heredoc that opens a file to write. It resolves each target
against the working directory and each `cd` of the command. A target under a scratch directory
passes: `$TMPDIR`, `/tmp/`, `/private/tmp/`, `/var/folders/`, `/dev/` or `~/Research/.scratch/`.
In a git working tree, every file is refused unless git ignores it. Outside one, only a file with
a source suffix such as `.jl` or `.md` is refused. A quoted `>` is text, not a redirection. The
refusal tells the model to use the `Edit` and `Write` tools. It does not see a target that the
shell computes, a Julia one-liner, or a writer inside a string argument such as `perl -e`.

### The sandbox check

`sandbox_semantics.py` refuses a command whose shape makes the Claude Code sandbox give a false
result. Claude Code runs the whole check. Antigravity, oh-my-pi and OpenCode run its working-tree
check alone on each shell call, and Antigravity's lift check reads the same rule to decide whether
a command runs inside or outside the terminal sandbox.

The settings let a command run outside the sandbox only when every part of it starts with `git`,
`gh`, `glab` or `ps` and no part redirects a file. A sandboxed `gh` cannot read its token, and
a sandboxed `git` cannot write `.git`. The failure then looks like a negative result or a login
prompt. The check refuses four shapes:

- a `gh`, `glab` or `git` write inside `$( … )`, backticks or a loop;
- a top-level `gh`, `glab` or `git` write in a command that is not exempt, for example after
  `cd other &&`, or a `gh` command that holds a backtick or `$(`;
- a `$?` in a command that runs sandboxed;
- a path argument of `git init`, `git clone`, `git worktree add`, `git worktree move` or
  `git bundle create` that starts with `/`, `~` or `$`, or holds `..`.

It also refuses a `git init` or `git clone` whose target is inside a git working tree: the
working-tree check. It follows each `cd` and `pushd` of the command to find the target, as the
rm check does: `CD` or `env cd` leaves the directory as it is, and after a `cd` that can fail,
past the end of a sure `cd`'s `&&` list or `if`, or after a `cd` that follows `command` or `time`,
the check reads the target in both directories. A `pushd` with no operand swaps the top two
directories. It follows at
most 4 directories; past that, it keeps an unknown directory among the 4 so the check fails
closed. Under Claude Code a
`cd` outside the agent's working directories is reset before the next call, so such a command runs
in the agent's root and leaves a repository in another working tree. Each refusal gives the form
that works, for example a separate Bash call.

**Antigravity's lift check lifts one more line**, which Claude Code's rule keeps inside: the
installed worktree hook's `add <name>` or `remove <path>`, exactly

```text
/usr/bin/env -i -C <repo> HOME=<home> PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin <home>/.local/share/research-harness/python/bin/python -E -s <home>/.claude/hooks/worktree.py add <name>
/usr/bin/env -i -C <repo> HOME=<home> PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin <home>/.local/share/research-harness/python/bin/python -E -s <home>/.claude/hooks/worktree.py remove <path>
```

with `<home>` the guard's home directory written out, single spaces, and one argument of letters,
digits, `.`, `_`, `-` and `/`. `-C <repo>` is optional: an absolute path of the same characters,
in which `env` runs the hook. The main agent's `run_command` has no `Cwd`, so this option is how
it names the repository; a sub-agent can also set its `Cwd`. A `-C` in any other place, a second
`-C` or a relative directory keeps the line inside. A `~`, a `$`, a quote, a `cd`, another assignment, a redirection, a
pipe, a second command or a second argument keeps the line inside, and so does any other
interpreter or hook path, another `HOME` or `PATH`, a missing `-i`, `-E` or `-s`, and `sweep`. The
lifted call runs with the environment of the agent's process. `env -i` clears every inherited
variable, so no `PATH`, `HOME`, `XDG_CONFIG_HOME` or `GIT_*` reaches the hook's `git`; `-E` makes
the interpreter ignore the `PYTHON*` variables, and `-s` the user site directory. The `PATH` is
that of the nightly sweep. The lift also needs a new shell for each call: a shell that persists
between calls keeps a function or an alias that an earlier call defines, and a function named
`/usr/bin/env` would run in place of the program, outside the sandbox. Antigravity, the app and
`agy` alike, runs each `run_command` in a new shell: a probe that exports a variable and defines a
function in one call finds neither in the next. Antigravity has no worktree hook, and the sandbox
of its terminal denies the writes to `.git` and `.githooks` that a worktree needs. Its sandbox
mounts only the workspace and the paths that a grant names, so it cannot write the hook or the
interpreter. With the new shell of each call, the lifted program is the installed one. The hook
takes its working directory from `-C`, else from the call's `Cwd`, and checks the name, the path
and the repository itself: a directory outside the repositories below `~/Research` is refused.
The Antigravity adapter grants exactly the lifted line with one `command(regex:…)` allow rule, so
the app runs it with no prompt, as Claude Code runs its `WorktreeCreate` hook; a line that the
lift keeps inside matches no such rule.

**Antigravity's table refuses a git line that the lift keeps inside**: a line with a top-level
part that `git` leads, after any assignment or directory. Its sandbox mounts only the workspace, so
git there cannot read `~/.gitconfig`. The reason names `git -C <repository> …` as the whole command;
[the adapters page](../components/adapters.md) gives the rule in the section on
`antigravity/adapter.py`.

### The `gh api` check

`gh_api_writes.py` asks before a `gh api` write that is not a review, a comment or one of the few
other writes below, and refuses a remote delete, on each shell call of every frontend.

It finds each `gh api` and `glab api` call as a simple command, also behind `env`, an assignment,
`rtk` or `sudo`, and determines the HTTP method in the same
way as `gh`: `-X` or `--method`; otherwise POST when a body flag is present; otherwise GET. It reads
a word of one-letter flags as `gh` does, so `-iX PUT` and `-iXPUT` are `-i -X PUT`. A GET,
a HEAD and a `search/…` endpoint pass. It refuses a DELETE from `gh api` or `glab api`. A call
with a one-letter flag that the check does not know asks. Any other `glab api` call passes. A
review, an inline comment, a reply, a comment on a pull request, an issue or a commit, an edit
(PATCH) of an inline or an issue comment, and a new pull request or
issue (POST `…/pulls`, `…/issues`) pass in a repository of an own organisation, so the review
agents can post there, and an agent can open a pull request through the REST API when GraphQL,
which `gh pr create` uses, fails. The endpoint must be `repos/<owner>/<repo>/…` with an `<owner>` of the profile's `org` list,
compared without case, and the call must name no `--hostname`; the check does not read
`GH_HOST`, so a host that the environment names is beyond its reach. The same write to any other
repository asks, because an agent can post a secret in a comment on any public repository. It
also asks when the check cannot read the repository: a placeholder such as `{owner}`, an owner or
a repository name with a character that GitHub does not allow in it, such as a `%`, and a
repository `.` or `..`. The check reads the endpoint as `gh` gets it, without percent-decoding. A
GraphQL query passes when it holds no mutation, or when each mutation is a review or comment
operation, in any repository: its node IDs name no repository that the check can read. Every
write that this section does not pass gets an `ask` decision, and the user sees a prompt. An edit
of a comment outside an own organisation also asks, because the token can edit other people's
comments there.

Two more writes pass in a repository of an own organisation, under the same conditions: a PUT of
`…/pulls/<n>/update-branch`, which merges the base branch into the pull request as
`gh pr update-branch` does, and a POST of `…/actions/runs/<id>/force-cancel`, as
`gh run cancel --force` does. `<n>` and `<id>` must be digits. A POST of `markdown` passes with no
`--hostname`: GitHub returns the text as HTML and stores nothing.

A call that would pass asks when an unquoted expansion can add a flag that the check does not see,
as `{-X,DELETE}` adds a method. In a review, a comment or another write of the two paragraphs above,
except the Markdown POST, that is any unquoted `$`, backtick, `{`, `*`, `?` or `[`, also in the value of
a flag: the shell can split `-f body=$B` into more words. Quote the value, as in `-f body="$B"`, or
write the body to a file and pass `-F body=@<path>`. A body in quotes can hold any of these characters.
In any other `gh api` or `glab api` call, only a word that starts with an unquoted brace list asks. A
variable in a read passes, as in `gh api repos/$r/pulls`, although `$r` could hold a flag, because such reads are
common. The check reads each word up to its first quote or escape, so it does not see an expansion
after a quote in the same word, as in `""{-X,DELETE}`. It also does not see a flag after an unquoted
`$(…)` in a read, as in `gh api repos/$(cat r)/pulls -X DELETE`, or the words that `xargs` adds.

The check also reads a call that `find` runs with `-exec`, `-execdir`, `-ok` or `-okdir`, and one that
`parallel` runs, also when the command of `parallel` is one quoted word. It puts each input after `:::`
where `parallel` puts it: in place of `{}`, after a command with no `{}`, or as the command itself. With
several `:::` lists it reads each combination, and puts the input of list `n` in place of `{n}`. It stops
after about 250,000 characters, which all `parallel` commands of the call share: the commands that they
run, and the inputs of each combination of several lists. A call with more than that asks when its text
holds `gh` or `glab`, also inside a word such as `height`, and also when each of its commands is a read,
unless the check finds a DELETE. After the stop it still reads each call outside `parallel`, and the
command of each `parallel` without its inputs. The check does not read the
inputs of a file (`::::`) or of standard input, and it does not follow an option that changes how
`parallel` splits or places an input, such as `-N`, `--colsep` or `-I`. A call that `find` or `parallel` runs asks when it needs a query file or an `--input`
file that the check would have to read. The check does not see a call behind another program that runs a
command, such as `fd -x` or `watch`, or behind a `parallel` that `find` runs.

A PATCH of `…/pulls/<n>` passes under the same conditions when `title` and `body` are its only
fields, so an agent can edit a pull request where `gh pr edit` fails. The fields are those of the
body flags, or of the JSON object in the file of `--input`, which the check reads as it reads a
query file (below). A PATCH with another field, such as `state` or `base`, with a query string in
the endpoint, or with both body flags and `--input` asks. One with `--input` also asks when the
command has another part, which can replace the file without naming it. So does a PATCH in a command
that is not plain text, because the shell can expand a word such as `$X` or `{-f,state=closed}` into
another field. Plain text holds no character outside ASCII, no redirection but `2>&1`, no `$`, backtick,
backslash or `!` outside single quotes, and no brace, glob or newline outside quotes. `gh` must also
be the first word of each part of the command that names it: a PATCH in the script of `sh -c` or
`eval`, or behind `env` or `xargs`, asks. A merge and the dismissal of a review still ask.

The check reads a GraphQL query where `gh` reads it: the text of `-f query=…`, which `gh` sends as
it is; the file of `-F query=@<path>`; and the string `query` of the JSON object in the file of
`--input <path>`. A relative path resolves against the call's working directory. A query that the
check cannot read asks: a relative path in a call with no working directory, or in a command with
a `cd`, `pushd` or `popd`; a file whose name a word of another part of the command holds, because
that part can write the file before `gh` reads it, as `cp other.graphql q.graphql && gh api graphql
-F query=@q.graphql` would; any shell output redirection to a file other than `/dev/null`,
which could refer to the request file under a different name; standard input (`-`); a path that
names no regular file; a file that is not UTF-8; an `--input` that is no JSON object with a string
`query`, or whose path starts with `~` or `=`, which a shell can expand to another path; and a call
with more than one query. So write the query file in a call of its own. The check reads the file before `gh`
runs, so a file that another process changes in between is not the file that it decided on.

A Git Data write in one of the user's own organisations also passes: a POST to
`repos/<owner>/<repo>/git/blobs`, `git/trees`, `git/commits` or `git/refs`. These calls make a new
branch, as a `git push` of a new branch does. The `git/refs` endpoint only creates a ref. A PATCH
of `git/refs/<ref>` can move a branch by force, so it still asks. The own organisations are the
`org` list of the profile: the file that `RESEARCH_HARNESS_PROFILE` names, else
`~/.config/research-harness/profile.toml`. The check compares the owner without case, and reads
the profile once per process. A call with `--hostname` asks. The check fails closed: when the
profile is missing, cannot be read, is not UTF-8 TOML, or has no `org` list of strings, the write
asks. Every frontend runs the guard with the user's `HOME` and environment, so each one finds the
same profile.

### The `gh pr create` check

`gh_pr_create.py` decides a `gh pr create` by the repository that it names, on each shell call of
every frontend. It finds each `gh pr create` call and each call of its alias `gh pr new` as a
simple command, also after assignments such as `GH_REPO=…`, and reads every value of `-R` and
`--repo`, in the forms `-R x`, `-Rx`, `-R=x`, `--repo x` and `--repo=x`, also at the end of a
cluster of one-letter flags such as `-dR x`. The value of another flag that takes one, such as
`--title`, is not a flag.

A call with no `-R` or `--repo` is refused: `gh` then opens the pull request in the repository
that the checkout or `GH_REPO` names, which the command does not show. The reason tells the agent
to add `--repo <owner>/<repo>`. A call with a value that is not `<owner>/<repo>` of an own
organisation asks: another owner, a value with a host, and any value when the profile gives no
own organisation. The check reads every value, not only the last one that `gh` takes, so a second
`--repo` cannot send the call elsewhere. A call whose every value names an own organisation
passes, so the `allow` rules let it run: `gh pr create -R <org>/*` and `--repo <org>/*`, first or
after other arguments. No `allow` rule names the alias `gh pr new`, so Claude Code asks for it.
The own organisations are those of the `gh api` check.

The check also reads the body of the pull request, which a reader on GitHub sees: the value of
each `-b` and `--body`, and the text of the file of each `-F` and `--body-file`, in the same forms
as `--repo`. It denies a body that holds a local path, `/Users/`, `~/` or a path that starts with
`Tasks/`, or a closing keyword before an issue: `close`, `fix` or `resolve` in any form and any
case, an optional `:`, then `#<n>` or `<owner>/<repo>#<n>`. A closing keyword closes the issue at
the merge, whatever the sentence says, so write `relates to #<n>`. The reason names the first
hits. A line of the body that is exactly `<!-- pr-text: allow local paths -->` or
`<!-- pr-text: allow closing keyword -->` allows that kind; GitHub does not show the comment.

The check denies a body file that it cannot read: a path that names no regular file or a file
that is not UTF-8; a relative path where the call names no working directory, or where the
command holds a `cd` or `pushd`, which can move the directory that `gh` reads it from; and a path
that the shell expands, as `$D/b.md`. With `--body-file -`, `gh` reads the body from stdin: the
check reads the whole command, a heredoc included, as the body, and denies a command that holds
no heredoc, since a pipe can feed a text that the command does not show. `--fill`, a template and
an editor give a body that the command does not show; the check reads none of them.

Under oh-my-pi, no pattern of `harness.yml` prompts for `gh pr create`, so the call runs under
`yolo` also inside a pipe or after `&&`, and the guard extension refuses it or blocks it with the
reason to ask the user.

### The `gh` watcher check

`gh_watch_interval.py` refuses a `gh` watcher that polls the GitHub API faster than once every
30 seconds, on each shell call of every frontend. A watcher is a `gh run watch` call or a
`gh pr checks` call that enables `--watch` (ignoring `--watch=false`, `0`, `f`, `F`, `False` or
`FALSE`, and stopping option parsing at `--`), as a simple command, also after assignments such as
`GH_REPO=…`. The check reads
the last value of `-i` or `--interval` before `--`, in the forms `-i 60`, `-i60`, `-i=60`,
`--interval 60`, `--interval=60` and clustered short flags such as `-wi 60` and `-wi60`, because
`gh` takes the last one.

A watcher with no interval is refused: `gh run watch` then refreshes every 3 seconds and
`gh pr checks --watch` every 10 seconds. A watcher whose interval is not a decimal whole number
without leading zeros of at most 18 digits and at least 30 seconds is refused too (`gh` parses
leading-zero numbers as octal). The reason tells the agent to add `--interval 60`. Each refresh
makes several API calls, and all sessions and agents of one account share one rate limit. A
watcher on a run of half an hour at the default interval makes thousands of calls and trips
GitHub's secondary rate limit; after that, the REST Actions endpoints answer 403 for every session
of the account until the limit lifts. `git ls-remote` and `git fetch` do not use the API, so they
still read a branch, a tag or a `gh-pages` deploy.

### The agentbox worktree check

`agentbox_worktree.py` refuses `git worktree add`, `move` and `remove` on each shell call of every
frontend, when `AGENTBOX` is set in the guard's environment. Under `agentbox` every `git` runs
inside `srt`, whatever `sandbox.excludedCommands` says, and `srt` denies writes below every
`.githooks`. A `git worktree remove` there deletes the files up to the first one below
`.githooks`, fails, and still deletes the worktree's record below `.git/worktrees/`: the rest of
the directory stays, and no `git worktree` command knows it. The reason names
`harness worktree add <branch> --apply` or `harness worktree remove <path> --apply`, which ask
the worktree broker outside `srt`. In Claude Code's table the check runs before the sandbox
check, so an `add` or `move` with a path argument gets this route, not that check's. The check
finds a
`git` call after an assignment, after `cd … &&`, with `-C`, with a redirection before its
subcommand, spelled `GIT`, and in the script of `sh -c`, `bash -c` or `eval`. The variable is no boundary: the check only sends a call that would fail to
the route that works.

### The GPU shell check

`gpu_shell.py` refuses a shell `julia` run that names a GPU package, on each shell call of
oh-my-pi and OpenCode, when `AGENTBOX` is set in the guard's environment. Under `agentbox` the
shell has no GPU, so such a run cannot answer and only delays the route that works. The reason
names that route in the form of the frontend's Kaimon tools: for oh-my-pi
`mcp__kaimon_start_session --project-path <project> --private` and then
`mcp__kaimon_ex --ses <key> --mt --e '<code>'`, for OpenCode the tool `kaimon_start_session` with
`project_path` and `private` true and then the tool `kaimon_ex` with `ses`, `mt` true and `e`. It
says that when Kaimon does not answer, the agent reports the failure and stops, with no shell route
first or as a fallback. The tables of Claude Code and Antigravity do not run the check.

A simple command runs `julia` when its command word has the name `julia`, also as a path such
as `~/.juliaup/bin/julia`, read as the other checks read a command word; `command -v julia` runs
nothing. The check reads such a command also in the script of `bash -c` and of `env -S`, behind a
redirection, a `!`, a group or a compound command, and inside `$( … )` or backticks. Once the
command has a `julia` part, the
check refuses it when the command's whole text holds a GPU word, so a heredoc's body and a pipe
into `julia` count too, and so does a word of another command: the reason of
`grep -n Metal Manifest.toml && julia --version` says to run the two commands as two calls. The
GPU words are `Metal`, `CUDA`, `AMDGPU`, `oneAPI`, `oneArray`, and the names that start with `Mtl`,
with `Cu` and an upper-case letter or with `ROC` and an upper-case letter, as whole words and
case-sensitive: `Metalhead` and `metal` are none. The check also reads the first 1 MiB of each
`.jl` file that a `julia` part names, a leading `~` expanded and a relative path taken against the
call's working directory. It opens a file without blocking and reads it only when it is a regular
file, so a FIFO or a directory adds nothing, and neither does a file that is missing or cannot be
read. It follows no `include` and no `cd` before a relative script path (K193), and it passes a
shell `Pkg.test` of a package with a GPU dependency (K192). The variable is no boundary: the check only sends a call that cannot
work to the route that works.

### The rm check

`rm_scope.py` refuses a recursive `rm` outside the scratch zones, and asks before a `git rm`
outside a worktree or a `git merge` outside a worktree and off a non-default branch of an
own-organisation checkout, on each shell call of every frontend.

It follows the working directory through each `cd` and `pushd` and resolves each operand. Only
the shell's own `cd` moves it: `cd`, also after `builtin` and after zsh's `noglob`, `nocorrect`
and `-`. `CD`, `/usr/bin/cd`, `env cd` and
`sudo cd` run the program `/usr/bin/cd` in a child, so the directory stays. After `command`,
bash runs its own `cd` and zsh the program; after `time`, both shells run their own `cd`, and
after a quoted `"time"`, which the check reads as the same word, the program. So the check reads
the commands after either wrapper in both directories. The same holds for a `cd` that can fail.
A `cd` is sure only for the commands that run after it succeeds: the rest of its `&&` list, as in
`cd x && rm -rf y`; every command after `cd x || exit` outside any `{ … }`, `if`, loop, `case`
or function body, since the shell stops when it fails, unless a function of the command shadows
`exit` or `cd` (K212); and
the commands of `if cd x; then … fi` up to the `else`, `elif` or `fi`. A quoted or escaped
reserved word, as `"}"`, `\fi` or `''done`, opens and closes no group, `if` or loop: the shells
run it as a program, so `false && { true; "}"; cd x || exit; }; rm -rf y` runs the `rm` where
the shell was, and the `cd` is not sure. The same holds for bash for a reserved word after a
redirection in its part, as the `}` of `{ true; >/dev/null }` or the `fi` of `2>&1 fi`: bash
reads a reserved word only where a command word can stand and runs it as a program, while zsh
runs the redirection as a command of its own and reads the word as reserved. The check reads such
a command both ways and answers the stronger decision, so
`false && { true; >/dev/null }; cd x || exit; }; rm -rf y` is refused. For any other command, the
check reads the directory before the `cd` too: after `cd x; rm -rf y`, after the end of the `&&`
list in `cd x && true; rm -rf y`, `cd x && true || rm -rf y` and `cd x && true & rm -rf y`, and
after the parenthesis of `(cd x && true); rm -rf y` closes. `|| return` makes no `cd` sure: bash
goes on after a `return` outside a function. Nor does `|| (exit 1)`, which ends only a subshell.
A `cd` that `!`, `||` or a pipe comes before, as in `! cd x`, `true || cd x` or `echo | cd x`, is
never sure: `!` turns its failure into success, the shell can skip it, and bash runs a pipeline's
commands in a child. Nor is the `cd` of zsh's short function definition, as in
`f() cd x && rm -rf y`, `f() ; cd x`, `function f; cd x` or `env() cd x`: zsh defines `f` and
runs no `cd`, and runs `rm` where the shell was; an anonymous `() cd x` runs at once and can be
sure. After a name and `()`, the body is the next command, so the `cd` of `f() X=1; cd x` runs;
after `function` and a name, it is the whole next `&&` or `||` list, so no `cd` of
`function f; true && cd x || exit` or `function f; (true; true) && cd x || exit` runs. A body
that holds a compound command or a backtick, as in `f() { true; }` or
`f() if true; then true; fi`, is read up to the end of the parenthesis around it, which can
only refuse more: zsh also closes a group with a `}` after a word, as in
`f() { cd x && true } && rm -rf y`, where bash reads the `}` as an argument. So
`f() { true; }; cd x && rm -rf y` is refused (K218). No `cd` in a body is sure, also not
in a group or an `if` of it. Outside a body too, zsh closes a group at a `}` that ends a word or
the target of a redirection, as in `repeat 0 { true; cd x } && rm -rf y`, `{ true; cd x}` or
`{ true >/dev/null}`, and the group may never run. So once a word that starts with `{` has come,
no `cd` right before such a `}` is sure, and the `&&` list of a `cd` ends at it. zsh also opens a
group at a word that starts with `{`, as in `false && {true; cd x || exit; }`, so such a word
reads as an opening for `|| exit`. These two readings take a quoted brace as a bare one, and the
check matches no `{` with a `}`, so `cd x && { true } && rm -rf y`,
`cd x && echo {a,b} && rm -rf y` and `cd x && awk '{print $1}' f && rm -rf y` are refused too.
A `cd` in a command word that starts with `{`, as in `{cd ..`, goes unseen (K221). zsh's short
`repeat` runs the whole list after
its count as its body, also never, so no `cd` of `repeat 0 true && cd x || exit` is sure either,
nor of `repeat 0 >/dev/null && cd x || exit`, whose body starts with the redirection.
After `;` and newlines, the next list is that body, as in `repeat 0;` and a newline before
`true && cd x || exit`, unless it starts with `do` or `{`, which open the long form. The checks
read the command after each `repeat` and its count, also after `time` and in a nested `repeat`,
as the `rm` of `repeat 1 rm -rf y`, `time repeat 1 rm -rf y` and `repeat 1 repeat 1 rm -rf y`,
and the `do` or `{` there as the start of its body, and a `case` there opens its patterns. bash
passes those words to a program `repeat`, so a `fi`, `done` or `}` there closes nothing, an `if`
there takes no `fi` from an `if` around it, and no `cd` there is sure. A `cd` in the body of a
loop is read as one move, though it runs once for each pass, as in `repeat 2 cd ..` (K216). A
`;` inside a `{ … }` group, an `if`, a loop or a `case`, and a backtick, end the `&&` list early
(K211). A `popd` returns to the directory before the matching `pushd`, and a `pushd` with no
operand swaps the top two directories, when the saved directory is known. A `popd -n` leaves the
working directory in place and discards the check's stack history, since Bash and zsh can leave
different stacks. Other directory stack options and indexed forms leave the working directory
unknown. A plain `popd` that can fail also leaves the previous directory possible. The check
follows at most 4 directories; past that, it
reads the commands after the last `cd` in the first directory and in an unknown one. In a
nesting such as `cd x && (cd y && (…` whose scopes take more than 65,536 commands to read, the
check reads the outer `cd`s as ones that can fail. The body of each command substitution that the
shell runs is read as a command of its own, also one inside double quotes, in a heredoc whose
delimiter holds no quote, or in the script of `sh -c`, `eval` or `trap`, to three levels, as
`echo "$(rm -rf ~/Research)"`, `x="$(git merge y)"` and `sh -c 'echo "$(rm -rf ~/Research)"'`.
The check cannot tell where in the command a substitution stands, so it reads the body of each,
quoted or not, once, in every directory that a part of the command reaches, which can only refuse
more: `echo "$(rm -rf build)"; cd ~` and `echo $(rm -rf build); cd ~` are refused. It reads
the bodies that name `rm` or `merge` up to 256 KiB for a call, each body counted with 256 bytes
more and once for each such directory, and each script that it reads them from counted once the
same way, and asks past that. In single quotes or a heredoc with a
quoted delimiter, the text is data. A recursive `rm` of a relative operand after
a `cd` to a directory that the check cannot know, such as `cd $X` or
`cd -`, asks, and so does a command whose operands need too many resolutions in all the
directories. An `rm` is
recursive with `-r`, `-R` or a prefix of `--recursive` such as `--r`, which GNU `rm` takes. A recursive `rm`
passes when every operand is strictly below a worktree, `~/Research/.worktrees/<name>/`, or
strictly below `~/Research/.scratch/`. It refuses a recursive `rm` of `/`, of the parent
directory of the home directories, `/Users` or `/home`, or of any path below it. So a
worktree itself goes through `git worktree remove`. A
plain `rm`, and an operand with an unknown variable or substitution, get no decision unless the
recursive operand also contains a glob the check cannot place. The check follows symlinks in
ancestors before processing `..`, and keeps a final symlink as an entry unless the operand ends
in a slash or `/.`. A simple `*` or `?` pattern in the last component stays in its resolved parent
directory. Other glob patterns ask for approval when the check cannot establish their scope.
The check reads `git` in git's
directory: the working directory, moved by each `-C <dir>` as a `cd` moves it, so
`git -C <worktree> merge …` is read as `cd <worktree> && git merge …`. In a directory other than
the call's, Antigravity lifts git out of its sandbox only in the `-C` form. A `-C` whose directory the check cannot know, such as one with
a variable or a glob, is outside every worktree. A `git rm` gets an `ask` decision outside a
worktree, with `-f` or `--force`, with `--git-dir` or `--work-tree`, or whenever `GIT_DIR`,
`GIT_WORK_TREE` or `GIT_COMMON_DIR` is inherited in the environment (after checking for a missing
`cwd` on a relative removal, which denies). A `git merge` gets `ask`
whenever `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is inherited in the environment (after
checking for a missing `cwd` on a relative merge, which denies). Otherwise, a `git merge` in a
worktree or on a non-default branch of an own-organisation checkout with a readable
`refs/remotes/origin/HEAD` passes: the merge is local, and `git reset --hard ORIG_HEAD` undoes it.
Elsewhere, or with `--git-dir` or `--work-tree`, it gets `ask`, except `--abort` alone, a merge
whose every option before `--` is in `SAFE_MERGE_FLAGS` (`--ff-only`, `--no-edit`, `-q`,
`--quiet`, `-v`, `--verbose`, `--stat`, `--no-stat`, `--summary`, `--progress`, `--no-progress`,
`--log`, `--no-log`) and includes `--ff-only` or `--no-edit`, or a merge of `origin/main` or
`origin/master` alone with `-m <message>` and no option outside `SAFE_MERGE_FLAGS`. For a merge, a
checkout of an own GitLab group counts as one of an own organisation. The git write check then
decides whether the repository lies in a worktree or an own organisation. A command that holds
`rm` or `merge` and that it cannot read gets `ask`.

### The archive check

`git_archive_output.py` refuses a `git archive` that writes its file with `-o` or `--output`, on
each shell call of every frontend, and names the commands that read the tree of a commit without
a permission prompt.

An agent writes the archive to read the unmodified tree of a commit, usually the base of its
branch. `git` runs outside the sandbox, so `-o` can write to any path. For this reason the
settings have `ask` rules on `-o`, and the user gets a prompt for what is only a read. The check
refuses the call, and its message names other commands. `scripts/base-tree.jl` puts the tree, or
some paths of it, into a new directory. `git show <rev>:<path>` gives one file, and
`git ls-tree -r --name-only <rev>` gives the list of files. A tar file that is itself the result
goes to the user.

It finds each `git … archive` call as a simple command, after global options such as `-C`, and reads the
option in each spelling that git takes: `-o <file>`, `-o<file>`, behind other short options as in
`-vo <file>`, `--output`, `--output=<file>`, and any prefix of `--output`. An argument after `--`
is a path. A `git archive` to stdout passes.

### The git write check

`git_writes.py` allows safe `git` writes when the repository shows that nothing is lost, and asks
otherwise, on each shell call of every frontend. A permission rule cannot make this decision: it
does not see the working directory, the branch or the state of a worktree. A hook's `allow` does
not lift a matching `ask` or `deny` rule in Claude Code, so the settings carry no static `ask`
rules for these forms, and the check answers both ways.

- `git worktree remove --force <path>`, or `-f` once: allow when no `GIT_DIR`, `GIT_WORK_TREE` or
  `GIT_COMMON_DIR` is inherited, the path is below
  `~/Research/.worktrees/`, a remote-tracking ref contains the worktree's HEAD, and no tracked file
  is modified or staged. Untracked and ignored files can go. Otherwise ask, with a reason that
  names the commit or the files that the removal loses.
- `git [-C <dir>] cherry-pick`: allow when no `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is
  inherited and the target repository lies in a worktree below `~/Research/.worktrees/`, or in a
  checkout whose `origin` is a GitHub repository of an own organisation. Otherwise ask.
- `git [-C <dir>] merge`: allow when no `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is
  inherited and the target repository lies in a worktree, or when its `origin` is a GitHub
  repository of an own organisation or a repository of an own GitLab group and either its current
  branch is known and not a default branch (`main`, `master` or the target of a readable
  `refs/remotes/origin/HEAD`; an unreadable `origin/HEAD` asks), or the merge is `--abort` alone,
  uses only options in `SAFE_MERGE_FLAGS` before `--` with at least one of `--ff-only` or
  `--no-edit`, or merges `origin/main` or `origin/master` alone with `-m <message>` and only such
  options. Otherwise ask.
- `git [-C <dir>] apply`: allow when no `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is
  inherited, the target repository lies in a worktree or has an own-organisation `origin`, and no
  unsafe option appears anywhere in the arguments (including after `--`): `-3` (alone or in a
  short cluster before valued `-p`/`-C`), `--3way`, `--index`, `--directory`, `--unsafe-paths`,
  `--build-fake-ancestor`, `--exec`, or any abbreviation or `=`-attached form of them. Otherwise
  ask. Antigravity's lift check (`sandbox_lift.py`) lifts plain `git [-C <dir>] apply` with safe
  flags before `--` (including `--cached`, `--check`, `--stat`, `--numstat`, `--summary`,
  `--intent-to-add`, `--reject`, `-R`, and safe whitespace/display flags) out of the sandbox while
  keeping `--index`, `-3`, `--3way`, `--directory`, `--unsafe-paths`, `--build-fake-ancestor`,
  `--exec` before `--`, and all `git am` calls inside (which Antigravity's `git_kept` screen
  denies). An option-shaped argument after a literal `--` (such as `git apply -- --index`, where
  Git reads `--index` as a patch filename) is lifted by `sandbox_lift.py` and asked by
  `git_writes.py`, so Antigravity prompts rather than denies through `git_kept`.
- `git am`: always ask, even inside a worktree.
- `git push --force-with-lease origin <branch>`, or with `HEAD:refs/heads/<branch>`: allow when no
  `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` is inherited,
  `origin` is in an own organisation and the lease names no ref or the pushed branch. Otherwise
  ask. In the `<branch>` form, the branch must be a local branch, and `origin` must have no
  `remote.origin.push` refspec, which can map the branch onto another remote branch.
- A lease push that names `main`, `master` or the branch that `origin/HEAD` names as its target is
  refused, also inside a command of several parts such as `git fetch && git push
  --force-with-lease origin main`, after another write in the same part, as in a `find` with
  two `-exec`, and inside the script of `sh -c`, `bash -c` or `eval`. The check reads the target
  of each argument after `push`, the value of an option aside: `<branch>`, `+<branch>` and
  `<src>:<branch>`, each also with `refs/heads/` or `heads/`, which `git` reads as `refs/heads/`.
  It reads `origin/HEAD` in the working directory of the call and in the repository that the push
  works on: the directory after each `cd` before it and each `-C` or `--git-dir` of its `git`. An
  option that the shell expands into a lease, such as `--force-$w`, counts as a lease. A lease
  push that names no branch can reach a default one, so it is refused too:
  no refspec after the remote, as with `--all` or `--mirror`, or a refspec whose target is `HEAD`,
  `@` or empty, or that holds a glob, a brace, `$` or a backtick. The value of an option such as
  `-o`, `-vo` or `--recurse-submodules` is no refspec.

The check allows only a command that is one `git` call, with no operator, no `cd` and no option
before the subcommand except plain `-C <dir>` options on `cherry-pick`, `merge` and `apply`.
It finds the subcommand after the global options of `git`. It reads a
program whose last name is `git` in any case as `git`, since macOS runs git for `GIT`. The target
of a redirection is no word of the call, so `git 2>&1 push` is a push. When the shell expands the
subcommand, as in `git pus{h,}` or `git ${x}push`, or when a `-c alias.*` or
`--config-env=alias.*` option defines an alias, the check cannot know the subcommand: the call
asks, and a lease push to a default branch is still refused. The same holds after an assignment
of a `GIT_CONFIG_*` variable, also with `export`, and for a subcommand that is no builtin of
`git` and that the git configuration of the repository makes an alias that can run a write: one
that runs a shell (`!…`), or whose value holds `push`, `worktree`, `cherry-pick`, `merge`, `apply`
or `am`, or an
expansion, followed through at most four aliases. The check looks the alias up with `git config`
in the repository of the call's part, after each `cd` and `-C`. An alias such as `lg = log
--oneline`, and a name that is no alias, pass. After a `cd` to a directory that the check cannot
know, such as `cd $X`, any such name of a `git` that leads its part is unknown, so `cd $X && git
lg` asks; a `git` among the arguments of another command, as in `grep -r git src`, is not read
there (K204). Any other form
of these writes asks, for example `-C` on `push` or `worktree remove`, `--git-dir`, `-f` twice or
a lease after the remote. A `worktree remove`
with any option counts as forced, because `git` reads `-ff` and a prefix of `--force` as force. A
plain `--force` push gets no decision from the check; the `deny` rules of the settings refuse it.
The check reads the state with `git` in the resolved repository directory, with `core.fsmonitor`
off. When `git` fails or cannot run, the call asks. The own organisations are the `org` list of the
profile, as the `gh api` check reads it. The own GitLab groups are its `gitlab_org` list, each as
`<host>/<group>`, with their subgroups; only the merge reads it, so a cherry-pick, a patch and a
lease push in a GitLab checkout ask.

A quote in a heredoc body can hide the lines after the heredoc from the shell's reading of the
command, as the `'` of `it's` hides the push in `cat <<EOF`, a body `it's`, `EOF`, a push line
and a line `echo '`. The check also reads the command without its heredoc bodies, so it reads that
push. A command that the check cannot read, such as one with an open quote in a heredoc body,
asks when it holds a word that ends in `git`, in any case, and after it a word `push`, `worktree`,
`cherry-pick`, `merge`, `apply` or `am`, an alias option or a lease option; when the subcommand of
such a `git`, after
its global options and redirections, holds `$`, a backtick or a brace; or when it holds a `$`
before a quote or a backslash, which can open an ANSI-C quote. Otherwise it passes, as a Julia
heredoc with `push!`, with `git -C $dir log` or with a path below `.worktrees/` does. It also
asks for an assignment of a `GIT_CONFIG_*` variable, and for a `git` whose subcommand is no
builtin and an alias that can run a write in the working directory of the call; after a `cd` or
`pushd` that starts a line or follows an operator, for any such name.

### The push deletion check

`git_push_delete.py` asks before a `git push` whose refspec has an empty source, on each shell
call of every frontend. A refspec `:<ref>`, also `+:<ref>`, deletes `<ref>` on the remote, and a
lone `:` pushes every matching branch. The check finds each `git` call of each part of the
command, after the global options of `git` such as `-C`, also behind another command as in
`find -exec` and inside the script of `sh -c`, `bash -c` or `eval`. It reads each argument after
the remote that is neither an option nor the value of one, as the git write check does. It finds
`git` and its subcommand as the git write check does, so it also reads `GIT push`, `git 2>&1 push`
and a subcommand that it cannot know, such as `git pus{h,}` or an alias of the git configuration
that can run a push, as a push. A command that the check
cannot read, such as one with an open quote, gets `ask` when it can hold a `git push`, by the
rule of the git write check. A Julia heredoc with `push!`, an adjoint `x'` and a range `1:n`
passes.

A permission rule cannot state this in Claude Code without a warning at each start: the rule needs
a literal `:` and then a wildcard, and Claude Code reports every `:*` that is not at the end of a
rule. The `ask` rules of the settings keep `--delete`, `-d` and `--prune`.

### The no-verify check

`git_no_verify.py` refuses a `git commit` that skips its hooks, on each shell call of every
frontend. The pre-commit hook runs the static checks of a package, so such a commit lands code
that no check read. It refuses a `git push` that skips its hooks unless every pushed commit
changes only paths below `.githooks/` and `.github/` and the file `codecov.yml` at the top: such a
maintenance commit, of the generated hooks and workflows or of the Codecov configuration, may skip
the suite of the pre-push hook, which does not run those files.

The check finds each `git` call as the push deletion check does. A call skips its hooks when its
arguments hold `--no-verify`, or a prefix of it that git takes, from `--no-veri` on; for
`git commit` also `-n`, alone or in a cluster such as `-an`; or when a `-c` or `--config-env`
before the subcommand sets `core.hooksPath`, in any case. The value of an option, such as the
message of `-m`, is no option, and nothing after `--` is one.

For a push, the check reads in the repository of the call the commits that each refspec adds to
its destination: `git log --name-only --diff-merges=dense-combined <source> --not
refs/remotes/<remote>/<branch>`. So a topic branch that the remote already holds still counts in
full when it is pushed to `main`. A merge counts with the paths that it changes against every
parent, so a merge of the default branch into a maintenance branch adds no path to the commit scan.
The guard also compares the source tree directly with the destination's remote-tracking tree and
denies the push if that update changes any path outside the maintenance list. The destination
after `:` must name a full branch ref, such as `refs/heads/main`. The guard refuses an explicit
shorthand because Git can resolve it to a different ref on the remote. Without a `:`, the
destination is the branch of the source's name, or the current branch for `HEAD`. With no
refspec, the source is `HEAD` and the destination is the one of `@{push}`. A refspec with an
empty source before a destination deletes and pushes nothing. The check denies a push whose commits it cannot tell: one with `--all`,
`--mirror`, `--tags` or `--branches`; the matching refspec `:`; a source or destination with a
glob, a brace, `$` or a backtick; a destination that is no branch, such as a tag; a destination
with no remote-tracking ref, such as a new branch; a refspec without `:` where `push.default` is
`upstream` or `tracking` or the remote has a push refspec, which can push it to a branch of
another name; no refspec where `@{push}` names no branch of the remote, `push.default` is
`matching` or the remote has a push refspec; a `-c` or `--config-env` before the subcommand that
sets anything but `core.hooksPath`, which the check's own `git` does not read; a repository that it
cannot place, such as after an assignment of `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR`; and a
`git` that fails. A subcommand that
it cannot know, such as `git pus{h,}`, with `--no-verify` is denied, and so is a command that it
cannot read that holds `--no-veri` or `hookspath`. A permission rule cannot state this: it sees
neither the cluster `-an` nor the commits that a push carries.

`harness repos push --no-verify` runs `git` inside the `harness` process, so the check does not
see it.

### The web check

`web_identity.py` refuses a web request that identifies the user, on each web call and each shell
call of every frontend. The web calls are Claude Code's `WebFetch` and `WebSearch`, OpenCode's
`webfetch` and `websearch`, oh-my-pi's `web_search` and its `read` of an `http` or `https` URL,
and Antigravity's `read_url_content`, `search_web` and `webview_browser`. The check reads each
text percent-decoded
and without case. It refuses:

- a web call any of whose string arguments holds the query parameter `mailto=`, `email=`,
  `e-mail=`, `api_key=`, `api-key=`, `apikey=` or `access_token=` after `?` or `&`, or holds the
  user's email address;
- a shell command that holds such a parameter, or holds `://` and the user's email address.

A literature index such as OpenAlex or Crossref asks automated clients for an email address or a
key, and a fetched page can ask an agent to create a key with the user's email. The reason tells
the agent to send the request anonymously and to report an index that rate-limits it as a failed
source. A placeholder address is refused too, because the parameter is refused whatever its value.
A parameter name in prose or in a pattern passes, such as `grep 'mailto='`, and so does a search
for an author by name. The user's email address is `git config --get user.email`, read at most
once per process; without git or without the key, the check reads the parameters alone. A request
that a script builds from a file, a request made inside a browser page or by another browser or an
MCP tool, and a `fetch` in the code of OpenCode's `execute` tool are beyond its reach. OpenCode's
code mode gives that code `fetch` as an extension, not as a tool, so no `execute.before` event
fires for the request. The user accepts this gap.

### The token check

`token_forms.py` refuses a call that holds a token of a known form, on each shell call, each web
call and each Kaimon call of every frontend: a shell command, or a string argument of a web or
Kaimon call, that holds one of these forms.

| form | pattern |
|:--|:--|
| GitHub classic and app | `gh[pousr]_` and 36 or more of `[A-Za-z0-9]` |
| GitHub fine-grained | `github_pat_` and 22 or more of `[A-Za-z0-9_]` |
| GitLab | `glpat-` and 20 or more of `[A-Za-z0-9_-]` |
| Anthropic, OpenAI and providers of the same form | `sk-` and 20 or more of `[A-Za-z0-9_-]` |

The check reads each text as it is and percent-decoded, with the case kept, and a prefix counts
only where no ASCII letter, digit, `_` or `-` stands right before it. A prefix alone, a shorter
body, an upper-case prefix, a word such as `task-…` and a reference such as `$GH_TOKEN` pass. The
reason names the form, and holds neither the token nor the command, so the token check's refusal
does not show the token again. The reason tells the agent to name the token by its variable. The
token check stands first in each list of checks that holds it, before the path list too, and the
guard answers the first refusal; so its reason answers every call in which it finds a token, also
where another check refuses the call, such as the web check on a parameter `access_token=` or the
`gh api` check on a DELETE.

The check prevents an accident and is no boundary. A token that is encoded in another way, split
into parts, given without its prefix, or read by a script from a file passes it, and so does a
form that the table does not name. A `fetch` in the code of OpenCode's `execute` tool passes it too,
as it passes [the web check](#the-web-check). The forms are those that GitHub, GitLab and the `sk-`
providers publish.

### The Kaimon check

`kaimon_session.py` decides every Kaimon call: Claude Code's `mcp__kaimon__<tool>`, Antigravity's
`call_mcp_tool` calls to `kaimon`, oh-my-pi's `mcp__kaimon_<tool>` and OpenCode's
`kaimon_<tool>`.

Each Kaimon tool takes its session key under one name, or under none: `ex` takes `ses`, the tools
that address a session, such as `manage_repl`, `type_info` and `run_tests`, take `session`, and
the others, such as `check_eval`, `ping` and `start_session`, take neither. Kaimon ignores a
parameter that a tool does not take and then uses the session that the agent is bound to, or
otherwise the only one connected, which can be another agent's. So the check refuses three calls:

- a key under a name that the tool does not take, such as `session` on `ex` or `ses` on
  `manage_repl`; the message names the tool's own key;
- an `ex` without `ses`, and a `manage_repl` without `session`;
- a key that names no live session.

A session is live when its gate's file `<cache>/sock/<session id>.json` exists and the process of
its `pid` runs; the key is a prefix of the session id. The cache is `$KAIMON_CACHE_DIR`, else
`$XDG_CACHE_HOME/kaimon`, else `~/.cache/kaimon`, as KaimonGate resolves it. Kaimon removes the
file when the session shuts down or when it reaps a gone one, and a process that dies first leaves
it behind. Kaimon finds a gate only through its file, so a key without one names no session that
Kaimon routes. The socket files are no evidence, since Kaimon leaves them behind when a session
ends. On Linux the file's `machine` ends in the session's PID namespace, `pid:[<inode>]`. When that
is not the check's own namespace, as under `agentbox`, where the check runs in srt's namespace, the
`pid` names no process that the check can see: there the session is live when its file changed
within the last 60 seconds. Kaimon writes the file again at each pong, every 5 seconds. The check
reads the files at each call and keeps nothing. It passes when it cannot tell: no
directory, a file that cannot be read or holds no integer `pid`, a remote gate's key `tcp-…`.
Under WSL, Kaimon also finds the gates of the Windows side, through files in a directory that the
check does not read, so the check refuses their keys. `manage_repl` is not checked for a live
session, because its `shutdown` removes a session whose process has gone. A tool that no table of
the check names passes. The refusal of a missing key, like that of a dead key, names the
live sessions, sorted and each once, or says that none is live; when the directory cannot be
listed, it names none. The messages name the rule of `skills/build-part/evidence.md`, and the
refusal of a dead key also names that of `instructions/core.md`, for a session outside the
builder-critic loop.

### The launcher check

`launcher.py` refuses every call of a Claude Code, OpenCode or oh-my-pi session that runs outside
`agentbox`. Outside it no sandbox holds the frontend's file tools, its hooks and its MCP servers,
and OpenCode and oh-my-pi have no sandbox of their own. The tables of the three frontends run the
check first, before they read the payload or their path lists, so a session outside `agentbox`
gets the check's reason for every tool, also for a tool that no other check reads.

The check tests behaviour, not a variable such as `SANDBOX_RUNTIME`, which anyone can set. Under
`agentbox` the sandbox of each frontend denies `~/.ssh`, and the guard, a child of the frontend,
cannot list it. So the guard lists `~/.ssh`, and the listing gives one of three answers:

- it fails with `PermissionError`: a sandbox holds the session, and the other checks decide;
- it fails with another error, such as a home without `~/.ssh`: the guard cannot tell, and it
  refuses the call with a reason that names `~/.ssh`;
- it returns: the session runs outside `agentbox`, and the guard refuses the call. The reason
  tells the agent to stop and to ask the user to start the session again with
  `agentbox <frontend>`.

One sandbox other than `agentbox` counts: Claude Code's own, in two sessions. In the Code tab of
the Claude desktop app, `CLAUDE_CODE_ENTRYPOINT` is `claude-desktop` or `claude-desktop-3p`
(Developer Mode with an API key), and the check passes when `~/.claude/settings.json` holds
`sandbox.enabled` as `true`. In a session that `claudex` starts, the check passes when two
conditions hold:

- `CLAUDE_CONFIG_DIR` is an absolute path that resolves to `~/.config/claudex`. A relative path is
  refused, because Claude Code resolves it against a working directory that the guard does not
  know. Both sides are resolved, so a link to the directory counts, and a `..` out of it does not.
- `settings.json` in that directory holds `sandbox.enabled` as the boolean `true`.

A settings file that is missing, no regular file, such as a FIFO, or cannot be read or parsed
counts as no sandbox. A plain `claude` session stays refused, and its refusal names both ways in:
`agentbox claude`, and `claudex` for Claude Code's own sandbox. For OpenCode and oh-my-pi nothing
else counts.

Antigravity's table runs no such check. Antigravity's terminal sandbox holds its shell commands in
the CLI and in the desktop app, and its shell tool cannot run under `agentbox`.

The check refuses nothing on Linux, where no launcher runs the frontends. On macOS it also
refuses a guard that a plain terminal runs by hand, as in the example above, because `~/.ssh` is
readable there.

The probe runs the guard of the three frontends in fixture homes whose `.ssh` has mode 000, so
that the guard cannot list it, as under `agentbox`. Its groups `commands`, `omp` and `opencode`
test the three answers and the Code tab, the group `commands` also the `claudex` session, and the
group `antigravity` a record of the corpus in a home whose `.ssh` the guard can list.

### The path list and oh-my-pi's own rows

`path_list.py` refuses a call that reaches a path of the frontend's `guard-paths.json`: for
Antigravity, oh-my-pi and OpenCode, whose own permission rules bind only their file tools. Every
path of a call and every word of a shell command meets the `deny` list; a write or an edit meets
the `edit` list, which refuses, and then the `ask` list, which asks. A word is checked with each
item of its brace expansion, nested braces and sequences such as `{1..3}` included, and of its zsh
groups `(a|b)` and bash `extglob` groups, an `extglob` group that repeats or negates, `+(…)`,
`*(…)` or `!(…)`, also as a `*`, and with its parts at `=`, `:`, `,` and `#` and with each `a#` or
`a##` as a `*`, each also cut at a `~` that is not its first character, where zsh's `extendedglob`
ends a pattern: `cat {x,.env}`, `cat .e{n,}v`, `cat .env~x`, `cat .en(v|)`, `cat .e!(x)v` and
`cat .e#nv` are refused. A name with a `^` outside quotes and outside a bracket expression,
which zsh's `extendedglob` reads as a pattern that matches any text but the rest of the name, is
also checked cut at that `^` and ended with a `*`, so `cat ^a.py` and `cat s^x` are refused
beside a `server.key`, `HEAD^` and `a^b` are checked as `HEAD*` and `a*`, and `grep '^foo'` stays
literal. A
word with a parameter expansion `${x:-word}`, with the operator `:-`,
`-`, `:=`, `=`, `:+`, `+`, `:?` or `?`, is also checked with the expansion replaced by its word,
the text that the shell gives in some case, also inside a nested expansion, so `cat ${x:-.env}` is
refused, while `${#a[@]}`, `${x%.*}`, `${x#*/}` and `${x/a/b}` give no further word. A word whose
expansion has more than 256 items, or that is longer than 1024 characters and holds a brace or a
group, is checked whole as a path that the call reads below, and as globs that together match
each of its items: each brace group becomes a glob, `{1..300}` one `[-0-9]` per character of each
width of its items, `{a..z}` `[a-z]`, any other group any text of a name, a leading dot too, once
for each `/` that an item can hold; and each zsh group any text of a name. So
`cat {.env,{1..300}}` is refused beside a `.env`, and `for i in {1..1000}` and `echo {a..z}{a..z}`
pass. The text of each command substitution, `$(…)` or a backquote, also inside double quotes and
in the body of a heredoc whose delimiter holds no quote, and the script of each `sh -c`, `eval` and
`trap`, is read as a command of its own, to eight levels; the words of a deeper text are checked
as paths that the call reads below. The Bash rules of Antigravity's table also read the words of
each part of a `trap` script, so `trap "git push --force origin x" EXIT` meets
`Bash(git push --force *)`. A `trap` runs its script later, at the signal, so every part of the
command counts as earlier than the script, and a `trap` whose script can write counts as an
earlier part that can write for each part after it: `trap "cat ~/.netrc" EXIT` and
`trap "cat *" EXIT; cp -r ../keys/. .` are refused, and `trap 'echo done' EXIT; ls *` passes. An arithmetic expression, `$((…))`, `$[…]`, or `((…))` where a
command starts, opens no heredoc at its `<<`, so `(( x = 1<<"2" ))` hides no later line; zsh's
pattern `x((a)|b)` starts no arithmetic. So `echo "$(cat .env)"` and `cat <<<"$(cat .env)"` are
refused, and `echo '$(cat .env)'` passes. A word `--exclude=<pattern>` or
`--exclude-dir=<pattern>`, before a `--`, in a part that `rsync`, `tar`, `grep` or `du` runs, is
checked with each item of its expansion, each also cut at its first `#`, as the file that an option
before it such as `grep -f` would open, and not by its parts at `=` or `:`: the pattern names what
the program leaves out, so `rsync --exclude=.env` and `rsync --exclude={.git,.env}` pass. The
bare form `--exclude .env`, `--include=.env` and `--exclude-from=.env` do not: a bare `--exclude`
can be the argument of the option before it, as in `grep -e --exclude <file>`, which reads the
file. A word with a glob is expanded as the shell expands it, against the file system, and each
path that it gives meets the list: a relative word in the working directory of the call and in
the directory of each `cd`, `pushd` or `chdir` of the command; a wildcard matches no leading dot
unless the command names `dotglob`, `GLOBIGNORE` or zsh's `GLOB_DOTS` in any case and with any
underscores, also with quotes or backslashes inside, as `setopt 'glob'dots`, gives zsh's `set -4` or `setopt -4`, or holds a glob qualifier with `D`, or the
frontend's shell gets one of them before the command: `GLOBIGNORE` in the guard's environment, or
the option in `$BASH_ENV`, `/etc/zshenv`, `~/.zshenv` or `$ZDOTDIR/.zshenv`, or in a file that a
`source` or `.` of one of them names, to a depth of four files. A file that is there and cannot
be read counts as one that sets it, and so does a sourced file that the check cannot place: a
relative path, a variable other than a leading `$HOME`, `${HOME}`, `~` or `$ZDOTDIR`, a
substitution or a glob. So rustup's `. "$HOME/.cargo/env"` is read, not refused. `**` matches any
directories below, and any one name, as bash without `globstar` reads it; and a word of a command
that reads below, such as `find . -name 'serv*'`, `grep -r`, `diff -r` or
`git diff --no-index`, matches at any depth, a leading dot and a link to a directory too. A
variable of a glob word whose value the check knows is resolved first: a literal value that an
assignment earlier in the command gives, as in `D=hooks; ls $D/*.py`, when that assignment runs
whenever the word does, outside a `local`, a function body and a compound command, and is the
only one of its name in the command; else, for a name that the command does not assign, also in
a text that runs inside it, the value in the guard's environment, which the frontend's shell
inherits. A variable whose name the command also names in another way, as the `d` of `for d in`
or `read d`, or whose `$NAME` stands inside single quotes, a variable that an `export`,
`declare`, `typeset` or `readonly` with an option assigns, as the name reference of
`declare -n D=X`, a variable of a command that assigns more than 64 names, and `$PWD` and
`$OLDPWD` stay unresolved. After a part that can set a variable that the check does not see, one
that runs `eval`, `source` or `.`, whose command word holds a `$` or a backquote, or that gives a
builtin such as `read`, `declare` or `printf -v` a word with a `$` or a backquote, no variable is
resolved, also none of the guard's environment, so
`source .venv/bin/activate; ls $VIRTUAL_ENV/*` is not read with the guard's own `VIRTUAL_ENV`;
in a command with such a part and a loop or a function, whose body can run again after it, no
variable is resolved in any part. In a command that can set `HOME`, one that names `HOME` other
than as `$HOME`, as `HOME=d` or `read HOME`, or that has a part that can set a variable that the
check does not see, as above, a leading `~`
or `$HOME` of a glob word takes the value that the command assigns, else it stays a `$` that is
left, and a `cd` to the home is a move that the check cannot place. A leading `~+` of a glob word
is read as `$PWD` and a leading `~-` as `$OLDPWD`, as the shell reads them, and an entry of the
directory stack, `~N`, `~+N` or `~-N`, as `$OLDPWD`; none is resolved, so `cd <dir>; cat ~+/serv*`
and `cd <dir>; cat ~0/serv*` get the full test. The check only lists directories,
at most 5000 entries for one word, and reads no file but the startup files above. So beside a
`server.key`, `cat *` and `cat serv*` are refused. A pattern that
a program matches itself is also matched as that program matches it, each item of a brace
`{a,b}` too, as `rg` and `fd` read it, up to 16 items and as every path past them, against the paths that it
walks below its start directories, links followed and hidden names included, at most 50000
entries for one pattern and 200000 for all the patterns of a call, so that a command with many
patterns stays inside the hooks' time limits: the `-name`, `-iname`, `-path` and `-wholename` of `find` below its start points,
the `-regex` and `-iregex` of `find` as every path, the `-g`, `--glob` and `--iglob` of `rg` and
the `--include` of `grep` below their path operands, each alternative of the `-P` of `tree` below
its directories, and the pattern of `fd` below its paths, read as a text when it holds no
character of a regular expression and as every path when it does. Each path that the pattern
matches meets the list, so `find <dir> -name 'serv*'`, `rg -g 'serv*' x <dir>`,
`tree -P 'serv*' <dir>` and `fd serv <dir>` are refused beside a
`server.key`, and `find . -name '*'` passes in a directory with no denied name. The expansion adds refusals and removes none: in every
directory, a glob is also refused when it can match a path of a rule in which a literal character
of its glob part stands at a literal character of the rule, a `.` only at the start of a name; a
wildcard matches a leading dot only under the options above, as in the shell. So `cat .e*` and
`cat .en?` reach `**/.env`, and so does `shopt -s dotglob; cat *v`,
and `tar czf x.tgz --exclude='*.pem' .` reaches `**/*.pem`, also in a directory with no denied
name, and so does a glob that a program matches itself, as in `find <dir> -name '.e*'`. Both
tests read a run of `*` as one. A glob name whose shortest match is longer than 255 characters,
the longest name on macOS and Linux, matches no name and needs neither test, unless it holds a `$`
or a backquote, which can expand to a shorter text or to a `/`; a glob name that can
match a name and is longer than 4096 characters refuses its word, since the textual test of so
long a name would take too long. A glob word whose glob part, from the name of its first glob
character on, is longer than 16 KiB refuses its word too, and so does each glob word after the
glob parts of the call pass 64 KiB together: the textual test of many short names, as in
`cat */a/a/…`, costs time for each character. Where the check cannot place or list the directory
of a glob, every glob is refused when it and a rule can match one name at all, each variable that
is left read as any text: a glob word with a `$` that is left before its glob name or in its glob
part, as in `cat $D/serv*` and `cat serv*$x`, but a `$NAME` of the glob part that stands only
inside single quotes, in a command with no other quoting, no backslash, comment or heredoc,
which is text, as in `sed -n '/\[compat\]/,$p' Project.toml`, or a directory that holds more
than 5000 entries; and a program's start directory
with a `$` that is left, or a walk that passes 50000 entries or the rest of the 200000 of the call.
Where the listing does not settle
the expansion for another reason, only a glob made of wildcards alone, as `*`, `?*` or `[a-z]*`,
gets that full test; any other glob keeps the anchored test, since the full one would refuse
`ls *.py` beside a rule `**/id_rsa*`. The listing does not settle it for a word with a backquote,
in a directory or below a start directory that does not exist, which
gives no path unless an earlier part makes it, so `cat missing/serv*` and `ls src/*.jl` pass where
the directory does not exist, after a `cd` that the check cannot place, after a part whose command word is a
substitution or a variable, or that runs `source` or `.`, for a quoted glob that no listed
program matches, which another program can match itself, and after an earlier part of the command
that can write: any program but `cd`, `pushd`, `popd`, `echo`, `printf`, `test`, `[`, `true`, `false`,
`ls`, `cat`, `pwd`, `set`, `setopt`, `shopt`, `export` and a few more, and `git status`, `log`,
`diff` and `show`, or a redirection to a file other than `/dev/null`. A part with a command
substitution, also in double quotes, can write, and so can a part that sets `GIT_EXTERNAL_DIFF`
or a `GIT_CONFIG` variable, through which `git diff` runs a program. In a loop, a part that can
write and that follows the glob in the body, or in the condition of a `while` or an `until`, runs
before the glob's next pass, so it counts as earlier; the list of a `for` is expanded once, before
the body. So `cd "$X" && cat *`,
`cat *` in a missing directory, `source x.sh && cat *`, `cp -r ../keys/. . && cat *`,
`mkdir -p d && cp -r ../keys/. d && cat d/*`,
`echo "$(cp -r ../keys/. .)"; cat *` and `for i in 1 2; do cat *; cp -r ../keys/. .; done` are
refused, and so are `npm run build && ls dist/*`, `git add x && ls *`, `echo "$(date)"; ls *` and
`echo '*'`, while `for f in *; do cp "$f" ../out/; done` passes. After an earlier part that can
write, a glob with a literal character keeps the anchored test, so
`mkdir -p d && cp -r ../keys/. d && cat d/serv*` passes (K248), and so does
`HOME=<dir>; cd; cat serv*` (K249). The full test also refuses globs
that read no denied file, beside a rule such as `**/id_rsa*` or `**/*.key`: `cat $UNSET/*.py`,
`find "$X" -name '*.py'` and a program glob in a tree of more than 50000 entries, such as
`find ~/Research -name '*.py'` (K245). In the tables of Antigravity and oh-my-pi, the directory
of a
word with a glob reaches only the names that its glob segment matches, so a pattern such as awk's
`/^## \[Unreleased\]/` reaches no denied path below `/`.
The tables of OpenCode and oh-my-pi add an optional local list, OpenCode's in
`$OPENCODE_CONFIG_DIR/guard-paths.json` and oh-my-pi's in `guard-paths.json` of its agent
directory, `$PI_CODING_AGENT_DIR` or `~/.omp/agent`: a further `deny`, and an `allow` that refuses
each home path and each absolute path below a directory of user data outside it. Both refuse an
in-place shell edit such as `sed -i` with a short message. oh-my-pi's table adds its own directory, `~/.omp`, as a `deny`
rule but for the copies of the skills, the rules, the instructions and `RTK.md`, and as an `edit`
rule whole; reads the paths of a hashline or patch header; and refuses a sub-agent's write to
`agent://`, which wakes a parked agent. Each table reads a missing or unusable list as a refusal
of every call. It is a text check: a path that a command builds at run time passes it.

## `edit-scope.py`

This hook asks once per worktree and session before an edit of a git hook or a CI workflow: a
path below `.githooks/` or `.github/workflows/` under `~/Research`. A git hook runs outside the
sandbox at the next commit, and a workflow runs in CI with the repository's secrets when its
branch is pushed. An `ask` on each such edit stops protecting anything once a person approves
forty of them in a row.

Claude Code runs it on the `Edit`, `Write`, `MultiEdit` and `NotebookEdit` tools twice. As a
`PreToolUse` hook it gets `ask` for such a path in a main checkout, and for one below a worktree,
`~/Research/.worktrees/<name>/`, unless this session holds a grant for that worktree. As a
`PostToolUse` hook, `edit-scope.py --record`, it writes the grant after an edit there ran: only an
approved edit runs, so only an approval makes a grant. The grants are in
`~/.claude/logs/edit-scope.jsonl`, which the sandbox and an `Edit` deny keep from a session. The
settings hold no `Edit` ask for these paths, because an `ask` rule outranks the hook's silence.
OpenCode, oh-my-pi and Antigravity run no such hook and ask on each edit: their path lists take
the two paths from `EDIT_SCOPE_ASKS` of `lib/harness/frontends.py`.

It fails closed to a prompt on a call that it cannot read. A hook that does not run lets every
such edit through, because the settings hold no rule for them. Test it:

```bash
echo '{"session_id":"s","tool_input":{"file_path":"'"$HOME"'/Research/Harness/.githooks/pre-push"}}' | ./edit-scope.py
```

## `worktree.py`

This hook creates and removes the worktrees of Claude Code, and sweeps the finished ones. Claude
Code runs it on the events `WorktreeCreate` and `WorktreeRemove`. The reason is the sandbox: a
`git worktree add` to a path below `~/Research/.worktrees/` runs sandboxed, where it cannot write
`.git`. OpenCode and oh-my-pi have no such events; [`harness worktree`](../harness-command.md#worktree)
sends the hook the same payloads for them.

On `WorktreeCreate` it fetches `origin` in the repository that holds `cwd`, up to three times, 2
seconds apart, while the fetch fails only on `cannot lock ref`: two creates in one repository
fetch at the same time. A `cwd` that is `~/Research` itself, or a directory in no repository, is
refused with the route for a side session of Claude Desktop, which sends the session's folder:
`use_worktree` false, `cwd` in the repository, and `EnterWorktree` as its first step. It then creates
`~/Research/.worktrees/<Repository>-<slug>` on the branch `name`, from `origin/HEAD`, or from
`origin/main` if `origin/HEAD` is not set. It prints the path on standard output. An existing
branch is checked out, and an existing worktree of the repository is printed as it is. A name
`agent-<hex>`, from a sub-agent, gets a detached worktree with no branch. A name that begins with
`-` is refused before any `git` runs, because `git` reads such a name as an option. The hook
copies the main checkout's `Manifest.toml` into the new worktree when the manifest holds every
package of the worktree's `[deps]` at a version inside its `[compat]`. Otherwise it copies none
and says why on standard error, because Julia does not check `[compat]` at `using`, and a stale
manifest loads old dependencies. On `WorktreeRemove` it runs `git worktree remove` without
`--force`, so git refuses a worktree with changes, and the branch stays. Before that it makes and
removes one file in each `.githooks` and `.claude` of the worktree, and refuses where it cannot: in
a sandbox, git would delete the worktree's record and leave the directory. The settings template
gives both events 480 seconds, more than a fetch (300) and the broker's answer (420) take.

**Three command-line forms stand beside the payload on standard input.** `worktree.py add <name>`
is the `WorktreeCreate` of `name` with the working directory as `cwd`. `worktree.py remove <path>`
is the `WorktreeRemove` of `path`, placed against the working directory where it is relative.
`worktree.py sweep [--apply]` is the sweep. The broker's forms, `--listen` and `--boxed`, follow
below. Any other arguments exit 1 with the usage line. The guard lifts the first
two, under `/usr/bin/env -i` on the harness's interpreter with `-E -s` and by absolute paths, out
of Antigravity's terminal sandbox ([the sandbox check](#the-sandbox-check)).

**The sweep removes the worktrees that are finished.** It lists each directory directly below
`~/Research/.worktrees`, hidden names left out, one line each, `<kind>  <path>  <why>`:

- `removable`: clean, its `HEAD` in `origin/HEAD`, and its record unused for 12 hours, read from
  the times of the record's `HEAD`, `index` and `logs/HEAD`;
- `kept`: anything else, with the reason, also a worktree whose repository the checks below
  refuse, so that no `git` reads a config that a sandboxed program chose;
- `orphan`: git holds no record of it. The sweep never touches an orphan.

The sweep's `git status` and `git merge-base` run with `GIT_DIR` set to the worktree's admin
directory, `GIT_WORK_TREE` set to the worktree, and `--no-optional-locks` so the index keeps the
time that tells the last use. The dry run ends with `would remove <n> worktrees` and exits 1.
`--apply` removes each removable worktree as `WorktreeRemove` does, in the same process, and
goes on after a failure; a failure exits 1 with one line,
`worktree hook: <k> of <n> removals failed: <name>: <reason>; …`. A `SIGINT`, `SIGTERM` or `SIGHUP`
ends the sweep before the next removal.

The launch agent and systemd timer `worktree-sweep` run `worktree.py sweep --apply` every night
at 05:00. The hook runs Git through `~/.local/bin/srt` with a private cleanup profile that allows
no network access and skips system and global Git configuration. If srt is missing or unusable,
the hook keeps the worktree.

**The hook finds the repository by reading files, before any `git` runs.** The directory, `cwd`
or the worktree to remove, must lie below `~/Research`. The first `.git` above it must be a
directory, or the `.git` file of a linked worktree, `gitdir: <repository>/.git/worktrees/<name>`,
whose admin directory holds regular files `commondir` with `../..` and `gitdir` naming the
worktree, as git writes them. Symlinks in the admin path or either metadata file are refused,
so Git resolves `../..` to the same `.git` directory whose config the hook checks.
A symlink at `.git` or at the worktree path is also refused.
A worktree made with `--relative-paths`, or in a repository or git config with
`worktree.useRelativePaths=true`, is refused, even one the hook made itself; leave the setting
off. A repository whose `.git` holds a `commondir` is refused too, because git would read the
config of the directory that it names. `git` then runs only in the main checkout, and every `git`
gets `-c core.hooksPath=/dev/null -c core.fsmonitor=false`, so that no hook of the repository and
no fsmonitor daemon runs, and `GIT_ALLOW_PROTOCOL=https:ssh`, in place of any value of the caller.
Every `git` also gets `GIT_DIR=<repository>/.git`, and none of the caller's `GIT_WORK_TREE` and
`GIT_COMMON_DIR`: this pins `git` to the repository that the hook checked. Without the pin, `git`
looks for the repository itself. A `.git` that `git` does not take as a repository then makes it
walk up to a parent's, and a directory with a `HEAD`, `objects` and `refs` makes it take that
directory as a bare repository, whose config the hook does not check.

**The hook checks the repository's git config before any other `git`.** A program inside a
sandbox can rename a directory of its own into place as `.git`, with a `config` that it chose,
and the `git` of this hook reads that file, where a key can run a command. Without `agentbox`
that `git` runs outside the sandbox. So the hook reads it with
`git config --file <repository>/.git/config --no-includes --null --list` and refuses the
repository when git cannot read it or when it holds a key outside this list; keys compare
lowercased, and a key splits at its first and last dot:

- `core.repositoryformatversion`, `core.filemode`, `core.bare`, `core.logallrefupdates`,
  `core.ignorecase`, `core.precomposeunicode`, `core.hookspath`, `pull.rebase`,
  `lfs.repositoryformatversion`, `user.name` and `user.email`, with any value;
- `branch.<name>.remote`, `merge`, `pushremote`, `vscode-merge-base`, `github-pr-owner-number`
  and `github-pr-base-branch`, and `remote.<name>.fetch` and `glab-resolved-head`, with any value;
- `remote.<name>.url` and `pushurl`, with an `https://` or `ssh://` URL or a scp-like
  `<host>:<path>`: no `/` before the first `:`, no `::`, no `://` and no leading `-`.

Every other key is refused, among them `include.*`, `includeIf.*`, `url.*`, `filter.*`,
`credential.*`, `core.sshCommand`, `core.worktree` and every `extensions.*`. The refusal is one
line that names the key. Remove such a key with `git config --unset <key>`: for example
`extensions.worktreeConfig`, with `git config --unset extensions.worktreeConfig`. A remote whose
URL is a local path is refused too: remove it with `git remote remove <name>`, or give it an
`https://` or `ssh://` URL. A `create` runs the check after the test of the worktree path, and a
`remove` before it asks git for the worktrees.

**Under `agentbox`, a broker outside the sandbox runs the `git` work.** `srt` denies writes to
every `.githooks`, so a `git worktree add` inside it fails. `agentbox` starts the broker,
`worktree.py --listen <base> --parent <pid> --settings <file>`, outside `srt`, with `<base>` in
`~/.local/state/research-harness/broker/` and `<file>` the `srt` settings file of the frontend,
and exports `AGENTBOX_BROKER`, `AGENTBOX_BROKER_TOKEN` and `AGENTBOX_SETTINGS` from the broker's
files ([The launcher agentbox](../components/sandbox.md#the-launcher-agentbox)).
With `AGENTBOX` set, the hook runs no `git`: it sends its payload to the broker as one JSON line,
and the broker runs the create or the remove above in a process of its own,
`worktree.py --boxed <profile>`, with `GIT_TERMINAL_PROMPT=0`, and replies with the path or the
error. The broker answers a request
larger than 64 KiB, one that is no JSON object, one of another event, and one whose process
cannot start with an error. The broker frames and authenticates up to 16 connections concurrently
with a 3 second handshake deadline. It closes excess connections and queues up to 16 authenticated
requests for one worker. A valid request arriving when that queue is full receives a busy error.
An idle broker exits and removes its files within 5 seconds after its parent ends. If a create or
remove is running, the broker lets it finish (up to `WORK`, 400 s) before exiting. It closes
incomplete handshakes and queued requests on exit. `SIGTERM` and `SIGHUP` interrupt the current
operation and start cleanup. The broker covers the worktrees of the hook only: a `git pull`,
`git switch` or `git rebase` inside `agentbox` that changes `.githooks/` still fails.

**The broker listens on TCP.** On Linux, the seccomp filter of `srt` refuses
`socket(AF_UNIX, …)` inside the box, so the hook reaches the broker over TCP, on both platforms.
`worktree.py --listen <base> --parent <pid> --settings <file>` checks its parent, reads `<file>`
and makes its staging directory and profile, as *The broker's `git` runs inside `srt`* below
says. It also refuses a `<file>` whose `network.allowedDomains` is no list of strings, with one
line that names the file. It binds `127.0.0.1` at a port that the system picks, never another
address, and makes a token of 32 random bytes, written as 64 hex digits. Then it writes two files
with mode 600:

- `<base>-box.json`: `<file>` with `127.0.0.1:<port>` appended to `network.allowedDomains`, the
  `srt` settings file of a box that may reach the broker. On Linux each entry of its
  `filesystem.allowRead` that lies above an existing path of its `filesystem.allowWrite`, such as
  `~/.local` above `~/.local/share/opencode`, gives way to the entries of its directory, sorted by
  name, split again down to each such write path (`box_reads`). srt on Linux binds each read
  path read-only over the write paths below it (K230), so without the split the frontend could
  not write its own state. The split leaves out each entry that a deny of the file's `denyRead`
  inside the split read path covers, an entry at or below a literal path or one that a glob
  matches whole, such as `~/.claude/backups` below `~/.claude`; a deny `D/**` is the literal `D`,
  as srt reads it. srt binds a read path at or below
  a denied path back over the deny. A deny at or above the read path, such as the home directory,
  is the one that the read path allows again, and its entries keep that allow. An entry made later in a
  split directory is not readable in the box until the frontend starts again, and a new entry
  that the frontend makes there, outside the write paths, lands in srt's tmpfs over the home
  directory and is gone when the box ends. A directory of the
  split that cannot be listed, or a `denyRead` that is no list of strings, refuses the start;
- `<base>.addr`, last and in one write: the line `127.0.0.1:<port> <token>`. A whole line in it
  says that the broker accepts connections and that `<base>-box.json` exists.

The broker removes a stale regular file at either path first, and refuses a link or any other
file there with one line that names the path; it opens each file with `O_CREAT`, `O_EXCL` and
`O_NOFOLLOW`. When it ends, it removes both files, its profile and its empty staging directory;
a file that it cannot remove gets one line that names it. A request to it holds the token as the
key `broker_token`. The broker compares the token's UTF-8 bytes in constant time, answers a
request of at most 64 KiB whose token is missing, no string or another value with the error
`the request carries no valid token`, starts no process for it, and serves the next connection;
a larger request gets the error of its size. It passes a request with its token on without the
key, so the boxed child never sees the token.

**The hook reaches the broker through the proxy of `srt`.** Where `AGENTBOX_BROKER` is
`127.0.0.1:<port>`, with a port from 1 to 65535, the hook reads the proxy's URL from `HTTP_PROXY`,
else from `http_proxy`, both of which `srt` sets. It connects to the proxy and sends
`CONNECT 127.0.0.1:<port> HTTP/1.1` with `Proxy-Authorization: Basic` of the URL's user and
password, percent-decoded, where the URL holds either. It reads the proxy's answer up to the blank
line, at most 8 KiB, and refuses any status other than 200 with one line that quotes the proxy's
status line. Then it sends its payload with `broker_token` from `AGENTBOX_BROKER_TOKEN` through
the tunnel, and reads one JSON line back. The newline ends the request, and the hook
does not end its writing side before the reply: on Linux, `srt` joins the box to its proxy
through `socat` relays, which close a tunnel 0.5 seconds after one side ends. The hook does not
read `NO_PROXY`, which names `127.0.0.1`: inside `srt`, the broker is reachable only through the
proxy. Any other value of `AGENTBOX_BROKER`, a path among them, exits 1 with one line that names
the variable, before any connection.

**The broker's `git` runs inside `srt`.** A program in the box can rename a repository's `.git`
away and put another in its place between the config check and the read of `git` itself, so the
check alone does not hold for a `git` outside the sandbox. At its start the broker reads
`<file>`, a JSON object whose `filesystem.allowWrite` must be a list of strings, and makes its
staging directory `~/.local/state/research-harness/worktree-stage/<pid>` with mode 700, `<pid>`
the process ID of `agentbox`. A link or a file of that name refuses the start. A stale directory
of that name is removed where it is empty, and is never deleted where it holds anything: the
broker moves it aside to `worktree-stage/<pid>.stale-<ns>`, a path that must not exist yet, and
names both paths in `broker.log`. Such a directory holds a worktree that an earlier broker with
the same process ID left there. Move the worktree back to its path below `~/Research/.worktrees`
and run `git worktree repair <path>` from the repository's main checkout, before any later create
in that repository. A failed boxed create runs `git worktree prune`, and so does `git gc` once the
registration expires; a prune drops the registration of a worktree whose path is gone. After a
prune only the files and the branch remain: run `git worktree add <path> <branch>` at a fresh path
and copy the files into it. The broker writes the profile `worktree-stage/<pid>.json` with mode
600: `<file>` with the staging directory added to `filesystem.allowWrite`, and with each entry of
`filesystem.allowRead` that lies above the staging directory, such as `~/.local`, replaced in its
place by the entries of that directory off the staging path, sorted by name, down to the staging
directory's parent, with the staging directory itself in its sorted place and without each entry
that `filesystem.denyRead` covers, as for `<base>-box.json` above. srt on Linux binds each
read path read-only over the write paths below it (K230), so `~/.local` as a read path would leave
the boxed `git` a read-only staging directory. srt on macOS reads below a denied path only on the
read paths, and a write path gives write but not read, so the split lists the staging directory:
without it, the boxed `git worktree add` writes the worktree's `.git` file and cannot read it back.
srt on Linux skips a read path at or below a write path, so that entry binds nothing read-only
there. The broker lists the entries when it starts: an entry made later in `~/.local`, or in a
directory between it and the staging directory, is not readable by the boxed `git`. An
`allowRead` or a `denyRead` that is no list of strings refuses the start. The broker removes the profile and the
staging directory when it exits, the staging directory only when it is empty. Each child
`worktree.py --boxed <profile>` runs every `git`, the config check included, as
`~/.local/bin/srt --settings <profile> -- git …`, so a config that the box chose runs with the rights of the box's settings and the staging
directory, not on the host. A child refuses a request where `~/.local/bin/srt` is not an
executable file.

A boxed create adds the worktree in the staging directory, because the box may not write
`.githooks` below `~/Research`. The staging directory and `~/Research/.worktrees` must lie on one
device, so that a rename moves the worktree; otherwise the create is refused, and nothing is
copied. `~/Research/.worktrees` must be a directory and no link. The child then renames the
staged worktree to its final path without `git`, after it has checked that the staged path is a
directory and no link and that the final path does not exist. It runs `git worktree repair` on
the final path, and refuses a worktree whose repaired `.git` file does not name the repository.
A new branch is made in a step of its own before `git worktree add`, as
`git branch --no-track <name> <base>` under `srt`, because `git` keeps the branch of a
`git worktree add -b` that fails. Where a step fails, the child removes only what it made, runs
`git worktree prune`, and exits with the first cause. Where the create made a new branch and a
later step fails, the add included, the child then deletes it with `git branch -D <name>`,
unless a signal ends that undo first, as the open cases below say. A `git branch` that refuses,
for example because another process made the branch first, deletes nothing; a `git branch` that
times out is not undone. An existing branch and the detached worktree of a sub-agent stay as they
were, and a deletion that fails writes one line on standard error. A boxed remove renames the
worktree into the staging directory, repairs it and removes it there, without `--force`. Where
`git` refuses, for example a worktree with changes, or where `srt` cannot start, the child renames
the worktree back, repairs it, and exits with the first reason; a repair after the rename back that
fails writes one line on standard error.

Git writes the files of the new worktree under the profile, so a config of the box can put any
file into it, `.githooks/` included. That is the box's own power over a worktree of a branch that it
made. Do not run Git from a plain terminal in an agent's worktree.

Without `agentbox`, creation runs outside `srt`. Direct removal uses the private cleanup profile
and the same staged, non-forced removal as the broker, so staging and the worktree root must lie
on one device.

Every `git` of the hook, and the `srt` of a boxed `git`, starts in a session of its own. The
hook stops one that runs longer than its timeout, 60 seconds or 300 for a fetch, with its whole
process group, which holds the programs that it started, such as the `git` inside `srt` or the
`ssh` of a fetch: `SIGTERM`, so that `git` removes its lock files, then `SIGKILL` after 5 seconds
where it has not ended, unless a signal ends the stop first, as the open cases below say. A
`SIGINT`, `SIGTERM` or `SIGHUP` of the hook stops its running `git`'s group the same way, within
0.25 seconds, because a signal to the hook's own process group, as `harness worktree` sends it,
does not reach that session. A `SIGTERM` or `SIGHUP` during a stop that a `SIGTERM` or `SIGHUP`
began is ignored, and
a `git` that the hook starts after the signal, such as the `git worktree prune` of a failed
create, gets the default handlers of both signals. Four cases stay open: a `SIGKILL` of the hook
leaves its `git` running; a signal that arrives after `git` starts and before the hook waits for
it is not passed on; a `SIGINT` during any stop, and any of the three signals during a stop that
a timeout or a `SIGINT` began, ends that stop before its `SIGKILL`, and such a signal during the
undo of a failed create can end the undo before its `git branch -D`; and a caller that sends
`SIGKILL` to the hook within those 5 seconds can end the hook before its own `SIGKILL` reaches
`git`. A program that cannot start is refused with one line that names it.

It fails closed: on each error it exits with status 1 and gives the reason, and it creates no
worktree. Under `AGENTBOX`, a missing or empty `AGENTBOX_BROKER`, an `AGENTBOX_BROKER` of
another form, a broker with no `AGENTBOX_BROKER_TOKEN` or no `HTTP_PROXY` and `http_proxy`, a
proxy that refuses the tunnel, a broker that does not answer and a reply with an error each count
as an error. Test it:

```bash
echo '{"hook_event_name":"WorktreeCreate","cwd":"/","name":"x"}' | ./worktree.py ; echo "exit $?"
```

## `worktree_manifest.py`

This helper seeds a new Julia worktree with the main checkout's `Manifest.toml` when the manifest
is format 2 and satisfies every `[compat]` bound of the worktree's `Project.toml`. It opens the
source and worktree directories with `O_NOFOLLOW`, reads regular files only, skips an existing
manifest or symbolic link, and creates `Manifest.toml` exclusively with `O_CREAT | O_EXCL |
O_NOFOLLOW`. Under `agentbox`, `worktree.py` pipes this worker to Python inside `srt` before
moving the staged worktree into place.

## `install-drift.py`

This hook warns when `~/.claude/` is behind the sources that `harness install` installs. Claude
Code and Antigravity run it on the event `SessionStart`.

`harness install --apply` writes the stamp `~/.claude/.harness-install.json`. The stamp holds the
sources and a SHA-256 digest over the installed paths, their modes and the source bytes. The hook
computes the same digest from the sources and compares the two. It warns when they differ, when
the stamp is missing or cannot be read, and when a source cannot be read. The warning goes to
the user and to the session, and it names the command to run. It does not run
`harness install`, and an edit of the model tables does not count as drift.

It only warns: it blocks nothing and exits with status 0 for each input.
[Typical use](../daily-use.md#the-drift-warning-at-session-start) says what to do when the warning
appears.

## `prompt-log.py`

This hook writes one JSON line for each permission dialog to
`~/.claude/logs/permission-requests.jsonl`. The environment variable `LOG` names another file.
Claude Code runs it on the event `PermissionRequest`, for every tool, just before it shows the
dialog.

Each line holds the time, the session, the working directory, the permission mode, the tool and
its input. It cuts each string of the input to 400 characters, so a `Write` call does not log the
whole file. The log shows which prompts a person still answers, by tool, by command and by mode.
The transcript does not show this.

It decides nothing and prints nothing, so the dialog appears as it does without the hook. Every
code path exits with status 0, also when the hook cannot read the input or write the log. Test it:

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"ls"}}' | LOG=$TMPDIR/p.jsonl ./prompt-log.py
```

## `kaimon-note.py`

This hook adds a note to a `Bash` call that runs a Julia probe in a fresh `julia` process. Such a
probe pays the start of the process and the load of its packages on every call; a warm Kaimon
session pays them once. Claude Code runs the hook on `PreToolUse` for `Bash`, beside
`rtk hook claude`, and the guard on every tool call, in a group of its own. It runs the matching
hooks of a call in parallel, so the hook reads the command as Claude Code sends it, and a refusal
of the guard wins over the note.

A simple command of the call is a probe when its program, after the reserved words such as `then`,
`do` and `!` and after the environment assignments, is `julia` and it runs code: with `-e`, `-E`,
`--eval` or `--print`, with a first argument that ends in `.jl`, or with code on its standard
input from a pipe or a redirection, also one into a group `( … )` or `{ …; }` that holds it. The
value of an option, such as the `no` of `--startup-file no` or the number of `-p` or `--procs`, is
no script and no code. The note names `mcp__kaimon__ex`, `ping` and
`start_session`, and the keys of the live Kaimon sessions, which the Kaimon check reads from the
same gate directory. It has three lines, and every matching call gets it.

The hook only adds a note: it refuses no call and asks nothing, so a probe that has a reason to
run fresh, on a base, a head or a scratch environment, runs as it is. It leaves alone a call that
names `julia` only as an argument or in a string, and a `julia` command with a `+<version>`,
`--version` or `-v`, a script of the harness or of `.githooks/`, a `runtests.jl`, a `make.jl` or a
script whose name ends in `-test.jl`, code that names `Pkg.` or a timing such as `@time` or
`@btime`, and a command whose program is another one, such as `time`. It reads the command only
and opens no script. It exits with status 0 for each input, and prints nothing when it cannot read
the input. Test it:

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"julia -e 1"}}' | ./kaimon-note.py
```

The install gives this hook to Claude Code only. OpenCode, oh-my-pi and Antigravity show no such
note: their guard answers a call with a decision and a reason only, and has no channel for text
on a call that runs.

## `context-handoff.py`

This hook tells a main session that its context has passed 400k tokens, and that the session hands
off. Each model call reads the whole context again, so a long session pays for its size on every
call. Claude Code runs the hook on `UserPromptSubmit` and, for every tool, on `PostToolUse`.

The hook reads the size from the transcript that the event names: the input, cache-write and
cache-read tokens of the last model call of the main chain. It reads the transcript from its end
and stops at the second model call, so a transcript of 50 MB costs no more than a small one. A run
takes about 0.1 s, nearly all of it the start of Python.

At 400k tokens or more, the hook adds one line to the session's context. The line gives the size
and tells a session that dispatches parts to write the state into the task file or a hand-off
note and start a new session itself without asking, with a short brief, and tells a session with
one task to finish it in place and start no new body of work. On `UserPromptSubmit` the
line comes with every prompt. On `PostToolUse` it comes only after the model call that passes
400k, 500k, 600k and so on, so a long turn gets it once per 100k tokens, with each tool that this
one model call runs. A call of a sub-agent gets no line: its caller limits its context. A record
that Claude Code writes itself, such as an API error, has the model `<synthetic>` and counts as no
model call.

It blocks nothing and exits with status 0 for each input, also when it cannot read the input or
the transcript. Test it:

```bash
echo '{"hook_event_name":"UserPromptSubmit","transcript_path":"'"$TMPDIR"'/t.jsonl"}' | ./context-handoff.py
```

The install gives this hook to Claude Code only. Antigravity's `PreToolUse` payload holds the call
and the workspace paths, and no transcript; the guard extension of oh-my-pi and the plugins of
OpenCode do not read the context size.

## `registry-copies.py`

This hook warns after a `Bash` call that runs Julia when the depot holds a stale copy of the
General registry. Every Julia version on a machine shares one depot, and the key `path` of
`registries/General.toml` names the file of the registry that Pkg reads. Pkg of Julia 1.10 to 1.12
writes `General.tar.gz`, Pkg of Julia 1.13 writes `General.tar.zst`, and neither removes the file of
the other. A read of the file that `General.toml` does not name then disagrees with what Pkg
resolves. Claude Code runs the hook on `PostToolUse` for `Bash`.

The hook acts on a call with a simple command whose program is `julia` or `juliaup`, after the
reserved words and the environment assignments. It reads `registries/` of the first entry of
`JULIA_DEPOT_PATH`, or of `~/.julia`. When that directory holds more than one `General.tar.*` file,
or when the file that `path` names is not the newest of them, it adds a warning to the session's
context. The warning names each file with its modification time and the file that `General.toml`
names. It gives the remedy: run `Pkg.Registry.update()` on the default Julia, then delete the copy
that `General.toml` does not name.

It blocks nothing, edits nothing, and exits with status 0 for each input. It prints nothing when it
cannot read the input, when the call runs no Julia, and when the directory or `General.toml` is
missing. Test it:

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"julia -e 1"}}' | ./registry-copies.py
```

The install gives this hook to Claude Code only.

## `probe.py`

This script holds the test cases of the hooks and runs them. Its `GROUPS` split the cases into
ten groups, and `harness test` runs each group as the part `probe:<group>`, so the probe needs
no run of its own; [Development](../development.md#tests) describes the run.

A case is a hook, an input and the expected result. The probe runs each case in its own
process, with a timeout, and prints one line per case: `ok` or `BAD`, the expected and the actual
result. The last line gives the number of cases and the number of failed cases, and the exit
status is 1 when any case fails. The group `commands` runs the guard package on each record of
`tests/guard/corpus.jsonl` and on the cases that a line of it cannot hold: a write target with a NUL, a `.git` that is a dangling link, a link
to itself, a payload that is not UTF-8, the reason of the winning check, a frontend that the guard
lacks, a guard that raises, the copy of `jsonio.py`, the file-system reads outside `paths.py`, and
the rendered `Bash` entry with a guard that cannot start. The group `mib` runs it on a command of
1 MiB and one byte more, on commands of 1 MiB that the checks walk word by word, each with its
seconds on its line and decided by its decision alone, and on the count of the file-system reads,
walk steps and `git` processes of such commands, so that their run time is a part of its own. It
also compares `Place.same` of `paths.py` with a comparison of the text of each path, on pairs of
two paths and on pairs of one path as one object or as two.
The groups `omp` and `opencode` run each oh-my-pi or OpenCode record of the corpus through the extension or
the plugin and the guard package, and the cases of the transport that a record cannot hold: an
interpreter that is missing, a guard that exits 3, prints `{`, is killed or answers late, a path
list that is missing, malformed or without `python`, and a message that the guard cannot read.
The group `omp` also runs the GPU shell check on the script files that it makes below its fixture
home: a Metal script by an absolute, a relative and a `~` path, a FIFO, a directory, a file of more
than 1 MiB and one that is not UTF-8.
The group `antigravity` runs the guard package with `--from antigravity` from a fixture home, on
each Antigravity record of the corpus and on the cases that a record cannot hold: a broken path
list, a payload that cannot be read, a call with no workspace, commands of many words and of 1 MiB
with their count of matcher calls and their seconds, the count of the reads and spawns of commands
of 1 MiB (`[agy-work]`), the
count of the matcher calls of the Bash rules on a crafted command of 1 MiB (`[mib-rules]`), the
rendered handler, and a check that raises. The probe
also covers the other Python hooks of this page, the fail-closed cases of `worktree.py`, and the
drift cases of `install-drift.py`. It also loads `adapters/omp/guards.ts` and the OpenCode
plugins under `node`, so `node` must be on `PATH`. The hooks run against a fixture `HOME` in a temporary directory,
never the real one. With no argument it runs every group; with group names, only those groups.
Each run builds its own fixture:

```bash
./probe.py [GROUP ...]
```
