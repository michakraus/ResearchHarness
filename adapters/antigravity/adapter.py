"""The adapter of Antigravity: its permission layer, the guard hook, the CLI's permission
settings, the instructions, rules and skills, the agents and Kaimon. Antigravity has no subcommand
of its own.

`harness install` writes these files below ~/.gemini/, after the Claude Code layer is planned,
whose guard package, install-drift.py, instructions, rules and skills it copies. With no
~/.gemini/, Antigravity's directory, the plan holds no file and one warning:

  config/hooks.json              one named hook, `harness-guards`, with one `SessionStart`
                                 handler, which runs config/hooks/install-drift.py and gives its
                                 warning as an `injectSteps` system message, `{}` when the install
                                 is current, and a warning that names the script when it exits
                                 with an error or its output is not a JSON object with a text
                                 `systemMessage` (TRANSLATE); and one `PreToolUse` group, matcher
                                 `*`, which runs config/hooks/guard `--from antigravity`; each by
                                 its absolute path, on the Python environment's interpreter, with
                                 a timeout of 15 s (render_hooks). The matcher names no tool, so
                                 no tool is missed, and the guard decides by the name of the tool
  config/hooks/guard/            the Claude Code layer's copy of the guard package, each file
                                 byte for byte with its mode: its Antigravity table runs the checks
                                 and the path list on every tool call, failing closed
  config/hooks/install-drift.py  the Claude Code layer's copy, with its mode; it checks the stamp
                                 of ~/.claude/ alone, and this layer writes no stamp of its own
  config/GEMINI.md               adapters/antigravity/ANTIGRAVITY-DELTA.md, byte for byte:
                                 Antigravity's global instruction file, in place of
                                 ~/.claude/CLAUDE.md
  config/rules/<name>.md         RTK.md and each `.md` file of instructions/, not of a
                                 subdirectory, as the Claude Code layer installs them, each a rule
                                 with `trigger: always_on` (always_on); and each rule of rules/,
                                 not of a subdirectory, that the Claude Code layer installs,
                                 its `paths` as `trigger: glob` and `globs` (render_rule).
                                 Antigravity does not load a glob rule of this global directory,
                                 so the delta lists each rule with its scope, and the model reads
                                 it
  config/skills/<name>/<file>    each file of the Claude Code layer's skills, with its mode; a
                                 SKILL.md without `model:` (render_skill)
  config/agents/<name>.md        each agent of agents/, its `model` the word that the table
                                 [antigravity] of models.toml gives its tier, its tools mapped by
                                 TOOLS, and an "Under Antigravity" section from
                                 adapters/antigravity/UNDER-ANTIGRAVITY.md (render_agent); the
                                 table is checked first (load_models). A council of models.toml
                                 is one warning for each agent it names, and writes no seat
                                 (council_warnings)
  config/mcp_config.json         the file as it is with `mcpServers.kaimon` (the token of
                                 ~/.config/kaimon/auth-token written out) and `mcpServers.lean-lsp`
                                 (when `[setup]` chooses `lean` and `lean_project` is set) set,
                                 every other server and key kept, mode 600 and no backup
                                 (render_mcp, frontends.merge_mcp); a file that is not a JSON object exits 2
                                 before any write. With neither server, the file is neither read
                                 nor written; a missing token gives one warning

Each .md file but GEMINI.md names Antigravity's copies, not Claude Code's, RTK.md and the files of
instructions/ in config/rules/ (relocate). A path of two sources, compared as `install.fold`
compares names, exits 2; so does an instruction file or a rule that holds an include,
`@[label](path)`, or of FILE_CAP bytes or more, and a global file and always-on rules of BUDGET
bytes or more together (check_sizes): Antigravity would cut the file, or demote rules to path
pointers. An installed
file with no source below config/rules/, config/skills/, config/hooks/ and config/agents/ is
EXTRA, with its removal command (extras); every other file below ~/.gemini/, Antigravity's own
antigravity/, the app's per-project grants in config/projects/ and plugins/ among them, is neither
listed nor touched. The other files:

  config/guard-paths.json        the guard's path list (guard_paths): under `deny` that of
                                 settings/guard-paths.json, the actual Kaimon token path,
                                 MCP_CONFIG and the files of this layer, LAYER (deduplicated);
                                 under `edit` and `ask` the template's Edit denies and asks, then
                                 the same rules for this layer's copies of the files that
                                 frontends.SHARED_ROOTS names (relocate), and under `edit` the
                                 global instruction files that Antigravity loads, config/GEMINI.md,
                                 config/AGENTS.md and ~/.gemini/GEMINI.md, the installed agents,
                                 config/agents/, the app's grants, config/config.json (APP_CONFIG),
                                 and the managed grants manifest, config/harness-grants.json
                                 (GRANTS_MANIFEST); the guard applies `edit` and `ask` to the tools
                                 that write; under `bash_deny` and `bash_ask` the bodies of its
                                 Bash denies and asks, which the guard applies to each segment of a
                                 command; under `web_deny` the WebFetch deny hosts, checked before
                                 desktop URL grants
  config/harness-grants.json     the sidecar manifest of rules managed by `harness install`
                                 (render_grants_manifest, read_grants_manifest), so a later install
                                 prunes removed managed grants while keeping user-added grants
  antigravity-cli/settings.json  the keys `permissions`, `toolPermission` and
                                 `enableTerminalSandbox` of the CLI's settings, set in the file
                                 as it is, every other key kept, after a backup (merge_settings);
                                 a file that is not a regular file or not a JSON object exits 2
                                 before any write
  config/config.json             the desktop app's settings: each rule added once to its list,
                                 `allow`, `deny` or `ask`, of `userSettings.globalPermissionGrants`,
                                 after the entries there, pruning entries present in the previous
                                 GRANTS_MANIFEST and absent from the new rules while keeping every
                                 user-added entry, every other key and every other byte in place,
                                 after a backup (merge_grants); a file that is not a regular file
                                 or not a JSON object, or a `userSettings`,
                                 `globalPermissionGrants` or list there of the wrong type, exits 2
                                 before any write

THE POSTURE is Claude Code's: the terminal sandbox on, and `toolPermission` `proceed-in-sandbox`,
the counterpart of `autoAllowBashIfSandboxed`. `allowNonWorkspaceAccess` is not written, so it
keeps its default, `false`. The desktop app reads neither `permissions` nor `toolPermission` from
the CLI's file.

THE RULES are the settings template's, rendered with the profile and the network lists as Claude
Code's settings are (render_permissions); each stays in its list, `deny`, `ask` or `allow`, in the
template's order:

  Bash(x *)              command(x): a prefix matches word by word
  Bash(…) any other form command(regex:^…$), each `*` as `.*` and the rest literal, a trailing
                         ` *` as no text too, which matches the lines that the entry matches; in
                         `allow`, a `*` as SEGMENT_TEXT, so that the rule matches no line that
                         crosses a segment
  Read(p), Edit(p)       read_file(p), write_file(p): a leading `//` as `/`, and a trailing `/**`
                         removed, because a path covers its subtree. A path with any other glob,
                         `**/X` among them, has no form in Antigravity and is dropped
  WebFetch(domain:X)     read_url(X), execute_url(X) and download_url(X) for each allow host, and
                         only read_url(X) and download_url(X) for each fetch host of
                         settings/network.toml and its overlay; a host with a denied descendant in
                         portless `deny` gets only read_url(X)
  mcp__kaimon__<tool>    mcp(kaimon/<tool>), after the other rules of its list; in `deny`, after
                         the denies below
  sandbox.excludedCommands
                         command(<first word>) in `allow`, after the Kaimon rules, unless the
                         list holds it: Claude Code runs these commands outside its sandbox. No
                         unsandboxed(…) rule is written: the CLI checks a command(…) rule as
                         unsandboxed(…)
  sandbox.filesystem.denyWrite
                         for an entry at or below the research root, read_file(p) in `deny`,
                         after every other deny, unless the list holds it, `~` the home
                         directory (deny_write): a `write_file` deny hides far more of the app's
                         sandbox than its path. An entry outside the root renders nothing: the
                         app's sandbox mounts only the workspace. An entry `<prefix>/**/<rest>`
                         is one rule for each clone (clones) at or below the prefix; any other
                         wildcard entry whose directory before the wildcard is the root, above
                         it or below it, is a warning and no rule. One warning names the number
                         of clones covered

MCP_CONFIG is a `read_file` deny after the template's (if not already present), and LAYER,
MCP_CONFIG, APP_CONFIG and GRANTS_MANIFEST are `write_file` denies after that. Last in `allow`,
one `command(regex:…)` rule matches exactly the worktree hook line that the guard lifts out of the
sandbox (worktree_rule). The app needs one grant per Kaimon tool, and no wildcard covers them, so
each Kaimon tool of the template is its own rule. Every other entry is dropped, with its reason. A
dropped `Read(**/X)` deny is still in the `deny` list of the guard, and a dropped Edit entry in its
`edit` or `ask` list. A command with `$(…)` or a backtick matches only a full-line rule in
Antigravity, so a `deny` does not reach it; the guard applies the Bash denies and asks to each
segment of the line, the bodies of `$(…)`, backticks and `( … )` included, and is the boundary.
The desktop app reads no `permissions`; it keeps its grants in config/config.json, which gets the
same rules.
"""

