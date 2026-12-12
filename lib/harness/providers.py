"""The model providers of OpenCode and oh-my-pi, generated from one file, `providers.toml`.

`providers.toml` beside the profile holds each model server and account beyond the frontends'
built-in providers once. It may be missing; `examples/providers.toml` shows it. `harness install`
writes each provider as an entry of the `provider` object of OpenCode's opencode.jsonc (`opencode`)
and of oh-my-pi's models.yml (`omp`). A provider is a top-level table, named as models.toml names
it in `<provider>/<model>`:

  api        "anthropic" or "openai-compatible": OpenCode's `npm`, oh-my-pi's `api`
  url        the base URL, up to and with its `/v1`: OpenCode's `options.baseURL`; oh-my-pi's
             `baseUrl`, without the `/v1` for "anthropic", whose client appends `/v1/messages`
  name       optional: OpenCode's `name`
  key        optional: `{env:VAR}` or `{file:PATH}`, OpenCode's `options.apiKey` as written,
             oh-my-pi's `apiKey` as `VAR` or `!cat PATH`; on Linux a `{file:PATH}` key is
             `{env:AGENTBOX_KEY_<NAME>}` and `AGENTBOX_KEY_<NAME>` instead, the variable that
             sandbox/agentbox exports the file's key in (`file_variable`). A literal key is
             refused, and so is a PATH that starts with neither `~/` nor `/`, holds a `..`
             segment, or ends in an empty component or the component `.` or `~`.
  frontends  optional: the frontends that get the provider, by default FRONTENDS
  models     optional: a table of model tables, keyed by the model id, each with
               name       optional: the model's `name` in both
               reasoning  optional: `reasoning` in both; oh-my-pi gets `false` without it, as
                          OpenCode's default is, or it sends the agent's effort
               context    optional, with `output`: OpenCode's `limit.context`, oh-my-pi's
                          `contextWindow`
               output     optional, with `context`: OpenCode's `limit.output`, oh-my-pi's
                          `maxTokens`
               effort     optional: the reasoning effort that the model always gets, such as
                          "none" or "medium": OpenCode's `options.reasoningEffort`; for oh-my-pi
                          `reasoning = true`, a `compat.reasoningEffortMap` that maps each
                          thinking level of LEVELS to it, and `compat.reasoningDisableMode =
                          "none-effort"`, so that a request sends `reasoning_effort` in every
                          thinking format, and "none" when an agent turns thinking off
               opencode, omp  optional: the frontend's own keys of the model, merged over the rest
  opencode, omp  optional: the frontend's own keys of the provider, merged over the rest

`opencode` and `omp` take the platform, a `sys.platform` value, and the adapters pass
`sys.platform`. The rendered files serve sandbox/agentbox and a plain terminal alike, so a
frontend that runs outside sandbox/agentbox on Linux reads an unset variable and gets no key from
a file.

A frontend's own table merges table by table; any other value replaces the generated one, so a
frontend's own `apiKey` replaces the rendered key on every platform. Any
other key and a value of the wrong type exit 2 and name the file. The profile's loader refuses the
retired keys `opencode_providers` and `omp_providers` (`profile.load`).

`frontend_keys` gives the keys of a frontend's providers, one per variable, for the srt settings
and the key lists of sandbox.py: `VAR` of an `{env:VAR}` key, and AGENTBOX_KEY_ followed by the
last component of PATH, in upper case and with `_` for each character other than A-Z and 0-9, of
a `{file:PATH}` key, which sandbox/agentbox exports on Linux; each with the hosts of its
`https://` providers. It refuses an `{env:VAR}` key whose VAR is a variable that the box needs:
one that starts with BOX_PREFIXES, or one of BOX_VARIABLES.

The module has no subcommand; its cases run in `harness test`.
"""

import pathlib
import re
import tempfile
import tomllib
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any, cast

from . import HarnessError, network

