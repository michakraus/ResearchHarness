"""The frontends that `harness` serves, and the loader of their adapters.

Each frontend of FRONTENDS has one module, adapters/<frontend>/adapter.py, which `adapter` loads
by path (`load` loads every frontend of FRONTENDS in order), as `install.drift_hook` loads
hooks/install-drift.py; `bin/harness` and `sys.path` stay as they are. FRONTENDS is also the order
in which `harness install` plans and installs the frontends that the profile's `[setup]` chooses
(`planned`). An adapter defines:

  NAME               the frontend, as FRONTENDS names it; the label of its cases
  TEMPLATES          its templates, relative to the repository, that `harness leaks` renders
  register(sub)      its own subcommands
  plan(ctx)          its part of `harness install`, a Plan; it reads the files and writes nothing
  RESTART            the one line, naming the frontend and what to restart, that `harness install`
                     prints after the count line of an --apply in which one of its plan's `files`
                     or `after` changed something

An adapter's `selftest()` — its cases, `(number of cases, number wrong)`, each labelled with NAME —
lives either inline on `adapter.py` or externally in `tests/adapters/<frontend>.py`, and never in
both.

`ctx` holds `args`, the arguments, `--force` of `harness install` among them; `profile`, the
profile; `models`, the path of the model tables; `agents`, the directory of the neutral agents; and
`plans`, the Plan of each frontend planned before this one, by NAME, and the Claude Code adapter's
`copies` in place of its plan where `claude` is not chosen.

When a command loads an adapter (through `adapter` or `load`), an adapter that fails to load exits
2, with its path, its line and the exception's last line; so does one that lacks a member of
MEMBERS, lacks both inline and external `selftest`, or defines both, with its path. No loaded
adapter is skipped.
"""

import contextlib
import importlib
import importlib.util
import io
import json
import os
import pathlib
import re
import stat
import sys
import traceback
import types
from collections.abc import Callable, Collection, Mapping
from typing import TYPE_CHECKING, Any, cast

from . import REPO, HarnessError, jsonio, ownedjson, sources
from .jsonio import JsonValue

if TYPE_CHECKING:
    from . import profile as profile_module

FRONTENDS = ("claude", "opencode", "omp", "antigravity")
MEMBERS = ("NAME", "TEMPLATES", "register", "plan", "RESTART")


def Plan(**fields: object) -> types.SimpleNamespace:  # noqa: N802 -- the adapters call it by this name, as a class
    """One frontend's part of `harness install`:

      files        [(destination, bytes, mode, label[, backup[, note]])], each installed by
                   `install.install_file`; a mode of None leaves the mode as it is. A `backup`
                   of True asks for a backup of a file that is replaced. A `note` is text
                   printed after the file's line when the file is a change.
      warnings     [(line, …)], each printed as one WARNING after the files and before the steps
                   of `after`
      extra        the text of each installed file with no source, printed after the steps of
                   `after`
      refused      [(label, (line, …), message)]: the lines are printed before the files, in the
                   status column beside the label, and the install exits 2 with the messages after
                   its count line
      after        [step], each called with `apply` after every frontend's files are installed;
                   it prints its lines and returns its number of changes

    A plan may hold more fields, which the install does not read and a later frontend reads
    through `ctx.plans`: `rules`, [(installed path, source, bytes)] of each file that the plan
    installs below rules/; `shared`, [(installed path, bytes, mode)] of each file that `shared` names,
    which a later frontend installs, whole or in part, into its own directory.
    """
    return types.SimpleNamespace(
        **{"files": [], "warnings": [], "extra": [], "refused": [], "after": [], **fields}
    )


# The guard package below hooks/, which Claude Code, Antigravity, oh-my-pi and OpenCode each run
# with their own `--from`; the other three hold a copy of it.
GUARDS = ("guard",)
# The edits that Claude Code leaves to its hook `edit-scope.py`, which asks once per worktree and
# session, and so holds no `Edit` ask for: a git hook runs outside the sandbox at the next commit,
# a CI workflow with the repository's secrets. OpenCode, oh-my-pi and Antigravity run no such hook
# and ask for each one, with `{home}` rendered from the profile.
EDIT_SCOPE_ASKS = ("{home}/Research/**/.githooks/**", "{home}/Research/**/.github/workflows/**")
# The shell commands that OpenCode and oh-my-pi ask for and Claude Code does not. There the sandbox
# lets a signal reach only the same command; the shell of OpenCode and of oh-my-pi runs in no
# sandbox of the frontend's own, so `kill` reaches every process of the user.
SIGNAL_ASKS = ("kill *", "pkill *")
# The paths below ~/.claude that a text can name and that OpenCode, oh-my-pi and Antigravity hold a
# copy of, with the first frontend's spelling; `relocate` rewrites them.
SHARED_ROOTS = (
    "~/.claude/RTK.md",
    "~/.claude/instructions/",
    "~/.claude/hooks/",
    "~/.claude/rules/",
    "~/.claude/skills/",
)
# The bytes that the delta of OpenCode, oh-my-pi or Antigravity may hold: each installs as that
# frontend's global instruction file and loads into every session.
DELTA_BUDGET = 5632


