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
import dataclasses
import errno
import functools
import io
import json
import os
import pathlib
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import types
import unicodedata
from collections.abc import Callable, Collection, Generator, Sequence
from datetime import datetime, timedelta, UTC
from typing import Any, Literal, cast
from unittest import mock

from harness import REPO, HarnessError, changing, frontends, frontmatter, fsutil, install, network, outcome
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


# ---------------------------------------------------------------------------------------------
# The cases of `harness test`

# The installed paths whose source is in this repository: in agents/, skills/, rules/,
# instructions/, commands/ or adapters/claude/. The tree instructions hold
# instructions/research-tree.md and rules/meta-repository.md.
MOVED = [
    "CLAUDE.md",
    "RTK.md",
    "instructions/core.md",
    *(
        f"agents/{a}.md"
        for a in [
            "advisor",
            "arbitrator",
            "changelog-scribe",
            "ci-triage",
            "editor",
            "exhaustive-auditor",
            "julia-branch-verifier",
            "julia-builder",
            "julia-critic",
            "julia-load-doctor",
            "julia-perf-analyst",
            "julia-pr-reviewer",
            "julia-pr-shepherd",
            "julia-test-runner",
            "latex-verifier",
            "literature-scout",
            "part-builder",
            "part-critic",
            "python-branch-verifier",
            "python-builder",
            "python-critic",
            "reader",
            "worker",
            "writer",
        ]
    ),
    "commands/merge-pr.md",
    "commands/review-pr.md",
    *(
        f"rules/{r}.md"
        for r in [
            "changelog",
            "generated-hooks-and-workflows",
            "instruction-files",
            "julia-code",
            "julia-docs",
            "julia-tests",
            "known-issues",
            "lean-code",
            "python-code",
        ]
    ),
    "skills/build-part/SKILL.md",
    "skills/build-part/edges.md",
    "skills/build-part/evidence.md",
    "skills/build-reviewed/SKILL.md",
    *(
        f"skills/{s}/SKILL.md"
        for s in [
            "julia-package-audit",
            "julia-performance",
            "julia-release",
            "julia-surgical-fix",
            "latex-revision",
            "math-verify",
            "plan-parts",
            "wait-what",
            "which-model",
        ]
    ),
    "skills/plan-parts/plan-sections.md",
]


