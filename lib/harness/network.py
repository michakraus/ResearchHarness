"""The network lists of the Claude Code settings, generated from `settings/network.toml`.

The settings template holds no host. `harness install`, `harness render` of the template and the
subcommands of `harness settings` generate its network rules from two files with one schema: the
harness list `settings/network.toml`, and the overlay `network.toml` beside the profile, which may
be missing. Each file has the top-level arrays `allow`, `fetch`, `infrastructure` and `deny`, each
optional, an optional table `[deny_reasons]`, keyed by a `deny` entry, and, in the overlay alone,
an optional table `[frontend]`; nothing else. An entry is a host, never a URL.

  * `allow` X: `WebFetch(domain:X)` after the template's `permissions.allow`, and X in
    `sandbox.network.allowedDomains`, with `*.X` when X is its own registrable domain. The proxy
    matches the host a request goes to, so a bare `nature.com` does not cover `www.nature.com`;
    a host below its registrable domain, `api.crossref.org`, is one host. An entry `*.X` exits 2.
  * `fetch` X: `WebFetch(domain:X)` after the rules of `allow`, and nothing in `allowedDomains`:
    the WebFetch tool, which sends a GET, reaches X, and a sandboxed command does not. A frontend
    under `agentbox` does not reach X at all, because srt takes `allowedDomains` alone. A host
    that accepts writes and is needed only for reading goes here. An entry `*.X` exits 2.
  * `infrastructure` X: X in `allowedDomains` only, exactly as written; `*.X` is allowed.
  * `deny` X: `WebFetch(domain:X)` after the template's `permissions.deny`, and X in
    `sandbox.network.deniedDomains`; `[deny_reasons]` is `sandbox.network.deniedDomainReasons`.
    `*`, `*.X` and `X:port` are allowed. An entry with a port has no WebFetch rule: Claude Code
    matches a WebFetch rule against the host of the URL, so a rule with a port denies nothing.
    The sandbox checks `deniedDomains` before `allowedDomains`.
  * `[frontend.<name>]`, `<name>` a frontend of `frontends.FRONTENDS`, with the one optional key
    `network`: hosts that the install adds to `allowedDomains` of that frontend's srt settings file
    alone, after the frontend's `network` of sandbox/policy.toml (`sandbox.plan_files`). An entry is
    `host` or `host:port`: `host` is `localhost`, a name of two or more labels, or `*.` before such
    a name; `port` is 1 to 65535, with no leading zero (`frontend_entries`). Every form is one that
    srt takes, and `*.X` reaches every host below X. A `deny` entry without a port of either file
    removes an entry whose host it matches; an entry whose host matches, as a `deny` entry would, a
    `fetch` host that `generate` keeps exits 2 in `sandbox.plan_files` once the install chooses
    any frontend. `generate` and `apply` do not read the table, so it changes no Claude Code
    setting. The harness list has no frontend table: a frontend's own hosts go in
    sandbox/policy.toml.

The two files are one union, the harness list's entries first. An `allow`, `fetch` or
`infrastructure` entry that a `deny` entry without a port matches — the same host, a host or a `*.`
form below a `*.` entry, or any host for `*` — is left out of every generated allow list, and so is
the `*.X` form of an `allow` host X that such an entry matches: a deny `*.X` keeps X and drops
`*.X`. A `deny` entry with a port leaves the host on the allow lists; the sandbox refuses that port
alone. With no `deny` entry the template gets no `deniedDomains` and no `deniedDomainReasons`.

Exit 2, naming the file and the key: an unknown key; a value of the wrong type; an entry that is
not a string, is a URL, or is no host name; a port outside `deny`; `*` outside `deny`; `*.` in
`allow` or `fetch`; a host in `allow`, `fetch` or `infrastructure` and in `deny` of the same file;
a host in `fetch` and in `allow` or `infrastructure` of the same file; a `deny_reasons` key that is
no `deny` entry of either file; a `frontend` that is not a table, a frontend that is not of
`frontends.FRONTENDS`, a key of its table other than `network`, a `network` that is not an array,
an entry outside the grammar above, an entry of a frontend table, or its host, that is also an
entry of `deny` of the same file, compared as written; a table `[frontend.<name>]` in the harness
list. So does a settings template that holds a network rule of its own or has no
`sandbox.network.allowedDomains`. Exit 2, naming the host and the entry: a `fetch` host that an
entry of the generated `allowedDomains` matches as a `deny` entry would, case folded — the same
host, or a `*.` entry or mirror form above it, from either file — because a sandboxed command would
reach it. The profile's loader refuses the retired key `extra_domain` (`profile.load`).

The other frontends read the template, not these lists, except for the overlay's `[frontend]`
tables, which reach the frontend's srt settings file alone.

The module has no subcommand; its cases run in `harness test`.
"""

