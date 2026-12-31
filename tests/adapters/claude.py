"""The cases of `adapters/claude/adapter.py`: the Bash matcher, `copies` validation, settings
surface/compare reports, `trust`, and the Claude Code layer of `harness install` end to end on
scratch HOMEs."""

import argparse
import contextlib
import dataclasses
import errno
import io
import itertools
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
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Protocol, cast
from unittest import mock

from harness import REPO, HarnessError, frontends, frontmatter, fsutil, install, install_cases, jsonio
from harness import profile as render_profile
from harness import sources as neutral
from harness.jsonio import JsonValue
from harness.sources import NEUTRAL

CLAUDE_ADAPTER = REPO / "adapters" / "claude"
PROPOSAL = REPO / "settings" / "settings.proposal.json"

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

type _CheckFn = Callable[[object, str], object]
type _CaseFn = Callable[[Callable[[], object], str], None]
type _Snapshot = dict[str, tuple[int, str | bytes | None]]
type _LayerSource = tuple[pathlib.Path, str, set[str], set[str]]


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


class _InstallCasesModule(Protocol):
    RULE_HEAD: str
    Scratch: Callable[[_CheckFn, str | pathlib.Path], _Scratch]


class _DriftHook(Protocol):
    def check(self, home: str) -> str | None: ...
    def digest(self, sources: list[list[object]]) -> str: ...
    def digest_of(self, plan: list[tuple[str, bytes, int]]) -> str: ...
    def files(self, sources: list[list[object]]) -> list[tuple[str, bytes, int]]: ...


class _InstallModule(Protocol):
    STAMP: str

    def cmd_install(self, args: argparse.Namespace) -> int: ...
    def drift_hook(self) -> _DriftHook: ...


class _PlanResult(Protocol):
    files: list[tuple[object, ...]]
    shared: list[tuple[str, bytes, int]]


class _ClaudeAdapter(Protocol):
    CLAUDE_ADAPTER: pathlib.Path
    CLAUDE_SOURCES: list[tuple[pathlib.Path, str]]
    CLAUDE_TEMPLATES: frozenset[str]
    TOOLS: dict[str, str]
    MCP_PREFIX: str
    MODEL: re.Pattern[str]
    OWNED: tuple[str, ...]
    CLAUDEX: str
    PROPOSAL: pathlib.Path
    PROJECTS: pathlib.Path

    def matcher_cases(self) -> tuple[int, int]: ...
    def cmd_surface(self, args: argparse.Namespace) -> None: ...
    def cmd_compare(self, args: argparse.Namespace) -> None: ...
    def claudex_twins(self, rules: list[str], home: str) -> list[str]: ...
    def settings_template(
        self, profile: render_profile.Profile, overlay: str | pathlib.Path, python: str | None = None
    ) -> dict[str, JsonValue]: ...
    def settings_file(
        self, root: pathlib.Path, profile: render_profile.Profile, overlay: pathlib.Path
    ) -> tuple[object, ...]: ...
    def trust(self, home: pathlib.Path, found: list[str], *, apply: bool) -> int: ...
    def read_source(
        self, src: pathlib.Path, parent: int, profile: render_profile.Profile, *, template: bool
    ) -> tuple[bytes, int]: ...
    def claude_plan(
        self,
        profile: render_profile.Profile,
        sources: Sequence[_LayerSource] | None = None,
        templates: Collection[str] | None = None,
    ) -> list[tuple[str, bytes, int]]: ...
    def load_models(self, path: str | pathlib.Path) -> dict[str, str]: ...
    def render_source(self, src: pathlib.Path, data: bytes, tiers: dict[str, str] | None) -> bytes: ...
    def kaimon_entry(self, token: str) -> dict[str, JsonValue]: ...
    def kaimon_files(
        self, home: pathlib.Path, profile: render_profile.Profile | None = None
    ) -> tuple[list[tuple[object, ...]], list[tuple[str, ...]], list[tuple[str, list[str], str]]]: ...
    def plan(self, ctx: types.SimpleNamespace | argparse.Namespace) -> _PlanResult: ...
    def copies(self, ctx: types.SimpleNamespace, *, require_models: bool = True) -> _PlanResult: ...


class _InprocFn(Protocol):
    def __call__(
        self,
        base: pathlib.Path,
        source: pathlib.Path | None,
        *,
        apply: bool = False,
        templates: Collection[str] | None = None,
        models: pathlib.Path | None = None,
    ) -> tuple[int, str]: ...


def _claude_module() -> types.ModuleType:
    return frontends.adapter("claude")


def _adapter() -> _ClaudeAdapter:
    return cast("_ClaudeAdapter", _claude_module())


def _ic() -> _InstallCasesModule:
    return cast("_InstallCasesModule", install_cases)


def _install() -> _InstallModule:
    return cast("_InstallModule", install)


def _json_obj(text: str, where: str) -> dict[str, JsonValue]:
    value = jsonio.loads(text, where=where, top=object)
    if not isinstance(value, dict):
        raise TypeError(f"{where}: expected JSON object, got {type(value).__name__}")
    return value


def _as_dict(value: object) -> dict[str, JsonValue]:
    if not isinstance(value, dict):
        raise TypeError(f"expected dict, got {type(value).__name__}")
    return cast("dict[str, JsonValue]", value)


def _as_list(value: object) -> list[JsonValue]:
    if not isinstance(value, list):
        raise TypeError(f"expected list, got {type(value).__name__}")
    return cast("list[JsonValue]", value)


def _as_str_list(value: object) -> list[str]:
    items = _as_list(value)
    if not all(isinstance(x, str) for x in items):
        raise TypeError("expected list of str")
    return cast("list[str]", items)


def _fail(check: _CheckFn, label: str) -> None:
    failed = False
    check(failed, label)


@dataclasses.dataclass(frozen=True)
class _SettingsCtx:
    scratch: _Scratch
    tmp: pathlib.Path
    inproc: _InprocFn
    claude: pathlib.Path
    settings_line: re.Pattern[str]
    owned_of: Callable[[pathlib.Path], dict[str, JsonValue]]
    owned: dict[str, JsonValue]
    template: dict[str, JsonValue]
    others: dict[str, JsonValue]
    lacked: Callable[[Mapping[str, object]], dict[str, JsonValue]]


def _snapshot(base: pathlib.Path) -> _Snapshot:
    """Every path below `base`, with its mode, and its bytes or the target of a link."""
    out: _Snapshot = {}
    for path, dirs, files in os.walk(base):
        for name in dirs + files:
            p = pathlib.Path(path, name)
            st = p.lstat()
            out[str(p)] = (
                stat.S_IMODE(st.st_mode),
                str(p.readlink()) if p.is_symlink() else p.read_bytes() if stat.S_ISREG(st.st_mode) else None,
            )
    return out


def selftest() -> tuple[int, int]:
    """The matcher of the settings, then the Claude Code layer of `harness install`, end to end on
    scratch HOMEs."""
    total, wrong = _adapter().matcher_cases()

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


def copies_validation_cases(check: _CheckFn, tmp: pathlib.Path) -> None:
    """`copies(ctx, require_models=False)` without `[claude]` validates neutral sources and keeps
    valid neutral sources unrendered."""
    mod = _claude_module()
    claude = _adapter()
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
        mock.patch.object(mod, "claude_sources", fake_sources),
        mock.patch.object(mod, "planned_sources", bad_planned),
        mock.patch.object(neutral, "AGENTS", agents_dir),
        mock.patch.object(neutral, "SKILLS", skills_dir),
    ):
        err: str | None = None
        try:
            claude.copies(ctx, require_models=False)
        except HarnessError as e:
            err = str(e)
    check(
        err is not None and str(bad_skill) in err and "huge" in err,
        f"copies(require_models=False) without [claude] refuses skill with model: huge: {err!r}",
    )
    with (
        mock.patch.object(mod, "claude_sources", fake_sources),
        mock.patch.object(mod, "planned_sources", good_planned),
        mock.patch.object(neutral, "AGENTS", agents_dir),
        mock.patch.object(neutral, "SKILLS", skills_dir),
    ):
        made = claude.copies(ctx, require_models=False)
    check(
        made.shared == [("skills/good/SKILL.md", good_bytes, 0o644)],
        "copies(require_models=False) without [claude] keeps valid neutral skill unrendered: "
        f"{made.shared!r}",
    )


def settings_report_cases(check: _CheckFn, tmp: pathlib.Path) -> None:
    """Read a scratch JSONL transcript through both settings reports."""
    mod = _claude_module()
    claude = _adapter()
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
    with mock.patch.object(mod, "PROJECTS", projects):
        with contextlib.redirect_stdout(surface):
            claude.cmd_surface(argparse.Namespace(days=1, settings=old, head=3))
        with contextlib.redirect_stdout(compare):
            claude.cmd_compare(argparse.Namespace(days=1, old=old, new=new))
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