FRONTENDS = ("opencode", "omp")
# The `api` of a provider -> (OpenCode's `npm`, oh-my-pi's `api`).
APIS = {
    "anthropic": ("@ai-sdk/anthropic", "anthropic-messages"),
    "openai-compatible": ("@ai-sdk/openai-compatible", "openai-completions"),
}
PROVIDER_KEYS = ("api", "url", "name", "key", "frontends", "models", *FRONTENDS)
MODEL_KEYS = ("name", "reasoning", "context", "output", "effort", *FRONTENDS)
# The thinking levels of oh-my-pi 18.12.0, the keys of a model's `compat.reasoningEffortMap`.
LEVELS = ("minimal", "low", "medium", "high", "xhigh", "max")
# A `key`: an environment variable, or a file whose path oh-my-pi's shell reads as written.
ENV_KEY = re.compile(r"\{env:([A-Z_][A-Z0-9_]*)\}")
FILE_KEY = re.compile(r"\{file:([A-Za-z0-9_./~+-]+)\}")
# The start of the variable that sandbox/agentbox exports a `{file:PATH}` key in, on Linux.
KEY_PREFIX = "AGENTBOX_KEY_"
# The starts of the variables that no `{env:VAR}` key may name: sandbox/agentbox sets those of the
# first, and git reads its configuration from those of the second.
BOX_PREFIXES = ("AGENTBOX_", "GIT_CONFIG_")
# The other variables that no `{env:VAR}` key may name: PATH and HOME; those that sandbox/agentbox
# assigns or removes, as its header lists them; and those that srt sets in the box. ENV_KEY admits
# no lower-case name, so the list holds none, and a lower-case proxy variable is refused all the same.
BOX_VARIABLES = (
    "PATH",
    "HOME",
    "AGENTBOX",
    "UV_CACHE_DIR",
    "TEXMFVAR",
    "GLAB_CONFIG_DIR",
    "GH_CONFIG_DIR",
    "GIT_TERMINAL_PROMPT",
    "GITLAB_HOST",
    "GITLAB_TOKEN",
    "GITLAB_ACCESS_TOKEN",
    "OAUTH_TOKEN",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "NO_PROXY",
    "SSL_CERT_FILE",
    "NODE_EXTRA_CA_CERTS",
    "REQUESTS_CA_BUNDLE",
    "CURL_CA_BUNDLE",
    "GIT_SSL_CAINFO",
    "DENO_CERT",
)


def load(path: str | pathlib.Path) -> dict[str, Any]:
    """The provider tables of `path`, checked as the docstring says; {} when the file is missing."""
    path = pathlib.Path(path)
    if not path.is_file():
        return {}
    try:
        data = tomllib.loads(path.read_bytes().decode("utf-8"))
    except UnicodeDecodeError:
        raise HarnessError(f"{path} is not UTF-8") from None
    except tomllib.TOMLDecodeError as e:
        raise HarnessError(f"{path} is not TOML: {e}") from None
    for name, provider in data.items():
        check(path, name, provider)
    return data


def check(path, name, provider):
    """Exit 2, naming `path` and the provider `name`, unless `provider` is a provider table."""
    where = f"{path}: [{name}]"
    if not isinstance(provider, dict):
        raise HarnessError(f"{where} is not a table")
    if unknown := sorted(set(provider) - set(PROVIDER_KEYS)):
        raise HarnessError(f"{where} has no key {', '.join(unknown)}; it has {', '.join(PROVIDER_KEYS)}")
    if provider.get("api") not in APIS:
        raise HarnessError(f"{where}: `api` is one of {', '.join(map(repr, APIS))}")
    url = provider.get("url")
    if not (isinstance(url, str) and re.fullmatch(r"https?://\S+", url)):
        raise HarnessError(f"{where}: `url` is the base URL, http:// or https://")
    if provider["api"] == "anthropic" and not url.rstrip("/").endswith("/v1"):
        raise HarnessError(f'{where}: the `url` of an "anthropic" provider ends in /v1')
    if "name" in provider and not isinstance(provider["name"], str):
        raise HarnessError(f"{where}: `name` is not a string")
    # The message never holds the value: a `key` that is no form may be the key itself.
    if "key" in provider and not (
        isinstance(provider["key"], str)
        and (ENV_KEY.fullmatch(provider["key"]) or FILE_KEY.fullmatch(provider["key"]))
    ):
        raise HarnessError(f"{where}: `key` is {{env:VARIABLE}} or {{file:PATH}}, never the key itself")
    if "key" in provider and (outside(cast(str, provider["key"])) or nameless(cast(str, provider["key"]))):
        raise HarnessError(
            f"{where}: the PATH of a {{file:PATH}} key starts with ~/ or /, holds no .. segment, and ends "
            f"in a file name other than . and ~"
        )
    frontends = provider.get("frontends", list(FRONTENDS))
    if not (
        isinstance(frontends, list)
        and frontends
        and set(frontends) <= set(FRONTENDS)
        and len(set(frontends)) == len(frontends)
    ):
        raise HarnessError(f"{where}: `frontends` is a list of {', '.join(map(repr, FRONTENDS))}, each once")
    for own in FRONTENDS:
        if not isinstance(provider.get(own, {}), dict):
            raise HarnessError(f"{where}: `{own}` is not a table")
    models = provider.get("models", {})
    if not (isinstance(models, dict) and all(isinstance(m, dict) for m in models.values())):
        raise HarnessError(f'{where}: `models` is a table of model tables, [{name}.models."<id>"]')
    for model, table in models.items():
        at = f"{where} model {model!r}"
        if unknown := sorted(set(table) - set(MODEL_KEYS)):
            raise HarnessError(f"{at} has no key {', '.join(unknown)}; it has {', '.join(MODEL_KEYS)}")
        if "name" in table and not isinstance(table["name"], str):
            raise HarnessError(f"{at}: `name` is not a string")
        if "reasoning" in table and not isinstance(table["reasoning"], bool):
            raise HarnessError(f"{at}: `reasoning` is not true or false")
        if ("context" in table) != ("output" in table):
            raise HarnessError(f"{at}: `context` and `output` come together")
        if [k for k in ("context", "output") if k in table and not (type(table[k]) is int and table[k] > 0)]:
            raise HarnessError(f"{at}: `context` and `output` are positive integers")
        if "effort" in table and not (isinstance(table["effort"], str) and table["effort"].strip()):
            raise HarnessError(f'{at}: `effort` is not a string that names an effort, such as "none"')
        for own in FRONTENDS:
            if not isinstance(table.get(own, {}), dict):
                raise HarnessError(f"{at}: `{own}` is not a table")


