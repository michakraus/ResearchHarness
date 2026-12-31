"""oh-my-pi's table: the message of the guard extension `extensions/guards.ts` as a `Call`, the checks
of each tool, and a `Verdict` as the answer that the extension returns.

The extension sends each `tool_call` event as one JSON object on stdin, `{"event": {type,
toolCallId, toolName, input}, "cwd": <the session's working directory>, "agent": {"kind": …}}`, and
reads one object on stdout, `{"block": <bool>, "reason": <text>}`, after exit 0, which is
oh-my-pi's own answer to a `tool_call` handler. The extension asks no user, so an `ask` is a block
whose reason tells the model to ask the user in chat.

THE LAUNCHER. Before it reads its lists or the message, the table puts every call to the launcher
check (`launcher.outside`), and returns its refusal of a session outside `agentbox`.

THE LISTS. The table reads `guard-paths.json` beside the extension before it reads the tool: `deny`,
with oh-my-pi's own directory but the copies that it reads (OWN_READABLE), for every call; `edit`,
with the whole of that directory, and then `ask`, for an `edit` and a `write`. It also reads the
optional list `guard-paths.json` in oh-my-pi's agent directory (agent_dir), a further `deny` and an
`allow`, as OpenCode's table reads the one in `$OPENCODE_CONFIG_DIR`. A list that is missing or
cannot be used refuses every call; the optional list refuses them only when it is present and
cannot be used. The path list reads oh-my-pi's form of a command: each
word, each path that TEXT_PATH finds, every word of a part that runs `cd`, and a glob path as
reaching only the names that its glob segment matches. File writes and edits also protect the
enforcement files next to the running guard and the optional local list, including through links.

THE CALLS. `bash` is a shell call: `input.command`, in `input.cwd` resolved against the session's
working directory, else in that directory; the working directory is a path of the call, which it
reads below when `input.cwd` is given or the command recurses. The in-place check
(`path_list.in_place`) refuses a shell edit such as `sed -i`. Under `agentbox`, the GPU shell check
(`gpu_shell`) refuses a shell `julia` run that names a GPU package, as in OpenCode's table, since
the shell there has no GPU. `read` and `grep` read `input.path`,
a `grep` with none the working directory, and a `grep` reads below its path. `edit` edits each path
that it names (edit_paths), and `write` writes the path that `write_path` resolves from `input.path`.
Each tool path is checked in every form that oh-my-pi may read (path_forms).
A Kaimon tool `mcp__kaimon_<tool>` is the `mcp` call `kaimon.<tool>`; oh-my-pi mounts it as a
`bash` command of that name, which reaches the extension as a `tool_call` of the Kaimon tool, so
the Kaimon check reads it. `web_search` is the `mcp` call `web.search` of the web check, and a
`read` of an `http` or `https` URL is also the `mcp` call `web.fetch` (web_call), beside its path
checks; the Kaimon, web and token checks read each `mcp` call. The caller is `sub` when the agent's
kind is `sub`, and a sub-agent's write to `agent://` is refused (agent_write). Every other tool
passes.

A message that the table cannot read is refused: bytes that are not UTF-8, a text that `jsonio`
refuses, no object `event`, no string `toolName`, an `input` that is no object, a `bash` call
without a string `command` or with one of more than MAX_COMMAND bytes of UTF-8, and a `read`, `edit`
or `write` that names no path.
"""

import functools
import os
import re
import sys
import urllib.parse
from collections.abc import Callable
from pathlib import Path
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
    paths,
    plugin,
    rm_scope,
    sandbox_semantics,
    token_forms,
    web_identity,
)
from guard.contract import PASS, Action, Call, Caller, Verdict, needs_cwd, strongest
from guard.jsonio import JsonValue

type Check = Callable[[Call], Verdict]

