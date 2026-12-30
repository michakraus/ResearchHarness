"""The adapter of oh-my-pi: its configuration overlay harness.yml, its models.yml, its guard
extension, its AGENTS.md, its rules, its agents, its mcp.json, and its own copies of the shared
files. oh-my-pi has no subcommand of its own.

`harness install` writes these files into oh-my-pi's agent directory, $PI_CODING_AGENT_DIR, else
~/.omp/agent, after the Claude Code layer is planned, whose rules and shared files it copies. An
installed rule, agent, extension or skill with no source is EXTRA, with its removal command; the install
leaves it:

  harness.yml                 the approval mode and `bash.patterns`, from the settings template,
                              `modelRoles.default` from the `models` of models.toml, and an empty
                              `retry.fallbackChains` entry for each model of an agent or a seat
                              except one whose config.yml chain only switches the provider
                              (render_config, load_models): an overlay that oh-my-pi reads when
                              `PI_CONFIG_FILES` names it (`overlay_warning`)
  models.yml                  the providers of providers.toml beside the profile
                              (harness.providers), and each model of the `context_limits` with its
                              limit as `contextWindow` (`render_models`), after a backup; none
                              when both are empty
  extensions/guards.ts        adapters/omp/guards.ts: each tool call to the guard package in hooks/
                              with `--from omp`, which checks it
  extensions/guard-paths.json the path list (`guard_paths`): the `deny` of
                              settings/guard-paths.json, the template's Edit
                              denies, its Edit asks, frontends.EDIT_SCOPE_ASKS and
                              OMP_EDIT_ASKS; and under `python` the environment's
                              interpreter (install.python_interpreter), which runs the guard
  AGENTS.md                   adapters/omp/OMP-DELTA.md, byte for byte; its first lines import
                              oh-my-pi's copies of RTK.md, the core and the tree instructions
  rules/<name>.md             each rule that the Claude Code layer installs, as it renders it, with
                              its `paths` and `description` written as the JSON values `globs` and
                              `description` (`render_rule`); a rule source outside that grammar
                              exits 2, and so does one in a subdirectory of rules/
  mcp.json                    the Kaimon server over HTTP, with a request timeout above Kaimon's
                              own move of a slow eval to the background, plus `lean-lsp` when
                              `[setup]` chooses `lean` and `lean_project` is set (`render_mcp`)
  agents/<name>.md            each agent of agents/, its tools mapped by TOOLS, its model and
                              its thinking level from the model tables, and an "Under oh-my-pi"
                              section from adapters/omp/UNDER-OMP.md, as OpenCode's adapter
                              writes its own (frontends.under), and each `mcp__kaimon__<tool>`
                              of the body as `mcp__kaimon_<tool>` (`render_agent`); then a copy
                              of an agent for each seat of its council
  RTK.md, instructions/,      copies of the Claude Code layer's files that frontends.shared names:
  hooks/, skills/             the guard package that guards.ts runs, and the skills that oh-my-pi
                              reads from skills/ before ~/.agents/skills/; a skill with a file
                              adapters/omp/skill-sections/<skill>.md gets that file as an "Under
                              oh-my-pi" section between its frontmatter and its body
                              (frontends.skill_sections)

Every text but AGENTS.md names oh-my-pi's copies, not Claude Code's (frontends.relocate).
oh-my-pi auto-discovers only `.ts` and `.js` files below extensions/, so the path list there is
data for guards.ts and no extension of its own. It lists a rule by its name, `globs` and
`description`, and the model reads the body through `rule://<name>`; a rule with no `description`
that YAML reads as a non-blank string, and no `alwaysApply`, is never used, so a rule source
outside the grammar of `render_rule` exits 2. The model reads a skill through `skill://<name>`.

THE MODES. `tools.approvalMode: yolo` runs every call without a prompt; a `deny` pattern still
refuses, a `prompt` pattern still asks, and both run before the mode is read. oh-my-pi runs every
sub-agent in `yolo` anyway. `tools.approval.edit` and `write` are `allow`; the guard extension
refuses the paths of the template's Edit denies, and those of its Edit asks, which it cannot ask
for: it tells the model to ask the user in chat. `tools.approval.eval` is `deny`: `bash.patterns`
does not reach the `eval` tool, which can spawn a shell.

THE PATTERNS are the template's Bash entries, rendered with the profile: every `deny` as `deny`,
then every `ask` as `prompt`, then every `allow` as `allow`, each list in the template's order;
after the asks, frontends.SIGNAL_ASKS as `prompt`, as OpenCode asks for them. Claude
Code resolves by category, deny before ask before allow; oh-my-pi takes the first rule that
matches, so this order keeps Claude Code's precedence. oh-my-pi's glob has one wildcard, `*`, which
matches any text, as Claude Code's does. Two forms of Claude Code's have no direct glob: the
suffix `:*` of a prefix rule renders to `*` after the same prefix, and a bare `Bash` to `*`;
`bash_patterns` lists each such entry.
`deny` and `prompt` also match each segment of a compound command, and `allow` only a whole
command, so no rule is split, and `bash.allowCompoundCommands` stays off. A command that matches
no rule runs under `yolo`. The guard extension decides the commands that must not run so, such as
a `gh pr create` that names no repository, which it refuses, or one outside the own organisations,
which it blocks with the reason to ask the user.

THE MODELS. oh-my-pi reads the model tables that it shares with OpenCode, with the keys of [omp]
over them (profile.model_tables), so that its agents run on the models that OpenCode's run on.
An agent's model is its override, else
its tier's model; its thinking level is its `variants` or `reasoning_effort` entry, else its
model's `model_variants` entry, where oh-my-pi has that level. `modelRoles.default` is the model
of DEFAULT_TIER, so that oh-my-pi picks no model by itself. Each model that an agent or a council
seat runs on gets an empty chain in `retry.fallbackChains`: after a provider error, oh-my-pi's
retry looks up the chain of the failing model, an exact model key before a role and `default`
(`session/retry-fallback-chains.ts`), and a chain with no other model switches to none. So a
seat fails on its own model and does not run on another one. A model whose chain in config.yml
names only the same model through another provider, `opendesign/m` to `opencode-go/m`, gets no
empty chain: that chain switches the account, not the model, and the session keeps it where an
agent shares its model. The install reads config.yml for this (config_chains), so a changed chain
there takes effect at the next install. oh-my-pi merges a mapping of the overlay into
config.yml's key by key (`config/settings.ts`), so a chain that config.yml gives any other model
or role stays. The overlay enables no foreign configuration source (`enabledProviders`), so
oh-my-pi imports neither ~/.claude.json nor OpenCode's MCP servers.

THE OVERLAY. config.yml is oh-my-pi's own: its setup and its settings panel write it, and it
rewrites the whole file as YAML, with keys such as `setupVersion` and `theme`. The install never
writes it. oh-my-pi reads each file that `PI_CONFIG_FILES` names, separated by `:`, after
config.yml and over it, and never writes one (`config/settings.ts`); it loads the agent
directory's `.env` into the environment before (`utils/src/env.ts`). So `PI_CONFIG_FILES` in that
`.env` names harness.yml, and the harness's keys hold over what oh-my-pi writes. The install warns
when neither the environment nor the `.env` names it; it never writes the `.env`, which holds the
user's keys. oh-my-pi has no `env` setting either, so the install warns, with the lines, when
neither sets a shell variable of the settings template's `env` (`env_warning`), the variables
that OpenCode's plugins/env.ts gets at install (frontends.template_env). It warns as OpenCode's
does when the Kaimon token of mcp.json is missing (frontends.kaimon_token_warnings).

harness.yml is JSON below a comment header: JSON is YAML, and the cases read it back with the
standard library.
"""