def shared(dst: str) -> bool:
    """Whether the Claude Code layer's file at `dst`, relative to ~/.claude, is one that OpenCode,
    oh-my-pi and Antigravity hold a copy of: RTK.md, an instruction file, a file of the guard
    package, or a file of a skill."""
    return dst == "RTK.md" or dst.startswith(("instructions/", "skills/", *(f"hooks/{g}/" for g in GUARDS)))


def relocate(data: bytes, root: str) -> bytes:
    """`data` with each path of SHARED_ROOTS rewritten to the same path below `root`, a frontend's
    directory in its home form, such as `~/.config/opencode`: a frontend's copy of a text names its
    own copies, not Claude Code's."""
    for old in SHARED_ROOTS:
        data = data.replace(old.encode(), (root + old[len("~/.claude") :]).encode())
    return data


def delta_budget(path: pathlib.Path) -> tuple[bool, str]:
    """Whether the delta at `path` holds at most DELTA_BUDGET bytes, and the line that says so."""
    size = len(path.read_bytes())
    return size <= DELTA_BUDGET, f"{path.name} has {size:,} bytes, and its budget is {DELTA_BUDGET:,}"


def sections(text: str) -> dict[str, str]:
    """{name: text} of each level-2 section `## <name>` of `text`, its text stripped."""
    return {
        m.group(1): m.group(2).strip() for m in re.finditer(r"(?m)^## (\w+)\n(.*?)(?=^## |\Z)", text, re.S)
    }


# The number of critics of a council, its agent and its seats, as council_rule writes it; a
# council has one to eight seats (profile.COUNCIL_SEATS).
NUMBER_WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}


def council_rule(seats: int) -> str:
    """The rule of the agent section of an agent with a council of `seats` seats, the same for
    OpenCode and oh-my-pi: round 1 has one more critic than seats."""
    critics = [f"1{chr(ord('a') + i)}" for i in range(seats + 1)]
    dirs = [f"`round-{c}/`" for c in critics]
    return (
        f"**Round 1 has {NUMBER_WORDS[len(critics)]} critics here, {sources.code_list(critics)}**, each on a "
        f"different model, and your probe directory is {', '.join(dirs[:-1])} or {dirs[-1]}. Judge "
        "as the text below says; the text names only two because Claude Code runs two."
    )


def under(  # noqa: PLR0913 -- the three adapters pass their own file; Antigravity's cases its text
    title: str,
    path: pathlib.Path,
    used: list[str],
    skills: list[str],
    *,
    text: str | None = None,
    seats: int = 0,
) -> str:
    """The "Under <title>" section of an agent that uses the Claude Code mechanisms `used`, in that
    order, and preloads `skills`: the `## intro` of `text`, the text of the frontend's file at
    `path` by default, then the section of each key of `used` as one list item, `{skills}` in it the
    skills named; `council` is council_rule of `seats`. "" when `used` is empty. A section that
    `used` names and `text` lacks exits 2, naming `path`."""
    if not used:
        return ""
    rules = sections(path.read_text() if text is None else text)
    if seats:
        rules["council"] = council_rule(seats)
    if missing := [k for k in ["intro", *used] if k not in rules]:
        raise HarnessError(f"{path}: no section `## {missing[0]}`")
    named = f"{sources.code_list(skills)} skill{'s' * (len(skills) > 1)}" if skills else ""
    lines = [rules[k].replace("{skills}", named) for k in used]
    return f"## Under {title}\n\n" + rules["intro"] + "\n\n" + "\n".join("- " + line for line in lines) + "\n"


# The HTTP endpoint of Kaimon, which Claude Code, oh-my-pi and Antigravity connect to.
KAIMON_URL = "http://127.0.0.1:2828/"
# The file that holds the bearer token of Kaimon, which OpenCode's opencode.jsonc and oh-my-pi's
# mcp.json read when they connect.
KAIMON_TOKEN = "~/.config/kaimon/auth-token"  # noqa: S105 -- the path of the token, not a token
# Relative path of Kaimon's bearer token below a home directory, read by `kaimon_token`.
KAIMON_TOKEN_PATH = pathlib.Path(".config", "kaimon", "auth-token")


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


