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
import dataclasses
import json
import os
import pathlib
import re
import stat
import sys
import tempfile
import types
from collections.abc import Callable
from typing import Any, cast
from unittest import mock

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


# ---------------------------------------------------------------------------------------------
# The cases of `harness test`


def selftest():
    """The oh-my-pi layer of `harness install`, end to end on scratch HOMEs."""
    from harness.install_cases import Scratch

    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  omp: {label}")

    with tempfile.TemporaryDirectory() as tmp:
        scratch = Scratch(check, tmp)
        omp_cases(scratch.case, scratch.fresh, scratch.run)
    with tempfile.TemporaryDirectory() as tmp:
        key_platform_cases(check, pathlib.Path(tmp))
    return total, wrong


def key_platform_cases(check: Callable[[object, str], None], tmp: pathlib.Path) -> None:
    """`plan` with the dummy profile, the agent directory `tmp`/agent, and beside the profile path
    `tmp`/profile.toml a providers.toml whose provider `g` has a `{file:}` key: under `sys.platform`
    patched to linux the `apiKey` of `g` in models.yml is its variable, and under darwin a `!cat`
    of its file."""
    (tmp / "agent").mkdir()
    (tmp / "providers.toml").write_text(
        '[g]\napi = "openai-compatible"\nurl = "https://h.example.org/v1"\nkey = "{file:~/k/g-key}"\n'
    )
    ctx = argparse.Namespace(
        args=argparse.Namespace(profile=str(tmp / "profile.toml"), force=False),
        profile=profile_module.load(profile_module.DUMMY),
        models=REPO / "examples" / "models.toml",
        agents=REPO / "agents",
        # A skill-sections/ file needs its skill among the shared files.
        plans={
            "claude": types.SimpleNamespace(
                rules=[], shared=[("skills/build-part/SKILL.md", b"---\nname: build-part\n---\n", 0o644)]
            )
        },
    )
    for platform, want in (("linux", "AGENTBOX_KEY_G_KEY"), ("darwin", "!cat ~/k/g-key")):
        try:
            with (
                mock.patch("sys.platform", platform),
                mock.patch.dict(os.environ, PI_CODING_AGENT_DIR=str(tmp / "agent")),
            ):
                files = cast("list[tuple[pathlib.Path, bytes, int | None, str, bool]]", plan(ctx).files)
            data = next(data for _, data, _, label, _ in files if label == "omp/models.yml")
            got: object = cast("dict[str, Any]", omp_config_text(data.decode()))["providers"]["g"]["apiKey"]
        except HarnessError as e:
            got = f"exit 2: {e}"
        check(got == want, f"plan on {platform} renders the file key of providers.toml as {want}: {got}")


def omp_config(path):
    """The overlay of oh-my-pi at `path`, parsed: its `#` lines are comments, the rest JSON."""
    return omp_config_text(path.read_text())


def omp_config_text(text):
    """A rendered overlay or models.yml, parsed: its `#` lines are comments, the rest JSON."""
    return json_value(
        "".join(line for line in cast("str", text).splitlines(keepends=True) if not line.startswith("#")),
        "the overlay",
    )


