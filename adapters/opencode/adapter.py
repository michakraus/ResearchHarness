"""The adapter of OpenCode: its part of `harness install`, and the generators of the agents and
the permission block.

    harness permissions [--apply]    # the permission block of opencode.jsonc and guard-paths.json
    harness install [--apply] [--force]

`harness install` installs into OpenCode's configuration directory, $OPENCODE_CONFIG_DIR, else
~/.config/opencode, which must exist:

  adapters/opencode/opencode.jsonc -> opencode.jsonc       (REPLACED, after a backup; rendered)
  adapters/opencode/OPENCODE-DELTA.md -> AGENTS.md         (OpenCode's global instruction file)
  agents/*.md                      -> agents/               (rendered with the model tables, below)
  adapters/opencode/plugins/*.ts   -> plugins/              (added; other plugins untouched;
                                                             env.ts with the template's `env`,
                                                             render_plugin)
  settings/guard-paths.json        -> plugins/              (the path guard's deny list, which
                                                             oh-my-pi and Antigravity read too;
                                                             rendered, with the environment's
                                                             interpreter as `python`, which runs
                                                             the guard)
  the Claude Code layer's rules/, RTK.md, instructions/, hooks/ and skills/
                                   -> the same paths        (OpenCode's own copies; frontends.shared:
                                                             the guard package among them)
  adapters/opencode/skill-sections/<skill>.md
                                   -> skills/<skill>/SKILL.md (an "Under OpenCode" section between
                                                             its frontmatter and its body;
                                                             frontends.skill_sections)

After the files, the links that an earlier install wrote to ~/.agents/skills/ are removed
(`skill_links`): OpenCode reads that directory too.

opencode.jsonc and guard-paths.json hold {home} and {providers}, rendered with the
private profile and the providers of providers.toml beside it (harness.providers); each model of
the context limits becomes a provider entry before those (`context_providers`), and the `model`
and `small_model` of opencode.jsonc are the models of the `medium` and the `small` tier
(`with_models`). The agents are rendered from their neutral source in agents/,
not from the installed copies, with the model tables that OpenCode shares with oh-my-pi and the
keys of [opencode] over them (profile.model_tables). OpenCode reads
AGENTS.md of its configuration directory in place of ~/.claude/CLAUDE.md, and its copies of RTK.md,
the core and the tree instructions through `instructions` in opencode.jsonc. Every text but
AGENTS.md names OpenCode's copies, not Claude Code's (frontends.relocate). An installed agent,
plugin, rule or skill with no copy here is reported, with the command that removes it.

The installed opencode.jsonc can hold a secret that the repository's copy must never contain. If
it holds a literal `Authorization` value, the install refuses to replace it, unless `--force`,
and exits 2: replacing it would remove a working credential.

`harness install` renders the agents on every run; none of them is committed. The permission
block and `settings/guard-paths.json` hold no profile value, so they stay committed, and
`harness permissions` regenerates them from the settings template.

THE AGENTS. Each agent of agents/ becomes an OpenCode agent; a rendered
copy has one source, so it cannot drift from it. What changes in the port, and nothing else does:

1. The frontmatter. The `description:` line is copied as raw text. The neutral `tools:` (`shell`
   is `bash`, `agent` is `task`, `mcp/kaimon/<tool>` is `kaimon_<tool>`), `skills:` and
   `permissionMode:` have no OpenCode key, so all three become `permission:`. The tier of `model:`
   maps through `models` of the model tables (`models.toml`), unless `model_overrides`
   names the agent; an agent
   with no `model:` inherits its caller's model in both frontends. `councils` adds copies of an
   agent on other models; the description of a seat with `verify = true` says that it also judges
   each verify round. `effort:`, `omitClaudeMd:`, `cacheTtl:` and `isolation:` have no
   OpenCode equivalent and are dropped; the last one becomes a rule in the preamble.
2. MCP tool names. OpenCode names an MCP tool `<server>_<tool>`, so `mcp__kaimon__ex` in the body
   becomes `kaimon_ex`.
3. A preamble, "Under OpenCode", before the body, from the sections of UNDER-OPENCODE.md as
   oh-my-pi's adapter writes its own (frontends.under). It replaces each Claude Code mechanism
   the agent depends on: a council, preloaded skills, worktree isolation, the `Agent` tool and the
   shell, whose rule also says that Claude Code's sandbox does not hold the session. An agent that
   uses none of them gets none.

THE PERMISSION BLOCK translates the `deny` and `ask` rules of the settings template. A
hand-copied list is where a typo becomes a silent hole, so the translation round-trips: every
input rule is emitted or listed in the report with the reason it was dropped, and the counts add
up. Three semantic differences:

1. Claude Code resolves by category (deny beats ask beats allow) and ignores order; OpenCode
   takes the last matching rule within one object. So `ask` is emitted first and `deny` after it.
2. The `allow` list of Claude Code is not ported. Under Claude Code `autoAllowBashIfSandboxed`
   approves any sandboxed command, so most of that list is inert; OpenCode has no sandbox and
   defaults to allow, so porting it would add untested patterns that can only produce false
   prompts.
3. Claude Code writes `Bash(cmd *)`, `Read(//abs/path)` and `mcp__server__tool`. OpenCode keys
   by tool name, and MCP tools are `<server>_<tool>`. The `//` prefix of the absolute paths of
   Claude Code is reduced to one slash.
"""

import argparse
import contextlib
import dataclasses
import difflib
import io
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import tomllib
import types
from collections.abc import Callable
from typing import Any, cast
from unittest import mock

from harness import REPO, HarnessError, changing, frontends, frontmatter, install, jsonio, outcome, providers
from harness import cli
from harness import sources
from harness import profile as profile_module

NAME = "opencode"
TEMPLATES = ["adapters/opencode/opencode.jsonc", "settings/guard-paths.json"]

SOURCE = REPO / "adapters" / "opencode"
SETTINGS = REPO / "settings" / "settings.proposal.json"
# The deny list of the guard's path check, which the adapters of oh-my-pi and Antigravity read too.
GUARD_PATHS = REPO / "settings" / "guard-paths.json"
FIXTURES = SOURCE / "fixtures"
# Each file <skill>.md here is the "Under OpenCode" section of OpenCode's copy of
# skills/<skill>/SKILL.md (frontends.skill_sections).
SKILL_SECTIONS = SOURCE / "skill-sections"

# Narrower than the tool list can say. OpenCode's `edit` covers edit, write and patch together,
# so an agent whose Claude body confines it to specific paths gets those paths as path rules.
EDIT_OVERRIDES = {
    "changelog-scribe": [("*", "deny"), ("**/CHANGELOG.md", "allow"), ("**/changelog.d/*.md", "allow")],
}

# The "Under OpenCode" section of the agents: one `## <mechanism>` rule each (preamble).
UNDER = SOURCE / "UNDER-OPENCODE.md"

MCP_PREFIX = "mcp__kaimon__"

# MCP servers configured for OpenCode. A rule naming any other server is dropped: the tool
# cannot be called, so a permission for it is dead weight in every prompt.
OPENCODE_MCP_SERVERS = ["kaimon", "lean-lsp"]

# Kaimon tools already disabled server-side in ~/Research/.kaimon/tools.json. That file governs
# the server, which serves BOTH harnesses, so these are unreachable here regardless of any
# permission rule. Re-stating them would imply a control that is actually applied elsewhere.
KAIMON_SERVER_SIDE_DISABLED = [
    "connect_tcp",
    "set_tty",
    "format_code",
    "lint_package",
    "code_typed",
    "code_lowered",
    "profile_code",
]

# Claude tool name -> OpenCode permission key. OpenCode's `edit` covers edit, write and patch
# together, so Claude's Edit and Write both land there.
CLAUDE_TO_OPENCODE_TOOL = {
    "Bash": "bash",
    "Read": "read",
    "Edit": "edit",
    "Write": "edit",
    "Glob": "glob",
    "Grep": "grep",
    "WebFetch": "webfetch",
    "WebSearch": "websearch",
}

# Rules with no Claude counterpart, because they guard files that only OpenCode reads. They are
# appended last so they win over anything above them.
#
# Claude Code denies an edit of the installed ~/.claude/agents/** and puts ~/.claude/skills/**
# behind `ask`. The OpenCode equivalents are installed into ~/.config/opencode, itself `deny`
# through Claude's ~/.config/** rule; without these the same files are guarded under one harness
# and not the other.
#
# OpenCode's own credentials have no Claude rule either: `auth.json` holds the API key of every
# provider. Claude Code's sandbox never lets a command read it; OpenCode has no sandbox, so a
# `read` deny and the path guard are what is left.
#
# An edit of a git hook or a CI workflow asks here on each call (frontends.EDIT_SCOPE_ASKS); Claude
# Code asks once per worktree and session, through its hook `edit-scope.py`.
#
# `kill` and `pkill` ask here and in oh-my-pi, and not in Claude Code (frontends.SIGNAL_ASKS).
#
# An edit of the harness's OpenCode sources, adapters/opencode/**, and of the guards' shared deny
# list, settings/guard-paths.json, asks here. Claude Code reads neither; oh-my-pi asks for its own
# sources (OMP_EDIT_ASKS of its adapter).
#
# `external_directory` allows the paths outside the session root that the instructions send an
# agent to: ~/Research for a session rooted in a worktree, the rule, skill and agent files, the
# installed OpenCode configuration, the installed Julia package sources, and /tmp. Edits there
# stay gated: ~/.config/** and the installed agents, skills and rules are denied, other skills
# ask, and ~/.julia/packages/** is denied, because no other rule gates an edit there. Its first
# rule denies every other path: the built-in rule set of OpenCode 2 starts with an allow of
# everything, and the last matching rule wins, so without it a path outside the allow entries is
# allowed.
OPENCODE_ONLY_RULES = [
    ("read", [("{home}/.local/share/opencode/**", "deny")]),
    ("bash", [(p, "ask") for p in frontends.SIGNAL_ASKS]),
    (
        "edit",
        [
            ("{harness}/adapters/opencode/**", "ask"),
            ("{harness}/settings/guard-paths.json", "ask"),
            *((p, "ask") for p in frontends.EDIT_SCOPE_ASKS),
            ("{home}/.julia/packages/**", "deny"),
        ],
    ),
    (
        "external_directory",
        [
            ("*", "deny"),
            ("{home}/.julia/packages/*", "allow"),
            ("{home}/Research/*", "allow"),
            ("{home}/.claude/rules/*", "allow"),
            ("{home}/.claude/skills/*", "allow"),
            ("{home}/.claude/agents/*", "allow"),
            ("{home}/.config/opencode/*", "allow"),
            ("/tmp/*", "allow"),
        ],
    ),
]

