"""The cases of `adapters/omp/adapter.py`: oh-my-pi's configuration overlay, `models.yml`, guard
extension, `AGENTS.md`, rules grammar, agents, council seats, `mcp.json`, and `harness install`
end to end on scratch HOMEs."""

import argparse
import dataclasses
import os
import pathlib
import re
import stat
import sys
import tempfile
import types
from collections.abc import Callable, Iterable, Mapping
from typing import Protocol, cast
from unittest import mock

from harness import REPO, HarnessError, frontends, frontmatter, install_cases, jsonio, providers
from harness import profile as profile_module
from harness.jsonio import JsonValue

SOURCE = REPO / "adapters" / "omp"
SETTINGS = REPO / "settings" / "settings.proposal.json"
GUARD_PATHS = REPO / "settings" / "guard-paths.json"

type _CheckFn = Callable[[object, str], object]
type _CaseFn = Callable[[Callable[[], object], str], None]
type _FreshFn = Callable[..., tuple[pathlib.Path, pathlib.Path, pathlib.Path]]
type _RunFn = Callable[..., tuple[int | None, str]]


class _Scratch(Protocol):
    tmp: pathlib.Path

    def fresh(
        self, tree_files: Iterable[str] = (), *, key: bool = True, raw: str | None = None
    ) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]: ...

    @staticmethod
    def run(
        base: pathlib.Path,
        *argv: str,
        extra_env: Mapping[str, str | None] | None = None,
        models: str | pathlib.Path = ...,
    ) -> tuple[int | None, str]: ...

    @staticmethod
    def tail(text: str) -> str: ...

    def case(self, ok: Callable[[], object], label: str) -> None: ...


class _InstallCasesModule(Protocol):
    RULE_HEAD: str
    Scratch: Callable[[_CheckFn, str | pathlib.Path], _Scratch]

    def rule_names(self, directory: pathlib.Path) -> list[str]: ...


class _PlanResult(Protocol):
    files: list[tuple[object, ...]]


class _OmpAdapter(Protocol):
    OVERLAY: str
    KAIMON_TIMEOUT_MS: int
    THINKING_LEVELS: set[str]

    def bash_patterns(
        self, permissions: dict[str, list[str]]
    ) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]: ...
    def agent_models(self, models: profile_module.ModelTables) -> list[str]: ...
    def config_chains(self, text: str) -> dict[str, list[str]]: ...
    def same_model(self, model: str, chain: list[str]) -> bool: ...
    def render_models(
        self,
        models: profile_module.ModelTables,
        own: dict[str, object],
        where: str | pathlib.Path = "providers.toml",
    ) -> str | None: ...
    def render_rule(self, path: pathlib.Path, data: bytes | None = None) -> bytes: ...
    def load_models(self, path: str | pathlib.Path) -> profile_module.ModelTables: ...
    def render_agent(
        self, path: pathlib.Path, models: profile_module.ModelTables, root: str = "~/.omp/agent"
    ) -> list[tuple[str, bytes]]: ...
    def render_mcp(self, profile: profile_module.Profile | None = None) -> str: ...
    def plan(self, ctx: types.SimpleNamespace | argparse.Namespace) -> _PlanResult: ...
    def overlay_warning(self, agent: pathlib.Path) -> list[tuple[str, ...]]: ...
    def env_warning(self, agent: pathlib.Path) -> list[tuple[str, ...]]: ...


class _OpenCodeAdapter(Protocol):
    def collect_rules(
        self, settings: pathlib.Path = ...
    ) -> tuple[dict[str, list[tuple[str, str]]], list[tuple[str, str, str]], dict[str, JsonValue]]: ...


@dataclasses.dataclass(frozen=True)
class _OmpCtx:
    case: _CaseFn
    fresh: _FreshFn
    run: _RunFn
    tail: Callable[[str], str]
    base: pathlib.Path
    claude: pathlib.Path
    agent: pathlib.Path
    profile: profile_module.Profile


def _adapter() -> _OmpAdapter:
    return cast("_OmpAdapter", frontends.adapter("omp"))


def _opencode() -> _OpenCodeAdapter:
    return cast("_OpenCodeAdapter", frontends.adapter("opencode"))


def _ic() -> _InstallCasesModule:
    return cast("_InstallCasesModule", install_cases)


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


def _as_str_dict(value: object) -> dict[str, str]:
    raw = _as_dict(value)
    if not all(isinstance(v, str) for v in raw.values()):
        raise TypeError("expected dict[str, str]")
    return cast("dict[str, str]", raw)


def selftest() -> tuple[int, int]:
    """The oh-my-pi layer of `harness install`, end to end on scratch HOMEs."""
    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  omp: {label}")

    with tempfile.TemporaryDirectory() as tmp:
        scratch = _ic().Scratch(check, tmp)
        omp_cases(scratch.case, scratch.fresh, scratch.run)
    with tempfile.TemporaryDirectory() as tmp:
        key_platform_cases(check, pathlib.Path(tmp))
    config_chains_edge_cases(check)
    return total, wrong


def config_chains_edge_cases(check: _CheckFn) -> None:
    """`config_chains` parses YAML with `yaml.safe_load` and handles malformed/non-dict/non-string inputs."""
    omp = _adapter()
    for label, text in (
        ("empty document", ""),
        ("whitespace only", "   \n\n"),
        ("comment only", "# comment\n"),
        ("null document", "null\n"),
        ("tilde null", "~\n"),
        ("malformed YAML", "retry:\n  fallbackChains: [\n"),
        ("unsafe YAML tag", "!!python/object/apply:os.system ['echo hi']\n"),
        ("invalid date", "unused: 2024-99-99\n"),
        ("deeply nested lists", "[" * 600 + "]" * 600),
        ("list root", "- a\n- b\n"),
        ("string root", "just a string\n"),
        ("int root", "42\n"),
        ("bool root", "true\n"),
        ("null retry", "retry: null\n"),
        ("list retry", "retry: [1, 2]\n"),
        ("scalar retry", "retry: bad\n"),
        ("null fallbackChains", "retry:\n  fallbackChains: null\n"),
        ("list fallbackChains", "retry:\n  fallbackChains: [a, b]\n"),
        ("scalar fallbackChains", "retry:\n  fallbackChains: bad\n"),
    ):
        got = omp.config_chains(text)
        check(got == {}, f"config_chains returns {{}} on {label}: {got}")

    mixed = (
        "retry:\n"
        "  fallbackChains:\n"
        "    123:\n      - other/m\n"
        "    true:\n      - other/m\n"
        "    null:\n      - other/m\n"
        "    provider-a/null:\n"
        "    provider-b/empty: []\n"
        "    provider-c/scalar: other/m\n"
        "    provider-d/mapping: {a: b}\n"
        "    provider-e/mixed:\n"
        "      - 123\n"
        "      - null\n"
        "      - {a: b}\n"
        "      - other/good\n"
        "      - true\n"
        "    provider-f/all-bad:\n"
        "      - 42\n"
        "      - false\n"
    )
    got_mixed = omp.config_chains(mixed)
    want_mixed = {
        "provider-a/null": [],
        "provider-b/empty": [],
        "provider-e/mixed": ["other/good"],
        "provider-f/all-bad": [],
    }
    check(
        got_mixed == want_mixed,
        f"config_chains drops non-string keys, non-list values and non-string entries, maps None/[] to []: "
        f"{got_mixed}",
    )