# The longest command the guard reads: 1 MiB of UTF-8.
MAX_COMMAND = 1024 * 1024
# The path list that `harness install` renders beside the extension, in `extensions/` beside `hooks/`.
INSTALLED = Path(__file__).parents[3]
PATH_LIST = str(INSTALLED / "extensions" / "guard-paths.json")
# oh-my-pi's own directory, where its credentials and the extension lie.
OWN = path_list.normal(path_list.HOME + "/.omp")
# The copies below OWN that `harness install` writes for the model to read.
OWN_READABLE: path_list.Rule = (
    f"{OWN}/** but agent/skills, agent/rules, agent/instructions and agent/RTK.md",
    re.compile(
        re.escape(OWN) + r"(?:/(?!agent/(?:(?:skills|rules|instructions)(?:/|\Z)|RTK\.md\Z)).*)?",
        re.IGNORECASE,
    ),
    OWN.lower(),
)
OWN_EDIT: path_list.Rule = (f"{OWN}/**", path_list.rule(f"{OWN}/**"), OWN.lower())
READING = path_list.Reading(text_paths=True, cd_parts=True, segment_glob=True)
# The prefix of oh-my-pi's name of a Kaimon tool.
KAIMON = "mcp__kaimon_"
FILE_TOOLS: dict[str, Action] = {"read": "read", "grep": "read", "edit": "edit", "write": "write"}
AGENT = re.compile(r"\s*agent://", re.IGNORECASE)
# A hashline header's tag: `#` and four hexadecimal digits at the end.
TAG = re.compile(r"#[0-9A-Fa-f]{4}\Z")
HEADER = (
    re.compile(r"\[(.*?)\]?"),
    re.compile(r"MV\s+(.+)"),
    re.compile(r"\*\*\*\s*(?:(?:Add|Update|Delete|Edit)\s+File|Move\s+to)\s*:\s*(.+)", re.IGNORECASE),
)
SUB_AGENT = (
    "Refused by the guard: a sub-agent writes to no other agent ({path}). A write to agent:// wakes a "
    "parked agent, which then returns stale output. Put what you need in your report to your caller, "
    "and let your caller spawn a new agent."
)
ASK_USER = (
    "This call needs the approval of the user, and this extension does not ask for it. Do not run it "
    "in another form. Ask the user in chat, and give the user the command or the change to make."
)


def agent_dir() -> str:
    """oh-my-pi's agent directory: `$PI_CODING_AGENT_DIR`, else `~/.omp/agent`."""
    return os.environ.get("PI_CODING_AGENT_DIR") or OWN + "/agent"


@functools.cache
def lists() -> path_list.Lists | str:
    """The rules of the extension's path list, with oh-my-pi's own directory, and of the one in the
    agent directory, or the reason to refuse every call."""
    found: list[tuple[path_list.Rule, ...]] = []
    for key in ("deny", "edit", "ask"):
        rules = path_list.path_rules(PATH_LIST, key)
        if isinstance(rules, str):
            return rules
        found.append(rules)
    deny, edit, ask = found
    local = path_list.local_rules(str(Path(agent_dir(), "guard-paths.json")))
    if isinstance(local, str):
        return local
    return path_list.Lists((*deny, *local[0], OWN_READABLE), (*edit, OWN_EDIT), ask, local[1], READING)


def listed(call: Call) -> Verdict:
    """The path list's verdict on `call`."""
    found = lists()
    return Verdict("deny", found) if isinstance(found, str) else path_list.check_paths(call, found)


@functools.cache
def protected_paths() -> frozenset[str]:
    """The enforcement files beside this guard and the optional policy of the selected agent."""
    entries = [
        *(
            INSTALLED / name
            for name in ("hooks", "extensions", "config.yml", "harness.yml", ".env", "models.yml", "mcp.json")
        ),
        Path(agent_dir(), "guard-paths.json").absolute(),
    ]
    return frozenset(
        spelling.lower()
        for entry in entries
        for spelling in (path_list.normal(str(entry)), paths.place(str(entry), "real").text())
    )


def protect_write(call: Call) -> Verdict:
    """Refuse file mutations of the guard, including when the tool reaches it through a link."""
    protected = protected_paths()
    for raw in call.paths:
        target = path_list.expanded(raw)
        if not target.startswith("/"):
            if call.cwd is None:
                return needs_cwd("oh-my-pi guard", raw)
            target = f"{call.cwd}/{target}"
        for path in (path_list.normal(target), paths.place(target, "real").text()):
            folded = path.lower()
            if any(folded == root or folded.startswith(root + "/") for root in protected):
                return Verdict("deny", f"Refused by the guard: {path} is an oh-my-pi enforcement path.")
    return PASS


def agent_write(call: Call) -> Verdict:
    """Deny a sub-agent's write to `agent://<name>`, which messages that agent and wakes it when it
    is parked; a session's write passes."""
    if call.action == "write" and call.caller == "sub" and AGENT.match(call.command):
        return Verdict("deny", SUB_AGENT.format(path=call.command.strip()))
    return PASS


# The checks of each action. The token check stands first in each list that holds it, before the
# path list too: another check's reason can quote its input, and the token check's reason never
# shows the token.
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
    gpu_shell.check,
)
CHECKS: dict[Action, tuple[Check, ...]] = {
    "shell": SHELL,
    "read": (listed,),
    "edit": (protect_write, listed),
    "write": (agent_write, protect_write, listed),
    "mcp": (token_forms.check, kaimon_session.check, web_identity.check),
}
# A tool path that `read` fetches from the web.
WEB_URL = re.compile(r"\s*https?://", re.IGNORECASE)