def trust_cases(check: _CheckFn, home: pathlib.Path) -> None:
    """`trust` on a scratch HOME: no ~/.claude.json exits 2; claudex's file is skipped where it does
    not exist and read where it does, so a root that only claudex lacks counts; --apply trusts each
    missing root in each file and keeps every other key; a second run counts 0."""
    claude_ad = _adapter()
    roots_ = ["/r", "/r/Packages/A"]

    def run(*, apply: bool) -> tuple[int | str, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                return claude_ad.trust(home, roots_, apply=apply), out.getvalue()
            except HarnessError as e:
                return str(e), out.getvalue()

    n, _ = run(apply=False)
    check(isinstance(n, str) and f"{home}/.claude.json" in n, f"without ~/.claude.json, trust raises: {n!r}")

    claude, claudex = home / ".claude.json", home / claude_ad.CLAUDEX / ".claude.json"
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
    data = _json_obj(claudex.read_text(), "claudex")
    check(
        n == 1
        and data.get("userID") == "u"
        and data.get("projects") == all_trusted["projects"]
        and _json_obj(claude.read_text(), "claude") == all_trusted,
        f"--apply trusts the root in claudex's file and keeps its other keys: {n!r} {claudex.read_text()!r}",
    )
    n, out = run(apply=False)
    check(n == 0 and out.strip() == "0 untrusted", f"a second run counts 0: {n!r} {out!r}")


def _make_inproc(no_council: pathlib.Path) -> _InprocFn:
    """Build the in-process `harness install` helper bound to `no_council`."""
    mod = _claude_module()

    def inproc(
        base: pathlib.Path,
        source: pathlib.Path | None,
        *,
        apply: bool = False,
        templates: Collection[str] | None = None,
        models: pathlib.Path | None = None,
    ) -> tuple[int, str]:
        out = io.StringIO()
        models_arg = str(models) if models is not None else str(no_council)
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
                stack.enter_context(mock.patch.object(mod, "CLAUDE_SOURCES", [(source, "")]))
                stack.enter_context(mock.patch.object(neutral, "AGENTS", source / "agents"))
                stack.enter_context(mock.patch.object(neutral, "SKILLS", source / "skills"))
                for frontend in ("opencode", "omp"):
                    stack.enter_context(
                        mock.patch.object(
                            frontends.adapter(frontend),
                            "SKILL_SECTIONS",
                            source / "skill-sections",
                        )
                    )
            if templates is not None:
                stack.enter_context(mock.patch.object(mod, "CLAUDE_TEMPLATES", frozenset(templates)))
            stack.enter_context(contextlib.redirect_stdout(out))
            try:
                code = _install().cmd_install(args)
            except HarnessError as e:
                code = 2
                out.write(f"\n{e}")
        return code, out.getvalue()

    return inproc


def layer_cases(check: _CheckFn, tmp: pathlib.Path) -> None:
    """One case per decided edge of the Claude Code layer; `check(ok, label)` counts each."""
    scratch = _ic().Scratch(check, tmp)
    fresh, run, case, tail, mode = scratch.fresh, scratch.run, scratch.case, scratch.tail, scratch.mode
    hooks = sorted(f.name for f in (REPO / "hooks").iterdir() if f.is_file() and f.name != "probe.py")

    no_council = tmp / "models-no-council.toml"
    no_council.write_text(
        re.sub(
            r"(?ms)^(?:julia|python)-critic = \[$.*?^\]\n",
            "",
            (REPO / "examples" / "models.toml").read_text(),
        )
    )
    inproc = _make_inproc(no_council)

    base, claude, tree = fresh(["instructions/research-tree.md", "rules/tool.sh", "README.md"])
    (tree / "rules" / "tool.sh").chmod(0o755)
    code, text = run(base, "--apply")
    if code != 0:
        _fail(
            check,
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

    _neutral_and_model_cases(scratch, tmp, inproc)
    _extra_conflict_and_adapter_cases(scratch, inproc, hooks)
    _source_and_target_refusal_cases(scratch, inproc, hooks)
    _settings_hook_and_merge_cases(scratch, tmp, inproc)
    _claudex_and_bad_settings_cases(scratch, inproc)
    _stray_moved_and_stamp_cases(scratch, tmp, inproc)
    kaimon_cases(scratch)


def _neutral_and_model_cases(scratch: _Scratch, tmp: pathlib.Path, inproc: _InprocFn) -> None:
    """Neutral vocabulary rendering, `[claude]` model tables, and non-Claude validation."""
    claude_ad = _adapter()
    fresh, run, case = scratch.fresh, scratch.run, scratch.case
    example = claude_ad.load_models(REPO / "examples" / "models.toml")
    for name in ("julia-builder", "literature-scout"):
        src = REPO / "agents" / f"{name}.md"
        case(
            lambda: (
                claude_ad.render_source(src, src.read_bytes(), example)
                == (CLAUDE_ADAPTER / "fixtures" / f"{name}.md").read_bytes()
            ),
            f"the Claude Code render of agents/{name}.md is fixtures/{name}.md, "
            "the installed file of 2f31fee",
        )
    quoted = tmp / "quoted.md"
    quoted.write_text('---\nname: q\ndescription: "d"\nmodel: "large"\n---\nbody\n')
    case(
        lambda: (
            claude_ad.render_source(quoted, quoted.read_bytes(), example)
            == b'---\nname: q\ndescription: "d"\nmodel: "opus"\n---\nbody\n'
        ),
        'a quoted `model: "large"` renders as the quoted model, `model: "opus"`',
    )
    ttl = tmp / "ttl.md"
    ttl.write_text('---\nname: t\ndescription: "d"\ncacheTtl: 1h\nmodel: small\n---\ncacheTtl: 1h\n')
    want_ttl = (
        b'---\nname: t\ndescription: "d"\nexperimental:\n  cacheTtl: 1h\nmodel: haiku\n---\ncacheTtl: 1h\n'
    )
    case(
        lambda: claude_ad.render_source(ttl, ttl.read_bytes(), example) == want_ttl,
        "`cacheTtl: 1h` renders below a new `experimental:` line, and the same text in the body stays",
    )
    case(
        lambda: sorted(claude_ad.TOOLS) == sorted(frontmatter.TOOLS),
        f"TOOLS maps exactly the neutral tools of frontmatter.TOOLS: "
        f"{sorted(set(claude_ad.TOOLS) ^ set(frontmatter.TOOLS))}",
    )
    base, claude, _ = fresh()
    code, _ = run(base, "--apply")

    def changed_lines(src: pathlib.Path) -> list[tuple[str, str]]:
        old = src.read_text().split("\n")
        new_raw = (
            (claude / src.relative_to(REPO)).read_text().replace("\nexperimental:\n", "\nexperimental:\0")
        )
        new = [row.replace("\0", "\n") for row in new_raw.split("\n")]
        count = [("line count", f"{len(old)} != {len(new)}")] * (len(old) != len(new))
        return [(a, b) for a, b in zip(old, new, strict=False) if a != b] + count

    names = set(claude_ad.TOOLS.values())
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
                and (b[4:] in names or b[4:].startswith(claude_ad.MCP_PREFIX))
            )
            and not (a.startswith("cacheTtl:") and b == "experimental:\n  " + a)
        ]
        for src in neutral.listing()
    }

    def owed(src: pathlib.Path) -> int:
        meta = frontmatter.parse_file(src).meta
        tools_val: object = meta.get("tools")
        tool_count = len(_as_str_list(tools_val)) if tools_val is not None else 0
        return ("model" in meta) + tool_count + ("cacheTtl" in meta)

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
        "every agent and skill is installed with its `model:` mapped by [claude], its `tools:` items by "
        f"TOOLS and its `cacheTtl:` below `experimental:`, and every other byte as in its source: {code}, "
        f"{[(k, v) for k, v in wrong.items() if v][:3]}, "
        f"not rewritten: {unchanged}",
    )
    _claude_model_table_cases(scratch, tmp, inproc)


def _claude_model_table_cases(scratch: _Scratch, tmp: pathlib.Path, inproc: _InprocFn) -> None:
    """`[claude]` table refusals, model quoting, non-neutral sources, and non-Claude validation."""
    claude_ad = _adapter()
    fresh, run, case, refused, tail = scratch.fresh, scratch.run, scratch.case, scratch.refused, scratch.tail
    text0 = (REPO / "examples" / "models.toml").read_text()
    for label, models_text in (
        ("no [claude] table", re.sub(r'(?m)^\[claude\]\n(?:\w+ = "\w+"\n)+', "", text0)),
        ("no small tier in [claude]", text0.replace('small = "haiku"\n', "", 1)),
        ("a blank tier in [claude]", text0.replace('small = "haiku"\n', 'small = " "\n', 1)),
        ("a tier that is a number in [claude]", text0.replace('small = "haiku"\n', "small = 5\n", 1)),
        ("a fourth key in [claude]", text0.replace('small = "haiku"\n', 'small = "haiku"\nhuge = "x"\n', 1)),
        *(
            (f"the model {value} in [claude]", text0.replace('small = "haiku"\n', f'small = "{value}"\n', 1))
            for value in (
                r"haiku\npermissionMode: bypassPermissions",
                r"hai\tku",
                r"haiku\r",
                r"haiku\u0007",
                *(rf"haiku\u{c:04x}" for c in (0x7F, 0x85, 0x2028, 0x2029)),
                "null",
                "Yes",
            )
        ),
    ):
        base, claude, _ = fresh(["rules/x.md"])
        models_file = base / "models.toml"
        models_file.write_text(models_text)
        code, text = run(base, "--apply", models=models_file)
        case(
            lambda: (
                models_text != text0
                and refused(code, text)
                and str(models_file) in text
                and "[claude]" in text
                and not (claude / "rules").exists()
                and not (base / "opencode" / "opencode.jsonc").exists()
            ),
            f"a models.toml with {label} exits 2, names the file and [claude], and writes nothing: "
            f"{code}, {tail(text)}",
        )

    def model_line(src: pathlib.Path, models_path: pathlib.Path) -> str:
        try:
            return (
                claude_ad.render_source(src, src.read_bytes(), claude_ad.load_models(models_path))
                .decode()
                .split("\n")[3]
            )
        except (HarnessError, OSError, ValueError, KeyError, IndexError) as e:
            return f"raised {type(e).__name__}: {e}"

    agent = tmp / "agent-small.md"
    agent.write_text('---\nname: a\ndescription: "d"\nmodel: small\n---\nbody\n')
    models_value = tmp / "models-value.toml"
    for value in (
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
    ):
        models_value.write_text(text0.replace('small = "haiku"\n', f"small = {json.dumps(value)}\n", 1))
        line = model_line(agent, models_value)
        written = line.removeprefix("model: ")
        case(
            lambda: (
                claude_ad.load_models(models_value)["small"] == value
                and line.startswith("model: ")
                and (
                    written == value
                    if claude_ad.MODEL.fullmatch(value)
                    else written[:1] == '"'
                    and jsonio.loads(written, where="the model line", top=str) == value
                )
            ),
            f"the model {value!r} of [claude] loads, and the rendered `model:` reads as it: {line!r}",
        )
    agent.write_text('---\nname: a\ndescription: "d"\nmodel: "small"\n---\nbody\n')
    models_value.write_text(
        text0.replace('small = "haiku"\n', 'small = "us.anthropic.claude-opus-4-1-20250805-v1:0"\n', 1)
    )
    line = model_line(agent, models_value)
    case(
        lambda: line == 'model: "us.anthropic.claude-opus-4-1-20250805-v1:0"',
        f'a quoted `model: "small"` renders a Bedrock model ID quoted once: {line!r}',
    )

    for rel, lines in (
        ("agents/x.md", "model: opus"),
        ("agents/x.md", "tools:\n  - Read"),
        ("agents/x.md", "tools:\n  - mcp/kaimon/*"),
        ("skills/x/SKILL.md", "model: opus"),
    ):
        base, claude, _ = fresh(["rules/x.md"])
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

    base, _, _ = fresh(["rules/x.md"])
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