import argparse
import json
import os
import pathlib
import re
import sys
import types
from typing import Any, cast

from harness import REPO, HarnessError, frontends, frontmatter, install, jsonio, providers
from harness import profile as profile_module

NAME = "omp"
TEMPLATES = []
RESTART = "Restart oh-my-pi: its installed files changed, and a running session keeps the files it has read."

SOURCE = REPO / "adapters" / "omp"
SETTINGS = REPO / "settings" / "settings.proposal.json"
GUARD_PATHS = REPO / "settings" / "guard-paths.json"
# Each file <skill>.md here is the "Under oh-my-pi" section of oh-my-pi's copy of
# skills/<skill>/SKILL.md (frontends.skill_sections).
SKILL_SECTIONS = SOURCE / "skill-sections"
# The "Under oh-my-pi" section of the agents: one `## <mechanism>` rule each (under_omp).
UNDER = SOURCE / "UNDER-OMP.md"
# The template's lists, in the order oh-my-pi must see them, with oh-my-pi's approval for each.
APPROVAL = [("deny", "deny"), ("ask", "prompt"), ("allow", "allow")]
# The edit that asks here with no rule of the template: the repository's own oh-my-pi sources, as
# OpenCode's asks for `{harness}/adapters/opencode/**`.
OMP_EDIT_ASKS = ("{harness}/adapters/omp/**",)

# The configuration overlay that the install writes, beside oh-my-pi's own config.yml.
OVERLAY = "harness.yml"
HEADER = """\
# Generated by `harness install` from settings/settings.proposal.json of the harness
# repository and the model tables of models.toml; an edit here is replaced by the next install.
# oh-my-pi reads it over config.yml when PI_CONFIG_FILES names it. JSON is YAML.
"""
# The form of an `apiKey` that names an environment variable.
API_KEY_VARIABLE = re.compile(r"[A-Z_][A-Z0-9_]*")
MODELS_HEADER = """\
# Generated by `harness install` from providers.toml beside the profile and the context limits of
# models.toml; an edit here is replaced by the next install, after a backup. JSON is YAML.
"""

