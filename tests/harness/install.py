"""The cases of `harness.install`: malformed profiles and models.toml, adapter loading,
`behind_origin`, `install_cases` suites, and `tests/harness/sandbox.py`'s `install_file_cases`."""

import importlib.util
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from typing import Protocol, cast
from unittest import mock

from harness import REPO, HarnessError, frontends, install, install_cases
from harness import profile as profile_module
from harness.install import behind_origin

type Check = Callable[[object, str], None]


class _SandboxTests(Protocol):
    def install_file_cases(self, check: Check, root: pathlib.Path) -> None: ...


class _Scratch(Protocol):
    def fresh(self) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]: ...
    def env(self, base: pathlib.Path) -> dict[str, str]: ...


class _InstallCases(Protocol):
    def precondition_cases(self, check: Check, tmp: pathlib.Path) -> None: ...
    def restart_cases(self, check: Check, tmp: pathlib.Path) -> None: ...
    def setup_guard_cases(self, check: Check, tmp: pathlib.Path) -> None: ...
    def target_cases(self, check: Check, tmp: pathlib.Path) -> None: ...
    def setup_cases(self, check: Check, tmp: pathlib.Path) -> None: ...
    def private_write_cases(self, check: Check, tmp: pathlib.Path) -> None: ...
    def replace_directory_cases(self, check: Check, tmp: pathlib.Path) -> None: ...


def _sandbox_test_module() -> _SandboxTests:
    """Load `tests/harness/sandbox.py` for its `install_file_cases`."""
    path = REPO / "tests" / "harness" / "sandbox.py"
    name = "harness_test_harness_sandbox"
    if (loaded := sys.modules.get(name)) is not None:
        return cast("_SandboxTests", loaded)
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise HarnessError(f"{path}: gives no module spec")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return cast("_SandboxTests", module)


def _copy_adapters(repo: pathlib.Path, extra: dict[str, str] | None = None) -> None:
    """Copy every frontend's `adapters/<frontend>/adapter.py` and, when present, its external
    `tests/adapters/<frontend>.py` into `repo`, appending any snippet from `extra` to the adapter."""
    additions = extra or {}
    for frontend in frontends.FRONTENDS:
        (repo / "adapters" / frontend).mkdir(parents=True)
        text = (REPO / "adapters" / frontend / "adapter.py").read_text()
        (repo / "adapters" / frontend / "adapter.py").write_text(text + additions.get(frontend, ""))
        ext_test = REPO / "tests" / "adapters" / f"{frontend}.py"
        if ext_test.is_file():
            (repo / "tests" / "adapters").mkdir(parents=True, exist_ok=True)
            (repo / "tests" / "adapters" / f"{frontend}.py").write_text(ext_test.read_text())


def behind_cases(check: Check, tmp: pathlib.Path) -> None:
    """`behind_origin` on a scratch repository: a checkout behind its `origin/main` warns with the
    count; one level with it, one ahead of it, one with no `origin/main` and a directory with no
    repository do not."""
    repo = tmp / "behind"
    repo.mkdir()
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "case",
        "GIT_AUTHOR_EMAIL": "case@example.org",
        "GIT_COMMITTER_NAME": "case",
        "GIT_COMMITTER_EMAIL": "case@example.org",
    }

    program = shutil.which("git") or "git"

    def git(*args: str) -> str:
        return subprocess.run(
            [program, *args], cwd=repo, env=env, check=True, capture_output=True, text=True, timeout=60
        ).stdout.strip()

    git("init", "-q", "-b", "main")
    check(behind_origin(repo) is None, "a checkout with no origin/main gets no warning")
    commits: list[str] = []
    for n in range(3):
        git("commit", "-q", "--allow-empty", "-m", f"c{n}")
        commits.append(git("rev-parse", "HEAD"))
    for head, origin, expected in [
        (2, 2, None),
        (0, 2, "2 commit(s) behind"),
        (1, 2, "1 commit(s) behind"),
        (2, 0, None),
    ]:
        git("update-ref", "refs/remotes/origin/main", commits[origin])
        git("reset", "-q", "--hard", commits[head])
        got = behind_origin(repo)
        ok = (
            got is None
            if expected is None
            else got is not None and expected in got[0] and str(repo) in got[0]
        )
        check(ok, f"HEAD at c{head}, origin/main at c{origin}: {expected or 'no warning'} -> {got}")
    plain = tmp / "no-repository"
    plain.mkdir()
    check(behind_origin(plain) is None, "a directory with no repository gets no warning")


