"""The cases of `adapters/antigravity/adapter.py`: the Antigravity layer of `harness install` end
to end on scratch HOMEs, permission and path rules, settings and grants merges, `denyWrite`
expansion, model tables, agents, councils, Kaimon and `lean-lsp` MCP configuration."""

import contextlib
import dataclasses
import hashlib
import importlib
import io
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Protocol, cast

from harness import REPO, HarnessError, frontends, frontmatter, fsutil, install, install_cases, jsonio
from harness import profile as profile_module
from harness.jsonio import JsonValue

SOURCE = REPO / "adapters" / "antigravity"
FIXTURES = SOURCE / "fixtures"
# Antigravity ends an MCP tool call after 180 s (`timed out after 3m0s`), with no result and no job
# id, so Kaimon's KAIMON_GATE_PROMOTE_AFTER must make a slow `ex` call a job before that.
MCP_DEADLINE_S = 180
# The characters that a regular expression reads as special, but `*`, written out here so that the
# cases do not take them from the code that they check.
SPECIAL = "\\.^$|?+()[]{}"
# The tiers of [antigravity] in examples/models.toml, written out here.
EXAMPLE_TIERS = {"large": "inherit", "medium": "flash", "small": "flash_lite"}
# The table [antigravity] and its sub-tables in a models.toml text, up to the next table.
ANTIGRAVITY_TABLE = re.compile(r"(?ms)^\[antigravity(?:\.[A-Za-z_]+)?\]\n.*?(?=^\[|\Z)")
# The names that Antigravity accepts in a subagent's `tools:`, both families, written out here so
# that the cases do not take them from TOOLS.
ROUND5 = {
    "read_file",
    "write_file",
    "edit_file",
    "view_file",
    "write_to_file",
    "replace_file_content",
    "grep_search",
    "find_by_name",
    "list_dir",
    "run_command",
    "search_web",
    "read_url_content",
}
_FAKE_AUTH = "fake-token-of-the-cases\n"

type _CaseFn = Callable[[Callable[[], object], str], None]
type _Snapshot = dict[str, tuple[int, str | bytes | None]]


class _Scratch(Protocol):
    tmp: pathlib.Path

    def fresh(
        self, tree_files: Iterable[str] = (), *, key: bool = True, raw: str | None = None
    ) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]: ...

    @staticmethod
    def env(base: pathlib.Path) -> dict[str, str]: ...

    @staticmethod
    def run(
        base: pathlib.Path,
        *argv: str,
        extra_env: Mapping[str, str | None] | None = None,
        models: str | pathlib.Path = ...,
    ) -> tuple[int | None, str]: ...

    @staticmethod
    def refused(code: int | None, text: str) -> bool: ...

    @staticmethod
    def tail(text: str) -> str: ...

    def case(self, ok: Callable[[], object], label: str) -> None: ...

    @staticmethod
    def mode(path: pathlib.Path) -> int: ...

    @staticmethod
    def snapshot(base: pathlib.Path) -> _Snapshot: ...


class _AntigravityAdapter(Protocol):
    BUDGET: int
    DELTA: pathlib.Path
    GLOB_RULE: bytes
    GRANTS_MANIFEST: str
    GUARD_PATHS: pathlib.Path
    HOOK: str
    LISTS: tuple[str, ...]
    MCP_TOOL: re.Pattern[str]
    POSTURE: dict[str, object]
    REGEX_SPECIAL: re.Pattern[str]
    SETTINGS: pathlib.Path
    SOURCE: pathlib.Path
    TOOLS: dict[str, tuple[str, ...]]
    TRANSLATE: str
    UNDER: pathlib.Path
    WORKTREE_PATH: str

    def check_sizes(self, texts: list[tuple[str, bytes]]) -> None: ...
    def clones(self) -> list[pathlib.Path]: ...
    def command_rule(self, body: str, *, allow: bool = False) -> str: ...
    def deny_write(
        self,
        entries: Sequence[str],
        home: str,
        root: pathlib.Path,
        found: Sequence[pathlib.Path],
        taken: Sequence[str] = (),
    ) -> tuple[list[str], list[tuple[str, ...]]]: ...
    def guard_paths(
        self, profile: profile_module.Profile, root: pathlib.Path, *, web_deny: tuple[str, ...] = ()
    ) -> str: ...
    def load_models(
        self, path: str | pathlib.Path, agents: str | pathlib.Path
    ) -> tuple[dict[str, str], dict[str, str]]: ...
    def merge_grants_and_owned(
        self,
        path: pathlib.Path,
        rules: Mapping[str, Sequence[str]],
        previous: Mapping[str, Sequence[str]] | None = None,
    ) -> tuple[bytes, dict[str, list[str]]]: ...
    def merge_grants(
        self,
        path: pathlib.Path,
        rules: Mapping[str, Sequence[str]],
        previous: Mapping[str, Sequence[str]] | None = None,
    ) -> bytes: ...
    def read_grants_manifest(self, path: pathlib.Path) -> dict[str, list[str]]: ...
    def render_grants_manifest(self, rules: Mapping[str, Sequence[str]]) -> bytes: ...
    def relocate(self, data: bytes, root: str) -> bytes: ...
    def render_agent(
        self,
        path: str | os.PathLike[str],
        tiers: dict[str, str],
        overrides: dict[str, str],
        root: str = "~/.gemini/config",
    ) -> bytes: ...
    def render_permissions(
        self,
        cfg: dict[str, JsonValue],
        profile: profile_module.Profile,
        root: pathlib.Path,
        *,
        network_lists: Mapping[str, object] | None = None,
    ) -> tuple[dict[str, list[str]], list[tuple[str, str, str | None]]]: ...
    def render_rule(self, src: pathlib.Path, data: bytes) -> bytes: ...
    def render_skill(self, data: bytes) -> bytes: ...
    def rule_matches(self, rule: str, command: str) -> bool: ...
    def under_antigravity(self, meta: Mapping[str, object], body: str, text: str | None = None) -> str: ...
    def worktree_rule(self, home: str, python: str | None = None) -> str: ...


class _ClaudeAdapter(Protocol):
    def settings_template(
        self, profile: profile_module.Profile, network: pathlib.Path
    ) -> dict[str, JsonValue]: ...


class _PathListModule(Protocol):
    WORD_BREAK: str

    def bash_matcher(self, body: str) -> Callable[[list[str], str], bool]: ...


class _InstallModule(Protocol):
    def source_files(self, directory: pathlib.Path) -> list[pathlib.Path]: ...

    def install_file(
        self,
        *,
        apply: bool,
        data: bytes,
        dst: pathlib.Path,
        label: str,
        backup: bool = False,
    ) -> int: ...


class _InstallCasesModule(Protocol):
    RULE_HEAD: str
    Scratch: Callable[[Callable[[object, str], None], str], _Scratch]

    def scratch_profile(
        self, path: pathlib.Path, tree: str | pathlib.Path | None, raw: str | None = None
    ) -> pathlib.Path: ...
    def rule_names(self, directory: pathlib.Path) -> list[str]: ...
    def skill_names(self, directory: pathlib.Path) -> list[str]: ...
    def source_name_cases(self, case: _CaseFn, tmp: str) -> None: ...


class _FrontmatterModule(Protocol):
    MCP: str

    def parse_file(self, path: pathlib.Path, data: bytes | None = None) -> frontmatter.Frontmatter: ...


@dataclasses.dataclass(frozen=True)
class _RuleBundle:
    profile: profile_module.Profile
    root: pathlib.Path
    perms: dict[str, list[str]]
    allowed_domains: frozenset[str]
    rules: dict[str, list[str]]
    dropped: list[tuple[str, str, str | None]]
    reasons: dict[tuple[str, str], str | None]
    kaimon: dict[str, list[str]]
    unsandboxed: list[str]
    extras: list[str]
    worktree: str


