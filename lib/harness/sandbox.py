"""The `srt` settings of each CLI frontend, rendered from the `sandbox` section of the Claude Code
settings and from sandbox/policy.toml.

`srt` reads one settings file. `harness install` writes one per frontend that the profile's
`[setup]` chooses, `~/.config/research-harness/sandbox/<frontend>.json` (`plan_files`). The
template's `sandbox` section stays the source of the shared lists; the policy file holds only what
`srt` adds: the read limit's `allow` list, and per frontend its `state` paths, its extra
`deny_write` paths, its `own` paths, the template's deny entries that it reads and writes itself
or, under a write deny that keeps them read-only, reads only, its `read_files`, files below a
read deny directory that it reads and does not write, and its `network`, the hosts that it
reaches itself, in the grammar of `network.frontend_entries`, and its `mach_lookup`, the macOS
services that it looks up itself, each by its exact name. The overlay `network.toml` beside the
profile adds the user's hosts to a frontend's `network` in a `[frontend.<name>]` table
(`network.py`).

`srt_settings` gives one frontend's object, as docs/src/components/sandbox.md describes:

  network.allowedDomains     the template's, in order; then the frontend's `network`; without
                             each entry of `network` whose host, its `:port` cut off, an entry
                             of `deniedDomains` without a port matches (`network.denies`)
  network.deniedDomains      the template's, or [] where it has none: srt refuses a file without it
  network.allowLocalBinding  the template's
  network.allowMachLookup    the frontend's `mach_lookup`; no such key where it is empty
  filesystem.allowWrite     the template's, without each entry at or below another frontend's
                             `state` path; then the frontend's `state`; then the machine's
                             `tmpdir`, when given
  filesystem.denyWrite       the template's, without the frontend's `own` and without each
                             literal entry, other than the home directory, strictly above a path
                             of the frontend's `state`; then its `deny_write`
  filesystem.denyRead        the home directory; then the template's; then each path of
                             `credentials.files`; without the frontend's `own`; each literal
                             entry, other than the home directory, strictly above a path of the
                             frontend's read files written as the entry followed by `/*`
  filesystem.allowRead       the policy's `read.allow`; then the frontend's `state`; then its
                             `own`; then its read files
  allowPty                   true, for every frontend: srt then allows pseudo-terminals, which a
                             frontend's terminal user interface needs (macOS only)

A frontend's read files are its `read_files`; on every platform other than Linux they are
followed by the PATH of each of its `{file:PATH}` keys, as written, since the frontend reads such
a key from its file there. On Linux it reads the key from the variable that sandbox/agentbox
exports, and srt denies reads of the original key files through `credentials.files`.

`srt_settings` renders for a `Machine`: its home directory, its `tmpdir`, its `platform`, a value
of `sys.platform`, and its `forge_hosts`, the host names of its forge token store; and with the
frontend's provider keys (`providers.frontend_keys`), which it gets on every platform: their
files are read files elsewhere, and their variables masked on Linux. On Linux (`platform`
"linux") the frontend's `own` loses the forge token store `~/.config/research-harness/forge`,
so `denyRead` holds it, as the template's does, and `allowRead` does not; and srt masks the
forge tokens that sandbox/agentbox exports and the frontend's provider keys, with two more keys,
for the store's host names and the keys' hosts:

  credentials.envVars        AGENTBOX_GITHUB_TOKENS, mode mask, `extract`
                             `[A-Za-z0-9-]+=([A-Za-z0-9_.-]+)`, for github.com, api.github.com
                             and uploads.github.com; GITLAB_TOKEN, mode mask, for the store's
                             other hosts, sorted; GIT_CONFIG_VALUE_0 to _15, each mode mask,
                             `extract` `^Authorization: Basic ([A-Za-z0-9+/=]+)$`, for github.com
                             and the store's other hosts, sorted. Each `extract` has
                             `onExtractNoMatch` deny. Then each provider key's variable, sorted by
                             its name, mode mask without `extract`, for the hosts of the key's
                             `https://` providers, sorted: AGENTBOX_KEY_<NAME> of a {file:} key,
                             VAR of an {env:VAR} key. Each variable keeps only the hosts that
                             `allowedDomains` covers, and one with none is mode deny alone
  network.tlsTerminate       `excludeDomains`: each entry of `allowedDomains`, in order, without a
                             `:` and covering no inject host of `credentials.envVars`

An entry of `allowedDomains`, its `:port` cut off, covers a host as srt matches them, which
`network.denies` tests: `*.x` a strict subdomain of `x`, any other entry the same host, without
case; srt refuses a bare `*` there. On every other platform the file has neither key and lists the
store as `own` says.

Every `~` and `~/` prefix becomes the home directory, a list holds no entry twice, and the first
occurrence keeps its place. "At or below" compares whole path components. A read file that is
itself an entry of `denyRead`, compared as a path, exits 2. srt lets a file allow pierce a glob
read deny, and not a literal one inside a read allow; it reads `D/**` as the literal `D`, so the
glob is `D/*`. A glob entry, one that holds `*`, `?`, `[` or `]`, stays as it is.

`plan_files` gives `srt_settings` each frontend's `network` as the policy's list followed by the
overlay's `[frontend.<name>]` table, and exits 2 on an entry of any frontend, of either source,
whose host matches by `network.denies` a `fetch` host that no `deny` entry without a port
removes, because a command of that frontend would reach the host. Its `Machine` holds
`sys.platform` and the names of the directories of the token store (`store_hosts`); it exits 2,
as `forge.render` does, on a store that it cannot list and on a directory name that `forge.HOST`
does not match. It gives each frontend the keys of providers.toml beside the overlay, in the
profile's directory, as the adapters read it, and exits 2 where `providers.frontend_keys` refuses
them, with FORGE_VARIABLES reserved, and where a `{file:PATH}` key of a chosen frontend is a
directory or a symbolic link to one. On Linux it plans, after the srt files and in the order of
FRONTENDS, one key list per chosen frontend at `~/.config/research-harness/sandbox/<frontend>.keys`:
a line `<variable> <path>` per {file:} key, the path with `~/` expanded, sorted by the variable,
and an empty file for a frontend without one; sandbox/agentbox exports each key that it lists.

With at least one frontend chosen, `plan_files` also plans the launcher sandbox/agentbox at
`~/.local/bin/agentbox`, mode 755, which starts a frontend under `srt` with its file, the gh
wrapper scripts/gh-token.py at `~/.local/bin/gh`, mode 755, which runs gh with the token of the
repository's owner, on macOS only scripts/sealed.py at `~/.local/bin/ghx`, `~/.local/bin/glabx`
and `~/.local/bin/git-credential-sealed`, each mode 755, which run gh and glab, and answer git as
a credential helper, with the user's own secrets that Touch ID decrypts, and, with `claude`
chosen, Claude Code's override `claude-inner-off.json` in the same directory as the files, which
the launcher passes to Claude Code to turn its own sandbox off. With `claude` chosen it also plans,
on every platform, the launcher sandbox/claudex at `~/.local/bin/claudex`, mode 755, which starts
Claude Code outside `agentbox`, with its own sandbox, in the configuration directory
`~/.config/claudex`.

The module has no subcommand; its cases run in `harness test`.
"""

import base64
import copy
import json
import os
import pathlib
import re
import secrets
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
import types
from collections.abc import Callable, Mapping, Sequence
from dataclasses import FrozenInstanceError, dataclass, replace
from typing import Any, cast
from unittest import mock

from . import REPO, HarnessError, frontends, fsutil, install_cases, jsonio, network, providers
from . import forge as forge_module
from . import profile as profile_module

POLICY = REPO / "sandbox" / "policy.toml"
# The directory of the installed files, relative to the home directory.
DIRECTORY = pathlib.PurePosixPath(".config", "research-harness", "sandbox")
LISTS = ("state", "deny_write", "own", "read_files")
# The characters that make a path entry a glob for srt.
GLOB_CHARS = "*?[]"
# The launcher that starts a CLI frontend under srt, and where the install puts it, relative to the
# home directory: a directory that a session cannot write.
LAUNCHER = REPO / "sandbox" / "agentbox"
LAUNCHER_PATH = pathlib.PurePosixPath(".local", "bin", "agentbox")
LAUNCHER_MODE = 0o755
# The launcher that starts Claude Code outside agentbox, with Claude Code's own sandbox, in the
# configuration directory CLAUDEX_DIR, and where the install puts it, beside agentbox, with
# agentbox's mode; both paths are relative to the home directory.
CLAUDEX = REPO / "sandbox" / "claudex"
CLAUDEX_PATH = pathlib.PurePosixPath(".local", "bin", "claudex")
CLAUDEX_DIR = pathlib.PurePosixPath(".config", "claudex")
# The gh wrapper, which runs gh with the token of the repository's owner, and where the install puts
# it, beside the launcher, with the launcher's mode.
WRAPPER = REPO / "scripts" / "gh-token.py"
WRAPPER_PATH = pathlib.PurePosixPath(".local", "bin", "gh")
# The script of the sealed secrets, which runs gh or glab, or answers git as a credential helper,
# with a secret that Touch ID decrypts, and its three names beside the launcher, with the launcher's
# mode; it picks its behaviour by the name that it runs as. The install plans them on macOS only.
SEALED = REPO / "scripts" / "sealed.py"
SEALED_PATHS = tuple(
    pathlib.PurePosixPath(".local", "bin", name) for name in ("ghx", "glabx", "git-credential-sealed")
)
# Claude Code's settings file for `--settings` under the launcher: its own sandbox fails inside
# srt's, so it is off.
INNER_OFF_NAME = "claude-inner-off.json"
INNER_OFF = b'{"sandbox": {"enabled": false}}\n'
# The canonical custom configuration directory that agentbox can use with the installed policy.
OPENCODE_DIR_NAME = "opencode.config-dir"
# The directory of the worktree broker's files, relative to the home directory: sandbox/agentbox
# starts the broker outside srt with its address file and settings file there, and no frontend's
# file lets the box write there.
BROKER_DIR = pathlib.PurePosixPath(".local", "state", "research-harness", "broker")
# The mode that sandbox/agentbox gives that directory.
BROKER_MODE = 0o700
# The hosts at which gh sends a token of AGENTBOX_GITHUB_TOKENS: GitHub, its API, and the uploads
# of `gh release upload`.
GH_HOSTS = ("github.com", "api.github.com", "uploads.github.com")
# The number of git's header entries, GIT_CONFIG_VALUE_0 to _15, that sandbox/agentbox exports at
# most.
GIT_HEADERS = 16


@dataclass(frozen=True)
class ReadPolicy:
    """The read limit's paths that every frontend reads."""

    allow: tuple[str, ...]


@dataclass(frozen=True)
class FrontendPolicy:
    """One frontend's paths, hosts and macOS services of the policy file."""

    state: tuple[str, ...]
    deny_write: tuple[str, ...]
    own: tuple[str, ...]
    read_files: tuple[str, ...]
    network: tuple[str, ...]
    mach_lookup: tuple[str, ...]


@dataclass(frozen=True)
class Policy:
    """sandbox/policy.toml: the read limit, and each frontend of FRONTENDS by its name."""

    read: ReadPolicy
    frontends: Mapping[str, FrontendPolicy]


def load_policy(path: pathlib.Path) -> Policy:
    """The policy file at `path`. Exits 2, naming the key or the path, on a file that cannot be
    read or is not TOML, an unknown key, a missing key or frontend, a value that is not a list of
    strings, a path that does not start with `~/`, a path with a `..` segment, a `network`
    entry outside the grammar of `network.frontend_entries`, and a `mach_lookup` entry that
    `services` refuses."""
    try:
        text = path.read_bytes().decode("utf-8")
    except OSError as e:
        raise HarnessError(f"{path} cannot be read: {e.strerror}") from None
    except UnicodeDecodeError:
        raise HarnessError(f"{path} is not UTF-8") from None
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise HarnessError(f"{path} is not TOML: {e}") from None
    top = table(path, "", data, ("read", "frontend"))
    read = table(path, "read.", top["read"], ("allow",))
    named = table(path, "frontend.", top["frontend"], frontends.FRONTENDS)
    tables = {
        name: table(path, f"frontend.{name}.", named[name], (*LISTS, "network", "mach_lookup"))
        for name in frontends.FRONTENDS
    }
    return Policy(
        read=ReadPolicy(allow=paths(path, "read.allow", read["allow"])),
        frontends=types.MappingProxyType(
            {
                name: FrontendPolicy(
                    *(paths(path, f"frontend.{name}.{key}", t[key]) for key in LISTS),
                    network=network.frontend_entries(path, f"frontend.{name}.network", t["network"]),
                    mach_lookup=services(path, f"frontend.{name}.mach_lookup", t["mach_lookup"]),
                )
                for name, t in tables.items()
            }
        ),
    )


def table(path: pathlib.Path, prefix: str, value: object, keys: tuple[str, ...]) -> dict[str, object]:
    """`value`, a table of the policy file at `path` whose keys, each named with `prefix`, are
    exactly `keys`; exits 2 otherwise."""
    if not isinstance(value, dict):
        raise HarnessError(f"{path}: {prefix.rstrip('.')} is not a table")
    found = cast("dict[str, object]", value)
    if unknown := [k for k in found if k not in keys]:
        raise HarnessError(
            f"{path}: no key {prefix}{unknown[0]}; the keys are {', '.join(prefix + k for k in keys)}"
        )
    if missing := [k for k in keys if k not in found]:
        raise HarnessError(f"{path}: no {prefix}{missing[0]}, which the policy holds")
    return found


def paths(path: pathlib.Path, key: str, value: object) -> tuple[str, ...]:
    """`value`, the list `key` of the policy file at `path`, as a tuple; exits 2 unless it is a
    list of strings that each start with `~/` and hold no `..` segment, which could leave the home
    directory."""
    if not isinstance(value, list) or not all(isinstance(v, str) for v in cast("list[object]", value)):
        raise HarnessError(f"{path}: {key} is not a list of strings")
    entries = cast("list[str]", value)
    if wrong := [p for p in entries if not p.startswith("~/")]:
        raise HarnessError(f"{path}: {key} entry {wrong[0]!r} does not start with ~/")
    if wrong := [p for p in entries if ".." in p.split("/")]:
        raise HarnessError(f"{path}: {key} entry {wrong[0]!r} holds a .. segment")
    return tuple(entries)


def services(path: pathlib.Path, key: str, value: object) -> tuple[str, ...]:
    """`value`, the list `key` of the policy file at `path`, as a tuple; exits 2 unless it is a
    list of strings that are each a whole service name: not empty, without `*`, which srt reads at
    the end as a prefix of names, and without a character that is not printable."""
    if not isinstance(value, list) or not all(isinstance(v, str) for v in cast("list[object]", value)):
        raise HarnessError(f"{path}: {key} is not a list of strings")
    entries = cast("list[str]", value)
    if wrong := [s for s in entries if not s or "*" in s or not s.isprintable()]:
        raise HarnessError(f"{path}: {key} entry {wrong[0]!r} is not one whole service name")
    return tuple(entries)


def expand(entry: str, home: pathlib.Path) -> str:
    """`entry` with a `~` or `~/` prefix replaced by `home`; exits 2 on another user's `~name`."""
    if entry == "~" or entry.startswith("~/"):
        return str(home) + entry[1:]
    if entry.startswith("~"):
        raise HarnessError(f"the sandbox path {entry!r} names another user's home directory")
    return entry


def below(path: str, roots: list[str]) -> bool:
    """Whether `path` is at or below one of `roots`, compared by whole path components."""
    return any(pathlib.PurePosixPath(path).is_relative_to(root) for root in roots)


def unique(entries: list[str]) -> list[str]:
    """`entries` without a repeat, each at its first place."""
    return list(dict.fromkeys(entries))


def section(sandbox: Mapping[str, object], name: str) -> dict[str, object]:
    """The object `name` of `sandbox`; exits 2 where `sandbox` has no object of that name."""
    value = sandbox.get(name)
    if not isinstance(value, dict):
        raise HarnessError(f"the sandbox object has no {name} object")
    return cast("dict[str, object]", value)


def strings(
    sandbox: Mapping[str, object], name: str, key: str, default: list[str] | None = None
) -> list[str]:
    """The list of strings `name`.`key` of `sandbox`, or `default` where the key is missing and a
    default is given; exits 2 otherwise."""
    value = section(sandbox, name).get(key, default)
    if not isinstance(value, list) or not all(isinstance(v, str) for v in cast("list[object]", value)):
        raise HarnessError(f"the sandbox object's {name}.{key} is not a list of strings")
    return list(cast("list[str]", value))


def credential_paths(sandbox: Mapping[str, object]) -> list[str]:
    """The `path` of each entry of `credentials.files`; exits 2 on an entry without one."""
    files = section(sandbox, "credentials").get("files")
    entries = cast("list[object]", files) if isinstance(files, list) else [None]
    found = [cast("dict[str, object]", e).get("path") if isinstance(e, dict) else None for e in entries]
    if not all(isinstance(p, str) for p in found):
        raise HarnessError("the sandbox object's credentials.files is not a list of objects with a path")
    return cast("list[str]", found)


@dataclass(frozen=True)
class Machine:
    """The machine that a frontend's srt file is rendered for: its home directory, its temporary
    directory, which the file lets the frontend write where it is given, its `sys.platform`,
    the host names of its forge token store, and the file key paths shared across installed boxes."""

    home: pathlib.Path
    tmpdir: str | None
    platform: str
    forge_hosts: tuple[str, ...]
    provider_key_paths: tuple[str, ...] = ()
    opencode_dir: pathlib.Path | None = None


def srt_settings(
    frontend: str,
    sandbox: Mapping[str, object],
    policy: Policy,
    machine: Machine,
    keys: Sequence[providers.Key],
) -> dict[str, object]:
    """The `srt` settings of `frontend`, from `sandbox`, the `sandbox` object of the rendered
    Claude Code settings, and `policy`, for `machine`, with the provider keys `keys` of the
    frontend (`providers.frontend_keys`); the rules are in the docstring of this module."""
    home, tmpdir = machine.home, machine.tmpdir

    def expanded(entries: Sequence[str]) -> list[str]:
        return [expand(p, home) for p in entries]

    linux = machine.platform == "linux"
    if frontend not in policy.frontends:
        raise HarnessError(f"unknown frontend {frontend!r}; the policy names {', '.join(policy.frontends)}")
    mine = policy.frontends[frontend]
    store = pathlib.PurePosixPath(home, forge_module.STORE)
    # On Linux srt masks the forge tokens, so no frontend reads the store there.
    own = [p for p in expanded(mine.own) if not (linux and pathlib.PurePosixPath(p) == store)]
    # On Linux the frontend reads its file keys from the variables that sandbox/agentbox exports;
    # elsewhere it reads the key files themselves.
    files = [k.path for k in keys if k.path is not None and not linux]
    spelled = [*mine.read_files, *files]
    state, read_files = expanded(mine.state), expanded(spelled)
    others = expanded([p for name, f in policy.frontends.items() if name != frontend for p in f.state])
    binding = section(sandbox, "network").get("allowLocalBinding")
    if not isinstance(binding, bool):
        raise HarnessError("the sandbox object's network.allowLocalBinding is not true or false")
    allow_write = [p for p in expanded(strings(sandbox, "filesystem", "allowWrite")) if not below(p, others)]
    # srt emits the write denies after the write allows, so a deny strictly above a state path
    # would refuse every write to it; srt denies a write by default, so without the deny a write
    # below it passes only where allowWrite names the path.
    deny_write = [
        p
        for p in expanded(strings(sandbox, "filesystem", "denyWrite"))
        if p not in own and not strictly_above(p, state, home)
    ]
    deny_read = read_globs(
        frontend,
        [
            p
            for p in [
                str(home),
                *expanded(strings(sandbox, "filesystem", "denyRead")),
                *expanded(credential_paths(sandbox)),
            ]
            if p not in own
        ],
        spelled,
        home,
    )
    denied = strings(sandbox, "network", "deniedDomains", default=[])
    whole = [d for d in denied if ":" not in d]
    hosts = [e for e in mine.network if not any(network.denies(d, network.split_port(e)[0]) for d in whole)]
    allowed = unique([*strings(sandbox, "network", "allowedDomains"), *hosts])
    net: dict[str, object] = {
        "allowedDomains": allowed,
        "deniedDomains": unique(denied),
        "allowLocalBinding": binding,
        **({"allowMachLookup": unique(list(mine.mach_lookup))} if mine.mach_lookup else {}),
    }
    credentials: dict[str, object] = {}
    if linux:
        env_vars = masked_variables(allowed, machine.forge_hosts, keys)
        injected = [h for v in env_vars for h in cast("list[str]", v.get("injectHosts", []))]
        # srt substitutes a sentinel only in a connection that it terminates, and refuses an
        # excluded entry with a port.
        net["tlsTerminate"] = {
            "excludeDomains": [
                e for e in allowed if ":" not in e and not any(network.denies(e, h) for h in injected)
            ]
        }
        key_paths = unique(
            expanded([*machine.provider_key_paths, *(k.path for k in keys if k.path is not None)])
        )
        for path in key_paths:
            if any(c in path for c in GLOB_CHARS):
                raise HarnessError(
                    f"providers.toml: Linux cannot deny reads of the key path {path!r} as a literal; "
                    "use a path without glob characters"
                )
        # An exact read allow can lift an ordinary file deny, including in a broker profile.
        credentials["credentials"] = {
            "envVars": env_vars,
            **({"files": [{"path": path, "mode": "deny"} for path in key_paths]} if key_paths else {}),
        }
    return {
        "network": net,
        "filesystem": {
            "allowWrite": unique([*allow_write, *state, *([tmpdir] if tmpdir is not None else [])]),
            "denyWrite": unique([*deny_write, *expanded(mine.deny_write)]),
            "denyRead": unique(deny_read),
            "allowRead": unique([*expanded(policy.read.allow), *state, *own, *read_files]),
        },
        **credentials,
        # A frontend's terminal user interface enters raw mode on its /dev/ttysNNN, which srt
        # allows only with this key.
        "allowPty": True,
    }


def masked_variables(
    allowed: Sequence[str], forge_hosts: Sequence[str], keys: Sequence[providers.Key]
) -> list[dict[str, object]]:
    """srt's `credentials.envVars` of the forge tokens that sandbox/agentbox exports, for a file
    whose `allowedDomains` is `allowed` and a token store whose host names are `forge_hosts`:
    AGENTBOX_GITHUB_TOKENS for the GitHub hosts of gh, GITLAB_TOKEN for the store's other hosts,
    and git's header values for github.com and the store's other hosts; then each provider key of
    `keys`, in its order, for its hosts, without `extract`. Each keeps only the hosts that an entry
    of `allowed`, its `:port` cut off, covers, because srt refuses an inject host that
    `allowedDomains` does not cover; an entry left with none is of mode deny."""
    patterns = [network.split_port(e)[0] for e in allowed]
    others = sorted(h for h in forge_hosts if h != forge_module.GITHUB)

    def variable(name: str, candidates: Sequence[str], extract: str | None) -> dict[str, object]:
        inject = [h for h in candidates if any(network.denies(p, h) for p in patterns)]
        if not inject:
            return {"name": name, "mode": "deny"}
        # An `extract` that matches nothing unsets the variable: the default leaves the real value.
        matched = {"extract": extract, "onExtractNoMatch": "deny"} if extract is not None else {}
        return {"name": name, "mode": "mask", **matched, "injectHosts": inject}

    return [
        variable("AGENTBOX_GITHUB_TOKENS", GH_HOSTS, r"[A-Za-z0-9-]+=([A-Za-z0-9_.-]+)"),
        variable("GITLAB_TOKEN", others, None),
        *(
            variable(
                f"GIT_CONFIG_VALUE_{i}",
                [forge_module.GITHUB, *others],
                r"^Authorization: Basic ([A-Za-z0-9+/=]+)$",
            )
            for i in range(GIT_HEADERS)
        ),
        *(variable(key.variable, key.hosts, None) for key in keys),
    ]


# The names of the forge variables of `masked_variables`, which no `{env:}` provider key may name.
FORGE_VARIABLES = tuple(cast(str, v["name"]) for v in masked_variables([], (), ()))


def strictly_above(entry: str, paths: Sequence[str], home: pathlib.Path) -> bool:
    """Whether `entry` is a literal, one without a character of GLOB_CHARS, other than `home`, that
    lies strictly above one of `paths`, both after `~` expansion and compared as `PurePosixPath`s,
    so `~/x/` and `~//x` are `~/x`."""
    top = pathlib.PurePosixPath(entry)
    literal = not any(c in entry for c in GLOB_CHARS)
    return (
        literal
        and top != pathlib.PurePosixPath(home)
        and any(below(p, [entry]) and pathlib.PurePosixPath(p) != top for p in paths)
    )


def read_globs(
    frontend: str, deny_read: list[str], read_files: Sequence[str], home: pathlib.Path
) -> list[str]:
    """`deny_read` with each literal entry, other than `home`, that lies above a path of
    `read_files`, the frontend's read files as the policy and providers.toml spell them, written
    as the entry followed by `/*`, in its place. Paths compare as `PurePosixPath`s after `~`
    expansion, so `~/x/`, `~//x` and `~/./x` are `~/x`, and the glob is written from that form.
    srt lets a file allow pierce a glob deny, but emits a literal deny nested in a read allow after
    the allows, where it wins; and it strips a trailing `/**` before it tells a glob from a
    literal, so the glob ends in `/*`, which covers everything below the entry and not the entry
    itself. Exits 2 on a path that is itself an entry of `deny_read`, so "above" is strictly
    above."""
    files = {pathlib.PurePosixPath(expand(p, home)): p for p in read_files}
    denies = {pathlib.PurePosixPath(entry) for entry in deny_read}
    if equal := [p for path, p in files.items() if path in denies]:
        raise HarnessError(
            f"the read file {equal[0]!r} of the policy's frontend.{frontend}.read_files or of a {{file:}} "
            f"key of providers.toml is itself a read deny entry; frontend.{frontend}.own lifts an entry"
        )
    paths = [str(p) for p in files]
    return [
        f"{pathlib.PurePosixPath(entry)}/*" if strictly_above(entry, paths, home) else entry
        for entry in deny_read
    ]


def real_tmpdir() -> str | None:
    """The real path of $TMPDIR, links resolved, or None where it is unset or empty."""
    tmpdir = os.environ.get("TMPDIR")
    return str(pathlib.Path(tmpdir).resolve()) if tmpdir else None


def store_hosts(home: pathlib.Path) -> tuple[str, ...]:
    """The host names of the forge token store below `home`: the names of its directories, in the
    order of the names, or none where the store directory does not exist. Exits 2, with one line
    that names the path, as `forge.render` does, on a store that it cannot list and on a directory
    whose name `forge.HOST` does not match."""
    store = home / forge_module.STORE
    if not store.is_dir():
        return ()
    directories = [p for p in forge_module.listed(store) if p.is_dir()]
    if wrong := [p for p in directories if not forge_module.HOST.fullmatch(p.name)]:
        raise HarnessError(
            f"{str(wrong[0])!r} is a directory of the token store whose name is no host name in lower case"
        )
    return tuple(p.name for p in directories)


def installed_settings(
    name: str,
    sandbox: Mapping[str, object],
    policy: Policy,
    machine: Machine,
    keys: Sequence[providers.Key],
) -> dict[str, object]:
    """Render srt's policy with literal write denials for the installed frontend guards."""
    settings = srt_settings(name, sandbox, policy, machine, keys)
    fs = cast("dict[str, list[object]]", settings["filesystem"])
    if machine.opencode_dir is not None:
        # Guard code, plugins and their policy share this directory. Deny writes to the directory
        # itself so new configuration files and plugins cannot be added either.
        fs["denyWrite"].append({"path": str(machine.opencode_dir), "literal": True})
    if name == "omp":
        omp = frontends.adapter("omp")
        agent = cast(pathlib.Path, omp.agent_dir(machine.home)).absolute()
        # Keep the installed spelling, so srt also protects symlinks along the route to the
        # canonical target. Mark these as literal even when the directory name contains glob characters.
        fs["denyWrite"].extend(
            {"path": str(agent / entry), "literal": True}
            for entry in ("hooks", "extensions", "config.yml", omp.OVERLAY, ".env", "guard-paths.json")
        )
    return settings


def opencode_install_dir(home: pathlib.Path) -> pathlib.Path:
    opencode = frontends.adapter("opencode")
    dest = cast(pathlib.Path, opencode.destination(home)).resolve()
    if "\n" in str(dest):
        raise HarnessError("the OpenCode configuration directory must not contain a newline")
    return dest


def plan_files(
    profile: profile_module.Profile,
    overlay: pathlib.Path,
    chosen: tuple[str, ...],
    home: pathlib.Path,
    tmpdir: str | None,
) -> list[tuple[pathlib.Path, bytes, int | None, str]]:
    """The files of `harness install` for the frontends of `chosen`: [(destination, bytes, mode,
    label)]. First, in the order of FRONTENDS, each `srt_settings` of the frontend on the `sandbox`
    object of the Claude Code settings that `profile` and the network overlay `overlay` render,
    with each frontend's `network` of the policy followed by its table of the overlay, for the
    `Machine` of `home`, `tmpdir`, `sys.platform` and the host names of the token store below
    `home` (`store_hosts`), and the frontend's keys of providers.toml beside `overlay`
    (`providers.frontend_keys`, with FORGE_VARIABLES reserved). It exits 2 on a `network` entry of
    any frontend that reaches a `fetch` host that no `deny` entry without a port removes, and where
    `store_hosts`, `providers.load` or `providers.frontend_keys` does, and, naming providers.toml
    and the PATH as written, where a frontend of `chosen` has a `{file:PATH}` key whose PATH, `~`
    expanded, is a directory or a symbolic link to one. Each file is JSON indented by
    2, the keys in the order built, with a final newline, and mode None. Then, on Linux
    (`sys.platform` "linux") only, in the same order, each frontend's key list `<frontend>.keys`
    in the same directory, mode None, as the module's docstring says. Then, where `chosen` holds
    claude, Claude Code's override INNER_OFF, mode None; then the launcher
    sandbox/agentbox at ~/.local/bin/agentbox, mode 755; then, where `chosen` holds claude, on
    every platform, the launcher sandbox/claudex at ~/.local/bin/claudex, mode 755; then the gh
    wrapper scripts/gh-token.py at ~/.local/bin/gh, mode 755; then, on macOS (`sys.platform`
    "darwin") only, scripts/sealed.py at ~/.local/bin/ghx, ~/.local/bin/glabx and
    ~/.local/bin/git-credential-sealed, each mode 755, in that order. With no frontend chosen it
    plans nothing, so an overlay that the install does not read stops nothing."""
    names = [name for name in frontends.FRONTENDS if name in chosen]
    if not names:
        return []
    shipped = load_policy(POLICY)
    claude: Any = frontends.adapter("claude")
    sandbox = cast("dict[str, object]", claude.settings_template(profile, overlay)["sandbox"])
    lists = network.merged(overlay)
    tables = cast("dict[str, tuple[str, ...]]", lists["frontend"])
    policy = replace(
        shipped,
        frontends=types.MappingProxyType(
            {
                name: replace(f, network=(*f.network, *tables.get(name, ())))
                for name, f in shipped.frontends.items()
            }
        ),
    )
    # The fetch hosts that `network.generate` keeps: a deny entry without a port removes the rest.
    whole = [d for d in cast("list[str]", lists["deny"]) if ":" not in d]
    fetch = [h for h in cast("list[str]", lists["fetch"]) if not any(network.denies(d, h) for d in whole)]
    for name, mine in policy.frontends.items():
        for entry in mine.network:
            if reached := [h for h in fetch if network.denies(network.split_port(entry)[0], h)]:
                raise HarnessError(
                    f"frontend.{name}.network entry {entry!r} reaches the fetch host {reached[0]!r}, which "
                    f"no sandboxed command may reach; remove one of them"
                )
    opencode_dir = opencode_install_dir(home) if "opencode" in names else None
    machine = Machine(home, tmpdir, sys.platform, store_hosts(home), opencode_dir=opencode_dir)
    # providers.toml lies beside the overlay, in the profile's directory, as the adapters read it.
    found = providers.load(overlay.parent / "providers.toml")
    keys = {name: providers.frontend_keys(found, name, FORGE_VARIABLES) for name in names}
    if machine.platform == "linux":
        machine = replace(
            machine,
            provider_key_paths=tuple(k.path for name in names for k in keys[name] if k.path is not None),
        )
    # A key path that is a directory would make the whole directory a read allow on macOS.
    for key in (k for name in names for k in keys[name]):
        if key.path is not None and pathlib.Path(expand(key.path, home)).is_dir():
            raise HarnessError(
                f"{overlay.parent / 'providers.toml'}: the {{file:}} key {key.path} is a directory, "
                f"not a key file"
            )
    files: list[tuple[pathlib.Path, bytes, int | None, str]] = [
        (
            home / DIRECTORY / f"{name}.json",
            (
                json.dumps(installed_settings(name, sandbox, policy, machine, keys[name]), indent=2) + "\n"
            ).encode(),
            None,
            f"~/{DIRECTORY}/{name}.json",
        )
        for name in names
    ]
    if sys.platform == "linux":
        files.extend(
            (
                home / DIRECTORY / f"{name}.keys",
                "".join(
                    f"{k.variable} {expand(k.path, home)}\n" for k in keys[name] if k.path is not None
                ).encode(),
                None,
                f"~/{DIRECTORY}/{name}.keys",
            )
            for name in names
        )
    if "claude" in names:
        files.append((home / DIRECTORY / INNER_OFF_NAME, INNER_OFF, None, f"~/{DIRECTORY}/{INNER_OFF_NAME}"))
    if opencode_dir is not None:
        files.append(
            (
                home / DIRECTORY / OPENCODE_DIR_NAME,
                f"{opencode_dir}\n".encode(),
                None,
                f"~/{DIRECTORY}/{OPENCODE_DIR_NAME}",
            )
        )
    files.append((home / LAUNCHER_PATH, LAUNCHER.read_bytes(), LAUNCHER_MODE, f"~/{LAUNCHER_PATH}"))
    if "claude" in names:
        files.append((home / CLAUDEX_PATH, CLAUDEX.read_bytes(), LAUNCHER_MODE, f"~/{CLAUDEX_PATH}"))
    files.append((home / WRAPPER_PATH, WRAPPER.read_bytes(), LAUNCHER_MODE, f"~/{WRAPPER_PATH}"))
    if sys.platform == "darwin":
        sealed = SEALED.read_bytes()
        files.extend((home / path, sealed, LAUNCHER_MODE, f"~/{path}") for path in SEALED_PATHS)
    return files