def interpreted(text: str) -> bytes:
    """The path list `text` with the environment's interpreter (`install.python_interpreter`) under
    `python`, as UTF-8 bytes: OpenCode's and oh-my-pi's guard extensions run the guard with it, and
    refuse every call without it."""
    install_mod = importlib.import_module("harness.install")
    python = cast("Callable[[], str]", install_mod.python_interpreter)()
    listed = {
        **jsonio.loads(text, where="the path list"),
        "python": str(python),
    }
    return (json.dumps(listed, indent=2, ensure_ascii=False) + "\n").encode()


def lean_lsp_entry(
    profile: profile_module.Profile, *, stdio_type: bool = False
) -> dict[str, JsonValue] | None:
    """The MCP entry of `lean-lsp` when `[setup]` chooses `lean` and `lean_project` is set, else
    None. Pass `stdio_type=True` for frontends whose schema includes `"type": "stdio"`."""
    if "lean" not in profile.setup.components or not profile.lean_project:
        return None
    entry: dict[str, JsonValue] = {}
    if stdio_type:
        entry["type"] = "stdio"
    entry["command"] = f"{profile.home}/.local/bin/lean-lsp-mcp"
    entry["args"] = []
    entry["env"] = {"LEAN_PROJECT_PATH": profile.lean_project}
    return entry


def generated_comment(source: str) -> str:
    """The HTML comment naming `agents/<source>.md` as the source of a generated agent."""
    return (
        f"<!-- Generated by `harness install` from agents/{source}.md of the harness repository. "
        "Do not edit this file: edit the source and run `harness install --apply`. -->"
    )


def validate_council(
    models: profile_module.ModelTables,
    agent_names: Collection[str],
    source_dir: str | pathlib.Path,
    *,
    agent_path: Callable[[str], str] | None = None,
) -> None:
    """Exit 2 when a council of `models` names an agent absent from `agent_names` in `source_dir`,
    or gives a seat the name of an existing agent. When `agent_path` is provided, a seat collision
    names `the agent {agent_path(seat.name)}`; otherwise it names `an agent`."""
    for agent, seats in models.councils.items():
        if agent not in agent_names:
            raise HarnessError(
                f"{models.path}: councils.{agent} names no agent of {source_dir}; "
                "a council is keyed by the agent it copies"
            )
        for seat in seats:
            if seat.name in agent_names:
                target = f"the agent {agent_path(seat.name)}" if agent_path is not None else "an agent"
                raise HarnessError(
                    f"{models.path}: the seat {seat.name!r} of councils.{agent} has the name of {target}"
                )


def validate_context_limits(
    models: profile_module.ModelTables,
    own_providers: Collection[str] = (),
    providers_where: str | pathlib.Path = "providers.toml",
) -> list[tuple[str, str, int]]:
    """Validate each `context_limits` entry of `models` as `<provider>/<model>` and verify that no
    provider also appears in `own_providers` (naming `providers_where` on a clash). Returns
    `[(provider, model, limit)]` in iteration order."""
    parsed: list[tuple[str, str, int]] = []
    clashes: list[str] = []
    for selector, limit in models.context_limits.items():
        provider, sep, model = selector.partition("/")
        if not (sep and provider and model):
            raise HarnessError(
                f"{models.path}: the context limit of {selector!r} names no `<provider>/<model>`"
            )
        if provider in own_providers and (quoted := json.dumps(provider)) not in clashes:
            clashes.append(quoted)
        parsed.append((provider, model, limit))
    if clashes:
        raise HarnessError(
            f"{models.path}: a context limit names the provider {', '.join(clashes)}, "
            f"which {providers_where} defines too; put the limit there, as the model's `context`"
        )
    return parsed


def kaimon_token(home: pathlib.Path, none: str) -> tuple[str, None] | tuple[None, tuple[str, ...]]:
    """(the token of KAIMON_TOKEN_PATH below `home`, None); or (None, a warning whose first line ends
    with `none` and a period) when the file does not exist, is not a regular file, cannot be read,
    is not UTF-8, or holds no token. Both the Claude Code and Antigravity layers read the token
    through this function."""
    path = home / KAIMON_TOKEN_PATH
    try:
        # A FIFO would block the read, so the file's type is checked first.
        if not stat.S_ISREG(path.stat().st_mode):
            return None, (
                f"{path} is not a regular file{none}.",
                "Make it a file, mode 600, with Kaimon's token alone.",
            )
        token = path.read_bytes().decode("utf-8").strip()
    except FileNotFoundError:
        return None, (f"{path} does not exist{none}.", "Create it, mode 600, with Kaimon's token alone.")
    except OSError as e:
        return None, (f"{path} cannot be read: {e.strerror}{none}.",)
    except UnicodeDecodeError:
        return None, (f"{path} is not UTF-8{none}.",)
    if not token:
        return None, (f"{path} is empty{none}.", "Write Kaimon's token into it.")
    return token, None