def selftest():
    """The matcher of the settings, then the Claude Code layer of `harness install`, end to end on
    scratch HOMEs."""
    total, wrong = matcher_cases()

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  claude: {label}")

    with tempfile.TemporaryDirectory() as tmp:
        copies_validation_cases(check, pathlib.Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        layer_cases(check, pathlib.Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        trust_cases(check, pathlib.Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        settings_report_cases(check, pathlib.Path(tmp))
    return total, wrong


def copies_validation_cases(check: Callable[[object, str], object], tmp: pathlib.Path) -> None:
    """`copies(ctx, require_models=False)` without `[claude]` validates neutral sources and keeps
    valid neutral sources unrendered."""
    from harness import sources as neutral

    this = sys.modules[__name__]
    agents_dir = tmp / "agents"
    skills_dir = tmp / "skills"
    (skills_dir / "bad").mkdir(parents=True)
    (skills_dir / "good").mkdir(parents=True)
    agents_dir.mkdir()
    bad_skill = skills_dir / "bad" / "SKILL.md"
    bad_skill.write_text('---\nname: x\ndescription: "d"\nmodel: huge\n---\nbody\n', encoding="utf-8")
    good_skill = skills_dir / "good" / "SKILL.md"
    good_bytes = b'---\nname: ok\ndescription: "d"\nmodel: small\n---\nbody\n'
    good_skill.write_bytes(good_bytes)
    models = tmp / "models-no-claude.toml"
    models.write_text(
        re.sub(r"(?ms)^\[claude\]\n.*?(?=^\[|\Z)", "", (REPO / "examples" / "models.toml").read_text()),
        encoding="utf-8",
    )
    prof = render_profile.load(REPO / "examples" / "profile.toml")
    ctx = types.SimpleNamespace(profile=prof, models=models)

    def fake_sources(_profile: object) -> list[tuple[pathlib.Path, str]]:
        return [(tmp, "")]

    def bad_planned(_profile: object, _sources: object) -> list[tuple[str, bytes, int, pathlib.Path]]:
        return [("skills/bad/SKILL.md", bad_skill.read_bytes(), 0o644, bad_skill)]

    def good_planned(_profile: object, _sources: object) -> list[tuple[str, bytes, int, pathlib.Path]]:
        return [("skills/good/SKILL.md", good_bytes, 0o644, good_skill)]

    with (
        mock.patch.object(this, "claude_sources", fake_sources),
        mock.patch.object(this, "planned_sources", bad_planned),
        mock.patch.object(neutral, "AGENTS", agents_dir),
        mock.patch.object(neutral, "SKILLS", skills_dir),
    ):
        err: str | None = None
        try:
            copies(ctx, require_models=False)
        except HarnessError as e:
            err = str(e)
    check(
        err is not None and str(bad_skill) in err and "huge" in err,
        f"copies(require_models=False) without [claude] refuses skill with model: huge: {err!r}",
    )
    with (
        mock.patch.object(this, "claude_sources", fake_sources),
        mock.patch.object(this, "planned_sources", good_planned),
        mock.patch.object(neutral, "AGENTS", agents_dir),
        mock.patch.object(neutral, "SKILLS", skills_dir),
    ):
        made = copies(ctx, require_models=False)
    check(
        made.shared == [("skills/good/SKILL.md", good_bytes, 0o644)],
        f"copies(require_models=False) without [claude] keeps valid neutral skill unrendered: {made.shared!r}",
    )


def settings_report_cases(check: Callable[[object, str], object], tmp: pathlib.Path) -> None:
    """Read a scratch JSONL transcript through both settings reports."""
    projects = tmp / "projects"
    projects.mkdir()
    record = {
        "timestamp": datetime.now(UTC).isoformat(),
        "message": {
            "content": [
                {"type": "tool_use", "name": "Bash", "input": {"command": command}}
                for command in ("hé\x1b arg\x9b", r"hé\x1b clean", "git status")
            ]
        },
    }
    (projects / "session.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
    old, new = tmp / "old.json", tmp / "new.json"
    old.write_text('{"permissions": {"ask": ["Bash(*)"]}}', encoding="utf-8")
    new.write_text(json.dumps({"permissions": {"ask": ["Bash(hé\x1b *)"]}}), encoding="utf-8")
    surface, compare = io.StringIO(), io.StringIO()
    with mock.patch.object(sys.modules[__name__], "PROJECTS", projects):
        with contextlib.redirect_stdout(surface):
            cmd_surface(argparse.Namespace(days=1, settings=old, head=3))
        with contextlib.redirect_stdout(compare):
            cmd_compare(argparse.Namespace(days=1, old=old, new=new))
    rows = [line.split() for line in compare.getvalue().splitlines()]
    check(
        surface.getvalue().splitlines()[1:]
        == [
            "segments reaching a prompt: 3",
            "",
            r"       1  hé\x1b",
            r"       1  hé\\x1b",
            "       1  git",
            "",
            "most frequent prompting shapes:",
            r"       1  hé\x1b arg\x9b",
            r"       1  hé\\x1b clean",
            "       1  git status",
        ],
        "settings surface escapes transcript labels and shapes",
    )
    check(
        set(map(tuple, rows[3:]))
        == {
            (r"hé\x1b", "1", "1", "+0"),
            (r"hé\\x1b", "1", "0", "-1"),
            ("git", "1", "0", "-1"),
            ("TOTAL", "3", "1", "-2"),
        },
        "settings compare escapes labels and keeps counts for the original commands",
    )


def trust_cases(check: Callable[[object, str], object], home: pathlib.Path) -> None:
    """`trust` on a scratch HOME: no ~/.claude.json exits 2; claudex's file is skipped where it does
    not exist and read where it does, so a root that only claudex lacks counts; --apply trusts each
    missing root in each file and keeps every other key; a second run counts 0."""
    roots_ = ["/r", "/r/Packages/A"]

    def run(*, apply: bool) -> tuple[int | str, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                return trust(home, roots_, apply=apply), out.getvalue()
            except HarnessError as e:
                return str(e), out.getvalue()

    n, _ = run(apply=False)
    check(isinstance(n, str) and f"{home}/.claude.json" in n, f"without ~/.claude.json, trust raises: {n!r}")

    claude, claudex = home / ".claude.json", home / CLAUDEX / ".claude.json"
    all_trusted = {"projects": {r: {"hasTrustDialogAccepted": True} for r in roots_}}
    claude.write_text(json.dumps(all_trusted))
    n, out = run(apply=False)
    check(
        n == 0 and not claudex.exists(), f"without claudex's file, it is skipped and not made: {n!r} {out!r}"
    )

    claudex.parent.mkdir(parents=True)
    claudex.write_text(json.dumps({"userID": "u", "projects": {"/r": {"hasTrustDialogAccepted": True}}}))
    n, out = run(apply=False)
    check(
        n == 1 and "untrusted  ~/.config/claudex/.claude.json  /r/Packages/A" in out,
        f"a root that only claudex's file lacks counts, labelled with that file: {n!r} {out!r}",
    )
    n, out = run(apply=True)
    data = jsonio.loads(claudex.read_text(), where="claudex")
    check(
        n == 1
        and data.get("userID") == "u"
        and data.get("projects") == all_trusted["projects"]
        and jsonio.loads(claude.read_text(), where="claude") == all_trusted,
        f"--apply trusts the root in claudex's file and keeps its other keys: {n!r} {claudex.read_text()!r}",
    )
    n, out = run(apply=False)
    check(n == 0 and out.strip() == "0 untrusted", f"a second run counts 0: {n!r} {out!r}")


def layer_cases(check, tmp):
    """One case per decided edge of the Claude Code layer; `check(ok, label)` counts each."""
    from harness import sources as neutral
    from harness.install_cases import RULE_HEAD, Scratch

    this = sys.modules[__name__]
    scratch = Scratch(check, tmp)
    scratch = cast("Any", scratch)
    fresh, run, case, refused, tail, mode = (
        scratch.fresh,
        scratch.run,
        scratch.case,
        scratch.refused,
        scratch.tail,
        scratch.mode,
    )
    hooks = sorted(f.name for f in (REPO / "hooks").iterdir() if f.is_file() and f.name != "probe.py")

    # A scratch source holds no agent that a council could copy, so its model tables have none.
    no_council = tmp / "models-no-council.toml"
    no_council.write_text(
        re.sub(
            r"(?ms)^(?:julia|python)-critic = \[$.*?^\]\n",
            "",
            (REPO / "examples" / "models.toml").read_text(),
        )
    )

    def inproc(
        base: pathlib.Path,
        source: pathlib.Path | None,
        *,
        apply: bool = False,
        templates: Collection[str] | None = None,
        models: pathlib.Path | None = None,
    ) -> tuple[int, str]:
        """`harness install` in this process, as `run` does, with `source`, when given, as the one
        source in this repository, which mirrors ~/.claude/, and its `skill-sections/` as the skill
        sections of OpenCode and oh-my-pi, `models` (or the example model tables with no
        council), and `templates`, when given, as CLAUDE_TEMPLATES; (exit status, output)."""
        out = io.StringIO()
        models_arg = str(models) if models is not None else str(cast("pathlib.Path", no_council))
        args = argparse.Namespace(
            profile=str(base / "profile.toml"), models=models_arg, apply=apply, force=False
        )
        with contextlib.ExitStack() as stack:
            stack.enter_context(
                mock.patch.dict(
                    os.environ,
                    HOME=str(base / "home"),
                    OPENCODE_CONFIG_DIR=str(base / "opencode"),
                    RESEARCH_HARNESS_PYTHON=str(base / "python"),
                    PI_CODING_AGENT_DIR=str(base / "omp"),
                )
            )
            stack.enter_context(mock.patch.object(install, "JULIA_ENV", base / "julia"))
            if source is not None:
                stack.enter_context(mock.patch.object(this, "CLAUDE_SOURCES", [(source, "")]))
                stack.enter_context(mock.patch.object(neutral, "AGENTS", source / "agents"))
                stack.enter_context(mock.patch.object(neutral, "SKILLS", source / "skills"))
                # The skill sections of OpenCode and oh-my-pi are those of the source too: a section
                # whose skill the install does not copy stops the install.
                for frontend in ("opencode", "omp"):
                    stack.enter_context(
                        mock.patch.object(
                            frontends.adapter(frontend),
                            "SKILL_SECTIONS",
                            source / "skill-sections",
                        )
                    )
            if templates is not None:
                stack.enter_context(mock.patch.object(this, "CLAUDE_TEMPLATES", frozenset(templates)))
            stack.enter_context(contextlib.redirect_stdout(out))
            try:
                code = install.cmd_install(args)
            except HarnessError as e:
                code = 2
                out.write(f"\n{e}")
        return code, out.getvalue()

    # The layout, byte for byte, the modes, and a second dry run after the apply. The code of this
    # adapter, adapters/claude/adapter.py, is not installed.
    base, claude, tree = fresh(["instructions/research-tree.md", "rules/tool.sh", "README.md"])
    (tree / "rules" / "tool.sh").chmod(0o755)
    code, text = run(base, "--apply")
    # The cases below read the files that this install writes: a failed one leaves them unwritten.
    if code != 0:
        check(
            False,
            f"the setup install --apply of the layer cases exits {code}: {tail(text)!r}; "
            f"the layer cases after it do not run",
        )
        return
    again, text2 = run(base)
    case(
        lambda: code == 0 and again == 0,
        f"after an --apply, a second dry run exits 0: {code}, {again}, {tail(text2)}",
    )
    case(
        lambda: (
            all((claude / "hooks" / h).read_bytes() == (REPO / "hooks" / h).read_bytes() for h in hooks)
            and not (claude / "hooks" / "probe.py").exists()
            and not (claude / "README.md").exists()
            and (claude / "rules" / "tool.sh").is_file()
            and not (claude / "adapter.py").exists()
            and "adapter.py" not in text + text2
        ),
        "hooks/ installs into hooks/, the tree instructions at their own path; probe.py, README.md and "
        "adapters/claude/adapter.py do not",
    )
    case(
        lambda: (
            (claude / "instructions" / "research-tree.md").read_bytes()
            == (tree / "instructions" / "research-tree.md").read_bytes()
        ),
        "a file that is not a template and holds {home} is copied byte for byte",
    )
    case(
        lambda: (
            all(mode(claude / "hooks" / h) == mode(REPO / "hooks" / h) for h in hooks)
            and mode(claude / "rules" / "tool.sh") == 0o644
        ),
        "a hook keeps its source's mode, and every other file is installed 0644",
    )
    if (claude / "hooks" / hooks[0]).is_file():
        (claude / "hooks" / hooks[0]).chmod(0o644)
    code, text = run(base)
    case(
        lambda: code == 1 and f"~/.claude/hooks/{hooks[0]}" in text and "MODE" in text,
        f"a hook whose mode alone differs is a change: {code}, {tail(text)}",
    )

    # The neutral vocabulary: the Claude Code renders of two agents are the installed files of
    # 2f31fee, byte for byte, and every agent and skill differs from its source in the value of
    # `model:`, the `tools:` items and the place of `cacheTtl:` alone.
    example = load_models(REPO / "examples" / "models.toml")
    for name in ["julia-builder", "literature-scout"]:
        src = REPO / "agents" / f"{name}.md"
        case(
            lambda: (
                render_source(src, src.read_bytes(), example)
                == (CLAUDE_ADAPTER / "fixtures" / f"{name}.md").read_bytes()
            ),
            f"the Claude Code render of agents/{name}.md is fixtures/{name}.md, the installed file of 2f31fee",
        )
    quoted = tmp / "quoted.md"
    quoted.write_text('---\nname: q\ndescription: "d"\nmodel: "large"\n---\nbody\n')
    case(
        lambda: (
            render_source(quoted, quoted.read_bytes(), example)
            == b'---\nname: q\ndescription: "d"\nmodel: "opus"\n---\nbody\n'
        ),
        'a quoted `model: "large"` renders as the quoted model, `model: "opus"`',
    )
    ttl = tmp / "ttl.md"
    ttl.write_text('---\nname: t\ndescription: "d"\ncacheTtl: 1h\nmodel: small\n---\ncacheTtl: 1h\n')
    case(
        lambda: (
            render_source(ttl, ttl.read_bytes(), example)
            == b'---\nname: t\ndescription: "d"\nexperimental:\n  cacheTtl: 1h\nmodel: haiku\n---\ncacheTtl: 1h\n'
        ),
        "`cacheTtl: 1h` renders below a new `experimental:` line, and the same text in the body stays",
    )
    case(
        lambda: sorted(TOOLS) == sorted(frontmatter.TOOLS),
        f"TOOLS maps exactly the neutral tools of frontmatter.TOOLS: {sorted(set(TOOLS) ^ set(frontmatter.TOOLS))}",
    )
    base, claude, tree = fresh()
    code, text = run(base, "--apply")

    def changed_lines(src: pathlib.Path) -> list[tuple[str, str]]:
        """The lines in which the installed copy of `src` differs from it, as (source, installed),
        and a last pair ("line count", "<source> != <installed>") where the line counts differ.
        An installed `experimental:` line and the line after it count as one line."""
        old = src.read_text().split("\n")
        new = (claude / src.relative_to(REPO)).read_text().replace("\nexperimental:\n", "\nexperimental:\0")
        new = [line.replace("\0", "\n") for line in new.split("\n")]
        count = [("line count", f"{len(old)} != {len(new)}")] * (len(old) != len(new))
        return [(a, b) for a, b in zip(old, new) if a != b] + count

    names = set(TOOLS.values())
    wrong = {
        str(src.relative_to(REPO)): [
            (a, b)
            for a, b in changed_lines(src)
            if not (
                re.fullmatch(r"model: (large|medium|small)", a)
                and b == f"model: {example[a[len('model: ') :]]}"
            )
            and not (
                re.fullmatch(r"  - [a-z_]+|  - mcp/kaimon/\w+", a)
                and (b[4:] in names or b[4:].startswith(MCP_PREFIX))
            )
            and not (a.startswith("cacheTtl:") and b == "experimental:\n  " + a)
        ]
        for src in neutral.listing()
    }

    def owed(src):
        """The number of lines that the render changes in `src`: its `model:`, its `tools:` items and
        its `cacheTtl:`."""
        meta = frontmatter.parse_file(src).meta
        return ("model" in meta) + len(meta.get("tools", [])) + ("cacheTtl" in meta)

    # Each `model:`, each `tools:` item and each `cacheTtl:` of a source changes, so a source
    # installed as it is fails.
    unchanged = [
        str(src.relative_to(REPO)) for src in neutral.listing() if len(changed_lines(src)) != owed(src)
    ]
    case(
        lambda: (
            code == 0
            and len(wrong) > 25
            and not any(wrong.values())
            and not unchanged
            and any(s.name == "SKILL.md" and changed_lines(s) for s in neutral.listing())
        ),
        f"every agent and skill is installed with its `model:` mapped by [claude], its `tools:` items by TOOLS "
        f"and its `cacheTtl:` below `experimental:`, and every other byte as in its source: {code}, "
        f"{[(k, v) for k, v in wrong.items() if v][:3]}, "
        f"not rewritten: {unchanged}",
    )

    # [claude] is required, with exactly the three tiers, each a model; any other table exits 2 and
    # writes nothing.
    text0 = (REPO / "examples" / "models.toml").read_text()
    for label, models_text in [
        ("no [claude] table", re.sub(r'(?m)^\[claude\]\n(?:\w+ = "\w+"\n)+', "", text0)),
        ("no small tier in [claude]", text0.replace('small = "haiku"\n', "", 1)),
        ("a blank tier in [claude]", text0.replace('small = "haiku"\n', 'small = " "\n', 1)),
        ("a tier that is a number in [claude]", text0.replace('small = "haiku"\n', "small = 5\n", 1)),
        ("a fourth key in [claude]", text0.replace('small = "haiku"\n', 'small = "haiku"\nhuge = "x"\n', 1)),
        # A newline or another control character, and a word that YAML reads as a boolean or null.
        *(
            (f"the model {value} in [claude]", text0.replace('small = "haiku"\n', f'small = "{value}"\n', 1))
            for value in [
                r"haiku\npermissionMode: bypassPermissions",
                r"hai\tku",
                r"haiku\r",
                r"haiku\u0007",
                *(r"haiku\u%04x" % c for c in (0x7F, 0x85, 0x2028, 0x2029)),
                "null",
                "Yes",
            ]
        ),
    ]:
        base, claude, tree = fresh(["rules/x.md"])
        models = base / "models.toml"
        models.write_text(models_text)
        code, text = run(base, "--apply", models=models)
        case(
            lambda: (
                models_text != text0
                and refused(code, text)
                and str(models) in text
                and "[claude]" in text
                and not (claude / "rules").exists()
                and not (base / "opencode" / "opencode.jsonc").exists()
            ),
            f"a models.toml with {label} exits 2, names the file and [claude], and writes nothing: "
            f"{code}, {tail(text)}",
        )

    # A model of [claude] loads, a Bedrock and a Vertex model ID among them, and the rendered agent's
    # `model:` reads as that string: a plain YAML scalar of MODEL, else a YAML double-quoted scalar
    # with JSON's escapes, also for a source whose value is quoted.
    def model_line(src, models):
        """The `model:` line of the agent `src` rendered with the [claude] table of `models`, or the
        error that the load or the render raises."""
        try:
            return render_source(src, src.read_bytes(), load_models(models)).decode().split("\n")[3]
        except (HarnessError, OSError, ValueError, KeyError, IndexError) as e:
            # a refusal is the case's failure, not the end of `harness test`
            return f"raised {type(e).__name__}: {e}"

    agent = tmp / "agent-small.md"
    agent.write_text('---\nname: a\ndescription: "d"\nmodel: small\n---\nbody\n')
    for value in [
        "opus",
        "claude-opus-4-1",
        "claude-3.5-haiku",
        "opus[1m]",
        "inherit",
        "us.anthropic.claude-opus-4-1-20250805-v1:0",
        "claude-opus-4-1@20250805",
        "a: b",
        "haiku #1",
        " haiku",
        "haiku ",
        "[haiku]",
        'hai"ku',
        "hai\\ku",
        "1",
        "-haiku",
        "hai ku",
        "modèle",
    ]:
        models = tmp / "models-value.toml"
        models.write_text(text0.replace('small = "haiku"\n', f"small = {json.dumps(value)}\n", 1))

        line = model_line(agent, models)
        written = line.removeprefix("model: ")
        case(
            lambda: (
                load_models(cast("pathlib.Path", models))["small"] == value
                and line.startswith("model: ")
                and (
                    written == value
                    if MODEL.fullmatch(value)
                    else written[:1] == '"' and json_value(written, "the model line") == value
                )
            ),
            f"the model {value!r} of [claude] loads, and the rendered `model:` reads as it: {line!r}",
        )
    agent.write_text('---\nname: a\ndescription: "d"\nmodel: "small"\n---\nbody\n')
    models.write_text(
        text0.replace('small = "haiku"\n', 'small = "us.anthropic.claude-opus-4-1-20250805-v1:0"\n', 1)
    )
    line = model_line(agent, models)
    case(
        lambda: line == 'model: "us.anthropic.claude-opus-4-1-20250805-v1:0"',
        f'a quoted `model: "small"` renders a Bedrock model ID quoted once: {line!r}',
    )

    # A source with a value outside the neutral vocabulary exits 2, names the file, and writes nothing.
    for rel, lines in [
        ("agents/x.md", "model: opus"),
        ("agents/x.md", "tools:\n  - Read"),
        ("agents/x.md", "tools:\n  - mcp/kaimon/*"),
        ("skills/x/SKILL.md", "model: opus"),
    ]:
        base, claude, tree = fresh(["rules/x.md"])
        source = base / "claude"
        (source / rel).parent.mkdir(parents=True)
        (source / "skills").mkdir(exist_ok=True)
        (source / rel).write_text(f'---\nname: x\ndescription: "d"\n{lines}\n---\nbody\n')
        code, text = inproc(base, source, apply=True)
        case(
            lambda: (
                refused(code, text)
                and str(source / rel) in text
                and not (claude / rel).exists()
                and not (claude / "rules").exists()
                and not (base / "opencode" / "opencode.jsonc").exists()
            ),
            f"{rel} with {lines!r} exits 2, names the file and writes nothing: {code}, {tail(text)}",
        )

    # A non-Claude setup omitting [claude] in models.toml still validates neutral skill frontmatter.
    base, claude, tree = fresh(["rules/x.md"])
    profile_path = base / "profile.toml"
    ptext = profile_path.read_text()
    head = ptext[: ptext.index("\n[setup]\n")] + "\n"
    profile_path.write_text(head + '[setup]\nfrontends = ["opencode"]\ncomponents = []\n')
    no_claude_models = base / "models-no-claude.toml"
    no_claude_models.write_text(
        re.sub(
            r"(?ms)^\[claude\]\n.*?(?=^\[|\Z)",
            "",
            re.sub(
                r"(?ms)^(?:julia|python)-critic = \[$.*?^\]\n",
                "",
                (REPO / "examples" / "models.toml").read_text(),
            ),
        )
    )
    source = base / "claude"
    bad_skill = source / "skills" / "x" / "SKILL.md"
    bad_skill.parent.mkdir(parents=True)
    bad_skill.write_text('---\nname: x\ndescription: "d"\nmodel: huge\n---\nbody\n')
    code, text = inproc(base, source, apply=True, models=no_claude_models)
    case(
        lambda: (
            refused(code, text)
            and str(bad_skill) in text
            and "huge" in text
            and not (base / "opencode" / "opencode.jsonc").exists()
        ),
        f"a non-Claude setup without [claude] still refuses skills/x/SKILL.md with model: huge: "
        f"{code}, {tail(text)}",
    )

    # A file with no source, in a directory the install writes, is EXTRA; nothing else is.
    base, claude, tree = fresh(["skills/mine/SKILL.md"])
    run(base, "--apply")
    # skills/other/ holds no installed file and no SKILL.md, so it is searched and is no skill.
    for rel in [
        "hooks/old.py",
        "skills/other/notes.md",
        "hooks/.hidden",
        "hooks/.claude/.cc-writes/x",
        "skills/synced/s/SKILL.md",
        "projects/p.jsonl",
    ]:
        (claude / rel).parent.mkdir(parents=True, exist_ok=True)
        (claude / rel).write_text("x\n")
    sourceless = [claude / "hooks" / "old.py", claude / "skills" / "other" / "notes.md"]
    code, text = run(base)
    applied, text2 = run(base, "--apply")
    extra = [[l for l in t.splitlines() if "EXTRA" in l] for t in (text, text2)]
    case(
        lambda: (
            code == 0
            and applied == 0
            and all(len(e) == 2 and all(str(f) in " ".join(e) for f in sourceless) for e in extra)
            and all(f"rm '{f}'" in t for f in sourceless for t in (text, text2))
            and all(f.is_file() for f in sourceless)
        ),
        "an installed file with no source is EXTRA, with its removal, not counted and not removed by an --apply; "
        "a hidden name, skills/synced/ and a directory the layer does not write are not: "
        f"{code}, {applied}, {extra}",
    )

    # A directory that cannot be read below a top-level directory the layer writes into exits 2,
    # before anything is written.
    base, claude, tree = fresh(["rules/x.md"])
    (claude / "rules" / "sub").mkdir(parents=True)
    (claude / "rules" / "sub").chmod(0)
    code, text = run(base, "--apply")
    (claude / "rules" / "sub").chmod(0o755)
    case(
        lambda: (
            refused(code, text)
            and str(claude / "rules" / "sub") in text
            and not (claude / "rules" / "x.md").exists()
            and not (base / "opencode" / "opencode.jsonc").exists()
        ),
        f"an installed directory that cannot be read exits 2 and writes nothing: {code}, {tail(text)}",
    )

    # A path in both sources, also when the names differ in case or in Unicode form only:
    # ~/.claude is on a volume that folds both, where they are one installed file. The Julia
    # environment is stale, so that a write of it before the check shows.
    nfc, nfd = (unicodedata.normalize(form, "é.md") for form in ("NFC", "NFD"))
    for mine, name in (("x.md", "x.md"), ("x.md", "X.md"), (nfc, nfd)):
        base, claude, tree = fresh([f"rules/{name}"])
        source = base / "claude"
        (source / "rules").mkdir(parents=True)
        (source / "rules" / mine).write_text("x\n")
        (base / "julia" / "Project.toml").write_text("stale\n")
        code, text = inproc(base, source, apply=True)
        case(
            lambda: (
                refused(code, text)
                and "two sources" in text
                and str(source / "rules" / mine) in text
                and str(tree / "rules" / name) in text
                and not (claude / "rules").exists()
                and not (claude / "hooks").exists()
                and not (base / "opencode" / "opencode.jsonc").exists()
                and (base / "julia" / "Project.toml").read_text() == "stale\n"
            ),
            f"a path in both sources, as rules/{mine} and rules/{ascii(name)[1:-1]}, exits 2, names both and "
            f"writes nothing: {code}, {tail(text)}",
        )

    # A source at prefix "" mirrors ~/.claude/, a path in it and in the tree instructions exits 2,
    # and a file that the install lists as a template is rendered with the profile.
    base, claude, tree = fresh(["rules/x.md"])
    source = base / "claude"
    for name in ["rules/julia-code.md", "rules/t.md"]:
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        (source / name).write_text(f"{RULE_HEAD}{name}: written at {{home}}\n")
    code, text = inproc(base, source, apply=True, templates={"rules/t.md"})
    home = render_profile.load(base / "profile.toml").home
    case(
        lambda: (
            code == 0
            and (claude / "rules" / "julia-code.md").read_bytes()
            == (source / "rules" / "julia-code.md").read_bytes()
            and (claude / "rules" / "t.md").read_text() == f"{RULE_HEAD}rules/t.md: written at {home}\n"
            and not (claude / "claude").exists()
        ),
        f'a source at prefix "" installs at its own path, and a template is rendered with the profile: '
        f"{code}, {tail(text)}",
    )
    case(
        lambda: (
            (base / "omp" / "rules" / "t.md").read_text()
            == '---\nglobs: ["**/*.x"]\ndescription: "A rule of the scratch tree."\n---\n'
            + f"rules/t.md: written at {home}\n"
        ),
        "oh-my-pi's copy of a template rule is rendered with the profile too",
    )
    (source / "rules" / "x.md").write_text("x\n")
    code, text = inproc(base, source)
    case(
        lambda: code == 2 and str(source / "rules" / "x.md") in text and str(tree / "rules" / "x.md") in text,
        f"a path in a source of this repository and in the tree instructions exits 2 and names both: {code}, {tail(text)}",
    )

    # The same on the sources of this repository as they are: a neutral directory at its own
    # prefix, at one depth and at two, also when the names differ in case, and adapters/claude/.
    for name, mine in [
        ("rules/julia-code.md", "rules/julia-code.md"),
        ("rules/Julia-Code.md", "rules/julia-code.md"),
        ("skills/build-part/SKILL.md", "skills/build-part/SKILL.md"),
        ("RTK.md", "adapters/claude/RTK.md"),
    ]:
        base, claude, tree = fresh([name])
        code, text = run(base)
        case(
            lambda: (
                refused(code, text)
                and "two sources" in text
                and str(REPO / mine) in text
                and str(tree / name) in text
            ),
            f"{name} in the tree instructions and {mine} in this repository exit 2 and name both: {code}, {tail(text)}",
        )

    # A file of adapters/claude/ below a directory that another source of this repository installs
    # exits 2, at any depth and in any case: the neutral directories and hooks/ are the only sources
    # of those paths, and OpenCode and oh-my-pi render their agents from agents/ alone.
    def adapter(rel, also=(), apply=False):
        """The install, an --apply under `apply`, with a scratch adapters/claude/ that holds `rel`,
        and the files `also`, beside the repository's own neutral directories; (exit status,
        output, the scratch file)."""
        base, _, _ = fresh()
        source = base / "adapter"
        for name in (rel, *also):
            (source / name).parent.mkdir(parents=True, exist_ok=True)
            (source / name).write_text("x\n")
        layer = [(d, p) for d, p in CLAUDE_SOURCES if d != CLAUDE_ADAPTER] + [(source, "")]
        with (
            mock.patch.object(this, "CLAUDE_ADAPTER", source),
            mock.patch.object(this, "CLAUDE_SOURCES", layer),
        ):
            return *inproc(base, None, apply=apply), source / rel

    for rel in [
        "agents/x.md",
        "Agents/x.md",
        "skills/s/SKILL.md",
        "skills/s/t/x.md",
        "rules/x.md",
        "instructions/x.md",
        "commands/x.md",
        "hooks/x.sh",
    ]:
        code, text, src = adapter(rel)
        case(
            lambda: (
                refused(code, text) and f"{src}: a file of ~/.claude/{rel.split('/')[0].lower()}/" in text
            ),
            f"adapters/claude/{rel} exits 2 and names the directory it belongs in: {code}, {tail(text)}",
        )
    # The code of the adapter and its fixtures are not sources: the dry run lists neither.
    code, text, src = adapter("agents.md", also=["adapter.py", "fixtures/x.md", "fixtures/agents/y.md"])
    case(
        lambda: (
            code == 1
            and "~/.claude/agents.md" in text
            and "~/.claude/adapter.py" not in text
            and "~/.claude/fixtures/" not in text
        ),
        f"a file of adapters/claude/ beside those directories installs, and adapter.py and fixtures/ do not: "
        f"{code}, {tail(text)}",
    )
    # The `SessionStart` hook skips them too: after the --apply, its digest is the stamp's.
    code, text, src = adapter(
        "agents.md", also=["adapter.py", "fixtures/x.md", "fixtures/agents/y.md"], apply=True
    )
    warning = install.drift_hook().check(str(src.parents[1] / "home"))
    case(
        lambda: code == 0 and warning is None,
        f"the hook skips adapter.py and fixtures/ of adapters/claude/, as the plan does: {code}, {warning!r}",
    )

    # A settings.json or a settings.local.json in a source, in any case, is refused and not
    # installed; ~/.claude/settings.json comes from the settings template only.
    for name in ["settings.json", "settings.local.json", "Settings.json"]:
        base, claude, tree = fresh([name])
        (claude / name).write_text("{}\n")
        code, text = run(base, "--apply")
        case(
            lambda: refused(code, text) and name in text and (claude / name).read_text() == "{}\n",
            f"a {name} in the tree instructions exits 2 and is not written: {code}, {tail(text)}",
        )
    base, claude, tree = fresh()
    source = base / "claude"
    source.mkdir()
    (source / "settings.json").write_text('{"permissions": {}}\n')
    code, text = inproc(base, source, apply=True)
    case(
        lambda: code == 2 and "settings.json" in text and not (claude / "settings.json").exists(),
        f"a settings.json in a source of this repository exits 2 and is not written: {code}, {tail(text)}",
    )

    # A symlink in a source, to a file, to a directory, or to nothing, exits 2.
    for label, make in [
        ("a file", lambda t, o: (t / "rules" / "l.md").symlink_to(o / "x.md")),
        ("a directory", lambda t, o: (t / "more").symlink_to(o)),
        ("nothing", lambda t, o: (t / "rules" / "l.md").symlink_to(o / "missing.md")),
    ]:
        base, claude, tree = fresh(["rules/x.md"])
        outside = base / "outside"
        outside.mkdir()
        (outside / "x.md").write_text("x\n")
        make(tree, outside)
        code, text = run(base)
        case(
            lambda: refused(code, text) and "symlink" in text,
            f"a symlink to {label} in the tree instructions exits 2: {code}, {tail(text)}",
        )

    # An entry in a source that is neither a file nor a directory, a FIFO, exits 2 and is not read.
    base, claude, tree = fresh(["rules/x.md"])
    os.mkfifo(tree / "rules" / "pipe.md")
    code, text = run(base, "--apply")
    case(
        lambda: (
            refused(code, text)
            and str(tree / "rules" / "pipe.md") in text
            and not (claude / "rules").exists()
        ),
        f"a FIFO in the tree instructions exits 2 and writes nothing: {code}, {tail(text)}",
    )

    # A source directory or file that cannot be read exits 2 and names it; a directory of mode 0444
    # can be listed, but its entries cannot be examined.
    for rel, bits in [("rules", 0), ("rules", 0o444), ("rules/x.md", 0)]:
        base, claude, tree = fresh(["rules/x.md"])
        (tree / rel).chmod(bits)  # not private: a fixture made unreadable
        code, text = run(base)
        (tree / rel).chmod(0o755)
        case(
            lambda: refused(code, text) and str(tree / rel) in text,
            f"{rel} of mode {bits:04o} in the tree instructions cannot be read and exits 2: {code}, {tail(text)}",
        )

    # An installed path that is not what the install writes: a file where a directory goes, a
    # directory where a file goes, and a file that cannot be read.
    for label, make in [
        ("hooks/ that is a file", lambda c: (c / "hooks").write_text("x\n")),
        (f"hooks/{hooks[0]} that is a directory", lambda c: (c / "hooks" / hooks[0]).mkdir(parents=True)),
        (
            f"hooks/{hooks[0]} that cannot be read",
            lambda c: (
                (c / "hooks").mkdir(),
                (c / "hooks" / hooks[0]).write_text("x\n"),
                (c / "hooks" / hooks[0]).chmod(0),
            ),
        ),
    ]:
        base, claude, tree = fresh()
        make(claude)
        code, text = run(base, "--apply")
        case(
            lambda: (
                refused(code, text)
                and str(claude / "hooks") in text
                and not (base / "opencode" / "opencode.jsonc").exists()
            ),
            f"an installed {label} exits 2 and writes nothing: {code}, {tail(text)}",
        )
        if (claude / "hooks" / hooks[0]).is_file():
            (claude / "hooks" / hooks[0]).chmod(0o644)

    # A symlink on an installed path: a file, and a directory above one.
    base, claude, tree = fresh(["rules/x.md"])
    outside = base / "outside"
    outside.mkdir()
    (outside / hooks[0]).write_text("outside\n")
    (claude / "hooks").mkdir()
    (claude / "hooks" / hooks[0]).symlink_to(outside / hooks[0])
    code, text = run(base, "--apply")
    case(
        lambda: code == 2 and "symlink" in text and (outside / hooks[0]).read_text() == "outside\n",
        f"an installed file that is a symlink exits 2, and nothing is written through it: {code}, {tail(text)}",
    )
    base, claude, tree = fresh(["rules/x.md"])
    outside = base / "outside"
    outside.mkdir()
    (claude / "rules").symlink_to(outside)
    code, text = run(base, "--apply")
    case(
        lambda: code == 2 and "symlink" in text and not (outside / "x.md").exists(),
        f"an installed directory that is a symlink exits 2, and nothing is written through it: {code}, {tail(text)}",
    )

    # The tree instructions: a missing key, a missing directory, an empty directory, an agent, a hook.
    base, claude, tree = fresh(key=False)
    code, text = run(base)
    case(
        lambda: code == 2 and "tree_agents" in text,
        f"a profile with no tree_agents exits 2: {code}, {tail(text)}",
    )
    base, claude, tree = fresh()
    tree.rmdir()
    code, text = run(base)
    case(
        lambda: code == 2 and str(tree) in text,
        f"a tree_agents directory that does not exist exits 2: {code}, {tail(text)}",
    )
    for linked_root in (True, False):
        base, claude, tree = fresh(["rules/x.md"])
        if linked_root:
            original = tree.rename(base / "original")
            tree.symlink_to(original, target_is_directory=True)
            linked = tree
        else:
            linked = base / "linked"
            linked.symlink_to(base, target_is_directory=True)
            profile = base / "profile.toml"
            profile.write_text(profile.read_text().replace(str(tree), str(linked / tree.name)))
        for args in ((), ("--apply",)):
            code, text = run(base, *args)
            case(
                lambda: (
                    refused(code, text)
                    and str(linked) in text
                    and "symlink" in text
                    and not (claude / "rules").exists()
                    and not (claude / "settings.json").exists()
                ),
                f"tree_agents refuses a linked {'root' if linked_root else 'ancestor'} {args}: "
                f"{code}, {tail(text)}",
            )
    # A directory rename after enumeration must not redirect the read to a different directory.
    base, claude, tree = fresh(["rules/x.md"])
    example = tree / "rules" / "x.md"
    expected = example.read_bytes()
    profile = render_profile.load(base / "profile.toml")

    def replace_parent(
        src: pathlib.Path, parent: int, profile: render_profile.Profile, *, template: bool
    ) -> tuple[bytes, int]:
        example.parent.rename(tree / "moved")
        example.parent.mkdir()
        example.write_bytes(b"replacement fixture\n")
        return original_read(src, parent, profile, template=template)

    original_read = read_source
    with mock.patch.object(this, "read_source", replace_parent):
        planned = claude_plan(profile, [(tree, "", set(), set())])
    case(
        lambda: planned == [("rules/x.md", expected, 0o644)],
        "renaming an open source directory does not redirect the planned read",
    )
    # The value must name an absolute directory. The run's working directory, `base`, holds the
    # directory Agents/, so "", "." and a relative "Agents" each name an existing directory.
    for raw in ['""', '"."', '"Agents"', "1"]:
        base, claude, tree = fresh(["rules/x.md"], raw=raw)
        code, text = run(base, "--apply")
        case(
            lambda: refused(code, text) and "tree_agents" in text and not (claude / "rules").exists(),
            f"tree_agents = {raw} exits 2 and writes nothing: {code}, {tail(text)}",
        )
    base, claude, tree = fresh()
    code, text = run(base)
    case(
        lambda: code == 1 and re.search(r"^\d+ change\(s\) to make\.$", text, re.M) is not None,
        f"an empty tree_agents directory is valid: {code}, {tail(text)}",
    )
    # An agent or a hook in the tree instructions is not installed: one SKIP line per file, not
    # counted, and the exit status does not change. A hook with the name of one in hooks/ is no
    # second source, and a name that differs in case only is skipped too.
    # The count line of the first dry run is that of the same tree without the skipped file.
    count = re.compile(r"^\d+ change\(s\) to make\.$", re.M)
    without = count.findall(run(fresh(["rules/x.md"])[0])[1])
    for rel in ["agents/private.md", "Agents/private.md", "hooks/private.py", f"hooks/{hooks[0]}"]:
        base, claude, tree = fresh([rel, "rules/x.md"])
        first, text0 = run(base)
        code, text = run(base, "--apply")
        again, text2 = run(base)
        skip = f"SKIP {tree / rel} — agents and hooks install from this repository only"
        top = rel.split("/")[0].lower()
        case(
            lambda: (
                first == 1
                and len(without) == 1
                and count.findall(text0) == without
                and code == 0
                and again == 0
                and all(t.count(skip) == 1 for t in (text0, text, text2))
                and re.search(r"^0 change\(s\) to make\.$", text2, re.M) is not None
                and (claude / "rules" / "x.md").is_file()
                and (
                    (claude / rel).read_bytes() == (REPO / rel).read_bytes()
                    if rel == f"hooks/{hooks[0]}"
                    else not (claude / top / rel.split("/")[1]).exists()
                )
            ),
            f"{rel} in the tree instructions is a SKIP line, not installed and not counted: "
            f"{first}, {code}, {again}, {tail(text2)}",
        )

    # The Claude Code settings: `harness install` merges the sections of OWNED from the rendered
    # settings template into ~/.claude/settings.json, as one file of the plan, adds each other key
    # of the template that the file lacks, and keeps every other key. These homes hold no
    # ~/.claude.json, so the Kaimon entry of `kaimon_cases` is no change here.
    settings_line = re.compile(r"^~/\.claude/settings\.json\s+(.*)$", re.M)
    home = fresh()[0]
    profile = render_profile.load(home / "profile.toml")

    def hook_commands(hooks):
        """The `command` of each handler of the `hooks` section `hooks`, in order."""
        return [h["command"] for groups in hooks.values() for group in groups for h in group["hooks"]]

    # Each command that runs a .py hook names the interpreter first, and each word of a command
    # stays one shell word when the profile's home and the interpreter's path hold a space.
    spaced, python = "/home/ex ample", "/env with space/bin/python"
    raw = hook_commands(json_value(PROPOSAL.read_text(), str(PROPOSAL))["hooks"])
    rendered = hook_commands(
        settings_template(dataclasses.replace(profile, home=spaced), home / "network.toml", python)["hooks"]
    )
    on_python = (".py", "/.claude/hooks/guard")
    want = [
        ([python] if c.split()[0].endswith(on_python) else [])
        + [w.replace("{home}", spaced) for w in c.split()]
        for c in raw
    ]
    case(
        lambda: (
            [shlex.split(c) for c in rendered] == want
            and sum(w[0] == python for w in want) == sum(c.split()[0].endswith(on_python) for c in raw) > 0
            and any(w == [python, f"{spaced}/.claude/hooks/install-drift.py"] for w in want)
            and any(w == ["rtk", "hook", "claude"] for w in want)
            and not any(c.startswith("python3") for c in rendered)
        ),
        f"each hook command of the template that runs a .py hook renders as the environment's interpreter and the "
        f"hook's path, as does the guard package, each one shell word under a home with a space, and every "
        f"other command keeps its words: {rendered}",
    )

    # Each hook below ~/.claude/hooks/ that the rendered template runs has its source in hooks/, so
    # the settings never name a hook that the install does not write; and no event or group of the
    # template is empty.
    hooks_below = f"{spaced}/.claude/hooks/"
    hook_names = [
        w.removeprefix(hooks_below) for c in rendered for w in shlex.split(c) if w.startswith(hooks_below)
    ]
    no_source = [n for n in hook_names if not (REPO / "hooks" / n).exists()]
    hook_events = json_value(PROPOSAL.read_text(), str(PROPOSAL))["hooks"]
    empty_events = [
        e for e, groups in hook_events.items() if not groups or not all(g["hooks"] for g in groups)
    ]
    case(
        lambda: bool(hook_names) and not no_source and not empty_events,
        f"each hook that the settings template runs from ~/.claude/hooks/ has its source in hooks/, and no "
        f"event or group of the template is empty: {no_source} have no source, {empty_events} are empty",
    )

    # The guard runs on every tool call, alone in the group of the matcher `*`, with `|| exit 2` as the
    # shell's operator, so that a guard that cannot start blocks the call; no other group runs it, so
    # each call starts it once. The Bash group runs `rtk hook claude` and kaimon-note.py and nothing
    # else; the Edit matcher runs edit-scope.py and not the guard.
    groups = settings_template(dataclasses.replace(profile, home=spaced), home / "network.toml", python)[
        "hooks"
    ]
    guard = f"{shlex.quote(python)} {shlex.quote(spaced + '/.claude/hooks/guard')} --from claude || exit 2"
    note = f"{shlex.quote(python)} {shlex.quote(spaced + '/.claude/hooks/kaimon-note.py')}"
    by_matcher = {g.get("matcher"): [h["command"] for h in g["hooks"]] for g in groups["PreToolUse"]}
    case(
        lambda: (
            by_matcher.get("*") == [guard]
            and by_matcher.get("Bash") == ["rtk hook claude", note]
            and sum(c == guard for c in rendered) == 1
        ),
        f"the group of the matcher * runs the guard alone, rendered as {guard!r} with the operator unquoted, "
        f"the Bash group runs rtk hook claude and kaimon-note.py, and no other hook command of the template "
        f"is the guard: {by_matcher}",
    )
    edit_matcher = "Edit|Write|MultiEdit|NotebookEdit"
    case(
        lambda: (
            by_matcher.get(edit_matcher) == [shlex.join([python, f"{spaced}/.claude/hooks/edit-scope.py"])]
            and [g["hooks"][0]["command"] for g in groups["PostToolUse"] if g.get("matcher") == edit_matcher]
            == [shlex.join([python, f"{spaced}/.claude/hooks/edit-scope.py", "--record"])]
        ),
        f"the Edit matcher runs edit-scope.py before the call and edit-scope.py --record after it, and not "
        f"the guard: {by_matcher.get(edit_matcher)}",
    )

    def owned_of(b):
        """The owned sections of the template as the install in the scratch `b` renders them: its
        hook commands run on the interpreter of the scratch's environment."""
        rendered = settings_template(profile, home / "network.toml", str(b / "python" / "bin" / "python"))
        return {k: rendered[k] for k in OWNED}

    base, claude, tree = fresh()
    template = settings_template(profile, home / "network.toml", str(base / "python" / "bin" / "python"))
    owned = owned_of(base)
    others = {k: v for k, v in template.items() if k not in OWNED}

    def lacked(cfg):
        """The keys of `others` that `cfg` lacks, with the template's values, in its order."""
        return {k: v for k, v in others.items() if k not in cfg}

    first, _ = run(base, "--apply")
    live_cfg = {
        "model": "opus",
        "permissions": {"allow": ["Bash(rm *)"], "deny": []},
        "env": {"X": "{home} — é"},
        "statusLine": {"type": "command", "command": "x"},
        "hooks": {},
        "someFutureKey": [1, {"a": None}],
    }
    old = json.dumps(live_cfg, indent=4, ensure_ascii=False) + "\n"
    fsutil.write_private(claude / "settings.json", old.encode())
    code, text = run(base)
    lines = text.splitlines()
    at = [i for i, line in enumerate(lines) if settings_line.fullmatch(line)]
    case(
        lambda: (
            first == 0
            and code == 1
            and len(at) == 1
            and (head := settings_line.fullmatch(lines[at[0]])) is not None
            and head.group(1).startswith("REPLACE (backup: settings.json.bak-")
            and lines[at[0] + 1].startswith("--- ")
            and lines[at[0] + 2].startswith("+++ ")
            and lines[at[0] + 3].startswith("@@ ")
            and any(l.startswith("-") and "Bash(rm *)" in l for l in lines)
            and re.search(r"^1 change\(s\) to make\.$", text, re.M) is not None
            and (claude / "settings.json").read_text() == old
        ),
        f"a settings.json whose owned sections differ is one REPLACE line, then the unified diff of the owned "
        f"sections, one change, exit 1, and the dry run writes nothing: {first}, {code}, {at}, {tail(text)}",
    )
    code, text = run(base, "--apply")
    merged = json_value((claude / "settings.json").read_text(), "settings.json")
    backups = sorted(claude.glob("settings.json.bak-*"))
    expected = {
        "model": "opus",
        "permissions": owned["permissions"],
        "env": {"X": "{home} — é", **others["env"]},
        "statusLine": {"type": "command", "command": "x"},
        "hooks": owned["hooks"],
        "someFutureKey": [1, {"a": None}],
        "sandbox": owned["sandbox"],
        "modelSettings": owned["modelSettings"],
        **lacked(live_cfg),
    }
    case(
        lambda: (
            code == 0
            and merged == expected
            and list(merged) == list(expected)
            and len(lacked(live_cfg)) > 5
            and (claude / "settings.json").read_text()
            == json.dumps(expected, indent=4, ensure_ascii=False) + "\n"
        ),
        f"--apply replaces the owned sections from the rendered template, adds the template's other keys that the "
        f"file lacks after its keys and the template's `env` variables that its `env` lacks after its variables, "
        f"keeps every other key, its value and its order, and the live file's indent "
        f"of 4: {code}, {list(merged)}, {tail(text)}",
    )
    case(
        lambda: len(backups) == 1 and backups[0].read_text() == old,
        f"--apply keeps the old settings.json as a backup: {[b.name for b in backups]}",
    )
    case(
        lambda: mode(claude / "settings.json") == 0o600 and len(backups) == 1 and mode(backups[0]) == 0o600,
        f"--apply keeps the mode 0600 of a settings.json it replaces, in the file and in its backup: "
        f"{oct(mode(claude / 'settings.json'))}, {[oct(mode(b)) for b in backups]}",
    )
    again, text2 = run(base)
    # An unchanged settings.json prints its line and nothing after it, not even a blank line.
    after = [b for a, b in zip(text2.splitlines(), text2.splitlines()[1:]) if settings_line.fullmatch(a)]
    case(
        lambda: (
            again == 0
            and [m.group(1) for m in settings_line.finditer(text2)] == ["already identical"]
            and len(after) == 1
            and after[0].strip() != ""
            and re.search(r"^0 change\(s\) to make\.$", text2, re.M) is not None
        ),
        f"the dry run after the --apply finds settings.json identical, prints no blank line after it, 0 changes, "
        f"exit 0: {again}, {after[:1]}, {tail(text2)}",
    )
    # Owned sections equal to the template's in another layout, in a file that holds every key of the
    # template, are no change: the file is left as it is, and a key with another value than the
    # template's keeps it.
    (claude / "settings.json").write_text(
        json.dumps(
            {
                "hooks": owned["hooks"],
                "sandbox": owned["sandbox"],
                "modelSettings": owned["modelSettings"],
                "permissions": owned["permissions"],
                **others,
                "model": "x",
                "cleanupPeriodDays": 7,
            }
        )
        + "\n"
    )
    kept = (claude / "settings.json").read_bytes()
    code, text = run(base, "--apply")
    case(
        lambda: (
            code == 0
            and [m.group(1) for m in settings_line.finditer(text)] == ["already identical"]
            and (claude / "settings.json").read_bytes() == kept
            and others["cleanupPeriodDays"] != 7
        ),
        f"a settings.json whose owned sections equal the template's, in another layout, and that holds every key "
        f"of the template, some with other values, is not rewritten: {code}, {tail(text)}",
    )
    # A key of the template that the file lacks is in the dry run's diff, and --apply adds it after the
    # file's keys and changes no other key.
    lacking = json_value(kept.decode(), "settings.json")
    del lacking["cleanupPeriodDays"]
    (claude / "settings.json").write_text(json.dumps(lacking) + "\n")
    dry, text = run(base)
    code, _ = run(base, "--apply")
    merged = json_value((claude / "settings.json").read_text(), "settings.json")
    case(
        lambda: (
            dry == 1
            and any(
                l.rstrip(",") == f'+  "cleanupPeriodDays": {others["cleanupPeriodDays"]}'
                for l in text.splitlines()
            )
            and any(l.rstrip(",") == '-  "cleanupPeriodDays": null' for l in text.splitlines())
            and code == 0
            and merged == {**lacking, "cleanupPeriodDays": others["cleanupPeriodDays"]}
            and list(merged)[-1] == "cleanupPeriodDays"
        ),
        f"a key of the template that settings.json lacks is in the dry run's diff, and --apply adds it last and "
        f"changes no other key: {dry}, {code}, {list(merged)[-3:]}, {tail(text)}",
    )
    # An effort or an auto-compact window that the UI wrote into modelSettings is in the diff, and
    # --apply replaces the section with the template's.
    ui = json_value(kept.decode(), "settings.json")
    ui["modelSettings"] = {**ui["modelSettings"], "claude-ui-model": {"effortLevel": "low"}}
    (claude / "settings.json").write_text(json.dumps(ui) + "\n")
    dry, text = run(base)
    code, _ = run(base, "--apply")
    case(
        lambda: (
            dry == 1
            and any(l.startswith("-") and "claude-ui-model" in l for l in text.splitlines())
            and code == 0
            and json_value((claude / "settings.json").read_text(), "settings.json")["modelSettings"]
            == owned["modelSettings"]
        ),
        f"a modelSettings entry that the UI wrote is in the dry run's diff, and --apply replaces the section "
        f"with the template's: {dry}, {code}, {tail(text)}",
    )

    # An `env` variable that the file sets keeps its value; one that the file lacks is added.
    base, claude, tree = fresh()
    first = next(iter(others["env"]))
    (claude / "settings.json").write_text(
        json.dumps({**owned_of(base), **others, "env": {first: "own"}}, indent=2) + "\n"
    )
    dry, text = run(base)
    code, _ = run(base, "--apply")
    again, _ = run(base)
    env = json_value((claude / "settings.json").read_text(), "settings.json")["env"]
    case(
        lambda: (
            dry == 1
            and code == 0
            and again == 0
            and len(others["env"]) > 1
            and env == {first: "own", **{k: v for k, v in others["env"].items() if k != first}}
            and list(env)[0] == first
        ),
        f"--apply adds the template's `env` variables that the file lacks and keeps the file's value of {first}; "
        f"the next dry run has nothing to do: {dry}, {code}, {again}, {env}, {tail(text)}",
    )

    # A missing settings.json is created with the keys of the template, indented by 2, mode 0644.
    base, claude, tree = fresh()
    code, text = run(base)
    case(
        lambda: (
            code == 1
            and [m.group(1) for m in settings_line.finditer(text)] == ["INSTALL"]
            and not (claude / "settings.json").exists()
        ),
        f"the dry run prints INSTALL for a missing settings.json and counts it: {code}, {tail(text)}",
    )
    # Under a umask of 077 only an explicit mode gives 0644; the process inherits the umask.
    umask = os.umask(0o077)
    try:
        code, text = run(base, "--apply")
    finally:
        os.umask(umask)
    case(
        lambda: (
            code == 0
            and list(json_value((claude / "settings.json").read_text(), "settings.json")) == [*owned, *others]
            and (claude / "settings.json").read_text()
            == json.dumps({**owned_of(base), **others}, indent=2, ensure_ascii=False) + "\n"
            and mode(claude / "settings.json") == 0o644
        ),
        f"--apply writes a missing settings.json with the owned sections, then the template's other keys, "
        f"indented by 2, mode 0644 under a umask of 077: {code}, {tail(text)}",
    )

    # Each owned key that the template lacks is removed from the live file; the other keys stay.
    # The template keeps `sandbox`, which holds the slot of the network lists, and lacks `hooks`.
    base, claude, tree = fresh()
    lacking = tmp / "settings-without-hooks.json"
    lacking.write_text(
        json.dumps(
            {k: v for k, v in json_value(PROPOSAL.read_text(), str(PROPOSAL)).items() if k != "hooks"},
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )
    (claude / "settings.json").write_text(json.dumps({"model": "x", "hooks": {"Stop": []}}, indent=2) + "\n")
    with mock.patch.object(this, "PROPOSAL", lacking):
        code, text = inproc(base, None, apply=True)
    merged = json_value((claude / "settings.json").read_text(), "settings.json")
    case(
        lambda: (
            code == 0
            and list(merged)[:4] == ["model", "permissions", "sandbox", "modelSettings"]
            and "hooks" not in merged
            and merged["model"] == "x"
        ),
        f"an owned key that the template lacks is removed from settings.json: {code}, {list(merged)}, {tail(text)}",
    )

    # A template that cannot be rendered exits 2 and names the template, before anything is written.
    for label, key, value in [
        ("an undefined placeholder", "allow", [*template["permissions"]["allow"], "Bash(x {no_such_key})"]),
        ("a list placeholder in a string that is not a list item", "defaultMode", "{org}"),
    ]:
        base, claude, tree = fresh()
        broken = tmp / "settings-unrenderable.json"
        cfg = json_value(PROPOSAL.read_text(), str(PROPOSAL))
        cfg["permissions"][key] = value
        broken.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
        with mock.patch.object(this, "PROPOSAL", broken):
            code, text = inproc(base, None, apply=True)
        case(
            lambda: (
                code == 2
                and str(broken) in text
                and "Traceback" not in text
                and not (claude / "settings.json").exists()
            ),
            f"a settings template with {label} exits 2, names the template and writes nothing: {code}, {tail(text)}",
        )

    # A lone surrogate escape, which JavaScript's JSON.stringify can write, stays an escape: in a key
    # the merge keeps, and in the printed diff of an owned section.
    base, claude, tree = fresh()
    (claude / "settings.json").write_bytes(
        b'{\n  "note": "\\ud800",\n  "permissions": {"allow": ["\\udfff"]}\n}\n'
    )
    code, text = run(base)
    applied, text2 = run(base, "--apply")
    written = (claude / "settings.json").read_text()
    case(
        lambda: (
            code == 1
            and applied == 0
            and "Traceback" not in text + text2
            and "\\udfff" in text
            and '"note": "\\ud800"' in written
            and json_value(written, "settings.json")["note"] == "\ud800"
        ),
        f"a lone surrogate escape in settings.json stays an escape in the diff and in the merged file: {code}, "
        f"{applied}, {tail(text + text2)}",
    )

    # The merge keeps a tab indent, and writes a one-line file on one line.
    for label, data, indent in [
        ("tab-indented", '{\n\t"model": "x",\n\t"env": {\n\t\t"A": "1"\n\t}\n}\n', "\t"),
        ("one-line", '{"model": "x", "env": {"A": "1"}}\n', None),
        (
            "one-line (a raw U+2028 in a string)",
            '{"model": "x' + chr(0x2028) + 'y", "env": {"A": "1"}}\n',
            None,
        ),
    ]:
        base, claude, tree = fresh()
        (claude / "settings.json").write_text(data)
        code, text = run(base, "--apply")
        written = (claude / "settings.json").read_text()
        cfg = json_value(data, "settings.json")
        expected_text = (
            json.dumps(
                {**cfg, "env": {**cfg["env"], **others["env"]}, **owned_of(base), **lacked(cfg)},
                indent=indent,
                ensure_ascii=False,
            )
            + "\n"
        )
        case(
            lambda: (
                code == 0
                and written == expected_text
                and written.count("\n") == (1 if indent is None else expected_text.count("\n"))
            ),
            f"a {label} settings.json is written in the same form: {code}, {written[:60]!r}, {tail(text)}",
        )

    # A number outside the owned sections keeps its text, the dry run and --apply: the merge writes only
    # the owned values again. A number that overflows to infinity is no number that jsonio reads: it
    # exits 2 with one line that names it, and no file changes.
    def number_file(body):
        return "{\n" + body + ',\n  "permissions": {"allow": ["Bash(rm *)"]}\n}\n'

    for body, kept in [
        ('  "x": 1.10', '"x": 1.10,'),
        ('  "z": 1E5', '"z": 1E5,'),
        ('  "env": {"list": [1, 2.50]}', "[1, 2.50]"),
    ]:
        for argv in [(), ("--apply",)]:
            base, claude, tree = fresh(["rules/x.md"])
            live = claude / "settings.json"
            live.write_text(number_file(body))
            code, text = run(base, *argv)
            written = live.read_text()
            case(
                lambda: code == (0 if argv else 1) and kept in written,
                f"a settings.json with {body.strip()} keeps its text "
                f"{'under --apply' if argv else 'in the dry run'}: "
                f"{code}, {written[:80]!r}, {tail(text)}",
            )
    for argv in [(), ("--apply",)]:
        base, claude, tree = fresh(["rules/x.md"])
        live = claude / "settings.json"
        live.write_text(number_file('  "y": 1e400'))
        before = scratch.snapshot(base)
        code, text = run(base, *argv)
        lines = text.strip().splitlines()
        case(
            lambda: (
                refused(code, text)
                and len(lines) == 1
                and str(live) in lines[0]
                and "1e400" in lines[0]
                and scratch.snapshot(base) == before
            ),
            f"a settings.json with 1e400 exits 2 {'under --apply' if argv else 'in the dry run'} with one "
            f"line that names it, and no file changes: {code}, {lines[-3:]}",
        )
    # `1.5`, `10` and `-0.0` are written as their source text, and a number in an owned section is replaced.
    base, claude, tree = fresh(["rules/x.md"])
    live = claude / "settings.json"
    live.write_text(number_file('  "x": 1.5,\n  "y": 10,\n  "z": [-0.0],\n  "sandbox": {"n": 1.10}'))
    dry, text = run(base)
    code, text2 = run(base, "--apply")
    written = live.read_text()
    case(
        lambda: (
            dry == 1
            and code == 0
            and '"x": 1.5,' in written
            and '"y": 10,' in written
            and "-0.0" in written
            and json_value(written, "settings.json")["sandbox"] == owned["sandbox"]
        ),
        f"the numbers 1.5, 10 and -0.0 pass unchanged, and one in an owned section is replaced: {dry}, {code}, "
        f"{tail(text + text2)}",
    )
    # A file that the merge leaves as it is keeps its numbers: there is nothing to check.
    kept = json.dumps({**owned_of(base), **others}, indent=2, ensure_ascii=False)[:-2] + ',\n  "x": 1.10\n}\n'
    live.write_text(kept)
    code, text = run(base, "--apply")
    case(
        lambda: code == 0 and live.read_text() == kept,
        f"a settings.json whose owned sections equal the template's keeps 1.10, unchecked: {code}, {tail(text)}",
    )

    # The order: settings.json is the first file line of the Claude Code layer, the stamp the last.
    base, claude, tree = fresh(["rules/x.md"])
    code, text = run(base)
    labels = re.findall(r"^(~/\.claude/\S+)\s", text, re.M)
    case(
        lambda: (
            len(labels) > 50
            and labels[0] == "~/.claude/settings.json"
            and labels[-1] == f"~/.claude/{install.STAMP}"
            and labels.count("~/.claude/settings.json") == 1
        ),
        f"settings.json is the first file line of the Claude Code layer, the stamp the last: "
        f"{labels[:2]}, {labels[-1:]}",
    )

    # claudex runs Claude Code with CLAUDE_CONFIG_DIR=~/.config/claudex, where Claude Code reads a
    # settings.json of its own. The install merges the same rendered template into it: the second
    # file of the layer, right after ~/.claude/settings.json, each with its own label.
    file_line = re.compile(r"^(~/\S+)\s+(?:INSTALL|REPLACE|already identical|MODE)", re.M)
    base, claude, tree = fresh(["rules/x.md"])
    claudex = base / "home" / ".config" / "claudex"
    code, text = run(base)
    labels = file_line.findall(text)
    case(
        lambda: (
            code == 1
            and labels[:2] == ["~/.claude/settings.json", "~/.config/claudex/settings.json"]
            and len(labels) > 2
            and labels[2].startswith("~/.claude/")
            and labels.count("~/.claude/settings.json") == 1
            and labels.count("~/.config/claudex/settings.json") == 1
            and not claudex.exists()
        ),
        f"the dry run plans ~/.claude/settings.json, then ~/.config/claudex/settings.json, then the "
        f"other files of the layer, and writes nothing: {code}, {labels[:3]}",
    )
    # A missing claudex settings.json is created with the keys of the template, indented by 2, mode
    # 0644 under a umask of 077, the same bytes as a new ~/.claude/settings.json.
    umask = os.umask(0o077)
    try:
        code, text = run(base, "--apply")
    finally:
        os.umask(umask)
    new = json.dumps({**owned_of(base), **others}, indent=2, ensure_ascii=False) + "\n"
    case(
        lambda: (
            code == 0
            and (claudex / "settings.json").read_text() == new
            and (claude / "settings.json").read_text() == new
            and mode(claudex / "settings.json") == 0o644
        ),
        f"--apply writes a missing ~/.config/claudex/settings.json with the template's keys, indented by 2, "
        f"mode 0644, as ~/.claude/settings.json: {code}, {tail(text)}",
    )

    # The deny rules and the read denies that name a path of Claude Code get a twin below
    # ~/.config/claudex, right after them, in both files: claudex reaches the same files by that
    # second name. Each other rule has none, and the network's denies stay last.
    claudex_profile = render_profile.load(base / "profile.toml")
    raw = cast("dict[str, Any]", json_value(PROPOSAL.read_text(), str(PROPOSAL)))
    raw_deny = cast("list[str]", raw["permissions"]["deny"])
    raw_read = cast("list[str]", raw["sandbox"]["filesystem"]["denyRead"])
    rendered = settings_template(
        claudex_profile, base / "network.toml", str(base / "python" / "bin" / "python")
    )
    h = f"/{claudex_profile.home}"
    starred = {
        f"Edit(**/.claude/{name})": f"Edit({h}/.config/claudex/{name})"
        for name in ("settings.json", "settings.local.json")
    }

    def twin_of(rule: str) -> str | None:
        """The twin below ~/.config/claudex that the rendered deny rule `rule` must have, or None."""
        if f"{h}/.claude/" in rule:
            return rule.replace(f"{h}/.claude/", f"{h}/.config/claudex/")
        if f"{h}/.claude.json" in rule:
            return rule.replace(f"{h}/.claude.json", f"{h}/.config/claudex/.claude.json")
        return starred.get(rule)

    def deny_twins(deny: list[str]) -> tuple[list[tuple[str, str | None]], list[str]]:
        """The (rule, twin) pairs of `deny`, a twin being a rule below ~/.config/claudex, and its
        rules without the twins."""
        pairs: list[tuple[str, str | None]] = [
            (deny[i - 1], r) for i, r in enumerate(deny) if "/.config/claudex/" in r
        ]
        return pairs, [r for r in deny if "/.config/claudex/" not in r]

    origins = cast("list[str]", render_profile.render_data(raw_deny, claudex_profile))
    # A twin that an earlier rule already gave is not wanted again: those of the two `**` rules.
    wanted: list[tuple[str, str | None]] = []
    for r in origins:
        t = twin_of(r)
        if t is not None and t not in [w for _, w in wanted]:
            wanted.append((r, t))
    read_wanted = [
        ("~/.claude.json", "~/.config/claudex/.claude.json"),
        ("~/.claude/backups", "~/.config/claudex/backups"),
        ("~/.claude/.credentials.json", "~/.config/claudex/.credentials.json"),
    ]

    def installed(path: pathlib.Path) -> dict[str, Any]:
        """The settings at `path`, or an empty object for a missing file, which fails each case below."""
        return cast("dict[str, Any]", json_value(path.read_text(), str(path))) if path.is_file() else {}

    def lists(cfg: dict[str, Any]) -> tuple[list[str], list[str]]:
        """The deny rules and the sandbox's read denies of the settings `cfg`, each empty where missing."""
        deny = cast("list[str]", cfg.get("permissions", {}).get("deny", []))
        read = cast("list[str]", cfg.get("sandbox", {}).get("filesystem", {}).get("denyRead", []))
        return deny, read

    for label, cfg in [
        ("the rendered template", rendered),
        ("~/.claude/settings.json", installed(claude / "settings.json")),
        ("~/.config/claudex/settings.json", installed(claudex / "settings.json")),
    ]:
        deny, read = lists(cfg)
        pairs, plain = deny_twins(deny)
        case(
            lambda: (
                len(raw_deny) == 289
                and len(wanted) == 27
                and pairs == wanted
                and plain[: len(origins)] == origins
                and len(deny) >= 316
                and not any("claudex" in r for r in deny[316:])
                and len(set(deny)) == len(deny)
            ),
            f"{label}: each rendered deny rule of the template that names ~/.claude/ or ~/.claude.json "
            f"has its twin below ~/.config/claudex right after it, the two **/.claude/settings*.json "
            f"rules add none again, 316 rules before the network's denies, none twice, and no other "
            f"rule has a twin: {len(deny)}, {[p for p in pairs if p not in wanted][:2]}, "
            f"{[p for p in wanted if p not in pairs][:2]}",
        )
        case(
            lambda: (
                len(raw_read) == 28
                and len(read) == 31
                and [r for r in read if "claudex" not in r] == raw_read
                and all(read[read.index(r) + 1] == t for r, t in read_wanted)
            ),
            f"{label}: denyRead holds the template's 28 entries, and the twin below ~/.config/claudex of "
            f"~/.claude.json, ~/.claude/backups and ~/.claude/.credentials.json right after each: {read}",
        )

    # The two `**` rules alone each get their home-anchored twin; after the home rule, whose twin is
    # the same, the `**` rule adds none again.
    starred_alone = claudex_twins(
        ["Edit(**/.claude/settings.json)", "Edit(**/.claude/settings.local.json)"], "/{home}"
    )
    case(
        lambda: (
            starred_alone
            == [
                "Edit(**/.claude/settings.json)",
                "Edit(/{home}/.config/claudex/settings.json)",
                "Edit(**/.claude/settings.local.json)",
                "Edit(/{home}/.config/claudex/settings.local.json)",
            ]
        ),
        f"claudex_twins gives each **/.claude/settings*.json rule its twin below ~/.config/claudex: "
        f"{starred_alone}",
    )
    after_home = claudex_twins(
        ["Edit(/{home}/.claude/settings.json)", "Edit(**/.claude/settings.json)"], "/{home}"
    )
    case(
        lambda: (
            after_home
            == [
                "Edit(/{home}/.claude/settings.json)",
                "Edit(/{home}/.config/claudex/settings.json)",
                "Edit(**/.claude/settings.json)",
            ]
        ),
        f"claudex_twins adds a twin that it has added already no second time: {after_home}",
    )
    held_already = ["Read(/{home}/.claude.json)", "Read(/{home}/.config/claudex/.claude.json)"]
    case(
        lambda: claudex_twins(held_already, "/{home}") == held_already,
        f"claudex_twins adds no twin that the rules hold already: {claudex_twins(held_already, '/{home}')}",
    )
    # A root outside the home keeps its full path as the label.
    away_root = base / "away"
    with mock.patch.dict(os.environ, HOME=str(base / "home")):
        away = cast("tuple[Any, ...]", settings_file(away_root, claudex_profile, base / "network.toml"))
    case(
        lambda: away[3] == str(away_root / "settings.json"),
        f"settings_file labels the settings.json of a root outside the home with its full path: {away[3]}",
    )

    # A claudex settings.json with a key of its own and a stale owned section is merged, not
    # replaced: the key stays, the section comes from the template. Each diff names its own file.
    stale = json.dumps({"model": "x", "permissions": {"deny": []}}, indent=2) + "\n"
    claudex.mkdir(parents=True, exist_ok=True)
    (claudex / "settings.json").write_text(stale)
    (claude / "settings.json").write_text(stale)
    code, text = run(base)
    lines = text.splitlines()
    heads = [lines[i + 1] for i, line in enumerate(lines[:-1]) if file_line.match(line) and "REPLACE" in line]
    case(
        lambda: (
            code == 1
            and heads[:2] == ["--- ~/.claude/settings.json", "--- ~/.config/claudex/settings.json"]
            and (claudex / "settings.json").read_text() == stale
        ),
        f"the dry run's diff of each settings file names that file: {code}, {heads[:2]}",
    )
    code, text = run(base, "--apply")
    merged = json_value((claudex / "settings.json").read_text(), "settings.json")
    case(
        lambda: (
            code == 0
            and merged["model"] == "x"
            and merged["permissions"] == owned_of(base)["permissions"]
            and merged == json_value((claude / "settings.json").read_text(), "settings.json")
            and len(list(claudex.glob("settings.json.bak-*"))) == 1
        ),
        f"--apply keeps the key `model` of a claudex settings.json, replaces its stale `permissions` "
        f"from the template, and keeps the old file as a backup: {code}, {list(merged)[:3]}, {tail(text)}",
    )

    # A claudex settings.json that is no JSON exits 2 with one line naming it, before anything is written.
    (claudex / "settings.json").write_text("{\n")
    before = scratch.snapshot(base)
    code, text = run(base, "--apply")
    lines = text.strip().splitlines()
    case(
        lambda: (
            refused(code, text)
            and len(lines) == 1
            and str(claudex / "settings.json") in lines[0]
            and "is not JSON" in lines[0]
            and scratch.snapshot(base) == before
        ),
        f"a ~/.config/claudex/settings.json that is not JSON exits 2 with one line that names it, "
        f"and no file changes: {code}, {lines[-3:]}",
    )

    # A settings.json that cannot be merged exits 2 with one line naming it and the reason, before
    # anything of any frontend is written.
    def snapshot(base):
        """Every path below `base`, with its mode, and its bytes or the target of a link."""
        out = {}
        for path, dirs, files in os.walk(base):
            for name in dirs + files:
                p = pathlib.Path(path, name)
                st = p.lstat()
                out[str(p)] = (
                    stat.S_IMODE(st.st_mode),
                    os.readlink(p)
                    if p.is_symlink()
                    else p.read_bytes()
                    if stat.S_ISREG(st.st_mode)
                    else None,
                )
        return out

    for label, data, reason in [
        ("not JSON", b"{\n", "is not JSON"),
        ("not UTF-8", b'{"x": "\xff"}\n', "is not UTF-8"),
        ("JSON after a UTF-8 BOM", b"\xef\xbb\xbf{}\n", "is not JSON"),
        ("JSON that is not an object", b"[]\n", "is not a JSON object"),
        ("JSON nested 400000 deep", b"[" * 400000 + b"]" * 400000 + b"\n", "nested too deep"),
        ("an owned key that is a list", b'{"permissions": []}\n', "permissions"),
        ("an owned key that is null", b'{"model": "x", "sandbox": null}\n', "sandbox"),
        ("a symlink", None, "symlink"),
        ("a directory", None, "is a directory"),
        ("unreadable, of mode 000", b"{}\n", "cannot be read"),
    ]:
        base, claude, tree = fresh(["rules/x.md"])
        live = claude / "settings.json"
        if label == "a symlink":
            (base / "outside.json").write_text("{}\n")
            live.symlink_to(base / "outside.json")
        elif label == "a directory":
            live.mkdir()
        else:
            live.write_bytes(data)
        before = snapshot(base)
        if label.startswith("unreadable"):
            live.chmod(0)
        code, text = run(base, "--apply")
        if label.startswith("unreadable"):
            live.chmod(before[str(live)][0])
        lines = text.strip().splitlines()
        case(
            lambda: (
                refused(code, text)
                and len(lines) == 1
                and str(live) in lines[0]
                and reason in lines[0]
                and snapshot(base) == before
            ),
            f"a settings.json that is {label} exits 2 with one line that names it and the reason, and no file "
            f"changes: {code}, {lines[-3:]}",
        )

    # A settings.json whose stat the sandbox denies (EPERM) is a file that cannot be read, not a
    # missing one: Path.exists() returns False there on Python 3.12 and later, and raises on 3.11.
    base, claude, tree = fresh(["rules/x.md"])
    live = claude / "settings.json"
    live.write_text('{"model": "opus", "env": {"X": "1"}}\n')
    before = snapshot(base)

    def denied(real):
        def call(path, *a, **k):
            if os.fspath(path) == str(live):
                raise PermissionError(errno.EPERM, "Operation not permitted", str(live))
            return real(path, *a, **k)

        return call

    with mock.patch.object(os, "stat", denied(os.stat)), mock.patch.object(os, "lstat", denied(os.lstat)):
        code, text = inproc(base, None, apply=True)
    lines = text.strip().splitlines()
    case(
        lambda: (
            code == 2
            and len(lines) == 1
            and str(live) in lines[0]
            and "cannot be read" in lines[0]
            and snapshot(base) == before
        ),
        f"a settings.json whose stat is denied exits 2 with one line that names it, and no file changes: "
        f"{code}, {lines[-3:]}",
    )

    # `harness settings install` and `harness settings domains` are gone; the subcommands of
    # `settings` that measure stay. The network lists are generated, so no command checks a mirror of them.
    p = subprocess.run(
        [sys.executable, str(REPO / "bin" / "harness"), "settings", "--help"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    gone = [
        subprocess.run(
            [sys.executable, str(REPO / "bin" / "harness"), "settings", subcommand],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        for subcommand in ("install", "domains")
    ]
    case(
        lambda: (
            p.returncode == 0
            and "install" not in p.stdout
            and "domains" not in p.stdout
            and all(g.returncode == 2 for g in gone)
            and all(s in p.stdout for s in ["surface", "compare", "selftest", "twins"])
        ),
        f"`harness settings --help` lists no install and no domains, and each exits 2: {p.returncode}, "
        f"{[g.returncode for g in gone]}, {gone[-1].stderr.strip()[-120:]!r}",
    )

    # The permission rules of the other settings files are a warning of `harness install`; one that
    # cannot be read as JSON is a warning too, not a traceback.
    base, claude, tree = fresh()
    research = base / "home" / "Research"
    for rel, data in [
        ("Research/.claude/settings.local.json", '{"permissions": {"allow": ["Bash(gh issue *)"]}}\n'),
        ("Research/Knowledge/.claude/settings.json", '{"permissions": {"deny": ["Read(x)"]}}\n'),
        ("Research/Broken/.claude/settings.local.json", "{\n"),
        ("Research/Empty/.claude/settings.json", ""),
    ]:
        (base / "home" / rel).parent.mkdir(parents=True)
        (base / "home" / rel).write_text(data)
    code, text = run(base)
    case(
        lambda: (
            code == 1
            and "Traceback" not in text
            and "WARNING: 2 permission rule(s) outside" in text
            and f"{research / '.claude' / 'settings.local.json'}  allow  Bash(gh issue *)" in text
            and f"{research / 'Knowledge' / '.claude' / 'settings.json'}  deny  Read(x)" in text
            and f"{research / 'Broken' / '.claude' / 'settings.local.json'} cannot be read as a settings file"
            in text
        ),
        f"`harness install` warns about the permission rules outside ~/.claude/settings.json: {code}, {tail(text)}",
    )
    # An empty settings file, such as the placeholder that Claude Code's sandbox puts at a missing
    # settings path on Linux, holds no rule and is no warning.
    case(
        lambda: str(research / "Empty" / ".claude" / "settings.json") not in text,
        f"an empty settings file is no warning of `harness install`: {tail(text)}",
    )
    # A directory of ~/Research that cannot be searched is a warning too, on every Python.
    base, claude, tree = fresh()
    locked = base / "home" / "Research" / "Locked"
    (locked / ".claude").mkdir(parents=True)
    (locked / ".claude" / "settings.json").write_text('{"permissions": {"allow": ["Bash(x)"]}}\n')
    locked.chmod(0)
    try:
        code, text = run(base)
    finally:
        locked.chmod(0o755)
    case(
        lambda: (
            code == 1
            and "Traceback" not in text
            and f"{locked / '.claude' / 'settings.json'} cannot be read as a settings file" in text
        ),
        f"a directory of ~/Research that cannot be searched is a warning of `harness install`: {code}, {tail(text)}",
    )
    # A stray allow, ask or deny that is not a list is one warning line that names the file and the key, and
    # lists no rule of it.
    for kind, value in [("allow", '"Bash(x)"'), ("ask", '{"Bash(y)": 1}'), ("deny", "5")]:
        base, claude, tree = fresh()
        stray = base / "home" / "Research" / ".claude" / "settings.local.json"
        stray.parent.mkdir(parents=True)
        stray.write_text(f'{{"permissions": {{"{kind}": {value}}}}}\n')
        code, text = run(base)
        lines = [l for l in text.splitlines() if str(stray) in l]
        case(
            lambda: (
                code == 1
                and "Traceback" not in text
                and len(lines) == 1
                and f"permissions.{kind}" in lines[0]
                and "permission rule(s)" not in text
            ),
            f"a stray {kind} of {value} is one warning line that names the file and the key: {code}, {lines}",
        )

    # Each installed path whose source is in this repository is planned from there: an installed
    # copy of it is a change, never EXTRA. A path in a subdirectory has its source at the same path
    # in the repository, and a path at the top of ~/.claude/ in adapters/claude/.
    def repo_source(rel):
        return REPO / rel if "/" in rel else REPO / "adapters" / "claude" / rel

    base, claude, tree = fresh()
    for rel in MOVED:
        (claude / rel).parent.mkdir(parents=True, exist_ok=True)
        (claude / rel).write_text("an installed copy\n")
    code, text = run(base)
    case(
        lambda: (
            code == 1
            and all(re.search(rf"^~/\.claude/{re.escape(rel)}\s+REPLACE$", text, re.M) for rel in MOVED)
            and not any(f"EXTRA: {claude / rel} " in text for rel in MOVED)
        ),
        f"each of the {len(MOVED)} moved paths has its source in this repository, and none is EXTRA: "
        f"{[rel for rel in MOVED if not repo_source(rel).is_file()]}, {tail(text)}",
    )
    # MOVED names each agent and each rule of this repository.
    own = sorted(f"{d}/{p.name}" for d in ("agents", "rules") for p in (REPO / d).glob("*.md"))
    unlisted = [rel for rel in own if rel not in MOVED]
    case(
        lambda: bool(own) and not unlisted, f"MOVED names each agent and rule of this repository: {unlisted}"
    )

    # The tree instructions' file is research-tree.md: CLAUDE.md imports it, and OpenCode lists it.
    def imports():
        return re.findall(r"(?m)^@(\S+)$", (REPO / "adapters" / "claude" / "CLAUDE.md").read_text())

    jsonc = (REPO / "adapters" / "opencode" / "opencode.jsonc").read_text()
    case(
        lambda: (
            "instructions/research-tree.md" in imports()
            and "instructions/profile.md" not in imports()
            and '"~/.claude/instructions/research-tree.md"' in jsonc
            and "instructions/profile.md" not in jsonc
        ),
        "CLAUDE.md imports research-tree.md, and opencode.jsonc lists it",
    )

    # Each `@` import of CLAUDE.md has a source in the plan: an import with none loads nothing.
    base, claude, tree = fresh(["instructions/research-tree.md"])
    with contextlib.redirect_stdout(io.StringIO()):
        planned = {dst for dst, _, _ in claude_plan(render_profile.load(base / "profile.toml"))}
    case(
        lambda: "RTK.md" in imports() and all(i in planned for i in imports()),
        f"each @ import of CLAUDE.md has a source in the plan: {imports()}, "
        f"{[i for i in imports() if i not in planned]} with none",
    )

    # The stamp: --apply writes the sources and the digest of the `SessionStart` hook,
    # hooks/install-drift.py, over their files; an edit in a source is a change of the stamp.
    hook = install.drift_hook()
    stamp_line = re.compile(rf"^~/\.claude/{re.escape(install.STAMP)}\s+(\S+)", re.M)
    base, claude, tree = fresh(["rules/x.md", "README.md", "agents/private.md"])
    code, text = run(base, "--apply")
    again, text2 = run(base)

    def stamp():
        return json_value((claude / install.STAMP).read_text(), install.STAMP)

    sources = [
        *([str(REPO / d), d, [], []] for d in ["agents", "skills", "rules", "instructions", "commands"]),
        [str(REPO / "adapters" / "claude"), "", ["adapter.py", "fixtures"], []],
        [str(REPO / "hooks"), "hooks", ["probe.py"], []],
        [str(tree), "", ["README.md"], ["agents", "hooks"]],
    ]
    case(
        lambda: (
            code == 0
            and again == 0
            and stamp()["sources"] == sources
            and stamp()["digest"] == hook.digest(sources)
            and stamp_line.findall(text) == ["INSTALL"]
            and stamp_line.findall(text2) == ["already"]
            and mode(claude / install.STAMP) == 0o644
        ),
        f"--apply writes the stamp over the five neutral directories, adapters/claude/, hooks/ and the tree "
        f"instructions, and the dry run after it "
        f"finds it identical: {code}, {again}, {stamp_line.findall(text)}, {stamp_line.findall(text2)}",
    )
    (tree / "rules" / "x.md").write_text(f"{RULE_HEAD}an edit\n")
    code, text = run(base)
    case(
        lambda: code == 1 and stamp_line.findall(text) == ["REPLACE"],
        f"an edit in the tree instructions makes the stamp a change: {code}, {stamp_line.findall(text)}",
    )
    # The hook's files are the planned files, and its digest of the sources is the digest of the
    # planned bytes and modes, which the stamp records.
    profile = render_profile.load(base / "profile.toml")
    with mock.patch.dict(os.environ, HOME=str(base / "home")), contextlib.redirect_stdout(io.StringIO()):
        plan = claude_plan(profile)
    planned = [dst for dst, _, _ in plan]
    case(
        lambda: (
            [dst for dst, _, _ in hook.files(sources)] == planned
            and len(planned) > 50
            and hook.digest(sources) == hook.digest_of(plan)
        ),
        f"the hook's files are the {len(planned)} planned files, in the same order, with the planned bytes and "
        f"modes: {sorted(set(planned) ^ {dst for dst, _, _ in hook.files(sources)})}",
    )
    # The stamp is over the bytes that --apply installs, not over the sources read again after the
    # layer: a source edited while the apply runs is installed with its old bytes, and the hook warns.
    base, claude, tree = fresh(["rules/x.md"])

    def julia_env_and_an_edit(apply):
        (tree / "rules" / "x.md").write_text("an edit made while the apply runs\n")
        return 0

    with mock.patch.object(install, "install_julia_env", julia_env_and_an_edit):
        code, text = inproc(base, None, apply=True)
    warning = hook.check(str(base / "home")) or ""
    case(
        lambda: (
            code == 0
            and (claude / "rules" / "x.md").read_text() != (tree / "rules" / "x.md").read_text()
            and "behind its sources" in warning
        ),
        f"a source edited after the plan is read, while --apply runs, leaves a stamp that the hook warns on: "
        f"{code}, {warning[:80]!r}",
    )

    # The stamp names each source of this repository below the profile's `harness` path, whatever
    # checkout runs the apply: a second checkout with the same sources finds the stamp identical and
    # writes the same bytes, and the hook reads the profile's checkout. The scratch profile names this one.
    other = tmp / "checkout-2"
    git_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    listed = subprocess.run(
        ["git", "ls-files", "-z"],  # noqa: S607 -- git runs from PATH
        cwd=REPO,
        capture_output=True,
        text=True,
        env=git_env,
        check=False,  # outside a git checkout the list is empty, and the case below is wrong
        timeout=60,
    ).stdout
    for rel in filter(None, listed.split("\0")):
        if (REPO / rel).is_file():
            (other / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / rel, other / rel)
    base, claude, tree = fresh(["rules/x.md"])
    code, text = run(base, "--apply")
    first = (claude / install.STAMP).read_bytes() if code == 0 else b""

    def run_other(*argv):
        p = subprocess.run(
            [
                sys.executable,
                str(other / "bin" / "harness"),
                "--profile",
                str(base / "profile.toml"),
                "--models",
                str(REPO / "examples" / "models.toml"),
                "install",
                *argv,
            ],
            capture_output=True,
            text=True,
            env=scratch.env(base),
            cwd=base,
            timeout=60,
            check=False,
        )
        return p.returncode, p.stdout + p.stderr

    dry, text2 = run_other()
    applied, text3 = run_other("--apply")
    second = (claude / install.STAMP).read_bytes() if (claude / install.STAMP).is_file() else b""
    named = [s[0] for s in json_value(second.decode(), install.STAMP)["sources"]] if second else []
    warning = hook.check(str(base / "home"))
    case(
        lambda: (
            code == 0
            and stamp_line.findall(text2) == ["already"]
            and applied == 0
            and second == first
            and named == [s[0] for s in sources[:-1]] + [str(tree)]
            and warning is None
        ),
        f"a dry run and an --apply from a second checkout find the stamp identical, and it names the profile's "
        f"checkout: {code}, {dry}, {applied}, {stamp_line.findall(text2)}, {named[:1]}, {warning!r}, {tail(text3)}",
    )

    # In the adapter's plan: the profile's `harness` path names the repository's sources; with no
    # `harness` key the running checkout does; a value that is not an absolute path exits 2, and so
    # does one that is not a string, in the loader.
    unset = base / "profile-without-harness.toml"
    unset.write_text(re.sub(r"(?m)^harness = .*\n", "", (base / "profile.toml").read_text()))

    def planned_stamp(value: str | None) -> list[str] | str:
        """The source directories of the planned stamp with the profile's `harness` set to `value`,
        or with no such key for None, or the message of a refusal."""
        try:
            loaded = render_profile.load(unset)
        except HarnessError as e:
            return str(e)
        prof = loaded if value is None else dataclasses.replace(loaded, harness=value)
        ctx = argparse.Namespace(
            profile=prof,
            models=REPO / "examples" / "models.toml",
            args=argparse.Namespace(profile=str(base / "profile.toml")),
        )
        try:
            with (
                mock.patch.dict(os.environ, HOME=str(base / "home")),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                files = this.plan(ctx).files
        except HarnessError as e:
            return str(e)
        stamp = next(f[1] for f in files if f[0].name == install.STAMP)
        return [s[0] for s in json_value(stamp.decode(), install.STAMP)["sources"]]

    repository = [str(REPO / d) for d in NEUTRAL] + [str(CLAUDE_ADAPTER), str(REPO / "hooks")]
    elsewhere = ["/elsewhere/Harness/" + d for d in NEUTRAL] + [
        "/elsewhere/Harness/adapters/claude",
        "/elsewhere/Harness/hooks",
    ]
    for value, expected in [
        ("/elsewhere/Harness", elsewhere + [str(tree)]),
        ("/elsewhere/Harness/", elsewhere + [str(tree)]),
        (None, repository + [str(tree)]),
    ]:
        got = planned_stamp(value)
        case(
            lambda: got == expected,
            f"the planned stamp with harness = {value!r} names the sources {got if isinstance(got, str) else got[:1]}",
        )
    for value in ["relative/Harness", ""]:
        got = planned_stamp(value)
        case(
            lambda: isinstance(got, str) and got.startswith("harness: ") and "absolute path" in got,
            f"a profile with harness = {value!r} exits 2 and names the key: {got if isinstance(got, str) else got[:1]}",
        )
    listed = base / "profile-harness-list.toml"
    # The key goes first: the scratch profile ends with its [setup] table.
    listed.write_text('harness = ["/elsewhere/Harness"]\n' + unset.read_text())
    try:
        refusal = f"loaded {render_profile.load(listed)}"
    except HarnessError as e:
        refusal = str(e)
    case(
        lambda: str(listed) in refusal and "`harness`" in refusal and "a string" in refusal,
        f"a profile with harness = ['/elsewhere/Harness'] exits 2 and names the key: {refusal}",
    )

    # Every installed path, the stamp included, is an `Edit` deny of the settings template, and the
    # paths the desktop app and the sessions write below ~/.claude stay writable.
    def edit_rule(pattern):
        """The regular expression of an `Edit` rule's absolute path: `**` any path, `*` one name."""
        parts = re.split(r"(\*\*/?|\*)", pattern)
        return re.compile(
            "".join(".*" if p.startswith("**") else "[^/]*" if p == "*" else re.escape(p) for p in parts)
            + r"\Z"
        )

    template = REPO / "settings" / "settings.proposal.json"
    proposal = json_value(render_profile.render_file(template, profile), str(template))
    denies = [
        edit_rule(r[len("Edit(") : -1]) for r in proposal["permissions"]["deny"] if r.startswith("Edit(")
    ]
    root = "/" + profile.home + "/.claude/"
    open_paths = [
        "skills/synced/s/SKILL.md",
        f"projects/{profile.memory_project}/memory/m.md",
        "plans/p.md",
        "workflows/w.md",
        "skills/.claude/.cc-writes/x",
        "history.jsonl",
    ]
    for rel in planned + [install.STAMP]:
        case(
            lambda: any(d.match(root + rel) for d in denies),
            f"~/.claude/{rel} is an Edit deny of the settings template",
        )
    for rel in open_paths:
        case(
            lambda: not any(d.match(root + rel) for d in denies),
            f"~/.claude/{rel} is not an Edit deny of the settings template",
        )
    kaimon_cases(scratch)


def kaimon_cases(scratch: Any) -> None:
    """The Kaimon entry of each .claude.json: no file, no entry and a warning; no token file, each
    file left and one warning; a file that the sandbox hides not reported as missing; the entry
    with the token of the file set and every other byte kept, mode 600, no backup, the token never
    printed; an old entry and an old token replaced; and a file that the install cannot merge left
    as it is, as a refusal of the plan."""
    fresh, run, case, refused, tail, mode = (
        scratch.fresh,
        scratch.run,
        scratch.case,
        scratch.refused,
        scratch.tail,
        scratch.mode,
    )
    line = re.compile(r"^(~/(?:\.config/claudex/)?\.claude\.json)\s+(.+)$", re.M)

    base, _, _ = fresh()
    home = base / "home"
    configs = [home / ".claude.json", home / CLAUDEX / ".claude.json"]
    code, out = run(base, "--apply")
    case(
        lambda: (
            code == 0
            and not line.findall(out)
            and "~/.claude.json does not exist, so claude has no Kaimon entry." in out
            and "~/.config/claudex/.claude.json does not exist, so claudex has no Kaimon entry." in out
            and not any(c.exists(follow_symlinks=False) for c in configs)
        ),
        f"without a .claude.json, the install warns for each and makes none: {code}, {line.findall(out)}, "
        f"{tail(out)!r}",
    )

    own = (
        '{\n  "numStartups": 3,\n  "mcpServers": {\n    "other": {"command": "x"}\n  },\n  "userID": "u"\n}\n'
    )
    configs[0].write_text(own)
    configs[0].chmod(0o644)
    old = {"type": "http", "url": "http://127.0.0.1:2828", "headers": {"Authorization": "Bearer old"}}
    claudex = json.dumps({"mcpServers": {"kaimon": old}}, indent=2) + "\n"
    configs[1].write_text(claudex)
    code, out = run(base, "--apply")
    case(
        lambda: (
            code == 0
            and not line.findall(out)
            and "auth-token does not exist; the install writes no Kaimon entry into a .claude.json" in out
            and configs[0].read_text() == own
            and configs[1].read_text() == claudex
        ),
        f"without a token file, the install warns once and leaves each .claude.json as it is: {code}, "
        f"{line.findall(out)}, {tail(out)!r}",
    )
    # A session's sandbox hides a .claude.json from the install, and lstat fails with EPERM: the file
    # is present, not missing, so the dry run gives no "does not exist" warning for it.
    real_lstat = os.lstat

    def hiding(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        if pathlib.Path(path) == configs[1]:
            raise PermissionError(errno.EPERM, "Operation not permitted", str(path))
        return real_lstat(path, *args, **kwargs)

    with mock.patch.object(os, "lstat", hiding):
        _, hidden, _ = kaimon_files(home)
    case(
        lambda: (
            len(hidden) == 1
            and hidden[0][0].endswith(
                "auth-token does not exist; the install writes no Kaimon entry into a "
                ".claude.json and leaves each as it is."
            )
        ),
        f"a .claude.json that the sandbox hides is not reported as missing; the only warning is the token's: "
        f"{hidden}",
    )

    token = home / ".config" / "kaimon" / "auth-token"
    token.parent.mkdir(parents=True)
    fsutil.write_private(token, b"fake-token-of-the-cases\n")
    code, dry = run(base)
    case(
        lambda: (
            code == 1
            and line.findall(dry)
            == [("~/.claude.json", "REPLACE"), ("~/.config/claudex/.claude.json", "REPLACE")]
            and "fake-token-of-the-cases" not in dry
        ),
        f"the dry run lists both files as REPLACE, exits 1 and never prints the token: {code}, "
        f"{line.findall(dry)}",
    )
    code, out = run(base, "--apply")
    got = [json_value(c.read_text(), str(c)) for c in configs]
    want = kaimon_entry("fake-token-of-the-cases")
    case(
        lambda: (
            code == 0
            and want["headers"] == {"Authorization": "Bearer fake-token-of-the-cases"}
            and got[0]
            == {"numStartups": 3, "mcpServers": {"other": {"command": "x"}, "kaimon": want}, "userID": "u"}
            and got[1] == {"mcpServers": {"kaimon": want}}
            and configs[0]
            .read_text()
            .startswith('{\n  "numStartups": 3,\n  "mcpServers": {\n    "other": {"command": "x"}')
            and all(mode(c) == 0o600 for c in configs)
            and not [p for c in configs for p in c.parent.glob(".claude.json.bak-*")]
            and "fake-token-of-the-cases" not in out
        ),
        f"--apply sets mcpServers.kaimon with the token of the file in both files, replaces the old entry, "
        f"keeps every other key and byte, mode 600, no backup, and never prints the token: {code}, {got}, "
        f"{tail(out)!r}",
    )
    code, again = run(base)
    case(
        lambda: (
            code == 0
            and line.findall(again)
            == [
                ("~/.claude.json", "already identical"),
                ("~/.config/claudex/.claude.json", "already identical"),
            ]
        ),
        f"a second dry run finds both files identical: {code}, {line.findall(again)}",
    )
    token.write_text("another-token\n")
    code, out = run(base, "--apply")
    got = [json_value(c.read_text(), str(c)) for c in configs]
    case(
        lambda: (
            code == 0
            and got[0]["mcpServers"]["kaimon"]
            == got[1]["mcpServers"]["kaimon"]
            == kaimon_entry("another-token")
            and all(mode(c) == 0o600 for c in configs)
            and not [p for c in configs for p in c.parent.glob(".claude.json.bak-*")]
        ),
        f"a new token in the file is the bearer of both entries, and no backup holds the old one: "
        f"{code}, {got}",
    )

    def with_token(base: pathlib.Path) -> None:
        path = base / "home" / ".config" / "kaimon" / "auth-token"
        path.parent.mkdir(parents=True)
        fsutil.write_private(path, b"fake-token-of-the-cases\n")

    for label, text in [
        ("whose mcpServers is no object", '{"mcpServers": []}\n'),
        ("that is no JSON", "{\n"),
        ("that holds a key twice", '{"a": 1, "a": 2}\n'),
    ]:
        base, _, _ = fresh()
        with_token(base)
        config = base / "home" / ".claude.json"
        config.write_text(text)
        code, out = run(base, "--apply")
        case(
            lambda: (
                refused(code, out)
                and str(config) in out
                and config.read_text() == text
                and re.search(r"^~/\.claude\.json\s+REFUSED — the Kaimon entry cannot be merged$", out, re.M)
                and (base / "home" / ".claude" / "settings.json").is_file()
            ),
            f"a ~/.claude.json {label} is a REFUSED line, is left as it was, the other files are installed, "
            f"and the install exits 2 and names the file: {code}, {tail(out)!r}",
        )
    base, _, _ = fresh()
    with_token(base)
    config = base / "home" / ".claude.json"
    (base / "elsewhere.json").write_text("{}\n")
    config.symlink_to(base / "elsewhere.json")
    code, out = run(base, "--apply")
    case(
        lambda: (
            refused(code, out)
            and config.is_symlink()
            and (base / "elsewhere.json").read_text() == "{}\n"
            and re.search(r"^~/\.claude\.json\s+REFUSED — the Kaimon entry cannot be merged$", out, re.M)
            and (base / "home" / ".claude" / "settings.json").is_file()
        ),
        f"a ~/.claude.json that is a symbolic link is a REFUSED line, nothing is written through it, the "
        f"other files are installed, and the install exits 2: {code}, {tail(out)!r}",
    )
    # With lean_project set, lean-lsp is merged into .claude.json alongside kaimon.
    base, _, _ = fresh()
    with_token(base)
    (base / "home" / ".claude.json").write_text("{}\n", encoding="utf-8")
    profile_path = base / "profile.toml"
    profile_path.write_text(
        'lean_project = "~/Research/ExampleFormal"\n' + profile_path.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    code, out = run(base, "--apply")
    got_lean = jsonio.load(base / "home" / ".claude.json")
    want_lean: dict[str, JsonValue] = {
        "type": "stdio",
        "command": "/home/example/.local/bin/lean-lsp-mcp",
        "args": [],
        "env": {"LEAN_PROJECT_PATH": "/home/example/Research/ExampleFormal"},
    }
    lean_servers = got_lean.get("mcpServers")
    case(
        lambda: (
            code == 0
            and isinstance(lean_servers, dict)
            and lean_servers.get("lean-lsp") == want_lean
            and "kaimon" in lean_servers
        ),
        f"with lean_project set, --apply merges lean-lsp alongside kaimon in ~/.claude.json: "
        f"{code}, {got_lean}",
    )