def outside(key: str) -> bool:
    """Whether `key` is a `{file:PATH}` key whose PATH starts with neither `~/` nor `/`, or holds a
    `..` segment: the install expands such a PATH against no fixed directory, or outside the one
    that it names."""
    found = FILE_KEY.fullmatch(key)
    return found is not None and (
        not found.group(1).startswith(("~/", "/")) or ".." in found.group(1).split("/")
    )


def nameless(key: str) -> bool:
    """Whether `key` is a `{file:PATH}` key whose PATH has an empty last component, or `.` or `~`
    as its last component: `/`, `~/`, `/x/` and `/x/.` name a directory, not a key file, and
    `file_variable` would give `/`, `/.`, `~/` and `~/.` the variable AGENTBOX_KEY_ with nothing or
    `_` after it. Every other PATH ends in the component that `file_variable` reads."""
    found = FILE_KEY.fullmatch(key)
    return found is not None and found.group(1).split("/")[-1] in ("", ".", "~")


@dataclass(frozen=True)
class Key:
    """A provider key of a frontend: the variable that holds it, the PATH of a `{file:PATH}` key as
    written, or None for an `{env:VAR}` key, and the hosts that the key goes to."""

    variable: str
    path: str | None
    hosts: tuple[str, ...]


def file_variable(path: str) -> str:
    """The variable of a `{file:PATH}` key whose PATH is `path`: KEY_PREFIX, then the last
    component of `path` in upper case, with each character other than A-Z and 0-9 as `_`."""
    return KEY_PREFIX + re.sub(r"[^A-Z0-9]", "_", pathlib.PurePosixPath(path).name.upper())


def https_host(url: str) -> str | None:
    """The host of `url`, in lower case and without its user and its port, where `url` starts
    with `https://` and names a host; None otherwise."""
    scheme, _, rest = url.partition("://")
    if scheme != "https":
        return None
    authority = re.split(r"[/?#]", rest, maxsplit=1)[0]
    return network.split_port(authority.rpartition("@")[2])[0].lower() or None


def frontend_keys(
    providers: Mapping[str, Mapping[str, object]], frontend: str, reserved: Collection[str]
) -> list[Key]:
    """The keys of the providers that `frontend` gets (`chosen`), one per variable, sorted by the
    variable: `VAR` of an `{env:VAR}` key, `file_variable` of a `{file:PATH}` key; each with the
    hosts of the providers of the key whose `url` is `https://`, each once, sorted. Exits 2,
    naming the providers, where two `{file:}` keys with different paths, or an `{env:}` and a
    `{file:}` key, give one variable, and, naming the providers and the variable, where an
    `{env:VAR}` key's VAR starts with one of BOX_PREFIXES, or is one of BOX_VARIABLES or of
    `reserved`."""
    found: dict[str, list[tuple[str, str | None, str | None]]] = {}
    for name, p in chosen(providers, frontend).items():
        if not isinstance(key := p.get("key"), str):
            continue
        # check() admits a `key` of the {env:...} or the {file:...} form only.
        if env := ENV_KEY.fullmatch(key):
            variable, path = env.group(1), None
        else:
            path = key.removeprefix("{file:").removesuffix("}")
            variable = file_variable(path)
        found.setdefault(variable, []).append((name, path, https_host(cast(str, p["url"]))))
    keys: list[Key] = []
    for variable, uses in sorted(found.items()):
        names = ", ".join(f"[{name}]" for name, _, _ in uses)
        paths = {path for _, path, _ in uses}
        if None in paths and len(paths) > 1:
            raise HarnessError(f"{names}: {variable} is both an {{env:}} and a {{file:}} key; rename one")
        if len(paths) > 1:
            raise HarnessError(
                f"{names}: two {{file:}} keys with different paths give one variable {variable}"
            )
        if None in paths and (
            variable.startswith(BOX_PREFIXES) or variable in BOX_VARIABLES or variable in reserved
        ):
            raise HarnessError(
                f"{names}: the {{env:}} key {variable} is a variable that the box needs; rename it"
            )
        hosts = tuple(sorted({host for _, _, host in uses if host is not None}))
        keys.append(Key(variable, uses[0][1], hosts))
    return keys


