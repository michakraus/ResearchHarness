# Architecture

## The three layers

An installation comes from three layers. `harness install` reads all three and writes the
configuration of each frontend.

| layer | where it is | what it holds |
|:--|:--|:--|
| **the harness** | this repository, public | the neutral sources of the agents, skills, rules, commands and the core instruction file; the adapters of the frontends; the guard hooks; the settings template; the git hooks, workflows and scripts |
| **the profile** | `~/.config/research-harness/`, private | `profile.toml`, every value that names a person, an institution or a machine, and `models.toml`, the model of each tier for each frontend; [profile.md](profile.md) names each key |
| **the tree instructions** | the directory that the profile key `tree_agents` names, private | instruction text about the user's own research tree, in the layout of `~/.claude/` |

The sources of the instruction layer name no person, no repository of a research tree and no
organisation. A value of that kind goes into the profile, and a template of the harness names its
key. `harness leaks` checks the repository for the private strings of the profile. A rule or a fact
about one research tree goes into the tree instructions. `adapters/claude/CLAUDE.md` imports
their `instructions/research-tree.md`, and OpenCode, oh-my-pi and Antigravity read that file too.
So a user adapts the harness without a change of the repository.

## The state in `~/.claude`

`~/.claude/` holds files of four kinds. Each kind has one owner.

| files | owner | how they change |
|:--|:--|:--|
| the installed layer: `CLAUDE.md`, `RTK.md`, the status line script, `agents/`, `skills/`, `rules/`, `instructions/`, `commands/` and `hooks/` | `harness install --apply`, from the harness and the tree instructions | edit the source, then install; the settings template denies an edit of an installed copy |
| the stamp `.harness-install.json` | `harness install --apply` | written after each install; the `SessionStart` hook compares it with the sources |
| the sections `permissions`, `hooks`, `sandbox` and `modelSettings` of `settings.json` | `harness install --apply`, from the settings template | edit the template, then install; the install keeps the other keys of the file |
| everything else: the other keys of `settings.json`, the memory and the sessions below `projects/`, the plans | Claude Code | the harness does not write them |

`~/.claude.json` belongs to Claude Code too. The harness changes two things in it: `harness trust
--apply` sets the trust of each repository of the research tree, and `harness install --apply`
sets the Kaimon entry below `mcpServers`. It does both in `~/.config/claudex/.claude.json` too. The
Julia environment of the scripts is outside `~/.claude/`, in
`~/.local/share/research-harness/julia/`, and the Python environment of the harness is in
`~/.local/share/research-harness/python/`.

## The Claude Code layer

`harness install` also writes the Claude Code layer into `~/.claude/`, from these sources in this
repository: the five neutral directories `agents/`, `skills/`, `rules/`, `instructions/` and
`commands/`, each at its own path below `~/.claude/`; `adapters/claude/`, at the top of
`~/.claude/`; and `hooks/`, which goes to `~/.claude/hooks/`. The last source is the tree
instructions, a private directory of instruction text about the user's own tree that mirrors the
layout of `~/.claude/`; the profile key `tree_agents` names it. The install exits with status 2
when a file of `adapters/claude/` is below a directory that a neutral directory or `hooks/`
installs, when two sources hold the same path, or when an installed path is a symbolic link.

The install writes `~/.claude/settings.json` first, so that a new deny rule is in place before
the files that it protects. It replaces the sections `permissions`, `hooks`, `sandbox` and
`modelSettings` with those of the settings template, rendered with the profile, keeps all other
keys, and saves the old file as a backup. When it cannot merge `settings.json`, the install exits
with status 2 before it writes anything. In `~/.claude.json` and `~/.config/claudex/.claude.json`
it sets `mcpServers.kaimon`, an entry with the Kaimon token as its bearer, and, when `[setup]`
chooses `lean` and `lean_project` is set, `mcpServers.lean-lsp`; it never creates
either file.
After the layer, `--apply` writes the stamp `~/.claude/.harness-install.json`: the sources and a
SHA-256 over the paths, modes and source bytes that it installs. At each session start the
`SessionStart` hook `hooks/install-drift.py` computes the same digest from the sources and warns
when the two differ, when the stamp is missing, or when a source cannot be read. It only warns,
and it exits 0. The settings template makes every installed path an `Edit` deny, so a session
edits the sources.

