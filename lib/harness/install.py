"""Install the configuration of each frontend that lib/harness/frontends.py names and the profile's
`[setup]` chooses, the Julia environment of the scripts with the `julia` component, and the Python
environment of the harness.

    harness install [--apply] [--force]

`--force` replaces a file that a plan refuses to replace; the adapter that refuses says which.

The installed configuration is deny-write from a session on purpose. The canonical copies therefore
live in this repository, and this subcommand installs them — the same arrangement as githooks/
and launchagents/.

What it installs:
  Project.toml                     -> ~/.local/share/research-harness/julia/ ($RESEARCH_HARNESS_JULIA),
                                      instantiated: the packages the Julia scripts load; only
                                      where `[setup]` chooses the `julia` component
  pyproject.toml, uv.lock          -> ~/.local/share/research-harness/python/ ($RESEARCH_HARNESS_PYTHON),
                                      by `uv sync --locked`, with the `dev` group where `[setup]`
                                      of the profile sets `develop = true`: the interpreter of
                                      `harness`; on every machine
  each chosen frontend's files     -> as the docstring of its adapters/<frontend>/adapter.py says
  sandbox/policy.toml and the      -> ~/.config/research-harness/sandbox/<frontend>.json, the srt
  template's `sandbox` section        settings of each chosen frontend (lib/harness/sandbox.py),
                                      and on Linux its key list <frontend>.keys there
  sandbox/agentbox                 -> ~/.local/bin/agentbox, mode 755, the launcher that starts a
                                      frontend under srt, and with `claude` chosen
                                      ~/.config/research-harness/sandbox/claude-inner-off.json;
                                      only where `[setup]` chooses a frontend
  sandbox/claudex                  -> ~/.local/bin/claudex, mode 755, the launcher that starts
                                      Claude Code with its own sandbox in ~/.config/claudex; with
                                      agentbox, where `[setup]` chooses `claude`
  scripts/gh-token.py              -> ~/.local/bin/gh, mode 755, which runs gh with the token of
                                      the repository's owner; with the launcher
  scripts/sealed.py                -> ~/.local/bin/ghx, ~/.local/bin/glabx and
                                      ~/.local/bin/git-credential-sealed, each mode 755, which run
                                      gh and glab, and answer git as a credential helper, with the
                                      user's own secrets that Touch ID decrypts; with the
                                      launcher, on macOS only
  the forge token store            -> ~/.config/research-harness/forge.gitconfig, mode 600, git's
  ~/.config/research-harness/forge/   credential helpers of the store (lib/harness/forge.py);
                                      only where the store exists

Without `[setup]`, every frontend and the Julia environment are chosen. A layer of a frontend
that is not chosen is neither planned nor removed; `harness doctor` warns about one that is still
installed.

It loads the profile and the model tables, `--models F`, else $RESEARCH_HARNESS_MODELS, else
models.toml beside the profile; examples/models.toml shows them. Then it plans each chosen
frontend, in the order of FRONTENDS (`frontends.planned`), then the srt settings, the launchers
and the gh wrapper (on macOS with the sealed script), then the git configuration of the forge
token store (`forge.plan_files`).
Planning writes nothing, so each refusal that stops the install at once, with exit status 2,
comes before anything is written. `check_files` then checks every target of the Julia
environment, with the `julia` component, of each plan, of the srt settings, the launchers, the
wrapper and the sealed script, and of the forge's file, and refuses a symbolic link or a
directory at a target, also before anything is written. A target with a change
that cannot be written exits 2 there under `--apply`; a dry run prints its whole plan and count
line first, then that refusal, and exits 2. Then it installs the Julia environment, with the
`julia` component, the Python
environment (`install_python_env`), the files of each plan, and the srt settings, the launchers,
the wrapper, the sealed script and the forge's file, in that order, prints the warnings and the
forge's notice (`forge.notice`), and runs the steps of each plan that follow the files. It
prints the installed files with no source, then the count line. After an `--apply`, it prints the
restart line of each frontend whose files or steps changed something, in that order; the two
environments, the srt settings, the launchers, the wrapper, the sealed script and the forge's file
belong to no frontend. A plan's own refusal exits
2 after these lines, once
the rest is installed.

A file that differs from the plan, in its bytes or in its mode, is a change. The plan's check of
a layer that mirrors its sources (`source_files`) and the stamp (`stamp_bytes`),
which the `SessionStart` hook hooks/install-drift.py computes again at each session start, are
here, for the adapter that installs such a layer.
"""

