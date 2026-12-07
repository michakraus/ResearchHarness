"""Refuse a Kaimon call that names no session, the wrong key, or a session that is not live.

Each Kaimon tool takes its session key under one name, or under none: `ex` takes `ses`, the tools
of SESSION take `session`, and the tools of NO_KEY take neither. Kaimon drops an unknown parameter
silently, so a key under the other name, such as `session` on `ex` or `ses` on `manage_repl`, runs
the call in the session that Kaimon picks: the one the agent is bound to, else the only connected
one, which under a builder-critic loop can be another agent's. The check refuses such a key and
names the tool's own. It also refuses an `ex` without `ses` and a `manage_repl` without `session`,
the two calls that run code in a session or stop it, and names the live sessions in that refusal,
as in the refusal of a dead key. A tool that no table names passes.

A key that is given must name a live session. A session's gate writes `<cache>/sock/<session
id>.json`, which holds its process id as `pid`, and its key is the first 8 characters of the
session id, which Kaimon matches as a prefix; the cache is `$KAIMON_CACHE_DIR`, else
`$XDG_CACHE_HOME/kaimon`, else `~/.cache/kaimon`, as KaimonGate resolves it. Kaimon removes the
file when the session shuts down or when it reaps a gone one; a process that dies before that
leaves it behind. Kaimon finds a gate only through its file, so a key without one names no session
that Kaimon routes. So a session is live when a file of the key is there and its process runs. The
socket files are no evidence: Kaimon leaves them behind when a session ends.

The file's `machine` ends in the PID namespace of the process, `pid:[<inode>]`, on Linux. When that
is not the namespace of the check, the `pid` names no process the check can see: under `agentbox`
the check runs in srt's namespace and the session in Kaimon's. There the session is live when the
file changed within FRESH seconds: Kaimon writes the file again at each pong, every 5 seconds, so a
session whose process has died leaves a file that ages. The check reads the
files as they are at the call, and keeps nothing. When the directory does not exist, or a file
cannot be read or holds no integer `pid`, the check cannot tell and passes. A key `tcp-…` names a
remote gate, which writes no file, and passes. Under WSL, Kaimon also finds the gates of the
Windows side, through files in a directory that the check does not read, so the check refuses
their keys. `manage_repl` is not checked for a live session: its `shutdown` is how an agent removes
a session whose process has gone.
"""

import os
import time
from pathlib import Path

from . import HarnessError, paths
from .contract import PASS, Call, Verdict
from .jsonio import loads

# The Kaimon tools that take the session key as `session`, and those that take none.
SESSION = (
    "code_lowered",
    "code_typed",
    "debug_ctrl",
    "debug_eval",
    "debug_exfiltrate",
    "debug_safehouse",
    "format_code",
    "goto_definition",
    "investigate_environment",
    "lint_package",
    "list_names",
    "macro_expand",
    "manage_repl",
    "pkg_add",
    "pkg_rm",
    "profile_code",
    "run_tests",
    "search_methods",
    "set_tty",
    "stress_test",
    "type_info",
    "workspace_symbols",
)
NO_KEY = (
    "cancel_eval",
    "check_eval",
    "check_tests",
    "connect_tcp",
    "document_symbols",
    "edit_code",
    "execute_vscode_command",
    "extension_info",
    "grep_code",
    "list_jobs",
    "list_vscode_commands",
    "manage_extension",
    "navigate_to_file",
    "ping",
    "rename_symbol",
    "search_code",
    "server_log",
    "start_session",
    "tool_help",
    "tui_screenshot",
    "usage_instructions",
    "usage_quiz",
)
# The session key of each Kaimon tool, by its neutral name; None for a tool that takes none.
KEYS: dict[str, str | None] = {
    "kaimon.ex": "ses",
    **{f"kaimon.{tool}": "session" for tool in SESSION},
    **{f"kaimon.{tool}": None for tool in NO_KEY},
}
# The tools that must name their session.
REQUIRED = ("kaimon.ex", "kaimon.manage_repl")
# The age in seconds up to which the gate file of a process in another PID namespace counts as live:
# twelve of Kaimon's pongs.
FRESH = 60.0

EXAMPLES = {
    "kaimon.ex": "ex(e = …, q = false, ses = <key>)",
    "kaimon.manage_repl": 'manage_repl(command = "…", session = <key>)',
}

MISSING = """Refused: `{tool}` without `{key}`.

{live}Pass the session key on every call: `{example}`. `start_session` returns the key, and `ping`
lists the sessions. Without it, the call runs in the session that Kaimon picks, which can be
another agent's. The rule is in `skills/build-part/evidence.md`, *A warm session for probes*:
one session for your tree, `ses` on every `ex`, and a shutdown with `session` before you return.
"""

WRONG = """Refused: `{tool}` with `{given}`, which it does not take.

{takes} Kaimon drops a parameter that the tool does not take, so the call would run in the session
that Kaimon picks, which can be another agent's.
"""