RESTART = "Restart OpenCode: its installed files changed, and it reads its configuration once, at startup."

# The `output` of a model's `limit` that a context limit writes: OpenCode's schema needs
# one, and OpenCode caps a request's output at 32,000 tokens by default.
OUTPUT_LIMIT = 32000
# The tiers of models.toml whose models become the session's `model` and the background
# `small_model` of opencode.jsonc; DEFAULT_TIER is oh-my-pi's too (`modelRoles.default`).
DEFAULT_TIER, SMALL_TIER = "medium", "small"


# ---------------------------------------------------------------------------------------------
# The model tables


def load_models(path: str | pathlib.Path) -> profile_module.ModelTables:
    """OpenCode's model tables at `path`, the shared ones with [opencode]'s over them, every
    sub-table present (profile.model_tables)."""
    return profile_module.model_tables(path, "opencode")


# ---------------------------------------------------------------------------------------------
# The agents


def generated_comment(source):
    return (
        f"<!-- Generated by `harness install` from agents/{source}.md of the harness repository. "
        f"Do not edit this file: edit the source and run `harness install --apply`. -->"
    )


def permission_block(name, meta):
    tools = set(meta.get("tools", []))
    lines = ["permission:"]
    if name in EDIT_OVERRIDES:
        lines.append("  edit:")
        lines += [f'    "{pattern}": {action}' for pattern, action in EDIT_OVERRIDES[name]]
    elif meta.get("permissionMode") == "plan" or not tools & {"edit", "write"}:
        lines.append("  edit: deny")
    for tool, key in (
        ("shell", "bash"),
        ("agent", "task"),
        ("web_fetch", "webfetch"),
        ("web_search", "websearch"),
    ):
        if tool not in tools:
            lines.append(f"  {key}: deny")
    # OpenCode takes the last matching rule, so the allows follow the deny.
    lines.append("  kaimon_*: deny")
    lines += [
        f"  kaimon_{t[len(frontmatter.MCP) :]}: allow"
        for t in sorted(t for t in tools if t.startswith(frontmatter.MCP))
    ]
    lines += ["  skill:", '    "*": deny']
    lines += [f"    {skill}: allow" for skill in meta.get("skills", [])]
    return "\n".join(lines)


def preamble(name: str, meta: dict[str, Any], body: str, models: profile_module.ModelTables) -> str:
    """The "Under OpenCode" section of the agent `name` with frontmatter `meta` and `body`: the
    rules of UNDER for each Claude Code mechanism that it uses, as oh-my-pi's adapter writes its own
    (frontends.under); "" when it uses none."""
    tools, skills = meta.get("tools", []), meta.get("skills", [])
    seats = len(models.councils.get(name, ()))
    used = [
        key
        for key, uses in [
            ("council", bool(seats)),
            ("skills", bool(skills)),
            ("worktree", meta.get("isolation") == "worktree" or "isolation" in body),
            ("agent", "agent" in tools),
            # Every agent with `shell`, not only those whose text names `run_in_background`: the
            # default `timeout` is short, and a full suite under julia-test-runner runs for 20-100
            # minutes. Only a command runs outside a sandbox, so the sandbox rule goes here too.
            ("bash", "shell" in tools),
        ]
        if uses
    ]
    return frontends.under("OpenCode", UNDER, used, skills, seats=seats)


def yaml_string(value: str) -> str:
    # Defer PyYAML so bootstrap commands that load adapters run before the environment has site-packages.
    import yaml

    # Keep model table data on one physical line so it cannot change the frontmatter structure.
    return yaml.safe_dump(value, default_style='"', width=float("inf")).rstrip("\n")


def port(
    path: str | pathlib.Path,
    models: profile_module.ModelTables,
    root: str = "~/.config/opencode",
) -> list[tuple[str, str]]:
    """The OpenCode agent for one Claude Code agent, then its council copies: [(name, text), …].
    A copy differs from the agent in its name, its model, `hidden: true` and its description. The
    body names the copies below `root`, the configuration directory (frontends.relocate)."""
    path = pathlib.Path(path)
    source = path.name.removesuffix(".md")
    fm = frontmatter.parse_file(path)
    meta = fm.meta
    if "description" not in fm.lines:
        raise HarnessError(f"{path}: no `description:` line")
    model = profile_module.agent_model(source, meta.get("model"), models, path)
    body = fm.body.replace(MCP_PREFIX, "kaimon_")
    section = preamble(source, meta, body, models)
    rest = frontends.relocate(
        ((section + "\n" if section else "") + body.lstrip("\n")).encode(), root
    ).decode()

    def render(name: str, description: str, model: str | None, *, hidden: bool) -> str:
        head = ["---", description, "mode: subagent"]
        if hidden:
            head.append("hidden: true")
        if model is not None:
            head.append(f"model: {yaml_string(model)}")
        # One effort, in oh-my-pi's order (profile.agent_effort). A `reasoning_effort` entry serves a
        # model that has no variant for its level: it is written as reasoningEffort, any other as variant.
        effort = profile_module.agent_effort(name, model, models)
        if effort is not None:
            key = (
                "reasoningEffort"
                if name in models.reasoning_effort and name not in models.variants
                else "variant"
            )
            head.append(f"{key}: {yaml_string(effort)}")
        head += [permission_block(source, meta), "---"]
        return "\n".join(head) + "\n\n" + generated_comment(source) + "\n\n" + rest

    agents = [(source, render(source, fm.lines["description"], model, hidden=False))]
    for seat in models.councils.get(source, ()):
        agents.append(
            (
                seat.name,
                render(
                    seat.name,
                    "description: "
                    + json.dumps(
                        profile_module.council_description(source, seat, "OpenCode"), ensure_ascii=False
                    ),
                    seat.model,
                    hidden=True,
                ),
            )
        )
    return agents


def render_agents(
    source_dir: str | pathlib.Path,
    models: profile_module.ModelTables,
    root: str = "~/.config/opencode",
) -> list[tuple[str, str]]:
    """Every agent of `source_dir` and its council copies, ported with `root` (port): [(name,
    text), …]. A council keyed by a name that no agent of `source_dir` has exits 2."""
    paths = sorted(pathlib.Path(source_dir).glob("*.md"))
    sources = {p.stem: p for p in paths}
    for agent, seats in models.councils.items():
        if agent not in sources:
            raise HarnessError(
                f"{models.path}: councils.{agent} names no agent of {source_dir}; "
                "a council is keyed by the agent it copies"
            )
        for seat in seats:
            if seat.name in sources:
                raise HarnessError(
                    f"{models.path}: the seat {seat.name!r} of councils.{agent} has the "
                    f"name of the agent {sources[seat.name]}"
                )
    return [a for path in paths for a in port(path, models, root)]


# ---------------------------------------------------------------------------------------------
# The permission block


def parse_rule(rule):
    """(kind, key, pattern) of one Claude rule, `kind` "tool" or "mcp"; None for another form."""
    m = re.fullmatch(r"([A-Za-z]+)\((.*)\)", rule)
    if m:
        tool, pattern = m.groups()
        # Claude writes an absolute path as //abs/path; one slash is the real path. In the
        # template that is /{home}/..., and OpenCode's pattern is {home}/....
        pattern = re.sub(r"^/\{home\}", "{home}", re.sub(r"^//", "/", pattern))
        key = CLAUDE_TO_OPENCODE_TOOL.get(tool)
        return None if key is None else ("tool", key, pattern)
    if rule.startswith("mcp__"):
        return ("mcp", rule, "")
    return None


def classify_mcp(rule):
    """("emit", name) or ("drop", reason)."""
    parts = rule.split("__")
    if len(parts) < 3:
        return ("drop", "unparseable MCP rule")
    server, tool = parts[1], "__".join(parts[2:])
    if server not in OPENCODE_MCP_SERVERS:
        return ("drop", f"server '{server}' is not configured for OpenCode")
    if server == "kaimon" and tool in KAIMON_SERVER_SIDE_DISABLED:
        return ("drop", "already disabled server-side in ~/Research/.kaimon/tools.json")
    return ("emit", f"{server}_{tool}")


def collect_rules(settings=SETTINGS):
    """(emitted, dropped, permissions): `emitted` maps an OpenCode key to [(pattern, action)],
    `dropped` is [(rule, action, reason)], `permissions` the template's own object."""
    permissions = cast("dict[str, Any]", jsonio.load(cast("str", settings)))["permissions"]
    emitted, dropped = {}, []
    # `ask` first, then `deny`: OpenCode takes the last matching rule, so deny beats ask.
    for action in ("ask", "deny"):
        for rule in permissions.get(action, []):
            parsed = parse_rule(rule)
            if parsed is None:
                dropped.append((rule, action, "not a recognised rule form"))
                continue
            kind, key, pattern = parsed
            if kind == "mcp":
                verdict, payload = classify_mcp(key)
                if verdict == "drop":
                    dropped.append((rule, action, payload))
                    continue
                # An MCP tool has no sub-pattern: the key is the tool.
                emitted.setdefault(payload, []).append(("*", action))
            else:
                emitted.setdefault(key, []).append((pattern, action))
    for key, rules in OPENCODE_ONLY_RULES:
        emitted.setdefault(key, []).extend(rules)
    if "read" in emitted:
        emitted["read"] = with_root_forms(emitted["read"])
    return emitted, dropped, permissions


def with_root_forms(rules):
    """`rules` with each `**/X` rule followed by `X`, the same rule for a file of the project root.
    OpenCode 2 matches a pattern against the path relative to the project root, turns `*` into
    `.*` and anchors both ends, so `**/.env` needs a `/` before `.env` and misses `.env` itself."""
    return [r for p, a in rules for r in [(p, a)] + ([(p[3:], a)] if p.startswith("**/") else [])]