# ---------------------------------------------------------------------------------------------
# The cases of `harness test`

Check = Callable[[object, str], None]
# The exit status of `harness` on a refusal.
REFUSED = 2

# A policy for the cases, with the paths that each rule of `srt_settings` reads.
FIXTURE_POLICY = """\
[read]
allow = ["~/Research", "~/.config"]

[frontend.claude]
state = ["~/.claude", "~/.claude.json", "~/.cache/claude"]
deny_write = []
own = ["~/.claude.json"]
read_files = []
network = []
mach_lookup = []

[frontend.opencode]
state = ["~/.local/share/opencode"]
deny_write = ["~/.local/share/opencode/x"]
own = ["~/.local/share/opencode/auth.json"]
read_files = ["~/.config/keys/a", "~/.config/keys/b", "~/.local/x/f", "~/.box*/k"]
network = []
mach_lookup = []

[frontend.omp]
state = ["~/.omp"]
deny_write = []
own = []
read_files = []
network = []
mach_lookup = ["s (A)_B", "t", "s (A)_B"]

[frontend.antigravity]
state = ["~/.gemini"]
deny_write = []
own = []
read_files = []
network = []
mach_lookup = []
"""
# The fixture's table of omp, which the refusals of `read_files`, `network` and `mach_lookup`
# change.
FIXTURE_OMP = (
    '[frontend.omp]\nstate = ["~/.omp"]\ndeny_write = []\nown = []\nread_files = []\nnetwork = []\n'
    'mach_lookup = ["s (A)_B", "t", "s (A)_B"]\n'
)
# The service of oh-my-pi's typo detection, which the shipped policy allows to omp alone.
SHIPPED_SPELL = "mul-xpc (Apple)_OpenStep"
# The service through which a Go program, gh in every frontend and agy in antigravity, checks a TLS
# certificate, which the shipped policy gives to every frontend, and agy's own hosts, which it gives
# to antigravity alone.
SHIPPED_TRUST = "com.apple.trustd.agent"
AGY_HOSTS = ("oauth2.googleapis.com", "daily-cloudcode-pa.googleapis.com", "www.googleapis.com")
# Kaimon's address, which the shipped policy gives to every frontend, last: the relay of
# sandbox/agentbox reaches it through srt's proxy on Linux.
KAIMON_HOST = "127.0.0.1:2828"
# The credential files that each frontend reads itself, as the shipped policy and template render
# them with the home directory /h. Kaimon's token is shared: OpenCode and oh-my-pi read it to reach
# Kaimon, and the write deny ~/.config above it keeps it read-only.
SHIPPED_KAIMON = "/h/.config/kaimon/auth-token"
# The forge token store, which every frontend reads on macOS, where git and the gh wrapper read it
# inside srt, and none on Linux, where srt masks the tokens.
SHIPPED_FORGE = "/h/.config/research-harness/forge"
# The token of the dotfiles, which no frontend reads.
SHIPPED_DOTFILES = "/h/.config/dotfiles-credentials"
# The directory of the sealed secrets of scripts/sealed.py, which no frontend reads.
SHIPPED_SEALED = "/h/.config/research-harness/sealed"
SHIPPED_OWN = {
    "claude": (
        "/h/.claude.json",
        "/h/.claude/.credentials.json",
        "/h/.config/anthropic/credentials",
        SHIPPED_FORGE,
    ),
    "opencode": (
        "/h/.local/share/opencode/auth.json",
        "/h/.local/share/opencode/mcp-auth.json",
        SHIPPED_KAIMON,
        SHIPPED_FORGE,
    ),
    "omp": (
        "/h/.omp/agent/agent.db",
        "/h/.omp/agent/agent.db-wal",
        "/h/.omp/agent/.env",
        SHIPPED_KAIMON,
        SHIPPED_FORGE,
    ),
    "antigravity": ("/h/.gemini/jetski-standalone-oauth-token", SHIPPED_FORGE),
}
# Claude Code's Anthropic credentials directory and the lock directory that it makes before a
# token refresh, and agy's token file, as the shipped template and policy render them with the
# home directory /h.
SHIPPED_ANTHROPIC = "/h/.config/anthropic/credentials"
SHIPPED_LOCK = "/h/.config/anthropic/credentials.lock"
SHIPPED_AGY = "/h/.gemini/jetski-standalone-oauth-token"
# A template's write denies for the rule of the state paths: an entry above a state path in three
# spellings, a name that shares its prefix, a glob below it, another entry, the home directory and
# an entry equal to a state path.
STATE_DENY_WRITE = ["~/d", "~/d/", "~//d", "~/dx", "~/d/*", "~/e", "~", "~/s"]
SHIPPED_KEYS = "/h/.config/api-keys"
# The providers of the shipped-policy cases: one key file of both frontends, and one of oh-my-pi
# alone; and the key files that opencode and omp read on macOS, with the home directory /h.
SHIPPED_PROVIDERS = providers.keyed("g", "{file:~/.config/api-keys/gwdg-token}") + providers.keyed(
    "a", "{file:~/.config/api-keys/anthropic-token}", extra='frontends = ["omp"]\n'
)
SHIPPED_KEY_FILES = {
    "opencode": [f"{SHIPPED_KEYS}/gwdg-token"],
    "omp": [f"{SHIPPED_KEYS}/anthropic-token", f"{SHIPPED_KEYS}/gwdg-token"],
}


def shipped_keys(frontend: str) -> list[providers.Key]:
    """The keys of SHIPPED_PROVIDERS that `frontend` gets."""
    return providers.frontend_keys(tomllib.loads(SHIPPED_PROVIDERS), frontend, FORGE_VARIABLES)


def fixture_sandbox() -> dict[str, Any]:
    """A `sandbox` object for the cases: a name that shares a prefix with a state path
    (`~/.claudex`), a credential path that `denyRead` holds and one that it lacks, a glob, the
    home directory itself, an absolute path, a read deny directory above two of opencode's
    `read_files`, a read deny glob above another, and opencode's `own` file."""
    return {
        "enabled": True,
        "network": {
            "allowedDomains": ["b.org", "a.org", "b.org"],
            "deniedDomains": ["x.org", "x.org"],
            "allowLocalBinding": True,
        },
        "filesystem": {
            "allowWrite": [
                "/scratch",
                "~/Research",
                "~/.claude/agents",
                "~/.claude",
                "~/.claudex",
                "~/.cache/claude",
                "~/.omp/x",
            ],
            "denyWrite": ["~/.claude.json", "~/.ssh", "~/Research/**/.git/hooks", "~/.config"],
            "denyRead": [
                "~",
                "~/.ssh",
                "~/.config/keys",
                "~/.claude.json",
                "~/.box*",
                "~/.local/share/opencode/auth.json",
            ],
        },
        "credentials": {
            "files": [
                {"path": "~/.ssh", "mode": "deny"},
                {"path": "~/.netrc", "mode": "deny"},
                {"path": "~/.claude.json", "mode": "deny"},
            ]
        },
        "excludedCommands": ["git"],
    }


def selftest() -> tuple[int, int]:
    """The shipped policy, each refusal of `load_policy`, each rule of `srt_settings` on a fixture
    and on the settings template, the forge token store in the frontends' guard lists
    (`forge_guard_cases`), the dotfiles token in every list that denies it
    (`dotfiles_guard_cases`), the sealed secrets in the same lists (`sealed_guard_cases`), the gh
    wrapper and the three names of scripts/sealed.py in `plan_files` on Linux and macOS,
    sandbox/agentbox on scratch homes (`agentbox_cases`), and sandbox/claudex in `plan_files`
    (`plan_claudex_cases`) and on scratch homes (`claudex_cases`): (cases, wrong). The cases of
    `harness install` on scratch HOMEs, `install_file_cases`, run in the selftest of install.py."""
    n = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal n, wrong
        n += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  sandbox: {label}")

    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        policy_cases(check, root)
        settings_cases(check, root)
        broker_directory_cases(check)
        template_cases(check)
        forge_guard_cases(check)
        dotfiles_guard_cases(check)
        sealed_guard_cases(check)
        mach_lookup_cases(check, root)
        plan_network_cases(check, root / "plan")
        omp_policy_cases(check, root)
        plan_wrapper_cases(check, root / "wrapper")
        forge_mask_cases(check, root / "mask")
        mask_cover_cases(check, root / "mask-cover")
        provider_key_cases(check, root / "provider-keys")
        plan_keys_cases(check, root / "plan-keys")
        plan_directory_key_cases(check, root / "plan-directory-key")
        plan_store_cases(check, root / "store")
        agentbox_cases(check, root / "agentbox")
        plan_claudex_cases(check, root / "plan-claudex")
        claudex_cases(check, root / "claudex")
    return n, wrong


def refused(call: Callable[[], object]) -> str | None:
    """The message of the HarnessError that `call` raises, or None."""
    try:
        call()
    except HarnessError as e:
        return str(e)
    return None


def policy_cases(check: Check, root: pathlib.Path) -> None:
    """The shipped policy loads, as a frozen dataclass; each broken policy exits 2 and names the
    key or the path."""
    policy = load_policy(POLICY)
    check(
        set(policy.frontends) == set(frontends.FRONTENDS)
        and {"~/Research", "~/.julia", "~/.juliaup", "~/.elan"} <= set(policy.read.allow)
        and "~/.claude" in policy.frontends["claude"].state
        and "~/.omp" in policy.frontends["omp"].state
        and "~/.gemini" in policy.frontends["antigravity"].state
        and {"~/.omp/agent/config.yml", "~/.omp/agent/extensions"} <= set(policy.frontends["omp"].deny_write),
        f"sandbox/policy.toml loads with the four frontends and their paths: {sorted(policy.frontends)}",
    )
    owned = {name: f.own for name, f in policy.frontends.items()}
    check(
        owned == {name: tuple(f"~{p[2:]}" for p in paths) for name, paths in SHIPPED_OWN.items()},
        f"sandbox/policy.toml: each frontend's own are its credential files: {owned}",
    )
    read_files = {name: f.read_files for name, f in policy.frontends.items()}
    check(
        read_files == dict.fromkeys(frontends.FRONTENDS, ()),
        f"sandbox/policy.toml: no frontend has a read file; the key files come from the providers: "
        f"{read_files}",
    )
    hosts = {name: f.network for name, f in policy.frontends.items()}
    check(
        hosts
        == {
            "claude": ("platform.claude.com", KAIMON_HOST),
            "opencode": (KAIMON_HOST,),
            "omp": (KAIMON_HOST,),
            "antigravity": (*AGY_HOSTS, KAIMON_HOST),
        },
        f"sandbox/policy.toml: claude's network is its token host, antigravity's agy's three hosts, each "
        f"followed by Kaimon's {KAIMON_HOST}, every other frontend's Kaimon's alone: "
        f"{hosts}",
    )
    services_of = {name: f.mach_lookup for name, f in policy.frontends.items()}
    check(
        services_of
        == {
            "claude": (SHIPPED_TRUST,),
            "opencode": (SHIPPED_TRUST,),
            "omp": (SHIPPED_SPELL, SHIPPED_TRUST),
            "antigravity": (SHIPPED_TRUST,),
        },
        f"sandbox/policy.toml: every frontend looks up the trust service, omp the spell service first: "
        f"{services_of}",
    )

    def refuses(change: Callable[[], object], error: type[Exception]) -> bool:
        try:
            change()
        except error:
            return True
        return False

    def replace_claude() -> None:
        cast("dict[str, FrontendPolicy]", policy.frontends)["claude"] = policy.frontends["omp"]

    check(
        refuses(lambda: policy.__setattr__("frontends", {}), FrozenInstanceError)
        and refuses(lambda: policy.read.__setattr__("allow", ()), FrozenInstanceError)
        and all(
            refuses(lambda f=f: f.__setattr__("own", ()), FrozenInstanceError)
            for f in policy.frontends.values()
        )
        and refuses(replace_claude, TypeError),
        "the policy, its read limit, each frontend's paths and the mapping of the frontends refuse a change",
    )

    text = FIXTURE_POLICY
    for label, body, words in [
        ("no [frontend.antigravity]", text[: text.index("[frontend.antigravity]")], ["frontend.antigravity"]),
        ("a key alow", text.replace("allow =", "alow =", 1), ["read.alow"]),
        ("no read.allow", text.replace('allow = ["~/Research", "~/.config"]\n', "", 1), ["read.allow"]),
        ("a top-level key of its own", "extra = 1\n" + text, ["extra"]),
        ("read that is no table", text.replace("[read]\nallow =", "read =", 1), ["read is not a table"]),
        (
            "a frontend of no adapter",
            text + "[frontend.other]\nstate = []\ndeny_write = []\nown = []\nread_files = []\n",
            ["frontend.other"],
        ),
        ("a key stat", text.replace('state = ["~/.omp"]', 'stat = ["~/.omp"]', 1), ["frontend.omp.stat"]),
        ("no deny_write", text.replace("deny_write = []\n", "", 1), ["frontend.claude.deny_write"]),
        ("a path /etc in read.allow", text.replace('"~/Research"', '"/etc"', 1), ["read.allow", "/etc"]),
        (
            "a path ~/../etc in read.allow",
            text.replace('"~/Research"', '"~/../etc"', 1),
            ["read.allow", "'~/../etc'", ".."],
        ),
        (
            "a path ~/.omp/.. in state",
            text.replace('["~/.omp"]', '["~/.omp/.."]', 1),
            ["frontend.omp.state", "'~/.omp/..'", ".."],
        ),
        (
            "a path ~ alone in own",
            text.replace('own = ["~/.claude.json"]', 'own = ["~"]', 1),
            ["frontend.claude.own", "'~'"],
        ),
        (
            "a path ~user/x in state",
            text.replace('["~/.omp"]', '["~user/x"]', 1),
            ["frontend.omp.state", "~user/x"],
        ),
        (
            "a state that is a string",
            text.replace('state = ["~/.omp"]', 'state = "~/.omp"', 1),
            ["frontend.omp.state is not a list of strings"],
        ),
        (
            "a number in deny_write",
            text.replace('deny_write = ["~/.local/share/opencode/x"]', "deny_write = [1]", 1),
            ["frontend.opencode.deny_write"],
        ),
        ("text that is not TOML", "[read\n", ["is not TOML"]),
        (
            "no read_files in [frontend.omp]",
            text.replace(FIXTURE_OMP, FIXTURE_OMP.replace("read_files = []\n", ""), 1),
            ["frontend.omp.read_files"],
        ),
        (
            "a path /etc/x in read_files",
            text.replace(FIXTURE_OMP, FIXTURE_OMP.replace("read_files = []", 'read_files = ["/etc/x"]'), 1),
            ["frontend.omp.read_files", "'/etc/x'"],
        ),
        (
            "a path ~/../x in read_files",
            text.replace(FIXTURE_OMP, FIXTURE_OMP.replace("read_files = []", 'read_files = ["~/../x"]'), 1),
            ["frontend.omp.read_files", "'~/../x'", ".."],
        ),
        (
            "a number in read_files",
            text.replace(FIXTURE_OMP, FIXTURE_OMP.replace("read_files = []", "read_files = [1]"), 1),
            ["frontend.omp.read_files is not a list of strings"],
        ),
        (
            "no network in [frontend.omp]",
            text.replace(FIXTURE_OMP, FIXTURE_OMP.replace("network = []\n", ""), 1),
            ["no frontend.omp.network"],
        ),
        *(
            (
                f"a network {value}",
                text.replace(FIXTURE_OMP, FIXTURE_OMP.replace("network = []", f"network = {value}"), 1),
                ["frontend.omp.network", *words],
            )
            for value, words in [
                ('["*"]', ["'*'"]),
                ('["*.org"]', ["'*.org'"]),
                ('["https://x.example.org"]', ["'https://x.example.org'"]),
                ('["x.example.org:08080"]', ["'x.example.org:08080'"]),
                ('"x.example.org"', ["not an array"]),
                ("[1]", ["not a string"]),
            ]
        ),
        (
            "no mach_lookup in [frontend.omp]",
            text.replace(
                FIXTURE_OMP, FIXTURE_OMP.replace('mach_lookup = ["s (A)_B", "t", "s (A)_B"]\n', ""), 1
            ),
            ["no frontend.omp.mach_lookup"],
        ),
        *(
            (
                f"a mach_lookup {value}",
                text.replace(
                    FIXTURE_OMP,
                    FIXTURE_OMP.replace(
                        'mach_lookup = ["s (A)_B", "t", "s (A)_B"]', f"mach_lookup = {value}"
                    ),
                    1,
                ),
                ["frontend.omp.mach_lookup", *words],
            )
            for value, words in [
                ('["*"]', ["'*'", "one whole service name"]),
                ('["com.apple.*"]', ["'com.apple.*'", "one whole service name"]),
                ('["a*b"]', ["'a*b'", "one whole service name"]),
                ('[""]', ["''", "one whole service name"]),
                ('["a\\nb"]', ["'a\\nb'", "one whole service name"]),
                ('["a\\u007fb"]', ["'a\\x7fb'", "one whole service name"]),
                ('"s"', ["not a list of strings"]),
                ("[1]", ["not a list of strings"]),
            ]
        ),
    ]:
        path = root / "policy.toml"
        path.write_text(body)
        message = refused(lambda path=path: load_policy(path))
        check(
            message is not None and str(path) in message and all(w in message for w in words),
            f"a policy with {label} exits 2 and names the key: {message!r}",
        )
    latin1, absent = root / "latin1.toml", root / "absent.toml"
    latin1.write_bytes(b"# \xff\n" + FIXTURE_POLICY.encode())
    message = refused(lambda: load_policy(latin1))
    check(
        message is not None and "UTF-8" in message and str(latin1) in message,
        f"a policy that is not UTF-8 exits 2 and names the file: {message!r}",
    )
    message = refused(lambda: load_policy(absent))
    check(
        message is not None and str(absent) in message,
        f"a missing policy exits 2 and names the file: {message!r}",
    )
    dots = root / "dots.toml"
    dots.write_text(FIXTURE_POLICY.replace('"~/Research"', '"~/Research..old"', 1))
    message = refused(lambda: load_policy(dots))
    check(
        message is None and load_policy(dots).read.allow[0] == "~/Research..old",
        f"a name that holds .. but is no .. segment loads: {message!r}",
    )


def mach_lookup_cases(check: Check, root: pathlib.Path) -> None:
    """`network.allowMachLookup`: the fixture's omp gets its `mach_lookup` in order, each once, and
    a frontend with none gets no key; the shipped policy and template give every frontend the
    trust service, and omp the spell service before it; the template's own `network.allowMachLookup`,
    which Claude Code's own sandbox reads, is claude's `mach_lookup`."""
    path = root / "mach-lookup-policy.toml"
    path.write_text(FIXTURE_POLICY)
    policy = load_policy(path)
    home = pathlib.Path("/h")
    fixture = {
        name: srt_settings(name, fixture_sandbox(), policy, Machine(home, "/t", "darwin", ()), ())
        for name in frontends.FRONTENDS
    }
    check(
        fixture["omp"]["network"]
        == {
            "allowedDomains": ["b.org", "a.org"],
            "deniedDomains": ["x.org"],
            "allowLocalBinding": True,
            "allowMachLookup": ["s (A)_B", "t"],
        }
        and all(
            "allowMachLookup" not in cast("dict[str, object]", s["network"])
            for n, s in fixture.items()
            if n != "omp"
        ),
        f"omp's network ends with its mach_lookup as allowMachLookup, in order, each once; no other "
        f"frontend's network has the key: {fixture['omp']['network']}",
    )
    template = cast("dict[str, Any]", jsonio.load(REPO / "settings" / "settings.proposal.json"))["sandbox"]
    shipped = load_policy(POLICY)
    looked_up = {
        name: cast(
            "dict[str, object]",
            srt_settings(name, template, shipped, Machine(home, "/t", "darwin", ()), ())["network"],
        ).get("allowMachLookup")
        for name in frontends.FRONTENDS
    }
    check(
        looked_up
        == {
            "claude": [SHIPPED_TRUST],
            "opencode": [SHIPPED_TRUST],
            "omp": [SHIPPED_SPELL, SHIPPED_TRUST],
            "antigravity": [SHIPPED_TRUST],
        },
        f"omp's file allows the lookup of the spell service and then the trust service, every other "
        f"frontend's file of the trust service alone: {looked_up}",
    )
    for name, services_of in looked_up.items():
        check(
            isinstance(services_of, list) and SHIPPED_TRUST in services_of,
            f"{name}: network.allowMachLookup holds {SHIPPED_TRUST}: {services_of}",
        )
    # Claude Code's own sandbox, which claudex runs, reads the template's network section itself;
    # without the trust service, gh and Julia's libcurl fail every TLS check on macOS.
    own = cast("dict[str, object]", template["network"]).get("allowMachLookup")
    check(
        own == list(shipped.frontends["claude"].mach_lookup),
        f"the template's network.allowMachLookup is claude's mach_lookup of the policy: {own}",
    )


def reaching(writes: list[str], path: str) -> list[str]:
    """The entries of `writes` at, above or below `path`, compared by whole path components."""
    return [p for p in writes if below(p, [path]) or below(path, [p])]


def broker_writes(settings: Mapping[str, object], home: pathlib.Path) -> list[str]:
    """The entries of the srt settings `settings`' `filesystem.allowWrite` at, above or below the
    worktree broker's directory BROKER_DIR in `home`, where the broker writes its `.addr` and
    `-box.json`."""
    writes = cast("dict[str, list[str]]", settings["filesystem"])["allowWrite"]
    return reaching(writes, f"{home}/{BROKER_DIR}")


def state_writes(template: Mapping[str, object]) -> list[str]:
    """The entries of the sandbox object `template`'s `filesystem.allowWrite` at, above or below
    `~/.local/state`, which holds the broker's directory."""
    return reaching(cast("dict[str, list[str]]", template["filesystem"])["allowWrite"], "~/.local/state")


def broker_directory_cases(check: Check) -> None:
    """Each frontend's file, rendered from the settings template with the shipped policy in a
    fixture home, has no entry of allowWrite at, above or below the worktree broker's directory of
    that home (`broker_writes`), and the template's allowWrite none at, above or below
    `~/.local/state` (`state_writes`), so that a process in the box cannot write the broker's
    `.addr` and `-box.json`; and each check finds an entry at, above and below its path that a
    rendering or a template adds."""
    template = cast("dict[str, Any]", jsonio.load(REPO / "settings" / "settings.proposal.json"))["sandbox"]
    shipped = load_policy(POLICY)
    home = pathlib.Path("/box-home")
    broker = f"{home}/{BROKER_DIR}"
    for name in frontends.FRONTENDS:
        got = srt_settings(name, template, shipped, Machine(home, "/t", "darwin", ()), ())
        writes = broker_writes(got, home)
        check(not writes, f"{name}: no entry of allowWrite is at, above or below {broker}: {writes}")
        filesystem = cast("dict[str, list[str]]", got["filesystem"])
        for added in (broker, f"{home}/.local/state", f"{broker}/x"):
            bad = {**got, "filesystem": {**filesystem, "allowWrite": [*filesystem["allowWrite"], added]}}
            found = broker_writes(bad, home)
            check(found == [added], f"{name}: an allowWrite entry {added} fails the check: {found}")
    writes = state_writes(template)
    check(not writes, f"no entry of the template's allowWrite is at, above or below ~/.local/state: {writes}")
    for added in ("~/.local/state", "~/.local", "~/.local/state/research-harness/broker"):
        found = state_writes({"filesystem": {"allowWrite": [added]}})
        check(found == [added], f"a template allowWrite entry {added} fails the check: {found}")


def settings_cases(check: Check, root: pathlib.Path) -> None:
    """Each rule of `srt_settings` on the fixture, with the expected lists written out."""
    path = root / "fixture-policy.toml"
    path.write_text(FIXTURE_POLICY)
    policy = load_policy(path)
    home = pathlib.Path("/h")
    sandbox = fixture_sandbox()
    before = copy.deepcopy(sandbox)
    claude = srt_settings("claude", sandbox, policy, Machine(home, "/t", "darwin", ()), ())
    check(sandbox == before, "srt_settings leaves its sandbox object as it is")
    for name in frontends.FRONTENDS:
        check(
            list(got := srt_settings(name, sandbox, policy, Machine(home, "/t", "darwin", ()), ()))
            == ["network", "filesystem", "allowPty"]
            and got["allowPty"] is True,
            f"{name}'s keys are network, filesystem and allowPty, and allowPty is true: "
            f"{list(got)}, {got.get('allowPty')!r}",
        )
    check(
        claude["network"]
        == {
            "allowedDomains": ["b.org", "a.org"],
            "deniedDomains": ["x.org"],
            "allowLocalBinding": True,
        },
        f"network is the template's domains in order, each once, and its allowLocalBinding: "
        f"{claude['network']}",
    )
    fs = cast("dict[str, list[str]]", claude["filesystem"])
    check(
        list(fs) == ["allowWrite", "denyWrite", "denyRead", "allowRead"],
        f"the filesystem keys: {list(fs)}",
    )
    opencode = cast(
        "dict[str, list[str]]",
        srt_settings("opencode", sandbox, policy, Machine(home, "/t", "darwin", ()), ())["filesystem"],
    )
    for name, got, key, want in [
        (
            "claude",
            fs,
            "allowWrite",
            [
                "/scratch",
                "/h/Research",
                "/h/.claude/agents",
                "/h/.claude",
                "/h/.claudex",
                "/h/.cache/claude",
                "/h/.claude.json",
                "/t",
            ],
        ),
        ("claude", fs, "denyWrite", ["/h/.ssh", "/h/Research/**/.git/hooks", "/h/.config"]),
        (
            "claude",
            fs,
            "denyRead",
            [
                "/h",
                "/h/.ssh",
                "/h/.config/keys",
                "/h/.box*",
                "/h/.local/share/opencode/auth.json",
                "/h/.netrc",
            ],
        ),
        (
            "claude",
            fs,
            "allowRead",
            ["/h/Research", "/h/.config", "/h/.claude", "/h/.claude.json", "/h/.cache/claude"],
        ),
        (
            "opencode",
            opencode,
            "allowWrite",
            ["/scratch", "/h/Research", "/h/.claudex", "/h/.local/share/opencode", "/t"],
        ),
        (
            "opencode",
            opencode,
            "denyWrite",
            [
                "/h/.claude.json",
                "/h/.ssh",
                "/h/Research/**/.git/hooks",
                "/h/.config",
                "/h/.local/share/opencode/x",
            ],
        ),
        (
            "opencode",
            opencode,
            "denyRead",
            ["/h", "/h/.ssh", "/h/.config/keys/*", "/h/.claude.json", "/h/.box*", "/h/.netrc"],
        ),
        (
            "opencode",
            opencode,
            "allowRead",
            [
                "/h/Research",
                "/h/.config",
                "/h/.local/share/opencode",
                "/h/.local/share/opencode/auth.json",
                "/h/.config/keys/a",
                "/h/.config/keys/b",
                "/h/.local/x/f",
                "/h/.box*/k",
            ],
        ),
    ]:
        check(got[key] == want, f"{name}'s {key}: {got[key]}")
    equal = root / "equal-policy.toml"
    equal.write_text(FIXTURE_POLICY.replace('"~/.local/x/f"', '"~/.config/keys"', 1))
    message = refused(
        lambda: srt_settings("opencode", sandbox, load_policy(equal), Machine(home, "/t", "darwin", ()), ())
    )
    check(
        message is not None
        and "frontend.opencode.read_files" in message
        and "'~/.config/keys'" in message
        and "frontend.opencode.own" in message,
        f"a read_files path that is a read deny entry itself exits 2 and names the path and own: {message!r}",
    )
    entries = ["/h", "/h/q?", "/h/b[1", "/h/c]", "/h/d"]
    globbed = read_globs("opencode", entries, [f"~{e[2:]}/k" for e in entries[1:]], home)
    check(
        globbed == ["/h", "/h/q?", "/h/b[1", "/h/c]", "/h/d/*"],
        f"a read deny entry that holds ?, [ or ] is a glob and stays as it is: {globbed}",
    )
    globbed = read_globs("opencode", ["/h", "/h/d"], ["~/d/a", "~/d/b"], home)
    check(
        globbed == ["/h", "/h/d/*"],
        f"two read_files paths below one read deny entry give one glob in its place: {globbed}",
    )
    for spelling in ["~/.config/keys/", "~/.config//keys", "~/.config/./keys", "~/", "~/.", "~/.box*"]:
        equal.write_text(FIXTURE_POLICY.replace('"~/.local/x/f"', f'"{spelling}"', 1))
        message = refused(
            lambda: srt_settings(
                "opencode", sandbox, load_policy(equal), Machine(home, "/t", "darwin", ()), ()
            )
        )
        check(
            message is not None and f"{spelling!r}" in message and "frontend.opencode.own" in message,
            f"a read_files path {spelling}, a read deny entry as a path, exits 2 and names it: {message!r}",
        )
    spelled = fixture_sandbox()
    spelled["filesystem"]["denyRead"] = ["~/", "~/.config/keys/", "~/.config/key"]
    got = cast(
        "dict[str, list[str]]",
        srt_settings("opencode", spelled, policy, Machine(home, "/t", "darwin", ()), ())["filesystem"],
    )["denyRead"]
    check(
        got[:4] == ["/h", "/h/", "/h/.config/keys/*", "/h/.config/key"],
        f"a read deny entry ~/ is the home directory and stays; ~/.config/keys/ is the glob "
        f"/h/.config/keys/*; ~/.config/key, a prefix of the read_files paths, stays literal: {got}",
    )
    equal.write_text(FIXTURE_POLICY.replace('"~/.local/x/f"', '"~/.config/keys"', 1))
    message = refused(
        lambda: srt_settings("opencode", spelled, load_policy(equal), Machine(home, "/t", "darwin", ()), ())
    )
    check(
        message is not None and "'~/.config/keys'" in message,
        f"a read_files path ~/.config/keys, equal as a path to the read deny entry ~/.config/keys/, "
        f"exits 2: {message!r}",
    )
    state_cases(check, root, home)
    network_cases(check, root, home)

    plain = fixture_sandbox()
    del plain["network"]["deniedDomains"]
    plain["network"]["allowLocalBinding"] = False
    no_denied = srt_settings("omp", plain, policy, Machine(home, None, "darwin", ()), ())
    check(
        no_denied["network"]
        == {
            "allowedDomains": ["b.org", "a.org"],
            "deniedDomains": [],
            "allowLocalBinding": False,
            "allowMachLookup": ["s (A)_B", "t"],
        },
        f"a template with no deniedDomains gives [], and allowLocalBinding false stays false: "
        f"{no_denied['network']}",
    )
    omp = cast("dict[str, list[str]]", no_denied["filesystem"])
    check(
        omp["allowWrite"] == ["/scratch", "/h/Research", "/h/.claudex", "/h/.omp/x", "/h/.omp"],
        f"with no tmpdir, allowWrite ends with the last state path, and keeps a path below its own "
        f"state: {omp['allowWrite']}",
    )
    spaced = srt_settings(
        "claude", sandbox, policy, Machine(pathlib.Path("/home/u v"), "/t", "darwin", ()), ()
    )["filesystem"]
    check(
        spaced
        == {
            k: [p.replace("/h", "/home/u v", 1) if p.startswith("/h") else p for p in v]
            for k, v in fs.items()
        },
        "a home directory with a space replaces each ~ alike",
    )
    edits: list[tuple[str, str, Callable[[dict[str, Any]], object], str]] = [
        ("an unknown frontend", "codex", lambda _: None, "'codex'"),
        ("a ~user path", "claude", lambda s: s["filesystem"]["denyWrite"].append("~user/x"), "~user/x"),
        ("no denyRead", "claude", lambda s: s["filesystem"].pop("denyRead"), "filesystem.denyRead"),
        (
            "an allowWrite that is a string",
            "claude",
            lambda s: s["filesystem"].__setitem__("allowWrite", "/scratch"),
            "filesystem.allowWrite",
        ),
        (
            "no allowLocalBinding",
            "claude",
            lambda s: s["network"].pop("allowLocalBinding"),
            "network.allowLocalBinding",
        ),
        ("no credentials object", "claude", lambda s: s.pop("credentials"), "no credentials object"),
        (
            "a credential with no path",
            "claude",
            lambda s: s["credentials"]["files"].append({"mode": "deny"}),
            "credentials.files",
        ),
    ]
    for label, frontend, edit, word in edits:
        broken = fixture_sandbox()
        edit(broken)
        message = refused(
            lambda broken=broken, frontend=frontend: srt_settings(
                frontend, broken, policy, Machine(home, "/t", "darwin", ()), ()
            )
        )
        check(
            message is not None and word in message,
            f"a sandbox object with {label} exits 2 and names it: {message!r}",
        )


