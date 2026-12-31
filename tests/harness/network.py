"""The cases of `harness.network`: generation, precedence, fetch reachability, schema refusals,
frontend tables, missing overlay, `harness render`/`settings`/`install` integration."""

import json
import pathlib
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol, cast
from unittest import mock

from harness import REPO, HarnessError, frontends, jsonio, network
from harness import profile as profile_module
from harness.install_cases import Scratch
from harness.network import LIST, LISTS, TEMPLATE, WEBFETCH, apply, generate, merged, registrable

_read_network = cast("Callable[[str | pathlib.Path, bool], dict[str, Any]]", vars(network)["read"])

type Case = Callable[[Callable[[], object], str], None]
type Refused = Callable[[Callable[[], object]], str | None]


class _ClaudeAdapter(Protocol):
    NAME: str
    PROFILE: str | None

    def read_settings(self, path: pathlib.Path) -> dict[str, Any]: ...


class _Scratch(Protocol):
    tmp: pathlib.Path

    def fresh(self) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]: ...
    def run(
        self, base: pathlib.Path, *args: str, extra_env: dict[str, str] | None = None
    ) -> tuple[int | None, str]: ...
    def tail(self, text: str) -> str: ...
    @staticmethod
    def env(base: pathlib.Path) -> dict[str, str]: ...


@dataclass(frozen=True)
class _Ctx:
    harness_list: dict[str, Any]
    rendered_template: Callable[[], dict[str, Any]]
    rendered: Callable[[str], dict[str, Any]]
    base: dict[str, Any]
    missing: dict[str, Any]


# An overlay with a frontend table of three frontends, one of them empty.
FRONTEND_OVERLAY = (
    '[frontend.opencode]\nnetwork = ["*.example.org", "chat.example.net:8443", "localhost:8080"]\n'
    '[frontend.omp]\nnetwork = ["a.example.org"]\n'
    "[frontend.claude]\nnetwork = []\n"
)


def _net(cfg: dict[str, Any]) -> dict[str, Any]:
    return cast("dict[str, Any]", cfg["sandbox"]["network"])


def _fetch(cfg: dict[str, Any], kind: str) -> list[str]:
    return [r for r in cast("list[str]", cfg["permissions"][kind]) if r.startswith(WEBFETCH)]


def _listed(harness_list: dict[str, Any], key: str) -> list[str]:
    """The entries of `key` in the harness list."""
    return cast("list[str]", harness_list[key])


def _by_hand(**lists: list[str]) -> tuple[list[str], list[str], list[str], list[str], dict[str, str]]:
    """`generate` of the lists `lists`, each other list empty."""
    return generate({**{k: [] for k in LISTS}, "deny_reasons": {}, **lists})