def omp_cases(case, fresh, run):
    """The oh-my-pi layer: the overlay, the guard extension, AGENTS.md and the rules, with the
    grammar of render_rule, under a scratch PI_CODING_AGENT_DIR; `case`, `fresh` and `run` are
    those of `install_cases.Scratch`."""
    from harness.install_cases import RULE_HEAD, Scratch, rule_names

    opencode = frontends.adapter("opencode")
    tail = Scratch.tail

    line = re.compile(r"^omp/(\S+)\s+(\S+)", re.M)
    base, claude, tree = fresh(["rules/meta-repository.md"])
    code, dry = run(base)
    listed = dict(line.findall(dry))
    case(
        lambda: (
            listed.get(OVERLAY) == "INSTALL"
            and listed.get("extensions/guards.ts") == "INSTALL"
            and "config.yml" not in listed
            and not (base / "omp").exists()
        ),
        f"the dry run lists the overlay and extensions/guards.ts, not config.yml, and writes nothing: {code}, "
        f"{listed}",
    )
    # With no PI_CONFIG_FILES that names the overlay, the dry run says which line the .env needs.
    case(
        lambda: (
            f"WARNING: oh-my-pi does not load {base / 'omp' / OVERLAY}" in dry
            and f"PI_CONFIG_FILES={base / 'omp' / OVERLAY}" in dry
        ),
        f"with no PI_CONFIG_FILES, the dry run warns and gives the line for the .env: {tail(dry)}",
    )
    # A key of the model tables that names no agent and no seat, `judge` of examples/models.toml, is a
    # warning of oh-my-pi's plan (profile.unused_agent_keys).
    case(
        lambda: "[variants] 'judge' names no agent and no council seat, so oh-my-pi's install" in dry,
        f"a [variants] key that names no agent is a warning of the dry run: {tail(cast('str', dry))}",
    )
    delta = REPO / "adapters" / "omp" / "OMP-DELTA.md"
    imports = [
        "@~/.omp/agent/RTK.md",
        "@~/.omp/agent/instructions/core.md",
        "@~/.omp/agent/instructions/research-tree.md",
    ]
    case(
        lambda: listed.get("AGENTS.md") == "INSTALL" and delta.read_text().split("\n")[:3] == imports,
        f"the dry run lists AGENTS.md, from adapters/omp/OMP-DELTA.md, whose first lines import oh-my-pi's copies of "
        f"RTK.md, the core and the tree instructions: {listed.get('AGENTS.md')}",
    )
    # AGENTS.md loads into every session: its source holds at most frontends.DELTA_BUDGET bytes.
    within, size_line = frontends.delta_budget(delta)
    case(lambda: within, f"adapters/omp/{size_line}")
    # The rule sources: rules/ and the tree instructions' rules/, one rendered rule each.
    sources = sorted(
        [*(REPO / "rules" / n for n in rule_names(REPO / "rules")), tree / "rules" / "meta-repository.md"],
        key=lambda p: p.name,
    )
    case(
        lambda: (
            all(listed.get(f"rules/{s.name}") == "INSTALL" for s in cast("list[pathlib.Path]", sources))
            and len(cast("list[pathlib.Path]", sources)) == 10
        ),
        "the dry run lists one rules/<name>.md per rule source, 10: "
        f"{sorted(k for k in listed if k.startswith('rules/'))}",
    )
    code, text = run(base, "--apply")
    # The cases below read and edit the files that this install writes: a failed one leaves them
    # unwritten.
    if code != 0:
        case(
            lambda: False,
            f"the setup install --apply of the oh-my-pi cases exits {code}: {tail(text)!r}; "
            f"the cases after it do not run",
        )
        return
    agent = base / "omp"
    profile = profile_module.load(base / "profile.toml")
    case(
        lambda: (
            code == 0
            and omp_config(agent / OVERLAY)["tools"]
            == {"approvalMode": "yolo", "approval": {"eval": "deny", "edit": "allow", "write": "allow"}}
        ),
        f"the overlay sets approvalMode yolo, eval deny, edit and write allow: {code}, {tail(text)}",
    )
    case(
        lambda: omp_config(agent / OVERLAY)["bash"]["allowCompoundCommands"] is False,
        "the overlay keeps bash.allowCompoundCommands off",
    )
    # oh-my-pi's own config.yml, in its YAML with keys of its own, is never written; a .env or an
    # environment that names the overlay ends the warning.
    own = "tools:\n  approvalMode: write\nsetupVersion: 2\ntheme:\n  dark: titanium\n"
    (agent / "config.yml").write_text(own)
    (agent / ".env").write_text("AZURE_X=secret-value\nPI_CONFIG_FILES=" + str(agent / OVERLAY) + "\n")
    code, text = run(base, "--apply")
    case(
        lambda: (
            code == 0
            and (agent / "config.yml").read_text() == own
            and "PI_CONFIG_FILES" not in text
            and "secret-value" not in text
        ),
        f"--apply leaves oh-my-pi's config.yml as it is, and a .env that names the overlay ends the warning "
        f"without its values in the output: {code}, {tail(text)}",
    )
    for value, label in [("~/elsewhere.yml", "another file"), ("", "an empty value")]:
        (agent / ".env").write_text(f"PI_CONFIG_FILES={value}\n")
        case(lambda: overlay_warning(agent) != [], f"a .env whose PI_CONFIG_FILES names {label} warns")
    (agent / ".env").write_text(f'export PI_CONFIG_FILES="/x.yml{os.pathsep}{agent / OVERLAY}"\n')
    case(
        lambda: overlay_warning(agent) == [],
        "a .env that names the overlay among others, quoted after `export`, gives no warning",
    )
    (agent / ".env").unlink()
    saved = os.environ.get("PI_CONFIG_FILES")
    os.environ["PI_CONFIG_FILES"] = str(agent / OVERLAY)
    try:
        case(lambda: overlay_warning(agent) == [], "an environment that names the overlay gives no warning")
    finally:
        if saved is None:
            os.environ.pop("PI_CONFIG_FILES")
        else:
            os.environ["PI_CONFIG_FILES"] = saved
    # The template's shell variables: a warning with the .env lines until the .env or the
    # environment sets each; the variables of Claude Code itself are not asked for.
    shell = {
        k: v
        for k, v in json_value(SETTINGS.read_text(), str(SETTINGS))["env"].items()
        if not k.startswith("CLAUDE_CODE_")
    }
    saved = {k: os.environ.pop(k) for k in list(shell) if k in os.environ}
    try:
        warned = env_warning(agent)
        case(
            lambda: (
                len(warned) == 1
                and {"JULIA_NUM_THREADS", "OPENBLAS_NUM_THREADS"} <= set(shell)
                and all(f"  {k}={v}" in warned[0] for k, v in shell.items())
                and not any("CLAUDE_CODE_" in line for line in warned[0])
            ),
            f"with no .env, a warning gives one .env line per shell variable of the template: {warned}",
        )
        (agent / ".env").write_text(
            "AZURE_X=secret-value\n" + "".join(f'export {k}="{v}"\n' for k, v in shell.items())
        )
        code, text = run(base)
        case(
            lambda: env_warning(agent) == [] and "lack" not in text and "secret-value" not in text,
            f"a .env that sets each, with `export` and quotes, ends the warning: {tail(text)}",
        )
        (agent / ".env").write_text("".join(f"{k}={v}\n" for k, v in list(shell.items())[1:]))
        first = next(iter(shell))
        case(
            lambda: [line.strip() for line in env_warning(agent)[0][1:-1]] == [f"{first}={shell[first]}"],
            f"a .env that lacks {first} gives that one line: {env_warning(agent)}",
        )
        (agent / ".env").unlink()
        os.environ.update(shell)
        case(lambda: env_warning(agent) == [], "an environment that sets each gives no warning")
    finally:
        for k in shell:
            os.environ.pop(k, None)
        os.environ.update(saved)
    (agent / "config.yml").unlink()
    permissions = json_value(profile_module.render_file(SETTINGS, profile), str(SETTINGS))["permissions"]
    # The path list: OpenCode's `read` denies under `deny`, the template's Edit and Write denies
    # under `edit` and its Edit and Write asks under `ask`, each `//` prefix as `/`, in the
    # template's order; then under `ask` the paths of frontends.EDIT_SCOPE_ASKS, which the template
    # leaves to Claude Code's hook, and the repository's oh-my-pi sources, as OpenCode asks for its own.
    guard_list = json_value(profile_module.render_file(GUARD_PATHS, profile), str(GUARD_PATHS))["deny"]
    edit_list, ask_list = (
        list(
            dict.fromkeys(
                re.sub(r"^//+", "/", r[r.index("(") + 1 : -1])
                for r in permissions[key]
                if r.startswith(("Edit(", "Write("))
            )
        )
        for key in ("deny", "ask")
    )
    scope_asks: list[str] = [
        profile_module.render_line(p, profile)  # pyright: ignore[reportUnknownMemberType]
        for p in frontends.EDIT_SCOPE_ASKS
    ]
    ask_list += [p for p in [*scope_asks, f"{profile.harness}/adapters/omp/**"] if p not in ask_list]
    # The Claude Code layer's copies: RTK.md, the instructions, the guard package and the skills.
    shared = sorted(
        p.relative_to(claude).as_posix()
        for p in claude.rglob("*")
        if p.is_file() and frontends.shared(p.relative_to(claude).as_posix())
    )
    names = cast("list[str]", shared)
    councils = load_models(REPO / "examples" / "models.toml").councils
    seats = [s.name for council in councils.values() for s in council]
    installed = sorted(p.relative_to(agent).as_posix() for p in agent.rglob("*") if p.is_file())
    case(
        lambda: (
            (agent / "extensions" / "guards.ts").read_bytes()
            == (REPO / "adapters" / "omp" / "guards.ts").read_bytes()
            and ask_list
            and json_value(
                cast("pathlib.Path", agent).joinpath("extensions", "guard-paths.json").read_text(),
                "guard-paths.json",
            )
            == {
                "deny": guard_list,
                "edit": edit_list,
                "ask": ask_list,
                "python": str(cast("pathlib.Path", base) / "python" / "bin" / "python"),
            }
            and installed
            == sorted(
                [
                    "AGENTS.md",
                    OVERLAY,
                    "models.yml",
                    "extensions/guard-paths.json",
                    "extensions/guards.ts",
                    "mcp.json",
                    *(f"rules/{s.name}" for s in sources),
                    *(f"agents/{a.name}" for a in (REPO / "agents").glob("*.md")),
                    *(f"agents/{s}.md" for s in seats),
                    *shared,
                ]
            )
            and {"RTK.md", "instructions/core.md", "hooks/guard/cli.py", "hooks/guard/frontends/omp.py"}
            <= set(names)
            and not any(name.startswith("hooks/") and name.count("/") == 1 for name in names)
            and any(s.startswith("skills/") for s in shared)
        ),
        f"--apply installs AGENTS.md, {OVERLAY}, models.yml, guards.ts, guard-paths.json, whose `deny` is "
        "OpenCode's list, whose `edit` is the template's Edit and Write denies, whose `ask` is its Edit and "
        "Write asks, the hook and workflow paths and the harness's adapters/omp/**, and whose `python` is the environment's interpreter, mcp.json, the rules, the agents "
        "and the council seats, and its own copies of RTK.md, the instructions, the guard package and the "
        f"skills, and no guard script and nothing else: {installed}",
    )
    package = [name for name in names if name.startswith("hooks/guard/")]
    installed_at, source_at = cast("pathlib.Path", agent), cast("pathlib.Path", claude)
    skill = "skills/build-part/SKILL.md"
    case(
        lambda: (
            skill in shared
            and all(
                (installed_at / s).read_bytes()
                == (
                    frontends.relocate((source_at / s).read_bytes(), str(installed_at))
                    if s.endswith(".md")
                    else (source_at / s).read_bytes()
                )
                for s in names
                if s != skill
            )
            and package != []
            and all(
                stat.S_IMODE((installed_at / name).stat().st_mode)
                == stat.S_IMODE((source_at / name).stat().st_mode)
                for name in package
            )
        ),
        f"each copy but {skill} is the Claude Code layer's file, a text with its shared paths relocated, and "
        "each file of the guard package has its mode",
    )
    # oh-my-pi's copy of skills/build-part/SKILL.md is Claude Code's copy with
    # skill-sections/build-part.md between its frontmatter and its body, each with oh-my-pi's paths.
    original = (source_at / skill).read_bytes()
    end = original.index(b"\n---\n", 3) + len(b"\n---\n")
    section = (SOURCE / "skill-sections" / "build-part.md").read_bytes()
    planned = (installed_at / skill).read_bytes()
    case(
        lambda: (
            section.startswith(b"## Under oh-my-pi\n")
            and planned
            == frontends.relocate(original[:end] + b"\n" + section + original[end:], str(installed_at))
            and planned.count(b"\n## Under oh-my-pi\n") == 1
        ),
        f"oh-my-pi's {skill} holds one section `## Under oh-my-pi`, from skill-sections/build-part.md, "
        f"between Claude Code's frontmatter and its body: {planned[: end + 40]!r}",
    )
    limits = load_models(REPO / "examples" / "models.toml").context_limits
    yml = omp_config(agent / "models.yml")
    # The install of the case ran on this machine, so its renderer had this platform.
    own = providers.omp(providers.load(cast("pathlib.Path", base) / "providers.toml"), sys.platform)
    case(
        lambda: (
            own
            and yml
            == {
                "providers": {
                    **own,
                    **{
                        s.split("/", 1)[0]: {"modelOverrides": {s.split("/", 1)[1]: {"contextWindow": n}}}
                        for s, n in limits.items()
                    },
                }
            }
        ),
        f"models.yml holds oh-my-pi's entries of providers.toml, and each context limit as its model's "
        f"contextWindow: {yml}",
    )
    # A context limit on a provider of providers.toml exits 2: the model's `context` holds it.
    joined = dataclasses.replace(load_models(REPO / "examples" / "models.toml"), context_limits={"p/m": 7})
    try:
        render_models(joined, {"p": {"baseUrl": "u"}}, "/x/providers.toml")
        refusal = None
    except HarnessError as e:
        refusal = str(e)
    case(
        lambda: refusal is not None and "/x/providers.toml" in refusal and '"p"' in refusal,
        f"a context limit on a provider of providers.toml exits 2 and names the file: {refusal}",
    )
    empty = dataclasses.replace(joined, context_limits={})
    case(lambda: render_models(empty, {}) is None, "no provider and no context limit: no models.yml")
    # An apiKey, which oh-my-pi's own keys of a provider may set, is a variable name or a command;
    # a literal key exits 2 and is not in the message.
    secret = "sk-0123456789abcdefLITERAL"
    for key, ok in [
        ("EXAMPLE_API_KEY", True),
        ("!cat ~/.config/key", True),
        (secret, False),
        ("lowercase_name", False),
        (5, False),
    ]:
        try:
            render_models(empty, {"p": {"baseUrl": "u", "apiKey": key}})
            refusal = None
        except HarnessError as e:
            refusal = str(e)
        case(
            lambda: (
                (refusal is None) == ok
                and (
                    ok
                    or (
                        refusal is not None
                        and "`apiKey` of the provider p" in refusal
                        and str(key) not in refusal
                    )
                )
            ),
            f"an apiKey {'that names a variable or a command passes' if ok else 'that is no variable name exits 2 without its value'}: "
            f"{'passed' if refusal is None else 'refused'}",
        )
    case(
        lambda: (agent / "AGENTS.md").read_bytes() == delta.read_bytes(),
        "--apply installs AGENTS.md as adapters/omp/OMP-DELTA.md, byte for byte",
    )

    def front(text):
        """({key: raw value} of the frontmatter, the text from the closing `---` on) of a rule."""
        lines = text.split("\n")
        end = lines.index("---", 1)
        return {k.strip(): v.strip() for k, v in (l.split(":", 1) for l in lines[1:end])}, "\n".join(
            lines[end:]
        )

    def rendered_rule(src):
        """Each difference of the rendered rule of `src` from its contract; none when it holds."""
        # The renderer writes each value as JSON; the sources hold a JSON list and a plain text.
        try:
            # The body names oh-my-pi's copies of the shared paths (frontends.relocate).
            source = frontends.relocate(src.read_bytes(), str(agent)).decode()
            (meta, body), (got, got_body) = front(source), front((agent / "rules" / src.name).read_text())
            fields = cast("dict[str, str]", got)
            globs = json_value(fields.get("globs", "null"), "globs")
            paths = json_value(meta.get("paths", "null"), "paths")
            description = json_value(fields.get("description", "null"), "description")
        except (OSError, ValueError, HarnessError) as e:
            return [f"{type(e).__name__}: {e}"]
        return [
            d
            for d, bad in [
                ("globs is not the source's paths", globs != paths or not globs),
                ("a paths key", "paths" in got),
                ("not the source's description", description != meta.get("description") or not description),
                ("the body differs", got_body != body),
            ]
            if bad
        ]

    case(
        lambda: {s.name: rendered_rule(s) for s in sources} == {s.name: [] for s in sources},
        "each of the 10 rules is rendered with globs equal to its paths, its description, no paths key, and the "
        "body byte for byte: "
        + ", ".join(f"{s.name} {rendered_rule(s)}" for s in sources if rendered_rule(s)),
    )

    # An installed rule with no source is EXTRA, with its removal, and stays: oh-my-pi still lists it.
    # oh-my-pi names a rule by its `.md` or `.mdc` suffix, so another file there is no rule.
    stale, stale_mdc = agent / "rules" / "old.md", agent / "rules" / "old.mdc"
    others = [agent / "rules" / ".DS_Store", agent / "rules" / "notes.txt"]
    for f in (stale, stale_mdc, *others):
        f.write_text(RULE_HEAD)
    code, text = run(base)
    case(
        lambda: (
            code == 0
            and all(
                f"EXTRA: {f} " in text and f"rm '{f}'" in text and f.is_file() for f in (stale, stale_mdc)
            )
            and not any(f"EXTRA: {agent / 'rules' / s.name} " in text for s in sources)
            and not any(f"EXTRA: {f} " in text for f in others)
        ),
        f"an installed oh-my-pi rule (.md or .mdc) with no source is EXTRA, with its removal, and the rendered "
        f"rules and a file of another suffix are not: {code}, {[l for l in text.splitlines() if 'EXTRA' in l]}",
    )
    for f in (stale, stale_mdc, *others):
        f.unlink()

    # An installed extension with no source is EXTRA too: oh-my-pi loads each `.ts` and `.js` file
    # below extensions/. The path list and a file of another suffix are no extension.
    extensions = cast("pathlib.Path", agent) / "extensions"
    stale_ext = [extensions / "old.ts", extensions / "sub" / "index.js"]
    other_ext = [extensions / "notes.txt"]
    for p in (*stale_ext, *other_ext):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("export default {};\n")
    ext_code, ext_text = cast("tuple[int | None, str]", run(base))
    case(
        lambda: (
            ext_code == 0
            and all(f"EXTRA: {p} " in ext_text and f"rm '{p}'" in ext_text and p.is_file() for p in stale_ext)
            and not any(f"EXTRA: {extensions / n} " in ext_text for n in ("guards.ts", "guard-paths.json"))
            and not any(f"EXTRA: {p} " in ext_text for p in other_ext)
        ),
        f"an installed oh-my-pi extension (.ts or .js, also in a subdirectory) with no source is EXTRA, with "
        f"its removal, and guards.ts, the path list and a file of another suffix are not: {ext_code}, "
        f"{[line for line in ext_text.splitlines() if 'EXTRA' in line]}",
    )
    for p in (*stale_ext, *other_ext):
        p.unlink()
    (extensions / "sub").rmdir()

    # mcp.json's Kaimon server reads the token file when oh-my-pi connects: a missing one is a
    # warning that names mcp.json, as OpenCode's names opencode.jsonc; a regular file ends it.
    token = cast("pathlib.Path", base) / "home" / ".config" / "kaimon" / "auth-token"
    missing = "auth-token does not exist, and the Kaimon entry of mcp.json reads it"
    token_code, token_text = cast("tuple[int | None, str]", run(base))
    case(
        lambda: token_code == 0 and missing in token_text,
        f"with no Kaimon token, a warning names mcp.json: {tail(token_text)}",
    )
    token.parent.mkdir(parents=True)
    token.write_text("token\n")
    token_code, token_text = cast("tuple[int | None, str]", run(base))
    case(
        lambda: token_code == 0 and missing not in token_text and "cannot be checked" not in token_text,
        f"a regular token file ends the warning: {tail(token_text)}",
    )
    token.unlink()

    # oh-my-pi uses a rule whose `description` YAML reads as a non-blank string. The renderer reads
    # a closed grammar: line 1 `---`, then only `paths: ["…", …]` and `description: <text>` lines,
    # up to the first `---` line, with no `<!--`, no tab, no control character and no whitespace at
    # the start or end of a line; it refuses the rest. It writes `globs` and `description` itself,
    # as JSON values, which YAML reads as the list and the string whatever the source's text.
    head = '---\npaths: ["**/*.x"]\n'
    # (label, source, the description that the rendered rule holds, or False for a refusal)
    forms = [
        ("a plain text", head + "description: A rule.\n---\nbody\n", "A rule."),
        ("a quoted text", head + 'description: "A rule: quoted."\n---\nbody\n', "A rule: quoted."),
        (
            "a quoted text with escapes",
            head + 'description: "say \\"hi\\" \\\\ ok"\n---\nbody\n',
            'say "hi" \\ ok',
        ),
        ("CRLF line ends", head.replace("\n", "\r\n") + "description: A rule.\r\n---\r\nbody\r\n", "A rule."),
        ("a quoted text that starts with digits", head + 'description: "42 rules"\n---\nbody\n', "42 rules"),
        ("a quoted number", head + 'description: "42"\n---\nbody\n', "42"),
        ("no paths", "---\ndescription: A rule.\n---\nbody\n", "A rule."),
        ("two spaces after the colon", head + "description:  A rule.\n---\nbody\n", "A rule."),
        ("two globs", '---\npaths: ["**/*.x", "a b/*.y"]\ndescription: A rule.\n---\nbody\n', "A rule."),
        # A plain text that YAML would read as null, a boolean, a number or a list is written as a
        # JSON string, which YAML reads as that text.
        *(
            (f"YAML's {v} as plain text", head + f"description: {v}\n---\nbody\n", v)
            for v in [
                "~",
                "null",
                "Null",
                "NULL",
                "true",
                "False",
                "yes",
                "42",
                "-1.5e3",
                "0x1F",
                ".inf",
                ".NaN",
                "-",
                "- A rule.",
                "42 rules",
                "? x",
                "1:30",
            ]
        ),
        (
            "a non-ASCII text",
            head + "description: Ä rule — ☃ \N{GRINNING FACE}\n---\nbody\n",
            "Ä rule — ☃ \N{GRINNING FACE}",
        ),
        # The source's frontmatter is linted: no tab, and no whitespace at the edge of a line.
        ("a plain text with a trailing space", head + "description: A rule. \n---\nbody\n", False),
        ("YAML's null with a trailing space", head + "description: null \n---\nbody\n", False),
        ("YAML's null with a tab and a space", head + "description: null\t \n---\nbody\n", False),
        ("YAML's true with a tab and a comment", head + "description: true\t# x\n---\nbody\n", False),
        ("YAML's false with a tab and an empty comment", head + "description: false\t#\n---\nbody\n", False),
        ("a tab inside a plain text", head + "description: A\trule.\n---\nbody\n", False),
        ("a tab inside quotes", head + 'description: "A\trule."\n---\nbody\n', False),
        ("a tab after the paths", '---\npaths: ["**/*.x"]\t\ndescription: A rule.\n---\nbody\n', False),
        ("a space after the paths", '---\npaths: ["**/*.x"] \ndescription: A rule.\n---\nbody\n', False),
        ("a space before the description", head + " description: A rule.\n---\nbody\n", False),
        (
            "a no-break space after the description",
            head + "description: A rule.\N{NO-BREAK SPACE}\n---\nbody\n",
            False,
        ),
        (
            "YAML's false with a trailing space and CRLF line ends",
            head.replace("\n", "\r\n") + "description: false \r\n---\r\nbody\r\n",
            False,
        ),
        # oh-my-pi's trim() removes a U+FEFF, which Python's strip() keeps.
        ("a U+FEFF in quotes", head + 'description: "\N{ZERO WIDTH NO-BREAK SPACE}"\n---\nbody\n', False),
        ("a plain U+FEFF", head + "description: \N{ZERO WIDTH NO-BREAK SPACE}\n---\nbody\n", False),
        ("two CRs before a LF", head + "description: A rule.\r\r\n---\nbody\n", False),
        ("an HTML comment as the value", head + "description: <!-- none -->\n---\nbody\n", False),
        (
            "an HTML comment around the description",
            head + "<!--\ndescription: A rule.\n-->\n---\nbody\n",
            False,
        ),
        # oh-my-pi strips the comment and reads `description: ""`.
        ("an HTML comment in quotes", head + 'description: "<!-- none -->"\n---\nbody\n', False),
        ("a ---- line above the description", head + "----\ndescription: A rule.\n---\nbody\n", False),
        ("a ---- line below the description", head + "description: A rule.\n----\n---\nbody\n", False),
        ("a second, empty description", head + "description: A rule.\ndescription:\n---\nbody\n", False),
        ("a second paths line", head + head[4:] + "description: A rule.\n---\nbody\n", False),
        ("an unknown key", head + "name: x\ndescription: A rule.\n---\nbody\n", False),
        ("a blank line", head + "\ndescription: A rule.\n---\nbody\n", False),
        ("a comment line", head + "# note\ndescription: A rule.\n---\nbody\n", False),
        (
            "a paths list continued on the next line",
            '---\npaths: ["**/*.x",\ndescription: x]\n---\nbody\n',
            False,
        ),
        ("a paths item in single quotes", "---\npaths: ['**/*.x']\ndescription: A rule.\n---\nbody\n", False),
        ("a lone CR", head + "description: A\rrule.\n---\nbody\n", False),
        ("a U+2028", head + "description: A\N{LINE SEPARATOR}rule.\n---\nbody\n", False),
        ("a BOM", "﻿" + head + "description: A rule.\n---\nbody\n", False),
        ("a ---- first line", "----\n" + head[4:] + "description: A rule.\n---\nbody\n", False),
        ("no valid UTF-8", (head + "description: A rule.\n---\n").encode() + b"\xff\n", False),
        ("no description", head + "---\nbody\n", False),
        ("no frontmatter", "description: A rule.\n", False),
        ("no closing ---", head + "description: A rule.\nbody\n", False),
        ("a description below the frontmatter", head + "---\ndescription: A rule.\n", False),
        ("an empty value", head + "description:\n---\nbody\n", False),
        ("an empty quoted value", head + 'description: ""\n---\nbody\n', False),
        ("a blank quoted value", head + 'description: "  "\n---\nbody\n', False),
        ("an empty single-quoted value", head + "description: ''\n---\nbody\n", False),
        ("a comment only", head + "description: # none\n---\nbody\n", False),
        ("a text with a comment", head + "description: A rule. # note\n---\nbody\n", False),
        ("an empty folded block", head + "description: >\n---\nbody\n", False),
        ("a folded block", head + "description: >-\n  A rule.\n---\nbody\n", False),
        ("a text on the next line", head + "description:\n  A rule.\n---\nbody\n", False),
        ("a flow list", head + "description: [a, b]\n---\nbody\n", False),
        ("a mapping", head + "description: a: b\n---\nbody\n", False),
        ("no space after the colon", head + "description:A rule.\n---\nbody\n", False),
        ("an unterminated quote", head + 'description: "A rule.\n---\nbody\n', False),
    ]

    p = base / "form.md"
    refusals = {}

    def renders(text):
        """The description of the rule that render_rule renders from `text`, read back from its
        frontmatter, which must be `---`, then `globs: <JSON list>` equal to the source's `paths`
        when it has one, then `description: <JSON string>`, then the source from its closing `---`
        line on, byte for byte; False when it refuses `text` with exit 2, its message then in
        `refusals`; else a description of what is wrong."""
        data = text if isinstance(text, bytes) else text.encode()
        p.write_bytes(data)
        try:
            out = render_rule(p, p.read_bytes())
        except HarnessError as e:
            refusals[text] = str(e)
            return False
        except Exception as e:  # noqa: BLE001 — a crash is a wrong form, and the next case still runs
            return type(e).__name__
        source, lines = data.split(b"\n"), out.split(b"\n")
        close = next(i for i, l in enumerate(source[1:], 1) if l in (b"---", b"---\r"))
        paths = [
            json_value(cast("bytes", l)[len(b"paths: ") :].rstrip(b"\r").decode(), "paths")
            for l in source[1:close]
            if l.startswith(b"paths: ")
        ]
        n = len(paths)  # the rendered rule: `---`, n globs lines, the description, the source's close on
        try:
            if (
                lines[0] == b"---"
                and lines[n + 2 :] == source[close:]
                and all(l.startswith(b"globs: ") for l in lines[1 : n + 1])
                and [json_value(row[len(b"globs: ") :].decode(), "globs") for row in lines[1 : n + 1]]
                == paths
                and lines[n + 1].startswith(b"description: ")
            ):
                return json_value(lines[n + 1][len(b"description: ") :].decode(), "description")
        except ValueError, HarnessError:
            pass
        return f"not the rendered form: {out!r}"

    wrong = [label for label, text, want in forms if renders(text) != want]
    case(
        lambda: not wrong,
        f"the renderer takes the rule grammar, {sum(bool(w) for _, _, w in forms)} forms, each written with its "
        f"globs and its description as JSON, and refuses each of the {sum(not w for _, _, w in forms)} other "
        f"forms: wrong {wrong}",
    )
    # Each refusal names the file and the line: the line of the byte that is not UTF-8, and the
    # closing `---` of a frontmatter with no description.
    unnamed = [
        label
        for label, text, ok in forms
        if not ok and not re.match(re.escape(str(p)) + r":\d+: ", refusals.get(text, ""))
    ]
    lines = {
        label: refusals.get(text, "").removeprefix(f"{p}:").split(":")[0]
        for label, text, _ in forms
        if label in ("no valid UTF-8", "no description")
    }
    case(
        lambda: not unnamed and lines == {"no valid UTF-8": "5", "no description": "3"},
        f"each refusal of a form names the file and the line: unnamed {unnamed}, lines {lines}",
    )

    # A rule source with no description is refused, before anything is written: oh-my-pi never
    # uses such a rule.
    for label, text in [
        ("no description", '---\npaths: ["**/*.x"]\n---\nbody\n'),
        ("no frontmatter", "body\n"),
        ("an empty description", '---\npaths: ["**/*.x"]\ndescription: ""\n---\nbody\n'),
        ("a description below its frontmatter", '---\npaths: ["**/*.x"]\n---\ndescription: x\n'),
    ]:
        base2, _, tree2 = fresh(["rules/x.md"])
        (tree2 / "rules" / "x.md").write_text(text)
        code2, out = run(base2, "--apply")
        case(
            lambda: (
                code2 == 2
                and "Traceback" not in out
                and str(tree2 / "rules" / "x.md") in out
                and "description" in out
                and not (base2 / "omp").exists()
                and not (base2 / "opencode" / "opencode.jsonc").exists()
            ),
            f"a rule source with {label} exits 2, names it, and writes nothing: {code2}, {tail(out)}",
        )
    # oh-my-pi reads the `.md` and `.mdc` files of rules/ itself, and no subdirectory of it, so a
    # rule source in a subdirectory is refused, before anything is written.
    for rel in ["rules/sub/x.md", "rules/a/b/x.md"]:
        base2, _, tree2 = fresh([rel])
        (tree2 / rel).write_text(RULE_HEAD + "body\n")
        code2, out = run(base2, "--apply")
        case(
            lambda: (
                code2 == 2
                and "Traceback" not in out
                and str(tree2 / rel) in out
                and "subdirectory" in out
                and not (base2 / "omp").exists()
                and not (base2 / "opencode" / "opencode.jsonc").exists()
                and not (base2 / "home" / ".claude" / "rules").exists()
            ),
            f"a rule source in a subdirectory of rules/, {rel}, exits 2, names it, and writes nothing: {code2}, "
            f"{tail(out)}",
        )
    case(
        lambda: profile.home + "/.claude/hooks/**" in edit_list and profile.home + "/.config/**" in edit_list,
        f"the edit list holds ~/.claude/hooks/** and ~/.config/**: {edit_list[:3]}",
    )
    case(
        lambda: not (base / ".omp").exists() and not (base / "home" / ".omp").exists(),
        "with PI_CODING_AGENT_DIR set, nothing is written to ~/.omp or to a project .omp/",
    )

    # The patterns are the template's Bash entries, rendered with the profile: deny, then ask as
    # prompt, then `kill *` and `pkill *` as prompt, as OpenCode asks for them, then allow, each in
    # the template's order, and nothing after them. oh-my-pi takes the first rule that matches, so
    # this order is Claude Code's precedence.
    signals = [{"match": "kill *", "approval": "prompt"}, {"match": "pkill *", "approval": "prompt"}]
    expected = [
        pattern
        for action, approval in (("deny", "deny"), ("ask", "prompt"), ("allow", "allow"))
        for pattern in [
            *(
                {"match": r[len("Bash(") : -1], "approval": approval}
                for r in permissions[action]
                if r.startswith("Bash(")
            ),
            *(signals if action == "ask" else []),
        ]
    ]

    def rendered():
        try:
            return omp_config(agent / OVERLAY)["bash"]["patterns"]
        except (OSError, ValueError, KeyError, TypeError) as e:
            return f"no patterns: {type(e).__name__}: {e}"

    got = rendered()
    first = next((i for i, (g, e) in enumerate(zip(got, expected)) if g != e), None)
    case(
        lambda: got == expected and len(expected) > 300,
        f"bash.patterns is the template's Bash entries, entry by entry: {len(got)} rendered, {len(expected)} in the "
        f"template, first difference at {first}",
    )

    # OpenCode's own bash asks count too: oh-my-pi asks for the same commands.
    emitted, _, _ = opencode.collect_rules()
    oc = {a: sum(1 for _, x in emitted["bash"] if x == a) for a in ("deny", "ask")}
    counted = {
        a: sum(1 for p in got if isinstance(p, dict) and p.get("approval") == b)
        for a, b in (("deny", "deny"), ("ask", "prompt"))
    }
    case(
        lambda: counted == oc,
        f"the deny and prompt counts equal the OpenCode block's bash deny and ask counts: oh-my-pi {counted}, "
        f"OpenCode {oc}",
    )

    def suffix():
        return bash_patterns(
            {
                "deny": ["Bash(npm run:*)", "Bash(ls *)", "Read(//x)"],
                "ask": ["Bash(git:*)"],
                "allow": ["Bash(git status)", "Bash", "Bashful"],
            }
        )

    case(
        lambda: (
            suffix()
            == (
                [
                    ("npm run*", "deny"),
                    ("ls *", "deny"),
                    ("git*", "prompt"),
                    ("kill *", "prompt"),
                    ("pkill *", "prompt"),
                    ("git status", "allow"),
                    ("*", "allow"),
                ],
                [("Bash(npm run:*)", "npm run*"), ("Bash(git:*)", "git*"), ("Bash", "*")],
            )
        ),
        "a `:*` suffix renders to the glob of the same prefix, a bare Bash to *, and each is listed; "
        "`kill *` and `pkill *` prompt after the asks",
    )

    omp_agent_cases(case, fresh, run, agent)

    # config.yml's chains, in the block form that oh-my-pi writes: a chain that only switches the
    # provider of the same model keeps its model out of the overlay's empty chains; a chain to
    # another model, a key with no selector, and an inline value do not.
    config_yml = (
        "theme:\n  dark: titanium\nretry:\n  maxRetries: 3\n  fallbackChains:\n"
        "    provider-b/medium-model:\n      - other/medium-model\n"
        '    "provider-a/large-model":\n      - provider-c/other-model\n'
        "    provider-c/other-model:\n    provider-d/small-model: []\n"
        "    default:\n      - other/medium-model\nmodelRoles: {}\n"
    )
    parsed = config_chains(config_yml)
    case(
        lambda: (
            parsed
            == {
                "provider-b/medium-model": ["other/medium-model"],
                "provider-a/large-model": ["provider-c/other-model"],
                "provider-c/other-model": [],
                "default": ["other/medium-model"],
            }
        ),
        f"config_chains reads retry.fallbackChains of the block form, a quoted key too, and leaves out an "
        f"inline value: {parsed}",
    )
    escaped = config_chains('retry:\n  fallbackChains:\n    "p/\\u0065scaped":\n      - "q/\\u006dodel"\n')
    case(
        lambda: escaped == {"p/escaped": ["q/model"]},
        f"config_chains reads a double-quoted key and selector as JSON strings, escapes too: {escaped}",
    )
    for model, chain, want in [
        ("p/m", ["q/m"], True),
        ("p/m", ["q/m:high", "r/*"], True),
        ("p/m", ["p/m"], False),
        ("p/m", ["q/n"], False),
        ("p/m", ["q/m", "q/n"], False),
        ("p/m", [], False),
        ("local/org/m", ["other/org/m"], True),
    ]:
        case(
            lambda: same_model(model, chain) == want,
            f"same_model({model!r}, {chain!r}) is {want}: {same_model(model, chain)}",
        )
    base, _, _ = fresh()
    (base / "omp").mkdir(parents=True, exist_ok=True)
    (base / "omp" / "config.yml").write_text(config_yml)
    code, text = run(base, "--apply")
    try:
        chains = omp_config(base / "omp" / OVERLAY)["retry"]["fallbackChains"]
    except (OSError, ValueError, KeyError) as e:
        chains = f"{type(e).__name__}: {e}"
    case(
        lambda: (
            code == 0
            and chains
            == {"provider-a/large-model": [], "provider-c/other-model": [], "provider-d/small-model": []}
            and (base / "omp" / "config.yml").read_text() == config_yml
        ),
        f"with a config.yml chain that only switches the provider, the overlay leaves that model's chain to "
        f"config.yml and leaves config.yml unchanged: {code}, {chains}, {tail(text)}",
    )

    base, _, _ = fresh()
    code, text = run(base, "--apply", extra_env={"PI_CODING_AGENT_DIR": None})
    case(
        lambda: code == 0 and (base / "home" / ".omp" / "agent" / OVERLAY).is_file(),
        f"with no PI_CODING_AGENT_DIR, the overlay goes to ~/.omp/agent: {code}, {tail(text)}",
    )