import argparse
import datetime
import functools
import importlib.util
import json
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile
import types
import unicodedata
from collections.abc import Sequence
from importlib.abc import Loader
from importlib.machinery import ModuleSpec
from typing import Any, cast

# `install_cases` imports this module too, and reads its names only when a case runs, so the cycle
# resolves at import.
from . import REPO, HarnessError, changing, forge, frontends, fsutil, install_cases, outcome, sandbox, sources
from . import profile as profile_module

# The stamp that the `SessionStart` hook hooks/install-drift.py compares, at the top of the layer
# whose sources it names; a hidden name, so it is neither a source nor EXTRA.
STAMP = ".harness-install.json"
JULIA = ["julia", "--startup-file=no"]
# The installed copy of the repository's Project.toml, which every Julia script puts in its
# LOAD_PATH. A session cannot write below ~/.local, so it cannot change what the unsandboxed
# updater installs there.
JULIA_ENV = pathlib.Path(
    os.environ.get("RESEARCH_HARNESS_JULIA")
    or pathlib.Path.home() / ".local" / "share" / "research-harness" / "julia"
)
# The width of the label column of the lines that `install_file` prints. `cmd_install` sets it to
# the longest label of the install, so that the status column lines up.
WIDTH = 34


def warn(*lines):
    print()
    print("WARNING: " + "\n         ".join(lines))


def behind_origin(repo=REPO):
    """The warning lines when the checkout `repo` is behind its local `origin/main`, else None.

    It reads the refs as the last fetch left them and fetches nothing, so the install stays
    offline. A checkout with no `origin/main`, or no git, gets no warning."""
    # No `GIT_*` variable of the caller: a `GIT_DIR` that a git hook exports names another repository.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    p = subprocess.run(
        ["git", "rev-list", "--count", "HEAD..refs/remotes/origin/main"],
        cwd=repo,
        capture_output=True,
        text=True,
        env=env,
        check=False,
        timeout=60,
    )
    behind = int(p.stdout) if p.returncode == 0 and p.stdout.strip().isdigit() else 0
    if not behind:
        return None
    return [
        f"the checkout {repo} is {behind} commit(s) behind its origin/main, as its last fetch saw it.",
        "The install reads the checkout as it is. Run `git pull` there, then install again.",
    ]


def install_file(apply, data, dst, label, backup=False, mode=None):
    """Install `data` (bytes) at `dst`, with `mode` when given; 1 when either differs, after the
    change under `apply`. A file with a mode, and a backup, which has mode 0600 whatever the mode of
    the file it keeps, are written by `write_private`, so each has its mode from its first byte. An
    OSError in the write exits 2 with `dst`: `check_files` has run, but a disk can fill after it."""
    same = dst.is_file() and dst.read_bytes() == data
    old = stat.S_IMODE(dst.stat().st_mode) if dst.is_file() else None
    if same and mode in (None, old):
        print(f"{label:<{WIDTH}}  already identical")
        return 0
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    note = f" (backup: {dst.name}.bak-{stamp})" if backup and dst.is_file() and not same else ""
    if same:
        print(f"{label:<{WIDTH}}  MODE {old:04o} -> {mode:04o}")
    else:
        print(f"{label:<{WIDTH}}  {'REPLACE' if dst.is_file() else 'INSTALL'}{note}")
    if apply:
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            # The callers give a path, bytes and a mode or None.
            target, mode_bits = cast("pathlib.Path", dst), cast("int | None", mode)
            if note:
                fsutil.write_private(target.with_name(f"{target.name}.bak-{stamp}"), target.read_bytes())
            if mode_bits is not None:
                fsutil.write_private(target, cast("bytes", data), mode_bits)
            elif not same:
                dst.write_bytes(data)
        except OSError as e:
            where = "" if e.filename in (None, str(dst)) else f" ({e.filename})"
            raise HarnessError(f"{dst} cannot be written: {e.strerror or e}{where}") from None
    return 1


def hidden(name: str) -> bool:
    """A name that is neither a source nor reported as EXTRA."""
    return name.startswith(".") or name == "__pycache__"


def fold(dst: str) -> str:
    """`dst` with case and Unicode form folded, on every platform, as the default macOS volume
    compares names."""
    return unicodedata.normalize("NFC", dst).casefold()


def unreadable(error):
    """The `onerror` of `os.walk`: a directory that cannot be read exits 2."""
    raise HarnessError(f"{error.filename} cannot be read: {error.strerror}")


