"""The cases of `adapters/opencode/adapter.py`: agent porting, model tables, permission block and
guard list generation, skill links, providers, and OpenCode's layer of `harness install` end to end
on scratch HOMEs."""

import argparse
import contextlib
import dataclasses
import importlib
import io
import json
import os
import pathlib
import re
import tempfile
import tomllib
import types
from collections.abc import Callable, Iterable, Mapping
from typing import Protocol, cast
from unittest import mock

from harness import REPO, HarnessError, cli, frontends, install, install_cases as ic_module, jsonio, providers
from harness import profile as profile_module
from harness import sources as sources_module
from harness.jsonio import JsonValue

SOURCE = REPO / "adapters" / "opencode"
FIXTURES = SOURCE / "fixtures"
SETTINGS = REPO / "settings" / "settings.proposal.json"

type _CheckFn = Callable[[object, str], object]
type _CaseFn = Callable[[Callable[[], object], str], None]
type _Emitted = dict[str, list[tuple[str, str]]]
type _Dropped = list[tuple[str, str, str]]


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

    @staticmethod
    def mode(path: pathlib.Path) -> int: ...


class _InstallCasesModule(Protocol):
    Scratch: Callable[[_CheckFn, str | pathlib.Path], _Scratch]

    def scratch_profile(
        self, path: pathlib.Path, tree: str | pathlib.Path | None, raw: str | None = None
    ) -> pathlib.Path: ...


class _InstallModule(Protocol):
    def cmd_install(self, args: argparse.Namespace) -> int: ...


class _CliModule(Protocol):
    def main(self, argv: list[str] | None = None) -> int: ...


class _YamlModule(Protocol):
    def safe_load(self, stream: str) -> object: ...


class _PlanResult(Protocol):
    files: list[tuple[object, ...]]
    extra: list[str]


class _OpenCodeAdapter(Protocol):
    NAME: str
    SOURCE: pathlib.Path
    SETTINGS: pathlib.Path
    ENV_LINE: str

    def load_models(self, path: str | pathlib.Path) -> profile_module.ModelTables: ...
    def preamble(
        self, name: str, meta: Mapping[str, object], body: str, models: profile_module.ModelTables
    ) -> str: ...
    def port(
        self,
        path: str | pathlib.Path,
        models: profile_module.ModelTables,
        root: str = "~/.config/opencode",
    ) -> list[tuple[str, str]]: ...
    def render_agents(
        self,
        source_dir: str | pathlib.Path,
        models: profile_module.ModelTables,
        root: str = "~/.config/opencode",
    ) -> list[tuple[str, str]]: ...
    def collect_rules(
        self, settings: pathlib.Path = ...
    ) -> tuple[_Emitted, _Dropped, dict[str, JsonValue]]: ...
    def render_block(self, emitted: _Emitted) -> str: ...
    def guard(self, emitted: _Emitted) -> str: ...
    def report(self, emitted: _Emitted, dropped: _Dropped, permissions: dict[str, JsonValue]) -> str: ...
    def permission_files(
        self, emitted: _Emitted, source: pathlib.Path = ...
    ) -> list[tuple[pathlib.Path, str, str]]: ...
    def skill_links(self, home: pathlib.Path, *, apply: bool) -> list[tuple[str, str, int]]: ...
    def context_providers(self, models: profile_module.ModelTables) -> dict[str, object]: ...
    def render_plugin(self, path: pathlib.Path) -> bytes: ...
    def with_lean_mcp(self, text: str, profile: profile_module.Profile) -> str: ...
    def with_models(self, text: str, models: profile_module.ModelTables) -> str: ...
    def plan(self, ctx: types.SimpleNamespace | argparse.Namespace) -> _PlanResult: ...


class _OmpAdapter(Protocol):
    KAIMON_TIMEOUT_MS: int

    def under_omp(self, meta: Mapping[str, object], body: str, seats: int = 0) -> str: ...


def _adapter() -> _OpenCodeAdapter:
    return cast("_OpenCodeAdapter", frontends.adapter("opencode"))


def _omp() -> _OmpAdapter:
    return cast("_OmpAdapter", frontends.adapter("omp"))


def _ic() -> _InstallCasesModule:
    return cast("_InstallCasesModule", ic_module)


def _install() -> _InstallModule:
    return cast("_InstallModule", install)


def _cli() -> _CliModule:
    return cast("_CliModule", cli)


def _yaml() -> _YamlModule:
    return cast("_YamlModule", importlib.import_module("yaml"))


def _json_obj(text: str, where: str) -> dict[str, JsonValue]:
    value = jsonio.loads(text, where=where, top=object)
    if not isinstance(value, dict):
        raise TypeError(f"{where}: expected JSON object, got {type(value).__name__}")
    return value


def _as_dict(value: object) -> dict[str, JsonValue]:
    if not isinstance(value, dict):
        raise TypeError(f"expected dict, got {type(value).__name__}")
    return cast("dict[str, JsonValue]", value)


def _strip_jsonc(text: str) -> str:
    return re.sub(r"(?m)^\s*//.*$", "", text)


def _fail(check: _CheckFn, label: str) -> None:
    failed = False
    check(failed, label)