def state_cases(check: Check, root: pathlib.Path, home: pathlib.Path) -> None:
    """The write denies of STATE_DENY_WRITE, with `~/s` also spelled `~/s/` and `~//s`, for omp,
    whose state is `~/d/s` and `~/s`; those of STATE_DENY_WRITE for antigravity, whose state lies
    below none of them; then, with the globs `~/g*`, `~/q?`, `~/b[x]` and `~/c]` and the home
    directory spelled `~/` added, for omp with the state `~/dxs`, which shares a prefix with `~/d`
    and `~/dx`, and a path below each glob as a path."""
    full = ["/h/d", "/h/d/", "/h//d", "/h/dx", "/h/d/*", "/h/e", "/h", "/h/s"]
    for state, extra, name, want, label in [
        (
            '["~/d/s", "~/s"]',
            ["~/s/", "~//s"],
            "omp",
            ["/h/dx", "/h/d/*", "/h/e", "/h", "/h/s", "/h/s/", "/h//s"],
            "drops ~/d, ~/d/ and ~//d, strictly above its state ~/d/s, and keeps ~/dx, the glob ~/d/*, "
            "~/e, the home directory and ~/s, ~/s/ and ~//s, equal to its state ~/s",
        ),
        (
            '["~/d/s", "~/s"]',
            [],
            "antigravity",
            full,
            "keeps every write deny, as no path of its own state lies below one",
        ),
        (
            '["~/dxs", "~/g*/s", "~/q?/s", "~/b[x]/s", "~/c]/s"]',
            ["~/g*", "~/q?", "~/b[x]", "~/c]", "~/"],
            "omp",
            [*full, "/h/g*", "/h/q?", "/h/b[x]", "/h/c]", "/h/"],
            "with the state ~/dxs, ~/g*/s, ~/q?/s, ~/b[x]/s and ~/c]/s keeps every write deny: ~/d and "
            "~/dx are prefixes of ~/dxs and no path above it, ~/g*, ~/q?, ~/b[x] and ~/c] are globs and "
            "~/ is the home directory",
        ),
    ]:
        path = root / "state-policy.toml"
        path.write_text(FIXTURE_POLICY.replace(FIXTURE_OMP, FIXTURE_OMP.replace('["~/.omp"]', state), 1))
        sandbox = fixture_sandbox()
        sandbox["filesystem"]["denyWrite"] = [*STATE_DENY_WRITE, *extra]
        got = cast(
            "dict[str, list[str]]",
            srt_settings(name, sandbox, load_policy(path), Machine(home, "/t", "darwin", ()), ())[
                "filesystem"
            ],
        )
        check(got["denyWrite"] == want, f"{name}'s denyWrite {label}: {got['denyWrite']}")


def network_cases(check: Check, root: pathlib.Path, home: pathlib.Path) -> None:
    """The `allowedDomains` of `srt_settings` with a frontend `network` on the fixture: the
    template's list, then the frontend's entries, each once at its first place, without each entry
    whose host a deny entry without a port matches, case folded; another frontend's file keeps the
    template's list alone."""
    path = root / "network-policy.toml"
    hosts = ["n.org", "a.org", "x.org:8443", "*.y.org", "w.y.org", "keep.z.org", "n.org", "Up.Q.org"]
    # The network key of opencode's table, the last but one before omp's.
    before, after = FIXTURE_POLICY.split("[frontend.omp]")
    tail = "network = []\nmach_lookup = []\n\n"
    path.write_text(
        f"{before.removesuffix(tail)}network = {json.dumps(hosts)}\nmach_lookup = []\n\n[frontend.omp]{after}"
    )
    policy = load_policy(path)
    sandbox = fixture_sandbox()
    sandbox["network"]["deniedDomains"] = ["x.org", "x.org", "*.y.org", "keep.z.org:22", "*.q.org"]
    got = {
        name: srt_settings(name, sandbox, policy, Machine(home, "/t", "darwin", ()), ())["network"]
        for name in frontends.FRONTENDS
    }
    domains = {name: cast("dict[str, list[str]]", n)["allowedDomains"] for name, n in got.items()}
    check(
        policy.frontends["opencode"].network == tuple(hosts)
        and domains["opencode"] == ["b.org", "a.org", "n.org", "keep.z.org"],
        f"opencode's allowedDomains: the template's, then its network, each once; a deny x.org removes "
        f"x.org:8443, *.y.org removes *.y.org and w.y.org, *.q.org removes Up.Q.org, keep.z.org:22 "
        f"removes nothing: {domains['opencode']}",
    )
    check(
        all(domains[name] == ["b.org", "a.org"] for name in ("claude", "omp", "antigravity")),
        f"a frontend with an empty network has the template's allowedDomains alone: {domains}",
    )
    sandbox["network"]["deniedDomains"] = ["*"]
    everything = srt_settings("opencode", sandbox, policy, Machine(home, "/t", "darwin", ()), ())["network"]
    check(
        cast("dict[str, list[str]]", everything)["allowedDomains"] == ["b.org", "a.org"],
        f"a deny * removes every frontend entry and leaves the template's: {everything}",
    )


def plan_wrapper_cases(check: Check, root: pathlib.Path) -> None:
    """`plan_files` plans the gh wrapper scripts/gh-token.py at ~/.local/bin/gh, mode 755, after the
    launcher, with one frontend chosen: on Linux as the last file, and on macOS before
    scripts/sealed.py at ~/.local/bin/ghx, ~/.local/bin/glabx and
    ~/.local/bin/git-credential-sealed, each mode 755, in that order, which are the last three
    files. With none it plans nothing on either platform."""
    profile = profile_module.load(profile_module.DUMMY)
    home = pathlib.Path("/h")
    root.mkdir()
    overlay = root / "network.toml"
    wrapper = (
        home / WRAPPER_PATH,
        WRAPPER.read_bytes() if WRAPPER.is_file() else None,
        0o755,
        "~/.local/bin/gh",
    )
    sealed = SEALED.read_bytes() if SEALED.is_file() else None
    names = [
        (home / ".local" / "bin" / name, sealed, 0o755, f"~/.local/bin/{name}")
        for name in ("ghx", "glabx", "git-credential-sealed")
    ]

    def shown(
        planned: list[tuple[pathlib.Path, bytes, int | None, str]],
    ) -> list[tuple[str, int | None, str]]:
        return [(str(d), m, label) for d, _, m, label in planned]

    with mock.patch("sys.platform", "linux"):
        planned = plan_files(profile, overlay, ("omp",), home, None)
        none = plan_files(profile, overlay, (), home, None)
    check(
        len(planned) > 1 and planned[-1] == wrapper and planned[-2][0] == home / LAUNCHER_PATH,
        f"on linux, with omp chosen, plan_files plans the launcher, then scripts/gh-token.py at "
        f"~/.local/bin/gh, mode 755, as the last file: {shown(planned)}",
    )
    check(
        not [d for d, _, _, _ in planned if d.name in {"ghx", "glabx", "git-credential-sealed"}],
        f"on linux, plan_files plans none of ghx, glabx and git-credential-sealed: {shown(planned)}",
    )
    check(none == [], f"on linux, with no frontend chosen, plan_files plans nothing: {shown(none)}")
    with mock.patch("sys.platform", "freebsd14"):
        other = plan_files(profile, overlay, ("omp",), home, None)
    check(
        other[-1] == wrapper,
        f"on freebsd14, plan_files plans the gh wrapper as the last file: {shown(other)}",
    )
    with mock.patch("sys.platform", "darwin"):
        planned = plan_files(profile, overlay, ("omp",), home, None)
        none = plan_files(profile, overlay, (), home, None)
    tail = [wrapper, *names]
    check(
        len(planned) > len(tail)
        and planned[-len(tail) :] == tail
        and planned[-len(tail) - 1][0] == home / LAUNCHER_PATH,
        f"on darwin, with omp chosen, plan_files plans the launcher, the gh wrapper, then scripts/sealed.py "
        f"at ~/.local/bin/ghx, ~/.local/bin/glabx and ~/.local/bin/git-credential-sealed, each mode 755, "
        f"as the last files: {shown(planned)}",
    )
    check(none == [], f"on darwin, with no frontend chosen, plan_files plans nothing: {shown(none)}")


def omp_policy_cases(check: Check, root: pathlib.Path) -> None:
    """The installed settings protect a custom agent's files in an otherwise writable tree."""
    agent = root / "Research" / "agent [custom]"
    with mock.patch.dict(os.environ, PI_CODING_AGENT_DIR=str(agent)):
        files = plan_files(
            profile_module.load(profile_module.DUMMY), root / "network.toml", ("omp",), root, str(root)
        )
    data = next(data for path, data, _, _ in files if path.name == "omp.json")
    fs = cast("dict[str, list[object]]", jsonio.loads(data.decode(), where="omp.json")["filesystem"])
    check(
        str(root) in fs["allowWrite"]
        and all(
            {"path": str(agent / name), "literal": True} in fs["denyWrite"]
            for name in ("hooks", "extensions", "config.yml", "harness.yml", ".env", "guard-paths.json")
        ),
        "the installed omp sandbox denies writes to enforcement paths under the selected agent directory",
    )


def plan_network_cases(check: Check, root: pathlib.Path) -> None:
    """The `allowedDomains` of each frontend's file as `plan_files` plans it with the dummy profile,
    the shipped policy and an overlay with frontend tables, deny entries or fetch hosts; and each
    exit 2 of an overlay's frontend table or of an entry that reaches a fetch host."""
    profile = profile_module.load(profile_module.DUMMY)
    home = pathlib.Path("/h")
    claude: Any = frontends.adapter("claude")
    count = 0
    root.mkdir()

    def overlay(text: str | None) -> pathlib.Path:
        nonlocal count
        count += 1
        path = root / f"overlay-{count}" / "network.toml"
        path.parent.mkdir()
        if text is not None:
            path.write_text(text)
        return path

    def files(text: str | None) -> dict[str, dict[str, Any]]:
        # The files of macOS, whose `network` changes with `allowedDomains` alone: on Linux its
        # `tlsTerminate` follows `allowedDomains` too.
        with mock.patch("sys.platform", "darwin"):
            planned = plan_files(profile, overlay(text), frontends.FRONTENDS, home, "/t")
        return {
            dest.name.removesuffix(".json"): cast("dict[str, Any]", jsonio.loads(data.decode(), where=label))
            for dest, data, _, label in planned
            if dest.parent.name == DIRECTORY.name and dest.suffix == ".json" and dest.name != INNER_OFF_NAME
        }

    def domains(text: str | None) -> dict[str, list[str]]:
        return {name: obj["network"]["allowedDomains"] for name, obj in files(text).items()}

    template = cast(
        "list[str]", claude.settings_template(profile, overlay(None))["sandbox"]["network"]["allowedDomains"]
    )
    shipped = domains(None)
    check(
        all(shipped[name] == [*template, KAIMON_HOST] for name in ("opencode", "omp"))
        and shipped["claude"] == [*template, "platform.claude.com", KAIMON_HOST]
        and shipped["antigravity"] == [*template, *AGY_HOSTS, KAIMON_HOST],
        f"with no overlay, claude's file adds platform.claude.com and antigravity's agy's three hosts to "
        f"the template's allowedDomains, and every file adds Kaimon's {KAIMON_HOST} last: "
        f"{ {name: d[len(template) :] for name, d in shipped.items()} }",
    )
    tables = (
        '[frontend.opencode]\nnetwork = ["*.example.org", "chat.example.net", "127.0.0.1:8080", '
        '"chat.example.net", "localhost:8080"]\n'
        '[frontend.omp]\nnetwork = ["*.example.org"]\n'
        "[frontend.claude]\nnetwork = []\n"
    )
    tabled = domains(tables)
    check(
        tabled
        == {
            "claude": [*template, "platform.claude.com", KAIMON_HOST],
            "opencode": [
                *template,
                KAIMON_HOST,
                "*.example.org",
                "chat.example.net",
                "127.0.0.1:8080",
                "localhost:8080",
            ],
            "omp": [*template, KAIMON_HOST, "*.example.org"],
            "antigravity": [*template, *AGY_HOSTS, KAIMON_HOST],
        },
        f"an overlay's frontend table reaches that frontend's file alone, after the policy's list, each "
        f"entry once: { {name: d[len(template) :] for name, d in tabled.items()} }",
    )
    again = domains(f'[frontend.omp]\nnetwork = ["{template[0]}", "z.example.org"]\n')["omp"]
    check(
        again == [*template, KAIMON_HOST, "z.example.org"],
        f"a frontend entry that the template holds stays once, at the template's place: "
        f"{again[len(template) :]}",
    )

    after = domains('[frontend.antigravity]\nnetwork = ["a.example.org"]\n')["antigravity"]
    check(
        after == [*template, *AGY_HOSTS, KAIMON_HOST, "a.example.org"],
        f"an overlay's entries follow the policy's in that frontend's file: {after[len(template) :]}",
    )

    def without_domains(obj: dict[str, Any]) -> dict[str, Any]:
        return {**obj, "network": {k: v for k, v in obj["network"].items() if k != "allowedDomains"}}

    plain, changed = files(None), files(tables)
    check(
        all(without_domains(plain[name]) == without_domains(changed[name]) for name in frontends.FRONTENDS),
        "an overlay's frontend tables change no key of a file other than allowedDomains",
    )
    denied = domains(
        'deny = ["*.example.net", "oauth2.googleapis.com", "keep.example.com:22"]\n'
        '[frontend.opencode]\nnetwork = ["chat.example.net:8443", "keep.example.com", "a.example.org"]\n'
    )
    check(
        denied["opencode"] == [*template, KAIMON_HOST, "keep.example.com", "a.example.org"]
        and denied["antigravity"] == [*template, *AGY_HOSTS[1:], KAIMON_HOST],
        f"an overlay deny without a port removes a frontend entry of the overlay and of the policy by its "
        f"host, and one with a port removes none: {denied['opencode'][len(template) :]}, "
        f"{denied['antigravity'][len(template) :]}",
    )
    for label, text, words in [
        (
            "an overlay frontend entry *.example.org above an overlay fetch host",
            'fetch = ["w.example.org"]\n[frontend.omp]\nnetwork = ["*.example.org"]\n',
            ["frontend.omp.network", "'*.example.org'", "'w.example.org'"],
        ),
        (
            "an overlay frontend entry with a port on an overlay fetch host",
            'fetch = ["w.example.org"]\n[frontend.omp]\nnetwork = ["W.example.org:8443"]\n',
            ["frontend.omp.network", "'W.example.org:8443'", "'w.example.org'"],
        ),
        (
            "a fetch host that only a deny entry with a port names, below a frontend entry",
            'deny = ["w.example.org:22"]\nfetch = ["w.example.org"]\n'
            '[frontend.omp]\nnetwork = ["*.example.org"]\n',
            ["frontend.omp.network", "'*.example.org'", "'w.example.org'"],
        ),
        (
            "the policy's entry oauth2.googleapis.com on an overlay fetch host",
            'fetch = ["oauth2.googleapis.com"]\n',
            ["frontend.antigravity.network", "'oauth2.googleapis.com'"],
        ),
        (
            "an unknown frontend cursor",
            '[frontend.cursor]\nnetwork = ["x.example.org"]\n',
            ["frontend.cursor"],
        ),
    ]:
        message = refused(lambda text=text: files(text))
        check(
            message is not None and all(w in message for w in words),
            f"plan_files with {label} exits 2 and names it: {message!r}",
        )
    message = refused(
        lambda: files('fetch = ["w.example.org"]\n[frontend.omp]\nnetwork = ["v.example.org"]\n')
    )
    check(message is None, f"a frontend entry beside a fetch host that it does not cover plans: {message!r}")
    message = refused(
        lambda: plan_files(profile, overlay('fetch = ["oauth2.googleapis.com"]\n'), ("claude",), home, "/t")
    )
    check(
        message is not None
        and all(w in message for w in ["frontend.antigravity.network", "'oauth2.googleapis.com'"]),
        f"an entry of a frontend that the install does not choose reaches a fetch host and exits 2 too: "
        f"{message!r}",
    )
    for label, text, want in [
        (
            "a fetch host that a deny removes below a frontend entry",
            'deny = ["*.w.example.org"]\nfetch = ["a.w.example.org"]\n'
            '[frontend.omp]\nnetwork = ["*.example.org"]\n',
            [*template, KAIMON_HOST, "*.example.org"],
        ),
        (
            "a deny that removes a fetch host and the frontend entry on it",
            'deny = ["*.example.org"]\nfetch = ["w.example.org"]\n'
            '[frontend.omp]\nnetwork = ["w.example.org:8443"]\n',
            [*template, KAIMON_HOST],
        ),
    ]:
        try:
            got: list[str] | str = domains(text)["omp"]
        except HarnessError as e:
            got = str(e)
        check(got == want, f"plan_files with {label} plans omp's list {want[len(template) :]}: {got!r}")
    message = refused(lambda: claude.settings_template(profile, overlay("[frontend.cursor]\nnetwork = []\n")))
    check(
        message is not None and "frontend.cursor" in message,
        f"the Claude Code settings refuse an overlay with an unknown frontend too: {message!r}",
    )


def forge_template_cases(
    check: Check,
    template: dict[str, Any],
    rendered: dict[str, dict[str, object]],
    linux: dict[str, dict[str, object]],
) -> None:
    """The forge token store: the settings template denies its reads, also in `credentials.files`;
    each frontend's file of `rendered`, for macOS, lets the frontend read it and not write it; and
    each frontend's file of `linux`, for Linux, lists it in `denyRead` and not in `allowRead`, and
    below no write allow."""
    forge = "~" + SHIPPED_FORGE[2:]
    check(
        forge in template["filesystem"]["denyRead"]
        and {"path": forge, "mode": "deny"} in template["credentials"]["files"],
        "the template denies reads of the forge token store and names it in credentials.files, mode deny",
    )
    for name, s in rendered.items():
        fs = cast("dict[str, list[str]]", s["filesystem"])
        check(
            not [p for p in fs["denyRead"] if below(SHIPPED_FORGE, [p.removesuffix("/*")]) and p != "/h"]
            and SHIPPED_FORGE in fs["allowRead"]
            and not below(SHIPPED_FORGE, fs["allowWrite"]),
            f"darwin, {name}: the forge token store is a read allow, below no read deny but the home "
            f"directory, and below no write allow: "
            f"{[p for p in fs['denyRead'] if p.startswith('/h/.config/research')]}",
        )
    for name, s in linux.items():
        fs = cast("dict[str, list[str]]", s["filesystem"])
        check(
            SHIPPED_FORGE in fs["denyRead"]
            and not [p for p in fs["allowRead"] if below(p, [SHIPPED_FORGE])]
            and not below(SHIPPED_FORGE, fs["allowWrite"]),
            f"linux, {name}: the forge token store is a read deny, no read allow is at or below it, and it "
            f"is below no write allow: {[p for p in fs['allowRead'] if p.startswith('/h/.config/research')]}",
        )


# The masked variables of the forge tokens, as srt's `credentials.envVars` names them, and the
# patterns of their `extract`.
GH_TOKENS_EXTRACT = r"[A-Za-z0-9-]+=([A-Za-z0-9_.-]+)"
HEADER_EXTRACT = r"^Authorization: Basic ([A-Za-z0-9+/=]+)$"
GITHUB_INJECT = ["github.com", "api.github.com", "uploads.github.com"]


def env_vars(gh: list[str], gitlab: list[str], headers: list[str]) -> list[dict[str, object]]:
    """The 18 `credentials.envVars` of a Linux file whose inject hosts are `gh` for
    AGENTBOX_GITHUB_TOKENS, `gitlab` for GITLAB_TOKEN and `headers` for each GIT_CONFIG_VALUE_<i>,
    each entry with no inject host of mode deny."""

    def entry(name: str, inject: list[str], extract: str | None) -> dict[str, object]:
        if not inject:
            return {"name": name, "mode": "deny"}
        pattern = {"extract": extract, "onExtractNoMatch": "deny"} if extract is not None else {}
        return {"name": name, "mode": "mask", **pattern, "injectHosts": inject}

    return [
        entry("AGENTBOX_GITHUB_TOKENS", gh, GH_TOKENS_EXTRACT),
        entry("GITLAB_TOKEN", gitlab, None),
        *(entry(f"GIT_CONFIG_VALUE_{i}", headers, HEADER_EXTRACT) for i in range(16)),
    ]


def gitlab_template(root: pathlib.Path) -> dict[str, Any]:
    """The `sandbox` object of the settings template that the dummy profile and an overlay in the
    new directory `root` whose `allow` adds `gitlab.example.org` render."""
    claude: Any = frontends.adapter("claude")
    root.mkdir()
    overlay = root / "network.toml"
    overlay.write_text('allow = ["gitlab.example.org"]\n')
    return cast(
        "dict[str, Any]",
        claude.settings_template(profile_module.load(profile_module.DUMMY), overlay)["sandbox"],
    )


def render_all(sandbox: Mapping[str, object], platform: str, hosts: tuple[str, ...]) -> dict[str, Any]:
    """`srt_settings` of each frontend on `sandbox` with the shipped policy, for the machine of the
    home directory /h, the temporary directory /t, `platform` and the store's hosts `hosts`."""
    policy = load_policy(POLICY)
    return {
        name: srt_settings(name, sandbox, policy, Machine(pathlib.Path("/h"), "/t", platform, hosts), ())
        for name in frontends.FRONTENDS
    }


# The store's hosts of the cases of the masking, and each entry of the template's allowedDomains
# that `gitlab_template` renders that covers one of their inject hosts: the GitHub hosts, the
# wildcard that `network.generate` adds for github.com, and the overlay's host.
MASK_HOSTS = ("github.com", "gitlab.example.org")
COVERING = {"github.com", "*.github.com", "api.github.com", "uploads.github.com", "gitlab.example.org"}


def forge_mask_cases(check: Check, root: pathlib.Path) -> None:
    """The masking of the forge tokens: `srt_settings` of each frontend for darwin, freebsd14 and
    linux on `gitlab_template`, with the shipped policy and the store's hosts `github.com` and
    `gitlab.example.org`, then `github.com` alone and none."""
    template = gitlab_template(root)
    darwin, linux = render_all(template, "darwin", MASK_HOSTS), render_all(template, "linux", MASK_HOSTS)
    check(
        render_all(template, "darwin", ()) == darwin
        and render_all(template, "freebsd14", MASK_HOSTS) == darwin,
        "the files of darwin are the same with the store's hosts and without, and those of freebsd14 the "
        "same as darwin's",
    )
    for name, s in darwin.items():
        check(
            "credentials" not in s
            and "tlsTerminate" not in s["network"]
            and SHIPPED_FORGE in s["filesystem"]["allowRead"]
            and SHIPPED_FORGE not in s["filesystem"]["denyRead"],
            f"darwin, {name}: no credentials, no tlsTerminate, and the forge token store a read allow and no "
            f"read deny: {sorted(s)}, {sorted(s['network'])}",
        )
    wanted = env_vars(GITHUB_INJECT, ["gitlab.example.org"], ["github.com", "gitlab.example.org"])
    for name, s in linux.items():
        fs, net, base = s["filesystem"], s["network"], darwin[name]
        allowed = net["allowedDomains"]
        exclude = net.get("tlsTerminate", {}).get("excludeDomains")
        check(
            SHIPPED_FORGE in fs["denyRead"]
            and SHIPPED_FORGE not in fs["allowRead"]
            and [p for p in fs["denyRead"] if p != SHIPPED_FORGE] == base["filesystem"]["denyRead"]
            and fs["allowRead"] == [p for p in base["filesystem"]["allowRead"] if p != SHIPPED_FORGE],
            f"linux, {name}: the forge token store is a read deny and no read allow, and the read lists are "
            f"darwin's otherwise: {[p for p in fs['allowRead'] if 'research-harness' in p]}",
        )
        check(
            s.get("credentials") == {"envVars": wanted},
            f"linux, {name}: credentials.envVars masks AGENTBOX_GITHUB_TOKENS for the GitHub hosts, "
            f"GITLAB_TOKEN for gitlab.example.org and GIT_CONFIG_VALUE_0 to _15 for github.com and "
            f"gitlab.example.org: {json.dumps(s.get('credentials'))[:400]}",
        )
        check(
            exclude == [e for e in allowed if ":" not in e and e not in COVERING]
            and KAIMON_HOST in allowed
            and set(allowed) >= COVERING
            and list(net["tlsTerminate"]) == ["excludeDomains"],
            f"linux, {name}: tlsTerminate.excludeDomains is allowedDomains in order without Kaimon's "
            f"{KAIMON_HOST} and without each entry that covers an inject host: "
            f"{[e for e in allowed if e not in (exclude or [])]}",
        )
        check(
            list(s) == ["network", "filesystem", "credentials", "allowPty"]
            and {k: v for k, v in net.items() if k != "tlsTerminate"} == base["network"]
            and {k: v for k, v in fs.items() if k not in ("denyRead", "allowRead")}
            == {k: v for k, v in base["filesystem"].items() if k not in ("denyRead", "allowRead")}
            and s["allowPty"] is True,
            f"linux, {name}: the keys are network, filesystem, credentials and allowPty, and the rest is "
            f"darwin's: {list(s)}",
        )
    shipped = load_policy(POLICY)
    slashed = replace(
        shipped,
        frontends=types.MappingProxyType(
            {name: replace(f, own=tuple(f"{p}/" for p in f.own)) for name, f in shipped.frontends.items()}
        ),
    )
    fs = cast(
        "dict[str, list[str]]",
        srt_settings("claude", template, slashed, Machine(pathlib.Path("/h"), "/t", "linux", MASK_HOSTS), ())[
            "filesystem"
        ],
    )
    check(
        not [p for p in fs["allowRead"] if below(p, [SHIPPED_FORGE])],
        f"linux, claude, a policy that spells each own path with a final /: no read allow is at or below the "
        f"forge token store: {[p for p in fs['allowRead'] if 'research-harness' in p]}",
    )
    for given in (("github.com",), ()):
        for name, s in render_all(template, "linux", given).items():
            exclude = s["network"]["tlsTerminate"]["excludeDomains"]
            check(
                s["credentials"]["envVars"] == env_vars(GITHUB_INJECT, [], ["github.com"])
                and not ((COVERING - {"gitlab.example.org"}) & set(exclude))
                and "gitlab.example.org" in exclude,
                f"linux, hosts {list(given)}, {name}: GITLAB_TOKEN is mode deny, the headers' inject host is "
                f"github.com, and excludeDomains covers no GitHub host and holds gitlab.example.org: "
                f"{s['credentials']['envVars'][1]}, {[e for e in exclude if 'git' in e]}",
            )


def mask_cover_cases(check: Check, root: pathlib.Path) -> None:
    """The inject hosts and `excludeDomains` of `srt_settings` for linux on `gitlab_template` with
    other `allowedDomains`: some inject hosts uncovered, a wildcard, capitals, ports, and several
    GitLab hosts out of order."""
    template = gitlab_template(root)
    hosts = MASK_HOSTS

    def allowing(domains: list[str]) -> dict[str, object]:
        changed = copy.deepcopy(template)
        changed["network"]["allowedDomains"] = domains
        return changed

    # Each: the template's allowedDomains, the store's hosts, the inject hosts of the three kinds of
    # variable, and the entries of allowedDomains that excludeDomains holds.
    spelled: list[
        tuple[str, list[str], tuple[str, ...], tuple[list[str], list[str], list[str]], list[str]]
    ] = [
        (
            "github.com, and neither another GitHub host nor gitlab.example.org",
            ["github.com", "example.org", "*.gitlab.example.org"],
            hosts,
            (["github.com"], [], ["github.com"]),
            ["example.org", "*.gitlab.example.org"],
        ),
        (
            "only *.github.com, which covers no github.com",
            ["*.github.com"],
            hosts,
            (["api.github.com", "uploads.github.com"], [], []),
            [],
        ),
        (
            "capitals",
            ["GitHub.COM", "*.GITHUB.com", "GitLab.Example.org"],
            hosts,
            (GITHUB_INJECT, ["gitlab.example.org"], ["github.com", "gitlab.example.org"]),
            [],
        ),
        (
            "a port",
            ["github.com:443", "gitlab.example.org:443", "example.org"],
            hosts,
            (["github.com"], ["gitlab.example.org"], ["github.com", "gitlab.example.org"]),
            ["example.org"],
        ),
        (
            "three GitLab hosts that are not in order",
            ["github.com", "gitlab.c.org", "gitlab.a.org", "gitlab.b.org"],
            ("gitlab.c.org", "github.com", "gitlab.a.org", "gitlab.b.org", "gitlab.d.org"),
            (
                ["github.com"],
                ["gitlab.a.org", "gitlab.b.org", "gitlab.c.org"],
                ["github.com", "gitlab.a.org", "gitlab.b.org", "gitlab.c.org"],
            ),
            [],
        ),
    ]
    for label, domains, given, (gh, gitlab, headers), kept in spelled:
        for name, s in render_all(allowing(domains), "linux", given).items():
            exclude = s["network"]["tlsTerminate"]["excludeDomains"]
            check(
                s["credentials"]["envVars"] == env_vars(gh, gitlab, headers)
                and [e for e in exclude if e in domains] == kept,
                f"linux, allowedDomains with {label}, {name}: the inject hosts are those that allowedDomains "
                f"covers, sorted, and excludeDomains holds {kept}: "
                f"{[(e['name'], e.get('injectHosts')) for e in s['credentials']['envVars'][:3]]}, {exclude}",
            )


# The host of the providers of `providers.KEYED` whose keys go over HTTPS, which the overlay of the
# key cases allows; the others are uncovered or plain HTTP.
KEY_HOST = "keys.example.org"
# The paths of the file keys of `providers.KEYED` that each frontend gets, sorted by the variable,
# with /h for ~.
KEYED_FILES: dict[str, list[str]] = {
    "claude": [],
    "opencode": ["/h/k/a-key", "/h/k/c"],
    "omp": ["/h/k/a-key", "/h/k/b.key", "/h/k/c"],
    "antigravity": [],
}