def _generation_and_precedence_cases(case: Case, ctx: _Ctx) -> list[str]:
    harness_list, rendered_template, rendered, base, missing = (
        ctx.harness_list,
        ctx.rendered_template,
        ctx.rendered,
        ctx.base,
        ctx.missing,
    )
    # The harness list itself, and the template that keeps no host.
    template = cast("dict[str, Any]", jsonio.load(TEMPLATE))
    case(
        lambda: (
            not [r for k in ("allow", "deny") for r in template["permissions"][k] if r.startswith(WEBFETCH)]
            and _net(template) == {**_net(template), "allowedDomains": []}
            and "deniedDomains" not in _net(template)
        ),
        "the settings template holds no WebFetch(domain:…) rule and an empty allowedDomains",
    )
    case(
        lambda: (
            harness_list["deny"] == []
            and all(len(set(harness_list[k])) == len(harness_list[k]) for k in LISTS)
        ),
        "the harness list has no deny entry, and no entry twice",
    )
    absorbed_hosts = {
        "aaai.org",
        "acm.org",
        "aimspress.com",
        "aip.org",
        "anl.gov",
        "caltech.edu",
        "centre-mersenne.org",
        "colloquiam.com",
        "emilyriehl.github.io",
        "esaim-m2an.org",
        "frontiersin.org",
        "ieee.org",
        "ijcai.org",
        "jhu.edu",
        "jmlr.org",
        "mathnet.ru",
        "mdpi-res.com",
        "mlr.press",
        "nd.edu",
        "plos.org",
        "sciencedirectassets.com",
        "scipedia.com",
        "siam.org",
        "springer.com",
    }
    retained_subdomains = {
        "dl.acm.org",
        "pubs.aip.org",
        "ieeexplore.ieee.org",
        "epubs.siam.org",
        "link.springer.com",
    }
    allow_hosts = set(_listed(harness_list, "allow"))
    case(
        lambda: (
            absorbed_hosts <= allow_hosts
            and retained_subdomains <= allow_hosts
            and "tum.de" not in allow_hosts
            and "127.0.0.1:4173" not in allow_hosts
            and "127.0.0.1:4174" not in allow_hosts
        ),
        "settings/network.toml absorbs all 24 public hosts, keeps the 5 existing subdomains, and omits "
        "tum.de and local preview ports",
    )
    case(
        lambda: missing == base,
        "a missing overlay gives the harness list alone, as an empty overlay does",
    )

    # The generation of each list.
    allow = _fetch(base, "allow")
    case(
        lambda: (
            allow
            == [f"{WEBFETCH}{h})" for h in [*_listed(harness_list, "allow"), *_listed(harness_list, "fetch")]]
            and base["permissions"]["allow"] == [*rendered_template()["permissions"]["allow"], *allow]
        ),
        "each allow host, then each fetch host, is a WebFetch(domain:…) rule after the template's own "
        "allow rules",
    )
    case(
        lambda: (
            {"nature.com", "*.nature.com", "core.ac.uk", "*.core.ac.uk", "api.crossref.org"}
            <= set(_net(base)["allowedDomains"])
            and "*.api.crossref.org" not in _net(base)["allowedDomains"]
            and "*.ui.adsabs.harvard.edu" not in _net(base)["allowedDomains"]
        ),
        "an allow host that is its own registrable domain gives X and *.X to allowedDomains, core.ac.uk "
        "under its three-label suffix too; a host below its registrable domain gives itself alone",
    )
    case(
        lambda: (
            _net(base)["allowedDomains"][: len(harness_list["infrastructure"])]
            == harness_list["infrastructure"]
            and f"{WEBFETCH}api.anthropic.com)" not in allow
            and "*.github.io" in _net(base)["allowedDomains"]
        ),
        "each infrastructure entry is in allowedDomains exactly as written, first, and is no WebFetch rule",
    )
    case(
        lambda: (
            "deniedDomains" not in _net(base)
            and "deniedDomainReasons" not in _net(base)
            and _fetch(base, "deny") == []
        ),
        "with no deny entry, no deniedDomains, no deniedDomainReasons and no WebFetch deny",
    )
    denied = rendered(
        'deny = ["bad.example", "*.worse.example", "ssh.example:22", "*"]\n'
        '[deny_reasons]\n"bad.example" = "The host is retired."\n'
    )
    case(
        lambda: (
            _fetch(denied, "deny")
            == [f"{WEBFETCH}bad.example)", f"{WEBFETCH}*.worse.example)", f"{WEBFETCH}*)"]
            and denied["permissions"]["deny"][:-3] == base["permissions"]["deny"]
        ),
        "each deny entry without a port is a WebFetch deny after the template's own deny rules, `*` and "
        "`*.X` too; an entry with a port is none",
    )
    case(
        lambda: (
            _net(denied)["deniedDomains"] == ["bad.example", "*.worse.example", "ssh.example:22", "*"]
            and _net(denied)["deniedDomainReasons"] == {"bad.example": "The host is retired."}
        ),
        "each deny entry is in deniedDomains as written, and deny_reasons is deniedDomainReasons",
    )

    # The precedence of deny over allow and infrastructure, over the union of both files.
    one = rendered('deny = ["nature.com", "*.julialang.org"]\n')
    case(
        lambda: (
            f"{WEBFETCH}nature.com)" not in _fetch(one, "allow")
            and not {"nature.com", "*.nature.com"} & set(_net(one)["allowedDomains"])
            and f"{WEBFETCH}nature.com)" in _fetch(one, "deny")
        ),
        "an overlay deny of a harness allow host removes its WebFetch rule and both sandbox forms",
    )
    case(
        lambda: (
            not {
                "pkg.julialang.org",
                "*.pkg.julialang.org",
                "julialang-s3.julialang.org",
                "docs.julialang.org",
            }
            & set(_net(one)["allowedDomains"])
            and f"{WEBFETCH}docs.julialang.org)" not in _fetch(one, "allow")
            and "julialang.org" in _net(one)["allowedDomains"]
        ),
        "a deny of *.X removes each host and *. form below X, and keeps X itself",
    )
    mirrored = rendered('deny = ["*.nature.com"]\n')
    case(
        lambda: (
            f"{WEBFETCH}nature.com)" in _fetch(mirrored, "allow")
            and "nature.com" in _net(mirrored)["allowedDomains"]
            and "*.nature.com" not in _net(mirrored)["allowedDomains"]
        ),
        "a deny of *.X, with X in allow, keeps the WebFetch rule and X, and drops the mirror form *.X",
    )
    everything = rendered('deny = ["*"]\n')
    case(
        lambda: _fetch(everything, "allow") == [] and _net(everything)["allowedDomains"] == [],
        "a deny of * removes every allow and infrastructure host",
    )
    port = rendered('deny = ["github.com:22", "edge.example:1", "edge.example:65535"]\n')
    case(
        lambda: (
            f"{WEBFETCH}github.com)" in _fetch(port, "allow")
            and "github.com" in _net(port)["allowedDomains"]
            and _fetch(port, "deny") == []
            and _net(port)["deniedDomains"] == ["github.com:22", "edge.example:1", "edge.example:65535"]
        ),
        "a deny entry with a port leaves its host on the allow lists, accepts ports 1 and 65535, and has "
        "no WebFetch rule",
    )
    case(
        lambda: (
            isinstance(getattr(network, "LOWER_LABEL", None), str)
            and (lower_host := getattr(network, "LOWER_HOST", None)) is not None
            and all(
                lower_host.fullmatch(h) is not None
                for h in ("github.com", "localhost", "a", "a-b.c-d", "a--b.example", "0-9.x")
            )
            and all(
                lower_host.fullmatch(h) is None
                for h in (
                    "",
                    "foo-.example",
                    "example-",
                    "foo.bar-",
                    "-gh.example",
                    "a.-example",
                    "a..example",
                    "example.",
                    ".example",
                    "GitHub.com",
                    "a_b.example",
                    "example.org\n",
                )
            )
        ),
        "LOWER_LABEL and LOWER_HOST match lower-case host names and reject trailing hyphens and bad labels",
    )
    extra = rendered(
        'allow = ["library.example.org", "nature.com"]\ninfrastructure = ["*.mirror.example.org"]\n'
    )
    n_allow = len(_listed(harness_list, "allow"))
    n_infra = len(harness_list["infrastructure"])
    case(
        lambda: (
            _fetch(extra, "allow") == [*allow[:n_allow], f"{WEBFETCH}library.example.org)", *allow[n_allow:]]
            and _net(extra)["allowedDomains"]
            == [
                *_net(base)["allowedDomains"][:n_infra],
                "*.mirror.example.org",
                *_net(base)["allowedDomains"][n_infra:],
                "library.example.org",
            ]
        ),
        "an overlay adds its entries after the harness list's, and an entry of both files once",
    )
    return allow