def _extra_conflict_and_adapter_cases(scratch: _Scratch, inproc: _InprocFn, hooks: list[str]) -> None:
    """EXTRA files, unreadable directories, source conflicts, template rendering, and adapter code."""
    rule_head = _ic().RULE_HEAD
    fresh, run, case, refused, tail = scratch.fresh, scratch.run, scratch.case, scratch.refused, scratch.tail

    base, claude, _ = fresh(["skills/mine/SKILL.md"])
    run(base, "--apply")
    for rel in (
        "hooks/old.py",
        "skills/other/notes.md",
        "hooks/.hidden",
        "hooks/.claude/.cc-writes/x",
        "skills/synced/s/SKILL.md",
        "projects/p.jsonl",
    ):
        (claude / rel).parent.mkdir(parents=True, exist_ok=True)
        (claude / rel).write_text("x\n")
    sourceless = [claude / "hooks" / "old.py", claude / "skills" / "other" / "notes.md"]
    code, text = run(base)
    applied, text2 = run(base, "--apply")
    extra = [[row for row in t.splitlines() if "EXTRA" in row] for t in (text, text2)]
    case(
        lambda: (
            code == 0
            and applied == 0
            and all(len(e) == 2 and all(str(f) in " ".join(e) for f in sourceless) for e in extra)
            and all(f"rm '{f}'" in t for f in sourceless for t in (text, text2))
            and all(f.is_file() for f in sourceless)
        ),
        "an installed file with no source is EXTRA, with its removal, not counted and not removed by an "
        "--apply; a hidden name, skills/synced/ and a directory the layer does not write are not: "
        f"{code}, {applied}, {extra}",
    )

    base, claude, _ = fresh(["rules/x.md"])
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

    base, claude, tree = fresh(["rules/x.md"])
    source = base / "claude"
    for name in ("rules/julia-code.md", "rules/t.md"):
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        (source / name).write_text(f"{rule_head}{name}: written at {{home}}\n")
    code, text = inproc(base, source, apply=True, templates={"rules/t.md"})
    home = render_profile.load(base / "profile.toml").home
    case(
        lambda: (
            code == 0
            and (claude / "rules" / "julia-code.md").read_bytes()
            == (source / "rules" / "julia-code.md").read_bytes()
            and (claude / "rules" / "t.md").read_text() == f"{rule_head}rules/t.md: written at {home}\n"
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
        f"a path in a source of this repository and in the tree instructions exits 2 and names both: "
        f"{code}, {tail(text)}",
    )

    _adapter_dir_cases(scratch, inproc, hooks)


def _adapter_dir_cases(scratch: _Scratch, inproc: _InprocFn, hooks: list[str]) -> None:
    """Repository vs tree conflicts and `adapters/claude/` reserved-subdirectory checks."""
    mod = _claude_module()
    claude_ad = _adapter()
    fresh, run, case, refused, tail = scratch.fresh, scratch.run, scratch.case, scratch.refused, scratch.tail
    for name, mine in (
        ("rules/julia-code.md", "rules/julia-code.md"),
        ("rules/Julia-Code.md", "rules/julia-code.md"),
        ("skills/build-part/SKILL.md", "skills/build-part/SKILL.md"),
        ("RTK.md", "adapters/claude/RTK.md"),
    ):
        base, _, tree = fresh([name])
        code, text = run(base)
        case(
            lambda: (
                refused(code, text)
                and "two sources" in text
                and str(REPO / mine) in text
                and str(tree / name) in text
            ),
            f"{name} in the tree instructions and {mine} in this repository exit 2 and name both: "
            f"{code}, {tail(text)}",
        )

    def adapter_run(
        rel: str, also: Sequence[str] = (), *, apply: bool = False
    ) -> tuple[int, str, pathlib.Path]:
        base2, _, _ = fresh()
        source2 = base2 / "adapter"
        for item in (rel, *also):
            (source2 / item).parent.mkdir(parents=True, exist_ok=True)
            (source2 / item).write_text("x\n")
        layer = [(d, p) for d, p in claude_ad.CLAUDE_SOURCES if d != claude_ad.CLAUDE_ADAPTER] + [
            (source2, "")
        ]
        with (
            mock.patch.object(mod, "CLAUDE_ADAPTER", source2),
            mock.patch.object(mod, "CLAUDE_SOURCES", layer),
        ):
            code2, text2 = inproc(base2, None, apply=apply)
            return code2, text2, source2 / rel

    for rel in (
        "agents/x.md",
        "Agents/x.md",
        "skills/s/SKILL.md",
        "skills/s/t/x.md",
        "rules/x.md",
        "instructions/x.md",
        "commands/x.md",
        "hooks/x.sh",
    ):
        code, text, src = adapter_run(rel)
        case(
            lambda: (
                refused(code, text) and f"{src}: a file of ~/.claude/{rel.split('/')[0].lower()}/" in text
            ),
            f"adapters/claude/{rel} exits 2 and names the directory it belongs in: {code}, {tail(text)}",
        )
    code, text, src = adapter_run("agents.md", also=("adapter.py", "fixtures/x.md", "fixtures/agents/y.md"))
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
    code, text, src = adapter_run(
        "agents.md", also=("adapter.py", "fixtures/x.md", "fixtures/agents/y.md"), apply=True
    )
    warning = _install().drift_hook().check(str(src.parents[1] / "home"))
    case(
        lambda: code == 0 and warning is None,
        f"the hook skips adapter.py and fixtures/ of adapters/claude/, as the plan does: {code}, {warning!r}",
    )
    _ = hooks


def _source_and_target_refusal_cases(scratch: _Scratch, inproc: _InprocFn, hooks: list[str]) -> None:
    """Settings-in-source, symlinks, FIFOs, unreadable files/targets, `tree_agents`, and SKIP lines."""
    fresh, run, case, refused, tail = scratch.fresh, scratch.run, scratch.case, scratch.refused, scratch.tail

    for name in ("settings.json", "settings.local.json", "Settings.json"):
        base, claude, _ = fresh([name])
        (claude / name).write_text("{}\n")
        code, text = run(base, "--apply")
        case(
            lambda: refused(code, text) and name in text and (claude / name).read_text() == "{}\n",
            f"a {name} in the tree instructions exits 2 and is not written: {code}, {tail(text)}",
        )
    base, claude, _ = fresh()
    source = base / "claude"
    source.mkdir()
    (source / "settings.json").write_text('{"permissions": {}}\n')
    code, text = inproc(base, source, apply=True)
    case(
        lambda: code == 2 and "settings.json" in text and not (claude / "settings.json").exists(),
        f"a settings.json in a source of this repository exits 2 and is not written: {code}, {tail(text)}",
    )

    symlink_cases: tuple[tuple[str, Callable[[pathlib.Path, pathlib.Path], object]], ...] = (
        ("a file", lambda t, o: (t / "rules" / "l.md").symlink_to(o / "x.md")),
        ("a directory", lambda t, o: (t / "more").symlink_to(o)),
        ("nothing", lambda t, o: (t / "rules" / "l.md").symlink_to(o / "missing.md")),
    )
    for label, make_link in symlink_cases:
        base, _, tree = fresh(["rules/x.md"])
        outside = base / "outside"
        outside.mkdir()
        (outside / "x.md").write_text("x\n")
        make_link(tree, outside)
        code, text = run(base)
        case(
            lambda: refused(code, text) and "symlink" in text,
            f"a symlink to {label} in the tree instructions exits 2: {code}, {tail(text)}",
        )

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

    for rel, bits in (("rules", 0), ("rules", 0o444), ("rules/x.md", 0)):
        base, _, tree = fresh(["rules/x.md"])
        (tree / rel).chmod(bits)  # not private: a fixture made unreadable
        code, text = run(base)
        (tree / rel).chmod(0o755)
        case(
            lambda: refused(code, text) and str(tree / rel) in text,
            f"{rel} of mode {bits:04o} in the tree instructions cannot be read and exits 2: "
            f"{code}, {tail(text)}",
        )
    _target_refusal_cases(scratch, hooks)


def _target_refusal_cases(scratch: _Scratch, hooks: list[str]) -> None:
    """Installed path type/permission/symlink refusals and `tree_agents` / SKIP checks."""
    mod = _claude_module()
    claude_ad = _adapter()
    fresh, run, case, refused, tail = scratch.fresh, scratch.run, scratch.case, scratch.refused, scratch.tail

    def _make_unreadable_hook(c: pathlib.Path) -> None:
        (c / "hooks").mkdir()
        (c / "hooks" / hooks[0]).write_text("x\n")
        (c / "hooks" / hooks[0]).chmod(0)

    target_cases: tuple[tuple[str, Callable[[pathlib.Path], object]], ...] = (
        ("hooks/ that is a file", lambda c: (c / "hooks").write_text("x\n")),
        (f"hooks/{hooks[0]} that is a directory", lambda c: (c / "hooks" / hooks[0]).mkdir(parents=True)),
        (f"hooks/{hooks[0]} that cannot be read", _make_unreadable_hook),
    )
    for label, make_bad in target_cases:
        base, claude, _ = fresh()
        make_bad(claude)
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

    base, claude, _ = fresh(["rules/x.md"])
    outside = base / "outside"
    outside.mkdir()
    (outside / hooks[0]).write_text("outside\n")
    (claude / "hooks").mkdir()
    (claude / "hooks" / hooks[0]).symlink_to(outside / hooks[0])
    code, text = run(base, "--apply")
    case(
        lambda: code == 2 and "symlink" in text and (outside / hooks[0]).read_text() == "outside\n",
        "an installed file that is a symlink exits 2, and nothing is written through it: "
        f"{code}, {tail(text)}",
    )
    base, claude, _ = fresh(["rules/x.md"])
    outside = base / "outside"
    outside.mkdir()
    (claude / "rules").symlink_to(outside)
    code, text = run(base, "--apply")
    case(
        lambda: code == 2 and "symlink" in text and not (outside / "x.md").exists(),
        "an installed directory that is a symlink exits 2, and nothing is written through it: "
        f"{code}, {tail(text)}",
    )

    _tree_agents_and_skip_cases(scratch, mod, claude_ad, hooks)


def _tree_agents_and_skip_cases(
    scratch: _Scratch,
    mod: types.ModuleType,
    claude_ad: _ClaudeAdapter,
    hooks: list[str],
) -> None:
    """`tree_agents` validation, directory rename race, and SKIP lines."""
    fresh, run, case, refused, tail = scratch.fresh, scratch.run, scratch.case, scratch.refused, scratch.tail
    base, _, _ = fresh(key=False)
    code, text = run(base)
    case(
        lambda: code == 2 and "tree_agents" in text,
        f"a profile with no tree_agents exits 2: {code}, {tail(text)}",
    )
    base, _, tree = fresh()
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
            profile_file = base / "profile.toml"
            profile_file.write_text(profile_file.read_text().replace(str(tree), str(linked / tree.name)))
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

    base, _, tree = fresh(["rules/x.md"])
    example = tree / "rules" / "x.md"
    expected = example.read_bytes()
    profile = render_profile.load(base / "profile.toml")
    original_read = claude_ad.read_source

    def replace_parent(
        src: pathlib.Path, parent: int, prof: render_profile.Profile, *, template: bool
    ) -> tuple[bytes, int]:
        example.parent.rename(tree / "moved")
        example.parent.mkdir()
        example.write_bytes(b"replacement fixture\n")
        return original_read(src, parent, prof, template=template)

    with mock.patch.object(mod, "read_source", replace_parent):
        planned = claude_ad.claude_plan(profile, [(tree, "", set(), set())])
    case(
        lambda: planned == [("rules/x.md", expected, 0o644)],
        "renaming an open source directory does not redirect the planned read",
    )

    for raw in ('""', '"."', '"Agents"', "1"):
        base, claude, _ = fresh(["rules/x.md"], raw=raw)
        code, text = run(base, "--apply")
        case(
            lambda: refused(code, text) and "tree_agents" in text and not (claude / "rules").exists(),
            f"tree_agents = {raw} exits 2 and writes nothing: {code}, {tail(text)}",
        )
    base, _, _ = fresh()
    code, text = run(base)
    case(
        lambda: code == 1 and re.search(r"^\d+ change\(s\) to make\.$", text, re.M) is not None,
        f"an empty tree_agents directory is valid: {code}, {tail(text)}",
    )

    count = re.compile(r"^\d+ change\(s\) to make\.$", re.M)
    without = count.findall(run(fresh(["rules/x.md"])[0])[1])
    for rel in ("agents/private.md", "Agents/private.md", "hooks/private.py", f"hooks/{hooks[0]}"):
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


def _hook_commands(hooks: dict[str, JsonValue]) -> list[str]:
    """The `command` of each handler of the `hooks` section `hooks`, in order."""
    out: list[str] = []
    for groups in hooks.values():
        for group in _as_list(groups):
            for handler in _as_list(_as_dict(group)["hooks"]):
                cmd = _as_dict(handler)["command"]
                if isinstance(cmd, str):
                    out.append(cmd)
    return out


def _settings_hook_and_merge_cases(scratch: _Scratch, tmp: pathlib.Path, inproc: _InprocFn) -> None:
    """Hook command rendering, `settings.json` merge/diff/backup/layout, surrogates, and numbers."""
    claude_ad = _adapter()
    fresh, case = scratch.fresh, scratch.case
    home = fresh()[0]
    profile = render_profile.load(home / "profile.toml")

    spaced, python = "/home/ex ample", "/env with space/bin/python"
    raw = _hook_commands(_as_dict(_json_obj(PROPOSAL.read_text(), str(PROPOSAL))["hooks"]))
    rendered = _hook_commands(
        _as_dict(
            claude_ad.settings_template(
                dataclasses.replace(profile, home=spaced), home / "network.toml", python
            )["hooks"]
        )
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
        "each hook command of the template that runs a .py hook renders as the environment's interpreter "
        "and the hook's path, as does the guard package, each one shell word under a home with a space, "
        f"and every other command keeps its words: {rendered}",
    )

    hooks_below = f"{spaced}/.claude/hooks/"
    hook_names = [
        w.removeprefix(hooks_below) for c in rendered for w in shlex.split(c) if w.startswith(hooks_below)
    ]
    no_source = [n for n in hook_names if not (REPO / "hooks" / n).exists()]
    hook_events = _as_dict(_json_obj(PROPOSAL.read_text(), str(PROPOSAL))["hooks"])
    empty_events = [
        e
        for e, groups in hook_events.items()
        if not _as_list(groups) or not all(_as_list(_as_dict(g)["hooks"]) for g in _as_list(groups))
    ]
    case(
        lambda: bool(hook_names) and not no_source and not empty_events,
        f"each hook that the settings template runs from ~/.claude/hooks/ has its source in hooks/, and no "
        f"event or group of the template is empty: {no_source} have no source, {empty_events} are empty",
    )

    groups = _as_dict(
        claude_ad.settings_template(dataclasses.replace(profile, home=spaced), home / "network.toml", python)[
            "hooks"
        ]
    )
    guard = f"{shlex.quote(python)} {shlex.quote(spaced + '/.claude/hooks/guard')} --from claude || exit 2"
    note = f"{shlex.quote(python)} {shlex.quote(spaced + '/.claude/hooks/kaimon-note.py')}"
    pre_groups = [_as_dict(g) for g in _as_list(groups["PreToolUse"])]
    post_groups = [_as_dict(g) for g in _as_list(groups["PostToolUse"])]
    by_matcher = {
        g.get("matcher"): [_as_dict(h)["command"] for h in _as_list(g["hooks"])] for g in pre_groups
    }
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
            and [
                _as_dict(_as_list(g["hooks"])[0])["command"]
                for g in post_groups
                if g.get("matcher") == edit_matcher
            ]
            == [shlex.join([python, f"{spaced}/.claude/hooks/edit-scope.py", "--record"])]
        ),
        f"the Edit matcher runs edit-scope.py before the call and edit-scope.py --record after it, and not "
        f"the guard: {by_matcher.get(edit_matcher)}",
    )

    _settings_merge_cases(scratch, tmp, inproc, home, profile)