# The neutral tool name of frontmatter.TOOLS -> oh-my-pi's, from
# packages/coding-agent/src/tools/builtin-names.ts of oh-my-pi at d9ee5e6. oh-my-pi's `read` also
# reads a URL, so web_fetch is `read`.
TOOLS = {
    "read": "read",
    "edit": "edit",
    "write": "write",
    "grep": "grep",
    "glob": "glob",
    "shell": "bash",
    "agent": "task",
    "web_search": "web_search",
    "web_fetch": "read",
}
# Kaimon is the one server of mcp.json, and oh-my-pi names its tool `mcp__<server>_<tool>`; an
# agent's body names it as Claude Code does, `mcp__kaimon__<tool>`.
MCP_PREFIX, OMP_MCP_PREFIX, BODY_MCP_PREFIX = frontmatter.MCP, "mcp__kaimon_", "mcp__kaimon__"
KAIMON_URL = "http://127.0.0.1:2828/"
KAIMON_TOKEN = frontends.KAIMON_TOKEN
# oh-my-pi cuts an MCP request after its server's `timeout` in milliseconds, 30 s when none is
# set (`mcp/timeout.ts`; `OMP_MCP_TIMEOUT_MS` holds over both). Kaimon moves an eval that takes
# longer than KAIMON_GATE_PROMOTE_AFTER, 150 s in launchagents/kaimon.plist, to the background and
# answers with its id, so a call ends inside this timeout.
KAIMON_TIMEOUT_MS = 300_000
# The tiers, the keys of `models` in models.toml; the model of DEFAULT_TIER is also the
# default model, `modelRoles.default`.
TIERS = frontmatter.TIERS
DEFAULT_TIER = "medium"
# oh-my-pi's thinking levels that an agent's `effort` can name; any other effort is dropped.
THINKING_LEVELS = {"off", "minimal", "low", "medium", "high", "xhigh", "max"}
# The names oh-my-pi reserves for the top-level session and an unnamed subagent.
RESERVED = {"main", "sub"}


def agent_dir(home: pathlib.Path | None = None) -> pathlib.Path:
    """oh-my-pi's agent directory: $PI_CODING_AGENT_DIR, else ~/.omp/agent."""
    return pathlib.Path(
        os.environ.get("PI_CODING_AGENT_DIR") or (home or pathlib.Path.home()) / ".omp" / "agent"
    )


