"""The adapter of Claude Code: its layer of `harness install`, the settings and the trust.

THE LAYER. `harness install` installs into ~/.claude/, and the settings into ~/.config/claudex/ too:

  settings/settings.proposal.json  -> ~/.claude/settings.json (merged: OWNED, and the keys it lacks)
  settings/settings.proposal.json  -> ~/.config/claudex/settings.json (merged in the same way)
  the MCP entries                  -> ~/.claude.json, ~/.config/claudex/.claude.json
                                      (merged: mcpServers.kaimon and, when configured,
                                      mcpServers.lean-lsp, mode 0600)
  agents/, skills/, rules/,
  instructions/, commands/ **      -> ~/.claude/**          (the same relative path)
  adapters/claude/**               -> ~/.claude/**          (the path relative to adapters/claude/)
  hooks/*                          -> ~/.claude/hooks/      (not probe.py, the hooks' own cases)
  the tree instructions, **        -> ~/.claude/**          (the same relative path; not README.md)
  the stamp                        -> ~/.claude/.harness-install.json

Sources. The layer reads the five neutral directories agents/, skills/, rules/, instructions/
and commands/, and adapters/claude/ and hooks/ of this repository. It also reads the tree
instructions: the private directory that the profile key `tree_agents` names. Each neutral
directory installs at its own path below ~/.claude/, and adapters/claude/ at the top of it. The
tree instructions mirror the layout of ~/.claude/. These are not sources: the code of this
adapter, adapter.py, and fixtures/ of adapters/claude/, a name that starts with `.`, and
__pycache__. A file below agents/ or hooks/ of the tree instructions is not installed, because
agents and hooks install from this repository only. Each such file is a SKIP line and does not
count as a change.

Files. A file is copied byte for byte, unless CLAUDE_TEMPLATES lists its installed path; a
template is rendered with the profile. An agent of agents/ and a SKILL.md of skills/ are copied
with three changes (`render_source`):

  * the model tier of `model:` becomes its Claude Code model from the [claude] table of
    models.toml (`load_models`);
  * each `tools:` item becomes its Claude Code name from TOOLS;
  * a `cacheTtl:` line moves below a new `experimental:` line, the only key from which Claude
    Code reads the TTL of an agent.

A hook keeps the mode of its source. Every other file is installed with mode 0644.

Refusals. The install exits with status 2, before anything is written, on a wrong `tree_agents`
value, on a symlink in a source path, on a source that it cannot use, on a path that two sources
hold, and on an installed path that it cannot write. The docstring of `plan` lists each case.

Extra files. An installed file with no source, below a top-level directory that the layer
writes into, is reported as EXTRA with its removal command. skills/synced/ and the hidden names
are not searched. A directory there that cannot be read exits with status 2, before anything
is written.

Settings. The Claude Code settings, ~/.claude/settings.json, are the first file of the layer,
so that a new deny rule is in place before the files it protects. The settings template is
rendered with the profile and with the network rules of settings/network.toml and its overlay
(`network.py`). The rendered template replaces the sections of OWNED: `permissions`, `hooks`,
`sandbox` and `modelSettings`. Each other key of the template that the file lacks is added.
Every other key stays as the app and the user wrote it. The old file is kept as a backup. The
dry run prints the unified diff of those sections and keys after the line of the file
(`settings_file`). A key of the template that the user removes comes back at the next install;
another value in the file stays. A settings file that cannot be merged exits with status 2
before anything is written.

claudex runs Claude Code with CLAUDE_CONFIG_DIR=~/.config/claudex, where Claude Code reads its
own settings.json, and where links of its launcher give the other files of ~/.claude a second
name. So ~/.config/claudex/settings.json is the second file of the layer, merged from the same
rendered template, and each file's plan line and diff carry its own path. In both files, each
deny rule of the template on a path below ~/.claude/ or on ~/.claude.json has its twin below
~/.config/claudex/ right after it, and so have the sandbox's read denies of ~/.claude.json,
~/.claude/backups and ~/.claude/.credentials.json (`claudex_twins`). The twins of the two deny
rules on **/.claude/settings*.json, which `**/.claude/` cannot match below ~/.config/claudex/, are
those of the ~/.claude/settings*.json rules, so no rule is added twice.

The install merges because the app rewrites settings.json at each change of model or effort in
the UI. A `cp` of the proposal would revert each value set in the UI since the proposal last
changed. `modelSettings` is owned all the same, so that the effort and the auto-compact window
of each model come from the template, as those of the other frontends come from models.toml. An
`/effort` or `/autocompact` in the UI holds until the next install, which shows it in its diff
and replaces it. The merge reads the live file when it plans, so a change that the app writes
between the plan and the write is lost. Run `--apply` while no session changes its model.

The permission rules of the other settings files of the research tree give a warning
(`stray_warnings`). The install reads those files and never writes them.

Kaimon and Lean. Claude Code keeps its user-scope MCP servers in .claude.json: ~/.claude.json for
claude, ~/.config/claudex/.claude.json for claudex. The install sets `mcpServers.kaimon` (to the
HTTP entry of `kaimon_entry`) and, when `[setup]` chooses `lean` and `lean_project` is set,
`mcpServers.lean-lsp` (`lean_lsp_entry`) in each, and keeps every other byte (`kaimon_files`). The
Kaimon entry holds the
token of ~/.config/kaimon/auth-token as its bearer, as the Antigravity layer's does. Under
agentbox the whole Claude Code process runs inside srt, whose file for `claude` denies reads of the
token file, so no header command could read it at a connection. A new token therefore needs an
install. The file is written through a temporary name with mode 0600 and no backup, because a
backup beside it is outside the sandbox's read deny of the file. The app writes the file at each
start, and the install makes none: a missing file is a warning, and so is a token file that gives
no token. A file that cannot be merged is a refusal: the install leaves that file as it is,
installs the others, and exits with status 2 after its count line. A change that the app writes
between the plan and the write is lost, as for the settings.

Stamp. After the layer, the install writes the stamp: the sources and a digest over their
files. The `SessionStart` hook hooks/install-drift.py computes the digest again at each session
start and compares it, so that a session warns when the installation is behind the sources. The
digest is a function of that hook, not a commit. It covers the paths, the modes and the source
bytes of the plan that the apply installs, before `render_source` rewrites an agent or a skill.
So an uncommitted edit that the apply installed counts, and a source edited while the apply runs
is drift. An edit of the [claude] table is no drift. A stamp that differs is a change, like any
installed file.

THE TRUST. `harness trust [--apply]` marks the research root and every git repository under it
as trusted in `~/.claude.json`, and in `~/.config/claudex/.claude.json` where that file exists:
claudex runs Claude Code with CLAUDE_CONFIG_DIR=~/.config/claudex, where Claude Code keeps its
trust. Claude Code keys workspace trust on the root of the git
repository. A trusted parent folder does not cover a git repository nested inside it, so each
repository raises its own trust dialog. A worktree uses the trust of its main checkout, so
`.worktrees/` needs no entry. A clone under `.scratch/` is a throwaway probe, so it gets no entry
either. No setting pre-trusts a tree; the documented route is
`projects["<root>"].hasTrustDialogAccepted = true`. The user runs the subcommand, because a
session cannot read or write `~/.claude.json`. Run it after a clone: a new repository is
untrusted until then. A running Claude Code writes the file too. So run `harness trust` again
after `--apply`, and if keys are missing again, quit the app and apply again.

THE SETTINGS. The subcommands of `settings` measure ~/.claude/settings.json against real
traffic. They count the permission prompts that a settings file causes, per command.

They read the session transcripts under ~/.claude/projects/. They split each Bash command into
the segments that the permission matcher evaluates. They classify each segment as Claude Code
does: deny, then ask, then allow, then the sandbox auto-allow.

    harness settings surface [--settings F] [--days N] [--head N]
    harness settings compare OLD NEW [--days N]
    harness settings selftest
    harness settings twins [--settings F] [--list allow|ask|deny]

The proposal is a template: `{home}`, `{org}` and the other placeholders take their values
from the private profile (`harness --profile F`). Every subcommand renders a file that holds a
placeholder before it reads it. It generates the network rules from settings/network.toml and
the overlay beside the profile.

`twins` emits the `git -C * <sub>` patterns for a `git` rule set. `-C` precedes the
subcommand, so `Bash(git status *)` never matches `git -C /path status`. The twin goes in the
same list as its plain form; otherwise the flag changes a verdict.

Caveats of the measurement:

  * The matcher expands nothing: no variables, no ~, no symbolic links. `$TMPDIR/x` and
    `/tmp/claude-<pid>/x` are different strings and need different patterns.
  * `autoAllowBashIfSandboxed` is on, so a segment that matches no rule is approved
    automatically, unless one of the commands excluded from the sandbox leads it. Those
    commands fall through to the ordinary handling, so they prompt. The set is read from the
    settings file under analysis, because a hardcoded copy goes stale when the list changes.
  * An `ask` prompts in `default` mode, but goes to the auto-mode classifier in `auto`. This
    script counts the gate, not what a classifier did with it.
  * `rule_matches` reproduces the Bash matcher of Claude Code 2.1.282, read from its binary,
    because `fnmatch` differs from it: a trailing `:*` makes a prefix rule, not a glob; `[`,
    `]` and `?` are literal; a lone trailing ` *` also matches the bare command. Run
    `selftest` after a Claude Code update. It is not established whether the Bash path
    collapses whitespace or ignores case; this module models neither.
"""