def _settings_merge_cases(
    scratch: _Scratch,
    tmp: pathlib.Path,
    inproc: _InprocFn,
    home: pathlib.Path,
    profile: render_profile.Profile,
) -> None:
    """`settings.json` diff, merge, backup, mode preservation, and subsequent dry run."""
    claude_ad = _adapter()
    fresh, run, case, tail, mode = scratch.fresh, scratch.run, scratch.case, scratch.tail, scratch.mode
    settings_line = re.compile(r"^~/\.claude/settings\.json\s+(.*)$", re.M)

    def owned_of(b: pathlib.Path) -> dict[str, JsonValue]:
        rendered_tpl = claude_ad.settings_template(
            profile, home / "network.toml", str(b / "python" / "bin" / "python")
        )
        return {k: rendered_tpl[k] for k in claude_ad.OWNED}

    base, claude, _ = fresh()
    template = claude_ad.settings_template(
        profile, home / "network.toml", str(base / "python" / "bin" / "python")
    )
    owned = owned_of(base)
    others = {k: v for k, v in template.items() if k not in claude_ad.OWNED}
    others_env = _as_dict(others["env"])

    def lacked(cfg: Mapping[str, object]) -> dict[str, JsonValue]:
        return {k: v for k, v in others.items() if k not in cfg}

    first, _ = run(base, "--apply")
    live_cfg: dict[str, object] = {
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
    at = [i for i, row in enumerate(lines) if settings_line.fullmatch(row)]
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
            and any(row.startswith("-") and "Bash(rm *)" in row for row in lines)
            and re.search(r"^1 change\(s\) to make\.$", text, re.M) is not None
            and (claude / "settings.json").read_text() == old
        ),
        "a settings.json whose owned sections differ is one REPLACE line, then the unified diff of the "
        f"owned sections, one change, exit 1, and the dry run writes nothing: {first}, {code}, {at}, "
        f"{tail(text)}",
    )
    code, text = run(base, "--apply")
    merged = _json_obj((claude / "settings.json").read_text(), "settings.json")
    backups = sorted(claude.glob("settings.json.bak-*"))
    expected: dict[str, object] = {
        "model": "opus",
        "permissions": owned["permissions"],
        "env": {"X": "{home} — é", **others_env},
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
        "--apply replaces the owned sections from the rendered template, adds the template's other keys "
        "that the file lacks after its keys and the template's `env` variables that its `env` lacks after "
        "its variables, keeps every other key, its value and its order, and the live file's indent "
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
    text2_lines = text2.splitlines()
    after = [b for a, b in itertools.pairwise(text2_lines) if settings_line.fullmatch(a)]
    case(
        lambda: (
            again == 0
            and [m.group(1) for m in settings_line.finditer(text2)] == ["already identical"]
            and len(after) == 1
            and after[0].strip() != ""
            and re.search(r"^0 change\(s\) to make\.$", text2, re.M) is not None
        ),
        "the dry run after the --apply finds settings.json identical, prints no blank line after it, "
        f"0 changes, exit 0: {again}, {after[:1]}, {tail(text2)}",
    )
    sctx = _SettingsCtx(
        scratch=scratch,
        tmp=tmp,
        inproc=inproc,
        claude=claude,
        settings_line=settings_line,
        owned_of=owned_of,
        owned=owned,
        template=template,
        others=others,
        lacked=lacked,
    )
    _settings_layout_and_missing_cases(sctx)
    _settings_surrogate_and_number_cases(sctx)


def _settings_layout_and_missing_cases(sctx: _SettingsCtx) -> None:
    """Layout preservation, added keys, `modelSettings`, `env`, missing file, and template errors."""
    scratch, claude = sctx.scratch, sctx.claude
    settings_line, owned_of, owned, others = sctx.settings_line, sctx.owned_of, sctx.owned, sctx.others
    fresh, run, case, tail = scratch.fresh, scratch.run, scratch.case, scratch.tail
    others_env = _as_dict(others["env"])
    base = claude.parents[1]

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
        "a settings.json whose owned sections equal the template's, in another layout, and that holds every "
        f"key of the template, some with other values, is not rewritten: {code}, {tail(text)}",
    )
    lacking = _json_obj(kept.decode(), "settings.json")
    del lacking["cleanupPeriodDays"]
    (claude / "settings.json").write_text(json.dumps(lacking) + "\n")
    dry, text = run(base)
    code, _ = run(base, "--apply")
    merged = _json_obj((claude / "settings.json").read_text(), "settings.json")
    case(
        lambda: (
            dry == 1
            and any(
                row.rstrip(",") == f'+  "cleanupPeriodDays": {others["cleanupPeriodDays"]}'
                for row in text.splitlines()
            )
            and any(row.rstrip(",") == '-  "cleanupPeriodDays": null' for row in text.splitlines())
            and code == 0
            and merged == {**lacking, "cleanupPeriodDays": others["cleanupPeriodDays"]}
            and list(merged)[-1] == "cleanupPeriodDays"
        ),
        "a key of the template that settings.json lacks is in the dry run's diff, and --apply adds it last "
        f"and changes no other key: {dry}, {code}, {list(merged)[-3:]}, {tail(text)}",
    )
    ui = _json_obj(kept.decode(), "settings.json")
    ui["modelSettings"] = {**_as_dict(ui["modelSettings"]), "claude-ui-model": {"effortLevel": "low"}}
    (claude / "settings.json").write_text(json.dumps(ui) + "\n")
    dry, text = run(base)
    code, _ = run(base, "--apply")
    case(
        lambda: (
            dry == 1
            and any(row.startswith("-") and "claude-ui-model" in row for row in text.splitlines())
            and code == 0
            and _json_obj((claude / "settings.json").read_text(), "settings.json")["modelSettings"]
            == owned["modelSettings"]
        ),
        f"a modelSettings entry that the UI wrote is in the dry run's diff, and --apply replaces the section "
        f"with the template's: {dry}, {code}, {tail(text)}",
    )

    base, claude, _ = fresh()
    first = next(iter(others_env))
    (claude / "settings.json").write_text(
        json.dumps({**owned_of(base), **others, "env": {first: "own"}}, indent=2) + "\n"
    )
    dry, text = run(base)
    code, _ = run(base, "--apply")
    again, _ = run(base)
    env = _as_dict(_json_obj((claude / "settings.json").read_text(), "settings.json")["env"])
    case(
        lambda: (
            dry == 1
            and code == 0
            and again == 0
            and len(others_env) > 1
            and env == {first: "own", **{k: v for k, v in others_env.items() if k != first}}
            and next(iter(env)) == first
        ),
        f"--apply adds the template's `env` variables that the file lacks and keeps the file's value of "
        f"{first}; the next dry run has nothing to do: {dry}, {code}, {again}, {env}, {tail(text)}",
    )

    _settings_missing_and_template_cases(sctx)


