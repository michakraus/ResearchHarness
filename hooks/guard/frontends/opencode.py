"""OpenCode's table: the message of the guard plugin `plugins/guards.ts` as a `Call`, the checks of
each tool, and a `Verdict` as the answer that the plugin applies.

The plugin sends each `tool.execute.before` event of OpenCode as one JSON object on stdin,
`{"event": {tool, sessionID, agent, messageID, id, input}, "directory": <the session's directory>}`,
and reads one object on stdout, `{"block": <bool>, "reason": <text>}`, after exit 0. It throws the
reason of a block, which refuses the call. OpenCode has no way for a plugin to ask the user, so an
`ask` is a block whose reason tells the model to ask the user in chat.

THE LAUNCHER. Before it reads its lists or the message, the table puts every call to the launcher
check (`launcher.outside`), and returns its refusal of a session outside `agentbox`.

THE LISTS. The table reads `guard-paths.json` beside the plugin, its `deny`, and the optional list
`$OPENCODE_CONFIG_DIR/guard-paths.json`, a further `deny` and an `allow`, before it reads the tool:
a list that is missing or cannot be used refuses every call. The path list reads OpenCode's form of
a command: each word, and each path that TEXT_PATH finds.

THE CALLS. `shell` is a shell call: `input.command`, in `input.workdir` resolved against the
session's directory, else in that directory; the `workdir` is also a path that the call reads
below. The command is checked as given and again with a leading `rtk ` removed, as the rtk plugin
rewrites it, and the stricter verdict holds. Under `agentbox`, the GPU shell check (`gpu_shell`)
refuses a shell `julia` run that names a GPU package, and names OpenCode's Kaimon tools as the route,
since the shell there has no GPU. A Kaimon tool `kaimon_<tool>` is the `mcp` call
`kaimon.<tool>` of the Kaimon check, and `webfetch` and `websearch` are the `mcp` calls `web.fetch`
and `web.search` of the web check; the token check reads both too. Every other tool passes,
`execute` too: code mode runs each tool that its code calls, such as `tools.kaimon.ex(…)`, through
the `execute.before` event of that tool's own id, `kaimon_ex`, so the nested call meets its checks.
A `fetch` of that code is an extension of `execute`, not a tool: no event fires for it, so no check
reads its request. The user accepts this gap.

A message that the table cannot read is refused: bytes that are not UTF-8, a text that `jsonio`
refuses, no object `event`, no string `tool`, an `input` that is no object, a `shell` call without a
string `command` or with one of more than MAX_COMMAND bytes of UTF-8.
"""

import functools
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
    gh_api_writes,
    gh_pr_create,
    gh_watch_interval,
    git_archive_output,
    git_no_verify,
    git_push_delete,
    git_writes,
    gpu_shell,
    kaimon_session,
    launcher,
    no_blind_stage,
    no_shell_file_write,
    path_list,
    plugin,
    rm_scope,
    sandbox_semantics,
    token_forms,
    web_identity,
)
from guard.contract import PASS, Call, Verdict, strongest
from guard.jsonio import JsonValue

type Check = Callable[[Call], Verdict]

# The longest command the guard reads: 1 MiB of UTF-8.
MAX_COMMAND = 1024 * 1024
# The path list that `harness install` renders beside the plugin, in `plugins/` beside `hooks/`.
PATH_LIST = str(Path(__file__).parents[3] / "plugins" / "guard-paths.json")
# The prefix of OpenCode's name of a Kaimon tool.
KAIMON = "kaimon_"
# The neutral names of OpenCode's web tools.
WEB_TOOLS = {"webfetch": "web.fetch", "websearch": "web.search"}
# A leading `rtk `, which the rtk plugin puts before a command that RTK rewrites.
RTK = re.compile(r"^\s*rtk\s+")
READING = path_list.Reading(text_paths=True)
ASK_USER = (
    "This call needs the approval of the user, and OpenCode cannot ask for it from a plugin. Do not "
    "run it in another form. Ask the user in chat, and give the user the command to run."
)