The neutral directories hold the public instruction layer: the agents, the skills, the rules,
the commands and `instructions/core.md`. `adapters/claude/` holds what is Claude Code's own:
`CLAUDE.md`, `RTK.md` and the status line script. None of them names a repository or an
organisation; a fact about the user's own tree goes into the tree instructions, and `CLAUDE.md`
imports their `instructions/research-tree.md`. Edit a file here, not its installed copy in
`~/.claude/`, which the next `--apply` overwrites. The OpenCode agents are rendered from
`agents/`.

## The neutral vocabulary

The `model:` and the `tools:` of an agent in `agents/` and a skill in `skills/` name no frontend.
`model:` is a tier, and each `tools:` item a neutral tool; each adapter maps them to its
frontend. On a source with any other value, the install exits with status 2 and names the file;
it does the same on a wildcard such as `mcp/kaimon/*`. Every other frontmatter key keeps its name
and its value, and the body keeps Claude Code's tool names.

| neutral, in `agents/` and `skills/` | Claude Code | OpenCode | oh-my-pi | Antigravity |
|:--|:--|:--|:--|:--|
| `model: large`, `medium`, `small` | the `[claude]` table: `opus`, `sonnet`, `haiku` | the shared `[models]` table, with `[opencode.models]` over it | the shared `[models]` table, with `[omp.models]` over it, as the literal `provider/model`; the `default` role takes the `medium` model | the `[antigravity]` table, a tier of Antigravity: `inherit`, `flash`, `flash_lite` or `pro`; the example gives `inherit`, `flash`, `flash_lite` |
| `read`, `edit`, `write`, `grep`, `glob` | `Read`, `Edit`, `Write`, `Grep`, `Glob` | `read`, `edit`, `edit`, `grep`, `glob` | `read`, `edit`, `write`, `grep`, `glob` | `view_file` and `list_dir`, `replace_file_content`, `write_to_file`, `grep_search`, `find_by_name` |
| `shell` | `Bash` | `bash` | `bash` | `run_command` |
| `agent` | `Agent` | `task` | `task` | `invoke_subagent` |
| `web_search`, `web_fetch` | `WebSearch`, `WebFetch` | `websearch`, `webfetch` | `web_search`, `read` | `search_web`, `read_url_content` |
| `mcp/kaimon/<tool>` | `mcp__kaimon__<tool>` | `kaimon_<tool>` | `mcp__kaimon_<tool>` | no name in `tools:`, which refuses `call_mcp_tool`; the agent gets `inheritMcp: true` and calls Kaimon through `call_mcp_tool` |

An Antigravity agent can name a tier only, never a model: its `model:` is one of the four words
`inherit`, `flash`, `flash_lite` and `pro`, and the account maps each word to a model. `inherit`
runs a subagent on the session model, and no agent sets an effort. The install exits with status 2
on any other word in `[antigravity]`. The file tools above are those of a subagent's default set,
not the main agent's `read_file`, `edit_file` and `write_file`; `tools:` accepts both families. An
agent with no tool gets `tools: []`.

The Claude Code layer copies an agent or a skill with these two values rewritten in place and
every other byte as it is. When a table of `models.toml` names a tier by its old name, `opus`,
`sonnet` or `haiku`, the install exits with status 2 and names the rename. It does the same when
`[setup]` chooses `claude` and `models.toml` has no `[claude]` table, and when a `[claude]` model
holds a control character or YAML reads it as a boolean or null. A model name that does not start
with a letter, or that holds
a character other than letters, digits and `. _ - [ ]`, such as a Bedrock or a Vertex model ID,
is written into `model:` double-quoted, as JSON writes a string.

## The OpenCode and oh-my-pi adapters

OpenCode reads `adapters/opencode/OPENCODE-DELTA.md`, which `harness install` writes as `AGENTS.md` in
OpenCode's configuration directory, in place of `~/.claude/CLAUDE.md`. `RTK.md`,
`instructions/core.md` and `instructions/research-tree.md` reach it through `instructions` in
`opencode.jsonc`. `CLAUDE.md` holds the Claude Code mechanics only. Like oh-my-pi, OpenCode reads
its own copies: the install writes `RTK.md`, `instructions/`, `rules/`, the guard hooks in
`hooks/` and the skills in `skills/` into its configuration directory. In each copied text, a
path below `~/.claude/` names the same path there.