def _fetch_cases(case: Case, refused: Refused, ctx: _Ctx, allow: list[str]) -> None:
    harness_list, rendered, base = ctx.harness_list, ctx.rendered, ctx.base
    kept = _by_hand(allow=["a.org"], fetch=["f.org"])
    case(
        lambda: kept[0] == [f"{WEBFETCH}a.org)", f"{WEBFETCH}f.org)"] and kept[2] == ["a.org", "*.a.org"],
        "a fetch host is a WebFetch(domain:…) rule after the allow rules, and neither X nor *.X in "
        "allowedDomains",
    )
    dropped = _by_hand(allow=["a.org"], fetch=["f.org"], deny=["f.org"])
    case(
        lambda: dropped[0] == [f"{WEBFETCH}a.org)"] and dropped[2] == ["a.org", "*.a.org"],
        "a deny entry that matches a fetch host removes its WebFetch(domain:…) rule",
    )
    fetched = rendered('fetch = ["f.example.org"]\n')
    case(
        lambda: (
            _fetch(fetched, "allow") == [*allow, f"{WEBFETCH}f.example.org)"]
            and not [d for d in _net(fetched)["allowedDomains"] if "f.example.org" in d]
        ),
        "an overlay fetch host is a WebFetch(domain:…) rule after every rule of the harness list, and "
        "names no allowedDomains entry",
    )

    def reachable(call: Callable[[], object], host: str, entry: str) -> bool:
        """Whether `call` exits 2 naming the fetch host `host` and the allowedDomains entry `entry`."""
        message = refused(call)
        return message is not None and f"fetch host {host!r}" in message and f"entry {entry!r}" in message

    case(
        lambda: reachable(
            lambda: _by_hand(fetch=["x.f.org"], infrastructure=["*.F.org"]), "x.f.org", "*.F.org"
        ),
        "a fetch host below an infrastructure entry *.X with X in capitals exits 2 naming both",
    )
    case(
        lambda: reachable(lambda: _by_hand(allow=["f.org"], fetch=["x.f.org"]), "x.f.org", "*.f.org"),
        "a fetch host below the *.X form of an allow host X exits 2 naming the *.X form",
    )
    case(
        lambda: reachable(lambda: rendered('fetch = ["github.com"]\n'), "github.com", "github.com"),
        "an overlay fetch of a harness allow host exits 2",
    )
    case(
        lambda: reachable(lambda: rendered('allow = ["ncatlab.org"]\n'), "ncatlab.org", "ncatlab.org"),
        "an overlay allow of a harness fetch host exits 2",
    )
    denied_below = _by_hand(allow=["f.org"], fetch=["x.f.org"], deny=["x.f.org"])
    case(
        lambda: denied_below[0] == [f"{WEBFETCH}f.org)"] and denied_below[2] == ["f.org", "*.f.org"],
        "a deny entry that removes a fetch host below an allow host X leaves X and *.X, and no exit",
    )
    narrowed = rendered('deny = ["*.stackexchange.com"]\n')
    case(
        lambda: (
            f"{WEBFETCH}math.stackexchange.com)" in allow
            and _fetch(narrowed, "allow") == [r for r in allow if r != f"{WEBFETCH}math.stackexchange.com)"]
        ),
        "an overlay deny of a harness fetch host removes its WebFetch(domain:…) rule and no other",
    )
    case(
        lambda: (
            bool(_listed(harness_list, "fetch"))
            and all(f"{WEBFETCH}{h})" in allow for h in _listed(harness_list, "fetch"))
            and not {
                form
                for h in [*_listed(harness_list, "fetch"), "archive.org"]
                for form in (h, "*." + h)
                if form in _net(base)["allowedDomains"]
            }
            and f"{WEBFETCH}archive.org)" not in allow
        ),
        "each fetch host of the harness list has its WebFetch(domain:…) rule and no allowedDomains form, "
        "and archive.org has neither",
    )
    case(
        lambda: (
            registrable("sub.mac.uk") == "mac.uk"
            and registrable("core.ac.uk") == "core.ac.uk"
            and registrable("www.core.ac.uk") == "core.ac.uk"
            and registrable("ac.uk") == "ac.uk"
            and registrable("mac.uk") == "mac.uk"
        ),
        "registrable matches multi-label suffixes only at a label boundary: sub.mac.uk -> mac.uk, "
        "core.ac.uk -> core.ac.uk",
    )