def key_platform_cases(check: _CheckFn, tmp: pathlib.Path) -> None:
    """`plan` with the dummy profile, the agent directory `tmp`/agent, and beside the profile path
    `tmp`/profile.toml a providers.toml whose provider `g` has a `{file:}` key: under `sys.platform`
    patched to linux the `apiKey` of `g` in models.yml is its variable, and under darwin a `!cat`
    of its file."""
    omp = _adapter()
    (tmp / "agent").mkdir()
    (tmp / "providers.toml").write_text(
        '[g]\napi = "openai-compatible"\nurl = "https://h.example.org/v1"\nkey = "{file:~/k/g-key}"\n'
    )
    ctx = argparse.Namespace(
        args=argparse.Namespace(profile=str(tmp / "profile.toml"), force=False),
        profile=profile_module.load(profile_module.DUMMY),
        models=REPO / "examples" / "models.toml",
        agents=REPO / "agents",
        plans={
            "claude": types.SimpleNamespace(
                rules=[], shared=[("skills/build-part/SKILL.md", b"---\nname: build-part\n---\n", 0o644)]
            )
        },
    )
    for platform, want in (("linux", "AGENTBOX_KEY_G_KEY"), ("darwin", "!cat ~/k/g-key")):
        try:
            with (
                mock.patch("sys.platform", platform),
                mock.patch.dict(os.environ, PI_CODING_AGENT_DIR=str(tmp / "agent")),
            ):
                files = omp.plan(ctx).files
            data = next(
                cast("bytes", entry[1]) for entry in files if len(entry) >= 4 and entry[3] == "omp/models.yml"
            )
            got: object = _as_dict(_as_dict(omp_config_text(data.decode())["providers"])["g"])["apiKey"]
        except HarnessError as e:
            got = f"exit 2: {e}"
        check(got == want, f"plan on {platform} renders the file key of providers.toml as {want}: {got}")


def omp_config(path: pathlib.Path) -> dict[str, JsonValue]:
    """The overlay of oh-my-pi at `path`, parsed: its `#` lines are comments, the rest JSON."""
    return omp_config_text(path.read_text())


def omp_config_text(text: str) -> dict[str, JsonValue]:
    """A rendered overlay or models.yml, parsed: its `#` lines are comments, the rest JSON."""
    body = "".join(line for line in text.splitlines(keepends=True) if not line.startswith("#"))
    return _json_obj(body, "the overlay")


def omp_head(text: str) -> tuple[dict[str, JsonValue], str]:
    """({key: value} of the frontmatter of a rendered oh-my-pi agent, each value read as JSON, the
    text after the closing `---` line); ({}, text) for a file in another form."""
    lines = text.split("\n")
    try:
        end = lines.index("---", 1)
        head = {
            k: jsonio.loads(v, where=k, top=object) for k, v in (row.split(": ", 1) for row in lines[1:end])
        }
    except ValueError, HarnessError:
        return {}, text
    return (head, "\n".join(lines[end + 1 :])) if lines[0] == "---" else ({}, text)


def omp_cases(case: _CaseFn, fresh: _FreshFn, run: _RunFn) -> None:
    """The oh-my-pi layer: the overlay, the guard extension, AGENTS.md and the rules, with the
    grammar of render_rule, under a scratch PI_CODING_AGENT_DIR; `case`, `fresh` and `run` are
    those of `install_cases.Scratch`."""
    omp = _adapter()
    ic = _ic()
    tail = ic.Scratch(lambda _ok, _label: None, ".").tail

    line = re.compile(r"^omp/(\S+)\s+(\S+)", re.M)
    base, claude, tree = fresh(["rules/meta-repository.md"])
    code, dry = run(base)
    listed = dict(line.findall(dry))
    case(
        lambda: (
            listed.get(omp.OVERLAY) == "INSTALL"
            and listed.get("extensions/guards.ts") == "INSTALL"
            and "config.yml" not in listed
            and not (base / "omp").exists()
        ),
        "the dry run lists the overlay and extensions/guards.ts, not config.yml, and writes nothing: "
        f"{code}, {listed}",
    )
    case(
        lambda: (
            f"WARNING: oh-my-pi does not load {base / 'omp' / omp.OVERLAY}" in dry
            and f"PI_CONFIG_FILES={base / 'omp' / omp.OVERLAY}" in dry
        ),
        f"with no PI_CONFIG_FILES, the dry run warns and gives the line for the .env: {tail(dry)}",
    )
    case(
        lambda: "[variants] 'judge' names no agent and no council seat, so oh-my-pi's install" in dry,
        f"a [variants] key that names no agent is a warning of the dry run: {tail(dry)}",
    )
    delta = REPO / "adapters" / "omp" / "OMP-DELTA.md"
    imports = [
        "@~/.omp/agent/RTK.md",
        "@~/.omp/agent/instructions/core.md",
        "@~/.omp/agent/instructions/research-tree.md",
    ]
    case(
        lambda: listed.get("AGENTS.md") == "INSTALL" and delta.read_text().split("\n")[:3] == imports,
        "the dry run lists AGENTS.md, from adapters/omp/OMP-DELTA.md, whose first lines import oh-my-pi's "
        f"copies of RTK.md, the core and the tree instructions: {listed.get('AGENTS.md')}",
    )
    within, size_line = frontends.delta_budget(delta)
    case(lambda: within, f"adapters/omp/{size_line}")
    sources = sorted(
        [*(REPO / "rules" / n for n in ic.rule_names(REPO / "rules")), tree / "rules" / "meta-repository.md"],
        key=lambda p: p.name,
    )
    case(
        lambda: all(listed.get(f"rules/{s.name}") == "INSTALL" for s in sources) and len(sources) == 10,
        "the dry run lists one rules/<name>.md per rule source, 10: "
        f"{sorted(k for k in listed if k.startswith('rules/'))}",
    )
    code, text = run(base, "--apply")
    if code != 0:
        case(
            lambda: False,
            f"the setup install --apply of the oh-my-pi cases exits {code}: {tail(text)!r}; "
            f"the cases after it do not run",
        )
        return
    agent = base / "omp"
    profile = profile_module.load(base / "profile.toml")
    ctx = _OmpCtx(
        case=case,
        fresh=fresh,
        run=run,
        tail=tail,
        base=base,
        claude=claude,
        agent=agent,
        profile=profile,
    )
    _omp_overlay_and_env_cases(ctx, code, text)
    permissions = _as_dict(
        _json_obj(profile_module.render_file(SETTINGS, profile), str(SETTINGS))["permissions"]
    )
    edit_list = _omp_files_and_models_cases(ctx, permissions, sources, delta)
    _omp_rules_and_extras_cases(ctx, sources, edit_list)
    _omp_patterns_and_chains_cases(ctx, permissions)