def load_cases(check: Check, tmp: pathlib.Path) -> None:
    """An adapter that fails to load, or that lacks a member of the interface, makes `harness
    install --apply` exit 2 with its path, and its line where it has one, before any frontend
    writes; no adapter is skipped. The adapters load from a copy below `tmp`, with
    `frontends.REPO` set to it in the process of the install. Then `frontends.load()` twice in this
    process on an adapter that lacks a member, and once on a clean copy with external adapter tests."""
    scratch = cast("_Scratch", install_cases.Scratch(check, tmp / "homes"))
    run = (
        "import pathlib, sys; sys.path.insert(0, sys.argv[1]); from harness import cli, frontends; "
        "frontends.REPO = pathlib.Path(sys.argv[2]); sys.exit(cli.main(sys.argv[3:]))"
    )
    first, middle, last = frontends.FRONTENDS[0], frontends.FRONTENDS[1], frontends.FRONTENDS[-1]
    for n, (name, code, said, label) in enumerate(
        [
            (first, "def (:\n", "SyntaxError", "a syntax error"),
            (
                last,
                "raise RuntimeError('broken at import')\n",
                "RuntimeError: broken at import",
                "an exception at import",
            ),
            (last, "raise SystemExit(3)\n", "SystemExit: 3", "a SystemExit at import"),
            (middle, "del plan\n", "plan", "no `plan`"),
            (middle, "del RESTART\n", "RESTART", "no `RESTART`"),
        ]
    ):
        base, _, _ = scratch.fresh()
        repo = tmp / f"repo{n}"
        _copy_adapters(repo, {name: code})
        path = repo / "adapters" / name / "adapter.py"
        line = len(path.read_text().splitlines())
        before = sorted(base.rglob("*"))
        env = scratch.env(base)
        p = subprocess.run(
            [
                sys.executable,
                "-c",
                run,
                str(REPO / "lib"),
                str(repo),
                "--profile",
                str(base / "profile.toml"),
                "--models",
                str(REPO / "examples" / "models.toml"),
                "install",
                "--apply",
            ],
            capture_output=True,
            text=True,
            env=env,
            cwd=base,
            check=False,
            timeout=60,
        )
        after = sorted(base.rglob("*"))
        where = f"{path}:{line}: " if name != middle else f"{path}: "
        check(
            p.returncode == 2
            and where in p.stderr
            and said in p.stderr
            and "Traceback" not in p.stderr
            and after == before,
            f"an adapter with {label} exits 2 with its path{' and line' * (name != middle)}, and nothing is "
            f"written: {p.returncode}, {len(after) - len(before)} new paths, {p.stderr.strip()[-200:]!r}",
        )

    # `frontends.load()` twice in one process, on a scratch adapter that lacks a member: each call
    # raises, and the adapter is not left in `sys.modules`, so the second call loads it again.
    repo = tmp / "repo-twice"
    _copy_adapters(repo, {middle: "del plan\n"})
    key = f"harness_adapter_{middle}"
    results: list[tuple[str | None, bool]] = []
    with mock.patch.dict(sys.modules), mock.patch.object(frontends, "REPO", repo):
        for name in frontends.FRONTENDS:
            sys.modules.pop(f"harness_adapter_{name}", None)
        for _ in range(2):
            try:
                frontends.load()
                raised = None
            except HarnessError as e:
                raised = str(e)
            results.append((raised, key in sys.modules))
    check(
        all(raised is not None and "defines no plan" in raised and not held for raised, held in results),
        f"frontends.load() twice on an adapter with no `plan`: HarnessError both times, and {key} is absent "
        f"from sys.modules after each: {results}",
    )

    # A clean scratch copy preserves external `tests/adapters/<frontend>.py` suites so `frontends.load()`
    # succeeds for adapters whose `selftest` lives externally (such as `antigravity`).
    clean_repo = tmp / "repo-external-selftest"
    _copy_adapters(clean_repo)
    loaded_names: list[str] = []
    clean_err: str | None = None
    with mock.patch.dict(sys.modules), mock.patch.object(frontends, "REPO", clean_repo):
        for name in frontends.FRONTENDS:
            sys.modules.pop(f"harness_adapter_{name}", None)
        try:
            loaded_names = [cast("str", mod.NAME) for mod in frontends.load()]
        except HarnessError as e:
            clean_err = str(e)
    check(
        clean_err is None
        and loaded_names == list(frontends.FRONTENDS)
        and (clean_repo / "tests" / "adapters" / "antigravity.py").is_file(),
        f"scratch copy loads adapters with external tests/adapters/<frontend>.py cleanly: "
        f"loaded={loaded_names}, err={clean_err!r}",
    )