def file_url(text: str) -> str | None:
    """The path of the `file://` URL `text`, as Node's `fileURLToPath` decodes it, or None for a URL
    with a host or an encoded `/`."""
    parts = urllib.parse.urlsplit(text)
    if parts.netloc not in ("", "localhost") or "%2f" in parts.path.lower():
        return None
    return urllib.parse.unquote(parts.path)


def path_forms(raw: str) -> list[str]:
    """Each form of the tool path `raw` that oh-my-pi may read: the whole text and each piece that `,`,
    `;` or a blank separates; a leading `@` or `:` removed; a `file://` URL decoded; and each with a
    selector suffix `:…` removed."""
    forms: list[str] = []
    for piece in dict.fromkeys((raw, *re.split(r"[,;\s]+", raw))):
        text = re.sub(r"^(?:[@:](?=[/~])|:(?=\.\.?/))", "", piece.strip())
        decoded = file_url(text) if re.match(r"file://", text, re.IGNORECASE) else None
        for form in (text, *(() if decoded is None else (decoded,))):
            forms += [form, re.sub(r":[^/]*\Z", "", form)]
    return [form for form in dict.fromkeys(forms) if form]


def header_path(text: str) -> str:
    """A header path as oh-my-pi's hashline parser reads it: trimmed, a tag removed, then one pair of
    quotes around it removed."""
    stripped = text.strip()
    tag = TAG.search(stripped)
    path = stripped[: tag.start()] if tag else stripped
    quoted = path[:1] in ('"', "'") and path[1:].endswith(path[:1])
    return path[1:-1] if quoted else path


def edit_paths(tool_input: dict[str, JsonValue]) -> list[str]:
    """The paths that an `edit` call names: `path`, the `rename` of each of its `edits`, and the file
    headers of a hashline or apply_patch `input`, each as written, with its tag removed, and as
    oh-my-pi reads it."""
    paths: list[str] = []
    if isinstance(path := tool_input.get("path"), str):
        paths.append(path)
    edits = tool_input.get("edits")
    paths.extend(
        rename
        for edit in (edits if isinstance(edits, list) else [])
        if isinstance(edit, dict) and isinstance(rename := edit.get("rename"), str)
    )
    text = tool_input.get("input")
    for line in text.split("\n") if isinstance(text, str) else []:
        found = next((m for header in HEADER if (m := header.fullmatch(line.strip()))), None)
        if found is not None:
            named = found.group(1)
            paths += [named, re.sub(r"#[^#/]*\Z", "", named), header_path(named)]
    return paths


def write_path(raw: str) -> str:
    """The path that oh-my-pi's `write` tool writes for `raw`: a hashline header `[path]` or
    `[path#TAG]` unwrapped once; else `raw`."""
    text = raw.rstrip()
    if not (text.startswith("[") and text[1:].endswith("]")):
        return raw
    inner = text[1:-1]
    tag = TAG.search(inner)
    path = inner[: tag.start()] if tag else inner
    return raw if path == "" or (not tag and "#" in path) else path


def read(data: bytes) -> tuple[str, dict[str, JsonValue], str | None, Caller]:
    """The tool, the input, the working directory and the caller of the message bytes `data`."""
    found, event = plugin.message(data)
    tool = event.get("toolName")
    if not isinstance(tool, str):
        raise HarnessError("the event has no string toolName")
    given = found.get("cwd")
    cwd = path_list.kept(given) if isinstance(given, str) and given.startswith("/") else None
    agent = found.get("agent")
    caller: Caller = "sub" if isinstance(agent, dict) and agent.get("kind") == "sub" else "main"
    return tool, plugin.tool_input(event, tool), cwd, caller


def shell_call(tool_input: dict[str, JsonValue], cwd: str | None, caller: Caller) -> Call:
    """The shell call of a `bash` input. A relative `input.cwd` with no working directory to resolve
    it against has no place, so the call has none."""
    command = plugin.command(tool_input, "bash", MAX_COMMAND)
    given = tool_input.get("cwd")
    if isinstance(given, str):
        moved = path_list.expanded(given)
        absolute = moved.startswith("/")
        directory = path_list.kept(moved if absolute else f"{cwd}/{moved}") if absolute or cwd else None
    else:
        directory = cwd
    wide = isinstance(given, str) or path_list.recursive(command)
    held = () if directory is None else (directory,)
    return Call("shell", command, () if wide else held, directory, caller, wide=held if wide else ())