def merged(base, own):
    """`base` with `own` over it: a table that both hold merges, any other value of `own` replaces."""
    out = dict(base)
    for k, v in own.items():
        out[k] = merged(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def chosen(providers, frontend):
    """The providers of `providers` that `frontend` gets, in order."""
    return {n: p for n, p in providers.items() if frontend in p.get("frontends", FRONTENDS)}


def boxed(key: str, platform: str) -> str:
    """The `key` of a provider as the frontends read it on `platform`, a `sys.platform` value: on
    Linux a `{file:PATH}` key is `{env:VAR}` of the variable that sandbox/agentbox exports it in
    (`file_variable`); every other key, and every key on another platform, as written."""
    found = FILE_KEY.fullmatch(key)
    if platform == "linux" and found is not None:
        return f"{{env:{file_variable(found.group(1))}}}"
    return key


def opencode(providers: dict[str, Any], platform: str) -> dict[str, Any]:
    """{name: entry} of the `provider` object of opencode.jsonc on `platform`, a `sys.platform`
    value."""
    out = {}
    for name, p in chosen(providers, "opencode").items():
        entry = {
            "npm": APIS[p["api"]][0],
            **({"name": p["name"]} if "name" in p else {}),
            "options": {"baseURL": p["url"], **({"apiKey": boxed(p["key"], platform)} if "key" in p else {})},
        }
        if "models" in p:
            entry["models"] = {}
            for model, m in p["models"].items():
                base = {k: m[k] for k in ("name", "reasoning") if k in m}
                if "context" in m:
                    base["limit"] = {"context": m["context"], "output": m["output"]}
                if "effort" in m:
                    base["options"] = {"reasoningEffort": m["effort"]}
                entry["models"][model] = merged(base, m.get("opencode", {}))
        out[name] = merged(entry, p.get("opencode", {}))
    return out


def omp(providers: dict[str, Any], platform: str) -> dict[str, Any]:
    """{name: entry} of the `providers` of oh-my-pi's models.yml on `platform`, a `sys.platform`
    value."""
    out = {}
    for name, p in chosen(providers, "omp").items():
        url = p["url"].rstrip("/").removesuffix("/v1") if p["api"] == "anthropic" else p["url"]
        entry = {"baseUrl": url, "api": APIS[p["api"]][1]}
        if "key" in p:
            # check() admits a `key` of the {env:...} or the {file:...} form only.
            form = boxed(cast(str, p["key"]), platform)
            env = ENV_KEY.fullmatch(form)
            key = env or FILE_KEY.fullmatch(form)
            if key is None:
                raise HarnessError(f"[{name}]: `key` is {{env:VARIABLE}} or {{file:PATH}}")
            entry["apiKey"] = key.group(1) if env else "!cat " + key.group(1)
        if "models" in p:
            entry["models"] = []
            for model, m in p["models"].items():
                # A model without `reasoning` gets the agent's effort under oh-my-pi, and none under
                # OpenCode; `false` sends none.
                base = {
                    "id": model,
                    **({"name": m["name"]} if "name" in m else {}),
                    "reasoning": m.get("reasoning", False),
                }
                if "context" in m:
                    base |= {"contextWindow": m["context"], "maxTokens": m["output"]}
                # oh-my-pi sends no effort for a model without `reasoning`, and the default
                # disable mode of a Qwen model on a generic host sends `enable_thinking`, not
                # `reasoning_effort`.
                if "effort" in m:
                    base |= {
                        "reasoning": True,
                        "compat": {
                            "reasoningEffortMap": dict.fromkeys(LEVELS, m["effort"]),
                            "reasoningDisableMode": "none-effort",
                        },
                    }
                entry["models"].append(merged(base, m.get("omp", {})))
        out[name] = merged(entry, p.get("omp", {}))
    return out


# (label, providers.toml, expected OpenCode entries, expected oh-my-pi entries); None for an exit 2.
CASES = [
    (
        "an anthropic provider with an env key, a model and an oh-my-pi key",
        '[a]\napi = "anthropic"\nurl = "https://h/anthropic/v1"\nname = "A"\nkey = "{env:A_KEY}"\n'
        '[a.models.m]\nname = "M"\nreasoning = true\ncontext = 100\noutput = 10\n',
        {
            "a": {
                "npm": "@ai-sdk/anthropic",
                "name": "A",
                "options": {"baseURL": "https://h/anthropic/v1", "apiKey": "{env:A_KEY}"},
                "models": {"m": {"name": "M", "reasoning": True, "limit": {"context": 100, "output": 10}}},
            }
        },
        {
            "a": {
                "baseUrl": "https://h/anthropic",
                "api": "anthropic-messages",
                "apiKey": "A_KEY",
                "models": [
                    {"id": "m", "name": "M", "reasoning": True, "contextWindow": 100, "maxTokens": 10}
                ],
            }
        },
    ),
    (
        "an openai-compatible provider with a file key keeps its /v1 for oh-my-pi; a quoted model id stays",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:~/.config/k}"\n'
        '[o.models."org/m:7b"]\n',
        {
            "o": {
                "npm": "@ai-sdk/openai-compatible",
                "options": {"baseURL": "https://h/v1", "apiKey": "{file:~/.config/k}"},
                "models": {"org/m:7b": {}},
            }
        },
        {
            "o": {
                "baseUrl": "https://h/v1",
                "api": "openai-completions",
                "apiKey": "!cat ~/.config/k",
                "models": [{"id": "org/m:7b", "reasoning": False}],
            }
        },
    ),
    (
        "a frontend's own keys merge over the rest, of the provider and of a model",
        '[o]\napi = "openai-compatible"\nurl = "http://127.0.0.1:8080/v1"\nomp = { apiKey = "K" }\n'
        "opencode = { options = { timeout = 5 } }\n"
        '[o.models.m]\ncontext = 1\noutput = 1\nopencode = { tool_call = false, options = { reasoningEffort = "none" } }\n'
        "omp = { contextWindow = 2 }\n",
        {
            "o": {
                "npm": "@ai-sdk/openai-compatible",
                "options": {"baseURL": "http://127.0.0.1:8080/v1", "timeout": 5},
                "models": {
                    "m": {
                        "limit": {"context": 1, "output": 1},
                        "tool_call": False,
                        "options": {"reasoningEffort": "none"},
                    }
                },
            }
        },
        {
            "o": {
                "baseUrl": "http://127.0.0.1:8080/v1",
                "api": "openai-completions",
                "apiKey": "K",
                "models": [{"id": "m", "reasoning": False, "contextWindow": 2, "maxTokens": 1}],
            }
        },
    ),
    (
        "`frontends` limits a provider to OpenCode",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nfrontends = ["opencode"]\n',
        {"o": {"npm": "@ai-sdk/openai-compatible", "options": {"baseURL": "https://h/v1"}}},
        {},
    ),
    (
        "`effort` fixes the effort in both, and oh-my-pi's model reasons and sends it in every thinking format",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\n[o.models.m]\neffort = "none"\n',
        {
            "o": {
                "npm": "@ai-sdk/openai-compatible",
                "options": {"baseURL": "https://h/v1"},
                "models": {"m": {"options": {"reasoningEffort": "none"}}},
            }
        },
        {
            "o": {
                "baseUrl": "https://h/v1",
                "api": "openai-completions",
                "models": [
                    {
                        "id": "m",
                        "reasoning": True,
                        "compat": {
                            "reasoningEffortMap": {
                                "minimal": "none",
                                "low": "none",
                                "medium": "none",
                                "high": "none",
                                "xhigh": "none",
                                "max": "none",
                            },
                            "reasoningDisableMode": "none-effort",
                        },
                    }
                ],
            }
        },
    ),
    (
        "a frontend's own keys merge over `effort`",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\n[o.models.m]\nreasoning = false\neffort = "medium"\n'
        'opencode = { options = { reasoningEffort = "low", x = 1 } }\nomp = { compat = { reasoningEffortMap = { max = "high" } } }\n',
        {
            "o": {
                "npm": "@ai-sdk/openai-compatible",
                "options": {"baseURL": "https://h/v1"},
                "models": {"m": {"reasoning": False, "options": {"reasoningEffort": "low", "x": 1}}},
            }
        },
        {
            "o": {
                "baseUrl": "https://h/v1",
                "api": "openai-completions",
                "models": [
                    {
                        "id": "m",
                        "reasoning": True,
                        "compat": {
                            "reasoningEffortMap": {
                                "minimal": "medium",
                                "low": "medium",
                                "medium": "medium",
                                "high": "medium",
                                "xhigh": "medium",
                                "max": "high",
                            },
                            "reasoningDisableMode": "none-effort",
                        },
                    }
                ],
            }
        },
    ),
    ("an empty file", "", {}, {}),
    (
        "a blank effort",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\n[o.models.m]\neffort = " "\n',
        None,
        None,
    ),
    (
        "an effort that is no string",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\n[o.models.m]\neffort = 1\n',
        None,
        None,
    ),
    (
        "a literal key",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "sk-LITERAL"\n',
        None,
        None,
    ),
    (
        "a file key with a shell character",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:~/k;rm}"\n',
        None,
        None,
    ),
    ("an unknown api", '[o]\napi = "openai"\nurl = "https://h/v1"\n', None, None),
    ("no url", '[o]\napi = "openai-compatible"\n', None, None),
    ("an anthropic url without /v1", '[a]\napi = "anthropic"\nurl = "https://h/anthropic"\n', None, None),
    (
        "OpenCode's key baseURL at the top level",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nbaseURL = "https://h/v1"\n',
        None,
        None,
    ),
    (
        "an unknown frontend",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nfrontends = ["pi"]\n',
        None,
        None,
    ),
    ("no frontend", '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nfrontends = []\n', None, None),
    (
        "a context without an output",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\n[o.models.m]\ncontext = 1\n',
        None,
        None,
    ),
    (
        "OpenCode's model key limit",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\n'
        "[o.models.m]\nlimit = { context = 1, output = 1 }\n",
        None,
        None,
    ),
    (
        "a context of zero",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\n[o.models.m]\ncontext = 0\noutput = 1\n',
        None,
        None,
    ),
    ("a provider that is no table", 'o = "x"\n', None, None),
    (
        "a file key with a relative path",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:k/a}"\n',
        None,
        None,
    ),
    (
        "a file key with a .. segment after ~/",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:~/../a}"\n',
        None,
        None,
    ),
    (
        "a file key with a .. segment after /",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:/x/../a}"\n',
        None,
        None,
    ),
    (
        "a file key with an absolute path and a segment that only begins with ..",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:/x/..k}"\n'
        'frontends = ["opencode"]\n',
        {
            "o": {
                "npm": "@ai-sdk/openai-compatible",
                "options": {"baseURL": "https://h/v1", "apiKey": "{file:/x/..k}"},
            }
        },
        {},
    ),
    (
        "an env key in lower case",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{env:my_key}"\n',
        None,
        None,
    ),
    (
        "a file key of the root directory",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:/}"\n',
        None,
        None,
    ),
    (
        "a file key of the home directory",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:~/}"\n',
        None,
        None,
    ),
    (
        "a file key whose path ends in /",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:/x/}"\n',
        None,
        None,
    ),
    (
        "a file key whose last component is ~",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:/x/~}"\n',
        None,
        None,
    ),
    (
        "a file key of the root directory as /.",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:/.}"\n',
        None,
        None,
    ),
    (
        "a file key of the home directory as ~/.",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:~/.}"\n',
        None,
        None,
    ),
    (
        "a file key whose last component is .",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:/x/.}"\n',
        None,
        None,
    ),
    (
        "a file key whose last component only begins with .",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:~/.k}"\nfrontends = ["omp"]\n',
        {},
        {"o": {"baseUrl": "https://h/v1", "api": "openai-completions", "apiKey": "!cat ~/.k"}},
    ),
    (
        "a file key of another user's home directory",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:~k/a}"\n',
        None,
        None,
    ),
    (
        "a file key whose last component only begins with ~",
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:/x/~k}"\nfrontends = ["omp"]\n',
        {},
        {"o": {"baseUrl": "https://h/v1", "api": "openai-completions", "apiKey": "!cat /x/~k"}},
    ),
]
# CASES render for this platform, on which the frontends read a `{file:}` key from its file.
CASES_PLATFORM = "darwin"