def _schema_refusal_cases(
    case: Case,
    refused: Refused,
    tmp: pathlib.Path,
    rendered: Callable[[str], dict[str, Any]],
) -> None:
    # Each exit 2 names the file and the key.
    for label, text, words in [
        ("an unknown key", 'ask = ["x.org"]\n', ["no key ask"]),
        ("an array that is a string", 'allow = "x.org"\n', ["allow is not an array"]),
        ("a non-string entry", "allow = [1]\n", ["allow holds 1"]),
        ("a URL with a scheme", 'allow = ["https://x.org"]\n', ["allow entry", "is a URL"]),
        ("a single-label allow host", 'allow = ["com"]\n', ["allow entry", "has no dot"]),
        ("a single-label fetch host", 'fetch = ["com"]\n', ["fetch entry", "has no dot"]),
        (
            "a single-label infrastructure host",
            'infrastructure = ["com"]\n',
            ["infrastructure entry", "has no dot"],
        ),
        (
            "a port with non-ASCII digits",
            'deny = ["x.org:\u0664\u0664\u0663"]\n',
            ["deny entry", "no port number"],
        ),
        ("a port with a leading zero", 'deny = ["x.org:080"]\n', ["deny entry", "no port number"]),
        ("a port of zero", 'deny = ["x.org:0"]\n', ["deny entry", "no port number"]),
        ("a port above 65535", 'deny = ["x.org:65536"]\n', ["deny entry", "no port number"]),
        (
            "a host label ending in a hyphen",
            'deny = ["foo-.example"]\n',
            ["deny entry", "is not a host name"],
        ),
        ("a host ending in a hyphen", 'deny = ["example-"]\n', ["deny entry", "is not a host name"]),
        ("a host with a path", 'infrastructure = ["x.org/a"]\n', ["infrastructure entry", "is a URL"]),
        ("a host with a query", 'deny = ["x.org?q=1"]\n', ["deny entry", "is a URL"]),
        ("a port in allow", 'allow = ["x.org:443"]\n', ["allow entry", "has a port"]),
        (
            "a port in infrastructure",
            'infrastructure = ["x.org:443"]\n',
            ["infrastructure entry", "has a port"],
        ),
        ("a colon with no port number", 'deny = ["x.org:ssh"]\n', ["deny entry", "no port number"]),
        ("* in infrastructure", 'infrastructure = ["*"]\n', ["infrastructure entry", "every host"]),
        (
            "*. in allow",
            'allow = ["*.x.org"]\n',
            ["allow entry", "is a wildcard", "'x.org'", "sandbox list"],
        ),
        ("*. in fetch", 'fetch = ["*.f.org"]\n', ["fetch entry", "is a wildcard", "'f.org'"]),
        ("a URL in fetch", 'fetch = ["https://f.org"]\n', ["fetch entry", "is a URL"]),
        ("a port in fetch", 'fetch = ["f.org:443"]\n', ["fetch entry", "has a port"]),
        ("* in fetch", 'fetch = ["*"]\n', ["fetch entry", "every host"]),
        (
            "a host in fetch and allow",
            'allow = ["f.org"]\nfetch = ["f.org"]\n',
            ["'f.org' is in both fetch and allow"],
        ),
        (
            "a host in fetch and infrastructure",
            'infrastructure = ["f.org"]\nfetch = ["f.org"]\n',
            ["'f.org' is in both fetch and infrastructure"],
        ),
        (
            "a host in fetch and deny",
            'fetch = ["f.org"]\ndeny = ["f.org"]\n',
            ["'f.org' is in both fetch and deny"],
        ),
        ("no host name", 'deny = ["x..org"]\n', ["deny entry", "is not a host name"]),
        ("a host in allow and deny", 'allow = ["x.org"]\ndeny = ["x.org"]\n', ["in both allow and deny"]),
        (
            "a host in infrastructure and deny",
            'infrastructure = ["x.org"]\ndeny = ["x.org"]\n',
            ["in both infrastructure and deny"],
        ),
        ("deny_reasons that is no table", 'deny_reasons = "x"\n', ["deny_reasons is not a table"]),
        (
            "an empty reason",
            'deny = ["x.org"]\n[deny_reasons]\n"x.org" = ""\n',
            ["deny_reasons", "not a non-empty string"],
        ),
        (
            "a reason for no deny entry",
            'deny = ["x.org"]\n[deny_reasons]\n"y.org" = "No."\n',
            ["deny_reasons key 'y.org'", "is no deny entry"],
        ),
        ("text that is not TOML", "allow = [\n", ["is not TOML"]),
    ]:
        message = refused(lambda: rendered(text))
        case(
            lambda: (
                message is not None
                and str(tmp / "network.toml") in message
                and all(w in message for w in words)
            ),
            f"an overlay with {label} exits 2 and names the file and the key: {message!r}",
        )