class _Rng:
    """Deterministic pseudo-random generator seeded by a string, for test word-list sampling."""

    def __init__(self, seed: str) -> None:
        self._state = int.from_bytes(hashlib.sha256(seed.encode("utf-8")).digest()[:8], "little") or 1

    def _next(self) -> int:
        # SplitMix64 step, deterministic across Python versions.
        self._state = (self._state + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
        z = self._state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
        return z ^ (z >> 31)

    def randrange(self, stop: int) -> int:
        return self._next() % stop

    def randint(self, low: int, high: int) -> int:
        return low + self.randrange(high - low + 1)

    def choice[T](self, seq: Sequence[T]) -> T:
        return seq[self.randrange(len(seq))]

    def unit_float(self) -> float:
        return (self._next() >> 11) / (1 << 53)


def _adapter() -> _AntigravityAdapter:
    return cast("_AntigravityAdapter", frontends.adapter("antigravity"))


def _claude() -> _ClaudeAdapter:
    return cast("_ClaudeAdapter", frontends.adapter("claude"))


def _install() -> _InstallModule:
    return cast("_InstallModule", install)


def _install_cases() -> _InstallCasesModule:
    return cast("_InstallCasesModule", install_cases)


def _frontmatter() -> _FrontmatterModule:
    return cast("_FrontmatterModule", frontmatter)


RULE_HEAD = _install_cases().RULE_HEAD


def _rule_names(directory: pathlib.Path) -> list[str]:
    return _install_cases().rule_names(directory)


def _skill_names(directory: pathlib.Path) -> list[str]:
    return _install_cases().skill_names(directory)


def _source_name_cases(case: _CaseFn, tmp: str) -> None:
    _install_cases().source_name_cases(case, tmp)


def _json_obj(text: str, where: str) -> dict[str, JsonValue]:
    value = jsonio.loads(text, where=where, top=object)
    if not isinstance(value, dict):
        raise TypeError(f"{where}: expected JSON object, got {type(value).__name__}")
    return value


def _as_dict(value: object) -> dict[str, JsonValue]:
    if not isinstance(value, dict):
        raise TypeError(f"expected dict, got {type(value).__name__}")
    return cast("dict[str, JsonValue]", value)


def _as_str_list(value: object) -> list[str]:
    if not isinstance(value, list):
        raise TypeError(f"expected list, got {type(value).__name__}")
    items = cast("list[object]", value)
    if not all(isinstance(x, str) for x in items):
        raise TypeError("expected list of str")
    return cast("list[str]", items)


def _as_dict_str_list(value: object) -> dict[str, list[str]]:
    return {k: _as_str_list(v) for k, v in _as_dict(value).items()}


def _perm_lists(value: object) -> dict[str, list[str]]:
    raw = _as_dict(value)
    return {k: _as_str_list(raw[k]) for k in ("deny", "ask", "allow") if k in raw}


def selftest() -> tuple[int, int]:
    """The Antigravity layer of `harness install`, end to end on scratch HOMEs."""
    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  antigravity: {label}")

    with tempfile.TemporaryDirectory() as tmp:
        scratch = _install_cases().Scratch(check, tmp)
        _source_name_cases(scratch.case, tmp)
        layer_cases(scratch)
        instruction_cases(scratch)
        rule_cases(scratch.case)
        merge_cases(scratch)
        grants_cases(scratch)
        web_deny_cases(scratch)
        deny_write_cases(scratch)
        model_cases(scratch)
        agent_cases(scratch)
        council_cases(scratch)
        kaimon_cases(scratch)
        lean_mcp_cases(scratch)
    return total, wrong


def guard_sources() -> list[str]:
    """Each file of the guard package of this repository, hooks/guard/, relative to it, without a
    hidden name or a __pycache__ that a run leaves."""
    root = REPO / "hooks" / "guard"
    found = (path.relative_to(root) for path in root.rglob("*") if path.is_file())
    return sorted(
        path.as_posix()
        for path in found
        if not any(part.startswith(".") or part == "__pycache__" for part in path.parts)
    )


def _commands_of(value: object) -> list[str]:
    """Every string value of a key `command` in the JSON value `value`."""
    if isinstance(value, dict):
        return [
            c
            for k, v in cast("dict[object, object]", value).items()
            for c in ([v] if k == "command" and isinstance(v, str) else _commands_of(v))
        ]
    if isinstance(value, list):
        return [c for v in cast("list[object]", value) for c in _commands_of(v)]
    return []


def layer_cases(scratch: _Scratch) -> None:
    """The files of the layer, the warning with no ~/.gemini/, hooks.json and the copies."""
    case, run, tail = scratch.case, scratch.run, scratch.tail
    line = re.compile(r"^antigravity/(\S+)\s+(\S+)", re.M)
    rules = sorted([*_rule_names(REPO / "rules"), "meta-repository.md"])
    texts = [
        "config/GEMINI.md",
        *(f"config/rules/{n}" for n in ["RTK.md", "core.md", "research-tree.md", *rules]),
        *(f"config/skills/{f}" for f in skills_files()),
        *(f"config/agents/{p.name}" for p in (REPO / "agents").glob("*.md")),
    ]
    package = guard_sources()
    want = sorted(
        [
            "config/hooks.json",
            "config/guard-paths.json",
            "config/harness-grants.json",
            *(f"config/hooks/guard/{f}" for f in package),
            "config/hooks/install-drift.py",
            "antigravity-cli/settings.json",
            "config/config.json",
            *texts,
        ]
    )

    base, _, _ = scratch.fresh()
    code, dry = run(base)
    warned = [w for w in dry.split("WARNING: ")[1:] if ".gemini" in w]
    case(
        lambda: (
            code in (0, 1)
            and line.findall(dry) == []
            and len(warned) == 1
            and str(base / "home" / ".gemini") in warned[0]
            and not (base / "home" / ".gemini").exists()
        ),
        "with no ~/.gemini/, the dry run lists no file of the layer and gives one warning that names the "
        f"directory: {code}, {line.findall(dry)}, {warned}",
    )

    base, _, _ = scratch.fresh()
    (base / "home" / ".gemini").write_text("x")
    code, dry = run(base)
    warned = [w for w in dry.split("WARNING: ")[1:] if ".gemini" in w]
    case(
        lambda: line.findall(dry) == [] and len(warned) == 1 and "is not a directory" in warned[0],
        f"with a file at ~/.gemini, the one warning says that it is not a directory: {warned}",
    )

    base, claude, _ = scratch.fresh(["instructions/research-tree.md", "rules/meta-repository.md"])
    gemini = base / "home" / ".gemini"
    gemini.mkdir()
    code, dry = run(base)
    listed = dict(line.findall(dry))
    case(
        lambda: (
            sorted(listed) == want
            and set(listed.values()) == {"INSTALL"}
            and sorted(p.relative_to(gemini).as_posix() for p in gemini.rglob("*")) == []
        ),
        "the dry run lists hooks.json, guard-paths.json, each file of the guard package below "
        "hooks/guard/, hooks/install-drift.py, antigravity-cli/settings.json, config/config.json, the "
        "instruction files, rules and skills, and one agents/<name>.md for each agent of agents/, each "
        f"INSTALL, and writes nothing: {code}, {sorted(set(listed) ^ set(want))}",
    )
    planned = {p.split("/")[2] for p in listed if p.startswith("config/skills/")}
    case(
        lambda: (
            "config/GEMINI.md" in listed
            and sorted(p for p in listed if re.fullmatch(r"config/rules/(RTK|core|research-tree)\.md", p))
            == ["config/rules/RTK.md", "config/rules/core.md", "config/rules/research-tree.md"]
            and sorted(
                p.removeprefix("config/rules/")
                for p in listed
                if p.startswith("config/rules/")
                and p not in ("config/rules/RTK.md", "config/rules/core.md", "config/rules/research-tree.md")
            )
            == rules
            and sorted(planned) == _skill_names(REPO / "skills")
        ),
        f"the dry run lists the global file, the three always-on files, one rule file for each of the "
        f"{len(rules)} rules and one skills/<name>/ for each of the {len(planned)} skills: {sorted(listed)}",
    )
    code, text = run(base, "--apply")
    if code != 0:
        case(
            lambda: False,
            f"the setup install --apply of the Antigravity cases exits {code}: {tail(text)!r}; "
            "the cases after it do not run",
        )
        return
    installed = sorted(p.relative_to(gemini).as_posix() for p in gemini.rglob("*") if p.is_file())
    case(
        lambda: installed == want,
        f"--apply installs those files below ~/.gemini/, and nothing else: {installed}",
    )
    _layer_hooks_and_guards(scratch, base, claude, gemini, package)
    _layer_settings_and_grants(scratch, base, gemini, line, want)


def _layer_hooks_and_guards(
    scratch: _Scratch,
    base: pathlib.Path,
    claude: pathlib.Path,
    gemini: pathlib.Path,
    package: list[str],
) -> None:
    """Hooks, guard package copies, and guard-paths.json assertions for `layer_cases`."""
    agy = _adapter()
    case = scratch.case
    config = gemini / "config"
    hooks_text = (config / "hooks.json").read_text() if (config / "hooks.json").is_file() else None
    python = shlex.quote(str(base / "python" / "bin" / "python"))
    handler = f"{python} {shlex.quote(str(config / 'hooks' / 'guard'))} --from antigravity"
    start = (
        python
        + " -c "
        + shlex.quote(agy.TRANSLATE)
        + " "
        + shlex.quote(str(config / "hooks" / "install-drift.py"))
    )
    case(
        lambda: (
            hooks_text is not None
            and _json_obj(hooks_text, "hooks.json")
            == {
                agy.HOOK: {
                    "SessionStart": [{"type": "command", "command": start, "timeout": 15}],
                    "PreToolUse": [
                        {"matcher": "*", "hooks": [{"type": "command", "command": handler, "timeout": 15}]}
                    ],
                }
            }
        ),
        f"hooks.json holds the one hook {agy.HOOK}: one SessionStart handler, which runs install-drift.py "
        "and turns its warning into injectSteps, and one PreToolUse group, matcher *, the guard package by "
        "its absolute path with --from antigravity, each on the environment's interpreter with a timeout of "
        f"15 s: {hooks_text!r}",
    )

    # Every command that the install writes for a .py hook or the guard package, in either frontend's
    # file, runs it on the scratch environment's interpreter.
    claude_hooks = _json_obj((claude / "settings.json").read_text(), "settings.json")["hooks"]
    runs_py = [
        c
        for c in _commands_of(claude_hooks)
        + (_commands_of(_json_obj(hooks_text, "hooks.json")) if hooks_text is not None else [])
        if ".py" in c or "/hooks/guard " in c
    ]
    case(
        lambda: (
            len(runs_py) > 2
            and all(shlex.split(c)[0] == str(base / "python" / "bin" / "python") for c in runs_py)
        ),
        "each command of ~/.claude/settings.json and hooks.json that runs a .py hook or the guard "
        f"package starts with the environment's interpreter: {runs_py}",
    )
    case(
        lambda: (
            (config / "hooks" / "install-drift.py").read_bytes()
            == (claude / "hooks" / "install-drift.py").read_bytes()
            and scratch.mode(config / "hooks" / "install-drift.py")
            == scratch.mode(claude / "hooks" / "install-drift.py")
        ),
        "hooks/install-drift.py is the Claude Code layer's copy, with its mode",
    )
    diff_copies = [
        f
        for f in package
        if (config / "hooks" / "guard" / f).read_bytes() != (claude / "hooks" / "guard" / f).read_bytes()
        or scratch.mode(config / "hooks" / "guard" / f) != scratch.mode(claude / "hooks" / "guard" / f)
    ]
    case(
        lambda: package != [] and diff_copies == [],
        f"each file of hooks/guard/ is the Claude Code layer's copy, with its mode: {diff_copies}",
    )
    hook_entries = sorted(p.name for p in (config / "hooks").iterdir())
    case(
        lambda: hook_entries == ["guard", "install-drift.py"],
        f"hooks/ holds the guard package and install-drift.py, and no other file: {hook_entries}",
    )
    _layer_guard_paths(scratch, base, gemini)


def _layer_guard_paths(scratch: _Scratch, base: pathlib.Path, gemini: pathlib.Path) -> None:
    """`guard-paths.json` assertions for `layer_cases`."""
    agy = _adapter()
    case = scratch.case
    config = gemini / "config"
    profile = profile_module.load(base / "profile.toml")
    opencode = _as_str_list(
        _json_obj(profile_module.render_file(agy.GUARD_PATHS, profile), str(agy.GUARD_PATHS))["deny"]
    )
    h = profile.home
    template = _perm_lists(
        _json_obj(profile_module.render_file(agy.SETTINGS, profile), str(agy.SETTINGS))["permissions"]
    )
    edits = {
        key: [re.sub(r"^//+", "/", e[len("Edit(") : -1]) for e in template[key] if e.startswith("Edit(")]
        for key in ("deny", "ask")
    }
    # The asks that the template leaves to Claude Code's hook edit-scope.py follow its own.
    edits["ask"] += [f"{h}/Research/**/.githooks/**", f"{h}/Research/**/.github/workflows/**"]
    bash = {
        key: [e[len("Bash(") : -1] for e in template[key] if e.startswith("Bash(")] for key in ("deny", "ask")
    }
    # The Edit rules of Claude Code's copied files, below Antigravity's copies, written out: RTK.md and
    # the files of instructions/ are in rules/, the other roots at the same path.
    copied = ("RTK.md", "instructions/", "hooks/", "rules/", "skills/")

    def moved(p: str) -> str:
        rest = p[len(h + "/.claude/") :]
        rest = (
            "rules/RTK.md"
            if rest == "RTK.md"
            else "rules/" + rest.removeprefix("instructions/")
            if rest.startswith("instructions/")
            else rest
        )
        return f"{gemini}/config/{rest}"

    copies = {
        key: [moved(p) for p in edits[key] if p.startswith(tuple(f"{h}/.claude/{c}" for c in copied))]
        for key in ("deny", "ask")
    }
    globals_ = [
        f"{gemini}/config/GEMINI.md",
        f"{gemini}/config/AGENTS.md",
        f"{gemini}/GEMINI.md",
        f"{gemini}/config/agents/**",
        f"{gemini}/config/config.json",
        f"{gemini}/config/harness-grants.json",
    ]
    lists = config / "guard-paths.json"
    written = _as_dict_str_list(_json_obj(lists.read_text(), "guard-paths.json")) if lists.is_file() else {}
    case(
        lambda: (
            written["edit"][len(edits["deny"]) :] == [*copies["deny"], *globals_]
            and written["ask"][len(edits["ask"]) :] == copies["ask"]
            and {
                f"{gemini}/config/rules/RTK.md",
                f"{gemini}/config/rules/**",
                f"{gemini}/config/skills/build-part/**",
                f"{gemini}/config/hooks/**",
            }
            <= set(copies["deny"])
            and len(
                [p for p in edits["deny"] if p in (f"{h}/.claude/RTK.md", f"{h}/.claude/instructions/**")]
            )
            == 2
            and not {f"{gemini}/config/RTK.md", f"{gemini}/config/instructions/**"} & set(written["edit"])
            and copies["ask"] == [f"{gemini}/config/skills/**"]
        ),
        "after the template's Edit rules, `edit` holds each Edit deny of a copied path below ~/.claude/ as "
        "the path of its copy below ~/.gemini/config/, RTK.md and instructions/ in rules/, then GEMINI.md, "
        "AGENTS.md, ~/.gemini/GEMINI.md, the installed agents and the app's config.json, and `ask` each such "
        "Edit ask: "
        f"{written.get('edit', [])[len(edits['deny']) :]}, {written.get('ask', [])[len(edits['ask']) :]}",
    )
    case(
        lambda: (
            written
            == {
                "deny": [
                    *opencode,
                    str(base / "home/.config/kaimon/auth-token"),
                    f"{gemini}/config/mcp_config.json",
                    f"{gemini}/config/hooks.json",
                    f"{gemini}/config/hooks/**",
                    f"{gemini}/config/guard-paths.json",
                    f"{gemini}/antigravity-cli/settings.json",
                ],
                "edit": [*edits["deny"], *copies["deny"], *globals_],
                "ask": [*edits["ask"], *copies["ask"]],
                "bash_deny": bash["deny"],
                "bash_ask": bash["ask"],
                "web_deny": [],
            }
            and len(edits["deny"]) >= 54
            and len(edits["ask"]) >= 4
            and len(bash["deny"]) >= 186
            and len(bash["ask"]) >= 88
        ),
        "guard-paths.json keeps the shared deny list and protects the actual token, MCP config and layer "
        "files; `edit` is every Edit deny of the template and `ask` every Edit ask, each then with "
        "Antigravity's copies; `bash_deny` and `bash_ask` are the bodies of every Bash deny and ask, entry "
        f"by entry: { {k: len(v) for k, v in written.items()} }",
    )


def _layer_settings_and_grants(
    scratch: _Scratch,
    base: pathlib.Path,
    gemini: pathlib.Path,
    line: re.Pattern[str],
    want: list[str],
) -> None:
    """CLI `settings.json`, app `config.json`, and idempotence assertions for `layer_cases`."""
    agy = _adapter()
    case, run = scratch.case, scratch.run
    config = gemini / "config"
    profile = profile_module.load(base / "profile.toml")
    h = profile.home
    rendered = _json_obj(profile_module.render_file(agy.SETTINGS, profile), str(agy.SETTINGS))
    template = _perm_lists(rendered["permissions"])
    new = gemini / "antigravity-cli" / "settings.json"
    settings = _json_obj(new.read_text(), "settings.json") if new.is_file() else {}
    case(
        lambda: (
            settings["toolPermission"] == "proceed-in-sandbox"
            and settings["enableTerminalSandbox"] is True
            and "allowNonWorkspaceAccess" not in settings
            and sorted(settings) == sorted(["permissions", *agy.POSTURE])
        ),
        "a new settings.json holds the three keys, with the sandbox on and proceed-in-sandbox, and no "
        f"allowNonWorkspaceAccess: {sorted(settings)}",
    )
    kaimon = {
        key: [
            f"mcp({m.group(1)}/{m.group(2)})"
            for e in template[key]
            if (m := agy.MCP_TOOL.fullmatch(e)) is not None
        ]
        for key in agy.LISTS
    }
    cli = _as_dict_str_list(settings.get("permissions", {}))
    excluded = _as_str_list(_as_dict(rendered["sandbox"])["excludedCommands"])
    unsandboxed = [f"command({w})" for w in dict.fromkeys(e.split()[0] for e in excluded)]
    worktree = agy.worktree_rule(h, python=str(base / "python" / "bin" / "python"))

    def before_unsandboxed(key: str) -> list[str]:
        """The list `key` of the CLI's permissions up to the rules of excludedCommands and the
        worktree hook rule at its end, and `deny` up to the `read_file` denies of the template's
        denyWrite at its end."""
        rules = cli.get(key, [])
        while key == "allow" and rules and (rules[-1] in unsandboxed or rules[-1] == worktree):
            rules = rules[:-1]
        while key == "deny" and rules and rules[-1].startswith("read_file("):
            rules = rules[:-1]
        return rules

    case(
        lambda: (
            all(
                kaimon[key]
                and before_unsandboxed(key)[-len(kaimon[key]) :] == kaimon[key]
                and not [r for r in before_unsandboxed(key)[: -len(kaimon[key])] if r.startswith("mcp(")]
                for key in agy.LISTS
            )
            and "mcp(kaimon/*)" not in cli["allow"]
        ),
        "the CLI's settings.json holds each Kaimon tool of the template as mcp(kaimon/<tool>) after the "
        "other rules of its list, in `allow` before the rules of excludedCommands, and no mcp(kaimon/*): "
        f"{ {key: before_unsandboxed(key)[-2:] for key in agy.LISTS} }",
    )
    case(
        lambda: (
            len(unsandboxed) >= 4
            and cli["allow"][len(before_unsandboxed("allow")) :]
            == [*(r for r in unsandboxed if r not in before_unsandboxed("allow")), worktree]
            and all(cli["allow"].count(r) == 1 for r in [*unsandboxed, worktree])
        ),
        f"the CLI's settings.json ends its allow list with each rule of excludedCommands, {unsandboxed}, "
        "that the list does not hold, then the worktree hook rule, and holds each once: "
        f"{cli.get('allow', [])[-4:]}",
    )
    app = config / "config.json"
    grants = _json_obj(app.read_text(), "config.json") if app.is_file() else {}
    app_grants = _as_dict_str_list(_as_dict(grants.get("userSettings", {})).get("globalPermissionGrants", {}))
    expected_denies = {
        f"read_file({base / 'home/.config/kaimon/auth-token'})",
        f"read_file({config / 'mcp_config.json'})",
        *(
            f"write_file({config / rel})"
            for rel in (
                "mcp_config.json",
                "hooks.json",
                "hooks",
                "guard-paths.json",
                "config.json",
                "harness-grants.json",
            )
        ),
        f"write_file({gemini / 'antigravity-cli/settings.json'})",
    }
    case(
        lambda: (
            pathlib.Path(h) != base / "home"
            and expected_denies <= set(cli["deny"])
            and expected_denies <= set(app_grants["deny"])
        ),
        "with a different profile home, the CLI and app deny access to the actual token and control paths",
    )
    case(
        lambda: all(app_grants["allow"].count(r) == 1 for r in [*unsandboxed, worktree]),
        "the app's config.json holds each rule of excludedCommands and the worktree hook rule once in its "
        f"allow grants: {app_grants.get('allow', [])[-4:]}",
    )
    case(
        lambda: (
            grants
            == {"userSettings": {"globalPermissionGrants": {k: cli[k] for k in ("allow", "deny", "ask")}}}
            and list(app_grants) == ["allow", "deny", "ask"]
            and not list(config.glob("config.json.bak-*"))
        ),
        "a new config/config.json holds userSettings.globalPermissionGrants alone, its allow, deny and ask "
        f"the rules of the CLI's permissions, and no backup is made: {list(grants)}",
    )
    code, text = run(base, "--apply")
    case(
        lambda: (
            code == 0
            and dict(line.findall(text)) == dict.fromkeys(want, "already")
            and not list((gemini / "antigravity-cli").glob("settings.json.bak-*"))
            and not list(config.glob("config.json.bak-*"))
        ),
        "a second --apply finds every file identical and makes no backup: "
        f"{code}, {dict(line.findall(text))}",
    )


def instruction_cases(scratch: _Scratch) -> None:
    """The global file, the always-on files, the rules and the skills: their sizes, their paths,
    their frontmatter, the delta, the files with no source, and the refusals."""
    agy = _adapter()
    case, run, tail = scratch.case, scratch.run, scratch.tail
    base, claude, tree = scratch.fresh(["instructions/research-tree.md", "rules/meta-repository.md"])
    gemini = base / "home" / ".gemini"
    gemini.mkdir()
    # Under a umask of 077 a file written with no mode is 0600, where the Claude Code layer writes its
    # skill files 0644, so the mode case below sees a mode that the plan drops.
    umask = os.umask(0o077)
    try:
        code, text = run(base, "--apply")
    finally:
        os.umask(umask)
    if code != 0:
        case(
            lambda: False,
            f"the setup install --apply of the Antigravity instruction cases exits {code}: "
            f"{tail(text)!r}; the cases after it do not run",
        )
        return
    config = gemini / "config"
    if not (config / "GEMINI.md").is_file():
        case(
            lambda: False,
            "the setup install --apply of the Antigravity instruction cases writes "
            "~/.gemini/config/GEMINI.md; the cases after it do not run",
        )
        return
    rules = sorted((config / "rules").glob("*.md"))
    sizes = {p.name: len(p.read_bytes()) for p in [config / "GEMINI.md", *rules]}
    # A glob rule loads only for a matching file, so the budget counts the global file and the
    # always-on rules alone, as check_sizes does.
    budget_files: list[pathlib.Path] = [config / "GEMINI.md", *rules]
    contents: list[bytes] = [p.read_bytes() for p in budget_files]
    always_on = sum(len(data) for data in contents if not data.startswith(agy.GLOB_RULE))
    case(
        lambda: (
            len(sizes) == 5 + len(_rule_names(REPO / "rules"))
            and max(sizes.values()) < 24000
            and always_on < agy.BUDGET
            and not [
                n
                for n in sizes
                if b"@[" in (config / "rules" / n if n != "GEMINI.md" else config / n).read_bytes()
            ]
        ),
        "each installed instruction file and rule is below 24,000 bytes and holds no include, and the global "
        f"file and the always-on rules are below 20,000 tokens at 4 bytes a token: {always_on} bytes, "
        f"{sizes}",
    )

    # Each text but the global file names Antigravity's copies; a ~/.claude/ path that is left names
    # Claude Code itself, outside the roots that Antigravity copies.
    texts = [p for p in config.rglob("*.md") if p != config / "GEMINI.md"]
    hits = [
        (p.relative_to(config).as_posix(), line_text)
        for p in texts
        for line_text in p.read_text(encoding="utf-8").splitlines()
        if "~/.claude/" in line_text
    ]
    shared = [h for h in hits if any(root in h[1] for root in frontends.SHARED_ROOTS)]
    moved = [p for p in texts if "~/.gemini/config/rules/" in p.read_text(encoding="utf-8")]
    case(
        lambda: not shared and hits and moved,
        "a grep of the rendered set for ~/.claude/ finds only the lines that name Claude Code itself, "
        f"{len(hits)} of them, and none of frontends.SHARED_ROOTS; {len(moved)} texts name "
        f"~/.gemini/config/rules/: {shared[:3]}",
    )
    _instruction_rules_and_skills(scratch, claude, tree, gemini)
    _instruction_extras_and_tree(scratch, base, gemini)
    _instruction_refusals_and_bounds(scratch)


def _instruction_rules_and_skills(
    scratch: _Scratch,
    claude: pathlib.Path,
    tree: pathlib.Path,
    gemini: pathlib.Path,
) -> None:
    """Rule triggers, delta checks, and skill rendering assertions for `instruction_cases`."""
    agy = _adapter()
    case, mode = scratch.case, scratch.mode
    config = gemini / "config"
    # A rule's `paths` becomes Antigravity's glob trigger, and the delta lists the rule with its scope.
    source = (REPO / "rules" / "julia-code.md").read_bytes()
    end = source.index(b"\n---\n", 3)
    description = re.findall(rb"^description: (.*)$", source[:end], re.M)[0].decode()
    installed = (config / "rules" / "julia-code.md").read_bytes()
    case(
        lambda: (
            installed
            == (
                f'---\ntrigger: glob\nglobs: "**/*.jl"\ndescription: {json.dumps(description)}'.encode()
                + agy.relocate(source[end:], "~/.gemini/config")
            )
        ),
        "rules/julia-code.md reads back as trigger: glob, globs **/*.jl, its description and its body: "
        f"{installed[:120]!r}",
    )
    several = (config / "rules" / "instruction-files.md").read_text().split("\n")[:3]
    case(
        lambda: (
            several
            == [
                "---",
                "trigger: glob",
                'globs: "**/CLAUDE.md, **/SKILL.md, **/agents/*.md, **/rules/*.md, **/AGENTS.md"',
            ]
        ),
        f"a rule of several paths has them as one `globs`, joined by `, `: {several}",
    )
    delta = (agy.SOURCE / "ANTIGRAVITY-DELTA.md").read_text()
    unlisted = [n for n in _rule_names(REPO / "rules") if f"| `{n}` |" not in delta]
    case(
        lambda: not unlisted and "| `meta-repository.md` |" in delta and "~/.gemini/config/rules/" in delta,
        f"ANTIGRAVITY-DELTA.md lists each rule of rules/ and meta-repository.md with its scope: {unlisted}",
    )
    promote = re.findall(
        r"<key>KAIMON_GATE_PROMOTE_AFTER</key>\s*<string>(\d+)",
        (REPO / "launchagents" / "kaimon.plist").read_text(),
    )
    stated = re.findall(r"An `ex` call waits up to (\d+) s for its result", delta)
    case(
        lambda: len(promote) == 1 and int(promote[0]) < MCP_DEADLINE_S and stated == promote,
        f"the KAIMON_GATE_PROMOTE_AFTER of kaimon.plist, {promote}, is below Antigravity's MCP deadline of "
        f"{MCP_DEADLINE_S} s, and ANTIGRAVITY-DELTA.md states it: {stated}",
    )
    core = (config / "rules" / "core.md").read_bytes()
    case(
        lambda: (
            core
            == b"---\ntrigger: always_on\n---\n\n"
            + agy.relocate((REPO / "instructions" / "core.md").read_bytes(), "~/.gemini/config")
            and (config / "rules" / "RTK.md")
            .read_bytes()
            .startswith(b"---\ntrigger: always_on\n---\n\n# RTK")
            and (config / "rules" / "research-tree.md").read_bytes()
            == b"---\ntrigger: always_on\n---\n\n" + (tree / "instructions" / "research-tree.md").read_bytes()
        ),
        f"the core, RTK.md and the tree instructions are rules with trigger: always_on: {core[:60]!r}",
    )

    # A skill keeps `name` and `description` and drops `model`; its own files go beside it, with their modes.
    skill = (config / "skills" / "build-part" / "SKILL.md").read_text()
    head = skill.split("\n---\n", 1)[0].splitlines()[1:]
    keys = [entry.split(":", 1)[0] for entry in head if not entry.startswith(" ")]
    case(
        lambda: keys == ["name", "description"] and head[0] == "name: build-part",
        f"skills/build-part/SKILL.md keeps name and description and drops model: {keys}",
    )
    heads = {
        p.parent.name: p.read_text().split("\n---\n", 1)[0] for p in (config / "skills").glob("*/SKILL.md")
    }
    case(
        lambda: (
            sorted(heads) == _skill_names(REPO / "skills")
            and all(
                re.search(r"(?m)^name: ", h)
                and re.search(r"(?m)^description: ", h)
                and not re.search(r"(?m)^model:", h)
                for h in heads.values()
            )
            and "disable-model-invocation: true" in heads["wait-what"]
        ),
        f"every SKILL.md keeps name and description, drops model, and keeps every other key: {sorted(heads)}",
    )
    own = [f for f in skills_files() if not f.endswith("/SKILL.md")]
    case(
        lambda: (
            own
            and all(
                (config / "skills" / f).read_bytes()
                == agy.relocate((claude / "skills" / f).read_bytes(), "~/.gemini/config")
                and mode(config / "skills" / f) == mode(claude / "skills" / f)
                for f in own
            )
        ),
        f"a skill's own files install beside its SKILL.md, with their modes: {own}",
    )

    # The delta states Antigravity's facts, is the global file, and holds at most
    # frontends.DELTA_BUDGET bytes.
    within, size_line = frontends.delta_budget(agy.SOURCE / "ANTIGRAVITY-DELTA.md")
    worktree_cmd = (
        "/usr/bin/env -i -C <repo> HOME=<home> "
        "PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin "
        "<home>/.local/share/research-harness/python/bin/python -E -s "
        "<home>/.claude/hooks/worktree.py add <branch>"
    )
    case(
        lambda: (
            within
            and (config / "GEMINI.md").read_bytes() == (agy.SOURCE / "ANTIGRAVITY-DELTA.md").read_bytes()
            and all(
                s in delta
                for s in [
                    "sandbox",
                    "config/hooks/guard",
                    "No RTK rewrite",
                    worktree_cmd,
                    "~/Research/.worktrees/",
                    "invoke_subagent",
                    "effort",
                    "CLAUDE.md",
                ]
            )
        ),
        "ANTIGRAVITY-DELTA.md is ~/.gemini/config/GEMINI.md, states the facts of the delta, and is within "
        f"its budget: {size_line}",
    )


def _instruction_extras_and_tree(scratch: _Scratch, base: pathlib.Path, gemini: pathlib.Path) -> None:
    """EXTRA detection, CRLF/relocate unit cases, and tree skill/rule cases for `instruction_cases`."""
    agy = _adapter()
    case, run = scratch.case, scratch.run
    config = gemini / "config"
    # An installed file with no source below the paths that the layer owns is EXTRA; Antigravity's
    # own files are neither listed nor touched.
    strays = [
        config / "rules" / "stray.md",
        config / "skills" / "gone" / "SKILL.md",
        config / "skills" / "build-part" / "old.md",
        config / "hooks" / "old.py",
        config / "skills" / "loose.md",
        config / "agents" / "gone.md",
    ]
    theirs = [
        gemini / "antigravity" / "x.json",
        config / "projects" / "p.json",
        config / "plugins" / "p" / "x.md",
        config / "rules" / ".DS_Store",
    ]
    for p in strays + theirs:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x\n")
    code, text = run(base)
    extra = re.findall(r"^EXTRA: (\S+) .*\n\s+To remove it:\s+(.*)$", text, re.M)
    case(
        lambda: (
            code == 0
            and sorted(extra)
            == sorted(
                [
                    (str(config / "rules" / "stray.md"), f"rm '{config / 'rules' / 'stray.md'}'"),
                    (str(config / "skills" / "gone"), f"rm -r '{config / 'skills' / 'gone'}'"),
                    (
                        str(config / "skills" / "build-part" / "old.md"),
                        f"rm '{config / 'skills' / 'build-part' / 'old.md'}'",
                    ),
                    (str(config / "hooks" / "old.py"), f"rm '{config / 'hooks' / 'old.py'}'"),
                    (str(config / "skills" / "loose.md"), f"rm '{config / 'skills' / 'loose.md'}'"),
                    (str(config / "agents" / "gone.md"), f"rm '{config / 'agents' / 'gone.md'}'"),
                ]
            )
            and all(p.read_text() == "x\n" for p in strays + theirs)
        ),
        "a file with no source below rules/, skills/, hooks/ or agents/ is EXTRA with its removal command, "
        f"and antigravity/, projects/, plugins/ and a hidden file are not listed: {code}, {extra}",
    )
    case(
        lambda: (
            agy.render_skill(b"---\nname: s\nmodel: large\n---\n\nmodel: kept\n")
            == b"---\nname: s\n---\n\nmodel: kept\n"
            and agy.render_skill(b"no frontmatter\nmodel: kept\n") == b"no frontmatter\nmodel: kept\n"
        ),
        "render_skill drops a `model:` line of the frontmatter only, and leaves a text with no frontmatter",
    )
    case(
        lambda: (
            agy.render_skill(b"---\r\nname: s\r\nmodel: large\r\n---\r\n\r\nmodel: kept\r\n")
            == b"---\r\nname: s\r\n---\r\n\r\nmodel: kept\r\n"
            and agy.render_skill(b"---\nmodel: kept\n") == b"---\nmodel: kept\n"
            and agy.render_skill(b"x\n---\nmodel: kept\n---\n") == b"x\n---\nmodel: kept\n---\n"
        ),
        "render_skill drops the `model:` line of a SKILL.md with CRLF line ends too, and leaves a text whose "
        "frontmatter does not close or does not open on line 1",
    )
    crlf = [
        ("glob", b'---\r\npaths: ["**/*.jl"]\r\ndescription: A CRLF rule.\r\n---\r\n\r\nbody\r\n'),
        ("always", b"---\r\ndescription: A CRLF rule.\r\n---\r\n\r\nbody\r\n"),
    ]
    case(
        lambda: (
            [agy.render_rule(pathlib.Path(f"{name}.md"), data) for name, data in crlf]
            == [
                b'---\ntrigger: glob\nglobs: "**/*.jl"\ndescription: "A CRLF rule."\n---\r\n\r\nbody\r\n',
                b'---\ntrigger: always_on\ndescription: "A CRLF rule."\n---\r\n\r\nbody\r\n',
            ]
        ),
        "a rule with CRLF line ends, which oh-my-pi's grammar accepts, renders with the trigger of one with "
        "LF and keeps its closing line and body",
    )
    # RTK.md and the files of instructions/ are rules of rules/, so a text names them there.
    case(
        lambda: (
            agy.relocate(
                b"~/.claude/RTK.md ~/.claude/instructions/core.md ~/.claude/rules/x.md "
                b"~/.claude/skills/a/SKILL.md",
                "~/.gemini/config",
            )
            == b"~/.gemini/config/rules/RTK.md ~/.gemini/config/rules/core.md ~/.gemini/config/rules/x.md "
            b"~/.gemini/config/skills/a/SKILL.md"
        ),
        "relocate names RTK.md and a file of instructions/ in rules/, and the other roots at the same path",
    )
    base, _, tree = scratch.fresh(["rules/names.md", "instructions/names-too.md"])
    named = "see ~/.claude/RTK.md and ~/.claude/instructions/core.md\n"
    (tree / "rules" / "names.md").write_text(RULE_HEAD + named)
    (tree / "instructions" / "names-too.md").write_text(named)
    (base / "home" / ".gemini").mkdir()
    code, text = run(base, "--apply")
    out = base / "home" / ".gemini" / "config" / "rules"
    got = [(out / n).read_text() if (out / n).is_file() else None for n in ("names.md", "names-too.md")]
    case(
        lambda: (
            code == 0
            and all(
                g is not None
                and g.endswith("see ~/.gemini/config/rules/RTK.md and ~/.gemini/config/rules/core.md\n")
                for g in got
            )
        ),
        "an installed rule and an always-on file name RTK.md and instructions/core.md in rules/: "
        f"{code}, {got}",
    )
    # A skill of the tree instructions: its SKILL.md loses `model:`, its other files keep their
    # frontmatter, and a text that is no `.md` keeps its ~/.claude/ paths.
    base, _, tree = scratch.fresh(["skills/s/SKILL.md", "skills/s/notes.md", "skills/s/run.sh"])
    (tree / "skills" / "s" / "SKILL.md").write_text(
        "---\nname: s\nmodel: large\ndescription: d\n---\n~/.claude/rules/x.md\n"
    )
    (tree / "skills" / "s" / "notes.md").write_text(
        "---\nmodel: kept\n---\n~/.claude/rules/x.md ~/.claude/RTK.md\n"
    )
    (tree / "skills" / "s" / "run.sh").write_text("cat ~/.claude/rules/x.md\n")
    (base / "home" / ".gemini").mkdir()
    code, text = run(base, "--apply")
    s = base / "home" / ".gemini" / "config" / "skills" / "s"
    got = [(s / n).read_text() if (s / n).is_file() else None for n in ("SKILL.md", "notes.md", "run.sh")]
    case(
        lambda: (
            code == 0
            and got
            == [
                "---\nname: s\ndescription: d\n---\n~/.gemini/config/rules/x.md\n",
                "---\nmodel: kept\n---\n~/.gemini/config/rules/x.md ~/.gemini/config/rules/RTK.md\n",
                "cat ~/.claude/rules/x.md\n",
            ]
        ),
        "a tree skill's SKILL.md drops model:, its own .md file keeps its frontmatter, each .md names "
        f"Antigravity's copies, and a script stays as it is: {code}, {got}",
    )
    # A file in a subdirectory of instructions/ and a file of rules/ that is no `.md` are neither
    # always-on files nor rules.
    base, claude, _ = scratch.fresh(["instructions/sub/x.md", "rules/tool.sh"])
    (base / "home" / ".gemini").mkdir()
    code, text = run(base)
    listed = re.findall(r"^antigravity/config/rules/(\S+)\s", text, re.M)
    case(
        lambda: (
            code == 1
            and (claude / "instructions" / "sub" / "x.md").exists() is False
            and re.search(r"^~/.claude/instructions/sub/x\.md\s+INSTALL$", text, re.M)
            and "x.md" not in listed
            and "tool.sh" not in listed
            and "core.md" in listed
        ),
        f"instructions/sub/x.md and rules/tool.sh install no Antigravity rule: {code}, {listed}",
    )


def _instruction_refusals_and_bounds(scratch: _Scratch) -> None:
    """Size-check refusals, pathless rules, and cap/budget boundary cases for `instruction_cases`."""
    agy = _adapter()
    case, run, tail = scratch.case, scratch.run, scratch.tail
    # The refusals, before anything is written: a rule of 25,000 bytes, and a rule whose name is
    # that of an always-on file.
    for name, data, why in [
        ("rules/big.md", RULE_HEAD + "x" * 25000 + "\n", "24,000 bytes"),
        ("rules/core.md", RULE_HEAD + "a rule named as the core\n", "two sources"),
    ]:
        base, _, tree = scratch.fresh([name])
        (tree / name).write_text(data)
        (base / "home" / ".gemini").mkdir()
        snapshot = scratch.snapshot(base / "home")
        code, text = run(base, "--apply")
        case(
            lambda: (
                scratch.refused(code, text)
                and why in text
                and "rules/" + name.split("/")[1] in text
                and scratch.snapshot(base / "home") == snapshot
            ),
            f"a tree rule {name} of {len(data)} bytes exits 2 with `{why}`, and nothing is written: "
            f"{code}, {tail(text)!r}",
        )
    # A rule with no `paths` loads always, as in Claude Code.
    base, _, tree = scratch.fresh(["rules/always.md"])
    (tree / "rules" / "always.md").write_text("---\ndescription: A rule with no paths.\n---\n\nbody\n")
    (base / "home" / ".gemini").mkdir()
    code, text = run(base, "--apply")
    installed = base / "home" / ".gemini" / "config" / "rules" / "always.md"
    case(
        lambda: (
            code == 0
            and installed.read_text()
            == '---\ntrigger: always_on\ndescription: "A rule with no paths."\n---\n\nbody\n'
        ),
        f"a rule with no paths is installed with trigger: always_on: {code}, {tail(text)!r}",
    )

    # The bounds of the size check, exactly at the cap and at the budget.
    def refused(texts: list[tuple[str, bytes]]) -> str | None:
        try:
            agy.check_sizes(texts)
        except HarnessError as e:
            return str(e)
        else:
            return None

    glob = agy.GLOB_RULE + b'globs: "**/*.py"\n---\n'
    on = b"---\ntrigger: always_on\n---\n"
    cases: list[tuple[list[tuple[str, bytes]], str | None]] = [
        ([("a", b"x" * 23999)], None),
        ([("a", b"x" * 24000)], "a: 24000 bytes"),
        ([(str(i), b"x" * 19999) for i in range(4)] + [("e", b"x" * 3)], None),
        ([(str(i), b"x" * 20000) for i in range(4)], "80000 bytes"),
        ([(str(i), on + b"x" * (20000 - len(on))) for i in range(4)], "80000 bytes"),
        ([(str(i), b"x" * 20000) for i in range(3)] + [("g", glob + b"x" * 20000)], None),
        ([("g", glob + b"x" * (24000 - len(glob)))], "g: 24000 bytes"),
        ([("a", b"x @[label](path) y")], "a holds an include"),
        ([("g", glob + b"x @[label](path) y")], "g holds an include"),
        ([("a", b"x @[label] (path) y")], None),
    ]
    got = [refused(t) for t, _ in cases]
    case(
        lambda: all(
            (g is None) if w is None else (g is not None and w in g)
            for g, (_, w) in zip(got, cases, strict=True)
        ),
        "a file of 23,999 bytes passes and one of 24,000 exits 2; a sum of 79,999 bytes passes and one of "
        "80,000 exits 2, always-on rules counted; a glob rule is not in the sum, and one of 24,000 bytes or "
        "with an include exits 2; a text with an include `@[…](…)` exits 2, and one with `@[…]` alone "
        f"passes: {got}",
    )
    src = REPO / "rules" / "python-code.md"
    rendered = agy.render_rule(src, src.read_bytes())
    case(
        lambda: rendered.startswith(agy.GLOB_RULE),
        f"render_rule gives a rule with paths the first lines that check_sizes leaves out: {rendered[:40]!r}",
    )


def skills_files() -> list[str]:
    """The files of skills/ of this repository, relative to it."""
    return [f.as_posix() for f in _install().source_files(REPO / "skills")]


def _path_list() -> _PathListModule:
    """The guard's path-list check, hooks/guard/path_list.py, as a module of the package `guard`,
    imported with the directory that holds the package first on `sys.path` for the import alone."""
    sys.path.insert(0, str(REPO / "hooks"))
    try:
        return cast("_PathListModule", importlib.import_module("guard.path_list"))
    finally:
        sys.path.remove(str(REPO / "hooks"))


def _check_entry_rule(key: str, entry: str, got: str | None) -> bool:
    """Whether a single rendered rule `got` matches the template `entry` in list `key`."""
    agy = _adapter()
    if m := re.fullmatch(r"Bash\((.*)\)", entry, re.S):
        if got is None:
            return False
        body = m.group(1)
        sample = body.replace("*", "zz")
        ok = agy.rule_matches(got, sample) and not agy.rule_matches(got, "zz" + sample)
        if p := re.fullmatch(r"([^*]*[^*\s]) \*", body):
            ok = ok and got == f"command({p.group(1)})"
        elif "*" not in body:
            ok = ok and not agy.rule_matches(got, sample + " zz")
        if got.startswith("command(regex:"):
            ok = ok and bash_rule_cases(key, body, got)
        return ok
    if m := re.fullmatch(r"(Read|Edit)\((.*)\)", entry, re.S):
        path = re.sub(r"^//+", "/", m.group(2)).removesuffix("/**")
        return got == f"{'read_file' if m.group(1) == 'Read' else 'write_file'}({path})"
    host = re.fullmatch(r"WebFetch\(domain:(.*)\)", entry)
    return host is not None and key == "allow" and got == f"read_url({host.group(1)})"


def _find_wrong_rules(bundle: _RuleBundle) -> list[tuple[str, str, object]]:
    """Compare every template permission entry against the rendered rules."""
    agy = _adapter()
    wrong: list[tuple[str, str, object]] = []
    for key in agy.LISTS:
        out = iter(bundle.rules[key])
        for entry in bundle.perms[key]:
            if (key, entry) in bundle.reasons or agy.MCP_TOOL.fullmatch(entry):
                continue
            if key == "allow" and (host_match := re.fullmatch(r"WebFetch\(domain:(.*)\)", entry)):
                host = host_match.group(1)
                expected_urls = (
                    (f"read_url({host})", f"execute_url({host})", f"download_url({host})")
                    if host.lower() in bundle.allowed_domains
                    else (f"read_url({host})", f"download_url({host})")
                )
                got_urls = tuple(next(out, None) for _ in expected_urls)
                if got_urls != expected_urls:
                    wrong.append((key, entry, got_urls))
                continue
            got = next(out, None)
            if not _check_entry_rule(key, entry, got):
                wrong.append((key, entry, got))
        rest = list(out)
        held = bundle.rules[key][: len(bundle.rules[key]) - len(rest)]
        after = [*(r for r in bundle.unsandboxed if r not in held), bundle.worktree] if key == "allow" else []
        if rest != [*{"deny": bundle.extras}.get(key, []), *bundle.kaimon[key], *after]:
            wrong.append((key, "after the template's entries", rest))
    return wrong


def rule_cases(case: _CaseFn) -> None:
    """The rules against their sources, entry by entry, with the dummy profile."""
    agy = _adapter()
    claude = _claude()
    with tempfile.TemporaryDirectory() as tmp:
        profile_path = _install_cases().scratch_profile(pathlib.Path(tmp) / "profile.toml", tmp)
        profile = profile_module.load(profile_path)
        cfg = claude.settings_template(profile, pathlib.Path(tmp) / "network.toml")
    root = pathlib.Path(profile.home) / ".gemini"
    rules, dropped = agy.render_permissions(cfg, profile, root)
    reasons = {(key, entry): reason for key, entry, reason in dropped}
    h = profile.home
    perms = _perm_lists(cfg["permissions"])
    allowed_domains = frozenset(
        d.lower() for d in _as_str_list(_as_dict(_as_dict(cfg["sandbox"])["network"])["allowedDomains"])
    )
    # `read_file({h}/.gemini/config/mcp_config.json)` is emitted from the template's Read deny and
    # deduplicated; the layer and manifest write_file denies follow the template's entries.
    extras = [
        f"write_file({h}/.gemini/config/hooks.json)",
        f"write_file({h}/.gemini/config/hooks)",
        f"write_file({h}/.gemini/config/guard-paths.json)",
        f"write_file({h}/.gemini/antigravity-cli/settings.json)",
        f"write_file({h}/.gemini/config/mcp_config.json)",
        f"write_file({h}/.gemini/config/config.json)",
        f"write_file({h}/.gemini/config/harness-grants.json)",
    ]
    # Each harness-managed MCP tool of the template as `mcp(<server>/<tool>)`.
    kaimon = {
        key: [
            f"mcp({m.group(1)}/{m.group(2)})"
            for e in perms[key]
            if (m := agy.MCP_TOOL.fullmatch(e)) is not None
        ]
        for key in agy.LISTS
    }
    # The first word of each command that Claude Code runs outside its sandbox, once each, in the
    # template's order, as a `command(<word>)` rule.
    excluded = _as_str_list(_as_dict(cfg["sandbox"])["excludedCommands"])
    unsandboxed: list[str] = []
    for e in excluded:
        if f"command({e.split()[0]})" not in unsandboxed:
            unsandboxed.append(f"command({e.split()[0]})")
    worktree = agy.worktree_rule(h)
    bundle = _RuleBundle(
        profile=profile,
        root=root,
        perms=perms,
        allowed_domains=allowed_domains,
        rules=rules,
        dropped=dropped,
        reasons=reasons,
        kaimon=kaimon,
        unsandboxed=unsandboxed,
        extras=extras,
        worktree=worktree,
    )
    wrong = _find_wrong_rules(bundle)
    case(
        lambda: not wrong and rules["allow"] and rules["ask"] and rules["deny"],
        "each Bash, Read and Edit entry and each allow/fetch host renders in order (allow hosts get "
        "read_url/execute_url/download_url, fetch hosts get read_url/download_url only); after them, "
        "the files of the layer, mcp_config.json, config.json and harness-grants.json are write_file "
        "denies, then each Kaimon tool, excludedCommands and the worktree hook rule: "
        f"{wrong[:5]}",
    )
    allow_set = set(rules["allow"])
    case(
        lambda: (
            {"read_url(arxiv.org)", "execute_url(arxiv.org)", "download_url(arxiv.org)"} <= allow_set
            and {"read_url(acm.org)", "execute_url(acm.org)", "download_url(acm.org)"} <= allow_set
            and {"read_url(hal.science)", "download_url(hal.science)"} <= allow_set
            and "execute_url(hal.science)" not in allow_set
            and rules["deny"].count(f"read_file({h}/.gemini/config/mcp_config.json)") == 1
        ),
        "allow hosts emit read_url/execute_url/download_url, fetch hosts emit read_url/download_url "
        "without execute_url, and mcp_config.json read_file deny is not duplicated",
    )
    explicit_rules, _ = agy.render_permissions(
        cfg,
        profile,
        root,
        network_lists={
            "allow": ["arxiv.org", "blocked.example"],
            "fetch": ["hal.science"],
            "deny": ["blocked.example"],
        },
    )
    case(
        lambda: (
            {"read_url(arxiv.org)", "execute_url(arxiv.org)", "download_url(arxiv.org)"}
            <= set(explicit_rules["allow"])
            and {"read_url(hal.science)", "download_url(hal.science)"} <= set(explicit_rules["allow"])
            and "execute_url(hal.science)" not in explicit_rules["allow"]
            and not any("blocked.example" in r for r in explicit_rules["allow"])
        ),
        "render_permissions honours explicit network_lists for allow, fetch and deny filtering",
    )
    _worktree_rule_cases(case, h)
    _rule_coverage_cases(case, bundle)
    _rule_edge_cases(case, bundle)
    _managed_grants_unit_cases(case, profile, root)


def _worktree_rule_cases(case: _CaseFn, h: str) -> None:
    """`worktree_rule` matching, escaping, and Python interpreter resolution cases."""
    agy = _adapter()
    python = f"{h}/.local/share/research-harness/python/bin/python"
    saved_env_python = os.environ.pop("RESEARCH_HARNESS_PYTHON", None)
    try:
        default_worktree = agy.worktree_rule(h)
        os.environ["RESEARCH_HARNESS_PYTHON"] = "/opt/custom-py"
        custom_worktree = agy.worktree_rule("/Users/me")
        os.environ["RESEARCH_HARNESS_PYTHON"] = "/opt/py+1.0"
        special_worktree = agy.worktree_rule("/Users/me")
    finally:
        if saved_env_python is not None:
            os.environ["RESEARCH_HARNESS_PYTHON"] = saved_env_python
        else:
            os.environ.pop("RESEARCH_HARNESS_PYTHON", None)
    explicit_worktree = agy.worktree_rule("/Users/me", python="/opt/alt/bin/python")
    line = f"HOME={h} PATH={agy.WORKTREE_PATH} {python} -E -s {h}/.claude/hooks/worktree.py"
    matched = [
        agy.rule_matches(default_worktree, command)
        for command in (
            f"/usr/bin/env -i {line} add topic/part-a",
            f"/usr/bin/env -i -C {h}/Research/Packages/Repo {line} add topic",
            f"/usr/bin/env -i {line} remove {h}/Research/.worktrees/Repo-topic",
            f"/usr/bin/env -i {line} add topic; true",
            f"/usr/bin/env -i {line} add topic other",
            f"/usr/bin/env -i {line} add $X",
            f"/usr/bin/env -i {line} prune topic",
            f"/usr/bin/env -i -C Research/Repo {line} add topic",
            f"/usr/bin/env -i -C /a -C /b {line} add topic",
            f"env -i {line} add topic",
            f"/usr/bin/env {line} add topic",
            f"/usr/bin/env -i HOME={h} PATH=/tmp:/usr/bin {python} -E -s {h}/.claude/hooks/worktree.py add x",
            f"/usr/bin/env -i {line.replace(' -E -s', '')} add topic",
            f"/usr/bin/env -i {line} add topic\nrm -rf x",
        )
    ]
    # Go's RE2, which the app runs, refuses an escaped letter, digit or space: each backslash of the
    # rule escapes a character of REGEX_SPECIAL.
    escapes = re.findall(r"\\(.)", default_worktree)
    case(
        lambda: (
            matched == [True, True, True, *[False] * 11]
            and default_worktree.startswith("command(regex:^/usr/bin/env -i ")
            and all(agy.REGEX_SPECIAL.fullmatch(c) for c in escapes)
        ),
        "the worktree hook rule matches the three lines that the guard lifts and none of eleven near "
        f"misses, and escapes only regex characters: {matched}, {sorted(set(escapes))}",
    )
    case(
        lambda: (
            "/opt/custom-py/bin/python" in custom_worktree
            and r"/opt/py\+1\.0/bin/python" in special_worktree
            and "/opt/alt/bin/python" in explicit_worktree
        ),
        "worktree_rule embeds install.python_interpreter() when RESEARCH_HARNESS_PYTHON is set, "
        "escapes regex characters in it, and honours an explicit python argument",
    )


def _rule_coverage_cases(case: _CaseFn, bundle: _RuleBundle) -> None:
    """MCP, excludedCommands, dropped-entry, and guard-paths parity assertions for `rule_cases`."""
    agy = _adapter()
    profile, root, perms = bundle.profile, bundle.root, bundle.perms
    rules, dropped, reasons = bundle.rules, bundle.dropped, bundle.reasons
    kaimon, unsandboxed = bundle.kaimon, bundle.unsandboxed
    case(
        lambda: (
            unsandboxed[:3] == ["command(gh)", "command(git)", "command(glab)"]
            and all(rules["allow"].count(r) == 1 for r in unsandboxed)
            and not [r for key in ("deny", "ask") for r in rules[key] if r in unsandboxed]
            and not [r for key in agy.LISTS for r in rules[key] if r.startswith("unsandboxed(")]
        ),
        f"each first word of the template's excludedCommands, {unsandboxed}, is one command(<word>) rule of "
        f"`allow`, and no deny, ask or unsandboxed(…) rule: {rules['allow'][-6:]}",
    )
    case(
        lambda: (
            {key: len(kaimon[key]) for key in agy.LISTS} == {"deny": 7, "ask": 5, "allow": 49}
            and {"mcp(kaimon/ping)", "mcp(kaimon/ex)", "mcp(lean-lsp/lean_goal)"} <= set(rules["allow"])
            and not [r for key in agy.LISTS for r in rules[key] if r.startswith("mcp(") and "*" in r]
        ),
        "the template's 49 MCP allows (27 Kaimon, 22 lean-lsp), 7 denies and 5 asks are rules, and no "
        "mcp rule is a wildcard: "
        f"{ {key: [r for r in rules[key] if r.startswith('mcp(')][:3] for key in agy.LISTS} }",
    )
    bash = {key: [e for e in perms[key] if e.startswith("Bash(")] for key in agy.LISTS}
    # The rules of excludedCommands that no Bash allow of the template, `Bash(<word> *)`, renders.
    added = {
        "deny": 0,
        "ask": 0,
        "allow": len([r for r in unsandboxed if f"Bash({r[len('command(') : -1]} *)" not in bash["allow"]])
        + 1,
    }
    bash_summary = {
        key: (len(bash[key]), added[key], sum(r.startswith("command(") for r in rules[key]))
        for key in agy.LISTS
    }
    case(
        lambda: (
            not [d for d in dropped if d[1].startswith("Bash(")]
            and all(
                sum(r.startswith("command(") for r in rules[key]) == len(bash[key]) + added[key]
                for key in agy.LISTS
            )
        ),
        "every Bash entry becomes a command rule, and `allow` holds the rules of excludedCommands and the "
        f"worktree hook rule besides: {bash_summary}",
    )
    recursive = [e for key, e, _ in dropped if key == "deny" and e.startswith("Read(**/")]
    lists = _as_dict_str_list(_json_obj(agy.guard_paths(profile, root), "guard-paths.json"))
    paths = lists["deny"]
    case(
        lambda: recursive and all(e[len("Read(") : -1] in paths for e in recursive),
        f"each dropped Read(**/X) deny is in the guard's path list: {recursive}",
    )
    covered = [
        (key, e)
        for key, e, _ in dropped
        if e.startswith("Edit(")
        and re.sub(r"^//+", "/", e[len("Edit(") : -1]) not in lists["edit" if key == "deny" else "ask"]
    ]
    case(
        lambda: not covered and any(e.startswith("Edit(") for _, e, _ in dropped),
        "each dropped Edit deny is in the guard's `edit` list, and each dropped Edit ask in its `ask` list: "
        f"{covered}",
    )
    others = [(key, e) for key, e, _ in dropped if not re.match(r"(Bash|Read|Edit)\(", e)]
    case(
        lambda: (
            all(not re.fullmatch(r"WebFetch\(domain:.*\)", e) or key != "allow" for key, e in others)
            and all(reasons[d] for d in reasons)
        ),
        f"every entry that is dropped has a reason, and no allow host is among them: {others[:3]}",
    )
    expected = [
        (key, e)
        for key in agy.LISTS
        for e in perms[key]
        if (m := re.fullmatch(r"(?:Read|Edit)\(/*(.*?)(?:/\*\*)?\)", e, re.S))
        and re.search(r"[*?\[]", m.group(1))
    ]
    got_drops = [(key, e) for key, e, _ in dropped if re.match(r"(Read|Edit)\(", e)]
    case(
        lambda: got_drops == expected,
        f"the dropped Read and Edit entries are exactly those whose path keeps a glob: {got_drops}",
    )
    globbed = [r for key in agy.LISTS for r in rules[key] if re.match(r"(read_file|write_file)\(.*[*?\[]", r)]
    case(lambda: not globbed, f"no read_file or write_file rule holds a glob: {globbed[:3]}")


def _rule_edge_cases(case: _CaseFn, bundle: _RuleBundle) -> None:
    """Synthetic rule rendering, `command_rule` forms, `rule_matches`, and matcher parity cases."""
    agy = _adapter()
    profile, root, h = bundle.profile, bundle.root, bundle.profile.home
    extras, worktree = bundle.extras, bundle.worktree
    small: dict[str, JsonValue] = {
        "permissions": {
            "deny": ["WebFetch(domain:x.org)", "Read(src/x)", "Edit(//a/*.py)", "Edit(//a/b/**)"],
            "allow": [
                "mcp__kaimon__ex",
                "WebFetch(domain:y.org)",
                "mcp__k__ping",
                "mcp__kaimon",
                "mcp__kaimon__*",
            ],
            "ask": ["mcp__kaimon__debug_eval"],
        }
    }
    rendered = agy.render_permissions(small, profile, root)
    no_domains_cfg: dict[str, JsonValue] = {
        "permissions": {"allow": ["WebFetch(domain:y.org)"]},
        "sandbox": {"network": {}},
    }
    no_domains_allow = agy.render_permissions(no_domains_cfg, profile, root)[0]["allow"]
    case(
        lambda: {"read_url(y.org)", "execute_url(y.org)", "download_url(y.org)"} <= set(no_domains_allow),
        f"a sandbox.network without allowedDomains treats allow WebFetch hosts as full allow grants: "
        f"{no_domains_allow}",
    )
    small_extras = [f"read_file({h}/.gemini/config/mcp_config.json)", *extras]
    case(
        lambda: (
            rendered[0]
            == {
                "deny": ["write_file(/a/b)", *small_extras, f"read_file({h}/.config/kaimon/auth-token)"],
                "ask": ["mcp(kaimon/debug_eval)"],
                "allow": [
                    "read_url(y.org)",
                    "execute_url(y.org)",
                    "download_url(y.org)",
                    "mcp(kaimon/ex)",
                    worktree,
                ],
            }
            and [e for _, e, _ in rendered[1]]
            == [
                "WebFetch(domain:x.org)",
                "Read(src/x)",
                "Edit(//a/*.py)",
                "mcp__k__ping",
                "mcp__kaimon",
                "mcp__kaimon__*",
            ]
        ),
        "a WebFetch deny, a relative path, a glob in a path, another server's MCP tool and a Kaimon entry "
        "that names no tool are dropped; an allow host emits read_url/execute_url/download_url, and a "
        f"Kaimon tool is its mcp rule after the others, in its list: {rendered}",
    )
    allows: dict[str, JsonValue] = {"allow": ["Bash(ps *)", "mcp__kaimon__ex"]}
    sandboxes: list[tuple[dict[str, JsonValue], list[str]]] = [
        ({}, []),
        ({"sandbox": {}}, []),
        ({"sandbox": {"excludedCommands": []}}, []),
        (
            {"sandbox": {"excludedCommands": ["git *", "gh", "git", "ps", "ps *", "glab x"]}},
            ["command(git)", "command(gh)", "command(glab)"],
        ),
    ]
    got = [
        agy.render_permissions({"permissions": allows, **extra}, profile, root)[0]["allow"]
        for extra, _ in sandboxes
    ]
    case(
        lambda: got == [["command(ps)", "mcp(kaimon/ex)", *after, worktree] for _, after in sandboxes],
        "with no sandbox, no excludedCommands or an empty one, `allow` gets no rule of them; else each first "
        "word once, in the order of excludedCommands, after the Kaimon rules, and none that the list holds; "
        f"the worktree hook rule is last: {got}",
    )
    examples = {
        ("deny", "Bash(sed -i* *)"): r"command(regex:^sed -i.*(?: .*)?$)",
        ("deny", "Bash(git push * -f)"): r"command(regex:^git push .* -f$)",
        ("deny", "Bash(git -C * add .)"): r"command(regex:^git -C .* add \.$)",
        ("allow", "Bash(git status)"): r"command(regex:^git status$)",
        ("allow", "Bash(git log *)"): "command(git log)",
        ("allow", "Bash(git branch * -f)"): r"command(regex:^git branch [^;&|\n`$()<>]* -f$)",
        ("deny", r"Bash(x * \.^$|?+()[]{} *)"): r"command(regex:^x .* \\\.\^\$\|\?\+\(\)\[\]\{\}(?: .*)?$)",
    }
    case(
        lambda: all(
            agy.command_rule(e[len("Bash(") : -1], allow=(key == "allow")) == want
            for (key, e), want in examples.items()
        ),
        "the decided forms: "
        f"{[(e, agy.command_rule(e[len('Bash(') : -1], allow=(key == 'allow'))) for (key, e) in examples]}",
    )
    case(
        lambda: (
            agy.rule_matches("command(git push --force)", "git push --force origin x")
            and not agy.rule_matches("command(git push --force)", "git push --force-with-lease")
            and agy.rule_matches(agy.command_rule("git push --force*"), "git push --force-with-lease")
        ),
        "a prefix rule matches whole words, and a regex rule any text in place of a *",
    )
    branch, sed = agy.command_rule("git branch * -f", allow=True), agy.command_rule("sed -i* *")
    case(
        lambda: (
            agy.rule_matches(branch, "git branch topic -f")
            and not agy.rule_matches(branch, "git branch x -f; rm -rf ~/y")
            and not agy.rule_matches(branch, "git branch $(rm -rf ~/x) -f")
            and agy.rule_matches(sed, "sed -i 's/a;b/c/' f")
            and agy.rule_matches(agy.command_rule("git -C * reset --hard *"), "git -C . reset --hard")
        ),
        "an allow regex rule stays in one segment, a deny regex rule does not, and a trailing * matches "
        "nothing too",
    )
    lists = _as_dict_str_list(_json_obj(agy.guard_paths(profile, root), "guard-paths.json"))
    # `git push  *` is a body of one literal part with a trailing ` *`, a form that no template body
    # has: each such body is a prefix body.
    matcher_cases(case, [*lists["bash_deny"], *lists["bash_ask"], "git push  *"])


def _managed_grants_unit_cases(case: _CaseFn, profile: profile_module.Profile, root: pathlib.Path) -> None:
    """Sidecar manifest (`GRANTS_MANIFEST`), pruning in `merge_grants`, preservation of user-added
    grants, malformed manifest refusals, and `guard_paths` edit-only protection."""
    agy = _adapter()
    with tempfile.TemporaryDirectory(prefix="agy-manifest-") as raw:
        tmp = pathlib.Path(raw)
        manifest = tmp / "harness-grants.json"
        case(
            lambda: (
                agy.GRANTS_MANIFEST == "config/harness-grants.json"
                and agy.read_grants_manifest(manifest) == {"allow": [], "deny": [], "ask": []}
            ),
            "missing grants manifest returns empty allow/deny/ask lists",
        )
        rules = {
            "allow": ["read_url(arxiv.org)", "execute_url(arxiv.org)", "read_url(arxiv.org)"],
            "deny": ["write_file(/x)"],
            "ask": ["command(gh pr merge)"],
        }
        manifest.write_bytes(agy.render_grants_manifest(rules))
        case(
            lambda: (
                agy.read_grants_manifest(manifest)
                == {
                    "allow": ["read_url(arxiv.org)", "execute_url(arxiv.org)"],
                    "deny": ["write_file(/x)"],
                    "ask": ["command(gh pr merge)"],
                }
            ),
            "render_grants_manifest deduplicates and round-trips through read_grants_manifest",
        )
        cfg = tmp / "config.json"
        cfg.write_text(
            json.dumps(
                {
                    "userSettings": {
                        "globalPermissionGrants": {
                            "allow": [
                                "read_url(archive.org)",
                                "execute_url(127.0.0.1:4173)",
                                "execute_url(127.0.0.1:4174)",
                                "read_url(custom.example)",
                                "read_url(arxiv.org)",
                            ],
                            "deny": ["write_file(/old)", "write_file(/user)"],
                            "ask": ["command(old)", "command(user)"],
                        }
                    }
                }
            )
            + "\n"
        )
        prev = {
            "allow": ["read_url(archive.org)", "read_url(arxiv.org)"],
            "deny": ["write_file(/old)"],
            "ask": ["command(old)"],
        }
        new_rules = {
            "allow": ["read_url(arxiv.org)", "execute_url(arxiv.org)", "download_url(arxiv.org)"],
            "deny": ["write_file(/new)"],
            "ask": ["command(new)"],
        }
        out = _as_dict(
            _as_dict(_json_obj(agy.merge_grants(cfg, new_rules, prev).decode(), "cfg")["userSettings"])[
                "globalPermissionGrants"
            ]
        )
        allow = _as_str_list(out["allow"])
        deny = _as_str_list(out["deny"])
        ask = _as_str_list(out["ask"])
        case(
            lambda: (
                "read_url(archive.org)" not in allow
                and allow
                == [
                    "execute_url(127.0.0.1:4173)",
                    "execute_url(127.0.0.1:4174)",
                    "read_url(custom.example)",
                    "read_url(arxiv.org)",
                    "execute_url(arxiv.org)",
                    "download_url(arxiv.org)",
                ]
                and deny == ["write_file(/user)", "write_file(/new)"]
                and ask == ["command(user)", "command(new)"]
            ),
            f"merge_grants prunes removed previous managed grants across allow/deny/ask and preserves all "
            f"user-added grants including local preview ports: {allow}, {deny}, {ask}",
        )
        for bad_label, payload in (
            ("empty", b""),
            ("JSON array", b"[]\n"),
            ("invalid JSON", b"{bad\n"),
            ("non-UTF-8", b"\xff\n"),
            ("duplicate key", b'{"allow": [], "allow": []}\n'),
            ("unknown key", b'{"allow": [], "extra": []}\n'),
            ("non-list allow", b'{"allow": "x"}\n'),
            ("non-string entry", b'{"allow": [1]}\n'),
        ):
            bad_path = tmp / f"bad-{bad_label.replace(' ', '-')}.json"
            bad_path.write_bytes(payload)
            try:
                agy.read_grants_manifest(bad_path)
                err: str | None = None
            except HarnessError as e:
                err = str(e)
            case(
                lambda err=err, bad_path=bad_path: err is not None and str(bad_path) in err,
                f"read_grants_manifest refuses {bad_label} with HarnessError naming the path: {err!r}",
            )
        link = tmp / "link.json"
        link.symlink_to(manifest)
        try:
            agy.read_grants_manifest(link)
            link_err: str | None = None
        except HarnessError as e:
            link_err = str(e)
        case(
            lambda: link_err is not None and str(link) in link_err,
            f"read_grants_manifest refuses a symlink: {link_err!r}",
        )
        gp = _as_dict_str_list(_json_obj(agy.guard_paths(profile, root), "guard-paths.json"))
        case(
            lambda: (
                f"{root}/config/harness-grants.json" in gp["edit"]
                and f"{root}/config/harness-grants.json" not in gp["deny"]
                and f"{root}/config/config.json" in gp["edit"]
                and f"{root}/config/config.json" not in gp["deny"]
            ),
            "guard_paths places config/config.json and config/harness-grants.json in edit only, not deny",
        )
        _managed_grants_edge_cases(case, profile, root, tmp)


def _managed_grants_edge_cases(
    case: _CaseFn,
    profile: profile_module.Profile,
    root: pathlib.Path,
    tmp: pathlib.Path,
) -> None:
    """Unhashable grant entries, non-adoption of pre-existing user grants, and denied-descendant
    URL withholding."""
    agy = _adapter()
    # Unhashable JSON entries in config.json must not crash pruning when stale is non-empty.
    unhashable_cfg = tmp / "unhashable-config.json"
    unhashable_cfg.write_text(
        json.dumps(
            {
                "userSettings": {
                    "globalPermissionGrants": {
                        "allow": [{"custom": 1}, ["nested"], "read_url(archive.org)"],
                        "deny": [{"d": 2}],
                        "ask": [["a"]],
                    }
                }
            }
        )
        + "\n"
    )
    unhashable_out = _as_dict(
        _as_dict(
            _json_obj(
                agy.merge_grants(
                    unhashable_cfg,
                    {"allow": ["read_url(arxiv.org)"], "deny": [], "ask": []},
                    {"allow": ["read_url(archive.org)"], "deny": [], "ask": []},
                ).decode(),
                "unhashable-cfg",
            )["userSettings"]
        )["globalPermissionGrants"]
    )
    case(
        lambda: (
            unhashable_out["allow"] == [{"custom": 1}, ["nested"], "read_url(arxiv.org)"]
            and unhashable_out["deny"] == [{"d": 2}]
            and unhashable_out["ask"] == [["a"]]
        ),
        f"merge_grants preserves unhashable dict/list entries while pruning stale strings: {unhashable_out}",
    )

    # Non-adoption of pre-existing user grants across overlay add/remove cycle.
    user_cfg = tmp / "user-grants-config.json"
    user_cfg.write_text(
        json.dumps(
            {
                "userSettings": {
                    "globalPermissionGrants": {
                        "allow": ["read_url(custom.example)"],
                        "deny": [],
                        "ask": [],
                    }
                }
            }
        )
        + "\n"
    )
    step1_bytes, step1_owned = agy.merge_grants_and_owned(
        user_cfg,
        {
            "allow": ["read_url(custom.example)", "read_url(arxiv.org)"],
            "deny": [],
            "ask": [],
        },
        {"allow": [], "deny": [], "ask": []},
    )
    user_cfg.write_bytes(step1_bytes)
    step2_bytes, step2_owned = agy.merge_grants_and_owned(
        user_cfg,
        {"allow": ["read_url(arxiv.org)"], "deny": [], "ask": []},
        step1_owned,
    )
    step2_grants = _as_dict(
        _as_dict(_json_obj(step2_bytes.decode(), "step2")["userSettings"])["globalPermissionGrants"]
    )
    step2_allow = _as_str_list(step2_grants["allow"])
    case(
        lambda: (
            "read_url(custom.example)" not in step1_owned["allow"]
            and step1_owned["allow"] == ["read_url(arxiv.org)"]
            and step2_owned["allow"] == ["read_url(arxiv.org)"]
            and step2_allow == ["read_url(custom.example)", "read_url(arxiv.org)"]
        ),
        f"pre-existing user grant is never adopted into harness-grants.json and survives overlay "
        f"removal: {step1_owned}, {step2_allow}",
    )

    # Withhold execute_url/download_url for hosts with denied descendants in both 3-arg and 4-arg calls,
    # and deduplicate duplicate MCP rules.
    desc_cfg: dict[str, JsonValue] = {
        "permissions": {
            "allow": [
                "WebFetch(domain:parent.example)",
                "WebFetch(domain:wild.example)",
                "WebFetch(domain:clean.example)",
                "WebFetch(domain:fetchparent.example)",
                "mcp__kaimon__ex",
                "mcp__kaimon__ex",
            ],
            "deny": [
                "WebFetch(domain:sub.parent.example)",
                "WebFetch(domain:*.wild.example)",
                "WebFetch(domain:sub.fetchparent.example)",
            ],
            "ask": [],
        },
        "sandbox": {
            "network": {
                "allowedDomains": ["parent.example", "wild.example", "clean.example"],
                "deniedDomains": [
                    "sub.parent.example",
                    "*.wild.example",
                    "sub.fetchparent.example",
                    "sub.clean.example:443",
                ],
            }
        },
    }
    r3, _ = agy.render_permissions(desc_cfg, profile, root)
    r4, _ = agy.render_permissions(
        desc_cfg,
        profile,
        root,
        network_lists={
            "allow": ["parent.example", "wild.example", "clean.example"],
            "fetch": ["fetchparent.example"],
            "deny": [
                "sub.parent.example",
                "*.wild.example",
                "sub.fetchparent.example",
                "sub.clean.example:443",
            ],
        },
    )
    case(
        lambda: (
            r3 == r4
            and "read_url(parent.example)" in r3["allow"]
            and "execute_url(parent.example)" not in r3["allow"]
            and "download_url(parent.example)" not in r3["allow"]
            and "read_url(wild.example)" in r3["allow"]
            and "execute_url(wild.example)" not in r3["allow"]
            and "download_url(wild.example)" not in r3["allow"]
            and "read_url(fetchparent.example)" in r3["allow"]
            and "download_url(fetchparent.example)" not in r3["allow"]
            and {
                "read_url(clean.example)",
                "execute_url(clean.example)",
                "download_url(clean.example)",
            }
            <= set(r3["allow"])
            and r3["allow"].count("mcp(kaimon/ex)") == 1
        ),
        f"render_permissions withholds execute_url/download_url for hosts with denied descendants "
        f"(3-arg and 4-arg parity) and deduplicates MCP rules: {r3['allow'][:10]}",
    )


def reference_matcher(body: str, word_break: str) -> Callable[[list[str]], bool]:
    """The matcher of `Bash(body)` that the cases hold the path list's against, a regular expression:
    `Bash(x *)` when the words of `x` are a run of the words, any other body when its pattern
    full-matches the words from one of them to the last, joined by `word_break`, with `*` as any
    text and a trailing ` *` as no text too. Its cost grows with the square of the number of words,
    so the cases give it short lists only."""
    if m := re.fullmatch(r"([^*]*[^*\s]) \*", body, re.S):
        x = m.group(1).split()
        return lambda w: any(w[i : i + len(x)] == x for i in range(len(w)))
    head, tail = (body[:-2], f"(?:{word_break}.*)?") if body.endswith(" *") else (body, "")
    literal = (word_break.join(map(re.escape, re.split(r"\s+", part))) for part in head.split("*"))
    pattern = re.compile(".*".join(literal) + tail, re.S)
    return lambda w: any(pattern.fullmatch(word_break.join(w[i:])) for i in range(len(w)))


def matcher_cases(case: _CaseFn, bodies: list[str]) -> None:
    """The path list's matcher of each Bash body against reference_matcher, on a fixed set of word lists
    of up to 8 words for each body: the body with each `*` filled by nothing, `x`, `zz` or one of
    the body's own literal words, with up to two words put before it and after it and at times one
    word replaced; and lists drawn from the body's literal words, each also with `zz` before or
    after it, `x`, `zz` and the empty word."""
    try:
        total, matching, differ = compare_matchers(bodies)
    except (
        OSError,
        ImportError,
        SyntaxError,
        AttributeError,
        LookupError,
        TypeError,
        ValueError,
        re.error,
    ) as e:  # a case that crashes is BAD, and the next case still runs
        case(
            lambda: False, f"the path list's matcher of each Bash deny and ask runs: {type(e).__name__}: {e}"
        )
        return
    case(
        lambda: not differ and 0 < matching < total,
        "the path list's matcher of each Bash deny and ask decides as the reference regex on each of "
        f"{total} word lists, {matching} of them matching: {differ[:3]}",
    )


def compare_matchers(bodies: list[str]) -> tuple[int, int, list[tuple[str, list[str], bool]]]:
    """(lists, lists that match, [(body, words, the reference's answer)] where the path list's matcher
    differs) of matcher_cases."""
    guard = _path_list()
    total = matching = 0
    differ: list[tuple[str, list[str], bool]] = []
    for body in bodies:
        rng = _Rng(body)
        pieces = [p for p in re.split(r"[\s*]+", body) if p]
        tokens = sorted({*pieces, *(p + "zz" for p in pieces), *("zz" + p for p in pieces), "x", "zz", ""})
        fills = ["", "x", "zz", " x ", " zz ", *(f" {p} " for p in pieces)]
        lists = [body.replace("*", "zz").split(), body.replace("*", "").split()]
        for _ in range(300):
            w = re.sub(r"\*", lambda _: rng.choice(fills), body).split()
            w = [rng.choice(tokens) for _ in range(rng.randint(0, 2))] + w
            w += [rng.choice(tokens) for _ in range(rng.randint(0, 2))]
            if rng.unit_float() < 0.3:
                w[rng.randrange(len(w))] = rng.choice(tokens)
            lists.append(w)
        lists += [[rng.choice(tokens) for _ in range(rng.randint(1, 8))] for _ in range(100)]
        new, old = guard.bash_matcher(body), reference_matcher(body, guard.WORD_BREAK)
        for w in (w for w in lists if len(w) <= 8):
            want = old(w)
            total, matching = total + 1, matching + want
            if new(w, guard.WORD_BREAK.join(w)) != want:
                differ.append((body, w, want))
    return total, matching, differ


def escaped_rule(key: str, body: str) -> str:
    """The regex rule of the Bash entry `body` in the list `key`, built from SPECIAL: each literal
    part with every character of SPECIAL escaped, the parts joined by `.*`, or in `allow` by the
    class of SEGMENT_TEXT, written out, and a trailing ` *` as an optional space and text."""
    star = r"[^;&|\n`$()<>]*" if key == "allow" else ".*"
    head, tail = (body[:-2], f"(?: {star})?") if body.endswith(" *") else (body, "")
    parts = ("".join("\\" + c if c in SPECIAL else c for c in part) for part in head.split("*"))
    return f"command(regex:^{star.join(parts)}{tail}$)"


def bash_rule_cases(key: str, body: str, rule: str) -> bool:
    """Whether the regex rule `rule` of the Bash entry `body` in the list `key` is the text that
    escaped_rule gives, and matches as the entry does: with nothing in place of a trailing ` *`,
    never with another character in place of a character of SPECIAL, and, in `allow`, never across
    a segment; in `deny` and `ask` across one."""
    agy = _adapter()
    if rule != escaped_rule(key, body):
        return False
    head = body[:-2] if body.endswith(" *") else None
    if head is not None and (
        not agy.rule_matches(rule, head.replace("*", "zz"))
        or (not head.endswith("*") and agy.rule_matches(rule, head.replace("*", "zz") + "zz"))
    ):
        return False
    for i, c in enumerate(body):
        other = (body[:i] + "Q" + body[i + 1 :]).replace("*", "zz")
        if c in SPECIAL and agy.rule_matches(rule, other):
            return False
    if "*" in body:
        crossing = body.replace("*", "zz; rm x", 1).replace("*", "zz")
        return agy.rule_matches(rule, crossing) == (key != "allow")
    return True


def merge_cases(scratch: _Scratch) -> None:
    """The merge of the CLI's settings: the three keys only, the rest kept, a backup, a missing
    file created, and exit 2 before any write on a file that is not a JSON object."""
    case, run, tail = scratch.case, scratch.run, scratch.tail
    base, _, _ = scratch.fresh()
    cli = base / "home" / ".gemini" / "antigravity-cli"
    cli.mkdir(parents=True)
    settings = cli / "settings.json"
    own: dict[str, JsonValue] = {
        "theme": "dark",
        "permissions": {"allow": ["command(ls)"]},
        "toolPermission": "always-ask",
        "nested": {"a": [1, 2]},
        "allowNonWorkspaceAccess": False,
    }
    settings.write_text(json.dumps(own, indent=4) + "\n")
    before = settings.read_bytes()
    code, text = run(base, "--apply")
    merged = _json_obj(settings.read_text(), "settings.json")
    backups = list(cli.glob("settings.json.bak-*"))
    case(
        lambda: (
            code == 0
            and list(merged) == [*own, "enableTerminalSandbox"]
            and {k: merged[k] for k in ("theme", "nested", "allowNonWorkspaceAccess")}
            == {k: own[k] for k in ("theme", "nested", "allowNonWorkspaceAccess")}
            and merged["toolPermission"] == "proceed-in-sandbox"
            and _as_dict_str_list(merged["permissions"])["allow"] != ["command(ls)"]
        ),
        f"--apply sets the three keys, keeps every other key and the order of the keys: {code}, "
        f"{list(merged)}, {tail(text)}",
    )
    case(
        lambda: len(backups) == 1 and backups[0].read_bytes() == before,
        f"--apply keeps a backup of the file it replaces, with its bytes: {backups}",
    )
    text = settings.read_text()
    case(
        lambda: text.split("\n")[1].startswith('    "theme"'),
        f"--apply keeps the file's indent of 4: {text.split(chr(10))[1]!r}",
    )

    base, _, _ = scratch.fresh()
    cli = base / "home" / ".gemini" / "antigravity-cli"
    cli.mkdir(parents=True)
    (cli / "settings.json").write_text('{"name": "\\ud800", "dash": "—"}\n', encoding="utf-8")
    code, text = run(base, "--apply")
    written = (cli / "settings.json").read_text(encoding="utf-8")
    case(
        lambda: code == 0 and '"name": "\\ud800"' in written and '"dash": "—"' in written,
        f"a lone surrogate stays an escape, and a non-ASCII character stays as it is: {code}, {tail(text)!r}",
    )

    def fifo(path: pathlib.Path) -> None:
        os.mkfifo(path)

    def link(path: pathlib.Path) -> None:
        (path.parent / "real.json").write_text("{}\n")
        path.symlink_to("real.json")

    bad_files: list[tuple[bytes | Callable[[pathlib.Path], object], str]] = [
        (b"", "is empty"),
        (b"[1, 2]\n", "holds a JSON array"),
        (b"not json\n", "holds text that is not JSON"),
        (b'"x"\n', "holds a JSON string"),
        (b"\xff\n", "holds bytes that are not UTF-8"),
        (b"[" * 100000 + b"]" * 100000, "holds a JSON array nested 100000 deep"),
        (b'{"a": ' * 100000 + b"1" + b"}" * 100000, "holds a JSON object nested 100000 deep"),
        (b'{"limit": 1e400}\n', "holds a number that JSON writes in other text"),
        (fifo, "is a FIFO"),
        (link, "is a symlink"),
        (os.mkdir, "is a directory"),
    ]
    for data, label in bad_files:
        base, _, _ = scratch.fresh()
        cli = base / "home" / ".gemini" / "antigravity-cli"
        cli.mkdir(parents=True)
        if callable(data):
            data(cli / "settings.json")
        else:
            (cli / "settings.json").write_bytes(data)
        snapshot = scratch.snapshot(base)
        code, text = run(base, "--apply")
        case(
            lambda: (
                scratch.refused(code, text)
                and str(cli / "settings.json") in text
                and scratch.snapshot(base) == snapshot
            ),
            f"a settings.json that {label} exits 2, names the file, and nothing is written: {code}, "
            f"{tail(text)!r}",
        )


def web_deny_cases(scratch: _Scratch) -> None:
    """An overlay added on reinstall takes precedence over an existing desktop URL grant."""
    base, _, _ = scratch.fresh()
    config = base / "home" / ".gemini" / "config"
    config.mkdir(parents=True)
    overlay = base / "network.toml"
    overlay.write_text('fetch = ["previously-allowed.example"]\n')
    app = config / "config.json"

    def reply(url: str) -> tuple[int, dict[str, JsonValue]]:
        result = subprocess.run(
            [sys.executable, str(config / "hooks" / "guard"), "--from", "antigravity"],
            input=json.dumps({"toolCall": {"name": "read_url_content", "args": {"Url": url}}}),
            capture_output=True,
            text=True,
            env=scratch.env(base),
            cwd=config,
            timeout=15,
            check=False,
        )
        return result.returncode, _json_obj(result.stdout, "guard response")

    def allowed() -> bool:
        user_settings = _as_dict(_json_obj(app.read_text(), "config.json")["userSettings"])
        grants = _as_dict_str_list(user_settings["globalPermissionGrants"])
        return "read_url(previously-allowed.example)" in grants["allow"]

    url = "https://previously-allowed.example/paper"
    code, output = scratch.run(base, "--apply")
    scratch.case(
        lambda: code == 0 and allowed() and reply(url) == (0, {"decision": "ask"}),
        "the first install grants the fetch host and leaves its authorization to the desktop app: "
        f"{code}, {scratch.tail(output)!r}",
    )
    overlay.write_text(
        'deny = ["PREVIOUSLY-ALLOWED.example", "*.blocked.example", "port-only.example:443"]\n'
    )
    code, output = scratch.run(base, "--apply")
    scratch.case(
        lambda: code == 0 and not allowed(),
        f"reinstall prunes the previously harness-managed desktop grant once denied: {code}, "
        f"{scratch.tail(output)!r}",
    )
    # Manually re-add a user-owned desktop grant not in harness-grants.json: reinstall preserves it,
    # and the URL guard still denies the host via web_deny.
    doc = _json_obj(app.read_text(), "config.json")
    user_settings = _as_dict(doc["userSettings"])
    grants = _as_dict(user_settings["globalPermissionGrants"])
    _as_str_list(grants["allow"]).append("read_url(previously-allowed.example)")
    app.write_text(json.dumps(doc, indent=2) + "\n")
    code, output = scratch.run(base, "--apply")
    scratch.case(
        lambda: code == 0 and allowed(),
        f"reinstall preserves a user-added desktop grant while the URL guard still denies it: {code}, "
        f"{scratch.tail(output)!r}",
    )
    for target, decision in (
        (url, "deny"),
        ("https://PREVIOUSLY-ALLOWED.example.:443/paper", "deny"),
        ("https://a.b.blocked.example/paper", "deny"),
        ("https://blocked.example/paper", "ask"),
        ("https://port-only.example/paper", "ask"),
        ("https://elsewhere.example/paper", "ask"),
    ):
        scratch.case(
            lambda: (
                (result := reply(target))[0] == 0
                and result[1]["decision"] == decision
                and (decision != "deny" or "network policy denies" in str(result[1].get("reason", "")))
            ),
            f"the installed URL guard answers {decision} for {target} after reinstall",
        )


def grants_cases(scratch: _Scratch) -> None:
    """The merge of the app's config.json: the rules added to userSettings.globalPermissionGrants
    once, every other key and every entry of the user's kept in its place, a backup, and exit 2
    before any write on a file or a key of the wrong type."""
    case, run, tail = scratch.case, scratch.run, scratch.tail
    base, _, _ = scratch.fresh()
    config = base / "home" / ".gemini" / "config"
    config.mkdir(parents=True)
    app = config / "config.json"
    own_grants: dict[str, JsonValue] = {
        "allow": ["read_file(/u/notes)", "mcp(kaimon/*)", "mcp(kaimon/ping)", "command(git)"],
        "deny": ["command(rm)"],
        "other": [1, 2],
    }
    own_user: dict[str, JsonValue] = {
        "theme": "dark",
        "globalPermissionGrants": own_grants,
        "last": {"a": [1.5]},
    }
    own: dict[str, JsonValue] = {
        "permissionGrantsV2Migrated": True,
        "remoteControlHostname": "host—1",
        "userSettings": own_user,
        "sandboxEnabledAtV2Migration": False,
    }
    app.write_text(json.dumps(own, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    before = app.read_bytes()
    code, dry = run(base)
    listed = re.findall(r"^antigravity/config/config\.json\s+(\S+)", dry, re.M)
    cfg_pos = dry.find("antigravity/config/config.json")
    man_pos = dry.find("antigravity/config/harness-grants.json")
    case(
        lambda: (
            code in (0, 1) and listed == ["REPLACE"] and app.read_bytes() == before and 0 <= cfg_pos < man_pos
        ),
        f"the dry run lists config/config.json as REPLACE before config/harness-grants.json and writes "
        f"nothing: {code}, {listed}, {cfg_pos} < {man_pos}",
    )
    code, text = run(base, "--apply")
    merged = _json_obj(app.read_text(encoding="utf-8"), "config.json") if app.is_file() else {}
    cli_settings = (base / "home" / ".gemini" / "antigravity-cli" / "settings.json").read_text()
    cli = _as_dict_str_list(_json_obj(cli_settings, "settings.json")["permissions"])
    merged_user = _as_dict(merged.get("userSettings", {}))
    grants = _as_dict(merged_user.get("globalPermissionGrants", {}))

    def added(key: str) -> list[str]:
        mine_list = _as_str_list(own_grants.get(key, []))
        out: list[str] = []
        for rule in cli[key]:
            if rule not in mine_list and rule not in out:
                out.append(rule)
        return out

    case(
        lambda: (
            code == 0
            and list(merged) == list(own)
            and {k: v for k, v in merged.items() if k != "userSettings"}
            == {k: v for k, v in own.items() if k != "userSettings"}
            and list(merged_user) == list(own_user)
            and merged_user["theme"] == "dark"
            and merged_user["last"] == {"a": [1.5]}
            and list(grants) == ["allow", "deny", "other", "ask"]
            and grants["other"] == [1, 2]
        ),
        "--apply keeps every other key of config.json, of userSettings and of globalPermissionGrants, in "
        f"its place, and adds ask after them: {code}, {list(merged)}, {list(grants)}, {tail(text)!r}",
    )
    case(
        lambda: (
            all(
                _as_str_list(grants[key]) == [*_as_str_list(own_grants.get(key, [])), *added(key)]
                for key in ("allow", "deny", "ask")
            )
            and _as_str_list(grants["allow"]).count("mcp(kaimon/ping)") == 1
            and "mcp(kaimon/ex)" in _as_str_list(grants["allow"])
            and set(cli["deny"]) <= set(_as_str_list(grants["deny"]))
            and set(cli["ask"]) <= set(_as_str_list(grants["ask"]))
        ),
        "each list keeps the user's entries first, mcp(kaimon/*) among them, then holds each rule of the "
        "CLI's permissions once: "
        f"{[_as_str_list(grants.get(k, []))[:4] for k in ('allow', 'deny', 'ask')]}",
    )
    allow_list = _as_str_list(grants.get("allow", []))
    case(
        lambda: (
            allow_list.count("command(git)") == 1
            and allow_list[3] == "command(git)"
            and {"command(gh)", "command(git)", "command(glab)"} <= set(cli["allow"])
            and all(allow_list.count(r) == 1 for r in ("command(gh)", "command(glab)", "command(ps)"))
        ),
        "the user's own command(git) stays in its place and is not added again, and command(gh), "
        f"command(glab) and command(ps) are added once: {allow_list[:4]}, "
        f"{[r for r in allow_list if r in ('command(gh)', 'command(git)', 'command(glab)')]}",
    )
    backups = list(config.glob("config.json.bak-*"))
    written = app.read_text(encoding="utf-8")
    case(
        lambda: (
            len(backups) == 1
            and backups[0].read_bytes() == before
            and written.split("\n")[1].startswith('    "permissionGrantsV2Migrated"')
            and '"host—1"' in written
        ),
        "--apply keeps a backup of the file it replaces, with its bytes, and the file's indent of 4 and "
        f"its characters: {backups}, {written.split(chr(10))[1]!r}",
    )
    after = app.read_bytes()
    code, text = run(base, "--apply")
    case(
        lambda: (
            code == 0
            and app.read_bytes() == after
            and len(list(config.glob("config.json.bak-*"))) == 1
            and re.findall(r"^antigravity/config/config\.json\s+(\S+)", text, re.M) == ["already"]
        ),
        f"a second --apply adds no rule again and makes no backup: {code}, {tail(text)!r}",
    )
    _grants_refusal_cases(scratch)


def _grants_refusal_cases(scratch: _Scratch) -> None:
    """Malformed `config.json`, K101 duplicate-key, and K102 minified cases for `grants_cases`."""
    agy = _adapter()
    case, run, tail = scratch.case, scratch.run, scratch.tail

    def fifo(path: pathlib.Path) -> None:
        os.mkfifo(path)

    def link(path: pathlib.Path) -> None:
        (path.parent / "real.json").write_text("{}\n")
        path.symlink_to("real.json")

    bad_configs: list[tuple[bytes | Callable[[pathlib.Path], object], str]] = [
        (b"", "is empty"),
        (b"[1, 2]\n", "holds a JSON array"),
        (b"not json\n", "holds text that is not JSON"),
        (b"\xff\n", "holds bytes that are not UTF-8"),
        (b'{"a": ' * 100000 + b"1" + b"}" * 100000, "holds a JSON object nested 100000 deep"),
        (b'{"limit": 1e400}\n', "holds a number that JSON writes in other text"),
        (b'{"userSettings": []}\n', "has a userSettings that is a list"),
        (
            b'{"userSettings": {"globalPermissionGrants": "x"}}\n',
            "has a globalPermissionGrants that is a string",
        ),
        (b'{"userSettings": {"globalPermissionGrants": {"allow": {}}}}\n', "has an allow that is an object"),
        (
            b'{"userSettings": {"globalPermissionGrants": {"deny": "command(rm)"}}}\n',
            "has a deny that is a string",
        ),
        (b'{"userSettings": {"globalPermissionGrants": {"ask": null}}}\n', "has an ask that is null"),
        (fifo, "is a FIFO"),
        (link, "is a symlink"),
        (os.mkdir, "is a directory"),
    ]
    for data, label in bad_configs:
        base, _, _ = scratch.fresh()
        config = base / "home" / ".gemini" / "config"
        config.mkdir(parents=True)
        if callable(data):
            data(config / "config.json")
        else:
            (config / "config.json").write_bytes(data)
        snapshot = scratch.snapshot(base)
        code, text = run(base, "--apply")
        case(
            lambda: (
                scratch.refused(code, text)
                and str(config / "config.json") in text
                and scratch.snapshot(base) == snapshot
            ),
            f"a config.json that {label} exits 2, names the file, and nothing is written: {code}, "
            f"{tail(text)!r}",
        )
    # K101: a key twice in one object is refused with the file and the key, before anything is written.
    base, _, _ = scratch.fresh()
    config = base / "home" / ".gemini" / "config"
    config.mkdir(parents=True)
    (config / "config.json").write_bytes(b'{"userSettings": {"theme": "dark", "theme": "light"}}\n')
    snapshot = scratch.snapshot(base)
    code, text = run(base, "--apply")
    case(
        lambda: (
            scratch.refused(code, text)
            and str(config / "config.json") in text
            and '"theme"' in text
            and scratch.snapshot(base) == snapshot
        ),
        "K101: a config.json with a key twice in one object exits 2, names the file and the key, and "
        f"nothing is written: {code}, {tail(text)!r}",
    )
    # K102: a minified config.json whose rule is present comes back byte for byte, and the plan finds it
    # identical.
    minified = (
        b'{"a":1,"userSettings":{"globalPermissionGrants":'
        b'{"allow":["command(git status)"],"deny":[],"ask":[]}}}'
    )
    (config / "config.json").write_bytes(minified)
    again = agy.merge_grants(
        config / "config.json", {"allow": ["command(git status)"], "deny": [], "ask": []}
    )
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        changes = _install().install_file(
            apply=False, data=again, dst=config / "config.json", label="config.json", backup=True
        )
    case(
        lambda: again == minified and changes == 0 and "already identical" in out.getvalue(),
        "K102: a minified config.json whose rule is present is merged byte for byte and planned as "
        f"identical: {again[:60]!r}, {changes}, {out.getvalue().strip()!r}",
    )


def deny_write_cases(scratch: _Scratch) -> None:
    """The `read_file` denies of the template's `sandbox.filesystem.denyWrite`: the entries below the
    research root, entry by entry, the `**` entries expanded over the clones, an entry outside the
    root silent, any other wildcard refused with a warning, the clones that the walk of the research
    root finds, and both files read back after an install, with the count line."""
    agy = _adapter()
    case = scratch.case
    settings_doc = _json_obj(agy.SETTINGS.read_text(), str(agy.SETTINGS))
    filesystem = _as_dict(_as_dict(settings_doc["sandbox"])["filesystem"])
    template = _as_str_list(filesystem["denyWrite"])
    home, root = "/h", pathlib.Path("/h/Research")
    clones_ = [pathlib.Path("/h/Research/Packages/A.jl"), pathlib.Path("/h/Research/Knowledge")]
    got = agy.deny_write(template, home, root, clones_)
    expected: list[str] = []
    for entry in template:
        if entry.startswith("~/Research/**/"):
            expected += [f"read_file({c}/{entry[len('~/Research/**/') :]})" for c in clones_]
        elif entry == "~/Research" or entry.startswith("~/Research/"):
            expected.append(f"read_file({home}{entry[1:]})")
    case(
        lambda: got[0] == expected and len(expected) >= 6 and not [r for r in got[0] if "*" in r or "~" in r],
        "each denyWrite entry of the template below the research root is a read_file deny, in the "
        f"template's order, and each `~/Research/**/X` one rule per clone: {len(got[0])} of "
        f"{len(expected)}, {[r for r in got[0] if r not in expected][:3]}, "
        f"{[r for r in expected if r not in got[0]][:3]}",
    )
    case(
        lambda: (
            {
                "read_file(/h/Research/Packages/A.jl/.git/hooks)",
                "read_file(/h/Research/Packages/A.jl/.git/config)",
                "read_file(/h/Research/Knowledge/.git/hooks)",
                "read_file(/h/Research/Knowledge/.git/config)",
            }
            <= set(got[0])
            and all(r.startswith("read_file(/h/Research/") for r in got[0])
            and [w for w in got[1] if " cover " not in w[0]] == []
        ),
        "the rules hold the .git/hooks and .git/config of each clone, none outside the research root, and "
        f"the template's entries outside it (~/.gitconfig, juliaup/julia-*) give no warning: {got}",
    )
    counted = [w for w in got[1] if " cover " in w[0]]
    case(
        lambda: len(counted) == 1 and "cover 2 repositories" in counted[0][0],
        f"one warning names the number of clones that the rules cover: {counted}",
    )

    entries = [
        "/h/Research/abs",
        "~/Research/x",
        "~/x",
        "/abs/p",
        "~",
        "~/Research/**/.git/hooks",
        "~/Research/Packages/**/.git/config",
        "~/Other/**/y",
        "~/.julia/juliaup/julia-*",
        "~/Research/**/z*",
        "~/Research/**",
        "~/Research/**/a/**/b",
        "~/*/x",
        "~/Research*/x",
        "rel/p",
        "~user/p",
        "~/Research/x",
        "~/Research/a/b?",
        "~/Research/a/[bc]",
        "~/Research",
        "/h/Researcher/y",
        "~/Res*/x",
        "~/**/q",
    ]
    clones_ = [
        pathlib.Path("/h/Research/Packages/A.jl"),
        pathlib.Path("/h/Research/Packages2/B"),
        pathlib.Path("/h/Research/Knowledge"),
    ]
    rules, warnings = agy.deny_write(entries, home, root, clones_)
    case(
        lambda: (
            rules
            == [
                "read_file(/h/Research/abs)",
                "read_file(/h/Research/x)",
                "read_file(/h/Research/Packages/A.jl/.git/hooks)",
                "read_file(/h/Research/Packages2/B/.git/hooks)",
                "read_file(/h/Research/Knowledge/.git/hooks)",
                "read_file(/h/Research/Packages/A.jl/.git/config)",
                "read_file(/h/Research)",
            ]
        ),
        "an entry below the research root stays, `~` is the home directory, an entry outside the root "
        "renders nothing, a `**` entry covers each clone at or below its prefix, a prefix is compared by "
        f"path, not by text, and a rule repeats not: {rules}",
    )
    named = [
        e
        for e in (
            "~/Research/**/z*",
            "~/Research/**",
            "~/Research/**/a/**/b",
            "~/*/x",
            "~/Research*/x",
            "rel/p",
            "~user/p",
            "~/Research/a/b?",
            "~/Research/a/[bc]",
            "~/Res*/x",
            "~/**/q",
        )
        if [w for w in warnings if e in w[0]]
    ]
    silent = [
        e
        for e in ("~/x", "/abs/p", "~/Other/", "julia-*", "/h/Researcher/y")
        if [w for w in warnings if e in w[0]]
    ]
    case(
        lambda: (
            len(named) == 11
            and len(warnings) == 12
            and silent == []
            and "cover 3 repositories" in warnings[-1][0]
        ),
        "below the research root a wildcard after or beside `**`, a trailing `**`, two `**`, `?` and "
        "`[…]`, a wildcard or a `**` whose prefix holds the root, a relative path and `~user` each give one "
        f"warning and no rule; an entry outside the root gives none, and the count is the last: {warnings}",
    )
    case(
        lambda: (
            agy.deny_write(["~/Research/x"], home, root, clones_)[1] == []
            and "cover 1 repository:" in agy.deny_write(["~/Research/**/c"], home, root, clones_[:1])[1][0][0]
            and "cover 1 repository:"
            in agy.deny_write(["~/Research/Packages/**/c"], home, root, clones_)[1][0][0]
        ),
        "with no `**` entry, no count line; the count is of the clones that a `**` entry covers, and says "
        "`1 repository` for one",
    )
    case(
        lambda: agy.deny_write(["~/Other/**/c", "~/x"], home, root, clones_) == ([], []),
        "a `**` entry outside the research root expands over no clone and adds no count line",
    )
    _deny_write_clones_and_install(scratch, template, home, root, clones_)


def _deny_write_clones_and_install(
    scratch: _Scratch,
    template: list[str],
    home: str,
    root: pathlib.Path,
    clones_: list[pathlib.Path],
) -> None:
    """Symlink resolution, `clones()` walk, and deduplication cases for `deny_write_cases`."""
    agy = _adapter()
    case = scratch.case
    # The home is a symbolic link, as /tmp is on macOS: the walk gives the clones' real paths.
    real = pathlib.Path(scratch.tmp, "deny-write-real")
    (real / "Research" / "A").mkdir(parents=True)
    link = pathlib.Path(scratch.tmp, "deny-write-link")
    link.symlink_to(real)
    case(
        lambda: (
            agy.deny_write(
                ["~/Research/**/c", "~/Research/d"],
                str(link),
                link / "Research",
                [pathlib.Path(os.path.realpath(real / "Research" / "A"))],
            )[0]
            == [f"read_file({os.path.realpath(real)}/Research/A/c)", f"read_file({link}/Research/d)"]
        ),
        "a home or research root reached through a symbolic link is compared by its real path",
    )

    tree = pathlib.Path(scratch.tmp, "deny-write-tree")
    for d in (
        "Packages/A.jl/.git",
        "Packages/plain",
        "Papers/P/.git",
        "Papers/P/inner/.git",
        "Knowledge/.git",
        "Harness/.git",
        "Experiments/W",
        ".scratch/S/.git",
        ".worktrees/T/.git",
        "Lib/node_modules/N/.git",
    ):
        (tree / d).mkdir(parents=True)
    (tree / "Experiments" / "W" / ".git").write_text("gitdir: /elsewhere\n")
    saved = os.environ.get("RESEARCH_ROOT")
    os.environ["RESEARCH_ROOT"] = str(tree)
    found: list[pathlib.Path] | Exception
    try:
        found = agy.clones()
    except (HarnessError, OSError) as e:
        # Recorded, so that the environment is restored and the case reports it.
        found = e
    finally:
        if saved is None:
            os.environ.pop("RESEARCH_ROOT", None)
        else:
            os.environ["RESEARCH_ROOT"] = saved
    t = pathlib.Path(os.path.realpath(tree))
    case(
        lambda: (
            found
            == [
                t / "Harness",
                t / "Knowledge",
                t / "Packages" / "A.jl",
                t / "Papers" / "P",
                t / "Papers" / "P" / "inner",
            ]
        ),
        "the clones are the directories below the research root with a `.git` directory, nested ones too; a "
        "worktree's `.git` file, a directory with no `.git`, .scratch, .worktrees and node_modules left out: "
        f"{found}",
    )

    case(
        lambda: (
            agy.deny_write(
                ["~/Research/x", "~/Research/y", "~/Research/**/z"],
                home,
                root,
                clones_[:1],
                ["read_file(/h/Research/x)", "read_file(/h/Research/Packages/A.jl/z)"],
            )[0]
            == ["read_file(/h/Research/y)"]
        ),
        "a rule that the deny list already holds is not added again",
    )
    _deny_write_install_cases(scratch, template)


def _deny_write_install_cases(scratch: _Scratch, template: list[str]) -> None:
    """End-to-end install assertions for `deny_write_cases`."""
    agy = _adapter()
    case, run, tail = scratch.case, scratch.run, scratch.tail
    base, _, _ = scratch.fresh()
    h = base / "home"
    research = h / "Research"
    (research / "Packages" / "A.jl" / ".git").mkdir(parents=True)
    (research / "Packages" / "W").mkdir(parents=True)
    (research / "Packages" / "W" / ".git").write_text("gitdir: /elsewhere\n")
    config = h / ".gemini" / "config"
    config.mkdir(parents=True)
    a = pathlib.Path(os.path.realpath(research / "Packages" / "A.jl"))
    mine = f"read_file({a}/.git/hooks)"
    (config / "config.json").write_text(
        json.dumps({"userSettings": {"globalPermissionGrants": {"deny": [mine]}}})
    )
    env: dict[str, str | None] = {"RESEARCH_ROOT": None}
    code, dry = run(base, extra_env=env)
    count = [w for w in dry.split("WARNING: ")[1:] if "denyWrite" in w and " cover " in w]
    case(
        lambda: code in (0, 1) and len(count) == 1 and "cover 1 repository:" in count[0],
        f"the dry run names the number of clones in one warning: {code}, {count}, {tail(dry)!r}",
    )
    code, text = run(base, "--apply", extra_env=env)
    cli_doc = _json_obj((h / ".gemini" / "antigravity-cli" / "settings.json").read_text(), "settings.json")
    cli = _as_dict_str_list(cli_doc["permissions"])["deny"]
    grants_doc = _json_obj((config / "config.json").read_text(), "config.json")
    grants = _as_dict_str_list(_as_dict(grants_doc["userSettings"])["globalPermissionGrants"])["deny"]
    ours = agy.deny_write(template, str(h), research, [a])[0]
    after = max(i for i, r in enumerate(cli) if r.startswith("mcp(")) + 1
    expected_ours = [
        f"read_file({a}/.git/hooks)",
        f"read_file({a}/.git/config)",
        f"read_file({a}/.githooks)",
        f"read_file({a}/.claude)",
        f"read_file({h}/Research/.kaimon/tools.json)",
    ]
    case(
        lambda: (
            code == 0
            and cli[after:] == ours
            and ours == expected_ours
            and not [r for r in cli if "/W/" in r]
            and len(cli) == len(set(cli))
        ),
        "--apply writes the rules into the CLI's permissions.deny after the other denies, each once, and "
        f"none for the worktree: {code}, {cli[after:]}, {[r for r in cli if cli.count(r) > 1][:2]}, "
        f"{tail(text)!r}",
    )
    case(
        lambda: (
            grants == [mine, *[r for r in cli if r != mine]]
            and grants.count(mine) == 1
            and f"read_file({a}/.git/config)" in grants
        ),
        "--apply adds each rule once to the app's deny grants, after the user's own, which is not added "
        f"again: {grants[:2]}, {grants.count(mine)}",
    )
    (research / "Knowledge" / ".git").mkdir(parents=True)
    code, dry = run(base, extra_env=env)
    count = [w for w in dry.split("WARNING: ")[1:] if "denyWrite" in w and " cover " in w]
    case(
        lambda: (
            "cover 2 repositories" in count[0]
            and re.findall(r"^antigravity/config/config\.json\s+(\S+)", dry, re.M) == ["REPLACE"]
        ),
        f"a new clone changes the count and the app's grants at the next dry run: {count}",
    )


def models_text(tiers: str | None = None, extra: str = "") -> str:
    """examples/models.toml with its [antigravity] table replaced by `tiers`, the lines of the
    table, or with none for None, then the text `extra`."""
    text = ANTIGRAVITY_TABLE.sub("", (REPO / "examples" / "models.toml").read_text())
    return text + ("" if tiers is None else "\n[antigravity]\n" + tiers) + extra


def model_cases(scratch: _Scratch) -> None:
    """The table [antigravity] of models.toml: each refusal exits 2 before any write, naming the
    table and the key; the four words; its overrides, read on their own; and the plans of OpenCode
    and oh-my-pi of a models file with the table, which are those of the same file without it."""
    agy = _adapter()
    case, run, tail = scratch.case, scratch.run, scratch.tail
    example = tomllib.loads((REPO / "examples" / "models.toml").read_text())
    case(
        lambda: example["antigravity"] == EXAMPLE_TIERS and "antigravity" not in tomllib.loads(models_text()),
        "examples/models.toml holds [antigravity] with large = inherit, medium = flash, small = flash_lite: "
        f"{example.get('antigravity')}",
    )
    tiers = 'large = "inherit"\nmedium = "flash"\nsmall = "flash_lite"\n'

    def written(name: str, text: str) -> pathlib.Path:
        path = scratch.tmp / f"models-{name}.toml"
        path.write_text(text)
        return path

    refusals = [
        ("no table [antigravity]", models_text(), ["[antigravity]"]),
        (
            "a key antigravity that is no table",
            'antigravity = "inherit"\n' + models_text(),
            ["[antigravity]"],
        ),
        (
            "a key antigravity that is a list of the tiers",
            'antigravity = ["large", "medium", "small"]\n' + models_text(),
            ["[antigravity]"],
        ),
        ("no tier small", models_text('large = "inherit"\nmedium = "flash"\n'), ["[antigravity]", "small"]),
        (
            "overrides and no tier",
            models_text("", '\n[antigravity.model_overrides]\nreader = "flash"\n'),
            ["[antigravity]", "it has no large, medium, small"],
        ),
        (
            "a model name as a tier",
            models_text(tiers.replace('"inherit"', '"gemini-4-argon"')),
            ["[antigravity]", "large", "gemini-4-argon"],
        ),
        ("a number as a tier", models_text(tiers.replace('"flash"', "1")), ["[antigravity]", "medium"]),
        ("a key that is no tier", models_text(tiers + 'effort = "high"\n'), ["[antigravity]", "effort"]),
        (
            "an override outside the four words",
            models_text(tiers, '\n[antigravity.model_overrides]\nreader = "fast"\n'),
            ["[antigravity.model_overrides]", "reader", "fast"],
        ),
        (
            "an override of no agent",
            models_text(tiers, '\n[antigravity.model_overrides]\nnosuch = "flash"\n'),
            ["[antigravity.model_overrides]", "nosuch"],
        ),
        (
            "overrides that are no table",
            models_text(tiers + 'model_overrides = "flash"\n'),
            ["[antigravity.model_overrides]"],
        ),
    ]
    for i, (label, text, words) in enumerate(refusals):
        base, _, _ = scratch.fresh()
        (base / "home" / ".gemini").mkdir()
        snapshot = scratch.snapshot(base)
        code, out = run(base, "--apply", models=written(f"refused-{i}", text))
        case(
            lambda: (
                scratch.refused(code, out)
                and all(w in out for w in words)
                and scratch.snapshot(base) == snapshot
            ),
            f"with ~/.gemini/, {label} exits 2 before any write and names {words}: {code}, {tail(out)!r}",
        )
    base, _, _ = scratch.fresh()
    code, out = run(base, models=written("no-table", models_text()))
    case(
        lambda: code in (0, 1) and "[antigravity]" not in out,
        f"with no ~/.gemini/, a models file with no [antigravity] installs the other layers: {code}, "
        f"{tail(out)!r}",
    )

    words_path = written(
        "words",
        models_text(
            'large = "pro"\nmedium = "flash_lite"\nsmall = "inherit"\n',
            '\n[antigravity.model_overrides]\njulia-builder = "flash"\n',
        ),
    )
    loaded: tuple[dict[str, str], dict[str, str]] | str
    try:
        loaded = agy.load_models(words_path, REPO / "agents")
    except HarnessError as e:
        loaded = str(e)
    case(
        lambda: (
            loaded
            == ({"large": "pro", "medium": "flash_lite", "small": "inherit"}, {"julia-builder": "flash"})
        ),
        f"each of the four words is a tier, and an override names an agent of agents/: {loaded}",
    )
    case(
        lambda: all(
            profile_module.model_tables(words_path, f).model_overrides
            == {"builder": "provider-b/medium-model"}
            for f in profile_module.SHARING
        ),
        "the overrides of [antigravity.model_overrides] are not merged with the shared [model_overrides]",
    )
    base, _, _ = scratch.fresh()
    (base / "home" / ".gemini").mkdir()
    code, out = run(base, "--apply", models=words_path)
    agents = base / "home" / ".gemini" / "config" / "agents"
    installed_models = {
        n: rendered_head((agents / f"{n}.md").read_bytes())["model"]
        if (agents / f"{n}.md").is_file()
        else None
        for n in ("julia-builder", "julia-critic", "changelog-scribe", "reader")
    }
    case(
        lambda: (
            code == 0
            and installed_models
            == {
                "julia-builder": "flash",
                "julia-critic": "pro",
                "changelog-scribe": "flash_lite",
                "reader": "inherit",
            }
        ),
        f"--apply installs each agent on the word of its tier, its override over it: {code}, "
        f"{installed_models}, {tail(out)!r}",
    )

    # The OpenCode and oh-my-pi layers that an install writes with the table and without it.
    def tree(root_dir: pathlib.Path, top: str) -> _Snapshot:
        return {
            p[len(str(root_dir)) :]: (
                m,
                d.replace(str(root_dir).encode(), b"BASE") if isinstance(d, bytes) else d,
            )
            for p, (m, d) in scratch.snapshot(root_dir / top).items()
        }

    installed: list[tuple[int | None, dict[str, _Snapshot]]] = []
    for name, text in [("with", models_text(tiers)), ("without", models_text())]:
        base, _, _ = scratch.fresh()
        code, out = run(base, "--apply", models=written(f"plans-{name}", text))
        installed.append((code, {top: tree(base, top) for top in ("opencode", "omp")}))
    case(
        lambda: (
            installed[0][0] == installed[1][0] == 0
            and installed[0][1] == installed[1][1]
            and all(installed[0][1].values())
        ),
        "the OpenCode and oh-my-pi layers of a models file with [antigravity] are those of the same file "
        f"without it: {[c for c, _ in installed]}, "
        f"{[{k: len(v) for k, v in t.items()} for _, t in installed]}",
    )
    # Non-Claude setup profiles succeed without a [claude] table in models.toml.
    no_claude_text = re.sub(
        r"(?ms)^\[claude\]\n.*?(?=^\[|\Z)", "", (REPO / "examples" / "models.toml").read_text()
    )
    no_claude_models = written("no-claude", no_claude_text)
    for only in ("antigravity", "opencode"):
        base_dir, _, _ = scratch.fresh()
        (base_dir / "home" / ".gemini").mkdir()
        profile_path = base_dir / "profile.toml"
        text = profile_path.read_text()
        head = text[: text.index("\n[setup]\n")] + "\n"
        profile_path.write_text(head + f'[setup]\nfrontends = ["{only}"]\ncomponents = []\n')
        status, output = run(base_dir, "--apply", models=no_claude_models)
        case(
            lambda status=status: status == 0,
            f"a non-Claude [setup] choosing {only} installs without a [claude] table in models.toml: "
            f"{status}, {tail(output)!r}",
        )


def rendered_head(data: bytes) -> dict[str, JsonValue]:
    """{key: value} of the frontmatter of the rendered agent `data`, each value read as JSON."""
    lines = data.decode().split("\n---\n", 1)[0].split("\n")[1:]
    return {k: jsonio.loads(v, where=k, top=object) for k, v in (line.split(": ", 1) for line in lines)}


def _attempt[T](f: Callable[[], T]) -> T | HarnessError:
    try:
        return f()
    except HarnessError as e:
        return e


def agent_cases(scratch: _Scratch) -> None:
    """The rendered agents: four against their fixtures, every agent's frontmatter, the tool names,
    the overrides, an agent with no `tools:`, and the "Under Antigravity" section of each
    mechanism."""
    agy = _adapter()
    case = scratch.case
    want_tools = {
        "read": ["view_file", "list_dir"],
        "edit": ["replace_file_content"],
        "write": ["write_to_file"],
        "grep": ["grep_search"],
        "glob": ["find_by_name"],
        "shell": ["run_command"],
        "agent": ["invoke_subagent"],
        "web_search": ["search_web"],
        "web_fetch": ["read_url_content"],
    }
    case(
        lambda: {k: list(v) for k, v in agy.TOOLS.items()} == want_tools,
        f"TOOLS maps each neutral tool to the names of a subagent's default family: {agy.TOOLS}",
    )

    for name in ("julia-builder", "julia-critic", "reader", "changelog-scribe"):
        src = REPO / "agents" / f"{name}.md"
        got = _attempt(lambda: agy.render_agent(src, EXAMPLE_TIERS, {}))
        body = agy.relocate(_frontmatter().parse_file(src).body.lstrip("\n").encode(), "~/.gemini/config")
        want = (FIXTURES / f"{name}.md").read_bytes() + body
        case(
            lambda: got == want,
            f"agents/{name}.md renders as fixtures/{name}.md, then its body: "
            f"{got[: len(want) - len(body)].decode() if isinstance(got, bytes) else got!r}",
        )

    # No agent of agents/ names the small tier, so a scratch agent carries it.
    with tempfile.TemporaryDirectory() as tmp:
        small = pathlib.Path(tmp) / "agent-small.md"
        small.write_text('---\nname: agent-small\ndescription: "d"\nmodel: small\n---\nbody\n')
        small_model = _attempt(lambda: rendered_head(agy.render_agent(small, EXAMPLE_TIERS, {}))["model"])
    case(
        lambda: small_model == "flash_lite",
        f"an agent of the small tier renders on its word, flash_lite: {small_model!r}",
    )

    heads: dict[str, dict[str, JsonValue]] = {}
    wrong: list[tuple[str, dict[str, JsonValue]]] = []
    for src in sorted((REPO / "agents").glob("*.md")):
        meta = _frontmatter().parse_file(src).meta
        head = rendered_head(agy.render_agent(src, EXAMPLE_TIERS, {}))
        heads[src.stem] = head
        meta_tools = _as_str_list(meta["tools"])
        kaimon = any(t.startswith(frontmatter.MCP) for t in meta_tools)
        tools = list(dict.fromkeys(n for t in meta_tools if t in want_tools for n in want_tools[t]))
        model_tier = meta.get("model", "")
        want_model = EXAMPLE_TIERS.get(model_tier, "inherit") if isinstance(model_tier, str) else "inherit"
        if (
            list(head) != ["name", "description", "model", "tools", "subagent", *["inheritMcp"] * kaimon]
            or head["name"] != src.stem
            or head["description"] != meta["description"]
            or head["model"] != want_model
            or head["tools"] != tools
            or head["subagent"] is not True
            or head.get("inheritMcp", True) is not True
        ):
            wrong.append((src.stem, head))
    case(
        lambda: heads and not wrong,
        "each agent of agents/ renders name, description, its tier's model or inherit, its tools by TOOLS, "
        f"subagent: true, and inheritMcp: true with a Kaimon tool; no effort, no isolation: {wrong[:2]}",
    )
    names = {n for h in heads.values() for n in _as_str_list(h["tools"])}
    case(
        lambda: (
            names <= ROUND5 | {"invoke_subagent"}
            and "call_mcp_tool" not in names
            and all("tools" in h for h in heads.values())
        ),
        "every rendered tool name is one of round 5 or invoke_subagent, none is call_mcp_tool, and every "
        f"agent has a tools key: {sorted(names - ROUND5)}",
    )
    builder = REPO / "agents" / "julia-builder.md"
    reader = REPO / "agents" / "reader.md"
    override_models = [
        rendered_head(agy.render_agent(builder, EXAMPLE_TIERS, {"julia-builder": "flash"}))["model"],
        rendered_head(agy.render_agent(reader, EXAMPLE_TIERS, {"reader": "pro"}))["model"],
        rendered_head(agy.render_agent(builder, {**EXAMPLE_TIERS, "large": "pro"}, {}))["model"],
    ]
    case(
        lambda: override_models == ["flash", "pro", "pro"],
        "an override replaces the tier of an agent, with a `model:` or without one, and the tier follows "
        f"the table: {override_models}",
    )
    _agent_mechanism_cases(scratch, builder)


def _agent_mechanism_cases(scratch: _Scratch, builder: pathlib.Path) -> None:
    """Edge agents, tool validation, Under Antigravity sections, and delta checks for `agent_cases`."""
    agy = _adapter()
    case = scratch.case
    agents = scratch.tmp / "g3-agents"
    agents.mkdir()

    def agent(name: str, head: str = "", body: str = "Do the work.\n") -> pathlib.Path:
        path = agents / f"{name}.md"
        path.write_text(f"---\nname: {name}\ndescription: An agent of the cases.\n{head}---\n\n{body}")
        return path

    bare = _attempt(lambda: agy.render_agent(agent("bare"), EXAMPLE_TIERS, {}))
    case(
        lambda: (
            isinstance(bare, bytes)
            and rendered_head(bare)["tools"] == []
            and b"Under Antigravity" not in bare
        ),
        f"an agent with no tools: renders tools: [], and with no mechanism no section: {bare!r}",
    )
    twice = _attempt(
        lambda: agy.render_agent(agent("twice", "tools:\n  - read\n  - read\n"), EXAMPLE_TIERS, {})
    )
    case(
        lambda: isinstance(twice, bytes) and rendered_head(twice)["tools"] == ["view_file", "list_dir"],
        f"a tool listed twice renders its names once: {twice!r}",
    )
    saved = agy.TOOLS.pop("web_fetch")
    try:
        missing = _attempt(
            lambda: agy.render_agent(agent("fetch", "tools:\n  - web_fetch\n"), EXAMPLE_TIERS, {})
        )
    finally:
        agy.TOOLS["web_fetch"] = saved
    renamed = agents / "renamed.md"
    renamed.write_text("---\nname: other\ndescription: An agent of the cases.\n---\n\nDo the work.\n")
    blank = agents / "blank.md"
    blank.write_text("---\nname: blank\n---\n\nDo the work.\n")
    refused = [_attempt(lambda: agy.render_agent(p, EXAMPLE_TIERS, {})) for p in (renamed, blank)]
    case(
        lambda: (
            all(isinstance(e, HarnessError) for e in refused)
            and "'other'" in str(refused[0])
            and "description" in str(refused[1])
        ),
        f"an agent whose name: is not its file name, and one with no description, exit 2: {refused}",
    )
    unknown = _attempt(lambda: agy.render_agent(agent("odd", "tools:\n  - telepathy\n"), EXAMPLE_TIERS, {}))
    case(
        lambda: (
            isinstance(missing, HarnessError)
            and "web_fetch" in str(missing)
            and "fetch.md" in str(missing)
            and isinstance(unknown, HarnessError)
            and "telepathy" in str(unknown)
        ),
        "a neutral tool outside TOOLS exits 2, naming the tool and the file, and so does a tool outside the "
        f"neutral ones: {missing!r}, {unknown!r}",
    )

    text = agy.UNDER.read_text()
    rules = frontends.sections(text)
    mechanisms = {
        "skills": ("skills:\n  - build-part\n", "Do the work.\n"),
        "worktree": ("isolation: worktree\n", "Do the work.\n"),
        "agent": ("tools:\n  - agent\n", "Do the work.\n"),
        "background": ("", "Never set `run_in_background`.\n"),
        "mcp": ("tools:\n  - mcp/kaimon/ping\n", "Do the work.\n"),
        "pr": ("", "Then open the pull request.\n"),
        "git": ("tools:\n  - shell\n", "Do the work.\n"),
    }
    parts: dict[str, list[str] | HarnessError] = {}
    for key, (front, prose) in mechanisms.items():
        data = _attempt(lambda: agy.render_agent(agent(f"uses-{key}", front, prose), EXAMPLE_TIERS, {}))
        parts[key] = (
            data.decode().split("## Under Antigravity\n\n", 1)[-1].split("\n\n")
            if isinstance(data, bytes)
            else data
        )
    filled = {k: rules.get(k, "").replace("{skills}", "`build-part` skill") for k in mechanisms}
    case(
        lambda: all(
            isinstance(part := parts[k], list) and part[:2] == [rules["intro"], "- " + filled[k]]
            for k in mechanisms
        ),
        "an agent that uses one mechanism gets the intro and that mechanism's rule of UNDER-ANTIGRAVITY.md: "
        f"{ {k: v if isinstance(v, HarnessError) else v[:2] for k, v in parts.items()} }",
    )
    combined = _attempt(lambda: agy.render_agent(builder, EXAMPLE_TIERS, {}))
    order = [
        k
        for k in mechanisms
        if isinstance(combined, bytes) and "- " + rules[k].split("{")[0][:40] in combined.decode()
    ]
    case(
        lambda: order == list(mechanisms),
        f"julia-builder, which uses each mechanism, gets each rule: {order}",
    )
    gone = [
        (
            k,
            _attempt(
                lambda: agy.under_antigravity(
                    {"tools": ["shell"]} if k == "git" else {},
                    "Then open the pull request.\n",
                    text.replace(f"## {k}\n", "## nothing\n"),
                )
            ),
        )
        for k in ("pr", "git", "intro")
    ]
    case(
        lambda: all(
            isinstance(e, HarnessError) and "UNDER-ANTIGRAVITY.md" in str(e) and f"## {k}" in str(e)
            for k, e in gone
        ),
        f"a section of UNDER-ANTIGRAVITY.md that an agent needs and that is missing exits 2, naming it: "
        f"{gone}",
    )
    with_shell = _attempt(
        lambda: agy.render_agent(agent("has-shell", "tools:\n  - shell\n"), EXAMPLE_TIERS, {})
    )
    without_shell = _attempt(
        lambda: agy.render_agent(agent("no-shell", "tools:\n  - read\n"), EXAMPLE_TIERS, {})
    )
    has_git = (
        isinstance(with_shell, bytes) and "git" in rules and ("- " + rules["git"]).encode() in with_shell
    )
    no_section = isinstance(without_shell, bytes) and b"Under Antigravity" not in without_shell
    case(
        lambda: has_git and no_section,
        "an agent with the shell tool gets the `git` section and one without it does not: "
        f"with_shell={has_git}, without_shell={no_section}",
    )
    worker = _attempt(lambda: agy.render_agent(REPO / "agents" / "worker.md", EXAMPLE_TIERS, {}))
    case(
        lambda: isinstance(worker, bytes) and ("- " + rules["pr"]).encode() in worker,
        "worker, whose body names opening a pull request, gets the rule of `pr`: "
        f"{worker[:300] if isinstance(worker, bytes) else worker!r}",
    )
    body_hits = {
        body: [k for k in mechanisms if "- " + filled[k] in agy.under_antigravity({}, body)]
        for body in (
            "Open a pull request when the prompt says so.\n",
            'Spawn it with `isolation: "worktree"`.\n',
            "Spawn it with isolation: worktree.\n",
            "This agent needs no isolation of any kind.\n",
            "It reads the pull request.\n",
        )
    }
    case(
        lambda: list(body_hits.values()) == [["pr"], ["worktree"], ["worktree"], [], []],
        "a body that says to open a pull request gets the rule of `pr`, one that names `isolation: "
        "worktree`, quoted or not, the rule of `worktree`, and the bare word isolation or a pull request "
        f"that is not opened gets no rule: {body_hits}",
    )

    delta = agy.DELTA.read_text()
    case(
        lambda: (
            "two critics" in delta
            and "build-part" in delta
            and "session model" in delta
            and all(w in delta for w in ("`inherit`", "`flash`", "`flash_lite`", "[antigravity]"))
        ),
        "ANTIGRAVITY-DELTA.md states that round 1 of build-part runs two critics on the session model, and "
        "the agents' tiers",
    )


def council_cases(scratch: _Scratch) -> None:
    """A council of [councils] or of a frontend's [<frontend>.councils] gives one warning for each
    agent it names, and no seat file."""
    case, run, tail = scratch.case, scratch.run, scratch.tail
    path = scratch.tmp / "models-councils.toml"
    path.write_text(
        models_text(
            'large = "inherit"\nmedium = "flash"\nsmall = "flash_lite"\n',
            "\n[opencode.councils]\n"
            'julia-critic = [{ name = "critic-x", model = "provider-c/other-model" }]\n'
            'reader = [{ name = "reader-b", model = "provider-c/other-model" }]\n',
        )
    )
    base, _, _ = scratch.fresh()
    (base / "home" / ".gemini").mkdir()
    code, text = run(base, models=path)
    warned = [w for w in text.split("WARNING: ")[1:] if "council" in w and "Antigravity" in w]
    listed = re.findall(r"^antigravity/config/agents/(\S+)\s", text, re.M)
    case(
        lambda: (
            code in (0, 1)
            and len(warned) == 3
            and sum("julia-critic" in w for w in warned) == 1
            and sum("python-critic" in w for w in warned) == 1
            and sum("reader" in w for w in warned) == 1
            and not {
                "critic-b.md",
                "critic-c.md",
                "critic-x.md",
                "python-critic-b.md",
                "python-critic-c.md",
                "reader-b.md",
            }
            & set(listed)
            and {"julia-critic.md", "python-critic.md"} <= set(listed)
        ),
        "julia-critic, in [councils] and [opencode.councils], python-critic, in [councils], and reader, in "
        f"[opencode.councils], give one warning each, and no seat file is listed: {code}, {warned}, "
        f"{tail(text)!r}",
    )


def _kaimon_entry(value: str) -> dict[str, JsonValue]:
    return {
        "mcpServers": {
            "kaimon": {"url": "http://127.0.0.1:2828/", "headers": {"Authorization": f"Bearer {value}"}}
        }
    }


def _kaimon_fresh(
    scratch: _Scratch, auth_content: str | None = _FAKE_AUTH
) -> tuple[pathlib.Path, pathlib.Path]:
    base, _, _ = scratch.fresh()
    token_path = base / "home" / ".config" / "kaimon" / "auth-token"
    token_path.parent.mkdir(parents=True)
    if auth_content is not None:
        token_path.write_text(auth_content)
    config = base / "home" / ".gemini" / "config" / "mcp_config.json"
    config.parent.mkdir(parents=True)
    return base, config


def kaimon_cases(scratch: _Scratch) -> None:
    """mcp_config.json: the Kaimon entry with the token of the token file, mode 600, the token never
    in the output; no entry and one warning with no token; and the permission allow of Kaimon."""
    case, run, tail = scratch.case, scratch.run, scratch.tail
    line = re.compile(r"^antigravity/config/mcp_config\.json\s+(\S+)", re.M)
    base, _, _ = scratch.fresh()
    home = base / "home"
    (home / ".gemini").mkdir()
    token = home / ".config" / "kaimon" / "auth-token"
    token.parent.mkdir(parents=True)
    fsutil.write_private(token, _FAKE_AUTH.encode())
    code, dry = run(base)
    case(
        lambda: line.findall(dry) == ["INSTALL"] and "fake-token-of-the-cases" not in dry,
        f"with a token file, the dry run lists mcp_config.json and never prints the token: "
        f"{line.findall(dry)}",
    )
    config = home / ".gemini" / "config" / "mcp_config.json"
    code, out = run(base, "--apply")
    got_obj = _json_obj(config.read_text(), "mcp_config.json") if config.is_file() else None
    case(
        lambda: (
            code == 0
            and got_obj == _kaimon_entry("fake-token-of-the-cases")
            and scratch.mode(config) == 0o600
            and "fake-token-of-the-cases" not in out
        ),
        f"--apply writes the Kaimon entry with the token of the file, mode 600: {code}, {got_obj}, "
        f"{tail(out)!r}",
    )
    token.write_text("another-token\n")
    code, out = run(base, "--apply")
    got_obj = _json_obj(config.read_text(), "mcp_config.json") if config.is_file() else None
    case(
        lambda: (
            code == 0
            and got_obj == _kaimon_entry("another-token")
            and scratch.mode(config) == 0o600
            and not list(config.parent.glob("mcp_config.json.bak-*"))
        ),
        f"a new token in the file is the token of the entry, and no backup holds the old one: {code}, "
        f"{got_obj}",
    )
    _kaimon_merge_cases(scratch)
    _kaimon_refusal_cases(scratch, line)


def _kaimon_merge_cases(scratch: _Scratch) -> None:
    """User-file merge, empty-file, duplicate-key, and number-preservation cases for `kaimon_cases`."""
    case, run, tail = scratch.case, scratch.run, scratch.tail
    # A file of the user's is merged: every other server and key stays, in its place, with its indent.
    base, config = _kaimon_fresh(scratch)
    config.write_text(
        json.dumps({"mcpServers": {"other": {"command": "x", "args": []}}, "extra": 1}, indent=4) + "\n"
    )
    code, out = run(base, "--apply")
    text = config.read_text()
    got_obj = _json_obj(text, "mcp_config.json")
    kaimon_block = _as_dict(_kaimon_entry("fake-token-of-the-cases")["mcpServers"])["kaimon"]
    case(
        lambda: (
            code == 0
            and got_obj
            == {
                "mcpServers": {
                    "other": {"command": "x", "args": []},
                    "kaimon": kaimon_block,
                },
                "extra": 1,
            }
            and list(got_obj) == ["mcpServers", "extra"]
            and list(_as_dict(got_obj["mcpServers"])) == ["other", "kaimon"]
            and text.split("\n")[1].startswith('    "mcpServers"')
            and scratch.mode(config) == 0o600
        ),
        "--apply adds kaimon to the user's mcpServers and keeps every other server and key, in place, with "
        f"the file's indent, mode 600: {code}, {got_obj}",
    )
    base, config = _kaimon_fresh(scratch, "new-token\n")
    other: dict[str, JsonValue] = {"command": "y", "args": ["z"], "env": {"K": "v"}}
    old_block = _as_dict(_kaimon_entry("old-token")["mcpServers"])["kaimon"]
    new_block = _as_dict(_kaimon_entry("new-token")["mcpServers"])["kaimon"]
    config.write_text(json.dumps({"mcpServers": {"kaimon": old_block, "other": other}}, indent=2) + "\n")
    code, out = run(base, "--apply")
    got_obj = _json_obj(config.read_text(), "mcp_config.json")
    case(
        lambda: (
            code == 0
            and got_obj["mcpServers"] == {"kaimon": new_block, "other": other}
            and not list(config.parent.glob("mcp_config.json.bak-*"))
            and "old-token" not in out
        ),
        f"--apply replaces a stale Kaimon token, keeps the other server, and makes no backup: {code}, "
        f"{got_obj}",
    )
    for label, data in [("is empty", b""), ("holds a newline only", b"\n")]:
        base, config = _kaimon_fresh(scratch)
        config.write_bytes(data)
        code, out = run(base, "--apply")
        got_text = config.read_text()
        case(
            lambda: (
                code == 0
                and _json_obj(got_text, "mcp_config.json") == _kaimon_entry("fake-token-of-the-cases")
                and scratch.mode(config) == 0o600
            ),
            f"a mcp_config.json that {label} becomes Kaimon alone: {code}, {got_text!r}, {tail(out)!r}",
        )
    base, config = _kaimon_fresh(scratch)
    overflow = '{"mcpServers": {"kaimon": {"timeout": 1e400}, "other": {"timeout": 1.5}}}\n'
    config.write_text(overflow)
    code, out = run(base, "--apply")
    got_text = config.read_text()
    case(
        lambda: scratch.refused(code, out) and "1e400" in out and got_text == overflow,
        f"a number that overflows to infinity, in the Kaimon entry too, exits 2 and names it: {code}, "
        f"{tail(out)!r}",
    )
    base, config = _kaimon_fresh(scratch)
    config.write_text('{"extra": {"u": 1}}\n')
    code, out = run(base, "--apply")
    got_text = config.read_text()
    case(
        lambda: (
            code == 0
            and _json_obj(got_text, "mcp_config.json")
            == {"extra": {"u": 1}, "mcpServers": {"kaimon": kaimon_block}}
        ),
        f"a file with no mcpServers gains it, with Kaimon alone: {code}, {got_text!r}, {tail(out)!r}",
    )
    # A key twice, inside the Kaimon entry that the merge replaces too, and an entry twice, are refused
    # with exit 2: `jsonio` reads no object that holds a key twice, and the error names the key, not a value.
    for label, text in [
        (
            "a key twice in the Kaimon entry",
            '{"mcpServers": {"kaimon": {"u": 1, "u": 2}, "other": {"command": "x"}}}\n',
        ),
        (
            "a Kaimon entry twice in mcpServers",
            '{"mcpServers": {"kaimon": {"url": "a"}, "kaimon": {"url": "b"}}}\n',
        ),
        ("a key twice in a server", '{"mcpServers": {"a": {"url": "secret-u", "url": "secret-v"}}}\n'),
    ]:
        base, config = _kaimon_fresh(scratch)
        config.write_text(text)
        code, out = run(base, "--apply")
        case(
            lambda: (
                scratch.refused(code, out)
                and str(config) in out
                and "occurs twice" in out
                and "secret-" not in out
                and config.read_text() == text
            ),
            f"{label} exits 2, names the file and the key, prints no value, and writes nothing: {code}, "
            f"{tail(out)!r}",
        )
    # A number keeps its text: the merge writes only the Kaimon entry again.
    for text in [
        '{"mcpServers": {"other": {"args": ["x", 1.10]}}}\n',
        '{"mcpServers": {"kaimon[0]": {"timeout": 1.10}}}\n',
    ]:
        base, config = _kaimon_fresh(scratch)
        config.write_text(text)
        code, out = run(base, "--apply")
        got_text = config.read_text()
        case(
            lambda: code == 0 and "1.10" in got_text and '"kaimon": {' in got_text,
            f"a mcp_config.json with 1.10 outside the Kaimon entry keeps its text: {code}, {got_text!r}, "
            f"{tail(out)!r}",
        )


def _kaimon_refusal_cases(scratch: _Scratch, line: re.Pattern[str]) -> None:
    """Malformed `mcp_config.json` and missing/invalid token file cases for `kaimon_cases`."""
    case, run, tail = scratch.case, scratch.run, scratch.tail
    truncated = b'{"mcpServers": {"kaimon": {"headers": {"Authorization": "Bearer fake-old'
    bad_mcp: list[tuple[str, Callable[[pathlib.Path], object]]] = [
        ("holds a JSON array", lambda p: p.write_bytes(b"[]\n")),
        ("holds a JSON string", lambda p: p.write_bytes(b'"x"\n')),
        ("has an mcpServers that is a list", lambda p: p.write_bytes(b'{"mcpServers": []}\n')),
        ("is cut off inside a token", lambda p: p.write_bytes(truncated)),
        (
            "holds a number that JSON writes in other text",
            lambda p: p.write_bytes(b'{"mcpServers": {"other": {"timeout": 1e400}}}\n'),
        ),
        (
            "holds such a number in a server named kaimon.x",
            lambda p: p.write_bytes(b'{"mcpServers": {"kaimon.x": {"timeout": 1e400}}}\n'),
        ),
        (
            "holds such a number in a top-level key named mcpServers.kaimon",
            lambda p: p.write_bytes(b'{"mcpServers.kaimon": 1e400, "mcpServers": {}}\n'),
        ),
        (
            "holds the key mcpServers twice",
            lambda p: p.write_bytes(b'{"mcpServers": {"a": {"url": "u"}}, "mcpServers": {"b": {}}}\n'),
        ),
        (
            "holds a key of a server twice",
            lambda p: p.write_bytes(b'{"mcpServers": {"a": {"url": "u", "url": "v"}}}\n'),
        ),
        (
            "holds a key twice in a top-level key named kaimon",
            lambda p: p.write_bytes(b'{"kaimon": {"u": 1, "u": 2}, "mcpServers": {}}\n'),
        ),
        (
            "holds a key twice in a server named kaimon.x",
            lambda p: p.write_bytes(b'{"mcpServers": {"kaimon.x": {"u": 1, "u": 2}}}\n'),
        ),
        (
            "holds a key twice in a key named kaimon of a server",
            lambda p: p.write_bytes(b'{"mcpServers": {"o": {"kaimon": {"u": 1, "u": 2}}}}\n'),
        ),
        ("is not UTF-8", lambda p: p.write_bytes(b"\xff\n")),
        ("is a directory", lambda p: p.mkdir()),
        ("is a FIFO", os.mkfifo),
    ]
    for label, make in bad_mcp:
        base, config = _kaimon_fresh(scratch)
        make(config)
        snapshot = scratch.snapshot(base)
        code, out = run(base, "--apply")
        case(
            lambda: (
                scratch.refused(code, out)
                and str(config) in out
                and "fake-old" not in out
                and scratch.snapshot(base) == snapshot
            ),
            f"a mcp_config.json that {label} exits 2, names the file, prints none of its text, and nothing "
            f"is written: {code}, {tail(out)!r}",
        )
    for label, auth_content, data in [
        (
            "no token file, and a file with another server and a stale Kaimon entry",
            None,
            json.dumps({"mcpServers": {"other": {"command": "x"}, "kaimon": {"url": "u"}}}) + "\n",
        ),
        (
            "an empty token file, and that file",
            "\n",
            json.dumps({"mcpServers": {"other": {"command": "x"}, "kaimon": {"url": "u"}}}) + "\n",
        ),
        ("no token file, and a file that is not JSON", None, "not json\n"),
    ]:
        base, config = _kaimon_fresh(scratch, auth_content)
        config.write_text(data)
        config.chmod(0o644)
        code, out = run(base, "--apply")
        warned = [w for w in out.split("WARNING: ")[1:] if "writes no Kaimon entry" in w]
        case(
            lambda: (
                code == 0
                and config.read_text() == data
                and scratch.mode(config) == 0o644
                and len(warned) == 1
                and line.findall(out) == []
            ),
            f"with {label}, --apply leaves the file as it is, with one warning and no line of it: {code}, "
            f"{warned}, {tail(out)!r}",
        )

    bad_tokens: list[tuple[str, Callable[[pathlib.Path], object]]] = [
        ("does not exist", lambda _: None),
        ("is empty", lambda p: p.write_text("\n")),
        ("is a directory", lambda p: p.mkdir()),
        ("is a FIFO", os.mkfifo),
        ("is not UTF-8", lambda p: p.write_bytes(b"\xff\n")),
    ]
    for label, make in bad_tokens:
        base, _, _ = scratch.fresh()
        (base / "home" / ".gemini").mkdir()
        token = base / "home" / ".config" / "kaimon" / "auth-token"
        token.parent.mkdir(parents=True)
        make(token)
        code, text = run(base, "--apply")
        warned = [w for w in text.split("WARNING: ")[1:] if "writes no Kaimon entry" in w]
        case(
            lambda: (
                code == 0
                and line.findall(text) == []
                and len(warned) == 1
                and "auth-token" in warned[0]
                and not (base / "home" / ".gemini" / "config" / "mcp_config.json").exists()
            ),
            f"a token file that {label} writes no Kaimon entry and gives one warning: {code}, {warned}",
        )


def lean_mcp_cases(scratch: _Scratch) -> None:
    """`lean-lsp` in mcp_config.json when `[setup]` chooses `lean` and `lean_project` is set."""
    case, run = scratch.case, scratch.run
    base, _, _ = scratch.fresh()
    home = base / "home"
    (home / ".gemini").mkdir()
    profile_path = base / "profile.toml"
    profile_path.write_text(
        'lean_project = "~/Research/ExampleFormal"\n' + profile_path.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    code, out = run(base, "--apply")
    config = home / ".gemini" / "config" / "mcp_config.json"
    got = _json_obj(config.read_text(), "mcp_config.json") if config.is_file() else None
    want: dict[str, JsonValue] = {
        "mcpServers": {
            "lean-lsp": {
                "command": "/home/example/.local/bin/lean-lsp-mcp",
                "args": [],
                "env": {"LEAN_PROJECT_PATH": "/home/example/Research/ExampleFormal"},
            }
        }
    }
    case(
        lambda: (
            code == 0
            and got == want
            and scratch.mode(config) == 0o600
            and "leaves ~/.gemini/config/mcp_config.json as it is" not in out
        ),
        f"with lean_project set and no Kaimon token, --apply writes lean-lsp alone, mode 600: {code}, {got}",
    )