def drift_hook():
    """The `SessionStart` hook hooks/install-drift.py as a module, for its `digest_of`."""
    # The hook imports the guard's `jsonio` from `guard/` beside it, so hooks/ goes on the path.
    hooks = str(REPO / "hooks")
    if hooks not in sys.path:
        sys.path.append(hooks)
    # A path that ends in `.py` always gets a spec with a source loader.
    spec = cast(
        "ModuleSpec",
        importlib.util.spec_from_file_location("install_drift", REPO / "hooks" / "install-drift.py"),
    )
    module = importlib.util.module_from_spec(spec)
    cast("Loader", spec.loader).exec_module(module)
    return module


def stamp_bytes(sources, plan, harness=None):
    """The stamp of `sources`, each (directory, installed prefix, top-level names not installed,
    top-level directories not installed), and of `plan`, [(installed path, bytes, mode)] of them:
    JSON with each source as [directory, installed prefix, sorted names not installed, sorted
    directories not installed], and the digest of hooks/install-drift.py over the planned paths,
    bytes and modes, which are what the apply installs, each file with the bytes of its source.
    A directory in this checkout is named below `harness`, the profile's checkout of this
    repository, when given, so that every checkout with the same sources writes the same stamp."""

    def named(d):
        return str(
            pathlib.Path(harness, d.relative_to(REPO))
            if harness is not None and d.is_relative_to(REPO)
            else d
        )

    sources = [[named(d), prefix, sorted(skip), sorted(skipped)] for d, prefix, skip, skipped in sources]
    return (
        json.dumps({"sources": sources, "digest": drift_hook().digest_of(plan)}, indent=2) + "\n"
    ).encode()


def source_files(directory):
    """Every file below `directory`, relative to it, in sorted order; none when it is missing.
    A directory that cannot be read, a symlink, and an entry that is neither a file nor a
    directory, such as a FIFO, exit 2."""
    if not directory.is_dir():
        return []
    found = []
    for path, dirs, files in os.walk(directory, onerror=unreadable):
        dirs[:] = [d for d in dirs if not hidden(d)]
        files = [f for f in files if not hidden(f)]
        for name in dirs + files:
            link = os.path.join(path, name)
            if os.path.islink(link):
                raise HarnessError(f"{link} is a symlink; a source holds files and directories only")
        for name in files:
            entry = os.path.join(path, name)
            try:
                regular = stat.S_ISREG(os.stat(entry).st_mode)
            except OSError as e:
                raise HarnessError(f"{entry} cannot be read: {e.strerror}") from None
            if not regular:
                raise HarnessError(
                    f"{entry} is neither a file nor a directory; a source holds files and directories only"
                )
        found += [pathlib.Path(path, f).relative_to(directory) for f in files]
    return sorted(found)


def check_targets(root, shown, plan):
    """Exit 2 on an installed path of `plan`, [(path relative to `root`, …)], or a directory above
    one, `root` included, that is a symlink, and on one that is a directory or not a readable file
    below directories; `shown` is `root` as the messages name it."""
    for dst, *_ in plan:
        parts = pathlib.PurePosixPath(dst).parts
        path = cast(pathlib.Path, root)
        for i in range(len(parts) + 1):
            path = root.joinpath(*parts[:i])
            if path.is_symlink():
                raise HarnessError(f"{path} is a symlink; nothing is written through it")
            if i < len(parts) and path.exists() and not path.is_dir():
                raise HarnessError(f"{path} is not a directory, and {shown}/{dst} is installed below it")
        if path.is_dir():
            raise HarnessError(f"{path} is a directory, where the install writes a file")
        if path.exists() and not (path.is_file() and os.access(path, os.R_OK)):
            raise HarnessError(f"{path} is not a file that can be read, where the install writes a file")