def json_key(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_block(emitted):
    """The `permission` block as JSONC, in a stable order; `bash`, the largest, goes last."""
    order = ["read", "edit", "external_directory", "glob", "grep", "webfetch", "websearch"]
    mcp = sorted(k for k in emitted if any(k.startswith(s + "_") for s in OPENCODE_MCP_SERVERS))
    keys = [k for k in order if k in emitted] + mcp + (["bash"] if "bash" in emitted else [])
    out = ['  "permission": {\n']
    for i, key in enumerate(keys):
        rules = emitted[key]
        # An MCP tool carries a single "*" rule; it renders as a bare action.
        if len(rules) == 1 and rules[0][0] == "*":
            out.append(f'    {json_key(key)}: "{rules[0][1]}"')
        else:
            out.append(f"    {json_key(key)}: {{\n")
            out += [
                f'      {json_key(p)}: "{a}"' + ("\n" if j == len(rules) - 1 else ",\n")
                for j, (p, a) in enumerate(rules)
            ]
            out.append("    }")
        out.append("\n" if i == len(keys) - 1 else ",\n")
    out.append("  }\n")
    return "".join(out)


def guard(emitted):
    """`settings/guard-paths.json`: the `read` denies, for the path check of the guard that
    `plugins/guards.ts` runs, which applies them to the paths of a `shell` call. A root form is left
    out: the guard tests absolute paths, where its `**/X` already matches."""
    denies = [p for p, a in emitted["read"] if a == "deny"]
    return (
        json.dumps({"deny": [p for p in denies if "**/" + p not in denies]}, indent=2, ensure_ascii=False)
        + "\n"
    )


def report(emitted, dropped, permissions):
    """The audit: the counts, the round trip, the rules per key and the dropped rules."""
    n_in = len(permissions.get("deny", [])) + len(permissions.get("ask", []))
    n_out = sum(len(v) for v in emitted.values())
    n_new = sum(len(rules) for _, rules in OPENCODE_ONLY_RULES)
    n_root = sum(p.startswith("**/") for p, _ in emitted.get("read", []))
    # The OpenCode-only rules and the root forms have no input counterpart, so they are subtracted
    # before the identity is checked; otherwise adding one would mask a rule that went missing.
    lines = [
        f"input rules (deny + ask): {n_in}",
        f"emitted:                  {n_out} ({n_new} OpenCode-only, {n_root} root forms)",
        f"dropped:                  {len(dropped)}",
        f"round-trip:               {'OK' if (n_out - n_new - n_root) + len(dropped) == n_in else 'MISMATCH'}",
        "",
        "per permission key:",
        *(f"  {key.ljust(24)}{len(emitted[key])}" for key in sorted(emitted)),
        "",
        "dropped rules, with the reason:",
        *(f"  [{action}] {rule.ljust(44)}{reason}" for rule, action, reason in dropped),
        "",
        f"NOT PORTED BY DESIGN: the {len(permissions.get('allow', []))} `allow` rules. OpenCode has no sandbox and",
        "defaults to allow, so they would add untested patterns and no control.",
    ]
    return "\n".join(lines) + "\n"


BLOCK = re.compile(r'^  "permission": \{\n.*?^  \}\n', re.M | re.S)


def permission_files(emitted, source=SOURCE):
    """[(path, committed text, generated text)] of opencode.jsonc and settings/guard-paths.json."""
    config = source / "opencode.jsonc"
    text = config.read_text()
    if not BLOCK.search(text):
        raise HarnessError(f'no `  "permission": {{` block in {config}')
    guard_path = GUARD_PATHS
    return [
        (config, text, BLOCK.sub(lambda m: render_block(emitted), text)),
        (guard_path, guard_path.read_text(), guard(emitted)),
    ]


def cmd_permissions(args):
    emitted, dropped, permissions = collect_rules()
    print(report(emitted, dropped, permissions))
    changes = 0
    for path, committed, generated in permission_files(emitted):
        label = str(path.relative_to(REPO))
        if committed == generated:
            print(f"{label:<34} already identical")
            continue
        changes += 1
        print(f"{label:<34} REPLACE")
        for line in difflib.unified_diff(committed.splitlines(), generated.splitlines(), lineterm="", n=0):
            if not line.startswith(("---", "+++")):
                print("    " + line)
        if args.apply:
            path.write_text(generated)
    print(f"\n{changes} change(s) {'made' if args.apply else 'to make'}.")
    return outcome(args, changes)


# ---------------------------------------------------------------------------------------------
# The skill links


def skill_links(home, apply):
    """Remove the links of `home`/.agents/skills into `home`/.claude/skills, which an earlier
    install wrote: each frontend holds its own copy of the skills, and OpenCode and oh-my-pi both
    read ~/.agents/skills. [(name, status, changes)]: `changes` is 1 for a link to remove, and 0 for
    anything else there, which is reported as EXTRA with its removal command."""
    source = pathlib.Path(home) / ".claude" / "skills"
    target = pathlib.Path(home) / ".agents" / "skills"
    out = []
    for name in sorted(os.listdir(target)) if target.is_dir() else []:
        link = target / name
        if link.is_symlink() and os.readlink(link).startswith(f"{source}/"):
            if apply:
                link.unlink()
            out.append((name, "removed" if apply else "REMOVE — each frontend holds its own copy", 1))
        else:
            out.append(
                (name, f"EXTRA — OpenCode and oh-my-pi still read it. To remove it:  rm -r '{link}'", 0)
            )
    return out


def context_providers(models: profile_module.ModelTables) -> dict[str, Any]:
    """A `provider` entry for each context limit of `models`, {provider: {"models": …}}, each
    model's `limit` with `context` and `input` the limit and `output` OUTPUT_LIMIT; {} when `models`
    holds none. A model with no `<provider>/` exits 2."""
    providers = {}
    for selector, limit in models.context_limits.items():
        provider, sep, model = selector.partition("/")
        if not (sep and provider and model):
            raise HarnessError(
                f"{models.path}: the context limit of {selector!r} names no `<provider>/<model>`"
            )
        providers.setdefault(provider, {"models": {}})["models"][model] = {
            "limit": {"context": limit, "input": limit, "output": OUTPUT_LIMIT}
        }
    return providers


# ---------------------------------------------------------------------------------------------
# The install


def destination(home: pathlib.Path | None = None) -> pathlib.Path:
    """OpenCode's configuration directory: $OPENCODE_CONFIG_DIR, else ~/.config/opencode."""
    return pathlib.Path(
        os.environ.get("OPENCODE_CONFIG_DIR") or (home or pathlib.Path.home()) / ".config" / "opencode"
    )


def literal_secret(path):
    """True when the installed opencode.jsonc holds a literal Authorization value."""
    if not path.is_file():
        return False
    text = path.read_text()
    return (
        '"Authorization"' in text
        and not re.search(r"Authorization.*\{file:", text)
        and "FILL-IN-TOKEN" not in text
    )


def drift_checks():
    """The repository's generated files against their generators: [(line, …)], each a warning,
    not a change."""
    # The permission block is generated from the settings template. The round-trip proves the
    # generator accounts for every rule; only the comparison with opencode.jsonc proves that the
    # block in the file is the block it emits today. A stale deny list is the failure this
    # arrangement exists to prevent, so report it, and do not fix it: the regenerated block
    # belongs in a reviewed commit, through `harness permissions --apply`. The path guard's deny
    # list is the `read` denies of the same block; a stale copy leaves a credential readable
    # through `bash` that the `read` tool may not read.
    warnings = []
    emitted, dropped, permissions = collect_rules()
    if "round-trip:               OK" not in report(emitted, dropped, permissions):
        warnings.append(
            (
                "the permission block does not round-trip against settings/settings.proposal.json.",
                "The block in opencode.jsonc may be stale or incomplete. Run `harness permissions`",
                "and read the dropped list.",
            )
        )
    for path, committed, generated in permission_files(emitted):
        if committed != generated:
            diff = [l for l in difflib.ndiff(committed.splitlines(), generated.splitlines()) if l[:1] in "-+"]
            warnings.append(
                (
                    f"{path.relative_to(REPO)} is not what the settings template gives today:",
                    *("  " + l for l in diff),
                    "'-' is in the committed file only, '+' is in the settings template only.",
                    "Run `harness permissions --apply`, read the diff, commit, then install.",
                )
            )
    return warnings


def interpreted(text: str) -> bytes:
    """The path list `text` with the environment's interpreter (install.python_interpreter) under
    `python`: plugins/guards.ts runs the guard with it, and refuses every call without it."""
    listed = {
        **jsonio.loads(text, where="the path list"),
        "python": str(install.python_interpreter()),
    }
    return (json.dumps(listed, indent=2, ensure_ascii=False) + "\n").encode()


# The line of plugins/env.ts that render_plugin replaces with the variables of the settings template.
ENV_LINE = "const ENV = {};"


def render_plugin(path: pathlib.Path) -> bytes:
    """The installed bytes of the plugin at `path`: env.ts with its ENV_LINE holding the variables
    of frontends.template_env, which oh-my-pi's `.env` must hold too; any other plugin as it is. An
    env.ts without ENV_LINE exits 2."""
    data = path.read_bytes()
    if path.name != "env.ts":
        return data
    text = data.decode()
    if text.count(ENV_LINE) != 1:
        raise HarnessError(f"{path}: no line {ENV_LINE!r}, which the install fills from {frontends.SETTINGS}")
    return text.replace(ENV_LINE, f"const ENV = {json.dumps(frontends.template_env())};").encode()


def with_lean_mcp(text: str, profile: profile_module.Profile) -> str:
    """`text`, the rendered opencode.jsonc, with the local `lean-lsp` MCP entry added inside `mcp`
    when `[setup]` chooses `lean` and `lean_project` is set, else `text` unchanged."""
    if "lean" not in profile.setup.components or not profile.lean_project:
        return text
    anchor = '      "enabled": true\n    }\n  },\n'
    if anchor not in text:
        raise HarnessError("opencode.jsonc: cannot locate the end of the `mcp` block for `lean-lsp`")
    entry = json.dumps(
        {
            "type": "local",
            "command": [f"{profile.home}/.local/bin/lean-lsp-mcp"],
            "environment": {"LEAN_PROJECT_PATH": profile.lean_project},
            "enabled": True,
        },
        indent=2,
    )
    indented = "\n".join("    " + line for line in entry.splitlines())
    return text.replace(
        anchor, f'      "enabled": true\n    }},\n    "lean-lsp": {indented.lstrip()}\n  }},\n', 1
    )


def with_models(text: str, models: profile_module.ModelTables) -> str:
    """`text`, the rendered opencode.jsonc, with its `model` the model of DEFAULT_TIER and its
    `small_model` the model of SMALL_TIER in `models`; exit 2 when `models` lacks either tier, or
    when the template holds either key other than once."""
    for key, tier in (("model", DEFAULT_TIER), ("small_model", SMALL_TIER)):
        if tier not in models.tiers:
            raise HarnessError(
                f"{models.path}: [models] with [opencode.models] has no {tier} model, which is "
                f"OpenCode's `{key}`"
            )
        found = list(re.finditer(rf'^  "{key}": "[^"\n]*",$', text, re.M))
        if len(found) != 1:
            raise HarnessError(f'opencode.jsonc: no single `  "{key}": "…",` line to set')
        start, end = found[0].span()
        text = f"{text[:start]}  {json.dumps(key)}: {json.dumps(models.tiers[tier])},{text[end:]}"
    return text


def plan(ctx: types.SimpleNamespace | argparse.Namespace):
    """OpenCode's part of `harness install`, as the docstring of this module says."""
    dest = destination()
    if not dest.is_dir():
        raise HarnessError(f"{dest} does not exist. Start OpenCode once, then re-run.")
    root = frontends.home_form(dest)
    models = load_models(ctx.models)
    agents = sorted(render_agents(ctx.agents, models, root))
    files, refused = [], []
    warnings: list[tuple[str, ...]] = profile_module.unused_agent_keys(models, ctx.agents, "OpenCode")

    config = dest / "opencode.jsonc"
    if literal_secret(config) and not ctx.args.force:
        refused.append(
            (
                "opencode.jsonc",
                [
                    "REFUSED — the installed file holds a literal Authorization",
                    "value, and replacing it would remove that credential. Move",
                    "the token into ~/.config/kaimon/auth-token, use",
                    '"Authorization": "Bearer {file:~/.config/kaimon/auth-token}",',
                    "then re-run; --force overwrites anyway, after a backup.",
                ],
                "opencode.jsonc not replaced: the installed file holds a literal credential",
            )
        )
    else:
        # The context limits are provider entries before those of providers.toml, which must not
        # name the same provider: the provider's entry would replace the limit's.
        limits = context_providers(models)
        path = profile_module.providers_path(ctx.args.profile)
        own = providers.opencode(providers.load(path), sys.platform)
        if clash := [json.dumps(p) for p in limits if p in own]:
            raise HarnessError(
                f"{models.path}: a context limit names the provider {', '.join(clash)}, "
                f"which {path} defines too; put the limit there, as the model's `context`"
            )
        # The rendered file names OpenCode's copies of the instructions, not Claude Code's.
        text = with_models(
            with_lean_mcp(
                profile_module.render_file(
                    SOURCE / "opencode.jsonc", profile_module.context(ctx.profile, providers=limits | own)
                ),
                ctx.profile,
            ),
            models,
        ).encode()
        # Native provider options can contain credentials. Write the config privately from the first byte.
        files.append((config, frontends.relocate(text, root), 0o600, "opencode.jsonc", True))
    # OpenCode loads the first that exists of AGENTS.md in its configuration directory and
    # ~/.claude/CLAUDE.md, so this file replaces the Claude Code one and leaves the directory-scoped
    # CLAUDE.md files alone.
    files.append(
        (
            dest / "AGENTS.md",
            (SOURCE / "OPENCODE-DELTA.md").read_bytes(),
            0o644,
            "AGENTS.md from OPENCODE-DELTA.md",
        )
    )
    # OpenCode's own copies of the Claude Code layer's rules, instructions, guard package and skills;
    # a skill with a file in skill-sections/ gets that section.
    claude = ctx.plans["claude"]
    copies = frontends.skill_sections(
        [(dst, data, None) for dst, _, data in claude.rules] + claude.shared, SKILL_SECTIONS
    )
    files += [
        (dest / dst, frontends.relocate(data, root) if dst.endswith(".md") else data, mode, dst)
        for dst, data, mode in copies
    ]

    # The token file must exist before Kaimon is enabled, or OpenCode sends an empty bearer and
    # every request is refused with 401.
    if '"enabled": true' in (SOURCE / "opencode.jsonc").read_text():
        warnings.extend(frontends.kaimon_token_warnings("opencode.jsonc"))

    files += [
        (dest / "agents" / f"{name}.md", text.encode(), None, f"agents/{name}.md") for name, text in agents
    ]
    files += [
        (dest / "plugins" / f.name, render_plugin(f), None, f"plugins/{f.name}")
        for f in sorted((SOURCE / "plugins").glob("*.ts"))
    ]
    guard_list = interpreted(profile_module.render_file(GUARD_PATHS, ctx.profile))
    files.append((dest / "plugins" / "guard-paths.json", guard_list, None, "plugins/guard-paths.json"))

    # The links that an earlier install wrote to ~/.agents/skills/ go, after every frontend's files.
    def links(apply):
        changes = 0
        for name, status, change in skill_links(pathlib.Path.home(), apply):
            print(f"{'skills/' + name:<{install.WIDTH}}  {status}")
            changes += change
        return changes

    if shutil.which("rtk") is None:
        warnings.append(
            (
                "rtk is not on the PATH. The rtk plugin then leaves every command unchanged.",
                "Install RTK, or put its directory on the PATH that OpenCode runs with.",
            )
        )
    warnings += drift_checks()

    # An installed agent, plugin or skill with no copy here is left in place, and OpenCode still
    # loads it; so is a rule, which AGENTS.md sends the model to read.
    ours = {
        "agents": {f"{name}.md" for name, _ in agents},
        "plugins": {f.name for f in (SOURCE / "plugins").glob("*.ts")},
        "rules": {dst.split("/", 1)[1] for dst, _, _ in copies if dst.startswith("rules/")},
    }
    skills = {dst.split("/")[1] for dst, _, _ in copies if dst.startswith("skills/")}
    extra = [
        f"\nEXTRA: {f} is installed and has no copy here. "
        f"{'A model can still read it' if kind == 'rules' else 'OpenCode still loads it'}.\n"
        f"       To remove it:  rm '{f}'"
        for kind, pattern in (("agents", "*.md"), ("plugins", "*.ts"), ("rules", "**/*.md"))
        for f in sorted((dest / kind).glob(pattern))
        if f.is_file() and f.relative_to(dest / kind).as_posix() not in ours[kind]
    ]
    extra += [
        f"\nEXTRA: {d} is installed and has no copy here. OpenCode still loads it.\n"
        f"       To remove it:  rm -r '{d}'"
        for d in sorted((dest / "skills").glob("*"))
        if d.is_dir() and d.name not in skills
    ]
    return frontends.Plan(files=files, warnings=warnings, extra=extra, refused=refused, after=[links])


# ---------------------------------------------------------------------------------------------
# The cases of `harness test`


def selftest():
    """The fixture agents, the permission fixtures and the skill links on a scratch home."""
    total = wrong = 0

    def check(ok, label):
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  opencode: {label}")

    # The example's council is on an agent of agents/; the fixtures' council is on `critic`.
    example = load_models(REPO / "examples" / "models.toml")
    models = dataclasses.replace(
        example,
        councils={
            "critic": (
                profile_module.Seat("critic-b", "provider-c/other-model"),
                profile_module.Seat("critic-c", "provider-b/medium-model"),
            )
        },
    )
    # The expected files are the base Julia generator's on the dummy tables, with its
    # generated-by line replaced by generated_comment() and model and effort strings quoted.
    try:
        rendered = dict(render_agents(FIXTURES / "agents", models))
    except HarnessError as e:
        rendered = {}
        check(False, f"the fixture agents render: {e}")
    expected = {p.stem: p.read_text() for p in (FIXTURES / "expected").glob("*.md")}
    check(sorted(rendered) == sorted(expected), f"the agents and the council copies: {sorted(rendered)}")
    for name in sorted(expected):
        what = {
            "bare": "the agent with no tools",
            "planner": "permissionMode: plan with Edit",
            "critic-b": "the council copy",
            "critic-c": "the council copy",
        }.get(name, "the fixture")
        check(rendered.get(name) == expected[name], f"{what} {name}.md")

    # One effort per agent, in oh-my-pi's order: a `variants` entry over a `reasoning_effort` entry
    # over the model's `model_variants` entry; a `reasoning_effort` level is reasoningEffort alone.
    for variants, reasoning, want in [
        ({}, {"judge": "max"}, ['reasoningEffort: "max"']),
        ({"judge": "low"}, {"judge": "max"}, ['variant: "low"']),
        ({}, {}, ['variant: "medium"']),
    ]:
        tables = dataclasses.replace(models, variants=variants, reasoning_effort=reasoning)
        try:
            text = dict(render_agents(FIXTURES / "agents", tables)).get("judge", "")
        except HarnessError as e:
            text = str(e)
        got = [
            line
            for line in text.split("\n---\n", 1)[0].splitlines()
            if line.startswith(("variant:", "reasoningEffort:"))
        ]
        check(got == want, f"one effort on the model with variant medium, {variants} {reasoning}: {got}")

    # Multiline and YAML-looking values must round trip as strings in the original header.
    import yaml

    path = FIXTURES / "agents" / "judge.md"
    model = 'provider/model:1 # label\nsecond "line" \U0001f9ea'
    for key, effort in (
        ("variant", "yes"),
        ("reasoningEffort", "high\r\nnext\u2028line"),
    ):
        custom = dataclasses.replace(
            models,
            model_overrides={"judge": model},
            variants={"judge": effort} if key == "variant" else {},
            reasoning_effort={"judge": effort} if key == "reasoningEffort" else {},
        )
        ((_, agent),) = port(path, custom)
        header, separator, prompt = agent.removeprefix("---\n").partition("\n---\n")
        baseline = expected["judge"].removeprefix("---\n").partition("\n---\n")[0]
        expected_header: dict[str, object] = yaml.safe_load(baseline)
        del expected_header["variant"]
        expected_header["model"] = model
        expected_header[key] = effort
        check(
            bool(separator)
            and generated_comment("judge") in prompt
            and yaml.safe_load(header) == expected_header,
            f"model and {key} are single YAML strings and preserve the rest of the header",
        )

    # The council preamble counts its seats; each expected line is written by hand.
    for seats, line in [
        (
            ["critic-b"],
            "- **Round 1 has two critics here, `1a` and `1b`**, each on a different model, and your probe "
            "directory is `round-1a/` or `round-1b/`. Judge as the text below says; the text names only "
            "two because Claude Code runs two.\n",
        ),
        (
            ["critic-b", "critic-c", "critic-d"],
            "- **Round 1 has four critics here, `1a`, `1b`, `1c` and `1d`**, each on a different model, and "
            "your probe directory is `round-1a/`, `round-1b/`, `round-1c/` or `round-1d/`. Judge as the text "
            "below says; the text names only two because Claude Code runs two.\n",
        ),
        (
            [f"critic-{c}" for c in "bcdefghi"],
            "- **Round 1 has nine critics here, `1a`, `1b`, `1c`, `1d`, `1e`, `1f`, `1g`, `1h` and `1i`**, each "
            "on a different model, and your probe directory is `round-1a/`, `round-1b/`, `round-1c/`, "
            "`round-1d/`, `round-1e/`, `round-1f/`, `round-1g/`, `round-1h/` or `round-1i/`. Judge as the "
            "text below says; the text names only two because Claude Code runs two.\n",
        ),
    ]:
        council = dataclasses.replace(
            models,
            councils={"critic": tuple(profile_module.Seat(s, "provider-c/other-model") for s in seats)},
        )
        try:
            ported = port(FIXTURES / "agents" / "critic.md", council)
        except HarnessError as e:
            ported = [("error", str(e))]
        check(
            [n for n, _ in ported] == ["critic", *seats] and all(line in t for _, t in ported),
            f"a council of {len(seats)} seat(s): {line.strip()}",
        )

    with tempfile.TemporaryDirectory() as tmp:
        clash = pathlib.Path(tmp) / "agents"
        clash.mkdir()
        for name in ("critic", "critic-b"):
            (clash / f"{name}.md").write_text((FIXTURES / "agents" / "critic.md").read_text())
        try:
            render_agents(clash, models)
            check(False, "a seat with the name of a source agent exits 2")
        except HarnessError as e:
            check(
                "councils.critic" in str(e) and str(clash / "critic-b.md") in str(e),
                f"a seat with the name of a source agent exits 2: {e}",
            )
        # A council keyed by an agent with no source would be dropped with no error.
        for key in ("nosuch",):
            orphan = dataclasses.replace(
                models, councils={key: (profile_module.Seat("seat-x", "provider-c/other-model"),)}
            )
            try:
                render_agents(FIXTURES / "agents", orphan)
                check(False, f"a council keyed by {key}, an agent with no source, exits 2")
            except HarnessError as e:
                check(
                    str(models.path) in str(e)
                    and f"councils.{key}" in str(e)
                    and str(FIXTURES / "agents") in str(e),
                    f"a council keyed by {key}, an agent with no source, exits 2: {e}",
                )

    with tempfile.TemporaryDirectory() as tmp:
        bad = pathlib.Path(tmp) / "unknown-tier.md"
        bad.write_text('---\nname: x\nmodel: nosuch\ndescription: "d"\n---\nbody\n')
        try:
            port(bad, models)
            check(False, "an unknown tier exits 2")
        except HarnessError as e:
            check(str(bad) in str(e) and "'nosuch'" in str(e), f"an unknown tier exits 2: {e}")
        path = pathlib.Path(tmp) / "models.toml"
        for case in [
            (None, "a missing models.toml"),
            ("[claude]\n[modles]\n", "an unknown top-level table", "modles"),
            ("[opencode.modles]\n", "an unknown sub-table"),
            ("[opencode\nmodels = 1\n", "a malformed models.toml"),
            ('[opencode]\nmodels = "x"\n', "a sub-table that is a string"),
            ('[opencode]\ncouncils = "x"\n', "councils that is a string"),
            ("[opencode.models.large]\nx = 1\n", "a tier that maps to a table"),
            ("[opencode.councils]\ncritic = []\n", "a council with no seat", "councils.critic"),
            (
                "[opencode.councils]\ncritic = [\n"
                + "".join(f'  {{ name = "s{i}", model = "m" }},\n' for i in range(9))
                + "]\n",
                "a council of nine seats",
                "councils.critic",
            ),
            (
                '[opencode.councils]\ncritic = [{ name = "s", model = "m" }]\n'
                'judge = [{ name = "s", model = "n" }]\n',
                "a seat name in a second council",
                "councils.critic",
                "councils.judge",
            ),
            (
                '[opencode.councils]\ncritic = [{ name = "s", model = "m" }, { name = "s", model = "n" }]\n',
                "a seat name twice in one council",
                "councils.critic",
            ),
            (
                '[opencode.councils]\ncritic = [{ name = "s", model = "m", verify = true }, '
                '{ name = "t", model = "n", verify = true }]\n',
                "two verify seats in one council",
                "councils.critic",
                "verify",
            ),
            (
                '[opencode.councils]\ncritic = [{ name = "s", model = "m", verify = "yes" }]\n',
                "a verify that is not true or false",
                "councils.critic",
                "verify",
            ),
            (
                '[opencode.councils]\ncritic = [{ name = "s", model = "m", weight = 1 }]\n',
                "a seat with another key",
                "councils.critic",
            ),
            (
                '[opencode.context_limits]\n"p/m" = "100k"\n',
                "a context limit that is a string",
                "context_limits",
            ),
            ('[opencode.context_limits]\n"p/m" = 0\n', "a context limit of zero", "context_limits"),
            ('[opencode]\nlarge = "p/m"\n', "a tier directly in [opencode]", "[opencode.models]"),
            *(
                (
                    f'[opencode.councils]\ncritic = [{{ name = {v}, model = "m" }}]\n',
                    f"a seat whose name is {label}",
                    "councils.critic",
                    "name",
                )
                for v, label in [
                    ("5", "a number"),
                    ("true", "a boolean"),
                    ('["s"]', "a list"),
                    ("{ x = 1 }", "a table"),
                ]
            ),
        ]:
            text, label, *names = case
            if text is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(text)
            try:
                load_models(path)
                check(False, f"{label} exits 2")
            except HarnessError as e:
                check(str(path) in str(e) and all(n in str(e) for n in names), f"{label} exits 2: {e}")
        path.write_text(
            "[opencode.councils]\ncritic = [\n"
            + "".join(f'  {{ name = "s{i}", model = "m" }},\n' for i in range(8))
            + "]\n"
        )
        try:
            check(len(load_models(path).councils["critic"]) == 8, "a council of eight seats loads")
        except HarnessError as e:
            check(False, f"a council of eight seats loads: {e}")
        # The shared tables hold for every frontend; a key of [opencode] or [omp] replaces one for
        # that frontend alone.
        path.write_text(
            '[models]\nlarge = "a/l"\nsmall = "a/s"\n[variants]\njudge = "high"\n'
            '[opencode.models]\nsmall = "b/s"\n[omp.variants]\njudge = "low"\n'
        )
        try:
            oc, omp = load_models(path), profile_module.model_tables(path, "omp")
            check(
                oc.tiers == {"large": "a/l", "small": "b/s"}
                and oc.variants == {"judge": "high"}
                and omp.tiers == {"large": "a/l", "small": "a/s"}
                and omp.variants == {"judge": "low"},
                "the shared tables hold for both frontends, and each frontend's key replaces the shared one for "
                "it alone",
            )
        except HarnessError as e:
            check(False, f"the shared tables with a frontend's override load: {e}")

    # The lookup order of models.toml: --models, then $RESEARCH_HARNESS_MODELS, then the profile's directory.
    saved = os.environ.pop("RESEARCH_HARNESS_MODELS", None)
    try:
        bare = argparse.Namespace(models=None, profile="/p/profile.toml")
        flag = argparse.Namespace(models="/m/flag.toml", profile="/p/profile.toml")
        order = [profile_module.models_path(bare)]
        os.environ["RESEARCH_HARNESS_MODELS"] = "/m/env.toml"
        order += [profile_module.models_path(bare), profile_module.models_path(flag)]
    finally:
        os.environ.pop("RESEARCH_HARNESS_MODELS", None)
        if saved is not None:
            os.environ["RESEARCH_HARNESS_MODELS"] = saved
    check(
        order == [pathlib.Path(p) for p in ("/p/models.toml", "/m/env.toml", "/m/flag.toml")],
        f"the models.toml lookup order: {order}",
    )

    emitted, dropped, permissions = collect_rules(FIXTURES / "settings.json")
    check(render_block(emitted) == (FIXTURES / "permission-block.txt").read_text(), "the permission block")
    check(guard(emitted) == (FIXTURES / "guard-paths.json").read_text(), "the guard list")
    check(report(emitted, dropped, permissions) == (FIXTURES / "report.txt").read_text(), "the report")
    # OpenCode takes the last rule that matches: each `edit` path that the settings template denies
    # stays a deny, with no OpenCode-only rule of the same path after it (K10).
    edit = collect_rules()[0]["edit"]
    undone = sorted(
        {
            p
            for i, (p, a) in enumerate(edit)
            if a == "deny" and any(q == p and b != "deny" for q, b in edit[i + 1 :])
        }
    )
    check(
        not undone and ("{home}/.claude/rules/**", "deny") in edit,
        f"each edit path that the settings template denies is a deny under OpenCode: {undone}",
    )
    # The committed permission files against their generator: a change of the settings template
    # that `harness permissions --apply` has not carried into them fails here, and so in CI.
    stale = [
        str(path.relative_to(REPO))
        for path, committed, generated in permission_files(collect_rules()[0])
        if committed != generated
    ]
    check(not stale, f"the committed permission files are what the settings template gives: {stale}")

    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        skills, target = home / ".claude" / "skills", home / ".agents" / "skills"
        check(
            skill_links(home, False) == [] and not (home / ".agents").exists(),
            "skill links: nothing to remove with no ~/.agents/skills, and nothing made",
        )
        target.mkdir(parents=True)
        (target / "own").symlink_to(skills / "own")
        (target / "elsewhere").symlink_to(home / "elsewhere")
        (target / "dir").mkdir()
        dry = [(n, s.split(" ")[0], c) for n, s, c in skill_links(home, False)]
        check(
            dry == [("dir", "EXTRA", 0), ("elsewhere", "EXTRA", 0), ("own", "REMOVE", 1)]
            and (target / "own").is_symlink(),
            f"skill links, dry run: an own link to remove, a foreign link and a directory left: {dry}",
        )
        applied = [(n, s.split(" ")[0], c) for n, s, c in skill_links(home, True)]
        check(
            applied == [("dir", "EXTRA", 0), ("elsewhere", "EXTRA", 0), ("own", "removed", 1)]
            and sorted(p.name for p in target.iterdir()) == ["dir", "elsewhere"],
            f"skill links, --apply removes the own link only: {applied}",
        )

    # The context limits: one provider entry per provider.
    limits = dataclasses.replace(models, context_limits={"p/a": 100, "p/b": 200, "q/c": 300})
    check(
        context_providers(limits)
        == {
            "p": {
                "models": {
                    "a": {"limit": {"context": 100, "input": 100, "output": 32000}},
                    "b": {"limit": {"context": 200, "input": 200, "output": 32000}},
                }
            },
            "q": {"models": {"c": {"limit": {"context": 300, "input": 300, "output": 32000}}}},
        }
        and context_providers(dataclasses.replace(models, context_limits={})) == {},
        "the context limits as provider entries",
    )
    try:
        context_providers(dataclasses.replace(models, context_limits={"bare": 100}))
        check(False, "a context limit of a model with no provider exits 2")
    except HarnessError as e:
        check("'bare'" in str(e), f"a context limit of a model with no provider exits 2: {e}")

    # The providers of providers.toml become the entries of the `provider` object of the rendered
    # opencode.jsonc after the context limits; a quoted model id keeps its `/` and `:`.
    dummy = profile_module.load(profile_module.DUMMY)
    own = providers.opencode(
        tomllib.loads(
            '[local]\napi = "openai-compatible"\nurl = "http://127.0.0.1:8080/v1"\n'
            '[local.models."org/model:7b"]\nname = "M"\ncontext = 1000\noutput = 100\n'
        ),
        "darwin",
    )
    entries = context_providers(limits) | own
    text = profile_module.render_file(
        SOURCE / "opencode.jsonc", profile_module.context(dummy, providers=entries)
    )
    try:
        config: dict[str, Any] = jsonio.loads(re.sub(r"(?m)^\s*//.*$", "", text), where="opencode.jsonc")
        provider = config["provider"]
    except HarnessError as e:
        provider = f"no JSON: {e}"
    check(
        isinstance(provider, dict)
        and provider == entries
        and list(provider) == ["p", "q", "local"]
        and provider["local"]["models"]
        == {"org/model:7b": {"name": "M", "limit": {"context": 1000, "output": 100}}},
        f"the providers render after the context limits, a quoted model id intact: {provider}",
    )

    # The session's `model` is the medium model and `small_model` the small model of models.toml,
    # [opencode.models] over [models], as oh-my-pi's default model is the medium one.
    with tempfile.TemporaryDirectory() as tmp:
        tiered = pathlib.Path(tmp) / "models.toml"
        tiered.write_text(
            '[models]\nlarge = "a/l"\nmedium = "a/m"\nsmall = "a/s"\n[opencode.models]\nmedium = "b/m:1"\n'
        )
        try:
            set_text = with_models(text, load_models(tiered))
            set_config: dict[str, Any] = jsonio.loads(
                re.sub(r"(?m)^\s*//.*$", "", set_text), where="opencode.jsonc"
            )
            chosen = (set_config["model"], set_config["small_model"])
        except HarnessError as e:
            chosen = f"no JSON: {e}"
        check(
            chosen == ("b/m:1", "a/s"),
            f"model is the medium model, [opencode.models] over [models], small_model the small one: {chosen}",
        )
        tiered.write_text('[models]\nlarge = "a/l"\nmedium = "a/m"\n')
        try:
            with_models(text, load_models(tiered))
            check(False, "a models.toml with no small model exits 2")
        except HarnessError as e:
            check(
                "no small model" in str(e) and "small_model" in str(e),
                f"a models.toml with no small model exits 2: {e}",
            )
        try:
            with_models(text.replace('  "model": ', '  "model": "x",\n  "model": ', 1), load_models(tiered))
            check(False, "a template with two model lines exits 2")
        except HarnessError as e:
            check('"model"' in str(e), f"a template with two model lines exits 2: {e}")

    # A context limit on a provider that providers.toml defines too exits 2 before anything renders.
    with tempfile.TemporaryDirectory() as tmp:
        clashing = pathlib.Path(tmp) / "models.toml"
        clashing.write_text(
            (REPO / "examples" / "models.toml")
            .read_text()
            .replace(
                '"provider-b/small-model" = 100000',
                '"provider-b/small-model" = 100000\n"local/example-model" = 1000',
            )
        )
        ctx = argparse.Namespace(
            args=argparse.Namespace(profile=str(profile_module.DUMMY), force=False),
            profile=dummy,
            models=clashing,
            agents=sources.AGENTS,
            plans={},
        )
        try:
            with mock.patch.dict(os.environ, OPENCODE_CONFIG_DIR=tmp):
                plan(ctx)
            check(False, "a context limit on a provider of providers.toml exits 2")
        except HarnessError as e:
            check(
                str(clashing) in str(e)
                and '"local"' in str(e)
                and "providers.toml" in str(e)
                and "put the limit there" in str(e),
                f"a context limit on a provider of providers.toml exits 2: {e}",
            )

    # A verify seat says so in its description; the other seats do not.
    verify = dataclasses.replace(
        models,
        councils={
            "critic": (
                profile_module.Seat("critic-b", "provider-c/other-model", verify=True),
                profile_module.Seat("critic-c", "provider-b/medium-model"),
            )
        },
    )
    ported = dict(port(FIXTURES / "agents" / "critic.md", verify))
    check(
        "It also judges each verify round, alone." in ported["critic-b"]
        and "verify round, alone" not in ported["critic-c"]
        and ported["critic-c"] == expected.get("critic-c"),
        "the verify seat's description names the verify round, and only its own",
    )

    # A text names OpenCode's copies, not Claude Code's.
    check(
        frontends.relocate(
            b"see ~/.claude/rules/x.md, ~/.claude/skills/s/e.md, ~/.claude/RTK.md and ~/.claude/CLAUDE.md",
            "~/.config/opencode",
        )
        == b"see ~/.config/opencode/rules/x.md, ~/.config/opencode/skills/s/e.md, ~/.config/opencode/RTK.md and "
        b"~/.claude/CLAUDE.md",
        "relocate rewrites the shared paths and leaves the others",
    )

    # The Kaimon entry has oh-my-pi's request timeout: Kaimon answers a slow eval within it.
    try:
        rendered_config = jsonio.loads(
            re.sub(
                r"(?m)^\s*//.*$",
                "",
                profile_module.render_file(
                    SOURCE / "opencode.jsonc", profile_module.context(dummy, providers={})
                ),
            ),
            where="opencode.jsonc",
        )
        timeout = cast("dict[str, Any]", rendered_config["mcp"])["kaimon"].get("timeout")
    except (HarnessError, KeyError) as e:
        timeout = f"no Kaimon entry: {e}"
    check(
        timeout == frontends.adapter("omp").KAIMON_TIMEOUT_MS,
        f"the Kaimon entry's timeout is oh-my-pi's, "
        f"{frontends.adapter('omp').KAIMON_TIMEOUT_MS} ms: {timeout}",
    )

    # The deltas of OpenCode and oh-my-pi state the same topics where both frontends share them.
    deltas = {
        p.name: p.read_text()
        for p in (SOURCE / "OPENCODE-DELTA.md", REPO / "adapters" / "omp" / "OMP-DELTA.md")
    }
    topics = [
        "## The sandbox is `agentbox`'s",
        "## Skills",
        "## This is the one `AGENTS.md`",
        "`julia-test-runner`",
    ]
    check(
        all(t in text for t in topics for text in deltas.values()),
        f"both deltas hold {topics}: "
        f"{[(n, t) for n, text in deltas.items() for t in topics if t not in text]}",
    )

    # OPENCODE-DELTA.md loads into every session: it holds at most frontends.DELTA_BUDGET bytes,
    # the budget of oh-my-pi's and Antigravity's delta too. A file of exactly the budget passes,
    # and one of a byte more fails.
    budget = frontends.DELTA_BUDGET
    ok, label = frontends.delta_budget(SOURCE / "OPENCODE-DELTA.md")
    check(ok, label)
    with tempfile.TemporaryDirectory() as tmp:
        for size in (budget, budget + 1):
            path = pathlib.Path(tmp) / "OPENCODE-DELTA.md"
            path.write_bytes(b"x" * size)
            ok, label = frontends.delta_budget(path)
            check(
                ok == (size == budget) and f"{size:,} bytes" in label and f"{budget:,}" in label,
                f"a delta of {size:,} bytes {'passes' if size == budget else 'fails'}: {label}",
            )

    # OpenCode and oh-my-pi write the agent section by one rule: an agent with no mechanism gets
    # none, the sandbox line goes to an agent with a shell only, and a council's rule is the same.
    omp = frontends.adapter("omp")
    sections = {
        label: (preamble("x", meta, "", council), omp.under_omp(meta, "", seats))
        for label, meta, council, seats in [
            ("read", {"tools": ["read"]}, models, 0),
            ("shell", {"tools": ["read", "shell"]}, models, 0),
            (
                "council",
                {"tools": ["read"]},
                dataclasses.replace(models, councils={"x": models.councils["critic"]}),
                2,
            ),
        ]
    }
    sandbox = "Claude Code's sandbox does not hold this session"
    rule = frontends.council_rule(2)
    check(
        sections["read"] == ("", "")
        and all(sandbox in s for s in sections["shell"])
        and all(sandbox not in s for s in sections["council"])
        and all(f"- {rule}\n" in s for s in sections["council"])
        and sections["shell"][0].startswith("## Under OpenCode\n")
        and sections["shell"][1].startswith("## Under oh-my-pi\n"),
        f"OpenCode and oh-my-pi give a read-only agent no section, the sandbox line to a shell agent only, "
        f"and a council the same rule: {sections}",
    )

    # An env.ts without the line that the install fills exits 2, naming it; another plugin is copied
    # as it is.
    with tempfile.TemporaryDirectory() as tmp:
        fixed = pathlib.Path(tmp) / "env.ts"
        fixed.write_text("const ENV = {A: '1'};\n")
        other = pathlib.Path(tmp) / "rtk.ts"
        other.write_text(ENV_LINE + "\n")
        try:
            got = render_plugin(fixed).decode()
        except HarnessError as e:
            got = str(e)
        check(
            str(fixed) in got and ENV_LINE in got and render_plugin(other) == other.read_bytes(),
            f"an env.ts without {ENV_LINE!r} exits 2, and another plugin is copied as it is: {got}",
        )

    # A section goes after the closing `---` of the skill's frontmatter; a SKILL.md without a
    # frontmatter that opens and closes has no place for it.
    with tempfile.TemporaryDirectory() as tmp:
        (pathlib.Path(tmp) / "s.md").write_bytes(b"## Under OpenCode\n")
        for data, want in (
            (b"---\nname: s\n---\n\n# S\n", b"---\nname: s\n---\n\n## Under OpenCode\n\n# S\n"),
            (b"# S\n---\nname: s\n---\n", None),
            (b"---\nname: s\n\n# S\n", None),
        ):
            try:
                got = frontends.skill_sections([("skills/s/SKILL.md", data, 0o644)], pathlib.Path(tmp))
            except HarnessError as e:
                got = str(e)
            check(
                got == [("skills/s/SKILL.md", want, 0o644)]
                if want is not None
                else isinstance(got, str) and "no frontmatter" in got,
                f"a section in {data!r}: {got!r}",
            )

    with tempfile.TemporaryDirectory() as tmp:
        install_cases(check, pathlib.Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        key_platform_cases(cast("Callable[[object, str], None]", check), pathlib.Path(tmp))
    return total, wrong


def key_platform_cases(check: Callable[[object, str], None], tmp: pathlib.Path) -> None:
    """`plan` with the dummy profile, the configuration directory `tmp`/opencode, and beside the
    profile path `tmp`/profile.toml a providers.toml whose provider `g` has a `{file:}` key: under
    `sys.platform` patched to linux the rendered `options.apiKey` of `g` is its variable, and under
    darwin its file."""
    (tmp / "opencode").mkdir()
    (tmp / "providers.toml").write_text(
        '[g]\napi = "openai-compatible"\nurl = "https://h.example.org/v1"\nkey = "{file:~/k/g-key}"\n'
    )
    ctx = argparse.Namespace(
        args=argparse.Namespace(profile=str(tmp / "profile.toml"), force=False),
        profile=profile_module.load(profile_module.DUMMY),
        models=REPO / "examples" / "models.toml",
        agents=sources.AGENTS,
        # A skill-sections/ file needs its skill among the shared files.
        plans={
            "claude": types.SimpleNamespace(
                rules=[], shared=[("skills/build-part/SKILL.md", b"---\nname: build-part\n---\n", 0o644)]
            )
        },
    )
    for platform, want in (("linux", "{env:AGENTBOX_KEY_G_KEY}"), ("darwin", "{file:~/k/g-key}")):
        try:
            with (
                mock.patch("sys.platform", platform),
                mock.patch.dict(os.environ, OPENCODE_CONFIG_DIR=str(tmp / "opencode")),
            ):
                files = cast("list[tuple[pathlib.Path, bytes, int | None, str, bool]]", plan(ctx).files)
            data = next(data for _, data, _, label, *_ in files if label == "opencode.jsonc")
            config: dict[str, Any] = jsonio.loads(
                re.sub(r"(?m)^\s*//.*$", "", data.decode()), where="opencode.jsonc"
            )
            got: object = config["provider"]["g"]["options"]["apiKey"]
        except HarnessError as e:
            got = f"exit 2: {e}"
        check(got == want, f"plan on {platform} renders the file key of providers.toml as {want}: {got}")


def install_cases(check, tmp):
    """OpenCode's part of `harness install`, on scratch HOMEs below `tmp`: a token that cannot be
    checked is a warning, and the dry run goes on to its count line; a token file that does not
    exist, or a directory in its place, is missing. The agents and AGENTS.md."""
    from harness.install_cases import Scratch, scratch_profile

    # A token that the sandbox denies: `stat` raises for that path only.
    home = tmp / "home"
    (home / ".claude" / "skills").mkdir(parents=True)
    token = home / ".config" / "kaimon" / "auth-token"
    path_stat = pathlib.Path.stat

    def denied(self, **kwargs):
        if self == token:
            raise PermissionError(1, "Operation not permitted", str(self))
        return path_stat(self, **kwargs)

    empty = tmp / "tree"
    empty.mkdir()
    dummy = scratch_profile(tmp / "profile.toml", empty)

    def dry_run(patch: contextlib.AbstractContextManager[object] | None = None) -> tuple[str, str]:
        out = io.StringIO()
        args = argparse.Namespace(
            profile=str(dummy), models=str(REPO / "examples" / "models.toml"), apply=False, force=False
        )
        try:
            with (
                mock.patch.dict(
                    os.environ,
                    HOME=str(home),
                    OPENCODE_CONFIG_DIR=str(tmp),
                    PI_CODING_AGENT_DIR=str(tmp / "omp"),
                ),
                contextlib.nullcontext() if patch is None else patch,
                contextlib.redirect_stdout(out),
            ):
                install.cmd_install(args)
        except (
            HarnessError,
            OSError,
            ValueError,
            LookupError,
            TypeError,
            AttributeError,
        ) as e:  # the case reports a crash as BAD instead of stopping `harness test`
            out.write(f"\nraised {type(e).__name__}: {e}")
        text = out.getvalue()
        return text, (text.strip().splitlines() or ["no output"])[-1]

    text, last = dry_run(mock.patch.object(pathlib.Path, "stat", denied))
    check(
        f"WARNING: {token}" in text
        and "Operation not permitted" in text
        and re.search(r"^\d+ change\(s\) to make\.$", text, re.M) is not None,
        "a token that cannot be checked is a warning, and the run reaches its count line: " + last,
    )
    text, last = dry_run()
    check(
        "auth-token does not exist" in text and "cannot be checked" not in text,
        "a token file that does not exist is missing, not unchecked: " + last,
    )
    token.mkdir(parents=True)
    text, last = dry_run()
    check("auth-token does not exist" in text, "a directory at the token path is missing: " + last)

    # A section file of OpenCode or oh-my-pi whose skill the install does not copy stops the install
    # with exit 2, naming the file. The run has the HOME, the destinations and the profile of
    # `dry_run`, whose `[setup]` chooses both frontends.
    scratch = cast("pathlib.Path", tmp)
    for frontend in (NAME, "omp"):
        sections = scratch / f"skill-sections-{frontend}"
        sections.mkdir()
        orphan = sections / "no-such-skill.md"
        orphan.write_text("## Under the frontend\n\nA rule.\n")
        err = io.StringIO()
        with (
            mock.patch.dict(
                os.environ,
                HOME=str(scratch / "home"),
                OPENCODE_CONFIG_DIR=str(scratch),
                PI_CODING_AGENT_DIR=str(scratch / "omp"),
            ),
            mock.patch.object(frontends.adapter(frontend), "SKILL_SECTIONS", sections),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(err),
        ):
            main = cast("Callable[[list[str]], int]", cli.main)
            code = main(
                [
                    "--profile",
                    str(scratch / "profile.toml"),
                    "--models",
                    str(REPO / "examples" / "models.toml"),
                    "install",
                ]
            )
        check(
            code == 2 and str(orphan) in err.getvalue(),
            f"a section file of {frontend} whose skill the install does not copy exits 2, naming the file: "
            f"{code}, {err.getvalue().strip()!r}",
        )
    token.rmdir()
    token.write_text("token\n")
    text, last = dry_run()
    # The diff of the Claude Code settings names the token path in a deny rule, so the warnings are
    # looked for by their own text.
    check(
        "auth-token does not exist" not in text
        and f"{token} cannot be checked" not in text
        and re.search(r"^\d+ change\(s\) to make\.$", text, re.M) is not None,
        "a regular file at the token path is neither missing nor unchecked: " + last,
    )

    # The rtk plugin finds `rtk` on the PATH, and so does the install: an `rtk` only in a fixture
    # directory on the PATH is found, and a PATH with none gives the warning. The exit status comes
    # from the count of changes alone, so the same count line in both runs is the same status.
    # The PATH keeps this one's directories, less each one that holds an `rtk`.
    fixture_bin = tmp / "rtk-bin"
    fixture_bin.mkdir()
    (fixture_bin / "rtk").write_text("#!/bin/sh\nexit 1\n")
    (fixture_bin / "rtk").chmod(0o755)
    rest = [
        d
        for d in os.environ.get("PATH", "").split(os.pathsep)
        if d and not os.access(os.path.join(d, "rtk"), os.X_OK)
    ]
    counts = []
    for label, path, warned in [
        ("an rtk only in a fixture directory on the PATH", [str(fixture_bin)] + rest, False),
        ("no rtk on the PATH", rest, True),
    ]:
        text, last = dry_run(mock.patch.dict(os.environ, PATH=os.pathsep.join(path)))
        counts.append(re.findall(r"^\d+ change\(s\) to make\.$", text, re.M))
        check(
            ("WARNING: rtk is not on the PATH" in text) == warned and len(counts[-1]) == 1,
            f"{label}: the warning {'is' if warned else 'is not'} given, and the run reaches its count line: "
            + last,
        )
    check(
        counts[0] == counts[1],
        f"the rtk warning leaves the count line, and so the exit status, as it is: {counts}",
    )

    scratch = Scratch(check, tmp / "scratch")
    fresh, run, case, tail, mode = scratch.fresh, scratch.run, scratch.case, scratch.tail, scratch.mode

    # The OpenCode agents render from agents/, not from the installed ~/.claude/agents/.
    base, claude, tree = fresh()
    (claude / "agents").mkdir()
    (claude / "agents" / "decoy.md").write_bytes((FIXTURES / "agents" / "bare.md").read_bytes())
    stems = sorted(p.stem for p in (REPO / "agents").glob("*.md"))
    code, text = run(base)
    case(
        lambda: (
            code == 1
            and len(stems) == 24
            and all(re.search(rf"^agents/{re.escape(s)}\.md\s+INSTALL$", text, re.M) for s in stems)
            and not re.search(r"^agents/decoy\.md\s", text, re.M)
        ),
        f"the OpenCode agents render from the {len(stems)} agents of agents/, not from ~/.claude/agents/: "
        f"{code}, {tail(text)}",
    )
    # A key of the model tables that names no agent and no seat, `judge` of examples/models.toml, is a
    # warning of OpenCode's plan (profile.unused_agent_keys).
    case(
        lambda: "[variants] 'judge' names no agent and no council seat, so OpenCode's install" in text,
        f"a [variants] key that names no agent is a warning of the dry run: {tail(text)}",
    )

    # OpenCode's global instruction file is OPENCODE-DELTA.md, installed as AGENTS.md in its
    # configuration directory, where it takes the place of ~/.claude/CLAUDE.md; `instructions`
    # lists RTK.md, the core and the tree instructions, and not the delta.
    delta = (REPO / "adapters" / "opencode" / "OPENCODE-DELTA.md").read_bytes()
    line = re.compile(r"^AGENTS\.md from OPENCODE-DELTA\.md\s+(\S+)", re.M)
    base, claude, tree = fresh()
    provider_path = base / "providers.toml"
    provider_path.write_text(
        provider_path.read_text() + '\n[example-cloud.opencode.options]\napiKey = "test-only-native-key"\n'
    )
    code, text = run(base)
    applied, text2 = run(base, "--apply")
    again, text3 = run(base)
    installed = base / "opencode" / "AGENTS.md"
    # The cases below read the files that this install writes: a failed one leaves them unwritten.
    if applied != 0:
        check(
            False,
            f"the setup install --apply of the OpenCode install cases exits {applied}: {tail(text2)!r}; "
            f"the cases after it do not run",
        )
        return

    config_path = base / "opencode" / "opencode.jsonc"
    config_bytes = config_path.read_bytes()
    case(
        lambda: b'"apiKey": "test-only-native-key"' in config_bytes and mode(config_path) == 0o600,
        "a newly installed opencode.jsonc preserves the native provider key and has mode 0600",
    )
    config_path.chmod(0o644)
    repaired, repair_text = run(base, "--apply")
    case(
        lambda: (
            repaired == 0
            and re.search(r"^opencode\.jsonc\s+MODE 0644 -> 0600$", repair_text, re.M) is not None
            and mode(config_path) == 0o600
            and config_path.read_bytes() == config_bytes
        ),
        "install repairs an existing opencode.jsonc at mode 0644 even when its bytes already match",
    )

    def instructions():
        jsonc = (base / "opencode" / "opencode.jsonc").read_text()
        return re.findall(r'"([^"]*)"', re.findall(r'"instructions":\s*\[(.*?)\]', jsonc, re.S)[0])

    case(
        lambda: (
            code == 1
            and applied == 0
            and again == 0
            and [m.group(1) for m in line.finditer(text)] == ["INSTALL"]
            and [m.group(1) for m in line.finditer(text3)] == ["already"]
            and installed.read_bytes() == delta
            and mode(installed) == 0o644
        ),
        f"OPENCODE-DELTA.md installs as AGENTS.md in OpenCode's configuration directory: {code}, {applied}, "
        f"{again}, {line.findall(text)}, {tail(text2)}",
    )
    shared = ("RTK.md", "instructions/core.md", "instructions/research-tree.md")
    own = [f"{base}/opencode/{p}" for p in shared]
    # A copy exists where the Claude Code layer installed the file; a scratch tree has no tree
    # instructions.
    copied = [(base / "opencode" / p).is_file() == (claude / p).is_file() for p in shared]
    case(
        lambda: instructions() == own and all(copied) and (claude / "RTK.md").is_file(),
        f"the rendered opencode.jsonc lists exactly OpenCode's own copies of RTK.md, the core and the tree "
        f"instructions, each installed where Claude Code's is: {instructions()}, {copied}",
    )
    # The plugin runs the guard package from OpenCode's own copy, with the interpreter of its list.
    package = sorted(
        p.relative_to(claude).as_posix() for p in (claude / "hooks" / "guard").rglob("*") if p.is_file()
    )
    hooks = sorted(
        p.relative_to(base / "opencode").as_posix() for p in (base / "opencode" / "hooks").rglob("*")
    )
    listed = jsonio.load(base / "opencode" / "plugins" / "guard-paths.json")
    case(
        lambda: (
            "hooks/guard/cli.py" in package
            and "hooks/guard/frontends/opencode.py" in package
            and [h for h in hooks if (base / "opencode" / h).is_file()] == package
            and all((base / "opencode" / p).read_bytes() == (claude / p).read_bytes() for p in package)
            and all(mode(base / "opencode" / p) == mode(claude / p) for p in package)
            and listed.get("python") == str(base / "python" / "bin" / "python")
        ),
        "hooks/ holds a copy of each file of the Claude Code layer's guard package, with its mode, and no "
        "other file, and guard-paths.json names the environment's interpreter: "
        f"{hooks}, {listed.get('python')}",
    )
    # A builder spawns the verifier or a reader, so sub-agents nest two levels deep.
    depth = re.findall(
        r'"experimental":\s*\{\s*"subagent_depth":\s*(\d+)\s*\}',
        (base / "opencode" / "opencode.jsonc").read_text(),
    )
    case(
        lambda: depth == ["2"],
        f"the rendered opencode.jsonc sets experimental.subagent_depth to 2, once: {depth}",
    )

    # OpenCode's copy of skills/build-part/SKILL.md is Claude Code's copy with skill-sections/build-part.md
    # between its frontmatter and its body, each with OpenCode's paths. Every other file of skills/ is
    # Claude Code's copy with OpenCode's paths, and Claude Code's and oh-my-pi's copies hold no
    # `Under OpenCode` section.
    def relocated(data: bytes) -> bytes:
        return frontends.relocate(data, str(base / "opencode"))

    skill = (claude / "skills" / "build-part" / "SKILL.md").read_bytes()
    end = skill.index(b"\n---\n", 3) + len(b"\n---\n")
    section = (SOURCE / "skill-sections" / "build-part.md").read_bytes()
    planned = (base / "opencode" / "skills" / "build-part" / "SKILL.md").read_bytes()
    case(
        lambda: (
            section.startswith(b"## Under OpenCode\n")
            and planned == relocated(skill[:end]) + b"\n" + relocated(section) + relocated(skill[end:])
            and planned.count(b"\n## Under OpenCode\n") == 1
        ),
        "OpenCode's skills/build-part/SKILL.md holds one section `## Under OpenCode`, from "
        "skill-sections/build-part.md, between Claude Code's frontmatter and its body: "
        f"{planned[: end + 40]!r}",
    )
    files = sorted(p.relative_to(claude).as_posix() for p in (claude / "skills").rglob("*") if p.is_file())
    own = sorted(
        p.relative_to(base / "opencode").as_posix()
        for p in (base / "opencode" / "skills").rglob("*")
        if p.is_file()
    )
    others = [f for f in files if f != "skills/build-part/SKILL.md"]
    case(
        lambda: (
            own == files
            and len(others) > 1
            and all(
                (base / "opencode" / f).read_bytes()
                == (relocated if f.endswith(".md") else bytes)((claude / f).read_bytes())
                for f in others
            )
        ),
        "every other file of OpenCode's skills/ is Claude Code's copy with OpenCode's paths: "
        f"{len(others)} files",
    )
    # The scratch HOME has no ~/.gemini/, so Antigravity installs no copy.
    copies = [
        claude / "skills" / "build-part" / "SKILL.md",
        base / "omp" / "skills" / "build-part" / "SKILL.md",
    ]
    case(
        lambda: all(p.is_file() and b"## Under OpenCode" not in p.read_bytes() for p in copies),
        "the copies of Claude Code and oh-my-pi of skills/build-part/SKILL.md "
        "hold no `Under OpenCode` section: "
        f"{[p.relative_to(base).as_posix() for p in copies]}",
    )
    # The installed env.ts holds the variables of the settings template's `env`, less Claude Code's
    # own, which oh-my-pi's `.env` needs too; its source holds none.
    env_ts = (base / "opencode" / "plugins" / "env.ts").read_text()
    template = cast("dict[str, str]", jsonio.load(SETTINGS)["env"])
    want = {k: v for k, v in template.items() if not k.startswith("CLAUDE_CODE_")}
    case(
        lambda: (
            f"const ENV = {json.dumps(want)};" in env_ts
            and ENV_LINE not in env_ts
            and {"JULIA_PKG_USE_CLI_GIT", "JULIA_NUM_THREADS", "OPENBLAS_NUM_THREADS"} <= set(want)
            and (SOURCE / "plugins" / "env.ts").read_text().count(ENV_LINE) == 1
            and "JULIA" not in (SOURCE / "plugins" / "env.ts").read_text()
        ),
        f"the installed plugins/env.ts sets the template's variables, less CLAUDE_CODE_*, and its source "
        f"names none: {want}",
    )
    # An installed rule with no copy here is EXTRA, with its removal, and stays, as an agent, a
    # plugin or a skill is; a rule the install writes and a file of another suffix are not.
    stale_rules = [base / "opencode" / "rules" / "old.md", base / "opencode" / "rules" / "sub" / "deep.md"]
    strays = [base / "opencode" / "rules" / "notes.txt"]
    for p in (*stale_rules, *strays):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("stale\n")
    code, text = run(base)
    written = sorted((base / "opencode" / "rules").glob("*.md"))
    case(
        lambda: (
            code == 0
            and all(f"EXTRA: {p} " in text and f"rm '{p}'" in text and p.is_file() for p in stale_rules)
            and len(written) > len(stale_rules)
            and not any(f"EXTRA: {p} " in text for p in written if p not in stale_rules)
            and not any(f"EXTRA: {p} " in text for p in strays)
        ),
        f"an installed OpenCode rule with no copy here is EXTRA, with its removal, and the installed "
        f"rules and a file of another suffix are not: {code}, "
        f"{[line for line in text.splitlines() if 'EXTRA' in line]}",
    )
    for p in (*stale_rules, *strays):
        p.unlink()
    (base / "opencode" / "rules" / "sub").rmdir()
    # A hand-made AGENTS.md that differs from the source is replaced, not merged.
    installed.write_text("mine\n")
    code, text = run(base)
    applied, text2 = run(base, "--apply")
    case(
        lambda: (
            code == 1
            and applied == 0
            and [m.group(1) for m in line.finditer(text)] == ["REPLACE"]
            and installed.read_bytes() == delta
        ),
        f"a hand-made AGENTS.md that differs from the source is REPLACE: {code}, {applied}, {line.findall(text)}",
    )
    # The same bytes at mode 0600 are a mode change to 0644, so the install sets the mode itself.
    installed.chmod(0o600)  # not private: a mode that the install sets back to 0644
    code, text = run(base)
    # with_lean_mcp adds lean-lsp as a local MCP server when lean_project is set, and keeps valid JSONC.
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
    base_oc = profile_module.render_file(
        SOURCE / "opencode.jsonc", profile_module.context(lean_prof, providers={})
    )
    with_lean_oc = with_lean_mcp(base_oc, lean_prof)
    parsed_oc = cast(
        "dict[str, Any]", jsonio.loads(re.sub(r"(?m)^\s*//.*$", "", with_lean_oc), where="opencode.jsonc")
    )
    case(
        lambda: (
            parsed_oc["mcp"]["lean-lsp"]
            == {
                "type": "local",
                "command": ["/h/.local/bin/lean-lsp-mcp"],
                "environment": {"LEAN_PROJECT_PATH": "/h/Research/ExampleFormal"},
                "enabled": True,
            }
            and with_lean_mcp(base_oc, dataclasses.replace(lean_prof, lean_project="")) == base_oc
        ),
        "with_lean_mcp adds local lean-lsp entry when lean_project is set and leaves text "
        "unchanged without it",
    )
    applied, text2 = run(base, "--apply")
    case(
        lambda: (
            code == 1
            and applied == 0
            and re.search(r"^AGENTS\.md from OPENCODE-DELTA\.md\s+MODE 0600 -> 0644$", text, re.M) is not None
            and mode(installed) == 0o644
        ),
        f"an AGENTS.md with the source's bytes at mode 0600 is MODE 0600 -> 0644: {code}, {applied}, {tail(text)}",
    )
    # The installed `model` and `small_model` are the medium and the small model of the model
    # tables, which [opencode.models] sets here to models that the template does not hold.
    tiered = cast("pathlib.Path", tmp) / "tiered-models.toml"
    tiered.write_text(
        (REPO / "examples" / "models.toml").read_text()
        + '\n[opencode.models]\nmedium = "provider-e/medium-model"\nsmall = "provider-e/small-model"\n'
    )
    applied, text2 = run(base, "--apply", models=tiered)

    def installed_models() -> tuple[object, object]:
        jsonc = re.sub(r"(?m)^\s*//.*$", "", (base / "opencode" / "opencode.jsonc").read_text())
        config = cast("dict[str, object]", jsonio.loads(jsonc, where="opencode.jsonc"))
        return config["model"], config["small_model"]

    case(
        lambda: applied == 0 and installed_models() == ("provider-e/medium-model", "provider-e/small-model"),
        f"the installed model and small_model are the medium and the small model of [opencode.models]: "
        f"{applied}, {tail(text2)}",
    )


def register(sub):
    p = changing(
        sub.add_parser(
            "permissions",
            help="regenerate the OpenCode permission block and guard list",
            description="Regenerate the permission block of adapters/opencode/opencode.jsonc "
            "and settings/guard-paths.json in this repository from "
            "the `deny` and `ask` rules of the settings template. Without --apply it "
            "prints the report and the diff, and exits 1 when a file would change; "
            "--apply writes the files.",
        )
    )
    p.set_defaults(run=cmd_permissions)