def read_regular(path: pathlib.Path, refused: str) -> str | None:
    """The text of the file at `path`, None when it does not exist. Exits 2 on a file that is not a
    regular file, cannot be read, or is not UTF-8, its message ended by `refused`. One lstat, so
    that a link, a FIFO or a directory is refused before it is opened."""
    try:
        st = path.lstat()
    except FileNotFoundError:
        return None
    except OSError as e:
        raise HarnessError(f"{path} cannot be read: {e.strerror}") from None
    if not stat.S_ISREG(st.st_mode):
        raise HarnessError(f"{path} is not a regular file{refused}")
    try:
        return path.read_bytes().decode("utf-8")
    except OSError as e:
        raise HarnessError(f"{path} cannot be read: {e.strerror}") from None
    except UnicodeDecodeError as e:
        raise HarnessError(f"{path} is not UTF-8: {e.reason} at byte {e.start}{refused}") from None


def merge_mcp(path: pathlib.Path, servers: Mapping[str, JsonValue]) -> bytes:
    """The bytes of the MCP configuration at `path` with each entry of `servers` set under
    `mcpServers`, and every other byte of the file kept (`ownedjson.merged`). A missing file, an
    empty one, or one of whitespace only holds no key. Exits 2, before anything is written and
    without the file's text, on a file that is not a regular file, cannot be read, is not UTF-8, is
    not a JSON object that `jsonio` reads (`json_object`: a key twice in one object is refused with
    its line and its name), or has a `mcpServers` that is not an object. No error prints a value of
    the file."""
    refused = (
        "; the install sets harness-managed entries under mcpServers of a JSON object in a regular file "
        "there, and writes nothing"
    )
    text = read_regular(path, refused)
    if text is not None and text.strip():
        cfg = json_object(path, text)
        if not isinstance(cfg.get("mcpServers", {}), dict):
            raise HarnessError(f"{path}: its mcpServers is not a JSON object{refused}")

    def change(merged: dict[str, JsonValue]) -> dict[str, JsonValue]:
        mcp_servers = cast("dict[str, JsonValue]", merged.setdefault("mcpServers", {}))
        for name, entry in servers.items():
            mcp_servers[name] = entry
        return merged

    return ownedjson.merged(text or "", change, where=str(path)).encode()


def kaimon_token_warnings(where: str) -> list[tuple[str, ...]]:
    """[(line, …)]: a warning when KAIMON_TOKEN is no regular file, or cannot be checked; [] when it
    is one. `where` names the frontend's file whose Kaimon entry reads the token: without the file,
    the frontend sends an empty bearer, and Kaimon answers every request with 401."""
    token = pathlib.Path(KAIMON_TOKEN).expanduser()
    try:
        if stat.S_ISREG(token.stat().st_mode):
            return []
    except FileNotFoundError:
        pass
    except OSError as e:  # a sandbox that denies the path; `is_file` would hide it on Python 3.14
        return [
            (
                f"{token} cannot be checked: {e}",
                f"The Kaimon entry of {where} reads it; if the file does not exist, Kaimon will answer 401.",
            )
        ]
    return [
        (
            f"{KAIMON_TOKEN} does not exist, and the Kaimon entry of {where} reads it.",
            "Create it (mode 600, the token alone), or Kaimon will answer 401.",
        )
    ]


SETTINGS = REPO / "settings" / "settings.proposal.json"


def template_env() -> dict[str, str]:
    """{name: value} of the `env` of the settings template, except each variable that configures
    Claude Code itself (`CLAUDE_CODE_*`): the variables that OpenCode's plugins/env.ts and oh-my-pi's
    `.env` give every shell command."""
    env = jsonio.loads(SETTINGS.read_text(), where=str(SETTINGS)).get("env")
    if not isinstance(env, dict) or not all(isinstance(v, str) for v in env.values()):
        raise HarnessError(f"{SETTINGS}: `env` is no object of strings")
    return {k: v for k, v in env.items() if isinstance(v, str) and not k.startswith("CLAUDE_CODE_")}