def check_files(files: Sequence[tuple[Any, ...]]) -> str | None:
    """Exit 2, before anything is written, on a target of `files`, [(destination, bytes, mode,
    label, backup, …)] as a Plan holds them, that `check_targets` refuses below the directory that
    holds them all. Then the refusal of the first target that the install cannot change, or None:
    a target whose bytes change and that cannot be written (an existing file, its directory when it
    is backed up, or the nearest directory above a new file), a target with a mode and a change
    whose directory cannot be written, as `write_private` writes a temporary name there and renames
    it, and a target with a mode and a change that another user owns."""
    if not files:
        return None
    root = pathlib.Path(os.path.commonpath([dst.parent for dst, *_ in files]))
    check_targets(root, frontends.home_form(root), [(dst.relative_to(root).as_posix(),) for dst, *_ in files])
    for dst, data, mode, _, *rest in files:
        if not dst.is_file():
            above = next(p for p in dst.parents if p.exists())
            if not os.access(above, os.W_OK | os.X_OK):
                return f"{dst} cannot be written: the directory {above} cannot be written"
            continue
        same, st = dst.read_bytes() == data, dst.stat()
        if not same and not os.access(dst, os.W_OK):
            return f"{dst} cannot be written, and the install changes it"
        # `install_file` writes a backup, and a changed file whenever the plan names a mode, through
        # `write_private`, which writes a temporary name in the directory and renames it.
        backed_up = not same and bool(rest) and bool(rest[0])
        changed = mode is not None and (not same or mode != stat.S_IMODE(st.st_mode))
        if (backed_up or changed) and not os.access(dst.parent, os.W_OK | os.X_OK):
            how = "its backup goes to" if backed_up else "it is replaced in"
            return f"{dst} cannot be written: {how} {dst.parent}, which cannot be written"
        if changed and os.geteuid() not in (0, st.st_uid):
            return f"{dst} cannot change its mode to {mode:04o}: another user is its owner"
    return None


def install_julia_env(apply):
    """Copy Project.toml to JULIA_ENV and instantiate it there; the number of changes."""
    changes = install_file(
        apply, (REPO / "Project.toml").read_bytes(), JULIA_ENV / "Project.toml", "julia/Project.toml"
    )
    if not (JULIA_ENV / "Manifest.toml").is_file():
        print(f"{'julia/Manifest.toml':<{WIDTH}}  INSTANTIATE")
        changes += 1
    if apply and changes:
        # `Pkg.resolve` adds no registry, so a new depot needs General first.
        try:
            p = subprocess.run(  # no timeout: Pkg.instantiate downloads and compiles, a long run
                [
                    *JULIA,
                    f"--project={JULIA_ENV}",
                    "-e",
                    "using Pkg; isempty(Pkg.Registry.reachable_registries()) && "
                    'Pkg.Registry.add("General"); Pkg.resolve(); Pkg.instantiate()',
                ],
                check=False,
            )
        except OSError as e:
            raise HarnessError(
                f"julia cannot be started ({e.strerror}): it is not found on the PATH, or not "
                "executable; install Julia with juliaup"
            ) from None
        if p.returncode != 0:
            raise HarnessError(f"Pkg.instantiate failed in {JULIA_ENV}")
    return changes


@functools.cache
def boot():
    """bin/harness as a module, made once per process: the path of the Python environment, its
    stamp and `sync`, which the start of `harness` uses too. Only a run as a script starts it."""
    path = REPO / "bin" / "harness"
    module = types.ModuleType("harness_boot")
    module.__file__ = str(path)
    exec(compile(path.read_text(), str(path), "exec"), module.__dict__)
    return module


def python_env():
    """The path of the Python environment, as bin/harness finds it; a relative
    $RESEARCH_HARNESS_PYTHON exits 2."""
    try:
        return pathlib.Path(boot().environment_path())
    except boot().Refusal as e:
        raise HarnessError(str(e)) from None


def python_interpreter():
    """The interpreter of the Python environment (`python_env`): its bin/python, the link not
    resolved, as bin/harness's `interpreter` names it. The rendered hook commands run on it."""
    return boot().interpreter(str(python_env()))


def install_python_env(apply, develop, environment):
    """Plan the Python environment at `environment` as one line, and under `apply` sync it with
    `uv sync --locked`, with the `dev` group when `develop`, else `--no-dev`; the number of changes.
    An environment whose interpreter does not start, or whose stamp names another uv.lock or group,
    is a change. A sync that fails exits 2 with its last stderr line."""
    b, environment = boot(), str(environment)
    label = f"{'python environment':<{WIDTH}}"
    if not b.starts(b.interpreter(environment)):
        print(f"{label}  SYNC: no interpreter that starts at {b.interpreter(environment)}")
    elif not b.synced(environment, develop):
        print(
            f"{label}  SYNC: it was not synced with this uv.lock {'with' if develop else 'without'} the dev group"
        )
    else:
        print(f"{label}  already synced")
        return 0
    if apply:
        uv = b.find_uv()
        if uv is None:
            raise HarnessError(
                "uv is not found on the PATH or in ~/.local/bin; install it (on Linux x86_64 and "
                "aarch64, bin/harness fetches it into ~/.local/bin when it starts outside a "
                "session and finds no environment that starts)"
            )
        try:
            b.sync(uv, environment, develop)
        except b.Refusal as e:
            raise HarnessError(str(e)) from None
    return 1