import json
import pathlib
import re
import tomllib
from collections.abc import Iterable, Sequence
from typing import Any, cast

from . import REPO, HarnessError, frontends

LIST = REPO / "settings" / "network.toml"
TEMPLATE = REPO / "settings" / "settings.proposal.json"
LISTS = ("allow", "fetch", "infrastructure", "deny")
KEYS = (*LISTS, "deny_reasons", "frontend")
LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
LOWER_LABEL = r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
HOST = re.compile(rf"(?:\*\.)?{LABEL}(?:\.{LABEL})*")
LOWER_HOST = re.compile(rf"{LOWER_LABEL}(?:\.{LOWER_LABEL})*")
# The host of a frontend entry: localhost, a name of two or more labels, or `*.` before one.
FRONTEND_HOST = re.compile(rf"localhost|(?:\*\.)?{LABEL}(?:\.{LABEL})+")
FRONTEND_PORT = re.compile(r"[1-9][0-9]{0,4}")
MAX_PORT = 65535
WEBFETCH = "WebFetch(domain:"

# Suffixes under which the registrable domain is three labels, not two. Only the ones the
# harness list needs; a general public-suffix list would be a dependency.
MULTI_LABEL_SUFFIXES = ("ac.uk", "co.uk", "org.uk", "gov.uk")


def registrable(host: str) -> str:
    """The registrable domain of a host — nature.com for www.nature.com, core.ac.uk for itself."""
    lower = host.lower()
    labels = host.split(".")
    n = 3 if any(lower == s or lower.endswith("." + s) for s in MULTI_LABEL_SUFFIXES) else 2
    return ".".join(labels[-n:]) if len(labels) >= n else host


def split_port(entry: str) -> tuple[str, str, str]:
    """(host, ":", port) of `entry`, split at its last colon; (entry, "", "") without a colon."""
    return entry.rpartition(":") if ":" in entry else (entry, "", "")


def check_entry(path: str | pathlib.Path, key: str, entry: object) -> None:
    """Exit 2, naming `path` and `key`, unless `entry` is a host that `key` takes."""
    if not isinstance(entry, str):
        raise HarnessError(f"{path}: {key} holds {entry!r}, which is not a string")
    if re.search(r"://|[/?#@\s]", entry):
        raise HarnessError(f"{path}: {key} entry {entry!r} is a URL; write its host alone")
    host, colon, port = split_port(entry)
    if colon and key != "deny":
        raise HarnessError(f"{path}: {key} entry {entry!r} has a port; only a deny entry takes one")
    if colon and not (FRONTEND_PORT.fullmatch(port) and int(port) <= MAX_PORT):
        raise HarnessError(f"{path}: {key} entry {entry!r} has no port number after its colon")
    if host == "*":
        if key != "deny":
            raise HarnessError(f"{path}: {key} entry {entry!r} is every host; only a deny entry takes it")
        return
    if not HOST.fullmatch(host):
        raise HarnessError(f"{path}: {key} entry {entry!r} is not a host name")
    if key in ("allow", "fetch", "infrastructure") and "." not in host:
        raise HarnessError(
            f"{path}: {key} entry {entry!r} has no dot; write a host name of two or more labels"
        )
    if key in ("allow", "fetch") and host.startswith("*."):
        mirror = ", and the install adds the `*.` form to the sandbox list" if key == "allow" else ""
        raise HarnessError(
            f"{path}: {key} entry {entry!r} is a wildcard; write {host[2:]!r}: WebFetch takes a "
            f"domain{mirror}"
        )