def omp_head(text):
    """({key: value} of the frontmatter of a rendered oh-my-pi agent, each value read as JSON, the
    text after the closing `---` line); ({}, text) for a file in another form."""
    lines = text.split("\n")
    try:
        end = lines.index("---", 1)
        head = {
            k: json_value(v, k) for k, v in (row.split(": ", 1) for row in cast("list[str]", lines)[1:end])
        }
    except ValueError, HarnessError:
        return {}, text
    return (head, "\n".join(lines[end + 1 :])) if lines[0] == "---" else ({}, text)


def omp_agent_cases(case, fresh, run, agent):
    """The agents, the model roles and mcp.json of oh-my-pi; `agent` is the agent directory of an
    --apply with examples/models.toml, and `case`, `fresh` and `run` are those of omp_cases."""
    from harness.install_cases import Scratch

    tail = Scratch.tail

    # The neutral tool names and oh-my-pi's, read from its builtin-names.ts at d9ee5e6: web_fetch
    # is `read`, which reads a URL, and a Kaimon tool is `mcp__kaimon_<tool>`. The role of each tier.
    names = {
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
    tables = load_models(REPO / "examples" / "models.toml")
    sources = sorted((REPO / "agents").glob("*.md"))
    seats = {s.name: (a, s) for a, council in tables.councils.items() for s in council}

    def differences(src: pathlib.Path, seat: profile_module.Seat | None = None) -> list[str]:
        """Each difference of the rendered agent of `src`, or of its council seat `seat`, from its
        contract; none when it holds."""
        fm = frontmatter.parse_file(src)
        meta = fm.meta
        name = seat.name if seat else src.stem
        try:
            head, rest = omp_head((agent / "agents" / f"{name}.md").read_text())
        except OSError as e:
            return [f"{type(e).__name__}: {e}"]
        tools = list(
            dict.fromkeys(
                names.get(t) or "mcp__kaimon_" + t.removeprefix("mcp/kaimon/") for t in meta["tools"]
            )
        )
        want = {"name": name, "description": meta["description"], "tools": tools}
        model = profile_module.agent_model(src.stem, meta.get("model"), tables, src)
        if seat:
            want["description"] = profile_module.council_description(src.stem, seat, "oh-my-pi")
            model = seat.model
        if model is not None:
            want["model"] = model
        if (effort := profile_module.agent_effort(name, model, tables)) in THINKING_LEVELS:
            want["thinking-level"] = effort
        if "skills" in meta:
            want["autoloadSkills"] = meta["skills"]
        worktree = meta.get("isolation") == "worktree" or "isolation" in fm.body
        council = src.stem in tables.councils
        opens = re.search(r"(?i)open the pull request", fm.body) is not None
        uses = (
            bool(meta.get("skills"))
            or "agent" in meta["tools"]
            or "shell" in meta["tools"]
            or worktree
            or council
            or "write" in meta["tools"]
            or opens
        )
        # The body names oh-my-pi's copies of the shared paths, and each Kaimon tool by oh-my-pi's name.
        body = frontends.relocate(
            fm.body.lstrip("\n").replace("mcp__kaimon__", "mcp__kaimon_").encode(),
            str(cast("pathlib.Path", agent)),
        ).decode()
        # The text before the body: the Under oh-my-pi section, which the body cannot stand in for.
        under = rest.removesuffix(body)
        comment = f"<!-- Generated by `harness install` from agents/{src.name} of the harness repository."
        return [
            d
            for d, bad in [
                (f"the frontmatter {head} is not {want}", head != want),
                ("no generated-by comment naming its source in agents/", comment not in under),
                ("the body is not the source's", not rest.endswith(body) or not fm.body.strip()),
                (
                    "an Under oh-my-pi section where no mechanism is used, or none where one is",
                    ("## Under oh-my-pi" in under) != uses,
                ),
                ("no council rule", council and "critics here, `1a`" not in under),
                (
                    "no skills rule naming each skill",
                    any(
                        f"`{s}` skill" not in under and f"`{s}`," not in under and f"`{s}` and" not in under
                        for s in meta.get("skills", [])
                    ),
                ),
                (
                    "no `harness worktree add` rule for isolation: worktree",
                    worktree
                    and ("Nothing makes a worktree" not in under or "harness worktree add" not in under),
                ),
                (
                    "no `task` rule for the agent tool",
                    "agent" in meta["tools"] and "`task` tool" not in under,
                ),
                (
                    "no `timeout` rule for the shell tool",
                    "shell" in meta["tools"] and "`timeout`" not in under,
                ),
                (
                    "no approval rule for the shell tool",
                    "shell" in meta["tools"] and "needs approval" not in under,
                ),
                (
                    "no `agent://` rule for the write tool",
                    "write" in meta["tools"] and "`agent://" not in under,
                ),
                ("no rule that hands `gh pr create` to the caller", opens != ("gh pr create" in under)),
                (
                    "a Kaimon tool named as Claude Code names it, not as oh-my-pi does",
                    "mcp__kaimon__" in rest,
                ),
            ]
            if bad
        ]

    rendered = sorted(p.name for p in (agent / "agents").glob("*.md")) if (agent / "agents").is_dir() else []
    case(
        lambda: (
            rendered == sorted([s.name for s in sources] + [f"{s}.md" for s in seats])
            and len(sources) == 24
            and seats
        ),
        f"--apply renders one oh-my-pi agent per agent of agents/, 24, and one per council seat: {rendered}",
    )
    case(
        lambda: {s.stem: differences(s) for s in sources} == {s.stem: [] for s in sources},
        "each of the 24 agents has its name, its description, its tools mapped by the table, its model and "
        "its effort as thinking-level from [omp], its skills as autoloadSkills, and its body, with an Under "
        "oh-my-pi section where it uses a Claude Code mechanism: "
        + "; ".join(f"{s.stem} {differences(s)}" for s in sources if differences(s))[:1500],
    )
    # A body that names a Kaimon tool names it as oh-my-pi does, as OpenCode's names it as OpenCode does.
    named = [s.stem for s in sources if "mcp__kaimon__" in s.read_text()]
    case(
        lambda: (
            named != []
            and all(
                "mcp__kaimon_ex" in (cast("pathlib.Path", agent) / "agents" / f"{n}.md").read_text()
                and "mcp__kaimon__" not in (cast("pathlib.Path", agent) / "agents" / f"{n}.md").read_text()
                for n in named
            )
        ),
        f"each body that names a Kaimon tool names it `mcp__kaimon_<tool>`, oh-my-pi's name: {named}",
    )
    by_stem = {s.stem: s for s in sources}
    case(
        lambda: all(differences(by_stem[a], s) == [] for a, s in seats.values()),
        "each council seat is its agent with the seat's name, model and description, and the agent's body: "
        + "; ".join(
            f"{s.name} {differences(by_stem[a], s)}" for a, s in seats.values() if differences(by_stem[a], s)
        )[:1500],
    )
    councils = tables.councils
    verify = [s.name for council in councils.values() for s in council if s.verify]
    rendered_agents = cast("pathlib.Path", agent) / "agents"
    case(
        lambda: (
            len(verify) == len(councils) > 0
            and all("judges each verify round" in (rendered_agents / f"{v}.md").read_text() for v in verify)
        ),
        f"each council's verify seat's description says that it judges each verify round: {verify}",
    )

    # The model roles: the default on the `medium` tier's model, and no other.
    try:
        roles = omp_config(agent / OVERLAY).get("modelRoles")
    except (OSError, ValueError) as e:
        roles = f"{type(e).__name__}: {e}"
    case(
        lambda: roles == {"default": tables.tiers["medium"]},
        f"the overlay's modelRoles holds the default on the medium tier's model: {roles}",
    )
    # No silent fallback: every model that an agent or seat can run on has an empty chain, every
    # model that a rendered agent or seat names is among them, and the overlay holds no other
    # chain, so it neither adds a fallback nor hides config.yml's. A tier that no agent names
    # still has its chain.
    named = {
        json_value(m, "model")
        for p in (agent / "agents").glob("*.md")
        for m in re.findall(r"(?m)^model: (\".*\")$", p.read_text())
    }
    try:
        chains = omp_config(agent / OVERLAY).get("retry", {}).get("fallbackChains")
    except (OSError, ValueError) as e:
        chains = f"{type(e).__name__}: {e}"
    case(
        lambda: (
            len(named) > 1
            and chains == {m: [] for m in agent_models(tables)}
            and named <= set(agent_models(tables))
        ),
        f"the overlay gives each model of an agent or a seat, and only those, an empty fallback chain: {chains}, "
        f"{sorted(named)}",
    )
    # A missing tier, no model tables, and a tier that is no string, blank or not a tier exit 2 and
    # write nothing. The example's [omp.models] replaces the shared small tier.
    example = (REPO / "examples" / "models.toml").read_text()
    shared_small, omp_small = 'small = "provider-b/small-model"\n', 'small = "provider-d/small-model"\n'
    at = example.index("[models]\n") + len("[models]\n")
    for label, text, word in [
        ("no small tier", example.replace(shared_small, "", 1).replace(omp_small, "", 1), "small"),
        ("no shared tables and no [omp]", example[: example.index("# --- The tables")], "large"),
        ("a tier that is a number", example.replace(omp_small, "small = 5\n", 1), "small"),
        ("a blank tier", example.replace(omp_small, 'small = " "\n', 1), "small"),
        ("a key that is no tier", example[:at] + 'gpt = "provider-c/other-model"\n' + example[at:], "gpt"),
        ("a tier directly in [omp]", example + '\n[omp]\nlarge = "p/m"\n', "[omp.models]"),
        ("a tier at the top level", 'large = "p/m"\n' + example, "[models]"),
        ("an unknown top-level table", example + '\n[modles]\nlarge = "p/m"\n', "modles"),
        ("a council keyed by no agent", example + "\n[councils.nosuch]\n", "councils.nosuch"),
    ]:
        base2, _, _ = fresh()
        models = base2 / "models.toml"
        models.write_text(text)
        code2, out = run(base2, "--apply", models=models)
        case(
            lambda: (
                code2 == 2
                and "Traceback" not in out
                and str(models) in out
                and word in out
                and not (base2 / "omp").exists()
                and not (base2 / "opencode" / "opencode.jsonc").exists()
            ),
            f"a models.toml with {label} exits 2, names the file and {word}, and writes nothing: {code2}, {tail(out)}",
        )

    # The MCP entry: Kaimon over HTTP, the token read by a command at connect time, no other
    # server, and no foreign configuration source opted in, so ~/.claude.json is not imported.
    url, token = "http://127.0.0.1:2828/", "~/.config/kaimon/auth-token"
    want = {
        "mcpServers": {
            "kaimon": {
                "type": "http",
                "url": url,
                "timeout": 300000,
                "headers": {"Authorization": f"!printf 'Bearer %s' \"$(cat {token})\""},
            }
        }
    }
    try:
        mcp = json_value(cast("pathlib.Path", agent).joinpath("mcp.json").read_text(), "mcp.json")
    except (OSError, ValueError, HarnessError) as e:
        mcp = f"{type(e).__name__}: {e}"
    oc = (REPO / "adapters" / "opencode" / "opencode.jsonc").read_text()
    case(
        lambda: mcp == want and f'"url": "{url}"' in oc and f"{{file:{token}}}" in oc,
        f"mcp.json holds the Kaimon entry alone, over HTTP, with the URL and the token file of opencode.jsonc: {mcp}",
    )
    lean_prof = profile_module.Profile(
        home="/h",
        harness="/h/Harness",
        memory_project="-h",
        tree_agents="/t",
        org=("example-org",),
        repository_roots=("/r",),
        leak=("example-user",),
        autocommit_branch="main",
        lean_project="/h/Research/ExampleFormal",
    )
    lean_mcp = cast("dict[str, Any]", json_value(render_mcp(lean_prof), "mcp.json"))
    want_lean_mcp: dict[str, object] = {
        "command": "/h/.local/bin/lean-lsp-mcp",
        "args": [],
        "env": {"LEAN_PROJECT_PATH": "/h/Research/ExampleFormal"},
    }
    lean_ok = lean_mcp.get("mcpServers", {}).get("lean-lsp") == want_lean_mcp and "kaimon" in lean_mcp.get(
        "mcpServers", {}
    )
    case(
        lambda: lean_ok,
        f"render_mcp adds lean-lsp alongside kaimon when lean_project is set: {lean_mcp}",
    )
    # An `ex` call that Kaimon holds up to its promotion threshold ends inside the request timeout.
    promote = [
        re.findall(
            r"(?:<key>KAIMON_GATE_PROMOTE_AFTER</key>\s*<string>|^Environment=KAIMON_GATE_PROMOTE_AFTER=)(\d+)",
            (REPO / unit).read_text(),
            re.MULTILINE,
        )
        for unit in ("launchagents/kaimon.plist", "systemd/kaimon.service")
    ]
    case(
        lambda: (
            promote[0] == promote[1]
            and len(promote[0]) == 1
            and int(promote[0][0]) * 1000 < KAIMON_TIMEOUT_MS
        ),
        f"the KAIMON_GATE_PROMOTE_AFTER of kaimon.plist and kaimon.service, {promote}, is one value in seconds "
        f"below the request timeout of {KAIMON_TIMEOUT_MS} ms",
    )
    try:
        config = omp_config(agent / OVERLAY)
    except (OSError, ValueError) as e:
        config = {"error": str(e)}
    case(
        lambda: (
            "enabledProviders" not in config and "disabledProviders" not in config and "error" not in config
        ),
        f"the overlay opts no foreign source in, so ~/.claude.json is not imported: {sorted(config)}",
    )

    # An unmapped tool, a tool of another MCP server, a Kaimon wildcard, an unknown tier, a reserved
    # name and a name that is not its file name exit 2.
    scratch = agent.parent / "omp-sources"
    scratch.mkdir(exist_ok=True)
    head = '---\nname: {name}\nmodel: {model}\ndescription: "d"\ntools:\n  - read\n  - {tool}\n---\nbody\n'
    for label, name, model, tool, words in [
        ("an unmapped tool", "x", "large", "Frobnicate", ["Frobnicate"]),
        ("a tool of another MCP server", "x", "large", "mcp/github/get_issue", ["mcp/github/get_issue"]),
        ("a Kaimon wildcard", "x", "large", "mcp/kaimon/*", ["mcp/kaimon/*"]),
        ("an unknown tier", "x", "nosuch", "shell", ["nosuch"]),
        ("the reserved name main", "main", "large", "shell", ["main"]),
        ("the reserved name Sub", "Sub", "large", "shell", ["Sub"]),
        ("a name that is not its file name", "y", "large", "shell", ["'y'", "'x'"]),
    ]:
        src = scratch / ("x.md" if name == "y" else f"{name}.md")
        src.write_text(head.format(name=name, model=model, tool=tool))
        try:
            render_agent(src, models)
            refusal = None
        except HarnessError as e:
            refusal = str(e)
        except Exception as e:  # noqa: BLE001 — a crash is no refusal, and the next case still runs
            refusal = f"crash {type(e).__name__}: {e}"
        case(
            lambda: (
                refusal is not None
                and not refusal.startswith("crash")
                and str(src) in refusal
                and all(w in refusal for w in words)
            ),
            f"an agent with {label} exits 2 and names the file and {words}: {refusal}",
        )
        src.unlink()

    # An installed oh-my-pi agent with no source is EXTRA, with its removal, and stays: oh-my-pi
    # still lists it. It reads the `.md` files of agents/ only.
    base2, _, _ = fresh()
    run(base2, "--apply")
    stale, other = base2 / "omp" / "agents" / "old.md", base2 / "omp" / "agents" / "notes.txt"
    for f in (stale, other):
        f.write_text("---\nname: old\ndescription: d\n---\n")
    code2, out = run(base2)
    case(
        lambda: (
            code2 == 0
            and f"EXTRA: {stale} " in out
            and f"rm '{stale}'" in out
            and stale.is_file()
            and f"EXTRA: {other} " not in out
            and "julia-builder.md is installed" not in out
        ),
        f"an installed oh-my-pi agent with no source is EXTRA, with its removal, and the rendered agents and a "
        f"file of another suffix are not: {code2}, {[l for l in out.splitlines() if 'EXTRA' in l]}",
    )