def cmd_install(args):
    global WIDTH
    frontends.load()
    profile = profile_module.load(args.profile)
    develop = profile.setup.develop
    julia = "julia" in profile.setup.components
    # A relative $RESEARCH_HARNESS_PYTHON exits 2 here, before anything is written.
    python = python_env()
    models = profile_module.models_path(args)
    profile_module.read_models(models)
    ctx = types.SimpleNamespace(args=args, profile=profile, models=models, agents=sources.AGENTS, plans={})
    # Only the chosen frontends are planned, listed and installed; `ctx.plans` can also hold the
    # copies of an unchosen Claude Code layer, which the others read.
    adapters = frontends.planned(ctx, profile.setup.frontends)
    plans = [ctx.plans[adapter.NAME] for adapter in adapters]
    # The srt settings of the chosen frontends, the launcher and Claude Code's override belong to no
    # plan, so a change of them prints no restart line; a frontend under the launcher reads them at
    # its next start.
    srt_files = sandbox.plan_files(
        profile,
        profile_module.network_path(cast(argparse.Namespace, args).profile),
        profile.setup.frontends,
        pathlib.Path.home(),
        sandbox.real_tmpdir(),
    )
    # The git configuration of the forge token store belongs to no plan either; a refused store
    # file exits 2 here, before anything is written.
    forge_files = forge.plan_files(pathlib.Path.home())
    WIDTH = max(
        len(label)
        for label in [
            "julia/Manifest.toml",
            "python environment",
            *(f[3] for plan in plans for f in plan.files),
            *(r[0] for plan in plans for r in plan.refused),
            *(f[3] for f in [*srt_files, *forge_files]),
        ]
    )
    # Every target, the Julia environment's, each plan's and those of `srt_files`, is checked before
    # anything is written.
    # A target that cannot be written stops an --apply here, and a dry run after its count line,
    # so that a session, which cannot write the installed files, still sees the plan.
    julia_files = [
        (JULIA_ENV / "Project.toml", (REPO / "Project.toml").read_bytes(), None, "julia/Project.toml")
    ]
    unwritable = [
        r
        for r in [
            check_files(julia_files if julia else []),
            *(check_files(plan.files) for plan in plans),
            check_files([*srt_files, *forge_files]),
        ]
        if r
    ]
    if unwritable and args.apply:
        raise HarnessError(unwritable[0])
    # The two environments belong to no frontend, so their changes count in no plan's. The Julia
    # environment is the `julia` component's.
    apply = cast(argparse.Namespace, args).apply
    environments = (install_julia_env(apply) if julia else 0) + install_python_env(apply, develop, python)
    changed = [0] * len(plans)

    for i, plan in enumerate(plans):
        for label, lines, _ in plan.refused:
            for left, line in zip([label, *[""] * (len(lines) - 1)], lines):
                print(f"{left:<{WIDTH}}  {line}")
        for dst, data, mode, label, *rest in plan.files:
            change = install_file(args.apply, data, dst, label, backup=bool(rest and rest[0]), mode=mode)
            if change and rest[1:]:
                print(rest[1])
            changed[i] += change
    srt_changes = sum(
        install_file(apply, data, dst, label, mode=mode)
        for dst, data, mode, label in [*srt_files, *forge_files]
    )
    # The warnings go before the steps after the files, so that a step that exits 2 leaves them printed.
    for plan in plans:
        for lines in plan.warnings:
            warn(*lines)
    behind = behind_origin()
    if behind:
        warn(*behind)
    forge_notice = forge.notice(pathlib.Path.home())
    if forge_notice:
        print()
        print(forge_notice)
    for i, plan in enumerate(plans):
        for step in plan.after:
            changed[i] += step(args.apply)
    for plan in plans:
        for text in plan.extra:
            print(text)

    changes = environments + srt_changes + sum(changed)
    print(f"\n{changes} change(s) {'made' if args.apply else 'to make'}.")
    # `plans`, and so `changed`, are in the order of `adapters`.
    restarts = [adapter.RESTART for adapter, n in zip(adapters, changed) if n] if args.apply else []
    if restarts:
        print()
        for line in restarts:
            print(line)
    refused = unwritable[:1] + [message for plan in plans for _, _, message in plan.refused]
    if refused:
        raise HarnessError("; ".join(refused))
    return outcome(args, changes)


