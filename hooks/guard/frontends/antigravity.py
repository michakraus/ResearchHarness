"""Antigravity's table: its `PreToolUse` payload as a `Call`, the checks of each tool, and a
`Verdict` as Antigravity's answer.

Antigravity runs the guard for each tool call (`hooks.json`, matcher `*`) and gives it the call as
JSON on stdin: `toolCall.name`, `toolCall.args` and `workspacePaths`. The guard answers with one
JSON object on stdout and exit 0:

    {"decision": "deny", "reason": …}       a check refuses the call
    {"decision": "force_ask", "reason": …}  a check asks the user
    {"decision": "allow"}                   every check passes for ALLOWED_TOOLS or in-Research read_resource
    {"decision": "ask"}                     every check passes for any other tool

`ask` leaves Antigravity's own policy in force: its permission rules and its preset decide, as with
no hook. A neutral `allow` is answered as a pass, so a check grants nothing beyond that policy.
Antigravity's UI tools (`UI_TOOLS`), agent tools (`AGENT_TOOLS`) and read-only resource listing
(`MCP_META_TOOLS`) carry no file path, command or network request and have no "Always Allow" grant
in the app, so `ask` prompts on each call; a pass on them answers `allow` while a denial or ask
from any check still wins. `read_resource` answers `allow` on a pass only when its `Uri` is a
local `file://` URI without query, fragment, carriage return, newline, tab, backslash or `..`
segment that resolves at or below `~/Research` (after decoding and symlink resolution), and `ask`
for every other URI; for local `file://` URIs its decoded file path also meets the path list, so a
denied path inside or outside `~/Research` is still refused. The web search
`search_web` (`SEARCH_TOOLS`) has no such grant either, and Claude Code's template allows its
`WebSearch`, so a pass on it, after the web check, answers `allow` too. The built-in browser tool
`webview_browser` (`BROWSER_TOOLS`) has no tool-level "Always Allow" grant either — the app's
Browser Actuation Rules govern its URLs and downloads — so a pass on it, after the web, token and
path checks, answers `allow` too. It never
answers `{}`, which Antigravity reads as a deny with an empty reason.

A `run_command` that it does not deny also gets `"overwrite": {"BypassSandbox": …}`, which replaces
that argument of the call: true only when the check `sandbox_lift` lifts the command, else false.
So the guard, not the agent, decides the sandbox of a command, as Claude Code's
`sandbox.excludedCommands` does, and an agent's own `BypassSandbox` on any other command is dropped.
A deny, and a call of any other tool, carries no `overwrite`.

A line that stays in the sandbox and has a top-level part that `git` leads, in any reading, is
refused (`git_kept`): the sandbox mounts only the workspace, so git cannot read `~/.gitconfig` and
stops with `Operation not permitted`, and a retry with `GIT_CONFIG_GLOBAL=/dev/null` in front
matches no grant, so the app asks the user. The reason names the forms that the lift takes. Git
inside `$( … )`, backticks or a compound command such as a loop is no top-level part and runs in
the sandbox; `x=$(git …)` is refused, because its reading has `x=$` as an assignment before `git`.

THE CALL. The working directory is the call's `Cwd`, its home form expanded and resolved against
the first of `workspacePaths`, else that first path (a sub-agent's `run_command` has a `Cwd`, the
main agent's does not); with neither, the call names none, and a check that must place a relative
path refuses it. The paths of a call are its arguments of PATH_KEYS (plus the decoded local
`file://` path of `Uri` for `read_resource`); those of WIDE_KEYS, and the
working directory that a `Cwd` names, are paths that the call reads below. Each tool of ACTIONS has
its neutral action; `call_mcp_tool` is the `mcp` call `<ServerName>.<ToolName>`, whose `Arguments`,
an object or the JSON text of one, a Kaimon `ex` or `manage_repl` call must hold and any other
Kaimon call may hold; `read_url_content`, `search_web` and `webview_browser` are the `mcp` calls
`web.fetch` and `web.search` (WEB_TOOLS) with their string arguments; any other tool is an `mcp`
call by its own name, which only the path list checks.

THE CHECKS: the path list, `guard-paths.json` two directories above this package, as
`harness install` renders it, on every call (`path_list`); on a shell call also the ten shell
checks and the work-tree check of `sandbox_semantics`, whose other shapes describe Claude Code's
sandbox alone; on an `mcp` call also the Kaimon check, the web check and the token check, which
read the string arguments of a Kaimon or a web call: a call to another server carries none.

A payload that the table cannot read is refused: bytes that are not UTF-8, a text that `jsonio`
refuses, no object `toolCall`, no string `name`, `args` that are no object, a `run_command` without
a string `CommandLine`, with one that no UTF-8 encodes (a lone surrogate) or with one of more than
MAX_COMMAND bytes of UTF-8, a Kaimon `ex` or `manage_repl` call without `Arguments`, and a
Kaimon call whose `Arguments` are neither an object nor the JSON text of one.
"""

