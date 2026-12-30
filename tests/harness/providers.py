"""The cases of `harness.providers`: provider rendering for OpenCode and oh-my-pi, platform-specific
key handling, `frontend_keys`, and schema refusals."""

import pathlib
import tempfile
from collections.abc import Callable
from typing import Any

from harness import HarnessError
from harness.providers import frontend_keys, load, omp, opencode

type ProviderCase = tuple[str, str, dict[str, Any] | None, dict[str, Any] | None]
type KeyExpected = list[tuple[str, str | None, tuple[str, ...]]] | tuple[str, ...]

# (label, providers.toml, expected OpenCode entries, expected oh-my-pi entries); None for an exit 2.
CASES: list[ProviderCase] = [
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
        "[o.models.m]\ncontext = 1\noutput = 1\n"
        'opencode = { tool_call = false, options = { reasoningEffort = "none" } }\n'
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
        "`effort` fixes the effort in both, and oh-my-pi's model reasons and sends it in every thinking "
        "format",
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
        '[o]\napi = "openai-compatible"\nurl = "https://h/v1"\n[o.models.m]\nreasoning = false\n'
        'effort = "medium"\nopencode = { options = { reasoningEffort = "low", x = 1 } }\n'
        'omp = { compat = { reasoningEffortMap = { max = "high" } } }\n',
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
PLATFORM_CASES: dict[str, tuple[dict[str, str], dict[str, str]]] = {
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

# The providers of the key cases: one with an {env:} key, first, so that the keys' order is not
# the file's; two that share one key file, one of oh-my-pi alone, one over plain HTTP, and one
# without a key.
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
KEY_CASES: list[tuple[str, str, str, KeyExpected]] = [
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


def _render_cases(report: Callable[[object, str], None], path: pathlib.Path) -> None:
    for label, text, expected_opencode, expected_omp in CASES:
        path.write_text(text)
        try:
            table = load(path)
            got: tuple[dict[str, Any], dict[str, Any]] | None = (
                opencode(table, CASES_PLATFORM),
                omp(table, CASES_PLATFORM),
            )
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
    report(load(path.parent / "missing.toml") == {}, "a missing file holds no provider")


def _platform_and_key_cases(report: Callable[[object, str], None], path: pathlib.Path) -> None:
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
            got_keys: object = [
                (k.variable, k.path, k.hosts) for k in frontend_keys(load(path), frontend, RESERVED)
            ]
            message = ""
        except HarnessError as e:
            got_keys, message = None, str(e)
        if isinstance(expected, tuple):
            report(
                got_keys is None and "\n" not in message and all(w in message for w in expected),
                f"{label} exits 2 with one line that names {', '.join(expected)}: {message or got_keys}",
            )
        else:
            report(got_keys == expected, f"{label}, {frontend}: {got_keys or message}")


def selftest() -> tuple[int, int]:
    """CASES and the missing file: (number of cases, number wrong)."""
    n = wrong = 0

    def report(ok: object, label: str) -> None:
        nonlocal n, wrong
        n, wrong = n + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  providers: {label}")

    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "providers.toml"
        _render_cases(report, path)
        _platform_and_key_cases(report, path)
    return n, wrong