@functools.cache
def lists() -> path_list.Lists | str:
    """The rules of the plugin's path list and of the one in `$OPENCODE_CONFIG_DIR`, or the reason to
    refuse every call."""
    deny = path_list.path_rules(PATH_LIST, "deny")
    if isinstance(deny, str):
        return deny
    directory = os.environ.get("OPENCODE_CONFIG_DIR")
    local = path_list.local_rules(str(Path(directory, "guard-paths.json"))) if directory else ((), None)
    if isinstance(local, str):
        return local
    return path_list.Lists((*deny, *local[0]), (), (), local[1], READING)


def listed(call: Call) -> Verdict:
    """The path list's verdict on `call`."""
    found = lists()
    return Verdict("deny", found) if isinstance(found, str) else path_list.check_paths(call, found)


def gpu(call: Call) -> Verdict:
    """The GPU shell check's verdict on `call`, with OpenCode's Kaimon route."""
    return gpu_shell.check(call, "opencode")


# The checks of each kind of call. The token check stands first in each, before the path list too:
# another check's reason can quote its input, and the token check's reason never shows the token.
SHELL: tuple[Check, ...] = (
    token_forms.check,
    listed,
    path_list.in_place,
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
    sandbox_semantics.work_tree_check,
    web_identity.check,
    gpu,
)
KAIMON_CHECKS: tuple[Check, ...] = (token_forms.check, kaimon_session.check)
WEB_CHECKS: tuple[Check, ...] = (token_forms.check, web_identity.check)


def read(data: bytes) -> tuple[str, dict[str, JsonValue], str | None]:
    """The tool, the input and the session's directory of the message bytes `data`."""
    found, event = plugin.message(data)
    tool = event.get("tool")
    if not isinstance(tool, str):
        raise HarnessError("the event has no string tool")
    given = found.get("directory")
    directory = given if isinstance(given, str) and PurePosixPath(given).is_absolute() else None
    return tool, plugin.tool_input(event, tool), directory


def shell_calls(tool_input: dict[str, JsonValue], directory: str | None) -> list[Call]:
    """The shell call of a `shell` input, and the same call with a leading `rtk ` removed."""
    command = plugin.command(tool_input, "shell", MAX_COMMAND)
    workdir = tool_input.get("workdir")
    cwd, wide = directory, ()
    if isinstance(workdir, str):
        given = path_list.expanded(workdir)
        if PurePosixPath(given).is_absolute():
            cwd = path_list.kept(given)
        else:
            cwd = None if directory is None else path_list.kept(directory + "/" + given)
        wide = (workdir if cwd is None else cwd,)
    forms = dict.fromkeys((command, RTK.sub("", command, count=1)))
    return [Call("shell", form, (), cwd, "main", wide=wide) for form in forms]


def decide(data: bytes) -> Verdict:
    """The guard's verdict on the message bytes `data`: the launcher check's refusal, else the
    strongest verdict of the checks of the tool on each form of the call; a pass for a tool that the
    table does not name."""
    refused = launcher.outside("opencode", str(Path.home()), os.environ, sys.platform)
    if refused.decision == "deny":
        return refused
    found = lists()
    if isinstance(found, str):
        return Verdict("deny", found)
    tool, tool_input, directory = read(data)
    if tool == "shell":
        return strongest(check(call) for call in shell_calls(tool_input, directory) for check in SHELL)
    if tool.startswith(KAIMON):
        arguments = tuple((key, value) for key, value in tool_input.items() if isinstance(value, str))
        neutral = "kaimon." + tool.removeprefix(KAIMON)
        call = Call("mcp", neutral, (), directory, "main", arguments)
        return strongest(check(call) for check in KAIMON_CHECKS)
    if tool in WEB_TOOLS:
        arguments = web_identity.string_arguments(tool_input)
        call = Call("mcp", WEB_TOOLS[tool], (), directory, "main", arguments)
        return strongest(check(call) for check in WEB_CHECKS)
    return PASS


def answer(verdict: Verdict, stdout: TextIO) -> int:
    """Write the verdict as the plugin reads it, an `ask` with ASK_USER, and return the exit status,
    0."""
    return plugin.answer(verdict, stdout, ASK_USER)