def _omp_overlay_and_env_cases(ctx: _OmpCtx, code: int | None, text: str) -> None:
    """Overlay approval modes, `PI_CONFIG_FILES`, and template shell variable warnings."""
    omp = _adapter()
    case, run, base, agent, tail = ctx.case, ctx.run, ctx.base, ctx.agent, ctx.tail
    case(
        lambda: (
            code == 0
            and omp_config(agent / omp.OVERLAY)["tools"]
            == {"approvalMode": "yolo", "approval": {"eval": "deny", "edit": "allow", "write": "allow"}}
        ),
        f"the overlay sets approvalMode yolo, eval deny, edit and write allow: {code}, {tail(text)}",
    )
    case(
        lambda: _as_dict(omp_config(agent / omp.OVERLAY)["bash"])["allowCompoundCommands"] is False,
        "the overlay keeps bash.allowCompoundCommands off",
    )
    own = "tools:\n  approvalMode: write\nsetupVersion: 2\ntheme:\n  dark: titanium\n"
    (agent / "config.yml").write_text(own)
    (agent / ".env").write_text("AZURE_X=secret-value\nPI_CONFIG_FILES=" + str(agent / omp.OVERLAY) + "\n")
    code, text = run(base, "--apply")
    case(
        lambda: (
            code == 0
            and (agent / "config.yml").read_text() == own
            and "PI_CONFIG_FILES" not in text
            and "secret-value" not in text
        ),
        f"--apply leaves oh-my-pi's config.yml as it is, and a .env that names the overlay ends the warning "
        f"without its values in the output: {code}, {tail(text)}",
    )
    for value, label in (("~/elsewhere.yml", "another file"), ("", "an empty value")):
        (agent / ".env").write_text(f"PI_CONFIG_FILES={value}\n")
        case(lambda: omp.overlay_warning(agent) != [], f"a .env whose PI_CONFIG_FILES names {label} warns")
    (agent / ".env").write_text(f'export PI_CONFIG_FILES="/x.yml{os.pathsep}{agent / omp.OVERLAY}"\n')
    case(
        lambda: omp.overlay_warning(agent) == [],
        "a .env that names the overlay among others, quoted after `export`, gives no warning",
    )
    (agent / ".env").unlink()
    saved_cfg = os.environ.get("PI_CONFIG_FILES")
    os.environ["PI_CONFIG_FILES"] = str(agent / omp.OVERLAY)
    try:
        case(
            lambda: omp.overlay_warning(agent) == [], "an environment that names the overlay gives no warning"
        )
    finally:
        if saved_cfg is None:
            os.environ.pop("PI_CONFIG_FILES")
        else:
            os.environ["PI_CONFIG_FILES"] = saved_cfg
    shell = {
        k: v
        for k, v in _as_str_dict(_json_obj(SETTINGS.read_text(), str(SETTINGS))["env"]).items()
        if not k.startswith("CLAUDE_CODE_")
    }
    saved_env = {k: os.environ.pop(k) for k in list(shell) if k in os.environ}
    try:
        warned = omp.env_warning(agent)
        case(
            lambda: (
                len(warned) == 1
                and {"JULIA_NUM_THREADS", "OPENBLAS_NUM_THREADS"} <= set(shell)
                and all(f"  {k}={v}" in warned[0] for k, v in shell.items())
                and not any("CLAUDE_CODE_" in row for row in warned[0])
            ),
            f"with no .env, a warning gives one .env line per shell variable of the template: {warned}",
        )
        (agent / ".env").write_text(
            "AZURE_X=secret-value\n" + "".join(f'export {k}="{v}"\n' for k, v in shell.items())
        )
        code, text = run(base)
        case(
            lambda: omp.env_warning(agent) == [] and "lack" not in text and "secret-value" not in text,
            f"a .env that sets each, with `export` and quotes, ends the warning: {tail(text)}",
        )
        (agent / ".env").write_text("".join(f"{k}={v}\n" for k, v in list(shell.items())[1:]))
        first = next(iter(shell))
        case(
            lambda: [row.strip() for row in omp.env_warning(agent)[0][1:-1]] == [f"{first}={shell[first]}"],
            f"a .env that lacks {first} gives that one line: {omp.env_warning(agent)}",
        )
        (agent / ".env").unlink()
        os.environ.update(shell)
        case(lambda: omp.env_warning(agent) == [], "an environment that sets each gives no warning")
    finally:
        for k in shell:
            os.environ.pop(k, None)
        os.environ.update(saved_env)
    (agent / "config.yml").unlink()


def _omp_files_and_models_cases(
    ctx: _OmpCtx,
    permissions: dict[str, JsonValue],
    sources: list[pathlib.Path],
    delta: pathlib.Path,
) -> list[str]:
    """Installed files, guard-paths, skills relocation, `models.yml`, and `apiKey` validation."""
    omp = _adapter()
    case, base, claude, agent, profile = ctx.case, ctx.base, ctx.claude, ctx.agent, ctx.profile
    guard_list = _as_str_list(
        _json_obj(profile_module.render_file(GUARD_PATHS, profile), str(GUARD_PATHS))["deny"]
    )
    edit_list, ask_list = (
        list(
            dict.fromkeys(
                re.sub(r"^//+", "/", r[r.index("(") + 1 : -1])
                for r in _as_str_list(permissions[key])
                if r.startswith(("Edit(", "Write("))
            )
        )
        for key in ("deny", "ask")
    )
    scope_asks = [profile_module.render_line(p, profile) for p in frontends.EDIT_SCOPE_ASKS]
    ask_list += [p for p in [*scope_asks, f"{profile.harness}/adapters/omp/**"] if p not in ask_list]
    names = sorted(
        p.relative_to(claude).as_posix()
        for p in claude.rglob("*")
        if p.is_file() and frontends.shared(p.relative_to(claude).as_posix())
    )
    councils = omp.load_models(REPO / "examples" / "models.toml").councils
    seats = [s.name for council in councils.values() for s in council]
    installed = sorted(p.relative_to(agent).as_posix() for p in agent.rglob("*") if p.is_file())
    case(
        lambda: (
            (agent / "extensions" / "guards.ts").read_bytes()
            == (REPO / "adapters" / "omp" / "guards.ts").read_bytes()
            and ask_list
            and _json_obj((agent / "extensions" / "guard-paths.json").read_text(), "guard-paths.json")
            == {
                "deny": guard_list,
                "edit": edit_list,
                "ask": ask_list,
                "python": str(base / "python" / "bin" / "python"),
            }
            and installed
            == sorted(
                [
                    "AGENTS.md",
                    omp.OVERLAY,
                    "models.yml",
                    "extensions/guard-paths.json",
                    "extensions/guards.ts",
                    "mcp.json",
                    *(f"rules/{s.name}" for s in sources),
                    *(f"agents/{a.name}" for a in (REPO / "agents").glob("*.md")),
                    *(f"agents/{s}.md" for s in seats),
                    *names,
                ]
            )
            and {"RTK.md", "instructions/core.md", "hooks/guard/cli.py", "hooks/guard/frontends/omp.py"}
            <= set(names)
            and not any(name.startswith("hooks/") and name.count("/") == 1 for name in names)
            and any(s.startswith("skills/") for s in names)
        ),
        f"--apply installs AGENTS.md, {omp.OVERLAY}, models.yml, guards.ts, guard-paths.json, whose `deny` "
        "is OpenCode's list, whose `edit` is the template's Edit and Write denies, whose `ask` is its Edit "
        "and Write asks, the hook and workflow paths and the harness's adapters/omp/**, and whose `python` "
        "is the environment's interpreter, mcp.json, the rules, the agents and the council seats, and its "
        "own copies of RTK.md, the instructions, the guard package and the skills, and no guard script and "
        f"nothing else: {installed}",
    )
    package = [name for name in names if name.startswith("hooks/guard/")]
    skill = "skills/build-part/SKILL.md"
    case(
        lambda: (
            skill in names
            and all(
                (agent / s).read_bytes()
                == (
                    frontends.relocate((claude / s).read_bytes(), str(agent))
                    if s.endswith(".md")
                    else (claude / s).read_bytes()
                )
                for s in names
                if s != skill
            )
            and package != []
            and all(
                stat.S_IMODE((agent / name).stat().st_mode) == stat.S_IMODE((claude / name).stat().st_mode)
                for name in package
            )
        ),
        f"each copy but {skill} is the Claude Code layer's file, a text with its shared paths relocated, and "
        "each file of the guard package has its mode",
    )
    original = (claude / skill).read_bytes()
    end = original.index(b"\n---\n", 3) + len(b"\n---\n")
    section = (SOURCE / "skill-sections" / "build-part.md").read_bytes()
    planned = (agent / skill).read_bytes()
    case(
        lambda: (
            section.startswith(b"## Under oh-my-pi\n")
            and planned == frontends.relocate(original[:end] + b"\n" + section + original[end:], str(agent))
            and planned.count(b"\n## Under oh-my-pi\n") == 1
        ),
        f"oh-my-pi's {skill} holds one section `## Under oh-my-pi`, from skill-sections/build-part.md, "
        f"between Claude Code's frontmatter and its body: {planned[: end + 40]!r}",
    )
    limits = omp.load_models(REPO / "examples" / "models.toml").context_limits
    yml = omp_config(agent / "models.yml")
    own = providers.omp(providers.load(base / "providers.toml"), sys.platform)
    case(
        lambda: (
            own
            and yml
            == {
                "providers": {
                    **own,
                    **{
                        s.split("/", 1)[0]: {"modelOverrides": {s.split("/", 1)[1]: {"contextWindow": n}}}
                        for s, n in limits.items()
                    },
                }
            }
        ),
        f"models.yml holds oh-my-pi's entries of providers.toml, and each context limit as its model's "
        f"contextWindow: {yml}",
    )
    joined = dataclasses.replace(
        omp.load_models(REPO / "examples" / "models.toml"), context_limits={"p/m": 7}
    )
    try:
        omp.render_models(joined, {"p": {"baseUrl": "u"}}, "/x/providers.toml")
        refusal: str | None = None
    except HarnessError as e:
        refusal = str(e)
    case(
        lambda: refusal is not None and "/x/providers.toml" in refusal and '"p"' in refusal,
        f"a context limit on a provider of providers.toml exits 2 and names the file: {refusal}",
    )
    empty = dataclasses.replace(joined, context_limits={})
    case(lambda: omp.render_models(empty, {}) is None, "no provider and no context limit: no models.yml")
    literal_key = "sk-0123456789abcdefLITERAL"
    for key, ok in (
        ("EXAMPLE_API_KEY", True),
        ("!cat ~/.config/key", True),
        (literal_key, False),
        ("lowercase_name", False),
        (5, False),
    ):
        try:
            omp.render_models(empty, {"p": {"baseUrl": "u", "apiKey": key}})
            refusal = None
        except HarnessError as e:
            refusal = str(e)
        what = (
            "that names a variable or a command passes"
            if ok
            else "that is no variable name exits 2 without its value"
        )
        case(
            lambda: (
                (refusal is None) == ok
                and (
                    ok
                    or (
                        refusal is not None
                        and "`apiKey` of the provider p" in refusal
                        and str(key) not in refusal
                    )
                )
            ),
            f"an apiKey {what}: {'passed' if refusal is None else 'refused'}",
        )
    case(
        lambda: (agent / "AGENTS.md").read_bytes() == delta.read_bytes(),
        "--apply installs AGENTS.md as adapters/omp/OMP-DELTA.md, byte for byte",
    )
    return edit_list