def sandbox_test_module() -> types.ModuleType:
    """Load `tests/harness/sandbox.py` for its `install_file_cases`."""
    path = REPO / "tests" / "harness" / "sandbox.py"
    name = "harness_test_harness_sandbox"
    if (loaded := sys.modules.get(name)) is not None:
        return loaded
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
    return module


def selftest():
    """A malformed profile or models.toml exits 2 with no traceback; then `load_cases`,
    `install_cases.restart_cases`, `install_cases.precondition_cases`,
    `install_cases.target_cases`, `install_cases.setup_guard_cases`, `install_cases.setup_cases`
    and `tests/harness/sandbox.py`'s `install_file_cases`, the srt settings of the chosen
    frontends and the launcher."""
    from .install_cases import precondition_cases, restart_cases, setup_guard_cases, target_cases

    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  install: {label}")

    harness = [sys.executable, str(REPO / "bin" / "harness")]
    with tempfile.TemporaryDirectory() as tmp:
        bad = pathlib.Path(tmp) / "bad.toml"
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
                harness + ["--profile", str(profile_module.DUMMY), "--models", str(bad), "install"],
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
            harness + ["--profile", str(profile_module.DUMMY), "--models", str(bad), "install"],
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
        load_cases(check, pathlib.Path(tmp))
        restart_cases(check, pathlib.Path(tmp))
        precondition_cases(check, pathlib.Path(tmp))
        target_cases(check, pathlib.Path(tmp))
        setup_guard_cases(check, pathlib.Path(tmp))
        install_cases.setup_cases(check, pathlib.Path(tmp))
        behind_cases(check, pathlib.Path(tmp))
        install_cases.private_write_cases(check, pathlib.Path(tmp))
        install_cases.replace_directory_cases(check, pathlib.Path(tmp))
        cast("Any", sandbox_test_module()).install_file_cases(check, pathlib.Path(tmp) / "sandbox")
    return total, wrong


def behind_cases(check, tmp):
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

    program, where = shutil.which("git") or "git", cast("pathlib.Path", repo)

    def git(*args: str) -> str:
        return subprocess.run(
            [program, *args], cwd=where, env=env, check=True, capture_output=True, text=True, timeout=60
        ).stdout.strip()

    git("init", "-q", "-b", "main")
    check(behind_origin(repo) is None, "a checkout with no origin/main gets no warning")
    commits = []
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


def load_cases(check, tmp):
    """An adapter that fails to load, or that lacks a member of the interface, makes `harness
    install --apply` exit 2 with its path, and its line where it has one, before any frontend
    writes; no adapter is skipped. The adapters load from a copy below `tmp`, with
    `frontends.REPO` set to it in the process of the install. Then `frontends.load()` twice in this
    process on an adapter that lacks a member."""
    from .install_cases import Scratch

    scratch = Scratch(check, tmp / "homes")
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
        for frontend in frontends.FRONTENDS:
            (repo / "adapters" / frontend).mkdir(parents=True)
            text = (REPO / "adapters" / frontend / "adapter.py").read_text()
            (repo / "adapters" / frontend / "adapter.py").write_text(text + code * (frontend == name))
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
    from unittest import mock

    repo = tmp / "repo-twice"
    for frontend in frontends.FRONTENDS:
        (repo / "adapters" / frontend).mkdir(parents=True)
        text = (REPO / "adapters" / frontend / "adapter.py").read_text()
        (repo / "adapters" / frontend / "adapter.py").write_text(text + "del plan\n" * (frontend == middle))
    key = f"harness_adapter_{middle}"
    results = []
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


def register(sub):
    p = changing(
        sub.add_parser(
            "install",
            help="install the configuration of each frontend",
            description="Install the Python environment, the Julia environment of the scripts and the "
            "configuration of each frontend that the profile's [setup] chooses, of Claude Code, OpenCode, "
            "oh-my-pi and Antigravity; without [setup], all four and the Julia environment. Without --apply "
            "it prints the plan and exits 1 when a file would change, 0 when none "
            "would; --apply installs. A refusal exits with status 2.",
        )
    )
    p.add_argument("--force", action="store_true", help="replace a file that the install refuses to replace")
    p.set_defaults(run=cmd_install)