import argparse
import json
import os
import pathlib
import re
import shlex
import types
from collections.abc import Mapping, Sequence
from typing import Any, cast

from harness import REPO, HarnessError, frontends, frontmatter, install, network, ownedjson, policy, units
from harness import profile as profile_module
from harness.githooks import research_root
from harness.jsonio import JsonValue

NAME = "antigravity"
TEMPLATES = []
RESTART = "Restart Antigravity and agy: their hooks and permission settings changed."

SOURCE = REPO / "adapters" / "antigravity"
GUARD_PATHS = REPO / "settings" / "guard-paths.json"
HOOK = "harness-guards"
HOOK_TIMEOUT = 15
# The guard package of the Claude Code layer, by the label of its files in that layer's plan.
GUARD_PACKAGE = "~/.claude/hooks/guard/"
# The MCP configuration of Antigravity, which holds the Kaimon token in plain text.
MCP_CONFIG = "config/mcp_config.json"
# The files of this layer, which an agent that rewrites them could use to switch off its guard.
LAYER = (
    "config/hooks.json",
    "config/hooks/**",
    "config/guard-paths.json",
    "antigravity-cli/settings.json",
)
SETTINGS = REPO / "settings" / "settings.proposal.json"
POSTURE = {"toolPermission": "proceed-in-sandbox", "enableTerminalSandbox": True}
# The lists of the template's `permissions` and of Antigravity's, in the order the rules render.
LISTS = ("deny", "ask", "allow")
REGEX_SPECIAL = re.compile(r"[\\.^$|?*+()\[\]{}]")
# The text of a `*` in an `allow` regex rule: no character that ends a segment, opens a
# substitution or redirects, so that an allow rule never matches across a segment.
SEGMENT_TEXT = r"[^;&|\n`$()<>]*"
# The PATH and the argument of the worktree hook line that the guard lifts out of the sandbox, as
# `worktree_call` of hooks/guard/sandbox_lift.py reads them.
WORKTREE_PATH = "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
WORKTREE_WORD = r"[A-Za-z0-9._/-]+"
DELTA = SOURCE / "ANTIGRAVITY-DELTA.md"
# Antigravity cuts an instruction file or a rule at 24,000 bytes, its includes expanded, and the
# always-on and global rules share 20,000 tokens, counted here at 4 bytes a token.
FILE_CAP = 24000
BUDGET = 20000 * 4
# The first lines of a rule that render_rule gives `trigger: glob`.
GLOB_RULE = b"---\ntrigger: glob\n"
# Antigravity's include of another file, `@[label](path)`.
INCLUDE = re.compile(rb"@\[[^\]\n]*\]\(")
# The `SessionStart` handler: it runs install-drift.py, its path the first argument, and turns its
# JSON, Claude Code's form, into Antigravity's: the `systemMessage` as one `injectSteps` system
# message, and no output or an empty `systemMessage` as `{}`. An exit other than 0, or output that
# is not a JSON object with a text `systemMessage`, is a warning that names the script, so that a
# check that did not run never reads as a current install.
TRANSLATE = """import json, subprocess, sys
path = sys.argv[1]
try:
    p = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError(f"exit {p.returncode}: {p.stderr.strip()[-300:]}")
    t = p.stdout.strip()
    m = json.loads(t)["systemMessage"] if t else None
    if t and not isinstance(m, str):
        raise TypeError("its systemMessage is no text")
except Exception as e:
    m = f"{path} failed ({type(e).__name__}: {e}); the installation is not checked."
print(json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": m}}]} if m else {}))
"""
# The rules of the "Under Antigravity" section of an agent, one `## <mechanism>` section each.
UNDER = SOURCE / "UNDER-ANTIGRAVITY.md"
# The values of an agent's `model`: Antigravity's tiers. `inherit` runs a subagent on the session
# model.
WORDS = ("inherit", "flash", "flash_lite", "pro")
# The Antigravity names of each neutral tool of frontmatter.TOOLS: the family of a subagent's
# default set, so that an agent keeps the tools that Antigravity gives a subagent by itself. A
# `tools:` list only restricts an agent. Kaimon is reached through `call_mcp_tool`, which every
# agent has and `tools:` refuses, so a Kaimon tool gives `inheritMcp: true` and no name.
TOOLS = {
    "read": ("view_file", "list_dir"),
    "edit": ("replace_file_content",),
    "write": ("write_to_file",),
    "grep": ("grep_search",),
    "glob": ("find_by_name",),
    "shell": ("run_command",),
    "agent": ("invoke_subagent",),
    "web_search": ("search_web",),
    "web_fetch": ("read_url_content",),
}
# Kaimon's bearer token, below the home directory. Antigravity expands no shell form in a header,
# so mcp_config.json holds the token itself.
KAIMON_TOKEN = frontends.KAIMON_TOKEN_PATH
# The installed agents, which an agent that rewrites them could use to widen its own tools.
AGENTS = "config/agents/**"
# The desktop app's settings, whose userSettings.globalPermissionGrants holds its grants, in the
# lists of LISTS and in the rule form of the CLI.
APP_CONFIG = "config/config.json"
# The sidecar manifest of rules that `harness install` manages in APP_CONFIG, so a later install
# prunes removed managed grants while keeping all user-added grants.
GRANTS_MANIFEST = "config/harness-grants.json"
# An MCP tool of a harness-managed server in the settings template, `mcp__<server>__<tool>`.
MCP_TOOL = re.compile(r"mcp__(kaimon|lean-lsp)__(\w+)")