def boot_and_frontends_cases(check: Check, tmp: pathlib.Path) -> None:
    """`install.boot()` caches `bin/harness` loaded via `SourceFileLoader`, and `frontends` shared
    helpers preserve their per-frontend contracts."""
    first = install.boot()
    second = install.boot()
    check(
        first is second
        and first.STAMP == ".harness-sync"
        and first.interpreter("/opt/env") == "/opt/env/bin/python"
        and issubclass(first.Refusal, Exception),
        f"install.boot() caches bin/harness module with expected symbols: {first.__name__}",
    )
    dummy = profile_module.load(profile_module.DUMMY)
    lean_prof = profile_module.Profile(
        home="/h",
        harness="/h/Research/Harness",
        tree_agents="/h/tree",
        launchd_prefix="org.example",
        memory_project="p",
        org=("example-org",),
        repository_roots=("/r",),
        leak=("example-user",),
        autocommit_branch="main",
        lean_project="/h/Research/Formal",
    )
    plain_lean = frontends.lean_lsp_entry(lean_prof)
    stdio_lean = frontends.lean_lsp_entry(lean_prof, stdio_type=True)
    check(
        plain_lean
        == {
            "command": "/h/.local/bin/lean-lsp-mcp",
            "args": [],
            "env": {"LEAN_PROJECT_PATH": "/h/Research/Formal"},
        }
        and stdio_lean
        == {
            "type": "stdio",
            "command": "/h/.local/bin/lean-lsp-mcp",
            "args": [],
            "env": {"LEAN_PROJECT_PATH": "/h/Research/Formal"},
        }
        and frontends.lean_lsp_entry(dummy) is None,
        f"frontends.lean_lsp_entry preserves stdio_type=False/True shapes and None when unset: "
        f"{plain_lean}, {stdio_lean}",
    )
    check(
        frontends.KAIMON_URL == "http://127.0.0.1:2828/"
        and frontends.json_value('{"a": 1}', "case") == {"a": 1}
        and "agents/judge.md" in frontends.generated_comment("judge"),
        "frontends exports KAIMON_URL, json_value and generated_comment",
    )
    interpreted_bytes = frontends.interpreted('{"deny": ["/x"]}')
    check(
        type(interpreted_bytes) is bytes
        and frontends.json_value(interpreted_bytes.decode(), "case")["python"]
        == str(install.python_interpreter()),
        "frontends.interpreted returns UTF-8 bytes with python set to install.python_interpreter()",
    )
    token_home = tmp / "tok"
    missing_tok, missing_warn = frontends.kaimon_token(token_home, "; none")
    check(
        missing_tok is None and missing_warn is not None and missing_warn[0].endswith("; none."),
        f"frontends.kaimon_token warns on missing token: {missing_warn}",
    )
    tok_file = token_home / ".config" / "kaimon" / "auth-token"
    tok_file.parent.mkdir(parents=True)
    tok_file.write_text("secret-token\n", encoding="utf-8")
    check(
        frontends.kaimon_token(token_home, "; none") == ("secret-token", None),
        "frontends.kaimon_token reads stripped token from regular file",
    )
    mcp_file = tmp / "mcp.json"
    merged = frontends.merge_mcp(mcp_file, {"kaimon": {"url": frontends.KAIMON_URL}})
    check(
        frontends.json_value(merged.decode(), "mcp")
        == {"mcpServers": {"kaimon": {"url": frontends.KAIMON_URL}}}
        and frontends.read_regular(mcp_file, "; refused") is None,
        "frontends.merge_mcp creates mcpServers and read_regular returns None for missing file",
    )