def _rule_grammar_forms() -> list[tuple[str, str | bytes, str | bool]]:
    """Every accepted and refused rule frontmatter form for `render_rule`."""
    head = '---\npaths: ["**/*.x"]\n'
    return [
        ("a plain text", head + "description: A rule.\n---\nbody\n", "A rule."),
        ("a quoted text", head + 'description: "A rule: quoted."\n---\nbody\n', "A rule: quoted."),
        (
            "a quoted text with escapes",
            head + 'description: "say \\"hi\\" \\\\ ok"\n---\nbody\n',
            'say "hi" \\ ok',
        ),
        ("CRLF line ends", head.replace("\n", "\r\n") + "description: A rule.\r\n---\r\nbody\r\n", "A rule."),
        ("a quoted text that starts with digits", head + 'description: "42 rules"\n---\nbody\n', "42 rules"),
        ("a quoted number", head + 'description: "42"\n---\nbody\n', "42"),
        ("no paths", "---\ndescription: A rule.\n---\nbody\n", "A rule."),
        ("two spaces after the colon", head + "description:  A rule.\n---\nbody\n", "A rule."),
        ("two globs", '---\npaths: ["**/*.x", "a b/*.y"]\ndescription: A rule.\n---\nbody\n', "A rule."),
        *(
            (f"YAML's {v} as plain text", head + f"description: {v}\n---\nbody\n", v)
            for v in (
                "~",
                "null",
                "Null",
                "NULL",
                "true",
                "False",
                "yes",
                "42",
                "-1.5e3",
                "0x1F",
                ".inf",
                ".NaN",
                "-",
                "- A rule.",
                "42 rules",
                "? x",
                "1:30",
            )
        ),
        (
            "a non-ASCII text",
            head + "description: Ä rule — ☃ \N{GRINNING FACE}\n---\nbody\n",
            "Ä rule — ☃ \N{GRINNING FACE}",
        ),
        ("a plain text with a trailing space", head + "description: A rule. \n---\nbody\n", False),
        ("YAML's null with a trailing space", head + "description: null \n---\nbody\n", False),
        ("YAML's null with a tab and a space", head + "description: null\t \n---\nbody\n", False),
        ("YAML's true with a tab and a comment", head + "description: true\t# x\n---\nbody\n", False),
        ("YAML's false with a tab and an empty comment", head + "description: false\t#\n---\nbody\n", False),
        ("a tab inside a plain text", head + "description: A\trule.\n---\nbody\n", False),
        ("a tab inside quotes", head + 'description: "A\trule."\n---\nbody\n', False),
        ("a tab after the paths", '---\npaths: ["**/*.x"]\t\ndescription: A rule.\n---\nbody\n', False),
        ("a space after the paths", '---\npaths: ["**/*.x"] \ndescription: A rule.\n---\nbody\n', False),
        ("a space before the description", head + " description: A rule.\n---\nbody\n", False),
        (
            "a no-break space after the description",
            head + "description: A rule.\N{NO-BREAK SPACE}\n---\nbody\n",
            False,
        ),
        (
            "YAML's false with a trailing space and CRLF line ends",
            head.replace("\n", "\r\n") + "description: false \r\n---\r\nbody\r\n",
            False,
        ),
        ("a U+FEFF in quotes", head + 'description: "\N{ZERO WIDTH NO-BREAK SPACE}"\n---\nbody\n', False),
        ("a plain U+FEFF", head + "description: \N{ZERO WIDTH NO-BREAK SPACE}\n---\nbody\n", False),
        ("two CRs before a LF", head + "description: A rule.\r\r\n---\nbody\n", False),
        ("an HTML comment as the value", head + "description: <!-- none -->\n---\nbody\n", False),
        (
            "an HTML comment around the description",
            head + "<!--\ndescription: A rule.\n-->\n---\nbody\n",
            False,
        ),
        ("an HTML comment in quotes", head + 'description: "<!-- none -->"\n---\nbody\n', False),
        ("a ---- line above the description", head + "----\ndescription: A rule.\n---\nbody\n", False),
        ("a ---- line below the description", head + "description: A rule.\n----\n---\nbody\n", False),
        ("a second, empty description", head + "description: A rule.\ndescription:\n---\nbody\n", False),
        ("a second paths line", head + head[4:] + "description: A rule.\n---\nbody\n", False),
        ("an unknown key", head + "name: x\ndescription: A rule.\n---\nbody\n", False),
        ("a blank line", head + "\ndescription: A rule.\n---\nbody\n", False),
        ("a comment line", head + "# note\ndescription: A rule.\n---\nbody\n", False),
        (
            "a paths list continued on the next line",
            '---\npaths: ["**/*.x",\ndescription: x]\n---\nbody\n',
            False,
        ),
        ("a paths item in single quotes", "---\npaths: ['**/*.x']\ndescription: A rule.\n---\nbody\n", False),
        ("a lone CR", head + "description: A\rrule.\n---\nbody\n", False),
        ("a U+2028", head + "description: A\N{LINE SEPARATOR}rule.\n---\nbody\n", False),
        ("a BOM", "\ufeff" + head + "description: A rule.\n---\nbody\n", False),
        ("a ---- first line", "----\n" + head[4:] + "description: A rule.\n---\nbody\n", False),
        ("no valid UTF-8", (head + "description: A rule.\n---\n").encode() + b"\xff\n", False),
        ("no description", head + "---\nbody\n", False),
        ("no frontmatter", "description: A rule.\n", False),
        ("no closing ---", head + "description: A rule.\nbody\n", False),
        ("a description below the frontmatter", head + "---\ndescription: A rule.\n", False),
        ("an empty value", head + "description:\n---\nbody\n", False),
        ("an empty quoted value", head + 'description: ""\n---\nbody\n', False),
        ("a blank quoted value", head + 'description: "  "\n---\nbody\n', False),
        ("an empty single-quoted value", head + "description: ''\n---\nbody\n", False),
        ("a comment only", head + "description: # none\n---\nbody\n", False),
        ("a text with a comment", head + "description: A rule. # note\n---\nbody\n", False),
        ("an empty folded block", head + "description: >\n---\nbody\n", False),
        ("a folded block", head + "description: >-\n  A rule.\n---\nbody\n", False),
        ("a text on the next line", head + "description:\n  A rule.\n---\nbody\n", False),
        ("a flow list", head + "description: [a, b]\n---\nbody\n", False),
        ("a mapping", head + "description: a: b\n---\nbody\n", False),
        ("no space after the colon", head + "description:A rule.\n---\nbody\n", False),
        ("an unterminated quote", head + 'description: "A rule.\n---\nbody\n', False),
    ]