import json
import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path, PurePosixPath
from typing import TextIO
from urllib.parse import unquote, urlsplit

# The table imports its package by its absolute name `guard`: `__main__` puts the package's parent
# directory first on `sys.path`, and the `OWN` entry of `lib/harness/strict.py` allows the name here.
from guard import (
    HarnessError,
    agentbox_worktree,
    gh_api_writes,
    gh_pr_create,
    gh_watch_interval,
    git_archive_output,
    git_no_verify,
    git_push_delete,
    git_writes,
    kaimon_session,
    no_blind_stage,
    no_shell_file_write,
    path_list,
    paths,
    rm_scope,
    sandbox_lift,
    sandbox_semantics,
    token_forms,
    web_identity,
)
from guard.contract import PASS, Action, Call, Verdict, strongest
from guard.jsonio import JsonValue, loads
from guard.sandbox_semantics import part_head, parts
from guard.shell import readings

type Check = Callable[[Call], Verdict]

# The longest command the guard reads: 1 MiB of UTF-8.
MAX_COMMAND = 1024 * 1024
# The path list that `harness install` renders beside the `hooks/` directory that holds the package.
PATH_LIST = str(Path(__file__).parents[3] / "guard-paths.json")
# How the path list reads a command: a glob path reaches only the names that its glob segment
# matches, so a pattern such as awk's `/^## \[Unreleased\]/` reaches no denied path below `/`.
READING = path_list.Reading(segment_glob=True)
# The neutral action of each tool, of both tool families: the main agent's `read_file`,
# `write_file` and `edit_file`, and a sub-agent's `view_file`, `write_to_file`,
# `replace_file_content`, `multi_replace_file_content`, `grep_search`, `find_by_name` and
# `list_dir`.
ACTIONS: dict[str, Action] = {
    "run_command": "shell",
    "view_file": "read",
    "read_file": "read",
    "list_dir": "read",
    "find_by_name": "read",
    "grep_search": "read",
    "codebase_search": "read",
    "write_to_file": "write",
    "write_file": "write",
    "replace_file_content": "edit",
    "multi_replace_file_content": "edit",
    "edit_file": "edit",
    "call_mcp_tool": "mcp",
    "invoke_subagent": "subagent",
}
# The arguments that hold a path, and those that hold a path below which the call reads.
PATH_KEYS = ("Path", "AbsolutePath", "TargetFile", "SearchDirectory", "DirectoryPath", "ScriptPath")
WIDE_KEYS = ("SearchPath",)
# The Kaimon tools whose call must hold `Arguments`; the check reads the `Arguments` of any Kaimon
# call that holds them.
KAIMON = "kaimon"
KAIMON_TOOLS = ("ex", "manage_repl")
# The neutral names of Antigravity's web tools.
WEB_TOOLS = {
    "read_url_content": "web.fetch",
    "search_web": "web.search",
    "webview_browser": "web.fetch",
}
# Antigravity's UI tools: side-effect-free progress updates and user prompts that have no
# "Always Allow" grant in the app, so the guard answers `allow` once every check passes.
UI_TOOLS: frozenset[str] = frozenset(("update_focus", "update_steps", "ask_question"))
# Antigravity's agent tools: a message to another agent of the session, a wake-up of the agent
# itself, the list, status or stop of its own background tasks and subagents, the definition or
# start of a subagent, and the structured result with which a subagent ends. They carry no path,
# command or network request and have no "Always Allow" grant in the app either; each tool call of
# a started subagent passes the guard on its own.
AGENT_TOOLS: frozenset[str] = frozenset(
    (
        "send_message",
        "schedule",
        "manage_task",
        "manage_subagents",
        "invoke_subagent",
        "define_subagent",
        "finish",
    )
)
# Read-only MCP resource discovery that carries no file path, command or network request and has
# no "Always Allow" grant in the app.
MCP_META_TOOLS: frozenset[str] = frozenset(("list_resources",))
# Antigravity's web search: Claude Code's template allows `WebSearch`, and the app has no
# "Always Allow" grant for `search_web`, so the guard answers `allow` once every check passes; the
# web check reads the query first. `read_url_content` keeps `ask` after the network deny check,
# so the app's `read_url(<host>)` grants decide hosts that are not denied.
SEARCH_TOOLS: frozenset[str] = frozenset(("search_web",))
# Antigravity's built-in browser tool: it has no tool-level "Always Allow" grant in the app, where
# Browser Actuation Rules (`execute_url`, `download_url`) govern its domains and downloads, so the
# guard answers `allow` once every check passes; the web, token and path checks still read its
# arguments first.
BROWSER_TOOLS: frozenset[str] = frozenset(("webview_browser",))
# The tools on which every pass answers `allow`.
ALLOWED_TOOLS: frozenset[str] = UI_TOOLS | AGENT_TOOLS | MCP_META_TOOLS | SEARCH_TOOLS | BROWSER_TOOLS
# The reason of `git_kept`.
GIT_KEPT_MESSAGE = """Refused: git in a line that stays in Antigravity's sandbox

The sandbox mounts only the workspace, so git cannot read ~/.gitconfig there and stops with
`Operation not permitted`. A `cd`, an assignment such as `GIT_CONFIG_GLOBAL=/dev/null`, a
redirection to a file or another program on the line keeps it in the sandbox. So does a `#` or
non-ASCII character anywhere on the line, a `$`, `!`, backtick or backslash outside single quotes,
a glob or brace outside quotes, or a Git subcommand or option that is outside the lift allowlist.

Run an approved Git command on its own so the guard can lift it and `command(git)` can grant it:

    git -C <repository> <subcommand> ...

Several git commands may share the line, joined by `&&`. With the call's `Cwd` set to the
repository, `-C` is not needed. Run any other program in a call of its own. For a commit message
with such a character, write the message to a file in the workspace and run
`git -C <repository> commit -F <file>`."""
GIT_KEPT = Verdict("deny", GIT_KEPT_MESSAGE)


