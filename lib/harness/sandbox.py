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

With at least one frontend chosen, `plan_files` also plans the shared shell library
`sandbox/lib.sh` at `~/.config/research-harness/sandbox/lib.sh`, mode None, the launcher
sandbox/agentbox at `~/.local/bin/agentbox`, mode 755, which starts a frontend under `srt` with
its file, the gh wrapper scripts/gh-token.py at `~/.local/bin/gh`, mode 755, which runs gh with
the token of the repository's owner, on macOS only scripts/sealed.py at `~/.local/bin/ghx`,
`~/.local/bin/glabx` and `~/.local/bin/git-credential-sealed`, each mode 755, which run gh and
glab, and answer git as a credential helper, with the user's own secrets that Touch ID decrypts,
and, with `claude` chosen, Claude Code's override `claude-inner-off.json` in the same directory as
the files, which the launcher passes to Claude Code to turn its own sandbox off. With `claude`
chosen it also plans, on every platform, the launcher sandbox/claudex at `~/.local/bin/claudex`,
mode 755, which starts Claude Code outside `agentbox`, with its own sandbox, in the configuration
directory `~/.config/claudex`.

The module has no subcommand; its cases live in tests/harness/sandbox.py.
"""

import json
import os
import pathlib
import sys
import tomllib
import types
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, cast

from . import REPO, HarnessError, frontends, network, providers
from . import forge as forge_module
from . import policy as policy_module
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
# The shared POSIX shell library sourced by sandbox/agentbox and sandbox/claudex, installed in the
# sandbox configuration directory rather than ~/.local/bin so it does not appear on PATH.
LAUNCHER_LIB = REPO / "sandbox" / "lib.sh"
LAUNCHER_LIB_NAME = "lib.sh"
# The launcher that starts Claude Code outside agentbox, with Claude Code's own sandbox, in the
# configuration directory ~/.config/claudex, and where the install puts it, beside agentbox, with
# agentbox's mode; the installed path is relative to the home directory.
CLAUDEX = REPO / "sandbox" / "claudex"
CLAUDEX_PATH = pathlib.PurePosixPath(".local", "bin", "claudex")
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
            {"path": str(agent / entry), "literal": True} for entry in policy_module.OMP_CONTROL_NAMES
        )
    if name == "antigravity":
        gemini = (machine.home / ".gemini").absolute()
        fs["denyWrite"].extend(
            {"path": str(gemini / rel), "literal": True} for rel in policy_module.ANTIGRAVITY_CONTROL_REL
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
    claude, Claude Code's override INNER_OFF, mode None; then, where `chosen` holds opencode, its
    recorded configuration directory; then the shared shell library sandbox/lib.sh at
    ~/.config/research-harness/sandbox/lib.sh, mode None; then the launcher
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
    files.append(
        (
            home / DIRECTORY / LAUNCHER_LIB_NAME,
            LAUNCHER_LIB.read_bytes(),
            None,
            f"~/{DIRECTORY}/{LAUNCHER_LIB_NAME}",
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