def key_overlay(root: pathlib.Path, text: str | None) -> pathlib.Path:
    """The overlay network.toml in the new directory `root` whose `allow` adds KEY_HOST, with
    providers.toml beside it holding `text` where `text` is given."""
    root.mkdir(parents=True)
    (root / "network.toml").write_text(f'allow = ["{KEY_HOST}"]\n')
    if text is not None:
        (root / "providers.toml").write_text(text)
    return root / "network.toml"


def key_entry(name: str, hosts: list[str]) -> dict[str, object]:
    """The `credentials.envVars` entry of the provider key `name` with the inject hosts `hosts`."""
    return {"name": name, "mode": "mask", "injectHosts": hosts} if hosts else {"name": name, "mode": "deny"}


def provider_key_cases(check: Check, root: pathlib.Path) -> None:
    """The provider keys in `credentials.envVars`: `srt_settings` of each frontend for linux,
    darwin and freebsd14 on the template whose overlay allows KEY_HOST, with the shipped policy and
    the keys of `providers.KEYED`, against the same without keys."""
    overlay = key_overlay(root, providers.KEYED)
    claude: Any = frontends.adapter("claude")
    template = cast(
        "dict[str, Any]",
        claude.settings_template(profile_module.load(profile_module.DUMMY), overlay)["sandbox"],
    )
    policy = load_policy(POLICY)
    table = providers.load(overlay.parent / "providers.toml")

    def render(platform: str, *, keyed: bool) -> dict[str, dict[str, Any]]:
        return {
            name: cast(
                "dict[str, Any]",
                srt_settings(
                    name,
                    template,
                    policy,
                    Machine(pathlib.Path("/h"), "/t", platform, ()),
                    providers.frontend_keys(table, name, FORGE_VARIABLES) if keyed else (),
                ),
            )
            for name in frontends.FRONTENDS
        }

    a_key, c, b_key, my = (
        key_entry("AGENTBOX_KEY_A_KEY", [KEY_HOST]),
        key_entry("AGENTBOX_KEY_C", []),
        key_entry("AGENTBOX_KEY_B_KEY", []),
        key_entry("MY_KEY", [KEY_HOST]),
    )
    wanted = {"claude": [], "opencode": [a_key, c, my], "omp": [a_key, b_key, c, my], "antigravity": []}
    linux, bare = render("linux", keyed=True), render("linux", keyed=False)
    for name, s in linux.items():
        env, forge = s["credentials"]["envVars"], bare[name]["credentials"]["envVars"]
        check(
            len(forge) == len(FORGE_VARIABLES) and env == [*forge, *wanted[name]],
            f"linux, {name}: credentials.envVars is the 18 forge entries, then each provider key, sorted by "
            f"its variable, mode mask for its hosts that allowedDomains covers and mode deny with none, "
            f"without extract: {env[len(forge) :]}",
        )
        exclude = s["network"]["tlsTerminate"]["excludeDomains"]
        unkeyed = bare[name]["network"]["tlsTerminate"]["excludeDomains"]
        keyed = name in ("opencode", "omp")
        check(
            KEY_HOST in unkeyed and exclude == [e for e in unkeyed if not (keyed and e == KEY_HOST)],
            f"linux, {name}: excludeDomains is that of no key{', without ' + KEY_HOST if keyed else ''}: "
            f"{[e for e in unkeyed if e not in exclude]}",
        )
        check(
            {**s, "credentials": None, "network": {**s["network"], "tlsTerminate": None}}
            == {
                **bare[name],
                "credentials": None,
                "network": {**bare[name]["network"], "tlsTerminate": None},
            },
            f"linux, {name}: the keys change nothing outside credentials and excludeDomains",
        )
    for platform in ("darwin", "freebsd14"):
        got, bare = render(platform, keyed=True), render(platform, keyed=False)
        for name, s in got.items():
            fs, unkeyed = s["filesystem"], bare[name]["filesystem"]
            check(
                fs["allowRead"] == [*unkeyed["allowRead"], *KEYED_FILES[name]]
                and {**s, "filesystem": {**fs, "allowRead": None}}
                == {**bare[name], "filesystem": {**unkeyed, "allowRead": None}}
                and "credentials" not in s,
                f"{platform}, {name}: the keys add the path of each file key to allowRead, in the order of "
                f"the keys, change nothing else, and give no credentials: "
                f"{fs['allowRead'][len(unkeyed['allowRead']) :]}",
            )
    # A key file that the policy's read_files names too is a read allow once, in the policy's place.
    twice = replace(
        policy,
        frontends=types.MappingProxyType(
            {
                **policy.frontends,
                "opencode": replace(policy.frontends["opencode"], read_files=("~/k/c", "~/k/x")),
            }
        ),
    )
    reads = cast(
        "dict[str, list[str]]",
        srt_settings(
            "opencode",
            template,
            twice,
            Machine(pathlib.Path("/h"), "/t", "darwin", ()),
            providers.frontend_keys(table, "opencode", FORGE_VARIABLES),
        )["filesystem"],
    )["allowRead"]
    check(
        reads[-3:] == ["/h/k/c", "/h/k/x", "/h/k/a-key"] and reads.count("/h/k/c") == 1,
        f"darwin, opencode: the policy's read files, then each key file that they do not name, each once: "
        f"{reads[-3:]}",
    )


def plan_keys_cases(check: Check, root: pathlib.Path) -> None:
    """The key lists of `plan_files` with all four frontends chosen, the home directory /h, and the
    providers of `providers.KEYED` beside an overlay that allows KEY_HOST: on Linux, on macOS, on
    Linux without providers.toml; and each refusal of a key, on Linux."""
    profile = profile_module.load(profile_module.DUMMY)
    home = pathlib.Path("/h")
    count = 0

    def planned(
        text: str | None, platform: str, home_dir: pathlib.Path = home
    ) -> list[tuple[pathlib.Path, bytes, int | None, str]]:
        nonlocal count
        count += 1
        overlay = key_overlay(root / f"overlay-{count}", text)
        with mock.patch("sys.platform", platform):
            return plan_files(profile, overlay, frontends.FRONTENDS, home_dir, None)

    linux = planned(providers.KEYED, "linux")
    labels = [label for _, _, _, label in linux]
    want = [
        *(f"~/{DIRECTORY}/{name}.json" for name in frontends.FRONTENDS),
        *(f"~/{DIRECTORY}/{name}.keys" for name in frontends.FRONTENDS),
        f"~/{DIRECTORY}/{INNER_OFF_NAME}",
    ]
    check(
        labels[: len(want)] == want,
        f"linux: plan_files plans the four srt files, then the four key lists in the order of FRONTENDS, "
        f"then Claude Code's override: {labels[: len(want)]}",
    )
    lists = {dest.name: (dest, data, mode) for dest, data, mode, _ in linux if dest.suffix == ".keys"}
    check(
        all(dest == home / DIRECTORY / name and mode is None for name, (dest, _, mode) in lists.items()),
        f"linux: each key list is <home>/{DIRECTORY}/<frontend>.keys, mode None: "
        f"{[(str(d), m) for d, _, m in lists.values()]}",
    )
    got = {name: data for name, (_, data, _) in lists.items()}
    a_key, b_key, c = (
        b"AGENTBOX_KEY_A_KEY /h/k/a-key\n",
        b"AGENTBOX_KEY_B_KEY /h/k/b.key\n",
        b"AGENTBOX_KEY_C /h/k/c\n",
    )
    check(
        got
        == {
            "claude.keys": b"",
            "opencode.keys": a_key + c,
            "omp.keys": a_key + b_key + c,
            "antigravity.keys": b"",
        },
        f"linux: each key list holds VAR PATH of each file key, ~/ expanded, sorted by VAR, and is empty "
        f"without one: {got}",
    )
    srt = {
        dest.name: data
        for dest, data, _, _ in linux
        if dest.suffix == ".json" and dest.name != INNER_OFF_NAME
    }
    names = {
        name: [
            e["name"]
            for e in cast("dict[str, Any]", jsonio.loads(data.decode(), where=name))["credentials"][
                "envVars"
            ][len(FORGE_VARIABLES) :]
        ]
        for name, data in srt.items()
    }
    check(
        names["opencode.json"] == ["AGENTBOX_KEY_A_KEY", "AGENTBOX_KEY_C", "MY_KEY"]
        and names["omp.json"] == ["AGENTBOX_KEY_A_KEY", "AGENTBOX_KEY_B_KEY", "AGENTBOX_KEY_C", "MY_KEY"]
        and names["claude.json"] == names["antigravity.json"] == [],
        f"linux: plan_files gives srt_settings each frontend's keys: {names}",
    )
    custom = planned(providers.KEYED.replace("~/k/", "~/.config/custom/"), "linux")
    for dest, data, _, _ in custom:
        if dest.name in srt:
            settings = cast("dict[str, Any]", jsonio.loads(data.decode(), where=dest.name))
            check(
                "/h/.config" in settings["filesystem"]["allowRead"]
                and settings["credentials"].get("files")
                == [
                    {"path": f"/h/.config/custom/{name}", "mode": "deny"} for name in ("a-key", "c", "b.key")
                ],
                f"linux, {dest.name}: key files are denied under the readable .config directory",
            )
    darwin, unkeyed = planned(providers.KEYED, "darwin"), planned(None, "darwin")

    def reads(files: list[tuple[pathlib.Path, bytes, int | None, str]], name: str) -> list[str]:
        data = next(data for dest, data, _, _ in files if dest.name == f"{name}.json")
        return cast("dict[str, Any]", jsonio.loads(data.decode(), where=name))["filesystem"]["allowRead"]

    added = {name: reads(darwin, name)[len(reads(unkeyed, name)) :] for name in frontends.FRONTENDS}
    check(
        not [label for _, _, _, label in darwin if label.endswith(".keys")]
        and [label for _, _, _, label in darwin] == [label for _, _, _, label in unkeyed]
        and added == KEYED_FILES,
        f"darwin: plan_files plans no key list, the same files as without providers.toml, and gives "
        f"srt_settings each frontend's keys, whose files end its allowRead: {added}",
    )
    bare = {dest.name: data for dest, data, _, _ in planned(None, "linux") if dest.suffix == ".keys"}
    check(
        bare == {f"{name}.keys": b"" for name in frontends.FRONTENDS},
        f"linux, no providers.toml: the four key lists are empty: {bare}",
    )
    message = refused(lambda: planned(providers.KEYED, "linux", pathlib.Path("/h[1]")))
    check(
        message is not None and "/h[1]/k/a-key" in message and "without glob characters" in message,
        f"linux: the expanded home must not turn a key path into a pattern: {message!r}",
    )
    for label, text, words in [
        ("a relative path", providers.keyed("p", "{file:k/a}"), ["[p]"]),
        ("a .. segment after ~/", providers.keyed("p", "{file:~/../a}"), ["[p]"]),
        ("a .. segment after /", providers.keyed("p", "{file:/x/../a}"), ["[p]"]),
        (
            "two paths on one variable",
            providers.keyed("p", "{file:~/k/a-key}") + providers.keyed("q", "{file:~/j/a.key}"),
            ["[p]", "[q]"],
        ),
        ("{env:AGENTBOX_GITHUB_TOKENS}", providers.keyed("p", "{env:AGENTBOX_GITHUB_TOKENS}"), ["[p]"]),
        ("{env:GIT_CONFIG_VALUE_3}", providers.keyed("p", "{env:GIT_CONFIG_VALUE_3}"), ["[p]"]),
        ("{env:GITLAB_TOKEN}", providers.keyed("p", "{env:GITLAB_TOKEN}"), ["[p]"]),
        (
            "{env:AGENTBOX_KEY_X} beside {file:~/k/x}",
            providers.keyed("p", "{env:AGENTBOX_KEY_X}") + providers.keyed("q", "{file:~/k/x}"),
            ["[p]", "[q]"],
        ),
    ]:
        message = refused(lambda text=text: planned(text, "linux"))
        check(
            message is not None and "\n" not in message and all(w in message for w in words),
            f"linux, a key with {label}: plan_files exits 2 with one line that names {words}: {message!r}",
        )


def plan_directory_key_cases(check: Check, root: pathlib.Path) -> None:
    """`plan_files` with opencode chosen, on Linux and on macOS, on scratch homes whose opencode
    provider has the key `{file:~/k/d}`, where ~/k/d is a directory, a symbolic link to a
    directory, a regular file, and missing."""
    profile = profile_module.load(profile_module.DUMMY)
    overlay = key_overlay(
        root / "overlay", providers.keyed("p", "{file:~/k/d}", extra='frontends = ["opencode"]\n')
    )
    for platform in ("linux", "darwin"):
        for kind in ("a directory", "a link to a directory", "a regular file", "missing"):
            home = root / f"home-{platform}-{kind.replace(' ', '-')}"
            (home / "k").mkdir(parents=True)
            path = home / "k" / "d"
            if kind == "a directory":
                path.mkdir()
            elif kind == "a link to a directory":
                (home / "j").mkdir()
                path.symlink_to(home / "j")
            elif kind == "a regular file":
                path.write_text("")
            with mock.patch("sys.platform", platform):
                message = refused(lambda home=home: plan_files(profile, overlay, ("opencode",), home, None))
            if "directory" in kind:
                check(
                    message is not None
                    and "\n" not in message
                    and "providers.toml" in message
                    and "~/k/d" in message,
                    f"{platform}, a key path that is {kind}: plan_files exits 2 with one line that names "
                    f"providers.toml and ~/k/d: {message!r}",
                )
            else:
                check(
                    message is None, f"{platform}, a key path that is {kind}: plan_files plans: {message!r}"
                )


def plan_store_cases(check: Check, root: pathlib.Path) -> None:
    """`plan_files` on Linux, with the dummy profile and an overlay that allows
    `gitlab.example.org`, on scratch homes whose token store holds the directories `github.com`
    and `gitlab.example.org`, a directory `GitLab.example.org`, a directory whose name ends in a
    newline, a file `gitlab.example.org`; with no store, a store that is a file, and a store that
    cannot be listed; and on macOS with the first store."""
    profile = profile_module.load(profile_module.DUMMY)
    root.mkdir()
    overlay = root / "network.toml"
    overlay.write_text('allow = ["gitlab.example.org"]\n')
    count = 0

    def home_with(*entries: str, files: Sequence[str] = ()) -> pathlib.Path:
        nonlocal count
        count += 1
        home = root / f"home-{count}"
        store = home / forge_module.STORE
        home.mkdir()
        for entry in entries:
            (store / entry).mkdir(parents=True)
        for name in files:
            store.mkdir(parents=True, exist_ok=True)
            (store / name).write_text("")
        return home

    def gitlab(home: pathlib.Path, platform: str = "linux") -> object:
        with mock.patch("sys.platform", platform):
            planned = plan_files(profile, overlay, ("claude",), home, None)
        obj = cast("dict[str, Any]", jsonio.loads(planned[0][1].decode(), where=planned[0][3]))
        return obj.get("credentials", {}).get("envVars", [None, None])[1]

    both = home_with("github.com", "gitlab.example.org")
    got = gitlab(both)
    check(
        got == {"name": "GITLAB_TOKEN", "mode": "mask", "injectHosts": ["gitlab.example.org"]},
        f"linux, a store with github.com and gitlab.example.org: GITLAB_TOKEN's inject host is "
        f"gitlab.example.org: {got}",
    )
    got = gitlab(both, "darwin")
    check(got is None, f"darwin, the same store: the file has no credentials: {got}")
    capital = home_with("github.com", "GitLab.example.org")
    message = refused(lambda: gitlab(capital))
    named = capital / forge_module.STORE / "GitLab.example.org"
    check(
        message is not None and str(named) in message and "\n" not in message,
        f"linux, a store directory GitLab.example.org: plan_files exits 2 with one line that names it: "
        f"{message!r}",
    )
    newline = home_with("github.com", "gitlab.example.org\n")
    message = refused(lambda: gitlab(newline))
    check(
        message is not None and "gitlab.example.org" in message and "\n" not in message,
        f"linux, a store directory whose name ends in a newline: plan_files exits 2 with one line that "
        f"names it: {message!r}",
    )
    store_file = home_with()
    (store_file / forge_module.STORE).parent.mkdir(parents=True)
    (store_file / forge_module.STORE).write_text("")
    for label, home in (
        ("no store", home_with()),
        ("a store that is a file", store_file),
        ("a store with a file gitlab.example.org", home_with("github.com", files=["gitlab.example.org"])),
    ):
        got = gitlab(home)
        check(
            got == {"name": "GITLAB_TOKEN", "mode": "deny"},
            f"linux, {label}: GITLAB_TOKEN is mode deny: {got}",
        )
    # Root lists a directory of mode 300, so the case refuses nothing there.
    if os.geteuid() != 0:
        closed = home_with("github.com")
        store = closed / forge_module.STORE
        store.chmod(0o300)
        try:
            message = refused(lambda: gitlab(closed))
        finally:
            store.chmod(0o700)  # not private: the scratch directory's own mode again, so it can go
        check(
            message is not None and str(store) in message and "\n" not in message,
            f"linux, a store that cannot be listed: plan_files exits 2 with one line that names it: "
            f"{message!r}",
        )


def forge_guard_cases(check: Check) -> None:
    """The forge token store in the frontends' own read denies: the settings template's
    `permissions.deny` holds its `Read` rule, and the guard list of OpenCode, oh-my-pi and
    Antigravity, rendered with the dummy profile, its path below the dummy home."""
    template = cast("dict[str, Any]", jsonio.load(REPO / "settings" / "settings.proposal.json"))
    rule = "Read(/{home}/.config/research-harness/forge/**)"
    check(rule in template["permissions"]["deny"], f"the template's permissions.deny holds {rule}")
    profile = profile_module.load(profile_module.DUMMY, home=profile_module.DUMMY_HOME)
    path = f"{profile_module.DUMMY_HOME}/.config/research-harness/forge/**"
    opencode = REPO / "settings" / "guard-paths.json"
    lists = {
        "opencode": profile_module.render_file(opencode, profile),
        "omp": frontends.adapter("omp").guard_paths(profile),
        "antigravity": frontends.adapter("antigravity").guard_paths(
            profile, pathlib.Path(profile.home) / ".gemini"
        ),
    }
    for name, text in lists.items():
        deny = cast("dict[str, list[str]]", jsonio.loads(text, where=name))["deny"]
        check(path in deny, f"{name}: the rendered guard list denies {path}")


def dotfiles_guard_cases(check: Check) -> None:
    """The dotfiles token, which no frontend reads, in every list that denies the forge token store:
    the settings template's `permissions.deny`, `sandbox.filesystem.denyRead` and
    `sandbox.credentials.files`, the guard list of OpenCode, oh-my-pi and Antigravity rendered with
    the dummy profile, and the `denyRead` of each frontend's srt settings from the template and the
    shipped policy."""
    template = cast("dict[str, Any]", jsonio.load(REPO / "settings" / "settings.proposal.json"))
    rule = "Read(/{home}/.config/dotfiles-credentials/**)"
    check(rule in template["permissions"]["deny"], f"the template's permissions.deny holds {rule}")
    token = "~" + SHIPPED_DOTFILES[2:]
    sandbox = template["sandbox"]
    check(
        token in sandbox["filesystem"]["denyRead"],
        f"the template's sandbox.filesystem.denyRead holds {token}",
    )
    check(
        {"path": token, "mode": "deny"} in sandbox["credentials"]["files"],
        f"the template's sandbox.credentials.files names {token}, mode deny",
    )
    profile = profile_module.load(profile_module.DUMMY, home=profile_module.DUMMY_HOME)
    path = f"{profile_module.DUMMY_HOME}/.config/dotfiles-credentials/**"
    opencode = REPO / "settings" / "guard-paths.json"
    lists = {
        "opencode": profile_module.render_file(opencode, profile),
        "omp": frontends.adapter("omp").guard_paths(profile),
        "antigravity": frontends.adapter("antigravity").guard_paths(
            profile, pathlib.Path(profile.home) / ".gemini"
        ),
    }
    for name, text in lists.items():
        deny = cast("dict[str, list[str]]", jsonio.loads(text, where=name))["deny"]
        check(path in deny, f"{name}: the rendered guard list denies {path}")
    policy = load_policy(POLICY)
    for name in frontends.FRONTENDS:
        fs = cast(
            "dict[str, list[str]]",
            srt_settings(name, sandbox, policy, Machine(pathlib.Path("/h"), "/t", "darwin", ()), ())[
                "filesystem"
            ],
        )
        check(
            SHIPPED_DOTFILES in fs["denyRead"] and SHIPPED_DOTFILES not in fs["allowRead"],
            f"{name}: the dotfiles token is a read deny and no read allow: "
            f"{[p for p in fs['denyRead'] if p.startswith('/h/.config/dot')]}",
        )


def sealed_guard_cases(check: Check) -> None:
    """The sealed secrets of scripts/sealed.py, which no frontend reads, in every list that denies
    the dotfiles token: the settings template's `permissions.deny`, `sandbox.filesystem.denyRead`
    and `sandbox.credentials.files`, the guard list of OpenCode, oh-my-pi and Antigravity rendered
    with the dummy profile, and the `denyRead` of each frontend's srt settings from the template and
    the shipped policy, whose `own` lists do not name the directory. The template's
    `permissions.deny` also refuses a command that runs ghx, glabx or git-credential-sealed."""
    template = cast("dict[str, Any]", jsonio.load(REPO / "settings" / "settings.proposal.json"))
    deny = cast("list[str]", template["permissions"]["deny"])
    for rule in (
        "Read(/{home}/.config/research-harness/sealed/**)",
        "Bash(ghx)",
        "Bash(ghx *)",
        "Bash(glabx)",
        "Bash(glabx *)",
        "Bash(git-credential-sealed *)",
    ):
        check(rule in deny, f"the template's permissions.deny holds {rule}")
    directory = "~" + SHIPPED_SEALED[2:]
    sandbox = template["sandbox"]
    check(
        directory in sandbox["filesystem"]["denyRead"],
        f"the template's sandbox.filesystem.denyRead holds {directory}",
    )
    check(
        {"path": directory, "mode": "deny"} in sandbox["credentials"]["files"],
        f"the template's sandbox.credentials.files names {directory}, mode deny",
    )
    profile = profile_module.load(profile_module.DUMMY, home=profile_module.DUMMY_HOME)
    path = f"{profile_module.DUMMY_HOME}/.config/research-harness/sealed/**"
    opencode = REPO / "settings" / "guard-paths.json"
    lists = {
        "opencode": profile_module.render_file(opencode, profile),
        "omp": frontends.adapter("omp").guard_paths(profile),
        "antigravity": frontends.adapter("antigravity").guard_paths(
            profile, pathlib.Path(profile.home) / ".gemini"
        ),
    }
    for name, text in lists.items():
        guard = cast("dict[str, list[str]]", jsonio.loads(text, where=name))["deny"]
        check(path in guard, f"{name}: the rendered guard list denies {path}")
    policy = load_policy(POLICY)
    for name in frontends.FRONTENDS:
        own = [p for p in policy.frontends[name].own if "research-harness/sealed" in p]
        check(not own, f"{name}: the policy's own list does not name the sealed directory: {own}")
        fs = cast(
            "dict[str, list[str]]",
            srt_settings(name, sandbox, policy, Machine(pathlib.Path("/h"), "/t", "darwin", ()), ())[
                "filesystem"
            ],
        )
        check(
            SHIPPED_SEALED in fs["denyRead"]
            and not [p for p in fs["allowRead"] if below(p, [SHIPPED_SEALED])],
            f"{name}: the sealed directory is a read deny, and no read allow is at or below it: "
            f"{[p for p in fs['denyRead'] if p.startswith('/h/.config/research')]}",
        )


def template_cases(check: Check) -> None:
    """`srt_settings` of each frontend on the settings template's `sandbox` object, with a fixture
    domain list, the shipped policy and the keys of SHIPPED_PROVIDERS."""
    template = cast("dict[str, Any]", jsonio.load(REPO / "settings" / "settings.proposal.json"))["sandbox"]
    template["network"]["allowedDomains"] = ["example.org", "*.example.org"]
    policy = load_policy(POLICY)
    home = pathlib.Path("/h")
    credentials = ["/h" + c["path"][1:] for c in template["credentials"]["files"]]
    rendered = {
        name: srt_settings(name, template, policy, Machine(home, "/t", "darwin", ()), shipped_keys(name))
        for name in frontends.FRONTENDS
    }

    def values(obj: object) -> list[object]:
        if isinstance(obj, dict):
            return [v for x in cast("dict[str, object]", obj).values() for v in values(x)]
        if isinstance(obj, list):
            return [v for x in cast("list[object]", obj) for v in values(x)]
        return [obj]

    for name, s in rendered.items():
        fs = cast("dict[str, list[str]]", s["filesystem"])
        mine = ["/h" + p[1:] for p in policy.frontends[name].own]
        counts = {c: fs["denyRead"].count(c) + fs["denyRead"].count(f"{c}/*") for c in credentials}
        check(
            all(k == (0 if c in mine else 1) for c, k in counts.items()),
            f"{name}: each credential path is a read deny once, as itself or as its glob, its own none: "
            f"{ {c: k for c, k in counts.items() if k != 1} }",
        )
        # A path that two frontends own is no other frontend's path for either of them.
        others = [
            p
            for other, paths in SHIPPED_OWN.items()
            if other != name
            for p in paths
            if p not in SHIPPED_OWN[name]
        ]
        check(
            all(p in fs["allowRead"] and p not in fs["denyRead"] + fs["denyWrite"] for p in SHIPPED_OWN[name])
            and all(p in fs["denyRead"] for p in others),
            f"{name}: its own credential files are read allows and in no deny list, every other frontend's "
            f"a read deny: {[p for p in SHIPPED_OWN[name] if p in fs['denyRead']]}, "
            f"{[p for p in others if p not in fs['denyRead']]}",
        )
        reads = name in {"opencode", "omp"}
        wanted = "a read allow under the write deny ~/.config" if reads else "a read deny"
        check(
            (SHIPPED_KAIMON in fs["allowRead"]) == reads
            and (SHIPPED_KAIMON in fs["denyRead"]) != reads
            and (not reads or "/h/.config" in fs["denyWrite"])
            and not below(SHIPPED_KAIMON, fs["allowWrite"]),
            f"{name}: Kaimon's token is {wanted}, and no write allow covers it: "
            f"read allow {SHIPPED_KAIMON in fs['allowRead']}, read deny {SHIPPED_KAIMON in fs['denyRead']}, "
            f"write allows {fs['allowWrite']}",
        )
        check(
            {"/h/**/.env", "/h/**/.env.*", "/h/.cache/gh", "/h/.cache/kaimon/sessions.json"}
            <= set(fs["denyRead"])
            and "/h/Research/**/.githooks" in fs["denyWrite"],
            f"{name}: reads of .env files, ~/.cache/gh and Kaimon's sessions.json and writes of .githooks "
            f"are denied: {fs['denyRead'][-6:]}, {fs['denyWrite'][-4:]}",
        )
        check(
            fs["denyRead"][0] == "/h",
            f"{name}: the home directory is the first read deny: {fs['denyRead'][0]}",
        )
        check(
            ("/h/.cache/claude" in fs["allowWrite"]) == (name == "claude"),
            f"{name}: only claude writes ~/.cache/claude: {'/h/.cache/claude' in fs['allowWrite']}",
        )
        check(
            not [v for v in values(s) if isinstance(v, str) and v.startswith("~")],
            f"{name}: no value starts with ~",
        )
        check(all(len(set(v)) == len(v) for v in fs.values()), f"{name}: no list holds an entry twice")
        last = cast(
            "dict[str, list[str]]",
            srt_settings(name, template, policy, Machine(home, None, "darwin", ()), ())["filesystem"],
        )
        check(
            last["allowWrite"][-1] == "/h" + policy.frontends[name].state[-1][1:],
            f"{name}: with no tmpdir, allowWrite ends with the last state path: {last['allowWrite'][-3:]}",
        )
    claude = cast("dict[str, list[str]]", rendered["claude"]["filesystem"])
    check(
        "/h/.claude/agents" in claude["allowWrite"]
        and "/h/.claude" in claude["allowWrite"]
        and claude["allowWrite"][-1] == "/t"
        and claude["denyRead"][0] == "/h"
        and "/h/.claude.json" not in claude["denyWrite"] + claude["denyRead"],
        "claude: its directory writable, /t last, the home directory the first read deny, ~/.claude.json "
        "in no deny list",
    )
    roots = ["/h/.claude", "/h/.omp", "/h/.gemini"]
    opencode = cast("dict[str, list[str]]", rendered["opencode"]["filesystem"])
    hits = [p for key in ("allowWrite", "allowRead") for p in opencode[key] if below(p, roots)]
    check(not hits, f"opencode writes and reads nothing at or below another frontend's state: {hits}")
    forge_template_cases(
        check,
        template,
        rendered,
        {
            name: srt_settings(name, template, policy, Machine(home, "/t", "linux", ()), ())
            for name in frontends.FRONTENDS
        },
    )
    filesystem = template["filesystem"]
    check(
        "~/.cache/claude" not in filesystem["allowWrite"]
        and "~/Research/**/.githooks" in filesystem["denyWrite"]
        and {"~/**/.env", "~/**/.env.*", "~/.cache/gh", "~/.cache/kaimon/sessions.json"}
        <= set(filesystem["denyRead"]),
        "the template denies reads of .env files, ~/.cache/gh and Kaimon's sessions.json and writes of "
        "~/Research/**/.githooks, and allows no write of ~/.cache/claude",
    )
    for name, s in rendered.items():
        fs = cast("dict[str, list[str]]", s["filesystem"])
        mine = name == "claude"
        anthropic = (
            "writes ~/.config/anthropic/credentials and its lock, reads the credentials and has no write "
            "deny ~/.config"
            if mine
            else "neither writes ~/.config/anthropic/credentials and its lock nor reads the credentials, and "
            "keeps the write deny ~/.config"
        )
        check(
            ("/h/.config" in fs["denyWrite"]) != mine
            and "/h/.config/systemd/user" in fs["denyWrite"]
            and all((p in fs["allowWrite"]) == mine for p in (SHIPPED_ANTHROPIC, SHIPPED_LOCK))
            and (SHIPPED_ANTHROPIC in fs["allowRead"]) == mine
            and (SHIPPED_ANTHROPIC in fs["denyRead"]) != mine,
            f"{name} {anthropic}; ~/.config/systemd/user stays a write deny: {fs['allowWrite'][-4:]}, "
            f"{[p for p in fs['denyWrite'] if p.startswith('/h/.config')]}",
        )
        agy = name == "antigravity"
        check(
            (SHIPPED_AGY in fs["allowRead"]) == agy and (SHIPPED_AGY in fs["denyRead"]) != agy,
            f"{name} {'reads' if agy else 'is denied reads of'} ~/.gemini/jetski-standalone-oauth-token",
        )
    keys = filesystem["denyRead"].index("~/.config/api-keys")
    after = [SHIPPED_ANTHROPIC, SHIPPED_AGY]
    check(
        filesystem["denyRead"][keys + 1 : keys + 3] == ["~" + p[2:] for p in after]
        and {"~" + p[2:] for p in after} <= {c["path"] for c in template["credentials"]["files"]}
        and opencode["denyRead"][opencode["denyRead"].index(f"{SHIPPED_KEYS}/*") + 1 :][:2] == after,
        f"the template denies reads of ~/.config/anthropic/credentials and "
        f"~/.gemini/jetski-standalone-oauth-token after ~/.config/api-keys, and names both in "
        f"credentials.files; opencode's file keeps them there: {filesystem['denyRead'][keys : keys + 3]}",
    )
    shipped_key_cases(check, template, policy, rendered)