def _omp_rules_and_extras_cases(
    ctx: _OmpCtx,
    sources: list[pathlib.Path],
    edit_list: list[str],
) -> None:
    """Rendered rules, EXTRA rules/extensions, Kaimon token warning, and rule grammar cases."""
    case, run, base, agent, tail = ctx.case, ctx.run, ctx.base, ctx.agent, ctx.tail
    rule_head = _ic().RULE_HEAD

    def front(text: str) -> tuple[dict[str, str], str]:
        lines = text.split("\n")
        end = lines.index("---", 1)
        return {k.strip(): v.strip() for k, v in (row.split(":", 1) for row in lines[1:end])}, "\n".join(
            lines[end:]
        )

    def rendered_rule(src: pathlib.Path) -> list[str]:
        try:
            source = frontends.relocate(src.read_bytes(), str(agent)).decode()
            (meta, body), (got, got_body) = front(source), front((agent / "rules" / src.name).read_text())
            globs = jsonio.loads(got.get("globs", "null"), where="globs", top=object)
            paths = jsonio.loads(meta.get("paths", "null"), where="paths", top=object)
            description = jsonio.loads(got.get("description", "null"), where="description", top=object)
        except (OSError, ValueError, HarnessError) as e:
            return [f"{type(e).__name__}: {e}"]
        return [
            d
            for d, bad in (
                ("globs is not the source's paths", globs != paths or not globs),
                ("a paths key", "paths" in got),
                ("not the source's description", description != meta.get("description") or not description),
                ("the body differs", got_body != body),
            )
            if bad
        ]

    case(
        lambda: {s.name: rendered_rule(s) for s in sources} == {s.name: [] for s in sources},
        "each of the 10 rules is rendered with globs equal to its paths, its description, no paths key, "
        "and the body byte for byte: "
        + ", ".join(f"{s.name} {rendered_rule(s)}" for s in sources if rendered_rule(s)),
    )

    stale, stale_mdc = agent / "rules" / "old.md", agent / "rules" / "old.mdc"
    others = [agent / "rules" / ".DS_Store", agent / "rules" / "notes.txt"]
    for f in (stale, stale_mdc, *others):
        f.write_text(rule_head)
    code, text = run(base)
    case(
        lambda: (
            code == 0
            and all(
                f"EXTRA: {f} " in text and f"rm '{f}'" in text and f.is_file() for f in (stale, stale_mdc)
            )
            and not any(f"EXTRA: {agent / 'rules' / s.name} " in text for s in sources)
            and not any(f"EXTRA: {f} " in text for f in others)
        ),
        "an installed oh-my-pi rule (.md or .mdc) with no source is EXTRA, with its removal, and the "
        f"rendered rules and a file of another suffix are not: {code}, "
        f"{[row for row in text.splitlines() if 'EXTRA' in row]}",
    )
    for f in (stale, stale_mdc, *others):
        f.unlink()

    extensions = agent / "extensions"
    stale_ext = [extensions / "old.ts", extensions / "sub" / "index.js"]
    other_ext = [extensions / "notes.txt"]
    for p in (*stale_ext, *other_ext):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("export default {};\n")
    ext_code, ext_text = run(base)
    case(
        lambda: (
            ext_code == 0
            and all(f"EXTRA: {p} " in ext_text and f"rm '{p}'" in ext_text and p.is_file() for p in stale_ext)
            and not any(f"EXTRA: {extensions / n} " in ext_text for n in ("guards.ts", "guard-paths.json"))
            and not any(f"EXTRA: {p} " in ext_text for p in other_ext)
        ),
        f"an installed oh-my-pi extension (.ts or .js, also in a subdirectory) with no source is EXTRA, with "
        f"its removal, and guards.ts, the path list and a file of another suffix are not: {ext_code}, "
        f"{[row for row in ext_text.splitlines() if 'EXTRA' in row]}",
    )
    for p in (*stale_ext, *other_ext):
        p.unlink()
    (extensions / "sub").rmdir()

    token = base / "home" / ".config" / "kaimon" / "auth-token"
    missing = "auth-token does not exist, and the Kaimon entry of mcp.json reads it"
    token_code, token_text = run(base)
    case(
        lambda: token_code == 0 and missing in token_text,
        f"with no Kaimon token, a warning names mcp.json: {tail(token_text)}",
    )
    token.parent.mkdir(parents=True)
    token.write_text("token\n")
    token_code, token_text = run(base)
    case(
        lambda: token_code == 0 and missing not in token_text and "cannot be checked" not in token_text,
        f"a regular token file ends the warning: {tail(token_text)}",
    )
    token.unlink()

    _omp_rule_grammar_cases(ctx, edit_list)


def _omp_rule_grammar_cases(ctx: _OmpCtx, edit_list: list[str]) -> None:
    """`render_rule` closed-grammar acceptance and refusal cases, plus subdirectory rule refusal."""
    omp = _adapter()
    case, fresh, run, base, profile, tail = ctx.case, ctx.fresh, ctx.run, ctx.base, ctx.profile, ctx.tail
    rule_head = _ic().RULE_HEAD
    forms = _rule_grammar_forms()
    p = base / "form.md"
    refusals: dict[str | bytes, str] = {}

    def renders(text: str | bytes) -> object:
        data = text if isinstance(text, bytes) else text.encode()
        p.write_bytes(data)
        try:
            out = omp.render_rule(p, p.read_bytes())
        except HarnessError as e:
            refusals[text] = str(e)
            return False
        except (OSError, ValueError, LookupError, TypeError, AttributeError, RuntimeError) as e:
            return type(e).__name__
        source, out_lines = data.split(b"\n"), out.split(b"\n")
        close = next(i for i, row in enumerate(source[1:], 1) if row in (b"---", b"---\r"))
        paths = [
            jsonio.loads(row[len(b"paths: ") :].rstrip(b"\r").decode(), where="paths", top=object)
            for row in source[1:close]
            if row.startswith(b"paths: ")
        ]
        n = len(paths)
        try:
            if (
                out_lines[0] == b"---"
                and out_lines[n + 2 :] == source[close:]
                and all(row.startswith(b"globs: ") for row in out_lines[1 : n + 1])
                and [
                    jsonio.loads(row[len(b"globs: ") :].decode(), where="globs", top=object)
                    for row in out_lines[1 : n + 1]
                ]
                == paths
                and out_lines[n + 1].startswith(b"description: ")
            ):
                return jsonio.loads(
                    out_lines[n + 1][len(b"description: ") :].decode(), where="description", top=object
                )
        except ValueError, HarnessError:
            pass
        return f"not the rendered form: {out!r}"

    wrong = [label for label, text, want in forms if renders(text) != want]
    case(
        lambda: not wrong,
        f"the renderer takes the rule grammar, {sum(bool(w) for _, _, w in forms)} forms, each written with "
        f"its globs and its description as JSON, and refuses each of the "
        f"{sum(not w for _, _, w in forms)} other forms: wrong {wrong}",
    )
    unnamed = [
        label
        for label, text, ok in forms
        if not ok and not re.match(re.escape(str(p)) + r":\d+: ", refusals.get(text, ""))
    ]
    line_map = {
        label: refusals.get(text, "").removeprefix(f"{p}:").split(":")[0]
        for label, text, _ in forms
        if label in ("no valid UTF-8", "no description")
    }
    case(
        lambda: not unnamed and line_map == {"no valid UTF-8": "5", "no description": "3"},
        f"each refusal of a form names the file and the line: unnamed {unnamed}, lines {line_map}",
    )

    for label, text in (
        ("no description", '---\npaths: ["**/*.x"]\n---\nbody\n'),
        ("no frontmatter", "body\n"),
        ("an empty description", '---\npaths: ["**/*.x"]\ndescription: ""\n---\nbody\n'),
        ("a description below its frontmatter", '---\npaths: ["**/*.x"]\n---\ndescription: x\n'),
    ):
        base2, _, tree2 = fresh(["rules/x.md"])
        (tree2 / "rules" / "x.md").write_text(text)
        code2, out = run(base2, "--apply")
        case(
            lambda: (
                code2 == 2
                and "Traceback" not in out
                and str(tree2 / "rules" / "x.md") in out
                and "description" in out
                and not (base2 / "omp").exists()
                and not (base2 / "opencode" / "opencode.jsonc").exists()
            ),
            f"a rule source with {label} exits 2, names it, and writes nothing: {code2}, {tail(out)}",
        )
    for rel in ("rules/sub/x.md", "rules/a/b/x.md"):
        base2, _, tree2 = fresh([rel])
        (tree2 / rel).write_text(rule_head + "body\n")
        code2, out = run(base2, "--apply")
        case(
            lambda: (
                code2 == 2
                and "Traceback" not in out
                and str(tree2 / rel) in out
                and "subdirectory" in out
                and not (base2 / "omp").exists()
                and not (base2 / "opencode" / "opencode.jsonc").exists()
                and not (base2 / "home" / ".claude" / "rules").exists()
            ),
            f"a rule source in a subdirectory of rules/, {rel}, exits 2, names it, and writes nothing: "
            f"{code2}, {tail(out)}",
        )
    case(
        lambda: profile.home + "/.claude/hooks/**" in edit_list and profile.home + "/.config/**" in edit_list,
        f"the edit list holds ~/.claude/hooks/** and ~/.config/**: {edit_list[:3]}",
    )
    case(
        lambda: not (base / ".omp").exists() and not (base / "home" / ".omp").exists(),
        "with PI_CODING_AGENT_DIR set, nothing is written to ~/.omp or to a project .omp/",
    )