def _subcommand_cases(
    check: Callable[[object, str], None],
    case: Case,
    refused: Refused,
    tmp: pathlib.Path,
    rendered_template: Callable[[], dict[str, Any]],
) -> None:
    edits: list[tuple[str, Callable[[dict[str, Any]], object]]] = [
        ("a WebFetch(domain:…) rule", lambda c: c["permissions"]["allow"].append(f"{WEBFETCH}x.org)")),
        ("an allowedDomains entry", lambda c: _net(c)["allowedDomains"].append("x.org")),
        ("no allowedDomains", lambda c: _net(c).pop("allowedDomains")),
    ]
    for label, edit in edits:
        cfg = rendered_template()
        edit(cfg)
        message = refused(lambda: apply(cfg, tmp / "absent.toml"))
        case(
            lambda: message is not None and str(TEMPLATE) in message,
            f"a settings template with {label} exits 2 and names the template: {message!r}",
        )

    # The subcommands that render the template: `harness render`, and `harness settings` through
    # read_settings. A bad overlay exits 2 with one line.
    scratch = cast("_Scratch", Scratch(check, tmp / "scratch"))
    scratch.tmp.mkdir()
    home, _, _ = scratch.fresh()
    (home / "network.toml").write_text('allow = ["library.example.org"]\ndeny = ["bad.example"]\n')
    p = subprocess.run(
        [
            sys.executable,
            str(REPO / "bin" / "harness"),
            "--profile",
            str(home / "profile.toml"),
            "render",
            str(TEMPLATE),
        ],
        capture_output=True,
        text=True,
        env=scratch.env(home),
        check=False,
        timeout=60,
    )
    out = cast("dict[str, Any]", jsonio.loads(p.stdout, where="harness render")) if p.returncode == 0 else {}
    case(
        lambda: (
            f"{WEBFETCH}library.example.org)" in _fetch(out, "allow")
            and _net(out)["deniedDomains"] == ["bad.example"]
        ),
        f"`harness render` of the settings template generates the network rules with the overlay: "
        f"{p.returncode}",
    )
    # An adapter module whose PROFILE the case sets and restores.
    claude = cast("_ClaudeAdapter", frontends.adapter("claude"))
    saved, claude.PROFILE = claude.PROFILE, str(home / "profile.toml")
    try:
        cfg = claude.read_settings(TEMPLATE)
    finally:
        claude.PROFILE = saved
    case(
        lambda: (
            f"{WEBFETCH}library.example.org)" in _fetch(cfg, "allow")
            and _net(cfg)["deniedDomains"] == ["bad.example"]
        ),
        "`harness settings` reads the settings template with the generated network rules",
    )
    (home / "network.toml").write_text('allow = ["https://x.org"]\n')
    p = subprocess.run(
        [
            sys.executable,
            str(REPO / "bin" / "harness"),
            "--profile",
            str(home / "profile.toml"),
            "render",
            str(TEMPLATE),
        ],
        capture_output=True,
        text=True,
        env=scratch.env(home),
        check=False,
        timeout=60,
    )
    case(
        lambda: (
            p.returncode == 2
            and len(p.stderr.strip().splitlines()) == 1
            and str(home / "network.toml") in p.stderr
            and "Traceback" not in p.stderr
        ),
        f"`harness render` with a bad overlay exits 2 with one line that names it: {p.returncode}, "
        f"{p.stderr.strip()[-200:]!r}",
    )

    # `harness install`: an overlay with allow, infrastructure and deny entries changes the Claude
    # Code settings and leaves every file of OpenCode and oh-my-pi as it is.
    def install_with(text: str | None) -> tuple[int | None, str, dict[str, bytes], dict[str, Any]]:
        base_dir, claude_dir, _ = scratch.fresh()
        if text is not None:
            (base_dir / "network.toml").write_text(text)
        code, output = scratch.run(base_dir, "--apply")
        # A file names its scratch HOME, which differs from one install to the next.
        files = {
            str(path.relative_to(base_dir)): path.read_bytes().replace(str(base_dir).encode(), b"BASE")
            for root in ("opencode", "omp")
            for path in sorted((base_dir / root).rglob("*"))
            if path.is_file()
        }
        return code, output, files, cast("dict[str, Any]", jsonio.load(claude_dir / "settings.json"))

    plain = install_with(None)
    changed = install_with(
        'allow = ["library.example.org"]\ninfrastructure = ["mirror.example.org"]\n'
        'deny = ["github.com", "*.example.net", "ssh.example:22"]\n'
        '[deny_reasons]\n"github.com" = "Not here."\n'
    )
    case(
        lambda: plain[0] == 0 and changed[0] == 0 and plain[2] and plain[2] == changed[2],
        f"`harness install --apply` writes the same OpenCode and oh-my-pi files with an overlay deny: "
        f"{plain[0]}, {changed[0]}, {len(plain[2])} files, {scratch.tail(plain[1] + changed[1])}",
    )
    case(
        lambda: (
            plain[0] == 0
            and (tabled := install_with(FRONTEND_OVERLAY))[0] == 0
            and plain[2]
            and plain[2] == tabled[2]
        ),
        "`harness install --apply` writes the same OpenCode and oh-my-pi files with frontend tables",
    )
    case(
        lambda: (
            f"{WEBFETCH}github.com)" in _fetch(changed[3], "deny")
            and _net(changed[3])["deniedDomainReasons"] == {"github.com": "Not here."}
            and "deniedDomains" not in _net(plain[3])
        ),
        "`harness install --apply` writes the overlay's deny into the Claude Code settings alone",
    )