def _settings_missing_and_template_cases(sctx: _SettingsCtx) -> None:
    """Missing `settings.json`, dropped owned keys, and unrenderable settings templates."""
    mod = _claude_module()
    scratch, tmp, inproc = sctx.scratch, sctx.tmp, sctx.inproc
    settings_line, owned_of, owned = sctx.settings_line, sctx.owned_of, sctx.owned
    template, others = sctx.template, sctx.others
    fresh, run, case, tail, mode = scratch.fresh, scratch.run, scratch.case, scratch.tail, scratch.mode

    base, claude, _ = fresh()
    code, text = run(base)
    case(
        lambda: (
            code == 1
            and [m.group(1) for m in settings_line.finditer(text)] == ["INSTALL"]
            and not (claude / "settings.json").exists()
        ),
        f"the dry run prints INSTALL for a missing settings.json and counts it: {code}, {tail(text)}",
    )
    umask = os.umask(0o077)
    try:
        code, text = run(base, "--apply")
    finally:
        os.umask(umask)
    case(
        lambda: (
            code == 0
            and list(_json_obj((claude / "settings.json").read_text(), "settings.json")) == [*owned, *others]
            and (claude / "settings.json").read_text()
            == json.dumps({**owned_of(base), **others}, indent=2, ensure_ascii=False) + "\n"
            and mode(claude / "settings.json") == 0o644
        ),
        f"--apply writes a missing settings.json with the owned sections, then the template's other keys, "
        f"indented by 2, mode 0644 under a umask of 077: {code}, {tail(text)}",
    )

    base, claude, _ = fresh()
    lacking_path = tmp / "settings-without-hooks.json"
    lacking_path.write_text(
        json.dumps(
            {k: v for k, v in _json_obj(PROPOSAL.read_text(), str(PROPOSAL)).items() if k != "hooks"},
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )
    (claude / "settings.json").write_text(json.dumps({"model": "x", "hooks": {"Stop": []}}, indent=2) + "\n")
    with mock.patch.object(mod, "PROPOSAL", lacking_path):
        code, text = inproc(base, None, apply=True)
    merged = _json_obj((claude / "settings.json").read_text(), "settings.json")
    case(
        lambda: (
            code == 0
            and list(merged)[:4] == ["model", "permissions", "sandbox", "modelSettings"]
            and "hooks" not in merged
            and merged["model"] == "x"
        ),
        "an owned key that the template lacks is removed from settings.json: "
        f"{code}, {list(merged)}, {tail(text)}",
    )

    tpl_perms = _as_dict(template["permissions"])
    tpl_allow = _as_str_list(tpl_perms["allow"])
    for label, key, value in (
        ("an undefined placeholder", "allow", [*tpl_allow, "Bash(x {no_such_key})"]),
        ("a list placeholder in a string that is not a list item", "defaultMode", "{org}"),
    ):
        base, claude, _ = fresh()
        broken = tmp / "settings-unrenderable.json"
        cfg = _json_obj(PROPOSAL.read_text(), str(PROPOSAL))
        _as_dict(cfg["permissions"])[key] = cast("JsonValue", value)
        broken.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
        with mock.patch.object(mod, "PROPOSAL", broken):
            code, text = inproc(base, None, apply=True)
        case(
            lambda: (
                code == 2
                and str(broken) in text
                and "Traceback" not in text
                and not (claude / "settings.json").exists()
            ),
            f"a settings template with {label} exits 2, names the template and writes nothing: "
            f"{code}, {tail(text)}",
        )


def _settings_surrogate_and_number_cases(sctx: _SettingsCtx) -> None:
    """Lone surrogate escapes, tab/one-line layouts, and number-text preservation in `settings.json`."""
    scratch, owned_of, owned, others, lacked = (
        sctx.scratch,
        sctx.owned_of,
        sctx.owned,
        sctx.others,
        sctx.lacked,
    )
    fresh, run, case, refused, tail = scratch.fresh, scratch.run, scratch.case, scratch.refused, scratch.tail
    others_env = _as_dict(others["env"])

    base, claude, _ = fresh()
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
            and _json_obj(written, "settings.json")["note"] == "\ud800"
        ),
        "a lone surrogate escape in settings.json stays an escape in the diff and in the merged file: "
        f"{code}, {applied}, {tail(text + text2)}",
    )

    for label, data, indent in (
        ("tab-indented", '{\n\t"model": "x",\n\t"env": {\n\t\t"A": "1"\n\t}\n}\n', "\t"),
        ("one-line", '{"model": "x", "env": {"A": "1"}}\n', None),
        (
            "one-line (a raw U+2028 in a string)",
            '{"model": "x' + chr(0x2028) + 'y", "env": {"A": "1"}}\n',
            None,
        ),
    ):
        base, claude, _ = fresh()
        (claude / "settings.json").write_text(data)
        code, text = run(base, "--apply")
        written = (claude / "settings.json").read_text()
        cfg = _json_obj(data, "settings.json")
        expected_text = (
            json.dumps(
                {**cfg, "env": {**_as_dict(cfg["env"]), **others_env}, **owned_of(base), **lacked(cfg)},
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

    def number_file(body: str) -> str:
        return "{\n" + body + ',\n  "permissions": {"allow": ["Bash(rm *)"]}\n}\n'

    for body, kept_text in (
        ('  "x": 1.10', '"x": 1.10,'),
        ('  "z": 1E5', '"z": 1E5,'),
        ('  "env": {"list": [1, 2.50]}', "[1, 2.50]"),
    ):
        for argv in ((), ("--apply",)):
            base, claude, _ = fresh(["rules/x.md"])
            live = claude / "settings.json"
            live.write_text(number_file(body))
            code, text = run(base, *argv)
            written = live.read_text()
            case(
                lambda: code == (0 if argv else 1) and kept_text in written,
                f"a settings.json with {body.strip()} keeps its text "
                f"{'under --apply' if argv else 'in the dry run'}: "
                f"{code}, {written[:80]!r}, {tail(text)}",
            )
    for argv in ((), ("--apply",)):
        base, claude, _ = fresh(["rules/x.md"])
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
    base, claude, _ = fresh(["rules/x.md"])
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
            and _json_obj(written, "settings.json")["sandbox"] == owned["sandbox"]
        ),
        "the numbers 1.5, 10 and -0.0 pass unchanged, and one in an owned section is replaced: "
        f"{dry}, {code}, {tail(text + text2)}",
    )
    kept_str = (
        json.dumps({**owned_of(base), **others}, indent=2, ensure_ascii=False)[:-2] + ',\n  "x": 1.10\n}\n'
    )
    live.write_text(kept_str)
    code, text = run(base, "--apply")
    case(
        lambda: code == 0 and live.read_text() == kept_str,
        "a settings.json whose owned sections equal the template's keeps 1.10, unchecked: "
        f"{code}, {tail(text)}",
    )


