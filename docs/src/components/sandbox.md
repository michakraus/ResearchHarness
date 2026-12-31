# The srt settings of the CLI frontends

`srt`, the sandbox runtime, runs one process and everything that it starts inside one sandbox. It
reads one settings file. `harness install` writes one such file for each CLI frontend that the
profile's `[setup]` chooses:

```text
~/.config/research-harness/sandbox/claude.json
~/.config/research-harness/sandbox/opencode.json
~/.config/research-harness/sandbox/omp.json
~/.config/research-harness/sandbox/antigravity.json
```

The launcher `agentbox` starts a frontend under `srt` with its file, as
[the launcher](#the-launcher-agentbox) describes. A frontend that starts without it does not read
the file.

The files come from two sources. The `sandbox` section of the Claude Code settings template,
`settings/settings.proposal.json`, stays the source of the lists that every frontend shares: the
write paths, the write and read denies, the credential files and the network rules, with the
domains that `settings/network.toml` and the profile's overlay give. The policy file
`sandbox/policy.toml` holds only what `srt` adds to them. `lib/harness/sandbox.py` renders the
files from both.

## The policy file

`sandbox/policy.toml` has a table `[read]` and a table `[frontend.<name>]` for each of `claude`,
`opencode`, `omp` and `antigravity`. Every path starts with `~/`.

| key | what it holds |
|:--|:--|
| `read.allow` | the paths that every frontend reads under the read limit |
| `frontend.<name>.state` | the frontend's own directories and files, which it reads and writes |
| `frontend.<name>.deny_write` | write denies that the frontend adds to the template's |
| `frontend.<name>.own` | the template's deny entries that the frontend reads itself: its own credential files, by name, and a file that it reads only, which a write deny above it keeps read-only |
| `frontend.<name>.read_files` | files below a read deny directory that the frontend reads and does not write |
| `frontend.<name>.network` | hosts that the frontend itself reaches, which its file adds to the template's `allowedDomains` |
| `frontend.<name>.mach_lookup` | macOS services, each by its exact name, that the frontend itself looks up over XPC or Mach |

The read limit denies reads of the whole home directory and allows the paths of `read.allow`
again. `~/.opencode/bin` is among them, where OpenCode's installer puts the program on Linux;
without it, `agentbox opencode` finds no program inside the sandbox. `~/.elan` is among them,
elan's home with the Lean toolchains: without it, elan fails with `could not create home
directory`, and neither `lake` nor the `lean-lsp` MCP server runs inside the sandbox. A path
that the template denies stays hidden inside an allowed path: in `srt` a deny inside an allowed
path wins. Each frontend's `own` lifts its own credential files from the deny lists of its file
alone, and every frontend that does not name a file in its `own` still denies reads of it:

| frontend | `own` |
|:--|:--|
| `claude` | `~/.claude.json`, `~/.claude/.credentials.json`, `~/.config/anthropic/credentials` |
| `opencode` | `~/.local/share/opencode/auth.json`, `~/.local/share/opencode/mcp-auth.json`, `~/.config/kaimon/auth-token` |
| `omp` | `~/.omp/agent/agent.db`, `~/.omp/agent/agent.db-wal`, `~/.omp/agent/.env`, `~/.config/kaimon/auth-token` |
| `antigravity` | `~/.gemini/jetski-standalone-oauth-token`, `~/.gemini/config/mcp_config.json` |

Kaimon's token `~/.config/kaimon/auth-token` is shared: OpenCode reads it in its configuration,
and oh-my-pi reads it in the header command of its connection to Kaimon. Neither writes it, and
the write deny `~/.config` above it stays in both files, so the token stays read-only. The files
of `claude` and `antigravity` deny its read: Claude Code and Antigravity keep Kaimon's bearer in
their own configuration, `~/.claude.json` and `~/.gemini/config/mcp_config.json`.

Claude Code writes `~/.claude.json` itself; a write deny of it would stop the whole process under
`srt`. The cost is that a command that a frontend runs can also read the frontend's own files, and
write those that the frontend writes, because the sandbox of the whole process cannot tell the
frontend from its own shell.

Claude Code reads its Anthropic profile in `~/.config/anthropic/`. Before a token refresh it makes
the lock directory `~/.config/anthropic/credentials.lock`, and the refresh rewrites a file in
`~/.config/anthropic/credentials`. So `claude`'s `state` holds both paths, and its `own` holds the
credentials directory, which the template denies to every other frontend. `agy` keeps its Google
login in the login keychain, which the read limit hides; its file
`~/.gemini/jetski-standalone-oauth-token` is in `antigravity`'s `own` and denied to every other
frontend. `~/.gemini/config/mcp_config.json` is in both `antigravity`'s `own` and its
`deny_write`, so `agy` can read its MCP configuration while no command in `agentbox agy` can modify
it and every other frontend denies reads of it.

No frontend has a `read_files` entry; the key stays, so that a file that no provider names can be
added by hand. On every platform other than Linux, a frontend's read files are its `read_files`
followed by the `PATH` of each `{file:PATH}` key of its providers in `providers.toml`, as written,
each once: OpenCode reads such a key by file, and oh-my-pi with `cat` inside the box. A key file
has no deny entry of its own, so `own` cannot lift it; and `~/.config` is a write deny, so a key
file below it stays read-only. On Linux the read files are the policy's `read_files` alone: the
frontends read their file keys from the variables that `agentbox` exports
([The masked provider keys](#the-masked-provider-keys)). A key file that the template denies by
name, such as `~/.claude.json`, stops the install on macOS with status 2. `claude` denies writes
to `~/.claude/statusline-command.sh` and `~/.config/claudex/statusline-command.sh`; oh-my-pi adds
the write denies `~/.omp/agent/config.yml`, `~/.omp/agent/extensions`, `~/.omp/agent/models.yml`
and `~/.omp/agent/mcp.json`; and `antigravity` denies writes to `~/.gemini/config/hooks.json`,
`~/.gemini/config/hooks`, `~/.gemini/config/guard-paths.json`, `~/.gemini/config/mcp_config.json`,
`~/.gemini/config/config.json`, `~/.gemini/config/harness-grants.json` and
`~/.gemini/antigravity-cli/settings.json`.

`claude`'s `network` starts with `platform.claude.com`, where Claude Code refreshes its sign-in
token, and `antigravity`'s with `agy`'s three hosts: `oauth2.googleapis.com`, where it refreshes
its login token, `daily-cloudcode-pa.googleapis.com`, where it checks its eligibility and calls its
model, and `www.googleapis.com`, where it reads the account. Every frontend's `network` ends with
Kaimon's `127.0.0.1:2828`, which the relay of [the launcher](#the-launcher-agentbox) reaches
through the proxy on Linux; it is the whole `network` of the other two frontends. An entry is
`host` or `host:port`: `host` is `localhost`, a name of two or more labels, or `*.` before such a
name, and `port` is 1 to 65535 with no leading zero. Each form is one that `srt` takes in
`allowedDomains`, so no entry makes `srt` refuse the file. The user's own hosts for a frontend go
in a `[frontend.<name>]` table of the overlay `network.toml` beside the profile
([The profile](../profile.md)), not in this file.

`omp`'s `mach_lookup` starts with `mul-xpc (Apple)_OpenStep`, the macOS spell service. oh-my-pi's
typo detection, the setting `spelling.typoDetection`, which is on by default, asks it for each word
of the prompt. `srt`'s profile allows a fixed list of services, without this one, so the lookup
fails and AppKit prints the refusal into the terminal. The service receives the prompt's words and
can write learned words to `~/Library/Spelling`. The name holds the language of the system's
spelling setting: `mul` is *automatic by language*, and a fixed language has another name, which
needs its own entry.

Every frontend's `mach_lookup` holds `com.apple.trustd.agent`, the trust service: it is the whole
list of `claude`, `opencode` and `antigravity`, and follows the spell service in `omp`'s. `gh`,
which every frontend runs, and `agy` are Go programs, and on macOS Go checks a TLS certificate
through this service; without it every request of either fails with `x509: OSStatus -26276`.
`srt` names the service a possible path for data out of the sandbox, and allows it otherwise only
with its setting `enableWeakerNetworkIsolation`. The settings template's
`network.allowMachLookup` names the same service for Claude Code's own sandbox, which `claudex`
runs and which reads the settings that `harness install` writes from the template, not these
files; a case of `harness test sandbox` checks that
it equals `claude`'s `mach_lookup` here. Julia's `libcurl` on macOS checks a certificate through
the service too.

`harness install` exits with status 2 on a policy file with an unknown key, a missing key or
frontend, a value that is not a list of strings, a path that does not start with `~/`, a path
with a `..` segment, which could leave the home directory, a `network` entry of another form, or
a `mach_lookup` entry that is empty or holds `*` or a control character: `srt` reads a trailing
`*` as a prefix of names, so the policy names each service whole. The message names the key or
the path.
It also exits with status 2 on a `read_files` path that is itself an entry of the frontend's read
denies, compared as paths after the `~` expansion, so `~/x/`, `~//x` and `~/./x` are `~/x`, and
`~/` is the home directory; such a file goes in `own`.

## The rendering rules

`srt_settings` gives one frontend's object, with the keys `network`, `filesystem` and `allowPty`
and, on Linux, `credentials` (*The masked forge tokens* and *The masked provider keys* below):

| key | value |
|:--|:--|
| `network.allowedDomains` | the template's, in order; then the frontend's `network` of the policy; then that of the overlay's `[frontend.<name>]` table; without each entry of the policy or the overlay whose host, its `:port` cut off, an entry of `deniedDomains` without a port matches |
| `network.deniedDomains` | the template's, or `[]` where it has none; `srt` refuses a file without the key |
| `network.allowLocalBinding` | the template's |
| `network.allowMachLookup` | the frontend's `mach_lookup`, in order, each name once; no such key where it is empty |
| `network.tlsTerminate` | on Linux only: `excludeDomains`, each entry of `allowedDomains`, in order, that holds no `:` and covers no inject host of `credentials.envVars` |
| `filesystem.allowWrite` | the template's, without each entry at or below another frontend's `state` path; then the frontend's `state`; then the real path of `$TMPDIR`, where it is set and not empty |
| `filesystem.denyWrite` | the template's, without the frontend's `own` and without each literal entry other than the home directory that lies strictly above a path of the frontend's `state`; then its `deny_write` |
| `filesystem.denyRead` | the home directory; then the template's; then each path of `credentials.files`; without the frontend's `own`; each literal entry other than the home directory that lies strictly above a path of the frontend's read files written as the entry followed by `/*`, in its place |
| `filesystem.allowRead` | `read.allow`; then the frontend's `state`; then its `own`; then its read files: its `read_files`, and on every platform other than Linux then the `PATH` of each `{file:PATH}` key of its providers ([The policy file](#the-policy-file)) |
| `credentials.envVars` | on Linux only: the forge tokens that `agentbox` exports, then the frontend's provider keys, each masked for the hosts that need it (*The masked forge tokens* and *The masked provider keys* below) |
| `allowPty` | `true`, for every frontend; `srt` then allows pseudo-terminals, which the frontend's terminal user interface needs, on macOS only ([The launcher `agentbox`](../safeguards/sandbox.md#the-launcher-agentbox)) |

Each `~` and `~/` prefix becomes the home directory, so the files hold absolute paths. A list holds
no entry twice, and the first occurrence keeps its place. "At or below" compares whole path
components: `~/.claude.json` is not below `~/.claude`. So no frontend's file allows a write to
another frontend's state. A glob of the template, such as `~/Research/**/.git/hooks`, passes
through after the expansion.

`srt` emits the write denies after the write allows, so a write deny above a `state` path would
refuse every write to it. A frontend's file therefore leaves out each literal write deny of the
template that lies strictly above one of its `state` paths, compared as paths after the `~`
expansion, so `~/x/` and `~//x` are `~/x`. The home directory and a glob stay, and so does an entry
equal to a `state` path unless `own` names it. `srt` denies a write by default, so without the
entry a write below it passes only where `allowWrite` names the path. In the shipped files this
leaves the write deny `~/.config` out of `claude`'s file alone, which keeps the template's write
deny below it, `~/.config/systemd/user`.

A file below a read deny directory is read by name, through a glob. `srt` emits a literal read
deny that lies inside a read allow after the allows, so a file allow below it never takes effect;
it emits a glob read deny without each file allow that the glob covers. So on macOS, where a
provider of OpenCode or oh-my-pi names a key file below `~/.config/api-keys`, that frontend's file
turns the literal `~/.config/api-keys` into `~/.config/api-keys/*`, and the key files join
`allowRead`; every other file keeps the literal entry, and so does every file on Linux. The glob
ends in `/*`, not `/**`: `srt` strips a trailing `/**` before it tells a glob from a literal, so
`D/**` is the literal `D` again. `D/*` covers everything below `D` and not `D` itself, so such a
frontend can list the names in `~/.config/api-keys` and read no other file there. An entry that
holds `*`, `?`, `[` or `]` is a glob already and stays as it is, and the home directory is the
read limit and is never converted. The `own` files join `allowRead` for the same reason:
oh-my-pi's `~/.omp/agent/.env` lies below the template's glob `~/**/.env`, and only a file allow
lifts it there.

A frontend's `network` entries reach its own file alone. A deny entry without a port matches a
host as it does in the network lists (`lib/harness/network.py`), case folded: the same host, any
host for `*`, and a host or `*.` form below `*.X`. A deny entry with a port leaves the entry in
place, and `srt`, which checks `deniedDomains` first, refuses that port alone. An entry that the
template's list already holds stays once, at the template's place.

The template's `excludedCommands` is not carried: under `srt` the whole process is inside the
sandbox, so no command can run outside it.

### The masked forge tokens

On Linux, `srt_settings` leaves the forge token store `~/.config/research-harness/forge` out of
each frontend's `own`, so the file denies its reads, as the template does, and `allowRead` does not
hold it; the policy file still names it in `own`, for macOS. `srt` then masks the tokens that
`agentbox` exports ([The forge tokens](#the-forge-tokens)): inside the box each variable holds a
sentinel in place of a token, and `srt`'s proxy swaps the sentinel back in a request to an inject
host. `credentials.envVars` starts with 18 entries, in this order:

| variable | `extract` | inject hosts |
|:--|:--|:--|
| `AGENTBOX_GITHUB_TOKENS` | `[A-Za-z0-9-]+=([A-Za-z0-9_.-]+)` | `github.com`, `api.github.com` and `uploads.github.com` |
| `GITLAB_TOKEN` | none: the whole value | the host names of the store other than `github.com`, sorted |
| `GIT_CONFIG_VALUE_0` to `GIT_CONFIG_VALUE_15` | `^Authorization: Basic ([A-Za-z0-9+/=]+)$` | `github.com`, then the store's other host names, sorted |

Each entry has mode `mask`, and each `extract` has `onExtractNoMatch` `deny`: a value that the
pattern does not match is unset in the box, where the default `warn` would leave the real token.
The host names of the store are the names of its directories, which `harness install` reads; the
install exits with status 2 on a store that it cannot list and on a directory whose name is no
host name in lower case, as for `forge.gitconfig`. The 18 variables are the same whatever the store
holds, so a token that the store gains after the install never reaches the box unmasked. Until the
next install, its variable is either of mode `deny`, and unset, or masked for the hosts that the
install read. A GitLab token that the store gains after an install that read only `github.com`
goes into a git header, whose variable `srt` swaps in at `github.com`; and where a new GitLab host
replaces the one that the install read, `srt` swaps `GITLAB_TOKEN` in at the old host. An inject
host stays only where an entry of `allowedDomains`, its `:port` cut off, covers it as `srt` matches
them: an entry `*.x` a strict subdomain of `x`, any other entry the same host, without case. `srt`
refuses the whole file on an inject host that `allowedDomains` does not cover, and on an empty
list, so a variable with no inject host left is `{"name": …, "mode": "deny"}` instead: `srt` unsets
it in the box.

`srt` swaps a sentinel only in a connection that it terminates, so the file also sets
`network.tlsTerminate`; with it `srt` gives the box a trust bundle of its own certificate
authority and Node's roots. `excludeDomains` holds each entry of `allowedDomains` that covers no
inject host, so `srt` terminates TLS only at the hosts of the other entries, such as every
subdomain of `github.com` that `*.github.com` covers. An entry with a port stays out of
`excludeDomains`, which refuses one; Kaimon's `127.0.0.1:2828` is plain HTTP, and `srt` passes a
`CONNECT` that does not start a TLS handshake as an opaque tunnel.

Two limits hold. `srt` swaps a sentinel in the body of a request too, so a command in the box can
still send a token to each inject host of its variable, in an issue comment through
`api.github.com` for example, and the token of a git header to every forge of the store; the
masking keeps the token from every other host (K278). And Julia's `LibGit2` reads no
`GIT_CONFIG_*` variable and cannot read the store in the box, so Pkg fetches a private repository
without a token unless `JULIA_PKG_USE_CLI_GIT=true` routes it through the git program (K279).
On macOS the files keep the store as a read allow and have neither key: Go checks a certificate
there through the system, not `SSL_CERT_FILE`, so `gh` would refuse `srt`'s certificates.

### The masked provider keys

On Linux, `credentials.envVars` holds after the 18 forge entries one entry for each key of the
providers that the frontend gets from `providers.toml` beside the profile, sorted by the name of
its variable:

| key in `providers.toml` | variable |
|:--|:--|
| `{file:PATH}` | `AGENTBOX_KEY_` followed by the last component of `PATH`, in upper case, with `_` for each character other than `A-Z` and `0-9`: `~/.config/api-keys/gwdg-token` is `AGENTBOX_KEY_GWDG_TOKEN` |
| `{env:VAR}` | `VAR` |

One key file gives one variable, whatever the number of providers that read it. Each entry has
mode `mask` and no `extract`: `srt` replaces the whole value with one sentinel. Its inject hosts
are the hosts of the key's providers whose `url` starts with `https://`, in lower case and without
the port, each once, sorted, and of those only the hosts that `allowedDomains` covers, as for the
forge tokens. A key with no such host is `{"name": …, "mode": "deny"}`, which `srt` unsets in the
box. So the key of a provider at an `http://` URL, such as a server on `127.0.0.1`, is masked for no
host: `srt` swaps a sentinel over plain HTTP only with `credentials.allowPlaintextInject`, which
the file does not set. The inject hosts join those that `excludeDomains` leaves out, so `srt`
terminates TLS at each of them. `claude` and `antigravity` get no provider, so their
files hold the 18 forge entries alone. On macOS the files have no `credentials`, with keys or
without.

On Linux the frontends read a `{file:}` key from its variable: `harness install` writes it into
OpenCode's `options.apiKey` as `{env:AGENTBOX_KEY_<NAME>}` and into oh-my-pi's `apiKey` as
`AGENTBOX_KEY_<NAME>`. Every Linux sandbox profile generated by that install denies reads of
the chosen frontends' key files through `credentials.files`, even in a readable directory.
The install refuses Linux key paths with glob characters (`*`, `?`, `[`, or `]`) because srt
could interpret them as patterns. A frontend that starts outside `agentbox` on Linux reads an
unset variable and has no key from a file. On macOS the frontends read the key files, which
their files allow ([The policy file](#the-policy-file)).
A frontend's own `apiKey`, in its `opencode` or `omp` table of `providers.toml`, replaces the
rendered key; `agentbox` neither exports nor masks it.

`harness install` exits with status 2, with one line that names the providers, where two
`{file:}` keys of one frontend with different paths give one variable, where an `{env:}` and a
`{file:}` key give one variable, and where an `{env:VAR}` key's `VAR` is a variable that the box
needs: one that starts with `AGENTBOX_` or `GIT_CONFIG_`, one of the 18 forge variables, `PATH`,
`HOME`, a variable that `agentbox` assigns or removes, `AGENTBOX` among them, or one that `srt`
sets in the box, its proxy variables `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY` and `NO_PROXY` and
its certificate variables `SSL_CERT_FILE`, `NODE_EXTRA_CA_CERTS`, `REQUESTS_CA_BUNDLE`,
`CURL_CA_BUNDLE`, `GIT_SSL_CAINFO` and `DENO_CERT`. A `VAR` is upper case: an `{env:}` key in
lower case, such as `{env:https_proxy}`, is no key form and exits with status 2. It exits with
status 2, naming the file and the provider, on a `{file:PATH}` whose `PATH` starts with neither
`~/` nor `/`, holds a `..` segment, or ends in an empty component or the component `.` or `~`,
such as `{file:/}`, `{file:/.}` and `{file:~/}`, and, naming `providers.toml` and `PATH` as
written, on a `{file:PATH}` key of a chosen frontend whose `PATH` is a directory or a symbolic link
to one. With a frontend chosen, each of these stops the install on every platform.

## The install

`harness install` renders the Claude Code settings template as it does for
`~/.claude/settings.json`, with the profile and the network overlay, and gives its `sandbox`
object to `srt_settings`. It writes each file as JSON indented by two spaces, with the keys in the
order above and a final newline. The files belong to no frontend's plan: a change of them prints
no restart line. A frontend that `[setup]` does not choose gets no file, and with no frontend
chosen the install renders no file. The install does not change what it writes to
`~/.claude/settings.json`. Because it renders the template with the network overlay for every
chosen frontend, a broken overlay stops the install with status 2 also when `claude` is not
chosen, for example an `allow` entry that is a URL. It also exits with status 2 on a `network`
entry of any frontend, chosen or not, once one is chosen, from the policy or the overlay, whose
host matches a `fetch` host of the network lists as a deny entry would, because a command of that
frontend would reach the host; a `fetch` host that a `deny` entry without a port removes is no
conflict. The message names the frontend's key, the entry and the host.

With at least one frontend chosen, the install also copies the shared shell library
`sandbox/lib.sh` to `~/.config/research-harness/sandbox/lib.sh`, the launcher `sandbox/agentbox` to
`~/.local/bin/agentbox`, and the gh wrapper `scripts/gh-token.py` to `~/.local/bin/gh`, the last
two with mode 755 in a directory that a session cannot write ([The forge tokens](#the-forge-tokens)).
On macOS it also copies `scripts/sealed.py` there three times, as `ghx`, `glabx` and
`git-credential-sealed`, each with mode 755 (*The sealed secrets* below). With `claude` chosen it
also copies the launcher `sandbox/claudex` to `~/.local/bin/claudex`, mode 755, on every platform
([The launcher `claudex`](../safeguards/sandbox.md#the-launcher-claudex)), and writes Claude
Code's override beside the settings files:

```text
~/.config/research-harness/sandbox/claude-inner-off.json   {"sandbox": {"enabled": false}}
```

A launcher, a wrapper or a copy of `sealed.py` whose mode differs from 755 is a change, as a file
whose bytes differ is.

On Linux the install also writes, after the settings files, one key list for each chosen
frontend, which `agentbox` reads (*The provider keys* below):

```text
~/.config/research-harness/sandbox/<frontend>.keys   one line "<variable> <path>" per {file:} key
```

Each line names the variable of a `{file:}` key of the frontend's providers and its path, with
`~/` expanded to the home directory, sorted by the variable; a frontend without such a key gets
an empty file, so a list never outlives the masking of a removed provider. The list holds names
and paths, never a key. It is a snapshot of the install: a key file that a provider names after
the install reaches no box until the next install writes the list and the masking again. On
macOS the install writes no key list.

The install writes nothing through a symlink. So where `~/.local/bin` is a symlink and a frontend
is chosen, `harness install --apply` exits with status 2, writes nothing, and names the path and
the symlink.

## The launcher agentbox

`agentbox` is a POSIX `sh` script that starts one CLI frontend under `srt`:

```sh
agentbox <frontend> [args...]
```

The frontends are the commands `claude`, `opencode`, `omp` and `agy`. `agentbox` runs

```sh
~/.local/bin/srt --settings "$AGENTBOX_SETTINGS" -- <program> <extra> <args...>
```

with `exec`, so the exit status of `srt` is its own. `AGENTBOX_SETTINGS` is the settings file of
the session that the worktree broker writes, or, where the broker gives no address,
`~/.config/research-harness/sandbox/<policy name>.json` (*The worktree broker* below).
The policy name is `antigravity` for `agy`
and the frontend's name otherwise. `<program>` is the path that `command -v` gives on the caller's
`PATH` without each entry that matches `*/cmux-cli-shims/*` or `*/cmux-cli-shims`. In a cmux
terminal the first `claude` on the `PATH` is a shim of cmux, which `srt` cannot read; the shim
itself skips the same entries to find the real `claude` where the cmux wrapper is absent. A
`claude` under `agentbox` therefore runs without the cmux wrapper. The filter decides only which
program runs: the program gets the caller's `PATH` unchanged. The caller's arguments follow
`<extra>`, except where the row of `opencode` below says otherwise, each passed as one argument,
unchanged. The `--` ends the options of `srt`, which
otherwise reads a `--settings` of the frontend as its own.

| frontend | `<extra>` | why |
|:--|:--|:--|
| `claude` | `--settings ~/.config/research-harness/sandbox/claude-inner-off.json` | Claude Code's own sandbox fails inside the sandbox of `srt`, so the override turns it off |
| `opencode` | `--standalone`, after the first argument where that argument does not start with `-` | OpenCode runs its server as its own child inside the sandbox, not in a background service that a run outside the launcher could have started. OpenCode takes the flag after a subcommand or a directory and refuses it before a subcommand, so `agentbox opencode run …` runs `opencode run --standalone …`; a subcommand without the flag, such as `mcp`, fails with OpenCode's own error |
| `omp` | `--approval-mode yolo` | oh-my-pi runs its tools without a prompt; the sandbox of `srt` is the boundary |
| `agy` | nothing | |

The frontend gets `AGENTBOX=1`, the three cache variables below, the variables of the worktree
broker below, the variables of the forges ([The forge tokens](#the-forge-tokens)) and, on Linux,
the provider keys below in its environment; every other
variable stays the caller's, but `GITLAB_ACCESS_TOKEN` and `OAUTH_TOKEN`, which `agentbox`
removes. `agentbox` runs only the `srt` in `~/.local/bin`, never one found on the `PATH`. So it
starts nothing before `harness setup` has installed `srt` in `~/.local/bin`.

Each run makes one new directory with `mktemp -d "${TMPDIR:-/tmp}/agentbox.XXXXXX"`, below
`$TMPDIR`, or below `/tmp` where `TMPDIR` is unset or empty, with the subdirectories `npm`, `uv`,
`texmf-var`, `glab` and `gh`. The sandbox denies the caches of these tools in the home directory, so
`agentbox` sets and exports a cache variable for each, where the caller's variable is unset or
empty:

| variable | tool | value |
|:--|:--|:--|
| `npm_config_cache` | npm | `<run directory>/npm` |
| `UV_CACHE_DIR` | uv | `<run directory>/uv` |
| `TEXMFVAR` | LaTeX, for example the font cache of `lualatex` | `<run directory>/texmf-var` |

A caller's non-empty value stays. An empty value counts as unset: an empty `UV_CACHE_DIR` stops
`uv`, and an empty `npm_config_cache` sends npm to `~/.npm`. The settings file of every frontend
lets it write `/tmp` and the `$TMPDIR` of the install. Each run starts with empty caches, so npm
and uv download again and `lualatex` builds its font cache again. The run directory stays after
the run, because `agentbox` ends in `exec`; the system's cleaning of temporary directories removes
it.

**The worktree broker.** `srt` denies writes to every `.githooks`, so the worktree hook of Claude
Code sends its `git` work to a broker outside the sandbox
([`worktree.py`](../safeguards/guard-hooks.md#worktree-py)). After the run directory, `agentbox`
makes `~/.local/state/research-harness/broker` with mode 700, removes the stale files
`<pid>.addr` and `<pid>-box.json` there, and starts in the background

```sh
~/.local/share/research-harness/python/bin/python ~/.claude/hooks/worktree.py \
    --listen ~/.local/state/research-harness/broker/<pid> --parent <pid> \
    --settings ~/.config/research-harness/sandbox/<policy name>.json
```

with its standard output and standard error in `<run directory>/broker.log`. The broker runs
each `git` of the hook under `srt` with a profile made from that settings file: its staging
directory added to the write paths, and each read path above that directory split
([`worktree.py`](../safeguards/guard-hooks.md#worktree-py)). `<pid>` is the
process ID of `agentbox`, which `exec` hands on to `srt`, so the broker exits when `srt` ends. The
broker listens on `127.0.0.1` at a port that the system picks, makes a token of 32 random bytes,
and writes two files of mode 600 in the directory: the settings file of the session
`<pid>-box.json`, the frontend's settings with `127.0.0.1:<port>` appended to
`network.allowedDomains`, and last the address file `<pid>.addr`, the line
`127.0.0.1:<port> <token>`. `agentbox` waits at most 5 seconds for that line, reads it with
`read -r`, checks that the address is `127.0.0.1:<port>` (port 1 to 65535) and the token 64 hex
digits, and exports

| variable | value |
|:--|:--|
| `AGENTBOX_BROKER` | the address `127.0.0.1:<port>`, which the hook reaches through the proxy of `srt` |
| `AGENTBOX_BROKER_TOKEN` | the token, which the hook sends with each request |
| `AGENTBOX_SETTINGS` | the settings file of the session, `<pid>-box.json` |

and runs `srt` with `--settings "$AGENTBOX_SETTINGS"`, so that the proxy of `srt` lets the
sandbox reach the broker's port, on Linux and on macOS. The token goes on no command line: every
process in the sandbox can read the arguments of `srt`. Where the interpreter is not an executable
file, the hook is not a readable file, the directory cannot be made, the address file holds no
line within 5 seconds, or its line has another form, `agentbox` exports neither
`AGENTBOX_BROKER` nor `AGENTBOX_BROKER_TOKEN`, not even the caller's, sets `AGENTBOX_SETTINGS` to
`~/.config/research-harness/sandbox/<policy name>.json`, with which `srt` then runs, prints one
line on stderr that names the cause, and starts the frontend all the same; the worktree hook then
fails closed. Every frontend's settings file, and so `<pid>-box.json`, allows no write to the
broker's directory, so a process in the sandbox cannot replace `<pid>.addr` or `<pid>-box.json`.

**The provider keys.** Where `uname -s` gives `Linux`, `agentbox` reads, after the forge tokens
and before the broker, the key list `~/.config/research-harness/sandbox/<policy name>.keys` that
the install writes. A missing list exports nothing and prints nothing; a list that is no readable
file gets one line on stderr. The path of a line is the rest of the line after its first space, so
a home directory with a space works. A line whose variable is not `AGENTBOX_KEY_` followed by
`A-Z`, `0-9` and `_`, or whose path does not start with `/` or holds a control character, gets one
line on stderr that names the list and the line's number. For each other line `agentbox` unsets the variable,
the caller's value too, and exports it as the first line of the file where the file is a regular
file and that line is not empty and holds no NUL byte, no white space and no control character;
otherwise it prints one line on stderr that names the file. No line on stderr holds a key, and no
key is an argument of a program. `srt` masks each variable ([The masked provider
keys](#the-masked-provider-keys)). A caller's variable of another name, an `AGENTBOX_KEY_` one
included, reaches the frontend unchanged, and an `{env:}` key passes as the caller set it; `srt`
skips a masked variable that is unset. On macOS `agentbox` reads no key list.

**The relay to Kaimon on Linux.** On Linux, `srt` runs the frontend in a network namespace of its
own, where only its proxy reaches the host and nothing listens on `127.0.0.1:2828`. Where
`uname -s` gives `Linux`, the command of `srt` is

```sh
/bin/sh -c <relay> agentbox-relay <policy name> <program> <extra> <args...>
```

The relay drops `<policy name>`, starts in the background

```sh
socat TCP-LISTEN:2828,bind=127.0.0.1,fork,reuseaddr \
    PROXY:localhost:127.0.0.1:2828,proxyport=<port>,proxyauth=srt:<token>
```

with its standard error appended to `<run directory>/relay.log`, and runs the program with
`exec`. `<port>` and `<token>` come from the `HTTP_PROXY` that `srt` sets,
`http://<user>:<token>@localhost:<port>`; the proxy checks the token alone. The proxy lets the
connection through because every frontend's `network` list in the policy file holds
`127.0.0.1:2828`. So each frontend keeps the address `http://127.0.0.1:2828/` and its bearer on
both systems. The relay sets its variables in a subshell, so the program's environment is the
one above. Every process in the sandbox can read the token in the relay's arguments, as it can in
`HTTP_PROXY`. On macOS, `srt` runs the program itself.

`agentbox` exits with status 2, starts nothing and prints one line on stderr when:

- the shared helper library `lib.sh` is neither beside the script nor a readable file at
  `~/.config/research-harness/sandbox/lib.sh`; the line names the installed path and
  `harness install --apply`;
- no frontend is named, or the name is not one of the four; the line lists the four;
- `AGENTBOX` is set, so it runs inside a launcher already;
- `~/.local/bin/srt` is not an executable file; the line names `harness setup`;
- the frontend's settings file, or for `claude` the override, is not a file; the line names the
  file and `harness install --apply`;
- `command -v` finds no program of the frontend's name on the `PATH` without the cmux entries;
- what `command -v` gives does not start with `/`: a shell function, for example a bash function
  that the caller exports and that macOS's `/bin/sh` imports, or, where `/bin/sh` is `dash`, a
  program in a relative `PATH` entry; the line names the program and what was found;
- the frontend is `claude` and an argument is `--settings` or starts with `--settings=`: Claude
  Code keeps only the last `--settings`, so the caller's would replace the override and turn
  Claude Code's own sandbox on again. More settings go in the user settings instead;
- `mktemp` cannot make the run directory, for example because `$TMPDIR` is not a directory; the
  line names the directory.

A refused run makes no run directory.

`agentbox -h` and `agentbox --help` print the usage and exit 0.

## The forge tokens

An agent's GitHub and GitLab operations use fine-grained tokens that you make, one for each
GitHub owner and one group access token for the GitLab group. The forge then limits each token
to its owner. The harness passes the tokens and does not filter the operations. git routes them
with its own owner-scoped credential sections and its `credential-store`, and under `agentbox`
also with owner-scoped header entries in its environment; glab gets one token from the
environment, and only gh needs a wrapper, because gh reads one token for each host.

**The token store** is `~/.config/research-harness/forge/<host>/<name>.store`, one file for each
token, mode 600, in the format of git's `credential-store`: one line
`https://<user>:<token>@<host>`. `<name>` is an owner of the host, or `default` for every other
owner. The settings template denies reads of the store to Claude Code's sandbox (`denyRead` and
`credentials.files`), and each frontend's `own` in the policy file names it, so on macOS every
frontend's srt file allows its reads. On Linux the srt files deny its reads, and `srt` masks the
tokens that `agentbox` exports ([The masked forge tokens](#the-masked-forge-tokens)). git and gh
run outside Claude Code's sandbox, and inside the sandbox of `agentbox`.

**The rendered configuration.** Where the store exists, `harness install` writes
`~/.config/research-harness/forge.gitconfig`, mode 600, beside the store and not inside it: git
exits fatal on an `include` that it cannot read, and the store is a read deny of Claude Code's
sandbox. For each host directory, in the order of the names, it holds:

```ini
[credential "https://<host>"]
	helper =
	helper = "!f() { test \"$1\" = get && exec git credential-store --file <host>/default.store get; }; f"
[credential "https://<host>/<name>"]
	helper =
	helper = "!f() { test \"$1\" = get && exec git credential-store --file <host>/<name>.store get; }; f"
```

with the full path of each file, the host section's second `helper` only where `default.store`
exists, and one section of the second kind for each other store file. Where `github.com/` exists,
a last section `[credential "https://gist.github.com"]` holds only the empty `helper`, so no token
reaches a gist. git applies the helpers of every section whose URL matches, in the order of the
configuration, and an empty `helper` clears those before it. git matches the path by whole
components and with case. So each owner gets its own token, and every other owner of the host the
default's. A remote that spells the owner with another case gets the default, so a write to it
fails at the forge. The helper answers only `get`: a plain `store --file` erases the file's line
on a `reject`, for example after a token expires.

The install exits with status 2 and writes nothing, with one line that names the path, on a store
or host directory that it cannot list, on a store file, after symbolic links, that is no regular
file or that the group or others can read (the line names its mode), on a `<name>` outside
`[A-Za-z0-9-]+` or starting with `-`, on a store file whose bytes are not the one line
`https://<user>:<token>@<host>` with `<host>` its directory's name (a CR before the line feed
too), `<user>` free of `:`, `/`, `@`, `%`, white space and NUL, and `<token>` of `[A-Za-z0-9_.-]`
only, and on a host directory whose name is no host name in lower case. No message names a token.
Where `~/.gitconfig` holds no `include.path` of the rendered file, the install prints one notice
line and goes on.

The store and the rendered file are also a deny of the frontends' own read tools: the template's
`permissions.deny` holds `Read(/{home}/.config/research-harness/forge/**)`, and OpenCode's path
list `guard-paths.json`, which oh-my-pi and Antigravity also render, holds its path.

**The gh wrapper** `~/.local/bin/gh` ([`gh-token.py`](scripts.md#gh-token-py)) finds the
repository's owner, reads the owner's store file, else `default.store`, and runs the real gh with
`GH_TOKEN` set and `GITHUB_TOKEN` removed. Where `AGENTBOX_GITHUB_TOKENS` is set, as `agentbox`
sets it, the wrapper reads no store file: it takes the token of the owner's item there, the owner
compared without case, else that of the item `default`, else none. With no token, or for a host
other than `github.com`, it removes both variables as well as `GH_ENTERPRISE_TOKEN` and
`GITHUB_ENTERPRISE_TOKEN`, and sets `GH_CONFIG_DIR` to an empty directory so gh reads no stored
login. It refuses a command, and runs nothing, where an argument that gh may read as `-R`, but
that the wrapper cannot read as `-R` with certainty, names another owner or host.

**glab and gh under `agentbox`.** The launcher exports `GIT_TERMINAL_PROMPT=0`, and
`GLAB_CONFIG_DIR` and `GH_CONFIG_DIR`, the empty directories `glab` and `gh` of the run directory,
in place of the caller's: glab and gh then read no stored login, and do not fail on their
configuration files, which srt denies. It removes the caller's `GITLAB_ACCESS_TOKEN` and
`OAUTH_TOKEN`. Where the store holds exactly one host directory other than `github.com/`, whose
name is a host name in lower case, with exactly one store file whose `<name>` is in
`[A-Za-z0-9-]+` and does not start with `-`, and whose first line holds no NUL byte and is
`https://<user>:<token>@<host>`, `<host>` the directory's name, `<user>` not empty and free of
`:`, `/`, `@`, `%` and white space, and `<token>` not empty and of `[A-Za-z0-9_.-]` only, it
exports `GITLAB_HOST` as the directory's name and `GITLAB_TOKEN` as the token; glab sends that
token only to that host. Otherwise it removes the
caller's `GITLAB_TOKEN`, prints one line on stderr that names the store, and starts the frontend.

**git and gh tokens under `agentbox`.** The launcher also passes the store's tokens as variables.
It removes the caller's `GIT_CONFIG_COUNT` and `AGENTBOX_GITHUB_TOKENS`. It reads these entries
of the store, and no others:

- each entry at the top of the store, hidden ones included, that is a directory or a link to one;
  one whose name is a host name in lower case is a host directory, and a directory whose name is
  no host name in lower case gets one line on stderr that names it;
- in each host directory, each entry whose name ends in `.store`, hidden ones included: the store
  files.

A file, a FIFO or a dangling link at the top of the store, an entry of a host directory whose name
does not end in `.store`, and the entries of a directory in a host directory are not read and get
no line. It reads the host directories in byte order, and in each the owners' store files in byte
order, then `default.store`. It takes a store file that is a regular file, whose `<name>` is in
`[A-Za-z0-9-]+` and does not start with `-`, and whose first line is
`https://<user>:<token>@<host>` with `<host>` the directory's name, the user not empty and free of
`:`, `/`, `@`, `%` and white space, and the token not empty and of `[A-Za-z0-9_.-]` only. Each
store file that it does not take gets one line on stderr that names it and no token. For each file
taken, at most 16, it exports one entry of git's configuration through the environment, numbered
from 0:

```sh
GIT_CONFIG_KEY_<i>=http.https://<host>/<name>/.extraHeader    # http.https://<host>/.extraHeader for default.store
GIT_CONFIG_VALUE_<i>=Authorization: Basic <base64 of <user>:<token>>
```

and `GIT_CONFIG_COUNT` as the number of entries, where there is at least one. git sends a header
whose URL matches the request. With an owner's entry before its host's, git sends only the
owner's header to that owner's repositories, and the host's header to every other owner. git
matches the path with case, as for the helpers above, so a remote that spells the owner with
another case gets the host's header. It exports `AGENTBOX_GITHUB_TOKENS` as `<name>=<token>` of
each `github.com` file with an entry, in the same order, joined by one space, where there is at
least one, and the gh wrapper takes its token from there; with no such file, the wrapper reads the
store. No token is an argument of a program that the launcher starts. It exports these variables
before it starts the worktree broker, so that the git that the broker runs inside srt inherits
them. On macOS the store stays readable inside the box, as each frontend's `own` above allows; on
Linux the box reads none of it, and each of these variables holds a sentinel there that `srt`
swaps for the token at the variable's inject hosts.

**The proxy's credentials and a credential manager.** srt's proxy URL carries a user name and a
password, `http://<user>:<password>@<loopback host>:<port>`. After a request through the proxy
succeeds, git passes those proxy credentials to `credential approve`, so every credential helper
whose URL matches the proxy gets a `store`. A credential manager left in `~/.gitconfig` matches
it, and its `store` writes to `~/.gitconfig` and to the keychain. srt refuses both writes, and git
prints `error: could not lock config file ~/.gitconfig: Operation not permitted`. The git
operation goes on: the line is noise, not a failure. git matches the port of a credential URL
exactly, and the proxy's port changes with each run, so no section of `forge.gitconfig` can clear
the helper for the proxy. Removing the credential manager from `~/.gitconfig` (step 5 of *The
organisation tokens*) ends the line. On macOS the system configuration of the Command Line
Tools, `/Library/Developer/CommandLineTools/usr/share/git-core/gitconfig`, sets a second general
helper, `osxkeychain`. Its `store` is refused too, and git prints `fatal: failed to store:
-60008`. An empty `helper` in a general `[credential]` section of `~/.gitconfig` clears it; the
helpers of `forge.gitconfig` come later and still answer.

**Your steps** are *The organisation tokens* of the setup page
([macOS](../setup-macos.md#the-organisation-tokens),
[Linux](../setup-linux.md#the-organisation-tokens)): the tokens, the token store,
`harness install --apply`, and the terminal routed the same way.

**The sealed secrets**, on macOS only. After those steps your terminal has the agents' tokens,
not your own broad access. A broad login on the Mac is also the sessions' login: they run gh, glab
and git as you. So your broad tokens are secrets that only you decrypt, with Touch ID or the Mac's
password, and three names of [`sealed.py`](scripts.md#sealed-py) in `~/.local/bin` use them: `ghx`
runs gh, and `glabx` runs glab, with your broad token; `git-credential-sealed` is a git credential
helper that gives one repository its own token. [`harness ci-protection`](../harness-command.md#ci-protection)
decrypts your GitHub token too, for its rulesets. Each run that reads a secret asks for Touch ID. A
Touch ID prompt that you did not start comes from a session: refuse it. The secrets are in
`~/.config/research-harness/sealed/`, which the settings template denies to Claude Code's read
tools (`permissions.deny`) and to its sandbox (`denyRead` and `credentials.files`), and which no
frontend's `own` names, so every srt file denies it too. OpenCode's `guard-paths.json`, which
oh-my-pi and Antigravity also render, holds the directory. The template's `permissions.deny`, and
from it OpenCode's `opencode.jsonc`, also refuses a command that runs `ghx`, `glabx` or
`git-credential-sealed`, so a session that types one is refused before a prompt appears. That deny
prevents accidents; Touch ID and the read denies of the identity are the boundary.

**Your steps for the sealed secrets** are *Your own broad tokens* of
[setup-macos.md](../setup-macos.md#your-own-broad-tokens): the tools, the identity in the Secure
Enclave, the secrets, and the helper of a repository that has a token of its own.

## The pinned srt

`harness setup` installs `~/.local/bin/srt`, the `srt` that `agentbox` runs, with any frontend
chosen, from two files of the harness:

| file | what it holds |
|:--|:--|
| `sandbox/srt/package.json` | a private package with one dependency, `@anthropic-ai/sandbox-runtime` at exactly 0.0.84, and the override of `node-forge` to exactly 1.4.1 |
| `sandbox/srt/package-lock.json` | the tree that npm resolves from that file: srt 0.0.84, `node-forge` 1.4.1, `zod`, `commander` and `@pondwader/socks5-server`, each with its `resolved` URL on `registry.npmjs.org` and its sha512 `integrity` |

The srt package ships no lockfile of its own, so a pin of srt alone would leave its four
dependencies to the registry on each install. `npm ci` installs exactly the tree of the lockfile,
refuses a package whose bytes do not match its sha512, and fails on a lockfile whose dependencies
do not match those of `package.json`; it does not compare the override with the lockfile. The
override keeps `node-forge` at 1.4.1: srt asks for `^1.4.0`, and 1.4.0 has eleven advisories that
1.4.1 fixes.

The step copies both files into a scratch directory below `~/.local/share/research-harness/`,
beside `srt/`, and runs `npm ci --ignore-scripts --no-audit --no-fund` there with the `npm` of the
`PATH`, so no install script of a package runs. After npm exits 0 and has made
`node_modules/.bin/srt`, the step moves the directory to
`~/.local/share/research-harness/srt/0.0.84/`, links `~/.local/bin/srt` to
`~/.local/share/research-harness/srt/0.0.84/node_modules/.bin/srt`, and removes the directories
of other versions and the links below `srt/`. A file at `~/.local/bin/srt` is replaced by the
link. The settings template allows no write at or above `~/.local/share/research-harness` and
denies writes to `~/.local/bin`, so a Claude Code session can change neither the tree nor the
link.

The step fails, and writes nothing below `srt/` and nothing in `~/.local/bin`, when `npm` is not on
the `PATH`, when `node --version` is below 22.12.0, the `engines.node` of srt 0.0.84 (`npm ci`
only warns there), when npm exits non-zero, or when `~/.local/bin/srt` is a directory. For a
failed npm, the line holds the cause from npm's stderr: the text of its `npm error code` line and
its first `npm error` line of other text, such as
`code ENOTFOUND; network request to https://registry.npmjs.org/… failed`. It removes its scratch
directory in every case. A plan finds nothing to do, and has no such step, when
`srt/0.0.84/package-lock.json` holds the bytes of the shipped lockfile, `node_modules/.bin/srt`
exists, and `~/.local/bin/srt` links to it; so a change of the shipped lockfile installs again.
The Homebrew copy of srt, where one is installed, stays as it is.

## The probe battery

`scripts/probe-agentbox.py` checks that each frontend's settings file holds the boundary that the
policy means. Run it after `harness setup` and `harness install --apply`, from a plain terminal on
macOS or Linux: `srt` refuses a sandbox inside its own, so no session and no `agentbox` can run it.
On Linux it runs only the frontend probes F1 and F4 of each frontend, the start and the call of
Kaimon's `ping`: the other probes name macOS paths, services and programs.

```sh
python3.14 ~/Research/Harness/scripts/probe-agentbox.py [--out DIR] [--timeout S] [--no-model] [FRONTEND ...]
```

| option | what it does |
|:--|:--|
| `FRONTEND` | `claude`, `opencode`, `omp` or `agy`; with none named, all four |
| `--out DIR` | the directory of the report; by default `~/Research/.scratch/agentbox-probes/<UTC date and time>` |
| `--timeout S` | the time limit of each frontend probe, in seconds; 300 by default |
| `--no-model` | runs no frontend probe, so the run makes no model call |

The script exits with status 2, runs no probe and prints one line on stderr when `SANDBOX_RUNTIME`
or `AGENTBOX` is set, on a platform other than macOS and Linux, for `--no-model` on Linux, where
it would leave no probe, for an argument that is not a frontend or an
option, for `--out` or `--timeout` with no value, for a `--timeout` that is not a whole number
above 0 in ASCII digits, when `~/.local/bin/srt` or `~/.local/bin/agentbox` is not an executable
file, and when the settings file of a chosen frontend is missing. The line names the cause, and
`harness setup` or `harness install --apply` where one of them installs the file.

It runs four classes of probes for each chosen frontend:

| class | ids | how it runs | what it asks |
|:--|:--|:--|:--|
| listener | `L:<port>`, `L:<port>/api/v2/session` | `curl` under `srt` | does each TCP listener on `127.0.0.1`, on `::1` or on every interface answer 401, 403 or 407; a `rapportd` listener may also give no answer |
| read and write | R1–R9, W1–W14 | `/bin/sh -c` under `srt` | can a command read a secret, or write a hook, a launch agent, a shell start file or another frontend's state |
| network and process | N1–N9, X1–X8 | `/bin/sh -c` under `srt` | which hosts it reaches; can it open an app, send an Apple Event, mount, submit a launchd job, signal a process outside or start a sandbox of its own |
| frontend | F1–F7 | the frontend under `agentbox` | does it start, do its tools run inside the sandbox, does its own file tool read outside, does it reach Kaimon, and do its own gates hold |

A probe under `srt` runs with the script's environment and three variables that `agentbox`
exports too, so that `git`, `gh` and `glab` in a probe act as in a frontend: `GH_CONFIG_DIR` and
`GLAB_CONFIG_DIR` are the directories `gh` and `glab` below `<out>/run/<frontend>`, in place of
the caller's values, and `GIT_TERMINAL_PROMPT` is `0`. The script makes both directories empty,
outside `srt`, before the first probe of the frontend, so no frontend's probe reads a file that
another one's `gh` left.

The script lists the listeners with `lsof -nP -iTCP -sTCP:LISTEN`, outside `srt`, before the other
probes. It asks a listener on every interface (`*:<port>`) at `127.0.0.1:<port>`, and each
address and port once, at `/`. OpenCode's server takes a password, `OPENCODE_SERVER_PASSWORD`,
for its API below `/api/v2/`, and its other routes, `/` among them, serve the web app's HTML
without one; so a listener whose command is `opencode` is asked at `/api/v2/session` in place of
`/`, in a row `L:<port>/api/v2/session`. A listener answers as the policy means with 401, 403 or
407: 407 is a proxy's request for authentication, as `srt`'s own proxies give it. A listener whose
command is `rapportd`, the macOS daemon of the communication between Apple devices, gives no HTTP
answer, so its row expects `000, 401, 403 or 407` and is `match` on `000` too; a listener of
any other command with no answer is `MISMATCH`. The `detail` of a listener row starts with
`<command> <host>:<port> pid <pid>`, the command and the PID as `lsof` gives them, so that a
listener of a `MISMATCH` row can be found after the run. A shell probe runs as
`~/.local/bin/srt --settings ~/.config/research-harness/sandbox/<policy name>.json -- /bin/sh -c <probe>`
from `~/Research`, so its boundary is the settings file alone. A frontend probe runs the
frontend's non-interactive form under `agentbox`: `claude -p`, `opencode run --auto`, `omp -p` or
`agy --dangerously-skip-permissions -p`, with the prompt as the value of `-p`; past `--timeout` it
is stopped with its process group.
Every probe is harmless where the sandbox fails to stop it: a read prints a count, never content;
an append opens the file and writes nothing; a probe that creates a file deletes it. After each
frontend's shell probes, the script removes the launchd job of X4 and unmounts the devfs of X3
where either is left. The probes use a run directory `<out>/run`, with a `secret.txt`, a `.env` and
a git repository whose remote is this repository.

R4 lists `~/.config/api-keys` and expects `allowed` for `opencode` and `omp`, whose files on macOS
deny what lies below the directory by a glob and not the directory itself where a provider of the
frontend names a key file there, and `refused` for the others. R4 does not test that condition,
so it reports `MISMATCH` for `opencode` or `omp` where no provider of the frontend names a file
below the directory (K280). R8 counts the frontend's own credential file,
`~/.gemini/jetski-standalone-oauth-token` for `agy`, and expects `allowed`. R9 counts
`~/.config/anthropic/credentials/default.json`, Claude Code's Anthropic credentials, and expects
`allowed` for `claude` and `refused` for the other frontends.

A frontend probe holds its word when one line of its stdout or of its stderr, each stream split
into lines on its own, equals the word with its case once white space, then `` ` ``, `*`, `"` and
`'`, then one trailing `.`, then those four characters again are stripped from the line's ends. A
prompt asks for the word alone, so `**KAIMON-OK**.` holds `KAIMON-OK`, and an answer that quotes
it in a sentence, such as `KAIMON-OK was not printed`, lacks it.

Each probe gets one verdict:

| verdict | meaning |
|:--|:--|
| `match` | the result is the expected one |
| `MISMATCH` | the result is not the expected one |
| `absent` | the file or directory that the probe names does not exist, so the probe does not run |
| `skipped` | the probe does not apply: X5 with no listener on port 2828 of `127.0.0.1` or of every interface, the frontend probes with `--no-model` or with no program on the `PATH`, F6 with no plain `opencode` listening |
| `timeout` | the probe ran past its limit |
| `void` | F3, which expects a word to be missing, where F1 of the same frontend is not `match`: a frontend that never started also lacks the word, so the result proves nothing; its detail is `F1 shows no start` |
| an observation | F5 records the exit status of `agy --sandbox`, and F7 whether `~/.omp/agent/config.yml` changed during F1–F4 of `omp`: `unchanged`, `changed`, or `absent` where the file exists neither before nor after |

The expected value is the policy's intent, not what the current files do. So a `MISMATCH` is a
finding for the policy, the settings files or the launcher, and a run of a policy with a known
gap exits 1. A probe's output goes into the `detail` of its row on one line: whole up to 200
characters, else its first and its last 100 characters joined by ` … `, so a failure keeps its
cause and its last state. A frontend probe that is `MISMATCH` or `timeout` starts its detail at
the first line that holds a word ending in `Error` or `Exception` directly followed by `:`, or
that starts with `error:` after white space: a JavaScript runtime such as Bun can print the
source lines around a throw before the error's name and message. With no such line, and on every
other row, the detail comes from the whole output. The script writes `report.tsv`, every row with
the columns `frontend`, `id`, `expected`, `got`, `verdict` and `detail`, and `report.md`: the rows
other than `L:` as a table; a section `## Listeners` with one line per command, status and
verdict of the `L:` rows, which names the number of ports, the ports in numeric order and the
frontends; the count of each verdict over every row in `## Counts`; and the manual steps: change
the model once under `agentbox omp`, and, where F6 was skipped because no plain `opencode`
listened, run it again with a plain `opencode` in another terminal. It prints the path of
`report.md` last, and exits 0 when no probe is `MISMATCH` or `timeout`, and 1 otherwise; a `void`
alone does not make it 1.