def bash_patterns(permissions: dict[str, list[str]]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """([(match, approval)], [(rule, match)]) of the Bash entries of `permissions`: the patterns
    in oh-my-pi's order, with frontends.SIGNAL_ASKS as `prompt` after the template's asks, and each
    entry whose `:*` suffix was rendered as `*`."""
    patterns: list[tuple[str, str]] = []
    rewritten: list[tuple[str, str]] = []
    for action, approval in APPROVAL:
        for rule in permissions.get(action, []):
            m = re.fullmatch(r"Bash(?:\((.*)\))?", rule, re.S)
            if m is None:
                continue
            match = m.group(1)
            if match is None:  # a bare `Bash` is every command
                match = "*"
                rewritten.append((rule, match))
            elif match.endswith(":*"):
                match = match[:-2] + "*"
                rewritten.append((rule, match))
            patterns.append((match, approval))
        if action == "ask":
            patterns.extend((match, approval) for match in frontends.SIGNAL_ASKS)
    return patterns, rewritten


def agent_models(models: profile_module.ModelTables) -> list[str]:
    """The models that an agent or a council seat can run on, sorted, from load_models' tables
    `models`: each tier's model, each override and each seat's model."""
    seats = [s.model for council in models.councils.values() for s in council]
    return sorted({*models.tiers.values(), *models.model_overrides.values(), *seats})


def json_value(text: str, where: str) -> Any:
    """The JSON value of `text`, of any type, read by `jsonio`; a refusal raises HarnessError, which
    names `where`. Each caller reads the keys of the value as its own code checks them."""
    return jsonio.loads(text, where=where, top=object)


def config_chains(text: str) -> dict[str, list[str]]:
    """{key: [selector]} of `retry.fallbackChains` in `text`, oh-my-pi's config.yml, in the block
    form that oh-my-pi writes: `retry:`, `  fallbackChains:`, `    <key>:`, `      - <selector>`,
    each key and selector plain or quoted. A key in any other form is left out, and so gets the
    empty chain of render_config."""

    def unquote(s: str) -> str:
        """`s` without its quotes: a double-quoted `s` read as a JSON string, a single-quoted one cut."""
        if s[:1] == '"':
            return jsonio.loads(s, where="config.yml", top=str)
        return s[1:-1] if s[:1] == "'" else s

    chains, section, key = {}, None, None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        body = line.strip()
        if indent == 0:
            section = "retry" if body == "retry:" else None
        elif section and indent == 2:
            section = "chains" if body == "fallbackChains:" and section in ("retry", "chains") else "retry"
            key = None
        elif section == "chains" and indent == 4:
            key = None
            if body.endswith(":"):
                try:
                    key = unquote(body[:-1].strip())
                except HarnessError:
                    key = None
                if key is not None:
                    chains[key] = []
        elif section == "chains" and indent == 6 and key is not None:
            try:
                if not body.startswith("- "):
                    raise ValueError(body)
                chains[key].append(unquote(body[2:].strip()))
            except ValueError, HarnessError:
                chains.pop(key, None)
                key = None
    return chains


# A thinking-level suffix of an oh-my-pi model selector, `<provider>/<id>:<level>`.
LEVEL_SUFFIX = re.compile(r":(?:off|minimal|low|medium|high|xhigh|max)$")


def same_model(model, chain):
    """True when `chain` holds a selector and each one names `model`, `<provider>/<id>`, through
    another provider: `<other>/<id>`, `<other>/*`, either with a thinking level. Such a chain
    switches the account, not the model, so a council seat keeps its model. A key with no
    selector is YAML's null, which oh-my-pi ignores, and then its `default` chain applies."""
    provider, _, ident = model.partition("/")
    for selector in chain:
        other, _, rest = LEVEL_SUFFIX.sub("", selector).partition("/")
        if other == provider or rest not in (ident, "*"):
            return False
    return bool(chain)


def render_config(
    profile: profile_module.Profile,
    models: profile_module.ModelTables,
    chains: dict[str, list[str]] | None = None,
) -> str:
    """The text of the overlay OVERLAY, with the settings template rendered with `profile`,
    `modelRoles.default` the model of DEFAULT_TIER in `models`, load_models' tables, and an empty
    fallback chain for each model of agent_models except one whose chain in `chains`, config.yml's
    (config_chains), only names the same model through another provider."""
    chains = chains or {}
    permissions = json_value(profile_module.render_file(SETTINGS, profile), str(SETTINGS))["permissions"]
    patterns, _ = bash_patterns(permissions)
    config = {
        "tools": {"approvalMode": "yolo", "approval": {"eval": "deny", "edit": "allow", "write": "allow"}},
        "bash": {
            "allowCompoundCommands": False,
            "patterns": [{"match": match, "approval": approval} for match, approval in patterns],
        },
        "modelRoles": {"default": models.tiers[DEFAULT_TIER]},
        "retry": {
            "fallbackChains": {
                model: []
                for model in agent_models(models)
                if not (model in chains and same_model(model, chains[model]))
            }
        },
    }
    return HEADER + json.dumps(config, indent=2, ensure_ascii=False) + "\n"


def render_models(
    models: profile_module.ModelTables, own: dict[str, Any], where: str | pathlib.Path = "providers.toml"
) -> str | None:
    """The text of models.yml: `own`, oh-my-pi's entries of the providers of `where`
    (harness.providers), then each context limit of `models` as the `contextWindow` of its model,
    `providers.<provider>.modelOverrides.<model>`; None when both are empty. A context limit of a
    model with no `<provider>/`, or on a provider of `own`, exits 2."""
    # oh-my-pi reads an `apiKey` that names a variable as that variable's value, and runs one that
    # starts with `!`; any other value, which oh-my-pi's own keys of a provider may give, is the key
    # itself, which belongs in no file. The message names the provider, never the value.
    if wrong := [
        p
        for p, v in own.items()
        if "apiKey" in v
        and not (
            isinstance(v["apiKey"], str)
            and (API_KEY_VARIABLE.fullmatch(v["apiKey"]) or v["apiKey"].startswith("!"))
        )
    ]:
        raise HarnessError(
            f"{where}: `apiKey` of the provider {', '.join(wrong)} is no variable name and no "
            "`!command`: name the variable that holds the key, such as "
            '"AZURE_COGNITIVE_SERVICES_API_KEY", and set that variable in ~/.omp/agent/.env'
        )
    providers = json_value(json.dumps(own), "the providers")  # a copy, so that the limits do not change `own`
    for selector, limit in models.context_limits.items():
        provider, sep, model = selector.partition("/")
        if not (sep and provider and model):
            raise HarnessError(
                f"{models.path}: the context limit of {selector!r} names no `<provider>/<model>`"
            )
        if provider in own:
            raise HarnessError(
                f"{models.path}: a context limit names the provider {json.dumps(provider)}, "
                f"which {where} defines too; put the limit there, as the model's `context`"
            )
        override = providers.setdefault(provider, {}).setdefault("modelOverrides", {}).setdefault(model, {})
        override["contextWindow"] = limit
    if not providers:
        return None
    return MODELS_HEADER + json.dumps({"providers": providers}, indent=2, ensure_ascii=False) + "\n"


def guard_paths(profile):
    """The text of extensions/guard-paths.json, rendered with `profile`: under `deny` the `read`
    denies of OpenCode's path list, for `read`, `grep` and `bash`; under `edit` the template's
    `Edit` and `Write` denies, and under `ask` its `Edit` and `Write` asks and the paths of
    frontends.EDIT_SCOPE_ASKS and OMP_EDIT_ASKS, for `edit` and `write`, each `//` prefix of Claude
    Code's as `/`."""
    rendering = cast("profile_module.Profile", profile)
    deny = json_value(profile_module.render_file(GUARD_PATHS, rendering), str(GUARD_PATHS))["deny"]
    permissions = json_value(profile_module.render_file(SETTINGS, rendering), str(SETTINGS))["permissions"]
    lists = {"deny": [], "ask": []}
    for action, paths in lists.items():
        for rule in permissions.get(action, []):
            # The template holds no `Write(` rule; one added there would refuse the same tools, so
            # it is read here too.
            m = re.fullmatch(r"(?:Edit|Write)\((.*)\)", rule, re.S)
            if m is not None and (path := re.sub(r"^//+", "/", m.group(1))) not in paths:
                paths.append(path)
    scope_asks: list[str] = [
        profile_module.render_line(p, profile)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        for p in (*frontends.EDIT_SCOPE_ASKS, *OMP_EDIT_ASKS)
    ]
    lists["ask"] += [p for p in scope_asks if p not in lists["ask"]]
    out = {"deny": deny, "edit": lists["deny"], "ask": lists["ask"]}
    return json.dumps(out, indent=2, ensure_ascii=False) + "\n"


def interpreted(text: str) -> str:
    """The path list `text` with the environment's interpreter (install.python_interpreter) under
    `python`: guards.ts runs the guard with it, and refuses every call without it."""
    listed = {
        **jsonio.loads(text, where="the path list"),
        "python": str(install.python_interpreter()),
    }
    return json.dumps(listed, indent=2, ensure_ascii=False) + "\n"


def render_rule(path, data=None):
    """The oh-my-pi rule of `data`, the Claude Code rule from the source at `path` (by default the
    bytes of that file): the frontmatter `---`, `globs: <the source's paths as a JSON list>` when
    the source has `paths`, `description: <the source's description as a JSON string>`, then the
    source from its closing `---` line on, byte for byte. oh-my-pi lists a rule only when YAML
    reads its `description` as a non-blank string, and YAML reads a JSON string as that string.
    The source must hold this closed grammar, and any other source exits 2, naming the line and
    the form:

    - the file is UTF-8; line 1 is exactly `---`, and the frontmatter ends at the first later line
      that is exactly `---`; each line may end in `\\r\\n`;
    - every line between is `paths: ["…", "…"]`, double-quoted items with no `"`, `\\` or control
      character, joined by `, `; or `description: <text>`, the text plain or in double quotes as
      `frontmatter.scalar` reads it, and not blank, a U+FEFF counted as blank;
    - `description` occurs once, `paths` at most once;
    - no line between holds a tab, or starts or ends with whitespace: the source's frontmatter is
      linted;
    - the frontmatter holds no `<!--`, which oh-my-pi strips before it reads YAML, and no
      character of `frontmatter.CONTROL` other than the `\\r` of a line end."""
    raw = path.read_bytes() if data is None else data
    suffix = (
        '; a rule\'s frontmatter is `description: <text>` and at most `paths: ["…"]`, as oh-my-pi '
        "never uses a rule without a description"
    )
    try:
        lines = raw.decode("utf-8").split("\n")
    except UnicodeDecodeError as e:
        line = raw.count(b"\n", 0, e.start) + 1
        raise HarnessError(f"{path}:{line}: byte {e.start} is not UTF-8{suffix}") from None
    # The `\r` of a `\r\n` line end; any other `\r` is a control character.
    lines = [l[:-1] if l.endswith("\r") and i < len(lines) - 1 else l for i, l in enumerate(lines)]
    if lines[0] != "---":
        raise HarnessError(f"{path}:1: the frontmatter does not open with a line `---`{suffix}")
    end = next((i for i, l in enumerate(lines[1:], 1) if l == "---"), None)
    if end is None:
        raise HarnessError(f"{path}:1: the frontmatter does not close with a line `---`{suffix}")
    seen, values = {}, {}
    for n, line in enumerate(lines[1:end], 2):
        where = f"{path}:{n}"
        control = frontmatter.CONTROL.search(line)
        if control:
            raise HarnessError(f"{where}: a control character U+{ord(control.group()):04X}{suffix}")
        if "\t" in line:
            raise HarnessError(f"{where}: a tab; the source's frontmatter is linted{suffix}")
        if line[:1].isspace() or line[-1:].isspace():
            raise HarnessError(f"{where}: whitespace at the start or the end of the line{suffix}")
        if "<!--" in line:
            raise HarnessError(
                f"{where}: an HTML comment, which oh-my-pi removes before it reads the frontmatter{suffix}"
            )
        if re.fullmatch(r'paths: \["[^"\\\x00-\x1f]*"(?:, "[^"\\\x00-\x1f]*")*\]', line):
            key, value = "paths", jsonio.loads(cast("str", line)[len("paths: ") :], where=where, top=list)
        elif line.startswith("description: "):
            key, value = (
                "description",
                frontmatter.scalar(line[len("description: ") :].strip(" "), f"{where}: `description`"),
            )
            # JavaScript's trim(), which oh-my-pi applies, removes a U+FEFF too.
            if not value.replace("\N{ZERO WIDTH NO-BREAK SPACE}", "").strip():
                raise HarnessError(f"{where}: a blank `description`{suffix}")
        else:
            raise HarnessError(
                f'{where}: {line!r} is no line `paths: ["…"]` or `description: <text>`{suffix}'
            )
        if key in seen:
            raise HarnessError(f"{where}: a second `{key}`, after line {seen[key]}{suffix}")
        seen[key], values[key] = n, value
    if "description" not in seen:
        raise HarnessError(
            f"{path}:{end + 1}: no `description` in the frontmatter, which closes here{suffix}"
        )
    # oh-my-pi reads YAML, and a JSON list or string is YAML that reads as the same value.
    head = ["---"] + [
        f"{name}: {json.dumps(values[key], ensure_ascii=False)}"
        for key, name in (("paths", "globs"), ("description", "description"))
        if key in values
    ]
    return "\n".join(head).encode() + b"\n" + b"\n".join(raw.split(b"\n")[end:])


def load_models(path: str | pathlib.Path) -> profile_module.ModelTables:
    """oh-my-pi's model tables at `path`, the shared ones with [omp]'s over them
    (profile.model_tables), whose `models` maps every tier of TIERS, so that oh-my-pi picks no
    model by itself; any other table exits 2."""
    models = profile_module.model_tables(path, "omp")
    if missing := [t for t in TIERS if t not in models.tiers]:
        raise HarnessError(
            f"{path}: [models] with [omp.models] holds the tiers {', '.join(TIERS)}, one "
            f"oh-my-pi model each; it has no {', '.join(missing)}"
        )
    if unknown := sorted(set(models.tiers) - set(TIERS)):
        raise HarnessError(f"{path}: [models] or [omp.models]: {', '.join(unknown)} is no tier")
    return models


def under_omp(meta, body, seats=0):
    """The "Under oh-my-pi" section of an agent with frontmatter `meta` and `body`, and a council
    of `seats` seats: the rules of UNDER for each Claude Code mechanism that it uses, as OpenCode's
    adapter writes its own (frontends.under); "" when it uses none."""
    tools, skills = meta.get("tools", []), meta.get("skills", [])
    used = [
        key
        for key, uses in [
            ("council", bool(seats)),
            ("skills", bool(skills)),
            ("worktree", meta.get("isolation") == "worktree" or "isolation" in body),
            ("agent", "agent" in tools),
            # oh-my-pi's default bash timeout is 300 s, and julia-test-runner runs suites of 10-30 minutes.
            ("bash", "shell" in tools),
            # A write to `agent://<name>` wakes a parked agent.
            ("write", "write" in tools),
            # A sub-agent has no approval prompt, and `gh pr create` can need one.
            ("pr", re.search(r"(?i)open the pull request", body) is not None),
        ]
        if uses
    ]
    return frontends.under("oh-my-pi", UNDER, used, cast("list[str]", skills), seats=seats)


def render_agent(
    path: pathlib.Path, models: profile_module.ModelTables, root: str = "~/.omp/agent"
) -> list[tuple[str, bytes]]:
    """[(name, bytes)] of the oh-my-pi agent of the agent at `path`, then of its council seats,
    with `models` from load_models: the frontmatter `name`, `description`, `tools` mapped by
    TOOLS, `model` the model of profile.agent_model, `thinking-level` the effort of
    profile.agent_effort where oh-my-pi has that level, and `autoloadSkills` the `skills`, each value
    as JSON, which YAML reads as the same value; then the generated-by comment, the "Under oh-my-pi"
    section and the body, its shared paths relocated to `root`. A seat differs in its name, its
    description and its model. A tool with no oh-my-pi name, a wildcard among them, a tier with no
    model, no description, a `name:` that is not the file name, and the reserved names `main` and
    `sub` exit 2."""
    path = pathlib.Path(path)
    name = path.name.removesuffix(".md")
    if name.strip().lower() in RESERVED:
        raise HarnessError(
            f"{path}: the agent name {name!r} is reserved by oh-my-pi, which ignores such an agent"
        )
    fm = frontmatter.parse_file(path)
    meta = fm.meta
    # Claude Code names the agent by `name:`, and the installed file by the file name.
    if meta.get("name", name) != name:
        raise HarnessError(f"{path}: the name {meta['name']!r} is not the file name {name!r}")
    if "description" not in meta:
        raise HarnessError(f"{path}: no `description:` line")
    head = {"name": name, "description": meta["description"]}
    if "tools" in meta:
        tools = []
        for tool in meta["tools"]:
            if tool in TOOLS:
                mapped = TOOLS[tool]
            # oh-my-pi reads a tool name literally, so a wildcard has no oh-my-pi name.
            elif tool.startswith(MCP_PREFIX) and tool != MCP_PREFIX and "*" not in tool:
                mapped = OMP_MCP_PREFIX + tool[len(MCP_PREFIX) :]
            else:
                raise HarnessError(
                    f"{path}: the tool {tool!r} has no oh-my-pi name; TOOLS of adapters/omp/adapter.py maps "
                    f"{', '.join(TOOLS)} and the {MCP_PREFIX}<tool> tools"
                )
            if mapped not in tools:
                tools.append(mapped)
        head["tools"] = tools
    seats: tuple[profile_module.Seat, ...] = models.councils.get(name, ())
    # The body names a Kaimon tool as oh-my-pi does, as OpenCode's adapter rewrites it to OpenCode's name.
    body = fm.body.replace(BODY_MCP_PREFIX, OMP_MCP_PREFIX)
    section = under_omp(meta, body, len(seats))
    rest = (
        f"<!-- Generated by `harness install` from agents/{name}.md of the harness repository. Do not "
        "edit this file: edit the source and run `harness install --apply`. -->\n\n"
        + (section + "\n" if section else "")
        + body.lstrip("\n")
    )
    rest = frontends.relocate(rest.encode(), root)

    def render(agent: str, description: str, model: str | None) -> tuple[str, bytes]:
        fields = {**head, "name": agent, "description": description}
        if model is not None:
            fields["model"] = model
        if (effort := profile_module.agent_effort(agent, model, models)) in THINKING_LEVELS:
            fields["thinking-level"] = effort
        if "skills" in meta:
            fields["autoloadSkills"] = meta["skills"]
        return (
            agent,
            (
                "---\n"
                + "".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in fields.items())
                + "---\n\n"
            ).encode()
            + rest,
        )

    model = profile_module.agent_model(name, meta.get("model"), models, path)
    return [render(name, meta["description"], model)] + [
        render(s.name, profile_module.council_description(name, s, "oh-my-pi"), s.model) for s in seats
    ]