def render(path, profile):
    """The path template `path` rendered with `profile`."""
    return profile_module.render_line(path, profile)


def render_hooks(root: pathlib.Path, python: str | None = None) -> str:
    """The text of hooks.json for Antigravity's directory `root`: the hook HOOK, which runs
    install-drift.py at the start of a session, its warning translated by TRANSLATE, and the guard
    package with `--from antigravity` on every tool call, each by its absolute path, so that it runs
    from any directory, and each on
    the interpreter `python`, by default the Python environment's (`install.python_interpreter`),
    not on the `python3` of the `PATH`. Each path is one shell word (`shlex.quote`)."""
    hooks = root / "config" / "hooks"
    python = shlex.quote(install.python_interpreter() if python is None else python)

    def handler(command):
        return {"type": "command", "command": command, "timeout": HOOK_TIMEOUT}

    start = python + " -c " + shlex.quote(TRANSLATE) + " " + shlex.quote(str(hooks / "install-drift.py"))
    return (
        json.dumps(
            {
                HOOK: {
                    "SessionStart": [handler(start)],
                    "PreToolUse": [
                        {
                            "matcher": "*",
                            "hooks": [
                                handler(f"{python} {shlex.quote(str(hooks / 'guard'))} --from antigravity")
                            ],
                        }
                    ],
                }
            },
            indent=2,
        )
        + "\n"
    )


def relocate(data, root):
    """`data` with each path below ~/.claude/ that this layer copies rewritten to its copy below
    `root`, Antigravity's config directory in its home form: ~/.claude/RTK.md and the files of
    ~/.claude/instructions/ to rules/, where the always-on files load, and the other roots of
    frontends.SHARED_ROOTS to the same path (frontends.relocate)."""
    data = data.replace(b"~/.claude/RTK.md", f"{root}/rules/RTK.md".encode())
    data = data.replace(b"~/.claude/instructions/", f"{root}/rules/".encode())
    return frontends.relocate(data, root)


def always_on(data):
    """The always-on Antigravity rule of the instruction text `data`."""
    return b"---\ntrigger: always_on\n---\n\n" + data


def render_rule(src, data):
    """The Antigravity rule of `data`, the Claude Code rule from the source `src`: `trigger: glob`
    and its `paths` as `globs:`, joined by `, `, when it has `paths`, else `trigger: always_on`, as
    Claude Code loads a rule with no `paths` at the start; then its `description` and its body.
    oh-my-pi's render_rule reads the frontmatter, and exits 2 on one outside its grammar; it keeps
    the source's closing line, `---` or `---\\r`."""
    lines = frontends.adapter("omp").render_rule(src, data).split(b"\n")
    end = next(i for i, line in enumerate(lines) if i and line in (b"---", b"---\r"))
    fields = dict(line.split(b": ", 1) for line in lines[1:end])
    if b"globs" in fields:
        globs = ", ".join(frontends.json_value(fields[b"globs"].decode(), "globs"))
        trigger = [b"trigger: glob", b"globs: " + json.dumps(globs, ensure_ascii=False).encode()]
    else:
        trigger = [b"trigger: always_on"]
    return b"\n".join([b"---", *trigger, b"description: " + fields[b"description"], *lines[end:]])


def render_skill(data):
    """The SKILL.md `data` without the `model:` lines of its frontmatter: a skill runs on the
    session model. A text with no frontmatter stays as it is. A line may end in `\\r\\n`."""
    lines = data.split(b"\n")
    fences = [i for i, line in enumerate(lines) if line in (b"---", b"---\r")]
    if fences[:1] != [0] or len(fences) < 2:
        return data
    end = fences[1]
    return b"\n".join(
        line for i, line in enumerate(lines) if not (0 < i < end and line.startswith(b"model:"))
    )


def check_sizes(texts: list[tuple[str, bytes]]) -> None:
    """Exit 2 when a text of `texts`, [(label, bytes)], holds an include, `@[label](path)`, whose
    expanded size is not known here; when one has FILE_CAP bytes or more; or when the global file
    and the always-on rules among them, every text but a `trigger: glob` rule, have BUDGET bytes or
    more together: Antigravity would cut the file, or demote rules to path pointers. A glob rule
    loads only for a matching file, so it is not in the budget."""
    included = [label for label, data in texts if INCLUDE.search(data)]
    if included:
        raise HarnessError(
            f"{', '.join(included)} holds an include, `@[…](…)`, which Antigravity expands before it "
            "cuts the file at 24,000 bytes; the install measures no expanded size, so it writes no "
            "include"
        )
    over = [f"{label}: {len(data)} bytes" for label, data in texts if len(data) >= FILE_CAP]
    if over:
        raise HarnessError(
            f"{'; '.join(over)}. Antigravity cuts an instruction file or a rule at 24,000 bytes, so "
            "the install writes none of that size"
        )
    total = sum(len(data) for _, data in texts if not data.startswith(GLOB_RULE))
    if total >= BUDGET:
        raise HarnessError(
            f"the global file and the always-on rules hold {total} bytes together. Antigravity's "
            f"always-on and global rules share 20,000 tokens, {BUDGET} bytes at 4 bytes a token, and a "
            "rule over the budget becomes a path pointer, so the install writes none over it"
        )


def extras(root, files):
    """The text of each installed file with no source below config/rules/, config/skills/,
    config/hooks/ and config/agents/ of `root`, as `files`, [(path relative to `root`, …)], holds
    them, with its removal command: a directory of skills/ with no file of `files` as one, every
    other file on its own. A hidden name is not listed, and nothing outside those directories is."""
    config = root / "config"
    ours = {install.fold(rel) for rel, *_ in files}
    found = [
        (d, "rm -r")
        for d in (
            sorted(p for p in (config / "skills").iterdir() if p.is_dir())
            if (config / "skills").is_dir()
            else []
        )
        if not install.hidden(d.name)
        and not any(o.startswith(install.fold(f"config/skills/{d.name}/")) for o in ours)
    ]
    for top in ("rules", "skills", "hooks", "agents"):
        for path, dirs, names in (
            os.walk(config / top, onerror=install.unreadable) if (config / top).is_dir() else []
        ):
            dirs[:] = sorted(
                d for d in dirs if not install.hidden(d) and (pathlib.Path(path, d), "rm -r") not in found
            )
            found += [
                (pathlib.Path(path, n), "rm")
                for n in sorted(names)
                if not install.hidden(n)
                and install.fold(pathlib.Path(path, n).relative_to(root).as_posix()) not in ours
            ]
    return [
        f"\nEXTRA: {p} is installed and has no source here; the install leaves it.\n"
        f"       To remove it:  {command} '{p}'"
        for p, command in found
    ]