# The providers of the platform cases: a file key, an env key, and a file key under oh-my-pi's own
# `apiKey`.
PLATFORM_PROVIDERS = (
    '[a]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:~/k/a-key}"\n'
    '[d]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{env:MY_KEY}"\n'
    '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\nkey = "{file:~/k/o}"\nomp = { apiKey = "OWN" }\n'
)
# platform -> ({provider: OpenCode's `options.apiKey`}, {provider: oh-my-pi's `apiKey`}).
PLATFORM_CASES = {
    "linux": (
        {"a": "{env:AGENTBOX_KEY_A_KEY}", "d": "{env:MY_KEY}", "o": "{env:AGENTBOX_KEY_O}"},
        {"a": "AGENTBOX_KEY_A_KEY", "d": "MY_KEY", "o": "OWN"},
    ),
    "darwin": (
        {"a": "{file:~/k/a-key}", "d": "{env:MY_KEY}", "o": "{file:~/k/o}"},
        {"a": "!cat ~/k/a-key", "d": "MY_KEY", "o": "OWN"},
    ),
}
# Every platform other than Linux renders as macOS does.
PLATFORM_CASES["freebsd14"] = PLATFORM_CASES["darwin"]

# The providers of the key cases, here and in sandbox.py: one with an {env:} key, first, so that
# the keys' order is not the file's; two that share one key file, one of oh-my-pi alone, one over
# plain HTTP, and one without a key.
KEYED = (
    '[d]\napi = "openai-compatible"\nurl = "https://keys.example.org/v1"\nkey = "{env:MY_KEY}"\n'
    '[a]\napi = "openai-compatible"\nurl = "https://keys.example.org/v1"\nkey = "{file:~/k/a-key}"\n'
    '[a2]\napi = "openai-compatible"\nurl = "https://keys.example.org/x/v1"\nkey = "{file:~/k/a-key}"\n'
    '[b]\napi = "openai-compatible"\nurl = "https://other.example.net/v1"\nkey = "{file:~/k/b.key}"\n'
    'frontends = ["omp"]\n'
    '[c]\napi = "openai-compatible"\nurl = "http://127.0.0.1:8080/v1"\nkey = "{file:~/k/c}"\n'
    '[l]\napi = "openai-compatible"\nurl = "http://127.0.0.1:8081/v1"\n'
)
# The variables that the key cases reserve, as sandbox.py reserves the forge variables; the last
# is neither in BOX_VARIABLES nor of BOX_PREFIXES.
RESERVED = ("GITLAB_TOKEN", "GIT_CONFIG_VALUE_3", "RESERVED_KEY")