def render_mcp(profile: profile_module.Profile | None = None) -> str:
    """The text of mcp.json: the Kaimon server over HTTP, with its token read from KAIMON_TOKEN by
    a shell command when oh-my-pi connects, so that no secret is in the file, and the request
    timeout KAIMON_TIMEOUT_MS; plus `lean-lsp` when `profile` chooses `lean` and sets
    `lean_project`."""
    kaimon = {
        "type": "http",
        "url": KAIMON_URL,
        "timeout": KAIMON_TIMEOUT_MS,
        "headers": {"Authorization": f"!printf 'Bearer %s' \"$(cat {KAIMON_TOKEN})\""},
    }
    servers: dict[str, object] = {"kaimon": kaimon}
    if profile is not None and "lean" in profile.setup.components and profile.lean_project:
        servers["lean-lsp"] = {
            "command": f"{profile.home}/.local/bin/lean-lsp-mcp",
            "args": [],
            "env": {"LEAN_PROJECT_PATH": profile.lean_project},
        }
    return json.dumps({"mcpServers": servers}, indent=2) + "\n"


def render_agents(
    agents: pathlib.Path, models: profile_module.ModelTables, root: str
) -> list[tuple[str, bytes]]:
    """[(name, bytes)] of every agent of the directory `agents` and of its council seats
    (render_agent). A council keyed by a name that is no agent there, and a seat with the name of
    an agent, exit 2."""
    paths = sorted(agents.glob("*.md"))
    names = {p.stem for p in paths}
    for agent, seats in models.councils.items():
        if agent not in names:
            raise HarnessError(
                f"{models.path}: councils.{agent} names no agent of {agents}; "
                "a council is keyed by the agent it copies"
            )
        for seat in seats:
            if seat.name in names:
                raise HarnessError(
                    f"{models.path}: the seat {seat.name!r} of councils.{agent} has the name of an agent"
                )
    return [a for p in paths for a in render_agent(p, models, root)]