import argparse
import collections
import contextlib
import functools
import io
import json
import os
import pathlib
import re
import shlex
import stat
import types
from collections.abc import Collection, Generator, Sequence
from datetime import datetime, timedelta, UTC
from typing import Any, Literal, cast

from harness import REPO, HarnessError, changing, frontends, frontmatter, install, network, outcome
from harness import fmt, jsonio, ownedjson
from harness import profile as render_profile
from harness.jsonio import JsonValue
from harness import sources as neutral
from harness.githooks import research_root
from harness.sources import NEUTRAL

NAME = "claude"
TEMPLATES = ["launchagents/claude-autocommit.plist"]
RESTART = (
    "Restart Claude Code: its installed files changed, and a running session keeps the files it has read."
)

# The Claude Code layer's sources in this repository, each (directory, installed prefix): the
# neutral directories at their own path below ~/.claude/, and adapters/claude/ at its top.
CLAUDE_ADAPTER = REPO / "adapters" / "claude"
CLAUDE_SOURCES = [*((REPO / d, d) for d in NEUTRAL), (CLAUDE_ADAPTER, "")]
# The top-level names of adapters/claude/ that are no source: this adapter's code and its fixtures.
ADAPTER_CODE = {"adapter.py", "fixtures"}
# The installed paths, relative to ~/.claude/, that are rendered with the profile. Every other
# file is copied byte for byte, so a `{home}` in its prose stays as it is.
CLAUDE_TEMPLATES = frozenset()
# The installed paths that no source may hold: the Claude Code settings, which `harness install`
# merges from the settings template (`settings_file`).
CLAUDE_SETTINGS = frozenset({"settings.json", "settings.local.json"})
# The Claude Code name of each neutral tool of frontmatter.TOOLS; the Kaimon tool
# `mcp/kaimon/<tool>` is MCP_PREFIX followed by `<tool>`.
TOOLS = {
    "read": "Read",
    "edit": "Edit",
    "write": "Write",
    "grep": "Grep",
    "glob": "Glob",
    "shell": "Bash",
    "agent": "Agent",
    "web_search": "WebSearch",
    "web_fetch": "WebFetch",
}
MCP_PREFIX = "mcp__kaimon__"
# A model of [claude] that render_source writes as it is into `model:`: a plain YAML scalar that
# reads as this string. Any other model is written as JSON writes a string, a YAML double-quoted
# scalar. A word of YAML_WORDS, which YAML reads as a boolean or null, and a model that holds a
# control character of MODEL_CONTROL exit 2.
MODEL = re.compile(r"[A-Za-z][A-Za-z0-9._\[\]-]*")
YAML_WORDS = {"true", "false", "yes", "no", "on", "off", "y", "n", "null"}
MODEL_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\N{LINE SEPARATOR}\N{PARAGRAPH SEPARATOR}]")

SKIP = {".git", ".scratch", ".worktrees", "node_modules"}

PROJECTS = pathlib.Path.home() / ".claude" / "projects"
LIVE = pathlib.Path.home() / ".claude" / "settings.json"
PROPOSAL = REPO / "settings" / "settings.proposal.json"
PROFILE: str | None = None  # `harness --profile`; None lets the profile module choose


def read_settings(path):
    """A settings file parsed, and rendered with the profile when it holds a placeholder.

    The proposal is a template (`{home}`, `{org}`, …); the live file is its render, with the
    network rules that `network.apply` generates. Every command reads through here, so a proposal
    and a live file compare as the same thing. A file that is missing, cannot be read, or is not
    UTF-8, not JSON (`json_object`) or not a JSON object, or whose `permissions` is not an object,
    exits 2.
    """
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8")
    except FileNotFoundError as e:
        raise HarnessError(f"no settings file at {path}") from e
    except OSError as e:
        raise HarnessError(f"cannot read {path}: {e.strerror}") from e
    except UnicodeDecodeError as e:
        raise HarnessError(f"{path} is not UTF-8: {e.reason} at byte {e.start}") from None
    cfg = json_object(path, text)
    if not isinstance(cfg.get("permissions", {}), dict):
        raise HarnessError(f"{path}: the value of permissions is not a JSON object")
    if render_profile.PLACEHOLDER.search(text):
        profile = render_profile.load(PROFILE)
        cfg = network.apply(render_profile.render_data(cfg, profile), render_profile.network_path(PROFILE))
    return cfg


def json_value(text: str, where: str) -> Any:
    """The JSON value of `text`, of any type, read by `jsonio`; a refusal raises HarnessError, which
    names `where`. Each caller reads the keys of the value as its own code checks them."""
    return jsonio.loads(text, where=where, top=object)


def json_object(path: str | os.PathLike[str], text: str) -> dict[str, Any]:
    """`text`, the contents of the file at `path`, read by `jsonio`; exits 2 when it is nested deeper
    than `jsonio.MAX_DEPTH`, is not JSON that `jsonio` reads (a key twice in one object and `NaN`
    are not), or is not a JSON object."""
    if jsonio.too_deep(text) is not None:
        raise HarnessError(f"{path} is JSON nested too deep: deeper than {jsonio.MAX_DEPTH}")
    try:
        cfg = jsonio.loads(text, where=str(path), top=object)
    except HarnessError as e:
        raise HarnessError(f"{path} is not JSON: {str(e).removeprefix(f'{path}: ')}") from None
    if not isinstance(cfg, dict):
        raise HarnessError(f"{path} is not a JSON object")
    return cfg


# The matcher evaluates each segment of a compound command separately.
SEGMENT = re.compile(r"(?:&&|\|\||;|\||\n)")


def load_rules(path):
    """Return a settings file's Bash patterns as (allow, ask, deny, excluded).

    `excluded` is the leading words of `sandbox.excludedCommands` — the commands the
    sandbox does not confine, which reach the permission layer even when they match no
    rule, so that a missing grant on one of them is a prompt. It is read from the file
    rather than hardcoded, because a hardcoded mirror of a list in the file is a list
    that goes stale without failing.
    """
    cfg = read_settings(path)
    perms = cfg.get("permissions", {})

    def bash_patterns(kind):
        out = []
        for rule in perms.get(kind, []):
            m = re.match(r"^Bash\((.*)\)$", rule)
            if m:
                out.append(m.group(1))
        return out

    excluded = tuple(
        dict.fromkeys(
            pattern.split()[0]
            for pattern in cfg.get("sandbox", {}).get("excludedCommands", [])
            if pattern.split()
        )
    )
    return bash_patterns("allow"), bash_patterns("ask"), bash_patterns("deny"), excluded


