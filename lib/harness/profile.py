"""The private profile, and the render of a harness template with it.

    harness render TEMPLATE    # print the rendered text
    harness get KEY            # print a profile value, one line per item
    harness leaks              # the repository and its renders hold no private string
    harness leaks --commits F  # nor does a line that a commit of F adds or its message, one SHA per line
    harness test profile       # the cases in tests/harness/profile.py

The profile is a TOML file of every value that names a person, an institution or a machine:
`harness --profile F`, else $RESEARCH_HARNESS_PROFILE, else ~/.config/research-harness/profile.toml.
`examples/profile.toml` is a dummy that shows every key. `load` gives a `Profile`, a frozen
dataclass. The keys of REQUIRED must be there, and every key is one of REQUIRED or OPTIONAL, of
its type, a required list is not empty, each `org` entry is a GitHub account name, each
`gitlab_org` entry is a `<host>/<group>`, and the
`claude_remote` URL, which `harness setup` clones into ~/.claude, starts with `https://` or
`git@`, and `cuda_memory_limit`, "0" without the key, is a size such as `80GiB` or `0`; any other
profile exits 2 with one line that names the file, the key and, but for an
unknown key, the type or the entry, and a retired key with the step that replaces it
(`checked`). `home` is optional: the running user's home directory without it. A string value
that is `~` or starts with `~/`, an item of a list too, means `home` (`expand_home`).

The model tables load into frozen dataclasses too: `read_models` checks the shape and the types of
every table, refuses a table or a key that no frontend reads, and gives `Models`; `model_tables`
gives one frontend's `ModelTables`. Every table is optional and empty without it; an adapter
refuses one that its frontend needs.

A placeholder is `{name}`: lower case, digits and `_`, no colon, so OpenCode's `{env:…}` and
`{file:…}` pass through. `name` is a key of the values that the template renders with: the
profile's (`context`), or a case's own mapping. A string value substitutes. A list value
repeats what holds it, once per item in profile order, and removes it for an empty list: in a
parsed JSON list (`render_data`) the string element, in text (`render_text`) the line, which must
then end in a comma. A table value renders in text only, on a line that holds the placeholder
alone: the members of a JSON object, at that line's indentation, with no comma after the last.
More than one list placeholder in one element or line is an error, and so is
a placeholder that the profile does not define: a template that renders with a hole in it is a
grant or a deny that silently matches nothing; an optional string that the profile leaves unset
is no value (`values`). The render-only `providers` is no key of the profile: `harness install`
fills it from providers.toml, and `render` and `leaks` give it as {}, so that the template renders
no provider (`context`). `autocommit_branch` is never missing: without it, `load` gives `main` on
the machine whose short host name is `template_host` or without `template_host`, and
`memory/<short host name>` on every other (`branch_default`). Nor is `cuda_memory_limit`: it is
"0" without the key.
The optional table `[setup]` holds the choices of this machine (`setup_table`): `frontends`, the
frontends whose layers `harness install` installs, and `components`, of which `julia` makes
`harness install` install the Julia environment; both are required in the table, each a list of
distinct names of FRONTENDS and of COMPONENTS. `develop`, optional, is true or false, false without
it: with true, `harness install --apply` adds the `dev` group of uv.lock to the Python environment.
Without the table, every frontend and every component is chosen and `develop` is false. Any other
value, an unknown name and a repeated one exit 2, and so does a `develop` at the top level, with
the step that moves it into `[setup]`.
`render` of the settings template also generates its network rules from `settings/network.toml`
and the overlay `network.toml` beside the profile (`network.py`). `render` of `sandbox/<job>.sb`,
a path that names no file, prints the Seatbelt profile of the job `kaimon` or `julia-update`, with
the profile's `home` and `harness` (`jobsandbox.py`).

`leaks` also searches the repository, not the renders, for a name of the research tree: every
directory below a `repository_roots` entry, read when it runs, and every `org` entry. It matches
a whole word, as `git grep -w` does. The repository's own `owner/name`, from its `origin` URL,
and the host of its GitHub Pages site, `owner.github.io`, are the allowed occurrences. With
`--commits F` it also searches, for both, the paths and the lines that each commit of F adds
(`git show --format= --text -U0`), so a leak that a later commit removes or renames away is still
a hit, and the message of each commit (`git show -s --format=%B`,
the subject and the body, trailers too), a hit at `<sha12> message:<n>` with `n` from 1; gitleaks
reads no message. The author, the committer, a tag message and `git notes` are not searched. The
pre-push hook passes the commits that a push sends.
"""

import argparse
import dataclasses
import json
import os
import pathlib
import re
import socket
import subprocess
import sys
import tomllib
import types
from collections.abc import Mapping, Sequence
from typing import Any, Literal, cast

from . import REPO, HarnessError, fmt, frontends, frontmatter, jobsandbox, jsonio, network

DEFAULT = pathlib.Path.home() / ".config" / "research-harness" / "profile.toml"
DUMMY = REPO / "examples" / "profile.toml"
# A home directory of the dummy that is not the running user's: `leaks` renders the templates
# with the dummy under it, because the user's `leak` list names the running user's home, and the
# scratch profiles of the install cases set it.
DUMMY_HOME = "/home/example"
# The host name under which `leaks` renders the dummy, for the same reason: the dummy's
# `autocommit_branch` names the host, and the user's `leak` list may name the running one.
DUMMY_HOST = "example-other"

PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]*)\}")
# A line that holds one placeholder alone, after its indentation.
ALONE = re.compile(r"( *)\{([a-z][a-z0-9_]*)\}\n?")

# The templates that `leaks` renders with the dummy profile, relative to the repository, with
# the TEMPLATES of each adapter.
TEMPLATES = [
    "settings/settings.proposal.json",
    "launchagents/kaimon.plist",
    "launchagents/julia-update.plist",
    "launchagents/claude-autocommit.plist",
    "systemd/kaimon.service",
    "systemd/julia-update.service",
    "systemd/julia-update.timer",
    "systemd/claude-autocommit.service",
    "systemd/claude-autocommit.timer",
    "launchagents/worktree-sweep.plist",
    "systemd/worktree-sweep.service",
    "systemd/worktree-sweep.timer",
]


# The components that `[setup]` can choose. `harness install` reads `julia` and `lean`, and
# `harness setup` installs the tools of each.
COMPONENTS = ("julia", "lean", "rtk", "jq", "jobs", "dotfiles")


@dataclasses.dataclass(frozen=True, slots=True)
class Setup:
    """The `[setup]` table of the profile, as `setup_table` gives it: the chosen frontends and
    components, each a tuple in the order of the profile, and `develop`. The defaults are those of
    a profile without the table: every frontend of FRONTENDS, every component of COMPONENTS, and
    `develop` false."""

    frontends: tuple[str, ...] = frontends.FRONTENDS
    components: tuple[str, ...] = COMPONENTS
    develop: bool = False