def shipped_key_cases(
    check: Check, template: Mapping[str, object], policy: Policy, rendered: Mapping[str, dict[str, object]]
) -> None:
    """The key files of SHIPPED_PROVIDERS in `rendered`, each frontend's file of `template_cases`
    for darwin, and in the same files for linux."""
    home = pathlib.Path("/h")
    # antigravity's own entry follows ~/.config/api-keys, so its list without the reader's own entries
    # holds the literal at the index of the reader's glob.
    antigravity = cast("dict[str, list[str]]", rendered["antigravity"]["filesystem"])
    linux = {
        name: srt_settings(name, template, policy, Machine(home, "/t", "linux", ()), shipped_keys(name))
        for name in frontends.FRONTENDS
    }
    for name in ("opencode", "omp"):
        fs = cast("dict[str, list[str]]", rendered[name]["filesystem"])
        literal = [p for p in fs["denyRead"] if p.startswith(SHIPPED_KEYS)]
        readable = [p for p in fs["allowRead"] if below(p, [SHIPPED_KEYS])]
        check(
            literal == [f"{SHIPPED_KEYS}/*"]
            and fs["denyRead"].index(literal[0])
            == [p for p in antigravity["denyRead"] if p not in SHIPPED_OWN[name]].index(SHIPPED_KEYS)
            and readable == SHIPPED_KEY_FILES[name],
            f"darwin, {name}: ~/.config/api-keys is the read deny glob ~/.config/api-keys/* in its place, "
            f"and the key files of its providers, and no other file there, are read allows: {literal}, "
            f"{readable}",
        )
        fs = cast("dict[str, list[str]]", linux[name]["filesystem"])
        literal = [p for p in fs["denyRead"] if p.startswith(SHIPPED_KEYS)]
        readable = [p for p in fs["allowRead"] if below(p, [SHIPPED_KEYS])]
        check(
            literal == [SHIPPED_KEYS] and readable == [],
            f"linux, {name}: ~/.config/api-keys stays a literal read deny, and no path below it is a read "
            f"allow: {literal}, {readable}",
        )
    for name in ("claude", "antigravity"):
        for platform, s in (("darwin", rendered[name]), ("linux", linux[name])):
            fs = cast("dict[str, list[str]]", s["filesystem"])
            check(
                [p for p in fs["denyRead"] if p.startswith(SHIPPED_KEYS)] == [SHIPPED_KEYS]
                and not [p for p in fs["allowRead"] if below(p, [SHIPPED_KEYS])],
                f"{platform}, {name}: ~/.config/api-keys stays a literal read deny, and no path below it is "
                f"a read allow",
            )


# The script of the cases' srt: it writes its arguments, each ended by a NUL, to srt-args, its
# environment to srt-env, its parent's process ID to srt-parent and its own to srt-pid, in the
# home directory that holds it at .local/bin/srt, then exits with $STUB_STATUS.
STUB_SRT = """\
#!/bin/sh
home=${0%/.local/bin/srt}
for a in "$@"; do printf '%s\\0' "$a"; done > "$home/srt-args"
/usr/bin/env > "$home/srt-env"
echo "$PPID" > "$home/srt-parent"
echo "$$" > "$home/srt-pid"
exit "${STUB_STATUS:-0}"
"""
# The interpreter and the worktree hook with which sandbox/agentbox starts the worktree broker, and
# the broker's directory, relative to the home directory.
BOX_PYTHON = pathlib.PurePosixPath(".local", "share", "research-harness", "python", "bin", "python")
BOX_HOOK = pathlib.PurePosixPath(".claude", "hooks", "worktree.py")
# The script of an interpreter of the cases that writes its arguments, each ended by a NUL, to
# broker-args in the home directory that holds it at BOX_PYTHON, and GIT_CONFIG_COUNT,
# AGENTBOX_GITHUB_TOKENS and AGENTBOX_KEY_A of its environment, each as a line <name>=<value> where
# it is set, to broker-env, and nothing else.
STUB_IDLE = """\
#!/bin/sh
home=${0%/.local/share/research-harness/python/bin/python}
for a in "$@"; do printf '%s\\0' "$a"; done > "$home/broker-args"
{
    [ -z "${GIT_CONFIG_COUNT+set}" ] || printf 'GIT_CONFIG_COUNT=%s\\n' "$GIT_CONFIG_COUNT"
    [ -z "${AGENTBOX_GITHUB_TOKENS+set}" ] || printf 'AGENTBOX_GITHUB_TOKENS=%s\\n' "$AGENTBOX_GITHUB_TOKENS"
    [ -z "${AGENTBOX_KEY_A+set}" ] || printf 'AGENTBOX_KEY_A=%s\\n' "$AGENTBOX_KEY_A"
} > "$home/broker-env"
"""
# The address and the token that the cases' interpreter STUB_PYTHON writes into the broker's
# address file; the token is made at run time.
BROKER_ADDRESS = "127.0.0.1:4242"
BROKER_TOKEN = secrets.token_hex(32)


def stub_broker(line: str, *, newline: bool = True) -> str:
    """The script of an interpreter of the cases that writes its arguments as STUB_IDLE does, then
    `{}` to `<base>-box.json` and `line`, ended by a newline where `newline` says so, to
    `<base>.addr`, `<base>` its third argument, as the broker's `--listen <base>` does, and binds
    nothing."""
    end = "\\n" if newline else ""
    return (
        STUB_IDLE
        + f"printf '{{}}\\n' > \"$3-box.json\"\nprintf '%s{end}' {shlex.quote(line)} > \"$3.addr\"\n"
    )


# The script of the cases' interpreter: a broker that writes BROKER_ADDRESS and BROKER_TOKEN.
STUB_PYTHON = stub_broker(f"{BROKER_ADDRESS} {BROKER_TOKEN}")
# The variables of the worktree broker that sandbox/agentbox exports.
BROKER_VARIABLES = ("AGENTBOX_BROKER", "AGENTBOX_BROKER_TOKEN", "AGENTBOX_SETTINGS")
# The variables of the forges that the stub interpreter records.
BROKER_FORGE = ("GIT_CONFIG_COUNT", "AGENTBOX_GITHUB_TOKENS")
# The line that makes STUB_PYTHON exit before it writes anything where the broker's address file or
# settings file of its base is there when it starts.
STALE_EXIT = 'if [ -e "$3.addr" ] || [ -e "$3-box.json" ]; then exit 0; fi\n'
# The script that writes the line $2 to the address file and {} to the settings file of its own
# process ID in the broker's directory $1, and then execs sandbox/agentbox, $3, for omp, which so
# finds both files of its process ID there.
STALE_FILES = """\
mkdir -p "$1" && printf '%s\\n' "$2" > "$1/$$.addr" && printf '{}\\n' > "$1/$$-box.json" && exec "$3" omp
"""
# The exit status of the stub srt in the case of the status.
STUB_EXIT = 7
# The variables that the shell itself sets in the environment of a program it starts.
SHELL_SET = {"PWD", "OLDPWD", "SHLVL", "_"}
# The variables of the caller in each case: names that a script could use for its own values.
CALLER = {
    "LANG": "C",
    "name": "caller",
    "policy": "caller",
    "program": "caller",
    "file": "caller",
    "entry": "caller",
    "rest": "caller",
    "found": "caller",
    "dir": "caller",
}
# The cache variable of each tool that sandbox/agentbox sets, and its subdirectory of the run
# directory.
CACHES = {"npm_config_cache": "npm", "UV_CACHE_DIR": "uv", "TEXMFVAR": "texmf-var"}
# The directory below which sandbox/agentbox makes its run directory where TMPDIR is unset or
# empty.
FALLBACK_TMPDIR = pathlib.PurePosixPath("/", "tmp")
# The forge token store, relative to the home directory, and the GitLab host and the token of the
# store that each `Box` holds, beside a `github.com` directory with a default and the file of the
# owner BOX_OWNER, whose token is BOX_OWNER_TOKEN; the tokens are made at run time.
FORGE_STORE = pathlib.PurePosixPath(".config", "research-harness", "forge")
BOX_GITLAB = "gitlab.example.org"
BOX_TOKEN = f"T-g-{secrets.token_hex(4)}"
BOX_OWNER = "Owner-b"
BOX_OWNER_TOKEN = f"T-o-{secrets.token_hex(4)}"
# The variables of glab that sandbox/agentbox removes from the caller's environment.
GITLAB_REMOVED = ("GITLAB_ACCESS_TOKEN", "OAUTH_TOKEN")
# The most store files that sandbox/agentbox gives a git header entry, and the form of a store
# file's first line that it takes; the host directory's name and the owner's name before .store
# take the forms of `forge_module.HOST` and `forge_module.OWNER`.
GIT_ENTRIES = 16
STORE_LINE = re.compile(rb"https://([^:/@%\s]+):([A-Za-z0-9_.-]+)@(.*)")
DEFAULT_STORE = forge_module.DEFAULT + forge_module.SUFFIX
# Owner names whose byte order, capitals first, differs from the order of a locale that sorts by
# letter first; no two are one name in another case, which a file system without case would merge.
ORDER_NAMES = ("c", "B", "a", "D", "Z-1", "0")
# Host directories whose names are no host name in lower case.
BAD_HOSTS = ("GitHub.com", "-gh.example", "a..example", "example.", "a.-example", "a_b.example")
# Hidden host directories, which a glob of * does not list: two with a store file, one empty.
HIDDEN_HOSTS = (".hidden.example", "..odd", ".-x")
# The length in bytes of the <user>:<token> of the long credential of `limit_cases`: its base64 is
# 160 characters, past the 76 at which GNU base64 wraps its output.
LONG_CREDENTIAL = 120


def header_value(credential: bytes) -> str:
    """The value of git's header entry for `credential`, `<user>:<token>`."""
    return f"Authorization: Basic {base64.b64encode(credential).decode()}"


def store_files(store: pathlib.Path) -> list[pathlib.Path]:
    """The entries of `store` that sandbox/agentbox reads, and no others: (a) each entry at the top
    of `store`, hidden ones included, that is a directory or a link to one; one whose name is a
    host name in lower case (`forge_module.HOST`) is a host directory, and a directory whose name
    is no host name in lower case is in the list itself, for its line on stderr; (b) in each host
    directory, each entry whose name ends in .store, hidden ones included: the store files, those
    other than default.store in byte order, then default.store. A file, a FIFO or a dangling link
    at the top of `store`, an entry of a host directory whose name does not end in .store, and the
    entries of a directory in a host directory are not in the list. The directories are in byte
    order."""
    found: list[pathlib.Path] = []
    for host in sorted(store.iterdir() if store.is_dir() else [], key=lambda p: os.fsencode(p.name)):
        if not host.is_dir():
            continue
        if not forge_module.HOST.fullmatch(host.name):
            found.append(host)
            continue
        names = sorted(host.glob("*.store"), key=lambda p: os.fsencode(p.name))
        found += [p for p in names if p.name != DEFAULT_STORE] + [p for p in names if p.name == DEFAULT_STORE]
    return found


def git_headers(home: pathlib.Path) -> tuple[dict[str, str], list[pathlib.Path]]:
    """The git header entries and AGENTBOX_GITHUB_TOKENS that sandbox/agentbox exports for the token
    store of `home`, and the paths that it skips, each with a line on stderr, in the order of
    `store_files`. agentbox reads the entries that `store_files` lists, and no others: (a) each
    entry at the top of the store, hidden ones included, that is a directory or a link to one;
    (b) in each host directory, each entry whose name ends in .store, hidden ones included: the
    store files. It skips, each with one line, a directory at the top whose name is no host name in
    lower case, a store file that is no regular file, a store file whose name before .store is no
    owner's name or whose first line holds a NUL byte or is not https://<user>:<token>@<host> as
    STORE_LINE takes it, <host> the directory's name, and each store file after the first
    GIT_ENTRIES taken. The order of the skipped paths is that of `store_files`; agentbox writes
    its lines in another order, which no case compares."""
    variables: dict[str, str] = {}
    github: list[str] = []
    skipped: list[pathlib.Path] = []
    count = 0
    for path in store_files(home / FORGE_STORE):
        name = path.name.removesuffix(".store")
        try:
            first = path.read_bytes().split(b"\n")[0] if path.is_file() else b""
        except OSError:
            first = b""
        line = STORE_LINE.fullmatch(first) if b"\0" not in first else None
        host = path.parent.name
        if path.is_dir() or not forge_module.OWNER.fullmatch(name) or not line or line[3] != host.encode():
            skipped.append(path)
            continue
        if count == GIT_ENTRIES:
            skipped.append(path)
            continue
        owner = "" if path.name == DEFAULT_STORE else f"{name}/"
        variables[f"GIT_CONFIG_KEY_{count}"] = f"http.https://{host}/{owner}.extraHeader"
        variables[f"GIT_CONFIG_VALUE_{count}"] = header_value(line[1] + b":" + line[2])
        if host == "github.com":
            github.append(f"{name}={line[2].decode()}")
        count += 1
    if count:
        variables["GIT_CONFIG_COUNT"] = str(count)
    if github:
        variables["AGENTBOX_GITHUB_TOKENS"] = " ".join(github)
    return variables, skipped


def write_store(home: pathlib.Path, relative: pathlib.PurePosixPath, line: str) -> None:
    """The private file `relative` of `home` holding `line`, its directories made."""
    (home / relative).parent.mkdir(parents=True, exist_ok=True)
    fsutil.write_private(home / relative, line.encode())