def commands(days):
    """Yield every Bash command string issued in the last `days` days."""
    cutoff = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    for path in PROJECTS.rglob("*.jsonl"):
        if path.stat().st_mtime < (datetime.now().timestamp() - days * 86400):
            continue
        with path.open(errors="replace") as fh:
            for line in fh:
                if '"tool_use"' not in line:
                    continue
                try:
                    rec = json_value(line, str(path))
                except HarnessError:
                    continue
                if not isinstance(rec.get("timestamp"), str) or rec["timestamp"] < cutoff:
                    continue
                content = (rec.get("message") or {}).get("content")
                if not isinstance(content, list):
                    continue
                for block in content:
                    if (
                        isinstance(block, dict)
                        and block.get("type") == "tool_use"
                        and block.get("name") == "Bash"
                    ):
                        cmd = (block.get("input") or {}).get("command")
                        if isinstance(cmd, str):
                            yield cmd


def segments(command):
    """Split a command the way the permission matcher does."""
    for raw in SEGMENT.split(command):
        seg = raw.strip().lstrip("(").strip()
        if seg:
            yield seg


ESCAPED_STAR, ESCAPED_BACKSLASH, GLOBSTAR = "\x00S\x00", "\x00B\x00", "\x00G\x00"


@functools.cache
def wildcard_regex(pattern):
    """The regex Claude Code 2.1.282 builds for a Bash wildcard rule."""
    source, text, index = pattern.strip(), "", 0
    while index < len(source):
        if source[index] == "\\" and index + 1 < len(source) and source[index + 1] in "*\\":
            text += ESCAPED_STAR if source[index + 1] == "*" else ESCAPED_BACKSLASH
            index += 2
            continue
        text += source[index]
        index += 1
    stars = text.count("*")
    regex = re.sub(r"[.+?^${}()|[\]\\'\"]", lambda m: "\\" + m.group(), text)
    regex = re.sub(r"/(?:\*\*/)+", GLOBSTAR, regex).replace("*", ".*")
    regex = regex.replace(GLOBSTAR, "/(?:.*/)?").replace(ESCAPED_STAR, r"\*")
    regex = regex.replace(ESCAPED_BACKSLASH, r"\\")
    if regex.endswith(" .*") and stars == 1:
        regex = regex[:-3] + "( .*)?"
    return re.compile(regex, re.S)


def escaped_at(pattern, index):
    """Whether the character at `index` follows an odd run of backslashes."""
    before = pattern[:index]
    return (len(before) - len(before.rstrip("\\"))) % 2 == 1


def unescaped_star(pattern):
    """Whether a pattern holds a `*` that no backslash escapes."""
    return any(char == "*" and not escaped_at(pattern, i) for i, char in enumerate(pattern))


def ends_in_star(pattern):
    """Whether a pattern ends in an unescaped `*`."""
    text = pattern.rstrip()
    return text.endswith("*") and not escaped_at(text, len(text) - 1)


def rule_matches(segment: str, rule: str, kind: str) -> bool:
    """Whether one Bash rule matches one segment, as Claude Code 2.1.282 decides it.

    A rule ending in `:*` is a prefix rule: the segment equals the prefix, or starts with
    it and a space, and the prefix is literal, `*` included. Otherwise a rule with an
    unescaped `*` is a wildcard and anything else is exact. An `ask` or `deny` rule also
    matches the segment behind `xargs `, and so does an `allow` wildcard ending in `*`.
    """
    if "\x00" in segment:
        return False
    parsed = parse_rule(rule)
    if parsed[0] == "prefix":
        command = re.sub(r"[ \t]+", " ", segment)
        return any(command == p or command.startswith(p + " ") for p in parsed[1:])
    if parsed[0] == "wildcard":
        _, plain, via_xargs, star_at_end = parsed
        if plain.fullmatch(segment):
            return True
        if kind == "allow" and not star_at_end:
            return False
        return bool(via_xargs.fullmatch(segment))
    return segment == rule


@functools.cache
def parse_rule(
    rule: str,
) -> (
    tuple[Literal["prefix"], str, str]
    | tuple[Literal["wildcard"], re.Pattern[str], re.Pattern[str], bool]
    | tuple[Literal["exact"]]
):
    """A rule's shape and what `rule_matches` needs for it, computed once per rule."""
    prefix = re.fullmatch(r"(.+):\*", rule)
    if prefix:
        text = re.sub(r"[ \t]+", " ", prefix.group(1))
        return ("prefix", text, "xargs " + text)
    if unescaped_star(rule):
        return ("wildcard", wildcard_regex(rule), wildcard_regex("xargs " + rule), ends_in_star(rule))
    return ("exact",)


def verdict(segment, allow, ask, deny, excluded):
    """Classify one segment: deny, ask, allow, or the sandbox auto-allow.

    `excluded` has no default on purpose: the caller passes the list that came out of
    the settings file it loaded, so the fallthrough cannot be measured against a
    different file's sandbox than the rules it is testing.
    """
    if any(rule_matches(segment, p, "deny") for p in deny):
        return "deny"
    if any(rule_matches(segment, p, "ask") for p in ask):
        return "ask"
    if any(rule_matches(segment, p, "allow") for p in allow):
        return "allow"
    head = segment.split()[0] if segment.split() else ""
    return "ask" if head in excluded else "sandbox"


def survey(rules, cmds):
    """Return (counter by leading word, counter of prompting segment shapes)."""
    allow, ask, deny, excluded = rules
    by_head: collections.Counter[str] = collections.Counter()
    shapes: collections.Counter[str] = collections.Counter()
    for cmd in cmds:
        for seg in segments(cmd):
            if verdict(seg, allow, ask, deny, excluded) != "ask":
                continue
            words = seg.split()
            by_head[words[0]] += 1
            shapes[" ".join(words[:3])] += 1
    return by_head, shapes


def twin(pattern):
    """The `git -C <path>` spelling of a plain `git` pattern, or None."""
    m = re.match(r"^git (?!-C\b)(?!-c\b)(?!--)(\S+)(.*)$", pattern)
    return "git -C * " + m.group(1) + m.group(2) if m else None


def terminal_text(text: str) -> str:
    """Show nonprintable characters as escapes and distinguish literal backslashes."""
    return "".join(
        c if c.isprintable() and c != "\\" else c.encode("unicode_escape").decode("ascii") for c in text
    )


def cmd_surface(args):
    rules = load_rules(args.settings)
    cmds = list(commands(args.days))
    by_head, shapes = survey(rules, cmds)
    print(f"{len(cmds)} Bash calls in the last {args.days} days, {args.settings}")
    print(f"segments reaching a prompt: {sum(by_head.values())}\n")
    for head, n in by_head.most_common():
        print(f"  {n:6d}  {terminal_text(head)}")
    if args.head:
        print("\nmost frequent prompting shapes:")
        for shape, n in shapes.most_common(args.head):
            print(f"  {n:6d}  {terminal_text(shape)}")


def cmd_compare(args):
    cmds = list(commands(args.days))
    before, _ = survey(load_rules(args.old), cmds)
    after, _ = survey(load_rules(args.new), cmds)
    heads = sorted(set(before) | set(after), key=lambda h: -before[h])
    print(f"{len(cmds)} Bash calls in the last {args.days} days\n")
    print(f"  {'':10s} {'before':>8s} {'after':>8s}  {'delta':>8s}")
    for head in heads:
        print(
            f"  {terminal_text(head):10s} {before[head]:8d} {after[head]:8d}  {after[head] - before[head]:+8d}"
        )
    b, a = sum(before.values()), sum(after.values())
    print(f"  {'TOTAL':10s} {b:8d} {a:8d}  {a - b:+8d}")