def frontend_entries(path: str | pathlib.Path, key: str, value: object) -> tuple[str, ...]:
    """`value`, the list `key` of a frontend's hosts in the file at `path`, as a tuple. Exits 2,
    naming `path` and `key`, unless it is a list of entries `host` or `host:port`, where `host`
    is FRONTEND_HOST and `port` is FRONTEND_PORT with a value of at most MAX_PORT: forms that srt
    takes in `allowedDomains`, so that no entry makes srt refuse the file."""
    if not isinstance(value, list):
        raise HarnessError(f"{path}: {key} is not an array")
    entries = cast("list[object]", value)
    for entry in entries:
        if not isinstance(entry, str):
            raise HarnessError(f"{path}: {key} holds {entry!r}, which is not a string")
        host, colon, port = split_port(entry)
        if not FRONTEND_HOST.fullmatch(host) or (
            colon and not (FRONTEND_PORT.fullmatch(port) and int(port) <= MAX_PORT)
        ):
            raise HarnessError(
                f"{path}: {key} entry {entry!r} is not localhost, a host name of two or more labels or "
                f"`*.` before one, with an optional port from 1 to {MAX_PORT}"
            )
    return tuple(cast("list[str]", entries))


def frontend_tables(
    path: str | pathlib.Path, value: object, deny: Sequence[str]
) -> dict[str, tuple[str, ...]]:
    """`value`, the table `frontend` of the network list at `path`, as {frontend: its entries};
    exits 2, naming `path` and the key, unless each key is a name of `frontends.FRONTENDS` whose
    value is a table with no key but the optional `network` (`frontend_entries`). Exits 2 too on
    an entry, or its host with the `:port` cut off, that is also an entry of `deny`, the file's
    own deny list, compared as written."""
    if not isinstance(value, dict):
        raise HarnessError(f"{path}: frontend is not a table")
    tables = cast("dict[str, object]", value)
    if unknown := [k for k in tables if k not in frontends.FRONTENDS]:
        raise HarnessError(
            f"{path}: no key frontend.{unknown[0]}; the frontends are {', '.join(frontends.FRONTENDS)}"
        )
    out: dict[str, tuple[str, ...]] = {}
    for name, table in tables.items():
        if not isinstance(table, dict):
            raise HarnessError(f"{path}: frontend.{name} is not a table")
        keys = cast("dict[str, object]", table)
        if unknown := [k for k in keys if k != "network"]:
            raise HarnessError(
                f"{path}: no key frontend.{name}.{unknown[0]}; the key is frontend.{name}.network"
            )
        out[name] = frontend_entries(path, f"frontend.{name}.network", keys.get("network", []))
        if both := [d for e in out[name] for d in (e, split_port(e)[0]) if d in deny]:
            raise HarnessError(f"{path}: {both[0]!r} is in both frontend.{name}.network and deny")
    return out


def read(path, missing_ok):
    """{key: value} of the network list at `path`, every key of KEYS present; {} for a missing
    file when `missing_ok`. Exits 2 on a file that breaks the schema."""
    try:
        text = pathlib.Path(path).read_bytes().decode("utf-8")
    except FileNotFoundError:
        if missing_ok:
            return {}
        raise HarnessError(f"no network list at {path}") from None
    except OSError as e:
        raise HarnessError(f"{path} cannot be read: {e.strerror}") from None
    except UnicodeDecodeError:
        raise HarnessError(f"{path} is not UTF-8") from None
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise HarnessError(f"{path} is not TOML: {e}") from None
    if unknown := [k for k in data if k not in KEYS]:
        raise HarnessError(
            f"{path}: no key {', '.join(unknown)}; the keys are allow, fetch, infrastructure, deny, "
            "[deny_reasons] and [frontend]"
        )
    out = {}
    for key in LISTS:
        value = data.get(key, [])
        if not isinstance(value, list):
            raise HarnessError(f"{path}: {key} is not an array")
        for entry in value:
            check_entry(path, key, entry)
        out[key] = value
    reasons = data.get("deny_reasons", {})
    if not isinstance(reasons, dict):
        raise HarnessError(f"{path}: deny_reasons is not a table")
    for entry, reason in reasons.items():
        if not isinstance(reason, str) or not reason.strip():
            raise HarnessError(f"{path}: deny_reasons.{json.dumps(entry)} is not a non-empty string")
    out["deny_reasons"] = reasons
    out["frontend"] = frontend_tables(
        cast("str | pathlib.Path", path), data.get("frontend", {}), cast("list[str]", out["deny"])
    )
    for key in ("allow", "fetch", "infrastructure"):
        if both := [h for h in out[key] if h in out["deny"]]:
            raise HarnessError(f"{path}: {both[0]!r} is in both {key} and deny")
    fetch = cast("list[str]", out["fetch"])
    for key in ("allow", "infrastructure"):
        if both := [h for h in fetch if h in out[key]]:
            raise HarnessError(f"{path}: {both[0]!r} is in both fetch and {key}")
    return out