def keyed(name: str, key: str, url: str = "https://h.example.org/v1", extra: str = "") -> str:
    """The table of an openai-compatible provider `name` with `key`, `url` and the lines `extra`."""
    return f'[{name}]\napi = "openai-compatible"\nurl = "{url}"\nkey = "{key}"\n{extra}'


# (label, providers.toml, frontend, the expected keys as (variable, path, hosts), or the words of
# the one-line message of an exit 2).
KEY_CASES: list[tuple[str, str, str, list[tuple[str, str | None, tuple[str, ...]]] | tuple[str, ...]]] = [
    (
        "opencode's keys of the shared providers",
        KEYED,
        "opencode",
        [
            ("AGENTBOX_KEY_A_KEY", "~/k/a-key", ("keys.example.org",)),
            ("AGENTBOX_KEY_C", "~/k/c", ()),
            ("MY_KEY", None, ("keys.example.org",)),
        ],
    ),
    (
        "oh-my-pi's keys of the shared providers",
        KEYED,
        "omp",
        [
            ("AGENTBOX_KEY_A_KEY", "~/k/a-key", ("keys.example.org",)),
            ("AGENTBOX_KEY_B_KEY", "~/k/b.key", ("other.example.net",)),
            ("AGENTBOX_KEY_C", "~/k/c", ()),
            ("MY_KEY", None, ("keys.example.org",)),
        ],
    ),
    ("claude's keys of the shared providers", KEYED, "claude", []),
    ("antigravity's keys of the shared providers", KEYED, "antigravity", []),
    (
        "a key of three https hosts, a query, a user, capitals and a port, sorted, and one without a host",
        keyed("x", "{file:/k/s}", "https://z.example.org?v=1")
        + keyed("y", "{file:/k/s}", "https://User@A.Example.ORG:8443/v1")
        + keyed("w", "{file:/k/s}", "https://m.example.org#f")
        + keyed("v", "{file:/k/s}", "https:///v1"),
        "opencode",
        [("AGENTBOX_KEY_S", "/k/s", ("a.example.org", "m.example.org", "z.example.org"))],
    ),
    (
        "the variable of the shipped key file",
        keyed("g", "{file:~/.config/api-keys/gwdg-token}"),
        "omp",
        [("AGENTBOX_KEY_GWDG_TOKEN", "~/.config/api-keys/gwdg-token", ("h.example.org",))],
    ),
    (
        "a last component of + . and digits",
        keyed("g", "{file:~/k/x+1.2}"),
        "omp",
        [("AGENTBOX_KEY_X_1_2", "~/k/x+1.2", ("h.example.org",))],
    ),
    (
        "two paths on one variable in another frontend's providers",
        keyed("p", "{file:~/k/a-key}", extra='frontends = ["omp"]\n') + keyed("q", "{file:~/j/a.key}"),
        "opencode",
        [("AGENTBOX_KEY_A_KEY", "~/j/a.key", ("h.example.org",))],
    ),
    (
        "two paths on one variable",
        keyed("p", "{file:~/k/a-key}") + keyed("q", "{file:~/j/a.key}"),
        "opencode",
        ("[p]", "[q]", "AGENTBOX_KEY_A_KEY"),
    ),
    ("an env key of an agentbox variable", keyed("p", "{env:AGENTBOX_GITHUB_TOKENS}"), "omp", ("[p]",)),
    ("an env key of a reserved variable", keyed("p", "{env:GIT_CONFIG_VALUE_3}"), "omp", ("[p]",)),
    ("an env key of the first reserved variable", keyed("p", "{env:GITLAB_TOKEN}"), "omp", ("[p]",)),
    (
        "an env key of a reserved variable that the box does not name",
        keyed("p", "{env:RESERVED_KEY}"),
        "omp",
        ("[p]", "RESERVED_KEY"),
    ),
    (
        "an env key and a file key of one variable",
        keyed("p", "{env:AGENTBOX_KEY_X}") + keyed("q", "{file:~/k/x}"),
        "opencode",
        ("[p]", "[q]", "AGENTBOX_KEY_X", "both"),
    ),
    ("an env key of an AGENTBOX_KEY_ variable alone", keyed("p", "{env:AGENTBOX_KEY_X}"), "omp", ("[p]",)),
    (
        "an env key whose name only ends in a reserved variable",
        keyed("p", "{env:MY_PATH}"),
        "omp",
        [("MY_PATH", None, ("h.example.org",))],
    ),
    (
        "an env key whose name only begins like git's configuration variables",
        keyed("p", "{env:GIT_CONFIGURED}"),
        "omp",
        [("GIT_CONFIGURED", None, ("h.example.org",))],
    ),
    *(
        (f"an env key of the box's variable {name}", keyed("p", f"{{env:{name}}}"), "opencode", ("[p]", name))
        for name in (
            "PATH",
            "HOME",
            "AGENTBOX",
            "GIT_CONFIG_COUNT",
            "GIT_CONFIG_KEY_0",
            "GIT_CONFIG_PARAMETERS",
            "GITLAB_HOST",
            "GITLAB_ACCESS_TOKEN",
            "OAUTH_TOKEN",
            "GIT_TERMINAL_PROMPT",
            "GLAB_CONFIG_DIR",
            "GH_CONFIG_DIR",
            "UV_CACHE_DIR",
            "TEXMFVAR",
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
            "NO_PROXY",
            "SSL_CERT_FILE",
            "NODE_EXTRA_CA_CERTS",
            "REQUESTS_CA_BUNDLE",
            "CURL_CA_BUNDLE",
            "GIT_SSL_CAINFO",
            "DENO_CERT",
        )
    ),
    # A lower-case name of a variable that the box needs: check() refuses it, as ENV_KEY admits no
    # lower-case name, so frontend_keys never sees it.
    *(
        (
            f"an env key of {name}, in lower case, which check() refuses",
            keyed("p", f"{{env:{name}}}"),
            "opencode",
            ("[p]",),
        )
        for name in ("http_proxy", "https_proxy", "all_proxy", "no_proxy", "npm_config_cache")
    ),
]