@dataclasses.dataclass(frozen=True, slots=True)
class Profile:
    """The profile, as `load` gives it: every value with `~` expanded. A list is a tuple. Without
    its key, `home`, `harness` and `autocommit_branch` have the values that `load` gives,
    `template_host`, `launchd_prefix`, `claude_remote` and `lean_project` are "",
    `cuda_memory_limit` is "0", no limit, `setup` is `Setup()`, and an optional list is ()."""

    home: str
    harness: str
    memory_project: str
    tree_agents: str
    org: tuple[str, ...]
    repository_roots: tuple[str, ...]
    leak: tuple[str, ...]
    autocommit_branch: str
    template_host: str = ""
    launchd_prefix: str = ""
    claude_remote: str = ""
    lean_project: str = ""
    cuda_memory_limit: str = "0"
    setup: Setup = dataclasses.field(default_factory=Setup)
    gitlab_org: tuple[str, ...] = ()
    docs_exceptions: tuple[str, ...] = ()
    docs_additions: tuple[str, ...] = ()
    protected_dir: tuple[str, ...] = ()
    dependents_bases: tuple[str, ...] = ()


# The words of the expected type in a refusal.
STRING, LIST, NONEMPTY, BOOL = "a string", "a list of strings", "a non-empty list of strings", "true or false"
TABLE = "a table"
# The keys of the profile, each with its type. A required list holds one item or more.
REQUIRED = {
    "memory_project": STRING,
    "tree_agents": STRING,
    "org": NONEMPTY,
    "repository_roots": NONEMPTY,
    "leak": NONEMPTY,
}
OPTIONAL = {
    "home": STRING,
    "harness": STRING,
    "template_host": STRING,
    "autocommit_branch": STRING,
    "launchd_prefix": STRING,
    "claude_remote": STRING,
    "lean_project": STRING,
    "cuda_memory_limit": STRING,
    "setup": TABLE,
    "gitlab_org": LIST,
    "docs_exceptions": LIST,
    "docs_additions": LIST,
    "protected_dir": LIST,
    "dependents_bases": LIST,
}
# A GitHub account or organisation name, an entry of `org`: letters, digits and single hyphens,
# 1 to 39 characters, not starting or ending with a hyphen.
GITHUB_NAME = re.compile(r"(?=.{1,39}\Z)[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
# An entry of `gitlab_org`, `<host>/<group>` or `<host>/<group>/<subgroup>`: a host name, then
# segments of letters, digits, `.`, `_` and `-`, none of them `.` or `..`.
GITLAB_GROUP = re.compile(r"[A-Za-z0-9.-]+(?:/(?!\.\.?(?:/|\Z))[A-Za-z0-9._-]+)+")
# The starts of a `claude_remote` URL, the remote that `harness setup` clones into ~/.claude.
REMOTE_STARTS = ("https://", "git@")
# A `cuda_memory_limit`: a number with a unit that CUDA.jl reads in JULIA_CUDA_HARD_MEMORY_LIMIT, or
# `0`, which it reads as no limit. Two more forms that CUDA.jl reads are refused: `50%`, because a
# `%` starts a specifier in a systemd unit, and `80`, which is 80 bytes and most likely a mistake.
MEMORY_LIMIT = re.compile(r"0|[0-9]+(?:\.[0-9]+)?(?:[KMG]iB|[kMG]B)")
# The keys of `[setup]`, each with its type; `develop` is the one optional key.
SETUP_KEYS = {"frontends": LIST, "components": LIST, "develop": BOOL}

# A value of a template's placeholder: a string, a list of strings, or a table, which renders as
# the members of a JSON object.
type Value = str | list[str] | Mapping[str, object]
# The values that a template renders with, by name: a profile's (`context`), or a case's own.
type Context = Mapping[str, Value]


def location(path: str | os.PathLike[str] | None = None) -> pathlib.Path:
    """The path of the profile: `path`, else the environment's, else the default path."""
    return pathlib.Path(path or os.environ.get("RESEARCH_HARNESS_PROFILE") or DEFAULT)


def load(
    path: str | os.PathLike[str] | None = None, home: str | None = None, host: str | None = None
) -> Profile:
    """The profile at `path`, else the environment's, else the default path, checked against the
    keys of REQUIRED and OPTIONAL (`checked`), with `~` expanded (`expand_home`) and
    `autocommit_branch` set (`branch_default`); `home` is the home directory of a profile that
    names none, the running user's by default, and `host` the host name, the running machine's by
    default. `harness` is this checkout without the key."""
    path = location(path)
    if not path.is_file():
        raise HarnessError(f"no profile at {path} — copy examples/profile.toml there and fill it in")
    try:
        data = tomllib.loads(path.read_bytes().decode("utf-8"))
    except UnicodeDecodeError:
        raise HarnessError(f"{path} is not UTF-8") from None
    except tomllib.TOMLDecodeError as e:
        raise HarnessError(f"{path} is not TOML: {e}") from None
    strings, lists, setup = checked(data, path)
    strings, lists = expand_home(strings, lists, path, home)
    return Profile(
        home=strings["home"],
        harness=strings.get("harness", str(REPO)),
        memory_project=strings["memory_project"],
        tree_agents=strings["tree_agents"],
        org=lists["org"],
        repository_roots=lists["repository_roots"],
        leak=lists["leak"],
        autocommit_branch=branch_default(strings, path, host),
        template_host=strings.get("template_host", ""),
        launchd_prefix=strings.get("launchd_prefix", ""),
        claude_remote=strings.get("claude_remote", ""),
        lean_project=strings.get("lean_project", ""),
        cuda_memory_limit=strings.get("cuda_memory_limit", "0"),
        setup=setup,
        gitlab_org=lists.get("gitlab_org", ()),
        docs_exceptions=lists.get("docs_exceptions", ()),
        docs_additions=lists.get("docs_additions", ()),
        protected_dir=lists.get("protected_dir", ()),
        dependents_bases=lists.get("dependents_bases", ()),
    )


def checked(
    data: dict[str, Any], path: pathlib.Path
) -> tuple[dict[str, str], dict[str, tuple[str, ...]], Setup]:
    """The strings, the lists and the `[setup]` table (`setup_table`) of `data`, the parsed profile
    at `path`. A retired key exits 2 with the step that replaces it; then an unknown key, a table
    other than `[setup]` among them, a missing key of REQUIRED, a value that is not of its key's
    type and an empty list of REQUIRED, each naming `path`, the key and, but for an unknown key,
    the type; then an `org` entry that is no GitHub account name (GITHUB_NAME), a `gitlab_org` entry
    that is no GITLAB_GROUP, a `claude_remote` that starts with neither of REMOTE_STARTS, and a
    `cuda_memory_limit` that is no MEMORY_LIMIT, each naming it."""
    if "develop" in data:
        raise HarnessError(
            f"{path}: the top-level key `develop` is retired: move the line `develop = …` into the "
            "[setup] table at the end of the profile, as examples/profile.toml shows"
        )
    if "extra_domain" in data:
        raise HarnessError(
            f"{path}: the profile key extra_domain is retired: move its hosts into the allow array of "
            f"{path.parent / 'network.toml'} and remove the key"
        )
    if old := [k for k in ("opencode_providers", "omp_providers") if k in data]:
        raise HarnessError(
            f"{path}: the profile holds {', '.join(old)}, which {path.parent / 'providers.toml'} "
            "replaces: write each provider once there, as examples/providers.toml shows, and remove "
            "the key from the profile"
        )
    if unknown := [k for k in data if k not in REQUIRED and k not in OPTIONAL]:
        raise HarnessError(
            f"{path}: {', '.join(f'`{k}`' for k in unknown)} is no key of the profile; "
            "examples/profile.toml shows every key"
        )
    if missing := [k for k in REQUIRED if k not in data]:
        raise HarnessError(
            f"{path}: the profile has no "
            + ", ".join(f"`{k}`, {REQUIRED[k]}" for k in missing)
            + "; examples/profile.toml shows it"
        )
    strings: dict[str, str] = {}
    lists: dict[str, tuple[str, ...]] = {}
    setup = Setup()
    for key, v in data.items():
        kind = REQUIRED.get(key) or OPTIONAL[key]
        if kind == STRING and isinstance(v, str):
            strings[key] = v
        elif kind == TABLE and isinstance(v, dict):
            setup = setup_table(cast("dict[str, object]", v), path)
        elif kind in (LIST, NONEMPTY) and isinstance(v, list):
            items = cast("list[object]", v)
            if not all(isinstance(x, str) for x in items) or (kind == NONEMPTY and not items):
                raise HarnessError(f"{path}: `{key}` is {v!r}, not {kind}")
            lists[key] = tuple(cast("list[str]", items))
        else:
            raise HarnessError(f"{path}: `{key}` is {v!r}, not {kind}")
    if bad := [x for x in lists["org"] if not GITHUB_NAME.fullmatch(x)]:
        raise HarnessError(
            f"{path}: `org` names {', '.join(map(repr, bad))}, which is no GitHub account name: letters, "
            "digits and single hyphens, 1 to 39 characters, not starting or ending with a hyphen"
        )
    checked_groups(lists.get("gitlab_org", ()), path)
    checked_remote(strings.get("claude_remote"), path)
    checked_limit(strings.get("cuda_memory_limit"), path)
    return strings, lists, setup


def checked_groups(groups: tuple[str, ...], path: pathlib.Path) -> None:
    """An entry of the `gitlab_org` list `groups` of the profile at `path` that is no GITLAB_GROUP
    exits 2, naming it."""
    if bad := [x for x in groups if not GITLAB_GROUP.fullmatch(x)]:
        raise HarnessError(
            f"{path}: `gitlab_org` names {', '.join(map(repr, bad))}, which is no <host>/<group>, such as "
            "git.example.org/example-group"
        )


def checked_remote(url: str | None, path: pathlib.Path) -> None:
    """A `claude_remote` `url` of the profile at `path` that starts with neither of REMOTE_STARTS
    exits 2, naming it; None, a profile without the key, passes."""
    if url is not None and not url.startswith(REMOTE_STARTS):
        raise HarnessError(
            f"{path}: `claude_remote` is {url!r}, not a URL that starts with " + " or ".join(REMOTE_STARTS)
        )


def checked_limit(limit: str | None, path: pathlib.Path) -> None:
    """A `cuda_memory_limit` `limit` of the profile at `path` that is no MEMORY_LIMIT exits 2, naming
    it; None, a profile without the key, passes."""
    if limit is not None and not MEMORY_LIMIT.fullmatch(limit):
        raise HarnessError(
            f"{path}: `cuda_memory_limit` is {limit!r}, not a size such as '80GiB', a number with one of "
            "the units KiB, MiB, GiB, kB, MB and GB, or '0' for no limit"
        )


def setup_table(table: Mapping[str, object], path: pathlib.Path) -> Setup:
    """The `[setup]` table `table` of the profile at `path`, as a Setup. `frontends` and
    `components` are required, `develop` is optional. A key that is no key of SETUP_KEYS, a missing
    required key, a value that is not of its key's type, a name that is not one of FRONTENDS or of
    COMPONENTS and a name that the list repeats exit 2, each naming `path`, `[setup]` and the key
    or the name."""
    if unknown := [k for k in table if k not in SETUP_KEYS]:
        raise HarnessError(
            f"{path}: {', '.join(f'`{k}`' for k in unknown)} is no key of [setup]; "
            "examples/profile.toml shows every key"
        )
    if missing := [k for k in ("frontends", "components") if k not in table]:
        raise HarnessError(
            f"{path}: [setup] has no "
            + ", ".join(f"`{k}`, {SETUP_KEYS[k]}" for k in missing)
            + "; examples/profile.toml shows it"
        )
    develop = table.get("develop", False)
    if not isinstance(develop, bool):
        raise HarnessError(f"{path}: `develop` of [setup] is {develop!r}, not {BOOL}")
    return Setup(
        frontends=setup_names(table["frontends"], "frontends", frontends.FRONTENDS, path),
        components=setup_names(table["components"], "components", COMPONENTS, path),
        develop=develop,
    )


def setup_names(value: object, key: str, known: tuple[str, ...], path: pathlib.Path) -> tuple[str, ...]:
    """The list `value` of the key `key` of `[setup]` in the profile at `path`, as a tuple: each
    item a name of `known`, and none twice; any other value exits 2, naming the key and the name."""
    if not isinstance(value, list):
        raise HarnessError(f"{path}: `{key}` of [setup] is {value!r}, not {LIST}")
    items = cast("list[object]", value)
    names = tuple(x for x in items if isinstance(x, str))
    if len(names) != len(items):
        raise HarnessError(f"{path}: `{key}` of [setup] is {value!r}, not {LIST}")
    if unknown := [x for x in names if x not in known]:
        raise HarnessError(
            f"{path}: `{key}` of [setup] names {', '.join(map(repr, unknown))}, which is not one of "
            f"{', '.join(known)}"
        )
    if repeated := sorted({x for x in names if names.count(x) > 1}):
        raise HarnessError(
            f"{path}: `{key}` of [setup] names {', '.join(map(repr, repeated))} more than once"
        )
    return names


def branch_default(strings: Mapping[str, str], path: pathlib.Path, host: str | None = None) -> str:
    """The `autocommit_branch` of the profile's `strings`: its own, else `main` without
    `template_host` or on the machine whose short host name is `template_host`, else
    `memory/<short host name>`. The short host name is `host`, else `socket.gethostname()`, up to
    its first `.`, as `hostname -s` prints it; it compares exactly, and an empty one gives `main`.
    So one profile works unedited on every machine. A `template_host` that is not a short host
    name, a string that is not empty and holds no `.`, exits 2."""
    template = strings.get("template_host")
    if template is not None and (not template or "." in template):
        raise HarnessError(f"{path}: `template_host` is {template!r}, not a short host name without a `.`")
    if "autocommit_branch" in strings:
        return strings["autocommit_branch"]
    short = (socket.gethostname() if host is None else host).split(".")[0]
    return "main" if template is None or not short or short == template else f"memory/{short}"


def expand_home(
    strings: Mapping[str, str],
    lists: Mapping[str, tuple[str, ...]],
    path: pathlib.Path,
    home: str | None = None,
) -> tuple[dict[str, str], dict[str, tuple[str, ...]]]:
    """`strings` with `home` set and `~` expanded, and `lists` with `~` expanded. `home` is the
    profile's own, else `home`, else `pathlib.Path.home()`; it must be an absolute path with no
    `~`, and loses a trailing slash, so that `~/x` never gives `//x`. A string that is exactly
    `~`, or starts with `~/`, as a value or as an item of a list, becomes `home`, or `home` and the
    rest. Any other `~` stays, `~name/x` too. A profile at `path` that breaks a rule of `home`
    exits 2."""
    given = "home" in strings
    if given:
        home = strings["home"]
    elif home is None:
        if os.environ.get("HOME") == "":
            home = ""
        else:
            try:
                home = str(pathlib.Path.home())
            except RuntimeError:
                home = None
    if not (home is not None and "~" not in home and pathlib.PurePath(home).is_absolute()):
        if given:
            raise HarnessError(f"{path}: `home` is {home!r}, not an absolute path without `~`")
        raise HarnessError(
            f"{path}: the home directory is not known ({home!r}); set `home` to an absolute path"
        )
    root = home.rstrip("/") or "/"

    def expanded(v: str) -> str:
        if v == "~":
            return root
        if v.startswith("~/"):
            return root.rstrip("/") + v[1:]
        return v

    out = {k: expanded(v) for k, v in strings.items()}
    out["home"] = root
    return out, {k: tuple(map(expanded, v)) for k, v in lists.items()}


def values(profile: Profile) -> dict[str, str | list[str]]:
    """The values of `profile` by name, as a template reads them, and `harness get` for each key but
    `develop`: each field but `setup`, a tuple as a list, and no optional string that is "" without
    its key, so that a placeholder of one that the profile leaves unset is an error."""
    out: dict[str, str | list[str]] = {
        "home": profile.home,
        "harness": profile.harness,
        "memory_project": profile.memory_project,
        "tree_agents": profile.tree_agents,
        "org": list(profile.org),
        "repository_roots": list(profile.repository_roots),
        "leak": list(profile.leak),
        "autocommit_branch": profile.autocommit_branch,
        "cuda_memory_limit": profile.cuda_memory_limit,
        "gitlab_org": list(profile.gitlab_org),
        "docs_exceptions": list(profile.docs_exceptions),
        "docs_additions": list(profile.docs_additions),
        "protected_dir": list(profile.protected_dir),
        "dependents_bases": list(profile.dependents_bases),
    }
    out |= {
        k: v
        for k, v in (
            ("template_host", profile.template_host),
            ("launchd_prefix", profile.launchd_prefix),
            ("claude_remote", profile.claude_remote),
            ("lean_project", profile.lean_project),
        )
        if v
    }
    return out


def context(profile: Profile, **extra: Value) -> dict[str, Value]:
    """The render's values of `profile` (`values`), with `extra` over them: the render-only
    `providers`, which `harness install` fills from providers.toml and `render` and `leaks` give as
    {}, so that the template renders no provider."""
    return {**values(profile), **extra}


def rendering(profile: Profile | Context) -> Context:
    """The values that a template renders with: `context` of a profile, else `profile` itself."""
    return context(profile) if isinstance(profile, Profile) else profile


def value(name: str, given: Context, where: str) -> Value:
    if name not in given:
        raise KeyError(f"placeholder {{{name}}} in {where!r}: the profile has no key {name!r}")
    return given[name]


def get(profile: Profile, key: str) -> str | list[str]:
    """The profile's value of `key` (`values`), and `develop` of `[setup]` as "true" or "false"; a
    missing key is a `HarnessError`."""
    if key == "develop":
        return "true" if profile.setup.develop else "false"
    found = values(profile)
    if key not in found:
        raise HarnessError(f"the profile has no key {key!r} — examples/profile.toml shows it")
    return found[key]


def models_path(args: argparse.Namespace) -> pathlib.Path:
    """The model tables: `--models`, else $RESEARCH_HARNESS_MODELS, else models.toml beside the profile."""
    given: str | None = getattr(args, "models", None)
    if given:
        return pathlib.Path(given)
    if os.environ.get("RESEARCH_HARNESS_MODELS"):
        return pathlib.Path(os.environ["RESEARCH_HARNESS_MODELS"])
    profile: str | os.PathLike[str] = args.profile or os.environ.get("RESEARCH_HARNESS_PROFILE") or DEFAULT
    return pathlib.Path(profile).parent / "models.toml"


def network_path(profile: str | os.PathLike[str] | None = None) -> pathlib.Path:
    """The overlay of the network lists: network.toml beside the profile `profile`, else beside
    the profile of `location`."""
    return location(profile).parent / "network.toml"


def providers_path(profile: str | os.PathLike[str] | None = None) -> pathlib.Path:
    """The model providers of OpenCode and oh-my-pi (`providers.py`): providers.toml beside the
    profile `profile`, else beside the profile of `location`."""
    return location(profile).parent / "providers.toml"


@dataclasses.dataclass(frozen=True, slots=True)
class Seat:
    """A seat of a council: a copy of its agent named `name` on `model`; `verify` for the seat
    that also judges each verify round, alone."""

    name: str
    model: str
    verify: bool = False


@dataclasses.dataclass(frozen=True, slots=True)
class ModelTables:
    """The tables of MODEL_TABLES of the model tables at `path`: the shared ones, the sub-tables of
    [opencode] or of [omp], or one frontend's, the latter over the shared ones (`model_tables`).
    Each field but `path` is the table of its name, but `tiers`, which is [models], {tier: model}.
    An absent table is empty."""

    path: pathlib.Path
    tiers: Mapping[str, str] = dataclasses.field(default_factory=dict[str, str])
    model_overrides: Mapping[str, str] = dataclasses.field(default_factory=dict[str, str])
    model_variants: Mapping[str, str] = dataclasses.field(default_factory=dict[str, str])
    variants: Mapping[str, str] = dataclasses.field(default_factory=dict[str, str])
    reasoning_effort: Mapping[str, str] = dataclasses.field(default_factory=dict[str, str])
    councils: Mapping[str, tuple[Seat, ...]] = dataclasses.field(default_factory=dict[str, tuple[Seat, ...]])
    context_limits: Mapping[str, int] = dataclasses.field(default_factory=dict[str, int])


@dataclasses.dataclass(frozen=True, slots=True)
class Models:
    """The model tables at `path`, as `read_models` gives them: [claude] and [antigravity], each
    {tier: model}, the sub-table [antigravity.model_overrides], the shared tables, and the
    sub-tables of [opencode] and [omp]. An absent table is empty."""

    path: pathlib.Path
    claude: Mapping[str, str]
    antigravity: Mapping[str, str]
    antigravity_overrides: Mapping[str, str]
    shared: ModelTables
    opencode: ModelTables
    omp: ModelTables


# The old keys of a table of the tiers, Claude Code's names, and the neutral tier of each.
OLD_TIERS = {"opus": "large", "sonnet": "medium", "haiku": "small"}


def parsed_models(path: pathlib.Path) -> dict[str, Any]:
    """The model tables at `path`, parsed; a file that does not exist, cannot be read, is not UTF-8
    or is not TOML exits 2."""
    if not path.is_file():
        raise HarnessError(f"no model tables at {path} — copy examples/models.toml there and fill it in")
    try:
        return tomllib.loads(path.read_bytes().decode("utf-8"))
    except OSError as e:
        raise HarnessError(f"{path} cannot be read: {e.strerror}") from None
    except UnicodeDecodeError:
        raise HarnessError(f"{path} is not UTF-8") from None
    except tomllib.TOMLDecodeError as e:
        raise HarnessError(f"{path} is not TOML: {e}") from None


def old_tier_names(path: pathlib.Path, models: Mapping[str, object]) -> None:
    """Exit 2 when a table of the tiers of `models`, the parsed model tables at `path`, [claude],
    [models], [opencode.models] or [omp.models], has a key of OLD_TIERS: one message names each
    rename of each table, and a missing [claude]."""

    def table(value: object) -> dict[str, object]:
        return cast("dict[str, object]", value) if isinstance(value, dict) else {}

    opencode, omp = table(models.get("opencode")), table(models.get("omp"))
    renames: list[str] = []
    for name, part in [
        ("claude", table(models.get("claude"))),
        ("models", table(models.get("models"))),
        ("omp.models", table(omp.get("models"))),
        ("opencode.models", table(opencode.get("models"))),
    ]:
        if old := [t for t in OLD_TIERS if t in part]:
            renames.append(f"in [{name}] rename " + ", ".join(f"{t} to {OLD_TIERS[t]}" for t in old))
    if renames:
        add = (
            []
            if isinstance(models.get("claude"), dict)
            else ["add a [claude] table of the tiers, which examples/models.toml shows"]
        )
        raise HarnessError(f"{path} names tiers by their old names: " + "; ".join(renames + add))


def read_models(path: str | os.PathLike[str]) -> Models:
    """The model tables at `path`, checked: a file that does not exist, cannot be read, is not
    UTF-8 or is not TOML exits 2, and so does a table of the tiers, [claude], [models],
    [opencode.models] or [omp.models], with a key of OLD_TIERS: one message names each rename of
    each table, and a missing [claude]. Then a tier at the top level, a table that no frontend
    reads, and a value of the wrong shape exit 2, naming `path`, the table and the key (`tiers`,
    `tables`). Every table is optional."""
    path = pathlib.Path(path)
    models = parsed_models(path)
    old_tier_names(path, models)
    if top := [t for t in frontmatter.TIERS if t in models]:
        raise HarnessError(
            f"{path}: the tiers {', '.join(top)} are at the top level; move them into [models]"
        )
    tops = ["claude", "antigravity", *MODEL_TABLES, *SHARING]
    if unknown := sorted(set(models) - set(tops)):
        raise HarnessError(f"{path} has no table {', '.join(unknown)}; it has {', '.join(tops)}")
    data: dict[str, dict[str, Any]] = {}
    for name, table in models.items():
        if not isinstance(table, dict):
            raise HarnessError(f"{path}: [{name}] is not a table")
        data[name] = cast("dict[str, Any]", table)
    claude = tiers(path, "claude", data.get("claude", {}), complete=True)
    agy = data.get("antigravity", {})
    overrides = agy.get("model_overrides", {})
    if not isinstance(overrides, dict):
        raise HarnessError(f"{path}: [antigravity.model_overrides] is not a table of agent = tier")
    if wrong := [a for a, v in cast("dict[str, object]", overrides).items() if not isinstance(v, str)]:
        raise HarnessError(
            f"{path}: [antigravity.model_overrides] {', '.join(wrong)} is not a string that names a tier"
        )
    shared = tables(path, "", {k: v for k, v in data.items() if k in MODEL_TABLES})
    own: dict[str, ModelTables] = {}
    for name in SHARING:
        table = data.get(name, {})
        if top := [t for t in frontmatter.TIERS if t in table]:
            raise HarnessError(
                f"{path}: [{name}] holds the tiers {', '.join(top)}; move them into [models], or "
                f"into [{name}.models] for {name} alone"
            )
        if unknown := sorted(set(table) - set(MODEL_TABLES)):
            raise HarnessError(
                f"{path}: [{name}] has no sub-table {', '.join(unknown)}; it has {', '.join(MODEL_TABLES)}"
            )
        own[name] = tables(path, f"{name}.", table)
    return Models(
        path=path,
        claude=claude,
        antigravity=tiers(path, "antigravity", {k: v for k, v in agy.items() if k != "model_overrides"}),
        antigravity_overrides=cast("dict[str, str]", overrides),
        shared=shared,
        opencode=own["opencode"],
        omp=own["omp"],
    )


def tiers(
    path: pathlib.Path, name: str, table: Mapping[str, object], *, complete: bool = False
) -> dict[str, str]:
    """{tier: model} of the table [`name`], `table`, of the model tables at `path`: the tiers of
    frontmatter.TIERS, each a string that is not blank, and with `complete` every one of them in a
    table that is not empty. Any other key, a missing tier and any other value exit 2."""
    if not table:
        return {}
    names = frontmatter.TIERS
    missing = [t for t in names if t not in table] if complete else []
    unknown = sorted(set(table) - set(names))
    extra = ["model_overrides"] if name == "antigravity" else []
    if missing or unknown:
        raise HarnessError(
            f"{path}: [{name}] holds the tiers {' and '.join([', '.join(names), *extra])}; "
            + "; ".join(
                [f"it has no {', '.join(missing)}, a string that names a model"] * bool(missing)
                + [f"{', '.join(unknown)} is no tier"] * bool(unknown)
            )
        )
    if wrong := [t for t, v in table.items() if not (isinstance(v, str) and v.strip())]:
        raise HarnessError(
            f"{path}: the tier {', '.join(wrong)} of [{name}] is not a string that names a model"
        )
    return cast("dict[str, str]", dict(table))


def tables(path: pathlib.Path, prefix: str, data: Mapping[str, object]) -> ModelTables:
    """The tables of MODEL_TABLES in `data`, the shared ones of the model tables at `path` with the
    `prefix` "", or the sub-tables of [opencode] or [omp] with the prefix `opencode.` or `omp.`.
    Each is a table. A value of `models`, `model_overrides`, `model_variants`, `variants` or
    `reasoning_effort` is a string that is not blank; a context limit is a positive integer; a
    council is a list of one to eight seats {name, model}, at most one of them with `verify =
    true`. Any other value exits 2, naming `path`, the table and the key."""
    parts: dict[str, dict[str, object]] = {}
    for sub in MODEL_TABLES:
        part = data.get(sub, {})
        if not isinstance(part, dict):
            raise HarnessError(f"{path}: [{prefix}{sub}] is not a table")
        parts[sub] = cast("dict[str, object]", part)
    strings: dict[str, dict[str, str]] = {}
    for sub in ("models", "model_overrides", "model_variants", "variants", "reasoning_effort"):
        if wrong := [k for k, v in parts[sub].items() if not (isinstance(v, str) and v.strip())]:
            raise HarnessError(
                f"{path}: the value of {', '.join(wrong)} in [{prefix}{sub}] is not a string that is "
                "not blank"
            )
        strings[sub] = cast("dict[str, str]", parts[sub])
    limits = parts["context_limits"]
    if wrong := [k for k, v in limits.items() if not (type(v) is int and v > 0)]:
        raise HarnessError(
            f"{path}: the value of {', '.join(wrong)} in [{prefix}context_limits] is not a positive integer"
        )
    councils = {
        agent: council(path, f"{prefix}councils.{agent}", seats) for agent, seats in parts["councils"].items()
    }
    return ModelTables(
        path=path,
        tiers=strings["models"],
        model_overrides=strings["model_overrides"],
        model_variants=strings["model_variants"],
        variants=strings["variants"],
        reasoning_effort=strings["reasoning_effort"],
        councils=councils,
        context_limits=cast("dict[str, int]", limits),
    )


def council(path: pathlib.Path, where: str, seats: object) -> tuple[Seat, ...]:
    """The seats of the council `where`, `seats`, of the model tables at `path`: a list of one to
    eight tables {name, model}, each a string that is not blank. A name is one filename component,
    and at most one seat has `verify = true`; any other value exits 2."""
    if not (
        isinstance(seats, list)
        and all(
            isinstance(s, dict)
            and {"name", "model"} <= set(cast("dict[str, object]", s)) <= {"name", "model", "verify"}
            for s in cast("list[object]", seats)
        )
    ):
        raise HarnessError(
            f"{path}: {where} is a list of {{ name = …, model = … }}, and one seat may add `verify = true`"
        )
    tables = cast("list[dict[str, object]]", seats)
    if len(tables) not in COUNCIL_SEATS:
        raise HarnessError(f"{path}: {where} has {len(tables)} seats; a council has 1 to 8")
    out: list[Seat] = []
    for seat in tables:
        name, model, verify = seat["name"], seat["model"], seat.get("verify", False)
        for key, v in (("name", name), ("model", model)):
            if not isinstance(v, str) or not v.strip():
                raise HarnessError(f"{path}: the seat {key} {v!r} of {where} is not a string")
        name = cast("str", name)
        if name in {".", ".."} or any(c in name for c in "/\\\0"):
            raise HarnessError(
                f"{path}: the seat name {name!r} of {where} must be a single filename component"
            )
        if not isinstance(verify, bool):
            raise HarnessError(f"{path}: `verify` of the seat {name!r} of {where} is not true or false")
        out.append(Seat(name, cast("str", model), verify))
    if sum(s.verify for s in out) > 1:
        raise HarnessError(f"{path}: more than one seat of {where} has `verify = true`")
    return tuple(out)


def tier_table(path: str | os.PathLike[str], frontend: str) -> dict[str, str]:
    """{tier: model} of [claude] of the model tables at `path` (`read_models`), which maps each
    tier to a model of `frontend`; a models.toml without it exits 2."""
    table = read_models(path).claude
    if not table:
        raise HarnessError(
            f"{path} has no [claude] table, which maps the tiers {', '.join(frontmatter.TIERS)} to "
            f"{frontend}'s models — examples/models.toml shows it"
        )
    return dict(table)


# The model tables that OpenCode and oh-my-pi share, at the top level of models.toml; each is
# optional. `models` maps a tier to a model; `model_overrides` an agent to its model in place of its
# tier's; `model_variants` a model to the effort of every agent on it; `variants` and
# `reasoning_effort` an agent or a council seat to its effort, over `model_variants`; `councils` an
# agent to its seats; `context_limits` a model to the input tokens it may hold. [opencode] and
# [omp] may hold the same sub-tables, each key of which replaces the shared one for that frontend
# alone. [claude] is Claude Code's table of the tiers, and [antigravity] Antigravity's; neither
# frontend takes a model from the shared tables.
MODEL_TABLES = [
    "models",
    "model_overrides",
    "model_variants",
    "variants",
    "reasoning_effort",
    "councils",
    "context_limits",
]
# The frontends that read MODEL_TABLES, each with a table of its own overrides.
SHARING: tuple[Literal["opencode", "omp"], ...] = ("opencode", "omp")
# A council has one to eight seats beside its agent.
COUNCIL_SEATS = range(1, 9)


def model_tables(path: str | os.PathLike[str], name: Literal["opencode", "omp"]) -> ModelTables:
    """The shared tables MODEL_TABLES of the model tables at `path` (`read_models`), each with the
    keys of its sub-table of [`name`] over its own. No two seats of the councils share a name: each
    seat is installed as `<name>.md`, so a second seat of one name would replace the first; such a
    pair exits 2."""
    models = read_models(path)
    own = models.opencode if name == "opencode" else models.omp
    merged = ModelTables(
        path=models.path,
        tiers={**models.shared.tiers, **own.tiers},
        model_overrides={**models.shared.model_overrides, **own.model_overrides},
        model_variants={**models.shared.model_variants, **own.model_variants},
        variants={**models.shared.variants, **own.variants},
        reasoning_effort={**models.shared.reasoning_effort, **own.reasoning_effort},
        councils={**models.shared.councils, **own.councils},
        context_limits={**models.shared.context_limits, **own.context_limits},
    )
    seen: dict[str, str] = {}
    for agent, seats in merged.councils.items():
        for seat in seats:
            if seat.name in seen:
                raise HarnessError(
                    f"{models.path}: the seat {seat.name!r} of councils.{agent} is also a seat "
                    f"of councils.{seen[seat.name]}"
                )
            seen[seat.name] = agent
    return merged


def agent_model(name: str, tier: object, models: ModelTables, where: object) -> str | None:
    """The model of the agent `name` of tier `tier` (None for an agent with no tier), with
    `models` from model_tables: its override, else its tier's model, else None, which leaves the
    agent on its caller's model. A tier with no model exits 2, naming `where`."""
    model = None
    if tier is not None:
        if not isinstance(tier, str) or tier not in models.tiers:
            raise HarnessError(f"{where}: the tier {tier!r} has no entry in the models of {models.path}")
        model = models.tiers[tier]
    return models.model_overrides.get(name, model)


def agent_effort(name: str, model: str | None, models: ModelTables) -> str | None:
    """The effort of the agent or seat `name` on `model`: its `variants` entry, else its
    `reasoning_effort` entry, else the `model_variants` entry of `model`, else None."""
    fallback = None if model is None else models.model_variants.get(model)
    return models.variants.get(name, models.reasoning_effort.get(name, fallback))


def unused_agent_keys(
    models: ModelTables, agents: str | pathlib.Path, frontend: str
) -> list[tuple[str, ...]]:
    """[(line, …)]: a warning for each key of `model_overrides`, `variants` or `reasoning_effort`
    that names neither an agent of `agents` nor a council seat, so that `frontend`'s install uses
    no such key; [] when every key names one."""
    names = {p.stem for p in pathlib.Path(agents).glob("*.md")}
    names |= {seat.name for seats in models.councils.values() for seat in seats}
    tables = (
        ("model_overrides", models.model_overrides),
        ("variants", models.variants),
        ("reasoning_effort", models.reasoning_effort),
    )
    return [
        (
            f"{models.path}: [{table}] {key!r} names no agent and no council seat, "
            f"so {frontend}'s install ignores it.",
        )
        for table, keys in tables
        for key in sorted(keys)
        if key not in names
    ]


def council_description(source: str, seat: Seat, frontend: str) -> str:
    """The description of the council seat `seat` of the agent `source` under `frontend`."""
    verify = " It also judges each verify round, alone." if seat.verify else ""
    return (
        f"A member of the round-1 critic council of build-part under {frontend}, on {seat.model}.{verify} "
        f"The same agent as {source}, which has the full description. Spawn it only as the build-part "
        "dispatcher."
    )


def render_line(line: str, profile: Profile | Context) -> str:
    """Substitute every string placeholder in one line, with the values of `profile`
    (`rendering`); a list placeholder is an error."""
    given = rendering(profile)

    def substitute(m: re.Match[str]) -> str:
        v = value(m.group(1), given, m.group(0))
        if not isinstance(v, str):
            kind = "list" if isinstance(v, list) else "table"
            raise TypeError(f"placeholder {m.group(0)}: a {kind} renders only on a line of its own")
        return v

    return PLACEHOLDER.sub(substitute, line)


def render_text(text: str, profile: Profile | Context) -> str:
    """Substitute string placeholders; repeat a line that holds a list placeholder.

    Such a line becomes one copy per item, and disappears for an empty list. It must end in a
    comma, unless the list has exactly one item: a copy of the last entry of a JSON object or
    list would otherwise need a comma it does not have, or leave one dangling. A line that holds a
    table placeholder alone becomes the table's members as JSON (`members`).
    """
    given = rendering(profile)
    out: list[str] = []
    for line in text.splitlines(keepends=True):
        if (m := ALONE.fullmatch(line)) and isinstance(table := given.get(m.group(2)), Mapping):
            out.append(members(table, m.group(1)))
            continue
        copies = expand(line, given)
        if len(copies) != 1 and not line.rstrip().endswith(","):
            raise ValueError(f"{line.strip()!r}: a repeated line must end in a comma")
        out += copies
    return "".join(out)


def members(table: Mapping[str, object], indent: str) -> str:
    """The members of `table` as the lines of a JSON object, each line after `indent`, with no
    comma after the last; "" for an empty table."""
    lines = json.dumps(dict(table), indent=2, ensure_ascii=False).splitlines()[1:-1]
    return "".join(f"{indent}{line[2:]}\n" for line in lines)


def expand(text: str, given: Context) -> list[str]:
    """One string per item of the list placeholder in `text`, or `[text]` rendered."""
    lists = {n: v for n in PLACEHOLDER.findall(text) if isinstance(v := value(n, given, text), list)}
    if not lists:
        return [render_line(text, given)]
    if len(lists) > 1:
        raise ValueError(f"{text!r}: more than one list placeholder")
    ((name, items),) = lists.items()
    return [render_line(text.replace("{" + name + "}", item), given) for item in items]


def render_data(obj: Any, profile: Profile | Context) -> Any:
    """Render a parsed JSON value: keys and strings substitute, list elements expand."""
    given = rendering(profile)
    if isinstance(obj, dict):
        return {render_line(k, given): render_data(v, given) for k, v in cast("dict[str, Any]", obj).items()}
    if isinstance(obj, list):
        out: list[Any] = []
        for item in cast("list[Any]", obj):
            if isinstance(item, str):
                out += expand(item, given)
            else:
                out.append(render_data(item, given))
        return out
    if isinstance(obj, str):
        return render_line(obj, given)
    return obj


def render_file(path: str | os.PathLike[str], profile: Profile | Context) -> str:
    """A template rendered as text, so its bytes stay; parsed and re-serialised only for a
    `.json` that holds a list placeholder, which needs the structure."""
    return render_template(path, pathlib.Path(path).read_text(), profile)


def render_template(path: str | os.PathLike[str], text: str, profile: Profile | Context) -> str:
    """Render already-read template text, using its path for the format and diagnostics."""
    given = rendering(profile)
    lists = [n for n in PLACEHOLDER.findall(text) if isinstance(given.get(n), list)]
    try:
        if lists and pathlib.Path(path).suffix == ".json":
            data = jsonio.loads(text, where=str(path), top=object)
            return json.dumps(render_data(data, given), indent=2, ensure_ascii=False) + "\n"
        return render_text(text, given)
    except (KeyError, TypeError, ValueError) as e:
        raise HarnessError(f"{path}: {e.args[0]}") from e


def cmd_render(args: argparse.Namespace | types.SimpleNamespace) -> int:
    loaded = load(args.profile)
    template = pathlib.Path(args.template)
    if jobsandbox.job_of(template) is not None:
        # sandbox/<job>.sb names no file: the profile of the job, from the rule list beside it.
        sys.stdout.write(jobsandbox.render(template, pathlib.Path(loaded.home), pathlib.Path(loaded.harness)))
        return 0
    given = context(loaded, providers={})
    if template.resolve() == network.TEMPLATE:
        rendered = jsonio.loads(render_file(args.template, given), where=str(args.template))
        cfg = network.apply(rendered, network_path(args.profile))
        sys.stdout.write(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
    else:
        sys.stdout.write(render_file(args.template, given))
    return 0


def cmd_get(args: argparse.Namespace) -> int:
    v = get(load(args.profile), args.key)
    print(v if isinstance(v, str) else "\n".join(v))
    return 0


def tree_names(profile: Profile) -> list[str]:
    """The directory names below every `repository_roots` entry, and the `org` entries."""
    names = set(profile.org)
    for root in map(pathlib.Path, profile.repository_roots):
        if not root.is_dir():
            raise HarnessError(f"repository_roots entry {root} is not a directory")
        names |= {p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")}
    return sorted(names)


def name_pattern(names: list[str]) -> re.Pattern[str]:
    """A whole-word match of any of `names`: no letter, digit or `_` on either side."""
    return re.compile(r"(?<![A-Za-z0-9_])(?:" + "|".join(map(re.escape, names)) + r")(?![A-Za-z0-9_])")


def own_repository(repo: pathlib.Path = REPO) -> str | None:
    """`owner/name` of the `origin` URL, or None without one."""
    url = subprocess.run(
        ["git", "remote", "get-url", "origin"],  # noqa: S607 -- git runs from PATH
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    ).stdout
    m = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?\s*$", url)
    return m.group(1) if m else None


def name_hits(line: str, pattern: re.Pattern[str], allowed: str | None) -> list[str]:
    """The tree names in `line`, after removing every occurrence of `allowed`, the repository's own
    `owner/name`, and of `owner.github.io`, the host of its GitHub Pages site."""
    if allowed:
        line = line.replace(allowed, "").replace(allowed.split("/")[0] + ".github.io", "")
    return pattern.findall(line)


def templates() -> list[str]:
    """The templates that `leaks` renders with the dummy profile: TEMPLATES and each adapter's."""
    return TEMPLATES + [t for adapter in frontends.load() for t in adapter.TEMPLATES]


SHA = re.compile(r"[0-9a-f]{7,64}")
# A hunk header; a merge's combined diff has one `@` and one column per parent more.
HUNK = re.compile(r"(@@+) (?:-\S+ )+\+(\d+)")


def read_commits(path: str | os.PathLike[str]) -> list[str]:
    """The SHAs of `path`, one per line; a file that cannot be read or a line that is no SHA
    exits 2."""
    try:
        shas = pathlib.Path(path).read_text().split()
    except (OSError, UnicodeDecodeError) as e:
        raise HarnessError(f"{path} cannot be read: {e}") from None
    bad = [s for s in shas if not SHA.fullmatch(s)]
    if bad:
        raise HarnessError(f"{path}: {bad[0]!r} is not a commit SHA")
    return shas


# The escapes of a path that git quotes: `\` and three octal digits, or one character.
QUOTED = re.compile(rb"\\([0-7]{3}|.)")
ESCAPES = {b"a": 7, b"b": 8, b"t": 9, b"n": 10, b"v": 11, b"f": 12, b"r": 13}


def unquoted(path: str) -> str:
    """`path` of a diff header with git's quotes removed: git writes a path with a byte outside
    printable ASCII, a `"` or a `\\` in double quotes, with C escapes."""
    if len(path) < 2 or path[0] != '"' or path[-1] != '"':
        return path
    return QUOTED.sub(
        lambda m: bytes([int(m[1], 8) if len(m[1]) == 3 else ESCAPES.get(m[1], m[1][0])]), path[1:-1].encode()
    ).decode(errors="replace")


def added_lines(sha: str, repo: pathlib.Path = REPO) -> list[tuple[str, str]]:
    """(where, text) for each path and line that the commit `sha` adds. A path is that of each
    file that the commit adds or changes against any parent, a rename's new path too, as line 0.
    A line is a `+` line of `git show --format= --text -U0`, so a binary file's lines too; in a
    merge's combined diff, a line with a `+` in any parent's column. No external diff and no
    textconv driver rewrites them."""
    p = subprocess.run(
        [  # noqa: S607 -- git runs from PATH
            "git",
            "diff-tree",
            "-r",
            "-z",
            "-m",
            "--root",
            "--no-commit-id",
            "--name-only",
            "--no-renames",
            "--diff-filter=d",
            sha,
        ],
        cwd=repo,
        capture_output=True,
        check=False,
        timeout=60,
    )
    if p.returncode:
        raise HarnessError(f"git diff-tree {sha}: {p.stderr.decode(errors='replace').strip()}")
    paths = dict.fromkeys(p.stdout.decode(errors="replace").split("\0"))  # -m names a path once per parent
    out = [(f"{sha[:12]} {path}:0", path) for path in paths if path]
    p = subprocess.run(
        [  # noqa: S607 -- git runs from PATH
            "git",
            "show",
            "--format=",
            "--text",
            "-U0",
            "--no-color",
            "--no-ext-diff",
            "--no-textconv",
            sha,
        ],
        cwd=repo,
        capture_output=True,
        check=False,
        timeout=60,
    )
    if p.returncode:
        raise HarnessError(f"git show {sha}: {p.stderr.decode(errors='replace').strip()}")
    path, number, parents = "", 0, 0
    for line in p.stdout.decode(errors="replace").split("\n"):
        hunk = HUNK.match(line)
        if line.startswith("diff "):
            parents = 0  # the file's header, up to its first hunk
        elif hunk:
            parents, number = len(hunk.group(1)) - 1, int(hunk.group(2))
        elif not parents:
            if line.startswith("+++ "):  # git ends a path that holds a space with a tab
                path = unquoted(line[4:].removesuffix("\t")).removeprefix("b/")
        elif not line.startswith("\\"):  # not "\ No newline at end of file"
            prefix = line[:parents]
            if "+" in prefix:
                out.append((f"{sha[:12]} {path}:{number}", line[parents:]))
            if "-" not in prefix:
                number += 1
    return out


def message_lines(sha: str, repo: pathlib.Path = REPO):
    """(where, text) for each line of the message of the commit `sha`, `%B`: the raw subject and
    body, trailers too, numbered from 1. The author, the committer and a signature are not read."""
    p = subprocess.run(
        ["git", "show", "-s", "--no-show-signature", "--format=%B", sha],  # noqa: S607 -- git runs from PATH
        cwd=repo,
        capture_output=True,
        check=False,
        timeout=60,
    )
    if p.returncode:
        raise HarnessError(f"git show -s {sha}: {p.stderr.decode(errors='replace').strip()}")
    return [
        (f"{sha[:12]} message:{n}", line)
        for n, line in enumerate(p.stdout.decode(errors="replace").split("\n"), 1)
    ]


def commit_hits(
    shas: list[str],
    leak: Sequence[str],
    pattern: re.Pattern[str],
    allowed: str | None,
    repo: pathlib.Path = REPO,
) -> list[tuple[str, str]]:
    """(where, string) for each private string and tree name in a path or on a line that one of `shas`
    adds, or on a line of its message."""
    return [
        (where, s)
        for sha in shas
        for where, line in added_lines(sha, repo) + message_lines(sha, repo)
        for s in [s for s in leak if s in line] + name_hits(line, pattern, allowed)
    ]


def cmd_leaks(args: argparse.Namespace, repo: pathlib.Path = REPO) -> int:
    """`harness leaks` on the tracked files and the commits of `repo`; the templates are this
    repository's."""
    profile = load(args.profile)
    leak = profile.leak
    names = tree_names(profile)
    pattern, allowed = name_pattern(names), own_repository(repo)
    dummy = context(load(DUMMY, home=DUMMY_HOME, host=DUMMY_HOST), providers={})
    files = subprocess.run(
        ["git", "ls-files", "-z"],  # noqa: S607 -- git runs from PATH
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    ).stdout.split("\0")
    sources = [(f, (repo / f).read_text(errors="replace")) for f in files if f and (repo / f).is_file()]
    tracked = len(sources)
    sources += [(f + " (rendered with the dummy)", render_file(REPO / f, dummy)) for f in templates()]
    hits = 0
    for i, (name, text) in enumerate(sources):
        for number, line in enumerate([name] + text.splitlines()):
            found = [s for s in leak if s in line]
            if i < tracked:
                found += name_hits(line, pattern, allowed)
            for s in found:
                hits += 1
                print(f"  {name}:{number}: {s!r}")
    commits = ""
    if args.commits is not None:
        shas = read_commits(args.commits)
        for where, s in commit_hits(shas, leak, pattern, allowed, repo):
            hits += 1
            print(f"  {where}: {s!r}")
        commits = f", {len(shas)} commits"
    print(f"  {len(sources)} files{commits}, {len(leak)} leak strings, {len(names)} tree names, {hits} hits")
    return 1 if hits else 0


# The required keys of the profile, with values of the example's form, used by tests/harness/profile.py,
# tests/harness/units.py, and lib/harness/githooks_cases.py.
REQUIRED_TEXT = {
    "memory_project": '"-home-example-Research"',
    "tree_agents": '"/t"',
    "org": '["example-org"]',
    "repository_roots": '["/r"]',
    "leak": '["example-user"]',
}


def profile_text(**keys: str) -> str:
    """A profile of REQUIRED_TEXT with `keys` over it, each a TOML value; a key given as "" is left
    out."""
    return "".join(f"{k} = {v}\n" for k, v in (REQUIRED_TEXT | keys).items() if v)


def register(sub: fmt.Subcommands) -> None:
    r = sub.add_parser(
        "render",
        help="print a template rendered with the profile",
        description="Print TEMPLATE with each placeholder `{key}` replaced by its profile value. "
        "Read-only; a placeholder that the profile lacks exits with status 2.",
    )
    r.add_argument("template", help="the path of the template file")
    r.set_defaults(run=cmd_render)
    g = sub.add_parser(
        "get",
        help="print a profile value, one line per item of a list",
        description="Print the profile value of KEY, one line per item of a list. Read-only; a key "
        "that the profile lacks exits with status 2.",
    )
    g.add_argument("key", help="a key of the profile, such as `home`")
    g.set_defaults(run=cmd_get)
    l = sub.add_parser(
        "leaks",
        help="search the repository and its renders for the private strings of the profile's `leak` list",
        description="Search the tracked files of this repository for the private strings of the "
        "profile's `leak` list and for the names of the research tree, and the templates, "
        "rendered with the dummy profile, for the private strings. Read-only; exits 1 on "
        "a hit.",
    )
    l.add_argument(
        "--commits",
        metavar="FILE",
        help="also search the paths and lines that each commit of FILE adds, and its message, "
        "one SHA per line",
    )
    l.set_defaults(run=cmd_leaks)