def listed(call: Call) -> Verdict:
    """The path list's verdict on `call`."""
    return path_list.check(call, PATH_LIST, READING)


# The checks of each action. The token check stands first in each list that holds it, before the
# path list too: another check's reason can quote its input, and the token check's reason never
# shows the token.
SHELL: tuple[Check, ...] = (
    token_forms.check,
    listed,
    no_blind_stage.check,
    no_shell_file_write.check,
    gh_api_writes.check,
    gh_pr_create.check,
    gh_watch_interval.check,
    agentbox_worktree.check,
    rm_scope.check,
    git_archive_output.check,
    git_writes.check,
    git_push_delete.check,
    git_no_verify.check,
    web_identity.check,
    sandbox_semantics.work_tree_check,
)
CHECKS: dict[Action, tuple[Check, ...]] = {
    "shell": SHELL,
    "read": (listed,),
    "write": (listed,),
    "edit": (listed,),
    "mcp": (token_forms.check, listed, kaimon_session.check, web_identity.check),
    "subagent": (listed,),
}


def read(data: bytes) -> tuple[str, dict[str, JsonValue], str | None]:
    """The tool name, the arguments and the first workspace path of the payload bytes `data`."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise HarnessError(f"the payload is not UTF-8: {error.reason} at byte {error.start}") from None
    payload = loads(text, where="the payload")
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        raise HarnessError("the payload has no object toolCall")
    name = tool_call.get("name")
    if not isinstance(name, str):
        raise HarnessError("the tool call has no string name")
    args = tool_call.get("args", {})
    if not isinstance(args, dict):
        raise HarnessError(f"the args of {name} are no object")
    workspaces = payload.get("workspacePaths")
    first = workspaces[0] if isinstance(workspaces, list) and workspaces else None
    workspace = first if isinstance(first, str) and PurePosixPath(first).is_absolute() else None
    return name, args, workspace


def normalised(path: str) -> str:
    """The absolute path `path` normalised as text, as `posixpath.normpath` does: a leading `//`
    kept, which POSIX leaves to the system."""
    lead = "//" if path.startswith("//") and not path.startswith("///") else "/"
    return lead + path_list.normal(path)[1:]


def working_directory(args: dict[str, JsonValue], workspace: str | None) -> str | None:
    """The call's `Cwd`, its home form expanded and resolved against `workspace`, else `workspace`;
    None when neither places it."""
    given = args.get("Cwd")
    if not isinstance(given, str):
        return workspace
    path = path_list.expanded(given)
    if PurePosixPath(path).is_absolute():
        return normalised(path)
    return None if workspace is None else normalised(workspace + "/" + path)


def kaimon_arguments(args: dict[str, JsonValue]) -> tuple[tuple[str, str], ...]:
    """The string arguments of a Kaimon call's `Arguments`, an object or the JSON text of one."""
    given = args.get("Arguments")
    if isinstance(given, str):
        given = loads(given, where="the Kaimon Arguments")
    if not isinstance(given, dict):
        raise HarnessError("the Kaimon call holds no object of Arguments")
    return tuple((key, value) for key, value in given.items() if isinstance(value, str))


