"""The argument parser of `harness`: one subparser per subcommand."""

import argparse
import importlib
import subprocess
import sys
import types
from collections.abc import Callable, Sequence
from typing import cast

from . import HarnessError
from . import __doc__ as contract

# The modules of lib/harness/; the adapters of lib/harness/frontends.py follow `install`.
MODULE_NAMES: tuple[str, ...] = (
    "install",
    "update",
    "frontmatter",
    "githooks",
    "repos",
    "protection",
    "fmt",
    "profile",
    "skill_triggers",
    "docs",
    "units",
    "script_cases",
    "network",
    "providers",
    "doctor",
    "dotfiles_kit",
    "changelog",
    "mutate",
    "wikilint",
    "environment",
    "strict",
    "jsonio",
    "ownedjson",
    "fsutil",
    "autocommit",
    "setup",
    "jobsandbox",
    "testrun",
    "sandbox",
    "forge",
    "worktree",
)
MODULES: list[object] = list(MODULE_NAMES)

# Top-level subcommand name -> ("module" | "adapter" | "testrun", target name).
# `testrun.selftest()` checks that this table matches every top-level subcommand registered by
# `modules()` and `testrun`.
SUBCOMMANDS: dict[str, tuple[str, str]] = {
    "changelog": ("module", "changelog"),
    "ci-protection": ("module", "protection"),
    "clone": ("module", "repos"),
    "dependents": ("module", "githooks"),
    "doctor": ("module", "doctor"),
    "dotfiles-kit": ("module", "dotfiles_kit"),
    "format": ("module", "fmt"),
    "get": ("module", "profile"),
    "githooks": ("module", "githooks"),
    "install": ("module", "install"),
    "leaks": ("module", "profile"),
    "mutate": ("module", "mutate"),
    "permissions": ("adapter", "opencode"),
    "render": ("module", "profile"),
    "repos": ("module", "repos"),
    "settings": ("adapter", "claude"),
    "setup": ("module", "setup"),
    "skill-triggers": ("module", "skill_triggers"),
    "test": ("testrun", "testrun"),
    "trust": ("adapter", "claude"),
    "update": ("module", "update"),
    "wiki-lint": ("module", "wikilint"),
    "wiki-lint-hook": ("module", "githooks"),
    "workflows": ("module", "githooks"),
    "worktree": ("module", "worktree"),
}


def _load_module(entry: object) -> types.ModuleType:
    if isinstance(entry, str):
        return importlib.import_module(f"harness.{entry}")
    return cast("types.ModuleType", entry)


def modules() -> list[types.ModuleType]:
    """The modules that register a subcommand or hold test cases (MODULES), with each adapter
    after `install`."""
    frontends = importlib.import_module("harness.frontends")
    adapters = cast("list[types.ModuleType]", frontends.load())
    loaded = [_load_module(entry) for entry in MODULES]
    if not loaded:
        return list(adapters)
    return [loaded[0], *adapters, *loaded[1:]]


_DEFAULT_MODULES = modules


def peek_subcommand(argv: Sequence[str]) -> str | None:
    """The subcommand name in `argv` after global options, or None when none is clear."""
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("--profile", "--models"):
            if i + 1 >= len(argv) or argv[i + 1].startswith("-"):
                return None
            i += 2
            continue
        if arg.startswith(("--profile=", "--models=")):
            i += 1
            continue
        if arg.startswith("-"):
            return None
        return arg
    return None


def _register_one(sub: object, name: str) -> None:
    """Import and register only the module or adapter that owns subcommand `name`."""
    kind, target = SUBCOMMANDS[name]
    if kind == "testrun":
        testrun = importlib.import_module("harness.testrun")
        cast("Callable[[object, Callable[[], list[types.ModuleType]]], None]", testrun.register)(sub, modules)
        return
    if kind == "adapter":
        frontends = importlib.import_module("harness.frontends")
        mod = cast("types.ModuleType", frontends.adapter(target))
    else:
        mod = importlib.import_module(f"harness.{target}")
    cast("Callable[[object], None]", mod.register)(sub)


def _register_all(sub: object) -> None:
    """Load every module and adapter and register every subcommand."""
    testrun = importlib.import_module("harness.testrun")
    for module in modules():
        if module is not testrun and hasattr(module, "register"):
            cast("Callable[[object], None]", module.register)(sub)
    cast("Callable[[object, Callable[[], list[types.ModuleType]]], None]", testrun.register)(sub, modules)


def dispatch(args: argparse.Namespace) -> int:
    """`args.run(args)`, the subcommand. A program that runs longer than its timeout raises
    HarnessError, which names the program's command and the timeout."""
    run = cast("Callable[[argparse.Namespace], int]", args.run)
    try:
        return run(args)
    except subprocess.TimeoutExpired as e:
        # The harness runs each program from a list of arguments, never from a shell string.
        command = " ".join(map(str, cast("Sequence[object]", e.cmd)))
        raise HarnessError(f"`{command}` takes more than {e.timeout:g} s") from None


def main(argv: Sequence[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(
        prog="harness", description=contract, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--profile", metavar="F", help="the private profile, instead of the default path")
    ap.add_argument(
        "--models", metavar="F", help="the model tables, instead of models.toml beside the profile"
    )
    sub = ap.add_subparsers(dest="subcommand", metavar="<subcommand>", required=True)
    patched = modules is not _DEFAULT_MODULES or tuple(MODULES) != MODULE_NAMES
    chosen = None if patched else peek_subcommand(args_list)
    try:
        if chosen is not None and chosen in SUBCOMMANDS:
            _register_one(sub, chosen)
        else:
            _register_all(sub)
    except HarnessError as e:
        print(f"harness: {e}", file=sys.stderr)
        return 2
    args = ap.parse_args(args_list)
    try:
        return dispatch(args)
    except HarnessError as e:
        print(f"harness {args.subcommand}: {e}", file=sys.stderr)
        return 2