def stub(path: pathlib.Path) -> None:
    """An executable stub program at `path` that exits 0, its directories made."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\nexit 0\n")
    path.chmod(0o755)


@dataclass(frozen=True)
class Box:
    """A scratch home for sandbox/agentbox: the stub srt (STUB_SRT) in ~/.local/bin, the stub
    interpreter STUB_PYTHON at BOX_PYTHON and a stub hook file at BOX_HOOK, the srt settings file
    of each frontend and Claude Code's override in the sandbox directory, a stub of each
    frontend's program in path/, a stub uname there that prints Darwin, so that srt runs the
    program itself on every system (`relay_cases` takes Linux), the empty directory tmpdir/ for
    $TMPDIR, and a forge token store
    with the GitLab file of BOX_GITLAB and BOX_TOKEN, a `github.com` default with BOX_TOKEN, and the
    `github.com` file of BOX_OWNER with BOX_OWNER_TOKEN."""

    home: pathlib.Path

    @classmethod
    def fresh(cls, root: pathlib.Path, label: str) -> Box:
        home = root / label
        (home / ".local" / "bin").mkdir(parents=True)
        (home / DIRECTORY).mkdir(parents=True)
        (home / "tmpdir").mkdir()
        srt = home / ".local" / "bin" / "srt"
        srt.write_text(STUB_SRT)
        srt.chmod(0o755)
        (home / BOX_PYTHON).parent.mkdir(parents=True)
        (home / BOX_PYTHON).write_text(STUB_PYTHON)
        (home / BOX_PYTHON).chmod(0o755)
        (home / BOX_HOOK).parent.mkdir(parents=True)
        (home / BOX_HOOK).write_text("# the stub of the worktree hook\n")
        for name in (*frontends.FRONTENDS, "claude-inner-off"):
            (home / DIRECTORY / f"{name}.json").write_text("{}\n")
        for program in ("claude", "opencode", "omp", "agy"):
            stub(home / "path" / program)
        (home / "path" / "uname").write_text("#!/bin/sh\necho Darwin\n")
        (home / "path" / "uname").chmod(0o755)
        for host, name, user, token in [
            (BOX_GITLAB, "group-a", "oauth2", BOX_TOKEN),
            ("github.com", "default", "x-access-token", BOX_TOKEN),
            ("github.com", BOX_OWNER, "x-access-token", BOX_OWNER_TOKEN),
        ]:
            (home / FORGE_STORE / host).mkdir(parents=True, exist_ok=True)
            line = f"https://{user}:{token}@{host}\n".encode()
            fsutil.write_private(home / FORGE_STORE / host / f"{name}.store", line)
        return cls(home)

    def forge(self) -> dict[str, str]:
        """The variables of the forges that a run with the store of `fresh` exports: no prompt of
        git, the GitLab host and token, GLAB_CONFIG_DIR and GH_CONFIG_DIR, the glab and gh
        subdirectories of the one directory in tmpdir/, and the git header entries and
        AGENTBOX_GITHUB_TOKENS of the store as it is now (`git_headers`); or {} where tmpdir/
        does not hold exactly one directory."""
        made = self.made()
        if len(made) != 1:
            return {}
        return {
            "GIT_TERMINAL_PROMPT": "0",
            "GLAB_CONFIG_DIR": f"{made[0]}/glab",
            "GH_CONFIG_DIR": f"{made[0]}/gh",
            "GITLAB_HOST": BOX_GITLAB,
            "GITLAB_TOKEN": BOX_TOKEN,
            **git_headers(self.home)[0],
        }

    def base(self) -> str | None:
        """The base path of the broker of the last run, `<pid>` in BROKER_DIR with the process ID
        that the stub srt ran as, or None where it did not run."""
        pid = self.home / "srt-pid"
        return f"{self.home}/{BROKER_DIR}/{pid.read_text().strip()}" if pid.exists() else None

    def broker(self) -> dict[str, str]:
        """The variables of the worktree broker that a run with the stubs of `fresh` exports:
        AGENTBOX_BROKER and AGENTBOX_BROKER_TOKEN as STUB_PYTHON writes them, and AGENTBOX_SETTINGS
        the settings file of the session, `<base>-box.json`; or {} where srt did not run."""
        base = self.base()
        if base is None:
            return {}
        return {
            "AGENTBOX_BROKER": BROKER_ADDRESS,
            "AGENTBOX_BROKER_TOKEN": BROKER_TOKEN,
            "AGENTBOX_SETTINGS": f"{base}-box.json",
        }

    def broker_args(self) -> list[str] | None:
        """The arguments that the stub interpreter saw, or None where it did not run."""
        path = self.home / "broker-args"
        return path.read_text().split("\0")[:-1] if path.exists() else None

    def broker_env(self) -> dict[str, str] | None:
        """GIT_CONFIG_COUNT, AGENTBOX_GITHUB_TOKENS and AGENTBOX_KEY_A as the stub interpreter saw
        them, each where it was set, or None where it did not run."""
        path = self.home / "broker-env"
        lines = path.read_text().splitlines() if path.exists() else None
        return None if lines is None else {k: v for k, _, v in (line.partition("=") for line in lines)}

    def configs_empty(self) -> bool:
        """Whether the run directory's glab and gh subdirectories are empty directories."""
        made = self.made()
        configs = [made[0] / "glab", made[0] / "gh"] if len(made) == 1 else []
        return bool(configs) and all(d.is_dir() and not any(d.iterdir()) for d in configs)

    def env(self, **extra: str) -> dict[str, str]:
        """The environment of a run: HOME, a PATH with path/ first, TMPDIR the directory tmpdir/,
        CALLER and `extra`."""
        return {
            "HOME": str(self.home),
            "PATH": f"{self.home}/path:/usr/bin:/bin",
            "TMPDIR": str(self.home / "tmpdir"),
            **CALLER,
            **extra,
        }

    def run(
        self,
        *args: str,
        cwd: pathlib.Path | None = None,
        variables: Mapping[str, str] | None = None,
        timeout: float = 60,
        **extra: str,
    ) -> subprocess.CompletedProcess[str]:
        """sandbox/agentbox with `args`, in the environment `env` with `variables` and `extra`,
        with `cwd` as the working directory where it is given; it raises TimeoutExpired after
        `timeout` seconds."""
        return subprocess.run(
            [str(REPO / "sandbox" / "agentbox"), *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=self.env(**(variables or {}), **extra),
            cwd=cwd,
            timeout=timeout,
            check=False,
        )

    def made(self) -> list[pathlib.Path]:
        """The entries that the runs made in tmpdir/."""
        return sorted((self.home / "tmpdir").iterdir())

    def caches(self) -> dict[str, str]:
        """The cache variables of CACHES, each the path of its subdirectory of the one directory in
        tmpdir/, or {} where tmpdir/ does not hold exactly one directory whose name starts with
        agentbox. and that holds the three subdirectories."""
        made = self.made()
        if len(made) != 1 or not made[0].name.startswith("agentbox."):
            return {}
        if not all((made[0] / sub).is_dir() for sub in CACHES.values()):
            return {}
        return {name: f"{made[0]}/{sub}" for name, sub in CACHES.items()}

    def argv(self) -> list[str] | None:
        """The arguments that the stub srt saw, or None where it did not run."""
        path = self.home / "srt-args"
        return path.read_text().split("\0")[:-1] if path.exists() else None

    def environment(self) -> dict[str, str]:
        """The environment that the stub srt saw, without SHELL_SET."""
        lines = (self.home / "srt-env").read_text().splitlines()
        pairs = [line.split("=", 1) for line in lines]
        return {k: v for k, v in pairs if k not in SHELL_SET}

    def broker_seen(self) -> dict[str, str | None]:
        """Each of BROKER_VARIABLES with the value that the stub srt saw, None where srt did not
        see it or did not run."""
        env = self.environment() if self.argv() is not None else {}
        return {k: env.get(k) for k in BROKER_VARIABLES}


def broker_settings_case(check: Check, box: Box, name: str, policy: str) -> None:
    """The last two arguments of the worktree broker of the run of `name` on `box`: `--settings` and
    the srt settings file of `policy`."""
    args = box.broker_args()
    check(
        args is not None and args[-2:] == ["--settings", f"{box.home}/{DIRECTORY}/{policy}.json"],
        f"agentbox {name}: the worktree broker gets --settings <home>/{DIRECTORY}/{policy}.json last: {args}",
    )


RELAY_SOCAT = """\
#!/bin/sh
echo socat-stderr >&2
for a in "$@"; do printf '%s\\0' "$a"; done > "$HOME/socat-args.part"
mv "$HOME/socat-args.part" "$HOME/socat-args"
"""
RELAY_PROGRAM = """\
#!/bin/sh
while ! [ -e "$HOME/socat-args" ]; do sleep 0.05; done
for a in "$@"; do printf '%s\\0' "$a"; done > "$HOME/program-args"
/usr/bin/env > "$HOME/program-env"
"""


def standalone_cases(check: Check, root: pathlib.Path) -> None:
    """sandbox/agentbox opencode puts --standalone after the first argument where it starts with no
    -, a subcommand such as run, a directory or an empty argument, and before the arguments where
    the first starts with - or there is none: OpenCode refuses the flag before a subcommand."""
    for k, (args, want) in enumerate(
        [
            (["run", "--auto", "hi there"], ["run", "--standalone", "--auto", "hi there"]),
            (["mcp", "list"], ["mcp", "--standalone", "list"]),
            (["", "x"], ["", "--standalone", "x"]),
            (["--print-logs", "run", "x"], ["--standalone", "--print-logs", "run", "x"]),
            (["-c"], ["--standalone", "-c"]),
            (["--", "run"], ["--standalone", "--", "run"]),
            ([], ["--standalone"]),
        ]
    ):
        box = Box.fresh(root / str(k), "opencode")
        p = box.run("opencode", *args)
        got = box.argv() or []
        check(
            p.returncode == 0 and got[3:] == [f"{box.home}/path/opencode", *want],
            f"agentbox opencode {args}: the program gets {want}: "
            f"{p.returncode}, {got[3:]}, {p.stderr.strip()!r}",
        )

    box = Box.fresh(root, "custom")
    config_dir = box.home / "Research" / "config [custom]"
    config_dir.mkdir(parents=True)
    alias = box.home / "alias"
    alias.symlink_to(config_dir, target_is_directory=True)
    p = box.run("opencode", cwd=box.home, OPENCODE_CONFIG_DIR="alias")
    check(
        p.returncode == REFUSED and "protected installation" in p.stderr and box.argv() is None,
        "agentbox refuses a custom OpenCode directory with no installed path record",
    )
    record = box.home / DIRECTORY / OPENCODE_DIR_NAME
    record.write_text(f"{box.home.resolve()}\n")
    p = box.run("opencode", cwd=box.home, OPENCODE_CONFIG_DIR="alias")
    check(
        p.returncode == REFUSED and "protected installation" in p.stderr and box.argv() is None,
        "agentbox refuses a custom OpenCode directory different from the installed path",
    )
    record.write_text(f"{config_dir.resolve()}\n")
    p = box.run("opencode", cwd=box.home, OPENCODE_CONFIG_DIR="alias")
    env = box.home / "srt-env"
    check(
        p.returncode == 0
        and env.is_file()
        and f"OPENCODE_CONFIG_DIR={config_dir.resolve()}" in env.read_text().splitlines(),
        "agentbox passes the protected absolute OpenCode directory when launched through a relative alias",
    )


def relay_cases(check: Check, root: pathlib.Path) -> None:
    """sandbox/agentbox where `uname -s` gives Linux: srt gets the settings file of the session,
    `<base>-box.json`, --, /bin/sh -c, the relay, agentbox-relay, the policy name, the program, its
    extra arguments and the caller's. The relay, run as sh runs it with a stub socat (RELAY_SOCAT)
    and a stub program (RELAY_PROGRAM) that waits for socat's arguments: socat listens on
    127.0.0.1:2828 and connects through the port and the token of HTTP_PROXY, its stderr goes to
    relay.log of the run directory, and the program gets each argument as one and the relay's
    environment."""
    box = Box.fresh(root, "linux")
    (box.home / "path" / "uname").write_text("#!/bin/sh\necho Linux\n")
    tail = ["a b", "--", "", "x"]
    p = box.run("omp", *tail)
    got = box.argv() or []
    head = ["--settings", f"{box.base()}-box.json", "--", "/bin/sh", "-c"]
    rest = ["agentbox-relay", "omp", f"{box.home}/path/omp", "--approval-mode", "yolo", *tail]
    check(
        p.returncode == 0 and got[:5] == head and got[6:] == rest,
        f"agentbox omp on Linux: srt gets the settings file of the session and runs /bin/sh -c with the "
        f"relay, agentbox-relay, the policy name, the program and each argument as one: {p.returncode}, "
        f"{got[:5]}, {got[6:]}, {p.stderr.strip()!r}",
    )
    if len(got) <= len(head):
        return
    home = root / "inside"
    run = home / "run"
    (run / "glab").mkdir(parents=True)
    for name, text in [("socat", RELAY_SOCAT), ("program", RELAY_PROGRAM)]:
        (home / "bin" / name).parent.mkdir(exist_ok=True)
        (home / "bin" / name).write_text(text)
        (home / "bin" / name).chmod(0o755)
    env = {
        "HOME": str(home),
        "PATH": f"{home}/bin:/usr/bin:/bin",
        "HTTP_PROXY": "http://srt.c2g%3D:0123abcd@localhost:3128",
        "GLAB_CONFIG_DIR": f"{run}/glab",
        **CALLER,
    }
    q = subprocess.run(
        ["/bin/sh", "-c", got[5], "agentbox-relay", "omp", f"{home}/bin/program", *tail],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=False,
    )
    socat = (home / "socat-args").read_text().split("\0")[:-1] if (home / "socat-args").exists() else None
    check(
        q.returncode == 0
        and socat
        == [
            "TCP-LISTEN:2828,bind=127.0.0.1,fork,reuseaddr",
            "PROXY:localhost:127.0.0.1:2828,proxyport=3128,proxyauth=srt:0123abcd",
        ],
        f"the relay starts socat on 127.0.0.1:2828 through the port and the token of HTTP_PROXY: "
        f"{q.returncode}, {socat}, {q.stderr.strip()!r}",
    )
    args = (home / "program-args").read_text().split("\0")[:-1] if (home / "program-args").exists() else None
    check(args == tail, f"the relay execs the program with each argument as one: {args}")
    log = (run / "relay.log").read_text() if (run / "relay.log").exists() else None
    check(log == "socat-stderr\n", f"socat's stderr goes to relay.log of the run directory: {log!r}")
    lines = (home / "program-env").read_text().splitlines() if (home / "program-env").exists() else []
    seen = {k: v for k, v in (line.split("=", 1) for line in lines) if k not in SHELL_SET}
    check(
        seen == env,
        f"the program gets the relay's environment: {sorted(set(seen.items()) ^ set(env.items()))}",
    )


def key_box(
    root: pathlib.Path, label: str, system: str, files: Mapping[str, bytes | None], lines: str
) -> Box:
    """A fresh `Box` whose uname prints `system`, with each of `files` below keys/ of its home: a
    file of the bytes given, or a directory for None; and the key list of opencode holding
    `lines`, each <home> in them the home directory."""
    box = Box.fresh(root, label)
    (box.home / "path" / "uname").write_text(f"#!/bin/sh\necho {system}\n")
    (box.home / "keys").mkdir()
    for name, data in files.items():
        if data is None:
            (box.home / "keys" / name).mkdir()
        else:
            (box.home / "keys" / name).write_bytes(data)
    (box.home / DIRECTORY / "opencode.keys").write_text(lines.replace("<home>", str(box.home)))
    return box


# The key files of `key_cases` below keys/ of the home directory, None for a directory, and the key
# list that names them: a file with the key and a second line, a missing file, a first line with a
# space, one with a NUL byte, a directory, an empty file, a variable in lower case and a relative
# path. The caller sets KEY_CALLER.
KEY_FILES: dict[str, bytes | None] = {"a": b"k-1\nx\n", "c": b"k 2\n", "d": b"k\x003\n", "e": None, "f": b""}
KEY_LIST = "".join(f"AGENTBOX_KEY_{n.upper()} <home>/keys/{n}\n" for n in "abcdef") + (
    "lower_case /x\nAGENTBOX_KEY_G relative\n"
)
KEY_CALLER = {"AGENTBOX_KEY_B": "caller", "AGENTBOX_KEY_Z": "caller"}


def key_cases(check: Check, root: pathlib.Path) -> None:
    """sandbox/agentbox opencode with the key list KEY_LIST and the key files KEY_FILES, the caller
    setting KEY_CALLER: where `uname -s` gives Linux, the worktree broker's environment too, then
    Darwin, then on Linux with no key list; then `key_edge_cases`."""
    box = key_box(root, "linux", "Linux", KEY_FILES, KEY_LIST)
    p = box.run("opencode", variables=KEY_CALLER)
    seen = box.environment() if box.argv() is not None else {}
    keys = {k: v for k, v in seen.items() if k.startswith("AGENTBOX_KEY_")}
    check(
        p.returncode == 0 and keys == {"AGENTBOX_KEY_A": "k-1", "AGENTBOX_KEY_Z": "caller"},
        f"agentbox opencode on Linux exports the first line of each key file that it takes, unsets a "
        f"refused file's variable, the caller's value too, and keeps another of the caller's: "
        f"{p.returncode}, {keys}",
    )
    stderr = p.stderr.splitlines()
    listed = f"{box.home}/{DIRECTORY}/opencode.keys"
    refusals = [f"{box.home}/keys/{n}" for n in "bcdef"]
    check(
        len(stderr) == len(refusals) + 2
        and all(len([e for e in stderr if f"{path}:" in e]) == 1 for path in refusals)
        and len([e for e in stderr if f"line 7 of {listed}" in e]) == 1
        and len([e for e in stderr if f"line 8 of {listed}" in e]) == 1
        and "k-1" not in p.stderr,
        f"agentbox opencode on Linux writes one line per refused key file that names it, one per refused "
        f"line of the list that names the list and the line's number, and no key: {stderr}",
    )
    argv = box.argv() or []
    check(
        argv != [] and not [a for a in argv if "k-1" in a],
        f"agentbox opencode on Linux passes no key as an argument of srt: {[a for a in argv if 'k-1' in a]}",
    )
    heard = box.broker_env() or {}
    check(
        heard.get("AGENTBOX_KEY_A") == "k-1",
        f"agentbox opencode on Linux exports the keys before it starts the worktree broker: {sorted(heard)}",
    )
    box = key_box(root, "darwin", "Darwin", KEY_FILES, KEY_LIST)
    p = box.run("opencode", variables=KEY_CALLER)
    seen = box.environment() if box.argv() is not None else {}
    keys = {k: v for k, v in seen.items() if k.startswith("AGENTBOX_KEY_")}
    check(
        p.returncode == 0 and keys == KEY_CALLER and p.stderr == "",
        f"agentbox opencode on Darwin reads no key list: the caller's variables pass, and stderr is empty: "
        f"{p.returncode}, {keys}, {p.stderr!r}",
    )
    box = key_box(root, "no-list", "Linux", KEY_FILES, KEY_LIST)
    (box.home / DIRECTORY / "opencode.keys").unlink()
    p = box.run("opencode", variables=KEY_CALLER)
    seen = box.environment() if box.argv() is not None else {}
    keys = {k: v for k, v in seen.items() if k.startswith("AGENTBOX_KEY_")}
    check(
        p.returncode == 0 and keys == KEY_CALLER and p.stderr == "",
        f"agentbox opencode on Linux with no key list exports nothing and writes nothing: "
        f"{p.returncode}, {keys}, {p.stderr!r}",
    )
    key_edge_cases(check, root)


def key_edge_cases(check: Check, root: pathlib.Path) -> None:
    """sandbox/agentbox opencode where `uname -s` gives Linux, with a key list that is a directory;
    with the list of `odd`: a key with a glob character, a control character, a tab, a FIFO, a file
    whose one line has no newline at the end of a list without one, a variable with nothing after
    AGENTBOX_KEY_, one with a lower-case letter after it, and a path with a space that names no
    file; on the home directory `home u`, with a list whose paths hold a space, a tab and a DEL;
    and each frontend on Linux with a key list of each policy name."""
    box = key_box(root, "list-directory", "Linux", KEY_FILES, KEY_LIST)
    (box.home / DIRECTORY / "opencode.keys").unlink()
    (box.home / DIRECTORY / "opencode.keys").mkdir()
    p = box.run("opencode", variables=KEY_CALLER)
    seen = box.environment() if box.argv() is not None else {}
    keys = {k: v for k, v in seen.items() if k.startswith("AGENTBOX_KEY_")}
    check(
        p.returncode == 0
        and keys == KEY_CALLER
        and p.stderr.count("\n") == 1
        and f"{box.home}/{DIRECTORY}/opencode.keys" in p.stderr,
        f"agentbox opencode on Linux with a key list that is a directory exports nothing and writes one "
        f"line that names it: {p.returncode}, {keys}, {p.stderr!r}",
    )
    odd: dict[str, bytes | None] = {"h": b"k*\n", "i": b"k\x01\n", "j": b"\tk\n", "k": b"k-k"}
    lines = (
        "AGENTBOX_KEY_H <home>/keys/h\nAGENTBOX_KEY_I <home>/keys/i\nAGENTBOX_KEY_J <home>/keys/j\n"
        "AGENTBOX_KEY_ /x\nAGENTBOX_KEY_T <home>/keys/h <home>/keys/h\nAGENTBOX_KEY_a <home>/keys/h\n"
        "AGENTBOX_KEY_P <home>/keys/p\nAGENTBOX_KEY_K <home>/keys/k"
    )
    box = key_box(root, "odd", "Linux", odd, lines)
    os.mkfifo(box.home / "keys" / "p")
    (box.home / "k1").write_text("")
    p = box.run("opencode", cwd=box.home)
    seen = box.environment() if box.argv() is not None else {}
    keys = {k: v for k, v in seen.items() if k.startswith("AGENTBOX_KEY_")}
    stderr = p.stderr.splitlines()
    named = [
        f"{box.home}/keys/i:",
        f"{box.home}/keys/j:",
        f"{box.home}/keys/p:",
        "line 4 of ",
        f"{box.home}/keys/h {box.home}/keys/h:",
        "line 6 of ",
    ]
    check(
        p.returncode == 0
        and keys == {"AGENTBOX_KEY_H": "k*", "AGENTBOX_KEY_K": "k-k"}
        and len(stderr) == len(named)
        and all(len([e for e in stderr if words in e]) == 1 for words in named),
        f"agentbox opencode on Linux exports a key with a glob character as it is, and the line of a file "
        f"without a newline from a list without one; it refuses a control character, a tab, a FIFO, "
        f"AGENTBOX_KEY_ alone and a lower-case letter after it, and takes the rest of a line after its "
        f"first space as the path, which names no file here: {p.returncode}, {keys}, {stderr}",
    )
    # A home directory with a space: the path of a list line holds it.
    box = key_box(
        root,
        "home u",
        "Linux",
        {},
        "AGENTBOX_KEY_A <home>/k/a\nAGENTBOX_KEY_B <home>/k/a\tx\nAGENTBOX_KEY_C <home>/k/a\x7f\n",
    )
    (box.home / "k").mkdir()
    (box.home / "k" / "a").write_text("k-1\n")
    p = box.run("opencode")
    seen = box.environment() if box.argv() is not None else {}
    keys = {k: v for k, v in seen.items() if k.startswith("AGENTBOX_KEY_")}
    stderr = p.stderr.splitlines()
    refused_lines = (2, 3)
    check(
        p.returncode == 0
        and keys == {"AGENTBOX_KEY_A": "k-1"}
        and len(stderr) == len(refused_lines)
        and all(len([e for e in stderr if f"line {n} of " in e]) == 1 for n in refused_lines)
        and "k-1" not in p.stderr,
        f"agentbox opencode on Linux with the home directory {box.home} exports the key of a path with a "
        f"space, and refuses a path with a tab or a DEL, each with a line that names the list's line: "
        f"{p.returncode}, {keys}, {stderr}",
    )
    policies = {"claude": "claude", "opencode": "opencode", "omp": "omp", "agy": "antigravity"}
    for name, policy in policies.items():
        box = key_box(
            root / "each", name, "Linux", {f"{q}-key": f"k-{q}\n".encode() for q in policies.values()}, ""
        )
        for other in policies.values():
            path = box.home / "keys" / f"{other}-key"
            (box.home / DIRECTORY / f"{other}.keys").write_text(f"AGENTBOX_KEY_{other.upper()} {path}\n")
        p = box.run(name)
        seen = box.environment() if box.argv() is not None else {}
        keys = {k: v for k, v in seen.items() if k.startswith("AGENTBOX_KEY_")}
        check(
            p.returncode == 0 and keys == {f"AGENTBOX_KEY_{policy.upper()}": f"k-{policy}"},
            f"agentbox {name} on Linux exports the keys of the list {policy}.keys alone: "
            f"{p.returncode}, {keys}",
        )


def agentbox_cases(check: Check, root: pathlib.Path) -> None:
    """sandbox/agentbox, run as a program on a fresh `Box` below `root` per case: its mode; for each
    frontend, the arguments that srt sees, the settings file of the session first and the caller's
    `a b`, `--`, the empty string, `--model` and `x` each as one argument, the settings file that
    the worktree broker gets (`broker_settings_case`), and the environment, the caller's with
    AGENTBOX=1, the three cache variables of CACHES, the variables of the forges (`Box.forge`) and
    those of the worktree broker (`Box.broker`) added; `resolution_cases`; `cache_cases`;
    `forge_cases`; `relay_cases`; `broker_cases`; srt's exit status; each refusal, which exits 2,
    starts no srt, makes nothing in TMPDIR and prints one line on stderr that names its cause; and
    the usage."""
    script = REPO / "sandbox" / "agentbox"
    mode = stat.S_IMODE(script.stat().st_mode) if script.is_file() else None
    # Git stores only the execute bit, so the checkout's write bits follow its umask; the install
    # sets LAUNCHER_MODE on the copy it writes.
    executable = stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
    check(
        mode is not None and mode & executable == executable and not mode & stat.S_IWOTH,
        f"sandbox/agentbox is a file executable by all and writable by no other: "
        f"{'no file' if mode is None else f'{mode:o}'}",
    )
    if mode is None:
        return
    tail = ["a b", "--", "", "--model", "x"]
    settings = root / "lines"
    for name, policy, extra in [
        ("claude", "claude", ["--settings", "<home>/.config/research-harness/sandbox/claude-inner-off.json"]),
        ("opencode", "opencode", ["--standalone"]),
        ("omp", "omp", ["--approval-mode", "yolo"]),
        ("agy", "antigravity", []),
    ]:
        box = Box.fresh(settings, name)
        p = box.run(name, *tail)
        # opencode's flag follows the first argument, which here starts with no -
        lead = tail[:1] if name == "opencode" else []
        want = [
            "--settings",
            f"{box.base()}-box.json",
            "--",
            f"{box.home}/path/{name}",
            *lead,
            *(e.replace("<home>", str(box.home)) for e in extra),
            *tail[len(lead) :],
        ]
        got = box.argv()
        check(
            p.returncode == 0 and got == want and p.stderr == "",
            f"agentbox {name}: srt gets the settings file of the session, --, the program, "
            f"{extra or 'nothing'} and each argument as one: {p.returncode}, {got}, {p.stderr.strip()!r}",
        )
        parent = (box.home / "srt-parent").read_text().strip() if got is not None else None
        check(
            parent == str(os.getpid()),
            f"agentbox {name} execs srt, whose parent is then the caller: {parent}, caller {os.getpid()}",
        )
        broker_settings_case(check, box, name, policy)
        seen = box.environment() if got is not None else {}
        caches = box.caches()
        check(
            caches
            and box.broker()
            and seen == {**box.env(), "AGENTBOX": "1", **caches, **box.forge(), **box.broker()}
            and box.configs_empty(),
            f"agentbox {name}: the environment is the caller's with AGENTBOX=1, npm_config_cache, "
            f"UV_CACHE_DIR and TEXMFVAR each naming its subdirectory of one new directory below TMPDIR, "
            f"GIT_TERMINAL_PROMPT=0, the store's GITLAB_HOST and GITLAB_TOKEN, GLAB_CONFIG_DIR and "
            f"GH_CONFIG_DIR its empty subdirectories glab and gh, and the broker's AGENTBOX_BROKER, "
            f"AGENTBOX_BROKER_TOKEN and AGENTBOX_SETTINGS: "
            f"{box.made()}, { {k: v for k, v in seen.items() if box.env().get(k) != v} }",
        )
        headers = git_headers(box.home)[0]
        heard = box.broker_env()
        check(
            heard == {k: headers.get(k) for k in BROKER_FORGE} and len(headers) == 2 * 3 + len(BROKER_FORGE),
            f"agentbox {name}: the worktree broker starts with the store's GIT_CONFIG_COUNT=3 and "
            f"AGENTBOX_GITHUB_TOKENS in its environment: {heard}",
        )

    resolution_cases(check, root / "resolution")
    cache_cases(check, root / "caches")
    forge_cases(check, root / "forge")
    relay_cases(check, root / "relay")
    key_cases(check, root / "keys")
    standalone_cases(check, root / "standalone")
    broker_cases(check, root / "broker")

    box = Box.fresh(root, "status")
    p = box.run("opencode", STUB_STATUS=str(STUB_EXIT))
    check(p.returncode == STUB_EXIT, f"agentbox exits with srt's status {STUB_EXIT}: {p.returncode}")

    for label, change, args, extra, words in agentbox_refusals():
        box = Box.fresh(root / "refused", label.replace(" ", "-").replace("/", "-"))
        change(box.home)
        p = box.run(*args, variables={k: v.replace("<home>", str(box.home)) for k, v in extra.items()})
        check(
            p.returncode == REFUSED
            and box.argv() is None
            and p.stdout == ""
            and p.stderr.count("\n") == 1
            and p.stderr.endswith("\n")
            and all(w.replace("<home>", str(box.home)) in p.stderr for w in words)
            and not box.made(),
            f"agentbox with {label} exits 2, starts no srt, makes nothing in TMPDIR and prints one line "
            f"that names {words}: {p.returncode}, {box.argv()}, {box.made()}, {p.stderr!r}",
        )

    for label, override, args in [
        ("opencode and no override", False, ["opencode"]),
        ("opencode --settings x", True, ["opencode", "--settings", "x"]),
        ("claude --settingsx", True, ["claude", "--settingsx"]),
        ("claude --help", True, ["claude", "--help"]),
    ]:
        box = Box.fresh(root / "passed", label.replace(" ", "-"))
        if not override:
            (box.home / DIRECTORY / "claude-inner-off.json").unlink()
        p = box.run(*args)
        got = box.argv()
        check(
            p.returncode == 0 and got is not None and got[len(got) - len(args) + 1 :] == args[1:],
            f"agentbox with {label} starts srt with the arguments: {p.returncode}, {got}, {p.stderr!r}",
        )

    for flag in ("-h", "--help"):
        box = Box.fresh(root / "usage", flag)
        p = box.run(flag)
        check(
            p.returncode == 0
            and p.stdout.startswith("usage: agentbox <frontend>")
            and p.stderr == ""
            and box.argv() is None,
            f"agentbox {flag} prints the usage to stdout and exits 0: {p.returncode}, {p.stdout[:60]!r}",
        )


def shell_finds(name: str, env: dict[str, str], cwd: pathlib.Path) -> str:
    """What `command -v <name>` prints in /bin/sh with the environment `env`, in `cwd`."""
    return subprocess.run(
        ["/bin/sh", "-c", f"command -v {name}"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        env=env,
        cwd=cwd,
        timeout=60,
        check=False,
    ).stdout.strip()


def resolution_cases(check: Check, root: pathlib.Path) -> None:
    """The program that sandbox/agentbox gives srt: for each frontend, the first on the caller's
    PATH without the cmux-cli-shims entries, with the caller's PATH passed on; an entry whose name
    only ends in cmux-cli-shims stays; a program in the working directory that is not on the PATH
    is not found; a relative PATH entry and an exported bash function, each checked against what
    this machine's /bin/sh makes of it."""
    for name in ("claude", "opencode", "omp", "agy"):
        box = Box.fresh(root / "cmux", name)
        shims = box.home / "x" / "cmux-cli-shims"
        stub(shims / "A" / name)
        stub(shims / name)
        # A stub uname that prints Darwin ahead of /usr/bin, as path/ holds one, so that srt runs
        # the program itself on every system.
        system = box.home / "system"
        system.mkdir()
        (system / "uname").write_text("#!/bin/sh\necho Darwin\n")
        (system / "uname").chmod(0o755)
        path = f"{shims}/A:{shims}:{system}:/usr/bin:/bin:{box.home}/path"
        p = box.run(name, PATH=path)
        got = box.argv()
        seen = box.environment() if got is not None else {}
        check(
            p.returncode == 0
            and got is not None
            and got[3] == f"{box.home}/path/{name}"
            and seen.get("PATH") == path,
            f"agentbox {name} with x/cmux-cli-shims/A/{name} and x/cmux-cli-shims/{name} first on the PATH "
            f"and path/ last: srt gets path/{name}, and the program the caller's PATH: {p.returncode}, "
            f"{got[3] if got else None}, {seen.get('PATH')!r}, {p.stderr!r}",
        )

    box = Box.fresh(root, "near-names")
    near = [box.home / "x" / "not-cmux-cli-shims", box.home / "x" / "not-cmux-cli-shims" / "A"]
    for entry in near:
        stub(entry / "omp")
    for entry in near:
        p = box.run("omp", PATH=f"{entry}:{box.home}/path:/usr/bin:/bin")
        got = box.argv()
        check(
            p.returncode == 0 and got is not None and got[3] == f"{entry}/omp",
            f"agentbox omp with {entry.relative_to(box.home)}/omp first on the PATH, an entry that only "
            f"ends in a name like cmux-cli-shims: srt gets it: {p.returncode}, {got[3] if got else None}",
        )

    box = Box.fresh(root, "working-directory")
    stub(box.home / "claude")
    p = box.run("claude", cwd=box.home)
    got = box.argv()
    check(
        p.returncode == 0 and got is not None and got[3] == f"{box.home}/path/claude",
        f"agentbox claude in a directory that holds a program claude, which is not on the PATH: srt gets "
        f"path/claude: {p.returncode}, {got[3] if got else None}, {p.stderr!r}",
    )

    box = Box.fresh(root, "relative")
    stub(box.home / "rel" / "omp")
    path = f"rel:{box.home}/path:/usr/bin:/bin"
    found = shell_finds("omp", {"PATH": path}, box.home)
    p = box.run("omp", cwd=box.home, PATH=path)
    got = box.argv()
    if found.startswith("/"):
        check(
            p.returncode == 0
            and got is not None
            and pathlib.Path(got[3]).resolve() == (box.home / "rel" / "omp").resolve(),
            f"agentbox omp with rel/omp on the PATH, where /bin/sh gives the absolute path {found}: "
            f"srt gets it: {p.returncode}, {got[3] if got else None}, {p.stderr!r}",
        )
    else:
        check(
            p.returncode == REFUSED
            and got is None
            and p.stderr.count("\n") == 1
            and "omp" in p.stderr
            and "rel/omp" in p.stderr
            and not box.made(),
            f"agentbox omp with rel/omp on the PATH, where /bin/sh gives the relative {found!r}: exits 2, "
            f"starts no srt and names omp and rel/omp: {p.returncode}, {got}, {p.stderr!r}",
        )

    box = Box.fresh(root, "function")
    function = {"BASH_FUNC_claude%%": "() { :; }"}
    found = shell_finds("claude", {"PATH": box.env()["PATH"], **function}, box.home)
    p = box.run("claude", variables=function)
    got = box.argv()
    if found == "claude":
        check(
            p.returncode == REFUSED
            and got is None
            and p.stderr.count("\n") == 1
            and "claude" in p.stderr
            and not box.made(),
            f"agentbox claude with an exported function BASH_FUNC_claude%%, which /bin/sh imports: exits 2 "
            f"and starts no srt: {p.returncode}, {got}, {p.stderr!r}",
        )
    else:
        check(
            p.returncode == 0 and got is not None and got[3] == f"{box.home}/path/claude",
            f"agentbox claude with an exported function BASH_FUNC_claude%%, which /bin/sh does not import "
            f"({found!r}): srt gets path/claude: {p.returncode}, {got[3] if got else None}, {p.stderr!r}",
        )


# The link set of sandbox/claudex, in the order in which it checks and makes the links.
CLAUDEX_LINKS = (
    "agents",
    "commands",
    "hooks",
    "instructions",
    "rules",
    "skills",
    "CLAUDE.md",
    "RTK.md",
    "statusline-command.sh",
    "projects",
)
# The script of the cases' claude: it writes its arguments, each ended by a NUL, to claude-args and
# its environment to claude-env, in the home directory that holds it at path/claude, then exits
# with $STUB_STATUS.
STUB_CLAUDE = """\
#!/bin/sh
home=${0%/path/claude}
for a in "$@"; do printf '%s\\0' "$a"; done > "$home/claude-args"
/usr/bin/env > "$home/claude-env"
exit "${STUB_STATUS:-0}"
"""
# The variables of the caller in each case of sandbox/claudex: CALLER and the names of the script's
# own variables.
CLAUDEX_CALLER = {**CALLER, "link": "caller", "target": "caller", "arg": "caller"}


@dataclass(frozen=True)
class Claudex:
    """A scratch home for sandbox/claudex: ~/.claude with each name of `names`, a file where the
    name holds a `.` and a directory otherwise, ~/.config/claudex with an empty settings.json, and
    the stub claude (STUB_CLAUDE) in path/. No srt."""

    home: pathlib.Path

    @classmethod
    def fresh(cls, root: pathlib.Path, label: str, names: Sequence[str] = CLAUDEX_LINKS) -> Claudex:
        home = root / label
        (home / ".claude").mkdir(parents=True)
        for name in names:
            if "." in name:
                (home / ".claude" / name).write_text("x\n")
            else:
                (home / ".claude" / name).mkdir()
        (home / CLAUDEX_DIR).mkdir(parents=True)
        (home / CLAUDEX_DIR / "settings.json").write_text("{}\n")
        (home / "path").mkdir()
        (home / "path" / "claude").write_text(STUB_CLAUDE)
        (home / "path" / "claude").chmod(0o755)
        return cls(home)

    def env(self, **extra: str) -> dict[str, str]:
        """The environment of a run: HOME, a PATH with path/ first, CLAUDEX_CALLER and `extra`."""
        return {"HOME": str(self.home), "PATH": f"{self.home}/path:/usr/bin:/bin", **CLAUDEX_CALLER, **extra}

    def run(self, *args: str, variables: Mapping[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        """sandbox/claudex with `args`, in the environment `env` with `variables`."""
        return subprocess.run(
            [str(CLAUDEX), *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=self.env(**(variables or {})),
            timeout=60,
            check=False,
        )

    def argv(self) -> list[str] | None:
        """The arguments that the stub claude saw, or None where it did not run."""
        path = self.home / "claude-args"
        return path.read_text().split("\0")[:-1] if path.exists() else None

    def environment(self) -> dict[str, str]:
        """The environment that the stub claude saw, without SHELL_SET."""
        pairs = [line.split("=", 1) for line in (self.home / "claude-env").read_text().splitlines()]
        return {k: v for k, v in pairs if k not in SHELL_SET}

    def state(self) -> dict[str, str]:
        """Each entry of ~/.config/claudex: `link <target>`, `dir` or `file`."""
        directory = self.home / CLAUDEX_DIR
        entries: list[pathlib.Path] = list(directory.iterdir()) if directory.is_dir() else []
        return {
            p.name: f"link {p.readlink()}" if p.is_symlink() else "dir" if p.is_dir() else "file"
            for p in entries
        }

    def layer(self) -> list[str]:
        """Every path below ~/.claude, relative to it, sorted."""
        return sorted(
            p.relative_to(self.home / ".claude").as_posix() for p in (self.home / ".claude").rglob("*")
        )

    def linked(self, names: Sequence[str] = CLAUDEX_LINKS) -> dict[str, str]:
        """The state of ~/.config/claudex with settings.json and each name of `names` a link to
        $HOME/.claude/<name>."""
        return {"settings.json": "file", **{n: f"link {self.home}/.claude/{n}" for n in names}}


def claudex_refusals() -> list[
    tuple[str, Callable[[pathlib.Path], None], list[str], dict[str, str], list[str]]
]:
    """Each refusal of sandbox/claudex: (label, change of the home, arguments, variables, words that
    its line names). `<home>` in a variable or a word is the scratch home."""
    claudex = CLAUDEX_DIR

    def nothing(home: pathlib.Path) -> None:
        del home

    def unlink(rel: str) -> Callable[[pathlib.Path], None]:
        return lambda home: (home / rel).unlink()

    def settings_dir(home: pathlib.Path) -> None:
        (home / claudex / "settings.json").unlink()
        (home / claudex / "settings.json").mkdir()

    def shims_only(home: pathlib.Path) -> None:
        (home / "path" / "claude").unlink()
        stub(home / "x" / "cmux-cli-shims" / "claude")

    def agents_file(home: pathlib.Path) -> None:
        (home / claudex / "agents").write_text("x\n")

    def projects_file(home: pathlib.Path) -> None:
        (home / claudex / "projects").write_text("x\n")

    def agents_dir(home: pathlib.Path) -> None:
        (home / claudex / "agents").mkdir()

    def skills_other(home: pathlib.Path) -> None:
        (home / "other").mkdir()
        (home / claudex / "skills").symlink_to(home / "other")

    def relative(home: pathlib.Path) -> None:
        (home / claudex / "CLAUDE.md").symlink_to("../../.claude/CLAUDE.md")

    def target_missing(name: str) -> Callable[[pathlib.Path], None]:
        return lambda home: (home / ".claude" / name).rmdir()

    return [
        ("AGENTBOX=1", nothing, [], {"AGENTBOX": "1"}, ["AGENTBOX"]),
        ("an empty AGENTBOX", nothing, [], {"AGENTBOX": ""}, ["AGENTBOX"]),
        (
            "no settings file",
            unlink(f"{claudex}/settings.json"),
            [],
            {},
            ["<home>/.config/claudex/settings.json", "harness install --apply"],
        ),
        ("a directory at settings.json", settings_dir, [], {}, ["<home>/.config/claudex/settings.json"]),
        ("no claude on the PATH", unlink("path/claude"), [], {}, ["claude", "cmux-cli-shims"]),
        (
            "claude only in cmux-cli-shims",
            shims_only,
            [],
            {"PATH": "<home>/x/cmux-cli-shims:<home>/path:/usr/bin:/bin"},
            ["claude", "cmux-cli-shims"],
        ),
        ("--settings x.json", nothing, ["--settings", "x.json"], {}, ["--settings"]),
        ("--settings=x.json", nothing, ["--settings=x.json"], {}, ["--settings"]),
        ("a later --settings", nothing, ["a", "--", "--settings", "x.json"], {}, ["--settings"]),
        ("agents a regular file", agents_file, [], {}, ["<home>/.config/claudex/agents", "is not a link"]),
        ("agents a directory", agents_dir, [], {}, ["<home>/.config/claudex/agents", "is not a link"]),
        (
            "projects a regular file",
            projects_file,
            [],
            {},
            ["<home>/.config/claudex/projects", "is not a link"],
        ),
        (
            "skills a link to another directory",
            skills_other,
            [],
            {},
            ["<home>/.config/claudex/skills", "<home>/other", "<home>/.claude/skills"],
        ),
        (
            "CLAUDE.md a relative link to its target",
            relative,
            [],
            {},
            ["<home>/.config/claudex/CLAUDE.md", "<home>/.claude/CLAUDE.md"],
        ),
        ("~/.claude/rules missing", target_missing("rules"), [], {}, ["<home>/.claude/rules"]),
        (
            "~/.claude/projects missing",
            target_missing("projects"),
            [],
            {},
            ["<home>/.claude/projects", "mkdir"],
        ),
    ]


def layer_names(root: pathlib.Path) -> set[str]:
    """The top-level names below ~/.claude of the files that the Claude Code layer plans from this
    repository's sources, with an empty scratch tree as the tree instructions; the layer plans the
    settings and the stamp apart from these files."""
    tree = root / "tree"
    tree.mkdir(parents=True)
    claude: Any = frontends.adapter("claude")
    profile = replace(profile_module.load(profile_module.DUMMY), tree_agents=str(tree.resolve()))
    planned = cast("list[tuple[str, bytes, int]]", claude.claude_plan(profile))
    return {dst.split("/")[0] for dst, _, _ in planned}


def claudex_cases(check: Check, root: pathlib.Path) -> None:
    """sandbox/claudex, run as a program on a fresh `Claudex` below `root` per case: its mode; with
    an empty claudex directory and with every link in place, the stub claude gets the caller's
    arguments, each as one, and the caller's environment with CLAUDE_CONFIG_DIR the claudex
    directory, each name of the link set is a link to $HOME/.claude/<name>, and ~/.claude is as it
    was; `claudex_program_cases`; the stub's exit status; and `claudex_refusal_cases`."""
    mode = stat.S_IMODE(CLAUDEX.stat().st_mode) if CLAUDEX.is_file() else None
    executable = stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
    check(
        mode is not None and mode & executable == executable and not mode & stat.S_IWOTH,
        f"sandbox/claudex is a file executable by all and writable by no other: "
        f"{'no file' if mode is None else f'{mode:o}'}",
    )
    if mode is None:
        return
    tail = ["a b", "--", "", "--model", "x"]
    # The first case's caller has no CLAUDE_CONFIG_DIR, the second's another one, which the script
    # replaces.
    for label, caller in [
        ("an empty claudex directory", {}),
        ("every link in place", {"CLAUDE_CONFIG_DIR": "/caller"}),
    ]:
        box = Claudex.fresh(root / "started", label.replace(" ", "-"))
        if caller:
            for name in CLAUDEX_LINKS:
                (box.home / CLAUDEX_DIR / name).symlink_to(box.home / ".claude" / name)
        p = box.run(*tail, variables=caller)
        got = box.argv()
        seen = box.environment() if got is not None else {}
        check(
            p.returncode == 0
            and got == tail
            and p.stderr == ""
            and seen == {**box.env(**caller), "CLAUDE_CONFIG_DIR": f"{box.home}/.config/claudex"},
            f"claudex with {label} and {caller or 'no CLAUDE_CONFIG_DIR'}: claude gets each argument as one "
            f"and the caller's environment with CLAUDE_CONFIG_DIR the claudex directory: {p.returncode}, "
            f"{got}, {p.stderr!r}, { {k: v for k, v in seen.items() if box.env(**caller).get(k) != v} }",
        )
        check(
            box.state() == box.linked() and box.layer() == sorted(CLAUDEX_LINKS),
            f"claudex with {label}: each name of the link set is a link to $HOME/.claude/<name>, and "
            f"~/.claude is as it was: {box.state()}, {box.layer()}",
        )

    claudex_program_cases(check, root / "program")

    box = Claudex.fresh(root, "status")
    p = box.run(variables={"STUB_STATUS": str(STUB_EXIT)})
    check(p.returncode == STUB_EXIT, f"claudex exits with claude's status {STUB_EXIT}: {p.returncode}")
    claudex_refusal_cases(check, root / "refused")


def claudex_program_cases(check: Check, root: pathlib.Path) -> None:
    """The program that sandbox/claudex starts, and its last refusal: a cmux shim first on the
    PATH, which does not start; an exported bash function, checked against what this machine's
    /bin/sh makes of it; a claudex directory that it cannot write, which exits 2 with no link."""
    shims = ["x/cmux-cli-shims/A", "x/cmux-cli-shims"]
    for entry in shims:
        box = Claudex.fresh(root / "cmux", entry.replace("/", "-"))
        stub(box.home / entry / "claude")
        path = f"{box.home}/{entry}:{box.home}/path:/usr/bin:/bin"
        p = box.run(variables={"PATH": path})
        got = box.argv()
        check(
            p.returncode == 0
            and got == []
            and (box.environment() if got is not None else {}).get("PATH") == path,
            f"claudex with {entry}/claude first on the PATH starts path/claude with the caller's PATH: "
            f"{p.returncode}, {got}, {p.stderr!r}",
        )

    box = Claudex.fresh(root, "function")
    function = {"BASH_FUNC_claude%%": "() { :; }"}
    found = shell_finds("claude", {"PATH": box.env()["PATH"], **function}, box.home)
    before = box.state()
    p = box.run(variables=function)
    if found == "claude":
        check(
            p.returncode == REFUSED
            and box.argv() is None
            and p.stderr.count("\n") == 1
            and "claude" in p.stderr
            and box.state() == before,
            f"claudex with an exported function BASH_FUNC_claude%%, which /bin/sh imports: exits 2, starts "
            f"no claude and makes no link: {p.returncode}, {box.argv()}, {p.stderr!r}",
        )
    else:
        check(
            p.returncode == 0 and box.argv() == [],
            f"claudex with an exported function BASH_FUNC_claude%%, which /bin/sh does not import "
            f"({found!r}): path/claude starts: {p.returncode}, {box.argv()}, {p.stderr!r}",
        )

    box = Claudex.fresh(root, "read-only")
    (box.home / CLAUDEX_DIR).chmod(0o555)
    try:
        p = box.run()
    finally:
        (box.home / CLAUDEX_DIR).chmod(0o755)
    check(
        p.returncode == REFUSED
        and box.argv() is None
        and p.stderr.count("\n") == 1
        and f"{box.home}/.config/claudex/agents" in p.stderr
        and box.state() == {"settings.json": "file"},
        f"claudex with a claudex directory that it cannot write exits 2, starts no claude and names the "
        f"first link: {p.returncode}, {box.argv()}, {p.stderr!r}, {box.state()}",
    )


def claudex_refusal_cases(check: Check, root: pathlib.Path) -> None:
    """Each refusal of `claudex_refusals`, which exits 2, starts no claude, prints one line on
    stderr that names its cause and leaves the claudex directory as it was; arguments near
    --settings pass; and the links made on a home whose ~/.claude holds the layer's top-level
    names, `projects` and another name are those names and `projects`."""
    for label, change, args, extra, words in claudex_refusals():
        box = Claudex.fresh(root, re.sub(r"[^A-Za-z0-9.=-]", "-", label))
        change(box.home)
        before = box.state()
        p = box.run(*args, variables={k: v.replace("<home>", str(box.home)) for k, v in extra.items()})
        check(
            p.returncode == REFUSED
            and box.argv() is None
            and p.stdout == ""
            and p.stderr.count("\n") == 1
            and p.stderr.endswith("\n")
            and all(w.replace("<home>", str(box.home)) in p.stderr for w in words)
            and box.state() == before,
            f"claudex with {label} exits 2, starts no claude, leaves the claudex directory as it was and "
            f"prints one line that names {words}: {p.returncode}, {box.argv()}, {p.stderr!r}, "
            f"{before} -> {box.state()}",
        )

    for args in (["--settingsx"], ["--help"], ["-p", "--setting"]):
        box = Claudex.fresh(root / "passed", "-".join(args).strip("-"))
        p = box.run(*args)
        check(
            p.returncode == 0 and box.argv() == args,
            f"claudex {args} starts claude with the arguments: {p.returncode}, {box.argv()}, {p.stderr!r}",
        )

    names = layer_names(root / "layer-tree")
    box = Claudex.fresh(root, "layer", names=sorted({*names, "projects", "decoy"}))
    p = box.run()
    made = {name for name, kind in box.state().items() if kind.startswith("link ")}
    check(
        p.returncode == 0 and made == {*names, "projects"} and box.state() == box.linked(sorted(made)),
        f"claudex links exactly the top-level names that the Claude Code layer installs, {sorted(names)}, "
        f"and projects: {p.returncode}, {sorted(made)}, {p.stderr!r}",
    )


def plan_claudex_cases(check: Check, root: pathlib.Path) -> None:
    """`plan_files` plans sandbox/claudex at ~/.local/bin/claudex, mode 755, once, right after the
    launcher, with claude chosen, on Linux and on macOS; with opencode alone it plans no claudex."""
    profile = profile_module.load(profile_module.DUMMY)
    home = pathlib.Path("/h")
    root.mkdir()
    overlay = root / "network.toml"
    claudex = (
        home / CLAUDEX_PATH,
        CLAUDEX.read_bytes() if CLAUDEX.is_file() else None,
        0o755,
        "~/.local/bin/claudex",
    )
    for platform in ("linux", "darwin"):
        with mock.patch("sys.platform", platform):
            for chosen in (("claude",), ("claude", "opencode")):
                planned = plan_files(profile, overlay, chosen, home, None)
                at = [i for i, f in enumerate(planned) if f[0].name == "claudex"]
                check(
                    len(at) == 1
                    and planned[at[0]] == claudex
                    and planned[at[0] - 1][0] == home / LAUNCHER_PATH,
                    f"on {platform}, with {chosen} chosen, plan_files plans sandbox/claudex at "
                    f"~/.local/bin/claudex, mode 755, once, after the launcher: "
                    f"{[(str(d), m) for d, _, m, _ in planned]}",
                )
            planned = plan_files(profile, overlay, ("opencode",), home, None)
            check(
                not [d for d, _, _, _ in planned if d.name == "claudex"],
                f"on {platform}, with opencode alone, plan_files plans no claudex: "
                f"{[str(d) for d, _, _, _ in planned]}",
            )


def forge_cases(check: Check, root: pathlib.Path) -> None:
    """The variables of the forges in a run: for each frontend, the store's GitLab host and token,
    and a new GLAB_CONFIG_DIR and GH_CONFIG_DIR, in place of the caller's GITLAB_TOKEN,
    GLAB_CONFIG_DIR and GH_CONFIG_DIR, and without the caller's GITLAB_ACCESS_TOKEN and
    OAUTH_TOKEN. With two GitLab directories, a GitLab directory with two store files, only a
    `github.com` directory, a GitLab directory with no store file, a store file whose line holds no
    token, names another host, holds a % in its token or ends in CR LF, a store file that cannot be
    read where the user is not root, or no store, neither GitLab variable, the caller's
    GITLAB_TOKEN removed and one line on stderr that names the store, beside one that names each
    store file that git gets no header from. Each run's environment holds the git header entries
    and AGENTBOX_GITHUB_TOKENS of `git_headers`; then `forge_header_cases`."""
    caller = {"GLAB_CONFIG_DIR": "/caller/glab", "GITLAB_TOKEN": "caller", "OAUTH_TOKEN": "caller"}
    caller |= {"GITLAB_ACCESS_TOKEN": "caller", "GH_CONFIG_DIR": "/caller/gh"}
    for name in ("claude", "opencode", "omp", "agy"):
        box = Box.fresh(root / "caller", name)
        p = box.run(name, variables=caller)
        seen = box.environment() if box.argv() is not None else {}
        kept = {k: v for k, v in box.env(**caller).items() if k not in GITLAB_REMOVED}
        want = {**kept, "AGENTBOX": "1", **box.caches(), **box.forge(), **box.broker()}
        check(
            p.returncode == 0 and p.stderr == "" and box.forge() and seen == want and box.configs_empty(),
            f"agentbox {name} with the caller's GLAB_CONFIG_DIR, GH_CONFIG_DIR, GITLAB_TOKEN, "
            f"GITLAB_ACCESS_TOKEN and OAUTH_TOKEN: the store's host and token, a new empty "
            f"GLAB_CONFIG_DIR and GH_CONFIG_DIR, and neither of the other two: {p.returncode}, "
            f"{p.stderr!r}, {[seen.get(k) for k in ('GLAB_CONFIG_DIR', 'GH_CONFIG_DIR', 'GITLAB_HOST')]}, "
            f"{[seen.get(k) for k in GITLAB_REMOVED]}",
        )

    store = FORGE_STORE

    def second_host(h: pathlib.Path) -> None:
        (h / store / "gitlab.example.com").mkdir()
        fsutil.write_private(
            h / store / "gitlab.example.com" / "group-b.store", b"https://oauth2:x@gitlab.example.com\n"
        )

    def second_file(h: pathlib.Path) -> None:
        fsutil.write_private(
            h / store / BOX_GITLAB / "group-b.store", b"https://oauth2:x@gitlab.example.org\n"
        )

    def github_only(h: pathlib.Path) -> None:
        shutil.rmtree(h / store / BOX_GITLAB)

    def no_file(h: pathlib.Path) -> None:
        (h / store / BOX_GITLAB / "group-a.store").unlink()

    def no_token(h: pathlib.Path) -> None:
        fsutil.write_private(h / store / BOX_GITLAB / "group-a.store", b"https://gitlab.example.org\n")

    def no_store(h: pathlib.Path) -> None:
        shutil.rmtree(h / store)

    def line(text: str) -> Callable[[pathlib.Path], None]:
        def change(h: pathlib.Path) -> None:
            fsutil.write_private(h / store / BOX_GITLAB / "group-a.store", text.encode())

        return change

    def unreadable(h: pathlib.Path) -> None:
        (h / store / BOX_GITLAB / "group-a.store").chmod(0)

    changes: list[tuple[str, Callable[[pathlib.Path], None]]] = [
        ("two GitLab directories", second_host),
        ("a GitLab directory with two store files", second_file),
        ("only a github.com directory", github_only),
        ("a GitLab directory with no store file", no_file),
        ("a GitLab store file whose line holds no token", no_token),
        ("no token store", no_store),
        (
            "a GitLab store file whose line names another host",
            line(f"https://oauth2:{BOX_TOKEN}@gitlab.x.org\n"),
        ),
        ("a GitLab store file whose token holds a %", line(f"https://oauth2:{BOX_TOKEN}%41@{BOX_GITLAB}\n")),
        ("a GitLab store file whose line has no user", line(f"https://:{BOX_TOKEN}@{BOX_GITLAB}\n")),
        (
            "a GitLab store file whose token holds a tab",
            line(f"https://oauth2:{BOX_TOKEN}\tx@{BOX_GITLAB}\n"),
        ),
        (
            "a GitLab store file whose line ends in CR LF",
            line(f"https://oauth2:{BOX_TOKEN}@{BOX_GITLAB}\r\n"),
        ),
    ]
    # Root reads a file of mode 000.
    if os.geteuid() != 0:
        changes.append(("a GitLab store file that cannot be read", unreadable))
    for label, change in changes:
        box = Box.fresh(root / "none", label.replace(" ", "-").replace(".", "-"))
        change(box.home)
        p = box.run("omp", variables={"GITLAB_TOKEN": "caller"})
        seen = box.environment() if box.argv() is not None else {}
        forge = {k: v for k, v in box.forge().items() if k not in ("GITLAB_HOST", "GITLAB_TOKEN")}
        want = {**box.env(), "AGENTBOX": "1", **box.caches(), **forge, **box.broker()}
        skipped = git_headers(box.home)[1]
        check(
            p.returncode == 0
            and forge
            and seen == want
            and p.stderr.count("\n") == 1 + len(skipped)
            and p.stderr.endswith("\n")
            and str(box.home / store) in p.stderr
            and all(str(s) in p.stderr for s in skipped),
            f"agentbox omp with {label}: no GITLAB_HOST, no GITLAB_TOKEN, one line on stderr that names "
            f"the store, and one that names each file that git gets no header from, {skipped}: "
            f"{p.returncode}, {p.stderr!r}, "
            f"{ {k: seen.get(k) for k in ('GITLAB_HOST', 'GITLAB_TOKEN', 'GLAB_CONFIG_DIR')} }",
        )
    forge_header_cases(check, root / "headers")


def header_cases(check: Check, root: pathlib.Path) -> None:
    """The git header entries of a run of omp on the store of `Box`, in place of the caller's
    GIT_CONFIG_COUNT, AGENTBOX_GITHUB_TOKENS and GITLAB_TOKEN: BOX_OWNER's file, then github.com's
    default.store, then BOX_GITLAB's group-a.store, each value the base64 of its <user>:<token>;
    GIT_CONFIG_COUNT=3, AGENTBOX_GITHUB_TOKENS the two github.com files' and the GitLab variables as
    the store's; and the worktree broker starts with the same GIT_CONFIG_COUNT and
    AGENTBOX_GITHUB_TOKENS."""
    caller = {"GIT_CONFIG_COUNT": "5", "AGENTBOX_GITHUB_TOKENS": "caller", "GITLAB_TOKEN": "caller"}
    box = Box.fresh(root, "store")
    p = box.run("omp", variables=caller)
    seen = box.environment() if box.argv() is not None else {}
    keys = [seen.get(f"GIT_CONFIG_KEY_{i}") for i in range(4)]
    values = [seen.get(f"GIT_CONFIG_VALUE_{i}") for i in range(4)]
    check(
        p.returncode == 0
        and p.stderr == ""
        and keys
        == [
            f"http.https://github.com/{BOX_OWNER}/.extraHeader",
            "http.https://github.com/.extraHeader",
            f"http.https://{BOX_GITLAB}/group-a/.extraHeader",
            None,
        ]
        and values
        == [
            header_value(f"x-access-token:{BOX_OWNER_TOKEN}".encode()),
            header_value(f"x-access-token:{BOX_TOKEN}".encode()),
            header_value(f"oauth2:{BOX_TOKEN}".encode()),
            None,
        ],
        f"agentbox omp: git header entry 0 for github.com/{BOX_OWNER}.store, 1 for github.com/default.store "
        f"and 2 for {BOX_GITLAB}/group-a.store, each value the base64 of the file's <user>:<token>: "
        f"{p.returncode}, {p.stderr!r}, {keys}, {values}",
    )
    tokens = f"{BOX_OWNER}={BOX_OWNER_TOKEN} default={BOX_TOKEN}"
    names = ("GIT_CONFIG_COUNT", "AGENTBOX_GITHUB_TOKENS", "GITLAB_HOST", "GITLAB_TOKEN")
    check(
        [seen.get(k) for k in names] == ["3", tokens, BOX_GITLAB, BOX_TOKEN],
        f"agentbox omp with the caller's GIT_CONFIG_COUNT=5, AGENTBOX_GITHUB_TOKENS and GITLAB_TOKEN: srt "
        f"sees GIT_CONFIG_COUNT=3, AGENTBOX_GITHUB_TOKENS of the two github.com files, owner first, and the "
        f"store's GitLab host and token: {[seen.get(k) for k in names]}",
    )
    heard = box.broker_env()
    check(
        heard == {"GIT_CONFIG_COUNT": "3", "AGENTBOX_GITHUB_TOKENS": tokens},
        f"agentbox omp: the worktree broker starts with GIT_CONFIG_COUNT=3 and the same "
        f"AGENTBOX_GITHUB_TOKENS: {heard}",
    )


def skip_cases(check: Check, root: pathlib.Path) -> None:
    """The store files that a run of omp skips: with a store of no host directory, or of only such
    files, srt sees no GIT_CONFIG_COUNT, no AGENTBOX_GITHUB_TOKENS and no GITLAB_TOKEN, also where
    the caller set all three, and stderr holds the line of the GitLab token beside one line per
    skipped file. Then `bad_file_cases`: beside the good github.com default.store, a file whose
    token holds = or a space or a NUL byte or is empty, whose user holds a %, a tab or a NUL byte,
    whose line names another host, or whose name is -x.store, a_b.store, .hid.store or .store, a
    dangling symbolic link and a FIFO, which the run must not wait on; and the host directories of
    BAD_HOSTS, GitHub.com among them, in a Box of their own, since a file system without case would
    not tell GitHub.com from github.com; and the hidden host directories of HIDDEN_HOSTS. Each gets
    no entry and one line on stderr that names it, no line holds a token, and the model
    `git_headers` gives the same entries and skips the same paths. The host directories of
    BAD_HOSTS are more than one besides github.com, so their run also holds the line of the GitLab
    token. Last, loose.store, .DS_Store and a dangling link gone.example at the top of the store,
    and github.com/notes.txt and github.com/sub/o.store, none of them a store file: no line on
    stderr, the entries of `Box` kept, and the model agrees."""
    store = FORGE_STORE
    github = store / "github.com"
    caller = {"GIT_CONFIG_COUNT": "5", "AGENTBOX_GITHUB_TOKENS": "caller", "GITLAB_TOKEN": "caller"}
    secret = f"T-s-{secrets.token_hex(4)}"

    def empty(h: pathlib.Path) -> None:
        shutil.rmtree(h / store)
        (h / store).mkdir()

    def only_skipped(h: pathlib.Path) -> None:
        (h / github / f"{BOX_OWNER}.store").unlink()
        write_store(h, github / DEFAULT_STORE, f"https://x-access-token:{secret}%41@github.com\n")
        write_store(h, store / BOX_GITLAB / "group-a.store", f"https://{BOX_GITLAB}\n")

    for label, change, bad in [
        ("a store of no host directory", empty, []),
        (
            "a store of only files that agentbox skips",
            only_skipped,
            [github / DEFAULT_STORE, store / BOX_GITLAB / "group-a.store"],
        ),
    ]:
        box = Box.fresh(root, change.__name__)
        change(box.home)
        p = box.run("omp", variables=caller)
        seen = box.environment() if box.argv() is not None else {}
        lines = p.stderr.splitlines()
        check(
            p.returncode == 0
            and box.argv() is not None
            and not [k for k in (*BROKER_FORGE, "GITLAB_TOKEN", "GIT_CONFIG_KEY_0") if k in seen]
            and len(lines) == 1 + len(bad)
            and p.stderr.endswith("\n")
            and len([x for x in lines if "glab gets no token" in x]) == 1
            and all(len([x for x in lines if str(box.home / b) in x]) == 1 for b in bad)
            and secret not in p.stderr
            and box.broker_env() == {},
            f"agentbox omp with {label}, and the caller's GIT_CONFIG_COUNT, AGENTBOX_GITHUB_TOKENS and "
            f"GITLAB_TOKEN: srt and the broker see none of the three, and stderr holds the GitLab line and "
            f"one line per skipped file, with no token: {p.returncode}, {p.stderr!r}, "
            f"{ {k: seen.get(k) for k in (*BROKER_FORGE, 'GITLAB_TOKEN')} }, {box.broker_env()}",
        )
    bad_file_cases(check, root)


def bad_file_cases(check: Check, root: pathlib.Path) -> None:
    """The bad store files and host directories of `skip_cases`, each set in a Box of its own."""
    store = FORGE_STORE
    github = store / "github.com"
    secret = f"T-s-{secrets.token_hex(4)}"

    def bad_files(h: pathlib.Path) -> None:
        (h / github / f"{BOX_OWNER}.store").unlink()
        write_store(h, github / "eq.store", f"https://x-access-token:{secret}=x@github.com\n")
        write_store(h, github / "space.store", f"https://x-access-token:{secret} x@github.com\n")
        write_store(h, github / "other.store", f"https://x-access-token:{secret}@{BOX_GITLAB}\n")
        write_store(h, github / "-x.store", f"https://x-access-token:{secret}@github.com\n")
        write_store(h, github / "a_b.store", f"https://x-access-token:{secret}@github.com\n")
        write_store(h, github / "percent.store", f"https://x%41y:{secret}@github.com\n")
        write_store(h, github / "tab.store", f"https://x\ty:{secret}@github.com\n")
        write_store(h, github / "empty.store", "https://x-access-token:@github.com\n")
        write_store(h, github / ".hid.store", f"https://x-access-token:{secret}@github.com\n")
        write_store(h, github / ".store", f"https://x-access-token:{secret}@github.com\n")
        write_store(h, github / "nul.store", f"https://x-access-token:{secret}\0x@github.com\n")
        write_store(h, github / "nul-user.store", f"https://x\0y:{secret}@github.com\n")
        (h / github / "dangle.store").symlink_to(h / github / "missing")
        os.mkfifo(h / github / "fifo.store")

    def capital_host(h: pathlib.Path) -> None:
        shutil.rmtree(h / github)
        for host in BAD_HOSTS:
            write_store(h, store / host / DEFAULT_STORE, f"https://x-access-token:{secret}@{host}\n")

    def hidden_hosts(h: pathlib.Path) -> None:
        for host in HIDDEN_HOSTS[:2]:
            write_store(h, store / host / "o.store", f"https://x-access-token:{secret}@{host}\n")
        (h / store / HIDDEN_HOSTS[2]).mkdir()

    def outside_domain(h: pathlib.Path) -> None:
        for relative in (
            store / "loose.store",
            store / ".DS_Store",
            github / "notes.txt",
            github / "sub" / "o.store",
        ):
            write_store(h, relative, f"https://x-access-token:{secret}@github.com\n")
        (h / store / "gone.example").symlink_to(h / store / "missing")

    gitlab = (f"http.https://{BOX_GITLAB}/group-a/.extraHeader", header_value(f"oauth2:{BOX_TOKEN}".encode()))
    default = ("http.https://github.com/.extraHeader", header_value(f"x-access-token:{BOX_TOKEN}".encode()))
    owner = (
        f"http.https://github.com/{BOX_OWNER}/.extraHeader",
        header_value(f"x-access-token:{BOX_OWNER_TOKEN}".encode()),
    )
    # GitHub.com is a second host directory besides github.com, so glab gets no token and its line.
    names = (
        "eq",
        "space",
        "other",
        "-x",
        "a_b",
        "percent",
        "tab",
        "empty",
        ".hid",
        "",
        "nul",
        "nul-user",
        "dangle",
        "fifo",
    )
    for label, change, bad, entries, tokens, glab in [
        (
            "github.com files whose token holds = or a space, whose line names another host, -x.store, "
            "a_b.store, a user with a % or a tab, an empty token, .hid.store, .store, a NUL in the token "
            "or the user, a dangling symbolic link and a FIFO",
            bad_files,
            [github / f"{n}.store" for n in names],
            [default, gitlab],
            f"default={BOX_TOKEN}",
            0,
        ),
        (
            f"the host directories {', '.join(BAD_HOSTS)}",
            capital_host,
            [store / host for host in BAD_HOSTS],
            [gitlab],
            None,
            1,
        ),
        (
            f"the hidden host directories {', '.join(HIDDEN_HOSTS)}",
            hidden_hosts,
            [store / host for host in HIDDEN_HOSTS],
            [owner, default, gitlab],
            f"{BOX_OWNER}={BOX_OWNER_TOKEN} default={BOX_TOKEN}",
            0,
        ),
        (
            "loose.store, .DS_Store and a dangling link gone.example in the store, and github.com/notes.txt "
            "and github.com/sub/o.store, none of them a store file",
            outside_domain,
            [],
            [owner, default, gitlab],
            f"{BOX_OWNER}={BOX_OWNER_TOKEN} default={BOX_TOKEN}",
            0,
        ),
    ]:
        box = Box.fresh(root, change.__name__)
        change(box.home)
        try:
            p = box.run("omp", timeout=10)
        except subprocess.TimeoutExpired:
            p = subprocess.CompletedProcess[str]([], -1, "", "the run does not end within 10 s\n")
        seen = box.environment() if box.argv() is not None else {}
        lines = p.stderr.splitlines()
        got = [
            (seen.get(f"GIT_CONFIG_KEY_{i}"), seen.get(f"GIT_CONFIG_VALUE_{i}"))
            for i in range(len(entries) + 1)
        ]
        named = [len([x for x in lines if str(box.home / b) in x]) for b in bad]
        model, skipped = git_headers(box.home)
        exported = {
            k: v for k, v in seen.items() if k.startswith("GIT_CONFIG_") or k == "AGENTBOX_GITHUB_TOKENS"
        }
        paths = {box.home / b for b in bad}
        claim = (
            "each gets no git header entry and one line on stderr that names it"
            if bad
            else "none gets a git header entry or a line on stderr"
        )
        check(
            exported == model and sorted(skipped) == sorted(paths),
            f"agentbox omp with {label}: the model git_headers gives the same entries and skips the same "
            f"paths: {sorted(set(exported) ^ set(model))}, {sorted(set(skipped) ^ paths)}",
        )
        check(
            p.returncode == 0
            and got == [*entries, (None, None)]
            and seen.get("GIT_CONFIG_COUNT") == str(len(entries))
            and seen.get("AGENTBOX_GITHUB_TOKENS") == tokens
            and len(lines) == len(bad) + glab
            and len([x for x in lines if "glab gets no token" in x]) == glab
            and named == [1] * len(bad)
            and secret not in p.stderr,
            f"agentbox omp with {label}: {claim}, "
            f"with no token, and the good files get theirs: {p.returncode}, {got}, "
            f"{seen.get('AGENTBOX_GITHUB_TOKENS')}, {named}, {p.stderr!r}",
        )


def limit_cases(check: Check, root: pathlib.Path) -> None:
    """A run of omp with 17 owner files in github.com and no other store file: git header entries
    0 to 15 for the first 16 in name order, GIT_CONFIG_COUNT=16, AGENTBOX_GITHUB_TOKENS of the same
    16, and one line on stderr that names the 17th, beside the line of the GitLab token. Then a
    store file whose <user>:<token> is 120 bytes: its header value is one line, and its base64
    decodes to the 120 bytes; a stub srt records the value itself, since a line break would end
    the line of srt-env."""
    github = FORGE_STORE / "github.com"
    box = Box.fresh(root, "seventeen")
    shutil.rmtree(box.home / FORGE_STORE)
    (box.home / github).mkdir(parents=True)
    owners = {f"Owner-{k:02d}": f"T-{k:02d}-{secrets.token_hex(4)}" for k in range(GIT_ENTRIES + 1)}
    for name, token in owners.items():
        fsutil.write_private(
            box.home / github / f"{name}.store", f"https://x-access-token:{token}@github.com\n".encode()
        )
    p = box.run("omp")
    seen = box.environment() if box.argv() is not None else {}
    first = list(owners.items())[:GIT_ENTRIES]
    want = [f"http.https://github.com/{name}/.extraHeader" for name, _ in first]
    got = [seen.get(f"GIT_CONFIG_KEY_{i}") for i in range(GIT_ENTRIES + 1)]
    last = str(box.home / github / f"Owner-{GIT_ENTRIES:02d}.store")
    others = [x for x in p.stderr.splitlines() if last not in x]
    check(
        p.returncode == 0
        and seen.get("GIT_CONFIG_COUNT") == str(GIT_ENTRIES)
        and got == [*want, None]
        and seen.get("AGENTBOX_GITHUB_TOKENS") == " ".join(f"{name}={token}" for name, token in first)
        and p.stderr.count("\n") == len(others) + 1
        and len(others) == 1
        and "glab gets no token" in others[0]
        and not [t for t in owners.values() if t in p.stderr],
        f"agentbox omp with 17 owner files in github.com: GIT_CONFIG_COUNT=16, entries for the first 16 "
        f"in name order, AGENTBOX_GITHUB_TOKENS of the same 16, and one line on stderr that names the 17th: "
        f"{p.returncode}, {seen.get('GIT_CONFIG_COUNT')}, {got[-2:]}, {p.stderr!r}",
    )

    box = Box.fresh(root, "long")
    user = "x-access-token"
    token = "T-" + "a" * (LONG_CREDENTIAL - len(f"{user}:T-"))
    fsutil.write_private(
        box.home / github / f"{BOX_OWNER}.store", f"https://{user}:{token}@github.com\n".encode()
    )
    srt = box.home / ".local" / "bin" / "srt"
    srt.write_text(
        STUB_SRT.replace("exit ", 'printf \'%s\' "$GIT_CONFIG_VALUE_0" > "$home/srt-value"\nexit ', 1)
    )
    p = box.run("omp")
    path = box.home / "srt-value"
    value = path.read_text() if path.exists() else ""
    prefix = "Authorization: Basic "
    try:
        decoded = base64.b64decode(value.removeprefix(prefix), validate=True)
    except ValueError:
        decoded = b""
    check(
        p.returncode == 0
        and len(f"{user}:{token}") == LONG_CREDENTIAL
        and value.startswith(prefix)
        and "\n" not in value
        and decoded == f"{user}:{token}".encode(),
        f"agentbox omp with a store file whose <user>:<token> is 120 bytes: GIT_CONFIG_VALUE_0 is one line, "
        f"and its base64 decodes to the 120 bytes: {p.returncode}, {value!r}",
    )


def program_cases(check: Check, root: pathlib.Path) -> None:
    """The base64 that a run of omp starts for each store file of `Box`: where the caller exports
    token, user, line, rest, key and github, the names that hold a store file's values in
    sandbox/agentbox, no base64 sees a store token in them, and srt sees the caller's values; and a
    base64 that exits 1 with no output, or that prints two words with a glob character, gives no
    file an entry, each of the three files one line on stderr that names it, no GIT_CONFIG_COUNT
    and no AGENTBOX_GITHUB_TOKENS. The spy starts the base64 of /usr/bin or /bin; with none there,
    it exits 1, and the first case is wrong and names the missing program."""
    real = shutil.which("base64", path="/usr/bin:/bin")
    names = ("token", "user", "line", "rest", "key", "github")
    caller = {name: f"caller-{name}" for name in names}
    box = Box.fresh(root, "spy")
    spy = box.home / "path" / "base64"
    spy.write_text(
        "#!/bin/sh\n"
        + "".join(f'printf "%s\\n" "{name}=${name}" >> "$HOME/base64-env"\n' for name in names)
        + (f'exec {shlex.quote(real)} "$@"\n' if real else "exit 1\n")
    )
    spy.chmod(0o755)
    p = box.run("omp", variables=caller)
    record = box.home / "base64-env"
    heard = record.read_text().splitlines() if record.exists() else []
    seen = box.environment() if box.argv() is not None else {}
    check(
        p.returncode == 0
        and len(heard) == 3 * len(names)
        and not [x for x in heard if BOX_TOKEN in x or BOX_OWNER_TOKEN in x]
        and seen.get("GIT_CONFIG_COUNT") == "3"
        and {k: seen.get(k) for k in names} == caller,
        f"agentbox omp with the caller's {', '.join(names)} exported: each of the 3 runs of base64 sees no "
        f"store token in them, and srt sees the caller's values: "
        f"{real or 'no base64 in /usr/bin or /bin'}, {p.returncode}, {len(heard)} lines, "
        f"{len([x for x in heard if BOX_TOKEN in x or BOX_OWNER_TOKEN in x])} with a token, "
        f"{ {k: seen.get(k) for k in names} }",
    )

    for label, program in [
        ("exits 1 and prints nothing", "exit 1\n"),
        ("prints two words of no base64", "echo 'a* b'\n"),
    ]:
        box = Box.fresh(root, f"fails-{len(program)}")
        (box.home / "path" / "base64").write_text(f"#!/bin/sh\n{program}")
        (box.home / "path" / "base64").chmod(0o755)
        p = box.run("omp")
        seen = box.environment() if box.argv() is not None else {}
        files = [
            box.home / FORGE_STORE / "github.com" / f"{BOX_OWNER}.store",
            box.home / FORGE_STORE / "github.com" / DEFAULT_STORE,
            box.home / FORGE_STORE / BOX_GITLAB / "group-a.store",
        ]
        lines = p.stderr.splitlines()
        check(
            p.returncode == 0
            and not [k for k in (*BROKER_FORGE, "GIT_CONFIG_KEY_0") if k in seen]
            and seen.get("GITLAB_TOKEN") == BOX_TOKEN
            and len(lines) == len(files)
            and [len([x for x in lines if str(f) in x]) for f in files] == [1] * len(files)
            and BOX_TOKEN not in p.stderr
            and BOX_OWNER_TOKEN not in p.stderr,
            f"agentbox omp with a base64 that {label}: no git header entry, one line on stderr for each "
            f"store file, and no token in them: {p.returncode}, "
            f"{ {k: seen.get(k) for k in (*BROKER_FORGE, 'GIT_CONFIG_KEY_0')} }, {p.stderr!r}",
        )


def order_cases(check: Check, root: pathlib.Path) -> None:
    """The order of the git header entries is byte order, also under a locale that sorts by letter
    first: sandbox/agentbox omp, run by /bin/sh and by each of bash and dash on the PATH, with
    LC_ALL=en_US.UTF-8, on a store whose github.com directory holds the owner files of
    ORDER_NAMES. Where `locale -a` does not list that locale, a shell would sort in byte order
    whatever the script sets, so the case prints one skip line and checks nothing."""
    program = shutil.which("locale")
    run = (
        subprocess.run([program, "-a"], capture_output=True, text=True, timeout=30, check=False)
        if program
        else None
    )
    listed = run.stdout if run is not None else ""
    if "en_us.utf8" not in {x.lower().replace("-", "") for x in listed.split()}:
        print(
            "skip  sandbox: the byte order of the git header entries under LC_ALL=en_US.UTF-8: no such locale"
        )
        return
    want = [f"http.https://github.com/{name}/.extraHeader" for name in sorted(ORDER_NAMES)]
    shells = ["/bin/sh", *(found for name in ("bash", "dash") if (found := shutil.which(name)))]
    for k, shell in enumerate(shells):
        box = Box.fresh(root, str(k))
        shutil.rmtree(box.home / FORGE_STORE)
        (box.home / FORGE_STORE / "github.com").mkdir(parents=True)
        for name in ORDER_NAMES:
            line = f"https://x-access-token:T-{name}@github.com\n".encode()
            fsutil.write_private(box.home / FORGE_STORE / "github.com" / f"{name}.store", line)
        p = subprocess.run(
            [shell, str(REPO / "sandbox" / "agentbox"), "omp"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=box.env(LC_ALL="en_US.UTF-8"),
            timeout=60,
            check=False,
        )
        seen = box.environment() if box.argv() is not None else {}
        got = [seen.get(f"GIT_CONFIG_KEY_{i}") for i in range(len(ORDER_NAMES))]
        check(
            p.returncode == 0 and got == want,
            f"agentbox omp run by {shell} with LC_ALL=en_US.UTF-8: the owner files' entries in byte order, "
            f"{sorted(ORDER_NAMES)}: {p.returncode}, {got}, {p.stderr.strip()!r}",
        )


def forge_header_cases(check: Check, root: pathlib.Path) -> None:
    """The git header entries and AGENTBOX_GITHUB_TOKENS of sandbox/agentbox: `header_cases`,
    `skip_cases`, `limit_cases`, `program_cases` and `order_cases`."""
    header_cases(check, root / "entries")
    skip_cases(check, root / "skipped")
    limit_cases(check, root / "limit")
    program_cases(check, root / "programs")
    order_cases(check, root / "order")


def broker_edge_cases(check: Check, root: pathlib.Path) -> None:
    """The worktree broker of a run of omp, each on a fresh `Box` below `root`: a stale address
    file and settings file of the run's process ID are gone before the broker starts, a token in
    capitals is taken, and an address file that appears after 1 second is waited for."""
    # A broker that writes nothing where its files are there when it starts: the run gets a broker
    # only where agentbox removed the stale files of its own process ID first.
    box = Box.fresh(root, "stale")
    (box.home / BOX_PYTHON).write_text(STUB_PYTHON.replace(STUB_IDLE, STUB_IDLE + STALE_EXIT, 1))
    stale = f"127.0.0.1:1 {secrets.token_hex(32)}"
    launcher = str(REPO / "sandbox" / "agentbox")
    p = subprocess.run(
        ["/bin/sh", "-c", STALE_FILES, "stale", str(box.home / BROKER_DIR), stale, launcher],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        env=box.env(),
        timeout=60,
        check=False,
    )
    seen = box.broker_seen()
    check(
        p.returncode == 0
        and p.stderr == ""
        and (box.argv() or [])[:2] == ["--settings", f"{box.base()}-box.json"]
        and seen == box.broker(),
        f"agentbox omp with a stale address file and settings file of its process ID: it removes both "
        f"before the broker starts: {p.returncode}, {p.stderr!r}, {(box.argv() or [])[:2]}, {seen}",
    )

    capitals = BROKER_TOKEN.upper()
    box = Box.fresh(root, "capitals")
    (box.home / BOX_PYTHON).write_text(stub_broker(f"{BROKER_ADDRESS} {capitals}"))
    p = box.run("omp")
    seen = box.broker_seen()
    want = {**box.broker(), "AGENTBOX_BROKER_TOKEN": capitals}
    check(
        p.returncode == 0 and p.stderr == "" and seen == want,
        f"agentbox omp with a token in capitals: srt gets it: {p.stderr!r}, {seen}",
    )

    box = Box.fresh(root, "slow")
    (box.home / BOX_PYTHON).write_text(STUB_PYTHON.replace(STUB_IDLE, STUB_IDLE + "sleep 1\n", 1))
    p = box.run("omp")
    seen = box.broker_seen()
    check(
        p.returncode == 0 and p.stderr == "" and seen == box.broker(),
        f"agentbox omp with a broker that writes its address file after 1 second: srt gets its variables: "
        f"{p.stderr!r}, {seen}",
    )


def broker_address_cases(check: Check, root: pathlib.Path) -> None:
    """Boundary port accepts (1 and 65535), the 50-iteration / 5 s wait loop counted via a stub
    `sleep` on PATH, and the address and token validation under LC_ALL=en_US.UTF-8 across `/bin/sh`
    and any `bash` or `dash` on PATH."""
    for port in ("1", "65535"):
        box = Box.fresh(root / "ports", f"accept-{port}")
        (box.home / BOX_PYTHON).write_text(stub_broker(f"127.0.0.1:{port} {BROKER_TOKEN}"))
        p = box.run("omp")
        seen = box.broker_seen()
        want = {**box.broker(), "AGENTBOX_BROKER": f"127.0.0.1:{port}"}
        check(
            p.returncode == 0 and p.stderr == "" and seen == want,
            f"agentbox omp with broker port {port}: srt gets it: {p.returncode}, {p.stderr!r}, {seen}",
        )

    box = Box.fresh(root / "wait", "fifty")
    (box.home / BOX_PYTHON).write_text(STUB_IDLE)
    sleeper = box.home / "path" / "sleep"
    sleeper.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$HOME/sleep-calls"\n')
    sleeper.chmod(0o755)
    p = box.run("omp")
    calls_file = box.home / "sleep-calls"
    calls = calls_file.read_text().splitlines() if calls_file.exists() else []
    fixed = f"{box.home}/{DIRECTORY}/omp.json"
    seen = box.broker_seen()
    check(
        p.returncode == 0
        and calls == ["0.1"] * 50
        and seen["AGENTBOX_BROKER"] is None
        and seen["AGENTBOX_BROKER_TOKEN"] is None
        and seen["AGENTBOX_SETTINGS"] == fixed
        and p.stderr.count("\n") == 1
        and "5 seconds" in p.stderr,
        f"agentbox omp with an idle broker sleeps 0.1 s exactly 50 times before giving up: "
        f"{p.returncode}, {len(calls)} sleeps ({calls[:3]}), {seen}, {p.stderr!r}",
    )

    locale_cmd = shutil.which("locale")
    locale_run = (
        subprocess.run([locale_cmd, "-a"], capture_output=True, text=True, timeout=30, check=False)
        if locale_cmd
        else None
    )
    listed_locales = locale_run.stdout if locale_run is not None else ""
    if "en_us.utf8" not in {x.lower().replace("-", "") for x in listed_locales.split()}:
        print("skip  sandbox: the broker address check under LC_ALL=en_US.UTF-8: no such locale")
        return
    mixed = "0123456789abcdefABCDEF" + BROKER_TOKEN[:42]
    shells = ["/bin/sh", *(found for name in ("bash", "dash") if (found := shutil.which(name)))]
    for k, shell in enumerate(shells):
        box = Box.fresh(root / "locale" / str(k), "valid")
        (box.home / BOX_PYTHON).write_text(stub_broker(f"{BROKER_ADDRESS} {mixed}"))
        p = subprocess.run(
            [shell, str(REPO / "sandbox" / "agentbox"), "omp"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=box.env(LC_ALL="en_US.UTF-8"),
            timeout=60,
            check=False,
        )
        seen = box.broker_seen()
        want = {**box.broker(), "AGENTBOX_BROKER_TOKEN": mixed}
        env_seen = box.environment() if box.argv() is not None else {}
        check(
            p.returncode == 0 and p.stderr == "" and seen == want and env_seen.get("LC_ALL") == "en_US.UTF-8",
            f"agentbox omp run by {shell} with LC_ALL=en_US.UTF-8 accepts a mixed-case hex token "
            f"and keeps LC_ALL: {p.returncode}, {p.stderr!r}, {seen}, {env_seen.get('LC_ALL')!r}",
        )
        for tag, bad_line in [
            ("accented-64-chars", f"{BROKER_ADDRESS} {BROKER_TOKEN[:63]}\u00e9"),
            ("accented-64-bytes", f"{BROKER_ADDRESS} {BROKER_TOKEN[:62]}\u00e9"),
            ("non-ascii-port", f"127.0.0.1:42\u00b2 {BROKER_TOKEN}"),
        ]:
            box = Box.fresh(root / "locale" / str(k), tag)
            (box.home / BOX_PYTHON).write_text(stub_broker(bad_line))
            p = subprocess.run(
                [shell, str(REPO / "sandbox" / "agentbox"), "omp"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                env=box.env(LC_ALL="en_US.UTF-8"),
                timeout=60,
                check=False,
            )
            seen = box.broker_seen()
            fixed = f"{box.home}/{DIRECTORY}/omp.json"
            check(
                p.returncode == 0
                and seen["AGENTBOX_BROKER"] is None
                and seen["AGENTBOX_BROKER_TOKEN"] is None
                and seen["AGENTBOX_SETTINGS"] == fixed
                and p.stderr.count("\n") == 1
                and f"{box.base()}.addr" in p.stderr,
                f"agentbox omp run by {shell} with LC_ALL=en_US.UTF-8 refuses {tag}: "
                f"{p.returncode}, {seen}, {p.stderr!r}",
            )


def broker_cases(check: Check, root: pathlib.Path) -> None:
    """The worktree broker of a run. For each frontend: the stub interpreter gets `<hook> --listen
    <home>/BROKER_DIR/<pid> --parent <pid> --settings <home>/DIRECTORY/<policy name>.json`, `<pid>`
    being the process ID that srt runs as and the policy name that of the frontend; srt gets
    `--settings <home>/BROKER_DIR/<pid>-box.json` first, and its environment holds the variables of
    `Box.broker`; no argument of srt or of the interpreter holds the token; the directory has mode
    700, also where it had another; broker.log is in the run directory; stderr is empty. Then
    `broker_edge_cases` and `broker_address_cases`. With no interpreter, an interpreter that is not
    executable, no hook file, a file where the directory belongs, an interpreter that writes no
    address file, or an address file whose line is not `127.0.0.1:<port> <64 hex digits>` with a
    port from 1 to 65535: srt runs with the settings file of the policy name, with no
    AGENTBOX_BROKER and no AGENTBOX_BROKER_TOKEN and with AGENTBOX_SETTINGS that file, also where
    the caller set all three, and stderr holds one line that names the cause. So does an address
    file whose line has no newline."""
    policies = {"claude": "claude", "opencode": "opencode", "omp": "omp", "agy": "antigravity"}
    for name, policy in policies.items():
        box = Box.fresh(root / "started", name)
        settings = f"{box.home}/{DIRECTORY}/{policy}.json"
        directory = box.home / BROKER_DIR
        if name == "omp":
            directory.mkdir(parents=True, mode=0o755)
            directory.chmod(0o755)
        p = box.run(name)
        base = box.base()
        pid = base and pathlib.PurePosixPath(base).name
        made = box.made()
        mode = stat.S_IMODE(directory.stat().st_mode) if directory.is_dir() else None
        got = box.argv() or []
        seen = box.broker_seen()
        args = box.broker_args()
        check(
            p.returncode == 0
            and p.stderr == ""
            and base is not None
            and args == [str(box.home / BOX_HOOK), "--listen", base, "--parent", pid, "--settings", settings]
            and got[:2] == ["--settings", f"{base}-box.json"]
            and seen == box.broker()
            and not [a for a in [*got, *(args or [])] if BROKER_TOKEN in a]
            and mode == BROKER_MODE
            and len(made) == 1
            and (made[0] / "broker.log").is_file(),
            f"agentbox {name}{' with a broker directory of mode 755' if name == 'omp' else ''}: the "
            f"interpreter gets the hook, --listen <home>/{BROKER_DIR}/<pid>, --parent <pid> of srt and "
            f"--settings <home>/{DIRECTORY}/{policy}.json, srt gets --settings <base>-box.json and "
            f"AGENTBOX_BROKER, AGENTBOX_BROKER_TOKEN and AGENTBOX_SETTINGS from the address file, no "
            f"argument holds the token, the directory has mode 700, and broker.log is in the run "
            f"directory: {p.returncode}, {p.stderr!r}, {args}, {got[:2]}, {seen}, "
            f"{mode and oct(mode)}, {made}",
        )

    def write(relative: pathlib.PurePosixPath, text: str) -> Callable[[pathlib.Path], None]:
        def change(h: pathlib.Path) -> None:
            (h / relative).parent.mkdir(parents=True, exist_ok=True)
            (h / relative).write_text(text)

        return change

    broker_edge_cases(check, root)
    broker_address_cases(check, root)

    def line(text: str, *, newline: bool = True) -> Callable[[pathlib.Path], None]:
        return write(BOX_PYTHON, stub_broker(text, newline=newline))

    address = ["<base>.addr"]
    changes: list[tuple[str, Callable[[pathlib.Path], object], list[str]]] = [
        ("no interpreter", lambda h: (h / BOX_PYTHON).unlink(), [f"<home>/{BOX_PYTHON}"]),
        (
            "an interpreter that is not executable",
            lambda h: (h / BOX_PYTHON).chmod(0o644),
            [f"<home>/{BOX_PYTHON}"],
        ),
        ("no hook file", lambda h: (h / BOX_HOOK).unlink(), [f"<home>/{BOX_HOOK}"]),
        (
            "a file where the broker's directory belongs",
            write(BROKER_DIR, ""),
            [f"<home>/{BROKER_DIR}", "cannot be made"],
        ),
        ("an interpreter that writes no address file", write(BOX_PYTHON, STUB_IDLE), [*address, "5 seconds"]),
        ("the address localhost:4242", line(f"localhost:4242 {BROKER_TOKEN}"), address),
        ("the address 127.0.0.10:4242", line(f"127.0.0.10:4242 {BROKER_TOKEN}"), address),
        ("an address with no port", line(f"127.0.0.1: {BROKER_TOKEN}"), address),
        ("port 0", line(f"127.0.0.1:0 {BROKER_TOKEN}"), address),
        ("a port with a leading 0", line(f"127.0.0.1:01 {BROKER_TOKEN}"), address),
        ("port 65536", line(f"127.0.0.1:65536 {BROKER_TOKEN}"), address),
        ("port 99999999", line(f"127.0.0.1:99999999 {BROKER_TOKEN}"), address),
        ("a port that holds a letter", line(f"127.0.0.1:42a2 {BROKER_TOKEN}"), address),
        ("the address 127.0.0.1:4242 with no token", line(BROKER_ADDRESS), address),
        ("the token xyz", line(f"{BROKER_ADDRESS} xyz"), address),
        ("a token of 63 hex digits", line(f"{BROKER_ADDRESS} {BROKER_TOKEN[:63]}"), address),
        ("a token of 65 hex digits", line(f"{BROKER_ADDRESS} {BROKER_TOKEN}0"), address),
        ("a token whose last digit is g", line(f"{BROKER_ADDRESS} {BROKER_TOKEN[:63]}g"), address),
        ("a third field after the token", line(f"{BROKER_ADDRESS} {BROKER_TOKEN} x"), address),
    ]
    callers: list[dict[str, str]] = [
        {},
        {
            "AGENTBOX_BROKER": "/caller/stale.sock",
            "AGENTBOX_BROKER_TOKEN": "caller",
            "AGENTBOX_SETTINGS": "/caller/x.json",
        },
    ]
    runs = [(label, change, words, caller) for label, change, words in changes for caller in callers]
    no_newline = line(f"{BROKER_ADDRESS} {BROKER_TOKEN}", newline=False)
    runs.append(("an address line with no newline", no_newline, [*address, "5 seconds"], {}))
    for label, change, words, caller in runs:
        box = Box.fresh(root / "failed" / ("caller" if caller else "plain"), re.sub(r"[^\w.-]", "-", label))
        change(box.home)
        p = box.run("omp", variables=caller)
        got = box.argv()
        seen = box.broker_seen()
        fixed = f"{box.home}/{DIRECTORY}/omp.json"
        named = [w.replace("<home>", str(box.home)).replace("<base>", str(box.base())) for w in words]
        check(
            p.returncode == 0
            and got is not None
            and got[:2] == ["--settings", fixed]
            and seen["AGENTBOX_BROKER"] is None
            and seen["AGENTBOX_BROKER_TOKEN"] is None
            and seen["AGENTBOX_SETTINGS"] == fixed
            and p.stderr.count("\n") == 1
            and p.stderr.endswith("\n")
            and all(w in p.stderr for w in named),
            f"agentbox omp with {label}"
            f"{', and the broker variables and AGENTBOX_SETTINGS set by the caller' if caller else ''}: "
            f"srt runs with the settings file of omp, AGENTBOX_SETTINGS that file and no AGENTBOX_BROKER "
            f"or AGENTBOX_BROKER_TOKEN, and one line on stderr names {words}: {p.returncode}, "
            f"{got and got[:2]}, {seen}, {p.stderr!r}",
        )


def cache_cases(check: Check, root: pathlib.Path) -> None:
    """The cache variables of a run: a caller's non-empty value stays, an empty one is replaced;
    with TMPDIR empty, the run directory is below /tmp."""
    for label, given in [
        (
            "npm_config_cache=/c, UV_CACHE_DIR and TEXMFVAR empty",
            {"npm_config_cache": "/c", "UV_CACHE_DIR": "", "TEXMFVAR": ""},
        ),
        (
            "npm_config_cache empty, UV_CACHE_DIR=/u and TEXMFVAR=/t",
            {"npm_config_cache": "", "UV_CACHE_DIR": "/u", "TEXMFVAR": "/t"},
        ),
    ]:
        box = Box.fresh(root, label.replace(" ", "-").replace("/", "-").replace("=", "-").replace(",", ""))
        p = box.run("claude", variables=given)
        seen = box.environment() if box.argv() is not None else {}
        caches = box.caches()
        want = {k: given[k] if given.get(k) else caches.get(k) for k in CACHES}
        check(
            p.returncode == 0 and caches and {k: seen.get(k) for k in CACHES} == want,
            f"agentbox claude with {label}: a non-empty value stays, the others name the run's "
            f"subdirectories: {p.returncode}, { {k: seen.get(k) for k in CACHES} }, {box.made()}",
        )

    box = Box.fresh(root, "no-tmpdir")
    p = box.run("agy", TMPDIR="")
    seen = box.environment() if box.argv() is not None else {}
    values = [seen[k] for k in CACHES if k in seen]
    run = pathlib.PurePosixPath(values[0] if values else "/nothing").parent
    made = pathlib.Path(run)
    below_tmp = run.parent == FALLBACK_TMPDIR and run.name.startswith("agentbox.")
    check(
        p.returncode == 0
        and below_tmp
        and all(seen.get(k) == f"{run}/{sub}" and (made / sub).is_dir() for k, sub in CACHES.items()),
        f"agentbox agy with TMPDIR empty makes its run directory below /tmp: {p.returncode}, "
        f"{ {k: seen.get(k) for k in CACHES} }",
    )
    if below_tmp and made.is_dir():
        shutil.rmtree(made)


def agentbox_refusals() -> list[
    tuple[str, Callable[[pathlib.Path], object], list[str], dict[str, str], list[str]]
]:
    """Each refusal of sandbox/agentbox: (label, a change of the home, the arguments, extra
    variables, the words of its line, with <home> for the home directory)."""
    frontends_named = ["claude", "opencode", "omp", "agy"]
    srt = "<home>/.local/bin/srt"

    def nothing(_: pathlib.Path) -> None:
        return None

    def remove(*parts: str) -> Callable[[pathlib.Path], object]:
        return lambda h: h.joinpath(*parts).unlink()

    def directory(*parts: str) -> Callable[[pathlib.Path], object]:
        def change(h: pathlib.Path) -> None:
            h.joinpath(*parts).unlink()
            h.joinpath(*parts).mkdir()

        return change

    sandbox_dir = str(DIRECTORY)
    return [
        ("no argument", nothing, [], {}, ["no frontend named", *frontends_named]),
        ("an unknown name", nothing, ["vim"], {}, ["unknown frontend", *frontends_named]),
        ("an empty name", nothing, [""], {}, ["unknown frontend", *frontends_named]),
        ("AGENTBOX=1", nothing, ["claude"], {"AGENTBOX": "1"}, ["AGENTBOX"]),
        ("AGENTBOX set and empty", nothing, ["omp"], {"AGENTBOX": ""}, ["AGENTBOX"]),
        ("no srt", remove(".local", "bin", "srt"), ["claude"], {}, [srt, "harness setup"]),
        (
            "an srt that is not executable",
            lambda h: (h / ".local" / "bin" / "srt").chmod(0o644),
            ["omp"],
            {},
            [srt, "harness setup"],
        ),
        (
            "an srt that is a directory",
            directory(".local", "bin", "srt"),
            ["agy"],
            {},
            [srt, "harness setup"],
        ),
        (
            "no omp.json",
            remove(sandbox_dir, "omp.json"),
            ["omp"],
            {},
            [f"<home>/{sandbox_dir}/omp.json", "harness install --apply"],
        ),
        (
            "agy and no antigravity.json",
            remove(sandbox_dir, "antigravity.json"),
            ["agy"],
            {},
            [f"<home>/{sandbox_dir}/antigravity.json", "harness install --apply"],
        ),
        (
            "a claude.json that is a directory",
            directory(sandbox_dir, "claude.json"),
            ["claude"],
            {},
            [f"<home>/{sandbox_dir}/claude.json", "harness install --apply"],
        ),
        (
            "claude and no override",
            remove(sandbox_dir, "claude-inner-off.json"),
            ["claude"],
            {},
            [f"<home>/{sandbox_dir}/claude-inner-off.json", "harness install --apply"],
        ),
        ("no opencode on the PATH", remove("path", "opencode"), ["opencode"], {}, ["opencode"]),
        (
            "only cmux-cli-shims entries that hold claude",
            lambda h: (
                stub(h / "x" / "cmux-cli-shims" / "A" / "claude"),
                stub(h / "x" / "cmux-cli-shims" / "claude"),
            ),
            ["claude"],
            {"PATH": "<home>/x/cmux-cli-shims/A:<home>/x/cmux-cli-shims:/usr/bin:/bin"},
            ["no program claude"],
        ),
        (
            "a TMPDIR that is a file",
            lambda h: (h / "file").write_text(""),
            ["omp"],
            {"TMPDIR": "<home>/file"},
            ["<home>/file"],
        ),
        ("claude --settings x", nothing, ["claude", "--settings", "x"], {}, ["--settings"]),
        ("claude -p hi --settings=x", nothing, ["claude", "-p", "hi", "--settings=x"], {}, ["--settings"]),
        ("claude -- --settings", nothing, ["claude", "--", "--settings"], {}, ["--settings"]),
    ]


def last_line(text: str) -> str:
    return (text.strip().splitlines() or ["no output"])[-1]


def listed(text: str, label: str, status: str) -> bool:
    """Whether the install output `text` has the line of `label` with `status`."""
    return re.search(rf"(?m)^{re.escape(label)} +{status}$", text) is not None


def columns(text: str) -> set[int]:
    """The columns at which the status starts on each line of the install output `text` that lists a
    file or an environment as INSTALL, REPLACE, already identical or already synced."""
    found = re.finditer(r"(?m)^\S.*?  +(INSTALL|REPLACE|already identical|already synced)$", text)
    return {m.start(1) - m.start() for m in found}


class Installs:
    """`harness install` on scratch HOMEs below `root`, with a $TMPDIR that is a link to a
    directory."""

    def __init__(self, check: Check, root: pathlib.Path):
        self.scratch = install_cases.Scratch(check, root / "scratch")
        self.scratch.tmp.mkdir(parents=True)
        self.real = root / "real-tmp"
        self.real.mkdir()
        self.link = root / "link-tmp"
        self.link.symlink_to(self.real)
        self.run = install_cases.Scratch.run
        self.claude: Any = frontends.adapter("claude")

    def fresh(self, chosen: str, overlay: str | None = None) -> pathlib.Path:
        """A fresh scratch base whose `[setup]` chooses `chosen`, with the network overlay
        `overlay`."""
        base = self.scratch.fresh()[0]
        profile = base / "profile.toml"
        text = profile.read_text()
        head = text[: text.index("\n[setup]\n")]
        profile.write_text(f'{head}\n[setup]\nfrontends = {chosen}\ncomponents = ["julia"]\n')
        if overlay is not None:
            (base / "network.toml").write_text(overlay)
        return base

    def install(
        self, chosen: str, tmpdir: str | None, overlay: str | None = None
    ) -> tuple[pathlib.Path, list[int | None], list[str]]:
        """A fresh base (`fresh`); the exit status and output of a dry run, an --apply and a dry
        run again. A dry run that writes below the sandbox directory gives the status None."""
        base = self.fresh(chosen, overlay)
        env = {"TMPDIR": tmpdir}
        runs = [self.run(base, extra_env=env)]
        if (base / "home" / DIRECTORY).exists():
            runs[0] = (None, runs[0][1])
        runs += [self.run(base, "--apply", extra_env=env), self.run(base, extra_env=env)]
        return base, [code for code, _ in runs], [out for _, out in runs]

    def template_sandbox(self, base: pathlib.Path) -> dict[str, object]:
        """The `sandbox` object of the settings template as the profile of `base` renders it."""
        profile = profile_module.load(base / "profile.toml")
        return self.claude.settings_template(profile, base / "network.toml", python="python3")["sandbox"]

    def settings_bytes(self, base: pathlib.Path) -> bytes:
        """The bytes of a new ~/.claude/settings.json on `base`, as the adapter's `settings_file`
        documents them and with no part of the srt settings: the template rendered in the
        environment of the install, its keys of OWNED first, as JSON indented by 2 with a final
        newline."""
        env = cast("Callable[[pathlib.Path], dict[str, str]]", install_cases.Scratch.env)(base)
        with mock.patch.dict(os.environ, env, clear=True):
            template = self.claude.settings_template(
                profile_module.load(base / "profile.toml"), base / "network.toml"
            )
        owned = [k for k in self.claude.OWNED if k in template]
        ordered = {k: template[k] for k in [*owned, *(k for k in template if k not in owned)]}
        return (json.dumps(ordered, indent=2) + "\n").encode()

    def expected(self, base: pathlib.Path, name: str, tmpdir: str | None) -> bytes:
        """The bytes of `name`'s srt file on `base`, with the keys of the providers.toml beside its
        profile, on the platform that the install runs on."""
        home = base / "home"
        obj = srt_settings(
            name,
            self.template_sandbox(base),
            load_policy(POLICY),
            Machine(home, tmpdir, sys.platform, store_hosts(home)),
            providers.frontend_keys(providers.load(base / "providers.toml"), name, FORGE_VARIABLES),
        )
        fs = cast("dict[str, list[object]]", obj["filesystem"])
        fs["denyWrite"].append({"path": str((base / "opencode").resolve()), "literal": True})
        return (json.dumps(obj, indent=2) + "\n").encode()


def install_file_cases(check: Check, root: pathlib.Path) -> None:
    """`real_tmpdir` on an unset, an empty and a linked $TMPDIR. Then `harness install` on scratch
    HOMEs whose profile chooses claude and opencode: one file each, of the bytes that
    `srt_settings` gives, with the real path of $TMPDIR, on Linux an empty key list each, since
    examples/providers.toml holds no {file:} key, Claude Code's override, the launcher of
    mode 755 (`launcher_installed`), the launcher claudex of mode 755 and the gh wrapper of mode
    755, and none after the dry run; a second dry run with no change; the Claude Code settings.json
    byte for byte as `settings_bytes` gives it; and `install_change_cases` on that base. With
    opencode alone and no $TMPDIR, no tmpdir entry, the launcher, no override and no claudex, and
    the dry run's status column is one for the srt file and the other files; with no frontend, no
    file, no launcher and no wrapper, and a broken network overlay stops nothing.
    With claude chosen and a ~/.local/bin that is a symlink to a directory, the --apply exits 2,
    names it, and writes nothing."""
    installs = Installs(check, root)
    found = {}
    for label, value in [("unset", None), ("empty", ""), ("a link", str(installs.link))]:
        environ = {k: v for k, v in os.environ.items() if k != "TMPDIR"}
        with mock.patch.dict(
            os.environ, environ if value is None else {**environ, "TMPDIR": value}, clear=True
        ):
            found[label] = real_tmpdir()
    check(
        found == {"unset": None, "empty": None, "a link": str(installs.real.resolve())},
        f"real_tmpdir: None for an unset or empty $TMPDIR, the resolved path of a link: {found}",
    )
    base, codes, outs = installs.install('["claude", "opencode"]', str(installs.link))
    directory = base / "home" / DIRECTORY
    names = sorted(p.name for p in directory.iterdir()) if directory.is_dir() else []
    # On Linux each chosen frontend gets its key list too; examples/providers.toml has no file key.
    lists = ["claude.keys", "opencode.keys"] if sys.platform == "linux" else []
    labels = [
        *(f"~/{DIRECTORY}/{name}.json" for name in ("claude", "opencode", "claude-inner-off")),
        *(f"~/{DIRECTORY}/{name}" for name in lists),
        f"~/{DIRECTORY}/{OPENCODE_DIR_NAME}",
        "~/.local/bin/agentbox",
        "~/.local/bin/claudex",
        "~/.local/bin/gh",
    ]
    check(
        codes[:2] == [1, 0]
        and names
        == sorted(["claude-inner-off.json", "claude.json", "opencode.json", OPENCODE_DIR_NAME, *lists])
        and all((directory / name).read_bytes() == b"" for name in lists)
        and (directory / OPENCODE_DIR_NAME).read_text() == f"{(base / 'opencode').resolve()}\n",
        f"two chosen frontends with claude get two files and Claude Code's override, and on Linux an empty "
        f"key list each: {codes}, {names}, {last_line(outs[1])!r}",
    )
    check(
        names
        and all(
            (directory / name).read_bytes()
            == installs.expected(base, name[: -len(".json")], str(installs.real.resolve()))
            for name in ("claude.json", "opencode.json")
        ),
        "each file holds srt_settings of its frontend as JSON indented by 2, with the real path of $TMPDIR",
    )
    override = directory / "claude-inner-off.json"
    check(
        override.is_file() and override.read_bytes() == b'{"sandbox": {"enabled": false}}\n',
        f"Claude Code's override turns its inner sandbox off: "
        f"{override.read_bytes() if override.is_file() else None!r}",
    )
    check(
        launcher_installed(base),
        "the launcher is ~/.local/bin/agentbox, of the bytes of sandbox/agentbox and mode 755",
    )
    claudex = base / "home" / CLAUDEX_PATH
    check(
        claudex.is_file()
        and claudex.read_bytes() == CLAUDEX.read_bytes()
        and stat.S_IMODE(claudex.stat().st_mode) == LAUNCHER_MODE,
        "with claude chosen, the launcher claudex is ~/.local/bin/claudex, of the bytes of sandbox/claudex "
        "and mode 755",
    )
    wrapper = base / "home" / WRAPPER_PATH
    check(
        wrapper.is_file()
        and wrapper.read_bytes() == WRAPPER.read_bytes()
        and stat.S_IMODE(wrapper.stat().st_mode) == LAUNCHER_MODE,
        "the gh wrapper is ~/.local/bin/gh, of the bytes of scripts/gh-token.py and mode 755",
    )
    check(
        all(listed(outs[0], label, "INSTALL") for label in labels)
        and codes[2] == 0
        and all(listed(outs[2], label, "already identical") for label in labels),
        f"the dry run lists the {len(labels)} files, and a second dry run reports no change for them: "
        f"{codes[2]}, {last_line(outs[2])!r}",
    )
    check(
        (base / "home" / ".claude" / "settings.json").read_bytes() == installs.settings_bytes(base),
        "the Claude Code settings.json is the template as it renders without the srt settings, byte for byte",
    )
    install_change_cases(check, installs, base)

    base, codes, outs = installs.install('["opencode"]', None)
    written = base / "home" / DIRECTORY / "opencode.json"
    check(
        codes[1] == 0
        and written.is_file()
        and written.read_bytes() == installs.expected(base, "opencode", None),
        f"with no $TMPDIR, the file has no tmpdir entry: {codes}, {last_line(outs[1])!r}",
    )
    check(
        launcher_installed(base)
        and not (base / "home" / DIRECTORY / "claude-inner-off.json").exists()
        and not (base / "home" / CLAUDEX_PATH).exists(),
        "opencode alone gets the launcher with mode 755, no override of Claude Code and no claudex",
    )
    check(
        listed(outs[0], f"~/{DIRECTORY}/opencode.json", "INSTALL") and len(columns(outs[0])) == 1,
        f"the dry run starts the status of the srt file and of every other file in one column: "
        f"{sorted(columns(outs[0]))}",
    )

    base, codes, outs = installs.install("[]", str(installs.link), overlay='allow = ["https://x.org"]\n')
    check(
        codes == [0, 0, 0]
        and not (base / "home" / DIRECTORY).exists()
        and not (base / "home" / ".local" / "bin" / "agentbox").exists()
        and not (base / "home" / WRAPPER_PATH).exists(),
        f"no chosen frontend: no sandbox file, no launcher, no gh wrapper, and a broken network overlay "
        f"stops nothing: "
        f"{codes}, {last_line(outs[1])!r}",
    )

    base = installs.fresh('["claude"]')
    linked = base / "linked"
    linked.mkdir()
    (base / "home" / ".local").mkdir(parents=True, exist_ok=True)
    (base / "home" / ".local" / "bin").symlink_to(linked)
    code, out = installs.run(base, "--apply", extra_env={"TMPDIR": str(installs.link)})
    check(
        code == REFUSED
        and "Traceback" not in out
        and ".local/bin" in out
        and "symlink" in out
        and not any(linked.iterdir())
        and not (base / "home" / DIRECTORY).exists()
        and not (base / "home" / ".claude" / "settings.json").exists(),
        f"claude chosen and a ~/.local/bin that is a symlink to a directory: the --apply exits 2, names "
        f"it and writes nothing: {code}, {last_line(out)!r}, {sorted(p.name for p in linked.iterdir())}",
    )


def launcher_installed(base: pathlib.Path) -> bool:
    """Whether the home of `base` holds ~/.local/bin/agentbox with the bytes of sandbox/agentbox and
    mode 755."""
    launcher = base / "home" / ".local" / "bin" / "agentbox"
    return (
        launcher.is_file()
        and (REPO / "sandbox" / "agentbox").is_file()
        and launcher.read_bytes() == (REPO / "sandbox" / "agentbox").read_bytes()
        and stat.S_IMODE(launcher.stat().st_mode) == LAUNCHER_MODE
    )


def install_change_cases(check: Check, installs: Installs, base: pathlib.Path) -> None:
    """On `base`, installed with claude and opencode: an edited srt file alone is one change, and
    an --apply prints no restart line; a launcher of mode 644 is one change, which the --apply
    sets to 755. On a fresh base, a directory at an srt file stops an --apply before anything is
    written."""
    directory = base / "home" / DIRECTORY
    (directory / "claude.json").write_text("{}\n")
    env = {"TMPDIR": str(installs.link)}
    dry, dry_out = installs.run(base, extra_env=env)
    applied, applied_out = installs.run(base, "--apply", extra_env=env)
    after = applied_out[applied_out.find("change(s) made.") :].splitlines()[1:]
    check(
        dry == 1
        and "\n1 change(s) to make." in dry_out
        and listed(dry_out, f"~/{DIRECTORY}/claude.json", "REPLACE")
        and applied == 0
        and "\n1 change(s) made." in applied_out
        and not [line for line in after if line.strip()],
        f"an edited srt file alone is one change, and an --apply prints no restart line: {dry}, {applied}, "
        f"{after}",
    )
    launcher = base / "home" / ".local" / "bin" / "agentbox"
    if launcher.is_file():
        launcher.chmod(0o644)
    dry, dry_out = installs.run(base, extra_env=env)
    applied, applied_out = installs.run(base, "--apply", extra_env=env)
    check(
        dry == 1
        and listed(dry_out, "~/.local/bin/agentbox", "MODE 0644 -> 0755")
        and applied == 0
        and launcher_installed(base),
        f"a launcher of mode 644 is one change, and the --apply gives it mode 755 again: {dry}, {applied}, "
        f"{last_line(dry_out)!r}",
    )
    other = installs.fresh('["claude", "opencode"]')
    (other / "home" / DIRECTORY / "opencode.json").mkdir(parents=True)
    code, out = installs.run(other, "--apply", extra_env=env)
    check(
        code == REFUSED
        and "Traceback" not in out
        and "is a directory" in out
        and not (other / "home" / DIRECTORY / "claude.json").exists()
        and not (other / "home" / ".local" / "bin" / "agentbox").exists()
        and not (other / "home" / ".claude" / "settings.json").exists(),
        f"a directory at an srt file stops the --apply before anything is written: {code}, "
        f"{last_line(out)!r}",
    )