# (rule, kind, segment, expected). Each is a reading of the 2.1.282 matcher or a probe of
# it on 2026-09-25/26; the probes ran `claude -p` in `default` mode.
MATCHER_CASES = [
    ("git push * :*", "ask", "git push origin :topic", False),  # probed: ran
    ("git push * :*", "ask", "git push * :topic", False),
    ("git push * :**", "ask", "git push origin :topic", True),  # probed: refused
    ("git push * :**", "ask", "git push origin HEAD:refs/heads/x", False),  # probed: ran
    ("git push * [:]*", "ask", "git push origin :topic", False),  # probed: ran
    ("git push * \\:*", "ask", "git push origin :topic", False),  # probed: ran
    ("npm run test:*", "allow", "npm run test", True),
    ("npm run test:*", "allow", "npm run test --watch", True),
    ("npm run test:*", "allow", "npm run testing", False),
    ("npm run test:*", "deny", "xargs npm run test x", True),
    ("git var *", "allow", "git var", True),  # probed 2026-09-26: ran; unmatched, it asked
    ("git status *", "allow", "git status", True),
    ("git status *", "allow", "git statusx", False),
    ("git tag * -d", "ask", "git tag", False),
    ("git tag ?", "allow", "git tag x", False),
    ("git branch -d *", "allow", "git branch -d my-feature", True),
    ("rm -rf *", "deny", "xargs rm -rf x", True),
    ("git status", "allow", "git status --short", False),
]


def matcher_cases():
    """The matcher against the recorded Claude Code cases: (number of cases, number wrong)."""
    wrong = 0
    for rule, kind, segment, expected in MATCHER_CASES:
        got = rule_matches(segment, rule, kind)
        wrong += got != expected
        print(f"{'ok ' if got == expected else 'BAD'}  {kind:5s} Bash({rule}) vs {segment!r}: {got}")
    return len(MATCHER_CASES), wrong


def cmd_selftest(args):
    n, wrong = matcher_cases()
    print(f"\n{n} cases, {wrong} wrong")
    return 1 if wrong else 0


def cmd_twins(args):
    allow, ask, deny, _ = load_rules(args.settings)
    for name, patterns in (("allow", allow), ("ask", ask), ("deny", deny)):
        if args.list and args.list != name:
            continue
        made = [t for t in (twin(p) for p in patterns) if t]
        print(f"# {name} — {len(made)} twins")
        for t in made:
            print(f'"Bash({t})",')
        print()


# The sections of ~/.claude/settings.json that `harness install` merges from the settings
# template. `modelSettings` holds each model's effort and auto-compact window, which the other
# frontends get from models.toml, so the template keeps it too: a value that `/effort` or
# `/autocompact` writes into the live file is replaced by the next install. Everything else in the
# live file belongs to the app and the user — model, env, statusLine — and the install leaves it
# exactly as it found it; it only adds a key of the template that the live file lacks.
OWNED = ("permissions", "hooks", "sandbox", "modelSettings")


LONE_SURROGATE = re.compile(r"[\ud800-\udfff]")


def escaped(text):
    """`text` with each lone surrogate written as its escape, `\\ud800` say, which UTF-8 can encode."""
    return LONE_SURROGATE.sub(lambda m: f"\\u{ord(m[0]):04x}", text)


def dumps(obj, **kwargs):
    """`obj` as JSON text in which no character is escaped but a lone surrogate.

    The default `ensure_ascii=True` would write each non-ASCII character, an em-dash say, as
    `\\u2014`. A lone surrogate stays an escape, because UTF-8 cannot encode it: it comes from a
    `\\ud800` in the JSON text, which JavaScript's `JSON.stringify` writes for one.
    """
    return escaped(json.dumps(obj, ensure_ascii=False, **kwargs))


def section_lines(section: dict[str, Any]) -> list[str]:
    """The lines of the owned sections `section` as JSON with sorted keys, indented by 2, which the
    dry run's diff of settings.json compares."""
    return dumps(section, indent=2, sort_keys=True).splitlines()


def hook_command(command: str, profile: render_profile.Profile, python: str) -> str:
    """The template's hook command `command` rendered with `profile`, word by word, each word
    quoted with `shlex.quote`, so that a path below a home whose name holds a space stays one
    shell word; a command whose program is a `.py` hook or the guard package gets the interpreter
    `python` as its program, so that the hook runs on the Python environment and not on the
    `python3` of the `PATH`. A `||` word stays the shell's operator, unquoted, so that the command
    after it runs when the hook cannot start: the guard's `|| exit 2` blocks the call then."""
    words = [render_profile.render_line(w, profile) for w in shlex.split(command)]
    cut = words.index("||") if "||" in words else len(words)
    program = words[:cut]
    if program[0].endswith((".py", "/.claude/hooks/guard")):
        program = [python, *program]
    return shlex.join(program) + (" || " + shlex.join(words[cut + 1 :]) if cut < len(words) else "")


# The configuration directory of claudex, relative to the home: claudex runs Claude Code with
# CLAUDE_CONFIG_DIR set to it, so Claude Code reads its settings.json there, and links of its
# launcher give the other files of ~/.claude a second name there.
CLAUDEX = ".config/claudex"
# The deny rules that name a settings file below any `.claude` directory, and their twins below
# ~/.config/claudex, which `**/.claude/` does not match.
STARRED_TWINS = {
    "Edit(**/.claude/settings.json)": f"Edit(/{{home}}/{CLAUDEX}/settings.json)",
    "Edit(**/.claude/settings.local.json)": f"Edit(/{{home}}/{CLAUDEX}/settings.local.json)",
}


def claudex_twins(rules: list[str], home: str) -> list[str]:
    """`rules` with the twin below ~/.config/claudex of each rule that names `home`/.claude/ or
    `home`/.claude.json, or that STARRED_TWINS holds, right after that rule; `home` is how the rules
    write the home directory, `/{home}` in a deny rule and `~` in a read deny of the sandbox. A twin
    that the list already holds, a rule of `rules` or a twin added before it, is not added again,
    so no twin appears twice: in the template, the twins of the two rules of STARRED_TWINS equal
    those of the `/{home}/.claude/settings*.json` rules before them. Every other rule gets no twin."""
    held = set(rules)
    out: list[str] = []
    for rule in rules:
        out.append(rule)
        if f"{home}/.claude/" in rule:
            twin = rule.replace(f"{home}/.claude/", f"{home}/{CLAUDEX}/")
        elif f"{home}/.claude.json" in rule:
            twin = rule.replace(f"{home}/.claude.json", f"{home}/{CLAUDEX}/.claude.json")
        else:
            twin = STARRED_TWINS.get(rule)
        if twin is not None and twin not in held:
            out.append(twin)
            held.add(twin)
    return out


def settings_template(
    profile: render_profile.Profile, overlay: str | pathlib.Path, python: str | None = None
) -> dict[str, Any]:
    """The settings template parsed, rendered with `profile` when it holds a placeholder, and with
    the network rules of settings/network.toml and the overlay at `overlay`, as `read_settings`
    renders it. Before the render, `permissions.deny` and `sandbox.filesystem.denyRead` get the
    twins below ~/.config/claudex of their rules on Claude Code's paths (`claudex_twins`), while a
    deny rule still writes the home as `/{home}`; the network's denies come after them. Then each
    command of its `hooks` is rendered by `hook_command`, which `read_settings` does not do, with
    the interpreter `python`, by default the Python environment's (`install.python_interpreter`)."""
    text = PROPOSAL.read_text()
    template = cast("dict[str, Any]", jsonio.loads(text, where=str(PROPOSAL)))
    interpreter: str = install.python_interpreter() if python is None else python
    try:
        permissions, filesystem = template["permissions"], template["sandbox"]["filesystem"]
        permissions["deny"] = claudex_twins(permissions["deny"], "/{home}")
        filesystem["denyRead"] = claudex_twins(filesystem["denyRead"], "~")
        cfg = cast(
            "dict[str, Any]",
            render_profile.render_data(template, profile)
            if render_profile.PLACEHOLDER.search(text)
            else template,
        )
        for event, groups in template.get("hooks", {}).items():
            for i, group in enumerate(groups):
                for j, handler in enumerate(group["hooks"]):
                    cfg["hooks"][event][i]["hooks"][j]["command"] = hook_command(
                        handler["command"], profile, interpreter
                    )
    except (KeyError, TypeError, ValueError) as e:
        raise HarnessError(f"{PROPOSAL}: {e.args[0]}") from e
    return network.apply(cfg, overlay)


