"""Claude Code's table: its `PreToolUse` payload as a `Call`, the checks of each tool, and a
`Verdict` as Claude Code's answer.

The payload is a JSON object with `tool_name`, `tool_input` and, as a rule, `cwd`; a sub-agent's
payload also holds `agent_id`. A payload that the table cannot read is refused: bytes that are not
UTF-8, a text that `jsonio` refuses, a top level that is no object, and no string `tool_name`. A
tool that no entry of `TABLE` names then passes, its `tool_input` unread. For a tool that an entry
names, a `tool_input` that is no object is refused, and so is a `Bash` call without a string
`command`, with one that no UTF-8 encodes (a lone surrogate), or with a command of more than
`MAX_COMMAND` bytes of UTF-8.

Before it reads the payload, the table puts every call to the launcher check (`launcher.outside`),
and returns its refusal, so that a session outside `agentbox` gets the launcher's reason, for a tool
that no entry of `TABLE` names too.

Claude Code reads exit 2 as a denial and shows stderr to the model; exit 0 with a JSON
`permissionDecision` on stdout as that decision; exit 0 with no output as no decision.
"""

import json
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import TextIO

# The table imports its package by its absolute name `guard`: `__main__` puts the package's parent
# directory first on `sys.path`, and the `OWN` entry of `lib/harness/strict.py` allows the name here.
from guard import (
    HarnessError,
    agentbox_worktree,
    directory_scope,
    gh_api_writes,
    gh_pr_create,
    gh_watch_interval,
    git_archive_output,
    git_no_verify,
    git_push_delete,
    git_writes,
    kaimon_session,
    launcher,
    no_blind_stage,
    no_shell_file_write,
    rm_scope,
    sandbox_semantics,
    token_forms,
    web_identity,
)
from guard.contract import PASS, Call, Caller, Verdict, strongest
from guard.jsonio import JsonValue, loads

type Check = Callable[[Call], Verdict]

# The longest command the guard reads: 1 MiB of UTF-8.
MAX_COMMAND = 1024 * 1024

# The checks of a `Bash` call, in the order of their reasons when two give one decision. The token
# check stands first in each list of checks that holds it: another check's reason can quote its
# input, and the token check's reason never shows the token.
SHELL: tuple[Check, ...] = (
    token_forms.check,
    no_blind_stage.check,
    no_shell_file_write.check,
    agentbox_worktree.check,
    sandbox_semantics.check,
    gh_api_writes.check,
    gh_pr_create.check,
    gh_watch_interval.check,
    rm_scope.check,
    git_archive_output.check,
    git_writes.check,
    git_push_delete.check,
    git_no_verify.check,
    web_identity.check,
)

# (matcher, checks): the checks of each tool whose whole name the matcher reads. Claude Code runs
# the guard on every tool call, in the settings template's `PreToolUse` group of the matcher `*`,
# and a tool that no matcher reads gets no check of this table.
TABLE: tuple[tuple[re.Pattern[str], tuple[Check, ...]], ...] = (
    (re.compile(r"Bash"), SHELL),
    (re.compile(r"mcp__ccd_directory__.*|EnterWorktree|ExitWorktree"), (directory_scope.check,)),
    (re.compile(r"mcp__kaimon__.*"), (token_forms.check, kaimon_session.check)),
    (re.compile(r"WebFetch|WebSearch"), (token_forms.check, web_identity.check)),
)

# The neutral names of Claude Code's own worktree and web tools; an MCP tool's is `<server>.<tool>`.
OWN_TOOLS = {
    "EnterWorktree": "worktree.enter",
    "ExitWorktree": "worktree.exit",
    "WebFetch": "web.fetch",
    "WebSearch": "web.search",
}
MCP_SERVERS = {"mcp__kaimon__": "kaimon.", "mcp__ccd_directory__": "directory."}


def checks_of(tool: str) -> tuple[Check, ...]:
    """The checks of every entry of `TABLE` whose matcher matches the whole tool name."""
    return tuple(check for matcher, checks in TABLE if matcher.fullmatch(tool) for check in checks)


def read(data: bytes) -> tuple[str, dict[str, JsonValue]]:
    """The tool name and the payload object of the bytes `data`."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise HarnessError(f"the payload is not UTF-8: {error.reason} at byte {error.start}") from None
    payload = loads(text, where="the payload")
    tool = payload.get("tool_name")
    if not isinstance(tool, str):
        raise HarnessError("the payload has no string tool_name")
    return tool, payload


def neutral_name(tool: str) -> str:
    """The neutral name of a tool that is no shell tool."""
    if tool in OWN_TOOLS:
        return OWN_TOOLS[tool]
    for prefix, server in MCP_SERVERS.items():
        if tool.startswith(prefix):
            return server + tool.removeprefix(prefix)
    return tool


def mcp_arguments(tool_input: dict[str, JsonValue]) -> tuple[tuple[str, str], ...]:
    """The arguments that the checks of an `mcp` call read: each string argument, and
    `discard_changes` as `true` when it holds a value that is true."""
    found = [
        (key, value)
        for key, value in tool_input.items()
        if isinstance(value, str) and key != "discard_changes"
    ]
    if tool_input.get("discard_changes"):
        found.append(("discard_changes", "true"))
    return tuple(found)


def call_of(tool: str, payload: dict[str, JsonValue]) -> Call:
    """The `Call` of a payload whose tool an entry of `TABLE` names."""
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        raise HarnessError(f"the {tool} payload has no object tool_input")
    given = payload.get("cwd")
    cwd = given if isinstance(given, str) and PurePosixPath(given).is_absolute() else None
    caller: Caller = "sub" if "agent_id" in payload else "main"
    if tool == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            raise HarnessError("the Bash payload has no string command")
        try:
            size = len(command.encode("utf-8"))
        except UnicodeEncodeError as error:
            raise HarnessError(f"the command is no UTF-8 text: {error.reason} at {error.start}") from None
        if size > MAX_COMMAND:
            raise HarnessError(
                f"the command holds {size} bytes, more than the {MAX_COMMAND} that the guard reads"
            )
        return Call("shell", command, (), cwd, caller)
    path = tool_input.get("path")
    # A path that is no string resolves nowhere, as the empty path.
    paths = () if "path" not in tool_input else (path if isinstance(path, str) else "",)
    return Call("mcp", neutral_name(tool), paths, cwd, caller, mcp_arguments(tool_input))


def decide(data: bytes) -> Verdict:
    """The guard's verdict on the payload bytes `data`: the launcher check's refusal, else the
    strongest verdict of the tool's checks."""
    refused = launcher.outside("claude", str(Path.home()), os.environ, sys.platform)
    if refused.decision == "deny":
        return refused
    tool, payload = read(data)
    checks = checks_of(tool)
    if not checks:
        return PASS
    call = call_of(tool, payload)
    return strongest(check(call) for check in checks)


def answer(verdict: Verdict, stdout: TextIO, stderr: TextIO) -> int:
    """Write the verdict as Claude Code reads it, and return the exit status."""
    if verdict.decision == "deny":
        stderr.write(verdict.reason)
        return 2
    if verdict.decision in ("ask", "allow"):
        output = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": verdict.decision,
                "permissionDecisionReason": verdict.reason,
            }
        }
        stdout.write(json.dumps(output) + "\n")
    return 0