def _claudex_and_bad_settings_cases(scratch: _Scratch, inproc: _InprocFn) -> None:
    """File order, claudex settings and twins, malformed `settings.json`, and `settings --help`."""
    claude_ad = _adapter()
    fresh, run, case, tail, mode = (
        scratch.fresh,
        scratch.run,
        scratch.case,
        scratch.tail,
        scratch.mode,
    )
    base, _, _ = fresh(["rules/x.md"])
    code, text = run(base)
    labels = re.findall(r"^(~/\.claude/\S+)\s", text, re.M)
    case(
        lambda: (
            len(labels) > 50
            and labels[0] == "~/.claude/settings.json"
            and labels[-1] == f"~/.claude/{_install().STAMP}"
            and labels.count("~/.claude/settings.json") == 1
        ),
        f"settings.json is the first file line of the Claude Code layer, the stamp the last: "
        f"{labels[:2]}, {labels[-1:]}",
    )

    file_line = re.compile(r"^(~/\S+)\s+(?:INSTALL|REPLACE|already identical|MODE)", re.M)
    base, claude, _ = fresh(["rules/x.md"])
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
    umask = os.umask(0o077)
    try:
        code, text = run(base, "--apply")
    finally:
        os.umask(umask)
    claudex_profile = render_profile.load(base / "profile.toml")
    rendered = claude_ad.settings_template(
        claudex_profile, base / "network.toml", str(base / "python" / "bin" / "python")
    )
    owned = {k: rendered[k] for k in claude_ad.OWNED}
    others = {k: v for k, v in rendered.items() if k not in claude_ad.OWNED}
    new = json.dumps({**owned, **others}, indent=2, ensure_ascii=False) + "\n"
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

    _claudex_twins_table_cases(case, base, claude, claudex, rendered)
    _claudex_merge_and_bad_cases(scratch, inproc, base, claude, claudex)


def _claudex_twins_table_cases(
    case: _CaseFn,
    base: pathlib.Path,
    claude: pathlib.Path,
    claudex: pathlib.Path,
    rendered: dict[str, JsonValue],
) -> None:
    """Verify claudex deny and `denyRead` twins across template and installed settings files."""
    claudex_profile = render_profile.load(base / "profile.toml")
    raw = _json_obj(PROPOSAL.read_text(), str(PROPOSAL))
    raw_deny = _as_str_list(_as_dict(raw["permissions"])["deny"])
    raw_read = _as_str_list(_as_dict(_as_dict(raw["sandbox"])["filesystem"])["denyRead"])
    h = f"/{claudex_profile.home}"
    starred = {
        f"Edit(**/.claude/{name})": f"Edit({h}/.config/claudex/{name})"
        for name in ("settings.json", "settings.local.json")
    }

    def twin_of(rule: str) -> str | None:
        if f"{h}/.claude/" in rule:
            return rule.replace(f"{h}/.claude/", f"{h}/.config/claudex/")
        if f"{h}/.claude.json" in rule:
            return rule.replace(f"{h}/.claude.json", f"{h}/.config/claudex/.claude.json")
        return starred.get(rule)

    def deny_twins(deny: list[str]) -> tuple[list[tuple[str, str | None]], list[str]]:
        pairs: list[tuple[str, str | None]] = [
            (deny[i - 1], r) for i, r in enumerate(deny) if "/.config/claudex/" in r
        ]
        return pairs, [r for r in deny if "/.config/claudex/" not in r]

    origins = [
        r
        for r in _as_str_list(render_profile.render_data(raw_deny, claudex_profile))
        if "/.config/claudex/" not in r
    ]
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

    def installed(path: pathlib.Path) -> dict[str, JsonValue]:
        return _json_obj(path.read_text(), str(path)) if path.is_file() else {}

    def lists(cfg: dict[str, JsonValue]) -> tuple[list[str], list[str]]:
        perms = _as_dict(cfg["permissions"]) if "permissions" in cfg else {}
        sbox = _as_dict(cfg["sandbox"]) if "sandbox" in cfg else {}
        fs = _as_dict(sbox["filesystem"]) if "filesystem" in sbox else {}
        deny = _as_str_list(perms["deny"]) if "deny" in perms else []
        read = _as_str_list(fs["denyRead"]) if "denyRead" in fs else []
        return deny, read

    for label, cfg in (
        ("the rendered template", rendered),
        ("~/.claude/settings.json", installed(claude / "settings.json")),
        ("~/.config/claudex/settings.json", installed(claudex / "settings.json")),
    ):
        deny, read = lists(cfg)
        pairs, plain = deny_twins(deny)
        expected_pre_net = len(origins) + len(wanted)
        case(
            lambda: (
                len(raw_deny) == 296
                and len(wanted) == 27
                and pairs == wanted
                and plain[: len(origins)] == origins
                and len(deny) >= expected_pre_net
                and not any("claudex" in r for r in deny[expected_pre_net:])
                and len(set(deny)) == len(deny)
            ),
            f"{label}: each rendered deny rule of the template that names ~/.claude/ or ~/.claude.json "
            f"has its twin below ~/.config/claudex right after it, the two **/.claude/settings*.json "
            f"rules add none again, {expected_pre_net} rules before the network's denies, none twice, and "
            f"no other rule has a twin: {len(deny)}, {[p for p in pairs if p not in wanted][:2]}, "
            f"{[p for p in wanted if p not in pairs][:2]}",
        )
        raw_read_plain = [r for r in raw_read if "claudex" not in r]
        case(
            lambda: (
                len(raw_read) == 30
                and len(read) == 32
                and len(set(read)) == len(read)
                and [r for r in read if "claudex" not in r] == raw_read_plain
                and all(read[read.index(r) + 1] == t for r, t in read_wanted)
            ),
            f"{label}: denyRead holds the template's 30 entries with ~/.config/claudex/.claude.json "
            f"deduplicated and the twins of ~/.claude/backups and ~/.claude/.credentials.json right "
            f"after each: {read}",
        )