GONE = """Refused: no live Kaimon session has the key `{value}`.

{live} The session has ended, or the key is stale. Call `ping`: reuse the live session of your
tree if it lists one. An agent of the builder-critic loop starts at most one session per round.
It probes in a fresh process, `julia --startup-file=no <file>`, for the rest of the round at the
first `ping` or start that times out, at the first call that answers "stalled", "disconnected",
"No session matched" or `CONNECT_TIMEOUT`, or when Kaimon is not connected; the rule is in
`skills/build-part/evidence.md`, *A warm session for probes*. Another session starts one with
`start_session(project_path = <tree>)`, and probes in a fresh process when a start times out
twice or Kaimon is not connected; the rule is in `instructions/core.md`. A GPU probe has no such
fallback, so report the failure.
"""


def gate_directory() -> Path:
    """The directory of the gates' files, `sock/` of Kaimon's cache, as KaimonGate resolves it."""
    explicit = os.environ.get("KAIMON_CACHE_DIR", "")
    if explicit:
        return Path(explicit) / "sock"
    cache = os.environ.get("XDG_CACHE_HOME", "") or str(Path.home() / ".cache")
    return Path(cache) / "kaimon" / "sock"


def own_namespace() -> str | None:
    """The PID namespace of this process, `pid:[<inode>]`, or None where `/proc` does not give it."""
    return paths.link_target("/proc/self/ns/pid")


def foreign(machine: object) -> bool:
    """Whether the gate's `machine` names a PID namespace that is not this process's. Any named
    namespace is foreign where `/proc` does not give this process's own."""
    if not isinstance(machine, str) or ":pid:[" not in machine:
        return False
    own = own_namespace()
    return own is None or not machine.endswith(":" + own)


def runs(metadata: Path) -> bool | None:
    """True when the process that the gate file `metadata` names runs, False when it does not,
    None when the file cannot be read or names no process. A process in another PID namespace runs
    when the file changed within FRESH seconds."""
    try:
        gate = loads(paths.contents(str(metadata)), where=str(metadata))
    except OSError, UnicodeDecodeError, HarnessError:
        return None
    pid = gate.get("pid")
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return None
    if foreign(gate.get("machine")):
        changed = paths.modified(str(metadata))
        return None if changed is None else time.time() - changed <= FRESH
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        # The process runs under another user.
        return True
    return True


def gates() -> dict[str, Path] | None:
    """The gate file of each session id in the gate directory, or None when the directory cannot be
    listed."""
    directory = gate_directory()
    try:
        names = paths.entries(str(directory))
    except OSError:
        return None
    return {name.removesuffix(".json"): directory / name for name in names if name.endswith(".json")}


def live_among(found: dict[str, Path]) -> list[str]:
    """The key of each live session among the gate files `found`, sorted and each once. Two session
    ids with one 8-character prefix give one key."""
    return sorted({sid[:8] for sid, path in found.items() if runs(path)})


def live_keys() -> list[str] | None:
    """The key of each live session, sorted and each once, or None when the gate directory cannot be
    listed."""
    found = gates()
    return None if found is None else live_among(found)


def live_sentence(keys: list[str]) -> str:
    """The sentence of the refusals that names the live sessions `keys`."""
    return (
        "The live sessions are " + ", ".join(f"`{key}`" for key in keys) + "."
        if keys
        else "No session is live."
    )


def gone(value: str) -> Verdict:
    """A refusal when no live gate has the key `value`; `PASS` when one has, or when the check
    cannot tell."""
    if value.startswith("tcp-"):
        return PASS
    found = gates()
    if found is None:
        return PASS
    if any(runs(path) is not False for sid, path in found.items() if sid.startswith(value)):
        return PASS
    return Verdict("deny", GONE.format(value=value, live=live_sentence(live_among(found))))


def wrong_key(call: Call, tool: str, key: str | None) -> Verdict:
    """A refusal when `call` passes a session key under a name that its tool does not take."""
    for given in ("ses", "session"):
        if given != key and call.argument(given) is not None:
            takes = (
                f"`{tool}` takes the session key as `{key}`." if key else f"`{tool}` takes no session key."
            )
            return Verdict("deny", WRONG.format(tool=tool, given=given, takes=takes))
    return PASS


def named(call: Call, tool: str, key: str) -> Verdict:
    """A refusal when `call` lacks the key `key` that its tool must name, or names no live
    session with it."""
    # Kaimon matches the key as given, so a key with a blank around it names no session.
    value = call.argument(key) or ""
    if not value.strip():
        if call.command in REQUIRED:
            # A gate directory that cannot be listed gives no sentence: no key, and no claim that
            # none is live.
            keys = live_keys()
            live = "" if keys is None else live_sentence(keys) + " "
            return Verdict(
                "deny", MISSING.format(tool=tool, key=key, example=EXAMPLES[call.command], live=live)
            )
        return PASS
    return PASS if call.command == "kaimon.manage_repl" else gone(value)


def check(call: Call) -> Verdict:
    """Deny a Kaimon call with a session key that its tool does not take, an `ex` or a
    `manage_repl` without its key, and a key that names no live session."""
    if call.action != "mcp" or call.command not in KEYS:
        return PASS
    tool = call.command.split(".", 1)[1]
    key = KEYS[call.command]
    refused = wrong_key(call, tool, key)
    if refused.decision != "pass" or key is None:
        return refused
    return named(call, tool, key)