def _omp_patterns_and_chains_cases(ctx: _OmpCtx, permissions: dict[str, JsonValue]) -> None:
    """`bash.patterns`, OpenCode parity, `config_chains`, `same_model`, and fallback chains."""
    omp, opencode = _adapter(), _opencode()
    case, fresh, run, agent, tail = ctx.case, ctx.fresh, ctx.run, ctx.agent, ctx.tail
    signals = [{"match": "kill *", "approval": "prompt"}, {"match": "pkill *", "approval": "prompt"}]
    expected = [
        pattern
        for action, approval in (("deny", "deny"), ("ask", "prompt"), ("allow", "allow"))
        for pattern in [
            *(
                {"match": r[len("Bash(") : -1], "approval": approval}
                for r in _as_str_list(permissions[action])
                if r.startswith("Bash(")
            ),
            *(signals if action == "ask" else []),
        ]
    ]

    def rendered() -> list[JsonValue] | str:
        try:
            patterns = _as_dict(omp_config(agent / omp.OVERLAY)["bash"])["patterns"]
            return cast("list[JsonValue]", patterns) if isinstance(patterns, list) else str(patterns)
        except (OSError, ValueError, KeyError, TypeError) as e:
            return f"no patterns: {type(e).__name__}: {e}"

    got = rendered()
    first = (
        next((i for i, (g, e) in enumerate(zip(got, expected, strict=False)) if g != e), None)
        if isinstance(got, list)
        else 0
    )
    case(
        lambda: got == expected and len(expected) > 300,
        f"bash.patterns is the template's Bash entries, entry by entry: {len(got)} rendered, "
        f"{len(expected)} in the template, first difference at {first}",
    )

    emitted, _, _ = opencode.collect_rules()
    oc = {a: sum(1 for _, x in emitted["bash"] if x == a) for a in ("deny", "ask")}
    counted = {
        a: sum(1 for p in got if isinstance(p, dict) and p.get("approval") == b)
        for a, b in (("deny", "deny"), ("ask", "prompt"))
    }
    case(
        lambda: counted == oc,
        f"the deny and prompt counts equal the OpenCode block's bash deny and ask counts: oh-my-pi "
        f"{counted}, OpenCode {oc}",
    )

    def suffix() -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
        return omp.bash_patterns(
            {
                "deny": ["Bash(npm run:*)", "Bash(ls *)", "Read(//x)"],
                "ask": ["Bash(git:*)"],
                "allow": ["Bash(git status)", "Bash", "Bashful"],
            }
        )

    case(
        lambda: (
            suffix()
            == (
                [
                    ("npm run*", "deny"),
                    ("ls *", "deny"),
                    ("git*", "prompt"),
                    ("kill *", "prompt"),
                    ("pkill *", "prompt"),
                    ("git status", "allow"),
                    ("*", "allow"),
                ],
                [("Bash(npm run:*)", "npm run*"), ("Bash(git:*)", "git*"), ("Bash", "*")],
            )
        ),
        "a `:*` suffix renders to the glob of the same prefix, a bare Bash to *, and each is listed; "
        "`kill *` and `pkill *` prompt after the asks",
    )

    omp_agent_cases(case, fresh, run, agent)

    config_yml = (
        "theme:\n  dark: titanium\nretry:\n  maxRetries: 3\n  fallbackChains:\n"
        "    provider-b/medium-model:\n      - other/medium-model\n"
        '    "provider-a/large-model":\n      - provider-c/other-model\n'
        "    provider-c/other-model:\n    provider-d/small-model: []\n"
        "    default:\n      - other/medium-model\nmodelRoles: {}\n"
    )
    parsed = omp.config_chains(config_yml)
    case(
        lambda: (
            parsed
            == {
                "provider-b/medium-model": ["other/medium-model"],
                "provider-a/large-model": ["provider-c/other-model"],
                "provider-c/other-model": [],
                "provider-d/small-model": [],
                "default": ["other/medium-model"],
            }
        ),
        f"config_chains reads retry.fallbackChains via YAML, quoted keys and inline [] too: {parsed}",
    )
    escaped = omp.config_chains(
        'retry:\n  fallbackChains:\n    "p/\\u0065scaped":\n      - "q/\\u006dodel"\n'
    )
    case(
        lambda: escaped == {"p/escaped": ["q/model"]},
        f"config_chains reads a double-quoted key and selector as JSON strings, escapes too: {escaped}",
    )
    for model, chain, want in (
        ("p/m", ["q/m"], True),
        ("p/m", ["q/m:high", "r/*"], True),
        ("p/m", ["p/m"], False),
        ("p/m", ["q/n"], False),
        ("p/m", ["q/m", "q/n"], False),
        ("p/m", [], False),
        ("local/org/m", ["other/org/m"], True),
    ):
        case(
            lambda: omp.same_model(model, chain) == want,
            f"same_model({model!r}, {chain!r}) is {want}: {omp.same_model(model, chain)}",
        )
    base, _, _ = fresh()
    (base / "omp").mkdir(parents=True, exist_ok=True)
    (base / "omp" / "config.yml").write_text(config_yml)
    code, text = run(base, "--apply")
    try:
        chains: object = _as_dict(omp_config(base / "omp" / omp.OVERLAY)["retry"])["fallbackChains"]
    except (OSError, ValueError, KeyError, TypeError) as e:
        chains = f"{type(e).__name__}: {e}"
    case(
        lambda: (
            code == 0
            and chains
            == {"provider-a/large-model": [], "provider-c/other-model": [], "provider-d/small-model": []}
            and (base / "omp" / "config.yml").read_text() == config_yml
        ),
        f"with a config.yml chain that only switches the provider, the overlay leaves that model's chain to "
        f"config.yml and leaves config.yml unchanged: {code}, {chains}, {tail(text)}",
    )

    base, _, _ = fresh()
    code, text = run(base, "--apply", extra_env={"PI_CODING_AGENT_DIR": None})
    case(
        lambda: code == 0 and (base / "home" / ".omp" / "agent" / omp.OVERLAY).is_file(),
        f"with no PI_CODING_AGENT_DIR, the overlay goes to ~/.omp/agent: {code}, {tail(text)}",
    )