def _claudex_merge_and_bad_cases(
    scratch: _Scratch,
    inproc: _InprocFn,
    base: pathlib.Path,
    claude: pathlib.Path,
    claudex: pathlib.Path,
) -> None:
    """`claudex_twins` edge cases, claudex merge/diff/refusal, and malformed `settings.json`."""
    claude_ad = _adapter()
    run, case, refused, tail = scratch.run, scratch.case, scratch.refused, scratch.tail
    file_line = re.compile(r"^(~/\S+)\s+(?:INSTALL|REPLACE|already identical|MODE)", re.M)
    claudex_profile = render_profile.load(base / "profile.toml")
    rendered = claude_ad.settings_template(
        claudex_profile, base / "network.toml", str(base / "python" / "bin" / "python")
    )
    owned = {k: rendered[k] for k in claude_ad.OWNED}

    starred_alone = claude_ad.claudex_twins(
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
    after_home = claude_ad.claudex_twins(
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
        lambda: claude_ad.claudex_twins(held_already, "/{home}") == held_already,
        f"claudex_twins adds no twin that the rules hold already: "
        f"{claude_ad.claudex_twins(held_already, '/{home}')}",
    )
    duplicated = [
        "Read(/{home}/.claude.json)",
        "Read(/{home}/.config/claudex/.claude.json)",
        "Read(/{home}/.config/claudex/.claude.json)",
    ]
    case(
        lambda: claude_ad.claudex_twins(duplicated, "/{home}") == held_already,
        f"claudex_twins deduplicates repeated claudex rules: "
        f"{claude_ad.claudex_twins(duplicated, '/{home}')}",
    )
    away_root = base / "away"
    with mock.patch.dict(os.environ, HOME=str(base / "home")):
        away = claude_ad.settings_file(away_root, claudex_profile, base / "network.toml")
    case(
        lambda: away[3] == str(away_root / "settings.json"),
        f"settings_file labels the settings.json of a root outside the home with its full path: {away[3]}",
    )

    stale = json.dumps({"model": "x", "permissions": {"deny": []}}, indent=2) + "\n"
    claudex.mkdir(parents=True, exist_ok=True)
    (claudex / "settings.json").write_text(stale)
    (claude / "settings.json").write_text(stale)
    code, text = run(base)
    lines = text.splitlines()
    heads = [lines[i + 1] for i, row in enumerate(lines[:-1]) if file_line.match(row) and "REPLACE" in row]
    case(
        lambda: (
            code == 1
            and heads[:2] == ["--- ~/.claude/settings.json", "--- ~/.config/claudex/settings.json"]
            and (claudex / "settings.json").read_text() == stale
        ),
        f"the dry run's diff of each settings file names that file: {code}, {heads[:2]}",
    )
    code, text = run(base, "--apply")
    merged = _json_obj((claudex / "settings.json").read_text(), "settings.json")
    case(
        lambda: (
            code == 0
            and merged["model"] == "x"
            and merged["permissions"] == owned["permissions"]
            and merged == _json_obj((claude / "settings.json").read_text(), "settings.json")
            and len(list(claudex.glob("settings.json.bak-*"))) == 1
        ),
        f"--apply keeps the key `model` of a claudex settings.json, replaces its stale `permissions` "
        f"from the template, and keeps the old file as a backup: {code}, {list(merged)[:3]}, {tail(text)}",
    )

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

    _bad_settings_and_cli_cases(scratch, inproc)


def _bad_settings_and_cli_cases(scratch: _Scratch, inproc: _InprocFn) -> None:
    """Malformed/inaccessible `settings.json`, EPERM stat denial, and `harness settings --help`."""
    fresh, run, case, refused = scratch.fresh, scratch.run, scratch.case, scratch.refused

    for label, data, reason in (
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
    ):
        base, claude, _ = fresh(["rules/x.md"])
        live = claude / "settings.json"
        if label == "a symlink":
            (base / "outside.json").write_text("{}\n")
            live.symlink_to(base / "outside.json")
        elif label == "a directory":
            live.mkdir()
        elif data is not None:
            live.write_bytes(data)
        before = _snapshot(base)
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
                and _snapshot(base) == before
            ),
            "a settings.json that is "
            f"{label} exits 2 with one line that names it and the reason, and no file changes: "
            f"{code}, {lines[-3:]}",
        )

    base, claude, _ = fresh(["rules/x.md"])
    live = claude / "settings.json"
    live.write_text('{"model": "opus", "env": {"X": "1"}}\n')
    before = _snapshot(base)

    def make_denied(
        real: Callable[..., os.stat_result],
    ) -> Callable[..., os.stat_result]:
        def call(path: os.PathLike[str] | str | int, *args: object, **kwargs: object) -> os.stat_result:
            if not isinstance(path, int) and os.fspath(path) == str(live):
                raise PermissionError(errno.EPERM, "Operation not permitted", str(live))
            return real(path, *args, **kwargs)

        return call

    with (
        mock.patch.object(os, "stat", make_denied(os.stat)),
        mock.patch.object(os, "lstat", make_denied(os.lstat)),
    ):
        code, text = inproc(base, None, apply=True)
    lines = text.strip().splitlines()
    case(
        lambda: (
            code == 2
            and len(lines) == 1
            and str(live) in lines[0]
            and "cannot be read" in lines[0]
            and _snapshot(base) == before
        ),
        f"a settings.json whose stat is denied exits 2 with one line that names it, and no file changes: "
        f"{code}, {lines[-3:]}",
    )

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
            and all(s in p.stdout for s in ("surface", "compare", "selftest", "twins"))
        ),
        f"`harness settings --help` lists no install and no domains, and each exits 2: {p.returncode}, "
        f"{[g.returncode for g in gone]}, {gone[-1].stderr.strip()[-120:]!r}",
    )


def _stray_moved_and_stamp_cases(scratch: _Scratch, tmp: pathlib.Path, inproc: _InprocFn) -> None:
    """Stray settings warnings, `MOVED`, `CLAUDE.md` imports, stamp digest, and Edit deny coverage."""
    claude_ad = _adapter()
    rule_head = _ic().RULE_HEAD
    fresh, run, case, tail, mode = scratch.fresh, scratch.run, scratch.case, scratch.tail, scratch.mode

    base, _, _ = fresh()
    research = base / "home" / "Research"
    for rel, data in (
        ("Research/.claude/settings.local.json", '{"permissions": {"allow": ["Bash(gh issue *)"]}}\n'),
        ("Research/Knowledge/.claude/settings.json", '{"permissions": {"deny": ["Read(x)"]}}\n'),
        ("Research/Broken/.claude/settings.local.json", "{\n"),
        ("Research/Empty/.claude/settings.json", ""),
    ):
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
        "`harness install` warns about the permission rules outside ~/.claude/settings.json: "
        f"{code}, {tail(text)}",
    )
    case(
        lambda: str(research / "Empty" / ".claude" / "settings.json") not in text,
        f"an empty settings file is no warning of `harness install`: {tail(text)}",
    )
    base, _, _ = fresh()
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
        "a directory of ~/Research that cannot be searched is a warning of `harness install`: "
        f"{code}, {tail(text)}",
    )
    for kind, value in (("allow", '"Bash(x)"'), ("ask", '{"Bash(y)": 1}'), ("deny", "5")):
        base, _, _ = fresh()
        stray = base / "home" / "Research" / ".claude" / "settings.local.json"
        stray.parent.mkdir(parents=True)
        stray.write_text(f'{{"permissions": {{"{kind}": {value}}}}}\n')
        code, text = run(base)
        lines = [row for row in text.splitlines() if str(stray) in row]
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

    def repo_source(rel: str) -> pathlib.Path:
        return REPO / rel if "/" in rel else REPO / "adapters" / "claude" / rel

    base, claude, _ = fresh()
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
    own = sorted(f"{d}/{p.name}" for d in ("agents", "rules") for p in (REPO / d).glob("*.md"))
    unlisted = [rel for rel in own if rel not in MOVED]
    case(
        lambda: bool(own) and not unlisted, f"MOVED names each agent and rule of this repository: {unlisted}"
    )

    def imports() -> list[str]:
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

    base, _, _ = fresh(["instructions/research-tree.md"])
    with contextlib.redirect_stdout(io.StringIO()):
        planned_set = {dst for dst, _, _ in claude_ad.claude_plan(render_profile.load(base / "profile.toml"))}
    case(
        lambda: "RTK.md" in imports() and all(i in planned_set for i in imports()),
        f"each @ import of CLAUDE.md has a source in the plan: {imports()}, "
        f"{[i for i in imports() if i not in planned_set]} with none",
    )

    _stamp_and_edit_deny_cases(scratch, tmp, inproc, rule_head, mode)