oh-my-pi gets its permission layer from the same settings template. `harness install` writes
the overlay `harness.yml` into its agent directory, `$PI_CODING_AGENT_DIR`, or `~/.omp/agent` if
it is not set. The overlay sets `tools.approvalMode: yolo` and denies the `eval` tool. The install
converts the template's Bash rules to `bash.patterns` in this order: all `deny` rules, then all
`ask` rules (as `prompt`), then `kill *` and `pkill *` as `prompt`, as OpenCode asks for them,
then all `allow` rules. oh-my-pi applies the first rule that matches.
The install never writes oh-my-pi's own `config.yml`, which its setup and its settings panel
write. oh-my-pi reads `harness.yml` over it when `PI_CONFIG_FILES` in the `.env` of the agent
directory names it, and the install warns until it does. Beside it go `extensions/guards.ts`,
from `adapters/omp/guards.ts`, and the rendered path list `extensions/guard-paths.json`. The
extension does these checks:

- On every tool call, it runs the guard package from oh-my-pi's own copy in `hooks/guard/`, with
  `--from omp` and the interpreter that `guard-paths.json` names, and applies its answer.
- It applies the template's read denies on `read`, `grep` and `bash`, and its Edit denies on
  `edit` and `write`. It adds `~/.omp/**` to both lists, but its copies of the skills, the rules
  and the instructions stay readable.
- It refuses the paths of the template's Edit asks on `edit` and `write` too, and tells the model
  to ask the user in chat.
- It blocks the call when a guard cannot run, fails or times out.

oh-my-pi reads the same instructions. `harness install` writes `adapters/omp/OMP-DELTA.md` as
`AGENTS.md` in its agent directory; its first lines import oh-my-pi's own copies of `RTK.md`,
`instructions/core.md` and `instructions/research-tree.md`, and the rest states the facts of
oh-my-pi. Each rule that the Claude Code layer installs goes to `rules/<name>.md` there. The
install writes its frontmatter anew as `globs: <JSON list>` and `description: <JSON string>`,
which YAML reads as the source's `paths` and `description`. oh-my-pi lists the rule by its name,
globs and `description`. The frontmatter of a rule source must hold one line
`description: <text>`, with a text that is not blank, at most one line `paths: ["…", …]`, and no
other line. No line of it can hold a tab, or start or end with whitespace. On any other rule
source, the install exits with status 2; `render_rule` gives the full grammar. It also exits with
status 2 on a rule source in a subdirectory of `rules/`, because oh-my-pi reads no subdirectory.
The skills are oh-my-pi's own copies in `skills/`, which it reads through `skill://`.

oh-my-pi gets the agents, the models and the MCP entry too. Each agent of `agents/` goes to
`agents/<name>.md` in its agent directory, with these fields:

- `name` and `description`;
- `tools`, mapped by the table `TOOLS` of `adapters/omp/adapter.py`; the install exits with
  status 2 on a tool that the table does not map;
- `model`, the model of its tier or its override;
- `thinking-level`, its effort from the model tables;
- `skills`, as `autoloadSkills`;
- the body, after an "Under oh-my-pi" section from `adapters/omp/UNDER-OMP.md` for an agent that
  uses a Claude Code mechanism, with each `mcp__kaimon__<tool>` written as `mcp__kaimon_<tool>`.
  The OpenCode adapter writes its "Under OpenCode" section from
  `adapters/opencode/UNDER-OPENCODE.md` by the same rule (`frontends.under`).

A council is a set of copies of an agent on other models, and each copy is a seat; each seat gets
its own file. The model tables of
`models.toml`, which OpenCode shares, give the model of each tier, `large`, `medium` and `small`;
`harness.yml` holds `modelRoles.default`, the `medium` model.
`mcp.json` holds Kaimon alone, over HTTP, with its token read from
`~/.config/kaimon/auth-token` by a command when oh-my-pi connects, so that no secret is in the
file.

## The Antigravity adapter