def resource_file_path(uri: object) -> str | None:
    """The decoded absolute POSIX path of a local `file://` URI, or None for any other URI."""
    if not isinstance(uri, str):
        return None
    try:
        parsed = urlsplit(uri)
        if parsed.scheme.lower() != "file" or parsed.netloc.lower() not in ("", "localhost"):
            return None
        decoded = unquote(parsed.path, errors="strict")
    except ValueError:
        return None
    if not decoded.startswith("/") or "\0" in decoded:
        return None
    return decoded


def resource_in_research(args: dict[str, JsonValue]) -> bool:
    """True when `args['Uri']` is a local `file://` URI without query, fragment, stripped control
    characters, backslashes or `..` segments that resolves at or below `~/Research`."""
    uri = args.get("Uri")
    if not isinstance(uri, str) or any(char in uri for char in "?#\r\n\t"):
        return False
    path = resource_file_path(uri)
    if path is None or "\\" in path or ".." in path.split("/"):
        return False
    try:
        root = paths.physical_path(str(Path(Path.home(), "Research")), allow_missing=True)
        target = paths.physical_path(path, allow_missing=True)
    except OSError, RuntimeError, ValueError:
        return False
    return PurePosixPath(target).is_relative_to(PurePosixPath(root))


def call_of(name: str, args: dict[str, JsonValue], workspace: str | None) -> Call:
    """The `Call` of the tool `name` with the arguments `args`."""
    cwd = working_directory(args, workspace)
    paths = tuple(value for key in PATH_KEYS if isinstance(value := args.get(key), str))
    if name == "read_resource":
        resource_path = resource_file_path(args.get("Uri"))
        if resource_path is not None:
            paths += (resource_path,)
    wide = tuple(value for key in WIDE_KEYS if isinstance(value := args.get(key), str))
    given = args.get("Cwd")
    if isinstance(given, str):
        # The directory that `Cwd` names, or `Cwd` itself when nothing places it.
        wide += (given if cwd is None else cwd,)
    action = ACTIONS.get(name, "mcp")
    if action == "shell":
        command = args.get("CommandLine")
        if not isinstance(command, str):
            raise HarnessError("the run_command call holds no string CommandLine")
        try:
            size = len(command.encode("utf-8"))
        except UnicodeEncodeError as error:
            raise HarnessError(f"the command is no UTF-8 text: {error.reason} at {error.start}") from None
        if size > MAX_COMMAND:
            raise HarnessError(
                f"the command holds {size} bytes, more than the {MAX_COMMAND} that the guard reads"
            )
        return Call("shell", command, paths, cwd, "main", wide=wide)
    if name in WEB_TOOLS:
        return Call("mcp", WEB_TOOLS[name], paths, cwd, "main", web_identity.string_arguments(args), wide)
    if name != "call_mcp_tool":
        return Call(action, name, paths, cwd, "main", wide=wide)
    server, tool = args.get("ServerName"), args.get("ToolName")
    if not isinstance(server, str) or not isinstance(tool, str):
        return Call("mcp", name, paths, cwd, "main", wide=wide)
    held = server == KAIMON and (tool in KAIMON_TOOLS or "Arguments" in args)
    arguments = kaimon_arguments(args) if held else ()
    return Call("mcp", f"{server}.{tool}", paths, cwd, "main", arguments, wide)