def frontend_cases(
    case: Case,
    refused: Refused,
    overlay: Callable[[str, str], pathlib.Path],
    rendered: Callable[[str], dict[str, Any]],
) -> None:
    """The table `frontend` of the overlay: the Claude Code settings that it leaves as they are,
    the tables that `merged` returns, each form of the grammar that it takes, and each exit 2 with
    the file and the key; and a frontend table in the harness list, which exits 2. `overlay` and
    `rendered` write their file in one scratch directory, `rendered` as network.toml."""
    base = rendered("")
    tmp = overlay("", "network.toml").parent

    def written(text: str) -> pathlib.Path:
        return overlay(text, "frontend.toml")

    def names(text: str, words: list[str]) -> bool:
        """Whether the overlay `text` exits 2 with a message that names the file and `words`."""
        message = refused(lambda: rendered(text))
        return (
            message is not None and str(tmp / "network.toml") in message and all(w in message for w in words)
        )

    case(
        lambda: rendered(FRONTEND_OVERLAY) == base,
        "an overlay with frontend tables renders the same Claude Code settings as no overlay",
    )
    case(
        lambda: (
            merged(written(FRONTEND_OVERLAY))["frontend"]
            == {
                "opencode": ("*.example.org", "chat.example.net:8443", "localhost:8080"),
                "omp": ("a.example.org",),
                "claude": (),
            }
            and merged(tmp / "absent.toml")["frontend"] == {}
            and merged(written("[frontend.omp]\n"))["frontend"] == {"omp": ()}
        ),
        "merged returns the overlay's frontend tables, a table without network as (), and {} for a "
        "missing overlay",
    )
    forms = [
        "localhost",
        "localhost:8080",
        "*.example.org",
        "a.example.org:65535",
        "127.0.0.1:1",
        "A.Example.ORG",
    ]
    case(
        lambda: (
            merged(written(f"[frontend.omp]\nnetwork = {json.dumps(forms)}\n"))["frontend"]
            == {"omp": tuple(forms)}
        ),
        f"a frontend table takes each form of the grammar, its case as written: {forms}",
    )
    net = "frontend.opencode.network"
    for label, text, words in [
        (
            "an unknown frontend cursor",
            '[frontend.cursor]\nnetwork = ["x.example.org"]\n',
            ["frontend.cursor"],
        ),
        (
            "a key allow in a frontend table",
            '[frontend.opencode]\nallow = ["x.example.org"]\n',
            ["frontend.opencode.allow"],
        ),
        ("a frontend that is no table", "[frontend]\nopencode = 1\n", ["frontend.opencode is not a table"]),
        ("a frontend that is a list", 'frontend = ["x.example.org"]\n', ["frontend is not a table"]),
        (
            "a network that is a string",
            '[frontend.opencode]\nnetwork = "x.example.org"\n',
            [net, "not an array"],
        ),
        ("an entry 1", "[frontend.opencode]\nnetwork = [1]\n", [net, "not a string"]),
        *(
            (f"an entry {entry}", f'[frontend.opencode]\nnetwork = ["{entry}"]\n', [net, repr(entry)])
            for entry in [
                "*",
                "*.org",
                "https://x.example.org",
                "x.example.org/v1",
                "intranet",
                "x.example.org:0",
                "x.example.org:08080",
                "x.example.org:65536",
                "x.example.org:",
                "x.example.org:http",
                "[::1]:8080",
                "::1",
                "x..example.org",
                "*.*.example.org",
            ]
        ),
        (
            "a host in deny and in a frontend table",
            'deny = ["x.example.org"]\n[frontend.omp]\nnetwork = ["x.example.org"]\n',
            ["'x.example.org'", "frontend.omp.network", "deny"],
        ),
        (
            "the host of a frontend entry with a port in deny",
            'deny = ["x.example.org"]\n[frontend.omp]\nnetwork = ["x.example.org:8443"]\n',
            ["'x.example.org'", "frontend.omp.network", "deny"],
        ),
        (
            "a frontend entry with a port in deny as written",
            'deny = ["a.example.org:8443"]\n[frontend.omp]\nnetwork = ["a.example.org:8443"]\n',
            ["'a.example.org:8443'", "frontend.omp.network", "deny"],
        ),
    ]:
        case(
            lambda text=text, words=words: names(text, words),
            f"an overlay with {label} exits 2 and names the file and {words}",
        )
    case(
        lambda: (
            refused(
                lambda: rendered('deny = ["x.example.org:22"]\n[frontend.omp]\nnetwork = ["x.example.org"]\n')
            )
            is None
        ),
        "a deny entry with a port and its host in a frontend table of the same file are no conflict",
    )
    harness_list = tmp / "harness-list.toml"
    harness_list.write_text(LIST.read_text() + '\n[frontend.opencode]\nnetwork = ["x.example.org"]\n')
    with mock.patch.object(network, "LIST", harness_list):
        message = refused(lambda: merged(tmp / "absent.toml"))
    case(
        lambda: message is not None and str(harness_list) in message and "frontend" in message,
        f"a frontend table in the harness list exits 2 and names the file: {message!r}",
    )