def settings_file(root, profile, overlay):
    """The file of the plan for `root`/settings.json, the Claude Code settings: (destination,
    bytes, mode, label, backup, the unified diff of the owned sections and the added keys);
    `overlay` is the path of the network overlay (`settings_template`).

    Each key of OWNED is replaced from the rendered template, or removed when the template lacks
    it. Each other key of the template that the file lacks is added after the file's keys, with
    the template's value, and so is each variable of the template's `env` that the file's `env`
    object lacks; `ownedjson.merged` writes the changed values again and keeps every other byte of
    the file. Owned sections equal to the template's, in a file that holds every key and `env`
    variable of the template, leave the file as it is. A missing file is created with the keys of
    the template, indented by 2, mode 0644. Exits 2, before anything is written, on a file that is
    a symlink, is not a regular file, cannot be read, is not UTF-8 or JSON (`json_object`), is not
    a JSON object, or holds an owned key whose value is not an object. The plan entry and the diff
    header name the file with the home written as `~`, `~/.claude/settings.json` for `root`
    ~/.claude.
    """
    import difflib

    live = cast("pathlib.Path", root / "settings.json")
    label = frontends.home_form(live)
    # One lstat, so that a stat the sandbox denies is "cannot be read" on every Python, never "missing".
    try:
        st = os.lstat(live)
    except FileNotFoundError:
        st = None
    except OSError as e:
        raise HarnessError(f"{live} cannot be read: {e.strerror}") from None
    if st is not None and stat.S_ISLNK(st.st_mode):
        raise HarnessError(f"{live} is a symlink; `harness install` merges the settings into a file only")
    cfg, old = {}, None
    text = ""
    if st is not None:
        if stat.S_ISDIR(st.st_mode):
            raise HarnessError(
                f"{live} is a directory; `harness install` merges the settings into a file only"
            )
        if not stat.S_ISREG(st.st_mode):
            raise HarnessError(
                f"{live} is not a file; `harness install` merges the settings into a file only"
            )
        try:
            old = live.read_bytes()
        except OSError as e:
            raise HarnessError(f"{live} cannot be read: {e.strerror}") from None
        try:
            text = old.decode("utf-8")
        except UnicodeDecodeError as e:
            raise HarnessError(f"{live} is not UTF-8: {e.reason} at byte {e.start}") from None
        cfg = json_object(live, text)
        wrong = [k for k in OWNED if k in cfg and not isinstance(cfg[k], dict)]
        if wrong:
            raise HarnessError(f"{live}: the value of {', '.join(wrong)} is not a JSON object")
    template = settings_template(profile, overlay)
    added = [k for k in template if k not in OWNED and k not in cfg]
    env = cfg.get("env")
    env_added = [k for k in template.get("env", {}) if k not in env] if isinstance(env, dict) else []

    def section(c):
        """The owned sections, the added keys and the added `env` variables of `c`."""
        s = {k: c.get(k) for k in [*OWNED, *added]}
        if env_added:
            s["env"] = {k: c["env"][k] for k in env_added if k in c["env"]}
        return s

    a, b = (section_lines(section(c)) for c in (cfg, template))
    diff = list(difflib.unified_diff(a, b, label, "settings/settings.proposal.json", lineterm=""))
    if diff or old is None:

        def change(merged: dict[str, JsonValue]) -> dict[str, JsonValue]:
            """The owned sections from the template, then its added keys and `env` variables."""
            for key in OWNED:
                if key in template:
                    merged[key] = template[key]
                else:
                    merged.pop(key, None)
            for key in added:
                merged[key] = template[key]
            for key in env_added:
                cast("dict[str, JsonValue]", merged["env"])[key] = template["env"][key]
            return merged

        data = ownedjson.merged(text, change, where=str(live)).encode("utf-8")
    else:
        data = old
    return live, data, 0o644 if old is None else None, label, True, "\n".join(diff)


def stray_warnings():
    """The warnings, [(line, …)], of the permission rules outside ~/.claude/settings.json, which
    a settings round neither proposes nor sees, of each such file that cannot be read, and of each
    `allow`, `ask` or `deny` there that is not a list; a lone surrogate in a line is written as its
    escape.

    "Yes, don't ask again" writes its grant to the settings.local.json of the working
    directory. Such a grant adds to every session started there and can undo a narrowing of the
    template: for example, a local `Bash(gh issue *)` allows `gh issue comment` again after the
    template has narrowed it.
    """
    home = pathlib.Path.home()
    paths = [home / ".claude" / "settings.local.json"]
    for root in (home / "Research", *sorted((home / "Research").glob("*"))):
        paths += [root / ".claude" / "settings.json", root / ".claude" / "settings.local.json"]
    found, warnings = [], []
    for path in paths:
        # stat() in the try, because Path.is_file() raises on Python 3.11 where a directory cannot
        # be searched, and returns False on 3.12 and later. An empty file holds no rule: on Linux,
        # Claude Code's sandbox puts an empty read-only file at a missing settings path that it
        # protects while a sandboxed command runs, and such a placeholder is no settings file to
        # warn about.
        try:
            info = path.stat()
            if not stat.S_ISREG(info.st_mode) or info.st_size == 0:
                continue
            permissions = json_value(path.read_text(encoding="utf-8"), str(path)).get("permissions", {})
            for kind in ("allow", "ask", "deny"):
                rules = permissions.get(kind, [])
                if isinstance(rules, list):
                    found += [(path, kind, rule) for rule in rules]
                else:
                    warnings.append(
                        (
                            escaped(
                                f"{path}: the value of permissions.{kind} is not a list, so its "
                                "rules are not listed"
                            ),
                        )
                    )
        except FileNotFoundError, NotADirectoryError:
            continue
        except (OSError, ValueError, AttributeError, TypeError, HarnessError) as e:
            warnings.append((escaped(f"{path} cannot be read as a settings file: {type(e).__name__}: {e}"),))
    if found:
        warnings.insert(
            0,
            (
                f"{len(found)} permission rule(s) outside ~/.claude/settings.json — fold them into the "
                "settings template or delete them; `harness settings` does not measure them:",
                *(escaped(f"  {path}  {kind}  {rule}") for path, kind, rule in found),
            ),
        )
    return warnings


def run(args):
    """Set the profile for `read_settings`, then run the subcommand of `settings`."""
    global PROFILE
    PROFILE = args.profile
    return args.func(args)


def register(sub: fmt.Subcommands) -> None:
    register_settings(sub)
    changing(
        sub.add_parser(
            "trust",
            help="trust the research root and every repository in it for Claude Code",
            description="Mark the research root and every git repository under it as trusted in "
            "~/.claude.json, and in claudex's ~/.config/claudex/.claude.json where it exists, so "
            "that Claude Code shows no trust dialog. Without --apply it lists the untrusted roots "
            "of each file and exits 1 when there is one; --apply writes the files. Run it outside "
            "a session, which cannot read them.",
        )
    ).set_defaults(run=cmd_trust)