def selftest() -> tuple[int, int]:
    """The fixture agents, the permission fixtures and the skill links on a scratch home."""
    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  opencode: {label}")

    oc = _adapter()
    # The example's council is on an agent of agents/; the fixtures' council is on `critic`.
    example = oc.load_models(REPO / "examples" / "models.toml")
    models = dataclasses.replace(
        example,
        councils={
            "critic": (
                profile_module.Seat("critic-b", "provider-c/other-model"),
                profile_module.Seat("critic-c", "provider-b/medium-model"),
            )
        },
    )
    expected = _agent_fixture_cases(check, models)
    _model_table_cases(check, models)
    _permission_and_skill_link_cases(check)
    _provider_and_model_cases(check, models)
    _verify_and_shared_cases(check, models, expected)
    with tempfile.TemporaryDirectory() as tmp:
        install_cases(check, pathlib.Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        key_platform_cases(check, pathlib.Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        extra_fold_cases(check, pathlib.Path(tmp))
    return total, wrong


def extra_fold_cases(check: _CheckFn, tmp: pathlib.Path) -> None:
    """`EXTRA:` scanning folds case and NFC/NFD forms with `install.fold()` on macOS-style paths."""
    oc = _adapter()
    dest = tmp / "opencode"
    for sub in ("agents", "plugins", "rules", "skills/MY-SKILL"):
        (dest / sub).mkdir(parents=True)
    # Differently cased and NFD copies of planned entries must NOT be reported as EXTRA.
    folded_files = [
        dest / "agents" / "JUDGE.md",
        dest / "plugins" / "ENV.ts",
        dest / "rules" / "ALPHA.md",
        dest / "rules" / "cafe\u0301.md",
        dest / "skills" / "MY-SKILL" / "SKILL.md",
    ]
    for path in folded_files:
        path.write_text("installed\n", encoding="utf-8")
    stale = dest / "rules" / "stale.md"
    stale.write_text("stale\n", encoding="utf-8")

    agents_dir = tmp / "agents"
    agents_dir.mkdir()
    (agents_dir / "judge.md").write_text((FIXTURES / "agents" / "judge.md").read_text(), encoding="utf-8")
    models_path = tmp / "models.toml"
    models_path.write_text(
        '[models]\nlarge = "provider-a/large"\nmedium = "provider-b/medium"\nsmall = "provider-c/small"\n',
        encoding="utf-8",
    )
    ctx = argparse.Namespace(
        args=argparse.Namespace(profile=str(profile_module.DUMMY), force=False),
        profile=profile_module.load(profile_module.DUMMY),
        models=models_path,
        agents=agents_dir,
        plans={
            "claude": types.SimpleNamespace(
                rules=[
                    ("rules/alpha.md", tmp / "alpha.md", b"alpha\n"),
                    ("rules/caf\u00e9.md", tmp / "cafe.md", b"cafe\n"),
                ],
                shared=[
                    ("skills/build-part/SKILL.md", b"---\nname: build-part\n---\nbody\n", 0o644),
                    ("skills/my-skill/SKILL.md", b"---\nname: my-skill\n---\nbody\n", 0o644),
                ],
            )
        },
    )
    with mock.patch.dict(os.environ, OPENCODE_CONFIG_DIR=str(dest)):
        extra = oc.plan(ctx).extra
    joined = "\n".join(extra)
    check(
        f"EXTRA: {stale} " in joined
        and all(f"EXTRA: {p} " not in joined for p in folded_files)
        and f"EXTRA: {dest / 'skills' / 'MY-SKILL'} " not in joined,
        f"EXTRA scanning folds case and NFC/NFD paths while still flagging genuine extras: {extra}",
    )


def _agent_fixture_cases(check: _CheckFn, models: profile_module.ModelTables) -> dict[str, str]:
    """Fixture agents, effort precedence, YAML round-trip, council preambles, and seat clashes."""
    oc = _adapter()
    try:
        rendered = dict(oc.render_agents(FIXTURES / "agents", models))
    except HarnessError as e:
        rendered = {}
        _fail(check, f"the fixture agents render: {e}")
    expected = {p.stem: p.read_text() for p in (FIXTURES / "expected").glob("*.md")}
    check(sorted(rendered) == sorted(expected), f"the agents and the council copies: {sorted(rendered)}")
    for name in sorted(expected):
        what = {
            "bare": "the agent with no tools",
            "planner": "permissionMode: plan with Edit",
            "critic-b": "the council copy",
            "critic-c": "the council copy",
        }.get(name, "the fixture")
        check(rendered.get(name) == expected[name], f"{what} {name}.md")

    # One effort per agent, in oh-my-pi's order: a `variants` entry over a `reasoning_effort` entry
    # over the model's `model_variants` entry; a `reasoning_effort` level is reasoningEffort alone.
    for variants, reasoning, want in (
        ({}, {"judge": "max"}, ['reasoningEffort: "max"']),
        ({"judge": "low"}, {"judge": "max"}, ['variant: "low"']),
        ({}, {}, ['variant: "medium"']),
    ):
        tables = dataclasses.replace(models, variants=variants, reasoning_effort=reasoning)
        try:
            text = dict(oc.render_agents(FIXTURES / "agents", tables)).get("judge", "")
        except HarnessError as e:
            text = str(e)
        got = [
            line
            for line in text.split("\n---\n", 1)[0].splitlines()
            if line.startswith(("variant:", "reasoningEffort:"))
        ]
        check(got == want, f"one effort on the model with variant medium, {variants} {reasoning}: {got}")

    # Multiline and YAML-looking values must round trip as strings in the original header.
    yaml = _yaml()
    path = FIXTURES / "agents" / "judge.md"
    model = 'provider/model:1 # label\nsecond "line" \U0001f9ea'
    for key, effort in (
        ("variant", "yes"),
        ("reasoningEffort", "high\r\nnext\u2028line"),
    ):
        custom = dataclasses.replace(
            models,
            model_overrides={"judge": model},
            variants={"judge": effort} if key == "variant" else {},
            reasoning_effort={"judge": effort} if key == "reasoningEffort" else {},
        )
        ((_, agent),) = oc.port(path, custom)
        header, separator, prompt = agent.removeprefix("---\n").partition("\n---\n")
        baseline = expected["judge"].removeprefix("---\n").partition("\n---\n")[0]
        expected_header = _as_dict(yaml.safe_load(baseline))
        del expected_header["variant"]
        expected_header["model"] = model
        expected_header[key] = effort
        check(
            bool(separator)
            and frontends.generated_comment("judge") in prompt
            and yaml.safe_load(header) == expected_header,
            f"model and {key} are single YAML strings and preserve the rest of the header",
        )

    _council_preamble_and_clash_cases(check, models)
    return expected


def _council_preamble_and_clash_cases(check: _CheckFn, models: profile_module.ModelTables) -> None:
    """Council preamble seat counts, seat name clashes, and orphan council keys."""
    oc = _adapter()
    for seats, line in (
        (
            ["critic-b"],
            "- **Round 1 has two critics here, `1a` and `1b`**, each on a different model, and your probe "
            "directory is `round-1a/` or `round-1b/`. Judge as the text below says; the text names only "
            "two because Claude Code runs two.\n",
        ),
        (
            ["critic-b", "critic-c", "critic-d"],
            "- **Round 1 has four critics here, `1a`, `1b`, `1c` and `1d`**, each on a different model, and "
            "your probe directory is `round-1a/`, `round-1b/`, `round-1c/` or `round-1d/`. Judge as the text "
            "below says; the text names only two because Claude Code runs two.\n",
        ),
        (
            [f"critic-{c}" for c in "bcdefghi"],
            "- **Round 1 has nine critics here, `1a`, `1b`, `1c`, `1d`, `1e`, `1f`, `1g`, `1h` and `1i`**, "
            "each on a different model, and your probe directory is `round-1a/`, `round-1b/`, `round-1c/`, "
            "`round-1d/`, `round-1e/`, `round-1f/`, `round-1g/`, `round-1h/` or `round-1i/`. Judge as the "
            "text below says; the text names only two because Claude Code runs two.\n",
        ),
    ):
        council = dataclasses.replace(
            models,
            councils={"critic": tuple(profile_module.Seat(s, "provider-c/other-model") for s in seats)},
        )
        try:
            ported = oc.port(FIXTURES / "agents" / "critic.md", council)
        except HarnessError as e:
            ported = [("error", str(e))]
        check(
            [n for n, _ in ported] == ["critic", *seats] and all(line in t for _, t in ported),
            f"a council of {len(seats)} seat(s): {line.strip()}",
        )

    with tempfile.TemporaryDirectory() as tmp:
        clash = pathlib.Path(tmp) / "agents"
        clash.mkdir()
        for name in ("critic", "critic-b"):
            (clash / f"{name}.md").write_text((FIXTURES / "agents" / "critic.md").read_text())
        try:
            oc.render_agents(clash, models)
            _fail(check, "a seat with the name of a source agent exits 2")
        except HarnessError as e:
            check(
                "councils.critic" in str(e) and str(clash / "critic-b.md") in str(e),
                f"a seat with the name of a source agent exits 2: {e}",
            )
        for key in ("nosuch",):
            orphan = dataclasses.replace(
                models, councils={key: (profile_module.Seat("seat-x", "provider-c/other-model"),)}
            )
            try:
                oc.render_agents(FIXTURES / "agents", orphan)
                _fail(check, f"a council keyed by {key}, an agent with no source, exits 2")
            except HarnessError as e:
                check(
                    str(models.path) in str(e)
                    and f"councils.{key}" in str(e)
                    and str(FIXTURES / "agents") in str(e),
                    f"a council keyed by {key}, an agent with no source, exits 2: {e}",
                )


def _model_table_cases(check: _CheckFn, models: profile_module.ModelTables) -> None:
    """Unknown tier, invalid `models.toml` tables, eight-seat council, overrides, and lookup order."""
    oc = _adapter()
    bad_cases: list[tuple[str | None, str, tuple[str, ...]]] = [
        (None, "a missing models.toml", ()),
        ("[claude]\n[modles]\n", "an unknown top-level table", ("modles",)),
        ("[opencode.modles]\n", "an unknown sub-table", ()),
        ("[opencode\nmodels = 1\n", "a malformed models.toml", ()),
        ('[opencode]\nmodels = "x"\n', "a sub-table that is a string", ()),
        ('[opencode]\ncouncils = "x"\n', "councils that is a string", ()),
        ("[opencode.models.large]\nx = 1\n", "a tier that maps to a table", ()),
        ("[opencode.councils]\ncritic = []\n", "a council with no seat", ("councils.critic",)),
        (
            "[opencode.councils]\ncritic = [\n"
            + "".join(f'  {{ name = "s{i}", model = "m" }},\n' for i in range(9))
            + "]\n",
            "a council of nine seats",
            ("councils.critic",),
        ),
        (
            '[opencode.councils]\ncritic = [{ name = "s", model = "m" }]\n'
            'judge = [{ name = "s", model = "n" }]\n',
            "a seat name in a second council",
            ("councils.critic", "councils.judge"),
        ),
        (
            '[opencode.councils]\ncritic = [{ name = "s", model = "m" }, { name = "s", model = "n" }]\n',
            "a seat name twice in one council",
            ("councils.critic",),
        ),
        (
            '[opencode.councils]\ncritic = [{ name = "s", model = "m", verify = true }, '
            '{ name = "t", model = "n", verify = true }]\n',
            "two verify seats in one council",
            ("councils.critic", "verify"),
        ),
        (
            '[opencode.councils]\ncritic = [{ name = "s", model = "m", verify = "yes" }]\n',
            "a verify that is not true or false",
            ("councils.critic", "verify"),
        ),
        (
            '[opencode.councils]\ncritic = [{ name = "s", model = "m", weight = 1 }]\n',
            "a seat with another key",
            ("councils.critic",),
        ),
        (
            '[opencode.context_limits]\n"p/m" = "100k"\n',
            "a context limit that is a string",
            ("context_limits",),
        ),
        ('[opencode.context_limits]\n"p/m" = 0\n', "a context limit of zero", ("context_limits",)),
        ('[opencode]\nlarge = "p/m"\n', "a tier directly in [opencode]", ("[opencode.models]",)),
        *(
            (
                f'[opencode.councils]\ncritic = [{{ name = {v}, model = "m" }}]\n',
                f"a seat whose name is {label}",
                ("councils.critic", "name"),
            )
            for v, label in (
                ("5", "a number"),
                ("true", "a boolean"),
                ('["s"]', "a list"),
                ("{ x = 1 }", "a table"),
            )
        ),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        bad = pathlib.Path(tmp) / "unknown-tier.md"
        bad.write_text('---\nname: x\nmodel: nosuch\ndescription: "d"\n---\nbody\n')
        try:
            oc.port(bad, models)
            _fail(check, "an unknown tier exits 2")
        except HarnessError as e:
            check(str(bad) in str(e) and "'nosuch'" in str(e), f"an unknown tier exits 2: {e}")
        path = pathlib.Path(tmp) / "models.toml"
        for text, label, names in bad_cases:
            if text is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(text)
            try:
                oc.load_models(path)
                _fail(check, f"{label} exits 2")
            except HarnessError as e:
                check(str(path) in str(e) and all(n in str(e) for n in names), f"{label} exits 2: {e}")
        path.write_text(
            "[opencode.councils]\ncritic = [\n"
            + "".join(f'  {{ name = "s{i}", model = "m" }},\n' for i in range(8))
            + "]\n"
        )
        try:
            check(len(oc.load_models(path).councils["critic"]) == 8, "a council of eight seats loads")
        except HarnessError as e:
            _fail(check, f"a council of eight seats loads: {e}")
        path.write_text(
            '[models]\nlarge = "a/l"\nsmall = "a/s"\n[variants]\njudge = "high"\n'
            '[opencode.models]\nsmall = "b/s"\n[omp.variants]\njudge = "low"\n'
        )
        try:
            oc_tables = oc.load_models(path)
            omp_tables = profile_module.model_tables(path, "omp")
            check(
                oc_tables.tiers == {"large": "a/l", "small": "b/s"}
                and oc_tables.variants == {"judge": "high"}
                and omp_tables.tiers == {"large": "a/l", "small": "a/s"}
                and omp_tables.variants == {"judge": "low"},
                "the shared tables hold for both frontends, and each frontend's key replaces the shared one "
                "for it alone",
            )
        except HarnessError as e:
            _fail(check, f"the shared tables with a frontend's override load: {e}")

    # The lookup order of models.toml: --models, then $RESEARCH_HARNESS_MODELS, then the profile's directory.
    saved = os.environ.pop("RESEARCH_HARNESS_MODELS", None)
    try:
        bare = argparse.Namespace(models=None, profile="/p/profile.toml")
        flag = argparse.Namespace(models="/m/flag.toml", profile="/p/profile.toml")
        order = [profile_module.models_path(bare)]
        os.environ["RESEARCH_HARNESS_MODELS"] = "/m/env.toml"
        order += [profile_module.models_path(bare), profile_module.models_path(flag)]
    finally:
        os.environ.pop("RESEARCH_HARNESS_MODELS", None)
        if saved is not None:
            os.environ["RESEARCH_HARNESS_MODELS"] = saved
    check(
        order == [pathlib.Path(p) for p in ("/p/models.toml", "/m/env.toml", "/m/flag.toml")],
        f"the models.toml lookup order: {order}",
    )


def _permission_and_skill_link_cases(check: _CheckFn) -> None:
    """Permission block fixtures, edit deny preservation, committed parity, and skill links."""
    oc = _adapter()
    emitted, dropped, permissions = oc.collect_rules(FIXTURES / "settings.json")
    check(oc.render_block(emitted) == (FIXTURES / "permission-block.txt").read_text(), "the permission block")
    check(oc.guard(emitted) == (FIXTURES / "guard-paths.json").read_text(), "the guard list")
    check(oc.report(emitted, dropped, permissions) == (FIXTURES / "report.txt").read_text(), "the report")
    # OpenCode takes the last rule that matches: each `edit` path that the settings template denies
    # stays a deny, with no OpenCode-only rule of the same path after it (K10).
    edit = oc.collect_rules()[0]["edit"]
    undone = sorted(
        {
            p
            for i, (p, a) in enumerate(edit)
            if a == "deny" and any(q == p and b != "deny" for q, b in edit[i + 1 :])
        }
    )
    check(
        not undone and ("{home}/.claude/rules/**", "deny") in edit,
        f"each edit path that the settings template denies is a deny under OpenCode: {undone}",
    )
    # The committed permission files against their generator: a change of the settings template
    # that `harness permissions --apply` has not carried into them fails here, and so in CI.
    stale = [
        str(path.relative_to(REPO))
        for path, committed, generated in oc.permission_files(oc.collect_rules()[0])
        if committed != generated
    ]
    check(not stale, f"the committed permission files are what the settings template gives: {stale}")

    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        skills, target = home / ".claude" / "skills", home / ".agents" / "skills"
        check(
            oc.skill_links(home, apply=False) == [] and not (home / ".agents").exists(),
            "skill links: nothing to remove with no ~/.agents/skills, and nothing made",
        )
        target.mkdir(parents=True)
        (target / "own").symlink_to(skills / "own")
        (target / "elsewhere").symlink_to(home / "elsewhere")
        (target / "dir").mkdir()
        dry = [(n, s.split(" ")[0], c) for n, s, c in oc.skill_links(home, apply=False)]
        check(
            dry == [("dir", "EXTRA", 0), ("elsewhere", "EXTRA", 0), ("own", "REMOVE", 1)]
            and (target / "own").is_symlink(),
            f"skill links, dry run: an own link to remove, a foreign link and a directory left: {dry}",
        )
        applied = [(n, s.split(" ")[0], c) for n, s, c in oc.skill_links(home, apply=True)]
        check(
            applied == [("dir", "EXTRA", 0), ("elsewhere", "EXTRA", 0), ("own", "removed", 1)]
            and sorted(p.name for p in target.iterdir()) == ["dir", "elsewhere"],
            f"skill links, --apply removes the own link only: {applied}",
        )


def _provider_and_model_cases(check: _CheckFn, models: profile_module.ModelTables) -> None:
    """Context limits, `providers.toml` rendering, `with_models`, and provider clash refusals."""
    oc = _adapter()
    limits = dataclasses.replace(models, context_limits={"p/a": 100, "p/b": 200, "q/c": 300})
    check(
        oc.context_providers(limits)
        == {
            "p": {
                "models": {
                    "a": {"limit": {"context": 100, "input": 100, "output": 32000}},
                    "b": {"limit": {"context": 200, "input": 200, "output": 32000}},
                }
            },
            "q": {"models": {"c": {"limit": {"context": 300, "input": 300, "output": 32000}}}},
        }
        and oc.context_providers(dataclasses.replace(models, context_limits={})) == {},
        "the context limits as provider entries",
    )
    try:
        oc.context_providers(dataclasses.replace(models, context_limits={"bare": 100}))
        _fail(check, "a context limit of a model with no provider exits 2")
    except HarnessError as e:
        check("'bare'" in str(e), f"a context limit of a model with no provider exits 2: {e}")

    dummy = profile_module.load(profile_module.DUMMY)
    own = providers.opencode(
        tomllib.loads(
            '[local]\napi = "openai-compatible"\nurl = "http://127.0.0.1:8080/v1"\n'
            '[local.models."org/model:7b"]\nname = "M"\ncontext = 1000\noutput = 100\n'
        ),
        "darwin",
    )
    entries = oc.context_providers(limits) | own
    text = profile_module.render_file(
        SOURCE / "opencode.jsonc", profile_module.context(dummy, providers=entries)
    )
    try:
        config = _json_obj(_strip_jsonc(text), "opencode.jsonc")
        provider_val: object = config["provider"]
    except HarnessError as e:
        provider_val = f"no JSON: {e}"
    local_models = (
        _as_dict(_as_dict(provider_val)["local"])["models"] if isinstance(provider_val, dict) else None
    )
    check(
        isinstance(provider_val, dict)
        and provider_val == entries
        and list(cast("dict[str, object]", provider_val)) == ["p", "q", "local"]
        and local_models == {"org/model:7b": {"name": "M", "limit": {"context": 1000, "output": 100}}},
        f"the providers render after the context limits, a quoted model id intact: {provider_val}",
    )
    _with_models_and_clash_cases(check, text, dummy)


def _with_models_and_clash_cases(check: _CheckFn, text: str, dummy: profile_module.Profile) -> None:
    """`with_models` tier selection/refusals and `providers.toml` context-limit clash refusal."""
    oc = _adapter()
    with tempfile.TemporaryDirectory() as tmp:
        tiered = pathlib.Path(tmp) / "models.toml"
        tiered.write_text(
            '[models]\nlarge = "a/l"\nmedium = "a/m"\nsmall = "a/s"\n[opencode.models]\nmedium = "b/m:1"\n'
        )
        try:
            set_text = oc.with_models(text, oc.load_models(tiered))
            set_config = _json_obj(_strip_jsonc(set_text), "opencode.jsonc")
            chosen: object = (set_config["model"], set_config["small_model"])
        except HarnessError as e:
            chosen = f"no JSON: {e}"
        check(
            chosen == ("b/m:1", "a/s"),
            f"model is the medium model, [opencode.models] over [models], small_model the small one: "
            f"{chosen}",
        )
        tiered.write_text('[models]\nlarge = "a/l"\nmedium = "a/m"\n')
        try:
            oc.with_models(text, oc.load_models(tiered))
            _fail(check, "a models.toml with no small model exits 2")
        except HarnessError as e:
            check(
                "no small model" in str(e) and "small_model" in str(e),
                f"a models.toml with no small model exits 2: {e}",
            )
        try:
            oc.with_models(
                text.replace('  "model": ', '  "model": "x",\n  "model": ', 1), oc.load_models(tiered)
            )
            _fail(check, "a template with two model lines exits 2")
        except HarnessError as e:
            check('"model"' in str(e), f"a template with two model lines exits 2: {e}")

    with tempfile.TemporaryDirectory() as tmp:
        clashing = pathlib.Path(tmp) / "models.toml"
        clashing.write_text(
            (REPO / "examples" / "models.toml")
            .read_text()
            .replace(
                '"provider-b/small-model" = 100000',
                '"provider-b/small-model" = 100000\n"local/example-model" = 1000',
            )
        )
        ctx = argparse.Namespace(
            args=argparse.Namespace(profile=str(profile_module.DUMMY), force=False),
            profile=dummy,
            models=clashing,
            agents=sources_module.AGENTS,
            plans={},
        )
        try:
            with mock.patch.dict(os.environ, OPENCODE_CONFIG_DIR=tmp):
                oc.plan(ctx)
            _fail(check, "a context limit on a provider of providers.toml exits 2")
        except HarnessError as e:
            check(
                str(clashing) in str(e)
                and '"local"' in str(e)
                and "providers.toml" in str(e)
                and "put the limit there" in str(e),
                f"a context limit on a provider of providers.toml exits 2: {e}",
            )


def _verify_and_shared_cases(
    check: _CheckFn, models: profile_module.ModelTables, expected: dict[str, str]
) -> None:
    """Verify seat description, path relocation, Kaimon timeout, delta budget, preambles, and plugins."""
    oc, omp = _adapter(), _omp()
    dummy = profile_module.load(profile_module.DUMMY)
    verify = dataclasses.replace(
        models,
        councils={
            "critic": (
                profile_module.Seat("critic-b", "provider-c/other-model", verify=True),
                profile_module.Seat("critic-c", "provider-b/medium-model"),
            )
        },
    )
    ported = dict(oc.port(FIXTURES / "agents" / "critic.md", verify))
    check(
        "It also judges each verify round, alone." in ported["critic-b"]
        and "verify round, alone" not in ported["critic-c"]
        and ported["critic-c"] == expected.get("critic-c"),
        "the verify seat's description names the verify round, and only its own",
    )

    check(
        frontends.relocate(
            b"see ~/.claude/rules/x.md, ~/.claude/skills/s/e.md, ~/.claude/RTK.md and ~/.claude/CLAUDE.md",
            "~/.config/opencode",
        )
        == b"see ~/.config/opencode/rules/x.md, ~/.config/opencode/skills/s/e.md, "
        b"~/.config/opencode/RTK.md and ~/.claude/CLAUDE.md",
        "relocate rewrites the shared paths and leaves the others",
    )

    try:
        rendered_config = _json_obj(
            _strip_jsonc(
                profile_module.render_file(
                    SOURCE / "opencode.jsonc", profile_module.context(dummy, providers={})
                )
            ),
            "opencode.jsonc",
        )
        timeout: object = _as_dict(_as_dict(rendered_config["mcp"])["kaimon"]).get("timeout")
    except (HarnessError, KeyError, TypeError) as e:
        timeout = f"no Kaimon entry: {e}"
    check(
        timeout == omp.KAIMON_TIMEOUT_MS,
        f"the Kaimon entry's timeout is oh-my-pi's, {omp.KAIMON_TIMEOUT_MS} ms: {timeout}",
    )

    deltas = {
        p.name: p.read_text()
        for p in (SOURCE / "OPENCODE-DELTA.md", REPO / "adapters" / "omp" / "OMP-DELTA.md")
    }
    topics = [
        "## The sandbox is `agentbox`'s",
        "## Skills",
        "## This is the one `AGENTS.md`",
        "`julia-test-runner`",
    ]
    check(
        all(t in text for t in topics for text in deltas.values()),
        f"both deltas hold {topics}: "
        f"{[(n, t) for n, text in deltas.items() for t in topics if t not in text]}",
    )

    budget = frontends.DELTA_BUDGET
    ok, label = frontends.delta_budget(SOURCE / "OPENCODE-DELTA.md")
    check(ok, label)
    with tempfile.TemporaryDirectory() as tmp:
        for size in (budget, budget + 1):
            path = pathlib.Path(tmp) / "OPENCODE-DELTA.md"
            path.write_bytes(b"x" * size)
            ok, label = frontends.delta_budget(path)
            check(
                ok == (size == budget) and f"{size:,} bytes" in label and f"{budget:,}" in label,
                f"a delta of {size:,} bytes {'passes' if size == budget else 'fails'}: {label}",
            )

    sections: dict[str, tuple[str, str]] = {}
    for sec_label, meta, council, seats in (
        ("read", {"tools": ["read"]}, models, 0),
        ("shell", {"tools": ["read", "shell"]}, models, 0),
        (
            "council",
            {"tools": ["read"]},
            dataclasses.replace(models, councils={"x": models.councils["critic"]}),
            2,
        ),
    ):
        sections[sec_label] = (oc.preamble("x", meta, "", council), omp.under_omp(meta, "", seats))
    sandbox = "Claude Code's sandbox does not hold this session"
    rule = frontends.council_rule(2)
    check(
        sections["read"] == ("", "")
        and all(sandbox in s for s in sections["shell"])
        and all(sandbox not in s for s in sections["council"])
        and all(f"- {rule}\n" in s for s in sections["council"])
        and sections["shell"][0].startswith("## Under OpenCode\n")
        and sections["shell"][1].startswith("## Under oh-my-pi\n"),
        f"OpenCode and oh-my-pi give a read-only agent no section, the sandbox line to a shell agent only, "
        f"and a council the same rule: {sections}",
    )

    with tempfile.TemporaryDirectory() as tmp:
        fixed = pathlib.Path(tmp) / "env.ts"
        fixed.write_text("const ENV = {A: '1'};\n")
        other = pathlib.Path(tmp) / "rtk.ts"
        other.write_text(oc.ENV_LINE + "\n")
        try:
            got_plugin = oc.render_plugin(fixed).decode()
        except HarnessError as e:
            got_plugin = str(e)
        check(
            str(fixed) in got_plugin
            and oc.ENV_LINE in got_plugin
            and oc.render_plugin(other) == other.read_bytes(),
            f"an env.ts without {oc.ENV_LINE!r} exits 2, and another plugin is copied as it is: {got_plugin}",
        )

    with tempfile.TemporaryDirectory() as tmp:
        (pathlib.Path(tmp) / "s.md").write_bytes(b"## Under OpenCode\n")
        for data, want in (
            (b"---\nname: s\n---\n\n# S\n", b"---\nname: s\n---\n\n## Under OpenCode\n\n# S\n"),
            (b"# S\n---\nname: s\n---\n", None),
            (b"---\nname: s\n\n# S\n", None),
        ):
            try:
                got_sec: object = frontends.skill_sections(
                    [("skills/s/SKILL.md", data, 0o644)], pathlib.Path(tmp)
                )
            except HarnessError as e:
                got_sec = str(e)
            check(
                got_sec == [("skills/s/SKILL.md", want, 0o644)]
                if want is not None
                else isinstance(got_sec, str) and "no frontmatter" in got_sec,
                f"a section in {data!r}: {got_sec!r}",
            )


def key_platform_cases(check: _CheckFn, tmp: pathlib.Path) -> None:
    """`plan` with the dummy profile, the configuration directory `tmp`/opencode, and beside the
    profile path `tmp`/profile.toml a providers.toml whose provider `g` has a `{file:}` key: under
    `sys.platform` patched to linux the rendered `options.apiKey` of `g` is its variable, and under
    darwin its file."""
    oc = _adapter()
    (tmp / "opencode").mkdir()
    (tmp / "providers.toml").write_text(
        '[g]\napi = "openai-compatible"\nurl = "https://h.example.org/v1"\nkey = "{file:~/k/g-key}"\n'
    )
    ctx = argparse.Namespace(
        args=argparse.Namespace(profile=str(tmp / "profile.toml"), force=False),
        profile=profile_module.load(profile_module.DUMMY),
        models=REPO / "examples" / "models.toml",
        agents=sources_module.AGENTS,
        plans={
            "claude": types.SimpleNamespace(
                rules=[], shared=[("skills/build-part/SKILL.md", b"---\nname: build-part\n---\n", 0o644)]
            )
        },
    )
    for platform, want in (("linux", "{env:AGENTBOX_KEY_G_KEY}"), ("darwin", "{file:~/k/g-key}")):
        try:
            with (
                mock.patch("sys.platform", platform),
                mock.patch.dict(os.environ, OPENCODE_CONFIG_DIR=str(tmp / "opencode")),
            ):
                files = oc.plan(ctx).files
            data = next(
                cast("bytes", entry[1]) for entry in files if len(entry) >= 4 and entry[3] == "opencode.jsonc"
            )
            config = _json_obj(_strip_jsonc(data.decode()), "opencode.jsonc")
            got: object = _as_dict(_as_dict(_as_dict(config["provider"])["g"])["options"])["apiKey"]
        except HarnessError as e:
            got = f"exit 2: {e}"
        check(got == want, f"plan on {platform} renders the file key of providers.toml as {want}: {got}")


def _dry_run_install(
    home: pathlib.Path,
    tmp: pathlib.Path,
    dummy: pathlib.Path,
    patch: contextlib.AbstractContextManager[object] | None = None,
) -> tuple[str, str]:
    out = io.StringIO()
    args = argparse.Namespace(
        profile=str(dummy), models=str(REPO / "examples" / "models.toml"), apply=False, force=False
    )
    try:
        with (
            mock.patch.dict(
                os.environ,
                HOME=str(home),
                OPENCODE_CONFIG_DIR=str(tmp),
                PI_CODING_AGENT_DIR=str(tmp / "omp"),
            ),
            contextlib.nullcontext() if patch is None else patch,
            contextlib.redirect_stdout(out),
        ):
            _install().cmd_install(args)
    except (HarnessError, OSError, ValueError, LookupError, TypeError, AttributeError) as e:
        out.write(f"\nraised {type(e).__name__}: {e}")
    text = out.getvalue()
    return text, (text.strip().splitlines() or ["no output"])[-1]


def _install_pre_apply_cases(check: _CheckFn, tmp: pathlib.Path) -> None:
    """In-process dry-run cases for Kaimon token warnings, orphan skill-sections, and `rtk` PATH."""
    oc = _adapter()
    home = tmp / "home"
    (home / ".claude" / "skills").mkdir(parents=True)
    token = home / ".config" / "kaimon" / "auth-token"
    path_stat = pathlib.Path.stat

    def denied(self: pathlib.Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if self == token:
            raise PermissionError(1, "Operation not permitted", str(self))
        return path_stat(self, follow_symlinks=follow_symlinks)

    empty = tmp / "tree"
    empty.mkdir()
    dummy = _ic().scratch_profile(tmp / "profile.toml", empty)

    text, last = _dry_run_install(home, tmp, dummy, mock.patch.object(pathlib.Path, "stat", denied))
    check(
        f"WARNING: {token}" in text
        and "Operation not permitted" in text
        and re.search(r"^\d+ change\(s\) to make\.$", text, re.M) is not None,
        "a token that cannot be checked is a warning, and the run reaches its count line: " + last,
    )
    text, last = _dry_run_install(home, tmp, dummy)
    check(
        "auth-token does not exist" in text and "cannot be checked" not in text,
        "a token file that does not exist is missing, not unchecked: " + last,
    )
    token.mkdir(parents=True)
    text, last = _dry_run_install(home, tmp, dummy)
    check("auth-token does not exist" in text, "a directory at the token path is missing: " + last)

    for frontend in (oc.NAME, "omp"):
        sections = tmp / f"skill-sections-{frontend}"
        sections.mkdir()
        orphan = sections / "no-such-skill.md"
        orphan.write_text("## Under the frontend\n\nA rule.\n")
        err = io.StringIO()
        with (
            mock.patch.dict(
                os.environ,
                HOME=str(tmp / "home"),
                OPENCODE_CONFIG_DIR=str(tmp),
                PI_CODING_AGENT_DIR=str(tmp / "omp"),
            ),
            mock.patch.object(frontends.adapter(frontend), "SKILL_SECTIONS", sections),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(err),
        ):
            code = _cli().main(
                [
                    "--profile",
                    str(tmp / "profile.toml"),
                    "--models",
                    str(REPO / "examples" / "models.toml"),
                    "install",
                ]
            )
        check(
            code == 2 and str(orphan) in err.getvalue(),
            f"a section file of {frontend} whose skill the install does not copy exits 2, naming the file: "
            f"{code}, {err.getvalue().strip()!r}",
        )
    token.rmdir()
    token.write_text("token\n")
    text, last = _dry_run_install(home, tmp, dummy)
    check(
        "auth-token does not exist" not in text
        and f"{token} cannot be checked" not in text
        and re.search(r"^\d+ change\(s\) to make\.$", text, re.M) is not None,
        "a regular file at the token path is neither missing nor unchecked: " + last,
    )

    fixture_bin = tmp / "rtk-bin"
    fixture_bin.mkdir()
    (fixture_bin / "rtk").write_text("#!/bin/sh\nexit 1\n")
    (fixture_bin / "rtk").chmod(0o755)
    rest = [
        d
        for d in os.environ.get("PATH", "").split(os.pathsep)
        if d and not os.access(pathlib.Path(d) / "rtk", os.X_OK)
    ]
    counts: list[list[str]] = []
    for label, path_dirs, warned in (
        ("an rtk only in a fixture directory on the PATH", [str(fixture_bin), *rest], False),
        ("no rtk on the PATH", rest, True),
    ):
        text, last = _dry_run_install(
            home, tmp, dummy, mock.patch.dict(os.environ, PATH=os.pathsep.join(path_dirs))
        )
        counts.append(re.findall(r"^\d+ change\(s\) to make\.$", text, re.M))
        check(
            ("WARNING: rtk is not on the PATH" in text) == warned and len(counts[-1]) == 1,
            f"{label}: the warning {'is' if warned else 'is not'} given, and the run reaches its count line: "
            + last,
        )
    check(
        counts[0] == counts[1],
        f"the rtk warning leaves the count line, and so the exit status, as it is: {counts}",
    )


def _install_post_apply_cases(
    scratch: _Scratch,
    tmp: pathlib.Path,
    base: pathlib.Path,
    claude: pathlib.Path,
    first_run: tuple[int | None, str, int | None, str, int | None, str],
) -> None:
    """Assertions on an applied OpenCode scratch installation: config, copies, plugins, and models."""
    run, case, tail, mode = scratch.run, scratch.case, scratch.tail, scratch.mode
    code, text, applied, text2, again, text3 = first_run
    delta = (REPO / "adapters" / "opencode" / "OPENCODE-DELTA.md").read_bytes()
    line = re.compile(r"^AGENTS\.md from OPENCODE-DELTA\.md\s+(\S+)", re.M)
    installed = base / "opencode" / "AGENTS.md"

    config_path = base / "opencode" / "opencode.jsonc"
    config_bytes = config_path.read_bytes()
    case(
        lambda: b'"apiKey": "test-only-native-key"' in config_bytes and mode(config_path) == 0o600,
        "a newly installed opencode.jsonc preserves the native provider key and has mode 0600",
    )
    config_path.chmod(0o644)
    repaired, repair_text = run(base, "--apply")
    case(
        lambda: (
            repaired == 0
            and re.search(r"^opencode\.jsonc\s+MODE 0644 -> 0600$", repair_text, re.M) is not None
            and mode(config_path) == 0o600
            and config_path.read_bytes() == config_bytes
        ),
        "install repairs an existing opencode.jsonc at mode 0644 even when its bytes already match",
    )

    def instructions() -> list[str]:
        jsonc = (base / "opencode" / "opencode.jsonc").read_text()
        return re.findall(r'"([^"]*)"', re.findall(r'"instructions":\s*\[(.*?)\]', jsonc, re.S)[0])

    case(
        lambda: (
            code == 1
            and applied == 0
            and again == 0
            and [m.group(1) for m in line.finditer(text)] == ["INSTALL"]
            and [m.group(1) for m in line.finditer(text3)] == ["already"]
            and installed.read_bytes() == delta
            and mode(installed) == 0o644
        ),
        f"OPENCODE-DELTA.md installs as AGENTS.md in OpenCode's configuration directory: {code}, {applied}, "
        f"{again}, {line.findall(text)}, {tail(text2)}",
    )
    shared = ("RTK.md", "instructions/core.md", "instructions/research-tree.md")
    own = [f"{base}/opencode/{p}" for p in shared]
    copied = [(base / "opencode" / p).is_file() == (claude / p).is_file() for p in shared]
    case(
        lambda: instructions() == own and all(copied) and (claude / "RTK.md").is_file(),
        f"the rendered opencode.jsonc lists exactly OpenCode's own copies of RTK.md, the core and the tree "
        f"instructions, each installed where Claude Code's is: {instructions()}, {copied}",
    )
    package = sorted(
        p.relative_to(claude).as_posix() for p in (claude / "hooks" / "guard").rglob("*") if p.is_file()
    )
    hooks = sorted(
        p.relative_to(base / "opencode").as_posix() for p in (base / "opencode" / "hooks").rglob("*")
    )
    listed = _as_dict(jsonio.load(base / "opencode" / "plugins" / "guard-paths.json"))
    case(
        lambda: (
            "hooks/guard/cli.py" in package
            and "hooks/guard/frontends/opencode.py" in package
            and [h for h in hooks if (base / "opencode" / h).is_file()] == package
            and all((base / "opencode" / p).read_bytes() == (claude / p).read_bytes() for p in package)
            and all(mode(base / "opencode" / p) == mode(claude / p) for p in package)
            and listed.get("python") == str(base / "python" / "bin" / "python")
        ),
        "hooks/ holds a copy of each file of the Claude Code layer's guard package, with its mode, and no "
        "other file, and guard-paths.json names the environment's interpreter: "
        f"{hooks}, {listed.get('python')}",
    )
    depth = re.findall(
        r'"experimental":\s*\{\s*"subagent_depth":\s*(\d+)\s*\}',
        (base / "opencode" / "opencode.jsonc").read_text(),
    )
    case(
        lambda: depth == ["2"],
        f"the rendered opencode.jsonc sets experimental.subagent_depth to 2, once: {depth}",
    )
    _install_skills_env_and_models_cases(scratch, tmp, base, claude)


def _install_skills_env_and_models_cases(
    scratch: _Scratch,
    tmp: pathlib.Path,
    base: pathlib.Path,
    claude: pathlib.Path,
) -> None:
    """Skills relocation, `env.ts`, EXTRA rules, `AGENTS.md` mode/replace, `lean-lsp`, and models."""
    oc = _adapter()
    run, case = scratch.run, scratch.case

    def relocated(data: bytes) -> bytes:
        return frontends.relocate(data, str(base / "opencode"))

    skill = (claude / "skills" / "build-part" / "SKILL.md").read_bytes()
    end = skill.index(b"\n---\n", 3) + len(b"\n---\n")
    section = (SOURCE / "skill-sections" / "build-part.md").read_bytes()
    planned = (base / "opencode" / "skills" / "build-part" / "SKILL.md").read_bytes()
    case(
        lambda: (
            section.startswith(b"## Under OpenCode\n")
            and planned == relocated(skill[:end]) + b"\n" + relocated(section) + relocated(skill[end:])
            and planned.count(b"\n## Under OpenCode\n") == 1
        ),
        "OpenCode's skills/build-part/SKILL.md holds one section `## Under OpenCode`, from "
        "skill-sections/build-part.md, between Claude Code's frontmatter and its body: "
        f"{planned[: end + 40]!r}",
    )
    files = sorted(p.relative_to(claude).as_posix() for p in (claude / "skills").rglob("*") if p.is_file())
    own = sorted(
        p.relative_to(base / "opencode").as_posix()
        for p in (base / "opencode" / "skills").rglob("*")
        if p.is_file()
    )
    others = [f for f in files if f != "skills/build-part/SKILL.md"]
    case(
        lambda: (
            own == files
            and len(others) > 1
            and all(
                (base / "opencode" / f).read_bytes()
                == (relocated if f.endswith(".md") else bytes)((claude / f).read_bytes())
                for f in others
            )
        ),
        "every other file of OpenCode's skills/ is Claude Code's copy with OpenCode's paths: "
        f"{len(others)} files",
    )
    copies = [
        claude / "skills" / "build-part" / "SKILL.md",
        base / "omp" / "skills" / "build-part" / "SKILL.md",
    ]
    case(
        lambda: all(p.is_file() and b"## Under OpenCode" not in p.read_bytes() for p in copies),
        "the copies of Claude Code and oh-my-pi of skills/build-part/SKILL.md "
        "hold no `Under OpenCode` section: "
        f"{[p.relative_to(base).as_posix() for p in copies]}",
    )
    env_ts = (base / "opencode" / "plugins" / "env.ts").read_text()
    template = _as_dict(_as_dict(jsonio.load(SETTINGS))["env"])
    want = {k: v for k, v in template.items() if not k.startswith("CLAUDE_CODE_")}
    case(
        lambda: (
            f"const ENV = {json.dumps(want)};" in env_ts
            and oc.ENV_LINE not in env_ts
            and {"JULIA_PKG_USE_CLI_GIT", "JULIA_NUM_THREADS", "OPENBLAS_NUM_THREADS"} <= set(want)
            and (SOURCE / "plugins" / "env.ts").read_text().count(oc.ENV_LINE) == 1
            and "JULIA" not in (SOURCE / "plugins" / "env.ts").read_text()
        ),
        f"the installed plugins/env.ts sets the template's variables, less CLAUDE_CODE_*, and its source "
        f"names none: {want}",
    )
    stale_rules = [base / "opencode" / "rules" / "old.md", base / "opencode" / "rules" / "sub" / "deep.md"]
    strays = [base / "opencode" / "rules" / "notes.txt"]
    for p in (*stale_rules, *strays):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("stale\n")
    code, text = run(base)
    written = sorted((base / "opencode" / "rules").glob("*.md"))
    case(
        lambda: (
            code == 0
            and all(f"EXTRA: {p} " in text and f"rm '{p}'" in text and p.is_file() for p in stale_rules)
            and len(written) > len(stale_rules)
            and not any(f"EXTRA: {p} " in text for p in written if p not in stale_rules)
            and not any(f"EXTRA: {p} " in text for p in strays)
        ),
        f"an installed OpenCode rule with no copy here is EXTRA, with its removal, and the installed "
        f"rules and a file of another suffix are not: {code}, "
        f"{[entry for entry in text.splitlines() if 'EXTRA' in entry]}",
    )
    for p in (*stale_rules, *strays):
        p.unlink()
    (base / "opencode" / "rules" / "sub").rmdir()

    _install_agents_md_lean_and_models_cases(scratch, tmp, base)


def _install_agents_md_lean_and_models_cases(
    scratch: _Scratch, tmp: pathlib.Path, base: pathlib.Path
) -> None:
    """`AGENTS.md` replace/mode repair, `with_lean_mcp`, and `[opencode.models]` installation."""
    oc = _adapter()
    delta = (REPO / "adapters" / "opencode" / "OPENCODE-DELTA.md").read_bytes()
    line = re.compile(r"^AGENTS\.md from OPENCODE-DELTA\.md\s+(\S+)", re.M)
    run, case, tail, mode = scratch.run, scratch.case, scratch.tail, scratch.mode
    installed = base / "opencode" / "AGENTS.md"

    installed.write_text("mine\n")
    code, text = run(base)
    applied, text2 = run(base, "--apply")
    case(
        lambda: (
            code == 1
            and applied == 0
            and [m.group(1) for m in line.finditer(text)] == ["REPLACE"]
            and installed.read_bytes() == delta
        ),
        f"a hand-made AGENTS.md that differs from the source is REPLACE: {code}, {applied}, "
        f"{line.findall(text)}",
    )
    installed.chmod(0o600)  # not private: a mode that the install sets back to 0644
    code, text = run(base)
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
    base_oc = profile_module.render_file(
        SOURCE / "opencode.jsonc", profile_module.context(lean_prof, providers={})
    )
    with_lean_oc = oc.with_lean_mcp(base_oc, lean_prof)
    parsed_oc = _json_obj(_strip_jsonc(with_lean_oc), "opencode.jsonc")
    case(
        lambda: (
            _as_dict(parsed_oc["mcp"])["lean-lsp"]
            == {
                "type": "local",
                "command": ["/h/.local/bin/lean-lsp-mcp"],
                "environment": {"LEAN_PROJECT_PATH": "/h/Research/ExampleFormal"},
                "enabled": True,
            }
            and oc.with_lean_mcp(base_oc, dataclasses.replace(lean_prof, lean_project="")) == base_oc
        ),
        "with_lean_mcp adds local lean-lsp entry when lean_project is set and leaves text "
        "unchanged without it",
    )
    applied, text2 = run(base, "--apply")
    case(
        lambda: (
            code == 1
            and applied == 0
            and re.search(r"^AGENTS\.md from OPENCODE-DELTA\.md\s+MODE 0600 -> 0644$", text, re.M) is not None
            and mode(installed) == 0o644
        ),
        f"an AGENTS.md with the source's bytes at mode 0600 is MODE 0600 -> 0644: {code}, {applied}, "
        f"{tail(text)}",
    )
    tiered = tmp / "tiered-models.toml"
    tiered.write_text(
        (REPO / "examples" / "models.toml").read_text()
        + '\n[opencode.models]\nmedium = "provider-e/medium-model"\nsmall = "provider-e/small-model"\n'
    )
    applied, text2 = run(base, "--apply", models=tiered)

    def installed_models() -> tuple[object, object]:
        jsonc = _strip_jsonc((base / "opencode" / "opencode.jsonc").read_text())
        config = _json_obj(jsonc, "opencode.jsonc")
        return config["model"], config["small_model"]

    case(
        lambda: applied == 0 and installed_models() == ("provider-e/medium-model", "provider-e/small-model"),
        f"the installed model and small_model are the medium and the small model of [opencode.models]: "
        f"{applied}, {tail(text2)}",
    )


def install_cases(check: _CheckFn, tmp: pathlib.Path) -> None:
    """OpenCode's part of `harness install`, on scratch HOMEs below `tmp`: a token that cannot be
    checked is a warning, and the dry run goes on to its count line; a token file that does not
    exist, or a directory in its place, is missing. The agents and AGENTS.md."""
    _install_pre_apply_cases(check, tmp)

    scratch = _ic().Scratch(check, tmp / "scratch")
    fresh, run, case, tail = scratch.fresh, scratch.run, scratch.case, scratch.tail

    base, claude, _ = fresh()
    (claude / "agents").mkdir()
    (claude / "agents" / "decoy.md").write_bytes((FIXTURES / "agents" / "bare.md").read_bytes())
    stems = sorted(p.stem for p in (REPO / "agents").glob("*.md"))
    code, text = run(base)
    case(
        lambda: (
            code == 1
            and len(stems) == 24
            and all(re.search(rf"^agents/{re.escape(s)}\.md\s+INSTALL$", text, re.M) for s in stems)
            and not re.search(r"^agents/decoy\.md\s", text, re.M)
        ),
        f"the OpenCode agents render from the {len(stems)} agents of agents/, not from ~/.claude/agents/: "
        f"{code}, {tail(text)}",
    )
    case(
        lambda: "[variants] 'judge' names no agent and no council seat, so OpenCode's install" in text,
        f"a [variants] key that names no agent is a warning of the dry run: {tail(text)}",
    )

    base, claude, _ = fresh()
    provider_path = base / "providers.toml"
    provider_path.write_text(
        provider_path.read_text() + '\n[example-cloud.opencode.options]\napiKey = "test-only-native-key"\n'
    )
    code, text = run(base)
    applied, text2 = run(base, "--apply")
    again, text3 = run(base)
    if applied != 0:
        _fail(
            check,
            f"the setup install --apply of the OpenCode install cases exits {applied}: {tail(text2)!r}; "
            f"the cases after it do not run",
        )
        return
    _install_post_apply_cases(scratch, tmp, base, claude, (code, text, applied, text2, again, text3))