def selftest() -> tuple[int, int]:
    """The generation, the precedence, each exit 2, the missing overlay, and the other frontends'
    output, which no network list changes: (number of cases, number wrong)."""
    n = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal n, wrong
        n += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  network: {label}")

    def case(fn: Callable[[], object], label: str) -> None:
        try:
            ok: object = fn()
        except (HarnessError, KeyError, IndexError, ValueError, TypeError, OSError, AttributeError) as e:
            ok, label = False, f"{label}; raised {type(e).__name__}: {e}"
        check(ok, label)

    def refused(call: Callable[[], object]) -> str | None:
        """The message of the HarnessError that `call` raises, or None."""
        try:
            call()
        except HarnessError as e:
            return str(e)
        return None

    with tempfile.TemporaryDirectory() as raw_tmp:
        tmp = pathlib.Path(raw_tmp)
        missing_ok = False
        harness_list = _read_network(LIST, missing_ok)
        dummy = profile_module.load(profile_module.DUMMY)

        def overlay(text: str, name: str = "network.toml") -> pathlib.Path:
            path = tmp / name
            path.write_text(text)
            return path

        def rendered_template() -> dict[str, Any]:
            """The template rendered with the dummy profile."""
            return cast(
                "dict[str, Any]",
                jsonio.loads(profile_module.render_file(TEMPLATE, dummy), where=str(TEMPLATE)),
            )

        def rendered(text: str) -> dict[str, Any]:
            """The template rendered with the dummy profile and the overlay `text`."""
            return apply(rendered_template(), overlay(text))

        base = rendered("")
        missing = apply(rendered_template(), tmp / "absent.toml")
        ctx = _Ctx(harness_list, rendered_template, rendered, base, missing)
        allow = _generation_and_precedence_cases(case, ctx)
        _fetch_cases(case, refused, ctx, allow)
        _schema_refusal_cases(case, refused, tmp, rendered)
        frontend_cases(case, refused, overlay, rendered)
        _subcommand_cases(check, case, refused, tmp, rendered_template)
    return n, wrong