def render_files(
    profile: profile_module.Profile,
    rules: list[tuple[pathlib.Path, bytes]],
    models: profile_module.ModelTables,
    agents: pathlib.Path,
    shared: list[tuple[str, bytes, int]],
    root: str = "~/.omp/agent",
    chains: dict[str, list[str]] | None = None,
    own: dict[str, Any] | None = None,
    where: str = "providers.toml",
) -> list[tuple[str, bytes, int | None]]:
    """[(path relative to the agent directory, bytes, mode)] of the files: the overlay OVERLAY, the
    permission layer with the default model of `models` and the fallback chains of render_config
    over config.yml's `chains`, models.yml when `own`, oh-my-pi's entries of the providers of
    `where`, holds a provider or `models` a context limit, AGENTS.md,
    rules/<name>.md for each (source path, rendered bytes) of a Claude Code rule in `rules`,
    mcp.json, agents/<name>.md for each agent of `agents` and each council seat, and a copy of each
    (path, bytes, mode) of `shared`, the Claude Code layer's shared files. Every text but AGENTS.md,
    which names oh-my-pi's paths itself, names the copies below `root`, the agent directory in its
    home form (frontends.relocate)."""
    text = lambda data: frontends.relocate(data, root)  # noqa: E731
    model_file = render_models(models, own or {}, where)
    return [
        (OVERLAY, render_config(profile, models, chains).encode(), None),
        *([("models.yml", model_file.encode(), None)] if model_file else []),
        ("extensions/guards.ts", (SOURCE / "guards.ts").read_bytes(), None),
        ("extensions/guard-paths.json", interpreted(guard_paths(profile)).encode(), None),
        ("AGENTS.md", (SOURCE / "OMP-DELTA.md").read_bytes(), None),
        *((f"rules/{p.name}", text(render_rule(p, data)), None) for p, data in rules),
        ("mcp.json", render_mcp(profile).encode(), None),
        *((f"agents/{n}.md", data, None) for n, data in render_agents(agents, models, root)),
        *((dst, text(data) if dst.endswith(".md") else data, mode) for dst, data, mode in shared),
    ]