def guard_paths(
    profile: profile_module.Profile, root: pathlib.Path, *, web_deny: tuple[str, ...] = ()
) -> str:
    """The text of guard-paths.json, rendered with `profile`: under `deny` the `deny` list of
    the shared path list, then the source token, MCP_CONFIG and LAYER at their actual paths;
    under `edit` every `Edit` deny of the settings template, and under `ask` every `Edit` ask,
    each with a leading `//` as `/`, then the
    path of this layer's copy (relocate) of each such path below a root of frontends.SHARED_ROOTS,
    and `edit` then the global instruction files that Antigravity loads: config/GEMINI.md, the
    counterpart of ~/.claude/CLAUDE.md, config/AGENTS.md and ~/.gemini/GEMINI.md, which the install
    does not write; then the installed agents, AGENTS, the app's settings, APP_CONFIG, and the
    managed grants manifest, GRANTS_MANIFEST, whose grants an agent could widen; under `bash_deny`
    and `bash_ask` the body of every `Bash` deny and ask of the template; under `web_deny` the
    rendered WebFetch deny hosts."""
    deny = frontends.json_value(profile_module.render_file(GUARD_PATHS, profile), str(GUARD_PATHS))["deny"]
    token = str(root.parent / KAIMON_TOKEN)
    if token not in deny:
        deny.append(token)
    permissions = frontends.json_value(profile_module.render_file(SETTINGS, profile), str(SETTINGS))[
        "permissions"
    ]
    bodies = {
        (tool, key): [
            m.group(1) for e in permissions.get(key, []) if (m := re.fullmatch(rf"{tool}\((.*)\)", e, re.S))
        ]
        for tool in ("Edit", "Bash")
        for key in ("deny", "ask")
    }
    home = render("{home}", profile)
    roots = tuple(home + root.removeprefix("~") for root in frontends.SHARED_ROOTS)
    edits = {key: [re.sub(r"^//+", "/", p) for p in bodies["Edit", key]] for key in ("deny", "ask")}
    edits["ask"] += [render(p, profile) for p in frontends.EDIT_SCOPE_ASKS]  # pyright: ignore[reportUnknownArgumentType]
    copies = {
        key: [
            relocate(("~" + p[len(home) :]).encode(), str(root / "config")).decode()
            for p in paths
            if p.startswith(roots)
        ]
        for key, paths in edits.items()
    }
    globals_ = [
        str(root / p)
        for p in (
            "config/GEMINI.md",
            "config/AGENTS.md",
            "GEMINI.md",
            AGENTS,
            APP_CONFIG,
            GRANTS_MANIFEST,
        )
    ]
    deny_list = list(dict.fromkeys([*deny, *(str(root / p) for p in (MCP_CONFIG, *LAYER))]))
    return (
        json.dumps(
            {
                "deny": deny_list,
                "edit": [*edits["deny"], *copies["deny"], *globals_],
                "ask": [*edits["ask"], *copies["ask"]],
                "bash_deny": bodies["Bash", "deny"],
                "bash_ask": bodies["Bash", "ask"],
                "web_deny": list(web_deny),
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )


def command_rule(body, allow=False):
    """The Antigravity rule of the Claude Code rule `Bash(body)`, in the list `allow` or another.
    A regex rule matches a trailing ` *` with no text, as the prefix rule does; in an `allow` rule a
    `*` matches no text that ends a segment (SEGMENT_TEXT)."""
    m = re.fullmatch(r"([^*]*[^*\s]) \*", body)
    if m:
        return f"command({m.group(1)})"
    star = SEGMENT_TEXT if allow else ".*"
    head, tail = (body[:-2], f"(?: {star})?") if body.endswith(" *") else (body, "")
    return (
        "command(regex:^"
        + star.join(REGEX_SPECIAL.sub(lambda c: "\\" + c.group(0), part) for part in head.split("*"))
        + tail
        + "$)"
    )


def worktree_rule(home: str, python: str | None = None) -> str:
    """The `allow` rule of the worktree hook line for the home directory `home`: exactly the line
    `/usr/bin/env -i [-C <directory>] HOME=<home> PATH=<WORKTREE_PATH> <python> -E -s <hook>
    add|remove <word>` that the guard lifts out of the sandbox, with `<python>` the explicit
    `python` argument, else `install.python_interpreter()` when `RESEARCH_HARNESS_PYTHON` is set,
    else `{home}/.local/share/research-harness/python/bin/python`, and `<hook>` the installed
    worktree hook. Without it, the app asks the user for each worktree that an agent makes or
    removes."""

    def literal(text: str) -> str:
        """`text` as a regex that matches it alone, escaped as command_rule escapes: the app's RE2
        refuses Python's escape of a space."""
        return REGEX_SPECIAL.sub(lambda c: "\\" + c.group(0), text)

    if python is None:
        if os.environ.get("RESEARCH_HARNESS_PYTHON"):
            python = install.python_interpreter()
        else:
            python = f"{home}/.local/share/research-harness/python/bin/python"
    hook = f"{home}/.claude/hooks/worktree.py"
    return (
        f"command(regex:^/usr/bin/env -i (?:-C /{WORKTREE_WORD} )?"
        + literal(f"HOME={home} PATH={WORKTREE_PATH} {python} -E -s {hook}")
        + f" (?:add|remove) {WORKTREE_WORD}$)"
    )


def path_rule(action, body):
    """(the Antigravity rule `action(path)` of the Claude Code path `body`, None), or (None, the
    reason it has none)."""
    path = re.sub(r"^//+", "/", body)
    if path.endswith("/**"):
        path = path[:-3]
    if path.startswith("**/"):
        return None, "a `**/` glob, which no Antigravity path rule expresses"
    if re.search(r"[*?\[]", path):
        return None, "a glob inside the path; an Antigravity path rule names a path and its subtree"
    if not path.startswith("/"):
        return None, "a path that is not absolute"
    return f"{action}({path})", None


def _allowed_domain_set(cfg: Mapping[str, Any]) -> set[str] | None:
    """Lower-cased `sandbox.network.allowedDomains` from `cfg`, or None when absent."""
    sandbox_obj = cfg.get("sandbox")
    if not isinstance(sandbox_obj, Mapping):
        return None
    net_obj = cast("Mapping[str, object]", sandbox_obj).get("network")
    if not isinstance(net_obj, Mapping):
        return None
    domains = cast("Mapping[str, object]", net_obj).get("allowedDomains")
    if not isinstance(domains, list):
        return None
    return {d.lower() for d in cast("list[object]", domains) if isinstance(d, str)}


def _extra_deny_rules(root: pathlib.Path) -> list[str]:
    """Read and write deny rules for Antigravity's own control files and Kaimon's token."""
    return [
        f"read_file({root / MCP_CONFIG})",
        *(
            f"write_file({root / p.removesuffix('/**')})"
            for p in (*LAYER, MCP_CONFIG, APP_CONFIG, GRANTS_MANIFEST)
        ),
        f"read_file({root.parent / KAIMON_TOKEN})",
    ]


def _append_unique(target: list[str], items: Sequence[str]) -> None:
    """Append each item of `items` not already present in `target`, preserving order."""
    target.extend(item for item in items if item not in target)


def _whole_deny_list(cfg: Mapping[str, Any]) -> list[str]:
    """Portless deny hosts from `cfg`'s `sandbox.network.deniedDomains` and `permissions.deny`."""
    denies: list[str] = []
    sandbox_obj = cfg.get("sandbox")
    if isinstance(sandbox_obj, Mapping):
        net_obj = cast("Mapping[str, object]", sandbox_obj).get("network")
        if isinstance(net_obj, Mapping):
            domains = cast("Mapping[str, object]", net_obj).get("deniedDomains")
            if isinstance(domains, list):
                denies.extend(d for d in cast("list[object]", domains) if isinstance(d, str) and ":" not in d)
    perms_obj = cfg.get("permissions")
    if isinstance(perms_obj, Mapping):
        raw_deny = cast("Mapping[str, object]", perms_obj).get("deny")
        if isinstance(raw_deny, list):
            for item in cast("list[object]", raw_deny):
                if isinstance(item, str) and (m := re.fullmatch(r"WebFetch\(domain:(.*)\)", item)):
                    host = m.group(1)
                    if ":" not in host:
                        denies.append(host)
    return list(dict.fromkeys(denies))


def _render_permission_list(
    key: str,
    entries: Sequence[str],
    allowed_domains: set[str] | None,
    whole_deny: Sequence[str],
    *,
    use_network_lists: bool,
) -> tuple[list[str], list[str], list[tuple[str, str, str | None]]]:
    """Translate one permission list `key` into `(rules, mcp_rules, dropped)`."""
    rendered: list[str] = []
    mcp_rules: list[str] = []
    dropped: list[tuple[str, str, str | None]] = []
    for entry in entries:
        if m := MCP_TOOL.fullmatch(entry):
            mcp_rules.append(f"mcp({m.group(1)}/{m.group(2)})")
            continue
        if (m := re.fullmatch(r"WebFetch\(domain:(.*)\)", entry)) and key == "allow":
            if not use_network_lists:
                host = m.group(1)
                restricted = policy.has_denied_descendant(host, whole_deny)
                execute = not restricted and (allowed_domains is None or host.lower() in allowed_domains)
                _append_unique(
                    rendered, policy.antigravity_url_rules(host, execute=execute, download=not restricted)
                )
            continue
        rule, reason = _render_one_entry(key, entry)
        if rule is None:
            dropped.append((key, entry, reason))
        elif rule not in rendered:
            rendered.append(rule)
    return rendered, mcp_rules, dropped


def render_permissions(
    cfg: dict[str, Any],
    profile: profile_module.Profile,
    root: pathlib.Path,
    *,
    network_lists: Mapping[str, object] | None = None,
) -> tuple[dict[str, list[str]], list[tuple[str, str, str | None]]]:
    """({list: [rule]}, [(list, entry, reason)]) of the `permissions` of `cfg`, the rendered
    settings template: the Antigravity rules in the template's lists and order, MCP_CONFIG as a
    `read_file` deny and LAYER, MCP_CONFIG, APP_CONFIG and GRANTS_MANIFEST as `write_file` denies
    at their installed paths (deduplicated), plus a read deny for the source token if missing, then
    each MCP tool of a harness-managed server (MCP_TOOL) as `mcp(<server>/<tool>)` after them, in
    the template's order, then in `allow` the first word of each command of the template's
    `sandbox.excludedCommands` as `command(<word>)`, each rule once, and last the worktree hook
    line (`worktree_rule`); and each entry that has no rule, with its reason. Every kept `allow`
    host emits `read_url`, `execute_url` and `download_url`, while every kept `fetch` host emits
    only `read_url` and `download_url`; a host with a denied descendant in portless `deny` emits
    only `read_url`."""
    rules: dict[str, list[str]] = {}
    dropped: list[tuple[str, str, str | None]] = []
    kaimon: dict[str, list[str]] = {}
    allowed_domains = None if network_lists is not None else _allowed_domain_set(cfg)
    whole_deny = [] if network_lists is not None else _whole_deny_list(cfg)
    for key in LISTS:
        entries = cast("Sequence[str]", cfg["permissions"].get(key, ()))
        rendered, mcp_rules, list_dropped = _render_permission_list(
            key, entries, allowed_domains, whole_deny, use_network_lists=network_lists is not None
        )
        rules[key] = rendered
        kaimon[key] = mcp_rules
        dropped.extend(list_dropped)
    if network_lists is not None:
        _append_unique(rules["allow"], policy.antigravity_network_grants(network_lists))
    _append_unique(rules["deny"], _extra_deny_rules(root))
    for key in LISTS:
        _append_unique(rules[key], kaimon[key])
    excluded = [f"command({cmd.split()[0]})" for cmd in cfg.get("sandbox", {}).get("excludedCommands", [])]
    _append_unique(rules["allow"], excluded)
    rules["allow"].append(worktree_rule(render("{home}", profile)))
    return rules, dropped


def _render_one_entry(key: str, entry: str) -> tuple[str | None, str | None]:
    """Translate one non-MCP, non-allow-WebFetch template entry into `(rule, reason)`."""
    if m := re.fullmatch(r"Bash\((.*)\)", entry, re.S):
        return command_rule(m.group(1), key == "allow"), None
    if m := re.fullmatch(r"(Read|Edit)\((.*)\)", entry, re.S):
        return path_rule({"Read": "read_file", "Edit": "write_file"}[m.group(1)], m.group(2))
    if key == "deny" and re.fullmatch(r"WebFetch\(domain:(.*)\)", entry):
        return None, "the PreToolUse guard enforces the WebFetch deny with network policy matching"
    return (
        None,
        "no Antigravity rule renders it: the rules come from the Bash, Read and Edit entries, "
        "the allow hosts and the harness-managed MCP tools",
    )


def deny_write(entries, home, root, found, taken=()):
    """([rule], [(line, …)]) of `entries`, the template's `sandbox.filesystem.denyWrite`: each
    entry at or below the research root `root` a `read_file(<path>)` deny, in the template's order,
    each rule once and none of the rules `taken`, `~` the home directory `home`. A `read_file` deny
    keeps a sandboxed command from reading and writing its path, and a `write_file` deny hides far
    more of the sandbox than its path, so the deny is a `read_file` one. An entry outside the root
    renders nothing and no warning: the app's sandbox mounts only the workspace, so a sandboxed
    command cannot write there. Paths are compared by their real paths, as the clones of `found`
    are. An entry `<prefix>/**/<rest>`, its prefix the root or below it, is one rule
    `<clone>/<rest>` for each clone of `found` at or below the prefix; a worktree's `.git` is a
    file, and its main repository's rules cover it. Any other entry with a wildcard whose directory
    before the first wildcard is the root, above it or below it, and one that is not absolute,
    gives a warning that names it and no rule. When an entry is expanded over the clones, a last
    warning names the number of clones that the expanded entries cover."""
    rules, warnings, covered, expanded = [], [], [], False
    top = pathlib.Path(os.path.realpath(root))
    for entry in entries:
        path = units.expand(entry, home)
        if not path.startswith("/"):
            warnings.append(
                (
                    f"The settings template's `denyWrite` entry {entry} is not an absolute path, so it "
                    f"renders no Antigravity `read_file` deny.",
                )
            )
            continue
        head = re.split(r"[*?\[]", cast(str, path), maxsplit=1)[0]
        if head == path:
            if not pathlib.Path(os.path.realpath(path)).is_relative_to(top):
                continue
            paths = [path]
        else:
            # The directory that every match of the entry lies in: the text before the first
            # wildcard, up to its last `/`.
            base = pathlib.Path(os.path.realpath(head[: head.rindex("/") + 1]))
            if not base.is_relative_to(top) and not top.is_relative_to(base):
                continue
            if (m := re.fullmatch(r"[^*?\[]*/\*\*/([^*?\[]+)", path)) and base.is_relative_to(top):
                paths = [f"{c}/{m.group(1)}" for c in found if c.is_relative_to(base)]
                covered += [c for c in found if c.is_relative_to(base) and c not in covered]
                expanded = True
            else:
                warnings.append(
                    (
                        f"The settings template's `denyWrite` entry {entry} has a wildcard that no "
                        f"Antigravity rule expresses, so it renders no `read_file` deny.",
                    )
                )
                continue
        rules += [r for r in (f"read_file({p})" for p in paths) if r not in rules and r not in taken]
    if expanded:
        n = len(covered)
        warnings.append(
            (
                f"The `read_file` denies of the template's `denyWrite` entries with `**` cover {n} "
                f"{'repository' if n == 1 else 'repositories'}: each directory at or below the "
                f"research root that holds a `.git` directory.",
                "A repository cloned later is covered at the next `harness install --apply`.",
            )
        )
    return rules, warnings


def clones():
    """Each directory at or below the research root that holds a `.git` directory, by its real
    path, walked as `harness trust` walks it: a worktree's `.git` is a file."""
    return [
        pathlib.Path(p) for p in frontends.adapter("claude").roots() if os.path.isdir(os.path.join(p, ".git"))
    ]


def merge_settings(path, rules):
    """The bytes of the CLI's settings at `path` with `permissions` set to `rules` and the keys of
    POSTURE set, and every other byte of the file kept (`ownedjson.merged`); a missing file holds
    no key. Exits 2, before anything is written, on a file that is not a regular file, cannot be
    read, is not UTF-8, or is not a JSON object that `jsonio` reads (`frontends.json_object`)."""
    refused = "; the install sets three keys of a JSON object in a regular file there, and writes nothing"
    file = cast("pathlib.Path", path)
    content = frontends.read_regular(file, refused)
    if content is not None:
        frontends.json_object(file, content)

    def change(settings: dict[str, JsonValue]) -> dict[str, JsonValue]:
        settings.update(permissions=cast("JsonValue", rules), **POSTURE)
        return settings

    return ownedjson.merged(content or "", change, where=str(file)).encode()


def read_grants_manifest(path: pathlib.Path) -> dict[str, list[str]]:
    """Read the harness-managed rules recorded in `path` (`GRANTS_MANIFEST`), returning empty
    `allow`/`deny`/`ask` lists when the file is missing. Exits 2 before anything is written on a
    file that is not a regular file, cannot be read, is not UTF-8, is not a JSON object that
    `jsonio` reads, holds an unknown key, or has a non-string-list value for `allow`, `deny` or
    `ask`."""
    refused = (
        "; the install reads its managed grants manifest from a regular JSON file there, and writes nothing"
    )
    content = frontends.read_regular(path, refused)
    if content is None:
        return {"allow": [], "deny": [], "ask": []}
    data = frontends.json_object(path, content)
    if unknown := [k for k in data if k not in ("allow", "deny", "ask")]:
        raise HarnessError(f"{path}: unknown key {unknown[0]!r}{refused}")
    out: dict[str, list[str]] = {}
    for key in ("allow", "deny", "ask"):
        raw = data.get(key, [])
        if not isinstance(raw, list) or not all(isinstance(item, str) for item in cast("list[object]", raw)):
            raise HarnessError(f"{path}: its {key} is not a JSON list of strings{refused}")
        out[key] = list(cast("list[str]", raw))
    return out


def render_grants_manifest(rules: Mapping[str, Sequence[str]]) -> bytes:
    """Render `GRANTS_MANIFEST` JSON bytes recording the harness-managed `rules`."""
    payload = {key: list(dict.fromkeys(rules[key])) for key in ("allow", "deny", "ask")}
    return (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode()


def merge_grants_and_owned(
    path: pathlib.Path,
    rules: Mapping[str, Sequence[str]],
    previous: Mapping[str, Sequence[str]] | None = None,
) -> tuple[bytes, dict[str, list[str]]]:
    """Merge `rules` into `path` and return `(merged_bytes, owned_rules)`. `owned_rules` records
    only entries that were already in `previous` or newly inserted into `path`, never adopting
    pre-existing user grants."""
    refused = (
        "; the install adds its rules to userSettings.globalPermissionGrants of a JSON object in a regular "
        "file there, and writes nothing"
    )
    content = frontends.read_regular(path, refused)
    settings: dict[str, Any] = {}
    if content is not None:
        settings = frontends.json_object(path, content)
    node = cast("object", settings)
    where: list[str] = []
    for key in ("userSettings", "globalPermissionGrants"):
        node, where = cast("dict[str, Any]", node).get(key, {}), [*where, key]
        if not isinstance(node, dict):
            raise HarnessError(f"{path}: its {'.'.join(where)} is not a JSON object{refused}")
    for key in ("allow", "deny", "ask"):
        if not isinstance(cast("dict[str, Any]", node).get(key, []), list):
            raise HarnessError(f"{path}: its {'.'.join(where)}.{key} is not a JSON list{refused}")

    owned: dict[str, list[str]] = {}

    def change(merged: dict[str, JsonValue]) -> dict[str, JsonValue]:
        grants = merged
        for key in ("userSettings", "globalPermissionGrants"):
            grants = cast("dict[str, JsonValue]", grants.setdefault(key, {}))
        for key in ("allow", "deny", "ask"):
            entries = cast("list[JsonValue]", grants.setdefault(key, []))
            existing = {e for e in entries if isinstance(e, str)}
            prev_set: set[str] = set(previous.get(key, ())) if previous is not None else set()
            if previous is not None:
                wanted_set = set(rules[key])
                stale = {r for r in prev_set if r not in wanted_set}
                if stale and any(isinstance(e, str) and e in stale for e in entries):
                    entries[:] = [e for e in entries if not (isinstance(e, str) and e in stale)]
            owned[key] = [r for r in dict.fromkeys(rules[key]) if r in prev_set or r not in existing]
            for rule in rules[key]:
                if rule not in entries:
                    entries.append(rule)
        return merged

    return ownedjson.merged(content or "", change, where=str(path)).encode(), owned


def merge_grants(
    path: pathlib.Path,
    rules: Mapping[str, Sequence[str]],
    previous: Mapping[str, Sequence[str]] | None = None,
) -> bytes:
    """The bytes of the app's settings at `path` with each rule of `rules` added once to its list,
    `allow`, `deny` or `ask`, of `userSettings.globalPermissionGrants`, after the entries that the
    list holds, and any rule present in `previous` and absent from `rules` pruned. Every user-added
    entry (absent from `previous`), every other key and every other byte of the file stays
    (`ownedjson.merged`), and a missing key is created. A missing file holds no key. Exits 2,
    before anything is written, on a file that is not a regular file, cannot be read, is not UTF-8,
    is not a JSON object that `jsonio` reads (`frontends.json_object`: a key twice in one object is
    refused), or has a `userSettings` or a `globalPermissionGrants` that is not an object or one of
    the three lists that is not a list."""
    return merge_grants_and_owned(path, rules, previous)[0]


def load_models(
    path: str | pathlib.Path, agents: str | pathlib.Path
) -> tuple[dict[str, str], dict[str, str]]:
    """({tier: word}, {agent: word}) of the table [antigravity] of the model tables at `path`
    (profile.read_models, which refuses any other key and a value that is not a string): the
    tiers of frontmatter.TIERS, each one of WORDS, and its optional sub-table `model_overrides`,
    each key an agent of the directory `agents` and each value one of WORDS. The table is read on
    its own, as [claude] is, and its overrides are not merged with the shared [model_overrides],
    whose values are provider models. A missing table or tier, and any other value, exit 2,
    naming the table and the key."""
    models = profile_module.read_models(path)
    table, overrides = models.antigravity, models.antigravity_overrides
    tiers, words = frontmatter.TIERS, ", ".join(WORDS)
    if not table and not overrides:
        raise HarnessError(
            f"{path} has no [antigravity] table, which maps the tiers {', '.join(tiers)} to "
            f"Antigravity's tiers {words} — examples/models.toml shows it"
        )
    if missing := [t for t in tiers if t not in table]:
        raise HarnessError(
            f"{path}: [antigravity] holds the tiers {', '.join(tiers)} and model_overrides; "
            f"it has no {', '.join(missing)}"
        )
    wrong = [f"[antigravity] {t} = {table[t]!r}" for t in tiers if table[t] not in WORDS] + [
        f"[antigravity.model_overrides] {a} = {v!r}" for a, v in overrides.items() if v not in WORDS
    ]
    if wrong:
        raise HarnessError(f"{path}: {'; '.join(wrong)} is not an Antigravity tier; a tier is {words}")
    names = {p.stem for p in pathlib.Path(agents).glob("*.md")}
    if strangers := sorted(set(overrides) - names):
        raise HarnessError(
            f"{path}: [antigravity.model_overrides] {', '.join(strangers)} is no agent of {agents}"
        )
    return {t: table[t] for t in tiers}, dict(overrides)


def under_antigravity(meta, body, text=None):
    """The "Under Antigravity" section of an agent with frontmatter `meta` and `body`: the intro and
    the rule of `text`, UNDER's text by default, for each Claude Code mechanism that it uses — a
    preloaded skill, worktree isolation (`isolation: worktree` in its frontmatter or its body), the
    `Agent` tool, a background run, a Kaimon tool, opening a pull request, the shell tool; "" when
    it uses none. A section that it needs and that `text` lacks exits 2 (frontends.under, which
    writes OpenCode's and oh-my-pi's sections too)."""
    tools, skills = meta.get("tools", []), meta.get("skills", [])
    used = [
        key
        for key, uses in [
            ("skills", bool(skills)),
            (
                "worktree",
                meta.get("isolation") == "worktree" or re.search(r'isolation: "?worktree', body) is not None,
            ),
            ("agent", "agent" in tools),
            ("background", "run_in_background" in body),
            ("mcp", any(t.startswith(frontmatter.MCP) for t in tools)),
            # `gh pr create` can need a grant, so the caller runs it.
            ("pr", re.search(r"(?i)open (?:the|a) pull request", body) is not None),
            ("git", "shell" in tools),
        ]
        if uses
    ]
    return frontends.under(
        "Antigravity", UNDER, used, cast("list[str]", skills), text=cast("str | None", text)
    )


def render_agent(
    path: str | os.PathLike[str],
    tiers: dict[str, str],
    overrides: dict[str, str],
    root: str = "~/.gemini/config",
) -> bytes:
    """The bytes of the Antigravity agent of the agent at `path`, with `tiers` and `overrides` of
    load_models: the frontmatter `name`, `description`, `model` (its override, else the word of its
    tier, else `inherit`), `tools` (each neutral tool by TOOLS, `[]` for none), `subagent: true`,
    and `inheritMcp: true` for an agent with a Kaimon tool, each value as JSON, which YAML reads as
    the same value; then the generated-by comment, the "Under Antigravity" section and the body,
    its shared paths relocated to `root` (relocate). `effort`, `isolation` and `skills` are not
    written: no agent sets an effort under Antigravity, and the section replaces the other two. A
    tool that TOOLS does not map, no description, and a `name:` that is not the file name exit 2."""
    path = pathlib.Path(path)
    name = path.name.removesuffix(".md")
    fm = frontmatter.parse_file(path)
    meta = fm.meta
    if meta.get("name", name) != name:
        raise HarnessError(f"{path}: the name {meta['name']!r} is not the file name {name!r}")
    if "description" not in meta:
        raise HarnessError(f"{path}: no `description:` line")
    tools = []
    for tool in meta.get("tools", []):
        if tool.startswith(frontmatter.MCP):
            continue
        if tool not in TOOLS:
            raise HarnessError(
                f"{path}: the tool {tool!r} has no Antigravity name; TOOLS of "
                f"adapters/antigravity/adapter.py maps {', '.join(TOOLS)} and Kaimon's tools"
            )
        tools += [n for n in TOOLS[tool] if n not in tools]
    model = overrides.get(name, tiers[meta["model"]] if "model" in meta else "inherit")
    head = {
        "name": name,
        "description": meta["description"],
        "model": model,
        "tools": tools,
        "subagent": True,
    }
    if any(t.startswith(frontmatter.MCP) for t in meta.get("tools", [])):
        head["inheritMcp"] = True
    section = under_antigravity(meta, fm.body)
    rest = (
        frontends.generated_comment(name)
        + "\n\n"
        + (section + "\n" if section else "")
        + fm.body.lstrip("\n")
    )
    return (
        "---\n" + "".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in head.items()) + "---\n\n"
    ).encode() + relocate(rest.encode(), root)


def render_mcp(
    home: pathlib.Path, config: pathlib.Path, profile: profile_module.Profile
) -> tuple[bytes | None, tuple[str, ...] | None]:
    """(the bytes of the MCP configuration at `config` with the harness-managed servers set, any
    warning): `mcpServers.kaimon` when `frontends.kaimon_token` gives a token, and
    `mcpServers.lean-lsp` when `frontends.lean_lsp_entry` gives an entry. With neither, the
    configuration is neither read nor written."""
    lean = frontends.lean_lsp_entry(profile)
    none = (
        "; the install writes no Kaimon entry"
        if lean is not None
        else "; the install writes no Kaimon entry and leaves ~/.gemini/config/mcp_config.json as it is"
    )
    token, warning = frontends.kaimon_token(home, none)
    servers: dict[str, JsonValue] = {}
    if token is not None:
        servers["kaimon"] = {"url": frontends.KAIMON_URL, "headers": {"Authorization": f"Bearer {token}"}}
    if lean is not None:
        servers["lean-lsp"] = lean
    if not servers:
        return None, warning
    return frontends.merge_mcp(config, servers), warning


def council_warnings(path: str | pathlib.Path) -> list[tuple[str]]:
    """[(line, …)]: one warning for each agent that a council of the model tables at `path` names,
    in [councils] or in [<frontend>.councils] of a frontend of profile.SHARING. Antigravity runs
    the agent alone and writes no seat."""
    models = profile_module.read_models(path)
    agents = sorted({a for t in (models.shared, models.opencode, models.omp) for a in t.councils})
    return [
        (f"{path} gives {a} a council. Antigravity runs {a} alone, on its own tier, and writes no seat.",)
        for a in agents
    ]


def guard_package(files: list[tuple[object, ...]]) -> list[tuple[str, object, object]]:
    """(path below ~/.gemini/, bytes, mode) of each file of the Claude Code layer's plan `files`
    below ~/.claude/hooks/guard/, at the same path below config/hooks/guard/."""
    return [
        (f"config/hooks/guard/{label.removeprefix(GUARD_PACKAGE)}", data, mode)
        for _, data, mode, label, *_ in files
        if isinstance(label, str) and label.startswith(GUARD_PACKAGE)
    ]


def plan(ctx: types.SimpleNamespace | argparse.Namespace):
    """Antigravity's part of `harness install`, as the docstring of this module says; the guard
    package, install-drift.py, the instruction files, the rules and the skills are those of the
    Claude Code layer's plan in `ctx.plans`."""
    process_home = pathlib.Path.home()
    root = process_home / ".gemini"
    if not root.is_dir():
        state = "is not a directory" if root.exists() else "does not exist"
        return frontends.Plan(
            warnings=[
                (
                    f"{root} {state}, so the Antigravity layer is not installed.",
                    "Install Antigravity, then run `harness install` again.",
                )
            ]
        )
    tiers, overrides = load_models(ctx.models, ctx.agents)
    claude = frontends.adapter("claude")
    overlay = profile_module.network_path(ctx.args.profile)
    cfg = claude.settings_template(ctx.profile, overlay)
    rules, _ = render_permissions(cfg, ctx.profile, root, network_lists=network.merged(overlay))
    web_deny = tuple(
        m.group(1)
        for entry in cfg["permissions"].get("deny", [])
        if (m := re.fullmatch(r"WebFetch\(domain:(.*)\)", entry))
    )
    # Claude Code's sandbox keeps a command from writing these paths, and the guard lifts git out
    # of Antigravity's sandbox, where it would run a hook or an alias that a sandboxed command planted.
    denies, notes = deny_write(
        cfg.get("sandbox", {}).get("filesystem", {}).get("denyWrite", []),
        str(process_home),
        research_root(),
        clones(),
        rules["deny"],
    )
    rules["deny"] += denies
    layer = ctx.plans["claude"]
    drift = next((f[1], f[2]) for f in layer.files if f[3] == "~/.claude/hooks/install-drift.py")
    files = [
        ("config/hooks.json", render_hooks(root).encode(), None),
        *guard_package(layer.files),
        ("config/hooks/install-drift.py", *drift),
        ("config/guard-paths.json", guard_paths(ctx.profile, root, web_deny=web_deny).encode(), None),
    ]
    # The texts name Antigravity's copies, not Claude Code's; the global file names them itself.
    home = frontends.home_form(root / "config")
    texts = [
        ("config/GEMINI.md", DELTA.read_bytes(), DELTA),
        *(
            (f"config/rules/{dst.split('/')[-1]}", always_on(relocate(data, home)), f"~/.claude/{dst}")
            for dst, data, _ in layer.shared
            if re.fullmatch(r"RTK\.md|instructions/[^/]+\.md", dst)
        ),
        *(
            (f"config/rules/{dst.split('/')[-1]}", render_rule(src, relocate(data, home)), src)
            for dst, src, data in layer.rules
            if re.fullmatch(r"rules/[^/]+\.md", dst)
        ),
    ]
    owner = {}
    for rel, _, src in texts:
        if install.fold(rel) in owner:
            raise HarnessError(f"~/.gemini/{rel} has two sources, {owner[install.fold(rel)]} and {src}")
        owner[install.fold(rel)] = src
    check_sizes([(f"~/.gemini/{rel}", data) for rel, data, _ in texts])
    files += [(rel, data, None) for rel, data, _ in texts]
    files += [
        (
            f"config/{dst}",
            relocate(render_skill(data) if re.fullmatch(r"skills/[^/]+/SKILL\.md", dst) else data, home)
            if dst.endswith(".md")
            else data,
            mode,
        )
        for dst, data, mode in layer.shared
        if dst.startswith("skills/")
    ]
    files += [
        (f"config/agents/{p.name}", render_agent(p, tiers, overrides, home), None)
        for p in sorted(pathlib.Path(ctx.agents).glob("*.md"))
    ]
    warnings = [*notes, *council_warnings(ctx.models)]
    # The file holds the token, so it is written with mode 600 and never backed up: a backup beside
    # it is outside the deny rules of MCP_CONFIG.
    mcp, warning = render_mcp(process_home, root / MCP_CONFIG, ctx.profile)
    if warning is not None:
        warnings.append(warning)
    if mcp is not None:
        files.append((MCP_CONFIG, mcp, 0o600))
    settings, app = root / "antigravity-cli" / "settings.json", root / APP_CONFIG
    previous = read_grants_manifest(root / GRANTS_MANIFEST)
    app_bytes, owned = merge_grants_and_owned(app, rules, previous)
    manifest_bytes = render_grants_manifest(owned)
    # The CLI's and the app's settings hold the user's own keys, so a replaced file is backed up first.
    # Write config/config.json before config/harness-grants.json so an interrupted config.json write
    # never drops previous ownership from the manifest before pruning completes.
    return frontends.Plan(
        files=[
            *((root / rel, data, mode, f"antigravity/{rel}") for rel, data, mode in files),
            (
                settings,
                merge_settings(settings, rules),
                None,
                "antigravity/antigravity-cli/settings.json",
                True,
            ),
            (app, app_bytes, None, "antigravity/config/config.json", True),
            (root / GRANTS_MANIFEST, manifest_bytes, None, f"antigravity/{GRANTS_MANIFEST}"),
        ],
        extra=extras(root, [*files, (GRANTS_MANIFEST, manifest_bytes, None)]),
        warnings=warnings,
    )


def register(sub):
    """Antigravity has no subcommand of its own."""


def rule_matches(rule, command):
    """Whether the Antigravity rule `rule` matches the command line `command`, as the permission
    rules match: `command(prefix)` word by word, `command(regex:…)` by the regular expression. The
    cases read the rendered rules with it."""
    m = re.fullmatch(r"command\((regex:)?(.*)\)", rule, re.S)
    if m is None:
        return False
    if m.group(1):
        return re.search(m.group(2), command) is not None
    return command.split()[: len(m.group(2).split())] == m.group(2).split()