def _agent_differences(
    src: pathlib.Path,
    agent: pathlib.Path,
    tables: profile_module.ModelTables,
    omp: _OmpAdapter,
    seat: profile_module.Seat | None = None,
) -> list[str]:
    """Each difference of the rendered agent of `src`, or of its council seat `seat`, from its contract."""
    names = {
        "read": "read",
        "edit": "edit",
        "write": "write",
        "grep": "grep",
        "glob": "glob",
        "shell": "bash",
        "agent": "task",
        "web_search": "web_search",
        "web_fetch": "read",
    }
    fm = frontmatter.parse_file(src)
    meta = fm.meta
    name = seat.name if seat else src.stem
    try:
        head, rest = omp_head((agent / "agents" / f"{name}.md").read_text())
    except OSError as e:
        return [f"{type(e).__name__}: {e}"]
    meta_tools = _as_str_list(meta["tools"])
    tools = list(
        dict.fromkeys(names.get(t) or "mcp__kaimon_" + t.removeprefix("mcp/kaimon/") for t in meta_tools)
    )
    want: dict[str, object] = {"name": name, "description": meta["description"], "tools": tools}
    tier = meta.get("model")
    model = profile_module.agent_model(src.stem, tier if isinstance(tier, str) else None, tables, src)
    if seat:
        want["description"] = profile_module.council_description(src.stem, seat, "oh-my-pi")
        model = seat.model
    if model is not None:
        want["model"] = model
    if (effort := profile_module.agent_effort(name, model, tables)) in omp.THINKING_LEVELS:
        want["thinking-level"] = effort
    meta_skills = _as_str_list(meta["skills"]) if "skills" in meta else []
    if "skills" in meta:
        want["autoloadSkills"] = meta["skills"]
    worktree = meta.get("isolation") == "worktree" or "isolation" in fm.body
    council = src.stem in tables.councils
    opens = re.search(r"(?i)open the pull request", fm.body) is not None
    uses = (
        bool(meta_skills)
        or "agent" in meta_tools
        or "shell" in meta_tools
        or worktree
        or council
        or "write" in meta_tools
        or opens
    )
    body = frontends.relocate(
        fm.body.lstrip("\n").replace("mcp__kaimon__", "mcp__kaimon_").encode(), str(agent)
    ).decode()
    under = rest.removesuffix(body)
    comment = f"<!-- Generated by `harness install` from agents/{src.name} of the harness repository."
    return [
        d
        for d, bad in (
            (f"the frontmatter {head} is not {want}", head != want),
            ("no generated-by comment naming its source in agents/", comment not in under),
            ("the body is not the source's", not rest.endswith(body) or not fm.body.strip()),
            (
                "an Under oh-my-pi section where no mechanism is used, or none where one is",
                ("## Under oh-my-pi" in under) != uses,
            ),
            ("no council rule", council and "critics here, `1a`" not in under),
            (
                "no skills rule naming each skill",
                any(
                    f"`{s}` skill" not in under and f"`{s}`," not in under and f"`{s}` and" not in under
                    for s in meta_skills
                ),
            ),
            (
                "no `harness worktree add` rule for isolation: worktree",
                worktree and ("Nothing makes a worktree" not in under or "harness worktree add" not in under),
            ),
            ("no `task` rule for the agent tool", "agent" in meta_tools and "`task` tool" not in under),
            ("no `timeout` rule for the shell tool", "shell" in meta_tools and "`timeout`" not in under),
            ("no approval rule for the shell tool", "shell" in meta_tools and "needs approval" not in under),
            ("no `agent://` rule for the write tool", "write" in meta_tools and "`agent://" not in under),
            ("no rule that hands `gh pr create` to the caller", opens != ("gh pr create" in under)),
            ("a Kaimon tool named as Claude Code names it, not as oh-my-pi does", "mcp__kaimon__" in rest),
        )
        if bad
    ]


def omp_agent_cases(case: _CaseFn, fresh: _FreshFn, run: _RunFn, agent: pathlib.Path) -> None:
    """The agents, the model roles and mcp.json of oh-my-pi; `agent` is the agent directory of an
    --apply with examples/models.toml, and `case`, `fresh` and `run` are those of omp_cases."""
    omp = _adapter()
    tables = omp.load_models(REPO / "examples" / "models.toml")
    sources = sorted((REPO / "agents").glob("*.md"))
    seats = {s.name: (a, s) for a, council in tables.councils.items() for s in council}

    rendered = sorted(p.name for p in (agent / "agents").glob("*.md")) if (agent / "agents").is_dir() else []
    case(
        lambda: (
            rendered == sorted([s.name for s in sources] + [f"{s}.md" for s in seats])
            and len(sources) == 24
            and seats
        ),
        f"--apply renders one oh-my-pi agent per agent of agents/, 24, and one per council seat: {rendered}",
    )
    case(
        lambda: (
            {s.stem: _agent_differences(s, agent, tables, omp) for s in sources}
            == {s.stem: [] for s in sources}
        ),
        "each of the 24 agents has its name, its description, its tools mapped by the table, its model and "
        "its effort as thinking-level from [omp], its skills as autoloadSkills, and its body, with an Under "
        "oh-my-pi section where it uses a Claude Code mechanism: "
        + "; ".join(
            f"{s.stem} {_agent_differences(s, agent, tables, omp)}"
            for s in sources
            if _agent_differences(s, agent, tables, omp)
        )[:1500],
    )
    named = [s.stem for s in sources if "mcp__kaimon__" in s.read_text()]
    case(
        lambda: (
            named != []
            and all(
                "mcp__kaimon_ex" in (agent / "agents" / f"{n}.md").read_text()
                and "mcp__kaimon__" not in (agent / "agents" / f"{n}.md").read_text()
                for n in named
            )
        ),
        f"each body that names a Kaimon tool names it `mcp__kaimon_<tool>`, oh-my-pi's name: {named}",
    )
    by_stem = {s.stem: s for s in sources}
    case(
        lambda: all(_agent_differences(by_stem[a], agent, tables, omp, s) == [] for a, s in seats.values()),
        "each council seat is its agent with the seat's name, model and description, and the agent's body: "
        + "; ".join(
            f"{s.name} {_agent_differences(by_stem[a], agent, tables, omp, s)}"
            for a, s in seats.values()
            if _agent_differences(by_stem[a], agent, tables, omp, s)
        )[:1500],
    )
    councils = tables.councils
    verify = [s.name for council in councils.values() for s in council if s.verify]
    rendered_agents = agent / "agents"
    case(
        lambda: (
            len(verify) == len(councils) > 0
            and all("judges each verify round" in (rendered_agents / f"{v}.md").read_text() for v in verify)
        ),
        f"each council's verify seat's description says that it judges each verify round: {verify}",
    )
    _omp_roles_and_models_refusals(case, fresh, run, agent, tables)
    _omp_mcp_and_agent_refusals(case, fresh, run, agent, tables)