def call_of(tool: str, tool_input: dict[str, JsonValue], cwd: str | None, caller: Caller) -> Call | None:
    """The `Call` of the tool `tool` with the input `tool_input`, or None for a tool that the table
    does not name."""
    if tool == "bash":
        return shell_call(tool_input, cwd, caller)
    if tool.startswith(KAIMON):
        arguments = tuple((key, value) for key, value in tool_input.items() if isinstance(value, str))
        return Call("mcp", "kaimon." + tool.removeprefix(KAIMON), (), cwd, caller, arguments)
    if tool == "web_search":
        return Call("mcp", "web.search", (), cwd, caller, web_identity.string_arguments(tool_input))
    action = FILE_TOOLS.get(tool)
    if action is None:
        return None
    path = tool_input.get("path")
    if tool == "grep" and path is None:
        path = cwd or "."
    if tool == "edit":
        named = edit_paths(tool_input)
    else:
        named = [write_path(path)] if tool == "write" and isinstance(path, str) else []
        named = named or ([path] if isinstance(path, str) else [])
    if not named:
        raise HarnessError(f"the {tool} call names no path")
    forms = tuple(dict.fromkeys(form for name in named for form in path_forms(name)))
    first = named[0]
    if tool == "grep":
        return Call(action, first, (), cwd, caller, wide=forms)
    return Call(action, first, forms, cwd, caller)


def check_raw_write_path(path: object, call: Call | None, found: path_list.Lists) -> Verdict:
    """Check the raw literal forms of a `write` tool path unwrapped by `write_path` against
    `protect_write` and literal `fullmatch` over `found.deny`, `found.edit` and `found.ask`,
    without expanding bracket characters as globs or checking `found.allow`."""
    if call is None or call.action != "write" or not isinstance(path, str) or write_path(path) == path:
        return PASS
    raw_forms = tuple(form for form in path_forms(path) if form not in call.paths)
    if not raw_forms:
        return PASS
    verdicts: list[Verdict] = [protect_write(Call("write", path, raw_forms, call.cwd, call.caller))]
    try:
        candidates = [
            candidate
            for form in raw_forms
            for candidate in path_list.policy_names(path_list.anchored(form, call.cwd))
        ]
    except path_list.NeedsCwdError as error:
        verdicts.append(needs_cwd("path list", str(error)))
    else:
        for candidate in candidates:
            for name, pattern, _prefix in found.deny:
                if pattern.fullmatch(candidate):
                    verdicts.append(
                        Verdict(
                            "deny",
                            f"Refused by the path guard: {candidate} matches the deny rule {name}. "
                            "Use only the paths your task names. Do not reach this path in another form.",
                        )
                    )
                    break
            for name, pattern, _prefix in found.edit:
                if pattern.fullmatch(candidate):
                    verdicts.append(
                        Verdict(
                            "deny",
                            f"Refused by the path guard: {candidate} matches the edit rule {name}. "
                            "Do not make the change in another form.",
                        )
                    )
                    break
            for name, pattern, _prefix in found.ask:
                if pattern.fullmatch(candidate):
                    verdicts.append(
                        Verdict(
                            "ask",
                            f"The path guard asks the user: {candidate} matches the ask rule {name}.",
                        )
                    )
                    break
    return strongest(verdicts)


def decide(data: bytes) -> Verdict:
    """The guard's verdict on the message bytes `data`: the launcher check's refusal, else the
    strongest verdict of the checks of the tool; a pass for a tool that the table does not name."""
    refused = launcher.outside("omp", str(Path.home()), os.environ, sys.platform)
    if refused.decision == "deny":
        return refused
    found = lists()
    if isinstance(found, str):
        return Verdict("deny", found)
    message = read(data)
    main_call = call_of(*message)
    calls = [call for call in (main_call, web_call(*message)) if call is not None]
    verdicts = [check(call) for call in calls for check in CHECKS[call.action]]
    verdicts.append(check_raw_write_path(message[1].get("path"), main_call, found))
    return strongest(verdicts)


def web_call(tool: str, tool_input: dict[str, JsonValue], cwd: str | None, caller: Caller) -> Call | None:
    """The `web.fetch` call of a `read` whose path is an `http` or `https` URL, or None."""
    path = tool_input.get("path")
    if tool != "read" or not isinstance(path, str) or not WEB_URL.match(path):
        return None
    return Call("mcp", "web.fetch", (), cwd, caller, (("path", path),))


def answer(verdict: Verdict, stdout: TextIO) -> int:
    """Write the verdict as the extension reads it, an `ask` with ASK_USER, and return the exit
    status, 0."""
    return plugin.answer(verdict, stdout, ASK_USER)