def selftest() -> tuple[int, int]:
    """A malformed profile or models.toml exits 2 with no traceback; then `load_cases`,
    `install_cases.restart_cases`, `install_cases.precondition_cases`,
    `install_cases.target_cases`, `install_cases.setup_guard_cases`, `install_cases.setup_cases`
    and `tests/harness/sandbox.py`'s `install_file_cases`, the srt settings of the chosen
    frontends and the launcher."""
    cases = cast("_InstallCases", install_cases)
    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  install: {label}")

    harness = [sys.executable, str(REPO / "bin" / "harness")]
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        bad = root / "bad.toml"
        for data, argv, label in [
            (b"home = \n", ["--profile", str(bad), "get", "home"], "a profile that is not TOML"),
            (b'home = "\xff"\n', ["--profile", str(bad), "get", "home"], "a profile that is not UTF-8"),
            (
                b"[x]\n# \xff\n",
                ["--profile", str(profile_module.DUMMY), "--models", str(bad), "install"],
                "a models.toml that is not UTF-8",
            ),
        ]:
            bad.write_bytes(data)
            p = subprocess.run(harness + argv, capture_output=True, text=True, check=False, timeout=60)
            check(
                p.returncode == 2 and str(bad) in p.stderr and "Traceback" not in p.stderr,
                f"{label} exits 2 and names the file: {p.returncode}, {p.stderr.strip()[-200:]!r}",
            )
        # A table of the tiers with an old key, Claude Code's name of a tier, exits 2 and names the rename.
        example = (REPO / "examples" / "models.toml").read_text()
        for table, old, new in [
            ("[claude]", "opus", "large"),
            ("[models]", "opus", "large"),
            ("[models]", "sonnet", "medium"),
            ("[omp.models]", "opus", "large"),
            ("[omp.models]", "sonnet", "medium"),
            ("[omp.models]", "haiku", "small"),
        ]:
            at = example.index(table + "\n") + len(table) + 1
            bad.write_text(example[:at] + f'{old} = "provider-a/large-model"\n' + example[at:])
            p = subprocess.run(
                [*harness, "--profile", str(profile_module.DUMMY), "--models", str(bad), "install"],
                capture_output=True,
                text=True,
                check=False,
                timeout=60,
            )
            check(
                p.returncode == 2
                and str(bad) in p.stderr
                and f"rename {old} to {new}" in p.stderr
                and table in p.stderr
                and "Traceback" not in p.stderr,
                f"a models.toml with {old} = in {table} exits 2, names the file and {new}: {p.returncode}, "
                f"{p.stderr.strip()[-200:]!r}",
            )
        # Old keys in two tables, and no [claude]: one refusal names every rename and the table to add.
        text = example.replace('[claude]\nlarge = "opus"\nmedium = "sonnet"\nsmall = "haiku"\n', "", 1)
        for table, old in [("[models]", "sonnet"), ("[omp.models]", "haiku")]:
            at = text.index(table + "\n") + len(table) + 1
            text = text[:at] + f'{old} = "provider-a/large-model"\n' + text[at:]
        bad.write_text(text)
        p = subprocess.run(
            [*harness, "--profile", str(profile_module.DUMMY), "--models", str(bad), "install"],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        check(
            p.returncode == 2
            and all(
                w in p.stderr
                for w in [
                    "[models]",
                    "rename sonnet to medium",
                    "[omp.models]",
                    "rename haiku to small",
                    "[claude]",
                ]
            ),
            f"old keys in [models] and [omp.models] and no [claude] exit 2 with one message that names "
            f"all three: {p.returncode}, {p.stderr.strip()[-300:]!r}",
        )
        boot_and_frontends_cases(check, root)
        load_cases(check, root)
        cases.restart_cases(check, root)
        cases.precondition_cases(check, root)
        cases.target_cases(check, root)
        cases.setup_guard_cases(check, root)
        cases.setup_cases(check, root)
        behind_cases(check, root)
        cases.private_write_cases(check, root)
        cases.replace_directory_cases(check, root)
        _sandbox_test_module().install_file_cases(check, root / "sandbox")
    return total, wrong