def register_settings(sub):
    top = sub.add_parser(
        "settings",
        help="measure and check the Claude Code settings",
        description="Measure and check the Claude Code settings against the Bash commands of the "
        "recent session transcripts in ~/.claude/projects/. Each subcommand of "
        "`settings` is read-only: it prints a report and changes no file.",
    )
    top.set_defaults(run=run)
    sub = top.add_subparsers(dest="cmd", metavar="<sub>", required=True)

    s = sub.add_parser(
        "surface",
        help="prompt surface of one settings file",
        description="Count the segments of the recent Bash commands that reach a permission prompt "
        "under one settings file, by leading word. Read-only.",
    )
    s.add_argument(
        "--settings",
        default=str(LIVE),
        metavar="F",
        help="the settings file to measure (default: ~/.claude/settings.json)",
    )
    s.add_argument(
        "--days",
        type=int,
        default=5,
        metavar="N",
        help="read the Bash commands of the last N days (default: 5)",
    )
    s.add_argument(
        "--head",
        type=int,
        default=0,
        metavar="N",
        help="also print the N most frequent prompting segments (default: 0, none)",
    )
    s.set_defaults(func=cmd_surface)

    c = sub.add_parser(
        "compare",
        help="prompt surface of two settings files, side by side",
        description="Count the segments of the recent Bash commands that reach a permission prompt "
        "under two settings files, by leading word, side by side and with the difference. "
        "Read-only.",
    )
    c.add_argument("old", help="the settings file before the change")
    c.add_argument("new", help="the settings file after the change")
    c.add_argument(
        "--days",
        type=int,
        default=5,
        metavar="N",
        help="read the Bash commands of the last N days (default: 5)",
    )
    c.set_defaults(func=cmd_compare)

    m = sub.add_parser(
        "selftest",
        help="check the matcher against the recorded Claude Code cases",
        description="Check the Bash matcher of this module against the recorded cases of Claude "
        "Code. Read-only; exits 1 when a case fails. Run it after a Claude Code update.",
    )
    m.set_defaults(func=cmd_selftest)

    t = sub.add_parser(
        "twins",
        help="emit the git -C twins of a rule set",
        description="Print the `git -C * <sub>` twin of each plain `git` rule of a settings file, as "
        "lines for its rule lists: `Bash(git status *)` does not match "
        "`git -C /path status`. Read-only.",
    )
    t.add_argument(
        "--settings",
        default=str(LIVE),
        metavar="F",
        help="the settings file to read (default: ~/.claude/settings.json)",
    )
    t.add_argument(
        "--list",
        choices=("allow", "ask", "deny"),
        help="print the twins of this list only (default: all three)",
    )
    t.set_defaults(func=cmd_twins)


# ---------------------------------------------------------------------------------------------
# The trust


def roots():
    """The research root and every directory under it that holds a `.git` directory."""
    root = os.path.realpath(research_root())
    found = [root]
    for path, dirs, _ in os.walk(root):
        if os.path.isdir(os.path.join(path, ".git")) and path != root:
            found.append(path)
        dirs[:] = [d for d in dirs if d not in SKIP and not os.path.islink(os.path.join(path, d))]
    return sorted(found)


def cmd_trust(args: argparse.Namespace) -> int:
    apply: bool = args.apply
    return outcome(args, trust(pathlib.Path.home(), roots(), apply=apply))


def trust(home: pathlib.Path, found: list[str], *, apply: bool) -> int:
    """The number of (file, root) pairs of `found` without trust, in Claude Code's .claude.json and
    in claudex's, which Claude Code reads under CLAUDE_CONFIG_DIR=~/.config/claudex; with `apply`,
    each pair is trusted. Claude Code's file must exist; claudex's is skipped where it does not."""
    total = 0
    for config, required in ((home / ".claude.json", True), (home / CLAUDEX / ".claude.json", False)):
        label = f"~/{config.relative_to(home).as_posix()}"
        try:
            text = config.read_text(encoding="utf-8")
        except FileNotFoundError as e:
            if required:
                raise HarnessError(f"cannot read {config}: {e.strerror} — run it outside a session") from e
            continue
        except OSError as e:
            raise HarnessError(f"cannot read {config}: {e.strerror} — run it outside a session") from e
        except UnicodeDecodeError as e:
            raise HarnessError(f"{config} is not UTF-8: {e.reason} at byte {e.start}") from None
        projects = json_object(config, text).get("projects", {})
        if not isinstance(projects, dict):
            raise HarnessError(f"{config}: the value of projects is not a JSON object")
        missing = [
            p for p in found if not cast("dict[str, Any]", projects).get(p, {}).get("hasTrustDialogAccepted")
        ]
        for path in missing:
            print(f"{'trust' if apply else 'untrusted'}  {label}  {path}")
        total += len(missing)
        if apply and missing:

            def trusted(merged: dict[str, JsonValue], missing: list[str] = missing) -> dict[str, JsonValue]:
                """Each missing root with `hasTrustDialogAccepted`; every other byte of the file stays."""
                entries = cast("dict[str, JsonValue]", merged.setdefault("projects", {}))
                for path in missing:
                    cast("dict[str, JsonValue]", entries.setdefault(path, {}))["hasTrustDialogAccepted"] = (
                        True
                    )
                return merged

            ownedjson.merge(config, trusted)
    print(f"{total} untrusted" + (", now trusted" if apply and total else ""))
    return total


# ---------------------------------------------------------------------------------------------
# The layer of `harness install`


def tree_agents(profile: render_profile.Profile) -> pathlib.Path:
    """The tree instructions, the directory that the profile key `tree_agents` names."""
    value = profile.tree_agents
    if not pathlib.Path(value).is_absolute():
        raise HarnessError(f"tree_agents: {value!r} is not an absolute path")
    return pathlib.Path(value)


def harness_checkout(profile: render_profile.Profile) -> pathlib.Path:
    """The checkout of this repository that the profile key `harness` names, which the stamp names
    the sources below; this checkout without the key (`profile.load`)."""
    value = profile.harness
    if not pathlib.Path(value).is_absolute():
        raise HarnessError(f"harness: {value!r} is not an absolute path")
    return pathlib.Path(value)


type LayerSource = tuple[pathlib.Path, str, set[str], set[str]]


def claude_sources(profile: render_profile.Profile) -> list[LayerSource]:
    """Each source of ~/.claude/: (directory, installed prefix, top-level names not installed,
    top-level directories whose files are skipped with a SKIP line)."""
    return [
        *((d, prefix, ADAPTER_CODE if d == CLAUDE_ADAPTER else set(), set()) for d, prefix in CLAUDE_SOURCES),
        (REPO / "hooks", "hooks", {"probe.py"}, set()),
        (tree_agents(profile), "", {"README.md"}, {"agents", "hooks"}),
    ]


SOURCE_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


@contextlib.contextmanager
def source_root(directory: pathlib.Path, *, required: bool) -> Generator[int | None]:
    """Open every component from the filesystem root, without following links."""
    label = f"tree_agents: {directory}" if required else str(directory)
    if not directory.is_absolute() or ".." in directory.parts:
        raise HarnessError(f"{label}: expected an absolute source path without '..'")
    with contextlib.ExitStack() as opened:
        component = pathlib.Path(directory.anchor)
        try:
            fd = os.open(component, SOURCE_DIRECTORY)
            opened.callback(os.close, fd)
            for name in directory.parts[1:]:
                component /= name
                fd = os.open(name, SOURCE_DIRECTORY, dir_fd=fd)
                opened.callback(os.close, fd)
        except FileNotFoundError as e:
            if required:
                raise HarnessError(f"{label}: {component} cannot be read: {e.strerror}") from None
            yield None
        except OSError as e:
            raise HarnessError(
                f"{label}: cannot open {component} as a directory without symlinks: {e}"
            ) from None
        else:
            yield fd


def source_entries(
    directory: pathlib.Path, fd: int, rel: pathlib.Path = pathlib.Path()
) -> Generator[tuple[pathlib.Path, int]]:
    """Yield regular-file names and their open parent descriptors; reject other entries."""
    try:
        names = sorted(os.listdir(fd))
    except OSError as e:
        raise HarnessError(f"{directory / rel} cannot be read: {e}") from None
    for name in names:
        if install.hidden(name):
            continue
        child = rel / name
        src = directory / child
        try:
            mode = os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode
        except OSError as e:
            raise HarnessError(f"{src} cannot be read: {e}") from None
        if stat.S_ISDIR(mode):
            try:
                child_fd = os.open(name, SOURCE_DIRECTORY, dir_fd=fd)
            except OSError as e:
                raise HarnessError(f"{src} cannot be read: {e}") from None
            try:
                yield from source_entries(directory, child_fd, child)
            finally:
                os.close(child_fd)
        elif stat.S_ISREG(mode):
            yield child, fd
        else:
            kind = "is a symlink" if stat.S_ISLNK(mode) else "is neither a file nor a directory"
            raise HarnessError(f"{src} {kind}; a source holds files and directories only")