def _omp_roles_and_models_refusals(
    case: _CaseFn,
    fresh: _FreshFn,
    run: _RunFn,
    agent: pathlib.Path,
    tables: profile_module.ModelTables,
) -> None:
    """`modelRoles`, `fallbackChains`, and bad `models.toml` refusal cases."""
    omp = _adapter()
    tail = _ic().Scratch(lambda _ok, _label: None, ".").tail
    try:
        roles: object = omp_config(agent / omp.OVERLAY).get("modelRoles")
    except (OSError, ValueError) as e:
        roles = f"{type(e).__name__}: {e}"
    case(
        lambda: roles == {"default": tables.tiers["medium"]},
        f"the overlay's modelRoles holds the default on the medium tier's model: {roles}",
    )
    named_models = {
        jsonio.loads(m, where="model", top=str)
        for p in (agent / "agents").glob("*.md")
        for m in re.findall(r"(?m)^model: (\".*\")$", p.read_text())
    }
    try:
        retry_obj = omp_config(agent / omp.OVERLAY).get("retry", {})
        chains: object = _as_dict(retry_obj).get("fallbackChains") if isinstance(retry_obj, dict) else None
    except (OSError, ValueError, TypeError) as e:
        chains = f"{type(e).__name__}: {e}"
    case(
        lambda: (
            len(named_models) > 1
            and chains == {m: [] for m in omp.agent_models(tables)}
            and named_models <= set(omp.agent_models(tables))
        ),
        "the overlay gives each model of an agent or a seat, and only those, an empty fallback chain: "
        f"{chains}, {sorted(named_models)}",
    )
    example = (REPO / "examples" / "models.toml").read_text()
    shared_small, omp_small = 'small = "provider-b/small-model"\n', 'small = "provider-d/small-model"\n'
    at = example.index("[models]\n") + len("[models]\n")
    for label, text, word in (
        ("no small tier", example.replace(shared_small, "", 1).replace(omp_small, "", 1), "small"),
        ("no shared tables and no [omp]", example[: example.index("# --- The tables")], "large"),
        ("a tier that is a number", example.replace(omp_small, "small = 5\n", 1), "small"),
        ("a blank tier", example.replace(omp_small, 'small = " "\n', 1), "small"),
        ("a key that is no tier", example[:at] + 'gpt = "provider-c/other-model"\n' + example[at:], "gpt"),
        ("a tier directly in [omp]", example + '\n[omp]\nlarge = "p/m"\n', "[omp.models]"),
        ("a tier at the top level", 'large = "p/m"\n' + example, "[models]"),
        ("an unknown top-level table", example + '\n[modles]\nlarge = "p/m"\n', "modles"),
        ("a council keyed by no agent", example + "\n[councils.nosuch]\n", "councils.nosuch"),
    ):
        base2, _, _ = fresh()
        models_file = base2 / "models.toml"
        models_file.write_text(text)
        code2, out = run(base2, "--apply", models=models_file)
        case(
            lambda: (
                code2 == 2
                and "Traceback" not in out
                and str(models_file) in out
                and word in out
                and not (base2 / "omp").exists()
                and not (base2 / "opencode" / "opencode.jsonc").exists()
            ),
            f"a models.toml with {label} exits 2, names the file and {word}, and writes nothing: "
            f"{code2}, {tail(out)}",
        )


def _omp_mcp_and_agent_refusals(
    case: _CaseFn,
    fresh: _FreshFn,
    run: _RunFn,
    agent: pathlib.Path,
    tables: profile_module.ModelTables,
) -> None:
    """`mcp.json`, Kaimon timeout, bad agent frontmatter refusals, and EXTRA agents."""
    omp = _adapter()
    url, token = "http://127.0.0.1:2828/", "~/.config/kaimon/auth-token"
    want = {
        "mcpServers": {
            "kaimon": {
                "type": "http",
                "url": url,
                "timeout": 300000,
                "headers": {"Authorization": f"!printf 'Bearer %s' \"$(cat {token})\""},
            }
        }
    }
    try:
        mcp: object = _json_obj((agent / "mcp.json").read_text(), "mcp.json")
    except (OSError, ValueError, HarnessError, TypeError) as e:
        mcp = f"{type(e).__name__}: {e}"
    oc = (REPO / "adapters" / "opencode" / "opencode.jsonc").read_text()
    case(
        lambda: mcp == want and f'"url": "{url}"' in oc and f"{{file:{token}}}" in oc,
        "mcp.json holds the Kaimon entry alone, over HTTP, with the URL and the token file of "
        f"opencode.jsonc: {mcp}",
    )
    lean_prof = profile_module.Profile(
        home="/h",
        harness="/h/Harness",
        memory_project="-h",
        tree_agents="/t",
        org=("example-org",),
        repository_roots=("/r",),
        leak=("example-user",),
        autocommit_branch="main",
        lean_project="/h/Research/ExampleFormal",
    )
    lean_mcp = _json_obj(omp.render_mcp(lean_prof), "mcp.json")
    want_lean_mcp: dict[str, object] = {
        "command": "/h/.local/bin/lean-lsp-mcp",
        "args": [],
        "env": {"LEAN_PROJECT_PATH": "/h/Research/ExampleFormal"},
    }
    servers = _as_dict(lean_mcp["mcpServers"]) if "mcpServers" in lean_mcp else {}
    lean_ok = servers.get("lean-lsp") == want_lean_mcp and "kaimon" in servers
    case(
        lambda: lean_ok,
        f"render_mcp adds lean-lsp alongside kaimon when lean_project is set: {lean_mcp}",
    )
    promote = [
        re.findall(
            r"(?:<key>KAIMON_GATE_PROMOTE_AFTER</key>\s*<string>|^Environment=KAIMON_GATE_PROMOTE_AFTER=)(\d+)",
            (REPO / unit).read_text(),
            re.MULTILINE,
        )
        for unit in ("launchagents/kaimon.plist", "systemd/kaimon.service")
    ]
    case(
        lambda: (
            promote[0] == promote[1]
            and len(promote[0]) == 1
            and int(promote[0][0]) * 1000 < omp.KAIMON_TIMEOUT_MS
        ),
        f"the KAIMON_GATE_PROMOTE_AFTER of kaimon.plist and kaimon.service, {promote}, is one value in "
        f"seconds below the request timeout of {omp.KAIMON_TIMEOUT_MS} ms",
    )
    try:
        config: dict[str, object] = dict(omp_config(agent / omp.OVERLAY))
    except (OSError, ValueError) as e:
        config = {"error": str(e)}
    case(
        lambda: (
            "enabledProviders" not in config and "disabledProviders" not in config and "error" not in config
        ),
        f"the overlay opts no foreign source in, so ~/.claude.json is not imported: {sorted(config)}",
    )

    scratch = agent.parent / "omp-sources"
    scratch.mkdir(exist_ok=True)
    head = '---\nname: {name}\nmodel: {model}\ndescription: "d"\ntools:\n  - read\n  - {tool}\n---\nbody\n'
    for label, name, model, tool, words in (
        ("an unmapped tool", "x", "large", "Frobnicate", ["Frobnicate"]),
        ("a tool of another MCP server", "x", "large", "mcp/github/get_issue", ["mcp/github/get_issue"]),
        ("a Kaimon wildcard", "x", "large", "mcp/kaimon/*", ["mcp/kaimon/*"]),
        ("an unknown tier", "x", "nosuch", "shell", ["nosuch"]),
        ("the reserved name main", "main", "large", "shell", ["main"]),
        ("the reserved name Sub", "Sub", "large", "shell", ["Sub"]),
        ("a name that is not its file name", "y", "large", "shell", ["'y'", "'x'"]),
    ):
        src = scratch / ("x.md" if name == "y" else f"{name}.md")
        src.write_text(head.format(name=name, model=model, tool=tool))
        try:
            omp.render_agent(src, tables)
            refusal: str | None = None
        except HarnessError as e:
            refusal = str(e)
        except (OSError, ValueError, LookupError, TypeError, AttributeError, RuntimeError) as e:
            refusal = f"crash {type(e).__name__}: {e}"
        case(
            lambda: (
                refusal is not None
                and not refusal.startswith("crash")
                and str(src) in refusal
                and all(w in refusal for w in words)
            ),
            f"an agent with {label} exits 2 and names the file and {words}: {refusal}",
        )
        src.unlink()

    base2, _, _ = fresh()
    run(base2, "--apply")
    stale, other = base2 / "omp" / "agents" / "old.md", base2 / "omp" / "agents" / "notes.txt"
    for f in (stale, other):
        f.write_text("---\nname: old\ndescription: d\n---\n")
    code2, out = run(base2)
    case(
        lambda: (
            code2 == 0
            and f"EXTRA: {stale} " in out
            and f"rm '{stale}'" in out
            and stale.is_file()
            and f"EXTRA: {other} " not in out
            and "julia-builder.md is installed" not in out
        ),
        "an installed oh-my-pi agent with no source is EXTRA, with its removal, and the rendered agents "
        f"and a file of another suffix are not: {code2}, "
        f"{[row for row in out.splitlines() if 'EXTRA' in row]}",
    )