def plan(ctx: types.SimpleNamespace | argparse.Namespace):
    """oh-my-pi's part of `harness install`, as the docstring of this module says; the rules are
    those of the Claude Code layer's plan in `ctx.plans`."""
    models = load_models(ctx.models)
    layer = ctx.plans["claude"].rules
    # oh-my-pi reads the files of its rules/ and no subdirectory, so a rule source in one is
    # refused before anything is written.
    for dst, src, _ in layer:
        if re.fullmatch(r"rules/.+/[^/]+\.md", dst):
            raise HarnessError(
                f"{src}: a rule in a subdirectory of rules/, which oh-my-pi "
                "does not read; move it to rules/ itself"
            )
    # oh-my-pi's rules are the rules that the Claude Code layer installs, as it renders them, each
    # with its source: the plan has checked the sources, and a source of rules/<name>.md exists in
    # one only.
    rules = [(src, data) for dst, src, data in layer if re.fullmatch(r"rules/[^/]+\.md", dst)]
    agent = agent_dir()
    # config.yml is oh-my-pi's; a missing one holds no chain.
    try:
        chains = config_chains((agent / "config.yml").read_text(encoding="utf-8"))
    except FileNotFoundError:
        chains = {}
    where = profile_module.providers_path(ctx.args.profile)
    own = providers.omp(providers.load(where), sys.platform)
    files = render_files(
        ctx.profile,
        rules,
        models,
        ctx.agents,
        # A skill with a file in skill-sections/ gets that section.
        frontends.skill_sections(ctx.plans["claude"].shared, SKILL_SECTIONS),
        frontends.home_form(agent),
        chains,
        own,
        str(where),
    )
    # An installed oh-my-pi rule, agent, extension or skill with no source is left in place, and
    # oh-my-pi still lists or loads it: a file of rules/ whose name ends in `.md` or `.mdc`, a file
    # of agents/ that ends in `.md`, a file below extensions/ that ends in `.ts` or `.js`, and a
    # directory of skills/.
    ours = {install.fold(rel) for rel, _, _ in files}
    skills = {install.fold("/".join(rel.split("/")[:2])) for rel, _, _ in files if rel.startswith("skills/")}
    extra = [
        f"\nEXTRA: {f} is installed and has no source here. oh-my-pi still {verb} it.\n"
        f"       To remove it:  rm '{f}'"
        for kind, pattern, suffixes, verb in (
            ("rules", "*", (".md", ".mdc"), "lists"),
            ("agents", "*", (".md",), "lists"),
            ("extensions", "**/*", (".ts", ".js"), "loads"),
        )
        for f in sorted(
            f
            for f in (agent / kind).glob(pattern)
            if f.is_file()
            and f.suffix in suffixes
            and install.fold(f"{kind}/{f.relative_to(agent / kind).as_posix()}") not in ours
        )
    ]
    extra += [
        f"\nEXTRA: {d} is installed and has no source here. oh-my-pi still lists it.\n"
        f"       To remove it:  rm -r '{d}'"
        for d in sorted((agent / "skills").glob("*"))
        if d.is_dir() and install.fold(f"skills/{d.name}") not in skills
    ]
    # mcp.json always holds the Kaimon server, which reads the token when oh-my-pi connects.
    warnings: list[tuple[str, ...]] = [
        *overlay_warning(agent),
        *env_warning(agent),
        *frontends.kaimon_token_warnings("mcp.json"),
        *profile_module.unused_agent_keys(models, ctx.agents, "oh-my-pi"),
    ]
    # models.yml can hold the user's own providers, so a replaced one is backed up first.
    return frontends.Plan(
        files=[(agent / rel, data, mode, f"omp/{rel}", rel == "models.yml") for rel, data, mode in files],
        extra=extra,
        warnings=warnings,
    )