def _stamp_and_edit_deny_cases(
    scratch: _Scratch,
    tmp: pathlib.Path,
    inproc: _InprocFn,
    rule_head: str,
    mode: Callable[[pathlib.Path], int],
) -> None:
    """Stamp digest, second-checkout stamp parity, `harness` profile key, and Edit deny coverage."""
    claude_ad = _adapter()
    inst = _install()
    fresh, run, case, tail = scratch.fresh, scratch.run, scratch.case, scratch.tail

    hook = inst.drift_hook()
    stamp_line = re.compile(rf"^~/\.claude/{re.escape(inst.STAMP)}\s+(\S+)", re.M)
    base, claude, tree = fresh(["rules/x.md", "README.md", "agents/private.md"])
    code, text = run(base, "--apply")
    again, text2 = run(base)

    def stamp() -> dict[str, JsonValue]:
        return _json_obj((claude / inst.STAMP).read_text(), inst.STAMP)

    sources: list[list[object]] = [
        *([str(REPO / d), d, [], []] for d in ("agents", "skills", "rules", "instructions", "commands")),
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
            and mode(claude / inst.STAMP) == 0o644
        ),
        f"--apply writes the stamp over the five neutral directories, adapters/claude/, hooks/ and the tree "
        f"instructions, and the dry run after it "
        f"finds it identical: {code}, {again}, {stamp_line.findall(text)}, {stamp_line.findall(text2)}",
    )
    (tree / "rules" / "x.md").write_text(f"{rule_head}an edit\n")
    code, text = run(base)
    case(
        lambda: code == 1 and stamp_line.findall(text) == ["REPLACE"],
        f"an edit in the tree instructions makes the stamp a change: {code}, {stamp_line.findall(text)}",
    )
    profile = render_profile.load(base / "profile.toml")
    with mock.patch.dict(os.environ, HOME=str(base / "home")), contextlib.redirect_stdout(io.StringIO()):
        plan_entries = claude_ad.claude_plan(profile)
    planned = [dst for dst, _, _ in plan_entries]
    case(
        lambda: (
            [dst for dst, _, _ in hook.files(sources)] == planned
            and len(planned) > 50
            and hook.digest(sources) == hook.digest_of(plan_entries)
        ),
        f"the hook's files are the {len(planned)} planned files, in the same order, with the planned bytes "
        f"and modes: {sorted(set(planned) ^ {dst for dst, _, _ in hook.files(sources)})}",
    )

    base, claude, tree = fresh(["rules/x.md"])

    def julia_env_and_an_edit(_apply: object) -> int:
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

    other = tmp / "checkout-2"
    git_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    git_bin = shutil.which("git")
    listed = (
        subprocess.run(
            [git_bin, "ls-files", "-z"],
            cwd=REPO,
            capture_output=True,
            text=True,
            env=git_env,
            check=False,
            timeout=60,
        ).stdout
        if git_bin is not None
        else ""
    )
    for rel in filter(None, listed.split("\0")):
        if (REPO / rel).is_file():
            (other / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / rel, other / rel)
    base, claude, tree = fresh(["rules/x.md"])
    code, text = run(base, "--apply")
    first = (claude / inst.STAMP).read_bytes() if code == 0 else b""

    def run_other(*argv: str) -> tuple[int, str]:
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
    second = (claude / inst.STAMP).read_bytes() if (claude / inst.STAMP).is_file() else b""
    named = (
        [_as_list(s)[0] for s in _as_list(_json_obj(second.decode(), inst.STAMP)["sources"])]
        if second
        else []
    )
    warning_opt = hook.check(str(base / "home"))
    case(
        lambda: (
            code == 0
            and stamp_line.findall(text2) == ["already"]
            and applied == 0
            and second == first
            and named == [s[0] for s in sources[:-1]] + [str(tree)]
            and warning_opt is None
        ),
        "a dry run and an --apply from a second checkout find the stamp identical, and it names the "
        f"profile's checkout: {code}, {dry}, {applied}, {stamp_line.findall(text2)}, {named[:1]}, "
        f"{warning_opt!r}, {tail(text3)}",
    )
    _stamp_profile_and_edit_deny_cases(scratch, base, tree, planned)


def _stamp_profile_and_edit_deny_cases(
    scratch: _Scratch, base: pathlib.Path, tree: pathlib.Path, planned: list[str]
) -> None:
    """`harness` profile key validation for stamp sources and `Edit` deny coverage."""
    claude_ad = _adapter()
    inst = _install()
    case = scratch.case
    profile = render_profile.load(base / "profile.toml")

    unset = base / "profile-without-harness.toml"
    unset.write_text(re.sub(r"(?m)^harness = .*\n", "", (base / "profile.toml").read_text()))

    def planned_stamp(value: str | None) -> list[object] | str:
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
                files = claude_ad.plan(ctx).files
        except HarnessError as e:
            return str(e)
        stamp_bytes = next(
            cast("bytes", f[1]) for f in files if isinstance(f[0], pathlib.Path) and f[0].name == inst.STAMP
        )
        return [_as_list(s)[0] for s in _as_list(_json_obj(stamp_bytes.decode(), inst.STAMP)["sources"])]

    repository = [str(REPO / d) for d in NEUTRAL] + [str(CLAUDE_ADAPTER), str(REPO / "hooks")]
    elsewhere = ["/elsewhere/Harness/" + d for d in NEUTRAL] + [
        "/elsewhere/Harness/adapters/claude",
        "/elsewhere/Harness/hooks",
    ]
    for value, expected in (
        ("/elsewhere/Harness", [*elsewhere, str(tree)]),
        ("/elsewhere/Harness/", [*elsewhere, str(tree)]),
        (None, [*repository, str(tree)]),
    ):
        got = planned_stamp(value)
        case(
            lambda: got == expected,
            f"the planned stamp with harness = {value!r} names the sources "
            f"{got if isinstance(got, str) else got[:1]}",
        )
    for value in ("relative/Harness", ""):
        got = planned_stamp(value)
        case(
            lambda: isinstance(got, str) and got.startswith("harness: ") and "absolute path" in got,
            f"a profile with harness = {value!r} exits 2 and names the key: "
            f"{got if isinstance(got, str) else got[:1]}",
        )
    listed_prof = base / "profile-harness-list.toml"
    listed_prof.write_text('harness = ["/elsewhere/Harness"]\n' + unset.read_text())
    try:
        refusal = f"loaded {render_profile.load(listed_prof)}"
    except HarnessError as e:
        refusal = str(e)
    case(
        lambda: str(listed_prof) in refusal and "`harness`" in refusal and "a string" in refusal,
        f"a profile with harness = ['/elsewhere/Harness'] exits 2 and names the key: {refusal}",
    )

    def edit_rule(pattern: str) -> re.Pattern[str]:
        parts = re.split(r"(\*\*/?|\*)", pattern)
        return re.compile(
            "".join(".*" if p.startswith("**") else "[^/]*" if p == "*" else re.escape(p) for p in parts)
            + r"\Z"
        )

    proposal = _json_obj(render_profile.render_file(PROPOSAL, profile), str(PROPOSAL))
    denies = [
        edit_rule(r[len("Edit(") : -1])
        for r in _as_str_list(_as_dict(proposal["permissions"])["deny"])
        if r.startswith("Edit(")
    ]
    root = "/" + profile.home + "/.claude/"
    open_paths = (
        "skills/synced/s/SKILL.md",
        f"projects/{profile.memory_project}/memory/m.md",
        "plans/p.md",
        "workflows/w.md",
        "skills/.claude/.cc-writes/x",
        "history.jsonl",
    )
    for rel in (*planned, inst.STAMP):
        case(
            lambda: any(d.match(root + rel) for d in denies),
            f"~/.claude/{rel} is an Edit deny of the settings template",
        )
    for rel in open_paths:
        case(
            lambda: not any(d.match(root + rel) for d in denies),
            f"~/.claude/{rel} is not an Edit deny of the settings template",
        )


def kaimon_cases(scratch: _Scratch) -> None:
    """The Kaimon entry of each .claude.json: no file, no entry and a warning; no token file, each
    file left and one warning; a file that the sandbox hides not reported as missing; the entry
    with the token of the file set and every other byte kept, mode 600, no backup, the token never
    printed; an old entry and an old token replaced; and a file that the install cannot merge left
    as it is, as a refusal of the plan."""
    claude_ad = _adapter()
    fresh, run, case, tail, mode = (
        scratch.fresh,
        scratch.run,
        scratch.case,
        scratch.tail,
        scratch.mode,
    )
    line = re.compile(r"^(~/(?:\.config/claudex/)?\.claude\.json)\s+(.+)$", re.M)

    base, _, _ = fresh()
    home = base / "home"
    configs = [home / ".claude.json", home / claude_ad.CLAUDEX / ".claude.json"]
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
    real_lstat = os.lstat

    def hiding(path: os.PathLike[str] | str | bytes, *args: object, **kwargs: object) -> os.stat_result:
        if not isinstance(path, bytes) and pathlib.Path(path) == configs[1]:
            raise PermissionError(errno.EPERM, "Operation not permitted", str(path))
        return real_lstat(path, *args, **kwargs)

    with mock.patch.object(os, "lstat", hiding):
        _, hidden, _ = claude_ad.kaimon_files(home)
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
    got = [_json_obj(c.read_text(), str(c)) for c in configs]
    want = claude_ad.kaimon_entry("fake-token-of-the-cases")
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
    got = [_json_obj(c.read_text(), str(c)) for c in configs]
    case(
        lambda: (
            code == 0
            and _as_dict(got[0]["mcpServers"])["kaimon"]
            == _as_dict(got[1]["mcpServers"])["kaimon"]
            == claude_ad.kaimon_entry("another-token")
            and all(mode(c) == 0o600 for c in configs)
            and not [p for c in configs for p in c.parent.glob(".claude.json.bak-*")]
        ),
        f"a new token in the file is the bearer of both entries, and no backup holds the old one: "
        f"{code}, {got}",
    )

    _kaimon_refusal_and_lean_cases(scratch)


def _kaimon_refusal_and_lean_cases(scratch: _Scratch) -> None:
    """Malformed/symlink `.claude.json` refusals and `lean-lsp` merge in `.claude.json`."""
    fresh, run, case, refused, tail = scratch.fresh, scratch.run, scratch.case, scratch.refused, scratch.tail

    def with_token(target_base: pathlib.Path) -> None:
        path = target_base / "home" / ".config" / "kaimon" / "auth-token"
        path.parent.mkdir(parents=True)
        fsutil.write_private(path, b"fake-token-of-the-cases\n")

    for label, text in (
        ("whose mcpServers is no object", '{"mcpServers": []}\n'),
        ("that is no JSON", "{\n"),
        ("that holds a key twice", '{"a": 1, "a": 2}\n'),
    ):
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
    base, _, _ = fresh()
    with_token(base)
    (base / "home" / ".claude.json").write_text("{}\n", encoding="utf-8")
    profile_path = base / "profile.toml"
    profile_path.write_text(
        'lean_project = "~/Research/ExampleFormal"\n' + profile_path.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    code, out = run(base, "--apply")
    got_lean = _as_dict(jsonio.load(base / "home" / ".claude.json"))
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