def selftest():
    """CASES and the missing file: (number of cases, number wrong)."""
    n = wrong = 0

    def report(ok, label):
        nonlocal n, wrong
        n, wrong = n + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  providers: {label}")

    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "providers.toml"
        for label, text, expected_opencode, expected_omp in CASES:
            path.write_text(text)
            try:
                table = load(path)
                got = (opencode(table, CASES_PLATFORM), omp(table, CASES_PLATFORM))
                message = ""
            except HarnessError as e:
                got, message = None, str(e)
            if expected_opencode is None:
                report(
                    got is None and str(path) in message and "LITERAL" not in message,
                    f"{label} exits 2, names the file and holds no key: {message or got}",
                )
            else:
                report(got == (expected_opencode, expected_omp), f"{label}: {got}")
        report(load(pathlib.Path(tmp) / "missing.toml") == {}, "a missing file holds no provider")
        path.write_text(PLATFORM_PROVIDERS)
        table = load(path)
        for platform, (expected_opencode, expected_omp) in PLATFORM_CASES.items():
            keys = (
                {name: entry["options"].get("apiKey") for name, entry in opencode(table, platform).items()},
                {name: entry.get("apiKey") for name, entry in omp(table, platform).items()},
            )
            report(
                keys == (expected_opencode, expected_omp),
                f"on {platform}, OpenCode's options.apiKey and oh-my-pi's apiKey of a file key, an env key "
                f"and a file key under oh-my-pi's own apiKey: {keys}",
            )
        for label, text, frontend, expected in KEY_CASES:
            path.write_text(text)
            try:
                got: object = [
                    (k.variable, k.path, k.hosts) for k in frontend_keys(load(path), frontend, RESERVED)
                ]
                message = ""
            except HarnessError as e:
                got, message = None, str(e)
            if isinstance(expected, tuple):
                report(
                    got is None and "\n" not in message and all(w in message for w in expected),
                    f"{label} exits 2 with one line that names {', '.join(expected)}: {message or got}",
                )
            else:
                report(got == expected, f"{label}, {frontend}: {got or message}")
    return n, wrong