def overlay_warning(agent):
    """[(line, …)]: a warning when neither the environment of the install nor the `.env` of the
    agent directory `agent` sets `PI_CONFIG_FILES` to a list that names agent/OVERLAY; [] when one
    does. oh-my-pi expands a leading `~` in each entry. The `.env` is read for that one key, and no
    value of it is printed."""
    want = os.path.abspath(agent / OVERLAY)
    env = agent / ".env"

    def names(value):
        return any(os.path.abspath(os.path.expanduser(p)) == want for p in value.split(os.pathsep) if p)

    if names(os.environ.get("PI_CONFIG_FILES", "")):
        return []
    try:
        text = env.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        text = ""
    except OSError as e:
        return [
            (
                f"{env} cannot be checked for PI_CONFIG_FILES: {e.strerror}.",
                f"oh-my-pi applies {want} only when PI_CONFIG_FILES names it.",
            )
        ]
    for line in text.splitlines():
        m = re.fullmatch(r"\s*(?:export\s+)?PI_CONFIG_FILES\s*=\s*(['\"]?)(.*?)\1\s*", line)
        if m and names(m.group(2)):
            return []
    return [
        (
            f"oh-my-pi does not load {want}: add this line to {env}:",
            f"  PI_CONFIG_FILES={frontends.home_form(want)}",
            "Without it, oh-my-pi runs with config.yml alone: its own approval mode, no bash patterns, "
            "and its own default model.",
        )
    ]


def env_warning(agent):
    """[(line, …)]: a warning when a variable of frontends.template_env, the settings template's
    `env` less the variables of Claude Code itself, is set neither in the environment of the install
    nor in the `.env` of the agent directory `agent`, with the lines that the `.env` needs; [] when
    each is set. oh-my-pi has no `env` setting, and its `bash` calls inherit the environment into
    which it loads the `.env`. The `.env` is read for those keys, and no value of it is printed."""
    env = agent / ".env"
    want = frontends.template_env()
    try:
        text = env.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        text = ""
    except OSError as e:
        return [(f"{env} cannot be checked for {', '.join(want)}: {e.strerror}.",)]
    found = {
        m.group(1)
        for line in text.splitlines()
        if (m := re.fullmatch(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=.*", line))
    }
    missing = [k for k in want if k not in os.environ and k not in found]
    if not missing:
        return []
    return [
        (
            f"oh-my-pi's bash calls lack {', '.join(missing)}: add these lines to {env}:",
            *(f"  {k}={want[k]}" for k in missing),
            "Claude Code sets them from the `env` of its settings, and OpenCode from plugins/env.ts.",
        )
    ]


def register(sub):
    """oh-my-pi has no subcommand of its own."""
