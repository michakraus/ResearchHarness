# Sandboxes

A sandbox is a limit that the operating system puts on a process: the files that it can read and
write, and the hosts that it can reach. A text check reads what a command says; a sandbox limits
what the command does, whatever it says. So the sandbox is the one security boundary of the
harness ([The security model](security-model.md)). This page describes the three sandboxes of the
harness, what each one wraps, and the sandboxes that are planned.

## Three sandboxes

<SandboxFigure />

*The sandboxes of the harness.* In a normal session, Claude Code wraps each shell command in its
own sandbox; `git`, `gh`, `glab` and `ps` run outside it. The Kaimon server, which a session
reaches over MCP, runs under a Seatbelt profile of its own. The launcher `agentbox` puts one
sandbox around a whole frontend, its own process and every command that it starts.

| sandbox | wraps | on | turned on by |
|:--|:--|:--|:--|
| [the session sandbox](#the-session-sandbox) | each shell command of a Claude Code session | macOS, Linux | the settings template; always on |
| [the launcher `agentbox`](#the-launcher-agentbox) | a whole CLI frontend: `claude`, `opencode`, `omp` or `agy` | macOS; on Linux [planned](../planned.md#linux-launcher) | you, by starting the frontend through `agentbox` |
| [the daemon profiles](#the-daemon-profiles) | the Kaimon server and the `julia-update` job | macOS, Linux | `harness setup`, in the launch agents and the `systemd --user` units |

## The session sandbox

The `sandbox` section of the settings template turns Claude Code's sandbox on for every shell
command of a session:

| key | value | effect |
|:--|:--|:--|
| `enabled` | `true` | each `Bash` command runs inside the sandbox |
| `failIfUnavailable` | `true` | a session does not start when the sandbox cannot start |
| `allowUnsandboxedCommands` | `false` | a command cannot ask to run outside the sandbox |
| `autoAllowBashIfSandboxed` | `true` | a sandboxed command runs with no prompt; the [deny list](permissions.md#deny) still applies |
| `excludedCommands` | `git`, `gh`, `glab`, `ps` | these run outside the sandbox |

**Files.** The write allowlist holds `~/Research`, `~/.julia`, the temporary directories, the
cache of PoCL, the cache and the data directory of Quarto, the directories of rtk and a few directories of `~/.claude`. The write deny list holds the installed files, the settings and the
git hooks, and each `Edit` deny of the permission lists. The read deny list holds the files of
keys and tokens, and each `Read` deny.

**Network.** The allowlist is strict: a host that is not on it is refused. `settings/network.toml`
lists the hosts in three groups, and the profile can add its own. A fourth key, `deny`, names a
host that reaches neither:

| group | reaches the host |
|:--|:--|
| `allow` | the `WebFetch` tool and a sandboxed command |
| `fetch` | the `WebFetch` tool only: a host that accepts writes, which a session only reads |
| `infrastructure` | a sandboxed command only, such as a package server |

**Why four commands run outside it.** A sandboxed `git` cannot write `.git`, and a sandboxed `gh`
cannot read its token and stops with `gh auth login`. So `git`, `gh`, `glab` and `ps` are excluded. A
command runs outside the sandbox only when every part of it starts with one of the four and no
part redirects to or from a file. `cd <other dir> && git commit` would run inside it and fail, so
the [sandbox check](guard-hooks.md#the-sandbox-check) refuses it before it runs. The
permission lists and the [guard hooks](guard-hooks.md) still apply to an excluded command, and
[Git safety](git-safety.md) describes the checks of `git` and `gh`.

## The launcher `agentbox`

The session sandbox wraps the shell commands of Claude Code. It does not wrap Claude Code itself,
an MCP server that it starts, or another frontend: OpenCode and oh-my-pi have no sandbox of their
own. The launcher `agentbox` closes this gap. It starts one frontend under `srt`, the sandbox
runtime, so the frontend and everything that it starts run inside one sandbox:

```sh
agentbox claude
agentbox opencode
```

`agentbox` runs `~/.local/bin/srt --settings "$AGENTBOX_SETTINGS" -- <program>`, where
`AGENTBOX_SETTINGS` is the settings file of the session that the worktree broker writes (see
below), or, where the broker gives no address,
`~/.config/research-harness/sandbox/<policy name>.json`,
where the policy name is the frontend's name, and `antigravity` for `agy`; on Linux a relay to
Kaimon goes before `<program>` (see below). `harness install` writes one settings file for each CLI frontend, from the
`sandbox` section of the template and the policy file `sandbox/policy.toml`, so every frontend
shares the template's file lists and network lists. Each frontend gets an argument that fits the
outer sandbox:

| frontend | argument | why |
|:--|:--|:--|
| `claude` | `--settings …/claude-inner-off.json` | Claude Code's own sandbox fails inside `srt`, so the inner one is off |
| `opencode` | `--standalone`, after a subcommand | its server runs as its own child, inside the sandbox |
| `omp` | `--approval-mode yolo` | no prompts; the sandbox is the boundary |

The launcher sets `AGENTBOX=1` and refuses to start inside a launcher. It gives each run new cache
directories for npm, uv and LaTeX, because the sandbox denies their caches in the home directory.
`harness setup` installs the pinned `srt` with `npm ci --ignore-scripts`.

**A worktree broker runs outside the sandbox.** `srt` denies writes to every `.githooks`, so a
`git worktree add` of Claude Code's worktree hook fails inside it. Before it starts `srt`, the
launcher starts the hook as a broker,
`worktree.py --listen <base> --parent <pid> --settings <file>`, with the harness's Python,
outside the sandbox; `<file>` is the frontend's own settings file, and `<base>` is `<pid>` in
`~/.local/state/research-harness/broker/`, a directory of mode 700. The broker listens on
`127.0.0.1` at a port that the system picks and writes two files there: `<pid>-box.json`, the
frontend's settings with `127.0.0.1:<port>` added to its network list, and `<pid>.addr`, the line
`127.0.0.1:<port> <token>`. The launcher waits at most 5 seconds for that line, exports
`AGENTBOX_BROKER` as the address, `AGENTBOX_BROKER_TOKEN` as the token and `AGENTBOX_SETTINGS` as
`<pid>-box.json`, and runs `srt` with `AGENTBOX_SETTINGS`, so that `srt`'s proxy lets the box
reach the broker's port. The hook inside the sandbox sends its payload there through that proxy,
with the token, and the broker runs the `git` work
([`worktree.py`](guard-hooks.md#worktree-py)). The token goes on no command line, because every
process in the sandbox can read the arguments of `srt`. That `git` runs under `srt`
too, with the frontend's settings plus one staging directory of the broker,
`~/.local/state/research-harness/worktree-stage/<pid>`, where the broker makes a new worktree
before it renames it into `~/Research/.worktrees`; each read path above that directory, such as
`~/.local`, gives way to the entries of its directory off the staging path and to the staging
directory itself, which srt on macOS reads only where a read path lists it. Each settings file
of a frontend, and so
`<pid>-box.json`, allows no write to the broker's directory, so a command in the sandbox cannot
replace `<pid>.addr` or `<pid>-box.json`. The broker ends with `srt`, which
keeps the launcher's process ID, and its output goes to `broker.log` in the run's directory.
Where the broker cannot start, or its address file holds no line of that form within 5 seconds,
the launcher exports neither broker variable, sets `AGENTBOX_SETTINGS` to the frontend's own
settings file, writes one line on standard error and starts the frontend all the same; the
worktree hook then fails. The broker serves the worktree hook only: a
`git pull`, `git switch` or `git rebase` that changes `.githooks/` still fails inside the
sandbox. A `git worktree` command run directly fails too, and the guard refuses it
([the agentbox worktree check](guard-hooks.md#the-agentbox-worktree-check)). A running broker
keeps the loop and the arguments of the `worktree.py` and the launcher that were installed when
it started: after a `harness install --apply` that changes either, start each running `agentbox`
session again.

**`agentbox` is opt-in.** A frontend that you start without it does not read its `srt` file. On
macOS, [the launcher check](guard-hooks.md#the-launcher-check) of the guard then refuses every
tool call of OpenCode, of oh-my-pi, and of Claude Code outside the two sessions that its own
sandbox holds, in the Code tab of the Claude desktop app and in `claudex`. On Linux the check
refuses nothing: Claude Code runs with its session sandbox, OpenCode and oh-my-pi with none. The
probe battery `scripts/probe-agentbox.py` checks the boundary on macOS, and on Linux that each
frontend starts and reaches Kaimon; run it from a plain terminal, not from a session. [The srt settings](../components/sandbox.md) describes the
rendering, the launcher and the probe in full.

**Each frontend adds its own hosts.** A frontend's file adds the hosts of its `network` list in
the policy file, and those of a `[frontend.<name>]` table of the overlay `network.toml`, to the
template's `allowedDomains`; no other frontend's file gets them. Claude Code's token host
`platform.claude.com` is in `claude`'s list, and `agy`'s three Google hosts, for its login token,
its model and its account, in `antigravity`'s. Every list holds Kaimon's `127.0.0.1:2828`. An
entry `*.X` reaches every host below `X`, the hosts of other tenants of a shared domain included,
so a cloud provider's `*.X` also reaches every other customer's endpoint below it. `srt` sets
`NO_PROXY` for `localhost`, `127.0.0.1` and `::1`, and its macOS profile allows outbound
connections to `localhost` where `allowLocalBinding` is true, as the template sets it. So on
macOS a client that honours `NO_PROXY` reaches a server on the loopback address with no entry;
only a client that sends a loopback request through the proxy needs one. On Linux, `srt` runs the
frontend in a network namespace of its own, where only its proxy reaches the host, and a loopback
address names the namespace. So every list holds Kaimon's `127.0.0.1:2828`, and on Linux
`agentbox` starts a `socat` relay on `127.0.0.1:2828` inside the namespace, which reaches Kaimon
through the proxy with the token of `HTTP_PROXY`. A command in the box can reach Kaimon through
the proxy too, as it can on macOS directly; Kaimon's bearer still guards it.

**A frontend can read its own credentials.** The sandbox wraps the frontend and its shell
together, so it cannot tell them apart. Each frontend's settings allow reads of its own credential
files by name, and deny those of every other frontend
([The security model](security-model.md#the-limits)). OpenCode and oh-my-pi also read Kaimon's
token `~/.config/kaimon/auth-token`, the bearer with which they reach Kaimon, and cannot write
it. So a command that either frontend runs can read the token too, reach Kaimon, and run Julia
through Kaimon's `ex` under [Kaimon's profile](#the-daemon-profiles), which allows no outbound
connection but to the loopback address and to Kaimon's own sockets. The files of Claude Code and
Antigravity deny reads of the token: each keeps Kaimon's bearer in its own configuration,
`~/.claude.json` and `~/.gemini/config/mcp_config.json`, which the frontend and its commands
can read (`~/.gemini/config/mcp_config.json` is write-denied in `agentbox agy`). On macOS OpenCode
and oh-my-pi also read the key file of each `{file:PATH}` key of
their providers in `providers.toml`, and a command that either frontend runs can read it too; on
Linux neither reads a key file ([The policy file](../components/sandbox.md#the-policy-file)).

**On macOS a frontend can read every forge token; on Linux it gets sentinels.** `agentbox`
exports the one GitLab token as `GITLAB_TOKEN`, up to 16 tokens of the token store
`~/.config/research-harness/forge` as git's `http.<url>.extraHeader` in `GIT_CONFIG_VALUE_<i>`,
and the `github.com` ones among them in `AGENTBOX_GITHUB_TOKENS`, which the gh wrapper reads in
place of the store. On macOS git and the gh wrapper also read the store inside the sandbox, so
each frontend's settings allow its reads, and a command that a frontend runs can read each
fine-grained token, in the store and in its environment. On Linux each frontend's settings deny
reads of the store and set `credentials.envVars` and `network.tlsTerminate`: inside the box each
of the variables holds a sentinel, and `srt`'s proxy swaps it for the token only in a request to
the variable's inject hosts, `github.com`, `api.github.com` and `uploads.github.com` for
`AGENTBOX_GITHUB_TOKENS`, the store's other hosts for `GITLAB_TOKEN`, and `github.com` and those
hosts for the git headers, each where `allowedDomains` covers it. A command there can still send
a token to those hosts, in the body of a request too, such as an issue comment (K278). Julia's
`LibGit2` reads neither the variables nor the store there, so Pkg fetches a private repository
without a token unless `JULIA_PKG_USE_CLI_GIT=true` routes it through the git program (K279).
Each token reaches only its own owner's repositories on its forge, and the forge enforces that
limit; the sandbox does not filter the operations
([The forge tokens](../components/sandbox.md#the-forge-tokens),
[The masked forge tokens](../components/sandbox.md#the-masked-forge-tokens)).

**On Linux the provider keys are masked variables too.** On Linux `agentbox` exports each key
file that a provider of the frontend names as `{file:PATH}` in the variable
`AGENTBOX_KEY_<NAME>`, `<NAME>` from the file's name, `AGENTBOX_KEY_GWDG_TOKEN` for
`~/.config/api-keys/gwdg-token`. It reads the key list `<frontend>.keys` that `harness install`
writes beside the settings files, so a key file that a provider names after the install reaches
no box until the next install. Each frontend's settings file masks these variables, and the
`VAR` of each `{env:VAR}` key, after the forge tokens: inside the box each holds a sentinel, which
`srt`'s proxy swaps for the key only in a request to the hosts of the key's `https://` providers
that `allowedDomains` covers. A key with no such host, such as that of a provider at an `http://`
URL, is of mode `deny` and unset in the box. The frontends read a `{file:}` key from its variable
there, and no settings file allows a read of a key file, so a command in the box sees the
sentinel or no variable. A command can still send the sentinel to the key's own hosts, in the
body of a request too, and `srt` swaps in the key there (K278). A frontend that starts outside
`agentbox` on Linux has no key from a file. A frontend's own `apiKey` in `providers.toml` is
neither exported nor masked. On macOS `agentbox` exports no key, the files mask none, and each
frontend reads the key files of its providers, which a command that it runs can read too
([The masked provider keys](../components/sandbox.md#the-masked-provider-keys)).

**No frontend can read the dotfiles token.** The token of the dotfiles,
`~/.config/dotfiles-credentials`, is denied where the forge token store is: the settings template
holds `Read(/{home}/.config/dotfiles-credentials/**)` in `permissions.deny` and the path in
`denyRead` and in `credentials.files`, and the guard list of OpenCode, oh-my-pi and Antigravity
denies it. No frontend's `own` names it, so each frontend's settings file denies its reads,
although the files allow reads of `~/.config`.

**No frontend can read the sealed secrets.** On macOS, your own broad forge tokens can be secrets
in `~/.config/research-harness/sealed`, which `ghx`, `glabx`, `git-credential-sealed` and
`harness ci-protection` decrypt with `age` and an `age-plugin-se` identity in the Secure Enclave
([The sealed secrets](../components/sandbox.md#the-forge-tokens)). The directory is denied as the
dotfiles token is: `Read(/{home}/.config/research-harness/sealed/**)` in `permissions.deny`, the
path in `denyRead` and in `credentials.files`, the guard list of OpenCode, oh-my-pi and
Antigravity, and each frontend's settings file, because no frontend's `own` names it. The
template's `permissions.deny` also refuses `ghx`, `glabx` and `git-credential-sealed` as commands,
which prevents accidents and is no boundary. The boundary is Touch ID: each decryption asks for
it, and the route is yours alone. A Touch ID prompt that you did not start comes from a session,
and you refuse it.

**A frontend can use every terminal of the user.** A frontend's terminal user interface puts its
terminal, a `/dev/ttysNNN`, in raw mode, and of the terminal devices `srt` allows an ioctl only
on `/dev/tty` by default. Each frontend's settings file therefore holds `"allowPty": true`, and
`srt` then allows the operation `pseudo-tty` and reads, writes and ioctls of `/dev/ptmx` and of
every `/dev/ttysNNN`. The sandbox cannot tell the frontend's own terminal from the terminal
window of another program of the same user, so a sandboxed command can read from and write to
every terminal of the user, as under [the daemon profile of Kaimon](#the-daemon-profiles). The
key acts on macOS only.

**oh-my-pi can reach the macOS spell service.** `srt`'s profile allows a fixed list of Mach
services, such as the font and logging services. oh-my-pi's typo detection asks the spell service
`mul-xpc (Apple)_OpenStep` for each word of the prompt, so `omp`'s settings file adds that
service in `allowMachLookup`, from the key `mach_lookup` of the policy file. A command that
oh-my-pi runs can reach it too: the service receives the words that it is sent and can write
learned words to `~/Library/Spelling`, outside the sandbox.

**Every frontend can reach the trust service.** `gh` and `agy` are Go programs, and Go checks a TLS
certificate through `com.apple.trustd.agent`. Every frontend runs `gh`, so each settings file adds
that service, and without it every request of `gh` fails with `x509: OSStatus -26276`. `srt` names
the service a possible path for data out of the sandbox, and allows it otherwise only with
`enableWeakerNetworkIsolation`. A command that a frontend runs can reach it too.

Claude Code's own sandbox, which [`claudex`](#the-launcher-claudex) runs, gets the same service
from the template's `network.allowMachLookup`. Julia's `libcurl` on macOS checks a certificate
through it too, as Julia passes it no CA file there; without it `Pkg` fails at every server with
`unable to get local issuer certificate`.

## The launcher `claudex`

`claudex` starts Claude Code outside `agentbox`, with Claude Code's own sandbox on, in a
configuration directory of its own:

```sh
claudex
```

It runs `claude` with `CLAUDE_CONFIG_DIR=~/.config/claudex` and passes your arguments on.
`harness install --apply` installs it at `~/.local/bin/claudex` where `[setup]` chooses `claude`,
on macOS and on Linux, and writes the Claude Code settings `~/.config/claudex/settings.json`. That
directory also holds its own login, so you log in once with `/login` in `claudex`.

**Its protection is weaker than that of `agentbox`.** Claude Code's sandbox wraps the `Bash`
commands only. Claude Code itself, its file tools, its hooks and the MCP servers that it starts run
outside any sandbox; the permission lists and the [guard hooks](guard-hooks.md) check the file
tools, and are no boundary. Under `agentbox`, one sandbox wraps all of them. So start
`agentbox claude` where it can run, and `claudex` for work that cannot run under `agentbox`.

**It links the layer.** On each start, `claudex` makes each missing link of its link set in
`~/.config/claudex`, to the same name in `~/.claude`: `agents`, `commands`, `hooks`,
`instructions`, `rules`, `skills`, `CLAUDE.md`, `RTK.md`, `statusline-command.sh` and
`projects`. So a `claudex` session reads the layer that `harness install` writes to `~/.claude`,
and keeps its sessions and memory in the projects of a plain `claude`. The new settings file has
no `statusLine`; set one there to use the linked `statusline-command.sh`.

**It refuses.** `claudex` exits 2 with one line on stderr, and starts nothing and makes no link,
when the shared helper library `lib.sh` is missing; when `AGENTBOX` is set; when
`~/.config/claudex/settings.json` is not a file; when `claude` is
not on the `PATH` without the `cmux-cli-shims` entries, or is no absolute path there, as `agentbox`
finds it; when you pass `--settings`, because Claude Code keeps only the last one, which could
turn its sandbox off; and when a name of the link set is in `~/.config/claudex` as anything but a
link to `~/.claude/<name>`, or `~/.claude/<name>` does not exist. It checks every name before it
makes a link.

**The guard passes it.** The [launcher check](guard-hooks.md#the-launcher-check) refuses a Claude
Code session outside `agentbox`, and passes one whose `CLAUDE_CONFIG_DIR` is `~/.config/claudex`
with `sandbox.enabled` true in its `settings.json`. A plain `claude` stays refused.

## The daemon profiles

An MCP server runs outside the session's sandbox: it is a process of its own, for example one that
launchd starts, and the code that it runs for a session does not see the session's lists. The
permission lists control which of its tools a session can call, not what the tools do. On macOS
the harness therefore runs the two launch agents that run Julia outside every session under a
Seatbelt profile of their own: the Kaimon server and the `julia-update` job.

The launch agent of Kaimon starts the server with
`/usr/bin/sandbox-exec -f ~/.config/research-harness/sandbox/kaimon.sb`, a Seatbelt profile that
`harness setup` renders from `sandbox/daemon.toml`. The profile denies every file read and
write, then allows reads of `~/Research`, the Julia depot, juliaup, Kaimon's configuration,
cache and logs, git's configuration, the harness's Julia environment
`~/.local/share/research-harness/julia`, from which the harness's Julia scripts load their
packages, the per-user temporary and cache directories, the system directories, the root
directory `/` itself, which dyld reads when a process starts, and
`~/.config/research-harness/sandbox/shims`, the first directory of the job's `PATH`; and
writes of `~/Research`, the depot, Kaimon's directories, the per-user directories and
`/private/tmp`. It denies writes to `~/.julia/bin`, `~/.julia/config`,
`~/.julia/juliaup`, the harness's `githooks/`, `~/Research/.kaimon/tools.json`, and `.git/hooks`,
`.git/config` and `.githooks` at any depth below `~/Research`. After these denies it allows one
file again, juliaup's lock
file `~/.julia/juliaup/.juliaup-lock`, because the juliaup launcher that starts Julia opens it
for writing at every start and exits when that fails; `juliaup.json` and the installed Julia
versions stay unwritable. The rule allows every write to that one path, so a confined process
can also hold the lock, which makes every juliaup command outside the profile wait, or put a
symbolic link in the file's place, which a juliaup command outside the profile then opens for
writing.

Kaimon starts every Julia session on a pseudo-terminal, so the profile allows the
operation `pseudo-tty` and reads, writes and ioctls of `/dev/ptmx` and of every
`/dev/ttysNNN` (the key `pty` of the job). Seatbelt cannot tell the job's own pseudo-terminal
from the terminal window of another program of the same user, so a confined process can open
the `/dev/ttysNNN` of any terminal of the user and write text into it, which that terminal
shows as output. The rule also allows a change of the device's mode, which the user owns, so it
does not stop a read of that terminal's input either. Whether such a process can also push
input into another terminal with the ioctl `TIOCSTI` is not checked on macOS 27. The
`julia-update` job has `pty = false` and no such rule.

Kaimon's profile denies an app or document opened through Launch Services, and a mount. It denies
an Apple Event to another app twice: `(deny appleevent-send)`, and a deny of the Mach services
`com.apple.coreservices.launchservicesd` and `com.apple.CoreServices.coreservicesd`. On macOS
27.2, under the rendered profile and outside every agent sandbox,
`osascript -e 'tell app "Finder" to get name of startup disk'` fails with error `-54`, and with
`-600` when the profile lacks the Mach-service deny; an `AESendMessage` call that does not go
through `osascript` also fails, with `-600`. Each rule alone stops the event before the
Automation consent of macOS. The probe `appleevent` of `sandbox/probe-daemon.jl` sends this
event: AppleScript answers `name` of an application from the script itself and sends no event.

Kaimon's profile ends with three rules on outbound traffic (the keys `network = "loopback"` and
`unix_sockets` of the job), after the Mach-service deny, because Seatbelt applies the last rule
that matches: `(deny network-outbound)`; `(allow network-outbound (remote ip "localhost:*"))`,
a connect to `127.0.0.1` and `::1` on any port, where Kaimon answers MCP; and an allow of a
connect to a Unix socket below `~/.cache/kaimon`, where Kaimon's gate keeps the ZMQ sockets
between the server and its sessions. Seatbelt filters by address and port, not by host name, so
no rule can allow the package servers alone. Kaimon's launch agent therefore sets
`JULIA_PKG_OFFLINE=true`, which every session inherits: Pkg updates no registry and resolves
against the installed versions alone, so a `Pkg.add` or an `instantiate` that needs a download
fails, and so does an artifact download. A session's own `julia`, which the session sandbox lets
reach the package servers, or the `julia-update` job downloads the package. The deny also refuses
the connect of every other Unix socket, among them the resolver's `/var/run/mDNSResponder`, so
code that runs through Kaimon is meant to resolve no host name; the probe `resolve_name` of
`sandbox/probe-daemon.jl` tries one. A client that connects to `::ffff:127.0.0.1`, the IPv4
loopback address in its IPv6 form, is refused.

The rules cover outbound traffic only. Inbound connections and binds stay open: a listener that a
session binds to every interface accepts connections from the network. `julia-update` keeps the
network (`network = "open"`), because it downloads juliaup's releases and the packages. Kaimon
writes the depot whose packages `julia-update`'s `Pkg.update()` precompiles and loads with the
network open, so the two jobs are one trust domain: code that a session plants in the depot
through Kaimon's `ex` reaches the network at the next update.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:95ec2ae9ee747f98178357d78a0c498055baf662bb68112fde5d6dd5d12e6b83 -->

The profile leaves open the other Mach services, which Metal needs. It denies changes to the
`.git` entry itself without denying ordinary writes such as changes to the index. Seatbelt denies
renaming or removing directories at and below `~/Research`, since any of them can contain protected
Git metadata. A confined job can still create directories and rename ordinary files. Use an
unconfined process for directory moves and removals under `~/Research`.

The remaining writes inside `~/Research` include `~/Research/.claude/hooks`, `skills` and
`settings.json`, which the session sandbox denies: through Kaimon's `ex`, code can write a hook
that a later session runs outside every sandbox.

<!-- /coderabbit-ai-generated:v1 -->

The exec of the setuid `/bin/ps` fails under the profile, and Kaimon reads a failed
`ps -o state= -p PID` as a dead session, so the shims directory holds a `ps` of the harness that
answers that form with `kill -0`. It says that any process that `kill -0` can signal exists, which
the job could already learn with `kill -0` itself, counts a zombie as alive, and counts a process
that `kill -0` may not signal, such as one of another user, as gone. The `julia-update` job runs
under its own profile from the same file. For every other MCP server, no profile applies.

**On Linux, Kaimon and `julia-update` run under `bwrap`.** Each unit starts its program with
`~/.local/bin/jobbox <job>`, which runs `bwrap` with the arguments that `harness setup` renders
from the same `sandbox/daemon.toml` into `~/.config/research-harness/sandbox/<job>.bwrap`. The
job gets new namespaces of every kind but the network (`--unshare-all --share-net`), ends with
the unit (`--die-with-parent`), and sees a new `/proc`, a new empty `/tmp`, a private `/dev` with
its own pseudo-terminals (`--dev /dev`), `/sys` read-only, the system paths of `linux_read`
read-only, and an empty home. Kaimon gets individual CUDA and ROCm compute device nodes that
exist when its arguments are rendered. Rerender the argument files and restart the running jobs
to apply device mount changes. In that home only
the job's `~/` paths are bound: Kaimon reads and writes `~/Research`, the depot and its own
directories, as on macOS, the directory write denies of `deny_write` are bound read-only with
`--ro-bind`, and the single-file write denies of `deny_write_files` (such as
`~/Research/.kaimon/tools.json`) are bound read-only with `--ro-bind-try` after the writable
binds, with `jobbox` pinning their existing parent directories. `jobbox` also binds
`.git/hooks`, `.git/config` and `.githooks` read-only in each repository that it finds at most
four levels below `~/Research` when a job that binds `~/Research` starts. `bwrap` follows a
symbolic link in a bind, and each job writes directories below the home that hold sources of
the other job's binds, such as `~/.julia/environments/apps` of `julia-update` in Kaimon's
`~/.julia`. So `jobbox` stops with exit 2, before `bwrap`, when a source of any bind below an
entry of the home is a link, or lies below one under that entry, which may itself be a link. A
check before the mount does not hold against the other job while it runs, so each job binds onto
itself each path from its own write path down to such a source of the other:
in its namespace that path is a mount point, which it can neither rename nor remove. A pin is a
bind source too, so each job also pins the paths to the other job's pins that it writes and
does not bind yet, and binds each pin before any of its write binds below it, which would
otherwise cover it. Kaimon pins `~/.julia/environments` and `~/.julia/environments/apps`, and
`julia-update` pins Kaimon's pin `~/.julia/environments` and juliaup's lock file. Neither job
sees `/run/user/<uid>`, so neither reaches the session bus or the user's service manager;
`julia-update` therefore runs its server check, the restart of the server and its alerts in a
second phase, `~/.local/bin/julia-update-server`, a POSIX `sh` script outside `bwrap`, after
the update phase. It runs no Julia and no program of a `PATH` entry whose physical path lies at
or below the physical home, or at or below the target of a link directly in the home, and reads
the update phase's state as data. Kaimon writes the depot whose packages the update phase loads,
so the two jobs are one trust domain: what `julia-update` writes, `~/.juliaup`, `~/.julia/bin`,
`~/.julia/juliaup` and the harness's Julia environment, Kaimon's code can write at the next run
of the update phase, Kaimon's own write denies of `~/.julia/bin` and `~/.julia/juliaup`
included.

`harness setup` and the services script of the dotfiles kit first run the sandbox check of
`harness doctor` and stop with exit 2 when `bwrap` cannot make a sandbox, which names the
AppArmor setting `kernel.apparmor_restrict_unprivileged_userns`; no job then starts unconfined.
The arguments leave open the network, every abstract Unix socket of the host's network
namespace, such as an X server's `@/tmp/.X11-unix/X0`, through which a client can type into any
window of the user, every write inside `~/Research` outside the bound repository parts,
the parts of a repository cloned after the job's start, a `.githooks` or a `deny_write_files`
target such as `~/Research/.kaimon/tools.json` that did not exist at the start (which
`--ro-bind-try` skips), the `.git` file of a worktree, which the job can point at a git directory
with hooks of its own, and the hooks and the configuration of a submodule in `.git/modules/<name>`,
which get no bind. A network namespace of its own for each job, which would close the network and
abstract-socket gaps, is planned.

## Planned

These sandboxes are decided, and none of them runs yet:

- **Fewer prompts under the launcher** ([planned](../planned.md#fewer-prompts)): the permission
  prompts that the outer sandbox makes safe go, as a settings change with probes.
- **The desktop apps** ([planned](../planned.md#desktop-apps)): an outer sandbox for Claude Code's
  Code tab and the Antigravity desktop app, which `agentbox` cannot start, with the same probe
  battery.
- **A Linux wrapper** ([planned](../planned.md#linux-launcher)): the outer sandbox on Linux, tried
  first on one test machine, then the same battery and a GPU kernel on each Linux machine.
- **Masked keys** ([planned](../planned.md#masked-keys)): the API keys stay in their denied files,
  and the launcher gives them to `srt` as masked variables; on macOS the `gh` and `glab` tokens
  leave the key store for masked variables too, as they do on Linux already.
- **Kaimon without the network on Linux** ([planned](../planned.md#kaimon-without-network)): the
  Kaimon server under `bwrap` reaches only the loopback addresses and its own sockets, as on macOS.
- **A credential proxy** ([planned](../planned.md#credential-proxy), optional and last): a proxy
  that writes the keys into the requests for their named hosts, so that the agent sees only a
  stand-in. `srt` already filters the network by host, so the proxy does not run by default.