def git_kept(command: str) -> Verdict:
    """`deny` for `command` when a top-level part of any of its readings has the program `git`, a
    leading assignment or directory skipped; else `PASS`, also for a line that no reading reads.
    The caller asks only for a line that stays in the sandbox."""
    for tokens in readings(command) or ():
        if any(part_head(words)[0] == "git" for words in parts(tokens)[0]):
            return GIT_KEPT
    return PASS


def web_denial(args: dict[str, JsonValue]) -> Verdict:
    """Apply rendered WebFetch host denials before Antigravity checks its saved grants."""
    rules = path_list.listed(PATH_LIST, "web_deny")
    if isinstance(rules, str):
        return Verdict("deny", rules)
    if not rules:
        return PASS
    url = args.get("Url")
    try:
        parts = urlsplit(url) if isinstance(url, str) else None
        host = ""
        if parts and parts.scheme in ("http", "https") and parts.hostname and "\\" not in parts.netloc:
            # Validate the port even though WebFetch policy only matches hosts.
            _ = parts.port
            host = unquote(parts.hostname, errors="strict").lower().removesuffix(".")
            if not re.fullmatch(r"[a-z0-9._-]+|[a-f0-9:.]+", host):
                host = ""
    except ValueError:
        host = ""
    if not host:
        return Verdict("deny", "The URL has no supported HTTP(S) host to check against the network policy.")
    # Match as the network overlay does: exact hosts, strict subdomains for *.X, or every host.
    if any(
        rule in ("*", host) or (rule.startswith("*.") and host.endswith(rule[1:]))
        for rule in (entry.lower() for entry in rules)
    ):
        return Verdict("deny", "The network policy denies this URL's host.")
    return PASS


def decide(data: bytes) -> tuple[Verdict, bool, bool]:
    """The guard's verdict on the payload bytes `data`, the strongest verdict of the tool's checks,
    with the `sandbox` of `sandbox_lift` on a shell call that it does not deny, and `git_kept` on
    one that stays in the sandbox; whether the call is a shell call; and whether a pass answers
    `allow` (true for `ALLOWED_TOOLS` and for `read_resource` inside `~/Research`)."""
    name, args, workspace = read(data)
    call = call_of(name, args, workspace)
    verdict = strongest(check(call) for check in CHECKS[call.action])
    if name == "read_url_content" and verdict.decision != "deny":
        verdict = strongest((verdict, web_denial(args)))
    shell = call.action == "shell"
    if shell and verdict.decision != "deny":
        sandbox = sandbox_lift.check(call).sandbox
        if sandbox == "keep":
            verdict = strongest((verdict, git_kept(call.command)))
        verdict = replace(verdict, sandbox=sandbox)
    allow = name in ALLOWED_TOOLS or (name == "read_resource" and resource_in_research(args))
    return verdict, shell, allow


def render(verdict: Verdict, *, shell: bool, allow: bool = False) -> dict[str, object]:
    """The verdict as Antigravity reads it: `deny` as `deny` with its reason, `ask` as `force_ask`
    with its reason, a pass with `allow` on a non-shell call as `allow`, and anything else as
    `ask`; on a shell call that it does not deny, the `BypassSandbox` that the verdict's `sandbox`
    gives."""
    if verdict.decision == "deny":
        return {"decision": "deny", "reason": verdict.reason}
    if verdict.decision == "ask":
        found: dict[str, object] = {"decision": "force_ask", "reason": verdict.reason}
    elif allow and not shell:
        return {"decision": "allow"}
    else:
        found = {"decision": "ask"}
    if shell:
        found["overwrite"] = {"BypassSandbox": verdict.sandbox != "keep"}
    return found


def answer(verdict: Verdict, stdout: TextIO, *, shell: bool, allow: bool = False) -> int:
    """Write the verdict as Antigravity reads it, and return the exit status, 0."""
    stdout.write(json.dumps(render(verdict, shell=shell, allow=allow)) + "\n")
    return 0
