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
import difflib
import json
import os
import pathlib
import re
import shutil
import sys
import types
from typing import Any, cast

from harness import REPO, HarnessError, changing, frontends, frontmatter, install, jsonio, outcome, providers
from harness import profile as profile_module

NAME = "opencode"
TEMPLATES = ["adapters/opencode/opencode.jsonc", "settings/guard-paths.json"]

SOURCE = REPO / "adapters" / "opencode"
SETTINGS = REPO / "settings" / "settings.proposal.json"
# The deny list of the guard's path check, which the adapters of oh-my-pi and Antigravity read too.
GUARD_PATHS = REPO / "settings" / "guard-paths.json"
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