def skill_sections[M](
    copies: list[tuple[str, bytes, M]], sections: pathlib.Path
) -> list[tuple[str, bytes, M]]:
    """`copies`, [(installed path, bytes, mode)], with the text of each file `<skill>.md` of
    `sections` between the frontmatter and the body of skills/<skill>/SKILL.md: a frontend's own
    section of a skill that it copies. A section file whose skill `copies` does not hold is an
    error: the rule it carries would load nowhere."""
    index = {dst: i for i, (dst, _, _) in enumerate(copies)}
    result = list(copies)
    for path in sorted(sections.glob("*.md")):
        dst = f"skills/{path.stem}/SKILL.md"
        if dst not in index:
            raise HarnessError(f"{path}: the install copies no {dst}, the skill of this section")
        _, data, mode = copies[index[dst]]
        if not data.startswith(b"---\n") or (end := data.find(b"\n---\n", 3)) < 0:
            raise HarnessError(f"{dst}: no frontmatter, after which the section of {path} goes")
        end += len(b"\n---\n")
        result[index[dst]] = (dst, data[:end] + b"\n" + path.read_bytes() + data[end:], mode)
    return result


def home_form(path: str | pathlib.Path) -> str:
    """`path` with the home directory written as `~`."""
    home = str(pathlib.Path.home())
    text = str(path)
    return "~" + text[len(home) :] if text == home or text.startswith(home + "/") else text


def adapter(name: str) -> types.ModuleType:
    """The adapter of the frontend `name`, loaded once by path."""
    if name not in FRONTENDS:
        raise ValueError(f"unknown frontend: {name!r}")
    key = f"harness_adapter_{name}"
    if key not in sys.modules:
        path = REPO / "adapters" / name / "adapter.py"
        spec = importlib.util.spec_from_file_location(key, path)
        # A path ending in .py always gets a spec with the source file loader; without one the
        # adapter fails to load, with its path.
        if spec is None or spec.loader is None:
            raise HarnessError(f"{path}: no module loader for this path")
        module = importlib.util.module_from_spec(spec)
        sys.modules[key] = module
        try:
            spec.loader.exec_module(module)
        except (Exception, SystemExit) as e:  # any failure of an adapter's code exits 2, naming the file
            del sys.modules[key]
            # The line in the adapter: a syntax error's own, else the last frame in the file. A
            # file that cannot be read has neither.
            lines = (
                [e.lineno]
                if isinstance(e, SyntaxError)
                else [f.lineno for f in traceback.extract_tb(e.__traceback__) if f.filename == str(path)]
            )
            where = f"{path}:{lines[-1]}" if lines else str(path)
            raise HarnessError(f"{where}: {traceback.format_exception_only(e)[-1].strip()}") from e
        missing = [m for m in MEMBERS if not hasattr(module, m)]
        ext_test = REPO / "tests" / "adapters" / f"{name}.py"
        has_inline = hasattr(module, "selftest")
        has_external = ext_test.is_file()
        if not has_inline and not has_external:
            missing.append("selftest")
        if missing:
            del sys.modules[key]
            raise HarnessError(f"{path}: defines no {', '.join(missing)}, which every adapter defines")
        if has_inline and has_external:
            del sys.modules[key]
            raise HarnessError(f"{path}: defines inline selftest alongside {ext_test}")
    return sys.modules[key]


def load() -> list[types.ModuleType]:
    """The adapter of each frontend of FRONTENDS, in that order; each is loaded once."""
    return [adapter(name) for name in FRONTENDS]


def planned(ctx: types.SimpleNamespace, chosen: tuple[str, ...]) -> list[types.ModuleType]:
    """The adapter of each frontend of `chosen`, in the order of FRONTENDS, each with its plan in
    `ctx.plans` by NAME. OpenCode, oh-my-pi and Antigravity copy files from the Claude Code
    layer's plan: where `chosen` names one of them and not `claude`, `ctx.plans["claude"]` holds
    the Claude Code adapter's `copies`, which read nothing below ~/.claude, and its lines are not
    printed. An adapter that `chosen` does not name is not planned."""
    chosen_adapters = [a for a in load() if a.NAME in chosen]
    if "claude" not in chosen and chosen_adapters:
        with contextlib.redirect_stdout(io.StringIO()):
            ctx.plans["claude"] = adapter("claude").copies(ctx, require_models=False)
    for a in chosen_adapters:
        ctx.plans[a.NAME] = a.plan(ctx)
    return chosen_adapters