Antigravity reads `~/.gemini/config/`. `harness install` writes
`adapters/antigravity/ANTIGRAVITY-DELTA.md`, `RTK.md`, `instructions/core.md` and
`instructions/research-tree.md` as always-on rules in `~/.gemini/config/rules/`, and the rules of
`rules/` and the tree instructions as on-demand rules there. It copies the skills into
`~/.gemini/config/skills/` and the guard package into `~/.gemini/config/hooks/guard/`, and renders
each agent of `agents/` into `~/.gemini/config/agents/<name>.md` with the tier from `[antigravity]`
of `models.toml`, the mapped `tools:`, `inheritMcp: true` when the source names a Kaimon tool, and
an "Under Antigravity" section from `adapters/antigravity/UNDER-ANTIGRAVITY.md` where needed. It
also writes `hooks.json`, which runs the guard package with `--from antigravity` on `PreToolUse`
and `install-drift.py` on `SessionStart`, `guard-paths.json`, `mcp_config.json` for Kaimon and
`lean-lsp`, the
permission rules of the CLI `agy` in `~/.gemini/antigravity-cli/settings.json`, and the grants of
the desktop app in `~/.gemini/config/config.json`.

## Layout

The sources of the instruction layer are neutral: they belong to no one frontend. What is one
frontend's own goes below `adapters/<frontend>/`. The other top-level directories belong to no
frontend either: `hooks/` holds the guard hooks that all four frontends call,
`settings/` the policy source of all four frontends, and the rest the tools.

| directory | holds |
|:--|:--|
| `agents/`, `skills/`, `rules/`, `instructions/`, `commands/` | the neutral sources: the agents, skills, rules, the core instruction file and the commands, which `harness install` copies into `~/.claude/` at the same path, and from which it renders the OpenCode, oh-my-pi and Antigravity agents, the oh-my-pi and Antigravity rules and the Antigravity skills |
| `adapters/claude/` | Claude Code's own: `CLAUDE.md`, `RTK.md` and the status line script, which `harness install` copies to the top of `~/.claude/` |
| `adapters/opencode/` | the OpenCode configuration, plugins and global instruction file |
| `adapters/omp/` | the oh-my-pi guard extension, global instruction file and agent text |
| `adapters/antigravity/` | the Antigravity guard hook, global instruction file and agent text |
| `bin/`, `lib/harness/` | the `harness` command |
| `adapters/<frontend>/adapter.py` | each frontend's part of the `harness` command, which `lib/harness/frontends.py` loads: the Claude Code layer, the settings and the trust; the generators of the OpenCode agents and permission block; the generator of oh-my-pi's `harness.yml`, `models.yml`, rules, agents and `mcp.json`; the generator of Antigravity's `hooks.json`, permission rules, rules, skills, agents and `mcp_config.json` |
| `hooks/` | the shared hooks: the guard hooks, Claude Code `PreToolUse` hooks that refuse unsafe shell commands, which OpenCode, oh-my-pi and Antigravity call too, the `SessionStart` hook that warns when `~/.claude/` is behind its sources, which Antigravity runs too, the other hooks of Claude Code, such as `worktree.py` and `prompt-log.py`, and their test cases (`probe.py`) |
| `settings/` | the permission and sandbox settings template, the policy source of all four frontends, `guard-paths.json`, the deny list that the guards of OpenCode, oh-my-pi and Antigravity share and that `harness permissions` derives from the template, and `network.toml`, the hosts from which the install generates the network rules of Claude Code and Antigravity |
| `githooks/` | git hooks and GitHub Actions workflow templates for Julia packages, and the Julia scripts that check them; `lib/harness/githooks.py` installs them |
| `scripts/` | Julia test, mutation, and code-structure tools; transcript and lint tools |
| `launchagents/` | macOS launch agent templates |
| `sandbox/` | `daemon.toml`, the file rules of the Seatbelt profiles of the Kaimon and julia-update launch agents and of their `bwrap` arguments on Linux, `jobbox`, the launcher of those two jobs under `bwrap`, and `probe-daemon.jl`, the probes of the confined server, and `shims/ps`, the `ps` first on the Kaimon job's `PATH` |
| `systemd/` | the `systemd --user` unit templates of the same jobs, for Linux |
| `tests/` | external `selftest` suites (`tests/harness/`, `tests/adapters/`, `tests/guard/`), the guard corpus (`tests/guard/corpus.jsonl`), and the queries of the skill-trigger test (`tests/skill-triggers/`) |
| `ast-grep/`, `fatou.toml` | linter configuration |
| `agent-workflows/` | workflow scripts that run one task over many repositories in parallel |
| `examples/` | the example profile, model tables, providers, network overlay and repository table, and the dotfiles kit `examples/dotfiles/`, a chezmoi source with placeholder data that [`dotfiles-command.md`](dotfiles-command.md) describes |
| `docs/` | the pages of the documentation site in `docs/src/`, and its VitePress build |
