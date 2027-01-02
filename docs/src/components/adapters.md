# Adapters

An adapter is the part of the harness that belongs to one frontend. The neutral sources in
`agents/`, `skills/`, `rules/`, `instructions/` and `commands/` name no frontend. Each adapter
turns them into the configuration of its frontend, and adds the files that only its frontend reads.
The sources of an adapter are below `adapters/<frontend>/`: `adapters/claude/` for Claude Code,
`adapters/opencode/` for OpenCode, `adapters/omp/` for oh-my-pi and `adapters/antigravity/` for
Antigravity.

Each adapter has one Python module, `adapter.py`. `lib/harness/frontends.py` loads the four
modules by path, in the order Claude Code, OpenCode, oh-my-pi, Antigravity. Each module gives its
own subcommands, its part of `harness install`, and the restart line that the install prints after
a change. Its test cases for `harness test` live in `tests/adapters/<frontend>.py`. The other
files of an adapter are instruction text, configuration and extension code.
`harness install --apply` copies or renders them into the configuration directory of the frontend.
[The architecture](../architecture.md#the-opencode-and-oh-my-pi-adapters) describes what each
frontend receives, and [the harness command](../harness-command.md#the-implementation) describes
the loader.

The sections follow the four frontends: Claude Code, OpenCode, oh-my-pi, then Antigravity. In each
group, the module `adapter.py` comes first, then the files that it installs.

## `claude/adapter.py`

The adapter of Claude Code. It writes the Claude Code layer of `harness install`, and it gives the
subcommands `harness settings` and `harness trust`.

The layer goes into `~/.claude/`. The five neutral directories install at their own path,
`adapters/claude/` at the top, `hooks/` into `~/.claude/hooks/`, and the tree instructions at their
own path. An agent and a `SKILL.md` get two values rewritten: the model tier of `model:` becomes
the model of the `[claude]` table of `models.toml`, and each `tools:` item its Claude Code name.
A hook keeps its mode, and every other file is installed with mode 0644.

The first file of the layer is `~/.claude/settings.json`. The adapter merges four sections of the
settings template into this file: `permissions`, `hooks`, `sandbox` and `modelSettings`. It adds
each other key of the template, and each `env` variable, that the file does not have. It writes
only those values again, through `ownedjson.py`, and keeps every other byte of the file: the other
keys and values, the layout and the text of each number. It keeps the old file as a backup, and
creates the file if it is missing.
The second file is `~/.config/claudex/settings.json`, which Claude Code reads when `claudex` runs
it with `CLAUDE_CONFIG_DIR=~/.config/claudex`. The adapter merges the same template into it in the
same way. In both files, each deny rule on a path below `~/.claude/` or on `~/.claude.json` has a
twin below `~/.config/claudex/` right after it. The two deny rules on `**/.claude/settings*.json`
do not match below `~/.config/claudex/`; the twins of the `~/.claude/settings*.json` rules cover
those files, and no rule is added twice. The sandbox's read denies of `~/.claude.json`,
`~/.claude/backups` and `~/.claude/.credentials.json` have their twins too. So each of these
denies holds for the second name of its file below `~/.config/claudex/`.
The dry run prints the diff of those sections after the line of each file.
Then the adapter sets `mcpServers.kaimon` (when a token exists) and `mcpServers.lean-lsp` (when
`[setup]` chooses `lean` and `lean_project` is set) in `~/.claude.json` and in
`~/.config/claudex/.claude.json`, through `ownedjson.py`, with mode 600 and no backup. The Kaimon
entry is an HTTP server at `http://127.0.0.1:2828/` with the token of `~/.config/kaimon/auth-token`
as its bearer, which the adapter reads through `frontends.kaimon_token`. A missing
file is a warning, as Claude Code writes it at its first start, and so is a token file that gives
no token. A file that the adapter cannot merge is a `REFUSED` line: the install leaves it,
installs the other files, and exits with status 2.
After the layer, the adapter writes the stamp `~/.claude/.harness-install.json`.

The adapter exits with status 2, before it writes a file, in these cases:

- two sources hold the same path;
- a source or an installed path is a symbolic link;
- a source holds `settings.json`;
- `settings.json` is not a JSON object that `jsonio.py` reads, such as one with a key twice in one
  object, or one of the four sections in it is not an object.

An installed file with no source is an EXTRA line with its removal command. The permission rules
of the other settings files of the research tree are a warning.

`harness settings` has four subcommands: `surface`, `compare`, `selftest` and `twins`.
`surface` reads the session transcripts below `~/.claude/projects/` and counts the Bash commands
that reach a prompt.
`harness trust` marks the research root and each git repository below it as trusted in
`~/.claude.json`, and in claudex's `~/.config/claudex/.claude.json` where that file exists. It
skips `.worktrees/` and `.scratch/`. It writes only the entries that it adds, through
`ownedjson.py`, and writes a symlinked file through to its target. A session cannot read either
file, so run it in your own terminal.

`fixtures/` holds the expected rendered output of two agents for Claude Code, which the cases
compare.

## `claude/CLAUDE.md`

The global instruction file of Claude Code. `harness install` copies it to `~/.claude/CLAUDE.md`,
and every Claude Code session reads it at the start.

Its first lines import `RTK.md`, `instructions/core.md` and `instructions/research-tree.md`, the
last from the tree instructions. The rest holds the mechanics of Claude Code only:

- the worktrees, which the `WorktreeCreate` hook makes, and `EnterWorktree` and `ExitWorktree`;
- the trust of a new clone, which needs `harness trust --apply` from the user;
- a workflow for fan-out over many repositories;
- the wait for a long command: run the command that gives the answer in the background, never a
  `sleep`;
- `git` and `gh` as the whole command, so that they run outside the Claude Code sandbox;
- the sandbox as the security boundary, and the deny list as protection against accidents.

OpenCode, oh-my-pi and Antigravity do not read this file. They read `opencode/OPENCODE-DELTA.md`,
`omp/OMP-DELTA.md` and `antigravity/ANTIGRAVITY-DELTA.md` in its place. A rule for every frontend
goes into `instructions/core.md`, not here.

## `claude/RTK.md`

The facts about RTK, a proxy that rewrites shell commands so that their output uses fewer tokens.
Under Claude Code, the `PreToolUse` hook `rtk hook claude` does the rewrite. `harness install`
copies the file to `~/.claude/RTK.md`.

The file tells the agent:

- `rtk run`, `rtk proxy`, `rtk curl` and `rtk wget` are denied;
- `rtk hook check '<cmd>'` shows whether a command is rewritten;
- in Claude Code, a pipeline or a redirection turns the rewrite off for the whole command;
- `head` and `tail` are not rewritten;
- `rtk grep` and `rtk rg` stop at a limit per file, so read the first and the last lines;
- use the `Read` tool when the exact bytes matter.

Four frontends read it, each its own copy. `CLAUDE.md` imports `~/.claude/RTK.md`. OpenCode
lists its copy in the `instructions` of `opencode.jsonc`. `OMP-DELTA.md` imports oh-my-pi's copy,
but oh-my-pi runs no rewrite. Antigravity loads its copy, `~/.gemini/config/rules/RTK.md`, as a
rule with `trigger: always_on`, and runs no rewrite either.

## `claude/statusline-command.sh`

The status line of Claude Code. The script reads the session data, as JSON, from its standard
input with `jq`. It prints one line: the model, the effort, the input and output tokens, and the
use of the five-hour and the weekly rate limits. A use below 50 % is green, below 80 % yellow, and
from 80 % red. The five-hour limit also shows the time until it resets.

`harness install` copies the script to `~/.claude/statusline-command.sh`, with mode 0644. The
settings template does not name the script. Point the status line setting of Claude Code at the
installed copy.

The script uses POSIX `sh`, `jq` and `date +%s` only, so it runs on macOS and Linux. Without `jq`
the line shows no values.

## `opencode/adapter.py`

The adapter of OpenCode. It writes OpenCode's part of `harness install`, and it gives the
subcommand `harness permissions`.

The install writes into `$OPENCODE_CONFIG_DIR`, or `~/.config/opencode` if it is not set. The
directory must exist. The adapter writes:

- `opencode.jsonc`, rendered with the profile, with a backup of a file that it replaces;
- `AGENTS.md`, from `OPENCODE-DELTA.md`;
- `agents/<name>.md` for each agent of `agents/`;
- the plugins `plugins/*.ts` and `plugins/guard-paths.json`, rendered from
  [`settings/guard-paths.json`](other.md#guard-paths-json);
- its own copies of the files of the Claude Code layer that OpenCode reads: `RTK.md`,
  `instructions/`, `rules/`, the guard hooks in `hooks/` and the skills in `skills/`.

In each text except `AGENTS.md`, a path below `~/.claude/` names the same path in OpenCode's
directory, so OpenCode reads its own copies. A file `skill-sections/<skill>.md` adds an "Under
OpenCode" section to OpenCode's copy of `skills/<skill>/SKILL.md`, between its frontmatter and its
body. A section file whose skill the install does not copy stops the install with exit status 2.
The install also removes the links in `~/.agents/skills/` that an earlier install wrote, because
OpenCode reads that directory too.

The port of an agent maps the model tier through the model tables of `models.toml`, which
OpenCode shares with oh-my-pi, with the keys of `[opencode]` over them. It turns `tools:` and
`skills:` into a `permission:` block, writes each `mcp__kaimon__<tool>` of the body as
`kaimon_<tool>`, and adds the section of `UNDER-OPENCODE.md` before the body. A
council is a set of copies of an agent on other models, and a seat is one of these copies. The
description of a seat with `verify = true` says that it also judges each verify round, a later
critic round that checks only the fix. The install refuses to replace an `opencode.jsonc` that
holds a literal `Authorization` value, unless you give `--force`. It warns when the Kaimon token
file does not exist, as the oh-my-pi adapter does. An installed agent, plugin, rule or skill with
no copy in the repository is an EXTRA line.

`harness permissions [--apply]` writes the permission block of `opencode.jsonc` and
`settings/guard-paths.json` from the `ask` and `deny` rules of the settings template. Its report
shows that every rule is emitted or dropped with a reason.

`fixtures/` holds the input agents, their expected rendered output, a settings file, and the
expected permission block, path list and report. The cases compare the output with them.

## `opencode/opencode.jsonc`

The configuration template of OpenCode. `harness install` renders it with the profile and writes
it to `opencode.jsonc` in OpenCode's configuration directory.

It sets the default model and the model for background work: the install writes the `medium` and
the `small` model of `models.toml` into them, as [profile.md](../profile.md) says.
Its `instructions` list `RTK.md`,
`instructions/core.md` and `instructions/research-tree.md`, because OpenCode does not follow a
file reference in an instruction file. The template names them below `~/.claude/`, and the
install writes the paths of OpenCode's own copies. The `provider` entries come from
`providers.toml` beside the profile, as [profile.md](../profile.md#the-providers) maps them.
Before them, the install writes one entry for each provider of the `context_limits` of
`models.toml`, with that limit. When a provider is in both, the install stops with exit status 2.
The `mcp` block connects to the Kaimon server at `http://127.0.0.1:2828/`, which
`launchagents/kaimon.plist` starts. The token comes from `~/.config/kaimon/auth-token` when
OpenCode reads the file, so no secret is in the repository. Its request timeout is 300 s, the
timeout of oh-my-pi's `mcp.json`, above Kaimon's own move of a slow eval to the background after
150 s; OpenCode's default is 5 s. When `[setup]` chooses `lean` and
`lean_project` is set, the install adds the local `lean-lsp` server to `mcp`.
`experimental.subagent_depth` is 2,
so that a builder that the dispatcher starts can start `julia-branch-verifier`,
`python-branch-verifier` or a `reader`,
and an `editor` can start a `writer`.
The dispatcher is the session that runs the `build-part` or `build-reviewed` skill. OpenCode
allows one level by default.

The `permission` block is generated. Do not edit it by hand: run `harness permissions --apply`,
which writes it from the settings template. OpenCode takes the last rule that matches, so each
`ask` comes before each `deny`. The `allow` rules of the template are not ported. OpenCode matches
a path pattern against the path relative to the project root, so each `**/X` read rule is followed
by its root form `X`, which `settings/guard-paths.json` leaves out. `external_directory` starts with
`"*": "deny"`: OpenCode's built-in rules allow every path, and a file tool is refused outside the
allow entries that follow.

OpenCode has no sandbox of its own. Outside `agentbox` this permission block is its only control,
and a command inside a string argument escapes it.

## `opencode/OPENCODE-DELTA.md`

The global instruction file of OpenCode. `harness install` writes it as `AGENTS.md` in OpenCode's
configuration directory. There it takes the place of `~/.claude/CLAUDE.md`. The core rules,
`RTK.md` and the tree instructions load beside it through `opencode.jsonc`.

It states the facts of OpenCode:

- which rule file to read before which kind of work, because OpenCode loads no rule by itself;
- under `agentbox` srt holds OpenCode: it limits the hosts to those of `network.toml`, and on Linux
  it hides the credential files and masks the keys and tokens; the shell has no GPU, so GPU code
  runs through Kaimon;
- without `agentbox` there is no sandbox, and the deny list is the only control;
- `external_directory` is OpenCode's own boundary for the file tools;
- pass `workdir` and absolute paths, and do not `cd` inside a command;
- there is no session scratchpad, no worktree hook and no background run;
- the plugins `rtk.ts` and `guards.ts` take the place of the hooks;
- write no `AGENTS.md` in a directory of the tree;
- the skills are OpenCode's copies, loaded with the `skill` tool;
- how to call the agents.

OpenCode reads a directory-scoped `CLAUDE.md` itself when an agent reads a file below it, so the
file has no rule to read one, as `OMP-DELTA.md` has.

The file loads into every session, so keep it small. `opencode.jsonc` gives its budget as 5,632
bytes, and a case of `harness test` fails when the file is larger. `OMP-DELTA.md` and
`ANTIGRAVITY-DELTA.md` have the same budget, which their own cases hold. A rule that only one skill
needs goes into that skill's copy: the installed `build-part` skill carries the rule for its
council of critics, in its *Under OpenCode* section.

`opencode --auto` approves each `ask` rule, `gh pr merge` and `gh release create` among them. Do
not start OpenCode with `--auto` for work that pushes, merges or releases.

## `opencode/UNDER-OPENCODE.md`

The text of the "Under OpenCode" section that the OpenCode adapter puts before the body of an
agent. The section replaces each Claude Code mechanism that the agent uses.

The file has one level-2 section for each mechanism: `intro`, `skills`, `worktree`, `agent` and
`bash`. The adapter takes `intro`, then the section of a council, then the section of each
mechanism that the agent uses: preloaded skills, worktree isolation, the `Agent` tool and the
shell tool. `bash` also says that Claude Code's sandbox does not hold the session, so an agent
without a shell does not get that line. The council rule is the same text under oh-my-pi, from
`lib/harness/frontends.py`, which also assembles the sections of `UNDER-OMP.md` and
`UNDER-ANTIGRAVITY.md`. An agent that uses none of these mechanisms gets no section.

Edit this file to change what every ported agent reads under OpenCode. When a section that the
adapter needs is missing, the install exits with status 2.

## `opencode/plugins/env.ts`

An OpenCode plugin that sets environment variables for every shell command. OpenCode has no
`env` key in its configuration, so the plugin sets the variables in the hook `create.before` of
the shell.

It sets the variables of the `env` of the settings template, less each `CLAUDE_CODE_*` variable,
which has no meaning for OpenCode. These are the variables that oh-my-pi's `.env` needs too:

- `JULIA_PKG_USE_CLI_GIT=true`: Pkg uses the `git` program and not libgit2.
- `JULIA_NUM_THREADS=2` and `OPENBLAS_NUM_THREADS=2`: a part runs up to three critics and a suite
  at the same time, and without a limit each Julia process starts one BLAS thread per core.

The source names no variable. `harness install` writes them into the line `const ENV = {};` of
the copy in `plugins/env.ts` of OpenCode's configuration directory, so a change of the template
reaches OpenCode at the next install. The hook probe `hooks/probe.py` loads the rendered copy
under `node`, so the source holds JavaScript syntax only.

## `opencode/plugins/guards.ts`

The OpenCode plugin of the guard hook. On every tool call it runs the install's copy of the guard
package in `hooks/guard/` of OpenCode's configuration directory, with `--from opencode` and the
interpreter that `guard-paths.json` beside the plugin names under `python`. It sends the event
and the session's directory as JSON on standard input, and throws the reason of an answer that
blocks, which refuses the call. On macOS the guard first runs
[the launcher check](../safeguards/guard-hooks.md#the-launcher-check), which refuses every call of
a session outside `agentbox`. Then its table checks the `shell` call, every Kaimon call
`kaimon_<tool>` and the calls `webfetch` and `websearch`, and no check reads any other tool;
[Guard hooks](../safeguards/guard-hooks.md)
describes each check, the path list and its list in `$OPENCODE_CONFIG_DIR`, the refusal of an
in-place edit such as `sed -i`, and, under `agentbox`, the GPU shell check.

The plugin fails closed. A list that is missing or holds no string `python`, a guard that cannot
start, exits with another status than 0, prints no valid answer or does not answer within 10 s
refuses the call. The guard refuses every call when its list cannot be used, and so does a
`$OPENCODE_CONFIG_DIR/guard-paths.json` that is present and cannot be read, is not JSON, or holds
a `deny` or an `allow` that is no list of strings. A check that would ask refuses too, and the model must ask the user in chat.

The path list checks text only. A path that a command builds at run time passes it.

## `opencode/plugins/rtk.ts`

The OpenCode plugin of RTK. RTK has no hook of its own for OpenCode, so this plugin does the
rewrite. On each `shell` call it runs `rtk hook check <command>`. Exit 0 gives the rewritten
command, which replaces the command of the call.

The plugin never fails a command. When RTK is absent, fails or takes more than 10 s, the command
runs as it is. It calls `rtk` from the `PATH` of OpenCode, as the hook of Claude Code does.
`harness install` warns when no `rtk` is on the `PATH`; the warning does not change its exit
status.

The rewrite differs from the hook of Claude Code: the plugin also rewrites the first command of a
pipeline. So `grep -n p f | cat` stops at the limit of `rtk grep`. For a complete search, use the
`grep` tool.

`harness install` copies the plugin to `plugins/rtk.ts`. OpenCode runs the plugins in the order of
their names, so `guards.ts` checks a command before `rtk.ts` rewrites it.

## `omp/adapter.py`

The adapter of oh-my-pi. It writes oh-my-pi's part of `harness install` and gives no subcommand
of its own.

The install writes into oh-my-pi's agent directory, `$PI_CODING_AGENT_DIR`, or `~/.omp/agent` if
it is not set:

- `harness.yml`, an overlay over oh-my-pi's own `config.yml`, which the install never writes (see
  below);
- `modelRoles.default` in `harness.yml`, the `medium` model of the model tables, and an empty
  `retry.fallbackChains` entry for each model of an agent or a council seat, so that a provider
  error does not move an agent to another model. A model whose chain in `config.yml` names only
  the same model through another provider keeps that chain;
- `models.yml`, after a backup: the providers of `providers.toml` beside the profile, and each
  model of the `context_limits` of `models.toml` with its limit as `contextWindow`. The
  install stops with exit status 2 when a limit is on a provider of `providers.toml`;
- `extensions/guards.ts` and the path list `extensions/guard-paths.json`;
- `AGENTS.md`, from `OMP-DELTA.md`;
- `rules/<name>.md` for each rule that the Claude Code layer installs, with `paths` written as
  `globs`;
- `mcp.json`, with the Kaimon server and a request timeout of 300 s, above Kaimon's own
  move of a slow eval to the background after 150 s, plus `lean-lsp` when `[setup]` chooses `lean`
  and `lean_project` is set;
- `agents/<name>.md` for each agent of `agents/`, with its model and its `thinking-level` from the
  model tables, the section of `UNDER-OMP.md`, and each `mcp__kaimon__<tool>` of the body written
  as oh-my-pi's `mcp__kaimon_<tool>`, as the OpenCode adapter writes OpenCode's name; and a copy
  for each seat of its council;
- its own copies of `RTK.md`, `instructions/`, the guard hooks in `hooks/` and the skills in
  `skills/`. In each text except `AGENTS.md`, a path below `~/.claude/` names the same path in
  oh-my-pi's directory. A file `skill-sections/<skill>.md` adds an "Under oh-my-pi" section to
  oh-my-pi's copy of `skills/<skill>/SKILL.md`, between its frontmatter and its body, as for
  OpenCode.

`harness.yml` sets the approval mode `yolo` and denies the `eval` tool. It writes the Bash rules
of the settings template as `bash.patterns`: every `deny`, then every `ask` as `prompt`, then
`kill *` and `pkill *` as `prompt`, as OpenCode asks for them, then every `allow`. A command that
matches no pattern runs under `yolo`; the guard extension refuses a
`gh pr create` that names no repository and blocks one outside the own organisations. oh-my-pi
reads the file when `PI_CONFIG_FILES` in
`~/.omp/agent/.env` names it, and the install warns until it does; `harness doctor` has the check
`oh-my-pi overlay` for it, as it has `OpenCode directory` for OpenCode. oh-my-pi has no `env`
setting either, so the install also warns, with the lines, until the `.env` or the environment
sets each variable of the template's `env` except the `CLAUDE_CODE_*` variables: the variables
that OpenCode's `plugins/env.ts` gets. It warns when the Kaimon token file does not exist, as the
OpenCode adapter does.

oh-my-pi takes the first pattern that matches, so this order keeps the precedence of Claude Code.
The model tables are the ones that OpenCode reads, with the keys of `[omp]` over them, so the
agents of both frontends run on the same models. The install exits with status 2 when a rule
source is outside the grammar of `render_rule` or in a subdirectory of `rules/`, and when the
table `TOOLS` does not map a tool. An installed rule, agent, extension (a `.ts` or `.js` file
below `extensions/`) or skill with no source is an EXTRA line.

The adapter has no `fixtures/` directory. Its cases run the install on a scratch `HOME`.

## `omp/OMP-DELTA.md`

The global instruction file of oh-my-pi. `harness install` writes it as `AGENTS.md` in oh-my-pi's
agent directory, byte for byte. Its first three lines import oh-my-pi's copies of `RTK.md`,
`instructions/core.md` and `instructions/research-tree.md`, below `~/.omp/agent/`.

It states the facts of oh-my-pi:

- under `agentbox` srt holds oh-my-pi: it limits the hosts to those of `network.toml`, and on Linux
  it hides the credential files and masks the keys and tokens; the shell has no GPU, so GPU code
  runs through Kaimon;
- without `agentbox` there is no sandbox, and `bash.patterns` and the guard extension are the two
  controls;
- oh-my-pi runs no RTK rewrite, so a command runs as typed;
- the approval mode is `yolo`, and the `eval` tool is denied;
- what the guard extension refuses;
- there is no session scratchpad, no worktree hook and no background run, and a long run can go
  to `julia-test-runner`;
- read a `CLAUDE.md` below the working directory yourself;
- write no `AGENTS.md` in a directory of the tree, which OpenCode would read;
- read a rule through `rule://<name>` before work on a file that its globs match;
- the skills are oh-my-pi's copies in `~/.omp/agent/skills/`, read through `skill://<name>`;
- each agent's model is in its frontmatter, and a council seat needs its provider's credentials;
- the dispatcher continues an agent by starting a new one, never by a write to `agent://`, and
  runs a command that a sub-agent returns for approval.

The file loads into every session. A case of `harness test` fails when it has more than 5,632
bytes, the budget of `OPENCODE-DELTA.md`. The installed `build-part` skill carries the rule for its
council of critics, in its *Under oh-my-pi* section.

## `omp/UNDER-OMP.md`

The text of the "Under oh-my-pi" section that the oh-my-pi adapter puts before the body of an
agent. The section replaces each Claude Code mechanism that the agent uses.

The file has one level-2 section for each mechanism: `intro`, `skills`, `worktree`, `agent`,
`bash`, `write` and `pr`. `render_agent` takes `intro`, then the council rule that OpenCode's
section has too, then the section of each mechanism that the agent uses: preloaded skills,
worktree isolation, the `Agent` tool, the shell tool, the write tool, or a body that opens the
pull request. A Kaimon tool needs no section: the body names it by oh-my-pi's name. `bash` says
that Claude Code's sandbox does not hold the session, as OpenCode's does, and has a sub-agent
return a command that needs approval to its caller; `write` forbids a write to another agent; `pr`
has the builder return `gh pr edit` to its caller where the branch has a pull request, a draft or an
open one, and `gh pr create` where it has none. In `skills`, `{skills}` becomes the names of the
agent's skills. An agent that uses none of these mechanisms gets no section.

Edit this file to change what every ported agent reads under oh-my-pi. When a section that the
adapter needs is missing, the install exits with status 2.

## `omp/guards.ts`

The guard extension of oh-my-pi. `harness install` copies it to `extensions/guards.ts` in
oh-my-pi's agent directory. On every tool call it runs the install's copy of the guard package in
`~/.omp/agent/hooks/guard/`, with `--from omp` and the interpreter that `guard-paths.json` beside
the extension names under `python`, sends the event, the working directory and the kind of the
agent as JSON, and returns the answer `{block, reason}` when it blocks. The guard's table checks
each tool call that a glob of `bash.patterns` cannot check:

- `bash`: the shell checks of the guard, the working-tree check of the sandbox check, the
  in-place edit check and, under `agentbox`, the GPU shell check among them, as in OpenCode's
  table, and the path list on the words of the command and on its working directory;
- `mcp__kaimon_<tool>`: the Kaimon, web and token checks;
- `read` and `grep`: the `deny` list on the path;
- `edit` and `write`: the `deny` list, then the `edit` list, then the `ask` list, on each path
  that the call names;
- `write` in a sub-agent: a path `agent://<name>`, which it refuses, because the write wakes a
  parked agent. oh-my-pi gives a sub-agent's context `agent.kind: "sub"`.

A word with a glob character reaches only the names that its glob segment matches, so a pattern
such as `/[0-9]+/` reaches no denied path below `/`.

The path list is `guard-paths.json` beside the extension. Its `deny` is OpenCode's list, its `edit`
the template's `Edit` denies, and its `ask` the template's `Edit` asks, the git hook and workflow
paths, and `adapters/omp/**` of the harness repository, as OpenCode asks for an edit of
`adapters/opencode/**`. The `deny` and `edit` lists also get
`~/.omp/**`. The copies of the skills, the rules and the instructions below `~/.omp/agent/` stay
readable. An optional list `guard-paths.json` in the agent directory, as OpenCode's in
`$OPENCODE_CONFIG_DIR`, adds a `deny` and an `allow`; one that is present and cannot be read, is
not JSON, or holds a `deny` or an `allow` that is no list of strings refuses every call. The
match ignores case. An `ask` match and an "ask" answer of a check refuse the call,
and tell the model to ask the user in chat.

The extension fails closed: a list that is missing or holds no string `python`, a guard that
cannot start, exits with another status than 0, prints no valid answer or does not answer within
10 s blocks the call. The guard checks text only. A path that a command builds at run time
passes, and the `find` and `ast_grep` tools are not checked.

## `antigravity/adapter.py`

The adapter of Antigravity. It writes Antigravity's part of `harness install` and gives no
subcommand of its own.

The install writes below `~/.gemini/`, once Antigravity has made that directory; without it, the
plan holds no file and one warning. The desktop app, the IDE and the CLI `agy` read the one
directory `~/.gemini/config/`. The adapter writes:

- `config/hooks.json`, with one `SessionStart` handler, which runs `install-drift.py` and gives its
  warning to the session, and one `PreToolUse` group with the matcher `*`, which runs the guard
  package with `--from antigravity` by its absolute path on every tool call, each on the
  interpreter of the harness's Python environment;
- the Claude Code layer's copy of the guard package in `config/hooks/guard/` and of
  `install-drift.py` in `config/hooks/`, and the path list `config/guard-paths.json`;
- `config/GEMINI.md`, from `ANTIGRAVITY-DELTA.md`;
- `config/rules/<name>.md`: `RTK.md` and each file of `instructions/` as a rule with
  `trigger: always_on`, and each rule of `rules/` with its `paths` as `trigger: glob`;
- `config/skills/<name>/`, the skills, each `SKILL.md` without its `model:`;
- `config/agents/<name>.md` for each agent of `agents/`, with its model from the table
  `[antigravity]` of `models.toml`, its tools from the table `TOOLS`, and the section of
  `UNDER-ANTIGRAVITY.md`;
- `config/mcp_config.json`, with mode 600 from its first byte and no backup: the file as it is,
  every other byte kept, with `kaimon` set to Kaimon's URL and its token from
  `~/.config/kaimon/auth-token` written out (because Antigravity expands no shell form in a header),
  and `lean-lsp` set when `[setup]` chooses `lean` and `lean_project` is set. With neither server,
  the install leaves the file as it is; a missing token gives one warning;
- three keys of the CLI's `antigravity-cli/settings.json`: `permissions`, `toolPermission` and
  `enableTerminalSandbox`. The merge keeps every other byte of that file (`ownedjson.py`), and
  backs up the file it replaces;
- `config/harness-grants.json`, written after `config/config.json`, recording only the
  harness-owned rules written to `config/config.json` (never adopting pre-existing user grants);
- the same permission rules in the desktop app's grants, `userSettings.globalPermissionGrants` of
  `config/config.json`: each rule once in its list, `allow`, `deny` or `ask`, after the entries
  there. The merge keeps every other byte of the file, so a minified file stays minified, prunes
  rules recorded in `config/harness-grants.json` that the rendered rule set omits, keeps every
  user-added entry, and backs up the file it replaces. The app's grants per project, in
  `config/projects/`, stay as they are.

In each text except `GEMINI.md`, a path below `~/.claude/` names Antigravity's copy, and
`RTK.md` and the files of `instructions/` are in `config/rules/`. Antigravity loads no glob rule
of `config/rules/`, so the delta lists each rule with the files it applies to.

The permission rules are the settings template's: a Bash entry becomes a `command(…)` rule, a Read
or Edit path a `read_file(…)` or `write_file(…)` rule, an `allow` network host `read_url(…)`,
`execute_url(…)` and `download_url(…)` rules, and a `fetch` network host only `read_url(…)` and
`download_url(…)` rules (a host with a denied descendant in portless `deny` gets only
`read_url(…)`). A `*` of an allow rule in regex form matches no text that ends a segment, so
the rule never matches across `;`, `|`, `&`, a substitution or a redirection. A path with a glob
that Antigravity cannot express is dropped, and the guard's path lists cover it. Each MCP tool of a harness-managed server in the template, `mcp__<server>__<tool>` (for `kaimon`
and `lean-lsp`), becomes `mcp(<server>/<tool>)` after the other rules of its list, in `deny`
before the rules of `denyWrite` below: the app needs one grant per MCP tool, and a wildcard such
as `mcp(kaimon/*)` has no effect there. An MCP tool that the template does not name gets no rule,
and the app asks for it.
Then in `allow`, the first word of each command of the template's `sandbox.excludedCommands`,
which Claude Code runs outside its sandbox, becomes a `command(<word>)` rule, unless the list
holds it: `command(gh)`, `command(git)`, `command(glab)` and `command(ps)`, in the CLI's settings
and in the app's grants. Last in `allow`, one `command(regex:…)` rule matches exactly the worktree
hook line that the guard lifts,
`/usr/bin/env -i [-C <repo>] HOME=<home> PATH=… <python> -E -s <hook> add|remove <word>`, so
that the app makes and removes a worktree with no prompt, as Claude Code runs its
`WorktreeCreate` hook. No `unsandboxed(…)` rule is written. The guard applies the template's
Bash denies and asks before these rules, so `git push --force` and `git add -A` are still refused,
and `gh pr merge` still asks. The guard's path list refuses a write to `config/config.json` and `config/harness-grants.json` by
a tool that writes or edits a file, so an agent cannot widen its own grants or alter the managed
grants manifest with one. A command that writes either file gets `ask` from the guard, not `deny`.

The guard hook is the guard package of `hooks/guard/` run with `--from antigravity`: its
Antigravity table reads each tool call and answers with a decision. It runs the ten shell checks
and the working-tree check of the sandbox rule on `run_command`, the Kaimon, web and token checks
on a Kaimon call, and the `deny` list of `guard-paths.json` on each path argument and each
word of a command. A glob in a word, a recursive command, a `cd`, the `Cwd` of a call and the
`SearchPath` of a search also refuse a directory that holds a path of the list; a glob reaches
only the names that its glob segment matches, so a pattern such as awk's `/^## \[Unreleased\]/`
reaches no denied path below `/`. On `run_command`
it applies the template's Bash denies and asks, from the lists `bash_deny` and `bash_ask`, to each
segment of the command, the bodies of `$(…)`, backticks and `( … )` included. A rule matches the
words of a segment from any word, so an assignment, a wrapper such as `env` or a keyword such as
`then` before the command does not hide it, and a quoted word is one word. On a tool that writes
or edits a file, `multi_replace_file_content` included, it also applies the `edit` list, the
template's Edit denies, and the `ask` list, its Edit asks. The `deny` list holds the files of the
layer itself. A refusal becomes `deny`, an ask `force_ask`, a pass on Antigravity's
UI tools (`update_focus`, `update_steps`, `ask_question`), agent tools (`send_message`,
`schedule`, `manage_task`, `manage_subagents`, `invoke_subagent`, `define_subagent`, `finish`),
read-only MCP resource listing (`list_resources`), web search
(`search_web`), built-in browser tool (`webview_browser`) and `read_resource` on a local `file://`
URI without query, fragment, carriage return, newline, tab, backslash or `..` segment resolving
inside `~/Research` `allow`, and a pass on any other tool (including `read_resource` with any of
those URI forms, outside `~/Research` or on non-file URIs, `run_workflow`, `swarm`,
`list_plugin_accounts` and `search_marketplace`) `ask`, which leaves Antigravity's own rules in
force. `run_workflow`'s `ScriptPath` and `read_resource`'s decoded local `file://` path still meet
the path list, so matching denied paths are refused (remote `file://` authorities do not
contribute a path and remain `ask`). It fails closed: a payload that it cannot
read, a path list that
is missing or malformed, and a relative path of a call with no workspace give `deny`, and a guard
that raises prints no decision, which Antigravity reads as a block. A `run_command` that it does
not deny, a `force_ask` included, also gets `"overwrite": {"BypassSandbox": …}`. The value is true
if Claude Code's sandbox rule lifts the line, the line matches a closed grammar, and none of the
screens applies. Git subcommands and options must be on the lift allowlist, so an option that
selects a child executable cannot inherit the exemption. The guard also lifts a line that is the
installed worktree hook's `add` or `remove` alone, under `env -i`. Other shell calls have a false
`BypassSandbox`; a deny and a call of any other tool carry no `overwrite`. A line that stays in the
sandbox and has a top-level part that `git` leads, after any assignment or directory, is a `deny`:
the app's sandbox mounts only the workspace, so git cannot
read `~/.gitconfig` there and stops with `Operation not permitted`, and a retry with
`GIT_CONFIG_GLOBAL=/dev/null` in front matches no grant, so the app asks the user. The reason
names forms that the lift takes with approved subcommands and options,
`git -C <repository> …` alone or joined by `&&`, and
`commit -F <file>` for a message that the grammar does not admit. A git inside `$( … )`,
backticks or a compound command such as a loop is no top-level part, and runs in the sandbox;
`x=$(git …)` is a `deny`, because its reading has `x=$` as an assignment before `git`.

Last in `deny`, each entry of the template's `sandbox.filesystem.denyWrite`, the paths that Claude
Code's sandbox does not let a command write, becomes a `read_file(<path>)` rule, with `~` as the
home directory, unless the list holds it, when the entry is at or below the research root. An
entry outside the research root, such as `~/.gitconfig`, renders no rule and no warning: the
app's sandbox mounts only the workspace, so a sandboxed command cannot write there anyway. The
guard lifts `git` out of the app's sandbox, so a `.git/hooks` or `.git/config` that a sandboxed
command could write would run outside it. The rule is a `read_file` deny because of a probe in the
app. A `write_file` deny of a path below the workspace hid much more than its path, all of
`~/Research/.scratch` in the probe. A `read_file` deny of `<repo>/.git/hooks` and
`<repo>/.git/config` stopped a sandboxed command from reading `.git/config` and from writing either
path, and left the rest of the workspace readable. It also hides the two paths from a sandboxed
read. A sandboxed `git` cannot read `~/.gitconfig` and fails anyway, and a lifted `git` runs
outside the sandbox; a sandboxed tool that reads `.git/config` itself, such as a library that
finds a repository's remote, can no longer read it. The app honours no wildcard in a path, so an
entry `~/Research/**/<rest>` becomes one rule `<repo>/<rest>` for each directory at or below the
research root that holds a `.git` directory, nested repositories included. The walk is the one of
`harness trust`: it skips `.git`, `.scratch`, `.worktrees` and `node_modules`, and follows no
symbolic link. A worktree, whose `.git` is a file, is covered by its main repository. The rules
name each repository by its real path. One warning of the dry run names the number of
repositories that these rules cover. A repository cloned after the install is covered after the
next install, and the dry run then shows the changed number and `config/config.json` as a change.
Any other entry with a wildcard whose directory before the first wildcard is the research root,
above it or below it, gives a warning that names it, and no rule.

The install exits with status 2, before it writes a file, in these cases among others:

- the CLI's `settings.json`, the app's `config.json`, `config/harness-grants.json` or
  `mcp_config.json` is not a regular file or not a JSON object that `jsonio.py` reads, such as one
  with a key twice in one object;
- `config/harness-grants.json` holds an unknown key or an `allow`, `deny` or `ask` value that is
  not a list of strings;
- the app's `userSettings` or `globalPermissionGrants` is not an object, or its `allow`, `deny` or
  `ask` is not a list;
- two sources hold the same path;
- an instruction file or a rule holds an include `@[…](…)` or has 24,000 bytes or more, or the
  global file and the always-on rules together reach the budget that they share, 80,000 bytes; a
  rule with `paths` loads only for a matching file, so it is not in the budget;
- `models.toml` has no `[antigravity]` table, or the table does not give each tier one of the
  words `inherit`, `flash`, `flash_lite` and `pro`;
- `TOOLS` does not map a tool of an agent.

A council of `models.toml` gives one warning for each agent that it names, and writes no seat. An
installed rule, skill, hook or agent with no source is an EXTRA line.

`fixtures/` holds the expected frontmatter and "Under Antigravity" section of four rendered agents,
which the cases compare.

## `antigravity/ANTIGRAVITY-DELTA.md`

The global instruction file of Antigravity. `harness install` writes it as
`~/.gemini/config/GEMINI.md`, byte for byte, in place of `~/.claude/CLAUDE.md`. The core rules,
`RTK.md` and the tree instructions load beside it as always-on rules.

It states the facts of Antigravity:

- the two controls: the terminal sandbox of `agy`, with the rules of its `settings.json`, and the
  guard hook on every tool call, in the app and in `agy`;
- the guard hook decides the sandbox of each command, so the agent does not set `BypassSandbox`;
- git runs as `git -C <repo> …` alone;
- in the app, a call of a subagent that needs a grant shows the app's dialog, as a call of the
  main agent does;
- Antigravity runs no RTK rewrite, so a command runs as typed;
- there is no worktree hook, and a `git worktree add` fails in the sandbox: make the worktree with
  the installed hook's `worktree.py add <branch>` on the harness's interpreter with `-E -s`, both
  by absolute path, under `/usr/bin/env -i -C <repo> HOME=<home> PATH=<the sweep's PATH>`, which
  the guard lifts out of the sandbox (`-C` names the repository, because the main agent's
  `run_command` has no `Cwd`), and leave it to the nightly
  worktree sweep;
- the `Agent` tool is `invoke_subagent`, a subagent replies through `send_message`, and no agent
  sets an effort;
- each agent's model is the Antigravity tier of `[antigravity]`, and a council has no seat;
- read each `CLAUDE.md` on the path to the working directory yourself, because Antigravity reads
  none;
- read a rule of `~/.gemini/config/rules/` before the work that it names, because none loads by
  itself;
- the skills are Antigravity's own copies in `~/.gemini/config/skills/`;
- there is no session scratchpad.

A case of `harness test` fails when the file has more than 5,632 bytes, the budget of
`OPENCODE-DELTA.md`.

## `antigravity/UNDER-ANTIGRAVITY.md`

The text of the "Under Antigravity" section that the Antigravity adapter puts before the body of
an agent. The file has one level-2 section for each mechanism: `intro`, `skills`, `worktree`,
`agent`, `background`, `mcp`, `pr` and `git`. `render_agent` takes `intro`, then the section of
each mechanism that the agent uses: preloaded skills, worktree isolation, the `Agent` tool, a
`run_in_background` in the body, a Kaimon tool, a body that says to open a pull request, or the
shell tool. In `skills`, `{skills}` becomes the names of the agent's skills. An agent that uses
none of these mechanisms gets no section. When a section that the adapter needs is missing, the
install exits with status 2.