def merged(overlay: str | pathlib.Path) -> dict[str, Any]:
    """The union of the harness list and the overlay at `overlay`, the harness list's entries first:
    {key: value} of every key of KEYS, with `frontend` the overlay's tables. Exits 2 on a table
    `[frontend.<name>]` in the harness list: a frontend's own hosts go in sandbox/policy.toml."""
    files: list[tuple[str | pathlib.Path, dict[str, Any]]] = [
        (LIST, read(LIST, missing_ok=False)),
        (overlay, read(overlay, missing_ok=True)),
    ]
    if files[0][1]["frontend"]:
        raise HarnessError(
            f"{LIST}: no key frontend; a frontend's own hosts go in sandbox/policy.toml, the user's in "
            "the overlay"
        )
    out: dict[str, Any] = {
        key: list(dict.fromkeys(e for _, data in files for e in data.get(key, []))) for key in LISTS
    }
    out["deny_reasons"] = {}
    for path, data in files:
        for entry, reason in data.get("deny_reasons", {}).items():
            if entry not in out["deny"]:
                raise HarnessError(
                    f"{path}: deny_reasons key {entry!r} is no deny entry of {LIST} or {overlay}"
                )
            out["deny_reasons"][entry] = reason
    out["frontend"] = files[1][1].get("frontend", {})
    return out


def denies(entry: str, host: str) -> bool:
    """Whether the deny `entry`, which has no port, matches `host`, a host or a `*.` form."""
    entry, host = entry.lower(), host.lower()
    return entry in ("*", host) or (entry.startswith("*.") and host.endswith(entry[1:]))


def generate(lists: dict[str, Any]) -> tuple[list[str], list[str], list[str], list[str], dict[str, str]]:
    """(WebFetch allow rules, WebFetch deny rules, allowedDomains, deniedDomains,
    deniedDomainReasons) of the merged `lists`. Exits 2 when an allowedDomains entry matches a
    `fetch` host as a `deny` entry would, because a sandboxed command then reaches the host."""
    whole = [d for d in lists["deny"] if ":" not in d]

    def kept(hosts: Iterable[str]) -> list[str]:
        return [h for h in hosts if not any(denies(d, h) for d in whole)]

    allow = kept(lists["allow"])
    mirror = kept(form for h in allow for form in ([h, "*." + h] if h == registrable(h) else [h]))
    allowed = list(dict.fromkeys(kept(lists["infrastructure"]) + mirror))
    fetch = kept(lists["fetch"])
    for h in fetch:
        if covering := [e for e in allowed if denies(e, h)]:
            raise HarnessError(
                f"fetch host {h!r} is reachable by a sandboxed command through the allowedDomains entry "
                f"{covering[0]!r}; remove one of them"
            )
    return (
        [f"{WEBFETCH}{h})" for h in [*allow, *fetch]],
        [f"{WEBFETCH}{d})" for d in lists["deny"] if ":" not in d],
        allowed,
        list(lists["deny"]),
        dict(lists["deny_reasons"]),
    )


def apply(cfg: dict[str, Any], overlay: str | pathlib.Path) -> dict[str, Any]:
    """`cfg`, the rendered settings template, with the network rules of the harness list and the
    overlay at `overlay` in place."""
    permissions = cfg.get("permissions", {})
    network = cfg.get("sandbox", {}).get("network", {})
    if "allowedDomains" not in network:
        raise HarnessError(
            f"{TEMPLATE} has no sandbox.network.allowedDomains for the network lists of {LIST}"
        )
    own = [r for kind in ("allow", "deny") for r in permissions.get(kind, []) if r.startswith(WEBFETCH)]
    own += [
        *network["allowedDomains"],
        *network.get("deniedDomains", []),
        *network.get("deniedDomainReasons", {}),
    ]
    if own:
        raise HarnessError(f"{TEMPLATE} holds the network rule {own[0]!r}; a host goes into {LIST}")
    allow, deny, allowed, denied, reasons = generate(merged(overlay))
    permissions["allow"] = [*permissions.get("allow", []), *allow]
    permissions["deny"] = [*permissions.get("deny", []), *deny]
    network["allowedDomains"] = allowed
    if denied:
        network["deniedDomains"] = denied
    if reasons:
        network["deniedDomainReasons"] = reasons
    return cfg