def source_files(directory: pathlib.Path, *, required: bool) -> Generator[tuple[pathlib.Path, int]]:
    with source_root(directory, required=required) as fd:
        if fd is not None:
            yield from source_entries(directory, fd)


def read_source(
    src: pathlib.Path, parent: int, profile: render_profile.Profile, *, template: bool
) -> tuple[bytes, int]:
    """Read and get the mode from the same opened regular file."""
    try:
        fd = os.open(src.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as stream:
            mode = os.fstat(stream.fileno()).st_mode
            if not stat.S_ISREG(mode):
                raise HarnessError(f"{src} is not a regular file")
            if template:
                with io.TextIOWrapper(stream) as reader:
                    data = render_profile.render_template(src, reader.read(), profile).encode()
            else:
                data = stream.read()
        return data, stat.S_IMODE(mode)
    except (OSError, ValueError) as e:
        raise HarnessError(f"{src} cannot be read: {e}") from None


def claude_plan(
    profile: render_profile.Profile,
    sources: Sequence[LayerSource] | None = None,
    templates: Collection[str] | None = None,
) -> list[tuple[str, bytes, int]]:
    """The sorted (installed path, bytes, mode) entries of the Claude Code layer."""
    return [(dst, data, mode) for dst, data, mode, _ in planned_sources(profile, sources, templates)]


def planned_sources(
    profile: render_profile.Profile,
    sources: Sequence[LayerSource] | None = None,
    templates: Collection[str] | None = None,
) -> list[tuple[str, bytes, int, pathlib.Path]]:
    """Plan the Claude Code layer with the source path retained for rendering and diagnostics.

    Skip the configured top-level names and print a SKIP line for each file in a skipped
    directory. Refuse symlinks and unreadable sources, conflicts, and Claude Code settings.
    """
    templates = CLAUDE_TEMPLATES if templates is None else templates
    owner: dict[str, pathlib.Path] = {}
    plan: list[tuple[str, bytes, int, pathlib.Path]] = []
    tree = tree_agents(profile)
    for directory, prefix, skip, skipped in claude_sources(profile) if sources is None else sources:
        with contextlib.closing(source_files(directory, required=directory == tree)) as entries:
            for rel, parent in entries:
                if rel.parts[0] in skip:
                    continue
                if install.fold(rel.parts[0]) in skipped:
                    print(f"SKIP {directory / rel} — agents and hooks install from this repository only")
                    continue
                if directory == CLAUDE_ADAPTER and install.fold(rel.parts[0]) in {*NEUTRAL, "hooks"}:
                    raise HarnessError(
                        f"{directory / rel}: a file of ~/.claude/{install.fold(rel.parts[0])}/ has its source "
                        f"in {install.fold(rel.parts[0])}/ of this repository, not in {directory}"
                    )
                src, dst = directory / rel, pathlib.PurePosixPath(prefix, rel).as_posix()
                if install.fold(dst) in CLAUDE_SETTINGS:
                    raise HarnessError(
                        f"{src}: ~/.claude/{dst} is the Claude Code settings, which `harness install` "
                        "merges from the settings template; no source of this install holds it"
                    )
                if install.fold(dst) in owner:
                    raise HarnessError(
                        f"~/.claude/{dst} has two sources, {owner[install.fold(dst)]} and {src}"
                    )
                owner[install.fold(dst)] = src
                data, mode = read_source(src, parent, profile, template=dst in templates)
                plan.append((dst, data, mode if dst.startswith("hooks/") else 0o644, src))
    return sorted(plan)


def claude_extras(root, plan):
    """The installed files with no source, below each top-level directory that `plan` writes
    into; skills/synced/, a hidden name and the rest of `root` are not searched. A directory
    that cannot be read exits 2."""
    ours = {install.fold(dst) for dst, _, _ in plan}
    extra = []
    for top in sorted({dst.split("/")[0] for dst, _, _ in plan if "/" in dst}):
        if not (root / top).is_dir():
            continue
        for path, dirs, files in os.walk(root / top, onerror=install.unreadable):
            rel = pathlib.Path(path).relative_to(root)
            dirs[:] = sorted(
                d for d in dirs if not install.hidden(d) and (rel / d).as_posix() != "skills/synced"
            )
            extra += [
                pathlib.Path(path, f)
                for f in sorted(files)
                if not install.hidden(f) and install.fold((rel / f).as_posix()) not in ours
            ]
    return extra


def load_models(path: str | pathlib.Path) -> dict[str, str]:
    """{tier: model} of the [claude] table of the models.toml at `path`: exactly the tiers of
    frontmatter.TIERS, each a model with no control character of MODEL_CONTROL that is not a word
    of YAML_WORDS; any other table exits 2 (profile.tier_table, profile.read_models)."""
    tiers = render_profile.tier_table(path, "Claude Code")
    wrong = [t for t in frontmatter.TIERS if MODEL_CONTROL.search(tiers[t]) or tiers[t].lower() in YAML_WORDS]
    if wrong:
        raise HarnessError(
            f"{path}: the tier {', '.join(wrong)} of [claude] is "
            + ", ".join(repr(tiers[t]) for t in wrong)
            + ", which the install does not write "
            "into `model:`: a model holds no control character and is no word that YAML reads "
            "as a boolean or null"
        )
    return tiers


def neutral_source(src):
    """Whether `src` is an agent of agents/ or a SKILL.md of skills/ in this repository, whose
    `model:` and `tools:` `render_source` rewrites."""
    return src.parent == neutral.AGENTS or (src.name == "SKILL.md" and src.parent.parent == neutral.SKILLS)


def render_source(src: pathlib.Path, data: bytes, tiers: dict[str, str] | None) -> bytes:
    """`data`, the bytes of the agent or skill at `src`, with the value of `model:` replaced by its
    model in `tiers`, load_models' table, each `tools:` item by its name in TOOLS, and the
    `cacheTtl:` line indented below a new `experimental:` line; every other byte as it is. A model
    is written bare where MODEL matches it and the source's value is not quoted, else as JSON
    writes it. When `tiers` is None, frontmatter is still validated and `data` is returned
    unrewritten. A value outside the neutral vocabulary exits 2 (frontmatter.parse_file)."""
    fm = frontmatter.parse_file(src, data)
    if tiers is None:
        return data
    lines = data.decode("utf-8").split("\n")
    key = None
    for i in range(1, lines.index("---", 1)):
        line = lines[i]
        item = frontmatter.ITEM_LINE.fullmatch(line)
        if item is None:
            key = line.split(":", 1)[0]
            if key == "model":
                rest = line.split(":", 1)[1]
                value = rest.strip(" ")
                model = tiers[fm.meta["model"]]
                bare = MODEL.fullmatch(model) and not value.startswith('"')
                lines[i] = "model:" + rest.replace(value, model if bare else json.dumps(model), 1)
            elif key == "cacheTtl":
                # Claude Code reads an agent's prompt-cache TTL from `experimental:` alone, and
                # ignores a top-level `cacheTtl:`.
                lines[i] = "experimental:\n  " + line
        elif key == "tools":
            tool = item.group(1).strip(" ")
            name = TOOLS[tool] if tool in TOOLS else MCP_PREFIX + tool.removeprefix(frontmatter.MCP)
            lines[i] = "  - " + item.group(1).replace(tool, name, 1)
    return "\n".join(lines).encode("utf-8")


def kaimon_entry(token: str) -> dict[str, JsonValue]:
    """The user-scope MCP entry of Kaimon: an HTTP server at the URL of the Antigravity layer, with
    `token` as its bearer, as `claude mcp add --transport http --header` writes it."""
    url = frontends.adapter("antigravity").KAIMON_URL
    return {"type": "http", "url": url, "headers": {"Authorization": f"Bearer {token}"}}


def lean_lsp_entry(profile: render_profile.Profile) -> dict[str, JsonValue] | None:
    """The user-scope MCP entry of `lean-lsp` when `[setup]` chooses `lean` and `lean_project` is
    set, else None."""
    if "lean" not in profile.setup.components or not profile.lean_project:
        return None
    return {
        "type": "stdio",
        "command": f"{profile.home}/.local/bin/lean-lsp-mcp",
        "args": [],
        "env": {"LEAN_PROJECT_PATH": profile.lean_project},
    }


def kaimon_files(
    home: pathlib.Path,
    profile: render_profile.Profile | None = None,
) -> tuple[list[tuple[Any, ...]], list[tuple[str, ...]], list[tuple[str, list[str], str]]]:
    """(files, warnings, refused): the file of the plan for each .claude.json, Claude Code's own
    and claudex's, with `mcpServers.kaimon` (when a token exists) and `mcpServers.lean-lsp` (when
    `lean_lsp_entry` gives an entry) set and every other byte kept (antigravity's `merge_mcp`),
    mode 0600, written through a temporary name and with no backup beside it, outside the sandbox's
    read deny of the file. A missing .claude.json is a warning, not a file: Claude Code writes it
    at its first start, and the install makes none. A token file that gives no token is one
    warning. A file that `merge_mcp` refuses is a refusal of the plan: the install leaves that file
    as it is, installs the others, and exits 2 after its count line, so a dry run still prints its
    plan."""
    antigravity = frontends.adapter("antigravity")
    files: list[tuple[Any, ...]] = []
    warnings: list[tuple[str, ...]] = []
    refused: list[tuple[str, list[str], str]] = []
    present: list[tuple[pathlib.Path, str]] = []
    for config, program in ((home / ".claude.json", "claude"), (home / CLAUDEX / ".claude.json", "claudex")):
        label = f"~/{config.relative_to(home).as_posix()}"
        # Only a missing file is missing. A sandbox that hides the file makes lstat fail with
        # EPERM: the file counts as present, and `merge_mcp` names the cause if it is read.
        try:
            config.lstat()
        except FileNotFoundError:
            warnings.append(
                (
                    f"{label} does not exist, so {program} has no Kaimon entry.",
                    f"Start {program} once, then run `harness install` again.",
                )
            )
            continue
        except OSError:
            pass
        present.append((config, label))
    if not present:
        return files, warnings, refused
    lean = lean_lsp_entry(profile) if profile is not None else None
    none = (
        "; the install writes no Kaimon entry into a .claude.json"
        if lean is not None
        else "; the install writes no Kaimon entry into a .claude.json and leaves each as it is"
    )
    token, warning = antigravity.kaimon_token(home, none)
    servers: dict[str, JsonValue] = {}
    if warning is not None:
        warnings.append(warning)
    if token is not None:
        servers["kaimon"] = kaimon_entry(token)
    if lean is not None:
        servers["lean-lsp"] = lean
    if not servers:
        return files, warnings, refused
    for config, label in present:
        try:
            files.append((config, antigravity.merge_mcp(config, servers), 0o600, label))
        except HarnessError as e:
            refused.append((label, ["REFUSED — the Kaimon entry cannot be merged"], str(e)))
    return files, warnings, refused


def plan(ctx: types.SimpleNamespace):
    """The Claude Code layer of `harness install`, as the docstring of this module says. Its
    `rules` are [(installed path, source, bytes)] of each planned file below rules/, for OpenCode,
    oh-my-pi and Antigravity, and its `shared` the [(installed path, rendered bytes, mode)] of each
    file that frontends.shared names, which OpenCode, oh-my-pi and Antigravity copy.

    Exits 2 before anything is written: on a `tree_agents` that is not the absolute path of a
    directory (the profile's loader refuses a profile without the key); on a source that holds
    the Claude Code settings, a symbolic link, an entry that is neither a file nor a directory,
    or a directory or file that cannot be read; on a file of adapters/claude/ below a directory
    that a neutral directory or hooks/ installs; on a path that two sources hold, compared with
    case and Unicode form folded on every platform, as the default macOS volume compares them; on
    an installed path, or a directory above one, that is a symbolic link; and on an installed path
    that is not a readable file below directories."""
    home = pathlib.Path.home()
    root = home / ".claude"
    overlay = render_profile.network_path(ctx.args.profile)
    # The settings go first, so that a new deny rule is in place before the files it protects:
    # Claude Code's, then claudex's, which Claude Code reads under CLAUDE_CONFIG_DIR=~/.config/claudex.
    settings = [
        cast("tuple[Any, ...]", settings_file(r, ctx.profile, overlay)) for r in (root, home / CLAUDEX)
    ]
    kaimon, kaimon_warnings, refused = kaimon_files(home, ctx.profile)
    made = copies(ctx)
    layer_sources, layer, rules, shared = made.sources, made.layer, made.rules, made.shared
    files: list[tuple[Any, ...]] = [*settings, *kaimon, *made.files]
    # The stamp goes after the layer, so that an apply that stops before its end leaves the old one.
    # It is over the source bytes of `layer`, which the hook reads again, not over the rendered ones.
    files.append(
        (
            root / install.STAMP,
            install.stamp_bytes(layer_sources, layer, harness_checkout(ctx.profile)),
            0o644,
            f"~/.claude/{install.STAMP}",
        )
    )
    extra = [
        f"\nEXTRA: {f} is installed and has no source here; the install leaves it.\n"
        f"       To remove it:  rm '{f}'"
        for f in claude_extras(root, layer)
    ]
    warnings = [*kaimon_warnings, *cast("list[tuple[str, ...]]", stray_warnings())]
    return frontends.Plan(
        files=files, warnings=warnings, extra=extra, refused=refused, rules=rules, shared=shared
    )


def copies(ctx: types.SimpleNamespace, *, require_models: bool = True) -> types.SimpleNamespace:
    """The files of the Claude Code layer that its sources give, as `plan` installs them, without
    the settings and the stamp; it reads the sources and nothing below ~/.claude. Its `files` are
    [(destination, rendered bytes, mode, label)], and `rules` and `shared` are those of `plan`, which
    OpenCode, oh-my-pi and Antigravity copy; `sources` and `layer` are `claude_sources` and
    `claude_plan`, for the stamp and the extras of `plan`. When `require_models` is false and
    `models.toml` has no `[claude]` table, `[claude]` models are not loaded, neutral sources are
    still validated with `frontmatter.parse_file`, and their bytes are kept unrendered. It exits 2
    where `claude_plan`, `frontmatter.parse_file`, or the model tables (`load_models`) refuse."""
    root = pathlib.Path.home() / ".claude"
    models = (
        load_models(ctx.models) if require_models or render_profile.read_models(ctx.models).claude else None
    )
    layer_sources = claude_sources(ctx.profile)
    planned = planned_sources(ctx.profile, layer_sources)
    layer = [(dst, data, mode) for dst, data, mode, _ in planned]
    files: list[tuple[Any, ...]] = []
    for dst, data, mode, src in planned:
        files.append(
            (
                root / dst,
                render_source(src, data, models) if neutral_source(src) else data,
                mode,
                f"~/.claude/{dst}",
            )
        )
    rules = [(dst, src, data) for dst, data, _, src in planned if dst.startswith("rules/")]
    rendered = {str(f[0].relative_to(root)): f[1] for f in files}
    shared = [(dst, rendered[dst], mode) for dst, _, mode in layer if frontends.shared(dst)]
    fields: dict[str, object] = {"rules": rules, "shared": shared, "sources": layer_sources, "layer": layer}
    return frontends.Plan(files=files, **fields)
